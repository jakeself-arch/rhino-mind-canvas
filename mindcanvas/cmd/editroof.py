"""MCEditRoof: plate height, shape, pitch, overhangs, ridge direction, flip, framing system, style and detail level of
selected roofs (click the boundary or any part). Each change in the panel shows at once."""

from .. import engine, library, meta, props
from ..kinds import roof as roofkind
from . import liveedit, ui
from .editfloor import OTHER, SPACING, SYSTEM
from .floor import pick_edge_angle


def _ridge(lib, d):
    v = str(roofkind.settings(lib.assembly(meta.get(d, meta.ASSEMBLY)), meta.params(d)).get("ridge", "long"))
    return v if v in ("long", "short") else OTHER


def _set_ridge(lib, d, v):
    if v == OTHER:
        raise ValueError("Use Ridge along an edge for another direction")
    return {"ridge": v}


RIDGE = props.Field("ridge", "Ridge runs the", "choice", ("long", "short"), get=_ridge, put=_set_ridge)
RAFTERS = props.Field("spacing", "Rafter spacing", "length", get=SPACING.get, put=SPACING.put)


def along_edge(ds):
    doc, lib = ui.doc(), library.get()
    for d in ds:
        ang = pick_edge_angle(doc, d.Geometry, "Click the edge the ridge or eaves run along")
        if ang is not None:
            ui.report(engine.update_params(doc, d, {"ridge": ang}, lib), "Roof:")


def run():
    drivers = ui.select_drivers("Select roofs to edit", kind=roofkind.KIND)
    if not drivers:
        return ui.Result.Cancel
    return liveedit.run(drivers, props.fields(roofkind.KIND) + [RIDGE, RAFTERS, SYSTEM],
                        [("AlongEdge", "Ridge along an edge", along_edge)])
