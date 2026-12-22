"""The curve tools of MCDrawWall with scripted clicks: every tool and way, switching in the middle, what can't be built, Undo,
picking a curve and Rhino's own commands (mindcanvas/cmd/curvetools.py, drawwall.py, viewport/curveband.py).
Plain Python 3: python tests/offline/test_curve_tools.py"""
import math
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import curvedoc as cd
import Rhino
import scriptcontext

cd.install()
G = Rhino.Geometry
Rhino.RhinoDoc.ActiveDoc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=Rhino.fake_view)
from mindcanvas import launch, selection
from mindcanvas.cmd import curvetools as ct, drawwall, ui

lib = library.get()
W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
OK, CANCEL = 0, 1
said = Rhino.RhinoApp.lines
walls = lambda: meta.all_drivers(doc, "wall")
near = lambda a, b, tol=1e-6: abs(a - b) <= tol
tags = lambda: [a[0] for n, a in fi.DRAWN if n == "Draw2dText"]


def clear():
    for o in list(doc.Objects.d.values()):
        o.IsDeleted = True
    doc.Objects.UnselectAll()
    del said[:]
    scriptcontext.sticky.clear()
    selection.touch_model()
    ui.set_current_assembly("wall", W, doc)


def draw(*steps):
    """The curves of the walls that the steps draw."""
    clear()
    fi.script(*(steps + ("esc",)))
    drawwall.run()
    assert not any("preview" in s or "snapping" in s for s in said), said
    return [w.Geometry for w in walls()]


def one(*steps):
    c, = draw(*steps)
    return c


T, by = (lambda n: ("Tool", n)), (lambda n: ("Way", n))
xy = lambda p: (round(p.X, 4), round(p.Y, 4))
corners = lambda c: [xy(p) for p in c.TryGetPolyline()[1]]

# -- lines are what they were, and the panel has the tools on top ------------------------------------------------------------
assert corners(one((0, 0), (10, 0), "enter")) == [(0, 0), (10, 0)]
card = fi.CARDS[0]
assert [o.name for o in card.options][:3] == ["Tool", "Way", "Style"] and card.option("Tool").look == "tools"
assert len(card.option("Tool").values) == 10 and card.option("Tool").current() == 0
assert corners(draw(by("Single"), (0, 0), (10, 0), (10, 5), (20, 5))[1]) == [(10, 5), (20, 5)], "one at a time"

# -- arcs -------------------------------------------------------------------------------------------------------------------------
c = one(T("Arc"), (0, 0), (20, 0), (10, 5))
assert c.kind == "arc" and near(c.TryGetArc()[1].Radius, 12.5) and xy(c.PointAtNormalizedLength(0.5)) == (10, 5)
c = one(T("Arc"), ("Radius", "15'"), (0, 0), (20, 0), (10, -3))
assert near(c.TryGetArc()[1].Radius, 15) and c.PointAtNormalizedLength(0.5).Y < 0 and c.GetLength() < 23, "the short way, on the mouse's side"
c = one(T("Arc"), ("Radius", "15'"), (0, 0), (20, 0), (10, 25))
assert near(c.TryGetArc()[1].Radius, 15) and c.GetLength() > 60, "pulled out: the long way"
c = one(T("Arc"), by("Center"), (0, 0), (10, 0), (0, 8))
assert near(c.TryGetArc()[1].Radius, 10) and xy(c.PointAtEnd) == (0, 10) and near(c.GetLength(), 5 * math.pi, 1e-3)
go = lambda *deg: [fi.Mouse((9 * math.cos(math.radians(a)), 9 * math.sin(math.radians(a))), click=False) for a in deg]
c = one(T("Arc"), by("Center"), (0, 0), (10, 0), *(go(60, 120, 170, 230) + [(0, -9)]))
assert near(c.GetLength(), 15 * math.pi, 1e-3), "the mouse went round past half a circle"
c = one(T("Arc"), by("Direction"), (0, 0), (0, 5), (10, 0))
assert near(c.TryGetArc()[1].Radius, 5) and near(c.TangentAtStart.Y, 1, 1e-4)
c = one(T("Arc"), (0, 0), (20, 0), (10, 0))
assert corners(c) == [(0, 0), (20, 0)], "a flat arc is a straight wall"

# -- circles and ellipses ----------------------------------------------------------------------------------------------------------
c = one(T("Circle"), (0, 0), (10, 0))
assert c.kind == "circle" and near(c.Radius, 10) and c.IsClosed
assert any("10'-0\" radius, 20'-0\" across" == t for t in tags()), tags()
c = one(T("Circle"), ("Radius", "8'"), (3, 4))
assert near(c.Radius, 8) and xy(c.data[0]) == (3, 4), "a typed radius needs one click"
assert near(one(T("Circle"), by("Across"), (0, 0), (10, 0)).Radius, 5)
c = one(T("Circle"), by("Three"), (0, 0), (10, 0), (5, 5))
assert near(c.Radius, 5) and xy(c.data[0]) == (5, 0)
box = lambda c: tuple(round(v, 2) for b in [c.GetBoundingBox(True)] for v in (b.Min.X, b.Min.Y, b.Max.X, b.Max.Y))
assert box(one(T("Ellipse"), (0, 0), (14, 0), (3, 8))) == (-14, -8, 14, 8)
assert box(one(T("Ellipse"), by("Across"), (0, 0), (20, 0), (5, 6))) == (0, -6, 20, 6)
assert box(one(T("Ellipse"), by("Corners"), (0, 0), (20, 12))) == (0, 0, 20, 12)

# -- rectangles and polygons ---------------------------------------------------------------------------------------------------------
assert corners(one(T("Rectangle"), (0, 0), (20, 10))) == [(0, 0), (20, 0), (20, 10), (0, 10), (0, 0)]
assert box(one(T("Rectangle"), by("Center"), (0, 0), (10, 6))) == (-10, -6, 10, 6)
c = one(T("Rectangle"), by("Three"), (0, 0), (10, 10), (0, 10))
assert c.IsClosed and near(c.GetLength(), 2 * (math.sqrt(200) + math.sqrt(50)), 1e-6)
for b in ((20, 10), (20, -10), (-20, 10), (-20, -10)):
    c = one(T("Rectangle"), ("CornerRadius", 3.0), (0, 0), b)
    assert not c.TryGetPolyline()[0] and c.IsClosed and not c.kinks and near(c.GetLength(), 60 - 24 + 6 * math.pi, 1e-2), b
c = one(T("Polygon"), ("Sides", 5), (0, 0), (10, 0))
assert len(corners(c)) == 6 and corners(c)[0] == (10, 0)
c = one(T("Polygon"), by("Side"), (0, 0), (10, 0))
assert near(max(p[0] for p in corners(c)), 10) and len(corners(c)) == 7
c = one(T("Polygon"), by("Edge"), ("Sides", 4), (0, 0), (10, 0))
assert sorted(corners(c)[:4]) == [(0, 0), (0, 10), (10, 0), (10, 10)]

# -- free curves ------------------------------------------------------------------------------------------------------------------------
pts = [(0, 0), (8, 4), (18, -2), (28, 3)]
c = one(T("Smooth"), *(pts + ["enter"]))
assert c.kind == "points" and all(c.PointAt(c.ClosestPoint(G.Point3d(x, y, 0))[1]).DistanceTo(G.Point3d(x, y, 0)) < 1e-3 for x, y in pts)
ring = [(0, 0), (15, -4), (28, 2), (16, 14)]
for end in ((0, 0), "Close"):
    c = one(T("Smooth"), *(ring + [end]))
    assert c.IsClosed and c.GetLength() > 60 and abs(c.TangentAtStart * c.TangentAtEnd - 1) < 1e-3
c = one(T("Smooth"), *(pts + ["undo", "enter"]))
assert xy(c.PointAtEnd) == (18, -2)
assert corners(one(T("Smooth"), (0, 0), (9, 0), "enter")) == [(0, 0), (9, 0)]
c = one(T("Control"), (0, 0), (10, 10), (20, 0), "enter")
assert c.kind == "cv" and near(c.PointAtNormalizedLength(0.5).Y, 5, 0.01)
assert corners(one(T("Control"), ("Degree", 1), (0, 0), (10, 10), (20, 0), "enter")) == [(0, 0), (10, 10), (20, 0)]
assert xy(one(T("Smooth"), *pts).PointAtEnd) == (28, 3), "Esc keeps what was clicked, as with lines"

# -- one click changes the tool: a first point goes along, a started line is kept --------------------------------------------------------
c = one((0, 0), T("Circle"), (10, 0))
assert near(c.Radius, 10)
a, b = draw((0, 0), (10, 0), T("Arc"), (20, 0), (40, 0), (30, 6))
assert corners(a) == [(0, 0), (10, 0)] and b.kind == "arc"
c = one(T("Arc"), (0, 0), (10, 0), by("Center"), (5, 0), (0, 5))
assert near(c.TryGetArc()[1].Radius, 5), "the first point is the center now"
a, b = draw(T("Smooth"), *(pts + [T("Lines"), (0, 20), (10, 20), "enter"]))
assert a.kind == "points" and corners(b) == [(0, 20), (10, 20)]

# the wall's settings hold through all of it, and in the middle of a curve
clear()
fi.script(("Height", 8.0), ("Location", 0), T("Circle"), (0, 0), ("Flip", True), ("Style", P), (10, 0), T("Lines"), (20, 0), (30, 0), "enter", "esc")
drawwall.run()
for w in walls():
    prm = meta.params(w)
    assert prm["height"] == 96 and prm["flip"] is True and meta.get(w, meta.ASSEMBLY) == P, prm
clear()
fi.script(T("Polygon"), ("Sides", 8), (0, 0), (10, 0), "esc")
drawwall.run()
fi.script("esc")
drawwall.run()
assert fi.CARDS[0].was["Tool"] == 0, "W starts with lines"
fi.script(T("Polygon"), "esc")
drawwall.run()
assert fi.CARDS[-1].was["Sides"] == "8", "how a tool was used is remembered"

# -- what can't be a wall is refused where it is drawn, and the drawing goes on ------------------------------------------------------------
c = one(T("Circle"), (0, 0), (0.1, 0), (5, 0))
assert near(c.Radius, 5) and any("too tight" in s and "needs" in s for s in said), said
assert any("too tight" in str(t) for t in tags())
c = one(T("Arc"), ("Radius", "5'"), (0, 0), (20, 0), (10, 3), ("Radius", ""), (10, 3))
assert any("20'-0\" apart, so the radius is at least 10'-0\"" in s for s in said), said
assert not draw(T("Arc"), by("Direction"), (0, 0), (5, 0), (-10, 0)) and any("straight behind" in s for s in said)
assert not draw(T("Rectangle"), ("CornerRadius", 6.0), (0, 0), (20, 10)) and any("needs sides of at least 12'-0\"" in s for s in said)
loop = [(0, 0), (10, 0), (10, 6), (4, 6), (4, -6)]
c = one(T("Smooth"), *(loop + ["enter", "undo", "enter"]))
assert any("crosses itself" in s for s in said) and xy(c.PointAtEnd) == (4, 6), "the points stay, so Undo can mend it"
assert not [o for o in doc.Objects.d.values() if not o.IsDeleted and not meta.is_part(o) and not meta.is_driver(o)]
clear()
fd.FAIL.add(W)
fi.script(T("Circle"), (0, 0), (10, 0), "esc")
assert drawwall.run() == CANCEL and not [o for o in doc.Objects.d.values() if not o.IsDeleted] and "Nothing was added" in " ".join(said)
fd.FAIL.clear()

# -- curves that are there -------------------------------------------------------------------------------------------------------------------
live = lambda: [o for o in doc.Objects.d.values() if not o.IsDeleted and not meta.is_part(o) and not meta.is_driver(o)]


def pick(shape, *more, **k):
    clear()
    o = doc.Objects.add(shape)
    fi.script(T("Pick"), *(k.get("before", ()) + (("pick", o),) + more + ("esc",)))
    drawwall.run()
    return o


o = pick(cd.circle(0, 0, 10))
assert near(walls()[0].Geometry.Radius, 10) and not live(), "the curve is used up"
o = pick(cd.circle(0, 0, 10), "undo")
assert not walls() and len(live()) == 1 and near(live()[0].Geometry.Radius, 10), "Undo gives it back"
o = pick(cd.circle(0, 0, 10), before=("KeepCurve",))
assert walls() and live() == [o]
o = pick(cd.circle(0, 0, 0.1))
assert not walls() and live() == [o] and any("too tight" in s for s in said)
wall = lambda a, b: fd.wall(doc, engine, W, a, b)
clear()
w = wall((0, 0), (10, 0))
try:
    fi.script(T("Pick"), ("pick", w), "esc")
    drawwall.run()
    raise SystemExit("a wall can't be picked as a curve")
except AssertionError:
    pass

# -- Rhino's own commands -----------------------------------------------------------------------------------------------------------------------
Rhino.DocObjects.RhinoObject = type("RhinoObject", (), {})
ran = []


def runs(*curves):
    def run(script, echo):
        ran.append(script)
        launch.ended()                          # Rhino says that a command ended
        assert launch.tool() == "MCDrawWall", "ours still runs"
        for c in curves:
            doc.Objects.add(c)
        Rhino.DocObjects.RhinoObject.NextRuntimeSerialNumber = fd._serial[0] + 1
        return True
    Rhino.RhinoApp.RunScript = run


doc.Objects.Find = lambda k: next((o for o in doc.Objects.d.values() if o.RuntimeSerialNumber == k), None)


def rhino(*steps):
    clear()
    del ran[:]
    launch.begin("MCDrawWall")
    Rhino.DocObjects.RhinoObject.NextRuntimeSerialNumber = fd._serial[0] + 1
    fi.script(T("Rhino"), *(steps + ("esc",)))
    drawwall.run()


runs(cd.pulled([cd.P3(0, 0, 0), cd.P3(10, 10, 0), cd.P3(20, 0, 0)], 2))
rhino(("Command", "Conic"))
assert ran == ["_Conic"] and walls()[0].Geometry.kind == "cv" and not live()
assert any(c.title == "Rhino's Conic" and not c.options for c in fi.CARDS), "the panel says that Rhino asks now"
rhino(("Command", "Spiral"), "enter")
assert ran == ["_Spiral _Flat"] * 2, "Enter runs it again"
rhino(("Other", "curve through pt"))
assert ran == ["_curve _through _pt"]
for bad in ("!_Delete", "Line;x", "-RunPythonScript (x)"):
    assert ct.script(bad) is None
runs()
rhino(("Command", "Sketch"))
assert not walls() and any("left no curve" in s for s in said)
runs(cd.circle(0, 0, 0.1))
rhino(("Command", "Offset"))
assert not walls() and len(live()) == 1 and any("still there" in s for s in said)
runs(cd.circle(0, 0, 8))
rhino(("Command", "CircleTangent"), T("Lines"), (0, 20), (10, 20), "enter")
assert len(walls()) == 2

for t in ct.TOOLS:
    assert len(t.label) <= 9 and t.tip
assert len(ct.RHINO) % 2 == 0 and all(len(l) <= 18 for _, l, _ in ct.RHINO)
print("ok: curve tools")
