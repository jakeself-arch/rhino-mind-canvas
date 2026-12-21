"""MCLightBrick: give walls from older models the light brick. Enter = every wall that still has the old one. One undo
step; a wall whose bricks can't be made keeps the ones it has."""

import time

import Rhino

from .. import brickswap, library, meta
from . import ui

RI = Rhino.Input


def _pick(doc):
    """Wall drivers, [] for all, or None when cancelled."""
    go = RI.Custom.GetObject()
    go.SetCommandPrompt("Select walls with the old brick (Enter for all)")
    go.SubObjectSelect = False
    go.GroupSelect = False
    go.EnablePreSelect(True, True)
    go.AcceptNothing(True)

    def ok(rh_obj, geom, ci):
        d = meta.driver_of(doc, rh_obj)
        return d is not None and meta.get(d, meta.TYPE) == "wall"

    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(ok))
    if go.GetMultiple(1, 0) == RI.GetResult.Nothing:
        return []
    if go.CommandResult() != ui.Result.Success:
        return None
    found = {}
    for i in range(go.ObjectCount):
        d = meta.driver_of(doc, go.Object(i).Object())
        if d is not None:
            found[str(d.Id)] = d
    doc.Objects.UnselectAll()
    return list(found.values())


def change(doc, lib, drivers):
    """Change the bricks of drivers in one undo step -> [Swap]."""
    undo = doc.BeginUndoRecord("Mind Canvas: light brick")     # 0 inside a command: its own is open
    drawing = doc.Views.RedrawEnabled
    doc.Views.RedrawEnabled = False
    try:
        return [brickswap.swap(doc, lib, d) for d in drivers]
    finally:
        doc.Views.RedrawEnabled = drawing
        if undo:
            doc.EndUndoRecord(undo)


def summary(results, seconds):
    done = [r for r in results if r.changed]
    if not done:
        return "No brick was changed."
    return "{} wall{}: {:,} brick objects are now {:,} ({:.1f} s). Undo brings the old ones back.".format(
        len(done), "" if len(done) == 1 else "s", sum(r.before for r in done), sum(r.after for r in done), seconds)


def run():
    doc = ui.doc()
    lib = library.get()
    drivers = _pick(doc)
    if drivers is None:
        return ui.Result.Cancel
    if not drivers:
        drivers = brickswap.walls(doc)
        if not drivers:
            ui.say("Every brick wall in this model is light already.")
            return ui.Result.Success
    t0 = time.time()
    results = change(doc, lib, drivers)
    ui.say(summary(results, time.time() - t0))
    for r in results:
        if r.problem:
            ui.say("  One wall stays as it was: {}.".format(r.problem.rstrip(".")))
    doc.Views.Redraw()
    return ui.Result.Success
