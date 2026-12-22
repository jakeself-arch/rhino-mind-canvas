"""MCPrintCheck: before printing, find what is wrong on the sheets: drawings out of date, callouts to nowhere, missing
tags, texts that overlap, double numbers. It steps through them; Show goes there, Fix repairs what can be repaired."""

from ..sheets import check, edit, refresh, snapshot, store, watch
from .. import ask
from . import sheetui, ui

RI = ask
LABELS = {"Fix": "Fix this", "Show": "Show it", "FixAll": "Fix all", "Back": "Back", "List": "List them all", "Done": "Stop here"}


def find(doc):
    snap = snapshot.take(doc, facts=refresh.Facts(doc, say=ui.say))
    watch.tell(doc, store.read(doc), [v.id for v in snap.views.values() if v.stale])
    return check.run(snap)


def run():
    doc = ui.doc()
    if sheetui.ready(doc) is None:
        return ui.Result.Nothing
    issues = find(doc)
    if not issues:
        ui.say("Ready to print: every drawing is up to date, every callout is right and nothing is missing.")
        doc.Views.Redraw()
        return ui.Result.Success
    _list(issues)
    i = 0
    while issues:
        i = min(i, len(issues) - 1)
        x = issues[i]
        go = RI.Custom.GetOption()
        go.AcceptNothing(True)
        go.SetCommandPrompt("{} of {}. {} (Enter for the next)".format(i + 1, len(issues), x.message))
        act = {}
        for name, show in (("Fix", x.fix), ("Show", x.refs or x.sheet), ("FixAll", any(y.fix for y in issues)), ("Back", i > 0), ("List", True),
                           ("Done", True)):
            if show:
                act[go.AddOption(name, label=LABELS[name])] = name
        go.EnterText("Next")
        r = go.Get()
        if r == RI.GetResult.Nothing:
            i += 1
            if i >= len(issues):
                break
            continue
        if r != RI.GetResult.Option:
            break
        what = act[go.OptionIndex()]
        if what == "Done":
            break
        if what == "Back":
            i -= 1
        elif what == "List":
            _list(issues)
        elif what == "Show":
            _show(doc, x)
        else:
            for fix in ([x.fix] if what == "Fix" else ["pages", "renumber", "refresh", "update", "tags"]):
                y = next((q for q in issues if q.fix == fix), None)
                if y is not None:
                    msg = edit.fix(doc, y)
                    if msg:
                        ui.say(msg)
            issues = find(doc)
            if not issues:
                ui.say("Ready to print.")
    stop = [x for x in issues if x.level == check.STOP]
    if issues:
        ui.say("{} to fix before printing, {} worth a look.".format(len(stop), len(issues) - len(stop)))
    return ui.Result.Success


def _list(issues):
    for level, head in ((check.STOP, "Fix before printing:"), (check.LOOK, "Worth a look:")):
        xs = [x for x in issues if x.level == level]
        if xs:
            ui.say(head)
            for x in xs:
                ui.say("  - " + x.message)


def _show(doc, x):
    """Its sheet in front, what it is about selected."""
    doc.Objects.UnselectAll()
    ids = []
    for ref in x.refs:
        try:
            o = doc.Objects.FindId(store.guid(str(ref).split("#")[0]))
        except Exception:
            o = None
        if o is not None:
            ids.append(o)
    page = x.sheet
    if page is None and ids:
        book = store.read(doc)
        did = store.text(ids[0], store.ID)
        page = next((p.sheet.id for p in book.pages for pl in p.sheet.placed if pl.drawing == did), None)
    if page is not None:
        sheetui.show_page(doc, page)
    for o in ids:
        doc.Objects.Select(o.Id)
    doc.Views.Redraw()
