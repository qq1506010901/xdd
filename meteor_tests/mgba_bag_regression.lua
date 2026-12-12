-- Live mGBA characterization of the infinite-bag / key-item-toss patches.
-- Uses the game's real gBagPockets descriptor table (EWRAM 0x02006BB8) so no
-- save-layout offset guessing is needed.
local SAVE_PTR = 0x0300504C
local RETURN = 0x03007E00
local ADD_BAG_ITEM = 0x0816D2D0
local CHECK_BAG_HAS_SPACE = 0x0816CBB8
local CHECK_BAG_HAS_ITEM = 0x0816C97C   -- CountBagItem? see note; used as backup
local KEYITEMS_CONTEXT_TABLE = 0x0873C0EC
local GBAGPOCKETS = 0x02006BB8
local POCKET_COUNT = 5
local ENTRY = 8
local SLOT = 4

local FILL = {
    [0] = {28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57},
    [1] = {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16},
    [2] = {582,583,584,585,586,587,588,589,590,591,592,593,594,595,596,597,598,599,600,601,602,603,604,605,606,607,608,609,610,611,612,613,614,615,616,617,618,619,620,621,622,623,624,625,626,627,628,629,630,631,632,633,634,635,636,637,638,639,640,641,642,643,644,645},
    [3] = {514,515,516,517,518,519,520,521,522,523,524,525,526,527,528,529,530,531,532,533,534,535,536,537,538,539,540,541,542,543,544,545,546,547,548,549,550,551,552,553,554,555,556,557,558,559},
    [4] = {120,690,691,692,693,694,695,696,697,698,699,700,701,702,703,704,705,706,707,708,709,710,711,712,713,714,715,716,717,718},
}
local TEST_ITEM = {[0]=58,[1]=17,[2]=646,[3]=560,[4]=719}
-- pocket 0 = general items (cap 30), pocket 4 = key items (cap 30) per gBagPockets dump.

local registers = {'r0','r1','r2','r3','r4','r5','r6','r7','r8','r9','r10','r11','r12','sp','lr','pc','cpsr'}

local function frames(n) for i = 1, n do emu:runFrame() end end
local function press(key, releaseFrames)
    emu:addKey(key); frames(4); emu:clearKey(key); frames(releaseFrames or 35)
end
local function callThumb(address, a0, a1)
    local saved = {}
    for _, name in ipairs(registers) do saved[name] = emu:readRegister(name) end
    for i = 0, 3 do emu:writeRegister('r' .. i, 0) end
    emu:writeRegister('r0', a0 or 0); emu:writeRegister('r1', a1 or 0)
    emu:writeRegister('cpsr', saved.cpsr | 0x20 | 0x80)
    emu:writeRegister('lr', RETURN | 1); emu:writeRegister('pc', address | 1)
    for steps = 1, 40000 do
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
local function reachPlayerHouse()
    frames(360); press(3, 12); frames(120)
    for i = 1, 221 do press(0, 12) end
    for i = 1, 6 do emu:addKey(4) frames(12) emu:clearKey(4) frames(5) end
    frames(90) for i = 1, 4 do emu:addKey(4) frames(12) emu:clearKey(4) frames(8) end
    frames(180) for i = 1, 60 do press(0, 12) end frames(30)
end
local function pocketInfo(p)
    local base = GBAGPOCKETS + p * ENTRY
    local slots = emu:read32(base)
    local w = emu:read16(base + 4)
    return slots, w & 0x3FF, (w >> 10) & 0x3F
end
local function slotId(slots, i) return emu:read16(slots + i * SLOT) end
local function setSlot(slots, i, id, qty)
    emu:write16(slots + i * SLOT, id)
    emu:write16(slots + i * SLOT + 2, qty)
end
local function findSlot(slots, cap, id)
    for i = 0, cap - 1 do if slotId(slots, i) == id then return i end end
    return -1
end
local function countOccupied(slots, cap)
    local n = 0
    for i = 0, cap - 1 do if slotId(slots, i) ~= 0 then n = n + 1 end end
    return n
end
local function snapshot(slots, cap)
    local t = {}
    for i = 0, cap - 1 do t[i] = slotId(slots, i) end
    return t
end
local function snapChanged(slots, cap, before)
    for i = 0, cap - 1 do if slotId(slots, i) ~= before[i] then return true end end
    return false
end

local function main()
    reachPlayerHouse()
    local save = emu:read32(SAVE_PTR)
    console:warn(string.format('SAVE_BLOCK1=%08X', save))

    -- (1) Patched CheckBagHasSpace must return TRUE for arbitrary inputs.
    assert(callThumb(CHECK_BAG_HAS_SPACE, 1, 9999) == 1, 'CheckBagHasSpace rejected 9999')
    assert(callThumb(CHECK_BAG_HAS_SPACE, 0xFFFF, 0xFFFF) == 1, 'CheckBagHasSpace rejected max u16')
    console:warn('CHECK_BAG_ALWAYS_TRUE_OK')

    -- (2) Normal add still lands (no regression). Use pocket 0 (general items).
    local slots0, cap0 = pocketInfo(0)
    for i = 0, cap0 - 1 do setSlot(slots0, i, 0, 0) end
    local r = callThumb(ADD_BAG_ITEM, TEST_ITEM[0], 1)
    assert(r == 1, 'normal AddBagItem returned failure')
    assert(findSlot(slots0, cap0, TEST_ITEM[0]) >= 0, 'normal add did not store the item')
    console:warn('NORMAL_ADD_LANDS_OK')

    -- (3) Fill each pocket to capacity with distinct items, then try to add one
    --     more distinct item. Does it actually land, or is it silently dropped?
    local anyLanded = false
    for p = 0, POCKET_COUNT - 1 do
        local slots, cap = pocketInfo(p)
        if slots ~= 0 and cap > 0 then
            for i = 0, cap - 1 do setSlot(slots, i, FILL[p][i + 1], 1) end
            assert(countOccupied(slots, cap) == cap, 'pocket ' .. p .. ' did not fill to cap')
            assert(findSlot(slots, cap, TEST_ITEM[p]) == -1, 'test item already in pocket ' .. p)
            local spaceOk = callThumb(CHECK_BAG_HAS_SPACE, TEST_ITEM[p], 1)
            local before = snapshot(slots, cap)
            local addResult = callThumb(ADD_BAG_ITEM, TEST_ITEM[p], 1)
            local landed = findSlot(slots, cap, TEST_ITEM[p])
            local changed = snapChanged(slots, cap, before)
            if landed >= 0 then anyLanded = true end
            console:warn(string.format('FULL_POCKET p=%d cap=%d checkSpace=%d addResult=%d landed_at=%d slotsChanged=%s',
                p, cap, spaceOk, addResult, landed, tostring(changed)))
        end
    end
    console:warn('ANY_FULL_ADD_LANDED=' .. tostring(anyLanded))

    -- (4) Key item toss: live context table must include ACTION_TOSS (1).
    local t = {}
    for i = 0, 3 do t[i] = emu:read8(KEYITEMS_CONTEXT_TABLE + i) end
    console:warn(string.format('KEYITEM_CONTEXT_TABLE=%d %d %d %d', t[0], t[1], t[2], t[3]))
    assert(t[2] == 1, 'key items context menu does not include ACTION_TOSS')
    console:warn('KEYITEM_TOSS_TABLE_OK')
end

local ok, err = xpcall(main, debug.traceback)
if not ok then console:error(err); os.exit(1) end
console:warn('BAG_MGBA_REGRESSION_PASS')
os.exit(0)
