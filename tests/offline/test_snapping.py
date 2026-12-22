"""Snapping in the drawing tools, with a scripted mouse and Rhino's settings (mindcanvas/cmd/snapping.py). Plain Python 3:
python tests/offline/test_snapping.py"""
import time
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import Rhino
import scriptcontext

from mindcanvas import selection, snaps, wallnet
from mindcanvas.cmd import drawcurtain, drawfloor, drawwall, snapping, ui, wall as wallcmd

lib = library.get()
W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
M = fi.Mouse
ends = lambda o: [(round(p.X, 4), round(p.Y, 4)) for p in o.Geometry.TryGetPolyline()[1]]
drivers = lambda k="wall": meta.all_drivers(doc, k)
GP = Rhino.Input.Custom.GetPoint
calls = []
for name in ("AddConstructionPoint", "Constrain", "ConstrainToConstructionPlane"):
    setattr(GP, name, (lambda n: lambda self, *a: calls.append((n, a)))(name))


def fresh(scale=20.0, **aids):
    for o in list(doc.Objects.d.values()):
        o.IsDeleted = True
    doc.Objects.UnselectAll()
    del calls[:]
    scriptcontext.sticky.clear()
    selection.touch_model()
    fi.VIEW.__init__(scale)
    doc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=fi.VIEW)
    fi.aids(**dict(dict(Osnap=True, UseSmartTrack=True), **aids))
    ui.set_current_assembly("wall", P, doc)


def draw(*steps):
    """Draw with W; the walls that were not there before."""
    old = set(str(d.Id) for d in drivers())
    fi.script(*steps)
    drawwall.run()
    return [ends(d) for d in drivers() if str(d.Id) not in old]


def close(got, want, tol=1e-4):
    assert len(got) == len(want) and all(abs(a - b) < tol for p, q in zip(got, want) for a, b in zip(p, q)), (got, want)


said = []
snapping.print = lambda *a: said.append(" ".join(str(x) for x in a))

# the cause: Rhino has to be told about the points picked before, and keeps them level without a plane of our own
fresh()
fi.VIEW.scale = 100.0
draw((0, 0), (0, 14), (20, 14), "enter", "esc")
told = [a[0] for n, a in calls if n == "AddConstructionPoint"]
assert len(told) == 1 + 2 + 3 and not [c for c in calls if c[0] == "Constrain"] and [c for c in calls if c[0] == "ConstrainToConstructionPlane"]

# points picked before: line up with the start, then close on it. 0.3' is 6 pixels here.
fresh()
got, = draw((-10, -8), (8, -7.8), (8.2, 6), (-9.7, 5.8), (-9.8, -7.7), "esc")
close(got, [(-10, -8), (8, -8), (8, 6), (-10, 6), (-10, -8)])
assert any(n == "DrawPatternedLine" for n, _ in fi.DRAWN) and any("In line" in str(a[0]) for n, a in fi.DRAWN if n == "Draw2dText")
# SmartTrack off: no lines, still the start
fresh(UseSmartTrack=False)
got, = draw((-10, -8), (8, -7.8), (8.2, 6), (-9.7, 5.8), (-9.8, -7.7), "esc")
close(got, [(-10, -8), (8, -7.8), (8.2, 6), (-9.7, 5.8), (-10, -8)])

# an existing wall: its corner, its face square from the start, and its end
fresh()
fd.wall(doc, engine, W, (-10, 0), (10, 0))
w = wallnet.net(doc, lib)[0]
lo, hi = w.lo / 12.0, w.hi / 12.0
got, = draw((3, 8), (3.2, hi + 0.3), "enter", "esc")
close(got, [(3, 8), (3, hi)])
got, = draw((10.2, 0.05), (10.3, -9), "enter", "esc")
close(got, [(10, 0), (10, -9)])
got, = draw((-9.8, lo - 0.2), (-15, -9), "enter", "esc")
close(got, [(-10, lo), (-15, -9)])
# Osnap off: walls are left alone, points before are not
fresh(Osnap=False)
fd.wall(doc, engine, W, (-10, 0), (10, 0))
got, = draw((3, 8), (3.2, hi + 0.3), "enter", "esc")
close(got, [(3, 8), (3, hi + 0.3)])

# a stud under the mouse: Rhino snaps to its corner at the top of the wall, the face is what was meant
fresh()
fd.wall(doc, engine, W, (-10, 0), (10, 0))
got, = draw(M((3.1, hi + 0.2), to=(3.3, hi - 0.1, 9.0), event="Endpoint"), M((3.2, 8.1)), "enter", "esc")
close(got, [(3.1, hi), (3.1, 8.1)])
assert abs(drivers()[-1].Geometry.PointAtStart.Z) < 1e-9, "it stands on the level, not on top of the wall"
# a site line away from the walls is Rhino's own
got, = draw(M((-3, 12), to=(-3.3, 12.2), event="Endpoint"), M((-8, 12.1), to=(-8.1, 12.5), event="Endpoint"), "enter", "esc")
close(got, [(-3.3, 12.2), (-8.1, 12.5)])

# Rhino's own SmartTrack follows the start too, a little nearer than the place where that line meets the face
got, = draw((-6, 8), M((-5.9, hi + 0.4), to=(-6, hi + 0.4), event="None"), "enter", "esc")
close(got, [(-6, 8), (-6, hi)])

# in line with a corner the mouse rested on; a corner it only passed over is not followed
fresh(ActivationDelayMilliseconds=50)
fd.wall(doc, engine, W, (-10, 0), (0, 0))
real, now = time.time, [100.0]
snapping.time = types.SimpleNamespace(time=lambda: now[0])


class At(M):
    """A move at a time."""

    def __init__(self, dt, *a, **k):
        M.__init__(self, *a, **k)
        self.dt = dt

    @property
    def at(self):
        now[0] += self.dt
        self.__dict__["dt"] = 0.0
        return self.__dict__["_at"]

    @at.setter
    def at(self, v):
        self.__dict__["_at"] = v


rest = (0.1, hi + 0.1)
got, = draw((9, 12), At(0.01, rest, click=False), At(0.2, (0.3, 3), click=False), At(0.1, (0.3, 5)), "enter", "esc")
close(got, [(9, 12), (0, 5)])
fresh(ActivationDelayMilliseconds=50)
fd.wall(doc, engine, W, (-10, 0), (0, 0))
got, = draw((9, 12), At(0.01, rest, click=False), At(0.01, (0.3, 3), click=False), At(0.1, (0.3, 5)), "enter", "esc")
close(got, [(9, 12), (0.3, 5)])
snapping.time = time

# Ortho: straight, up to the face; Shift does the same for one piece
for on in (dict(Ortho=True), {}):
    fresh(**on)
    fd.wall(doc, engine, W, (-10, 0), (10, 0))
    got, = draw((3, 8), M((3.5, hi + 0.2), to=(3, hi + 0.2), shift=not on), "enter", "esc")
    close(got, [(3, 8), (3, hi)])

# a typed length stays that long: straight when close to it, else as it lies; typed coordinates are kept
fresh()
got, = draw((0, 0), M((6, 0.3), to=(11.985, 0.6), click=False), M((7, 0.3), to=(11.99, 0.5), click=False), M((8, 0.2), to=(11.996, 0.3)), "enter", "esc")
L = ((got[1][0] - got[0][0]) ** 2 + (got[1][1] - got[0][1]) ** 2) ** 0.5
assert abs(L - 12) < 0.01, got
import math
arc = lambda deg: (12 * math.cos(math.radians(deg)), 12 * math.sin(math.radians(deg)))
for late in (False, True):
    fresh()
    got, = draw((0, 0), M((6, 0.4), to=arc(4), click=False, late=late), M((8, 0.4), to=arc(3), click=False, late=late),
                M((11.9, 0.3), to=arc(1.4), late=late), "enter", "esc")
    close(got, [(0, 0), (12, 0)])
    fresh()
    got, = draw(M((-3, 12), to=(-3.3, 12.2), event="Endpoint", late=late), M((-8, 12.1), to=(-8.1, 12.5), event="Endpoint", late=late), "enter", "esc")
    close(got, [(-3.3, 12.2), (-8.1, 12.5)])
fresh()
got, = draw((0, 0), M((6, 3), to=arc(27), click=False), M((8, 4.1), to=arc(28), click=False), M((9, 5), to=arc(29)), "enter", "esc")
close(got, [(0, 0), arc(29)])
fresh()
fd.wall(doc, engine, W, (-10, 0), (10, 0))
got, = draw((3, 8), M((3.1, 5), click=False), M(None, to=(3.2, 0.7)), "enter", "esc")
close(got, [(3, 8), (3.2, 0.7)])

# a direction held with Tab: it stays, and stops at the face
fresh()
fd.wall(doc, engine, W, (-10, 0), (10, 0))
on = lambda t: (3 + t * 0.6, 8 - t * 0.8)
t = (8 - hi) / 0.8
got, = draw((3, 8), M((9, 7), to=on(3), click=False), M((9, 5), to=on(5), click=False), M(on(t - 0.2), to=on(t - 0.2)), "enter", "esc")
close(got, [(3, 8), on(t)], 1e-3)

# seen at a slope: the same places, and the top of a wall that Rhino finds counts for its plan
for tilt in (35.0, 60.0):
    fresh()
    fi.VIEW.__init__(20.0, tilt=tilt)
    fd.wall(doc, engine, W, (-10, 0), (10, 0))
    got, = draw((3, 8), (3.2, hi + 0.2), "enter", "esc")
    close(got, [(3, 8), (3, hi)])
    got, = draw((-4, 8), M((-4.1, -0.1, 9.0), to=(-4.0, 0.2, 9.0), event="Endpoint"), "enter", "esc")
    close(got, [(-4, 8), (-4.0, 0.2)])
# edge-on there is no plan: Rhino's point
fi.VIEW.__init__(20.0, tilt=90.0)
got, = draw((3, 8), (6, 8), "enter", "esc")
close(got, [(3, 8), (6, 8)])

# upstairs: walls right under it count, walls two floors down don't; the first point lands on the level
fresh()
fi.VIEW.__init__(20.0, plane_z=10.0)
fd.wall(doc, engine, W, (-10, 0), (10, 0))
got, = draw((10.2, 0.1, 10.0), (10.2, 8, 10.0), "enter", "esc")
close(got, [(10, 0), (10, 8)])
fresh()
fi.VIEW.__init__(20.0, plane_z=30.0)
fd.wall(doc, engine, W, (-10, 0), (10, 0))
got, = draw((10.2, 0.1, 30.0), (10.2, 8, 30.0), "enter", "esc")
close(got, [(10.2, 0.1), (10.2, 8)])

# a wall drawn a moment ago is there for the next one
fresh()
got = draw((0, 0), (10, 0), "enter", (10.2, 0.05), (10.1, 9), "enter", "esc")
close(got[1], [(10, 0), (10, 9)])

# the other tools: MCWall Draw, curtain walls, corners of a floor
fresh()
fd.wall(doc, engine, W, (-10, 0), (10, 0))
fi.script((3, 8), (3.2, hi + 0.3), "enter")
objs, _ = wallcmd._draw_polyline(doc, lib, P, {"height": 108, "reference": "center", "flip": False})
close(ends(objs[0]), [(3, 8), (3, hi)])
made, create = [], engine.create
engine.create = lambda d, o, name, prm=None, lib_=None: (made.append(ends(o)), types.SimpleNamespace(part_ids=[1], seconds=0.0, warnings=[], joined=[]))[1]
fi.script((10.2, 0.1), (10.2, 8), "enter", "esc")
drawcurtain.run()
close(made[0], [(10, 0), (10, 8)])
fi.script((10.2, hi + 0.1), (18, hi + 0.2), (18.2, 9), (10.2, 8.8), "enter", "esc")
drawfloor.run()
close(made[1], [(10, hi), (18, hi), (18, 9), (10, 9), (10, hi)])
engine.create = create

# cabinets run along the face of a wall and stop at the next one
from mindcanvas.cmd import cabinet
fresh()
fd.wall(doc, engine, W, (-10, 0), (10, 0))


class Ghost(object):
    def __init__(self, *a):
        self.points, self.flip = [], False

    on_mouse_move = on_draw = lambda self, s, e: None
    side = lambda self, pts: "right"


real_ghost, cabinet.view.RunGhost = cabinet.view.RunGhost, Ghost
s = types.SimpleNamespace(style="", flip=False, params=lambda: {}, add_options=lambda gp: lambda oi: None)
fi.script((-9.8, hi + 0.2), (4, hi + 0.2), (3.8, 5), "enter")
pts, side = cabinet.draw(doc, lib, s, None)
close([(p.X, p.Y) for p in pts], [(-10, hi), (4, hi), (4, 5)])
cabinet.view.RunGhost = real_ghost

# Rhino's switches are off: it says so before the first click
fresh(Osnap=False, UseSmartTrack=False)
draw((0, 0), (5, 0), "enter", "esc")
assert any(a[0] == "Osnap and SmartTrack are off in Rhino" for n, a in fi.DRAWN if n == "Draw2dText")

# something breaks: Rhino's own points, said once, and the wall is still drawn
fresh()
assert not said, said
real_index, snapping.index = snapping.index, lambda *a: 1 / 0
got, = draw((3.1, 8), (3.2, 2), (9, 2.1), "enter", "esc")
close(got, [(3.1, 8), (3.2, 2), (9, 2.1)])
assert len(said) == 1 and "snapping" in said[0], said
snapping.index = real_index

# the script MCTest runs in Rhino, with the stand-in view: from above, and at a slope for its perspective
import os
import runpy

view = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "test_snapping.py"))
fresh()
fi.VIEW.__init__(28.0, center=(10.5, 4.0))
fi.VIEW.GetConstructionPlane = fi.VIEW.PushViewProjection = fi.VIEW.PopViewProjection = lambda: True
fi.VIEW.SetConstructionPlane = fi.VIEW.ZoomBoundingBox = lambda *a: True
fi.VIEW.SetProjection = lambda which, name, on: fi.VIEW.__init__(28.0, center=(10.5, 4.0), tilt=0.0 if which == "top" else 50.0)
paint = fi.Event()
paint.__class__.__isub__ = lambda self, fn: (self.fns.remove(fn), self)[1]
Rhino.Display.DisplayPipeline = types.SimpleNamespace(DrawForeground=paint)
Rhino.Display.DefinedViewportProjection = types.SimpleNamespace(Top="top", Perspective="perspective")
doc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=fi.VIEW, CaptureToBitmap=lambda size: [
    f(None, types.SimpleNamespace(Display=fi.Display(), Viewport=fi.VIEW)) for f in list(paint.fns)])
GP.GetConstructionPoints = lambda self: [c for c in calls if c[0] == "AddConstructionPoint"]
GP.OsnapEventType = "None"
import sys
sys.modules.update({"Eto": types.ModuleType("Eto"), "Eto.Forms": types.ModuleType("Eto.Forms")})
sys.modules["Eto"].Forms = sys.modules["Eto.Forms"]
sys.modules["Eto.Forms"].Keyboard, sys.modules["Eto.Forms"].Keys = types.SimpleNamespace(Modifiers=0), types.SimpleNamespace(Alt=4)
g = view["run"].__globals__
g["docutil"] = types.SimpleNamespace(object_count=lambda d: 0)
g["engine"] = types.SimpleNamespace(setup_document=lambda d: None, create=engine.create)
doc.Objects.AddLine = lambda a, b: doc.Objects.AddCurve(Rhino.Geometry.LineCurve(a, b))
box = Rhino.Geometry.BoundingBox
Rhino.Geometry.BoundingBox = lambda *a: box(list(a)) if len(a) == 2 else box(*a)
heard = []
g["say"] = lambda m: heard.append(str(m))
assert view["run"](doc), "\n".join(heard)
assert fi.AIDS.Osnap and fi.TRACK.UseSmartTrack and not fi.AIDS.Ortho and len(heard) > 25
# Alt turns Osnap around while it is held
sys.modules["Eto.Forms"].Keyboard.Modifiers = 4
assert not snapping.Settings().osnap
sys.modules["Eto.Forms"].Keyboard.Modifiers = 0
assert snapping.Settings().osnap
print("test_snapping: OK")
