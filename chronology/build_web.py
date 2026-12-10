"""Write the data files for the web version of the chronology (web/events.json, web/geo.json).

Inputs (read-only): the event table named in build_chronology.py, narratives.json,
review_excluded.json, and the country outlines given as the first argument
(world_country_polygons.csv from the R project).
The page itself is web/index.html, which fetches the two files written here.

Run:  python -I -X utf8 build_web.py <path to world_country_polygons.csv>
"""
import csv, json, os, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_chronology as bc

WEB = os.path.join(HERE, "web")
TOL = 0.04          # outline simplification tolerance, degrees
MIN_AREA = 0.004    # rings smaller than this (square degrees) are dropped unless the country's largest

# Marker positions (lon, lat) where the country outline alone would mislead.
MARKERS = {
    "res_1948_pse_jerusalem": (35.22, 31.78, "Jerusalem"),
    "res_1956_gaza_un": (34.45, 31.50, "Gaza"),
    "cna_1986_yem": (45.03, 12.79, "Aden"),
}
ISO_FALLBACK = {"YMD": "YEM"}


def dp(pts, tol):
    """Douglas-Peucker, iterative."""
    if len(pts) < 5:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]; bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        best, bi = 0.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            if L == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
                d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best:
                best, bi = d, i
        if best > tol * tol:
            keep[bi] = True
            stack.append((a, bi)); stack.append((bi, b))
    return [p for p, k in zip(pts, keep) if k]


def area(pts):
    s = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def build_geo(path):
    rings = collections.OrderedDict()
    names = {}
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        rings.setdefault((r["iso3"], r["polygon_group"]), []).append((float(r["longitude"]), float(r["latitude"])))
        names[r["iso3"]] = r["country_name"]
    by = collections.defaultdict(list)
    for (iso, _), pts in rings.items():
        by[iso].append(pts)
    geo = {}
    for iso, rs in by.items():
        rs.sort(key=area, reverse=True)
        big = area(rs[0])
        out, main = [], None
        for i, pts in enumerate(rs):
            a = area(pts)
            if i > 0 and a < MIN_AREA:
                continue
            s = dp(pts, TOL if a > 0.05 else TOL / 4)
            if len(s) < 4:
                s = pts
            out.append([round(v, 2) for p in s for v in p])
            if a >= 0.1 * big:
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                bb = [min(xs), min(ys), max(xs), max(ys)]
                main = bb if main is None else [min(main[0], bb[0]), min(main[1], bb[1]), max(main[2], bb[2]), max(main[3], bb[3])]
        geo[iso] = {"n": names[iso], "m": [round(v, 2) for v in main], "r": out}
    return geo


def val(r, k):
    v = r[k].strip()
    return v if v else None


def event_record(r, N, RX):
    key, date_text = bc.when(r)
    rec = {
        "id": r["ID"], "country": r["Country"], "iso": ISO_FALLBACK.get(r["ISO3"], r["ISO3"]),
        "sort": key, "date": date_text, "year": int(key[:4]),
        "op": val(r, "Operation"), "inc": r["Inclusion"],
        "exec": r["Execution"], "execPlain": bc.EXEC_PLAIN.get(r["Execution"], r["Execution"]),
        "flags": [lab for col, lab in bc.FLAGS if r[col] == "1"],
        "total": val(r, "Total evacuated"), "totalQ": val(r, "Total qualifier"),
        "us": val(r, "Americans evacuated"), "mil": val(r, "Evacuated by US military transport"),
        "estLow": val(r, "Est. total evacuated (low)"), "estBest": val(r, "Est. total evacuated (best)"),
        "estHigh": val(r, "Est. total evacuated (high)"),
        "troops": val(r, "Peak US troops"), "ships": val(r, "Peak US ships"), "aircraft": val(r, "Peak US aircraft"),
        "deaths": val(r, "US military deaths"), "injuries": val(r, "US military injuries"),
        "firedUpon": val(r, "US fired upon"), "firedShots": val(r, "US fired shots"),
        "staging": val(r, "Staging country"), "haven": val(r, "Safe haven"),
        "deathsQ": val(r, "Deaths qualifier"), "injuriesQ": val(r, "Injuries qualifier"),
        "firedUponQ": val(r, "Fired upon qualifier"), "firedShotsQ": val(r, "Fired shots qualifier"),
    }
    if r["ID"] in MARKERS:
        rec["marker"] = list(MARKERS[r["ID"]])
    if r["Inclusion"] == "Included":
        rec["parts"] = N[r["ID"]]
    elif r["Inclusion"] == "Review":
        rec["text"] = RX["review"][r["ID"]]
    else:
        rec["text"] = RX["excluded"][r["ID"]]
    return rec


def main():
    poly = sys.argv[1]
    os.makedirs(WEB, exist_ok=True)
    events = list(csv.DictReader(open(bc.EVENTS, encoding="utf-8-sig")))
    N = json.load(open(os.path.join(HERE, "narratives.json"), encoding="utf-8"))
    RX = json.load(open(os.path.join(HERE, "review_excluded.json"), encoding="utf-8"))
    recs = sorted((event_record(r, N, RX) for r in events), key=lambda e: (e["sort"], e["id"]))
    geo = build_geo(poly)
    missing = sorted({e["iso"] for e in recs} - set(geo))
    if missing:
        sys.exit("No outline for: " + ", ".join(missing))
    out = {"build": bc.BUILD, "date": bc.DOC_DATE, "events": recs}
    json.dump(out, open(os.path.join(WEB, "events.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(geo, open(os.path.join(WEB, "geo.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    c = collections.Counter(e["inc"] for e in recs)
    print(dict(c), "countries", len(geo),
          "events.json", os.path.getsize(os.path.join(WEB, "events.json")),
          "geo.json", os.path.getsize(os.path.join(WEB, "geo.json")))
    print("values seen:", {k: sorted({e[k] for e in recs if e[k]})[:8] for k in ("firedUpon", "firedShots", "totalQ")})


if __name__ == "__main__":
    main()
