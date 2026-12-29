// story_game.inc -- what Story / Cheat Upgrades does in the game itself. Included by b200story.cpp.
//
// Marriage Candidates and Add children came after the published executables, whose base object files are lost, so they
// live here and no executable changes. The DLL holds no game address: b200story_sites.h (generated and proved by
// runtime/tools/gen_b200_story_sites.py) has the runs it searches the live executable for. Each feature is all or none
// by itself: a run not found exactly once leaves the game as it is, and vf2story.log says so.

#include "../common/game_pins.h"
#include "b200story_sites.h"

// ---------------------------------------------------------------- the log beside the DLL
#ifdef B200STORY_TEST
static void Log(const char *) {}
#else
static void Log(const char *line) {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(gModule, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return;
    while (n && path[n - 1] != L'\\') --n;
    static const wchar_t name[] = L"vf2story.log";
    if (!n || n + sizeof(name) / sizeof(name[0]) > MAX_PATH) return;
    lstrcpyW(path + n, name);
    static bool started;
    HANDLE f = CreateFileW(path, started ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           started ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) return;
    started = true;
    DWORD wrote = 0;
    WriteFile(f, line, (DWORD)lstrlenA(line), &wrote, 0);
    WriteFile(f, "\r\n", 2, &wrote, 0);
    CloseHandle(f);
}
#endif

using namespace pins;
static unsigned gStPin[ST_PIN_COUNT];
static bool FindPins(unsigned first, unsigned count) { return Find(kStPins + first, count, gStPin + first); }

// ---------------------------------------------------------------- Marriage Candidates (the owner's item #11)
// The store row Enable Same-Sex Marriage, with Virtual Families 1's three choices and words: Opposite sex (the game's
// own), Same sex, or Either (each new candidate the same or the opposite sex, 50% each, rolled again on Reject with
// Allow Reroll). The choice is the row's one saved byte, 0 / 1 / 2, so a save with the old switch on is Same sex, and
// a game without this DLL reads Either as Same sex. Each purchase (free) is one step to the next choice, saved at once,
// with a message naming it and a Cheat record in the Family History log. runtime/b200_story_sites.py has the two
// places in the game.
enum { CANDIDATES_OPPOSITE, CANDIDATES_SAME, CANDIDATES_EITHER };
static volatile unsigned char *gCandidates;             // the row's byte in the game; 0: the feature is off
static unsigned gGenderBack;                            // GeneratePeepCandidate, after the candidate's sex
typedef int (__cdecl *RandomFn)(int);
typedef unsigned char (__cdecl *RemoveFn)(int);
typedef void *(__cdecl *GetFn)();
typedef void (__thiscall *SaveFn)(void *);
static RandomFn gRandom;
static RemoveFn gNextRemove;
static GetFn gGameState;
static SaveFn gSaveGame;

// 1: turn the candidate to the opposite sex (Either, half the time).
static int __cdecl TurnCandidate() { return *gCandidates == CANDIDATES_EITHER && gRandom(2) != 0 ? 1 : 0; }

// The jump that ends the "head's own sex" branch: EAX is the head's sex (0 or 1); every other register is kept.
__declspec(naked) static void CandidateSex() {
    __asm {
        push eax
        push ecx
        push edx
        call TurnCandidate
        test eax, eax
        pop edx
        pop ecx
        pop eax
        jz back
        xor eax, 1
    back:
        jmp dword ptr [gGenderBack]
    }
}

// The Family History log's own English (a file read back, never shown in the game): LogLine marks those words.
static const wchar_t *LogLine(const wchar_t *english) { return english; }
static const wchar_t *CandidatesLogWords(int choice) {
    if (choice == CANDIDATES_EITHER) return LogLine(L"Either");
    return choice == CANDIDATES_OPPOSITE ? LogLine(L"Opposite sex") : LogLine(L"Same sex");
}
static const wchar_t *CandidatesMessage(int choice) {
    switch (choice) {
    case CANDIDATES_OPPOSITE: return TRW(L"Marriage candidates: Opposite sex");
    case CANDIDATES_EITHER: return TRW(L"Marriage candidates: Either (the same or the opposite sex, 50% each)");
    default: return TRW(L"Marriage candidates: Same sex");
    }
}

// theStringManager's record with this key: the key's bytes once in the data, and one 4-aligned pointer to them at
// +RECORD_KEY of a record.
static unsigned *StringRecord(const char *key) {
    unsigned at = FindOnce(gData, gDataCount, (const unsigned char *)key, 0, (unsigned)lstrlenA(key) + 1), refs = 0, ref = 0;
    for (unsigned r = 0; at && r < gDataCount; ++r)
        for (unsigned p = (gData[r].base + 3) & ~3u; p + 4 <= gData[r].base + gData[r].size; p += 4)
            if (Dword(p) == at) { ++refs; ref = p; }
    if (refs != 1 || !In(gData, gDataCount, ref - ST_RECORD_KEY, 16)) return 0;
    return (unsigned *)(ref - ST_RECORD_KEY);
}
static unsigned *gRowName, *gRowText;

// The row's words in the store, now the three choices' (a translation's, when there is one).
static void NameCandidatesRow() {
    *(volatile unsigned *)&gRowName[ST_RECORD_OVERRIDE / 4] = (unsigned)TRA("Marriage Candidates", 40);
    *(volatile unsigned *)&gRowText[ST_RECORD_OVERRIDE / 4] = (unsigned)TRA(
        "Opposite sex, Same sex or Either (50% each). Each purchase moves on to the next choice, and a message says "
        "which one is now chosen.", 160);
}

static void ShowCandidates(int choice) {
    LeaveFullscreen windowed;
    Message(GetActiveWindow(), CandidatesMessage(choice));
}

// The store's first question of every purchase ("is this row bought again, and so taken away?"): this row takes one
// step and the purchase ends there, exactly as it did when the switch was turned off; every other row as before.
static unsigned char __cdecl StepCandidates(int item) {
    if (item != (int)ST_MARRIAGE_ITEM) return gNextRemove(item);
    const int was = *gCandidates > CANDIDATES_EITHER ? CANDIDATES_SAME : *gCandidates;
    const int now = was == CANDIDATES_EITHER ? CANDIDATES_OPPOSITE : was + 1;
    *gCandidates = (unsigned char)now;
    if (void *state = gGameState()) gSaveGame(state);
    typedef void (__cdecl *CheatFn)(int slot, const wchar_t *what, const wchar_t *detail);
    if (CheatFn cheat = (CheatFn)StoryHistory("B200History_Cheat")) {
        wchar_t detail[120];
        const wchar_t *args[2] = { CandidatesLogWords(was), CandidatesLogWords(now) };
        FormatW(detail, 120, LogLine(L"Marriage candidates: %s -> %s"), args, 2);
        cheat(-1, LogLine(L"Marriage Candidates"), detail);
    }
    ShowCandidates(now);
    return 1;
}

static bool InstallMarriageCandidates() {
    if (!FindPins(0, ST_MARRIAGE_PINS)) return false;
    const unsigned gender = gStPin[ST_PIN_MARRIAGE_GENDER], body = gStPin[ST_PIN_BODY_TYPES];
    const unsigned save = gStPin[ST_PIN_PURCHASE_SAVE];
    const unsigned jump = gender + ST_GENDER_SAME_JUMP, call = gStPin[ST_PIN_STORE_REMOVE] + ST_STORE_REMOVE_CALL;
    const unsigned back = Target(jump), next = Target(call), random = Target(body + ST_RANDOM_CALL);
    const unsigned flag = Dword(gender + ST_GENDER_FLAG);
    gGameState = (GetFn)Target(save + ST_SAVE_GET_CALL);
    gSaveGame = (SaveFn)Target(save + ST_SAVE_CALL);
    if (!back || back != Target(gender + ST_GENDER_STOCK_JUMP) || !next || !random || !gGameState || !gSaveGame ||
        !In(gData, gDataCount, flag, 1))
        return false;
    ((GetFn)gStPin[ST_PIN_STRING_MANAGER_GET])();
    gRowName = StringRecord(ST_ROW_NAME_KEY);
    gRowText = StringRecord(ST_ROW_TEXT_KEY);
    if (!gRowName || !gRowText) return false;
    gRandom = (RandomFn)random;
    gNextRemove = (RemoveFn)next;
    gGenderBack = back;
    gCandidates = (volatile unsigned char *)flag;
    if (!Retarget(jump, (unsigned)&CandidateSex)) { gCandidates = 0; return false; }
    if (!Retarget(call, (unsigned)&StepCandidates)) {
        Retarget(jump, back);                            // all or none
        gCandidates = 0;
        return false;
    }
    NameCandidatesRow();
    return true;
}

// ---------------------------------------------------------------- Add children (the owner's item #12)
// A child put straight into the house, free, with no event, e-mail or popup, by the game's own calls; no byte of the
// game changes. Every check is made here, in Virtual Families 1's order (SPAWN_*).
//   outside 0, Spawn child in house: the couple's own child, made by the twelve-argument SpawnSpecificPeep as
//     CVillager::Impregnate makes a baby, its arguments in the order Impregnate pushes them: the mother's name seed,
//     gender, age, the father's and the mother's names, the father's body and head, the mother's body and head, x, y
//     (0, 0) and not adopted. The look is inherited; one parent in the house stands for both (a same-sex couple: the
//     first parent stands as the father). The skin tone is the parents' (vf2skin_b200.dll's B200Skin_ToneInherit).
//   outside 1, Spawn outside child in house: the three-argument SpawnSpecificPeep (seed 1), as Adoption Services' child
//     (a random look and tone), and its two achievements' progress.
// A typed name (at most 24 bytes) replaces the game's random one. Then the last name (B200LastNames_Spawned), before
// the Family Tree copies the name, AddOffspring (the spawn undone when the tree refuses) and Family History's "Arrived"
// record (B200History_Arrived). Each companion is asked only when it is loaded. The page's closing saves the game.
typedef int (__fastcall *TreeCountFn)(void *tree, void *);
typedef unsigned char *(__fastcall *TreeRecordFn)(void *tree, void *);
typedef unsigned char (__fastcall *AddOffspringFn)(void *tree, void *, void *villager);
typedef int (__fastcall *SpawnOutsideFn)(void *manager, void *, int seed, int gender, int age);
typedef int (__fastcall *SpawnBabyFn)(void *manager, void *, int seed, int gender, int age, const char *fatherName,
                                      const char *motherName, int fatherBody, int fatherHead, int motherBody,
                                      int motherHead, int x, int y, int adopted);
typedef void (__fastcall *ProgressFn)(void *achievement, void *, int which, int by);
static struct {
    unsigned char *manager;
    void *tree, *achievement;
    TreeCountFn emptySlots;
    TreeRecordFn current;
    AddOffspringFn add;
    SpawnOutsideFn spawnOutside;
    SpawnBabyFn spawnBaby;
    ProgressFn progress;
} gKids;

static void *Companion(const wchar_t *dll, const char *name) {
    HMODULE module = GetModuleHandleW(dll);
    return module ? (void *)GetProcAddress(module, name) : 0;
}
static bool AtHome(int slot) {                           // living, in the house (the page's own list)
    int slots[30], n = gHost->people(slots, 30);
    for (int i = 0; i < n; ++i)
        if (slots[i] == slot) return true;
    return false;
}
static unsigned char *Villager(int slot) { return gKids.manager + ST_FIRST_VILLAGER + slot * ST_VILLAGER_SIZE; }
static int Field(const unsigned char *at, unsigned offset) { return *(const int *)(at + offset); }

static int __cdecl SpawnChild(int outside, int gender, int ageUnits, const char *name) {
    const unsigned char *record = gKids.current(gKids.tree, 0);
    if (!record) return SPAWN_NO_FAMILY;
    // Up to 28 Children answers EmptyOffspringSlots itself (its jump at the function's entry)
    const int full = *(const unsigned char *)gKids.emptySlots == 0xE9 ? SPAWN_FULL_28 : SPAWN_FULL_SIX;
    if (gKids.emptySlots(gKids.tree, 0) <= 0) return full;
    if (ageUnits < 2 * 20 || ageUnits > 13 * 20) return SPAWN_AGE;
    const int sex = gender == 1 ? 1 : 0;
    int father = -1, mother = -1, slot;                  // the parents in the house (the record's order)
    if (outside) {
        slot = gKids.spawnOutside(gKids.manager, 0, 1, sex, ageUnits);
    } else {
        for (int k = 0; k < 2; ++k) {
            const unsigned char *peep = record + (k ? ST_RECORD_PARENT_B : ST_RECORD_PARENT_A);
            const int parent = peep[ST_PEEP_VALID] ? Field(peep, ST_PEEP_SLOT) : -1;
            if (parent >= 0 && AtHome(parent)) (k ? mother : father) = parent;
        }
        if (father < 0) father = mother;
        if (mother < 0) mother = father;
        if (father < 0) return SPAWN_NO_PARENT;
        const unsigned char *f = Villager(father) + ST_VILLAGER_BIO, *m = Villager(mother) + ST_VILLAGER_BIO;
        if (Field(f, ST_BIO_GENDER) == 1 && Field(m, ST_BIO_GENDER) == 0) {     // the father is the man
            const unsigned char *bio = f; f = m; m = bio;
            const int was = father; father = mother; mother = was;
        }
        slot = gKids.spawnBaby(gKids.manager, 0, Field(m, ST_BIO_NAME_SEED), sex, ageUnits,
                               (const char *)f + ST_BIO_NAME, (const char *)m + ST_BIO_NAME, Field(f, ST_BIO_BODY),
                               Field(f, ST_BIO_HEAD), Field(m, ST_BIO_BODY), Field(m, ST_BIO_HEAD), 0, 0, 0);
    }
    if (slot < 0) return SPAWN_HOUSE_FULL;
    unsigned char *child = Villager(slot);
    if (name && name[0]) {
        char *field = (char *)child + ST_VILLAGER_BIO + ST_BIO_NAME;
        strncpy_s(field, kNameField + 1, name, kNameField);
    }
    typedef int (__cdecl *LastNameFn)(void *villager, int adopted, int a, int b);
    if (LastNameFn last = (LastNameFn)Companion(L"vf2lastnames_b200.dll", "B200LastNames_Spawned"))
        last(child, outside ? 1 : 0, father, mother);
    if (!gKids.add(gKids.tree, 0, child)) {
        child[ST_VILLAGER_ACTIVE] = 0;                   // as the patcher's Adoption Services choice undoes a spawn
        return full;
    }
    if (outside) {
        gKids.progress(gKids.achievement, 0, 0x0C, 1);   // as The Little Visitor's "Adopt" choice
        gKids.progress(gKids.achievement, 0, 0x0D, 1);
    } else {
        typedef int (__cdecl *InheritFn)(int slot, int a, int b);
        if (InheritFn inherit = (InheritFn)Companion(L"vf2skin_b200.dll", "B200Skin_ToneInherit"))
            inherit(slot, father, mother);
    }
    typedef void (__cdecl *ArrivedFn)(int slot, int how, int a, int b);
    if (ArrivedFn arrived = (ArrivedFn)Companion(L"vf2history_b200.dll", "B200History_Arrived"))
        arrived(slot, outside ? 2 : 1, father, mother);
    return SPAWN_DONE;
}

static bool InstallAddChildren() {
    if (!FindPins(ST_MARRIAGE_PINS, ST_PIN_COUNT - ST_MARRIAGE_PINS)) return false;
    const unsigned adopt = gStPin[ST_PIN_ADOPTION], baby = gStPin[ST_PIN_IMPREGNATE];
    const unsigned manager = Dword(adopt + ST_ADOPT_MANAGER), tree = Dword(adopt + ST_ADOPT_TREE);
    const unsigned achievement = Dword(adopt + ST_ADOPT_ACHIEVEMENT);
    const unsigned empty = Target(baby + ST_IMPREGNATE_EMPTY_CALL), progress = Target(adopt + ST_ADOPT_PROGRESS_CALL);
    // the other companions may have taken the calls of SpawnSpecificPeep and AddOffspring, so those are not compared
    if (!empty || !progress || tree != Dword(baby + ST_IMPREGNATE_TREE) || !In(gData, gDataCount, tree, 8) ||
        !In(gData, gDataCount, manager, ST_FIRST_VILLAGER) || !In(gData, gDataCount, achievement, 4))
        return false;
    gKids.manager = (unsigned char *)manager;
    gKids.tree = (void *)tree;
    gKids.achievement = (void *)achievement;
    gKids.emptySlots = (TreeCountFn)empty;
    gKids.current = (TreeRecordFn)gStPin[ST_PIN_CURRENT_FAMILY];
    gKids.add = (AddOffspringFn)gStPin[ST_PIN_ADD_OFFSPRING];
    gKids.spawnOutside = (SpawnOutsideFn)gStPin[ST_PIN_SPAWN_CHILD];
    gKids.spawnBaby = (SpawnBabyFn)gStPin[ST_PIN_SPAWN_BABY];
    gKids.progress = (ProgressFn)progress;
    gSpawnChild = SpawnChild;
    return true;
}

// Once, from B200Story_Startup.
static void StartStoryGame() {
    static bool started;
    if (started) return;
    started = true;
    if (!InstallMarriageCandidates())
        Log("Marriage Candidates: not the code it knows, nothing changed; the row is Enable Same-Sex Marriage as before");
    if (!InstallAddChildren())
        Log("Add children: not the code it knows, nothing changed; its area on the page is grayed out");
}

#ifdef B200STORY_TEST
extern "C" __declspec(dllexport) int __cdecl B200Story_TestMarriage() { return InstallMarriageCandidates() ? 1 : 0; }
extern "C" __declspec(dllexport) unsigned __cdecl B200Story_TestCandidates() { return (unsigned)gCandidates; }
extern "C" __declspec(dllexport) int __cdecl B200Story_TestChildren(const VF2StoryHost *host) {
    gHost = host;
    return InstallAddChildren() ? 1 : 0;
}
extern "C" __declspec(dllexport) int __cdecl B200Story_TestSpawn(int outside, int gender, int age, const char *name) {
    return gSpawnChild(outside, gender, age, name);
}
#endif
