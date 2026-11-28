# Architecture — HUD of Time

The feature is implemented twice, once per platform family, from the same reverse-engineered knowledge of the game
(the same hook sites, the same game functions). The two implementations do not share code.

## Lichii edition (`lichii/`)
- Lichii runs the Switch executable, so the mod is a Switch ExeFS mod: a small freestanding AArch64 module (`exefs/subsdk9`)
  plus an IPS32 patch for `main`.
- Source: AArch64 assembly in `lichii/src/time/hud.s` (+ `hud_geometry.py`, shared `lichii/src/shared/notify_relocate.s`). `lichii/hhs/` is the build library: keystone assembler, NSO writer, IPS32 writer,
  and checks against `lichii/registry/memory_registry.json`, which pins every hook (with the original instruction), bridge,
  pointer slot and module slot used by any Hyrule HUD Suite mod, Lichii's built-in patches and known third-party mods.
- Mechanism: at each hook site the IPS writes a `bl`/`b` into a short bridge in main's unused code padding; the bridge loads a
  pointer from a BSS slot and jumps to the module, or falls through to the original call when the module is not loaded.
  The module fills its slots in its init function. It calls game functions directly by their main offsets.
- `lichii/build.py --only <keys>` assembles, verifies every original instruction against your decoded `text.bin`, and
  writes deterministic ZIPs. `lichii/tests/` emulate the module with Unicorn.

## HSML edition (`hsml/`)
- Longshot/Hookshot are static recompilations: each Switch function `X` becomes a native function `f_<0x80020000+X>`.
  HSML loads mod DLLs and lets them hook those functions.
- Gameplay code: `hsml/src/mods/time/longshot/host/*.c` — C written against the recompilation's host API
  (`hos_call_guest`, guest memory accessors). It was first compiled *into* Longshot (the legacy native edition) and is
  compiled **unchanged** into the DLL.
- Runtime layer: `hsml/runtime/hhs_rt.c` + `include/hos.h` stand in for the port's host API inside a DLL: they resolve the
  port's `f_` symbols through HSML (`HostOf`/`HostSym`), install the hooks listed in `hsml/runtime/gen/*_sites.c`, and keep the
  mod off if anything is missing. `include/hos.h` mirrors the guest register context layout of the a64-kit runtime.
- Site tables: `hsml/src/mods/*/longshot/nx2/hhs_sites/*.json` (human-written) → `hsml/runtime/tools/gen_sites.py` →
  `hsml/runtime/gen/*_sites.c` (generated, committed for reference).
- `hsml/runtime/build.ps1` builds one DLL per variant with llvm-mingw; `hsml/runtime/tools/make-package.ps1` writes the ZIP
  from `hsml/runtime/packages/*.json` (`hhs-package.json` metadata; the retired Manager read it, HSML ignores it).

### Clock plate data
The clock's number plate reuses records of the game's own `PaNumDisplay_00` layout. They are never stored in the source:
the Lichii builder reads them from your `PaNumDisplay_00.buil`, the HSML DLL reads them from the game's RomFS at start-up
(`hsml/runtime/mods/time/time_rt.c`, zstd). Consequence: the **published Lichii binary contains game-derived bytes**.

## Shared vs independent components
| Component | Shared with other PixelSage repos | Modify independently? |
|---|---|---|
| `lichii/hhs/`, `lichii/registry/`, `lichii/src/common`, `lichii/src/shared` | identical copy in the HUD of Time, Rupee and Armory repos | yes, but keep the registry in sync if you add hooks |
| `hsml/runtime/` (except `mods/`, `packages/`, `gen/`), `hsml/src/core/` | identical copy in the HUD of Time, Rupee, Armory (and Masquerade) repos | yes; it is the port adapter |
| mod sources (`lichii/src/<mod>`, `hsml/src/mods/<mod>`, `hsml/runtime/mods/<mod>`) | no | yes |
| `legacy-native/` | historical; the retired native rebuild installer | not maintained |
