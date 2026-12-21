"""MCSetup: prepare the document for assembly-level detail and turn on live updates and the UI."""

from .. import engine, live
from . import ui


def run():
    doc = ui.doc()
    try:
        from .. import updater
        ui.say("Rhino Mind Canvas: {} is running (MCGetUpdates gets a newer one).".format(updater.running()["label"]))
    except Exception as ex:
        print("Mind Canvas version: {}".format(ex))
    engine.setup_document(doc)
    ui.say("Mind Canvas: absolute tolerance set to {:.6g} {} (= 0.001\").".format(
        doc.ModelAbsoluteTolerance, doc.ModelUnitSystem))
    if not live.is_on():
        live.enable()
        ui.say("Live update is ON (MCLive toggles it).")
    try:
        from .. import shell
        shell.enable()
        ui.say("The toolbar and the Properties panel are open. Press W and Enter to draw a wall, Ctrl+K to find a command "
               "(MCUI turns the UI off and on).")
    except Exception as ex:
        ui.say("The Rhino Mind UI could not start: {}. The commands still work.".format(ex))
    try:
        from .. import laylink
        laylink.enable()
        ui.say("Geometry on the 'MC Assemblies' layers becomes assemblies (MCAssemblyLayers makes them).")
    except Exception as ex:
        ui.say("Assembly layers skipped: {}".format(ex))
    try:
        from ..drawing import displaymode, patterns
        patterns.ensure(doc)
        displaymode.ensure()
        ui.say("Hatch patterns and the '{}' display mode are ready (MCDisplaySetup).".format(displaymode.NAME))
    except Exception as ex:
        ui.say("Drawing setup skipped: {}".format(ex))
    return ui.Result.Success
