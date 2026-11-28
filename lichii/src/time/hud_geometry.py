"""Timekeeper HUD geometry: clock text, number plate, sun and crescent.

All values are PlayerStatus_00 design units (3840 x 2160) relative to the
clock group, which follows the native left-hand anchor N_ScaleL_00 at
(-1920, +1078), or (-2578, +1078) with Edge-to-Edge active.

The clock sits above the Always-On Rupee Counter when installed, or shifts down
110 units to the counter position when installed alone. It uses the
same plate at the same size. Its icon sits over the Rupee gem and its time
starts where the Rupee digits start. Measured on the 3440 x 1440 Edge-to-Edge
setup: Rupee plate tip x 108 px, centre y 1338.5 px, gem centre x 158 px.
(Below the counter, 69 px remain to the screen edge, too little for the
68 px plate.)

Sun and crescent are unions of untextured, rotated rectangles that use the
native P_PageIcon material. Panes rotate about their centre. The rotation is
stored in radians at pane offset +0x18, as native layouts do.

Sun:  a regular octagon disc built from four bars whose corners sit on the
      disc's circumcircle, plus eight rays. The cardinal rays are longer.
Moon: a crescent (an outer disc minus an offset inner disc) built from two
      families of bars that each lie wholly inside the true crescent, so no
      stray pixels appear. Bars whose outer edges are chords of the outer
      circle trace the rim, and bars laid tangent to the inner circle trace
      the concave edge. Checked at true on-screen size (1 unit = 2/3 px at
      1440p) against a rasterized ideal crescent.

Run with --preview PATH to write a supersampled PNG of both icons.
"""

import argparse
import math
import struct
import zlib

CLOCK_Y = -1896.0                   # 8 px above the Rupee plate (screen y 1265.5)

# Text pane: centre x, y, box width, height, font size.
CLOCK_TEXT = (385.0, CLOCK_Y, 360.0, 90.0, 62.0)

# Number plate (PaNumDisplay_00 P_NumBase_00 / P_NumBaseLine_00 materials) at
# the Rupee counter's size: native 760 x 120 at its 0.85 scale. The native
# pane flags anchor the plate at its left edge, so x is the left tip.
PLATE = (160.0, CLOCK_Y, 646.0, 102.0)

CX, CY = 235.0, CLOCK_Y             # icon centre, over the Rupee gem

SUN_RADIUS = 12.0                   # octagon circumradius
RAY_START = 15.5
RAYS = ((26.0, 4.5), (23.0, 4.0))   # (outer radius, thickness): cardinal, diagonal

MOON_R = 19.0
MOON_INNER = (7.5, 5.5, 16.0)       # inner disc centre offset x, y and radius
MOON_RIM_BARS = 10
MOON_INNER_BARS = 10
MIN_HORN = 0.8                      # thinnest rim bar at the horn tips
HORN_CUT = 1.2                      # band thickness where each horn ends
TANGENT_MARGIN = 0.15               # keeps tangent bars just inside both circles


def sun():
    panes = []
    half = math.pi / 8              # four bars give corners every 45 degrees
    for k in range(4):
        panes.append((CX, CY, 2 * SUN_RADIUS * math.cos(half),
                      2 * SUN_RADIUS * math.sin(half), k * math.pi / 4))
    for k in range(8):
        a = k * math.pi / 4
        outer, thick = RAYS[k % 2]
        mid = (RAY_START + outer) / 2
        panes.append((CX + mid * math.cos(a), CY + mid * math.sin(a),
                      outer - RAY_START, thick, a))
    return panes


def band(theta):
    """Thickness of the crescent along a ray from the outer centre."""
    ox, oy, r = MOON_INNER
    dx, dy = math.cos(theta), math.sin(theta)
    b = ox * dx + oy * dy
    far = b + math.sqrt(b * b - (ox * ox + oy * oy - r * r))  # outer centre is inside the inner disc
    return max(MOON_R - far, 0.0)


def rim_bars():
    """Bars whose outer edges are chords of the outer circle (the convex rim)."""
    samples = [i * 2 * math.pi / 7200 for i in range(7200)]
    lit = [band(t) > HORN_CUT for t in samples]
    start = next(i for i in range(7200) if lit[i] and not lit[i - 1])
    end = next(i for i in range(start, start + 7200) if not lit[i % 7200])
    first = samples[start]
    span = (end - start) * 2 * math.pi / 7200
    # Cosine spacing puts shorter bars at the horns, where the band narrows fastest.
    edges = [first + span * (1 - math.cos(math.pi * k / MOON_RIM_BARS)) / 2
             for k in range(MOON_RIM_BARS + 1)]
    ox, oy, r = MOON_INNER
    panes = []
    for i in range(MOON_RIM_BARS):
        a0, a1 = edges[i], edges[i + 1]
        p0 = (MOON_R * math.cos(a0), MOON_R * math.sin(a0))
        p1 = (MOON_R * math.cos(a1), MOON_R * math.sin(a1))
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ux, uy = (p1[0] - p0[0]) / length, (p1[1] - p0[1]) / length
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        nx, ny = uy, -ux
        if nx * mx + ny * my > 0:                     # point the normal inward
            nx, ny = -nx, -ny
        # Deepest depth that keeps the bar's inner edge outside the inner disc.
        depth = math.inf
        for k in range(21):
            f = -0.5 + k / 20
            bx, by = mx + ux * length * f - ox, my + uy * length * f - oy
            b = bx * nx + by * ny
            c = bx * bx + by * by - r * r
            disc = b * b - c
            depth = min(depth, -b - math.sqrt(disc) if disc > 0 and c > 0 else 0.0)
        depth = max(depth, MIN_HORN)
        panes.append((CX + mx + nx * depth / 2, CY + my + ny * depth / 2,
                      length + 0.5, depth, math.atan2(uy, ux)))
    return panes


def inner_bars():
    """Bars tangent to the inner circle, each wholly inside the outer disc (the concave edge)."""
    ox, oy, r = MOON_INNER
    m = MOON_INNER_BARS
    angles = [i * 2 * math.pi / 3600 for i in range(3600)]
    ok = [math.hypot(ox + r * math.cos(a), oy + r * math.sin(a)) < MOON_R - 0.8 for a in angles]
    start = next(i for i in range(3600) if ok[i] and not ok[i - 1])
    end = next(i for i in range(start, start + 3600) if not ok[i % 3600])
    first, span = angles[start], (end - start) * 2 * math.pi / 3600
    panes = []
    for k in range(m):
        phi = first + span * (k + 0.5) / m
        nx, ny = math.cos(phi), math.sin(phi)
        ux, uy = -ny, nx
        qx = ox + (r + TANGENT_MARGIN) * nx
        qy = oy + (r + TANGENT_MARGIN) * ny
        best = None
        for length in [x * 0.5 for x in range(2, 60)]:
            lo, hi = 0.0, 2 * MOON_R      # deepest bar whose corners stay inside the outer disc
            for _ in range(30):
                depth = (lo + hi) / 2
                corners = [(qx + sx * ux * length / 2 + nx * d, qy + sx * uy * length / 2 + ny * d)
                           for sx in (-1, 1) for d in (0.0, depth)]
                if all(math.hypot(*c) <= MOON_R - TANGENT_MARGIN for c in corners):
                    lo = depth
                else:
                    hi = depth
            if lo > 0.5 and length <= 2.2 * r * span / m + 4 and (best is None or length * lo > best[0] * best[1]):
                best = (length, lo)
        length, depth = best
        panes.append((CX + qx + nx * depth / 2, CY + qy + ny * depth / 2, length, depth, math.atan2(uy, ux)))
    return panes


def moon():
    return rim_bars() + inner_bars()


SUN = sun()
MOON = moon()
PICTURES = SUN + MOON + [(*PLATE, 0.0), (*PLATE, 0.0)]
# Eleven characters each: the native pane-hash call is given a fixed length.
PICTURE_NAMES = [f"P_TkIcon_{i:02d}" for i in range(len(SUN) + len(MOON))] + ["P_TkBase_00", "P_TkBase_01"]


def table():
    """Module rodata table read by hud.s at HUD_TABLE.

    +0x000  clock text: x, y, width, height, font size (5 floats, padded to 0x20)
    +0x020  one x, y, width, height record per picture pane (16 bytes each)
    then    one rotation per picture pane (radians)
    then    one 12-byte NUL-padded pane name per picture pane
    """
    out = struct.pack("<5f", *CLOCK_TEXT).ljust(0x20, b"\0")
    out += b"".join(struct.pack("<4f", x, y, w, h) for x, y, w, h, _ in PICTURES)
    out += b"".join(struct.pack("<f", r) for *_, r in PICTURES)
    out += b"".join(name.encode("ascii").ljust(12, b"\0") for name in PICTURE_NAMES)
    return out


def table_offsets():
    pictures = 0x20
    rotations = pictures + 16 * len(PICTURES)
    names = rotations + 4 * len(PICTURES)
    return pictures, rotations, names


def covered(panes, x, y):
    for sx, sy, sw, sh, sr in panes:
        dx, dy = x - sx, y - sy
        u = dx * math.cos(sr) + dy * math.sin(sr)
        v = -dx * math.sin(sr) + dy * math.cos(sr)
        if abs(u) <= sw / 2 and abs(v) <= sh / 2:
            return True
    return False


def preview(path, scale=8, samples=3):
    """Rasterize the sun (left) and crescent (right), 70 design units each."""
    size = 70
    w, h = 2 * size * scale, size * scale
    bg, fg = (22, 17, 13), (255, 252, 198)
    rows = []
    for py in range(h):
        row = bytearray(b"\0")
        for px in range(w):
            which, local = divmod(px, size * scale)
            hits = 0
            for sy in range(samples):
                for sx in range(samples):
                    lx = (local + (sx + 0.5) / samples) / scale - size / 2
                    ly = size / 2 - (py + (sy + 0.5) / samples) / scale
                    hits += covered((SUN, MOON)[which], CX + lx, CY + ly)
            k = hits / samples ** 2
            row.extend(round(b + (f - b) * k) for b, f in zip(bg, fg))
        rows.append(bytes(row))

    def chunk(t, c):
        return struct.pack(">I", len(c)) + t + c + struct.pack(">I", zlib.crc32(t + c) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", required=True)
    preview(parser.parse_args().preview)
