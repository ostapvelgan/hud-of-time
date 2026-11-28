# NOTICE — HUD of Time

Copyright (c) 2026 PixelSage. This repository contains files under different licenses. **Mandatory terms are the licenses below;
the credit request in CONTRIBUTING.md is a friendly request, not a license condition.**

## License map
| Files | License |
|---|---|
| Everything not listed below (Lichii edition, mod gameplay code, build tools, runtime adapter, docs) | MIT — `LICENSE` |
| `hsml/src/core/longshot/host/hhs_core.c` | **GPL-3.0-or-later** — `LICENSE-GPL-3.0.txt`. Contains `gamedata_entry()`, adapted from Longshot's `host/oot_state_tap.c` (Longshot, GPL-3.0-or-later, https://git.magicbean.dev/MagicBeanDev/Longshot) |
| `hsml/runtime/include/hos.h` | **GPL-3.0-or-later** — re-declares the host API of Longshot/Hookshot (`host/hos.h`, GPL-3.0-or-later) and the guest-context layout of a64-kit `rt/a64.h` (GPL-2.0-or-later) for binary compatibility |
| `legacy-native/longshot-patch-GPL-3.0/` | **GPL-3.0-or-later** — a diff against Longshot containing Longshot's own lines |
| `hsml/runtime/third_party/hsml/` | MIT — HSML API header, Copyright (c) 2026 ClaudioSchmidt (Clausioporosis); see `LICENSE` beside it |
| `hsml/runtime/third_party/zstd/` | BSD-3-Clause (or GPL-2.0) — Copyright (c) Meta Platforms, Inc. and affiliates; see `LICENSE` beside it |

## Built binaries
- **Lichii edition** (`exefs/*.ips`, `exefs/subsdkN`, RomFS): built only from MIT files → MIT.
- **HSML edition DLLs** compile in `hhs_core.c` and `hos.h` → the DLLs are distributed under **GPL-3.0-or-later**; this repository is
  their complete corresponding source (it rebuilds the published DLLs byte-for-byte; see `docs/SOURCE_STATUS.md`).
- MIT-licensed files may be reused on their own under MIT, including in non-GPL projects, as long as they are not combined with the
  GPL files above.
- The `hsml/runtime` files under MIT are also distributed by PixelSage under GPL-3.0-or-later inside the published Infinite Magic / Full Magic Radiance source archives.

## Historical notices kept as records (they do not change the licenses above)
- `hsml/runtime/packages/published/*/` — `hhs-package.json` and `NOTICES.txt` exactly as inside the published GameBanana ZIPs; they quote
  the CC BY-NC-ND 4.0 notice those packages were released with. They are kept unchanged as a record of the published files.
- `hsml/runtime/packages/*.json` — package templates; their `license` block still describes the published packages. Update it before
  packaging a new release (the HSML DLLs are GPL-3.0-or-later, see above).
- `docs/HOOKS.md`, `lichii/registry/memory_registry.json` — game addresses and 4-byte original instruction words used as signatures
  (factual interoperability data).

## Game data
No game files are included. Builds read the user's own dump. Do not redistribute decoded game data.

## Trademarks
The Legend of Zelda and Ocarina of Time are trademarks of Nintendo. This is an unofficial fan project, not affiliated with or endorsed by Nintendo.
