"""HUD of Time module (subsdk9): clock strings, plate records and geometry tables.

plate_records() and the module layout are unchanged from the in-game-verified
v1.2 builder (Hyrule Timekeeper/build_probe.py); only the hook/slot constants now
come from the memory registry.
"""

from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into, unpack_from
import sys

from . import core

SRC = core.ROOT / "src"
sys.path.insert(0, str(SRC / "time"))
sys.path.insert(0, str(SRC / "shared"))
import hud_geometry      # noqa: E402
import notify_geometry   # noqa: E402

PLATE_HASH = "2f8e7ef204c2a60b74aa3f9e09e834be5a6087371f820832f1d885770cab4f96"
PLATE_ADDRESS = 0x5500
HUD_TABLE_ADDRESS = 0x5B00
DATA_ADDRESS = 0x6000
BSS_SIZE = 0x20E00                    # four eight-page layout slots
PLATE_MATERIAL = 13 + len(hud_geometry.SUN) + len(hud_geometry.MOON)
# PaNumDisplay_00 colour index -> the equal PlayerStatus_00 colour index.
# 2 = opaque black, 0 = transparent black, 3 -> 5 = the plate line's dark brown.
PLATE_COLOR_MAP = {0: 0, 2: 2, 3: 5}
NUL = bytes(1)


def plate_records(source):
    """Relocate the original number plate's two materials, pictures and shaders."""
    core.require(sha256(source).hexdigest() == PLATE_HASH,
                 "Expected the target PaNumDisplay_00.buil layout")
    records = bytearray()
    pointers = []
    strings = bytearray()
    for layer, (material, picture, shader) in enumerate(
            ((0xC38, 0x12B8, 0x1B48), (0xCB0, 0x1340, 0x1C38))):
        for start, size, fields in (
            (material, 0x78, (0x00, 0x40)),
            (picture, 0x88, (0x00, 0x20, 0x48, 0x50, 0x58, 0x60)),
            (shader, 0xF0, (0x00, 0x20, 0x30, 0x68, 0x78, 0x88, 0x98, 0xA0, 0xC0)),
        ):
            at = len(records)
            records.extend(source[start:start + size])
            for field in fields:
                target, = unpack_from("<Q", source, start + field)
                if start <= target < start + size:
                    target = at + target - start
                else:
                    end = source.index(0, target) + 1
                    target_string = source[target:end]
                    core.require(target_string in (b"ui" + NUL, b"NumBaseSide_00" + NUL,
                                                   b"NumBaseSide_01" + NUL),
                                 "Unexpected plate texture reference")
                    target = 0x3E0 + len(strings)
                    strings.extend(target_string)
                pack_into("<Q", records, at + field, target)
                pointers.append(at + field)
        material_offset = layer * 0x1F0
        pack_into("<I", records, material_offset + 0x14, 36 + layer)
        for field in (0x28, 0x2C):
            color, = unpack_from("<I", source, material + field)
            pack_into("<I", records, material_offset + field, PLATE_COLOR_MAP[color])
        # Picture material index: the plate materials follow the 12 native
        # materials, the clock text and every sun and moon shape.
        pack_into("<I", records, layer * 0x1F0 + 0x78 + 0x10, PLATE_MATERIAL + layer)
    records.extend(strings)
    header = pack(f"<II{len(pointers)}H", len(records), len(pointers), *pointers)
    blob = header.ljust(0x100, NUL) + records
    core.require(PLATE_ADDRESS + len(blob) <= HUD_TABLE_ADDRESS,
                 "Plate records overlap the HUD geometry table")
    return blob


def source(registry, time_format, diag=False):
    core.require(time_format in (12, 24), "time_format must be 12 or 24")
    slots = registry["mods"]["time"]["slots"]
    core.require(core.h(slots["time_layout"]["address"]) == core.h(slots["time_ui"]["address"]) + 8,
                 "probe.s publishes time_layout at time_ui + 8.")
    lines = [".equ HUD, 1", f".equ DATA_PAGE, {DATA_ADDRESS:#x}",
             f".equ CLOCK_24H, {int(time_format == 24)}",
             ".equ NOTIFY_MODULE, 1", f".equ NOTIFY_DIAG, {int(diag)}",
             core.equates(registry, "time"), notify_geometry.equates(),
             f".equ SUN_PANES, {len(hud_geometry.SUN)}",
             f".equ MOON_PANES, {len(hud_geometry.MOON)}",
             f".equ HUD_PAGE, {HUD_TABLE_ADDRESS & ~0xFFF:#x}"]
    core.require((HUD_TABLE_ADDRESS + len(hud_geometry.table()) - 1) & ~0xFFF
                 == HUD_TABLE_ADDRESS & ~0xFFF, "HUD geometry table crosses a page")
    for name, offset in zip(("HUD_TABLE", "HUD_PICTURES", "HUD_ROTATIONS", "HUD_NAMES"),
                            (0, *hud_geometry.table_offsets())):
        # Keystone takes only page-aligned adrp targets and cannot mask symbols,
        # so hud.s addresses the table as HUD_PAGE + name_LO.
        lines.append(f".equ {name}_LO, {(HUD_TABLE_ADDRESS + offset) & 0xFFF:#x}")
    for name in ("probe.s", "hud.s"):
        lines.append((SRC / "time" / name).read_text(encoding="utf-8"))
    lines.append((SRC / "shared" / "notify_relocate.s").read_text(encoding="utf-8"))
    return chr(10).join(lines)


def module(registry, plate, time_format=12, diag=False):
    text = core.assemble(source(registry, time_format, diag))
    tail = bytearray()
    # The renderer retains a pointer. Each minute gets a stable, immutable string.
    for minute in range(24 * 60):
        hour, mins = divmod(minute, 60)
        clock = (f"{hour:02d}:{mins:02d}" if time_format == 24 else
                 f"{hour % 12 or 12}:{mins:02d} {'AM' if hour < 12 else 'PM'}")
        tail.extend(clock.encode("ascii").ljust(12, NUL))
    core.require(0x1100 + len(tail) <= PLATE_ADDRESS, "Clock strings overlap the plate records")
    tail = tail.ljust(PLATE_ADDRESS - 0x1100, NUL)
    tail.extend(plate_records(Path(plate).read_bytes()))
    tail = tail.ljust(HUD_TABLE_ADDRESS - 0x1100, NUL)
    tail.extend(hud_geometry.table())
    return core.nso_module(text, registry["mods"]["time"]["module_name"], bytes(tail),
                           data_address=DATA_ADDRESS, bss_size=BSS_SIZE)
