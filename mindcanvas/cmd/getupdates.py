"""MCGetUpdates: the window that shows the version, gets a newer one and goes back. When it can't open, the same in the
command line."""

import traceback

import Rhino


def run():
    try:
        from ..eto import updates
        updates.open_window()
    except Exception as ex:
        print(traceback.format_exc())
        from .. import updates_typed
        updates_typed.run(str(ex))
    return Rhino.Commands.Result.Success
