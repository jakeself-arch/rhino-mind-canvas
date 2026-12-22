"""A roof as lines: what it will look like, from its outline and settings alone (well under a millisecond, nothing is
built). Used while a roof is drawn and while one of its handles is dragged."""

import types

from .. import hgeo, units
from . import shape as rshape


class Plan(object):
    """The planes of a roof: outline = plan points (model units), z = the plate's height, st = rshape settings, over =
    how far the roofing's top is above the rafters' bottom (model units), s = inches to model units."""

    def __init__(self, outline, z, st, over, s, tol, metal=False):
        pts = list(outline)
        if hgeo.area(pts) > 0:                      # as geo.orient_driver turns it: the slope of a shed goes by it
            pts = pts[:1] + pts[:0:-1]
        ctx = types.SimpleNamespace(poly_world=hgeo.clean(pts, tol)[0], base_z=z, tol=tol, s=s,
                                    u=lambda v: units.parse_length(v) * s)
        self.z, self.s, self.st, self.over = z, s, st, over
        self.outline = ctx.poly_world
        self.faces = rshape.faces(ctx, st, metal)
        for f in self.faces:
            f.zt = f.zb.up(over)

    def ridge(self):
        """Height of the ridge or the high edge."""
        return max(f.zt(x) for f in self.faces for x, _ in f.poly)

    def lines(self):
        """Polylines (lists of Point3d): every plane's top edge, the underside of the overhang, and the plate line."""
        out = [_ring([hgeo.G.Point3d(x, y, self.z) for x, y in self.outline])]
        for f in self.faces:
            w = f.frame.world
            out.append(_ring([w(x, y, f.zt(x)) for x, y in f.poly]))
            low = hgeo.Line(f.zb.a - 1.0 * self.s, f.zb.b)
            for e in f.edges():
                (xa, ya), (xb, yb) = e.a, e.b
                out.append([w(xa, ya, f.zt(xa)), w(xa, ya, low(xa)), w(xb, yb, low(xb)), w(xb, yb, f.zt(xb))])
        return out

    def text(self):
        st = self.st
        name = st["shape"].capitalize()
        return name if st["shape"] == "flat" else "{}, {:g} in 12".format(name, float(st["pitch"]))


def _ring(pts):
    return pts + [hgeo.G.Point3d(pts[0])]


def of_style(lib, name, params, outline, z, s, tol):
    """The Plan of a roof that isn't there yet: a style and its settings."""
    asm = lib.assembly(name)
    layers = [lib.resolve_layer(x) for x in (params.get("layers") or asm.get("layers") or [])]
    core = next((i for i, l in enumerate(layers) if l.get("component") == "rafters" or l.get("core")), len(layers) - 1)
    over = sum(units.parse_length(l.get("thickness", 0)) for l in layers[:core + 1]) * s
    return Plan(outline, z, rshape.merged(asm, params), over, s, tol)
