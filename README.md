# Dissertation: US noncombatant evacuation operations, 1946–2023

## Chronology of evacuations

`chronology/` holds a chronological summary of each event in the event table
(build of 10 December 2026: 165 included events, 17 under review, 12 excluded).
Each entry gives the cause, the military involvement, casualties and force
used, the evacuation itself, the resolution, what officials were concerned
about, what complications arose, and the routes evacuees were moved on.

| File | What it is |
|---|---|
| `chronology/NEO_evacuations_chronology.docx` | The summary as a Word document |
| `chronology/web/index.html` | The same summary as a scrollable page, with a map per event that draws the evacuation routes where US-arranged transport moved people (reads `events.json` and `geo.json` beside it; serve the folder over HTTP to open it) |
| `chronology/narratives.json`, `review_excluded.json` | The entry text, keyed by event ID |
| `chronology/build_chronology.py`, `build_web.py`, `check_routes.py`, `ne10.py, sea_route.py (routes sea legs through water)` | Scripts that build the Word file and the page data from the event table, and check the routes against the evidence |
| `chronology/check_report.txt` | Result of the consistency checks between the text and the table |

How to read the entries:

- US military deaths, injuries, "fired upon" and "fired shots": where no source
  read reports any, the table codes none by default. This is an assumption, not
  a confirmed zero, and each entry says so. A few cells stay uncoded where a scope question is open.
- For other fields, a dash on the page or "not recorded in the sources read"
  means the field is blank in the table. A blank is never a zero.
- Totals carry the table's qualifier (lower bound, subtotal, derived, sources
  conflict). Estimates are labelled as estimates and are never the sourced total.
- Maps use present-day borders. A route runs from the place evacuees boarded
  to the first place they were landed; onward travel is not drawn. A solid line
  means a source names both ends, a dashed line that one end is inferred.
  Country outlines are from Natural Earth (public domain).
- Officials' concerns and complications are drawn from the sources read. An
  entry with none listed has none in those sources, which does not mean there
  were none.

The event table, its evidence, its sources and the route and concern files
that quote them are not in this repository, so
the build scripts cannot be rerun from here as they stand.
