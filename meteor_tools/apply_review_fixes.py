#!/usr/bin/env python3
"""Apply reviewed, minimal fixes to the Meteor Afterstory ROM."""
from hashlib import sha1
from pathlib import Path
import argparse


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROM = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"
REVIEWED_INPUT_SHA1 = "5c9196c8591397ac48c42e444d4e593c05b99cab"
LOCATOR_FIXED_SHA1 = "15b4b10d53063d41bdb9fbe67c2c459392a5280b"
ITEM_FIXED_SHA1 = "dbd6c058c1cede2c93614954acebd214e5c48636"
REVIEWED_OUTPUT_SHA1 = "9ebd18ee230166b24c730d21dcb06274a0b4f31e"
UPGRADED_OUTPUT_SHA1 = "ee04f5ed7b28c83e2c4b361284a18cc8246b6539"
SIGNAL_MAP_ORDER_OFFSET = 0x1B00502
SIGNAL_MAP_ORDER_BEFORE = bytes.fromhex("04 23 05 22 cb 56 8a 56")
SIGNAL_MAP_ORDER_AFTER = bytes.fromhex("05 23 04 22 cb 56 8a 56")
ITEM_TASK_ID_OFFSET = 0x172E8C
ITEM_TASK_ID_BEFORE = bytes.fromhex("00 48 00 47 d9 06 b0 09")
ITEM_TASK_ID_AFTER = bytes.fromhex("00 4b 18 47 d9 06 b0 09")
MENU_LIST_OFFSET = 0xD7CB64
MENU_LIST_BEFORE = bytes.fromhex("68 26 b0 09 04 00 00 00")
MENU_LIST_AFTER = bytes.fromhex("34 26 b0 09 04 00 00 00")
CHECK_BAG_HOOK_OFFSET = 0x16CBB8
ADD_BAG_HOOK_OFFSET = 0x16D2D0
KEY_ITEM_MENU_OFFSET = 0x73C0EC
ITEM_TOSS_HOOK_OFFSET = 0x170998
BAG_PAYLOAD_OFFSET = 0x1B02AC0
BAG_PAYLOAD = bytes.fromhex(
    "70 b5 04 00 0d 00 1c 4b 9c 42 30 d8 22 00 53 00 9b 18 1b 01 19 4a 9b 18"
    "9b 78 27 2b 27 d8 00 f0 37 f8 00 28 24 d1 00 f0 7f f8 00 28 1f d1 14 48"
    "00 f0 7c f8 01 28 1a d0 12 49 09 68 12 4a 89 18 32 22 00 26 0b 88 00 2b"
    "08 d0 a3 42 08 d1 4b 88 0e 48 83 42 04 d2 c3 1a f6 18 01 e0 0b 4b f6 18"
    "04 31 01 3a ee d1 ae 42 01 d3 01 20 00 e0 00 20 70 bc 02 bc 08 47 00 00"
    "69 03 00 00 18 16 73 08 0f 03 00 00 4c 50 00 03 98 04 00 00 e7 03 00 00"
    "70 b5 00 04 02 4b 04 0c 09 04 22 00 01 48 00 47 69 03 00 00 c5 cb 16 08"
    "70 b5 04 00 0d 00 00 f0 3f f8 04 00 00 28 16 d0 29 00 00 f0 3b f8 00 28"
    "12 d1 03 9a 0a 4b 9a 42 0d d0 00 f0 2d f8 00 28 09 d1 08 48 00 f0 2a f8"
    "01 28 04 d0 20 00 29 00 00 f0 2a f8 00 e0 00 20 70 bc 02 bc 08 47 00 00"
    "1b 19 1b 08 0f 03 00 00 03 4b 1b 88 03 4a 93 42 08 d1 03 4b 18 47 00 00"
    "08 6c 00 02 f1 02 00 00 d5 06 17 08 f0 b5 00 06 07 0e 84 0d e4 19 e4 00"
    "00 4b 18 47 a5 09 17 08 04 4b 18 47 04 4b 18 47 04 4b 18 47 04 4b 18 47"
    "04 4b 18 47 81 13 0a 08 41 6a 12 08 99 c3 16 08 11 2c b0 09 81 cd 16 08"
    "70 b5 00 04 09 04 81 b0 00 0c 76 46 00 4b 18 47 dd d2 16 08"
)
UPGRADE_PATCHES = (
    (CHECK_BAG_HOOK_OFFSET, bytes.fromhex("70 b5 00 04 2b 4b 04 0c 09 04 22 00"), bytes.fromhex("01 4b 18 47 c0 46 c0 46 c1 2a b0 09"), "bag space hook"),
    (ADD_BAG_HOOK_OFFSET, bytes.fromhex("70 b5 00 04 09 04 81 b0 00 0c 76 46"), bytes.fromhex("01 4b 18 47 c0 46 c0 46 69 2b b0 09"), "bag add hook"),
    (KEY_ITEM_MENU_OFFSET, bytes.fromhex("00 02 12 04"), bytes.fromhex("00 02 01 04"), "key-item menu"),
    (ITEM_TOSS_HOOK_OFFSET, bytes.fromhex("f0 b5 00 06 07 0e 84 0d e4 19 e4 00"), bytes.fromhex("01 4b 18 47 c0 46 c0 46 b9 2b b0 09"), "toss guard hook"),
    (BAG_PAYLOAD_OFFSET, b"\xff" * len(BAG_PAYLOAD), BAG_PAYLOAD, "bag upgrade payload"),
)


def apply_fixes(data):
    digest = sha1(data).hexdigest()
    reviewed_patches = (
        (SIGNAL_MAP_ORDER_OFFSET, SIGNAL_MAP_ORDER_BEFORE, SIGNAL_MAP_ORDER_AFTER, "signal locator instructions"),
        (ITEM_TASK_ID_OFFSET, ITEM_TASK_ID_BEFORE, ITEM_TASK_ID_AFTER, "item hook instructions"),
        (MENU_LIST_OFFSET, MENU_LIST_BEFORE, MENU_LIST_AFTER, "multichoice list"),
    )
    if digest == UPGRADED_OUTPUT_SHA1:
        for start, _, after, label in reviewed_patches + UPGRADE_PATCHES:
            if data[start:start + len(after)] != after:
                raise ValueError(f"fixed {label} do not match the reviewed version")
        return bytes(data)
    expected_item = ITEM_TASK_ID_BEFORE
    if digest == REVIEWED_INPUT_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_BEFORE
    elif digest == LOCATOR_FIXED_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_AFTER
    elif digest == ITEM_FIXED_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_AFTER
        expected_item = ITEM_TASK_ID_AFTER
    elif digest == REVIEWED_OUTPUT_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_AFTER
        expected_item = ITEM_TASK_ID_AFTER
    else:
        raise ValueError("input ROM is not a reviewed Meteor Afterstory version")
    expected_menu = MENU_LIST_BEFORE if digest != REVIEWED_OUTPUT_SHA1 else MENU_LIST_AFTER
    expected_reviewed = (
        (SIGNAL_MAP_ORDER_OFFSET, expected_signal, SIGNAL_MAP_ORDER_AFTER, "signal locator instructions"),
        (ITEM_TASK_ID_OFFSET, expected_item, ITEM_TASK_ID_AFTER, "item hook instructions"),
        (MENU_LIST_OFFSET, expected_menu, MENU_LIST_AFTER, "multichoice list"),
    )
    patched = bytearray(data)
    for start, before, after, label in expected_reviewed + UPGRADE_PATCHES:
        if patched[start:start + len(before)] != before:
            raise ValueError(f"{label} do not match the reviewed version")
        patched[start:start + len(after)] = after
    result = bytes(patched)
    if sha1(result).hexdigest() != UPGRADED_OUTPUT_SHA1:
        raise ValueError("patched ROM failed its output integrity check")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", nargs="?", type=Path, default=DEFAULT_ROM)
    args = parser.parse_args()
    patched = apply_fixes(args.rom.read_bytes())
    args.rom.write_bytes(patched)
    print(f"updated {args.rom}")
    print(f"sha1 {sha1(patched).hexdigest()}")


if __name__ == "__main__":
    main()
