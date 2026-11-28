"""Shared notification geometry for Always-On Rupee Counter and HUD of Time.

Both mods assemble the same notify_relocate.s with the constants generated here,
so either mod alone, or both together, write identical absolute pane values.
Two copies running in the same frame are therefore idempotent and order-free.

Units are the game's HUD design space: 3840 x 2160, origin at screen centre,
+Y up (UIL canvas at Location_00/SaveLoadIcon_00 header +0x2F8 = 3840, 2160).

Evidence for every native value is in NOTIFICATION_LAYOUTS.md.
"""

from struct import pack, unpack

# --- The bottom slot of the custom HUD stack -------------------------------
# Rupee-only, Time-only (Time drops 110 units into the Rupee slot) and
# Rupee+Time (Time above Rupee) all have their bottom-most element in the same
# slot: the 646 x 102 number plate at 0.85 scale, left edge on the hearts margin.
PLATE_LEFT = -1754.0             # rupee_hud_v05.s set_pane comment / screenshots
PLATE_LEFT_EDGES = -2412.0       # with Edge-to-Edge Ultrawide HUD (flag 0x4E9FF40)
# Icon column: the clock's sun/moon centre sits over the Rupee gem, 235 units right
# of the left HUD anchor N_ScaleL_00 (-1920, or -2578 with Edge-to-Edge); see
# Hyrule Timekeeper/hud_geometry.py CX and its 3440x1440 gem measurement (158 px).
ICON_CENTRE_X = -1920.0 + 235.0
ICON_CENTRE_X_EDGES = -2578.0 + 235.0
PLATE_CENTRE_Y = -925.0
PLATE_HEIGHT = 102.0 * 0.85
PLATE_BOTTOM = PLATE_CENTRE_Y - PLATE_HEIGHT / 2          # -968.35

# --- Auto-Save (SaveLoadIcon_00) -------------------------------------------
# N_InOut_00 is at (-1720, -938) in the text variant ("EnableText" frame 1) and
# at (+1740, -938) in the icon-only variant (frame 0). Its content, in N_InOut_00
# space: Pa_Load_00 icon centred at (2, 2), 96 x 96 (128 px icon at 0.75), and
# T_Text_00 left-origin at (56, 4), 72 high. Bounding box: x >= -46, y in [-46, 50].
SAVE_NATIVE_X = -1720.0
SAVE_NATIVE_Y = -938.0
SAVE_ICON_X = 2.0                # Pa_Load_00 (the loading circle) centre in N_InOut_00
SAVE_CONTENT_LEFT = -46.0
SAVE_CONTENT_TOP = 50.0
SAVE_CONTENT_BOTTOM = -46.0

# Adjustable: the one spacing constant and the group scale. 0.85 matches the
# Rupee counter and clock plate scale; at 1.0 there is no room between the plate
# and the bottom screen edge (content would reach y = -1080).
SAVE_GAP = 16.0
SAVE_SCALE = 0.85

# --- Current Location (Location_00, small "Size" variant) -------------------
# N_SmallDisplay_00 natively sits at (-1720, -760). T_Small_00 is left-aligned
# (text record alignment 0, pane origin 0x49), so the visible name starts at
# N_SmallDisplay_00.x and runs right by the text width.
LOC_NATIVE_X = -1720.0
LOC_NATIVE_Y = -760.0
LOC_Y = 900.0                    # top band, level with the hearts row (~+925)
# X is computed at runtime: -(measured width) / 2, where the width is T_Small_00's
# draw rect at pane +0x8C (949.5 and 1300.0 logged in the 2026-11-11 test round;
# the box caps it at 1300). T_Small_00 sits at local x 0 (RegionType animates y).


def save_target(edges):
    """Where N_InOut_00 should end up, and the RootPane translate that puts it there."""
    s = SAVE_SCALE
    # The loading circle shares the sun/moon and Rupee-gem column (user request
    # after the first in-game test: the left-edge alignment sat ~28 units left).
    x = (ICON_CENTRE_X_EDGES if edges else ICON_CENTRE_X) - SAVE_ICON_X * s
    y = PLATE_BOTTOM - SAVE_GAP - SAVE_CONTENT_TOP * s
    # RootPane is never animated; child world = root_t + s * child_local.
    return (x, y), (x - s * SAVE_NATIVE_X, y - s * SAVE_NATIVE_Y)


def f32(value):
    return unpack("<I", pack("<f", value))[0]


def equates():
    (_, _), (rx, ry) = save_target(False)
    (_, _), (rxe, _) = save_target(True)
    values = {
        "NR_SAVE_NATIVE_X": SAVE_NATIVE_X,
        "NR_SAVE_ROOT_X": round(rx, 1),
        "NR_SAVE_ROOT_X_EDGES": round(rxe, 1),
        "NR_SAVE_ROOT_Y": round(ry, 1),
        "NR_SAVE_SCALE": SAVE_SCALE,
        "NR_LOC_Y": LOC_Y,
    }
    lines = []
    for name, value in values.items():
        bits = f32(value)
        lines.append(f".equ {name}_HI, {bits >> 16:#x}\n.equ {name}_LO, {bits & 0xffff:#x}\n")
    return "".join(lines)


def report():
    for edges in (False, True):
        (x, y), (rx, ry) = save_target(edges)
        s = SAVE_SCALE
        top, bottom = y + SAVE_CONTENT_TOP * s, y + SAVE_CONTENT_BOTTOM * s
        print(f"edges={edges}: N_InOut_00 -> ({x:.1f}, {y:.1f}); RootPane t=({rx:.1f}, {ry:.1f}) "
              f"s={s}; content y {bottom:.1f}..{top:.1f}; gap above {PLATE_BOTTOM - top:.1f}, "
              f"bottom margin {bottom + 1080:.1f}")


if __name__ == "__main__":
    report()
    print(equates())
