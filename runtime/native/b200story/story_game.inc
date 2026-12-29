// story_game.inc -- what Story / Cheat Upgrades does in the game itself. Included by b200story.cpp.
//
// Marriage Candidates and Add children came after the published executables, whose base object files are lost, so they
// live here and no executable changes. The DLL holds no game address: b200story_sites.h (generated and proved by
// runtime/tools/gen_b200_story_sites.py) has the runs it searches the live executable for. Each feature is all or none
// by itself: a run not found exactly once leaves the game as it is, and vf2story.log says so.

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

// ---------------------------------------------------------------- the runs in the live executable
struct ImageRange { unsigned base, size; };
enum { MAX_RANGES = 24 };
static ImageRange gCode[MAX_RANGES], gData[MAX_RANGES];      // the executable sections, and the others
static unsigned gCodeCount, gDataCount;
static unsigned gStPin[ST_PIN_COUNT];

static void ReadSections() {
    gCodeCount = gDataCount = 0;
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    if (!exe) return;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        ImageRange r = { (unsigned)exe + s[i].VirtualAddress, s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData };
        if (s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) { if (gCodeCount < MAX_RANGES) gCode[gCodeCount++] = r; }
        else if ((s[i].Characteristics & IMAGE_SCN_MEM_READ) && gDataCount < MAX_RANGES) gData[gDataCount++] = r;
    }
}

static bool In(const ImageRange *ranges, unsigned count, unsigned va, unsigned size) {
    for (unsigned i = 0; i < count; ++i)
        if (va >= ranges[i].base && va - ranges[i].base <= ranges[i].size && size <= ranges[i].size - (va - ranges[i].base))
            return true;
    return false;
}

// The one place of these bytes (mask 1: any byte) in the ranges; 0 when there is none or more than one.
static unsigned FindOnce(const ImageRange *ranges, unsigned count, const unsigned char *bytes, const unsigned char *mask,
                         unsigned len) {
    unsigned hits = 0, at = 0, key = 0;
    while (mask && key < len && mask[key]) ++key;
    if (key == len) return 0;
    for (unsigned r = 0; r < count; ++r) {
        if (ranges[r].size < len) continue;
        const unsigned char *base = (const unsigned char *)ranges[r].base;
        for (unsigned pos = 0; pos <= ranges[r].size - len; ++pos) {
            if (base[pos + key] != bytes[key]) continue;
            unsigned i = 0;
            while (i < len && ((mask && mask[i]) || base[pos + i] == bytes[i])) ++i;
            if (i != len) continue;
            if (++hits > 1) return 0;
            at = (unsigned)base + pos;
        }
    }
    return at;
}

static bool FindPins(unsigned first, unsigned count) {
    ReadSections();
    for (unsigned i = first; i < first + count; ++i) {
        const StPin &pin = kStPins[i];
        gStPin[i] = FindOnce(gCode, gCodeCount, pin.bytes, pin.mask, pin.len);
        if (!gStPin[i]) return false;
    }
    return true;
}

static unsigned Dword(unsigned at) { return *(const unsigned *)at; }
static unsigned Target(unsigned at) {                    // where a call or jmp rel32 goes; 0: not in the game's code
    unsigned to = at + 5 + Dword(at + 1);
    return In(gCode, gCodeCount, to, 1) ? to : 0;
}
static bool Retarget(unsigned at, unsigned to) {
    DWORD old = 0;
    if (!VirtualProtect((void *)(at + 1), 4, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(volatile unsigned *)(at + 1) = to - (at + 5);
    DWORD ignored = 0;
    VirtualProtect((void *)(at + 1), 4, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)at, 5);
    return true;
}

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

static const wchar_t *CandidatesLogWords(int choice) {   // the Family History log's own English
    return choice == CANDIDATES_OPPOSITE ? L"Opposite sex" : choice == CANDIDATES_EITHER ? L"Either" : L"Same sex";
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
        FormatW(detail, 120, L"Marriage candidates: %s -> %s", args, 2);
        cheat(-1, L"Marriage Candidates", detail);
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

// Once, from B200Story_Startup.
static void StartStoryGame() {
    static bool started;
    if (started) return;
    started = true;
    if (!InstallMarriageCandidates())
        Log("Marriage Candidates: this executable's code is not the one it knows. Nothing was changed; the store row is "
            "Enable Same-Sex Marriage, as before.");
}

#ifdef B200STORY_TEST
extern "C" __declspec(dllexport) int __cdecl B200Story_TestMarriage() { return InstallMarriageCandidates() ? 1 : 0; }
extern "C" __declspec(dllexport) unsigned __cdecl B200Story_TestCandidates() { return (unsigned)gCandidates; }
#endif
