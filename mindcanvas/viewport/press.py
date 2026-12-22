"""Pressing on a thing itself: a click selects it, a drag moves it, as an arrow of its own would.

    takes(doc, lib, driver)          is a press on it ours, or Rhino's own?
    drag(doc, lib, driver, ray, eye) an object with move(ray, fine, reach) -> shapes.Drag, or None
    dot(doc, lib, driver, k, ray)    the same for a dot (an end or a corner of a wall)

Windows and doors slide along their wall (sliding.py says where they stop), walls go sideways with what is joined to them or,
on their own, anywhere (pushing.py). While the mouse moves only an outline is drawn; overlay.apply rebuilds once, when the
button is let go. Curved walls and walls a solid drives are left to Rhino's own drag.
"""

import Rhino

from .. import meta, pushing, runs, sliding, units, wallnet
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


def hit(wall, s, ray, eye):
    """(piece, point) of a wall (runs.Wall) under the mouse: the nearest face that the ray goes through, or None."""
    best = None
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
            far = p.DistanceTo(eye) if eye is not None else 0.0
            if best is None or far < best[0]:
                best = (far, r.i, p)
    return best[1:] if best else None


def _boxes(walls, move, s):
    """The outline of every wall a move changes, at its foot and its top."""
    out = []
    for w in walls:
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

    def __init__(self, doc, lib, d, ray, eye):
        self.s = units.inch_scale(doc)
        self.walls = wallnet.net(doc, lib)
        self.wall = wallnet.find(self.walls, d.Id)
        i, self.spot = hit(self.wall, self.s, ray, eye) or (None, None)
        if i is None:
            raise ValueError("The mouse is not on the wall")
        self.way = pushing.grab(self.walls, self.wall, i, wallnet.pairs(wallnet.locks(doc)))
        self.free = isinstance(self.way, pushing.Free)
        self.n = G.Vector3d(*(self.wall.run(i).n + (0.0,)))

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


class Bend(object):
    """An arc: its ends move and it keeps its bend; its middle makes it rounder or flatter."""
    label, name = "Bend", "Wall"

    def __init__(self, doc, lib, d, k, ray):
        self.doc, self.s, self.k = doc, units.inch_scale(doc), k
        c = d.Geometry
        self.p = [c.PointAtStart, c.PointAtNormalizedLength(0.5), c.PointAtEnd]
        self.spot = self.p[k]
        self.start = _plane_point(ray, self.spot)
        if self.start is None:
            raise ValueError("The view runs along the ground")

    def move(self, ray, fine, reach=None):
        now = _plane_point(ray, self.spot)
        if now is None:
            return None
        q = now - self.start
        step = (shapes.FINE_IN if fine else shapes.STEP_IN) * self.s
        r = lambda v: round(v / step) * step
        a, m, b = [G.Point3d(p) for p in self.p]
        v = G.Vector3d(r(q.X), r(q.Y), 0.0)
        c0 = a + (b - a) * 0.5
        if self.k == 1:
            side = m - c0
            side = side * (1.0 / side.Length)
            m = m + side * r(q * side)
        else:
            if self.k == 0:
                a = a + v
            else:
                b = b + v
            c1, old, new = a + (b - a) * 0.5, self.p[2] - self.p[0], b - a
            bulge = (m - c0) * (new.Length / old.Length)
            left = G.Vector3d(-old.Y, old.X, 0.0)
            side = 1.0 if bulge * left > 0 else -1.0
            out = G.Vector3d(-new.Y, new.X, 0.0) * (side * bulge.Length / new.Length)
            m = c1 + out
        arc = G.Arc(a, m, b)
        if not arc.IsValid:
            d = shapes.Drag({}, [], "An arc needs a bend")
            d.blocked = True
            return d
        curve = G.ArcCurve(arc)
        same = max(abs(v.X), abs(v.Y)) < 1e-9 if self.k != 1 else m.DistanceTo(self.p[1]) < 1e-9
        return shapes.Drag({} if same else {"curve": curve}, [shapes.pts(curve, n=24)], "Length {}  |  radius {}".format(
            shapes.fmt(curve.GetLength() / self.s), shapes.fmt(arc.Radius / self.s)))


def takes(doc, lib, d):
    kind = meta.get(d, meta.TYPE)
    if kind == "opening":
        return True
    if kind != "wall":
        return False
    w = wallnet.find(wallnet.net(doc, lib), d.Id)
    return w is not None and not w.fixed


def drag(doc, lib, d, ray, eye=None):
    """The body drag of an assembly, or None when there is none for it here."""
    try:
        if core.is_opening(d):
            h = core.host_of(doc, d)
            return Slide(doc, lib, d, ray) if h is not None and meta.get(h, meta.TYPE) == "wall" else None
        return Shove(doc, lib, d, ray, eye)
    except Exception:
        return None


def dot(doc, lib, d, k, ray):
    """What dragging point k of a wall does."""
    try:
        ok, _ = d.Geometry.TryGetPolyline()
        return Point(doc, lib, d, k, ray) if ok else Bend(doc, lib, d, k, ray)
    except Exception:
        return None
