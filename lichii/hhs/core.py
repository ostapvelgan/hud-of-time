"""Shared build library for the Hyrule HUD Suite.

Everything address-related comes from registry/memory_registry.json; nothing in
this file or in the assembly sources hard-codes an owned address.
"""

from hashlib import sha256
from pathlib import Path
from struct import pack, pack_into, unpack_from
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json

from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT / "registry" / "memory_registry.json"
_KS = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)


class BuildError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise BuildError(message)


def h(value):
    return int(value, 16) if isinstance(value, str) else value


def load_registry(path=REGISTRY_PATH):
    registry = json.loads(Path(path).read_text(encoding="utf-8"))
    require(registry.get("schema") == 1, "Unknown registry schema.")
    return registry


def strip_comments(text):
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def assemble(source, address=0):
    code, _ = _KS.asm(strip_comments(source), address, as_bytes=True)
    require(code is not None, "Assembler produced no output.")
    return code


# ---- game executable -----------------------------------------------------------

def verify_text(text, registry):
    """The decoded main .text must be the registered build; returns it unchanged."""
    game = registry["game"]
    seg = game["segments"]["text"]
    require(len(text) == h(seg["end"]) and sha256(text).hexdigest() == game["text_sha256"],
            "This is not the decoded .text of the registered main build.")
    return text


def verify_hooks(text, registry, mods=None):
    """Every registered hook site (and code we read) holds its original instruction."""
    for key, mod in registry["mods"].items():
        if mods is not None and key not in mods:
            continue
        for hook in (*mod["hooks"], *mod.get("reads_code", ())):
            at = h(hook["address"])
            require(text[at:at + 4] == bytes.fromhex(hook["original"]),
                    f"{key}: main+0x{at:X} is not the expected original instruction.")


# ---- IPS32 ---------------------------------------------------------------------

def ips32(records):
    """records: iterable of (module offset, bytes). Sorted, non-overlapping."""
    records = sorted(records)
    for (a, da), (b, _) in zip(records, records[1:]):
        require(a + len(da) <= b, f"IPS records overlap at 0x{b:X}.")
    return b"IPS32" + b"".join(pack(">IH", a + 0x100, len(d)) + d for a, d in records) + b"EEOF"


def parse_ips32(blob):
    require(blob[:5] == b"IPS32", "Not an IPS32 file.")
    cursor, records = 5, []
    while True:
        require(cursor + 4 <= len(blob), "IPS32 truncated before EEOF.")
        if blob[cursor:cursor + 4] == b"EEOF":
            require(cursor + 4 == len(blob), "Trailing bytes after IPS32 EEOF.")
            return records
        require(cursor + 6 <= len(blob), "IPS32 truncated record header.")
        offset, size = unpack_from(">IH", blob, cursor)
        cursor += 6
        require(offset >= 0x100, "IPS32 offset below the NSO header bias.")
        if size == 0:
            require(cursor + 3 <= len(blob), "IPS32 truncated RLE record.")
            size, = unpack_from(">H", blob, cursor)
            data = blob[cursor + 2:cursor + 3] * size
            cursor += 3
        else:
            require(cursor + size <= len(blob), "IPS32 truncated record body.")
            data = blob[cursor:cursor + size]
            cursor += size
        require(size > 0, "IPS32 empty record.")
        records.append((offset - 0x100, data))


# ---- bridges -------------------------------------------------------------------

def slot_of(registry, slot_id):
    for mod in registry["mods"].values():
        if slot_id in mod["slots"]:
            return mod["slots"][slot_id]
    raise BuildError(f"Unknown slot {slot_id}.")


def bridge_code(registry, bridge):
    """A bridge loads a code pointer from its slot. Zero (module absent or not
    initialised) means: behave exactly like the original instruction."""
    at = h(bridge["start"])
    slot = h(slot_of(registry, bridge["slot"])["address"])
    load = f"adrp x16, {slot & ~0xFFF:#x}\nadd x16, x16, #{slot & 0xFFF:#x}\nldar x16, [x16]\n"
    kind = bridge["kind"]
    if kind == "call_then_slot":
        source = (f"stp x29, x30, [sp, #-16]!\nmov x29, sp\nbl {h(bridge['native']):#x}\n" + load +
                  "cbz x16, done\nblr x16\ndone:\nldp x29, x30, [sp], #16\nret\n")
    elif kind == "slot_or_tail":
        source = load + f"cbz x16, native\nbr x16\nnative:\nb {h(bridge['native']):#x}\n"
    elif kind == "slot_or_replay":
        source = load + f"cbz x16, native\nbr x16\nnative:\n{bridge['replay']}\nb {h(bridge['resume']):#x}\n"
    else:
        raise BuildError(f"Unknown bridge kind {kind}.")
    code = assemble(source, at)
    require(at + len(code) == h(bridge["end"]),
            f"Bridge at 0x{at:X} is {len(code)} bytes; registry says {h(bridge['end']) - at}.")
    return code


def hook_word(hook, registry_mod):
    target = h(registry_mod["bridges"][hook["bridge"]]["start"])
    return assemble(f"{hook['patched']} {target:#x}", h(hook["address"]))


def mod_patch(registry, key):
    """The complete IPS for one mod: its hook words and its bridges, nothing else."""
    mod = registry["mods"][key]
    records = [(h(k["address"]), hook_word(k, mod)) for k in mod["hooks"]]
    records += [(h(b["start"]), bridge_code(registry, b)) for b in mod["bridges"].values()]
    return ips32(records)


def equates(registry, key):
    """.equ lines a module needs: its hook signatures and the slots it uses."""
    mod = registry["mods"][key]
    lines = []

    def split(name, value):
        lines.append(f".equ {name}, {value:#x}\n.equ {name}_LO, {value & 0xFFFF:#x}\n"
                     f".equ {name}_HI, {value >> 16:#x}\n")

    for hook in mod["hooks"]:
        ident = f"{key}_{hook['id']}".replace("-", "_").upper()
        split(f"HOOK_{ident}", h(hook["address"]))
        split(f"SIG_{ident}", unpack_from("<I", hook_word(hook, mod))[0])
    for code in mod.get("reads_code", ()):
        split(f"CODE_{h(code['address']):X}", h(code["address"]))
        split(f"ORIG_{h(code['address']):X}", unpack_from("<I", bytes.fromhex(code["original"]))[0])
    wanted = set(mod["slots"]) | set(mod.get("reads", ()))
    for slot_id in sorted(wanted):
        split(f"SLOT_{slot_id.upper()}", h(slot_of(registry, slot_id)["address"]))
    game = registry["game"]
    split("MAIN_MOD0", h(game["mod0_offset"]))
    split("MAIN_TEXT_SPAN", h(game["segments"]["rodata"]["start"]))
    split("PAD_START", h(game["executable_padding"]["start"]))
    split("PAD_END", h(game["executable_padding"]["end"]))
    return "".join(lines)


# ---- freestanding NSO module ---------------------------------------------------

def nso_module(text, name, rodata_tail=b"", data_address=0x2000, bss_size=0x200, text_pages=1):
    """A Horizon NSO with no imports: text at 0 (`text_pages` pages), rodata after it, data at
    data_address. text[4:8] is the MOD0 pointer; DT_INIT is text+0x20. With the default single
    text page the output is unchanged from the original one-page layout."""
    ro = 0x1000 * text_pages
    require(len(text) < ro and text[4:8] == pack("<I", 0x1000),
            f"Module text ({len(text)} bytes) does not fit its {text_pages} page(s) or lacks the header.")
    rodata = bytearray(0x100)
    label = name.encode("ascii") + b"\0"
    pack_into("<II", rodata, 0, 0, len(label) - 1)
    rodata[8:8 + len(label)] = label
    mod0 = ro + 0x20
    bss_offset = data_address + 0x200 - mod0
    pack_into("<4s6i", rodata, 0x20, b"MOD0", data_address - mod0,
              bss_offset, bss_offset + bss_size, 0, 0, bss_offset)
    text = text[:4] + pack("<I", mod0) + text[8:]
    pack_into("<4I", rodata, 0x40, 1, 1, 0, 0)          # one empty SysV hash bucket
    rodata += rodata_tail
    require(ro + len(rodata) <= data_address, "Module rodata overlaps its data.")
    data = bytearray(0x200)
    dynamic = ((12, 0x20), (4, ro + 0x40), (5, ro + 0x68), (6, ro + 0x50), (10, 1), (11, 24), (0, 0))
    for i, pair in enumerate(dynamic):
        pack_into("<qQ", data, i * 16, *pair)
    header = bytearray(0x100)
    pack_into("<4s3I", header, 0, b"NSO0", 0, 0, 0x38)
    segments = (bytes(text), bytes(rodata), bytes(data))
    header[0x40:0x60] = sha256(b"".join(segments)).digest()
    file_offset = len(header)
    for i, (segment, address) in enumerate(zip(segments, (0, ro, data_address))):
        pack_into("<4I", header, 0x10 + i * 16, file_offset, address,
                  len(segment), bss_size if i == 2 else 0)
        pack_into("<I", header, 0x60 + i * 4, len(segment))
        header[0xA0 + i * 32:0xC0 + i * 32] = sha256(segment).digest()
        file_offset += len(segment)
    pack_into("<4I", header, 0x90, 0x68, 1, 0x50, 24)
    return bytes(header) + b"".join(segments)


def nso_segments(nso):
    require(nso[:4] == b"NSO0", "Not an NSO.")
    out = []
    for i in range(3):
        offset, address, size, extra = unpack_from("<4I", nso, 0x10 + i * 16)
        segment = nso[offset:offset + size]
        require(sha256(segment).digest() == nso[0xA0 + i * 32:0xC0 + i * 32],
                f"NSO segment {i} hash mismatch.")
        out.append((address, segment, extra))
    return out


# ---- packaging -----------------------------------------------------------------

def write_package(path, registry, mod_name, files):
    """files: {relative path inside the mod folder: bytes}. Fixed timestamps and
    order, so the same inputs always give the same ZIP."""
    title = registry["game"]["title_id"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        for name in sorted(files):
            entry = ZipInfo(f"{title}/{mod_name}/{name}", (2026, 11, 14, 0, 0, 0))
            entry.external_attr = 0o644 << 16
            entry.create_system = 3
            archive.writestr(entry, files[name], compress_type=ZIP_DEFLATED)
    with ZipFile(path) as archive:
        require(archive.testzip() is None, f"{path.name}: bad CRC after writing.")
    return path
