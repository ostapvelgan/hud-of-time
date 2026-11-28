"""Hyrule Armory button-prompt textures: original artwork, Switch 2 ("Ounc") BNTX, zstd.

The game loads icon pictures by name from romfs `UI/Tex/Icon/<name>.bntx.zs`, with a shadow
companion in `UI/Tex/IconSh/<name>_Sh.bntx.zs`, through the same picture-replacer request that
already draws the equipment icons (0xA73920). Files are zstd frames using the game's dictionary 1
(`zs.zsdic` from `Pack/ZsDic.pack.zs`, read from the user's own dump at build time).

Everything here is generated: the prompt art is drawn from simple shapes in the style of the
native glyphs (white disc or rounded plate, dark symbol); nothing is copied from the game or any
other mod. The container layout is the standard BNTX layout used by the game's own textures
(`.hud-analysis/UI!Layout2Archive!Common...bntx.zs`: platform "Ounc", BRTI constant 0x100C9,
block-linear tiling). `tests/test_armory_textures.py` checks the writer and the tiling.

Block-linear tiling on this platform, verified by decoding the game's own BC4 textures
`KeyTexFontY_00` and `HeartFrame_01` cleanly: 512-byte GOBs of 64 bytes x 8 rows, stacked
2^blh GOBs high; inside a GOB the address bits are x0-x3, y0, y1, x4, y2, x5 (low to high).
"""

from pathlib import Path
from struct import pack, pack_into

from PIL import Image, ImageDraw

FORMAT_RGBA8_SRGB = 0x0B06          # nn::gfx R8_G8_B8_A8 / UnormSrgb
FORMAT_ASTC4x4_SRGB = 0x2D06
BRTI_CONSTANT = 0x000100C9           # identical in all 878 game UI textures
SIZE = 64
INK = (0x2C, 0x30, 0x3A, 255)        # dark symbol
PLATE = (0xF6, 0xF6, 0xF6, 255)      # white disc / plate


# ---- tiling ------------------------------------------------------------------------------
def block_height_log2(rows):
    """nn::gfx's choice for a 2D texture: GOB rows needed, rounded up to a power of two, <= 16."""
    gobs = (rows + 7) // 8
    log2 = 0
    while (1 << log2) < gobs and log2 < 4:
        log2 += 1
    return log2


def gob_offset(x, y, width_bytes, blh):
    """Byte offset of byte column x, row y in a block-linear surface."""
    bh = 1 << blh
    gobs_x = (width_bytes + 63) // 64
    base = (y // (8 * bh)) * gobs_x * bh * 512 + (x // 64) * bh * 512 + ((y % (8 * bh)) // 8) * 512
    inner = ((x & 15) | ((y & 1) << 4) | (((y >> 1) & 1) << 5) | (((x >> 4) & 1) << 6)
             | (((y >> 2) & 1) << 7) | (((x >> 5) & 1) << 8))
    return base + inner


def tiled_size(width_bytes, rows, blh):
    bh = 1 << blh
    return ((width_bytes + 63) // 64) * 512 * bh * ((rows + 8 * bh - 1) // (8 * bh))


def swizzle(linear, width, height, bpp):
    """Linear rows of `bpp`-byte elements -> block-linear bytes."""
    blh = block_height_log2(height)
    out = bytearray(tiled_size(width * bpp, height, blh))
    for y in range(height):
        row = linear[y * width * bpp:(y + 1) * width * bpp]
        for xb in range(0, width * bpp, 16):
            o = gob_offset(xb, y, width * bpp, blh)
            out[o:o + 16] = row[xb:xb + 16].ljust(16, b"\0")
    return bytes(out), blh


def deswizzle(tiled, width, height, bpp, blh):
    out = bytearray(width * height * bpp)
    for y in range(height):
        for xb in range(0, width * bpp, 16):
            o = gob_offset(xb, y, width * bpp, blh)
            n = min(16, width * bpp - xb)
            out[y * width * bpp + xb:y * width * bpp + xb + n] = tiled[o:o + n]
    return bytes(out)


# ---- BNTX container ----------------------------------------------------------------------
def dict_ref_bit(raw):
    """Reference bit of a one-key ResDic: a lookup reaches the key only if the key's bit at this
    index is 1. Published descriptions differ on whether bits count from the first or the last
    character, so take the first index that is 1 both ways (the reference files use 0 and 3)."""
    for n in range(len(raw) * 8):
        if (raw[n >> 3] >> (n & 7)) & 1 and (raw[len(raw) - 1 - (n >> 3)] >> (n & 7)) & 1:
            return n
    raise ValueError(raw)


def bntx(name, width, height, data, fmt=FORMAT_RGBA8_SRGB, blh=0):
    """One-texture Switch 2 BNTX with already-tiled `data` (layout of the game's own files).
    The string table holds the empty key and `name`; everything after it moves with its length."""
    raw = name.encode("ascii")
    dic = (0x1BA + len(raw) + 1 + 7) & ~7          # _DIC follows the 8-aligned strings
    brti = dic + 0x28
    tex, view, mips = brti + 0xA0, brti + 0x1A0, brti + 0x2A0
    data_size = len(data)
    data_at = 0x1000
    assert mips + 8 <= 0xFF0
    rlt_at = data_at + data_size
    f = bytearray(rlt_at + 0x68)
    # file header
    pack_into("<4sIBBH2sBB", f, 0, b"BNTX", 0, 1, 1, 4, bytes((0xFF, 0xFE)), 12, 0x40)
    pack_into("<IHHII", f, 0x10, 0x1BA, 0, 0x1A0, rlt_at, len(f))
    # texture container and its texture-info array
    pack_into("<4sIQQQQ", f, 0x20, b"Ounc", 1, 0x198, 0xFF0, dic, 0x58)
    pack_into("<Q", f, 0x198, brti)
    # string table (its block spans the dictionary): empty key at 0x1B4, then the name
    pack_into("<4sIII", f, 0x1A0, b"_STR", brti - 0x1A0, brti - 0x1A0, 0)
    pack_into("<II", f, 0x1B0, 1, 0)
    pack_into("<H", f, 0x1B8, len(raw))
    f[0x1BA:0x1BA + len(raw)] = raw
    # dictionary: root + one entry (reference bit 0)
    pack_into("<4sI", f, dic, b"_DIC", 1)
    pack_into("<iHHQ", f, dic + 8, -1, 1, 0, 0x1B4)
    pack_into("<iHHQ", f, dic + 0x18, dict_ref_bit(raw), 0, 1, 0x1B8)
    # BRTI
    pack_into("<4sIII", f, brti, b"BRTI", 0xFF0 - brti, 0xFF0 - brti, 0)
    pack_into("<BBHHHI", f, brti + 0x10, 9, 2, 0, 0, 1, 1)
    pack_into("<IIIIIIII", f, brti + 0x1C, fmt, 0x21, width, height, 1, 1, blh, BRTI_CONSTANT)
    pack_into("<II4sI", f, brti + 0x50, data_size, 0x200, bytes([2, 3, 4, 5]), 1)
    pack_into("<QQQQQQ", f, brti + 0x60, 0x1B8, 0x20, mips, 0, tex, view)
    pack_into("<Q", f, mips, data_at)                      # mip 0
    # texture data block
    pack_into("<4sIQ", f, 0xFF0, b"BRTD", 0, data_size + 0x10)
    f[data_at:rlt_at] = data
    # relocation table: header-side pointers, then the data-side pointers. Each entry is
    # (offset, structures, pointers per structure, 8-byte words skipped between structures).
    def skip(first, nptr, second):
        return (second - first) // 8 - nptr
    entries = ((0x28, 2, 1, skip(0x28, 1, 0x198)),            # texture-info array, BRTI pointer
               (0x38, 2, 2, skip(0x38, 2, brti + 0x80)),      # dictionary, pool; texture, view
               (dic + 0x10, 2, 1, 1),                         # dictionary keys
               (brti + 0x60, 1, 3, 0),                        # name, container, mip array
               (0x30, 2, 1, skip(0x30, 1, mips)))             # data block, mip 0
    pack_into("<4sIII", f, rlt_at, b"_RLT", rlt_at, 2, 0)
    pack_into("<QIIII", f, rlt_at + 0x10, 0, 0, mips + 8, 0, 4)
    pack_into("<QIIII", f, rlt_at + 0x28, 0, 0xFF0, data_size + 0x10, 4, 1)
    for k, entry in enumerate(entries):
        pack_into("<IHBB", f, rlt_at + 0x40 + k * 8, *entry)
    return bytes(f)


# ---- artwork -----------------------------------------------------------------------------
def _canvas(scale):
    return Image.new("RGBA", (SIZE * scale, SIZE * scale), (0, 0, 0, 0))


def _disc(draw, s, diameter=41):
    c, r = SIZE * s / 2, diameter * s / 2
    draw.ellipse([c - r, c - r, c + r, c + r], fill=PLATE)


def _plate(draw, s, w=53, h=41, radius=9):
    x0, y0 = (SIZE - w) * s / 2, (SIZE - h) * s / 2
    draw.rounded_rectangle([x0, y0, x0 + w * s, y0 + h * s], radius=radius * s, fill=PLATE)


def _strokes(draw, s, lines, width):
    for (x0, y0), (x1, y1) in lines:
        draw.line([(x0 * s, y0 * s), (x1 * s, y1 * s)], fill=INK, width=round(width * s))
        for x, y in ((x0, y0), (x1, y1)):                   # round caps
            r = width * s / 2
            draw.ellipse([x * s - r, y * s - r, x * s + r, y * s + r], fill=INK)


def draw_prompt(kind, scale=8):
    """Original prompt art, 64x64 RGBA. kinds: Y, Square, ZL, L2, L, L1 (shapes only, no fonts)."""
    img = _canvas(scale)
    d = ImageDraw.Draw(img)
    s = scale
    if kind == "Y":
        _disc(d, s)
        _strokes(d, s, [((24.5, 21.5), (32, 31)), ((39.5, 21.5), (32, 31)), ((32, 31), (32, 42.5))], 4.6)
    elif kind == "Square":
        _disc(d, s)
        d.rectangle([24.5 * s, 24.5 * s, 39.5 * s, 39.5 * s], fill=INK)
        d.rectangle([28.5 * s, 28.5 * s, 35.5 * s, 35.5 * s], fill=PLATE)
    elif kind in ("ZL", "L2", "L", "L1"):
        wide = kind in ("ZL", "L2", "L1")
        _plate(d, s, w=53 if wide else 41)
        left = 18.5 if wide else 26.5
        letters = []
        if kind == "ZL":
            letters += [((left, 22.5), (left + 10, 22.5)), ((left + 10, 22.5), (left, 41.5)), ((left, 41.5), (left + 10, 41.5))]
            x = left + 16
        else:
            x = left + (0 if wide else 2)
        letters += [((x, 22.5), (x, 41.5)), ((x, 41.5), (x + 9, 41.5))]          # L
        if kind == "L1":
            letters += [((x + 17, 26), (x + 21, 22.5)), ((x + 21, 22.5), (x + 21, 41.5))]
        _strokes(d, s, letters, 4.2)
        if kind == "L2":                                                        # 2
            n = x + 14
            d.arc([n * s, 22 * s, (n + 10) * s, 33 * s], 180, 0, fill=INK, width=round(4.2 * s))
            _strokes(d, s, [((n + 10, 27.5), (n, 41.5)), ((n, 41.5), (n + 10, 41.5))], 4.2)
    elif kind.endswith("+"):
        _native_plate(d, s, kind[:-1])
    else:
        raise ValueError(kind)
    return img.resize((SIZE, SIZE), Image.LANCZOS)


# v1.3.2 plate style, matched to the stock R2 / ZR plate as measured in game at 3440x1440 (the
# Square disc draws at 0.854 px per texel): plate 36 x 34 px -> 42 x 40 texels with generous
# corners; near-black ink; thin, square-ended strokes; letters ~12.5 px -> 15 texels, sitting a
# little low on the plate. Shapes only - no font or game pixels.
NATIVE_INK = (0x16, 0x14, 0x12, 255)
NATIVE_STROKE = 2.2
NATIVE_PLATE = (255, 255, 255, 255)


def _native_plate(d, s, text):
    x0, y0, w, h = 11, 12, 42, 40
    d.rounded_rectangle([x0 * s, y0 * s, (x0 + w) * s, (y0 + h) * s], radius=10 * s, fill=NATIVE_PLATE)
    top, bottom = 24.5, 40.5                       # letter box
    glyph_w, gap = 10.0, 2.5
    total = len(text) * glyph_w + (len(text) - 1) * gap
    x = 32 - total / 2
    t = NATIVE_STROKE
    half = t / 2

    def bar(xa, ya, xb, yb):                        # square-ended stroke between centrelines
        d.line([(xa * s, ya * s), (xb * s, yb * s)], fill=NATIVE_INK, width=round(t * s))

    for ch in text:
        if ch == "L":
            bar(x + half, top, x + half, bottom)
            bar(x, bottom - half, x + glyph_w - 1, bottom - half)
        elif ch == "Z":
            bar(x, top + half, x + glyph_w, top + half)
            bar(x + glyph_w - 0.6, top + t, x + 0.6, bottom - t)
            bar(x, bottom - half, x + glyph_w, bottom - half)
        elif ch == "1":
            bar(x + glyph_w / 2 + 1, top, x + glyph_w / 2 + 1, bottom)
            bar(x + glyph_w / 2 + 1, top + 0.4, x + 1.5, top + 3.6)
        elif ch == "2":
            r = glyph_w / 2
            d.arc([(x + 0.2) * s, top * s, (x + glyph_w - 0.2) * s, (top + 2 * r - 0.5) * s], 190, 30,
                  fill=NATIVE_INK, width=round(t * s))
            bar(x + glyph_w - 1.4, top + r + 1.2, x + 0.6, bottom - t)
            bar(x, bottom - half, x + glyph_w, bottom - half)
        else:
            raise ValueError(ch)
        x += glyph_w + gap


def rgba_bytes(img):
    """Premultiplied-free straight RGBA, fully transparent texels zeroed (no colour fringes)."""
    out = bytearray(img.convert("RGBA").tobytes())
    for i in range(0, len(out), 4):
        if not out[i + 3]:
            out[i:i + 4] = b"\0\0\0\0"
    return bytes(out)


# v1.4 quick-select marker, after the stock marker above the Item as measured in game (3440x1440,
# in px): four 12 x 11 squares (outer pair dimmer, bottoms 0-2 px above the plate bottom) with
# gaps of 10-11 around a plate. PS5 UI: the font R1 plate, 32 x 19; Nintendo: an "R" trapezoid,
# 23 tall, straight left edge, right edge slanting out 26 -> 31 wide. Ours, at 2 texels per px in a
# 256 x 48 texture centred on the plate centre line: the PS edition draws the font L1 (U+E044);
# the Nintendo edition mirrors the trapezoid (straight right edge) around a thin L.
MARKER_W, MARKER_H = 256, 48
MARKER_DIM = (0xCE, 0xCB, 0xB7, 255)
# v1.4 showed the dim squares at 255 while the stock ones read (203, 202, 180): picture panes get
# about a 1.25x gain on light tones (darks matched). v1.4.1 writes the stock value / 1.25.
MARKER_DIM_V141 = (163, 162, 144, 255)
# v1.4.1 then showed (255, 255, 233) for (163, 162, 144): the gain is ~1.62 (blue 144 -> 233; it
# also explains our 22-level ink reading 35). v1.4.2 writes the stock (204, 203, 185) / 1.62, and
# makes the squares 12 px tall like the stock ones (v1.4.1: 10-11 px).
MARKER_DIM_V142 = (126, 125, 114, 255)
NIN_INK = (0x14, 0x14, 0x14, 255)


def _inset(points, r):
    """Vertices of a convex polygon (clockwise in image coordinates) moved inward by r."""
    n = len(points)
    lines = []
    for i in range(n):
        (x0, y0), (x1, y1) = points[i], points[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        length = (dx * dx + dy * dy) ** 0.5
        nx, ny = -dy / length, dx / length                 # inward normal for clockwise order
        lines.append((x0 + nx * r, y0 + ny * r, dx, dy))
    out = []
    for i in range(n):
        ax, ay, adx, ady = lines[i - 1]
        bx, by, bdx, bdy = lines[i]
        den = adx * bdy - ady * bdx
        t = ((bx - ax) * bdy - (by - ay) * bdx) / den
        out.append((ax + adx * t, ay + ady * t))
    return out


def _polygon_mask(size, points, radius, scale):
    """Convex polygon with every corner rounded to `radius` (Minkowski sum of the inset polygon
    and a disc): fill the inset polygon, stroke its edges 2r wide, and stamp a disc on each vertex."""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    pts = [(x * scale, y * scale) for x, y in points]
    r = radius * scale
    inner = _inset(pts, r) if r else pts
    d.polygon(inner, fill=255)
    if r:
        for i in range(len(inner)):
            d.line([inner[i], inner[(i + 1) % len(inner)]], fill=255, width=round(2 * r))
        for x, y in inner:
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    return m


def _font_plate(codepoint, font_path, height, outline=0):
    """The font glyph as RGBA, `height` px tall, letter cut-outs filled with ink; `outline` px of
    plate-coloured outline thin the letters as in the approved v1.3.3 L2."""
    from PIL import ImageFilter, ImageFont
    size = 400
    for _ in range(3):
        font = ImageFont.truetype(str(font_path), size)
        mask = font.getmask(chr(codepoint))
        glyph = Image.frombytes("L", mask.size, bytes(mask))
        box = glyph.getbbox()
        size = round(size * height / (box[3] - box[1]))
    glyph = glyph.crop(box)
    glyph = glyph.crop((-2 - outline, -2 - outline, glyph.width + 2 + outline, glyph.height + 2 + outline))
    if outline:
        glyph = glyph.filter(ImageFilter.MaxFilter(2 * outline + 1))
    w, h = glyph.size
    outside = Image.new("L", (w + 2, h + 2), 0)
    outside.paste(glyph, (1, 1))
    ImageDraw.floodfill(outside, (0, 0), 255, thresh=127)
    holes = Image.eval(outside.crop((1, 1, w + 1, h + 1)), lambda v: 255 if v < 128 else 0)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", (w, h), FONT_INK), (0, 0), holes)
    out.paste(Image.new("RGBA", (w, h), (255, 255, 255, 255)), (0, 0), glyph)
    return out


def draw_marker(label, style="drawn", font_path=None, scale=8):
    W, H = MARKER_W * scale, MARKER_H * scale
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = scale
    dim, square_top = MARKER_DIM, 21
    if style.endswith("+2"):                              # v1.4.2 colours and square height
        style, dim, square_top = style[:-2], MARKER_DIM_V142, 19
    elif style.endswith("+"):                             # v1.4.1 colours
        style, dim = style[:-1], MARKER_DIM_V141
    for x0, fill in ((4, dim), (48, NATIVE_PLATE), (184, NATIVE_PLATE), (228, dim)):
        d.rectangle([x0 * s, square_top * s, (x0 + 24) * s, 43 * s], fill=fill)
    if style == "font":                                   # the font L1, 38 texels tall
        plate = _font_plate(0xE044, font_path, 38 * s, outline=5)
        img.alpha_composite(plate, ((W - plate.width) // 2, 5 * s + (38 * s - plate.height) // 2))
    elif style == "nin":                                  # mirrored "R" trapezoid, 46 texels tall
        mask = _polygon_mask((W, H), [(106, 1), (158, 1), (158, 47), (98, 47)], 3, s)
        img.paste(Image.new("RGBA", (W, H), NATIVE_PLATE), (0, 0), mask)
        t = 3.0
        x, top, bottom = 121.0, 13.0, 35.0                # thin L, letter box 22 texels
        d.line([((x + t / 2) * s, top * s), ((x + t / 2) * s, bottom * s)], fill=NIN_INK, width=round(t * s))
        d.line([(x * s, (bottom - t / 2) * s), ((x + 13) * s, (bottom - t / 2) * s)], fill=NIN_INK,
               width=round(t * s))
    else:                                                 # drawn plate (no font available)
        d.rounded_rectangle([96 * s, 5 * s, 160 * s, 43 * s], radius=10 * s, fill=NATIVE_PLATE)
        t, half = 2.6, 1.3
        top, bottom, glyph_w, gap = 13.0, 35.0, 13.0, 4.0
        x = 128 - (len(label) * glyph_w + (len(label) - 1) * gap) / 2
        for ch in label:
            if ch == "L":
                d.line([((x + half) * s, top * s), ((x + half) * s, bottom * s)], fill=NATIVE_INK,
                       width=round(t * s))
                d.line([(x * s, (bottom - half) * s), ((x + glyph_w - 1) * s, (bottom - half) * s)],
                       fill=NATIVE_INK, width=round(t * s))
            elif ch == "1":
                cx = x + glyph_w / 2 + 1.5
                d.line([(cx * s, top * s), (cx * s, bottom * s)], fill=NATIVE_INK, width=round(t * s))
                d.line([(cx * s, (top + 0.5) * s), ((x + 2) * s, (top + 5) * s)], fill=NATIVE_INK,
                       width=round(t * s))
            x += glyph_w + gap
    return img.resize((MARKER_W, MARKER_H), Image.LANCZOS)


# Nintendo ZL, after the stock ZR measured in game: plate 40 x 34 px, flat bottom, straight top
# edge falling ~6 px from left to right, small rounded corners; thin (~2 px) black Z and R with a
# wide gap, letters at 10-25.5 px of the plate. ZL mirrors the plate (its top rises to the right,
# as on the controller) and keeps Z then L in reading order. At 0.854 px per texel: 47 x 40 texels.
def draw_nin_zl(scale=8):
    s = scale
    W = H = SIZE * s
    k = 1 / 0.854
    pw, ph, drop = 40 * k, 34 * k, 6 * k
    x0, y0 = (SIZE - pw) / 2, (SIZE - ph) / 2
    mask = _polygon_mask((W, H), [(x0, y0 + drop), (x0 + pw, y0), (x0 + pw, y0 + ph), (x0, y0 + ph)],
                         3.5 * k, s)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.paste(Image.new("RGBA", (W, H), NATIVE_PLATE), (0, 0), mask)
    d = ImageDraw.Draw(img)
    t = 2.0 * k
    top, bottom = y0 + 10 * k, y0 + 25.5 * k

    def bar(xa, ya, xb, yb):
        d.line([(xa * s, ya * s), (xb * s, yb * s)], fill=NIN_INK, width=round(t * s))

    zx0, zx1 = x0 + 6 * k, x0 + 16 * k                     # Z where the ZR Z sits
    bar(zx0, top + t / 2, zx1, top + t / 2)
    bar(zx1 - 0.3, top + t, zx0 + 0.3, bottom - t)
    bar(zx0, bottom - t / 2, zx1, bottom - t / 2)
    lx = x0 + 23.5 * k                                     # L where the ZR R starts
    bar(lx + t / 2, top, lx + t / 2, bottom)
    bar(lx, bottom - t / 2, lx + 9.5 * k, bottom - t / 2)
    return img.resize((SIZE, SIZE), Image.LANCZOS)


# v1.3.3: a prompt rendered from the active controller font itself, so it is the same glyph the
# game draws for the stock Item label. The PS5 UI font (decoded by the user into
# .hud-analysis/equipment-ps5-font.otf) holds R2 at U+E047 and L2 at U+E046: a white plate with
# the letters cut out; in game the cut-outs read near-black. Sized so the plate is 40 texels tall
# (the stock R2 plate measured 34 px at 0.854 px per texel) and centred like the Square disc.
FONT_INK = (0x16, 0x14, 0x12, 255)
FONT_PLATE_TEXELS = 39
FONT_STRETCH = 1.08          # the in-game plate reads a little wider than the font's (36 x 34 px)
FONT_OUTLINE = 3             # px at the 8x working scale (0.375 texel); v1.3.3 only - in game it
                             # thinned the letters to half of R2's dark pixels (70 vs 146)
# v1.3.4, calibrated from the v1.3.3 capture (L2 35 x 31 px, 70 dark px; R2 36 x 34 px, 146 dark):
# plate 39 -> 43 texels (+9.7 % height), stretch 1.08 -> 1.0, no outline.
FONT_TUNE_V134 = "@43,1.0,0"


def draw_font_glyph(codepoint, font_path, scale=8, plate=None, stretch=None, outline=None):
    """plate/stretch/outline default to the v1.3.3 values (FONT_*)."""
    from PIL import ImageFilter, ImageFont
    plate = FONT_PLATE_TEXELS if plate is None else plate
    stretch = FONT_STRETCH if stretch is None else stretch
    outline = FONT_OUTLINE if outline is None else outline
    target = plate * scale
    size = 400
    for _ in range(3):                                   # converge on the plate height
        font = ImageFont.truetype(str(font_path), size)
        mask = font.getmask(chr(codepoint))
        glyph = Image.frombytes("L", mask.size, bytes(mask))
        box = glyph.getbbox()
        size = round(size * target / (box[3] - box[1]))
    glyph = glyph.crop(box)
    glyph = glyph.resize((round(glyph.width * stretch), glyph.height), Image.LANCZOS)
    pad = 12
    glyph = glyph.crop((-pad, -pad, glyph.width + pad, glyph.height + pad))
    if outline:
        glyph = glyph.filter(ImageFilter.MaxFilter(2 * outline + 1))
    w, h = glyph.size
    # Letter cut-outs = transparent texels not reachable from outside the plate.
    outside = Image.new("L", (w + 2, h + 2), 0)
    outside.paste(glyph, (1, 1))
    ImageDraw.floodfill(outside, (0, 0), 255, thresh=127)
    holes = Image.eval(outside.crop((1, 1, w + 1, h + 1)), lambda v: 255 if v < 128 else 0)
    canvas = Image.new("RGBA", (SIZE * scale, SIZE * scale), (0, 0, 0, 0))
    x0, y0 = (SIZE * scale - w) // 2, (SIZE * scale - h) // 2
    canvas.paste(Image.new("RGBA", (w, h), FONT_INK), (x0, y0), holes)
    canvas.paste(Image.new("RGBA", (w, h), (255, 255, 255, 255)), (x0, y0), glyph)
    return canvas.resize((SIZE, SIZE), Image.LANCZOS)


def draw_art(kind, font_path=None):
    """Prompt art (64 x 64); "Marker:<label>" = the 256 x 40 quick-select marker;
    "Font:<hex>" = that codepoint from the controller font at `font_path`."""
    if kind.startswith("Marker:"):                     # Marker:<label>[@font|@nin]
        label, _, style = kind.split(":", 1)[1].partition("@")
        return draw_marker(label, style or "drawn", font_path)
    if kind == "NinZL":
        return draw_nin_zl()
    if kind.startswith("Font:"):                       # Font:<hex>[@plate,stretch,outline]
        spec = kind.split(":", 1)[1]
        cp, _, tune = spec.partition("@")
        args = {}
        if tune:
            plate, stretch, outline = tune.split(",")
            args = dict(plate=float(plate), stretch=float(stretch), outline=int(outline))
        return draw_font_glyph(int(cp, 16), font_path, **args)
    return draw_prompt(kind)


def texture_files(name, kind, zstd_dict, font_path=None):
    """{romfs path: bytes} for one prompt texture and its (empty) shadow companion."""
    import zstandard as zstd
    img = draw_art(kind, font_path)
    w, h = img.size
    art = rgba_bytes(img)
    tiled, blh = swizzle(art, w, h, 4)
    clear, _ = swizzle(bytes(w * h * 4), w, h, 4)
    comp = zstd.ZstdCompressor(level=19, dict_data=zstd_dict, write_content_size=True, write_checksum=False)
    return {
        f"romfs/UI/Tex/Icon/{name}.bntx.zs": comp.compress(bntx(name, w, h, tiled, blh=blh)),
        f"romfs/UI/Tex/IconSh/{name}_Sh.bntx.zs": comp.compress(bntx(name + "_Sh", w, h, clear, blh=blh)),
    }


def game_dictionary(analysis):
    """The game's zstd dictionary 1, from the user's own Pack/ZsDic.pack.zs."""
    import zstandard as zstd
    from .equipment_asset_evidence import files_from_sarc
    blob = (Path(analysis) / "Pack!ZsDic.pack.zs").read_bytes()
    dicts = files_from_sarc(zstd.ZstdDecompressor().decompress(blob, max_output_size=1 << 26))
    d = zstd.ZstdCompressionDict(dicts["zs.zsdic"])
    assert d.dict_id() == 1
    return d
