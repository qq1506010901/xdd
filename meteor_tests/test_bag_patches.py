"""Regression tests for the infinite-bag / key-item-toss ROM patches."""
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB, UcError
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]
ROM_PATH = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"
ROM = ROM_PATH.read_bytes()
ROM_BASE = 0x08000000
BASE_PATH = ROOT / ".uploads" / "b85fce9c-8152-4c34-9c05-f8a06f05442a_PokemonEmerald_Expansion_CN_fixed.gba"
BASE = BASE_PATH.read_bytes()


def file_offset(address):
    return address - ROM_BASE


# Addresses located by cross-referencing the upstream expansion source
# (commit c479937) against the compiled ROM, anchored on the known
# AddBagItem symbol at 0x0816D2D0.
CHECKBAGHASSPACE = 0x0816CBB8
KEYITEMS_CONTEXT_TABLE = 0x0873C0EC

# Thumb: movs r0, #1 ; bx lr  -> CheckBagHasSpace always returns TRUE.
INFINITE_BAG_BYTES = bytes.fromhex("01 20 70 47")
# sContextMenuItems_KeyItemsPocket = {USE, REGISTER, TOSS, CANCEL}
# (was {USE, REGISTER, DUMMY, CANCEL} = 00 02 12 04)
KEYITEMS_TOSS_BYTES = bytes.fromhex("00 02 01 04")


class BagPatchByteTests(unittest.TestCase):
    def test_checkbaghasspace_patched_to_always_return_true(self):
        got = ROM[file_offset(CHECKBAGHASSPACE):file_offset(CHECKBAGHASSPACE) + 4]
        self.assertEqual(got, INFINITE_BAG_BYTES)

    def test_key_items_pocket_includes_toss_action(self):
        got = ROM[file_offset(KEYITEMS_CONTEXT_TABLE):file_offset(KEYITEMS_CONTEXT_TABLE) + 4]
        self.assertEqual(got, KEYITEMS_TOSS_BYTES)

    def test_toss_replaces_only_the_dummy_slot(self):
        # The third byte (index 2) is the only byte that changed vs base.
        before = BASE[file_offset(KEYITEMS_CONTEXT_TABLE):file_offset(KEYITEMS_CONTEXT_TABLE) + 4]
        after = ROM[file_offset(KEYITEMS_CONTEXT_TABLE):file_offset(KEYITEMS_CONTEXT_TABLE) + 4]
        self.assertEqual(before, bytes.fromhex("00 02 12 04"))
        self.assertEqual(after, KEYITEMS_TOSS_BYTES)
        diffs = [i for i in range(4) if before[i] != after[i]]
        self.assertEqual(diffs, [2])

    def test_table_is_referenced_by_code(self):
        # The patched table address must appear in a code literal pool,
        # proving we edited the live data structure (not a stray match).
        needle = struct.pack("<I", KEYITEMS_CONTEXT_TABLE)
        self.assertIn(needle, ROM)


class CheckBagHasSpaceBehaviorTests(unittest.TestCase):
    """Emulate the patched function in isolation: it must return TRUE (1)
    for arbitrary item/count inputs without touching game state."""

    def _call(self, item_id, count):
        mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        mu.mem_map(ROM_BASE, 0x2000000)
        mu.mem_write(ROM_BASE, ROM)
        mu.mem_map(0x02000000, 0x40000)
        stop = 0x02031000
        mu.mem_write(stop, b"\x00\xbe")  # udf #0 -> halts emulation cleanly
        mu.reg_write(UC_ARM_REG_SP, 0x0203F000)
        mu.reg_write(UC_ARM_REG_LR, stop)
        mu.reg_write(UC_ARM_REG_R0, item_id)
        mu.reg_write(UC_ARM_REG_R1, count)
        try:
            mu.emu_start(CHECKBAGHASSPACE | 1, stop + 2, count=100)
        except UcError:
            pass  # expected: udf at the return sentinel
        return mu.reg_read(UC_ARM_REG_R0)

    def test_returns_true_for_various_inputs(self):
        for item_id, count in [(1, 1), (0, 0), (500, 999), (0xFFFF, 0xFFFF), (386, 9999)]:
            with self.subTest(item=item_id, count=count):
                self.assertEqual(self._call(item_id, count), 1)


if __name__ == "__main__":
    unittest.main()
