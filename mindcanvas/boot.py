"""Entry point used by the scripts in commands/.

    import mindcanvas.boot as b; b.run("wall")

Reloads the package first in dev mode (a `.dev` file in the project root),
then runs mindcanvas.cmd.<name>.run() and reports errors on the command line.
"""

import importlib
import traceback

import Rhino


def _tool(name):
    """The toolbar's name for a tool command ("drawwall" -> "MCDrawWall"), else None."""
    from mindcanvas import uicommands
    for c in uicommands.TOOLBAR + uicommands.COMMANDS:
        if c.tool and c.command.lower() == "mc" + name:
            return c.command
    return None


def run(name):
    from mindcanvas import dev
    dev.maybe_reload()
    tool = None
    try:
        from mindcanvas import launch, timing
        tool = _tool(name)
        if tool:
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
