"""One look at the selection for everything that follows it (handles, dimensions, panel, palette).

A selected wall is hundreds of selected parts, and Rhino tells about them one event at a time. The events
only raise a flag; the first reader after them walks the selection once, and every other reader gets the same
answer until something changes.

    drivers(doc)      the selected assemblies, in the order they were picked (props.selected)
    select(doc, ids)  select assemblies the way a click does: everything that goes with them
    serial()          grows with every change: compare it to know whether to look again
    touch()           something changed in a way Rhino doesn't tell about
    model_serial()    grows when the model may have changed (a command ended, an assembly was rebuilt): the
                      cache key of wallnet
"""

import sys

import Rhino

from . import timing

KEY = "mindcanvas.selection"
MODULE = "mindcanvas.selection"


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
        st = _sticky()[KEY] = {"hooks": None, "serial": 0, "model": 0, "at": None, "ids": []}
    return st


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


def touch(*_):
    _state()["serial"] += 1
    timing.mark("click to panel")


def touch_model(*_):
    st = _state()
    st["serial"] += 1
    st["model"] += 1


def serial():
    return _state()["serial"]


def model_serial():
    return _state()["model"]


def is_on():
    return _state()["hooks"] is not None


def enable():
    st = _state()
    if st["hooks"] is not None:
        return
    sel = lambda s, e: _mod().touch()
    mod = lambda s, e: _mod().touch_model()
    st["hooks"] = (sel, mod)
    D = Rhino.RhinoDoc
    D.SelectObjects += sel
    D.DeselectObjects += sel
    D.DeselectAllObjects += sel
    Rhino.Commands.Command.EndCommand += mod
    Rhino.Commands.Command.UndoRedo += mod
    touch_model()


def disable():
    st = _state()
    if st["hooks"] is None:
        return
    sel, mod = st["hooks"]
    st["hooks"] = None
    D = Rhino.RhinoDoc
    D.SelectObjects -= sel
    D.DeselectObjects -= sel
    D.DeselectAllObjects -= sel
    Rhino.Commands.Command.EndCommand -= mod
    Rhino.Commands.Command.UndoRedo -= mod


def _look(doc):
    """Ids of the selected assemblies. The parts of one assembly name the same driver, so each driver is
    looked up once however many parts are selected."""
    from . import meta, props
    ids, seen, texts = [], set(), set()
    for o in doc.Objects.GetSelectedObjects(False, False) or []:
        text = o.Attributes.GetUserString(meta.DRIVER)
        if text:
            op = o.Attributes.GetUserString("mc.x.opening") or ""     # parts of a window name it too
            if (text, op) in texts:
                continue
            texts.add((text, op))
        d = props.assembly_of(doc, o)
        if d is not None and not d.IsDeleted and d.Id not in seen:
            seen.add(d.Id)
            ids.append(d.Id)
    return ids


def drivers(doc):
    st = _state()
    at = (doc.RuntimeSerialNumber, st["serial"])
    if st["hooks"] is None or st["at"] != at:
        from . import timing
        with timing.span("read selection"):
            st["ids"] = _look(doc)
        st["at"] = at
    out = []
    for i in st["ids"]:
        d = doc.Objects.FindId(i)
        if d is not None and not d.IsDeleted:
            out.append(d)
    return out


def select(doc, ids, add=False):
    """Select assemblies by id with everything a click on them takes. add: keep what is selected."""
    from . import grouping, meta
    if not add:
        doc.Objects.UnselectAll()
    for i in ids:
        d = doc.Objects.FindId(i)
        if d is None or d.IsDeleted:
            continue
        for m in grouping.members(doc, d) if meta.is_driver(d) else [i]:
            doc.Objects.Select(m, True)
    touch()
