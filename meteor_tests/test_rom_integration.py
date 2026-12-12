import hashlib
import re
import struct
import unittest
from pathlib import Path

from meteor_tools.script_disasm import disassemble
from meteor_tools import apply_review_fixes as review_fixes


ROOT = Path(__file__).resolve().parents[1]
ROM_PATH = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"
BASE_PATH = ROOT / ".uploads" / "b85fce9c-8152-4c34-9c05-f8a06f05442a_PokemonEmerald_Expansion_CN_fixed.gba"
ROM = ROM_PATH.read_bytes()
BASE = BASE_PATH.read_bytes()
ROM_BASE = 0x08000000


def file_offset(address):
    return address - ROM_BASE


def u16(address, data=ROM):
    return struct.unpack_from("<H", data, file_offset(address))[0]


def u32(address, data=ROM):
    return struct.unpack_from("<I", data, file_offset(address))[0]


def objects(pointer, count, data=ROM):
    return [data[file_offset(pointer) + i * 24:file_offset(pointer) + (i + 1) * 24] for i in range(count)]


def object_template(raw):
    return struct.unpack("<BHBhhBBHHHIHH", raw)


def backgrounds(pointer, count, data=ROM):
    result = []
    for i in range(count):
        raw = data[file_offset(pointer) + i * 12:file_offset(pointer) + (i + 1) * 12]
        x, y, elevation, kind, _, _, value = struct.unpack("<hhBBBBI", raw)
        result.append((x, y, elevation, kind, value))
    return result


def events(address, data=ROM):
    offset = file_offset(address)
    counts = struct.unpack_from("<BBBB", data, offset)
    pointers = struct.unpack_from("<IIII", data, offset + 4)
    return {
        "counts": counts,
        "pointers": pointers,
        "objects": objects(pointers[0], counts[0], data) if counts[0] else [],
        "backgrounds": backgrounds(pointers[3], counts[3], data) if counts[3] else [],
    }


TARGETS = [
    (1, 0, 9, 14, 2, 5, 0x265, 0),
    (1, 1, 6, 0, 57, 21, 0x266, 1),
    (2, 0, 6, 5, 6, 4, 0x267, 2),
    (2, 1, 0, 24, 13, 23, 0x268, 3),
    (3, 0, 53, 24, 33, 3, 0x269, 4),
    (3, 1, 12, 24, 14, 6, 0x26A, 5),
    (4, 0, 54, 24, 13, 6, 0x26B, 6),
    (4, 1, 60, 24, 5, 5, 0x26C, 7),
    (4, 2, 64, 24, 5, 3, 0x26D, 8),
    (5, 0, 9, 14, 2, 5, 0x26E, 9),
    (5, 1, 6, 0, 57, 21, 0x26F, 10),
    (5, 2, 7, 0, 31, 32, 0x270, 11),
    (6, 0, 79, 24, 6, 11, 0x271, 12),
    (6, 1, 81, 24, 7, 5, 0x272, 13),
    (6, 2, 84, 24, 7, 5, 0x273, 14),
    (6, 3, 85, 24, 14, 8, 0x274, 15),
]

CLONED_MAPS = [
    # name, map header events field, old events, new events, appended background
    ("space_center", 0xF8A080, 0x08ED94AC, 0x09B0278C, (2, 5, 0, 0, 0x09B00750)),
    ("sootopolis", 0xF88C44, 0x08ECDAC8, 0x09B028D4, (31, 32, 0, 0, 0x09B00A15)),
    ("new_mauville", 0xF8AB54, 0x08EDCCFC, 0x09B0280C, (33, 3, 0, 0, 0x09B008A0)),
    ("ship_deck", 0xF8AB70, 0x08EDCD38, 0x09B0282C, (13, 6, 0, 0, 0x09B0093E)),
    ("underwater_1", 0xF8AC18, 0x08EDCFF4, 0x09B0284C, (5, 5, 0, 0, 0x09B0095F)),
    ("underwater_2", 0xF8AC88, 0x08EDD144, 0x09B0286C, (5, 3, 0, 0, 0x09B00980)),
    ("sky_pillar_1f", 0xF8AE2C, 0x08EDD744, 0x09B028F4, (6, 11, 0, 0, 0x09B00A3E)),
    ("sky_pillar_3f", 0xF8AE64, 0x08EDD794, 0x09B02914, (7, 5, 0, 0, 0x09B00A5F)),
    ("sky_pillar_5f", 0xF8AEB8, 0x08EDD830, 0x09B02934, (7, 5, 0, 0, 0x09B00A80)),
]


class BaselineIsolationTests(unittest.TestCase):
    def test_upload_and_final_hashes_and_size(self):
        self.assertEqual(hashlib.sha1(BASE).hexdigest(), "3d2825bc6677dbd9f611267c4105cdfa9c52c441")
        self.assertEqual(hashlib.sha1(ROM).hexdigest(), "ee04f5ed7b28c83e2c4b361284a18cc8246b6539")
        self.assertEqual(len(BASE), 0x2000000)
        self.assertEqual(len(ROM), 0x2000000)

    def test_no_changes_outside_reviewed_patch_regions(self):
        external = [
            (0x172E8C, 0x172E94),
            (0x291CE4, 0x291D0C),
            (0x2D0DC4, 0x2D0DC8),
            (0x2DBDD8, 0x2DBDDC),
            (0x73A334, 0x73A356),
            (0xD7CB64, 0xD7CB6C),
            (0xECD850, 0xECD854),
            (0xED4C3C, 0xED4C40),
            (0xEDB14C, 0xEDB150),
        ]
        external += [(offset, offset + 4) for _, offset, _, _, _ in CLONED_MAPS]
        external += [(0xF8A588, 0xF8A58C), (0xF8AED4, 0xF8AED8)]
        allowed = external + [(0x1B00000, 0x1B02AC0)]
        allowed += [(start, start + len(after)) for start, _, after, _ in review_fixes.UPGRADE_PATCHES]

        def is_allowed(offset):
            return any(start <= offset < end for start, end in allowed)

        unexpected = [i for i, (old, new) in enumerate(zip(BASE, ROM)) if old != new and not is_allowed(i)]
        self.assertEqual(unexpected, [])

    def test_all_six_level_500_experience_tables_are_unchanged(self):
        def medium_fast(n):
            return n ** 3

        def fast(n):
            return 4 * n ** 3 // 5

        def slow(n):
            return 5 * n ** 3 // 4

        def medium_slow(n):
            return 6 * n ** 3 // 5 - 15 * n ** 2 + 100 * n - 140

        def erratic(n):
            if n <= 50:
                return (100 - n) * n ** 3 // 50
            if n <= 68:
                return (150 - n) * n ** 3 // 100
            if n <= 98:
                return ((1911 - 10 * n) // 3) * n ** 3 // 500
            if n <= 100:
                return (160 - n) * n ** 3 // 100
            return n ** 3 - 400000

        def fluctuating(n):
            if n <= 15:
                return ((n + 1) // 3 + 24) * n ** 3 // 50
            if n <= 36:
                return (n + 14) * n ** 3 // 50
            if n <= 100:
                return (n // 2 + 32) * n ** 3 // 50
            return n ** 3 + 640000

        formulas = [medium_fast, erratic, fluctuating, medium_slow, fast, slow]
        expected = bytearray()
        for formula in formulas:
            values = [0 if n == 0 else 1 if n == 1 else formula(n) for n in range(501)]
            self.assertTrue(all(a <= b for a, b in zip(values[1:], values[2:])))
            expected += b"".join(struct.pack("<I", value) for value in values)
        self.assertEqual(ROM[0x826B00:0x826B00 + len(expected)], expected)
        self.assertEqual(BASE[0x826B00:0x826B00 + len(expected)], expected)


class MapIntegrationTests(unittest.TestCase):
    def test_target_table_matches_all_six_chapters(self):
        actual = [struct.unpack_from("<HHBBhhHH", ROM, 0x1B026A0 + 14 * i) for i in range(16)]
        self.assertEqual(actual, TARGETS)
        self.assertEqual([sum(t[0] == chapter for t in actual) for chapter in range(1, 7)], [2, 2, 2, 3, 3, 4])

    def test_background_event_clones_preserve_originals_and_append_target(self):
        for name, header_offset, old_address, new_address, addition in CLONED_MAPS:
            with self.subTest(map=name):
                self.assertEqual(struct.unpack_from("<I", ROM, header_offset)[0], new_address)
                old = events(old_address, BASE)
                new = events(new_address)
                self.assertEqual(new["objects"], old["objects"])
                self.assertEqual(new["pointers"][1:3], old["pointers"][1:3])
                self.assertEqual(new["backgrounds"][:-1], old["backgrounds"])
                self.assertEqual(new["backgrounds"][-1], addition)
                self.assertEqual(new["counts"][:3], old["counts"][:3])
                self.assertEqual(new["counts"][3], old["counts"][3] + 1)

    def test_meteor_falls_preserves_events_and_adds_steven(self):
        self.assertEqual(struct.unpack_from("<I", ROM, 0xF8A588)[0], 0x09B02A50)
        old = events(0x08EDA724, BASE)
        new = events(0x09B02A50)
        self.assertEqual(new["counts"], (11, 6, 1, 1))
        self.assertEqual(new["pointers"][1:4], old["pointers"][1:4])
        self.assertEqual(new["backgrounds"], old["backgrounds"])
        for index in range(10):
            before = object_template(old["objects"][index])
            after = object_template(new["objects"][index])
            if index == 9:
                self.assertEqual(before[:10], after[:10])
                self.assertEqual(before[11:], after[11:])
                self.assertEqual(after[10], 0x09B00B3D)
            else:
                self.assertEqual(after, before)
        steven = object_template(new["objects"][10])
        self.assertEqual(steven[0], 201)
        self.assertEqual((steven[3], steven[4]), (12, 23))
        self.assertEqual(steven[10], 0x09B00B18)
        self.assertEqual(steven[11], 0x276)

    def test_sky_pillar_top_preserves_events_and_adds_deoxys(self):
        self.assertEqual(struct.unpack_from("<I", ROM, 0xF8AED4)[0], 0x09B02AAC)
        old = events(0x08EDD88C, BASE)
        new = events(0x09B02AAC)
        self.assertEqual(new["counts"], (3, 1, 1, 0))
        self.assertEqual(new["pointers"][1:4], old["pointers"][1:4])
        self.assertEqual(new["objects"][:2], old["objects"])
        deoxys = object_template(new["objects"][2])
        self.assertEqual(deoxys[0], 200)
        self.assertEqual((deoxys[3], deoxys[4]), (14, 8))
        self.assertEqual(deoxys[10], 0x09B00AA1)
        self.assertEqual(deoxys[11], 0x275)

    def test_original_scripts_and_transitions_have_reviewed_wrappers(self):
        expected = {
            0xECD850: 0x09B00B6F,
            0xED4C3C: 0x09B00B24,
            0xEDB14C: 0x09B00B56,
            0x2D0DC4: 0x09B00B9B,
            0x2DBDD8: 0x09B00BA4,
        }
        for offset, pointer in expected.items():
            self.assertEqual(struct.unpack_from("<I", ROM, offset)[0], pointer)


class ScriptIntegrationTests(unittest.TestCase):
    def test_special_table_and_item_hook(self):
        expected_specials = [
            0x09B00451, 0x09B00465, 0x09B00481, 0x09B00495, 0x09B004B9,
            0x09B004D1, 0x09B005C1, 0x09B0060D, 0x09B00619, 0x09B00669,
        ]
        self.assertEqual(list(struct.unpack_from("<10I", ROM, 0x291CE4)), expected_specials)
        self.assertEqual(ROM[0x172E8C:0x172E94], bytes.fromhex("00 4b 18 47 d9 06 b0 09"))
        self.assertEqual(struct.unpack_from("<I", ROM, 0x73A334)[0], 0x08173C69)
        self.assertEqual(struct.unpack_from("<I", ROM, 0x73A338)[0], 0x09B0267B)
        self.assertEqual(struct.unpack_from("<I", ROM, 0x73A340)[0], 0x09B02670)
        self.assertEqual(struct.unpack_from("<II", ROM, 0xD7CB64), (0x09B02634, 4))

    def test_five_guardians_and_deoxys_have_correct_species_and_levels(self):
        battles = [
            (0x09B007F4, 81, 55, (1, 7)),
            (0x09B0086A, 338, 60, (1, 7)),
            (0x09B008BD, 82, 65, (1, 7)),
            (0x09B00908, 101, 68, (1, 7)),
            (0x09B009E7, 337, 72, (1, 7)),
            (0x09B00ABF, 386, 80, (1, 7, 4, 5)),
        ]
        for address, species, level, outcomes in battles:
            with self.subTest(species=species):
                offset = file_offset(address)
                self.assertEqual(ROM[offset], 0xB6)
                self.assertEqual(u16(address + 1), species)
                self.assertEqual(ROM[offset + 3], level)
                cursor = address + 11
                self.assertEqual(ROM[file_offset(cursor)], 0xB7)
                cursor += 1
                self.assertEqual(ROM[file_offset(cursor):file_offset(cursor) + 5], bytes.fromhex("26 0d 80 b4 00"))
                cursor += 5
                complete_targets = set()
                for outcome in outcomes:
                    self.assertEqual(ROM[file_offset(cursor)], 0x21)
                    self.assertEqual(u16(cursor + 1), 0x800D)
                    self.assertEqual(u16(cursor + 3), outcome)
                    cursor += 5
                    self.assertEqual(ROM[file_offset(cursor)], 0x06)
                    self.assertEqual(ROM[file_offset(cursor) + 1], 1)
                    complete_targets.add(u32(cursor + 2))
                    cursor += 6
                self.assertEqual(len(complete_targets), 1)
                self.assertEqual(ROM[file_offset(cursor):file_offset(cursor) + 2], bytes.fromhex("6b 02"))
                complete = complete_targets.pop()
                self.assertEqual(ROM[file_offset(complete):file_offset(complete) + 3], bytes.fromhex("25 62 02"))

    def test_all_referenced_messages_are_inside_payload_and_terminated(self):
        entries = [
            0x09B010AA, 0x09B00B24, 0x09B00B3D, 0x09B00B56, 0x09B00B6F,
            0x09B00B9B, 0x09B00BA4, 0x09B00750, 0x09B008A0, 0x09B0093E,
            0x09B0095F, 0x09B00980, 0x09B00A15, 0x09B00A3E, 0x09B00A5F,
            0x09B00A80, 0x09B00AA1, 0x09B00B18,
        ]
        lines, errors = disassemble(ROM, entries)
        self.assertEqual(errors, [])
        pointers = []
        for line in lines:
            match = re.search(r"loadword\s+0, (0x[0-9A-F]+)", line)
            if match:
                pointers.append(int(match.group(1), 16))
        self.assertEqual(len(pointers), 115)
        self.assertEqual(len(set(pointers)), 115)
        for pointer in pointers:
            self.assertTrue(0x09B00BAD <= pointer < 0x09B02659, hex(pointer))
            self.assertNotEqual(ROM.find(b"\xff", file_offset(pointer), 0x1B02659), -1)


def without_bag_upgrades(data):
    reverted = bytearray(data)
    for start, before, after, _ in review_fixes.UPGRADE_PATCHES:
        if reverted[start:start + len(after)] != after:
            raise AssertionError(f"unexpected upgraded bytes at 0x{start:X}")
        reverted[start:start + len(before)] = before
    return reverted


class ReviewFixToolTests(unittest.TestCase):
    def test_already_fixed_input_is_idempotent(self):
        self.assertEqual(review_fixes.apply_fixes(ROM), ROM)

    def test_reviewed_output_receives_bag_upgrades(self):
        reviewed = without_bag_upgrades(ROM)
        self.assertEqual(hashlib.sha1(reviewed).hexdigest(), review_fixes.REVIEWED_OUTPUT_SHA1)
        self.assertEqual(review_fixes.apply_fixes(bytes(reviewed)), ROM)

    def test_reviewed_pre_fix_input_is_repaired(self):
        pre_fix = without_bag_upgrades(ROM)
        patches = [
            (review_fixes.SIGNAL_MAP_ORDER_OFFSET, review_fixes.SIGNAL_MAP_ORDER_BEFORE, review_fixes.SIGNAL_MAP_ORDER_AFTER),
            (review_fixes.ITEM_TASK_ID_OFFSET, review_fixes.ITEM_TASK_ID_BEFORE, review_fixes.ITEM_TASK_ID_AFTER),
            (review_fixes.MENU_LIST_OFFSET, review_fixes.MENU_LIST_BEFORE, review_fixes.MENU_LIST_AFTER),
        ]
        for start, before, after in patches:
            end = start + len(after)
            self.assertEqual(pre_fix[start:end], after)
            pre_fix[start:end] = before
        self.assertEqual(hashlib.sha1(pre_fix).hexdigest(), review_fixes.REVIEWED_INPUT_SHA1)
        self.assertEqual(review_fixes.apply_fixes(bytes(pre_fix)), ROM)

    def test_locator_only_fixed_input_receives_item_hook_fix(self):
        intermediate = without_bag_upgrades(ROM)
        for start, before, after in (
            (review_fixes.ITEM_TASK_ID_OFFSET, review_fixes.ITEM_TASK_ID_BEFORE, review_fixes.ITEM_TASK_ID_AFTER),
            (review_fixes.MENU_LIST_OFFSET, review_fixes.MENU_LIST_BEFORE, review_fixes.MENU_LIST_AFTER),
        ):
            intermediate[start:start + len(after)] = before
        self.assertEqual(hashlib.sha1(intermediate).hexdigest(), review_fixes.LOCATOR_FIXED_SHA1)
        self.assertEqual(review_fixes.apply_fixes(bytes(intermediate)), ROM)

    def test_item_hook_fixed_input_receives_multichoice_fix(self):
        intermediate = without_bag_upgrades(ROM)
        start = review_fixes.MENU_LIST_OFFSET
        intermediate[start:start + len(review_fixes.MENU_LIST_AFTER)] = review_fixes.MENU_LIST_BEFORE
        self.assertEqual(hashlib.sha1(intermediate).hexdigest(), review_fixes.ITEM_FIXED_SHA1)
        self.assertEqual(review_fixes.apply_fixes(bytes(intermediate)), ROM)


if __name__ == "__main__":
    unittest.main()
