"""What Rhino's own commands did to assemblies: Move, Rotate, Mirror, Scale, Copy, Array, Paste. live.py calls this on Idle, when
the command is over.

A clicked wall is its parts and its path in one group, so all of them were moved or copied. What the plain objects can't tell is
worked out here:

    note(doc, e)                 BeforeTransformObjects -> Step: which assemblies, what transform, copied or not
    carry(doc, steps)            a path that stayed behind (its layer is locked or off) goes after its parts
    settle(doc, wall, xf)        a mirrored wall keeps its outside outside, its doors swap hinges; a scaled one gets higher
    turn(doc, lib, op, xf, x)    the same for a door that was mirrored on its own
    Copies(doc, lib, added, steps).run()        copied paths become walls of their own, copied windows get a wall

Every driver keeps its own id in its user text (meta.SELF), so a copy is a driver that carries another one's.
"""

import json

import Rhino
import System

from . import docutil, engine, grouping, meta, pathlines, selection, units, wallnet
from .openings import core

G = Rhino.Geometry
FLAT = 1e-6


def _find(doc, i):
    try:
        o = doc.Objects.FindId(i if isinstance(i, System.Guid) else System.Guid(str(i)))
    except Exception:
        return None
    return None if o is None or o.IsDeleted else o


class Step(object):
    """One transform. drivers: ids of the drivers in it. parts: {assembly id: how many of its own parts}."""

    def __init__(self, xf, copy):
        self.xf, self.copy = xf, copy
        self.drivers, self.parts = set(), {}


def left_behind(steps, st):
    """Assemblies whose parts are in a step and whose line is in none."""
    return [i for i in st.parts if not any(i in s.drivers for s in steps)]


def note(e):
    """A Step for the assemblies among the objects Rhino is about to transform, or None."""
    st = Step(e.Transform, bool(e.ObjectsWillBeCopied))
    for o in e.Objects or []:
        a = o.Attributes
        kind = a.GetUserString(meta.KIND)
        if kind == meta.DRIVER_KIND:
            st.drivers.add(str(o.Id))
        elif kind == meta.PART_KIND:
            i = a.GetUserString(grouping.OPENING_TEXT) or a.GetUserString(meta.DRIVER)
            if i:
                st.parts[i] = st.parts.get(i, 0) + 1
    return st if st.drivers or st.parts else None


# -- what a transform means ---------------------------------------------------------------------------------------
def mirrors(xf):
    """Seen from above, it turns left into right."""
    return xf.M00 * xf.M11 - xf.M01 * xf.M10 < 0


def lift(xf):
    """How much higher it makes things, when up stays up."""
    if max(abs(v) for v in (xf.M20, xf.M21, xf.M02, xf.M12)) > FLAT:
        return 1.0
    return abs(xf.M22) or 1.0


def _apply(geometry, xf):
    g = geometry.Duplicate()
    g.Transform(xf)
    return g


def _own(doc, i):
    d = _find(doc, i)
    if d is None or not meta.is_driver(d):
        return None, []
    return d, grouping.opening_parts(doc, d) if core.is_opening(d) else grouping.own_parts(doc, d.Id)


def carry(doc, steps):
    """All of an assembly's parts moved and its line didn't: the line goes too. Returns {id: (geometry, attributes) before}."""
    out = {}
    for st, left in [(s, left_behind(steps, s)) for s in steps if not s.copy]:
        for i in left:
            d, parts = _own(doc, i)
            if d is None or st.parts[i] < len(parts):
                continue                        # a few parts only: the next rebuild puts them back
            out.setdefault(i, (d.Geometry.Duplicate(), d.Attributes.Duplicate()))
            doc.Objects.Replace(d.Id, _apply(d.Geometry, st.xf))
            st.drivers.add(i)
    return out


def _write(doc, d, prm):
    meta.write_driver(doc, d, meta.get(d, meta.TYPE, "wall"), meta.get(d, meta.ASSEMBLY), prm)


def _swap(prm, key, a, b):
    prm[key] = b if str(prm.get(key, a)).lower() == a else a


def _is_door(lib, op):
    try:
        return core.type_def(lib, meta.get(op, meta.ASSEMBLY)).get("category") == "door"
    except KeyError:
        return False


def _door(lib, op):
    """A door's params with its hinge and swing written out."""
    prm = meta.params(op)
    t = core.merged_type(lib, meta.get(op, meta.ASSEMBLY), prm)
    prm.setdefault("hinge", t.get("hinge", "left"))
    prm.setdefault("swing", t.get("swing", "in"))
    return prm


def _mirrored_bays(doc, lib, d, prm, new):
    from .curtainwall import edit
    from .kinds import curtainwall
    try:
        return edit.mirrored(curtainwall.make_context(doc, lib, d, meta.get(d, meta.ASSEMBLY), prm), new)
    except (ValueError, KeyError):          # it can't be built: its rebuild says why and puts it back
        return new


def settle(doc, lib, d, xf):
    """A wall or curtain wall after a transform. Returns {door id: attributes before} of the doors it changed."""
    was = {}
    if meta.get(d, meta.TYPE, "wall") not in ("wall", "curtain_wall"):
        return was
    prm, new = meta.params(d), None
    if mirrors(xf) and not meta.get(d, "mc.mass"):
        if not d.Geometry.IsClosed:             # a closed one has its outside outside anyway
            new = dict(prm, flip=not prm.get("flip"))
            if meta.get(d, meta.TYPE) == "curtain_wall":
                new = _mirrored_bays(doc, lib, d, prm, new)
        for op in core.hosted(doc, d.Id):
            if _is_door(lib, op):
                was[str(op.Id)] = op.Attributes.Duplicate()
                q = _door(lib, op)
                _swap(q, "hinge", "left", "right")
                core.write(doc, op, meta.get(op, meta.ASSEMBLY), q, d.Id)
    k = lift(xf)
    if abs(k - 1.0) > 1e-6:
        h = units.parse_length(prm.get("height") or lib.assembly(meta.get(d, meta.ASSEMBLY)).get("default_height", "10'"))
        new = dict(new or prm, height=round(h * k, 4))
    if new is not None:
        _write(doc, d, new)
    return was


def turn(doc, lib, op, xf, line):
    """A door mirrored or turned around on its own, in its wall: line is where it was. Hinge and swing follow."""
    if not _is_door(lib, op):
        return
    v = line.PointAtEnd - line.PointAtStart
    x, y = v.X, v.Y
    along = x * (xf.M00 * x + xf.M01 * y) + y * (xf.M10 * x + xf.M11 * y)
    across = -y * (-xf.M00 * y + xf.M01 * x) + x * (-xf.M10 * y + xf.M11 * x)
    if along >= 0 and across >= 0:
        return
    prm = _door(lib, op)
    if along < 0:
        _swap(prm, "hinge", "left", "right")
    if across < 0:
        _swap(prm, "swing", "in", "out")
    core.write(doc, op, meta.get(op, meta.ASSEMBLY), prm, meta.get(op, core.HOST))


# -- windows that ended up on another wall ------------------------------------------------------------------------------
def wall_at(doc, lib, p, z, keep=None):
    """The wall whose body a point of the plan is in. keep: this wall wins when it is one of them."""
    s = units.inch_scale(doc)
    q, best = (p.X / s, p.Y / s), None
    for w in wallnet.net(doc, lib):
        if not w.z0 - 1.0 <= z / s <= w.z1 + 1.0:
            continue
        for r in w.runs():
            off = r.off(q)
            if r.lo - 3.0 <= off <= r.hi + 3.0 and -1.0 <= r.along(q) <= r.L + 1.0:
                if w.id == str(keep):
                    return keep
                d = abs(off - 0.5 * (r.lo + r.hi))
                if best is None or d < best[0]:
                    best = (d, w.id)
    return System.Guid(best[1]) if best else None


def rehost(doc, lib, op):
    """A window's line lies in another wall now: it belongs to that one. Returns the wall it left, or None."""
    host = core.host_of(doc, op)
    if host is not None and meta.get(host, meta.TYPE) != "wall":
        return None                             # the door of a curtain wall stays in its grid
    c = op.Geometry
    p = c.PointAt(c.Domain.Mid)
    i = wall_at(doc, lib, p, p.Z, host.Id if host is not None else None)
    if i is None or host is not None and str(i) == str(host.Id):
        return None
    core.write(doc, op, meta.get(op, meta.ASSEMBLY), meta.params(op), i)
    return host


# -- copies ----------------------------------------------------------------------------------------------------------------
LINKS = ("mc.locks", meta.JOINED, "mc.mass", "mc.mass.line", "mc.mass.frame", meta.OPENINGS)


def is_copy(doc, o, source):
    """Is this added driver a copy? source: the id it carries."""
    if o is None or not meta.is_driver(o):
        return False
    if source == str(o.Id):
        return False
    # it is whole when its parts name it: an older version built it, which writes no id
    return not (grouping.opening_parts(doc, o) if core.is_opening(o) else meta.parts_of(doc, o.Id))


def adopt(doc, lib):
    """A model comes back from an older version, which doesn't know what a copied wall is: it left a line that carries another
    wall's id, and parts that name that wall. They become walls. Returns the Copies, or None when there are none."""
    ds = [(d, meta.get(d, meta.SELF)) for d in meta.all_drivers(doc)]
    if not any(s and is_copy(doc, d, s) for d, s in ds):
        return None
    added = [(d.Id, meta.DRIVER_KIND, s) for d, s in ds if s]
    for kind, key in ((meta.PART_KIND, None), (meta.MASS_KIND, "mc.wall")):
        for o in doc.Objects.FindByUserString(meta.KIND, kind, True) or []:
            a = o.Attributes
            added.append((o.Id, kind, a.GetUserString(key) if key else a.GetUserString(grouping.OPENING_TEXT) or a.GetUserString(meta.DRIVER)))
    return Copies(doc, lib, added, []).run()


class Copies(object):
    """added: [(id, "driver" | "part" | "mass", the id of what it was copied from)]."""

    def __init__(self, doc, lib, added, steps):
        self.doc, self.lib = doc, lib
        self.steps = [s for s in steps if s.copy]
        self.notes, self.results, self.made, self.picked = [], [], [], []
        self.driven = []                        # solids that drive a copy
        self.parts, self.hosts, self.lines, self.masses = {}, [], [], {}
        self.whole = set()                      # originals that are in `added` too: a file was read, not a copy made
        for i, what, source in added:
            o = _find(doc, i)
            if o is None or getattr(o.Attributes, "IsInstanceDefinitionObject", False):
                continue
            if what == meta.PART_KIND:
                self.parts.setdefault(source, []).append(o)
            elif what == meta.MASS_KIND:
                self.masses.setdefault(source, []).append(o)
            elif is_copy(doc, o, source):
                (self.lines if core.is_opening(o) else self.hosts).append((o, source or ""))
            elif meta.is_driver(o):
                self.whole.add(str(o.Id))
        if self.whole:
            self._only_copied()

    def _only_copied(self):
        """The original's own parts are among the parts as well. The copied ones are in the groups Rhino made for the copy."""
        groups = set(g for o, _ in self.hosts + self.lines for g in grouping.groups_in(o.Attributes))
        groups -= set(g for i in self.whole for g in grouping.groups_in(self.doc.Objects.FindId(System.Guid(i)).Attributes))
        for s, ps in self.parts.items():
            self.parts[s] = [p for p in ps if p.Attributes.GetUserString(meta.DRIVER) not in self.whole and s not in self.whole
                             or groups & set(grouping.groups_in(p.Attributes))]
        for s, ms in self.masses.items():       # a solid that still has its wall is no copy
            self.masses[s] = [m for m in ms if s not in self.whole]

    def run(self):
        self._strays()
        self._complete()
        if not self.hosts and not self.lines:
            return self
        picked = self._picked()
        old = set(s for _, s in self.hosts)
        given = {}
        for o, s in self.lines:                 # windows copied along with their wall
            given.setdefault(meta.get(o, core.HOST) or "", []).append(o)
        for o, source in self.hosts:
            self._new_wall(o, source, given.get(source, []))
        alone = [(o, s) for o, s in self.lines if (meta.get(o, core.HOST) or "") not in old]
        for o, s in self.lines:
            if (meta.get(o, core.HOST) or "") in old:
                self.doc.Objects.Delete(o, True)
        self._drop_parts(old | set(s for _, s in alone))
        selection.touch_model()
        self._build()
        for o, s in alone:
            self._window(o, s)
        self.made = [i for i in self.made if _find(self.doc, i) is not None]
        self.picked = [i for i in self.made if str(i) in picked]
        return self

    # -- finding them ---------------------------------------------------------------------------------------------------
    def _strays(self):
        """Lines nobody sees that were copied without their wall (SelCrv, Copy): not a copy of the wall."""
        for rows in (self.hosts, self.lines):
            for o, s in list(rows):
                if s and s not in self.whole and not self.parts.get(s) and pathlines.is_hidden(s):
                    self.doc.Objects.Delete(o, True)
                    rows.remove((o, s))

    def _complete(self):
        """All of a wall's parts were copied and its path was not (its layer is off or locked): the path is made here."""
        new = set(str(p.Id) for ps in self.parts.values() for p in ps)          # they still name the original
        for st in self.steps:
            for i in left_behind(self.steps, st):
                d, parts = _own(self.doc, i)
                if d is None or st.parts[i] < len([p for p in parts if str(p.Id) not in new]):
                    continue
                doc, g = self.doc, _apply(d.Geometry, st.xf)
                n = doc.Objects.FindId(docutil.in_model(doc, doc.Objects.AddCurve(g, d.Attributes.Duplicate())))
                (self.lines if core.is_opening(n) else self.hosts).append((n, i))

    def _picked(self):
        """Copies that Rhino left selected (Alt-drag does): they stay selected as walls."""
        return set(str(o.Id) for o, _ in self.hosts + self.lines if o.IsSelected(False))

    def _transform(self, source):
        for st in self.steps:
            if source in st.drivers or source in st.parts:
                return st.xf
        return None

    # -- making them ---------------------------------------------------------------------------------------------------------
    def _clean(self, o):
        """A copy starts on its own: no locks, no joints, no solid that drives it, out of the group Rhino made for the copies."""
        a = o.Attributes.Duplicate()
        for k in LINKS:
            a.DeleteUserString(k)
        a.SetUserString(meta.SELF, str(o.Id))
        a.RemoveFromAllGroups()
        self.doc.Objects.ModifyAttributes(o, a, True)
        return self.doc.Objects.FindId(o.Id)

    def _new_wall(self, o, source, lines):
        raw = o.Attributes.GetUserString(meta.OPENINGS)
        try:
            ops = json.loads(raw) if raw else []
        except ValueError:
            ops = []
        if raw is None and meta.get(o, meta.TYPE, "wall") in ("wall", "curtain_wall"):
            src = lines or (core.hosted(self.doc, source) if source else [])
            ops = [[meta.get(x, meta.ASSEMBLY), meta.params(x)] for x in src]
        o = self._clean(o)
        for name, prm in ops:
            prm = dict(prm)
            prm.pop("ro", None)
            try:
                core.create(self.doc, o, name, prm, None, self.lib)
            except Exception as ex:
                self.notes.append("{} could not be copied: {}".format(name, ex))
        xf = self._transform(source)
        if xf is not None:
            settle(self.doc, self.lib, self.doc.Objects.FindId(o.Id), xf)
        self.made.append(o.Id)
        for m in self.masses.get(source, [])[:1]:           # copied with its solid: the copy of the solid drives the copy
            self.masses[source].remove(m)
            self._link(m, o)

    def _link(self, mass, wall):
        from . import masses, wallmasses
        for x, k, v in ((mass, wallmasses.WALL, str(wall.Id)), (wall, masses.MASS, str(mass.Id))):
            x = self.doc.Objects.FindId(x.Id)
            a = x.Attributes.Duplicate()
            a.SetUserString(k, v)
            self.doc.Objects.ModifyAttributes(x, a, True)
        self.driven.append(mass.Id)

    def _drop_parts(self, sources):
        for s in sources:
            for p in self.parts.get(s, []):
                if _find(self.doc, p.Id) is not None:
                    self.doc.Objects.Delete(p, True)
        # the parts of windows that came along with their wall name the wall as their driver
        for s, ps in self.parts.items():
            for p in ps if s not in sources else []:
                if p.Attributes.GetUserString(meta.DRIVER) in sources and _find(self.doc, p.Id) is not None:
                    self.doc.Objects.Delete(p, True)

    def _build(self):
        ids = [i for i in self.made]
        if not ids:
            return
        find = self.doc.Objects.FindId
        done = set()
        if self.driven:
            from . import wallmasses
            sr = wallmasses.sync_many(self.doc, [find(i) for i in self.driven], self.lib)
            self.results += sr.results
            self.notes += sr.warnings
            done = set(str(r.driver_id) for r in sr.results)
        todo = [i for i in ids if str(i) not in done]
        try:
            self.results += engine.build_many(self.doc, [find(i) for i in todo], self.lib)
        except Exception:                       # one of them can't be built: the others can
            for i in todo:
                try:
                    self.results.append(engine.build(self.doc, i, self.lib))
                except Exception as ex:
                    engine.delete_parts(self.doc, i)
                    engine.delete_openings(self.doc, i)
                    self.doc.Objects.Delete(find(i), True)
                    self.notes.append("A copy could not be built, so it was left out. {}".format(ex))

    def _window(self, o, source):
        """A window or door copied on its own: it goes into the wall it was put in."""
        o = self._clean(o)
        rehost(self.doc, self.lib, o)
        o = self.doc.Objects.FindId(o.Id)
        host = core.host_of(self.doc, o)
        name = meta.get(o, meta.ASSEMBLY) or "The copy"
        if host is None:
            self.doc.Objects.Delete(o, True)
            self.notes.append("{} needs a wall to be in, so the copy was left out.".format(name))
            return
        prm = meta.params(o)
        if prm.pop("ro", None):
            core.write(self.doc, o, meta.get(o, meta.ASSEMBLY), prm, host.Id)
            o = self.doc.Objects.FindId(o.Id)
        core.sync_from_geometry(self.doc, o, host)
        r = engine.build(self.doc, host.Id, self.lib)
        if r.lost or str(o.Id) in r.skipped:
            self.doc.Objects.Delete(self.doc.Objects.FindId(o.Id), True)
            r = engine.build(self.doc, host.Id, self.lib)
            self.notes.append("{} was not copied. {}.".format(name, engine.NO_ROOM))
        else:
            self.made.append(o.Id)
        self.results.append(r)
