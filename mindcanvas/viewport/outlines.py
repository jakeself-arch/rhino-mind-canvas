"""Floors and roofs in the viewports: their outline, their handles and what they will look like while one is dragged
(viewport/shapes.py). Every edge has a handle, so they are reshaped by pulling a side; it catches on the framing of the
walls and on other floors and roofs."""

from .. import geo, hgeo, meta, outline, props, units
from ..roofs import lines as rooflines
from . import shapes

G = hgeo.G
CATCH_IN = 3.0
MAX_EDGES = 24          # an outline with more edges than this shows no edge handles: they would cover it
SHORT_IN = 12.0         # nor does an edge shorter than this


def edge_handles(doc, lib, d, z, redraw):
    """[Handle] on the edges of a floor's or roof's outline. redraw(plan points in inches) -> ghost polylines."""
    s = units.inch_scale(doc)
    pts = outline.points(d.Geometry, s)
    if pts is None or len(pts) > MAX_EDGES:
        return []
    out = []
    for i in range(len(pts)):
        a, b, u, n, L = outline.edge(pts, i)
        if L < SHORT_IN:
            continue
        out.append(shapes.Handle("edge{}".format(i), "Reshape", G.Point3d(0.5 * (a[0] + b[0]) * s, 0.5 * (a[1] + b[1]) * s, z),
                                 G.Vector3d(n[0], n[1], 0), _mover(doc, lib, d, pts, i, s, redraw)))
    return out


def _mover(doc, lib, d, pts, i, s, redraw):
    near = []

    def at(t, fine):
        if not near:                                # once a drag, not every time something is selected
            near.append(outline.catches(doc, lib, d, pts, i))
        want = t / s
        by, text = shapes.snap(want, shapes.length_step(fine)), ""
        if not fine:
            best = min(near[0], key=lambda c: abs(c[0] - want), default=None)
            if best is not None and abs(best[0] - want) <= CATCH_IN:
                by, text = best
        by = round(by, 4)
        try:
            new = outline.move_edge(pts, i, by)
        except outline.Refused as ex:
            return shapes.Drag({}, redraw(pts), str(ex))
        size = "Moved {}{}, {:,.0f} sq ft".format(shapes.fmt(by), ", " + text if text else "", abs(outline.area(new)) / 144.0)
        return shapes.Drag({"edge": [i, by]} if abs(by) > 1.0 / 128 else {}, redraw(new), size)
    return at


# -- floors --------------------------------------------------------------------------------------------------------------
def floor(doc, lib, d):
    from ..kinds import floor as floorkind
    s = units.inch_scale(doc)
    ctx = floorkind.make_context(doc, lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
    z_top, z_bot = ctx.bands[0].d_ext, ctx.bands[-1].d_int
    poly = ctx.poly_world

    def ghost(pts):
        rings = [shapes.closed([(x * s, y * s) for x, y in pts], z) for z in (z_top, z_bot)]
        return rings + [[a, b] for a, b in zip(rings[0][:-1], rings[1][:-1])]

    st = props.settings(lib, d)
    b0 = units.parse_length(st.get("base_offset", 0))
    out = shapes.Shape("floor", d)
    out.outline = [shapes.closed(poly, z_top), shapes.closed(poly, z_bot)]
    cx, cy = _centroid(poly)

    def elev(t, fine):
        dz = shapes.snap(t / s, shapes.length_step(fine))
        nb = round(b0 + dz, 4)
        return shapes.Drag({"base_offset": nb}, shapes.lifted(out.outline, dz * s),
                           "Elevation {}  (top {})".format(shapes.fmt(nb), shapes.fmt(z_top / s + dz)))

    out.handles.append(shapes.Handle("elevation", "Elevation", G.Point3d(cx, cy, z_top), G.Vector3d.ZAxis, elev))
    out.handles += edge_handles(doc, lib, d, z_top, ghost)
    out.lines = [meta.get(d, meta.ASSEMBLY) or "Floor",
                 "top at {}, {} deep, {:,.0f} sq ft".format(shapes.fmt(z_top / s), shapes.fmt((z_top - z_bot) / s),
                                                            abs(hgeo.area(poly)) / (s * s) / 144.0)]
    return out


def _centroid(poly):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        c = x0 * y1 - x1 * y0
        a, cx, cy = a + c, cx + (x0 + x1) * c, cy + (y0 + y1) * c
    if abs(a) < 1e-12:
        return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    return cx / (3 * a), cy / (3 * a)


# -- roofs ----------------------------------------------------------------------------------------------------------------
def roof(doc, lib, d):
    from ..kinds import roof as roofkind
    s, tol = units.inch_scale(doc), doc.ModelAbsoluteTolerance
    ctx = roofkind.make_context(doc, lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
    st, z = ctx.st, ctx.base_z
    over = ctx.bands[0].d_ext
    drawn = [(p[0] * s, p[1] * s) for p in outline.points(geo.orient_driver(d.Geometry), s) or ()] or ctx.poly_world

    def ghost(poly=None, dz=0.0, **changes):
        """The roof's lines with some settings changed ([]: these settings make no roof)."""
        try:
            return rooflines.Plan(poly or drawn, z + dz, dict(st, **changes), over, s, tol, ctx.metal).lines()
        except ValueError:
            return []

    name, pitch = st["shape"], float(st.get("pitch") or 0.0)
    b0 = units.parse_length(meta.params(d).get("base_offset", 0))
    f = ctx.faces[0]
    x0, y0, x1, y1 = f.plate_bbox
    w, ym = f.frame.world, 0.5 * (y0 + y1)
    sloped = name != "flat" and pitch > 0
    xr = f.v_ridge if f.v_ridge is not None else x1
    run = max(xr - x0, 1e-6)
    out = shapes.Shape("roof", d)
    out.outline = ghost()
    H, D, step = shapes.Handle, shapes.Drag, shapes.length_step

    def plate(t, fine):
        dz = shapes.snap(t / s, step(fine))
        return D({"base_offset": round(b0 + dz, 4)}, ghost(dz=dz * s), "Plate height " + shapes.fmt(b0 + dz))

    def past(key, label):
        v = units.parse_length(st.get(key, 0))

        def at(t, fine):
            n = max(round(shapes.snap(v + t / s, step(fine)), 4), 0.0)
            return D({key: n}, ghost(**{key: n}), "{} {}".format(label, shapes.fmt(n)))
        return at

    def steeper(t, fine):
        p = 12.0 * (pitch / 12.0 * run + t) / run
        p = round(max(shapes.snap(p, shapes.PITCH_FINE if fine else shapes.PITCH_STEP), shapes.PITCH_STEP), 4)
        return D({"pitch": p}, ghost(pitch=p), "Pitch {:g} in 12".format(p))

    # the arrows for the overhangs start a quarter along, clear of the edge handles in the middle
    yq, xq = y0 + 0.25 * (y1 - y0), x0 + 0.25 * (xr - x0)
    out.handles += [H("plate", "Plate height", w(x0, ym, z), G.Vector3d.ZAxis, plate),
                    H("overhang", "Overhang", w(f.bbox[0], yq, f.zb(f.bbox[0])), -f.frame.x, past("overhang", "Overhang")),
                    H("rake", "Overhang at the ends", w(xq, f.bbox[1], f.zb(xq)), -f.frame.y, past("rake", "Overhang at the ends"))]
    if sloped:
        out.handles.append(H("pitch", "Pitch", w(xr, ym, f.zb(xr) + over), G.Vector3d.ZAxis, steeper))
    turn = _turn(st, name)
    if turn is not None:
        changes, text = turn
        out.handles.append(H("turn", "Turn the roof", w(0.5 * (x0 + xr), y1, z), f.frame.y,
                             lambda t, fine: D(changes, ghost(**changes), text), click=True))
    out.handles += edge_handles(doc, lib, d, z, lambda pts: ghost([(x * s, y * s) for x, y in pts]))
    desc = props.label(name) + (", {:g} in 12".format(pitch) if sloped else "")
    out.lines = [meta.get(d, meta.ASSEMBLY) or "Roof", "{}, plate {}".format(desc, shapes.fmt(b0))]
    return out


def _turn(st, name):
    """({changes}, text) of a click on the roof's turn button: a gable's ridge the other way, a slope down the next side."""
    ridge = st.get("ridge")
    if name == "gable":
        if ridge in ("long", "short"):
            return {"ridge": "short" if ridge == "long" else "long"}, "Click: turn the ridge"
        try:
            return {"ridge": (float(ridge) + 90.0) % 180.0}, "Click: turn the ridge"
        except (TypeError, ValueError):
            return None
    if name == "shed":
        return {"flip": not st.get("flip")}, "Click: slope the other way"
    return None
