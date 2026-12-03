#!/usr/bin/env python3
"""Generates the Caustic Spark symbol geometry as JSON (brand/source/symbol.json).

    cd brand && python3 tools/symbol.py > source/symbol.json

Needs only the Python standard library. Produces two optical cuts in a 0..100
square coordinate space centered at (50, 50):
  - full  : 32 px and up (logos, avatars, banners, homepage hero, share images)
  - small : 16-24 px (favicon.svg, 16/32 px favicon.ico) with wider core channels
"""
import json
import math

TILT_DEG = 4.0

# G1-tangent-continuous inner collar -> outer sweeping curve:
#   Anchor A = (2.2, -7.6)
#   Incoming collar handle = (-1.8, -7.2) -> vec (+4.0, -0.4), slope -0.10
#   Outgoing belly handle  = (16.2, -9.0) -> vec (+14.0, -1.4), slope -0.10
BLADE_FULL = [
    ("M", (2.2, -7.6)),
    ("C", (16.2, -9.0), (21.6, -26.8), (2.8, -46.8)),
    ("C", (5.2, -31.0), (-0.6, -18.8), (-9.2, -12.4)),
    ("C", (-5.8, -9.0), (-1.8, -7.2), (2.2, -7.6)),
    ("Z",),
]

# Small optical cut (16-24 px): wider negative-space star core & fuller blade body.
#   Anchor A = (3.0, -9.2)
#   Incoming (-1.4, -8.76) -> vec (+4.4, -0.44), slope -0.10
#   Outgoing (17.4, -10.64) -> vec (+14.4, -1.44), slope -0.10
BLADE_SMALL = [
    ("M", (3.0, -9.2)),
    ("C", (17.4, -10.64), (23.2, -27.4), (3.0, -47.2)),
    ("C", (5.6, -31.6), (-0.4, -20.2), (-10.2, -14.0)),
    ("C", (-6.4, -10.6), (-1.4, -8.76), (3.0, -9.2)),
    ("Z",),
]


def num(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def rot_pt(x, y, deg):
    r = math.radians(deg)
    return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))


def build_blade(raw, deg):
    out = []
    for cmd in raw:
        op = cmd[0]
        if op == "Z":
            out.append("Z")
        elif op == "M":
            x, y = rot_pt(*cmd[1], deg)
            out.append(f"M{num(50 + x)} {num(50 + y)}")
        elif op == "C":
            pts = [rot_pt(*p, deg) for p in cmd[1:]]
            out.append("C" + " ".join(f"{num(50 + px)} {num(50 + py)}" for px, py in pts))
    return "".join(out)


def build_cut(raw):
    blades = [build_blade(raw, TILT_DEG + k * 90) for k in range(4)]
    # Exact nominal bounds around (50, 50)
    return {
        "box": [3.0, 3.0, 97.0, 97.0],
        "blades": "".join(blades[1:]),
        "spark": blades[0],
    }


def main():
    data = {
        "center": [50.0, 50.0],
        "tilt": TILT_DEG,
        "full": build_cut(BLADE_FULL),
        "small": build_cut(BLADE_SMALL),
    }
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
