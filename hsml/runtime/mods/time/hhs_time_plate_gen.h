/* (hhs runtime) HUD of Time's clock plate records. Native builds make this header at build time
   (nx2/hhs_gen_time.py); the runtime DLL makes the same bytes when it starts, from the game's own RomFS
   (runtime/mods/time/time_rt.c), so hhs_time.c is compiled unchanged. Nothing from the game is in the package. */
#ifndef HHS_TIME_PLATE_GEN_RT_H
#define HHS_TIME_PLATE_GEN_RT_H
extern const unsigned char *hhs_rt_time_plate;
extern int hhs_rt_time_plate_ready;
#define HHS_TIME_PLATE_READY (hhs_rt_time_plate_ready)
#define hhs_time_plate_blob (hhs_rt_time_plate)
#endif
