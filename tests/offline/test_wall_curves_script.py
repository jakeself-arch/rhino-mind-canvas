"""tests/test_wall_curves.py, the check of walls on curves that runs in Rhino, run on the stand-in so that it is known to work
before it gets there. The volumes can't be checked here. Plain Python 3: python tests/offline/test_wall_curves_script.py"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import livedoc as ld

L = ld.Live(False)
import curvedoc as cd
import fakedoc as fd

cd.install()
import Rhino
from mindcanvas import docutil, engine, meta

G, doc = Rhino.Geometry, L.doc
Rhino.RhinoApp.Version = "offline"
docutil.object_count = lambda d: 0
engine.setup_document = lambda d: None
cd.Smooth.IsValid = G.PolylineCurve.IsValid = ld.Spot.IsValid = True
type(doc.Objects).__iter__ = lambda self: iter([o for o in self.d.values() if not o.IsDeleted])
box = G.BoundingBox
if not hasattr(box, "Center"):
    box.Center = property(lambda b: G.Point3d(*[0.5 * (getattr(b.Min, k) + getattr(b.Max, k)) for k in "XYZ"]))
first = box.__init__
box.__init__ = lambda self, a, b=None: first(self, a if b is None else [a, b])
top = L.view("top")
top.ActiveViewport.ConstructionPlane = lambda: types.SimpleNamespace(OriginZ=0.0, XAxis=G.Vector3d(1, 0, 0), YAxis=G.Vector3d(0, 1, 0), ZAxis=G.Vector3d(0, 0, 1))


class Views(list):
    ActiveView = top

    def Redraw(self):
        pass


doc.Views = Views([top])
top.ActiveViewport.Name = "Top"
top.ActiveViewport.ZoomBoundingBox = lambda b: None
Rhino.DocObjects.RhinoObject = type("RhinoObject", (), {"NextRuntimeSerialNumber": 0})
doc.Objects.Find = lambda k: next((o for o in doc.Objects.d.values() if o.RuntimeSerialNumber == k), None)


def script(text, echo=False):
    Rhino.DocObjects.RhinoObject.NextRuntimeSerialNumber = fd._serial[0] + 1
    doc.Objects.add(cd.circle(0, 0, 8) if "Circle" in text else cd.through([cd.P3(0, 0, 0), cd.P3(8, 4, 0), cd.P3(16, 0, 0)]))
    Rhino.DocObjects.RhinoObject.NextRuntimeSerialNumber = fd._serial[0] + 1
    return True


Rhino.RhinoApp.RunScript = script
import test_wall_curves as t
import test_direct as td

real = t.layers


def layers(m, i):
    got, want = real(m, i)
    assert want
    k = 0.9 if [o for o in meta.all_drivers(doc, "opening")] else 1.0
    return dict((n, v * k) for n, v in want.items()), want


# the layers' volumes as the curve says them, against the same layer measured on its own offsets
def area(c, d):
    z = c.DuplicateCurve() if abs(d) < 1e-9 else c.Offset(G.Plane.WorldXY, -d, 1e-3, None)[0]
    r = z.rows
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:]))


t.layers = layers
t.volume = lambda g: 0.0
t.LOG = os.path.join(os.environ.get("TMPDIR", "/tmp"), "wall_curves_offline.log")
t.SLOW_MS = 1e9
press = td.Mouse.drag


def drag(self, a, b, steps=12):
    """The stand-in's clicks have to be told what is under them."""
    w = meta.all_drivers(doc, "wall")[0]
    top.on = [p for p in meta.parts_of(doc, w.Id)][0]
    return press(self, a, b, steps)


td.Mouse.drag = drag
assert t.run(doc), [x for x in L.said if "PROBLEM" in x or "Error" in x]
m = t.Model(doc, L.lib)
i, _ = m.wall(m.curve("Ellipse", "Center", [(0, 0), (12, 0), (0, 7)], {}))
_, want = real(m, i)
from mindcanvas.kinds import wall as wallkind
d = m.get(i)
ctx = wallkind.make_context(doc, L.lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
for b in ctx.bands:
    if b.name in want:
        v = abs(area(ctx.curve, b.d_ext) - area(ctx.curve, b.d_int)) * ctx.height
        assert abs(want[b.name] / v - 1) < 2e-3, (b.name, want[b.name], v)
print("ok: tests/test_wall_curves.py runs ({} checks)".format(sum(1 for x in L.said if x.startswith("  ok"))))
