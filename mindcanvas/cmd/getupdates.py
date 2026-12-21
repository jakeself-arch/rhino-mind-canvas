"""MCGetUpdates: the window that shows the version, gets a newer one and goes back."""

from . import ui


def run():
    from ..eto import updates
    updates.open_window()
    return ui.Result.Success
