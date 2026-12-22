"""What a curved line lets a wall do: whether its bends leave room for the wall's thickness, and whether it runs into itself.
Plain numbers in the unit of the curve; nothing is changed here. Straight lines and lines with corners never come here.

    rows(curve, tol)             [[Row]] the curve as close samples with directions, one list per piece without a corner
    tight(pieces, lo, hi, ...)   the tightest bend that a wall with faces from lo to hi doesn't fit round, or None
    crossing(pieces, ...)        where the line, or a face of the wall, meets itself, or None
    check(curve, lo, hi, ...)    raises geo.GeometryError with a sentence when a wall can't follow the curve

Offsets are positive to the left of the direction, which is the exterior."""

import math

from . import geo, units

LEFT_IN = 2.0           # the inner face of a bend keeps at least this radius (inches)
STEP = math.radians(4)  # an arc gets a sample every so many radians
FREE = 96               # samples on a piece of a free curve, at least
SPAN = 16               # and on each of its spans
MOST = 1200


class Row(object):
    """A place on the curve: x, y and the direction (u, v)."""
    __slots__ = ("x", "y", "u", "v")

    def __init__(self, x, y, u, v):
        self.x, self.y, self.u, self.v = x, y, u, v

    def off(self, d):
        """The place d to the left of here."""
        return self.x - self.v * d, self.y + self.u * d


class Tight(object):
    """A bend a wall can't follow. radius: of the line there; need: what this wall needs there; at: (x, y)."""

    def __init__(self, at, radius, need):
        self.at, self.radius, self.need = at, radius, need


def _segments(curve):
    try:
        out = list(curve.DuplicateSegments() or [])
    except Exception:
        out = []
    return out if len(out) > 1 else [curve]


def _count(seg, tol, free):
    """How many steps show the shape of a piece without corners."""
    if seg.IsLinear(tol):
        return 1
    ok, arc = seg.TryGetArc(tol)
    if ok and getattr(arc, "Radius", 0):
        return max(6, int(math.ceil(seg.GetLength() / arc.Radius / STEP)))
    if seg.TryGetCircle(tol)[0]:
        return int(math.ceil(2 * math.pi / STEP))
    spans = getattr(seg, "SpanCount", 1) or 1
    return min(MOST, max(free, SPAN * int(spans)))


def _between(row, piece, t0, t1, end, depth):
    """More samples where the curve turns fast: a small bend in a long line has to show as what it is."""
    if depth == 0 or abs(bend(piece[-1], end)[0]) <= 1.5 * STEP:
        return
    t = 0.5 * (t0 + t1)
    mid = row(t)
    _between(row, piece, t0, t, mid, depth - 1)
    piece.append(mid)
    _between(row, piece, t, t1, end, depth - 1)


def rows(curve, tol, free=FREE):
    """[[Row]]: the curve in order. A new list starts at every corner."""
    out = []
    for seg in _segments(curve):
        d = seg.Domain
        cuts = [d.T0] + list(geo.kink_parameters(seg)) + [d.T1]
        n = _count(seg, tol, free)
        for a, b in zip(cuts, cuts[1:]):
            m = max(1, int(math.ceil(n * (b - a) / (d.T1 - d.T0))))
            e = 1e-7 * (b - a)

            def row(t):
                p, v = seg.PointAt(t), seg.TangentAt(min(max(t, a + e), b - e))
                L = math.hypot(v.X, v.Y) or 1.0
                return Row(p.X, p.Y, v.X / L, v.Y / L)
            ts = [a + (b - a) * i / m for i in range(m + 1)]
            piece = [row(ts[0])]
            for t0, t1 in zip(ts, ts[1:]):
                last = row(t1)
                if m > 1:
                    _between(row, piece, t0, t1, last, 7)
                piece.append(last)
            if len(piece) < 2:
                continue
            last = out[-1][-1] if out else None
            if last is not None and last.u * piece[0].u + last.v * piece[0].v > 0.9998:
                out[-1].extend(piece[1:])           # it goes on without a corner
            else:
                out.append(piece)
    return out


def bend(a, b):
    """(turn to the left in radians, distance) from one row to the next."""
    return math.atan2(a.u * b.v - a.v * b.u, a.u * b.u + a.v * b.v), math.hypot(b.x - a.x, b.y - a.y)


def alike(pieces, c, s, p=(0.0, 0.0), q=(0.0, 0.0)):
    """The rows turned and made larger by the complex number c + is around p, and p then put at q."""
    k = math.hypot(c, s) or 1.0
    f = lambda r: Row(q[0] + c * (r.x - p[0]) - s * (r.y - p[1]), q[1] + s * (r.x - p[0]) + c * (r.y - p[1]),
                      (c * r.u - s * r.v) / k, (s * r.u + c * r.v) / k)
    return [[f(r) for r in piece] for piece in pieces]


def _need(k, lo, hi, left):
    """The radius the line needs where it bends with curvature k."""
    return max(hi if k > 0 else -lo, 0.0) + left


def tight(pieces, lo, hi, left):
    """The worst Tight for a wall whose faces lie lo (interior) to hi (exterior) from the line, or None. left: the radius the
    face inside the bend has to keep."""
    worst = None
    for piece in pieces:
        for a, b in zip(piece, piece[1:]):
            turn, d = bend(a, b)
            if abs(turn) < 1e-6:
                continue
            r = d / abs(2.0 * math.sin(0.5 * turn)) if d > 0 else 0.0
            need = _need(turn, lo, hi, left)
            if r < need * (1 - 1e-6) and (worst is None or r - need < worst.radius - worst.need):
                worst = Tight((0.5 * (a.x + b.x), 0.5 * (a.y + b.y)), r, need)
    return worst


def pinched(a, b, lo, hi, left):
    """True when a wall doesn't fit round the bend between two rows."""
    turn, d = bend(a, b)
    return abs(turn) >= 1e-6 and d < 2.0 * math.sin(0.5 * abs(turn)) * _need(turn, lo, hi, left) * (1 - 1e-6)


# -- running into itself ----------------------------------------------------------------------------------------------
def _meet(p, q, r, s):
    """Where the pieces pq and rs cross, or None."""
    ax, ay, bx, by = q[0] - p[0], q[1] - p[1], s[0] - r[0], s[1] - r[1]
    c = ax * by - ay * bx
    if abs(c) < 1e-18:
        return None
    ex, ey = r[0] - p[0], r[1] - p[1]
    t, w = (ex * by - ey * bx) / c, (ex * ay - ey * ax) / c
    return (p[0] + t * ax, p[1] + t * ay) if 0.0 <= t <= 1.0 and 0.0 <= w <= 1.0 else None


def _pairs(segs):
    """Pairs of pieces that lie near each other, from a grid as wide as the longest usual piece."""
    size = sorted(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q, _ in segs)
    cell = max(size[int(0.9 * (len(size) - 1))], 1e-9)
    grid, seen = {}, set()
    for i, (p, q, _) in enumerate(segs):
        n = max(1, int(math.ceil(math.hypot(q[0] - p[0], q[1] - p[1]) / cell)))
        if n > 400:                                     # one very long straight piece
            n = 400
        x0, y0, spots = p[0], p[1], set()
        for k in range(n):
            a = (x0 + (q[0] - x0) * k / n, y0 + (q[1] - y0) * k / n)
            b = (x0 + (q[0] - x0) * (k + 1) / n, y0 + (q[1] - y0) * (k + 1) / n)
            for gx in range(int(math.floor(min(a[0], b[0]) / cell)), int(math.floor(max(a[0], b[0]) / cell)) + 1):
                for gy in range(int(math.floor(min(a[1], b[1]) / cell)), int(math.floor(max(a[1], b[1]) / cell)) + 1):
                    spots.add((gx, gy))
        for g in spots:
            for j in grid.setdefault(g, []):
                if (j, i) not in seen:
                    seen.add((j, i))
                    yield j, i
            grid[g].append(i)


def crossing(pieces, lo, hi, closed, tol):
    """("line" or "wall", (x, y)) where the line crosses itself or the wall would run into itself further along; None when it
    stays clear."""
    if not pieces:
        return None
    s, at = 0.0, []                                     # the length up to every row
    for piece in pieces:
        own = [s]
        for a, b in zip(piece, piece[1:]):
            s += bend(a, b)[1]
            own.append(s)
        at.append(own)
    total = s
    if total <= 0:
        return None
    gap = lambda a, b: min(abs(a - b), total - abs(a - b)) if closed else abs(a - b)
    centre = [((a.x, a.y), (b.x, b.y), 0.5 * (own[i] + own[i + 1])) for piece, own in zip(pieces, at)
              for i, (a, b) in enumerate(zip(piece, piece[1:])) if own[i + 1] - own[i] > 1e-9]
    step = [own[i + 1] - own[i] for own in at for i in range(len(own) - 1) if own[i + 1] - own[i] > 1e-9]
    for i, j in _pairs(centre):
        if j - i <= 1 or closed and i == 0 and j == len(centre) - 1:
            continue
        x = _meet(*(centre[i][:2] + centre[j][:2]))
        if x is not None and gap(centre[i][2], centre[j][2]) > 0.5 * (step[i] + step[j]) + tol:
            return "line", x
    T = hi - lo
    near = 4.0 * T                                      # closer along the line than this it is the same bend or corner
    faces = []
    for d in (lo, hi):
        for piece, own in zip(pieces, at):
            for i, (a, b) in enumerate(zip(piece, piece[1:])):
                p, q = a.off(d), b.off(d)
                if math.hypot(q[0] - p[0], q[1] - p[1]) > 1e-9:
                    faces.append((p, q, 0.5 * (own[i] + own[i + 1])))
    if not closed:
        faces += [(r.off(lo), r.off(hi), k) for r, k in ((pieces[0][0], 0.0), (pieces[-1][-1], total))]
    for i, j in _pairs(faces):
        a, b = faces[i], faces[j]
        half = 0.5 * (math.hypot(a[1][0] - a[0][0], a[1][1] - a[0][1]) + math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1]))
        if gap(a[2], b[2]) > near + half:
            x = _meet(a[0], a[1], b[0], b[1])
            if x is not None:
                return "wall", x
    return None


# -- in words ---------------------------------------------------------------------------------------------------------
def say_tight(t, s):
    """Why a bend doesn't work. s: model units in an inch."""
    show = lambda v, up: units.format_inches((math.ceil if up else math.floor)(v / s * 4.0 - (1e-6 if up else -1e-6)) / 4.0)
    if t.radius < 0.25 * s:
        return "the line turns back on itself, and this wall needs a radius of {} there".format(show(t.need, True))
    return "a bend with a radius of {} is too tight, this wall needs {} there".format(show(t.radius, False), show(t.need, True))


def say_crossing(what):
    return "the line crosses itself" if what == "line" else "the wall would run into itself"


def fault(pieces, lo, hi, closed, tol, s):
    """(sentence, (x, y)) when a wall with faces from lo to hi can't follow the line, else None."""
    t = tight(pieces, lo, hi, LEFT_IN * s)
    if t is not None:
        return say_tight(t, s), t.at
    x = crossing(pieces, lo, hi, closed, tol)
    return (say_crossing(x[0]), x[1]) if x is not None else None


def check(curve, lo, hi, tol, s):
    """Raises geo.GeometryError when a wall with faces from lo to hi (its direction as built) can't follow the curve."""
    got = fault(rows(curve, tol), lo, hi, curve.IsClosed, tol, s)
    if got is not None:
        raise geo.GeometryError(got[0])


def flatten(curve, z, tol):
    """The curve level at height z: what it looks like from above. None when nothing is left of it (an upright line)."""
    G = geo.G
    c = curve.DuplicateCurve()
    bb = c.GetBoundingBox(True)
    if bb.Max.Z - bb.Min.Z > tol:
        c = G.Curve.ProjectToPlane(c, geo.horizontal_plane(z))
        if c is None:
            return None
    elif abs(bb.Min.Z - z) > 1e-12:
        c.Translate(G.Vector3d(0, 0, z - bb.Min.Z))
    return c if c.GetLength() > 10 * tol else None


def plain(curve, tol):
    """The simplest curve of the same shape: a straight line and a line with corners are what every tool handles best, and an
    arc or a circle is worth keeping as one."""
    G = geo.G
    ok, pl = curve.TryGetPolyline()
    if ok:
        return curve
    if not curve.IsClosed and curve.IsLinear(tol):
        return G.PolylineCurve([curve.PointAtStart, curve.PointAtEnd])
    ok, c = curve.TryGetCircle(tol) if curve.IsClosed else (False, None)
    if ok:
        return G.ArcCurve(c)
    ok, a = (False, None) if curve.IsClosed else curve.TryGetArc(tol)
    if ok:
        return G.ArcCurve(a)
    return curve
