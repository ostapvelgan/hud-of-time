/* (hhs) Hyrule HUD Suite on Longshot: HUD of Time (variant: host/hhs_time_config.h).

   The Lichii module (Hyrule HUD Suite src/time/hud.s + probe.s, v1.3) in C, line for line in its layout work:
   - hhs_time_layout, at the layout builder call main+0x43a3e8 (bl main+0x43a6f0): when the game builds PlayerStatus_00, it
     builds it from a cloned descriptor with the clock group, the clock text, 12 sun and 20 moon shapes and the two plate
     pictures added (one of four process-lifetime slots of eight pages, guest memory), then puts the original back.
   - hhs_time_ui, at the UI manager update's call main+0x340a498 (bl main+0x444e60): the native call, then the clock: the
     group follows the left HUD anchor (N_ScaleL_00), stacked above the Always-On Rupee Counter or moved down 110 units to
     its place without it; the text shows the game's time; sun / moon / plate follow the day phase and the HUD gate.
   Differences from Lichii: all memory is guest memory from hos_sys_alloc; the plate's records come from the player's own
   PaNumDisplay_00.buil at build time (nx2/hhs_gen_time.py -> host/hhs_time_plate_gen.h); the Auto-Save / Location
   relocation (notify_relocate.s) is not part of this port yet.
   HOS_HHS_TIME=0 turns it off. Log: "[hhs:time] ...". */
#include "hhs.h"
#include "hhs_time_config.h"     /* HHS_TIME_24H, HHS_TIME_VARIANT */
#include "hhs_time_geometry.h"   /* hhs_time_geom, HHS_TIME_SUN_PANES, HHS_TIME_MOON_PANES, offsets */
#include <stdio.h>
#include <string.h>
/* Made at build time from the player's own game files (nx2/hhs_gen_time.py); until then the installer's placeholder (ready 0).
   Included always, never through __has_include: Longshot 3.0 keys a host object by the headers its last compile read (its
   depfile), so a header that was absent then would not make the object compile again once it is made. */
#include "hhs_time_plate_gen.h"
#ifndef HHS_TIME_PLATE_READY
#define HHS_TIME_PLATE_READY 0
static const unsigned char hhs_time_plate_blob[1] = {0};
#endif

void f_80464e60(Ctx *c);   /* the lifted callee at main+0x340a498 (main+0x444e60) */
void f_8045a6f0(Ctx *c);   /* the lifted layout builder (main+0x43a6f0) */

enum {
    GROUP_INDEX = 33, CLOCK_INDEX = GROUP_INDEX + 3, ANCHOR = 3,   /* N_ScaleL_00, the left HUD anchor */
    SUN_PANES = HHS_TIME_SUN_PANES, MOON_PANES = HHS_TIME_MOON_PANES, ICON_PANES = SUN_PANES + MOON_PANES,
    PICTURE_PANES = ICON_PANES + 2, TOTAL_PANES = CLOCK_INDEX + 1 + ICON_PANES,
    SLOTS = 4, SLOT_SIZE = 0x8000,
    /* offsets in a slot's second page (x27 in hud.s) */
    CLONE_PANE = 0x000, CLONE_TEXT = 0x050, CLONE_ICONS = 0x100, CLONE_GROUP = 0xa10, CLONE_ROOT = 0xa60, CLONE_ALL = 0xab0,
    CLONE_STATE = 0xf00, CLONE_SOURCE = 0xf20,
    /* offsets in its third page */
    CLONE_PLATE = 0x200, CLONE_MATERIAL_SIDE = 0x700, CLONE_ICON_PICTURES = 0x800,
    HASH64 = 0xE9F190,          /* native 64-bit pane hash (name, length) */
    SET_TEXT = 0x439520,        /* (text pane, &{text, length, 0, -1}, 0) */
    SET_VISIBLE = 0x20AEA0,     /* (pane, visible) */
    WORLD_CELL = 0x4E7EAB0,     /* [cell] world; +0x578 clock: vtable +0x30 seconds, +0x38 day phase */
};
#define UIL_MAGIC 0x004C4955u   /* "UIL\0" */

static uint64_t g_slots, g_times, g_names, g_normal, g_empty, g_group_name, g_clock_name, g_scratch;
static SRWLOCK lock = SRWLOCK_INIT;
static int on = -1;

static uint32_t geom_u(uint32_t off) { uint32_t u; memcpy(&u, hhs_time_geom + off, 4); return u; }

static int time_on(void) {
    if (on < 0) {
        int v = hhs_env_on("HOS_HHS_TIME");
        if (v && !HHS_TIME_PLATE_READY) {
            hos_log("[hhs:time] the clock plate's data was not made at build time (no game files then): HUD of Time stays off. "
                    "Build the game again.");
            v = 0;
        }
        on = v;
        hos_log("[hhs:time] HUD of Time (%s) %s (HOS_HHS_TIME)", HHS_TIME_VARIANT, on ? "on" : "off");
    }
    return on;
}

/* once: the slots, the 1440 minute strings (12 bytes each: the renderer keeps the pointer) and the names, in guest memory */
static int setup(void) {
    if (g_slots) return 1;
    char times[24 * 60 * 12];
    memset(times, 0, sizeof times);
    for (int m = 0; m < 24 * 60; m++) {
        const int h = m / 60, mi = m % 60;
        if (HHS_TIME_24H) snprintf(times + 12 * m, 12, "%02d:%02d", h, mi);
        else snprintf(times + 12 * m, 12, "%d:%02d %s", h % 12 ? h % 12 : 12, mi, h < 12 ? "AM" : "PM");
    }
    g_times = hhs_guest_bytes(times, sizeof times);
    g_names = hhs_guest_bytes(hhs_time_geom + HHS_TIME_GEOM_NAMES, 12 * PICTURE_PANES);
    g_normal = hhs_guest_copy("Normal");
    g_empty = hhs_guest_copy("");
    g_group_name = hhs_guest_copy("N_Timekeeper_00");
    g_clock_name = hhs_guest_copy("T_Timekeeper_00");
    g_scratch = hos_sys_alloc(32, 16);   /* the set-text argument block */
    g_slots = hos_sys_alloc(SLOTS * SLOT_SIZE, SLOT_SIZE);
    hos_log("[hhs:time] slots at %#llx, minute strings at %#llx", (unsigned long long)g_slots, (unsigned long long)g_times);
    return 1;
}

/* x22 checks (hud.s construct_layout): the target PlayerStatus_00 descriptor of build e0f3ccfa */
static int is_player_status(uint64_t d) {
    if (hhs_u32(d) != UIL_MAGIC) return 0;
    const uint64_t name = hhs_u64(d + 0x18);
    char n[16];
    if (name < 0x10000 || !hos_guest_range(name, 16)) return 0;
    memcpy(n, hos_guest_range(name, 16), 16);
    if (memcmp(n, "PlayerStatus_00\0", 16)) return 0;
    if (hhs_u32(d + 0x38) != GROUP_INDEX || hhs_u32(d + 0x58) != 12 || hhs_u32(d + 0x98) != 2 || hhs_u32(d + 0x78) != 10 ||
        hhs_u32(d + 0x138) != 36 || hhs_u32(d + 0x1d0) != 9 || hhs_u32(d + 0x1d4) != 16 || hhs_u32(d + 0x210) != 12 ||
        hhs_u32(d + 0x214) != 4)
        return 0;
    const uint64_t p = hhs_u64(d + 0x28);
    if (!p || hhs_u32(hhs_u64(p + 13 * 8) + 0x38) != 0x02555089u) return 0;   /* P_PageIcon_00, an untextured picture */
    if (hhs_u32(hhs_u64(p + 15 * 8) + 0x38) != 0x02555109u) return 0;          /* T_ShortCut_00 */
    return 1;
}

/* append_layout_table: copy each of the table's three columns, then append the new column values from the entries (40-byte
   records: +0 name, +8 hash, +16/+24/+32 record pointers); column 0 takes field 0, column 1 `field`, column 2 field 8 */
static void append_table(uint64_t hdr, uint64_t *next, uint32_t n, uint64_t entries, uint32_t field) {
    const uint32_t count = hhs_u32(hdr + 0x18);
    for (int k = 0; k < 3; k++) {
        const uint64_t orig = hhs_u64(hdr + 8 * k);
        hhs_store64(hdr + 8 * k, *next);
        hhs_copy(*next, orig, 8ULL * count);
        *next += 8ULL * count;
        const uint32_t f = k == 0 ? 0 : k == 1 ? field : 8;
        for (uint32_t j = 0; j < n; j++) {
            hhs_store64(*next, hhs_u64(entries + 40ULL * j + f));
            *next += 8;
        }
    }
    hhs_store32(hdr + 0x18, count + n);
}

/* build one slot from the descriptor d (copy_layout .. the shader list) */
static void build_clone(Ctx *c, uint64_t s, uint64_t d) {
    const uint64_t x27 = s + 0x1000, page3 = s + 0x2000, plate = page3 + CLONE_PLATE;
    const uint64_t p = hhs_u64(d + 0x28);
    const uint64_t clock_src = hhs_u64(p + 15 * 8), text_src = hhs_u64(hhs_u64(d + 0x88));
    hhs_copy(s, d, 0x228);
    hhs_copy(x27 + CLONE_PANE, clock_src, 0x44);
    hhs_copy(x27 + CLONE_TEXT, text_src, 0xa8);
    hhs_copy(x27 + CLONE_ROOT, hhs_u64(p), 0x44);
    hhs_copy(x27 + CLONE_ALL, hhs_u64(p + 2 * 8), 0x44);   /* N_All_00 covers the whole PlayerStatus HUD */
    hhs_copy(x27 + CLONE_GROUP, hhs_u64(p + ANCHOR * 8), 0x44);
    hhs_store32(x27 + CLONE_ROOT + 0x34, TOTAL_PANES);
    hhs_store32(x27 + CLONE_ALL + 0x34, TOTAL_PANES);
    hhs_store32(x27 + CLONE_GROUP + 0x34, TOTAL_PANES);   /* group and children form one contiguous subtree */

    /* the plate's records, relocated into this slot (their pointer fields are offsets in the blob's records) */
    uint32_t len, npointers;
    memcpy(&len, hhs_time_plate_blob, 4);
    memcpy(&npointers, hhs_time_plate_blob + 4, 4);
    void *dst = hos_guest_range(plate, len);
    if (dst) {
        memcpy(dst, hhs_time_plate_blob + 0x100, len);
        for (uint32_t i = 0; i < npointers; i++) {
            uint16_t off;
            uint64_t v;
            memcpy(&off, hhs_time_plate_blob + 8 + 2 * i, 2);
            memcpy(&v, (char *)dst + off, 8);
            v += plate;
            memcpy((char *)dst + off, &v, 8);
        }
        HOS_WRITTEN(dst, len);
    }

    /* +0x208: one render-class slot per material; the appended ones start as -1, so the builder classifies them */
    const uint64_t side = page3 + CLONE_MATERIAL_SIDE;
    hhs_copy(side, hhs_u64(d + 0x208), 12 * 4);
    hhs_store64(s + 0x208, side);
    for (int i = 0; i < 1 + PICTURE_PANES; i++) hhs_store32(side + 12 * 4 + 4 * i, 0xffffffffu);
    hhs_store32(s + 0x210, 12 + 1 + PICTURE_PANES);

    /* the clock text pane and its text settings */
    const uint64_t clock = x27 + CLONE_PANE, text = x27 + CLONE_TEXT;
    hhs_store32(clock + 0x1c, geom_u(0));
    hhs_store32(clock + 0x20, geom_u(4));
    hhs_store32(clock + 0x2c, geom_u(8));
    hhs_store32(clock + 0x30, geom_u(12));
    hhs_store32(clock + 0x28, GROUP_INDEX);
    hhs_store32(clock + 0x34, CLOCK_INDEX + 1);
    hhs_store16(clock + 0x3c, 12);   /* new material slot */
    hhs_store16(clock + 0x42, 2);    /* new native textbox slot */
    hhs_store64(text, g_normal);
    hhs_store64(text + 0x18, g_empty);   /* blank until the HUD gate is evaluated */
    hhs_store32(text + 8, geom_u(16));
    hhs_store32(text + 0xc, geom_u(16));

    /* entries (slot page 6): group, clock, then every picture */
    const uint64_t e0 = s + 0x6000, e1 = e0 + 40;
    hhs_store64(e0, g_group_name);
    hhs_store64(e0 + 8, hhs_call(c, HASH64, g_group_name, 15));
    hhs_store64(e0 + 16, x27 + CLONE_GROUP);
    hhs_store64(e1, g_clock_name);
    hhs_store64(e1 + 8, hhs_call(c, HASH64, g_clock_name, 15));
    hhs_store64(e1 + 16, clock);
    hhs_store64(e1 + 24, hhs_u64(hhs_u64(d + 0x48) + 2 * 8));   /* the native text material */
    hhs_store64(e1 + 32, text);
    for (int i = 0; i < PICTURE_PANES; i++) {
        const uint64_t rec = x27 + CLONE_ICONS + 0x44ULL * i, e = e1 + 40ULL * (1 + i);
        hhs_copy(rec, hhs_u64(p + 13 * 8), 0x44);
        const uint32_t g = HHS_TIME_GEOM_PICTURES + 16 * i;
        hhs_store32(rec + 0x1c, geom_u(g));
        hhs_store32(rec + 0x20, geom_u(g + 4));
        hhs_store32(rec + 0x2c, geom_u(g + 8));
        hhs_store32(rec + 0x30, geom_u(g + 12));
        hhs_store32(rec + 0x18, geom_u(HHS_TIME_GEOM_ROTATIONS + 4 * i));   /* Z rotation, radians */
        hhs_store32(rec + 0x28, GROUP_INDEX);
        hhs_store32(rec + 0x34, i < ICON_PANES ? i + CLOCK_INDEX + 2 : i + GROUP_INDEX + 2 - ICON_PANES);
        hhs_store32(rec + 0x38, i < ICON_PANES ? 0x02555089u : 0x02554899u);   /* native visibility defaults */
        hhs_store32(rec + 0x24, 0);                                             /* neutral pane alpha */
        hhs_store16(rec + 0x3c, (uint16_t)(i + 13));
        hhs_store16(rec + 0x42, (uint16_t)(i + 10));
        const uint64_t name = g_names + 12ULL * i;
        hhs_store64(e, name);
        hhs_store64(e + 8, hhs_call(c, HASH64, name, 11));
        hhs_store64(e + 16, rec);
        uint64_t material, picture;
        if (i < ICON_PANES) {
            material = hhs_u64(hhs_u64(d + 0x48));   /* the untextured picture material */
            picture = page3 + CLONE_ICON_PICTURES + 0x18ULL * i;
            hhs_copy(picture, hhs_u64(hhs_u64(d + 0x68)), 16);
            hhs_store64(picture + 0x10, (uint64_t)(i + 13));   /* per-picture native material binding */
        } else {
            material = plate + 0x1f0ULL * (i - ICON_PANES);
            picture = material + 0x78;
        }
        hhs_store64(e + 24, material);
        hhs_store64(e + 32, picture);
    }

    uint64_t next = s + 0x4000;   /* appended arrays, slot pages 4-5 */
    append_table(s + 0x20, &next, 2 + PICTURE_PANES, e0, 16);
    /* the plate ahead of the text and icons in the painter's order, in each of the pane table's three columns */
    for (int k = 0; k < 3; k++) {
        const uint64_t col = hhs_u64(s + 0x20 + 8 * k);
        const uint64_t a = hhs_u64(col + 8ULL * (TOTAL_PANES - 2)), b = hhs_u64(col + 8ULL * (TOTAL_PANES - 1));
        const int start = TOTAL_PANES - 2 - (ICON_PANES + 1);
        hhs_copy(col + 8ULL * (start + 2), col + 8ULL * start, 8ULL * (ICON_PANES + 1));
        hhs_store64(col + 8ULL * start, a);
        hhs_store64(col + 8ULL * (start + 1), b);
    }
    const uint64_t records = hhs_u64(s + 0x28);
    hhs_store64(records, x27 + CLONE_ROOT);
    hhs_store64(records + 2 * 8, x27 + CLONE_ALL);
    append_table(s + 0x40, &next, 1 + PICTURE_PANES, e1, 24);   /* (the group appears only in the pane table) */
    append_table(s + 0x80, &next, 1, e1, 32);
    append_table(s + 0x60, &next, PICTURE_PANES, e1 + 40, 32);   /* (picture records: the clock is skipped) */
    /* the two plate materials use the number display's shader definitions */
    const uint64_t shaders = hhs_u64(s + 0x130);
    hhs_store64(s + 0x130, next);
    hhs_copy(next, shaders, 36 * 8);
    hhs_store64(next + 36 * 8, plate + 0x100);
    hhs_store64(next + 37 * 8, plate + 0x100 + 0x1f0);
    hhs_store32(s + 0x138, 38);
}

/* the slot for descriptor d, built when new (*fresh = 1); 0 when all four slots hold other descriptors */
static uint64_t clone_for(Ctx *c, uint64_t d, int *fresh) {
    for (int k = 0; k < SLOTS; k++) {
        const uint64_t s = g_slots + (uint64_t)k * SLOT_SIZE;
        volatile LONG64 *src = hos_guest_range(s + 0x1000 + CLONE_SOURCE, 8);
        if (!src) return 0;
        const LONG64 v = *src;
        if ((uint64_t)v == d) return s;
        if (v) continue;
        if (InterlockedCompareExchange64(src, -1, 0) != 0) { k--; continue; }   /* (claimed meanwhile: look again) */
        build_clone(c, s, d);
        InterlockedExchange64(src, (LONG64)d);
        *fresh = 1;
        hos_log("[hhs:time] PlayerStatus clock and icon panes added (slot %d)", k);
        return s;
    }
    return 0;
}

/* H: the layout builder call, main+0x43a3e8 */
void hhs_time_layout(Ctx *c) {
    const uint64_t a0 = c->x[0], blk = c->x[1];
    uint64_t slot = 0, d = 0;
    int fresh = 0;
    if (time_on() && setup() && !(hhs_u8(a0 + 0x20) & 1) && blk) {
        d = hhs_u64(blk);
        if (d && is_player_status(d)) slot = clone_for(c, d, &fresh);
    }
    if (slot) {
        hhs_store64(blk, slot);   /* only this build gets the clone; the live archive is left alone */
        const uint64_t st = slot + 0x1000 + CLONE_STATE;
        hhs_store64(st, 0);
        hhs_store64(st + 8, 0);
        hhs_store32(st + 0x10, 0xffffffffu);   /* force a first visibility pass */
    }
    f_8045a6f0(c);   /* the native builder, its arguments as the game gave them */
    if (slot) {
        const uint64_t r0 = c->x[0];
        hhs_store64(blk, d);
        if (fresh) {
            char line[512];
            int n = snprintf(line, sizeof line, "[hhs:time] render classes:");
            const uint64_t side = hhs_u64(slot + 0x208);
            for (int i = 0; i < 12 + 1 + PICTURE_PANES && n < (int)sizeof line - 10; i++)
                n += snprintf(line + n, sizeof line - n, " %x", hhs_u32(side + 4ULL * i));
            hos_log("%s", line);
        }
        c->x[0] = r0;
    }
}

static int64_t vcall32(Ctx *c, uint64_t obj, uint32_t slot) {
    const uint64_t fn = hhs_u64(hhs_u64(obj) + slot);
    return fn ? (int64_t)(int32_t)(uint32_t)hhs_call_at(c, fn, obj, 0) : -1;
}

/* update_clock (hud.s), every UI update */
static void update_clock(Ctx *c) {
    const uint64_t screens = hhs_screens();
    if (!screens) return;
    /* v1.2: Auto-Save and Current Location placement, before any clock early-out, independently of the Rupee mod */
    hhs_notify_tick(c, screens);
    hhs_layout_tick(c, screens);
    const uint64_t ps = hhs_call(c, HHS_FIND_PLAYER_STATUS, screens, HHS_PLAYER_STATUS_HASH);
    const uint64_t lay = ps ? hhs_u64(ps + 0x28) : 0;
    const uint64_t L = lay ? hhs_u64(lay + 0x80) : 0;
    if (!L) return;
    const uint64_t res = hhs_u64(L + 0xf8), off = res - g_slots;
    if (!g_slots || off >= (uint64_t)SLOTS * SLOT_SIZE || (off & (SLOT_SIZE - 1))) return;   /* not built from our clone */
    if (hhs_u16(L + 0x13c) != TOTAL_PANES) return;
    const uint64_t panes = hhs_u64(L + 0x100);
    if (!panes) return;
    const uint64_t anchor = panes + ANCHOR * 0xb0ULL, clock = panes + CLOCK_INDEX * 0xb0ULL, group = clock - 3 * 0xb0ULL;

    /* the group follows the left anchor; without the Rupee counter it moves down 110 units, to the counter's place */
    const uint32_t ax = hhs_u32(anchor + 0x6c);
    float ay = hhs_bits_f32(hhs_u32(anchor + 0x70));
    if (!hhs_rupee_present) ay += -110.0f;   /* (Y increases upward) */
    if (hhs_u32(group + 0x6c) != ax || hhs_u32(group + 0x70) != hhs_f32_bits(ay))
        hhs_call_xy(c, HHS_SET_TRANSLATE, group, hhs_bits_f32(ax), ay);

    const uint64_t tb = hhs_u64(clock + 8);
    const uint64_t tobj = tb ? hhs_u64(tb + 8) : 0;
    if (!tobj) return;
    uint64_t str = g_empty;
    uint32_t len = 0, phase = 0;   /* 0 hidden, 1 day, 2 night, 3 unfamiliar (time and plate, no icon) */
    if (hhs_hud_visible(c, screens)) {
        const uint64_t world = hhs_u64(HHS_M(WORLD_CELL));
        const uint64_t clk = world ? hhs_u64(world + 0x578) : 0;
        if (clk) {
            int64_t secs = vcall32(c, clk, 0x30) % 86400;
            if (secs < 0) secs += 86400;
            const uint64_t m = (uint64_t)secs / 60;
            str = g_times + 12 * m;
            len = HHS_TIME_24H ? 5 : (hhs_u8(str + 1) == ':' ? 7 : 8);
            const int64_t ph = vcall32(c, clk, 0x38);   /* native phase enum */
            phase = ph >= 0 && ph <= 1 ? (uint32_t)ph + 1 : 3;
        }
    }
    const uint64_t state = res + 0x1000 + CLONE_STATE;
    if (hhs_u64(state) != tobj || hhs_u64(state + 8) != str) {
        hhs_store64(g_scratch, str);
        hhs_store32(g_scratch + 8, len);
        hhs_store32(g_scratch + 12, 0);
        hhs_store64(g_scratch + 16, ~0ULL);
        hhs_call5(c, SET_TEXT, clock, g_scratch, 0, 0, 0);
        hhs_store64(state, tobj);
        hhs_store64(state + 8, str);
    }
    if (hhs_u32(state + 0x10) != phase) {
        hhs_store32(state + 0x10, phase);
        for (int i = 0; i < PICTURE_PANES; i++) {
            const uint64_t pane = i < ICON_PANES ? clock + 0xb0ULL * (1 + i) : clock - 0xb0ULL * (2 - (i - ICON_PANES));
            const int visible = i < ICON_PANES ? ((i < SUN_PANES ? 1u : 2u) == phase) : phase != 0;
            hhs_call(c, SET_VISIBLE, pane, (uint64_t)visible);
        }
        hos_log("[hhs:time] icon=%s", phase == 1 ? "sun" : phase == 2 ? "moon" : phase == 0 ? "hide" : "plate");
    }
}

/* H: the UI manager update's call, main+0x340a498: the native call first, then the clock */
void hhs_time_ui(Ctx *c) {
    f_80464e60(c);
    if (!time_on() || !g_slots) return;
    AcquireSRWLockExclusive(&lock);
    update_clock(c);
    ReleaseSRWLockExclusive(&lock);
}
