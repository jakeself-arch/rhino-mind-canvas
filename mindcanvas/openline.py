"""A line of straight legs (a stair's side, a curtain wall), changed by its ends and its legs. Plan points in inches in
the order they were drawn.

    reach(pts, end, by)       the first (0) or last (-1) leg gets longer by `by`
    slide(pts, i, by)         leg i moves sideways (to its left) and its neighbors get longer or shorter"""

import math

import Rhino

from . import commit

G = Rhino.Geometry
LEAST = 6.0             # shortest leg a drag leaves (inches)
Refused = commit.Refused


def points(curve, s):
    """The corners of an open line of straight legs, else None."""
    if curve.IsClosed:
        return None
    ok, pl = curve.TryGetPolyline()
    return [(p.X / s, p.Y / s) for p in pl] if ok else None


def curve(pts, s, z):
    return G.PolylineCurve([G.Point3d(x * s, y * s, z) for x, y in pts])


def leg(pts, i):
    """(start, end, unit direction, length)."""
    a, b = pts[i], pts[i + 1]
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    return a, b, ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1e-9 else (0.0, 0.0), L


def reach(pts, end, by):
    i = 0 if end == 0 else len(pts) - 2
    a, b, u, L = leg(pts, i)
    if L + by < LEAST:
        raise Refused("It can't get that short.")
    out = list(pts)
    if end == 0:
        out[0] = (a[0] - u[0] * by, a[1] - u[1] * by)
    else:
        out[-1] = (b[0] + u[0] * by, b[1] + u[1] * by)
    return out


def slide(pts, i, by):
    a, b, u, L = leg(pts, i)
    n = (-u[1], u[0])
    out = list(pts)
    for k, p, j in ((i, a, i - 1), (i + 1, b, i + 1)):              # the corner k, on leg i and its neighbor j
        if j < 0 or j > len(pts) - 2:
            out[k] = (p[0] + n[0] * by, p[1] + n[1] * by)
            continue
        v = leg(pts, j)[2]
        across = v[0] * n[0] + v[1] * n[1]
        if abs(across) < 0.05:
            raise Refused("That leg can't move sideways: the next one runs the same way.")
        out[k] = (p[0] + v[0] * by / across, p[1] + v[1] * by / across)
    for j in range(max(i - 1, 0), min(i + 2, len(pts) - 1)):
        v, new = leg(pts, j)[2], leg(out, j)
        if v[0] * new[2][0] + v[1] * new[2][1] < 0.5 or new[3] < LEAST:
            raise Refused("It can't go that far: one of its legs would be gone.")
    return out
