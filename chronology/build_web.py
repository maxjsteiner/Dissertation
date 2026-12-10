"""Write the data files for the web version of the chronology (web/events.json, web/geo.json).

Inputs (read-only): the event table named in build_chronology.py, narratives.json,
review_excluded.json, and the country outlines given as the first argument
(world_country_polygons.csv from the R project).
Sea legs are routed through water by sea_route.py, using the 1:10m outlines in geo_src.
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
    RAW.update(by)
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


def load_routes():
    """routes.json (serials per event) and gazetteer.json (place -> lat/lon); both optional."""
    rp, gp = os.path.join(HERE, "routes.json"), os.path.join(HERE, "gazetteer.json")
    if not (os.path.exists(rp) and os.path.exists(gp)):
        return {}, {}
    return json.load(open(rp, encoding="utf-8")), json.load(open(gp, encoding="utf-8"))


def route_links(eid, R, G):
    """Group an event's serials into one link per (mode, POE, POD), carrying the serial numbers."""
    ev = R.get(eid)
    if not ev or ev.get("held"):
        return None, None
    def pt(p):
        if not p or not p.get("place"):
            return None
        g = G[p["place"]]
        return {"name": p["place"], "role": p.get("role", ""), "lat": g["lat"], "lon": g["lon"],
                "src": p.get("basis") == "sourced"}
    links = {}
    for s in ev["serials"]:
        a, b = pt(s["poe"]), pt(s.get("pod"))
        if a is None:
            continue
        key = (s["mode"], a["name"], b["name"] if b else "")
        if key not in links:
            links[key] = {"mode": s["mode"], "a": a, "b": b, "n": [], "what": []}
        L = links[key]
        L["n"].append(s["n"])
        L["a"]["src"] = L["a"]["src"] and a["src"]
        if b and L["b"]:
            L["b"]["src"] = L["b"]["src"] and b["src"]
        if s.get("what"):
            L["what"].append(s["what"])
    out = []
    for L in links.values():
        L["n"].sort()
        L["what"] = "; ".join(L["what"])
        out.append(L)
    out.sort(key=lambda L: L["n"][0])
    for L in out:       # sea legs follow the water from port to port
        if L["mode"] == "sea" and L["b"] and SEA_RINGS:
            k = (L["a"]["lon"], L["a"]["lat"], L["b"]["lon"], L["b"]["lat"])
            if k not in _SEA:
                _SEA[k] = sea_route.path(SEA_RINGS, k[:2], k[2:])
            if _SEA[k]:
                L["path"] = _SEA[k]
    return out, (ev.get("note") or None)


import ne10, sea_route
SEA_RINGS = [r for v in ne10.rings().values() for r in v]   # 1:10m outlines, the land mask for sea legs
_SEA = {}
ROUTES, GAZ = load_routes()
CONCERNS = json.load(open(os.path.join(HERE, "concerns.json"), encoding="utf-8")) if os.path.exists(os.path.join(HERE, "concerns.json")) else {}
EVQ = {}            # evidence id -> source id, for the hover text


def load_titles():
    """evidence id -> source title, so the page can name the source without quoting it."""
    src = {r["source_id"]: (r.get("title") or r["source_id"]) for r in
           csv.DictReader(open(os.path.join(os.path.dirname(bc.EVENTS), "sources.csv"), encoding="utf-8-sig"))}
    return {r["evidence_id"]: src.get(r["source_id"], r["source_id"]) for r in
            csv.DictReader(open(os.path.join(os.path.dirname(bc.EVENTS), "evidence.csv"), encoding="utf-8-sig"))}


def items(eid, kind):
    if not EVQ:
        EVQ.update(load_titles())
    out = []
    for i in CONCERNS.get(eid, {}).get(kind, []):
        titles = []
        for e in i.get("evidence", []):
            t = EVQ.get(e)
            if t and t not in titles: titles.append(t)
        out.append({"t": i["text"], "who": i.get("who", ""), "src": "; ".join(titles)})
    return out
RAW = {}            # iso -> full-resolution rings, filled by build_geo
import ne10
_ALIAS = {"PSX": "PSE", "SDS": "SSD", "SAH": "ESH", "ALD": "ALA"}   # 1:10m codes -> the codes used here
FINE = {}           # iso -> 1:10m rings (Natural Earth), used for the zoomed route maps when present
for _k, _v in ne10.rings().items():
    FINE.setdefault(_ALIAS.get(_k, _k), []).extend(_v)


def clip_ring(pts, x0, y0, x1, y1):
    """Sutherland-Hodgman clip of a ring to a box."""
    def cut(ps, inside, cross):
        out = []
        for a, b in zip(ps, ps[1:] + ps[:1]):
            ia, ib = inside(a), inside(b)
            if ia and ib: out.append(b)
            elif ia and not ib: out.append(cross(a, b))
            elif not ia and ib: out.append(cross(a, b)); out.append(b)
        return out
    def xc(x):
        return lambda a, b: (x, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))
    def yc(y):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]), y)
    for inside, cross in ((lambda p: p[0] >= x0, xc(x0)), (lambda p: p[0] <= x1, xc(x1)),
                          (lambda p: p[1] >= y0, yc(y0)), (lambda p: p[1] <= y1, yc(y1))):
        if not pts: break
        pts = cut(pts, inside, cross)
    return pts


def detail(links):
    """Fine outlines around a tight cluster of route points, for maps that zoom in on local routes.
    Returns {"box": [x0,y0,x1,y1], "r": {iso: [flat rings]}} or None when the cluster is not tight."""
    pts = [(p["lon"], p["lat"]) for L in links for p in (L["a"], L["b"]) if p]
    poes = [(L["a"]["lon"], L["a"]["lat"]) for L in links]
    cx = sum(p[0] for p in poes) / len(poes); cy = sum(p[1] for p in poes) / len(poes)
    near = [p for p in pts if abs(p[0] - cx) < 3 and abs(p[1] - cy) < 3]
    if len(near) < 2:
        return None
    x0 = min(p[0] for p in near) - 4.5; x1 = max(p[0] for p in near) + 4.5
    y0 = min(p[1] for p in near) - 4.5; y1 = max(p[1] for p in near) + 4.5
    span = max(x1 - x0, y1 - y0) - 9          # extent of the clustered points themselves
    tol = min(0.006, max(0.0006, (span + 0.4) / 500)) if FINE else 0.004   # under a pixel at the zoomed map's width
    out = {}
    for iso, rs in (FINE or RAW).items():
        keep = []
        for ring in rs:
            xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
            if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
                continue
            if FINE and (max(xs) - min(xs)) < 2 * tol and (max(ys) - min(ys)) < 2 * tol:
                continue        # islet smaller than a pixel
            c = clip_ring(list(ring), x0, y0, x1, y1)
            if len(c) < 3: continue
            sm = dp(c, tol)
            if len(sm) < 4: sm = c
            keep.append([round(v, 3) for q in sm for v in q])
        if keep: out[iso] = keep
    return {"box": [round(v, 2) for v in (x0, y0, x1, y1)], "r": out}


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
        rec["concerns"] = items(r["ID"], "concerns")
        rec["complications"] = items(r["ID"], "complications")
        links, note = route_links(r["ID"], ROUTES, GAZ)
        if links:
            rec["routes"] = links
            d = detail(links)
            if d:
                rec["hi"] = d
            if note:
                rec["routeNote"] = note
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
    geo = build_geo(poly)
    recs = sorted((event_record(r, N, RX) for r in events), key=lambda e: (e["sort"], e["id"]))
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
