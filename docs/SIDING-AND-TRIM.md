# Siding and trim

Click a wall face and it has siding, or base, casings and corners. One style per wall face, no families or types.

![Siding patterns](finishes/siding-patterns.png)
![Interior trim styles](finishes/trim-interior.png)
![Exterior trim styles](finishes/trim-exterior.png)
![Lap siding with shingles in the gable](finishes/house-1.png)
![Vertical shiplap with steel surrounds](finishes/house-2.png)
![Board and batten with kerfed trim](finishes/house-3.png)

These pictures are drawn from the geometry the plugin builds, outside Rhino (`tests/offline/finishes_sheets.py`).

## Using it
- **`MCSiding`** (`SD`) and **`MCTrim`** (`TM`): the active style follows the mouse on the wall face under it. Click
  to build it, click the next wall, Enter to finish. Walls selected first take the style at once.
- **Style** picks another one. **Pick** takes the style of a wall you click.
- **Edit** changes the active style: widths, gaps, kerfs, profiles, reveals, material. The wall under the mouse shows
  the change as lines; Enter updates every wall that uses the style, in one undo step. `SaveAs` makes a new style,
  `ToLibrary` offers it in every model, `Reset` goes back to the shipped one.
- **Detach** gives one wall a style of its own. **Remove** takes it off again. **Undo** takes back the last click.
- **Extent = AroundCorners** paints every wall that runs on around the corners.
- **Heights** (siding): only part of the wall, like shingles above 9' and boards below.
- **Your own trim profile**: draw a closed curve in the Top view, X out of the wall and Y up (for a casing: Y away
  from the opening). `MCTrim` > `Edit` > `Part` > `DrawnProfile`, select it, click the point on the wall.
- `MCTrim` > `SingleProfile` is the earlier MCTrim: one profile swept along a face.

Styles you change are saved in the model. The library files are never touched.

## What it does by itself
- Siding stops at windows, doors, corner boards, base and frieze. Corners without corner boards are mitered, and
  courses line up around the house, also where walls start at different heights.
- On walls with a cladding over an air gap, siding that covers the whole height takes the cladding's place.
- Siding runs up into gables. A frieze or crown is left out where the top of the wall slopes.
- A wall that ends on another splits its base and crown with two inside corners.
- Casings fit the jamb: a mitered picture frame, or legs with a stacked head, on a stool with an apron. A leg beside a
  corner is narrowed and reported.
- When a wall or window moves, its siding and trim follow.

## Keeping it light
Each wall has one closed mesh of siding with flat faces: a 20 x 9 ft wall is 600 to 2,300 faces for boards and 2,100
to 5,700 for shingles. `Schematic` detail shows a plain slab, `Design` shows shingles as plain courses. Changing a
style rebuilds only the siding and trim, and the rest of a wall only when it depends on them.

## Where the sizes come from
Every style in `library/finishes/siding.json` names its source.

| What | Source |
|---|---|
| Exposed faces of bevel, shiplap, channel and tongue and groove boards | WWPA pattern guide, https://inspectapedia.com/exterior/Wood-Siding-Pattern-Guide-WWPA.pdf |
| Boards and battens (1x10 with 1x3), reversed | Real Cedar, https://realcedar.com/siding/profiles/board-batten |
| Batten overlap 1/2" or more, boards 1/2" apart, corner boards 1x or 5/4 | WRCLA course, https://continuingeducation.bnpmedia.com/courses/wrcla-western-red-cedar-lumber-association/best-practices-installation-and-finishing-options-for-western-red-cedar/4 |
| Shingle and shake exposures (16": 7", 24": 10-1/2" at most), gaps, joints 1-1/2" apart | Cedar Shake & Shingle Bureau wall manual, https://www.cedarbureau.org/wp-content/uploads/2025/08/WallManual_DIGITAL.pdf |
| Open joints, 1/4" | JLC, https://www.jlconline.com/how-to/exteriors/open-joint-siding_o/ |
| Nickel gap | JLC, https://www.jlconline.com/products-tools/exteriors-roofing/nickel-gap-shiplap_o/ |
| Kerfs, projected jambs, reveals | TruStile, https://www.trustile.com/jamb-guide; https://www.dimensions.com/element/casing-kerf |
| Shadow reveals, 1/2" | Fry Reglet, https://fryreglet.com/millwork-reveal-base/ |

The steel sizes (1/4" bar, 1-1/2" angle, 4" surround), the kerf spacing in Triple Kerf and Kerf Rhythm, and the slat
spacing are design choices without a published source. Check them against your fabricator's stock.

## First test in Rhino
Not run in Rhino yet. In the plugin folder: `git fetch`, then `git checkout claude/trim-and-siding`.
1. In Rhino 8 run `_RunPythonScript`, open `tools/install.py`, then run `MCSetup`.
2. Open a new empty file, run `_RunPythonScript`, open `tests/test_finishes.py`. It builds three small houses, tries every
   style and ends with `ALL GOOD`; the details are in `finishes_test.log`.
3. Draw a wall, add a window, then try `SD` and `TM`: click a face, `Edit` a size, `Undo`, move the window.

`git checkout main` goes back.
