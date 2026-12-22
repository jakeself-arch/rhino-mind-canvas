"""MCMark: type the mark of a door, window or curtain wall. Click its tag or the thing itself. A mark you typed is
never changed by the numbering; a window's letter goes to every window of that type. Auto numbers it by itself again."""

import Rhino

from ..sheets import edit, refresh, store
from . import sheetui, ui

RI = Rhino.Input


def run():
    doc = ui.doc()
    facts = refresh.Facts(doc, say=ui.say)
    while True:
        go = RI.Custom.GetObject()
        go.SetCommandPrompt("Click a tag, door, window or curtain wall (Enter when done)")
        go.SubObjectSelect = False
        go.GroupSelect = False
        go.AcceptNothing(True)
        go.EnablePreSelect(False, True)
        go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(lambda o, g, ci: edit.item_of(doc, o, facts) is not None))
        r = go.Get()
        if r == RI.GetResult.Nothing:
            return ui.Result.Success
        if r != RI.GetResult.Object:
            return ui.Result.Cancel
        kind, item = edit.item_of(doc, go.Object(0).Object(), facts)
        doc.Objects.UnselectAll()
        t = sheetui.ask_text("Mark of this {} (Auto = number it by itself)".format(kind.name), item.mark)
        if t is None or t == item.mark:
            continue
        try:
            n = edit.set_mark(doc, facts, kind, item, None if t.lower() == "auto" else t)
        except ValueError as ex:
            ui.say(str(ex))
            continue
        facts = refresh.Facts(doc, say=ui.say)
        if store.read(doc).entries:
            refresh.run(doc, only=[], facts=facts)
        item = next(x for x in facts.items[kind.key] if x.id == item.id)
        ui.say("{} {}{} is {}.".format(n, kind.name, "" if n == 1 else "s", item.mark) if n == 1 else "{} {}s are {}.".format(n, kind.name, item.mark))
