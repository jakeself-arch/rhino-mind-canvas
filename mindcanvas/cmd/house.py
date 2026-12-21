"""MCHouse (HS): make a file ready for a house: levels, layers, dimension styles, named views, starting styles.

HS, Enter is all it takes. It works in a new file and in one you already work in, it runs MCSetup first, and one Undo
takes it back. Run it again any time: what you made or changed yourself stays as it is. Options:
    Stories, WallHeight (of one level), Grade, UpperFloor     the heights of this file; the levels and plans follow
    KeepHeights     use these heights for the next houses too (zz_user_house.json)
    Restore         bring back views, layers or styles of the starter that you deleted
    SaveTemplate    save the empty file as Rhino's template "Rhino Mind House"
Every starting value is in library/house.json. Guide: docs/HOUSE.md."""

import Rhino

from .. import library
from ..house import apply, ledger, spec, views
from . import setup, ui

RI = Rhino.Input
WORDS = {"linetype": "linetypes", "layer": "layers", "cplane": "levels", "dimension": "dimension styles", "view": "views"}


def _ask(prompt, default, read):
    """A typed value ("" keeps the default), asked again until it can be read. None: Esc."""
    while True:
        gs = RI.Custom.GetString()
        gs.SetCommandPrompt(prompt)
        gs.SetDefaultString(default)
        gs.AcceptNothing(True)
        if gs.GetLiteralString() not in (RI.GetResult.String, RI.GetResult.Nothing):
            return None
        text = (gs.StringResult() or "").strip() or default
        try:
            return read(text)
        except spec.SpecError as ex:
            ui.say(str(ex))


def _heights(s):
    ui.say("Heights: " + ", ".join("{} {}{}".format(l["name"], spec.show(l["z"]), " (walls {})".format(spec.show(l["wall"])) if l["wall"] else "")
                                   for l in s.levels))


def _wall_height(cfg, lib, choices, s):
    floors = [l for l in s.levels if l["wall"]]
    n = 1
    if len(floors) > 1:
        gi = RI.Custom.GetOption()
        gi.SetCommandPrompt("Wall height of which level")
        idx = [gi.AddOption("Level{}".format(i + 1)) for i in range(len(floors))]
        if gi.Get() != RI.GetResult.Option:
            return
        n = idx.index(gi.OptionIndex()) + 1
    v = _ask("Wall height of level {}".format(n), spec.show(floors[n - 1]["wall"]), spec.typed)
    if v is not None:
        walls = dict(choices.get("walls") or {})
        walls[str(n)] = v
        _try(cfg, lib, choices, walls=walls)


def _try(cfg, lib, choices, **change):
    """Take a change only when the whole list still works with it."""
    new = dict(choices, **change)
    try:
        spec.make(cfg, lib, new)
    except spec.SpecError as ex:
        ui.say(str(ex))
        return
    choices.update(change)


def _keep(cfg, choices):
    levels = {}
    if choices.get("stories"):
        levels["stories"] = choices["stories"]
    if choices.get("walls"):
        levels["wall_heights"] = dict((k, spec.show(v)) for k, v in choices["walls"].items())
    if "grade" in choices:
        levels["grade"] = spec.show(choices["grade"])
    change = {"levels": levels} if levels else {}
    if choices.get("floor"):
        change["current_styles"] = {"floor": choices["floor"]}
    if not change:
        ui.say("This file uses the usual heights; there is nothing to keep.")
        return
    ui.say("The next houses start with these heights ({}).".format(spec.keep(change)))


def _counted(keys):
    out = []
    for sort, word in WORDS.items():
        n = len([k for k in keys if k.startswith(sort + ":")])
        if n:
            out.append("{} {}".format(n, word if n > 1 else word[:-1]))
    return ", ".join(out)


def _names(keys):
    return ", ".join(k.split(":", 1)[1] for k in keys)


def report(doc, rep):
    if rep[ledger.ADD]:
        ui.say("House starter: added {}.".format(_counted(rep[ledger.ADD])))
    if rep[ledger.UPDATE]:
        ui.say("Changed {}.".format(_names(rep[ledger.UPDATE])))
    if any(k.startswith("cplane:") for k in rep[ledger.UPDATE]) and not apply.is_empty(doc):
        ui.say("Walls, floors and roofs you already built stay where they are.")
    if rep.removed:
        ui.say("Took out {}.".format(_names(rep.removed)))
    if rep[ledger.YOURS]:
        ui.say("Left yours as they are: {}.".format(_names(rep[ledger.YOURS])))
    if rep[ledger.GONE]:
        ui.say("You deleted {}; Restore brings them back.".format(_names(rep[ledger.GONE])))
    if not (rep[ledger.ADD] or rep[ledger.UPDATE] or rep.removed):
        ui.say("House starter: everything is in place.")
    for name in rep.spec.missing:
        ui.say("The style {} isn't in the library, so it was not set.".format(name))
    if not rep.fresh and apply.scaling_off(doc):
        ui.say("Dimensions in this file don't follow the drawing scale. Turn on model space and layout space scaling in "
               "Document Properties > Annotation Styles to use the new dimension styles.")
    for p in rep.problems:
        ui.say("  " + p)
    _heights(rep.spec)
    ui.say("VW opens a plan, an elevation or a section.")


def _save_template(doc):
    if not apply.is_empty(doc):
        ui.say("Only an empty file can become the template. Start a new file, run HS and then SaveTemplate.")
        return
    path = apply.template_path()
    if path is None:
        ui.say("Rhino's template folder was not found. Use File > Save As Template instead.")
        return
    import os
    if os.path.exists(path):
        gi = RI.Custom.GetOption()
        gi.SetCommandPrompt("Replace the template Rhino Mind House you saved before")
        yes = gi.AddOption("Yes")
        gi.AddOption("No")
        if gi.Get() != RI.GetResult.Option or gi.OptionIndex() != yes:
            return
    if apply.save_template(doc, path):
        ui.say("Saved. File > New lists it as Rhino Mind House.")
    else:
        ui.say("Rhino could not save the template to {}.".format(path))


def _apply(doc, lib, cfg, choices, restore=False):
    before = apply.snapshot(doc)
    setup.run()
    rep = apply.run(doc, lib, cfg, choices, restore, before)
    if rep.fresh:
        views.next_walls(rep.spec.levels[1])        # you start on Level 1
    report(doc, rep)
    doc.Views.Redraw()


def run():
    doc, lib = ui.doc(), library.get()
    try:
        cfg = spec.config()
        choices = dict(apply.get_ledger(doc).choices)
        s = spec.make(cfg, lib, choices)
    except spec.SpecError as ex:
        ui.say("The house starter can't be used: {}".format(ex))
        return ui.Result.Failure
    counts = [str(n) for n in range(1, int(cfg["levels"].get("max_stories", 3)) + 1)]
    while True:
        s = spec.make(cfg, lib, choices)
        _heights(s)
        go = RI.Custom.GetOption()
        go.SetCommandPrompt("House starter (Enter to set up this file)")
        go.AcceptNothing(True)
        i_stories = ui.add_option_list(go, "Stories", counts, len([l for l in s.levels if l["wall"]]) - 1)
        i_wall, i_grade, i_floor = go.AddOption("WallHeight"), go.AddOption("Grade"), go.AddOption("UpperFloor")
        i_keep, i_restore, i_template = go.AddOption("KeepHeights"), go.AddOption("Restore"), go.AddOption("SaveTemplate")
        res = go.Get()
        if res == RI.GetResult.Nothing:
            _apply(doc, lib, cfg, choices)
            return ui.Result.Success
        if res != RI.GetResult.Option:
            return ui.Result.Cancel
        i = go.OptionIndex()
        if i == i_stories:
            _try(cfg, lib, choices, stories=go.Option().CurrentListOptionIndex + 1)
        elif i == i_wall:
            _wall_height(cfg, lib, choices, s)
        elif i == i_grade:
            v = _ask("Grade, from the first floor (below is minus)", spec.show(s.levels[0]["z"] - s.levels[1]["z"]), spec.typed)
            if v is not None:
                _try(cfg, lib, choices, grade=v)
        elif i == i_floor:
            floors = spec.framed_floors(lib)
            now = choices.get("floor") or cfg["current_styles"]["floor"]
            pick = ui.pick_from_list("House starter", "The floor between the stories (it sets the height of the next level)", floors, now)
            if pick:
                _try(cfg, lib, choices, floor=pick)
        elif i == i_keep:
            _keep(cfg, choices)
        elif i == i_restore:
            _apply(doc, lib, cfg, choices, restore=True)
            return ui.Result.Success
        elif i == i_template:
            _apply(doc, lib, cfg, choices)
            _save_template(doc)
            return ui.Result.Success
