"""Read the Natural Earth 1:10m country shapefile (geo_src/ne_10m) without third-party libraries.

rings() returns {ADM0_A3 code: [ring, ...]}, each ring a list of (lon, lat). Used only for the zoomed
route maps; the locator maps keep the 1:50m outlines.
Source: naturalearthdata.com, ne_10m_admin_0_countries (public domain).
"""
import os, struct

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "geo_src", "ne_10m", "ne_10m_admin_0_countries")


def _dbf_column(path, name):
    with open(path, "rb") as f:
        head = f.read(32)
        nrec, hlen, rlen = struct.unpack("<IHH", head[4:12])
        fields, off = [], 1
        while True:
            d = f.read(32)
            if d[0] == 0x0D:
                break
            fname = d[:11].split(b"\x00")[0].decode("ascii")
            flen = d[16]
            fields.append((fname, off, flen)); off += flen
        f.seek(hlen)
        _, o, l = next(x for x in fields if x[0] == name)
        out = []
        for _ in range(nrec):
            rec = f.read(rlen)
            out.append(rec[o:o + l].decode("utf-8", "replace").strip())
        return out


def rings():
    if not os.path.exists(BASE + ".shp"):
        return {}
    codes = _dbf_column(BASE + ".dbf", "ADM0_A3")
    out = {}
    with open(BASE + ".shp", "rb") as f:
        f.seek(100)
        i = 0
        while True:
            h = f.read(8)
            if len(h) < 8:
                break
            clen = struct.unpack(">i", h[4:8])[0] * 2
            rec = f.read(clen)
            stype = struct.unpack("<i", rec[:4])[0]
            if stype in (5, 15, 25):
                nparts, npts = struct.unpack("<ii", rec[36:44])
                parts = list(struct.unpack("<%di" % nparts, rec[44:44 + 4 * nparts])) + [npts]
                base = 44 + 4 * nparts
                pts = struct.unpack("<%dd" % (2 * npts), rec[base:base + 16 * npts])
                for a, b in zip(parts, parts[1:]):
                    out.setdefault(codes[i], []).append([(pts[2 * k], pts[2 * k + 1]) for k in range(a, b)])
            i += 1
    return out


if __name__ == "__main__":
    r = rings()
    print(len(r), "countries;", sum(len(v) for v in r.values()), "rings;", sum(len(x) for v in r.values() for x in v), "points")
    for c in ("GRD", "VNM", "LBN", "LBY"):
        print(c, len(r.get(c, [])), sum(len(x) for x in r.get(c, [])))
