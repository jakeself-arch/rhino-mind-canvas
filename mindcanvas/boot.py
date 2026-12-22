"""Entry point used by the scripts in commands/.

    import mindcanvas.boot as b; b.run("wall")

Reloads the package first in dev mode (a `.dev` file in the project root),
then runs mindcanvas.cmd.<name>.run() and reports errors on the command line.
"""

import importlib
import traceback

import Rhino


# modules whose command has another name
NAMES = {"refreshdrawings": "MCRefresh", "assembly": "MCSetAssembly", "uitoggle": "MCUI"}


def command_name(name):
    """The command a module belongs to ("drawwall" -> "MCDrawWall")."""
    from mindcanvas import uicommands
    if name in NAMES:
        return NAMES[name]
    for c in uicommands.TOOLBAR + uicommands.COMMANDS:
        if c.command.lower() == "mc" + name:
            return c.command
    return "MC" + name.capitalize()


def run(name):
    from mindcanvas import dev
    dev.maybe_reload()
    tool = None
    try:
        from mindcanvas import launch, timing
        tool = command_name(name)
        timing.mark("tool start", again=False)
        launch.begin(tool)
        mod = importlib.import_module("mindcanvas.cmd." + name)
        return mod.run()
    except Exception as ex:
        Rhino.RhinoApp.WriteLine("Mind Canvas error: {}".format(ex))
        print(traceback.format_exc())
        return Rhino.Commands.Result.Failure
    finally:
        if tool:
            launch.ended()
