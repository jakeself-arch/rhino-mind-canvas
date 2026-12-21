"""MCUI: the toolbar, panel, dimensions, handles and right-click menu, all on or all off."""

from . import ui


def run():
    from .. import launch, live, shell
    if shell.is_on():
        launch.later(shell.disable)
        ui.say("The Rhino Mind UI is off. MCUI turns it back on.")
        return ui.Result.Success
    if not live.is_on():
        live.enable()
    shell.enable()
    ui.say("The Rhino Mind UI is on.")
    return ui.Result.Success
