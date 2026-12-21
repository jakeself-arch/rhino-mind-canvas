# Light brick

The same bricks, joints and corners, with far fewer objects and faces behind them. This is the only way the plugin makes brick.

![The old brick and the light brick side by side](light-brick/brick-side-by-side.png)

Drawn from the geometry the plugin builds, outside Rhino (`tests/offline/brick_sheets.py`), with the light brick's bed joints on both
sides. The house is the same to the pixel. In the close-up 2 of 426,400 pixels differ.

## Why the brick was heavy
Every brick, every head joint, every weep and every metal tie was an object of its own, with its own name tags, its own place in the
group and its own turn to be drawn. Every bed joint was a solid that was cut at each window.

| | Before | Now |
| --- | --- | --- |
| Wall, 20' x 10': objects | 2,842 | 4 |
| Wall: faces | 17,836 flat and 2,450 curved | 10,024 |
| House, 36' x 24' x 9', 8 windows, 1 door: objects | 14,285 | 28 |
| House: faces | 88,990 flat and 10,250 curved | 54,423 |
| House: solid cuts at the openings | 42 | none |

These are counted from the plugin's own geometry. Flashing, lintels and sealant are the same as before and not in the table. The curved
faces were the ties; Rhino turns each into many small ones for the screen.
How much faster it gets in Rhino is **not measured yet**. The test below measures it.

## What is gone
- **Metal ties.** They sat in the air space where nobody sees them.
- **Single bricks as objects.** Clicking a brick selects the wall, as before.
- **Hidden joint faces.** A joint between two bricks keeps only its front, because the bricks cover the rest.

## What stays, and why
Each brick is still a whole brick with six faces, its back included. Rhino only hatches a cut through a closed solid, so without the
backs every section would lose its brick hatch. That is 42,084 of the house's 54,423 faces.

The joints with only a front have one small cost, in **live** cuts in Rhino only. Where such a cut goes through an upright joint, that
3/8" joint isn't filled: in plan you see the mortar bed below it, in a section the end of the brick behind it. The bricks and the
long flat joints still fill. Drawings made with `DR` fill every joint.

## What looks different
- The brick face: nothing. Same sizes, bond, joint depth, corners, sills and soldiers.
- On curved walls the bed joints are short straight pieces, about 4" long.
- Rhino may draw the edge lines of a mesh a little thinner than before.

`MCSchedule` still counts bricks and joints. The wall area beside the bed joints is now right for walls with windows; it used to be
counted again for each piece.

## Models you already have
They open as they are. A brick wall becomes light when it is changed or rebuilt, or all at once with **`MCLightBrick`** (`LB`): select walls,
or press Enter for every wall that still has the old brick. It is one undo step. Studs, windows and flashing are not touched. When
something fails, the wall keeps the bricks it has and the command says so. Assemblies saved with ties or separate bricks still load; those
two settings do nothing any more.

## First test in Rhino
Not run in Rhino yet.
1. In a new, empty file run `_RunPythonScript` and open `tests/test_light_brick.py`. It builds a wall and a house the old way and the light
   way, times both and ends with `ALL GOOD`. The numbers are in `light_brick_test.log`. It takes a few minutes, mostly for the old bricks.
2. Two walls are left, the old brick on the left and the light one on the right. Zoom in and compare them in Shaded and Rendered.
3. Open **a copy** of a real model with brick. Type `_TestMaxSpeed` and note the time.
4. Type `LB` and press Enter. Note the line it prints, then run `_TestMaxSpeed` again in the same view.
5. Press Ctrl+Z once: the old bricks are back. Ctrl+Y: light again.
6. Move a window in a brick wall, then change the wall's height. The brick should follow.
7. `SC` on that wall: each cut brick is hatched. `DR` for a section and an elevation: every joint is drawn and white where it is cut.
