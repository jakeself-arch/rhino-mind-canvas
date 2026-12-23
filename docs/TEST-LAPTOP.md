# Laptop run: 0.2.0-test.20

The update with `GU`, `MCTest`, then a check by hand. test.19 went through all of this on Dec 22, by script. Nine faults and a wrong metal deck came out. test.20 fixes them, so
the steps under **What was wrong in test.19** matter most. All steps take about an hour, `MCTest` alone six to seven minutes.
Use a Rhino of its own with no model open that matters, and only copies of real models. "Restart" means close that Rhino and open it again.

**For each step write down:** as expected, or what you saw with the text of the command line, and whether a real mouse or a script did it. When a step fails, go on
with the next one. Pictures help for A3, E1, F1, G1 and H2.

## What was wrong in test.19
Do these first. Each was a fault on Dec 22 and is fixed in test.20, tested only outside Rhino so far.

| Step | It was | Now |
| --- | --- | --- |
| C1, C4, C6 | Ortho and Shift drew 3.6 degrees off, typed coordinates went to the mouse, no dotted lines with SmartTrack's Smart ortho off | Straight, exact, and the lines show |
| D1 | In Perspective and Front a click on a window often took the wall | The window, anywhere on it |
| D2 | A window dragged against another one didn't move | It stops there and is built there |
| D4 | A wall that was selected already was dragged by Rhino, without an outline | The outline follows |
| D7 | Undoing a Delete took two undos and left loose parts after the first | One undo |
| E1 | Black joints in the bottom course of the stone | Mortar, with small vents 3" high at most |
| F5 | `he` gave `Unknown command: he` | The cursor is in **Height** |
| H7 | A metal deck on an angled outline became plain slabs and lost 1-1/2" of its topping | Deck and the whole topping |
| I1 | Orange lines at door sills | None |

## The steps that need a real mouse
A script can press and drag through the plugin's own handlers (`Mouse(view).drag(a, b)` in `tests/test_direct.py`). It can't show where the
keyboard is, what Rhino's own click takes, or how a drag feels. When there is little time, do `MCTest` and these nine:

1. **C1** the dotted line from a point you clicked before
2. **D1** a click on a window, and nothing else is selected
3. **D2** dragging a window along its wall
4. **E2** two clicks on walls in plan with `WZ`
5. **E3** dragging the line in the small drawing in the panel
6. **F1** typing right after `CL`, and the arrow keys
7. **G2** changing the curve tool in the middle of a wall
8. **G4** one of Rhino's own curve commands inside `W`
9. **G5** dragging a round wall with another wall joined to it

## Before
1. Copy `%LOCALAPPDATA%\RhinoMindCanvas\active.json` to a temporary folder. In the project folder note the branch and `git status`. Nothing here should change that folder.
2. **Before the update**, with the version that is on now (`MCSetup` says which; the last one known on the laptop is test.19), in a new model in feet: `W` for a room
   of 24' x 16' with a wall across it, `OP` for two windows and a door, `FL`, `RF`, `CW` for a curtain wall beside the house, and a metal deck floor on an outline with one angled side. Save it as `old.3dm` in the
   temporary folder. It is the older model for step I.

## A. Update
| # | Do | Expect |
| --- | --- | --- |
| A1 | `GU` | The version that runs now, and **Version 0.2.0-test.20 is ready** (or a later one). What changed starts with Fixes from the test on your laptop. Not there yet: **Look again** |
| A2 | Click **Install 0.2.0-test.20** | Downloading, Unpacking, Checking, then **0.2.0-test.20 starts with the next Rhino** |
| A3 | Restart, `MCSetup`, `GU` | `0.2.0-test.20 is running now`. Toolbar and panel open. The window: **You have the newest version** and **Go back to** the version from before |

## B. MCTest
| # | Do | Expect |
| --- | --- | --- |
| B1 | A new, **empty** model in feet: `MCTest`. It clears the model it runs in. Leave mouse and keyboard alone | Fourteen scripts, all `OK`, and **Everything passed.** In this order: test_ui, test_updates, test_cabinets, test_finishes, test_light_brick, test_house, test_zones, test_snapping, test_panel_options, test_direct, test_older_tools, test_command_list, test_wall_curves, test_sheets |
| B2 | Paste the whole report into the chat, with its seconds | On test.19 all fourteen took 383 s, test_older_tools 107 s of it. In test.19 test_zones, test_snapping, test_direct, test_older_tools and test_wall_curves had something to say. All five should say `OK` now |

A script that says `LOOK` lists what is wrong under its name. If Rhino closes or stops, the report so far is in
`%LOCALAPPDATA%\RhinoMindCanvas\test-report.txt`.

For C to H open one new model in feet and run `MCSetup`. Osnap and SmartTrack on.

## C. Snapping
| # | Do | Expect |
| --- | --- | --- |
| C1 | Top view, `W`. Click three corners of a 24' x 16' room. Bring the mouse back over the start | A dotted line from the start. The fourth corner lands square, and a click on the start closes the room |
| C2 | `W` again, the mouse near a corner of the room | A small square jumps to the corner. A click starts the wall exactly there. Esc |
| C3 | `W`, start on the inside face of the long wall, go straight across to the other one | A diamond on the first face, a cross with "Wall face, in line" on the second. The wall is square and ends on the face |
| C4 | `W`, click a start in a free place, type `12`, Enter, click roughly to the right | A straight wall of 12'. Delete it |
| C5 | Osnap off, `W`, near a wall, then Esc and Osnap on again | A label says that Osnap is off. Walls no longer pull, points you clicked in this wall still do |
| C6 | `W`, type `30,0` Enter, then `30,20` Enter, with the mouse resting somewhere else in the view. Then `W`, a start, Ortho on (F8) or Shift held, a click roughly upward | The first wall ends exactly at 30,20. The second is exactly straight: `Angle` or its dimension shows 90 degrees. Delete both |

## D. Walls, windows and doors
| # | Do | Expect |
| --- | --- | --- |
| D1 | Look at the room. `OP`, two windows and a door in the outside walls, Esc. Click one window in Perspective, near its corners too, then in Front | No orange or blue lines anywhere. Only that window is selected, with its frame, glass and trim |
| D2 | Drag the window along the wall, let go. Then the door. Ctrl+Z twice | An outline follows with the distances on both sides, and one rebuild comes when you let go. It stops beside the other window and is built there. Each Ctrl+Z puts one back |
| D3 | Click the wall across, away from windows | All of it is selected, with arrows and a dot at each end |
| D4 | Drag it sideways while it is selected. Ctrl+Z, Ctrl+Y. Then `Move` it 2' with Rhino's own command, Ctrl+Z | An outline follows without delay. The wall moves and stays selected. One undo and one redo, and one undo for `Move` |
| D5 | Drag an outside wall outward, then the dot at a corner. Ctrl+Z once each | The walls joined to it follow and the corners stay closed. Its windows stay in it |
| D6 | `Copy` an outside wall with a window 30' away. `Mirror` the copy | The copy has its window. After the mirror its outside is mirrored too |
| D7 | Click the copy, press Delete, Ctrl+Z | Wall and window go together, no line stays, and one Ctrl+Z brings both back |

## E. Split by height
| # | Do | Expect |
| --- | --- | --- |
| E1 | In the Top view select an outside wall (**Ext - 2x6 Wood, Fiber Cement**). Press **Add a base** under **Split by height** in the panel | The panel shows a small drawing of the wall and a card for each part. The bottom turns to stone with a thin metal cap. No black joints in the bottom course |
| E2 | Press **Add a step**, type `4'` Enter in one of the two height boxes. Esc, `WZ`, click two other walls in plan, away from their middle, Enter | The line steps up. Both walls get the base, and the panel shows their parts |
| E3 | Drag the line in the small drawing. In a 3D view drag it with its handle, then drag a step along the wall. Ctrl+Z three times | Each drag goes back with one undo |
| E4 | Drag a window of that wall across the line | Both parts are cut around it, with one frame and nothing inside |
| E5 | `WZ`, click beside a wall, Esc. Then select three plain walls and press **Add a base**, Ctrl+Z | The view says that there is no wall. All three get the base, and one Ctrl+Z takes it back |

## F. Finding a command, and the panel
| # | Do | Expect |
| --- | --- | --- |
| F1 | `CL`, and type `stone base` without clicking first. Arrow down, arrow up, Enter, Esc | The cursor is in the search box. **Split by height** is on top, the arrows mark a row, and Enter starts it |
| F2 | `CL` with a wall selected. Then type `round wall`, `make the wall taller` and `sectoin` | Six closed groups, with **For this wall** above them. On top each time: Wall, Wall settings, Section cut |
| F3 | Point at **Siding**, press **+**. `Ctrl+K`, type `stone base` | Siding is under **Kept on top**, also after the next restart. Ctrl+K shows the same results as the tab |
| F4 | `W`, click a start, type `12'` in **Height**, Enter, click the next point | The panel shows style, height and location line. The command line shows a prompt and **no list of options**. The wall is 12' high, without another click in between. Esc |
| F5 | `W`, type `he` Enter, then `tall` Enter in the box, Esc | The cursor is in **Height** (test.19 said `Unknown command: he`). A sentence says why `tall` can't be used, and the command goes on. Then `OP`, `he` Enter: it says that `he` could be Height or Head course. Esc |
| F6 | Run `OP`, `FL`, `RF`, `ST`, `CW`, `CB` and `SD`, one after the other, Esc each | Each shows its settings in the panel and none in the command line |
| F7 | Select a wall, `MCEdit`, change its height, press **Undo** in the panel, change it again, **Done**, Ctrl+Z | Each change shows at once. Undo takes one back. One Ctrl+Z after Done puts the wall back |

## G. Walls with curve tools
| # | Do | Expect |
| --- | --- | --- |
| G1 | `W`, click **Arc** at the top of the panel, click two ends, pull the bend, click | Ten tools stand at the top of the panel. The wall itself follows the mouse and is built like that |
| G2 | **Lines**, two clicks, then **Smooth**, four clicks and a click on the start | The straight wall is built when the tool changes. The smooth one closes |
| G3 | **Circle**, `8'` in Radius, Enter, one click. Then **Smooth** with a very sharp turn, Enter, Ctrl+Z | A round wall. The sharp bend turns black, the label says why, Enter is refused, and Ctrl+Z takes one point back |
| G4 | **Rhino**, **Conic**, and follow Rhino's own questions in the command line. Esc | The wall comes when the curve is done, and the panel is back |
| G5 | Draw a straight wall that ends on the round one. Drag the round wall by its body, then by a dot. Ctrl+Z twice | It keeps its shape, and the straight wall follows. One undo each |
| G6 | `OP`, a 3' window in the round wall, and slide it round | It follows the bend. One that is too wide says which width fits |

## H. Floors, roofs, stairs, curtain walls
| # | Do | Expect |
| --- | --- | --- |
| H1 | `FL`, click inside the room. Select the floor, drag the arrow in the middle of one side | An outline with the new area, then the floor reaches there. One undo |
| H2 | `RF`, hold the mouse inside the house, then click | The roof's planes and ridge show **before** the click, and the roof is built like that |
| H3 | Select the roof, drag its overhang, then its pitch | The outline shows the new roof and the tag says the size. One undo each |
| H4 | `ST`, click two points 14' apart beside the house | Every tread shows before the second click, with the number of risers. Select it and drag its end: treads are added or taken away |
| H5 | `CW`, click two points 20' apart. Select it and drag a grid line | Every pane shows before the click. The bays beside the line change and the others stay |
| H6 | `OP`, an aluminum door in the second bay. Drag the **dot** at the start of the curtain wall 2' outward | The grid line from H5 and the door **stay where they are**, and only the first bay gets wider. One undo |
| H7 | Draw a closed polyline with one angled side, `FL` on it with a metal deck style. Select the floor, press Delete, Ctrl+Z | Real deck under concrete, no message about slabs. No orange line, the line goes with the floor, and one undo brings both back |

## I. The older model, and going back
| # | Do | Expect |
| --- | --- | --- |
| I1 | Open a **copy** of `old.3dm` | It looks as it did, with no orange or blue lines. Click and drag a wall and a window |
| I2 | `UP`, Enter | Everything is rebuilt and looks the same, except that the angled metal deck floor gets its deck and whole topping (2-1/2"). Coming from test.16 or older, the roof and the curtain wall have fewer objects than before |
| I3 | Add a base to one wall and draw a round wall. Save. `GU`, **Go back**, restart, `MCSetup`, open that copy | The version from before runs. Both new walls are there. On test.19 or older the outlines of floors, roofs and stairs show again, and a floor copied there and then deleted leaves its curve. On test.15 or older the orange and blue lines show again. test.11 doesn't know split walls: don't edit that wall there, or it is drawn with one type until test.20 rebuilds it |
| I4 | There: add a window with `OP` to a plain wall, and copy another wall with `Copy`. Save | The window is built. On test.15 or older the copied wall is only its pieces |
| I5 | `GU`, **Install 0.2.0-test.20**, restart, `MCSetup`, open the copy | No download this time. The copied wall is a wall that drags, and a copy of the wall with the new window has that window too |
| I6 | Compare the project folder with your note | Same branch, same unsaved files |

At the end test.20 is on. Don't save over any model that was there before.

**When an update goes wrong:** run [install_rhino_mind.py](../tools/install_rhino_mind.py) as it is on GitHub and restart. It gets the newest version.
How updates themselves were tested before is in [TEST-UPDATES.md](TEST-UPDATES.md).
