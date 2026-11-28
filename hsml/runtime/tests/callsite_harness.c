/* Offline check of HHS_RT_CALLSITES (hhs_rt.c): the real HsmlInit and patcher against a stand-in HSML API and a
   caller with real direct calls and real unwind data (.pdata). Build twice: -DEXPECT=5 (patches; the x30-selected call
   runs the host, the others the callee) and -DEXPECT=6 (refused; nothing written). No game involved. */
#include "hhs_rt.h"
#include "../third_party/hsml/hsml.h"
#include <stdio.h>
#include <string.h>

#ifndef EXPECT
#define EXPECT 5
#endif

__attribute__((noinline)) void tcallee(Ctx *c) { c->x[0] += 1; __asm__ volatile(""); }
__attribute__((noinline)) void tcaller(Ctx *c) {
    c->x[30] = 0x80001010ULL; tcallee(c);
    c->x[30] = 0x80001020ULL; tcallee(c);
    c->x[30] = 0x80001030ULL; tcallee(c);   /* the "site" */
    c->x[30] = 0x80001040ULL; tcallee(c);
    c->x[30] = 0x80001050ULL; tcallee(c);
    __asm__ volatile("");
}

/* the mod (what gen_sites.py writes for a callsite) */
static int host_hits;
static int thost(Ctx *c) { host_hits++; c->x[1] = 99; return 1; }
static A64Fn orig_cs;
static uint64_t det_cs(Ctx *c) {
    if (hhs_rt_active) { if (c->x[30] == 0x80001030ULL && thost(c)) return c->x[0]; }
    orig_cs(c);
    return c->x[0];
}
static const HhsRtHook hooks[] = { {0x80001000ULL, HHS_RT_CALLSITES, (void *)det_cs, &orig_cs, "test_site", 0x80002000ULL, EXPECT} };
static const char *const host_symbols[] = {NULL};
const HhsRtMod hhs_rt_mod = {"Harness", "1", "x", hooks, 1, host_symbols, NULL};

__declspec(dllexport) int HsmlInit(const HsmlApi *a, const char *dir);
/* stand-in HSML */
static void dummy(void) {}
static volatile LONG64 frames;
static uint64_t HostOf(uint64_t g) { return g == 0x80001000ULL ? (uint64_t)tcaller : g == 0x80002000ULL ? (uint64_t)tcallee : 0; }
static void *Hook(const char *m, uint64_t g, void *d) { (void)m; (void)g; (void)d; printf("unexpected Hook\n"); return NULL; }
static void Log(const char *m, const char *t) { printf("  log [%s] %s\n", m, t); }
static uint64_t HostSym(const char *n) {
    if (!strcmp(n, "hos_present_count")) return (uint64_t)&frames;
    if (!strcmp(n, "ui_ex") || !strcmp(n, "ui_ey") || !strcmp(n, "hos_wide_hud_out")) return 0;
    return (uint64_t)dummy;
}
static void *HookHost(const char *m, uint64_t h, void *d) { (void)m; (void)h; (void)d; return NULL; }

int main(void) {
    uint8_t before[64], after[64];
    memcpy(before, (void *)tcaller, sizeof before);
    HsmlApi api = {HSML_VERSION, sizeof(HsmlApi), A64_HOST_BASE, 0x80020000ULL, ".", HostOf, Hook, Log, HostSym, HookHost};
    int ok = HsmlInit(&api, ".");
    static Ctx c;
    memset(&c, 0, sizeof c);
    tcaller(&c);
    memcpy(after, (void *)tcaller, sizeof after);
    int changed = memcmp(before, after, sizeof before) != 0;
    printf("expect=%d init=%d active=%ld callee_runs=%llu host_hits=%d x1=%llu code_changed=%d\n", EXPECT, ok,
           (long)hhs_rt_active, (unsigned long long)c.x[0], host_hits, (unsigned long long)c.x[1], changed);
    int pass = EXPECT == 5 ? (ok == 1 && c.x[0] == 4 && host_hits == 1 && c.x[1] == 99)
                           : (ok == 0 && !hhs_rt_active && c.x[0] == 5 && host_hits == 0 && !changed);
    printf("%s\n", pass ? "PASS" : "FAIL");
    return pass ? 0 : 1;
}
