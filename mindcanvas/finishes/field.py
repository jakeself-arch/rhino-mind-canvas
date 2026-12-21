"""A wall face with holes -> one light, closed mesh of a siding pattern. Pure Python, inches.

    Path     the plan line of a face, left to right as you look at it: points, the outward vector at
             each point (at a corner: along the miter) and what each point is (end | corner | smooth)
    Run      the part of a path between two corners; world(u, y) maps face coordinates to plan
    Region   what a pattern covers on a run: u0..u1, from z0 up to `top`, minus rectangular holes
    Solid    a mesh in the making: points + quads / triangles; coplanar faces share their points, so
             edges stay crisp and a board reads as one flat face

`relief` builds the pattern as a relief over a grid of cells: the grid lines are the pattern's own
breaks plus the edges of the holes. Every cell gets its front (sloped for bevel boards), its back on
the wall, and a face toward each neighbour that stands lower. Edges always meet corner to corner, so
the mesh is watertight without a single Boolean, with holes, gables and mitered corners.
"""

import math

EPS = 1e-6
Q = 4                      # grid nodes are matched to 1/10000 in.


def _unit(x, y):
    L = math.hypot(x, y)
    return (x / L, y / L)


def miter(n0, n1):
    """Outward vector at a corner between two faces with outward normals n0, n1: the point at
    depth y in front of both faces is corner + y * miter."""
    k = 1.0 + n0[0] * n1[0] + n0[1] * n1[1]
    if k < 0.05:                       # folded back on itself
        return n0
    return ((n0[0] + n1[0]) / k, (n0[1] + n1[1]) / k)


class Path(object):
    """pts: plan points, left to right seen from outside (outward = right of the direction of
    travel). closed: the last point joins the first (not repeated). smooth: indices of points
    that only facet a curve. start / end: outward vector + kind for the two ends when they are
    not free: (mx, my, "convex" | "concave" | "stop")."""

    def __init__(self, pts, closed=False, smooth=(), start=None, end=None):
        self.pts = [(float(x), float(y)) for x, y in pts]
        self.closed = closed
        n = len(self.pts)
        m = n if closed else n - 1
        self.dirs, self.normals, self.lens = [], [], []
        for i in range(m):
            a, b = self.pts[i], self.pts[(i + 1) % n]
            d = _unit(b[0] - a[0], b[1] - a[1])
            self.dirs.append(d)
            self.normals.append((d[1], -d[0]))
            self.lens.append(math.hypot(b[0] - a[0], b[1] - a[1]))
        self.smooth = set(smooth)
        self.start, self.end = start, end

    def _corner(self, i):
        """(outward vector, kind) of point i."""
        n, m = len(self.pts), len(self.dirs)
        if not self.closed and i == 0:
            return ((self.start[0], self.start[1]), self.start[2]) if self.start else (self.normals[0], "end")
        if not self.closed and i == n - 1:
            return ((self.end[0], self.end[1]), self.end[2]) if self.end else (self.normals[-1], "end")
        a, b = (i - 1) % m, i % m
        v = miter(self.normals[a], self.normals[b])
        da, db = self.dirs[a], self.dirs[b]
        turn = da[0] * db[1] - da[1] * db[0]      # left turn = the faces wrap an outside corner
        if i in self.smooth or abs(turn) < 0.02:
            return v, "smooth"
        return v, ("convex" if turn > 0 else "concave")

    def runs(self):
        """The runs between corners. A closed path without corners is one closed run."""
        n = len(self.pts)
        info = [self._corner(i) for i in range(n)]
        order = list(range(n)) if not self.closed else None
        if self.closed:
            corners = [i for i in range(n) if info[i][1] in ("convex", "concave")]
            first = corners[0] if corners else 0
            order = [(first + k) % n for k in range(n + 1)]
        out, cur = [], [order[0]]
        for i in order[1:]:
            cur.append(i)
            if info[i][1] != "smooth" and i != order[-1]:
                out.append(cur)
                cur = [i]
        out.append(cur)
        return [Run([self.pts[i] for i in c], [info[i][0] for i in c],
                    "smooth" if info[c[0]][1] == "smooth" else info[c[0]][1],
                    "smooth" if info[c[-1]][1] == "smooth" else info[c[-1]][1], k)
                for k, c in enumerate(out)]


class Run(object):
    """A stretch of face between two corners. u = 0 at its left end. `left` / `right`: what the
    ends are: end (free) | convex | concave (corners) | stop (against another wall) | smooth (a
    closed curve's seam)."""

    def __init__(self, pts, outs, left="end", right="end", index=0):
        self.pts, self.outs = pts, outs
        self.left, self.right, self.index = left, right, index
        self.us = [0.0]
        self.normals = []
        for a, b in zip(pts, pts[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            self.us.append(self.us[-1] + L)
            d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            self.normals.append((d[1], -d[0]))
        self.length = self.us[-1]

    @property
    def straight(self):
        return len(self.pts) == 2

    def segment(self, u):
        for i in range(len(self.us) - 2):
            if u < self.us[i + 1] - EPS:
                return i
        return len(self.us) - 2

    def world(self, u, y=0.0):
        """Plan point at u, y in front of the face. At a point of the path the depth follows the
        miter, so what reaches a corner meets the next run exactly."""
        for i, v in enumerate(self.us):
            if abs(u - v) < 1e-4:
                (px, py), (mx, my) = self.pts[i], self.outs[i]
                return px + mx * y, py + my * y
        i = self.segment(u)
        (ax, ay), n = self.pts[i], self.normals[i]
        t = u - self.us[i]
        return ax - n[1] * t + n[0] * y, ay + n[0] * t + n[1] * y

    def project(self, x, y):
        """(u, y) of a plan point, on the nearest segment."""
        best = None
        for i, n in enumerate(self.normals):
            ax, ay = self.pts[i]
            dx, dy = x - ax, y - ay
            t = -n[1] * dx + n[0] * dy
            L = self.us[i + 1] - self.us[i]
            c = min(max(t, 0.0), L)
            d = math.hypot(t - c, n[0] * dx + n[1] * dy)
            if best is None or d < best[0] - 1e-9:
                best = (d, self.us[i] + t if (i == 0 or t > 0) else self.us[i], n[0] * dx + n[1] * dy)
        return best[1], best[2]


class Region(object):
    """u0..u1 on a run, from z0 up to the line `top` = [(u, z), ...], minus holes
    [(u0, u1, z0, z1)]."""

    def __init__(self, u0, u1, z0, top, holes=()):
        self.u0, self.u1, self.z0 = u0, u1, z0
        self.top = [(u0, top), (u1, top)] if isinstance(top, (int, float)) else _clip_top(top, u0, u1)
        self.holes = []
        for a, b, c, d in holes:
            a, b, c = max(a, u0), min(b, u1), max(c, z0)
            if b - a > 1e-3 and d - c > 1e-3:
                self.holes.append((a, b, c, d))

    @property
    def z1(self):
        return max(z for _, z in self.top)

    def top_at(self, u):
        t = self.top
        for (a, za), (b, zb) in zip(t, t[1:]):
            if u <= b + EPS:
                return za + (zb - za) * min(max((u - a) / max(b - a, EPS), 0.0), 1.0)
        return t[-1][1]

    def ok(self):
        return self.u1 - self.u0 > 0.05 and self.z1 - self.z0 > 0.05

    def columns(self):
        """[(ua, ub, [(z0, z1), ...])]: strips between hole edges and top breaks with their free
        heights; the last height may end at the top line (z1 None)."""
        us = _uniq([self.u0, self.u1] + [u for u, _ in self.top]
                   + [v for h in self.holes for v in h[:2]])
        out = []
        for a, b in zip(us, us[1:]):
            m = 0.5 * (a + b)
            z, free = self.z0, []
            for h in sorted((h for h in self.holes if h[0] < m < h[1]), key=lambda h: h[2]):
                if h[2] > z + EPS:
                    free.append((z, h[2]))
                z = max(z, h[3])
            free.append((z, None))
            out.append((a, b, free))
        return out

    def area(self):
        A = 0.0
        for a, b, free in self.columns():
            m = self.top_at(0.5 * (a + b))
            A += sum(max(0.0, min(m, d if d is not None else m) - c) for c, d in free) * (b - a)
        return A


def _clip_top(top, u0, u1):
    top = sorted(top)
    f = Region.__new__(Region)
    f.top = top
    return ([(u0, f.top_at(u0))] + [(u, z) for u, z in top if u0 + 1e-3 < u < u1 - 1e-3]
            + [(u1, f.top_at(u1))])


def _uniq(vals, tol=1e-3):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


class Solid(object):
    def __init__(self):
        self.pts = []
        self.faces = []             # quads / triangles, counter-clockwise from outside
        self._key = {}

    def point(self, key, xyz):
        i = self._key.get(key)
        if i is None:
            i = self._key[key] = len(self.pts)
            self.pts.append(xyz)
        return i

    def add(self, other):
        n = len(self.pts)
        self.pts.extend(other.pts)
        self.faces.extend([tuple(i + n for i in f) for f in other.faces])
        return self

    def triangles(self):
        for f in self.faces:
            for k in range(1, len(f) - 1):
                yield f[0], f[k], f[k + 1]

    def volume(self):
        v = 0.0
        for a, b, c in self.triangles():
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = self.pts[a], self.pts[b], self.pts[c]
            v += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
        return v / 6.0

    def open_edges(self, digits=5):
        """Edges (by position) without a partner running the other way: 0 for a closed solid."""
        seen = {}
        P = [tuple(round(c, digits) for c in p) for p in self.pts]
        for f in self.faces:
            for i in range(len(f)):
                a, b = P[f[i]], P[f[(i + 1) % len(f)]]
                if a != b:
                    seen[(a, b)] = seen.get((a, b), 0) + 1
        return sum(abs(n - seen.get((b, a), 0)) for (a, b), n in seen.items()) // 2


def relief(run, region, pieces, across="z", back=0.0, solid=None, tag=None):
    """The pattern over a region as a closed relief.

    pieces: [(s0, s1, y0, y1)] (patterns.pieces) along `across`: "z" for horizontal boards, "u" for
    vertical ones. back: depth of the back face."""
    S = solid if solid is not None else Solid()
    if not region.ok() or not pieces:
        return S
    zmax = region.z1
    cuts = [p[0] for p in pieces] + [pieces[-1][1]]
    hu = [v for h in region.holes for v in h[:2]] + [u for u, _ in region.top]
    hu += [u for u in run.us if region.u0 < u < region.u1]
    hz = [v for h in region.holes for v in h[2:] if v < zmax]
    if across == "z":
        us, zs = _uniq([region.u0, region.u1] + hu), _uniq([region.z0, zmax] + hz + cuts)
    else:
        us, zs = _uniq([region.u0, region.u1] + hu + cuts), _uniq([region.z0, zmax] + hz)
    us = [u for u in us if region.u0 - EPS <= u <= region.u1 + EPS]
    zs = [z for z in zs if region.z0 - EPS <= z <= zmax + EPS]
    line = zs if across == "z" else us
    # which piece each strip belongs to, and its depth at both edges
    depth, k = [], 0
    for a, b in zip(line, line[1:]):
        m = 0.5 * (a + b)
        while k < len(pieces) - 1 and m > pieces[k][1]:
            k += 1
        s0, s1, y0, y1 = pieces[k]
        if y0 is None:
            depth.append(None)
            continue
        f = lambda s: max(back, y0 + (y1 - y0) * min(max((s - s0) / max(s1 - s0, EPS), 0.0), 1.0))
        ya, yb = f(a), f(b)
        depth.append((k, ya, yb) if max(ya, yb) > back + EPS else None)
    tops = []
    for u in us:                          # a top that all but touches a grid line lies on it
        t = region.top_at(u)
        z = min(zs, key=lambda z: abs(z - t))
        tops.append(z if abs(z - t) < 2e-3 else t)
    node = lambda u, z: (round(u, Q), round(z, Q))

    # cells: polygon (counter-clockwise seen from the front), depth at each corner
    cells, edges = [], {}
    for i in range(len(us) - 1):
        ua, ub = us[i], us[i + 1]
        um = 0.5 * (ua + ub)
        ta, tb = tops[i], tops[i + 1]
        seg = run.segment(um)
        gone = [(h[2], h[3]) for h in region.holes if h[0] < um < h[1]]
        for j in range(len(zs) - 1):
            za, zb = zs[j], zs[j + 1]
            if za >= max(ta, tb) - EPS:
                break
            zm = 0.5 * (za + zb)
            if any(c < zm < d for c, d in gone):
                continue
            dp = depth[j if across == "z" else i]
            if dp is None:
                continue
            poly = [(ua, za), (ub, za), (ub, zb), (ua, zb)]
            if zb > min(ta, tb) + EPS:
                poly = _below(poly, ua, ta, ub, tb)
                if len(poly) < 3:
                    continue
            pc, y0, y1 = dp
            if across == "z":
                ys = [y0 + (y1 - y0) * (z - za) / (zb - za) for _, z in poly]
            else:
                ys = [y0 + (y1 - y0) * (u - ua) / (ub - ua) for u, _ in poly]
            nodes = [node(u, z) for u, z in poly]
            c = (nodes, ys, (pc, seg))
            cells.append(c)
            for e in range(len(nodes)):
                f = (e + 1) % len(nodes)
                edges[(nodes[e], nodes[f])] = (ys[e], ys[f], seg)

    # every depth used at a node: side faces are split there, so they always meet edge to edge
    levels = {}
    for nodes, ys, _ in cells:
        for n, y in zip(nodes, ys):
            levels.setdefault(n, set()).add(round(y, Q))
    world = {}

    def P(face, n, y):
        y = round(y, Q)
        w = world.get((n, y))
        if w is None:
            x, yy = run.world(n[0], y)
            w = world[(n, y)] = (x, yy, n[1])
        return S.point((tag, face, n, y), w)

    for nodes, ys, key in cells:
        _face(S, [P(("f", key), n, y) for n, y in zip(nodes, ys)])
        _face(S, [P(("b", key[1]), n, back) for n in reversed(nodes)])
        for e in range(len(nodes)):
            f = (e + 1) % len(nodes)
            a, b = nodes[e], nodes[f]
            nb = edges.get((b, a))
            la, lb = (nb[1], nb[0]) if nb else (back, back)
            if ys[e] <= la + 1e-5 and ys[f] <= lb + 1e-5:
                continue
            flat = ("s", a[0] if a[0] == b[0] else None, a[1] if a[1] == b[1] else (a, b),
                    key[1], a < b)
            _ladder(S, P, flat, a, la, ys[e], b, lb, ys[f], levels)
    return S


def _below(poly, ua, ta, ub, tb):
    """Part of a cell under the top line through (ua, ta), (ub, tb)."""
    g = lambda p: ta + (tb - ta) * (p[0] - ua) / (ub - ua) - p[1]
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ga, gb = g(a), g(b)
        if ga >= -EPS:
            out.append(a)
        if (ga > EPS and gb < -EPS) or (ga < -EPS and gb > EPS):
            if a > b:                      # same arithmetic from both sides of a shared edge
                a, b, ga, gb = b, a, gb, ga
            t = ga / (ga - gb)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    clean = []
    for p in out:
        if not clean or abs(p[0] - clean[-1][0]) + abs(p[1] - clean[-1][1]) > 2e-4:
            clean.append(p)
    if len(clean) > 1 and abs(clean[0][0] - clean[-1][0]) + abs(clean[0][1] - clean[-1][1]) <= 2e-4:
        clean.pop()
    return clean


def _face(S, idx):
    out = []
    for i in idx:
        if i not in out:
            out.append(i)
    if len(out) == 3 or len(out) == 4:
        S.faces.append(tuple(out))
    elif len(out) > 4:
        for k in range(1, len(out) - 1):
            S.faces.append((out[0], out[k], out[k + 1]))


def _ladder(S, P, key, a, a0, a1, b, b0, b1, levels):
    """The side face between the edge a (depths a0..a1) and the edge b (b0..b1), split at every
    depth used at a or b."""
    rng = lambda n, lo, hi: ([round(lo, Q)] + sorted(y for y in levels.get(n, ()) if lo + 2e-4 < y < hi - 2e-4)
                             + ([round(hi, Q)] if hi - lo > 1e-5 else []))
    A, B = rng(a, a0, a1), rng(b, b0, b1)
    if len(A) == len(B):
        for i in range(len(A) - 1):
            _face(S, [P(key, a, A[i]), P(key, b, B[i]), P(key, b, B[i + 1]), P(key, a, A[i + 1])])
        return
    i = j = 0
    while i < len(A) - 1 or j < len(B) - 1:
        if j == len(B) - 1 or (i < len(A) - 1 and A[i + 1] <= B[j + 1]):
            _face(S, [P(key, a, A[i]), P(key, b, B[j]), P(key, a, A[i + 1])])
            i += 1
        else:
            _face(S, [P(key, a, A[i]), P(key, b, B[j]), P(key, b, B[j + 1])])
            j += 1


def _box(S, run, g, back, tag):
    """One whole shingle: six quads."""
    corners = {}
    for i, u in enumerate((g.u0, g.u1)):
        for j, z in enumerate((g.z0, g.z1)):
            for k, y in enumerate((back, g.y0 if j == 0 else g.y1)):
                x, yy = run.world(u, y)
                corners[(i, j, k)] = (x, yy, z)
    for f, quad in enumerate((((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)),
                              ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),
                              ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)))):
        S.faces.append(tuple(S.point((tag, f, c), corners[c]) for c in quad))


def shingled(run, region, st, origin, solid=None):
    """Shingles / shakes over a region: a thin slab behind, one closed box per shingle in front."""
    from . import patterns
    S = solid if solid is not None else Solid()
    if not region.ok():
        return S
    b = patterns.backing(st)
    relief(run, region, [(region.z0, region.z1, b, b)], solid=S, tag="slab")
    breaks = ([u for u, _ in region.top[1:-1]] + [u for u in run.us[1:-1]])
    low = min(z for _, z in region.top)
    keep = 1.1 * st["thickness"] + 0.05
    for c, row in enumerate(patterns.shingles(st, region.u0, region.u1, region.z0, region.z1, origin, run.index)):
        for n, g in enumerate(row):
            if g.u1 - g.u0 < 0.05:
                continue
            tag = (c, n)
            whole = (g.z0 >= region.z0 - EPS and g.z1 <= low + EPS
                     and not any(g.u0 < u < g.u1 for u in breaks)
                     and not any(h[0] < g.u1 and h[1] > g.u0 and h[2] < g.z1 and h[3] > g.z0 for h in region.holes))
            narrow = g.u1 - g.u0 < keep and ((run.left == "concave" and g.u0 < EPS)
                                             or (run.right == "concave" and g.u1 > run.length - EPS))
            if narrow:
                continue
            if whole:
                _box(S, run, g, b, tag)
                continue
            z0 = max(g.z0, region.z0)
            sub = Region(g.u0, g.u1, z0, [(u, min(z, g.z1)) for u, z in _capped(region, g)], region.holes)
            relief(run, sub, [(g.z0, g.z1, g.y0, g.y1)], back=b, solid=S, tag=tag)
    return S


def _capped(region, g):
    """The region's top line over one shingle, with its crossings of the shingle's own top."""
    t = _clip_top(region.top, g.u0, g.u1)
    out = [t[0]]
    for (a, za), (b, zb) in zip(t, t[1:]):
        if (za - g.z1) * (zb - g.z1) < 0:
            out.append((a + (b - a) * (g.z1 - za) / (zb - za), g.z1))
        out.append((b, zb))
    return out


def cover(run, region, st, origin=None, lod="detail"):
    """The siding of one run as a Solid. origin: where the first board starts (z for horizontal
    boards, default the region's bottom; vertical boards: u, default centered on the run).
    lod: schematic = a plain slab; design = shingles as plain courses; detail = everything."""
    from . import patterns
    if not region.ok():
        return Solid()
    T = patterns.projection(st)
    if lod == "schematic":
        return relief(run, region, [(region.z0, region.z1, T, T)])
    if st["direction"] == "vertical":
        o = origin if origin is not None else patterns.centered(st, region.u0, region.u1)
        ps = patterns.pieces(st, region.u0, region.u1, o,
                             run.left == "concave" and region.u0 < EPS,
                             run.right == "concave" and region.u1 > run.length - EPS)
        return relief(run, region, ps, "u")
    o = region.z0 if origin is None else origin
    if st["joint"] == "shingle":
        if lod == "detail":
            return shingled(run, region, st, o)
        st = dict(st, joint="lap")
    return relief(run, region, patterns.pieces(st, region.z0, region.z1, o), "z")
