"""MCEdit: height, base offset, location line, flip, style and detail level of walls. Each change in the panel shows at
once."""

from .. import props
from . import liveedit, ui


def run():
    drivers = ui.select_drivers("Select walls to edit", kind="wall")
    if not drivers:
        return ui.Result.Cancel
    return liveedit.run(drivers, props.fields("wall"))
