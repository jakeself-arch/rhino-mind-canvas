"""MCHandles: turn the viewport drag handles and hover labels on or off (viewport/overlay.py).

Handles: select an assembly and drag its arrows (wall height / base, window edges, floor elevation,
roof plate / overhang / pitch); click the arrow out of a wall's face to flip it. Labels: rest the
mouse on an assembly to see what it is. SnapHead: a window / door drag lands its head on the brick
coursing (like MCOpening's SnapHead)."""

from ..viewport import overlay
from .. import ask
from . import ui

RI = ask


def run():
    st = overlay.state()
    on = overlay.is_on()
    opt_h = RI.Custom.OptionToggle(st["handles"] if on else True, "Off", "On")
    opt_l = RI.Custom.OptionToggle(st["labels"] if on else True, "Off", "On")
    opt_s = RI.Custom.OptionToggle(bool(st["snap"]), "No", "Yes")
    go = RI.Custom.GetOption()
    go.SetCommandPrompt("Handles and labels in the view (Enter when done)")
    go.AcceptNothing(True)
    if not on:
        overlay.enable(True, True, bool(opt_s.CurrentValue))
    while True:
        go.ClearCommandOptions()
        ui.add_option_toggle(go, "Handles", opt_h, label="Arrows to drag")
        ui.add_option_toggle(go, "Labels", opt_l, label="Labels under the mouse")
        ui.add_option_toggle(go, "SnapHead", opt_s)
        if go.Get() != RI.GetResult.Option:
            break
        if opt_h.CurrentValue or opt_l.CurrentValue:
            overlay.enable(bool(opt_h.CurrentValue), bool(opt_l.CurrentValue), bool(opt_s.CurrentValue))
        else:
            overlay.disable()
        ui.doc().Views.Redraw()
    ui.say("Handles {}, hover labels {}.".format("on" if opt_h.CurrentValue else "off", "on" if opt_l.CurrentValue else "off"))
    return ui.Result.Success
