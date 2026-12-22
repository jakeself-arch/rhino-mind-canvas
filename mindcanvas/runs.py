"""Walls as straight runs in plan: what the temporary dimensions measure and how a wall moves when
one is typed. Pure Python in INCHES (no Rhino): tests/offline/test_runs.py drives all of it.

    Wall     a wall driver reduced to plan: the vertices of its polyline AS DRAWN, and its body as
             signed offsets `lo` < `hi` from that line (+ = left of the drawing direction)
    Run      one straight segment of a wall
    Dim      a temporary dimension: from the selected run to the nearest parallel run on one side
             (kind "wall"), or from a window / door edge to the next wall face along its run
             (kind "opening")

    neighbors(walls, run)               the Dims of a run
    opening_dims(walls, run, s, half)   the Dims of a window / door
    move(walls, run key, delta, locks)  every wall's new vertices when a run shifts sideways by
                                        delta: its corners slide along the walls next to it, walls
                                        ending on it stretch or shrink, locked distances carry the
                                        next wall along
    set_length(walls, id, inches)       the same for a typed length
    restation(...)                      where a window sits along the edited line, so it stays put

Every move is checked before anything is written: Refused says why, and nothing changed.
"""

import math

PARALLEL = math.sin(math.radians(0.5))
MIN_RUN = 6.0           # shortest run a move may leave
SNAP = 1.0              # how far past a wall's faces another wall's end still counts as on it
GAP = 0.5               # bodies closer than this are touching, not a room
TOL = 1e-6


class Refused(Exception):
    """A move that cannot be made; the message is shown to the user."""


# -- 2D ---------------------------------------------------------------------------------------------
def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def mul(a, k):
    return (a[0] * k, a[1] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def length(a):
    return math.hypot(a[0], a[1])


def unit(a):
    L = length(a)
    if L < TOL:
        raise Refused("That wall has a zero-length segment.")
    return (a[0] / L, a[1] / L)


def left(u):
    return (-u[1], u[0])


def meet(p, u, q, v):
    """Intersection of the lines p + s u and q + t v (None when parallel)."""
    c = cross(u, v)
    if abs(c) < PARALLEL:
        return None
    return add(p, mul(u, cross(sub(q, p), v) / c))


# -- walls and runs -----------------------------------------------------------------------------------
class Wall(object):
    """pts: vertices as drawn (a closed wall repeats the first); lo / hi: the body's faces as offsets to
    the LEFT of the drawing direction; z0 / z1: its height range; fixed: why its line cannot be edited
    (a wall mass drives it, it is curved) or None; curved: pts only approximate it, so nothing is
    measured to it; fine: closer points of a curved line, for what has to touch it."""

    fine = None

    def __init__(self, id_, pts, lo, hi, z0=0.0, z1=120.0, fixed=None, name="", curved=False):
        self.id = str(id_)
        self.pts = [(float(x), float(y)) for x, y in pts]
        self.lo, self.hi = min(lo, hi), max(lo, hi)
        self.z0, self.z1 = z0, z1
        self.fixed = fixed
        self.name = name
        self.curved = curved

    @property
    def closed(self):
        return len(self.pts) > 3 and length(sub(self.pts[0], self.pts[-1])) < 1e-3

    @property
    def thickness(self):
        return self.hi - self.lo

    def count(self):
        return len(self.pts) - 1

    def run(self, i):
        return Run(self, i)

    def runs(self):
        return [Run(self, i) for i in range(self.count())
                if length(sub(self.pts[i + 1], self.pts[i])) > TOL]

    @property
    def follows(self):
        """A curved wall that nothing else drives: its ends go along with the walls they sit on."""
        return self.curved and self.fine is not None

    def overlaps_z(self, other):
        return min(self.z1, other.z1) - max(self.z0, other.z0) > 1.0


class Run(object):
    def __init__(self, wall, i):
        self.wall, self.i = wall, i
        self.a, self.b = wall.pts[i], wall.pts[i + 1]
        self.L = length(sub(self.b, self.a))
        self.u = unit(sub(self.b, self.a))
        self.n = left(self.u)
        self.lo, self.hi = wall.lo, wall.hi

    @property
    def key(self):
        return (self.wall.id, self.i)

    @property
    def mid(self):
        return 0.5 * (self.lo + self.hi)

    def at(self, s, d=0.0):
        """The point s along the run, d to its left."""
        return add(add(self.a, mul(self.u, s)), mul(self.n, d))

    def along(self, p):
        return dot(sub(p, self.a), self.u)

    def off(self, p):
        return dot(sub(p, self.a), self.n)

    def __repr__(self):
        return "Run({}, {})".format(self.wall.id[:8], self.i)


def find(walls, id_):
    for w in walls:
        if w.id == str(id_):
            return w
    raise Refused("That wall is no longer in the model.")


# -- temporary dimensions ----------------------------------------------------------------------------
class Dim(object):
    """value: inches; p, q: its ends in plan (p on the selected wall / window); side: +1 / -1 (left /
    right of the run; for an opening toward the run's end / start); other: the run at q (its key), or
    None at a free wall end; shift: the lines' distance (what a lock holds)."""

    def __init__(self, kind, run, side, value, p, q, other=None, shift=None):
        self.kind, self.run, self.side, self.value = kind, run, side, value
        self.p, self.q, self.other, self.shift = p, q, other, shift

    @property
    def key(self):
        return (self.kind, self.run, self.side)

    def __repr__(self):
        return "Dim({} {} {:.3f})".format(self.kind, self.side, self.value)


def neighbors(walls, run, mode="faces"):
    """The nearest parallel run on each side of a run that it overlaps in plan and in height.
    mode "faces": between the facing wall faces (the room); "centers": between the walls' middles."""
    best = {}
    for w in walls:
        if w.curved or w is not run.wall and not w.overlaps_z(run.wall):
            continue
        for r in w.runs():
            if r.key == run.key or abs(cross(run.u, r.u)) > PARALLEL:
                continue
            s0, s1 = sorted((run.along(r.a), run.along(r.b)))
            o0, o1 = max(0.0, s0), min(run.L, s1)
            if o1 - o0 < 1.0:
                continue
            sm = 0.5 * (o0 + o1)
            same = dot(run.u, r.u) > 0
            d = run.off(meet(run.at(sm), run.n, r.a, r.u) or r.a)
            lo, hi = (d + r.lo, d + r.hi) if same else (d - r.hi, d - r.lo)
            if lo - run.hi > GAP:
                side, gap, f0, f1 = 1, lo - run.hi, run.hi, lo
            elif run.lo - hi > GAP:
                side, gap, f0, f1 = -1, run.lo - hi, run.lo, hi
            else:
                continue
            if side in best and best[side][0] <= gap:
                continue
            if mode == "centers":
                f0, f1 = run.mid, 0.5 * (lo + hi)
            best[side] = (gap, Dim("wall", run.key, side, abs(f1 - f0), run.at(sm, f0), run.at(sm, f1),
                                   r.key, d))
    return [best[s][1] for s in (-1, 1) if s in best]


def crossings(walls, run):
    """[(s0, s1, other run key)] where other runs meet this one: the stretch their body covers along
    the middle of this wall."""
    out = []
    base = run.at(0.0, run.mid)
    for w in walls:
        if w is not run.wall and not w.overlaps_z(run.wall):
            continue
        for r in w.runs():
            if r.key == run.key:
                continue
            c = meet(run.a, run.u, r.a, r.u)
            if c is None:
                continue
            s, t = run.along(c), r.along(c)
            reach = max(abs(run.lo), abs(run.hi)) / max(abs(cross(run.u, r.u)), 0.05) + SNAP
            mine = max(abs(r.lo), abs(r.hi)) / max(abs(cross(run.u, r.u)), 0.05) + SNAP
            if not (-reach <= t <= r.L + reach and -mine <= s <= run.L + mine):
                continue
            ss = []
            for f in (r.lo, r.hi):
                p = meet(base, run.u, r.at(0.0, f), r.u)
                ss.append(run.along(p))
            out.append((min(ss), max(ss), r.key))
    return sorted(out)


def opening_dims(walls, run, s, half):
    """Distances from a window / door (center s along the run, half its width) to the next wall face, or
    the run's free end, on each side."""
    lo, lk, hi, hk = 0.0, None, run.L, None
    for a, b, k in crossings(walls, run):
        if 0.5 * (a + b) <= s:
            if b > lo - 1e-9 or lk is None and a <= 1e-9:
                lo, lk = b, k
        elif a < hi + 1e-9 or hk is None and b >= run.L - 1e-9:
            hi, hk = a, k
    d = run.mid
    return [Dim("opening", run.key, -1, s - half - lo, run.at(s - half, d), run.at(lo, d), lk),
            Dim("opening", run.key, 1, hi - (s + half), run.at(s + half, d), run.at(hi, d), hk)]


# -- moving -------------------------------------------------------------------------------------------
class Move(object):
    """The result: pts {wall id: new vertices}, moved {run key: shift to its left} and notes. carried: walls that moved as a
    whole, their windows with them; pivot {wall id: the point of its line that moved} (pushing.py). For curved walls: ends
    {wall id: {0 or -1: where that end goes}}, slid {wall id: vector} for one that moves as it is, curves {wall id: its new
    curve, in the model}."""

    def __init__(self):
        self.pts, self.moved, self.notes = {}, {}, []
        self.carried, self.pivot = set(), {}
        self.ends, self.slid, self.curves = {}, {}, {}

    def end(self, w, e, p):
        """An end of a curved wall goes to p; the wall keeps its shape."""
        self.ends.setdefault(w.id, {})[e] = p


def _touch(end, u, body, run):
    """True when a wall end (point, its run's direction and body offsets) sits on a run."""
    c = abs(cross(u, run.u))
    if c < PARALLEL:
        return False
    s = run.along(end)
    pad = max(abs(body[0]), abs(body[1])) / max(c, 0.05) + SNAP
    return (run.lo - SNAP <= run.off(end) <= run.hi + SNAP or abs(run.off(end)) <= SNAP) and -pad <= s <= run.L + pad


def ends_on(walls, run, skip=()):
    """[(wall, 0 or -1)]: ends of open walls sitting on a run (corners and T joins)."""
    out = []
    for w in walls:
        if w.closed or w.id in skip or w is run.wall or not w.overlaps_z(run.wall):
            continue
        for e, i in ((0, 0), (-1, w.count() - 1)):
            r = w.run(i)
            if _touch(w.pts[e], r.u, (r.lo, r.hi), run):
                out.append((w, e))
    return out


def _host_at(walls, wall, end):
    """The run another wall's end sits on (the nearest line), or None."""
    r = wall.run(0 if end == 0 else wall.count() - 1)
    best = None
    for w in walls:
        if w is wall or not w.overlaps_z(wall):
            continue
        for h in w.runs():
            if _touch(wall.pts[end], r.u, (r.lo, r.hi), h):
                d = abs(h.off(wall.pts[end]))
                if best is None or d < best[0]:
                    best = (d, h)
    return best[1] if best else None


def move(walls, key, delta, locks=()):
    """Shift run `key` (wall id, segment) sideways by delta inches (+ = to the left of its drawing
    direction). locks: [(run key, run key)] whose distance must hold. Returns a Move; raises Refused."""
    out = Move()
    cur = dict((w.id, list(w.pts)) for w in walls)
    queue = [(key, float(delta))]
    while queue:
        k, d = queue.pop(0)
        if k in out.moved:
            if abs(out.moved[k] - d) > 1e-3:
                raise Refused("The locked distances pull that wall two ways. Free one of the locks first.")
            continue
        w = find(walls, k[0])
        if w.fixed:
            raise Refused("{} {}".format("A locked wall can't follow:" if out.moved else "This wall can't be moved here:",
                                         w.fixed))
        if not 0 <= k[1] < w.count():
            raise Refused("That wall changed shape; select it again.")
        out.moved[k] = d
        _shift(walls, w, k[1], d, cur, out)
        run = w.run(k[1])
        for a, b in locks:
            for mine, other in ((a, b), (b, a)):
                if mine != k:
                    continue
                o = find(walls, other[0])
                if not 0 <= other[1] < o.count():
                    continue
                c = dot(o.run(other[1]).n, run.n)
                queue.append((other, d if c > 0 else -d))
    for w in walls:
        _check(w, cur[w.id])
        if any(length(sub(p, q)) > 1e-7 for p, q in zip(w.pts, cur[w.id])):
            out.pts[w.id] = cur[w.id]
    return out


def _shift(walls, w, i, d, cur, out):
    run = w.run(i)
    n = w.count()
    pts = cur[w.id]
    v = mul(run.n, d)
    a, b = add(pts[i], v), add(pts[i + 1], v)
    ends = []
    for p, j, e in ((a, i - 1, 0), (b, i + 1, -1)):
        if w.closed:
            j %= n
        if 0 <= j < n:                       # the next segment of the same wall: the corner slides along it
            q0, q1 = pts[j], pts[j + 1]
            c = meet(p, run.u, q0, unit(sub(q1, q0)))
            if c is None:
                raise Refused("The wall runs straight on past this segment, so it can't move on its own.")
            ends.append(c)
            continue
        h = _host_at(walls, w, e)            # an end on another wall slides along that wall's line
        c = meet(p, run.u, pts[i if e == 0 else i + 1], h.u) if h is not None else None
        ends.append(c or p)
    pts[i], pts[i + 1] = ends
    if w.closed:
        if i == 0:
            pts[-1] = pts[0]
        if i == n - 1:
            pts[0] = pts[-1]
    for o, e in ends_on(walls, run):
        if o.follows:
            out.end(o, e, add(o.pts[e], v))
            continue
        if o.fixed:
            out.notes.append("A wall that ends on this one did not follow: " + o.fixed)
            continue
        r = o.run(0 if e == 0 else o.count() - 1)
        cur[o.id][e] = add(cur[o.id][e], mul(r.u, d / dot(r.u, run.n)))


def _check(w, pts):
    for i in range(w.count()):
        old, new = sub(w.pts[i + 1], w.pts[i]), sub(pts[i + 1], pts[i])
        if length(old) < TOL:
            continue
        if dot(old, new) <= 0 or length(new) < min(MIN_RUN, length(old) - 1e-6):
            raise Refused("That would leave a wall shorter than {:.0f}\", so nothing moved.".format(MIN_RUN))


def set_dim(walls, dim, value, locks=()):
    """The Move that makes a wall Dim read `value` (the selected wall moves)."""
    if value < 0:
        raise Refused("A distance can't be negative.")
    delta = dim.side * (dim.value - value)
    mv = move(walls, dim.run, delta, locks)
    run = find(walls, dim.run[0]).run(dim.run[1])
    for d in neighbors(walls, run):
        if d.side == -dim.side and d.other not in mv.moved and d.value < value - dim.value:
            raise Refused("That would push the wall through the next one, {} away on its other side.".format(
                _feet(d.value)))
    if dim.other in mv.moved and abs(delta) > 1e-6:
        raise Refused("Locked walls carry both sides of this distance along, so it can't change. Free a lock first.")
    return mv


def _feet(v):
    from . import units
    return units.format_inches(v)


def set_length(walls, id_, value, locks=()):
    """A typed length for a one-segment wall: a free end moves, else the wall its far end sits on (the
    corner stays closed)."""
    w = find(walls, id_)
    if w.fixed:
        raise Refused("This wall can't be changed here: " + w.fixed)
    if w.closed or w.count() != 1:
        raise Refused("A wall with corners has no single length. Drag or type its segments instead.")
    if value < MIN_RUN:
        raise Refused("A wall needs to be at least {:.0f}\" long.".format(MIN_RUN))
    r = w.run(0)
    grow = value - r.L
    hosts = {-1: _host_at(walls, w, -1), 0: _host_at(walls, w, 0)}
    for e in (-1, 0):
        if hosts[e] is None:
            out = Move()
            pts = list(w.pts)
            pts[e] = add(pts[e], mul(r.u, grow if e == -1 else -grow))
            out.pts[w.id] = pts
            return out
    h = hosts[-1]
    return move(walls, h.key, grow * dot(r.u, h.n), locks)


def stretch(walls, id_, end, delta):
    """The Move that makes a one-segment wall longer (+) at one end (0 / -1); nothing else moves."""
    w = find(walls, id_)
    if w.fixed:
        raise Refused("This wall can't be changed here: " + w.fixed)
    if w.closed or w.count() != 1:
        raise Refused("Drag the corners of this wall instead.")
    r = w.run(0)
    if r.L + delta < MIN_RUN:
        raise Refused("A wall needs to be at least {:.0f}\" long.".format(MIN_RUN))
    out, pts = Move(), list(w.pts)
    pts[end] = add(pts[end], mul(r.u, delta if end == -1 else -delta))
    out.pts[w.id] = pts
    return out


def outline(pts, lo, hi):
    """The two faces of a wall in plan (point lists): the light preview of a move."""
    n = len(pts) - 1
    closed = n > 2 and length(sub(pts[0], pts[-1])) < 1e-3
    us = [unit(sub(pts[i + 1], pts[i])) for i in range(n)]
    out = []
    for d in (lo, hi):
        face = []
        for i in range(n + 1):
            a = us[i - 1] if i > 0 else (us[-1] if closed else None)
            b = us[i] if i < n else (us[0] if closed else None)
            if a is None or b is None:
                face.append(add(pts[i], mul(left(b or a), d)))
                continue
            c = meet(add(pts[i], mul(left(a), d)), a, add(pts[i], mul(left(b), d)), b)
            face.append(c or add(pts[i], mul(left(b), d)))
        out.append(face)
    if not closed:
        out += [[out[0][0], out[1][0]], [out[0][-1], out[1][-1]]]
    return out


def restation(old, new, station, shifted=None):
    """Distance along the edited line of a window at `station` along the old one, so it stays where it
    is in plan. shifted: {segment index: vector} of the segments that moved sideways (their windows ride
    along). Returns (station, segment index, segment length)."""
    s, i = max(0.0, float(station)), 0
    lens = [length(sub(b, a)) for a, b in zip(old, old[1:])]
    while i < len(lens) - 1 and s > lens[i] + 1e-9:
        s -= lens[i]
        i += 1
    s = min(s, lens[i])
    p = add(old[i], mul(unit(sub(old[i + 1], old[i])), s))
    p = add(p, (shifted or {}).get(i, (0.0, 0.0)))
    before = sum(length(sub(b, a)) for a, b in zip(new[:i], new[1:i + 1]))
    u, L = unit(sub(new[i + 1], new[i])), length(sub(new[i + 1], new[i]))
    return before + min(max(dot(sub(p, new[i]), u), 0.0), L), i, L


def segment_at(pts, station):
    """(segment index, distance along it, distance to its start) of a station."""
    s, before = max(0.0, float(station)), 0.0
    n = len(pts) - 1
    for i in range(n):
        L = length(sub(pts[i + 1], pts[i]))
        if s <= L + 1e-9 or i == n - 1:
            return i, min(s, L), before
        s -= L
        before += L


# -- locks ----------------------------------------------------------------------------------------------
def lock_error(walls, a, b, held):
    """How far the distance between two runs' lines is from the held value: (error, current) with the
    sign of run a's left; None when they are no longer parallel or gone."""
    try:
        ra, rb = find(walls, a[0]).run(a[1]), find(walls, b[0]).run(b[1])
    except (Refused, IndexError):
        return None
    if abs(cross(ra.u, rb.u)) > PARALLEL:
        return None
    now = ra.off(rb.at(0.5 * rb.L))
    return now - held, now
