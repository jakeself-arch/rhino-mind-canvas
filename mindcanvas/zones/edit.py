"""Wall zones on walls of the model: MCZones, the panel and the drag handles all change them here.

    w = edit.Wall(doc, lib, driver)          what a wall's zones are now, and where a point on it is
    edit.commit(w, raw, "Mind Canvas: ...")  new zones, as one undo step; on any failure the wall stays as it was
    edit.commit_all(walls, change, label)    the same for several walls at once: change(w) -> its new zones
    edit.based(w, style, height)             the zones with a base of that style at the foot of the wall

The edits themselves are plain list operations (model.py): model.add, step, move, slide, change, remove.
"""

import copy

from .. import engine, geo, library, meta, safe, timing, units
from . import model, of

G = geo.G
NEAR_IN = 3.0          # a click this close to a line means that line
BASE_IN = 24.0         # a new base is this high
FIRST = ("Ext - Limestone Veneer / 2x6 Wood", "Ext - Rammed Earth, 18\" Solid")
TOP = model.TOP
STICKY = "mindcanvas.zones.base"        # (style, height in inches) of the last base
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
            self._face = geo.offset(self.info.curve, self.outer(), self.doc.ModelAbsoluteTolerance)
        return self._face

    def outer(self):
        """How far the wall reaches outward with all its parts (model units, from its line)."""
        return max([self.info.y_ext] + [self._ext(z) for z in self.raw])

    def foot(self):
        """[[points]]: the wall's outline on the ground, which is all of it a plan shows."""
        from ..viewport import shapes
        tol = self.doc.ModelAbsoluteTolerance
        faces = [shapes.at_z(shapes.pts(geo.offset(self.info.curve, y, tol)), self.base) for y in (self.outer(), self.info.y_int)]
        return faces + ([] if self.info.curve.IsClosed else [[faces[0][k], faces[1][k]] for k in (0, -1)])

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


def commit_all(walls, change_, label="wall zones"):
    """New zones for several walls: one undo step and one rebuild each, all of them or none. change_(w) -> zones."""
    todo = []
    for w in walls:
        raw = change_(w)
        ch = settings(w, check(w, raw))
        if ch and raw != w.raw:
            todo.append((w, ch))
    if not todo:
        return []
    from .. import live, wallmasses
    doc, lib = todo[0][0].doc, todo[0][0].lib
    drivers = [doc.Objects.FindId(w.driver.Id) for w, _ in todo]
    if any(d is None or d.IsDeleted for d in drivers):
        raise model.ZoneError("One of these walls is gone.")
    with safe.edit(doc, "Mind Canvas: " + label, [d.Id for d in drivers], lib), \
            timing.span("wall zones", "{}, {} walls".format(label, len(todo))):
        if len(todo) == 1 or any(wallmasses.mass_of(doc, d) is not None for d in drivers):
            return [engine.update_params(doc, d, ch, lib) for d, (_, ch) in zip(drivers, todo)]
        with live.quiet():
            for d, (_, ch) in zip(drivers, todo):
                prm = meta.params(d)
                for k, v in ch.items():
                    if v is None:
                        prm.pop(k, None)
                    else:
                        prm[k] = v
                meta.write_driver(doc, d, "wall", meta.get(d, meta.ASSEMBLY), prm)
        return engine.build_many(doc, [doc.Objects.FindId(d.Id) for d in drivers], lib)


# -- whole moves: what the panel's buttons and MCZones do ---------------------------------------------------------
def usual_style(lib, now=None, but=()):
    """The style a new part starts with: the last one used, else stone, else anything (never one in `but`)."""
    names = [n for n in lib.assemblies("wall") if n not in but]
    for n in (now,) + FIRST:
        if n in names:
            return n
    return names[0] if names else None


def based(w, style, h, joint="ledge"):
    """The wall's zones with `style` at its foot up to h. A base that is there gets the style and the height; steps in
    its line stay."""
    if style == w.style and len(w.raw) < 2:
        raise model.ZoneError("The wall above is '{}' too. Pick another style for its base.".format(style))
    if not w.raw:
        return model.add([], style, h, w.height, 0.0, joint=joint, align="exterior" if joint == "gap" else "interior")[0]
    return lifted(w, model.change(w.raw, 0, style=style), 0, h)


def lifted(w, raw, i, h):
    """Line i at height h: a stepped line keeps its steps, its first stretch below the wall's top gets the height."""
    z = model.parse(raw)[i]
    at = next((s for s, v in z.line.steps if v < w.height), 0.0)
    return model.move(raw, i, at + 0.5, h, w.length, w.height, all_=True)


def another(w, style):
    """One more part on top of the parts below: 2' of it, or half of what is left. Returns (zones, its index)."""
    top = max([0.0] + [v for z in model.parse(w.raw) for v in [min(h, w.height) for _, h in z.line.steps] if v < w.height])
    room = w.height - top
    if room < 2 * model.MIN_ZONE + model.MIN_H:
        raise model.ZoneError("There is no room for another part above the last line.")
    return model.add(w.raw, style, float(round(top + min(BASE_IN, 0.5 * room))), w.height, 0.0)


class Stretch(object):
    """A level piece of a line: from station a to b at height h (as high as the wall where it runs along the top)."""

    def __init__(self, a, b, h):
        self.a, self.b, self.h = a, b, h


def stretches(w, i, raw=None):
    steps = [q for q in model.parse(w.raw if raw is None else raw)[i].line.steps if q[0] < w.length - 1e-6]
    return [Stretch(s, steps[k + 1][0] if k + 1 < len(steps) else w.length, min(h, w.height)) for k, (s, h) in enumerate(steps)]


def stepped(w, i, up=12.0):
    """A step put into line i, for you to drag: the last third of its longest level piece goes up a foot (down when
    there is no room above)."""
    q = max(stretches(w, i), key=lambda q: q.b - q.a if q.h < w.height else 0.0)
    if q.b - q.a < 3 * model.MIN_STEP:
        raise model.ZoneError("The wall is too short for a step.")
    a, why = w.snap_station(q.a + (q.b - q.a) * 2.0 / 3.0), None
    c = w.course(w.name(i))
    if c:                                       # whole courses of brick or block
        up = max(1, round(up / c)) * c
    for h in (q.h + up, q.h - up):
        try:
            return model.step(w.raw, i, a, q.b, round(h, 4), w.length, w.height)
        except model.ZoneError as ex:
            why = why or ex
    raise why


def unstepped(w, i, k):
    """Stretch k taken out: the one before it runs on (the second one, for the first)."""
    q = stretches(w, i)
    h = q[k - 1 if k else 1].h
    return model.step(w.raw, i, q[k].a, q[k].b, TOP if h >= w.height else h, w.length, w.height)


def level(w, i, h=None):
    """Line i without steps, at h or at the height of its first stretch."""
    return model.step(w.raw, i, 0.0, w.length, stretches(w, i)[0].h if h is None else h, w.length, w.height)


def restyle(walls, i, name):
    """Give part i of the walls another style; past the last line that is the wall's own. One undo step."""
    if any(i < len(w.raw) for w in walls):
        return commit_all(walls, lambda w: model.change(w.raw, i, style=name), "wall zone style")
    from .. import styles
    doc, lib = walls[0].doc, walls[0].lib
    ds = [doc.Objects.FindId(w.driver.Id) for w in walls]
    with safe.edit(doc, "Mind Canvas: style", [d.Id for d in ds], lib):
        with live_quiet():
            for w, d in zip(walls, ds):
                if w.raw and w.params.get("zones") is None:         # parts that came with the style stay with the wall
                    meta.write_driver(doc, d, "wall", w.style, dict(meta.params(d), zones=w.raw))
        return styles.assign(doc, lib, [doc.Objects.FindId(d.Id) for d in ds], name)


def live_quiet():
    from .. import live
    return live.quiet()


def raw_of(lib, d):
    """The zones of a wall, without working out anything else about it."""
    return of(meta.params(d), lib.assembly(meta.get(d, meta.ASSEMBLY)))


def alike(raws):
    """The zones these walls share, None when they differ. Steps belong to one wall, so stepped lines always differ."""
    keys = [[(z.style, z.joint, z.align, z.shift, z.line.raw()) for z in model.parse(r)] for r in raws]
    if len(raws) > 1 and any(k != keys[0] for k in keys) or len(raws) > 1 and any(len(q[-1]) > 1 for q in keys[0]):
        return None
    return copy.deepcopy(raws[0])


# -- the last base, for the next one --------------------------------------------------------------------------------
def last(lib):
    """(style, height) of the last base."""
    import scriptcontext
    n, h = scriptcontext.sticky.get(STICKY) or (None, BASE_IN)
    return usual_style(lib, n), h


def remember(style, h):
    import scriptcontext
    scriptcontext.sticky[STICKY] = (style, h)


def typed_height(text, top=120.0):
    """A height typed for a line. A bare number is feet, as everywhere; one that would be past the top of the wall is
    inches (24 is 2')."""
    try:
        v = units.parse_typed(text)
    except ValueError:
        raise ValueError("'{}' is not a height. Try 2', 2'-6\" or 30\".".format(text))
    if v >= top and str(text).strip().replace(".", "", 1).isdigit():
        v /= 12.0
    if v < model.MIN_ZONE:
        raise ValueError("A part is at least {} high.".format(units.format_inches(model.MIN_ZONE)))
    return v


def typed_shift(text):
    """Inches out (+) or in (-) from a text; an empty one is 0."""
    t = str(text or "").strip()
    try:
        v = (-1.0 if t.startswith("-") else 1.0) * units.parse_length(t.lstrip("+- ") or "0")
    except (ValueError, ZeroDivisionError):
        raise ValueError("'{}' is not a distance. Try 2, 1-1/2 or -3 (inches).".format(t))
    if abs(v) > 48:
        raise ValueError("A part moves up to 4' out or in.")
    return v


def crossing(w, i):
    """[(window or door, station, True when its frame lines up with the lower part)] that cross line i."""
    from ..openings import core
    ln, out = model.parse(w.raw)[i].line, []
    for o in core.hosted(w.doc, w.driver.Id):
        try:
            p, t = meta.params(o), core.merged_type(w.lib, meta.get(o, meta.ASSEMBLY), meta.params(o))
            wd, h, sill = [units.parse_length(p.get(k, t[k])) for k in ("width", "height", "sill")]
            st = float(p.get("station", 0.0))
        except Exception:
            continue
        cuts = [st - 0.5 * wd, st + 0.5 * wd] + [s for s, _ in ln.steps if abs(s - st) < 0.5 * wd]
        if any(sill + 0.5 < min(ln.at(c), w.height) < sill + h - 0.5 for c in cuts):
            out.append((o, st, str(p.get("zone", "")).lower() == "lower"))
    return out


def lead(w, openings, lower):
    """Which part the windows that cross a line take their place in the wall from. Returns the BuildResults."""
    out = []
    with safe.edit(w.doc, "Mind Canvas: window in a wall zone", [w.driver.Id] + [o.Id for o in openings], w.lib):
        for o in openings:
            out.append(engine.update_opening(w.doc, w.doc.Objects.FindId(o.Id), {"zone": "lower" if lower else None}, lib=w.lib))
    return out


def save_style(w, name=None):
    """Save the wall's parts as one wall style of this model and give it to the wall. Returns the style's name."""
    from .. import live, styles
    lib, doc = w.lib, w.doc
    if not w.raw:
        raise model.ZoneError("This wall has one style only. Add a base first.")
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
