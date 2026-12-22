"""Curtain walls in the viewports (viewport/shapes.py): every pane as lines, handles for the wall's sizes and ends, its grid
lines and its transoms, and the wall being drawn (`Band`). What a handle shows is planned like the real wall."""

from .. import geo, meta, openline, units
from ..curtainwall import edit, gridio, lines
from ..kinds import curtainwall as cwkind
from . import ghost, shapes

G = shapes.G
CATCH_IN = 3.0
MAX_LINES = 24          # with more grid lines than this they show no handles: they would cover the wall
MAX_TRANSOMS = 12


def look(doc, lib, curve, name, params, driver=None):
    """(polylines, context) of a curtain wall, or (None, why not)."""
    try:
        ctx = cwkind.context(doc, lib, curve, name, params, driver)
        return lines.of(ctx), ctx
    except (geo.GeometryError, ValueError) as ex:
        return None, str(ex)


def shape(doc, lib, d):
    s, name, params, drawn = units.inch_scale(doc), meta.get(d, meta.ASSEMBLY), meta.params(d), d.Geometry
    ctx = cwkind.make_context(doc, lib, d, name, params)
    g, H, fmt, step = ctx.grid, shapes.Handle, shapes.fmt, shapes.length_step
    height, base = ctx.height / s, units.parse_length(params.get("base_offset", 0))
    m = gridio.read(ctx)
    out = shapes.Shape("curtain_wall", d)
    out.outline = lines.of(ctx)

    def drag(changes, text):
        """text(context) -> the tag."""
        try:
            p = edit.plan(ctx, params, changes)
        except edit.Refused as ex:
            return shapes.Drag({}, out.outline, str(ex))
        polys, got = look(doc, lib, p.curve or drawn, name, p.params, d)
        if polys is None:
            return shapes.Drag({}, out.outline, got)
        return shapes.Drag(changes, polys, text(got))

    # -- sizes
    def higher(t, fine):
        h = round(max(shapes.snap(height + t / s, step(fine)), shapes.MIN_WALL_IN), 4)
        return drag({"height": h}, lambda c: "Height " + fmt(h))

    def lower(t, fine):
        by = max(shapes.snap(t / s, step(fine)), shapes.MIN_WALL_IN - height)          # down = positive
        b, h = round(base - by, 4), round(height + by, 4)
        return drag({"base_offset": b, "height": h}, lambda c: "Base offset {}  (height {})".format(fmt(b), fmt(h)))

    b0 = g.bays[len(g.bays) // 2]
    mid = lambda z, y=0.0: b0.world(0.5 * b0.c, y, z)
    out.handles += [H("height", "Height", mid(g.top_z), G.Vector3d.ZAxis, higher),
                    H("base", "Base", mid(g.base_z), -G.Vector3d.ZAxis, lower),
                    H("flip", "Flip", mid(0.5 * (g.base_z + g.top_z), ctx.bands[0].d_ext), b0.Y,
                      lambda t, fine: drag({"flip": not params.get("flip")}, lambda c: "Flip: exterior to the other side"), click=True)]

    # -- ends
    pts = openline.points(drawn, s)
    if pts is not None:
        for key, end, i in (("start", 0, 0), ("end", -1, len(pts) - 2)):
            a, b, u, L = openline.leg(pts, i)
            p, k = (a, -1.0) if end == 0 else (b, 1.0)
            at = G.Point3d(p[0] * s, p[1] * s, g.base_z + 0.35 * ctx.height)
            out.handles.append(H(key, "Length", at, G.Vector3d(u[0] * k, u[1] * k, 0), _end(drag, end, L, ctx, s)))

    # -- the grid
    if len(m.verts) - 2 <= MAX_LINES:
        for k, v in enumerate(m.verts):
            if not v.locked and k < len(g.vertices):
                x = g.vertices[k]
                p = G.Point3d(x.P.X, x.P.Y, g.base_z + 0.65 * ctx.height) + x.Y * ctx.bands[0].d_ext
                out.handles.append(H("line{}".format(k), "Grid line", p, x.X, _line(drag, m, k, s)))
    if len(m.hlines) <= MAX_TRANSOMS:
        for i, h in enumerate(m.hlines):
            bay = g.bays[sorted(h.bays)[len(h.bays) // 2]]
            p = bay.world(0.3 * bay.c, ctx.bands[0].d_ext, g.base_z + h.z * s)
            out.handles.append(H("transom{}".format(i), "Stack joint" if h.kind == "stack" else "Transom", p, G.Vector3d.ZAxis, _transom(drag, m, i, s)))

    dots = getattr(shapes, "_dots", None)           # the points of its line, as on a wall (the direct editing of walls brings them)
    if dots is not None:
        out.dots = dots(doc, lib, d, g.base_z, s)
    out.lines = [name or "Curtain wall", "{}, {} high".format(cwkind.bays_text(ctx), fmt(height))]
    if abs(base) > 1e-6:
        out.lines[1] += ", base " + fmt(base)
    return out


def _moved(got, by):
    return got if abs(by) > 1.0 / 128 else shapes.Drag({}, got.ghost, got.text)


def _end(drag, end, L, ctx, s):
    """An end catches where its leg holds whole bays."""
    spacing = units.parse_length(ctx.cw.get("spacing", 60))
    even = ctx.cw.get("grid") in ("equal", "fixed") and spacing > 0

    def at(t, fine):
        want = t / s
        by = shapes.snap(want, shapes.length_step(fine))
        if even and not fine:
            whole = round((L + want) / spacing) * spacing - L
            if abs(whole - want) <= CATCH_IN and L + whole > openline.LEAST:
                by = whole
        by = round(by, 4)
        return _moved(drag({"reach": [end, by]}, lambda c: "Length {}, {}".format(shapes.fmt(L + by), cwkind.bays_text(c))), by)
    return at


def _line(drag, m, k, s):
    u0, lo, hi = m.verts[k].u, m.verts[k - 1].u, m.verts[k + 1].u

    def at(t, fine):
        u = round(min(max(shapes.snap(u0 - lo + t / s, shapes.length_step(fine)) + lo, lo + m.gap_v), hi - m.gap_v), 4)
        return _moved(drag({"move_line": [k, u]}, lambda c: "Bays {} and {}".format(shapes.fmt(u - lo), shapes.fmt(hi - u))), u - u0)
    return at


def _transom(drag, m, i, s):
    z0 = m.hlines[i].z
    lo, hi = m.z_limits(i)

    def at(t, fine):
        z = round(min(max(shapes.snap(z0 + t / s, shapes.length_step(fine)), lo), hi), 4)
        return _moved(drag({"move_transom": [i, z]}, lambda c: "{} above the base".format(shapes.fmt(z))), z - z0)
    return at


# -- while it is drawn -----------------------------------------------------------------------------------------------------
class Band(ghost.WallBand):
    """The curtain wall being drawn, with every pane, up to the mouse."""

    def line(self, mouse):
        """The curve through the points and the mouse, or None."""
        tol = self.doc.ModelAbsoluteTolerance * 10
        p = G.Point3d(mouse.X, mouse.Y, self.points[0].Z)
        pts, mids = list(self.points), dict(self.mids)
        self.length = None
        if p.DistanceTo(pts[-1]) > tol:
            if self.through is not None and self.through.DistanceTo(p) > tol:
                mids[len(pts) - 1] = self.through
            self.length = ghost.path([pts[-1], p], {0: mids[len(pts) - 1]} if len(pts) - 1 in mids else None).GetLength() / self.s
            pts.append(p)
        return ghost.path(pts, mids) if len(pts) > 1 else None

    def on_draw(self, sender, e):
        try:
            text = [self.assembly]
            crv = self.line(e.CurrentPoint) if self.points else None
            if crv is not None:
                polys, got = look(self.doc, self.lib, crv, self.assembly, self.params)
                ink, soft = ghost._c(ghost._ink()), ghost._c(ghost._ink(), 140)
                if polys is None:
                    e.Display.DrawPolyline(shapes.pts(crv), ink, 2)
                    text = [got]
                else:
                    for i, p in enumerate(polys):
                        e.Display.DrawPolyline(p, ink if i < 2 else soft, 3 if i == 0 else 1)
                    text = ([shapes.fmt(self.length)] if self.length else []) + [cwkind.bays_text(got), self.assembly]
            if self.xy is not None:
                ghost._tag(e.Display, e.Viewport, text, self.xy)
        except Exception as ex:
            print("Mind Canvas curtain wall preview: {}".format(ex))
