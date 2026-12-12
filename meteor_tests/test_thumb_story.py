import struct
import unittest

from meteor_tests.thumb_harness import ROM_PATH, ThumbMachine


CHAPTER = 0x40F7
STEP = 0x40F8
STARTED = 0x264
GAME_CLEAR = 0x864
HIDE_DEOXYS = 0x275
HIDE_STEVEN = 0x276
TARGET_TABLE = 0x1B026A0


def targets():
    data = ROM_PATH.read_bytes()
    return [struct.unpack_from("<HHBBhhHH", data, TARGET_TABLE + 14 * i) for i in range(16)]


def active_machine(chapter=1, step=0):
    machine = ThumbMachine()
    machine.vars.update({CHAPTER: chapter, STEP: step})
    machine.flags.add(STARTED)
    return machine


class StartStoryTests(unittest.TestCase):
    def test_requires_game_clear(self):
        machine = ThumbMachine()
        self.assertEqual(machine.call(0x09B00310), 2)
        self.assertNotIn(STARTED, machine.flags)
        self.assertEqual(machine.bag_calls, [])

    def test_full_bag_leaves_story_unstarted(self):
        machine = ThumbMachine()
        machine.flags.add(GAME_CLEAR)
        machine.bag_result = 0
        self.assertEqual(machine.call(0x09B00310), 3)
        self.assertNotIn(STARTED, machine.flags)
        self.assertEqual(machine.vars[CHAPTER], 0)
        self.assertEqual(machine.bag_calls, [(753, 1)])

    def test_success_initializes_state_and_is_idempotent(self):
        machine = ThumbMachine()
        machine.flags.add(GAME_CLEAR)
        self.assertEqual(machine.call(0x09B00310), 0)
        self.assertIn(STARTED, machine.flags)
        self.assertEqual(machine.vars[CHAPTER], 1)
        self.assertEqual(machine.vars[STEP], 0)
        self.assertEqual(machine.bag_calls, [(753, 1)])
        self.assertEqual(machine.call(0x09B00310), 1)
        self.assertEqual(machine.bag_calls, [(753, 1)])


class StoryProgressionTests(unittest.TestCase):
    def test_all_sixteen_targets_reach_the_ending_in_order(self):
        machine = ThumbMachine()
        machine.flags.add(GAME_CLEAR)
        self.assertEqual(machine.call(0x09B00310), 0)
        expected_counts = {chapter: sum(t[0] == chapter for t in targets()) for chapter in range(1, 7)}
        for index, (chapter, step, _, _, _, _, flag, _) in enumerate(targets()):
            with self.subTest(target=index):
                self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (chapter, step))
                self.assertEqual(machine.call(0x09B00224), index)
                self.assertEqual(machine.call(0x09B00250, index), 3)
                self.assertIn(flag, machine.flags)
                self.assertEqual(machine.call(0x09B00250, index), 2)
                result = machine.call(0x09B003B8, index)
                if step + 1 < expected_counts[chapter]:
                    self.assertEqual(result, 1)
                    self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (chapter, step + 1))
                elif chapter < 6:
                    self.assertEqual(result, 2)
                    self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (chapter + 1, 0))
                else:
                    self.assertEqual(result, 3)
                    self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (7, 0))
                self.assertEqual(machine.call(0x09B003B8, index), 0)
        self.assertEqual(machine.call(0x09B00224), 0xFFFF)
        machine.call(0x09B00618)
        self.assertEqual(machine.result(), 22)

    def test_future_target_cannot_be_investigated_or_completed(self):
        machine = active_machine()
        self.assertEqual(machine.call(0x09B00250, 1), 1)
        self.assertNotIn(0x266, machine.flags)
        self.assertEqual(machine.call(0x09B003B8, 1), 0)
        self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (1, 0))

    def test_completion_requires_discovery(self):
        machine = active_machine()
        self.assertEqual(machine.call(0x09B003B8, 0), 0)
        self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (1, 0))

    def test_invalid_indices_are_rejected(self):
        machine = active_machine()
        for index in (16, 255, 0xFFFF):
            with self.subTest(index=index):
                self.assertEqual(machine.call(0x09B00250, index), 1)
                self.assertEqual(machine.call(0x09B003B8, index), 0)
        self.assertEqual((machine.vars[CHAPTER], machine.vars[STEP]), (1, 0))


class SignalTests(unittest.TestCase):
    def signal(self, machine):
        machine.call(0x09B004D0)
        return machine.result()

    def test_status_codes(self):
        machine = ThumbMachine()
        self.assertEqual(self.signal(machine), 0)
        machine.flags.add(STARTED)
        machine.vars.update({CHAPTER: 7, STEP: 0})
        self.assertEqual(self.signal(machine), 1)
        machine.vars.update({CHAPTER: 1, STEP: 99})
        self.assertEqual(self.signal(machine), 2)
        machine.vars[STEP] = 0
        machine.set_save_location(group=0, number=0, x=0, y=0)
        self.assertEqual(self.signal(machine), 3)
        machine.set_save_location(group=9, number=14, x=2, y=5)
        self.assertEqual(self.signal(machine), 4)

    def test_current_map_produces_all_eight_directions(self):
        cases = [
            ("north", 2, 6, 5),
            ("northeast", 1, 6, 8),
            ("east", 1, 5, 11),
            ("southeast", 1, 4, 14),
            ("south", 2, 4, 17),
            ("southwest", 3, 4, 20),
            ("west", 3, 5, 23),
            ("northwest", 3, 6, 26),
        ]
        for name, x, y, expected in cases:
            with self.subTest(direction=name):
                machine = active_machine()
                machine.set_save_location(group=9, number=14, x=x, y=y)
                self.assertEqual(self.signal(machine), expected)

    def test_distance_boundaries_use_chebyshev_distance(self):
        for distance, expected in ((6, 23), (7, 24), (14, 24), (15, 25)):
            with self.subTest(distance=distance):
                machine = active_machine()
                machine.set_save_location(group=9, number=14, x=2 + distance, y=5)
                self.assertEqual(self.signal(machine), expected)
        machine = active_machine()
        machine.set_save_location(group=9, number=14, x=17, y=10)
        self.assertEqual(self.signal(machine), 28, "northwest/far should use max(abs(dx), abs(dy))")


class TaskAndArchiveTests(unittest.TestCase):
    def test_task_and_hint_track_each_current_target(self):
        machine = ThumbMachine()
        for address in (0x09B005C0, 0x09B0060C):
            machine.call(address)
            self.assertEqual(machine.result(), 0xFFFF)
        machine.flags.add(STARTED)
        machine.vars.update({CHAPTER: 7, STEP: 0})
        for address in (0x09B005C0, 0x09B0060C):
            machine.call(address)
            self.assertEqual(machine.result(), 0xFFFE)
        for index, (chapter, step, *_) in enumerate(targets()):
            with self.subTest(target=index):
                machine.vars.update({CHAPTER: chapter, STEP: step})
                for address in (0x09B005C0, 0x09B0060C):
                    machine.call(address)
                    self.assertEqual(machine.result(), index)

    def test_archive_count_and_selection_share_one_unlock_order(self):
        machine = active_machine(chapter=3)
        machine.flags.update((0x265, 0x267))
        machine.call(0x09B00618)
        self.assertEqual(machine.result(), 4)
        expected = [0, 2, 16, 17]
        for selection, archive_id in enumerate(expected):
            with self.subTest(selection=selection):
                machine.uc.mem_write(machine.VAR_8004, struct.pack("<H", selection))
                machine.call(0x09B00668)
                self.assertEqual(machine.result(), archive_id)
        for selection in (4, 0xFFFF):
            machine.uc.mem_write(machine.VAR_8004, struct.pack("<H", selection))
            machine.call(0x09B00668)
            self.assertEqual(machine.result(), 0xFFFF)


class VisibilityTests(unittest.TestCase):
    def test_story_characters_are_visible_only_in_their_steps(self):
        cases = [
            (False, 0, 0, False, False),
            (True, 1, 0, False, False),
            (True, 2, 1, False, True),
            (True, 6, 3, True, False),
            (True, 7, 0, False, False),
        ]
        for started, chapter, step, deoxys, steven in cases:
            with self.subTest(started=started, chapter=chapter, step=step):
                machine = ThumbMachine()
                if started:
                    machine.flags.add(STARTED)
                machine.vars.update({CHAPTER: chapter, STEP: step})
                machine.call(0x09B002B0)
                self.assertEqual(HIDE_DEOXYS not in machine.flags, deoxys)
                self.assertEqual(HIDE_STEVEN not in machine.flags, steven)


if __name__ == "__main__":
    unittest.main()
