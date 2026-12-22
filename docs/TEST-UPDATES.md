# Testing updates in Rhino

This ran on Dec 21 and passed. The next run, from test.11 on, is [TEST-LAPTOP.md](TEST-LAPTOP.md).

From 0.2.0-test.8 to 0.2.0-test.10 with the install file, from there to the newest version with `GU`, back, and forward again. About 15 minutes.
Do it in a Rhino of its own, with no model open that matters. "Restart" means close that Rhino and open it again.

`GU` can't do the first part. The window of 0.2.0-test.1 to 9 has the same fault as their toolbar (`BorderType` in place of `WindowStyle`),
so those versions can only be left with the install file.

Before you start, keep a copy of `%LOCALAPPDATA%\RhinoMindCanvas\active.json` and note `git status` and the branch in the project folder.

| # | Do | Expect |
| --- | --- | --- |
| 1 | On test.8: `MCSetup`, then `GU` | `Mind Canvas error: ... has no attribute 'None'`. No window. `active.json` is the same. When it does open, note that and go on |
| 2 | Copy [install_rhino_mind.py](../tools/install_rhino_mind.py) to a temporary folder. In the copy set `COMMIT = "21fcd452318f80cbc886d7660ea8fa131ae5e8c9"` (test.10). Run it with `_RunPythonScript` | `0.2.0-test.10 is installed.` In `active.json`: `current` is test.10, `previous` is the project folder or `null`, and never test.8 |
| 3 | Restart, `MCSetup` | `0.2.0-test.10 is running now`. The toolbar and the panel open |
| 4 | `GU` | The window opens: Running now 0.2.0-test.10, then **Version 0.2.0-test.11 is ready** (or a later one). What changed has one line under One-click updates. Rhino can be used while it looks. Take a picture of the window |
| 5 | Click **Install 0.2.0-test.11** | Downloading, Unpacking, Checking, then **0.2.0-test.11 starts with the next Rhino**. Note the seconds (the download is 1.3 MB). `MCSetup` still says test.10 |
| 6 | Restart, `MCSetup`, `GU` | `0.2.0-test.11 is running now`, the toolbar opens. The window: **You have the newest version** and **Go back to 0.2.0-test.10** |
| 7 | Click **Go back to 0.2.0-test.10**, restart, `MCSetup`, `GU` | test.10 runs, toolbar and window open, and test.11 is offered again |
| 8 | Click **Install 0.2.0-test.11**, restart, `MCSetup` | test.11 runs. No download this time, so it takes a second or two |
| 9 | Without internet: run `from mindcanvas import updater as u` and `u.Remote.branches = lambda self: (_ for _ in ()).throw(u.Offline("GitHub can't be reached."))` in Rhino's Python, then `GU`, **Look again** | **That didn't work**, the reason, and that you still have test.11. Restart afterwards |
| 10 | A broken window: `from mindcanvas.eto import updates` and `updates.close(); updates.Window = None`, then `GU` | `The updates window could not open`, then the same in the command line with the option `GoBack`. Enter changes nothing. Restart afterwards |
| 11 | A new, empty model in feet: `MCTest` | Seven scripts, all OK, `tests/test_updates.py` among them |
| 12 | Compare the project folder with your note | Same branch, same unsaved files |

At the end test.11 is on and Go back leads to test.10.

A click from a script: `w = updates.current()`, then `w.main.click(0, 0)` or `w.back.click(0, 0)`, let Rhino go on for a few seconds, and read
`w.headline.Text` and `w.detail.Text`. Do step 5 with the real mouse when you can.

**When something goes wrong:** run the install file as it is on GitHub (with `COMMIT` empty) and restart. It gets the newest version.
