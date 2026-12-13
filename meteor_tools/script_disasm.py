#!/usr/bin/env python3
"""Disassemble the Meteor bytecode scripts directly from the patched ROM."""
from pathlib import Path
import argparse
import struct

ROM_PATH = Path(__file__).resolve().parents[1] / "PokemonEmerald_MeteorAfterstory_CN500.gba"
PAYLOAD_START = 0x09B00000
PAYLOAD_END = 0x09B10000

OPS = {
    0x02: ("end", 1, ""), 0x03: ("return", 1, ""),
    0x04: ("call", 5, "ptr"), 0x05: ("goto", 5, "ptr"),
    0x06: ("goto_if", 6, "condptr"), 0x07: ("call_if", 6, "condptr"),
    0x08: ("gotostd", 2, "u8"), 0x09: ("callstd", 2, "u8"),
    0x0F: ("loadword", 6, "wordptr"), 0x10: ("loadbyte", 2, "u8"),
    0x16: ("setvar", 5, "vars"), 0x17: ("addvar", 5, "vars"),
    0x18: ("subvar", 5, "vars"), 0x19: ("copyvar", 5, "vars"),
    0x1A: ("setorcopyvar", 5, "vars"),
    0x21: ("compare_var_value", 5, "vars"), 0x22: ("compare_var_var", 5, "vars"),
    0x23: ("callnative", 5, "native"),
    0x25: ("special", 3, "special"), 0x26: ("specialvar", 5, "specialvar"),
    0x27: ("waitstate", 1, ""), 0x28: ("delay", 2, "u8"),
    0x29: ("setflag", 3, "u16"), 0x2A: ("clearflag", 3, "u16"),
    0x2B: ("checkflag", 3, "u16"), 0x2F: ("playse", 3, "u16"),
    0x30: ("waitse", 1, ""), 0x31: ("playfanfare", 3, "u16"),
    0x32: ("waitfanfare", 1, ""), 0x47: ("checkitem", 5, "vars"),
    0x4F: ("applymovement", 6, "applymovement"),
    0x51: ("waitmovement", 3, "u16"), 0x53: ("removeobject", 3, "u16"),
    0x5A: ("faceplayer", 1, ""), 0x63: ("setobjectxyperm", 7, "xyperm"),
    0x65: ("setobjectmovementtype", 4, "movementtype"),
    0x66: ("waitmessage", 1, ""), 0x67: ("message", 5, "msg"),
    0x68: ("closemessage", 1, ""), 0x69: ("lockall", 1, ""),
    0x6A: ("lock", 1, ""), 0x6B: ("releaseall", 1, ""),
    0x6C: ("release", 1, ""), 0x6D: ("waitbuttonpress", 1, ""),
    0x6E: ("yesnobox", 3, "xy"), 0x6F: ("multichoice", 5, "menu"),
    0x83: ("buffernumberstring", 4, "buffernumber"),
    0x97: ("fadescreen", 2, "u8"), 0xA1: ("playmoncry", 5, "cry"),
    0xB6: ("setwildbattle", 11, "wild"), 0xB7: ("dowildbattle", 1, ""),
    0xC5: ("waitmoncry", 1, ""), 0xDB: ("messageinstant", 5, "msg"),
}

SPECIALS = {
    0xB4: "GetBattleOutcome",
    608: "MeteorStory_StartStoryScript",
    609: "MeteorStory_InvestigateScript",
    610: "MeteorStory_CompleteCurrentTargetScript",
    611: "MeteorStory_IsCurrentTargetScript",
    612: "MeteorStory_UpdateVisibilityScript",
    613: "MeteorRecorder_BufferSignalScript",
    614: "MeteorRecorder_BufferTaskScript",
    615: "MeteorRecorder_BufferHintScript",
    616: "MeteorRecorder_GetArchiveCountScript",
    617: "MeteorRecorder_BufferArchiveScript",
}
VARS = {0x40F7: "VAR_METEOR_CHAPTER", 0x40F8: "VAR_METEOR_STEP", 0x8000: "VAR_0x8000",
        0x8004: "VAR_0x8004", 0x8005: "VAR_0x8005", 0x800D: "VAR_RESULT"}
CONDS = {0: "LT", 1: "EQ", 2: "GT", 3: "LE", 4: "GE", 5: "NE"}


def u16(data, off):
    return struct.unpack_from("<H", data, off)[0]


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def addr_to_off(addr):
    if 0x08000000 <= addr < 0x0A000000:
        return addr - 0x08000000
    raise ValueError(f"not a ROM address: {addr:08X}")


def fmt_var(value):
    return VARS.get(value, f"0x{value:04X}")


def decode(data, off, op, size, kind):
    if kind == "ptr":
        return f"0x{u32(data, off + 1):08X}"
    if kind == "condptr":
        return f"{CONDS.get(data[off + 1], str(data[off + 1]))}, 0x{u32(data, off + 2):08X}"
    if kind == "wordptr":
        return f"{data[off + 1]}, 0x{u32(data, off + 2):08X}"
    if kind == "native":
        return f"0x{u32(data, off + 1):08X}"
    if kind == "buffernumber":
        return f"{data[off + 1]}, {fmt_var(u16(data, off + 2))}"
    if kind == "vars":
        return f"{fmt_var(u16(data, off + 1))}, {fmt_var(u16(data, off + 3))}"
    if kind == "special":
        value = u16(data, off + 1)
        return f"0x{value:X}<{SPECIALS.get(value, 'unknown')}>"
    if kind == "specialvar":
        value = u16(data, off + 3)
        return f"{fmt_var(u16(data, off + 1))}, 0x{value:X}<{SPECIALS.get(value, 'unknown')}>"
    if kind == "u16":
        return f"0x{u16(data, off + 1):04X}"
    if kind == "u8":
        return str(data[off + 1])
    if kind == "msg":
        return f"0x{u32(data, off + 1):08X}"
    if kind == "menu":
        return ", ".join(str(x) for x in data[off + 1:off + size])
    if kind == "cry":
        return f"species={u16(data, off + 1)}, mode={u16(data, off + 3)}"
    if kind == "xy":
        return f"{data[off + 1]}, {data[off + 2]}"
    if kind == "xyperm":
        return f"id={u16(data, off + 1)}, x={u16(data, off + 3)}, y={u16(data, off + 5)}"
    if kind == "movementtype":
        return f"id={u16(data, off + 1)}, type={data[off + 3]}"
    if kind == "applymovement":
        return f"id={u16(data, off + 1)}, movements=0x{u32(data, off + 3):08X}"
    if kind == "wild":
        return f"species={u16(data, off + 1)}, level={data[off + 3]}, item={u16(data, off + 4)}"
    return " ".join(f"{x:02X}" for x in data[off + 1:off + size])


def disassemble(data, entries):
    todo = [addr_to_off(x) for x in entries]
    seen = set()
    lines = []
    errors = []
    while todo:
        start = todo.pop()
        off = start
        while PAYLOAD_START <= off + 0x08000000 < PAYLOAD_END:
            if off in seen:
                break
            seen.add(off)
            address = off + 0x08000000
            op = data[off]
            if op not in OPS:
                errors.append(f"{address:08X}: unknown opcode 0x{op:02X}")
                break
            name, size, kind = OPS[op]
            raw = data[off:off + size]
            if len(raw) != size:
                errors.append(f"{address:08X}: truncated {name}")
                break
            args = decode(data, off, op, size, kind)
            lines.append((address, f"{address:08X}: {raw.hex():<24} {name:<22} {args}"))
            target = None
            if kind == "ptr":
                target = u32(data, off + 1)
            elif kind == "condptr":
                target = u32(data, off + 2)
            if target is not None and PAYLOAD_START <= target < PAYLOAD_END:
                todo.append(addr_to_off(target))
            off += size
            if op in (0x02, 0x03, 0x05, 0x08):
                break
    lines.sort()
    return [line for _, line in lines], errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("entries", nargs="*", help="ROM addresses, e.g. 09B028D4")
    parser.add_argument("--rom", type=Path, default=ROM_PATH)
    args = parser.parse_args()
    defaults = [
        0x09B010AA,
        0x09B00B24, 0x09B00B3D, 0x09B00B56, 0x09B00B6F, 0x09B00B9B, 0x09B00BA4,
        0x09B00750, 0x09B008A0, 0x09B0093E, 0x09B0095F, 0x09B00980,
        0x09B00A15, 0x09B00A3E, 0x09B00A5F, 0x09B00A80, 0x09B00AA1, 0x09B00B18,
    ]
    entries = [int(x, 16) for x in args.entries] if args.entries else defaults
    lines, errors = disassemble(args.rom.read_bytes(), entries)
    print("\n".join(lines))
    if errors:
        print("\nERRORS:\n" + "\n".join(errors))
        raise SystemExit(1)
    print(f"\nDecoded {len(lines)} instructions without unknown opcodes.")


if __name__ == "__main__":
    main()
