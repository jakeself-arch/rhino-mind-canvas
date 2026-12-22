# Laptop run: from 0.2.0-test.11 to 0.2.0-test.18

The update with `GU`, `MCTest`, then a short check of everything that is new to Rhino since test.11. About 45 minutes, a good part of it `MCTest` alone.
Use a Rhino of its own with no model open that matters, and only copies of real models. "Restart" means close that Rhino and open it again.

**For each step write down:** as expected, or what you saw with the text of the command line, and whether a real mouse or a script did it. When a step fails, go on
with the next one. Pictures help for A3, C5, D1 and G2.

By script, `Mouse(view).drag(a, b)` in `tests/test_direct.py` presses, moves and lets go through the plugin's own handlers. It can't show how a drag
feels or whether Rhino's own click takes the right thing, so do C1, C2, D1, D2 and G2 with a real mouse where you can.

## Before
1. Copy `%LOCALAPPDATA%\RhinoMindCanvas\active.json` to a temporary folder. In the project folder note the branch and `git status`. Nothing here should change that folder.
2. **Still on test.11**, in a new model in feet: `MCSetup`, `W` for a room of 24' x 16' with a wall across it, `OP` for two windows and a door, `FL`, `RF`, and
   `CW` for a curtain wall beside the house. Save it as `old.3dm` in the temporary folder. It is the older model for step H.

## A. Update
| # | Do | Expect |
| --- | --- | --- |
| A1 | `GU` | Running now 0.2.0-test.11, and **Version 0.2.0-test.18 is ready** (or a later one). What changed starts with Fixes to walls and curtain walls and goes down to Wall types by height. Not there yet: **Look again** |
| A2 | Click **Install 0.2.0-test.18** | Downloading, Unpacking, Checking, then **0.2.0-test.18 starts with the next Rhino** |
| A3 | Restart, `MCSetup`, `GU` | `0.2.0-test.18 is running now`. Toolbar and panel open. The window: **You have the newest version** and **Go back to 0.2.0-test.11** |

## B. MCTest
| # | Do | Expect |
| --- | --- | --- |
| B1 | A new, **empty** model in feet: `MCTest`. It clears the model it runs in. Leave mouse and keyboard alone | Twelve scripts, all `OK`, and **Everything passed.** In this order: test_ui, test_updates, test_cabinets, test_finishes, test_light_brick, test_house, test_zones, test_snapping, test_panel_options, test_direct, test_older_tools, test_sheets |
| B2 | Paste the whole report into the chat, with its seconds | The first six and test_sheets took 196 s together on test.11. Say which script is slow now |

A script that says `LOOK` lists what is wrong under its name. If Rhino closes or stops, the report so far is in
`%LOCALAPPDATA%\RhinoMindCanvas\test-report.txt`.

For C to G open one new model in feet and run `MCSetup`. Osnap and SmartTrack on.

## C. Snapping
| # | Do | Expect |
| --- | --- | --- |
| C1 | Top view, `W`. Click three corners of a 24' x 16' room. Bring the mouse back over the start | A dotted line from the start. The fourth corner lands square, and a click on the start closes the room |
| C2 | `W` again, the mouse near a corner of the room | A small square jumps to the corner. A click starts the wall exactly there. Esc |
| C3 | `W`, start on the inside face of the long wall, go straight across to the other one | A diamond on the first face, a cross with "Wall face, in line" on the second. The wall is square and ends on the face |
| C4 | `W`, click a start in a free place, type `12`, Enter, click roughly to the right | A straight wall of 12'. Delete it |
| C5 | Osnap off, `W`, near a wall, then Esc and Osnap on again | A label says that Osnap is off. Walls no longer pull, points you clicked in this wall still do |

## D. Walls, windows and doors
| # | Do | Expect |
| --- | --- | --- |
| D1 | Look at the room. `OP`, two windows and a door in the outside walls, Esc. Click one window in Perspective | No orange or blue lines anywhere. Only that window is selected, with its frame, glass and trim |
| D2 | Drag the window along the wall, let go. Then the door. Ctrl+Z twice | An outline follows with the distances on both sides, and one rebuild comes when you let go. It stops beside the other window. Each Ctrl+Z puts one back |
| D3 | Click the wall across, away from windows | All of it is selected, with arrows and a dot at each end |
| D4 | Drag it sideways. Ctrl+Z, Ctrl+Y | An outline follows without delay. The wall moves and stays selected. One undo, one redo |
| D5 | Drag an outside wall outward, then the dot at a corner. Ctrl+Z once each | The walls joined to it follow and the corners stay closed. Its windows stay in it |
| D6 | `Copy` an outside wall with a window 30' away. `Mirror` the copy | The copy has its window. After the mirror its outside is mirrored too |
| D7 | Click the copy, press Delete, Ctrl+Z | Wall and window go together, no line stays, and one Ctrl+Z brings both back |

## E. Wall types by height
| # | Do | Expect |
| --- | --- | --- |
| E1 | In the Top view select an outside wall (**Ext - 2x6 Wood, Fiber Cement**). Press **Add a base** under **Split by height** in the panel | The panel shows a small drawing of the wall and a card for each part. The bottom turns to stone with a thin metal cap |
| E2 | Press **Add a step**, type `4'` Enter in one of the two height boxes. Esc, `WZ`, click two other walls in plan, away from their middle, Enter | The line steps up. Both walls get the base, and the panel shows their parts |
| E3 | Drag the line in the small drawing. In a 3D view drag it with its handle, then drag a step along the wall. Ctrl+Z three times | Each drag goes back with one undo |
| E4 | Drag a window of that wall across the line | Both parts are cut around it, with one frame and nothing inside |

## F. The panel and the command list
| # | Do | Expect |
| --- | --- | --- |
| F1 | `CL` | The panel shows the **Commands** tab with every command, its key and what it does. Typing `roof` in the search box leaves the ones about roofs. A click on **Roof** starts it. Esc |
| F2 | `W`, click a start, type `12'` in **Height**, Enter, click the next point | The panel shows style, height and location line. The command line shows a prompt and **no list of options**. The wall is 12' high, without another click in between. Esc |
| F3 | `W`, type `he` Enter, then `tall` Enter in the box, Esc | The cursor is in **Height**. A sentence says why `tall` can't be used, and the command goes on |
| F4 | Run `OP`, `FL`, `RF`, `ST`, `CW`, `CB` and `SD`, one after the other, Esc each | Each shows its settings in the panel and none in the command line |
| F5 | Select a wall, `MCEdit`, change its height, press **Undo** in the panel, change it again, **Done**, Ctrl+Z | Each change shows at once. Undo takes one back. One Ctrl+Z after Done puts the wall back |

## G. Floors, roofs, stairs, curtain walls
| # | Do | Expect |
| --- | --- | --- |
| G1 | `FL`, click inside the room. Select the floor, drag the arrow in the middle of one side | An outline with the new area, then the floor reaches there. One undo |
| G2 | `RF`, hold the mouse inside the house, then click | The roof's planes and ridge show **before** the click, and the roof is built like that |
| G3 | Select the roof, drag its overhang, then its pitch | The outline shows the new roof and the tag says the size. One undo each |
| G4 | `ST`, click two points 14' apart beside the house | Every tread shows before the second click, with the number of risers. Select it and drag its end: treads are added or taken away |
| G5 | `CW`, click two points 20' apart. Select it and drag a grid line | Every pane shows before the click. The bays beside the line change and the others stay |
| G6 | `OP`, an aluminum door in the second bay. Drag the **dot** at the start of the curtain wall 2' outward | The grid line from G5 and the door **stay where they are**, and only the first bay gets wider. One undo |

## H. The older model, and going back
| # | Do | Expect |
| --- | --- | --- |
| H1 | Open a **copy** of `old.3dm` | It looks as it did, without the orange and blue lines. Click and drag a wall and a window |
| H2 | `UP`, Enter | Everything is rebuilt and looks the same. Note the object count of the roof and the curtain wall before and after: fewer after |
| H3 | Save. `GU`, **Go back to 0.2.0-test.11**, restart, `MCSetup`, open that copy | test.11 runs. The orange and blue lines show again. Everything else looks the same |
| H4 | There: add a window with `OP`, and copy a wall with `Copy`. Save | The window is built. The copied wall is only its pieces |
| H5 | `GU`, **Install 0.2.0-test.18**, restart, `MCSetup`, open the copy | No download this time. The lines are gone, the copied wall is a wall that drags, and a copy of the wall with the new window has that window too |
| H6 | Compare the project folder with your note | Same branch, same unsaved files |

At the end test.18 is on. Don't save over any model that was there before.

**When an update goes wrong:** run [install_rhino_mind.py](../tools/install_rhino_mind.py) as it is on GitHub and restart. It gets the newest version.
How updates themselves were tested before is in [TEST-UPDATES.md](TEST-UPDATES.md).
