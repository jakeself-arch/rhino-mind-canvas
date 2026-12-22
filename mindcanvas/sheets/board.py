"""Linework, texts and tables on a drawing's board: only what differs is touched.

Every line carries its key (diff.py) and the layer it was drawn on, so what he changed by hand can be told
from what the tool drew: another layer, weight, color or linetype is a look that goes on to the line that
replaces it; a line he reshaped is his from then on and is never deleted by a refresh."""

import Rhino

from .. import units
from ..drawing import patterns
from . import diff, store, textsize

G = Rhino.Geometry
D = Rhino.DocObjects

# larger = in front. All below 0, so dimensions and notes he puts on a drawing (0) are never covered by a fill.
ORDER = {"Ground dots": -20, "Beyond": -19, "Edges": -18, "Hidden": -18, "Outline": -17, "People and plants": -17, "Door swings": -17,
         "White fill": -10, "Black fill": -10, "Grey fill": -10, "Cut hatch": -9, "Cut layers": -8, "Cut": -7}
CS, LS, WS = D.ObjectColorSource, D.ObjectLinetypeSource, D.ObjectPlotWeightSource


def _k(doc, d):
    """Model units per inch on paper."""
    return d.scale * units.inch_scale(doc)


# -- lines -------------------------------------------------------------------------------------------------------
def curve(pts):
    return G.LineCurve(pts[0], pts[1]) if len(pts) == 2 else G.PolylineCurve(pts)


def geometry(doc, d, item):
    """[geometry] of an item on the board."""
    k, b = _k(doc, d), d.board
    T = lambda q: [G.Point3d(b[0] + x * k, b[1] + y * k, b[2]) for x, y in q]
    if item.kind != diff.FILL:
        return [curve(T(item.pts))]
    # flat on the world plane, then moved: Rhino reads the curves as measured from the plane's origin, so a plane on
    # the board would lay the fill twice as far out
    loops = [G.PolylineCurve([G.Point3d(x * k, y * k, 0.0) for x, y in lp]) for lp in item.loops]
    h = G.Hatch.Create(G.Plane.WorldXY, loops[0], loops[1:], patterns.index(doc, "Solid"), 0.0, 1.0)
    if h is None:
        return []
    h.Transform(G.Transform.Translation(b[0], b[1], b[2]))
    return [h]


def _points(crv):
    ok, pl = crv.TryGetPolyline()
    if ok:
        return list(pl)
    if crv.IsLinear(1e-6):
        return [crv.PointAtStart, crv.PointAtEnd]
    return None


def shape_key(doc, d, obj, layer_name, scale=None):
    """(the key an object would have now, its points); None when its shape can't be told (then it counts as changed).
    scale = the one it was drawn for."""
    k, b = (scale or d.scale) * units.inch_scale(doc), d.board
    T = lambda ps: [((p.X - b[0]) / k, (p.Y - b[1]) / k) for p in ps]
    g = obj.Geometry
    if isinstance(g, G.Hatch):
        loops = [_points(c) for c in list(g.Get3dCurves(True)) + list(g.Get3dCurves(False))]
        if any(lp is None for lp in loops):
            return None, None
        loops = [T(lp) for lp in loops]
        return diff.key(diff.FILL, layer_name, loops), None
    if not isinstance(g, G.Curve):
        return None, None
    ps = _points(g)
    if ps is None:
        return None, None
    pts = T(ps)
    return diff.key(diff.LOOP if g.IsClosed and len(pts) > 2 else diff.LINE, layer_name, [pts]), pts


def look(doc, obj, layer_name):
    """What was changed on a line by hand, as a dict."""
    a = obj.Attributes
    out = {}
    home = store.layer(doc, layer_name)
    if a.LayerIndex != home:
        out["layer"] = a.LayerIndex
    if a.ColorSource != CS.ColorFromLayer:
        out["color"] = (a.ColorSource, a.ObjectColor)
    if a.PlotColorSource != D.ObjectPlotColorSource.PlotColorFromLayer:
        out["ink"] = (a.PlotColorSource, a.PlotColor)
    if a.PlotWeightSource != WS.PlotWeightFromLayer:
        out["pen"] = (a.PlotWeightSource, a.PlotWeight)
    if a.LinetypeSource != LS.LinetypeFromLayer:
        out["type"] = (a.LinetypeSource, a.LinetypeIndex)
    return out


def wear(a, lk):
    if "layer" in lk:
        a.LayerIndex = lk["layer"]
    if "color" in lk:
        a.ColorSource, a.ObjectColor = lk["color"]
    if "ink" in lk:
        a.PlotColorSource, a.PlotColor = lk["ink"]
    if "pen" in lk:
        a.PlotWeightSource, a.PlotWeight = lk["pen"]
    if "type" in lk:
        a.LinetypeSource, a.LinetypeIndex = lk["type"]
    return a


def _key_of(obj):
    raw = store.text(obj, store.KEY) or ""
    k, _, layer_name = raw.partition("/")
    return k, layer_name


def there(doc, e):
    out = []
    was = e.state.get("scale") or e.d.scale
    for o in e.lines:
        k, layer_name = _key_of(o)

        def read(obj, k=k, layer_name=layer_name):
            now, pts = shape_key(doc, e.d, obj, layer_name, was)
            if pts and was != e.d.scale:
                pts = [(x * was / e.d.scale, y * was / e.d.scale) for x, y in pts]
            return now or "?", look(doc, obj, layer_name), pts
        out.append(diff.There(o, k, layer=layer_name, read=read))
    return out


def plan(doc, e, items, rescaled=False):
    """What has to change. rescaled: the drawing's scale is another one, so nothing on paper compares."""
    return diff.compare(items, there(doc, e), None if rescaled else e.state.get("keys"), e.state.get("removed", ()))


def apply(doc, txn, e, items, pl):
    """Carry out a plan. Returns the number of objects that changed."""
    n = 0
    for t in pl.release:
        a = t.ref.Attributes.Duplicate()
        for key in (store.ID, store.PART, store.KEY):
            a.DeleteUserString(key)
        txn.modify(t.ref, a)
        n += 1
    for t in pl.delete:
        txn.delete(t.ref)
        n += 1
    base = {}
    for it, lk in pl.add:
        a = base.get(it.layer)
        if a is None:
            a = base[it.layer] = store.attributes(doc, it.layer, e.id, store.LINE)
            a.DisplayOrder = ORDER.get(it.layer, 0)
        if lk:
            a = wear(a.Duplicate(), lk)
        a.SetUserString(store.KEY, it.key + "/" + it.layer)
        for g in geometry(doc, e.d, it):
            txn.add(g, a)
            n += 1
    e.state["keys"] = sorted(set(it.key for it in items) - pl.removed)
    e.state["removed"] = sorted(pl.removed)
    return n


def moved(doc, txn, e, by):
    """The board of a drawing is somewhere else (he moved its frame): take everything along."""
    x = G.Transform.Translation(by[0], by[1], by[2])
    for o in e.lines + e.symbols + list(e.cells.values()):
        txn.move(o, x)


# -- texts -------------------------------------------------------------------------------------------------------
STYLE = "MC Drawing Set"
HOUSE_STYLE = "On the sheet"             # the house starter's style for texts on paper (library/house.json)


def dimstyle(doc):
    """The annotation style of the set's texts: scale 1, Arial. The house starter's own for sheets when the file has
    it, else one made here, once; what he changes on it stays."""
    for name in (STYLE, HOUSE_STYLE):
        s = doc.DimStyles.FindName(name)
        if s is not None and not s.IsDeleted:
            return s
    ds = D.DimensionStyle()
    if hasattr(ds, "UnitSystem"):            # Rhino 8.36 and later: what the lengths below are measured in
        ds.UnitSystem = doc.ModelUnitSystem
    ds.Name = STYLE
    ds.DimensionScale = 1.0
    ds.TextHeight = 0.125 * units.inch_scale(doc)
    ds.DrawTextMask = False
    f = D.Font.FromQuartetProperties(textsize.FONT, False, False)
    if f is not None:
        ds.Font = f
    ds.ClearAllFieldOverrides()              # else the style is saved as an override of nothing and gone when the file is opened
    i = doc.DimStyles.Add(ds, False)
    return doc.DimStyles.FindIndex(i)


H = {"left": D.TextHorizontalAlignment.Left, "center": D.TextHorizontalAlignment.Center, "right": D.TextHorizontalAlignment.Right}
VA = D.TextVerticalAlignment


def make_text(doc, text, p, h, align="left", bold=False, valign=None):
    """A text whose capitals are h high (model units), anchored at the middle of its first line."""
    if valign is None:                       # Rhino puts the foot of the first line on the point, not its middle
        p = (p[0], p[1] - 0.5 * h) + tuple(p[2:])
    plane = G.Plane(G.Point3d(p[0], p[1], p[2] if len(p) > 2 else 0.0), G.Vector3d.XAxis, G.Vector3d.YAxis)
    t = G.TextEntity.Create(text or " ", plane, dimstyle(doc), False, 0.0, 0.0)
    t.TextHeight = h
    t.TextHorizontalAlignment = H[align]
    t.TextVerticalAlignment = valign if valign is not None else VA.MiddleOfTop
    if bold:
        f = D.Font.FromQuartetProperties(textsize.FONT, True, False)
        if f is not None:
            t.Font = f
    return t


def plain(obj):
    return (obj.Geometry.PlainText or "").replace("\r\n", "\n").replace("\r", "\n")


# -- tables ------------------------------------------------------------------------------------------------------
def shown_cells(e):
    """{cell id: text that stands there now}, headings included ("#head|3")."""
    return dict((cid, plain(o)) for cid, o in e.cells.items() if cid)


def cell_id(cell, n):
    return cell.id if cell.id is not None else "#head|{}".format(n)


def table_items(lay):
    return [diff.Item(diff.LINE, "Schedule rules" if w == "heavy" else "Schedules", [(x0, y0), (x1, y1)])
            for x0, y0, x1, y1, w in lay.lines]


def draw_cells(doc, txn, e, lay, heads):
    """Texts of a table: changed in place, so a cell he moved, recolored or enlarged keeps that. An empty cell
    holds a space, so that there is something to type into. heads = {"#head|n": text} typed over. Returns ({cell id: text}, number of changes)."""
    k = units.inch_scale(doc)
    b = e.d.board
    baked, n, h = {}, 0, 0
    old = e.state.get("at", {})
    at = {}
    seen = set()
    for c in lay.cells:
        cid = cell_id(c, h)
        if c.id is None:
            h += 1
        text = heads.get(cid, c.text)
        baked[cid] = c.text
        at[cid] = [round(c.x, 4), round(c.y, 4)]
        seen.add(cid)
        o = e.cells.get(cid)
        if o is None:
            a = store.attributes(doc, "Schedules", e.id, store.CELL, cid)
            i = txn.add(make_text(doc, text, (b[0] + c.x * k, b[1] + c.y * k, b[2]), c.h * k, c.align, c.bold), a)
            e.cells[cid] = doc.Objects.FindId(i)
            n += 1
            continue
        if _flat(plain(o)) != _flat(text) or ("\n" in text) != ("\n" in plain(o)):
            g = o.Geometry.Duplicate()
            g.PlainText = text or " "
            txn.replace(o, g)
            o = e.cells[cid] = doc.Objects.FindId(o.Id)
            n += 1
        was = old.get(cid)
        if was is not None and (abs(was[0] - c.x) > 1e-4 or abs(was[1] - c.y) > 1e-4):
            txn.move(o, G.Transform.Translation((c.x - was[0]) * k, (c.y - was[1]) * k, 0.0))
            e.cells[cid] = doc.Objects.FindId(o.Id)
            n += 1
    for cid in [i for i in e.cells if i not in seen]:
        txn.delete(e.cells.pop(cid))
        n += 1
    e.state["at"] = at
    return baked, n


def _flat(t):
    return " ".join((t or "").split())
