"""Live mode: what the user does to an assembly with Rhino's own tools is followed, so it is whole again when the command is over.

A clicked wall, window or door is its parts and its line in one Rhino group, so Move, Copy, Mirror, the gumball, Paste and Delete
act on all of it. Then, as the command's undo record is about to close (within), or on the next Idle when Rhino doesn't tell:

    moved, turned, scaled     rebuilt there, with what is joined to it (moved.settle: mirrored and scaled walls)
    copied, pasted            becomes an assembly of its own (moved.Copies)
    deleted                   its parts, windows and doors go too; its neighbors close up
    can't be built like this  it goes back to where it was, and the command line says why

What follows a Rhino command goes into the command's own undo record, so one Ctrl+Z takes back both. Followed on Idle it is a record of
its own, tied to the user's (onestep.py). Deleting only some of an assembly's parts changes nothing (the next rebuild brings them
back). A run of cabinets, or a floor, roof or stair on a curved line, whose parts were all deleted leaves that line behind as a plain
curve (engine.release).

Events only queue work; the rebuild happens when Rhino has finished the user's command. Nothing is queued while
Undo / Redo is running, because undo restores the old parts itself.

Openings: editing or deleting an opening's line rebuilds its host. Opening masses (mindcanvas/masses.py): a gumball edit of a mass
re-derives its openings (masses.sync); deleting a mass deletes its openings. Wall masses (mindcanvas/wallmasses.py): a gumball edit
re-derives the walls of the mass's group; deleting a wall mass deletes its wall; deleting a mass-driven wall leaves the solid.
Joins: building an assembly rebuilds the ones joined to it (engine.build); deleting one rebuilds the assemblies it was joined to
(user text mc.joined).
"""

import sys

import System

import scriptcontext
import Rhino

INSIDE = True               # False: always on Idle, in an undo record of its own
STICKY_KEY = "mindcanvas.live"
MODULE = "mindcanvas.live"


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


def is_on():
    return STICKY_KEY in scriptcontext.sticky


def _state():
    return scriptcontext.sticky.get(STICKY_KEY)


def _undoing(doc):
    return doc is None or doc.UndoActive or getattr(doc, "RedoActive", False)


def _clear(state):
    state.update(queue=[], parts=set(), before={}, added=[], steps=[], lines={})


def _waiting(state):
    return any(state[k] for k in ("queue", "parts", "added", "steps"))


def enable():
    if is_on():
        return
    from . import onestep, pathlines
    state = {"busy": False, "handlers": None, "units": None, "again": []}
    _clear(state)
    guarded = lambda what: lambda sender, e: _mod().heard(what, e)
    replace, delete, idle = guarded("replace"), guarded("delete"), lambda sender, e: _mod().on_idle()
    add, before = guarded("add"), guarded("transform")
    ending = lambda sender, e: _mod().within(e)
    state["handlers"] = (replace, delete, idle, add, before, ending)
    D = Rhino.RhinoDoc
    D.ReplaceRhinoObject += replace
    D.DeleteRhinoObject += delete
    D.AddRhinoObject += add
    D.BeforeTransformObjects += before
    Rhino.RhinoApp.Idle += idle
    Rhino.Commands.Command.UndoRedo += ending
    scriptcontext.sticky[STICKY_KEY] = state
    onestep.enable()
    pathlines.enable()


# -- the events ------------------------------------------------------------------------------------------------
def heard(what, e):
    state = _state()
    if state is None or state["busy"]:
        return
    try:
        {"replace": _on_replace, "delete": _on_delete, "add": _on_add, "transform": _on_transform}[what](state, e)
    except Exception as ex:
        print("Mind Canvas live ({}): {}".format(what, ex))


def _on_replace(state, e):
    from . import meta
    if _undoing(e.Document):
        return
    new = e.NewRhinoObject
    if meta.is_driver(new) or meta.is_mass(new):
        sn = e.Document.RuntimeSerialNumber
        state["queue"].append((sn, e.ObjectId))
        old = e.OldRhinoObject
        if old is not None and meta.is_driver(new):
            state["before"].setdefault((sn, str(e.ObjectId)), (old.Geometry.Duplicate(), old.Attributes.Duplicate()))


def _on_delete(state, e):
    from . import meta
    o = e.TheObject
    doc = o.Document or Rhino.RhinoDoc.ActiveDoc        # a deleted object may no longer report its document
    if _undoing(doc):
        return
    sn = doc.RuntimeSerialNumber
    if meta.is_mass(o):
        # a deleted mass takes its openings along (a Replace: Idle syncs it instead)
        state["queue"].append((sn, e.ObjectId))
    elif meta.is_driver(o):
        # a Replace also fires Delete for the old object; Idle sorts it out
        state["queue"].append((sn, e.ObjectId))
        text = o.Attributes.GetUserString
        # what rebuilds without it: the host of a window, the walls / floors / roofs joined to a wall
        near = [i for i in (text("mc.host") or "").split(",") + (text(meta.JOINED) or "").split(",") if i]
        state["lines"][(sn, str(e.ObjectId))] = (o.RuntimeSerialNumber, near, bool(text("mc.mass") and not text("mc.host")))
    elif meta.is_part(o):
        # the user deleted the assembly (or a rebuild replaced its parts: Idle checks)
        did = o.Attributes.GetUserString(meta.DRIVER)
        if did:
            state["parts"].add((sn, did))


def _on_add(state, e):
    from . import grouping, meta
    o = e.TheObject
    a = o.Attributes
    kind = a.GetUserString(meta.KIND)
    if not kind:
        return
    doc = o.Document or Rhino.RhinoDoc.ActiveDoc
    if _undoing(doc):
        return
    if kind == meta.PART_KIND:
        source = a.GetUserString(grouping.OPENING_TEXT) or a.GetUserString(meta.DRIVER)
    else:
        source = a.GetUserString(meta.SELF if kind == meta.DRIVER_KIND else "mc.wall")
    state["added"].append((doc.RuntimeSerialNumber, e.ObjectId, kind, source))


def _on_transform(state, e):
    from . import moved
    doc = Rhino.RhinoDoc.ActiveDoc
    if _undoing(doc):
        return
    st = moved.note(e)
    if st is not None:
        state["steps"].append((doc.RuntimeSerialNumber, st))


def within(e):
    """The undo record of what the user just did is about to close (Rhino 8): what follows from it belongs in there."""
    state = _state()
    if state is None or state["busy"] or not INSIDE or not getattr(e, "IsBeforeEndRecording", False) or not _waiting(state):
        return
    doc = Rhino.RhinoDoc.ActiveDoc
    if _undoing(doc) or not getattr(doc, "CurrentUndoRecordSerialNumber", 0):
        return                              # Idle does it
    from . import selection
    try:
        selection.touch_model()             # what was read before the command is old, whoever hears of its end first
        _checked_units(state, doc)
        state["again"] = follow(state)
    except Exception as ex:
        print("Mind Canvas live: {}".format(ex))


def _checked_units(state, doc):
    now = None if doc is None else (doc.RuntimeSerialNumber, str(doc.ModelUnitSystem))
    if state["units"] is not None and now is not None and now[0] == state["units"][0] and now != state["units"]:
        state["steps"] = []                 # the model went to other units: everything was scaled, nothing got bigger
    return now


def _keep_picked(doc, ids):
    """Rhino sorts out the selection when its command is over, and the parts are new ones by then: they go with their line."""
    from . import meta, selection
    on = [d for i in ids for d in [doc.Objects.FindId(i)]
          if d is not None and not d.IsDeleted and meta.is_driver(d) and d.IsSelected(False)]
    if on:
        selection.select(doc, [d.Id for d in on], add=True)


def on_idle():
    state = _state()
    if state is not None and not state["busy"]:
        doc = Rhino.RhinoDoc.ActiveDoc
        now = _checked_units(state, doc)
        if _waiting(state):
            follow(state)
        state["units"] = now
        again, state["again"] = state.get("again"), []
        if again and doc is not None:
            _keep_picked(doc, again)


# -- following what the user did -----------------------------------------------------------------------------
def follow(state):
    """Everything the events queued: in the undo record that is open, or one record for each model. Returns the ids that stay selected."""
    from . import onestep
    was, picked = dict(state), []
    _clear(state)
    pair = onestep.user_step()
    state["busy"] = True
    try:
        sns = [r[0] for k in ("queue", "added", "steps") for r in was[k]] + [sn for sn, _ in sorted(was["parts"])]
        for sn in dict.fromkeys(sns):
            doc = Rhino.RhinoDoc.FromRuntimeSerialNumber(sn)
            if doc is None:
                continue
            job = Follow(doc, dict((k[1], v) for k, v in was["before"].items() if k[0] == sn))
            job.lines = dict((i, v) for (n, i), v in was["lines"].items() if n == sn)
            job.steps = [s for n, s in was["steps"] if n == sn]
            job.ids = list(dict.fromkeys(i for n, i in was["queue"] if n == sn))
            job.gone = [i for n, i in sorted(was["parts"]) if n == sn and job.is_deleted(i)]
            job.added = job.copied([r[1:] for r in was["added"] if r[0] == sn])
            if not job.anything():
                continue
            undo = doc.BeginUndoRecord("Mind Canvas update")
            try:
                if undo and pair:
                    onestep.tie(doc)
                job.run()
            finally:
                if undo:
                    doc.EndUndoRecord(undo)
            picked += job.picked
            doc.Views.Redraw()
    finally:
        state["busy"] = False
    return picked


class Follow(object):
    """One model's changes. before: {id: (geometry, attributes)} of the drivers that were edited."""

    def __init__(self, doc, before):
        self.doc, self.before = doc, before
        self.ids, self.gone, self.added, self.steps = [], [], [], []
        self.lines = {}                     # deleted lines: id -> (serial number, ids of what is next to it, a solid drives it)
        self.seen = set()                   # ids that are up to date
        self.lost = set()                   # windows that found no room
        self.also = {}                      # wall id -> {id of a door changed with it: attributes before}
        self.picked = []                    # ids that stay selected
        self.dress = False                  # a mass changed or something was deleted: dressed stories

    def find(self, i):
        try:
            o = self.doc.Objects.FindId(i if isinstance(i, System.Guid) else System.Guid(str(i)))
        except Exception:
            return None
        return None if o is None or o.IsDeleted else o

    def copied(self, added):
        """The added objects when there is a copy of an assembly among them. (Opening a file adds everything there is.)"""
        from . import meta, moved
        if added and any(s.copy for s in self.steps):
            return added
        return added if any(k == meta.DRIVER_KIND and moved.is_copy(self.doc, self.find(i), s) for i, k, s in added) else []

    def anything(self):
        from . import moved
        return bool(self.ids or self.gone or self.added or any(not s.copy and moved.left_behind(self.steps, s) for s in self.steps))

    def built(self, results):
        for r in results:
            self.seen.add(str(r.driver_id))
            self.lost |= set(r.lost)
            for j in r.joined:
                self.seen.add(str(j.driver_id))

    @staticmethod
    def tell(lines):
        for w in lines:
            print("Mind Canvas: " + w)

    def run(self):
        from . import dress, library, meta, moved, selection
        self.lib = library.get()
        self.guard("A wall's line could not be put back", self.strays)
        carried = self.guard("A wall could not follow its parts", moved.carry, self.doc, self.steps) or {}
        for i, was in carried.items():
            self.before.setdefault(i, was)
            self.ids.append(System.Guid(i))
        picked = [i for i in self.ids for o in [self.find(i)] if o is not None and meta.is_driver(o) and o.IsSelected(False)]
        picked += [System.Guid(i) for i in carried if System.Guid(i) not in picked]
        self.guard("A mirrored or scaled wall could not be read", self.settle)
        self.guard("The windows and doors could not be read", self.sync_openings)
        for i in self.gone:
            self.guard("Deleting it failed", self.deleted_parts, i)
        self.guard("Live update failed", self.walls_together)
        for i in self.ids:
            if str(i) not in self.seen:
                self.seen.add(str(i))
                self.guard("Live update failed", self.changed, i)
        self.guard("A locked distance could not be read", self.hold)
        if self.added:
            c = moved.Copies(self.doc, self.lib, self.added, self.steps)
            self.guard("The copy could not be made", c.run)
            self.built(c.results)
            self.tell(w for r in c.results for w in r.warnings)
            for w in c.notes:
                Rhino.RhinoApp.WriteLine("Mind Canvas: " + w)
            picked += c.picked
        self.picked = picked
        if picked:                          # their parts are new: the click stays on them
            selection.select(self.doc, picked, add=True)
        if self.dress:
            dr = self.guard("The floors between stacked solids could not be updated", dress.sync_if_dressed, self.doc)
            self.tell(dr.warnings if dr else [])

    @staticmethod
    def guard(what, fn, *args):
        try:
            return fn(*args)
        except Exception as ex:
            Rhino.RhinoApp.WriteLine("Mind Canvas: {}: {}".format(what, ex))
            return None

    def strays(self):
        """SelCrv and the like pick the lines nobody sees, without their walls. What happens to those next (Delete, Move) was not
        meant for the walls: the line goes back and nothing else changes."""
        from . import grouping, pathlines
        stray = set(i for s in self.steps if not s.copy for i in s.drivers) - set(i for s in self.steps for i in s.parts)
        for i in list(self.ids):
            k = str(i)
            o = self.find(i)
            if o is None and k in self.lines:
                if not (pathlines.is_hidden(k) and grouping.left_of(self.doc, k) and self.doc.Objects.Undelete(self.lines[k][0])):
                    self.ids += [System.Guid(n) for n in self.lines[k][1] if System.Guid(n) not in self.ids]
                    continue
            elif o is not None and k in stray and k in self.before and pathlines.is_hidden(k):
                self.doc.Objects.Replace(o.Id, self.before[k][0])
            else:
                continue
            self.ids.remove(i)

    def settle(self):
        """Mirrored and scaled walls get the settings that go with it; so does a door turned around in its wall."""
        from . import meta, moved
        from .openings import core
        for st in self.steps:
            if st.copy:
                continue
            for i in sorted(st.drivers):
                o = self.find(i)
                if o is None or not meta.is_driver(o):
                    continue
                if not core.is_opening(o):
                    was = moved.settle(self.doc, self.lib, o, st.xf)
                    if was:
                        self.also.setdefault(i, was)
                elif i in self.before and (meta.get(o, core.HOST) or "") not in st.drivers:
                    moved.turn(self.doc, self.lib, o, st.xf, self.before[i][0])

    def sync_openings(self):
        """All the windows that moved know their new place before the first wall is built, so two that swap places
        don't get in each other's way. One that was put into another wall belongs to that one."""
        from . import engine, kinds, meta, moved, selection
        ops = [o for i in self.ids for o in [self.find(i)] if o is not None and meta.is_driver(o) and engine.hosted_kind(o)]
        if ops:
            selection.touch_model()         # the walls may have moved too
        for o in ops:
            left = moved.rehost(self.doc, self.lib, o)
            if left is not None:
                self.ids.append(left.Id)
                o = self.find(o.Id)
            kmod = kinds.get(meta.get(o, meta.TYPE))
            host = kmod.host_of(self.doc, o)
            if host is not None:
                kmod.sync(self.doc, o, host)

    def is_deleted(self, i):
        """All its parts gone, the driver still there: the assembly itself was deleted. (A rebuild, or moving parts,
        also reports deleted parts, and there are new ones by now.)"""
        from . import engine, grouping, meta
        o = self.find(i)
        return o is not None and meta.is_driver(o) and not engine.hosted_kind(o) and not grouping.own_parts(self.doc, o.Id)

    def deleted_parts(self, i):
        from . import engine, meta
        o = self.find(i)
        kind = (meta.get(o, meta.TYPE) or "assembly").replace("_", " ")
        kept, rs = engine.release(self.doc, o.Id)
        self.seen.add(str(o.Id))
        self.built(rs)
        self.dress = True
        if kept is not None:
            print("Mind Canvas: {} deleted; its {} stays and drives nothing.".format(
                kind, "curve" if isinstance(kept.Geometry, Rhino.Geometry.Curve) else "solid"))

    def walls_together(self):
        """Several walls that were moved at once are built in one go: what is joined to two of them is built once."""
        from . import engine, meta
        ds = [o for i in self.ids if str(i) not in self.seen for o in [self.find(i)]
              if o is not None and meta.is_driver(o) and not engine.hosted_kind(o)]
        if len(ds) < 2:
            return
        try:
            rs = engine.build_many(self.doc, ds, self.lib)
        except Exception:                           # one of them can't be: one by one, so that one goes back
            return
        self.built(rs)
        self.tell(w for r in rs for w in r.warnings)

    def changed(self, i):
        from . import engine, masses, meta, wallmasses
        from .openings import core
        o = self.find(i)
        if o is None:                               # deleted
            self.dress = True
            engine.delete_parts(self.doc, i)
            engine.delete_openings(self.doc, i)     # a deleted wall takes its openings along
            if self.lines.get(str(i), (0, 0, False))[2]:        # a wall made from a solid leaves the solid
                self.built(wallmasses.release(self.doc, i, keep=True))
            self.built(masses.release(self.doc, i)) # a deleted mass takes its openings / wall along
        elif meta.is_mass(o):
            self.dress = True
            sr = masses.sync(self.doc, o)
            self.built(sr.results)
            self.tell(sr.warnings + [w for r in sr.results for w in r.warnings])
        elif meta.is_driver(o):
            host = core.host_of(self.doc, o) if engine.hosted_kind(o) else None
            if host is None or str(host.Id) not in self.seen or str(o.Id) in self.lost:
                self.rebuild(o)                     # else its wall was built with it already

    def rebuild(self, o):
        from . import engine
        try:
            r = engine.build(self.doc, o.Id)
            if r.lost and engine.hosted_kind(o):
                raise ValueError(engine.NO_ROOM)
        except Exception as ex:
            r = self.put_back(o, ex)
        self.built([r])                             # an opening built its host
        self.tell(r.warnings)

    def hold(self):
        """Walls locked to one that moved follow."""
        from . import wallnet
        if any(o is not None and o.Attributes.GetUserString("mc.locks") for o in map(self.find, self.ids)):
            held, notes = wallnet.hold(self.doc, None, self.ids)
            self.built(held)
            for w in notes:
                Rhino.RhinoApp.WriteLine("Mind Canvas: " + w)

    def put_back(self, o, why):
        """It can't be built like this: the curve goes back and the assembly is rebuilt there."""
        from . import engine, meta
        was = self.before.get(str(o.Id))
        if was is None:
            raise why
        self.doc.Objects.Replace(o.Id, was[0])
        self.doc.Objects.ModifyAttributes(o.Id, was[1], True)
        for i, attrs in self.also.get(str(o.Id), {}).items():
            if self.find(i) is not None:
                self.doc.Objects.ModifyAttributes(self.find(i), attrs, True)
        r = engine.build(self.doc, o.Id)
        from .viewport import overlay
        overlay.say("{} went back to where it was. {}.".format(meta.get(o, meta.ASSEMBLY) or "It", str(why)[:1].upper() + str(why)[1:].rstrip(". ")), True)
        return r


class quiet(object):
    """Context manager: changes made inside (e.g. moving an opening's line during a host
    build) do not queue live rebuilds."""

    def __enter__(self):
        self.state = _state()
        if self.state is not None:
            self.prev = self.state["busy"]
            self.state["busy"] = True
        return self

    def __exit__(self, *exc):
        if self.state is not None:
            self.state["busy"] = self.prev
        return False


def disable():
    state = _state()
    if state is None:
        return
    from . import onestep, pathlines
    replace, delete, idle, add, before, ending = state["handlers"]
    D = Rhino.RhinoDoc
    D.ReplaceRhinoObject -= replace
    D.DeleteRhinoObject -= delete
    D.AddRhinoObject -= add
    D.BeforeTransformObjects -= before
    Rhino.RhinoApp.Idle -= idle
    Rhino.Commands.Command.UndoRedo -= ending
    onestep.disable()
    pathlines.disable()
    del scriptcontext.sticky[STICKY_KEY]


def toggle():
    if is_on():
        disable()
    else:
        enable()
    return is_on()
