"""Pressing on a thing itself: a click selects it, a drag moves it, as an arrow of its own would.

    takes(doc, lib, driver)          is a press on it ours, or Rhino's own?
    drag(doc, lib, driver, ray, ...) an object with move(ray, fine, reach) -> shapes.Drag, or None
    dot(doc, lib, driver, k, ray)    the same for a dot (an end or a corner of a wall)
    unit(doc, lib, wall, ray, ...)   the window or door of a wall that the mouse points at
    chosen(doc, lib, drivers, ...)   the nearest of the selected ones under the mouse (Rhino's own pick leaves those out)

Windows and doors slide along their wall (sliding.py says where they stop), walls go sideways with what is joined to them or,
on their own, anywhere (pushing.py). While the mouse moves only an outline is drawn; overlay.apply rebuilds once, when the
button is let go. A curved wall moves as it is and its dots bend it. Walls a solid drives are left to Rhino's own drag.
"""

import Rhino

from .. import bending, curves, meta, pushing, runs, sliding, units, wallnet
from ..openings import core
from . import shapes

G = Rhino.Geometry
LOW = 0.17              # looking this flat (sine) the ground is no help: the plane that faces the view is
STEEP = 0.94            # looking down at more than this (cosine): the plan decides, not the wall's face


def _down(ray):
    d = ray.Direction
    L = d.Length
    return L > 1e-12 and abs(d.Z) / L > STEEP


def _at_height(ray, z):
    d = ray.Direction
    if abs(d.Z) < 1e-9 * max(1.0, d.Length):
        return None
    return ray.From + d * ((z - ray.From.Z) / d.Z)


def _on_plane(ray, origin, normal):
    d = ray.Direction
    k = d * normal
    if abs(k) < 1e-4 * max(d.Length * normal.Length, 1e-12):
        return None
    return ray.From + d * (((origin - ray.From) * normal) / k)


def under(doc, lib, wall, ray):
    """The window or door of a wall that a view from above points at: there its head and the wall above it are in
    the way, so the place in plan decides."""
    if not _down(ray):
        return None
    for o in core.hosted(doc, wall.Id):
        try:
            of = shapes.OpeningFrame(doc, lib, wall, float(meta.params(o).get("station", 0.0)))
            p = _at_height(ray, of.base_z + of.info.height)
            v = p - of.O
            half = wallnet.half_width(lib, o) * of.s
            x, y = v.X * of.X.X + v.Y * of.X.Y, v.X * of.Y.X + v.Y * of.Y.Y
            if abs(x) <= half and of.y_int - of.s <= y <= of.y_ext + of.s:
                return o
        except Exception:           # a window that can't be placed can't be pointed at
            continue
    return None


def _depth(eye, look):
    """How far away a point is: along the view, so a parallel view (its camera can stand inside the model) counts too."""
    if look is not None and look.Length > 1e-12:
        return lambda p: (p - eye) * look / look.Length
    return lambda p: p.DistanceTo(eye)


def _body(w):
    """A wall as hit() wants it: a curved one by its short pieces."""
    return runs.Wall(w.id, w.fine, w.lo, w.hi, w.z0, w.z1) if w.follows else w


def _wall_of(doc, lib, d):
    """A wall or curtain wall as a runs.Wall, or None."""
    kind = meta.get(d, meta.TYPE)
    try:
        if kind == "curtain_wall":
            return _body(wallnet.curtain(doc, lib, d))
        w = wallnet.find(wallnet.net(doc, lib), d.Id) if kind == "wall" else None
        return None if w is None else _body(w)
    except Exception:                   # a wall that can't be read can't be pointed at
        return None


def _faced(doc, lib, wall, p):
    """The window or door whose rough opening a point on a wall's face is in."""
    for o in core.hosted(doc, wall.Id):
        try:
            of = shapes.OpeningFrame(doc, lib, wall, float(meta.params(o).get("station", 0.0)))
            st = shapes.props.settings(lib, o)
            half, zb, zt = Slide._box(o, st, *[units.parse_length(st[k]) for k in ("width", "height", "sill")])
            v = p - of.O
            x, y = v.X * of.X.X + v.Y * of.X.Y, v.X * of.Y.X + v.Y * of.Y.Y
            if abs(x) <= half * of.s and zb <= (p.Z - of.base_z) / of.s <= zt and of.y_int - of.s <= y <= of.y_ext + of.s:
                return o
        except Exception:
            continue
    return None


def unit(doc, lib, wall, ray, eye, look=None):
    """The window or door of a wall that the mouse points at. From above the place in plan decides, from the side the
    place on the wall's face: parts of the wall around an opening (or seen through its glass) don't get in between."""
    if _down(ray):
        return under(doc, lib, wall, ray)
    w = _wall_of(doc, lib, wall)
    got = hit(w, units.inch_scale(doc), ray, eye, look) if w is not None else None
    return _faced(doc, lib, wall, got[1]) if got else None


def chosen(doc, lib, drivers, ray, eye, look=None):
    """(depth, driver) of the nearest of these walls, windows and doors under the mouse, or None."""
    best, depth = None, _depth(eye, look)
    for d in drivers:
        wall = core.host_of(doc, d) if core.is_opening(d) else d
        w = _wall_of(doc, lib, wall) if wall is not None else None
        got = hit(w, units.inch_scale(doc), ray, eye, look) if w is not None else None
        if got is None:
            continue
        if wall is not d:
            o = unit(doc, lib, wall, ray, eye, look)
            if o is None or o.Id != d.Id:
                continue
        far = depth(got[1])
        if best is None or far < best[0]:
            best = (far, d)
    return best


class Slide(object):
    """A window or door dragged along its wall."""
    label = "Move"

    def __init__(self, doc, lib, op, ray):
        self.doc, self.lib, self.op = doc, lib, op
        self.host = host = core.host_of(doc, op)
        prm = meta.params(op)
        self.station = float(prm.get("station", 0.0))
        self.s = units.inch_scale(doc)
        st = shapes.props.settings(lib, op)
        W, H, sill = [units.parse_length(st[k]) for k in ("width", "height", "sill")]
        self.name = "Door" if st.get("category") == "door" else "Window"
        self.half, self.zb, self.zt = self._box(op, st, W, H, sill)
        others = []
        for o in core.hosted(doc, host.Id):
            if o.Id != op.Id:
                try:
                    q = shapes.props.settings(lib, o)
                    h, a, b = self._box(o, q, *[units.parse_length(q[k]) for k in ("width", "height", "sill")])
                    others.append((float(meta.params(o).get("station", 0.0)), h, a, b))
                except Exception:
                    continue
        walls = wallnet.net(doc, lib)
        wall = wallnet.find(walls, host.Id)
        if wall is None:
            raise ValueError("Its wall can't be read")
        self.track = sliding.Track(walls, wall, others, host.Geometry.GetLength() / self.s)
        self.frame = shapes.OpeningFrame(doc, lib, host, self.station)
        self.start = self._under(ray)
        if self.start is None:
            raise ValueError("The view runs along the wall")

    @staticmethod
    def _box(o, t, W, H, sill):
        ro = meta.params(o).get("ro")
        if ro:
            return 0.5 * float(ro["width"]), float(ro["bottom"]), float(ro["top"])
        return shapes.opening_box(t, W, H, sill)

    def _under(self, ray):
        """The station (inches) the mouse points at."""
        if ray is None:
            return None
        f = self.frame
        if _down(ray):
            p = _at_height(ray, f.base_z)
        else:
            p = _on_plane(ray, f.point(0, 0.5 * (f.y_ext + f.y_int), 0.5 * (self.zb + self.zt)), f.Y)
        return None if p is None else units.to_inches(self.doc, core.station_of(self.host.Geometry, p))

    @property
    def spot(self):
        return self.frame.point(0, 0, self.zb)

    def move(self, ray, fine, reach=None):
        """The Drag for a mouse ray; None when it says nothing new."""
        now = self._under(ray)
        if now is None:
            return None
        stop = self.track.at(self.station + now - self.start, self.half, self.zb, self.zt, fine)
        self.frame = shapes.OpeningFrame(self.doc, self.lib, self.host, stop.station)      # around a corner: the next piece's face
        ghost = self.frame.rect(-self.half, self.half, self.zb, self.zt)
        changes = {} if stop.blocked else {"station": round(stop.station, 4)}
        d = shapes.Drag(changes, ghost, stop.text())
        d.blocked = bool(stop.blocked)
        return d


def _plane_point(ray, p):
    """Where the mouse is, seen from p: on the ground plane through it, or on the upright plane that faces a flat view."""
    d = ray.Direction
    L = d.Length
    if L < 1e-12:
        return None
    if abs(d.Z) / L > LOW:
        return _at_height(ray, p.Z)
    return _on_plane(ray, p, G.Vector3d(d.X, d.Y, 0.0))


def hit(wall, s, ray, eye, look=None):
    """(piece, point) of a wall (runs.Wall) under the mouse: the nearest face that the ray goes through, or None.
    look: the view's direction, for a view without perspective."""
    best, depth = None, _depth(eye, look) if eye is not None else (lambda p: 0.0)
    z0, z1 = wall.z0 * s, wall.z1 * s
    for r in wall.runs():
        O = lambda a, f: G.Point3d(*(tuple(c * s for c in r.at(a, f)) + (z0,)))
        n, u = G.Vector3d(r.n[0], r.n[1], 0.0), G.Vector3d(r.u[0], r.u[1], 0.0)
        found = [_on_plane(ray, O(0.0, r.lo), n), _on_plane(ray, O(0.0, r.hi), n), _at_height(ray, z1), _at_height(ray, z0),
                 _on_plane(ray, O(0.0, 0.0), u), _on_plane(ray, O(r.L, 0.0), u)]
        for k, p in enumerate(found):
            if p is None:
                continue
            q = (p.X / s, p.Y / s)
            if not (-1.0 <= r.along(q) <= r.L + 1.0 and z0 - s <= p.Z <= z1 + s and (k < 2 or r.lo - 1.0 <= r.off(q) <= r.hi + 1.0)):
                continue
            far = depth(p)
            if best is None or far < best[0]:
                best = (far, r.i, p)
    return best[1:] if best else None


def _curved(w, pieces, s):
    """The outline of a curved wall whose line has these rows (inches), at its foot and its top."""
    out = []
    z0, z1 = w.z0 * s, w.z1 * s
    at = lambda r, d, z: G.Point3d(*(tuple(c * s for c in r.off(d)) + (z,)))
    for z in (z0, z1):
        out += [[at(r, d, z) for piece in pieces for r in piece] for d in (w.lo, w.hi)]
    if not w.closed:
        for r in (pieces[0][0], pieces[-1][-1]):
            out.append([at(r, w.lo, z0), at(r, w.hi, z0), at(r, w.hi, z1), at(r, w.lo, z1), at(r, w.lo, z0)])
    return out


def _carried(w, move):
    """The rows of a curved wall after a move, or None when it stays."""
    if w.id in move.slid:
        return curves.alike(w.rows, 1.0, 0.0, (0.0, 0.0), move.slid[w.id])
    to = move.ends.get(w.id)
    if to is None:
        return None
    a, b = w.pts[0], w.pts[-1]
    a1, b1 = to.get(0, a), to.get(-1, b)
    u, v = runs.sub(b, a), runs.sub(b1, a1)
    L2 = runs.dot(u, u)
    return curves.alike(w.rows, runs.dot(u, v) / L2, runs.cross(u, v) / L2, a, a1) if L2 > 1e-9 else None


def _boxes(walls, move, s):
    """The outline of every wall a move changes, at its foot and its top."""
    out = []
    for w in walls:
        if w.follows:
            pieces = _carried(w, move)
            out += _curved(w, pieces, s) if pieces else []
            continue
        pts = move.pts.get(w.id)
        if pts is None:
            continue
        faces = runs.outline(pts, w.lo, w.hi)
        for z in (w.z0 * s, w.z1 * s):
            out += [[G.Point3d(x * s, y * s, z) for x, y in f] for f in faces]
        for f in faces[:2]:
            out += [[G.Point3d(x * s, y * s, w.z0 * s), G.Point3d(x * s, y * s, w.z1 * s)] for x, y in f]
    return out


class Shove(object):
    """A wall dragged by its body."""
    label, name = "Move", "Wall"

    def __init__(self, doc, lib, d, ray, eye, look=None):
        self.s = units.inch_scale(doc)
        self.walls = wallnet.net(doc, lib)
        self.wall = wallnet.find(self.walls, d.Id)
        body = _body(self.wall)
        i, self.spot = hit(body, self.s, ray, eye, look) or (None, None)
        if i is None:
            raise ValueError("The mouse is not on the wall")
        self.way = pushing.grab(self.walls, self.wall, i, wallnet.pairs(wallnet.locks(doc)))
        self.free = isinstance(self.way, (pushing.Free, pushing.Bow))
        self.n = G.Vector3d(*(body.run(i).n + (0.0,)))

    def _pull(self, ray):
        """How far the mouse has gone (inches): (x, y) for a free wall, else to the left of the piece."""
        if self.free:
            p = _plane_point(ray, self.spot)
            return None if p is None else ((p.X - self.spot.X) / self.s, (p.Y - self.spot.Y) / self.s)
        d = ray.Direction
        if _down(ray):
            p = _at_height(ray, self.spot.Z)
            return None if p is None else (p - self.spot) * self.n / self.s
        if d.Length < 1e-12 or abs(d * self.n) / d.Length > 0.996:
            return None                     # looking straight at the wall: sideways is toward you
        ok, a, _ = Rhino.Geometry.Intersect.Intersection.LineLine(G.Line(self.spot, self.spot + self.n), ray)
        return a / self.s if ok else None

    def move(self, ray, fine, reach=None):
        v = self._pull(ray)
        return None if v is None else show(self.walls, self.wall, self.s, self.way.at(v, 3.0 if reach is None else reach / self.s, fine))


def show(walls, wall, s, spot):
    """A pushing.Spot as a Drag."""
    mv = spot.move
    if mv is None:
        mv = runs.Move()
        mv.pts[wall.id] = wall.pts
        mv.slid[wall.id] = (0.0, 0.0)
    for w in walls:                             # a curved wall that gets smaller with the others may bend too much
        if w.id in mv.ends:
            t = curves.tight(_carried(w, mv) or [], w.lo, w.hi, curves.LEFT_IN)
            if t is not None:
                return _blocked(curves.say_tight(t, 1.0), _boxes(walls, mv, s))
    d = shapes.Drag({"move": spot.move} if spot.move is not None else {}, _boxes(walls, mv, s), spot.text)
    d.blocked = bool(spot.blocked)
    return d


class Point(object):
    """An end or a corner dragged by its dot."""

    def __init__(self, doc, lib, d, k, ray):
        self.s = units.inch_scale(doc)
        self.walls = list(wallnet.net(doc, lib))
        self.wall = wallnet.find(self.walls, d.Id)
        if self.wall is None:
            self.wall = wallnet.curtain(doc, lib, d)
            self.walls.append(self.wall)
        n = self.wall.count()
        self.label = "Move corner of" if self.wall.closed or 0 < k < n else "Move end of"
        self.name = "Wall"
        self.way = pushing.Corner(self.walls, self.wall, k)
        x, y = self.wall.pts[k]
        self.spot = G.Point3d(x * self.s, y * self.s, self.wall.z0 * self.s)
        self.start = _plane_point(ray, self.spot)
        if self.start is None:
            raise ValueError("The view runs along the ground")

    def move(self, ray, fine, reach=None):
        p = _plane_point(ray, self.spot)
        if p is None:
            return None
        q = p - self.start
        at = (self.wall.pts[self.way.k][0] + q.X / self.s, self.wall.pts[self.way.k][1] + q.Y / self.s)
        return show(self.walls, self.wall, self.s, self.way.at(at, 3.0 if reach is None else reach / self.s, fine))


class Reshape(object):
    """A dot of a curved wall (bending.py says what each one does). Ends of other walls on a dragged end go with it."""
    label, name = "Bend", "Wall"

    def __init__(self, doc, lib, d, k, ray):
        self.doc, self.s, self.k = doc, units.inch_scale(doc), k
        self.curve, self.tol = d.Geometry, doc.ModelAbsoluteTolerance
        self.walls = list(wallnet.net(doc, lib))
        self.wall = wallnet.find(self.walls, d.Id)
        if self.wall is None:
            self.wall = wallnet.curtain(doc, lib, d)
            self.walls.append(self.wall)
        dots = bending.dots(self.curve, self.tol)
        self.spot = dots[k][1]
        self.end = bending.ends(self.curve, k, len(dots))
        self.start = _plane_point(ray, self.spot)
        if self.start is None:
            raise ValueError("The view runs along the ground")
        w = self.wall
        self.along, self.points = [], []
        if self.end is not None:
            self.along = [(o, e) for o in self.walls if o.id != w.id and not o.closed and (o.follows or not o.fixed) and o.overlaps_z(w)
                          for e in (0, -1) if runs.length(runs.sub(o.pts[e], w.pts[self.end])) <= runs.SNAP]
            self.points = [q for q in pushing._targets(self.walls, w) if runs.length(runs.sub(q, w.pts[self.end])) > runs.SNAP]

    def move(self, ray, fine, reach=None):
        now = _plane_point(ray, self.spot)
        if now is None:
            return None
        s, w = self.s, self.wall
        step = (shapes.FINE_IN if fine else shapes.STEP_IN) * s
        q = now - self.start
        if max(abs(q.X), abs(q.Y)) < 0.5 * step:
            return shapes.Drag({}, _curved(w, w.rows, s), "Where it was")
        r = lambda v: round(v / step) * step
        p, note = self.spot + G.Vector3d(r(q.X), r(q.Y), 0.0), ""
        if self.end is None:
            p = self.spot + G.Vector3d(q.X, q.Y, 0.0) if bending.kind(self.curve, self.tol) in ("ring", "box", "arc") else p
        elif not fine:
            at, what, _ = pushing._catch(self.walls, w, ((self.spot.X + q.X) / s, (self.spot.Y + q.Y) / s), self.points,
                                         3.0 if reach is None else reach / s)
            if at is not None:
                p, note = G.Point3d(at[0] * s, at[1] * s, self.spot.Z), "  " + what
        try:
            new = bending.pulled(self.curve, self.tol, self.k, p, step)
            pieces = curves.rows(new, self.tol)
            why = curves.fault(pieces, w.lo * s, w.hi * s, new.IsClosed, self.tol, s)
            if why is None and new.GetLength() < runs.MIN_RUN * s:
                why = ("a wall needs to be at least {:.0f}\" long".format(runs.MIN_RUN),)
            mv = runs.Move()
            mv.curves[w.id] = new
            for o, e in self.along:
                pushing.with_end(mv, o, e, (p.X / s, p.Y / s))
        except (ValueError, runs.Refused) as ex:
            return _blocked(str(ex), _curved(w, w.rows, s))
        ghost = _curved(w, [[curves.Row(q.x / s, q.y / s, q.u, q.v) for q in piece] for piece in pieces], s)
        if why is not None:
            return _blocked(why[0], ghost)
        return shapes.Drag({"move": mv}, ghost + _boxes([o for o, _ in self.along], mv, s), self._size(new) + note)

    def _size(self, c):
        fmt = lambda v: shapes.fmt(v / self.s)
        ok, e = c.TryGetCircle(self.tol) if c.IsClosed else (False, None)
        if ok:
            return "Radius {}  |  {} across".format(fmt(e.Radius), fmt(2 * e.Radius))
        ok, e = c.TryGetEllipse(self.tol) if c.IsClosed else (False, None)
        if ok:
            return "{} by {}".format(fmt(2 * e.Radius1), fmt(2 * e.Radius2))
        ok, e = (False, None) if c.IsClosed else c.TryGetArc(self.tol)
        return "Length {}".format(fmt(c.GetLength())) + ("  |  radius {}".format(fmt(e.Radius)) if ok else "")


def _blocked(why, ghost):
    d = shapes.Drag({}, ghost, why[:1].upper() + why[1:].rstrip("."))
    d.blocked = True
    return d


def takes(doc, lib, d):
    kind = meta.get(d, meta.TYPE)
    if kind == "opening":
        return True
    if kind != "wall":
        return False
    w = wallnet.find(wallnet.net(doc, lib), d.Id)
    return w is not None and (w.follows or not w.fixed)


def drag(doc, lib, d, ray, eye=None, look=None):
    """The body drag of an assembly, or None when there is none for it here."""
    try:
        if core.is_opening(d):
            h = core.host_of(doc, d)
            return Slide(doc, lib, d, ray) if h is not None and meta.get(h, meta.TYPE) == "wall" else None
        return Shove(doc, lib, d, ray, eye, look)
    except Exception:
        return None


def dot(doc, lib, d, k, ray):
    """What dragging point k of a wall does."""
    try:
        ok, _ = d.Geometry.TryGetPolyline()
        return Point(doc, lib, d, k, ray) if ok else Reshape(doc, lib, d, k, ray)
    except Exception:
        return None
