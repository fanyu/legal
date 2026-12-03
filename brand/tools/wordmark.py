#!/usr/bin/env python3
"""Shapes "Flowwish" and profile banner copy in Plus Jakarta Sans (SIL OFL 1.1)
and prints pure SVG path outlines as JSON (brand/source/wordmark.json).

Only needed to redraw the wordmark; generate.py reads the committed result.
    python3 brand/tools/wordmark.py path/to/PlusJakartaSans[wght].ttf > brand/source/wordmark.json

Needs fontTools and HarfBuzz's hb-shape. The font file itself is not committed.
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

WORD_TEXT = "Flowwish"
WORD_WGHT = 595
WORD_TRACKING = -24.0
WORD_KERN = {
    "Fl": -16.0,
    "lo": -5.0,
    "ow": -8.0,
    "ww": 8.0,
    "wi": -8.0,
    "is": -6.0,
    "sh": -4.0,
}

SUBTITLE_TEXT = "Small wishes, crafted into everyday flow."
URL_TEXT = "flowwish.app"


def num(v):
    s = f"{v:.1f}"
    s = s[:-2] if s.endswith(".0") else s
    return "0" if s == "-0" else s


def four_star(cx, cy, r, pinch=0.22):
    c = r * pinch
    return (
        f"M{num(cx)} {num(cy - r)}"
        f"C{num(cx)} {num(cy - c)} {num(cx + c)} {num(cy)} {num(cx + r)} {num(cy)}"
        f"C{num(cx + c)} {num(cy)} {num(cx)} {num(cy + c)} {num(cx)} {num(cy + r)}"
        f"C{num(cx)} {num(cy + c)} {num(cx - c)} {num(cy)} {num(cx - r)} {num(cy)}"
        f"C{num(cx - c)} {num(cy)} {num(cx)} {num(cy - c)} {num(cx)} {num(cy - r)}Z"
    )


def shape_text(font_path, wght, text, tracking=0.0, pair_kern=None, split_i_dot=False):
    pair_kern = pair_kern or {}
    with tempfile.TemporaryDirectory() as tmp:
        inst_path = Path(tmp) / f"font-{wght}.ttf"
        tt = TTFont(str(font_path))
        inst = instantiateVariableFont(tt, {"wght": wght})
        inst.save(str(inst_path))

        upm = inst["head"].unitsPerEm
        scale = 1000.0 / upm
        glyphs = inst.getGlyphSet()
        order = inst.getGlyphOrder()

        shaped = json.loads(subprocess.check_output(
            ["hb-shape", "--features=kern", "--output-format=json", str(inst_path), text]
        ))

        parts = []
        body_no_dot = []
        i_spark = None
        bpen = BoundsPen(glyphs)
        x = 0.0
        chars = list(text)
        for idx, g in enumerate(shaped):
            name = g["g"] if g["g"] in glyphs else order[int(g["g"].removeprefix("gid"))]
            tx = (x + g["dx"]) * scale
            pen = SVGPathPen(glyphs)
            glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, tx, 0)))
            glyphs[name].draw(TransformPen(bpen, (scale, 0, 0, -scale, tx, 0)))
            d = pen.getCommands()
            if d:
                parts.append(d)
                if split_i_dot and chars[idx] == "i":
                    # Replay glyph contours via RecordingPen to find exact bounds of the i's tittle/dot
                    rpen = RecordingPen()
                    glyphs[name].draw(TransformPen(rpen, (scale, 0, 0, -scale, tx, 0)))
                    contours, cur = [], []
                    for op, args in rpen.value:
                        if op == "moveTo" and cur:
                            contours.append(cur)
                            cur = []
                        cur.append((op, args))
                    if cur:
                        contours.append(cur)

                    def contour_info(ops):
                        bp = BoundsPen(None)
                        sp = SVGPathPen(None)
                        for op, args in ops:
                            getattr(bp, op)(*args)
                            getattr(sp, op)(*args)
                        x0, y0, x1, y1 = bp.bounds
                        return (y0, x0, x1, y0, y1, sp.getCommands())

                    infos = sorted((contour_info(c) for c in contours), key=lambda t: t[0])
                    dot = infos[0]
                    cx = (dot[1] + dot[2]) * 0.5
                    cy = (dot[3] + dot[4]) * 0.5
                    r = (dot[4] - dot[3]) * 0.80
                    i_spark = four_star(cx, cy, r)
                    body_no_dot.extend(t[5] for t in infos[1:])
                elif split_i_dot:
                    body_no_dot.append(d)

            adv = g["ax"] + tracking / scale
            if idx + 1 < len(chars):
                adv += pair_kern.get(chars[idx] + chars[idx + 1], 0.0) / scale
            x += adv

        res = {
            "text": text,
            "wght": wght,
            "bbox": [round(v, 1) for v in bpen.bounds],
            "d": "".join(parts),
        }
        if split_i_dot:
            res["d_no_dot"] = "".join(body_no_dot)
            res["i_spark"] = i_spark
        return res


def main(font_path):
    word = shape_text(font_path, WORD_WGHT, WORD_TEXT, WORD_TRACKING, WORD_KERN, split_i_dot=True)
    word["banner_subtitle"] = shape_text(font_path, 460, SUBTITLE_TEXT, tracking=-6.0)
    word["banner_url"] = shape_text(font_path, 500, URL_TEXT, tracking=12.0)
    print(json.dumps(word, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1])
