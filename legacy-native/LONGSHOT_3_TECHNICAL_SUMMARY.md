# Hyrule HUD Suite for Longshot — Longshot 3.0 technical summary (installer 2.0, core 6)

Date: 2026-11-20. Baseline: Longshot **v3.0.0** (`09cbdd97`, the stable tag), compared with **aa95d35**
(`v3.0.0-rc.4-12`, the nightly our 1.1-preview packages were built and verified on) and **v2.1.0** (last 2.x stable).
Launcher: **Longshot Launcher v1.0.0** (`67ee5f8`, 2026-11-18). Both read from the official repositories at
git.magicbean.dev (read-only local clones of `Longshot` v3.0.0 and `LongshotLauncher` v1.0.0).

## 1. Why the 1.1-preview installer refused v3.0.0

`install.ps1` (core 5) inserted two lines into `nx2/oot_patches.py` at exact text anchors:

| Anchor | aa95d35 | v3.0.0 |
|---|---|---|
| `    out = solver` + `    return out, counts, lines` (end of `patch_file`) | present once | **gone**: five new passes now follow the solver pass (`patch_cloth_time`, `patch_cloth_solve`, `patch_turn_rate`, `patch_horse_jump`, `patch_floor_carry`, `patch_song_cue`) |
| `        total.update(c)` + `    for what in done:` (in `report`) | present | present |
| `static volatile float ui_ex, ui_ey, ui_wx = 1.0f, ui_fit = 1.0f;` (`host/hos_wide_ui.c`) | present | present |

The first anchor failing is exactly the message users saw ("has changed where the suite connects (nx2\oot_patches.py)").
Nothing was written: the old installer checked before writing. v2.1.0 never had `patch_file(s, name, protect_hearts=False)`
nor `host/hos_wide_ui.c`, so 2.x was never supported by any suite package (now reported plainly instead of
"sources not found").

## 2. What changed in Longshot that matters to the suite (aa95d35 → v3.0.0, 348 commits)

| Area | Change | Effect on the suite | What we did |
|---|---|---|---|
| `nx2/oot_patches.py` | +757 lines: new fps passes after the solver; `touches()` and `mentioned_addresses()` for guest locals | Old text anchor broken | Connect by **wrapping** `patch_file`/`report` (section 3) |
| `nx2/guest_locals.py` (new) | **Guest registers and flags as C locals**, on by default. A function keeps its registers in the context only if `oot_patches.touches(text)` says a patch changes it, or it names a patched address | **Critical**: our host hooks read and write `c->x[..]`. A hooked function given locals would see a stale context | Our edits run *inside* `patch_file`, which `touches()` calls, so every function a suite site changes keeps its context. Our mark contains `(nx2/oot_patches.py`, so Longshot's own `check_patched()` also stops the lift if one got locals anyway |
| `nx2/lifted_c.py` | "The lift writes LF or CRLF" | Our entry/guard head regex needed `\n` | Core 6 accepts `\r?\n` and inserts with the file's own line end |
| `nx2/entry_hooks.py` (new) | `ENTRY_HOOK_SYM(sym)`: host hooks at SDK *symbol* entries | Not usable for game functions (by symbol, SDK module only) | Not used; documented |
| `nx2/make_game.py` | Lift key = modules reachable by `import` from the lift + every `.c .h .cpp .hpp .txt .json` under `nx2/` and the kit; host/ compiled after the lift | `nx2/hhs_sites/*.json` and `hhs_patches.py` still re-lift on change; `hhs_gen_time.py` (importlib) is not in the key | Regen token for missing build-time data (section 4) |
| Cold first build (#1569) | The romfs is unpacked alongside the lift | HUD of Time's plate data was skipped in the staging cold build | `generate()` waits for the unpack (`<game>/.game` → `romfs`); stops the build if the data cannot be made |
| Host object cache (`nx2/build.py` `renderer_deps`) | A host object's key = its source + flags + the headers its **previous** compile read (depfile) | A header that appears later through `__has_include` never invalidates the object: HUD of Time kept its plate-less build-1 object (the in-game regression) | Core 7: the plate header is included always; the installer writes a placeholder until the build makes the data; content keys mean fixed ZIP timestamps and variant switches are safe |
| Lift / object stores | `LONGSHOT_LIFT_STORE`, `LONGSHOT_OBJ_STORE` (Launcher sets them): a lift with the same key is reused | A reused lift skips `report()`, so HUD of Time's generated header is not made again | Regen token |
| Hot list, `split_hot.py`, `-O2` hot functions | Function placement across files | None (per-file patching, strict total counts) | — |
| Host API (`hos.h`, `a64.h`) | `hos_log`, `hos_guest_range`, `hos_sys_alloc`, `GP`, `recomp_*`, `a64_lookup`, `hos_now_ns`, `hos_present_count`, `Ctx` unchanged | None | All six suite C files compile clean against v3.0.0 headers |
| `host/hos_wide_ui.c` | New Insert-menu **HUD layout** row (Screen's edges / Middle 16:9, option 71); `RULE_HELD_RIGHT` for the text box's choices | At Middle 16:9 `ui_ex` = 0 — our side shift already follows it | Accessors appended at end of file (section 3); `ui_ey` now logged |
| Game folder layout | Packaged builds: `longshot.exe` in the folder is a small setup, the game is `bin\longshot.exe`; `mods\` stays beside `image.bin` | RomFS placement unchanged; game-folder detection widened | `Hhs-IsGame`: longshot.exe, bin\longshot.exe, image.bin or longshot_version.txt |
| ExeFS patches | README and `docs/mods.md` v3.0.0: `exefs` patches are **not applied** ("logged ... not applied") | No ExeFS route on Longshot 3.0 | Source modification remains necessary; kept minimal (two appended blocks) |
| `nx2/image.py` | New `lookups()` fast paths | Only affects the user's personal `lichii-port` (IPS before translation), not the suite | Flagged for the personal setup (not re-tested) |

Our 23 release hook sites (44 addresses incl. targets, labels and the dev probe) appear in none of Longshot's own patch files
(`oot_patches.py`, `oot_wide.py`, `oot_fov.py`, `oot_shadow.py`, `oot_jitter.py`, `lift_fixes.py`, `addresses.*`) in
aa95d35 or v3.0.0.

## 3. The new connection (core 6): structural, not version-based

Both edits are appended, marked blocks; nothing inside Longshot's functions is edited.

```python
# >>> Hyrule HUD Suite (hhs): added by the suite's installer, taken out by its uninstaller. ...
def _hhs_connect():
    ...                                   # no hhs_patches.py: stop if site files exist, else do nothing
    import hhs_patches
    global patch_file, report
    patch_file, report = hhs_patches.wrap(patch_file, report)
_hhs_connect()
# <<< Hyrule HUD Suite (hhs)
```
(inserted before `if __name__ == "__main__":`), and in `host/hos_wide_ui.c`:
```c
float hos_wide_ui_side_shift(void) { return ui_ex; }
float hos_wide_ui_vertical_shift(void) { return ui_ey; }
```

**Install-time checks** (`hhs-longshot.ps1` `Hhs-Check`, on the file *as Longshot shipped it*, suite lines removed first):
`patch_file(s, name, protect_hearts=False)` and `report(paths, counts, protect_hearts=False)` defined once; `patch_file`
ends in a three-value return; no `from oot_patches import patch_file/report` anywhere in `nx2/`; some module calls
`oot_patches.patch_file(`; if `guest_locals.py` exists: `lift.py` asks `oot_patches.touches`, `touches()` calls
`patch_file`, and `PATCH_MARK` is still `"(nx2/oot_patches.py"`; `ui_ex`/`ui_ey` declared once and assigned from the
planner (`ui_ex = ex`, `ui_ey = ey`); no accessor of that name already defined.

**Build-time checks** (`hhs_patches.wrap`): signatures by `inspect`, result shape `(str, counts, list)`, then the strict
site count (every site found exactly once, no two at one place) — unchanged from core 5. The stop message now says what
to do in plain words.

**Forward compatibility, demonstrated:** the same checks pass on 3.0.0-rc.4, aa95d35, v3.0.0 and today's `main`
(`3df5c13`). A future Longshot that keeps these points needs no new package. One that changes a point is refused
before any file is written, with the failed check named in `diagnostics.log`.

**Other installer changes:** every source folder is checked first and only compatible ones are touched (an
incompatible one is named, left byte-identical, and still builds without the suite); core 1–5 inline lines are
recognised and removed (migration); files are written beside and moved into place (the Launcher hard-links unchanged
parts between versions; a link elsewhere is never changed); removing the last suite mod takes both blocks, the core
and stale `.pyc` out, restoring Longshot's files byte for byte; stale files of an older package of the same mod are
removed; a missing generated header writes one small `nx2/hhs_sites/<family>.regen.txt` token so the next build
translates again (kept stable until the build makes the data); originals kept once in
`%LOCALAPPDATA%\HyruleHUDSuite\originals\`; `diagnostics.log` records version, source signatures, state, result.

## 4. Rebuild workflow (verified in the Launcher v1.0.0 source)

- Launcher command line: only `--launch <folder>` and `--play [<folder>]` (`Core/CommandLine.cs`). **No rebuild flag.**
- Launcher window: choosing an already-built version shows **Rebuild {version}** (`JobKind.Rebuild`), built from the
  game files picked in the wizard.
- What the Launcher runs (`Core/MakeGameCommand.cs`): `<toolchains>\<tag>\LongshotBuilder\tools\python\python.exe -I
  tools\nx2\make_game.py --update <folder> --work <home>\work` (or `settings.json` `work`), env
  `LONGSHOT_OBJ_STORE=<work>\obj-store`, `LONGSHOT_LIFT_STORE=<work>\lift-store`, `LONGSHOT_OBJ_STORE_GB=4`,
  `LONGSHOT_LIFT_STORE_KEEP=2`, `RX_CPM`/`EMSDK` from tools, `LONGSHOT_SETUP_BASE`/`_PORTABLE`/`_ARGS` removed,
  DLSS/FSR/XeSS flags from `settings.json`. `--update` rebuilds from the folder's kept game files and keeps saves,
  `longshot_options.ini`, `longshot_env.txt`, `mods` and caches (README "Updating").
- Builder without the launcher: `LongshotBuilder.exe --cli --update <folder>` (README).

`Rebuild Longshot.cmd` (`rebuild.ps1`) reproduces the Launcher's command exactly for Launcher builds (keeping the
folder's `builder=` stamp as `LONGSHOT_BUILDER_EXE`), uses `--cli --update` for a builder without the launcher, and only
prints the command for a source checkout. Detection: `LONGSHOT_LAUNCHER_HOME`, `%LOCALAPPDATA%\LongshotLauncher`, a
portable launcher's `LongshotLauncher-data` (asked once, remembered), `builds.json` entries, each folder's
`longshot_version.txt`, the version's `toolchain.json`.

## 5. Hyrule Armory equipment ownership (root cause, both platforms)

**Report:** Hyrule Armory "unlocks" the Kokiri Sword and Hylian Shield before they are obtained.

**Root cause: Hyrule Armory Sync's Armory-mode list filter, Lichii v1.0 and Longshot 1.1-preview alike.**
- The equipment array the drawer lists has an entry for every sword and shield, obtained or not. The entry getter
  `0xA6EF20` returns variant 0 even when no variant is owned.
- The game's own filter `0x596AF0` keeps an entry only when `0x5963E0(pouch, &name, 1, 0)` (the pouch's owned count,
  read through GameData) is ≥ 1. Sync replaces that filter in Armory mode (`drawer_v07.s on_filter`,
  `hhs_sync_filter`) with a name and age check only. So for child Link the drawer listed Kokiri Sword, Deku Shield and
  Hylian Shield whether found or not. A player who had bought the Deku Shield saw exactly the reported two.
- Selecting one calls the game's equip-by-name `0xA7ACD0(pouch, &name, 3, 0)`, which equips it. That is the "unlock":
  the save's equipped-sword/shield strings now name gear Link does not own.

**Ruled out:**
- *Default equipment:* `GameDataList.Product.110` has empty defaults for both equipped strings (`ResetTypeValue 8`).
- *Save writes by the mod:* neither module writes the save. They only call the game's own equip and unequip.
- *Unequip removing ownership:* the game's clear `0x33A6A40` (called from 7 game sites) only rewrites the equipped
  members (`0xB6F13A1D`, `0x820A7EA3`, ...) via `0x608A10`. It never calls the count accessors.
- *HUD fabrication:* Hyrule Armory (HUD) only displays the equipped strings. It showed affected gear because Sync had
  equipped it.

**Fix (Sync v1.1, Armory v1.1; Lichii and Longshot):**
1. The Armory-mode filter also asks `0x5963E0(pouch, name, 1, 0) >= 1`, with the same arguments as the native filter.
2. The release re-checks the count before the native equip-by-name.
3. The HUD frame shows equipped gear only when owned (protects saves already affected, without modifying them).
Age rules, Unequip cells, R/Item Quick Select and all other behaviour are unchanged. Lichii: `.ifdef ARMORY_OWNED` /
`.if OWNED_HUD` behind new build keys `armory-sync-v101`, `armory-release-v101`, `armory-release-nin-v101`. The v1.0
keys still rebuild the released ZIPs byte for byte (the unshipped "start on blank" edit is now `.ifdef SYNC_START_BLANK`,
off). Already-affected saves keep the unowned gear equipped until the player changes it in the drawer or pause menu.
Nothing repairs saves automatically, on purpose.

## 6. HUD coordination (Priority 4)

Unchanged code paths: Rupee X = `-2782 - side_shift`; HUD of Time is a clone under `N_ScaleL_00` (moves with the
planner); notify relocation reads the same shift. v3.0's only planner changes are the HUD-layout row (Middle 16:9 →
`ui_ex` = 0, followed) and a text-box rule we don't use. 16:9 and 21:9 behaviour therefore carries over from the
user-confirmed aa95d35 state. **Pre-existing gap, unverified:** below 16:9 (16:10, 4:3) the planner also moves
top/bottom panes by `ui_ey` and scales the HUD. Rupee (NumDisplay, not planned) does not follow `ui_ey`. Core 6 logs
`vshift=` in the `[hhs:layout]` line so a 16:10 test gives the numbers needed for a proper fix. No lift was added.

## 7. Files

`native/src/core/longshot/nx2/hhs_patches.py` (core 6), `native/src/package/{install.ps1, hhs-longshot.ps1,
rebuild.ps1, Rebuild Longshot.cmd, README.template.txt, REBUILD_README.txt}`, `native/src/mods/armory-sync/.../hhs_sync.c`,
`native/src/mods/armory/.../hhs_armory.c`, `native/src/core/longshot/host/hhs_notify.c`, `native/tools/package.py`,
`native/tests/test_installer.ps1`. Lichii: `src/equipment/{drawer_v07.s, drawer_v08.s, drawer_sync.s, gear_frames.s}`,
`hhs/mods.py`, `readme/armory-*-v101.txt`, `readme/armory-sync-release.txt` (restored to the released text; the unshipped
text is kept in `reference-only/unshipped/`), `tools/make_armory_xbox_v11.py`, `tests/test_armory_sync_v101.py`,
`tests/test_armory_v101.py`, `tests/test_armory_drawer_v09.py` (mod-key indirection only). Backup of the pre-change
native sources: `native/backup/core5-20261120/`.

## Version numbers (2026-11-20)

Public mod versions are Major.Minor, one minor step over the last published release:
Always-On Rupee Counter v1.1 -> **v1.2** (Longshot), HUD of Time v1.3 -> **v1.4** (Longshot), Hyrule Armory v1.0 -> **v1.1** and Hyrule Armory Sync v1.0 -> **v1.1** (Lichii and Longshot), Hyrule HUD Suite - Rebuild Longshot **v1.0** (first release). The Lichii Rupee Counter and HUD of Time have no changes, so they stay v1.1 / v1.3. The installer and core keep their own numbers (installer 2.0, core 6). Internal build keys keep their names (`armory-sync-v101`, `armory-release-v101`, `armory-release-nin-v101`). The "ready" log lines read v1.1 (`[armory] v1.1 ready`, `[armory-sync] v1.1 ready`); that label change altered only those strings, and the staging build and all tests were run again after it.
