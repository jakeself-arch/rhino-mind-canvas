"""MCEditStair: floor height, floors, laps, width, elevation, side, direction, start point, landings, risers, waist and
style of selected stairs (click the curve or the stair). Each change in the panel shows at once. Up the other way keeps
the stair where it is."""

from .. import engine, library, meta, props, units
from ..kinds import stair as stairkind
from . import liveedit, ui
from .stair import describe, pick_landings, pick_start


def _settings(lib, d):
    return stairkind.settings(lib.assembly(meta.get(d, meta.ASSEMBLY)), meta.params(d))


def _whole(what, lo, hi):
    def put(lib, d, v):
        if abs(v - round(v)) > 1e-9 or not lo <= v <= hi:
            raise ValueError("{} is a whole number up to {}".format(what[1], hi))
        return {what[0]: int(round(v)) or None}
    return put


def _landing_depth(lib, d):
    p = meta.params(d)
    return round(units.parse_length(p.get("landing_depth") or p.get("width", stairkind.DEFAULTS["width"])), 4)


def _set_landing_depth(lib, d, v):
    w = units.parse_length(meta.params(d).get("width", stairkind.DEFAULTS["width"]))
    return {"landing_depth": None if abs(v - w) < 1e-6 else v}


def _own(key, lo, hi, what):
    """A size that is only written down when it differs from the style's."""
    def get(lib, d):
        return round(units.parse_length(_settings(lib, d)[key]), 4)

    def put(lib, d, v):
        if not lo <= v <= hi:
            raise ValueError("{} is {} to {}".format(what, units.format_inches(lo), units.format_inches(hi)))
        base = units.parse_length(lib.assembly(meta.get(d, meta.ASSEMBLY)).get(key, stairkind.SETTINGS[key]))
        return {key: None if abs(v - base) < 1e-6 else v}
    return get, put


RISER, WAIST = _own("max_riser", 4.0, 12.0, "The highest riser"), _own("waist", 1.0, 48.0, "The waist")
FIELDS = [
    props.Field("max_riser", "Highest riser", "length", get=RISER[0], put=RISER[1]),
    props.Field("risers", "Risers (0 = as many as it takes)", "number", get=lambda lib, d: int(_settings(lib, d)["risers"] or 0),
                put=_whole(("risers", "The number of risers"), 0, 200)),
    props.Field("landing_count", "Landings per floor", "number", get=lambda lib, d: int(meta.params(d).get("landing_count") or 0),
                put=_whole(("landing_count", "The number of landings"), 0, 50)),
    props.Field("landing_depth", "Landing depth", "length", get=_landing_depth, put=_set_landing_depth),
    props.Field("waist", "Slab under the steps", "length", get=WAIST[0], put=WAIST[1])]


def _change(d, changes):
    doc, lib = ui.doc(), library.get()
    ui.report(engine.update_params(doc, d, changes, lib), "Stair:")
    ui.say("  " + describe(doc, lib, doc.Objects.FindId(d.Id)))


def start_point(ds):
    start, flip = pick_start(ui.doc(), ds[0].Geometry)
    changes = {}
    if start is not None:
        changes["start"] = start
    if flip is not None and bool(flip) != bool(meta.params(ds[0]).get("flip", False)):
        changes.update(props.companions(library.get(), ds[0], "flip", bool(flip)))
    if changes:
        _change(ds[0], changes)


def add_landings(ds):
    now = list(meta.params(ds[0]).get("landings") or [])
    new = pick_landings(ui.doc(), ds[0].Geometry, now)
    if new != now:
        _change(ds[0], {"landings": new or None})


def clear_landings(ds):
    for d in ds:
        if meta.params(d).get("landings"):
            _change(d, {"landings": None})
    ui.say("The landings you clicked are gone. Corner, floor and evenly spaced ones stay.")


def run():
    drivers = ui.select_drivers("Select stairs to edit", kind=stairkind.KIND)
    if not drivers:
        return ui.Result.Cancel
    closed = drivers[0].Geometry.IsClosed
    fields = [f for f in props.fields(stairkind.KIND) if f.key != "max_riser" and (closed or f.key != "laps")] + FIELDS
    actions = ([("StartPoint", "Move the start", start_point)] if closed else []) + [
        ("AddLandings", "Click landings", add_landings), ("ClearLandings", "Clear clicked landings", clear_landings)]
    return liveedit.run(drivers, fields, actions)
