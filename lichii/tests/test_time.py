"""HUD of Time: layout clone, clock, icons, stacking and native fallback.

The in-game-verified v1.2 check (Hyrule Timekeeper/verify_hud.py) with the suite's
registered hooks, bridges and slots: the layout and UI bridges come from the mod's
real IPS, the module is the packaged subsdk9 image, and stacking is decided by the
Rupee handshake slot instead of a hook signature.

  python tests/test_time.py            (both formats; needs .hud-analysis)
"""

from pathlib import Path
from struct import pack, pack_into, unpack_from


import os
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
ANALYSIS = Path(os.environ.get("HHS_ANALYSIS") or (ROOT.parent / ".hud-analysis"))   # your decoded game inputs (see BUILDING.md)
sys.path.insert(0, str(Path(os.environ.get("HHS_PYDEPS") or (ANALYSIS / "deps"))))     # optional extra site-packages (keystone, unicorn)
sys.path.insert(0, str(ROOT))

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_WRITE, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR, UC_ARM64_REG_PC, UC_ARM64_REG_S0, UC_ARM64_REG_S1, UC_ARM64_REG_SP, UC_ARM64_REG_X0,
    UC_ARM64_REG_X1, UC_ARM64_REG_X2,
)

from hhs import core, time_module  # noqa: E402
from hhs.time_module import PLATE_COLOR_MAP, hud_geometry  # noqa: E402

REGISTRY = core.load_registry()
TIME = REGISTRY["mods"]["time"]
CAVE = core.h(TIME["bridges"]["time_ui"]["start"])
LAYOUT_BRIDGE = core.h(TIME["bridges"]["time_layout"]["start"])
SLOT_UI = core.h(TIME["slots"]["time_ui"]["address"])
SLOT_RUPEE = core.h(core.slot_of(REGISTRY, "rupee_sched")["address"])
PLATE_LAYOUT = ANALYSIS / "PaNumDisplay_00.buil"
LAYOUT = ANALYSIS / "PlayerStatus_00.buil"
MAIN = 0x80000000
MODULE = 0x90000000
SCRATCH = 0xA0000000

UNASSIGNED = 0xFFFFFFFF       # the game's "render class not yet assigned" slot value


def verify(layout, plate, time_format=12):
    sun_panes, moon_panes = len(hud_geometry.SUN), len(hud_geometry.MOON)
    assert sun_panes + moon_panes <= 32, "icon pane storage in hud.s holds 32 shapes"
    icon_panes = sun_panes + moon_panes
    picture_panes = icon_panes + 2
    vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    vm.mem_map(MAIN, 0x4EA0000)
    vm.mem_map(MODULE, 0x27000)
    vm.mem_map(SCRATCH, 0x20000)
    vm.mem_write(MAIN + 4, pack("<I", 0x3C4705C))
    for offset, data in core.parse_ips32(core.mod_patch(REGISTRY, "time")):
        vm.mem_write(MAIN + offset, data)        # hook words and both bridges
    image = time_module.module(REGISTRY, plate, time_format)
    for i in range(3):
        offset, address, size = unpack_from("<3I", image, 0x10 + i * 16)
        vm.mem_write(MODULE + address, image[offset:offset + size])

    resource = SCRATCH + 0x1000
    header = resource + 0xF8
    args = SCRATCH + 0x800
    ui_handle = SCRATCH + 0x700
    screen = SCRATCH + 0x9000
    game_layout = SCRATCH + 0xA000
    runtime = SCRATCH + 0xB000
    panes = SCRATCH + 0xC000
    box_wrapper = SCRATCH + 0xE800
    textbox = SCRATCH + 0xE900
    group = panes + 33 * 0xB0
    pane = group + 3 * 0xB0
    anchor = panes + 3 * 0xB0                 # N_ScaleL_00
    world = SCRATCH + 0xF000
    time = SCRATCH + 0x10000
    time_vtable = SCRATCH + 0x11000
    manager = SCRATCH + 0x300
    source = bytearray(layout)

    def read(addr, fmt):
        from struct import calcsize
        return unpack_from(fmt, vm.mem_read(addr, calcsize(fmt)))

    def pointer(addr, value):
        vm.mem_write(addr, pack("<Q", value))

    def relocated(offset):
        address, = unpack_from("<Q", source, offset)
        pack_into("<Q", source, offset, resource + address)
        return address

    relocated(0x110)  # UIL string pool
    for at in (0x118, 0x138, 0x158, 0x178):
        count, = unpack_from("<I", source, at + 0x18)
        for field in (0, 8):
            table = relocated(at + field)
            for i in range(count):
                relocated(table + i * 8)
        relocated(at + 0x10)
    shader_table = relocated(0x228)
    for i in range(36):
        relocated(shader_table + i * 8)
    old_colors = relocated(0x2C0)
    old_side = relocated(0xF8 + 0x208)
    pack_into("<12I", source, old_side, *range(1, 13))  # distinct values prove the copy
    vm.mem_write(resource, bytes(source))
    pointer(args, header)
    pointer(MAIN + 0x4C7E090, SCRATCH + 0x100)
    pointer(SCRATCH + 0x100, SCRATCH + 0x200)
    pointer(MAIN + 0x4C7E098, SCRATCH + 0x108)
    pointer(SCRATCH + 0x108, SCRATCH + 0x300)
    pointer(screen + 0x28, game_layout)
    vm.mem_write(screen + 0x1A8, b"\x01")
    pointer(game_layout + 0x80, runtime)
    pointer(runtime + 0x100, panes)
    vm.mem_write(runtime + 0x13C, pack("<H", 35 + picture_panes))
    vm.mem_write(anchor + 0x6C, pack("<ff", 2578.0, 1078.0))
    vm.mem_write(group + 0x6C, pack("<ff", 1920.0, 1078.0))
    pointer(pane + 8, box_wrapper)
    pointer(box_wrapper + 8, textbox)
    pointer(MAIN + 0x4E7EAB0, world)
    pointer(world + 0x578, time)
    pointer(time, time_vtable)
    pointer(time_vtable + 0x30, MAIN + 0x1000)
    pointer(time_vtable + 0x38, MAIN + 0x1004)

    logs = []
    notify_lookups = []
    built_headers = []
    shown = []
    pictures = [False] * picture_panes
    icon_updates = []
    in_event = False
    seconds = 0
    phase = 0

    def svc(engine, _event, _user):
        pc = engine.reg_read(UC_ARM64_REG_PC)
        insn, = read(pc - 4, "<I")
        number = (insn >> 5) & 0xFFFF
        addr = engine.reg_read(UC_ARM64_REG_X0)
        if number == 6:
            query = engine.reg_read(UC_ARM64_REG_X2)
            mapping = ((MODULE, 0x1000, 5) if query >= MODULE else
                       (MAIN + 0x3C47000, MODULE - MAIN - 0x3C47000, 0)
                       if query >= MAIN + 0x3C47000 else (MAIN, 0x3C47000, 5))
            start, size, perm = mapping
            engine.mem_write(addr, pack("<QQIII", start, size, 3, 0, perm))
        elif number == 0x27:
            logs.append(bytes(engine.mem_read(addr, engine.reg_read(UC_ARM64_REG_X1))))
        else:
            raise AssertionError(f"Unexpected SVC {number:#x}")
        engine.reg_write(UC_ARM64_REG_X0, 0)

    def call(engine, address, _size, _user):
        first = engine.reg_read(UC_ARM64_REG_X0)
        second = engine.reg_read(UC_ARM64_REG_X1)
        third = engine.reg_read(UC_ARM64_REG_X2)
        match address - MAIN:
            case 0x3C42370:
                engine.mem_write(first, bytes(engine.mem_read(second, third)))
            case 0xE9F190:
                name = bytes(engine.mem_read(first, second))
                assert name in (b"T_Timekeeper_00", b"N_Timekeeper_00") or (
                    name.startswith((b"P_TkIcon_", b"P_TkBase_")) and len(name) == 11)
                engine.reg_write(UC_ARM64_REG_X0, first)
            case 0x43A6F0:
                assert (first, second) == (ui_handle, args)
                built, = read(second, "<Q")
                built_headers.append(built)
                pointer(runtime + 0xF8, built)
            case 0x837240:
                assert first == manager and second & 0xFFFFFFFF == 0x5C7F1C3C
                engine.reg_write(UC_ARM64_REG_X0, screen)
            case 0xBAE240 | 0xBAD700:
                # v1.2 shared notify routine: FindScreen<SaveLoadIcon> / <Location>.
                # Covered by Hyrule HUD Shared/test_notify.py; absent here.
                assert first == manager and (second & 0xFFFFFFFF) in (0x8BF6272F, 0x62FEDC9B)
                notify_lookups.append(address - MAIN)
                engine.reg_write(UC_ARM64_REG_X0, 0)
            case 0xBCC100:
                engine.reg_write(UC_ARM64_REG_X0, int(in_event))
            case 0xA687F0:
                assert first == screen
                engine.reg_write(UC_ARM64_REG_X0, 1)
            case 0x1000:
                engine.reg_write(UC_ARM64_REG_X0, seconds & 0xFFFFFFFF)
            case 0x1004:
                assert first == time
                engine.reg_write(UC_ARM64_REG_X0, phase)
            case 0x439520:
                assert first == pane and third == 0
                text, length, state = read(second, "<QI4xq")
                assert state == -1
                shown.append(bytes(engine.mem_read(text, length)).decode("ascii") if length else "")
            case 0x444E60:
                pass
            case 0x20A3E0:
                assert first == group
                xy = engine.reg_read(UC_ARM64_REG_S0) & 0xFFFFFFFF, engine.reg_read(UC_ARM64_REG_S1) & 0xFFFFFFFF
                engine.mem_write(first + 0x6C, pack("<II", *xy))
            case 0x20AEA0:
                index, remainder = divmod(first - pane, 0xB0)
                assert remainder == 0 and second in (0, 1)
                if index in (-2, -1):
                    index += picture_panes + 1
                assert 1 <= index <= picture_panes
                pictures[index - 1] = bool(second)
                icon_updates.append((index, second))
            case _:
                raise AssertionError(f"Unexpected native call {address - MAIN:#x}")
        engine.reg_write(UC_ARM64_REG_PC, engine.reg_read(UC_ARM64_REG_LR))

    def run(addr, first=0, second=0):
        vm.reg_write(UC_ARM64_REG_X0, first)
        vm.reg_write(UC_ARM64_REG_X1, second)
        vm.reg_write(UC_ARM64_REG_SP, SCRATCH + 0x20000)
        vm.reg_write(UC_ARM64_REG_LR, SCRATCH)
        vm.emu_start(addr, SCRATCH, count=15_000)
        assert vm.reg_read(UC_ARM64_REG_PC) == SCRATCH
        assert vm.reg_read(UC_ARM64_REG_SP) == SCRATCH + 0x20000

    main_writes = set()

    def on_write(engine, _access, address, _size, _value, _user):
        if MAIN <= address < MAIN + 0x4EA0000 and MODULE <= engine.reg_read(UC_ARM64_REG_PC) < MODULE + 0x1000:
            main_writes.add(address)

    vm.hook_add(UC_HOOK_MEM_WRITE, on_write)
    vm.hook_add(UC_HOOK_INTR, svc)
    for offset in (0x3C42370, 0xE9F190, 0x43A6F0, 0x837240, 0xBCC100, 0xA687F0, 0x1000,
                   0x1004, 0x439520, 0x444E60, 0x20A3E0, 0x20AEA0, 0xBAE240, 0xBAD700):
        vm.hook_add(UC_HOOK_CODE, call, begin=MAIN + offset, end=MAIN + offset)
    run(LAYOUT_BRIDGE + MAIN, ui_handle, args)
    assert built_headers == [header]  # fallback before initialization
    run(MAIN + CAVE)                  # UI bridge before initialization: native call only
    assert shown == [] and notify_lookups == []
    assert vm.mem_read(MAIN + SLOT_UI, 16) == bytes(16)
    run(MODULE + 0x20)
    assert b"[timekeeper] probe ready\n" in logs
    published = read(MAIN + SLOT_UI, "<2Q")
    assert all(MODULE <= p < MODULE + 0x1000 for p in published)
    run(LAYOUT_BRIDGE + MAIN, ui_handle, args)
    clone = built_headers[-1]
    assert clone == MODULE + 0x7000
    assert read(args, "<Q") == (header,)
    assert bytes(vm.mem_read(resource, len(source))) == source
    for at, count, added in ((0x20, 33, 2 + picture_panes), (0x40, 12, 1 + picture_panes),
                             (0x60, 10, picture_panes), (0x80, 2, 1)):
        old_tables = read(header + at, "<3Q")
        names, records, hashes, n = read(clone + at, "<3QI")
        assert n == count + added
        for field, (old, new) in enumerate(zip(old_tables, (names, records, hashes), strict=True)):
            if at == 0x20 and field == 1:
                for i in range(count):
                    before, = read(old + i * 8, "<Q")
                    after, = read(new + i * 8, "<Q")
                    if i in (0, 2):
                        assert vm.mem_read(before, 0x34) == vm.mem_read(after, 0x34)
                        assert read(after + 0x34, "<I") == (35 + picture_panes,)
                        assert vm.mem_read(before + 0x38, 12) == vm.mem_read(after + 0x38, 12)
                    else:
                        assert before == after
            else:
                assert vm.mem_read(old, count * 8) == vm.mem_read(new, count * 8)
        for i in range(added):
            name, = read(names + (count + i) * 8, "<Q")
            assert read(hashes + (count + i) * 8, "<Q") == (name,)
            if at == 0x20:
                order = [-2, icon_panes, icon_panes + 1, -1, *range(icon_panes)]
                index = order[i]
            else:
                index = i if at == 0x60 else i - 1
            if index == -2:
                expected = b"N_Timekeeper_00\0"
            elif index == -1:
                expected = b"T_Timekeeper_00\0"
            elif index < icon_panes:
                expected = f"P_TkIcon_{index:02}\0".encode("ascii")
            else:
                expected = f"P_TkBase_{index - icon_panes:02}\0".encode("ascii")
            assert vm.mem_read(name, len(expected)) == expected
        if at == 0x20:
            group_def, base, edge, clock = read(records + count * 8, "<4Q")
            assert read(group_def + 0x28, "<I") == (2,)
            assert read(group_def + 0x34, "<I") == (35 + picture_panes,)
            assert read(clock + 0x1C, "<2f") == hud_geometry.CLOCK_TEXT[:2]
            assert read(clock + 0x2C, "<2f") == hud_geometry.CLOCK_TEXT[2:4]
            assert read(clock + 0x28, "<I") == (33,)
            icons = read(records + (count + 4) * 8, f"<{icon_panes}Q")
            for i, shape in enumerate((*icons, base, edge)):
                x, y, w, h, rotation = hud_geometry.PICTURES[i]
                got = read(shape + 0x1C, "<2f") + read(shape + 0x2C, "<2f") + read(shape + 0x18, "<f")
                want = unpack_from("<5f", pack("<5f", x, y, w, h, rotation))
                assert got == want, (i, got, want)
                assert read(shape + 0x28, "<I") == (33,)
                flags = 0x02555089 if i < icon_panes else 0x02554899
                assert read(shape + 0x38, "<I4H") == (flags, 13 + i, 65535, 65535, 10 + i)
                end = 38 + i if i < icon_panes else 35 + (i - icon_panes)
                assert read(shape + 0x34, "<I") == (end,)
        if at == 0x40:
            plate_source = plate.read_bytes()
            plate_colors, = unpack_from("<Q", plate_source, 0x2C0)
            for i, native in enumerate((0xC38, 0xCB0)):
                plate_mat, = read(records + (13 + icon_panes + i) * 8, "<Q")
                assert read(plate_mat + 0x14, "<I") == (36 + i,)
                for field in (0x28, 0x2C):
                    want, = unpack_from("<I", plate_source, native + field)
                    got, = read(plate_mat + field, "<I")
                    assert got == PLATE_COLOR_MAP[want]
                    # The substitute PlayerStatus colour matches the plate's own.
                    a = unpack_from("<4f", plate_source, plate_colors + want * 16)
                    b = unpack_from("<4f", source, old_colors + got * 16)
                    assert max(abs(p - q) for p, q in zip(a, b)) < 0.005, (a, b)
        if at == 0x60:
            all_pictures = read(records + count * 8, f"<{added}Q")
            assert len(set(all_pictures)) == added
            for i, picture in enumerate(all_pictures):
                assert read(picture + 0x10, "<I") == (13 + i,)
    shaders, n = read(clone + 0x130, "<QI")
    assert n == 38
    assert vm.mem_read(shaders, 36 * 8) == vm.mem_read(resource + shader_table, 36 * 8)
    for i, shader in enumerate(read(shaders + 36 * 8, "<2Q")):
        texture, = read(shader + 0x98, "<Q")
        assert vm.mem_read(texture, 15) == f"NumBaseSide_{i:02}\0".encode("ascii")
    # The colour table is the layout's own; only the material side table grows.
    assert read(clone + 0x1C8, "<QII") == read(header + 0x1C8, "<QII")
    side, n, step = read(clone + 0x208, "<QII")
    assert (n, step) == (12 + 1 + picture_panes, 4)
    assert MODULE <= side < MODULE + 0x27000
    assert read(side, "<12I") == tuple(range(1, 13))
    assert read(side + 48, f"<{n - 12}I") == (UNASSIGNED,) * (n - 12)
    words = (*range(1, 13), *(UNASSIGNED,) * (n - 12))
    side_log = b"[timekeeper] side TK " + b" ".join(b"%08x" % v for v in words) + b"\n"
    assert logs.count(side_log) == 1                 # logged after the first build only
    run(LAYOUT_BRIDGE + MAIN, ui_handle, args)
    assert built_headers[-1] == clone

    # Stacked above the Rupee counter only while an Always-On Rupee Counter module
    # has published its handler in the registered handshake slot.
    pointer(MAIN + SLOT_RUPEE, MODULE + 0x100000)
    cases = ((0, "12:00 AM", 1), (31_320, "8:42 AM", 0), (43_200, "12:00 PM", 0),
             (54_000, "3:00 PM", 0), (86_399, "11:59 PM", 1), (86_400, "12:00 AM", 1))
    if time_format == 24:
        cases = tuple((v, w24, ph) for (v, _, ph), w24 in
                      zip(cases, ("00:00", "08:42", "12:00", "15:00", "23:59", "00:00")))
    for value, want, phase in cases:
        seconds = value
        before = len(notify_lookups)
        run(MAIN + CAVE)
        assert notify_lookups[before:] == [0xBAE240, 0xBAD700]   # one notify pass per update
        assert shown[-1] == want
        assert read(group + 0x6C, "<ff") == (2578.0, 1078.0)
        assert pictures == [phase == 0] * sun_panes + [phase == 1] * moon_panes + [True, True]
    pointer(MAIN + SLOT_RUPEE, 0)                     # Rupee mod absent: Rupee position
    run(MAIN + CAVE)
    assert read(group + 0x6C, "<ff") == (2578.0, 1078.0 - 110.0)
    pointer(MAIN + SLOT_RUPEE, MODULE + 0x100000)
    run(MAIN + CAVE)
    assert read(group + 0x6C, "<ff") == (2578.0, 1078.0)
    counts = len(shown), len(icon_updates)
    run(MAIN + CAVE)
    assert (len(shown), len(icon_updates)) == counts
    midnight = "00:00" if time_format == 24 else "12:00 AM"
    in_event = True
    run(MAIN + CAVE)
    assert shown[-1] == "" and not any(pictures)
    in_event = False
    run(MAIN + CAVE)
    assert shown[-1] == midnight and pictures == [False] * sun_panes + [True] * (moon_panes + 2)
    phase = 2
    run(MAIN + CAVE)
    assert shown[-1] == midnight and pictures == [False] * icon_panes + [True, True]

    assert len([line for line in logs if b"side TK" in line]) == 1
    # The module writes into main only at its two registered slots.
    assert main_writes <= {MAIN + SLOT_UI, MAIN + SLOT_UI + 8}, [hex(w - MAIN) for w in main_writes]


class TimeTests(unittest.TestCase):
    def test_12_hour(self):
        verify(LAYOUT.read_bytes(), PLATE_LAYOUT, 12)

    def test_24_hour(self):
        verify(LAYOUT.read_bytes(), PLATE_LAYOUT, 24)

    def test_formats_share_code(self):
        a = core.assemble(time_module.source(REGISTRY, 12))
        b = core.assemble(time_module.source(REGISTRY, 24))
        self.assertLess(max(len(a), len(b)), 0x1000)


if __name__ == "__main__":
    unittest.main()
