"""A stand-in for the part of Rhino that the drawing set tools touch: a document with layers, objects, blocks,
layouts and details. Import it before anything of mindcanvas. It behaves like Rhino where the tools count on it:
a changed object is a new object under the same id, a deleted one can come back, a detail's camera and scale are
committed separately, layouts can't be undone."""

import math
import os
import sys
import types
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class Any(object):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Any()

    def __call__(self, *a, **k):
        return Any()

    def __iter__(self):
        return iter(())

    def __iadd__(self, o):
        return self

    def __isub__(self, o):
        return self


def module(name, **members):
    m = types.ModuleType(name)
    m.__dict__.update(members)
    m.__getattr__ = lambda n: (_ for _ in ()).throw(AttributeError(n)) if n.startswith("__") else Any()
    sys.modules[name] = m
    return m


# -- System -------------------------------------------------------------------------------------------------------------
class Guid(object):
    def __init__(self, s=None):
        self.s = str(s or uuid.uuid4())
        uuid.UUID(self.s)

    def __str__(self):
        return self.s

    def __eq__(self, o):
        return isinstance(o, Guid) and self.s == o.s

    def __ne__(self, o):
        return not self == o

    def __hash__(self):
        return hash(self.s)

    @staticmethod
    def NewGuid():
        return Guid()


Guid.Empty = Guid("00000000-0000-0000-0000-000000000000")


class Color(tuple):
    @staticmethod
    def FromArgb(*rgb):
        return Color(rgb)


class Generic(object):
    def __class_getitem__(cls, t):
        return lambda x=None, *a: x


# -- geometry -------------------------------------------------------------------------------------------------------------
class Vector3d(object):
    def __init__(self, x=0.0, y=0.0, z=0.0):
        if isinstance(x, (Vector3d, Point3d)):
            x, y, z = x.X, x.Y, x.Z
        self.X, self.Y, self.Z = float(x), float(y), float(z)

    def __mul__(self, o):
        if isinstance(o, Vector3d):
            return self.X * o.X + self.Y * o.Y + self.Z * o.Z
        return Vector3d(self.X * o, self.Y * o, self.Z * o)

    def __neg__(self):
        return Vector3d(-self.X, -self.Y, -self.Z)

    def Unitize(self):
        L = math.sqrt(self * self)
        self.X, self.Y, self.Z = self.X / L, self.Y / L, self.Z / L
        return True

    @staticmethod
    def CrossProduct(a, b):
        return Vector3d(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X)



class Point3d(object):
    def __init__(self, x=0.0, y=0.0, z=0.0):
        if isinstance(x, (Point3d, Vector3d)):
            x, y, z = x.X, x.Y, x.Z
        self.X, self.Y, self.Z = float(x), float(y), float(z)

    def __add__(self, v):
        return Point3d(self.X + v.X, self.Y + v.Y, self.Z + v.Z)

    def __sub__(self, o):
        return (Vector3d if isinstance(o, Point3d) else Point3d)(self.X - o.X, self.Y - o.Y, self.Z - o.Z)

    def DistanceTo(self, o):
        return math.sqrt((self.X - o.X) ** 2 + (self.Y - o.Y) ** 2 + (self.Z - o.Z) ** 2)

    def Transform(self, x):
        self.X, self.Y, self.Z = x.apply(self)


Point3d.Origin = Point3d(0, 0, 0)
Vector3d.XAxis, Vector3d.YAxis, Vector3d.ZAxis = Vector3d(1, 0, 0), Vector3d(0, 1, 0), Vector3d(0, 0, 1)


class Point2d(object):
    def __init__(self, x=0.0, y=0.0):
        self.X, self.Y = float(x), float(y)


class Plane(object):
    def __init__(self, o, x=None, y=None):
        self.Origin = Point3d(o)
        self.XAxis, self.YAxis = Vector3d(1, 0, 0), Vector3d(0, 1, 0)
        if y is not None:
            self.XAxis, self.YAxis = Vector3d(x), Vector3d(y)
            self.ZAxis = Vector3d.CrossProduct(self.XAxis, self.YAxis)
        else:
            self.ZAxis = Vector3d(x) if x is not None else Vector3d(0, 0, 1)
        self.Normal = self.ZAxis

    OriginX, OriginY, OriginZ = (property(lambda s: s.Origin.X), property(lambda s: s.Origin.Y), property(lambda s: s.Origin.Z))


Plane.WorldXY = Plane(Point3d.Origin)


class Transform(object):
    def __init__(self, m=None):
        self.m = m or [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]

    def __getitem__(self, ij):
        return self.m[ij[0]][ij[1]]

    def __mul__(self, o):
        return Transform([[sum(self.m[i][k] * o.m[k][j] for k in range(4)) for j in range(4)] for i in range(4)])

    def apply(self, p):
        return [self.m[i][0] * p.X + self.m[i][1] * p.Y + self.m[i][2] * p.Z + self.m[i][3] for i in range(3)]

    IsIdentity = property(lambda s: s.m == Transform().m)

    def TryGetInverse(self):
        n = 4
        a = [list(r) + [1.0 if i == j else 0.0 for j in range(n)] for i, r in enumerate(self.m)]
        for c in range(n):
            p = max(range(c, n), key=lambda r: abs(a[r][c]))
            a[c], a[p] = a[p], a[c]
            q = a[c][c]
            a[c] = [v / q for v in a[c]]
            for r in range(n):
                if r != c:
                    f = a[r][c]
                    a[r] = [v - f * w for v, w in zip(a[r], a[c])]
        return True, Transform([r[n:] for r in a])

    @staticmethod
    def Translation(x, y=None, z=None):
        if y is None:
            x, y, z = x.X, x.Y, x.Z
        return Transform([[1.0, 0.0, 0.0, x], [0.0, 1.0, 0.0, y], [0.0, 0.0, 1.0, z], [0.0, 0.0, 0.0, 1.0]])

    @staticmethod
    def Rotation(a, axis, c):
        assert axis.Z == 1
        s, t = math.sin(a), math.cos(a)
        r = Transform([[t, -s, 0.0, 0.0], [s, t, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]])
        return Transform.Translation(c.X, c.Y, c.Z) * r * Transform.Translation(-c.X, -c.Y, -c.Z)

    @staticmethod
    def Scale(at, fx, fy=None, fz=None):
        c = at.Origin if isinstance(at, Plane) else at
        fy, fz = (fx, fx) if fy is None else (fy, fz)
        r = Transform([[fx, 0.0, 0.0, 0.0], [0.0, fy, 0.0, 0.0], [0.0, 0.0, fz, 0.0], [0.0, 0.0, 0.0, 1.0]])
        return Transform.Translation(c.X, c.Y, c.Z) * r * Transform.Translation(-c.X, -c.Y, -c.Z)


Transform.Identity = Transform()


class BoundingBox(object):
    def __init__(self, a=None, b=None):
        self.Min, self.Max = a, b

    IsValid = property(lambda s: s.Min is not None)
    Center = property(lambda s: Point3d(0.5 * (s.Min.X + s.Max.X), 0.5 * (s.Min.Y + s.Max.Y), 0.5 * (s.Min.Z + s.Max.Z)))

    @staticmethod
    def of(pts):
        pts = list(pts)
        if not pts:
            return BoundingBox()
        return BoundingBox(Point3d(*(min(getattr(p, c) for p in pts) for c in "XYZ")), Point3d(*(max(getattr(p, c) for p in pts) for c in "XYZ")))

    def Union(self, o):
        ps = [p for p in (self.Min, self.Max) + ((o.Min, o.Max) if isinstance(o, BoundingBox) else (o,)) if p is not None]
        b = BoundingBox.of(ps)
        self.Min, self.Max = b.Min, b.Max


class _Empty(object):
    def __get__(self, o, t):
        return BoundingBox()


BoundingBox.Empty = _Empty()


class GeometryBase(object):
    P = ()

    def Duplicate(self):
        import copy
        return copy.deepcopy(self)

    def GetBoundingBox(self, accurate):
        return BoundingBox.of(self.P)

    def Transform(self, x):
        for p in self.P:
            p.Transform(x)
        return True

    def DataCRC(self, r):
        import zlib
        return zlib.crc32(repr([(round(p.X, 6), round(p.Y, 6), round(p.Z, 6)) for p in self.P]).encode())


class Curve(GeometryBase):
    pass


class Interval(object):
    def __init__(self, a, b):
        self.T0, self.T1, self.Mid = a, b, 0.5 * (a + b)


class PolylineCurve(Curve):
    def __init__(self, pts):
        self.P = [Point3d(p) for p in pts]

    IsClosed = property(lambda s: len(s.P) > 2 and s.P[0].DistanceTo(s.P[-1]) < 1e-9)
    PointAtStart = property(lambda s: Point3d(s.P[0]))
    PointAtEnd = property(lambda s: Point3d(s.P[-1]))
    Domain = property(lambda s: Interval(0.0, s.GetLength()))

    def GetLength(self):
        return sum(a.DistanceTo(b) for a, b in zip(self.P, self.P[1:]))

    def TryGetPolyline(self):
        return True, [Point3d(p) for p in self.P]

    def _at(self, t):
        for a, b in zip(self.P, self.P[1:]):
            L = a.DistanceTo(b)
            if t <= L or b is self.P[-1]:
                return a, b, L, min(max(t / L, 0.0), 1.0)
            t -= L

    def PointAt(self, t):
        a, b, L, f = self._at(t)
        return Point3d(a.X + (b.X - a.X) * f, a.Y + (b.Y - a.Y) * f, a.Z + (b.Z - a.Z) * f)

    def TangentAt(self, t):
        a, b, L, f = self._at(t)
        return Vector3d((b.X - a.X) / L, (b.Y - a.Y) / L, (b.Z - a.Z) / L)

    def ClosestPoint(self, p):
        best, s = None, 0.0
        for a, b in zip(self.P, self.P[1:]):
            L = a.DistanceTo(b)
            d = b - a
            f = min(max(((p - a) * d) / (L * L), 0.0), 1.0)
            q = a + d * f
            if best is None or q.DistanceTo(p) < best[0]:
                best = (q.DistanceTo(p), s + f * L)
            s += L
        return True, best[1]

    def DuplicateCurve(self):
        return PolylineCurve(self.P)

    def Reverse(self):
        self.P.reverse()
        return True

    def ClosedCurveOrientation(self, z):
        a = sum(p.X * q.Y - q.X * p.Y for p, q in zip(self.P, self.P[1:]))
        return "ccw" if a > 0 else "cw"


class LineCurve(PolylineCurve):
    def __init__(self, a, b):
        PolylineCurve.__init__(self, [a, b])


class Hatch(GeometryBase):
    @staticmethod
    def Create(plane, outer, inner, index, rot, scale):
        h = Hatch()
        h.outer, h.inner = outer, list(inner)
        h.P = [p for c in [outer] + h.inner for p in c.P]
        return h

    def Get3dCurves(self, outer):
        return [self.outer] if outer else self.inner


class AnnotationBase(GeometryBase):
    pass


class Dimension(AnnotationBase):
    def __init__(self, box, text):
        self.box, self.PlainText = box, text
        self.P = [Point3d(box[0], box[1], 0), Point3d(box[2], box[3], 0)]

    def GetTextRectangle(self):
        return True, self.P


class TextEntity(AnnotationBase):
    PlainText = ""
    TextHeight = 0.0
    TextHorizontalAlignment = "Left"
    TextVerticalAlignment = None
    Font = None

    @staticmethod
    def Create(text, plane, style, wrapped, width, rot):
        t = TextEntity()
        t.PlainText, t.P = text, [Point3d(plane.Origin)]
        return t

    def GetBoundingBox(self, accurate):
        from mindcanvas.sheets import textsize
        w, h = textsize.size(self.PlainText, self.TextHeight)
        p = self.P[0]
        x = p.X - {"Left": 0.0, "Center": 0.5, "Right": 1.0}[self.TextHorizontalAlignment] * w
        return BoundingBox(Point3d(x, p.Y + 0.5 * self.TextHeight - h, p.Z), Point3d(x + w, p.Y + 0.5 * self.TextHeight, p.Z))


class Brep(GeometryBase):
    """A box, or any solid given by points."""

    def __init__(self, x0=0, y0=0, z0=0, x1=1, y1=1, z1=1):
        self.P = [Point3d(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


class Extrusion(GeometryBase):
    pass


class Surface(GeometryBase):
    pass


class Mesh(GeometryBase):
    pass


class SubD(GeometryBase):
    pass


class InstanceReferenceGeometry(GeometryBase):
    pass


class CurveOrientation(object):
    CounterClockwise, Clockwise = "ccw", "cw"


class DetailGeometry(GeometryBase):
    def __init__(self, a, b):
        self.P = [Point3d(a.X, a.Y, 0), Point3d(b.X, b.Y, 0)]
        self.IsProjectionLocked, self.scale = False, None

    def SetScale(self, model, mu, page, pu):
        assert not self.IsProjectionLocked
        self.scale = page / model              # page inches per model inch
        return True

    @property
    def PageToModelRatio(self):
        return self.scale * DOC.k_page / DOC.k_model if self.scale else 0.0


# -- objects ---------------------------------------------------------------------------------------------------------------------
class Attributes(object):
    def __init__(self):
        self.user, self.groups = {}, []
        self.LayerIndex, self.Name, self.Visible = 0, "", True
        self.ColorSource, self.PlotColorSource, self.PlotWeightSource, self.LinetypeSource = ("ColorFromLayer", "PlotColorFromLayer",
                                                                                              "PlotWeightFromLayer", "LinetypeFromLayer")
        self.ObjectColor, self.PlotColor, self.PlotWeight, self.LinetypeIndex = None, None, 0.0, -1
        self.Space, self.ViewportId, self.DisplayOrder = "ModelSpace", Guid.Empty, 0

    def Duplicate(self):
        a = Attributes()
        a.__dict__.update(self.__dict__)
        a.user, a.groups = dict(self.user), list(self.groups)
        return a

    def SetUserString(self, k, v):
        if v is None:
            self.user.pop(k, None)
        else:
            assert isinstance(v, str), (k, v)
            self.user[k] = v

    def GetUserString(self, k):
        return self.user.get(k)

    def DeleteUserString(self, k):
        self.user.pop(k, None)

    def RemoveFromAllGroups(self):
        self.groups = []

    def AddToGroup(self, i):
        if i not in self.groups:
            self.groups.append(i)


class RhinoObject(object):
    serial = 0

    def __init__(self, doc, geom, attrs, i=None):
        RhinoObject.serial += 1
        self.RuntimeSerialNumber = RhinoObject.serial
        self.Document, self.Geometry, self.Attributes, self.Id, self.IsDeleted = doc, geom, attrs, i or Guid(), False

    Visible = property(lambda s: s.Attributes.Visible)


class InstanceObject(RhinoObject):
    def __init__(self, doc, idef, xform, attrs, i=None):
        g = GeometryBase()
        g.P = [Point3d(p) for o in idef.objects for p in o.Geometry.P] or [Point3d(0, 0, 0)]
        for p in g.P:
            p.Transform(xform)
        RhinoObject.__init__(self, doc, g, attrs, i)
        self.InstanceDefinition, self.InstanceXform = idef, xform

    @property
    def InsertionPoint(self):
        p = Point3d(0, 0, 0)
        p.Transform(self.InstanceXform)
        return p


class ClippingPlaneObject(RhinoObject):
    ClippingPlaneGeometry = property(lambda s: s.Geometry)


class ClipGeometry(GeometryBase):
    def __init__(self, plane):
        self.Plane, self.Normal, self.P = plane, plane.Normal, [plane.Origin]


class DetailViewObject(RhinoObject):
    """The camera and the scale of a detail live in two places that are committed apart, as in Rhino."""

    def __init__(self, doc, geom, attrs, i=None, target=None):
        RhinoObject.__init__(self, doc, geom, attrs, i)
        self.target = target or Point3d(0, 0, 0)
        self.Viewport = Any()
        vp = self.Viewport = types.SimpleNamespace(pending=None)
        vp.SetCameraLocations = lambda t, c: setattr(vp, "pending", Point3d(t))

    DetailGeometry = property(lambda s: s.Geometry)

    def CommitViewportChanges(self):
        if self.Viewport.pending is not None:
            assert not self.Geometry.IsProjectionLocked
            self.target, self.Viewport.pending = self.Viewport.pending, None
        return True

    def CommitChanges(self):
        return True

    @property
    def WorldToPageTransform(self):
        c = self.GetCenter()
        k = (self.Geometry.scale or 1.0) * DOC.k_page / DOC.k_model
        return Transform.Translation(c.X, c.Y, 0) * Transform.Scale(Point3d.Origin, k) * Transform.Translation(-self.target.X, -self.target.Y, -self.target.Z)

    def GetCenter(self):
        b = self.Geometry.GetBoundingBox(True)
        return Point3d(0.5 * (b.Min.X + b.Max.X), 0.5 * (b.Min.Y + b.Max.Y), 0)


class ObjectType(object):
    ClipPlane, Annotation, AnyObject = "clip", "note", "any"


class Objects(object):
    def __init__(self, doc):
        self.doc, self.all = doc, {}
        self.fail_after = None             # raise at the n-th added object from now: tests of rolling back

    def _put(self, o):
        if self.fail_after is not None:
            self.fail_after -= 1
            if self.fail_after < 0:
                self.fail_after = None
                raise RuntimeError("Rhino ran into trouble")
        self.all[o.Id] = o
        return o.Id

    def Add(self, geom, attrs=None):
        return self._put(RhinoObject(self.doc, geom, (attrs or Attributes()).Duplicate()))

    AddCurve = AddText = AddHatch = Add

    def AddInstanceObject(self, index, xform, attrs):
        return self._put(InstanceObject(self.doc, self.doc.InstanceDefinitions[index], xform, attrs.Duplicate()))

    def live(self):
        return [o for o in self.all.values() if not o.IsDeleted]

    def __iter__(self):
        return iter(self.live())

    def FindId(self, i):
        o = self.all.get(i)
        return o if o is not None and not o.IsDeleted else None

    def FindByUserString(self, k, pattern, case):
        return [o for o in self.live() if o.Attributes.user.get(k) is not None and pattern in ("*", o.Attributes.user[k])]

    def FindByObjectType(self, t):
        if t == ObjectType.ClipPlane:
            return [o for o in self.live() if isinstance(o, ClippingPlaneObject)]
        if t == ObjectType.Annotation:
            return [o for o in self.live() if isinstance(o.Geometry, AnnotationBase)]
        return self.live()

    def GetObjectList(self, settings):
        return self.live()

    def GetSelectedObjects(self, a, b):
        return []

    def UnselectAll(self):
        return 0

    def Select(self, i):
        return True

    def Delete(self, x, quiet=True):
        o = self.all.get(x) if isinstance(x, Guid) else self.all.get(x.Id)
        if o is None or o.IsDeleted:
            return False
        o.IsDeleted = True
        return True

    def Undelete(self, o):
        self.all[o.Id] = o
        o.IsDeleted = False
        return True

    def ModifyAttributes(self, x, attrs, quiet=True):
        o = self.all[x if isinstance(x, Guid) else x.Id]
        assert not o.IsDeleted
        o.Attributes = attrs.Duplicate()
        return True

    def _again(self, o, geom):
        """The same object with other geometry: a new object with the old id."""
        if isinstance(o, DetailViewObject):
            n = DetailViewObject(self.doc, geom, o.Attributes, o.Id, o.target)
        elif isinstance(o, ClippingPlaneObject):
            n = ClippingPlaneObject(self.doc, geom, o.Attributes, o.Id)
        else:
            n = RhinoObject(self.doc, geom, o.Attributes, o.Id)
        o.IsDeleted = True
        self.all[o.Id] = n
        return True

    def Replace(self, i, geom):
        return self._again(self.all[i], geom.Duplicate())

    def Transform(self, i, x, delete):
        o = self.all[i]
        if isinstance(o, InstanceObject):
            n = InstanceObject(self.doc, o.InstanceDefinition, x * o.InstanceXform, o.Attributes, o.Id)
            o.IsDeleted = True
            self.all[i] = n
            return i
        g = o.Geometry.Duplicate()
        if isinstance(g, DetailGeometry):
            assert not g.IsProjectionLocked
        g.Transform(x)
        self._again(o, g)
        return i


class Layer(object):
    def __init__(self):
        self.Name, self.ParentLayerId, self.Id = "", Guid.Empty, Guid()
        self.IsVisible, self.IsDeleted, self.Color, self.PlotColor, self.PlotWeight, self.LinetypeIndex = True, False, None, None, 0.0, -1
        self.user, self.hidden_in = {}, []

    def GetUserString(self, k):
        return self.user.get(k)

    def SetUserString(self, k, v):
        self.user[k] = v

    def SetPerViewportVisible(self, i, on):
        self.hidden_in = [x for x in self.hidden_in if x != i] + ([] if on else [i])

    def PerViewportIsVisible(self, i):
        return i not in self.hidden_in

    @property
    def FullPath(self):
        p = DOC.Layers.FindId(self.ParentLayerId)
        return (p.FullPath + "::" if p is not None else "") + self.Name


class Layers(list):
    Count = property(len)

    def FindByFullPath(self, path, missing):
        return next((i for i, x in enumerate(self) if x.FullPath == path), missing)

    def FindId(self, i):
        return next((x for x in self if x.Id == i), None)

    def Add(self, x):
        x.Index = len(self)
        self.append(x)
        return x.Index

    def Modify(self, x, i, quiet):
        return True


class InstanceDefinition(object):
    IsDeleted = False

    def __init__(self, index, name, objects):
        self.Index, self.Name, self.objects, self.Id = index, name, objects, Guid()

    def GetObjects(self):
        return self.objects


class InstanceDefinitions(list):
    def Find(self, name):
        return next((d for d in self if d.Name == name), None)

    def Add(self, name, about, base, geoms, attrs):
        d = InstanceDefinition(len(self), name, [RhinoObject(None, g, a) for g, a in zip(geoms, attrs)])
        self.append(d)
        return d.Index


class Strings(object):
    def __init__(self):
        self.d = {}

    def GetValue(self, a, b=None):
        return self.d.get((a, b))

    def SetString(self, a, b, c=None):
        k, v = ((a, None), b) if c is None else ((a, b), c)
        assert isinstance(v, str)
        self.d[k] = v


class RhinoPageView(object):
    def __init__(self, doc, name, w, h):
        self.doc, self.PageName, self.PageWidth, self.PageHeight, self.user = doc, name, w, h, {}
        i = Guid()
        self.MainViewport = types.SimpleNamespace(Id=i, SetUserString=self.user.__setitem__, GetUserString=self.user.get)
        self.PageIsActive, self.active = True, None

    @property
    def PageNumber(self):
        return self.doc.Views.pages.index(self)

    @PageNumber.setter
    def PageNumber(self, n):
        ps = self.doc.Views.pages
        ps.remove(self)
        ps.insert(n, self)

    def GetDetailViews(self):
        return [o for o in self.doc.Objects.live() if isinstance(o, DetailViewObject) and o.Attributes.ViewportId == self.MainViewport.Id]

    def AddDetailView(self, title, a, b, projection):
        at = Attributes()
        at.Space, at.ViewportId = "PageSpace", self.MainViewport.Id
        o = DetailViewObject(self.doc, DetailGeometry(a, b), at)
        self.doc.Objects.all[o.Id] = o
        return o

    def SetActiveDetail(self, i):
        self.active = i
        return True

    def SetPageAsActive(self):
        self.active = None

    def Close(self):
        for o in self.doc.Objects.live():
            if o.Attributes.ViewportId == self.MainViewport.Id:
                o.IsDeleted = True
        self.doc.Views.pages.remove(self)
        return True

    def Redraw(self):
        pass


class Views(object):
    def __init__(self, doc):
        self.doc, self.pages, self.RedrawEnabled, self.ActiveView = doc, [], True, None
        self.model = [types.SimpleNamespace(ActiveViewport=types.SimpleNamespace(Id=Guid())) for _ in range(4)]

    def GetPageViews(self):
        return list(self.pages)

    def GetStandardRhinoViews(self):
        return self.model

    def AddPageView(self, name, w, h):
        v = RhinoPageView(self.doc, name, w, h)
        self.pages.append(v)
        return v

    def Find(self, i):
        return next((v for v in self.pages if v.MainViewport.Id == i), None)

    def Redraw(self):
        pass


class Styles(list):
    Current = None

    def FindName(self, n):
        return next((s for s in self if s.Name == n), None)

    def Add(self, s, ref):
        assert s.cleared, "without ClearAllFieldOverrides the style is lost when the file is saved"
        self.append(s)
        return len(self) - 1

    def FindIndex(self, i):
        return self[i]


class DimensionStyle(object):
    cleared, IsDeleted, Name = False, False, ""

    def ClearAllFieldOverrides(self):
        self.cleared = True


class Groups(list):
    def FindName(self, n):
        return next((types.SimpleNamespace(Index=i, IsDeleted=False) for i, g in enumerate(self) if g == n), None)

    def Add(self, n):
        self.append(n)
        return len(self) - 1


class Linetypes(object):
    names = ["Continuous", "Hidden", "Dashed", "Center"]

    def Find(self, n):
        return self.names.index(n) if n in self.names else -1

    def LoadDefaultLinetypes(self):
        return 0


class Doc(object):
    count = 0

    def __init__(self, model="ft", page="in"):
        Doc.count += 1
        self.RuntimeSerialNumber = Doc.count
        self.ModelUnitSystem, self.PageUnitSystem = model, page
        self.k_model, self.k_page = UNITS[model], UNITS[page]
        self.ModelAbsoluteTolerance = 0.001
        self.Layers, self.Objects, self.Views, self.Strings = Layers(), Objects(self), Views(self), Strings()
        self.InstanceDefinitions, self.DimStyles, self.Groups, self.Linetypes = InstanceDefinitions(), Styles(), Groups(), Linetypes()
        self.UndoActive = self.RedoActive = False
        self.undo_events = []
        global DOC
        DOC = self
        Rhino.RhinoDoc.ActiveDoc = self
        d = Layer()
        d.Name = "Default"
        self.Layers.Add(d)

    def BeginUndoRecord(self, s):
        return 1

    def EndUndoRecord(self, n):
        return True

    def AddCustomUndoEvent(self, name, fn, tag=None):
        self.undo_events.append((name, fn))


UNITS = {"in": 1.0, "ft": 1.0 / 12.0, "mm": 25.4, "m": 0.0254}        # units for an inch
DOC = None


class RhinoMath(object):
    @staticmethod
    def UnitScale(a, b):
        return UNITS[b] / UNITS[a]

    @staticmethod
    def ToRadians(a):
        return math.radians(a)


class Enum(object):
    """Rhino's enums: every member is its own name."""

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return n


SAID = []
System = module("System", Guid=Guid, Array=Generic, EventHandler=Generic, Object=object, String=str)
System.Drawing = module("System.Drawing", Color=Color)
Rhino = module("Rhino", RhinoMath=RhinoMath, UnitSystem=types.SimpleNamespace(Inches="in", Feet="ft", Millimeters="mm"))
Rhino.RhinoDoc = type("RhinoDoc", (Any,), {"ActiveDoc": None, "FromRuntimeSerialNumber": staticmethod(lambda n: DOC if DOC.RuntimeSerialNumber == n else None)})
Rhino.RhinoApp = type("RhinoApp", (Any,), {"WriteLine": staticmethod(SAID.append), "SetCommandPrompt": staticmethod(lambda s: None)})
Rhino.Geometry = module("Rhino.Geometry", **dict((c.__name__, c) for c in (
    Vector3d, Point3d, Point2d, Plane, Transform, BoundingBox, GeometryBase, Curve, PolylineCurve, LineCurve, Hatch, AnnotationBase, Dimension,
    TextEntity, Brep, Extrusion, Surface, Mesh, SubD, InstanceReferenceGeometry, CurveOrientation)))
Rhino.Geometry.DetailView = DetailGeometry
Rhino.Geometry.Intersect = module("Rhino.Geometry.Intersect")
Rhino.DocObjects = module("Rhino.DocObjects", ObjectAttributes=Attributes, DetailViewObject=DetailViewObject, InstanceObject=InstanceObject, ClippingPlaneObject=ClippingPlaneObject,
                          ObjectType=ObjectType, Layer=Layer, DimensionStyle=DimensionStyle)
for name in ("ObjectColorSource", "ObjectPlotColorSource", "ObjectPlotWeightSource", "ObjectLinetypeSource", "ActiveSpace",
             "TextHorizontalAlignment", "TextVerticalAlignment"):
    setattr(Rhino.DocObjects, name, Enum())
Rhino.Display = module("Rhino.Display", RhinoPageView=RhinoPageView)
Rhino.Commands = module("Rhino.Commands")
Rhino.Input = module("Rhino.Input")
Rhino.UI = module("Rhino.UI")
Rhino.Runtime = module("Rhino.Runtime")
sys.modules["scriptcontext"] = types.ModuleType("scriptcontext")
sys.modules["scriptcontext"].sticky = {}


# text fields of a block: %<UserText("block","Key","Prompt","Default")>%
def _fields(idef):
    import re
    out = []
    for o in idef.objects:
        for k in re.findall(r'UserText\("block","([^"]*)"', getattr(o.Geometry, "PlainText", "") or ""):
            out.append(types.SimpleNamespace(Key=k))
    return out


Rhino.Runtime.TextFields = types.SimpleNamespace(GetInstanceAttributeFields=_fields)

from mindcanvas.drawing import patterns  # noqa: E402

patterns.index = lambda doc, name: 0
