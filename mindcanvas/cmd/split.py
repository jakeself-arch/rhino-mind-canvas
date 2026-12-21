"""MCSplit (SP): cut a wall in two where you click. Both halves keep the style, the settings and their windows and
doors."""

import Rhino

from .. import launch, library, runs, safe, units, wallnet
from . import pick, ui

RI = Rhino.Input


def run():
    doc = ui.doc()
    ds = [d for d in pick.props.selected(doc) if pick.props.meta.get(d, pick.props.meta.TYPE) == "wall"]
    d = ds[0] if len(ds) == 1 else pick.one(doc, "Click the wall to split", ("wall",))
    if d is None:
        return ui.Result.Cancel
    crv = d.Geometry
    while True:
        gp = launch.stoppable(RI.Custom.GetPoint())
        gp.SetCommandPrompt("Where to split it")
        gp.Constrain(crv, False)
        if gp.Get() != RI.GetResult.Point:
            return ui.Result.Cancel
        ok, t = crv.ClosestPoint(gp.Point())
        station = crv.GetLength(Rhino.Geometry.Interval(crv.Domain.T0, t)) if t - crv.Domain.T0 > 1e-12 else 0.0
        try:
            a, b = wallnet.split(doc, library.get(), d, units.to_inches(doc, station))
        except runs.Refused as ex:
            ui.say(str(ex))
            if crv.IsClosed or "solid" in str(ex):
                return ui.Result.Cancel
            continue
        except safe.EditFailed as ex:
            return pick.say_failed(ex)
        pick.keep(doc, [b])
        return ui.Result.Success
