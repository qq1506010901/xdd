#!/usr/bin/env python3
"""Add the reviewed Meteor story testing submenu to the debug menu."""
import argparse
from functools import lru_cache
from hashlib import sha1
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROM = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"
SOURCE = Path(__file__).with_name("debug_menu.c")
INPUT_SHA1 = "9ebd18ee230166b24c730d21dcb06274a0b4f31e"
CODE_BASE = 0x09B03000
DATA_BASE = 0x09B03800
PATCH_END = 0x09B05000
MAIN_MENU = DATA_BASE
SAFE_MENU = 0x09B038A8
STAGE_MENU = 0x09B03900
SCRIPTS = 0x09B03A00
OLD_MAIN_MENU = 0x0851C924
MAIN_MENU_REFERENCE = 0x111D2C
OPEN_SUBMENU = 0x08110309
EXECUTE_SCRIPT = 0x081119D5
STATUS = 0x09B03000
SET_STAGE = 0x09B03200
COMPLETE_CURRENT = 0x09B03500
REPAIR_RECORDER = 0x09B03600

CHARMAP_DATA = """
-=AE
/=BA
1=A2
2=A3
3=A4
4=A5
5=A6
6=A7
…=B0
、=3A
。=37
一=0F0B
下=0DE6
不=01D6
与=0F99
个=0460
中=10A1
为=0D70
于=0F88
人=0B4B
仅=0748
仪=0F17
任=0B4E
位=0D81
何=04F4
使=0BF5
保=0160
修=0E69
免=097A
关=04A0
到=0304
前=0AC9
剧=0797
动=0354
包=015B
发=03A5
取=0B21
变=01A1
可=07D7
合=04F5
同=0D14
后=0522
吗=092A
和=04F3
在=0FE6
复=041E
失=0BE3
始=0C01
存=02C6
完=0D52
定=034D
将=05F4
尚=0BAE
已=0F21
常=0225
并=01BD
度=036D
开=07B8
异=0F3C
当=02EF
录=08ED
态=0CAD
总=1114
恢=0563
情=0B0B
戏=0DDB
成=024B
所=0C9C
持=0258
据=078D
推=0D2E
改=042E
效=0E32
数=0C42
无=0DA4
时=0BED
星=0E52
是=0C0C
有=0F7E
未=0D7A
查=020D
标=01A7
档=02F3
检=05D7
正=1070
步=01D8
段=0373
没=0953
法=03AB
测=0206
消=0E28
游=0F7C
物=0DB5
状=10E3
用=0F71
的=030B
目=09B5
相=0E0D
确=0B37
章=1035
第=0321
结=0733
缺=0B31
背=0170
自=110C
节=072C
行=0E5B
补=01D4
览=0835
记=05B2
试=0C19
请=0B0D
调=033E
象=0E20
败=013B
进=074A
选=0E8A
通=0D10
避=0199
量=0892
阶=0729
需=0E73
，=3B
：=3E
？=3D
"""
CHARMAP = {line[0]: int(line[2:], 16) for line in CHARMAP_DATA.splitlines() if line}
PLACEHOLDERS = {"{PAGE}": bytes((0xFB,)), "{STR_VAR_1}": bytes.fromhex("FD 02"), "{STR_VAR_2}": bytes.fromhex("FD 03"), "{STR_VAR_3}": bytes.fromhex("FD 04")}

TEXTS = {
    "main": "星象剧情测试…",
    "status": "剧情状态总览",
    "stage": "合法阶段定位…",
    "complete": "完成当前目标",
    "repair": "修复星象记录仪",
    "status_active_ok": "星象剧情状态：进行中\n章节：{STR_VAR_1}，阶段：{STR_VAR_2}{PAGE}已完成目标：{STR_VAR_3}/16\n记录仪：正常",
    "status_active_missing": "星象剧情状态：进行中\n章节：{STR_VAR_1}，阶段：{STR_VAR_2}{PAGE}已完成目标：{STR_VAR_3}/16\n记录仪：缺失",
    "status_finished_ok": "星象剧情状态：已完结\n已完成目标：{STR_VAR_3}/16{PAGE}记录仪：正常",
    "status_finished_missing": "星象剧情状态：已完结\n已完成目标：{STR_VAR_3}/16{PAGE}记录仪：缺失",
    "status_not_started": "星象剧情尚未开始。\n完成游戏后可进行剧情测试。",
    "status_invalid": "剧情变量异常，未进行改档。\n可使用合法阶段定位恢复。",
    "stage_prompt": "确定定位到所选剧情阶段吗？\n将同步章节、目标和人物状态。",
    "stage_success": "剧情阶段定位完成。\n相关目标与人物状态已同步。",
    "stage_unchanged": "当前已是所选阶段。\n未修改任何剧情数据。",
    "stage_no_clear": "尚未通关游戏。\n为避免异常，未修改剧情数据。",
    "stage_invalid": "无效剧情阶段。\n未修改任何数据。",
    "cancel": "已取消，未修改任何数据。",
    "complete_prompt": "确定完成当前目标吗？\n将自动记录调查并推进剧情。",
    "complete_success": "当前目标已完成。\n剧情已推进到下一合法阶段。",
    "complete_none": "当前没有可完成的目标。\n未修改任何数据。",
    "complete_not_started": "星象剧情尚未开始。\n未修改任何数据。",
    "repair_prompt": "确定修复星象记录仪吗？\n仅在缺失时补发一个。",
    "repair_success": "星象记录仪已补发。\n剧情进度保持不变。",
    "repair_present": "记录仪已存在于背包。\n无需修复，未修改数据。",
    "repair_failed": "记录仪补发失败。\n请检查背包状态，剧情未改变。",
}
STAGE_LABELS = [f"第{chapter}章-目标{step}" for chapter, count in enumerate((2, 2, 2, 3, 3, 4), 1) for step in range(1, count + 1)] + ["完结状态"]
for index, label in enumerate(STAGE_LABELS):
    TEXTS[f"stage_label_{index}"] = label


def encode_text(text):
    encoded = bytearray()
    while text:
        for placeholder, raw in PLACEHOLDERS.items():
            if text.startswith(placeholder):
                encoded += raw
                text = text[len(placeholder):]
                break
        else:
            char, text = text[0], text[1:]
            if char == "\n":
                encoded.append(0xFE)
                continue
            code = CHARMAP[char]
            encoded += code.to_bytes(2, "big") if code > 0xFF else bytes((code,))
    encoded.append(0xFF)
    if len(encoded) > 1 and encoded[-2] == 0xFF:
        raise ValueError("text contains an early terminator")
    return bytes(encoded)


LINKER_SCRIPT = """
ENTRY(MeteorDebug_Status)
SECTIONS
{
    . = 0x09B03000;
    .text.status : { *(.text.status) }
    ASSERT(. <= 0x09B03200, "status code exceeds its section")
    . = 0x09B03200;
    .text.set_stage : { *(.text.set_stage) }
    ASSERT(. <= 0x09B03500, "stage code exceeds its section")
    . = 0x09B03500;
    .text.complete_current : { *(.text.complete_current) }
    ASSERT(. <= 0x09B03600, "completion code exceeds its section")
    . = 0x09B03600;
    .text.repair_recorder : { *(.text.repair_recorder) }
    ASSERT(. <= 0x09B03800, "repair code exceeds its section")
    /DISCARD/ : { *(.comment) *(.ARM.attributes) *(.ARM.exidx) *(.ARM.exidx.*) *(.data*) *(.rodata*) *(.bss*) }
}
sMeteorTargets = 0x09B026A0;
gSpecialVar_Result = 0x020015A2;
gSpecialVar_0x8004 = 0x020015B2;
VarGet = 0x081267E5;
VarSet = 0x08126879;
FlagGet = 0x08126A41;
FlagSet = 0x08126939;
FlagClear = 0x081269E9;
CheckBagHasItem = 0x0816C90D;
AddBagItem = 0x0816D2D1;
MeteorStory_FindCurrentTarget = 0x09B00225;
MeteorStory_CompleteTarget = 0x09B003B9;
MeteorStory_UpdateVisibility = 0x09B002B1;
"""


@lru_cache(maxsize=1)
def build_code():
    clang = shutil.which("clang")
    linker = shutil.which("ld.lld")
    objcopy = shutil.which("llvm-objcopy")
    if not all((clang, linker, objcopy)):
        raise RuntimeError("clang, ld.lld and llvm-objcopy are required")
    with tempfile.TemporaryDirectory(prefix="meteor-debug-") as temp:
        temp = Path(temp)
        obj = temp / "debug_menu.o"
        elf = temp / "debug_menu.elf"
        binary = temp / "debug_menu.bin"
        script = temp / "layout.ld"
        script.write_text(LINKER_SCRIPT)
        subprocess.run([
            clang, "--target=arm-none-eabi", "-mthumb", "-mcpu=arm7tdmi", "-O2",
            "-ffreestanding", "-fno-builtin", "-fshort-enums", "-ffunction-sections",
            "-fdata-sections", "-c", str(SOURCE), "-o", str(obj),
        ], check=True)
        subprocess.run([linker, "-T", str(script), str(obj), "-o", str(elf)], check=True)
        subprocess.run([
            objcopy, "-O", "binary", "--only-section=.text.status", "--only-section=.text.set_stage",
            "--only-section=.text.complete_current", "--only-section=.text.repair_recorder", str(elf), str(binary),
        ], check=True)
        code = binary.read_bytes()
    if len(code) > DATA_BASE - CODE_BASE:
        raise ValueError("compiled code overlaps menu data")
    return code


def assemble(address, operations):
    data = bytearray()
    labels = {}
    pointers = []
    text_refs = []

    def word(value):
        data.extend(struct.pack("<I", value))

    def text_pointer(key):
        text_refs.append((address + len(data), key))
        word(0)

    for operation in operations:
        op = operation[0]
        if op == "label":
            labels[operation[1]] = len(data)
        elif op == "setvar":
            data.append(0x16)
            data.extend(struct.pack("<HH", operation[1], operation[2]))
        elif op == "copyvar":
            data.append(0x19)
            data.extend(struct.pack("<HH", operation[1], operation[2]))
        elif op == "callnative":
            data.append(0x23)
            word(operation[1] | 1)
        elif op == "compare":
            data.append(0x21)
            data.extend(struct.pack("<HH", operation[1], operation[2]))
        elif op == "buffernumber":
            data.append(0x83)
            data.append(operation[1])
            data.extend(struct.pack("<H", operation[2]))
        elif op == "checkitem":
            data.append(0x47)
            data.extend(struct.pack("<HH", operation[1], operation[2]))
        elif op == "message":
            data.append(0x67)
            text_pointer(operation[1])
        elif op == "msgbox":
            data.extend((0x0F, 0))
            text_pointer(operation[1])
            data.extend((0x09, 0x04))
        elif op == "yesno":
            data.extend((0x6E, 20, 8))
        elif op in ("goto", "goto_if"):
            data.append(0x05 if op == "goto" else 0x06)
            if op == "goto_if":
                data.append(operation[1])
            target = operation[-1]
            if isinstance(target, int):
                word(target)
            else:
                pointers.append((len(data), target))
                word(0)
        elif op == "end":
            data.append(0x02)
        else:
            raise ValueError(f"unknown script operation: {op}")

    for position, label in pointers:
        struct.pack_into("<I", data, position, address + labels[label])
    return bytes(data), text_refs


def confirmation(prefix, native, outcomes, cancel):
    operations = [("message", f"{prefix}_prompt"), ("yesno",), ("compare", 0x800D, 0), ("goto_if", 1, cancel), ("callnative", native)]
    for value, text in outcomes:
        operations.extend((("compare", 0x800D, value), ("goto_if", 1, f"result_{value}")))
    operations.extend((("msgbox", f"{prefix}_success"), ("end",)))
    for value, text in outcomes:
        operations.extend((("label", f"result_{value}"), ("msgbox", text), ("end",)))
    return operations


def build_data(rom):
    region = bytearray(b"\xff" * (PATCH_END - DATA_BASE))
    text_refs = []
    scripts = {}
    cursor = SCRIPTS

    def add_script(name, operations):
        nonlocal cursor
        raw, refs = assemble(cursor, operations)
        scripts[name] = cursor
        start = cursor - DATA_BASE
        region[start:start + len(raw)] = raw
        text_refs.extend(refs)
        cursor += len(raw)

    add_script("cancel", [("msgbox", "cancel"), ("end",)])
    add_script("stage_confirm", confirmation("stage", SET_STAGE, [
        (3, "stage_invalid"), (2, "stage_no_clear"), (1, "stage_unchanged"),
    ], scripts["cancel"]))
    add_script("complete", confirmation("complete", COMPLETE_CURRENT, [
        (2, "complete_not_started"), (1, "complete_none"),
    ], scripts["cancel"]))
    add_script("repair", confirmation("repair", REPAIR_RECORDER, [
        (2, "repair_failed"), (1, "repair_present"),
    ], scripts["cancel"]))
    add_script("status", [
        ("callnative", STATUS), ("copyvar", 0x8005, 0x800D),
        ("buffernumber", 0, 0x40F7), ("buffernumber", 1, 0x40F8), ("buffernumber", 2, 0x8005),
        ("checkitem", 753, 1), ("copyvar", 0x8006, 0x800D),
        ("compare", 0x8004, 0), ("goto_if", 1, "not_started"),
        ("compare", 0x8004, 3), ("goto_if", 1, "invalid"),
        ("compare", 0x8004, 2), ("goto_if", 1, "finished"),
        ("compare", 0x8006, 0), ("goto_if", 1, "active_missing"),
        ("msgbox", "status_active_ok"), ("end",),
        ("label", "active_missing"), ("msgbox", "status_active_missing"), ("end",),
        ("label", "finished"), ("compare", 0x8006, 0), ("goto_if", 1, "finished_missing"),
        ("msgbox", "status_finished_ok"), ("end",),
        ("label", "finished_missing"), ("msgbox", "status_finished_missing"), ("end",),
        ("label", "not_started"), ("msgbox", "status_not_started"), ("end",),
        ("label", "invalid"), ("msgbox", "status_invalid"), ("end",),
    ])
    stage_scripts = []
    for index in range(17):
        name = f"stage_{index}"
        add_script(name, [("setvar", 0x8004, index), ("goto", scripts["stage_confirm"])])
        stage_scripts.append(scripts[name])

    text_addresses = {}
    for key, text in TEXTS.items():
        raw = encode_text(text)
        text_addresses[key] = cursor
        start = cursor - DATA_BASE
        region[start:start + len(raw)] = raw
        cursor += len(raw)
    if cursor > PATCH_END:
        raise ValueError("debug menu payload exceeds reserved space")
    for address, key in text_refs:
        struct.pack_into("<I", region, address - DATA_BASE, text_addresses[key])

    def put_entries(address, entries):
        position = address - DATA_BASE
        for index, values in enumerate(entries):
            struct.pack_into("<III", region, position + index * 12, *values)

    original = [struct.unpack_from("<III", rom, OLD_MAIN_MENU - 0x08000000 + i * 12) for i in range(13)]
    new_entry = (text_addresses["main"], OPEN_SUBMENU, SAFE_MENU)
    put_entries(MAIN_MENU, original[:11] + [new_entry] + original[11:])
    put_entries(SAFE_MENU, [
        (text_addresses["status"], EXECUTE_SCRIPT, scripts["status"]),
        (text_addresses["stage"], OPEN_SUBMENU, STAGE_MENU),
        (text_addresses["complete"], EXECUTE_SCRIPT, scripts["complete"]),
        (text_addresses["repair"], EXECUTE_SCRIPT, scripts["repair"]),
        (0, 0, 0),
    ])
    put_entries(STAGE_MENU, [
        (text_addresses[f"stage_label_{index}"], EXECUTE_SCRIPT, stage_scripts[index]) for index in range(17)
    ] + [(0, 0, 0)])
    return bytes(region)


def build_patch(rom):
    code = build_code()
    payload = bytearray(b"\xff" * (PATCH_END - CODE_BASE))
    payload[:len(code)] = code
    data_start = DATA_BASE - CODE_BASE
    payload[data_start:] = build_data(rom)
    return bytes(payload)


def apply_patch(data):
    if len(data) != 0x2000000:
        raise ValueError("input ROM must be 32 MiB")
    payload = build_patch(data)
    start = CODE_BASE - 0x08000000
    end = PATCH_END - 0x08000000
    patched_reference = struct.pack("<I", MAIN_MENU)
    if data[start:end] == payload and data[MAIN_MENU_REFERENCE:MAIN_MENU_REFERENCE + 4] == patched_reference:
        return bytes(data)
    if sha1(data).hexdigest() != INPUT_SHA1:
        raise ValueError("input ROM is not the reviewed Meteor Afterstory version")
    if data[MAIN_MENU_REFERENCE:MAIN_MENU_REFERENCE + 4] != struct.pack("<I", OLD_MAIN_MENU):
        raise ValueError("debug menu reference does not match the reviewed version")
    if data[start:end] != b"\xff" * (end - start):
        raise ValueError("reserved debug menu payload space is occupied")
    patched = bytearray(data)
    patched[start:end] = payload
    patched[MAIN_MENU_REFERENCE:MAIN_MENU_REFERENCE + 4] = patched_reference
    return bytes(patched)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", nargs="?", type=Path, default=DEFAULT_ROM)
    args = parser.parse_args()
    patched = apply_patch(args.rom.read_bytes())
    args.rom.write_bytes(patched)
    print(f"updated {args.rom}")
    print(f"sha1 {sha1(patched).hexdigest()}")


if __name__ == "__main__":
    main()
