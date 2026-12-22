"""MCDisplaySetup: hatch patterns, the "MC Section" display mode and section styles
for a drawing scale on the active view (the live counterpart of MCDrawing)."""

import scriptcontext

from .. import ask, library
from ..drawing import displaymode, patterns, sectionstyle, styles
from . import ui

RI = ask
STICKY = "mindcanvas.displaysetup.scale"


def run():
    doc = ui.doc()
    lib = library.get()
    names = styles.names(lib)
    options = [styles.get(n, lib).option for n in names]
    cur = scriptcontext.sticky.get(STICKY)
    scale_i = options.index(cur) if cur in options else 0
    go = RI.Custom.GetOption()
    go.AcceptNothing(True)
    done = False
    while True:
        go.SetCommandPrompt("Hatches and line weights of which scale (Enter when done)")
        go.ClearCommandOptions()
        i_scale = ui.add_option_list(go, "Scale", options, scale_i, labels=names)
        i_again = go.AddOption("RebuildMode", label="Set the display mode up again")
        res = go.Get()
        if res == RI.GetResult.Option:
            if go.OptionIndex() == i_scale:
                scale_i = go.Option().CurrentListOptionIndex
            apply(doc, names[scale_i], go.OptionIndex() == i_again)
            scriptcontext.sticky[STICKY] = options[scale_i]
            done = True
            continue
        if res == RI.GetResult.Nothing and not done:
            apply(doc, names[scale_i])
            scriptcontext.sticky[STICKY] = options[scale_i]
            done = True
        return ui.Result.Success if done else ui.Result.Cancel


def apply(doc, name, again=False):
    """The look of a scale in the active view. again: the display mode is made new (it was changed by hand)."""
    pats = patterns.ensure(doc)
    dm = displaymode.ensure(force=again)
    n = sectionstyle.apply(doc, name)
    displaymode.assign(doc.Views.ActiveView, dm)
    doc.Views.Redraw()
    ui.say("{}: {} hatches, section styles on {} material layers, display mode {}.".format(name, len(pats), n, displaymode.NAME))
