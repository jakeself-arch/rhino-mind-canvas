"""A stand-in Rhino for the light brick tests: walls, corners, joins and openings are worked out for real on
straight and arc curves; block definitions remember the prism they hold, so the bricks of an old
wall (tests/old_brick.py) can be laid out next to the light ones; meshes are counted, copied, joined and checked like Rhino's."""
import contextlib
import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", ".."), os.path.join(HERE, "..")]
import System
import Rhino

System.Int32 = int
sys.modules.setdefault("scriptcontext", types.SimpleNamespace(sticky={}))
G = Rhino.Geometry
P3, V3 = G.Point3d, G.Vector3d
P3.__mul__ = lambda p, k: P3(p.X * k, p.Y * k, p.Z * k)


class Plane(object):
    def __init__(self, o, x=None, y=None):
        self.Origin, self.XAxis, self.YAxis = o, x, y
        self.ZAxis = V3.CrossProduct(x, y) if x is not None and y is not None else None


class Transform(object):
    @staticmethod
    def PlaneToPlane(a, b):
        return b


Plane.WorldXY = Plane(P3(0, 0, 0), V3(1, 0, 0), V3(0, 1, 0))
G.Plane, G.Transform = Plane, Transform


class Arc(object):
    """A circular curve in plan, parameterized by length. turn: +1 counter-clockwise, -1 clockwise."""

    def __init__(self, c, r, a0, sweep, turn=1):
        self.c, self.r, self.a0, self.sweep, self.turn = c, r, a0, sweep, turn

    def ang(self, s):
        return self.a0 + self.turn * s / self.r

    def GetLength(self, iv=None):
        return self.r * self.sweep if iv is None else iv.T1 - iv.T0

    def PointAt(self, s):
        a = self.ang(s)
        return P3(self.c.X + self.r * math.cos(a), self.c.Y + self.r * math.sin(a), self.c.Z)

    PointAtLength = PointAt

    def TangentAt(self, s):
        a = self.ang(s)
        return V3(-math.sin(a) * self.turn, math.cos(a) * self.turn, 0)

    def CurvatureAt(self, s):
        a = self.ang(s)
        return V3(-math.cos(a) / self.r, -math.sin(a) / self.r, 0)

    Domain = property(lambda self: G.Interval(0.0, self.GetLength()))
    IsClosed = property(lambda self: self.sweep > 2 * math.pi - 1e-9)
    PointAtStart = property(lambda self: self.PointAt(0.0))
    PointAtEnd = property(lambda self: self.PointAt(self.GetLength()))
    TangentAtStart = property(lambda self: self.TangentAt(0.0))
    TangentAtEnd = property(lambda self: self.TangentAt(self.GetLength()))

    def IsLinear(self, tol):
        return False

    def TryGetPolyline(self):
        return False, None

    def TryGetArc(self, tol=None):
        return (True, types.SimpleNamespace(Radius=self.r)) if not self.IsClosed else (False, None)

    def TryGetCircle(self, tol=None):
        return (True, types.SimpleNamespace(Radius=self.r)) if self.IsClosed else (False, None)

    def DuplicateSegments(self):
        return [self]

    def LengthParameter(self, s):
        return True, s

    def ClosestPoint(self, p):
        a = math.atan2(p.Y - self.c.Y, p.X - self.c.X)
        d = ((a - self.a0) * self.turn) % (2 * math.pi)
        if d > self.sweep:
            d = self.sweep if d - self.sweep < 2 * math.pi - d else 0.0
        return True, d * self.r

    def DuplicateCurve(self):
        return Arc(self.c, self.r, self.a0, self.sweep, self.turn)

    def Reverse(self):
        self.a0, self.turn = self.ang(self.GetLength()), -self.turn
        return True

    def ChangeClosedCurveSeam(self, s):
        self.a0 = self.ang(s)
        return True

    def Trim(self, a, b=None):
        if b is None:
            a, b = a.T0, a.T1
        return Arc(self.c, self.r, self.ang(a), (b - a) / self.r, self.turn)

    def Offset(self, plane, dist, tol, style):
        # + = right of the direction of travel = away from the center when it turns left
        return [Arc(self.c, self.r + dist * self.turn, self.a0, self.sweep, self.turn)]

    def GetNextDiscontinuity(self, kind, t0, t1):
        return False, t1

    def GetBoundingBox(self, acc):
        return G.BoundingBox([self.PointAt(self.GetLength() * i / 64.0) for i in range(65)])

    def ClosedCurveOrientation(self, z):
        return G.CurveOrientation.CounterClockwise if self.turn > 0 else G.CurveOrientation.Clockwise


def _next_kink(self, kind, t0, t1):
    s = 0.0
    for (_, a, b, L), (_, c, d, _) in zip(self._segs(), self._segs()[1:]):
        s += L
        if s > t0 + 1e-9 and s < t1 - 1e-9 and V3.VectorAngle(b - a, d - c) > 0.01:
            return True, s
    return False, t1


PL = G.PolylineCurve
PL.GetNextDiscontinuity = _next_kink
PL.IsLinear = lambda self, tol: len(self.P) == 2
PL.PointAtLength = PL.PointAt


def _curve_plane(crv, plane, tol):
    n, o = plane.XAxis, plane.Origin          # jamb_plane passes the normal second
    f = lambda p: (p.X - o.X) * n.X + (p.Y - o.Y) * n.Y
    L = crv.GetLength()
    out = []
    if isinstance(crv, Arc):
        stations = [L * i / 720.0 for i in range(721)]
    else:
        stations = [0.0]
        for s, a, b, l in crv._segs():
            stations.append(s + l)
    for a, b in zip(stations, stations[1:]):
        fa, fb = f(crv.PointAt(a)), f(crv.PointAt(b))
        if fa == 0 or fa * fb < 0:
            for _ in range(60):
                m = 0.5 * (a + b)
                if fa * f(crv.PointAt(m)) <= 0:
                    b = m
                else:
                    a = m
            out.append(types.SimpleNamespace(PointA=crv.PointAt(a), ParameterA=a))
    return out


G.Intersect = types.ModuleType("Rhino.Geometry.Intersect")
G.Intersect.Intersection = types.SimpleNamespace(CurvePlane=_curve_plane)
sys.modules["Rhino.Geometry.Intersect"] = G.Intersect


# -- meshes ---------------------------------------------------------------------------------------------------
class _Verts(list):
    UseDoublePrecisionVertices = False
    Count = property(len)

    def Add(self, x, y, z):
        CALLS[0] += 1
        self.append((x, y, z))

    def ToPoint3dArray(self):
        return [P3(*p) for p in self]


class _Face(tuple):
    A, B, C = (property(lambda f, i=i: f[i]) for i in (0, 1, 2))
    D = property(lambda f: f[-1])
    IsQuad = property(lambda f: len(f) == 4)


class _Faces(list):
    Count = property(len)

    def AddFace(self, *q):
        CALLS[0] += 1
        self.append(_Face(q))


CALLS = [0]             # trips into Rhino that making meshes takes


class Mesh(object):
    append_drops = 0    # a test's "Rhino lost some faces"
    drops_arrays_only = False
    broken = False      # a test's "Rhino can't make a mesh at all"

    def __init__(self):
        if Mesh.broken:
            raise ValueError("no meshes today")
        self.Vertices, self.Faces = _Verts(), _Faces()
        self.Ngons = types.SimpleNamespace(AddNgon=lambda n: self.ngons.append(n), AddPlanarNgons=lambda tol: 0)
        self.ngons = []
        self.Normals = types.SimpleNamespace(Count=0, ComputeNormals=self._normals)

    def _normals(self):
        self.Normals.Count = len(self.Vertices)

    def DuplicateMesh(self):
        CALLS[0] += 1
        m = Mesh()
        m.Vertices.extend(self.Vertices)
        m.Faces.extend(self.Faces)
        m.ngons = list(self.ngons)
        m.Normals.Count = self.Normals.Count
        return m

    def Translate(self, v):
        CALLS[0] += 1
        self.Vertices[:] = [(x + v.X, y + v.Y, z + v.Z) for x, y, z in self.Vertices]

    def Append(self, ms):
        CALLS[0] += 1
        many = isinstance(ms, list)
        drops = Mesh.append_drops if many or not Mesh.drops_arrays_only else 0
        for m in ms if many else [ms]:
            n = len(self.Vertices)
            self.Vertices.extend(m.Vertices)
            self.Faces.extend(_Face(i + n for i in f) for f in m.Faces[drops:])
            self.Normals.Count += m.Normals.Count

    @property
    def IsClosed(self):
        """Every edge is shared by two faces that run along it in opposite directions."""
        q = lambda p: tuple(int(round(c * 1e6)) for c in p)
        n = {}
        for f in self.Faces:
            for i in range(len(f)):
                a, b = q(self.Vertices[f[i]]), q(self.Vertices[f[(i + 1) % len(f)]])
                if a != b:
                    n[(a, b)] = n.get((a, b), 0) + 1
        return all(n.get((b, a), 0) == k for (a, b), k in n.items())


G.Mesh = Mesh
G.MeshNgon = types.SimpleNamespace(Create=lambda v, f: (v, f))


# -- document ---------------------------------------------------------------------------------------------------
class Attrs(object):
    def __init__(self, d=None):
        self.d, self.LayerIndex, self.groups = dict(d or {}), 0, []

    def GetUserString(self, k):
        return self.d.get(k)

    def SetUserString(self, k, v):
        self.d[k] = v

    def GetUserStrings(self):
        return types.SimpleNamespace(AllKeys=list(self.d))

    def DeleteUserString(self, k):
        self.d.pop(k, None)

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


class Instance(Obj):
    """A block instance; Geometry = (definition index, plane)."""

    @property
    def InstanceDefinition(self):
        i = self.Geometry[0]
        return types.SimpleNamespace(Index=i, GetObjects=lambda: [Obj(g) for g in BLOCKS[NAMES[i]]])


class Objects(object):
    def __init__(self):
        self.d = {}
        self.refuse = None          # a test's "Rhino can't add this": attrs -> bool
        self.locked = None          # a test's "Rhino can't delete this": object -> bool

    def FindId(self, i):
        o = self.d.get(str(i))
        return None if o is None or o.IsDeleted else o

    def FindByUserString(self, k, v, exact):
        return [o for o in self.d.values() if not o.IsDeleted and o.Attributes.GetUserString(k) == v]

    def _put(self, o):
        if self.refuse is not None and self.refuse(o.Attributes):
            return System.Guid.Empty
        self.d[str(o.Id)] = o
        return o.Id

    def Add(self, geom, attrs=None):
        return self._put(Obj(geom, attrs))

    AddCurve = Add

    def AddInstanceObject(self, idx, xform, attrs):
        return self._put(Instance((idx, xform), attrs))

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
        if self.locked is not None and self.locked(o):
            return False
        o.IsDeleted = True
        return True

    def Undelete(self, o):
        o.IsDeleted = False
        return True


class Doc(object):
    RuntimeSerialNumber = 1
    ModelAbsoluteTolerance = 0.001 / 12
    ModelUnitSystem = "ft"
    UndoActive = RedoActive = False

    def __init__(self):
        self.Objects = Objects()
        self.Strings = types.SimpleNamespace(GetValue=lambda s, e: None, SetString=lambda s, e, v: None)
        self.Layers = types.SimpleNamespace(Count=0)
        self.Views = types.SimpleNamespace(RedrawEnabled=True, Redraw=lambda: None)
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


class Solid(object):
    """A solid Rhino would make (lintel, flashing, a solid bed joint)."""

    def __init__(self, what="solid", faces=6):
        self.what, self.faces = what, faces

    def DuplicateBrep(self):
        return Solid(self.what, self.faces)

    def Translate(self, v):
        pass


BOOLEANS = [0]         # solid subtractions Rhino would do
BLOCKS = {}            # name -> [geometry]
NAMES = []


def install():
    """(doc, lib) with the steps that need real solids replaced."""
    doc = Doc()
    Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=doc, FromRuntimeSerialNumber=lambda n: doc)
    Rhino.RhinoApp = types.SimpleNamespace(WriteLine=lambda s: None)
    Rhino.DocObjects = types.SimpleNamespace(ObjectAttributes=Attrs, InstanceObject=Instance)
    from mindcanvas import docutil, engine, geo, library
    from mindcanvas.components import masonry
    from mindcanvas.joins import geom as jgeom
    from mindcanvas.openings import geom as og, units as unitparts
    docutil.ensure_group = lambda d, n: 0
    docutil.ensure_layer = lambda d, *a: 0
    docutil.ensure_driver_layer = lambda d: 0
    docutil.ensure_material_layer = lambda d, l, m: 0

    def block(d, name, geometries, layer, description=""):
        if name not in BLOCKS:
            BLOCKS[name] = geometries
            NAMES.append(name)
        return NAMES.index(name)
    docutil.ensure_block = block
    import old_brick
    old_brick.prism = lambda local, h: ("plan", local, h)
    og.extrude = lambda pts, vec, tol: ("section", [(p.Y, p.Z) for p in pts], vec.X)
    og.sweep = lambda *a, **k: [Solid()]
    og.prism_x = og.prism_y = og.prism_z = lambda *a, **k: Solid()
    masonry.profile_solids = lambda *a, **k: [Solid()]
    old_brick.tie_geometry = lambda *a: [Solid("tie", 39)]        # 16 Breps, 39 faces, 25 of them curved
    geo.band_solids = lambda *a, **k: [Solid("bed")]
    jgeom.band_solids = lambda *a, **k: [Solid("bed")]
    from mindcanvas.openings import core

    def subtract(ctx, breps, cutters, what=""):
        BOOLEANS[0] += bool(cutters)
        return list(breps)
    core.subtract = subtract
    core.Opening.cutter = lambda self, *a, **k: Solid("cutter")
    unitparts.build = lambda ctx, op: []
    jgeom.roof_infill = lambda ctx: []
    engine._follow_masses = lambda d, c: None
    engine._follow_wall_mass = lambda d, c, i: None
    return doc, library.get()


class Stub(object):
    def build(self, ctx, band):
        from mindcanvas.components.base import Part
        return [Part(Solid(), band.material)]


def only_brick():
    """Every layer but the brick builds one stand-in part."""
    from mindcanvas.components.base import REGISTRY
    for n in list(REGISTRY):
        if n not in ("masonry", "brick_ties", "veneer_base", "void"):
            fit = getattr(REGISTRY[n], "layer_thickness", None)
            REGISTRY[n] = Stub()
            if fit is not None:
                REGISTRY[n].layer_thickness = fit


BRICK = "Ext - Brick Veneer / 2x6 Wood"


def line(*xy):
    return PL([P3(x, y, 0) for x, y in xy])


def add_wall(doc, lib, curve, height=120, assembly=BRICK, **prm):
    """The driver of a wall (feet), not built."""
    from mindcanvas import meta
    i = doc.Objects.Add(curve, Attrs())
    meta.write_driver(doc, doc.Objects.FindId(i), "wall", assembly, dict(prm, height=height, lod=prm.get("lod", "detail")))
    return doc.Objects.FindId(i)


def add_opening(doc, lib, wall, type_name, station_in, **prm):
    from mindcanvas.openings import core
    return core.create(doc, wall, type_name, dict(prm, station=station_in), None, lib)


def context(doc, lib, wall):
    from mindcanvas import meta
    from mindcanvas.kinds import wall as wallkind
    return wallkind.make_context(doc, lib, wall, meta.get(wall, meta.ASSEMBLY), meta.params(wall))


def veneer_parts(doc, lib, wall, old=False, **options):
    """(ctx, Parts) of the wall's brick layer(s), as built now or as old models hold them."""
    import old_brick
    from mindcanvas import components
    ctx = context(doc, lib, wall)
    out = []
    with old_brick.building() if old else contextlib.nullcontext():
        for b in ctx.bands:
            if b.component == "masonry":
                b.spec = dict(b.spec, options=dict(b.spec.get("options", {}), **options))
                out += components.get("masonry").build(ctx, b)
    return ctx, out


def unit_faces(part):
    """Faces in place of one block instance (brick, joint, rowlock) of an old wall."""
    from mindcanvas.components import brickmesh
    kind, poly, size = BLOCKS[NAMES[part.block]][0]
    pl = part.xform
    if kind == "plan":
        return brickmesh.framed(pl.Origin, pl.XAxis, pl.YAxis, poly, size)
    return brickmesh.section(pl.Origin, pl.XAxis, pl.YAxis, pl.Origin.Z, poly, size)
