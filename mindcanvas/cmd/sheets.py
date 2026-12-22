"""MCSheets: a set of sheets for the model, in one step: plans, elevations, sections and schedules on Rhino layouts,
at usual scales, with title blocks. Run again, it adds what is missing and leaves the rest alone."""

import Rhino
import scriptcontext

from ..sheets import layouts, numbering, refresh, setup, store, watch
from .. import ask
from . import sheetui, ui

RI = ask
STICKY = "mindcanvas.sheets.settings"
PARTS = [("Cover", "cover"), ("Plans", "plans"), ("Elevations", "elevations"), ("Sections", "sections"), ("Schedules", "schedules")]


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
        go.EnterText("Add what is missing" if n else "Make the sheets")
        i_size = ui.add_option_list(go, "Size", sizes, sizes.index(st["size"]) if st["size"] in sizes else 0, label="Sheet size", labels=sizes)
        now = [v for _, v in sheetui.NUMBERS]
        i_num = ui.add_option_list(go, "Numbers", styles, now.index(st["numbers"]) if st["numbers"] in now else 0, label="Numbers like", labels=now)
        for label, k in PARTS:
            ui.add_option_toggle(go, label, on[k])
        i_all = ui.add_option_toggle(go, "RemovedOnesToo", RI.Custom.OptionToggle(again, "No", "Yes"), label="Make removed ones again") if n else -1
        blocks, block = _blocks(doc), st.get("block") or ""
        if block and block not in blocks:
            blocks.append(block)
        i_block = ui.add_option_list(go, "TitleBlock", ["Plain"] + blocks, blocks.index(block) + 1 if block else 0, label="Title block",
                                     labels=["Plain"] + blocks)
        now_project = store.project(doc)
        i_proj = dict((ui.add_option_text(go, "Project" + "".join(c for c in key if c.isalnum()), now_project[key], label=key), key) for key in store.PROJECT)
        i_file = go.AddOption("BlockFile", label="Title block from a file")
        res = go.Get()
        if res == RI.GetResult.Option:
            i = go.OptionIndex()
            if i == i_size:
                st = store.save_settings(doc, size=sizes[go.Option().CurrentListOptionIndex])
            elif i == i_num:
                st = store.save_settings(doc, numbers=now[go.Option().CurrentListOptionIndex])
            elif i in (i_block, i_file):
                k = go.Option().CurrentListOptionIndex
                name = _block_file(doc) if i == i_file else ([""] + blocks)[k]
                if name is not None:
                    _title_block(doc, name, book)
                st = store.settings(doc)
            elif i in i_proj:
                store.set_project(doc, i_proj[i], ui.option_text(go))
                doc.Views.Redraw()
            elif i == i_all:
                again = bool(go.Value())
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


def _blocks(doc):
    """Your blocks in this model: one of them can be the title block."""
    return sorted(d.Name for d in doc.InstanceDefinitions if d is not None and not d.IsDeleted and not d.Name.startswith("MC "))


def _block_file(doc):
    """A title block out of a .3dm file: the name it got in this model, None when nothing was opened."""
    dlg = Rhino.UI.OpenFileDialog()
    dlg.Filter = "Rhino files (*.3dm)|*.3dm"
    dlg.Title = "Title block, drawn at the size of the sheet"
    if not dlg.ShowOpenDialog():
        return None
    name, left = layouts.block_from_file(doc, dlg.FileName)
    if left:
        ui.say("{} blocks or details inside the file were left out; explode them there to have them.".format(left))
    return name


def _title_block(doc, name, book):
    """Use a block of this model on every sheet ("" = the plain one)."""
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
