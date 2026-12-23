"""The outline of a floor or roof, edited edge by edge. Plan points in inches, no repeated last point; edge i runs from
point i to the next one and `by` is how far it moves outward.

    move_edge(pts, i, by)                  the new outline, or Refused in words
    catches(doc, lib, driver, pts, i)      [(by, text)] where the edge lines up with a wall or another outline
    update_params(doc, driver, changes, lib)     for kinds/floor.py and kinds/roof.py: {"edge": [i, inches]} reshapes"""

import math

import Rhino

from . import commit, library, meta, units

G = Rhino.Geometry
LEAST = 6.0             # shortest edge and narrowest outline a drag leaves (inches)
MAX_EDGES = 24          # an outline with more edges than this shows no edge handles: they would cover it
REACH = 24.0            # a wall this far past the end of an edge still counts as beside it
Refused = commit.Refused


def points(curve, s):
    """The corners as drawn, or None for an outline with curves in it."""
    ok, pl = curve.TryGetPolyline()
    if not ok:
        return None
    pts = [(p.X / s, p.Y / s) for p in pl]
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3:
        pts.pop()
    return pts if len(pts) >= 3 else None


def curve(pts, s, z):
    return G.PolylineCurve([G.Point3d(x * s, y * s, z) for x, y in list(pts) + [pts[0]]])


def area(pts):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def edge(pts, i):
    """(start, end, unit direction, unit normal outward, length) of an edge."""
    a, b = pts[i], pts[(i + 1) % len(pts)]
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1e-9 else (0.0, 0.0)
    k = 1.0 if area(pts) > 0 else -1.0
    return a, b, u, (u[1] * k, -u[0] * k), L


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _meet(p, u, q, v):
    t = _cross((q[0] - p[0], q[1] - p[1]), v) / _cross(u, v)
    return (p[0] + u[0] * t, p[1] + u[1] * t)


def move_edge(pts, i, by):
    """The edge moves parallel to itself and its neighbors get longer or shorter. A neighbor in line with it stays where
    it is and a step is made between them."""
    n = len(pts)
    a, b, u, out, L = edge(pts, i)
    if L < 1e-6:
        raise Refused("That edge has no length.")
    a1, b1 = (a[0] + out[0] * by, a[1] + out[1] * by), (b[0] + out[0] * by, b[1] + out[1] * by)
    _, _, up, _, _ = edge(pts, i - 1)
    _, _, un, _, _ = edge(pts, (i + 1) % n)
    start = [a, a1] if abs(_cross(up, u)) < 0.02 else [_meet(a, up, a1, u)]
    end = [b1, b] if abs(_cross(un, u)) < 0.02 else [_meet(b, un, a1, u)]
    new = []
    for k in range(n):
        if k == i:
            new += start
        elif k == (i + 1) % n:
            new += end
        else:
            new.append(pts[k])
    if (i + 1) % n == 0:                                     # keep the drawing order: the last edge ends at point 0
        new = end[-1:] + new[len(end):] + end[:-1]
    # the neighbors keep running the same way; one may shrink to nothing, which takes the step out again
    if not (_runs(pts[i - 1], start[0], up) and _runs(end[-1], pts[(i + 2) % n], un) and _runs(start[-1], end[0], u)):
        raise Refused(TOO_FAR)
    _check(pts, new)
    return [p for k, p in enumerate(new) if math.hypot(p[0] - new[k - 1][0], p[1] - new[k - 1][1]) > 1e-6]


TOO_FAR = "It can't go that far: the outline would close up or cross itself."


def _runs(p, q, u):
    """True when p to q still goes along u for long enough (or not at all)."""
    d = (q[0] - p[0]) * u[0] + (q[1] - p[1]) * u[1]
    return d >= LEAST or abs(d) < 0.01


def _check(old, new):
    if area(new) * area(old) <= 0 or abs(area(new)) < LEAST * LEAST or _crosses(new):
        raise Refused(TOO_FAR)


def _crosses(pts):
    n = len(pts)
    side = lambda p, q, r: _cross((q[0] - p[0], q[1] - p[1]), (r[0] - p[0], r[1] - p[1]))
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = pts[j], pts[(j + 1) % n]
            if side(a, b, c) * side(a, b, d) <= 1e-9 and side(c, d, a) * side(c, d, b) <= 1e-9 and \
                    min(max(a[0], b[0]), max(c[0], d[0])) >= max(min(a[0], b[0]), min(c[0], d[0])) - 1e-6 and \
                    min(max(a[1], b[1]), max(c[1], d[1])) >= max(min(a[1], b[1]), min(c[1], d[1])) - 1e-6:
                return True
    return False


# -- what an edge can line up with --------------------------------------------------------------------------------------
def _beside(a, u, L, p, q):
    """Two points of a line run beside the edge."""
    t = sorted((x[0] - a[0]) * u[0] + (x[1] - a[1]) * u[1] for x in (p, q))
    return t[0] < L + REACH and t[1] > -REACH


def catches(doc, lib, driver, pts, i):
    from . import wallnet
    s = units.inch_scale(doc)
    a, b, u, out, L = edge(pts, i)
    found = []

    def line(p, q, text):
        v = (q[0] - p[0], q[1] - p[1])
        M = math.hypot(*v)
        if M > 1.0 and abs(_cross(u, v)) / M < 0.002 and _beside(a, u, L, p, q):
            found.append(((p[0] - a[0]) * out[0] + (p[1] - a[1]) * out[1], text))
    for w in wallnet.net(doc, lib):
        if w.curved:
            continue
        lo, hi = getattr(w, "core", None) or (w.lo, w.hi)
        for r in w.runs():
            for d, text in ((lo, "at the framing"), (hi, "at the framing"), (0.5 * (lo + hi), "middle of the wall")):
                line((r.a[0] + r.n[0] * d, r.a[1] + r.n[1] * d), (r.b[0] + r.n[0] * d, r.b[1] + r.n[1] * d), text)
    for kind in ("floor", "roof"):
        for o in meta.all_drivers(doc, kind):
            if o.IsDeleted or o.Id == driver.Id:
                continue
            q = points(o.Geometry, s)
            for k in range(len(q or ())):
                line(q[k], q[(k + 1) % len(q)], "in line with the " + kind)
    return found


# -- applying a change ----------------------------------------------------------------------------------------------------
def update_params(doc, driver, changes, lib=None):
    lib = lib or library.get()
    driver = doc.Objects.FindId(driver.Id)
    changes = dict(changes)
    i, by = changes.pop("edge", None) or (None, 0.0)
    new = None
    if by:
        s = units.inch_scale(doc)
        pts = points(driver.Geometry, s)
        if pts is None or not 0 <= int(i) < len(pts):
            raise Refused("This outline has no such edge.")
        new = curve(move_edge(pts, int(i), float(by)), s, driver.Geometry.PointAtStart.Z)
    return commit.commit(doc, lib, driver, commit.merged(meta.params(driver), changes), curve=new)
