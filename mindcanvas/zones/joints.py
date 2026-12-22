"""What finishes the line between two zones: a cap flashing on a ledge, or the back of a shadow gap.
Simple level sheets along each stretch of the line, cut at windows and doors."""

from ..components.base import Part
from ..openings import core as openings
from . import model

SHEET_IN = 1.0 / 16
DRIP_IN = 3.0 / 8
LEG_IN = 0.5
LEDGE_IN = 0.25          # faces closer than this count as flush
MATERIAL = "Flashing"


def runs(ctx):
    """[(lower zone, upper zone, s0, s1, z)] in model units along ctx.curve."""
    from . import build
    Z = ctx.zoned
    L = ctx.curve.GetLength()
    flipped = build.reversed_(ctx.raw_curve, ctx.curve)
    out = []
    for i, j, a, b, z in model.lines(Z.setup.rows):
        a, b = a * ctx.s, b * ctx.s
        if flipped:
            a, b = L - b, L - a
        out.append((i, j, max(0.0, a), min(L, b), ctx.base_z + z * ctx.s))
    return out


def _face(c, ctx):
    return max(q.d_ext for q in c.bands if q.component != "void" and q.thickness > ctx.tol)


def section(joint, y_low, y_up, gap, depth, z, u):
    """[(y0, y1, z0, z1)]: the sheets of a joint, seen in section. y: offsets from the wall's line."""
    t, drip, leg = u(SHEET_IN), u(DRIP_IN), u(LEG_IN)
    if joint == "gap":
        back = y_up - depth
        nose = max(y_low, back) + drip
        return [(back, nose, z, z + t), (nose - t, nose, z - leg, z), (back - t, back, z, z + gap)]
    if joint == "ledge":
        if y_low - y_up >= u(LEDGE_IN):
            nose = y_low + drip
        elif abs(y_low - y_up) < u(LEDGE_IN):
            nose = max(y_low, y_up) + drip
        else:
            return []                      # the upper part hangs over: water drips clear
        return [(y_up, nose, z, z + t), (nose - t, nose, z - leg, z)]
    return []


def build(ctx):
    from ..joins import geom as jgeom
    from . import build as zb
    Z = ctx.zoned
    if ctx.lod == "schematic":
        return []
    out = []
    for i, j, s0, s1, z in runs(ctx):
        zone, lo, up = Z.setup.zones[i], Z.zones[i], Z.zones[j]
        if zone is None or lo is None or up is None or zone.joint == "none":
            continue
        sheets = section(zone.joint, _face(lo, ctx), _face(up, ctx), ctx.u(zone.gap), ctx.u(zb.RAISE_IN), z, ctx.u)
        if not sheets:
            continue
        try:
            stretch = zb.piece(lo, s0, s1, z=z)
            solids = []
            for y0, y1, za, zc in sheets:
                solids += jgeom.band_solids(stretch, y1, y0, za, zc, notch=False)
            cuts = [op.cutter(ctx, -op.rx, op.rx, op.rz0, op.rz1, min(q[0] for q in sheets) - ctx.u(1) - op.sag,
                              max(q[1] for q in sheets) + ctx.u(1) + op.sag)
                    for op in ctx.openings if op.rz0 < z + ctx.u(1) and op.rz1 > z - ctx.u(1)
                    and op.s + op.rx > s0 and op.s - op.rx < s1]
            solids = openings.subtract(ctx, solids, cuts, "a zone joint")
        except Exception as ex:
            ctx.warn("The {} between two zones was left out ({}).".format("shadow gap's flashing" if zone.joint == "gap" else "ledge cap", ex))
            continue
        length = round((s1 - s0) / ctx.s, 3)
        for n, b in enumerate(solids):
            out.append(Part(b, MATERIAL, role="flashing", layer_name="Zone joint",
                            extra={"length": length if n == 0 else 0.0, "zone_line": i}))
    return out
