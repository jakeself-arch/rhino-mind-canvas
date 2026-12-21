"""Trim members: a profile carried between two ends. Pure Python, inches.

A profile is one closed outline of (a, y) points: y = out from the wall, a = along the wall face:
up from the floor for a base, down from the ceiling for a crown, away from the opening for a casing,
away from the corner for a corner board.
"""

from .field import Solid


def area(poly):
    n = len(poly)
    return 0.5 * sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))


def triangulate(poly):
    """Index triangles of a simple polygon (either direction), by ear clipping."""
    n = len(poly)
    idx = list(range(n)) if area(poly) > 0 else list(range(n - 1, -1, -1))
    cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    out = []
    while len(idx) > 3:
        best = None
        for k in range(len(idx)):
            i, j, l = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            A, B, C = poly[i], poly[j], poly[l]
            c = cr(A, B, C)
            if c <= 1e-12:
                continue
            if any(cr(A, B, poly[m]) >= -1e-12 and cr(B, C, poly[m]) >= -1e-12 and cr(C, A, poly[m]) >= -1e-12
                   for m in idx if m not in (i, j, l) and poly[m] not in (A, B, C)):
                continue
            best = k
            break
        if best is None:                      # collinear leftovers: drop the flattest point
            best = min(range(len(idx)), key=lambda k: abs(cr(poly[idx[k - 1]], poly[idx[k]], poly[idx[(k + 1) % len(idx)]])))
        i, j, l = idx[best - 1], idx[best], idx[(best + 1) % len(idx)]
        out.append((i, j, l))
        idx.pop(best)
    out.append(tuple(idx))
    return out


def loft(profile, rings):
    """Closed solid through rings of 3D points (one point per profile point in each ring)."""
    S = Solid()
    if area(profile) < 0:                     # one direction, so sides and caps agree
        profile, rings = profile[::-1], [r[::-1] for r in rings]
    n = len(profile)
    pid = lambda key, p: S.point(key, p)
    for r in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            q = [pid((i, r, 0), rings[r][i]), pid((i, r, 1), rings[r][j]),
                 pid((i, r + 1, 1), rings[r + 1][j]), pid((i, r + 1, 0), rings[r + 1][i])]
            _keep(S, q)
    tris = triangulate(profile)
    for t in tris:
        _keep(S, [pid(("c0", i), rings[0][i]) for i in reversed(t)])
        _keep(S, [pid(("c1", i), rings[-1][i]) for i in t])
    if S.volume() < 0:
        S.faces = [tuple(reversed(f)) for f in S.faces]
    return S


def _keep(S, q):
    """Add a face without its zero-length edges."""
    pts = []
    for i in q:
        p = S.pts[i]
        if not any(max(abs(p[k] - S.pts[j][k]) for k in range(3)) < 1e-7 for j in pts):
            pts.append(i)
    if len(pts) >= 3:
        S.faces.append(tuple(pts))
