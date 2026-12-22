# The Rhino Mind UI: how it fits together

What it looks like comes from one theme file, what it can start from one command
table, and what it changes goes through the same engine calls as the MC commands.

| Module | What it does |
| --- | --- |
| `theme.py` | Every color, font, size, line and icon in the UI. Read from `design/tokens.json` (the design guide's file); `design_defaults.json` is the built-in copy for anything missing or broken there |
| `uicommands.py` | The command table: toolbar, Ctrl+K search, right-click menus, short keys |
| `styles.py` | Styles: assemblies you can edit in the model, detach, rename; other kinds register theirs |
| `runs.py`, `wallnet.py` | Walls as plan runs: temporary dimensions, moves, locks, split |
| `safe.py` | One edit is one undo step; a failed one is put back |
| `selection.py` | One shared look at the selection |
| `timing.py` | The timing log (MCTiming) |
| `viewport/` | Handles, dimensions and previews drawn in the view |
| `rooms.py` | Rooms and building outlines from the walls, for floors and roofs |
| `ask.py`, `eto/toolcard.py` | What a running command asks for: its settings show in the panel, the command line lists none ([COMMANDS.md](COMMANDS.md)) |
| `cmd/liveedit.py` | The loop of the commands that change what is selected: each change shows at once |
| `findcommand.py` | Finding a command by plain words, for the Commands tab and Ctrl+K: `WORDS` holds what else each one is called |
| `eto/commandlist.py` | The Commands tab: search, what fits the selection, kept and last used, groups that fold |
| `shortlist.py` | The commands used last and the ones kept on top, between sessions |
| `launch.py`, `shell.py` | Starting and stopping tools; turning the UI on and off, models opening and closing |
| `cmd/chain.py`, `cmd/drawarea.py` | Drawing lines and areas in tools that stay on |
| `snaps.py`, `cmd/snapping.py` | Where a click goes: walls, points before, in line ([SNAPPING.md](SNAPPING.md)) |
| `remove.py` | Deleting assemblies completely |
| `updater.py`, `eto/updates.py` | Versions: `docs/UPDATES.md` |
| `eto/workspace.py`, `eto/toolbar.py`, `eto/search.py`, `eto/kit.py` | The panel, the toolbar, the search box and their drawn controls |

## Adding another kind of object (cabinets, trim, ...)

Do this where your module is imported (`mindcanvas/kinds/<yours>.py` is a good place). Nothing in the UI modules
has to change.

```python
from .. import props, styles, uicommands

# its settings in the Properties panel, and the buttons under them
props.FIELDS["cabinet"] = [props.Field("assembly", "Style", "assembly"), props.Field("width", "Width", "length")]
props.ACTIONS["cabinet"] = [("Lay out equally", "MCCabinetLayout")]
props.KIND_NAMES["cabinet"] = ("cabinet", "cabinets")

# its list in the Styles tab. The default works when the styles are library assemblies with this kind.
# Subclass KindStyles for anything else: names, active, activate, bands or picture, assign, open_editor.
styles.register_kind(styles.KindStyles("cabinet", "Cabinets", draws_with="CB"))

# its place in the toolbar, the search and the right-click menu (add the alias to tools/aliases.json)
uicommands.register_tool(uicommands.Command("Cabinet", "CB", "MCCabinet", "Lay out cabinets along a wall.",
                                            icon="cabinet", tool=True, kinds=("cabinet",)))
```

A drawing tool wraps every prompt in `launch.stoppable(getter)`, so the toolbar can stop it and the panel can change
its style; `cmd/chain.Loop` does the rest (previews, undo, a build that fails).

Buttons are drawn with `kit.face(graphics, x, y, w, h, "control.button.hover")`: the design guide's fading face, painted once per
state, size and screen scale and then reused.

## Settings of a command

A command takes `ask` where it would take `Rhino.Input`, and the rest reads as before:

```python
from .. import ask
from . import ui

RI = ask
gp = RI.Custom.GetPoint()
height = RI.Custom.OptionDouble(9.0)
ui.add_option_double(gp, "Height", height, label="Height")         # a box in the panel
i_flip = gp.AddOption("Flip", label="Flip it")                      # a button
if gp.Get() == RI.GetResult.Option: ...                             # height.CurrentValue is the new one, gp.OptionIndex() the button
i = ask.pick("Which view", names)                                  # a list with every choice in view, instead of a dialog
```

- Never `Rhino.Input` options, `ShowListBox` or `GetString` in `cmd/`: `tests/offline/test_ask.py` looks for them.
- A new command goes into `uicommands.COMMANDS`, one of its `GROUPS`, `findcommand.WORDS` and [COMMANDS.md](COMMANDS.md). The offline tests say which is missing.
- Labels are short: a panel is 300 wide. `tests/offline/fakepanel.py` refuses longer ones.

## Rules

- Colors, fonts, sizes: `theme.rgb("color.text.primary")`, `theme.num("size.control")`. Nothing hard-coded.
- Change the model inside `with safe.edit(doc, "Mind Canvas: ...", ids, lib):`, several objects through
  `engine.build_many`, and time it with `timing.span("...")`.
- Draw a light preview while something is dragged or typed. Rebuild once, when it is let go or Enter is pressed.
- Event handlers only raise a flag. The work happens on the next Idle, through `safe.guard`.
