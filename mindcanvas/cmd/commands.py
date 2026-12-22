"""MCCommands (CL): the Commands tab of the panel: every command with its short key and what it does. A click starts it."""

from . import ui


def run():
    from ..eto import workspace
    workspace.open_panel("commands")
    return ui.Result.Success
