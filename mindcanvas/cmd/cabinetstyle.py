"""MCCabinetStyle: the cabinet style window (eto/cabinetstyle.py). With cabinets selected it shows their
style: click another picture to switch, change a value to change every run that uses the style, or tick
"Only these cabinets" to detach them first. Its Pick from... button takes the look of cabinets you click."""

import scriptcontext

from .. import library, meta, props
from ..cabinets import edit
from . import ui


def pick(doc, lib, ids):
    """Click the cabinets to copy; the ones in `ids` take their look, and it becomes the active style."""
    src = ui.select_drivers("Click the cabinets whose look you want", kind=edit.KIND)
    if not src:
        return ui.Result.Cancel
    ds = [d for d in edit.runs(doc) if str(d.Id) in ids and d.Id != src[0].Id]
    try:
        edit.copy_style(doc, lib, src[0], ds)
    except Exception as ex:
        ui.say("Mind Canvas: {}".format(ex))
        return ui.Result.Failure
    name = meta.get(src[0], meta.ASSEMBLY)
    ui.set_current_assembly(edit.KIND, name, doc)
    ui.say("'{}' is the active style{}.".format(name, "; {} took it".format(props.kind_label(edit.KIND, len(ds))) if ds else ""))
    for d in ds:
        doc.Objects.Select(d.Id, True)
    doc.Views.Redraw()
    return ui.Result.Success


def run():
    doc = ui.doc()
    lib = library.get()
    from ..eto import cabinetstyle
    ids = scriptcontext.sticky.pop(cabinetstyle.PICK_KEY, None)
    if ids is not None:
        return pick(doc, lib, ids)
    ds = [d for d in props.selected(doc) if meta.get(d, meta.TYPE) == edit.KIND]
    cabinetstyle.open_editor(doc, lib, drivers=ds)
    return ui.Result.Success
