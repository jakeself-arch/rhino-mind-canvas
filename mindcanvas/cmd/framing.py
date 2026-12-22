"""MCFraming: the framing system (wood / metal), stud spacing and gauge of walls. Each change in the panel shows at once."""

from .. import library, meta, props, units
from ..components import framing as studs
from ..kinds import wall as wallkind
from . import liveedit, ui


def framing_layers(lib, driver):
    """Names of the framing layers in a wall's (possibly per-wall) layer stack."""
    return [wallkind.layer_name(spec, i) for i, spec in enumerate(wallkind.effective_layers(lib, driver))
            if spec.get("component") == "framing"]


def _now(lib, d, key):
    """An option of the first framing layer: the wall's own, else its style's."""
    names = framing_layers(lib, d)
    own = (meta.params(d).get("overrides") or {}).get(names[0], {}).get(key) if names else None
    if own is not None:
        return own
    for spec in wallkind.effective_layers(lib, d):
        if spec.get("component") == "framing":
            return (spec.get("options") or {}).get(key)
    return None


def _put(lib, d, fn):
    ov = dict((k, dict(v)) for k, v in (meta.params(d).get("overrides") or {}).items())
    for name in framing_layers(lib, d):
        fn(ov.setdefault(name, {}))
    return {"overrides": ov}


def _system(lib, d):
    return str(_now(lib, d, "system") or studs.DEFAULT_SYSTEM)


def _set_system(lib, d, v):
    def go(o):
        if o.get("system") != v:
            for k in ("stud", "gauge"):
                o.pop(k, None)          # a 2x6 is not a metal stud
        o["system"] = v
    return _put(lib, d, go)


def _spacing(lib, d):
    v = _now(lib, d, "spacing") or lib.framing_system(_system(lib, d)).get("spacing") or 16
    return round(units.parse_length(v), 4)


def _set_spacing(lib, d, v):
    if not 4.0 <= v <= 96.0:
        raise ValueError("Studs stand 4\" to 8' apart")
    return _put(lib, d, lambda o: o.update(spacing=v))


def _gauge(lib, d):
    v = _now(lib, d, "gauge")
    return str(int(v)) if v else "auto"


def _set_gauge(lib, d, v):
    return _put(lib, d, lambda o: o.pop("gauge", None) if v == "auto" else o.update(gauge=int(v)))


def run():
    lib = library.get()
    drivers = [d for d in ui.select_drivers("Select framed walls", kind="wall") if framing_layers(lib, d)]
    if not drivers:
        ui.say("No walls with a framing layer selected.")
        return ui.Result.Cancel
    systems = sorted(n for n, sd in lib.data["framing"].items() if sd.get("use", "walls") == "walls")
    fields = [props.Field("system", "Framing", "choice", systems, get=_system, put=_set_system),
              props.Field("spacing", "Stud spacing", "length", get=_spacing, put=_set_spacing)]
    if any(lib.framing_system(n).get("type") == "metal" for n in systems):
        fields.append(props.Field("gauge", "Gauge of metal studs", "choice", ("auto", "20", "18", "16"), get=_gauge, put=_set_gauge))
    return liveedit.run(drivers, fields, title="Framing")
