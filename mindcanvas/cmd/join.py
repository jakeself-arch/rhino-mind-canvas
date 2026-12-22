"""MCJoin: how walls join (L / T joins between wall drivers, walls under floors and roofs). Pick walls, then set each end
in the panel; each change shows at once:

    Start / End  Auto (wrap at an L, core at a T) | Wrap | Miter | Butt | None (never join)
    Priority     at an L the wall with the higher priority runs through (default 0)
    Report       list the joins of the selected walls
"""

from .. import library, meta, props
from ..kinds import wall as wallkind
from . import liveedit, ui

STYLES = ("auto", "wrap", "miter", "butt", "none")


def _report(drivers):
    from ..joins import find
    doc, lib = ui.doc(), library.get()
    for d in drivers:
        ctx = wallkind.make_context(doc, lib, d, meta.get(d, meta.ASSEMBLY), meta.params(d))
        notes = find.describe(ctx)
        ui.say("Wall {} ({}):".format(str(d.Id)[:8], meta.get(d, meta.ASSEMBLY)))
        for n in notes or ["no joins"]:
            ui.say("  " + n)
        for w in ctx.warnings:
            ui.say("  warning: " + w)


def _end(key):
    def get(lib, d):
        v = str((meta.params(d).get("joins") or {}).get(key, "auto")).lower()
        return v if v in STYLES else "auto"

    def put(lib, d, v):
        joins = dict(meta.params(d).get("joins") or {})
        joins[key] = v
        return {"joins": dict((k, x) for k, x in joins.items() if x != "auto") or None}
    return get, put


def _priority(lib, d):
    return round(float(meta.params(d).get("join_priority", 0) or 0), 4)


def _set_priority(lib, d, v):
    if abs(v - round(v)) > 1e-9 or abs(v) > 100:
        raise ValueError("The priority is a whole number from -100 to 100")
    return {"join_priority": int(round(v)) or None}


FIELDS = [props.Field("start", "At its start", "choice", STYLES, get=_end("start")[0], put=_end("start")[1]),
          props.Field("end", "At its end", "choice", STYLES, get=_end("end")[0], put=_end("end")[1]),
          props.Field("priority", "Priority at a corner", "number", get=_priority, put=_set_priority)]


def run():
    drivers = ui.select_drivers("Select walls to join", kind="wall")
    if not drivers:
        return ui.Result.Cancel
    return liveedit.run(drivers, FIELDS, [("Report", "List the joins", _report)], "Wall joins")
