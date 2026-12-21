"""Development helpers: hot-reload the package inside a running Rhino.

Rhino keeps imported modules alive between script runs, so edits to the
package are not seen until the modules are dropped. Commands call
maybe_reload(), which reloads when a `.dev` file exists in the project root
and a source file changed since the last look (nothing changed: nothing is reloaded).
"""

import os
import sys

SEEN = "mindcanvas.dev.seen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def dev_mode():
    return os.path.exists(os.path.join(ROOT, ".dev"))


def newest():
    """The time of the last change to the package's files."""
    out = 0.0
    for folder, dirs, files in os.walk(os.path.join(ROOT, "mindcanvas")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith((".py", ".json")):
                out = max(out, os.stat(os.path.join(folder, f)).st_mtime)
    return out


def reload_all():
    """Drop every mindcanvas module so the next import reads fresh code.
    Live mode and the UI are switched off and back on so event handlers and windows use new code."""
    ensure_path()
    was_live = was_ui = False
    shell = sys.modules.get("mindcanvas.shell")
    if shell is not None:
        try:
            was_ui = shell.is_on()
            shell.disable()
        except Exception:
            pass
    live = sys.modules.get("mindcanvas.live")
    if live is not None:
        try:
            was_live = live.is_on()
            live.disable()
        except Exception:
            pass
    for name in list(sys.modules):
        if name == "mindcanvas" or name.startswith("mindcanvas."):
            del sys.modules[name]
    if was_live:
        import mindcanvas.live
        mindcanvas.live.enable()
    if was_ui:
        import mindcanvas.shell
        mindcanvas.shell.enable()


def maybe_reload():
    if not dev_mode():
        return
    import scriptcontext
    now = newest()
    if scriptcontext.sticky.get(SEEN) != now:
        scriptcontext.sticky[SEEN] = now
        reload_all()


def ensure_path():
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
