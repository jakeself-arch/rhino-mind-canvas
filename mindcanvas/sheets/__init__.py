"""Drawing sets: plans, elevations, sections, details and schedules on Rhino layouts.

    model.py        one drawing: what it shows, at which scale, where its linework lives (plain Python)
    numbering.py    sheet numbers, sizes, scales and how drawings fill a sheet (plain Python)
    marks.py        door, window and other marks (plain Python)
    tables.py       schedules: rows, columns, cells (plain Python)
    links.py        which drawing is on which sheet, so every callout can say it (plain Python)
    diff.py         new linework against what is there: hand edits stay (plain Python)
    check.py        the check before printing (plain Python)
    kinds.py        what can be tagged and scheduled: one interface, new kinds register themselves

    store.py        drawings and sheets in the Rhino document
    levels.py       what a house needs drawn: levels, sides, sections, their crops
    views.py        a drawing's cut and camera -> linework from the MCDrawing engine
    watch.py        which drawings are out of date
    board.py        linework, texts and tables in the model, changed only where they differ
    symbols.py      callouts, tags, drawing titles, title blocks
    layouts.py      sheets and their details
    refresh.py      one button: bring everything up to date
    setup.py        one step: make the set, or add what is missing

User guide and sources: docs/SHEETS.md. How it works: docs/DEVELOPING.md, "Drawing sets".
"""
