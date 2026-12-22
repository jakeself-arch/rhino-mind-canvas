"""Sheets that got lost on the way through Undo and Redo.

Rhino's Undo doesn't know layouts, so watch.py closes the layouts of a step that is undone. Redo then brings the
drawings back and no layouts. `lost` finds those, `run` makes the layouts again with everything that was on them.

Only a layout that an Undo closed counts (store.undone keeps their names). One he deleted himself stays deleted, with
its drawings waiting in the model.
"""

import json

import Rhino

from .. import docutil, units
from . import layouts, numbering, store, watch

G = Rhino.Geometry
D = Rhino.DocObjects


class Lost(object):
    """A layout that is gone: id, its name and size in inches, details [(drawing id, old detail id, rect, detail object
    or None)] and everything else that was on it."""

    def __init__(self, id, rec):
        self.id, self.name, self.w, self.h = id, rec["name"], rec["w"], rec["h"]
        self.order, self.block = rec.get("order", 0), rec.get("block")
        self.details, self.objects = [], []


def lost(doc, book):
    """[Lost] in the order of their tabs. Reads only."""
    there = set(p.sheet.id for p in book.pages)
    gone = dict((i, Lost(i, r)) for i, r in store.undone(doc).items() if i not in there)
    if not gone:
        return []
    k = store.page_inch(doc)
    had = set()
    st = D.ObjectEnumeratorSettings()
    st.HiddenObjects = st.LockedObjects = True
    for o in doc.Objects.GetObjectList(st):
        a = o.Attributes
        x = gone.get(str(a.ViewportId)) if a.Space == D.ActiveSpace.PageSpace and not o.IsDeleted else None
        if x is None:
            continue
        if isinstance(o, D.DetailViewObject) or store.text(o, store.PART) == store.DETAIL:
            did = store.text(o, store.ID)
            if did in book.entries:
                x.details.append((did, str(o.Id), store.rect_of(o.Geometry, k), o))
                had.add((x.id, did))
        else:
            x.objects.append(o)
    placed = set(pl.drawing for p in book.pages for pl in p.sheet.placed)
    for e in book.entries.values():                 # Rhino kept no detail: the drawing knows where it was
        for pid, oid, rect in e.state.get("on") or []:
            if pid in gone and e.id not in placed and (pid, e.id) not in had:
                gone[pid].details.append((e.id, oid, tuple(rect), None))
    return sorted((x for x in gone.values() if x.details), key=lambda x: (x.order, x.name))


def note(doc, book):
    """Every drawing remembers its place on the sheets, also while its sheet waits to be put back."""
    there = set(p.sheet.id for p in book.pages)
    gone = set(i for i in store.undone(doc) if i not in there)
    on = {}
    for p in book.pages:
        for pl in p.sheet.placed:
            on.setdefault(pl.drawing, []).append([p.sheet.id, pl.detail, [round(v, 4) for v in pl.rect]])
    for e in book.entries.values():
        if e.id in on:
            e.state["on"] = sorted(on[e.id])
        elif not any(x[0] in gone for x in e.state.get("on") or []):
            e.state.pop("on", None)


def run(doc, book=None):
    """Make the lost layouts again. Call it inside a command; read the book again when it returns names."""
    book = book or store.read(doc)
    todo = lost(doc, book)
    if not todo:
        return []
    txn, ids, names, swap = store.Txn(doc), [], [], {}
    view = doc.Views.ActiveView
    try:
        with watch.quiet():
            for x in todo:
                p = _page(doc, book, x)
                ids.append(p.view.MainViewport.Id)
                names.append(p.view.PageName)
                swap[x.id] = p.sheet.id
                _fill(doc, txn, book, p, x, swap)
            _index(doc, txn, book, swap)
    except Exception:
        txn.back()
        layouts.close(doc, ids)
        raise
    if view is not None:
        doc.Views.ActiveView = view
    watch.undo_pages(doc, ids)
    return names


def _page(doc, book, x):
    number, title = numbering.split_name(x.name)
    used = [q.sheet.number for q in book.pages]
    n = numbering.Number.parse(number)
    if number in used and n is not None:             # the number went to another sheet meanwhile
        number = numbering.next_number(n.series, used, n.letter, n.style)
    p = layouts.add_page(doc, book, number, title, x.w, x.h)
    # a title block he deleted stays away; when Rhino kept nothing of the sheet, it gets a new one
    if x.block and (x.objects or any(o is not None for _, _, _, o in x.details)):
        p.view.MainViewport.SetUserString("mc.block", "1")
    return p


def _swapped(s, swap):
    for a, b in swap.items():
        s = s.replace(a, b)
    return s


def _fill(doc, txn, book, p, x, swap):
    inch = units.inch_scale(doc)
    for did, old, rect, o in x.details:
        d = book.entries[did].d
        w, h = layouts.paper_size(d, inch)
        same = abs(rect[2] - rect[0] - w) < 0.01 and abs(rect[3] - rect[1] - h) < 0.01
        n = layouts.add_detail(doc, txn, p, d, rect[0], rect[1], None if same else (rect[2] - rect[0], rect[3] - rect[1]))
        swap[old] = str(n.Id)
        if o is not None:                            # its number, the titles he deleted, a layer of his own
            a = n.Attributes.Duplicate()
            a.LayerIndex = o.Attributes.LayerIndex
            for key in (store.NUMBER, store.SIZE, layouts.TITLED):
                v = o.Attributes.GetUserString(key)
                if v:
                    a.SetUserString(key, _swapped(v, swap))
            txn.modify(n, a)
            if not txn.delete(o):                    # then at least it isn't ours any more
                a = o.Attributes.Duplicate()
                a.DeleteUserString(store.ID)
                a.DeleteUserString(store.PART)
                txn.modify(o, a)
            left = doc.Objects.FindId(o.Id)
            if left is not None and store.text(left, store.ID):
                raise RuntimeError("Rhino could not clear a detail of the lost sheet {}".format(x.name))
    if not x.objects and any(book.entries[r[0]].d.source.get("table") == "index" for r in x.details):
        layouts.cover_title(doc, txn, p)
    for o in x.objects:                              # titles, title block, and whatever he drew on the sheet
        a = o.Attributes.Duplicate()
        store.on_page(a, p.view)
        key = store.text(o, store.KEY) or ""
        for s in (store.ID, store.KEY):
            v = a.GetUserString(s)
            if v:
                a.SetUserString(s, _swapped(v, swap))
        if store.text(o, store.PART) == store.TITLE and key.count("|"):
            new = swap.get(key.split("|")[1])
            if new:                                  # a title moves with its detail
                a.RemoveFromAllGroups()
                a.AddToGroup(docutil.ensure_group(doc, "MC Sheet " + new[:8]))
        txn.modify(o, a)


def _index(doc, txn, book, swap):
    """The rows of the sheet index belong to layouts: they, and what he typed in them, go to the new ones."""
    for e in book.entries.values():
        if e.d.source.get("table") != "index":
            continue
        for part in ("baked", "typed", "heads"):
            if e.state.get(part):
                e.state[part] = json.loads(_swapped(json.dumps(e.state[part]), swap))
        for o in e.cells.values():
            v = store.text(o, store.KEY)
            if v and _swapped(v, swap) != v:
                a = o.Attributes.Duplicate()
                a.SetUserString(store.KEY, _swapped(v, swap))
                txn.modify(o, a)
        store.save(doc, txn, e)
