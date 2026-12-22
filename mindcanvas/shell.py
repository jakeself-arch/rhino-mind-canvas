"""Turning the UI on and off (MCUI, MCSetup), and keeping it right when models open and close.

One Idle handler moves the toolbar with the view and lets the panel look at the selection; both do nothing
unless something changed. When a model closes, everything that belongs to it is dropped: handles, dimensions,
the open number box, the list of waiting walls."""

import importlib
import importlib.util
import sys

import Rhino
import scriptcontext

KEY = "mindcanvas.shell"
MODULE = "mindcanvas.shell"
_added = set()


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


def _state():
    st = scriptcontext.sticky.get(KEY)
    if st is None:
        st = scriptcontext.sticky[KEY] = {"hooks": None, "on": False}
    return st


def is_on():
    return bool(_state()["on"])


def follow():
    """The events the panel and toolbar need (once)."""
    from . import selection
    st = _state()
    selection.enable()
    add_modules()
    if st["hooks"] is not None:
        return
    idle = lambda s, e: _mod().on_idle()
    model = lambda s, e: _mod().on_model()
    ended = lambda s, e: _mod().on_ended()
    closing = lambda s, e: _mod().disable()
    st["hooks"] = (idle, model, ended, closing)
    D = Rhino.RhinoDoc
    Rhino.RhinoApp.Idle += idle
    D.CloseDocument += model
    D.NewDocument += model
    D.EndOpenDocument += model
    D.ActiveDocumentChanged += model
    Rhino.Commands.Command.EndCommand += ended
    Rhino.RhinoApp.Closing += closing


def add_modules():
    """Parts of the plugin that add themselves to the toolbar, the search and the Styles tab, when they are there."""
    for name in ("mindcanvas.finishes", "mindcanvas.sheets"):
        if importlib.util.find_spec(name) is not None and name not in _added:
            _added.add(name)
            try:
                importlib.import_module(name + ".panel").register()
            except Exception as ex:
                print("Mind Canvas: {} is not in the panel ({})".format(name, ex))


def unfollow():
    st = _state()
    if st["hooks"] is None:
        return
    idle, model, ended, closing = st["hooks"]
    st["hooks"] = None
    D = Rhino.RhinoDoc
    Rhino.RhinoApp.Idle -= idle
    D.CloseDocument -= model
    D.NewDocument -= model
    D.EndOpenDocument -= model
    D.ActiveDocumentChanged -= model
    Rhino.Commands.Command.EndCommand -= ended
    Rhino.RhinoApp.Closing -= closing


def on_idle():
    from . import safe
    from .eto import toolbar, workspace
    safe.guard("toolbar", toolbar.follow)
    if _state().pop("opened", None):
        safe.guard("older models", regroup)
    workspace.follow()


def regroup():
    """A model built by an older version: its windows and doors get a group of their own, so a click takes just that
    one, and its walls' lines go into their walls' groups. No undo step, and no rebuild but for walls that were copied
    there and never built."""
    from . import grouping, library, live, moved, pathlines, safe
    doc = Rhino.RhinoDoc.ActiveDoc
    if doc is None:
        return
    was = doc.UndoRecordingEnabled
    try:
        doc.UndoRecordingEnabled = False
        with live.quiet():
            c = safe.guard("copies from an older version", moved.adopt, doc, library.get())
            grouping.upgrade(doc)
            grouping.tidy(doc)
        pathlines.refresh(doc)
        for w in c.notes if c is not None else []:
            Rhino.RhinoApp.WriteLine("Mind Canvas: " + w)
    finally:
        doc.UndoRecordingEnabled = was


def on_ended():
    from . import ask, launch, safe, shortlist
    if not ask.waiting():               # a zoom or another view in the middle of a command also ends a command
        launch.ended()
        safe.guard("command list", shortlist.save)


def on_model():
    """A model closes, opens or another one becomes active."""
    from . import safe, selection
    from .eto import dimbox, workspace
    from .viewport import overlay

    def drop():
        dimbox.close()
        overlay.clear()
        workspace.forget()
        selection.touch_model()
        _state()["opened"] = True
    safe.guard("model change", drop)


def enable(panel=True, bar=True):
    """The whole UI: toolbar, panel, handles, dimensions, labels, double-click, right-click."""
    from . import safe
    from .eto import inspector, toolbar, workspace
    from .viewport import overlay
    safe.reset()
    follow()
    inspector.enable_double_click()
    overlay.enable(True, True, dims=True)
    if bar:
        toolbar.show()
    if panel:
        workspace.open_panel()
    from .eto import updates
    safe.guard("updates", updates.watch)
    _state()["on"] = _state()["opened"] = True


def disable():
    from .eto import dimbox, inspector, search, toolbar, updates, workspace
    from .viewport import overlay
    from . import selection
    for fn in (dimbox.close, search.close, updates.close, workspace.close, toolbar.hide, overlay.disable, inspector.disable_double_click,
               unfollow, selection.disable):
        try:
            fn()
        except Exception as ex:
            print("Mind Canvas UI off: {}".format(ex))
    _state()["on"] = False
