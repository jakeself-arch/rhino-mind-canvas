"""MCView (VW): open one of the house's views in the active viewport.

Click its name in the panel. A plan is cut 4' above its level, sets the drawing plane of every viewport to
that level and gives the next wall its height. A section opens on its cut plane: move or turn the plane, open the
section again and it follows."""

import Rhino

from ..house import views
from .. import ask
from . import ui

RI = ask


def run():
    doc = ui.doc()
    names = views.names(doc)
    if not names:
        ui.say("This file has no house views yet. HS makes them.")
        return ui.Result.Cancel
    view = views.model_view(doc)
    if view is None:
        ui.say("Open a model viewport first.")
        return ui.Result.Cancel
    i = ask.pick("Open a view", names)
    if i is None:
        return ui.Result.Cancel
    name = names[i]
    if isinstance(doc.Views.ActiveView, Rhino.Display.RhinoPageView):       # you were on a sheet
        doc.Views.ActiveView = view
    notes = views.show(doc, name, view)
    ui.say(name + ".")
    for n in notes:
        ui.say("  " + n)
    return ui.Result.Success
