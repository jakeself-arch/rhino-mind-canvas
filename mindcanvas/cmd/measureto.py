"""MCMeasureTo (TC): switch what temporary dimensions measure to, wall faces or centerlines."""

from . import ui


def run():
    from ..eto import workspace
    from ..viewport import overlay
    mode = "centers" if overlay.state()["dims_mode"] == "faces" else "faces"
    workspace.set_dims(mode=mode)
    ui.doc().Views.Redraw()
    ui.say("Temporary dimensions measure to {}.".format("centerlines" if mode == "centers" else "wall faces"))
    return ui.Result.Success
