"""(hhs) Hyrule HUD Suite on Longshot: every installed suite mod's hooks in the lifted C (core 7).

How it connects (core 6): the installer appends one marked block to the end of nx2/oot_patches.py (before its
`if __name__ == "__main__":` line) that calls wrap() here. wrap() checks the two functions it wraps by their signatures and
their results, then puts the suite's edits after Longshot's own in patch_file (one lifted file) and its strict count before
Longshot's in report (once per lift). Every caller of those two functions reaches the wrapped ones: nx2/chunks.py's edit_c and
report, oot_patches.apply, and (Longshot 3.0) oot_patches.touches, which nx2/guest_locals.py asks of each function before it
gives the function C locals for its registers. A function a suite site changes therefore keeps its registers in the context,
as the host code it calls expects. Our marks name "(nx2/oot_patches.py", so guest_locals.check_patched also stops the lift
if such a function was given locals anyway.

Before core 6 the installer inserted two lines inside patch_file and report at exact text anchors; Longshot 3.0.0 changed
the text there, so those packages refused to install. The installer now removes those lines when it finds them.

Each installed mod brings one JSON file in nx2/hhs_sites/ (a .json under nx2/ is in make_game.py's lift key, so adding,
changing or removing one translates the game again). A site file:

    {"mod": "Always-On Rupee Counter", "sites": [
        {"id": "scheduler", "kind": "call",  "at": "0x340A4C0", "target": "0x33983C0", "host": "hhs_sched_hook"},
        {"id": "close", "kind": "guard", "function": "0x33C3B10", "at": "0x33C3B88", "target": "0x2CDEF0",
         "label": "0x33C3BA4", "host": "hhs_rupee_defer_close"},
        {"id": "equip", "kind": "entry", "function": "0xA7ACD0", "host": "hhs_armory_equip_entry", "replace": false}]}

Addresses are main offsets (main is at 0x80020000 in the lift). Kinds:
  call   the `bl target` at `at` calls host instead (void host(Ctx *c); it makes the native call itself when it wants it)
  guard  in `function`, before its `bl target` at `at`: if (host(c)) goto the function's label `label` (int host(Ctx *c))
  entry  at the start of `function`: host(c) (void), or with "replace": if (host(c)) return; (int; host sets x0)

Strict, for the supported game build: report() stops the lift unless every site was found exactly once (and a guard found
its label in its function), and no two sites claim the same place. A Longshot change that moves a site never builds
silently. Nothing here looks at Longshot's version number: what is checked is the lifted code itself.
"""
import collections
import glob
import importlib.util
import inspect
import json
import os
import re

CORE = 7   # (7: a placeholder of build-time data counts as missing)
HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = 0x80020000
INCLUDE = '#include "a64.h"'
KEY = "hhs site "
# (Longshot's nx2/guest_locals.py PATCH_MARK is "(nx2/oot_patches.py": a function carrying it must keep its context)
MARK = "/* (nx2/oot_patches.py via nx2/hhs_patches.py: %s, %s) */"
OLD_MARK = "/* (nx2/hhs_patches.py: %s, %s) */"   # (core 1-5)
_sites = None
_needles = None
_generators = []   # (a mod's build-time data makers: its site file's "generate" list, nx2/<name>.py generate())


def _hex(v):
    return int(v, 16) if isinstance(v, str) else int(v)


def sites():
    """[(mod, site)] from nx2/hhs_sites/*.json, sorted by file name; errors stop the lift"""
    global _sites, _needles
    if _sites is None:
        found = []
        for path in sorted(glob.glob(os.path.join(glob.escape(HERE), "hhs_sites", "*.json"))):
            with open(path, encoding="utf-8") as f:
                spec = json.load(f)
            for g in spec.get("generate", []):
                if (spec["mod"], g) not in _generators:
                    _generators.append((spec["mod"], g))
            for s in spec["sites"]:
                s = dict(s, file=os.path.basename(path), mod=spec["mod"])
                kind = s["kind"]
                if kind not in ("call", "guard", "entry"):
                    raise SystemExit("hhs_patches: %s: unknown kind %r" % (path, kind))
                if kind in ("call", "guard"):
                    at, target = _hex(s["at"]), _hex(s["target"])
                    # (core 5) "callee": the lifted function the call reaches when its target is an import stub (the lift
                    # calls the import itself, e.g. the SDK's nn::os::UnlockMutex): its guest address, not a main offset
                    callee = _hex(s["callee"]) if "callee" in s else MAIN + target
                    s["text"] = "c->x[30] = 0x%xULL; f_%x(c);" % (MAIN + at + 4, callee)
                    s["needle"] = s["text"]
                    if kind == "call":   # (a file patched by an earlier run has the host call instead of the text)
                        s["done"] = "%s(c);   " % s["host"] + MARK % (s["mod"], s["id"])
                if kind in ("guard", "entry"):
                    head = "void f_%x(Ctx *__restrict A64_NOESC c) {" % (MAIN + _hex(s["function"]))
                    # (Longshot 3.0's lift may write CRLF: the head's line ends either way)
                    s["head"] = re.compile(re.escape(head) + r"\r?\n")
                    if kind == "entry":
                        s["needle"] = head
                if kind == "guard":
                    s["label_text"] = "L_%x:" % (MAIN + _hex(s["label"]))
                s["key"] = KEY + "%s/%s" % (s["file"], s["id"])
                s["place"] = (kind, _hex(s.get("at", s.get("function"))))
                found.append(s)
        _sites = found
        _needles = tuple({s["needle"] for s in found} | {s["done"] for s in found if "done" in s})
    return _sites


def _decl(s):
    if s["kind"] == "call" or (s["kind"] == "entry" and not s.get("replace")):
        return "extern void %s(Ctx *c);" % s["host"]
    return "extern int %s(Ctx *c);" % s["host"]


def _function(out, head):
    m = head.search(out)
    if not m:
        return None
    end = out.find("\n}", m.end())
    return (m.start(), m.end(), end) if end >= 0 else None


def _newline(out):
    return "\r\n" if "\r\n" in out[:4096] else "\n"


def patch_file(out, name, supported, counts, lines):
    """One lifted file: (its text). counts[site key] gets each place found, patched now or by an earlier run."""
    if not supported:
        return out
    all_sites = sites()
    if not any(n in out for n in _needles):   # (most of the lift's files and functions: nothing of ours)
        return out
    nl = _newline(out)
    for s in all_sites:
        if s["needle"] not in out and s.get("done", "\0") not in out:
            continue
        mark = MARK % (s["mod"], s["id"])
        if s["kind"] == "call":
            new = "c->x[30] = 0x%xULL; %s(c);   %s" % (MAIN + _hex(s["at"]) + 4, s["host"], mark)
            n = out.count(new) + out.count(s["text"])
            if s["text"] in out:
                out = out.replace(s["text"], new)
                lines.append("hhs_patches: %s %s at main+%s in %s" % (s["mod"], s["id"], s["at"], name))
            counts[s["key"]] += n
            if n:
                out = _with_decl(out, s, nl)
            continue
        span = _function(out, s["head"])
        if not span:
            continue
        start, body_at, end = span
        body = out[body_at:end]
        if s["kind"] == "entry":
            line = ("    if (%s(c)) return;   %s" if s.get("replace") else "    %s(c);   %s") % (s["host"], mark) + nl
            if not body.startswith(line):
                body = line + body
                lines.append("hhs_patches: %s %s at the entry of main+%s in %s" % (s["mod"], s["id"], s["function"], name))
            counts[s["key"]] += 1
        else:   # guard
            guard = "if (%s(c)) { goto %s; }   %s " % (s["host"], s["label_text"][:-1], mark)
            if s["label_text"] not in body:
                lines.append("hhs_patches: %s %s: no %s in its function in %s" % (s["mod"], s["id"], s["label_text"], name))
                continue
            here = body.count(s["text"])
            if here != 1:
                lines.append("hhs_patches: %s %s: its call found %d times in its function in %s" % (s["mod"], s["id"], here, name))
                continue
            if guard + s["text"] not in body:
                body = body.replace(s["text"], guard + s["text"], 1)
                lines.append("hhs_patches: %s %s before main+%s in %s" % (s["mod"], s["id"], s["at"], name))
            counts[s["key"]] += 1
        out = _with_decl(out[:body_at] + body + out[end:], s, nl)
    return out


def _with_decl(out, s, nl):
    d = _decl(s) + nl
    if d in out:
        return out
    at = out.find(INCLUDE)
    if at < 0:   # (a lone function's text, e.g. oot_patches.touches gives one with the include put on it)
        return out
    eol = out.find("\n", at) + 1
    return out[:eol] + d + out[eol:]


def report(total, supported):
    if not supported:
        return
    all_sites = sites()
    places = {}
    bad = []
    for s in all_sites:
        if s["place"] in places:
            bad.append("%s and %s claim the same place %s" % (places[s["place"]], s["key"], s["place"]))
        places[s["place"]] = s["key"]
        if total[s["key"]] != 1:
            bad.append("%s found %d times" % (s["key"][len(KEY):], total[s["key"]]))
    if bad:
        raise SystemExit("hhs_patches: Hyrule HUD Suite: this Longshot's translated game code no longer matches where the "
                         "suite connects (%s). The build is stopped so the game is not built with a broken mod. Run "
                         "Uninstall.cmd of the suite mods to build without them, and check for an updated package."
                         % "; ".join(bad))
    generate()
    mods = sorted({s["mod"] for s in all_sites})
    print("hhs_patches: core %d: %d sites of %d mod(s) found once each and patched: %s"
          % (CORE, len(all_sites), len(mods), ", ".join(mods) or "none installed"))


def generate():
    """Each installed mod's build-time data, from the player's own game files (OOT_ROMFS, which make_game.py gives the
    lift): nx2/<name>.py generate(romfs, host_dir) writes host/<its>_gen.h. A failure stops the build with the mod's name."""
    romfs = os.environ.get("OOT_ROMFS", "")
    host = os.environ.get("HHS_GEN_HOST") or os.path.join(os.path.dirname(HERE), "host")
    if _generators and romfs and not os.path.isdir(romfs):
        _wait_for_romfs(romfs)
    for mod, name in _generators:
        if not romfs or not os.path.isdir(romfs):
            gen = os.path.join(host, name.replace("hhs_gen_", "hhs_") + "_plate_gen.h")
            if not os.path.isfile(gen) or "HHS_PLACEHOLDER" in open(gen, encoding="utf-8", errors="replace").read():
                raise SystemExit("hhs_patches: Hyrule HUD Suite: %s needs your game files to make its data during the build, "
                                 "and they were not there (%s). Build the game once without the suite mods (or let this build "
                                 "finish without them: run their Uninstall.cmd), then install them and rebuild." % (mod, romfs or "OOT_ROMFS unset"))
            print("hhs_patches: WARNING: no game files (OOT_ROMFS) for %s's build-time data (%s): kept as it was" % (mod, name))
            continue
        try:
            spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            print(m.generate(romfs, host))
        except SystemExit:
            raise
        except Exception as e:
            raise SystemExit("hhs_patches: %s could not make its data from your game files (%s): %s. The build is stopped."
                             % (mod, name, e))


def _wait_for_romfs(romfs, limit_s=3600):
    """(Longshot 3.0, #1569) A first build from a .nup reads the game files in a thread while the lift runs, into
    <game folder>/.game/romfs, and moves the finished folder to <game folder>/romfs at the end. While that is under way
    (the staged folder is there), wait for the move: then every file is in place."""
    import time
    staged = os.path.join(os.environ.get("OOT_DUMP") or os.path.dirname(romfs), ".game")
    if not os.path.isdir(staged):
        return
    print("hhs_patches: waiting for the game files to finish unpacking (%s), for the suite's build-time data" % romfs, flush=True)
    start = time.time()
    while not os.path.isdir(romfs) and os.path.isdir(staged) and time.time() - start < limit_s:
        time.sleep(2)
    print("hhs_patches: game files %s after %.0f s" % ("ready" if os.path.isdir(romfs) else "NOT ready", time.time() - start),
          flush=True)


# ---- the connection (core 6): wrap() is called from the block the installer appends to nx2/oot_patches.py ----------------

def _params(f):
    try:
        return [(p.name, p.default) for p in inspect.signature(f).parameters.values()]
    except (TypeError, ValueError):
        return None


def check(patch_file_fn, report_fn):
    """The shape the wrappers rely on, from the functions themselves: [] when it holds, else what does not"""
    bad = []
    p = _params(patch_file_fn)
    if not p or len(p) != 3 or p[2] != ("protect_hearts", False):
        bad.append("patch_file(s, name, protect_hearts=False) is now %s" % (p,))
    r = _params(report_fn)
    if not r or len(r) != 3 or r[2] != ("protect_hearts", False):
        bad.append("report(paths, counts, protect_hearts=False) is now %s" % (r,))
    return bad


def wrap(patch_file_fn, report_fn):
    """(patch_file, report) with the suite's edits after Longshot's own and its strict count before Longshot's report.
    A shape this core does not know stops the lift with what changed (never a build without the hooks it was asked for)."""
    if getattr(patch_file_fn, "_hhs_wrapped", False):   # (the module read twice in one process: wrapped once)
        return patch_file_fn, report_fn
    bad = check(patch_file_fn, report_fn)
    if bad:
        raise SystemExit("hhs_patches: Hyrule HUD Suite: this Longshot's nx2/oot_patches.py has changed where the suite "
                         "connects (%s). The build is stopped. Run Uninstall.cmd of the suite mods to build without them, and "
                         "check for an updated package." % "; ".join(bad))

    def patch_file(s, name, protect_hearts=False):
        result = patch_file_fn(s, name, protect_hearts)
        if not (isinstance(result, tuple) and len(result) == 3 and isinstance(result[0], str)
                and hasattr(result[1], "__getitem__") and isinstance(result[2], list)):
            raise SystemExit("hhs_patches: Hyrule HUD Suite: nx2/oot_patches.py patch_file no longer returns "
                             "(text, counts, lines). The build is stopped.")
        out, counts, lines = result
        if not isinstance(counts, collections.Counter):   # (a plain dict: missing keys read as 0, as a Counter's do)
            counts = collections.Counter(counts)
        out = globals()["patch_file"](out, name, protect_hearts, counts, lines)
        return out, counts, lines

    def report(paths, counts, protect_hearts=False):
        total = collections.Counter()
        for c in counts:
            total.update(c)
        globals()["report"](total, protect_hearts)
        return report_fn(paths, counts, protect_hearts)

    patch_file._hhs_wrapped = True
    patch_file.__doc__ = patch_file_fn.__doc__
    report.__doc__ = report_fn.__doc__
    return patch_file, report


def describe():
    """One line for the build log: the core, the site files and their sites"""
    s = sites()
    files = sorted({x["file"] for x in s})
    return "hhs_patches: Hyrule HUD Suite core %d connected (%d site file(s): %s)" % (CORE, len(files), ", ".join(files) or "none")
