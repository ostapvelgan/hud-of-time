"""Suite release builds and development probes."""

import re
import sys
from pathlib import Path
from struct import unpack_from

from . import core, equipment_hud, time_module

SRC = core.ROOT / "src"
sys.path.insert(0, str(SRC / "shared"))
import notify_geometry   # noqa: E402

DATA_PAGE = 0x2000                    # Rupee and Edge modules: text 0, rodata 0x1000

# Version numbers continue each mod's public line and skip every identifier that
# was used for an experiment (Rupee v0.8, Edge v0.2/v0.3, Time v1.2.1).
VERSIONS = {"rupee": "v0.9", "time": "v1.3", "edge": "v0.4"}

PACKAGES = {
    "rupee-current-only": {"mod": "rupee", "name": f"Always-On Rupee Counter {VERSIONS['rupee']} - Current Only",
                           "readme": "rupee.txt", "show_max": 0, "label": "Current Only"},
    "rupee-current-max":  {"mod": "rupee", "name": f"Always-On Rupee Counter {VERSIONS['rupee']} - Current & Max",
                           "readme": "rupee.txt", "show_max": 1, "label": "Current & Max"},
    "time-12":            {"mod": "time", "name": f"HUD of Time {VERSIONS['time']} - 12 Hour",
                           "readme": "time.txt", "format": 12, "label": "12 Hour"},
    "time-24":            {"mod": "time", "name": f"HUD of Time {VERSIONS['time']} - 24 Hour",
                           "readme": "time.txt", "format": 24, "label": "24 Hour"},
    "edge":               {"mod": "edge", "name": f"Edge-to-Edge Ultrawide HUD {VERSIONS['edge']}",
                           "readme": "edge.txt", "label": ""},
}

PROBES = {
    f"{kind}-probe": {"mod": f"{kind}-probe", "name": f"Equipped {kind.title()} HUD - State Probe"}
    for kind in ("sword", "shield")
}
VISUAL_VERSION = "v0.3"
VISUAL_RODATA = 0x1100
VISUALS = {
    kind: {"mod": kind, "name": f"Equipped {kind.title()} HUD {VISUAL_VERSION} - Visual Test",
           "readme": "equipment.txt"}
    for kind in ("sword", "shield")
}
VISUAL_BSS = 0x500                    # 4 object slots + holders, see visual.s
# Read-only diagnostic with the Sword add-on's IPS (same hooks, bridges, slots).
HEAP_PROBES = {"sword-heap-probe": {"mod": "sword", "name": "Equipped Sword HUD - Heap Probe"}}
# Read-only: logs every call of the native equip-by-name routine (src/equipment/equip_probe.s).
EQUIP_PROBES = {"equip-probe": {"mod": "equip-probe", "name": "Hyrule Armory Equipment Change Probe v0.1",
                                "readme": "equip-probe.txt"}}
EQUIP_PROBE_CONSTANTS = {
    "LOG_LIMIT": 2000,
    "POUCH_CELL": 0x4C7E0D0,        # [[main + cell]] = pouch system object (shortcut screen, save sync)
    "GAME_DATA_CELL": 0x4C7E180,    # GameData manager cell
    "CATEGORY_GETTER": 0x33ABED0,   # UI_CurrentShortCutCategory -> 0 AssignableItem, 1 HeadArmor, 2 Boot
    "POUCH_WEAPON": 0x838,          # pouch string object, EquipWeapon (flushed by 0x33AB354)
    "POUCH_SHIELD": 0x888,          # pouch string object, EquipShield (flushed by 0x33AB37C)
    "EQUIP_RESUME": 0xA7ACD4,       # equip routine + 4 (after the replaced pacibsp)
}
# Armory Drawer test: the probe's equip log plus the quick-select list filter (src/equipment/drawer.s).
DRAWERS = {
    "armory-sync": {"mod": "armory-sync", "name": "Hyrule Armory Sync",
                    "archive": "Hyrule Armory Sync v1.0", "readme": "armory-sync-release.txt",
                    "source": "drawer_v07.s", "text_pages": 3,
                    "ready": "[armory-sync] v1.0 ready"},
    # Sync v1.1 (built under the key armory-sync-v101, a name kept from before the version cleanup): only owned gear is
    # listed and equipped (ARMORY_OWNED in drawer_v07.s / drawer_v08.s). "armory-sync"
    # above stays the v1.0 release byte for byte.
    "armory-sync-v101": {"mod": "armory-sync", "name": "Hyrule Armory Sync",
                         "archive": "Hyrule Armory Sync v1.1", "readme": "armory-sync-v101.txt",
                         "source": "drawer_v07.s", "text_pages": 3, "owned": True,
                         "ready": "[armory-sync] v1.1 ready"},
    # v0.1 hung the game while loading (stock path); kept reproducible for the record.
    "armory-drawer": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer v0.1 - Armory Mode Test",
                      "readme": "armory-drawer-v01.txt", "source": "drawer.s"},
    # v0.2: no game calls on the stock path, every register preserved, guarded pointer reads.
    "armory-drawer-v02": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer v0.2 - Armory Mode Test",
                          "readme": "armory-drawer-v02.txt", "source": "drawer_v02.s"},
    # v0.3: v0.2 on a free slot. v0.1 / v0.2 / the pass-through hung because their filter slot 0x4E9B060
    # is also Wallet Color Sync v0.3's bridge slot (its UI-update hook then jumped into our handler).
    "armory-drawer-v03": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer v0.3 - Armory Mode Test",
                          "readme": "armory-drawer-v03.txt", "source": "drawer_v02.s"},
    # v0.4: v0.3 plus a per-build log of the button state it sees (v0.2 loaded clean without Wallet Color
    # Sync, but L1 still showed the item list and nothing was listed).
    "armory-drawer-v04": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer v0.4 - L1 Diagnostic",
                          "readme": "armory-drawer-v04.txt", "source": "drawer_v04.s"},
    # v0.5: logs every list build (numbered) with raw controller memory; v0.4 showed one build at load only.
    "armory-drawer-v05": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer v0.5 - Build Diagnostic",
                          "readme": "armory-drawer-v05.txt", "source": "drawer_v05.s"},
    # v0.6: reads the measured hold mask (controller +0x114, L bit 13, R bit 14).
    "armory-drawer-v06": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer v0.6 - Armory Mode Test",
                          "readme": "armory-drawer-v06.txt", "source": "drawer_v06.s"},
    # v0.7: Armory mode switches the quick select to the equipment array (seven call-site hooks).
    "armory-drawer-v07": {"mod": "armory-drawer-v07", "name": "Hyrule Armory Drawer v0.7 - Armory Mode Test",
                          "readme": "armory-drawer-v07.txt", "source": "drawer_v07.s"},
    "armory-drawer-v08": {"mod": "armory-drawer-v08", "name": "Hyrule Armory Drawer v0.8 - Icons and Equip Test",
                          "readme": "armory-drawer-v08.txt", "source": "drawer_v07.s",
                          "ready": "[armory-drawer] ready: v0.8 icons and equip test"},
    "armory-drawer-v09": {"mod": "armory-drawer-v09", "name": "Hyrule Armory Drawer v0.9 - Two Rows Test",
                          "readme": "armory-drawer-v09.txt", "source": "drawer_v07.s",
                          "ready": "[armory-drawer] ready: v0.9 two rows test", "text_pages": 2},
    "armory-drawer-v091": {"mod": "armory-drawer-v091", "name": "Hyrule Armory Drawer v0.9.1 - Two Rows Test",
                           "readme": "armory-drawer-v091.txt", "source": "drawer_v07.s",
                           "ready": "[armory-drawer] ready: v0.9.1 two rows test", "text_pages": 2},
    "armory-drawer-v092": {"mod": "armory-drawer-v092", "name": "Hyrule Armory Drawer v0.9.2 - Centered Rows Test",
                           "readme": "armory-drawer-v092.txt", "source": "drawer_v07.s",
                           "ready": "[armory-drawer] ready: v0.9.2 centered rows test", "text_pages": 2},
    # Diagnostic: the filter hook only jumps to the native filter.
    "armory-drawer-pass": {"mod": "armory-drawer", "name": "Hyrule Armory Drawer - Pass-Through Diagnostic",
                           "readme": "armory-drawer-pass.txt", "source": "drawer_pass.s",
                           "ready": "[armory-drawer] ready: pass-through diagnostic (list filter unchanged)"},
}
DRAWER_CONSTANTS = {
    "DRAWER_LOG_LIMIT": 300,
    "CONTROLLER_CELL": 0x4C7EF30,   # [[main + cell]] = controller manager
    "CONTROLLER_GET": 0x3B25E00,    # (manager, index, custom mapping) -> controller
    "MASK_A": 0x120,                # controller button masks (SeqQueryControllerGetMask outputs)
    "MASK_B": 0x128,
    "L_BIT": 13,                    # SeqQueryControllerHoldMaskChecker: IsHoldLButton
    "R_BIT": 14,                    # IsHoldRButton
    "NATIVE_FILTER": 0x596AF0,      # quick-select inclusion filter
    "HOLD_MASK": 0x114,             # u32 hold mask in the controller (v0.5 capture; v0.6+)
    "NATIVE_ITEMS": 0xA6F730,       # pouch array 0 (items) container
    "NATIVE_EQUIP": 0xA6F790,       # pouch array 1 (equipment) container, same layout (v0.7+)
    "NATIVE_ENTRY": 0xA6EF20,       # (pouch, array, index) -> entry
    "NATIVE_ARRAY": 0xA6F690,       # (pouch, array) -> container
}
# Usable mask per actor (bit 0 child, bit 1 adult), as in the original game.
DRAWER_ITEMS = (("Weapon_Sword_Kokiri", 1), ("Weapon_Sword_Master", 2), ("Weapon_Sword_Giant", 2),
                ("Weapon_Sword_Biggoron", 2), ("Weapon_Sword_BrokenGiant", 2),
                ("Weapon_Shield_Deku", 1), ("Weapon_Shield_Hylian", 3), ("Weapon_Shield_Mirror", 2))
SWORD_ICON = "sword-icon"            # v0.4: rendered in game (user-confirmed); kept reproducible
SWORD_ICON_V05 = "sword-icon-v05"    # v0.5: same renderer, Item-slot scale, Sword right of Item (confirmed)
SWORD_ICON_V06 = "sword-icon-v06"    # v0.6: smaller icon, cluster shifted right, HUD of Time's HUD gate
# v0.7+: Sword and Shield in one module (src/equipment/gear_icons.s, subsdk4, the Sword IPS).
GEAR_ICON_V07 = "gear-icon-v07"
GEAR_FRAME_V08 = "gear-frame-v08"   # v0.8: Item-button frame + Y/ZL label around each icon (gear_frames.s)
ARMORY_V09 = "armory-v09"           # Hyrule Armory v0.9: v0.8 + label alpha and label-write log
ARMORY_V010 = "armory-v010"         # Direct glyph assignment with descriptor and TextBox readback
ARMORY_V1 = "armory-v1"             # Native TextBox assignment by pane name
ARMORY_LAYOUT_V1 = "armory-layout-v1"
ARMORY_GLYPH_V11 = "armory-glyph-v11"
ARMORY_SPACING_V11 = "armory-layout-v11"
# v1.2 Milestone A: Sword action prompt as a picture (pane 15 + its own replacer + romfs texture).
ARMORY_SWORD_GLYPH_PS = "armory-sword-glyph-ps"
ARMORY_SWORD_GLYPH_NIN = "armory-sword-glyph-nin"
# v1.3 Milestone B: Sword and Shield prompts, lowered to the Item label's measured height.
ARMORY_ACTION_GLYPH_PS = "armory-action-glyph-ps"
ARMORY_ACTION_GLYPH_NIN = "armory-action-glyph-nin"
# v1.3.1: v1.3 plus the init/update lock and registration grace, on a two-page module.
ARMORY_ACTION_GLYPH_V131_PS = "armory-action-glyph-v131-ps"
ARMORY_ACTION_GLYPH_V131_NIN = "armory-action-glyph-v131-nin"
# v1.3.2: v1.3.1 code; the Shield prompt plate redrawn to match the stock R2 / ZR plate.
ARMORY_ACTION_GLYPH_V132_PS = "armory-action-glyph-v132-ps"
ARMORY_ACTION_GLYPH_V132_NIN = "armory-action-glyph-v132-nin"
# v1.3.3: the PlayStation L2 rendered from the active PS5 UI font itself (same glyph family as R2).
ARMORY_ACTION_GLYPH_V133_PS = "armory-action-glyph-v133-ps"
ARMORY_ACTION_GLYPH_V133_NIN = "armory-action-glyph-v133-nin"
# v1.4: the shared L / L1 quick-select marker above the Sword-Shield gap (visual only).
ARMORY_MARKER_V14_PS = "armory-marker-v14-ps"
ARMORY_MARKER_V14_NIN = "armory-marker-v14-nin"
# v1.4.1: the marker raised, scaled and recoloured to match the stock R / R1 marker.
ARMORY_MARKER_V141_PS = "armory-marker-v141-ps"
ARMORY_MARKER_V141_NIN = "armory-marker-v141-nin"
# v1.4.2: dim squares for the measured 1.62 picture gain, 12 px squares, marker up 1 px.
ARMORY_MARKER_V142_PS = "armory-marker-v142-ps"
ARMORY_MARKER_V142_NIN = "armory-marker-v142-nin"
# v1.4.3: v1.4.2 with the Sword and Shield frames moved closer to the Item (24 px gaps).
ARMORY_SPACING_V143_PS = "armory-spacing-v143-ps"
ARMORY_SPACING_V143_NIN = "armory-spacing-v143-nin"
ARMORY_RELEASE = "armory-release"
ARMORY_RELEASE_NIN = "armory-release-nin"
ARMORY_PICTURE_KEYS = (ARMORY_SWORD_GLYPH_PS, ARMORY_SWORD_GLYPH_NIN, ARMORY_ACTION_GLYPH_PS,
                       ARMORY_ACTION_GLYPH_NIN, ARMORY_ACTION_GLYPH_V131_PS, ARMORY_ACTION_GLYPH_V131_NIN,
                       ARMORY_ACTION_GLYPH_V132_PS, ARMORY_ACTION_GLYPH_V132_NIN,
                       ARMORY_ACTION_GLYPH_V133_PS, ARMORY_ACTION_GLYPH_V133_NIN,
                       ARMORY_MARKER_V14_PS, ARMORY_MARKER_V14_NIN,
                       ARMORY_MARKER_V141_PS, ARMORY_MARKER_V141_NIN,
                       ARMORY_MARKER_V142_PS, ARMORY_MARKER_V142_NIN,
                       ARMORY_SPACING_V143_PS, ARMORY_SPACING_V143_NIN,
                       ARMORY_RELEASE, ARMORY_RELEASE_NIN)
ICON_TESTS = {
    SWORD_ICON: {"mod": "sword", "name": "Equipped Sword HUD v0.4 - Icon Rendering Test",
                 "version": "v0.4", "readme": "sword-icon.txt", "module": "HyruleSwordIconTest"},
    SWORD_ICON_V05: {"mod": "sword", "name": "Equipped Sword HUD v0.5 - Icon Position Test",
                     "version": "v0.5", "readme": "sword-icon-v05.txt", "module": "HyruleSwordIconV05"},
    SWORD_ICON_V06: {"mod": "sword", "name": "Equipped Sword HUD v0.6 - Icon Size Test",
                     "version": "v0.6", "readme": "sword-icon-v06.txt", "module": "HyruleSwordIconV06"},
    GEAR_ICON_V07: {"mod": "sword", "name": "Equipped Sword and Shield HUD v0.7 - Combined Icon Test",
                    "version": "v0.7", "readme": "gear-icon-v07.txt", "module": "HyruleGearIconV07",
                    "gear": True},
    GEAR_FRAME_V08: {"mod": "sword", "name": "Equipped Sword and Shield HUD v0.8 - Frame and Glyph Test",
                     "version": "v0.8", "readme": "gear-frame-v08.txt", "module": "HyruleGearFrameV08",
                     "gear": True, "source": "gear_frames.s"},
    ARMORY_V09: {"mod": "sword", "name": "Hyrule Armory v0.9 - Glyph Test",
                 "version": "v0.9", "readme": "armory-v09.txt", "module": "HyruleArmoryV09",
                 "gear": True, "source": "gear_frames.s", "glyph_fix": 1, "prefix": "[armory]"},
    ARMORY_V010: {"mod": "sword", "name": "Hyrule Armory v0.10 - Glyph Test",
                  "version": "v0.10", "readme": "armory-v010.txt", "module": "HyruleArmoryV010",
                  "gear": True, "source": "gear_frames.s", "glyph_fix": 3, "prefix": "[armory]"},
    ARMORY_V1: {"mod": "sword", "name": "Hyrule Armory v1.0 - Glyph Test",
                "version": "v1.0", "readme": "armory-v1.txt", "module": "HyruleArmoryV1",
                "gear": True, "source": "gear_frames.s", "glyph_fix": 2, "prefix": "[armory]"},
    ARMORY_LAYOUT_V1: {"mod": "sword", "name": "Hyrule Armory v1.0 - Layout Test",
                       "version": "v1.0", "readme": "armory-layout-v1.txt", "module": "HyruleArmoryLayoutV1",
                       "gear": True, "source": "gear_frames.s", "prefix": "[armory-layout]"},
    ARMORY_GLYPH_V11: {"mod": "sword-glyph", "name": "Hyrule Armory v1.1 - Glyph Test",
                       "version": "v1.1", "readme": "armory-glyph-v11.txt", "module": "HyruleArmoryV11",
                       "gear": True, "source": "gear_frames.s", "prefix": "[armory-glyph]"},
    ARMORY_SPACING_V11: {"mod": "sword", "name": "Hyrule Armory v1.1 - Spacing Test",
                         "version": "v1.1", "readme": "armory-layout-v11.txt", "module": "HyruleArmoryLayoutV11",
                         "gear": True, "source": "gear_frames.s", "prefix": "[armory-layout]"},
    ARMORY_SWORD_GLYPH_PS: {"mod": "sword", "name": "Hyrule Armory v1.2 - Sword Glyph Test (PlayStation)",
                            "version": "v1.2", "readme": "armory-sword-glyph-v12.txt",
                            "module": "HyruleArmoryV12", "gear": True, "source": "gear_frames.s",
                            "prefix": "[armory]", "picture_glyph": 1,
                            "prompts": {"Mod_ArmorySword": "Square"}},
    ARMORY_SWORD_GLYPH_NIN: {"mod": "sword", "name": "Hyrule Armory v1.2 - Sword Glyph Test (Nintendo)",
                             "version": "v1.2", "readme": "armory-sword-glyph-v12.txt",
                             "module": "HyruleArmoryV12", "gear": True, "source": "gear_frames.s",
                             "prefix": "[armory]", "picture_glyph": 1,
                             "prompts": {"Mod_ArmorySword": "Y"}},
    ARMORY_ACTION_GLYPH_PS: {"mod": "sword", "name": "Hyrule Armory v1.3 - Action Glyph Test (PlayStation)",
                             "version": "v1.3", "readme": "armory-action-glyph-v13.txt",
                             "module": "HyruleArmoryV13", "gear": True, "source": "gear_frames.s",
                             "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                             "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "L2"}},
    ARMORY_ACTION_GLYPH_NIN: {"mod": "sword", "name": "Hyrule Armory v1.3 - Action Glyph Test (Nintendo)",
                              "version": "v1.3", "readme": "armory-action-glyph-v13.txt",
                              "module": "HyruleArmoryV13", "gear": True, "source": "gear_frames.s",
                              "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                              "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "ZL"}},
    ARMORY_ACTION_GLYPH_V131_PS: {"mod": "sword", "name": "Hyrule Armory v1.3.1 - Action Glyph Test (PlayStation)",
                                  "version": "v1.3.1", "readme": "armory-action-glyph-v131.txt",
                                  "module": "HyruleArmoryV131", "gear": True, "source": "gear_frames.s",
                                  "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                                  "init_lock": 1, "text_pages": 2,
                                  "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "L2"}},
    ARMORY_ACTION_GLYPH_V131_NIN: {"mod": "sword", "name": "Hyrule Armory v1.3.1 - Action Glyph Test (Nintendo)",
                                   "version": "v1.3.1", "readme": "armory-action-glyph-v131.txt",
                                   "module": "HyruleArmoryV131", "gear": True, "source": "gear_frames.s",
                                   "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                                   "init_lock": 1, "text_pages": 2,
                                   "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "ZL"}},
    ARMORY_ACTION_GLYPH_V132_PS: {"mod": "sword", "name": "Hyrule Armory v1.3.2 - Action Glyph Test (PlayStation)",
                                  "version": "v1.3.2", "readme": "armory-action-glyph-v132.txt",
                                  "module": "HyruleArmoryV132", "gear": True, "source": "gear_frames.s",
                                  "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                                  "init_lock": 1, "text_pages": 2,
                                  "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "L2+"}},
    ARMORY_ACTION_GLYPH_V132_NIN: {"mod": "sword", "name": "Hyrule Armory v1.3.2 - Action Glyph Test (Nintendo)",
                                   "version": "v1.3.2", "readme": "armory-action-glyph-v132.txt",
                                   "module": "HyruleArmoryV132", "gear": True, "source": "gear_frames.s",
                                   "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                                   "init_lock": 1, "text_pages": 2,
                                   "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "ZL+"}},
    ARMORY_ACTION_GLYPH_V133_PS: {"mod": "sword", "name": "Hyrule Armory v1.3.3 - Action Glyph Test (PlayStation)",
                                  "version": "v1.3.3", "readme": "armory-action-glyph-v133.txt",
                                  "module": "HyruleArmoryV133", "gear": True, "source": "gear_frames.s",
                                  "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                                  "init_lock": 1, "text_pages": 2, "prompt_font": "equipment-ps5-font.otf",
                                  "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "Font:E046"}},
    ARMORY_ACTION_GLYPH_V133_NIN: {"mod": "sword", "name": "Hyrule Armory v1.3.3 - Action Glyph Test (Nintendo)",
                                   "version": "v1.3.3", "readme": "armory-action-glyph-v133.txt",
                                   "module": "HyruleArmoryV133", "gear": True, "source": "gear_frames.s",
                                   "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                                   "init_lock": 1, "text_pages": 2,
                                   "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "ZL+"}},
    ARMORY_MARKER_V14_PS: {"mod": "sword", "name": "Hyrule Armory v1.4 - Quick Select Marker Test (PlayStation)",
                           "version": "v1.4", "readme": "armory-marker-v14.txt",
                           "module": "HyruleArmoryV14", "gear": True, "source": "gear_frames.s",
                           "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                           "init_lock": 1, "text_pages": 2, "select_marker": 1,
                           "prompt_font": "equipment-ps5-font.otf",
                           "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "Font:E046",
                                       "Mod_ArmorySelect": "Marker:L1@font"}},
    ARMORY_MARKER_V14_NIN: {"mod": "sword", "name": "Hyrule Armory v1.4 - Quick Select Marker Test (Nintendo)",
                            "version": "v1.4", "readme": "armory-marker-v14.txt",
                            "module": "HyruleArmoryV14", "gear": True, "source": "gear_frames.s",
                            "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                            "init_lock": 1, "text_pages": 2, "select_marker": 1,
                            "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "NinZL",
                                        "Mod_ArmorySelect": "Marker:L@nin"}},
    ARMORY_MARKER_V141_PS: {"mod": "sword", "name": "Hyrule Armory v1.4.1 - Quick Select Marker Test (PlayStation)",
                            "version": "v1.4.1", "readme": "armory-marker-v141.txt",
                            "module": "HyruleArmoryV141", "gear": True, "source": "gear_frames.s",
                            "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                            "init_lock": 1, "text_pages": 2, "select_marker": 1, "marker": "_V141",
                            "prompt_font": "equipment-ps5-font.otf",
                            "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "Font:E046",
                                        "Mod_ArmorySelect": "Marker:L1@font+"}},
    ARMORY_MARKER_V141_NIN: {"mod": "sword", "name": "Hyrule Armory v1.4.1 - Quick Select Marker Test (Nintendo)",
                             "version": "v1.4.1", "readme": "armory-marker-v141.txt",
                             "module": "HyruleArmoryV141", "gear": True, "source": "gear_frames.s",
                             "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                             "init_lock": 1, "text_pages": 2, "select_marker": 1, "marker": "_V141",
                             "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "NinZL",
                                         "Mod_ArmorySelect": "Marker:L@nin+"}},
    ARMORY_MARKER_V142_PS: {"mod": "sword", "name": "Hyrule Armory v1.4.2 - Quick Select Marker Test (PlayStation)",
                            "version": "v1.4.2", "readme": "armory-marker-v142.txt",
                            "module": "HyruleArmoryV142", "gear": True, "source": "gear_frames.s",
                            "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                            "init_lock": 1, "text_pages": 2, "select_marker": 1, "marker": "_V142",
                            "prompt_font": "equipment-ps5-font.otf",
                            "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "Font:E046",
                                        "Mod_ArmorySelect": "Marker:L1@font+2"}},
    ARMORY_MARKER_V142_NIN: {"mod": "sword", "name": "Hyrule Armory v1.4.2 - Quick Select Marker Test (Nintendo)",
                             "version": "v1.4.2", "readme": "armory-marker-v142.txt",
                             "module": "HyruleArmoryV142", "gear": True, "source": "gear_frames.s",
                             "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                             "init_lock": 1, "text_pages": 2, "select_marker": 1, "marker": "_V142",
                             "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "NinZL",
                                         "Mod_ArmorySelect": "Marker:L@nin+2"}},
    ARMORY_SPACING_V143_PS: {"mod": "sword", "name": "Hyrule Armory v1.4.3 - Tight Spacing Test (PlayStation)",
                             "version": "v1.4.3", "readme": "armory-spacing-v143.txt",
                             "module": "HyruleArmoryV143", "gear": True, "source": "gear_frames.s",
                             "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                             "init_lock": 1, "text_pages": 2, "select_marker": 1, "marker": "_V142",
                             "pitch": "ARMORY_PITCH_V143",
                             "prompt_font": "equipment-ps5-font.otf",
                             "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "Font:E046",
                                         "Mod_ArmorySelect": "Marker:L1@font+2"}},
    ARMORY_SPACING_V143_NIN: {"mod": "sword", "name": "Hyrule Armory v1.4.3 - Tight Spacing Test (Nintendo)",
                              "version": "v1.4.3", "readme": "armory-spacing-v143.txt",
                              "module": "HyruleArmoryV143", "gear": True, "source": "gear_frames.s",
                              "prefix": "[armory]", "picture_glyph": 2, "glyph_y": "PROMPT_Y_V13",
                              "init_lock": 1, "text_pages": 2, "select_marker": 1, "marker": "_V142",
                              "pitch": "ARMORY_PITCH_V143",
                              "prompts": {"Mod_ArmorySword": "Y", "Mod_ArmoryShield": "NinZL",
                                          "Mod_ArmorySelect": "Marker:L@nin+2"}},
}

ICON_TESTS[ARMORY_RELEASE] = {
    **ICON_TESTS[ARMORY_SPACING_V143_PS],
    "name": "Hyrule Armory", "archive": "Hyrule Armory v1.0 (PlayStation)",
    "version": "v1.0", "readme": "armory-release.txt", "module": "HyruleArmory",
    "prompt_font": None,
    "prompts": {"Mod_ArmorySword": "Square", "Mod_ArmoryShield": "L2+",
                "Mod_ArmorySelect": "Marker:L1@drawn+2"},
}
ICON_TESTS[ARMORY_RELEASE_NIN] = {
    **ICON_TESTS[ARMORY_SPACING_V143_NIN],
    "name": "Hyrule Armory", "archive": "Hyrule Armory v1.0 (Nintendo)",
    "version": "v1.0", "readme": "armory-release-nin.txt", "module": "HyruleArmory",
}
# Armory v1.1 (keys *-v101, names kept from before the version cleanup): a frame shows the equipped sword or shield only when
# Link owns it (OWNED_HUD in gear_frames.s). The v1.0
# keys above stay byte for byte. The Xbox edition is the same executable (tools/make_armory_xbox_v11.py).
ARMORY_RELEASE_V101, ARMORY_RELEASE_NIN_V101 = "armory-release-v101", "armory-release-nin-v101"
ICON_TESTS[ARMORY_RELEASE_V101] = {**ICON_TESTS[ARMORY_RELEASE], "archive": "Hyrule Armory v1.1 (PlayStation)",
                                   "version": "v1.1", "readme": "armory-release-v101.txt", "owned_hud": True}
ICON_TESTS[ARMORY_RELEASE_NIN_V101] = {**ICON_TESTS[ARMORY_RELEASE_NIN], "archive": "Hyrule Armory v1.1 (Nintendo)",
                                       "version": "v1.1", "readme": "armory-release-nin-v101.txt", "owned_hud": True}
ARMORY_PICTURE_KEYS += (ARMORY_RELEASE_V101, ARMORY_RELEASE_NIN_V101)


def icon_layout(key):
    """Per-version placement of the icon renderer. v0.4/v0.5 values are frozen (their ZIPs must
    rebuild byte for byte); see hhs/equipment_hud.py for where each number comes from."""
    geo = equipment_hud
    if key == SWORD_ICON:
        return {"x": geo.ITEM_MOVED_X, "scale": geo.ICON_SCALE_V04, "move_item": 0, "full_gate": 0,
                "item_moved": geo.ITEM_MOVED_X}
    if key == SWORD_ICON_V05:
        return {"x": geo.SWORD_X, "scale": geo.ICON_SCALE, "move_item": 1, "full_gate": 0,
                "item_moved": geo.ITEM_MOVED_X}
    if key == SWORD_ICON_V06:
        return {"x": geo.SWORD_X + geo.CLUSTER_SHIFT, "scale": geo.ICON_SCALE_V06, "move_item": 1,
                "full_gate": 1, "item_moved": geo.ITEM_MOVED_X + geo.CLUSTER_SHIFT}
    if key == GEAR_ICON_V07:
        # Sword at the cluster's right end; the Shield starts one slot left of the stock Item and
        # then follows the live Item each frame (src/equipment/gear_icons.s place_shield).
        return {"x": geo.SWORD_X + geo.CLUSTER_SHIFT_V07, "scale": geo.ICON_SCALE_V07,
                "item_moved": geo.ITEM_MOVED_X + geo.CLUSTER_SHIFT_V07,
                "shield_x": geo.ITEM_HOME_X - geo.PITCH}
    if key in (ARMORY_LAYOUT_V1, ARMORY_GLYPH_V11, ARMORY_SPACING_V11, *ARMORY_PICTURE_KEYS):
        pitch = geo.PITCH if key in (ARMORY_LAYOUT_V1, ARMORY_GLYPH_V11) else geo.ARMORY_SPACING_PITCH
        if "pitch" in ICON_TESTS.get(key, {}):
            pitch = getattr(geo, ICON_TESTS[key]["pitch"])
        equipment_x = geo.ITEM_HOME_X - pitch
        return {"x": equipment_x, "shield_x": equipment_x, "pitch": pitch,
                "scale": geo.ITEM_SCALE, "item_moved": geo.ITEM_HOME_X,
                "icon_scale": geo.ICON_IN_FRAME, "icon_x": geo.ICON_IN_FRAME_X,
                "icon_y": geo.ICON_IN_FRAME_Y}
    if key in (GEAR_FRAME_V08, ARMORY_V09, ARMORY_V010, ARMORY_V1):
        return {"x": geo.SWORD_X + geo.CLUSTER_SHIFT_V08, "scale": geo.ITEM_SCALE,
                "item_moved": geo.ITEM_MOVED_X + geo.CLUSTER_SHIFT_V08,
                "shield_x": geo.ITEM_HOME_X - geo.PITCH, "icon_scale": geo.ICON_IN_FRAME,
                "icon_x": geo.ICON_IN_FRAME_X, "icon_y": geo.ICON_IN_FRAME_Y}
    raise KeyError(key)
ALL_PACKAGES = PACKAGES | PROBES | VISUALS | HEAP_PROBES | ICON_TESTS | EQUIP_PROBES | DRAWERS
EQUIPMENT_ACTORS = {
    "sword": ("Weapon_Sword_Kokiri", "Weapon_Sword_Master", "Weapon_Sword_Giant",
              "Weapon_Sword_Biggoron", "Weapon_Sword_BrokenGiant"),
    "shield": ("Weapon_Shield_Deku", "Weapon_Shield_Hylian", "Weapon_Shield_Mirror"),
}


def _read(*parts):
    return (SRC.joinpath(*parts)).read_text(encoding="utf-8")


def rupee_source(registry, show_max):
    return "\n".join([
        f".equ DATA_PAGE, {DATA_PAGE:#x}", f".equ RUPEE_SHOW_MAX, {int(show_max)}",
        ".equ NOTIFY_MODULE, 2", core.equates(registry, "rupee"), notify_geometry.equates(),
        _read("common", "module.s"), _read("rupee", "rupee.s"), _read("shared", "notify_relocate.s")])


def edge_source(registry):
    return "\n".join([f".equ DATA_PAGE, {DATA_PAGE:#x}", core.equates(registry, "edge"),
                      _read("common", "module.s"), _read("edge", "edge.s")])


def visual_source(registry, kind):
    evidence = registry["equipment_probe_evidence"]["game_data"]
    constants = {
        "DATA_PAGE": DATA_PAGE,
        "VISUAL_RODATA": VISUAL_RODATA,
        "NATIVE_UPDATE": core.h(registry["mods"][kind]["bridges"][f"{kind}_probe"]["native"]),
        "NATIVE_HEAP": core.h(registry["mods"][kind]["bridges"][f"{kind}_heap"]["native"]),
        "GAME_DATA": core.h(evidence["manager_indirect"]),
        "FIND_STRUCT": core.h(evidence["find_struct"]),
        "READ_MEMBER": core.h(evidence["read_string64_member"]),
        "PARENT_HASH": core.h(evidence["parent_hash"]),
        "MEMBER_HASH": core.h(evidence[f"{kind}_member_hash"]),
        **equipment_hud.constants(registry, kind),
    }
    names = "\n".join(f'    .asciz "{name}"\n    .space {31 - len(name)}'
                      for name in EQUIPMENT_ACTORS[kind])
    source = (_read("equipment", "visual.s").replace("KIND", kind.upper())
              .replace("kind-hud", f"{kind}-hud").replace("    EQUIPMENT_NAMES", names))
    return "\n".join([
        *(f".equ {name}, {value:#x}" for name, value in constants.items()),
        core.equates(registry, kind), _read("common", "module.s"), source,
    ])


def heap_probe_source(registry):
    sword = registry["mods"]["sword"]
    constants = {
        "DATA_PAGE": DATA_PAGE,
        "NATIVE_UPDATE": core.h(sword["bridges"]["sword_probe"]["native"]),
        "NATIVE_HEAP": core.h(sword["bridges"]["sword_heap"]["native"]),
        "PS_VTABLE": core.h(registry["equipment_visual_evidence"]["screen"]["player_status_vtable"]),
    }
    return "\n".join([
        *(f".equ {name}, {value:#x}" for name, value in constants.items()),
        core.equates(registry, "sword"), _read("common", "module.s"), _read("equipment", "heap_probe.s"),
    ])


def equip_probe_source(registry, key="equip-probe"):
    drawer = key in DRAWERS
    package = DRAWERS.get(key, {})
    key = package.get("mod", key)                          # registry mod (hooks, bridges, slots)
    probe = _read("equipment", "equip_probe.s")
    sync = key == "armory-sync"
    v092 = sync or key == "armory-drawer-v092"
    v091 = v092 or key == "armory-drawer-v091"
    v09 = v091 or key == "armory-drawer-v09"
    v08 = v09 or key == "armory-drawer-v08"
    v07 = v08 or key == "armory-drawer-v07"
    data_page = 0x1000 * (package.get("text_pages", 1) + 1)
    parts = [f".equ DATA_PAGE, {data_page:#x}", f".equ DRAWER, {int(drawer)}", f".equ DRAWER_V07, {int(v07)}",
             *(f".equ {name}, {value:#x}" for name, value in EQUIP_PROBE_CONSTANTS.items())]
    if drawer:
        ident = key.replace("-", "_").upper()
        probe = probe.replace("_EQUIP_PROBE_EQUIP_", f"_{ident}_EQUIP_")
        probe = probe.replace("_ARMORY_DRAWER_FILTER_", f"_{ident}_FILTER_")
        parts += [f".equ {name}, {value:#x}" for name, value in DRAWER_CONSTANTS.items()]
        rows = "\n".join(f'    .byte {mask}\n    .asciz "{name}"\n    .space {30 - len(name)}'
                         for name, mask in DRAWER_ITEMS)
    parts += [core.equates(registry, key), _read("common", "module.s"), probe]
    if package.get("owned"):
        parts.insert(0, ".equ ARMORY_OWNED, 1")
    if drawer:
        if "ready" in package:
            parts[-1] = parts[-1].replace("[armory-drawer] ready: L / L1 opens Armory mode (test build)",
                                          package["ready"])
        source = _read("equipment", package["source"]).replace("    ARMORY_ROWS", rows)
        if v08:
            # v0.8 retains the in-game-proven list code; keep v0.7 byte-identical.
            parts.insert(0, ".equ DRAWER_V08, 1")
            parts[-1] = parts[-1].replace("_ARMORY_DRAWER_V07_", "_ARMORY_DRAWER_V08_")
            parts.append(source)
            parts.append(_read("equipment", "drawer_v08.s"))
            if v09:
                parts.insert(0, "\n".join([
                    ".equ DRAWER_V09, 1",
                    ".equ GRID_BUILD_ORDER, 0x160",
                    ".equ GRID_OPEN_ORDER, 0x168",
                    ".equ GRID_DIRECTION, 0x16c",
                    ".equ GRID_LAYOUT, 0x170",
                    ".equ GRID_EQUIPPED, 0x178",
                    ".equ GRID_MARKER, 0x17c",
                    f".equ GRID_ICON_SCALE, {equipment_hud.bits(equipment_hud.ICON_IN_FRAME):#x}",
                    f".equ GRID_ICON_X, {equipment_hud.bits(equipment_hud.ICON_IN_FRAME_X):#x}",
                    f".equ GRID_ICON_Y, {equipment_hud.bits(equipment_hud.ICON_IN_FRAME_Y):#x}",
                ]))
                parts[-3] = parts[-3].replace("_ARMORY_DRAWER_V08_", "_ARMORY_DRAWER_V09_")
                if v091:
                    parts.insert(0, ".equ DRAWER_V091, 1")
                    parts[-3] = parts[-3].replace("_ARMORY_DRAWER_V09_", f"_{ident}_")
                if v092:
                    parts.insert(0, ".equ DRAWER_V092, 1")
                parts.append(_read("equipment", "drawer_v09.s"))
                if sync:
                    parts.insert(0, "\n".join((".equ ARMORY_SYNC, 1", ".equ SYNC_BLANK_SWORD, 9",
                                               ".equ SYNC_BLANK_SHIELD, 10")))
                    parts[-4] = parts[-4].replace("_ARMORY_DRAWER_V092_", f"_{ident}_")
                    parts.append(_read("equipment", "drawer_sync.s"))
        else:
            parts.append(source)
    source = "\n".join(parts)
    if v09:
        # Keystone treats ADRP's immediate as a page displacement. ADR to
        # a label reaches the same data page from either text page.
        source = re.sub(r"adrp (x\d+), DATA_PAGE\b", r"adr \1, drawer_data_page", source)
        source += "\ndrawer_text_end:\n.org DATA_PAGE - 4\n.word drawer_text_end - 0\ndrawer_data_page:\n"
    return source


def module_text(registry, key):
    """Assembled text of a package's module (used by the tests as well)."""
    if key in EQUIP_PROBES or key in DRAWERS:
        text = core.assemble(equip_probe_source(registry, key))
        if DRAWERS.get(key, {}).get("text_pages", 1) > 1:
            size, = unpack_from("<I", text, len(text) - 4)
            return text[:size]
        return text
    if key in HEAP_PROBES:
        return core.assemble(heap_probe_source(registry))
    if key in ICON_TESTS:
        return sword_icon_segments(registry, key)[0]
    if key in VISUALS:
        return visual_segments(registry, key)[0]
    if key in PROBES:
        entry = registry["mods"][key]
        evidence = registry["equipment_probe_evidence"]["game_data"]
        kind = key.split("-")[0]
        slot = key.replace("-", "_")
        ident = slot.upper()
        constants = {
            "DATA_PAGE": DATA_PAGE,
            "NATIVE_UPDATE": core.h(entry["bridges"][slot]["native"]),
            "GAME_DATA": core.h(evidence["manager_indirect"]),
            "FIND_STRUCT": core.h(evidence["find_struct"]),
            "READ_MEMBER": core.h(evidence["read_string64_member"]),
            "PARENT_HASH": core.h(evidence["parent_hash"]),
            "MEMBER_HASH": core.h(evidence[f"{kind}_member_hash"]),
            "PREFIX_LENGTH": len(f"[{kind}-hud] "),
        }
        names = "\n".join(f'    .asciz "{name}"\n    .space {31 - len(name)}'
                          for name in EQUIPMENT_ACTORS[kind])
        source = (_read("equipment", "probe.s").replace("PROBE_ID", ident)
                  .replace("PROBE_NAME", kind).replace("    EQUIPMENT_NAMES", names))
        return core.assemble("\n".join([
            *(f".equ {name}, {value:#x}" for name, value in constants.items()),
            core.equates(registry, key), _read("common", "module.s"),
            source,
        ]))
    package = PACKAGES[key]
    if package["mod"] == "rupee":
        return core.assemble(rupee_source(registry, package["show_max"]))
    if package["mod"] == "edge":
        return core.assemble(edge_source(registry))
    return core.assemble(time_module.source(registry, package["format"]))


def visual_segments(registry, key):
    # Assemble both segments together so ADRs to strings use their NSO addresses.
    image = core.assemble(visual_source(registry, key))
    text_size, = unpack_from("<I", image, VISUAL_RODATA)
    core.require(text_size < 0x1000, f"Equipment module text is {text_size} bytes.")
    return image[:text_size], image[VISUAL_RODATA:]


def sword_icon_segments(registry, key=SWORD_ICON):
    """The icon renderer (src/equipment/sword_icon.s) for one ICON_TESTS package, Sword or Shield."""
    layout = icon_layout(key)
    kind = ICON_TESTS[key]["mod"]
    visual = registry["equipment_visual_evidence"]
    mod = registry["mods"][kind]
    game_data = registry["equipment_probe_evidence"]["game_data"]
    constants = {
        "DATA_PAGE": DATA_PAGE,
        "VISUAL_RODATA": VISUAL_RODATA,
        "NATIVE_UPDATE": core.h(mod["bridges"][f"{kind}_probe"]["native"]),
        "NATIVE_HEAP": core.h(mod["bridges"][f"{kind}_heap"]["native"]),
        "GAME_DATA": core.h(game_data["manager_indirect"]),
        "FIND_STRUCT": core.h(game_data["find_struct"]),
        "READ_MEMBER": core.h(game_data["read_string64_member"]),
        "PARENT_HASH": core.h(game_data["parent_hash"]),
        "MEMBER_HASH": core.h(game_data[f"{kind}_member_hash"]),
        "ICON_X": equipment_hud.bits(layout["x"]),
        "ICON_Y": equipment_hud.bits(equipment_hud.SLOT_Y),
        "MOVE_ITEM": layout["move_item"],
        "FULL_GATE": layout["full_gate"],
        "ICON_SCALE": equipment_hud.bits(layout["scale"]),
        "ITEM_HOME": equipment_hud.bits(equipment_hud.ITEM_HOME_X),
        "ITEM_MOVED": equipment_hud.bits(layout["item_moved"]),
    }
    for group in (visual["screen"], visual["layout"], visual["layout_archive"], registry["sword_icon_evidence"]):
        constants.update((name.upper(), core.h(value)) for name, value in group.items()
                         if name not in ("about", "evidence"))
    names = "\n".join(f'    .asciz "{name}"\n    .space {31 - len(name)}'
                      for name in EQUIPMENT_ACTORS[kind])
    source = (_read("equipment", "sword_icon.s").replace("    EQUIPMENT_NAMES", names)
              .replace("[kind-icon] v0.4 ready", f"[kind-icon] {ICON_TESTS[key]['version']} ready")
              .replace("kind-icon", f"{kind}-icon").replace("kindname", kind)
              .replace("KindName", kind.title()).replace("KIND", kind.upper()))
    image = core.assemble("\n".join([
        *(f".equ {name}, {value:#x}" for name, value in constants.items()),
        core.equates(registry, kind), _read("common", "module.s"), source,
    ]))
    text_size, = unpack_from("<I", image, VISUAL_RODATA)
    core.require(text_size < 0x1000, f"{kind.title()} icon module text is {text_size} bytes.")
    return image[:text_size], image[VISUAL_RODATA:]


def gear_icon_segments(registry, key):
    """Sword and Shield icons in one module (src/equipment/gear_icons.s), on the Sword's hooks."""
    layout = icon_layout(key)
    visual = registry["equipment_visual_evidence"]
    mod_key = ICON_TESTS[key]["mod"]
    sword = registry["mods"][mod_key]
    game_data = registry["equipment_probe_evidence"]["game_data"]
    bits = equipment_hud.bits
    constants = {
        "DATA_PAGE": DATA_PAGE,
        "VISUAL_RODATA": VISUAL_RODATA,
        "NATIVE_UPDATE": core.h(sword["bridges"]["sword_probe"]["native"]),
        "NATIVE_HEAP": core.h(sword["bridges"]["sword_heap"]["native"]),
        "GAME_DATA": core.h(game_data["manager_indirect"]),
        "FIND_STRUCT": core.h(game_data["find_struct"]),
        "READ_MEMBER": core.h(game_data["read_string64_member"]),
        "PARENT_HASH": core.h(game_data["parent_hash"]),
        "SWORD_MEMBER": core.h(game_data["sword_member_hash"]),
        "SHIELD_MEMBER": core.h(game_data["shield_member_hash"]),
        "SWORD_X": bits(layout["x"]),
        "SHIELD_X": bits(layout["shield_x"]),
        "ICON_Y": bits(equipment_hud.SLOT_Y),
        "ICON_SCALE": bits(layout["scale"]),
        "ITEM_HOME": bits(equipment_hud.ITEM_HOME_X),
        "ITEM_MOVED": bits(layout["item_moved"]),
        "ITEM_PITCH": bits(layout.get("pitch", equipment_hud.PITCH)),
    }
    if "icon_scale" in layout:                                   # v0.8+: Item-button frame
        constants["GLYPH_FIX"] = ICON_TESTS[key].get("glyph_fix", 0)
        constants["REORDERED"] = int(key in (ARMORY_LAYOUT_V1, ARMORY_GLYPH_V11, ARMORY_SPACING_V11,
                                             *ARMORY_PICTURE_KEYS))
        constants["PICTURE_GLYPH"] = ICON_TESTS[key].get("picture_glyph", 0)
        constants["INIT_LOCK"] = ICON_TESTS[key].get("init_lock", 0)
        constants["INIT_SPIN"] = 0x20000         # lock attempts before init gives up (well under 1 ms)
        constants["SELECT_MARKER"] = ICON_TESTS[key].get("select_marker", 0)
        constants["OWNED_HUD"] = int(ICON_TESTS[key].get("owned_hud", False))   # (Armory v1.1: only owned gear in a frame)
        if constants["OWNED_HUD"]:
            constants["POUCH_CELL"] = 0x4C7E0D0    # [[main + cell]] the pouch system object
            constants["OWNED_COUNT"] = 0x5963E0    # (pouch, &name, 1, 0) -> owned count, the native list filter's
        variant = ICON_TESTS[key].get("marker", "")
        # Over the Sword-Shield gap: half the pitch in Sword-button units (v1.4-v1.4.2: 320).
        constants["MARKER_X"] = bits(layout.get("pitch", equipment_hud.ARMORY_SPACING_PITCH) / 2
                                     / equipment_hud.ITEM_SCALE)
        for axis in ("Y", "SX", "SY"):
            constants[f"MARKER_{axis}"] = bits(getattr(equipment_hud, f"MARKER_{axis}{variant}"))
        constants["UNSEEN_LIMIT"] = 600          # frames a built screen may stay unregistered
        constants["GLYPH_Y"] = bits(getattr(equipment_hud, ICON_TESTS[key].get("glyph_y", "LABEL_Y")))
        constants["SEED_GLYPHS"] = int(key == ARMORY_GLYPH_V11)
        if key == ARMORY_GLYPH_V11:
            constants["NATIVE_LAYOUT_MSG"] = core.h(sword["bridges"]["armory_text"]["native"])
        constants.update({"FRAME_SCALE": bits(layout["scale"]), "ICON_SCALE": bits(layout["icon_scale"]),
                          "ICON_OFF_X": bits(layout["icon_x"]), "ICON_OFF_Y": bits(layout["icon_y"])})
        constants.update((name.upper(), core.h(value) if isinstance(value, str) else value)
                         for name, value in visual["glyph"].items() if name != "evidence")
    for group in (visual["screen"], visual["layout"], visual["layout_archive"], registry["sword_icon_evidence"]):
        constants.update((name.upper(), core.h(value)) for name, value in group.items()
                         if name not in ("about", "evidence"))

    def names(kind):
        return "\n".join(f'    .asciz "{name}"\n    .space {31 - len(name)}' for name in EQUIPMENT_ACTORS[kind])
    source = (_read("equipment", ICON_TESTS[key].get("source", "gear_icons.s"))
              .replace("    SWORD_NAMES", names("sword")).replace("    SHIELD_NAMES", names("shield"))
              .replace("[gear-hud] v0.0 ready", f"[gear-hud] {ICON_TESTS[key]['version']} ready")
              .replace("[gear-hud]", ICON_TESTS[key].get("prefix", "[gear-hud]")))
    pages = ICON_TESTS[key].get("text_pages", 1)
    if pages != 1:                               # text pages, then rodata, then data
        constants["DATA_PAGE"] = 0x1000 * (pages + 1)
        constants["VISUAL_RODATA"] = 0x1000 * pages + 0x100
    rodata_at = constants["VISUAL_RODATA"]
    equates = core.equates(registry, mod_key)
    if mod_key == "sword-glyph":
        for hook_name in ("UI_UPDATE", "HEAP"):
            equates = equates.replace(f"SWORD_GLYPH_{hook_name}", f"SWORD_{hook_name}")
    image = core.assemble("\n".join([
        *(f".equ {name}, {value:#x}" for name, value in constants.items()),
        equates, _read("common", "module.s"), source,
    ]))
    text_size, = unpack_from("<I", image, rodata_at)
    core.require(text_size < 0x1000 * pages, f"Sword and Shield icon module text is {text_size} bytes.")
    return image[:text_size], image[rodata_at:]


def build_files(registry, key, plate):
    """{path inside the mod folder: bytes} for one package."""
    if key in EQUIP_PROBES or key in DRAWERS:
        package = (EQUIP_PROBES | DRAWERS)[key]
        mod = registry["mods"][package["mod"]]
        text_pages = package.get("text_pages", 1)
        return {
            f"exefs/{registry['game']['build_id']}.ips": core.mod_patch(registry, package["mod"]),
            f"exefs/{mod['subsdk']}": core.nso_module(module_text(registry, key), mod["module_name"],
                                                      data_address=0x1000 * (text_pages + 1),
                                                      text_pages=text_pages),
            "README.txt": (core.ROOT / "readme" / package["readme"]).read_text(encoding="utf-8")
                          .replace("\n", "\r\n").encode("utf-8"),
        }
    if key in HEAP_PROBES:
        mod = registry["mods"]["sword"]
        return {
            f"exefs/{registry['game']['build_id']}.ips": core.mod_patch(registry, "sword"),
            f"exefs/{mod['subsdk']}": core.nso_module(module_text(registry, key), "HyruleSwordHeapProbe",
                                                      data_address=DATA_PAGE),
            "README.txt": ("READ-ONLY DIAGNOSTIC - no HUD changes. Lichii build 177, v131072.\r\n"
                           "Logs the PlayerStatus screen's heap sizes as '[sword-hud] INIT/LOAD/HUD/OPEN' lines\r\n"
                           "in Lichii's log/eden_log.txt. Disable both Equipped Sword/Shield v0.1 Visual Test\r\n"
                           "add-ons and any other subsdk4 add-on first. Load a save, open and close the pause menu\r\n"
                           "once, then quit and send the log lines.\r\n").encode(),
        }
    if key in ICON_TESTS:
        package = ICON_TESTS[key]
        kind = package["mod"]
        segments = gear_icon_segments if package.get("gear") else sword_icon_segments
        text, rodata = segments(registry, key)
        files = {
            f"exefs/{registry['game']['build_id']}.ips": core.mod_patch(registry, kind),
            f"exefs/{registry['mods'][kind]['subsdk']}": core.nso_module(
                text, package["module"], rodata_tail=rodata,
                **({"text_pages": package["text_pages"], "data_address": 0x1000 * (package["text_pages"] + 1)}
                   if package.get("text_pages", 1) != 1 else {})),
            "README.txt": (core.ROOT / "readme" / package["readme"]).read_text(encoding="utf-8")
                          .replace("\n", "\r\n").encode("utf-8"),
        }
        if package.get("prompts"):                       # original prompt art, game dictionary 1
            from . import armory_textures
            analysis = Path(plate).parent if plate else Path(__import__("os").environ.get("HHS_ANALYSIS") or (core.ROOT.parent / ".hud-analysis"))
            zdict = armory_textures.game_dictionary(analysis)
            font = analysis / package["prompt_font"] if package.get("prompt_font") else None
            for name, kind_art in package["prompts"].items():
                files.update(armory_textures.texture_files(name, kind_art, zdict, font))
        return files
    if key in VISUALS:
        mod = registry["mods"][key]
        package = VISUALS[key]
        text, rodata = visual_segments(registry, key)
        readme = (core.ROOT / "readme" / package["readme"]).read_text(encoding="utf-8")
        title = package["name"].upper()
        other = "shield" if key == "sword" else "sword"
        readme = (readme.replace("{TITLE}", title).replace("{UNDERLINE}", "=" * len(title))
                  .replace("{NAME}", package["name"]).replace("{SUBSDK}", mod["subsdk"])
                  .replace("{KIND}", key.title()).replace("{kind}", key)
                  .replace("{OTHER}", other.title())
                  .replace("{PROBE}", PROBES[f"{key}-probe"]["name"])
                  .replace("{BUTTON_N}", "Y" if key == "sword" else "ZL")
                  .replace("{BUTTON_P}", "Square" if key == "sword" else "L2")
                  .replace("{BUTTON}", "Y / Square" if key == "sword" else "ZL / L2"))
        return {
            f"exefs/{registry['game']['build_id']}.ips": core.mod_patch(registry, key),
            f"exefs/{mod['subsdk']}": core.nso_module(text, mod["module_name"], rodata_tail=rodata,
                                                      data_address=DATA_PAGE, bss_size=VISUAL_BSS),
            "README.txt": readme.replace("\n", "\r\n").encode("utf-8"),
        }
    if key in PROBES:
        mod = registry["mods"][key]
        return {
            f"exefs/{registry['game']['build_id']}.ips": core.mod_patch(registry, key),
            f"exefs/{mod['subsdk']}": core.nso_module(module_text(registry, key), mod["module_name"]),
            "README.txt": ("Development diagnostic for the registered v131072 executable.\r\n"
                           "Logs changes to GameData while the gameplay HUD is open.\r\n"
                           "This build has no on-screen HUD. Use a disposable Lichii profile.\r\n").encode(),
        }
    package = PACKAGES[key]
    mod = registry["mods"][package["mod"]]
    if package["mod"] == "time":
        module = time_module.module(registry, plate, package["format"])
    else:
        module = core.nso_module(module_text(registry, key), mod["module_name"], data_address=DATA_PAGE)
    readme = (core.ROOT / "readme" / package["readme"]).read_text(encoding="utf-8")
    title = package["name"].upper()
    readme = (readme.replace("{TITLE}", title).replace("{UNDERLINE}", "=" * len(title))
              .replace("{NAME}", package["name"]).replace("{LABEL}", package["label"])
              .replace("{SUBSDK}", mod["subsdk"]))
    for marker, wanted in (("[12H]", package.get("format") == 12), ("[24H]", package.get("format") == 24),
                           ("[MAX]", package.get("show_max") == 1), ("[ONLY]", package.get("show_max") == 0)):
        readme = "\n".join(line.replace(marker + " ", "") for line in readme.split("\n")
                           if wanted or not line.startswith(marker))
    return {
        f"exefs/{registry['game']['build_id']}.ips": core.mod_patch(registry, package["mod"]),
        f"exefs/{mod['subsdk']}": module,
        "README.txt": readme.replace("\n", "\r\n").encode("utf-8"),
    }
