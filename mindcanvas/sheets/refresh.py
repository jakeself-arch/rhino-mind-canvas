"""One button: every drawing, tag, callout, schedule and title in line with the model and the sheets.

    run(doc)                 the drawings that are out of date (and all texts)
    run(doc, only=[ids])     these drawings, whether out of date or not
    run(doc, force=True)     every drawing
    relink(doc)              only what callouts, titles and title blocks say: after a layout was renamed or moved

First everything is worked out, then the document is changed. A drawing that fails keeps its old linework and the
others go on; the same for each table and sheet.
"""

import time

import Rhino

from .. import library, units
from . import board, kinds, layouts, links, numbering, placing, recover, store, symbols, tables, views, watch
from . import levels as lv

G = Rhino.Geometry
D = Rhino.DocObjects


class Report(object):
    def __init__(self):
        self.drawn, self.same, self.failed, self.notes = [], [], [], []
        self.back = []              # names of the sheets that were put back after a Redo
        self.lines = self.texts = 0
        self.seconds = 0.0

    def text(self):
        n = len(self.drawn)
        out = "{} drawing{} brought up to date, {} unchanged".format(n, "" if n == 1 else "s", len(self.same))
        if self.texts:
            out += ", {} tags, callouts and texts corrected".format(self.texts)
        if self.back:
            out = "{} put back after a Redo. {}".format(", ".join(self.back), out)
        return "{} ({:.1f}s).".format(out, self.seconds)


class undo(object):
    """One undo step for changes outside a command; inside one Rhino has its own."""

    def __init__(self, doc, label):
        self.doc, self.label, self.n = doc, label, 0

    def __enter__(self):
        self.n = self.doc.BeginUndoRecord(self.label)
        return self

    def __exit__(self, *exc):
        if self.n:
            self.doc.EndUndoRecord(self.n)
        return False


class still(object):
    """No redraw while a lot changes; afterwards once. A layout in front makes way for a view of the model until
    then: everything new would land on it and have to be moved (docutil.in_model), which takes longer than drawing."""

    def __init__(self, doc):
        self.doc, self.page = doc, None

    def __enter__(self):
        views = self.doc.Views
        self.old = views.RedrawEnabled
        views.RedrawEnabled = False
        front = views.ActiveView
        if isinstance(front, Rhino.Display.RhinoPageView):
            model = next(iter(views.GetStandardRhinoViews() or []), None)
            if model is not None:
                self.page = front.MainViewport.Id
                views.ActiveView = model

    def __exit__(self, *exc):
        if self.page is not None:
            back = next((v for v in self.doc.Views.GetPageViews() or [] if v.MainViewport.Id == self.page), None)
            if back is not None:
                self.doc.Views.ActiveView = back
        self.doc.Views.RedrawEnabled = self.old
        self.doc.Views.Redraw()
        return False


# -- where each drawing looks ----------------------------------------------------------------------------------------
def follow_frame(doc, txn, e):
    """He moved a drawing's frame, or gave it another size: the drawing goes along, or shows that part."""
    x0, y0, x1, y1 = e.d.board_crop()
    bb = e.frame.Geometry.GetBoundingBox(True)
    now = (bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y)
    tol = 1e-3 * units.inch_scale(doc)
    if all(abs(a - b) < tol for a, b in zip(now, (x0, y0, x1, y1))):
        return
    d = e.d
    if abs((now[2] - now[0]) - (x1 - x0)) < tol and abs((now[3] - now[1]) - (y1 - y0)) < tol:
        by = (now[0] - x0, now[1] - y0, 0.0)
        d.board = (d.board[0] + by[0], d.board[1] + by[1], d.board[2])
        o = e.lines[0] if e.lines else next(iter(e.cells.values()), None)
        if o is not None:
            b = o.Geometry.GetBoundingBox(True)
            c = d.board_crop()
            m = 0.5 * (b.Min.X + b.Max.X), 0.5 * (b.Min.Y + b.Max.Y)
            if e.state.get("probe"):
                p = e.state["probe"]                # where that line was on the board before
                along = abs(m[0] - d.board[0] - p[0]) < tol * 10 and abs(m[1] - d.board[1] - p[1]) < tol * 10
            else:
                along = c[0] <= m[0] <= c[2] and c[1] <= m[1] <= c[3]
            if not along:
                board.moved(doc, txn, e, by)
                reload(doc, e)
    elif not d.table:
        d.crop = (now[0] - d.board[0], now[1] - d.board[1], now[2] - d.board[0], now[3] - d.board[1])
        d.auto = False


def reload(doc, e):
    e.lines = [doc.Objects.FindId(o.Id) for o in e.lines]
    e.symbols = [doc.Objects.FindId(o.Id) for o in e.symbols]
    e.cells = dict((k, doc.Objects.FindId(o.Id)) for k, o in e.cells.items())


def clip_of(doc, name):
    for o in doc.Objects.FindByUserString("mc.section", name, True) or []:
        if not o.IsDeleted and isinstance(o, D.ClippingPlaneObject) and (o.Attributes.GetUserString("mc.clip") or "cut") == "cut":
            return o
    return None


def aim(doc, book, e, seen, levels, inch):
    """Read a drawing's source again: its level, its section line, its cut plane or the drawing it is a part of.
    Returns a note when the source is gone (the drawing stays where it was)."""
    d, src, reach, note = e.d, e.d.source, None, None
    kind = src.get("type")
    if kind == "level":
        L = next((x for x in levels if src.get("name") and x.name == src["name"]), None) or \
            min(levels, key=lambda x: abs(x.z - src.get("z", 0.0)))
        if abs(L.z - src.get("z", 0.0)) <= lv.JOIN_IN * inch or L.name == src.get("name"):
            src["z"] = L.z
        h = (d.height or lv.CUT_IN) * inch
        d.origin = (d.origin[0], d.origin[1], src["z"] + h)
        d.depth = h + lv.UNDER_IN * inch
    elif kind == "line":
        c = e.cutline
        if c is None or not isinstance(c.Geometry, G.Curve):
            note = "its section line was deleted; it stays where it was"
        else:
            a, b = c.Geometry.PointAtStart, c.Geometry.PointAtEnd
            reach = lv.set_line(d, (a.X, a.Y, a.Z), (b.X, b.Y, b.Z), a.Z if not src.get("set") else None)
    elif kind == "clip":
        o = clip_of(doc, src.get("name"))
        if o is None:
            note = "its cut plane was deleted; it stays where it was"
        else:
            pl = o.ClippingPlaneGeometry.Plane
            lv.from_clip(d, (pl.OriginX, pl.OriginY, pl.OriginZ), (pl.Normal.X, pl.Normal.Y, pl.Normal.Z))
    elif kind == "region":
        p = book.entries.get(src.get("of"))
        if p is None:
            note = "the drawing it is a part of was deleted; it stays as it is"
        else:
            lv.follow(d, p.d)
    if d.auto and kind != "region":
        c = lv.auto_crop(d, seen, inch, reach)
        if c is not None:
            d.crop = c
    return note


def spread(doc, txn, book, e, box, before):
    """A drawing that grew into its neighbour's place moves to a free one, with everything that lies on it. before =
    the drawing as it was: what lies on that part of the board is its own."""
    a = e.d.board_crop()
    hit = any(placing.overlap(a, o.d.board_crop()) > 0 for o in book.entries.values() if o is not e)
    if not hit:
        return False
    old = e.d.board
    e.d.board = store.free_board(doc, book, e.d, box)
    by = (e.d.board[0] - old[0], e.d.board[1] - old[1], 0.0)
    a = before.board_crop()
    own = set(o.Id for o in e.lines + e.symbols + list(e.cells.values()) + [e.frame])
    board.moved(doc, txn, e, by)
    x = G.Transform.Translation(*by)
    for o in list(doc.Objects.GetObjectList(D.ObjectType.AnyObject) or []):       # his dimensions and notes on it
        if o.Id in own or o.IsDeleted or store.text(o, store.ID) or o.Attributes.Space == D.ActiveSpace.PageSpace:
            continue
        bb = o.Geometry.GetBoundingBox(False)
        if bb.IsValid and a[0] <= bb.Min.X and bb.Max.X <= a[2] and a[1] <= bb.Min.Y and bb.Max.Y <= a[3]:
            txn.move(o, x)
    reload(doc, e)
    return True


# -- the refresh -----------------------------------------------------------------------------------------------------------
class Facts(object):
    """What is known of the model, read once per refresh."""

    def __init__(self, doc, lib=None, say=None):
        self.lib = lib or library.get()
        self.inch = units.inch_scale(doc)
        self.seen = watch.scan(doc)
        self.box = watch.model_box(self.seen)
        self.levels = lv.find(doc, self.box)
        self.kinds = kinds.every()
        self.items, self.known = kinds.collect(doc, self.lib, self.levels, say)

    def corners(self):
        b = self.box
        ps = [p for s in self.seen for p in s.box] or [(0.0, 0.0, 0.0), (1.0, 1.0, 1.0)]
        lo = [min(p[i] for p in ps) for i in range(3)]
        hi = [max(p[i] for p in ps) for i in range(3)]
        return [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])] if b else ps


def why(e, print_, key):
    """Why a drawing is out of date, in words, or None."""
    st = e.state
    if not st.get("print"):
        return "it was never drawn"
    if st.get("error"):
        return "the last refresh of it failed"
    if st.get("view") != e.d.view_key():
        return "its cut, scale or area changed"
    if st.get("style") != key:
        return "the drawing style changed"
    if st.get("print") != print_:
        return "the model changed"
    return None


def order(book):
    """Details after the drawings they are part of."""
    es = list(book.entries.values())
    return sorted(es, key=lambda e: (e.d.source.get("type") == "region", e.id))


def state_of(doc, book=None, facts=None, say=None):
    """{drawing id: reason or None} without changing anything: for the check and the list of drawings."""
    book, facts = book or store.read(doc), facts or Facts(doc, say=say)
    out, before = {}, {}
    for e in order(book):
        if e.d.table:
            continue
        before[e.id] = _copy(e.d)
        aim(doc, book, e, facts.seen, facts.levels, facts.inch)
        key = watch.style_key(views.style(e.d.scale, facts.lib))
        out[e.id] = why(e, watch.fingerprint(e.d, facts.seen, key), key)
    for i, d in before.items():
        book.entries[i].d = d
    return out


def _copy(d):
    return type(d).from_json(d.to_json())


def run(doc, only=None, force=False, say=None, restore=False, facts=None, progress=None):
    """Returns a Report. Call it inside a command, or in `with undo(doc, ...)`."""
    t0 = time.time()
    rep = Report()
    say = say or (lambda m: None)
    with watch.quiet(), still(doc):
        rep.back = put_back(doc, rep.notes)
        true_size(doc, rep.notes)
        book = store.read(doc)
        facts = facts or Facts(doc, say=rep.notes.append)
        txn = store.Txn(doc)
        kinds.write_marks(doc, txn, facts.items, facts.known)
        # 1. work out
        todo, before, stale = [], {}, set()
        for e in order(book):
            if e.d.table:
                continue
            follow_frame(doc, txn, e)
            before[e.id] = _copy(e.d)
            note = aim(doc, book, e, facts.seen, facts.levels, facts.inch)
            if note:
                rep.notes.append("{}: {}.".format(e.d.title, note))
            key = watch.style_key(views.style(e.d.scale, facts.lib))
            fp = watch.fingerprint(e.d, facts.seen, key)
            reason = why(e, fp, key)
            if (only is None and (reason or force)) or (only is not None and e.id in only):
                todo.append((e, fp, key))
            else:
                rep.same.append(e)
                if reason:
                    stale.add(e.id)
        for e in rep.same:
            e.d = before[e.id]                    # what it shows is what it showed
        corners = facts.corners()
        lines = {}
        for n, (e, fp, key) in enumerate(todo):
            if progress:
                progress(n, len(todo), e.d.title)
            try:
                items, warnings = views.draw(doc, e.d, corners, facts.lib)
                lines[e.id] = (items, fp, key)
                rep.notes += ["{}: {}".format(e.d.title, w) for w in warnings]
            except Exception as ex:
                rep.failed.append((e, str(ex)))
                e.d = before[e.id]
        # 2. change
        for e, fp, key in todo:
            if e.id in lines:
                _apply(doc, book, e, lines[e.id], facts, rep, before[e.id])
        texts(doc, book, facts, rep, lines, restore)
        for e, msg in rep.failed:
            e.state["error"] = msg
        t = store.Txn(doc)
        recover.note(doc, book)
        for e in book.entries.values():
            if e.lines:
                b = e.lines[0].Geometry.GetBoundingBox(True)
                e.state["probe"] = [round(0.5 * (b.Min.X + b.Max.X) - e.d.board[0], 4), round(0.5 * (b.Min.Y + b.Max.Y) - e.d.board[1], 4)]
            store.save(doc, t, e)
        store.hide_in_model_views(doc)
        watch.tell(doc, book, stale | set(e.id for e, _ in rep.failed))
    rep.seconds = time.time() - t0
    return rep


def true_size(doc, notes):
    """Texts of a drawing are as large as they are drawn. Rhino's layout space scaling, on in a new file, would print
    them by their number alone: a 3/32" cell of a model in feet at 1/128", the letter of a tag four times too large.
    Dimensions then print at the scale of their style, which is the detail's for a style made for that scale."""
    if not getattr(doc, "LayoutSpaceAnnotationScalingEnabled", False):
        return
    doc.LayoutSpaceAnnotationScalingEnabled = False
    if any(not o.IsDeleted and not store.text(o, store.ID) and o.Attributes.Space == Rhino.DocObjects.ActiveSpace.ModelSpace
           for o in doc.Objects.FindByObjectType(Rhino.DocObjects.ObjectType.Annotation) or []):
        notes.append("Layout space scaling (Document Properties, Annotation) is off now, so that tags and schedules print at their "
                     "size. Your own dimensions in details print at the scale of their style.")


def put_back(doc, notes):
    """Sheets that a Redo didn't bring back. A failure leaves everything as it was and is said."""
    try:
        return recover.run(doc)
    except Exception as ex:
        notes.append("The sheets that a Redo left out could not be put back: {}".format(ex))
        return []


def _apply(doc, book, e, got, facts, rep, before):
    items, fp, key = got
    txn = store.Txn(doc)
    keep = dict(e.state)
    try:
        spread(doc, txn, book, e, facts.box or (0, 0, 0, 0, 0, 0), before)
        rescaled = e.state.get("scale") not in (None, e.d.scale)
        pl = board.plan(doc, e, items, rescaled)
        rep.lines += board.apply(doc, txn, e, items, pl)
        e.state.update({"print": fp, "style": key, "view": e.d.view_key(), "scale": e.d.scale})
        e.state.pop("error", None)
        e.lines = [o for o in doc.Objects.FindByUserString(store.ID, e.id, True) or [] if store.text(o, store.PART) == store.LINE]
        rep.drawn.append(e)
    except Exception as ex:
        bad = txn.back()
        e.state, e.d = keep, before
        reload(doc, e)
        rep.failed.append((e, str(ex) + (" ({} lines could not be put back)".format(bad) if bad else "")))


def texts(doc, book, facts, rep, lines=None, restore=False):
    """Details, titles, title blocks, tables, tags and callouts, in the order in which they need each other."""
    lines = lines or {}
    failed = rep.notes.append

    def each(what, fn):
        txn = store.Txn(doc)
        try:
            rep.texts += fn(txn) or 0
        except Exception as ex:
            txn.back()
            failed("{}: {}".format(what, ex))
    typed = {}
    for e in book.entries.values():                       # what he typed over comes first
        if e.d.table and e.cells:
            typed[e.id] = board.shown_cells(e)
    for e in order(book):
        if e.d.table and e.d.source.get("table") != "index":
            each(e.d.title, lambda txn, e=e: table(doc, txn, e, facts, typed.get(e.id)))
    for p in book.pages:
        for pl in p.sheet.placed:
            e = book.entries.get(pl.drawing)
            if e is not None:
                each("{} on {}".format(e.d.title, p.sheet.number), lambda txn, p=p, pl=pl, e=e: layouts.reseat(doc, txn, p, pl, e.d))
    each("Sheets", lambda txn: names(doc, txn, book, facts, restore))
    where = book.places()
    for e in book.entries.values():
        if e.d.table:
            continue
        each(e.d.title + ", tags and callouts", lambda txn, e=e: marks_on(doc, txn, book, e, facts, where, lines.get(e.id), restore))


def names(doc, txn, book, facts, restore=False):
    """Titles, title blocks and the sheet index."""
    n = 0
    block = store.settings(doc)["block"]
    for p in book.pages:
        n += layouts.titles(doc, txn, book, p, restore)
        if p.sheet.number and (p.sheet.placed or p.symbols):
            n += layouts.title_block(doc, txn, p, block)
    for e in book.entries.values():
        if e.d.table and e.d.source.get("table") == "index":
            n += table(doc, txn, e, facts, board.shown_cells(e), book)
            store.save(doc, txn, e)
            for p in book.pages:
                for pl in p.sheet.placed:
                    if pl.drawing == e.id:
                        n += 1 if layouts.reseat(doc, txn, p, pl, e.d) else 0
    return n


def marks_on(doc, txn, book, e, facts, where, got, restore=False):
    sp = symbols.board_space(doc, e)
    k = sp.k
    c = lv.content(e.d, facts.seen)
    content = tuple(v / k for v in c) if c else None
    want = symbols.callout_wants(e.d, book, where, facts.levels, k, content) + \
        symbols.tag_wants(e.d, facts.kinds, facts.items, facts.levels, k)
    known = e.state.get("symbols", [])
    have = set(store.text(o, store.KEY) for o in e.symbols)
    if got is not None:
        under = placing.Lines(got[0])
    elif any(w.key not in have and len(w.options) > 1 for w in want):
        under = placing.Lines(_items_there(doc, e))
    else:
        under = None                          # nothing new to place: what is there stays there
    known, n = symbols.sync(sp, txn, want, e.symbols, known, under, tuple(v / k for v in e.d.crop), restore)
    e.state["symbols"] = known
    return n


class _Pts(object):
    def __init__(self, layer, pts):
        self.layer, self.pts = layer, pts


def _items_there(doc, e):
    """The linework on the board, for placing."""
    k = e.d.scale * units.inch_scale(doc)
    out = []
    for o in e.lines:
        if isinstance(o.Geometry, G.Curve):
            ps = board._points(o.Geometry)
            if ps:
                out.append(_Pts(board._key_of(o)[1], [((p.X - e.d.board[0]) / k, (p.Y - e.d.board[1]) / k) for p in ps]))
    return out


# -- tables ---------------------------------------------------------------------------------------------------------------------
INDEX = [tables.Column("mark", "Sheet", 1.0), tables.Column("title", "Title", 4.2)]


def index_rows(book):
    return [[s.id, s.number, s.title] for s in sorted(book.sheets, key=lambda s: s.order) if s.number]


def table_of(e, facts, book=None):
    """tables.Table of a schedule drawing."""
    name = e.d.source.get("table")
    if name == "index":
        rows = [tables.Row(i, {"mark": n, "title": t}, [i]) for i, n, t in index_rows(book)]
        return tables.Table("index", e.d.title, INDEX, rows)
    k = facts.kinds.get(name)
    if k is None:
        raise ValueError("there is no '{}' to list any more".format(name))
    return tables.build(k.key, e.d.title, k.columns, facts.items.get(name, []), k.by_type)


def table(doc, txn, e, facts, shown=None, book=None):
    """Bring a table in line. Rows of its own typed texts are kept in the state."""
    t = table_of(e, facts, book)
    st = e.state
    baked = st.get("baked", {})
    typed, heads = st.get("typed", {}), st.get("heads", {})
    if shown:
        cells = dict((c, x) for c, x in shown.items() if not c.startswith("#head|"))
        typed = tables.typed_over(baked, cells, typed)
        for c, x in shown.items():
            if c.startswith("#head|") and c in baked:
                if board._flat(x) != board._flat(baked[c]):
                    heads[c] = x
                else:
                    heads.pop(c, None)
    typed = tables.tidy(t, typed)
    lay = tables.lay_out(t, typed, st.get("max_h"))
    e.d.crop, e.d.scale = tables.crop_of(lay, facts.inch), 1.0
    pl = board.plan(doc, e, board.table_items(lay))
    pl.removed = set()
    n = board.apply(doc, txn, e, board.table_items(lay), pl)
    # what the cells say when nothing was typed is what the next refresh compares with
    baked, c = board.draw_cells(doc, txn, e, lay, heads)
    st.update({"baked": baked, "typed": typed, "heads": heads, "print": "table", "view": "", "style": ""})
    if e.d.source.get("table") == "index":
        st["rows"] = index_rows(book)
    if n:
        e.lines = [o for o in doc.Objects.FindByUserString(store.ID, e.id, True) or [] if store.text(o, store.PART) == store.LINE]
    return n + c


# -- only the texts ---------------------------------------------------------------------------------------------------------------
def relink(doc):
    """After a layout was renamed, moved, copied or deleted: callouts, titles, title blocks and the index say the new
    numbers. Fast, so it runs by itself. Nothing is recorded for Undo unless something is wrong: a new record would
    end Redo. Returns the number of changes."""
    book = store.read(doc)
    if not book.entries:
        return 0
    where = book.places()
    wrong = []
    for e in book.entries.values():
        for o in e.symbols:
            key = (store.text(o, store.KEY) or "").split("|")
            if key[0] == "call" and isinstance(o, D.InstanceObject) and key[-1] != "to":
                n, s = links.callout(where, key[1])
                if (o.Attributes.GetUserString("Sheet") or " ") != s or (o.Attributes.GetUserString("Number") or " ") != n:
                    wrong.append((o, {"Number": n, "Sheet": s}))
    stale = False
    for p in book.pages:
        nums = links.number_drawings(p.sheet, book.tables())
        stale = stale or any(pl.number != nums.get(pl.detail) for pl in p.sheet.placed if nums.get(pl.detail))
        # a detail without titles of its own (copied, pasted), a title without its detail, a sheet without a title block
        stale = stale or any(pl.detail not in (store.text(p.details[pl.detail], layouts.TITLED) or "") for pl in p.sheet.placed
                             if pl.drawing in book.entries and pl.drawing not in book.tables())
        stale = stale or any((store.text(o, store.KEY) or "||").split("|")[1] not in p.details for o in p.symbols
                             if store.text(o, store.PART) == store.TITLE)
        stale = stale or bool(p.sheet.number and p.sheet.placed and p.view.MainViewport.GetUserString("mc.block") != "1")
        for o in p.symbols:
            if store.text(o, store.PART) == store.BLOCK:
                vals = layouts.block_values(doc, o.InstanceDefinition, p.sheet)
                stale = stale or any((o.Attributes.GetUserString(k) or " ") != (v or " ") for k, v in vals.items())
    index = any(e.d.source.get("table") == "index" and e.state.get("rows") != index_rows(book) for e in book.entries.values())
    if not (wrong or stale or index):
        watch.tell(doc, book, watch.stale(doc))
        return 0
    with watch.quiet(), undo(doc, "Mind Canvas: sheet numbers"):
        txn = store.Txn(doc)
        try:
            n = sum(1 for o, v in wrong if symbols.refresh_texts(doc, txn, o, v))
            facts = _Light(doc)
            n += names(doc, txn, book, facts)
        except Exception:
            txn.back()
            raise
    watch.tell(doc, book, watch.stale(doc))
    if n:
        doc.Views.Redraw()
    return n


class _Light(object):
    """Facts for the sheet index alone: the model isn't read."""

    def __init__(self, doc):
        self.inch, self.kinds, self.items = units.inch_scale(doc), {}, {}


def scale_text(d):
    return numbering.scale_label(d.scale) or "full size"
