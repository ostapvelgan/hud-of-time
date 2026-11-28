"""Read-only technical reference analyzer for a *third-party* UI mod.

No third-party executable code or artwork is copied into our modules. This only
recognizes ARM64 control-flow and the native call sites the reference invokes.
"""
from __future__ import annotations
from dataclasses import dataclass
from struct import unpack_from
from zipfile import ZipFile
from pathlib import Path

from .equipment_asset_evidence import panes_from_buil, sarc_entries

BASE = 0x4F80000             # observed for Classic's subsdk9 in this game build
ICON_COMPONENT_INIT = 0xA37320
ICON_TEXTURE_REQUEST = 0xA73920
PANE_LOOKUP = 0x43C4A0
PANE_CONTEXT = 0x43C040
PANE_OBJECT = 0x43B1E0

@dataclass(frozen=True)
class Branch:
    from_address: int
    to_address: int
    kind: str


def branch_target(insn: int, pc: int) -> Branch | None:
    if (insn & 0xFC000000) not in (0x94000000, 0x14000000):
        return None
    delta = (insn & 0x03FFFFFF) << 2
    if delta & 0x08000000: delta -= 0x10000000
    return Branch(pc, pc+delta, 'bl' if insn & 0x80000000 else 'b')


def ips32_records(blob: bytes) -> dict[int, bytes]:
    if not blob.startswith(b'IPS32'): raise ValueError('Expected IPS32')
    p, records = 5, {}
    while p < len(blob):
        if blob[p:p+4] == b'EEOF':
            if p+4 != len(blob): raise ValueError('Trailing IPS bytes')
            return records
        if p+6 > len(blob): raise ValueError('Truncated IPS record')
        offset, n = unpack_from('>IH', blob, p)
        p += 6
        if n == 0:
            if p+3 > len(blob): raise ValueError('Truncated IPS RLE')
            count, = unpack_from('>H', blob, p)
            data = blob[p+2:p+3]*count; p+=3
        else:
            data = blob[p:p+n];p+=n
            if len(data)!=n:raise ValueError('Truncated IPS payload')
        addr=offset-0x100
        if any(addr < k+len(d) and k < addr+len(data) for k,d in records.items()):
            raise ValueError('IPS records overlap')
        records[addr]=data
    raise ValueError('Missing IPS EOF')


def extract_parts(path: str | Path):
    with ZipFile(path) as z:
        ips_name=next(x for x in z.namelist() if x.endswith('.ips'))
        module_name=next(x for x in z.namelist() if x.endswith('exefs/subsdk9'))
        return z.read(ips_name), z.read(module_name)


def nso_text(module: bytes) -> bytes:
    if module[:4]!=b'NSO0':raise ValueError('Not an NSO')
    file_offset, _, size=unpack_from('<III',module,0x10)
    if file_offset+size>len(module) or size>0x1000000:
        raise ValueError('Invalid or compressed NSO text')
    return module[file_offset:file_offset+size]


def analyze(path: str | Path) -> dict:
    patch, mod=extract_parts(path)
    records=ips32_records(patch)
    code=nso_text(mod)
    branches=[branch_target(unpack_from('<I',code,i)[0],BASE+i) for i in range(0,len(code)-3,4)]
    branches=[b for b in branches if b is not None]
    native_calls=sorted({b.to_address for b in branches if b.kind=='bl' and b.to_address<BASE})
    inline_hooks=[]
    for addr,data in sorted(records.items()):
        if len(data)==4:
            b=branch_target(unpack_from('<I',data)[0],addr)
            inline_hooks.append((addr,b.to_address if b else None))
    evidence={
        'icon_init':ICON_COMPONENT_INIT in native_calls,
        'icon_texture_request':ICON_TEXTURE_REQUEST in native_calls,
        'pane_lookup':PANE_LOOKUP in native_calls,
        'pane_context':PANE_CONTEXT in native_calls,
        'pane_object':PANE_OBJECT in native_calls,
    }
    return {'hook_addresses':[x[0] for x in inline_hooks],
            'inline_hook_targets':[x[1] for x in inline_hooks],
            'module_slot':'subsdk9','native_call_targets':native_calls,
            'verified_native_call_evidence':evidence,
            'module_text_size':len(code), 'total_hook_count':len(records),
            'hook_calls_to_module':sum(t is not None and BASE<=t<BASE+len(code) for _,t in inline_hooks)}


def compare_variants(switch_path: str | Path, playstation_path: str | Path)->dict:
    a_patch,a_nso=extract_parts(switch_path)
    b_patch,b_nso=extract_parts(playstation_path)
    with ZipFile(switch_path) as a,ZipFile(playstation_path) as b:
        x={n.split('/romfs/',1)[-1]:a.read(n) for n in a.namelist() if '/romfs/' in n}
        y={n.split('/romfs/',1)[-1]:b.read(n) for n in b.namelist() if '/romfs/' in n}
    return {'ips_identical':a_patch==b_patch, 'subsdk_identical':a_nso==b_nso,
            'romfs_common_count':len(x.keys()&y.keys()),
            'romfs_differing_paths':sorted(k for k in x.keys()&y.keys() if x[k]!=y[k]),
            'romfs_unique_switch':sorted(x.keys()-y.keys()),
            'romfs_unique_playstation':sorted(y.keys()-x.keys())}


def compare_common(path: Path, analysis: Path) -> dict:
    """Compare each archive node, including platform variants with identical names."""
    import zstandard

    dictionaries = zstandard.ZstdDecompressor().decompress((analysis / "Pack!ZsDic.pack.zs").read_bytes())
    by_id = {}
    for _, content in sarc_entries(dictionaries):
        dictionary = zstandard.ZstdCompressionDict(content)
        by_id[dictionary.dict_id()] = dictionary

    with ZipFile(path) as package:
        name = next(n for n in package.namelist() if "/UI/Layout2Archive/Common.Product." in n)
        compressed = package.read(name)
    dict_id = zstandard.get_frame_parameters(compressed).dict_id
    common = zstandard.ZstdDecompressor(dict_data=by_id[dict_id]).decompress(compressed)

    def indexed(blob):
        counts, indexed = {}, {}
        for name, data in sarc_entries(blob):
            index = counts.get(name, 0)
            counts[name] = index + 1
            indexed[name, index] = data
        return indexed

    stock = indexed((analysis / "Common.blarc").read_bytes())
    reference = indexed(common)
    changed = []
    for name, index in sorted(stock.keys() & reference.keys()):
        original, modified = stock[name, index], reference[name, index]
        if original == modified:
            continue
        row = {"file": name, "variant_index": index, "stock_size": len(original), "reference_size": len(modified)}
        changed.append(row)
        if b"Pa_SlotY_00\0" not in modified:
            continue
        old, new = panes_from_buil(original), panes_from_buil(modified)
        row["pane_counts"] = [len(old), len(new)]
        sword = next(pane for pane in new if pane.name == "Pa_SlotY_00")
        pane_table, = unpack_from("<Q", modified, 0x120)
        pane, = unpack_from("<Q", modified, pane_table + 8 * sword.index)
        part, = unpack_from("<H", modified, pane + 0x42)
        uil, = unpack_from("<Q", modified, 0x20)
        part_table, = unpack_from("<Q", modified, uil + 0xC8)
        part_record, = unpack_from("<Q", modified, part_table + 8 * part)
        filename, = unpack_from("<Q", modified, part_record)
        row["sword_pane"] = {
            "name": sword.name, "parent": new[sword.parent].name, "xy": [sword.x, sword.y],
            "scale": sword.scale_x, "part_index": part,
            "layout": modified[filename:modified.index(b"\0", filename)].decode("ascii"),
        }
    return {"stock_nodes": len(stock), "reference_nodes": len(reference), "changed": changed,
            "added": sorted(reference.keys() - stock.keys()), "removed": sorted(stock.keys() - reference.keys())}
