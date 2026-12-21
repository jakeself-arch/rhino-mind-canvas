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
| **Walls** | 9'-1 1/8" on both floors: precut 104 5/8" studs and three plates | `levels.wall_height` |
| **Wall style** | Ext - 2x6 Wood, Fiber Cement | `current_styles.wall` |
| **Floor style** | Floor - 11-7/8" I-Joist, OSB | `current_styles.floor` |
| **Roof style** | Roof - Asphalt Shingle / 2x8 Rafters, Vented Attic | `current_styles.roof` |
| **Stair style** | Stair - Open Wood Treads | `current_styles.stair` |
| **Dimensions** | 1/8", 1/4" (in use), 1/2" and 1-1/2" scale, and one for the sheet. Arial, 3/32" text, ticks, text above the line, feet and inches to 1/16" | `dimensions` |
| **Views** | Aimed at a 60' x 40' house around the origin, then at your model once there is one. Plans cut 4' up | `views` |

**Levels.** Grade -0'-8", Level 1 0'-0", Level 2 10'-1 23/32", Roof plate 19'-2 27/32". Level 2 is the wall height, the
11-7/8" joists and the 23/32" subfloor, so an upper floor built on the walls below lands exactly on it.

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

**Two new styles in the library:** `Floor - Slab on Grade, 4"`, with its top on the level you draw at, and
`Int - 2x6 Wood Partition`.

Nothing here comes from a building code or a climate table. Insulation and structure are the plugin's usual layers.
Check them for the house and the place.

## Change it

- **For one house:** `HS`, then Stories, WallHeight, Grade or UpperFloor. `9` means 9'-0"; `9'-1 1/8"` works too. The levels and
  plans follow. Walls you already built stay as they are.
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
- One Ctrl+Z takes a run back.

## Plans and sections

`VW`, then click a name.

- **A plan** moves the drawing plane of your views to that level, and the next wall takes that level's height.
- **A section** starts through the middle of the house. Move or turn its plane, open the section again, and it follows.
- The cut plane of a view is made the first time you open it, so a new file holds no objects.
- `MCDrawing` draws whichever of these is open.

## Sheets

The starter makes no sheets of its own. The drawing set tools make them, with the title block, and find these views by name.

## Try it in Rhino 8 (about 10 minutes)

This has passed its checks outside Rhino. It has never run in Rhino.

1. Get the test version with `GU` (Updates) and restart Rhino. Or, from the project folder on this branch, run `tools\install.py` with
   `_RunPythonScript`. It lists `HS` and `VW`.
2. Open a new, empty model and type `MCTest`. In the project folder, pick `tests\run_house_test.py` with `_RunPythonScript`. If
   anything says FAIL or LOOK, paste the report into the chat.
3. Open another new model. Type `HS`, Enter, Enter. Check the layers, Named Views, and the dimension styles.
4. Press Ctrl+Z once. The levels, views, layers and dimension styles should all be gone and the units back. Press Ctrl+Y: they return.
5. `VW` > Level1. Draw a closed 36' x 24' wall with `W` (`WA` without the new UI). It should be 9'-1 1/8" tall. `VW` > Level2 and draw the same walls again: they
   should start at 10'-1 23/32".
6. `VW` > SectionA. Rotate its plane a quarter turn, then `VW` > SectionA again. The view should turn with it.
7. Put one dimension on the plan at the 1/4" style. On a layout with a 1/4" = 1'-0" detail, its text should measure 3/32".
8. New empty model, `HS` > SaveTemplate. File > New should list Rhino Mind House, and the new file should have the levels and views.
9. Open a copy of a real project and run `HS`. Your layers, views and units should be as they were, and the command line lists
   what it left alone.
