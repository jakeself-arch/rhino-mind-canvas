"""Where a click belongs while something is drawn: on a wall's corner, end or face, on a point picked before, or in line
with one of them. Pure Python in INCHES (no Rhino): tests/offline/test_snaps.py drives all of it. cmd/snapping.py feeds it
the mouse and Rhino's settings.

    index = Index(walls)            the walls (runs.Wall) as spots and lines, in cells, so a big model costs no more
    Track(p, dirs, label)           lines in `dirs` through p: what "in line with" means
    solve(index, View(...), ...)    -> Snap or None

A Snap is `sharp` when it is one place (a corner, a crossing) and not sharp when it only lies on a line. Everything
within reach is compared by its distance in pixels, so it feels the same at every zoom.
"""

import math

from .runs import Refused, add, cross, dot, length, meet, mul, outline, sub, unit

CELL = 48.0
SAME = 1e-3                     # inches: the same place
STEEP = math.sin(math.radians(8))       # lines closer to parallel than this don't cross usefully
FARTHEST = 240.0                # zoomed far out, a few pixels are a whole house: only look this far around the mouse
MOST = 8                        # lines near the mouse that are crossed with each other
BIAS = {"picked": -3.0, "corner": 0.0, "end": 0.0, "cross": 1.0, "square": 2.0, "mid": 2.0}


class Spot(object):
    """One place on a wall. dirs: the directions of the wall there."""

    def __init__(self, p, kind, label, dirs=()):
        self.p, self.kind, self.label, self.dirs = p, kind, label, tuple(dirs)


class Edge(object):
    """A straight line of a wall in plan: a face, or the line it was drawn on."""

    def __init__(self, a, b, label, wall):
        self.a, self.b, self.label, self.wall = a, b, label, wall
        self.L = length(sub(b, a))
        self.u = mul(sub(b, a), 1.0 / self.L)


class Track(object):
    def __init__(self, p, dirs, label="In line"):
        self.p, self.label, self.dirs = p, label, []
        for d in dirs:
            if not any(abs(cross(d, e)) < 2e-3 for e in self.dirs):
                self.dirs.append(d)


class Snap(object):
    """p: the place; kind: corner, end, mid, picked, cross, square, face, track; guides: [(from, to)] to show why."""

    def __init__(self, p, kind, label, px, guides=(), spot=None):
        self.p, self.kind, self.label, self.px, self.guides, self.spot = p, kind, label, px, list(guides), spot

    @property
    def sharp(self):
        return self.kind not in ("face", "track")

    def __repr__(self):
        return "Snap({}, {:.3f}, {:.3f})".format(self.kind, *self.p)


class View(object):
    """What the mouse sees. at: the point under it; px(p): pixels from there to p; inches: a radius that surely holds
    everything within reach; reach: pixels."""

    def __init__(self, at, px, inches, reach):
        self.at, self.px, self.inches, self.reach = at, px, min(inches, FARTHEST), reach


# -- the walls --------------------------------------------------------------------------------------------
def _cells(a, b):
    """The cells a line runs through (and now and then one beside it)."""
    n = max(1, int(math.ceil(length(sub(b, a)) / (0.5 * CELL))))
    out = set()
    for i in range(n + 1):
        x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
        out.add((int(math.floor(x / CELL)), int(math.floor(y / CELL))))
    return out


class _Grid(object):
    def __init__(self):
        self.d = {}

    def put(self, cells, item):
        for c in cells:
            self.d.setdefault(c, []).append(item)

    def near(self, p, r):
        r += 0.5 * CELL                         # _cells may skip a corner of a cell
        x0, x1 = int(math.floor((p[0] - r) / CELL)), int(math.floor((p[0] + r) / CELL))
        y0, y1 = int(math.floor((p[1] - r) / CELL)), int(math.floor((p[1] + r) / CELL))
        if (x1 - x0 + 1) * (y1 - y0 + 1) > len(self.d):
            hit = [v for (x, y), v in self.d.items() if x0 <= x <= x1 and y0 <= y <= y1]
        else:
            hit = [self.d[(x, y)] for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if (x, y) in self.d]
        seen, out = set(), []
        for v in hit:
            for i in v:
                if id(i) not in seen:
                    seen.add(id(i))
                    out.append(i)
        return out


class Index(object):
    def __init__(self, walls=()):
        self.spots, self.edges, self.runs = _Grid(), _Grid(), _Grid()
        self.walls = 0
        ends = []
        for w in walls:
            try:
                ends += self._add(w)
                self.walls += 1
            except (Refused, ZeroDivisionError):        # a wall with a piece of no length
                continue
        for w, p, run in ends:
            self._joint(w, p, run)

    def _spot(self, p, kind, label, dirs=()):
        self.spots.put(_cells(p, p), Spot(p, kind, label, dirs))

    def _add(self, w):
        runs = w.runs()
        if not runs:
            return []
        faces = [w.pts, w.pts, w.pts] if w.curved else outline(w.pts, w.lo, w.hi)
        lines = [(faces[0], "Wall face"), (faces[1], "Wall face")]
        if w.lo < -SAME and w.hi > SAME:
            lines.append((w.pts, "Wall line"))
        elif min(abs(w.lo), abs(w.hi)) > SAME:          # drawn beside the wall: still a line to join
            lines.append((w.pts, "Wall line"))
        first, last = runs[0], runs[-1]
        if w.curved:                                    # its points only come close to the curve, so only its ends count
            if not w.closed:
                for r, p in ((first, w.pts[0]), (last, w.pts[-1])):
                    for d in sorted(set((w.lo, w.hi, 0.0))):
                        self._spot(add(p, mul(r.n, d)), "end", "End", (r.u, r.n))
            return []
        for pts, label in lines:
            n = len(pts) - 1
            for i, p in enumerate(pts[:n] if w.closed else pts):
                near = [unit(sub(b, a)) for a, b in zip(pts, pts[1:]) if length(sub(b, a)) > SAME and p in (a, b)]
                bend = w.closed or 0 < i < n
                self._spot(p, "corner" if bend else "end", "Corner" if bend else "End", near + [(-u[1], u[0]) for u in near])
            for a, b in zip(pts, pts[1:]):
                if length(sub(b, a)) > SAME:
                    e = Edge(a, b, label, w)
                    self.edges.put(_cells(a, b), e)
                    if label == "Wall face":
                        self._spot(mul(add(a, b), 0.5), "mid", "Middle", (e.u, (-e.u[1], e.u[0])))
        for r in runs:
            self.runs.put(_cells(r.a, r.b), r)
        if w.closed:
            return []
        for a, b in faces[2:4]:                         # the wall's two short ends
            if length(sub(b, a)) > SAME:
                self.edges.put(_cells(a, b), Edge(a, b, "Wall end", w))
        return [(w, w.pts[0], first), (w, w.pts[-1], last)]

    def _joint(self, w, p, r):
        """Where this end meets other walls, their faces cross at places neither wall has by itself."""
        for h in self.runs.near(p, 2 * CELL):
            if h.wall is w or abs(cross(r.u, h.u)) < STEEP:
                continue
            pad = w.thickness + h.wall.thickness + 1.0
            if not (min(h.lo, 0.0) - w.thickness - 1.0 <= h.off(p) <= max(h.hi, 0.0) + w.thickness + 1.0 and -pad <= h.along(p) <= h.L + pad):
                continue
            for d in (r.lo, r.hi):
                for e in (h.lo, h.hi):
                    q = meet(add(r.a, mul(r.n, d)), r.u, add(h.a, mul(h.n, e)), h.u)
                    if q is not None and length(sub(q, p)) <= 2 * pad:
                        self._spot(q, "corner", "Corner", (r.u, r.n, h.u, h.n))

    def inside(self, p, more=3.0):
        """True on a wall, or within `more` of it: what Rhino finds there are studs, boards and bricks."""
        for r in self.runs.near(p, 2 * CELL):
            if r.lo - more <= r.off(p) <= r.hi + more and -r.wall.thickness - more <= r.along(p) <= r.L + r.wall.thickness + more:
                return True
        return False


# -- the best place ----------------------------------------------------------------------------------------
class _Line(object):
    """A line near the mouse. seg: length of an edge that ends, or None."""

    def __init__(self, p, u, label, px, foot, seg=None, source=None):
        self.p, self.u, self.label, self.px, self.foot, self.seg, self.source = p, u, label, px, foot, seg, source


def _edges(index, view):
    out = []
    for e in index.edges.near(view.at, view.inches):
        s = min(e.L, max(0.0, dot(sub(view.at, e.a), e.u)))
        q = add(e.a, mul(e.u, s))
        d = view.px(q)
        if d <= view.reach:
            out.append(_Line(e.a, e.u, e.label, d, q, e.L))
    return sorted(out, key=lambda ln: ln.px)[:MOST]


def _tracks(tracks, view):
    out = []
    for t in tracks:
        if view.px(t.p) <= view.reach:          # right on it: every direction is "in line"
            continue
        for u in t.dirs:
            q = add(t.p, mul(u, dot(sub(view.at, t.p), u)))
            d = view.px(q)
            if d <= 0.75 * view.reach:
                out.append(_Line(t.p, u, t.label, d, q, None, t.p))
    one = {}                                    # several points in one row make one line, from the nearest of them
    for ln in out:
        k = (round(ln.foot[0], 2), round(ln.foot[1], 2), round(abs(ln.u[0]), 3), round(abs(ln.u[1]), 3))
        if k not in one or length(sub(ln.p, ln.foot)) < length(sub(one[k].p, one[k].foot)):
            one[k] = ln
    return sorted(one.values(), key=lambda ln: ln.px)[:MOST]


def _guides(lines, p):
    out = []
    for ln in lines:
        if ln.source is not None and length(sub(ln.source, p)) > SAME and (ln.source, p) not in out:
            out.append((ln.source, p))
    return out


def _cross_label(a, b):
    walls = [ln for ln in (a, b) if ln.source is None]
    return "In line" if not walls else "Crossing" if len(walls) == 2 else walls[0].label + ", in line"


def solve(index, view, picked=(), tracks=(), base=None, along=None, held=None, middles=False, square=False, walls=True):
    """The Snap for the mouse, or None.
    picked: [(point, label)] places picked before      base: the point the piece being drawn starts at
    along: a direction the piece must keep (Ortho, or locked with Tab); view.at is then already on that line
    held: a typed length it must keep                  middles / square: also middles, and square onto a wall from base
    walls: False leaves the walls out (Osnap is off)"""
    if held is not None:
        return _held(view, tracks, base, held)
    sharp, spots = [], []
    if walls:
        spots = [s for s in index.spots.near(view.at, view.inches) if s.kind != "mid" or middles]
    if along is None:
        for p, label in picked:
            d = view.px(p)
            if d <= view.reach:
                sharp.append(Snap(p, "picked", label, d))
        for s in spots:
            d = view.px(s.p)
            if d <= view.reach and (base is None or length(sub(s.p, base)) > SAME):
                sharp.append(Snap(s.p, s.kind, s.label, d, (), s))
    lines = (_edges(index, view) if walls else []) + _tracks(tracks, view)
    if along is not None:
        lines = [ln for ln in lines if abs(cross(ln.u, along)) >= STEEP]
        own = _Line(base, along, "", 0.0, view.at)
        for p, label in [(s.p, s.label) for s in spots] + list(picked):     # level with a corner, without leaving the line
            q = add(base, mul(along, dot(sub(p, base), along)))
            d = view.px(q)
            if view.px(p) <= view.reach and d <= view.reach and length(sub(q, base)) > SAME:
                on = length(sub(q, p)) <= SAME
                sharp.append(Snap(q, "corner" if on else "cross", label if on else "In line", d, () if on else [(p, q)]))
        pairs = [(own, ln) for ln in lines]
    else:
        pairs = [(a, b) for i, a in enumerate(lines) for b in lines[i + 1:]]
    for a, b in pairs:
        if abs(cross(a.u, b.u)) < STEEP:
            continue
        q = meet(a.p, a.u, b.p, b.u)
        if q is None or (base is not None and length(sub(q, base)) <= SAME):
            continue
        d = view.px(q)
        if d > view.reach or any(ln.seg is not None and not -SAME <= dot(sub(q, ln.p), ln.u) <= ln.seg + SAME for ln in (a, b)):
            continue
        sharp.append(Snap(q, "cross", b.label if along is not None else _cross_label(a, b), d, _guides((a, b), q)))
    if square and base is not None and along is None:
        for ln in lines:
            s = dot(sub(base, ln.p), ln.u)
            if ln.seg is None or not 0.0 <= s <= ln.seg:
                continue
            q = add(ln.p, mul(ln.u, s))
            if view.px(q) <= view.reach and length(sub(q, base)) > SAME:
                sharp.append(Snap(q, "square", "Square to the wall", view.px(q)))
    if sharp:
        return min(sharp, key=lambda s: s.px + BIAS[s.kind])
    if along is not None or not lines:
        return None
    ln = min(lines, key=lambda ln: ln.px)
    if base is not None and length(sub(ln.foot, base)) <= SAME:
        return None
    return Snap(ln.foot, "face" if ln.source is None else "track", ln.label, ln.px, _guides((ln,), ln.foot))


def _held(view, tracks, base, held):
    """A typed length stays exactly that long: only its direction may go straight."""
    best = None
    for t in tracks:
        if base is None or length(sub(t.p, base)) > SAME:
            continue
        for u in t.dirs:
            q = add(base, mul(u, held if dot(sub(view.at, base), u) >= 0 else -held))
            d = view.px(q)
            if d <= view.reach and (best is None or d < best.px):
                best = Snap(q, "track", "In line", d, [(base, q)])
    return best
