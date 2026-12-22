"""Starting commands from the toolbar, the search, the panel and the menus, and knowing which tool runs.

    command("MCDrawWall")     run it on the next Idle; what runs now is stopped first
    stop()                    end the running tool or command
    tool()                    the command name of the tool that is on, or None
    begin(name) / ended()     boot.run and Rhino's EndCommand say when a command starts and stops
    waiting(on)               ask.py: a prompt that a message can end is up
    on_change(fn)             fn() after either

A tool whose prompt is `stoppable` is asked to stop through a message (it finishes cleanly); other commands are
cancelled the way Rhino's toolbar buttons do it, with "!".
"""

import time

import Rhino

KEY = "mindcanvas.launch"
WAIT_S = 3.0                    # give up on a command that doesn't stop
STOP = "mindcanvas.stop"
STYLE = "mindcanvas.style"       # another style became active


def _sticky():
    import scriptcontext
    return scriptcontext.sticky


def _state():
    st = _sticky().get(KEY)
    if st is None:
        st = _sticky()[KEY] = {"tool": None, "ours": False, "next": None, "until": 0.0, "listen": {}}
    return st


def busy():
    return Rhino.Commands.Command.InCommand()


def tool():
    return _state()["tool"]


def detail():
    """What the running tool draws with (" · Exterior 2x6"), for the label in the view."""
    d = _state().get("detail")
    return " \u00b7 " + d if d else ""


def drawing_with(text):
    _state()["detail"] = text


def recent():
    """The commands started last, however they were started (shortlist.py keeps them between sessions)."""
    from . import shortlist
    return shortlist.recent()


def on_change(name, fn):
    """Replace the listener called `name` (None removes it)."""
    if fn is None:
        _state()["listen"].pop(name, None)
    else:
        _state()["listen"][name] = fn


def _tell():
    for name, fn in list(_state()["listen"].items()):
        try:
            fn()
        except Exception as ex:
            _state()["listen"].pop(name, None)
            print("Mind Canvas {}: {}".format(name, ex))


def begin(name, ours=False):
    st = _state()
    st["tool"], st["ours"], st["detail"] = name, ours, None
    from . import shortlist
    shortlist.used(name)
    _tell()


class inside(object):
    """While one of Rhino's commands runs inside our tool: that one ending doesn't end the tool."""

    def __enter__(self):
        _state()["inside"] = True

    def __exit__(self, *a):
        _state()["inside"] = False


def ended():
    st = _state()
    if st.get("inside"):
        return
    if st["tool"] is not None:
        st["tool"], st["ours"], st["detail"] = None, False, None
        _tell()


def waiting(on):
    _state()["ours"] = bool(on)


def later(fn):
    """fn() on the next Idle, outside of mouse, selection and window events."""
    def _once(sender, e):
        Rhino.RhinoApp.Idle -= _once
        try:
            fn()
        except Exception as ex:
            Rhino.RhinoApp.WriteLine("Mind Canvas: {}".format(ex))
    Rhino.RhinoApp.Idle += _once


def stop():
    if not busy():
        return
    if _state()["ours"]:
        Rhino.Input.Custom.GetBaseClass.PostCustomMessage(STOP)
    else:
        Rhino.RhinoApp.SendKeystrokes("!", True)


def command(name):
    """Run an MC command (or a Rhino one, "_Dim") once whatever runs now has stopped."""
    st = _state()
    if name == "!":
        stop()
        focus()
        return
    if st["tool"] == name:          # its button again: off
        stop()
        focus()
        return
    waiting = st["next"] is not None
    st["next"], st["until"] = name, time.time() + WAIT_S
    if busy():
        stop()
    if not waiting:
        Rhino.RhinoApp.Idle += _run_next
    focus()


def _run_next(sender, e):
    st = _state()
    if busy() and time.time() < st["until"]:
        return
    Rhino.RhinoApp.Idle -= _run_next
    name, st["next"] = st["next"], None
    if name is None:
        return
    if busy():
        Rhino.RhinoApp.WriteLine("Mind Canvas: finish the running command first, then start {} again.".format(name))
        return
    try:
        from . import timing
        timing.mark("tool start")
        if not name.startswith("MC"):
            begin(name)
        script = name if name.startswith("_") else "_" + name
        if not Rhino.RhinoApp.RunScript(script, False) and name.startswith("MC") \
                and not Rhino.ApplicationSettings.CommandAliasList.IsAlias(name):
            Rhino.RhinoApp.WriteLine("Mind Canvas: {} isn't installed. Run tools/install.py once.".format(name))
    except Exception as ex:
        Rhino.RhinoApp.WriteLine("Mind Canvas: {} did not start ({}).".format(name, ex))


def focus():
    """Keys typed after a click on the toolbar belong to Rhino."""
    try:
        Rhino.RhinoApp.SetFocusToMainWindow()
    except Exception:
        pass


def stoppable(getter):
    """Let the toolbar stop this prompt, and the panel change its style."""
    from . import timing
    getter.AcceptCustomMessage(True)
    waiting(True)
    timing.done("tool start", _state()["tool"] or "")
    return getter


def style_picked():
    """Another style became active: a drawing tool that is on goes on with it."""
    if busy() and _state()["ours"]:
        Rhino.Input.Custom.GetBaseClass.PostCustomMessage(STYLE)
