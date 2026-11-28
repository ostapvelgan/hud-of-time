# Contributing and community ports

Forks, fixes, new features and ports to other recompilations or emulators are welcome. PixelSage offers the existing Lichii and Longshot (HSML) releases with reduced active maintenance.
Ports are maintained by their authors; future recompilation/HSML compatibility and regular PR review are not promised.

## What the licenses require (mandatory)
- Keep the copyright and license notices: `LICENSE`, `LICENSE-GPL-3.0.txt`, `NOTICE.md`, and the notices in `third_party/`.
- MIT files: keep the MIT notice in copies or substantial portions.
- GPL-3.0-or-later files (see NOTICE.md) and any HSML DLL you distribute: provide the complete corresponding source under
  GPL-3.0-or-later and keep those files' license.

## What we kindly ask (not a license condition)
- Credit visibly, e.g. "Based on HUD of Time by PixelSage", with links to the original release
  (https://gamebanana.com/mods/738051) and to this repository.
- Name your port so players can tell it apart from the PixelSage release (e.g. "HUD of Time — <platform> community port").
- Tell us about your port in an issue — we are happy to link to it.

## Please never
- commit or distribute game files, decoded executables, keys or saves;
- include other authors' mods without their permission.

## Pull requests
Describe what changed and how you tested it (game update v131072, platform + version, other mods enabled). Keep the Lichii and HSML
editions in step where a change affects both. Bug reports: include the exact release file and the relevant `eden_log.txt` / `hsml.log` lines.
