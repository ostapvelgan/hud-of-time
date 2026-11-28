"""Native equipment HUD *geometry and presentation contract* (not a renderer).

The v0.1 diagnostic modules establish equipment state but do not instantiate any
UI panes.  These pure functions make the Sword/Shield child-panel positioning
and native-icon/glyph decisions reproducible while the builder/teardown contract
is verified from the player's own game executable and UIL layouts.

Coordinates below are relative to the game's N_ScaleR_00 right-side HUD anchor.
That anchor is responsible for following Edge-to-Edge and viewport changes.
No transform is added to a previously transformed position: every result is
calculated afresh from the native item slot's original center.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

EquipmentKind = Literal["sword", "shield"]

# Names, not artwork. Native resources are resolved by the game at runtime;
# the package must never copy extracted textures or embed glyph images.
SWORD_ACTORS = (
    "Weapon_Sword_Kokiri", "Weapon_Sword_Master", "Weapon_Sword_Giant",
    "Weapon_Sword_Biggoron", "Weapon_Sword_BrokenGiant",
)
SHIELD_ACTORS = (
    "Weapon_Shield_Deku", "Weapon_Shield_Hylian", "Weapon_Shield_Mirror",
)
ACTORS = {"sword": SWORD_ACTORS, "shield": SHIELD_ACTORS}
# Native GuideKeyIcon code points: resolved through currently active game font.
GLYPHS = {"sword": "\ue043", "shield": "\ue046"}
GUIDE_KEYS = {"sword": "Y", "shield": "ZL"}


@dataclass(frozen=True)
class EquipmentPresentation:
    kind: EquipmentKind
    actor: str | None
    native_icon_name: str | None
    native_shadow_name: str | None
    guide_key: str
    glyph: str
    show_icon: bool
    show_slot: bool
    state: str


def presentation(kind: EquipmentKind, actor: str | None, *, hud_open: bool = True,
                 data_available: bool = True) -> EquipmentPresentation:
    """Classify a transient String64 value without retaining its game pointer.

    - Unknown items fail closed: do not display a misleading icon.
    - No equipment is an empty slot (not an image from the previous frame).
    - An unavailable/unopened HUD is entirely invisible.
    - Selected item != usable item: gameplay availability checks are pending.
    """
    if kind not in ACTORS:
        raise ValueError(f"Unknown equipment kind: {kind!r}")
    if not hud_open or not data_available:
        state = "inactive" if not hud_open else "unavailable"
        return EquipmentPresentation(kind, actor, None, None, GUIDE_KEYS[kind],
                                     GLYPHS[kind], False, False, state)
    if not actor:
        return EquipmentPresentation(kind, actor, None, None, GUIDE_KEYS[kind],
                                     GLYPHS[kind], False, True, "none")
    if actor not in ACTORS[kind]:
        return EquipmentPresentation(kind, actor, None, None, GUIDE_KEYS[kind],
                                     GLYPHS[kind], False, False, "unknown")
    return EquipmentPresentation(kind, actor, f"UI/Tex/Icon/{actor}",
                                 f"UI/Tex/IconSh/{actor}_Sh", GUIDE_KEYS[kind],
                                 GLYPHS[kind], True, True, "equipped")


@dataclass(frozen=True)
class SlotGeometry:
    """Anchor-relative centers and bounds in the game's HUD layout units."""
    item_center: float
    sword_center: float | None
    shield_center: float | None
    slot_width: float
    gap: float
    item_delta_from_native: float
    leftmost: float
    rightmost: float
    fits: bool
    reason: str


# Measured from native PaItemBtn_00 on original 3840-design-unit canvas.
NATIVE_ITEM_CENTER = -294.0
NATIVE_SLOT_WIDTH = 380.0
NATIVE_SLOT_SCALE = 0.85
DEFAULT_SLOT_GAP = 32.0
DEFAULT_SAFE_MARGIN = 32.0


def plan_slots(*, sword_enabled: bool, shield_enabled: bool,
               visible_width: float,
               native_item_center: float = NATIVE_ITEM_CENTER,
               native_slot_width: float = NATIVE_SLOT_WIDTH,
               native_slot_scale: float = NATIVE_SLOT_SCALE,
               gap: float = DEFAULT_SLOT_GAP,
               safe_margin: float = DEFAULT_SAFE_MARGIN) -> SlotGeometry:
    """Lay independent child slots around an unchanged *native* item layout.

    +X is toward the right viewport edge (0) in N_ScaleR_00's local space.
    We reserve the original rightmost slot for Sword when enabled, moving the
    native Item and its shortcut guide inward by the slot pitch. Shield sits
    to Item's left. Shield-only leaves the native Item completely untouched.

    Any unsupported/narrow layout returns fits=False instead of clipping.
    Geometry cannot prove the game's actual clip region or render ownership.
    """
    if not all(isinstance(v, (int, float)) and float('-inf') < v < float('inf') for v in
               (visible_width, native_item_center, native_slot_width, native_slot_scale,
                gap, safe_margin)):
        raise ValueError("Geometry must use finite numeric values")
    if min(visible_width, native_slot_width, native_slot_scale) <= 0 or min(gap, safe_margin) < 0:
        raise ValueError("Invalid viewport, width, scale or spacing")
    width = native_slot_width * native_slot_scale
    pitch = width + gap
    right_edge = 0.0
    left_edge = -visible_width
    # Keep stock position if the Sword add-on isn't present.
    rightmost_center = native_item_center
    if sword_enabled:
        rightmost_center = min(rightmost_center, right_edge - safe_margin - width / 2)
        sword_center = rightmost_center
        item_center = rightmost_center - pitch
    else:
        sword_center = None
        item_center = native_item_center
    shield_center = item_center - pitch if shield_enabled else None
    all_centers = [item_center] + ([sword_center] if sword_center is not None else []) + (
        [shield_center] if shield_center is not None else [])
    leftmost = min(all_centers) - width / 2
    rightmost = max(all_centers) + width / 2
    fits = (leftmost >= left_edge + safe_margin - 1e-6 and
            rightmost <= right_edge - safe_margin + 1e-6)
    reason = "ok" if fits else ("left-edge-clipping" if leftmost < left_edge + safe_margin
                                  else "right-edge-clipping")
    return SlotGeometry(item_center, sword_center, shield_center, width, gap,
                        item_center - native_item_center, leftmost, rightmost,
                        fits, reason)
