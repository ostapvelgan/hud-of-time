"""Static compatibility validator for a set of ExeFS mods (extends audit_mods.py).

It answers one question about ONE combination of enabled mods: do they contradict
each other, the registered game executable, or a Lichii build's built-in patches?
It never answers "is this safe to play": see LIMITATIONS.
"""

from hashlib import sha256
from itertools import combinations
from pathlib import Path
from struct import unpack_from
import zipfile

from . import core, mods

h = core.h

LIMITATIONS = [
    "Static only: nothing is executed in the emulator. A pass is not proof of gameplay.",
    "Only the mods supplied are compared. A mod that is not supplied is not considered at all.",
    "Mods classified UNKNOWN are checked for byte overlaps, slot names and built-in displacement only; "
    "their own correctness, run-time hooks and writable state are not known.",
    "Run-time behaviour of third-party modules (e.g. exlaunch inline hooks) is known only for the hook "
    "sites listed in the registry.",
    "The BSS tail is shown unused by a static reference scan plus in-game use, not by proof.",
    "Lichii built-ins are known for the builds listed in the registry; a newer build may add more.",
    "RomFS: only identical file paths between supplied mods are reported; file contents are not analysed.",
]


class Finding:
    def __init__(self, level, code, message, mods_=()):
        self.level, self.code, self.message, self.mods = level, code, message, tuple(mods_)

    def as_dict(self):
        return {"level": self.level, "code": self.code, "message": self.message, "mods": list(self.mods)}


# ---- input ---------------------------------------------------------------------

def read_mod(path):
    """{name, ips: {build_id: [(offset, bytes)]}, modules: {slot: bytes}, romfs: [paths]}"""
    path = Path(path)
    files = {}
    if path.is_file() and path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            core.require(z.testzip() is None, f"{path.name}: bad CRC")
            for name in z.namelist():
                if name.endswith("/"):
                    continue
                core.require(not name.lower().endswith(".zip"),
                             f"{path.name} is a ZIP of ZIPs; pass the individual mod ZIPs.")
                files[name] = z.read(name)
        roots = {n.split("/exefs/")[0] for n in files if "/exefs/" in n} | \
                {n.split("/romfs/")[0] for n in files if "/romfs/" in n}
        core.require(len(roots) <= 1, f"{path.name}: holds more than one mod folder.")
        label = (roots.pop().split("/")[-1] if roots else path.stem)
    elif path.is_dir():
        for f in path.rglob("*"):
            if f.is_file():
                files[f.relative_to(path.parent).as_posix()] = f.read_bytes()
        label = path.name
    elif path.is_file() and path.suffix.lower() == ".ips":
        files[f"x/exefs/{path.name}"] = path.read_bytes()
        label = path.stem
    else:
        raise core.BuildError(f"{path}: not a mod ZIP, mod folder or .ips file.")
    mod = {"name": label, "path": str(path), "ips": {}, "modules": {}, "romfs": [], "files": {}}
    for name, data in files.items():
        leaf = name.rsplit("/", 1)[-1]
        if "/exefs/" in name and leaf.lower().endswith(".ips"):
            mod["ips"][leaf[:-4].upper()] = core.parse_ips32(data)
            mod["files"][leaf] = sha256(data).hexdigest()
        elif "/exefs/" in name and (leaf.startswith("subsdk") or leaf in ("main", "sdk", "rtld")):
            mod["modules"][leaf] = data
            mod["files"][leaf] = sha256(data).hexdigest()
        elif "/exefs/" in name and leaf.lower().endswith(".pchtxt"):
            mod["files"][leaf] = "pchtxt (not analysed)"
        elif "/romfs/" in name:
            mod["romfs"].append(name.split("/romfs/", 1)[1])
    core.require(mod["ips"] or mod["modules"] or mod["romfs"], f"{path}: no ExeFS or RomFS content found.")
    return mod


def byte_map(records):
    out = {}
    for offset, data in records:
        for i, b in enumerate(data):
            core.require(out.get(offset + i, b) == b, f"conflicting records inside one IPS at 0x{offset + i:X}")
            out[offset + i] = b
    return out


def ranges_of(addresses):
    addresses = sorted(addresses)
    out = []
    for a in addresses:
        if out and out[-1][1] == a:
            out[-1][1] = a + 1
        else:
            out.append([a, a + 1])
    return [(a, b) for a, b in out]


def fmt(ranges, limit=6):
    text = ", ".join(f"0x{a:X}-0x{b:X}" for a, b in ranges[:limit])
    return text + (f" (+{len(ranges) - limit} more)" if len(ranges) > limit else "")


def overlap(a, b):
    return max(a[0], b[0]) < min(a[1], b[1])


# ---- classification ------------------------------------------------------------

def classify(mod, registry):
    """suite:<key> (bytes equal to what the registry generates), legacy:<key> (one of
    our earlier builds: same hook site, different bytes), ultrawide:<release>, or unknown."""
    build = registry["game"]["build_id"]
    records = mod["ips"].get(build)
    if records is None:
        return ("unknown", "no IPS for the registered main build")
    bm = byte_map(records)
    for key in registry["mods"]:
        if sorted(records) == sorted(core.parse_ips32(core.mod_patch(registry, key))):
            return (f"suite:{key}", "IPS identical to the registry-generated patch")
    for key, entry in registry["mods"].items():
        if any(h(k["address"]) in bm for k in entry["hooks"]):
            return (f"legacy:{key}", f"patches a {entry['name']} hook site with non-suite bytes")
    if 0x774368 in bm and 0x3485CC0 in bm:
        pad = h(registry["game"]["executable_padding"]["start"])
        cave = ranges_of(a for a in bm if a >= pad)
        span = (cave[0][0], cave[-1][1]) if cave else None
        for release, info in registry["third_party"]["ultrawide"]["releases"].items():
            if span == (h(info["cave"][0]), h(info["cave"][1])):
                return (f"ultrawide:{release}", "hook sites and cave range match this upstream release")
        return ("ultrawide:unrecognised", f"Ultrawide hook sites, cave {fmt(cave)} matches no registered release")
    return ("unknown", "not a suite mod, not one of our earlier builds, not Ultrawide")


# ---- checks --------------------------------------------------------------------

def decode_branch(word, pc):
    """Target of B / BL, else None."""
    if word & 0x7C000000 == 0x14000000:
        imm = word & 0x3FFFFFF
        if imm & 0x2000000:
            imm -= 1 << 26
        return pc + imm * 4
    return None


def validate(mod_list, registry, text=None, lichii=None, rebuild_plate=None):
    """Returns (findings, report). mod_list: output of read_mod for each ENABLED mod."""
    findings = []

    def add(level, code, message, *names):
        findings.append(Finding(level, code, message, names))

    game = registry["game"]
    build = game["build_id"]
    text_end = h(game["segments"]["text"]["end"])
    pad = (h(game["executable_padding"]["start"]), h(game["executable_padding"]["end"]))
    tail = (h(game["bss_tail"]["start"]), h(game["bss_tail"]["end"]))
    if text is not None:
        try:
            core.verify_text(text, registry)
            core.verify_hooks(text, registry)
        except core.BuildError as error:
            add("error", "game-fingerprint", str(error))
            text = None
    else:
        add("note", "no-game-text", "Decoded main .text not supplied: original-instruction checks were skipped.")

    kinds, maps = {}, {}
    for mod in mod_list:
        kinds[mod["name"]] = classify(mod, registry)
        for other_build in mod["ips"]:
            if other_build != build:
                add("warning", "other-build", f"has an IPS for build {other_build}; the emulator ignores it "
                    f"for the registered main and it was not analysed", mod["name"])
        maps[mod["name"]] = byte_map(mod["ips"].get(build, ()))
        if kinds[mod["name"]][0] == "unknown":
            add("warning", "unknown-mod", f"UNKNOWN mod ({kinds[mod['name']][1]}). Only byte overlaps, "
                "module slot names and built-in displacement are checked for it.", mod["name"])
        if kinds[mod["name"]][0] == "ultrawide:unrecognised":
            add("warning", "unknown-ultrawide", kinds[mod["name"]][1] + ". Edge-to-Edge decides at load "
                "whether it recognises the squeeze routine; if not it stays inactive.", mod["name"])

    # 1. IPS byte conflicts between mods
    for a, b in combinations(mod_list, 2):
        ma, mb = maps[a["name"]], maps[b["name"]]
        shared = ma.keys() & mb.keys()
        different = ranges_of(k for k in shared if ma[k] != mb[k])
        same = ranges_of(k for k in shared if ma[k] == mb[k])
        if different:
            add("error", "ips-conflict", f"write DIFFERENT bytes to the same addresses: "
                f"{sum(e - s for s, e in different)} bytes at {fmt(different)}", a["name"], b["name"])
        if same:
            add("warning", "ips-shared", f"write identical bytes to the same addresses (shared ownership): "
                f"{fmt(same)}", a["name"], b["name"])

    # 2. module slot names and RomFS paths
    for a, b in combinations(mod_list, 2):
        for slot_name in a["modules"].keys() & b["modules"].keys():
            same = a["modules"][slot_name] == b["modules"][slot_name]
            add("error", "module-slot", f"both ship exefs/{slot_name}"
                + (" (identical files)" if same else "") + "; the emulator loads only one of them",
                a["name"], b["name"])
        shared_paths = sorted(set(a["romfs"]) & set(b["romfs"]))
        if shared_paths:
            add("warning", "romfs-path", f"both replace {len(shared_paths)} RomFS file(s), e.g. "
                f"{shared_paths[0]}; the folder that sorts first by name wins", a["name"], b["name"])
    game_slot = registry["third_party"]["game"]["subsdk"]
    for mod in mod_list:
        if game_slot in mod["modules"]:
            add("error", "module-slot", f"ships exefs/{game_slot}, which the game itself uses", mod["name"])

    # 3. one variant per family
    families = {}
    for mod in mod_list:
        kind = kinds[mod["name"]][0]
        if kind.startswith(("suite:", "legacy:")):
            key = kind.split(":")[1]
            # A visual add-on and the probe it replaces are one family (same subsdk owner).
            families.setdefault(registry["mods"][key].get("shares", key), []).append(mod["name"])
        elif kind.startswith("ultrawide"):
            families.setdefault("ultrawide", []).append(mod["name"])
    for family, names in families.items():
        if len(names) > 1:
            label = registry["mods"][family]["name"] if family in registry["mods"] else "Ultrawide"
            add("error", "family", f"more than one {label} build is enabled; enable exactly one", *names)
    suite_present = any(k[0].startswith("suite:") for k in kinds.values())
    for mod in mod_list:
        kind = kinds[mod["name"]][0]
        if kind.startswith("legacy:") and suite_present:
            add("error", "legacy-mix", "is one of our pre-suite builds; it cannot be combined with suite "
                "builds (old caves / state, and the clock cannot see an old Rupee counter). Update it.",
                mod["name"])
        elif kind.startswith("legacy:"):
            add("warning", "legacy", "is a pre-suite build: it occupies space Lichii's built-ins or "
                "Ultrawide also use (see registry 'legacy').", mod["name"])

    # 4. every record against the executable layout
    for mod in mod_list:
        bm = maps[mod["name"]]
        kind = kinds[mod["name"]][0]
        outside = ranges_of(a for a in bm if not (a < text_end or pad[0] <= a < pad[1]))
        if outside:
            add("error", "not-executable", f"writes outside .text and its padding (read-only data or "
                f"initialised data): {fmt(outside)}", mod["name"])
        in_text = ranges_of(a for a in bm if a < text_end)
        if text is not None and kind.startswith("suite:"):
            entry = registry["mods"][kind.split(":")[1]]
            want = sorted((h(k["address"]), h(k["address"]) + 4) for k in entry["hooks"])
            if in_text != ranges_of(a for s, e in want for a in range(s, e)):
                add("error", "ownership", f"patches .text at {fmt(in_text)}, registry allows {fmt(want)}",
                    mod["name"])

    # 5. suite mods: ownership of padding, bridge targets, slots, module
    written_padding = set()
    for mod in mod_list:
        written_padding |= {a for a in maps[mod["name"]] if a >= pad[0]}
    suite = registry["suite"]
    blocks = tuple((h(b["start"]), h(b["end"]))
                   for b in (suite["bridge_block"], *suite.get("additional_bridge_blocks", ())))
    slot_block = (h(registry["suite"]["slot_block"]["start"]), h(registry["suite"]["slot_block"]["end"]))
    for mod in mod_list:
        kind = kinds[mod["name"]][0]
        if not kind.startswith("suite:"):
            foreign = ranges_of(a for a in maps[mod["name"]] if any(lo <= a < hi for lo, hi in blocks))
            if foreign and suite_present:
                add("error", "suite-block", f"writes inside the suite's bridge block: {fmt(foreign)}",
                    mod["name"])
            continue
        key = kind.split(":")[1]
        entry = registry["mods"][key]
        bm = maps[mod["name"]]
        owned = [(h(b["start"]), h(b["end"])) for b in entry["bridges"].values()]
        stray = ranges_of(a for a in bm if a >= pad[0] and not any(s <= a < e for s, e in owned))
        if stray:
            add("error", "ownership", f"writes padding it does not own: {fmt(stray)}", mod["name"])
        for s, e in owned:
            if not any(lo <= s and e <= hi for lo, hi in blocks):
                add("error", "ownership", f"bridge 0x{s:X}-0x{e:X} is outside the suite bridge block", mod["name"])
        for hook_entry in entry["hooks"]:
            at = h(hook_entry["address"])
            word = unpack_from("<I", bytes(bm[at + i] for i in range(4)))[0]
            target = decode_branch(word, at)
            bridge = entry["bridges"][hook_entry["bridge"]]
            if target != h(bridge["start"]):
                add("error", "reachability", f"hook 0x{at:X} does not branch to its bridge", mod["name"])
        for bridge in entry["bridges"].values():
            s, e = h(bridge["start"]), h(bridge["end"])
            words = [unpack_from("<I", bytes(bm[a + i] for i in range(4)))[0] for a in range(s, e, 4)]
            slot_address = h(core.slot_of(registry, bridge["slot"])["address"])
            adrp = next((i for i, w in enumerate(words) if w & 0x9F00001F == 0x90000010), None)
            got = None
            if adrp is not None:
                w = words[adrp]
                imm = ((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2)
                imm -= (1 << 21) if imm & (1 << 20) else 0
                page = ((s + 4 * adrp) & ~0xFFF) + (imm << 12)
                got = page + ((words[adrp + 1] >> 10) & 0xFFF)
            if got != slot_address:
                add("error", "reachability", f"bridge 0x{s:X} does not load its registered slot "
                    f"0x{slot_address:X}", mod["name"])
            for i, w in enumerate(words):
                target = decode_branch(w, s + 4 * i)
                if target is None:
                    continue
                allowed = {h(bridge[k]) for k in ("native", "resume") if k in bridge}
                if not (s <= target < e) and target not in allowed:
                    add("error", "reachability", f"bridge 0x{s:X}: branch to 0x{target:X} is neither inside "
                        "the bridge nor its registered native target", mod["name"])
        for slot_id, slot_entry in entry["slots"].items():
            s = h(slot_entry["address"])
            e = s + slot_entry["size"]
            if not (tail[0] <= s and e <= tail[1] and slot_block[0] <= s and e <= slot_block[1]):
                add("error", "slot", f"slot {slot_id} 0x{s:X} is outside the registered slot block / BSS tail",
                    mod["name"])
        want_slot = entry["subsdk"]
        if set(mod["modules"]) != {want_slot}:
            add("error", "module", f"must ship exactly exefs/{want_slot}; has {sorted(mod['modules'])}", mod["name"])
        else:
            try:
                segments = core.nso_segments(mod["modules"][want_slot])
                module_text = segments[0][1]
                # Text starts at 0 and must end before the module's own rodata (one page for most
                # suite modules; two for Hyrule Armory v1.3.1+, whose rodata starts at 0x2000).
                if len(module_text) >= segments[1][0]:
                    add("error", "module", "module text exceeds its page", mod["name"])
                svcs = sorted({(w >> 5) & 0xFFFF for (w,) in
                               (unpack_from("<I", module_text, i) for i in range(0, len(module_text) - 3, 4))
                               if w & 0xFFE0001F == 0xD4000001})
                if not set(svcs) <= {6, 0x27}:
                    add("error", "module", f"module uses system calls other than QueryMemory and "
                        f"OutputDebugString: {[hex(s) for s in svcs]}", mod["name"])
                if rebuild_plate is not None:
                    package = next((k for k, p in mods.ALL_PACKAGES.items() if p["name"] == mod["name"]), None)
                    if package is None:
                        add("warning", "reproducible", "folder name is not a suite package name; module "
                            "not compared with a rebuild", mod["name"])
                    else:
                        fresh = mods.build_files(registry, package, rebuild_plate)
                        if fresh[f"exefs/{want_slot}"] != mod["modules"][want_slot]:
                            add("error", "reproducible", "module differs from a rebuild of the current sources",
                                mod["name"])
            except core.BuildError as error:
                add("error", "module", str(error), mod["name"])

    # suite slots must be pairwise disjoint (registry self-check)
    all_slots = [(h(s["address"]), h(s["address"]) + s["size"], f"{k}.{i}")
                 for k, e in registry["mods"].items() for i, s in e["slots"].items()]
    all_bridges = [(h(b["start"]), h(b["end"]), f"{k}.{i}")
                   for k, e in registry["mods"].items() for i, b in e["bridges"].items()]
    all_bridges += [(h(r["start"]), h(r["end"]), "reserved") for r in registry["reserved"] if h(r["start"]) < tail[0]]
    all_slots += [(h(r["start"]), h(r["end"]), "reserved") for r in registry["reserved"] if h(r["start"]) >= tail[0]]
    def shared(a, b):
        """A visual add-on re-declares the identical allocations of the probe it
        replaces (same subsdk owner, never enabled together)."""
        if "." not in a[2] or "." not in b[2]:
            return False
        (ka, ia), (kb, ib) = (x[2].split(".", 1) for x in (a, b))
        family_a = registry["mods"].get(ka, {}).get("shares", ka)
        family_b = registry["mods"].get(kb, {}).get("shares", kb)
        return a[:2] == b[:2] and ia == ib and family_a == family_b

    for group in (all_slots, all_bridges):
        for a, b in combinations(group, 2):
            if overlap(a, b) and not shared(a, b):
                add("error", "registry", f"registry allocations overlap: {a[2]} and {b[2]}")

    # 6. dangling branches into padding nobody wrote (hooks of any mod)
    for mod in mod_list:
        bm = maps[mod["name"]]
        for start, end in ranges_of(a for a in bm if a < text_end):
            for at in range(start & ~3, end, 4):
                if not all(at + i in bm for i in range(4)):
                    continue
                word = unpack_from("<I", bytes(bm[at + i] for i in range(4)))[0]
                target = decode_branch(word, at)
                if target is None:
                    continue
                if target >= pad[1] or target < 0:
                    add("error", "reachability", f"0x{at:X} branches to 0x{target:X}, outside executable "
                        "memory", mod["name"])
                elif target >= pad[0] and not all(target + i in written_padding for i in range(4)):
                    add("error", "reachability", f"0x{at:X} branches to 0x{target:X} in padding that no "
                        "enabled mod fills (zero bytes)", mod["name"])
                elif target >= pad[0] and not all(target + i in bm for i in range(4)):
                    add("error", "reachability", f"0x{at:X} branches into another mod's code at "
                        f"0x{target:X}", mod["name"])

    # 7. Lichii built-ins
    builds = registry["third_party"]["lichii_builtins"]["builds"]
    wanted = [lichii] if lichii else list(builds)
    builtin_report = {}
    for name in wanted:
        core.require(name in builds, f"Lichii build {name} is not in the registry ({', '.join(builds)}).")
        info = builds[name]
        displaced = {}
        for mod in mod_list:
            bm = maps[mod["name"]]
            for s, e, label in ((h(a), h(b), c) for a, b, c in (*info["text"], *info["padding"])):
                if any(a in bm for a in range(s, e)):
                    displaced.setdefault(mod["name"], []).append(f"{label} (0x{s:X})")
        for mod_name, labels in displaced.items():
            ultrawide = kinds[mod_name][0].startswith("ultrawide")
            level = "note" if ultrawide and all("Texture Pool" in l for l in labels) else "error"
            add(level, "builtin", f"Lichii {name}: displaces built-in patch(es) {', '.join(labels)} - Lichii "
                "skips each such built-in as a whole" + (" (Ultrawide ships its own equivalent)"
                                                         if level == "note" else ""), mod_name)
        for s, e, label in ((h(a), h(b), c) for a, b, c in info["bss"]):
            for a, b, owner in all_slots:
                if overlap((s, e), (a, b)):
                    add("error", "builtin-state", f"Lichii {name}: {label} 0x{s:X}-0x{e:X} overlaps suite "
                        f"slot {owner}")
            for a, b, label2 in ((h(x), h(y), z) for x, y, z in registry["legacy"]["ranges"]):
                if a >= tail[0] and overlap((s, e), (a, b)) and any(
                        kinds[m["name"]][0].startswith("legacy:") for m in mod_list):
                    add("error", "builtin-state", f"Lichii {name}: {label} 0x{s:X}-0x{e:X} overlaps the "
                        f"run-time state of our pre-suite builds ({label2})",
                        *[m["name"] for m in mod_list if kinds[m["name"]][0].startswith("legacy:")])
        builtin_report[name] = displaced

    # 8. known run-time hook sites of other modules (Sprint)
    sprint = registry["third_party"]["sprint"]
    if any(sprint["subsdk"] in m["modules"] for m in mod_list):
        span = h(sprint["hook_span"])
        for mod in mod_list:
            hit = ranges_of(a for a in maps[mod["name"]]
                            for site in sprint["inline_hook_sites"] if h(site) <= a < h(site) + span)
            if hit:
                add("error", "runtime-hook", f"patches a site that the {sprint['subsdk']} module (Sprint) "
                    f"rewrites at run time: {fmt(hit)}", mod["name"])

    report = {
        "scope": "STATIC: IPS records, executable layout, registry ownership, module slots, Lichii built-ins",
        "game": {"title_id": game["title_id"], "build_id": build, "text_verified": text is not None},
        "lichii_builds_checked": wanted,
        "mods": [{"name": m["name"], "path": m["path"], "kind": kinds[m["name"]][0],
                  "why": kinds[m["name"]][1], "files": m["files"],
                  "records": [f"0x{a:X}-0x{b:X}" for a, b in ranges_of(maps[m["name"]])][:40],
                  "modules": sorted(m["modules"]), "romfs_files": len(m["romfs"])} for m in mod_list],
        "findings": [f.as_dict() for f in findings],
        "pass": not any(f.level == "error" for f in findings),
        "limitations": LIMITATIONS,
    }
    return findings, report


def print_report(findings, report, out=print):
    out(f"Game {report['game']['title_id']} / main {report['game']['build_id'][:16]}...  "
        f"(.text verified: {'yes' if report['game']['text_verified'] else 'NO'})")
    out(f"Lichii builds checked: {', '.join(report['lichii_builds_checked'])}")
    for mod in report["mods"]:
        out(f"  [{mod['kind']}] {mod['name']}" + (f"  modules: {', '.join(mod['modules'])}" if mod["modules"] else "")
            + (f"  romfs files: {mod['romfs_files']}" if mod["romfs_files"] else ""))
    for level in ("error", "warning", "note"):
        for f in findings:
            if f.level == level:
                who = " <> ".join(f.mods)
                out(f"{level.upper():8s}{f.code}: {who + ': ' if who else ''}{f.message}")
    out("RESULT: " + ("no static conflict found" if report["pass"]
                      else "CONFLICT found - see the ERROR lines for what each one costs"))
    out("A static pass is not proof of gameplay. Limits of this check:")
    for line in report["limitations"]:
        out("  - " + line)
