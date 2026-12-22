"""MCCommands (CL): the Commands tab of the panel: every command with its short key and what it does. A click starts it."""

from .. import launch
from . import ui


def run():
    from ..eto import workspace
    p = workspace.open_panel("commands")
    p.commands.ready()

    def ready():                                # once Rhino has the command behind it
        if workspace.current() is p:
            p.form.Focus()
            p.commands.ready()
    launch.later(ready)
    return ui.Result.Success
