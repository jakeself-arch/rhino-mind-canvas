# Drawing sets on Rhino layouts

One command makes a set of sheets from the model: plans, elevations, sections and schedules, at usual scales, with
titles, tags, callouts and a title block. A second one brings them up to date after you change the house. Everything
is ordinary Rhino: layouts, details, layers, blocks and text. Move it, restyle it, draw on it, and the next refresh
leaves your work where you put it.

There are no automatic dimensions. Dimension the sheets yourself; dimensions you add stay.

![A plan with its section and elevation tags, and the tags close up](sheets/view-tags.png)

![A plan sheet, drawn outside Rhino from a sample house](sheets/A-101.png)

*Sample sheets here are drawn outside Rhino from a small test house of plain boxes, with stand-in linework. In Rhino
the lines come from the plugin's own drawing engine.*

## Commands

| Command | Short | What it does |
|---|---|---|
| `MCSheets` | `SH` | Press Enter: the set, or what is missing in it. Options: Size, Numbers, which parts, TitleBlock, Project |
| `MCRefresh` | `RS` | Draws again what changed, and corrects tags, callouts, titles and schedules. Select details first to redraw only those |
| `MCAddDrawing` | `AD` | One more drawing: Section, Interior, Detail, Elevation, Plan, Roof, Schedule, or a cut made with MCSectionCut |
| `MCEditDrawing` | `ED` | Click a drawing: Title, Scale, Number, CutHeight, Depth, Flip, Tags, PutTagsBack, Remove |
| `MCMark` | `MK` | Click a tag, door or window and type its mark. `Auto` hands it back to the numbering |
| `MCPrintCheck` | `PC` | What is wrong on the sheets, one line each, with Show and Fix |
| `MCRenumber` | `RN` | Numbers the sheets in the order of their tabs. Everything that names a sheet follows |

## The set

`MCSheets` looks at the model and makes what a small house needs:

- **A-001** cover sheet with the sheet index
- **A-101 ...** a plan for each level that has walls, cut 4'-0" above its floor, then the roof plan
- **A-201** four exterior elevations
- **A-301** two building sections, or one for each section plane named "Section - ..." in the model (the house starter
  makes two)
- **A-601** schedules of the doors, windows, curtain walls, cabinets, and siding and trim that the model has

Levels come from the house starter when the file has them, otherwise from the heights of the walls. Run the command
again and it adds only what is missing. A drawing you removed stays away until you turn on `RemovedOnesToo`.

### Starting values, yours to change

| | Starts as | Change it |
|---|---|---|
| Sheet | ARCH D, 36 x 24 | MCSheets, Size (ARCH B to E1, ANSI B and D, A1 to A3) |
| Numbers | A-101 | MCSheets, Numbers, or MCRenumber, Style (A101, A1.1) |
| Plans, roof, elevations | 1/4" = 1'-0" | MCEditDrawing, Scale |
| Building sections | 3/8" = 1'-0" | the same |
| Interior elevations | 1/2" = 1'-0" | the same |
| Details | the largest scale from 1-1/2" down that takes up to about a third of the sheet | the same |
| Plan cut | 4'-0" above the floor | MCEditDrawing, CutHeight |
| North | +Y, up on the sheet | not adjustable yet |
| Title block | a plain strip on the right, with no firm name | MCSheets, TitleBlock |

When a drawing doesn't fit at its starting scale, it gets the next smaller usual one.

## Refresh

Every drawing remembers what it shows: the shape, place and material of each object in view. `MCRefresh` draws only
those where that changed. A window moved in the north wall redraws what sees that wall and leaves the rest alone.

- While you model, a sheet whose drawing is touched says **Out of date** beside it. The note is on the screen only and
  never prints. Undoing the change leaves the note until the next refresh, which then finds nothing to draw.
- What you change by hand stays: lines you add, tags and titles you move, layers, weights and line types you change,
  lines you delete, texts you type over, cells you type in schedules.
- If one drawing fails, it keeps its old lines, the others are still brought up to date, and the command says which
  one failed and why.
- One Undo takes back a whole command, new sheets included. Rhino can't redo layouts, so after a Redo the drawings are back
  and their sheets aren't. The command line says so; type `RS` (or `SH`) and the sheets return with their titles, title
  blocks and everything you drew on them. `PC` lists them until then. A layout you deleted yourself stays deleted.

## Plans, sections and details that point to each other

- **Section lines** are plain lines in the model on the layer `MindCanvas::_Section lines`. Pull an end or move the
  line and refresh: the section follows, and so does its mark on the plans.
- **Callouts** hold a link to the drawing, never a typed number. Rename a layout from "A-301 Sections" to
  "A-302 Sections", drag a drawing's detail to another sheet, or run `MCRenumber`: every callout, title, title block and
  the sheet index says the new number.
- **Section and elevation tags** are triangles that point the way the drawing looks. Sections and exterior elevations are
  solid black, interior elevations a black outline. A section's triangle stands on its cut line, an elevation's stands
  free. The drawing's number over its sheet stands level behind the triangle. To draw them your own way, change the blocks
  `MC Section Arrow`, `MC Exterior Elevation Arrow`, `MC Interior Elevation Arrow` and `MC View Tag` with BlockEdit.
- **Details**: `AD`, `Detail`, then drag a rectangle over part of a drawing on a sheet. The part comes back larger on
  A-501, with a callout around where it came from.

The sheet number is the first word of the layout's name. That is all there is to it: rename the tab in Rhino and the
sheet has the new number.

## Marks, tags and schedules

- Doors are numbered by floor (101, 102, then 201), windows get one letter for each type and size (A, B; I and O are
  left out), curtain walls CW1, cabinets their usual code (B36, W3036).
- A mark stays with its object. New doors get the next free number and nobody else's changes. A mark you type with `MK`
  is never changed.
- A schedule is built from the model. Type into any cell on the layout and your text stays; the check tells you when it
  no longer agrees with the model. Hardware, U-factor, SHGC, tempered and remarks are blank for you to fill in.
- Delete a tag you don't want and it stays away. `MCEditDrawing`, `PutTagsBack` brings them back.

## Before you print

`MCPrintCheck` lists what would be wrong on paper first: drawings out of date, two sheets with one number, callouts to a
drawing that is gone or on no sheet, details shown at another scale than they were drawn for, double marks. Then what is
worth a look: doors and windows without a tag, blank schedule cells, texts that overlap or run off the paper, a title
block that isn't filled in. `Show` goes to the place, `Fix` repairs what the plugin can repair by itself.

Then print with Rhino's own Print, or `_Print` to PDF with all layouts. Lines are black and carry their print widths.

## Your own title block

`MCSheets`, `TitleBlock`:

- **Block**: any block in the model, drawn at the size of the sheet with its base point at the lower left corner.
- **File**: a .3dm with the title block drawn at sheet size. For a .dwg, open it in Rhino and save it as .3dm.

Text in it that uses block attributes (`%<UserText("block","Sheet number")>%`) fills itself in. These names are
understood, with or without spaces and capitals:

| Field | Also called |
|---|---|
| Sheet number | sheet no, number, no, drawing number, dwg no |
| Sheet title | sheet name, title, drawing title, drawing name, description |
| Project name | project, job, job name, project title |
| Project address | address, location, site |
| Client | client name, owner |
| Drawn by | drawn, by, author |
| Issue date | date, issued, issue |

Attributes with other names stay as you typed them. The project fields are Rhino's Document User Text, so a title block
that uses `%<DocumentText("Client")>%` works too. Swapping the block changes every sheet at once.

## Good to know

- The drawings lie beside the model on layers under `MindCanvas Drawing Set`, hidden in the model views. The details on
  the layouts show them. Model views opened later hide them at the next refresh.
- Line widths are the print widths of those layers. They are set once, when the layer is made, so your own values stay.
- Plans cut each level straight through and look down to the floor below. Stairs, furniture and entourage show when they
  are in the model.
- Rooms, room tags and a finish schedule for floors and ceilings are not in here yet.
- A style named `"Sheet 48"` in `library/styles/sheets.json` changes how drawings at 1/4" look, and no others.

## Testing it in Rhino 8

None of this has run in Rhino yet. Everything was checked outside it with stand-ins for the document and the linework.
About 20 minutes on the laptop:

1. If your test version already has the drawing set (typing `SH` starts it), go to step 3. Otherwise get this branch in a
   folder of its own, so nothing in your project folder changes. In the `Rhino Mind Canvas` folder:

       git fetch
       git worktree add ../RhinoMindSheets origin/claude/drawing-set

2. Open Rhino 8, run `_RunPythonScript` and choose `tools/install.py` in `RhinoMindSheets`. Restart Rhino. To go back
   later, run `tools/install.py` in your own folder again.
3. New file, feet and inches. Run `_RunPythonScript` and choose `tests/test_sheets.py`. It builds a small house and its
   set, changes it, and checks itself. It ends with ALL GOOD or a list of problems. Copy the text either way. It also
   says where it saved a picture of every sheet and `set.pdf`.
4. Open `set.pdf`. Look for: black lines in several widths, the thickest where walls are cut; a full title block with no
   `####`; dashed lines dashed, not solid; hatches in the cut walls.
5. In the same file, open the layout `A-101`. Measure a 36'-0" wall inside a detail, or check that the detail says
   1/4" = 1'-0". In the model views the drawings must not show.
6. In the model, move a window. Go back to `A-101`: it says **Out of date**. Type `RS`. Only some drawings should be drawn
   again. Note the seconds it reports.
7. Press Undo once. The window's drawings go back in one step. Redo.
8. On a plan sheet, move a tag and draw a line. Move a window in the model, `RS`. Your tag and line stay.
9. Rename the layout `A-301 ...` to `A-305 ...`. The section marks on the plans say A-305 a moment later.
10. On `A-101`, the section and elevation tags are solid black triangles with the number and sheet beside them, level and
    readable. The section triangles stand on their cut lines.
    Type `AD`, `Interior`, draw a line in a room: its tag is the same triangle in outline. Then type `AD`, `Detail`, and
    drag a rectangle over a wall in a section on `A-301`. A new sheet `A-501` opens with the detail.
11. Type `MK`, click a door tag, type `D1`. The tag and the door schedule both say D1.
12. Type `PC` and step through what it finds with Enter and `Show`.
13. New file, draw one wall, type `SH`, press Enter, then press Undo once. The layouts must be gone again.
    Now press Redo once: a line in the command history names the sheets that are missing. Type `RS`. Every sheet must be
    there once, with its drawing at the right scale and one title block. Press Undo twice: no sheets are left. If Redo is
    grey after the first Undo, note that instead; then there is nothing to put back.
14. In a real project file (a copy), type `SH` and Enter. Note how long the set takes and send that number with the text
    of step 3.

## Where the conventions come from

- Sheet letters and types (1 plans, 2 elevations, 3 sections, 4 enlarged views, 5 details, 6 schedules):
  [Archtoolbox, construction document sheet numbers](https://archtoolbox.com/construction-document-sheet-numbers), after
  the U.S. National CAD Standard.
- Text no smaller than 3/32" on paper: [VA drawing deliverable requirements](https://cfm.va.gov/cfm/til/bim/DwgDelivRqmts.pdf)
  and [City of Novato plan requirements](https://www.novato.gov/home/showpublisheddocument/37403/638567243794430000).
- 24 x 36 sheets, the 1-1/2" binding edge on the left and what a title block holds:
  [City of Oakland drawing standards](https://www.oaklandca.gov/Planning-Building/Building-Construction-Permits-Inspections/Drawing-Standards).
- Usual scales, and layers and line weights in general:
  [City of Novato](https://www.novato.gov/home/showpublisheddocument/37403/638567243794430000),
  [AEC CAD standard, The Church of Jesus Christ of Latter-day Saints](https://aec.churchofjesuschrist.org/docs/AEC%20CAD-STD%202009-v03.pdf).
- Round door tags, six-sided window tags, callouts with the drawing over the sheet number (the triangular section
  and elevation tags are your design):
  [VDCI, floor plan symbols](https://vdci.edu/learn/blueprint-reading/understanding-floor-plan-symbols-door-tags-window-symbols-keynote-call-outs-and-more).
- Columns of the door and window schedules:
  [Architecture Courses, door and window schedule](https://architecturecourses.org/build/door-and-window-schedule).
- Fields in title blocks: [Rhino 8 help, text fields](https://docs.mcneel.com/rhino/8/help/en-us/information/text_fields.htm).

Your building department's own checklist comes before all of these.
