"""MCView (VW): open one of the house's views in the active viewport.

Click a name on the command line. A plan is cut 4' above its level, sets the drawing plane of every viewport to
that level and gives the next wall its height. A section opens on its cut plane: move or turn the plane, open the
section again and it follows."""

import Rhino

from ..house import views
from . import ui

RI = Rhino.Input


def option_name(name):
    """"Plan - Level 1" -> Level1, "Elevation - North" -> North, "Section - A" -> SectionA, "3D" -> Model3D"""
    kind, _, rest = name.partition(" - ")
    if kind == "Plan":
        rest = rest if rest.startswith("Level") else rest + "Plan"
    elif kind == "Section":
        rest = "Section" + rest
    text = "".join(c for w in (rest or name).split() for c in w[:1].upper() + w[1:] if c.isalnum())
    return "Model3D" if name == "3D" else text if text and text[0].isalpha() else "View" + text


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
    go = RI.Custom.GetOption()
    go.SetCommandPrompt("Open which view")
    index = dict((go.AddOption(option_name(n)), n) for n in names)
    if go.Get() != RI.GetResult.Option:
        return ui.Result.Cancel
    name = index[go.OptionIndex()]
    if isinstance(doc.Views.ActiveView, Rhino.Display.RhinoPageView):       # you were on a sheet
        doc.Views.ActiveView = view
    notes = views.show(doc, name, view)
    ui.say(name + ".")
    for n in notes:
        ui.say("  " + n)
    return ui.Result.Success
