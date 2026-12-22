"""Walls of several wall types (mindcanvas/zones) built with solids that can answer "is this point inside?"
(soliddoc.py): points all over a wall must lie in exactly the layer of the part they are in, windows are open through
every part they cross, and corners look, at every height, like corners of plain walls of the types that stand there.
Plain Python 3: python tests/offline/test_zones_build.py"""
import collections
import random

import soliddoc as sd

doc, lib = sd.install()
from mindcanvas import geo

FC, BR, LS = "Ext - 2x6 Wood, Fiber Cement", "Ext - Brick Veneer / 2x6 Wood", "Ext - Limestone Veneer / 2x6 Wood"
RE, CO, MS = 'Ext - Rammed Earth, 18" Solid', 'Ext - Concrete, 10"', 'Ext - 6" Metal Stud, Fiber Cement'
PART = "Int - 2x4 Wood Partition"
THIN = 0.03                     # points this close to a face are left out


def clear():
    for o in list(doc.Objects.d.values()):
        doc.Objects.Delete(o, True)


def zone(style, *line, **more):
    return dict({"style": style, "line": [list(q) for q in line]}, **more)


def wall(pts, zones, openings=(), assembly=FC, height=120):
    clear()
    w = sd.add_wall(doc, lib, sd.line(*pts), height=height, assembly=assembly, zones=zones)
    for st, wd, h, sill in openings:
        sd.add_opening(doc, lib, w, "Window - Fixed" if sill else "Door - Hollow Metal", st, width=wd, height=h, sill=sill)
    return sd.Built(doc, lib, w)


def what(parts):
    """Layer names at a point (metal joints apart), studs and insulation both as Framing."""
    return sorted(p.layer_name for p in parts if p.role != "flashing")


def check(b, label, n=2500):
    """Every point of the wall is in the layer its part has there, and nowhere else."""
    s, Z, rnd = b.s, b.ctx.zoned, random.Random(7)
    crv = b.ctx.curve
    L = crv.GetLength()
    at = [crv.GetLength(sd.G.Interval(0.0, t)) for t in geo.kink_parameters(crv)] + ([0.0, L] if crv.IsClosed else [])
    parts = [c for c in Z.zones if c is not None]
    lo, hi = min(q.d_int for c in parts for q in c.bands), max(q.d_ext for c in parts for q in c.bands)
    bad, seen = collections.Counter(), collections.Counter()
    for _ in range(n):
        x, d, z = rnd.uniform(0.5 * s, L - 0.5 * s), rnd.uniform(lo - 2 * s, hi + 2 * s), rnd.uniform(0.3 * s, b.ctx.height - 4 * s)
        if any(abs(x - k) < 26 * s for k in at) or any(abs(x - o.s) < o.rx + 7 * s and o.rz0 - 9 * s < z < o.rz1 + 14 * s
                                                         or abs(abs(x - o.s) - o.rx) < 4 * s for o in b.ctx.openings):
            continue                                   # corners and the framing of openings: below
        here = [(c, q) for c in parts for q in c.region.strips if q.s0 < x < q.s1 and q.z0 < z < q.z1]
        if len(here) != 1 or min(abs(v) for q in [here[0][1]] for v in (x - q.s0, x - q.s1, z - q.z0, z - q.z1)) < 1.5 * s:
            continue
        band = next((q for q in here[0][0].bands if q.d_int < d < q.d_ext), None)
        if any(min(abs(d - q.d_int), abs(d - q.d_ext)) < THIN * s for c in parts for q in c.bands):
            continue
        got = what(b.at(x / s, d / s, z / s))
        want = [band.name] if band is not None and band.component != "void" else []
        seen[want[0] if want else None] += 1
        if band is not None and band.component == "masonry" and len(got) <= 1:
            continue                                   # joints are recessed; the bricks are counted below
        if band is not None and band.material == "Cold-Formed Steel" and got in ([], want):
            continue                                   # a steel stud is mostly air
        if got != want:
            bad[(tuple(want), tuple(got), here[0][0].assembly_name)] += 1
    assert not bad, (label, bad.most_common(3))
    assert sum(seen.values()) > 0.2 * n and len(seen) > 2, (label, seen)
    for o in b.ctx.openings:
        for _ in range(250):
            x, z = o.s + rnd.uniform(-1, 1) * (0.5 * o.W - 0.2 * s), rnd.uniform(o.z0 + 0.3 * s, o.z1 - 0.2 * s)
            got = b.at(x / s, rnd.uniform(lo, hi) / s, z / s)
            assert not got, (label, "in an opening", [(p.layer_name, p.role) for p in got])
    return b


def roles(b):
    return collections.Counter(p.role for p in b.parts)


# -- one wall, one or more lines, with and without steps -----------------------------------------------------
STRAIGHT = ((0, 0), (20, 0))
STEPS = [(0, 24), (96, 48), (160, 36)]
for low in (RE, CO, BR, LS):
    check(wall(STRAIGHT, [zone(low, (0, 24))]), low + " level")
    check(wall(STRAIGHT, [zone(low, *STEPS)]), low + " stepped")
    check(wall(STRAIGHT[::-1], [zone(low, *STEPS)]), low + " stepped, drawn the other way")
check(wall(STRAIGHT, [zone(RE, (0, 24), (120, 36)), zone(BR, (0, 60), (60, 72))]), "three types")
check(wall(STRAIGHT, [zone(RE, (0, 36), (96, 0), (160, "top"))]), "a base that stops and one that runs up")
check(wall(STRAIGHT, [zone(RE, (0, 30))], assembly=BR), "brick on earth")
check(wall(STRAIGHT, [zone(RE, (0, 24), (100, 110))], assembly=MS), "a low strip over the line")
b = wall(STRAIGHT, [zone(RE, (0, 24), (120, 36), joint="gap", align="exterior")])
assert any(p.role == "flashing" for p in b.parts) and not what(b.at(30, 7.4, 24.4)) and what(b.at(30, 7.4, 25)) == ["Siding"]

# shared studs: one bottom plate at the floor, studs from bottom to top, one gypsum board, no plate at the line
b = check(wall(STRAIGHT, [zone(LS, *STEPS)]), "shared studs")
assert roles(b)["plate"] == 3 and all(p.extra["length"] == 240 for p in b.parts if p.role == "plate")
assert set(p.extra["length"] for p in b.parts if p.role == "stud") == {115.5}
assert sum(p.layer_name == "Gypsum" for p in b.parts) == 1
# other studs: the framed part stands on its own plate, with a stud on both sides of a step
b = check(wall(STRAIGHT, [zone(RE, *STEPS)]), "own plate")
assert roles(b)["plate"] == 9 and sorted(p.extra["length"] for p in b.parts if p.role == "plate") == [64.0] * 3 + [80.0] * 3 + [96.0] * 3
for x, h in ((95.3, 30), (96.7, 60), (159.3, 60), (160.7, 45)):
    assert any(p.role == "stud" for p in b.at(x, 3.2, h)), (x, h)
# a heavy part over a framed one is pointed out
assert any("engineer" in m for m in wall(STRAIGHT, [zone(FC, (0, 36))], assembly=BR).warnings)
assert not any("engineer" in m for m in wall(STRAIGHT, [zone(RE, (0, 36))], assembly=BR).warnings)
# bad settings leave the wall in its own style
b = wall(STRAIGHT, [zone("No such wall", (0, 24))])
assert b.ctx.zoned is None and any("Zones left out" in m for m in b.warnings) and b.parts

# -- windows and doors -----------------------------------------------------------------------------------------
OPS = [(60, 36, 48, 18), (150, 36, 84, 0)]
for low in (RE, BR, LS):
    for ln in ([(0, 36)], [(0, 24), (60, 48), (150, 20)]):
        b = check(wall(STRAIGHT, [zone(low, *ln)], OPS), "window over the line, " + low)
        one = collections.Counter(p.extra.get("opening") for p in b.parts if p.role == "header")
        assert len(one) == 2 and len(set(one.values())) == 1, "one header for each opening"
check(wall(STRAIGHT, [zone(RE, (0, 24), (100, 40))], OPS, assembly=MS), "metal studs")
check(wall(STRAIGHT, [zone(RE, (0, 24))], [(60, 36, 48, 24)]), "sill on the line")
check(wall(STRAIGHT, [zone(RE, (0, 48))], [(60, 36, 24, 24)]), "head at the line")
b = check(wall(STRAIGHT, [zone(BR, (0, 60))], [(60, 36, 24, 8)]), "window in the brick only")
assert roles(b)["lintel"] == 1 and roles(b)["rough_sill"] == 1
b = check(wall(STRAIGHT, [zone(BR, (0, 36))], [(60, 36, 48, 18)]), "brick stops beside the window")
assert roles(b)["lintel"] == 0 and roles(b)["brick_rowlock"] == 1, "a sill, and no lintel where nothing is above"

# -- corners of one line -------------------------------------------------------------------------------------------
HOUSE = ((0, 0), (0, 20), (30, 20), (30, 0), (0, 0))
RING = [(0, 24), (300, 48), (500, 24)]
for pts in (HOUSE, HOUSE[::-1]):
    check(wall(pts, [zone(RE, *RING)], [(120, 36, 48, 18), (400, 36, 48, 18)]), "around a house")
    check(wall(pts, [zone(LS, *RING)], [(120, 36, 48, 18)]), "around a house in stone")


def corner(b, x, y, z):
    return what(b.world(x / 12.0, y / 12.0, z / 12.0))


for turn, label in ((1, "outside corner"), (-1, "inside corner")):
    for ln, tall in (([(0, 24), (240, 48)], 1), ([(0, 48), (240, 24)], 0)):
        b = check(wall(((0, 0), (0, 20), (30 * turn, 20)), [zone(RE, *ln)]), "step at an " + label)
        rnd = random.Random(3)
        for _ in range(700):
            x, y = rnd.uniform(-22, 22) * 1.0, rnd.uniform(214, 262)
            for z in (12, 36, 70):
                assert len(corner(b, x, y, z)) <= 1, (label, ln, x, y, z, corner(b, x, y, z))
# the taller base runs through to the outer face, the siding stops against it
b = wall(((0, 0), (0, 20), (30, 20)), [zone(RE, (0, 24), (240, 48))])
assert corner(b, -7.3, 247, 36) == ["Rammed Earth"] and corner(b, -7.3, 238, 36) == ["Siding"] and corner(b, -12, 247, 36) == []
assert corner(b, -12, 247, 12) == ["Rammed Earth"] and corner(b, -7.3, 247, 70) == ["Siding"]
# with shared studs only the outside changes: brick on the taller side, siding up to it, studs around the corner
b = wall(((0, 0), (0, 20), (30, 20)), [zone(BR, (0, 24), (240, 48))])
xs = [p for m, g in b.solids if isinstance(g, sd.MeshBricks) and m.role == "brick" for p in g.v]
assert abs(min(x for x, y, z in xs if z > 25 / 12.0 and y > 20.6) * 12 + 7.53125) < 1e-3, "the brick stops flush with the siding"
assert corner(b, -7.3, 244, 36) == ["Siding"] and corner(b, -3, 243, 36) == ["Framing"]

# siding over the upper part leaves the lower one free, right up to a corner of the line
clear()
w = sd.add_wall(doc, lib, sd.line((0, 11), (0, 0), (-14, 0)), height=108, assembly=FC,
                zones=[zone(RE, (0, 36), (84, 66), (180, 36), align="exterior", joint="gap")],
                extras=[{"component": "siding", "name": "Siding (exterior)", "options": {"style": "Vertical Shiplap 1x6", "face": "exterior"}}])
sd.add_opening(doc, lib, w, "Window - Fixed", 236, width=60, height=60, sill=20)
b = sd.Built(doc, lib, w)
own = [g for p, g in b.solids if p.role == "siding"]
low = [v for g in own for v in g.v if v[2] < 35 / 12.0]
assert own and not low, ("siding in front of the earth", len(low), low[:3])
assert abs(min(v[2] for g in own for v in g.v) * 12 - 36.75) < 0.1, "the shadow gap stays open"

# the metal that lines a window in a stone or brick base stops with the stone
b = wall(((0, 0), (20, 0)), [zone(LS, (0, 30))], [(120, 60, 60, 20)])
lined = [g.box() for p, g in b.solids if p.role == "closure"]
assert len(lined) == 2 and max(q[5] for q in lined) * 12 < 30.01, lined

# -- walls that meet ---------------------------------------------------------------------------------------------------
A, B = ((0, 0), (20, 0)), ((20, 0), (20, -15))
at = lambda h: (lambda z: RE if h is not None and z < h else FC)


def meet(label, box, *walls, other=None):
    """At every height the corner is the one plain walls of the types there make."""
    def build(rows):
        clear()
        ws = [sd.add_wall(doc, lib, sd.line(*p), height=120, assembly=a, reference="interior_face", **({"zones": z} if z else {})) for p, a, z in rows]
        return [sd.Built(doc, lib, w) for w in ws]
    real = build([(p, a, [zone(RE, (0, h))] if h else None) for p, a, h in walls])
    for z in (12, 30, 61):
        plain = build([(p, RE if h and z < h else a, None) for p, a, h in walls])
        rnd = random.Random(11)
        bad = collections.Counter()
        for _ in range(500):
            x, y = rnd.uniform(box[0], box[1]), rnd.uniform(box[2], box[3])
            got, want = [sorted(sum((what(b.world(x, y, z / 12.0)) for b in bs), [])) for bs in (real, plain)]
            if got != want and not set(got + want) <= {"Framing"}:          # studs have places of their own
                bad[(tuple(got), tuple(want))] += 1
        assert not bad, (label, z, bad.most_common(3))


meet("same line on both walls", (18, 22, -2.5, 2.5), (A, FC, 24), (B, FC, 24))
meet("a base on one wall", (18, 22, -2.5, 2.5), (A, FC, 24), (B, FC, None))
meet("a base on the other wall", (18, 22, -2.5, 2.5), (A, FC, None), (B, FC, 24))
meet("two heights", (18, 22, -2.5, 2.5), (A, FC, 24), (B, FC, 40))
meet("two heights at an inside corner", (17, 22, -2.5, 2.5), (A, FC, 24), (((20, 0), (20, 15)), FC, 40))
meet("two heights end to end", (18, 22, -1, 2.5), (A, FC, 24), (((20, 0), (40, 0)), FC, 40))
meet("a partition", (9, 11, -2, 2.5), (A, FC, 24), (((10, 0), (10, -10)), PART, None))
meet("a wall coming in from outside", (8, 12, -1, 3), (A, FC, None), (((10, 10), (10, 0)), FC, 24))
print("test_zones_build: OK")
