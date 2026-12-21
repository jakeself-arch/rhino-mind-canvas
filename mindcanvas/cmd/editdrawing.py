"""MCEditDrawing: the settings of one drawing on the sheets: title, scale, number, what it shows and which tags it
carries. Click it on a sheet, or its section line in the model."""

import Rhino

from .. import units
from ..sheets import edit, kinds, levels, numbering, refresh, setup, store, symbols, watch
from . import sheetui, ui

RI = Rhino.Input


def run():
    doc = ui.doc()
    book = sheetui.ready(doc)
    if book is None:
        return ui.Result.Nothing
    e = sheetui.pick_drawing(doc, book, "Click a drawing on a sheet, or a section line")
    if e is None:
        return ui.Result.Cancel
    did = e.id
    while True:
        book = store.read(doc)
        e = book.entries.get(did)
        if e is None:
            return ui.Result.Success
        d = e.d
        go = RI.Custom.GetOption()
        go.AcceptNothing(True)
        go.SetCommandPrompt("{}: {}, {} (Enter when done)".format(d.title, refresh.scale_text(d), sheetui.place_text(book, did)))
        act = {}
        for name, show in (("Title", True), ("Scale", not d.table), ("Number", not d.table), ("CutHeight", d.kind == "plan"),
                           ("Depth", d.kind in ("section", "interior", "elevation")), ("Flip", e.cutline is not None), ("Tags", not d.table),
                           ("FollowModel", not d.auto and d.source.get("type") != "region" and not d.table), ("PutTagsBack", not d.table),
                           ("Redraw", not d.table), ("Remove", True)):
            if show:
                act[ui._idx(go.AddOption(name))] = name
        r = go.Get()
        if r == RI.GetResult.Nothing:
            return ui.Result.Success
        if r != RI.GetResult.Option:
            return ui.Result.Cancel
        try:
            rep = _do(doc, act[go.OptionIndex()], book, e)
        except ValueError as ex:
            ui.say(str(ex))
            continue
        if rep == "removed":
            return ui.Result.Success
        if rep is not None:
            sheetui.tell(rep)


def _do(doc, what, book, e):
    d, inch = e.d, units.inch_scale(doc)
    if what == "Title":
        t = sheetui.ask_text("Title", d.title)
        if not t or t == d.title:
            return None
        if d.table:
            with watch.quiet():
                txn = store.Txn(doc)
                d.title = t
                store.save(doc, txn, e)
            return refresh.run(doc, only=[])
        return edit.change(doc, e.id, title=t)
    if what == "Scale":
        go = RI.Custom.GetOption()
        go.SetCommandPrompt("Scale")
        go.AcceptNothing(True)
        names = [("s" + n.rstrip('"').replace("-", "_").replace("/", "_"), n, s) for n, s in numbering.SCALES]
        # Rhino option names can't hold a slash: the text prompt takes 1/4 or 1:50, the list is a click
        i = dict((ui._idx(go.AddOption(o)), s) for o, _, s in names)
        j = ui._idx(go.AddOption("Type"))
        if go.Get() != RI.GetResult.Option:
            return None
        if go.OptionIndex() == j:
            t = sheetui.ask_text("Scale, such as 1/4 or 1:50", numbering.scale_label(d.scale))
            return edit.change(doc, e.id, scale=numbering.parse_scale(t)) if t else None
        return edit.change(doc, e.id, scale=i[go.OptionIndex()])
    if what == "Number":
        t = sheetui.ask_text("Number on the sheet", str((book.places().get(e.id) or ("1",))[0]))
        if not t:
            return None
        if not t.isdigit() or int(t) < 1:
            raise ValueError("'{}' is not a number for a drawing.".format(t))
        return edit.change(doc, e.id, number=int(t))
    if what == "CutHeight":
        t = sheetui.ask_text("Cut height above the floor", units.format_inches(d.height or levels.CUT_IN))
        return edit.change(doc, e.id, height=units.parse_length(t)) if t else None
    if what == "Depth":
        t = sheetui.ask_text("How far it looks past the cut (0 = everything)", units.format_inches(d.depth / inch))
        return edit.change(doc, e.id, depth=units.parse_length(t) * inch) if t else None
    if what == "Flip":
        return edit.change(doc, e.id, flip=True)
    if what == "Tags":
        return _tags(doc, e)
    if what == "FollowModel":
        return edit.change(doc, e.id, auto=True)
    if what == "PutTagsBack":
        return edit.restore_symbols(doc, e.id)
    if what == "Redraw":
        return refresh.run(doc, only=[e.id])
    if what == "Remove":
        go = RI.Custom.GetOption()
        go.SetCommandPrompt("Take {} out of the set".format(d.title))
        yes = ui._idx(go.AddOption("Remove"))
        go.AddOption("Keep")
        if go.Get() == RI.GetResult.Option and go.OptionIndex() == yes:
            with watch.quiet():
                setup.remove(doc, book, e)
            refresh.run(doc, only=[])
            ui.say("{} is out of the set. MCSheets with RemovedOnesToo makes it again.".format(d.title))
            return "removed"
    return None


def _tags(doc, e):
    ks = kinds.every()
    go = RI.Custom.GetOption()
    go.AcceptNothing(True)
    go.SetCommandPrompt("What it carries (Enter when done)")
    on = {"callouts": RI.Custom.OptionToggle(symbols.calls(e.d), "No", "Yes")}
    ui.add_option_toggle(go, "Callouts", on["callouts"])
    for key, k in ks.items():
        if k.tag_on:
            on[key] = RI.Custom.OptionToggle(symbols.carries(e.d, k), "No", "Yes")
            ui.add_option_toggle(go, "".join(w.capitalize() for w in k.name.split()), on[key])
    while True:
        r = go.Get()
        if r == RI.GetResult.Nothing:
            break
        if r != RI.GetResult.Option:
            return None
    return edit.change(doc, e.id, tags=dict((k, o.CurrentValue) for k, o in on.items()))
