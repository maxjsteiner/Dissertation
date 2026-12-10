# Dissertation: US noncombatant evacuation operations, 1946–2023

## Chronology of evacuations

`chronology/` holds a chronological summary of each event in the event table
(build of 9 December 2026: 166 included events, 17 under review, 11 excluded).
Each entry gives the cause, the military involvement, casualties and force
used, the evacuation itself, and the resolution.

| File | What it is |
|---|---|
| `chronology/NEO_evacuations_chronology.docx` | The summary as a Word document |
| `chronology/web/index.html` | The same summary as a scrollable page, with a locator map and a scale graphic per event (reads `events.json` and `geo.json` beside it; serve the folder over HTTP to open it) |
| `chronology/narratives.json`, `review_excluded.json` | The entry text, keyed by event ID |
| `chronology/build_chronology.py`, `build_web.py` | Scripts that build the Word file and the page data from the event table |
| `chronology/check_report.txt` | Result of the consistency checks between the text and the table |

How to read the entries:

- US military deaths, injuries, "fired upon" and "fired shots": where no source
  read reports any, the table codes none by default. This is an assumption, not
  a confirmed zero; the entries say so, and the web page marks those values with
  an asterisk. A few cells stay uncoded where a scope question is open.
- For other fields, a dash on the page or "not recorded in the sources read"
  means the field is blank in the table. A blank is never a zero.
- Totals carry the table's qualifier (lower bound, subtotal, derived, sources
  conflict). Estimates are labelled as estimates and are never the sourced total.
- Maps use present-day borders and locate the crisis country only.

The event table, its evidence and its sources are not in this repository, so
the build scripts cannot be rerun from here as they stand.
