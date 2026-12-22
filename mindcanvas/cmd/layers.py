"""MCLayers: the layer stack of selected walls. Click a layer in the panel, then change it: its thickness and material,
another layer in its place, a new one in front of it, its place in the wall. Each change rebuilds the walls at once; Undo
takes the last one back. Save as makes the stack a style of its own (library/assemblies/zz_user_assemblies.json).
"""

import copy

from .. import ask, engine, library, meta, stack, units
from ..kinds import wall as wallkind
from . import ui

RI = ask
CUSTOM_SOLID = "Custom solid... (any material, any thickness)"
CUSTOM_VOID = "Air space... (any thickness)"


def _thickness(t):
    try:
        v = units.parse_length(t)
    except (ValueError, ZeroDivisionError):
        raise ValueError("Try a thickness like 5/8, 3-5/8 or 1'-0 (inches).")
    if v <= 0:
        raise ValueError("A layer needs a thickness above zero.")
    return units.format_inches(v, 64)


def _choose_layer(lib):
    """A new layer from the list, or one of any material and thickness. None: Esc."""
    entries = stack.catalog(lib)
    choice = ui.pick_from_list("Mind Canvas - Layer", "Choose the new layer", [CUSTOM_SOLID, CUSTOM_VOID] + [label for label, _ in entries])
    if choice is None:
        return None
    if choice not in (CUSTOM_SOLID, CUSTOM_VOID):
        return dict(entries)[choice]
    spec = {"component": "void", "name": "Air Space"}
    if choice == CUSTOM_SOLID:
        mat = ui.pick_from_list("Mind Canvas - Material", "Choose its material", sorted(lib.data["materials"]))
        if not mat:
            return None
        spec = {"component": "solid", "name": mat, "material": mat}
    t = ask.text("Its thickness in inches (5/8, 3-5/8, 1'-0)", "1", _thickness)
    if t is None:
        return None
    spec["thickness"] = t
    return spec


def run():
    doc = ui.doc()
    lib = library.get()
    drivers = ui.select_drivers("Select walls to edit layers", kind="wall")
    if not drivers:
        return ui.Result.Cancel
    ids = [d.Id for d in drivers]
    asm_name = meta.get(drivers[0], meta.ASSEMBLY)
    at, undo, changed = 0, [], False
    materials = sorted(lib.data["materials"])

    def apply(new_layers, name=None):
        for i in ids:
            d = doc.Objects.FindId(i)
            if name is not None and meta.get(d, meta.ASSEMBLY) != name:
                engine.set_assembly(doc, d, name, lib)
                d = doc.Objects.FindId(i)
            r = engine.set_layers(doc, d, new_layers, lib)
            for w in r.warnings:
                ui.say("  warning: " + w)
        doc.Views.Redraw()

    while True:
        layers = stack.current(lib, doc.Objects.FindId(ids[0]))
        full = [lib.resolve_layer(s) for s in layers]
        at = min(at, len(layers) - 1)
        now = full[at]
        go = RI.Custom.GetOption()
        go.AcceptNothing(True)
        go.AcceptUndo(bool(undo))
        go.SetCommandPrompt("Layers of {}: exterior side first (Enter when done)".format(asm_name))
        go.Note("{} in all. Click a layer to change it.".format(units.format_inches(wallkind.total_thickness(full), 64)))
        i_layer = ui.add_option_list(go, "Layer", [stack.describe(s, i) for i, s in enumerate(full)], at, look="rows",
                                     labels=["{}   {}".format(wallkind.layer_name(s, i), units.format_inches(units.parse_length(s.get("thickness", 0)), 64))
                                             for i, s in enumerate(full)])
        i_t = ui.add_option_text(go, "Thickness", units.format_inches(units.parse_length(now.get("thickness", 0)), 64), check=_thickness)
        i_m = -1
        if now.get("material"):
            shown = materials if now["material"] in materials else materials + [now["material"]]
            i_m = ui.add_option_list(go, "Material", shown, shown.index(now["material"]), labels=shown)
        i_as = ui.add_option_text(go, "SaveAs", "", label="Save as a new style")
        acts = dict((go.AddOption(k, label=s), k) for k, s in (
            ("Replace", "Another layer here"), ("Insert", "New layer before it"), ("Append", "New layer inside"), ("Remove", "Remove it"),
            ("ToExterior", "Move it out"), ("ToInterior", "Move it in"), ("Mirror", "Turn the stack"), ("Reset", "Back to the style")))
        res = go.Get()
        if res == RI.GetResult.Undo:
            apply(*undo.pop())
            asm_name = meta.get(doc.Objects.FindId(ids[0]), meta.ASSEMBLY)
            continue
        if res != RI.GetResult.Option:
            break
        i = go.OptionIndex()
        if i == i_layer:
            at = go.Option().CurrentListOptionIndex
            continue
        before = (copy.deepcopy(meta.params(doc.Objects.FindId(ids[0])).get("layers")), asm_name)
        op, new = acts.get(i), None
        try:
            if i == i_t:
                new = stack.set_thickness(layers, at, _thickness(ui.option_text(go)))
            elif i == i_m:
                mat = shown[go.Option().CurrentListOptionIndex]
                spec = dict(now, material=mat)
                if spec.get("name") in (None, now["material"]):
                    spec["name"] = mat
                new = stack.replace(layers, at, spec)
            elif i == i_as:
                new = _save_as(doc, lib, ids, asm_name, layers, ui.option_text(go))
                if new is None:
                    continue
                asm_name = new
                undo, changed = [], True        # the library holds it now
                continue
            elif op in ("Replace", "Insert", "Append"):
                spec = _choose_layer(lib)
                if spec is None:
                    continue
                if op == "Replace":
                    new = stack.replace(layers, at, spec)
                else:
                    at = at if op == "Insert" else len(layers)
                    new = stack.insert(layers, at, spec)
            elif op == "Remove":
                new = stack.remove(layers, at)
            elif op in ("ToExterior", "ToInterior"):
                step = -1 if op == "ToExterior" else 1
                new = stack.move(layers, at, step)
                at = min(len(layers) - 1, max(0, at + step))
            elif op == "Mirror":
                new = stack.mirror(layers)
            apply(new)                          # None (Reset): the style's own layers
        except Exception as ex:
            ui.say("That can't be done: {}".format(ex))
            continue
        undo.append(before)
        changed = True
    return ui.Result.Success if changed else ui.Result.Nothing


def _save_as(doc, lib, ids, asm_name, layers, name):
    """The stack as a style of its own, on these walls too. Its name, or None."""
    if not name:
        return None
    if name in lib.data["assemblies"] and lib.data["assemblies"][name].get("based_on") is None:
        ui.say("'{}' is a library style; choose another name.".format(name))
        return None
    path = lib.save_assembly(name, stack.as_assembly(lib, asm_name, layers))
    for i in ids:
        ui.report(engine.set_assembly(doc, doc.Objects.FindId(i), name, lib), "Retyped:")
    ui.say("Saved the style '{}' to {}".format(name, path))
    doc.Views.Redraw()
    return name
