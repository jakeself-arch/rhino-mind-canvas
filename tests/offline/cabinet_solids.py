"""Is a solid of mindcanvas/cabinets/shapes.py closed and right side out? (Plain Python.)"""
from collections import Counter


def _area(p):
    return 0.5 * sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))


def _crosses(lp):
    """Two edges of a loop cross."""
    n = len(lp)
    side = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            a, b, c, d = lp[i], lp[(i + 1) % n], lp[j], lp[(j + 1) % n]
            if side(a, b, c) * side(a, b, d) < -1e-9 and side(c, d, a) * side(c, d, b) < -1e-9:
                return True
    return False


def problem(s):
    """None, or what is wrong with a solid."""
    if s[0] == "box":
        x0, x1, y0, y1, z0, z1 = s[1:]
        return None if x1 - x0 > 1e-6 and y1 - y0 > 1e-6 and z1 - z0 > 1e-6 else "an empty box"
    if s[0] == "cyl":
        d = sum((a - b) ** 2 for a, b in zip(s[1], s[2]))
        return None if d > 1e-9 and s[3] > 1e-6 else "an empty cylinder"
    if s[0] == "prism":
        axis, loops, a, b = s[1:]
        if abs(b - a) < 1e-6:
            return "no thickness"
        for lp in loops:
            if len(lp) < 3 or abs(_area(lp)) < 1e-6:
                return "an empty outline"
            if _crosses(lp):
                return "an outline that crosses itself"
        return None if abs(_area(loops[0])) > sum(abs(_area(lp)) for lp in loops[1:]) else "holes bigger than the outline"
    pts, faces = s[1:]
    edges = Counter()
    vol = 0.0
    for f in faces:
        for i in range(len(f)):
            edges[(f[i - 1], f[i])] += 1
        o = pts[f[0]]
        for i in range(1, len(f) - 1):
            a, b = pts[f[i]], pts[f[i + 1]]
            vol += (o[0] * (a[1] * b[2] - a[2] * b[1]) - o[1] * (a[0] * b[2] - a[2] * b[0]) + o[2] * (a[0] * b[1] - a[1] * b[0])) / 6.0
    for (a, b), n in edges.items():
        if n != 1 or edges.get((b, a)) != 1:
            return "an open edge"
    return None if vol > 1e-6 else "inside out"
