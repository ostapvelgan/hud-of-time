{TITLE}
{UNDERLINE}

{SUMMARY}

This is the Longshot (PC) version of the Lichii mod {LICHII_NAME}.
For Longshot, the native PC version of The Legend of Zelda: Ocarina of Time (Switch 2, build e0f3ccfa).
Not for Lichii or other emulators: for those, use the original package without "(Longshot)" in its name.

{VARIANT_NOTE}

WHY THIS MOD NEEDS A REBUILD
----------------------------
Longshot turns the game's code into a PC program when it builds the game. Its "mods" folder only takes
replacement game files, so a mod that changes how the game works has to be built into the game.
This package adds the mod to Longshot's own build; then you rebuild once. You keep your game, saves,
settings, other mods and shader caches.

WHAT YOU NEED
-------------
- Windows 10 or 11.
- Longshot 3.0 or newer, installed with the Longshot Launcher, and the game built once (Play already works).
  Longshot's own guide: https://git.magicbean.dev/MagicBeanDev/Longshot
- About 60 GB free while the build runs.

INSTALL
-------
1. Quit Longshot.
2. Download this ZIP. Right-click it, choose "Extract All...", and extract it anywhere
   (your Downloads folder is fine). You get the folder "{FOLDER}".
3. Open that folder and double-click "Install.cmd".
   It finds Longshot by itself, checks that your Longshot version can take the mod, adds it, and says "Done".
   If Windows asks, choose "More info" > "Run anyway" (the scripts are plain text: open them with Notepad to read them).
4. Double-click "Rebuild Longshot.cmd" (in the same folder). It shows the game it found, the mods that will be
   built in, and asks before it starts. Wait until it says "Done". Adding a mod rebuilds the whole game once,
   about as long as your first build.
   (Or, in the Longshot Launcher: pick the version you play and choose Rebuild.)
5. Start the game. The first start after a build prepares the game's shaders for a few minutes.
{ROMFS_NOTE}
INSTALLING SEVERAL HYRULE HUD SUITE MODS
---------------------------------------
Install.cmd only adds files, it does not build. So install every mod you want first (double-click each
package's Install.cmd, one after another), then rebuild once. One rebuild puts all of them into the game.
Each Install.cmd keeps the mods you installed before.

CHECK THAT IT WORKS
-------------------
{CHECK}
If nothing changed in the game, the build was made without the mod: run Install.cmd again, then Rebuild Longshot.
In the game folder's logs\longshot_log.txt, the mod's lines start with "{LOG_TAG}".

OPTIONS
-------
{OPTIONS}
To set an option: create a text file named longshot_env.txt in your game folder (where longshot.exe is), and
put the line in it. No rebuild needed: restart the game.

ONE VARIANT AT A TIME
---------------------
{ONE_VARIANT}

AFTER A LONGSHOT UPDATE
-----------------------
A Longshot update brings a new version of Longshot's files, without the suite's mods. The installer remembers
every Hyrule HUD Suite mod you installed (in %LOCALAPPDATA%\HyruleHUDSuite). After the Launcher's Update:
quit Longshot and double-click "Rebuild Longshot.cmd". It sees that the mods are missing from the new version,
offers to put them all back, and rebuilds once.
(Or: run any one package's Install.cmd - it brings all of them back - and then rebuild.)

The suite does not look at Longshot's version number. It checks the places in Longshot's files where it
connects. A newer Longshot that still has them takes the mods with no new package. If a newer Longshot has
changed one of them, Install.cmd says so, leaves that version's files exactly as they were, and the game there
still builds and plays without the suite until an updated package is out. The build itself also checks every
place the mods connect to, and stops instead of making a game where a mod is half there.

UNINSTALL
---------
Quit Longshot, double-click this package's "Uninstall.cmd", then Rebuild Longshot.
Your other Hyrule HUD Suite mods stay installed. Removing the last one also takes the suite's connection out of
Longshot's files, so they are as Longshot shipped them.

IF SOMETHING GOES WRONG
-----------------------
Every install and rebuild writes a short note to %LOCALAPPDATA%\HyruleHUDSuite\diagnostics.log (the Longshot
version found, what was checked and why something stopped), and each rebuild saves its full output beside it
(rebuild-<date>.log). Please attach those two files to a report.

SOURCE BUILDS (advanced)
------------------------
For a Longshot source checkout: Install.cmd -Longshot "C:\path\to\longshot", then build as Longshot's README
explains, for example: python -I nx2/make_game.py --update "<game folder>".
A portable launcher: Install.cmd -Longshot "<folder with LongshotLauncher.exe>".

ABOUT
-----
{ABOUT}
Hyrule HUD Suite installer {PKG_VERSION} (suite core 7; its own number, apart from the mod's), checked with Longshot
3.0.0 and the game build e0f3ccfa.
No game files are included. Nothing here is affiliated with Nintendo or the Longshot project.
