/* Linux load test for the runtime .so (no game involved). One host exe per variant: it links that variant's generated
   site table (gen/time_<v>_sites.c), so the expected hook addresses come from the table the .so was built from, not a copy.
   It dlopens the built HudOfTime.so once per check (the runtime's state is static) and drives HsmlInit with a stand-in
   HsmlApi. Usage: load_test <variant> <so> | load_test --callsite <so> | load_test --sha256
   -DCALLSITE_MOD builds a stand-in mod .so (with hhs_rt.c) whose only hook is a HHS_RT_CALLSITES one: Linux must refuse it.
   -DEXPECT_HOOKS=n changes the expected hook count (the runner's red check). Exit 0 = every check passed. */
#include "hhs_rt.h"
#include "../third_party/hsml/hsml.h"
#include <stdio.h>
#include <string.h>

#ifdef CALLSITE_MOD
static A64Fn orig_cs;
static uint64_t det_cs(Ctx *c) { orig_cs(c); return c->x[0]; }
static const HhsRtHook hooks[] = { {0x80001000ULL, HHS_RT_CALLSITES, (void *)det_cs, &orig_cs, "test_site", 0x80002000ULL, 1} };
static const char *const host_symbols[] = {NULL};
const HhsRtMod hhs_rt_mod = {"Harness", "1", "x", hooks, 1, host_symbols, NULL};
#else
#include <dlfcn.h>

#ifndef EXPECT_HOOKS
#define EXPECT_HOOKS 2
#endif

/* stubs for what the generated table (linked here only to read hhs_rt_mod) refers to */
volatile LONG hhs_rt_active;
A64Fn a64_lookup(uint64_t a) { (void)a; return NULL; }
void hhs_time_layout(Ctx *c) { (void)c; }
void hhs_time_ui(Ctx *c) { (void)c; }
int hhs_time_rt_prepare(void) { return 1; }
extern const HhsRtMod hhs_rt_mod;
int hhs_sha256_hex(const unsigned char *p, size_t n, char out[65]);

static int fails;
static void result(const char *variant, const char *name, int ok, const char *detail) {
    printf("%s %s: %s%s%s\n", ok ? "PASS" : "FAIL", variant, name, detail && *detail ? " - " : "", detail ? detail : "");
    if (!ok) fails++;
}

/* the stand-in host */
static const char *skip_sym;      /* a host symbol that is "missing" */
static int hook_calls; static uint64_t hook_guest[8];
static volatile LONG64 frames;
static char logbuf[1024];
static void dummy(void) {}
static uint64_t HostOf(uint64_t g) { for (int i = 0; i < hhs_rt_mod.nhooks; i++) if (hhs_rt_mod.hooks[i].guest == g || hhs_rt_mod.hooks[i].callee == g) return 0x1000 + g; return 0x1000 + g; }
static void *Hook(const char *m, uint64_t g, void *d) { (void)m; (void)d; if (hook_calls < 8) hook_guest[hook_calls] = g; hook_calls++; return (void *)dummy; }
static void Log(const char *m, const char *t) { (void)m; snprintf(logbuf + strlen(logbuf), sizeof logbuf - strlen(logbuf), "%s;", t); }
static uint64_t HostSym(const char *n) {
    if (skip_sym && !strcmp(n, skip_sym)) return 0;
    if (!strcmp(n, "hos_present_count")) return (uint64_t)&frames;
    if (!strcmp(n, "ui_ex") || !strcmp(n, "ui_ey") || !strcmp(n, "hos_wide_hud_out")) return 0;
    return (uint64_t)dummy;
}
static void *HookHost(const char *m, uint64_t h, void *d) { (void)m; (void)h; (void)d; return NULL; }

typedef int (*InitFn)(const HsmlApi *, const char *);
/* one fresh load: returns HsmlInit's result, or -1 when the .so does not load or has no HsmlInit */
static int run_init(const char *so, uint32_t version, uint32_t size, const char *skip) {
    skip_sym = skip; hook_calls = 0; logbuf[0] = 0;
    void *h = dlopen(so, RTLD_NOW | RTLD_LOCAL);
    if (!h) { printf("  dlopen: %s\n", dlerror()); return -1; }
    InitFn init = (InitFn)dlsym(h, "HsmlInit");
    if (!init) { dlclose(h); return -1; }
    HsmlApi api = {version, size, A64_HOST_BASE, 0x80020000ULL, "/nonexistent-game-dir", HostOf, Hook, Log, HostSym, HookHost};
    const int r = init(&api, "/nonexistent-mod-dir");
    dlclose(h);
    return r;
}

static int sha_vec(const char *msg, size_t n, const char *want, const char *name) {
    char hex[65];
    const int ok = hhs_sha256_hex((const unsigned char *)msg, n, hex) && !strcmp(hex, want);
    result("sha256", name, ok, ok ? "" : hex);
    return ok;
}
static void sha256_checks(void) {
    sha_vec("", 0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "empty");
    sha_vec("abc", 3, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "abc");
    const char *m = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    sha_vec(m, strlen(m), "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1", "448-bit");
    static char big[1000000]; memset(big, 'a', sizeof big);
    sha_vec(big, sizeof big, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0", "million-a");
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--sha256")) { sha256_checks(); return fails ? 1 : 0; }
    if (argc == 3 && !strcmp(argv[1], "--callsite")) {
        const int r = run_init(argv[2], HSML_VERSION, sizeof(HsmlApi), NULL);
        result("callsite", "init refuses a call-site hook", r == 0, "");
        result("callsite", "no Hook call made", hook_calls == 0, "");
        result("callsite", "refusal is logged", strstr(logbuf, "call-site") != NULL, logbuf);
        return fails ? 1 : 0;
    }
    if (argc != 3) { fprintf(stderr, "usage: load_test <variant> <so> | --callsite <so> | --sha256\n"); return 2; }
    const char *v = argv[1], *so = argv[2];
    result(v, "loads and exports HsmlInit", run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL) >= 0, "");
    result(v, "wrong API version (0) refused", run_init(so, 0, sizeof(HsmlApi), NULL) == 0 && hook_calls == 0, "");
    result(v, "short API size refused", run_init(so, HSML_VERSION, offsetof(HsmlApi, HookHost), NULL) == 0 && hook_calls == 0, "");
    static const char *const need[] = {"a64_lookup", "hos_sys_alloc", "hos_log", "hos_now_ns", "hos_mark_written", "hos_present_count"};
    for (size_t i = 0; i < sizeof need / sizeof *need; i++) {
        char name[96]; snprintf(name, sizeof name, "missing host symbol %s refused", need[i]);
        result(v, name, run_init(so, HSML_VERSION, sizeof(HsmlApi), need[i]) == 0 && hook_calls == 0, "");
    }
    const int r = run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    result(v, "init succeeds with every symbol present", r == 1, logbuf);
    char detail[128]; snprintf(detail, sizeof detail, "%d Hook call(s), expected %d", hook_calls, EXPECT_HOOKS);
    result(v, "exactly the expected number of hooks", hook_calls == EXPECT_HOOKS && hhs_rt_mod.nhooks == EXPECT_HOOKS, detail);
    int same = hook_calls == hhs_rt_mod.nhooks;
    for (int i = 0; same && i < hook_calls && i < 8; i++) same = hook_guest[i] == hhs_rt_mod.hooks[i].guest;
    result(v, "hooks at the site table's guest addresses, in order", same, "");
    return fails ? 1 : 0;
}
#endif
