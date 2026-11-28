Hyrule HUD Suite - Rebuild Longshot v1.0
========================================

Builds your Longshot game again, the same way the Longshot Launcher builds an update, so that Hyrule HUD
Suite mods you installed, changed or removed are in the game. No command line needed.

Use it after you:
- installed one or more Hyrule HUD Suite mods (install them all first, then rebuild once),
- switched a mod's variant (for example 12 Hour to 24 Hour) or uninstalled a mod,
- updated Longshot in the Launcher (it offers to put your suite mods back into the new version first).

HOW TO USE
----------
1. Extract this ZIP anywhere (right-click > "Extract All...").
2. Quit Longshot.
3. Double-click "Rebuild Longshot.cmd".
   If Windows asks, choose "More info" > "Run anyway" (the scripts are plain text: open them with Notepad).
4. It shows the game folder and Longshot version it found and the Hyrule HUD Suite mods that will be built
   in, and asks before it starts. Answer with Enter (yes) or n (no).
5. Wait for "Done". The build shows its progress as it goes; it takes about as long as your first build.
6. Start the game. Its first start after a build prepares the shaders for a few minutes.

WHAT IT DOES
------------
- Finds the Longshot Launcher (installed, or a portable one you point it to once) and the games it built,
  and the Longshot tools of the version each game was built with. More than one game: it asks which.
- Refuses to start while Longshot is running.
- Checks the Hyrule HUD Suite mods in those tools against the ones you installed, and whether they fit that
  Longshot version (by what Longshot's files contain, not by its version number).
- Builds with that version's own tools and the command the Launcher uses for an update
  (make_game.py --update <game folder>), with the Launcher's own build folder, so only what changed is
  translated and compiled again, and with your DLSS / FSR / XeSS choices from the Launcher's settings.
- Keeps your saves, settings, longshot_env.txt, the game folder's mods folder and the shader caches
  (Longshot's own update keeps them). It downloads nothing itself, and never changes files that are not the
  suite's.

It tells you which case you are in:
- "Rebuilding with your current mods": the usual case.
- "Rebuilding with your Hyrule HUD Suite mods put back": after a Longshot update.
- "This Longshot version has changed where the Hyrule HUD Suite connects": the suite needs an updated
  package for that version; it builds without the mods only if you say so.
- "The build stopped for a reason that is not about the Hyrule HUD Suite mods": a normal Longshot build
  problem; the message says where the full output is.
If no suite mod is installed it asks before building, since that would build the game you already have.

Its notes go to %LOCALAPPDATA%\HyruleHUDSuite\diagnostics.log and each build's full output to
%LOCALAPPDATA%\HyruleHUDSuite\rebuild-<date>.log. Please attach both to a report.

Options for "Rebuild Longshot.cmd" (from a command prompt, not needed normally):
  -GameFolder "<folder>"   build that game folder      -Longshot "<tools folder>"   with these Longshot tools
  -Forget                  forget the folder chosen before                         -DryRun   check everything, build nothing

No game files are included. Nothing here is affiliated with Nintendo or the Longshot project.
