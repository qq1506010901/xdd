#!/usr/bin/env python3
"""Apply the reviewed fast-leveling patch (experience requirement / 4)."""
from hashlib import sha1
from pathlib import Path
import argparse
import struct


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROM = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"
FIXED_INPUT_SHA1 = "9ebd18ee230166b24c730d21dcb06274a0b4f31e"
FAST_LEVEL_SHA1 = "743b3de5dd6cff82e56513e17ba338bec0e58aa0"
EXP_TABLE_OFFSET = 0x826B00
EXP_TABLE_COUNT = 6
EXP_TABLE_ENTRIES = 501
EXP_DIVISOR = 4
TABLE_SIZE = EXP_TABLE_COUNT * EXP_TABLE_ENTRIES * 4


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


FORMULAS = [medium_fast, erratic, fluctuating, medium_slow, fast, slow]


def build_tables(divisor):
    values = bytearray()
    for formula in FORMULAS:
        raw = [0 if n == 0 else 1 if n == 1 else formula(n) for n in range(EXP_TABLE_ENTRIES)]
        scaled = []
        for level, value in enumerate(raw):
            if level == 0:
                scaled.append(0)
            elif level == 1:
                scaled.append(1)
            else:
                scaled.append(max(value // divisor, scaled[-1] + 1))
        values += b"".join(struct.pack("<I", value) for value in scaled)
    return bytes(values)


ORIGINAL_TABLES = build_tables(1)
FAST_LEVEL_TABLES = build_tables(EXP_DIVISOR)


def apply_boost(data):
    digest = sha1(data).hexdigest()
    start = EXP_TABLE_OFFSET
    end = start + TABLE_SIZE
    current = bytes(data[start:end])
    if digest == FAST_LEVEL_SHA1:
        if current != FAST_LEVEL_TABLES:
            raise ValueError("fast-level tables do not match the reviewed version")
        return bytes(data)
    if digest != FIXED_INPUT_SHA1:
        raise ValueError("input ROM is not the reviewed Meteor Afterstory release")
    if current != ORIGINAL_TABLES:
        raise ValueError("experience tables do not match the reviewed version")
    patched = bytearray(data)
    patched[start:end] = FAST_LEVEL_TABLES
    return bytes(patched)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", nargs="?", type=Path, default=DEFAULT_ROM)
    args = parser.parse_args()
    patched = apply_boost(args.rom.read_bytes())
    args.rom.write_bytes(patched)
    print(f"updated {args.rom}")
    print(f"sha1 {sha1(patched).hexdigest()}")


if __name__ == "__main__":
    main()
