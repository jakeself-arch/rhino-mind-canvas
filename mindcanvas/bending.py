"""Curved walls changed by hand: the places on a curve that can be dragged and what each one does to it, and a curve carried
along when an end of it has to go somewhere else.

    dots(curve, tol)                 [(label, point)] on the curve
    pulled(curve, tol, k, p, step)   the curve with dot k at p (a point in the model). ValueError, in words, when it can't be
    carried(curve, a, b)             the same shape with its ends at a and b
    slid(curve, v)                   the curve moved by v

What a dot does: an arc's ends keep its bend and its middle makes it rounder; a circle's change its radius, an ellipse's one of
its two sizes. A line with arcs in it moves point by point, a rectangle with round corners side by side. Any other curve goes
through its edit points (Rhino's EditPtOn)."""

import math

from . import geo

G = geo.G
MOST = 40               # a curve with more edit points than this is left to Rhino's own


def _flat(v):
    return G.Vector3d(v.X, v.Y, 0.0)


def slid(curve, v):
    c = curve.DuplicateCurve()
    c.Translate(_flat(v))
    return c


def _ring(curve, tol):
    """(center, x axis, y axis, half sizes) of a circle or an ellipse, else None."""
    ok, c = curve.TryGetCircle(tol)
    if ok:
        return c.Center, G.Vector3d(1, 0, 0), G.Vector3d(0, 1, 0), c.Radius, c.Radius, True
    ok, e = curve.TryGetEllipse(tol)
    if ok:
        return e.Plane.Origin, _flat(e.Plane.XAxis), _flat(e.Plane.YAxis), e.Radius1, e.Radius2, False
    return None


def _pieces(curve, tol):
    """The straight pieces and arcs of a line that has nothing else, else None."""
    segs = list(curve.DuplicateSegments() or [])
    if len(segs) < 2 or len(segs) > MOST or not all(g.IsLinear(tol) or g.TryGetArc(tol)[0] for g in segs):
        return None
    return segs


def _round_box(curve, segs, tol):
    """True for a closed line whose straight sides are square to each other with an arc between them, all without corners."""
    if not curve.IsClosed or len(segs) != 8 or list(geo.kink_parameters(curve)):
        return False
    sides = [g for g in segs if g.IsLinear(tol)]
    kinds = [g.IsLinear(tol) for g in segs]
    if len(sides) != 4 or any(a == b for a, b in zip(kinds, kinds[1:])):
        return False
    t = [g.TangentAtStart for g in sides]
    return all(abs(a * b) < 1e-6 for a, b in zip(t, t[1:]))


def _free(curve):
    n = curve.ToNurbsCurve()
    if n is None:
        return None, []
    pts = list(n.GrevillePoints(False) or [])
    return n, pts


def kind(curve, tol):
    """arc | ring | box | path | free | None"""
    if curve.IsClosed:
        if _ring(curve, tol):
            return "ring"
    elif curve.TryGetArc(tol)[0]:
        return "arc"
    segs = _pieces(curve, tol)
    if segs:
        return "box" if _round_box(curve, segs, tol) else "path"
    return "free" if 2 <= len(_free(curve)[1]) <= MOST else None


def dots(curve, tol):
    k = kind(curve, tol)
    if k == "arc":
        return [("End", curve.PointAtStart), ("Bend", curve.PointAtNormalizedLength(0.5)), ("End", curve.PointAtEnd)]
    if k == "ring":
        c, x, y, a, b, round_ = _ring(curve, tol)
        name = "Radius" if round_ else "Size"
        return [(name, c + x * a), (name, c + y * b), (name, c - x * a), (name, c - y * b)]
    if k == "box":
        return [("Side", g.PointAtNormalizedLength(0.5)) for g in _pieces(curve, tol) if g.IsLinear(tol)]
    if k == "path":
        segs = _pieces(curve, tol)
        out = [("Corner" if curve.IsClosed or i else "End", g.PointAtStart) for i, g in enumerate(segs)]
        return out + ([] if curve.IsClosed else [("End", segs[-1].PointAtEnd)])
    if k == "free":
        pts = _free(curve)[1]
        n = len(pts)
        return [("End" if not curve.IsClosed and i in (0, n - 1) else "Point", p) for i, p in enumerate(pts)]
    return []


def ends(curve, k, n):
    """Which end of an open curve its dot k of n is: 0, -1 or None."""
    return None if curve.IsClosed else 0 if k == 0 else -1 if k == n - 1 else None


def carried(curve, a, b):
    """The same shape with its ends at a and b: turned, and larger or smaller all over."""
    p, q = curve.PointAtStart, curve.PointAtEnd
    ux, uy, vx, vy = q.X - p.X, q.Y - p.Y, b.X - a.X, b.Y - a.Y
    L2 = ux * ux + uy * uy
    if L2 < 1e-12 or vx * vx + vy * vy < 1e-12:
        raise ValueError("Its two ends would be in one place")
    c, s = (ux * vx + uy * vy) / L2, (ux * vy - uy * vx) / L2         # scale times cos and sin of the turn
    out = curve.DuplicateCurve()
    k = math.hypot(c, s)
    if abs(k - 1.0) > 1e-12:
        out.Transform(G.Transform.Scale(p, k))
    turn = math.atan2(s, c)
    if abs(turn) > 1e-12:
        out.Transform(G.Transform.Rotation(turn, G.Vector3d.ZAxis, p))
    out.Translate(G.Vector3d(a.X - p.X, a.Y - p.Y, 0.0))
    return out


def _arc(a, m, b):
    arc = G.Arc(a, m, b)
    if not arc.IsValid:
        raise ValueError("An arc needs a bend")
    return G.ArcCurve(arc)


def _joined(segs):
    out = G.PolyCurve()
    for g in segs:
        out.Append(g)
    return out


def _straight(a, b):
    return G.LineCurve(a, b)


def pulled(curve, tol, k, p, step=0.0):
    """step: sizes and distances come in whole steps of this."""
    r = lambda v: round(v / step) * step if step > 0 else v
    what = kind(curve, tol)
    if what == "arc":
        a, m, b = curve.PointAtStart, curve.PointAtNormalizedLength(0.5), curve.PointAtEnd
        if k != 1:
            return carried(curve, p if k == 0 else a, p if k == 2 else b)
        c = a + (b - a) * 0.5
        side = m - c
        side.Unitize()
        rise = r((p - c) * side)
        return _arc(a, c + side * rise, b)
    if what == "ring":
        c, x, y, a, b, round_ = _ring(curve, tol)
        d = p - c
        if round_:
            size = r(math.hypot(d.X, d.Y))
            if size <= tol * 10:
                raise ValueError("A circle needs a radius")
            return G.ArcCurve(G.Circle(G.Plane(c, G.Vector3d.ZAxis), size))
        size = r(abs(d * (x if k % 2 == 0 else y)))
        if size <= tol * 10:
            raise ValueError("It has no width like this")
        a, b = (size, b) if k % 2 == 0 else (a, size)
        return G.Ellipse(G.Plane(c, x, y), a, b).ToNurbsCurve()
    if what == "box":
        return _side(curve, _pieces(curve, tol), tol, k, p, r)
    if what == "path":
        segs = _pieces(curve, tol)
        n = len(segs)
        ring = curve.IsClosed
        for i, at_end in ((k - 1, True), (k, False)):
            if ring:
                i %= n
            elif not 0 <= i < n:
                continue
            g = segs[i]
            a, b = (g.PointAtStart, p) if at_end else (p, g.PointAtEnd)
            segs[i] = _straight(a, b) if g.IsLinear(tol) else carried(g, a, b)
        return _joined(segs)
    if what == "free":
        n, pts = _free(curve)
        pts[k] = G.Point3d(p.X, p.Y, pts[k].Z)
        if not n.SetGrevillePoints(pts):
            raise ValueError("Rhino can't bend the curve like this")
        return n
    raise ValueError("This curve has no points to drag")


def _side(curve, segs, tol, k, p, r):
    """One side of a rectangle with round corners moves; its corners go along and the sides next to it get longer or shorter."""
    at = [i for i, g in enumerate(segs) if g.IsLinear(tol)][k]
    g, n = segs[at], len(segs)
    t = g.TangentAtStart
    out = G.Vector3d(-t.Y, t.X, 0.0)
    mid = g.PointAtNormalizedLength(0.5)
    v = out * r((p - mid) * out)
    before, after = segs[at - 2], segs[(at + 2) % n]
    a, b = before.PointAtStart, after.PointAtEnd
    if (before.PointAtEnd + v - a) * before.TangentAtStart <= tol * 10 or (b - (after.PointAtStart + v)) * after.TangentAtStart <= tol * 10:
        raise ValueError("Its round corners leave no room for this")
    new = list(segs)
    for i in (at - 1, at, (at + 1) % n):
        new[i] = slid(segs[i], v)
    new[at - 2] = _straight(a, before.PointAtEnd + v)
    new[(at + 2) % n] = _straight(after.PointAtStart + v, b)
    return _joined(new)
