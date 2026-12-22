"""tests/test_older_tools.py, the check of floors, roofs, curtain walls and stairs that runs in Rhino, run on the stand-in, so
it is known to work and to notice things before it gets there. Plain Python 3: python tests/offline/test_older_script.py"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import brickdoc as bd
import partsdoc as pd

doc, lib = pd.install()
import Rhino
from mindcanvas import docutil, engine
from mindcanvas.viewport import overlay

G = Rhino.Geometry
said = []
Rhino.RhinoApp = types.SimpleNamespace(WriteLine=said.append, Version="offline")
docutil.object_count = lambda d: 0
engine.home_layer = lambda d, o: 0
engine.setup_document = lambda d: None
bd.Instance.InstanceDefinition = property(lambda o: types.SimpleNamespace(
    GetObjects=lambda: [types.SimpleNamespace(Geometry=g) for g in doc.InstanceDefinitions.items[o.Geometry[0]].geoms]))
bd.Instance.InstanceXform = property(lambda o: o.Geometry[1])
type(doc.Objects).Select = lambda self, *a: True
Rhino.RhinoDoc.ActiveDoc = doc
doc.Views = types.SimpleNamespace(Redraw=lambda: None)


def arc_curve(a):
    return a


class Arc3(object):
    """An arc through three points, as the stand-in's own."""

    def __new__(cls, p0, p1, p2):
        import math
        d = 2 * (p0.X * (p1.Y - p2.Y) + p1.X * (p2.Y - p0.Y) + p2.X * (p0.Y - p1.Y))
        q = [p.X ** 2 + p.Y ** 2 for p in (p0, p1, p2)]
        x = (q[0] * (p1.Y - p2.Y) + q[1] * (p2.Y - p0.Y) + q[2] * (p0.Y - p1.Y)) / d
        y = (q[0] * (p2.X - p1.X) + q[1] * (p0.X - p2.X) + q[2] * (p1.X - p0.X)) / d
        turn = 1 if (p1.X - p0.X) * (p2.Y - p0.Y) - (p1.Y - p0.Y) * (p2.X - p0.X) > 0 else -1
        a0, a2 = math.atan2(p0.Y - y, p0.X - x), math.atan2(p2.Y - y, p2.X - x)
        return bd.Arc(G.Point3d(x, y, 0), math.hypot(p0.X - x, p0.Y - y), a0, (turn * (a2 - a0)) % (2 * math.pi), turn)


G.ArcCurve, G.Arc = arc_curve, Arc3
G.Circle = lambda c, r: bd.Arc(c, r, 0.0, 6.283185307179586, 1)


class Conduit(object):
    Enabled = False

    def SetObjectIdFilter(self, ids):
        assert len(list(ids)), "an empty filter means every object"


Rhino.Display = types.SimpleNamespace(DisplayConduit=Conduit)
import test_older_tools as t

t.LOG = os.path.join(os.environ.get("TMPDIR", "/tmp"), "older_tools_offline.log")
t.SLOW_MS = 1e9
assert t.run(doc), [x for x in said if "PROBLEM" in x]

# and it notices a piece that is gone, one that is too big, and a handle that builds something else
from mindcanvas import pieces
from mindcanvas.viewport import stairs
cases = t.runpy.run_path(t.CASES)
cases["ALL"] = {"stairs": lambda: dict(list(cases["stairs"]().items())[:1]), "roofs": lambda: dict(list(cases["roofs"]().items())[:1])}
real = pieces.Kit.parts
pieces.Kit.parts = lambda self: real(self)[1:]
del t.problems[:]
t.recorded(doc, lib, cases)
pieces.Kit.parts = real
assert t.problems and all(p.startswith("roofs") for p in t.problems), t.problems
real = stairs.shapes.lifted
stairs.shapes.lifted = lambda polys, dz: real(polys, dz * 2)
del t.problems[:]
i, r = t.place(doc, lib, "stair", "Stair - Concrete", [(0, 0), (15, 0)], {"height": 120, "width": 42})
t.drags(doc, lib, "Stair", i)
stairs.shapes.lifted = real
assert len(t.problems) == 1 and "elevation isn't built" in t.problems[0], t.problems
print("OK")
