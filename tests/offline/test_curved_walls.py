"""Curved walls after they are drawn: dragged by the body and by their dots, joined walls that follow, their windows, snapping to
them, and what a bend that is too tight does (curves.py, bending.py, pushing.Bow, viewport/press.py, snaps.Bow).
Plain Python 3: python tests/offline/test_curved_walls.py"""
import math
import time

import livedoc as ld

L = ld.Live()
import curvedoc as cd

cd.install()
doc, engine, meta = L.doc, L.engine, L.meta
import Rhino
from mindcanvas import bending, curves, geo, grouping, runs, snaps, units, wallnet
from mindcanvas.viewport import overlay

G, P = Rhino.Geometry, cd.P3
W, I = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
near = lambda a, b, t=1e-3: abs(a - b) < t
own = lambda w: grouping.own_parts(doc, L.fresh(w).Id)
geom = lambda w: L.fresh(w).Geometry
at = lambda p, x, y, t=1e-3: near(p.X, x, t) and near(p.Y, y, t)
overlay.state().update(handles=True, labels=False, dims_on=False)
top = L.view("top")


def curved(c, asm=I, **prm):
    o = doc.Objects.add(c)
    prm.setdefault("height", 108)
    engine.create(doc, o, asm, prm)
    L.idle()
    return L.fresh(o)


def dots(w):
    L.click(own(w)[0])
    overlay.refresh(doc)
    (sh,) = overlay.state()["shapes"]
    return [(d.label, d.point) for d in sh.dots]


def pull(w, a, b, body=True):
    """Press at a, drag to b, let go. Returns the last picture."""
    if body:
        doc.Objects.UnselectAll()
        top.on = own(w)[0]
    assert L.press(top, a), "nothing there to drag"
    L.drag(top, ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5))
    g = L.drag(top, b)
    del L.said[:]
    L.release(top)
    return g


def pull_dot(w, k, to):
    p = dots(w)[k][1]
    return pull(w, (p.X, p.Y), to, False)


arc = lambda a, m, b: cd.arc_curve(cd.Arc(P(*a), P(*m), P(*b)))
S = 1.0 / 12

# -- the sums: bends and crossings -----------------------------------------------------------------------------------------------
fault = lambda c, lo=-4, hi=4: curves.fault(curves.rows(c, 1e-3), lo * S, hi * S, c.IsClosed, 1e-3, S)
assert fault(cd.circle(0, 0, 10)) is None and fault(cd.circle(0, 0, 0.51)) is None
assert fault(cd.circle(0, 0, 0.4))[0] == "a bend with a radius of 4-3/4\" is too tight, this wall needs 6\" there"
assert fault(cd.circle(0, 0, 0.4), -1, 8) and not fault(cd.circle(0, 0, 0.4), -8, 1), "it is the side inside the bend that counts"
ring = cd.circle(0, 0, 0.4)
ring.Reverse()
assert not fault(ring, -1, 8) and fault(ring, -8, 1)
assert fault(cd.rounded(0, 0, 30, 20, 5)) is None and "radius of 3-1/2\"" in fault(cd.rounded(0, 0, 30, 20, 0.3))[0], "a small bend in a long line"
assert fault(cd.through([P(0, 0, 0), P(10, 0, 0), P(10, 6, 0), P(4, 6, 0), P(4, -6, 0)]))[0] == "the line crosses itself"
spiral = lambda g: cd.of(lambda f: ((2 + g * 3 * f) * math.cos(6 * math.pi * f), (2 + g * 3 * f) * math.sin(6 * math.pi * f)))
assert fault(spiral(2)) is None and fault(spiral(0.5))[0] == "the wall would run into itself"
hook = cd.PolyCurve()
for piece in (cd._line(P(0, 0, 0), P(10, 0, 0)), cd._line(P(10, 0, 0), P(10, 10, 0)), cd.Arc(P(10, 10, 0), P(8, 13, 0), P(5, 10, 0))):
    hook.Append(piece)
assert fault(hook) is None, "a corner is no bend"
t0 = time.time()
for _ in range(20):
    fault(cd.circle(0, 0, 10))
assert (time.time() - t0) / 20 < 0.02

# -- a wall that can't be is not built, and one that is there stays as it was ----------------------------------------------------------
try:
    curved(cd.circle(0, 0, 0.1), W)
    raise SystemExit("built")
except geo.GeometryError as ex:
    assert "too tight" in str(ex)
for o in list(doc.Objects.d.values()):
    o.IsDeleted = True
w = curved(cd.circle(0, 60, 8), W)
doc.Objects.Replace(w.Id, cd.circle(0, 60, 0.1))
L.idle()
assert near(geom(w).Radius, 8) and any("went back" in s and "too tight" in s for s in L.said), L.said

# -- a round wall is dragged by its body and keeps its shape and its window -----------------------------------------------------------------
win = L.window(w, 100)
L.idle()
builds, n0 = engine.BUILDS[str(w.Id)], len(L.undos)
g = pull(w, (8, 60), (11.02, 58))
assert g.ghost and not g.blocked and g.text.startswith("Moved")
c = geom(w)
assert at(c.data[0], 3, 58, 0.1) and near(c.Radius, 8) and L.params(win)["station"] == 100
assert engine.BUILDS[str(w.Id)] == builds + 1 and len(L.undos) == n0 + 1 and L.picked() == [w.Id], "one rebuild, one undo, still selected"
assert L.undo() and at(geom(w).data[0], 0, 60)

# its dots: the radius, in whole inches; the window keeps its place on the way round
assert [l for l, _ in dots(w)] == ["Radius"] * 4
g = pull_dot(w, 0, (10.03, 60))
assert g.text.startswith("Radius 10'-0\"") and near(geom(w).Radius, 10) and near(L.params(win)["station"], 125, 0.01)
L.undo()
g = pull_dot(w, 0, (0.1, 60))
assert g.blocked and "too tight" in g.text and near(geom(w).Radius, 8), g.text

# -- an ellipse, a smooth curve, a rectangle with round corners, lines with an arc ---------------------------------------------------------------
pl = G.Plane(P(0, 90, 0), G.Vector3d(1, 0, 0), G.Vector3d(0, 1, 0))
e = curved(cd.Ellipse(pl, 12, 6).ToNurbsCurve())
g = pull_dot(e, 1, (1, 99.02))
assert g.text == "24'-0\" by 18'-0\"" and near(geom(e).data.Radius2, 9) and near(geom(e).data.Radius1, 12), g.text
f = curved(cd.through([P(40, 0, 0), P(48, 4, 0), P(58, -2, 0), P(68, 3, 0)]))
ls = dots(f)
assert [l for l, _ in ls] == ["End", "Point", "Point", "End"]
g = pull_dot(f, 1, (48, 6))
assert g.text.startswith("Length") and at(geom(f).data[1], 48, 6) and at(geom(f).PointAtEnd, 68, 3)
from mindcanvas.cmd import curvetools as ct
v = ct.Values(1.0 / 12, doc.ModelAbsoluteTolerance, corner=3.0)
r = curved(ct.rectangle_corners([P(80, 0, 0), P(110, 20, 0)], v).curve)
assert [l for l, _ in dots(r)] == ["Side"] * 4
k = [i for i, (_, p) in enumerate(dots(r)) if near(p.X, 110, 0.5)][0]
g = pull_dot(r, k, (115.02, 11))
bb = geom(r).GetBoundingBox(True)
assert near(bb.Max.X, 115, 0.01) and near(bb.Min.X, 80, 0.01) and near(bb.Max.Y, 20, 0.01), (bb.Max.X, g.text)
assert near(geom(r).GetLength(), 2 * (35 + 20) - 24 + 6 * math.pi, 0.02) and not geom(r).kinks, "still round at the corners"
g = pull_dot(r, k, (84, 11))
assert g.blocked and "no room" in g.text
from mindcanvas.viewport import ghost
m = curved(ghost.path([P(40, 30, 0), P(50, 30, 0), P(60, 30, 0)], {1: P(55, 34, 0)}))
assert [l for l, _ in dots(m)] == ["End", "Corner", "End"]
pull_dot(m, 2, (60, 34))
segs = geom(m).DuplicateSegments()
assert at(geom(m).PointAtEnd, 60, 34, 0.1) and segs[1].kind == "arc" and at(geom(m).PointAtStart, 40, 30)

# -- walls that are joined to a curve follow it, and the other way round --------------------------------------------------------------------------------
bay = curved(arc((0, 0, 0), (6, 4, 0), (12, 0, 0)), W)
a, b = L.wall(W, (0, -10), (0, 0)), L.wall(W, (12, 0), (12, -10))
p = L.wall(I, (6, 4), (6, -10))
L.idle()
g = pull(bay, (6, 4), (7, 7.02))
assert not g.blocked and at(geom(bay).PointAtStart, 0, 3, 0.05) and L.ends(a) == [(0, -10), (0, geom(bay).PointAtStart.Y)]
y = geom(bay).PointAtStart.Y
assert L.ends(b)[0] == (12, y) and near(L.ends(p)[0][1], 4 + y, 0.01), "it only goes the way the walls beside it run"
L.undo()
g = pull(a, (0, -5), (-3.02, -5))
assert at(geom(bay).PointAtStart, L.ends(a)[1][0], 0, 1e-3) and at(geom(bay).PointAtEnd, 12, 0), L.said
assert near(geom(bay).PointAtNormalizedLength(0.5).Y, 5, 0.1), "the arc gets wider and keeps its shape"
L.undo()
g = pull_dot(bay, 0, (-2, 1))
assert L.ends(a)[1] == (-2, 1) and at(geom(bay).PointAtStart, -2, 1), "the wall at that end comes along"
L.undo()
pull_dot(bay, 1, (6, 6.02))
assert near(geom(bay).PointAtNormalizedLength(0.5).Y, 6, 0.05) and at(geom(bay).PointAtEnd, 12, 0) and "still" not in " ".join(L.said)
L.undo()
s1, s2 = L.wall(I, (30, -40), (50, -40)), L.wall(I, (60, -30), (60, -10))
q = curved(arc((45, -40, 0), (55, -35, 0), (60, -25, 0)))
g = pull(q, tuple(getattr(geom(q).PointAtNormalizedLength(0.5), c) for c in "XY"), (50, -30))
assert g.blocked and "different ways" in g.text and at(geom(q).PointAtStart, 45, -40)

# -- snapping to it --------------------------------------------------------------------------------------------------------------------------------------------
for o in list(doc.Objects.d.values()):
    o.IsDeleted = True
from mindcanvas import selection

selection.touch_model()
c = curved(cd.circle(0, 0, 10), I, reference="center")
z = wallnet.net(doc, L.lib if hasattr(L, "lib") else None)[0]
ix = snaps.Index([z])
view = lambda x, y, reach=12: snaps.View((x, y), lambda q: 2.0 * math.hypot(q[0] - x, q[1] - y), 12, reach)
R = 120 + z.hi if z.hi > 0 else 120 + abs(z.lo)
for deg in (3, 17.3, 44, 101.7, 250.01):
    u = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
    got = snaps.solve(ix, view(u[0] * (R + 2), u[1] * (R + 2)))
    assert got.kind == "face" and near(math.hypot(*got.p), R, 2e-3) and near(got.p[0] / R, u[0], 1e-4), (deg, got, R)
got = snaps.solve(ix, view(R - 1, 3), base=(0.0, 30.0), along=None, tracks=[snaps.Track((0.0, 2.0), [(1.0, 0.0)])])
assert got.kind == "cross" and near(got.p[1], 2) and near(math.hypot(*got.p), R, 2e-3), "where a line meets the curve"
got = snaps.solve(ix, view(math.sqrt(R * R - 900) + 2, 30), base=(200.0, 30.0), along=(-1.0, 0.0))
assert got.kind == "cross" and near(got.p[1], 30) and near(math.hypot(*got.p), R, 2e-3), "with Ortho"
got = snaps.solve(ix, view(R + 1, 1.5), base=(300.0, 0.0), square=True)
assert got.kind == "square" and near(got.p[0], R, 2e-3) and near(got.p[1], 0, 1e-2)
assert snaps.solve(ix, view(2, 1)).kind == "center"
assert ix.inside((120, 0)) and ix.inside((0, -121)) and not ix.inside((100, 0)) and not ix.inside((0, 0))
t0 = time.time()
for i in range(200):
    snaps.solve(ix, view(R * math.cos(i), R * math.sin(i)))
per = (time.time() - t0) / 200
assert per < 0.02, per
c2 = curved(arc((40, 0, 0), (50, 5, 0), (60, 0, 0)))
spots = [s for s in snaps.Index([w for w in wallnet.net(doc) if w.id == str(c2.Id)]).spots.near((480, 0), 12)]
assert spots and all(s.kind == "end" for s in spots)
print("ok: curved walls (a mouse move beside one: {:.1f} ms)".format(per * 1000))
