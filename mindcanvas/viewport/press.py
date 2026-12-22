"""Pressing on a thing itself: a click selects it, a drag moves it, as an arrow of its own would.

    target(doc, view, xy, driver)    what a press at xy takes when `driver` is what the mouse is on
    drag(doc, lib, driver, view, xy) an object with move(view, xy, fine) -> shapes.Drag, or None

Windows and doors slide along their wall (sliding.py says where they stop). While the mouse moves only an outline is
drawn; overlay.apply rebuilds the wall once, when the button is let go.
"""

import Rhino

from .. import meta, sliding, units, wallnet
from ..openings import core
from . import shapes

G = Rhino.Geometry
KINDS = ("opening",)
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

    def move(self, ray, fine):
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


def drag(doc, lib, d, ray):
    """The body drag of an assembly, or None when there is none for it here."""
    try:
        if core.is_opening(d):
            h = core.host_of(doc, d)
            return Slide(doc, lib, d, ray) if h is not None and meta.get(h, meta.TYPE) == "wall" else None
    except Exception:
        return None
    return None
