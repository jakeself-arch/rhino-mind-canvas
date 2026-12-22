"""The small drawing of a wall in the panel: its face seen from outside, squeezed into a box, with its parts, the lines
between them and its windows and doors. Numbers only (eto/zonerows.py paints it).

    k = Sketch(wall, width, height)
    k.parts()               [[(x0, y0, x1, y1)]]: the boxes of every part, bottom up; the last is the wall's own style
    k.lines()               [[(x, y)]]: the line on top of every lower part
    k.windows()             [(x0, y0, x1, y1)]
    k.at(x, y)              ("line", i, k) a level piece, ("step", i, k) an upright, or ("part", i)
    k.dragged(grip, x, y)   the zones with that piece or step where the mouse is; ZoneError when it can't be there
"""

from . import edit, model

NEAR = 6.0              # pixels


class Sketch(object):
    def __init__(self, wall, width, height, raw=None):
        self.w, self.W, self.H = wall, float(width), float(height)
        self.raw = wall.raw if raw is None else raw
        self.zones = model.parse(self.raw)
        c = wall.info.curve
        same = c.PointAtStart.DistanceTo(wall.line.PointAtStart) <= c.PointAtStart.DistanceTo(wall.line.PointAtEnd)
        if c.IsClosed:
            same = not wall.params.get("flip")
        self.mirrored = same            # the outside is on the left of the line: from there it runs right to left

    # -- places
    def x(self, station):
        t = min(max(station / self.w.length, 0.0), 1.0)
        return self.W * (1.0 - t if self.mirrored else t)

    def y(self, h):
        return self.H * (1.0 - min(max(h / self.w.height, 0.0), 1.0))

    def station(self, x):
        t = min(max(x / self.W, 0.0), 1.0)
        return self.w.length * (1.0 - t if self.mirrored else t)

    def height(self, y):
        return self.w.height * (1.0 - min(max(y / self.H, 0.0), 1.0))

    def from_left(self, station):
        """A station as the distance from the left end, seen from outside (and back)."""
        return self.w.length - station if self.mirrored else station

    def _box(self, a, b, z0, z1):
        xa, xb = sorted((self.x(a), self.x(b)))
        return xa, self.y(z1), xb, self.y(z0)

    # -- what is drawn
    def parts(self):
        out = [[] for _ in range(len(self.zones) + 1)]
        for a, b in self._cells():
            z = 0.0
            for i, top in enumerate([min(q.line.at(0.5 * (a + b)), self.w.height) for q in self.zones] + [self.w.height]):
                if top > z + 1e-6:
                    out[i].append(self._box(a, b, z, top))
                    z = top
        return out

    def _cells(self):
        cuts = sorted(set([0.0, self.w.length] + [s for q in self.zones for s, _ in q.line.steps if 0 < s < self.w.length - 1e-6]))
        return list(zip(cuts, cuts[1:]))

    def lines(self):
        out = []
        for i in range(len(self.zones)):
            pts = []
            for q in edit.stretches(self.w, i, self.raw):
                pts += [(self.x(q.a), self.y(q.h)), (self.x(q.b), self.y(q.h))]
            out.append(pts)
        return out

    def windows(self):
        return [self._box(max(0.0, st - 0.5 * w), min(self.w.length, st + 0.5 * w), sill, min(sill + h, self.w.height))
                for st, w, sill, h, _ in self.w.openings()]

    # -- the mouse
    def at(self, x, y):
        best = None
        for i in range(len(self.zones)):
            qs = edit.stretches(self.w, i, self.raw)
            for k, q in enumerate(qs):
                xa, xb = sorted((self.x(q.a), self.x(q.b)))
                if q.h < self.w.height - 1e-6 and xa <= x <= xb and abs(self.y(q.h) - y) <= NEAR:
                    d = (abs(self.y(q.h) - y), ("line", i, k))
                    best = d if best is None or d[0] < best[0] else best
                if k:
                    ya, yb = sorted((self.y(qs[k - 1].h), self.y(q.h)))
                    if ya - 2 <= y <= yb + 2 and abs(self.x(q.a) - x) <= NEAR:
                        d = (abs(self.x(q.a) - x) + 0.5, ("step", i, k))
                        best = d if best is None or d[0] < best[0] else best
        return best[1] if best else ("part", self.part_at(x, y))

    def part_at(self, x, y):
        st, h = self.station(x), self.height(y)
        for i, q in enumerate(self.zones):
            if h < min(q.line.at(st), self.w.height):
                return i
        return len(self.zones)

    def dragged(self, grip, x, y, fine=False):
        what, i, k = grip
        qs = edit.stretches(self.w, i)
        q = qs[k]
        if what == "line":
            mid = 0.5 * (q.a + q.b)
            h = self.w.snap_height(self.height(y), mid, fine, self.w.name(i))
            if len(qs) == 1:                                    # down to the floor would be the end of the part: Remove does that
                h = max(h, model.MIN_ZONE)
            return model.move(self.w.raw, i, mid, h, self.w.length, self.w.height)
        return model.slide(self.w.raw, i, q.a, self.w.snap_station(self.station(x), fine), self.w.length)
