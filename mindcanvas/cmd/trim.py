"""MCTrim: click wall faces to give them a trim style: base, casings, crown, corners (cmd/finish.py).

Option SingleProfile: sweep one profile (base, chair rail, crown, water table, captured profiles) along
the interior or exterior face of selected walls, or remove it."""

import scriptcontext

from .. import ask, library, trims
from . import finish, ui

RI = ask
STICKY = "mindcanvas.trim.settings"
FACES = ["Interior", "Exterior"]
HEIGHTS = ["Base", "Top", "Custom"]
ACTIONS = ["Add", "Remove"]


def run():
    r = finish.Session("trim").run()
    return run_single() if r == "single" else r


def run_single():
    doc = ui.doc()
    lib = library.get()
    names = trims.profiles(lib)
    if not names:
        ui.say("No trim profiles (family 'trim') in library/profiles.")
        return ui.Result.Failure
    st = scriptcontext.sticky.get(STICKY, {})
    walls = ui.select_drivers("Select walls for trim", kind="wall")
    if not walls:
        return ui.Result.Cancel
    prof_i = names.index(st["profile"]) if st.get("profile") in names else 0
    face_i = FACES.index(st.get("face", "Interior"))
    z_i = HEIGHTS.index(st.get("height", "Base"))
    act_i = 0
    o_z = RI.Custom.OptionDouble(float(st.get("z", 36.0)), 0.0, 1200.0)
    o_off = RI.Custom.OptionDouble(float(st.get("offset", 0.0)), -12.0, 12.0)
    go = RI.Custom.GetOption()
    go.AcceptNothing(True)
    while True:
        go.SetCommandPrompt("{} trim '{}' on {} wall(s) (Enter to apply)".format(
            ACTIONS[act_i], names[prof_i], len(walls)))
        go.ClearCommandOptions()
        go.EnterText("{} it".format(ACTIONS[act_i]))
        i_act = ui.add_option_list(go, "Action", ACTIONS, act_i, label="Do what")
        i_prof = ui.add_option_list(go, "Profile", names, prof_i, labels=[n.replace("Trim - ", "") for n in names])
        i_face = ui.add_option_list(go, "Face", FACES, face_i)
        i_z = ui.add_option_list(go, "Height", HEIGHTS, z_i)
        if HEIGHTS[z_i] == "Custom":
            ui.add_option_double(go, "HeightInches", o_z, label="At this height")
        ui.add_option_double(go, "OffsetInches", o_off, label="Out from the wall")
        res = go.Get()
        if res == RI.GetResult.Option:
            idx = go.OptionIndex()
            if idx == i_act:
                act_i = go.Option().CurrentListOptionIndex
            elif idx == i_face:
                face_i = go.Option().CurrentListOptionIndex
            elif idx == i_z:
                z_i = go.Option().CurrentListOptionIndex
            elif idx == i_prof:
                prof_i = go.Option().CurrentListOptionIndex
            continue
        if res == RI.GetResult.Nothing:
            break
        return ui.Result.Cancel
    profile = names[prof_i]
    z = {"Base": "base", "Top": "top"}.get(HEIGHTS[z_i], round(o_z.CurrentValue, 4))
    scriptcontext.sticky[STICKY] = {"profile": profile, "face": FACES[face_i], "height": HEIGHTS[z_i],
                                    "z": o_z.CurrentValue, "offset": o_off.CurrentValue}
    for w in walls:
        if ACTIONS[act_i] == "Remove":
            r = trims.remove(doc, w, lib, profile)
            if r is not None:
                ui.report(r, "Removed trim:")
        else:
            ui.report(trims.add(doc, w, lib, profile, FACES[face_i].lower(), z, round(o_off.CurrentValue, 4)),
                      "Trim:")
    doc.Views.Redraw()
    return ui.Result.Success
