/* (hhs) Hyrule HUD Suite on Longshot, core: the Auto-Save ("Saving") and Current Location relocation, and the layout log.

   hhs_notify_tick is the Lichii suite's shared notify_relocate.s (Hyrule HUD Suite src/shared/), in C, with the same
   targets (host/hhs_notify_geometry.h, generated from src/shared/notify_geometry.py). Like Lichii, it runs only while the
   Always-On Rupee Counter or HUD of Time is installed (each calls it from its UI hook), every write is an absolute value,
   so two calls in one frame give the same result in either order:
   - Auto-Save, SaveLoadIcon_00: while its "Saving" text variant shows (N_InOut_00 at x -1720, set by the native
     EnableText animation), RootPane (never animated) gets scale 0.85 and the translate that lands the group under the
     bottom HUD plate, its loading circle in the sun / Rupee-gem column; otherwise RootPane is put back only if it holds
     our values. Fades and timing stay native. The side shift (Lichii: Edge-to-Edge's; here Longshot's HUD planner's) is
     taken off X, as on Lichii.
   - Current Location, Location_00: N_SmallDisplay_00 (the small area name, only its alpha is animated) goes to the top
     centre: x = -(T_Small_00's measured text width) / 2, y = 900. The large title card stays native.
   hhs_layout_tick (HOS_HHS_LAYOUT_LOG=0 turns it off): about once a second, where the HUD's panes really are, local and
   drawn (final transform), for the Lichii parity check. Reads only. */
#include "hhs.h"
#include "hhs_notify_geometry.h"
#include <stdio.h>
#include <string.h>

enum {
    FIND_SAVELOAD = 0xBAE240,   /* typed FindScreen<SaveLoadIcon>(manager, hash) */
    FIND_LOCATION = 0xBAD700,   /* typed FindScreen<Location> */
    FIND_NUMDISPLAY = 0xFEDDE0, /* typed FindScreen<NumDisplay> */
};
#define HASH_SAVELOAD 0x8BF6272FULL   /* Murmur3("SaveLoadIcon_00") */
#define HASH_LOCATION 0x62FEDC9BULL   /* Murmur3("Location_00") */
#define HASH_NUMDISPLAY 0x3E737418ULL

extern volatile LONG64 hos_present_count;   /* host/display.c: the game's presents */
float hos_wide_ui_side_shift(void);         /* host/hos_wide_ui.c (the suite's accessors there) */
float hos_wide_ui_vertical_shift(void);     /* (core 6) its top / bottom move, logged only: 0 at 16:9 and wider */

static uint64_t n_inout, n_root, n_small, n_names[8];
static SRWLOCK lock = SRWLOCK_INIT;

static void names(void) {
    if (n_inout) return;
    n_root = hhs_guest_copy("RootPane");
    n_small = hhs_guest_copy("N_SmallDisplay_00");
    static const char *const show[8] = {"N_ScaleL_00", "Pa_HeartGauge_00", "N_Timekeeper_00", "P_TkBase_00",
                                        "T_Timekeeper_00", "N_NumDisplayFirst_00", "N_InOut_00", "RootPane"};
    for (int i = 0; i < 8; i++) n_names[i] = hhs_guest_copy(show[i]);
    n_inout = hhs_guest_copy("N_InOut_00");
}

static float side_shift(void) {
    const float s = hos_wide_ui_side_shift();
    return s == s ? s : 0.0f;
}

static uint64_t pane(Ctx *c, uint64_t screen, uint64_t name) {
    const uint64_t lay = screen ? hhs_u64(screen + 0x28) : 0;
    return lay ? hhs_call(c, HHS_FIND_PANE, lay, name) : 0;
}

static void notify(Ctx *c, uint64_t screens) {
    /* ---- Auto-Save ---- */
    const uint64_t sl = hhs_call(c, FIND_SAVELOAD, screens, HASH_SAVELOAD);
    if (sl) {
        const uint64_t inout = pane(c, sl, n_inout), root = pane(c, sl, n_root);
        if (inout && root) {
            const float x = HHS_NR_SAVE_ROOT_X - side_shift();   /* the left HUD edge moved out by the shift */
            const uint32_t ours = hhs_f32_bits(x), scale = hhs_f32_bits(HHS_NR_SAVE_SCALE);
            if (hhs_u32(inout + 0x6c) == hhs_f32_bits(HHS_NR_SAVE_NATIVE_X)) {   /* the text variant */
                hhs_store32(root + 0x60, scale);   /* RootPane scale X/Y (as the Rupee counter does) */
                hhs_store32(root + 0x64, scale);
                hhs_call_xy(c, HHS_SET_TRANSLATE, root, x, HHS_NR_SAVE_ROOT_Y);
            } else if (hhs_u32(root + 0x6c) == ours) {   /* icon-only or animated: native unless ours */
                hhs_store32(root + 0x60, 0x3f800000u);
                hhs_store32(root + 0x64, 0x3f800000u);
                hhs_call_xy(c, HHS_SET_TRANSLATE, root, 0.0f, 0.0f);
            }
        }
    }
    /* ---- Current Location ---- */
    const uint64_t loc = hhs_call(c, FIND_LOCATION, screens, HASH_LOCATION);
    const uint64_t text = loc ? hhs_u64(loc + 0x2d8) : 0;   /* T_Small_00, stored by the screen's constructor */
    if (text) {
        const uint64_t small = pane(c, loc, n_small);
        if (small) hhs_call_xy(c, HHS_SET_TRANSLATE, small, -0.5f * hhs_bits_f32(hhs_u32(text + 0x8c)), HHS_NR_LOC_Y);
    }
}

void hhs_notify_tick(Ctx *c, uint64_t screens) {
    static volatile LONG64 last = -1;
    if (!screens) return;
    AcquireSRWLockExclusive(&lock);
    names();
    const LONG64 now = hos_present_count;
    if (now != last) {   /* (once a presented frame, whichever suite mod calls first) */
        last = now;
        notify(c, screens);
    }
    ReleaseSRWLockExclusive(&lock);
}

/* ---- the layout log ---------------------------------------------------------------------------------------------- */
static void put_pane(char *line, size_t cap, int *n, const char *label, uint64_t p) {
    if (!p) { *n += snprintf(line + *n, cap - *n, " %s=-", label); return; }
    *n += snprintf(line + *n, cap - *n, " %s=L(%.1f,%.1f)s(%.3f,%.3f) D(%.1f,%.1f)s(%.3f,%.3f) wh(%.1f,%.1f)", label,
                   (double)hhs_bits_f32(hhs_u32(p + 0x6c)), (double)hhs_bits_f32(hhs_u32(p + 0x70)),
                   (double)hhs_bits_f32(hhs_u32(p + 0x60)), (double)hhs_bits_f32(hhs_u32(p + 0x64)),
                   (double)hhs_bits_f32(hhs_u32(p + 0x4c)), (double)hhs_bits_f32(hhs_u32(p + 0x50)),
                   (double)hhs_bits_f32(hhs_u32(p + 0x28)), (double)hhs_bits_f32(hhs_u32(p + 0x38)),
                   (double)hhs_bits_f32(hhs_u32(p + 0x58)), (double)hhs_bits_f32(hhs_u32(p + 0x5c)));
}

void hhs_layout_tick(Ctx *c, uint64_t screens) {
    static int on = -1;
    static volatile LONG64 next_ns;
    if (on < 0) on = hhs_env_on("HOS_HHS_LAYOUT_LOG");
    if (!on || !screens) return;
    const int64_t now = hos_now_ns(), due = next_ns;
    if (now < due || InterlockedCompareExchange64(&next_ns, now + 1000000000LL, due) != due) return;
    AcquireSRWLockExclusive(&lock);
    names();
    char line[2048];
    int n = snprintf(line, sizeof line, "[hhs:layout] shift=%.0f vshift=%.0f hud=%d", (double)side_shift(),
                     (double)hos_wide_ui_vertical_shift(), hhs_hud_visible(c, screens));
    const uint64_t ps = hhs_call(c, HHS_FIND_PLAYER_STATUS, screens, HHS_PLAYER_STATUS_HASH);
    static const char *const labels[5] = {"anchor", "hearts", "clockgroup", "clockplate", "clocktext"};
    for (int i = 0; i < 5 && n < (int)sizeof line - 200; i++) put_pane(line, sizeof line, &n, labels[i], ps ? pane(c, ps, n_names[i]) : 0);
    const uint64_t nd = hhs_call(c, FIND_NUMDISPLAY, screens, HASH_NUMDISPLAY);
    if (n < (int)sizeof line - 200) put_pane(line, sizeof line, &n, "rupee", nd ? pane(c, nd, n_names[5]) : 0);
    const uint64_t sl = hhs_call(c, FIND_SAVELOAD, screens, HASH_SAVELOAD);
    if (n < (int)sizeof line - 200) put_pane(line, sizeof line, &n, "save_inout", sl ? pane(c, sl, n_names[6]) : 0);
    if (n < (int)sizeof line - 200) put_pane(line, sizeof line, &n, "save_root", sl ? pane(c, sl, n_names[7]) : 0);
    const uint64_t loc = hhs_call(c, FIND_LOCATION, screens, HASH_LOCATION);
    if (n < (int)sizeof line - 200) put_pane(line, sizeof line, &n, "location", loc ? pane(c, loc, n_small) : 0);
    ReleaseSRWLockExclusive(&lock);
    hos_log("%s", line);
}
