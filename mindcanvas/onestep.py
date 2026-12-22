"""Ctrl+Z once for one thing done.

After the user's Move, Copy or Delete live mode rebuilds on Idle, in an undo record of its own. So there are two records for one thing
the user did. tie() marks the second one: when it is undone the first is undone right after it, on the next Idle, and when the
first is redone the second is redone too.

It only ever ties a record to the one user record that ended just before it. When Rhino doesn't report that record, or anything
else happens in between, nothing is tied and the two are undone one by one, as they were before.
"""

import sys

import Rhino
import scriptcontext

KEY = "mindcanvas.onestep"
MODULE = "mindcanvas.onestep"
ON = True                   # False: two steps


def _mod():
    return sys.modules.get(MODULE) or __import__(MODULE, fromlist=["x"])


def _state():
    return scriptcontext.sticky.get(KEY)


def enable():
    if _state() is not None:
        return
    st = {"ended": 0, "hit": None, "undone": [], "todo": None, "running": False}
    event = lambda s, e: _mod().on_event(e)
    idle = lambda s, e: _mod().on_idle()
    st["hooks"] = (event, idle)
    Rhino.Commands.Command.UndoRedo += event
    Rhino.RhinoApp.Idle += idle
    scriptcontext.sticky[KEY] = st


def disable():
    st = _state()
    if st is None:
        return
    event, idle = st["hooks"]
    Rhino.Commands.Command.UndoRedo -= event
    Rhino.RhinoApp.Idle -= idle
    del scriptcontext.sticky[KEY]


def user_step():
    """True when exactly one undo record ended since the last Idle: the user's own. (Live mode's Idle runs before this one's.)"""
    st = _state()
    return bool(st is not None and ON and st["ended"] == 1)


def tie(doc):
    """Inside the follow-up's record."""
    doc.AddCustomUndoEvent("Mind Canvas update", _on_undo, None)


def _on_undo(sender, e):
    _mod().hit(e)


def hit(e):
    """The follow-up is being undone (or redone): remember that, and leave the same mark for the way back."""
    st = _state()
    if st is not None:
        st["hit"] = "follow"
        try:
            e.Document.AddCustomUndoEvent("Mind Canvas update", _on_undo, None)
        except Exception as ex:
            print("Mind Canvas undo: {}".format(ex))


def on_event(e):
    st = _state()
    if st is None:
        return
    if e.IsBeginUndo or e.IsBeginRedo:
        st["hit"] = st["todo"] = None           # somebody is quicker than Idle: what was waiting is done by hand
    elif e.IsEndUndo:
        done = st["undone"]
        kind = "follow" if st["hit"] else "user" if done and done[-1] == "follow" else "other"
        done.append(kind)
        if kind == "follow":
            st["todo"] = "_Undo"
    elif e.IsEndRedo:
        kind = st["undone"].pop() if st["undone"] else "other"
        if kind == "user" and st["undone"] and st["undone"][-1] == "follow":
            st["todo"] = "_Redo"
    elif e.IsEndRecording:
        st["ended"] += 1
        st["todo"] = None
        del st["undone"][:]


def on_idle():
    st = _state()
    if st is None:
        return
    st["ended"] = 0
    if st["todo"] is None or st["running"]:
        return
    if Rhino.Commands.Command.InCommand():
        return
    what, st["todo"] = st["todo"], None
    st["running"] = True
    try:
        Rhino.RhinoApp.RunScript(what, False)
    except Exception as ex:
        print("Mind Canvas undo: {}".format(ex))
    finally:
        st["running"] = False
