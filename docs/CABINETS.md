# Cabinets

Draw a line along a wall and it becomes a run of cabinets that divides itself equally. Kitchens, vanities,
islands, bookcases, benches, open shelves and tall storage all work this way. The cabinets are modeled for how they look:
doors, drawer fronts, reveals, pulls, toe kicks, counters, crown. There is no joinery and there are no shop
drawings.

![A kitchen](captures/cabinets_kitchen_navy.png)

## Use it

| Type | Command | What it does |
| --- | --- | --- |
| `CB` | `MCCabinet` | Click along the wall, Enter builds the run. You see every cabinet while you draw. It stands on the room side of the nearest wall by itself (`Flip` turns it over), leaves windows and doors free and turns corners. `Above` sets what the wall cabinets are: doors, glass, or open shelves. Lines you selected first become runs |
| `CP` | `MCCabinetPiece` | Click a cabinet to change it. `Do`: `Type` (sink, drawers, pantry, floating shelves, range opening ...), `Width`, `Hold` (keeps its exact place), `Clear` (equal again), `Equalize` (the whole run). The result shows before you click |
| `CE` | `MCCabinets` | The run as an elevation in a window: click a cabinet, pick what it is, type its width, drag it along the run. `Above` and `Shelves` set the wall row and the number of shelves. The model follows |
| `CS` | `MCCabinetStyle` | The style window: click a picture to switch the selected cabinets, change a value to change every run that uses the style |
| `CD` | `MCCabinetDim` | Dimensions in plan, in elevation, or both. They follow every change of the run |

The Properties fields work as for walls: Style, Run, Length, Widest cabinet, what the base and wall cabinets
are, heights and depths, the number of open shelves, corners, ends, dimensions. Selected cabinets have handles for the length, the depth and the heights, and an arrow at the back that
flips them. `MT` (match) copies a run's style and sizes to other runs.

![The elevation window](captures/cabinets_window.png)

The colors come from the design guide once the new UI is in the plugin. Until then this window looks like the
curtain-wall grid editor.

### How a run divides
- Every cabinet between two fixed things gets the same width, and no equal cabinet is wider than **Widest**
  (36" in a kitchen). **Equal cabinets** sets the number yourself.
- Appliance openings and sinks have their usual width. They go to the joint nearest to where you put them, so
  the cabinets around them stay equal. **Hold** keeps one exactly where it is, for example on a window's center.
- Type a width and that cabinet keeps it. The others share the rest.
- Change the length of the run (Properties, the handle, or the line's own points) and it divides again.
- Widths are exact by default (19 1/2"). `snap` in the run's settings rounds them down and puts fillers at the ends.

### Styles
A style is the look: door, overlay, finish, hardware, open shelves, counter, toe kick, crown. Runs name their style.

- **Switch**: click another style's picture, or pick it in Properties.
- **Edit once**: change a value in the style window and every run with that style follows.
- **Pick from...**: click cabinets in the model to copy their look.
- **Only these cabinets**: the selected runs stop following the style and keep their own look. Untick it to follow again.
- **New...** saves the look as a new style, **Reset** takes a style of the plugin back to how it came.

![The styles](captures/cabinets_styles.png)

### Runs
Kitchen, Base (no wall cabinets), Wall, Tall, Vanity, Island (finished back, 15" of counter for seating), Bookcase,
Shelves (open shelves by themselves on a wall), Bench.

![Island, vanity, bookcase, bench, tall](captures/cabinets_runs.png)

### Open shelves
![Every open shelf type](captures/cabinets_shelves.png)

| Where | Types |
| --- | --- |
| On the wall | Floating shelves, bracket shelves, hanging shelves (rods to the ceiling), metal frame shelves, cubbies, plate rack, open box shelves |
| In the base row | Drawer over open shelf, open legs with a low shelf (a console, or a vanity), cubbies, open box shelves |
| Full height | Tall metal frame shelves, tall box shelves |

- **By themselves**: `CB`, `Run`, `Shelves`, then `Above` for the type. The first shelf is 54" up, 18" over a counter.
- **Over a whole kitchen**: `Above` while you draw, or **Wall cabinets are** in Properties. Windows and the range's hood stay free.
- **One spot in a run**: `CP` or the elevation window, as for any other cabinet. Its neighbors keep their equal widths.
- Floating, bracket, hanging and frame shelves are long boards: they run on through their neighbors and around corners
  in one piece. Brackets, rods and frames stand on the run's equal divisions, with more between them where a board would
  span too far.
- **Open shelves (0 = auto)** sets how many are above each other. Auto spaces them about 14" apart. They always divide the
  height equally, and the elevation dimensions give the underside of each one.
- The style sets their finish and the thickness of floating shelves. Brackets, rods and frames take the hardware finish.

![Floating shelves in a kitchen](captures/cabinets_shelves_kitchen.png)

## Where the sizes come from
Each default can be typed over.

| Size | Default | Source |
| --- | --- | --- |
| Base cabinets | 34 1/2" high, 24" deep | [KraftMaid, cabinet sizes](https://www.kraftmaid.com/kraftmaid/kitchen-cabinet-sizes) |
| Wall cabinets | 12" deep, bottom at 54" (18" over the counter), 36" high | KraftMaid; heights of 30, 36, 42 in [Kitchen Cabinet Kings](https://kitchencabinetkings.com/kitchen-cabinet-sizes) |
| Tall cabinets | 90" (84 to 96) | KraftMaid |
| Toe kick, top drawer | 4 1/2", 6" | Kitchen Cabinet Kings |
| Corner cabinet | 36" along each wall | Kitchen Cabinet Kings (lazy Susan, 33 to 36) |
| Vanity | 21" deep | [Kitchen Cabinet Kings, vanities](https://kitchencabinetkings.com/guides/bathroom-vanity-sizes) |
| Knee space at the island | 15" | [NKBA kitchen planning guidelines](https://kb.nkba.org/uploads/2022/05/Kitchen-Planning-Guidelines.pdf) |
| Hood opening | 30" above the counter | NKBA (24" protected, 30" unprotected) |
| Range, dishwasher, refrigerator, wall oven | 30", 24", 36" wide, 30" | [Designer Appliances](https://www.designerappliances.com/blog/appliance-sizes/) |
| Open shelves | lowest 18" over the counter, about 14" apart, 10" deep | [Ash Deco](https://ashdeco.com/blogs/buying-guides/kitchen-shelf-spacing-height-guide) (12 to 15 apart), [Designing Idea](https://designingidea.com/floating-shelf-dimensions) (8 to 12 deep) |
| Floating shelf | 1 1/2" thick | Ash Deco (1 1/2 to 2) |
| Brackets | at most 32" apart, 4" from the ends | [EngineerFix](https://engineerfix.com/how-to-properly-space-shelf-brackets-for-maximum-support/) (32 for light loads; heavy ones want 16) |
| Plate rack | dowels 2" on center | [Woodworker Express](https://www.woodworkerexpress.com/answers/6975426/How-does-dowel-spacing-affect-plate-display-racks-and-what-is-the-best-spacing) |
| Reveals | 1/8" | common full overlay reveal |

The counter is 1 1/2" thick by default, which makes 36" with the base cabinets.

## Appliances, sinks and tile (later)
Cabinets leave the opening and nothing else: a range opening is an empty 30" slot, a sink base has an uncut counter.
`mindcanvas/cabinets/fixtures.py` is where they attach: `fixtures.register("sink", fn)` puts a fixture in every sink
base, cuts the counter and rebuilds with the run. `kinds.cabinet.slots(ctx)` lists every opening with its plane.

## First test in Rhino
Nothing here has run inside Rhino yet. The layout, the edits, the windows' logic and every solid's shape were
checked without it. In this order, on the laptop:

1. Close Rhino. In the plugin's folder: `git fetch`, then `git switch claude/cabinet-suite`.
2. Open Rhino 8 with a new, empty model in feet. Run `tools/install.py` with `_RunPythonScript` as you did the
   first time (it adds the new commands and short names).
3. Run `MCSetup`.
4. Type `CB`. Click two points 12 feet apart, press Enter, press Enter again. You should see 4 base cabinets with a
   counter and wall cabinets above.
5. Draw a wall with a window (`WA`, `OP`). Type `CB` and click along the wall's inside face past the window. The preview
   should stand on the room side and leave the window free.
6. Click three points around a corner. A corner cabinet should fill it.
7. Type `CP`, choose `Type`, `Sink`, and click a base cabinet. Then `Do`, `Width`, click another one, type `18`.
8. Select a run, type `CE`. Change a cabinet's type and width, drag the sink, press Equalize, then Ctrl+Z.
9. Select a run, type `CS`. Click three pictures, change the finish, tick "Only these cabinets" and change the pulls.
10. Type `CD`, press Enter twice. Dimensions should appear on every run and follow when you drag a run's length handle.
11. Type `CB`, choose `Run`, `Shelves`. Click three points around a corner and press Enter: three floating shelves should
    turn the corner in one piece. Before the next run choose `Above`, `Bracket`, then try `Hanging`, `Frame` and `PlateRack`.
12. Select a kitchen and set **Wall cabinets are** to `Floating` in Properties (or `Above` in the `CE` window). Set
    **Open shelves** to 2. Then type `CP`, `Type`, `DrawerOpen`, and click a base cabinet; do the same with `Legs` and `Cubbies`.
13. In a new empty model, run `tests/test_cabinets.py` (the lines to paste are at its top). It prints how long each run
    takes and ends with `test_cabinets OK`.

If a step fails, the text on Rhino's command line says why; copy that.
