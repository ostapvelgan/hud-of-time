#define _GNU_SOURCE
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
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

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

/* shm_open seam: the host exe exports it (-rdynamic), so the .so's call lands here; it passes on to libc unless told to fail */
static int fail_shm;
int shm_open(const char *name, int oflag, mode_t mode) {
    static int (*real)(const char *, int, mode_t);
    if (!real) real = (int (*)(const char *, int, mode_t))dlsym(RTLD_NEXT, "shm_open");
    if (fail_shm) { errno = EACCES; return -1; }
    return real(name, oflag, mode);
}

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

/* ---- the shared block (open_shared / sweep_shared in hhs_rt.c): real segments in /dev/shm, all removed at exit ---- */
#define SEG "HyruleHUDSuite-runtime-"
typedef struct { int32_t magic, rupee; uint64_t start; } Seg;   /* hhs_rt.c's Shared on Linux */
static char planted[8][128]; static int nplanted;
static pid_t kids[4]; static int nkids;
static void seg_path(char *out, size_t n, long pid) { snprintf(out, n, "/dev/shm/" SEG "%ld", pid); }
static int seg_stat(long pid, struct stat *st) { char p[128]; seg_path(p, sizeof p, pid); return stat(p, st); }
static void seg_unlink(long pid) { char p[128]; seg_path(p, sizeof p, pid); unlink(p); }
static void seg_cleanup(void) {
    for (int i = 0; i < nkids; i++) { kill(kids[i], SIGKILL); waitpid(kids[i], NULL, 0); }
    nkids = 0;
    seg_unlink(getpid());
    for (int i = 0; i < nplanted; i++) unlink(planted[i]);
    nplanted = 0;
}
static void seg_plant(long pid, const Seg *v) {   /* creates the segment as another process of the suite would */
    char n[96], p[128];
    snprintf(n, sizeof n, "/" SEG "%ld", pid); seg_path(p, sizeof p, pid);
    if (nplanted < 8) snprintf(planted[nplanted++], sizeof planted[0], "%s", p);
    int fd = shm_open(n, O_RDWR | O_CREAT, 0600);
    if (fd >= 0) { if (ftruncate(fd, 4096) == 0) (void)!pwrite(fd, v, sizeof *v, 0); close(fd); }
}
static int seg_read(long pid, Seg *v) {
    char p[128]; seg_path(p, sizeof p, pid);
    int fd = open(p, O_RDONLY);
    if (fd < 0) return 0;
    const int ok = pread(fd, v, sizeof *v, 0) == (ssize_t)sizeof *v;
    close(fd);
    return ok;
}
static pid_t spawn(int stay) { pid_t k = fork(); if (k == 0) { if (stay) for (;;) pause(); _exit(0); } if (k > 0 && stay) kids[nkids++] = k; return k; }

static void shm_checks(const char *so) {
    const char *v = "shm";
    struct stat st;
    const long me = (long)getpid();
    atexit(seg_cleanup);
    seg_cleanup();
    /* (a) the segment of this process: right name, mode 0600, 4096 bytes */
    int r = run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    int ok = r == 1 && seg_stat(me, &st) == 0;
    char d[96] = ""; if (ok) snprintf(d, sizeof d, "mode %o, size %lld", (unsigned)(st.st_mode & 0777), (long long)st.st_size);
    result(v, "init creates HyruleHUDSuite-runtime-<pid>, mode 0600, 4096 bytes", ok && (st.st_mode & 0777) == 0600 && st.st_size == 4096, d);
    /* (b) the sweep removes the segment of a dead process */
    pid_t dead = spawn(0); waitpid(dead, NULL, 0);
    Seg z = {0x53484855, 0, 0};
    seg_plant(dead, &z);
    ok = seg_stat(dead, &st) == 0;
    run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    result(v, "sweep unlinks the segment of a dead pid", ok && seg_stat(dead, &st) != 0, "");
    seg_unlink(dead);
    /* (c) ... and leaves a live process's alone */
    pid_t live = spawn(1);
    seg_plant(live, &z);
    run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    result(v, "sweep leaves the segment of a live pid", seg_stat(live, &st) == 0, "");
    seg_cleanup();
    /* (d) an object of our own pid left by an earlier process (other start time) is reset; one with our start time is kept */
    Seg old = {0x53484855, 1, 12345};
    seg_unlink(me); seg_plant(me, &old);
    r = run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    Seg a = {0}; ok = seg_read(me, &a);
    snprintf(d, sizeof d, "rupee_present %d, start %llu", (int)a.rupee, (unsigned long long)a.start);
    result(v, "start guard resets a stale segment with our pid", r == 1 && ok && a.rupee == 0 && a.start != 12345 && a.start != 0, d);
    Seg same = a; same.rupee = 1;
    seg_unlink(me); seg_plant(me, &same);
    run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    Seg b = {0}; ok = seg_read(me, &b);
    result(v, "start guard keeps a segment with our start time", ok && b.rupee == 1 && b.start == a.start, "");
    /* (e) shm_open failing: the mod still starts (local data), and no segment appears */
    seg_unlink(me);
    fail_shm = 1;
    r = run_init(so, HSML_VERSION, sizeof(HsmlApi), NULL);
    fail_shm = 0;
    result(v, "shm_open failing: init still succeeds, hooks set, no segment", r == 1 && hook_calls == EXPECT_HOOKS && seg_stat(me, &st) != 0, "");
    seg_cleanup();
}

int main(int argc, char **argv) {
    if (argc == 3 && !strcmp(argv[1], "--shm")) { shm_checks(argv[2]); return fails ? 1 : 0; }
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
