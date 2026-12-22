"""Live mode: rebuild an assembly when its driver curve is edited, delete its
parts when the driver is deleted. One Rhino command is followed in one undo step. An edit that can't be built is
taken back: the curve goes where it was (kept from the Replace event), and the command line says why. Deleting an assembly itself (clicking it selects all its parts:
they are one group; Delete) releases it (engine.release): its curve stays as a plain curve that
drives nothing. Deleting only some of its parts changes nothing (the next rebuild brings them
back).

Events only queue work; the rebuild happens on the next Idle so Rhino has
finished the user's command. Nothing is queued while Undo/Redo is running,
because undo restores the old parts itself.

Openings: editing or deleting an opening's line rebuilds its host; deleting a host deletes
its openings. Opening masses (mindcanvas/masses.py): a gumball edit of a mass re-derives its
openings (masses.sync); deleting a mass deletes its openings. Wall masses (mindcanvas/wallmasses.py):
a gumball edit re-derives the walls of the mass's group; deleting a wall mass deletes its wall,
deleting a mass-driven wall deletes its mass (masses.release). Joins: building an assembly
rebuilds the ones joined to it (engine.build); deleting one rebuilds the assemblies it was
joined to (user text mc.joined).
"""

import sys

import System

import scriptcontext
import Rhino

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


def enable():
    if is_on():
        return
    state = {"queue": [], "parts": set(), "before": {}, "busy": False, "handlers": None}

    def _meta():
        return sys.modules.get("mindcanvas.meta") or __import__("mindcanvas.meta", fromlist=["x"])

    def on_replace(sender, e):
        try:
            if state["busy"] or _undoing(e.Document):
                return
            new = e.NewRhinoObject
            if _meta().is_driver(new) or _meta().is_mass(new):
                sn = e.Document.RuntimeSerialNumber
                state["queue"].append((sn, e.ObjectId))
                old = e.OldRhinoObject
                if old is not None and _meta().is_driver(new):
                    state["before"].setdefault((sn, str(e.ObjectId)), (old.Geometry.Duplicate(), old.Attributes.Duplicate()))
        except Exception as ex:
            print("Mind Canvas live (replace): {}".format(ex))

    def on_delete(sender, e):
        try:
            # a deleted object may no longer report its document
            doc = e.TheObject.Document or Rhino.RhinoDoc.ActiveDoc
            if state["busy"] or _undoing(doc):
                return
            if _meta().is_mass(e.TheObject):
                # a deleted mass takes its openings along (a Replace: Idle syncs it instead)
                state["queue"].append((doc.RuntimeSerialNumber, e.ObjectId))
            elif _meta().is_driver(e.TheObject):
                # a Replace also fires Delete for the old object; Idle sorts it out
                sn = doc.RuntimeSerialNumber
                state["queue"].append((sn, e.ObjectId))
                host = e.TheObject.Attributes.GetUserString("mc.host")
                if host:   # an opening: its host rebuilds without it
                    state["queue"].append((sn, System.Guid(host)))
                joined = e.TheObject.Attributes.GetUserString("mc.joined")
                for pid in (joined or "").split(","):
                    if pid:   # walls / floors / roofs joined to it rebuild without it
                        state["queue"].append((sn, System.Guid(pid)))
            elif _meta().is_part(e.TheObject):
                # the user deleted the assembly (or a rebuild replaced its parts: Idle checks)
                did = e.TheObject.Attributes.GetUserString(_meta().DRIVER)
                if did:
                    state["parts"].add((doc.RuntimeSerialNumber, did))
        except Exception as ex:
            print("Mind Canvas live (delete): {}".format(ex))

    def on_idle(sender, e):
        if (state["queue"] or state.get("parts")) and not state["busy"]:
            _mod().follow(state)

    state["handlers"] = (on_replace, on_delete, on_idle)
    Rhino.RhinoDoc.ReplaceRhinoObject += on_replace
    Rhino.RhinoDoc.DeleteRhinoObject += on_delete
    Rhino.RhinoApp.Idle += on_idle
    scriptcontext.sticky[STICKY_KEY] = state


# -- following what the user did -----------------------------------------------------------------------------
def follow(state):
    """Everything the events queued since the last Idle: one undo record for each model."""
    state["busy"] = True
    try:
        items, state["queue"] = state["queue"], []
        gone, state["parts"] = state.get("parts") or set(), set()
        before, state["before"] = state.get("before") or {}, {}
        for sn in dict.fromkeys([sn for sn, _ in items] + [sn for sn, _ in sorted(gone)]):
            doc = Rhino.RhinoDoc.FromRuntimeSerialNumber(sn)
            if doc is None:
                continue
            ids = list(dict.fromkeys(i for n, i in items if n == sn))
            job = Follow(doc, dict((k[1], v) for k, v in before.items() if k[0] == sn))
            deleted = [i for n, i in sorted(gone) if n == sn and job.is_deleted(i)]
            if not ids and not deleted:
                continue
            undo = doc.BeginUndoRecord("Mind Canvas update")
            try:
                job.run(deleted, ids)
            finally:
                doc.EndUndoRecord(undo)
            doc.Views.Redraw()
    finally:
        state["busy"] = False


class Follow(object):
    """One model's changes. before: {id: (geometry, attributes)} of the drivers that were edited."""

    def __init__(self, doc, before):
        self.doc, self.before = doc, before
        self.seen = set()                   # ids that are up to date
        self.dress = False                  # a mass changed or something was deleted: dressed stories

    def find(self, i):
        try:
            o = self.doc.Objects.FindId(i if isinstance(i, System.Guid) else System.Guid(str(i)))
        except Exception:
            return None
        return None if o is None or o.IsDeleted else o

    def built(self, results):
        for r in results:
            self.seen.add(str(r.driver_id))
            for j in r.joined:
                self.seen.add(str(j.driver_id))

    def run(self, gone, ids):
        from . import dress, meta, selection
        self.ids = ids
        picked = [i for i in ids for o in [self.find(i)] if o is not None and meta.is_driver(o) and o.IsSelected(False)]
        self.guard("The windows and doors could not be read", self.sync_openings, ids)
        for i in gone:
            self.guard("Deleting it failed", self.deleted_parts, i)
        for i in ids:
            if str(i) not in self.seen:
                self.seen.add(str(i))
                self.guard("Live update failed", self.changed, i)
        if picked:                          # their parts are new: the click stays on them
            selection.select(self.doc, picked, add=True)
        if self.dress:
            dr = self.guard("The floors between stacked solids could not be updated", dress.sync_if_dressed, self.doc)
            for w in dr.warnings if dr else []:
                print("Mind Canvas: " + w)

    @staticmethod
    def guard(what, fn, *args):
        try:
            return fn(*args)
        except Exception as ex:
            Rhino.RhinoApp.WriteLine("Mind Canvas: {}: {}".format(what, ex))
            return None

    def sync_openings(self, ids):
        """All the windows that moved know their new place before the first wall is built, so two that swap places
        don't get in each other's way."""
        from . import engine, kinds, meta
        for i in ids:
            o = self.find(i)
            if o is not None and meta.is_driver(o) and engine.hosted_kind(o):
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
        print("Mind Canvas: {} deleted; its {} stays and drives nothing.".format(
            kind, "solid" if kept is not None and not isinstance(kept.Geometry, Rhino.Geometry.Curve) else "curve"))

    def changed(self, i):
        from . import engine, masses, meta
        o = self.find(i)
        if o is None:                               # deleted
            self.dress = True
            engine.delete_parts(self.doc, i)
            engine.delete_openings(self.doc, i)     # a deleted wall takes its openings along
            self.built(masses.release(self.doc, i)) # a deleted mass takes its openings / wall along
        elif meta.is_mass(o):
            self.dress = True
            sr = masses.sync(self.doc, o)
            self.built(sr.results)
            for w in sr.warnings + [w for r in sr.results for w in r.warnings]:
                print("Mind Canvas: " + w)
        elif meta.is_driver(o):
            self.rebuild(o)

    def rebuild(self, o):
        from . import engine, wallnet
        try:
            r = engine.build(self.doc, o.Id)
            if r.lost and engine.hosted_kind(o):
                raise ValueError(engine.NO_ROOM)
        except Exception as ex:
            r = self.put_back(o, ex)
        self.built([r])                             # an opening built its host
        for w in r.warnings:
            print("Mind Canvas: " + w)
        if o.Attributes.GetUserString("mc.locks"):  # walls locked to this one follow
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
        r = engine.build(self.doc, o.Id)
        Rhino.RhinoApp.WriteLine("Mind Canvas: {} went back to where it was. {}.".format(
            meta.get(o, meta.ASSEMBLY) or "It", str(why).rstrip(". ")))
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
    on_replace, on_delete, on_idle = state["handlers"]
    Rhino.RhinoDoc.ReplaceRhinoObject -= on_replace
    Rhino.RhinoDoc.DeleteRhinoObject -= on_delete
    Rhino.RhinoApp.Idle -= on_idle
    del scriptcontext.sticky[STICKY_KEY]


def toggle():
    if is_on():
        disable()
    else:
        enable()
    return is_on()
