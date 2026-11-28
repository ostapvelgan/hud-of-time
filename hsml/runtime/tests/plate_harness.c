/* Offline test: runtime/mods/time/time_rt.c's plate generator against a game folder (read only); writes the blob. */
#include "hhs_rt.h"
#include <stdio.h>
#include <stdarg.h>
extern const unsigned char *hhs_rt_time_plate; extern int hhs_rt_time_plate_ready;
int hhs_time_rt_prepare(void);
static const char *dir;
const char *hhs_rt_game_dir(void) { return dir; }
void hhs_rt_log(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap); printf("\n"); }
void hos_log(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap); printf("\n"); }
const HhsRtMod hhs_rt_mod = {"test", "0", "", 0, 0, 0, 0};
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    dir = argv[1];
    hhs_time_rt_prepare();
    if (!hhs_rt_time_plate_ready) return 1;
    uint32_t len; memcpy(&len, hhs_rt_time_plate, 4);
    FILE *f = fopen(argv[2], "wb"); fwrite(hhs_rt_time_plate, 1, 0x100 + len, f); fclose(f);
    return 0;
}
