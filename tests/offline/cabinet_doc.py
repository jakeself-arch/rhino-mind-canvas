"""A stand-in Rhino document for test_cabinets.py: object table, block definitions, layers and undo records,
enough for engine.build on runs of cabinets. Blocks hold the pure solids (cabinets/shapes.py) instead of
Breps. FAIL: build raises while it holds anything (a failed rebuild)."""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]

import System
import Rhino

sys.modules.setdefault("scriptcontext", types.ModuleType("scriptcontext"))
sys.modules["scriptcontext"].sticky = {}
G = Rhino.Geometry


class Point2d(object):
    def __init__(self, x, y):
        self.X, self.Y = float(x), float(y)


class LineCurve(G.PolylineCurve):
    def __init__(self, a, b):
        G.PolylineCurve.__init__(self, [a, b])


class LinearDimension(object):
    def __init__(self, plane, a, b, at):
        self.plane, self.a, self.b, self.at = plane, a, b, at


G.Point2d, G.LineCurve, G.LinearDimension = Point2d, LineCurve, LinearDimension
G.Curve = G.PolylineCurve
G.Vector3d.ZAxis = G.Vector3d(0, 0, 1)


class Attrs(object):
    def __init__(self, d=None):
        self.d, self.LayerIndex = dict(d or {}), 0

    def GetUserString(self, k):
        return self.d.get(k)

    def SetUserString(self, k, v):
        if v is None:
            self.d.pop(k, None)
        else:
            self.d[k] = v

    DeleteUserString = lambda self, k: self.d.pop(k, None)
    RemoveFromAllGroups = AddToGroup = lambda self, *a: None

    def Duplicate(self):
        a = Attrs(self.d)
        a.LayerIndex = self.LayerIndex
        return a


class Obj(object):
    n = 0

    def __init__(self, doc, geom, attrs=None, id_=None):
        self.Document, self.Id, self.Geometry, self.Attributes = doc, id_ or System.Guid(), geom, attrs or Attrs()
        self.IsDeleted, self.Visible = False, True
        Obj.n += 1
        self.RuntimeSerialNumber = Obj.n


class Objects(object):
    def __init__(self, doc):
        self.doc, self.d, self.selected, self.locked = doc, {}, [], set()

    def FindId(self, i):
        o = self.d.get(str(i))
        return None if o is None or o.IsDeleted else o

    def FindByUserString(self, k, v, exact):
        return [o for o in self.d.values() if not o.IsDeleted and o.Attributes.GetUserString(k) == v]

    def add(self, geom, attrs=None):
        o = Obj(self.doc, geom, attrs)
        self.d[str(o.Id)] = o
        return o

    def AddCurve(self, geom, attrs=None):
        return self.add(geom, attrs).Id

    def Replace(self, i, geom):
        if str(i) in self.locked:
            return False
        o = self.FindId(i)
        self.d[str(i)] = Obj(self.doc, geom, o.Attributes, o.Id)
        return True

    def ModifyAttributes(self, o, attrs, quiet):
        self.d[str(o.Id if isinstance(o, Obj) else o)].Attributes = attrs
        return True

    def Delete(self, o, quiet):
        o = o if isinstance(o, Obj) else self.FindId(o)
        if o is None:
            return False
        o.IsDeleted = True
        return True

    def Select(self, i, on=True):
        self.selected.append(str(i))

    def GetSelectedObjects(self, a, b):
        return [self.d[i] for i in self.selected]


class Strings(object):
    def __init__(self):
        self.d = {}

    GetValue = lambda self, s, e: self.d.get((s, e))
    Delete = lambda self, s, e: self.d.pop((s, e), None)

    def SetString(self, s, e, v):
        self.d[(s, e)] = v


class Blocks(object):
    def __init__(self):
        self.items, self.made = [], 0

    def Find(self, name):
        for b in self.items:
            if b.Name == name:
                return b
        return None


class Doc(object):
    RuntimeSerialNumber = 1
    ModelAbsoluteTolerance = 0.001 / 12
    ModelUnitSystem = "ft"
    UndoActive = RedoActive = False

    def __init__(self):
        self.Objects, self.Strings, self.InstanceDefinitions = Objects(self), Strings(), Blocks()
        self.Layers = types.SimpleNamespace(Count=0)
        self.DimStyles = types.SimpleNamespace(Current=types.SimpleNamespace(Id="style"))
        self.Views = types.SimpleNamespace(Redraw=lambda: None)
        self.records, self.open = [], None

    def BeginUndoRecord(self, label):
        if self.open:
            return 0
        self.open = label
        self.records.append(label)
        return len(self.records)

    def EndUndoRecord(self, n):
        assert n and self.open, "an undo record was closed twice"
        self.open = None
        return True

    def AddCustomUndoEvent(self, *a):
        return True


FAIL = set()


def install():
    """A document as ActiveDoc and the stand-in build steps."""
    doc = Doc()
    Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=doc, FromRuntimeSerialNumber=lambda n: doc)
    Rhino.RhinoApp = types.SimpleNamespace(WriteLine=lambda s: None)
    from mindcanvas import docutil, engine, meta
    from mindcanvas.cabinets import build
    from mindcanvas.components import base
    docutil.ensure_group = lambda d, n: 0
    docutil.ensure_layer = lambda d, *a: 0
    docutil.ensure_driver_layer = lambda d: 0
    build.brep = lambda solid, s, tol: solid

    def block(ctx, name, geoms, material):
        b = types.SimpleNamespace(Name=name, IsDeleted=False, Index=len(doc.InstanceDefinitions.items), solids=geoms)
        doc.InstanceDefinitions.items.append(b)
        return b.Index
    base.BuildContext.block = block

    def bake(d, ctx, part, driver_id, g):
        if FAIL:
            raise ValueError("The test made this build fail")
        o = d.Objects.add(part, Attrs({meta.KIND: meta.PART_KIND, meta.DRIVER: str(driver_id), meta.ROLE: part.role,
                                       meta.MATERIAL: part.material}))
        return o.Id
    engine._bake = bake
    return doc


def line(doc, *xy):
    """A line / polyline object through points in inches (the model is in feet)."""
    pts = [G.Point3d(x / 12.0, y / 12.0, 0) for x, y in xy]
    return doc.Objects.add(LineCurve(*pts) if len(pts) == 2 else G.PolylineCurve(pts))
