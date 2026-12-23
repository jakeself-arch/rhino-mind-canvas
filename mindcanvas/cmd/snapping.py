"""Snapping while something is drawn: to walls (corners, ends, faces, the lines they were drawn on), to the points picked
before, and in line with both. Used by every tool that picks points in plan.

    snap = Snapper(doc, lib)                        once per thing that is drawn
    snap.attach(gp, band, points)                   before gp.Get(): `band` (a preview) then follows the snapped point
    p = snap.point(gp)                              after it: the point that was meant

Where a click goes is worked out in snaps.py from the walls' plan, so it doesn't matter what of a wall is visible, or
that it is made of hundreds of parts. Rhino's own snaps stay on for everything else. What counts:
    Osnap          off: no walls, only the points picked before (as in Rhino's Polyline). Alt turns it around.
    SmartTrack     off: no lines. On: in line with the points picked before, and with wall corners the mouse rested on
                   for as long as SmartTrack's own delay. Its Smart ortho switch doesn't count: square is what walls need
    Ortho, Shift   the piece keeps its direction, and stops level with corners and points
    Mid, Perp      ticked in Osnap: middles of faces, and square onto a wall
A typed length stays exactly that long, typed coordinates are never moved, and a direction held with Tab is kept.
Anything that fails in here falls back to Rhino's own point."""

import math
import time

import Rhino
import System

from .. import library, selection, snaps, theme, timing, units, wallnet

G = Rhino.Geometry
REACH = (8.0, 24.0)             # pixels: Rhino's Osnap radius, within reason
FLAT = 0.05                     # a view this close to edge-on shows no plan to snap in
BELOW = 30.0                    # inches: the walls under this level count too
KEPT = 12                       # points picked before that are followed
MANY = 40                       # places rested on, at most
DOTS = 0x00001111               # the pattern of a dotted line


def _get(read, default):
    """A setting, or the default where this Rhino doesn't have it: one missing switch must not end the snapping."""
    try:
        return read()
    except Exception:
        return default


def _bits(v):
    try:
        return int(v)
    except TypeError:
        return System.Convert.ToInt32(v)


class Settings(object):
    """Rhino's drawing aids as they are now."""

    def __init__(self, shift=False):
        A = Rhino.ApplicationSettings
        M, T = A.ModelAidSettings, A.SmartTrackSettings
        modes = _get(lambda: _bits(M.OsnapModes), 0)
        ticked = lambda name: _get(lambda: bool(modes & _bits(getattr(A.OsnapModes, name))), False)
        self.osnap = _get(lambda: bool(M.Osnap), True) != _alt()
        self.track = _get(lambda: bool(T.UseSmartTrack), True)
        self.delay = min(max(_get(lambda: float(T.ActivationDelayMilliseconds), 300.0), 50.0), 3000.0) / 1000.0
        self.most = min(max(_get(lambda: int(T.MaxSmartPoints), 4), 1), MANY)
        self.ortho = _get(lambda: bool(M.Ortho), False) != bool(shift)
        a = abs(_get(lambda: float(M.OrthoAngle), 0.0))
        a = a if a <= 2.0 * math.pi else math.radians(a)        # Rhino gives radians; more than a full turn can only be degrees
        self.angle = a if a > 0.01 else 0.5 * math.pi
        self.grid = _get(lambda: bool(M.GridSnap), False)
        self.middles, self.square = ticked("Midpoint"), ticked("Perpendicular")
        self.reach = min(max(_get(lambda: float(M.OsnapPickboxRadius), 12.0), REACH[0]), REACH[1])


def _alt():
    """Alt turns Osnap around for as long as it is held."""
    try:
        import Eto.Forms as EF
        return bool(_bits(EF.Keyboard.Modifiers) & _bits(EF.Keys.Alt))
    except Exception:
        return False


_keys = {"on": None, "enter": False}


def _key(k):
    if k in (13, 32):                   # Enter and Space both end what is typed
        _keys["enter"] = True


def _listen():
    """Hear Enter, for typed coordinates: Rhino hands those over like a click. One listener for as long as Rhino runs."""
    if _keys["on"] is None:
        try:
            Rhino.RhinoApp.KeyboardEvent += _key
            _keys["on"] = True
        except Exception:
            _keys["on"] = False
    _keys["enter"] = False


_cache = {"key": None, "index": None}


def walls(doc, lib):
    """Every wall and curtain wall as it stands (inches)."""
    out = list(wallnet.net(doc, lib))
    for d in wallnet.meta.all_drivers(doc, "curtain_wall"):
        try:
            out.append(wallnet.curtain(doc, lib, d))
        except Exception:
            continue
    return out


def index(doc, lib, z):
    """The walls that stand on level z (inches) or right under it, ready to look up. Kept until the model changes."""
    key = (doc.RuntimeSerialNumber, selection.model_serial(), lib.version, round(z, 1))
    if key != _cache["key"] or not selection.is_on():
        with timing.span("walls to snap to") as t:
            ix = snaps.Index([w for w in walls(doc, lib) if w.z0 - 1.0 <= z <= w.z1 + BELOW])
            t.detail = "{} walls".format(ix.walls)
        _cache.update(key=key, index=ix)
    return _cache["index"]


class _Seen(object):
    """A mouse or draw event with the snapped point in place of Rhino's."""

    def __init__(self, e, p):
        self._e, self.CurrentPoint, self.Point = e, p, p

    def __getattr__(self, name):
        return getattr(self._e, name)


class Snapper(object):
    def __init__(self, doc, lib=None, when=None):
        """when() -> False: leave the point alone for now."""
        self.doc, self.lib, self.when = doc, lib or library.get(), when
        self.s = units.inch_scale(doc)
        self.rested = []                # wall spots the mouse rested on (snaps.Spot)
        self.here = None                # (spot, since)
        self.z = None
        self.broken = False
        self._start([], None)

    def _start(self, points, band):
        self.points, self.band = list(points), band
        self.snap = self.at = self.given = self.xy = self.vp = None      # of the last mouse move
        self.trail, self.locked, self.ix, self.held = [], None, None, None

    # -- around a GetPoint -----------------------------------------------------------------------------
    def attach(self, gp, band, points=()):
        """Snap this pick. points: those picked before, in the model."""
        self._start(points, band)
        _listen()
        if self.points:
            self._level(gp, self.points[0].Z)
            for p in self.points[-KEPT:]:
                gp.AddConstructionPoint(p)          # Rhino snaps to these too, and its SmartTrack follows them
        gp.MouseMove += self.on_mouse_move
        gp.DynamicDraw += self.on_draw

    def _level(self, gp, z):
        """Keep the pick level. Rhino's own way when the view's construction plane is flat, as Line and Polyline do it: a
        plane of our own switches off Along, Between and the other built-in ways to hold a point."""
        self.z = z
        try:
            view = self.doc.Views.ActiveView
            flat = view is not None and abs(view.ActiveViewport.ConstructionPlane().ZAxis.Z) > 0.9999
        except Exception:
            flat = False
        if flat:
            gp.ConstrainToConstructionPlane(True)
            gp.PermitElevatorMode(0)
        else:
            gp.Constrain(G.Plane(G.Point3d(0, 0, z), G.Vector3d.ZAxis), False)

    def point(self, gp):
        """The point that was meant by the click that ended gp.Get()."""
        p = gp.Point()
        try:
            got = self._clicked(gp, p)
        except Exception as ex:
            self._fail(ex)
            got = None
        if got is None:
            got = p
        return G.Point3d(got.X, got.Y, self.points[0].Z) if self.points else got

    def _clicked(self, gp, p):
        if self.given is None or self.broken:
            return None
        if _keys["enter"] and self.held is None:            # the last thing was Enter, not the mouse: typed coordinates
            return None
        if self._same(p, self.given):
            return self._model()
        w = gp.Point2d()                    # the mouse moved on before the last move was handled, or it was typed
        if (w.X, w.Y) == self.xy or math.hypot(w.X - self.xy[0], w.Y - self.xy[1]) > 200:
            return None
        self._look(gp.View().ActiveViewport, (w.X, w.Y), p, False, None)
        return self._model()

    def _same(self, a, b):
        return a.DistanceTo(b) <= self.doc.ModelAbsoluteTolerance

    def _model(self):
        """The snapped point in the model, or None for Rhino's own."""
        if self.snap is not None:
            return G.Point3d(self.snap.p[0] * self.s, self.snap.p[1] * self.s, self.level)
        if not self.points and self.given is not None and self.on_wall and self.plan:
            return G.Point3d(self.given.X, self.given.Y, self.level)    # the top of a stud, seen from above
        return None

    def _fail(self, ex):
        """Say it once and leave the picking to Rhino."""
        if not self.broken:
            print("Mind Canvas snapping: {}".format(ex))
        self.broken, self.snap = True, None

    # -- the mouse -----------------------------------------------------------------------------------------
    def on_mouse_move(self, sender, e):
        if not self.broken:
            try:
                p = e.WindowPoint
                if (p.X, p.Y) != self.xy:
                    _keys["enter"] = False
                self._look(e.Viewport, (p.X, p.Y), e.Point, bool(e.ShiftKeyDown), sender)
            except Exception as ex:
                self._fail(ex)
        if self.band is not None:
            p = None if self.broken else self._model()
            self.band.on_mouse_move(sender, e if p is None else _Seen(e, p))

    def _look(self, vp, xy, given, shift, gp):
        """Work out self.snap for the mouse at xy, where Rhino itself would put the point at `given`."""
        self.xy, self.given, self.vp, self.snap, self.shift = xy, given, vp, None, shift
        self.before = (list(self.trail), self.locked)
        self.plan = self.on_wall = False
        self.held = None
        if self.when is not None and not self.when():
            self.here = None
            return
        st = Settings(shift)
        s = self.s
        cp = vp.ConstructionPlane()
        self.level = z = self.points[0].Z if self.points else cp.OriginZ
        ok, ray = vp.GetFrustumLine(float(xy[0]), float(xy[1]))
        d = ray.Direction if ok else None
        if d is None or abs(d.Z) < FLAT * d.Length:
            return
        slope = abs(d.Z) / d.Length
        self.plan = slope > 0.9999 and bool(vp.IsParallelProjection)
        t = (z - ray.From.Z) / d.Z
        if not -1e-9 <= t <= 1.0 + 1e-9 and not self.plan:      # above the horizon
            return
        raw = G.Point3d(ray.From.X + t * d.X, ray.From.Y + t * d.Y, z)
        ppi = _per_unit(vp, raw) * s                            # pixels per inch around the mouse
        if ppi <= 1e-6:
            return
        flat = lambda p: (p.X / s, p.Y / s)
        mouse, seen = flat(raw), flat(given)
        if self.ix is None:                                     # the model stands still while a point is picked
            self.ix = index(self.doc, self.lib, z / s)
        ix = self.ix
        self.on_wall = ix.inside(seen)

        def px_to(at):
            if self.plan:
                return lambda p: math.hypot(p[0] - at[0], p[1] - at[1]) * ppi
            a = vp.WorldToClient(G.Point3d(at[0] * s, at[1] * s, z))

            def px(p):
                q = vp.WorldToClient(G.Point3d(p[0] * s, p[1] * s, z))
                return math.hypot(q.X - a.X, q.Y - a.Y)
            return px
        if self.plan:
            off = math.hypot(seen[0] - mouse[0], seen[1] - mouse[1]) * ppi
        else:
            q = vp.WorldToClient(given)
            off = math.hypot(q.X - xy[0], q.Y - xy[1])          # how far Rhino moved the point from the mouse
        base = flat(self.points[-1]) if self.points else None
        axes = _axes(cp)
        along = held = None
        at = mouse
        follows = base is not None and self._follows(vp, xy, given, base, mouse, 1.5 * st.reach)
        if base is not None:
            held, line = self._holding(base, seen, off, st.reach, follows)
            self.held = held
            if held is not None:
                pass
            elif st.ortho:
                along = _nearest(axes, st.angle, snaps.sub(mouse, base))
            elif line is not None:
                along = line
            if along is not None:
                at = snaps.add(base, snaps.mul(along, snaps.dot(snaps.sub(mouse, base), along)))
        kept = along is not None and follows and abs(snaps.cross(snaps.sub(seen, base), along)) * ppi < 1.0
        if kept and not self.plan:
            at = seen                       # in perspective Rhino finds the place on the line nearest to the mouse better
        event = str(getattr(gp, "OsnapEventType", "") or "") if gp is not None else ""
        lost = held is None and not kept and off > 1.5 * st.reach       # Rhino holds it somewhere we don't know about
        above = not self.plan and abs(given.Z - z) > s and self.points          # the top of something, seen in 3D
        theirs = bool(above) or held is None and not kept and off > 1.0 and not (st.grid and event == "None")
        if lost:
            self.here = None
            return
        px = px_to(at)
        view = snaps.View(at, px, 1.2 * st.reach / (ppi * max(slope, 0.15)), st.reach)
        picked = [(flat(p), "Start" if i == 0 else "Point") for i, p in enumerate(self.points[:-1])]
        tracks = self._tracks(st, axes, flat)
        if theirs and not above and any(abs(snaps.cross(snaps.sub(seen, k.p), u)) * ppi < 1.0 for k in tracks for u in k.dirs):
            theirs = False                  # Rhino's SmartTrack is on the same line: go on from the mouse
        got = snaps.solve(ix, view, picked, tracks, base, along, held, st.middles, st.square, st.osnap)
        if got is not None and theirs and not (self.on_wall and self.plan):
            # Rhino found something of its own (a site line, a floor): the nearer of two places wins, and a place beats a line
            if not got.sharp or got.px >= off or above:
                got = None
        if got is None and theirs:
            self.here = None
            return
        if got is None and along is not None:
            got = snaps.Snap(at, "hold", "", 0.0)               # Rhino's point may sit on a stud next to the line
        self._rest(got, st)
        self.snap = got

    def _follows(self, vp, xy, given, base, mouse, px):
        """True where a point that Rhino holds on a line from base would be for this mouse, within px pixels. Typed coordinates
        on that same line can be anywhere on it."""
        s, z = self.s, self.level
        flat = lambda x, y: vp.WorldToClient(G.Point3d(x * s, y * s, z))
        g = vp.WorldToClient(G.Point3d(given.X, given.Y, z))
        a = flat(*base)
        u = snaps.sub((given.X / s, given.Y / s), base)
        n = snaps.dot(u, u)
        if n < 1e-9:
            return True
        q = flat(*snaps.add(base, snaps.mul(u, snaps.dot(snaps.sub(mouse, base), u) / n)))      # the foot in the model
        if math.hypot(q.X - g.X, q.Y - g.Y) <= px:
            return True
        x, y = g.X - a.X, g.Y - a.Y                                                             # or the nearest on screen
        n = x * x + y * y
        t = ((xy[0] - a.X) * x + (xy[1] - a.Y) * y) / n if n > 1e-9 else 0.0
        return math.hypot(a.X + t * x - g.X, a.Y + t * y - g.Y) <= px

    def _holding(self, base, seen, off, reach, follows):
        """(typed length, direction locked with Tab) that Rhino keeps the point to, seen from how it moved."""
        if not self.trail or snaps.length(snaps.sub(self.trail[-1][0], seen)) > 1e-4:
            self.trail = self.trail[-2:] + [(seen, off)]
        if len(self.trail) < 2:
            return None, None
        ds = [snaps.length(snaps.sub(p, base)) for p, _ in self.trail]
        if min(ds) < 1e-4:
            return None, None
        if len(ds) > 1 and abs(ds[-1] - ds[-2]) < 1e-6 * max(1.0, ds[-1]):
            return ds[-1], None
        u = snaps.mul(snaps.sub(seen, base), 1.0 / ds[-1])
        v = snaps.mul(snaps.sub(self.trail[-2][0], base), 1.0 / ds[-2])
        if follows and abs(snaps.cross(u, v)) < 1e-7:
            if self.locked is not None or max(self.trail[-1][1], self.trail[-2][1]) > 1.5 * reach:
                self.locked = u
                return None, u
        self.locked = None
        return None, None

    def _tracks(self, st, axes, flat):
        """What the point can be in line with."""
        if not st.track:
            return []
        square = [axes[0], axes[1]]
        pts = [flat(p) for p in self.points]
        out = []
        for i, p in enumerate(pts):
            if i and i < len(pts) - KEPT:
                continue
            own = []
            if i == len(pts) - 1 and i:                         # straight on from the last piece, or square to it
                v = snaps.sub(pts[i], pts[i - 1])
                L = snaps.length(v)
                if L > snaps.SAME:
                    own = [(v[0] / L, v[1] / L), (-v[1] / L, v[0] / L)]
            out.append(snaps.Track(p, square + own))
        return out + [snaps.Track(sp.p, square + list(sp.dirs)) for sp in self.rested]

    def _rest(self, got, st):
        """A corner the mouse stays on for a moment is one to be in line with."""
        now, spot = time.time(), got.spot if got is not None else None
        if self.here is not None:
            old, since = self.here
            if spot is not None and _near(old.p, spot.p):
                spot, now = old, since
            if time.time() - since >= st.delay and not any(_near(r.p, old.p) for r in self.rested):
                self.rested = (self.rested + [old])[-st.most:]
        self.here = (spot, now) if spot is not None else None

    # -- drawing ------------------------------------------------------------------------------------------
    def on_draw(self, sender, e):
        if not self.broken and self.given is not None and e.Viewport.Id == self.vp.Id and not self._same(e.CurrentPoint, self.given):
            try:                                        # Rhino has moved the point since it told about the mouse
                self.trail, self.locked = self.before
                self._look(e.Viewport, self.xy, e.CurrentPoint, self.shift, sender)
            except Exception as ex:
                self._fail(ex)
        p = None if self.broken or self.given is None else self._model()
        if self.band is not None:                       # first, so the marks lie on top of it
            self.band.on_draw(sender, e if p is None else _Seen(e, p))
        if not self.broken and self.given is not None:
            try:
                self._draw(e.Display, e.Viewport)
            except Exception as ex:
                self._fail(ex)

    def _draw(self, disp, vp):
        from ..viewport import overlay
        if not self.points and self.snap is None:
            self._hint(disp, vp)
        if self.snap is None or self.snap.kind == "hold":
            return
        scale = float(disp.DpiScale or 1.0)
        rgb = overlay.colors()["measure"]
        ink, halo = overlay._c(rgb), overlay._c(overlay.colors()["halo"])
        to = lambda p: vp.WorldToClient(G.Point3d(p[0] * self.s, p[1] * self.s, self.level))
        world = lambda p: G.Point3d(p[0] * self.s, p[1] * self.s, self.level)
        width = theme.pen("canvas.snap_guide")[0]
        for a, b in self.snap.guides:
            disp.DrawPatternedLine(world(a), world(b), ink, DOTS, max(1, int(round(width * scale))))
            _mark(disp, to(a), "source", 0.35 * theme.num("canvas.snap_mark.size") * scale, ink, halo, width * scale)
        c = to(self.snap.p)
        r = 0.5 * theme.num("canvas.snap_mark.size") * scale
        _mark(disp, c, self.snap.kind, r, ink, halo, theme.num("canvas.snap_mark.width") * scale)
        if self.vp is not None and vp.Id == self.vp.Id and self.snap.label:
            overlay._tag(disp, [self.snap.label], c.X + 14 * scale, c.Y - 34 * scale, vp)

    def _hint(self, disp, vp):
        """Before the first click: which of Rhino's switches keeps this from working."""
        if self.vp is None or vp.Id != self.vp.Id or self.xy is None or self.when is not None:
            return
        from ..viewport import overlay
        st = Settings()
        off = [n for n, on in (("Osnap", st.osnap), ("SmartTrack", st.track)) if not on]
        if off:
            overlay._tag(disp, ["{} off in Rhino".format(" and ".join(off) + (" is" if len(off) == 1 else " are"))],
                         self.xy[0] + 18, self.xy[1] - 34, vp)


def _near(a, b):
    return snaps.length(snaps.sub(a, b)) <= 0.05


def _per_unit(vp, p):
    r = vp.GetWorldToScreenScale(p)
    r = r[1] if isinstance(r, tuple) else r
    return float(r or 0.0)


def _axes(cp):
    """The construction plane's directions in plan."""
    x, y = cp.XAxis, cp.YAxis
    v = (x.X, x.Y) if math.hypot(x.X, x.Y) > 0.5 else (y.X, y.Y)
    L = math.hypot(*v)
    v = (v[0] / L, v[1] / L) if L > 1e-9 else (1.0, 0.0)
    return v, (-v[1], v[0])


def _nearest(axes, angle, v):
    """The direction Ortho keeps for a piece going to v. angle: in radians."""
    if snaps.length(v) < 1e-9:
        return axes[0]
    a = math.atan2(snaps.dot(v, axes[1]), snaps.dot(v, axes[0]))
    a = round(a / angle) * angle
    c, s = math.cos(a), math.sin(a)
    return (c * axes[0][0] + s * axes[1][0], c * axes[0][1] + s * axes[1][1])


def _line(disp, a, b, color, width):
    P = System.Drawing.PointF
    disp.Draw2dLine(P(float(a[0]), float(a[1])), P(float(b[0]), float(b[1])), color, float(width))


MARKS = {
    "corner": [[(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]],
    "mid": [[(-1, 0.8), (1, 0.8), (0, -1), (-1, 0.8)]],
    "cross": [[(-1, -1), (1, 1)], [(-1, 1), (1, -1)]],
    "square": [[(-1, -1), (-1, 1), (1, 1)], [(-1, 0), (0, 0), (0, 1)]],
    "face": [[(-1, 0), (0, -1), (1, 0), (0, 1), (-1, 0)]],
    "track": [[(-1, 0), (1, 0)], [(0, -1), (0, 1)]],
    "center": [[(-1, -0.4), (-0.4, -1), (0.4, -1), (1, -0.4), (1, 0.4), (0.4, 1), (-0.4, 1), (-1, 0.4), (-1, -0.4)], [(-0.3, 0), (0.3, 0)], [(0, -0.3), (0, 0.3)]],
}
MARKS["end"] = MARKS["picked"] = MARKS["source"] = MARKS["corner"]


def _mark(disp, c, kind, r, color, halo, width):
    for col, w in ((halo, width + 2.0), (color, width)):
        for poly in MARKS[kind]:
            for a, b in zip(poly, poly[1:]):
                _line(disp, (c.X + r * a[0], c.Y + r * a[1]), (c.X + r * b[0], c.Y + r * b[1]), col, w)
