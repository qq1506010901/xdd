# 《绿宝石：星陨回响》 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在保留中文扩展基线和旧存档兼容性的前提下，实现以星象记录仪为唯一新道具、以信号定位为唯一新玩法的六章名人堂后日谈，并交付经过明确范围实测的完整 ROM。

**Architecture:** 先恢复可构建的中文源码基线，再新增三个小模块：`meteor_signals` 负责静态目标筛选和纯定位计算，`meteor_story` 独占章节、步骤、发现状态及显隐，`meteor_recorder` 只负责背包入口、文本缓冲和四项菜单。地图脚本只调用固定接口推进当前目标；章节解锁、档案权限、战斗后重试和读档恢复全部由持久化章节变量与标志位决定。

**Tech Stack:** C17、GBA ARM7TDMI 汇编预处理脚本、pokeemerald-expansion 构建系统、mgba/mgba-rom-test-hydra、Python 3（仅用于基线经验表生成与 JSON 检查）、Git。

---

## 执行约定

- 设计规格：`/workspace/docs/superpowers/specs/2026-12-12-meteor-afterstory-design.md`。
- 源码目录统一为 `/workspace/pokeemerald-expansion-cn`，下称 `$SRC`；每条命令块都显式设置 `SRC=/workspace/pokeemerald-expansion-cn`，避免依赖 shell 状态。
- 基线旧 ROM 与存档只作为行为和兼容性参照。禁止直接修改二进制来添加本扩展。
- 自动测试名称统一以 `Meteor` 或 `CN baseline` 开头，分别用 `make check TESTS="Meteor"`、`make check TESTS="CN baseline"` 运行。
- 上游测试框架不能完整执行 overworld、地图对象和战斗返回脚本。因此纯计算与状态转换必须先做自动测试；地图显隐、可达性、战斗失败和读档必须在 mgba 中实测，不能用脚本编译成功替代运行验收。
- 不新增存档块，不改变 `SaveBlock1/2/3` 或 `PokemonStorage` 大小。只复用两个未占用变量和以下持久化标志。
- 每个任务完成后按列出的文件精确暂存并提交；若实际基线恢复结果增加了基线修复文件，只暂存该任务明确涉及的文件。

## 文件结构与职责

**新建文件：**

- `$SRC/include/meteor_signals.h`：目标结构、结果结构、八方向与定位状态声明。
- `$SRC/src/meteor_signals.c`：16 项静态目标表、八方向、Chebyshev 距离和当前目标筛选。
- `$SRC/include/meteor_story.h`：章节状态、目标推进和地图显隐接口。
- `$SRC/src/meteor_story.c`：开场发放、幂等发现、目标完成、章节解锁、战斗重试所需持久状态。
- `$SRC/include/meteor_recorder.h`：供脚本调用的记录仪 special 接口。
- `$SRC/src/meteor_recorder.c`：定位、任务、三级提示和档案文本缓冲；不直接推进剧情。
- `$SRC/data/scripts/meteor_recorder.inc`：背包四功能菜单与循环翻页脚本。
- `$SRC/data/scripts/meteor_story.inc`：共用的发现、完成、章节汇报和战斗结果脚本。
- `$SRC/test/baseline_cn.c`：500 级、999 能力/HP、不听话取消、坏蛋修复和存档尺寸基线回归。
- `$SRC/test/meteor_signals.c`：定位方向、边界、错误地图、目标开放和重复读取测试。
- `$SRC/test/meteor_story.c`：开场门禁、幂等推进、顺序完成、战斗重试状态和显隐测试。
- `$SRC/test/meteor_recorder.c`：道具定义、任务/提示、档案解锁和错误使用反馈测试。
- `$SRC/tools/generate_level500_exp_tables.py`：仅在中文源码无法恢复、需要建立等效基线时生成六条 0～500 级经验表。

**修改文件：**

- `$SRC/include/constants/{vars.h,flags.h,items.h}`：只追加或重命名本扩展使用的未占用常量。
- `$SRC/src/data/items.h`、`$SRC/include/item_use.h`、`$SRC/src/item_use.c`：追加 `ITEM_STAR_RECORDER` 及背包/登记使用入口。
- `$SRC/data/specials.inc`、`$SRC/data/event_scripts.s`、`$SRC/include/event_scripts.h`：注册 special 并包含新脚本。
- `$SRC/data/maps/<地图名>/{map.json,scripts.inc}`：复用既有 NPC 和背景事件，添加必要固定调查点。
- `$SRC/test/save.c`：只运行既有尺寸断言，不修改断言数值。
- 基线无法恢复时才修改 `$SRC/include/constants/pokemon.h`、`$SRC/include/pokemon.h`、`$SRC/src/pokemon.c`、`$SRC/src/battle_util.c`、战斗/摘要界面的等级字段和 `$SRC/src/data/pokemon/experience_tables.h`。

## 固定状态与目标配置

变量：`VAR_METEOR_CHAPTER = 0x40F7`，`VAR_METEOR_STEP = 0x40F8`。章节 0 为未开始，1～6 为进行中，7 为完成；每章步骤从 0 开始。`FLAG_METEOR_STARTED = 0x264`，16 个发现标志依次使用 `0x265～0x274`，`FLAG_HIDE_METEOR_DEOXYS = 0x275`，`FLAG_HIDE_METEOR_STEVEN = 0x276`。

| 目标 ID | 章/步 | 地图与格子 | 可见事件 | 战斗 |
|---|---|---|---|---|
| `METEOR_TARGET_C1_DATA_PAD=0` | 1/0 | `MAP_MOSSDEEP_CITY_SPACE_CENTER_1F` (2,5) | 新增数据台背景事件 | 无 |
| `METEOR_TARGET_C1_WHITE_ROCK=1` | 1/1 | `MAP_MOSSDEEP_CITY` (57,21) | 既有白岩 | 小磁怪 55 |
| `METEOR_TARGET_C2_COZMO_RECORD=2` | 2/0 | `MAP_FALLARBOR_TOWN_COZMOS_HOUSE` (6,4) | 既有索兰斯博士 | 无 |
| `METEOR_TARGET_C2_METEOR_FRAGMENT=3` | 2/1 | `MAP_METEOR_FALLS_1F_1R` (13,23) | 既有索兰斯博士与条件出现的大吾 | 太阳岩 60 |
| `METEOR_TARGET_C3_GENERATOR=4` | 3/0 | `MAP_NEW_MAUVILLE_INSIDE` (33,3) | 既有发电机背景区 | 三合一磁怪 65 |
| `METEOR_TARGET_C3_CHIMNEY=5` | 3/1 | `MAP_MT_CHIMNEY` (14,6) | 既有陨石装置 | 顽皮雷弹 68 |
| `METEOR_TARGET_C4_DECK=6` | 4/0 | `MAP_ABANDONED_SHIP_DECK` (13,6) | 新增海面观测背景 | 无 |
| `METEOR_TARGET_C4_UNDERWATER1=7` | 4/1 | `MAP_ABANDONED_SHIP_UNDERWATER1` (5,5) | 新增水下回声背景 | 无 |
| `METEOR_TARGET_C4_UNDERWATER2=8` | 4/2 | `MAP_ABANDONED_SHIP_UNDERWATER2` (5,3) | 新增水下碎片背景 | 无 |
| `METEOR_TARGET_C5_DATA_PAD=9` | 5/0 | 宇宙中心 (2,5) | 数据台复用事件 | 无 |
| `METEOR_TARGET_C5_WHITE_ROCK=10` | 5/1 | 绿岭市 (57,21) | 白岩复用事件 | 月石 72 |
| `METEOR_TARGET_C5_SOOTOPOLIS=11` | 5/2 | `MAP_SOOTOPOLIS_CITY` (31,32) | 新增定点观测背景，避开会移动的米可利 | 无 |
| `METEOR_TARGET_C6_1F=12` | 6/0 | `MAP_SKY_PILLAR_1F` (6,11) | 新增裂隙背景 | 无 |
| `METEOR_TARGET_C6_3F=13` | 6/1 | `MAP_SKY_PILLAR_3F` (7,5) | 新增古代观测痕背景 | 无 |
| `METEOR_TARGET_C6_5F=14` | 6/2 | `MAP_SKY_PILLAR_5F` (7,5) | 新增校准位置背景 | 无 |
| `METEOR_TARGET_C6_DEOXYS=15` | 6/3 | `MAP_SKY_PILLAR_TOP` (14,8) | 条件出现的代欧奇希斯 | 代欧奇希斯 80 |

发现目标只写发现标志和档案，不立即增加步骤；无战斗观察随后调用完成接口，必要战斗则在允许完成的结果后调用完成接口。这样失败或普通战斗逃跑后，步骤不变、发现成果保留、现场事件可直接重试。终章代欧奇希斯的胜利、捕获、逃跑和传送离开均允许完成，战败不允许完成。

---

### Task 1: 恢复参照 ROM、旧存档与可构建源码

**Files:**
- Create: `/workspace/baseline/PokemonEmerald_Expansion_CN_lv500.gba`
- Create: `/workspace/baseline/PokemonEmerald_Expansion_CN.sav`
- Create: `/workspace/pokeemerald-expansion-cn` 源码工作树

- [ ] **Step 1: 从历史分支恢复参照文件**

```bash
cd /workspace
git fetch origin refs/heads/trae/agent-ubAuqP:refs/remotes/origin/trae/agent-ubAuqP
mkdir -p baseline
git show origin/trae/agent-ubAuqP:PokemonEmerald_Expansion_CN_lv500.gba > baseline/PokemonEmerald_Expansion_CN_lv500.gba
git show origin/trae/agent-ubAuqP:PokemonEmerald_Expansion_CN.sav > baseline/PokemonEmerald_Expansion_CN.sav
sha256sum baseline/PokemonEmerald_Expansion_CN_lv500.gba baseline/PokemonEmerald_Expansion_CN.sav
```

Expected: 两个文件均非空并输出 SHA-256；参照 ROM 的 Git blob 必须等于 `ea32d65a454993ddb14e3b33a72b8ffbcf3dee8c`，不得自行选用其他 ROM。

- [ ] **Step 2: 校验参照 ROM 和存档来源**

```bash
cd /workspace
test "$(git rev-parse origin/trae/agent-ubAuqP:PokemonEmerald_Expansion_CN_lv500.gba)" = "ea32d65a454993ddb14e3b33a72b8ffbcf3dee8c"
test "$(git rev-parse origin/trae/agent-ubAuqP:PokemonEmerald_Expansion_CN.sav)" = "3a6bd9575608d4b4d71260a207ed50be3ab7c537"
test -s baseline/PokemonEmerald_Expansion_CN_lv500.gba
test -s baseline/PokemonEmerald_Expansion_CN.sav
```

Expected: 四条命令全部成功；若任一失败，停止后续开发并报告参照文件已变化，不选用 `lv1000`、p2/p3/p4 或 Mod ROM 替代。

- [ ] **Step 3: 优先恢复中文源码，失败时建立上游等效基线工作树**

```bash
cd /workspace
if git clone https://github.com/qq1506010901/pokeemerald-expansion-cn.git pokeemerald-expansion-cn \
 && git -C pokeemerald-expansion-cn cat-file -e 42dca53f2a26db1e154cdb00176e1e1dc25a8866^{commit} 2>/dev/null; then
    git -C pokeemerald-expansion-cn checkout 42dca53f2a26db1e154cdb00176e1e1dc25a8866
    printf 'recovered-cn\n' > baseline/source-mode
else
    rm -rf /workspace/pokeemerald-expansion-cn
    git clone https://github.com/rh-hideout/pokeemerald-expansion.git pokeemerald-expansion-cn
    git -C pokeemerald-expansion-cn checkout c479937d0aa6699d4857d868a13c7bcd92f705e0
    printf 'equivalent-upstream\n' > baseline/source-mode
fi
cat baseline/source-mode
git -C pokeemerald-expansion-cn rev-parse HEAD
```

Expected: 中文源码可用时输出 `recovered-cn` 和完整提交 `42dca53f2a26db1e154cdb00176e1e1dc25a8866`；否则输出 `equivalent-upstream` 和完整提交 `c479937d0aa6699d4857d868a13c7bcd92f705e0`。两种模式都必须先通过 Task 2，不能直接进入剧情开发。

- [ ] **Step 4: 安装构建依赖并构建未修改基线**

```bash
SRC=/workspace/pokeemerald-expansion-cn
sudo apt-get update
sudo apt-get install -y build-essential git python3 gcc-arm-none-eabi binutils-arm-none-eabi libpng-dev mgba
cd "$SRC"
make -j"$(nproc)"
```

Expected: 退出码 0，生成 `$SRC/pokeemerald.gba`；工具链若由仓库安装脚本提供，则沿用该仓库文档中的等价依赖命令，但构建产物和退出码要求不变。

- [ ] **Step 5: 验证基线在旧存档上启动**

Run: 用 mgba 打开 `$SRC/pokeemerald.gba`，加载 `/workspace/baseline/PokemonEmerald_Expansion_CN.sav`，继续游戏并打开队伍、盒子、背包和图鉴。

Expected: 无白屏或死机；原队伍、盒子、道具和图鉴可读取。若等效基线尚未实现 500 级等行为，本步只验证源码和存档能启动，Task 2 完成后必须重复完整验证。

- [ ] **Step 6: 提交可重建的基线源码**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add include src data test tools
git commit -m "chore: restore buildable Chinese expansion baseline"
```

Expected: 创建基线提交；若检出后完全无改动，Git 返回无内容可提交，此时记录当前提交作为基线，不用空提交制造变化。

### Task 2: 用回归测试锁定并补齐中文基线

**Files:**
- Create: `$SRC/test/baseline_cn.c`
- Test: `$SRC/test/save.c`
- Modify only in equivalent mode: `$SRC/include/constants/pokemon.h`, `$SRC/include/pokemon.h`, `$SRC/src/pokemon.c`, `$SRC/src/battle_util.c`, `$SRC/src/data/pokemon/experience_tables.h`, `$SRC/tools/generate_level500_exp_tables.py`

- [ ] **Step 1: 写基线失败测试**

```c
#include "global.h"
#include "battle.h"
#include "event_data.h"
#include "new_game.h"
#include "pokemon.h"
#include "string_util.h"
#include "test/test.h"

TEST("CN baseline keeps Chinese text encoding")
{
    static const u8 text[] = COMPOUND_STRING("星象记录仪");
    EXPECT(text[0] != EOS);
    EXPECT_GT(StringLength(text), 0);
}

TEST("CN baseline derives level 500 without changing BoxPokemon")
{
    struct Pokemon mon;
    u32 exp = gExperienceTables[GROWTH_MEDIUM_FAST][500];
    u32 size = sizeof(struct BoxPokemon);
    CreateMon(&mon, SPECIES_WOBBUFFET, 500, 0, OTID_STRUCT_PRESET(0));
    SetMonData(&mon, MON_DATA_EXP, &exp);
    CalculateMonStats(&mon);
    EXPECT_EQ(GetMonData(&mon, MON_DATA_LEVEL), 500);
    EXPECT_EQ(sizeof(struct BoxPokemon), size);
}

TEST("CN baseline caps combat stats and HP at 999")
{
    struct Pokemon mon;
    u32 exp = gExperienceTables[GROWTH_MEDIUM_FAST][500];
    CreateMon(&mon, SPECIES_BLISSEY, 500, 0, OTID_STRUCT_PRESET(0));
    SetMonData(&mon, MON_DATA_EXP, &exp);
    CalculateMonStats(&mon);
    EXPECT_LE(GetMonData(&mon, MON_DATA_HP), 999);
    EXPECT_LE(GetMonData(&mon, MON_DATA_MAX_HP), 999);
    EXPECT_LE(GetMonData(&mon, MON_DATA_ATK), 999);
    EXPECT_LE(GetMonData(&mon, MON_DATA_DEF), 999);
    EXPECT_LE(GetMonData(&mon, MON_DATA_SPEED), 999);
    EXPECT_LE(GetMonData(&mon, MON_DATA_SPATK), 999);
    EXPECT_LE(GetMonData(&mon, MON_DATA_SPDEF), 999);
}

TEST("CN baseline keeps all six growth tables at 501 entries")
{
    EXPECT_EQ(ARRAY_COUNT(gExperienceTables), 6);
    EXPECT_EQ(ARRAY_COUNT(gExperienceTables[0]), 501);
    EXPECT_EQ(gExperienceTables[GROWTH_MEDIUM_FAST][1], 1);
    EXPECT_EQ(gExperienceTables[GROWTH_MEDIUM_FAST][500], 125000000);
}

TEST("CN baseline disables obedience checks")
{
    FlagClear(FLAG_BADGE01_GET);
    FlagClear(FLAG_BADGE02_GET);
    FlagClear(FLAG_BADGE03_GET);
    FlagClear(FLAG_BADGE04_GET);
    FlagClear(FLAG_BADGE05_GET);
    FlagClear(FLAG_BADGE06_GET);
    FlagClear(FLAG_BADGE07_GET);
    FlagClear(FLAG_BADGE08_GET);
    gBattlerAttacker = 0;
    gBattleTypeFlags = 0;
    SetTrainerId(0, gSaveBlock2Ptr->playerTrainerId);
    gBattleMons[0].level = 500;
    gBattleMons[0].metLevel = 100;
    gBattleMons[0].otId = 1;
    StringCopy(gBattleMons[0].otName, COMPOUND_STRING("OTHER"));
    for (u32 i = 0; i < 32; i++)
        EXPECT_EQ(GetAttackerObedienceForAction(), OBEYS);
}
```

在 `test/baseline_cn.c` 再加入两个完整坏蛋夹具测试：

```c
TEST("CN baseline repairs a stale checksum without changing payload")
{
    struct Pokemon mon, repaired;
    u32 personality, exp;
    CreateMon(&mon, SPECIES_WOBBUFFET, 100, 12345, OTID_STRUCT_PRESET(0));
    personality = GetMonData(&mon, MON_DATA_PERSONALITY);
    exp = GetMonData(&mon, MON_DATA_EXP);
    mon.box.checksum++;
    BoxMonToMon(&mon.box, &repaired);
    EXPECT_EQ(GetMonData(&repaired, MON_DATA_SPECIES), SPECIES_WOBBUFFET);
    EXPECT_EQ(GetMonData(&repaired, MON_DATA_PERSONALITY), personality);
    EXPECT_EQ(GetMonData(&repaired, MON_DATA_EXP), exp);
    EXPECT_EQ(GetMonData(&repaired, MON_DATA_IS_EGG), FALSE);
}

TEST("CN baseline preserves explicitly marked bad eggs")
{
    struct Pokemon mon;
    CreateMon(&mon, SPECIES_WOBBUFFET, 100, 0, OTID_STRUCT_PRESET(0));
    mon.box.isBadEgg = TRUE;
    EXPECT_EQ(GetMonData(&mon, MON_DATA_IS_EGG), TRUE);
    EXPECT_EQ(GetMonData(&mon, MON_DATA_SPECIES), SPECIES_EGG);
}
```

坏蛋修复只允许修复“有效物种且仅校验和过期”的夹具，不能清除显式坏蛋或重写加密负载。

- [ ] **Step 2: 运行测试确认等效基线尚未通过**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="CN baseline"
make check TESTS="SaveBlock"
```

Expected: 恢复的中文源码若行为完整则全部通过；等效上游至少在等级 500、501 项经验表或不听话测试失败。`SaveBlock` 四项尺寸必须保持 `15568/3884/4/34144`。

- [ ] **Step 3: 仅在等效模式应用最小基线修改**

`include/constants/pokemon.h` 设置 `#define MAX_LEVEL 500`，移除 `MAX_LEVEL <= 100` 的旧静态断言。若等效上游缺少中文字符映射，先恢复中文基线的 `charmap.txt`、`include/constants/characters.h`、`graphics/fonts` 和 `src/text.c` 对应资源，使上述中文探针能编译并在消息框显示“星象记录仪”；无法取得这些源码资源时基线门禁不通过，停止后续开发而不是交付乱码或英文界面。

`src/pokemon.c` 将 `GetLevelFromMonExp` 返回值改为 `u16`，`MON_DATA_LEVEL` 读取改为按经验计算，避免扩大存档中的 `struct Pokemon`。`CreateMon`、`CreateBoxMon`、`CreateRandomMon`、`CreateRandomMonWithIVs`、`CreateMonWithIVs` 的等级形参和对应声明改为 `u16`，创建时从 501 项经验表取经验，仍不在盒子中新增等级字段。战斗用 `BattlePokemon.level`、升级前等级和摘要页等级改为 `u16`；这些是运行时结构，不得借机改动盒子、经验字段或存档块。

`CalculateMonStatsCont` 在普通宝可梦六项能力写入前统一执行：

```c
static u16 ClampMeteorBaselineStat(s32 value)
{
    if (value < 0)
        return 0;
    if (value > 999)
        return 999;
    return value;
}
```

普通能力和 HP 使用 `ClampMeteorBaselineStat(n)`；壶壶等低能力宝可梦不为负数，脱壳忍者 HP 仍固定为 1。`GetAttackerObedienceForAction` 函数体只保留 `return OBEYS;`，并删除因此不再使用的局部变量。

坏蛋修复放在 `IsBadEgg` 的校验和不一致分支：先读取已解密的物种，仅当物种大于 `SPECIES_NONE`、小于 `NUM_SPECIES` 且 `boxMon->isBadEgg` 原本为 0 时，重新计算并写回校验和，不修改任何 substruct 负载；显式 `isBadEgg=1` 仍立即返回 `TRUE`，无效物种仍走原坏蛋标记分支。

创建 `tools/generate_level500_exp_tables.py`，完整代码为：

```python
def medium_fast(n):
    return 0 if n == 0 else 1 if n == 1 else n ** 3

def fast(n):
    return 0 if n == 0 else 1 if n == 1 else 4 * n ** 3 // 5

def slow(n):
    return 0 if n == 0 else 1 if n == 1 else 5 * n ** 3 // 4

def medium_slow(n):
    return 0 if n == 0 else 1 if n == 1 else 6 * n ** 3 // 5 - 15 * n ** 2 + 100 * n - 140

def erratic(n):
    if n == 0:
        return 0
    if n == 1:
        return 1
    if n <= 50:
        return (100 - n) * n ** 3 // 50
    if n <= 68:
        return (150 - n) * n ** 3 // 100
    if n <= 98:
        return ((1911 - 10 * n) // 3) * n ** 3 // 500
    if n <= 100:
        return (160 - n) * n ** 3 // 100
    return (n ** 3 + 160 * n ** 2) // 100

def fluctuating(n):
    if n == 0:
        return 0
    if n == 1:
        return 1
    if n <= 15:
        return ((n + 1) // 3 + 24) * n ** 3 // 50
    if n <= 36:
        return (n + 14) * n ** 3 // 50
    return (n // 2 + 32) * n ** 3 // 50

growths = [('Medium Fast', medium_fast), ('Erratic', erratic), ('Fluctuating', fluctuating), ('Medium Slow', medium_slow), ('Fast', fast), ('Slow', slow)]
print('const u32 gExperienceTables[][MAX_LEVEL + 1] =')
print('{')
for name, formula in growths:
    values = [formula(n) for n in range(501)]
    assert len(values) == 501 and min(values) >= 0
    assert all(a <= b for a, b in zip(values[1:], values[2:])), name
    print(f'    {{ // {name}')
    for start in range(0, 501, 6):
        print('        ' + ', '.join(str(v) for v in values[start:start + 6]) + ',')
    print('    },')
print('}')
```

Erratic 在 100 级以上采用上述非负延伸，Fluctuating 在 36 级以上沿用原后半段公式。生成器断言每张表长度为 501、数值非负且从第 1 级起单调不减，再运行：

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 tools/generate_level500_exp_tables.py > src/data/pokemon/experience_tables.h
```

Expected: 文件包含 `const u32 gExperienceTables[][MAX_LEVEL + 1]`，Medium Fast 第 500 级为 `125000000`，不产生负经验。

- [ ] **Step 4: 运行基线与存档测试至通过**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="CN baseline"
make check TESTS="SaveBlock"
make check TESTS="Exp"
```

Expected: 全部退出码 0；存档尺寸断言不变化；六种成长曲线可访问 0～500，能力和 HP 不超过 999，无徽章的 500 级宝可梦仍服从。

- [ ] **Step 5: 对旧 ROM 做行为对照并复测旧存档**

Run: 分别用旧参照 ROM 和新构建 ROM 加载同一旧存档副本，比较队伍等级、六项能力/HP、盒子读取、换图、战斗服从和原坏蛋恢复结果。

Expected: 已确认的旧存档数据一致；等效模式在 100 级以上的公式差异必须记录为已采用的等效规则，但不能改变旧存档当前等级或造成新坏蛋。任何盒子损坏、尺寸变化或显式坏蛋被清空都阻止继续。

- [ ] **Step 6: 提交基线回归**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add test/baseline_cn.c test/save.c include/constants/pokemon.h include/constants/characters.h include/pokemon.h src/pokemon.c src/text.c src/battle_util.c src/data/pokemon/experience_tables.h tools/generate_level500_exp_tables.py charmap.txt graphics/fonts
git commit -m "fix: preserve level 500 Chinese baseline behavior"
```

Expected: 恢复模式只提交新增测试；等效模式同时提交最小实现。后续剧情任务不得再修改这些基线规则。

### Task 3: 实现纯八方向与距离档位计算

**Files:**
- Create: `$SRC/include/meteor_signals.h`
- Create: `$SRC/src/meteor_signals.c`
- Create: `$SRC/test/meteor_signals.c`

- [ ] **Step 1: 写同坐标、八方向和 6/7、14/15 边界失败测试**

```c
#include "global.h"
#include "event_data.h"
#include "meteor_signals.h"
#include "test/test.h"

static struct MeteorSignalTarget MakeTarget(s16 x, s16 y)
{
    return (struct MeteorSignalTarget) {
        .chapter = 1, .step = 0, .mapId = MAP_MOSSDEEP_CITY,
        .x = x, .y = y, .discoveredFlag = FLAG_TEMP_1,
        .archiveId = 0,
    };
}

TEST("Meteor signals calculate same tile and all eight directions")
{
    struct MeteorSignalTarget target = MakeTarget(10, 10);
    struct MeteorSignalResult result;
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 10, 10);
    EXPECT_EQ(result.direction, METEOR_DIR_HERE);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 10, 4);
    EXPECT_EQ(result.direction, METEOR_DIR_SOUTH);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 4, 4);
    EXPECT_EQ(result.direction, METEOR_DIR_SOUTHEAST);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 4, 10);
    EXPECT_EQ(result.direction, METEOR_DIR_EAST);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 4, 16);
    EXPECT_EQ(result.direction, METEOR_DIR_NORTHEAST);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 10, 16);
    EXPECT_EQ(result.direction, METEOR_DIR_NORTH);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 16, 16);
    EXPECT_EQ(result.direction, METEOR_DIR_NORTHWEST);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 16, 10);
    EXPECT_EQ(result.direction, METEOR_DIR_WEST);
    result = MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 16, 4);
    EXPECT_EQ(result.direction, METEOR_DIR_SOUTHWEST);
}

TEST("Meteor signals use Chebyshev distance boundaries")
{
    struct MeteorSignalTarget target = MakeTarget(20, 20);
    EXPECT_EQ(MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 14, 14).strength, METEOR_STRENGTH_NEAR);
    EXPECT_EQ(MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 13, 20).strength, METEOR_STRENGTH_MEDIUM);
    EXPECT_EQ(MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 6, 20).strength, METEOR_STRENGTH_MEDIUM);
    EXPECT_EQ(MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 5, 20).strength, METEOR_STRENGTH_FAR);
    EXPECT_EQ(MeteorSignals_Calculate(&target, MAP_MOSSDEEP_CITY, 20, 14).strength, METEOR_STRENGTH_NEAR);
}

TEST("Meteor signals reject a different map without exposing direction")
{
    struct MeteorSignalTarget target = MakeTarget(10, 10);
    struct MeteorSignalResult result = MeteorSignals_Calculate(&target, MAP_FALLARBOR_TOWN, 10, 10);
    EXPECT_EQ(result.status, METEOR_SIGNAL_WRONG_MAP);
    EXPECT_EQ(result.direction, METEOR_DIR_HERE);
    EXPECT_EQ(result.strength, METEOR_STRENGTH_FAR);
}
```

- [ ] **Step 2: 编译并确认接口尚不存在**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Meteor signals"
```

Expected: 编译失败，错误指出 `meteor_signals.h` 或相关类型/函数不存在；不要在失败前实现函数。

- [ ] **Step 3: 添加公共类型和最小纯计算实现**

```c
#ifndef GUARD_METEOR_SIGNALS_H
#define GUARD_METEOR_SIGNALS_H

#include "global.h"

enum MeteorSignalStatus {
    METEOR_SIGNAL_OK,
    METEOR_SIGNAL_INACTIVE,
    METEOR_SIGNAL_NONE,
    METEOR_SIGNAL_WRONG_MAP,
    METEOR_SIGNAL_ALREADY_FOUND,
};
enum MeteorSignalDirection {
    METEOR_DIR_HERE, METEOR_DIR_NORTH, METEOR_DIR_NORTHEAST,
    METEOR_DIR_EAST, METEOR_DIR_SOUTHEAST, METEOR_DIR_SOUTH,
    METEOR_DIR_SOUTHWEST, METEOR_DIR_WEST, METEOR_DIR_NORTHWEST,
};
enum MeteorSignalStrength { METEOR_STRENGTH_NEAR, METEOR_STRENGTH_MEDIUM, METEOR_STRENGTH_FAR };

enum MeteorTargetId {
    METEOR_TARGET_C1_DATA_PAD,
    METEOR_TARGET_C1_WHITE_ROCK,
    METEOR_TARGET_C2_COZMO_RECORD,
    METEOR_TARGET_C2_METEOR_FRAGMENT,
    METEOR_TARGET_C3_GENERATOR,
    METEOR_TARGET_C3_CHIMNEY,
    METEOR_TARGET_C4_DECK,
    METEOR_TARGET_C4_UNDERWATER1,
    METEOR_TARGET_C4_UNDERWATER2,
    METEOR_TARGET_C5_DATA_PAD,
    METEOR_TARGET_C5_WHITE_ROCK,
    METEOR_TARGET_C5_SOOTOPOLIS,
    METEOR_TARGET_C6_1F,
    METEOR_TARGET_C6_3F,
    METEOR_TARGET_C6_5F,
    METEOR_TARGET_C6_DEOXYS,
    METEOR_TARGET_COUNT,
};
enum MeteorArchiveId {
    METEOR_ARCHIVE_C1_DATA_PAD = METEOR_TARGET_C1_DATA_PAD,
    METEOR_ARCHIVE_C1_WHITE_ROCK = METEOR_TARGET_C1_WHITE_ROCK,
    METEOR_ARCHIVE_C2_COZMO_RECORD = METEOR_TARGET_C2_COZMO_RECORD,
    METEOR_ARCHIVE_C2_METEOR_FRAGMENT = METEOR_TARGET_C2_METEOR_FRAGMENT,
    METEOR_ARCHIVE_C3_GENERATOR = METEOR_TARGET_C3_GENERATOR,
    METEOR_ARCHIVE_C3_CHIMNEY = METEOR_TARGET_C3_CHIMNEY,
    METEOR_ARCHIVE_C4_DECK = METEOR_TARGET_C4_DECK,
    METEOR_ARCHIVE_C4_UNDERWATER1 = METEOR_TARGET_C4_UNDERWATER1,
    METEOR_ARCHIVE_C4_UNDERWATER2 = METEOR_TARGET_C4_UNDERWATER2,
    METEOR_ARCHIVE_C5_DATA_PAD = METEOR_TARGET_C5_DATA_PAD,
    METEOR_ARCHIVE_C5_WHITE_ROCK = METEOR_TARGET_C5_WHITE_ROCK,
    METEOR_ARCHIVE_C5_SOOTOPOLIS = METEOR_TARGET_C5_SOOTOPOLIS,
    METEOR_ARCHIVE_C6_1F = METEOR_TARGET_C6_1F,
    METEOR_ARCHIVE_C6_3F = METEOR_TARGET_C6_3F,
    METEOR_ARCHIVE_C6_5F = METEOR_TARGET_C6_5F,
    METEOR_ARCHIVE_C6_DEOXYS = METEOR_TARGET_C6_DEOXYS,
    METEOR_ARCHIVE_C1_COMPLETE = METEOR_TARGET_COUNT,
    METEOR_ARCHIVE_C2_COMPLETE,
    METEOR_ARCHIVE_C3_COMPLETE,
    METEOR_ARCHIVE_C4_COMPLETE,
    METEOR_ARCHIVE_C5_COMPLETE,
    METEOR_ARCHIVE_C6_COMPLETE,
    METEOR_ARCHIVE_COUNT,
};

struct MeteorSignalTarget {
    u16 chapter, step, mapId;
    s16 x, y;
    u16 discoveredFlag;
    u16 archiveId;
};
struct MeteorSignalResult {
    enum MeteorSignalStatus status;
    enum MeteorSignalDirection direction;
    enum MeteorSignalStrength strength;
};

extern const struct MeteorSignalTarget gMeteorSignalTargets[];
extern const u16 gMeteorSignalTargetCount;
const struct MeteorSignalTarget *MeteorSignals_FindTarget(u16 chapter, u16 step);
struct MeteorSignalResult MeteorSignals_Calculate(const struct MeteorSignalTarget *target, u16 mapId, s16 x, s16 y);
struct MeteorSignalResult MeteorSignals_GetCurrent(u16 chapter, u16 step, u16 mapId, s16 x, s16 y);
u16 MeteorSignals_TargetCountForChapter(u16 chapter);
#endif
```

`MeteorSignals_Calculate` 使用以下完整实现，不读写变量、标志、背包或消息框：

```c
struct MeteorSignalResult MeteorSignals_Calculate(const struct MeteorSignalTarget *target, u16 mapId, s16 x, s16 y)
{
    struct MeteorSignalResult result = {
        .status = METEOR_SIGNAL_OK,
        .direction = METEOR_DIR_HERE,
        .strength = METEOR_STRENGTH_FAR,
    };
    s32 dx, dy, ax, ay, distance;
    if (target == NULL)
    {
        result.status = METEOR_SIGNAL_NONE;
        return result;
    }
    if (target->mapId != mapId)
    {
        result.status = METEOR_SIGNAL_WRONG_MAP;
        return result;
    }
    dx = (s32)target->x - x;
    dy = (s32)target->y - y;
    ax = ABS(dx);
    ay = ABS(dy);
    distance = max(ax, ay);
    if (distance <= 6)
        result.strength = METEOR_STRENGTH_NEAR;
    else if (distance <= 14)
        result.strength = METEOR_STRENGTH_MEDIUM;
    if (dx > 0 && dy < 0)
        result.direction = METEOR_DIR_NORTHEAST;
    else if (dx > 0 && dy > 0)
        result.direction = METEOR_DIR_SOUTHEAST;
    else if (dx < 0 && dy < 0)
        result.direction = METEOR_DIR_NORTHWEST;
    else if (dx < 0 && dy > 0)
        result.direction = METEOR_DIR_SOUTHWEST;
    else if (dx > 0)
        result.direction = METEOR_DIR_EAST;
    else if (dx < 0)
        result.direction = METEOR_DIR_WEST;
    else if (dy < 0)
        result.direction = METEOR_DIR_NORTH;
    else if (dy > 0)
        result.direction = METEOR_DIR_SOUTH;
    return result;
}
```

距离为横向与纵向差值绝对值的较大者，0～6 为近、7～14 为中、15 起为远；`dy<0` 对应目标在北方。

- [ ] **Step 4: 运行纯定位测试**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Meteor signals"
```

Expected: 同坐标、八方向、四侧边界和错误地图全部通过。

- [ ] **Step 5: 提交纯计算模块**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add include/meteor_signals.h src/meteor_signals.c test/meteor_signals.c
git commit -m "feat: add meteor signal direction calculations"
```

### Task 4: 配置 16 个固定目标并验证开放规则

**Files:**
- Modify: `$SRC/include/constants/vars.h`
- Modify: `$SRC/include/constants/flags.h`
- Modify: `$SRC/src/meteor_signals.c`
- Test: `$SRC/test/meteor_signals.c`

- [ ] **Step 1: 写目标筛选失败测试**

```c
TEST("Meteor signals expose only the exact chapter and step")
{
    const struct MeteorSignalTarget *target;
    target = MeteorSignals_FindTarget(1, 0);
    EXPECT(target != NULL);
    EXPECT_EQ(target->archiveId, METEOR_ARCHIVE_C1_DATA_PAD);
    EXPECT_EQ(MeteorSignals_FindTarget(1, 1)->archiveId, METEOR_ARCHIVE_C1_WHITE_ROCK);
    EXPECT(MeteorSignals_FindTarget(1, 2) == NULL);
    EXPECT(MeteorSignals_FindTarget(0, 0) == NULL);
    EXPECT(MeteorSignals_FindTarget(7, 0) == NULL);
    EXPECT_EQ(MeteorSignals_TargetCountForChapter(1), 2);
    EXPECT_EQ(MeteorSignals_TargetCountForChapter(2), 2);
    EXPECT_EQ(MeteorSignals_TargetCountForChapter(3), 2);
    EXPECT_EQ(MeteorSignals_TargetCountForChapter(4), 3);
    EXPECT_EQ(MeteorSignals_TargetCountForChapter(5), 3);
    EXPECT_EQ(MeteorSignals_TargetCountForChapter(6), 4);
}

TEST("Meteor signals report inactive and discovered states without mutation")
{
    struct MeteorSignalResult result;
    VarSet(VAR_METEOR_STEP, 0);
    result = MeteorSignals_GetCurrent(0, 0, MAP_MOSSDEEP_CITY_SPACE_CENTER_1F, 2, 5);
    EXPECT_EQ(result.status, METEOR_SIGNAL_INACTIVE);
    result = MeteorSignals_GetCurrent(1, 2, MAP_MOSSDEEP_CITY_SPACE_CENTER_1F, 2, 5);
    EXPECT_EQ(result.status, METEOR_SIGNAL_NONE);
    FlagSet(FLAG_METEOR_DISCOVERED_C1_DATA_PAD);
    result = MeteorSignals_GetCurrent(1, 0, MAP_MOSSDEEP_CITY_SPACE_CENTER_1F, 2, 5);
    EXPECT_EQ(result.status, METEOR_SIGNAL_ALREADY_FOUND);
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
    FlagClear(FLAG_METEOR_DISCOVERED_C1_DATA_PAD);
}
```

- [ ] **Step 2: 运行并确认静态表缺失导致失败**

Run: `cd /workspace/pokeemerald-expansion-cn && make check TESTS="Meteor signals expose"`

Expected: 编译或链接失败，指出目标表和筛选函数尚未定义。

- [ ] **Step 3: 分配常量并录入完整目标表**

将 `VAR_UNUSED_0x40F7/F8` 重命名为 `VAR_METEOR_CHAPTER/STEP`。`flags.h` 用以下固定分配替换同一区间的 UNUSED 名称：

```c
#define FLAG_METEOR_STARTED                       0x264
#define FLAG_METEOR_DISCOVERED_C1_DATA_PAD        0x265
#define FLAG_METEOR_DISCOVERED_C1_WHITE_ROCK      0x266
#define FLAG_METEOR_DISCOVERED_C2_COZMO_RECORD    0x267
#define FLAG_METEOR_DISCOVERED_C2_METEOR_FRAGMENT 0x268
#define FLAG_METEOR_DISCOVERED_C3_GENERATOR       0x269
#define FLAG_METEOR_DISCOVERED_C3_CHIMNEY         0x26A
#define FLAG_METEOR_DISCOVERED_C4_DECK            0x26B
#define FLAG_METEOR_DISCOVERED_C4_UNDERWATER1     0x26C
#define FLAG_METEOR_DISCOVERED_C4_UNDERWATER2     0x26D
#define FLAG_METEOR_DISCOVERED_C5_DATA_PAD        0x26E
#define FLAG_METEOR_DISCOVERED_C5_WHITE_ROCK      0x26F
#define FLAG_METEOR_DISCOVERED_C5_SOOTOPOLIS      0x270
#define FLAG_METEOR_DISCOVERED_C6_1F              0x271
#define FLAG_METEOR_DISCOVERED_C6_3F              0x272
#define FLAG_METEOR_DISCOVERED_C6_5F              0x273
#define FLAG_METEOR_DISCOVERED_C6_DEOXYS          0x274
#define FLAG_HIDE_METEOR_DEOXYS                   0x275
#define FLAG_HIDE_METEOR_STEVEN                   0x276
```

`src/meteor_signals.c` 录入完整表和筛选函数：

```c
const struct MeteorSignalTarget gMeteorSignalTargets[METEOR_TARGET_COUNT] =
{
    [METEOR_TARGET_C1_DATA_PAD] = {1, 0, MAP_MOSSDEEP_CITY_SPACE_CENTER_1F, 2, 5, FLAG_METEOR_DISCOVERED_C1_DATA_PAD, METEOR_ARCHIVE_C1_DATA_PAD},
    [METEOR_TARGET_C1_WHITE_ROCK] = {1, 1, MAP_MOSSDEEP_CITY, 57, 21, FLAG_METEOR_DISCOVERED_C1_WHITE_ROCK, METEOR_ARCHIVE_C1_WHITE_ROCK},
    [METEOR_TARGET_C2_COZMO_RECORD] = {2, 0, MAP_FALLARBOR_TOWN_COZMOS_HOUSE, 6, 4, FLAG_METEOR_DISCOVERED_C2_COZMO_RECORD, METEOR_ARCHIVE_C2_COZMO_RECORD},
    [METEOR_TARGET_C2_METEOR_FRAGMENT] = {2, 1, MAP_METEOR_FALLS_1F_1R, 13, 23, FLAG_METEOR_DISCOVERED_C2_METEOR_FRAGMENT, METEOR_ARCHIVE_C2_METEOR_FRAGMENT},
    [METEOR_TARGET_C3_GENERATOR] = {3, 0, MAP_NEW_MAUVILLE_INSIDE, 33, 3, FLAG_METEOR_DISCOVERED_C3_GENERATOR, METEOR_ARCHIVE_C3_GENERATOR},
    [METEOR_TARGET_C3_CHIMNEY] = {3, 1, MAP_MT_CHIMNEY, 14, 6, FLAG_METEOR_DISCOVERED_C3_CHIMNEY, METEOR_ARCHIVE_C3_CHIMNEY},
    [METEOR_TARGET_C4_DECK] = {4, 0, MAP_ABANDONED_SHIP_DECK, 13, 6, FLAG_METEOR_DISCOVERED_C4_DECK, METEOR_ARCHIVE_C4_DECK},
    [METEOR_TARGET_C4_UNDERWATER1] = {4, 1, MAP_ABANDONED_SHIP_UNDERWATER1, 5, 5, FLAG_METEOR_DISCOVERED_C4_UNDERWATER1, METEOR_ARCHIVE_C4_UNDERWATER1},
    [METEOR_TARGET_C4_UNDERWATER2] = {4, 2, MAP_ABANDONED_SHIP_UNDERWATER2, 5, 3, FLAG_METEOR_DISCOVERED_C4_UNDERWATER2, METEOR_ARCHIVE_C4_UNDERWATER2},
    [METEOR_TARGET_C5_DATA_PAD] = {5, 0, MAP_MOSSDEEP_CITY_SPACE_CENTER_1F, 2, 5, FLAG_METEOR_DISCOVERED_C5_DATA_PAD, METEOR_ARCHIVE_C5_DATA_PAD},
    [METEOR_TARGET_C5_WHITE_ROCK] = {5, 1, MAP_MOSSDEEP_CITY, 57, 21, FLAG_METEOR_DISCOVERED_C5_WHITE_ROCK, METEOR_ARCHIVE_C5_WHITE_ROCK},
    [METEOR_TARGET_C5_SOOTOPOLIS] = {5, 2, MAP_SOOTOPOLIS_CITY, 31, 32, FLAG_METEOR_DISCOVERED_C5_SOOTOPOLIS, METEOR_ARCHIVE_C5_SOOTOPOLIS},
    [METEOR_TARGET_C6_1F] = {6, 0, MAP_SKY_PILLAR_1F, 6, 11, FLAG_METEOR_DISCOVERED_C6_1F, METEOR_ARCHIVE_C6_1F},
    [METEOR_TARGET_C6_3F] = {6, 1, MAP_SKY_PILLAR_3F, 7, 5, FLAG_METEOR_DISCOVERED_C6_3F, METEOR_ARCHIVE_C6_3F},
    [METEOR_TARGET_C6_5F] = {6, 2, MAP_SKY_PILLAR_5F, 7, 5, FLAG_METEOR_DISCOVERED_C6_5F, METEOR_ARCHIVE_C6_5F},
    [METEOR_TARGET_C6_DEOXYS] = {6, 3, MAP_SKY_PILLAR_TOP, 14, 8, FLAG_METEOR_DISCOVERED_C6_DEOXYS, METEOR_ARCHIVE_C6_DEOXYS},
};
const u16 gMeteorSignalTargetCount = ARRAY_COUNT(gMeteorSignalTargets);

const struct MeteorSignalTarget *MeteorSignals_FindTarget(u16 chapter, u16 step)
{
    for (u16 i = 0; i < gMeteorSignalTargetCount; i++)
        if (gMeteorSignalTargets[i].chapter == chapter && gMeteorSignalTargets[i].step == step)
            return &gMeteorSignalTargets[i];
    return NULL;
}

struct MeteorSignalResult MeteorSignals_GetCurrent(u16 chapter, u16 step, u16 mapId, s16 x, s16 y)
{
    const struct MeteorSignalTarget *target;
    struct MeteorSignalResult result;
    if (chapter == 0 || chapter > 6)
        return (struct MeteorSignalResult) {METEOR_SIGNAL_INACTIVE, METEOR_DIR_HERE, METEOR_STRENGTH_FAR};
    target = MeteorSignals_FindTarget(chapter, step);
    result = MeteorSignals_Calculate(target, mapId, x, y);
    if (result.status == METEOR_SIGNAL_OK && FlagGet(target->discoveredFlag))
        result.status = METEOR_SIGNAL_ALREADY_FOUND;
    return result;
}

u16 MeteorSignals_TargetCountForChapter(u16 chapter)
{
    u16 count = 0;
    for (u16 i = 0; i < gMeteorSignalTargetCount; i++)
        count += gMeteorSignalTargets[i].chapter == chapter;
    return count;
}
```

步骤增加后旧目标自然不再是当前目标，不另设重复完成计数。目标已发现但必要战斗尚未完成时仍属于当前步骤，记录仪返回 `ALREADY_FOUND` 并引导回到可见事件。

- [ ] **Step 4: 验证表顺序、坐标常量和状态不变性**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Meteor signals"
```

Expected: 目标筛选、章节目标数和重复读取测试全部通过；此阶段只验证 C 配置，不要求尚未接入的地图背景事件提前存在。

- [ ] **Step 5: 提交静态配置**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add include/constants/vars.h include/constants/flags.h include/meteor_signals.h src/meteor_signals.c test/meteor_signals.c
git commit -m "feat: configure ordered meteor signal targets"
```

### Task 5: 实现幂等章节状态、战斗重试和读档显隐

**Files:**
- Create: `$SRC/include/meteor_story.h`
- Create: `$SRC/src/meteor_story.c`
- Create: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写开场门禁、幂等推进和顺序失败测试**

```c
#include "global.h"
#include "event_data.h"
#include "meteor_signals.h"
#include "meteor_story.h"
#include "test/test.h"

TEST("Meteor story starts only after Hall of Fame")
{
    VarSet(VAR_METEOR_CHAPTER, 0);
    FlagClear(FLAG_METEOR_STARTED);
    FlagClear(FLAG_SYS_GAME_CLEAR);
    EXPECT_EQ(MeteorStory_StartStory(), METEOR_START_NOT_CLEARED);
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 0);
    FlagSet(FLAG_SYS_GAME_CLEAR);
    EXPECT_EQ(MeteorStory_StartStory(), METEOR_START_STARTED);
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 1);
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
    EXPECT(FlagGet(FLAG_METEOR_STARTED));
    EXPECT_EQ(MeteorStory_StartStory(), METEOR_START_ALREADY);
}

TEST("Meteor story discovery and completion are idempotent")
{
    VarSet(VAR_METEOR_CHAPTER, 1);
    VarSet(VAR_METEOR_STEP, 0);
    FlagClear(FLAG_METEOR_DISCOVERED_C1_DATA_PAD);
    EXPECT(MeteorStory_Discover(METEOR_TARGET_C1_DATA_PAD));
    EXPECT(FlagGet(FLAG_METEOR_DISCOVERED_C1_DATA_PAD));
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
    EXPECT(MeteorStory_Discover(METEOR_TARGET_C1_DATA_PAD));
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
    EXPECT(MeteorStory_CompleteTarget(METEOR_TARGET_C1_DATA_PAD));
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 1);
    EXPECT(!MeteorStory_CompleteTarget(METEOR_TARGET_C1_DATA_PAD));
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 1);
}

TEST("Meteor story rejects future targets and early chapter completion")
{
    VarSet(VAR_METEOR_CHAPTER, 1);
    VarSet(VAR_METEOR_STEP, 0);
    EXPECT(!MeteorStory_Discover(METEOR_TARGET_C2_COZMO_RECORD));
    EXPECT(!MeteorStory_CompleteChapter(1));
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 1);
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
}

TEST("Meteor story failed battle leaves discovered target retryable")
{
    VarSet(VAR_METEOR_CHAPTER, 1);
    VarSet(VAR_METEOR_STEP, 1);
    FlagClear(FLAG_METEOR_DISCOVERED_C1_WHITE_ROCK);
    EXPECT(MeteorStory_Discover(METEOR_TARGET_C1_WHITE_ROCK));
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 1);
    EXPECT(FlagGet(FLAG_METEOR_DISCOVERED_C1_WHITE_ROCK));
    EXPECT(MeteorStory_CompleteTarget(METEOR_TARGET_C1_WHITE_ROCK));
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 2);
    EXPECT(MeteorStory_CompleteChapter(1));
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 2);
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
}
```

- [ ] **Step 2: 运行并确认状态接口缺失**

Run: `cd /workspace/pokeemerald-expansion-cn && make check TESTS="Meteor story"`

Expected: 编译或链接失败，指出 `meteor_story.h`、开场或推进接口不存在。

- [ ] **Step 3: 实现唯一章节控制模块**

```c
#ifndef GUARD_METEOR_STORY_H
#define GUARD_METEOR_STORY_H
#include "global.h"
enum MeteorStartResult {
    METEOR_START_STARTED,
    METEOR_START_ALREADY,
    METEOR_START_NOT_CLEARED,
    METEOR_START_BAG_FULL,
};
enum MeteorStartResult MeteorStory_StartStory(void);
bool32 MeteorStory_Discover(u16 targetId);
bool32 MeteorStory_CompleteTarget(u16 targetId);
bool32 MeteorStory_CompleteChapter(u16 chapter);
void MeteorStory_UpdateMapVisibility(u16 mapId);
void MeteorStory_Start(void);
void MeteorStory_DiscoverTarget(void);
void MeteorStory_CompleteTargetSpecial(void);
void MeteorStory_CompleteChapterSpecial(void);
void MeteorStory_UpdateCurrentMapVisibility(void);
#endif
```

`StartStory` 在本任务先只实现章节门禁：章节非 0 返回 `METEOR_START_ALREADY`，未设置 `FLAG_SYS_GAME_CLEAR` 返回 `METEOR_START_NOT_CLEARED`，否则设置开始标志、章节 1 和步骤 0。Task 6 再增加记录仪发放及背包失败结果；本任务不引用新道具，保持模块可以独立编译和测试。

`Discover` 检查 ID 小于 16、目标章节/步骤等于当前值；已发现时直接返回 `TRUE`，否则只设置发现标志。`CompleteTarget` 要求同一当前目标且已发现，然后只把步骤加 1。`CompleteChapter` 要求当前章节等于参数且步骤等于该章目标数，再设置 `chapter+1` 和步骤 0；它不接受强制跳章参数，也不发放奖励。

`UpdateMapVisibility` 对流星瀑布：仅章节 2、步骤 1 时清除 `FLAG_HIDE_METEOR_STEVEN`，其他情况设置；同一步骤清除原索兰斯隐藏标志，章节 3 起恢复原隐藏。对索兰斯家：章节 2/步骤 0 和章节 3 起显示家中索兰斯，章节 2/步骤 1 隐藏，章节 0/1 保持原标志。对琉璃市：章节 4/步骤 3 和章节 5/步骤 2 清除米可利隐藏标志。对天空之柱顶层：仅章节 6、步骤 3 时清除 `FLAG_HIDE_METEOR_DEOXYS`，其他情况设置。special 包装函数从 `gSpecialVar_0x8004` 取目标/章节，把布尔返回值放入 `gSpecialVar_Result`；地图显隐包装从 `gSaveBlock1Ptr->location.mapGroup/mapNum` 组成 `mapId`。

- [ ] **Step 4: 加入六个完整章节转换测试和显隐测试**

```c
TEST("Meteor story completes all sixteen targets in one ordered path")
{
    VarSet(VAR_METEOR_CHAPTER, 1);
    VarSet(VAR_METEOR_STEP, 0);
    for (u16 i = 0; i < METEOR_TARGET_COUNT; i++)
        FlagClear(gMeteorSignalTargets[i].discoveredFlag);
    for (u16 i = 0; i < METEOR_TARGET_COUNT; i++)
    {
        const struct MeteorSignalTarget *target = &gMeteorSignalTargets[i];
        EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), target->chapter);
        EXPECT_EQ(VarGet(VAR_METEOR_STEP), target->step);
        EXPECT(MeteorStory_Discover(i));
        EXPECT(MeteorStory_CompleteTarget(i));
        if (target->step + 1 == MeteorSignals_TargetCountForChapter(target->chapter))
            EXPECT(MeteorStory_CompleteChapter(target->chapter));
    }
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 7);
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
    EXPECT(!MeteorStory_CompleteChapter(6));
}

TEST("Meteor story map visibility is restored from chapter and step")
{
    VarSet(VAR_METEOR_CHAPTER, 2);
    VarSet(VAR_METEOR_STEP, 1);
    MeteorStory_UpdateMapVisibility(MAP_METEOR_FALLS_1F_1R);
    EXPECT(!FlagGet(FLAG_HIDE_METEOR_STEVEN));
    EXPECT(!FlagGet(FLAG_HIDE_METEOR_FALLS_1F_1R_COZMO));
    MeteorStory_UpdateMapVisibility(MAP_FALLARBOR_TOWN_COZMOS_HOUSE);
    EXPECT(FlagGet(FLAG_HIDE_FALLARBOR_HOUSE_PROF_COZMO));
    VarSet(VAR_METEOR_CHAPTER, 6);
    VarSet(VAR_METEOR_STEP, 3);
    MeteorStory_UpdateMapVisibility(MAP_SKY_PILLAR_TOP);
    EXPECT(!FlagGet(FLAG_HIDE_METEOR_DEOXYS));
    VarSet(VAR_METEOR_CHAPTER, 7);
    VarSet(VAR_METEOR_STEP, 0);
    MeteorStory_UpdateMapVisibility(MAP_SKY_PILLAR_TOP);
    EXPECT(FlagGet(FLAG_HIDE_METEOR_DEOXYS));
}
```

这些测试直接读写持久变量和标志以模拟读档恢复，不依赖对象事件已加载。另对家中索兰斯、瀑布索兰斯和米可利在章节 0/1、章节 2 两步、章节 3 起、章节 4/步骤 3、章节 5/步骤 2 的显隐分别断言，防止旧存档原标志使必要 NPC 消失。

- [ ] **Step 5: 运行状态与尺寸回归**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Meteor"
make check TESTS="SaveBlock"
```

Expected: 全部通过；连续发现/完成不重复计数，未来目标不能提前完成，战败前发现状态可重试，存档尺寸不变。

- [ ] **Step 6: 提交章节控制**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add include/meteor_story.h src/meteor_story.c test/meteor_story.c
git commit -m "feat: add persistent meteor chapter progression"
```

### Task 6: 接入唯一新道具和四功能记录仪菜单

**Files:**
- Modify: `$SRC/include/constants/items.h`, `$SRC/src/data/items.h`, `$SRC/include/item_use.h`, `$SRC/src/item_use.c`
- Modify: `$SRC/src/meteor_story.c`, `$SRC/test/meteor_story.c`
- Modify: `$SRC/data/specials.inc`, `$SRC/data/event_scripts.s`, `$SRC/include/event_scripts.h`
- Create: `$SRC/include/meteor_recorder.h`, `$SRC/src/meteor_recorder.c`, `$SRC/data/scripts/meteor_recorder.inc`, `$SRC/data/scripts/meteor_story.inc`
- Create: `$SRC/test/meteor_recorder.c`

- [ ] **Step 1: 写道具、文本权限和错误反馈失败测试**

```c
#include "global.h"
#include "event_data.h"
#include "item.h"
#include "item_use.h"
#include "meteor_recorder.h"
#include "meteor_signals.h"
#include "meteor_story.h"
#include "string_util.h"
#include "test/test.h"

TEST("Meteor recorder is the only appended key item")
{
    EXPECT_EQ(ITEM_GLIMMORANITE, 873);
    EXPECT_EQ(ITEM_STAR_RECORDER, 874);
    EXPECT_EQ(GetItemPocket(ITEM_STAR_RECORDER), POCKET_KEY_ITEMS);
    EXPECT_EQ(GetItemImportance(ITEM_STAR_RECORDER), 1);
    EXPECT_EQ(GetItemFieldFunc(ITEM_STAR_RECORDER), ItemUseOutOfBattle_StarRecorder);
}

TEST("Meteor recorder opening grants exactly one item")
{
    VarSet(VAR_METEOR_CHAPTER, 0);
    FlagClear(FLAG_METEOR_STARTED);
    FlagSet(FLAG_SYS_GAME_CLEAR);
    ClearBag();
    RemoveBagItem(ITEM_STAR_RECORDER, 1);
    EXPECT_EQ(MeteorStory_StartStory(), METEOR_START_STARTED);
    EXPECT(CheckBagHasItem(ITEM_STAR_RECORDER, 1));
    EXPECT_EQ(MeteorStory_StartStory(), METEOR_START_ALREADY);
    EXPECT(!CheckBagHasItem(ITEM_STAR_RECORDER, 2));
}

TEST("Meteor recorder wrong use buffers explicit feedback without progress")
{
    VarSet(VAR_METEOR_CHAPTER, 0);
    VarSet(VAR_METEOR_STEP, 0);
    gSaveBlock1Ptr->location.mapGroup = MAP_GROUP(MAP_LITTLEROOT_TOWN);
    gSaveBlock1Ptr->location.mapNum = MAP_NUM(MAP_LITTLEROOT_TOWN);
    MeteorRecorder_BufferSignal();
    EXPECT_EQ(gSpecialVar_Result, METEOR_SIGNAL_INACTIVE);
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 0);
    VarSet(VAR_METEOR_CHAPTER, 1);
    MeteorRecorder_BufferSignal();
    EXPECT_EQ(gSpecialVar_Result, METEOR_SIGNAL_WRONG_MAP);
    EXPECT_EQ(VarGet(VAR_METEOR_STEP), 0);
}

TEST("Meteor recorder hides unknown archives and reveals discoveries")
{
    u16 count;
    VarSet(VAR_METEOR_CHAPTER, 1);
    for (u16 i = 0; i < METEOR_TARGET_COUNT; i++)
        FlagClear(gMeteorSignalTargets[i].discoveredFlag);
    FlagClear(FLAG_METEOR_DISCOVERED_C1_DATA_PAD);
    MeteorRecorder_GetArchiveCount();
    count = gSpecialVar_Result;
    EXPECT_EQ(count, 0);
    gSpecialVar_0x8004 = 0;
    MeteorRecorder_BufferArchive();
    EXPECT_EQ(gSpecialVar_Result, FALSE);
    FlagSet(FLAG_METEOR_DISCOVERED_C1_DATA_PAD);
    MeteorRecorder_GetArchiveCount();
    EXPECT_EQ(gSpecialVar_Result, 1);
    gSpecialVar_0x8004 = 0;
    MeteorRecorder_BufferArchive();
    EXPECT_EQ(gSpecialVar_Result, TRUE);
    EXPECT(gStringVar4[0] != EOS);
}
```

- [ ] **Step 2: 运行确认新道具和记录仪接口缺失**

Run: `cd /workspace/pokeemerald-expansion-cn && make check TESTS="Meteor recorder"`

Expected: 编译失败，指出 `ITEM_STAR_RECORDER` 和记录仪接口不存在。

- [ ] **Step 3: 追加道具定义和背包入口**

在 `ITEM_GLIMMORANITE = 873` 后、`ITEMS_COUNT` 前加入 `ITEM_STAR_RECORDER = 874`。`src/data/items.h` 增加：

```c
[ITEM_STAR_RECORDER] =
{
    .name = ITEM_NAME("星象记录仪"),
    .price = 0,
    .description = COMPOUND_STRING("记录深空信号，\n可定位、查看任务、\n档案和现场提示。"),
    .importance = 1,
    .pocket = POCKET_KEY_ITEMS,
    .type = ITEM_USE_FIELD,
    .fieldUseFunc = ItemUseOutOfBattle_StarRecorder,
    .iconPic = gItemIcon_DowsingMachine,
    .iconPalette = gItemIconPalette_DowsingMachine,
},
```

复用既有探测仪图标，不新增第二件工具或图鉴道具。`item_use.c` 仿照 Town Map：回调中 `LockPlayerFieldControls()`、`ScriptContext_SetupScript(MeteorRecorder_EventScript_Open)`、`DestroyTask(taskId)`；背包使用时设置字段回调并关闭背包，登记使用时直接切换到该回调。声明加入 `item_use.h`，脚本声明加入 `event_scripts.h`。

扩展 Task 5 的 `StartStory`：已开始时先返回 `METEOR_START_ALREADY`；未通关仍返回 `METEOR_START_NOT_CLEARED`；首次开始时，只有已有记录仪或 `AddBagItem(ITEM_STAR_RECORDER,1)` 成功才设置开始标志、章节 1 和步骤 0，否则返回 `METEOR_START_BAG_FULL` 且不改变剧情状态。在 `test/meteor_recorder.c` 加入：

```c
TEST("Meteor recorder full key item pocket leaves story unstarted")
{
    ClearBag();
    VarSet(VAR_METEOR_CHAPTER, 0);
    VarSet(VAR_METEOR_STEP, 0);
    FlagClear(FLAG_METEOR_STARTED);
    FlagSet(FLAG_SYS_GAME_CLEAR);
    while (CheckBagHasSpace(ITEM_OLD_SEA_MAP, MAX_BAG_ITEM_CAPACITY))
        EXPECT(AddBagItem(ITEM_OLD_SEA_MAP, MAX_BAG_ITEM_CAPACITY));
    EXPECT(!CheckBagHasItem(ITEM_STAR_RECORDER, 1));
    EXPECT_EQ(MeteorStory_StartStory(), METEOR_START_BAG_FULL);
    EXPECT_EQ(VarGet(VAR_METEOR_CHAPTER), 0);
    EXPECT(!FlagGet(FLAG_METEOR_STARTED));
    ClearBag();
}
```

- [ ] **Step 4: 实现文本缓冲与 22 条档案权限**

`include/meteor_recorder.h` 固定以下 special 接口，均从 `gSpecialVar_0x8004` 读取可选序号并写 `gSpecialVar_Result`，这样脚本和 C 测试使用同一名称：

```c
#ifndef GUARD_METEOR_RECORDER_H
#define GUARD_METEOR_RECORDER_H
void MeteorRecorder_BufferSignal(void);
void MeteorRecorder_BufferTask(void);
void MeteorRecorder_BufferHint(void);
void MeteorRecorder_GetArchiveCount(void);
void MeteorRecorder_BufferArchive(void);
#endif
```

`src/meteor_recorder.c` 建立 16 个 `MeteorRecorderPage`，每页固定包含当前任务、三级提示和发现档案。任务依次为：读取数据台、调查白岩、查阅历史记录、分析瀑布碎片、检查新紫堇、关闭烟囱山装置、海面测向、水下追踪、回收水下碎片、重建轨道、海滩复测、琉璃校准、调查一层裂隙、读取三层刻痕、五层校准、顶层接触。三级提示分别只说方向概念、目标地区、具体可见物；已完成本章全部目标但尚未汇报时，统一提示返回本章分析角色，不泄露下一章。

16 条发现档案由对应发现标志解锁；另有 6 条章节结论，仅在 `VAR_METEOR_CHAPTER` 大于对应章节时解锁。六条结论固定为：脉冲与深空信号一致；碎片具有规则结构且历史曾出现；人类设备放大并形成共振；最后轨道数据补全；信号实际在修正轨道；共振停止且生态恢复。`BufferArchive` 的输入是“已解锁条目中的序号”，不是全局档案 ID，因此序号连续且未知结论不可越权读取。

`BufferSignal` 读取当前地图与 `gSaveBlock1Ptr->x/y`，把状态和结果放入 `gSpecialVar_Result`，把完整中文消息复制到 `gStringVar4`：同坐标提示“信号源就在附近”，正常结果显示八方向和远/中/近，错误地图提示“当前无法锁定，请查看当前任务”，无目标提示“当前步骤没有可定位信号”，已发现提示“信号已记录，请与附近可见异常交互”。任何分支均不写剧情状态。

- [ ] **Step 5: 添加完整四菜单脚本并注册 special**

`data/scripts/meteor_recorder.inc` 使用以下完整菜单；所有翻页只使用临时变量，不写剧情状态：

```text
MeteorRecorder_EventScript_Open::
	lockall
	goto_if_unset FLAG_METEOR_STARTED, MeteorRecorder_EventScript_Inactive
MeteorRecorder_EventScript_Main::
	dynmultipush MeteorRecorder_Text_Signal, 0
	dynmultipush MeteorRecorder_Text_Task, 1
	dynmultipush MeteorRecorder_Text_Archive, 2
	dynmultipush MeteorRecorder_Text_Hint, 3
	dynmultipush MeteorRecorder_Text_Close, 4
	dynmultistack 20, 6, FALSE, 5, FALSE, 0, NULL
	goto_if_eq VAR_RESULT, MULTI_B_PRESSED, MeteorRecorder_EventScript_Exit
	switch VAR_RESULT
	case 0, MeteorRecorder_EventScript_Signal
	case 1, MeteorRecorder_EventScript_Task
	case 2, MeteorRecorder_EventScript_ArchiveStart
	case 3, MeteorRecorder_EventScript_HintStart
	case 4, MeteorRecorder_EventScript_Exit
	goto MeteorRecorder_EventScript_Exit

MeteorRecorder_EventScript_Signal::
	special MeteorRecorder_BufferSignal
	msgbox gStringVar4, MSGBOX_DEFAULT
	goto MeteorRecorder_EventScript_Main

MeteorRecorder_EventScript_Task::
	special MeteorRecorder_BufferTask
	msgbox gStringVar4, MSGBOX_DEFAULT
	goto MeteorRecorder_EventScript_Main

MeteorRecorder_EventScript_ArchiveStart::
	special MeteorRecorder_GetArchiveCount
	copyvar VAR_TEMP_1, VAR_RESULT
	goto_if_eq VAR_TEMP_1, 0, MeteorRecorder_EventScript_ArchiveEmpty
	setvar VAR_TEMP_0, 0
MeteorRecorder_EventScript_ArchiveLoop::
	copyvar VAR_0x8004, VAR_TEMP_0
	special MeteorRecorder_BufferArchive
	msgbox gStringVar4, MSGBOX_DEFAULT
	msgbox MeteorRecorder_Text_MoreArchive, MSGBOX_YESNO
	goto_if_eq VAR_RESULT, NO, MeteorRecorder_EventScript_Main
	addvar VAR_TEMP_0, 1
	goto_if_lt VAR_TEMP_0, VAR_TEMP_1, MeteorRecorder_EventScript_ArchiveLoop
	setvar VAR_TEMP_0, 0
	goto MeteorRecorder_EventScript_ArchiveLoop

MeteorRecorder_EventScript_ArchiveEmpty::
	msgbox MeteorRecorder_Text_NoArchive, MSGBOX_DEFAULT
	goto MeteorRecorder_EventScript_Main

MeteorRecorder_EventScript_HintStart::
	setvar VAR_TEMP_0, 0
MeteorRecorder_EventScript_HintLoop::
	copyvar VAR_0x8004, VAR_TEMP_0
	special MeteorRecorder_BufferHint
	msgbox gStringVar4, MSGBOX_DEFAULT
	goto_if_eq VAR_TEMP_0, 2, MeteorRecorder_EventScript_Main
	msgbox MeteorRecorder_Text_MoreHint, MSGBOX_YESNO
	goto_if_eq VAR_RESULT, NO, MeteorRecorder_EventScript_Main
	addvar VAR_TEMP_0, 1
	goto MeteorRecorder_EventScript_HintLoop

MeteorRecorder_EventScript_Inactive::
	msgbox MeteorRecorder_Text_Inactive, MSGBOX_DEFAULT
	goto MeteorRecorder_EventScript_Exit
MeteorRecorder_EventScript_Exit::
	releaseall
	end

MeteorRecorder_Text_Signal: .string "信号定位$"
MeteorRecorder_Text_Task: .string "当前任务$"
MeteorRecorder_Text_Archive: .string "调查档案$"
MeteorRecorder_Text_Hint: .string "任务提示$"
MeteorRecorder_Text_Close: .string "关闭$"
MeteorRecorder_Text_MoreArchive: .string "继续回看下一则档案？$"
MeteorRecorder_Text_NoArchive: .string "尚无已确认的调查档案。$"
MeteorRecorder_Text_MoreHint: .string "需要更具体的提示？$"
MeteorRecorder_Text_Inactive: .string "记录仪尚未完成宇宙中心校准。$"
```

档案序号在末尾回到 0，提示严格为三级；取消、B 键和关闭均 `releaseall/end`，不消耗道具。

`data/scripts/meteor_story.inc` 提供三个公共脚本：从 `VAR_0x8004` 调用发现、完成目标、完成章节；只封装 special，不直接 `setvar VAR_METEOR_CHAPTER`。在 `specials.inc` 末尾追加：

```text
def_special MeteorStory_Start
def_special MeteorStory_DiscoverTarget
def_special MeteorStory_CompleteTargetSpecial
def_special MeteorStory_CompleteChapterSpecial
def_special MeteorStory_UpdateCurrentMapVisibility
def_special MeteorRecorder_BufferSignal
def_special MeteorRecorder_BufferTask
def_special MeteorRecorder_BufferHint
def_special MeteorRecorder_GetArchiveCount
def_special MeteorRecorder_BufferArchive
```

在 `event_scripts.s` 包含两个新 `.inc`。菜单取消、B 键和关闭均 `releaseall/end`，不得消耗道具。

- [ ] **Step 6: 运行记录仪测试、完整构建并实测菜单**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Meteor"
make check TESTS="SaveBlock"
make -j"$(nproc)"
```

Expected: 自动测试通过、ROM 无错误生成。mgba 中用测试存档发放记录仪后，背包和登记键均能打开同一菜单；四项可反复进入，取消无状态变化，档案不显示未知结论，无第二件新工具。

- [ ] **Step 7: 提交记录仪**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add include/constants/items.h include/item_use.h include/event_scripts.h include/meteor_recorder.h src/data/items.h src/item_use.c src/meteor_recorder.c src/meteor_story.c data/specials.inc data/event_scripts.s data/scripts/meteor_recorder.inc data/scripts/meteor_story.inc test/meteor_recorder.c test/meteor_story.c
git commit -m "feat: add four-function star recorder key item"
```

### Task 7: 第一章“坠星之夜”

**Files:**
- Modify: `$SRC/data/maps/MossdeepCity_SpaceCenter_1F/map.json`
- Modify: `$SRC/data/maps/MossdeepCity_SpaceCenter_1F/scripts.inc`
- Modify: `$SRC/data/maps/MossdeepCity/scripts.inc`
- Modify: `$SRC/data/maps/LittlerootTown_ProfessorBirchsLab/scripts.inc`
- Test: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写第一章地图契约失败检查并运行**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path('data/maps/MossdeepCity_SpaceCenter_1F/map.json').read_text())
assert any(e.get('x') == 2 and e.get('y') == 5 and e.get('script') == 'MeteorStory_EventScript_C1DataPad' for e in data['bg_events'])
text = Path('data/maps/MossdeepCity/scripts.inc').read_text()
assert 'MeteorStory_EventScript_C1WhiteRockBattle' in text
assert 'seteventmon SPECIES_MAGNEMITE, 55' in text
PY
```

Expected: 修改地图前检查因数据台事件或白岩战斗脚本缺失而失败；它验证的是地图接入，已通过的纯状态测试不重复充当地图测试。

- [ ] **Step 2: 添加宇宙中心数据台事件和研究员分流**

在 `map.json` 的 `bg_events` 添加 (2,5)、`BG_EVENT_PLAYER_FACING_ANY`、脚本 `MeteorStory_EventScript_C1DataPad`。既有 `MossdeepCity_SpaceCenter_1F_EventScript_Scientist` 保留熔岩队分支，并在普通分支最前加入：

```text
	goto_if_unset FLAG_SYS_GAME_CLEAR, MossdeepCity_SpaceCenter_1F_EventScript_ScientistOriginal
	goto_if_set FLAG_METEOR_STARTED, MeteorStory_EventScript_AnalysisScientist
	msgbox MeteorStory_Text_Intro, MSGBOX_DEFAULT
	special MeteorStory_Start
	goto_if_eq VAR_RESULT, METEOR_START_BAG_FULL, MeteorStory_EventScript_RecorderBagFull
	playfanfare MUS_RG_OBTAIN_KEY_ITEM
	msgbox MeteorStory_Text_ReceivedRecorder, MSGBOX_DEFAULT
	waitfanfare
	release
	end
```

分析分流在章节 1 且步骤 2 时调用章节完成 special 并显示“脉冲与深空信号一致”；章节 3 且步骤 2 时显示“设备放大共振”并进入第四章；章节 5 且步骤 3 时显示“信号正在修正轨道”并进入终章；章节 7 显示档案已保存。步骤不足时只显示本章返回提示。未开始且未通关时进入原文本标签 `ScientistOriginal`，不自动开场。

在 `LittlerootTown_ProfessorBirchsLab_EventScript_Birch` 的普通分支最前加入章节 1 分流：白岩发现前提示正在收集小磁怪聚集报告；白岩发现后解释小磁怪、三合一磁怪迁徙与脉冲同步，排除正常季节迁移。该对话不增加调查点、不修改步骤，但让小田卷博士实际承担生态证据分析；其他章节和未通关状态继续原对话。

- [ ] **Step 3: 添加数据台与白岩脚本**

```text
MeteorStory_EventScript_C1DataPad::
	lockall
	goto_if_ne VAR_METEOR_CHAPTER, 1, MeteorStory_EventScript_DataPadOriginal
	goto_if_ne VAR_METEOR_STEP, 0, MeteorStory_EventScript_DataPadOriginal
	msgbox MeteorStory_Text_C1DataPad, MSGBOX_DEFAULT
	setvar VAR_0x8004, METEOR_TARGET_C1_DATA_PAD
	special MeteorStory_DiscoverTarget
	special MeteorStory_CompleteTargetSpecial
	msgbox MeteorStory_Text_C1DataPadArchive, MSGBOX_DEFAULT
	releaseall
	end

MeteorStory_EventScript_DataPadOriginal::
	msgbox MeteorStory_Text_DataPadInactive, MSGBOX_SIGN
	releaseall
	end

MossdeepCity_EventScript_WhiteRock::
	goto_if_eq VAR_METEOR_CHAPTER, 1, MeteorStory_EventScript_C1WhiteRockCheck
	msgbox MossdeepCity_Text_ItsAWhiteRock, MSGBOX_SIGN
	end

MeteorStory_EventScript_C1WhiteRockCheck::
	goto_if_ne VAR_METEOR_STEP, 1, MossdeepCity_EventScript_WhiteRockOriginal
	lockall
	goto_if_set FLAG_METEOR_DISCOVERED_C1_WHITE_ROCK, MeteorStory_EventScript_C1WhiteRockBattle
	setvar VAR_0x8004, METEOR_TARGET_C1_WHITE_ROCK
	special MeteorStory_DiscoverTarget
	msgbox MeteorStory_Text_C1WhiteRockFound, MSGBOX_DEFAULT
MeteorStory_EventScript_C1WhiteRockBattle::
	seteventmon SPECIES_MAGNEMITE, 55
	special BattleSetup_StartLegendaryBattle
	specialvar VAR_RESULT, GetBattleOutcome
	goto_if_eq VAR_RESULT, B_OUTCOME_WON, MeteorStory_EventScript_C1WhiteRockComplete
	goto_if_eq VAR_RESULT, B_OUTCOME_CAUGHT, MeteorStory_EventScript_C1WhiteRockComplete
	msgbox MeteorStory_Text_BattleRetry, MSGBOX_DEFAULT
	releaseall
	end
MeteorStory_EventScript_C1WhiteRockComplete::
	setvar VAR_0x8004, METEOR_TARGET_C1_WHITE_ROCK
	special MeteorStory_CompleteTargetSpecial
	msgbox MeteorStory_Text_C1WhiteRockArchive, MSGBOX_DEFAULT
	releaseall
	end

MossdeepCity_EventScript_WhiteRockOriginal::
	msgbox MossdeepCity_Text_ItsAWhiteRock, MSGBOX_SIGN
	end
```

发现标志在 `seteventmon` 前写入；战败、逃跑和传送分支都不调用完成接口，回到同一白岩即可重试。

- [ ] **Step 4: 构建并实测第一章保存/读档**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path('data/maps/MossdeepCity_SpaceCenter_1F/map.json').read_text())
assert any(e.get('x') == 2 and e.get('y') == 5 and e.get('script') == 'MeteorStory_EventScript_C1DataPad' for e in data['bg_events'])
text = Path('data/maps/MossdeepCity/scripts.inc').read_text()
assert 'MeteorStory_EventScript_C1WhiteRockBattle' in text
assert 'seteventmon SPECIES_MAGNEMITE, 55' in text
print('chapter 1 map contract passes')
PY
make check TESTS="Meteor"
make -j"$(nproc)"
```

Expected: 输出 `chapter 1 map contract passes` 且构建通过。mgba 中依次验证：未通关对话不开启；通关旧存档由研究员开启且只得一件记录仪；错误地图定位不泄露白岩；数据台发现后保存退出，读档仍指向白岩；白岩战败/逃跑后无需重新定位且能重试；胜利后返回研究员进入第二章；小田卷博士能解释生态迁移且不改步骤。

- [ ] **Step 5: 提交第一章**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add data/maps/MossdeepCity_SpaceCenter_1F/map.json data/maps/MossdeepCity_SpaceCenter_1F/scripts.inc data/maps/MossdeepCity/scripts.inc data/maps/LittlerootTown_ProfessorBirchsLab/scripts.inc data/scripts/meteor_story.inc test/meteor_story.c
git commit -m "feat: add meteor chapter one"
```

### Task 8: 第二章“陨石的记忆”

**Files:**
- Modify: `$SRC/data/maps/FallarborTown_CozmosHouse/map.json`
- Modify: `$SRC/data/maps/FallarborTown_CozmosHouse/scripts.inc`
- Modify: `$SRC/data/maps/MeteorFalls_1F_1R/map.json`
- Modify: `$SRC/data/maps/MeteorFalls_1F_1R/scripts.inc`
- Test: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写第二章地图契约失败检查并运行**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path('data/maps/MeteorFalls_1F_1R/map.json').read_text())
assert any(e.get('local_id') == 'LOCALID_METEOR_STEVEN' and e.get('flag') == 'FLAG_HIDE_METEOR_STEVEN' for e in data['object_events'])
text = Path('data/maps/MeteorFalls_1F_1R/scripts.inc').read_text()
assert 'seteventmon SPECIES_SOLROCK, 60' in text
assert 'MeteorStory_EventScript_C2Steven' in text
PY
```

Expected: 修改前因大吾对象或太阳岩战斗缺失而失败。

- [ ] **Step 2: 添加历史记录与流星瀑布事件**

索兰斯博士家中原脚本在章节 2/步骤 0 时显示历史观测记录，调用目标 2 的发现与完成 special，其他状态继续原对话。先在 `map.json` 的索兰斯对象增加 `local_id: LOCALID_FALLARBOR_COZMO`。家中 `MAP_SCRIPT_ON_TRANSITION` 调用显隐 special，并在该步骤执行 `setobjectxyperm LOCALID_FALLARBOR_COZMO, 6, 4` 与 `setobjectmovementtype LOCALID_FALLARBOR_COZMO, MOVEMENT_TYPE_FACE_DOWN`，保证活动 NPC 与固定信号坐标一致；步骤完成后恢复 `MOVEMENT_TYPE_WANDER_AROUND`。显隐模块在章节 2/步骤 0 清除 `FLAG_HIDE_FALLARBOR_HOUSE_PROF_COZMO`，在步骤 1 设置该标志，在章节 3 起清除；流星瀑布在章节 2/步骤 1 清除 `FLAG_HIDE_METEOR_FALLS_1F_1R_COZMO`，章节 3 起恢复隐藏，防止同一角色同时出现两处。

`MeteorFalls_1F_1R/map.json` 增加大吾对象：`LOCALID_METEOR_STEVEN`、`OBJ_EVENT_GFX_STEVEN`、(15,23)、`MOVEMENT_TYPE_FACE_DOWN`、脚本 `MeteorStory_EventScript_C2Steven`、隐藏标志 `FLAG_HIDE_METEOR_STEVEN`。在地图 `MAP_SCRIPT_ON_TRANSITION` 调用 `MeteorStory_UpdateCurrentMapVisibility`。

流星瀑布索兰斯博士脚本在章节 2/步骤 1 进入目标 3：先写发现标志，再开始 `SPECIES_SOLROCK,60` 固定战斗；胜利或捕获后完成目标并调用 `CompleteChapterSpecial(2)`，大吾说明规则结构，索兰斯补充历史记录，步骤归 0、章节变 3。战败/逃跑/传送只显示重试提示。大吾自身脚本只复述结构分析，不推进任何状态。

- [ ] **Step 3: 验证可见性、战斗重试和跨图读档**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path('data/maps/MeteorFalls_1F_1R/map.json').read_text())
assert any(e.get('local_id') == 'LOCALID_METEOR_STEVEN' and e.get('flag') == 'FLAG_HIDE_METEOR_STEVEN' for e in data['object_events'])
text = Path('data/maps/MeteorFalls_1F_1R/scripts.inc').read_text()
assert 'seteventmon SPECIES_SOLROCK, 60' in text
assert 'MeteorStory_EventScript_C2Steven' in text
print('chapter 2 map contract passes')
PY
make check TESTS="Meteor"
make -j"$(nproc)"
```

Expected: 输出第二章地图契约通过；大吾仅在第二章第二步可见；家中记录未读时瀑布事件不提前完成；太阳岩战败后碎片发现与档案保留；离开流星瀑布再返回、章节开始和结束各保存读档一次后状态一致。

- [ ] **Step 4: 提交第二章**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add data/maps/FallarborTown_CozmosHouse/map.json data/maps/FallarborTown_CozmosHouse/scripts.inc data/maps/MeteorFalls_1F_1R/map.json data/maps/MeteorFalls_1F_1R/scripts.inc data/scripts/meteor_story.inc test/meteor_story.c
git commit -m "feat: add meteor chapter two"
```

### Task 9: 第三章“逆向磁场”

**Files:**
- Modify: `$SRC/data/maps/NewMauville_Inside/scripts.inc`
- Modify: `$SRC/data/maps/MtChimney/scripts.inc`
- Modify: `$SRC/data/maps/MossdeepCity_SpaceCenter_1F/scripts.inc`
- Test: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写第三章地图契约失败检查并运行**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
from pathlib import Path
mauville = Path('data/maps/NewMauville_Inside/scripts.inc').read_text()
chimney = Path('data/maps/MtChimney/scripts.inc').read_text()
assert 'MeteorStory_EventScript_C3GeneratorBattle' in mauville
assert 'seteventmon SPECIES_MAGNETON, 65' in mauville
assert 'MeteorStory_EventScript_C3ChimneyBattle' in chimney
assert 'seteventmon SPECIES_ELECTRODE, 68' in chimney
PY
```

Expected: 修改前因两个固定战斗标签或等级缺失而失败。

- [ ] **Step 2: 改造既有发电机和陨石装置脚本**

`NewMauville_Inside_EventScript_Generator` 在章节 3/步骤 0 时先显示电流读数并写目标 4 发现，再进入 `MeteorStory_EventScript_C3GeneratorBattle` 标签触发 `SPECIES_MAGNETON,65`；胜利/捕获后完成目标，提示“干扰读数消失，但仍有远端共振”。其他分支保留原发电机行为。

`MtChimney_EventScript_MeteoriteMachine` 在章节 3/步骤 1 时写目标 5 发现，进入 `MeteorStory_EventScript_C3ChimneyBattle` 标签触发 `SPECIES_ELECTRODE,68`；胜利/捕获后显示普通确认关闭设备的对话并完成目标，不新增按钮谜题。战败、逃跑、传送都保留发现并可从原装置重试。返回宇宙中心研究员后由 Task 7 的分析分流完成第三章。

- [ ] **Step 3: 实测设备恢复与临时状态清理**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
from pathlib import Path
mauville = Path('data/maps/NewMauville_Inside/scripts.inc').read_text()
chimney = Path('data/maps/MtChimney/scripts.inc').read_text()
assert 'MeteorStory_EventScript_C3GeneratorBattle' in mauville
assert 'seteventmon SPECIES_MAGNETON, 65' in mauville
assert 'MeteorStory_EventScript_C3ChimneyBattle' in chimney
assert 'seteventmon SPECIES_ELECTRODE, 68' in chimney
print('chapter 3 map contract passes')
PY
make check TESTS="Meteor"
make -j"$(nproc)"
```

Expected: 输出第三章地图契约通过；两处坐标与既有背景事件一致；普通地图交互关闭装置；离开地图、保存读档、重复对话不重复计数；原新紫堇机关与烟囱山原主线在非本扩展步骤仍工作；主线道路没有永久封锁。

- [ ] **Step 4: 提交第三章**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add data/maps/NewMauville_Inside/scripts.inc data/maps/MtChimney/scripts.inc data/maps/MossdeepCity_SpaceCenter_1F/scripts.inc data/scripts/meteor_story.inc test/meteor_story.c
git commit -m "feat: add meteor chapter three"
```

### Task 10: 第四章“海底回声”

**Files:**
- Modify: `$SRC/data/maps/AbandonedShip_Deck/map.json`, `$SRC/data/maps/AbandonedShip_Deck/scripts.inc`
- Modify: `$SRC/data/maps/AbandonedShip_Underwater1/map.json`, `$SRC/data/maps/AbandonedShip_Underwater1/scripts.inc`
- Modify: `$SRC/data/maps/AbandonedShip_Underwater2/map.json`, `$SRC/data/maps/AbandonedShip_Underwater2/scripts.inc`
- Modify: `$SRC/data/maps/SootopolisCity/scripts.inc`
- Test: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写第四章地图契约失败检查并运行**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
checks = [('AbandonedShip_Deck',13,6,'MeteorStory_EventScript_C4Deck'), ('AbandonedShip_Underwater1',5,5,'MeteorStory_EventScript_C4Underwater1'), ('AbandonedShip_Underwater2',5,3,'MeteorStory_EventScript_C4Underwater2')]
for name, x, y, script in checks:
    data = json.loads(Path(f'data/maps/{name}/map.json').read_text())
    assert any(e.get('x') == x and e.get('y') == y and e.get('script') == script for e in data['bg_events']), name
PY
```

Expected: 修改前检查依次指出海面或水下背景事件缺失。

- [ ] **Step 2: 添加三个固定背景事件**

三个 `map.json` 分别新增 sign：Deck (13,6)、Underwater1 (5,5)、Underwater2 (5,3)，均为 `BG_EVENT_PLAYER_FACING_ANY`，脚本名分别为 `MeteorStory_EventScript_C4Deck/C4Underwater1/C4Underwater2`。脚本统一先检查章节 4 和对应步骤，再显示可见现象、设置 `VAR_0x8004` 为 6/7/8、调用发现与完成 special。重复交互只回看本点档案，不重复增加步骤；错误章节显示普通海面/水下环境文本，不显示后续线索。

Deck 文本说明碎片沉入邻近水下；Underwater1 文本说明回声穿过船体；Underwater2 文本取得最后轨道数据。记录仪“当前任务”在章节 4 开始即写明“需要既有的潜水能力”，不发放潜水道具、不新增学习条件。

- [ ] **Step 3: 接入米可利分析并保留其原主线**

在 `SootopolisCity_EventScript_Wallace` 的原逻辑之前增加：章节 4 且步骤 3 时显示水系生态与轨道数据分析，调用 `CompleteChapterSpecial(4)`，进入章节 5；步骤不足时提示先完成废弃船调查。其他原分支完全保留。地图 `MAP_SCRIPT_ON_TRANSITION` 追加 `MeteorStory_UpdateCurrentMapVisibility`，显隐模块在章节 4/步骤 3 或章节 5/步骤 2 清除 `FLAG_HIDE_SOOTOPOLIS_CITY_WALLACE`，避免旧存档隐藏米可利造成无法汇报。定位目标不使用会移动的米可利坐标。

- [ ] **Step 4: 验证潜水要求、可达性与读档**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
checks = [('AbandonedShip_Deck',13,6,'MeteorStory_EventScript_C4Deck'), ('AbandonedShip_Underwater1',5,5,'MeteorStory_EventScript_C4Underwater1'), ('AbandonedShip_Underwater2',5,3,'MeteorStory_EventScript_C4Underwater2')]
for name, x, y, script in checks:
    data = json.loads(Path(f'data/maps/{name}/map.json').read_text())
    assert any(e.get('x') == x and e.get('y') == y and e.get('script') == script for e in data['bg_events']), name
print('chapter 4 map contract passes')
PY
make check TESTS="Meteor"
make -j"$(nproc)"
```

Expected: 输出第四章地图契约通过；三个背景坐标与目标表一致；没有潜水能力时日志明确说明要求，原游戏潜水检查仍生效；携带潜水能力可从海面依次抵达两处水下点；中途上浮、换图、重复定位和每点后的保存读档均不损坏步骤；米可利完成后进入第五章。

- [ ] **Step 5: 提交第四章**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add data/maps/AbandonedShip_Deck data/maps/AbandonedShip_Underwater1 data/maps/AbandonedShip_Underwater2 data/maps/SootopolisCity/scripts.inc data/scripts/meteor_story.inc test/meteor_story.c
git commit -m "feat: add meteor chapter four"
```

### Task 11: 第五章“错误轨道”

**Files:**
- Modify: `$SRC/data/maps/MossdeepCity_SpaceCenter_1F/scripts.inc`
- Modify: `$SRC/data/maps/MossdeepCity/scripts.inc`
- Modify: `$SRC/data/maps/SootopolisCity/map.json`, `$SRC/data/maps/SootopolisCity/scripts.inc`
- Test: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写第五章地图契约失败检查并运行**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path('data/maps/SootopolisCity/map.json').read_text())
assert any(e.get('x') == 31 and e.get('y') == 32 and e.get('script') == 'MeteorStory_EventScript_C5Observation' for e in data['bg_events'])
text = Path('data/maps/MossdeepCity/scripts.inc').read_text()
assert 'MeteorStory_EventScript_C5WhiteRockBattle' in text
assert 'seteventmon SPECIES_LUNATONE, 72' in text
PY
```

Expected: 修改前因琉璃观测点或月石战斗脚本缺失而失败。

- [ ] **Step 2: 复用数据台并实现轨道观测**

`MeteorStory_EventScript_DataPadOriginal` 改名为 `MeteorStory_EventScript_C5DataPadCheck`，并把第一章数据台的两个非当前分支目标改为 `C5DataPadCheck`。入口先判断章节 5/步骤 0：满足时写目标 9 并完成，文本说明需要绿岭海滩和琉璃市两组定点数据；不满足时进入新的 `MeteorStory_EventScript_DataPadOriginal` 普通提示，因此第一章错误步骤也不会被第五章逻辑接受。白岩分发增加章节 5 到 `MeteorStory_EventScript_C5WhiteRockCheck`，步骤 1 时先写目标 10 发现，再进入 `MeteorStory_EventScript_C5WhiteRockBattle` 触发 `SPECIES_LUNATONE,72`，胜利/捕获后完成并记录轨道中段；失败、逃跑、传送仍可原地重试。

`SootopolisCity/map.json` 在 (31,32) 新增固定 sign `MeteorStory_EventScript_C5Observation`。章节 5/步骤 2 时显示水面与地磁读数，写目标 11 并完成；米可利原脚本在该状态下只解释数据，不直接跳章。玩家返回宇宙中心，由研究员对话自动完成轨道重建、推翻撞击判断并进入第六章，不出现频谱排列或拼图。

- [ ] **Step 3: 实测真相揭示前的信息权限**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path('data/maps/SootopolisCity/map.json').read_text())
assert any(e.get('x') == 31 and e.get('y') == 32 and e.get('script') == 'MeteorStory_EventScript_C5Observation' for e in data['bg_events'])
text = Path('data/maps/MossdeepCity/scripts.inc').read_text()
assert 'MeteorStory_EventScript_C5WhiteRockBattle' in text
assert 'seteventmon SPECIES_LUNATONE, 72' in text
print('chapter 5 map contract passes')
PY
make check TESTS="Meteor"
make -j"$(nproc)"
```

Expected: 输出第五章地图契约通过；在第三章档案中看不到“修正轨道”结论；第五章三点未完成时档案没有该结论；返回研究员后才解锁；三点开始/结束分别保存读档，重复对话不重复开放第六章。

- [ ] **Step 4: 提交第五章**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add data/maps/MossdeepCity_SpaceCenter_1F/scripts.inc data/maps/MossdeepCity/scripts.inc data/maps/SootopolisCity/map.json data/maps/SootopolisCity/scripts.inc data/scripts/meteor_story.inc test/meteor_story.c
git commit -m "feat: add meteor chapter five"
```

### Task 12: 第六章“群星归位”与代欧奇希斯全部结局

**Files:**
- Modify: `$SRC/data/maps/SkyPillar_1F/map.json`, `$SRC/data/maps/SkyPillar_1F/scripts.inc`
- Modify: `$SRC/data/maps/SkyPillar_3F/map.json`, `$SRC/data/maps/SkyPillar_3F/scripts.inc`
- Modify: `$SRC/data/maps/SkyPillar_5F/map.json`, `$SRC/data/maps/SkyPillar_5F/scripts.inc`
- Modify: `$SRC/data/maps/SkyPillar_Top/map.json`, `$SRC/data/maps/SkyPillar_Top/scripts.inc`
- Test: `$SRC/test/meteor_story.c`

- [ ] **Step 1: 写终章地图和结果分支失败检查**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
for name, x, y in [('SkyPillar_1F',6,11), ('SkyPillar_3F',7,5), ('SkyPillar_5F',7,5)]:
    data = json.loads(Path(f'data/maps/{name}/map.json').read_text())
    assert any(e.get('x') == x and e.get('y') == y for e in data['bg_events']), name
top = json.loads(Path('data/maps/SkyPillar_Top/map.json').read_text())
assert any(e.get('local_id') == 'LOCALID_METEOR_DEOXYS' for e in top['object_events'])
text = Path('data/maps/SkyPillar_Top/scripts.inc').read_text()
assert 'seteventmon SPECIES_DEOXYS_NORMAL, 80' in text
for outcome in ('B_OUTCOME_WON', 'B_OUTCOME_CAUGHT', 'B_OUTCOME_RAN', 'B_OUTCOME_PLAYER_TELEPORTED'):
    assert f'goto_if_eq VAR_RESULT, {outcome}, MeteorStory_EventScript_DeoxysComplete' in text
PY
```

Expected: 修改前因调查点、代欧奇希斯对象或允许完成的结果分支缺失而失败。状态契约继续由 Task 5 的完整流程自动测试覆盖。

- [ ] **Step 2: 添加三层调查事件**

在 1F (6,11)、3F (7,5)、5F (7,5) 分别添加固定 sign 和脚本。每段脚本都检查章节 6 与对应步骤，先显示可观察线索，再调用目标 12/13/14 的发现和完成接口。文本依次为：裂隙脉冲与记录仪同步、古代刻痕描述轨迹修正、校准位置要求停止人类设备放大。第五层完成后当前任务更新为“前往顶层接触最终信号”，不自动传送或跳过路线。

- [ ] **Step 3: 添加顶层代欧奇希斯对象和完整结果分支**

`SkyPillar_Top/map.json` 增加 `LOCALID_METEOR_DEOXYS`、`OBJ_EVENT_GFX_DEOXYS`、(14,8)、`MOVEMENT_TYPE_FACE_DOWN`、脚本 `MeteorStory_EventScript_Deoxys`、隐藏标志 `FLAG_HIDE_METEOR_DEOXYS`；`MAP_SCRIPT_ON_TRANSITION` 调用显隐 special。核心脚本：

```text
MeteorStory_EventScript_Deoxys::
	lockall
	goto_if_ne VAR_METEOR_CHAPTER, 6, MeteorStory_EventScript_DeoxysDone
	goto_if_ne VAR_METEOR_STEP, 3, MeteorStory_EventScript_DeoxysDone
	goto_if_set FLAG_METEOR_DISCOVERED_C6_DEOXYS, MeteorStory_EventScript_DeoxysBattle
	setvar VAR_0x8004, METEOR_TARGET_C6_DEOXYS
	special MeteorStory_DiscoverTarget
	msgbox MeteorStory_Text_DeoxysFound, MSGBOX_DEFAULT
MeteorStory_EventScript_DeoxysBattle::
	playmoncry SPECIES_DEOXYS_NORMAL, CRY_MODE_ENCOUNTER
	waitmoncry
	seteventmon SPECIES_DEOXYS_NORMAL, 80
	special BattleSetup_StartLegendaryBattle
	specialvar VAR_RESULT, GetBattleOutcome
	goto_if_eq VAR_RESULT, B_OUTCOME_WON, MeteorStory_EventScript_DeoxysComplete
	goto_if_eq VAR_RESULT, B_OUTCOME_CAUGHT, MeteorStory_EventScript_DeoxysComplete
	goto_if_eq VAR_RESULT, B_OUTCOME_RAN, MeteorStory_EventScript_DeoxysComplete
	goto_if_eq VAR_RESULT, B_OUTCOME_PLAYER_TELEPORTED, MeteorStory_EventScript_DeoxysComplete
	msgbox MeteorStory_Text_BattleRetry, MSGBOX_DEFAULT
	releaseall
	end
MeteorStory_EventScript_DeoxysComplete::
	setvar VAR_0x8004, METEOR_TARGET_C6_DEOXYS
	special MeteorStory_CompleteTargetSpecial
	setvar VAR_0x8004, 6
	special MeteorStory_CompleteChapterSpecial
	setflag FLAG_HIDE_METEOR_DEOXYS
	removeobject LOCALID_METEOR_DEOXYS
	msgbox MeteorStory_Text_Ending, MSGBOX_DEFAULT
	releaseall
	end
MeteorStory_EventScript_DeoxysDone::
	releaseall
	end
```

该扩展不读取原代欧奇希斯持有、捕获或原 `FLAG_DEFEATED_DEOXYS`，因此此前捕获不会阻断本次终章；完成条件也从不检查队伍或盒子。结局文本说明代欧奇希斯与信号相关但并非反派，共振停止、地磁和生态逐步恢复，完整档案由宇宙中心保存。

- [ ] **Step 4: 分别实测终章五种战斗路径**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
for name, x, y in [('SkyPillar_1F',6,11), ('SkyPillar_3F',7,5), ('SkyPillar_5F',7,5)]:
    data = json.loads(Path(f'data/maps/{name}/map.json').read_text())
    assert any(e.get('x') == x and e.get('y') == y for e in data['bg_events']), name
top = json.loads(Path('data/maps/SkyPillar_Top/map.json').read_text())
assert any(e.get('local_id') == 'LOCALID_METEOR_DEOXYS' for e in top['object_events'])
text = Path('data/maps/SkyPillar_Top/scripts.inc').read_text()
assert 'seteventmon SPECIES_DEOXYS_NORMAL, 80' in text
for outcome in ('B_OUTCOME_WON', 'B_OUTCOME_CAUGHT', 'B_OUTCOME_RAN', 'B_OUTCOME_PLAYER_TELEPORTED'):
    assert f'goto_if_eq VAR_RESULT, {outcome}, MeteorStory_EventScript_DeoxysComplete' in text
print('chapter 6 map contract passes')
PY
make check TESTS="Meteor"
make -j"$(nproc)"
```

Expected: 输出终章地图契约通过；顶层前三个调查点不能跳序；战败后读档或返回现场仍可重试；胜利、捕获、逃跑、传送四种结果都进入章节 7；已提前在原内容捕获代欧奇希斯的存档仍能开始并完成这场独立事件。每条路径从同一份终章前存档副本启动，避免相互污染。

- [ ] **Step 5: 实测终章读档与原烈空坐事件**

Run: 在第六章开始、五层校准后、代欧奇希斯发现后分别保存退出并读档；随后在章节 0 测试存档访问天空之柱顶层。

Expected: 三种读档均恢复正确显隐和当前任务；终章后记录仪与档案保留；非扩展状态不显示新代欧奇希斯，原烈空坐事件和原道路不被永久修改。

- [ ] **Step 6: 提交第六章**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add data/maps/SkyPillar_1F data/maps/SkyPillar_3F data/maps/SkyPillar_5F data/maps/SkyPillar_Top data/scripts/meteor_story.inc test/meteor_story.c
git commit -m "feat: add meteor finale and resilient deoxys outcomes"
```

### Task 13: 地图契约、完整六章和异常流程验收

**Files:**
- Test: `$SRC/test/meteor_signals.c`
- Test: `$SRC/test/meteor_story.c`
- Test: `$SRC/test/meteor_recorder.c`
- Verify: 所有本计划修改的 `map.json` 与 `scripts.inc`

- [ ] **Step 1: 运行目标坐标和脚本契约静态检查**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
python3 - <<'PY'
import json
from pathlib import Path
checks = {
    'MossdeepCity_SpaceCenter_1F': [(2,5)],
    'MossdeepCity': [(57,21)],
    'FallarborTown_CozmosHouse': [(6,4)],
    'MeteorFalls_1F_1R': [(13,23)],
    'NewMauville_Inside': [(33,3)],
    'MtChimney': [(14,6)],
    'AbandonedShip_Deck': [(13,6)],
    'AbandonedShip_Underwater1': [(5,5)],
    'AbandonedShip_Underwater2': [(5,3)],
    'SootopolisCity': [(31,32)],
    'SkyPillar_1F': [(6,11)],
    'SkyPillar_3F': [(7,5)],
    'SkyPillar_5F': [(7,5)],
    'SkyPillar_Top': [(14,8)],
}
for name, points in checks.items():
    data = json.loads(Path(f'data/maps/{name}/map.json').read_text())
    events = data.get('bg_events', []) + data.get('object_events', [])
    for x, y in points:
        assert any(e.get('x') == x and e.get('y') == y for e in events), (name, x, y)
for path in Path('data/maps').glob('*/scripts.inc'):
    text = path.read_text()
    assert 'setvar VAR_METEOR_CHAPTER' not in text, path
    for line in text.splitlines():
        if ('giveitem' in line or 'additem' in line) and any(word in line for word in ('STAR_RECORDER', 'METEOR_SAMPLE', 'SIGNAL_RECEIVER')):
            raise AssertionError((path, line))
print('meteor map JSON, coordinates and script contracts pass')
PY
```

Expected: 输出 `meteor map JSON, coordinates and script contracts pass`。JSON 全部有效，16 个坐标都有对象或背景事件，地图脚本不直接修改章节变量，不发放陨石样本、信号器或第二件记录仪。发现/推进只能通过公共 special。

- [ ] **Step 2: 从同一旧通关存档完整走通六章**

Run: 复制基线旧存档为测试副本，从绿岭宇宙中心开场，按 0～15 顺序完成全部目标。每章开始和结束各执行一次保存、退出、读档；每章至少重复使用一次定位、任务、提示和档案。

Expected: 章节严格为 1→2→3→4→5→6→7；16 个目标全部可达且有可见事件；未来信号从不提前开放；档案只增加已确认内容；记录仪始终只有一件；原队伍、盒子、道具和图鉴可正常使用。

- [ ] **Step 3: 验证普通必要战斗的失败与逃跑重试**

Run: 对小磁怪、太阳岩、三合一磁怪、顽皮雷弹、月石分别使用战斗前存档，各执行一次战败和一次逃跑，再返回现场胜利。

Expected: 五次战败和五次逃跑均保留对应发现档案、步骤不退也不提前增加、无需逐格重新定位；现场事件可直接重试，胜利后才完成目标。捕获路径另测一次，捕获不是门禁。

- [ ] **Step 4: 验证错误使用和防卡关提示**

Run: 在章节 0、错误地图、章内无目标状态、目标已发现但战斗待重试、章节 7 分别使用四项菜单；每个调查点依次查看三级提示并关闭记录仪后按提示寻找可见事件。

Expected: 错误使用有明确消息且状态不变；已发现待重试提示返回可见事件；所有 16 点无需逐格盲用记录仪即可找到；提示无惩罚、可重复、不会自动跳过事件。

- [ ] **Step 5: 提交测试补强**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
git add test/meteor_signals.c test/meteor_story.c test/meteor_recorder.c
git commit -m "test: cover complete meteor story progression"
```

Expected: 只提交实际新增或修正的测试；若测试文件无新增差异则记录无内容可提交，不改地图来迎合错误测试。

### Task 14: 全量相关回归、完整构建与 ROM 交付

**Files:**
- Verify: `$SRC/test/baseline_cn.c`, `$SRC/test/save.c`, `$SRC/test/pokemon.c`, `$SRC/test/battle/exp.c`
- Create: `/workspace/PokemonEmerald_Expansion_CN_Starfall.gba`

- [ ] **Step 1: 运行指定剧情和基线测试**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Meteor"
make check TESTS="CN baseline"
make check TESTS="SaveBlock"
make check TESTS="Exp"
```

Expected: 所有指定测试退出码 0；不得把四个过滤测试集表述为仓库全量测试通过。

- [ ] **Step 2: 运行宝可梦与战斗相关回归**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make check TESTS="Nature independent"
make check TESTS="Status1 round-trips"
make check TESTS="givemon"
make check TESTS="Exp"
```

Expected: 个性/隐藏性格、BoxPokemon 往返、givemon 和经验相关测试通过；若等效基线修改导致既有经验测试假设 100 级失败，应修正测试中的上限语义为 `MAX_LEVEL`，不能通过降低上限或扩大存档结构解决。

- [ ] **Step 3: 做一次干净完整 ROM 构建**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
make tidy
make -j"$(nproc)"
sha256sum pokeemerald.gba
```

Expected: 无编译或链接错误，生成完整 `$SRC/pokeemerald.gba`；`make tidy` 后仍能重建资源、地图和脚本。

- [ ] **Step 4: 对最终构建复测最小运行矩阵**

Run: 最终 ROM 加载旧通关存档，实测开场、一次跨章节保存读档、一次普通战斗失败重试、终章逃跑完成和终章后档案；另加载未通关旧存档确认不能开场。

Expected: 最终二进制上全部符合设计；旧数据有效，500 级、999 上限和服从行为保持；实际测试范围在交付说明中逐项列出，未运行的全量测试不作保证。

- [ ] **Step 5: 复制交付 ROM 并提交源码最终状态**

```bash
SRC=/workspace/pokeemerald-expansion-cn
cd "$SRC"
cp pokeemerald.gba /workspace/PokemonEmerald_Expansion_CN_Starfall.gba
sha256sum /workspace/PokemonEmerald_Expansion_CN_Starfall.gba
git status --short
git add include/meteor_signals.h include/meteor_story.h include/meteor_recorder.h src/meteor_signals.c src/meteor_story.c src/meteor_recorder.c data test include/constants include/item_use.h include/event_scripts.h
git commit -m "chore: finalize meteor afterstory regression coverage"
```

Expected: 工作区中没有未评估的源码改动；若所有改动已在前面任务提交，最后一条 commit 可因无变化而不执行，但 ROM 已复制且 SHA-256 已记录。交付时同时提供 ROM、实际通过的过滤测试列表和 mgba 实测路径，不提供“所有测试均通过”的宽泛声明。
