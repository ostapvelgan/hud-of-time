"""Read-only native callsite contract for Equipment HUD experimentation.

These entries are proven using the uploaded decoded v131072 main .text.
They identify *native functions and observed callers*, not complete signatures
for constructing independently owned, rendered UI children. In particular,
calling SET_PARENT on random memory is NOT a replacement for layout creation.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class NativeFunction:
    name: str
    address: int
    observed_callers: tuple[int, ...]
    verified_effect: str
    signature_verified: bool

NATIVE_FUNCTIONS = (
    NativeFunction(
        'make_layout', 0x1525B60, (0x43A828,),
        'Receives initialized wrapper at x0, build/context argument at x1;'
        ' populates runtime layout pointers, arrays and child parts', False),
    NativeFunction(
        'free_layout', 0x1525F40, (0x43A6B0,),
        'Called for an initialized wrapper from 0x43A650 with a constructed teardown context', False),
    NativeFunction(
        'set_parent_and_update', 0x15276F0,
        (0x14F1554, 0x14F510C, 0x14F5120, 0x14F53A8, 0x14F53B4,
         0x14F5968, 0x14F598C, 0x14F6070, 0x14F60D8, 0x152F930,
         0x153C5FC, 0x153C62C, 0x153C678, 0x153C6EC),
        'Stores x1 as [x0+0x108], updates parent index [x0+0x13e] and hierarchy', True),
    NativeFunction(
        'icon_component_init', 0xA37320, (0x33F6638,),
        'Invoked on native icon wrapper before texture loads', False),
    NativeFunction(
        'guide_key_lookup', 0xA6AE50, (0x33BCE24,),
        'Called with text descriptor and native guide enum; active font controls glyph', False),
)

# Only resource, call-chain and static effects have been observed.
# A visual mod must not be constructed from this table alone.
NATIVE_CHILD_RENDERING_VERIFIED = False
NATIVE_CHILD_TEARDOWN_VERIFIED = False
NATIVE_CHILD_TEXTURE_READY_VERIFIED = False


def visual_release_ready() -> bool:
    """Fail closed until a separately owned child can survive actual gameplay."""
    return (NATIVE_CHILD_RENDERING_VERIFIED and NATIVE_CHILD_TEARDOWN_VERIFIED
            and NATIVE_CHILD_TEXTURE_READY_VERIFIED)
