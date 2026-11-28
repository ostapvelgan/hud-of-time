"""Read-only inspection of native UI resources used by the equipment HUD.

The files under .hud-analysis are extracted from the owner's game.  This module
never embeds, edits, or redistributes the game layouts or texture data.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from struct import unpack_from


class AssetEvidenceError(ValueError):
    pass


@dataclass(frozen=True)
class NativePane:
    index: int
    name: str
    parent: int
    x: float
    y: float
    scale_x: float
    scale_y: float
    width: float
    height: float


def panes_from_buil(blob: bytes) -> tuple[NativePane, ...]:
    """Read the relocated BFFH/UIL pane index; no renderer assumptions."""
    if blob[:4] != b'BFFH' or len(blob) < 0x140:
        raise AssetEvidenceError('Not a relocated native BFFH layout')
    names_at, pane_ptrs = unpack_from('<QQ', blob, 0x118)
    count, = unpack_from('<I', blob, 0x130)
    if not 1 <= count <= 2048 or names_at + count*8 > len(blob) or pane_ptrs + count*8 > len(blob):
        raise AssetEvidenceError('Invalid pane-table offsets/count')
    panes = []
    for i in range(count):
        n, = unpack_from('<Q', blob, names_at+i*8)
        p, = unpack_from('<Q', blob, pane_ptrs+i*8)
        if n >= len(blob) or p+0x44 > len(blob):
            raise AssetEvidenceError(f'Pane {i} has an invalid record or name pointer')
        end = blob.find(b'\0', n, min(len(blob),n+128))
        if end < 0:
            raise AssetEvidenceError(f'Pane {i} has no bounded name terminator')
        try:
            name = blob[n:end].decode('ascii')
        except UnicodeDecodeError as exc:
            raise AssetEvidenceError(f'Pane {i} has invalid name') from exc
        parent, = unpack_from('<h', blob, p+0x28)
        sx,sy = unpack_from('<ff', blob, p+0x10)
        x,y = unpack_from('<ff', blob, p+0x1C)
        w,h = unpack_from('<ff', blob, p+0x2C)
        if parent >= i or parent < -1:
            raise AssetEvidenceError(f'Pane {i} has invalid parent index {parent}')
        panes.append(NativePane(i,name,parent,x,y,sx,sy,w,h))
    return tuple(panes)


def sarc_entries(blob: bytes) -> tuple[tuple[str, bytes], ...]:
    """Read SARC nodes in order, preserving duplicate filenames."""
    if blob[:4] != b'SARC' or blob[6:8] != b'\xff\xfe':
        raise AssetEvidenceError('Expected little-endian SARC archive')
    header, = unpack_from('<H',blob,4)
    data, = unpack_from('<I',blob,12)
    if blob[header:header+4] != b'SFAT':
        raise AssetEvidenceError('SARC SFAT not found')
    fat_header,n = unpack_from('<HH',blob,header+4)
    if n > 100000:
        raise AssetEvidenceError('Unexpected SARC node count')
    nodes = header+fat_header
    names=nodes+16*n+8
    if names > len(blob):
        raise AssetEvidenceError('Invalid SARC name table')
    result = []
    for i in range(n):
        _,idx,begin,end=unpack_from('<4I',blob,nodes+i*16)
        nameptr=names+4*(idx&0xffffff)
        if nameptr >= len(blob) or not 0 <= begin <= end <= len(blob)-data:
            raise AssetEvidenceError('SARC file pointer outside archive')
        stop=blob.find(b'\0',nameptr)
        if stop < 0:raise AssetEvidenceError('SARC filename missing terminator')
        name=blob[nameptr:stop].decode('utf-8','replace')
        result.append((name, blob[data+begin:data+end]))
    return tuple(result)


def files_from_sarc(blob: bytes) -> dict[str, bytes]:
    """Read one resource per name, keeping the last entry as before."""
    return dict(sarc_entries(blob))


def native_layout_evidence(folder: Path) -> dict:
    folder=Path(folder)
    names=('PlayerStatus_00','PaItemBtn_00','PaReplaceIcon_00')
    layouts={}
    archive=files_from_sarc((folder/'Common.blarc').read_bytes())
    for name in names:
        resource=name+'.buil'
        source=(folder/resource).read_bytes()
        if archive.get(resource)!=source:
            raise AssetEvidenceError(f'{resource} does not match stock Common.blarc')
        layouts[name]={
            'sha256':sha256(source).hexdigest(),
            'panes':panes_from_buil(source),
        }
    player=layouts['PlayerStatus_00']['panes']
    item=layouts['PaItemBtn_00']['panes']
    icon=layouts['PaReplaceIcon_00']['panes']
    def find(panes, name):
        hits=[p for p in panes if p.name==name]
        if len(hits)!=1:raise AssetEvidenceError(f'Expected one {name}, found {len(hits)}')
        return hits[0]
    anchor=find(player,'N_ScaleR_00')
    slot=find(player,'Pa_SelectItem_00')
    shortcut=find(player,'N_Shortcut_00')
    if slot.parent != anchor.index or shortcut.parent != anchor.index:
        raise AssetEvidenceError('Stock HUD item/shortcut no longer use expected right anchor')
    for child in ('T_Assign_00','Pa_ReplaceIcon_00','P_HUDBg_00','P_HUDBgSh_00'):
        find(item,child)
    for child in ('P_ReplaceIcon_00','P_ReplaceIconSh_00'):
        find(icon,child)
    return {
        'archive_sha256':sha256((folder/'Common.blarc').read_bytes()).hexdigest(),
        'resource_sha256':{n:layouts[n]['sha256'] for n in names},
        'player_panes':len(player), 'item_panes':len(item), 'replace_icon_panes':len(icon),
        'right_anchor':anchor.__dict__,
        'native_item':slot.__dict__,
        'native_shortcut':shortcut.__dict__,
        'slot_label':find(item,'T_Assign_00').__dict__,
        'icon_part':find(item,'Pa_ReplaceIcon_00').__dict__,
        'icon_picture':find(icon,'P_ReplaceIcon_00').__dict__,
        'shadow_picture':find(icon,'P_ReplaceIconSh_00').__dict__,
        'native_reuse_possible_from_resources':True,
        'runtime_child_attachment_verified':False,
    }
