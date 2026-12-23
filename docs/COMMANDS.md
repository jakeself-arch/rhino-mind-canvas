# Every command, and where its settings are

A command shows its settings in the panel while it runs, and each change counts at once. Rhino's command line keeps the prompt and lists
no options. `CL` opens this list in Rhino, as the **Commands** tab of the panel.

## Finding a command
Type what you want to do: `stairs`, `brick wall`, `cut a section`, `make the wall taller`. You don't need the command's name, and a typo is fine.
Enter starts the first result, the arrow keys mark another one, Esc empties the box. `Ctrl+K` opens the same search over the view, with the same results
in the same order.

Before you type, the tab shows:
- **For this wall** (or window, roof, stair): what fits the selection.
- **Kept on top**: point at any command and press **+**. The cross lets it go again. They stay between sessions and versions.
- **Last used**: the last five, however you started them.
- **All commands**: six groups. A click opens one and closes the one before.

What else each command is called is in `mindcanvas/findcommand.py` (`WORDS`). When a search doesn't find what you meant, that is the line to add your word to.

## Settings
- A box takes what you type with Enter, and the keyboard goes back to the view. A value it can't use stays there with the reason.
- **Done** does what Enter does, **Undo** what Ctrl+Z does while the command runs. Esc works as before.
- Quick typing still works: type the first letters of a setting in the command line and Enter, and the cursor is in its box. `he=9'` sets it.
  Letters that fit two settings say which ones. Rhino's own short words keep their meaning while you draw: `mid`, `end`, `int` and the other snaps, and
  aliases that run inside a command, such as `S` for Snap and `Z` for Zoom.
- With the panel closed, a command that has settings opens it and closes it again when it ends.
- If the panel can't open at all, the options are listed in the command line as they used to be.

**What became of the options**: `[ ]` a check box, `a | b` a choice in view, `list` a list, `styles` the styles with their layers, `box` a number,
length or name to type, *button* a button.

## Draw
| Command | Key | Settings in the panel |
| --- | --- | --- |
| MCDrawWall | W | Draw with Lines \| Arc \| Circle \| Ellipse \| Rectangle \| Polygon \| Smooth \| Control \| Pick \| Rhino, Drawn by choice, the boxes of the tool (Radius, Corner radius, Sides, Degree), Style styles, Height box, Location line list, [ ] Finish on the other side, *Arc next*, *Close the loop* (see CURVED-WALLS.md) |
| MCDrawCurtain | CW | Style styles, Height box, Spacing box, [ ] Flip, *Arc next*, *Close the loop* |
| MCOpening | OP | Type styles, Width, Height and Sill boxes, Swing In \| Out, Hinge Left \| Right, Head course None \| Soldier \| Sailor, [ ] Snap heads to the brick coursing |
| MCDrawFloor | FL | Style styles, Area Room \| Building, *Pick corners*, *From curves* |
| MCDrawRoof | RF | the same as MCDrawFloor |
| MCStair | ST | Style styles, Floor height, Width, Floors, Landings per floor, Elevation and Highest riser boxes, The line is its Left \| Right, *Arc next*, *Close the loop*, *From a curve* (adds a Laps box and [ ] Click landings after this) |
| MCCabinet | CB | Run list, Style styles, Above the counter list, Widest cabinet and Equal cabinets boxes, Dimensions choice, [ ] On the other side of the line, *From lines* |
| MCWallMass | WM | Style styles, A solid is choice, *Read others this way*, *Flip some*, *Give walls a mass*, [ ] Show the masses |
| MCOpeningMass | OM | Type styles, the sizes of MCOpening, *Give openings a mass*, [ ] Show the masses |
| MCDress | DM | Walls styles, Floors between list, [ ] A floor at the bottom too |
| MCWall | WA | Style styles, Height box, Location line list, [ ] Flip, Detail choice, *Draw one*, *Close* |
| MCCurtainWall | | Style styles, Height and Spacing boxes, Joints list, Detail choice, *Draw one* |
| MCFloor | | Style styles, Elevation box, Span choice, Framing choice, Detail choice, *Draw one* |
| MCRoof | | Style styles, Plate height, Pitch, Overhang and Rake boxes, Shape list, Ridge choice, [ ] Flip, Framing choice, Detail choice, *Draw one* |
| MCEntourage | | Figure list, Height box, [ ] Each one a little different, [ ] Mirror, *Turn to the view*, *Vary some*, *New from curves* |

## Change
Each change shows in the model at once. Undo takes the last one back while the command runs.

| Command | Key | Settings in the panel |
| --- | --- | --- |
| MCInspector | I | the Properties tab |
| MCFlip | FP | none |
| MCJoin | JN | At its start and At its end lists, Priority at a corner box, *List the joins* |
| MCSplit | SP | none |
| MCZones | WZ | Up to as a box, Style as styles. Walls selected first get their base without a prompt. The parts themselves are in the wall's properties under Split by height |
| MCMatch | MT | Copy list |
| MCEdit | | Style styles, Height and Base offset boxes, Location line list, [ ] Flip side, Detail level choice |
| MCLayers | | the layers in view, Thickness box, Material list, Save as a new style box, *Swap it*, *Add outside it*, *Add at the end*, *Remove it*, *Move it out*, *Move it in*, *Turn around*, *Reset to style* |
| MCFraming | | Framing choice, Stud spacing box, Gauge of metal studs choice |
| MCEditCurtainWall | | Style styles, Height, Base offset and Grid spacing boxes, Location line and Joints lists, [ ] Flip side, Detail level, grid, mullion and spandrel lists, bays, transoms, rows, slab tops and stack joints as boxes, *Grid editor*, *Click panels*, *Clear clicked panels* |
| MCCurtainGrid | | its own window |
| MCEditFloor | | Style styles, Elevation box, Elevation is at list, Joists span choice, Joist spacing box, Framing choice, Detail level, *Along an edge*, *Turn 90 degrees* |
| MCEditRoof | | Style styles, Plate height, Pitch, Overhang, Rake and Rafter spacing boxes, Shape list, Ridge runs the choice, [ ] Flip, Framing choice, Detail level, *Ridge along an edge* |
| MCEditStair | | Style styles, Floor to floor, Floors, Laps, Width, Elevation, Highest riser, Risers, Landings per floor, Landing depth and Slab under the steps boxes, side choice, Built as list, [ ] Up the other way, *Move the start*, *Click landings*, *Clear clicked landings* |
| MCEditOpening | | Type styles, Width, Height and Sill boxes, Swing, Hinge and Head course choices, [ ] Snap heads to the brick coursing, *Remove* |
| MCCabinetPiece | CP | A click list, It becomes list, Width box |
| MCCabinets | CE | the Properties tab |
| MCDelete, MCUpdate | , UP | none |

## Styles and finishes
| Command | Key | Settings in the panel |
| --- | --- | --- |
| MCStyles, MCPickStyle | WS, PS | the Styles tab; none |
| MCSetAssembly | | Style styles |
| MCPaintAssembly | | a list of what to paint, then Style styles |
| MCSiding | SD | Style styles (the patterns), A click covers list, From and Up to boxes; its style: every size as a box, Material list, Save as a new one box, *As in the library*, *Save to the library* |
| MCTrim | TM | Style styles (the trims), Part and Profile lists, sizes as boxes, Material list, *One profile only*, and the same style buttons |
| MCCabinetStyle, MCAssemblyEditor, MCPalette | CS, , PA | their own windows |
| MCAssemblyLayers | AL | [ ] Build from what I draw on them |
| MCProfileCapture | | Name box, Material list, Trim lists it list |
| MCLibrary, MCLightBrick | , LB | none |

## Measure
| Command | Key | Settings in the panel |
| --- | --- | --- |
| MCTempDims, MCMeasureTo, MCSchedule | TD, TC | none |
| MCCabinetDim | CD | Dimensions choice |
| _Dim | DI | Rhino's own command, with Rhino's own options |

## Views, drawings and sheets
| Command | Key | Settings in the panel |
| --- | --- | --- |
| MCHouse | HS | Stories choice, Every ceiling and Ceiling, level 1, 2, 3 boxes, *10', 12' ceilings*, Floor between the stories styles, Ground level box, [ ] Make the sheets too, *Use these from now on*, *Bring back deleted*, *Save as template* |
| MCView | VW | the views in view |
| MCSectionCut | SC | Scale list, [ ] Perspective, [ ] Cut level, as a plan, Shows this far behind and Cut height boxes |
| MCSheets | SH | Sheet size, Numbers like and Title block lists, [ ] for each kind of drawing, [ ] Make removed ones again, project texts as boxes, *Title block from a file* |
| MCAddDrawing | AD | What list, How deep it looks box, the views, levels and schedules as lists |
| MCEditDrawing | ED | Title and number boxes, Scale list, [ ] Shows doors, windows, callouts, *Look the other way*, *Follow the model*, *Put tags back*, *Draw it again*, *Take it out* |
| MCRefresh, MCPrintCheck | RS, PC | none; a *button* for each thing it can fix |
| MCMark, MCRenumber | MK, RN | the mark as a box; Numbers like list |
| MCDrawing | DR | Scale and Output lists, [ ] Tone on surfaces, [ ] Dots on the ground, [ ] Simplify walls for this scale, Save in box, *Draw only a window* |
| MCDrawingTag | | In drawings it is list, Put this mark on \| take it off |
| MCDisplaySetup | | Scale list, *Set the display mode up again* |

## Setup and updates
| Command | Key | Settings in the panel |
| --- | --- | --- |
| MCCommands, MCSearch, MCActions | CL | the lists themselves |
| MCHandles | VH | [ ] Arrows to drag, [ ] Labels under the mouse, [ ] Snap heads to the brick coursing |
| MCTiming | | *Start a new log*, *Stop*, *Show the times* |
| MCGetUpdates | GU | its own window |
| MCSetup, MCUI, MCLive, MCPurge, MCTest, MCPanel | | none |

## Left with Rhino on purpose
- Dragging a window with two clicks (*Draw only a window*), and Rhino's open and save dialogs for files.
- The name of a new cabinet style, asked by the cabinet style window itself.
- `MCGetUpdates` when its window can't open: then it asks in the command line, so an update can always be reached.

## Try it with the mouse
In a new, empty model run `MCTest` first (`tests/test_panel_options.py` plays a user at every command). Then, in a new model:

1. `CL` Enter. The cursor is in the search box: type `stone base` without clicking first. **Split by height** is on top. Clear it with the cross, type `roof`, Enter. Click in the view, then Esc.
   Select a wall: **For this wall** shows at the top. Point at **Siding** in **Styles and finishes**, press **+**, restart Rhino: it is still on top.
   `Ctrl+K`, type `stone base` again: the same results.
2. `W` Enter. The panel shows the wall's settings and the command line lists none. Click a start point. Click another style: the wall under
   the mouse changes. Type `12'` in **Height** and Enter, then click the next point without clicking anywhere else first.
3. Still in `W`: type `he` Enter. The cursor is in **Height**. Type `9'` Enter. Then press **Arc next** and click twice. **Undo**, **Done**.
4. Type `tall` in **Height** and Enter: a sentence says why not, and the wall goes on.
5. Select a wall and run `MCEdit`. Change the height, the location line and the style. Each shows at once. **Undo** takes one back. After **Done**, one Ctrl+Z takes back the rest.
6. `OP`: change type, width and swing while the window follows the mouse. `SD` and `TM`: pick a pattern, change a size.
7. `HS` in a new file: type each ceiling and change the stories, then press Esc: nothing was made.
8. Close the panel, run `W`: it opens. Esc: it closes again.
9. While `W` runs, click **Styles**, then back on **Properties**: the settings are still there.
