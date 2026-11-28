"""Build the Hyrule HUD Suite for Longshot release ZIPs into native/dist-<package>/ (python -I native/tools/package.py).

native/dist/ holds the 1.1-preview packages as released (Longshot aa95d35); they are never written again.

Each package = the shared core (src/core), one mod (src/mods/<mod>) and one variant (src/mods/<mod>/variants/<variant>),
plus the installer (src/package). ZIP name = the Lichii release's name + " (Longshot)". A package whose mod is not ported
yet is skipped and listed. Text files only, no game data; SHA256SUMS.txt is written beside the ZIPs.
"""
import hashlib
import io
import json
import os
import sys
import zipfile

NATIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_VERSION = "2.0"   # the installer / core package version: independent of the mods' own version numbers
SRC, DIST = os.path.join(NATIVE, "src"), os.path.join(NATIVE, "dist-longshot3")
CORE_VERSION = 7   # the shared core's version (src/core): raise it with every core change; the newest installed core wins
CORE_FILES = ["host/hhs.h", "host/hhs_core.c", "host/hhs_notify.c", "host/hhs_notify_geometry.h", "nx2/hhs_patches.py"]
STAMP = (2026, 11, 20, 0, 0, 0)   # fixed ZIP timestamps: the same sources give the same ZIP

COMMON_SUMMARY = {
    "time": "Adds a clock with the game's time to the HUD, with a sun or a moon for day and night, stacked above\n"
            "the Always-On Rupee Counter.",
    "rupee": "Keeps your Rupee total on screen during gameplay, with an icon that matches your wallet: green for the\n"
             "Child's Wallet (200), blue for the Adult's Wallet (500), red for the Giant's Wallet (1000).",
    "armory": "Adds HUD frames for Link's equipped sword and shield next to the Item frame, with their button prompts.\n"
              "The frames follow equipment changes in the pause menu and in Hyrule Armory Sync.",
    "armory-sync": "Hold L (L1 / LB) to open the Equipment Quick Select: two rows, swords above and shields below, with an\n"
                   "Unequip cell at the start of each. Aim with either stick and release L to equip. R opens the game's own\n"
                   "Item Quick Select as before.",
}
ARMORY_ABOUT = ("Longshot port of the Lichii mod: the same two hooks, frames, prompts and quick-select marker. The prompt\n"
                "pictures are this edition's own art (its files in the package's 'mods' folder). HOS_HHS_ARMORY=0 turns the\n"
                "frames off without a rebuild. v1.1: a frame shows the equipped sword or shield only when Link owns it.")
ARMORY_CHECK = ("In normal play, the Sword and Shield frames show to the left of the Item frame with your equipped sword\n"
                "and shield, each with its prompt under it, and the quick-select marker over them. They hide during\n"
                "conversations, cutscenes and the pause menu. Change your sword or shield in the pause menu: the frame\n"
                "follows.")
ARMORY_ONE = ("Install one Hyrule Armory edition: Nintendo, PlayStation or Xbox. Installing another one switches to it (then\n"
              "rebuild). Hyrule Armory Sync (a separate package) adds the L equipment drawer; install both.")


def armory(edition, buttons):
    return {"name": f"Hyrule Armory v1.1 ({edition})", "lichii": f"Hyrule Armory v1.1 ({edition})", "mod": "armory", "variant": edition.lower(),
            "variant_note": f"Edition: {edition} button prompts ({buttons}).",
            "one_variant": ARMORY_ONE, "check": ARMORY_CHECK,
            "options": "HOS_HHS_ARMORY=0    turns the Sword and Shield frames off (the game as it was).",
            "log": "[armory]", "about": ARMORY_ABOUT}
PACKAGES = [
    {"name": "Always-On Rupee Counter v1.2 - Current Only", "lichii": "Always-On Rupee Counter v1.1 - Current Only", "mod": "rupee", "variant": "current-only",
     "variant_note": "Variant: Current Only (the current Rupee balance).",
     "one_variant": "Install one Always-On Rupee Counter package: Current Only or Current & Max. Installing the other one\n"
                    "switches to it (then rebuild).",
     "check": "In normal play, the Rupee counter shows at the lower left of the screen and follows every Rupee you\n"
              "pick up or spend. It hides during conversations, cutscenes and the pause menu, and shops show their own.",
     "options": "HOS_HHS_RUPEE=0     turns the counter off (the game as it was).",
     "log": "[hhs:rupee]",
     "about": "Longshot port of the Lichii mod: its logic, wallet colours, and (as on Lichii) the \"Saving\" notice placed\n"
              "under the counter and the area name at the top centre. Not yet in this version: the Lichii v1.1 shop and\n"
              "minigame Rupee colours. HOS_HHS_LAYOUT_LOG=0 turns off the once-a-second layout lines in the log."},
    {"name": "Always-On Rupee Counter v1.2 - Current & Max", "lichii": "Always-On Rupee Counter v1.1 - Current & Max", "mod": "rupee", "variant": "current-max",
     "variant_note": "Variant: Current & Max (the current balance and the wallet's maximum).",
     "one_variant": "Install one Always-On Rupee Counter package: Current Only or Current & Max. Installing the other one\n"
                    "switches to it (then rebuild).",
     "check": "In normal play, the Rupee counter shows at the lower left with your balance and wallet maximum, and follows\n"
              "every Rupee you pick up or spend. It hides during conversations, cutscenes and the pause menu.",
     "options": "HOS_HHS_RUPEE=0     turns the counter off (the game as it was).",
     "log": "[hhs:rupee]",
     "about": "Longshot port of the Lichii mod: its logic, wallet colours, and (as on Lichii) the \"Saving\" notice placed\n"
              "under the counter and the area name at the top centre. Not yet in this version: the Lichii v1.1 shop and\n"
              "minigame Rupee colours. HOS_HHS_LAYOUT_LOG=0 turns off the once-a-second layout lines in the log."},
    {"name": "HUD of Time v1.4 - 12 Hour", "lichii": "HUD of Time v1.3 - 12 Hour", "mod": "time", "variant": "12h",
     "variant_note": "Variant: 12 Hour (for example 7:05 PM).",
     "one_variant": "Install one HUD of Time package: 12 Hour or 24 Hour. Installing the other one switches to it\n"
                    "(then rebuild).",
     "check": "In normal play, a clock with the game's time shows above the Rupee counter (or in its place at the lower\n"
              "left without the Always-On Rupee Counter), with a sun by day and a moon by night. It hides during\n"
              "conversations, cutscenes and the pause menu.",
     "options": "HOS_HHS_TIME=0      turns the clock off (the game as it was).",
     "log": "[hhs:time]", "generated": ["host/hhs_time_plate_gen.h"],
     "about": "Longshot port of the Lichii mod's clock, sun, moon and plate, and (as on Lichii) the \"Saving\" notice\n"
              "placed under the HUD and the area name at the top centre. The plate's look is made during the build from\n"
              "your own copy of the game (no game files are in this package). HOS_HHS_LAYOUT_LOG=0 turns off the\n"
              "once-a-second layout lines in the log."},
    {"name": "HUD of Time v1.4 - 24 Hour", "lichii": "HUD of Time v1.3 - 24 Hour", "mod": "time", "variant": "24h",
     "variant_note": "Variant: 24 Hour (for example 19:05).",
     "one_variant": "Install one HUD of Time package: 12 Hour or 24 Hour. Installing the other one switches to it\n"
                    "(then rebuild).",
     "check": "In normal play, a clock with the game's time shows above the Rupee counter (or in its place at the lower\n"
              "left without the Always-On Rupee Counter), with a sun by day and a moon by night. It hides during\n"
              "conversations, cutscenes and the pause menu.",
     "options": "HOS_HHS_TIME=0      turns the clock off (the game as it was).",
     "log": "[hhs:time]", "generated": ["host/hhs_time_plate_gen.h"],
     "about": "Longshot port of the Lichii mod's clock, sun, moon and plate, and (as on Lichii) the \"Saving\" notice\n"
              "placed under the HUD and the area name at the top centre. The plate's look is made during the build from\n"
              "your own copy of the game (no game files are in this package). HOS_HHS_LAYOUT_LOG=0 turns off the\n"
              "once-a-second layout lines in the log."},
    armory("Nintendo", "Sword Y, Shield ZL, Equipment Quick Select L"),
    armory("PlayStation", "Sword Square, Shield L2, Equipment Quick Select L1"),
    armory("Xbox", "Sword X, Shield LT, Equipment Quick Select LB"),
    {"name": "Hyrule Armory Sync v1.1", "lichii": "Hyrule Armory Sync v1.1", "mod": "armory-sync", "variant": None,
     "variant_note": "Works with every Hyrule Armory edition (Nintendo, PlayStation, Xbox).",
     "one_variant": "Hyrule Armory Sync has one version for every edition. Install it together with one Hyrule Armory\n"
                    "package (Nintendo, PlayStation or Xbox), whose frames show what you equip.",
     "check": "Hold L (L1 / LB) in normal play: the quick select opens with your swords in the top row and your shields\n"
              "in the bottom row, only the ones Link has found and can use at his age. Aim with either stick and release L: the sword\n"
              "or shield is equipped (an Unequip cell takes it off). R opens the Item Quick Select as before.",
     "options": "HOS_HHS_SYNC=0      turns the equipment drawer off (L and R open the Item Quick Select, as in the game).",
     "log": "[armory-sync] (and [armory-drawer], [equip-probe])",
     "about": "Longshot port of the Lichii mod: its 17 hooks at the same places, the same two rows, navigation, equipping\n"
              "and Unequip cells, through the game's own quick select and equip routine. v1.1: only swords and shields"
              " Link owns are listed and equipped (v1.0 could list and equip ones not yet found)."},
]


def tree(root):
    """{relative path: bytes} of every file under root (forward slashes), {} when root is absent"""
    out = {}
    if os.path.isdir(root):
        for d, _, fs in os.walk(root):
            for f in fs:
                if f.endswith((".pyc",)) or "__pycache__" in d:
                    continue
                p = os.path.join(d, f)
                out[os.path.relpath(p, root).replace("\\", "/")] = open(p, "rb").read()
    return out


def readme(pkg, folder, has_romfs):
    t = open(os.path.join(SRC, "package", "README.template.txt"), encoding="utf-8").read()
    title = pkg["name"] + " (Longshot)"
    romfs = ("   This package also has its own picture files (original art, no game files). Install.cmd copies them\n"
             "   into the 'mods' folder beside longshot.exe (Games\\Longshot\\mods for the Launcher's game). If it does\n"
             "   not find your game folder, it asks for it once (the folder with longshot.exe) and remembers it.\n"
             "   No rebuild is needed for these files themselves; Uninstall.cmd removes them again.\n"
             if has_romfs else "")
    fields = {"TITLE": title, "UNDERLINE": "=" * len(title), "SUMMARY": COMMON_SUMMARY.get(pkg["mod"], pkg.get("summary", "")),
              "LICHII_NAME": pkg.get("lichii", pkg["name"]), "VARIANT_NOTE": pkg.get("variant_note", ""), "FOLDER": folder, "ROMFS_NOTE": romfs,
              "CHECK": pkg["check"], "LOG_TAG": pkg["log"], "OPTIONS": pkg["options"], "ONE_VARIANT": pkg["one_variant"],
              "ABOUT": pkg["about"], "PKG_VERSION": PKG_VERSION}
    for k, v in fields.items():
        t = t.replace("{" + k + "}", v)
    return t.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")   # (Notepad-friendly)


def build(pkg):
    mod_dir = os.path.join(SRC, "mods", pkg["mod"])
    files = tree(os.path.join(mod_dir, "longshot"))
    if not files:
        return None
    variant = tree(os.path.join(mod_dir, "variants", pkg["variant"], "longshot")) if pkg["variant"] else {}
    core = tree(os.path.join(SRC, "core", "longshot"))
    romfs = tree(os.path.join(mod_dir, "variants", pkg["variant"], "mods")) if pkg["variant"] else tree(os.path.join(mod_dir, "mods"))
    folder = pkg["name"] + " (Longshot)"
    mod_files = sorted(set(files) | set(variant) | set(pkg.get("generated", [])))   # (generated: made at build time)
    assert sorted(core) == sorted(CORE_FILES), sorted(core)
    manifest = {"name": folder, "family": pkg["mod"], "package": PKG_VERSION, "core": CORE_VERSION, "core_files": CORE_FILES,
                "files": mod_files, "generated": sorted(pkg.get("generated", [])),
                "romfs": sorted({p.split("/")[0] for p in romfs})}
    entries = {f"{folder}/README.txt": readme(pkg, folder, bool(romfs)),
               f"{folder}/Install.cmd": crlf(os.path.join(SRC, "package", "Install.cmd")),
               f"{folder}/Uninstall.cmd": crlf(os.path.join(SRC, "package", "Uninstall.cmd")),
               f"{folder}/Rebuild Longshot.cmd": crlf(os.path.join(SRC, "package", "Rebuild Longshot.cmd")),
               f"{folder}/hhs/install.ps1": open(os.path.join(SRC, "package", "install.ps1"), "rb").read(),
               f"{folder}/hhs/hhs-longshot.ps1": open(os.path.join(SRC, "package", "hhs-longshot.ps1"), "rb").read(),
               f"{folder}/hhs/rebuild.ps1": open(os.path.join(SRC, "package", "rebuild.ps1"), "rb").read(),
               f"{folder}/hhs/mod.json": json.dumps(manifest, indent=2).encode("utf-8")}
    for rel, data in {**core, **files, **variant}.items():
        entries[f"{folder}/hhs/longshot/{rel}"] = data
    # (a generated file's placeholder, "no data yet": the installer puts it in place only where no data is: install.ps1)
    for rel, data in tree(os.path.join(mod_dir, "placeholders")).items():
        entries[f"{folder}/hhs/placeholders/{rel}"] = data
    for rel, data in romfs.items():
        entries[f"{folder}/hhs/mods/{rel}"] = data
    return write_zip(os.path.join(DIST, folder + ".zip"), entries)


def crlf_bytes(b):
    return b.replace(bytes([13, 10]), bytes([10])).replace(bytes([10]), bytes([13, 10]))


def crlf(path):
    return crlf_bytes(open(path, "rb").read())


REBUILD_NAME = "Hyrule HUD Suite - Rebuild Longshot v1.0"


def build_rebuild():
    """The standalone rebuild utility: Rebuild Longshot.cmd, its README and the two scripts (the same ones every package has)"""
    folder = REBUILD_NAME
    readme = open(os.path.join(SRC, "package", "REBUILD_README.txt"), encoding="utf-8").read()
    entries = {f"{folder}/README.txt": crlf_bytes(readme.encode("utf-8")),
               f"{folder}/Rebuild Longshot.cmd": crlf(os.path.join(SRC, "package", "Rebuild Longshot.cmd")),
               f"{folder}/hhs/rebuild.ps1": open(os.path.join(SRC, "package", "rebuild.ps1"), "rb").read(),
               f"{folder}/hhs/hhs-longshot.ps1": open(os.path.join(SRC, "package", "hhs-longshot.ps1"), "rb").read()}
    return write_zip(os.path.join(DIST, folder + ".zip"), entries)


def write_zip(out, entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, entries[name])
    with open(out, "wb") as f:
        f.write(buf.getvalue())
    return out, sorted(entries)


def write_sums(sums):
    with open(os.path.join(DIST, "SHA256SUMS.txt"), "wb") as f:
        f.write(bytes([10]).join(s.encode("utf-8") for s in sums) + bytes([10]))


def main():
    os.makedirs(DIST, exist_ok=True)
    sums, pending = [], []
    for pkg in PACKAGES:
        r = build(pkg)
        if not r:
            pending.append(pkg["name"] + " (Longshot)")
            continue
        out, names = r
        h = hashlib.sha256(open(out, "rb").read()).hexdigest()
        sums.append(f"{h}  {os.path.basename(out)}")
        print(f"built  {os.path.basename(out)}  ({os.path.getsize(out)} bytes, {len(names)} files)")
    out, names = build_rebuild()
    h = hashlib.sha256(open(out, "rb").read()).hexdigest()
    sums.append(f"{h}  {os.path.basename(out)}")
    print(f"built  {os.path.basename(out)}  ({os.path.getsize(out)} bytes, {len(names)} files)")
    write_sums(sums)
    for p in pending:
        print(f"pending (not ported yet)  {p}")


if __name__ == "__main__":
    sys.exit(main())
