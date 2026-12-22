"""The document as the check before printing needs it (check.Snapshot). Reads, changes nothing."""

import Rhino

from .. import units
from . import board, check, glyphs, links, recover, refresh, store, symbols, tables, textsize

G = Rhino.Geometry
D = Rhino.DocObjects


def take(doc, book=None, facts=None, say=None):
    book, facts = book or store.read(doc), facts or refresh.Facts(doc, say=say)
    why = refresh.state_of(doc, book, facts)
    where = book.places()
    views, callouts, things, orphans, tabs, blanks = [], [], [], [], [], []
    for e in book.entries.values():
        views.append(check.View(e.id, e.d.title, e.d.table, why.get(e.id), e.d.scale, cut_off=_cut_off(book, e), error=e.state.get("error")))
        for o in e.symbols:
            key = (store.text(o, store.KEY) or "").split("|")
            if key[0] == "call" and isinstance(o, D.InstanceObject) and key[-1] != "to":
                a = o.Attributes
                callouts.append(check.Callout(e.id, key[1], ((a.GetUserString("Number") or "-").strip(), (a.GetUserString("Sheet") or "-").strip()),
                                              links.callout(where, key[1]), o.Id))
    placed = set(where)
    said = {}
    for e in book.entries.values():
        for o in e.symbols:
            it = store.text(o, symbols.ITEM)
            if it:
                said.setdefault(it, []).append((e.id, (o.Attributes.GetUserString("Mark") or "").strip(), o.Id))
    known = set()
    for key, k in facts.kinds.items():
        on = [e for e in book.entries.values() if symbols.carries(e.d, k) and e.id in placed]
        for it in facts.items.get(key, ()):
            i = "{}|{}".format(key, it.id)
            known.add(i)
            seen = [e.id for e in on if symbols.visible(e.d, it, symbols.level_number(e.d, facts.levels))]
            tags = said.get(i, [])
            things.append(check.Thing(it.id, k.name, it.mark, it.sig, bool(on), [t[0] for t in tags], seen, [(t[1], t[2]) for t in tags],
                                      k.by_type))
    for i, xs in said.items():
        if i not in known:
            orphans += [(e, m, ref) for e, m, ref in xs]
    for e in book.entries.values():
        name = e.d.source.get("table")
        if not e.d.table or name == "index":
            continue
        try:
            t = refresh.table_of(e, facts, book)
        except ValueError:
            continue
        shown = board.shown_cells(e)
        typed = tables.tidy(t, tables.typed_over(e.state.get("baked", {}), dict((c, x) for c, x in shown.items() if not c.startswith("#head|")),
                                                 e.state.get("typed", {})))
        marks = dict((r.id, r.cells.get("mark", "")) for r in t.rows)
        diffs = [(marks[r.id], c.title, m, x) for r, c, m, x in tables.differences(t, typed)]
        if diffs:
            tabs.append((t.title, diffs))
        for c in t.columns:
            if c.hand and c.key != "remarks":
                empty = [marks[r.id] for r in t.rows if not t.text(r, c, typed).strip()]
                if empty:
                    blanks.append((t.title, c.title, empty))
    return check.Snapshot(book.sheets, views, callouts, things, _texts(doc, book), tabs, blanks,
                          store.project(doc) if any(p.sheet.number for p in book.pages) else {}, orphans,
                          [(x.name, [r[0] for r in x.details]) for x in recover.lost(doc, book)])


def _cut_off(book, e):
    """Is a detail he resized smaller than its drawing's building? The drawing's own margin may go."""
    for p in book.pages:
        for pl in p.sheet.placed:
            if pl.drawing == e.id:
                o = p.details[pl.detail]
                given = store.text(o, store.SIZE)
                r = pl.rect
                try:
                    w, h = (float(v) for v in (given or "").split("x"))
                except ValueError:
                    continue
                if r[2] - r[0] < w - 2.0 or r[3] - r[1] < h - 2.0 or (e.d.table and (r[2] - r[0] < w - 0.05 or r[3] - r[1] < h - 0.05)):
                    return True
    return False


# -- texts on the sheets -----------------------------------------------------------------------------------------------------
def _box(g):
    """The box of an annotation's words, model or page units."""
    if isinstance(g, G.Dimension):
        try:
            ok, pts = g.GetTextRectangle()
            if ok and pts:
                return (min(p.X for p in pts), min(p.Y for p in pts), max(p.X for p in pts), max(p.Y for p in pts))
        except Exception:
            return None
    bb = g.GetBoundingBox(True)
    return (bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y) if bb.IsValid else None


def _glyph_box(name, says):
    """The box of a symbol's words: titles are as long as what they say."""
    g = glyphs.SYMBOLS.get(name)
    if g is None:
        return None
    if name == "MC Drawing Title":
        w = max(textsize.width(says.get("Title", ""), 0.15) * 1.08, textsize.width(says.get("Scale", ""), glyphs.SMALL))
        return (0.0, -glyphs.R, 2 * glyphs.R + 0.14 + w, glyphs.R)
    return g.box


def _texts(doc, book):
    out = {}
    k_page = store.page_inch(doc)
    inch = units.inch_scale(doc)
    boards = [(e, e.d.board_crop()) for e in book.entries.values()]
    mine = dict((e.id, []) for e in book.entries.values())
    for e in book.entries.values():
        k = e.d.scale * inch
        for o in e.symbols:
            if isinstance(o, D.InstanceObject):
                b = _glyph_box(o.InstanceDefinition.Name, symbols.says(o))
                if b is not None and not (store.text(o, store.KEY) or "").endswith("|to"):
                    p, x = o.InsertionPoint, o.InstanceXform
                    s = abs(x[2, 2]) or k
                    mine[e.id].append(((p.X + b[0] * s, p.Y + b[1] * s, p.X + b[2] * s, p.Y + b[3] * s), _words(symbols.says(o)), o.Id))
    pages = dict((p.sheet.id, []) for p in book.pages)
    for o in doc.Objects.FindByObjectType(D.ObjectType.Annotation) or []:
        if o.IsDeleted or store.text(o, store.PART) == store.CELL:
            continue
        b = _box(o.Geometry)
        if b is None:
            continue
        said = o.Geometry.PlainText or ""
        if o.Attributes.Space == D.ActiveSpace.PageSpace:
            if str(o.Attributes.ViewportId) in pages:
                pages[str(o.Attributes.ViewportId)].append(check.Text(tuple(v / k_page for v in b), said, None, o.Id))
            continue
        for e, c in boards:
            if c[0] <= 0.5 * (b[0] + b[2]) <= c[2] and c[1] <= 0.5 * (b[1] + b[3]) <= c[3]:
                mine[e.id].append((b, said, o.Id))
                break
    for p in book.pages:
        ts = pages[p.sheet.id]
        for o in p.symbols:
            if isinstance(o, D.InstanceObject) and store.text(o, store.PART) == store.TITLE:
                b = _glyph_box(o.InstanceDefinition.Name, symbols.says(o))
                if b is not None:
                    q = o.InsertionPoint
                    ts.append(check.Text((q.X / k_page + b[0], q.Y / k_page + b[1], q.X / k_page + b[2], q.Y / k_page + b[3]), _words(symbols.says(o)),
                                         None, o.Id))
        for pl in p.sheet.placed:
            e = book.entries.get(pl.drawing)
            if e is None:
                continue
            k = e.d.scale * inch
            c = e.d.board_crop()
            r = pl.rect
            x0, y0 = 0.5 * (r[0] + r[2]) - 0.5 * (c[0] + c[2]) / k, 0.5 * (r[1] + r[3]) - 0.5 * (c[1] + c[3]) / k
            for b, said, ref in mine[e.id]:
                t = (x0 + b[0] / k, y0 + b[1] / k, x0 + b[2] / k, y0 + b[3] / k)
                if t[2] > r[0] and t[0] < r[2] and t[3] > r[1] and t[1] < r[3]:
                    ts.append(check.Text(t, said, None, ref))
        out[p.sheet.id] = ts
    return out


def _words(says):
    return " ".join(says[k] for k in ("Mark", "Number", "Sheet", "Title") if says.get(k)) or "N"
