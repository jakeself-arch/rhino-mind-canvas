# Updates

`MCGetUpdates` (type `GU`, or **Updates** in the panel when nothing is selected) shows the version you are running, gets a
newer one, says what changed and goes back when you don't like it.

- **Nothing installs by itself.** Once a day it looks whether there is something new and then puts a button in the toolbar.
  You can switch that off in the window.
- **Rhino has to restart** to use another version. Until then it keeps the one it has loaded, and the window says so.
- **Your project folder is never touched.** Rhino runs its own copy from `%LOCALAPPDATA%\RhinoMindCanvas`, so it doesn't matter
  which branch the folder is on or whether it holds unsaved work.
- **Your own styles and profiles** are kept apart from the versions, in `library` in that same folder. `MCLibrary` opens it.
- **Main version** is what has been tested. **Test version** is that plus the builds that wait for a test.

## The first time
1. Open [install_rhino_mind.py](https://github.com/jakeself-arch/rhino-mind-canvas/blob/test-version/tools/install_rhino_mind.py) and press the
   download button at the top right of the file.
2. Open Rhino 8, run `_RunPythonScript` and pick that file in Downloads.
3. Type `MCSetup`. The first line says which version is running.

Running that file again repairs an installation. It is also the way out of 0.2.0-test.1 to 9, whose update window can't open in Rhino.

## Working from the project folder
`tools/install.py` in the project folder points the commands at that folder, for trying changes that aren't on GitHub yet. It says
which branch Rhino runs from then on. **Install** in `MCGetUpdates` points them back at an installed version.

## How it works
| File | What it does |
| --- | --- |
| `mindcanvas/updater.py` | Looks on GitHub, downloads, checks, switches, goes back. Plain Python without the rest of the package |
| `mindcanvas/eto/updates.py` | The window and the look once a day |
| `mindcanvas/updates_typed.py` | The same in the command line. `MCGetUpdates` uses it when the window can't open |
| `tools/mindcanvas_launcher.py` | Copied to the plugin's own folder. Every `MC...` name runs through it: it starts the command from the version that is on |
| `tools/install_rhino_mind.py` | The one file for the first install |

- A version is a complete folder, `versions\<number>-<commit>`. `active.json` says which one is on and which one Go back returns to.
  Switching writes that file and nothing else.
- Before a version is switched on, the download has to be the commit that was asked for, whole, complete, and every script and
  library file has to be readable. When anything fails, the version in use hasn't been changed.
- The first start of a version is a trial. When its main parts can't load, the launcher switches back to the one before and says why. A
  single command that can't load is only reported.
- Go back never leads to an installed version that `MCGetUpdates` can't leave again.
- Newer means another commit than the one installed, so an update shows up even when nobody raised the number.
- It downloads from GitHub without an account because the project is public. If it is made private, it uses the git on the computer
  and the GitHub sign-in git already has. It never asks for a password or stores one.

## For whoever builds the next feature
- `WHATS_NEW.txt`: a heading and a line for each change, in plain words. The window shows the lines the user doesn't have yet.
- `version.json`: raise the number when something is merged into main.
- `tests/in_rhino.txt`: scripts with a `run(doc)` that `MCTest` runs in an empty model.
- **Add a finished branch to the test version:**

  ```
  python tools/make_test_version.py --push --add claude/porches "Porches and decks" --pull 21 --test tests/test_porches.py --news "PO draws a porch on a floor edge."
  ```

  With `--at <commit>` only the finished part of a branch that goes on comes along.
  Run `python tools/make_test_version.py --push` after one of its branches changed. It merges into the branch `test-version`, runs the offline
  tests and only then pushes. main and the feature branches are only read. When two builds change the same lines it says where and how to go on.

To try an update in Rhino: [TEST-UPDATES.md](TEST-UPDATES.md). Offline tests: `tests/offline/test_updater.py`, `test_updates_window.py`, `test_make_test_version.py`.
