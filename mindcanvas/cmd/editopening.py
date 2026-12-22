"""MCEditOpening: type, size, sill, swing, hinge and head course of windows and doors (select their line or any of their
parts), or Remove them. Each change in the panel shows at once."""

import scriptcontext

from .. import ask, engine, library, masses, meta, props
from ..openings import core
from . import liveedit, ui
from .opening import STICKY

RI = ask


def select_openings(doc, prompt):
    go = RI.Custom.GetObject()
    go.SetCommandPrompt(prompt)
    go.SubObjectSelect = False
    go.GroupSelect = False
    go.EnablePreSelect(True, True)

    def _ok(rh_obj, geom, ci):
        return core.opening_of(doc, rh_obj) is not None

    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(_ok))
    go.GetMultiple(1, 0)
    if go.CommandResult() != ui.Result.Success:
        return []
    out, seen = [], set()
    for i in range(go.ObjectCount):
        op = core.opening_of(doc, go.Object(i).Object())
        if op is not None and op.Id not in seen:
            seen.add(op.Id)
            out.append(op)
    doc.Objects.UnselectAll()
    return out


def remove(ops):
    doc, lib = ui.doc(), library.get()
    hosts = [core.host_of(doc, o) for o in ops]
    mass_ids = [meta.get(o, masses.MASS) for o in ops if meta.get(o, masses.MASS)]
    with engine._quiet():
        for o in ops:
            doc.Objects.Delete(o, True)
    masses.delete_unused(doc, mass_ids)   # a removed opening takes its mass along
    for h in dict((str(h.Id), h) for h in hosts if h is not None).values():
        ui.report(engine.build(doc, h.Id, lib), "Rebuilt wall:")
    doc.Views.Redraw()
    return "end"


def run():
    doc = ui.doc()
    ops = select_openings(doc, "Select windows or doors to edit")
    if not ops:
        return ui.Result.Cancel
    lib = library.get()
    doors = any(props.is_door(lib, o) for o in ops)
    snap = {"on": bool(scriptcontext.sticky.get(STICKY, {}).get("snap", True))}
    return liveedit.run(ops, [f for f in props.fields("opening") if doors or not f.doors_only],
                        [("Remove", "Remove", remove)], snap=snap)
