"""Cabinets in the viewports: the outline, handles and hover label of a run (viewport/shapes.py),
and the light previews of MCCabinet and MCCabinetPiece. The previews solve the layout only (about
a millisecond) and draw lines; nothing is built until the click."""

import Rhino
import System

from .. import meta, units
from ..cabinets import catalog as cat
from ..cabinets import layout, look, pick
from ..kinds import cabinet as cabkind
from . import shapes

G = Rhino.Geometry
WALL_REACH_IN = 24.0


def _c(rgb, a=255):
    return System.Drawing.Color.FromArgb(a, rgb[0], rgb[1], rgb[2])


def world(points, s, base_z):
    return [G.Point3d(p[0] * s, p[1] * s, base_z + p[2] * s) for p in points]


# -- outline, handles, label -----------------------------------------------------------------------
def shape(doc, lib, d):
    name, prm = meta.get(d, meta.ASSEMBLY), meta.params(d)
    ctx = cabkind.make_context(doc, lib, d, name, prm)
    run, st, s, z0 = ctx.run, ctx.run.st, ctx.s, ctx.base_z
    out = shapes.Shape("cabinet", d)
    out.outline = [world(p, s, z0) for p in pick.outline(run)]
    out.lines = [name + (" (detached)" if _detached(name, prm) else ""), layout.describe(run)]
    pts = cabkind.points(d.Geometry, s, ctx.tol)
    near = cabkind.nearby_openings(doc, d.Geometry, z0, s) if st["openings"] else []

    def resolved(changes, points=None):
        r = layout.solve(points or pts, dict(prm, **changes), near)
        return [world(p, s, z0) for p in pick.outline(r)]

    def lengths(key, label, start, least, most, flip=1.0):
        def at(t, fine):
            v = shapes.snap(start + flip * t / s, shapes.length_step(fine))
            v = round(min(max(v, least), most), 4)
            try:
                ghost = resolved({key: v})
            except layout.LayoutError:
                v, ghost = start, out.outline
            return shapes.Drag({key: v}, ghost, "{} {}".format(label, shapes.fmt(v)))
        return at

    leg = run.path.legs[0]
    F = G.Vector3d(leg.F[0], leg.F[1], 0)
    mid = 0.5 * leg.L
    P = lambda x, o, z: world([leg.pt(x, o) + (z,)], s, z0)[0]
    up = G.Vector3d.ZAxis
    H = shapes.Handle

    # the end of the line as drawn: longer or shorter, the cabinets share it again
    a, b = pts[-2], pts[-1]
    last = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    e = ((b[0] - a[0]) / last, (b[1] - a[1]) / last)
    total = run.path.L

    def end_at(t, fine):
        n = max(shapes.snap(total + t / s, shapes.length_step(fine)), total - last + 6.0)
        q = (b[0] + e[0] * (n - total), b[1] + e[1] * (n - total))
        try:
            ghost, text = resolved({}, pts[:-1] + [q]), "Length " + shapes.fmt(n)
        except layout.LayoutError as ex:
            n, ghost, text = total, out.outline, str(ex)
        return shapes.Drag({"length": round(n, 4)}, ghost, text)

    out.handles.append(H("length", "Length", world([b + (0.5 * (st["base_height"] if st["base"] else st["upper_bottom"]),)], s, z0)[0],
                         G.Vector3d(e[0], e[1], 0), end_at))
    if st["base"]:
        out.handles.append(H("base_depth", "Depth", P(mid, st["base_depth"], 0.5 * st["base_height"]), F,
                             lengths("base_depth", "Depth", st["base_depth"], 6, 60)))
        if not st["uppers"]:
            out.handles.append(H("base_height", "Height", P(mid, 0.5 * st["base_depth"], st["base_height"]), up,
                                 lengths("base_height", "Height", st["base_height"], 6, 60)))
    if st["uppers"]:
        top = st["upper_bottom"] + st["upper_height"]
        out.handles.append(H("upper_height", "Wall cabinet height", P(mid, 0.5 * st["upper_depth"], top), up,
                             lengths("upper_height", "Height", st["upper_height"], 6, 96)))
        out.handles.append(H("upper_bottom", "Wall cabinets start at", P(mid, 0.5 * st["upper_depth"], st["upper_bottom"]), -up,
                             lengths("upper_bottom", "Starts at", st["upper_bottom"], st["base_height"] if st["base"] else 0, 120, -1.0)))
    other = "left" if st["side"] == "right" else "right"
    out.handles.append(H("side", "Other side of the line", P(mid, 0.0, 0.0), -F,
                         lambda t, fine: shapes.Drag({"side": other}, out.outline, "Click: other side of the line"), click=True))
    return out


def _detached(name, prm):
    from ..cabinets import style as cabstyle
    return cabstyle.is_detached(name, prm)


# -- the wall behind a line -------------------------------------------------------------------------
class Walls(object):
    """The walls of the model, to put the cabinets on the room side of the line by themselves."""

    def __init__(self, doc, lib):
        from . import ghost
        self.s = units.inch_scale(doc)
        self.items = []
        for t in ghost.targets(doc, lib):
            if t.brep is not None:
                self.items.append((t, t.brep.GetBoundingBox(True)))

    def side(self, a, b):
        """The side for a line a -> b (model points): away from the nearest wall, or None."""
        r = WALL_REACH_IN * self.s
        m = G.Point3d(0.5 * (a.X + b.X), 0.5 * (a.Y + b.Y), a.Z)
        best = None
        for t, bb in self.items:
            if not (bb.Min.X - r <= m.X <= bb.Max.X + r and bb.Min.Y - r <= m.Y <= bb.Max.Y + r):
                continue
            q = t.brep.ClosestPoint(G.Point3d(m.X, m.Y, 0.5 * (t.z0 + t.z1)))
            d = ((q.X - m.X) ** 2 + (q.Y - m.Y) ** 2) ** 0.5
            if best is None or d < best[0]:
                best = (d, q)
        if best is None:
            return None
        s, q = self.s, best[1]
        return pick.wall_side((a.X / s, a.Y / s), (b.X / s, b.Y / s), (q.X / s, q.Y / s), WALL_REACH_IN)


# -- drawing a run ------------------------------------------------------------------------------------
class RunGhost(object):
    """The run being drawn: every cabinet's front and the footprint, as it will be laid out."""

    def __init__(self, doc, style, params, walls=None):
        self.doc, self.style, self.params, self.walls = doc, style, dict(params), walls
        self.flip = False
        self.s = units.inch_scale(doc)
        self.known = cabkind.openings_of(doc)
        self.points = []
        self.xy = None
        self.message = ""
        self.colors = colors()

    def side(self, pts):
        """The wall's room side, or the settings' side; Flip swaps it."""
        side = (self.walls.side(pts[0], pts[1]) if self.walls is not None and len(pts) > 1 else None) or self.params.get("side", "right")
        return ("left" if side == "right" else "right") if self.flip else side

    def solve(self, pts):
        """(Run, base z) for model points, or None (self.message says why)."""
        prm = dict(self.params, side=self.side(pts))
        try:
            st = layout.settings(prm)
            z = pts[0].Z + st["base_offset"] * self.s
            near = []
            if st["openings"]:
                near = cabkind.nearby_openings(self.doc, G.PolylineCurve(pts), z, self.s, self.known)
            run = layout.solve([(p.X / self.s, p.Y / self.s) for p in pts], prm, near)
            self.message = run.warnings[0] if run.warnings else ""
            return run, z
        except ValueError as ex:
            self.message = str(ex)
            return None

    def on_mouse_move(self, sender, e):
        p = e.WindowPoint
        self.xy = (p.X, p.Y)

    def on_draw(self, sender, e):
        try:
            lines = [self.style]
            pts = list(self.points) + [e.CurrentPoint]
            if self.points:
                pts = [G.Point3d(p.X, p.Y, pts[0].Z) for p in pts]
                if pts[-1].DistanceTo(pts[-2]) < self.s:
                    pts = pts[:-1]
            if len(pts) > 1:
                got = self.solve(pts)
                if got is not None:
                    draw_run(e.Display, got[0], self.s, got[1], self.colors)
                    lines.append(layout.describe(got[0]))
                else:
                    draw_lines(e.Display, [(pts, self.colors["blocked"], 2)], self.colors["halo"])
                if self.message:
                    lines.append(self.message)
            if self.xy is not None:
                from . import overlay
                overlay._tag(e.Display, lines, self.xy[0] + 18, self.xy[1] + 14, e.Viewport)
        except Exception as ex:
            print("Mind Canvas cabinet preview: {}".format(ex))


def colors():
    """The preview's colors for the viewports' background."""
    try:
        c = Rhino.ApplicationSettings.AppearanceSettings.ViewportBackgroundColor
        bg = (int(c.R), int(c.G), int(c.B))
    except Exception:
        bg = (157, 163, 170)                # Rhino's own gray
    return look.canvas(bg)


def draw_lines(disp, lines, halo):
    """[(points, rgb, width)]: every line's halo first, then the lines, so no halo cuts across a line."""
    if halo is not None:
        for pts, _, width in lines:
            disp.DrawPolyline(pts, _c(halo), width + 3)
    for pts, rgb, width in lines:
        disp.DrawPolyline(pts, _c(rgb), width)


def draw_run(disp, run, s, base_z, c, blocked=False, hot=None):
    """A run's fronts and outline; hot = (run, unit) of the cabinet under the mouse."""
    rgb = c["blocked" if blocked else "preview"]
    lines = [(world(pick.front(run, u), s, base_z), rgb, 1) for u in run.units if not pick.is_boards(u)]
    lines += [(world(p, s, base_z), rgb, 2) for p in pick.outline(run)]
    if hot is not None:
        lines.append((world(pick.front(*hot), s, base_z), c["hover"], 3))
    draw_lines(disp, lines, c["halo"])


# -- placing a cabinet -----------------------------------------------------------------------------------
class PieceGhost(object):
    """MCCabinetPiece: the cabinet under the mouse, and the run as it will be after the click.
    change(params, run, unit, at) -> new params, set by the command."""

    def __init__(self, doc, lib, change, text):
        self.doc, self.lib, self.change, self.text = doc, lib, change, text
        self.s = units.inch_scale(doc)
        self.colors = colors()
        self.reload()
        self.xy = None
        self.found = None
        self._cache = {}

    def reload(self):
        self._cache = {}
        self.found = None
        self.known = cabkind.openings_of(self.doc)
        self.runs = []
        for d in meta.all_drivers(self.doc, cabkind.KIND):
            if d.IsDeleted or not d.Visible:
                continue
            try:
                self.runs.append((d, cabkind.make_context(self.doc, self.lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))))
            except Exception:
                pass

    def pick(self, vp, xy):
        """(driver, ctx, unit, inches along the line as drawn) under a screen point, or None."""
        ok, line = vp.GetFrustumLine(float(xy[0]), float(xy[1]))
        if not ok:
            return None
        s, best = self.s, None
        cam = vp.CameraLocation
        a, b = line.From, line.To
        if a.DistanceTo(cam) > b.DistanceTo(cam):       # start at the camera's end
            a, b = b, a
        d = b - a
        for drv, ctx in self.runs:
            got = pick.ray(ctx.run, (a.X / s, a.Y / s, (a.Z - ctx.base_z) / s), (d.X / s, d.Y / s, d.Z / s))
            if got is not None and (best is None or got[0] < best[0]):
                best = (got[0], drv, ctx, got[1], ctx.run.path.to_drawn(got[2]))
        return best[1:] if best else None

    def on_mouse_move(self, sender, e):
        try:
            p = e.WindowPoint
            self.xy = (p.X, p.Y)
            self.found = self.pick(e.Viewport, self.xy)
        except Exception as ex:
            self.found = None
            print("Mind Canvas cabinet preview: {}".format(ex))

    def after(self, found):
        """(Run after the change or None, message)."""
        drv, ctx, u, at = found
        key = (str(drv.Id), u.row, u.index, round(at), self.text())
        if key not in self._cache:
            if len(self._cache) > 200:
                self._cache.clear()
            try:
                near = cabkind.nearby_openings(self.doc, ctx.curve, ctx.base_z, self.s, self.known) if ctx.run.st["openings"] else []
                pts = cabkind.points(ctx.curve, self.s, ctx.tol)
                self._cache[key] = (layout.solve(pts, self.change(ctx.params, ctx.run, u, at), near), "")
            except ValueError as ex:
                self._cache[key] = (None, str(ex))
        return self._cache[key]

    def on_draw(self, sender, e):
        try:
            if self.found is None or self.xy is None:
                return
            drv, ctx, u, at = self.found
            run, msg = self.after(self.found)
            draw_run(e.Display, run or ctx.run, self.s, ctx.base_z, self.colors, run is None, (ctx.run, u))
            lines = ["{}, {}".format(cat.label(u.type), layout.fmt(u.width)), msg or self.text()]
            from . import overlay
            overlay._tag(e.Display, lines, self.xy[0] + 18, self.xy[1] + 14, e.Viewport)
        except Exception as ex:
            print("Mind Canvas cabinet preview: {}".format(ex))
