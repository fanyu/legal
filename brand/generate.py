#!/usr/bin/env python3
"""Builds the Flowwish logo kit (logos, avatars, profile banners) and the website's
logos, icons and share images.

    python3 brand/generate.py

The wordmark comes from source/wordmark.json and the Caustic Spark symbol from
source/symbol.json (redraw either with tools/). Writes brand/svg/ and brand/png/,
rewrites the inline logos in the site's HTML and the hero's entrance keyframes in
assets/site.css, and replaces assets/favicon.svg, favicon.ico, apple-touch-icon.png,
assets/og.png and assets/og-zh.png.
Needs rsvg-convert (librsvg) and Google Chrome.
"""
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'

INK, VERMILION, PAPER = '#1b1c1f', '#d63f2a', '#f6f3ec'
NIGHT_INK, NIGHT_VERMILION, TILE = '#f2efe8', '#e8452c', '#17191e'

# Colourways: file suffix -> (blades, spark, wordmark)
SCHEMES = {
    '': (INK, VERMILION, INK),                           # light backgrounds
    '-reverse': (NIGHT_INK, NIGHT_VERMILION, NIGHT_INK), # dark backgrounds
    '-black': (INK, INK, INK),
    '-white': ('#ffffff', '#ffffff', '#ffffff'),
}

WORD = json.loads((HERE / 'source/wordmark.json').read_text())      # font units, baseline y = 0
SYMBOL = json.loads((HERE / 'source/symbol.json').read_text())      # 0..100 space, center (50, 50)
CENTER = SYMBOL['center']


def num(v):
    s = f'{v:.2f}'.rstrip('0').rstrip('.')
    return '0' if s == '-0' else s


def placed(d, s, dx, dy):
    """Transforms absolute M/C/L/Z path coordinates by scale s then translate (dx, dy)."""
    return re.sub(
        r'(-?[\d.]+) (-?[\d.]+)',
        lambda m: f'{num(float(m[1]) * s + dx)} {num(float(m[2]) * s + dy)}',
        d,
    )


class Art:
    """Logo parts in one coordinate space: (role, path data) plus nominal bounds."""

    def __init__(self):
        self.parts, self.box = [], None

    def add(self, role, d, box):
        self.parts.append((role, d))
        b = self.box or box
        self.box = (min(b[0], box[0]), min(b[1], box[1]), max(b[2], box[2]), max(b[3], box[3]))
        return self

    def spark(self, cut, cx, cy, size):
        """Places the Caustic Spark centered at (cx, cy) scaled to nominal size."""
        s = size / 100.0
        dx, dy = cx - CENTER[0] * s, cy - CENTER[1] * s
        m = SYMBOL[cut]
        box = (m['box'][0] * s + dx, m['box'][1] * s + dy, m['box'][2] * s + dx, m['box'][3] * s + dy)
        return (self.add('blades', placed(m['blades'], s, dx, dy), box)
                    .add('spark', placed(m['spark'], s, dx, dy), box))

    def word(self, starred_i=False):
        """The outlined wordmark; with starred_i=True the i is dotted with a vermilion 4-point spark."""
        x0, y0, x1, y1 = WORD['bbox']
        if not starred_i:
            return self.add('word', WORD['d'], (x0, y0, x1, y1))
        # The 4-point i-spark extends slightly above cap height
        box = (x0, min(y0, -786.0), x1, y1)
        return self.add('word', WORD['d_no_dot'], box).add('spark', WORD['i_spark'], box)


# Lockup geometry in the wordmark's 1000-UPM font units.
WX0, WY0, WX1, WY1 = WORD['bbox']
CAP_H = -WY0

H_SIZE = CAP_H * 1.38
H_GAP = CAP_H * 0.34
H_CENTER = (WX0 - H_GAP - H_SIZE * 0.5, (WY0 + WY1) * 0.5 + 10.0)

V_SIZE = CAP_H * 2.22
V_GAP = CAP_H * 0.40
V_CENTER = ((WX0 + WX1) * 0.5, WY0 - V_GAP - V_SIZE * 0.47)


def horizontal(cut='full'):
    return Art().spark(cut, *H_CENTER, H_SIZE).word()


def stacked(cut='full'):
    return Art().spark(cut, *V_CENTER, V_SIZE).word()


def symbol(cut='full'):
    return Art().spark(cut, 50.0, 50.0, 100.0)


def wordmark():
    return Art().word(starred_i=True)


# ---------- SVG / PNG / ICO output ----------

def svg(art, colours, pad=0, square=False, bg=None, radius=0, title=True):
    x0, y0, x1, y1 = art.box
    if square:
        side = max(x1 - x0, y1 - y0) + 2 * pad
        v = ((x0 + x1 - side) / 2, (y0 + y1 - side) / 2, side, side)
    else:
        v = (x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
    out = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(num(n) for n in v)}">'
    out += '<title>Flowwish</title>' if title else ''
    if bg:
        rx = f' rx="{num(radius * v[2])}"' if radius else ''
        out += f'<rect x="{num(v[0])}" y="{num(v[1])}" width="{num(v[2])}" height="{num(v[3])}"{rx} fill="{bg}"/>'
    fills = dict(zip(('blades', 'spark', 'word'), colours))
    out += ''.join(f'<path fill="{fills[role]}" d="{d}"/>' for role, d in art.parts)
    return out + '</svg>\n'


def inline(art, cls, pad=16):
    """Inline markup for the site: blades and wordmark follow currentColor,
    the leading spark takes --accent (CSS class .star) so dark mode stays automatic."""
    x0, y0, x1, y1 = art.box
    v = (
        math.floor(x0 - pad),
        math.floor(y0 - pad),
        math.ceil(x1 + pad) - math.floor(x0 - pad),
        math.ceil(y1 + pad) - math.floor(y0 - pad),
    )
    parts = dict(art.parts)
    spark = f'<path class="star" fill="{VERMILION}" d="{parts["spark"]}"/>'
    if 'blades' in parts:
        body = (f'<g class="spark"><path class="blades" fill="currentColor" d="{parts["blades"]}"/>{spark}</g>'
                f'<path fill="currentColor" d="{parts["word"]}"/>')
    else:
        body = f'<path fill="currentColor" d="{parts["word"]}"/>{spark}'
    return f'<svg class="{cls}" viewBox="{" ".join(str(n) for n in v)}" aria-hidden="true">{body}</svg>'


def png(svg_text, out, width, height=None):
    with tempfile.NamedTemporaryFile('w', suffix='.svg') as f:
        f.write(svg_text)
        f.flush()
        size = ['-w', str(width)] + (['-h', str(height)] if height else [])
        subprocess.run(['rsvg-convert', *size, f.name, '-o', str(out)], check=True)


def ico(sizes):
    """ICO with PNG payloads: sizes = [(px, svg)]."""
    images = []
    with tempfile.TemporaryDirectory() as tmp:
        for px, art in sizes:
            png(art, f'{tmp}/{px}.png', px, px)
            images.append((px, Path(f'{tmp}/{px}.png').read_bytes()))
    offset, entries = 6 + 16 * len(images), b''
    for px, data in images:
        entries += struct.pack('<BBBBHHII', px % 256, px % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return struct.pack('<HHH', 0, 1, len(images)) + entries + b''.join(data for _, data in images)


# ---------- avatars & favicons ----------

TILES = {
    'tile': (TILE, (NIGHT_INK, NIGHT_VERMILION, None)),
    'paper': (PAPER, (INK, VERMILION, None)),
    'vermilion': (VERMILION, (PAPER, PAPER, None)),
}


def avatar(kind='tile', cut='full'):
    """Square, full bleed, with generous margin for circular crops."""
    bg, colours = TILES[kind]
    art = symbol(cut)
    return svg(art, colours, pad=22, square=True, bg=bg)


def favicon(cut='small'):
    """Rounded night tile as browsers show a site icon."""
    art = symbol(cut)
    return svg(art, TILES['tile'][1], pad=15, square=True, bg=TILE, radius=.22)


# ---------- profile banners ----------

BANNER_SIZES = {
    '3x1': (1500, 500, None),                       # X, Bluesky, Mastodon
    '4x1': (1584, 396, None),                       # LinkedIn
    '16x9': (2560, 1440, (507, 508, 1546, 423)),    # YouTube safe center band
}


def _place_centered(outline, cx, cy, scale):
    x0, y0, x1, y1 = outline['bbox']
    return cx - (x0 + x1) * .5 * scale, cy - (y0 + y1) * .5 * scale, (x1 - x0) * scale


def banner_architectural(width, height, dark=False, band=None):
    """Architectural Crop profile header with outlined Flowwish wordmark."""
    bx, by, bw, bh = band or (0, 0, width, height)
    u = bh / 500.0
    if dark:
        bg0, bg1 = '#162035', '#0a0d15'
        ink, muted, accent = NIGHT_INK, '#959eb2', NIGHT_VERMILION
        glow_op, ring1, ring2, core_ring = .14, .085, .05, .20
        ghost_ink, ghost_acc = .095, .23
    else:
        bg0, bg1 = '#fcfbf8', '#efeae0'
        ink, muted, accent = INK, '#5e6066', VERMILION
        glow_op, ring1, ring2, core_ring = .075, .08, .048, .18
        ghost_ink, ghost_acc = .068, .175

    sym_cx, sym_cy = bx + bw * .855, by + bh * .51
    sym = Art().spark('full', sym_cx, sym_cy, 660.0 * u)
    parts = dict(sym.parts)

    txt_cx = bx + bw * .46
    wm_s, sub_s, url_s = .118 * u, .0255 * u, .0225 * u
    wx, wy, _ = _place_centered(WORD, txt_cx, by + bh * .445, wm_s)
    sx, sy, _ = _place_centered(WORD['banner_subtitle'], txt_cx, by + bh * .615, sub_s)
    ux, uy, uw = _place_centered(WORD['banner_url'], txt_cx + 10 * u, by + bh * .725, url_s)
    dot_x, dot_y = txt_cx + 10 * u - uw * .5 - 16 * u, by + bh * .725

    gid = f'ac_{"d" if dark else "l"}_{width}x{height}'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"><title>Flowwish</title>'
        f'<defs>'
        f'<radialGradient id="{gid}_bg" cx="76%" cy="44%" r="76%"><stop offset="0%" stop-color="{bg0}"/><stop offset="100%" stop-color="{bg1}"/></radialGradient>'
        f'<radialGradient id="{gid}_gl" cx="84%" cy="50%" r="42%"><stop offset="0%" stop-color="{accent}" stop-opacity="{glow_op}"/><stop offset="100%" stop-color="{accent}" stop-opacity="0"/></radialGradient>'
        f'</defs>'
        f'<rect width="{width}" height="{height}" fill="url(#{gid}_bg)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{gid}_gl)"/>'
        f'<circle cx="{num(sym_cx)}" cy="{num(sym_cy)}" r="{num(308 * u)}" fill="none" stroke="{ink}" stroke-opacity="{ring1}" stroke-width="{num(1.25 * u)}"/>'
        f'<circle cx="{num(sym_cx)}" cy="{num(sym_cy)}" r="{num(432 * u)}" fill="none" stroke="{ink}" stroke-opacity="{ring2}" stroke-width="{num(1.05 * u)}" stroke-dasharray="{num(6 * u)} {num(8 * u)}"/>'
        f'<circle cx="{num(sym_cx)}" cy="{num(sym_cy)}" r="{num(102 * u)}" fill="none" stroke="{accent}" stroke-opacity="{core_ring}" stroke-width="{num(1.25 * u)}"/>'
        f'<path fill="{ink}" opacity="{ghost_ink}" d="{parts["blades"]}"/>'
        f'<path fill="{accent}" opacity="{ghost_acc}" d="{parts["spark"]}"/>'
        f'<g transform="translate({num(wx)} {num(wy)}) scale({num(wm_s)})"><path fill="{ink}" d="{WORD["d"]}"/></g>'
        f'<g transform="translate({num(sx)} {num(sy)}) scale({num(sub_s)})"><path fill="{muted}" d="{WORD["banner_subtitle"]["d"]}"/></g>'
        f'<circle cx="{num(dot_x)}" cy="{num(dot_y)}" r="{num(5 * u)}" fill="{accent}"/>'
        f'<g transform="translate({num(ux)} {num(uy)}) scale({num(url_s)})"><path fill="{muted}" opacity="0.9" d="{WORD["banner_url"]["d"]}"/></g>'
        f'</svg>\n'
    )


def banner_notext(width, height, dark=False, band=None):
    """Zero-text pure visual Architectural Caustic Orbit profile background."""
    bx, by, bw, bh = band or (0, 0, width, height)
    u = bh / 500.0
    if dark:
        bg0, bg1, bg2 = '#1a2844', '#0e1424', '#080b12'
        ink, accent, wash_c = NIGHT_INK, NIGHT_VERMILION, '#5a82bf'
        ring_op = (.11, .065, .04, .24)
        b_ink, b_acc, e_ink, e_acc = .14, .42, .07, .16
        glow_op, cool_op, star_op = .19, .22, .38
    else:
        bg0, bg1, bg2 = '#fdfcf9', '#f5f1e8', '#eae4d7'
        ink, accent, wash_c = INK, VERMILION, '#c9d4d6'
        ring_op = (.09, .055, .035, .22)
        b_ink, b_acc, e_ink, e_acc = .085, .28, .04, .10
        glow_op, cool_op, star_op = .11, .24, .24

    cx, cy = bx + bw * .72, by + bh * .49
    sym_main = dict(Art().spark('full', cx, cy, 560.0 * u).parts)
    sym_echo = dict(Art().spark('full', cx, cy, 840.0 * u).parts)

    ribbons = []
    for k in range(5):
        y0 = by + (115 + k * 70) * u
        amp = (22 + k * 5) * u
        phase = k * .55
        pts = []
        for i in range(61):
            t = i / 60
            x = -20 * u + (width + 40 * u) * t
            pull = math.exp(-((t - .72) / .28) ** 2) * (cy - y0) * .34
            y = y0 + pull + amp * math.sin(2 * math.pi * t * .95 + phase)
            pts.append(f'{num(x)} {num(y)}')
        op = (.095 if dark else .065) * (1.0 - abs(k - 2) * .20)
        ribbons.append(f'<path fill="none" stroke="{ink}" stroke-opacity="{op:.3f}" stroke-width="{num(1.2 * u)}" d="M{" L".join(pts)}"/>')

    dots = [
        (.24, .22, 2.3), (.37, .34, 1.7), (.46, .18, 2.0), (.51, .72, 1.8),
        (.33, .68, 1.5), (.91, .20, 2.2), (.94, .74, 1.9), (.61, .25, 1.5),
    ]
    stars = ''.join(
        f'<circle cx="{num(bx + px * bw)}" cy="{num(by + py * bh)}" r="{num(r * u)}" fill="{ink}" opacity="{star_op * (.65 + (i % 3) * .2):.2f}"/>'
        for i, (px, py, r) in enumerate(dots)
    )
    accent_dot = f'<circle cx="{num(bx + bw * .41)}" cy="{num(by + bh * .44)}" r="{num(3.2 * u)}" fill="{accent}" opacity="{.65 if dark else .55}"/>'

    gid = f'nt_{"d" if dark else "l"}_{width}x{height}'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"><title>Flowwish</title>'
        f'<defs>'
        f'<radialGradient id="{gid}_bg" cx="70%" cy="46%" r="78%"><stop offset="0%" stop-color="{bg0}"/><stop offset="55%" stop-color="{bg1}"/><stop offset="100%" stop-color="{bg2}"/></radialGradient>'
        f'<radialGradient id="{gid}_vm" cx="72%" cy="45%" r="38%"><stop offset="0%" stop-color="{accent}" stop-opacity="{glow_op}"/><stop offset="100%" stop-color="{accent}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="{gid}_cl" cx="22%" cy="32%" r="48%"><stop offset="0%" stop-color="{wash_c}" stop-opacity="{cool_op}"/><stop offset="100%" stop-color="{wash_c}" stop-opacity="0"/></radialGradient>'
        f'</defs>'
        f'<rect width="{width}" height="{height}" fill="url(#{gid}_bg)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{gid}_cl)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#{gid}_vm)"/>'
        f'{"".join(ribbons)}'
        f'<path fill="{ink}" opacity="{e_ink}" d="{sym_echo["blades"]}"/>'
        f'<path fill="{accent}" opacity="{e_acc}" d="{sym_echo["spark"]}"/>'
        f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(86 * u)}" fill="none" stroke="{accent}" stroke-opacity="{ring_op[3]}" stroke-width="{num(1.3 * u)}"/>'
        f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(262 * u)}" fill="none" stroke="{ink}" stroke-opacity="{ring_op[0]}" stroke-width="{num(1.25 * u)}"/>'
        f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(392 * u)}" fill="none" stroke="{ink}" stroke-opacity="{ring_op[1]}" stroke-width="{num(1.1 * u)}" stroke-dasharray="{num(7 * u)} {num(9 * u)}"/>'
        f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(550 * u)}" fill="none" stroke="{ink}" stroke-opacity="{ring_op[2]}" stroke-width="{num(1.0 * u)}"/>'
        f'<path fill="{ink}" opacity="{b_ink}" d="{sym_main["blades"]}"/>'
        f'<path fill="{accent}" opacity="{b_acc}" d="{sym_main["spark"]}"/>'
        f'{stars}{accent_dot}</svg>\n'
    )


def kit():
    out_svg, out_png = HERE / 'svg', HERE / 'png'
    for d in (out_svg, out_png):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
    files = {}
    for suffix, colours in SCHEMES.items():
        files[f'flowwish-logo{suffix}'] = (svg(horizontal('full'), colours, pad=32), 2400)
        files[f'flowwish-logo-stacked{suffix}'] = (svg(stacked('full'), colours, pad=36), 1600)
        files[f'flowwish-symbol{suffix}'] = (svg(symbol('full'), colours, pad=6, square=True), 1024)
        files[f'flowwish-wordmark{suffix}'] = (svg(wordmark(), colours, pad=24), 2000)

    files['flowwish-avatar'] = (avatar('tile'), 1024)
    files['flowwish-avatar-paper'] = (avatar('paper'), 1024)
    files['flowwish-avatar-vermilion'] = (avatar('vermilion'), 1024)
    files['flowwish-favicon'] = (favicon('small'), 512)

    for size, (width, height, band) in BANNER_SIZES.items():
        files[f'flowwish-banner-{size}'] = (banner_architectural(width, height, dark=False, band=band), width)
        files[f'flowwish-banner-{size}-dark'] = (banner_architectural(width, height, dark=True, band=band), width)
        files[f'flowwish-banner-{size}-notext'] = (banner_notext(width, height, dark=False, band=band), width)
        files[f'flowwish-banner-{size}-notext-dark'] = (banner_notext(width, height, dark=True, band=band), width)

    for name, (text, width) in files.items():
        (out_svg / f'{name}.svg').write_text(text)
        png(text, out_png / f'{name}.png', width)
    for name in ('flowwish-avatar', 'flowwish-avatar-paper', 'flowwish-avatar-vermilion'):
        png(files[name][0], out_png / f'{name}-512.png', 512)
    return len(files)


# ---------- website ----------

SITE_MARKS = {
    'wm': lambda: inline(horizontal('full'), 'wm', pad=20),              # top bars, 24-30 px
    'wm wm-stack': lambda: inline(stacked('full'), 'wm wm-stack', pad=24), # homepage hero
    'wm wm-word': lambda: inline(wordmark(), 'wm wm-word', pad=16),      # letterheads of standalone app pages
}


def site_html():
    marks = {cls: make() for cls, make in SITE_MARKS.items()}
    changed = 0
    for path in sorted(ROOT.rglob('*.html')):
        if path.relative_to(ROOT).parts[0] in ('dist', 'brand', 'node_modules', '.wrangler', '.git'):
            continue
        html = path.read_text()
        new = re.sub(r'<svg class="(wm(?: wm-stack| wm-word)?)"[^>]*>.*?</svg>', lambda m: marks[m.group(1)], html)
        if new != html:
            path.write_text(new)
            changed += 1
    return changed


def site_css():
    """Writes the hero Caustic Spark swirl-in entrance keyframes between marker comments in assets/site.css.
    Uses explicit translate(cx, cy) pivot in SVG viewBox units for identical behavior across browsers."""
    cx, cy = V_CENTER
    block = (
        '/* spark keyframes: written by brand/generate.py */\n'
        '@keyframes spark-in {\n'
        f'  0% {{ opacity: 0; transform: translate({num(cx)}px, {num(cy)}px) rotate(-32deg) scale(0.84) translate({num(-cx)}px, {num(-cy)}px); }}\n'
        f'  35% {{ opacity: 1; }}\n'
        f'  100% {{ opacity: 1; transform: translate({num(cx)}px, {num(cy)}px) rotate(0deg) scale(1) translate({num(-cx)}px, {num(-cy)}px); }}\n'
        '}\n'
        '/* end spark keyframes */'
    )
    css_path = ROOT / 'assets/site.css'
    css = css_path.read_text()
    pattern = r'/\* (?:meteor|spark) keyframes: written by brand/generate\.py \*/.*?/\* end (?:meteor|spark) keyframes \*/'
    new = re.sub(pattern, lambda _: block, css, flags=re.S)
    if new == css and block not in css:
        raise SystemExit('assets/site.css has no spark/meteor keyframes block to replace')
    css_path.write_text(new)


OG_ICONS = [
    ('flow.png', ''),
    ('lull.png', ''),
    ('hum.png', ''),
    ('readdot.png', ''),
    ('reverie.jpg', ''),
    ('pastetrail.png', 'pad-116'),
    ('openpulse.png', ''),
    ('odo.png', ''),
]
OG_COPY = {
    'og.png': ('en', 'Small wishes, crafted into everyday flow.'),
    'og-zh.png': ('zh-Hans', '把细小的心愿，做成顺手的日常。'),
}


def share_images():
    mark = inline(horizontal('full'), 'wm', pad=20)
    # Subtle cropped architectural caustic aura on the right of the OG card
    bg_sym = dict(Art().spark('full', 1050, 315, 520).parts)
    icons = ''.join(
        f'<div class="shell"><img src="{(ROOT / "assets/apps" / f).as_uri()}"'
        f'{f" class={c}" if c else ""}></div>'
        for f, c in OG_ICONS
    )
    for out, (lang, statement) in OG_COPY.items():
        html = f'''<!doctype html><html lang="{lang}"><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0}}
html,body{{width:1200px;height:630px;overflow:hidden}}
body{{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;background:radial-gradient(ellipse 75% 65% at 50% 30%,#fcfbf8 0%,#efeae0 75%);color:{INK};font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;-webkit-font-smoothing:antialiased}}
.aura{{position:absolute;inset:0;width:1200px;height:630px;pointer-events:none}}
.content{{position:relative;display:flex;flex-direction:column;align-items:center}}
.logo{{font-size:108px;line-height:1;margin-top:-10px}}
.wm{{display:block;width:auto;height:1.05em}}
.star{{fill:{VERMILION}}}
.statement{{margin-top:26px;color:#45464b;font-size:29px;line-height:1.35;letter-spacing:-.012em}}
.icons{{display:flex;gap:22px;margin-top:46px}}
.shell{{position:relative;width:72px;height:72px}}
.shell img{{display:block;width:100%;height:100%;border-radius:22%;object-fit:cover;filter:drop-shadow(0 8px 10px #0000001c) drop-shadow(0 1px 1px #00000018)}}
.shell img.pad-116{{position:absolute;width:116.3636%;height:116.3636%;left:-8.1818%;top:-9.0909%;border-radius:0}}
.url{{position:absolute;bottom:34px;color:#66686e;font-size:21px;letter-spacing:.02em}}
.url::before{{content:"";display:inline-block;width:7px;height:7px;margin:0 12px 3px 0;border-radius:50%;background:{VERMILION}}}
</style><body>
<svg class="aura" viewBox="0 0 1200 630" aria-hidden="true">
  <defs><radialGradient id="oggl" cx="87%" cy="50%" r="44%"><stop offset="0%" stop-color="{VERMILION}" stop-opacity=".07"/><stop offset="100%" stop-color="{VERMILION}" stop-opacity="0"/></radialGradient></defs>
  <rect width="1200" height="630" fill="url(#oggl)"/>
  <circle cx="1050" cy="315" r="245" fill="none" stroke="{INK}" stroke-opacity=".055" stroke-width="1.2"/>
  <circle cx="1050" cy="315" r="355" fill="none" stroke="{INK}" stroke-opacity=".035" stroke-width="1" stroke-dasharray="6 8"/>
  <circle cx="1050" cy="315" r="82" fill="none" stroke="{VERMILION}" stroke-opacity=".14" stroke-width="1.2"/>
  <path fill="{INK}" opacity=".045" d="{bg_sym['blades']}"/>
  <path fill="{VERMILION}" opacity=".13" d="{bg_sym['spark']}"/>
</svg>
<div class="content"><h1 class="logo">{mark}</h1><p class="statement">{statement}</p><div class="icons">{icons}</div></div>
<p class="url">flowwish.app</p>
</body></html>'''
        with tempfile.TemporaryDirectory() as tmp:
            src, shot = Path(tmp, 'og.html'), Path(tmp, 'og.png')
            src.write_text(html)
            subprocess.run(
                [CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                 '--virtual-time-budget=3000', '--window-size=1200,630', f'--screenshot={shot}', src.as_uri()],
                check=True, capture_output=True,
            )
            subprocess.run(
                ['/usr/bin/sips', '-s', 'format', 'png', str(shot), '--out', str(ROOT / 'assets' / out)],
                check=True, capture_output=True,
            )


def site_icons():
    (ROOT / 'assets/favicon.svg').write_text(favicon('small').replace('<title>Flowwish</title>', ''))
    (ROOT / 'favicon.ico').write_bytes(ico([(16, favicon('small')), (32, favicon('small')), (48, favicon('full'))]))
    png(avatar('tile', cut='full'), ROOT / 'apple-touch-icon.png', 180)


if __name__ == '__main__':
    n = kit()
    pages = site_html()
    site_css()
    site_icons()
    share_images()
    print(f'{n} kit files in brand/svg and brand/png; {pages} pages updated; keyframes, icons and share images written')
