"""Check routes.json and gazetteer.json before they go on the maps.

Errors (stop):  a place missing from the gazetteer; a "sourced" point whose span is not found verbatim
                in its evidence rows or the local source file they point to; a point labelled sourced
                with no evidence id; an unknown mode or role; an event id that is not Included.
Warnings:       a POE more than TOL_KM from the crisis country's outline; a gazetteer point more than
                TOL_KM from its stated country; a sourced span that does not mention the place name.
Run:  python -I -X utf8 check_routes.py <polygons.csv>
Writes routes_check.txt.
"""
import csv, json, math, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
BUILD = os.path.join(HERE, "..", "neo-recheck-2026-12-10-conflicts")
TOL_KM = 60
MODES = {"air", "heli", "sea", "land"}
ROLES = {"APOE", "APOD", "SPOE", "SPOD", "HLZ", "start", "end"}
GENERIC = {"airport", "harbour", "harbor", "beach", "compound", "embassy", "ships", "airfield", "campus", "peninsula", "international", "residence", "station", "crossing", "border"}
ALSO = {"PAK": ["BGD"], "ISR": ["PSE"], "VNM": [], "YEM": ["YMD"]}
NO_POLY = {"GUM", "UMI", "SHN", "ATF", "IOT", "XSEA"}  # small islands and "at sea": no outline check


def norm(s):
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def found(span, text):
    """'exact' if the span is in the text; 'gapped' if its words appear in order within a window of
    four times its length (two-column OCR interleaves lines); else None."""
    if len(span.strip()) < 15:
        return None
    span = norm(span).replace("- ", "").replace("-", ""); text = text.replace("- ", "").replace("-", "")
    if span[:200] in text:
        return "exact"
    words = re.findall(r"[a-z0-9']+", span[:200])
    if len(words) < 5:
        return None
    tw = re.findall(r"[a-z0-9']+", text)
    first = [i for i, w in enumerate(tw) if w == words[0]]
    for i in first:
        j, k, lim = i, 0, i + 4 * len(words)
        while j < len(tw) and j < lim and k < len(words):
            if tw[j] == words[k]: k += 1
            j += 1
        if k == len(words):
            return "gapped"
    return None


def load_polys(path):
    rings = collections.defaultdict(list)
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        rings[(r["iso3"], r["polygon_group"])].append((float(r["longitude"]), float(r["latitude"])))
    by = collections.defaultdict(list)
    for (iso, _), pts in rings.items():
        by[iso].append(pts)
    return by


def inside(pt, ring):
    x, y = pt; c = False
    for i in range(len(ring)):
        x1, y1 = ring[i]; x2, y2 = ring[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def km_to_country(pt, rings):
    if any(inside(pt, r) for r in rings):
        return 0.0
    lon, lat = pt; k = math.cos(math.radians(lat))
    return min(math.hypot((x - lon) * k, y - lat) for r in rings for x, y in r) * 111.0


def main():
    polys = load_polys(sys.argv[1])
    R = json.load(open(os.path.join(HERE, sys.argv[2] if len(sys.argv) > 2 else "routes.json"), encoding="utf-8"))
    G = json.load(open(os.path.join(HERE, sys.argv[3] if len(sys.argv) > 3 else "gazetteer.json"), encoding="utf-8"))
    events = {r["ID"]: r for r in csv.DictReader(open(os.path.join(BUILD, "events.csv"), encoding="utf-8-sig"))}
    ev_rows = {r["evidence_id"]: r for r in csv.DictReader(open(os.path.join(BUILD, "evidence.csv"), encoding="utf-8-sig"))}
    src_files = {r["source_id"]: r.get("local_file", "") for r in
                 csv.DictReader(open(os.path.join(BUILD, "sources.csv"), encoding="utf-8-sig"))}
    file_cache = {}

    def texts(eids):
        out = []
        for i in eids:
            r = ev_rows.get(i)
            if not r:
                continue
            out.append(" ".join(v for v in r.values() if v))
            cands = []
            for f in ("recheck_locator", "locator"):
                m = re.match(r"([^\s]+?\.(?:txt|md|html|htm|json|csv))", r.get(f, ""))
                if m: cands.append(m.group(1))
            lf = src_files.get(r.get("source_id", ""), "")
            if re.search(r"\.(txt|md|html|htm|json)$", lf, re.I): cands.append(lf)
            for c in cands:
                p = c if re.match(r"[A-Za-z]:", c) else os.path.join(ROOT, c.replace("/", os.sep))
                if p not in file_cache:
                    file_cache[p] = open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
                out.append(file_cache[p])
        return norm(" ".join(out))

    err, warn, stats = [], [], collections.Counter()
    for eid, ev in R.items():
        row = events.get(eid)
        if not row or row["Inclusion"] != "Included":
            err.append(f"{eid}: not an Included event"); continue
        iso = row["ISO3"]
        for s in ev["serials"]:
            tag = f"{eid} serial {s.get('n')}"
            if s.get("mode") not in MODES: err.append(f"{tag}: mode {s.get('mode')!r}")
            for end in ("poe", "pod"):
                p = s.get(end)
                if not p: stats[f"{end} none"] += 1; continue
                place = p.get("place")
                if place not in G: err.append(f"{tag}: {end} place {place!r} not in gazetteer"); continue
                if p.get("role") not in ROLES: err.append(f"{tag}: {end} role {p.get('role')!r}")
                stats[f"{end} {p.get('basis')}"] += 1
                if p.get("basis") == "sourced":
                    if not p.get("evidence"): err.append(f"{tag}: {end} sourced with no evidence id")
                    elif any(ev_rows.get(i, {}).get("event_id") != eid for i in p["evidence"]):
                        err.append(f"{tag}: {end} evidence id not of this event: {p['evidence']}")
                    elif not (how := found(p.get("span", ""), texts(p["evidence"]))):
                        err.append(f"{tag}: {end} span not found verbatim in {p['evidence']}: {p.get('span','')[:90]!r}")
                    else:
                        stats["span " + how] += 1
                        toks = [norm(t) for t in re.split(r"[,()/]", place) if len(t.strip()) > 2]
                        toks += [w for t in toks for w in t.split() if len(w) > 4 and w not in GENERIC]
                        if not any(t in norm(p["span"]) for t in toks):
                            warn.append(f"{tag}: {end} span does not name {place!r}")
                elif p.get("basis") != "inferred":
                    err.append(f"{tag}: {end} basis {p.get('basis')!r}")
                g = G[place]; pt = (g["lon"], g["lat"])
                if end == "poe" and iso in polys and g.get("kind") != "ship":
                    d = min(km_to_country(pt, polys[i]) for i in [iso] + ALSO.get(iso, []) if i in polys)
                    if d > TOL_KM: warn.append(f"{tag}: POE {place!r} is {d:.0f} km outside {iso}")
    for place, g in G.items():
        iso = g.get("iso3")
        if iso in polys and g.get("kind") != "ship":
            d = km_to_country((g["lon"], g["lat"]), polys[iso])
            if d > TOL_KM: warn.append(f"gazetteer: {place!r} is {d:.0f} km from {iso}")
        elif iso not in NO_POLY and g.get("kind") != "ship":
            warn.append(f"gazetteer: {place!r} has iso3 {iso!r} with no outline")
    cpath = sys.argv[4] if len(sys.argv) > 4 else "concerns.json"
    if os.path.exists(os.path.join(HERE, cpath)):
        C = json.load(open(os.path.join(HERE, cpath), encoding="utf-8"))
        for eid, c in C.items():
            if eid not in events or events[eid]["Inclusion"] != "Included":
                err.append(f"{eid}: concerns for an event that is not Included"); continue
            for kind in ("concerns", "complications"):
                for n, it in enumerate(c.get(kind, []), 1):
                    tag = f"{eid} {kind} {n}"
                    stats[kind] += 1
                    if not it.get("text", "").strip(): err.append(f"{tag}: empty text")
                    if len(it.get("text", "").split()) > 45: warn.append(f"{tag}: over 45 words")
                    if not it.get("evidence"): err.append(f"{tag}: no evidence id")
                    elif any(ev_rows.get(i, {}).get("event_id") != eid for i in it["evidence"]):
                        err.append(f"{tag}: evidence id not of this event: {it['evidence']}")
                    elif not found(it.get("span", ""), texts(it["evidence"])):
                        err.append(f"{tag}: span not found in {it['evidence']}: {it.get('span','')[:90]!r}")
        miss = sorted(set(R) - set(C))
        if miss: err.append(f"events with routes entry but no concerns entry: {miss}")
    lines = [f"Events: {len(R)}  Places: {len(G)}", "Points: " + ", ".join(f"{k} {v}" for k, v in sorted(stats.items())),
             f"Errors: {len(err)}", *("  " + x for x in err), f"Warnings: {len(warn)}", *("  " + x for x in warn)]
    open(os.path.join(HERE, "routes_check.txt" if len(sys.argv) < 3 else os.path.splitext(sys.argv[2])[0] + "_check.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
