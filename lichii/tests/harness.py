"""Emulation harness shared by the suite tests (Unicorn, no game code is run).

A Machine holds a sparse image of main at BASE: only the bytes a mod's IPS writes,
`ret` stubs for the native functions a test models, and zeroed data pages. Modules
are loaded above main the way the emulator loads subsdk files, and their real
`initialize` is run against an emulated QueryMemory, so a test exercises the same
path as the game: hook word -> bridge -> registered slot -> module handler.

Every write a module makes into main is recorded; tests assert that a mod writes
only to its own registered slots.
"""

import os
import sys
from pathlib import Path
from struct import pack, unpack_from

ROOT = Path(__file__).resolve().parent.parent
ANALYSIS = Path(os.environ.get("HHS_ANALYSIS") or (ROOT.parent / ".hud-analysis"))   # your decoded game inputs (see BUILDING.md)
sys.path.insert(0, str(Path(os.environ.get("HHS_PYDEPS") or (ANALYSIS / "deps"))))     # optional extra site-packages (keystone, unicorn)
sys.path.insert(0, str(ROOT))

from unicorn import (UC_ARCH_ARM64, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_WRITE,  # noqa: E402
                     UC_MODE_ARM, Uc)
from unicorn.arm64_const import *  # noqa: E402,F401,F403
from unicorn import arm64_const as A  # noqa: E402

from hhs import core, mods  # noqa: E402

REGISTRY = core.load_registry()
PLATE = ANALYSIS / "PaNumDisplay_00.buil"
H = core.h
BASE = 0x7100000000
MAIN_SIZE = H(REGISTRY["game"]["segments"]["bss"]["end"])
MODULES = BASE + MAIN_SIZE + 0xE0000        # after main and the game's subsdk0
RAM = 0x7300000000
STACK = RAM + 0xE0000
RETURN = RAM + 0xF0000
RET = bytes.fromhex("c0035fd6")
XREG = [getattr(A, f"UC_ARM64_REG_X{i}") for i in range(29)] + [A.UC_ARM64_REG_X29, A.UC_ARM64_REG_X30]
CALLEE_SAVED = XREG[19:30]


def f32(bits):
    return unpack_from("<f", pack("<I", bits & 0xFFFFFFFF))[0]


def bits(value):
    return unpack_from("<I", pack("<f", value))[0]


def slot(name):
    return BASE + H(core.slot_of(REGISTRY, name)["address"])


def hook(mod, ident):
    return next(BASE + H(k["address"]) for k in REGISTRY["mods"][mod]["hooks"] if k["id"] == ident)


class Machine:
    def __init__(self):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.pages, self.natives, self.lines = set(), {}, []
        self.modules = []                # (base, size of text)
        self.main_writes = []            # (module index, main offset, size)
        self.cpu.mem_map(RAM, 0x100000)
        self.pages.update(range(RAM, RAM + 0x100000, 0x1000))
        self.map(BASE, 0x1000)
        self.u32(BASE + 4, H(REGISTRY["game"]["mod0_offset"]))
        for mod in REGISTRY["mods"].values():          # original instructions
            for k in (*mod["hooks"], *mod.get("reads_code", ())):
                self.write(BASE + H(k["address"]), bytes.fromhex(k["original"]))
        block = REGISTRY["suite"]["slot_block"]
        self.map(BASE + H(block["start"]), 0x1000)
        self.cpu.hook_add(UC_HOOK_CODE, self._code)
        self.cpu.hook_add(UC_HOOK_INTR, self._svc)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self._write)

    # ---- memory -----------------------------------------------------------------
    def map(self, address, size=1):
        for page in range(address & ~0xFFF, address + size, 0x1000):
            if page not in self.pages:
                self.cpu.mem_map(page, 0x1000)
                self.pages.add(page)

    def write(self, address, data):
        self.map(address, len(data))
        self.cpu.mem_write(address, bytes(data))

    def read(self, address, size):
        return bytes(self.cpu.mem_read(address, size))

    def q(self, address, value=None):
        if value is None:
            return unpack_from("<Q", self.read(address, 8))[0]
        self.write(address, pack("<Q", value))

    def u32(self, address, value=None):
        if value is None:
            return unpack_from("<I", self.read(address, 4))[0]
        self.write(address, pack("<I", value))

    def u8(self, address, value=None):
        if value is None:
            return self.read(address, 1)[0]
        self.write(address, bytes([value]))

    def reg(self, index, value=None):
        if value is None:
            return self.cpu.reg_read(XREG[index])
        self.cpu.reg_write(XREG[index], value)

    def sreg(self, index):
        return self.cpu.reg_read(getattr(A, f"UC_ARM64_REG_S{index}")) & 0xFFFFFFFF

    # ---- main -------------------------------------------------------------------
    def apply_ips(self, blob):
        for offset, data in core.parse_ips32(blob):
            self.write(BASE + offset, data)

    def install(self, mod):
        """Apply a suite mod's IPS (hook words + bridges)."""
        self.apply_ips(core.mod_patch(REGISTRY, mod))

    def native(self, offset, handler):
        """handler(machine) -> result for x0 or None; the stub then returns to LR.
        A handler may call machine.cpu.emu_stop() and return 'stop'."""
        self.write(BASE + offset, RET)
        self.natives[BASE + offset] = handler

    # ---- modules ----------------------------------------------------------------
    def load(self, nso):
        base = MODULES + len(self.modules) * 0x100000
        segments = core.nso_segments(nso)
        for address, data, extra in segments:
            self.write(base + address, data)
        data_address, data, bss = segments[2]
        self.map(base + data_address, len(data) + bss)
        self.modules.append((base, len(segments[0][1])))
        return base

    def init(self, base):
        """Run the module's DT_INIT; returns the log lines it printed."""
        before = len(self.lines)
        self.call(base + 0x20)
        return self.lines[before:]

    def call(self, start, until=RETURN, count=200000, **regs):
        self.cpu.reg_write(A.UC_ARM64_REG_SP, STACK)
        self.cpu.reg_write(A.UC_ARM64_REG_LR, RETURN)
        for name, value in regs.items():
            self.reg(int(name[1:]), value)
        self.cpu.emu_start(start, until, count=count)
        return self.cpu.reg_read(A.UC_ARM64_REG_PC)

    # ---- hooks ------------------------------------------------------------------
    def _code(self, cpu, address, _size, _user):
        handler = self.natives.get(address)
        if handler is None:
            return
        result = handler(self)
        if result == "stop":
            return
        if result is not None:
            cpu.reg_write(A.UC_ARM64_REG_X0, result)
        cpu.reg_write(A.UC_ARM64_REG_PC, cpu.reg_read(A.UC_ARM64_REG_LR))

    def _mappings(self):
        out = [(BASE, H(REGISTRY["game"]["segments"]["rodata"]["start"]), 5),
               (BASE + H(REGISTRY["game"]["segments"]["rodata"]["start"]), 0xC06000, 1),
               (BASE + H(REGISTRY["game"]["segments"]["data"]["start"]), 0x653000, 3),
               (BASE + MAIN_SIZE, 0xE0000, 5)]                       # subsdk0 stand-in
        for base, text_size in self.modules:
            span = (text_size + 0xFFF) & ~0xFFF                       # one or two text pages
            out += [(base, span, 5), (base + span, 0x1000, 1), (base + span + 0x1000, 0x30000, 3)]
        return sorted(out)

    def _svc(self, cpu, _intno, _user):
        pc = cpu.reg_read(A.UC_ARM64_REG_PC)
        number = (self.u32(pc - 4) >> 5) & 0xFFFF
        x0 = cpu.reg_read(A.UC_ARM64_REG_X0)
        if number == 6:                                # QueryMemory(x0 = info, x2 = address)
            query = cpu.reg_read(A.UC_ARM64_REG_X2)
            found, floor = None, 0
            for start, size, perm in self._mappings():
                if start <= query < start + size:
                    found = (start, size, perm)
                if start + size <= query:
                    floor = max(floor, start + size)
            start, size, perm = found or (floor, query + 1 - floor, 0)
            cpu.mem_write(x0, pack("<QQIII", start, size, 3, 0, perm))
            cpu.reg_write(A.UC_ARM64_REG_X0, 0)
        elif number == 0x27:                           # OutputDebugString
            self.lines.append(self.read(x0, cpu.reg_read(A.UC_ARM64_REG_X1)).decode("ascii"))
            cpu.reg_write(A.UC_ARM64_REG_X0, 0)
        else:
            raise AssertionError(f"unexpected svc {number:#x} at {pc:#x}")

    def _write(self, cpu, _access, address, size, _value, _user):
        if not BASE <= address < BASE + MAIN_SIZE:
            return
        pc = cpu.reg_read(A.UC_ARM64_REG_PC)
        for index, (base, text) in enumerate(self.modules):
            if base <= pc < base + text:
                self.main_writes.append((index, address - BASE, size))

    def main_write_ranges(self):
        return sorted({(offset, size) for _, offset, size in self.main_writes})


def owned_slots(mod):
    return sorted((H(s["address"]), s["size"]) for s in REGISTRY["mods"][mod]["slots"].values())


def package_module(key):
    files = mods.build_files(REGISTRY, key, PLATE)
    return next(v for k, v in files.items() if "subsdk" in k)
