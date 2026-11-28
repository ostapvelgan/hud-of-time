/* (hhs) Hyrule HUD Suite on Longshot, core 1.0: what the suite's host files share (host/hhs_core.c). Every suite mod package
   carries the same copy of the core (host/hhs.h, host/hhs_core.c, nx2/hhs_patches.py and the 6-line Longshot patch).
   Game addresses are main offsets from the Lichii suite's registry (registry/memory_registry.json); main is at 0x80020000. */
#ifndef HHS_H
#define HHS_H
#include "hos.h"
#include <stddef.h>
#include <stdint.h>
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>   /* (SRWLOCK, Interlocked*; on Linux host/posix's) */

#define HHS_MAIN 0x80020000ULL
#define HHS_M(off) (HHS_MAIN + (uint64_t)(off))

enum {
    HHS_EVENT_CELL = 0x4C7E090,        /* [[cell]] EventMgr; +0xb8 bit 14: busy */
    HHS_SCREEN_CELL = 0x4C7E098,       /* [[cell]] UI screen manager */
    HHS_UI_SYSTEM_CELL = 0x4C80968,    /* [[cell]] UI system (OpenScreen) */
    HHS_GAMEDATA_CELL = 0x4C7E180,     /* [[cell]] GameDataMgr */
    HHS_EVENT_RUNNING = 0xBCC100,      /* (EventMgr, 0) -> bit 0: an event runs */
    HHS_FIND_PLAYER_STATUS = 0x837240, /* typed FindScreen<PlayerStatus>(screen manager, hash) */
    HHS_SCREEN_OPEN = 0xA687F0,        /* (screen) -> bit 0: open */
    HHS_FIND_PANE = 0x43E1E0,          /* (screen +0x28, name) -> pane */
    HHS_SET_TRANSLATE = 0x20A3E0,      /* (pane; s0 x, s1 y) */
    HHS_WALLET_MAX = 0xA676A0,         /* () -> RupeeTotal (200 / 500 / 1000), validated in stage A */
};
#define HHS_PLAYER_STATUS_HASH 0x5C7F1C3CULL   /* Murmur3("PlayerStatus_00") */

/* guest memory reads (0 when outside the guest window) and writes (0 when refused) */
uint64_t hhs_u64(uint64_t a);
uint32_t hhs_u32(uint64_t a);
uint16_t hhs_u16(uint64_t a);
uint8_t hhs_u8(uint64_t a);
int hhs_store8(uint64_t a, uint8_t v);
int hhs_store16(uint64_t a, uint16_t v);
int hhs_store32(uint64_t a, uint32_t v);
int hhs_store64(uint64_t a, uint64_t v);
int hhs_copy(uint64_t dst, uint64_t src, size_t n);   /* guest to guest; 0 when either range is outside the window */
uint64_t hhs_guest_bytes(const void *p, size_t n);    /* a guest copy of n host bytes (never freed) */

/* Cross-mod facts (the Lichii suite's handshake slots, as plain variables). hhs_rupee_present: 1 once an Always-On Rupee
   Counter is running (HUD of Time then stacks its clock above it instead of moving down to its place). */
extern volatile LONG hhs_rupee_present;

/* host/hhs_notify.c: the Lichii suite's shared Auto-Save / Current Location relocation (each HUD mod calls it from its UI
   hook; once a frame whoever calls first), and the about-once-a-second layout log (HOS_HHS_LAYOUT_LOG=0: off) */
void hhs_notify_tick(Ctx *c, uint64_t screens);
void hhs_layout_tick(Ctx *c, uint64_t screens);
void hhs_text(uint64_t a, char *buf, size_t n);   /* a guest C string, printable ASCII; "-" when there is none */

/* A guest function by main offset with up to five arguments (and s0, s1 when xy is given), on this thread's guest stack; every
   register is put back after it. Returns x0 (0 when there is no lifted function there). */
uint64_t hhs_call(Ctx *c, uint32_t off, uint64_t a0, uint64_t a1);
uint64_t hhs_call5(Ctx *c, uint32_t off, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4);
uint64_t hhs_call_at(Ctx *c, uint64_t fn, uint64_t a0, uint64_t a1);   /* by guest address (a vtable entry) */
void hhs_call_xy(Ctx *c, uint32_t off, uint64_t a0, float s0, float s1);
/* (core 4) eight arguments; five by guest address (a vtable entry); guest scratch on this thread's guest stack (0 when the
   stack is outside the guest window): every hhs_call made before hhs_scratch_end runs below it */
uint64_t hhs_call8(Ctx *c, uint32_t off, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4, uint64_t a5,
                   uint64_t a6, uint64_t a7);
uint64_t hhs_call_at5(Ctx *c, uint64_t fn, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4);
uint64_t hhs_scratch(Ctx *c, uint64_t *saved_sp, size_t n);
void hhs_scratch_end(Ctx *c, uint64_t saved_sp);

/* GameDataMgr flags by hash */
int64_t hhs_gamedata_int(uint32_t hash);                      /* -1 when not found */
void hhs_gamedata_text(uint32_t hash, char *buf, size_t n);   /* "-" when not found */

uint64_t hhs_screens(void);                  /* the UI screen manager, 0 when there is none */
int hhs_hud_visible(Ctx *c, uint64_t screens);   /* the Lichii suite's HUD gate (src/rupee/rupee.s compute_gate) */
uint64_t hhs_guest_copy(const char *s);      /* a guest copy of s (never freed): for names handed to the game */
int hhs_env_on(const char *name);            /* unset: on; 0, off, false, no: off */
uint32_t hhs_f32_bits(float f);
float hhs_bits_f32(uint32_t u);
#endif
