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
DEBUG_MENU_OUTPUT_SHA1 = "3c556b0338c2a67ffdfc8a87e80039df7213f178"
SIGNAL_MAP_ORDER_OFFSET = 0x1B00502
SIGNAL_MAP_ORDER_BEFORE = bytes.fromhex("04 23 05 22 cb 56 8a 56")
SIGNAL_MAP_ORDER_AFTER = bytes.fromhex("05 23 04 22 cb 56 8a 56")
ITEM_TASK_ID_OFFSET = 0x172E8C
ITEM_TASK_ID_BEFORE = bytes.fromhex("00 48 00 47 d9 06 b0 09")
ITEM_TASK_ID_AFTER = bytes.fromhex("00 4b 18 47 d9 06 b0 09")
MENU_LIST_OFFSET = 0xD7CB64
MENU_LIST_BEFORE = bytes.fromhex("68 26 b0 09 04 00 00 00")
MENU_LIST_AFTER = bytes.fromhex("34 26 b0 09 04 00 00 00")


def apply_fixes(data):
    digest = sha1(data).hexdigest()
    signal_start = SIGNAL_MAP_ORDER_OFFSET
    signal_end = signal_start + len(SIGNAL_MAP_ORDER_BEFORE)
    item_start = ITEM_TASK_ID_OFFSET
    item_end = item_start + len(ITEM_TASK_ID_BEFORE)
    menu_start = MENU_LIST_OFFSET
    menu_end = menu_start + len(MENU_LIST_BEFORE)
    if digest in (REVIEWED_OUTPUT_SHA1, DEBUG_MENU_OUTPUT_SHA1):
        if data[signal_start:signal_end] != SIGNAL_MAP_ORDER_AFTER:
            raise ValueError("fixed signal locator instructions do not match the reviewed version")
        if data[item_start:item_end] != ITEM_TASK_ID_AFTER:
            raise ValueError("fixed item hook instructions do not match the reviewed version")
        if data[menu_start:menu_end] != MENU_LIST_AFTER:
            raise ValueError("fixed multichoice list does not match the reviewed version")
        return bytes(data)
    expected_item = ITEM_TASK_ID_BEFORE
    if digest == REVIEWED_INPUT_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_BEFORE
    elif digest == LOCATOR_FIXED_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_AFTER
    elif digest == ITEM_FIXED_SHA1:
        expected_signal = SIGNAL_MAP_ORDER_AFTER
        expected_item = ITEM_TASK_ID_AFTER
    else:
        raise ValueError("input ROM is not a reviewed Meteor Afterstory version")
    patched = bytearray(data)
    if patched[signal_start:signal_end] != expected_signal:
        raise ValueError("signal locator instructions do not match the reviewed version")
    if patched[item_start:item_end] != expected_item:
        raise ValueError("item hook instructions do not match the reviewed version")
    if patched[menu_start:menu_end] != MENU_LIST_BEFORE:
        raise ValueError("multichoice list does not match the reviewed version")
    patched[signal_start:signal_end] = SIGNAL_MAP_ORDER_AFTER
    patched[item_start:item_end] = ITEM_TASK_ID_AFTER
    patched[menu_start:menu_end] = MENU_LIST_AFTER
    return bytes(patched)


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
