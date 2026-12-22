"""Walls built layer by layer on every kind of curve: each layer is where it belongs, all the way round, with a window in it; what
a window on a tight bend says. Plain Python 3: python tests/offline/test_curved_builds.py"""
import collections
import random

import curvedoc as cd

doc, lib = cd.solids()
import soliddoc as sd

P = cd.P3
WOOD, BRICK, STEEL = "Ext - 2x6 Wood, Fiber Cement", "Ext - Brick Veneer / 2x6 Wood", 'Ext - 6" Metal Stud, Fiber Cement'
CURVES = [
    ("arc", lambda: cd.arc_curve(cd.Arc(P(0, 0, 0), P(10, 6, 0), P(20, 0, 0))), (WOOD, BRICK)),
    ("circle", lambda: cd.circle(0, 0, 10), (STEEL,)),
    ("ellipse", lambda: cd.Ellipse(sd.Plane(P(0, 0, 0), cd.V3(1, 0, 0), cd.V3(0, 1, 0)), 14, 8).ToNurbsCurve(), (WOOD,)),
    ("smooth", lambda: cd.through([P(0, 0, 0), P(8, 5, 0), P(18, -3, 0), P(28, 4, 0)]), (WOOD, BRICK)),
    ("smooth and closed", lambda: cd.through([P(0, 0, 0), P(15, -4, 0), P(28, 2, 0), P(16, 14, 0), P(2, 10, 0)], True), (WOOD, STEEL)),
    ("control points", lambda: cd.pulled([P(0, 0, 0), P(6, 10, 0), P(16, -8, 0), P(26, 6, 0)]), (WOOD,)),
    ("rounded rectangle", lambda: cd.rounded(0, 0, 30, 20, 5), (WOOD, STEEL)),
]


def clear():
    for o in list(doc.Objects.d.values()):
        doc.Objects.Delete(o, True)


def wrong(b, n=500):
    """Places in the wall that hold another layer than they should, as a part of all places looked at. Framing cavities and
    mortar joints are left out: small pieces between round studs are beyond the stand-in's solids."""
    s, rnd, bad, seen = b.s, random.Random(3), collections.Counter(), 0
    L, bands = b.ctx.curve.GetLength(), b.ctx.bands
    lo, hi = min(q.d_int for q in bands), max(q.d_ext for q in bands)
    while seen < n:
        x, d, z = rnd.uniform(0.5 * s, L - 0.5 * s), rnd.uniform(lo - 2 * s, hi + 2 * s), rnd.uniform(0.3 * s, b.ctx.height - 4 * s)
        if any(abs(x - o.s) < o.rx + 7 * s for o in b.ctx.openings) or any(min(abs(d - q.d_int), abs(d - q.d_ext)) < 0.12 * s for q in bands):
            continue
        band = next((q for q in bands if q.d_int < d < q.d_ext), None)
        got = sorted(set(p.layer_name for p in b.at(x / s, d / s, z / s) if p.role != "flashing"))
        want = [band.name] if band is not None and band.component != "void" else []
        seen += 1
        if got != want and not (got == [] and band is not None and band.component in ("framing", "masonry")):
            bad[(tuple(want), tuple(got))] += 1
    return sum(bad.values()) / float(n), bad.most_common(3)


for name, curve, styles in CURVES:
    for asm in styles:
        clear()
        w = sd.add_wall(doc, lib, curve(), height=60 if asm == BRICK else 108, assembly=asm)
        sd.add_opening(doc, lib, w, "Window - Fixed", 120, width=36, height=24 if asm == BRICK else 48, sill=16 if asm == BRICK else 36)
        b = sd.Built(doc, lib, w)
        assert len(b.ctx.openings) == 1, (name, asm, b.warnings)
        assert not any("fail" in t.lower() or "could not" in t.lower() for t in b.warnings), (name, b.warnings)
        off, what = wrong(b)
        assert off < 0.02, (name, asm, off, what)
        op = b.ctx.openings[0]
        for x in (-0.5 * op.W * 0.9, 0.0, 0.5 * op.W * 0.9):           # nothing of the wall stands in the window
            for y in range(-9, 9):
                p = op.pt(x, y * b.s, op.z0 + 0.5 * op.H)
                assert not [q for q in b.world(p.X, p.Y, p.Z) if q.layer_name in [k.name for k in b.ctx.bands]], (name, asm, x, y)

# a window too wide for the bend: a warning first, then it is left out, both with the width that fits
for radius, width, say in ((10, 72, None), (5, 48, "up to about 3'-4\" wide fits"), (3, 48, "bends too much for it, up to about 2'-0\" wide")):
    clear()
    w = sd.add_wall(doc, lib, cd.circle(0, 0, radius), height=108, assembly=WOOD)
    sd.add_opening(doc, lib, w, "Window - Fixed", 60, width=width, height=48, sill=36)
    b = sd.bd.context(doc, lib, w)
    assert (say is None and not b.warnings) or any(say in t for t in b.warnings), (radius, b.warnings)
    assert len(b.openings) == (0 if radius == 3 else 1) and len(b.openings_why) == (1 if radius == 3 else 0)
print("ok: walls on curves")
