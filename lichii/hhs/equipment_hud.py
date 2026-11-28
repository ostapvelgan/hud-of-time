"""Constants for the visual Equipped Sword / Shield HUD modules (src/equipment/visual.s).

Every number here is derived from the stock layouts (read with hhs.equipment_asset_evidence
from the owner's own Common.blarc; nothing is copied into a package) or from the registry's
"equipment_visual_evidence". The derivations are spelled out so a value can be re-checked
or tuned after an in-game screenshot without guessing where it came from.
"""

from struct import pack, unpack

from . import core

# PlayerStatus_00 / N_ScaleR_00 / Pa_SelectItem_00 (pane 18): centre (-294, -258), scale 0.85.
ITEM_HOME_X = -294.0
SLOT_Y = -258.0
ITEM_SCALE = 0.85
ITEM_BG = 380.0                       # P_ShortcutBg_01 / P_HUDBg_00, PaItemBtn_00
GAP = 32.0
PITCH = ITEM_BG * ITEM_SCALE + GAP     # 355: one slot width plus the gap
ARMORY_SPACING_PITCH = 320.0          # v1.1: narrower visible gaps on the confirmed layout
# v1.4.3: tighter cluster. The v1.4.2 capture shows 213 px per 320-unit pitch with 165 px frames,
# i.e. 48 px visible gaps; 284 units = 189 px pitch halves them to 24 px. The Item stays put.
ARMORY_PITCH_V143 = 284.0
ITEM_MOVED_X = ITEM_HOME_X - PITCH     # -649 (the blank-slot prototype's in-game value)
SWORD_X = ITEM_HOME_X                  # the Sword takes the Item's stock place

# Icon-only renderer (src/equipment/sword_icon.s, v0.4+): a clone of the HUD's own
# PaReplaceIcon_00 leaf layout. In the Item slot that same layout sits at scale 1.0 under
# N_Item_00/N_ItemChange_00/N_ReplaceIcon_00 (all 1.0) inside the 0.85 Pa_SelectItem_00 part,
# centred on the slot centre. The same layout at the same scale gives the same icon size and
# padding as the Item icon. v0.4 used 0.25, the fishing sub-icon's 0.26.
ICON_SCALE = ITEM_SCALE * 1.0          # 0.85
ICON_SCALE_V04 = 0.25
# v0.6, from the user's v0.5 screenshot (3440x1440, Ultrawide 21:9): the Item frame is 165 px
# (0.511 px per design unit) with ~130 px of slingshot artwork; the Kokiri Sword drew 118x282 px at
# 0.85 because sword art fills its texture while item art is padded. 0.55 gives ~182 px, the Item
# frame's height. The user also asked to use the top-right corner: the Item+Sword cluster moves
# right by CLUSTER_SHIFT while the Sword is shown. 64 units keeps a later 322-unit equipment frame
# at the Sword's place inside the 16:9 canvas (frame right edge -294+64+161 = -69 < 0).
ICON_SCALE_V06 = 0.55
CLUSTER_SHIFT = 64.0
# v0.7, from the user's v0.6 screenshot with a Deku Stick on the Item (3440x1440, 21:9): the Sword
# (0.55) drew 76x182 px, the Deku Stick 270 px tall. The user asked to match the Deku Stick:
# 0.55 * 270 / 182 = 0.816 -> 0.82 (~272 px), for Sword and Shield. Sword and Item centres were
# 233 px apart for 355 units (0.656 px/unit). The cluster moves right until the Sword's art
# (113 px wide at 0.82) ends at the minimap's right edge (x 3363 px): centre 3306 px, +35 units
# from v0.6's -230, so 100 units from stock. A later 322-unit frame at -194 still ends at -33 < 0.
ICON_SCALE_V07 = 0.82
CLUSTER_SHIFT_V07 = 100.0
# v0.8: each icon in a clone of the Item button (PaItemBtn_00): the Item's frame and label, at
# the Item part's own scale. Inside it the equipment icon keeps its Equipment-menu proportion:
# PaEquipmentBtn_00 draws Pa_ReplaceIcon_00 at scale 1.15, offset (12, -10), in a 700-unit frame;
# PaItemBtn_00's frame is 380 units, so 1.15 * 380/700 = 0.624 (effective 0.85 * 0.624 = 0.53)
# and offset (6.5, -5.4). With the frame, the cluster goes back to v0.6's shift: the Sword
# frame's visible edge (165 px of 251 units) then ends at the minimap's right edge.
FRAME_TO_ITEM = ITEM_BG / 700.0              # 380 / PaEquipmentBtn_00 P_Base_00 (FRAME below)
ICON_IN_FRAME = 1.15 * FRAME_TO_ITEM         # 0.624
ICON_IN_FRAME_X = 12.0 * FRAME_TO_ITEM
ICON_IN_FRAME_Y = -10.0 * FRAME_TO_ITEM
CLUSTER_SHIFT_V08 = CLUSTER_SHIFT
# v1.2 picture prompt: PaItemBtn_00 pane 15 (P_MiniGameSubIcon_00, 96 x 96) moved onto the Item
# label's centre, T_Assign_00 at (0, -192) in button units; it inherits the button's 0.85.
LABEL_Y = -192.0
# v1.3: the v1.2 in-game capture put the prompt's centre 4.5 px above R2's (34 x 32 vs 35 x 33 px, both
# centred horizontally). At 213 px per 320 root units and the button's 0.85, 4.5 px ~ 8 button units.
PROMPT_Y_V13 = -200.0
# v1.4 quick-select marker on the Sword button's P_AmiiboIcon_00 (pane 20, 288 x 288 picture), in
# Sword-button units (0.5658 px each at 3440x1440: 213 px per 320 root units x 0.85). The stock
# "R1" marker is 124 x 19 px, centred 97 px above the Item frame's centre and over the Item; ours is
# a 256 x 48 texture at 2 texels per px (128 x 24 px), centred over the Sword-Shield gap
# (+ half the 320-unit pitch) while the Shield frame shows, else over the Sword.
MARKER_PX_PER_UNIT = 213.0 / 320.0 * ITEM_SCALE
MARKER_Y = 97.0 / MARKER_PX_PER_UNIT
MARKER_X = ARMORY_SPACING_PITCH / 2 / ITEM_SCALE
MARKER_SX = 128.0 / MARKER_PX_PER_UNIT / 288.0
MARKER_SY = 24.0 / MARKER_PX_PER_UNIT / 288.0      # 256 x 48 texture = 128 x 24 px
# v1.4.1, from the v1.4 Nintendo capture against the stock R marker: ours sat 8.5 px low (squares
# y 122-132 vs 113-124; plate 113-134 vs 104-126) and its plate read 30 x 22 vs 31 x 23 px.
MARKER_Y_V141 = MARKER_Y + 8.5 / MARKER_PX_PER_UNIT
MARKER_SX_V141 = MARKER_SX * 31.0 / 30.0
MARKER_SY_V141 = MARKER_SY * 31.0 / 30.0
# v1.4.2, from the v1.4.1 PlayStation capture: plate 32 x 19 px at y 107-125 vs the stock R1 at
# 106-124 (size exact, 1 px low).
MARKER_Y_V142 = MARKER_Y_V141 + 1.0 / MARKER_PX_PER_UNIT
MARKER_SX_V142 = MARKER_SX_V141
MARKER_SY_V142 = MARKER_SY_V141

# PaEquipmentBtn_00: P_Base_00 is 700 x 700. 0.46 gives 322 units, the Item's 323.
FRAME = 700.0
ROOT_SCALE = 0.46

# Button glyph. Item: T_Assign_00 at (0, -192), scale 0.67, External_00 font size 180,
# inside the 0.85 Item part -> glyph 180*0.67*0.85 = 102.5 units, centred 163.2 below.
# PaEquipmentBtn_00: N_Guide_00 -> A_Align_00 (0,0) -> Pa_Guide_00 (0,-180) ->
# PaGuideKey_00 N_InOut_00 (0,2) -> T_Icon_00 (0,4), External_00 size 102.
ITEM_GLYPH_SIZE = 180.0 * 0.67 * ITEM_SCALE
ITEM_GLYPH_Y = -192.0 * ITEM_SCALE
GUIDE_CHAIN_Y = -180.0 + 2.0 + 4.0     # below N_Guide_00, in N_Guide_00 units
PA_GUIDE_Y = -180.0                    # re-asserted: ItemPattern frames 12-25 move it
GUIDE_SCALE = ITEM_GLYPH_SIZE / (102.0 * ROOT_SCALE)
GUIDE_Y = ITEM_GLYPH_Y / ROOT_SCALE - GUIDE_SCALE * GUIDE_CHAIN_Y

KINDS = {
    # ItemPattern frame of the first actor = its index in the menu's name table (0xA70E80).
    "sword": {"frame_base": 0, "guide_key": 4, "is_sword": 1},     # GuideKeyIcon 4 = Y
    "shield": {"frame_base": 5, "guide_key": 6, "is_sword": 0},    # GuideKeyIcon 6 = ZL
}


def bits(value):
    return unpack("<I", pack("<f", value))[0]


def plan(sword, shield, item_x=None):
    """Centres relative to N_ScaleR_00 for one configuration (what the modules do)."""
    item = ITEM_MOVED_X if sword else ITEM_HOME_X
    if item_x is not None:
        item = item_x
    return {"item": item, "sword": SWORD_X if sword else None,
            "shield": item - PITCH if shield else None}


def constants(registry, kind):
    """{name: int} .equ values for visual.s."""
    core.require(kind in KINDS, f"unknown equipment kind {kind}")
    evidence = registry["equipment_visual_evidence"]
    pattern = evidence["item_pattern"]
    out = {
        "PS_VTABLE": core.h(evidence["screen"]["player_status_vtable"]),
        "LOAD_LAYOUT": core.h(evidence["screen"]["load_layout"]),
        "LAYOUT_VTABLE": core.h(evidence["layout"]["object_vtable"]),
        "CONTROLLER_GOT": core.h(evidence["icon"]["controller_vtable_got"]),
        "ICON_VTABLE": core.h(evidence["icon"]["icon_component_vtable"]),
        "FRAME_BASE": KINDS[kind]["frame_base"],
        "GUIDE_KEY": evidence["glyph"][f"{kind}_key"],
        "IS_SWORD": KINDS[kind]["is_sword"],
        "F_ROOT_SCALE": bits(ROOT_SCALE),
        "F_GUIDE_SCALE": bits(GUIDE_SCALE),
        "F_GUIDE_Y": bits(GUIDE_Y),
        "F_PAGUIDE_Y": bits(PA_GUIDE_Y),
        "F_SWORD_X": bits(SWORD_X),
        "F_SLOT_Y": bits(SLOT_Y),
        "F_PITCH": bits(PITCH),
        "F_ITEM_HOME": bits(ITEM_HOME_X),
        "F_ITEM_MOVED": bits(ITEM_MOVED_X),
    }
    core.require(out["GUIDE_KEY"] == KINDS[kind]["guide_key"], "glyph key differs from the registry")
    core.require(pattern[f"Weapon_{kind.title()}_{'Kokiri' if kind == 'sword' else 'Deku'}"]
                 == KINDS[kind]["frame_base"], "ItemPattern base differs from the registry")
    out.update({name.upper(): core.h(value) for name, value in evidence["layout_archive"].items()
                if name != "evidence"})
    return out
