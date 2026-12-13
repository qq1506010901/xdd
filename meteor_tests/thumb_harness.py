from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB, UC_PROT_ALL
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)


ROM_PATH = Path(__file__).resolve().parents[1] / "PokemonEmerald_MeteorAfterstory_CN500.gba"


class ThumbMachine:
    ROM_BASE = 0x08000000
    SAVE = 0x02010000
    RETURN = 0x0203F000
    RESULT = 0x020015A2
    VAR_8004 = 0x020015B2

    def __init__(self, rom_path=ROM_PATH):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.uc.mem_map(self.ROM_BASE, 0x2000000, UC_PROT_ALL)
        self.uc.mem_write(self.ROM_BASE, Path(rom_path).read_bytes())
        self.uc.mem_map(0x02000000, 0x40000, UC_PROT_ALL)
        self.uc.mem_map(0x03000000, 0x8000, UC_PROT_ALL)
        self.uc.mem_write(0x0300504C, struct.pack("<I", self.SAVE))
        self.vars = {0x40F7: 0, 0x40F8: 0}
        self.flags = set()
        self.bag_result = 1
        self.bag_calls = []
        self.check_bag_calls = []
        self.bag_quantities = {}
        self.write_calls = []
        self.handlers = {
            0x081267E4: self._var_get,
            0x08126878: self._var_set,
            0x08126938: self._flag_set,
            0x081269E8: self._flag_clear,
            0x08126A40: self._flag_get,
            0x0816C90C: self._check_bag_item,
            0x0816D2D0: self._add_bag_item,
        }
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)

    def set_save_location(self, group, number, x, y):
        self.uc.mem_write(self.SAVE, struct.pack("<hhBB", x, y, group, number))

    def call(self, address, *args):
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, 0x03007F00)
        self.uc.reg_write(UC_ARM_REG_LR, self.RETURN | 1)
        self.uc.reg_write(UC_ARM_REG_PC, address | 1)
        self.uc.emu_start(address | 1, 0, count=20000)
        return self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF

    def result(self):
        return struct.unpack("<H", self.uc.mem_read(self.RESULT, 2))[0]

    def _return(self, value=0):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def _code_hook(self, uc, address, size, _):
        if address == self.RETURN:
            uc.emu_stop()
        elif address in self.handlers:
            self._return(self.handlers[address]() & 0xFFFF)
        elif self.ROM_BASE <= address < 0x09B00000:
            raise AssertionError(f"unstubbed engine call at 0x{address:08X}")

    def _var_get(self):
        return self.vars.get(self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF, 0)

    def _var_set(self):
        var, value = self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF, self.uc.reg_read(UC_ARM_REG_R1) & 0xFFFF
        self.vars[var] = value
        self.write_calls.append(("var", var, value))
        return 0

    def _flag_get(self):
        return int((self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF) in self.flags)

    def _flag_set(self):
        flag = self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF
        self.flags.add(flag)
        self.write_calls.append(("flag_set", flag))
        return 0

    def _flag_clear(self):
        flag = self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF
        self.flags.discard(flag)
        self.write_calls.append(("flag_clear", flag))
        return 0

    def _check_bag_item(self):
        item = self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF
        count = self.uc.reg_read(UC_ARM_REG_R1) & 0xFFFF
        self.check_bag_calls.append((item, count))
        return int(self.bag_quantities.get(item, 0) >= count)

    def _add_bag_item(self):
        item = self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF
        count = self.uc.reg_read(UC_ARM_REG_R1) & 0xFFFF
        self.bag_calls.append((item, count))
        self.write_calls.append(("bag", item, count))
        if self.bag_result:
            self.bag_quantities[item] = self.bag_quantities.get(item, 0) + count
        return self.bag_result
