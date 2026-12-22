"""MCSetAssembly: give the selected walls, floors or roofs another style. Each one clicked in the panel shows at once."""

from .. import meta, props
from . import liveedit, ui


def run():
    drivers = ui.select_drivers("Select walls, floors or roofs to give another style")
    if not drivers:
        return ui.Result.Cancel
    kind, same = props.by_kind(drivers)[0]
    if len(same) < len(drivers):
        ui.say("Changing the {}: one kind at a time.".format(props.kind_name(kind, 2)))
    return liveedit.run(same, [f for f in props.fields(meta.get(same[0], meta.TYPE)) if f.type == "assembly"], title="Style")
