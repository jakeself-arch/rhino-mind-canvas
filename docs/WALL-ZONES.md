# Wall types by height

One wall can hold several wall types: stone or earth at the bottom, siding above, and the line between them can step along the
wall. It stays one wall. It moves, joins, takes windows and gets rebuilt as one.

![A stone base that steps down past the corner](zones/stone.png)
![An earth base with a shadow gap](zones/earth.png)
![Both cut through](zones/section.png)

Drawn from the parts the plugin builds, outside Rhino (`tests/offline/zone_sheets.py`). The window frames are simplified in these pictures.

## Use
**`MCZones`** (`WZ`, or **Split by height** in the panel and the right-click menu): move over a wall and the line follows the mouse. Click
where the lower wall type should stop, or type the height: `2'`, `2'-6"` or `30"`. A plain number means feet.

| Option | What it does |
| --- | --- |
| LowerStyle | The style the next click puts below the line |
| Step | Click where a step starts and where it ends, then the height: that stretch of the line goes up or down |
| Level | Makes a stepped line level again |
| PartStyle | Another style for the part you click |
| Joint | What finishes the line: **Ledge** (a thin metal cap), **ShadowGap** (3/4" open), or None |
| Shift | Moves a part out or in, in inches |
| WindowIn | A window that crosses the line lines up with the part above or below it. It starts with the part above |
| Remove | Takes a line away |
| SaveStyle | Saves the parts as one wall style, for the next walls. Level lines only |
| Undo | Takes back the last change |

A click on a line that is there moves it. Select the wall and every line has handles: drag a stretch up or down, or drag a step along
the wall. Both catch on window sills, heads and jambs, and on the courses of brick or stone. The panel lists each line with its height,
style and joint.

## What you can count on
- **Studs.** When both wall types have the same studs, they run through and only the outside changes. Above a concrete or earth base the framing gets its own bottom plate.
- **Windows and doors.** One opening cuts every part it crosses, with one frame.
- **Corners.** Where the line has different heights on the two sides, the lower part runs through to the outside and the upper part stops against it.
- **Siding and trim.** `SD` covers the wall's own type and leaves the base free, also in front of a shadow gap.
- **Drawings.** Plans, sections and elevations show the real parts, so the step in the section is the step in the model.
- **Speed.** A wall with one type builds the way it did before. A change rebuilds that wall and the ones joined to it.
- **Heavy over light.** Brick, stone, concrete or earth above a lighter part gives a note. Leave that answer to your engineer.

Two wall styles came with this: **Ext - Concrete, 10"** and **Ext - Limestone Veneer / 2x6 Wood** (24" x 12" blocks). Both work as whole walls too.

## Limits
- The line is level or steps. Slopes aren't in here.
- The part above the top line is the wall's own style. To swap the two, use PartStyle on each.
- When you stretch a wall from its start with the gumball, the steps keep their distance from that start. Changing its length with a dimension keeps them in place.
- `SnapHead` puts a window head on the courses of the wall's own style, and does not look at brick in the base.
- A brick or stone base cuts its top course when the height isn't a whole number of courses. The command says so. The heights it catches on avoid it.

## Test it in Rhino
Nothing here has run in Rhino yet. `MCTest` runs the automatic part (`tests/test_zones.py`), in a new, empty model. Then by hand, about ten minutes:

1. Draw a wall of **Ext - 2x6 Wood, Fiber Cement**, about 24' long, and type `WZ`. The line should follow the mouse with a height beside it.
2. Type `2'`. The bottom should turn to stone with a thin metal cap on top.
3. Click **Step**, two places along the wall, then type `4'`. The line should step up between them.
4. Add a window across the line. Both parts should be cut, with one frame and nothing inside it.
5. Press Esc and select the wall. Drag the line up, then drag a step along the wall. Press `Ctrl+Z`: each drag should go back in one step.
6. Draw a second wall that makes a corner, and give it a base of another height. Look at the corner from outside and from above.
7. `WZ`, **Joint**, **ShadowGap**, and click the line. Look at it close up.
8. In the panel, change the lower style to **Ext - Rammed Earth, 18" Solid**. The studs should now stand on the earth.
9. `AD` for a section through the wall. The step should show.
10. Move the window and the wall with the gumball. Watch how fast it answers.

## How it works
`docs/DEVELOPING.md`, "Wall types by height".
