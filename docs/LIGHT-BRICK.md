# Light brick

The same bricks, joints and corners, with far fewer objects behind them.

![Separate and light brick side by side](light-brick/brick-side-by-side.png)

Drawn from the geometry the plugin builds, outside Rhino (`tests/offline/brick_sheets.py`). In these pictures both sides use the
light brick's bed joints. The house and the close-up are the same to the pixel.

## Why the brick was heavy
Every brick, every head joint, every weep and every tie was an object of its own, with its own name tags, its own place in the group
and its own turn to be drawn. Every bed joint was a solid that was cut at each window.

| | Separate | Light |
| --- | --- | --- |
| Wall, 20' x 10' | 2,842 objects | 4 objects |
| House, 36' x 24' x 9', 8 windows, 1 door | 14,285 objects | 28 objects |
| House: solid cuts at the openings | 42 | none |
| House: faces | 88,990 flat and 10,250 curved (ties) | 132,598 flat, 47,560 of them ties |

These are counted from the plugin's own geometry. Flashing, lintels and sealant are the same both ways and not in the table.
Rhino turns curved faces into many small ones for the screen; that number isn't known here. The face count doesn't go down for the
bricks, because each one is still a full brick. That should cost little: thousands of separate objects are what slows Rhino most.
How much faster it gets in Rhino is **not measured yet**. The test below measures it.

## What looks different
- The brick face: nothing. Same sizes, bond, joint depth, corners, sills and soldiers.
- Ties, hidden in the air space, have square wires and a six-sided eye.
- On curved walls the bed joints are short straight pieces, about 4" long.
- Rhino may draw the edge lines of a mesh a little thinner than those of a block.

## What works differently
- You can't click a single brick any more. Clicking one selects the wall as before.
- `MCSchedule` still counts bricks and joints. The wall area beside the bed joints is now right for walls with windows; it used to be
  counted again for each piece.

## Using it
- New walls, and walls you change or rebuild, get light brick by themselves.
- **`MCLightBrick`** (`LB`): select brick walls, or press Enter for all of them. One undo step. Studs, windows and flashing are not touched.
  When something fails, the wall keeps the bricks it has and the command says so.
- `Bricks=Separate` in the same command brings single bricks back, for example to edit one by hand. The layer option **Built as** does the
  same for an assembly.

## First test in Rhino
Not run in Rhino yet.
1. In a new, empty file run `_RunPythonScript` and open `tests/test_light_brick.py`. It builds both ways, times both and ends with
   `ALL GOOD`. The numbers are in `light_brick_test.log`. It takes a few minutes, mostly for the separate bricks.
2. Two walls are left, separate on the left and light on the right. Zoom in and compare them in Shaded and Rendered.
3. Open **a copy** of a real model with brick. Type `_TestMaxSpeed` and note the time.
4. Type `LB` and press Enter. Note the line it prints, then run `_TestMaxSpeed` again in the same view.
5. Press Ctrl+Z once: the separate bricks are back. Ctrl+Y: light again.
6. Move a window in a brick wall, then change the wall's height. The brick should follow.
7. `SC` on that wall: each cut brick is hatched and the joints are white. `DR` for an elevation: every joint is drawn.

If the brick looks wrong anywhere, `LB` with `Bricks=Separate` puts that wall back.
