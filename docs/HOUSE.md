# The house starter

`HS` makes a file ready for a house. `VW` opens its plans, elevations and sections.

It is a command and not a finished .3dm, because a finished file would fall behind each time a wall style or a drawing
scale in the plugin changes. The command reads today's library, works in a file you already have open, and can save
itself as a Rhino template for File > New.

## What is in it

Every value sits in `library/house.json`. The last column is its name there.

| | Starting value | In `house.json` |
|---|---|---|
| **Units** | Feet, shown as feet and inches to 1/16". Tolerance 0.001" from `MCSetup` | `units` |
| **Stories** | 2 | `levels.stories` |
| **Grade** | 8" below the first floor | `levels.grade` |
| **Ceilings** | 10' on every floor. 12' is one click away | `levels.ceiling` |
| **Finish floor** | 1/2" allowed on top of the subfloor or slab. It is an allowance and isn't drawn | `levels.finish_floor` |
| **Wall style** | Ext - 2x6 Wood, Fiber Cement | `current_styles.wall` |
| **Floor style** | Floor - 18" Open Web Truss, OSB. 20", 22" and 24" are one click away | `current_styles.floor` |
| **Roof style** | Roof - Asphalt Shingle / 2x8 Rafters, Vented Attic | `current_styles.roof` |
| **Stair style** | Stair - Open Wood Treads | `current_styles.stair` |
| **Dimensions** | 1/8", 1/4" (in use), 1/2" and 1-1/2" scale, and one for the sheet. Arial, 3/32" text, ticks, text above the line, feet and inches to 1/16" | `dimensions` |
| **Views** | Aimed at a 60' x 40' house around the origin, then at your model once there is one. Plans cut 4' up | `views` |

**Heights.** You give the ceiling height and the truss depth, and the rest follows:

- **Wall height:** the ceiling, the 1/2" finish floor and the 5/8" board under the trusses. 10' ceilings make 10'-1 1/8" walls.
- **Next level:** the walls, the trusses and the 23/32" subfloor. A level is the top of the subfloor.

| Ceilings | Trusses | Walls | Level 2 | Roof plate |
|---|---|---|---|---|
| 10' | 18" | 10'-1 1/8" | 11'-7 27/32" | 21'-8 31/32" |
| 10' | 24" | 10'-1 1/8" | 12'-1 27/32" | 22'-2 31/32" |
| 12' | 18" | 12'-1 1/8" | 13'-7 27/32" | 25'-8 31/32" |
| 12' | 24" | 12'-1 1/8" | 14'-1 27/32" | 26'-2 31/32" |

![Sections with 10' ceilings and 18" trusses, and with 12' ceilings and 24" trusses](captures/house_heights.png)

The top floor comes out 1/8" higher than you asked for, because the attic roof style has a 1/2" ceiling board.

**Views.** Plan - Level 1, Plan - Level 2, Plan - Roof. Elevation - North, South, East, West. Section - A looks north and
Section - B looks west. 3D. All but 3D use the `MC Section` display, in black.

**Layers,** with their print weight in mm. Walls, floors and everything else the plugin builds keep their own layers.

| Layer | Weight | Layer | Weight |
|---|---|---|---|
| Site | 0.25 | Massing | 0.18 |
| Site > Property line (dash, dot, dot) | 0.50 | Railings | 0.25 |
| Site > Setbacks (dashed) | 0.25 | Furniture | 0.13 |
| Site > Contours | 0.13 | Annotation | 0.18 |
| Site > Paving | 0.18 | Annotation > Dimensions | 0.13 |
| Site > Planting | 0.13 | Annotation > Notes | 0.18 |
| Reference (does not print) | | Cut planes (does not print) | |

**New styles in the library:**

- `Floor - 18" Open Web Truss, OSB`, and the same at 20", 22" and 24". Trusses are 24" apart, made of 2x4 chords and webs lying flat, with
  a rim board around them. A section shows the webs. Each truss is five simple solids and trusses of one length share them, so the
  model stays light. Dragging the layer deeper in the style editor picks the next depth.
- `Floor - Slab on Grade, 4"`, with its top on the level you draw at.
- `Int - 2x6 Wood Partition`.

Nothing here comes from a building code or a climate table. Insulation and structure are the plugin's usual layers.
Check them for the house and the place. The truss maker sizes the trusses, so there is no span check on them.

## Change it

- **For one house:** `HS`, then click Ceilings (10ft, 12ft or Other), FloorTruss (18in to 24in, or Other for another floor style), Stories
  or Grade. OneCeiling sets a single level. When you type a height, `11` means 11'-0" and `10'-6"` works too. Wall heights, levels
  and plans follow. Walls you already built stay as they are.
- **For every house:** set the heights in `HS` and click KeepHeights. For anything else, make a file `zz_user_house.json`
  with only the values you want to change in your own library folder (`MCLibrary` opens it). Updates never touch that file. This one starts with a brick veneer wall and 1/8" text:

  ```json
  {
    "current_styles": {"wall": "Ext - Brick Veneer / 2x6 Wood"},
    "dimensions": {"text": "1/8"}
  }
  ```
- **In File > New:** in an empty file, `HS` > SaveTemplate. Rhino then lists Rhino Mind House. Run it again after you change a value.

## Your own work stays yours

- Run `HS` as often as you like. It adds what is missing and leaves alone whatever you made, changed or deleted. Restore
  brings back starter items you deleted.
- In a file that already has geometry, the units and the way dimensions scale stay as they are.
- One Ctrl+Z takes a run back, sheets included. Rhino can't redo layouts: after Ctrl+Y undo again and run `HS` for new ones.

## Plans and sections

`VW`, then click a name.

- **A plan** moves the drawing plane of your views to that level, and the next wall takes that level's height.
- **A section** starts through the middle of the house. Move or turn its plane, open the section again, and it follows.
- The cut plane of a view is made the first time you open it, so a new file holds no objects.
- `MCDrawing` draws whichever of these is open.

## Sheets

In a new file `HS` also sets up the layouts, with the drawing set tools ([docs/SHEETS.md](SHEETS.md)): 24x36 sheets with
their title block. A version without those tools has no Sheets option, and everything else works the same.

| Sheet | In a new house with two stories |
|---|---|
| A-001 | Cover, with the sheet index |
| A-101, A-102 | Plans of Level 1 and Level 2, 1/4" |
| A-103 | Roof plan, 1/4" |
| A-201, A-202 | The four elevations, 1/4". With 12' ceilings they share A-201 at 3/16" |

- **They start empty.** Each drawing has its place, title and scale, sized for the 60' x 40' house under `views` in
  `house.json`, and no lines. Draw walls and run `SH`: it fills the same sheets and adds A-301 with the building sections, plus A-601 with
  the schedules once there are doors or windows. They wait because the sections go through the middle of the house you draw.
- **A larger house** can outgrow 1/4". `ED` changes the scale of a drawing.
- **Ceilings or stories changed in `HS`:** the plans follow. A new story gets the next free number. A sheet of a story you
  took away stays, and the command line names it so you can delete it.
- **Sheets=No** leaves them out. In a file that already has a model it is No until you click it.
- SaveTemplate keeps the sheets, so a house from File > New has them on day one.

## Try it in Rhino 8 (about 12 minutes)

This has passed its checks outside Rhino. It has never run in Rhino.

1. Get the test version with `GU` (Updates) and restart Rhino. Or, from the project folder on this branch, run `tools\install.py` with
   `_RunPythonScript`. It lists `HS` and `VW`.
2. Open a new, empty model and type `MCTest`. In the project folder, pick `tests\run_house_test.py` with `_RunPythonScript`. If
   anything says FAIL or LOOK, paste the report into the chat.
3. Open another new model. Type `HS`, Enter, Enter. Check the layers, Named Views, and the dimension styles. There should be six
   layouts, A-001 to A-202, with titles and no drawings in them. Note about how long it took.
4. Press Ctrl+Z once. The levels, views, layers, dimension styles and layouts should all be gone and the units back. Run `HS` again.
5. `VW` > Level1. Draw a closed 36' x 24' wall with `W` (`WA` without the new UI). It should be 10'-1 1/8" tall. `VW` > Level2 and draw the same
   walls again: they should start at 11'-7 27/32". With the new UI, `FL` and a click inside puts the 18" trusses right under them.
6. `VW` > SectionA, and SectionB. One of them should show the truss webs. Go back to SectionA and rotate its plane a quarter turn, then `VW` > SectionA again. The view should turn with it.
7. Type `SH`, Enter. The plans and elevations should fill in on the same sheets, and A-301 with two sections should be new. No
   drawing should run into another or off the sheet.
8. `HS` > Ceilings=12ft, FloorTruss=24in, Enter. Level 2 should move to 14'-1 27/32" and its plan with it, also on A-102.
9. Put one dimension on the plan at the 1/4" style. On a layout with a 1/4" = 1'-0" detail, its text should measure 3/32".
10. New empty model, `HS` > SaveTemplate. File > New should list Rhino Mind House, and the new file should have the levels, views and sheets.
11. Open a copy of a real project and run `HS`. Your layers, views and units should be as they were, no layouts should appear, and the command line lists
   what it left alone.
