"""Which rooms the walls make, in plan (inches). Plain Python: tests/offline/test_rooms.py.

    plan = Plan(walls)              walls: runs.Wall with `core` = (lo, hi), the faces of the framing
    plan.at(p)                      the Region a click lands in: one room
    plan.at(p, whole=True)          everything inside the outer walls around it
    region.boundary()               corners of the floor or roof that belongs there

Wall lines are cut where they cross and run on to the line of the wall they end against, loose ends are
dropped, and what is left is walked around into closed loops. A boundary runs along the outside of the framing
on outer walls (where a floor's rim or a roof's plate sits) and down the middle of the walls between rooms.
"""

import math

from .runs import PARALLEL, SNAP, add, cross, dot, left, length, meet, mul, sub, unit

NODE = 0.5              # ends closer than this are the same corner (inches)
SMALLEST = 144.0        # square inches: smaller loops are slivers between walls


def area(pts):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def inside(pts, p):
    odd = False
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            odd = not odd
    return odd


class Region(object):
    """pts: corners, counterclockwise. runs: the wall run under each side. outer: True for each side on the
    outside of the building."""

    def __init__(self, pts, runs, outer):
        self.pts, self.runs, self.outer = pts, runs, outer
        self.area = area(pts)

    @property
    def walls(self):
        seen, out = set(), []
        for r in self.runs:
            if r.wall.id not in seen:
                seen.add(r.wall.id)
                out.append(r.wall)
        return out

    def _out(self, i):
        """How far side i moves outward from the walls' lines."""
        a, b = self.pts[i], self.pts[(i + 1) % len(self.pts)]
        r = self.runs[i]
        lo, hi = getattr(r.wall, "core", None) or (r.lo, r.hi)
        same = dot(mul(left(unit(sub(b, a))), -1.0), r.n) > 0        # the run's left is outward
        if self.outer[i]:
            return hi if same else -lo
        return 0.5 * (lo + hi) * (1.0 if same else -1.0)

    def boundary(self):
        n = len(self.pts)
        sides = []                      # [point on the line, direction, start corner]
        for i in range(n):
            a, b = self.pts[i], self.pts[(i + 1) % n]
            u = unit(sub(b, a))
            d = self._out(i)
            p = add(a, mul(left(u), -d))
            if sides and abs(cross(sides[-1][1], u)) < 1e-4 and dot(sides[-1][1], u) > 0 \
                    and abs(cross(u, sub(p, sides[-1][0]))) < 0.05:
                continue                # the same line goes on
            sides.append((p, u))
        if len(sides) > 2 and abs(cross(sides[0][1], sides[-1][1])) < 1e-4 and dot(sides[0][1], sides[-1][1]) > 0 \
                and abs(cross(sides[0][1], sub(sides[-1][0], sides[0][0]))) < 0.05:
            sides.pop(0)
        out = []
        for (p, u), (q, v) in zip(sides[-1:] + sides[:-1], sides):
            c = meet(p, u, q, v)
            if c is None:               # two thicknesses on one line: a square step
                out.append(add(p, mul(u, dot(sub(q, p), u))))
                out.append(q)
            else:
                out.append(c)
        return out

    def levels(self):
        """(base, top) of its walls in inches: the ones most of its length has."""
        tally = [{}, {}]
        for i, r in enumerate(self.runs):
            L = length(sub(self.pts[(i + 1) % len(self.pts)], self.pts[i]))
            for t, z in zip(tally, (r.wall.z0, r.wall.z1)):
                t[round(z, 2)] = t.get(round(z, 2), 0.0) + L
        return tuple(max(sorted(t), key=lambda z: t[z]) for t in tally)


def _ends(walls):
    """[(a, b, run)]: every run, its open ends taken to the line of the wall they sit on."""
    out = []
    runs = [r for w in walls for r in w.runs()]
    for r in runs:
        pts = [r.a, r.b]
        for k in (0, 1):
            if r.wall.closed or r.i != (0 if k == 0 else r.wall.count() - 1):
                continue
            best = None
            for h in runs:
                if h.wall is r.wall:
                    continue
                c = abs(cross(r.u, h.u))
                if c < PARALLEL:
                    continue
                pad = max(abs(r.lo), abs(r.hi), abs(h.lo), abs(h.hi)) / max(c, 0.2) + SNAP
                s, d = h.along(pts[k]), h.off(pts[k])
                if not (min(h.lo, 0) - SNAP <= d <= max(h.hi, 0) + SNAP) or not -pad <= s <= h.L + pad:
                    continue
                q = meet(r.a, r.u, h.a, h.u)
                if q is not None and (best is None or length(sub(q, pts[k])) < best[0]):
                    best = (length(sub(q, pts[k])), q)
            if best is not None:
                pts[k] = best[1]
        out.append((pts[0], pts[1], r))
    return out


class _Nodes(object):
    def __init__(self):
        self.pts, self.grid = [], {}

    def add(self, p):
        i, j = int(math.floor(p[0] / NODE)), int(math.floor(p[1] / NODE))
        for x in (i - 1, i, i + 1):
            for y in (j - 1, j, j + 1):
                for n in self.grid.get((x, y), ()):
                    if length(sub(self.pts[n], p)) <= NODE:
                        return n
        self.pts.append(p)
        self.grid.setdefault((i, j), []).append(len(self.pts) - 1)
        return len(self.pts) - 1


class Plan(object):
    def __init__(self, walls):
        self.rooms, self.outlines = [], []
        segs = _ends(walls)
        cuts = [[0.0, 1.0] for _ in segs]
        for i, (a, b, _) in enumerate(segs):
            u = sub(b, a)
            for j in range(i + 1, len(segs)):
                c, d, _ = segs[j]
                v = sub(d, c)
                k = cross(u, v)
                Lu, Lv = length(u), length(v)
                if min(Lu, Lv) < 1e-6:
                    continue
                if abs(k) < PARALLEL * Lu * Lv:         # along each other: cut where the other one ends
                    if abs(cross(u, sub(c, a))) > NODE * Lu:
                        continue
                    for p in (c, d):
                        cuts[i].append(dot(sub(p, a), u) / (Lu * Lu))
                    for p in (a, b):
                        cuts[j].append(dot(sub(p, c), v) / (Lv * Lv))
                    continue
                s, t = cross(sub(c, a), v) / k, cross(sub(c, a), u) / k
                if -NODE / Lu <= s <= 1 + NODE / Lu and -NODE / Lv <= t <= 1 + NODE / Lv:
                    cuts[i].append(s)
                    cuts[j].append(t)
        nodes, edges = _Nodes(), {}
        for (a, b, r), ts in zip(segs, cuts):
            u, last = sub(b, a), None
            for t in sorted(set(min(1.0, max(0.0, t)) for t in ts)):
                n = nodes.add(add(a, mul(u, t)))
                if last is not None and n != last:
                    edges.setdefault((min(n, last), max(n, last)), r)
                last = n
        self._walk(nodes.pts, edges)

    def _walk(self, pts, edges):
        near = {}
        for a, b in edges:
            near.setdefault(a, set()).add(b)
            near.setdefault(b, set()).add(a)
        loose = [n for n in near if len(near[n]) == 1]
        while loose:                                    # walls that end in the open close no room
            n = loose.pop()
            for m in list(near[n]):
                near[m].discard(n)
                near[n].discard(m)
                if len(near[m]) == 1:
                    loose.append(m)
        order = {}
        for n, ms in near.items():
            order[n] = sorted(ms, key=lambda m: math.atan2(pts[m][1] - pts[n][1], pts[m][0] - pts[n][0]))
        run = lambda a, b: edges[(min(a, b), max(a, b))]
        done, loops = set(), []
        for a in order:
            for b in order[a]:
                if (a, b) in done:
                    continue
                loop, x, y = [], a, b
                while (x, y) not in done:
                    done.add((x, y))
                    loop.append(x)
                    around = order[y]                   # turn as far left as it goes: rooms counterclockwise
                    x, y = y, around[(around.index(x) - 1) % len(around)]
                loops.append(loop)
        outer = set()
        for loop in loops:
            p = [pts[n] for n in loop]
            if area(p) < 0:
                outer.update(zip(loop, loop[1:] + loop[:1]))
        for loop in loops:
            p = [pts[n] for n in loop]
            pairs = list(zip(loop, loop[1:] + loop[:1]))
            if area(p) > SMALLEST:
                self.rooms.append(Region(p, [run(a, b) for a, b in pairs], [(b, a) in outer for a, b in pairs]))
            elif area(p) < -SMALLEST:
                p, back = p[::-1], [(b, a) for a, b in pairs][::-1]
                p = [pts[a] for a, b in back]
                self.outlines.append(Region(p, [run(a, b) for a, b in back], [True] * len(back)))

    def at(self, p, whole=False):
        hit = [r for r in (self.outlines if whole else self.rooms) if inside(r.pts, p)]
        if not hit:
            return None
        return max(hit, key=lambda r: r.area) if whole else min(hit, key=lambda r: r.area)


def stories(walls, z=0.0, step=12.0):
    """The walls grouped by the level they stand on, the level nearest to z first."""
    groups = []
    for w in sorted(walls, key=lambda w: w.z0):
        if groups and w.z0 - groups[-1][0] <= step:
            groups[-1][1].append(w)
        else:
            groups.append((w.z0, [w]))
    return [g for _, g in sorted(groups, key=lambda g: abs(g[0] - z))]
