"""Check a build environment for this repository (read-only; standard library only).

    python tools/check_env.py
"""
import importlib, os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
ok = True
def say(good, what, hint=""):
    global ok
    ok &= good
    print(("  ok   " if good else "  MISSING ") + what + ("" if good else "  -> " + hint))
print("Python", sys.version.split()[0]); say(sys.version_info >= (3, 10), "Python 3.10+", "install a newer Python")
analysis = Path(os.environ.get("HHS_ANALYSIS") or (ROOT / ".hud-analysis"))
deps = Path(os.environ.get("HHS_PYDEPS") or (analysis / "deps"))
if deps.is_dir(): sys.path.insert(0, str(deps))
if (ROOT / "lichii").is_dir():
    print("Lichii edition:")
    for mod in ("keystone", "unicorn"):
        try: importlib.import_module(mod); say(True, "python module " + mod)
        except Exception: say(False, "python module " + mod, "pip install -r lichii/requirements.txt (or set HHS_PYDEPS)")
    for f in ("text.bin", "PaNumDisplay_00.buil"):
        say((analysis / f).is_file(), f"{analysis / f}", "set HHS_ANALYSIS to your decoded game inputs (see BUILDING.md)")
if any((ROOT / d / "runtime" / "build.ps1").is_file() for d in ("hsml", "hsml-runtime")):
    print("HSML edition:")
    cc = None
    roots = [os.environ.get("HHS_LLVM_MINGW")]
    lad = os.environ.get("LOCALAPPDATA")
    if lad and (Path(lad) / "LongshotLauncher" / "toolchains").is_dir():
        roots += [str(p / "LongshotBuilder" / "tools" / "llvm-mingw") for p in sorted((Path(lad) / "LongshotLauncher" / "toolchains").iterdir(), reverse=True)]
    for r in filter(None, roots):
        c = Path(r) / "bin" / "x86_64-w64-mingw32-clang.exe"
        if c.is_file(): cc = c; break
    say(cc is not None, "llvm-mingw clang" + (f" ({cc})" if cc else ""), "set HHS_LLVM_MINGW (Longshot's launcher downloads one)")
    say(bool(shutil.which("powershell") or shutil.which("pwsh")), "PowerShell", "Windows PowerShell 5.1 is required")
sys.exit(0 if ok else 1)
