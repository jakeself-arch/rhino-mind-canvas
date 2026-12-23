# Wall types by height

One wall can hold several wall types: stone or earth at the bottom, siding above, and the line between them can step along the
wall. It stays one wall. It moves, joins, takes windows and gets rebuilt as one.

![A stone base that steps down past the corner](zones/stone.png)
![An earth base with a shadow gap](zones/earth.png)
![Both cut through](zones/section.png)

Drawn from the parts the plugin builds, outside Rhino (`tests/offline/zone_sheets.py`). The window frames are simplified in these pictures.

## Use
![Add a base, change it, add a step](zones/flow.png)

**In the panel.** Select a wall in any view, plan too. Under its styles is **Split by height** with one button, **Add a base**. One click and
the wall stands on stone, 2' high (or on whatever you used last). Then:

- **The drawing** is the wall seen from outside. Click a part to pick it. Drag a line up or down, or a step along the wall. Shift is finer.
- **Style** and **Up to** belong to the part you picked. A plain number means feet. One that would be past the top of the wall means inches, so
  `2`, `2'` and `24` are the same height.
- **Add a step** lifts the last third of the line by a foot. Every stretch then has its own height, listed from left to right. `top` runs a
  stretch all the way up. The x takes a step out.
- **Add a part** puts another wall type above the top line. **Remove** takes the picked part away, and the one above it reaches down.
- **More** has the joint on top (**Ledge** is a thin metal cap, **Gap** is a 3/4" shadow gap), moving a part out or in, making the line level
  again, which part a window on the line lines up with, and saving the parts as one wall style.

With several walls selected, all of them get the base in one step, and they change together as long as their parts are the same. Steps belong to
one wall.

**With `WZ`** (Split by height). With walls selected they get their base at once. With nothing selected, click walls in any view, anywhere on the
wall, one after the other. The panel has the style and the height that the next click uses. A wall that has a base gets the new style and height
and keeps its steps. Enter finishes, and the walls stay selected so the panel shows their parts. What went wrong is said in the view.

**In the view.** A selected wall has handles on its lines: drag a stretch up or down, or a step along the wall. Everything you drag catches on
window sills, heads and jambs, and on the courses of brick or stone.

## What you can count on
- **Studs.** When both wall types have the same studs, they run through and only the outside changes. Above a concrete or earth base the framing gets its own bottom plate.
- **Windows and doors.** One opening cuts every part it crosses, with one frame.
- **Corners.** Where the line has different heights on the two sides, the lower part runs through to the outside and the upper part stops against it.
- **Siding and trim.** `SD` covers the wall's own type and leaves the base free, also in front of a shadow gap.
- **Drawings.** Plans, sections and elevations show the real parts, so the step in the section is the step in the model.
- **Speed.** A wall with one type builds the way it did before. A change rebuilds that wall and the ones joined to it.
- **Stone and brick.** The dark slits in the bottom course are weep vents. They are 3" high at most, and mortar fills the joint over them.
- **Heavy over light.** Brick, stone, concrete or earth above a lighter part gives a note. Leave that answer to your engineer.

Two wall styles came with this: **Ext - Concrete, 10"** and **Ext - Limestone Veneer / 2x6 Wood** (24" x 12" blocks). Both work as whole walls too.

## Limits
- The line is level or steps. Slopes aren't in here.
- The part above the top line is the wall's own style. To swap the two, pick each one in the panel and change its style.
- When you stretch a wall from its start with the gumball, the steps keep their distance from that start. Changing its length with a dimension keeps them in place.
- `SnapHead` puts a window head on the courses of the wall's own style, and does not look at brick in the base.
- A brick or stone base cuts its top course when the height isn't a whole number of courses. The command says so. The heights it catches on avoid it.

## Test it in Rhino
A script tried the main ones in Rhino on 0.2.0-test.19, with simulated clicks. A real mouse hasn't yet. `MCTest` runs the automatic part (`tests/test_zones.py`), in a new, empty model. Then by hand, about ten minutes:

1. In the Top view, draw a wall of **Ext - 2x6 Wood, Fiber Cement**, about 24' long. Select it. **Split by height** should stand under its styles.
2. Press **Add a base**. The bottom turns to stone with a thin metal cap, and the small drawing shows it.
3. Type `3` in **Up to**, then `30`. The line goes to 3', then to 2'-6".
4. In the small drawing, drag the line up and let go. Then let go outside the drawing once: either the line moved or nothing did.
5. Press **Add a step**. Type a height in one of its two boxes, then drag the step sideways in the drawing.
6. Add a window across the line. Both parts should be cut, with one frame and nothing inside it. It shows in the drawing too.
7. In a 3D view, drag the line with its handle. `Ctrl+Z`: every change so far goes back in one step each.
8. Press Esc, type `WZ` in the Top view and click two other walls away from their middle. Each gets the base. Click next to a wall: the view says so.
9. Select three walls and press **Add a base**. All three get it, and one `Ctrl+Z` takes it back.
10. Two walls that make a corner, with bases of different heights: look at the corner from outside and from above.
11. **More**, **Gap**. Look at the line close up. Then set the base to **Ext - Rammed Earth, 18" Solid**: the studs now stand on the earth.
12. `AD` for a section through the wall. The step should show.

## How it works
`docs/DEVELOPING.md`, "Wall types by height".
