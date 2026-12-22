"""Free curves for the offline tests: circles, ellipses, interpolated and control point curves, spirals, lines with arcs. One
class, `Smooth`, holds any of them as many samples with exact directions, parameterized by length, and answers what the plugin
asks a Rhino curve. A line with corners is a `Smooth` whose `kinks` say where.

    curvedoc.solids()                (doc, lib) of soliddoc.py: walls built layer by layer on these curves
    curvedoc.install()               Rhino's constructors (Arc, Circle, Ellipse, interpolated curves ...) in the stand-in Geometry

It can't tell what Rhino's own Offset does with a free curve; tests/test_wall_curves.py asks that in Rhino."""
import bisect
import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.join(HERE, "fake"), os.path.join(HERE, "..", ".."), HERE) if p not in sys.path]
import Rhino                             # noqa: E402

G = Rhino.Geometry
P3, V3 = G.Point3d, G.Vector3d
N = 720


def _unit(x, y):
    L = math.hypot(x, y) or 1.0
    return x / L, y / L


class Smooth(object):
    """rows: [(x, y, tx, ty)] with unit directions, close together. A corner is two rows in one place."""

    def __init__(self, rows, z=0.0, kind=None, data=None):
        self.rows, self.z, self.kind, self.data = [tuple(r) for r in rows], z, kind, data
        s = [0.0]
        for a, b in zip(self.rows, self.rows[1:]):
            c = math.hypot(b[0] - a[0], b[1] - a[1])
            half = 0.5 * abs(math.atan2(a[2] * b[3] - a[3] * b[2], a[2] * b[2] + a[3] * b[3]))
            s.append(s[-1] + (c * half / math.sin(half) if 1e-9 < half < 0.5 and c > 1e-12 else c))
        self.s = s
        self.kinks = [s[i] for i in range(1, len(s)) if s[i] - s[i - 1] < 1e-12]

    # -- reading ------------------------------------------------------------------------------------------
    def _seg(self, at):
        i = min(max(bisect.bisect_right(self.s, at) - 1, 0), len(self.s) - 2)
        while self.s[i + 1] - self.s[i] < 1e-12 and i > 0:
            i -= 1
        return i, (at - self.s[i]) / (self.s[i + 1] - self.s[i])

    def at(self, s):
        """(x, y, tx, ty)"""
        i, f = self._seg(s)
        a, b = self.rows[i], self.rows[i + 1]
        h = self.s[i + 1] - self.s[i]
        if not 0.0 <= f <= 1.0:
            f = min(max(f, 0.0), 1.0)
        h0, h1, g0, g1 = 2 * f ** 3 - 3 * f * f + 1, 3 * f * f - 2 * f ** 3, f ** 3 - 2 * f * f + f, f ** 3 - f * f
        x, y = [h0 * a[k] + h1 * b[k] + h * (g0 * a[k + 2] + g1 * b[k + 2]) for k in (0, 1)]
        return (x, y) + _unit(a[2] + (b[2] - a[2]) * f, a[3] + (b[3] - a[3]) * f)

    def GetLength(self, iv=None):
        return self.s[-1] if iv is None else iv.T1 - iv.T0

    Domain = property(lambda self: G.Interval(0.0, self.s[-1]))
    IsClosed = property(lambda self: math.hypot(self.rows[0][0] - self.rows[-1][0], self.rows[0][1] - self.rows[-1][1]) < 1e-9)
    IsPeriodic = property(lambda self: self.IsClosed and not self.kinks)

    def PointAt(self, s):
        x, y, _, _ = self.at(s)
        return P3(x, y, self.z)

    PointAtLength = PointAt

    def TangentAt(self, s):
        _, _, x, y = self.at(s)
        return V3(x, y, 0)

    def CurvatureAt(self, s):
        i, _ = self._seg(s)
        a, b = self.rows[i], self.rows[i + 1]
        k = math.atan2(a[2] * b[3] - a[3] * b[2], a[2] * b[2] + a[3] * b[3]) / (self.s[i + 1] - self.s[i])
        _, _, x, y = self.at(s)
        return V3(-y * k, x * k, 0)

    PointAtStart = property(lambda self: P3(self.rows[0][0], self.rows[0][1], self.z))
    PointAtEnd = property(lambda self: P3(self.rows[-1][0], self.rows[-1][1], self.z))
    TangentAtStart = property(lambda self: V3(self.rows[0][2], self.rows[0][3], 0))
    TangentAtEnd = property(lambda self: V3(self.rows[-1][2], self.rows[-1][3], 0))

    def PointAtNormalizedLength(self, f):
        return self.PointAt(f * self.s[-1])

    def NormalizedLengthParameter(self, f):
        return True, f * self.s[-1]

    def LengthParameter(self, s):
        return True, s

    def DivideByCount(self, n, ends):
        return [self.s[-1] * i / n for i in range(n if self.IsClosed else n + 1)]

    def ClosestPoint(self, p):
        d = [(r[0] - p.X) ** 2 + (r[1] - p.Y) ** 2 for r in self.rows]
        i = min(range(len(d)), key=d.__getitem__)
        lo, hi = self.s[max(i - 1, 0)], self.s[min(i + 1, len(self.s) - 1)]
        if self.IsClosed and i in (0, len(d) - 1):          # the seam
            a, b = [min(self._near(p, *q), key=lambda v: v[0]) for q in ((0.0, self.s[1]), (self.s[-2], self.s[-1]))]
            return True, min(a, b)[1]
        return True, min(self._near(p, lo, hi))[1]

    def _near(self, p, lo, hi):
        f = lambda s: (lambda q: math.hypot(q[0] - p.X, q[1] - p.Y))(self.at(s))
        for _ in range(50):
            a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
            if f(a) < f(b):
                hi = b
            else:
                lo = a
        s = 0.5 * (lo + hi)
        return [(f(s), s)]

    def GetNextDiscontinuity(self, kind, t0, t1):
        for k in self.kinks:
            if t0 + 1e-9 < k < t1 - 1e-9:
                return True, k
        return False, t1

    def IsLinear(self, tol):
        a, b = self.rows[0], self.rows[-1]
        ux, uy = _unit(b[0] - a[0], b[1] - a[1])
        return not self.IsClosed and all(abs((r[0] - a[0]) * uy - (r[1] - a[1]) * ux) <= tol for r in self.rows)

    def TryGetPolyline(self):
        return False, None

    def TryGetCircle(self, tol=None):
        return (True, Circle(self.data[0], self.data[1])) if self.kind == "circle" else (False, None)

    def TryGetArc(self, tol=None):
        if self.kind != "arc":
            return False, None
        return True, Arc(self.PointAtStart, self.PointAtNormalizedLength(0.5), self.PointAtEnd)

    def TryGetEllipse(self, tol=None):
        return (True, self.data) if self.kind == "ellipse" else (False, None)

    def MaxCurvaturePoints(self):
        return None

    def GetBoundingBox(self, acc):
        return G.BoundingBox([P3(r[0], r[1], self.z) for r in self.rows])

    def ClosedCurveOrientation(self, z):
        a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(self.rows, self.rows[1:]))
        return G.CurveOrientation.CounterClockwise if a > 0 else G.CurveOrientation.Clockwise

    # -- making others --------------------------------------------------------------------------------------
    def _like(self, rows, keep=False):
        return Smooth(rows, self.z, self.kind if keep else None, self.data if keep else None)

    def DuplicateCurve(self):
        out = self._like(self.rows, True)
        if self.kind == "poly":
            out.data = [c.DuplicateCurve() for c in self.data]
        return out

    Duplicate = DuplicateCurve

    def ToNurbsCurve(self):
        return Nurbs(self) if self.kind in ("points", "cv") else self.DuplicateCurve()

    def DuplicateSegments(self):
        if self.kind == "poly":
            return [c.DuplicateCurve() for c in self.data]
        if not self.kinks:
            return [self.DuplicateCurve()]
        at = [0.0] + self.kinks + [self.s[-1]]
        return [self.Trim(a, b) for a, b in zip(at, at[1:])]

    def Reverse(self):
        if self.kind == "poly":
            self.data = self.data[::-1]
            for c in self.data:
                c.Reverse()
        self.__init__([(x, y, -u, -v) for x, y, u, v in self.rows[::-1]], self.z, self.kind, self.data)
        return True

    def Trim(self, a, b=None):
        if b is None:
            a, b = a.T0, a.T1
        inside = [r for s, r in zip(self.s, self.rows) if a + 1e-9 < s < b - 1e-9]
        first, last = self.at(a + 1e-10), self.at(b - 1e-10)
        return self._like([first] + inside + [last], self.kind == "arc")

    def Split(self, t):
        return [self.Trim(0.0, t), self.Trim(t, self.s[-1])]

    def ChangeClosedCurveSeam(self, t):
        a, b = self.Trim(t, self.s[-1]), self.Trim(0.0, t)
        self.__init__(a.rows + b.rows[0 if self.kinks else 1:], self.z, None if self.kind == "poly" else self.kind, self.data)
        return True

    def Extend(self, end, e, style):
        rows = list(self.rows)
        if end in (G.CurveEnd.End, G.CurveEnd.Both):
            x, y, u, v = rows[-1]
            rows.append((x + u * e, y + v * e, u, v))
        if end in (G.CurveEnd.Start, G.CurveEnd.Both):
            x, y, u, v = rows[0]
            rows.insert(0, (x - u * e, y - v * e, u, v))
        return self._like(rows)

    def Offset(self, plane, dist, tol, style):
        """+ = right of the direction of travel, as in Rhino. A bend tighter than the distance has no offset."""
        out = []
        for piece in self.DuplicateSegments():
            rows = [(x + v * dist, y - u * dist, u, v) for x, y, u, v in piece.rows]
            if any((b[0] - a[0]) * a[2] + (b[1] - a[1]) * a[3] < -1e-9 for a, b in zip(rows, rows[1:])):
                return []
            out.append(rows)
        if len(out) == 1:
            return [self._like(out[0])]
        for i in range(len(out) if self.IsClosed else len(out) - 1):           # corners: both run to where they meet
            a, b = out[i], out[(i + 1) % len(out)]
            (p, q, u, v), (r, w, m, n) = a[-1], b[0]
            c = u * n - v * m
            if abs(c) < 1e-9:
                continue
            k = ((r - p) * n - (w - q) * m) / c
            X = (p + u * k, q + v * k)
            a.append(X + (u, v))
            b.insert(0, X + (m, n))
            if k < 0:                                   # cut back: drop what lies past the corner
                keep = [z for z in a[:-1] if (X[0] - z[0]) * u + (X[1] - z[1]) * v > 1e-9]
                a[:] = keep + [a[-1]]
                keep = [z for z in b[1:] if (z[0] - X[0]) * m + (z[1] - X[1]) * n > 1e-9]
                b[:] = [b[0]] + keep
        return [self._like(sum(out, []))]

    def Transform(self, xf):
        rows = []
        o = P3(0, 0, 0)
        o.Transform(xf)
        for x, y, u, v in self.rows:
            p, q = P3(x, y, self.z), P3(u, v, 0)
            p.Transform(xf)
            q.Transform(xf)
            rows.append((p.X, p.Y) + _unit(q.X - o.X, q.Y - o.Y))
            z = p.Z
        data = self.data
        if self.kind in ("points", "cv"):
            data = [P3(p) for p in data]
            for p in data:
                p.Transform(xf)
        elif self.kind == "poly":
            for c in data:
                c.Transform(xf)
        elif self.kind == "circle":
            c = P3(data[0])
            c.Transform(xf)
            data = (c, math.hypot(rows[0][0] - c.X, rows[0][1] - c.Y))
        self.__init__(rows, z, self.kind, data)
        return True

    def Translate(self, v):
        self.rows = [(x + v.X, y + v.Y, a, b) for x, y, a, b in self.rows]
        self.z += v.Z
        if self.kind == "poly":
            for c in self.data:
                c.Translate(v)
        elif self.kind == "circle":
            self.data = (self.data[0] + v, self.data[1])
        elif self.kind in ("points", "cv"):
            self.data = [p + v for p in self.data]
        elif self.kind == "ellipse":
            e = self.data
            self.data = Ellipse(G.Plane(e.Plane.Origin + v, e.Plane.XAxis, e.Plane.YAxis), e.Radius1, e.Radius2)
        return True

    def ToPolyline(self, tol, ang, a=0.0, b=0.0):
        pts, last = [self.PointAt(0.0)], self.rows[0]
        for i, r in enumerate(self.rows[1:-1]):
            if self.s[i + 1] in self.kinks or abs(math.atan2(last[2] * r[3] - last[3] * r[2], last[2] * r[2] + last[3] * r[3])) >= (ang or 0.1):
                if pts[-1].DistanceTo(P3(r[0], r[1], self.z)) > 1e-9:
                    pts.append(P3(r[0], r[1], self.z))
                last = r
        return G.PolylineCurve(pts + [self.PointAtEnd])

    # what is particular to one kind
    @property
    def Radius(self):
        return self.data[1]


def of(fn, n=N, z=0.0, kind=None, data=None):
    """fn(f) -> (x, y) for f in 0..1, differentiable."""
    e = 1e-6
    rows = []
    a, b = fn(0.0), fn(1.0)
    ring = math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-9
    for i in range(n + 1):
        f = i / float(n)
        lo, hi = f - e, f + e
        if not ring:
            lo, hi = max(lo, 0.0), min(hi, 1.0)
        p, q, r = fn(f), fn(lo % 1.0 if ring else lo), fn(hi % 1.0 if ring else hi)
        rows.append((p[0], p[1]) + _unit(r[0] - q[0], r[1] - q[1]))
    if ring:
        rows[-1] = rows[0]
    return Smooth(rows, z, kind, data)


# -- Rhino's constructors ---------------------------------------------------------------------------------------
class Circle(object):
    def __init__(self, a, b, c=None):
        if isinstance(a, G.Plane) or hasattr(a, "Origin"):
            a = a.Origin
        if c is not None:
            a, b = _around(a, b, c)
        self.Center, self.Radius = P3(a), b
        self.IsValid = b is not None and 1e-9 < b < 1e9


def _around(a, b, c):
    ax, ay, bx, by = b.X - a.X, b.Y - a.Y, c.X - a.X, c.Y - a.Y
    d = 2 * (ax * by - ay * bx)
    if abs(d) < 1e-9 * max(1.0, ax * ax + ay * ay):
        return P3(a), None
    x = (by * (ax * ax + ay * ay) - ay * (bx * bx + by * by)) / d
    y = (ax * (bx * bx + by * by) - bx * (ax * ax + ay * ay)) / d
    return P3(a.X + x, a.Y + y, a.Z), math.hypot(x, y)


class Arc(object):
    """Arc(start, on it, end) or Arc(start, direction, end)."""

    def __init__(self, a, b, c):
        self.StartPoint, self.EndPoint = P3(a), P3(c)
        turn = 0
        if isinstance(b, V3) and not isinstance(b, P3):
            vx, vy = c.X - a.X, c.Y - a.Y
            u, v = _unit(b.X, b.Y)
            side = u * vy - v * vx
            if abs(side) < 1e-9:
                self.IsValid, self.Radius = False, None
                return
            r = (vx * vx + vy * vy) / (2 * side)
            self.Center, self.Radius, turn = P3(a.X - v * r, a.Y + u * r, a.Z), abs(r), 1 if r > 0 else -1
        else:
            self.Center, self.Radius = _around(a, b, c)
            if self.Radius is not None:
                turn = 1 if (b.X - a.X) * (c.Y - a.Y) - (b.Y - a.Y) * (c.X - a.X) > 0 else -1
        self.IsValid = self.Radius is not None
        self.Length = None
        if self.IsValid:
            o = self.Center
            self.a0 = math.atan2(a.Y - o.Y, a.X - o.X)
            self.sweep = (turn * (math.atan2(c.Y - o.Y, c.X - o.X) - self.a0)) % (2 * math.pi)
            self.turn = turn
            self.Length = self.Radius * self.sweep


def arc_curve(a):
    o, r = a.Center, a.Radius
    if isinstance(a, Circle):
        return circle(o.X, o.Y, r, o.Z)
    return of(lambda f: (o.X + r * math.cos(a.a0 + a.turn * a.sweep * f), o.Y + r * math.sin(a.a0 + a.turn * a.sweep * f)), 240, o.Z, "arc", None)


def circle(x, y, r, z=0.0):
    return of(lambda f: (x + r * math.cos(2 * math.pi * f), y + r * math.sin(2 * math.pi * f)), N, z, "circle", (P3(x, y, z), r))


class Ellipse(object):
    def __init__(self, plane, a, b):
        self.Plane, self.Radius1, self.Radius2 = plane, a, b

    def ToNurbsCurve(self):
        o, u, v = self.Plane.Origin, self.Plane.XAxis, self.Plane.YAxis
        return of(lambda f: tuple(getattr(o, k) + self.Radius1 * math.cos(2 * math.pi * f) * getattr(u, k)
                                  + self.Radius2 * math.sin(2 * math.pi * f) * getattr(v, k) for k in "XY"), N, o.Z, "ellipse", self)


def _tridiagonal(a, b, c, d):
    n = len(d)
    c, d = list(c), list(d)
    c[0] /= b[0]
    d[0] /= b[0]
    for i in range(1, n):
        m = b[i] - a[i] * c[i - 1]
        c[i] /= m
        d[i] = (d[i] - a[i] * d[i - 1]) / m
    for i in range(n - 2, -1, -1):
        d[i] -= c[i] * d[i + 1]
    return d


def _spline(t, y, ring):
    """Slopes of a C2 cubic through y at t (natural ends, or a ring)."""
    n = len(t)
    h = [b - a for a, b in zip(t, t[1:])]
    s = [(b - a) / k for a, b, k in zip(y, y[1:], h)]
    if not ring:
        a, b, c, d = [0.0] * n, [2.0] * n, [0.0] * n, [0.0] * n
        c[0], d[0], a[-1], d[-1] = 1.0, 3 * s[0], 1.0, 3 * s[-1]
        for i in range(1, n - 1):
            a[i], c[i] = h[i] / (h[i - 1] + h[i]), h[i - 1] / (h[i - 1] + h[i])
            d[i] = 3 * (a[i] * s[i - 1] + c[i] * s[i])
        return _tridiagonal(a, b, c, d)
    m = [0.0] * (n - 1)                         # repeat until it stands still: rings here are short
    for _ in range(200):
        for i in range(n - 1):
            j = (i - 1) % (n - 1)
            la = h[i] / (h[j] + h[i])
            m[i] = (3 * (la * s[j] + (1 - la) * s[i]) - la * m[j] - (1 - la) * m[(i + 1) % (n - 1)]) / 2
    return m + [m[0]]


def through(points, ring=False):
    """An interpolated curve."""
    P = [P3(p) for p in points]
    if ring and P[0].DistanceTo(P[-1]) > 1e-9:
        P.append(P3(P[0]))
    t = [0.0]
    for a, b in zip(P, P[1:]):
        t.append(t[-1] + a.DistanceTo(b))
    mx, my = _spline(t, [p.X for p in P], ring), _spline(t, [p.Y for p in P], ring)

    def fn(f):
        u = f * t[-1]
        i = min(max(bisect.bisect_right(t, u) - 1, 0), len(t) - 2)
        h = t[i + 1] - t[i]
        k = (u - t[i]) / h
        h0, h1, g0, g1 = 2 * k ** 3 - 3 * k * k + 1, 3 * k * k - 2 * k ** 3, k ** 3 - 2 * k * k + k, k ** 3 - k * k
        return tuple(h0 * getattr(P[i], c) + h1 * getattr(P[i + 1], c) + h * (g0 * m[i] + g1 * m[i + 1]) for c, m in (("X", mx), ("Y", my)))
    return of(fn, max(N, 60 * len(P)), P[0].Z, "points", P[:-1] if ring else P)


def pulled(points, degree=3, ring=False):
    """A control point curve (uniform, clamped or a ring)."""
    P = [P3(p) for p in points]
    if ring and P[0].DistanceTo(P[-1]) < 1e-9:
        P.pop()
    d = min(degree, len(P) - 1)
    n = len(P)
    if ring:
        Q = P + P[:d]
        K = [float(i) for i in range(len(Q) + d + 1)]
        lo, hi = K[d], K[len(Q)]
    else:
        Q = P
        K = [0.0] * d + [float(i) for i in range(n - d + 1)] + [float(n - d)] * d
        lo, hi = 0.0, float(n - d)

    def fn(f):
        u = lo + (hi - lo) * f
        k = min(max(bisect.bisect_right(K, u) - 1, d), len(Q) - 1)
        W = [(Q[j + k - d].X, Q[j + k - d].Y) for j in range(d + 1)]
        for r in range(1, d + 1):
            for j in range(d, r - 1, -1):
                a = (u - K[j + k - d]) / (K[j + 1 + k - r] - K[j + k - d])
                W[j] = tuple((1 - a) * p + a * q for p, q in zip(W[j - 1], W[j]))
        return W[d]
    return of(fn, max(N, 40 * n), P[0].Z, "cv", P)


class Nurbs(Smooth):
    """A free curve with the points it can be edited by."""

    def __init__(self, c, *more):
        if more or not isinstance(c, Smooth):
            Smooth.__init__(self, c, *more)
        else:
            Smooth.__init__(self, c.rows, c.z, c.kind, c.data)

    def GrevillePoints(self, all_):
        if self.kind == "points":
            return [P3(p) for p in self.data]
        n = len(self.data)
        return [self.PointAtNormalizedLength(i / float(n if self.IsClosed else n - 1)) for i in range(n)]

    def SetGrevillePoints(self, pts):
        pts = list(pts)
        if len(pts) != len(self.GrevillePoints(False)):
            return False
        c = through(pts, self.IsClosed)
        Smooth.__init__(self, c.rows, c.z, c.kind, c.data)
        return True


def rounded(x0, y0, x1, y1, r, z=0.0):
    """A rectangle with round corners, counterclockwise."""
    rows = []
    for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(31):
            t = math.radians(a + 3.0 * i)
            rows.append((cx + r * math.cos(t), cy + r * math.sin(t), -math.sin(t), math.cos(t)))
    return Smooth(rows + [rows[0]], z)


class PolyCurve(object):
    """Rhino's: pieces put one after the other. What comes out is a Smooth."""

    def __new__(cls, *a):
        c = Smooth([(0, 0, 1, 0), (1, 0, 1, 0)])
        c.rows, c.s, c.kinks, c.empty = [], [], [], True
        c.Append = types.MethodType(_append, c)
        return c


def _append(self, piece):
    c = piece if isinstance(piece, Smooth) else arc_curve(piece) if isinstance(piece, Arc) else None
    if c is None:
        a, b = (piece.PointAtStart, piece.PointAtEnd) if hasattr(piece, "PointAtStart") else (piece.From, piece.To)
        u, v = _unit(b.X - a.X, b.Y - a.Y)
        c = Smooth([(a.X, a.Y, u, v), (b.X, b.Y, u, v)], a.Z)
    rows = list(self.rows)
    more = list(c.rows)
    if rows and abs(rows[-1][2] * more[0][2] + rows[-1][3] * more[0][3] - 1) < 1e-6:
        more = more[1:]
    keep, segs = self.Append, (self.data or []) + [c]
    Smooth.__init__(self, rows + more, c.z, "poly", segs)
    self.Append = keep
    return True


def _rotation(a, axis, p):
    c, s = math.cos(a), math.sin(a)
    return G.Transform([[c, -s, 0, p.X - c * p.X + s * p.Y], [s, c, 0, p.Y - s * p.X - c * p.Y], [0, 0, 1, 0], [0, 0, 0, 1]])


def _line(a, b):
    return types.SimpleNamespace(From=P3(a), To=P3(b), Length=a.DistanceTo(b), PointAtStart=P3(a), PointAtEnd=P3(b))


def _join(real):
    def join(cs, tol=1e-6):
        """Smooth pieces stay smooth when they are joined to each other or to lines."""
        cs = [c for c in cs]
        if not any(isinstance(c, Smooth) for c in cs):
            return real(cs, tol)
        rows = lambda c: list(c.rows) if isinstance(c, Smooth) else [r for a, b in zip(c.P, c.P[1:]) if a.DistanceTo(b) > 1e-12
                                                                     for u in [_unit(b.X - a.X, b.Y - a.Y)] for r in ((a.X, a.Y) + u, (b.X, b.Y) + u)]
        back = lambda q: [(x, y, -u, -v) for x, y, u, v in q[::-1]]
        near = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1]) <= max(tol, 1e-6)
        left, z, out = [rows(c) for c in cs if c is not None], cs[0].PointAtStart.Z, []
        while left:
            cur = left.pop(0)
            more = True
            while more:
                more = False
                for i, q in enumerate(left):
                    for r in (q, back(q)):
                        if near(cur[-1], r[0]):
                            cur = cur + r
                        elif near(cur[0], r[-1]):
                            cur = r + cur
                        else:
                            continue
                        left.pop(i)
                        more = True
                        break
                    if more:
                        break
            if near(cur[0], cur[-1]):
                cur[-1] = cur[0][:2] + cur[-1][2:]
            clean = [cur[0]]
            for r in cur[1:]:
                a = clean[-1]
                if math.hypot(r[0] - a[0], r[1] - a[1]) > 1e-9:
                    clean.append(r)
                elif r[2] * a[2] + r[3] * a[3] < 1 - 1e-6:
                    clean.append(a[:2] + r[2:])
            out.append(Smooth(clean, z))
        return out
    return join


def _flat(c, plane):
    c = c.DuplicateCurve()
    if isinstance(c, Smooth):
        c.z = plane.Origin.Z
        return c
    return G.PolylineCurve([P3(p.X, p.Y, plane.Origin.Z) for p in c.P])


def install():
    """Rhino's ways to make curves, in the stand-in Geometry."""
    G.Arc, G.Circle, G.Ellipse, G.PolyCurve, G.NurbsCurve = Arc, Circle, Ellipse, PolyCurve, Nurbs
    G.ArcCurve = arc_curve
    G.Transform.Scale = staticmethod(lambda p, k: G.Transform([[k, 0, 0, p.X * (1 - k)], [0, k, 0, p.Y * (1 - k)], [0, 0, 1, 0], [0, 0, 0, 1]]))
    G.Transform.Rotation = staticmethod(_rotation)
    G.Line = _line
    G.CurveKnotStyle = types.SimpleNamespace(Uniform=0, Chord=1, ChordSquareRoot=2, UniformPeriodic=3, ChordPeriodic=4, ChordSquareRootPeriodic=5)
    PL = G.PolylineCurve
    base = getattr(G, "Curve", None)
    if not isinstance(base, type) or base is PL:
        base = object

    class _Any(type):
        def __instancecheck__(cls, o):
            return isinstance(o, (PL, Smooth)) or type(o).__name__ == "Arc" and hasattr(o, "PointAt")

    old = getattr(G.Curve, "JoinCurves", None) if hasattr(G, "Curve") else None

    class Curve(object, metaclass=_Any):
        ProjectToPlane = staticmethod(_flat)
        CreateInterpolatedCurve = staticmethod(lambda pts, degree=3, knots=1: through(list(pts), knots >= 3))
        CreateControlPointCurve = staticmethod(lambda pts, degree=3: pulled(list(pts), degree))
    for k, v in dict(vars(base)).items():
        if not k.startswith("__"):
            setattr(Curve, k, v)
    if old is not None:
        Curve.JoinCurves = staticmethod(_join(old))
    G.Curve = Curve
    Nurbs.Create = staticmethod(lambda ring, degree, pts: pulled(list(pts), degree, ring))
    for name, fn in (("PointAtNormalizedLength", lambda self, f: self.PointAt(f * self.GetLength())),
                     ("DivideByCount", lambda self, n, ends: [self.GetLength() * i / n for i in range(n if self.IsClosed else n + 1)])):
        if name not in PL.__dict__:
            setattr(PL, name, fn)


def solids():
    """soliddoc's document, whose walls can also stand on a Smooth."""
    import soliddoc as sd
    got = sd.install()
    station, points = sd.station, sd._points

    def where(crv, x, y):
        if not isinstance(crv, Smooth):
            return station(crv, x, y)
        ok, s = crv.ClosestPoint(P3(x, y, 0))
        px, py, u, v = crv.at(s)
        return s, (y - py) * u - (x - px) * v

    def corners(crv):
        if not isinstance(crv, Smooth):
            return points(crv)
        pl = crv.ToPolyline(0.0, math.radians(2))
        pts = list(pl.P)
        return pts[:-1] if pts[0].DistanceTo(pts[-1]) < 1e-9 else pts
    prism = sd.prism

    def clean(loops, v):
        """Regions cut at a curve can hold the same point twice."""
        out = []
        for lp in loops:
            keep = [p for i, p in enumerate(lp) if p.DistanceTo(lp[i - 1]) > 1e-9]
            if len(keep) > 2:
                out.append(keep)
        return prism(out or loops, v)
    sd.station, sd._points, sd.prism = where, corners, clean
    install()
    G.Intersect.Intersection.CurvePlane = _curve_plane(G.Intersect.Intersection.CurvePlane)
    return got


def _curve_plane(real):
    def cut(crv, plane, tol):
        if not isinstance(crv, Smooth):
            return real(crv, plane, tol)
        n, o = plane.ZAxis if plane.YAxis is None else plane.XAxis, plane.Origin
        f = lambda x, y: (x - o.X) * n.X + (y - o.Y) * n.Y
        out = []
        for i, (a, b) in enumerate(zip(crv.rows, crv.rows[1:])):
            fa, fb = f(*a[:2]), f(*b[:2])
            if fa == 0 or fa * fb < 0:
                s = crv.s[i] + (crv.s[i + 1] - crv.s[i]) * (fa / (fa - fb) if fa != fb else 0.0)
                out.append(types.SimpleNamespace(PointA=crv.PointAt(s), ParameterA=s))
        return out
    return cut
