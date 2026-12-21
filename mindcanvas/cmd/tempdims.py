"""MCTempDims (TD): show or hide the distances around the selected wall."""

from . import ui


def run():
    from ..eto import workspace
    from ..viewport import overlay
    on = not (overlay.state()["dims_on"] and overlay.is_on())
    workspace.set_dims(on=on)
    ui.doc().Views.Redraw()
    ui.say("Temporary dimensions are {}.".format("on: select a wall and click a number" if on else "off"))
    return ui.Result.Success
