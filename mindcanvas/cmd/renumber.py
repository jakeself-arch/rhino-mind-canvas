"""MCRenumber: number the sheets in the order of their layout tabs, each series for itself (A-101, A-102 ... A-201).
Callouts, titles, title blocks and the sheet index follow. Style changes the way numbers are written."""

from ..sheets import edit, numbering, store
from .. import ask
from . import sheetui, ui

RI = ask


def run():
    doc = ui.doc()
    book = store.read(doc)
    pages = [p for p in book.pages if p.sheet.number]
    if not pages:
        ui.say("No layout's name starts with a sheet number yet. MCSheets makes sheets.")
        return ui.Result.Nothing
    now = [v for _, v in sheetui.NUMBERS]
    st = store.settings(doc)["numbers"]
    style = st if st in now else now[0]
    while True:
        new = numbering.renumber([p.sheet.number for p in pages], style)
        diff = ["{} to {}".format(p.sheet.number, n) for p, n in zip(pages, new) if n != p.sheet.number]
        go = RI.Custom.GetOption()
        go.AcceptNothing(True)
        go.SetCommandPrompt("Press Enter to renumber: {}".format(", ".join(diff[:6]) + (" ..." if len(diff) > 6 else "")) if diff
                            else "The sheets are numbered in the order of their tabs")
        ui.add_option_list(go, "Style", [n for n, _ in sheetui.NUMBERS], now.index(style), label="Numbers like", labels=now)
        go.EnterText("Renumber" if diff else "Done")
        r = go.Get()
        if r == RI.GetResult.Option:
            style = now[go.Option().CurrentListOptionIndex]
            continue
        if r != RI.GetResult.Nothing:
            return ui.Result.Cancel
        break
    got = edit.renumber(doc, book, style)
    for a, b, t in got:
        ui.say("{} is now {} {}".format(a, b, t))
    return ui.Result.Success
