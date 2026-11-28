/* (hhs runtime) Diagnostic build only (-DHHS_RT_DIAG): a few hsml.log lines from inside the hooks, so a game start shows
   what the game hands the mod and what the game functions the mod calls return. Never part of a release. */
#ifdef HHS_RT_DIAG
#include "hhs_rt.h"
#include "../src/core/longshot/host/hhs.h"
#include <string.h>

static volatile LONG lines;
static int64_t next_ns[8];

static int budget(int k, int every_ms) {
    if (lines > 160) return 0;
    const int64_t now = hos_now_ns();
    if (now < next_ns[k]) return 0;
    next_ns[k] = now + (int64_t)every_ms * 1000000;
    InterlockedIncrement(&lines);
    return 1;
}

void hhs_rt_diag_lookup(uint64_t addr, A64Fn got, uint64_t hsml_host) {
    static uint64_t seen[48];
    static int n;
    for (int i = 0; i < n; i++) if (seen[i] == addr) return;
    if (n >= 48) return;
    seen[n++] = addr;
    hhs_rt_log("diag lookup f_%llx -> %p (HSML HostOf %llx)%s", (unsigned long long)addr, (void *)got,
               (unsigned long long)hsml_host, (uint64_t)got == hsml_host ? "" : "  <-- differs");
}

void hhs_rt_diag_site(Ctx *c, const char *id) {
    if (!strcmp(id, "layout")) {
        if (!budget(0, 0)) return;   /* every layout build, while the budget lasts */
        const uint64_t a0 = c->x[0], blk = c->x[1], d = blk ? hhs_u64(blk) : 0, name = d ? hhs_u64(d + 0x18) : 0;
        char nm[24];
        hhs_text(name, nm, sizeof nm);
        hhs_rt_log("diag layout: x0=%llx [x0+0x20]=%x x1=%llx d=%llx magic=%x name=%s idx=%u/%u/%u/%u sp=%llx",
                   (unsigned long long)a0, hhs_u8(a0 + 0x20), (unsigned long long)blk, (unsigned long long)d, hhs_u32(d), nm,
                   hhs_u32(d + 0x38), hhs_u32(d + 0x58), hhs_u32(d + 0x98), hhs_u32(d + 0x78), (unsigned long long)c->x[31]);
        return;
    }
    if (!budget(1, 2000)) return;   /* the UI update: every 2 s */
    const uint64_t cell = hhs_u64(HHS_M(HHS_SCREEN_CELL)), screens = hhs_screens();
    const uint64_t ev = hhs_u64(hhs_u64(HHS_M(HHS_EVENT_CELL)));
    const uint64_t ps = screens ? hhs_call(c, HHS_FIND_PLAYER_STATUS, screens, HHS_PLAYER_STATUS_HASH) : 0;
    hhs_rt_log("diag ui: x30=%llx x0=%llx sp=%llx cell=%llx screens=%llx ev=%llx evflags=%x ps=%llx ps+1a8=%x hud=%d",
               (unsigned long long)c->x[30], (unsigned long long)c->x[0], (unsigned long long)c->x[31],
               (unsigned long long)cell, (unsigned long long)screens, (unsigned long long)ev, ev ? hhs_u32(ev + 0xb8) : 0,
               (unsigned long long)ps, ps ? hhs_u8(ps + 0x1a8) : 0, screens ? hhs_hud_visible(c, screens) : -1);
}
#endif
