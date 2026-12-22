"""MCProfileCapture: turn closed curves drawn in Rhino into a library profile.

Draw the profile in any view (X across, Y up of the active construction plane), run the command,
select the curves (the largest closed one is the outline, the others holes), click the base point
(for trims: the point on the wall face at the trim's height), name it. The profile goes to
library/profiles/zz_user_profiles.json; family 'trim' lists it in MCTrim.
"""

import scriptcontext
import Rhino

from .. import ask, capture, library, pathlines
from . import ui

RI = ask
STICKY = "mindcanvas.profilecapture.settings"
FAMILIES = ["Trim", "None"]


def get_curves(prompt, closed_only=False):
    go = RI.Custom.GetObject()
    go.SetCommandPrompt(prompt)
    go.GeometryFilter = Rhino.DocObjects.ObjectType.Curve
    pathlines.skip(go)
    if closed_only:
        go.GeometryAttributeFilter = RI.Custom.GeometryAttributeFilter.ClosedCurve
    go.SubObjectSelect = False
    go.EnablePreSelect(True, True)
    if go.GetMultiple(1, 0) != RI.GetResult.Object:
        return []
    out = [go.Object(i).Curve() for i in range(go.ObjectCount)]
    ui.doc().Objects.UnselectAll()
    return [c for c in out if c is not None]


def get_base(prompt, curves, plane):
    bb = Rhino.Geometry.BoundingBox.Empty
    for c in curves:
        bb.Union(c.GetBoundingBox(plane))
    corner = plane.PointAt(bb.Min.X, bb.Min.Y)
    gp = RI.Custom.GetPoint()
    gp.SetCommandPrompt(prompt + " (Enter = lower-left corner)")
    gp.AcceptNothing(True)
    res = gp.Get()
    if res == RI.GetResult.Point:
        return gp.Point()
    if res == RI.GetResult.Nothing:
        return corner
    return None


def get_name(prompt, default):
    return ask.text(prompt, default) or None


def run():
    doc = ui.doc()
    lib = library.get()
    plane = doc.Views.ActiveView.ActiveViewport.ConstructionPlane()
    curves = get_curves("Select the closed curves of the profile", closed_only=True)
    if not curves:
        return ui.Result.Cancel
    if not all(c.IsPlanar(doc.ModelAbsoluteTolerance) for c in curves):
        ui.say("Profile curves must be planar.")
        return ui.Result.Failure
    base = get_base("Base point (on the wall face, at the trim height)", curves, plane)
    if base is None:
        return ui.Result.Cancel
    st = scriptcontext.sticky.get(STICKY, {})
    fam_i = FAMILIES.index(st.get("family", "Trim"))
    material, name = st.get("material", "Wood Trim"), st.get("name", "Trim - My Profile")
    materials = sorted(lib.data["materials"])
    go = RI.Custom.GetOption()
    go.AcceptNothing(True)
    go.EnterText("Save the profile")
    while True:
        go.SetCommandPrompt("Name it, then Enter saves the profile")
        go.ClearCommandOptions()
        i_n = ui.add_option_text(go, "Name", name)
        i_m = ui.add_option_list(go, "Material", materials, materials.index(material) if material in materials else 0, labels=materials)
        i_f = ui.add_option_list(go, "Family", FAMILIES, fam_i, label="Trim lists it", labels=["Yes", "No"])
        res = go.Get()
        if res == RI.GetResult.Option:
            if go.OptionIndex() == i_n:
                name = ui.option_text(go) or name
            elif go.OptionIndex() == i_m:
                material = materials[go.Option().CurrentListOptionIndex]
            elif go.OptionIndex() == i_f:
                fam_i = go.Option().CurrentListOptionIndex
            continue
        if res == RI.GetResult.Nothing:
            break
        return ui.Result.Cancel
    if name in lib.data["profiles"] and not lib.is_user_entry("profiles", name):
        ui.say("'{}' is a library profile; choose another name.".format(name))
        return ui.Result.Failure
    try:
        defn = capture.profile_definition(doc, curves, plane, base,
                                          family="trim" if FAMILIES[fam_i] == "Trim" else None, material=material)
    except ValueError as ex:
        ui.say(str(ex))
        return ui.Result.Failure
    path = lib.save_entry("profiles", name, defn)
    scriptcontext.sticky[STICKY] = {"family": FAMILIES[fam_i], "material": material, "name": name}
    n = len(defn.get("loops") or [defn["points"]])
    ui.say("Saved profile '{}' ({} loop(s)) to {}. Use MCTrim to put it on walls.".format(name, n, path))
    return ui.Result.Success
