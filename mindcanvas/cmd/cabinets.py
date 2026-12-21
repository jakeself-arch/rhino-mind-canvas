"""MCCabinets: the elevation of a run of cabinets in a window. Click a cabinet and choose what it is, type
its width, drag it along the run, make everything equal again. The model follows each change
(eto/cabinets.py)."""

from .. import library, meta, props
from ..cabinets import edit
from . import ui


def run():
    doc = ui.doc()
    ds = [d for d in props.selected(doc) if meta.get(d, meta.TYPE) == edit.KIND]
    if not ds:
        ds = ui.select_drivers("Select a run of cabinets", kind=edit.KIND)
    if not ds:
        return ui.Result.Cancel
    from ..eto import cabinets
    cabinets.open_editor(doc, ds[0], library.get())
    if len(ds) > 1:
        ui.say("The window works on one run at a time; opened the first one.")
    return ui.Result.Success
