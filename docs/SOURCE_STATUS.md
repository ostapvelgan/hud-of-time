# Source status — which source builds which published file

Verified on 2026-11-25 by building this repository's sanitized tree in an isolated temporary copy: Lichii builds with the
owner's own decoded `text.bin`/`PaNumDisplay_00.buil` and Python 3.13 + keystone/unicorn; HSML builds with llvm-mingw
(clang 23.1.5, the version Longshot 3.0.0's launcher installs). Published files = the GameBanana downloads listed in `RELEASES.md`.

| Published file | Source | Build | Result |
|---|---|---|---|
| Lichii `hud_of_time_v13_-_12_hour.zip` / `-_24_hour.zip` (v1.3a/b) | `lichii/` (`src/time/hud.s`, build keys `time-12`, `time-24`) | `python lichii/build.py --text … --plate … --only time-12 time-24` | whole ZIP **byte-identical** (both) |
| HSML `hud_of_time_v14_-_12_hour_hsml_.zip` / `-_24_hour_hsml_.zip` (v1.4f/e) | `hsml/src/mods/time`, `hsml/runtime` (release revision of `hhs_rt.c`/`include/hos.h`) | `hsml/runtime/build.ps1 -Only time` | DLL **byte-identical** (both); ZIP metadata = `hsml/runtime/packages/published/` |

Byte-identical results depend on the same toolchain versions; other compilers will build working but different binaries.
No gameplay test was run as part of this check.

Runtime revision: `hsml/runtime/hhs_rt.c` and `include/hos.h` are the revision released with these DLLs (the same files are in the
published Infinite Magic v1.0 (HSML) Source ZIP). A later revision (in the Hyrule Masquerade repository) adds optional
`hos_mem_region`/`hos_main_build_id` hooks and builds different, untested DLLs for these mods.
