# Trying the test version

One version with the new toolbar and panel, wall types by height, cabinets, siding and trim, lighter brick, the house starter, drawing sets, and one-click updates.
Its first run in Rhino on Dec 21 found faults, and they are fixed from 0.2.0-test.10 on. Updating, going back and
`MCTest` passed there with 0.2.0-test.11. Wall types by height, snapping,
walls, windows and doors that you click and drag themselves, walls with curve tools, the search for commands, settings in the panel, and the reworked floors, roofs, stairs and curtain walls came after that and are new to Rhino. Steps that need a hand on the mouse are still untried.
Every option named below is a setting in the panel while the command runs, with these names or plainer ones ([the list](COMMANDS.md)).
If a step goes wrong, copy what Rhino's command line says, paste it into the chat and go on with the next step.

## Install
If you have 0.2.0-test.1 to 9, do these steps too: `GU` can't open there. From 0.2.0-test.10 on, `GU` does it with a click:
**Look again**, **Install**, restart Rhino, `MCSetup`, then step 4.

1. Open [install_rhino_mind.py](https://github.com/jakeself-arch/rhino-mind-canvas/blob/test-version/tools/install_rhino_mind.py) and press the download
   button at the top right of the file. Your project folder stays as it is.
2. Open Rhino 8. Run `_RunPythonScript` and pick the file in Downloads. It ends with "is installed".
3. Type `MCSetup`. The first line should say that a test version is running, and the toolbar and panel open.

## Let it check itself
4. Open a new, empty model in feet and type `MCTest`. It builds and clears things for several minutes, and Rhino is busy
   meanwhile: it also times the old, heavy brick against the light one. One part plays a user, so panels and prompts come and go by themselves: leave the
   mouse alone, and press Esc once if nothing moves for 20 seconds. Then it copies a report. Paste that into the chat, whatever it says. When Rhino
   closes halfway, the report so far is in `%LOCALAPPDATA%\RhinoMindCanvas\test-report.txt`.

## By hand, in another new model
A command shows its settings in the panel while it runs. Rhino's command line keeps only the prompt. `CL` finds any command: type what you want to do, like `stone base`.

5. **House starter:** type `HS`, Enter, Enter. The file should get feet and inches, layers, levels, dimension styles, named views and
   six empty sheets, A-001 to A-202. Ctrl+Z once takes all of it away. Ctrl+Y brings back everything but the sheets, and `RS` puts those back.
   If Ctrl+Y does nothing, type `HS`, Enter, Enter again and note that. Then type `HS` once more, press **12' ceilings** in the panel, pick the
   24" floor and press **Done**: Level 2 moves up. `VW` > `Level1` opens the plan to draw in.
6. **Walls:** `W` Enter, click the four corners of a house, close it, draw a wall across, Esc. They should be as tall as Level 1. No orange line
   should show. Click the middle wall: all of it is selected, with arrows and a dot at each end. Click a distance and type `8' 6`. Ctrl+Z once puts it back.
   Drag the wall sideways, then an outside wall: the walls joined to it follow. Drag the dot at a corner. Ctrl+Z once puts each back.
   **Snapping**, with Osnap and SmartTrack on: a small mark jumps to corners and faces of the walls that are there and to the points you clicked before. A
   dotted line shows what you are in line with.
7. **Openings, floor, roof:** `OP`, then `FL` and `RF` with a click inside the house. The floor should have open web trusses, and
   the roof's planes show under the mouse before you click.
   `VW` > `SectionA` cuts through it. Click a window: only the window is selected. Drag it along the wall, then a door. Ctrl+Z once puts each back.
   **Floors, roofs, stairs, curtain walls:** click the roof and drag one side of it, then its overhang. Type `ST` and click two points: every tread shows
   before the second click. Drag the end of the stair. Draw a curtain wall, then drag a grid line and an end. Ctrl+Z once puts each back.
   **Curved walls:** `W`, click **Arc**, **Circle** or **Smooth** at the top of the panel and draw. The wall follows the mouse. Drag a round wall when it is done.
8. **Settings in the panel:** `W` Enter, click a start point, type `12'` in **Height** and Enter, then click the next point. Then `WS`, change a layer's thickness. Every wall with that style follows.
9. **Wall types by height:** select an outside wall in the Top view and press **Add a base** under **Split by height** in the panel. The bottom turns to
   stone with a thin cap. Press **Add a step**, type `4'` in one of the two height boxes, then drag the line in the small drawing. Ctrl+Z once puts it back.
   Then Esc, `WZ`, and click two other walls in plan.
10. **Cabinets:** `CB`, click along an inside wall past a window, Enter. Then `CP`, pick a sink in the panel, click a base cabinet. `CE` on the run and
   change a width.
11. **Shelves:** `CB`, set the run to shelves in the panel, click three points around a corner, Enter.
12. **Siding and trim:** `SD` and click an outside face of a wall with a window, then `TM` on an inside face. Move the window: both follow.
13. **Light brick:** open **a copy** of a model with brick. Type `_TestMaxSpeed` and note the time. Type `LB`, Enter, copy the line it prints, and
    run `_TestMaxSpeed` again in the same view. The brick should look the same. Ctrl+Z once brings the old bricks back, Ctrl+Y the light ones.
    Move a window in that wall: the brick follows.
14. **Sheets:** in the model from step 5, type `SH`, Enter. The empty plans and elevations fill in on the same sheets, and new sheets come for
    the sections and the schedules. On the plan sheet, the section and exterior elevation tags are short solid black triangles with the number
    and sheet beside them. Move a window, go back to the plan sheet, which now says **Out of date**, and type `RS`: only some
    drawings are drawn again. Type `PC` to see what it finds before printing.
15. **Updates:** `GU` opens the window. It should show the version you run and say that it is the newest.
16. **Your own work:** in the copy from step 13, change one wall.


## Going back
`GU`, **Go back**, restart Rhino. That returns to the version you had before. After the first install that is your project folder, as it was.
There `GU` offers to switch to the newer version again.

Your models open in the older version too, and nothing in them is rebuilt. Up to 0.2.0-test.15 the orange and blue lines of walls, windows and doors show again.
Up to 0.2.0-test.19 the orange outlines of floors, roofs and stairs show again too. One that you copy there and then delete leaves its outline behind.
Walls can be selected, moved and changed there. A wall you copy there is only its pieces. It becomes a wall when you open the model in 0.2.0-test.18 or later.
Curved walls from the newest version open and rebuild in the older ones, and split walls do from 0.2.0-test.12 on. Up to 0.2.0-test.11 a split wall is drawn
with one type as soon as you change it there. A newer version draws its parts again with `UP`.
From 0.2.0-test.19 on, a window that is too wide for a tight bend is refused. If an older model has one, a rebuild with `UP` leaves it out and says which width fits.
Floors, roofs and curtain walls that 0.2.0-test.17 or later made hold many pieces in one object. Up to 0.2.0-test.16 schedules count those objects as one piece,
so type `UP`, Enter there first. That rebuilds everything the older way.

## The longer lists
[Laptop run](TEST-LAPTOP.md), [toolbar and panel](TESTING-UI.md) from step 6, [settings in the panel](COMMANDS.md#try-it-with-the-mouse), [snapping](SNAPPING.md#try-it-with-the-mouse), [walls, windows and doors](DIRECT.md#test-it-in-rhino), [wall types by height](WALL-ZONES.md#test-it-in-rhino), [cabinets](CABINETS.md#first-test-in-rhino) from step 4,
[floors, roofs, stairs and curtain walls](OLDER-CODE.md),
[siding and trim](SIDING-AND-TRIM.md#first-test-in-rhino) from step 3, [light brick](LIGHT-BRICK.md#first-test-in-rhino) from step 6, [house starter](HOUSE.md) from its step 5,
[drawing sets](SHEETS.md#testing-it-in-rhino-8) from step 4 (`MCTest` has done step 3 and leaves that file open). Skip their steps about branches.
