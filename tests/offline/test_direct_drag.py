"""Walls dragged with the mouse: by the body, by an end or a corner, in plan and from the side. Plain Python 3:
python tests/offline/test_direct_drag.py"""
import livedoc as ld

L = ld.Live()
doc, engine, meta = L.doc, L.engine, L.meta
from mindcanvas import grouping, runs, selection, wallnet
from mindcanvas.viewport import overlay, press, shapes

W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
near = lambda a, b, t=1e-3: abs(a - b) < t
own = lambda w: grouping.own_parts(doc, L.fresh(w).Id)
overlay.state().update(handles=True, labels=False, dims_on=False)
top, front = L.view("top"), L.view("front")


def dot(w, k):
    """Where the dot of point k is on the plan (feet)."""
    L.click(own(w)[0])
    overlay.refresh(doc)
    (sh,) = overlay.state()["shapes"]
    q = [d for d in sh.dots if d.k == k][0]
    return q.point.X, q.point.Y


# a room of four walls, a partition in it, windows
s = L.wall(W, (20, 0), (0, 0))
e = L.wall(W, (20, 12), (20, 0))
n = L.wall(W, (0, 12), (20, 12))
w = L.wall(W, (0, 0), (0, 12))
p = L.wall(P, (8, 0), (8, 12))
win = L.window(n, 60)
L.idle()

# -- a click selects the wall, whole -----------------------------------------------------------------------------------
top.on = own(p)[0]
doc.Objects.UnselectAll()
assert L.press(top, (8, 6)) and L.release(top) and L.picked() == [p.Id]
assert set(map(str, doc.Objects.selected)) == set(str(i) for i in grouping.members(doc, L.fresh(p)))
assert not L.press(top, (8, 6), shift=True) and not L.press(top, (8, 6), ctrl=True) and not L.press(top, (8, 6), gumball=True)

# -- drag the partition: a light outline, one rebuild, one undo ---------------------------------------------------------------
doc.Objects.UnselectAll()
builds, n0 = dict(engine.BUILDS), len(L.undos)
assert L.press(top, (8, 6))
assert L.drag(top, (8.1, 6)) is None
g = L.drag(top, (10.02, 6.7))
assert g.ghost and "|" in g.text and not g.blocked and engine.BUILDS == builds
assert L.release(top)
x = L.ends(p)[0][0]
assert L.ends(p) == [(x, 0), (x, 12)] and near(x, 10.02, 0.1), L.ends(p)
assert engine.BUILDS[str(p.Id)] == builds[str(p.Id)] + 1 and engine.BUILDS[str(e.Id)] == builds[str(e.Id)], "only what it touches"
assert len(L.undos) == n0 + 1 and L.undos[-1][0] == "Mind Canvas: Move wall" and L.picked() == [p.Id]
assert L.undo() and L.ends(p) == [(8, 0), (8, 12)] and L.redo() and L.ends(p)[0][0] == x
L.undo()

# selected already: the same, though Rhino's pick leaves it out (0.2.0-test.19 let Rhino drag it)
for v, at, to in ((top, (8, 6), (10.02, 6)), (front, (8, 5), (10.02, 5))):
    v.on = own(p)[0]
    L.click(own(p)[0])
    assert not doc.Objects.PickObjects(ld.types.SimpleNamespace(View=v)) and L.picked() == [p.Id]
    n0 = len(L.undos)
    assert L.press(v, at)
    assert L.drag(v, to).ghost and L.release(v)
    assert near(L.ends(p)[0][0], 10.02, 0.1) and len(L.undos) == n0 + 1 and L.picked() == [p.Id]
    assert L.undo() and L.ends(p)[0] == (8, 0)
v = top
L.click(own(p)[0])
top.on = None
assert not L.press(top, (5, 6)), "beside it the mouse is Rhino's"
assert overlay.driver_at(top, top.pixels((8, 6))).Id == p.Id and overlay.hover_pick(top, top.pixels((8, 6))) is None
# what stands in front of the selected one wins, and what is behind doesn't, also when the camera of a flat view is inside the model
for points in (False, True):
    L.points = points
    for y in (-100, 5):
        front.CameraLocation = ld.G.Point3d(0, y, 0)
        for mine, other, want in ((n, s, s), (s, n, s)):
            L.click(own(mine)[0])
            front.on = own(other)[0]
            assert overlay.driver_at(front, front.pixels((15, 5))).Id == want.Id, (points, y)
L.points, front.CameraLocation = False, ld.G.Point3d(0, -100, 0)
L.click(own(p)[0])

# -- an outside wall: the walls joined to it follow, its window rides along --------------------------------------------------------
top.on = own(n)[0]
assert L.press(top, (14, 12))
g = L.drag(top, (14, 15.03))
L.release(top)
y = L.ends(n)[0][1]
assert near(y, 15.03, 0.1) and L.ends(e) == [(20, y), (20, 0)] and L.ends(w) == [(0, 0), (0, y)] and L.ends(p) == [(8, 0), (8, y)]
assert L.params(win)["station"] == 60 and grouping.opening_parts(doc, L.fresh(win))
L.undo()
assert L.ends(n) == [(0, 12), (20, 12)] and L.ends(e) == [(20, 12), (20, 0)]

# where it can't go nothing happens
assert L.press(top, (14, 12))
g = L.drag(top, (14, 0.2))
assert g.blocked and not g.changes
del L.said[:]
L.release(top)
assert L.ends(n) == [(0, 12), (20, 12)] and L.said and L.said[-1].count("nothing moved") == 1

# from the side: pressed on its face it still goes sideways; looking straight at it, it stays
front.on = own(p)[0]
assert L.press(front, (8, 5))
g = L.drag(front, (9.5, 7))
L.release(front)
assert near(L.ends(p)[0][0], 9.5, 0.1)
L.undo()
front.on = own(s)[0]
assert L.press(front, (4, 5)) and L.drag(front, (7, 5)) is None and L.release(front) and L.picked() == [s.Id]
assert L.ends(s) == [(20, 0), (0, 0)]

# -- on its own a wall goes anywhere, with its windows ----------------------------------------------------------------------------------
lone = L.wall(P, (30, 5), (40, 5))
o = L.window(lone, 60)
L.idle()
top.on = own(lone)[0]
assert L.press(top, (32, 5))
g = L.drag(top, (35, 9))
L.release(top)
assert L.ends(lone) == [(33, 9), (43, 9)] and L.params(o)["station"] == 60, L.ends(lone)
assert L.undo() and L.ends(lone) == [(30, 5), (40, 5)]

# several selected: Rhino's drag moves them all
L.click(own(lone)[0])
L.click(own(p)[0], add=True)
assert not L.press(top, (32, 5))

# -- ends and corners -----------------------------------------------------------------------------------------------------------------------
x, y = dot(lone, 1)
assert near(x, 40)
assert L.press(top, (x, y))
assert L.drag(top, (x + 2.02, y + 0.1)).text.startswith("Length 12'")
L.release(top)
assert L.ends(lone) == [(30, 5), (42, 5)] and L.params(o)["station"] == 60 and L.picked() == [lone.Id], "straight, in whole inches"
x, y = dot(lone, 0)
L.press(top, (x, y))
L.drag(top, (x + 1, y))
L.release(top)
assert L.ends(lone) == [(31, 5), (42, 5)] and L.params(o)["station"] == 48, "the window stays where it is"
L.undo()
L.undo()
# pressed and let go: nothing
n0 = len(L.undos)
x, y = dot(lone, 1)
L.press(top, (x, y))
L.release(top)
assert len(L.undos) == n0 and L.ends(lone) == [(30, 5), (40, 5)]
# a window that would not fit any more
x, y = dot(lone, 1)
L.press(top, (x, y))
L.drag(top, (x - 5, y))
del L.said[:]
L.release(top)
assert L.ends(lone) == [(30, 5), (40, 5)] and "no longer fit" in " ".join(L.said), L.said

# a corner of two walls moves in both, the partition that ends on one follows it
x, y = dot(n, 1)
assert L.press(top, (x, y))
g = L.drag(top, (x + 3, y + 0.05))
L.release(top)
assert L.ends(n)[1] == (23, 12) and L.ends(e)[0] == (23, 12) and L.ends(e)[1] == (20, 0), (L.ends(n), L.ends(e))
assert L.undo() and L.ends(e) == [(20, 12), (20, 0)]

# a wall with corners
c = L.wall(W, (50, 0), (50, 10), (60, 10), (60, 0), (50, 0))
o = L.window(c, 180)
L.idle()
x, y = dot(c, 2)
L.press(top, (x, y))
L.drag(top, (x + 2, y + 1))
L.release(top)
q = L.ends(c)
assert q[:2] == [(50, 0), (50, 10)] and near(q[2][0], 62, 0.1) and near(q[2][1], 11, 0.1) and q[3:] == [(60, 0), (50, 0)]
assert near(L.params(o)["station"], 180)
L.undo()
top.on = own(c)[0]
L.press(top, (57, 10))
L.drag(top, (57, 13))
L.release(top)
ys = L.ends(c)[1][1]
assert near(ys, 13, 0.1) and L.ends(c)[2] == (60, ys) and L.params(o)["station"] == 180 + (ys - 10) * 12
L.undo()

# -- the dots are drawn, the hot one bigger ----------------------------------------------------------------------------------------------------------
class Display(object):
    IsPrinting = IsInViewCapture = False
    DpiScale = 1.0

    def __init__(self):
        self.points = []

    def DrawPoint(self, p, style, size, color):
        self.points.append((round(p.X, 2), round(p.Y, 2), size))

    def __getattr__(self, name):
        return lambda *a: None


x, y = dot(p, 0)
st = overlay.state()
st["shapes"][0].handles = []                # their buttons are pictures
d = Display()
overlay._draw(ld.types.SimpleNamespace(Display=d, Viewport=top))
assert (round(x, 2), round(y, 2), 5) in d.points and len(d.points) == 4, d.points
overlay.on_move(L._mouse(top, (x, y)))
assert st["hot"] is not None and st["hot"].k == 0
d = Display()
overlay._draw(ld.types.SimpleNamespace(Display=d, Viewport=top))
assert (round(x, 2), round(y, 2), 7) in d.points

# -- a rebuild that fails leaves everything as it was -------------------------------------------------------------------------------------------------
parts = sorted(str(q.Id) for q in L.parts(p))
top.on = own(p)[0]
ld.fd.FAIL.add(P)
L.press(top, (8, 6))
L.drag(top, (10, 6))
del L.said[:]
L.release(top)
ld.fd.FAIL.clear()
assert L.ends(p) == [(8, 0), (8, 12)] and sorted(str(q.Id) for q in L.parts(p)) == parts and "Nothing changed" in " ".join(L.said), L.said
print("test_direct_drag: OK")
