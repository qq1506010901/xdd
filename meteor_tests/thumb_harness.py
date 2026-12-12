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

    def __init__(self, rom_path=ROM_PATH, allow_engine_code=False):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.allow_engine_code = allow_engine_code
        self.uc.mem_map(self.ROM_BASE, 0x2000000, UC_PROT_ALL)
        self.uc.mem_write(self.ROM_BASE, Path(rom_path).read_bytes())
        self.uc.mem_map(0x02000000, 0x40000, UC_PROT_ALL)
        self.uc.mem_map(0x03000000, 0x8000, UC_PROT_ALL)
        self.uc.mem_write(0x0300504C, struct.pack("<I", self.SAVE))
        self.vars = {0x40F7: 0, 0x40F8: 0}
        self.flags = set()
        self.bag_result = 1
        self.bag_calls = []
        self.heap = 0x02030000
        self.handlers = {
            0x081267E4: self._var_get,
            0x08126878: self._var_set,
            0x08126938: self._flag_set,
            0x081269E8: self._flag_clear,
            0x08126A40: self._flag_get,
            0x0816D2D0: self._add_bag_item,
        }
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)

    def set_save_location(self, group, number, x, y):
        self.uc.mem_write(self.SAVE, struct.pack("<hhBB", x, y, group, number))

    def initialize_bag(self):
        self.uc.mem_write(0x03005048, struct.pack("<I", 0x02008000))
        self.handlers.pop(0x0816D2D0, None)
        self.handlers[0x080A1380] = lambda: 0
        self.handlers[0x08005E70] = lambda: 0
        self.handlers[0x081872DC] = self._alloc_zeroed
        self.handlers[0x08187384] = lambda: 0
        pockets = (
            (0x560, 30, 0),
            (0x650, 16, 1),
            (0x690, 64, 2),
            (0x790, 46, 3),
            (0x5D8, 30, 4),
        )
        for index, (offset, capacity, pocket_id) in enumerate(pockets):
            address = 0x02006BB8 + index * 8
            self.uc.mem_write(address, struct.pack("<IHH", self.SAVE + offset, capacity | (pocket_id << 10), 0))

    def set_bag_slot(self, pocket, index, item_id, quantity):
        slots = struct.unpack("<I", self.uc.mem_read(0x02006BB8 + pocket * 8, 4))[0]
        key = struct.unpack("<H", self.uc.mem_read(0x020080AC, 2))[0]
        self.uc.mem_write(slots + index * 4, struct.pack("<HH", item_id, quantity ^ key))

    def bag_slot(self, pocket, index):
        slots = struct.unpack("<I", self.uc.mem_read(0x02006BB8 + pocket * 8, 4))[0]
        item_id, quantity = struct.unpack("<HH", self.uc.mem_read(slots + index * 4, 4))
        key = struct.unpack("<H", self.uc.mem_read(0x020080AC, 2))[0]
        return item_id, quantity ^ key

    def pc_slot(self, index):
        return struct.unpack("<HH", self.uc.mem_read(self.SAVE + 0x498 + index * 4, 4))

    def call(self, address, *args, return_address=None):
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            self.uc.reg_write(reg, value)
        self.return_address = self.RETURN if return_address is None else return_address
        self.uc.reg_write(UC_ARM_REG_SP, 0x03007F00)
        self.uc.reg_write(UC_ARM_REG_LR, self.return_address | 1)
        self.uc.reg_write(UC_ARM_REG_PC, address | 1)
        self.uc.emu_start(address | 1, 0, count=20000)
        return self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF

    def result(self):
        return struct.unpack("<H", self.uc.mem_read(self.RESULT, 2))[0]

    def _return(self, value=0):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def _code_hook(self, uc, address, size, _):
        if address == getattr(self, "return_address", self.RETURN):
            uc.emu_stop()
        elif address in self.handlers:
            self._return(self.handlers[address]())
        elif not self.allow_engine_code and self.ROM_BASE <= address < 0x09B00000:
            raise AssertionError(f"unstubbed engine call at 0x{address:08X}")

    def _var_get(self):
        return self.vars.get(self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF, 0)

    def _var_set(self):
        self.vars[self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF] = self.uc.reg_read(UC_ARM_REG_R1) & 0xFFFF
        return 0

    def _flag_get(self):
        return int((self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF) in self.flags)

    def _flag_set(self):
        self.flags.add(self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF)
        return 0

    def _flag_clear(self):
        self.flags.discard(self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF)
        return 0

    def _add_bag_item(self):
        self.bag_calls.append((self.uc.reg_read(UC_ARM_REG_R0) & 0xFFFF, self.uc.reg_read(UC_ARM_REG_R1) & 0xFFFF))
        return self.bag_result

    def _alloc_zeroed(self):
        size = self.uc.reg_read(UC_ARM_REG_R0)
        address = self.heap
        self.uc.mem_write(address, bytes(size))
        self.heap += (size + 3) & ~3
        return address
