local SAVE_PTR = 0x0300504C
local RESULT = 0x020015A2
local CONTEXT = 0x03001544
local MENU_WAIT = 0x09B010B8
local RETURN = 0x03007E00
local BAG_POCKETS = 0x02006BB8
local SAVE2_PTR = 0x03005048
local CHECK_BAG_HAS_SPACE = 0x0816CBB8
local ADD_BAG_ITEM = 0x0816D2D0
local registers = {'r0','r1','r2','r3','r4','r5','r6','r7','r8','r9','r10','r11','r12','sp','lr','pc','cpsr'}

local function frames(n)
    for i = 1, n do emu:runFrame() end
end

local function press(key, releaseFrames)
    emu:addKey(key)
    frames(4)
    emu:clearKey(key)
    frames(releaseFrames or 35)
end

local function callThumb(address, a0, a1, a2, a3, returnAddress)
    local destination = returnAddress or RETURN
    local saved = {}
    for _, name in ipairs(registers) do saved[name] = emu:readRegister(name) end
    for i = 0, 3 do emu:writeRegister('r' .. i, 0) end
    emu:writeRegister('r0', a0 or 0)
    emu:writeRegister('r1', a1 or 0)
    emu:writeRegister('r2', a2 or 0)
    emu:writeRegister('r3', a3 or 0)
    emu:writeRegister('cpsr', saved.cpsr | 0x20 | 0x80)
    emu:writeRegister('lr', destination | 1)
    emu:writeRegister('pc', address | 1)
    for steps = 1, 20000 do
        emu:step()
        local pc = emu:readRegister('pc')
        if pc >= destination and pc <= destination + 8 then
            local result = emu:readRegister('r0') & 0xFFFF
            for _, name in ipairs(registers) do
                if name ~= 'pc' and name ~= 'cpsr' then emu:writeRegister(name, saved[name]) end
            end
            emu:writeRegister('cpsr', saved.cpsr)
            emu:writeRegister('pc', saved.pc - ((saved.cpsr & 0x20) ~= 0 and 2 or 4))
            return result
        end
    end
    error(string.format('Thumb call %08X did not return', address))
end

local function saveBlock()
    local save = emu:read32(SAVE_PTR)
    assert(save >= 0x02000000 and save < 0x02040000, 'invalid SaveBlock1 pointer')
    return save
end

local function bagSlotAddress(pocket, index)
    return emu:read32(BAG_POCKETS + pocket * 8) + index * 4
end

local function writeBagSlot(pocket, index, item, quantity)
    local save2 = emu:read32(SAVE2_PTR)
    local key = emu:read16(save2 + 0xAC)
    local slot = bagSlotAddress(pocket, index)
    emu:write16(slot, item)
    emu:write16(slot + 2, quantity ~ key)
end

local function assertBagSlot(pocket, index, item, quantity)
    local save2 = emu:read32(SAVE2_PTR)
    local key = emu:read16(save2 + 0xAC)
    local slot = bagSlotAddress(pocket, index)
    assert(emu:read16(slot) == item, 'bag item changed unexpectedly')
    assert((emu:read16(slot + 2) ~ key) == quantity, 'bag quantity changed unexpectedly')
end

local function itemsInPocket(pocket, count)
    local items = {}
    for item = 1, 873 do
        if emu:read8(0x08731618 + item * 48 + 2) >> 3 == pocket then
            items[#items + 1] = item
            if #items == count then break end
        end
    end
    assert(#items == count, 'not enough items for bag regression')
    return items
end

local function injectStartedStory()
    local save = saveBlock()
    emu:write16(save + 0x158A, 1)
    emu:write16(save + 0x158C, 0)
    emu:write8(save + 0x12BC, emu:read8(save + 0x12BC) | 0x10)
    emu:write8(save + 0x137C, emu:read8(save + 0x137C) | 0x10)
    emu:write16(save + 0x5D8, 753)
    emu:write16(save + 0x5DA, 1)
end

local function reachPlayerHouse()
    frames(360)
    press(3, 12)
    frames(120)
    for i = 1, 221 do press(0, 12) end
    for i = 1, 6 do
        emu:addKey(4) frames(12) emu:clearKey(4) frames(5)
    end
    frames(90)
    for i = 1, 4 do
        emu:addKey(4) frames(12) emu:clearKey(4) frames(8)
    end
    frames(180)
    for i = 1, 60 do press(0, 12) end
    frames(30)
end

local function openRecorderMenu()
    press(3)
    press(0)
    frames(90)
    press(5)
    frames(30)
    press(0)
    press(0)
    frames(90)
    press(0, 45)
    assert(emu:read32(CONTEXT + 0x10) == MENU_WAIT, 'recorder did not reach its four-item menu')
end

local function main()
    reachPlayerHouse()
    local cleanState = emu:saveStateBuffer()
    injectStartedStory()
    openRecorderMenu()
    local menuState = emu:saveStateBuffer()
    local expected = {3, 0, 0, 0}
    for option = 0, 3 do
        assert(emu:loadStateBuffer(menuState))
        for i = 1, option do press(7, 18) end
        press(0, 60)
        assert(emu:read16(RESULT) == expected[option + 1], 'recorder menu item ' .. option .. ' returned the wrong result')
        assert(emu:read32(CONTEXT + 0x10) ~= MENU_WAIT, 'recorder menu item ' .. option .. ' did not execute')
        local save = saveBlock()
        assert(emu:read16(save + 0x158A) == 1 and emu:read16(save + 0x158C) == 0, 'menu changed story progress')
    end

    assert(emu:loadStateBuffer(menuState))
    local save = saveBlock()
    emu:write16(save, 1)
    emu:write16(save + 2, 5)
    emu:write8(save + 4, 9)
    emu:write8(save + 5, 14)
    press(0, 60)
    assert(emu:read16(RESULT) == 11, 'correct-map recorder signal is not east/near')

    assert(emu:loadStateBuffer(menuState))
    press(1, 60)
    assert(emu:read8(CONTEXT + 4) == 0, 'B button did not close the recorder')

    assert(emu:loadStateBuffer(cleanState))
    save = saveBlock()
    assert(callThumb(0x09B00310) == 2, 'StartStory did not require game clear')
    assert(emu:read16(save + 0x5D8) ~= 753, 'recorder was added before game clear')
    emu:write8(save + 0x137C, emu:read8(save + 0x137C) | 0x10)
    assert(callThumb(0x09B00310) == 0, 'StartStory failed with the real bag')
    assert(emu:read16(save + 0x5D8) == 753, 'real bag did not receive item 753')
    assert(emu:read16(save + 0x158A) == 1 and emu:read16(save + 0x158C) == 0, 'StartStory did not initialize progress')
    assert(emu:read8(save + 0x12BC) & 0x10 ~= 0, 'StartStory did not set its started flag')
    local itemSlot = emu:read32(save + 0x5D8)
    assert(callThumb(0x09B00310) == 1, 'StartStory accepted duplicate initialization')
    assert(emu:read32(save + 0x5D8) == itemSlot, 'duplicate initialization changed the recorder slot')
    emu:write16(save, 1)
    emu:write16(save + 2, 5)
    emu:write8(save + 4, 9)
    emu:write8(save + 5, 14)
    callThumb(0x09B004D0)
    assert(emu:read16(RESULT) == 11, 'live BufferSignal returned the wrong result')
    local startedState = emu:saveStateBuffer()
    emu:write16(save + 0x158A, 99)
    assert(emu:loadStateBuffer(startedState))
    save = saveBlock()
    assert(emu:read16(save + 0x158A) == 1 and emu:read16(save + 0x5D8) == 753, 'savestate round-trip lost story data')

    assert(emu:loadStateBuffer(cleanState))
    save = saveBlock()
    local items = itemsInPocket(0, 32)
    assert(callThumb(CHECK_BAG_HAS_SPACE, 874, 1) == 0, 'invalid item id reported free bag space')
    for index = 0, 49 do emu:write32(save + 0x498 + index * 4, 0) end
    for index = 0, 29 do writeBagSlot(0, index, items[index + 1], 999) end
    local target = items[31]
    assert(callThumb(ADD_BAG_ITEM, target, 1, 0, 0, 0x081B191A) == 0, 'PC withdrawal reinserted a full-bag item into the PC')
    assert(emu:read32(save + 0x498) == 0, 'PC withdrawal fallback changed the first PC slot')
    assert(callThumb(CHECK_BAG_HAS_SPACE, target, 7) == 1, 'full bag did not use available PC space')
    assert(callThumb(ADD_BAG_ITEM, target, 7) == 1, 'full bag rejected an item despite PC space')
    assert(emu:read16(save + 0x498) == target and emu:read16(save + 0x49A) == 7, 'overflow item was not stored in the PC')
    for index = 0, 29 do assertBagSlot(0, index, items[index + 1], 999) end

    local unavailable = items[32]
    for index = 0, 49 do
        emu:write16(save + 0x498 + index * 4, items[1])
        emu:write16(save + 0x49A + index * 4, 999)
    end
    assert(callThumb(CHECK_BAG_HAS_SPACE, unavailable, 1) == 0, 'full bag and PC incorrectly reported free space')
    assert(callThumb(ADD_BAG_ITEM, unavailable, 1) == 0, 'full bag and PC accepted an item')
    for index = 0, 49 do
        assert(emu:read16(save + 0x498 + index * 4) == items[1], 'failed add changed a PC item')
        assert(emu:read16(save + 0x49A + index * 4) == 999, 'failed add changed a PC quantity')
    end
    assert(emu:read8(0x0873C0EE) == 1, 'key-item context menu does not expose Toss')
end

local ok, err = xpcall(main, debug.traceback)
if not ok then
    console:error(err)
    os.exit(1)
end
console:warn('METEOR_MGBA_REGRESSION_PASS')
os.exit(0)
