"""Stairs in the viewports (viewport/shapes.py): their lines, their handles, and the stair every handle makes while it is
dragged, with its risers and treads counted again. The ends catch where the treads come out even."""

from .. import geo, meta, units
from ..kinds import stair as stairkind
from ..stairs import path
from ..stairs.plan import TREAD_MAX, TREAD_MIN
from . import shapes

G = shapes.G
CATCH_IN = 3.0
TREADS = (10.0, 10.5, 11.0, 12.0)      # depths an end catches on
MIN_WIDTH = 12.0
MAX_LANDINGS = 8


def look(doc, lib, curve, name, params):
    """(polylines, context) of a stair, or (None, why not)."""
    try:
        ctx = stairkind.context(doc, lib, curve, name, params)
        return stairkind.lines(ctx), ctx
    except (geo.GeometryError, ValueError) as ex:
        return None, str(ex)


def shape(doc, lib, d):
    s, name, params, drawn = units.inch_scale(doc), meta.get(d, meta.ASSEMBLY), meta.params(d), d.Geometry
    ctx = stairkind.make_context(doc, lib, d, name, params)
    lay, z0 = ctx.layout, ctx.base_z
    out = shapes.Shape("stair", d)
    out.outline = stairkind.lines(ctx)
    step, fmt = shapes.length_step, shapes.fmt

    def drag(changes, text):
        """text(context) -> the tag."""
        try:
            curve, prm = path.changed(drawn, params, changes, s)
        except path.Refused as ex:
            return shapes.Drag({}, out.outline, str(ex))
        lines, got = look(doc, lib, curve or drawn, name, prm)
        if lines is None:
            return shapes.Drag({}, out.outline, got)
        return shapes.Drag(changes, lines, text(got))

    def at(cut, z, f=0.5):
        c, o = lay.cuts[cut].c, lay.cuts[cut].o
        return G.Point3d((c[0] + (o[0] - c[0]) * f) * s, (c[1] + (o[1] - c[1]) * f) * s, z0 + z * s)

    def way(i, j):
        """The direction of travel from cut i to cut j."""
        a, b = lay.cuts[i].mid, lay.cuts[j].mid
        return G.Vector3d(b[0] - a[0], b[1] - a[1], 0)

    def across(cut, sign=1.0):
        c, o = lay.cuts[cut].c, lay.cuts[cut].o
        return G.Vector3d((o[0] - c[0]) * sign, (o[1] - c[1]) * sign, 0)

    last = len(lay.cuts) - 1
    flights = [(a, b) for a, b in lay.ranges() if lay.levels[a] != lay.levels[b - 1]] or [(0, last)]
    a, b = max(flights, key=lambda r: lay.cuts[r[1]].s - lay.cuts[r[0]].s)
    mid = (a + b) // 2
    H = shapes.Handle

    # -- sizes
    width, height = lay.width, lay.height
    base = units.parse_length(params.get("base_offset", 0))

    def wider(t, fine):
        w = round(max(shapes.snap(width + t / s, step(fine)), MIN_WIDTH), 4)
        return drag({"width": w}, lambda c: "Width {}".format(fmt(w)))

    def higher(t, fine):
        h = round(max(shapes.snap(height + t / s / lay.floors, step(fine)), 12.0), 4)
        return drag({"height": h}, lambda c: "Floor to floor {}, {} risers @ {}".format(fmt(h), c.layout.per_floor, fmt(c.layout.R)))

    def lower(t, fine):
        e = round(base - shapes.snap(t / s, step(fine)), 4)
        return shapes.Drag({"base_offset": e}, shapes.lifted(out.outline, (e - base) * s), "Elevation " + fmt(e))

    out.handles += [H("width", "Width", at(mid, lay.top(mid), 1.0), across(mid), wider),
                    H("height", "Floor to floor", at(last, lay.rise), G.Vector3d.ZAxis, higher),
                    H("elevation", "Elevation", at(0, 0.0), -G.Vector3d.ZAxis, lower)]

    # -- clicks
    other = "right" if ctx.sigma < 0 else "left"
    turned = stairkind.turned(params)
    near = a + (b - a) // 4
    out.handles += [H("side", "Other side", at(near, lay.top(near), 0.0), across(near, -1.0),
                      lambda t, fine: drag({"side": other}, lambda c: "Click: to the other side of its line"), click=True),
                    H("turn", "Way up", at(mid, lay.top(mid)), way(mid, mid + 1 if mid < last else mid),
                      lambda t, fine: drag(turned, lambda c: "Click: up the other way"), click=True)]

    # -- the line it is drawn on
    pts = path.points(drawn, s)
    if pts is not None:
        flip = bool(params.get("flip"))
        for key, label, end, cut, z, axis in (
                ("bottom", "Bottom", -1 if flip else 0, 0, 0.5 * lay.R, way(1, 0)),
                ("top", "Top", 0 if flip else -1, last, lay.rise, way(last - 1, last))):
            out.handles.append(H(key, label, at(cut, z), axis, _end(drag, lay, end, key == "bottom", s)))
        if len(pts) > 2:
            for i in range(len(pts) - 1):
                p, q, u, L = path.leg(pts, i)
                mz = min(range(last), key=lambda j: _far(lay.cuts[j].c, (0.5 * (p[0] + q[0]), 0.5 * (p[1] + q[1]))))
                k = ctx.sigma * (-1.0 if flip else 1.0)          # away from the stair
                out.handles.append(H("leg{}".format(i), "Move this side",
                                     G.Point3d(0.5 * (p[0] + q[0]) * s, 0.5 * (p[1] + q[1]) * s, z0 + lay.top(mz) * s),
                                     G.Vector3d(u[1] * k, -u[0] * k, 0), _leg(drag, i, k, s)))
    if drawn.IsClosed:
        out.handles.append(_along(drag, drawn, ctx, "start", "Start", units.parse_length(params.get("start", 0) or 0), None, params))
    for i, q in enumerate((params.get("landings") or [])[:MAX_LANDINGS]):
        out.handles.append(_along(drag, drawn, ctx, "landing{}".format(i), "Landing", units.parse_length(q), i, params))

    out.lines = [name or "Stair", stairkind.steps(ctx), "{} wide, {} floor to floor".format(fmt(width), fmt(height))]
    out.lines += [w for w in ctx.warnings[:1]]
    return out


def _far(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _run(ctx):
    depths = [f.depth for f in ctx.layout.flights]
    odd = ", too steep" if depths and min(depths) < TREAD_MIN else ", very deep treads" if depths and max(depths) > TREAD_MAX else ""
    return "Run {}, {}{}".format(shapes.fmt(ctx.layout.run), stairkind.steps(ctx), odd)


def _end(drag, lay, end, bottom, s):
    """An end of the line: it catches where the flight there gets an even tread."""
    f = lay.elements[0 if bottom else -1]
    even = [] if f.flat or not f.treads else [(f.treads * t - f.length, t) for t in TREADS]

    def at(t, fine):
        want = t / s
        by = round(shapes.snap(want, shapes.length_step(fine)), 4)
        if not fine:
            for d, tread in sorted(even, key=lambda c: abs(c[0] - want))[:1]:
                if abs(d - want) <= CATCH_IN:
                    got = drag({"reach": [end, round(d, 4)]}, lambda c: _run(c) if abs(
                        c.layout.elements[0 if bottom else -1].depth - tread) < 0.01 else "")
                    if got.changes and got.text:
                        return got
        got = drag({"reach": [end, by]}, _run)
        return got if abs(by) > 1.0 / 128 else shapes.Drag({}, got.ghost, got.text)
    return at


def _leg(drag, i, k, s):
    def at(t, fine):
        by = round(shapes.snap(t / s, shapes.length_step(fine)), 4)
        got = drag({"leg": [i, -k * by]}, lambda c: "Moved {}, {}".format(shapes.fmt(by), stairkind.steps(c)))
        return got if abs(by) > 1.0 / 128 else shapes.Drag({}, got.ghost, got.text)
    return at


def _along(drag, drawn, ctx, key, label, q, i, params):
    """Something that slides along the line: a landing (i), or where a stair around a closed line starts (None)."""
    s, lay = ctx.s, ctx.layout
    L = drawn.GetLength() / s
    ok, t = drawn.LengthParameter(min(max(q % L if drawn.IsClosed else q, 0.0), L) * s)
    p, tan = drawn.PointAt(t), drawn.TangentAt(t)
    here = min(range(len(lay.levels)), key=lambda j: _far(lay.cuts[j].c, (p.X / s, p.Y / s)))
    old = list(params.get("landings") or [])

    def at(tt, fine):
        new = q + shapes.snap(tt / s, shapes.length_step(fine))
        new = round(new % L if drawn.IsClosed else min(max(new, 0.0), L), 4)
        changes = {"start": new} if i is None else {"landings": old[:i] + [new] + old[i + 1:]}
        return drag(changes, lambda c: "{} at {}, {}".format(label, shapes.fmt(new), stairkind.steps(c)))
    return shapes.Handle(key, label, G.Point3d(p.X, p.Y, ctx.base_z + lay.top(here) * s), G.Vector3d(tan.X, tan.Y, 0), at)
