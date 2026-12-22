"""MCEditDrawing: the settings of one drawing on the sheets: title, scale, number, what it shows and which tags it
carries. Click it on a sheet, or its section line in the model."""

from .. import ask, units
from ..sheets import edit, kinds, levels, numbering, refresh, setup, store, symbols, watch
from . import sheetui, ui

RI = ask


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
        use = _settings(go, doc, book, e)
        r = go.Get()
        if r == RI.GetResult.Nothing:
            return ui.Result.Success
        if r != RI.GetResult.Option:
            return ui.Result.Cancel
        try:
            rep = use[go.OptionIndex()]()
        except ValueError as ex:
            ui.say(str(ex))
            continue
        if rep == "removed":
            return ui.Result.Success
        if rep is not None:
            sheetui.tell(rep)


def _number(t):
    if not t.isdigit() or int(t) < 1:
        raise ValueError("'{}' is not a number for a drawing.".format(t))
    return int(t)


def _length(t):
    try:
        return units.parse_length(t)
    except (ValueError, ZeroDivisionError):
        raise ValueError(ask.LENGTH_HINT)


def _settings(go, doc, book, e):
    """The settings of one drawing as they are now, in the panel. {option: what a change of it does -> a report}"""
    d, inch, use = e.d, units.inch_scale(doc), {}

    def box(name, label, now, change, check=None):
        use[ui.add_option_text(go, name, now, label=label, check=check)] = lambda: change(ui.option_text(go))

    box("Title", "Title", d.title, lambda t: _title(doc, book, e, t))
    if not d.table:
        names = [n for n, _ in numbering.SCALES]
        now = next((n for n, s in numbering.SCALES if abs(s - d.scale) < 1e-9), None)
        shown = names if now else names + [numbering.scale_label(d.scale)]
        i = ui.add_option_list(go, "Scale", shown, shown.index(now) if now else len(names), labels=shown)
        use[i] = lambda: edit.change(doc, e.id, scale=numbering.SCALES[go.Value()][1]) if go.Value() < len(names) else None
        box("OtherScale", "Another scale (1/4, 1:50)", "", lambda t: edit.change(doc, e.id, scale=numbering.parse_scale(t)) if t else None,
            lambda t: t and numbering.parse_scale(t))
        box("Number", "Number on the sheet", str((book.places().get(e.id) or ("1",))[0]), lambda t: edit.change(doc, e.id, number=_number(t)), _number)
    if d.kind == "plan":
        box("CutHeight", "Cut above the floor", units.format_inches(d.height or levels.CUT_IN), lambda t: edit.change(doc, e.id, height=_length(t)), _length)
    if d.kind in ("section", "interior", "elevation"):
        box("Depth", "Looks this far (0 = all)", units.format_inches(d.depth / inch), lambda t: edit.change(doc, e.id, depth=_length(t) * inch), _length)
    if not d.table:
        for key, name, on in _tags(e):
            i = ui.add_option_toggle(go, "".join(w.capitalize() for w in name.split()), RI.Custom.OptionToggle(on, "No", "Yes"), label="Shows " + name)
            use[i] = lambda key=key: edit.change(doc, e.id, tags=dict([(k, x) for k, _, x in _tags(e)] + [(key, bool(go.Value()))]))
    if e.cutline is not None:
        use[go.AddOption("Flip", label="Look the other way")] = lambda: edit.change(doc, e.id, flip=True)
    if not d.auto and d.source.get("type") != "region" and not d.table:
        use[go.AddOption("FollowModel", label="Follow the model")] = lambda: edit.change(doc, e.id, auto=True)
    if not d.table:
        use[go.AddOption("PutTagsBack", label="Put tags back")] = lambda: edit.restore_symbols(doc, e.id)
        use[go.AddOption("Redraw", label="Draw it again")] = lambda: refresh.run(doc, only=[e.id])
    use[go.AddOption("Remove", label="Take it out")] = lambda: _remove(doc, book, e)
    return use


def _title(doc, book, e, t):
    d = e.d
    if not t or t == d.title:
        return None
    if not d.table:
        return edit.change(doc, e.id, title=t)
    with watch.quiet():
        txn = store.Txn(doc)
        d.title = t
        store.save(doc, txn, e)
    return refresh.run(doc, only=[])


def _remove(doc, book, e):
    if ask.pick("Take {} out of the set".format(e.d.title), ["Take it out", "Keep it"]) != 0:
        return None
    with watch.quiet():
        setup.remove(doc, book, e)
    refresh.run(doc, only=[])
    ui.say("{} is out of the set. Sheets with Make removed ones again brings it back.".format(e.d.title))
    return "removed"


def _tags(e):
    """[(key, name, on)] of what this drawing can carry."""
    return [("callouts", "callouts", bool(symbols.calls(e.d)))] + [
        (key, k.name + " tags", bool(symbols.carries(e.d, k))) for key, k in kinds.every().items() if k.tag_on]
