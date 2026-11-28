"""(hhs) HUD of Time on Longshot: the clock plate's records, made at build time from the player's own game files.

Run by nx2/hhs_patches.py (report) during Longshot's lift, with OOT_ROMFS = the game's unpacked RomFS. It reads
UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.blarc.zs (zstd with the game's own dictionaries, Pack/ZsDic.pack.zs),
takes PaNumDisplay_00.buil from that archive (checked against its known SHA-256) and relocates the original number plate's
two materials, pictures and shaders exactly as the Lichii builder did (Hyrule HUD Suite hhs/time_module.py plate_records).
It writes host/hhs_time_plate_gen.h. Nothing from the game is ever in the mod package: each player's copy is made from
their own files, the way Longshot makes the game.
"""
import hashlib
import os
import struct

PLATE_HASH = "2f8e7ef204c2a60b74aa3f9e09e834be5a6087371f820832f1d885770cab4f96"
ARCHIVE = ("UI", "Layout2Archive", "Common.Product.100.Nin_Ounce_NVN2.blarc.zs")
DICTS = ("Pack", "ZsDic.pack.zs")
LAYOUT = "PaNumDisplay_00.buil"
SUN, MOON = 12, 20   # (hud_geometry.py: the plate material follows the 12 native materials, the clock text and the icons)
PLATE_MATERIAL = 13 + SUN + MOON
PLATE_COLOR_MAP = {0: 0, 2: 2, 3: 5}
NUL = bytes(1)
OUT = "hhs_time_plate_gen.h"


def _sarc(b):
    if b[:4] != b"SARC":
        raise ValueError("not a SARC archive")
    e = "<" if b[6:8] == b"\xff\xfe" else ">"
    h, = struct.unpack_from(e + "H", b, 4)
    data, = struct.unpack_from(e + "I", b, 12)
    if b[h:h + 4] != b"SFAT":
        raise ValueError("no SFAT")
    sh, count = struct.unpack_from(e + "HH", b, h + 4)
    off = h + sh
    names = off + 16 * count + 8
    for i in range(count):
        _, n, s, t = struct.unpack_from(e + "4I", b, off + 16 * i)
        j = names + 4 * (n & 0xFFFFFF)
        yield b[j:b.index(0, j)].decode(), b[data + s:data + t]


def _layout(romfs):
    import zstandard as z
    with open(os.path.join(romfs, *DICTS), "rb") as f:
        dic_sarc = z.ZstdDecompressor().decompress(f.read())
    dicts = {}
    for _, b in _sarc(dic_sarc):
        d = z.ZstdCompressionDict(b)
        dicts[d.dict_id()] = d
    with open(os.path.join(romfs, *ARCHIVE), "rb") as f:
        raw = f.read()
    dict_id = z.get_frame_parameters(raw).dict_id
    archive = z.ZstdDecompressor(dict_data=dicts.get(dict_id)).decompress(raw) if dict_id in dicts else \
        z.ZstdDecompressor().decompress(raw)
    for name, b in _sarc(archive):
        if name.rsplit("/", 1)[-1] == LAYOUT:
            return b
    raise ValueError(LAYOUT + " is not in " + "/".join(ARCHIVE))


def plate_records(source):
    """hhs/time_module.py plate_records, unchanged: (blob) = header (records size, pointer count, pointer offsets) padded to
    0x100, then the records (offsets relative to the records' start) and their strings."""
    if hashlib.sha256(source).hexdigest() != PLATE_HASH:
        raise ValueError("the game's " + LAYOUT + " is not the expected one (game build e0f3ccfa)")
    records, pointers, strings = bytearray(), [], bytearray()
    for layer, (material, picture, shader) in enumerate(((0xC38, 0x12B8, 0x1B48), (0xCB0, 0x1340, 0x1C38))):
        for start, size, fields in ((material, 0x78, (0x00, 0x40)), (picture, 0x88, (0x00, 0x20, 0x48, 0x50, 0x58, 0x60)),
                                    (shader, 0xF0, (0x00, 0x20, 0x30, 0x68, 0x78, 0x88, 0x98, 0xA0, 0xC0))):
            at = len(records)
            records.extend(source[start:start + size])
            for field in fields:
                target, = struct.unpack_from("<Q", source, start + field)
                if start <= target < start + size:
                    target = at + target - start
                else:
                    end = source.index(0, target) + 1
                    s = source[target:end]
                    if s not in (b"ui" + NUL, b"NumBaseSide_00" + NUL, b"NumBaseSide_01" + NUL):
                        raise ValueError("unexpected plate texture reference")
                    target = 0x3E0 + len(strings)
                    strings.extend(s)
                struct.pack_into("<Q", records, at + field, target)
                pointers.append(at + field)
        struct.pack_into("<I", records, layer * 0x1F0 + 0x14, 36 + layer)
        for field in (0x28, 0x2C):
            color, = struct.unpack_from("<I", source, material + field)
            struct.pack_into("<I", records, layer * 0x1F0 + field, PLATE_COLOR_MAP[color])
        struct.pack_into("<I", records, layer * 0x1F0 + 0x78 + 0x10, PLATE_MATERIAL + layer)
    records.extend(strings)
    header = struct.pack(f"<II{len(pointers)}H", len(records), len(pointers), *pointers)
    return header.ljust(0x100, NUL) + records


def generate(romfs, host_dir):
    """write host_dir/hhs_time_plate_gen.h from the game files in romfs; returns a line for the build log"""
    blob = plate_records(_layout(romfs))
    rows = ",\n".join("    " + ", ".join("0x%02x" % c for c in blob[i:i + 24]) for i in range(0, len(blob), 24))
    text = ("/* (hhs) made by nx2/hhs_gen_time.py at build time from this PC's own game files (%s). Not part of any\n"
            "   package: never copy it to another PC or into a repository. */\n"
            "#define HHS_TIME_PLATE_READY 1\n"
            "static const unsigned char hhs_time_plate_blob[%d] = {\n%s\n};\n") % (LAYOUT, len(blob), rows)
    path = os.path.join(host_dir, OUT)
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    if old != text:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return "hhs_gen_time: the clock plate's records (%d bytes) from the game's own %s" % (len(blob), LAYOUT)
