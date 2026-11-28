"""Verified resource contract for a menu-framed equipment HUD.

SOURCE ONLY: does not build/attach native UIL objects or patch the executable.
The UI framework must resolve these named panes from the player's own game
resources at runtime. Do not distribute extracted layout or texture bytes.
"""
from dataclasses import dataclass
from math import isclose
from typing import Literal

from hhs.equipment_asset_evidence import NativePane, panes_from_buil, AssetEvidenceError
from hhs.equipment_visual import (
    EquipmentPresentation, SlotGeometry, GLYPHS, GUIDE_KEYS, presentation, plan_slots,
)

MENU_LAYOUT = "PaEquipmentBtn_00.buil"
ITEM_LAYOUT = "PaItemBtn_00.buil"
HUD_LAYOUT = "PlayerStatus_00.buil"

# Actual menu panes verified in the owner's extracted game UIL; scale chosen to
# approximately match the native item HUD's 380x0.85 = 323 design units.
MENU_FRAME_PANE = "P_Base_00"
EQUIPPED_MARKER = "P_Equip_00"
ICON_PART = "Pa_ReplaceIcon_00"
MENU_FRAME_NOMINAL_WIDTH = 700.0
MENU_FRAME_SCALE = 0.46
MENU_FRAME_RENDERED_WIDTH = MENU_FRAME_NOMINAL_WIDTH * MENU_FRAME_SCALE #322
NATIVE_ITEM_RENDERED_WIDTH = 380.0 * 0.85 # 323
GAP = 32.0

# IMPORTANT: these are distinct from the equipment frame and should not draw
# on gameplay HUD; P_00 likely a full-canvas picture. Verify all visibility
# bits from native calls before actually applying this set at runtime.
UNWANTED_GAMEPLAY_PANES = (
    "N_Cursor_00", "N_Attention_00", "N_DecideGrow_00",
    "P_CursorGlowAttention_00", "P_CursorGlowDecide_00",
    "P_CursorEff_00", "P_CursorLine_00", "W_Bg_00",
    "N_Guide_00", "P_00",
)
REQUIRED_GAMEPLAY_PANES = (
    "P_Base_00", "P_Equip_00", "P_Era_00", "P_ActiveDeco_00",
    "N_ReplaceIcon_00", "Pa_ReplaceIcon_00",
)

@dataclass(frozen=True)
class MenuFrameLayout:
    kind: Literal["sword", "shield"]
    position_x: float
    position_y: float
    frame_scale: float
    pane: str
    equip_marker: str
    icon_child: str
    button_key: str
    glyph: str
    # Native font lookup uses glyph code point, not a separate PlayStation asset.
    icon_name: str | None
    icon_shadow_name: str | None
    visible: bool

@dataclass(frozen=True)
class MenuCluster:
    item_center_x: float
    native_item_delta_x: float
    sword: MenuFrameLayout | None
    shield: MenuFrameLayout | None
    geometry: SlotGeometry


def _by_name(panes: tuple[NativePane, ...], name: str) -> NativePane:
    hits = [p for p in panes if p.name == name]
    if len(hits) != 1:
        raise AssetEvidenceError(f"Expected exactly one {name}, got {len(hits)}")
    return hits[0]


def validate_native_menu_frame(blob: bytes) -> dict:
    """Fail closed if this version's native menu frame differs from evidence."""
    panes = panes_from_buil(blob)
    for name in REQUIRED_GAMEPLAY_PANES + UNWANTED_GAMEPLAY_PANES:
        _by_name(panes, name)
    base = _by_name(panes, MENU_FRAME_PANE)
    equip_marker = _by_name(panes, EQUIPPED_MARKER)
    icon = _by_name(panes, ICON_PART)
    if len(panes) != 23:
        raise AssetEvidenceError(f"Expected 23 equipment menu panes, got {len(panes)}")
    if not isclose(base.width, MENU_FRAME_NOMINAL_WIDTH, abs_tol=1e-4):
        raise AssetEvidenceError(f"Unexpected base panel width: {base.width}")
    if not isclose(base.height, 700.0, abs_tol=1e-4):
        raise AssetEvidenceError(f"Unexpected base panel height: {base.height}")
    if equip_marker.parent != base.parent:
        raise AssetEvidenceError("Equipment marker should share base-panel parent")
    if not (isclose(icon.x, 12.0, abs_tol=1e-4) and
            isclose(icon.y, -10.0, abs_tol=1e-4) and
            isclose(icon.scale_x, 1.15, abs_tol=1e-4)):
        raise AssetEvidenceError("Menu equipment icon transform changed")
    return {
        "layout": MENU_LAYOUT,
        "pane_count": len(panes),
        "frame_pane": base.name,
        "frame_nominal_size": [base.width, base.height],
        "frame_runtime_scale_target": MENU_FRAME_SCALE,
        "frame_target_width": MENU_FRAME_RENDERED_WIDTH,
        "icon_child": icon.name,
        "icon_offset": [icon.x, icon.y],
        "icon_native_scale": icon.scale_x,
        "excluded_from_gameplay": list(UNWANTED_GAMEPLAY_PANES),
        "not_yet_verified_live": ["render_child_registration", "destroy_ownership", "pane_visibility_override", "live_clip_rect"],
    }


def plan_menu_cluster(*, sword_enabled: bool, shield_enabled: bool,
                      visible_width: float, y: float = -258.0,
                      sword_actor: str | None = None, shield_actor: str | None = None,
                      hud_open: bool = True) -> MenuCluster:
    """Design geometry anchored to verified N_ScaleR_00; not a renderer.

    Native item size 323, frame size 322. Use one pitch for consistency.
    If no Sword, original native Item position stays unchanged.
    If Sword, Item+shortcut move left one pitch; Sword occupies rightmost spot.
    Shield always sits left of Item. Reject too-narrow viewports via fits=False.
    """
    geom = plan_slots(sword_enabled=sword_enabled,
                      shield_enabled=shield_enabled,
                      visible_width=visible_width,
                      native_slot_width=NATIVE_ITEM_RENDERED_WIDTH,
                      native_slot_scale=1.0,
                      gap=GAP)
    def add(kind, center, actor):
        if center is None:
            return None
        p = presentation(kind, actor, hud_open=hud_open)
        return MenuFrameLayout(kind, center, y, MENU_FRAME_SCALE,
            MENU_FRAME_PANE, EQUIPPED_MARKER, ICON_PART,
            GUIDE_KEYS[kind], GLYPHS[kind], p.native_icon_name,
            p.native_shadow_name, p.show_slot and geom.fits)
    return MenuCluster(geom.item_center, geom.item_delta_from_native,
        add("sword",geom.sword_center,sword_actor),
        add("shield",geom.shield_center,shield_actor),geom)
