"""Build NEO_evacuations_chronology.docx from the event table and the narrative files.

Inputs (read-only):
  ../neo-recheck-2026-12-09-all/events.csv   the event table
  narratives.json        one entry per Included event: cause, military, force, evacuation, resolution
  review_excluded.json   short texts for Review and Excluded rows
Output:
  NEO_evacuations_chronology.docx
  check_report.txt       result of the consistency checks

Run:  python -I -X utf8 build_chronology.py
The script stops without writing the document if a check fails.
"""
import csv, json, os, re, sys, datetime
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = "neo-recheck-2026-12-10-forces"
EVENTS = os.path.join(HERE, "..", BUILD, "events.csv")
OUT = os.path.join(HERE, "NEO_evacuations_chronology.docx")
DOC_DATE = "10 December 2026"

# Events with no start date in the table columns, or whose table date needs a qualifier
# in the heading: (sort key, heading text). The dates come from the row's own notes.
DATE_OVERRIDES = {
    "res_1948_pse_jerusalem": ("1948-07-18", "July 1948 (date disputed)"),
    "res_1950_prk_december_sealift": ("1950-12-04", "December 1950"),
    "res_1964_cyp_aug": ("1964-08-09", "August 1964"),
    "cna_1975_eth": ("1975-01-01", "January 1975"),
    "cna_1975_lbn": ("1975-08-01", "August 1975 to July 1976"),
    "crs_1983_grd": ("1983-10-20", "20-30 October 1983"),
    "cna_1985_lbn": ("1985-03-01", "March 1985 (list date)"),
    "cna_1986_yem": ("1986-01-13", "January 1986"),
    "sg_1988_mmr": ("1988-12-31", "1988"),
    "sg_1989_lbn": ("1989-02-15", "February to March 1989"),
    "cna_1989_pan": ("1989-05-11", "11 May to 29 June 1989"),
    "res_1990_tcd": ("1990-12-07", "December 1990"),
    "cna_1991_sdn": ("1991-01-01", "1991"),
    "res_1991_isr": ("1991-01-18", "January 1991"),
    "res_1991_sau": ("1991-01-17", "January 1991"),
    "res_1994_hti": ("1994-07-01", "July to September 1994"),
    "cna_1994_som": ("1994-09-08", "September 1994"),
    "res_1996_sau_desert_focus": ("1996-08-01", "August 1996"),
    "crs_1997_sle": ("1997-05-25", "25 May to 3 June 1997"),
    "cna_1998_idn": ("1998-05-15", "May 1998 (list date)"),
    "res_1998_kwt": ("1998-12-16", "December 1998"),
    "res_1999_mkd": ("1999-12-31", "1999"),
    "crs_2000_sle": ("2000-05-12", "May 2000"),
    "crs_2003_mrt": ("2003-06-08", "June 2003"),
    "res_2013_lby": ("2013-05-13", "May 2013"),
    "res_2013_egy": ("2013-07-02", "July 2013"),
    "res_2013_lby_oct": ("2013-10-06", "October 2013"),
    "res_2014_ukr": ("2014-02-25", "February 2014"),
    "res_2014_caf": ("2014-09-10", "10 September 2014 to January 2015"),
    "res_2015_bdi": ("2015-04-30", "Spring 2015"),
    "res_2018_hti": ("2018-07-10", "July 2018"),
    "res_2019_hti": ("2019-02-15", "February 2019"),
    "res_2021_hti": ("2021-07-15", "July 2021"),
    "res_2021_eth": ("2021-11-22", "November 2021"),
    "res_2023_sdn_citizens": ("2023-04-24", "24 April to 4 May 2023"),
}

EXEC_PLAIN = {
    "Completed": "completed evacuation or lift",
    "Standby": "standby only; no US lift",
    "Security support": "security support to a post; no evacuation",
    "Standby; civilian departures recorded": "standby; people left by civilian means",
    "Standby; allied evacuation recorded": "standby; an ally carried the evacuees",
    "Direct support; no US carriage shown": "support to another party's evacuation; no US carriage shown",
    "Security support; evacuation flight recorded": "security support, with an evacuation flight recorded",
    "Attempted; aborted": "attempted and aborted; no one evacuated",
}
FLAGS = [("ind_military_dependents", "military-dependent departure"), ("ind_rescue", "rescue"),
         ("ind_head_of_state", "head-of-state extraction"), ("ind_refugee_mass_lift", "refugee or mass lift")]
PARTS = [("cause", "Cause"), ("military", "Military involvement"), ("force", "Casualties and force used"),
         ("evacuation", "The evacuation"), ("resolution", "Resolution")]


def table_line(r):
    """Staging country, safe haven and US forces involved, quoted from the table; None if all blank."""
    bits = []
    for col, lab in (("Staging country", "Staging"), ("Safe haven", "Safe haven")):
        v = r[col].strip()
        if v: bits.append(f"{lab}: {v.rstrip('.')}.")
    pk = [f"{int(r[c]):,} {w}" for c, w in (("Peak US troops", "troops"), ("Peak US ships", "ships"),
                                            ("Peak US aircraft", "aircraft")) if r[c].strip()]
    if pk: bits.append("US forces involved: " + ", ".join(pk) + ".")
    return " ".join(bits) or None


def _load(name):
    p = os.path.join(HERE, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


CONCERNS = _load("concerns.json")
ROUTES = _load("routes.json")
MODE_WORD = {"air": "by air", "heli": "by helicopter", "sea": "by sea", "land": "overland"}


def routes_line(eid):
    """Serials as text: '1. By air, Lahore to Tehran (label). ...'; inferred points are marked."""
    ev = ROUTES.get(eid)
    if not ev or not ev["serials"] or ev.get("held"):
        return None
    def pt(p):
        if not p or not p.get("place"):
            return "a destination the sources do not name"
        return p["place"] + ("" if p.get("basis") == "sourced" else " (inferred)")
    out = []
    many = len(ev["serials"]) > 1
    for s in ev["serials"]:
        t = f"{MODE_WORD[s['mode']].capitalize()}, {pt(s['poe'])} to {pt(s.get('pod'))}"
        if s.get("what"): t += f": {s['what'].rstrip('.')}"
        out.append((f"{s['n']}. " if many else "") + t + ".")
    return " ".join(out)


def fmt_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def span(a, b):
    if not b or b == a:
        return fmt_date(a)
    da, db = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
    if da.year == db.year and da.month == db.month:
        return f"{da.day}-{db.day} {da.strftime('%B %Y')}"
    if da.year == db.year:
        return f"{da.day} {da.strftime('%B')} to {db.day} {db.strftime('%B %Y')}"
    return f"{fmt_date(a)} to {fmt_date(b)}"


def when(r):
    """Return (sort key, heading date text)."""
    if r["ID"] in DATE_OVERRIDES:
        return DATE_OVERRIDES[r["ID"]]
    os_, oe, es, ee = (r[k].strip() for k in ("Operation start", "Operation end", "Evacuation start", "Evacuation end"))
    if os_:
        return os_, span(os_, oe if oe and oe >= os_ else "")
    if es:
        end = ee or oe
        return es, span(es, end if end and end >= es else "")
    return r["Year"] + "-12-31", r["Year"]


def num(s):
    return f"{int(s):,}"


# The four force-risk fields: (value column, qualifier column, word used for the field in a
# "by default" sentence, word used in a "not coded" sentence, sourced-statement patterns by value).
FORCE = [
    ("US military deaths", "Deaths qualifier", r"deaths", r"deaths", None),
    ("US military injuries", "Injuries qualifier", r"injuries", r"injuries", None),
    ("US fired upon", "Fired upon qualifier", r"hostile fire against", r"fired upon",
     {"Yes": r"(?<!not )fired upon", "No": r"not fired upon"}),
    ("US fired shots", "Fired shots qualifier", r"shots fired by", r"fired shots",
     {"Yes": r"fired shots", "No": r"fired no shots|did not fire"}),
]
DEFAULT_MARK = "by default"


def force_checks(i, r, force):
    """Errors for the force part: a default must be described as a default and never as sourced;
    a sourced value must be stated and not called a default; a blank must be described as not coded."""
    err = []
    sents = re.split(r"(?<=\.)\s+", force)
    dflt = " ".join(s for s in sents if DEFAULT_MARK in s)
    rest = " ".join(s for s in sents if DEFAULT_MARK not in s)
    nc = " ".join(s for s in sents if "not coded" in s)
    for col, qcol, dword, ncword, pats in FORCE:
        v, q = r[col].strip(), r.get(qcol, "").strip()
        if q.startswith("Assumed"):
            if not re.search(dword, dflt):
                err.append(f"{i}: {col} is an assumed default but no 'by default' sentence names it")
            any_sourced = rf"{dword} \d" if pats is None else "|".join(pats.values())
            if re.search(any_sourced, rest):
                err.append(f"{i}: {col} is an assumed default but the entry states it as sourced")
        elif v:
            if re.search(dword, dflt):
                err.append(f"{i}: {col} is sourced ({q}) but the entry calls it a default")
            want = rf"{dword} {re.escape(v)}\b" if pats is None else pats.get(v, r"$^")
            if not re.search(want, rest):
                err.append(f"{i}: {col} = {v} ({q}) not stated in the force part")
        else:
            if not re.search(ncword, nc):
                err.append(f"{i}: {col} is blank but the entry does not say it is not coded")
            if re.search(dword, dflt):
                err.append(f"{i}: {col} is blank but the entry calls it a default")
    return err


def run_checks(events, N, RX):
    """Return (errors, warnings). Errors stop the build."""
    err, warn = [], []
    by = {r["ID"]: r for r in events}
    inc = [r["ID"] for r in events if r["Inclusion"] == "Included"]
    rev = [r["ID"] for r in events if r["Inclusion"] == "Review"]
    exc = [r["ID"] for r in events if r["Inclusion"] == "Excluded"]
    for name, ids, got in (("Included", inc, N), ("Review", rev, RX["review"]), ("Excluded", exc, RX["excluded"])):
        miss = sorted(set(ids) - set(got)); extra = sorted(set(got) - set(ids))
        if miss: err.append(f"{name}: no text for {miss}")
        if extra: err.append(f"{name}: text for ids not in that class {extra}")
    for i in inc:
        if i not in N: continue
        e, r = N[i], by[i]
        for p, _ in PARTS:
            if not e.get(p, "").strip(): err.append(f"{i}: empty part {p}")
        ev = e.get("evacuation", ""); whole = " ".join(e.values())
        t = r["Total evacuated"].strip()
        if t:
            if num(t) not in ev: err.append(f"{i}: Total evacuated {num(t)} not in the evacuation part")
        elif not re.search(r"(?i)no (sourced |evacuation )?total", ev):
            err.append(f"{i}: table has no total but the text does not say so")
        # other sourced numbers: must appear somewhere in the entry
        for col in ("Americans evacuated", "Others evacuated", "Evacuated by US military transport",
                    "Third-country nationals evacuated"):
            v = r[col].strip()
            if v and num(v) not in whole: warn.append(f"{i}: {col} {num(v)} not mentioned")
        err += force_checks(i, r, e["force"])
        if any(r[c].strip() for c in ("Est. total evacuated (low)", "Est. total evacuated (best)", "Est. total evacuated (high)")):
            if "stimate" not in ev: err.append(f"{i}: has an estimate but the text does not label one")
            for c in ("Est. total evacuated (low)", "Est. total evacuated (best)", "Est. total evacuated (high)"):
                v = r[c].strip()
                if v and num(v) not in ev: warn.append(f"{i}: {c} {num(v)} not mentioned")
        for col, _lab in FLAGS:
            if r[col] == "1" and "Flagged" not in ev: warn.append(f"{i}: {col}=1 not mentioned")
    return err, warn


def shade(par, fill="F2F2F2"):
    pPr = par._p.get_or_add_pPr(); shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill); pPr.append(shd)


def build(events, N, RX):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(1))
    st = doc.styles
    st["Normal"].font.name = "Calibri"; st["Normal"].font.size = Pt(11)
    st["Normal"].paragraph_format.space_after = Pt(4)
    for name, size in (("Title", 24), ("Heading 1", 16), ("Heading 2", 12.5)):
        s = st[name]; s.font.name = "Calibri"; s.font.size = Pt(size); s.font.bold = True
        s.font.color.rgb = RGBColor(0x1F, 0x2A, 0x44)
        s.element.rPr.rFonts.set(qn("w:asciiTheme"), "minorHAnsi") if s.element.rPr is not None and s.element.rPr.rFonts is not None else None
        s.paragraph_format.keep_with_next = True
    st["Heading 1"].paragraph_format.space_before = Pt(18); st["Heading 1"].paragraph_format.space_after = Pt(8)
    st["Heading 2"].paragraph_format.space_before = Pt(14); st["Heading 2"].paragraph_format.space_after = Pt(2)

    # page numbers in the footer
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), tag); r._r.append(fc)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = text; r._r.append(it)

    inc = sorted((r for r in events if r["Inclusion"] == "Included"), key=lambda r: (when(r)[0], r["ID"]))
    rev = sorted((r for r in events if r["Inclusion"] == "Review"), key=lambda r: (when(r)[0], r["ID"]))
    exc = sorted((r for r in events if r["Inclusion"] == "Excluded"), key=lambda r: (when(r)[0], r["ID"]))

    doc.add_paragraph("US evacuation operations, 1946-2023", style="Title")
    p = doc.add_paragraph(); p.add_run("A chronological summary of each event in the rechecked table").italic = True
    doc.add_paragraph(f"{DOC_DATE}. Built from outputs\\{BUILD} ({len(events)} rows: {len(inc)} Included, "
                      f"{len(rev)} Review, {len(exc)} Excluded).")

    doc.add_heading("How to read this document", level=1)
    notes = [
        "Each Included event has one entry, in order of the date the US military operation began. Where the table has no operation start, the first evacuation date or a date from the row's notes is used, and the heading says so where the date is a list date or is disputed.",
        "Every entry is written from the event table and its evidence. A statement that something is \"not recorded in the sources read\" means the field is blank in the table. A blank count is never a zero: it means no source read gives the figure.",
        "Casualties and force used follow the author's default rule of 9 December 2026. For an Included event, US military deaths, US military injuries, hostile fire against US forces and shots fired by US forces that no source read reports are coded as none (0 or No) by default. The entry says so (\"coded as none by default, an assumption that is not confirmed\"): such a value is an assumption, not a finding. Values a source states, including sourced zeros and sourced \"No\", are given with their qualifier. A force field that is \"not coded\" is blank on purpose: the evidence mentions casualties or fire, but whether they belong to the event is a scope question still open with the author, and the entry says what the evidence mentions.",
        "Totals carry the table's qualifier in brackets. \"Exact\" and \"reported\" are stated figures. A \"lower bound\" means at least that many. A \"subtotal\" covers only part of the operation, such as one lift or one ship. \"Derived\" means the figure is a sum that no single source states. \"Sources conflict\" means at least one other official figure exists.",
        "Estimates are always labelled as estimates and are never the sourced total. They appear only where the table has an entry in its estimate columns.",
        "The total counts everyone moved through the coordinated operation, by military or government-arranged civilian transport, of any nationality. The force itself, including Marine guards, is not counted. Where a source separates the number carried on US military transport, the entry gives it.",
        "The line under each heading gives the execution class in plain words: a completed evacuation or lift, a standby with no US lift, security support to a post, support to another party's evacuation, or an attempt that was aborted.",
        "Four flags mark special types of event, and the entry says so: military-dependent departures from US bases or US-run zones, rescues of detained Americans, head-of-state extractions, and refugee or mass lifts.",
        "Where the table records them, the staging country, safe haven and US troops, ships and aircraft are given in a closing \"From the table\" line, quoted as the table has them. By the author's ruling of 10 December 2026 these three figures count the forces involved over the whole operation, not the most present at one time; forces kept at their home stations and only placed on alert are not counted. Where only a single-day figure is known it is a lower bound. The table's columns still carry the old name \"Peak\".",
        "\"Officials’ concerns\" and \"Complications\" list what US government, diplomatic or military officials worried about regarding the evacuation, and what went wrong or made it harder. Each item is drawn from a source in the evidence. An entry with no such list has none in the sources read, which does not mean there were none.",
        "\"Routes\" lists each serial where US-arranged transport moved evacuees: the mode, the place evacuees boarded and the first place they were landed. A place marked \"(inferred)\" is not named in a source. Onward travel is not listed.",
        "Review events are not part of the accepted set; they follow the main chronology with the reason each is under review. Excluded rows are listed last with the reason for exclusion.",
    ]
    for n in notes:
        doc.add_paragraph(n, style="List Bullet")

    doc.add_heading("Chronology of Included events", level=1)
    for r in inc:
        e = N[r["ID"]]; _, date_text = when(r)
        doc.add_heading(f"{date_text}: {r['Country']}", level=2)
        meta = []
        op = r["Operation"].strip()
        if op: meta.append(op)
        meta.append(EXEC_PLAIN[r["Execution"]].capitalize())
        fl = [lab for col, lab in FLAGS if r[col] == "1"]
        if fl: meta.append("Flag: " + ", ".join(fl))
        meta.append(r["ID"])
        mp = doc.add_paragraph(); mr = mp.add_run(" | ".join(meta)); mr.italic = True; mr.font.size = Pt(9.5)
        mr.font.color.rgb = RGBColor(0x55, 0x55, 0x55); mp.paragraph_format.keep_with_next = True
        for key, label in PARTS:
            p = doc.add_paragraph(); p.add_run(label + ". ").bold = True; p.add_run(e[key])
        for key, label in (("concerns", "Officials’ concerns"), ("complications", "Complications")):
            its = CONCERNS.get(r["ID"], {}).get(key, [])
            if its:
                p = doc.add_paragraph(); p.add_run(label + ".").bold = True; p.paragraph_format.keep_with_next = True
                for it in its:
                    q = doc.add_paragraph(style="List Bullet")
                    q.add_run(it["text"] + (f" ({it['who']})" if it.get("who") else ""))
        rl = routes_line(r["ID"])
        if rl:
            p = doc.add_paragraph(); p.add_run("Routes. ").bold = True; p.add_run(rl)
        tl = table_line(r)
        if tl:
            p = doc.add_paragraph(); p.add_run("From the table. ").bold = True; p.add_run(tl)

    doc.add_heading("Events under review", level=1)
    doc.add_paragraph("These rows are kept for audit and are not in the accepted set. Each is still open for lack of evidence or because the decisions taken so far do not settle it.")
    for r in rev:
        _, date_text = when(r)
        p = doc.add_paragraph(); p.add_run(f"{date_text}, {r['Country']} ({r['ID']}). ").bold = True
        p.add_run(RX["review"][r["ID"]])

    doc.add_heading("Excluded rows", level=1)
    doc.add_paragraph("Kept in the table for audit and ruled out by an author decision.")
    for r in exc:
        p = doc.add_paragraph(style="List Bullet"); p.add_run(RX["excluded"][r["ID"]] + f" ({r['ID']})")

    doc.save(OUT)
    return len(inc), len(rev), len(exc)


def main():
    events = list(csv.DictReader(open(EVENTS, encoding="utf-8-sig")))
    N = json.load(open(os.path.join(HERE, "narratives.json"), encoding="utf-8"))
    RX = json.load(open(os.path.join(HERE, "review_excluded.json"), encoding="utf-8"))
    err, warn = run_checks(events, N, RX)
    lines = [f"Checks against {BUILD}\\events.csv", f"Errors: {len(err)}", *("  " + x for x in err),
             f"Warnings: {len(warn)}", *("  " + x for x in warn)]
    if err:
        open(os.path.join(HERE, "check_report.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print("\n".join(lines)); sys.exit(1)
    counts = build(events, N, RX)
    # read the document back
    d = Document(OUT)
    h2 = [p.text for p in d.paragraphs if p.style.name == "Heading 2"]
    ids = re.findall(r"\| ([a-z]+_\d{4}_[a-z0-9_]+)$", "\n".join(p.text for p in d.paragraphs), flags=re.M)
    inc_ids = [r["ID"] for r in events if r["Inclusion"] == "Included"]
    ok = len(h2) == counts[0] and sorted(ids) == sorted(inc_ids)
    words = sum(len(p.text.split()) for p in d.paragraphs)
    lines += [f"Document: {counts[0]} Included entries, {counts[1]} Review, {counts[2]} Excluded",
              f"Read back: {len(h2)} entry headings; {len(ids)} ids in meta lines, each Included id exactly once: {sorted(ids) == sorted(inc_ids)}",
              f"Words: {words}"]
    open(os.path.join(HERE, "check_report.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if not ok: sys.exit(2)


if __name__ == "__main__":
    main()
