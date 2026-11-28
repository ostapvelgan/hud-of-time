"""The suite's generic NSO builder must produce exactly the module format that was
verified in game: given the v1.2 sources, hhs.core.nso_module() has to rebuild the
released HUD of Time v1.2 subsdk9 byte for byte. Skipped when the pre-suite
workspace (Hyrule Timekeeper/, release-v0.7-v1.2/) is not next to the suite.
"""

import importlib.util
import sys
import unittest
import zipfile

from harness import PLATE, REGISTRY, ROOT, core, mods
from hhs import time_module

OLD = ROOT.parent / "Hyrule Timekeeper"
RELEASES = ROOT.parent / "release-v0.7-v1.2"


@unittest.skipUnless((OLD / "build_probe.py").exists() and RELEASES.exists(), "pre-suite workspace absent")
class BuilderEquivalence(unittest.TestCase):
    def old_builder(self):
        saved = list(sys.path), dict(sys.modules)
        try:
            for name in ("hud_geometry", "notify_geometry"):
                sys.modules.pop(name, None)
            sys.path[:0] = [str(OLD), str(ROOT.parent / "Hyrule HUD Shared")]
            spec = importlib.util.spec_from_file_location("old_build_probe", OLD / "build_probe.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        finally:
            sys.path[:] = saved[0]
            for name in ("hud_geometry", "notify_geometry"):
                if name in saved[1]:
                    sys.modules[name] = saved[1][name]

    def test_generic_builder_reproduces_released_v1_2_module(self):
        old = self.old_builder()
        for fmt, label in ((12, "12 Hour"), (24, "24 Hour")):
            with zipfile.ZipFile(RELEASES / f"HUD of Time v1.2 - {label}.zip") as z:
                released = z.read(next(n for n in z.namelist() if n.endswith("subsdk9")))
            self.assertEqual(old.module(True, PLATE, fmt), released)
            text = core.nso_segments(released)[0][1]
            text = text[:4] + (0x1000).to_bytes(4, "little") + text[8:]     # as the assembler emits it
            tail = core.nso_segments(released)[1][1][0x100:]
            rebuilt = core.nso_module(text, "HyruleTimekeeper", tail,
                                      data_address=time_module.DATA_ADDRESS, bss_size=time_module.BSS_SIZE)
            self.assertEqual(rebuilt, released, label)

    def test_v1_3_module_keeps_v1_2_tables(self):
        """Clock strings, plate records and geometry tables are unchanged from v1.2."""
        for key, label in (("time-12", "12 Hour"), ("time-24", "24 Hour")):
            with zipfile.ZipFile(RELEASES / f"HUD of Time v1.2 - {label}.zip") as z:
                released = z.read(next(n for n in z.namelist() if n.endswith("subsdk9")))
            fresh = mods.build_files(REGISTRY, key, PLATE)["exefs/subsdk9"]
            old_segments, new_segments = core.nso_segments(released), core.nso_segments(fresh)
            self.assertEqual(old_segments[1][1], new_segments[1][1])          # rodata
            self.assertEqual(old_segments[2], new_segments[2])                # data + bss size
            self.assertLessEqual(len(new_segments[0][1]), len(old_segments[0][1]))


if __name__ == "__main__":
    unittest.main()
