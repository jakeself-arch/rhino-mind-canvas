"""MCStyles (WS): the Styles tab of the panel: every wall style with its layers, the one you draw with, and its editor."""

from . import ui


def run():
    from ..eto import workspace
    workspace.open_panel("styles")
    return ui.Result.Success
