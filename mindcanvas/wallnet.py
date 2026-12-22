"""The model's walls as plan runs (runs.py), and what temporary dimensions, locks, a typed length and Split
write back.

    net(doc, lib)                     runs.Wall for every wall (kept until the model changes)
    half_width(doc, lib, opening)     half the rough opening of a window / door (inches)
    locks(doc)                        [(run key, run key, held inches)]
    lock / unlock(doc, ...)
    preview(...)                      the Move a typed value makes; nothing is written
    apply(doc, lib, move, label)      write it: one undo step, all or nothing
    hold(doc, lib, ids)               walls moved with Rhino's own tools: the walls locked to them follow
    split(doc, lib, wall, point)

A lock is kept on BOTH walls (user text mc.locks: JSON {lock id: [this run, other wall, other run, held
distance]}), so a copied wall, whose lock names walls that don't name it back, holds nothing.
"""

import json

import Rhino
import System

from . import bending, curves, docutil, engine, geo, library, live, meta, pushing, runs, safe, selection, timing, units

G = Rhino.Geometry
LOCKS = "mc.locks"
LOCK_TOL = 1.0 / 64
CURVED = "it is curved, so drag its dots or use Rhino's Move instead."
MASS = "a wall mass drives it, so push the mass instead."

_cache = {"key": None, "walls": [], "each": {}}


def _read(doc, lib, d, s):
    from . import masses, wallmasses
    raw = d.Geometry
    info = masses.WallInfo(doc, lib, d)
    fixed, curved = None, False
    ok, pl = raw.TryGetPolyline()
    if ok:
        pts = list(pl)
    else:
        fixed, curved = CURVED, True
        pieces = curves.rows(raw, doc.ModelAbsoluteTolerance)
        pts = [G.Point3d(q.x, q.y, 0) for q in _coarse(pieces)]
    if wallmasses.mass_of(doc, d) is not None:
        fixed = MASS
    # the faces are offsets from the oriented curve; the runs are as drawn
    ccw = raw.IsClosed and raw.ClosedCurveOrientation(G.Vector3d.ZAxis) == G.CurveOrientation.CounterClockwise
    sgn = -1.0 if bool(ccw) != bool(meta.params(d).get("flip")) else 1.0
    w = runs.Wall(d.Id, [(p.X / s, p.Y / s) for p in pts], sgn * info.y_ext / s, sgn * info.y_int / s,
                  info.base_z / s, (info.base_z + info.height) / s, fixed, meta.get(d, meta.ASSEMBLY) or "Wall", curved)
    w.core = _core(lib, d, sgn, w)
    if curved and fixed is CURVED:
        _bent(w, raw, pieces, doc.ModelAbsoluteTolerance, s)
    return w


def _bent(w, raw, pieces, tol, s):
    """What a curved wall is dragged and snapped to by (inches)."""
    w.fine = [(q.x / s, q.y / s) for i, piece in enumerate(pieces) for q in piece[1 if i else 0:]]
    w.rows = [[curves.Row(q.x / s, q.y / s, q.u, q.v) for q in piece] for piece in pieces]
    w.center = _center(raw, tol, s)


def _coarse(pieces, turn=0.175):
    """Fewer points of a curve: rooms and floors go by them. One wherever it has turned about 10 degrees."""
    out = []
    for piece in pieces:
        if not out:
            out.append(piece[0])
        t = 0.0
        for a, b in zip(piece, piece[1:]):
            t += abs(curves.bend(a, b)[0])
            if t >= turn - 1e-6 and b is not piece[-1]:
                out.append(b)
                t = 0.0
        out.append(piece[-1])
    return out


def _center(raw, tol, s):
    ok, c = raw.TryGetCircle(tol) if raw.IsClosed else raw.TryGetArc(tol)
    return (c.Center.X / s, c.Center.Y / s) if ok else None


def _core(lib, d, sgn, w):
    """The faces of the framing (offsets like lo / hi): where floors and roofs sit."""
    from .kinds import wall as wallkind
    prm = meta.params(d)
    core = [(a, b) for spec, a, b in wallkind.stack_offsets(lib, lib.assembly(meta.get(d, meta.ASSEMBLY)), prm, 1.0)
            if spec.get("core")]
    if not core:
        return w.lo, w.hi
    ds = [sgn * x for ab in core for x in ab]
    return min(ds), max(ds)


def net(doc, lib=None):
    lib = lib or library.get()
    key = (doc.RuntimeSerialNumber, selection.model_serial(), lib.version)
    if key == _cache["key"] and selection.is_on():
        return _cache["walls"]
    with timing.span("read walls") as t:
        s = units.inch_scale(doc)
        old, each, walls = _cache["each"], {}, []
        for d in meta.all_drivers(doc, "wall"):
            sig = (doc.RuntimeSerialNumber, d.RuntimeSerialNumber, meta.get(d, meta.ASSEMBLY),
                   d.Attributes.GetUserString(meta.PARAMS), d.Attributes.GetUserString("mc.mass"), lib.version)
            hit = old.get(str(d.Id))
            if hit is None or hit[0] != sig:
                try:
                    hit = (sig, _read(doc, lib, d, s))
                except Exception:           # a wall that can't be read measures nothing; its build says why
                    continue
            each[str(d.Id)] = hit
            walls.append(hit[1])
        t.detail = "{} walls".format(len(walls))
    _cache.update(key=key, walls=walls, each=each)
    return walls


def _read_curtain(doc, lib, d, s):
    from .curtainwall import settings as cwsettings
    from .kinds import curtainwall as cwkind
    from .viewport import shapes
    raw = d.Geometry
    st = cwsettings.merged(lib.assembly(meta.get(d, meta.ASSEMBLY)), meta.params(d))
    S = cwsettings.Dims(lib, st)
    y = cwkind.glass_y(S, st.get("reference", "glass"), 1.0)
    ccw = raw.IsClosed and raw.ClosedCurveOrientation(G.Vector3d.ZAxis) == G.CurveOrientation.CounterClockwise
    sgn = -1.0 if bool(ccw) != bool(meta.params(d).get("flip")) else 1.0
    base = raw.PointAtStart.Z / s + units.parse_length(meta.params(d).get("base_offset", 0))
    h = units.parse_length(meta.params(d).get("height") or lib.assembly(meta.get(d, meta.ASSEMBLY)).get("default_height", 160))
    return runs.Wall(d.Id, [(p.X / s, p.Y / s) for p in shapes.pts(raw, n=16)], sgn * (y - S.q_front()), sgn * (y - S.q_back()),
                     base, base + h, None, "Curtain wall")


def curtain(doc, lib, d):
    """A curtain wall as a runs.Wall (inches), like the walls of net()."""
    s = units.inch_scale(doc)
    w = _read_curtain(doc, lib or library.get(), d, s)
    ok, _ = d.Geometry.TryGetPolyline()
    if not ok:
        w.fixed, w.curved = CURVED, True
        _bent(w, d.Geometry, curves.rows(d.Geometry, doc.ModelAbsoluteTolerance), doc.ModelAbsoluteTolerance, s)
    return w


def plans(doc, lib=None):
    """[rooms.Plan] of the walls and curtain walls, a plan per level, the construction plane's level first."""
    from . import rooms
    lib = lib or library.get()
    view = doc.Views.ActiveView
    s = units.inch_scale(doc)
    z = view.ActiveViewport.ConstructionPlane().OriginZ / s if view is not None else 0.0
    with timing.span("find rooms") as t:
        walls = list(net(doc, lib))
        for d in meta.all_drivers(doc, "curtain_wall"):
            try:
                walls.append(_read_curtain(doc, lib, d, s))
            except Exception:
                continue
        t.detail = "{} walls".format(len(walls))
        return [rooms.Plan(g) for g in rooms.stories(walls, z)]


def find(walls, id_):
    for w in walls:
        if w.id == str(id_):
            return w
    return None


def _guid(x):
    return System.Guid(str(x))


# -- windows and doors -------------------------------------------------------------------------------------
def half_width(lib, op):
    from .openings import core
    prm = meta.params(op)
    ro = prm.get("ro")
    if ro:
        return 0.5 * float(ro["width"])
    try:
        t = core.merged_type(lib, meta.get(op, meta.ASSEMBLY), prm)
    except Exception:           # its type is not in this library: the wall skips it too, but it keeps its place
        t = {"width": 36, "shim": 0.5}
    return 0.5 * units.parse_length(prm.get("width", t["width"])) + units.parse_length(t["shim"])


def opening_run(doc, lib, op, walls=None):
    """(run, distance along it to the center, half width, distance to the run's start) of a window / door."""
    from .openings import core
    host = core.host_of(doc, op)
    w = find(walls or net(doc, lib), host.Id) if host is not None else None
    if w is None or w.curved:
        return None
    i, s, before = runs.segment_at(w.pts, float(meta.params(op).get("station", 0.0)))
    return w.run(i), s, half_width(lib, op), before


def slide_opening(doc, lib, op, dim, value):
    """The new station of a window / door whose Dim is typed; Refused when it doesn't fit."""
    if value < 0:
        raise runs.Refused("A distance can't be negative.")
    run, s, half, before = opening_run(doc, lib, op)
    other = [d for d in runs.opening_dims(net(doc, lib), run, s, half) if d.side == -dim.side][0]
    if value - dim.value > other.value + 1e-6:
        raise runs.Refused("There is only {} left on the other side.".format(units.format_inches(max(0.0, other.value))))
    return round(before + s + dim.side * (dim.value - value), 4)


# -- locks ----------------------------------------------------------------------------------------------------
def _entries(d):
    try:
        e = json.loads(d.Attributes.GetUserString(LOCKS) or "{}")
        return e if isinstance(e, dict) else {}
    except ValueError:
        return {}


def _write_entries(doc, d, e):
    a = d.Attributes.Duplicate()
    if e:
        a.SetUserString(LOCKS, json.dumps(e, sort_keys=True))
    else:
        a.DeleteUserString(LOCKS)
    doc.Objects.ModifyAttributes(d, a, True)


def locks_of(doc, d):
    """{lock id: ((this id, run), (other id, run), held)}: the locks of a wall whose other wall agrees."""
    out = {}
    for lid, e in _entries(d).items():
        try:
            mine, other, theirs, held = int(e[0]), str(e[1]), int(e[2]), float(e[3])
            o = doc.Objects.FindId(_guid(other))
            back = _entries(o).get(lid) if meta.is_driver(o) else None
            if back and str(back[1]) == str(d.Id):
                out[lid] = ((str(d.Id), mine), (other, theirs), held)
        except Exception:
            continue
    return out


def locks(doc, walls=None):
    seen, out = set(), []
    for w in (walls if walls is not None else net(doc)):
        d = doc.Objects.FindId(_guid(w.id))
        if d is None or not d.Attributes.GetUserString(LOCKS):
            continue
        for lid, (a, b, held) in locks_of(doc, d).items():
            if lid not in seen:
                seen.add(lid)
                out.append((a, b, held))
    return out


def pairs(ls):
    return [(a, b) for a, b, _ in ls]


def lock_between(doc, a, b):
    """The id of the lock that holds two runs, or None."""
    d = doc.Objects.FindId(_guid(a[0]))
    for lid, (x, y, _) in (locks_of(doc, d) if d is not None else {}).items():
        if x == (str(a[0]), a[1]) and y == (str(b[0]), b[1]):
            return lid
    return None


def lock(doc, walls, a, b):
    """Hold the distance between two runs from now on."""
    err = runs.lock_error(walls, a, b, 0.0)
    if err is None:
        raise runs.Refused("Only the distance between two parallel walls can be locked.")
    if str(a[0]) == str(b[0]):
        raise runs.Refused("Both sides belong to one wall, so they can't be locked to each other.")
    lid = str(System.Guid.NewGuid())[:8]
    held = err[1]
    back = runs.lock_error(walls, b, a, 0.0)[1]
    da, db = doc.Objects.FindId(_guid(a[0])), doc.Objects.FindId(_guid(b[0]))
    with safe.edit(doc, "Mind Canvas: lock distance", rebuild=False), live.quiet():
        e = _entries(da)
        e[lid] = [a[1], str(b[0]), b[1], round(held, 6)]
        _write_entries(doc, da, e)
        e = _entries(db)
        e[lid] = [b[1], str(a[0]), a[1], round(back, 6)]
        _write_entries(doc, db, e)
    return lid


def unlock(doc, lid, *ids):
    with safe.edit(doc, "Mind Canvas: free distance", rebuild=False), live.quiet():
        for i in ids:
            d = doc.Objects.FindId(_guid(i))
            e = _entries(d) if d is not None else {}
            if e.pop(lid, None) is not None:
                _write_entries(doc, d, e)


# -- writing a move ----------------------------------------------------------------------------------------------
def curve_of(doc, pts, z):
    s = units.inch_scale(doc)
    ps = [G.Point3d(x * s, y * s, z) for x, y in pts]
    return G.LineCurve(ps[0], ps[1]) if len(ps) == 2 else G.PolylineCurve(ps)


def _fits(name, s, half, L):
    if s - half < -0.01 or s + half > L + 0.01:
        raise runs.Refused("{} would no longer fit in its wall, so nothing moved.".format(name))


def apply(doc, lib, move, label="Move wall"):
    """Write a runs.Move: the wall lines, the windows and doors on them (they stay where they are, or ride
    along with their own segment) and the locks' distances; then rebuild the walls that changed and what is
    joined to them. Returns BuildResults."""
    from .openings import core
    lib, s = lib or library.get(), units.inch_scale(doc)
    curved = _curves(doc, move)
    if not move.pts and not curved:
        return []
    walls = net(doc, lib)
    old = dict((w.id, w) for w in walls)
    for i in move.pts:
        if i not in old:                        # a curtain wall
            old[i] = curtain(doc, lib, doc.Objects.FindId(_guid(i)))
    hosted = dict((i, core.hosted(doc, _guid(i))) for i in move.pts)
    todo = []
    for i, ops in hosted.items():
        w = old[i]
        shifted = dict((k[1], runs.mul(w.run(k[1]).n, d)) for k, d in move.moved.items() if k[0] == i)
        if i in move.carried:
            continue
        for op in ops:
            at = float(meta.params(op).get("station", 0.0))
            if i in move.pivot:
                st, seg, L = pushing.restation(w.pts, move.pts[i], at, move.pivot[i])
            else:
                st, seg, L = runs.restation(w.pts, move.pts[i], at, shifted)
            j, along, _ = runs.segment_at(move.pts[i], st)
            _fits(meta.get(op, meta.ASSEMBLY) or "A window", along if j == seg else 0.0, half_width(lib, op), L)
            todo.append((op, st))
    whole = []                                  # windows on a curved wall that got longer or shorter
    for i, crv in curved.items():
        ops = core.hosted(doc, _guid(i))
        whole += [op.Id for op in ops]
        if crv.GetLength() / s < runs.MIN_RUN:
            raise runs.Refused("A wall needs to be at least {:.0f}\" long.".format(runs.MIN_RUN))
    ids = [_guid(i) for i in list(move.pts) + list(curved)]
    with safe.edit(doc, "Mind Canvas: " + label, ids + [op.Id for op, _ in todo] + whole, lib), \
            timing.span("dimension edit", "{} walls".format(len(ids))):
        with live.quiet():
            for i, pts in move.pts.items():
                d = doc.Objects.FindId(_guid(i))
                doc.Objects.Replace(d.Id, curve_of(doc, pts, d.Geometry.PointAtStart.Z))
                if i in move.pivot:
                    where = lambda st, i=i: pushing.restation(old[i].pts, move.pts[i], st, move.pivot[i])[0]
                    _move_zones(doc, i, where)
                    _move_grid(doc, lib, i, where)
                elif i not in move.carried:
                    _move_zones(doc, i, lambda st, i=i: runs.restation(old[i].pts, move.pts[i], st)[0])
            for i, crv in curved.items():
                _stretch(doc, doc.Objects.FindId(_guid(i)), crv)
            for op, st in todo:
                prm = meta.params(op)
                if abs(st - float(prm.get("station", 0.0))) > 1e-4:
                    ch = {"station": round(st, 4)}
                    if prm.get("ro"):
                        ch["ro"] = prm["ro"]
                    core.update(doc, doc.Objects.FindId(op.Id), ch)
        selection.touch_model()
        out = engine.build_many(doc, [doc.Objects.FindId(i) for i in ids], lib)
        if curved and any(r.lost for r in out):
            raise ValueError("A window would no longer fit in it")
    return out


def _curves(doc, move):
    """{wall id: the new curve} of the curved walls in a move."""
    out = dict(move.curves)
    s = units.inch_scale(doc)
    for i, v in move.slid.items():
        out[i] = bending.slid(doc.Objects.FindId(_guid(i)).Geometry, G.Vector3d(v[0] * s, v[1] * s, 0.0))
    for i, to in move.ends.items():
        raw = out.get(i) or doc.Objects.FindId(_guid(i)).Geometry
        at = [G.Point3d(to[e][0] * s, to[e][1] * s, p.Z) if e in to else p for e, p in ((0, raw.PointAtStart), (-1, raw.PointAtEnd))]
        out[i] = bending.carried(raw, *at)
    return out


def _stretch(doc, d, curve):
    """Another curve for a curved wall. Its windows, doors and wall types keep their place in proportion."""
    from .openings import core
    k = curve.GetLength() / d.Geometry.GetLength()
    doc.Objects.Replace(d.Id, curve)
    if abs(k - 1.0) < 1e-9:
        return
    for o in core.hosted(doc, d.Id):
        core.update(doc, o, {"station": round(float(meta.params(o).get("station", 0.0)) * k, 4)})
    _move_zones(doc, str(d.Id), lambda st: st * k)


def recurve(doc, lib, d, curve, label="Bend wall"):
    """Give a curved wall another curve. Its windows and doors keep their place in proportion. Returns the BuildResult."""
    from .openings import core
    lib = lib or library.get()
    s = units.inch_scale(doc)
    if curve.GetLength() / s < runs.MIN_RUN:
        raise runs.Refused("A wall needs to be at least {:.0f}\" long.".format(runs.MIN_RUN))
    ops = core.hosted(doc, d.Id)
    with safe.edit(doc, "Mind Canvas: " + label, [d.Id] + [o.Id for o in ops], lib):
        with live.quiet():
            _stretch(doc, d, curve)
        selection.touch_model()
        r = engine.build(doc, d.Id, lib)
        if r.lost:
            raise ValueError("A window would no longer fit in it")
    return r


def _move_grid(doc, lib, i, where):
    """A curtain wall's own grid lines, and what is told by them, stay where they are too."""
    from .curtainwall import edit, settings
    d = doc.Objects.FindId(_guid(i))
    if meta.get(d, meta.TYPE) != "curtain_wall":
        return
    name, prm = meta.get(d, meta.ASSEMBLY), meta.params(d)
    new = edit.carried(settings.merged(lib.assembly(name), prm), where, d.Geometry.GetLength() / units.inch_scale(doc),
                       prm.get("flip"))
    if new:
        meta.write_driver(doc, d, "curtain_wall", name, dict(prm, **new))


def _move_zones(doc, i, where):
    """The steps between a wall's wall types stay where they are when its line gets longer or shorter."""
    from .zones import model
    d = doc.Objects.FindId(_guid(i))
    prm = meta.params(d)
    if prm.get("zones"):
        prm["zones"] = model.mapped(prm["zones"], where)
        meta.write_driver(doc, d, meta.get(d, meta.TYPE), meta.get(d, meta.ASSEMBLY), prm)


def hold(doc, lib, ids):
    """After walls were moved with the gumball or any Rhino command: the walls locked to them follow, and the
    ones locked to those. Returns (BuildResults, messages)."""
    out, notes, done, queue = [], [], set(str(i) for i in ids), [str(i) for i in ids]
    while queue:
        lead = queue.pop(0)
        d = doc.Objects.FindId(_guid(lead))
        if d is None or not d.Attributes.GetUserString(LOCKS):
            continue
        for mine, other, held in locks_of(doc, d).values():
            if other[0] in done:
                continue
            walls = net(doc, lib)
            err = runs.lock_error(walls, mine, other, held)
            if err is None or abs(err[0]) <= LOCK_TOL:
                continue
            done.add(other[0])
            queue.append(other[0])
            try:
                rm, ro = runs.find(walls, mine[0]).run(mine[1]), runs.find(walls, other[0]).run(other[1])
                delta = -err[0] if runs.dot(rm.n, ro.n) > 0 else err[0]
                out += apply(doc, lib, runs.move(walls, other, delta), "hold a locked distance")
            except (runs.Refused, safe.EditFailed) as ex:
                notes.append("A locked distance could not hold. {}".format(ex))
    return out, notes


# -- split ---------------------------------------------------------------------------------------------------------
def split(doc, lib, d, station):
    """Cut a wall in two at a distance (inches) along its line. Each part keeps the style, the settings and
    the windows and doors that sit on it. Returns the ids of the two walls."""
    from . import wallmasses
    from .openings import core
    from .zones import model as zonemodel
    lib = lib or library.get()
    if wallmasses.mass_of(doc, d) is not None:
        raise runs.Refused("This wall can't be split: " + MASS)
    raw = d.Geometry
    if raw.IsClosed:
        raise runs.Refused("A closed wall can't be split at one point.")
    s = units.inch_scale(doc)
    L = raw.GetLength() / s
    if not runs.MIN_RUN <= station <= L - runs.MIN_RUN:
        raise runs.Refused("Split at least {:.0f}\" from the wall's ends.".format(runs.MIN_RUN))
    ops = core.hosted(doc, d.Id)
    for op in ops:
        half = half_width(lib, op)
        if abs(float(meta.params(op).get("station", 0.0)) - station) < half:
            raise runs.Refused("{} is in the way. Split beside it.".format(meta.get(op, meta.ASSEMBLY)))
    ok, t = raw.LengthParameter(station * s)
    parts = list(raw.Split(t) or [])
    if len(parts) != 2:
        raise runs.Refused("The wall's line could not be cut there.")
    with safe.edit(doc, "Mind Canvas: split wall", [d.Id] + [o.Id for o in ops], lib) as e, timing.span("split wall"):
        with live.quiet():
            a = d.Attributes.Duplicate()
            a.DeleteUserString(LOCKS)
            a.DeleteUserString(meta.JOINED)
            a.RemoveFromAllGroups()
            new = docutil.in_model(doc, doc.Objects.AddCurve(parts[1], a))
            e.on_failure(lambda: (engine.delete_parts(doc, new), doc.Objects.Delete(new, True)))
            doc.Objects.Replace(d.Id, parts[0])
            _write_entries(doc, doc.Objects.FindId(d.Id), {})          # its runs are numbered anew
            zones = zonemodel.split(meta.params(d).get("zones"), station)
            for i, z in ((d.Id, zones[0]), (new, zones[1])):
                if z:
                    x = doc.Objects.FindId(i)
                    meta.write_driver(doc, x, meta.get(x, meta.TYPE), meta.get(x, meta.ASSEMBLY), dict(meta.params(x), zones=z))
            for op in ops:
                prm = meta.params(op)
                st = float(prm.get("station", 0.0))
                if st > station:
                    prm["station"] = round(st - station, 4)
                    core.write(doc, op, meta.get(op, meta.ASSEMBLY), prm, new)
        selection.touch_model()
        engine.build_many(doc, [doc.Objects.FindId(d.Id), doc.Objects.FindId(new)], lib)
    return d.Id, new
