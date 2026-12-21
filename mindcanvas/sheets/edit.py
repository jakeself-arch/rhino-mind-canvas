"""Changes to a set that is there: marks, numbers, one drawing's settings, and what Fix does in the check before
printing. The commands (MCMark, MCRenumber, MCEditDrawing, MCPrintCheck) only ask."""

import json

import Rhino

from .. import meta
from . import kinds, layouts, numbering, refresh, store, watch

D = Rhino.DocObjects


# -- marks --------------------------------------------------------------------------------------------------------------------
def item_of(doc, obj, facts):
    """(Kind, Item) of a clicked object: a tag, an opening's part, a curtain wall ... or None."""
    from ..openings import core
    from . import symbols
    raw = store.text(obj, symbols.ITEM)
    if raw:
        key, _, i = raw.partition("|")
        hit = next((x for x in facts.items.get(key, ()) if x.id == i), None)
        return (facts.kinds[key], hit) if hit is not None else None
    owner = core.opening_of(doc, obj) or meta.driver_of(doc, obj)
    if owner is None:
        return None
    for key, xs in facts.items.items():
        for x in xs:
            if x.obj is not None and x.obj.Id == owner.Id:
                return facts.kinds[key], x
    return None


def set_mark(doc, facts, kind, item, mark):
    """Give a mark by hand (None: number it by itself again). By type, everything of that type gets it. Returns the
    number of objects."""
    if kind.scheme == "own" or item.obj is None:
        raise ValueError("A {}'s mark is worked out from its size and type.".format(kind.name))
    mark = (mark or "").strip() or None
    same = [x for x in facts.items[kind.key] if x.sig == item.sig] if kind.by_type else [item]
    others = [x for x in facts.items[kind.key] if x not in same]
    if mark and any(x.mark == mark for x in others):
        raise ValueError("{} is already the mark of another {}.".format(mark, kind.name))
    for x in same:
        a = x.obj.Attributes.Duplicate()
        if mark:
            a.SetUserString(kinds.MARK, mark)
            a.SetUserString(kinds.BY, "hand")
        else:
            a.DeleteUserString(kinds.MARK)
            a.DeleteUserString(kinds.BY)
        doc.Objects.ModifyAttributes(x.obj.Id, a, True)
    return len(same)


# -- sheet numbers --------------------------------------------------------------------------------------------------------------
def renumber(doc, book=None, style=None):
    """Number the sheets in the order of their tabs, each series for itself. [(old, new, title)] of those that changed."""
    book = book or store.read(doc)
    pages = [p for p in book.pages if p.sheet.number]
    new = numbering.renumber([p.sheet.number for p in pages], style)
    out, before = [], {}
    with watch.quiet():
        for p, n in zip(pages, new):
            if n != p.sheet.number:
                out.append((p.sheet.number, n, p.sheet.title))
                before[p.view.MainViewport.Id] = p.view.PageName
                layouts.rename(doc, p, n, p.sheet.title)
        if style:
            store.save_settings(doc, numbers=style)
    if before:
        watch.undo_names(doc, before)
    refresh.relink(doc)
    return out


# -- one drawing -----------------------------------------------------------------------------------------------------------------
def change(doc, did, **new):
    """Settings of a drawing: title, scale, height (plans, inches), depth (model units), number, tags {kind: bool},
    flip, auto (its area follows the model again). Then it is redrawn."""
    with watch.quiet():
        book = store.read(doc)
        e = book.entries[did]
        d = e.d
        txn = store.Txn(doc)
        if "title" in new and new["title"].strip():
            d.title = new["title"].strip()
        if "scale" in new:
            d.scale = float(new["scale"])
        if "height" in new:
            d.height = float(new["height"])
        if "depth" in new:
            d.depth = max(0.0, float(new["depth"]))
        if "tags" in new:
            d.tags.update(new["tags"])
        if new.get("auto"):
            d.auto = True
        if new.get("flip"):
            c = e.cutline
            if c is None:
                raise ValueError("Turn its cut plane around in the model instead.")
            g = c.Geometry.DuplicateCurve()
            g.Reverse()
            txn.replace(c, g)
            d.source.pop("set", None)
        store.save(doc, txn, e)
        if "number" in new:
            _number(doc, txn, book, did, int(new["number"]))
    return refresh.run(doc, only=[did])


def _number(doc, txn, book, did, n):
    """Its number on its sheet; the drawing that had it takes the old one."""
    for p in book.pages:
        mine = next((pl for pl in p.sheet.placed if pl.drawing == did), None)
        if mine is None:
            continue
        for pl in p.sheet.placed:
            v = n if pl is mine else (mine.number if pl.number == n else None)
            if v is not None:
                a = p.details[pl.detail].Attributes.Duplicate()
                a.SetUserString(store.NUMBER, str(v))
                txn.modify(p.details[pl.detail], a)
        return


def restore_symbols(doc, did):
    """Tags, callouts and titles he deleted come back, and moved ones go back to their places."""
    with watch.quiet():
        book = store.read(doc)
        e = book.entries[did]
        txn = store.Txn(doc)
        for o in e.symbols:
            txn.delete(o)
        e.state["symbols"] = []
        store.save(doc, txn, e)
        for p in book.pages:
            for pl in p.sheet.placed:
                if pl.drawing == did:
                    o = p.details[pl.detail]
                    a = o.Attributes.Duplicate()
                    a.SetUserString(layouts.TITLED, json.dumps([]))
                    txn.modify(o, a)
    return refresh.run(doc, only=[did], restore=False)


def fix(doc, issue):
    """What Fix does for an issue of the check. Returns a sentence, or None when only he can fix it."""
    if issue.fix == "renumber":
        got = renumber(doc)
        return "Sheets renumbered: {}.".format(", ".join("{} is now {}".format(a, b) for a, b, _ in got)) if got else "The numbers were in order."
    if issue.fix == "refresh":
        return refresh.run(doc).text()
    if issue.fix == "pages":
        return refresh.run(doc, only=[]).text()
    if issue.fix == "update":
        return refresh.run(doc, only=[]).text()
    if issue.fix == "tags":
        book = store.read(doc)
        r = refresh.run(doc, only=[], restore=True)
        return "{} tags and callouts put back.".format(r.texts) if book.entries else None
    return None
