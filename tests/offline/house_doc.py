"""A Rhino document for the house starter's offline tests, made of McNeel's own rhino3dm objects: the layers,
linetypes, dimension styles and cameras that mindcanvas/house writes are the real ones, and save(path) puts them in a
.3dm file that rhino3dm reads back. Needs: python -m pip install rhino3dm

Not real here: undo (undo() calls the custom event the way Rhino does), picking, drawing, clipping."""
import copy
import math
import os
import sys
import types
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
import rhino3dm as r3
import System
import Rhino

G = Rhino.Geometry
FT = 1.0 / 12


# -- System and Rhino.Geometry: what the shared stand-ins don't have --------------------------------------------------
class Color(tuple):
    R, G, B = [property(lambda c, i=i: c[i]) for i in range(3)]


System.Drawing = types.SimpleNamespace(Color=types.SimpleNamespace(FromArgb=lambda r, g, b: Color((r, g, b, 255))))
System.Guid.Empty = System.Guid("00000000-0000-0000-0000-000000000000")
System.String, System.Double, System.Object = str, float, object
System.Enum = types.SimpleNamespace(Parse=lambda t, n: n)


def _vec_init(self, x=0.0, y=0.0, z=0.0):
    if hasattr(x, "X"):
        x, y, z = x.X, x.Y, x.Z
    self.X, self.Y, self.Z = float(x), float(y), float(z)


G.Vector3d.__init__ = _vec_init
G.Vector3d.__truediv__ = lambda a, k: G.Vector3d(a.X / k, a.Y / k, a.Z / k)


class Box(object):
    def __init__(self, a=None, b=None):
        pts = a if isinstance(a, (list, tuple)) else [p for p in (a, b) if p is not None]
        self.P = [G.Point3d(p.X, p.Y, p.Z) for p in pts]

    IsValid = property(lambda s: bool(s.P))
    Min = property(lambda s: G.Point3d(min(p.X for p in s.P), min(p.Y for p in s.P), min(p.Z for p in s.P)))
    Max = property(lambda s: G.Point3d(max(p.X for p in s.P), max(p.Y for p in s.P), max(p.Z for p in s.P)))
    Center = property(lambda s: G.Point3d(*[(getattr(s.Min, k) + getattr(s.Max, k)) / 2 for k in "XYZ"]))

    def Union(self, o):
        self.P += [G.Point3d(p) for p in (o.P if isinstance(o, Box) else [o])]


class _Empty(object):
    def __get__(self, *a):
        return Box()


Box.Empty = _Empty()
G.BoundingBox = Box


class Plane(object):
    def __init__(self, o=None, x=None, y=None):
        if isinstance(o, Plane):
            o, x, y = o.Origin, o.XAxis, o.YAxis
        self.Origin = G.Point3d(o) if o is not None else G.Point3d()
        if x is not None and y is None:
            z = G.Vector3d(x)
            z.Unitize()
            x = G.Vector3d(1, 0, 0) if abs(z.X) < 0.9 else G.Vector3d(0, 1, 0)
            y = G.Vector3d.CrossProduct(z, x)
        self.XAxis, self.YAxis = G.Vector3d(x or G.Vector3d(1, 0, 0)), G.Vector3d(y or G.Vector3d(0, 1, 0))

    ZAxis = Normal = property(lambda s: G.Vector3d.CrossProduct(s.XAxis, s.YAxis))
    OriginX, OriginY, OriginZ = [property(lambda s, k=k: getattr(s.Origin, k)) for k in "XYZ"]


G.Plane = Plane


# -- tables ---------------------------------------------------------------------------------------------------------------
class Real(object):
    """A rhino3dm object under RhinoCommon's names: colors have R G B, a name rhino3dm doesn't know raises."""
    def __init__(self, obj):
        self.__dict__["obj"] = obj

    def __getattr__(self, k):
        v = getattr(self.obj, k)
        return Color(v) if k.endswith("Color") else v

    def __setattr__(self, k, v):
        assert hasattr(type(self.obj), k), "{} has no {}".format(type(self.obj).__name__, k)
        if k == "UnitSystem":
            v = getattr(r3.UnitSystem, v)
        setattr(self.obj, k, tuple(v) if k.endswith("Color") else v)

    def Duplicate(self):
        d = type(self.obj)()
        d.CopyFrom(self.obj)
        return Real(d)


class DimensionStyle(Real):
    ArrowType, LengthDisplay = r3.DimensionStyle.ArrowType, r3.DimensionStyle.LengthDisplay
    ZeroSuppression, TextLocation = r3.DimensionStyle.ZeroSuppression, r3.DimensionStyle.TextLocation

    def __init__(self):
        Real.__init__(self, r3.DimensionStyle())


class Table(object):
    """Rows by index, deleted ones stay as None. With `real`, a table of the rhino3dm file: what is added is read back
    from it, with the id it got."""
    def __init__(self, real=None):
        self.items, self.real = [], real

    Count = property(lambda s: len(s.items))

    def __iter__(self):
        return iter([i for i in self.items if i is not None])

    def __getitem__(self, i):
        return self.items[i]

    def FindName(self, name):
        return next((i for i in self.items if i is not None and i.Name == name), None)

    def Find(self, name, *a):
        return next((n for n, i in enumerate(self.items) if i is not None and i.Name == name), -1)

    FindByName = Find

    def Add(self, item, *a):
        assert item.Name, "a table entry needs a name"
        assert self.Find(item.Name) < 0, "{} is there already".format(item.Name)
        return self.append(item)

    def append(self, item):
        if self.real is not None:
            self.real.Add(item.obj)
            item = Real(self.real[len(self.items)])
        self.items.append(item)
        return len(self.items) - 1

    def Modify(self, item, i, quiet):
        assert self.items[i] is not None and 0 <= i
        self.items[i] = item
        return True

    def Delete(self, name, *a):
        i = name if isinstance(name, int) else self.Find(name)
        self.items[i] = None
        return True


class Layers(Table):
    def path(self, layer):
        up = next((l for l in self if str(l.Id) == str(layer.ParentLayerId)), None)
        return (self.path(up) + "::" if up is not None else "") + layer.Name

    def FindByFullPath(self, path, missing):
        return next((i for i, l in enumerate(self.items) if l is not None and self.path(l) == path), missing)

    def Add(self, layer):
        assert r3.Layer.IsValidComponentName(layer.Name), layer.Name
        return self.append(layer)


class DimStyles(Table):
    CurrentIndex = 0
    CurrentId = property(lambda s: s.items[s.CurrentIndex].Id)

    def Add(self, d, reference):
        return Table.Add(self, d)

    def Find(self, key, *a):
        if isinstance(key, uuid.UUID):
            return next((i for i in self if i.Id == key), None)
        return Table.Find(self, key)

    def SetCurrent(self, i, quiet):
        self.CurrentIndex = i
        return True


class Named(object):
    def __init__(self, name, plane):
        self.Name, self.Plane = name, plane


class CPlanes(Table):
    def Add(self, name, plane):
        i = self.Find(name)
        if i >= 0:
            self.items[i] = Named(name, plane)
            return i
        self.items.append(Named(name, plane))
        return len(self.items) - 1


class NamedViews(Table):
    def __init__(self, doc):
        Table.__init__(self)
        self.doc = doc

    def Add(self, name, vid):
        vp = next(v.ActiveViewport for v in self.doc.Views.views if v.ActiveViewport.Id == vid)
        info = r3.ViewInfo()
        info.Name = name
        vp.info(info.Viewport)
        info.SetConstructionPlane(cplane3(name, vp.cplane.Plane))
        i = self.Find(name)
        if i >= 0:
            self.items[i] = info
            return i
        self.items.append(info)
        return len(self.items) - 1

    def Restore(self, i, vp):
        vp.take(self.items[i].Viewport)
        return True


def p3(p):
    return r3.Point3d(p.X, p.Y, p.Z)


def v3(v):
    return r3.Vector3d(v.X, v.Y, v.Z)


def cplane3(name, plane):
    c = r3.ConstructionPlane()
    c.Name, c.Plane = name, r3.Plane(p3(plane.Origin), v3(plane.XAxis), v3(plane.YAxis))
    return c


class Viewport(object):
    def __init__(self, name, look, up):
        self.Id, self.Name, self.DisplayMode, self.stack = System.Guid(), name, "Wireframe", []
        self.cplane = types.SimpleNamespace(Plane=Plane(), GridSpacing=1.0)
        self.parallel, self.lens, self.width = True, 50.0, 60.0
        self.target, self.cam, self.up = G.Point3d(), G.Point3d(*[-100 * c for c in look]), G.Vector3d(*up)

    def ChangeToParallelProjection(self, symmetric):
        self.parallel = True
        return True

    def ChangeToPerspectiveProjection(self, symmetric, lens):
        self.parallel, self.lens = False, lens
        return True

    def SetCameraLocations(self, target, camera):
        self.target, self.cam = G.Point3d(target), G.Point3d(camera)

    CameraUp = property(lambda s: s.up, lambda s, v: setattr(s, "up", G.Vector3d(v)))

    def direction(self):
        d = self.target - self.cam
        d.Unitize()
        return d

    def ZoomBoundingBox(self, box):
        assert box.IsValid
        self.width = box.Min.DistanceTo(box.Max)
        return True

    def info(self, v):
        """The camera into a real ViewportInfo; it refuses one that sees nothing or is upside down."""
        v.SetCameraLocation(p3(self.cam))
        v.SetCameraDirection(v3(self.target - self.cam))
        assert v.SetCameraUp(v3(self.up)) and v.IsValidCamera, "looks along its own up: " + self.Name
        v.SetScreenPort(0, 800, 600, 0, 0, 65535)
        far = self.cam.DistanceTo(self.target)
        half = self.width / 2
        if self.parallel:
            v.ChangeToParallelProjection(True)
            assert v.SetFrustum(-half, half, -half * 0.75, half * 0.75, far / 100, far * 4)
        else:
            v.ChangeToPerspectiveProjection(far, True, self.lens)
        assert v.IsValid, "not a valid view: " + self.Name
        return v

    def take(self, v):
        self.parallel, self.width = v.IsParallelProjection, v.FrustumWidth
        c, d = v.CameraLocation, G.Vector3d(v.CameraDirection)
        d.Unitize()
        self.cam, self.up = G.Point3d(c.X, c.Y, c.Z), G.Vector3d(v.CameraUp)
        self.target = self.cam + d * 100

    def ConstructionPlane(self):
        return self.cplane.Plane

    def GetConstructionPlane(self):
        return copy.deepcopy(self.cplane)

    def SetConstructionPlane(self, c):
        self.cplane = copy.deepcopy(c) if hasattr(c, "GridSpacing") else types.SimpleNamespace(Plane=Plane(c), GridSpacing=self.cplane.GridSpacing)

    STATE = ("parallel", "lens", "width", "target", "cam", "up")

    def PushViewProjection(self):
        self.stack.append(dict((k, copy.deepcopy(getattr(self, k))) for k in self.STATE))

    def PopViewProjection(self):
        for k, v in self.stack.pop().items():
            setattr(self, k, v)
        return True

    def state(self):
        return [repr(getattr(self, k)) for k in ("parallel", "width", "target", "cam")] + [self.DisplayMode, repr(self.cplane.Plane.Origin)]


class View(object):
    def __init__(self, *a):
        self.ActiveViewport = Viewport(*a)

    def Redraw(self):
        pass


class Views(object):
    RedrawEnabled = True

    def __init__(self):
        self.views = [View("Top", (0, 0, -1), (0, 1, 0)), View("Perspective", (-1, 1, -1), (0, 0, 1)), View("Front", (0, 1, 0), (0, 0, 1)),
                      View("Right", (-1, 0, 0), (0, 0, 1))]
        self.views[2].ActiveViewport.cplane.Plane = Plane(G.Point3d(), G.Vector3d(1, 0, 0), G.Vector3d(0, 0, 1))
        self.views[3].ActiveViewport.cplane.Plane = Plane(G.Point3d(), G.Vector3d(0, 1, 0), G.Vector3d(0, 0, 1))
        self.ActiveView = self.views[0]

    def GetStandardRhinoViews(self):
        return list(self.views)

    def Redraw(self):
        pass


class Attrs(object):
    def __init__(self):
        self.d, self.Name, self.LayerIndex = {}, "", 0

    def GetUserString(self, k):
        return self.d.get(k)

    def SetUserString(self, k, v):
        self.d[k] = v


class Obj(object):
    IsDeleted = False

    def __init__(self, geometry, attrs=None):
        self.Id, self.Geometry, self.Attributes = System.Guid(), geometry, attrs or Attrs()


class ClipPlane(Obj):
    def __init__(self, plane, ids, attrs):
        Obj.__init__(self, None, attrs)
        self.ids = list(ids)
        self.ClippingPlaneGeometry = types.SimpleNamespace(Plane=plane, ViewportIds=lambda: list(self.ids))

    def AddClipViewport(self, vp, commit):
        assert vp.Id not in self.ids
        self.ids.append(vp.Id)
        return True

    def RemoveClipViewport(self, vp, commit):
        self.ids.remove(vp.Id)
        return True


class Objects(object):
    def __init__(self):
        self.d = []

    def add(self, geometry, **user):
        o = Obj(geometry)
        o.Attributes.d.update(user)
        self.d.append(o)
        return o

    def ObjectCount(self, settings):
        return len(self.d)

    def GetObjectList(self, settings):
        return list(self.d)

    def FindByObjectType(self, t):
        return [o for o in self.d if isinstance(o, ClipPlane)]

    def FindByUserString(self, k, v, exact):
        return [o for o in self.d if o.Attributes.GetUserString(k) == v]

    def FindId(self, i):
        return next((o for o in self.d if o.Id == i), None)

    def Delete(self, i, quiet):
        self.d = [o for o in self.d if o.Id != i]
        return True

    def Transform(self, i, xf, delete):
        o = self.FindId(i)
        p = o.ClippingPlaneGeometry.Plane
        p.Origin.Transform(xf)
        return o.Id

    def AddClippingPlane(self, plane, u, v, ids, attrs):
        assert u > 0 and v > 0
        self.d.append(ClipPlane(Plane(plane), ids, attrs))
        return self.d[-1].Id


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

    def __init__(self, unit="Millimeters"):
        self.ModelUnitSystem, self.PageUnitSystem = unit, "Millimeters"
        self.ModelAbsoluteTolerance, self.ModelAngleToleranceDegrees = 0.01, 1.0
        self.ModelDistanceDisplayMode, self.ModelDistanceDisplayPrecision = "Decimal", 3
        self.ModelSpaceAnnotationScalingEnabled = self.LayoutSpaceAnnotationScalingEnabled = False
        self.file = f = r3.File3dm()
        self.Layers, self.Linetypes, self.DimStyles = Layers(f.Layers), Table(f.Linetypes), DimStyles(f.DimStyles)
        self.NamedConstructionPlanes, self.Views = CPlanes(), Views()
        self.NamedViews = NamedViews(self)
        self.Objects, self.Strings = Objects(), Strings()
        self.InstanceDefinitions = types.SimpleNamespace(ActiveCount=0)
        self.undo_events, self.templates = [], []
        default, base = DimensionStyle(), Real(r3.Layer())
        default.Name = base.Name = "Default"
        self.DimStyles.Add(default, False)
        self.Layers.Add(base)

    def AdjustModelUnitSystem(self, u, scale):
        self.ModelUnitSystem = u

    def AddCustomUndoEvent(self, name, fn, tag=None):
        self.undo_events.append((name, fn, tag))
        return True

    def undo(self):
        """Undo (and, called again, Redo): the custom event, then Idle."""
        name, fn, tag = self.undo_events.pop()
        fn(None, types.SimpleNamespace(Document=self, Tag=tag))
        for h in list(Rhino.RhinoApp.Idle.handlers):
            h(None, None)

    def SaveAsTemplate(self, path):
        self.templates.append(path)
        return self.save(path)

    def state(self):
        """Everything a second run must not change."""
        return {
            "layers": [(self.Layers.path(l), tuple(l.Color), l.PlotWeight, l.LinetypeIndex) for l in self.Layers],
            "linetypes": [(t.Name, t.PatternLength) for t in self.Linetypes],
            "dimensions": [(d.Name, d.DimensionScale, d.TextHeight) for d in self.DimStyles],
            "cplanes": [(c.Name, repr(c.Plane.Origin)) for c in self.NamedConstructionPlanes],
            "views": [(v.Name, str(v.Viewport.CameraLocation), v.Viewport.FrustumWidth) for v in self.NamedViews],
            "text": dict(self.Strings.d), "objects": len(self.Objects.d), "current": self.DimStyles.CurrentIndex,
            "settings": (self.ModelUnitSystem, self.ModelDistanceDisplayMode, self.ModelSpaceAnnotationScalingEnabled),
            "viewports": [v.ActiveViewport.state() for v in self.Views.views]}

    def save(self, path):
        """Write it all to a .3dm with rhino3dm."""
        f = self.file
        f.Settings.ModelUnitSystem = getattr(r3.UnitSystem, self.ModelUnitSystem)
        f.Settings.PageUnitSystem = getattr(r3.UnitSystem, self.PageUnitSystem)
        f.Settings.ModelAbsoluteTolerance = self.ModelAbsoluteTolerance
        f.Settings.ModelDistanceDisplayPrecision = self.ModelDistanceDisplayPrecision
        f.Settings.CurrentDimensionStyleId = self.DimStyles.CurrentId
        f.NamedConstructionPlanes.Clear()
        f.NamedViews.Clear()
        for c in self.NamedConstructionPlanes:
            f.NamedConstructionPlanes.Add(cplane3(c.Name, c.Plane))
        for v in self.NamedViews:
            f.NamedViews.Add(v)
        for (s, e), v in self.Strings.d.items():
            f.Strings.SetString(s, e, v)
        return f.Write(path, 8)


class Event(object):
    def __init__(self):
        self.handlers = []

    def __iadd__(self, fn):
        self.handlers.append(fn)
        return self

    def __isub__(self, fn):
        self.handlers.remove(fn)
        return self


def scale(a, b):
    return {"Feet": FT, "ft": FT, "Inches": 1.0, "Millimeters": 25.4}[b]


def install(unit="Millimeters"):
    """A new document as ActiveDoc. Returns it."""
    doc, lines = Doc(unit), []
    Rhino.UnitSystem = types.SimpleNamespace(Inches="Inches", Feet="Feet", Millimeters="Millimeters")
    Rhino.RhinoMath.UnitScale = staticmethod(scale)
    Rhino.DocObjects = types.SimpleNamespace(
        Layer=lambda: Real(r3.Layer()), Linetype=lambda: Real(r3.Linetype()), DimensionStyle=DimensionStyle, ObjectAttributes=Attrs, ObjectType=types.SimpleNamespace(ClipPlane=1),
        ObjectEnumeratorSettings=types.SimpleNamespace, Font=Font)
    Rhino.Display = types.SimpleNamespace(RhinoPageView=type("Page", (), {}), DisplayModeDescription=types.SimpleNamespace(
        FindByName=lambda n: n), DisplayPipelineAttributes=object)
    Rhino.UI = types.SimpleNamespace(DistanceDisplayMode=types.SimpleNamespace(FeetInches="FeetInches"))
    Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=doc, FromRuntimeSerialNumber=lambda n: doc)
    Rhino.RhinoApp = types.SimpleNamespace(WriteLine=lines.append, Idle=Event(), lines=lines)
    sys.modules["scriptcontext"] = types.SimpleNamespace(sticky={}, doc=doc)
    return doc


class Font(object):
    def __new__(cls, name):
        return r3.Font(name)

    FromQuartetProperties = staticmethod(lambda name, bold, italic: r3.Font(name))


def driver(doc, kind, assembly, params, *xyz):
    """A wall / floor curve the plugin made, by its points in feet."""
    import json
    from mindcanvas import meta
    pts = [G.Point3d(*p) for p in xyz]
    geometry = types.SimpleNamespace(GetBoundingBox=lambda exact: Box(pts))
    return doc.Objects.add(geometry, **{meta.KIND: "driver", meta.TYPE: kind, meta.ASSEMBLY: assembly, meta.PARAMS: json.dumps(params)})
