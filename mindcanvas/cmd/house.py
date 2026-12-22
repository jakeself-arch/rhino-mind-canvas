"""MCHouse (HS): make a file ready for a house: levels, layers, dimension styles, named views, starting styles.

HS, Enter is all it takes. It works in a new file and in one you already work in, it runs MCSetup first, and one Undo
takes it back. Run it again any time: what you made or changed yourself stays as it is. In the panel:
    Stories         1 to 3
    Ceilings        a height for every level (buttons for the usual ones), and one for each level
    Floor           the floor between the stories: open web trusses first, then the others
    Grade           the ground, from the first floor
                    Wall heights, levels and plans follow all four.
    Sheets          a cover, plans and elevations on layouts, made by the drawing set tools (MCSheets). On in a new file;
                    in a file you already work in only when you turn it on
    KeepHeights     use these heights for the next houses too (zz_user_house.json)
    Restore         bring back views, layers or styles of the starter that you deleted
    SaveTemplate    save the empty file as Rhino's template "Rhino Mind House"
Every starting value is in library/house.json. Guide: docs/HOUSE.md."""

import Rhino

from .. import ask, library
from ..house import apply, ledger, sheets, spec, views
from . import setup, ui

RI = ask
WORDS = {"linetype": "linetypes", "layer": "layers", "cplane": "levels", "dimension": "dimension styles", "view": "views"}


def _height(text):
    """A typed height, for the box in the panel: it shows why one can't be used."""
    try:
        return spec.typed(text)
    except spec.SpecError as ex:
        raise ValueError(str(ex))


def _heights(s):
    return ", ".join("{} {}{}".format(
        l["name"], spec.show(l["z"]), " (ceiling {}, walls {})".format(spec.show(l["ceiling"]), spec.show(l["wall"])) if l["wall"] else "")
        for l in s.levels)


def _all_ceilings(cfg, lib, choices, v):
    """One height for every level; levels set on their own follow too."""
    if v is not None:
        _try(cfg, lib, choices, ceiling=v, ceilings={})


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
    if choices.get("ceiling"):
        levels["ceiling"] = spec.show(choices["ceiling"])
    if choices.get("ceilings"):
        levels["ceilings"] = dict((k, spec.show(v)) for k, v in choices["ceilings"].items())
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
        ui.say("Dimensions in this file don't follow the drawing scale. Turn on model space scaling in "
               "Document Properties > Annotation Styles to use the new dimension styles.")
    for p in rep.problems:
        ui.say("  " + p)
    ui.say("Heights: {}.".format(_heights(rep.spec)))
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
        if ask.pick("Replace the template Rhino Mind House you saved before", ["Replace it", "Keep it"]) != 0:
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
    _sheets(doc, cfg, choices.get("sheets"), rep)
    doc.Views.Redraw()


def _sheets(doc, cfg, on, rep):
    """New sheets for a new house, and when the levels changed. on: True / False as picked, None = as fits the file."""
    if on is False or sheets.tools() is None:
        return
    have = bool(sheets.drawings(doc))
    moved = any(k.startswith("cplane:") for k in rep[ledger.ADD] + rep[ledger.UPDATE] + rep.removed)
    if have and not moved or not have and not (on or rep.fresh):
        return
    try:
        new, notes, empty = sheets.make(doc, cfg, _progress)
    except Exception as ex:
        ui.say("The sheets could not be made: {}. Everything else is in place; SH tries the sheets again.".format(ex))
        return
    if new:
        ui.say("Sheets: {}.".format(", ".join(new)))
    for n in notes:
        ui.say("  " + n)
    if empty:
        ui.say("The sheets are empty until there are walls. SH then fills them and adds the sections.")


def _progress(n, total, title):
    Rhino.RhinoApp.SetCommandPrompt("Drawing {} of {}: {}".format(n + 1, total, title))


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
    usual = [spec.inches(v, "Ceiling height") for v in cfg["levels"].get("ceiling_choices") or []]
    trusses = spec.trusses(lib)
    has_sheets, usual_sheets = sheets.tools() is not None, None
    if has_sheets:
        usual_sheets = apply.get_ledger(doc).new and apply.is_empty(doc) or bool(sheets.drawings(doc))
    while True:
        s = spec.make(cfg, lib, choices)
        go = RI.Custom.GetOption()
        go.SetCommandPrompt("House starter: set it up here, then Enter")
        go.AcceptNothing(True)
        go.EnterText("Set up this file")
        go.Note(_heights(s))
        floors, floor = [l for l in s.levels if l["wall"]], choices.get("floor") or cfg["current_styles"]["floor"]
        i_stories = ui.add_option_list(go, "Stories", counts, len(floors) - 1)
        now = [round(l["ceiling"], 4) for l in floors]
        i_ceil = ui.add_option_text(go, "Ceilings", spec.show(now[0]) if len(set(now)) == 1 else "", check=_height,
                                    label="Ceiling height" if len(floors) == 1 else "Every ceiling")
        go.Varies(i_ceil, len(set(now)) > 1)
        i_quick = [go.AddOption("Ceiling{}".format(k + 1), label=spec.show(v) + " ceilings") for k, v in enumerate(usual)]
        i_one = [ui.add_option_text(go, "CeilingLevel{}".format(k + 1), spec.show(l["ceiling"]), check=_height, label="Ceiling, level {}".format(k + 1))
                 for k, l in enumerate(floors)] if len(floors) > 1 else []
        styles = [t[1] for t in trusses] + [n for n in spec.framed_floors(lib) if n not in [t[1] for t in trusses]]
        if floor not in styles:
            styles.append(floor)
        i_floor = ui.add_option_style(go, lib, "floor", floor, "FloorTruss", label="Floor between the stories", names=styles)
        i_grade = ui.add_option_text(go, "Grade", spec.show(s.levels[0]["z"] - s.levels[1]["z"]), check=_height, label="Ground level", tip="The first floor is at 0, so ground below it is a minus")
        i_sheets = ui.add_option_toggle(go, "Sheets", RI.Custom.OptionToggle(bool(choices.get("sheets", usual_sheets)), "No", "Yes"),
                                        label="Make the sheets too") if has_sheets else -1
        i_keep = go.AddOption("KeepHeights", label="Use these from now on")
        i_restore, i_template = go.AddOption("Restore", label="Bring back deleted"), go.AddOption("SaveTemplate", label="Save as template")
        res = go.Get()
        if res == RI.GetResult.Nothing:
            _apply(doc, lib, cfg, choices)
            return ui.Result.Success
        if res != RI.GetResult.Option:
            return ui.Result.Cancel
        i = go.OptionIndex()
        if i == i_stories:
            _try(cfg, lib, choices, stories=go.Option().CurrentListOptionIndex + 1)
        elif i == i_ceil:
            _all_ceilings(cfg, lib, choices, spec.typed(ui.option_text(go)))
        elif i in i_quick:
            _all_ceilings(cfg, lib, choices, usual[i_quick.index(i)])
        elif i in i_one:
            v = spec.typed(ui.option_text(go))
            _try(cfg, lib, choices, ceilings=dict(choices.get("ceilings") or {}, **{str(i_one.index(i) + 1): v}))
        elif i == i_grade:
            _try(cfg, lib, choices, grade=spec.typed(ui.option_text(go)))
        elif i == i_floor:
            _try(cfg, lib, choices, floor=styles[go.Option().CurrentListOptionIndex])
        elif i == i_sheets:
            choices["sheets"] = bool(go.Value())
        elif i == i_keep:
            _keep(cfg, choices)
        elif i == i_restore:
            _apply(doc, lib, cfg, choices, restore=True)
            return ui.Result.Success
        elif i == i_template:
            _apply(doc, lib, cfg, choices)
            _save_template(doc)
            return ui.Result.Success
