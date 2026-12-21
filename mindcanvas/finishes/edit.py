"""Editing siding and trim: give a wall face a style, take one off, pick, detach, change a style everywhere.

A Target is (driver id, face). Every edit goes through `commit`: the new settings are written, the new siding
and trim of all the walls are computed, and only then are the old parts swapped for the new ones. When anything
fails before that, the settings go back and the model keeps what it had. Only the siding and trim are
replaced; the rest of a wall rebuilds only when it depends on them (its own cladding comes or goes, stools and
flashing change: build.signature). One edit is one undo step.
"""

import copy
import json
import time

import System

from .. import docutil, engine, meta, units
from . import build, face as faces, styles

StyleError = styles.StyleError
COMPONENTS = {"siding": "siding", "trim": "trimset"}     # style type -> component
MIN_ZONE = 1.0


class EditError(Exception):
    """An edit that did not happen; the message is shown as it is."""


class Result(object):
    def __init__(self):
        self.walls, self.parts, self.rebuilt, self.seconds = 0, 0, 0, 0.0
        self.warnings = []
        self.before = None          # what `restore` needs to take the edit back


# -- a wall's settings (pure) -----------------------------------------------------------------------------------
def _spec(component, face, style, lo=0.0, hi=None, start=None):
    o = {"style": style, "face": face}
    if component == "siding":
        if lo > 0:
            o["from"] = round(lo, 4)
        if hi is not None:
            o["to"] = round(hi, 4)
        if start is not None:
            o["start"] = round(start, 4)
    name = "{} ({}{})".format("Siding" if component == "siding" else "Trim", face,
                              ", from {}".format(units.format_inches(lo)) if lo > 0 and component == "siding" else "")
    return {"component": component, "name": name, "options": o}


def zones(params, face):
    """[(from, to or None, style, start)] of the siding on a face, bottom up."""
    out = []
    for e in faces.specs(params, "siding", face):
        o = e["options"]
        num = lambda k: None if o.get(k) in (None, "") else units.parse_length(o[k])
        out.append((num("from") or 0.0, num("to"), o.get("style"), num("start")))
    return sorted(out, key=lambda z: z[0])


def _put(params, component, face, specs):
    out = copy.deepcopy(params)
    keep = [e for e in out.get("extras") or [] if e not in faces.specs(out, component, face)]
    out["extras"] = keep + specs
    if not out["extras"]:
        out.pop("extras")
    return out


def with_siding(params, face, style, lo=0.0, hi=None, start=None):
    """Params with a siding style from lo to hi (inches above the base; None = the top) on a face. What was
    there stays above and below. style None: take that part off."""
    top = lambda v: 1e9 if v is None else v
    a, b = lo or 0.0, top(hi)
    new = []
    for z0, z1, s, st in zones(params, face):
        z1 = top(z1)
        for p, q in ((z0, min(z1, a)), (max(z0, b), z1)):
            if q - p > MIN_ZONE:
                new.append((p, q, s, st))
    if style is not None:
        new.append((a, b, style, start))
    new.sort(key=lambda z: z[0])
    out = []
    for z in new:
        if out and out[-1][2:] == z[2:] and z[0] - out[-1][1] < 0.01:
            out[-1] = (out[-1][0], z[1]) + z[2:]
        else:
            out.append(z)
    return _put(params, "siding", face, [_spec("siding", face, s, p, None if q > 1e8 else q, st) for p, q, s, st in out])


def with_trim(params, face, style):
    return _put(params, "trimset", face, [_spec("trimset", face, style)] if style else [])


def at_height(params, face, height):
    """The siding zone (from, to, style, start) at a height above the base, or None."""
    for z in zones(params, face):
        if z[0] <= height and (z[1] is None or height < z[1]):
            return z
    return None


def style_at(params, component, face, height=0.0):
    """Name of the style on a face (siding: at a height above the base), or None."""
    if component == "siding":
        z = at_height(params, face, height)
        return z[2] if z else None
    es = faces.specs(params, component, face)
    return es[0]["options"].get("style") if es else None


def renamed(params, old, new, component, only=None):
    """Params that use style `new` where they used `old` (only: one face)."""
    out = copy.deepcopy(params)
    for e in out.get("extras") or []:
        if isinstance(e, dict) and e.get("component") == component:
            o = e.get("options") or {}
            if o.get("style") == old and only in (None, o.get("face", "exterior")):
                o["style"] = new
    return out


def uses(params, name):
    return any(isinstance(e, dict) and e.get("component") in ("siding", "trimset")
               and (e.get("options") or {}).get("style") == name for e in params.get("extras") or [])


# -- the model ---------------------------------------------------------------------------------------------------
def _obj(doc, did):
    o = doc.Objects.FindId(did if isinstance(did, System.Guid) else System.Guid(str(did)))
    return o if o is not None and not o.IsDeleted and meta.is_driver(o) else None


def users(doc, name):
    """Ids of the walls that use a style."""
    return [str(d.Id) for d in meta.all_drivers(doc, "wall") if uses(meta.params(d), name)]


def usage(doc):
    """{style name: how many walls use it}, in one pass over the model."""
    out = {}
    for d in meta.all_drivers(doc, "wall"):
        for n in set((e.get("options") or {}).get("style") for e in meta.params(d).get("extras") or []
                     if isinstance(e, dict) and e.get("component") in ("siding", "trimset")):
            out[n] = out.get(n, 0) + 1
    return out


def _signature(doc, lib, obj, params):
    from ..kinds import wall as wallkind
    from ..openings import core
    specs = wallkind.layer_specs(lib, lib.assembly(meta.get(obj, meta.ASSEMBLY)), params)
    bands = [(s.get("component", "solid"), wallkind.layer_name(s, i)) for i, s in enumerate(specs)]
    return build.signature(doc, lib, params, bands, bool(core.hosted(doc, obj.Id)))


def _write(doc, did, params):
    o = _obj(doc, did)
    meta.write_driver(doc, o, meta.get(o, meta.TYPE), meta.get(o, meta.ASSEMBLY), params)


def _changed_faces(old, new, names):
    """Faces of a wall whose finishes differ between two sets of params, or use one of the changed styles."""
    out = set()
    for f in faces.FACES:
        a, b = [[e for c in ("siding", "trimset") for e in faces.specs(p, c, f)] for p in (old, new)]
        if a != b or any((e.get("options") or {}).get("style") in names for e in b):
            out.add(f)
    return out


def _changed_styles(old, new):
    """Names of the styles that differ between two versions of the model's table (all of them when a profile
    changed)."""
    names = set(old["styles"]) | set(new["styles"])
    if old["profiles"] != new["profiles"]:
        shared = [n for n in old["profiles"] if n in new["profiles"] and old["profiles"][n] != new["profiles"][n]]
        gone = set(old["profiles"]) - set(new["profiles"])
        if shared or gone:
            return names
    return set(n for n in names if old["styles"].get(n) != new["styles"].get(n))


def _swap(doc, ctx, parts, did, which):
    """New siding and trim of the faces `which` in, then the old out: a failure half way leaves the old ones."""
    old = [o.Id for o in meta.parts_of(doc, did)
           if (meta.get(o, meta.EXTRA_PREFIX + build.TAG) or "|").split("|")[1] in which]
    group = docutil.ensure_group(doc, engine._group_name("wall", did))
    new = []
    try:
        for p in parts:
            pid = engine._bake(doc, ctx, p, did, group)
            if pid == System.Guid.Empty or pid is None:
                raise EditError("Rhino could not add a piece of {}".format("siding" if p.role == "siding" else "trim"))
            new.append(pid)
    except Exception:
        for i in new:
            doc.Objects.Delete(i, True)
        raise
    for i in old:
        doc.Objects.Delete(i, True)
    return len(new)


def _touched():
    """The UI keeps a count of model changes for its caches, when it is there."""
    try:
        from .. import selection
        selection.touch_model()
    except (ImportError, AttributeError):
        pass


def commit(doc, lib, changes, label, table=None, rebuild=True):
    """Write {driver id: new params} (and the model's own styles) and bring the walls up to date.
    Raises EditError with the model as it was when something fails."""
    from .. import live
    from ..joins import find
    from ..kinds import wall as wallkind
    t0 = time.time()
    out = Result()
    ids = [str(i) for i in changes]
    old = {}
    for i in ids:
        o = _obj(doc, i)
        if o is None or meta.get(o, meta.TYPE) != "wall":
            raise EditError("One of the walls is not there any more")
        old[i] = meta.params(o)
    old_table, old_styles = styles.raw(doc), styles.table(doc)
    out.before = (dict((i, copy.deepcopy(p)) for i, p in old.items()), old_table)
    sig = dict((i, _safe_signature(doc, lib, i, old[i])) for i in ids)
    undo = doc.BeginUndoRecord(label)            # 0 inside a command: Rhino's own record is open
    done = []

    def back():
        if table is not None:
            styles.write_table(doc, json.loads(old_table) if old_table else {})
        for i in ids:
            if _obj(doc, i) is not None:
                _write(doc, i, old[i])

    try:
        with live.quiet():
            try:
                if table is not None:
                    styles.write_table(doc, table)
                for i in ids:
                    _write(doc, i, changes[i])
                if not rebuild:
                    out.seconds = time.time() - t0
                    return out
                new = dict((i, _signature(doc, lib, _obj(doc, i), changes[i])) for i in ids)
                full = [i for i in ids if new[i] != sig[i]]
                names = _changed_styles(old_styles, styles.table(doc))
                which = dict((i, _changed_faces(old[i], changes[i], names)) for i in ids)
                with find.session():
                    todo = list(ids)
                    for i in full:                # the corner with a neighbour moves with the cladding
                        if sig[i] is None or new[i][0] != sig[i][0]:
                            for j in meta.joined_ids(_obj(doc, i)):
                                p = _obj(doc, j)
                                if p is not None and j not in todo and meta.get(p, meta.TYPE) == "wall" \
                                        and any(build_uses(meta.params(p))):
                                    todo.append(j)
                                    which[j] = set(faces.FACES)
                    ready = []
                    for i in todo:
                        o = _obj(doc, i)
                        ctx = wallkind.make_context(doc, lib, o, meta.get(o, meta.ASSEMBLY), meta.params(o))
                        parts = []
                        for c, f in build.finishes_of(ctx):
                            if i in full:                # built with the whole wall below: only see that it can be
                                parts += build.solids(ctx, f, c)
                            elif f in which[i]:
                                parts += build.parts(ctx, c, f, True)
                        ready.append((i, ctx, parts))
            except Exception:
                back()
                raise
            # everything is computed: put it in
            try:
                for i, ctx, parts in ready:
                    done.append(i)
                    if i in full:
                        r = engine.build(doc, System.Guid(i), lib, joined=False)
                        out.warnings += r.warnings
                        out.rebuilt += 1
                        out.parts += len(parts)
                    else:
                        out.warnings += list(ctx.warnings)
                        out.parts += _swap(doc, ctx, parts, i, which[i])
                    out.walls += 1
            except Exception:
                back()
                for i in done:
                    try:
                        engine.build(doc, System.Guid(i), lib, joined=False)
                    except Exception:
                        pass
                raise
    except EditError as ex:
        raise EditError("{}. Nothing changed.".format(str(ex).rstrip(". ")))
    except Exception as ex:
        raise EditError("That did not work ({}). Nothing changed.".format(str(ex).rstrip(". ") or type(ex).__name__))
    finally:
        if undo:
            doc.EndUndoRecord(undo)
    _touched()
    seen = []
    for w in out.warnings:
        if w not in seen:
            seen.append(w)
    out.warnings = seen
    out.seconds = time.time() - t0
    return out


def build_uses(params):
    return [e for e in params.get("extras") or [] if isinstance(e, dict) and e.get("component") in ("siding", "trimset")]


def _safe_signature(doc, lib, did, params):
    """None when it can't be read (then the whole wall rebuilds)."""
    try:
        return _signature(doc, lib, _obj(doc, did), params)
    except Exception:
        return None


def restore(doc, lib, before, label="Mind Canvas: undo siding or trim"):
    """Take an edit back (the Undo option inside MCSiding / MCTrim)."""
    old, raw = before
    alive = dict((i, p) for i, p in old.items() if _obj(doc, i) is not None)
    return commit(doc, lib, alive, label, table=json.loads(raw) if raw else {})


# -- edits ----------------------------------------------------------------------------------------------------------
def _bottom(doc, lib, o, params):
    """(bottom of the exterior face, the base) of a wall, in inches above z = 0."""
    from ..kinds import wall as wallkind
    s = units.inch_scale(doc)
    base = o.Geometry.PointAtStart.Z / s + units.parse_length(params.get("base_offset", 0))
    first = wallkind.layer_specs(lib, lib.assembly(meta.get(o, meta.ASSEMBLY)), params)[0]
    ov = (params.get("overrides") or {}).get(wallkind.layer_name(first, 0), {})
    return base - units.parse_length(ov.get("extend_bottom", (first.get("options") or {}).get("extend_bottom", 0)) or 0), base


def course_line(doc, lib, name, ids):
    """Height (inches, world) of a course line that walls `ids` should share: the one other walls with this
    style already have, else the lowest bottom among them. Courses then meet at every corner, also where
    walls start at different heights."""
    found = []
    for d in meta.all_drivers(doc, "wall"):
        p = meta.params(d)
        if str(d.Id) in ids or not uses(p, name):
            continue
        for z in zones(p, "exterior"):
            if z[2] == name:
                lo, base = _bottom(doc, lib, d, p)
                found.append(lo if z[3] is None else base + z[3])
    if found:
        return min(found)
    return min(_bottom(doc, lib, _obj(doc, i), meta.params(_obj(doc, i)))[0] for i in ids)


def apply(doc, lib, targets, name, lo=0.0, hi=None):
    """Give wall faces a style. targets: [(driver id, face)]. lo / hi: only this height (siding)."""
    view = styles.library_of(doc, lib)
    rec = styles.record(view, name)
    st = styles.resolve(view, rec)
    siding = rec.get("type", "siding") == "siding"
    if siding and hi is not None and hi - (lo or 0.0) < 2.0:
        raise EditError("The top of the siding must be above its bottom.")
    ids = []
    for i, f in targets:
        if str(i) not in ids:
            ids.append(str(i))
    if not ids:
        return Result()
    line = None
    if siding and st["direction"] == "horizontal" and any(f == "exterior" for _, f in targets):
        line = course_line(doc, lib, name, ids)
    changes = {}
    for i, f in targets:
        i = str(i)
        o = _obj(doc, i)
        if o is None:
            continue
        p = changes.get(i, meta.params(o))
        if siding:
            start = None
            if line is not None and f == "exterior":
                bottom, base = _bottom(doc, lib, o, p)
                if abs(line - bottom) > 0.01:
                    start = line - base
            changes[i] = with_siding(p, f, name, lo, hi, start)
        else:
            changes[i] = with_trim(p, f, name)
    return commit(doc, lib, changes, "Mind Canvas: " + ("siding" if siding else "trim"))


def remove(doc, lib, targets, type_, height=None):
    """Take the siding (height given: only the zone there) or trim off wall faces."""
    changes = {}
    for i, f in targets:
        i = str(i)
        o = _obj(doc, i)
        if o is None:
            continue
        p = changes.get(i, meta.params(o))
        if type_ == "trim":
            q = with_trim(p, f, None)
        elif height is None:
            q = with_siding(p, f, None)
        else:
            z = at_height(p, f, height)
            q = with_siding(p, f, None, z[0], z[1]) if z else p
        if q != p:
            changes[i] = q
    return commit(doc, lib, changes, "Mind Canvas: remove " + type_) if changes else Result()


def _checked(view, rec):
    styles.resolve(view, rec)
    return copy.deepcopy(rec)


def restyle(doc, lib, name, rec, profiles=None):
    """Change a style: the model keeps the new version and every wall that uses it follows."""
    t = styles.table(doc)
    t["profiles"].update(profiles or {})
    rec = dict(rec)
    if name in lib.data.get(styles.SECTION, {}):
        rec.setdefault("based_on", name)
    t["styles"][name] = rec
    _checked(styles.with_table(lib, t), rec)
    ids = users(doc, name)
    return commit(doc, lib, dict((i, meta.params(_obj(doc, i))) for i in ids), "Mind Canvas: edit style", table=t)


def new_style(doc, lib, name, rec, profiles=None):
    """Save a record as a new style of this model. Returns its name."""
    view = styles.library_of(doc, lib)
    name = styles.free_name(view, str(name or "").strip() or "My style")
    t = styles.table(doc)
    t["profiles"].update(profiles or {})
    t["styles"][name] = copy.deepcopy(rec)
    _checked(styles.with_table(lib, t), rec)
    commit(doc, lib, {}, "Mind Canvas: new style", table=t)
    return name


def detach(doc, lib, targets, type_, height=0.0):
    """Give wall faces a style of their own: a copy of the one they have. Returns its name."""
    comp = COMPONENTS[type_]
    names = []
    for i, f in targets:
        o = _obj(doc, i)
        n = style_at(meta.params(o), comp, f, height) if o is not None else None
        if n and n not in names:
            names.append(n)
    if not names:
        raise EditError("There is no {} on this wall face to detach.".format(type_))
    if len(names) > 1:
        raise EditError("These walls have different styles. Detach them one at a time.")
    old = names[0]
    view = styles.library_of(doc, lib)
    rec = copy.deepcopy(styles.record(view, old))
    rec["based_on"] = rec.get("based_on") or old
    new = styles.free_name(view, old if "(detached" in old else old + " (detached)")
    t = styles.table(doc)
    t["styles"][new] = rec
    changes = {}
    for i, f in targets:
        i = str(i)
        p = changes.get(i, meta.params(_obj(doc, i)))
        changes[i] = renamed(p, old, new, comp, f)
    commit(doc, lib, changes, "Mind Canvas: detach from style", table=t, rebuild=False)     # it looks the same
    return new


def reset(doc, lib, name):
    """Drop this model's changes to a library style."""
    t = styles.table(doc)
    if name not in t["styles"] or name not in lib.data.get(styles.SECTION, {}):
        raise EditError("'{}' has no changes in this model.".format(name))
    del t["styles"][name]
    ids = users(doc, name)
    return commit(doc, lib, dict((i, meta.params(_obj(doc, i))) for i in ids), "Mind Canvas: reset style", table=t)


def save_to_library(doc, lib, name):
    """Offer a style of this model in every model (library/finishes/zz_user_finishes.json)."""
    view = styles.library_of(doc, lib)
    rec = copy.deepcopy(styles.record(view, name))
    own = styles.table(doc)["profiles"]
    for p in styles.profiles_used(rec):
        if p in own:
            lib.save_entry("profiles", p, own[p])
    return lib.save_entry(styles.SECTION, name, rec)
