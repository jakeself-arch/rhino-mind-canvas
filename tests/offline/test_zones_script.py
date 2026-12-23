"""Runs the Rhino test of wall types by height (tests/test_zones.py) on the stand-ins, so the script itself is known
to work before it reaches Rhino. Plain Python 3: python tests/offline/test_zones_script.py"""
import os
import sys
import tempfile

import finishdoc
import soliddoc as sd

doc, lib = sd.install()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import test_zones as T
import Rhino
import types

G = Rhino.Geometry


other = {}


def solids(doc_, wid):
    out = []
    for o in T.meta.parts_of(doc_, wid):
        g = o.Geometry
        if isinstance(g, sd.bd.Mesh):
            whole = g.IsClosed
            g = sd.MeshBricks(g)
            g.closed = whole
        if not hasattr(g, "box"):
            other[type(g).__name__, str(g)[:60]] = other.get((type(g).__name__, str(g)[:60]), 0) + 1
            continue
        b = g.box()
        out.append((o, g, G.BoundingBox([G.Point3d(*b[:3]), G.Point3d(*b[3:])])))
    return out


T.views = lambda d: []                  # clicks in a view: test_wall_parts.py
T.solids, T.closed, T.holds = solids, lambda g: getattr(g, "closed", True), lambda g, p, tol: g.has(p.X, p.Y, p.Z)
G.BoundingBox.Contains = lambda b, p: all(getattr(b.Min, k) <= getattr(p, k) <= getattr(b.Max, k) for k in "XYZ")
T.library.get = lambda force_reload=False: lib
T.engine.setup_document = lambda d: None
T.docutil.object_count = lambda d: len(d.Objects.d)
Rhino.RhinoApp.Version = "stand-in"
Obj = sd.bd.Obj
Obj.RuntimeSerialNumber, Obj.Visible = 1, True
Obj.Document = property(lambda self: doc)
said = []
Rhino.RhinoApp.WriteLine = said.append
type(doc.Objects).__iter__ = lambda self: iter(list(self.d.values()))
doc.Strings = finishdoc.Strings()
doc.Views = types.SimpleNamespace(Redraw=lambda: None)
ok = T.run(doc, os.path.join(tempfile.mkdtemp(), "zones.log"))
if not ok or "-v" in sys.argv:
    print("\n".join(said))
assert ok, T.problems[:5]
if "-v" in sys.argv:
    print(other)
print("test_zones_script: OK")
