"""What a command acts on: the selected assemblies when there are some, else the ones you click."""

import Rhino

from .. import props
from . import ui

RI = Rhino.Input


def getter(doc, prompt, kinds=None):
    go = RI.Custom.GetObject()
    go.SetCommandPrompt(prompt)
    go.SubObjectSelect = False
    go.GroupSelect = False

    def _ok(rh_obj, geom, ci):
        d = props.assembly_of(doc, rh_obj)
        return d is not None and (kinds is None or props.meta.get(d, props.meta.TYPE) in kinds)

    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(_ok))
    return go


def one(doc, prompt, kinds=None):
    """A clicked assembly (never the selection), or None."""
    from .. import launch
    go = launch.stoppable(getter(doc, prompt, kinds))
    go.EnablePreSelect(False, True)
    go.DeselectAllBeforePostSelect = False
    return props.assembly_of(doc, go.Object(0).Object()) if go.Get() == RI.GetResult.Object else None


def some(doc, prompt, kinds=None):
    """(assemblies, True when they were selected already)."""
    ds = [d for d in props.selected(doc) if kinds is None or props.meta.get(d, props.meta.TYPE) in kinds]
    if ds:
        return ds, True
    d = one(doc, prompt, kinds)
    return ([d] if d is not None else []), False


def keep(doc, ids):
    """Select these again after their parts were rebuilt."""
    doc.Objects.UnselectAll()
    for i in ids:
        doc.Objects.Select(i, True)
    doc.Views.Redraw()


def say_failed(ex):
    ui.say("Mind Canvas: {}".format(ex))
    return ui.Result.Failure
