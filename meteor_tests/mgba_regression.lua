local SAVE_PTR = 0x0300504C
local SAVE2_PTR = 0x03005048
local RESULT = 0x020015A2
local CONTEXT = 0x03001544
local MENU_WAIT = 0x09B010B8
local RETURN = 0x03007E00
local DEBUG_DATA = 0x02000B10
local MAIN_MENU = 0x09B03800
local SAFE_MENU = 0x09B038A8
local STAGE_MENU = 0x09B03900
local VAR_STATUS = 0x020015B2
local VAR_COUNT = 0x020015B4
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

local function callThumb(address, a0, a1, a2, a3)
    local saved = {}
    for _, name in ipairs(registers) do saved[name] = emu:readRegister(name) end
    for i = 0, 3 do emu:writeRegister('r' .. i, 0) end
    emu:writeRegister('r0', a0 or 0)
    emu:writeRegister('r1', a1 or 0)
    emu:writeRegister('r2', a2 or 0)
    emu:writeRegister('r3', a3 or 0)
    emu:writeRegister('cpsr', saved.cpsr | 0x20 | 0x80)
    emu:writeRegister('lr', RETURN | 1)
    emu:writeRegister('pc', address | 1)
    for steps = 1, 20000 do
        emu:step()
        local pc = emu:readRegister('pc')
        if pc >= RETURN and pc <= RETURN + 8 then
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

local function getFlag(save, flag)
    local value = emu:read8(save + 0x1270 + (flag >> 3))
    return value & (1 << (flag & 7)) ~= 0
end

local function setFlag(save, flag, enabled)
    local address = save + 0x1270 + (flag >> 3)
    local mask = 1 << (flag & 7)
    local value = emu:read8(address)
    emu:write8(address, enabled and (value | mask) or (value & ~mask))
end

local function storySignature()
    local save = saveBlock()
    local values = {emu:read16(save + 0x158A), emu:read16(save + 0x158C), tostring(getFlag(save, 0x264))}
    for flag = 0x265, 0x276 do table.insert(values, tostring(getFlag(save, flag))) end
    return table.concat(values, ',')
end

local function bagQuantity(raw)
    local save2 = emu:read32(SAVE2_PTR)
    assert(save2 >= 0x02000000 and save2 < 0x02040000, 'invalid SaveBlock2 pointer')
    return raw ~ emu:read16(save2 + 0xAC)
end

local function recorderCount()
    local save = saveBlock()
    local count = 0
    for offset = 0x5D8, 0x5D8 + 29 * 4, 4 do
        if emu:read16(save + offset) == 753 then count = count + bagQuantity(emu:read16(save + offset + 2)) end
    end
    return count
end

local function prepareStageZero()
    local save = saveBlock()
    setFlag(save, 0x864, true)
    setFlag(save, 0x264, true)
    emu:write16(save + 0x158A, 1)
    emu:write16(save + 0x158C, 0)
    for flag = 0x265, 0x274 do setFlag(save, flag, false) end
    setFlag(save, 0x275, true)
    setFlag(save, 0x276, true)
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

local function debugData()
    local data = emu:read32(DEBUG_DATA)
    assert(data >= 0x02000000 and data < 0x02040000, 'debug menu did not allocate its state')
    return data
end

local function openDebugMenu()
    emu:addKey(8)
    press(3)
    emu:clearKey(8)
    frames(20)
    assert(emu:read32(debugData()) == MAIN_MENU, 'R+Start did not open the relocated main menu')
end

local function openSafeMenu()
    for i = 1, 11 do press(7, 12) end
    press(0)
    assert(emu:read32(debugData() + 4) == SAFE_MENU, 'story test submenu did not open')
end

local function openStageMenu()
    openSafeMenu()
    press(7, 18)
    press(0)
    assert(emu:read32(debugData() + 8) == STAGE_MENU, 'stage submenu did not open')
end

local function selectSafeOption(index)
    openSafeMenu()
    for i = 1, index do press(7, 12) end
    press(0)
end

local function selectStage(index, confirmationKey)
    openStageMenu()
    for i = 1, index do press(7, 12) end
    press(0)
    press(confirmationKey)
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

local function testDebugMenu(cleanState)
    assert(emu:loadStateBuffer(cleanState))
    setFlag(saveBlock(), 0x864, true)
    local before = storySignature()
    openDebugMenu()
    assert(storySignature() == before, 'opening the debug menu changed story data')
    local mainState = emu:saveStateBuffer()

    press(0)
    local data = debugData()
    assert(emu:read32(data + 4) ~= 0 and emu:read32(data + 4) ~= SAFE_MENU, 'original first submenu is not intact')
    press(1)
    assert(emu:read32(debugData() + 4) == 0, 'B did not return from the original submenu')

    assert(emu:loadStateBuffer(mainState))
    openSafeMenu()
    press(1)
    assert(emu:read32(debugData() + 4) == 0, 'B did not return from the story test submenu')
    openSafeMenu()
    press(7, 18)
    press(0)
    before = storySignature()
    press(1)
    assert(emu:read32(debugData() + 8) == 0, 'B did not return from the stage submenu')
    assert(emu:read32(debugData() + 4) == SAFE_MENU, 'stage B return lost its parent menu')
    assert(storySignature() == before, 'stage submenu B changed story data')

    assert(emu:loadStateBuffer(mainState))
    before = storySignature()
    selectSafeOption(0)
    assert(emu:read16(VAR_STATUS) == 0 and emu:read16(VAR_COUNT) == 0, 'status overview misreported a new game')
    assert(storySignature() == before, 'status overview changed story data')

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    local activeSave = saveBlock()
    emu:write16(activeSave + 0x5D8, 753)
    emu:write16(activeSave + 0x5DA, 1 ~ emu:read16(emu:read32(SAVE2_PTR) + 0xAC))
    before = storySignature()
    openDebugMenu()
    selectSafeOption(0)
    assert(emu:read16(VAR_STATUS) == 1 and emu:read16(VAR_COUNT) == 0, 'status overview misreported an active story')
    frames(90)
    press(0)
    assert(storySignature() == before, 'paged active status overview changed story data')

    assert(emu:loadStateBuffer(mainState))
    before = storySignature()
    selectStage(0, 1)
    assert(storySignature() == before, 'B at the stage confirmation changed story data')

    assert(emu:loadStateBuffer(mainState))
    selectStage(0, 0)
    local save = saveBlock()
    assert(emu:read16(RESULT) == 0, 'stage zero confirmation did not report success')
    assert(emu:read16(save + 0x158A) == 1 and emu:read16(save + 0x158C) == 0, 'stage zero set the wrong variables')
    assert(getFlag(save, 0x264), 'stage zero did not start the story')
    for flag = 0x265, 0x274 do assert(not getFlag(save, flag), 'stage zero completed a future target') end

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    before = storySignature()
    openDebugMenu()
    selectStage(0, 0)
    assert(emu:read16(RESULT) == 1, 'repeated stage location was not detected')
    assert(storySignature() == before, 'repeated stage location changed story data')

    assert(emu:loadStateBuffer(mainState))
    selectStage(16, 0)
    save = saveBlock()
    assert(emu:read16(RESULT) == 0, 'ending location did not report success')
    assert(emu:read16(save + 0x158A) == 7 and emu:read16(save + 0x158C) == 0, 'ending location set the wrong variables')
    assert(getFlag(save, 0x264), 'ending location did not start the story')
    for flag = 0x265, 0x274 do assert(getFlag(save, flag), 'ending location did not complete every target') end

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    before = storySignature()
    openDebugMenu()
    selectSafeOption(2)
    press(1)
    assert(storySignature() == before, 'B at completion confirmation changed story data')

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    openDebugMenu()
    selectSafeOption(2)
    press(0)
    save = saveBlock()
    assert(emu:read16(RESULT) == 0, 'current target completion did not report success')
    assert(getFlag(save, 0x265), 'current target was not marked as investigated')
    assert(emu:read16(save + 0x158A) == 1 and emu:read16(save + 0x158C) == 1, 'current target did not advance the story')

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    emu:write16(saveBlock() + 0x5D8, 0)
    emu:write16(saveBlock() + 0x5DA, 0)
    before = storySignature()
    openDebugMenu()
    selectSafeOption(3)
    press(1)
    assert(recorderCount() == 0, 'B at repair confirmation added the recorder')
    assert(storySignature() == before, 'cancelled recorder repair changed story data')

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    before = storySignature()
    openDebugMenu()
    selectSafeOption(3)
    press(0)
    save = saveBlock()
    assert(emu:read16(RESULT) == 0, 'missing recorder repair did not report success')
    assert(recorderCount() == 1, 'real bag did not receive exactly one recorder')
    assert(storySignature() == before, 'recorder repair changed story data')

    assert(emu:loadStateBuffer(cleanState))
    prepareStageZero()
    save = saveBlock()
    emu:write16(save + 0x5D8, 753)
    emu:write16(save + 0x5DA, 1 ~ emu:read16(emu:read32(SAVE2_PTR) + 0xAC))
    before = storySignature()
    local itemSlot = emu:read32(save + 0x5D8)
    openDebugMenu()
    selectSafeOption(3)
    press(0)
    assert(emu:read16(RESULT) == 1, 'duplicate recorder repair was not detected')
    assert(emu:read32(saveBlock() + 0x5D8) == itemSlot, 'duplicate recorder repair changed the item slot')
    assert(recorderCount() == 1, 'duplicate recorder repair added another recorder')
    assert(storySignature() == before, 'duplicate recorder repair changed story data')
    console:warn('METEOR_MGBA_DEBUG_PASS')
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
    testDebugMenu(cleanState)
end

local ok, err = xpcall(main, debug.traceback)
if not ok then
    console:error(err)
    os.exit(1)
end
console:warn('METEOR_MGBA_REGRESSION_PASS')
os.exit(0)
