#!/usr/bin/env python3
"""Apply reviewed, minimal fixes to the Meteor Afterstory ROM."""
from hashlib import sha1
from pathlib import Path
import argparse


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROM = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"
REVIEWED_INPUT_SHA1 = "3f8f9d511fa85c1223dea7346ed0878854d82969"
LOCATOR_FIXED_SHA1 = "f143ed2a794c8269387940043dc2bbe79b846592"
ITEM_FIXED_SHA1 = "6b0ce9e3406a8e5a03f5ee142e63c9108a70d010"
REVIEWED_OUTPUT_SHA1 = "3b0961767b2d87a846f39bd8dd186edaf4241187"
SIGNAL_MAP_ORDER_OFFSET = 0x1B00502
SIGNAL_MAP_ORDER_BEFORE = bytes.fromhex("04 23 05 22 cb 56 8a 56")
SIGNAL_MAP_ORDER_AFTER = bytes.fromhex("05 23 04 22 cb 56 8a 56")
ITEM_TASK_ID_OFFSET = 0x172E8C
ITEM_TASK_ID_BEFORE = bytes.fromhex("00 48 00 47 d9 06 b0 09")
ITEM_TASK_ID_AFTER = bytes.fromhex("00 4b 18 47 d9 06 b0 09")
MENU_LIST_OFFSET = 0xD7CB64
MENU_LIST_BEFORE = bytes.fromhex("68 26 b0 09 04 00 00 00")
MENU_LIST_AFTER = bytes.fromhex("34 26 b0 09 04 00 00 00")
# Bag never reports "full": CheckBagHasSpace -> movs r0,#1; bx lr
CHECKBAGHASSPACE_OFFSET = 0x16CBB8
CHECKBAGHASSPACE_BEFORE = bytes.fromhex("70 b5 00 04")
CHECKBAGHASSPACE_AFTER = bytes.fromhex("01 20 70 47")
# Key-items pocket context menu: replace the DUMMY placeholder with TOSS
KEYTOSS_OFFSET = 0x73C0EE
KEYTOSS_BEFORE = bytes([0x12])
KEYTOSS_AFTER = bytes([0x01])

ALL_PATCHES = (
    (SIGNAL_MAP_ORDER_OFFSET, SIGNAL_MAP_ORDER_BEFORE, SIGNAL_MAP_ORDER_AFTER),
    (ITEM_TASK_ID_OFFSET, ITEM_TASK_ID_BEFORE, ITEM_TASK_ID_AFTER),
    (MENU_LIST_OFFSET, MENU_LIST_BEFORE, MENU_LIST_AFTER),
    (CHECKBAGHASSPACE_OFFSET, CHECKBAGHASSPACE_BEFORE, CHECKBAGHASSPACE_AFTER),
    (KEYTOSS_OFFSET, KEYTOSS_BEFORE, KEYTOSS_AFTER),
)


def apply_fixes(data):
    data = bytes(data)
    digest = sha1(data).hexdigest()
    if digest == REVIEWED_OUTPUT_SHA1:
        for offset, _before, after in ALL_PATCHES:
            if data[offset:offset + len(after)] != after:
                raise ValueError("reviewed output is missing an expected patch")
        return data
    if digest not in (REVIEWED_INPUT_SHA1, LOCATOR_FIXED_SHA1, ITEM_FIXED_SHA1):
        raise ValueError("input ROM is not a reviewed Meteor Afterstory version")
    patched = bytearray(data)
    for offset, before, after in ALL_PATCHES:
        current = patched[offset:offset + len(before)]
        if current == after:
            continue
        if current != before:
            raise ValueError("patch site does not match the reviewed before/after bytes")
        patched[offset:offset + len(before)] = after
    result = bytes(patched)
    if sha1(result).hexdigest() != REVIEWED_OUTPUT_SHA1:
        raise ValueError("input ROM is not a reviewed Meteor Afterstory version")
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
