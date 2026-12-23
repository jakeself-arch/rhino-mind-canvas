"""Light brick (components/brickmesh.py) against the separate bricks it replaced (tests/old_brick.py): the same
bricks, joints and weeps in the same places, watertight bricks, no face missing that could be seen, bed joints that
stop at openings, corners and joins.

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
    return [u for u in masonry.layout(ctx, band)._pieces() if isinstance(u, bm.Unit)]


def wall(curve, **prm):
    """A wall by itself: nothing left over from another test joins it."""
    for o in list(doc.Objects.d.values()):
        doc.Objects.Delete(o, True)
    return bd.add_wall(doc, lib, curve, **prm)


def compare(label, w, **options):
    _, sep = bd.veneer_parts(doc, lib, w, old=True, **options)
    ctx, light = bd.veneer_parts(doc, lib, w, **options)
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
    for p in meshes:                               # only the plain head joints are open: one face each
        strips = p.role == "mortar_head" and "depth" in p.extra
        assert p.geometry.IsClosed != strips, (label, p.role)
        assert not strips or p.geometry.Faces.Count == p.extra["units"]["mortar_head"][0], label
    assert all(u.role == "mortar_head" for u in units if u.front is not None), label
    assert not any(p.role == "brick_tie" for p in light), label
    assert all(p.block is None for p in light), label
    q = lambda pts: Counter(tuple(int(round(c * 2000)) for c in p) for p in pts)          # 1/170 in.
    got = q(v for p in meshes for v in p.geometry.Vertices)
    for p in q(p for u in units for f in u.seen() for p in f):       # (a step either way: rounding)
        assert p in got or any((p[0] + i, p[1] + j, p[2] + k) in got for i in (-1, 0, 1) for j in (-1, 0, 1)
                               for k in (-1, 0, 1)), (label, "a point is out of place", p)
    assert all(u.volume() > 0 for u in units), label
    n = Counter()
    for p in meshes:
        for r, (k, v, a) in p.extra["units"].items():
            n[r] += k
    want = Counter(u.role for u in units)
    assert n == want, (label, n, want)
    assert not any("mesh" in w or "ties" in w for w in ctx.warnings), ctx.warnings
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
    whole = sum(len(u.faces) for u in units)
    print("  {:<34} {:>6} objects -> {:<3} {:>7} faces (all of them: {})".format(
        label, len(sep), len(light), faces, whole))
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


def test_weep_vents():
    """A vent is never taller than in brick: in tall blocks it would be a black stripe at every joint. The joint goes on
    in mortar over it, up to the top of the block."""
    stone, arc = "Ext - Limestone Veneer / 2x6 Wood", bd.Arc(G.Point3d(0, 0, 0), 15, math.radians(150), math.radians(120), -1)
    for name, tall in ((stone, 11.625), (bd.BRICK, 2.25)):
        for crv in (bd.line((0, 0), (24, 0)), arc):
            w = wall(crv, height=60, assembly=name)
            ctx = bd.context(doc, lib, w)
            s = ctx.s
            band = next(b for b in ctx.bands if b.component == "masonry")
            at = lambda u, i: [p[i] for f in u.faces for p in f]
            box = lambda u: [min(at(u, i)) for i in (0, 1, 2)] + [max(at(u, i)) for i in (0, 1, 2)]
            us = [(u, box(u)) for u in units_of(ctx, band)]
            vents = [b for u, b in us if u.role == "weep"]
            assert len(vents) > 5 and max(b[5] - b[2] for b in vents) <= 3.5 * s, (name, max(b[5] - b[2] for b in vents) / s)
            for b in vents if tall > 3 else []:
                over = [h for u, h in us if u.role == "mortar_head" and u.front is None and abs(h[2] - b[5]) < 0.01 * s
                        and all(h[i] < b[i + 3] and h[i + 3] > b[i] for i in (0, 1))]
                assert len(over) == 1 and abs(over[0][5] - b[2] - tall * s) < 0.01 * s, (name, b, over)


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
    _, light = bd.veneer_parts(doc, lib, w)
    m = [p.geometry for p in light if p.role == "brick"][0]
    assert m.IsClosed and m.Vertices.Count == 4 * m.Faces.Count


def test_nothing_seen_is_missing():
    """The sides, top and bottom a head joint leaves out all lie against a brick or a bed joint."""
    def box(u):
        ps = [p for f in u.faces for p in f]
        return [f(p[i] for p in ps) for f in (min, max) for i in (0, 1, 2)]

    def check(label, w):
        ctx, _ = bd.veneer_parts(doc, lib, w)
        units = units_of(ctx, ctx.bands[0])
        cells = {}
        for u in units:
            b = box(u)
            for x in range(int(b[0] // 1), int(b[3] // 1) + 1):
                for y in range(int(b[1] // 1), int(b[4] // 1) + 1):
                    for z in range(int(b[2] // 1), int(b[5] // 1) + 1):
                        cells.setdefault((x, y, z), []).append((u, b))
        e, n = ctx.u(1.0 / 32), 0
        for u in units:
            if u.front is None:
                continue
            n += 1
            b = box(u)
            seen = u.seen()[0]
            for f in u.faces:
                m = [sum(p[i] for p in f) / 4.0 for i in (0, 1, 2)]
                out = [0.0 if b[i] + e < m[i] < b[i + 3] - e else (1.0 if m[i] > 0.5 * (b[i] + b[i + 3]) else -1.0) for i in (0, 1, 2)]
                if f is seen:
                    assert out[0] * u.front[0] + out[1] * u.front[1] > 0.99, (label, "the front is not the front")
                    continue
                if out[0] * u.front[0] + out[1] * u.front[1] < -0.99:
                    continue                       # the back, against the air space
                for p in [m] + [[m[i] + 0.9 * (q[i] - m[i]) for i in (0, 1, 2)] for q in f]:
                    p = [p[i] + e * out[i] for i in (0, 1, 2)]
                    near = cells.get(tuple(int(c // 1) for c in p), ())
                    assert any(v is not u and all(c[i] <= p[i] <= c[i + 3] for i in (0, 1, 2)) for v, c in near), (label, m, out)
        heads = sum(1 for u in units if u.role == "mortar_head")
        assert n > 0.85 * heads, (label, n, heads)
        print("  {:<34} {} of {} head joints show their front only".format(label, n, heads))

    w = wall(bd.line((20, 0), (0, 0)))
    bd.add_opening(doc, lib, w, WINDOW, 60, width=36, height=40, sill=39.625)
    bd.add_opening(doc, lib, w, WINDOW, 200, width=30, height=37, sill=30, head="soldier")       # off the coursing
    bd.add_opening(doc, lib, w, DOOR, 135, width=36, height=84)
    check("wall with windows and a door", w)
    check("house", wall(bd.line((0, 0), (0, 24), (36, 24), (36, 0), (0, 0)), height=60))
    for bond in ("flemish", "third", "stack"):
        w = wall(bd.line((20, 0), (0, 0)), height=60, overrides={"Brick Veneer": {"bond": bond}})
        check("bond " + bond, w)


def test_rhino_refuses():
    """Rhino hands back an incomplete mesh: another way of making it is tried, and the wall is the same."""
    w = wall(bd.line((308, 0), (300, 0)), height=48)
    good = [(p.role, len(p.geometry.Faces)) for p in bd.veneer_parts(doc, lib, w)[1] if isinstance(p.geometry, bd.Mesh)]
    for arrays_only in (True, False):
        bd.Mesh.append_drops, bd.Mesh.drops_arrays_only = 1, arrays_only
        try:
            ctx, ps = bd.veneer_parts(doc, lib, w)
        finally:
            bd.Mesh.append_drops, bd.Mesh.drops_arrays_only = 0, False
        assert [(p.role, len(p.geometry.Faces)) for p in ps if isinstance(p.geometry, bd.Mesh)] == good
        assert not any("mesh" in m for m in ctx.warnings), ctx.warnings


def test_older_assemblies():
    """Options and extras of the old brick are read without a word and build light."""
    w = wall(bd.line((8, 0), (0, 0)), height=48)
    a = [(p.role, p.extra.get("units")) for p in bd.veneer_parts(doc, lib, w)[1]]
    ctx, ps = bd.veneer_parts(doc, lib, w, build="separate", ties={"spacing_v": 16, "spacing_h": 24, "first": 16})
    assert [(p.role, p.extra.get("units")) for p in ps] == a and not any("ties" in m for m in ctx.warnings), ctx.warnings
    from mindcanvas import components
    from mindcanvas.components.base import LayerBand
    spec = {"name": "Ties", "component": "brick_ties", "material": "Brick Tie", "options": {"spacing_v": 16}}
    assert components.get("brick_ties").build(ctx, LayerBand(-1, spec, 0.0, 0.0)) == []
    assert "Brick Tie" in lib.data["materials"], "older models still use that material"


def test_design_and_schematic():
    w = wall(bd.line((408, 0), (400, 0)), height=48, lod="design")
    _, light = bd.veneer_parts(doc, lib, w)
    assert [p.role for p in light] == ["brick"], [p.role for p in light]
    w = wall(bd.line((408, 0), (400, 0)), height=48, lod="schematic")
    _, light = bd.veneer_parts(doc, lib, w)
    assert [p.role for p in light] == ["masonry"]


def test_counting_pieces():
    """tests/brickparts.py, which the tests in Rhino use, finds every brick and joint in the meshes again."""
    import brickparts
    from mindcanvas import engine
    bd.only_brick()
    w = wall(bd.line((20, 0), (0, 0)))
    bd.add_opening(doc, lib, w, WINDOW, 60, width=36, height=40, sill=39.625, head="soldier")
    engine.build(doc, w.Id, lib, joined=False)
    ctx = bd.context(doc, lib, w)
    units = units_of(ctx, ctx.bands[0])
    n = brickparts.roles(doc, w.Id)
    n["mortar_bed"] -= 1                           # the wedge under the sill is a part of its own
    assert all(n[r] == k for r, k in Counter(u.role for u in units).items()), n
    for kind, mine in (("brick", lambda u: u.role.startswith("brick")), ("weep", lambda u: u.role == "weep"),
                       ("mortar_head", lambda u: u.front is not None),
                       ("mortar", lambda u: u.role.startswith("mortar") and u.front is None)):
        ps, us = brickparts.pieces(doc, w.Id, kind), [u for u in units if mine(u)]
        assert len(ps) == len(us), (kind, len(ps), len(us))
        a, b = sum(p.volume for p in ps), sum(u.volume() for u in us)
        assert abs(a - b) < 1e-6 * b, (kind, a, b)


def test_schedule():
    """MCSchedule counts the same bricks and joints in an old wall and a light one."""
    from mindcanvas import engine
    w = wall(bd.line((520, 0), (500, 0)), height=96)
    vol = lambda faces: bm.Unit(faces, None, None).volume()
    schedule._volume = lambda g: 0.0 if not isinstance(g, tuple) else vol(g[0])
    tables = []
    for old in (True, False):
        ctx, ps = bd.veneer_parts(doc, lib, w, old)
        for p in ps:
            if p.role == "brick_tie":
                continue
            if p.block is not None:
                p.geometry, p.block = (bd.unit_faces(p),), None
            engine._bake(doc, ctx, p, w.Id, 0)
        tables.append(dict(((r["material"], r["role"]), r) for r in schedule.takeoff(doc, [w.Id])))
        engine.delete_parts(doc, w.Id)
    a, b = tables
    assert set(a) == set(b), (sorted(a), sorted(b))
    for k in a:
        assert a[k]["count"] == b[k]["count"], (k, a[k], b[k])
        if k[1].startswith("brick") or k[1] in ("mortar_head", "weep"):
            assert abs(a[k]["volume_ft3"] - b[k]["volume_ft3"]) < 1e-4 * a[k]["volume_ft3"] + 1e-5, (k, a[k], b[k])
    assert abs(a[("Mortar", "mortar_bed")]["area_ft2"] - b[("Mortar", "mortar_bed")]["area_ft2"]) < 0.1


def test_existing_walls():
    """MCLightBrick on a wall from an older model: only the bricks change, a failure leaves them alone, one undo step for all walls."""
    import old_brick
    from mindcanvas import brickswap, engine
    from mindcanvas.cmd import lightbrick
    bd.only_brick()
    w = wall(bd.line((20, 0), (0, 0)), overrides={"Brick Veneer": {"build": "separate"}, "Gypsum": {"x": 1}})
    bd.add_opening(doc, lib, w, WINDOW, 60, width=36, height=40, sill=39.625)
    plain = bd.add_wall(doc, lib, bd.line((60, 0), (50, 0)), assembly="Int - 2x4 Wood Partition")
    new = bd.add_wall(doc, lib, bd.line((90, 0), (80, 0)))
    with old_brick.building():
        for d in (w, plain):
            engine.build(doc, d.Id, lib, joined=False)
    engine.build(doc, new.Id, lib, joined=False)
    ids = lambda: set(str(o.Id) for o in meta.parts_of(doc, w.Id))
    brick = lambda: set(str(o.Id) for o in brickswap.old_parts(doc, w.Id))
    start, old = ids(), brick()
    assert any(meta.get(o, meta.ROLE) == "brick_tie" for o in brickswap.old_parts(doc, w.Id))
    assert len(old) > 2000 and [str(d.Id) for d in brickswap.walls(doc)] == [str(w.Id)]
    before = meta.params(w)

    def kept(why):
        r = brickswap.swap(doc, lib, doc.Objects.FindId(w.Id))
        assert r.problem and why in r.problem and not r.changed, r.problem
        assert ids() == start and meta.params(doc.Objects.FindId(w.Id)) == before, "the old bricks did not survive: " + why

    bd.Mesh.broken = True                            # Rhino makes no mesh, whichever way it is asked
    kept("could not be made")
    try:                                             # a plain rebuild keeps them too
        engine.build(doc, w.Id, lib, joined=False)
        raise AssertionError("the rebuild did not fail")
    except bm.LightError:
        assert ids() == start
    bd.Mesh.broken = False
    doc.Objects.refuse = lambda a: a.d.get("mc.role") == "mortar"
    kept("could not add")
    doc.Objects.refuse = None
    last = max(old)
    doc.Objects.locked = lambda o: str(o.Id) == last  # a locked layer
    kept("locked")
    doc.Objects.locked = None

    n = len(doc.records)
    out = lightbrick.change(doc, lib, brickswap.walls(doc))
    assert len(out) == 1 and out[0].changed and out[0].before == len(old) and out[0].after < 10, vars(out[0])
    assert len(doc.records) == n + 1 and doc.open is None and doc.Views.RedrawEnabled
    assert start - old <= ids() and not (old & ids()), "something else than the bricks changed"
    p = meta.params(doc.Objects.FindId(w.Id))
    assert p["overrides"] == {"Gypsum": {"x": 1}}, p
    assert not brickswap.walls(doc)
    assert "already" in brickswap.swap(doc, lib, doc.Objects.FindId(w.Id)).problem
    print("  " + lightbrick.summary(out, 0.0))
    assert not any(meta.get(o, meta.ROLE) == "brick_tie" for o in meta.parts_of(doc, w.Id))
    # a rebuild gives the same bricks, and rebuilding an old wall is enough to make it light
    engine.build(doc, w.Id, lib, joined=False)
    assert len(brick()) == out[0].after
    with old_brick.building():
        engine.build(doc, w.Id, lib, joined=False)
    assert len(brick()) == len(old)
    engine.build(doc, w.Id, lib, joined=False)
    assert len(brick()) == out[0].after and not brickswap.walls(doc)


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


def test_cut_of_the_head_joints():
    """A section makes the head joints it goes through whole again: the solids the layout asked for."""
    from mindcanvas.drawing import cut
    w = wall(bd.line((0, 0), (12, 0), (12, 8)), height=48)
    ctx, light = bd.veneer_parts(doc, lib, w)
    s = ctx.s
    p = [p for p in light if p.role == "mortar_head" and "depth" in p.extra][0]
    units = [u for u in units_of(ctx, ctx.bands[0]) if u.front is not None]
    O, X, Y, Z = G.Point3d, G.Vector3d(1, 0, 0), G.Vector3d(0, 1, 0), G.Vector3d(0, 0, 1)
    v = masonry.layout(ctx, ctx.bands[0])
    x = sum(q[0] for q in units[len(units) // 4].seen()[0]) / 4.0          # down the middle of a head joint
    for plane in (bd.Plane(O(0, 0, 20 * s), X, Y), bd.Plane(O(x, 0, 0), Y, Z), bd.Plane(O(0, v.y_face - 2 * s, 0), Z, X)):
        n = plane.ZAxis
        side = lambda q: (q[0] - plane.Origin.X) * n.X + (q[1] - plane.Origin.Y) * n.Y + (q[2] - plane.Origin.Z) * n.Z
        want = [u for u in units if min(side(q) for f in u.faces for q in f) < 0 < max(side(q) for f in u.faces for q in f)]
        assert want, "the plane misses every joint"
        m = cut.whole_joints(p.geometry, p.extra["depth"] * s, plane)
        assert m.IsClosed and m.Faces.Count == 6 * len(want), (m.Faces.Count, len(want))
        got = [key([[m.Vertices[i] for i in f] for f in m.Faces[k:k + 6]]) for k in range(0, m.Faces.Count, 6)]
        for u in want:
            assert any(close(key(u.faces), g) for g in got), sorted(key(u.faces))[:2]
        # outward faces: the volume comes out positive and right
        solid = lambda fs: bm.Unit([[m.Vertices[i] for i in f] for f in fs], None, None).volume()
        vol = sum(solid(m.Faces[k:k + 6]) for k in range(0, m.Faces.Count, 6))
        assert abs(vol - sum(u.volume() for u in want)) < 1e-4 * max(vol, 1e-9), (vol, sum(u.volume() for u in want))
        print("  a plane through {} head joints".format(len(want)))


if __name__ == "__main__":
    for n, f in sorted(globals().copy().items()):
        if n.startswith("test_") and callable(f):
            print(n)
            f()
    print("LIGHT BRICK OK")
