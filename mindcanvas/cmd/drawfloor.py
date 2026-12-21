"""MCDrawFloor (FL): click inside a room to give it a floor whose top is where its walls stand, or pick corners.
Options: Style, Area (Room, or Building: everything inside the outer walls), Corners, SelectCurves (MCFloor).
The floor runs to the outside of the framing on outer walls and to the middle of the walls between rooms."""

from . import drawarea, floor


def params(base, top):
    return {"base_offset": 0, "reference": "top"}


def run():
    return drawarea.run("floor", "floor", params, floor.run)
