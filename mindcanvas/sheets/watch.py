"""Which drawings are out of date.

A drawing's fingerprint is made from the content of every model object it shows (geometry, material, tags,
whether its layer is on), its own definition and its drawing style. Rebuilding a wall that comes out the same
changes nothing; moving a sink in the kitchen makes the kitchen's drawings out of date and no others.

`scan(doc)` reads the model once for all drawings. What was read is kept by the object's serial number, so the
next scan only reads the objects that changed since.

`enable()` follows the model while he works: a drawing whose content is touched gets an "Out of date" note on
its sheet (on screen, never in print), and callouts correct themselves when a layout is renamed or moved.
Only the touched places are noted while he works; the refresh compares the fingerprints.
"""

import hashlib
import json
import sys

import scriptcontext
import System
import Rhino

from .. import docutil, meta
from ..drawing import scene, tags

G = Rhino.Geometry
D = Rhino.DocObjects
CACHE = "mindcanvas.sheets.scan"
KEY = "mindcanvas.sheets.watch"
MODULE = "mindcanvas.sheets.watch"


# -- the model, as far as drawings care --------------------------------------------------------------------------
class Seen(object):
    """One object: token (its content), box (corner points), ground / entourage flags."""
    __slots__ = ("id", "token", "box", "soft")

    def __init__(self, id, token, box, soft):
        self.id, self.token, self.box, self.soft = id, token, box, soft


def skip_layers(doc):
    """Indices of layers that are off or never drawn (the rule of the drawing engine's scene)."""
    sc = scene.Scene(doc)
    return set(L.Index for L in doc.Layers if L is not None and not L.IsDeleted and sc._skip_layer(L.Index))


def _crc(geom):
    return int(geom.DataCRC(0))


def _definition(idef, seen):
    """The content of a block definition, nested ones included."""
    k = str(idef.Id)
    if k not in seen:
        seen[k] = "loop"
        bits = []
        for o in idef.GetObjects() or []:
            if isinstance(o, D.InstanceObject):
                bits.append(_definition(o.InstanceDefinition, seen) + _xf(o.InstanceXform))
            else:
                bits.append(str(_crc(o.Geometry)))
        seen[k] = hashlib.sha1("|".join(sorted(bits)).encode("ascii")).hexdigest()[:16]
    return seen[k]


def _xf(x):
    return ",".join("%.6f" % (x[i, j] + 0.0) for i in range(3) for j in range(4))


def _corners(geom):
    bb = geom.GetBoundingBox(False)
    if not bb.IsValid:
        return None
    a, b = bb.Min, bb.Max
    return [(x, y, z) for x in (a.X, b.X) for y in (a.Y, b.Y) for z in (a.Z, b.Z)]


SWING = "swing"           # door swings: curves that plans show


def drawable(obj):
    g = obj.Geometry
    return isinstance(obj, D.InstanceObject) or isinstance(g, scene.DRAWABLE) or (
        isinstance(g, G.Curve) and meta.get(obj, meta.ROLE) == SWING)


def scan(doc):
    """[Seen] of every object that can show in a drawing."""
    skip = skip_layers(doc)
    old = scriptcontext.sticky.get(CACHE, {}).get(doc.RuntimeSerialNumber, {})
    new, defs, out = {}, {}, []
    st = D.ObjectEnumeratorSettings()
    st.HiddenObjects = False
    st.LockedObjects = True
    for o in doc.Objects.GetObjectList(st):
        if o.IsDeleted or isinstance(o, D.ClippingPlaneObject) or o.Attributes.LayerIndex in skip or not drawable(o):
            continue
        if o.Attributes.Space == D.ActiveSpace.PageSpace:
            continue
        inst = isinstance(o, D.InstanceObject)
        i = str(o.Id)
        hit = old.get(i)
        # the serial number changes with the geometry; attributes are cheap to compare
        a = o.Attributes
        look = (a.LayerIndex, a.GetUserString(meta.MATERIAL) or "", a.GetUserString(tags.KEY) or "")
        if hit is None or hit[0] != o.RuntimeSerialNumber or hit[1] != look:
            flags = tags.flags(doc, o)
            layer = doc.Layers[a.LayerIndex]
            base = "|".join((look[1] or layer.Name, ",".join(sorted(flags)), a.GetUserString(meta.ROLE) or ""))
            body = _xf(o.InstanceXform) if inst else str(_crc(o.Geometry))
            soft = "exclude" in flags or "ground" in flags or a.GetUserString(meta.ROLE) == "entourage"
            hit = (o.RuntimeSerialNumber, look, base + "|" + body, _corners(o.Geometry), soft, "exclude" in flags)
        new[i] = hit
        if hit[3] is None or hit[5]:
            continue
        token = hit[2] + ("|" + _definition(o.InstanceDefinition, defs) if inst else "")
        out.append(Seen(i, token, hit[3], hit[4]))
    scriptcontext.sticky.setdefault(CACHE, {})[doc.RuntimeSerialNumber] = new
    return out


def model_box(seen):
    """(x0, y0, z0, x1, y1, z1) of the building: ground, people and plants left out when there is anything else."""
    hard = [s for s in seen if not s.soft] or seen
    if not hard:
        return None
    ps = [p for s in hard for p in s.box]
    return tuple(min(p[i] for p in ps) for i in range(3)) + tuple(max(p[i] for p in ps) for i in range(3))


def fingerprint(d, seen, style_key):
    """What a drawing shows, in 24 characters."""
    h = hashlib.sha1((d.view_key() + "|" + style_key).encode("utf-8"))
    for t in sorted(s.token for s in seen if d.shows(s.box)):
        h.update(t.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()[:24]


def style_key(style):
    return hashlib.sha1(json.dumps(style.data, sort_keys=True).encode("utf-8")).hexdigest()[:12]


# -- while he works ------------------------------------------------------------------------------------------------
class _Watch(object):
    def __init__(self):
        self.hooks = None
        self.busy = 0
        self.stale = {}           # doc serial -> set of drawing ids touched since their last refresh
        self.views = {}           # doc serial -> [Drawing] (read again after every refresh)
        self.relink = set()       # docs whose sheets were renamed or moved
        self.close = {}           # doc serial -> [page view ids] made by a step that was undone
        self.redone = set()       # docs in which such a step was redone
        self.rows = {}            # page id -> [(detail rect in page units, drawing id)]


def _state():
    st = scriptcontext.sticky.get(KEY)
    if st is None:
        st = scriptcontext.sticky[KEY] = _Watch()
    return st


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


def is_on():
    return _state().hooks is not None


class quiet(object):
    """Changes made inside are the drawing tools' own."""

    def __enter__(self):
        _state().busy += 1
        return self

    def __exit__(self, *exc):
        _state().busy -= 1
        return False


def _guard(name, fn, *args):
    """An error in an event handler is said once and never reaches Rhino."""
    try:
        return fn(*args)
    except Exception as ex:
        key = KEY + ".said"
        said = scriptcontext.sticky.setdefault(key, set())
        if name not in said:
            said.add(name)
            Rhino.RhinoApp.WriteLine("Mind Canvas sheets ({}): {}".format(name, ex))
        return None


def enable():
    st = _state()
    if st.hooks is not None:
        return
    D_ = Rhino.RhinoDoc
    touched = lambda s, e: _guard("model", _mod()._on_object, getattr(e, "TheObject", None), getattr(e, "Document", None))
    replaced = lambda s, e: _guard("model", _mod()._on_replace, e)
    changed = lambda s, e: _guard("model", _mod()._on_attributes, e)
    view = lambda s, e: _guard("sheets", _mod()._on_view)
    idle = lambda s, e: _guard("idle", _mod()._on_idle)
    draw = lambda s, e: _guard("display", _mod()._on_draw, e)
    ended = lambda s, e: _guard("sheets", _mod()._on_command, e)
    closed = lambda s, e: _guard("model", _mod()._on_close, e)
    st.hooks = (touched, replaced, changed, view, idle, draw, ended, closed)
    D_.AddRhinoObject += touched
    D_.DeleteRhinoObject += touched
    D_.UndeleteRhinoObject += touched
    D_.ReplaceRhinoObject += replaced
    D_.ModifyObjectAttributes += changed
    Rhino.Display.RhinoView.Rename += view
    Rhino.Display.RhinoView.Destroy += view
    Rhino.RhinoApp.Idle += idle
    Rhino.Display.DisplayPipeline.DrawForeground += draw
    Rhino.Commands.Command.EndCommand += ended
    D_.CloseDocument += closed


def disable():
    st = _state()
    if st.hooks is None:
        return
    touched, replaced, changed, view, idle, draw, ended, closed = st.hooks
    st.hooks = None
    D_ = Rhino.RhinoDoc
    D_.AddRhinoObject -= touched
    D_.DeleteRhinoObject -= touched
    D_.UndeleteRhinoObject -= touched
    D_.ReplaceRhinoObject -= replaced
    D_.ModifyObjectAttributes -= changed
    Rhino.Display.RhinoView.Rename -= view
    Rhino.Display.RhinoView.Destroy -= view
    Rhino.RhinoApp.Idle -= idle
    Rhino.Display.DisplayPipeline.DrawForeground -= draw
    Rhino.Commands.Command.EndCommand -= ended
    D_.CloseDocument -= closed


def tell(doc, book, stale=()):
    """After a refresh or a check: the drawings to follow and the ones that are out of date."""
    from . import store
    st = _state()
    n = doc.RuntimeSerialNumber
    st.views[n] = [e.d for e in book.entries.values() if not e.d.table]
    st.stale[n] = set(stale)
    k = store.page_inch(doc)
    for p in book.pages:
        st.rows[p.sheet.id] = [(tuple(v * k for v in pl.rect), pl.drawing) for pl in p.sheet.placed]


def stale(doc):
    return set(_state().stale.get(doc.RuntimeSerialNumber, ()))


def _touch(doc, obj):
    st = _state()
    if obj is None or doc is None or st.busy:
        return
    n = doc.RuntimeSerialNumber
    views = st.views.get(n)
    if not views or not drawable(obj) or obj.Attributes.Space == D.ActiveSpace.PageSpace:
        return
    if len(st.stale.get(n, ())) == len(views):
        return
    L = doc.Layers[obj.Attributes.LayerIndex]
    path = L.FullPath if L is not None else ""
    if path.startswith(scene.DRAWING_ROOT) or path in (docutil.DRIVER_LAYER, docutil.MASS_LAYER, docutil.PREVIEW_LAYER):
        return
    box = _corners(obj.Geometry)
    if box is None:
        return
    hit = st.stale.setdefault(n, set())
    for d in views:
        if d.id not in hit and d.shows(box):
            hit.add(d.id)


def _on_object(obj, doc):
    if obj is not None:
        _touch(doc or obj.Document or Rhino.RhinoDoc.ActiveDoc, obj)


def _on_replace(e):
    _touch(e.Document, e.OldRhinoObject)
    _touch(e.Document, e.NewRhinoObject)


def _on_attributes(e):
    a, b = e.OldAttributes, e.NewAttributes
    if a.LayerIndex != b.LayerIndex or a.Visible != b.Visible or a.GetUserString(tags.KEY) != b.GetUserString(tags.KEY):
        _touch(e.Document, e.RhinoObject)


def _on_view():
    doc = Rhino.RhinoDoc.ActiveDoc
    if doc is not None and not _state().busy and doc.RuntimeSerialNumber in _state().views:
        _state().relink.add(doc.RuntimeSerialNumber)


# commands after which a sheet may have another number, place or drawing
SHEET_COMMANDS = ("Layout", "LayoutProperties", "CopyLayout", "Layouts", "Detail", "Paste", "Delete", "ImportLayout", "CloseViewport",
                  "Options", "DocumentProperties")


def _on_command(e):
    if getattr(e, "CommandEnglishName", "") in SHEET_COMMANDS:
        _on_view()


def _on_close(e):
    st = _state()
    n = e.Document.RuntimeSerialNumber if getattr(e, "Document", None) is not None else None
    for table in (st.views, st.stale, st.close):
        table.pop(n, None)
    st.relink.discard(n)
    st.redone.discard(n)
    scriptcontext.sticky.get(CACHE, {}).pop(n, None)


def _meet(doc):
    """A model that was just opened: which drawings it has. Which of them are out of date the next refresh or check
    finds out."""
    st = _state()
    if doc is None or doc.RuntimeSerialNumber in st.views:
        return
    st.views[doc.RuntimeSerialNumber] = []
    if doc.Layers.FindByFullPath(scene.DRAWING_ROOT + " Set", -1) >= 0:
        from . import store
        tell(doc, store.read(doc))


def _on_idle():
    st = _state()
    if not st.busy and not Rhino.Commands.Command.InCommand():
        _meet(Rhino.RhinoDoc.ActiveDoc)
    if st.busy or not (st.relink or st.close or st.redone) or Rhino.Commands.Command.InCommand():
        return
    for n, ids in list(st.close.items()):
        doc = Rhino.RhinoDoc.FromRuntimeSerialNumber(n)
        st.close.pop(n, None)
        views = [v for v in (doc.Views.Find(i) for i in ids) if v is not None] if doc is not None else []
        if not views:
            continue
        from . import store
        store.note_undone(doc, views)
        with quiet():
            for v in views:
                v.Close()
        tell(doc, store.read(doc), stale(doc))              # Undo set the texts right already
    for n in list(st.redone):
        st.redone.discard(n)
        doc = Rhino.RhinoDoc.FromRuntimeSerialNumber(n)
        if doc is None:
            continue
        from . import recover, store
        names = ["{}".format(x.name) for x in recover.lost(doc, store.read(doc))]
        if names:
            Rhino.RhinoApp.WriteLine("Mind Canvas: Redo brings the drawings back without their layouts. Type RS (MCRefresh) to get {} back.".format(
                ", ".join(names)))
    todo, st.relink = st.relink, set()
    for n in todo:
        doc = Rhino.RhinoDoc.FromRuntimeSerialNumber(n)
        if doc is None or doc.UndoActive or doc.RedoActive:
            continue
        from . import refresh
        refresh.relink(doc)


def undo_pages(doc, ids):
    """Rhino's Undo doesn't remove layouts. The step that made them closes them again when it is undone. Redo doesn't
    bring them back: recover.py does, in the next refresh. Nothing in the model is changed from here, that would end Redo."""
    ids = list(ids)

    def flip(sender, e):
        d, st = getattr(e, "Document", None) or doc, _state()
        n = d.RuntimeSerialNumber
        waiting = st.close.get(n, [])
        if any(i in waiting for i in ids):                  # undone and redone before the layouts were closed
            st.close[n] = [i for i in waiting if i not in ids]
        elif any(d.Views.Find(i) is not None for i in ids):
            st.close[n] = waiting + ids
        else:
            st.redone.add(n)
        undo_pages(d, ids)                                  # so that the next Redo or Undo is heard too
    try:
        doc.AddCustomUndoEvent("Mind Canvas sheets", System.EventHandler[Rhino.Commands.CustomUndoEventArgs](flip))
        scriptcontext.sticky.setdefault(KEY + ".keep", []).append(flip)
        return True
    except Exception:
        return False


def undo_names(doc, names):
    """Layout names aren't part of Rhino's undo either: names = {page viewport id: the name before}."""
    def back(sender, e):
        doc2 = e.Document
        now = {}
        for i, name in names.items():
            v = doc2.Views.Find(i)
            if v is not None:
                now[i] = v.PageName
                v.PageName = name
        undo_names(doc2, now)
        _state().relink.add(doc2.RuntimeSerialNumber)
    try:
        doc.AddCustomUndoEvent("Mind Canvas sheet names", System.EventHandler[Rhino.Commands.CustomUndoEventArgs](back))
        scriptcontext.sticky.setdefault(KEY + ".keep", []).append(back)
    except Exception:
        pass


NOTE = "Out of date: MCRefresh"


def _on_draw(e):
    """The note on a drawing that is out of date, over its lower left corner. Screen only."""
    st = _state()
    if not st.stale or e.Display.IsPrinting:
        return
    rows = st.rows.get(str(e.Viewport.Id))
    if not rows:
        return
    doc = e.RhinoDoc
    hit = st.stale.get(doc.RuntimeSerialNumber) if doc is not None else None
    if not hit:
        return
    ink = System.Drawing.Color.FromArgb(184, 0, 107)          # the design guide's dark magenta: always with words
    for r, d in rows:
        if d in hit:
            q = e.Viewport.WorldToClient(G.Point3d(r[0], r[1], 0))
            e.Display.Draw2dText(NOTE, ink, G.Point2d(q.X + 6, q.Y - 20), False, 13, "Bahnschrift SemiBold")
