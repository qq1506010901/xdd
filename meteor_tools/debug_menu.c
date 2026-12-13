typedef unsigned char u8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
typedef int s32;

struct Target
{
    u16 chapter;
    u16 step;
    u8 mapGroup;
    u8 mapNum;
    s16 x;
    s16 y;
    u16 flag;
    u16 index;
};

extern const struct Target sMeteorTargets[];
extern u16 gSpecialVar_Result;
extern u16 gSpecialVar_0x8004;

extern u16 VarGet(u16 var);
extern void VarSet(u16 var, u16 value);
extern u16 FlagGet(u16 flag);
extern void FlagSet(u16 flag);
extern void FlagClear(u16 flag);
extern u16 CheckBagHasItem(u16 item, u16 count);
extern u16 AddBagItem(u16 item, u16 count);
extern u16 MeteorStory_FindCurrentTarget(void);
extern u16 MeteorStory_CompleteTarget(u16 index);
extern void MeteorStory_UpdateVisibility(void);

enum
{
    CHAPTER = 0x40F7,
    STEP = 0x40F8,
    STARTED = 0x264,
    FIRST_TARGET_FLAG = 0x265,
    HIDE_DEOXYS = 0x275,
    HIDE_STEVEN = 0x276,
    GAME_CLEAR = 0x864,
    RECORDER = 753,
    TARGET_COUNT = 16,
};

#define EXPORT(address) __attribute__((section(".text." address), used))

EXPORT("status")
void MeteorDebug_Status(void)
{
    u16 i;
    u16 completed = 0;
    u16 status;

    for (i = 0; i < TARGET_COUNT; i++)
        completed += FlagGet(FIRST_TARGET_FLAG + i);
    gSpecialVar_Result = completed;

    if (!FlagGet(STARTED))
        status = 0;
    else if (VarGet(CHAPTER) == 7 && VarGet(STEP) == 0)
        status = 2;
    else if (MeteorStory_FindCurrentTarget() != 0xFFFF)
        status = 1;
    else
        status = 3;
    gSpecialVar_0x8004 = status;
}

static inline __attribute__((always_inline)) u16 ExpectedHideFlag(u16 chapter, u16 step, u16 flag)
{
    if (flag == HIDE_DEOXYS)
        return !(chapter == 6 && step == 3);
    return !(chapter == 2 && step == 1);
}

static inline __attribute__((always_inline)) u16 StageIsSynchronized(u16 index, u16 chapter, u16 step)
{
    u16 i;

    if (!FlagGet(STARTED) || VarGet(CHAPTER) != chapter || VarGet(STEP) != step)
        return 0;
    for (i = 0; i < TARGET_COUNT; i++)
    {
        if (FlagGet(FIRST_TARGET_FLAG + i) != (i < index))
            return 0;
    }
    return FlagGet(HIDE_DEOXYS) == ExpectedHideFlag(chapter, step, HIDE_DEOXYS)
        && FlagGet(HIDE_STEVEN) == ExpectedHideFlag(chapter, step, HIDE_STEVEN);
}

EXPORT("set_stage")
void MeteorDebug_SetStage(void)
{
    u16 index = gSpecialVar_0x8004;
    u16 chapter;
    u16 step;
    u16 i;

    if (index > TARGET_COUNT)
    {
        gSpecialVar_Result = 3;
        return;
    }
    if (!FlagGet(GAME_CLEAR))
    {
        gSpecialVar_Result = 2;
        return;
    }

    if (index == TARGET_COUNT)
    {
        chapter = 7;
        step = 0;
    }
    else
    {
        chapter = sMeteorTargets[index].chapter;
        step = sMeteorTargets[index].step;
    }
    if (StageIsSynchronized(index, chapter, step))
    {
        gSpecialVar_Result = 1;
        return;
    }

    if (!FlagGet(STARTED))
        FlagSet(STARTED);
    if (VarGet(CHAPTER) != chapter)
        VarSet(CHAPTER, chapter);
    if (VarGet(STEP) != step)
        VarSet(STEP, step);
    for (i = 0; i < TARGET_COUNT; i++)
    {
        u16 flag = FIRST_TARGET_FLAG + i;
        u16 wanted = i < index;
        if (FlagGet(flag) != wanted)
        {
            if (wanted)
                FlagSet(flag);
            else
                FlagClear(flag);
        }
    }
    MeteorStory_UpdateVisibility();
    gSpecialVar_Result = 0;
}

EXPORT("complete_current")
void MeteorDebug_CompleteCurrent(void)
{
    u16 index;
    u16 flag;

    if (!FlagGet(STARTED))
    {
        gSpecialVar_Result = 2;
        return;
    }
    index = MeteorStory_FindCurrentTarget();
    if (index >= TARGET_COUNT)
    {
        gSpecialVar_Result = 1;
        return;
    }

    flag = sMeteorTargets[index].flag;
    if (!FlagGet(flag))
        FlagSet(flag);
    MeteorStory_CompleteTarget(index);
    MeteorStory_UpdateVisibility();
    gSpecialVar_Result = 0;
}

EXPORT("repair_recorder")
void MeteorDebug_RepairRecorder(void)
{
    if (CheckBagHasItem(RECORDER, 1))
    {
        gSpecialVar_Result = 1;
        return;
    }
    gSpecialVar_Result = AddBagItem(RECORDER, 1) ? 0 : 2;
}
