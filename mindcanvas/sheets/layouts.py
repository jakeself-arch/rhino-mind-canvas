"""Sheets: Rhino layouts, the details that show the drawings on them, drawing titles and title blocks.

All of it is ordinary Rhino: a layout can be renamed, moved in the tabs, copied; a detail can be moved, resized or
deleted. The tools read what is there each time.
"""

import json
import math

import System
import Rhino

from .. import docutil, units
from . import glyphs, links, numbering, store, symbols, textsize

G = Rhino.Geometry
D = Rhino.DocObjects
TITLED = "mc.dwg.titled"
TOP = Rhino.Display.DefinedViewportProjection.Top


# -- pages ------------------------------------------------------------------------------------------------------------
def add_page(doc, book, number, title, w, h):
    """A new layout, its tab after the last sheet with a lower number."""
    k = store.page_inch(doc)
    v = doc.Views.AddPageView(numbering.join_name(number, title), w * k, h * k)
    if v is None:
        raise RuntimeError("Rhino could not make a layout")
    for o in v.GetDetailViews() or []:              # some templates start a layout with details
        doc.Objects.Delete(o, True)
    after = [p for p in book.pages if p.sheet.number and numbering.sort_key(p.sheet.number) < numbering.sort_key(number)]
    at = max([p.view.PageNumber for p in after]) + 1 if after else 0
    if v.PageNumber != at:
        v.PageNumber = at
    sh = links.Sheet(str(v.MainViewport.Id), number, title, v.PageNumber, w, h)
    p = store.Page(v, sh)
    book.pages.append(p)
    for q in book.pages:
        q.sheet.order = q.view.PageNumber
    book.pages.sort(key=lambda q: q.sheet.order)
    return p


def close(doc, ids):
    for i in ids:
        v = doc.Views.Find(store.guid(i))
        if v is not None:
            v.Close()


# -- details ------------------------------------------------------------------------------------------------------------
def paper_size(d, inch):
    w, h = d.size()
    return w / (d.scale * inch), h / (d.scale * inch)


def add_detail(doc, txn, page, d, x, y, size=None):
    """Show a drawing on a sheet, its lower left corner at (x, y) inches. size: other than the drawing's own."""
    k = store.page_inch(doc)
    given = paper_size(d, units.inch_scale(doc))
    w, h = size or given
    v = page.view
    o = v.AddDetailView(d.title, G.Point2d(x * k, y * k), G.Point2d((x + w) * k, (y + h) * k), TOP)
    if o is None:
        raise RuntimeError("Rhino could not make a detail")
    txn.log.append(("add", o.Id, None))
    a = o.Attributes.Duplicate()
    a.LayerIndex = store.layer(doc, "Frames")
    a.Name = d.title
    a.SetUserString(store.ID, d.id)
    a.SetUserString(store.PART, store.DETAIL)
    a.SetUserString(store.SIZE, _size(*given))
    a.AddToGroup(docutil.ensure_group(doc, "MC Sheet " + str(o.Id)[:8]))
    doc.Objects.ModifyAttributes(o.Id, a, True)
    aim(doc, v, o.Id, d)
    page.sheet.placed.append(links.Placed(str(o.Id), d.id, (x, y, x + w, y + h), None, d.scale))
    page.details[str(o.Id)] = doc.Objects.FindId(o.Id)
    return doc.Objects.FindId(o.Id)


def _size(w, h):
    return "{:.4f}x{:.4f}".format(w, h)


def _center(d):
    x0, y0, x1, y1 = d.board_crop()
    return G.Point3d(0.5 * (x0 + x1), 0.5 * (y0 + y1), d.board[2])


def off_by(doc, o, d):
    """How far (inches on paper) the drawing's middle is from the middle of its detail, and the scale error."""
    x = o.WorldToPageTransform
    k = store.page_inch(doc)
    c = _center(d)
    p, q = G.Point3d(c), G.Point3d(c.X + d.scale * units.inch_scale(doc), c.Y, c.Z)
    p.Transform(x)
    q.Transform(x)
    r = store.rect_of(o.Geometry, k)
    return math.hypot(p.X / k - 0.5 * (r[0] + r[2]), p.Y / k - 0.5 * (r[1] + r[3])), abs(math.hypot(q.X - p.X, q.Y - p.Y) / k - 1.0)


def aim(doc, view, oid, d, tries=2):
    """Point a detail at its drawing, at scale, and lock it. Rhino takes the camera and the scale in two steps; the
    result is measured, and done again the other way round when it is off."""
    ok = False
    for n in range(tries):
        o = _detail(view, oid)
        o.DetailGeometry.IsProjectionLocked = False
        o.CommitChanges()
        view.SetActiveDetail(oid)
        steps = (_camera, _scale) if n == 0 else (_scale, _camera)
        for step in steps:
            step(doc, _detail(view, oid), d)
        view.SetPageAsActive()
        o = _detail(view, oid)
        far, size = off_by(doc, o, d)
        ok = far < 0.01 and size < 0.002
        if ok:
            break
    o = _detail(view, oid)
    o.DetailGeometry.IsProjectionLocked = True
    o.CommitChanges()
    if not ok:
        raise RuntimeError("'{}' does not sit right in its detail ({:.3f} in. off, scale off by {:.1%})".format(d.title, far, size))


def _detail(view, oid):
    for o in view.GetDetailViews() or []:
        if o.Id == oid:
            return o
    raise RuntimeError("the detail is gone")


def _camera(doc, o, d):
    vp = o.Viewport
    vp.ConstructionGridVisible = vp.ConstructionAxesVisible = vp.WorldAxesVisible = False
    c = _center(d)
    vp.SetCameraLocations(c, G.Point3d(c.X, c.Y, c.Z + 100.0 * units.inch_scale(doc)))
    o.CommitViewportChanges()


def _scale(doc, o, d):
    """In the units of the model and the page: while redraw is off Rhino takes the two lengths as they are, and a scale
    given in inches comes out 12 times off in a model in feet."""
    o.DetailGeometry.SetScale(d.scale * units.inch_scale(doc), doc.ModelUnitSystem, store.page_inch(doc), doc.PageUnitSystem)
    o.CommitChanges()


def reseat(doc, txn, page, placed, d):
    """The drawing's crop or scale changed: its detail takes the new size (from its middle; a schedule from its top
    left corner), unless he gave it a size of his own. Returns True when it changed."""
    o = page.details.get(placed.detail)
    w, h = paper_size(d, units.inch_scale(doc))
    r = placed.rect
    now = (r[2] - r[0], r[3] - r[1])
    given = store.text(o, store.SIZE)
    if given == _size(w, h) and abs(now[0] - w) < 0.005 and abs(now[1] - h) < 0.005:
        if off_by(doc, o, d)[0] > 0.01 and o.DetailGeometry.IsProjectionLocked:
            aim(doc, page.view, o.Id, d)          # the crop moved and kept its size
            return True
        return False
    if given != _size(*now) and not _near_size(given, now):
        return False                              # resized by hand
    k = store.page_inch(doc)
    if d.table:
        fix = (r[0], r[3])
    else:
        fix = (0.5 * (r[0] + r[2]), 0.5 * (r[1] + r[3]))
    plane = G.Plane(G.Point3d(fix[0] * k, fix[1] * k, 0), G.Vector3d.ZAxis)
    x = G.Transform.Scale(plane, w / now[0], h / now[1], 1.0)
    locked = o.DetailGeometry
    locked.IsProjectionLocked = False
    o.CommitChanges()
    txn.move(o, x)
    o = _detail(page.view, o.Id)
    a = o.Attributes.Duplicate()
    a.SetUserString(store.SIZE, _size(w, h))
    txn.modify(o, a)
    aim(doc, page.view, o.Id, d)
    o = _detail(page.view, o.Id)
    page.details[placed.detail] = o
    placed.rect = store.rect_of(o.Geometry, k)
    placed.scale = d.scale
    return True


def _near_size(given, now):
    try:
        w, h = (float(v) for v in (given or "").split("x"))
    except ValueError:
        return False
    return abs(w - now[0]) < 0.01 and abs(h - now[1]) < 0.01


# -- titles ---------------------------------------------------------------------------------------------------------------
def title_wants(placed, d, number):
    """A drawing's title under its detail; plans get a north arrow."""
    if d.table:
        return []
    r = placed.rect
    key = "title|" + placed.detail
    p = (r[0], r[1] - 0.36)
    label = numbering.scale_label(d.scale)
    title = d.title.upper()
    L = 2 * glyphs.R + 0.14 + max(textsize.width(title, 0.15) * 1.08, textsize.width(label, glyphs.SMALL)) + 0.25
    L = max(L, min(3.5, r[2] - r[0]))
    out = [symbols.Want(key, glyphs.SYMBOLS["MC Drawing Title"], {"Number": str(number or "-"), "Title": title, "Scale": label}, (r[0], r[1]), [p]),
           symbols.Want(key + "|line", pts=[(p[0] + 2 * glyphs.R, p[1]), (p[0] + L, p[1])], anchor=p, layer="Titles", follow=key)]
    if d.kind in ("plan", "roof_plan") and r[2] - r[0] > L + 1.0:
        out.append(symbols.Want(key + "|north", glyphs.SYMBOLS["MC North"], {}, (r[0], r[1]), [(r[2] - 0.35, r[1] - 0.4)]))
    return out


def titles(doc, txn, book, page, restore=False):
    """Bring the titles of a sheet's drawings in line. Returns the number of changes."""
    n = 0
    nums = links.number_drawings(page.sheet, book.tables())
    k = store.page_inch(doc)
    mine = {}
    for o in page.symbols:
        if store.text(o, store.PART) == store.TITLE:
            mine.setdefault((store.text(o, store.KEY) or "||").split("|")[1], []).append(o)
    for pl in page.sheet.placed:
        e = book.entries.get(pl.drawing)
        objs = mine.pop(pl.detail, [])
        o = page.details[pl.detail]
        num = nums.get(pl.detail)
        a = None
        if num != pl.number and num is not None:
            a = o.Attributes.Duplicate()
            a.SetUserString(store.NUMBER, str(num))
            pl.number = num
        if e is not None and not e.d.table:
            raw = o.Attributes.GetUserString(TITLED)
            known = json.loads(raw) if raw else []
            sp = symbols.Space(doc, k, (0.0, 0.0, 0.0), e.id, store.TITLE, page.view)
            g = docutil.ensure_group(doc, "MC Sheet " + pl.detail[:8])
            known, c = symbols.sync(sp, txn, title_wants(pl, e.d, num), objs, known, restore=restore, group=g)
            n += c
            new = json.dumps(known)
            if new != (raw or ""):
                a = a or o.Attributes.Duplicate()
                a.SetUserString(TITLED, new)
        if a is not None:
            txn.modify(o, a)
            page.details[pl.detail] = doc.Objects.FindId(o.Id)
            n += 1
    for objs in mine.values():                       # their detail was deleted
        for o in objs:
            txn.delete(o)
            n += 1
    return n


# -- title blocks -------------------------------------------------------------------------------------------------------------
ALIASES = {
    "Sheet number": ("sheetnumber", "sheetno", "sheet", "number", "no", "sheetnum", "drawingnumber", "dwgno", "pagenumber"),
    "Sheet title": ("sheettitle", "sheetname", "title", "drawingtitle", "drawingname", "pagename", "description"),
    "Project name": ("projectname", "project", "job", "jobname", "projecttitle"),
    "Project address": ("projectaddress", "address", "location", "site"),
    "Client": ("client", "clientname", "owner"),
    "Drawn by": ("drawnby", "drawn", "by", "author"),
    "Issue date": ("issuedate", "date", "issued", "issue"),
}
_BY_ALIAS = dict((a, k) for k, xs in ALIASES.items() for a in xs)


def field_of(key):
    """Which of ours an attribute key of his block means, or None."""
    return _BY_ALIAS.get("".join(c for c in (key or "").lower() if c.isalnum()))


def block_keys(idef):
    try:
        return [f.Key for f in Rhino.Runtime.TextFields.GetInstanceAttributeFields(idef) or []]
    except Exception:
        return []


def block_values(doc, idef, sheet):
    """{attribute key of the block: text} for a sheet."""
    ours = dict(store.project(doc))
    ours["Sheet number"], ours["Sheet title"] = sheet.number, sheet.title
    out = {"Sheet number": sheet.number, "Sheet title": sheet.title}
    for k in block_keys(idef):
        f = field_of(k)
        if f is not None and ours.get(f):
            out[k] = ours[f]
    return out


def title_block_index(doc, name, w, h):
    """The block for a sheet of w x h: his, or the plain one."""
    if name:
        idef = doc.InstanceDefinitions.Find(name)
        if idef is not None and not idef.IsDeleted:
            return idef.Index
    return symbols.block(doc, glyphs.title_block(w, h))


def _def_box(idef):
    bb = G.BoundingBox.Empty
    for o in idef.GetObjects() or []:
        bb.Union(o.Geometry.GetBoundingBox(True))
    return bb


def fit(doc, idef, sheet):
    """The transform that lays a title block on a sheet: as drawn, or made to fit when it was drawn in other units,
    its lower left corner on the sheet's."""
    k = store.page_inch(doc)
    if idef.Name.startswith("MC Title Block"):
        return G.Transform.Scale(G.Point3d.Origin, k)
    bb = _def_box(idef)
    f = numbering.unit_guess(bb.Max.X - bb.Min.X, sheet.w * k) or (sheet.w * k / (bb.Max.X - bb.Min.X) if bb.IsValid and bb.Max.X > bb.Min.X else 1.0)
    # drawn with its corner at 0, 0 it stays so; else its corner goes there
    at = G.Point3d.Origin if abs(bb.Min.X) < 0.1 * (bb.Max.X - bb.Min.X) and abs(bb.Min.Y) < 0.1 * (bb.Max.X - bb.Min.X) else bb.Min
    return G.Transform.Scale(G.Point3d.Origin, f) * G.Transform.Translation(G.Point3d.Origin - at)


def title_block(doc, txn, page, name, swap=False):
    """Put the title block on a sheet, or bring its texts in line. One he deleted stays away (swap puts it back)."""
    sh = page.sheet
    vp = page.view.MainViewport
    for key, v in (("Sheet number", sh.number), ("Sheet title", sh.title)):
        if (vp.GetUserString(key) or "") != v:
            vp.SetUserString(key, v)              # for %<LayoutUserText("Sheet number")>% in texts of his own
    old = [o for o in page.symbols if store.text(o, store.PART) == store.BLOCK]
    if old and not swap:
        n = 0
        for o in old:
            n += 1 if symbols.refresh_texts(doc, txn, o, block_values(doc, o.InstanceDefinition, sh)) else 0
        return n
    if not swap and vp.GetUserString("mc.block") == "1":
        return 0
    idx = title_block_index(doc, name, sh.w, sh.h)
    idef = doc.InstanceDefinitions[idx]
    a = store.on_page(store.attributes(doc, "Title block", sh.id, store.BLOCK, "block"), page.view)
    a.DisplayOrder = -1
    for k, v in block_values(doc, idef, sh).items():
        a.SetUserString(k, v or " ")
    for o in old:
        txn.delete(o)
        page.symbols.remove(o)
    i = txn.add_block(idx, fit(doc, idef, sh), a)
    page.symbols.append(doc.Objects.FindId(i))
    vp.SetUserString("mc.block", "1")
    return 1


def block_from_file(doc, path, name=None):
    """A title block from a .3dm file: everything in it becomes one block. Returns (block name, objects left out)."""
    import os
    f = Rhino.FileIO.File3dm.Read(path)
    if f is None:
        raise RuntimeError("'{}' could not be read as a Rhino file.".format(os.path.basename(path)))
    name = name or os.path.splitext(os.path.basename(path))[0]
    base, n = name, 2
    while doc.InstanceDefinitions.Find(name) is not None:
        name = "{} {}".format(base, n)
        n += 1
    layer = store.layer(doc, "Title block")
    geoms, attrs, left = [], [], 0
    for o in f.Objects:
        g = o.Geometry
        if g is None or isinstance(g, (G.InstanceReferenceGeometry, G.DetailView)):
            left += 1
            continue
        a = o.Attributes.Duplicate()
        L = f.AllLayers.FindIndex(a.LayerIndex)
        if L is not None and a.PlotWeightSource == D.ObjectPlotWeightSource.PlotWeightFromLayer:
            a.PlotWeightSource, a.PlotWeight = D.ObjectPlotWeightSource.PlotWeightFromObject, L.PlotWeight
        a.LayerIndex = layer
        a.Space = D.ActiveSpace.ModelSpace
        a.ViewportId = System.Guid.Empty
        geoms.append(g)
        attrs.append(a)
    if not geoms:
        raise RuntimeError("There is nothing to use in '{}'{}.".format(os.path.basename(path), ": explode its blocks first" if left else ""))
    if doc.InstanceDefinitions.Add(name, "Title block from " + os.path.basename(path), G.Point3d.Origin, geoms, attrs) < 0:
        raise RuntimeError("Rhino could not make a block from '{}'.".format(os.path.basename(path)))
    return name, left


def rename(doc, page, number, title):
    page.view.PageName = numbering.join_name(number, title)
    page.sheet.number, page.sheet.title = number, title


# -- the cover ---------------------------------------------------------------------------------------------------------------
def cover_title(doc, txn, page):
    f = numbering.Frame(page.sheet.w, page.sheet.h)
    sp = symbols.Space(doc, store.page_inch(doc), (0.0, 0.0, 0.0), page.sheet.id, "cover", page.view)
    w = symbols.Want("cover", glyphs.SYMBOLS["MC Cover Title"], {}, (f.area[0], f.area[3]), [(f.area[0], f.area[3] - 0.6)])
    symbols.sync(sp, txn, [w], [], [])
