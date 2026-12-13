import struct
import unittest

from meteor_tools.apply_debug_menu import TEXTS, encode_text
from meteor_tools.script_disasm import disassemble
from meteor_tests.thumb_harness import ROM_PATH, ThumbMachine


ROM = ROM_PATH.read_bytes()
ROM_BASE = 0x08000000
CHAPTER = 0x40F7
STEP = 0x40F8
STARTED = 0x264
GAME_CLEAR = 0x864
HIDE_DEOXYS = 0x275
HIDE_STEVEN = 0x276
RECORDER = 753
TARGET_FLAGS = list(range(0x265, 0x275))
TARGET_TABLE = 0x1B026A0

STATUS = 0x09B03000
SET_STAGE = 0x09B03200
COMPLETE_CURRENT = 0x09B03500
REPAIR_RECORDER = 0x09B03600
MAIN_MENU = 0x09B03800
SAFE_MENU = 0x09B038A8
STAGE_MENU = 0x09B03900
OLD_MAIN_MENU = 0x51C924
MAIN_MENU_REFERENCE = 0x111D2C
OPEN_SUBMENU = 0x08110309
EXECUTE_SCRIPT = 0x081119D5


def off(address):
    return address - ROM_BASE


def entry(address, data=ROM):
    return struct.unpack_from("<III", data, off(address))


def selection(machine):
    return struct.unpack("<H", machine.uc.mem_read(machine.VAR_8004, 2))[0]


def set_selection(machine, value):
    machine.uc.mem_write(machine.VAR_8004, struct.pack("<H", value))


def targets():
    return [struct.unpack_from("<HHBBhhHH", ROM, TARGET_TABLE + 14 * i) for i in range(16)]


def expected_stage(index):
    if index == 16:
        return 7, 0
    target = targets()[index]
    return target[0], target[1]


def assert_api_implemented(test, address):
    test.assertNotEqual(ROM[off(address):off(address) + 2], b"\xff\xff", f"API 0x{address:08X} is not implemented")
    test.assertNotEqual(ROM[off(address):off(address) + 2], b"\x00\x00", f"API 0x{address:08X} is not implemented")


class DebugMenuLayoutTests(unittest.TestCase):
    def test_chinese_text_uses_high_byte_first_encoding(self):
        self.assertEqual(encode_text("星象记录仪"), bytes.fromhex("0E 52 0E 20 05 B2 08 ED 0F 17 FF"))

    def test_status_messages_fit_two_lines_per_page(self):
        for key in ("status_active_ok", "status_active_missing", "status_finished_ok", "status_finished_missing"):
            with self.subTest(message=key):
                pages = encode_text(TEXTS[key]).split(b"\xfb")
                expected = [2, 2] if key.startswith("status_active") else [2, 1]
                self.assertEqual([page.count(b"\xfe") + 1 for page in pages], expected)

    def test_main_menu_preserves_every_original_entry_and_adds_safe_testing(self):
        original = [entry(0x08000000 + OLD_MAIN_MENU + 12 * i) for i in range(13)]
        relocated = [entry(MAIN_MENU + 12 * i) for i in range(14)]
        self.assertEqual(struct.unpack_from("<I", ROM, MAIN_MENU_REFERENCE)[0], MAIN_MENU)
        self.assertEqual(relocated[:11], original[:11])
        self.assertEqual(relocated[11][1:], (OPEN_SUBMENU, SAFE_MENU))
        self.assertNotEqual(relocated[11][0], 0)
        self.assertEqual(relocated[12:], original[11:])

    def test_safe_menu_has_only_the_four_approved_features(self):
        entries = [entry(SAFE_MENU + 12 * i) for i in range(5)]
        self.assertEqual(entries[-1], (0, 0, 0))
        self.assertEqual([item[1] for item in entries[:-1]], [EXECUTE_SCRIPT, OPEN_SUBMENU, EXECUTE_SCRIPT, EXECUTE_SCRIPT])
        self.assertEqual(entries[1][2], STAGE_MENU)
        for text, _, script in entries[:-1]:
            self.assertTrue(MAIN_MENU <= text < 0x09B05000)
            self.assertIn(0xFF, ROM[off(text):off(text) + 26])
            if script:
                self.assertTrue(MAIN_MENU <= script < 0x09B05000)

    def test_stage_menu_exposes_exactly_sixteen_targets_and_the_ending(self):
        entries = [entry(STAGE_MENU + 12 * i) for i in range(18)]
        self.assertEqual(entries[-1], (0, 0, 0))
        self.assertEqual(len(entries[:-1]), 17)
        confirmations = set()
        for index, (text, action, script) in enumerate(entries[:-1]):
            with self.subTest(stage=index):
                self.assertTrue(MAIN_MENU <= text < 0x09B05000)
                self.assertEqual(action, EXECUTE_SCRIPT)
                self.assertEqual(ROM[off(script):off(script) + 5], bytes((0x16, 0x04, 0x80, index & 0xFF, index >> 8)))
                self.assertEqual(ROM[off(script) + 5], 0x05)
                confirmations.add(struct.unpack_from("<I", ROM, off(script) + 6)[0])
        self.assertEqual(len(confirmations), 1)

    def test_scripts_have_working_disassembly_and_confirmation_gates(self):
        safe = [entry(SAFE_MENU + 12 * i) for i in range(4)]
        stages = [entry(STAGE_MENU + 12 * i) for i in range(17)]
        scripts = [safe[0][2], safe[2][2], safe[3][2]] + [item[2] for item in stages]
        for script in scripts:
            self.assertTrue(MAIN_MENU <= script < 0x09B05000, f"invalid script pointer 0x{script:08X}")
        lines, errors = disassemble(ROM, scripts)
        self.assertEqual(errors, [])
        joined = "\n".join(lines)
        self.assertIn("callnative", joined)
        self.assertIn("buffernumberstring", joined)
        self.assertIn("checkitem", joined)
        for script in (safe[2][2], safe[3][2], struct.unpack_from("<I", ROM, off(stages[0][2]) + 6)[0]):
            lines, errors = disassemble(ROM, [script])
            self.assertEqual(errors, [])
            text = "\n".join(lines)
            self.assertIn("yesnobox", text)
            self.assertIn("callnative", text)
            self.assertLess(text.index("yesnobox"), text.index("callnative"))
        conditional = [line for line in joined.splitlines() if "goto_if" in line]
        self.assertTrue(conditional)
        for line in conditional:
            self.assertRegex(line, r"goto_if\s+EQ,", "all comparisons in these scripts require equality branches")


class DebugStatusTests(unittest.TestCase):
    def setUp(self):
        assert_api_implemented(self, STATUS)
        self.machine = ThumbMachine()

    def test_not_started_has_zero_completed_targets(self):
        self.machine.call(STATUS)
        self.assertEqual(self.machine.result(), 0)
        self.assertEqual(selection(self.machine), 0)
        self.assertEqual(self.machine.write_calls, [])

    def test_active_state_counts_only_completed_target_flags(self):
        self.machine.flags.update((STARTED, 0x265, 0x267, GAME_CLEAR))
        self.machine.vars.update({CHAPTER: 2, STEP: 0})
        self.machine.call(STATUS)
        self.assertEqual(self.machine.result(), 2)
        self.assertEqual(selection(self.machine), 1)
        self.assertEqual(self.machine.write_calls, [])

    def test_finished_and_invalid_states_are_distinguished(self):
        self.machine.flags.add(STARTED)
        self.machine.vars.update({CHAPTER: 7, STEP: 0})
        self.machine.call(STATUS)
        self.assertEqual(selection(self.machine), 2)
        self.machine.vars[CHAPTER] = 99
        self.machine.call(STATUS)
        self.assertEqual(selection(self.machine), 3)
        self.assertEqual(self.machine.write_calls, [])


class DebugStageTests(unittest.TestCase):
    def setUp(self):
        assert_api_implemented(self, SET_STAGE)
        self.machine = ThumbMachine()
        self.machine.flags.add(GAME_CLEAR)

    def locate(self, index):
        set_selection(self.machine, index)
        self.machine.call(SET_STAGE)
        return self.machine.result()

    def test_invalid_stage_and_missing_game_clear_do_not_write_save_state(self):
        self.assertEqual(self.locate(17), 3)
        self.assertEqual(self.machine.write_calls, [])
        self.machine.flags.remove(GAME_CLEAR)
        self.assertEqual(self.locate(0), 2)
        self.assertEqual(self.machine.write_calls, [])

    def test_every_legal_stage_synchronizes_progress_flags_and_visibility(self):
        for index in range(17):
            with self.subTest(stage=index):
                self.machine.vars.update({CHAPTER: 99, STEP: 99})
                self.machine.flags.discard(STARTED)
                self.machine.flags.update(TARGET_FLAGS)
                self.assertEqual(self.locate(index), 0)
                chapter, step = expected_stage(index)
                self.assertEqual((self.machine.vars[CHAPTER], self.machine.vars[STEP]), (chapter, step))
                self.assertIn(STARTED, self.machine.flags)
                self.assertEqual([flag in self.machine.flags for flag in TARGET_FLAGS], [i < index for i in range(16)])
                self.assertEqual((HIDE_DEOXYS not in self.machine.flags), index == 15)
                self.assertEqual((HIDE_STEVEN not in self.machine.flags), index == 3)
                self.assertEqual(self.machine.bag_calls, [])
                before = list(self.machine.write_calls)
                self.assertEqual(self.locate(index), 1)
                self.assertEqual(self.machine.write_calls, before)


class DebugCompleteCurrentTests(unittest.TestCase):
    def setUp(self):
        assert_api_implemented(self, COMPLETE_CURRENT)
        self.machine = ThumbMachine()
        self.machine.flags.add(GAME_CLEAR)

    def test_not_started_invalid_and_finished_states_do_not_write(self):
        self.machine.call(COMPLETE_CURRENT)
        self.assertEqual(self.machine.result(), 2)
        self.assertEqual(self.machine.write_calls, [])
        self.machine.flags.add(STARTED)
        for chapter, step in ((0, 0), (1, 99), (7, 0)):
            with self.subTest(chapter=chapter, step=step):
                self.machine.vars.update({CHAPTER: chapter, STEP: step})
                self.machine.call(COMPLETE_CURRENT)
                self.assertEqual(self.machine.result(), 1)
                self.assertEqual(self.machine.write_calls, [])

    def test_current_objective_is_discovered_completed_and_advanced(self):
        for index, target in enumerate(targets()):
            with self.subTest(target=index):
                set_selection(self.machine, index)
                self.machine.call(SET_STAGE)
                self.machine.write_calls.clear()
                self.machine.call(COMPLETE_CURRENT)
                self.assertEqual(self.machine.result(), 0)
                self.assertIn(target[6], self.machine.flags)
                self.assertEqual((self.machine.vars[CHAPTER], self.machine.vars[STEP]), expected_stage(index + 1))

    def test_already_discovered_objective_can_be_completed(self):
        self.machine.flags.update((STARTED, TARGET_FLAGS[0]))
        self.machine.vars.update({CHAPTER: 1, STEP: 0})
        self.machine.call(COMPLETE_CURRENT)
        self.assertEqual(self.machine.result(), 0)
        self.assertEqual((self.machine.vars[CHAPTER], self.machine.vars[STEP]), (1, 1))


class DebugRepairRecorderTests(unittest.TestCase):
    def setUp(self):
        assert_api_implemented(self, REPAIR_RECORDER)
        self.machine = ThumbMachine()
        self.machine.vars.update({CHAPTER: 3, STEP: 1})
        self.machine.flags.update((STARTED, 0x265))

    def test_missing_recorder_is_added_once_without_touching_story_state(self):
        self.machine.call(REPAIR_RECORDER)
        self.assertEqual(self.machine.result(), 0)
        self.assertEqual(self.machine.bag_quantities[RECORDER], 1)
        self.assertEqual(self.machine.bag_calls, [(RECORDER, 1)])
        before = list(self.machine.write_calls)
        self.machine.call(REPAIR_RECORDER)
        self.assertEqual(self.machine.result(), 1)
        self.assertEqual(self.machine.write_calls, before)
        self.assertEqual(self.machine.vars[CHAPTER], 3)
        self.assertEqual(self.machine.vars[STEP], 1)
        self.assertIn(0x265, self.machine.flags)

    def test_failed_bag_add_does_not_change_story_state(self):
        self.machine.bag_result = 0
        self.machine.call(REPAIR_RECORDER)
        self.assertEqual(self.machine.result(), 2)
        self.assertNotIn(RECORDER, self.machine.bag_quantities)
        self.assertEqual(self.machine.vars[CHAPTER], 3)
        self.assertEqual(self.machine.vars[STEP], 1)
        self.assertIn(0x265, self.machine.flags)


if __name__ == "__main__":
    unittest.main()
