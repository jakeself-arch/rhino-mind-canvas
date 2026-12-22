"""MCSheets: a set of sheets for the model, in one step: plans, elevations, sections and schedules on Rhino layouts,
at usual scales, with title blocks. Run again, it adds what is missing and leaves the rest alone."""

import Rhino
import scriptcontext

from ..sheets import layouts, numbering, refresh, setup, store, watch
from . import sheetui, ui

RI = Rhino.Input
STICKY = "mindcanvas.sheets.settings"
PARTS = [("Cover", "cover"), ("Plans", "plans"), ("Elevations", "elevations"), ("Sections", "sections"), ("Schedules", "schedules")]


def _size_option(name):
    return name.replace(" ", "_")


def run():
    doc = ui.doc()
    st = store.settings(doc)
    last = scriptcontext.sticky.get(STICKY, {})
    on = dict((k, RI.Custom.OptionToggle(last.get(k, True), "No", "Yes")) for _, k in PARTS)
    sizes = [s[0] for s in numbering.SIZES]
    styles = [n for n, _ in sheetui.NUMBERS]
    book = store.read(doc)
    again = False
    while True:
        go = RI.Custom.GetOption()
        go.AcceptNothing(True)
        n = len([p for p in book.pages if p.sheet.number])
        go.SetCommandPrompt("Press Enter to {} ({}, {})".format("add what is missing to the {} sheets".format(n) if n else "make the sheets",
                                                                st["size"], st["numbers"]))
        i_size = ui.add_option_list(go, "Size", [_size_option(s) for s in sizes], sizes.index(st["size"]) if st["size"] in sizes else 0)
        now = [v for _, v in sheetui.NUMBERS]
        i_num = ui.add_option_list(go, "Numbers", styles, now.index(st["numbers"]) if st["numbers"] in now else 0)
        for label, k in PARTS:
            ui.add_option_toggle(go, label, on[k])
        i_block = ui._idx(go.AddOption("TitleBlock"))
        i_proj = ui._idx(go.AddOption("Project"))
        i_all = ui._idx(go.AddOption("RemovedOnesToo", "Yes" if again else "No")) if n else -1
        res = go.Get()
        if res == RI.GetResult.Option:
            i = go.OptionIndex()
            if i == i_size:
                st = store.save_settings(doc, size=sizes[go.Option().CurrentListOptionIndex])
            elif i == i_num:
                st = store.save_settings(doc, numbers=now[go.Option().CurrentListOptionIndex])
            elif i == i_block:
                _title_block(doc, book)
                st = store.settings(doc)
            elif i == i_proj:
                _project(doc)
            elif i == i_all:
                again = not again
            continue
        if res != RI.GetResult.Nothing:
            return ui.Result.Cancel
        break
    scriptcontext.sticky[STICKY] = dict((k, o.CurrentValue) for k, o in on.items())
    parts = [k for _, k in PARTS if on[k].CurrentValue]
    made = setup.make(doc, parts, progress=sheetui.progress, again=again)
    watch.enable()
    if made.pages:
        ui.say("Made {}.".format(", ".join("{} {}".format(p.sheet.number, p.sheet.title) for p in made.pages)))
    elif not made.drawings and not made.report.back:
        ui.say("Nothing is missing in the set.")
    if not store.read(doc).entries:
        ui.say("There is nothing to draw yet: build some walls first.")
        return ui.Result.Nothing
    sheetui.tell(made.report)
    for m in made.notes:
        if m not in made.report.notes:
            ui.say("  " + m)
    if made.pages:
        sheetui.show_page(doc, made.pages[0].sheet.id)
    return ui.Result.Success


def _project(doc):
    """The fields of the title block, one after the other. They are Rhino's own Document User Text."""
    cur = store.project(doc)
    for key in store.PROJECT:
        v = sheetui.ask_text("{} (Enter keeps it)".format(key), cur[key])
        if v is None:
            return
        store.set_project(doc, key, v)
    doc.Views.Redraw()


def _title_block(doc, book):
    """His title block: a block in this model, a .3dm file, or the plain one."""
    go = RI.Custom.GetOption()
    go.SetCommandPrompt("Title block from")
    a = [ui._idx(go.AddOption(x)) for x in ("Block", "File", "Plain")]
    if go.Get() != RI.GetResult.Option:
        return
    i = go.OptionIndex()
    name = ""
    if i == a[0]:
        names = sorted(d.Name for d in doc.InstanceDefinitions if d is not None and not d.IsDeleted and not d.Name.startswith("MC "))
        name = ui.pick_from_list("Mind Canvas - Title block", "Block to use on every sheet", names) if names else None
        if name is None:
            if not names:
                ui.say("This model has no blocks of yours. Insert your title block once, or use File.")
            return
    elif i == a[1]:
        dlg = Rhino.UI.OpenFileDialog()
        dlg.Filter = "Rhino files (*.3dm)|*.3dm"
        dlg.Title = "Title block, drawn at the size of the sheet"
        if not dlg.ShowOpenDialog():
            return
        name, left = layouts.block_from_file(doc, dlg.FileName)
        if left:
            ui.say("{} blocks or details inside the file were left out; explode them there to have them.".format(left))
    use_block(doc, name, book)
    if name:
        idef = doc.InstanceDefinitions.Find(name)
        ui.say("Its fields that fill themselves: {}.".format(", ".join(
            "{} = {}".format(k, layouts.field_of(k)) for k in layouts.block_keys(idef) if layouts.field_of(k)) or "none (see docs/SHEETS.md, Title block)"))


def use_block(doc, name, book=None):
    """Swap the title block on every sheet."""
    store.save_settings(doc, block=name)
    book = book or store.read(doc)
    txn = store.Txn(doc)
    with watch.quiet(), refresh.still(doc):
        for p in book.pages:
            if p.sheet.number:
                layouts.title_block(doc, txn, p, name, swap=True)
