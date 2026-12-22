"""The line a stair is drawn on, changed by its ends and its legs. Plan points in inches in the order they were drawn;
landings are distances along the line, and each one stays where it is on its own leg.

    reach(pts, end, by)       the first (0) or last (-1) leg gets longer by `by`
    slide(pts, i, by)         leg i moves sideways (to its left) and its neighbors get longer or shorter
    update_params(doc, driver, changes, lib)   for kinds/stair.py: {"reach": [end, inches]}, {"leg": [i, inches]}"""

import math

import Rhino

from .. import commit, library, meta, units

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
        raise Refused("The stair can't get that short.")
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
            raise Refused("It can't go that far: a leg of the stair would be gone.")
    return out


def _starts(pts):
    out = [0.0]
    for i in range(len(pts) - 1):
        out.append(out[-1] + leg(pts, i)[3])
    return out


def landings(old, new, at):
    """Distances along the old line -> along the new one."""
    a, b = _starts(old), _starts(new)
    out = []
    for q in at:
        k = 0
        while k < len(old) - 2 and q > a[k + 1]:
            k += 1
        u = leg(old, k)[2]
        d = q - a[k]
        p = (old[k][0] + u[0] * d - new[k][0], old[k][1] + u[1] * d - new[k][1])      # the same spot beside the new leg
        v = leg(new, k)[2]
        out.append(round(min(max(b[k] + p[0] * v[0] + p[1] * v[1], b[k]), b[k + 1]), 4))
    return out


def changed(curve_, params, changes, s):
    """(curve or None, params) with the changes made."""
    changes = dict(changes)
    end, side = changes.pop("reach", None), changes.pop("leg", None)
    params = commit.merged(params, changes)
    if end is None and side is None:
        return None, params
    pts = points(curve_, s)
    if pts is None:
        raise Refused("Only a stair on straight lines can be stretched like that.")
    new = reach(pts, int(end[0]), float(end[1])) if end is not None else pts
    if side is not None:
        if not 0 <= int(side[0]) < len(new) - 1:
            raise Refused("The stair has no leg {}.".format(side[0]))
        new = slide(new, int(side[0]), float(side[1]))
    if params.get("landings"):
        params["landings"] = landings(pts, new, [units.parse_length(q) for q in params["landings"]])
    return curve(new, s, curve_.PointAtStart.Z), params


def update_params(doc, driver, changes, lib=None):
    driver = doc.Objects.FindId(driver.Id)
    crv, params = changed(driver.Geometry, meta.params(driver), changes, units.inch_scale(doc))
    return commit.commit(doc, lib or library.get(), driver, params, curve=crv)
