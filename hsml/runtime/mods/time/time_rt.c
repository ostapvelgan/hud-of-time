/* (hhs runtime) HUD of Time: the clock plate's records, made when the mod starts from the player's own game files, as
   the native build makes them at build time (native/src/mods/time/longshot/nx2/hhs_gen_time.py, which this follows line
   for line): <game>\romfs\UI\Layout2Archive\Common.Product.100.Nin_Ounce_NVN2.blarc.zs, zstd with the game's own
   dictionaries (romfs\Pack\ZsDic.pack.zs), PaNumDisplay_00.buil from that SARC, checked against its known SHA-256, then
   the original number plate's two materials, pictures and shaders relocated. Any failure leaves the plate not ready:
   hhs_time.c then keeps HUD of Time off and says so, as the native build does without its data. */
#include "hhs_rt.h"
#include "../../third_party/zstd/lib/zstd.h"
#ifdef _WIN32
#include <bcrypt.h>
#else
#define _fseeki64 fseeko   /* (Linux: 64-bit off_t) */
#define _ftelli64 ftello
#endif
#include <stdio.h>
#include <stdlib.h>

const unsigned char *hhs_rt_time_plate;
int hhs_rt_time_plate_ready;

static const char PLATE_HASH[] = "2f8e7ef204c2a60b74aa3f9e09e834be5a6087371f820832f1d885770cab4f96";
#define PLATE_MATERIAL (13 + 12 + 20)

typedef struct { unsigned char *p; size_t n; } Buf;

static Buf read_file(const char *path) {
    Buf b = {0, 0};
    FILE *f = fopen(path, "rb");
    if (!f) return b;
    if (_fseeki64(f, 0, SEEK_END) == 0) {
        long long n = _ftelli64(f);
        if (n > 0 && n < (1LL << 30) && _fseeki64(f, 0, SEEK_SET) == 0 && (b.p = malloc((size_t)n)) != NULL) {
            if (fread(b.p, 1, (size_t)n, f) == (size_t)n) b.n = (size_t)n;
            else { free(b.p); b.p = NULL; }
        }
    }
    fclose(f);
    return b;
}

/* one zstd frame (with ddict when given) into a new buffer */
static Buf unzstd(const Buf in, const ZSTD_DDict *dict) {
    Buf out = {0, 0};
    ZSTD_DCtx *d = ZSTD_createDCtx();
    if (!d) return out;
    if (dict) ZSTD_DCtx_refDDict(d, dict);
    size_t cap = 1 << 20;
    const unsigned long long known = ZSTD_getFrameContentSize(in.p, in.n);
    if (known != ZSTD_CONTENTSIZE_UNKNOWN && known != ZSTD_CONTENTSIZE_ERROR && known < (1ULL << 31)) cap = (size_t)known + 1;
    out.p = malloc(cap);
    ZSTD_inBuffer ib = {in.p, in.n, 0};
    while (out.p) {
        ZSTD_outBuffer ob = {out.p, cap, out.n};
        const size_t r = ZSTD_decompressStream(d, &ob, &ib);
        out.n = ob.pos;
        if (ZSTD_isError(r)) { free(out.p); out.p = NULL; out.n = 0; break; }
        if (r == 0) break;
        if (out.n == cap) {
            unsigned char *q = cap < (1u << 30) ? realloc(out.p, cap * 2) : NULL;
            if (!q) { free(out.p); out.p = NULL; out.n = 0; break; }
            out.p = q; cap *= 2;
        }
    }
    ZSTD_freeDCtx(d);
    return out;
}

/* SARC entries: callback(name, data, size); stops when it returns nonzero */
static int sarc_each(const Buf b, int (*fn)(const char *, const unsigned char *, size_t, void *), void *u) {
    if (b.n < 0x14 || memcmp(b.p, "SARC", 4) || b.p[6] != 0xff || b.p[7] != 0xfe) return 0;   /* (little-endian only) */
    uint16_t h; uint32_t data; memcpy(&h, b.p + 4, 2); memcpy(&data, b.p + 12, 4);
    if ((size_t)h + 12 > b.n || memcmp(b.p + h, "SFAT", 4)) return 0;
    uint16_t sh, count; memcpy(&sh, b.p + h + 4, 2); memcpy(&count, b.p + h + 6, 2);
    const size_t off = (size_t)h + sh, names = off + 16 * (size_t)count + 8;
    for (uint32_t i = 0; i < count; i++) {
        if (off + 16 * (size_t)i + 16 > b.n) return 0;
        uint32_t n, s, t; memcpy(&n, b.p + off + 16 * i + 4, 4); memcpy(&s, b.p + off + 16 * i + 8, 4); memcpy(&t, b.p + off + 16 * i + 12, 4);
        const size_t j = names + 4 * (size_t)(n & 0xFFFFFF);
        if (j >= b.n || (size_t)data + t > b.n || s > t) return 0;
        const char *name = (const char *)b.p + j;
        if (!memchr(name, 0, b.n - j)) return 0;
        if (fn(name, b.p + data + s, t - s, u)) return 1;
    }
    return 0;
}

typedef struct { ZSTD_DDict *d[64]; unsigned id[64]; int n; } Dicts;
static int add_dict(const char *name, const unsigned char *p, size_t n, void *u) {
    (void)name;
    Dicts *ds = u;
    if (ds->n < 64 && (ds->d[ds->n] = ZSTD_createDDict(p, n)) != NULL) ds->id[ds->n] = ZSTD_getDictID_fromDict(p, n), ds->n++;
    return 0;
}
typedef struct { const unsigned char *p; size_t n; } Found;
static int find_plate(const char *name, const unsigned char *p, size_t n, void *u) {
    const char *base = strrchr(name, '/');
    if (strcmp(base ? base + 1 : name, "PaNumDisplay_00.buil")) return 0;
    ((Found *)u)->p = p, ((Found *)u)->n = n;
    return 1;
}

#ifdef _WIN32
static int sha256_hex(const unsigned char *p, size_t n, char out[65]) {
    unsigned char h[32];
    if (BCryptHash(BCRYPT_SHA256_ALG_HANDLE, NULL, 0, (PUCHAR)p, (ULONG)n, h, 32)) return 0;
    for (int i = 0; i < 32; i++) sprintf(out + 2 * i, "%02x", h[i]);
    return 1;
}
#else
static int sha256_hex(const unsigned char *p, size_t n, char out[65]) { return hhs_sha256_hex(p, n, out); }   /* (sha256_linux.c) */
#endif

static uint64_t rd64(const unsigned char *s, size_t n, size_t at, int *ok) {
    uint64_t v = 0;
    if (at + 8 > n) { *ok = 0; return 0; }
    memcpy(&v, s + at, 8);
    return v;
}

/* hhs_gen_time.py plate_records, unchanged */
static unsigned char *plate_records(const unsigned char *src, size_t n, size_t *len) {
    static const size_t layers[2][3] = {{0xC38, 0x12B8, 0x1B48}, {0xCB0, 0x1340, 0x1C38}};
    static const size_t sizes[3] = {0x78, 0x88, 0xF0};
    static const int fields[3][9] = {{0x00, 0x40, -1}, {0x00, 0x20, 0x48, 0x50, 0x58, 0x60, -1}, {0x00, 0x20, 0x30, 0x68, 0x78, 0x88, 0x98, 0xA0, 0xC0}};
    static const char *const allowed[3] = {"ui", "NumBaseSide_00", "NumBaseSide_01"};
    unsigned char records[0x3E0 + 512], strings[512];
    uint16_t pointers[64];
    size_t nrec = 0, nstr = 0, nptr = 0;
    int ok = 1;
    for (int layer = 0; layer < 2; layer++) {
        for (int k = 0; k < 3; k++) {
            const size_t start = layers[layer][k], size = sizes[k], at = nrec;
            if (start + size > n) return NULL;
            memcpy(records + at, src + start, size);
            nrec += size;
            for (int f = 0; f < 9 && fields[k][f] >= 0; f++) {
                const size_t field = (size_t)fields[k][f];
                uint64_t target = rd64(src, n, start + field, &ok);
                if (!ok) return NULL;
                if (start <= target && target < start + size) {
                    target = at + target - start;
                } else {
                    if (target >= n) return NULL;
                    const unsigned char *e = memchr(src + target, 0, n - target);
                    if (!e) return NULL;
                    const size_t slen = (size_t)(e - (src + target)) + 1;
                    int known = 0;
                    for (int i = 0; i < 3; i++) known |= slen == strlen(allowed[i]) + 1 && !memcmp(src + target, allowed[i], slen);
                    if (!known || nstr + slen > sizeof strings) return NULL;   /* (unexpected plate texture reference) */
                    const size_t moved = 0x3E0 + nstr;
                    memcpy(strings + nstr, src + target, slen);
                    nstr += slen;
                    target = moved;
                }
                memcpy(records + at + field, &target, 8);
                pointers[nptr++] = (uint16_t)(at + field);
            }
        }
        const uint32_t idx = 36 + (uint32_t)layer;
        memcpy(records + layer * 0x1F0 + 0x14, &idx, 4);
        for (int f = 0; f < 2; f++) {
            const size_t field = f ? 0x2C : 0x28;
            uint32_t color; memcpy(&color, src + layers[layer][0] + field, 4);
            const uint32_t mapped = color == 0 ? 0 : color == 2 ? 2 : color == 3 ? 5 : 0xFFFFFFFFu;
            if (mapped == 0xFFFFFFFFu) return NULL;
            memcpy(records + layer * 0x1F0 + field, &mapped, 4);
        }
        const uint32_t mat = PLATE_MATERIAL + (uint32_t)layer;
        memcpy(records + layer * 0x1F0 + 0x78 + 0x10, &mat, 4);
    }
    memcpy(records + nrec, strings, nstr);
    nrec += nstr;
    unsigned char *blob = calloc(1, 0x100 + nrec);
    if (!blob) return NULL;
    const uint32_t rl = (uint32_t)nrec, pc = (uint32_t)nptr;
    memcpy(blob, &rl, 4); memcpy(blob + 4, &pc, 4);
    memcpy(blob + 8, pointers, 2 * nptr);
    memcpy(blob + 0x100, records, nrec);
    *len = 0x100 + nrec;
    return blob;
}

#ifdef _WIN32
#define RSEP "\\"   /* (the messages name the game's files with the platform's separator) */
#else
#define RSEP "/"
#endif
int hhs_time_rt_prepare(void) {
    char path[MAX_PATH * 2];
    const char *why = NULL;
    Dicts ds = {0};
#ifdef _WIN32
    snprintf(path, sizeof path, "%s\\romfs\\Pack\\ZsDic.pack.zs", hhs_rt_game_dir());
#else
    snprintf(path, sizeof path, "%s/romfs/Pack/ZsDic.pack.zs", hhs_rt_game_dir());
#endif
    Buf zdic = read_file(path), dic = {0, 0}, raw = {0, 0}, arc = {0, 0};
    if (!zdic.p) why = "romfs" RSEP "Pack" RSEP "ZsDic.pack.zs is missing";
    else if (!(dic = unzstd(zdic, NULL)).p || (sarc_each(dic, add_dict, &ds), !ds.n)) why = "the game's zstd dictionaries could not be read";
    if (!why) {
#ifdef _WIN32
        snprintf(path, sizeof path, "%s\\romfs\\UI\\Layout2Archive\\Common.Product.100.Nin_Ounce_NVN2.blarc.zs", hhs_rt_game_dir());
#else
        snprintf(path, sizeof path, "%s/romfs/UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.blarc.zs", hhs_rt_game_dir());
#endif
        raw = read_file(path);
        if (!raw.p) why = "romfs" RSEP "UI" RSEP "Layout2Archive" RSEP "Common.Product.100.Nin_Ounce_NVN2.blarc.zs is missing";
    }
    if (!why) {
        const unsigned id = ZSTD_getDictID_fromFrame(raw.p, raw.n);
        const ZSTD_DDict *use = NULL;
        for (int i = 0; i < ds.n; i++) if (ds.id[i] == id) use = ds.d[i];
        if (!(arc = unzstd(raw, use)).p) why = "the UI archive could not be decompressed";
    }
    Found plate = {0, 0};
    if (!why && !sarc_each(arc, find_plate, &plate)) why = "PaNumDisplay_00.buil is not in the UI archive";
    char hex[65] = "";
    if (!why && (!sha256_hex(plate.p, plate.n, hex) || strcmp(hex, PLATE_HASH)))
        why = "the game's PaNumDisplay_00.buil is not the expected one (game build e0f3ccfa)";
    size_t len = 0;
    unsigned char *blob = why ? NULL : plate_records(plate.p, plate.n, &len);
    if (!why && !blob) why = "the plate records could not be made";
    for (int i = 0; i < ds.n; i++) ZSTD_freeDDict(ds.d[i]);
    free(zdic.p); free(dic.p); free(raw.p); free(arc.p);
    if (why) {   /* (hhs_time.c keeps the clock off and logs that its data is missing; the hooks still go in, harmlessly) */
        hhs_rt_log("clock plate not made: %s", why);
        hos_log("[hhs:time] runtime: the clock plate was not made from the game files: %s", why);
        return 1;
    }
    hhs_rt_time_plate = blob;
    hhs_rt_time_plate_ready = 1;
    hhs_rt_log("clock plate records (%u bytes) from the game's own PaNumDisplay_00.buil", (unsigned)len);
    return 1;
}
