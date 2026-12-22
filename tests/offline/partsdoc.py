"""A stand-in Rhino that really builds floors, roofs, curtain walls and stairs: solids are polyhedra with exact
volumes, so what an assembly is made of can be measured without Rhino and compared before and after a rebuild.

    doc, lib = partsdoc.install()
    d = partsdoc.driver(doc, "roof", assembly, [(0, 0), (30, 0), (30, 20), (0, 20)], closed=True, base_offset=108)
    b = partsdoc.Built(doc, lib, d)         # b.parts, b.warnings, b.record(), b.at(x, y, z)

Curves are polylines and arcs (brickdoc.Arc); faces are planar, so an arc is a run of short facets. Counts in STATS:
how many solids, trims and booleans Rhino would have been asked for."""
import itertools
import math
import os
import random
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import soliddoc as sd                    # noqa: E402  (polylines, arcs, curves, the document)
import brickdoc as bd                    # noqa: E402

G, P3, V3 = bd.G, bd.P3, bd.V3
import Rhino                             # noqa: E402

STATS = {}
TOL = 1e-7


def count(what, n=1):
    STATS[what] = STATS.get(what, 0) + n


# -- vectors ------------------------------------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _t(p):
    return (p.X, p.Y, p.Z)


def newell(loop):
    """The loop's area vector (its normal, twice as long as its area)."""
    o = loop[0]
    x = y = z = 0.0
    for a, b in zip(loop[1:], loop[2:]):
        c = _cross(_sub(a, o), _sub(b, o))
        x, y, z = x + c[0], y + c[1], z + c[2]
    return (x, y, z)


def _unit(v):
    L = math.sqrt(_dot(v, v)) or 1.0
    return (v[0] / L, v[1] / L, v[2] / L)


def _tidy(loop):
    out = [p for i, p in enumerate(loop) if max(map(abs, _sub(p, loop[i - 1]))) > TOL]
    return out if len(out) >= 3 else []


# -- solids -------------------------------------------------------------------------------------------------------
class Face(object):
    """A planar face: loops of points, the first one around it, the rest holes. n: unit normal, out of the solid."""

    def __init__(self, loops, n=None):
        self.loops = loops
        self.n = n or _unit(newell(loops[0]))
        k = max(range(3), key=lambda i: abs(self.n[i]))
        self.axes = [i for i in range(3) if i != k]
        self.d = _dot(self.n, loops[0][0])

    def flipped(self):
        return Face([lp[::-1] for lp in self.loops], tuple(-v for v in self.n))

    def hit(self, o, d):
        """True when the ray from o along d goes through the face."""
        k = _dot(self.n, d)
        if abs(k) < 1e-12:
            return False
        t = (self.d - _dot(self.n, o)) / k
        if t <= 0:
            return False
        p = (o[0] + d[0] * t, o[1] + d[1] * t, o[2] + d[2] * t)
        i, j = self.axes
        c = False
        for lp in self.loops:
            c ^= sd.inside2([(q[i], q[j]) for q in lp], p[i], p[j])
        return c


RAY = _unit((0.3718281, 0.2718281, 0.8871531))


class Solid(object):
    """A closed polyhedron, or several (union: they touch, they don't overlap)."""
    IsValid = True

    def __init__(self, faces, closed=True):
        self.faces, self.IsSolid = faces, closed
        self._bb = None

    SolidOrientation = 1
    Faces = property(lambda self: types.SimpleNamespace(Count=len(self.faces)))

    def bb(self):
        if self._bb is None:
            P = [p for f in self.faces for lp in f.loops for p in lp]
            self._bb = [min(p[i] for p in P) for i in range(3)] + [max(p[i] for p in P) for i in range(3)]
        return self._bb

    def volume(self):
        v = 0.0
        o = self.faces[0].loops[0][0]
        for f in self.faces:
            for lp in f.loops:
                v += _dot(newell(lp), _sub(lp[0], o))
        return v / 6.0

    def centroid(self):
        o = self.faces[0].loops[0][0]
        V, c = 0.0, [0.0, 0.0, 0.0]
        for f in self.faces:
            for lp in f.loops:
                a = _sub(lp[0], o)
                for p, q in zip(lp[1:], lp[2:]):
                    p, q = _sub(p, o), _sub(q, o)
                    v = _dot(a, _cross(p, q))
                    V += v
                    for i in range(3):
                        c[i] += v * (a[i] + p[i] + q[i]) / 4.0
        return tuple(o[i] + c[i] / V for i in range(3)) if abs(V) > 1e-15 else o

    def has(self, x, y, z):
        b = self.bb()
        if not (b[0] <= x <= b[3] and b[1] <= y <= b[4] and b[2] <= z <= b[5]):
            return False
        return sum(f.hit((x, y, z), RAY) for f in self.faces) % 2 == 1

    def clip(self, o, n):
        """The part on the side of the plane its normal n points away from, closed again. None: nothing."""
        n = _unit(n)
        h = _dot(n, o)
        f = lambda p: _dot(n, p) - h
        ds = [f(p) for g in self.faces for lp in g.loops for p in lp]
        if max(ds) <= TOL:
            return Solid(list(self.faces))
        if min(ds) >= -TOL:
            return None
        out, segs = [], []
        for g in self.faces:
            loops, xs = [], []
            for lp in g.loops:
                cut = []
                for a, b in zip(lp, lp[1:] + lp[:1]):
                    fa, fb = f(a), f(b)
                    fa, fb = (0.0 if abs(fa) < TOL else fa), (0.0 if abs(fb) < TOL else fb)
                    if fa <= 0:
                        cut.append(a)
                    if (fa < 0 < fb) or (fb < 0 < fa):
                        cut.append(_lerp(a, b, fa / (fa - fb)))
                    if (fa > 0) != (fb > 0):                       # leaves or enters what is kept
                        xs.append(_lerp(a, b, fa / (fa - fb)))
                cut = _tidy(cut)
                if cut and max(abs(v) for v in newell(cut)) > 1e-12:
                    loops.append(cut)
            if loops:
                out.append(Face(loops, g.n))
            u = _cross(g.n, n)
            if xs and _dot(u, u) > 1e-16:
                xs.sort(key=lambda p: _dot(p, u))
                for a, b in zip(xs[0::2], xs[1::2]):
                    if max(map(abs, _sub(a, b))) > TOL:
                        segs.append((b, a))                       # along u = n(face) x n: the face lies on its left
        for lp in _stitch(segs):
            if max(abs(v) for v in newell(lp)) < 1e-12:
                continue
            out.append([lp, None])
        caps = [c[0] for c in out if isinstance(c, list)]
        out = [c for c in out if not isinstance(c, list)]
        outer = [c for c in caps if _dot(newell(c), n) > 0]
        holes = [c for c in caps if _dot(newell(c), n) <= 0]
        for c in outer:
            mine = [q for q in holes if Face([c], n).covers(q[0])] if len(outer) > 1 else holes
            out.append(Face([c] + mine, n))
        return Solid(out) if out else None

    # -- what the plugin calls ------------------------------------------------------------------------------------
    def Duplicate(self):
        s = Solid(list(self.faces), self.IsSolid)
        s._bb = self._bb
        return s

    DuplicateBrep = ToBrep = Duplicate

    def GetBoundingBox(self, how=True):
        P = [p for f in self.faces for lp in f.loops for p in lp]
        if isinstance(how, Plane):
            P = [_t(how.local(P3(*p))) for p in P]
            lo, hi = [min(p[i] for p in P) for i in range(3)], [max(p[i] for p in P) for i in range(3)]
        else:
            lo, hi = self.bb()[:3], self.bb()[3:]
        return Box([P3(*lo), P3(*hi)])

    def Transform(self, xf):
        self._bb = None
        fs = [Face([[xf.at(p) for p in lp] for lp in f.loops]) for f in self.faces]
        self.faces = [f.flipped() for f in fs] if xf.mirrors() else fs
        return True

    def Translate(self, v):
        return self.Transform(Transform.Translation(v))

    def CapPlanarHoles(self, tol):
        s = self.Duplicate()
        s.IsSolid = True
        return s

    def MergeCoplanarFaces(self, tol):
        return True

    def Flip(self):
        self.faces = [f.flipped() for f in self.faces]

    def Trim(self, plane, tol):
        count("trim")
        s = self.clip(_t(plane.Origin), _t(plane.ZAxis))
        if s is None:
            return []
        s.IsSolid = False
        return [s]


def _covers(self, p):
    i, j = self.axes
    return sd.inside2([(q[i], q[j]) for q in self.loops[0]], p[i], p[j])


Face.covers = _covers


class Many(Solid):
    """Several solids as one object (a union of pieces that touch)."""

    def __init__(self, solids):
        Solid.__init__(self, [f for s in solids for f in s.faces])
        self.solids = solids

    def has(self, x, y, z):
        return any(s.has(x, y, z) for s in self.solids)

    def Duplicate(self):
        return Many([s.Duplicate() for s in self.solids])

    DuplicateBrep = ToBrep = Duplicate

    def Transform(self, xf):
        for s in self.solids:
            s.Transform(xf)
        self.__init__(self.solids)
        return True


def _stitch(segs):
    key = lambda p: tuple(int(round(c * 1e5)) for c in p)
    left = {}
    for a, b in segs:
        left.setdefault(key(a), []).append((a, b))
    out = []
    while left:
        k = next(iter(left))
        a, b = left[k].pop()
        if not left[k]:
            del left[k]
        loop, start = [a], k
        while key(b) != start:
            nxt = None
            k = key(b)
            for dk in [(0, 0, 0)] + [(i, j, l) for i in (-1, 0, 1) for j in (-1, 0, 1) for l in (-1, 0, 1)]:
                q = (k[0] + dk[0], k[1] + dk[1], k[2] + dk[2])
                if q in left or q == start:
                    nxt = q
                    break
            if nxt is None or nxt == start:
                loop.append(b)
                break
            a, b2 = left[nxt].pop()
            if not left[nxt]:
                del left[nxt]
            loop.append(a)
            b = b2
        out.append(loop)
    return out


def prism(loops, v):
    """Planar loops of points extruded along a vector."""
    count("solid")
    v = _t(v)
    n = _unit(newell(loops[0]))
    if _dot(n, v) < 0:
        n = tuple(-c for c in n)
    L = []
    for i, lp in enumerate(loops):
        lp = _tidy(lp)
        if not lp:
            continue
        if (_dot(newell(lp), n) > 0) != (i == 0):
            lp = lp[::-1]
        L.append(lp)
    if not L or abs(_dot(n, v)) < 1e-12:
        return None
    up = [[(p[0] + v[0], p[1] + v[1], p[2] + v[2]) for p in lp] for lp in L]
    fs = [Face([lp[::-1] for lp in L], tuple(-c for c in n)), Face(up, n)]
    for lo, hi in zip(L, up):
        for i in range(len(lo)):
            fs.append(Face([[lo[i - 1], lo[i], hi[i], hi[i - 1]]]))
    return Solid(fs)


def _beside(lp):
    """Points just to either side of a loop's edges, the longest edge first."""
    for a, b in sorted(zip(lp, lp[1:] + lp[:1]), key=lambda e: -math.dist(*e)):
        L = math.dist(a, b)
        for at in (0.5, 0.31, 0.77):
            for off in (1e-4, -1e-4, 1e-6, -1e-6):
                yield [a[0] + (b[0] - a[0]) * at - (b[1] - a[1]) / L * off, a[1] + (b[1] - a[1]) * at + (b[0] - a[0]) / L * off]


def joined(regions):
    """One solid from planar faces, or None when they don't close."""
    faces = [Face([lp for lp in r.pts()]) for r in regions]
    q = lambda p: tuple(int(round(c * 1e5)) for c in p)
    edges = {}
    for f in faces:
        for lp in f.loops:
            for a, b in zip(lp, lp[1:] + lp[:1]):
                k = tuple(sorted((q(a), q(b))))
                edges[k] = edges.get(k, 0) + 1
    if any(n != 2 for n in edges.values()):
        return Solid(faces, closed=False)
    out = []
    for f in faces:
        i, j = f.axes
        flat = [[(p[i], p[j]) for p in lp] for lp in f.loops]
        a = next(m for m in _beside(flat[0]) if sd.inside2(flat[0], m[0], m[1])
                 and not any(sd.inside2(h, m[0], m[1]) for h in flat[1:]))              # a point in the face, not in a hole
        k = [m for m in range(3) if m not in f.axes][0]
        p = [0.0, 0.0, 0.0]
        p[i], p[j] = a
        p[k] = (f.d - f.n[i] * a[0] - f.n[j] * a[1]) / f.n[k]
        p = tuple(p[m] + f.n[m] * 1e-6 for m in range(3))
        inside = sum(g.hit(p, RAY) for g in faces) % 2 == 1
        out.append(f.flipped() if inside else f)
    return Solid(out)


def of_mesh(m):
    fs = [Face([[tuple(m.Vertices[i]) for i in f]]) for f in m.Faces]
    s = Solid([f for f in fs if _dot(f.n, f.n) > 0.5])
    return s if s.volume() > 0 else Solid([f.flipped() for f in s.faces])


def _upright(s):
    """(loops of an upright prism in plan, z0, z1)."""
    caps = [f for f in s.faces if abs(abs(f.n[2]) - 1) < 1e-6]
    assert len(caps) == 2, "only upright prisms can cut or be cut here"
    lo, hi = sorted(caps, key=lambda f: f.loops[0][0][2])
    return [[(p[0], p[1]) for p in lp] for lp in hi.loops], lo.loops[0][0][2], hi.loops[0][0][2]


class Less(Solid):
    """An upright prism without others: what is left counts for its volume and for the points it holds."""

    def __init__(self, s, cut):
        Solid.__init__(self, s.faces)
        self.s, self.cut = s, cut

    def volume(self):
        A, a0, a1 = _upright(self.s)
        v = self.s.volume()
        assert len(self.cut) == 1
        B, b0, b1 = _upright(self.cut[0])
        both = lambda p: all(sum(sd.inside2(lp, *p) for lp in L) % 2 for L in (A, B))
        return v - sum(sd.area2(lp) for lp in combine(A + B, both)) * max(0.0, min(a1, b1) - max(a0, b0))

    def has(self, x, y, z):
        return self.s.has(x, y, z) and not any(c.has(x, y, z) for c in self.cut)

    def Duplicate(self):
        return Less(self.s.Duplicate(), [c.Duplicate() for c in self.cut])

    DuplicateBrep = ToBrep = Duplicate

    def Transform(self, xf):
        for s in [self.s] + self.cut:
            s.Transform(xf)
        self.__init__(self.s, self.cut)
        return True


def difference(a, b, tol=None):
    count("boolean")
    return [Less(s.Duplicate(), [c.Duplicate() for c in b]) for s in a]


def _pieces_of(cutter):
    """A straight prism as convex prisms: [[(point, outward normal), ...]] - what clipping needs."""
    loops, z0, z1 = _upright(cutter)
    assert len(loops) == 1, "a cutter with holes"
    out = []
    for poly in sd._convex(loops[0]):
        planes = [((0, 0, z0), (0, 0, -1)), ((0, 0, z1), (0, 0, 1))]
        for a, b in zip(poly, poly[1:] + poly[:1]):
            planes.append(((a[0], a[1], 0), (b[1] - a[1], a[0] - b[0], 0)))
        out.append(planes)
    return out


def intersection(a, cutters, tol=None):
    count("boolean")
    out = []
    for s in a:
        bits = []
        for c in cutters:
            for planes in _pieces_of(c):
                q = s
                for o, n in planes:
                    q = q.clip(o, n) if q is not None else None
                if q is not None and q.volume() > 1e-10:
                    bits.append(q)
        if bits:
            out.append(bits[0] if len(bits) == 1 else Many(bits))
    return out


def union(a, tol=None):
    count("boolean")
    a = [s.Duplicate() for s in a]
    return [a[0] if len(a) == 1 else Many(a)] if a else None


class Region(object):
    """A planar Brep."""
    IsSolid = False
    SolidOrientation = 1

    def __init__(self, loops):
        self.loops = loops
        self.Faces = [self]

    def pts(self):
        return [[_t(p) for p in lp] for lp in self.loops]

    def Duplicate(self):
        return Region([[P3(p) for p in lp] for lp in self.loops])

    DuplicateBrep = Duplicate

    def GetBoundingBox(self, acc):
        return Box([p for lp in self.loops for p in lp])

    def Translate(self, v):
        self.loops = [[p + v for p in lp] for lp in self.loops]
        return True

    def CreateExtrusion(self, path, cap):
        return prism(self.pts(), path.PointAtEnd - path.PointAtStart)


# -- placing -----------------------------------------------------------------------------------------------------
class Transform(G.Transform if isinstance(G.Transform, type) else object):
    def __init__(self, m=None):
        self.m = m or [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]

    def __mul__(self, o):
        return Transform([[sum(self.m[i][k] * o.m[k][j] for k in range(4)) for j in range(4)] for i in range(4)])

    def at(self, p):
        return tuple(self.m[i][0] * p[0] + self.m[i][1] * p[1] + self.m[i][2] * p[2] + self.m[i][3] for i in range(3))

    def mirrors(self):
        m = self.m
        return _dot(m[0][:3], _cross(m[1][:3], m[2][:3])) < 0

    def inverse(self):
        """Of a move that keeps sizes."""
        m = self.m
        t = [m[i][3] for i in range(3)]
        R = [[m[j][i] for j in range(3)] for i in range(3)]
        return Transform([R[i] + [-_dot(R[i], t)] for i in range(3)] + [[0, 0, 0, 1]])

    @staticmethod
    def Translation(x, y=0.0, z=0.0):
        if hasattr(x, "X"):
            x, y, z = x.X, x.Y, x.Z
        return Transform([[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]])

    @staticmethod
    def PlaneToPlane(a, b):
        return b.placing() * a.placing().inverse()


class Plane(object):
    def __init__(self, o=None, x=None, y=None):
        if isinstance(o, Plane):
            o, x, y = o.Origin, o.XAxis, o.YAxis
        self.Origin = P3(o) if o is not None else P3()
        if x is not None and y is None:                                   # origin and normal
            z = _unit(_t(x))
            u = _unit(_cross((0, 0, 1), z)) if abs(z[2]) < 0.9 else (1.0, 0.0, 0.0)
            if abs(z[2]) >= 0.9:
                u = _unit(_sub(u, tuple(c * _dot(u, z) for c in z)))
            x, y = V3(*u), V3(*_cross(z, u))
        else:
            x, y = V3(*_unit(_t(x or V3(1, 0, 0)))), V3(*_unit(_t(y or V3(0, 1, 0))))
        self.XAxis, self.YAxis = x, y
        self.ZAxis = V3.CrossProduct(x, y)

    Normal = property(lambda s: s.ZAxis)

    def placing(self):
        o, x, y, z = self.Origin, self.XAxis, self.YAxis, self.ZAxis
        return Transform([[x.X, y.X, z.X, o.X], [x.Y, y.Y, z.Y, o.Y], [x.Z, y.Z, z.Z, o.Z], [0, 0, 0, 1]])

    def PointAt(self, x, y, z=0.0):
        return P3(*self.placing().at((x, y, z)))

    def local(self, p):
        return P3(*self.placing().inverse().at(_t(p)))

    def DistanceTo(self, p):
        return self.local(p).Z


class Box(object):
    def __init__(self, pts):
        self.Min = P3(min(p.X for p in pts), min(p.Y for p in pts), min(p.Z for p in pts))
        self.Max = P3(max(p.X for p in pts), max(p.Y for p in pts), max(p.Z for p in pts))

    Diagonal = property(lambda s: s.Max - s.Min)
    Center = property(lambda s: P3(*[0.5 * (getattr(s.Min, k) + getattr(s.Max, k)) for k in "XYZ"]))

    def GetCorners(self):
        a, b = self.Min, self.Max
        return [P3(x, y, z) for z in (a.Z, b.Z) for y in (a.Y, b.Y) for x in (a.X, b.X)]


# -- flat outlines combined -----------------------------------------------------------------------------------------
def combine(polys, inside):
    """Outlines of the area where inside(point) holds, made of the polygons' own edges."""
    edges = [(p[i - 1], p[i], n) for n, p in enumerate(polys) for i in range(len(p))]
    boxes = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b, _ in edges]
    segs = {}
    q = lambda p: (int(round(p[0] * 1e6)), int(round(p[1] * 1e6)))
    for k, (a, b, _) in enumerate(edges):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1e-9:
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        ts = [0.0, L]
        bx = boxes[k]
        for m, (c, d, _) in enumerate(edges):
            by = boxes[m]
            if m == k or by[0] > bx[2] + 1e-7 or bx[0] > by[2] + 1e-7 or by[1] > bx[3] + 1e-7 or bx[1] > by[3] + 1e-7:
                continue
            fc, fd = [u[0] * (p[1] - a[1]) - u[1] * (p[0] - a[0]) for p in (c, d)]
            tc, td = [(p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in (c, d)]
            if abs(fc) < 1e-7:
                ts.append(tc)
            if abs(fd) < 1e-7:
                ts.append(td)
            if fc * fd < 0 and abs(fc) >= 1e-7 and abs(fd) >= 1e-7:
                ts.append(tc + (td - tc) * fc / (fc - fd))
        ts = sorted(t for t in ts if -1e-7 <= t <= L + 1e-7)
        for t0, t1 in zip(ts, ts[1:]):
            if t1 - t0 < 1e-6:
                continue
            m = 0.5 * (t0 + t1)
            p, e = (a[0] + u[0] * m, a[1] + u[1] * m), 1e-5
            left, right = inside((p[0] - u[1] * e, p[1] + u[0] * e)), inside((p[0] + u[1] * e, p[1] - u[0] * e))
            if left == right:
                continue
            A, B = [(a[0] + u[0] * t, a[1] + u[1] * t) for t in (t0, t1)]
            if right:
                A, B = B, A
            segs[(q(A), q(B))] = ((A[0], A[1], 0.0), (B[0], B[1], 0.0))
    out = []
    for lp in _stitch(list(segs.values())):
        lp = [(p[0], p[1]) for p in lp]
        lp = [p for i, p in enumerate(lp) if abs((p[0] - lp[i - 1][0]) * (lp[(i + 1) % len(lp)][1] - p[1])
                                                 - (p[1] - lp[i - 1][1]) * (lp[(i + 1) % len(lp)][0] - p[0])) > 1e-10]
        if len(lp) >= 3:
            out.append(lp)
    return out


def _flat(c):
    return [(p.X, p.Y) for p in sd._points(c)]


def curve_minus(outer, cutters, tol):
    count("curve boolean")
    a, bs = _flat(outer), [_flat(c) for c in cutters]
    bb = [(min(p[0] for p in b), min(p[1] for p in b), max(p[0] for p in b), max(p[1] for p in b)) for b in bs]
    inside = lambda p: sd.inside2(a, *p) and not any(
        x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and sd.inside2(b, *p) for b, (x0, y0, x1, y1) in zip(bs, bb))
    return [sd._curve(lp, outer.PointAtStart.Z) for lp in combine([a] + bs, inside) if sd.area2(lp) > 0]


def curve_union(curves, tol):
    count("curve boolean")
    ps = [_flat(c) for c in curves]
    return [sd._curve(lp, curves[0].PointAtStart.Z) for lp in combine(ps, lambda p: any(sd.inside2(b, *p) for b in ps))
            if sd.area2(lp) > 0]


# -- Rhino's calls ----------------------------------------------------------------------------------------------------
class Brep(object):
    @staticmethod
    def CreatePlanarBreps(curves, tol):
        curves = curves if isinstance(curves, (list, tuple)) else [curves]
        size = lambda lp: math.sqrt(_dot(*[newell([_t(p) for p in lp])] * 2))
        loops = sorted((sd._points(c) for c in curves), key=lambda lp: -size(lp))
        n = [newell([_t(p) for p in lp]) for lp in loops]
        loops = [lp if i == 0 or _dot(n[0], n[i]) < 0 else lp[::-1] for i, lp in enumerate(loops)]      # holes run the other way
        return [Region(loops)] if loops and size(loops[0]) > 1e-12 else None

    @staticmethod
    def JoinBreps(regions, tol):
        count("join")
        s = joined(regions)
        return [s] if s is not None else None

    @staticmethod
    def CreateFromMesh(m, trims):
        count("solid")
        return of_mesh(m)

    CreateBooleanUnion = staticmethod(union)
    CreateBooleanIntersection = staticmethod(intersection)
    CreateBooleanDifference = staticmethod(difference)


def _extrusion(c, h, cap):
    pts = [_t(p) for p in sd._points(c)]
    n = _unit(newell(pts))
    return prism([pts], V3(*[v * h for v in n]))


def _box_brep(plane, x, y, z):
    pts = [_t(plane.PointAt(a, b, z.T0)) for a, b in ((x.T0, y.T0), (x.T1, y.T0), (x.T1, y.T1), (x.T0, y.T1))]
    return prism([pts], plane.ZAxis * (z.T1 - z.T0))


def _volume(g):
    s = of_mesh(g) if isinstance(g, bd.Mesh) else g
    return types.SimpleNamespace(Volume=s.volume(), Centroid=P3(*s.centroid()))


class _AnyCurve(type):
    def __instancecheck__(cls, o):
        return isinstance(o, (G.PolylineCurve, bd.Arc))


class _Curve(object, metaclass=_AnyCurve):
    pass


def _unify(m):
    """Faces turned to agree with their neighbors (points in the same place are one point)."""
    q = lambda i: tuple(int(round(c * 1e6)) for c in m.Vertices[i])
    F = [tuple(q(i) for i in f) for f in m.Faces]
    by = {}
    for k, f in enumerate(F):
        for a, b in zip(f, f[1:] + f[:1]):
            if a != b:
                by.setdefault(frozenset((a, b)), []).append((k, (a, b)))
    turned, seen = set(), set()
    for start in range(len(F)):
        if start in seen:
            continue
        seen.add(start)
        todo = [start]
        while todo:
            k = todo.pop()
            f = F[k]
            for a, b in zip(f, f[1:] + f[:1]):
                for j, e in by.get(frozenset((a, b)), ()):
                    if j in seen:
                        continue
                    seen.add(j)
                    todo.append(j)
                    if (e == (a, b)) == (k not in turned):
                        turned.add(j)
    m.Faces[:] = [bd._Face(f[::-1]) if k in turned else f for k, f in enumerate(m.Faces)]
    return len(turned)


def _vector(self, x=0.0, y=0.0, z=0.0):
    if hasattr(x, "X"):
        x, y, z = x.X, x.Y, x.Z
    self.X, self.Y, self.Z = float(x), float(y), float(z)


def _install_geometry():
    sd._install_geometry()
    V3.__init__ = _vector
    PL = G.PolylineCurve
    Plane.WorldXY = Plane()
    G.Plane, G.Transform, G.Brep, G.BoundingBox = Plane, Transform, Brep, Box
    G.Extrusion = type("Extrusion", (), {"Create": staticmethod(_extrusion)})
    G.Surface = types.SimpleNamespace(CreateExtrusion=lambda c, v: prism([[_t(p) for p in sd._points(c)]], v))
    G.Box = lambda plane, x, y, z: types.SimpleNamespace(ToBrep=lambda: _box_brep(plane, x, y, z))
    G.Curve = _Curve
    _Curve.JoinCurves = staticmethod(lambda cs, tol=1e-6: sd._join(cs, max(tol, 1e-6)))
    _Curve.CreateBooleanDifference = staticmethod(curve_minus)
    _Curve.CreateBooleanUnion = staticmethod(curve_union)
    PL.Transform = lambda self, xf: setattr(self, "P", [P3(*xf.at(_t(p))) for p in self.P]) or True
    PL.GetBoundingBox = lambda self, a: Box(self.P)
    PL.DivideByCount = lambda self, n, ends: [self.GetLength() * i / n for i in range(n + 1 if not self.IsClosed else n)]
    bd.Arc.DivideByCount = PL.DivideByCount
    bd.Arc.GetBoundingBox = lambda self, a: Box([self.PointAt(self.GetLength() * i / 64.0) for i in range(65)])
    bd.Arc.Extend = _no_extend
    bd.Arc.TryGetPolyline = lambda self: (False, None)
    bd.Arc.ToPolyline = lambda self, tol, ang, a, b: G.PolylineCurve(_faceted(self, ang))
    G.VolumeMassProperties = types.SimpleNamespace(Compute=_volume)
    V3.Unset = P3.Unset = None
    P3.Transform = lambda self, xf: setattr(self, "__dict__", dict(zip("XYZ", xf.at(_t(self))))) or True
    V3.IsParallelTo = lambda a, b, tol=1e-3: (lambda c: 1 if c > 1 - tol else -1 if c < tol - 1 else 0)(a * b / (a.Length * b.Length))
    M = bd.Mesh
    M.UnifyNormals = _unify
    M.Flip = lambda self, *a: self.Faces.__setitem__(slice(None), [bd._Face(f[::-1]) for f in self.Faces])


def _no_extend(self, *a):
    raise ValueError("arcs are facets here")


def _faceted(arc, ang):
    n = max(3, int(math.ceil(arc.sweep / ang)))
    pts = [arc.PointAt(arc.GetLength() * i / n) for i in range(n + 1)]
    if arc.IsClosed:
        pts[-1] = P3(pts[0])
    return pts


class Definitions(object):
    """Block definitions by name."""

    def __init__(self):
        self.items = []

    def Find(self, name):
        return next((d for d in self.items if d.Name == name), None)

    def add(self, name, geoms, material):
        d = types.SimpleNamespace(Name=name, IsDeleted=False, Index=len(self.items), geoms=geoms, material=material)
        self.items.append(d)
        return d.Index


def install():
    from mindcanvas import docutil, library
    from mindcanvas.components import base
    doc = bd.Doc()
    doc.InstanceDefinitions = Definitions()
    Rhino.RhinoDoc = types.SimpleNamespace(ActiveDoc=doc, FromRuntimeSerialNumber=lambda n: doc)
    Rhino.RhinoApp = types.SimpleNamespace(WriteLine=lambda s: None)
    Rhino.DocObjects = types.SimpleNamespace(ObjectAttributes=bd.Attrs, InstanceObject=bd.Instance)
    docutil.ensure_group = lambda d, n: 0
    docutil.ensure_layer = lambda d, *a: 0
    docutil.ensure_driver_layer = lambda d: 0
    docutil.ensure_material_layer = lambda d, l, m: 0
    _install_geometry()
    serial = itertools.count(1)
    bd.Obj.RuntimeSerialNumber = property(lambda o: o.__dict__.setdefault("serial", next(serial)))

    def block(ctx, name, geoms, material):
        d = doc.InstanceDefinitions.Find(name)
        return d.Index if d is not None else doc.InstanceDefinitions.add(name, geoms, material)
    base.BuildContext.block = block
    return doc, library.get()


def driver(doc, kind, assembly, line, closed=False, **prm):
    """A driver (feet): line = plan points, an assembly_cases.Arc, or a curve."""
    from mindcanvas import meta
    if hasattr(line, "cx"):
        line = arc(*line)
    if not hasattr(line, "GetLength"):
        pts = [P3(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in line]
        line = G.PolylineCurve(pts + [pts[0]] if closed else pts)
    i = doc.Objects.Add(line, bd.Attrs())
    meta.write_driver(doc, doc.Objects.FindId(i), kind, assembly, prm)
    return doc.Objects.FindId(i)


def arc(cx, cy, r, a0, sweep, turn=1):
    return bd.Arc(P3(cx, cy, 0), r, math.radians(a0), math.radians(sweep), turn)


class Built(object):
    """An assembly built from its driver: its parts and the solids they place in the model."""

    def __init__(self, doc, lib, d):
        from mindcanvas import kinds, meta
        self.doc = doc
        doc.InstanceDefinitions = Definitions()
        mod = kinds.get(meta.get(d, meta.TYPE))
        self.ctx = mod.make_context(doc, lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
        STATS.clear()
        self.parts = mod.build(self.ctx)
        self.made = dict(STATS, blocks=len(doc.InstanceDefinitions.items), objects=len(self.parts))
        self.warnings = list(self.ctx.warnings)
        self.solids = []                    # [(part, solid in the model)]
        for p in self.parts:
            for g in (doc.InstanceDefinitions.items[p.block].geoms if p.block is not None else [p.geometry]):
                g = of_mesh(g) if isinstance(g, bd.Mesh) else g.Duplicate()
                if p.block is not None:
                    g.Transform(p.xform)
                self.solids.append((p, g))

    def at(self, x, y, z):
        """The parts that hold a point (feet)."""
        return [p for p, g in self.solids if g.has(x, y, z)]

    def tally(self):
        """{"role | material": [pieces, cubic inches, inches of length, square inches of area]}: the same however the pieces
        are shared out over objects."""
        out = {}
        s3 = self.ctx.s ** 3

        def row(role, material):
            return out.setdefault("{} | {}".format(role, material), [0, 0.0, 0.0, 0.0])
        for p, g in self.solids:
            r = row(p.role, p.material)
            r[0] += 1
            r[1] += g.volume() / s3
        for p in self.parts:
            r = row(p.role, p.material)
            members = p.extra.get("members")
            if members:
                r[2] += sum(n * L for _, L, n in members)
            else:
                r[2] += p.extra.get("length", 0) or 0
            r[3] += p.extra.get("area", 0) or 0
        return dict((k, [v[0]] + [round(x, 2) for x in v[1:]]) for k, v in out.items())

    def box(self):
        bs = [g.bb() for _, g in self.solids]
        return [round(min(b[i] for b in bs), 4) for i in range(3)] + [round(max(b[i] for b in bs), 4) for i in range(3, 6)]

    def samples(self, n=1500, seed=5):
        """What fills n fixed points of the assembly's box: ([material], one letter a point, "." = nothing)."""
        b, rnd = self.box(), random.Random(seed)
        names, out = [], []
        for i in range(n):
            p = [b[k] + (b[k + 3] - b[k]) * rnd.random() for k in range(3)]
            hit = " + ".join(sorted(set(str(q.material) for q in self.at(*p))))
            if hit and hit not in names:
                names.append(hit)
            out.append(LETTERS[names.index(hit)] if hit else ".")
        return names, "".join(out)

    def record(self, n=1500):
        names, letters = self.samples(n)
        return {"box": self.box(), "tally": self.tally(), "materials": names, "samples": letters, "warnings": self.warnings}


LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
