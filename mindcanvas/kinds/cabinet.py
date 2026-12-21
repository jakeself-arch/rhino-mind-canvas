"""Cabinets: a horizontal line or polyline along the wall = one run of cabinets, laid out equally.

The line is the back of the cabinets (the wall's face). `side` says on which side of it, in the
direction it was drawn, they stand. The assembly is the cabinet STYLE (mindcanvas/cabinets/style.py).

Driver params (JSON on the line; lengths in inches), all optional: every key of
cabinets.catalog.SETTINGS (run = kitchen | base | wall | tall | vanity | island | bookcase | bench sets
their defaults), and

    pieces       what stands where in the run (cabinets/layout.py): fixed widths, appliance openings,
                 other types; the rest is divided equally
    own_style    a detached run's own copy of its style (cabinets/style.py)

Straight lines and polylines only. Turning toward the front makes an inside corner cabinet, turning
away an outside corner.
"""

import Rhino

from .. import geo, meta, units
from ..cabinets import build as cabbuild
from ..cabinets import fixtures
from ..cabinets import layout as cablayout
from ..cabinets import style as cabstyle
from ..components.base import BuildContext

G = Rhino.Geometry
KIND = "cabinet"
DEFAULTS = {"run": "kitchen", "side": "right"}
REACH_IN = 18.0          # windows and doors this near the line belong to the wall behind it


def points(curve, s, tol):
    """The line's corners in inches [(x, y)]; raises GeometryError for curves."""
    ok, pl = curve.TryGetPolyline()
    if ok:
        pts = list(pl)
    elif curve.IsLinear(tol):
        pts = [curve.PointAtStart, curve.PointAtEnd]
    else:
        segs = curve.DuplicateSegments()
        if not segs or not all(c.IsLinear(tol) for c in segs):
            raise geo.GeometryError("Cabinets follow straight lines and polylines, not curves.")
        pts = [segs[0].PointAtStart] + [c.PointAtEnd for c in segs]
    return [(p.X / s, p.Y / s) for p in pts]


def openings_of(doc):
    """[(start, end, height in inches)] of every window and door line in the model."""
    out = []
    for o in meta.all_drivers(doc, "opening"):
        g = o.Geometry
        if o.IsDeleted or not isinstance(g, G.Curve):
            continue
        try:
            out.append((g.PointAtStart, g.PointAtEnd, units.parse_length(meta.params(o).get("height"))))
        except (TypeError, ValueError):
            pass
    return out


def nearby_openings(doc, curve, base_z, s, known=None):
    """[(x0, y0, x1, y1, sill, head)] (inches, heights above base_z) of the windows and doors whose
    line lies near the run. known = openings_of(doc), read once by the previews."""
    bb = curve.GetBoundingBox(True)
    r = REACH_IN * s
    out = []
    for a, b, h in openings_of(doc) if known is None else known:
        if max(a.X, b.X) < bb.Min.X - r or min(a.X, b.X) > bb.Max.X + r or max(a.Y, b.Y) < bb.Min.Y - r \
                or min(a.Y, b.Y) > bb.Max.Y + r:
            continue
        z = (a.Z - base_z) / s
        out.append((a.X / s, a.Y / s, b.X / s, b.Y / s, z, z + h))
    return out


def make_context(doc, lib, driver_obj, assembly_name, params):
    assembly = lib.assembly(assembly_name)
    tol = doc.ModelAbsoluteTolerance
    curve = driver_obj.Geometry
    if not isinstance(curve, G.Curve):
        raise geo.GeometryError("A run of cabinets is driven by a line.")
    geo.check_horizontal(curve, tol)
    s = units.inch_scale(doc)
    st = cablayout.settings(params)
    base_z = curve.PointAtStart.Z + st["base_offset"] * s
    near = nearby_openings(doc, curve, base_z, s) if st["openings"] else []
    run = cablayout.solve(points(curve, s, tol), params, near)
    top = max([u.z1 for u in run.units] + [c.z1 for c in run.corners] + [1.0])
    ctx = BuildContext(doc, lib, assembly_name, assembly, params, curve, base_z, top * s, st["lod"])
    ctx.run = run
    ctx.style = cabstyle.effective(assembly_name, assembly, params)
    for w in run.warnings:
        ctx.warn(w)
    return ctx


def build(ctx):
    return cabbuild.parts(ctx)


def update_params(doc, driver, changes, lib=None):
    """engine.update_params for runs: values are checked before the run changes, and "length"
    (which is the line's own) makes the line longer or shorter."""
    from .. import library
    from ..cabinets import edit
    return edit.change(doc, lib or library.get(), driver, changes)


def slots(ctx):
    """[(fixtures.Slot, Plane)] of the run's openings for appliances and sinks; the plane's origin
    is the opening's left back corner on the floor, X = right seen from the front, Y = into the wall."""
    return [(sl, cabbuild.plane(ctx, sl.origin, sl.X)) for sl in fixtures.slots(ctx.run, ctx.style)]


def describe(ctx):
    return cablayout.describe(ctx.run)


def station(ctx, point):
    """(inches along the path, inches in front of the line) of a model point."""
    p = (point.X / ctx.s, point.Y / ctx.s)
    best = None
    for leg in ctx.run.path.legs:
        x, out = leg.local(p)
        x = min(max(x, 0.0), leg.L)
        q = leg.pt(x)
        d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2
        if best is None or d < best[0]:
            best = (d, leg.start + x, out)
    return best[1], best[2]


def unit_at(ctx, point):
    """The cabinet at a model point: the wall row above the counter, else the bottom one."""
    s, _ = station(ctx, point)
    st = ctx.run.st
    z = (point.Z - ctx.base_z) / ctx.s
    if st["base"]:
        u = ctx.run.unit_at(s, "base")
        if u is not None and (u.tall or not st["uppers"] or z < 0.5 * (st["base_height"] + st["upper_bottom"])):
            return u
    return ctx.run.unit_at(s, "upper") or ctx.run.unit_at(s, "base")


def section_frame(ctx, point):
    """Cut across the run at `point` (X = plane normal, along the run; Y = into the wall)."""
    s, _ = station(ctx, point)
    leg = ctx.run.path.leg_at(s)
    st = ctx.run.st
    q = leg.pt(s - leg.start)
    front = max(st["base_depth"] if st["base"] else 0, st["upper_depth"] if st["uppers"] else 0) + 3
    return cabbuild.plane(ctx, q, leg.X), {"d_ext": (st["counter_back"] + 1) * ctx.s, "d_int": -front * ctx.s,
                                           "z0": ctx.base_z, "z1": ctx.base_z + ctx.height, "t": 0.0}
