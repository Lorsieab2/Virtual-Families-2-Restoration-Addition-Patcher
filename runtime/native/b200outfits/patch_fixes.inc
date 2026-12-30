// patch_fixes.inc -- four fixes in memory, three of them in the patcher's own code of the executable. Included by b200outfits.cpp.
//
// The published executables' base object files are lost, so the code the patcher once added to them can no longer be
// changed there; vf2outfits_b200.dll, which starts Fix Vanilla Game Bugs' other fixes, makes these in memory.
// They have nothing to do with Outfit Pictures and are installed without it. runtime/b200_patchfix_sites.py says what
// each run is; each fix is all or none by itself, and the log beside the DLL names one that was not installed.

#include "../common/b200patchfix_sites.h"

// ---------------------------------------------------------------- a full tray refuses an added outfit or hairstyle
// The store asks ToolTray.IsSlotAvailable() only for item ids below E1h. The added outfits and hairstyles go into the
// tray too, so with a full tray the store took the price and AddItem then added nothing. The question every other row
// is asked, how many are left, answers 0 for them while the tray is full (which refuses the click before the price is
// taken), and the refusal's line is the game's own "tray is full". The game's own IsSlotAvailable is asked, so
// Scrollable Item Slots' whole list counts.
typedef unsigned char (__fastcall *SlotFreeFn)(void *tray, void *);
typedef int (__fastcall *CountLeftFn)(void *inventory, void *, int item);
static void *gTray;
static SlotFreeFn gSlotFree;
static CountLeftFn gCountLeft;
static unsigned gLineText;                              // theStringManager::GetString

static bool TrayRow(int item) {
    const unsigned i = (unsigned)item;
    return i - PF_OUTFIT_FEMALE_ITEM < PF_OUTFIT_ITEMS || i - PF_OUTFIT_MALE_ITEM < PF_OUTFIT_ITEMS ||
           i - PF_HEAD_FEMALE_ITEM < PF_HEAD_ITEMS || i - PF_HEAD_MALE_ITEM < PF_HEAD_ITEMS;
}
static bool NoRoomFor(int item) { return TrayRow(item) && !gSlotFree(gTray, 0); }

static int __fastcall CountLeft(void *inventory, void *, int item) {
    return NoRoomFor(item) ? 0 : gCountLeft(inventory, 0, item);
}
static int __cdecl RefusalLine(const unsigned char *store, int line) {
    return line == (int)PF_LINE_NOT_AVAILABLE && NoRoomFor(*(const int *)(store + PF_STORE_ITEM)) ? (int)PF_LINE_TRAY_FULL : line;
}
// The call of GetString for a refused row: edi is the store, the line's id is on the stack, ecx is the string manager.
__declspec(naked) static void RefusalText() {
    __asm {
        push ecx
        push dword ptr [esp + 8]
        push edi
        call RefusalLine
        add esp, 8
        pop ecx
        mov dword ptr [esp + 4], eax
        jmp dword ptr [gLineText]
    }
}

static bool InstallFullTray() {
    unsigned at[PF_FULL_TRAY_PINS];
    if (!pins::Find(kPf_full_tray, PF_FULL_TRAY_PINS, at)) return false;
    const unsigned run = at[PF_STORE_REFUSAL];
    gTray = (void *)pins::Dword(run + PF_REFUSAL_TRAY);
    gSlotFree = (SlotFreeFn)pins::CallNow(run + PF_REFUSAL_SLOT_CALL);
    gCountLeft = (CountLeftFn)pins::CallNow(run + PF_REFUSAL_COUNT_CALL);
    gLineText = pins::CallNow(run + PF_REFUSAL_LINE_CALL);
    const pins::NewCall calls[] = { { run + PF_REFUSAL_COUNT_CALL, (unsigned)&CountLeft },
                                    { run + PF_REFUSAL_LINE_CALL, (unsigned)&RefusalText } };
    return pins::RetargetAll(calls, 2);
}

// ---------------------------------------------------------------- a drop on added furniture is a behavior of its own
// The executable called the behavior's handler directly, so the villager kept the id of what they did BEFORE at
// +1BBA0h, and theMainScene::InvokeReward (praise) trained and restarted that. CVillager::NewBehavior records the id,
// counts the behavior up and runs the handler registered for it, which is the one the executable called.
typedef void (__fastcall *NewBehaviorFn)(void *villager, void *, int behavior, int *data);
static NewBehaviorFn gNewBehavior;

static void StartBehavior(void *villager, int behavior) {
    int data = 0;
    gNewBehavior(villager, 0, behavior, &data);
}
static void __cdecl DropBikeRun(void *villager) { StartBehavior(villager, PF_BEHAVIOR_BIKE_RUN); }
static void __cdecl DropBikeWalk(void *villager) { StartBehavior(villager, PF_BEHAVIOR_BIKE_WALK); }
static void __cdecl DropGym(void *villager) { StartBehavior(villager, PF_BEHAVIOR_GYM); }
static void __cdecl DropYoga(void *villager) { StartBehavior(villager, PF_BEHAVIOR_YOGA); }
static void __cdecl DropPingPong(void *villager) { StartBehavior(villager, PF_BEHAVIOR_PING); }

// 1 installed, 0 this executable has none of these drops (built without the furniture behaviors), -1 not known.
static int InstallDrops() {
    unsigned at[PF_DROPS_PINS];
    pins::ReadSections();
    if (!pins::FindOnce(pins::gCode, pins::gCodeCount, kPf_drops[PF_DROP_ADDED].bytes, kPf_drops[PF_DROP_ADDED].mask,
                        kPf_drops[PF_DROP_ADDED].len))
        return 0;
    if (!pins::Find(kPf_drops, PF_DROPS_PINS, at)) return -1;
    const unsigned run = at[PF_DROP_ADDED], tail = at[PF_DROP_TAIL];
    const unsigned yoga = run + PF_DROP_YOGA_JUMP, ping = run + PF_DROP_PING_JUMP;
    if (yoga + 4 + pins::Dword(yoga) != tail + PF_TAIL_YOGA_CALL - 1 ||
        ping + 4 + pins::Dword(ping) != tail + PF_TAIL_PING_CALL - 1)
        return -1;
    gNewBehavior = (NewBehaviorFn)pins::CallNow(run + PF_DROP_NEW_BEHAVIOR_CALL);
    const pins::NewCall calls[] = { { run + PF_DROP_BIKE_RUN_CALL, (unsigned)&DropBikeRun },
                                    { run + PF_DROP_BIKE_WALK_CALL, (unsigned)&DropBikeWalk },
                                    { run + PF_DROP_GYM_CALL, (unsigned)&DropGym },
                                    { tail + PF_TAIL_YOGA_CALL, (unsigned)&DropYoga },
                                    { tail + PF_TAIL_PING_CALL, (unsigned)&DropPingPong } };
    return pins::RetargetAll(calls, 5) ? 1 : -1;
}

// ---------------------------------------------------------------- full spas and interrupted preparers
// The mobile furniture's own choice of an action (VF2TryStartMobileFurnitureAutonomous) gave the spa lounger its share
// of the draw whenever one is in the house, taken or not, and the action then refused; now a lounger must be free, by
// the same test the action makes. And the two lists of who is preparing a picnic or patio drinks know someone is done
// by CVillager::NewBehavior's count, which these actions never go through: someone dropped elsewhere, or starting
// another of them, kept the place and nobody else could prepare. They are taken off both lists first; a new preparation
// puts them back itself.
struct Preparer { void *villager; int rest[3]; };
typedef unsigned char (__cdecl *OccupiedFn)(void *villager, int record, void **who);
typedef int (__cdecl *WalkerFn)(void *villager);
static Preparer *gPreparers[2];
static const int *gRecordCount;
static const unsigned char *gRecords;
static void *const *gClaims;                            // SPA_CLAIMS of { villager, the lounger's handle }
static OccupiedFn gOccupied;
static WalkerFn gWalker;
static unsigned gFeetPos, gRoll;

static void __cdecl ForgetPreparer(void *villager) {
    for (int list = 0; list < 2; ++list)
        for (unsigned i = 0; i < PF_PREPARER_COUNT; ++i)
            if (gPreparers[list][i].villager == villager) gPreparers[list][i].villager = 0;
}

// VF2FindFreeSpaLoungerSlot: a spa lounger in the house nobody is receiving a treatment on, or walking to.
static int __cdecl FreeSpaLounger(void *villager) {
    const int count = *gRecordCount;
    if (count < 0 || count > (int)PF_RECORDS_MOST) return 0;
    for (int slot = 0; slot < count; ++slot) {
        const int *record = (const int *)(gRecords + slot * PF_RECORD_SIZE);
        if (!(record[3] & 1) || (record[0] != (int)PF_SPA_INVISIBLE_ITEM && record[0] != (int)PF_SPA_ITEM)) continue;
        if (gOccupied(villager, slot, 0)) continue;
        bool claimed = false;
        for (unsigned i = 0; i < PF_SPA_CLAIMS && !claimed; ++i) {
            void *walker = gClaims[i * 2];
            claimed = walker && walker != villager && (int)gClaims[i * 2 + 1] == record[1] && gWalker(walker) >= 0;
        }
        if (!claimed) return 1;
    }
    return 0;
}

// The two calls of FurnitureManager.IsInWorld(a spa lounger's item), thiscall, ret 4: esi is the villager.
__declspec(naked) static void SpaInDraw() {
    __asm {
        push esi
        call FreeSpaLounger
        add esp, 4
        ret 4
    }
}
// The draw's GetRandom(int), cdecl: esi is the villager, edi the weight of the game's own actions (below it, those go
// on; from it, one of the furniture's actions starts).
__declspec(naked) static void RollAction() {
    __asm {
        push dword ptr [esp + 4]
        call dword ptr [gRoll]
        add esp, 4
        cmp eax, edi
        jb done
        push eax
        push esi
        call ForgetPreparer
        add esp, 4
        pop eax
    done:
        ret
    }
}
// The drop's first call, villager.FeetPos(&point), thiscall.
__declspec(naked) static void DropFeetPos() {
    __asm {
        push ecx
        push ecx
        call ForgetPreparer
        add esp, 4
        pop ecx
        jmp dword ptr [gFeetPos]
    }
}

static bool InstallPreparers() {
    unsigned at[PF_PREPARERS_PINS];
    if (!pins::Find(kPf_preparers, PF_PREPARERS_PINS, at)) return false;
    const unsigned spa = at[PF_AUTO_SPA], roll = at[PF_AUTO_ROLL], head = at[PF_DROP_HEAD], test = at[PF_SPA_FREE];
    gPreparers[0] = (Preparer *)pins::Dword(at[PF_AUTO_PICNIC] + PF_PICNIC_LIST);
    gPreparers[1] = (Preparer *)pins::Dword(at[PF_AUTO_PATIO] + PF_PATIO_LIST);
    gRecords = (const unsigned char *)pins::Dword(test + PF_FREE_ITEM);
    gRecordCount = (const int *)pins::Dword(test + PF_FREE_COUNT);
    gClaims = (void *const *)pins::Dword(test + PF_FREE_CLAIMS);
    if (pins::Dword(test + PF_FREE_HANDLE) != (unsigned)gRecords + 4 ||
        pins::Dword(test + PF_FREE_FLAGS) != (unsigned)gRecords + 12)
        return false;
    for (int list = 0; list < 2; ++list)
        if (!pins::In(pins::gData, pins::gDataCount, (unsigned)gPreparers[list], PF_PREPARER_COUNT * PF_PREPARER_SIZE))
            return false;
    gOccupied = (OccupiedFn)pins::CallNow(test + PF_FREE_OCCUPANT_CALL);
    gWalker = (WalkerFn)pins::CallNow(test + PF_FREE_WALKER_CALL);
    gFeetPos = pins::CallNow(head + PF_HEAD_FEET_CALL);
    gRoll = pins::CallNow(roll + PF_ROLL_CALL);
    const pins::NewCall calls[] = { { spa + PF_SPA_FIRST_CALL, (unsigned)&SpaInDraw },
                                    { spa + PF_SPA_SECOND_CALL, (unsigned)&SpaInDraw },
                                    { roll + PF_ROLL_CALL, (unsigned)&RollAction },
                                    { head + PF_HEAD_FEET_CALL, (unsigned)&DropFeetPos } };
    return pins::RetargetAll(calls, 4);
}

// ---------------------------------------------------------------- a family has no scientists
// Picking up a collectible the family already has shows line 79Bh, "Collecting an item for the scientists", left over
// from Virtual Villagers (the owner, 2026-12-30: "Collecting another item"). The game's own record of the line gets the
// new words as its override, which theStringManager::GetString returns first; its text stays, so a translation of the
// line still finds it and, set later by vf2tr_b200.dll, takes this override's place (one set before stays). The
// manager is built first: its constructor clears every override.
struct GameLine { unsigned id; const char *key; const char *text; const char *shown; };

static bool InstallCollectText() {
    static const char stock[] = "Collecting an item for the scientists";
    unsigned at[PF_COLLECT_TEXT_PINS];
    if (!pins::Find(kPf_collect_text, PF_COLLECT_TEXT_PINS, at)) return false;
    const unsigned index = pins::Dword(at[PF_STRING_SCAN] + PF_SCAN_INDEX);
    if (pins::Dword(at[PF_STRING_SCAN] + PF_SCAN_MAX_ID) <= PF_COLLECT_AGAIN_LINE ||
        !pins::In(pins::gData, pins::gDataCount, index, 4 * (PF_COLLECT_AGAIN_LINE + 1)))
        return false;
    if (!((void *(__cdecl *)())at[PF_STRING_GET])()) return false;
    GameLine *line = ((GameLine **)index)[PF_COLLECT_AGAIN_LINE];
    if (!pins::In(pins::gData, pins::gDataCount, (unsigned)line, sizeof(GameLine)) || line->id != PF_COLLECT_AGAIN_LINE ||
        !pins::In(pins::gData, pins::gDataCount, (unsigned)line->text, sizeof stock))
        return false;
    for (unsigned i = 0; i < sizeof stock; ++i)
        if (line->text[i] != stock[i]) return false;
    if (!line->shown) line->shown = "Collecting another item";
    return true;
}

#ifndef B200OUTFITS_TEST
// Once, from B200Outfits_Startup.
static void InstallPatchFixes() {
    if (!InstallFullTray())
        Log("The full tray's refusal of added outfits and hairstyles: the executable could not be proved, nothing changed");
    if (InstallDrops() < 0)
        Log("Drops on added furniture: the executable could not be proved, nothing changed");
    if (!InstallPreparers())
        Log("Full spas and interrupted preparers: the executable could not be proved, nothing changed");
    if (!InstallCollectText())
        Log("The words for a collectible the family already has: the executable could not be proved, nothing changed");
}

#else
extern "C" __declspec(dllexport) int __cdecl B200Outfits_TestPatchFixes() {
    const int tray = InstallFullTray() ? 1 : 0, drops = InstallDrops(), preparers = InstallPreparers() ? 1 : 0;
    const int words = InstallCollectText() ? 16 : 0;
    return tray | (drops == 1 ? 2 : drops < 0 ? 8 : 0) | (preparers ? 4 : 0) | words;
}
#endif
