"""MCActions: the right-click menu for the selection, at the mouse. For a key or button of your own; in a view the
right mouse button opens it."""

from . import ui


def run():
    from .. import launch
    from ..eto import menu
    doc = ui.doc()
    launch.later(lambda: menu.popup(doc))
    return ui.Result.Success
