"""Emulation of the shared notification routine in both builds.

NOTIFY_MODULE = 1 (HUD of Time: x19 = main base) and NOTIFY_MODULE = 2 (Always-On
Rupee Counter: mcall through the module's data page) must write identical pane
values, be idempotent (two mods running it in one frame cannot drift), follow the
Edge-to-Edge shift for every Ultrawide variant, and leave untouched cases native.
"""

import sys
import unittest
from struct import pack, unpack_from

from harness import BASE, RAM, REGISTRY, ROOT, STACK, A, Machine, bits, core, f32, slot

sys.path.insert(0, str(ROOT / "src" / "shared"))
import notify_geometry as G  # noqa: E402

CODE = 0x7200000000
HEAP = RAM + 0x20000
MGR = 0x1234
F_SAVE_SCREEN, F_LOC_SCREEN, F_FIND_PANE, F_SET_T = 0xBAE240, 0xBAD700, 0x43E1E0, 0x20A3E0


def assemble(mode):
    macros = (ROOT / "src" / "common" / "module.s").read_text(encoding="utf-8").split("    ret\n")[0]
    source = "\n".join([".equ DATA_PAGE, 0x2000", f".equ NOTIFY_MODULE, {mode}",
                        core.equates(REGISTRY, "rupee"), G.equates(), macros,
                        (ROOT / "src" / "shared" / "notify_relocate.s").read_text(encoding="utf-8")])
    return core.assemble(source)


CODE_BYTES = {mode: assemble(mode) for mode in (1, 2)}


class Game:
    """Fake screens and panes. Pane object: +0x60 scale, +0x6C translate."""

    def __init__(self, mode, save=None, location=False, shift=0.0, root=(0.0, 0.0, 1.0),
                 text_width=949.5):
        self.mode = mode
        m = self.m = Machine()
        m.write(CODE, CODE_BYTES[mode])
        m.q(CODE + 0x2100, BASE)                         # module data: main base
        m.u32(slot("edge_shift"), bits(shift))
        for offset, handler in ((F_SAVE_SCREEN, self.n_save), (F_LOC_SCREEN, self.n_loc),
                                (F_FIND_PANE, self.n_find), (F_SET_T, self.n_set)):
            m.native(offset, handler)
        self.panes, self.screens, self.calls = {}, {}, []
        cursor = HEAP + 0x100
        if save is not None:
            self.screens["save"] = cursor
            layout = cursor + 0x40
            m.q(cursor + 0x28, layout)
            cursor += 0x100
            self.panes[(layout, "N_InOut_00")] = self.pane(cursor, save, -938.0); cursor += 0x100
            self.panes[(layout, "RootPane")] = self.pane(cursor, root[0], root[1], root[2]); cursor += 0x100
        if location:
            self.screens["loc"] = cursor
            layout = cursor + 0x40
            m.q(cursor + 0x28, layout)
            cursor += 0x100
            self.panes[(layout, "N_SmallDisplay_00")] = self.pane(cursor, -1720.0, -760.0); cursor += 0x100
            if text_width is not None:                   # screen+0x2D8 = T_Small_00 pane
                m.q(self.screens["loc"] + 0x2D8, cursor)
                m.write(cursor + 0x8C, pack("<f", text_width))
                cursor += 0x100

    def pane(self, at, x, y, scale=1.0):
        self.m.write(at + 0x60, pack("<ff", scale, scale))
        self.m.write(at + 0x6C, pack("<ff", x, y))
        return at

    def read(self, at):
        sx, sy = unpack_from("<ff", self.m.read(at + 0x60, 8))
        x, y = unpack_from("<ff", self.m.read(at + 0x6C, 8))
        return x, y, sx, sy

    def check(self, m):
        if self.mode == 1:
            assert m.reg(19) == BASE, "x19 build lost x19"

    def n_save(self, m):
        self.check(m)
        assert (m.reg(0), m.reg(1)) == (MGR, 0x8BF6272F)
        return self.screens.get("save", 0)

    def n_loc(self, m):
        self.check(m)
        assert (m.reg(0), m.reg(1)) == (MGR, 0x62FEDC9B)
        return self.screens.get("loc", 0)

    def n_find(self, m):
        name = m.read(m.reg(1), 32).split(bytes(1))[0].decode()
        return self.panes.get((m.reg(0), name), 0)

    def n_set(self, m):
        x0 = m.reg(0)
        new = (f32(m.sreg(0)), f32(m.sreg(1)))
        if unpack_from("<ff", m.read(x0 + 0x6C, 8)) != new:   # the game returns early when equal
            m.write(x0 + 0x6C, pack("<ff", *new))
            self.calls.append((x0, *new))

    def run(self):
        m = self.m
        sentinel = (0x1111, 0x2222, 0x3333, 0x4444)
        for index, value in zip((20, 21, 22, 23), sentinel):
            m.reg(index, value)
        x19 = BASE if self.mode == 1 else 0x5555
        pc = m.call(CODE, count=4000, x0=MGR, x19=x19)
        assert pc != CODE and m.cpu.reg_read(A.UC_ARM64_REG_SP) == STACK
        assert tuple(m.reg(i) for i in (20, 21, 22, 23)) == sentinel, "callee-saved registers"
        assert m.reg(19) == x19
        assert m.main_writes == []
        return self


def save_root(game):
    return game.read(game.panes[(game.screens["save"] + 0x40, "RootPane")])


def small(game):
    return game.read(game.panes[(game.screens["loc"] + 0x40, "N_SmallDisplay_00")])


class NotifyTests(unittest.TestCase):
    def both(self, **kw):
        return [Game(mode, **kw).run() for mode in (1, 2)]

    def test_no_screens_is_a_no_op(self):
        for g in self.both():
            self.assertEqual(g.calls, [])

    def test_save_text_variant_moves_root(self):
        (_, _), (rx, ry) = G.save_target(False)
        for g in self.both(save=-1720.0):
            x, y, sx, sy = save_root(g)
            self.assertAlmostEqual(x, round(rx, 1), places=3)
            self.assertAlmostEqual(y, round(ry, 1), places=3)
            self.assertAlmostEqual(sx, G.SAVE_SCALE, places=5)
            self.assertEqual(sx, sy)

    def test_save_lands_under_plate_and_on_screen_for_every_shift(self):
        for shift in (0.0, 640.0, 660.0, 1920.0):
            for g in self.both(save=-1720.0, shift=shift):
                rx, ry, s, _ = save_root(g)
                inout = (rx + s * -1720.0, ry + s * -938.0)
                top = inout[1] + s * G.SAVE_CONTENT_TOP
                bottom = inout[1] + s * G.SAVE_CONTENT_BOTTOM
                icon = inout[0] + s * G.SAVE_ICON_X
                self.assertAlmostEqual(G.PLATE_BOTTOM - top, G.SAVE_GAP, delta=0.2)
                self.assertGreater(bottom, -1080.0 + 8)
                # under the sun/moon and gem column, which moved out with the left anchor
                self.assertAlmostEqual(icon, G.ICON_CENTRE_X - shift, delta=0.2)
                left = inout[0] + s * G.SAVE_CONTENT_LEFT
                self.assertGreater(left, G.PLATE_LEFT - shift - 1)

    def test_icon_only_variant_untouched(self):
        for g in self.both(save=1740.0):
            self.assertEqual(save_root(g), (0.0, 0.0, 1.0, 1.0))
            self.assertEqual(g.calls, [])

    def test_icon_only_restores_our_offset(self):
        for shift in (0.0, 660.0):
            (_, _), (rx, ry) = G.save_target(False)
            ours = f32(bits(f32(bits(round(rx, 1))) - shift))
            root = (ours, f32(bits(round(ry, 1))), G.SAVE_SCALE)
            for g in self.both(save=1740.0, root=root, shift=shift):
                self.assertEqual(save_root(g), (0.0, 0.0, 1.0, 1.0))

    def test_foreign_root_offset_left_alone(self):
        for g in self.both(save=1740.0, root=(12.0, 34.0, 1.0)):
            self.assertEqual(save_root(g), (12.0, 34.0, 1.0, 1.0))

    def test_location_centred_from_measured_width(self):
        for width in (949.5, 1300.0, 0.0):
            for shift in (0.0, 1920.0):                  # the centre does not move with the edges
                for g in self.both(location=True, text_width=width, shift=shift):
                    x, y, _, _ = small(g)
                    self.assertEqual((x, y), (-width / 2, G.LOC_Y))

    def test_location_without_text_pane_untouched(self):
        for g in self.both(location=True, text_width=None):
            self.assertEqual(small(g)[:2], (-1720.0, -760.0))

    def test_idempotent_and_builds_identical(self):
        a, b = self.both(save=-1720.0, location=True, shift=660.0)
        self.assertEqual(save_root(a), save_root(b))
        self.assertEqual(small(a), small(b))
        for g in (a, b):
            before = (save_root(g), small(g))
            g.calls.clear()
            g.run()   # the second copy in the same frame (both mods installed)
            g.run()
            self.assertEqual(g.calls, [], "re-running changed a pane (drift)")
            self.assertEqual((save_root(g), small(g)), before)


if __name__ == "__main__":
    unittest.main()
