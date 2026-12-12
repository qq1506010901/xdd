import struct
import unittest

from meteor_tests.thumb_harness import ROM_PATH, ThumbMachine


CHECK_BAG_HAS_SPACE = 0x0816CBB8
ADD_BAG_ITEM = 0x0816D2D0
PC_WITHDRAW_ADD_CALL = 0x081B1916
ITEM_MENU_TOSS = 0x08170998
ITEM_MENU_CANCEL = 0x081706D4
REMOVE_CONTEXT_WINDOW = 0x08170510
ASK_TOSS_ITEMS = 0x0816F16C
G_SPECIAL_VAR_ITEM_ID = 0x02006C08
G_TASKS = 0x03006AA8
STAR_RECORDER = 753
GENERIC_KEY_ITEM = 690


def pocket_items(pocket):
    rom = ROM_PATH.read_bytes()
    return [item for item in range(1, 874) if rom[0x731618 + item * 48 + 2] >> 3 == pocket]


def thumb_bl_target(site):
    first, second = struct.unpack_from("<HH", ROM_PATH.read_bytes(), site - 0x08000000)
    offset = ((first & 0x7FF) << 12) | ((second & 0x7FF) << 1)
    if offset & (1 << 22):
        offset -= 1 << 23
    return site + 4 + offset


def real_bag_machine():
    machine = ThumbMachine(allow_engine_code=True)
    machine.initialize_bag()
    return machine


class BagSpaceTests(unittest.TestCase):
    def test_normal_add_still_uses_bag(self):
        machine = real_bag_machine()
        self.assertEqual(machine.call(ADD_BAG_ITEM, 28, 3), 1)
        self.assertEqual(machine.bag_slot(0, 0), (28, 3))
        self.assertEqual(machine.pc_slot(0), (0, 0))

    def test_full_bag_reports_pc_space_and_transfers_without_loss(self):
        machine = real_bag_machine()
        items = pocket_items(0)
        for index, item in enumerate(items[:30]):
            machine.set_bag_slot(0, index, item, 999)
        target = items[30]
        self.assertEqual(machine.call(CHECK_BAG_HAS_SPACE, target, 7), 1)
        self.assertEqual(machine.call(ADD_BAG_ITEM, target, 7), 1)
        self.assertEqual(machine.pc_slot(0), (target, 7))
        for index, item in enumerate(items[:30]):
            self.assertEqual(machine.bag_slot(0, index), (item, 999))

    def test_full_bag_and_pc_fail_atomically(self):
        machine = real_bag_machine()
        items = pocket_items(0)
        for index, item in enumerate(items[:30]):
            machine.set_bag_slot(0, index, item, 999)
        target = items[30]
        for index in range(50):
            machine.uc.mem_write(machine.SAVE + 0x498 + index * 4, struct.pack("<HH", items[0], 999))
        before = bytes(machine.uc.mem_read(machine.SAVE + 0x498, 50 * 4))
        self.assertEqual(machine.call(CHECK_BAG_HAS_SPACE, target, 1), 0)
        self.assertEqual(machine.call(ADD_BAG_ITEM, target, 1), 0)
        self.assertEqual(bytes(machine.uc.mem_read(machine.SAVE + 0x498, 50 * 4)), before)
        for index, item in enumerate(items[:30]):
            self.assertEqual(machine.bag_slot(0, index), (item, 999))

    def test_invalid_item_is_not_sent_to_pc(self):
        machine = real_bag_machine()
        self.assertEqual(machine.call(ADD_BAG_ITEM, 0, 1), 0)
        self.assertEqual(machine.call(CHECK_BAG_HAS_SPACE, 874, 1), 0)
        self.assertEqual(machine.pc_slot(0), (0, 0))

    def test_pyramid_failure_does_not_touch_pc(self):
        machine = real_bag_machine()
        machine.handlers[0x080A1380] = lambda: 1
        machine.handlers[0x0816D174] = lambda: 0
        self.assertEqual(machine.call(ADD_BAG_ITEM, 28, 1), 0)
        self.assertEqual(machine.pc_slot(0), (0, 0))

    def test_pc_withdrawal_does_not_reinsert_into_pc(self):
        self.assertEqual(thumb_bl_target(PC_WITHDRAW_ADD_CALL), ADD_BAG_ITEM)
        machine = real_bag_machine()
        items = pocket_items(0)
        for index, item in enumerate(items[:30]):
            machine.set_bag_slot(0, index, item, 999)
        target = items[30]
        result = machine.call(ADD_BAG_ITEM, target, 1, return_address=PC_WITHDRAW_ADD_CALL + 4)
        self.assertEqual(result, 0)
        self.assertEqual(machine.pc_slot(0), (0, 0))

        machine = real_bag_machine()
        result = machine.call(ADD_BAG_ITEM, target, 1, return_address=PC_WITHDRAW_ADD_CALL + 4)
        self.assertEqual(result, 1)
        self.assertEqual(machine.bag_slot(0, 0), (target, 1))
        self.assertEqual(machine.pc_slot(0), (0, 0))


class KeyItemTossTests(unittest.TestCase):
    def test_key_item_menu_replaces_blank_with_toss(self):
        rom = ROM_PATH.read_bytes()
        self.assertEqual(rom[0x73C0EC:0x73C0F0], bytes.fromhex("00 02 01 04"))

    def toss_machine(self, item):
        machine = ThumbMachine(allow_engine_code=True)
        machine.uc.mem_write(G_SPECIAL_VAR_ITEM_ID, struct.pack("<H", item))
        machine.uc.mem_write(G_TASKS + 12, struct.pack("<H", 1))
        calls = []
        machine.handlers[REMOVE_CONTEXT_WINDOW] = lambda: calls.append("remove") or 0
        machine.handlers[ASK_TOSS_ITEMS] = lambda: calls.append("ask") or 0
        machine.handlers[ITEM_MENU_CANCEL] = lambda: calls.append("cancel") or 0
        return machine, calls

    def test_generic_key_item_can_start_toss_flow(self):
        machine, calls = self.toss_machine(GENERIC_KEY_ITEM)
        machine.call(ITEM_MENU_TOSS, 0)
        self.assertEqual(calls, ["remove", "ask"])

    def test_story_recorder_toss_is_cancelled_to_prevent_softlock(self):
        machine, calls = self.toss_machine(STAR_RECORDER)
        machine.call(ITEM_MENU_TOSS, 0)
        self.assertEqual(calls, ["cancel"])


if __name__ == "__main__":
    unittest.main()
