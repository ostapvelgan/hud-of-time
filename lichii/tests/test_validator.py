"""The validator must report each class of conflict it claims to detect, using the
real suite packages (dist/), our real pre-suite releases, real Ultrawide patches
and small synthetic mods.
"""

import tempfile
import unittest
import zipfile
from pathlib import Path
from struct import pack

from harness import ANALYSIS, PLATE, REGISTRY, ROOT, core, mods
from hhs import validator

WORKSPACE = ROOT.parent
TEXT = (ANALYSIS / "text.bin").read_bytes()
BUILD = REGISTRY["game"]["build_id"]
TITLE = REGISTRY["game"]["title_id"]
UW = ROOT / "tests" / "fixtures" / "ultrawide"
OLD = WORKSPACE / "release-v0.7-v1.2"


def suite(key):
    return validator.read_mod(ROOT / "dist" / f"{mods.PACKAGES[key]['name']}.zip")


def synthetic(folder, name, records=(), modules=(), romfs=()):
    path = Path(folder) / f"{name}.zip"
    with zipfile.ZipFile(path, "w") as z:
        if records:
            z.writestr(f"{TITLE}/{name}/exefs/{BUILD}.ips", core.ips32(records))
        for slot in modules:
            z.writestr(f"{TITLE}/{name}/exefs/{slot}", b"NSO0" + bytes(60) + name.encode())
        for file in romfs:
            z.writestr(f"{TITLE}/{name}/romfs/{file}", b"x")
    return validator.read_mod(path)


def run(mod_list, lichii="177", plate=None):
    findings, report = validator.validate(mod_list, REGISTRY, TEXT, lichii, plate)
    return {(f.level, f.code) for f in findings}, findings, report


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def errors(self, mod_list, **kw):
        return sorted(code for level, code in run(mod_list, **kw)[0] if level == "error")

    def test_suite_baseline_is_clean_and_reproducible(self):
        enabled = [suite("rupee-current-only"), suite("time-24"), suite("edge"),
                   validator.read_mod(UW / "v1.2.0" / "oot-ultrawide-21x9-3440x1440.zip")]
        codes, findings, report = run(enabled, plate=PLATE)
        self.assertTrue(report["pass"], [f.message for f in findings if f.level == "error"])
        self.assertEqual([m["kind"] for m in report["mods"]],
                         ["suite:rupee", "suite:time", "suite:edge", "ultrawide:1.2.0"])
        for build in REGISTRY["third_party"]["lichii_builtins"]["builds"]:
            self.assertEqual(self.errors(enabled, lichii=build), [], build)

    def test_every_suite_package_alone(self):
        for key in mods.PACKAGES:
            self.assertEqual(self.errors([suite(key)], lichii=None, plate=PLATE), [], key)

    def test_two_variants_of_one_mod(self):
        self.assertIn("family", self.errors([suite("rupee-current-only"), suite("rupee-current-max")]))
        self.assertIn("module-slot", self.errors([suite("time-12"), suite("time-24")]))

    def test_previous_releases_are_flagged(self):
        old_rupee = validator.read_mod(OLD / "Always-On Rupee Counter v0.7 - Current Only.zip")
        old_time = validator.read_mod(OLD / "HUD of Time v1.2 - 12 Hour.zip")
        uw12 = validator.read_mod(UW / "v1.2.0" / "oot-ultrawide-21x9-3440x1440.zip")
        # the collision that caused the black screen: Rupee v0.7 vs Ultrawide 1.2
        codes, findings, _ = run([old_rupee, uw12])
        self.assertIn(("error", "ips-conflict"), codes)
        self.assertTrue(any("514 bytes" in f.message for f in findings))
        # Lichii built-ins displaced by the public releases
        self.assertIn("builtin", self.errors([old_rupee], lichii="177"))     # Texture Pool x2
        self.assertEqual(self.errors([old_rupee], lichii="95"), [])
        self.assertIn("builtin", self.errors([old_time], lichii="150"))      # FPS Unlock
        self.assertEqual(self.errors([old_time], lichii="95"), [])
        self.assertIn("builtin-state", self.errors([old_time], lichii="head-3cdc503"))
        # pre-suite and suite builds must not be mixed
        self.assertIn("legacy-mix", self.errors([old_rupee, suite("time-12")]))

    def test_foreign_mod_conflicts(self):
        tmp = self.tmp.name
        hook = 0x340A4C0
        self.assertIn("ips-conflict", self.errors(
            [suite("rupee-current-max"), synthetic(tmp, "other-hook", [(hook, bytes(4))])]))
        self.assertIn("suite-block", self.errors(
            [suite("edge"), synthetic(tmp, "squatter", [(0x3C467C0, b"abcd")])]))
        self.assertIn("module-slot", self.errors(
            [suite("rupee-current-max"), synthetic(tmp, "same-slot", modules=["subsdk7"])]))
        self.assertIn("module-slot", self.errors([synthetic(tmp, "game-slot", modules=["subsdk0"])]))
        self.assertIn("not-executable", self.errors([synthetic(tmp, "data-writer", [(0x3C47000, b"abcd")])]))
        self.assertIn("builtin", self.errors([synthetic(tmp, "on-fps", [(0x3C46210, b"abcd")])]))
        dangling = pack("<I", 0x14000000 | ((0x3C46F00 - 0x1000) // 4))      # b into empty padding
        self.assertIn("reachability", self.errors([synthetic(tmp, "dangling", [(0x1000, dangling)])]))

    def test_unknown_mods_stay_unknown(self):
        tmp = self.tmp.name
        other = synthetic(tmp, "mystery", [(0x123450, b"abcd")], romfs=["UI/x.bin"])
        twin = synthetic(tmp, "mystery2", romfs=["UI/x.bin"])
        codes, _, report = run([suite("edge"), other, twin])
        self.assertIn(("warning", "unknown-mod"), codes)
        self.assertIn(("warning", "romfs-path"), codes)
        self.assertTrue(report["pass"])
        self.assertEqual(report["mods"][1]["kind"], "unknown")
        self.assertTrue(any("not proof of gameplay" in line for line in report["limitations"]))

    def test_tampered_suite_package(self):
        tmp = Path(self.tmp.name)
        name = mods.PACKAGES["edge"]["name"]
        files = mods.build_files(REGISTRY, "edge", PLATE)
        module = bytearray(files["exefs/subsdk6"])
        module[0x180] ^= 1                                # one bit in the module text
        path = tmp / f"{name}.zip"
        with zipfile.ZipFile(path, "w") as z:
            for file, data in files.items():
                z.writestr(f"{TITLE}/{name}/{file}", bytes(module) if "subsdk" in file else data)
        self.assertIn("module", self.errors([validator.read_mod(path)], plate=PLATE))

    def test_registry_allocations(self):
        pad = REGISTRY["game"]["executable_padding"]
        suite_registry = REGISTRY["suite"]
        blocks = (suite_registry["bridge_block"], *suite_registry.get("additional_bridge_blocks", ()))
        ranges = [(core.h(block["start"]), core.h(block["end"])) for block in blocks]
        taken = []
        for build in REGISTRY["third_party"]["lichii_builtins"]["builds"].values():
            taken += [(core.h(a), core.h(b)) for a, b, _ in build["padding"]]
        for release in REGISTRY["third_party"]["ultrawide"]["releases"].values():
            taken.append((core.h(release["cave"][0]), core.h(release["cave"][1])))
        for start, end in ranges:
            self.assertTrue(core.h(pad["start"]) <= start < end <= core.h(pad["end"]))
            for a, b in taken:
                self.assertFalse(validator.overlap((a, b), (start, end)), hex(a))
        # the padding really is beyond the file's .text, and hook sites hold the originals
        core.verify_hooks(core.verify_text(TEXT, REGISTRY), REGISTRY)

    def test_build_is_deterministic(self):
        for key in mods.PACKAGES:
            self.assertEqual(mods.build_files(REGISTRY, key, PLATE), mods.build_files(REGISTRY, key, PLATE))
            packaged = suite(key)
            fresh = mods.build_files(REGISTRY, key, PLATE)
            slot = REGISTRY["mods"][mods.PACKAGES[key]["mod"]]["subsdk"]
            self.assertEqual(packaged["modules"][slot], fresh[f"exefs/{slot}"])


if __name__ == "__main__":
    unittest.main()
