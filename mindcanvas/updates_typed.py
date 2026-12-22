"""Updates in the command line, for when the updates window can't open. A version with a broken window must never be one
that can't be left again, so nothing here uses Eto. It shows and does what the window does (updater.Session), and
Rhino waits while it looks and downloads.

The updater also takes this file as the sign that a version can be left again: Go back never leads to an older
installed one without it (updater.can_leave)."""

import Rhino

from . import updater

RI = Rhino.Input


class Now(object):
    """updater.Job without a thread: done when it is made."""

    def __init__(self, fn, tell=None):
        self.note, self.result, self.error, self.done = "", None, None, True
        said = []

        def say(s):
            if s.split(",")[0] not in said:
                said.append(s.split(",")[0])
                _say("  " + s.split(",")[0] + ".")
        try:
            self.result = fn(say)
        except updater.UpdateError as ex:
            self.error = str(ex)
        except Exception as ex:
            self.error = "Something unexpected went wrong ({}: {}).".format(type(ex).__name__, ex)

    def poll(self, wait=0.0):
        return True


def _say(s):
    Rhino.RhinoApp.WriteLine(s)


def _show(s):
    _say("{}. {}".format(s.headline(), s.detail()).strip() if s.headline() else s.detail())
    if s.state in ("found", "restart"):
        for heading, lines in s.changes():
            if heading:
                _say("  " + heading)
            for x in lines:
                _say("    - " + x)


def _ask(options):
    """The option clicked or typed, or None for Enter and Esc."""
    go = RI.Custom.GetOption()
    go.SetCommandPrompt("Updates (Enter changes nothing)")
    go.AcceptNothing(True)
    names = dict((go.AddOption(o), o) for o in options)
    return names.get(go.OptionIndex()) if go.Get() == RI.GetResult.Option else None


def run(why=None, session=None):
    if why:
        _say("The updates window could not open ({}). Updates work here in the command line.".format(why))
    s = session or updater.Session(run=Now)
    _say("Rhino Mind Canvas: you are running {}. Looking for a new version ...".format(s.running_label()))
    if s.state != "restart":
        s.look()
        s.tick()
    _show(s)
    options = (["Install"] if s.state == "found" else []) + (["GoBack"] if updater.previous() else [])
    pick = _ask(options) if options else None
    if pick == "Install":
        s.install()
        s.tick()
        _show(s)
    elif pick == "GoBack":
        s.back()
        _show(s)
    return pick
