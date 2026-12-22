"""A stand-in Rhino whose solids answer one question: is this point inside? Every solid of a wall is built from
extruded polygons, sweeps and subtractions, so that is enough to check a whole wall layer by layer: put points in it
and see which part holds each one. No meshing, no Rhino.

    doc, lib = soliddoc.install()
    w = soliddoc.add_wall(doc, lib, soliddoc.line((0, 0), (20, 0)), height=120, assembly=..., zones=[...])
    b = soliddoc.Built(doc, lib, w)
    b.at(station, offset, height)      # inches along / across / above the wall: [Part]
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import brickdoc as bd                    # noqa: E402  (the document, meshes, arcs)

G, P3, V3 = bd.G, bd.P3, bd.V3
import Rhino                             # noqa: E402
import types                             # noqa: E402

EPS = 1e-9


# -- plan polygons ------------------------------------------------------------------------------------------
def inside2(poly, x, y):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def area2(p):
    return 0.5 * sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))


def _clip(poly, f):
    """The part of a convex polygon where f >= 0."""
    out = []
    for i in range(len(poly)):
        a, b = poly[i - 1], poly[i]
        fa, fb = f(a), f(b)
        if (fa >= 0) != (fb >= 0):
            t = fa / (fa - fb)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        if fb >= 0:
            out.append(b)
    return out


def _convex(poly):
    """A simple polygon as convex pieces (ears, then neighbors merged while they stay convex)."""
    p = [q for i, q in enumerate(poly) if math.hypot(q[0] - poly[i - 1][0], q[1] - poly[i - 1][1]) > 1e-9]
    if area2(p) < 0:
        p.reverse()
    side = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    tris = []
    while len(p) > 3:
        for i in range(len(p)):
            a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
            s = side(a, b, c)
            if abs(s) < 1e-12:
                p.pop(i)
                break
            if s > 0 and not any(q not in (a, b, c) and side(a, b, q) > -1e-12 and side(b, c, q) > -1e-12 and side(c, a, q) > -1e-12
                                 for q in p):
                tris.append([a, b, c])
                p.pop(i)
                break
        else:
            break
    if len(p) >= 3:
        tris.append(p)
    merged = True
    while merged:
        merged = False
        for i in range(len(tris)):
            for j in range(i + 1, len(tris)):
                m = _merge(tris[i], tris[j], side)
                if m:
                    tris[i] = m
                    tris.pop(j)
                    merged = True
                    break
            if merged:
                break
    return tris


def _merge(a, b, side):
    for i in range(len(a)):
        e0, e1 = a[i - 1], a[i]
        for j in range(len(b)):
            if b[j - 1] == e1 and b[j] == e0:
                m = a[i:] + a[:i] + [b[(j + 1 + k) % len(b)] for k in range(len(b) - 2)]
                if all(side(m[k - 1], m[k], m[(k + 1) % len(m)]) > -1e-12 for k in range(len(m))):
                    return m
    return None


def _minus(pieces, rect):
    """Convex pieces without a convex cutter."""
    if area2(rect) < 0:
        rect = rect[::-1]
    out = []
    for p in pieces:
        rest = p
        for i in range(len(rect)):
            a, b = rect[i - 1], rect[i]
            f = lambda q, a=a, b=b: (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
            cut = _clip(rest, lambda q: -f(q))
            if len(cut) >= 3 and abs(area2(cut)) > 1e-10:
                out.append(cut)
            rest = _clip(rest, f)
            if len(rest) < 3:
                break
    return out


def _curve(poly, z):
    return G.PolylineCurve([P3(x, y, z) for x, y in poly] + [P3(poly[0][0], poly[0][1], z)])


# -- solids ---------------------------------------------------------------------------------------------------
class Solid(object):
    """bb: (x0, y0, z0, x1, y1, z1); test(x, y, z) -> bool. dx: how far it was moved."""
    IsSolid = True
    SolidOrientation = 1

    def __init__(self, bb, test, what="solid"):
        self.bb, self.test, self.what = tuple(bb), test, what
        self.move = (0.0, 0.0, 0.0)

    def has(self, x, y, z):
        x, y, z = x - self.move[0], y - self.move[1], z - self.move[2]
        b = self.bb
        return b[0] - EPS <= x <= b[3] + EPS and b[1] - EPS <= y <= b[4] + EPS and b[2] - EPS <= z <= b[5] + EPS and self.test(x, y, z)

    def box(self):
        return tuple(v + self.move[i % 3] for i, v in enumerate(self.bb))

    def GetBoundingBox(self, *a):
        b = self.box()
        return G.BoundingBox([P3(*b[:3]), P3(*b[3:])])

    def Translate(self, v):
        self.move = (self.move[0] + v.X, self.move[1] + v.Y, self.move[2] + v.Z)
        return True

    def Transform(self, xf):
        raise NotImplementedError("moving a solid any other way")

    def Duplicate(self):
        s = Solid(self.bb, self.test, self.what)
        s.move = self.move
        return s

    DuplicateBrep = ToBrep = Duplicate

    def Flip(self):
        pass

    def MergeCoplanarFaces(self, tol):
        return True

    def CapPlanarHoles(self, tol):
        return self


def prism(loops, v):
    """Planar polygon loops (Point3d) extruded along a vector."""
    A = loops[0]
    o = A[0]
    n = V3(0, 0, 0)
    for i in range(1, len(A) - 1):
        n = n + V3.CrossProduct(A[i] - o, A[i + 1] - o)
    n.Unitize()
    e1 = A[1] - o
    e1.Unitize()
    e2 = V3.CrossProduct(n, e1)
    flat = lambda p: ((p - o) * e1, (p - o) * e2)
    L = [[flat(p) for p in lp] for lp in loops]
    h = v * n

    def test(x, y, z):
        d = P3(x, y, z) - o
        t = d * n / h
        if t < -EPS or t > 1 + EPS:
            return False
        q = d + v * (-t)
        a, b = q * e1, q * e2
        return inside2(L[0], a, b) and not any(inside2(m, a, b) for m in L[1:])
    pts = [p for p in A] + [p + v for p in A]
    lo, hi = [min(getattr(p, k) for p in pts) for k in "XYZ"], [max(getattr(p, k) for p in pts) for k in "XYZ"]
    return Solid(lo + hi, test, "prism")


class Region(object):
    """A planar Brep: what CreatePlanarBreps gives back."""

    def __init__(self, loops):
        self.loops = loops
        self.Faces = [self]

    def Duplicate(self):
        return Region([[P3(p) for p in lp] for lp in self.loops])

    DuplicateBrep = Duplicate

    def GetBoundingBox(self, acc):
        return G.BoundingBox([p for lp in self.loops for p in lp])

    def Translate(self, v):
        self.loops = [[p + v for p in lp] for lp in self.loops]
        return True

    def CreateExtrusion(self, path, cap):
        return prism(self.loops, path.PointAtEnd - path.PointAtStart)


def station(crv, x, y):
    """(station, signed offset, + = left) of a plan point against a curve, mitered at its corners."""
    if isinstance(crv, bd.Arc):
        ok, s = crv.ClosestPoint(P3(x, y, 0))
        r = math.hypot(x - crv.c.X, y - crv.c.Y)
        return s, (crv.r - r) * crv.turn
    segs = crv._segs()
    closed = crv.IsClosed
    best = None
    for i, (s, a, b, L) in enumerate(segs):
        ux, uy = (b.X - a.X) / L, (b.Y - a.Y) / L
        t, d = (x - a.X) * ux + (y - a.Y) * uy, -(x - a.X) * uy + (y - a.Y) * ux
        over = 0.0
        for j, at, sign in ((i - 1, 0.0, -1), (i + 1, L, 1)):
            if not closed and not 0 <= j < len(segs):
                over = max(over, sign * (t - at))
                continue
            _, p, q, M = segs[j % len(segs)]
            vx, vy = (q.X - p.X) / M, (q.Y - p.Y) / M
            turn = ux * vy - uy * vx if sign > 0 else vx * uy - vy * ux
            k = math.tan(0.5 * math.asin(max(-1.0, min(1.0, turn))))     # left faces shorten on a left turn
            over = max(over, sign * (t - at) + d * k)
        if best is None or (over, abs(d)) < best[0]:
            best = ((max(over, 0.0), abs(d)), s + t, d, over)
    return best[1], best[2]


def swept(poly, crv):
    """A (offset, z) polygon swept along a curve with mitered corners."""
    L = crv.GetLength()
    ys = [p[0] for p in poly]
    m = max(abs(v) for v in ys) * 2 + EPS
    bb = crv.GetBoundingBox(True)

    def test(x, y, z):
        s, d = station(crv, x, y)
        return -1e-7 <= s <= L + 1e-7 and inside2(poly, d, z) if not crv.IsClosed else inside2(poly, d, z)
    return Solid((bb.Min.X - m, bb.Min.Y - m, min(p[1] for p in poly), bb.Max.X + m, bb.Max.Y + m, max(p[1] for p in poly)), test, "sweep")


# -- Rhino's calls ----------------------------------------------------------------------------------------------
STATS = {"difference": 0, "union": 0}


class Brep(object):
    @staticmethod
    def CreatePlanarBreps(curves, tol):
        curves = curves if isinstance(curves, (list, tuple)) else [curves]
        loops = [_points(c) for c in curves]
        loops.sort(key=lambda lp: -abs(area2([(p.X, p.Y) for p in lp])))
        return [Region(loops)] if loops and abs(area2([(p.X, p.Y) for p in loops[0]])) > 1e-12 else None

    @staticmethod
    def CreateBooleanDifference(a, b, tol):
        STATS["difference"] += 1
        a, b = list(a), list(b)
        out = []
        for s in a:
            s, cut = s.Duplicate(), [c.Duplicate() for c in b]
            r = Solid(s.box(), lambda x, y, z, s=s, cut=cut: s.has(x, y, z) and not any(c.has(x, y, z) for c in cut), "cut")
            if not _gone(r, s, cut):
                out.append(r)
        return out

    @staticmethod
    def CreateBooleanUnion(a, tol):
        STATS["union"] += 1
        a = [s.Duplicate() for s in a]
        bs = [s.box() for s in a]
        return [Solid([min(b[i] for b in bs) for i in range(3)] + [max(b[i] for b in bs) for i in range(3, 6)],
                      lambda x, y, z: any(s.has(x, y, z) for s in a), "union")]


def _gone(r, s, cut):
    """Nothing is left of a solid: one cutter holds the corners of its box (a solid that is cut away by several
    cutters together stays, as an empty one)."""
    b = r.box()
    corners = [(b[i], b[1 + j], b[2 + k]) for i in (0, 3) for j in (0, 3) for k in (0, 3)]
    return any(c.what in ("box", "prism") and all(c.has(*p) for p in corners) for c in cut)


def _points(crv):
    if isinstance(crv, bd.Arc):
        L = crv.GetLength()
        n = max(12, int(math.degrees(crv.sweep) / 2))
        return [crv.PointAt(L * i / n) for i in range(n if crv.IsClosed else n + 1)]
    pts = [P3(p) for p in crv.P]
    if len(pts) > 1 and pts[0].DistanceTo(pts[-1]) < 1e-9:
        pts.pop()
    return pts


def _join(curves, tol=1e-6):
    left = [_points(c) if not getattr(c, "IsClosed", False) else list(c.P) for c in curves]
    out = []
    while left:
        cur = left.pop(0)
        grew = True
        while grew:
            grew = False
            for i, q in enumerate(left):
                for r in (q, q[::-1]):
                    if cur[-1].DistanceTo(r[0]) <= tol:
                        cur = cur + r[1:]
                    elif cur[0].DistanceTo(r[-1]) <= tol:
                        cur = r[:-1] + cur
                    else:
                        continue
                    left.pop(i)
                    grew = True
                    break
                if grew:
                    break
        if len(cur) > 2 and cur[0].DistanceTo(cur[-1]) <= tol:
            cur[-1] = P3(cur[0])
        out.append(G.PolylineCurve(cur))
    return out


def _curve_minus(outer, cutters, tol):
    z = outer.PointAtStart.Z
    pieces = _convex([(p.X, p.Y) for p in _points(outer)])
    for c in cutters:
        q = [(p.X, p.Y) for p in _points(c)]
        for part in _convex(q):
            pieces = _minus(pieces, part)
    return [_curve(p, z) for p in pieces]


def _centroid(crv):
    pts = [(p.X, p.Y) for p in _points(crv)]
    A = area2(pts)
    if abs(A) < 1e-14:
        return None
    cx = sum((pts[i - 1][0] + pts[i][0]) * (pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1]) for i in range(len(pts))) / (6 * A)
    cy = sum((pts[i - 1][1] + pts[i][1]) * (pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1]) for i in range(len(pts))) / (6 * A)
    return types.SimpleNamespace(Area=abs(A), Centroid=P3(cx, cy, pts and crv.PointAtStart.Z))


class Plane(object):
    def __init__(self, o, x=None, y=None):
        self.Origin = P3(o)
        self.XAxis, self.YAxis = x, y
        self.ZAxis = V3.CrossProduct(x, y) if y is not None else x

    def PointAt(self, x, y, z=0.0):
        return self.Origin + self.XAxis * x + self.YAxis * y + (self.ZAxis * z if z else V3(0, 0, 0))


def _box(plane, x, y, z):
    pts = [plane.PointAt(a, b, z.T0) for a, b in ((x.T0, y.T0), (x.T1, y.T0), (x.T1, y.T1), (x.T0, y.T1))]
    s = prism([pts], plane.ZAxis * (z.T1 - z.T0))
    s.what = "box"
    return s


class Block(object):
    """A placed block: its first solid, seen from the plane it stands on."""

    def __init__(self, solid, plane):
        self.solid, self.plane = solid, plane
        b = solid.box()
        pts = [plane.PointAt(b[i], b[1 + j], b[2 + k]) for i in (0, 3) for j in (0, 3) for k in (0, 3)]
        self.b = [min(getattr(p, k) for p in pts) for k in "XYZ"] + [max(getattr(p, k) for p in pts) for k in "XYZ"]

    def box(self):
        return self.b

    def has(self, x, y, z):
        b = self.b
        if not (b[0] - EPS <= x <= b[3] + EPS and b[1] - EPS <= y <= b[4] + EPS and b[2] - EPS <= z <= b[5] + EPS):
            return False
        v = P3(x, y, z) - self.plane.Origin
        return self.solid.has(v * self.plane.XAxis, v * self.plane.YAxis, v * self.plane.ZAxis)


def _install_geometry():
    PL = G.PolylineCurve
    Plane.WorldXY = Plane(P3(0, 0, 0), V3(1, 0, 0), V3(0, 1, 0))
    G.Plane = Plane
    G.Transform = types.SimpleNamespace(PlaneToPlane=lambda a, b: b)
    G.Brep = Brep
    G.Extrusion = type("Extrusion", (), {"Create": staticmethod(lambda c, h, cap: prism([_points(c)], V3(0, 0, h)))})
    G.Surface = types.SimpleNamespace(CreateExtrusion=lambda c, v: prism([_points(c)], v))
    G.Box = lambda plane, x, y, z: types.SimpleNamespace(ToBrep=lambda: _box(plane, x, y, z))
    G.Curve = type("Curve", (), {"JoinCurves": staticmethod(lambda cs, tol=1e-6: _join(cs, max(tol, 1e-6))),
                                 "CreateBooleanDifference": staticmethod(_curve_minus)})
    G.AreaMassProperties = types.SimpleNamespace(Compute=_centroid)
    G.BrepSolidOrientation = types.SimpleNamespace(Inward=0, Outward=1)

    def move(self, v):
        self.P = [p + v for p in self.P]
        return True
    PL.Translate = move
    G.Interval.Length = property(lambda self: self.T1 - self.T0)
    PL.Transform = lambda self, xf: setattr(self, "P", [xf.PointAt(p.X, p.Y, p.Z) for p in self.P])
    PL.Duplicate = PL.DuplicateCurve
    PL.PointCount = property(lambda self: len(self.P))
    PL.Point = lambda self, i: self.P[i]
    PL.NormalizedLengthParameter = lambda self, f: (True, f * self.GetLength())
    bd.Arc.NormalizedLengthParameter = lambda self, f: (True, f * self.GetLength())
    G.Point3d.__mul__ = lambda p, k: p.X * k.X + p.Y * k.Y + p.Z * k.Z if isinstance(k, V3) else P3(p.X * k, p.Y * k, p.Z * k)

    def seam(self, t):
        pts = self.P[:-1]
        L, k = 0.0, None
        for i, (s, a, b, l) in enumerate(self._segs()):
            if abs(s - t) < 1e-9:
                k = i
        if k is None:
            i = max(n for n, q in enumerate(self._segs()) if q[0] < t)
            pts.insert(i + 1, self.PointAt(t))
            k = i + 1
        self.P = pts[k:] + pts[:k] + [P3(pts[k])]
        return True
    PL.ChangeClosedCurveSeam = seam


def install():
    """(doc, lib): brickdoc's document, with the solids worked out."""
    from mindcanvas import geo
    from mindcanvas.joins import geom as jgeom
    from mindcanvas.components import masonry
    from mindcanvas.openings import core, geom as og
    keep = (geo.band_solids, jgeom.band_solids, core.subtract, core.Opening.cutter, og.extrude, og.sweep, og.prism_x,
            og.prism_y, og.prism_z)
    doc, lib = bd.install()
    (geo.band_solids, jgeom.band_solids, core.subtract, core.Opening.cutter, og.extrude, og.sweep, og.prism_x,
     og.prism_y, og.prism_z) = keep
    masonry.profile_solids = lambda ctx, poly, curve=None: [swept(poly, curve or ctx.curve)]
    _install_geometry()
    return doc, lib


line, add_wall, add_opening = bd.line, bd.add_wall, bd.add_opening


class Built(object):
    """A wall's parts, and which of them hold a point."""

    def __init__(self, doc, lib, wall, joined=True):
        from mindcanvas.kinds import wall as wallkind
        self.ctx = bd.context(doc, lib, wall)
        self.parts = wallkind.build(self.ctx)
        self.solids = []
        for p in self.parts:
            if p.block is not None:
                self.solids.append((p, Block(bd.BLOCKS[bd.NAMES[p.block]][0], p.xform)))
            elif isinstance(p.geometry, bd.Mesh):
                self.solids.append((p, MeshBricks(p.geometry)))
            else:
                self.solids.append((p, p.geometry))
        self.s = self.ctx.s
        self.warnings = list(self.ctx.warnings)

    def point(self, station_in, offset_in, z_in):
        """World point: inches along the wall's line (exterior left), across it (+ = out) and above its base."""
        crv = self.ctx.curve
        ok, t = crv.LengthParameter(station_in * self.s)
        p, v = crv.PointAt(t), crv.TangentAt(t)
        return p.X - v.Y * offset_in * self.s, p.Y + v.X * offset_in * self.s, self.ctx.base_z + z_in * self.s

    def at(self, station_in, offset_in, z_in):
        return self.world(*self.point(station_in, offset_in, z_in))

    def world(self, x, y, z):
        return [p for p, g in self.solids if g.has(x, y, z)]


class MeshBricks(object):
    """A light brick mesh: every brick in it is closed, so a point is inside when a line going up from it leaves an
    odd number of times."""

    def __init__(self, m):
        self.v = [tuple(p) for p in m.Vertices]
        self.f = [(f[0], f[i], f[i + 1]) for f in m.Faces for i in range(1, len(f) - 1)]
        self.b = [min(p[i] for p in self.v) for i in range(3)] + [max(p[i] for p in self.v) for i in range(3)]
        self.cells = {}
        self.size = 0.5
        for n, f in enumerate(self.f):
            P = [self.v[i] for i in f]
            lo, hi = [[int(math.floor(g(p[k] for p in P) / self.size)) for k in (0, 1)] for g in (min, max)]
            for i in range(lo[0], hi[0] + 1):
                for j in range(lo[1], hi[1] + 1):
                    self.cells.setdefault((i, j), []).append(n)

    def box(self):
        return self.b

    def has(self, x, y, z):
        b = self.b
        if not (b[0] <= x <= b[3] and b[1] <= y <= b[4] and b[2] <= z <= b[5]):
            return False
        n = 0
        for k in self.cells.get((int(math.floor(x / self.size)), int(math.floor(y / self.size))), ()):
            A, B, C = [self.v[i] for i in self.f[k]]
            ar = (B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0])
            if abs(ar) < 1e-14:
                continue
            u = ((B[0] - x) * (C[1] - y) - (B[1] - y) * (C[0] - x)) / ar
            v = ((C[0] - x) * (A[1] - y) - (C[1] - y) * (A[0] - x)) / ar
            if u >= 0 and v >= 0 and u + v <= 1 and u * A[2] + v * B[2] + (1 - u - v) * C[2] > z:
                n += 1
        return n % 2 == 1
