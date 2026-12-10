"""Water paths for the sea legs on the route maps.

path(rings, a, b) returns a list of [lon, lat] points from a to b that stays in water:
a land mask is rasterised from the country outlines, the shortest water path between
the two ports is found on that grid (A*), and the path is then straightened wherever
a straight line stays in water.

Limits: a port inland or on a river is joined to the nearest open water by a straight
line, because rivers are not in the outlines. The Suez and Panama canals and the
Turkish straits are opened by hand (CANALS). Longitudes in the result are continuous
from a, so they can pass 180.
"""
import heapq, math

CANALS = [  # polylines (lon, lat) opened as water in the world grid
    [(32.56, 29.6), (32.56, 29.95), (32.35, 30.6), (32.31, 31.3), (32.31, 31.6)],        # Suez
    [(-79.55, 8.7), (-79.6, 8.95), (-79.9, 9.25), (-79.92, 9.6)],                        # Panama
    [(25.9, 40.0), (26.4, 40.2), (26.7, 40.4), (27.5, 40.7), (28.9, 40.95), (29.05, 41.1), (29.15, 41.4)],  # Turkish straits
]


class Mask:
    """Land mask over a lon/lat box; cell (c, r) is land when its centre is inside an outline."""

    def __init__(self, rings, x0, y0, x1, y1, cell, wrap=False):
        self.x0, self.y0, self.cell, self.wrap = x0, y0, cell, wrap
        self.nx = int(round((x1 - x0) / cell)); self.ny = int(round((y1 - y0) / cell))
        self.land = [bytearray(self.nx) for _ in range(self.ny)]
        for ring in rings:
            xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
            if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
                continue
            self._fill(ring)

    def _fill(self, ring):
        x0, y0, cell, ny, nx = self.x0, self.y0, self.cell, self.ny, self.nx
        rows = {}
        n = len(ring)
        for i in range(n):
            ax, ay = ring[i]; bx, by = ring[(i + 1) % n]
            if ay == by:
                continue
            if ay > by:
                ax, ay, bx, by = bx, by, ax, ay
            r0 = max(0, int(math.ceil((ay - y0) / cell - 0.5)))
            r1 = min(ny - 1, int(math.ceil((by - y0) / cell - 0.5)) - 1)
            for r in range(r0, r1 + 1):
                yc = y0 + (r + 0.5) * cell
                rows.setdefault(r, []).append(ax + (bx - ax) * (yc - ay) / (by - ay))
        for r, xsr in rows.items():
            xsr.sort()
            row = self.land[r]
            for j in range(0, len(xsr) - 1, 2):
                c0 = max(0, int(math.ceil((xsr[j] - x0) / cell - 0.5)))
                c1 = min(nx - 1, int(math.ceil((xsr[j + 1] - x0) / cell - 0.5)) - 1)
                if c1 >= c0:
                    row[c0:c1 + 1] = b"\x01" * (c1 - c0 + 1)

    def open(self, line):
        for (ax, ay), (bx, by) in zip(line, line[1:]):
            k = int(max(abs(bx - ax), abs(by - ay)) / self.cell * 3) + 1
            for i in range(k + 1):
                c, r = self.cr(ax + (bx - ax) * i / k, ay + (by - ay) * i / k)
                if 0 <= r < self.ny and 0 <= c < self.nx:
                    self.land[r][c] = 0

    def cr(self, lon, lat):
        return int(math.floor((lon - self.x0) / self.cell)), int(math.floor((lat - self.y0) / self.cell))

    def ll(self, c, r):
        return self.x0 + (c + 0.5) * self.cell, self.y0 + (r + 0.5) * self.cell

    def water(self, c, r):
        if r < 0 or r >= self.ny:
            return False
        if self.wrap:
            c %= self.nx
        elif c < 0 or c >= self.nx:
            return False
        return not self.land[r][c]

    def nearest_water(self, c, r, limit=400):
        if self.water(c, r):
            return c, r
        best, bd = None, 1e18
        k = math.cos(math.radians(self.ll(c, r)[1]))
        for d in range(1, limit):
            if best is not None and (d - 1) * min(1.0, k) > math.sqrt(bd):
                break
            for dc in range(-d, d + 1):
                for dr in ((-d, d) if abs(dc) != d else range(-d, d + 1)):
                    if self.water(c + dc, r + dr):
                        dist = (dc * k) ** 2 + dr ** 2
                        if dist < bd:
                            best, bd = (c + dc, r + dr), dist
        return best

    def clear(self, a, b):
        """True when the straight line between two cells crosses water cells only."""
        (c0, r0), (c1, r1) = a, b
        k = int(max(abs(c1 - c0), abs(r1 - r0)) * 3) + 1
        for i in range(k + 1):
            c = c0 + (c1 - c0) * i / k; r = r0 + (r1 - r0) * i / k
            if not self.water(int(math.floor(c + 0.5)), int(math.floor(r + 0.5))):
                return False
        return True

    def astar(self, s, g):
        gl = self.ll(*g)
        def h(c, r):
            lon, lat = self.ll(c, r)
            dl = abs(lon - gl[0])
            if self.wrap:
                dl %= 360
                if dl > 180: dl = 360 - dl
            p1, p2 = math.radians(lat), math.radians(gl[1])
            x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(dl) / 2) ** 2
            return math.degrees(2 * math.asin(min(1.0, math.sqrt(x)))) / self.cell
        gm = (g[0] % self.nx, g[1]) if self.wrap else g
        dist = {s: 0.0}; prev = {}
        pq = [(h(*s), 0.0, s)]
        done = set()
        while pq:
            _, d, u = heapq.heappop(pq)
            if u in done:
                continue
            done.add(u)
            um = (u[0] % self.nx, u[1]) if self.wrap else u
            if um == gm:
                out = [u]
                while out[-1] in prev:
                    out.append(prev[out[-1]])
                return out[::-1]
            k = math.cos(math.radians(self.ll(*u)[1]))
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    if not (dc or dr):
                        continue
                    v = (u[0] + dc, u[1] + dr)
                    if not self.water(*v):
                        continue
                    if dc and dr and not (self.water(u[0] + dc, u[1]) and self.water(u[0], u[1] + dr)):
                        continue        # no cutting across a land corner
                    nd = d + math.hypot(dc * k, dr)
                    if nd < dist.get(v, 1e18):
                        dist[v] = nd; prev[v] = u
                        heapq.heappush(pq, (nd + h(*v), nd, v))
        return None


_WORLD = {}


def _world(rings):
    if "m" not in _WORLD:
        m = Mask(rings, -180.0, -90.0, 180.0, 90.0, 0.25, wrap=True)
        for line in CANALS:
            m.open(line)
        _WORLD["m"] = m
    return _WORLD["m"]


def path(rings, a, b):
    """Water path from a to b, both (lon, lat). Returns [[lon, lat], ...] including a and b, or None."""
    dl = (b[0] - a[0] + 540) % 360 - 180
    span = max(abs(dl), abs(b[1] - a[1]))
    if span < 0.02:
        return None
    bx = a[0] + dl
    tries = []
    if span < 6:
        tries = [(max(1.5 * span, 0.6), min(0.1, max(0.004, span / 70))), (max(4 * span, 3.0), min(0.1, max(0.01, span / 40)))]
    m = cells = None
    for pad, cell in tries:
        m = Mask(rings, min(a[0], bx) - pad, min(a[1], b[1]) - pad, max(a[0], bx) + pad, max(a[1], b[1]) + pad, cell)
        s = m.nearest_water(*m.cr(*a)); g = m.nearest_water(*m.cr(bx, b[1]))
        cells = m.astar(s, g) if s and g else None
        if cells:
            break
    if not cells:
        m = _world(rings)
        s = m.nearest_water(*m.cr(*a)); g = m.nearest_water(*m.cr(*b))
        cells = m.astar(s, g) if s and g else None
    if not cells:
        return None
    keep = [cells[0]]; i = 0
    while i < len(cells) - 1:
        j = len(cells) - 1
        while j > i + 1 and not m.clear(cells[i], cells[j]):
            j -= 1
        keep.append(cells[j]); i = j
    pts = [list(a)] + [list(m.ll(*c)) for c in keep]
    end = [pts[0][0] + ((b[0] - pts[0][0] + 540) % 360 - 180), b[1]]
    last = pts[-1][0]
    end[0] += 360 * round((last - end[0]) / 360)
    pts.append(end)
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) > 1e-9 or abs(p[1] - out[-1][1]) > 1e-9:
            out.append(p)
    nd = 3 if span < 6 else 2
    return [[round(p[0], nd), round(p[1], nd)] for p in out]
