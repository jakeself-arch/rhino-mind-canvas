"""MCCabinetDim: dimension runs of cabinets. Select runs (Enter = all): option Dimensions = Off, Plan,
Elevation, Both. They are ordinary Rhino dimensions in the model's current dimension style, grouped with
the cabinets, and they follow every change of the run. Without the option the command switches
plan and elevation dimensions on, or off when they are on."""

from .. import ask, library, meta
from ..cabinets import catalog as cat
from ..cabinets import edit
from . import ui
from .cabinet import DIM_OPTIONS

RI = ask


def run():
    doc = ui.doc()
    lib = library.get()
    ds = ui.select_drivers("Select cabinets to dimension", kind=edit.KIND, allow_all=True)
    if not ds:
        ui.say("There are no cabinets to dimension.")
        return ui.Result.Cancel
    now = set(meta.params(d).get("dims", "none") for d in ds)
    want = "both" if now == {"none"} else "none"
    go = RI.Custom.GetOption()
    go.SetCommandPrompt("Cabinet dimensions (Enter = {})".format(DIM_OPTIONS[cat.DIMS.index(want)]))
    go.AcceptNothing(True)
    go.EnterText({"both": "Show both", "none": "Turn them off"}[want])
    ui.add_option_list(go, "Dimensions", DIM_OPTIONS, None, look="rows")
    res = go.Get()
    if res == RI.GetResult.Option:
        want = cat.DIMS[go.Option().CurrentListOptionIndex]
    elif res != RI.GetResult.Nothing:
        return ui.Result.Cancel
    n = 0
    for d in ds:
        try:
            edit.change(doc, lib, d, {"dims": None if want == "none" else want})
            n += 1
        except Exception as ex:
            ui.say("Mind Canvas: {}".format(ex))
    doc.Views.Redraw()
    ui.say("Dimensions {} on {} run(s).".format(DIM_OPTIONS[cat.DIMS.index(want)].lower(), n))
    return ui.Result.Success if n else ui.Result.Failure
