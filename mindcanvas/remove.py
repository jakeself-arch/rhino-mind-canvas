"""Deleting assemblies completely: their line, parts, windows and doors, the solid that drives them. What was
joined to them rebuilds. (Rhino's own Delete on a selected assembly keeps its curve or solid: engine.release.)"""

import System

from . import engine, library, masses, meta, timing, wallmasses
from .openings import core


def _find(doc, i):
    try:
        o = doc.Objects.FindId(System.Guid(str(i)))
    except Exception:
        return None
    return o if o is not None and not o.IsDeleted and meta.is_driver(o) else None


def delete(doc, drivers, lib=None):
    """Returns (how many were deleted, sentences about anything that could not be rebuilt). One undo step."""
    lib = lib or library.get()
    going = set(str(d.Id) for d in drivers)
    after, spare_masses, notes, n = [], [], [], 0
    undo = doc.BeginUndoRecord("Mind Canvas: delete")
    try:
        with timing.span("delete", "{} assemblies".format(len(going))), engine._quiet():
            for i in [str(d.Id) for d in drivers]:
                d = _find(doc, i)
                if d is None:
                    continue                    # went with its wall
                if core.is_opening(d):
                    h, m = core.host_of(doc, d), meta.get(d, masses.MASS)
                    n += bool(doc.Objects.Delete(d, True))
                    if m:
                        spare_masses.append(m)
                    if h is not None and str(h.Id) not in going:
                        after.append(str(h.Id))
                    continue
                kind, driven = meta.get(d, meta.TYPE, "wall"), wallmasses.mass_of(doc, d) is not None
                after += [x for x in sorted(meta.joined_ids(d)) if x not in going]
                engine.delete_openings(doc, d.Id)
                engine.delete_parts(doc, d.Id)
                g = doc.Groups.FindName(engine._group_name(kind, d.Id))
                if g is not None and not g.IsDeleted:
                    doc.Groups.Delete(g.Index)
                n += bool(doc.Objects.Delete(d, True))
                if driven:
                    wallmasses.release(doc, d.Id, lib)          # its solid goes too, the solids beside it follow
            if spare_masses:
                masses.delete_unused(doc, spare_masses)
            todo = [o for o in (_find(doc, i) for i in dict.fromkeys(after)) if o is not None and not engine.hosted_kind(o)]
            try:
                engine.build_many(doc, todo, lib)
            except Exception:
                for o in todo:                                  # one of them can't: the others still do
                    try:
                        engine.build(doc, o.Id, lib, joined=False)
                    except Exception as ex:
                        notes.append("{} beside it could not be rebuilt: {}".format(meta.get(o, meta.ASSEMBLY), ex))
            from . import dress
            try:
                dress.sync_if_dressed(doc)
            except Exception as ex:
                notes.append("The floors between stacked solids could not be updated: {}".format(ex))
    finally:
        if undo:
            doc.EndUndoRecord(undo)
    return n, notes
