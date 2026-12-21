#! python3
"""Runs tests/test_ui.py in the open Rhino. Open a NEW, EMPTY model first, then _RunPythonScript and pick this file.
The results are printed and saved as ui_test.log in the project folder."""
import os
import runpy
import sys

import Rhino

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from mindcanvas import dev
dev.reload_all()
mod = runpy.run_path(os.path.join(ROOT, "tests", "test_ui.py"))
lines = []


def say(*a):
    lines.append(" ".join(str(x) for x in a))
    print(lines[-1])


mod["run"].__globals__["say"] = say
ok = mod["run"](Rhino.RhinoDoc.ActiveDoc)
with open(os.path.join(ROOT, "ui_test.log"), "w") as f:
    f.write("\n".join(lines) + "\n")
Rhino.RhinoApp.WriteLine("Rhino Mind UI test: {} Details: ui_test.log in the project folder.".format(
    "all OK." if ok else "something needs a look."))
