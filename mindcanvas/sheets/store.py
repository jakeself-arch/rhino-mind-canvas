"""Drawings and sheets in the Rhino document.

Everything a drawing needs is on ordinary Rhino objects, as user text, so it is saved with the model, undone
with Ctrl+Z and never out of step with a list kept somewhere else:

    a frame      a rectangle around the drawing's place in the model (never prints): the definition
                 (mc.dwg.def) and what the last refresh left there (mc.dwg.state)
    its parts    linework, tags, callouts, cells: mc.dwg = the drawing's id, mc.dwg.part = what it is
    a detail     a normal Rhino detail on a layout, mc.dwg = the drawing it shows
    a sheet      any layout whose name starts with a sheet number

`read(doc)` collects them in one pass. Txn makes the changes of one step and can take all of them back.
"""

import base64
import json
import zlib

import System
import Rhino

from .. import docutil, units
from . import links, numbering
from .model import Drawing

G = Rhino.Geometry
D = Rhino.DocObjects

ROOT = "MindCanvas Drawing Set"         # starts like MCDrawing's own layers, which the drawing engine leaves out
ID, PART, KEY, DEF, STATE = "mc.dwg", "mc.dwg.part", "mc.dwg.key", "mc.dwg.def", "mc.dwg.state"
FRAME, LINE, SYMBOL, CELL, CUTLINE, DETAIL, TITLE, BLOCK = ("frame", "line", "symbol", "cell", "cutline", "detail", "title", "block")
NUMBER, SIZE = "mc.dwg.number", "mc.dwg.size"        # on a detail: its number on the sheet, the size it was given
SECTION = "mindcanvas.sheets"

# layer: (pen in mm, what is on it). -1 never prints. The weights are only written when the layer is made, so a
# weight, color or linetype changed in Rhino's layer panel stays.
LAYERS = {
    "Cut": 0.50, "Cut layers": 0.18, "Cut hatch": 0.09, "Outline": 0.30, "Edges": 0.18, "Beyond": 0.13, "Hidden": 0.13,
    "Door swings": 0.13, "People and plants": 0.13, "Ground dots": 0.13, "White fill": 0.0, "Black fill": 0.0, "Grey fill": 0.0,
    "Callouts": 0.25, "Tags": 0.18, "Titles": 0.25, "Schedules": 0.18, "Schedule rules": 0.35, "Title block": 0.35,
    "Section lines": -1.0, "Frames": -1.0,
}
COLOR = {"White fill": (255, 255, 255), "Grey fill": (165, 165, 165), "Section lines": (236, 0, 140), "Frames": (170, 170, 170)}


MODEL_LAYERS = ("Section lines",)          # these are seen in the model; the rest only on sheets


def layer_path(name):
    return (docutil.ROOT_LAYER + "::_" + name) if name in MODEL_LAYERS else ROOT + "::" + name


def layer(doc, name):
    path = layer_path(name)
    idx = doc.Layers.FindByFullPath(path, -1)
    if idx >= 0:
        return idx
    idx = docutil.ensure_layer(doc, path)
    L = doc.Layers[idx]
    c = System.Drawing.Color.FromArgb(*COLOR.get(name, (0, 0, 0)))
    L.Color, L.PlotColor, L.PlotWeight = c, c, LAYERS[name]
    if name == "Hidden":
        lt = linetype(doc, "Hidden")
        if lt >= 0:
            L.LinetypeIndex = lt
    doc.Layers.Modify(L, idx, True)
    return idx


def linetype(doc, name):
    i = doc.Linetypes.Find(name)
    if i < 0:
        doc.Linetypes.LoadDefaultLinetypes()
        i = doc.Linetypes.Find(name)
    return i


def text(obj, key):
    return obj.Attributes.GetUserString(key) or None


def guid(x):
    return x if isinstance(x, System.Guid) else System.Guid(str(x))


# -- settings --------------------------------------------------------------------------------------------------
DEFAULTS = {"size": numbering.DEFAULT_SIZE, "numbers": "A-101", "letter": "A", "block": "", "plan_cut": 48.0}
PROJECT = ("Project name", "Project address", "Client", "Drawn by", "Issue date")


def settings(doc):
    out = dict(DEFAULTS)
    raw = doc.Strings.GetValue(SECTION, "settings")
    if raw:
        try:
            out.update(json.loads(raw))
        except ValueError:
            pass
    return out


def save_settings(doc, **changes):
    s = settings(doc)
    s.update(changes)
    doc.Strings.SetString(SECTION, "settings", json.dumps(s, sort_keys=True))
    return s


def known_marks(doc, kind):
    raw = doc.Strings.GetValue(SECTION, "marks." + kind)
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        return {}


def save_marks(doc, kind, table):
    raw = json.dumps(table, sort_keys=True)
    if (doc.Strings.GetValue(SECTION, "marks." + kind) or "{}") != raw:
        doc.Strings.SetString(SECTION, "marks." + kind, raw)


def undone(doc):
    """{layout id: {name, w, h, order, block}} of the layouts that an Undo closed (recover.py)."""
    raw = doc.Strings.GetValue(SECTION, "undone")
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        return {}


def note_undone(doc, views):
    k = page_inch(doc)
    rec = undone(doc)
    for v in views:
        rec[str(v.MainViewport.Id)] = {"name": v.PageName, "w": round(v.PageWidth / k, 4), "h": round(v.PageHeight / k, 4),
                                       "order": v.PageNumber, "block": v.MainViewport.GetUserString("mc.block") or ""}
    while len(rec) > 200:
        rec.pop(next(iter(rec)))
    doc.Strings.SetString(SECTION, "undone", json.dumps(rec))


def project(doc):
    return dict((k, (doc.Strings.GetValue(k) or "").strip()) for k in PROJECT)


def set_project(doc, key, value):
    """Rhino's own Document User Text: a title block of any make can show it with %<DocumentText("Client")>%."""
    doc.Strings.SetString(key, value or " ")


# -- state -----------------------------------------------------------------------------------------------------
def pack_state(state):
    raw = json.dumps(state, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "z1:" + base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def unpack_state(raw):
    if not raw:
        return {}
    try:
        return json.loads(zlib.decompress(base64.b64decode(raw[3:])).decode("utf-8")) if raw.startswith("z1:") else json.loads(raw)
    except Exception:
        return {}


class Entry(object):
    """A drawing in the document: its definition, its frame object, state and the objects that belong to it."""

    def __init__(self, drawing, frame, state):
        self.d, self.frame, self.state = drawing, frame, state
        self.lines, self.symbols, self.cells, self.cutline = [], [], {}, None

    @property
    def id(self):
        return self.d.id


class Page(object):
    """A layout: its links.Sheet and the Rhino objects behind it."""

    def __init__(self, view, sheet):
        self.view, self.sheet = view, sheet
        self.details = {}            # detail id -> object
        self.symbols = []            # titles and title block


class Book(object):
    def __init__(self, doc):
        self.doc = doc
        self.entries, self.pages = {}, []
        self.double = []             # frames copied by hand: a second drawing with the same id

    @property
    def sheets(self):
        return [p.sheet for p in self.pages]

    @property
    def drawings(self):
        return [e.d for e in self.entries.values()]

    def page(self, sheet_id):
        for p in self.pages:
            if p.sheet.id == sheet_id:
                return p
        return None

    def tables(self):
        return set(i for i, e in self.entries.items() if e.d.table)

    def places(self):
        return links.places(self.sheets, self.tables())

    def by_source(self, **want):
        for e in self.entries.values():
            if all(e.d.source.get(k) == v for k, v in want.items()):
                return e
        return None


def page_inch(doc):
    """Page units per inch."""
    return Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Inches, doc.PageUnitSystem)


def rect_of(geom, k):
    bb = geom.GetBoundingBox(True)
    return (bb.Min.X / k, bb.Min.Y / k, bb.Max.X / k, bb.Max.Y / k)


def detail_ratio(doc, detail):
    """Model size / paper size a detail shows, None for a perspective."""
    try:
        r = detail.DetailGeometry.PageToModelRatio
    except Exception:
        return None
    return 1.0 / r if r else None           # Rhino's ratio has no units: 1/48 at a quarter inch to the foot, in any model


def read_pages(doc):
    out = []
    k = page_inch(doc)
    for v in doc.Views.GetPageViews() or []:
        number, title = numbering.split_name(v.PageName)
        sh = links.Sheet(str(v.MainViewport.Id), number, title, v.PageNumber, v.PageWidth / k, v.PageHeight / k)
        p = Page(v, sh)
        for o in v.GetDetailViews() or []:
            did = text(o, ID)
            if not did:
                continue
            n = text(o, NUMBER)
            p.details[str(o.Id)] = o
            sh.placed.append(links.Placed(str(o.Id), did, rect_of(o.Geometry, k), int(n) if n and n.isdigit() else None,
                                          detail_ratio(doc, o)))
        out.append(p)
    return sorted(out, key=lambda p: p.sheet.order)


def read(doc):
    b = Book(doc)
    b.pages = read_pages(doc)
    by_page = dict((p.sheet.id, p) for p in b.pages)
    rest = []
    for o in doc.Objects.FindByUserString(ID, "*", False) or []:
        if o.IsDeleted:
            continue
        part = text(o, PART)
        if part == FRAME:
            try:
                d = Drawing.from_json(text(o, DEF))
            except (TypeError, ValueError):
                continue
            if d.id in b.entries:
                b.double.append(o)
            else:
                b.entries[d.id] = Entry(d, o, unpack_state(text(o, STATE)))
        elif part in (TITLE, BLOCK):
            p = by_page.get(str(o.Attributes.ViewportId))
            if p is not None:
                p.symbols.append(o)
        elif part != DETAIL:
            rest.append((o, part))
    for o, part in rest:
        e = b.entries.get(text(o, ID))
        if e is None:
            continue
        if part == LINE:
            e.lines.append(o)
        elif part == SYMBOL:
            e.symbols.append(o)
        elif part == CELL:
            e.cells[text(o, KEY)] = o
        elif part == CUTLINE:
            e.cutline = o
    return b


# -- changes ---------------------------------------------------------------------------------------------------
def attributes(doc, layer_name, did, part, key=None):
    a = D.ObjectAttributes()
    a.LayerIndex = layer(doc, layer_name)
    a.SetUserString(ID, did)
    a.SetUserString(PART, part)
    if key is not None:
        a.SetUserString(KEY, key)
    return a


def on_page(a, page_view):
    a.Space = D.ActiveSpace.PageSpace
    a.ViewportId = page_view.MainViewport.Id
    return a


class Txn(object):
    """The document changes of one step. `back()` takes them back in reverse, so a drawing that fails halfway
    is what it was before."""

    def __init__(self, doc):
        self.doc, self.log = doc, []

    def add(self, geom, attrs):
        O = self.doc.Objects
        if isinstance(geom, G.Hatch):
            i = O.AddHatch(geom, attrs)
        elif isinstance(geom, G.TextEntity):
            i = O.AddText(geom, attrs)
        elif isinstance(geom, G.Curve):
            i = O.AddCurve(geom, attrs)
        else:
            i = O.Add(geom, attrs)
        return self._added(i, attrs)

    def add_block(self, index, xform, attrs):
        return self._added(self.doc.Objects.AddInstanceObject(index, xform, attrs), attrs)

    def _added(self, i, attrs):
        if i == System.Guid.Empty:
            raise RuntimeError("Rhino could not add an object to the drawing")
        if attrs.Space == D.ActiveSpace.ModelSpace:
            docutil.in_model(self.doc, i)
        self.log.append(("add", i, None))
        return i

    def delete(self, obj):
        if self.doc.Objects.Delete(obj, True):
            self.log.append(("delete", obj.Id, obj))
            return True
        return False

    def modify(self, obj, attrs):
        old = obj.Attributes.Duplicate()
        self.doc.Objects.ModifyAttributes(obj.Id, attrs, True)
        self.log.append(("modify", obj.Id, old))

    def replace(self, obj, geom):
        old = obj.Geometry.Duplicate()
        if isinstance(geom, G.TextEntity):
            self.doc.Objects.Replace(obj.Id, geom)
        elif isinstance(geom, G.Curve):
            self.doc.Objects.Replace(obj.Id, geom)
        else:
            raise TypeError("replace: {}".format(type(geom)))
        self.log.append(("replace", obj.Id, old))

    def move(self, obj, xform):
        """In place: the object keeps its id."""
        self.doc.Objects.Transform(obj.Id, xform, True)
        ok, back = xform.TryGetInverse()
        self.log.append(("move", obj.Id, back))

    def back(self):
        bad = 0
        for what, i, x in reversed(self.log):
            try:
                if what == "add":
                    o = self.doc.Objects.FindId(i)
                    if o is not None:
                        self.doc.Objects.Delete(o, True)
                elif what == "delete":
                    self.doc.Objects.Undelete(x)
                elif what == "modify":
                    self.doc.Objects.ModifyAttributes(i, x, True)
                elif what == "replace":
                    self.doc.Objects.Replace(i, x)
                elif what == "move":
                    self.doc.Objects.Transform(i, x, True)
            except Exception:
                bad += 1
        self.log = []
        return bad


def frame_curve(d):
    x0, y0, x1, y1 = d.board_crop()
    z = d.board[2]
    return G.PolylineCurve([G.Point3d(x0, y0, z), G.Point3d(x1, y0, z), G.Point3d(x1, y1, z), G.Point3d(x0, y1, z), G.Point3d(x0, y0, z)])


def add_drawing(doc, txn, d):
    a = attributes(doc, "Frames", d.id, FRAME)
    a.Name = d.title
    a.SetUserString("mc.kind", "drawing")
    a.SetUserString(DEF, d.to_json())
    i = txn.add(frame_curve(d), a)
    return Entry(d, doc.Objects.FindId(i), {})


def save(doc, txn, e):
    """Write a drawing's definition and state on its frame, when they changed."""
    cur = text(e.frame, DEF)
    new, st = e.d.to_json(), pack_state(e.state)
    if cur is None or cur != new:
        try:
            old = Drawing.from_json(cur) if cur else None
        except ValueError:
            old = None
        if old is None or old.board_crop() != e.d.board_crop():
            txn.replace(e.frame, frame_curve(e.d))
            e.frame = doc.Objects.FindId(e.frame.Id)
    if cur != new or text(e.frame, STATE) != st or e.frame.Attributes.Name != e.d.title:
        a = e.frame.Attributes.Duplicate()
        a.SetUserString(DEF, new)
        a.SetUserString(STATE, st)
        a.Name = e.d.title
        txn.modify(e.frame, a)
        e.frame = doc.Objects.FindId(e.frame.Id)


def hide_in_model_views(doc):
    """The drawings lie beside the model; model views leave them out (details show them). A layer is only hidden
    once in each view, so turning it on there by hand stays."""
    raw = doc.Strings.GetValue(SECTION, "hidden_in")
    try:
        done = json.loads(raw) if raw else {}
    except ValueError:
        done = {}
    views = [v.ActiveViewport.Id for v in doc.Views.GetStandardRhinoViews() or []]
    changed = False
    for path in [ROOT] + [layer_path(n) for n in LAYERS if n not in MODEL_LAYERS]:
        idx = doc.Layers.FindByFullPath(path, -1)
        seen = done.setdefault(path[len(ROOT):], [])
        todo = [i for i in views if str(i) not in seen] if idx >= 0 else []
        if not todo:
            continue
        L = doc.Layers[idx]
        for i in todo:
            L.SetPerViewportVisible(i, False)
            seen.append(str(i))
        doc.Layers.Modify(L, idx, True)
        changed = True
    if changed:
        doc.Strings.SetString(SECTION, "hidden_in", json.dumps(done, sort_keys=True))


def free_board(doc, book, d, box):
    """A free place beside the model for a drawing: in a row right of everything, 10 feet apart. box = the
    model's (x0, y0, z0, x1, y1, z1). Returns the board origin."""
    ft = 12.0 * units.inch_scale(doc)
    w, h = d.size()
    right = box[3] + max(100.0 * ft, 1.0 * (box[3] - box[0]))
    for e in book.entries.values():
        if e.d is not d:
            right = max(right, e.d.board_crop()[2] + max(10 * ft, 0.25 * (e.d.crop[2] - e.d.crop[0])))
    return (right - d.crop[0], box[1] - d.crop[1], 0.0)
