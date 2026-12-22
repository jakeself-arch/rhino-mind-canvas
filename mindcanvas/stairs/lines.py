"""A stair as lines, before it is built: every tread and riser and the underside, from the same layout the solids come
from (kinds/stair.context). Cheap enough to draw at every move of the mouse."""

import Rhino

G = Rhino.Geometry


def _ring(ctx, a, b, z):
    """Around cuts a..b; z(j) = the height at cut j above the base (inches)."""
    cuts, s = ctx.layout.cuts, ctx.s
    p = [G.Point3d(cuts[j].c[0] * s, cuts[j].c[1] * s, ctx.base_z + z(j) * s) for j in range(a, b + 1)]
    p += [G.Point3d(cuts[j].o[0] * s, cuts[j].o[1] * s, ctx.base_z + z(j) * s) for j in range(b, a - 1, -1)]
    return p + [G.Point3d(p[0])]


def of(ctx, plates):
    """Polylines. plates = kinds/stair.plates(ctx)."""
    lay, s = ctx.layout, ctx.s
    out = [_ring(ctx, a, b, lambda j, a=a, bottoms=bottoms: bottoms[j - a]) for a, b, bottoms in plates]
    if len(plates) > 1 or ctx.settings["style"] == "open":
        return out + [_ring(ctx, a, b, lambda j, a=a: lay.top(a)) for a, b, _ in plates]
    point = lambda p, z: G.Point3d(p[0] * s, p[1] * s, ctx.base_z + z * s)
    n = len(lay.levels)
    for side in ("c", "o"):                                       # the sawtooth on both sides
        at = [getattr(c, side) for c in lay.cuts]
        line = [point(at[0], plates[0][2][0])]
        for k in range(n):
            z = lay.top(k)
            if k == 0 or lay.levels[k] != lay.levels[k - 1]:
                line.append(point(at[k], z))
            line.append(point(at[k + 1], z))
        out.append(line + [point(at[n], plates[0][2][-1])])
    for k in range(n + 1):                                        # the front edge of every tread, and the last one's back
        if k in (0, n) or lay.levels[k] != lay.levels[k - 1]:
            z = lay.top(min(k, n - 1))
            out.append([point(lay.cuts[k].c, z), point(lay.cuts[k].o, z)])
    return out
