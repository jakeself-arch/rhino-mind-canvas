"""A stand-in Rhino document for the siding / trim tests: walls, joins and openings are worked out for real
against tests/offline/fake, the other layers build one stand-in part each, and siding / trim solids are kept
as finishes.field.Solid (inches), so the tests can measure them."""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
import System
import Rhino

sys.modules.setdefault("scriptcontext", types.SimpleNamespace(sticky={}))
G = Rhino.Geometry


class Plane(object):
    def __init__(self, o, x=None, y=None):
        self.Origin, self.XAxis, self.YAxis = o, x, y


G.Plane = Plane


def _next_kink(self, kind, t0, t1):
    """A corner of the polyline past t0, or False."""
    s = 0.0
    for (_, a, b, L), (_, c, d, _) in zip(self._segs(), self._segs()[1:]):
        s += L
        if s > t0 + 1e-9 and s < t1 - 1e-9 and G.Vector3d.VectorAngle(b - a, d - c) > 0.01:
            return True, s
    return False, t1


G.PolylineCurve.GetNextDiscontinuity = _next_kink


class Attrs(object):
    def __init__(self, d=None):
        self.d, self.LayerIndex, self.groups = dict(d or {}), 0, []

    def GetUserString(self, k):
        return self.d.get(k)

    def SetUserString(self, k, v):
        self.d[k] = v

    def AddToGroup(self, i):
        self.groups.append(i)

    def GetGroupList(self):
        return list(self.groups) or None

    def RemoveFromAllGroups(self):
        del self.groups[:]

    def Duplicate(self):
        a = Attrs(self.d)
        a.LayerIndex, a.groups = self.LayerIndex, list(self.groups)
        return a


class Obj(object):
    def __init__(self, geom, attrs=None):
        self.Id, self.Geometry, self.Attributes, self.IsDeleted = System.Guid(), geom, attrs or Attrs(), False


class Objects(object):
    def __init__(self):
        self.d = {}
        self.refuse = None          # a test's "Rhino can't add this": attrs -> bool

    def FindId(self, i):
        o = self.d.get(str(i))
        return None if o is None or o.IsDeleted else o

    def FindByUserString(self, k, v, exact):
        return [o for o in self.d.values() if not o.IsDeleted and o.Attributes.GetUserString(k) == v]

    def Add(self, geom, attrs=None):
        if self.refuse is not None and self.refuse(attrs):
            return System.Guid.Empty
        o = Obj(geom, attrs)
        self.d[str(o.Id)] = o
        return o.Id

    def AddCurve(self, geom, attrs=None):
        return self.Add(geom, attrs)

    def ModifyAttributes(self, o, attrs, quiet):
        self.d[str(o.Id if hasattr(o, "Id") else o)].Attributes = attrs
        return True

    def Replace(self, i, geom):
        self.d[str(i)].Geometry = geom
        return True

    def Delete(self, o, quiet):
        o = o if isinstance(o, Obj) else self.FindId(o)
        if o is None:
            return False
        o.IsDeleted = True
        return True


class Strings(object):
    def __init__(self):
        self.d = {}

    def GetValue(self, s, e):
        return self.d.get((s, e))

    def SetString(self, s, e, v):
        self.d[(s, e)] = v

    def Delete(self, s, e):
        self.d.pop((s, e), None)


class Doc(object):
    RuntimeSerialNumber = 1
    ModelAbsoluteTolerance = 0.001 / 12
    ModelUnitSystem = "ft"
    UndoActive = RedoActive = False

    def __init__(self):
        self.Objects, self.Strings = Objects(), Strings()
        self.records, self.open, self.custom = [], None, []
        self.Layers = types.SimpleNamespace(Count=0)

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

    def AddCustomUndoEvent(self, desc, fn, tag=None):
        self.custom.append((fn, tag))
        return True


BUILDS = []            # driver ids whose whole wall was rebuilt


def install():
    """(doc, lib): an empty document as the active one, with the stand-in build steps."""
    doc = Doc()
    Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=doc, FromRuntimeSerialNumber=lambda n: doc)
    Rhino.RhinoApp = types.SimpleNamespace(WriteLine=lambda s: None)
    Rhino.DocObjects = types.SimpleNamespace(ObjectAttributes=Attrs)
    from mindcanvas import components, docutil, engine, library
    from mindcanvas.components.base import Part, REGISTRY
    from mindcanvas.finishes import build
    from mindcanvas.joins import geom
    from mindcanvas.kinds import wall
    from mindcanvas.openings import units as unitparts
    docutil.ensure_group = lambda d, n: 0
    docutil.ensure_layer = lambda d, *a: 0
    docutil.ensure_driver_layer = lambda d: 0
    docutil.ensure_material_layer = lambda d, lib, m: 0

    class Stub(object):
        def build(self, ctx, band):
            return [Part(None, band.material, extra={})]
    for name in list(REGISTRY):
        if name not in ("siding", "trimset", "siding_backing", "void"):
            fit = getattr(REGISTRY[name], "layer_thickness", None)
            REGISTRY[name] = Stub()
            if fit is not None:
                REGISTRY[name].layer_thickness = fit
    unitparts.build = lambda ctx, op: []
    geom.roof_infill = lambda ctx: []
    build.mesh = lambda S, s, ngons=True: S
    build.solid = lambda S, s, tol: S
    engine._follow_masses = lambda d, c: None
    engine._follow_wall_mass = lambda d, c, i: None
    real = wall.build

    def counted(ctx):
        BUILDS.append(ctx.driver_id)
        return real(ctx)
    wall.build = counted
    return doc, library.get()


WOOD, PART = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"


def curve(*xy):
    return G.PolylineCurve([G.Point3d(x, y, 0) for x, y in xy])


def add_wall(doc, lib, *xy, **prm):
    """A wall through points in feet; returns its driver id."""
    from mindcanvas import engine
    asm = prm.pop("assembly", WOOD)
    prm.setdefault("height", 108)
    i = doc.Objects.Add(curve(*xy), Attrs())
    engine.create(doc, doc.Objects.FindId(i), asm, prm, lib)
    return str(i)


def add_opening(doc, lib, wall_id, type_name, station_in, **prm):
    from mindcanvas import engine
    from mindcanvas.openings import core
    o = core.create(doc, doc.Objects.FindId(wall_id), type_name, dict(prm, station=station_in), None, lib)
    engine.build(doc, wall_id, lib)
    return str(o.Id)


def finishes(doc, wall_id, tag=None):
    """[(Solid, attributes dict)] of a wall's siding / trim parts."""
    from mindcanvas import meta
    return [(o.Geometry, o.Attributes.d) for o in meta.parts_of(doc, wall_id)
            if o.Attributes.d.get("mc.x.finish") and (tag is None or o.Attributes.d["mc.x.finish"] == tag)]
