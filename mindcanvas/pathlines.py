"""The lines nobody needs to see: a wall's or curtain wall's path, the line of a window or door, the outline of a floor or
roof and the line of a stair as long as their handles can change it (grouping.unseen).

They are in the model (joins, rooms and dimensions are measured from them) and in the group of their parts, so whatever Rhino does
to a wall it does to its path. They are just not drawn: a display conduit skips them. Rhino asks it about these objects only
(SetObjectIdFilter), so nothing else gets slower. If the conduit can't be made the lines show, and all else works.

    enable() / disable()         with live mode and the UI
    hide(doc, ids)               new ones, right away (engine.build)
    show(ids)                    these have to be seen after all
    refresh(doc)                 look again at the whole model (a model opened, undo)
    is_hidden(id)
    skip(go, but)                a command that asks for a curve doesn't take one nobody can see
"""

import sys

import System
import Rhino

from . import meta

KEY = "mindcanvas.pathlines"
MODULE = "mindcanvas.pathlines"


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


_offline = {}


def _sticky():
    try:
        import scriptcontext
        return scriptcontext.sticky
    except ImportError:             # the offline tests
        return _offline


def _state():
    st = _sticky().get(KEY)
    if st is None:
        st = _sticky()[KEY] = {"on": False, "conduit": None, "ids": {}, "failed": False}
    return st


def is_on():
    return _state()["on"]


def is_hidden(i):
    st = _state()
    return bool(st["on"] and not st["failed"] and str(i) in st["ids"])


def skip(go, but=None):
    """Keep the unseen lines out of a GetObject that asks for curves (but: this kind may be picked, to change its type)."""
    def ok(o, geom, ci):
        return not is_hidden(o.Id) or meta.get(o, meta.TYPE, "wall") == but
    from . import ask as RI
    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(ok))


def _make():
    class _MindCanvasPathLines(Rhino.Display.DisplayConduit):
        __namespace__ = "MindCanvasPathLines"

        def ObjectCulling(self, e):
            e.CullObject = True         # only asked about the lines (the id filter)

    return _MindCanvasPathLines()


def _apply(st):
    """Tell the conduit which objects it is about. With an empty filter Rhino would ask about every object, so then it is off."""
    if st["failed"]:
        return
    try:
        c = st["conduit"]
        if not st["on"] or not st["ids"]:
            if c is not None and c.Enabled:
                c.Enabled = False
            return
        if c is None:
            c = _make()
        ids = System.Collections.Generic.List[System.Guid]()
        for i in st["ids"].values():
            ids.Add(i)
        c.SetObjectIdFilter(ids)
        c.Enabled = True
        st["conduit"] = c
    except Exception as ex:
        st["failed"] = True
        try:
            if st["conduit"] is not None:
                st["conduit"].Enabled = False
        except Exception:
            pass
        print("Mind Canvas: the lines of walls stay visible ({})".format(ex))


def hide(doc, ids):
    st = _state()
    new = [i for i in ids if str(i) not in st["ids"]]
    for i in new:
        st["ids"][str(i)] = i if isinstance(i, System.Guid) else System.Guid(str(i))
    if new and st["on"]:
        _apply(st)


def show(ids):
    st = _state()
    gone = [st["ids"].pop(str(i)) for i in ids if str(i) in st["ids"]]
    if gone and st["on"]:
        _apply(st)


def refresh(doc=None):
    from . import grouping
    doc = doc or Rhino.RhinoDoc.ActiveDoc
    st = _state()
    ids = {}
    if doc is not None:
        for d in meta.all_drivers(doc):
            if not d.IsDeleted and grouping.unseen(d):
                ids[str(d.Id)] = d.Id
    if set(ids) != set(st["ids"]):
        st["ids"] = ids
        if st["on"]:
            _apply(st)


def enable(doc=None):
    st = _state()
    if not st["on"]:
        st["on"], st["failed"] = True, False
        refresh(doc)
        _apply(st)


def disable():
    st = _state()
    if st["on"]:
        st["on"] = False
        _apply(st)
