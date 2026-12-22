"""Where a wall goes while it is dragged. Pure Python in inches: tests/offline/test_pushing.py.

    grab(walls, wall, i, locks)      what dragging piece i of a wall does: Push, or Free when nothing touches the wall
    Push.at(delta, reach, fine)      the piece moves sideways; walls joined to it follow, corners stay closed
    Free.at(v, reach, fine)          the whole wall moves
    Corner(walls, wall, k).at(p, reach, fine)      one point of the wall moves, and the ends of other walls on it
    Bow.at(v, reach, fine)           a curved wall moves as it is; the walls it is joined to get longer or shorter

Each answers a Spot: move (a runs.Move for wallnet.apply, None when nothing changes), text for the tag, blocked (why it can't be
there). reach: how close (inches; a few pixels on the screen) things have to be to catch. fine (Shift): 1/8" steps, nothing catches.
"""

from . import runs, units
from .runs import add, cross, dot, length, mul, sub, unit

STEP = 1.0
FINE = 0.125
fmt = units.format_inches


class Spot(object):
    def __init__(self, move=None, text="", blocked=None):
        self.move, self.text, self.blocked = move, blocked or text, blocked


def _round(v, fine):
    q = FINE if fine else STEP
    return round(v / q) * q


def _with(walls, move):
    """The walls as they would be after a move."""
    out = []
    for w in walls:
        if w.id in move.pts:
            n = runs.Wall(w.id, move.pts[w.id], w.lo, w.hi, w.z0, w.z1, w.fixed, w.name, w.curved)
            out.append(n)
        else:
            out.append(w)
    return out


def touching(walls, wall):
    """Does anything end on this wall, or this wall on anything?"""
    if any(runs.ends_on(walls, r) for r in wall.runs()):
        return True
    return not wall.closed and any(runs._host_at(walls, wall, e) is not None for e in (0, -1))


def grab(walls, wall, i, locks=()):
    if wall.follows:
        return Bow(walls, wall)
    if wall.count() == 1 and not touching(walls, wall) and not any(wall.id in (a[0], b[0]) for a, b in locks):
        return Free(walls, wall)
    return Push(walls, wall, i, locks)


class Push(object):
    def __init__(self, walls, wall, i, locks=()):
        self.walls, self.wall, self.i, self.locks = walls, wall, i, locks
        self.run = wall.run(i)
        self.lines = self._lines()

    def _lines(self):
        """Shifts at which a face of this piece lines up with a face of another wall beside it."""
        out, run = [0.0], self.run
        for w in self.walls:
            if w.curved or not w.overlaps_z(self.wall):
                continue
            for r in w.runs():
                if r.key == run.key or abs(cross(run.u, r.u)) > runs.PARALLEL:
                    continue
                d = run.off(r.a)
                lo, hi = (d + r.lo, d + r.hi) if dot(run.u, r.u) > 0 else (d - r.hi, d - r.lo)
                s0, s1 = sorted((run.along(r.a), run.along(r.b)))
                if min(run.L, s1) - max(0.0, s0) < 1.0:             # it goes on past the end, it doesn't stand opposite
                    out += [lo - run.lo, hi - run.hi]
        return out

    def _gaps(self, delta):
        """(move, clear distance to its right, to its left) after a shift."""
        mv = runs.move(self.walls, self.run.key, delta, self.locks)
        now = _with(self.walls, mv)
        run = runs.find(now, self.wall.id).run(self.i)
        side = {-1: None, 1: None}
        for d in runs.neighbors(now, run):
            if d.other not in mv.moved:
                side[d.side] = d.value
        return mv, side[-1], side[1]

    def at(self, delta, reach=3.0, fine=False):
        try:
            caught = None if fine else min((l for l in self.lines if abs(l - delta) <= reach), key=lambda l: abs(l - delta), default=None)
            if caught is None:
                _, right, left = self._gaps(delta)
                known = [g for g in (right, left) if g is not None]
                if known and right is not None and right == min(known):
                    delta += _round(right, fine) - right            # whole inches from the nearer wall
                elif known:
                    delta -= _round(left, fine) - left
                else:
                    delta = _round(delta, fine)
            else:
                delta = caught
            if abs(delta) < 1e-6:
                return Spot(text="Where it was")
            mv, right, left = self._gaps(delta)
        except runs.Refused as ex:
            return Spot(blocked=str(ex))
        gaps = [fmt(g) for g in (right, left) if g is not None]
        text = "  |  ".join(gaps) if gaps else "Moved " + fmt(abs(delta))
        return Spot(mv, text + ("  in line" if caught else ""))


class Free(object):
    """A wall that stands on its own goes anywhere, windows and all."""

    def __init__(self, walls, wall):
        self.walls, self.wall = walls, wall
        self.points = _targets(walls, wall)

    def at(self, v, reach=3.0, fine=False):
        v = (_round(v[0], fine), _round(v[1], fine))
        note = ""
        if not fine:
            best = None
            for e in (0, -1):                       # one of its ends catches a corner, an end or a line of another wall
                p = add(self.wall.pts[e], v)
                q, what, _ = _catch(self.walls, self.wall, p, self.points, reach)
                if q is not None:
                    key = (what != "corner", length(sub(q, p)))
                    if best is None or key < best[0]:
                        best = (key, sub(q, p), what)
            if best is not None:
                v, note = add(v, best[1]), "  " + best[2]
        if length(v) < 1e-6:
            return Spot(text="Where it was")
        mv = runs.Move()
        mv.pts[self.wall.id] = [add(p, v) for p in self.wall.pts]
        mv.carried.add(self.wall.id)
        far = [fmt(abs(c)) for c in v if abs(c) > 1e-6]
        return Spot(mv, "Moved " + ", ".join(far) + note)


def with_end(mv, w, e, p):
    """In a move: an end of a wall goes to p, whatever else of it moves."""
    if w.follows:
        mv.end(w, e, p)
        return
    q = list(mv.pts.get(w.id, w.pts))
    q[e] = p
    j = 0 if e == 0 else w.count() - 1
    if length(sub(q[j + 1], q[j])) < runs.MIN_RUN or dot(sub(q[j + 1], q[j]), sub(w.pts[j + 1], w.pts[j])) <= 0:
        raise runs.Refused("A wall that ends here would get too short.")
    mv.pts[w.id] = q
    mv.pivot[w.id] = 0 if e == 0 else w.count()


def _to_curve(p, u, pts):
    """How far from p along u the line pts is (the nearest place), or None."""
    best = None
    for a, b in zip(pts, pts[1:]):
        v = sub(b, a)
        c = cross(u, v)
        if abs(c) < 1e-9:
            continue
        w = sub(a, p)
        t, k = cross(w, v) / c, cross(w, u) / c
        if -1e-6 <= k <= 1 + 1e-6 and (best is None or abs(t) < abs(best)):
            best = t
    return best


class Bow(object):
    """A curved wall. It keeps its shape. Where its ends are on other walls it goes along those, so they stay straight and the
    corners stay closed; walls that end on it get longer or shorter."""

    def __init__(self, walls, wall):
        self.walls, self.wall = walls, wall
        body = runs.Wall(wall.id, wall.fine, wall.lo, wall.hi, wall.z0, wall.z1, wall.fixed, wall.name, True)
        self.on, seen = [], set()
        for r in body.runs():
            for o, e in runs.ends_on(walls, r, (wall.id,)):
                if (o.id, e) not in seen:
                    seen.add((o.id, e))
                    self.on.append((o, e))
        self.stuck = next((o.fixed for o, _ in self.on if o.fixed and not o.follows), None)
        self.hosts = [] if wall.closed else [h for h in (runs._host_at(walls, wall, e) for e in (0, -1)) if h is not None]
        near = wall.thickness + 2 * runs.SNAP
        self.corner = lambda o, e: not wall.closed and any(length(sub(o.pts[e], wall.pts[k])) <= near + o.thickness for k in (0, -1))
        through = [h for h in self.hosts if not any(o is h.wall for o, _ in self.on)]        # walls that go on past its end
        ways = [h.u for h in self.hosts]
        self.way = ways[0] if ways and all(abs(cross(u, ways[0])) <= runs.PARALLEL for u in ways) else None
        self.apart = bool(ways) and self.way is None and bool(through)
        self.points = _targets(walls, wall) if not self.on and not self.hosts else []

    def at(self, v, reach=3.0, fine=False):
        if self.stuck:
            return Spot(blocked="A wall it is joined to can't follow: " + self.stuck.rstrip("."))
        if self.apart:
            return Spot(blocked="Its ends are on walls that run different ways. Drag its dots")
        note = ""
        if self.way is not None:
            v = mul(self.way, _round(dot(v, self.way), fine))
        else:
            v = (_round(v[0], fine), _round(v[1], fine))
            best = None
            for e in (0, -1) if self.points and not fine and not self.wall.closed else ():
                q, what, _ = _catch(self.walls, self.wall, add(self.wall.pts[e], v), self.points, reach)
                if q is not None:
                    d = length(sub(q, add(self.wall.pts[e], v)))
                    if best is None or d < best[0]:
                        best = (d, sub(q, self.wall.pts[e]), what)
            if best is not None:
                v, note = best[1], "  " + best[2]
        if length(v) < 1e-6:
            return Spot(text="Where it was")
        mv = runs.Move()
        mv.slid[self.wall.id] = v
        try:
            for o, e in self.on:
                if self.corner(o, e):
                    with_end(mv, o, e, add(o.pts[e], v))
                    continue
                r = o.run(0 if e == 0 else o.count() - 1)
                t0 = _to_curve(o.pts[e], r.u, self.wall.fine)
                t1 = _to_curve(o.pts[e], r.u, [add(p, v) for p in self.wall.fine])
                if t0 is None or t1 is None:
                    return Spot(blocked="A wall that ends on it would no longer reach it")
                with_end(mv, o, e, add(o.pts[e], mul(r.u, t1 - t0)))
        except runs.Refused as ex:
            return Spot(blocked=str(ex))
        return Spot(mv, "Moved " + fmt(length(v)) + note)


def _targets(walls, wall):
    """The ends and corners of the other walls."""
    return [p for w in walls if w.id != wall.id and not w.curved for p in w.pts]


def _catch(walls, wall, p, points, reach):
    """(point, what it is, the run it is on) near p to catch: an end or a corner first, then a wall's line."""
    best = None
    for q in points:
        d = length(sub(q, p))
        if d <= reach and (best is None or d < best[0]):
            best = (d, q)
    if best:
        return best[1], "corner", None
    for w in walls:
        if w.id == wall.id or w.curved or not w.overlaps_z(wall):
            continue
        for r in w.runs():
            s, d = r.along(p), abs(r.off(p))
            if 0.0 <= s <= r.L and d <= reach and (best is None or d < best[0]):
                best = (d, r.at(s), r)
    return (best[1], "on the wall", best[2]) if best else (None, "", None)


class Corner(object):
    """Point k of a wall's line (its first and last point are its ends)."""

    def __init__(self, walls, wall, k):
        self.walls, self.wall, self.k = walls, wall, k
        self.p = wall.pts[k]
        self.points = [q for q in _targets(walls, wall) if length(sub(q, self.p)) > runs.SNAP]
        self.beside = self._beside()
        # ends of other walls on this very point go with it
        self.along = [(w, e) for w in walls if w.id != wall.id and not w.closed and (w.follows or not w.fixed) and w.overlaps_z(wall)
                      for e in (0, -1) if length(sub(w.pts[e], self.p)) <= runs.SNAP]

    def _beside(self):
        """[(segment, neighbor point)]: the pieces that end here."""
        w, n = self.wall, self.wall.count()
        out = []
        for i, j in ((self.k - 1, self.k - 1), (self.k, self.k + 1)):
            if w.closed:
                i %= n
                out.append((i, w.pts[i] if j < self.k else w.pts[i + 1]))
            elif 0 <= i < n:
                out.append((i, w.pts[j]))
        return out

    def at(self, p, reach=3.0, fine=False):
        caught, note, run = (None, "", None) if fine else _catch(self.walls, self.wall, p, self.points, reach)
        if run is not None:                             # on that wall, and square
            xs = [runs.meet(q, d, run.a, run.u) for _, q in self.beside for d in self._ways(q)]
            xs = [x for x in xs if x is not None and length(sub(x, p)) <= 2.0 * reach]
            caught = min(xs, key=lambda x: length(sub(x, p))) if xs else caught
        if caught is None:
            caught = self._square(p, reach, fine)
        p = caught
        if length(sub(p, self.p)) < 1e-6:
            return Spot(text="Where it was")
        try:
            mv = self._move(p)
        except runs.Refused as ex:
            return Spot(blocked=str(ex))
        text = "  |  ".join(fmt(length(sub(p, q))) for _, q in self.beside)
        return Spot(mv, "Length " + text + ("  " + note if note else ""))

    def _ways(self, q):
        """Directions from a neighbor point: across, straight up, and the way the piece runs now."""
        out = [(1.0, 0.0), (0.0, 1.0)]
        return out + [unit(sub(self.p, q))] if length(sub(self.p, q)) > 1e-6 else out

    def _square(self, p, reach, fine):
        """In line with its neighbors, at whole inches from them."""
        hits = []
        for i, q in self.beside:
            v, L = sub(p, q), length(sub(p, q))
            if L < 1e-6:
                continue
            for d in self._ways(q) if not fine else ():
                off = abs(cross(d, v))
                if off <= reach:
                    hits.append((off, q, d))
        hits.sort(key=lambda h: h[0])
        if len(hits) > 1:
            (_, q0, d0) = hits[0]
            for _, q1, d1 in hits[1:]:
                if q1 != q0:
                    x = runs.meet(q0, d0, q1, d1)
                    if x is not None and length(sub(x, p)) <= 2.0 * reach:
                        return x                        # square with both
        if hits:
            _, q, d = hits[0]
            return add(q, mul(d, _round(dot(sub(p, q), d), fine)))
        if self.beside:
            q = self.beside[0][1]
            L = length(sub(p, q))
            if L > 1e-6:
                return add(q, mul(unit(sub(p, q)), _round(L, fine)))
        return p

    def _move(self, p):
        w, mv = self.wall, runs.Move()
        pts = list(w.pts)
        pts[self.k] = p
        if w.closed and self.k in (0, len(pts) - 1):
            pts[0] = pts[-1] = p
        for i, _ in self.beside:
            if length(sub(pts[i + 1], pts[i])) < runs.MIN_RUN:
                raise runs.Refused("A wall needs to be at least {:.0f}\" long.".format(runs.MIN_RUN))
        mv.pts[w.id] = pts
        mv.pivot[w.id] = self.k
        ends = set((o.id, e) for o, e in self.along)
        for o, e in self.along:
            if o.follows:
                mv.end(o, e, p)
                continue
            q = list(mv.pts.get(o.id, o.pts))
            q[e] = p
            j = 0 if e == 0 else o.count() - 1
            if length(sub(q[j + 1], q[j])) < runs.MIN_RUN:
                raise runs.Refused("A wall that ends here would get too short.")
            mv.pts[o.id] = q
            mv.pivot[o.id] = 0 if e == 0 else o.count()
        turned = [(w, i) for i, _ in self.beside] + [(o, 0 if e == 0 else o.count() - 1) for o, e in self.along if not o.follows]
        now = dict((o.id, runs.Wall(o.id, mv.pts[o.id], o.lo, o.hi, o.z0, o.z1)) for o, _ in turned)
        for t, i in turned:                             # walls that end on the pieces that turn: along their own line to the new one
            new = now[t.id].run(i)
            for o, e in runs.ends_on(self.walls, t.run(i)):
                if o.fixed and not o.follows or o.id in now or (o.id, e) in ends:
                    continue
                r = o.run(0 if e == 0 else o.count() - 1)
                x = runs.meet(o.pts[e], r.u, new.a, new.u)
                if x is None or length(sub(x, o.pts[e])) < 1e-6 or not -runs.SNAP <= new.along(x) <= new.L + runs.SNAP:
                    continue
                if o.follows:
                    mv.end(o, e, x)
                    continue
                q = list(mv.pts.get(o.id, o.pts))
                q[e] = x
                j = 0 if e == 0 else o.count() - 1
                if length(sub(q[j + 1], q[j])) >= runs.MIN_RUN and dot(sub(q[j + 1], q[j]), r.u) > 0:
                    mv.pts[o.id] = q
                    mv.pivot[o.id] = 0 if e == 0 else o.count()
        return mv


def restation(old, new, station, k):
    """Where a window at `station` sits after point k of its wall moved: as far from the other end of its piece as before.
    Returns (station, piece, length of the piece)."""
    i, s, _ = runs.segment_at(old, station)
    L0, L1 = length(sub(old[i + 1], old[i])), length(sub(new[i + 1], new[i]))
    first = i == k or len(old) > 3 and k == len(old) - 1 and i == 0 and length(sub(old[0], old[-1])) < 1e-3
    if first:                                           # its start moved
        s = L1 - (L0 - s)
    before = sum(length(sub(b, a)) for a, b in zip(new[:i], new[1:i + 1]))
    return before + s, i, L1
