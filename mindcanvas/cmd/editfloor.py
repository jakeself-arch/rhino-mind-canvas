"""MCEditFloor: elevation, reference, joist span and spacing, framing system, style and detail level of selected floors
(click the boundary or any part). Each change in the panel shows at once."""

from .. import engine, library, meta, props, units
from ..kinds import floor as floorkind
from . import liveedit, ui
from .floor import framing_layer, pick_edge_angle, system_override

OTHER = "other"


def framing_option(lib, driver, key):
    """An option of the joist / rafter layer: the driver's own, else its style's."""
    name = framing_layer(lib, driver)
    if name is None:
        return None
    own = meta.params(driver).get("overrides", {}).get(name, {}).get(key)
    if own is not None:
        return own
    asm = lib.assembly(meta.get(driver, meta.ASSEMBLY))
    from ..kinds import wall as wallkind
    for i, spec in enumerate(meta.params(driver).get("layers") or asm.get("layers") or []):
        spec = lib.resolve_layer(spec)
        if wallkind.layer_name(spec, i) == name:
            return (spec.get("options") or {}).get(key)
    return None


def _span(lib, d):
    v = str(meta.params(d).get("span", "short"))
    return v if v in ("short", "long") else OTHER


def _set_span(lib, d, v):
    if v == OTHER:
        raise ValueError("Use Along an edge or Turn 90 degrees for another direction")
    return {"span": v}


def _spacing(lib, d):
    v = framing_option(lib, d, "spacing")
    return round(units.parse_length(v), 4) if v else None


def _set_spacing(lib, d, v):
    if v and not 4.0 <= v <= 96.0:
        raise ValueError("Joists stand 4\" to 8' apart (0 = as the style has them)")
    name = framing_layer(lib, d)
    if name is None:
        raise ValueError("This style has no joists or rafters")
    ov = dict(meta.params(d).get("overrides", {}))
    lay = dict(ov.get(name, {}))
    lay.pop("spacing", None)
    if v:
        lay["spacing"] = v
    ov[name] = lay
    return {"overrides": ov}


def _system(lib, d):
    return str(framing_option(lib, d, "system") or "wood") if framing_layer(lib, d) else None


def _set_system(lib, d, v):
    if v not in ("wood", "metal"):
        return {}
    return system_override(lib, d, v.capitalize(), {"overrides": dict(meta.params(d).get("overrides", {}))})


SPAN = props.Field("span", "Joists span", "choice", ("short", "long"), get=_span, put=_set_span)
SPACING = props.Field("spacing", "Joist spacing", "length", get=_spacing, put=_set_spacing)
SYSTEM = props.Field("system", "Framing", "choice", ("wood", "metal"), get=_system, put=_set_system)


def turn(ds):
    """The joists the other way, square to how they run now."""
    doc, lib = ui.doc(), library.get()
    for d in ds:
        ctx = floorkind.make_context(doc, lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
        ui.report(engine.update_params(doc, d, {"span": round((floorkind.angle_of(ctx.jdir) + 90.0) % 180.0, 4)}, lib), "Floor:")


def along_edge(ds):
    doc, lib = ui.doc(), library.get()
    for d in ds:
        ang = pick_edge_angle(doc, d.Geometry, "Click the edge the joists bear on")
        if ang is not None:
            ui.report(engine.update_params(doc, d, {"span": round((ang + 90.0) % 180.0, 4)}, lib), "Floor:")


def run():
    drivers = ui.select_drivers("Select floors to edit", kind=floorkind.KIND)
    if not drivers:
        return ui.Result.Cancel
    return liveedit.run(drivers, props.fields(floorkind.KIND) + [SPAN, SPACING, SYSTEM],
                        [("AlongEdge", "Along an edge", along_edge), ("Turn", "Turn 90 degrees", turn)])
