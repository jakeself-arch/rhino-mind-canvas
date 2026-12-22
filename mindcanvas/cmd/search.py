"""MCSearch (Ctrl+K): find any Rhino Mind command by its name, key or what it does, and start it with Enter."""

from . import ui


def run():
    from .. import launch
    from ..eto import search
    launch.later(search.open_search)        # after this command has ended, so the search can start the next one
    return ui.Result.Success
