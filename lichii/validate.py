"""Validate a combination of enabled mods, or print the suite's compatibility matrix.

  python validate.py MOD [MOD ...] [--lichii 177] [--json report.json]
        MOD = a Lichii import ZIP, an installed mod folder, or a bare .ips file.
        Pass exactly the mods that are ENABLED together.
  python validate.py --installed "<load>/0400486024DEC000" [--disabled-from qt-config.ini]
        Every mod folder there, minus the ones Lichii lists as disabled.
  python validate.py --matrix [--markdown docs/COMPATIBILITY_MATRIX.md]
        Every supported configuration of the five suite packages against every
        registered Ultrawide release/variant and Lichii build.
  python validate.py --matrix --equipment-probes
        Each equipment diagnostic alone and both together across the same
        suite configurations, including without the suite.
  python validate.py --matrix --equipment-visual
        The same for Sword v0.4 and the historical Sword / Shield v0.3 packages.

Exit codes: 0 no static conflict, 2 conflict found, 1 input error.
A static pass is never proof of gameplay; the report lists what is not checked.
"""

import argparse
import json
import re
import os
import sys
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ANALYSIS = Path(os.environ.get("HHS_ANALYSIS") or (ROOT.parent / ".hud-analysis"))   # your decoded game inputs (see BUILDING.md)
sys.path.insert(0, str(Path(os.environ.get("HHS_PYDEPS") or (ANALYSIS / "deps"))))     # optional extra site-packages (keystone, unicorn)
sys.path.insert(0, str(ROOT))

from hhs import core, mods, validator  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "ultrawide"
GAMEPLAY = ROOT / "registry" / "gameplay_results.json"


def disabled_addons(config):
    """Folder names Lichii lists under [DisabledAddOns] for the registered title."""
    names = []
    for line in Path(config).read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.match(r"\d+\\disabled\\\d+\\d=(.*)$", line.strip())
        if match:
            names.append(match.group(1).strip().strip('"'))
    return names


def matrix(registry, text, equipment_probes=False, equipment_visual=False):
    packages = {key: ROOT / "dist" / f"{p['name']}.zip" for key, p in mods.PACKAGES.items()}
    extra = {}
    if equipment_probes:
        probe_dir = ROOT / "test-builds" / "equipment-probes"
        extra = {key: probe_dir / f"{p['name']}.zip" for key, p in mods.PROBES.items()}
    elif equipment_visual:
        visual_dir = ROOT / "test-builds" / "equipment-visual"
        for key, package in (mods.VISUALS | mods.ICON_TESTS).items():
            filename = f"{package['name']}.zip"
            path = visual_dir / filename
            withdrawn = visual_dir / "withdrawn-v0.1" / filename
            extra[key] = withdrawn if not path.exists() and withdrawn.exists() else path
    packages.update(extra)
    missing = [str(p) for p in packages.values() if not p.exists()]
    core.require(not missing, "Missing packages: " + ", ".join(missing))
    loaded = {key: validator.read_mod(path) for key, path in packages.items()}
    rupee, time = ("rupee-current-only", "rupee-current-max"), ("time-12", "time-24")
    suite = [tuple(k for k in combo if k)
             for combo in product((None, *rupee), (None, *time), (None, "edge"))]
    ours = [combo for combo in suite if combo]
    if extra:
        equipment_cases = [(key,) for key in extra] + [("sword", "shield") if equipment_visual else tuple(extra)]
        ours = [item + combo for item, combo in product(equipment_cases, suite)]
    ultrawide = [("none", None)]
    for path in sorted(FIXTURES.rglob("*")):
        if path.suffix in (".zip", ".ips"):
            ultrawide.append((f"{path.parent.name}/{path.stem}", validator.read_mod(path)))
    builds = list(registry["third_party"]["lichii_builtins"]["builds"])
    played = json.loads(GAMEPLAY.read_text(encoding="utf-8"))["results"] if GAMEPLAY.exists() else []
    rows, failures = [], 0
    for (uw_label, uw_mod), build in product(ultrawide, builds):
        bad = []
        for combo in ours:
            enabled = [loaded[k] for k in combo] + ([uw_mod] if uw_mod else [])
            findings, _ = validator.validate(enabled, registry, text, lichii=build)
            errors = [f for f in findings if f.level == "error"]
            # An Ultrawide release that displaces a newer Lichii built-in is that pair's
            # own conflict, present without our mods; report it but do not blame ours.
            own = [f for f in errors if any(m in {loaded[k]["name"] for k in combo} for m in f.mods)
                   or not f.mods]
            if own:
                bad.append((combo, own))
        base_findings, _ = validator.validate([uw_mod], registry, text, lichii=build) if uw_mod else ([], None)
        base_errors = [f.message for f in base_findings if f.level == "error"]
        failures += bool(bad)
        rows.append({"ultrawide": uw_label, "lichii": build, "combinations": len(ours),
                     "suite_conflicts": [{"mods": c, "errors": [f.message for f in e]} for c, e in bad],
                     "ultrawide_vs_lichii": base_errors})
    return {"suite_combinations": [list(c) for c in ours], "rows": rows, "gameplay": played,
            "equipment_probes": equipment_probes, "equipment_visual": equipment_visual,
            "pass": failures == 0}


def matrix_markdown(result, registry):
    equipment = result["equipment_probes"] or result.get("equipment_visual")
    flag = (" --equipment-probes" if result["equipment_probes"] else
            " --equipment-visual" if equipment else "")
    if result.get("equipment_visual"):
        cases = ("each equipment icon test (" + ", ".join(p["version"] for p in mods.ICON_TESTS.values())
                 + ") alone and the historical Sword/Shield v0.3 packages alone and together")
    elif equipment:
        cases = "Sword probe only, Shield probe only, or both"
    else:
        cases = "suite packages"
    lines = [f"# Compatibility matrix (generated by `python validate.py --matrix{flag}`)", "",
             f"Static validation covers {len(result['suite_combinations'])} configurations of {cases} "
             "(each Rupee variant or none, each clock format or none, and Edge-to-Edge enabled or disabled). "
             "A clean cell means the configurations passed static checks for that Ultrawide patch and "
             "that Lichii build's built-ins. Gameplay results are recorded below.", "",
             "| Ultrawide patch | " + " | ".join(f"Lichii {b}" for b in
                                                 registry["third_party"]["lichii_builtins"]["builds"]) + " |",
             "|---|" + "---|" * len(registry["third_party"]["lichii_builtins"]["builds"])]
    by_uw = {}
    for row in result["rows"]:
        by_uw.setdefault(row["ultrawide"], {})[row["lichii"]] = row
    notes = []
    for uw, cells in by_uw.items():
        out = []
        for build, row in cells.items():
            if row["suite_conflicts"]:
                out.append("**CONFLICT**")
            elif row["ultrawide_vs_lichii"]:
                out.append("clean (1)")
                notes.append((uw, build, row["ultrawide_vs_lichii"][0]))
            else:
                out.append("clean")
        lines.append(f"| {uw} | " + " | ".join(out) + " |")
    lines += ["", "(1) Our packages are clean, but this Ultrawide release itself overlaps a built-in of "
              "that Lichii build (Lichii then skips the built-in). That is between Ultrawide and Lichii; "
              "use an Ultrawide release made for that Lichii build.", ""]
    for uw, build, message in notes[:12]:
        lines.append(f"- {uw} on Lichii {build}: {message}")
    lines += ["", "## Mutually exclusive / unsupported", "",
              "- Two Always-On Rupee Counter builds, two HUD of Time builds, or two Ultrawide builds together.",
              "- Any suite package together with a pre-suite build of our mods (Rupee v0.5-v0.8, "
              "HUD of Time v1.0-v1.2.1, Edge-to-Edge v0.1-v0.3).",
              "- Another mod shipping `subsdk6`, `subsdk7` or `subsdk9`.",
              "- Widescreen 16x10: supported by Rupee and Time; Edge-to-Edge stays inactive by design.",
              "- Any mod the validator reports as UNKNOWN: not claimed either way.", "",
              "## Gameplay results (registry/gameplay_results.json)", "",
              "| Date | Lichii | Ultrawide | Enabled mods | Result | Source |", "|---|---|---|---|---|---|"]
    for r in result["gameplay"]:
        lines.append(f"| {r['date']} | {r['lichii']} | {r['ultrawide']} | {'; '.join(r['mods'])} | "
                     f"{r['result']} | {r['source']} |")
    lines += [""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mods", nargs="*", type=Path)
    parser.add_argument("--installed", type=Path, help="a load/<title id> folder")
    parser.add_argument("--disabled-from", type=Path, help="Lichii qt-config.ini (skips disabled add-ons)")
    parser.add_argument("--lichii", help="check built-ins of one Lichii build only (default: all registered)")
    parser.add_argument("--text", type=Path, default=ANALYSIS / "text.bin")
    parser.add_argument("--plate", type=Path, default=ANALYSIS / "PaNumDisplay_00.buil")
    parser.add_argument("--no-rebuild", action="store_true", help="do not compare suite modules with a rebuild")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--matrix", action="store_true")
    parser.add_argument("--equipment-probes", action="store_true", help="use diagnostic ZIPs in the matrix")
    parser.add_argument("--equipment-visual", action="store_true", help="use the visual Sword/Shield test ZIPs")
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    if (args.equipment_probes or args.equipment_visual) and not args.matrix:
        parser.error("--equipment-probes / --equipment-visual require --matrix")
    if args.equipment_probes and args.equipment_visual:
        parser.error("choose one of --equipment-probes and --equipment-visual")
    try:
        registry = core.load_registry()
        text = args.text.read_bytes() if args.text.exists() else None
        if args.matrix:
            result = matrix(registry, text, args.equipment_probes, args.equipment_visual)
            bad = [r for r in result["rows"] if r["suite_conflicts"]]
            print(f"{len(result['rows'])} Ultrawide x Lichii cells, {len(result['suite_combinations'])} suite "
                  f"combinations each: {len(bad)} with a suite conflict")
            for row in bad:
                print(f"  CONFLICT {row['ultrawide']} / Lichii {row['lichii']}: {row['suite_conflicts'][0]}")
            if args.markdown:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_bytes(matrix_markdown(result, registry).encode("utf-8"))
                print("Wrote", args.markdown)
            if args.json:
                args.json.write_bytes(json.dumps(result, indent=1).encode("utf-8"))
            print("Static validation only; no configuration was played by this tool.")
            return 0 if result["pass"] else 2
        paths = list(args.mods)
        if args.installed:
            core.require(args.installed.is_dir(), "--installed must be an existing folder")
            skip = set(disabled_addons(args.disabled_from)) if args.disabled_from else set()
            paths += sorted(p for p in args.installed.iterdir() if p.is_dir() and p.name not in skip)
            if skip:
                print(f"Skipping {len(skip)} add-on(s) disabled in Lichii")
        core.require(paths, "Give the enabled mods (ZIPs / folders), or --installed, or --matrix.")
        mod_list = [validator.read_mod(p) for p in paths]
        plate = None if args.no_rebuild or not args.plate.exists() else args.plate
        findings, report = validator.validate(mod_list, registry, text, args.lichii, plate)
        validator.print_report(findings, report)
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_bytes(json.dumps(report, indent=1).encode("utf-8"))
            print("Saved", args.json)
        return 0 if report["pass"] else 2
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
