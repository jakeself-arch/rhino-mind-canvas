"""Floors and roofs reshaped by their edges: the outline after a drag, what an edge catches on, the handles and what they
show, and a change that can't be built. Plain Python 3: python tests/offline/test_outline.py"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assembly_cases as ac
import partsdoc as pd

doc, lib = pd.install()
from mindcanvas import commit, engine, meta, outline, props
from mindcanvas.roofs import build as rbuild, lines as rooflines
from mindcanvas.viewport import shapes


def near(a, b, e=1e-6):
    return abs(a - b) <= e


def same(pts, *want):
    """The same ring of points, wherever it starts and whichever way it runs."""
    pts = [(round(x, 4) + 0.0, round(y, 4) + 0.0) for x, y in pts]
    want = [(float(x), float(y)) for x, y in want]
    n = len(want)
    return len(pts) == n and any(r[k:] + r[:k] == want for r in (pts, pts[::-1]) for k in range(n))


def refused(fn):
    try:
        fn()
    except commit.Refused as ex:
        return str(ex)
    raise AssertionError("nothing was refused")


# -- moving an edge
BOX = [(0, 0), (360, 0), (360, 240), (0, 240)]
assert same(outline.move_edge(BOX, 0, 24), (0, -24), (360, -24), (360, 240), (0, 240))
assert same(outline.move_edge(BOX, 1, -60), (0, 0), (300, 0), (300, 240), (0, 240))
assert same(outline.move_edge(BOX, 3, 12), (-12, 0), (360, 0), (360, 240), (-12, 240))
for i in range(4):                                           # drawn the other way round: outward is still outward
    a = outline.area(outline.move_edge(BOX[::-1], i, 10))
    assert near(abs(a), 360 * 240 + 10 * (240 if i % 2 == 0 else 360)) or near(abs(a), 360 * 240 + 10 * (360 if i % 2 == 0 else 240)), a
ELL = [(0, 0), (360, 0), (360, 144), (216, 144), (216, 312), (0, 312)]
assert same(outline.move_edge(ELL, 2, 36), (0, 0), (360, 0), (360, 180), (216, 180), (216, 312), (0, 312))
assert same(outline.move_edge(ELL, 3, 24), (0, 0), (360, 0), (360, 144), (240, 144), (240, 312), (0, 312))
# a side with a point in the middle: a step is made
SPLIT = [(0, 0), (180, 0), (360, 0), (360, 240), (0, 240)]
assert same(outline.move_edge(SPLIT, 0, 48), (0, -48), (180, -48), (180, 0), (360, 0), (360, 240), (0, 240))
assert same(outline.move_edge(SPLIT, 1, 48), (0, 0), (180, 0), (180, -48), (360, -48), (360, 240), (0, 240))
assert same(outline.move_edge(SPLIT[1:] + SPLIT[:1], 0, 48), (0, 0), (180, 0), (180, -48), (360, -48), (360, 240), (0, 240))
# slanted neighbors get longer along themselves
p = outline.move_edge([(0, 0), (100, 0), (80, 60), (20, 60)], 0, 30)
assert same(p, (-10, -30), (110, -30), (80, 60), (20, 60)), p
# too far
for by in (-240, -238, -500):
    assert "close up" in refused(lambda: outline.move_edge(BOX, 0, by))
refused(lambda: outline.move_edge(ELL, 0, -160))              # through the inner corner
refused(lambda: outline.move_edge([(0, 0), (100, 0), (80, 60), (20, 60)], 2, 200))       # past where the slants meet


# -- in the model
def roof(line=ac.BOX, **prm):
    d = pd.driver(doc, "roof", ac.SHINGLE, line, closed=True, **dict({"base_offset": 108}, **prm))
    engine.build(doc, d.Id, lib)
    return doc.Objects.FindId(d.Id)


def pts(d):
    return outline.points(doc.Objects.FindId(d.Id).Geometry, 1 / 12.0)


def handle(d, key):
    return shapes.shape_of(doc, lib, doc.Objects.FindId(d.Id)).handle(key)


r = roof()
sh = shapes.shape_of(doc, lib, r)
assert [h.key for h in sh.handles] == ["plate", "overhang", "rake", "pitch", "turn", "edge0", "edge1", "edge2", "edge3"], sh.handles
h = sh.handle("edge0")                                        # the side along y = 0
assert near(h.axis.Y, -1) and near(h.anchor.X, 15) and near(h.anchor.Z, 9), (h.axis, h.anchor)
drag = h.at(2.01, False)
assert drag.changes == {"edge": [0, 24.0]} and "660 sq ft" in drag.text and "2'" in drag.text, (drag.changes, drag.text)
lo = min(p.Y for poly in drag.ghost for p in poly)
assert near(lo, -2 - 1.5, 1e-6), lo                           # the ghost has the new side and its overhang
assert h.at(0.01, False).changes == {} and "close up" in h.at(-30, False).text and h.at(-30, False).changes == {}
res = engine.update_params(doc, r, drag.changes, lib)
assert same(pts(r), (0, -24), (360, -24), (360, 240), (0, 240)) and not res.warnings
assert meta.params(doc.Objects.FindId(r.Id)) == {"base_offset": 108}, "the drag is no setting"

# the ghost of every drag is what gets built
for key, t in (("pitch", 1.0), ("overhang", 0.5), ("rake", -0.5), ("plate", 0.75), ("turn", 0.0), ("edge2", -3.0), ("edge1", 4.0)):
    drag = handle(r, key).at(t, False)
    assert drag.changes and drag.ghost, key
    engine.update_params(doc, doc.Objects.FindId(r.Id), drag.changes, lib)
    now = shapes.shape_of(doc, lib, doc.Objects.FindId(r.Id)).outline
    flat = lambda polys: sorted(tuple(round(v, 5) + 0.0 for p in poly for v in (p.X, p.Y, p.Z)) for poly in polys)
    box = lambda polys: [round(f(getattr(p, k) for poly in polys for p in poly), 5) for f in (min, max) for k in "XYZ"]
    assert box(drag.ghost) == box(now), (key, box(drag.ghost), box(now))
    b = pd.Built(doc, lib, doc.Objects.FindId(r.Id)).box()
    g = box(drag.ghost)
    # the roof stands in the box its lines show; gutters, trim and shingle tips stick out a little
    for i in range(6):
        assert abs(b[i] - g[i]) < (0.55 if i != 2 else 1.0), (key, i, b, g)
shed = pd.driver(doc, "roof", ac.SHED, ac.BOX, closed=True, base_offset=108)
for key, t in (("edge0", 6.0), ("turn", 0.0), ("edge3", 2.0)):
    drag = handle(shed, key).at(t, False)
    engine.update_params(doc, doc.Objects.FindId(shed.Id), drag.changes, lib)
    assert flat(drag.ghost)[-1] == flat(shapes.shape_of(doc, lib, doc.Objects.FindId(shed.Id)).outline)[-1], key
doc.Objects.Delete(doc.Objects.FindId(shed.Id), True)
print("roof handles: each one builds what it showed")

# metal rafters bear on the outside of the wall
m = roof(overrides={"Rafters": {"system": "metal"}})
ctx = pd.Built(doc, lib, m).ctx
assert ctx.metal and near(rooflines.Plan(ctx.poly_world, ctx.base_z, ctx.st, ctx.bands[0].d_ext, ctx.s, ctx.tol, True).faces[0].zb.a, ctx.faces[0].zb.a)
# before it is there: a style's plan has the planes the built roof will have
for name in (ac.SHINGLE, ac.CATH, ac.SHED, ac.LOW):
    d = pd.driver(doc, "roof", name, ac.ELL, closed=True, base_offset=100)
    ctx = pd.Built(doc, lib, d).ctx
    plan = rooflines.of_style(lib, name, {"base_offset": 100}, ac.ELL, 100 / 12.0, 1 / 12.0, ctx.tol)
    assert near(plan.over, ctx.bands[0].d_ext) and len(plan.faces) == len(ctx.faces)
    for f, g in zip(plan.faces, ctx.faces):
        assert near(f.zb.a, g.zb.a) and near(f.zb.b, g.zb.b) and f.bbox == g.bbox, name
    doc.Objects.Delete(doc.Objects.FindId(d.Id), True)

# -- a floor catches on the framing of a wall and on the roof
wall = pd.driver(doc, "wall", "Ext - Brick Veneer / 2x6 Wood", [(50, 0), (50, 30)], height=108)
f = pd.driver(doc, "floor", "Floor - 2x10 Wood Joists, Plywood", [(35, 0), (45, 0), (45, 20), (35, 20)], closed=True)
engine.build(doc, f.Id, lib)
from mindcanvas import wallnet
core = sorted(600 + v * n for v in wallnet.net(doc, lib)[0].core for n in (-1,))                   # the wall runs up: left is -x
h = handle(f, "edge1")
assert near(h.axis.X, 1)
got = h.at((core[0] - 540 + 0.7) / 12, False)
assert near(got.changes["edge"][1], core[0] - 540, 1e-3) and "at the framing" in got.text, (got.changes, got.text, core)
fine = h.at((core[0] - 540 + 0.7) / 12, True)
assert near(fine.changes["edge"][1] % 0.125, 0) and "framing" not in fine.text, "Shift: no catching"
got = handle(f, "edge3").at((35 - 34.1), False)
assert "square" not in got.text
edge = handle(f, "edge0").at(0.1, False)                       # the roofs' sides are along y = 0 or near it, far away: no catch
assert edge.changes == {"edge": [0, 1.0]}, edge.changes
assert "sq ft" in shapes.shape_of(doc, lib, doc.Objects.FindId(f.Id)).lines[1]

# -- a change that can't be built changes nothing
before = (pts(f), meta.params(doc.Objects.FindId(f.Id)), len(meta.parts_of(doc, f.Id)))
for bad in ({"edge": [0, -300.0]}, {"reference": "nowhere"}, {"lod": "best"}, {"edge": [9, 12.0]}):
    try:
        engine.update_params(doc, doc.Objects.FindId(f.Id), bad, lib)
    except Exception:
        pass
    else:
        raise AssertionError("built: {}".format(bad))
    assert (pts(f), meta.params(doc.Objects.FindId(f.Id)), len(meta.parts_of(doc, f.Id))) == before, bad
parts = [str(o.Id) for o in meta.parts_of(doc, r.Id)]
line = pts(r)
real, rbuild.Builder.run = rbuild.Builder.run, lambda self: 1 / 0          # it breaks while it builds
try:
    engine.update_params(doc, doc.Objects.FindId(r.Id), {"edge": [0, 12.0], "pitch": 9}, lib)
except ZeroDivisionError:
    pass
rbuild.Builder.run = real
assert pts(r) == line and "pitch" in meta.params(doc.Objects.FindId(r.Id)) and meta.params(doc.Objects.FindId(r.Id))["pitch"] != 9
assert [str(o.Id) for o in meta.parts_of(doc, r.Id)] == parts, "the old roof still stands"

# several at once from the panel are still one batch; their own changes too
assert props._batches(doc, [doc.Objects.FindId(r.Id), doc.Objects.FindId(f.Id)])

# a round floor has no edge handles, and says so by not showing any
c = pd.driver(doc, "floor", "Floor - 2x10 Wood Joists, Plywood", pd.arc(80, 0, 8, 0, 360))
assert [h.key for h in shapes.shape_of(doc, lib, c).handles] == ["elevation"]

# every module can be the first one in (they use each other)
code = "import sys; sys.path[:0] = [{!r}, {!r}]; import partsdoc; partsdoc.install; import mindcanvas.{}"
root = os.path.join(HERE, "..", "..")
jobs = [subprocess.Popen([sys.executable, "-c", code.format(HERE, root, m)]) for m in ("outline", "commit", "kinds", "engine", "viewport.outlines")]
assert not any(j.wait() for j in jobs)
print("OK")
