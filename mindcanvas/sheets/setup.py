"""One step: a set of sheets for the model, or what is missing in the set that is there.

    wanted(...)      the drawings a house needs that the set doesn't have yet
    make(doc, ...)   draws them and puts them on sheets
    add(doc, ...)    one more drawing (section, interior elevation, detail ...) on the next free place of its sheets

Nothing that exists is moved or renumbered. A drawing he removed with MCEditDrawing isn't made again."""

import json

import Rhino

from .. import units
from . import layouts, numbering, refresh, store, tables, watch
from . import levels as lv
from .model import Drawing

G = Rhino.Geometry
D = Rhino.DocObjects

PARTS = ("cover", "plans", "elevations", "sections", "schedules")
STACK = {"elevation": 2, "section": 2}            # at least this many on a sheet, when a usual scale allows it


class Made(object):
    def __init__(self):
        self.drawings, self.pages, self.report, self.notes = [], [], None, []


def _gone(doc):
    raw = doc.Strings.GetValue(store.SECTION, "removed")
    try:
        return set(json.loads(raw)) if raw else set()
    except ValueError:
        return set()


def source_key(d):
    s = d.source
    return "|".join(str(s.get(k, "")) for k in ("type", "side", "table", "name", "id", "of"))


def remember_removed(doc, d):
    """Drawings the set makes by itself stay away once he removed them."""
    if d.source.get("type") in ("level", "roof", "side", "table", "clip"):
        doc.Strings.SetString(store.SECTION, "removed", json.dumps(sorted(_gone(doc) | set([source_key(d)]))))


def forget_removed(doc):
    if doc.Strings.GetValue(store.SECTION, "removed"):
        doc.Strings.SetString(store.SECTION, "removed", "[]")


# -- what is missing --------------------------------------------------------------------------------------------------------
def wanted(book, facts, parts, gone=(), clips=(), plan_cut=lv.CUT_IN):
    """[(sheet kind, sheet title, [Drawing])] in the order of the sheets. clips = names of the model's section planes."""
    have = set(source_key(d) for d in book.drawings)
    ok = lambda d: source_key(d) not in have and source_key(d) not in gone
    box, inch, out = facts.box, facts.inch, []
    first = min(facts.levels, key=lambda L: abs(L.number))
    if "cover" in parts:
        d = _table("index", "Sheet index")
        if ok(d):
            out.append(("cover", "Cover sheet", [d]))
    if box is None:
        return out
    if "plans" in parts:
        for L in facts.levels:
            d = lv.plan(L, inch, plan_cut)
            # a level that already has its plan under another name or a slightly other height
            near = any(x.kind == "plan" and x.source.get("type") == "level" and abs(x.source.get("z", 0.0) - L.z) < lv.JOIN_IN * inch
                       for x in book.drawings)
            if L.walls and ok(d) and not near and lv.content(d, [s for s in facts.seen if not s.soft]) is not None:
                out.append(("plan", d.title, [d]))
        d = lv.roof_plan(box)
        if ok(d):
            out.append(("roof_plan", "Roof plan", [d]))
    if "elevations" in parts:
        ds = [d for d in (lv.side(k, first.z) for k in lv.SIDE_ORDER) if ok(d)]
        if ds:
            out.append(("elevation", "Exterior elevations", ds))
    if "sections" in parts:
        ds = []
        for name in clips:
            d = Drawing(kind="section", title=name.replace(" - ", " "), source={"type": "clip", "name": name})
            if ok(d):
                ds.append(d)
        if not clips and not any(d.kind == "section" for d in book.drawings):
            for title, a, b in lv.auto_sections(box, first.z):
                d = Drawing(kind="section", title=title, source={"type": "line"})
                d.ends = (a, b)
                ds.append(d)
        if ds:
            out.append(("section", "Building sections", ds))
    if "schedules" in parts:
        ds = [d for d in (_table(k, facts.kinds[k].title) for k in facts.kinds if facts.kinds[k].schedule and facts.items.get(k)) if ok(d)]
        if ds:
            out.append(("table", "Schedules", ds))
    return out


def _table(key, title):
    return Drawing(kind="table", title=title, scale=1.0, source={"type": "table", "table": key}, crop=(0.0, -1.0, 1.0, 0.0), auto=False)


def section_planes(doc):
    """Names of the section planes that go through the whole house (the house starter's "Section - A"): cuts made with
    MCSectionCut are for one wall and join the set with MCAddDrawing."""
    out = []
    for o in doc.Objects.FindByObjectType(D.ObjectType.ClipPlane) or []:
        n = o.Attributes.GetUserString("mc.section")
        if n and n.startswith("Section") and (o.Attributes.GetUserString("mc.clip") or "cut") == "cut" and \
                abs(o.ClippingPlaneGeometry.Plane.Normal.Z) < 0.01 and n not in out:
            out.append(n)
    return sorted(out)


# -- making it -------------------------------------------------------------------------------------------------------------
def prepare(doc, txn, book, facts, kind, ds, area, scale=None):
    """Frames, one scale for drawings that belong together, crops and places in the model for new drawings."""
    inch = facts.inch
    for d in ds:
        ends = getattr(d, "ends", None)
        if ends is not None:
            d.source["id"] = str(add_line(doc, txn, d, ends))
            d.reach = lv.set_line(d, ends[0], ends[1], ends[0][2])
        elif d.source.get("type") == "clip":
            p = refresh.clip_of(doc, d.source["name"]).ClippingPlaneGeometry.Plane
            lv.from_clip(d, (p.OriginX, p.OriginY, p.OriginZ), (p.Normal.X, p.Normal.Y, p.Normal.Z))
    if kind in ("table", "cover"):
        for d in ds:
            t = refresh.table_of(store.Entry(d, None, {}), facts, book)
            lay = tables.lay_out(t, None, area[3] - area[1])
            d.crop = tables.crop_of(lay, inch)
    elif kind != "detail":
        boxes = [c for c in (lv.content(d, facts.seen) for d in ds) if c]
        s = scale or (lv.scale_for(kind, boxes, area, inch, min(STACK.get(kind, 1), len(ds))) if boxes else numbering.PREFER[kind][0])
        for d in ds:
            d.scale = float(s)
            c = lv.auto_crop(d, facts.seen, inch, getattr(d, "reach", None)) if d.auto else d.crop
            d.crop = c or (-120.0 * inch, -120.0 * inch, 120.0 * inch, 120.0 * inch)
    elif scale:
        for d in ds:
            d.scale = float(scale)
    out = []
    for d in ds:
        d.board = store.free_board(doc, book, d, facts.box or (0.0,) * 6)
        e = store.add_drawing(doc, txn, d)
        if d.table:
            e.state["max_h"] = round(area[3] - area[1], 3)
            store.save(doc, txn, e)
        book.entries[d.id] = e
        out.append(e)
    return out


def add_line(doc, txn, d, ends):
    """The line in the model that the drawing follows: pull its ends or move it, then refresh."""
    a = store.attributes(doc, "Section lines", d.id, store.CUTLINE)
    a.Name = d.title
    return txn.add(G.LineCurve(G.Point3d(*ends[0]), G.Point3d(*ends[1])), a)


def on_sheets(doc, txn, book, kind, title, ds, st, made, one_more=False):
    """Put drawings on the sheets of their series. A whole group is spread evenly over new sheets; schedules, and one
    more drawing, go to the first free place from the top left of the series' last sheet, else on a new one."""
    size = numbering.paper(st["size"])
    inch = units.inch_scale(doc)
    series = numbering.SERIES[kind]
    fill = one_more or kind in ("table", "interior", "detail")
    spots = []                                    # (drawing, page, x, y)

    def new_page():
        n = numbering.next_number(series, [q.sheet.number for q in book.pages], st["letter"], st["numbers"])
        p = layouts.add_page(doc, book, n, ds[0].title if series == 1 else title, *size)
        made.pages.append(p)
        return p
    if fill:
        mine = [p for p in book.pages if _series(p.sheet.number) == series] if series != 1 else []
        page = mine[-1] if mine else None
        for d in ds:
            w, h = layouts.paper_size(d, inch)
            at = _free(page, w, h) if page else None
            if at is None:
                page = new_page()
                at = _free(page, w, h)
                if at is None:                    # larger than the sheet: he sees it at once and picks another scale
                    f = numbering.Frame(*size).area
                    at = (f[0], f[3] - h)
                    made.notes.append("{} is larger than the sheet at this scale.".format(d.title))
            layouts.add_detail(doc, txn, page, d, *at)
        return
    f = numbering.Frame(*size)
    by = dict((d.id, d) for d in ds)
    pages = {}
    for s in numbering.pack([(d.id,) + layouts.paper_size(d, inch) for d in ds], f.area):
        if s.page not in pages:
            pages[s.page] = new_page()
        if s.w > f.area[2] - f.area[0] or s.h > f.area[3] - f.area[1]:
            made.notes.append("{} is larger than the sheet at this scale.".format(by[s.key].title))
        spots.append((by[s.key], pages[s.page], s.x, s.y))
    for d, p, x, y in spots:
        if kind == "cover":
            layouts.cover_title(doc, txn, p)
            x, y = f.area[0], f.area[3] - 2.4 - layouts.paper_size(d, inch)[1]
        layouts.add_detail(doc, txn, p, d, x, y)


def _free(page, w, h):
    f = numbering.Frame(page.sheet.w, page.sheet.h)
    return numbering.free_spot(w, h, f.area, [(r[0], r[1] - numbering.TITLE_H, r[2], r[3]) for r in (pl.rect for pl in page.sheet.placed)])


def _series(number):
    n = numbering.Number.parse(number)
    return n.series if n else None


def make(doc, parts=PARTS, facts=None, say=None, progress=None, scales=None, again=False):
    """The set, or what it lacks. Call it inside a command."""
    say = say or (lambda m: None)
    made = Made()
    if again:
        forget_removed(doc)
    st = store.settings(doc)
    with watch.quiet(), refresh.still(doc):
        for key, v in store.project(doc).items():
            if doc.Strings.GetValue(key) is None:
                store.set_project(doc, key, "")          # so that a title block shows nothing where nothing is known
        back = refresh.put_back(doc, made.notes)
        book = store.read(doc)
        facts = facts or refresh.Facts(doc, say=made.notes.append)
        txn = store.Txn(doc)
        area = numbering.Frame(*numbering.paper(st["size"])).area
        try:
            for kind, title, ds in wanted(book, facts, parts, _gone(doc), section_planes(doc), st.get("plan_cut", lv.CUT_IN)):
                es = prepare(doc, txn, book, facts, kind, ds, area, (scales or {}).get(kind))
                on_sheets(doc, txn, book, kind, title, [e.d for e in es], st, made)
                made.drawings += es
        except Exception:
            txn.back()
            layouts.close(doc, [p.sheet.id for p in made.pages])
            raise
        if made.pages:
            watch.undo_pages(doc, [p.view.MainViewport.Id for p in made.pages])
    made.report = refresh.run(doc, facts=facts, say=say, progress=progress)
    made.report.back = back + made.report.back
    made.notes += made.report.notes
    return made


def add(doc, d, title=None, scale=None, facts=None, say=None, sheet=True):
    """One more drawing. d: a Drawing with its frame or its `ends`; title = of a new sheet for it."""
    made = Made()
    st = store.settings(doc)
    with watch.quiet(), refresh.still(doc):
        back = refresh.put_back(doc, made.notes)
        book = store.read(doc)
        facts = facts or refresh.Facts(doc, say=made.notes.append)
        txn = store.Txn(doc)
        area = numbering.Frame(*numbering.paper(st["size"])).area
        if d.kind == "detail" and not scale:
            w, h = (v / facts.inch for v in d.size())
            scale = _detail_scale(book, d, w, h, area)
        try:
            es = prepare(doc, txn, book, facts, d.kind, [d], area, scale)
            if sheet:
                on_sheets(doc, txn, book, d.kind, title or numbering.SERIES_NAME[numbering.SERIES[d.kind]], [d], st, made, True)
            made.drawings = es
        except Exception:
            txn.back()
            layouts.close(doc, [p.sheet.id for p in made.pages])
            raise
        if made.pages:
            watch.undo_pages(doc, [p.view.MainViewport.Id for p in made.pages])
    made.report = refresh.run(doc, only=[d.id], facts=facts, say=say)
    made.report.back = back + made.report.back
    made.notes += made.report.notes
    return made


def _detail_scale(book, d, w, h, area):
    """The largest usual scale at which a detail takes up to a third of the sheet, and larger than its parent's."""
    p = book.entries.get(d.source.get("of"))
    top = p.d.scale if p is not None else 48.0
    aw, ah = (area[2] - area[0]) * 0.5, (area[3] - area[1]) * 0.6
    for r in numbering.PREFER["detail"]:
        if r < top and numbering.fits(w, h, r, aw, ah):
            return float(r)
    return max(r for r in numbering.PREFER["detail"] if r <= top) if top >= 8 else top


def remove(doc, book, e):
    """Take a drawing out of the set, with its details, section line and everything drawn for it. His own notes on it
    stay. A sheet that is empty afterwards stays too."""
    remember_removed(doc, e.d)
    for p in book.pages:
        for pl in list(p.sheet.placed):
            if pl.drawing == e.id:
                doc.Objects.Delete(p.details[pl.detail], True)
                p.sheet.placed.remove(pl)
    for o in e.lines + e.symbols + list(e.cells.values()) + [x for x in (e.cutline, e.frame) if x is not None]:
        doc.Objects.Delete(o, True)
    book.entries.pop(e.id, None)

