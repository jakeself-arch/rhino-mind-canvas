# Testing the new UI on your laptop

Nothing in this branch has run in Rhino yet. The logic passes offline tests against a stand-in for Rhino, and the
panel, toolbar and search were drawn with the real Eto library on Linux. These steps cover the rest. About 25 minutes.

## Get the branch (this is where it went wrong last time)

1. Close Rhino. It keeps old code loaded until it restarts.
2. Open a terminal (PowerShell) and run:

   ```
   cd "C:\Users\jakob\Desktop\BAC\Rhino Mind Canvas"
   git status
   git fetch origin
   git switch claude/rayon-ui
   git pull
   git branch --show-current
   ```

   The last line has to say `claude/rayon-ui`. Your folder may be sitting on another branch, and then Rhino runs that
   branch's code and shows no change. If `git switch` says your local changes would be overwritten, run
   `git stash -u` first, switch again, and get them back later on your old branch with `git stash pop`.
3. Check that the folder now has `commands\MCDrawWall.py`. If it doesn't, you are in another copy of the project.
4. Start Rhino 8 and run `_RunPythonScript`, then pick `tools\install.py` in that same folder. It lists the commands it added.
   `W` now draws a wall. Rhino's own W (SelWindow) moves to `SW`.

## The automatic test (2 minutes)

5. Open a **new, empty** model. Run `_RunPythonScript` and pick `tests\run_ui_test.py`. It should end with "all OK". It writes
   `ui_test.log` in the project folder: send that back if anything says FAIL. It stops by itself if the model has anything in it.

## By hand, in a new model in feet

6. Run `MCSetup`. The toolbar shows at the bottom of the active view and the panel at its right. Click another view, then
   resize the Rhino window: the toolbar follows.
7. Type `W` Enter. Click four corners of a 20' x 14' house and click the first corner again. The band shows the real
   thickness and the length. The tool stays on: draw a wall across the middle, press Enter, then Esc.
   - Click three points and press Esc without Enter. The wall you clicked should be built.
   - Press Ctrl+Z with a line half drawn. It should drop the last point.
   - Turn the tool off with its own toolbar button while it runs.
8. Select the middle wall. Two distances show. Click one, type `8' 6` and press Enter. The wall moves, the box closes, the wall
   stays selected.
   - Click the lock beside a number, then move the other wall. The distance should hold.
   - Type `900'` and then `abc`. Both should be refused with a sentence.
   - Press Ctrl+Z once. The wall goes back in one step.
9. Type `OP` Enter, place a window and a door, Esc. Select the window and type one of its distances. Select the door and press `FP`
   four times: it goes through its four swings.
10. Type `FL` Enter and click in a room. Try Area=Building too. Type `RF` Enter and click inside: the roof sits on the walls.
11. Styles tab (`WS`): open a style, change a layer's thickness, press Enter. Every wall with that style updates once. Ctrl+Z takes it
    back. Select one wall and press Detach, edit the style again: that wall stays as it is.
    - `PS` with a wall selected, then click another wall: its style is copied.
    - Press W and click another style in the panel while the tool is on. The band should change.
12. Ctrl+K, type `sec`, Enter. A section cut starts.
13. Right-click a selected wall (no dragging). The menu opens. Right-drag still turns or pans the view.
14. Split (`SP`), flip (`FP`), Delete from the menu, each followed by one Ctrl+Z.

## Your own files

15. **Copy** a model you already have and open the copy. Walls, floors and openings should look as before. Select a wall and
    change its height in the panel.
16. Open a second model, close the first, make a new one. The panel empties and nothing prints an error.
17. Save, close and reopen the model from step 11. The edited and detached styles are still there.

## Speed

18. Run `MCTiming`, choose On. In your largest model work for a minute or two: select walls, type a distance, drag a height
    arrow, edit a style, draw a wall. Run `MCTiming` again, choose Report. The numbers print, and every measurement is in
    `mindcanvas_timing.csv` in your temp folder (the report ends with its path). Send that file back in the chat. It decides what moves to C#.

## If something is off

- `MCUI` turns the whole UI off and on again. The older commands work without it.
- To go back: close Rhino, `git switch` to your old branch, start Rhino, run `tools\install.py` again.
- Aliases and Ctrl+K are removed with `_EditPythonScript`: `import runpy; runpy.run_path(r"<project folder>\tools\install.py")["uninstall"]()`
