"""Build the five Hyrule HUD Suite packages from source.

  python build.py                    # all five ZIPs into dist/
  python build.py --only edge time-12

Needs the workspace's decoded main .text and PaNumDisplay_00.buil (both produced
from the user's own game dump; neither is copied into any package) and the
keystone assembler from .hud-analysis/deps (added to sys.path automatically).
Output is deterministic: the same sources and registry give byte-identical ZIPs,
and dist/SHA256SUMS.txt records them.
"""

import argparse
import os
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ANALYSIS = Path(os.environ.get("HHS_ANALYSIS") or (ROOT.parent / ".hud-analysis"))   # your decoded game inputs (see BUILDING.md)
sys.path.insert(0, str(Path(os.environ.get("HHS_PYDEPS") or (ANALYSIS / "deps"))))     # optional extra site-packages (keystone, unicorn)
sys.path.insert(0, str(ROOT))

from hhs import core, mods  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--text", type=Path, default=ANALYSIS / "text.bin",
                        help="decoded main .text of the registered build")
    parser.add_argument("--plate", type=Path, default=ANALYSIS / "PaNumDisplay_00.buil")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--only", nargs="+", choices=sorted(mods.ALL_PACKAGES))
    args = parser.parse_args()
    try:
        registry = core.load_registry()
        text = core.verify_text(args.text.read_bytes(), registry)
        core.verify_hooks(text, registry)
        sums = []
        keys = args.only or mods.PACKAGES
        out = args.out
        if out.resolve() == (ROOT / "dist").resolve():
            test_keys = [key for key in keys if "archive" not in mods.ALL_PACKAGES[key]]
            if any(key in mods.PROBES or key in mods.EQUIP_PROBES or key in mods.DRAWERS for key in test_keys):
                out = ROOT / "test-builds" / "equipment-probes"
            elif any(key in mods.VISUALS or key in mods.HEAP_PROBES or key in mods.ICON_TESTS for key in test_keys):
                out = ROOT / "test-builds" / "equipment-visual"
            mixed = {key in mods.PACKAGES or "archive" in mods.ALL_PACKAGES[key] for key in keys}
            if len(mixed) > 1:
                raise core.BuildError("Build release packages and test packages in separate runs.")
        for key in keys:
            package = mods.ALL_PACKAGES[key]
            files = mods.build_files(registry, key, args.plate)
            path = core.write_package(out / f"{package.get('archive', package['name'])}.zip", registry,
                                      package["name"], files)
            digest = sha256(path.read_bytes()).hexdigest()
            sums.append(f"{digest}  {path.name}")
            module = next(v for k, v in files.items() if "subsdk" in k)
            print(f"{path.name}: module text {len(core.nso_segments(module)[0][1])} bytes, {digest[:16]}")
        if not args.only:
            (args.out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="ascii")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Build failed: {error}\n")
    print(f"Verified {registry['game']['title_id']} / v{registry['game']['update']} / "
          f"{registry['game']['build_id']}")


if __name__ == "__main__":
    main()
