"""A small house of boxes with real wall, door and window drivers, and stand-in linework for it: cut boxes and
hidden-line edges of axis-aligned solids. It takes the place of the drawing engine, which needs Rhino."""

import json

import sheet_doc as sd
from mindcanvas import meta
from mindcanvas.sheets import diff, views

FT = 1.0


class House(object):
    """Model units: feet. walls = [(x0, y0, x1, y1, z0, z1)]"""

    def __init__(self, doc=None):
        self.doc = doc or sd.Doc()
        self.solids = {}                     # object id -> True when it can be cut
        L = sd.Layer()
        L.Name = "House"
        self.layer = self.doc.Layers.Add(L)

    def box(self, x0, y0, z0, x1, y1, z1, material="Wood", role="solid", **user):
        a = sd.Attributes()
        a.LayerIndex = self.layer
        a.SetUserString("mc.material", material)
        a.SetUserString("mc.role", role)
        for k, v in user.items():
            a.SetUserString(k, v)
        i = self.doc.Objects.Add(sd.Brep(min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1)), a)
        self.solids[i] = True
        return i

    def driver(self, pts, kind, assembly, params, **user):
        a = sd.Attributes()
        a.LayerIndex = self.layer
        for k, v in dict({"mc.kind": "driver", "mc.type": kind, "mc.assembly": assembly, "mc.params": json.dumps(params)}, **user).items():
            a.SetUserString(k, v)
        return self.doc.Objects.Add(sd.PolylineCurve([sd.Point3d(*p) for p in pts]), a)

    def wall(self, a, b, z, h, t=0.5, assembly="Ext - 2x6 Wood, Fiber Cement", openings=(), **params):
        """A straight wall from a to b (axis-aligned), its exterior on the left, with openings
        [(type, distance, width, height, sill)] in feet."""
        w = self.driver([(a[0], a[1], z), (b[0], b[1], z)], "wall", assembly, dict(params, height=h * 12))
        L = abs(b[0] - a[0]) + abs(b[1] - a[1])
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        n = (-u[1], u[0])

        def solid(s0, s1, z0, z1, y0=-t, y1=0.0, **k):
            p, q = (a[0] + u[0] * s0 + n[0] * y0, a[1] + u[1] * s0 + n[1] * y0), (a[0] + u[0] * s1 + n[0] * y1, a[1] + u[1] * s1 + n[1] * y1)
            return self.box(p[0], p[1], z0, q[0], q[1], z1, **k)
        s, ids = 0.0, []
        for name, at, ow, oh, sill in sorted(openings, key=lambda o: o[1]):
            s0, s1 = at - 0.5 * ow, at + 0.5 * ow
            solid(s, s0, z, z + h)
            if sill > 0:
                solid(s0, s1, z, z + sill)
            solid(s0, s1, z + sill + oh, z + h)
            p, q = [(a[0] + u[0] * v, a[1] + u[1] * v, z + sill) for v in (s0, s1)]
            door = name.startswith("Door")
            ids.append(self.driver([p, q], "opening", name, {"width": ow * 12, "height": oh * 12, "sill": sill * 12, "station": at * 12},
                                   **{"mc.host": str(w)}))
            if door:
                solid(s0 + 0.1, s1 - 0.1, z, z + oh - 0.1, -0.5 * t - 0.07, -0.5 * t + 0.07, material="Wood Door", role="leaf")
                self.swing(a, u, n, s0 + 0.1, s1 - 0.1, z, t)
            else:
                f = 0.15
                for r in ((s0, s1, z + sill, z + sill + f), (s0, s1, z + sill + oh - f, z + sill + oh), (s0, s0 + f, z + sill + f, z + sill + oh - f),
                          (s1 - f, s1, z + sill + f, z + sill + oh - f)):
                    solid(r[0], r[1], r[2], r[3], -0.7 * t, -0.25 * t, material="Wood Window", role="frame")
                solid(s0 + f, s1 - f, z + sill + f, z + sill + oh - f, -0.5 * t - 0.03, -0.5 * t + 0.03, material="Glass", role="glass")
            s = s1
        solid(s, L, z, z + h)
        return w, ids

    def swing(self, a, u, n, s0, s1, z, t):
        import math
        r = s1 - s0
        pts = [(s0 + r * math.sin(k * math.pi / 48), -t * 0.5 - r * math.cos(k * math.pi / 48)) for k in range(25)]
        for q in (pts, [(s0, -t * 0.5), (s0, -t * 0.5 - r)]):
            at = sd.Attributes()
            at.LayerIndex = self.layer
            at.SetUserString("mc.role", "swing")
            self.doc.Objects.Add(sd.PolylineCurve([sd.Point3d(a[0] + u[0] * s + n[0] * y, a[1] + u[1] * s + n[1] * y, z) for s, y in q]), at)

    def move(self, i, dx, dy, dz=0.0):
        self.doc.Objects.Transform(i, sd.Transform.Translation(dx, dy, dz), True)


def cottage(doc=None):
    """A low, L-shaped house: main bar, glazed corner, flat roofs at two heights."""
    H = House(doc)
    W, D, h = 44.0, 26.0, 9.0
    win, big = "Window - Casement", "Window - Fixed"
    H.wall((0, D), (W, D), 0, h, openings=[(win, 6, 2.5, 4, 3), (win, 12, 2.5, 4, 3), (win, 25, 4, 2, 5), ("Door - Wood Flush", 36, 3, 7, 0)])      # north
    H.wall((W, D), (W, 0), 0, h, openings=[(win, 8, 2.5, 4, 3), (win, 18, 2.5, 4, 3)])                                                        # east
    H.wall((W, 0), (0, 0), 0, h, openings=[(win, 8, 3, 5, 2.5), (big, 21, 8, 7.5, 0.5), ("Door - Wood Flush", 29, 3, 7, 0), (big, 37, 8, 7.5, 0.5)])   # south
    H.wall((0, 0), (0, D), 0, h, openings=[(big, 7, 6, 7.5, 0.5), (win, 20, 2.5, 4, 3)])                                                      # west
    part = "Int - 2x4 Wood Partition"
    H.wall((28, 0.5), (28, D - 0.5), 0, h, 0.4, part, [("Door - Wood Flush", 13, 32 / 12.0, 7, 0)])
    H.wall((28, 11), (W - 0.5, 11), 0, h, 0.4, part, [("Door - Wood Flush", 4, 32 / 12.0, 7, 0)])
    H.wall((18, 16), (18, D - 0.5), 0, h, 0.4, part, [("Door - Wood Flush", 2.5, 32 / 12.0, 7, 0)])
    H.wall((0.5, 16), (18, 16), 0, h, 0.4, part)
    H.box(-0.3, -0.3, -1.2, W + 0.3, D + 0.3, 0, "Concrete", "slab")
    H.box(-2, -3, h, W + 2, D + 2, h + 1.0, "Wood Trim", "roof")
    H.box(16, 13, h + 1.0, W + 1, D + 1, h + 1.8, "Wood Trim", "roof")
    for x0, x1 in ((1, 3.2), (3.4, 5.6), (5.8, 8), (8.2, 10.4)):          # a kitchen along the partition
        H.box(x0, 13.8, 0, x1, 15.6, 3, "Paint", "cabinet")
    H.box(2.5, 7.5, 0, 10, 10.5, 3, "Paint", "cabinet")
    for x in (3, 13, 23, 33, 43):                                      # porch posts
        H.box(x - 0.2, -2.7, 0, x + 0.2, -2.3, h, "Steel", "post")
    H.box(-1, -4, -0.6, W + 1, -0.3, -0.1, "Concrete", "slab")
    return H


# -- stand-in linework -----------------------------------------------------------------------------------------------------
def _minus(seg, r):
    """What a rectangle leaves of an axis-aligned segment (behind it)."""
    (x0, y0), (x1, y1) = seg
    e = 1e-6
    if abs(y0 - y1) < e:
        if not r[1] + e < y0 < r[3] - e:
            return [seg]
        a, b = sorted((x0, x1))
        return [((p, y0), (q, y0)) for p, q in ((a, min(b, r[0])), (max(a, r[2]), b)) if q - p > 1e-4]
    if not r[0] + e < x0 < r[2] - e:
        return [seg]
    a, b = sorted((y0, y1))
    return [((x0, p), (x0, q)) for p, q in ((a, min(b, r[1])), (max(a, r[3]), b)) if q - p > 1e-4]


def _outline(rects):
    """Outline segments of the union of rectangles: edges that no other rectangle covers or touches from outside."""
    e = 1e-5
    segs = []
    xs = sorted(set(round(v, 6) for r in rects for v in (r[0], r[2])))
    ys = sorted(set(round(v, 6) for r in rects for v in (r[1], r[3])))
    full = lambda x, y: any(r[0] - e < x < r[2] + e and r[1] - e < y < r[3] + e for r in rects)
    ins = {}
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            if xs[i + 1] - xs[i] > e and ys[j + 1] - ys[j] > e:
                ins[(i, j)] = full(0.5 * (xs[i] + xs[i + 1]), 0.5 * (ys[j] + ys[j + 1]))
    def runs(cells, make):
        cur = None
        for a, b, on in cells:
            if on and cur and abs(cur[1] - a) < e:
                cur[1] = b
            elif on:
                if cur:
                    segs.append(make(*cur))
                cur = [a, b]
        if cur:
            segs.append(make(*cur))
    for j in range(len(ys)):
        runs([(xs[i], xs[i + 1], ins.get((i, j), False) != ins.get((i, j - 1), False)) for i in range(len(xs) - 1)],
             lambda a, b, y=ys[j]: ((a, y), (b, y)))
    for i in range(len(xs)):
        runs([(ys[j], ys[j + 1], ins.get((i, j), False) != ins.get((i - 1, j), False)) for j in range(len(ys) - 1)],
             lambda a, b, x=xs[i]: ((x, a), (x, b)))
    return segs


def draw(doc, d, corners, lib=None):
    """views.draw for boxes."""
    s = 1.0 / (d.scale * doc.k_model)
    crop = tuple(v * s for v in d.crop)
    boxes = []
    for o in doc.Objects.live():
        if isinstance(o.Geometry, sd.Brep):
            ps = [d.local((p.X, p.Y, p.Z)) for p in o.Geometry.P]
            r = (min(p[0] for p in ps) * s, min(p[1] for p in ps) * s, max(p[0] for p in ps) * s, max(p[1] for p in ps) * s)
            boxes.append((r, min(p[2] for p in ps), max(p[2] for p in ps), o.Attributes.GetUserString("mc.role")))
    items = []

    def line(layer, seg):
        for part in diff.clip_line(list(seg), crop):
            items.append(diff.Item(diff.LINE, layer, part))
    cut, seen = [], []
    for r, w0, w1, role in boxes:
        if d.cut and w0 < -1e-6 and w1 > 1e-6:
            cut.append((r, role))
        elif (not d.cut or w1 <= 1e-6) and not (d.depth and w1 < -d.depth):
            seen.append((r, min(w1, 0.0) if d.cut else w1, role))
    front = [(r, 1e9) for r, _ in cut] + [(r, w) for r, w, _ in seen]
    for r, w, role in seen:
        segs = [((r[0], r[1]), (r[2], r[1])), ((r[2], r[1]), (r[2], r[3])), ((r[2], r[3]), (r[0], r[3])), ((r[0], r[3]), (r[0], r[1]))]
        flat = [q for q, v in front if abs(v - w) < 1e-6 and q != r]
        for r2, v in front:
            if v > w + 1e-6:
                segs = [p for g in segs for p in _minus(g, r2)]
        if role == "solid":                       # wall pieces in one plane read as one wall
            segs = [g for g in segs if not any(_on(g, q) for q in flat)]
        for g in segs:
            line("Outline" if role in ("roof", "slab") else "Edges", g)
    for r, role in cut:
        lp = diff.clip_loop([(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], crop)
        if lp:
            items.append(diff.Item(diff.FILL, "White fill", loops=[lp]))
    solid = [r for r, role in cut if role in ("solid", "slab", "roof", "post")]
    for g in _outline(solid) if solid else []:
        line("Cut", g)
    for r, role in cut:
        if role in ("glass", "frame", "leaf", "cabinet"):
            for g in _outline([r]):
                line("Cut layers", g)
    return items + views.swings(doc, d), []


def _on(g, r):
    """Does an edge lie on the border of another box in the same plane?"""
    e = 1e-4
    (x0, y0), (x1, y1) = g
    if abs(x0 - x1) < e:
        return (abs(x0 - r[0]) < e or abs(x0 - r[2]) < e) and max(y0, y1) <= r[3] + e and min(y0, y1) >= r[1] - e
    return (abs(y0 - r[1]) < e or abs(y0 - r[3]) < e) and max(x0, x1) <= r[2] + e and min(x0, x1) >= r[0] - e


views.draw = draw
