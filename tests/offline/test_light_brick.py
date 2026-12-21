"""Light brick (components/brickmesh.py) against the separate bricks it replaces: the same bricks, joints and
weeps in the same places, watertight meshes, bed joints that stop at openings, corners and joins.

    python tests/offline/test_light_brick.py
"""
import math
from collections import Counter

import brickdoc as bd

doc, lib = bd.install()
from mindcanvas import schedule, meta
from mindcanvas.components import brickmesh as bm, masonry

G = bd.G
WINDOW, DOOR = "Window - Fixed", "Door - Hollow Metal"
STEEL = 'Ext - Brick Veneer / 6" Metal Stud'
Q = 2e4                                           # faces are compared to 1/1600 in.


def key(faces):
    """A solid as a set of points (order and starting corner don't matter)."""
    return frozenset(tuple(int(round(c * Q)) for c in p) for f in faces for p in f)


def close(a, b):
    return len(a) == len(b) and all(any(max(abs(x - y) for x, y in zip(p, q)) <= 1 for q in b) for p in a)


def units_of(ctx, band):
    """What the light build merges, before it does."""
    v = masonry.layout(ctx, band)
    v.light = True
    return [u for u in v._parts() if isinstance(u, bm.Unit)]


def wall(curve, **prm):
    """A wall by itself: nothing left over from another test joins it."""
    for o in list(doc.Objects.d.values()):
        doc.Objects.Delete(o, True)
    return bd.add_wall(doc, lib, curve, **prm)


def compare(label, w, **options):
    _, sep = bd.veneer_parts(doc, lib, w, "separate", **options)
    ctx, light = bd.veneer_parts(doc, lib, w, "light", **options)
    bands = [b for b in ctx.bands if b.component == "masonry"]
    units = [u for b in bands for u in units_of(ctx, b)]
    old = [(p.role, p.material, key(bd.unit_faces(p))) for p in sep if p.block is not None and p.role != "brick_tie"]
    new = [(u.role, u.material, key(u.faces)) for u in units if u.role != "mortar_bed"]
    assert Counter(o[:2] for o in old) == Counter(n[:2] for n in new), (label, Counter(o[0] for o in old), Counter(n[0] for n in new))
    left = Counter(n for n in new)
    odd = []
    for o in old:
        if left.get(o):
            left[o] -= 1
        else:
            odd.append(o)
    rest = [n for n, c in left.items() for _ in range(c)]
    for o in odd:                                  # rounding: the same solid within one step
        m = next((n for n in rest if n[:2] == o[:2] and close(o[2], n[2])), None)
        assert m is not None, (label, "missing", o[0], sorted(o[2])[:2])
        rest.remove(m)
    # what reaches Rhino: every unit is in a mesh, in place, closed, faces outward
    meshes = [p for p in light if isinstance(p.geometry, bd.Mesh)]
    assert all(p.geometry.IsClosed for p in meshes), label
    assert all(p.block is None for p in light), label
    q = lambda pts: Counter(tuple(int(round(c * 2000)) for c in p) for p in pts)          # 1/170 in.
    got = q(v for p in meshes if p.role != "brick_tie" for v in p.geometry.Vertices)
    lost = q(p for u in units for f in u.faces for p in f) - got
    assert sum(lost.values()) <= 0.02 * sum(got.values()), (label, "points out of place", sum(lost.values()))
    assert all(u.volume() > 0 for u in units), label
    n = Counter()
    for p in meshes:
        for r, (k, v, a) in p.extra["units"].items():
            n[r] += k
    want = Counter(u.role for u in units)
    ties = sum(1 for p in sep if p.role == "brick_tie")
    assert n.pop("brick_tie", 0) == ties, label
    assert n == want, (label, n, want)
    assert not any("light" in w for w in ctx.warnings), ctx.warnings
    # bed joints: under every course, inside the brick's depth, not one inside an opening
    for b in bands:
        v = masonry.layout(ctx, b)
        beds = [u for u in units_of(ctx, b) if u.role == "mortar_bed"]
        zs = set(round(min(p[2] for f in u.faces for p in f), 6) for u in beds)
        gone = [c for c in v.courses if c.bed > v.eps and round(c.z, 6) not in zs]
        assert not gone, (label, gone)
        for mo in v.mos:
            for u in beds:
                pts = [mo.op.local(G.Point3d(*p)) for f in u.faces for p in f]
                zm = 0.5 * (min(p[2] for p in pts) + max(p[2] for p in pts))
                if not (mo.z_support < zm < mo.z_top) or min(abs(p[1]) for p in pts) > abs(v.y_face) + ctx.u(24) + mo.op.sag:
                    continue
                e = ctx.u(1.0 / 16)
                inside = [p for p in pts if -mo.hx + e < p[0] < mo.hx - e and abs(p[1]) < ctx.u(30)]
                across = min(p[0] for p in pts) < -mo.hx - e and max(p[0] for p in pts) > mo.hx + e
                assert not inside, (label, mo.op.name, zm)
                assert not across or not leg_straight(v), (label, "a bed joint runs through " + mo.op.name)
    faces = sum(p.geometry.Faces.Count for p in meshes)
    print("  {:<34} {:>6} objects -> {:<3} {:>7} faces".format(label, len(sep), len(light), faces))
    return ctx, sep, light, units


def leg_straight(v):
    return len(v.legs) == 1 and v.legs[0].straight


def bed_volume(units, s):
    return sum(u.volume() for u in units if u.role == "mortar_bed") / s ** 3


def test_straight():
    w = wall(bd.line((20, 0), (0, 0)))
    ctx, sep, light, units = compare("straight 20' x 10'", w)
    assert len(sep) > 2500 and len(light) == 5, (len(sep), len(light))
    v = masonry.layout(ctx, ctx.bands[0])
    want = 240 * (3.625 - 0.0625) * v.bed0 / ctx.s * len(v.courses)
    assert abs(bed_volume(units, ctx.s) - want) < 1e-3 * want
    # rows are made once: courses repeat two by two
    brick = [b for b in bm.bunches(units, ctx.s) if b.role == "brick"][0]
    assert len(brick.rows) == 2 and len(brick.rows[0].zs) in (22, 23), [r.zs for r in brick.rows]


def test_bonds_and_bricks():
    w = wall(bd.line((8, 0), (0, 0)), height=48)
    for bond in masonry.BONDS:
        compare("bond " + bond, w, bond=bond)
    for brick in masonry.BRICKS:
        compare("brick " + brick, w, brick=brick)
    for tool in masonry.TOOLING:
        compare("joint " + tool, w, tooling=tool)
    compare("soldier base, rowlock top", w, courses=[{"type": "soldier", "at": "bottom"}, {"type": "rowlock", "at": "top"}])


def test_corners():
    w = wall(bd.line((0, 0), (12, 0), (12, 8), (20, 8)), height=60)
    ctx, _, _, units = compare("two corners, in and out", w)
    # the miter shares out the strip exactly: its area is the outline of the offset strip
    v = masonry.layout(ctx, ctx.bands[0])
    y = (v.y_face - v.recess, v.y_face - v.D)
    area = abs(_strip_area([(0, 0), (12, 0), (12, 8), (20, 8)], *y))
    one = bed_volume(units, 1.0) / sum(c.bed for c in v.courses)
    assert abs(one - area) < 1e-6, (one, area)
    house = [(0, 0), (0, 24), (36, 24), (36, 0), (0, 0)]
    ctx, sep, light, units = compare("house 36' x 24'", wall(bd.line(*house)))
    v = masonry.layout(ctx, ctx.bands[0])
    a, b = 36 + 2 * (v.y_face - v.recess), 24 + 2 * (v.y_face - v.recess)
    c, d = 36 + 2 * (v.y_face - v.D), 24 + 2 * (v.y_face - v.D)
    assert abs(bed_volume(units, 1.0) / sum(q.bed for q in v.courses) - (a * b - c * d)) < 1e-6
    compare("45 degree corner", wall(bd.line((0, 0), (8, 0), (14, 6)), height=60))


def _strip_area(pts, y0, y1):
    a = [bd.PL([G.Point3d(x, y, 0) for x, y in pts]).Offset(None, -d, 0, None)[0].P for d in (y0, y1)]
    ring = a[0] + a[1][::-1]
    return 0.5 * sum(p.X * q.Y - q.X * p.Y for p, q in zip(ring, ring[1:] + ring[:1]))


def test_openings():
    w = wall(bd.line((20, 0), (0, 0)))
    bd.add_opening(doc, lib, w, WINDOW, 60, width=36, height=40, sill=39.625)
    bd.add_opening(doc, lib, w, DOOR, 150, width=36, height=84)
    for head in ("none", "soldier"):
        for o in doc.Objects.FindByUserString("mc.host", str(w.Id), True):
            p = meta.params(o)
            meta.write_driver(doc, o, "opening", meta.get(o, meta.ASSEMBLY), dict(p, head=head))
        ctx, sep, light, units = compare("window + door, head " + head, w)
        assert not ctx.warnings or all("stud" in m or "lintel" in m.lower() for m in ctx.warnings), ctx.warnings
        tagged = [p for p in light if p.extra.get("opening") and isinstance(p.geometry, bd.Mesh)]
        assert any(p.role == "brick_rowlock" or p.role == "brick" for p in tagged), "the sill is not tagged with its window"
        # each lintel takes its bearing out of the bed joint it sits in
        v = masonry.layout(ctx, ctx.bands[0])
        for mo in v.mos:
            z = v.courses[mo.k_head].z
            for u in units:
                if u.role == "mortar_bed" and abs(min(p[2] for f in u.faces for p in f) - z) < 1e-9:
                    xs = [mo.op.local(G.Point3d(*p))[0] for f in u.faces for p in f]
                    e = mo.hx + mo.bearing
                    assert max(xs) <= -e + 1e-6 or min(xs) >= e - 1e-6, (mo.op.name, min(xs), max(xs), e)


def test_curves():
    P = lambda x, y: G.Point3d(x, y, 0)
    arc = bd.Arc(P(0, 0), 15, math.radians(150), math.radians(120), -1)
    ctx, _, _, units = compare("arc, brick outside", wall(arc, height=60))
    v = masonry.layout(ctx, ctx.bands[0])
    r0, r1 = 15 + v.y_face - v.recess, 15 + v.y_face - v.D
    want = 0.5 * (r0 ** 2 - r1 ** 2) * math.radians(120)
    got = bed_volume(units, 1.0) / sum(c.bed for c in v.courses)
    assert abs(got - want) < 0.002 * want, (got, want)
    compare("arc, brick inside the curve", wall(bd.Arc(P(0, 0), 15, 0, math.radians(120), 1), height=60))
    compare("round wall", wall(bd.Arc(P(0, 0), 8, 0, 2 * math.pi, -1), height=60))
    w = wall(bd.Arc(P(0, 0), 15, math.radians(150), math.radians(120), -1), height=108)
    bd.add_opening(doc, lib, w, WINDOW, 120, width=36, height=40, sill=39.625)
    ctx, _, _, units = compare("arc with a window", w)
    w = wall(bd.Arc(P(0, 0), 10, 0, 2 * math.pi, -1), height=108)
    for st in (20, 300):                             # one near the curve's seam
        bd.add_opening(doc, lib, w, WINDOW, st, width=36, height=40, sill=39.625)
    compare("round wall with windows", w)


def test_joins():
    a = wall(bd.line((120, 0), (100, 0)), height=60)
    b = bd.add_wall(doc, lib, bd.line((120, 12), (120, 0)), height=60)
    for w in (a, b):
        ctx, _, _, _ = compare("joined at a corner", w)
        assert ctx.joins is not None and ctx.joins.ends, "the walls did not join"


def test_two_sided():
    from mindcanvas import stack
    w = wall(bd.line((210, 0), (200, 0)), height=60)
    layers = stack.current(lib, w)
    brick = [s for _, s in stack.catalog(lib) if lib.resolve_layer(s).get("component") == "masonry"][0]
    air = [s for l, s in stack.catalog(lib) if l.startswith("Preset:") and s.get("component") == "void"][0]
    layers = stack.insert(stack.replace(layers, len(layers) - 1, brick), len(layers) - 1, air)
    p = meta.params(w)
    meta.write_driver(doc, w, "wall", bd.BRICK, dict(p, layers=layers))
    ctx, _, light, _ = compare("brick on both faces", w)
    assert sum(1 for x in light if x.role == "brick") == 2


def test_far_from_origin():
    w = wall(bd.line((3100020, 13800000), (3100000, 13800000)), height=48)
    _, light = bd.veneer_parts(doc, lib, w, "light")
    m = [p.geometry for p in light if p.role == "brick"][0]
    assert m.IsClosed and m.Vertices.Count == 4 * m.Faces.Count


def test_rhino_refuses():
    """Rhino hands back an incomplete mesh: the wall gets its separate bricks and says so."""
    w = wall(bd.line((308, 0), (300, 0)), height=48)
    n = len(bd.veneer_parts(doc, lib, w, "separate")[1])
    bd.Mesh.append_drops = 1
    try:
        ctx, ps = bd.veneer_parts(doc, lib, w, "light")
    finally:
        bd.Mesh.append_drops = 0
    assert len(ps) == n, (len(ps), n)
    assert sum("separate bricks" in m for m in ctx.warnings) == 1 and any("one by one" in m for m in ctx.warnings), ctx.warnings


def test_design_and_schematic():
    w = wall(bd.line((408, 0), (400, 0)), height=48, lod="design")
    _, light = bd.veneer_parts(doc, lib, w, "light")
    assert [p.role for p in light] == ["brick"], [p.role for p in light]
    w = wall(bd.line((408, 0), (400, 0)), height=48, lod="schematic")
    _, light = bd.veneer_parts(doc, lib, w, "light")
    assert [p.role for p in light] == ["masonry"]


def test_schedule():
    """MCSchedule counts the same bricks and joints either way."""
    from mindcanvas import engine
    from mindcanvas.components.base import Part
    w = wall(bd.line((520, 0), (500, 0)), height=96)
    vol = lambda faces: bm.Unit(faces, None, None).volume()
    schedule._volume = lambda g: 0.0 if not isinstance(g, tuple) else vol(g[0])
    tables = []
    for build in ("separate", "light"):
        ctx, ps = bd.veneer_parts(doc, lib, w, build)
        for p in ps:
            if p.block is not None and p.role != "brick_tie":
                p.geometry, p.block = (bd.unit_faces(p),), None
            engine._bake(doc, ctx, p, w.Id, 0)
        tables.append(dict(((r["material"], r["role"]), r) for r in schedule.takeoff(doc, [w.Id])))
        engine.delete_parts(doc, w.Id)
    a, b = tables
    assert set(a) == set(b), (sorted(a), sorted(b))
    for k in a:
        assert a[k]["count"] == b[k]["count"], (k, a[k], b[k])
        if k[1].startswith("brick") and k[1] != "brick_tie" or k[1] in ("mortar_head", "weep"):
            assert abs(a[k]["volume_ft3"] - b[k]["volume_ft3"]) < 1e-4 * a[k]["volume_ft3"] + 1e-5, (k, a[k], b[k])
    assert abs(a[("Mortar", "mortar_bed")]["area_ft2"] - b[("Mortar", "mortar_bed")]["area_ft2"]) < 0.1


def test_existing_walls():
    """MCLightBrick: only the bricks change, a failure leaves them alone, one undo step for all walls."""
    from mindcanvas import brickswap, engine
    from mindcanvas.cmd import lightbrick
    bd.only_brick()
    w = wall(bd.line((20, 0), (0, 0)), overrides={"Brick Veneer": {"build": "separate"}, "Gypsum": {"x": 1}})
    bd.add_opening(doc, lib, w, WINDOW, 60, width=36, height=40, sill=39.625)
    plain = bd.add_wall(doc, lib, bd.line((60, 0), (50, 0)), assembly="Int - 2x4 Wood Partition")
    for d in (w, plain):
        engine.build(doc, d.Id, lib, joined=False)
    ids = lambda: set(str(o.Id) for o in meta.parts_of(doc, w.Id))
    brick = lambda: set(str(o.Id) for o in brickswap.old_parts(doc, w.Id))
    start, old = ids(), brick()
    assert len(old) > 2000 and [str(d.Id) for d in brickswap.walls(doc, "light")] == [str(w.Id)]
    before = meta.params(w)

    def kept(why):
        r = brickswap.swap(doc, lib, doc.Objects.FindId(w.Id), "light")
        assert r.problem and why in r.problem and not r.changed, r.problem
        assert ids() == start and meta.params(doc.Objects.FindId(w.Id)) == before, "the old bricks did not survive: " + why

    bd.Mesh.append_drops = 1                         # Rhino loses faces
    kept("light")
    bd.Mesh.append_drops = 0
    doc.Objects.refuse = lambda a: a.d.get("mc.role") == "brick_tie"
    kept("could not add")
    doc.Objects.refuse = None
    last = max(old)
    doc.Objects.locked = lambda o: str(o.Id) == last  # a locked layer
    kept("locked")
    doc.Objects.locked = None

    n = len(doc.records)
    out = lightbrick.change(doc, lib, brickswap.walls(doc, "light"), "light")
    assert len(out) == 1 and out[0].changed and out[0].before == len(old) and out[0].after < 10, vars(out[0])
    assert len(doc.records) == n + 1 and doc.open is None and doc.Views.RedrawEnabled
    assert start - old <= ids() and not (old & ids()), "something else than the bricks changed"
    p = meta.params(doc.Objects.FindId(w.Id))
    assert p["overrides"] == {"Gypsum": {"x": 1}}, p
    assert not brickswap.walls(doc, "light")
    assert "already" in brickswap.swap(doc, lib, doc.Objects.FindId(w.Id), "light").problem
    print("  " + lightbrick.summary(out, "light", 0.0))
    # a rebuild gives the same light bricks, and separate ones come back when asked for
    engine.build(doc, w.Id, lib, joined=False)
    assert len(brick()) == out[0].after
    r = brickswap.swap(doc, lib, doc.Objects.FindId(w.Id), "separate")
    assert r.changed and r.after == len(old), vars(r)
    assert meta.params(doc.Objects.FindId(w.Id))["overrides"]["Brick Veneer"] == {"build": "separate"}


def test_cut_of_a_light_wall():
    """A cut through one mesh gives a region per brick, holes stay with their solid, loose pieces are joined."""
    from mindcanvas.drawing import cut
    P = lambda x, y: G.Point3d(x, y, 0)
    sq = lambda x, y, a: [(x, y), (x + a, y), (x + a, y + a), (x, y + a), (x, y)]
    loops = sorted([sq(0, 0, 4), sq(1, 1, 2), sq(5, 0, 1), sq(5, 1, 1), sq(1.5, 1.5, 1)], key=lambda l: -abs(cut.shoelace(l)))
    got = sorted(len(g) for g in cut.islands(loops))
    assert got == [1, 1, 1, 2], got                  # a frame with its hole, the island in it, two bricks that touch
    a, b, c, d = P(0, 0), P(1, 0), P(1, 1), P(0, 1)
    closed, opened = cut.stitch([[a, b], [c, b], [d, c], [d, a], [P(5, 0), P(6, 0)], [P(7, 0), P(6, 0)]], 1e-6)
    assert len(closed) == 1 and len(closed[0]) == 5 and len(opened) == 1 and len(opened[0]) == 3, (closed, opened)


if __name__ == "__main__":
    for n, f in sorted(globals().copy().items()):
        if n.startswith("test_") and callable(f):
            print(n)
            f()
    print("LIGHT BRICK OK")
