/* (hhs) Hyrule HUD Suite on Longshot: shared helpers (host/hhs.h). */
#include "hhs.h"
#include <stdlib.h>
#include <string.h>

uint64_t hhs_u64(uint64_t a) {
    const void *p = a >= 0x100000 ? hos_guest_range(a, 8) : NULL;
    uint64_t v = 0;
    if (p) memcpy(&v, p, 8);
    return v;
}
uint32_t hhs_u32(uint64_t a) {
    const void *p = a >= 0x100000 ? hos_guest_range(a, 4) : NULL;
    uint32_t v = 0;
    if (p) memcpy(&v, p, 4);
    return v;
}
volatile LONG hhs_rupee_present;

uint16_t hhs_u16(uint64_t a) {
    const void *p = a >= 0x100000 ? hos_guest_range(a, 2) : NULL;
    uint16_t v = 0;
    if (p) memcpy(&v, p, 2);
    return v;
}
int hhs_store16(uint64_t a, uint16_t v) {
    if (a < 0x100000 || (a & 1) || !hos_guest_range(a, 2)) return 0;
    void *p = hos_guest_range(a, 2);
    memcpy(p, &v, 2);
    HOS_WRITTEN(p, 2);
    return 1;
}
int hhs_copy(uint64_t dst, uint64_t src, size_t n) {
    void *d = dst >= 0x100000 ? hos_guest_range(dst, n) : NULL;
    const void *s = src >= 0x100000 ? hos_guest_range(src, n) : NULL;
    if (!d || !s) return 0;
    memmove(d, s, n);
    HOS_WRITTEN(d, n);
    return 1;
}
uint64_t hhs_guest_bytes(const void *p, size_t n) {
    const uint64_t a = hos_sys_alloc((n + 15) & ~(size_t)15, 16);
    memcpy(GP(a), p, n);
    HOS_WRITTEN(GP(a), n);
    return a;
}
uint8_t hhs_u8(uint64_t a) {
    const uint8_t *p = a >= 0x100000 ? hos_guest_range(a, 1) : NULL;
    return p ? *p : 0;
}
/* (through recomp_store*, as the lifted code writes: the stores' page marks included) */
int hhs_store8(uint64_t a, uint8_t v) {
    if (a < 0x100000 || !hos_guest_range(a, 1)) return 0;
    recomp_store8(NULL, a, v);
    return 1;
}
int hhs_store32(uint64_t a, uint32_t v) {
    if (a < 0x100000 || (a & 3) || !hos_guest_range(a, 4)) return 0;
    recomp_store32(NULL, a, v);
    return 1;
}
int hhs_store64(uint64_t a, uint64_t v) {
    if (a < 0x100000 || (a & 7) || !hos_guest_range(a, 8)) return 0;
    recomp_store32(NULL, a, (uint32_t)v);
    recomp_store32(NULL, a + 4, (uint32_t)(v >> 32));
    return 1;
}
void hhs_text(uint64_t a, char *buf, size_t n) {
    size_t i = 0;
    for (; a >= 0x100000 && i + 1 < n; i++) {
        const unsigned char *p = hos_guest_range(a + i, 1);
        if (!p || !*p) break;
        buf[i] = *p >= 0x20 && *p <= 0x7e ? (char)*p : '.';
    }
    if (!i) buf[i++] = '-';
    buf[i] = 0;
}

uint32_t hhs_f32_bits(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }
float hhs_bits_f32(uint32_t u) { float f; memcpy(&f, &u, 4); return f; }

static uint64_t call_fn(Ctx *c, uint64_t fn_addr, const uint64_t *a, int n, const float *xy) {
    A64Fn fn = a64_lookup(fn_addr);
    if (!fn) {
        static int said;
        if (!said) said = 1, hos_log("[hhs] no lifted function at %#llx", (unsigned long long)fn_addr);
        return 0;
    }
    const Ctx saved = *c;
    for (int i = 0; i < n; i++) c->x[i] = a[i];
    if (xy) {
        c->vreg[0][0] = hhs_f32_bits(xy[0]), c->vreg[0][1] = 0;   /* s0, s1 (the rest of q0, q1 zero, as an fmov does) */
        c->vreg[1][0] = hhs_f32_bits(xy[1]), c->vreg[1][1] = 0;
    }
    c->x[30] = 0;
    fn(c);
    const uint64_t r = c->x[0];
    *c = saved;
    return r;
}
uint64_t hhs_call(Ctx *c, uint32_t off, uint64_t a0, uint64_t a1) {
    const uint64_t a[2] = {a0, a1};
    return call_fn(c, HHS_M(off), a, 2, NULL);
}
uint64_t hhs_call5(Ctx *c, uint32_t off, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
    const uint64_t a[5] = {a0, a1, a2, a3, a4};
    return call_fn(c, HHS_M(off), a, 5, NULL);
}
uint64_t hhs_call_at(Ctx *c, uint64_t fn, uint64_t a0, uint64_t a1) {
    const uint64_t a[2] = {a0, a1};
    return fn >= HHS_MAIN ? call_fn(c, fn, a, 2, NULL) : 0;
}
void hhs_call_xy(Ctx *c, uint32_t off, uint64_t a0, float s0, float s1) {
    const float xy[2] = {s0, s1};
    call_fn(c, HHS_M(off), &a0, 1, xy);
}
uint64_t hhs_call8(Ctx *c, uint32_t off, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4, uint64_t a5,
                   uint64_t a6, uint64_t a7) {
    const uint64_t a[8] = {a0, a1, a2, a3, a4, a5, a6, a7};
    return call_fn(c, HHS_M(off), a, 8, NULL);
}
uint64_t hhs_call_at5(Ctx *c, uint64_t fn, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
    const uint64_t a[5] = {a0, a1, a2, a3, a4};
    return fn >= HHS_MAIN ? call_fn(c, fn, a, 5, NULL) : 0;
}
/* guest scratch for one hook: n bytes just below the guest stack pointer, which is lowered past them so the game's calls in
   between keep off them; hhs_scratch_end puts it back */
uint64_t hhs_scratch(Ctx *c, uint64_t *saved_sp, size_t n) {
    *saved_sp = c->x[31];
    c->x[31] = (c->x[31] - n - 64) & ~15ULL;
    const uint64_t a = c->x[31];
    void *p = hos_guest_range(a, n);
    if (p) { memset(p, 0, n); HOS_WRITTEN(p, n); }
    return p ? a : 0;
}
void hhs_scratch_end(Ctx *c, uint64_t saved_sp) { c->x[31] = saved_sp; }

/* A GameDataMgr flag's entry by hash, 0 when not found (the container layout host/oot_state_tap.c reads: count +8,
   entries +16, {hash, entry} table +24 probed from hash % size, size +36). Containers: Int at +0xc8 (0x28-byte entries, the
   value at +0x1c), String64 at +0x608 (0x108-byte entries, a pointer to the text at +0x68). */
static uint64_t gamedata_entry(uint32_t at, uint32_t stride, uint32_t hash) {
    const uint64_t mgr = hhs_u64(hhs_u64(HHS_M(HHS_GAMEDATA_CELL)));
    if (!mgr) return 0;
    const uint64_t box = mgr + at, entries = hhs_u64(box + 16), table = hhs_u64(box + 24);
    const uint32_t count = hhs_u32(box + 8), size = hhs_u32(box + 36);
    if (!entries || !table || !size || size > (1u << 22)) return 0;
    for (uint32_t probe = 0, slot = hash % size; probe < size; probe++, slot = slot + 1 == size ? 0 : slot + 1) {
        const uint32_t key = hhs_u32(table + slot * 8ULL), entry = hhs_u32(table + slot * 8ULL + 4);
        if (!key) return 0;
        if (key == hash) return entry < count ? entries + (uint64_t)entry * stride : 0;
    }
    return 0;
}
int64_t hhs_gamedata_int(uint32_t hash) {
    const uint64_t e = gamedata_entry(0xc8, 0x28, hash);
    return e ? (int64_t)(int32_t)hhs_u32(e + 0x1c) : -1;
}
void hhs_gamedata_text(uint32_t hash, char *buf, size_t n) {
    const uint64_t e = gamedata_entry(0x608, 0x108, hash);
    hhs_text(e ? hhs_u64(e + 0x68) : 0, buf, n);
}

uint64_t hhs_screens(void) { return hhs_u64(hhs_u64(HHS_M(HHS_SCREEN_CELL))); }

int hhs_hud_visible(Ctx *c, uint64_t screens) {
    const uint64_t ev = hhs_u64(hhs_u64(HHS_M(HHS_EVENT_CELL)));
    if (!ev || (hhs_u32(ev + 0xb8) >> 14 & 1)) return 0;
    if (hhs_call(c, HHS_EVENT_RUNNING, ev, 0) & 1) return 0;
    if (!screens) return 0;
    const uint64_t ps = hhs_call(c, HHS_FIND_PLAYER_STATUS, screens, HHS_PLAYER_STATUS_HASH);
    if (!ps || !(hhs_u8(ps + 0x1a8) & 1)) return 0;
    return (int)(hhs_call(c, HHS_SCREEN_OPEN, ps, 0) & 1);
}

uint64_t hhs_guest_copy(const char *s) {
    const size_t n = strlen(s) + 1;
    const uint64_t a = hos_sys_alloc((n + 15) & ~(size_t)15, 16);
    memcpy(GP(a), s, n);
    HOS_WRITTEN(GP(a), n);
    return a;
}

int hhs_env_on(const char *name) {
    const char *v = getenv(name);
    return !(v && (!strcmp(v, "0") || !_stricmp(v, "off") || !_stricmp(v, "false") || !_stricmp(v, "no")));
}
