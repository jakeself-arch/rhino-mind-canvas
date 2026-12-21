"""MCLightBrick: make the brick of walls that are already in the model light, or separate again.
Enter = every brick wall. One undo step; a wall whose bricks can't be made keeps the ones it has."""

import time

import Rhino

from .. import brickswap, library, meta
from . import ui

RI = Rhino.Input
BUILDS = ["Light", "Separate"]


def _pick(doc):
    """(wall drivers or None for all, build), or None when cancelled."""
    build = 0
    go = RI.Custom.GetObject()
    go.SubObjectSelect = False
    go.GroupSelect = False
    go.EnablePreSelect(True, True)
    go.AcceptNothing(True)

    def ok(rh_obj, geom, ci):
        d = meta.driver_of(doc, rh_obj)
        return d is not None and meta.get(d, meta.TYPE) == "wall"

    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(ok))
    while True:
        go.SetCommandPrompt("Select brick walls (Enter for all)")
        go.ClearCommandOptions()
        i_build = ui.add_option_list(go, "Bricks", BUILDS, build)
        res = go.GetMultiple(1, 0)
        if res == RI.GetResult.Option:
            if go.OptionIndex() == i_build:
                build = go.Option().CurrentListOptionIndex
            go.EnablePreSelect(False, True)
            continue
        word = BUILDS[build].lower()
        if res == RI.GetResult.Nothing:
            return None, word
        if go.CommandResult() != ui.Result.Success:
            return None
        found = {}
        for i in range(go.ObjectCount):
            d = meta.driver_of(doc, go.Object(i).Object())
            if d is not None:
                found[str(d.Id)] = d
        doc.Objects.UnselectAll()
        return list(found.values()), word


def change(doc, lib, drivers, build):
    """Swap the bricks of drivers in one undo step -> [Swap]."""
    undo = doc.BeginUndoRecord("Mind Canvas: {} brick".format(build))     # 0 inside a command: its own is open
    drawing = doc.Views.RedrawEnabled
    doc.Views.RedrawEnabled = False
    try:
        return [brickswap.swap(doc, lib, d, build) for d in drivers]
    finally:
        doc.Views.RedrawEnabled = drawing
        if undo:
            doc.EndUndoRecord(undo)


def summary(results, build, seconds):
    done = [r for r in results if r.changed]
    if not done:
        return "No brick was changed."
    return "{} wall{}: {:,} brick objects are now {:,} ({:.1f} s). Undo brings the old ones back.".format(
        len(done), "" if len(done) == 1 else "s", sum(r.before for r in done), sum(r.after for r in done), seconds)


def run():
    doc = ui.doc()
    lib = library.get()
    picked = _pick(doc)
    if picked is None:
        return ui.Result.Cancel
    drivers, build = picked
    if drivers is None:
        drivers = brickswap.walls(doc, build)
        if not drivers:
            ui.say("Every brick wall in this model has {} bricks already.".format(build))
            return ui.Result.Success
    t0 = time.time()
    results = change(doc, lib, drivers, build)
    ui.say(summary(results, build, time.time() - t0))
    for r in results:
        if r.problem:
            ui.say("  One wall stays as it was: {}.".format(r.problem.rstrip(".")))
    doc.Views.Redraw()
    return ui.Result.Success
