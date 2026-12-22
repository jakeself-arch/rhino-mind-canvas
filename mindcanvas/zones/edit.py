"""Wall zones on walls of the model: MCZones, the panel and the drag handles all change them here.

    w = edit.Wall(doc, lib, driver)          what a wall's zones are now, and where a point on it is
    edit.commit(w, raw, "Mind Canvas: ...")  new zones, as one undo step; on any failure the wall stays as it was

The edits themselves are plain list operations (model.py): model.add, step, move, slide, change, remove.
"""

import copy

from .. import engine, geo, library, meta, safe, timing, units
from . import model, of

G = geo.G
NEAR_IN = 3.0          # a click this close to a line means that line
SNAP_IN = 3.0          # ... and this close to a window's sill or head, a jamb or a corner, that height or place


class Wall(object):
    def __init__(self, doc, lib, driver):
        from .. import masses
        self.doc, self.lib, self.driver = doc, lib or library.get(), driver
        self.id = str(driver.Id)
        self.params = meta.params(driver)
        self.style = meta.get(driver, meta.ASSEMBLY)
        self.raw = copy.deepcopy(of(self.params, self.lib.assembly(self.style)))
        self.s = units.inch_scale(doc)
        self.info = masses.WallInfo(doc, self.lib, driver)
        self.length = self.info.raw.GetLength() / self.s
        self.height = self.info.height / self.s
        self.base = self.info.base_z

    @property
    def line(self):
        return self.info.raw

    def station(self, p):
        """Inches along the wall's line as drawn to the place nearest to a point."""
        from ..openings import core
        return core.station_of(self.line, p) / self.s

    def height_of(self, p):
        """Inches above the wall's base."""
        return (p.Z - self.base) / self.s

    # -- what is where ---------------------------------------------------------------------------------
    def heights(self, station):
        """[height of line i over a station] (the wall's height where it runs along the top)."""
        return [min(z.line.at(station), self.height) for z in model.parse(self.raw)]

    def part_at(self, station, h):
        """Index of the part at a place: 0 = the lowest, len(raw) = the wall's own style."""
        for i, top in enumerate(self.heights(station)):
            if h < top - 1e-6:
                return i
        return len(self.raw)

    def name(self, i):
        return self.raw[i]["style"] if i < len(self.raw) else self.style

    def line_at(self, station, h, near=NEAR_IN):
        """Index of the line nearest to a place, None when none is within `near`."""
        best = None
        for i, top in enumerate(self.heights(station)):
            d = abs(top - h)
            if d <= near and (best is None or d < best[0]):
                best = (d, i)
        return best[1] if best else None

    # -- snapping -----------------------------------------------------------------------------------------
    def openings(self):
        from ..openings import core
        out = []
        for o in core.hosted(self.doc, self.driver.Id):
            try:
                p, t = meta.params(o), core.merged_type(self.lib, meta.get(o, meta.ASSEMBLY), meta.params(o))
                w, h, sill = [units.parse_length(p.get(k, t[k])) for k in ("width", "height", "sill")]
                out.append((float(p.get("station", 0.0)), w, sill, h, t.get("category") == "door"))
            except Exception:
                continue
        return out

    def course(self, style):
        """The height of a course (with its joint) of a style laid in brick or block, None for any other."""
        from ..components import masonry
        from ..kinds import wall as wallkind
        try:
            specs = wallkind.layer_specs(self.lib, self.lib.assembly(style), {})
        except Exception:
            return None
        for sp in specs:
            if sp.get("component") != "masonry":
                continue
            o = sp.get("options") or {}
            b = o.get("brick", "modular")
            try:
                if isinstance(b, dict):
                    c = b.get("coursing")
                    return units.parse_length(c[1]) / float(c[0]) if c else None
                n, h = masonry.BRICKS[str(b).lower().split()[0]][4]
                return float(h) / n
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                return None
        return None

    def snap_height(self, h, station=None, fine=False, style=None):
        """A height picked by eye: the sill or head of a window nearby, else a course of the style
        below the line, else a whole inch (fine: 1/8")."""
        if fine:
            return round(h * 8.0) / 8.0
        best = None
        for st, w, sill, oh, door in self.openings():
            if station is not None and abs(st - station) > 0.5 * w + 120:
                continue
            for v in ([] if door else [sill]) + [sill + oh]:
                if abs(v - h) <= SNAP_IN and (best is None or abs(v - h) < abs(best - h)):
                    best = v
        if best is not None:
            return best
        c = self.course(style) if style else None
        if c:
            return round(round(h / c) * c, 4)
        return float(round(h))

    def snap_station(self, st, fine=False):
        """A place along the wall picked by eye: an end, a corner or a window's jamb nearby, else a whole inch."""
        if fine:
            return round(st * 8.0) / 8.0
        marks = [0.0, self.length]
        crv = self.line
        marks += [crv.GetLength(G.Interval(crv.Domain.T0, t)) / self.s for t in geo.kink_parameters(crv)]
        for at, w, _, _, _ in self.openings():
            marks += [at - 0.5 * w, at + 0.5 * w]
        m = min(marks, key=lambda v: abs(v - st))
        return round(m, 4) if abs(m - st) <= SNAP_IN else float(round(st))

    # -- drawing --------------------------------------------------------------------------------------------
    def face(self, d_extra=0.0):
        """The exterior face line (raw direction) the lines are drawn on: the curve offset to the outermost face."""
        if not hasattr(self, "_face"):
            y = self.info.y_ext
            for z in self.raw:
                y = max(y, self._ext(z))
            self._face = geo.offset(self.info.curve, y, self.doc.ModelAbsoluteTolerance)
        return self._face

    def _ext(self, z):
        from . import build
        from ..kinds import wall as wallkind
        try:
            own = wallkind.stack_offsets(self.lib, self.lib.assembly(self.style), self.params, self.s)
            return max(q[1] for q in build.stack(self.lib, model.Zone(z), own, self.s))
        except Exception:
            return self.info.y_ext

    def point(self, station, h):
        """A point on the exterior face, at a station and a height."""
        ok, t = self.line.LengthParameter(min(max(station, 0.0), self.length) * self.s)
        p = self.line.PointAt(t)
        f = self.face()
        ok, u = f.ClosestPoint(G.Point3d(p.X, p.Y, f.PointAtStart.Z))
        q = f.PointAt(u)
        return G.Point3d(q.X, q.Y, self.base + h * self.s)

    def path(self, a, b, h):
        """Points on the face from station a to station b at a height: its corners, and arcs in short pieces."""
        crv = self.line
        at = [crv.GetLength(G.Interval(crv.Domain.T0, t)) / self.s for t in geo.kink_parameters(crv)]
        ok, _ = crv.TryGetPolyline()
        if not ok:
            at += [self.length * k / 48.0 for k in range(1, 48)]
        return [self.point(v, h) for v in [a] + sorted(v for v in at if a < v < b) + [b]]

    def drawn(self, raw=None):
        """[[points]]: every zone line with its steps, as polylines on the exterior face."""
        out = []
        for z in model.parse(self.raw if raw is None else raw):
            pts = []
            steps = [q for q in z.line.steps if q[0] < self.length - 1e-6]
            for k, (st, h) in enumerate(steps):
                e = steps[k + 1][0] if k + 1 < len(steps) else self.length
                pts += self.path(st, e, min(h, self.height))
            if pts:
                out.append(pts)
        return out


def check(w, raw):
    """Refuse zones the wall can't be built with, in the user's words."""
    model.parse(raw)
    for z in raw:
        try:
            kind = w.lib.assembly(z["style"]).get("kind", "wall")
        except Exception:
            raise model.ZoneError("There is no wall style called '{}'.".format(z["style"]))
        if kind != "wall":
            raise model.ZoneError("'{}' is not a wall style.".format(z["style"]))
    return raw


def settings(w, raw):
    """The params change for new zones: a wall whose style has zones of its own keeps an empty list when they go."""
    if not raw:
        return {"zones": [] if w.lib.assembly(w.style).get("zones") else None}
    if w.params.get("zones") is None and raw == w.lib.assembly(w.style).get("zones"):
        return {}
    return {"zones": raw}


def commit(w, raw, label="wall zones"):
    """Give the wall new zones and rebuild it, with the walls joined to it. One undo step. Returns the BuildResult
    (None: nothing changed)."""
    ch = settings(w, check(w, raw))
    if not ch or raw == w.raw:
        return None
    return change(w, ch, label)


def change(w, params, label):
    d = w.doc.Objects.FindId(w.driver.Id)
    if d is None or d.IsDeleted:
        raise model.ZoneError("That wall is gone.")
    with safe.edit(w.doc, "Mind Canvas: " + label, [d.Id], w.lib), timing.span("wall zones", label):
        r = engine.update_params(w.doc, d, params, w.lib)
    return r


def lead(w, opening, lower):
    """Which part a window that crosses a line takes its place in the wall from."""
    with safe.edit(w.doc, "Mind Canvas: window in a wall zone", [w.driver.Id, opening.Id], w.lib):
        return engine.update_opening(w.doc, opening, {"zone": "lower" if lower else None}, lib=w.lib)


def save_style(w, name=None):
    """Save the wall's parts as one wall style of this model and give it to the wall. Returns the style's name."""
    from .. import live, styles
    lib, doc = w.lib, w.doc
    if not w.raw:
        raise model.ZoneError("This wall has one style only. Split it first.")
    if any(not model.Line(z.get("line", 24)).level for z in w.raw):
        raise model.ZoneError("Steps belong to one wall, so a style can only hold level lines. Make its lines level first.")
    d = copy.deepcopy(lib.assembly(w.style))
    if w.params.get("layers"):
        d["layers"] = copy.deepcopy(w.params["layers"])
    d["based_on"] = d.get("based_on") or w.style
    d["zones"] = copy.deepcopy(w.raw)
    new = styles.free_name(lib, name or "{} on {}".format(w.style, w.raw[-1]["style"].replace("Ext - ", "")))
    before = styles.table(doc)

    def restore():
        styles.write(doc, before)
        lib.set_model_entries(before, styles.key_of_model(doc))

    with safe.edit(doc, "Mind Canvas: save wall style", [w.driver.Id], lib) as e:
        e.on_failure(restore)
        styles._put(doc, lib, new, d)
        prm = dict((k, v) for k, v in w.params.items() if k not in ("zones", "layers"))
        with live.quiet():
            meta.write_driver(doc, doc.Objects.FindId(w.driver.Id), "wall", new, prm)
        engine.build(doc, w.driver.Id, lib)
    return new
