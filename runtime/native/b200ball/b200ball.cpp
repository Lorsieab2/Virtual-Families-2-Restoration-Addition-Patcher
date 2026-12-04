// vf2ball_b200.dll -- "Add the Red Ball", the companion DLL for the B200 Virtual Families 2 executable. One feature,
// one DLL: nothing else is installed here.
//
// The Ball is Virtual Families 1's red ball, and Virtual Families 2 still has all of it: item 3 of the item table (one
// in stock, never used up, $10, "Ball"), its picture (InventoryItems.png cell 4, the same as Virtual Families 1's),
// its shadow (ball_shadow.png) and every line of its code (CBall: dropped out of the tray it flies off the way the
// mouse moved and bounces off walls and the ground; a click picks it up again; the game saves and loads it). No store
// page lists it, so the game never sells it (Virtual Families 1 is the same: its Flea Market's first place is the
// Ball until the store's first opening overwrites it). This DLL lists it as the Flea Market's first row, and gives
// it the store text its long line (39Bh) never had: that line is a placeholder, "Long Descrption" three times.
//
// How (runtime/b200_ball_sites.py has every step and its proof): CInventoryManager::GetCategoryItemCount and
// GetCategoryItem begin, in every variant, with the patcher's head, a cdecl call of the executable's
// VF2GetExpandedFleaMarketCount / Item whose answer is returned unless it is -1. The DLL points those two calls at
// BallCount / BallItem below, which take the same arguments:
//   * any page but the Flea Market (category 0Fh), or a call made from inside BallCount / BallItem: the executable's
//     function, unchanged;
//   * the Flea Market: the count is the page's own count plus one; row 0 is the Ball and row n + 1 is the page's own
//     row n. The page's own answers are the game's whole function, called again while Inside is set, so the inner
//     head goes straight to the executable's function: all 36 goods, or the game's own 5, as the "All 36 Flea Market
//     goods" setting says.
// Everything else is the game's own: the price, the stock (one; then the owned checkmark), the tray, the picture,
// the throw, the bounce and the pick-up. The first time row 0 is asked for, the DLL sets the override of the game's
// own record of line 39Bh (theStringManager's localisation hook: GetString returns the override when it is not 0) to
// the Ball's text, translated by vf2tr_b200.dll when a translation has it. Nothing else is written.
//
// The B200 executable is RELOCATED (DYNAMICBASE) and each of the 32 matrix variants links to different addresses,
// so this DLL holds NO game address. b200ball_sites.h (generated and proved by runtime/tools/gen_b200_ball_sites.py)
// holds the two heads with wildcards where a relocated field or a call displacement sits; Resolve() finds each in
// the live image exactly once. The string record is found by its key's text.
//
// vf2outfits_b200.dll (Fix Vanilla Game Bugs, started by the executable's loader from theGame::Init) starts this DLL
// when the patcher put it beside that one, and calls B200Ball_Startup(). Installing is: setting -> resolve -> plan
// -> apply, all or nothing. With RedBall off (or missing) in vf2ball.ini, or anything the resolver cannot prove,
// NOTHING is written and the game keeps B200's own bytes.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200ball_sites.h"

// ---------------------------------------------------------------- status block
// B200Ball_Status: what this launch installed, and what the Flea Market has asked. Layout version 1:
//   magic 'B2BL', version, requested (1 = setting on), resolved (1 = both heads found and proved), installed (1 =
//   both writes live), writeMask (bit w: write w live), counts (Flea Market counts answered with the Ball), rows
//   (times row 0, the Ball, was given), textSet (times the Ball's text was put in line 39Bh's override; 0 when the
//   record was not found), textMissing (1 when line 39Bh's record could not be found: the row shows the game's own
//   placeholder)
struct BallStatus {
    unsigned magic;
    unsigned version;
    unsigned requested;
    unsigned resolved;
    unsigned installed;
    unsigned writeMask;
    unsigned counts;
    unsigned rows;
    unsigned textSet;
    unsigned textMissing;
};
extern "C" __declspec(dllexport) volatile BallStatus B200Ball_Status = {
    BALL_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0, 0 };

static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];

// The two call sites (the 32-bit displacement follows the E8 byte), the functions they called and the two
// functions they are in.
static unsigned CountCall, ItemCall;
static unsigned CountHelper, ItemHelper;
static unsigned CountFn, ItemFn;

// path = Folder + name (no C runtime). False if it does not fit.
static bool InFolder(const wchar_t *name, wchar_t *path) {
    unsigned n = 0;
    while (Folder[n]) { if (n + 1 >= MAX_PATH) return false; path[n] = Folder[n]; ++n; }
    for (unsigned i = 0; name[i]; ++i) { if (n + 1 >= MAX_PATH) return false; path[n++] = name[i]; }
    path[n] = 0;
    return true;
}

// ---------------------------------------------------------------- log
// vf2ball.log beside the DLL: one short record of what this launch installed.
#ifdef B200BALL_TEST
static void Log(const char *) {}
#else
static bool LogStarted;
static void Log(const char *line) {
    wchar_t path[MAX_PATH];
    if (!InFolder(L"vf2ball.log", path)) return;
    HANDLE f = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    unsigned n = 0;
    while (line[n]) ++n;
    DWORD wrote = 0;
    WriteFile(f, line, n, &wrote, 0);
    WriteFile(f, "\r\n", 2, &wrote, 0);
    CloseHandle(f);
}
#endif

// ---------------------------------------------------------------- Translations
// The Ball's text is asked of the Translations DLL (vf2tr_b200.dll) by its English (TRA marks it; the translations
// template lists it: runtime/tools/gen_vf2_patch_strings.py). Without it, or with no translation of it, the English.
typedef const char *(__cdecl *TrTextAFn)(const char *, int);
static const char *TrTextA(const char *english, int room) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextAFn fn = module ? (TrTextAFn)GetProcAddress(module, "B200Tr_TextA") : 0;
    const char *shown = fn ? fn(english, room) : english;
    return shown ? shown : english;
}
#define TRA(text, room) TrTextA(text, room)

// ================================================================ resolver
struct ImageRange { unsigned base, size; };
static const unsigned kMaxRanges = 40;

// code: executable sections; data: readable non-executable sections; writable: those of them that are writable.
static bool LiveSections(ImageRange *code, unsigned *codeCount, ImageRange *data, unsigned *dataCount,
                         ImageRange *writable, unsigned *writableCount) {
    HMODULE exe = GetModuleHandleW(0);
    *codeCount = *dataCount = *writableCount = 0;
    if (!exe) return false;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        if (s[i].SizeOfRawData < size) size = s[i].SizeOfRawData;     // only bytes the file backs
        ImageRange r = { (unsigned)exe + s[i].VirtualAddress, size };
        DWORD ch = s[i].Characteristics;
        if (ch & IMAGE_SCN_MEM_EXECUTE) {
            if (*codeCount < kMaxRanges) code[(*codeCount)++] = r;
        } else if (ch & IMAGE_SCN_MEM_READ) {
            if (*dataCount < kMaxRanges) data[(*dataCount)++] = r;
            if ((ch & IMAGE_SCN_MEM_WRITE) && *writableCount < kMaxRanges) writable[(*writableCount)++] = r;
        }
    }
    return *codeCount != 0;
}

static bool InRanges(const ImageRange *ranges, unsigned count, unsigned va, unsigned len) {
    for (unsigned r = 0; r < count; ++r)
        if (va >= ranges[r].base && va - ranges[r].base + len <= ranges[r].size) return true;
    return false;
}

// Find `pat` (mask 1 = wildcard; 0 = none) in [base, base+size). Counts matches up to 2 in *hits; returns the
// first.
static unsigned ScanPattern(const unsigned char *base, unsigned size, const unsigned char *pat,
                            const unsigned char *mask, unsigned len, unsigned *hits) {
    unsigned first = 0, key = 0;
    while (key < len && mask && mask[key]) ++key;
    if (key == len || size < len) return 0;
    unsigned last = size - len;
    for (unsigned pos = 0; pos <= last; ++pos) {
        if (base[pos + key] != pat[key]) continue;
        unsigned i = 0;
        while (i < len && ((mask && mask[i]) || base[pos + i] == pat[i])) ++i;
        if (i == len) {
            if (!*hits) first = (unsigned)base + pos;
            if (++*hits >= 2) return first;
        }
    }
    return first;
}

static unsigned FindOnce(const ImageRange *ranges, unsigned count, const unsigned char *pat,
                         const unsigned char *mask, unsigned len) {
    unsigned hits = 0, at = 0;
    for (unsigned r = 0; r < count && hits < 2; ++r) {
        unsigned h = 0;
        unsigned found = ScanPattern((const unsigned char *)ranges[r].base, ranges[r].size, pat, mask, len, &h);
        if (h) { if (!hits) at = found; hits += h; }
    }
    return hits == 1 ? at : 0;
}

// Resolve both heads in the live executable. False (and a log line) on the first thing that is not exactly as the
// core variant has it.
static bool Resolve() {
    static ImageRange code[kMaxRanges], data[kMaxRanges], writable[kMaxRanges];
    unsigned codeCount = 0, dataCount = 0, writableCount = 0;
    if (!LiveSections(code, &codeCount, data, &dataCount, writable, &writableCount)) return false;
    unsigned fn[2], call[2], target[2];
    for (unsigned i = 0; i < 2; ++i) {
        const BallPin &pin = BALL_PINS[i];
        fn[i] = FindOnce(code, codeCount, pin.bytes, pin.mask, pin.len);
        if (!fn[i]) { Log("a head is not found exactly once"); return false; }
        call[i] = fn[i] + pin.call;
        if (*(const unsigned char *)call[i] != 0xE8) { Log("a head has no call at its site"); return false; }
        target[i] = call[i] + 5 + *(const unsigned *)(call[i] + 1);
        if (!InRanges(code, codeCount, target[i], 1)) { Log("a head's call leaves the code"); return false; }
    }
    CountFn = fn[0]; CountCall = call[0]; CountHelper = target[0];
    ItemFn = fn[1]; ItemCall = call[1]; ItemHelper = target[1];
    return true;
}

// ================================================================ module: the Ball's row
typedef int (__cdecl *ExpandedCountFn)(void *inventory, int category);
typedef int (__cdecl *ExpandedItemFn)(void *inventory, int category, int index);
// The game's thiscall functions (ret 4 / ret 8): __fastcall with edx unused has the same frame.
typedef int (__fastcall *CategoryCountFn)(void *inventory, void *, int category);
typedef int (__fastcall *CategoryItemFn)(void *inventory, void *, int category, int index);

static int Inside;    // set while the DLL asks the game's own function for the page's own answer

static const char *ShownText;    // what the DLL last put in line 39Bh's override
static unsigned *LongDescRecord;  // the game's record of line 39Bh {id, key*, text*, override*}, or 0
static bool RecordSearched;

// The record of line 39Bh, found by its key's text: the key's bytes (with their zero) exactly once outside the code,
// then exactly one 4-aligned dword in a writable section that points to them, at +RECORD_KEY of a record whose id is
// line 39Bh and whose text pointer stays inside the image's data. 0 if anything differs.
static unsigned *FindLongDescRecord() {
    static ImageRange code[kMaxRanges], data[kMaxRanges], writable[kMaxRanges];
    unsigned codeCount = 0, dataCount = 0, writableCount = 0;
    if (!LiveSections(code, &codeCount, data, &dataCount, writable, &writableCount)) return 0;
    static const char key[] = BALL_LONG_DESC_KEY;
    unsigned at = FindOnce(data, dataCount, (const unsigned char *)key, 0, sizeof(key));
    if (!at) return 0;
    unsigned refs = 0, ref = 0;
    for (unsigned r = 0; r < writableCount; ++r) {
        unsigned start = (writable[r].base + 3) & ~3u, end = writable[r].base + writable[r].size;
        for (unsigned p = start; p + 4 <= end; p += 4)
            if (*(const unsigned *)p == at) { ++refs; ref = p; }
    }
    if (refs != 1) return 0;
    unsigned *record = (unsigned *)(ref - BALL_RECORD_KEY);
    if (!InRanges(writable, writableCount, (unsigned)record, 16)) return 0;
    if (record[0] != BALL_LONG_DESC_ID) return 0;
    if (!InRanges(data, dataCount, record[BALL_RECORD_TEXT / 4], 1)) return 0;
    return record;
}

// Line 39Bh's override: the Ball's text (its translation when vf2tr_b200.dll has one). Set again only when it is not
// what this DLL put there (the string manager's constructor, or another DLL, changed it).
static void ShowBallText() {
    if (!RecordSearched) {
        RecordSearched = true;
        LongDescRecord = FindLongDescRecord();
        if (!LongDescRecord) { B200Ball_Status.textMissing = 1; Log("line 39Bh's record was not found"); }
    }
    if (!LongDescRecord) return;
    volatile unsigned *override = (volatile unsigned *)&LongDescRecord[BALL_RECORD_OVERRIDE / 4];
    if (ShownText && *override == (unsigned)ShownText) return;
    ShownText = TRA("A bouncy red ball. Drag it out of the tray and let go to throw it; click it to pick it up again. "
                    "It never wears out.", 160);
    *override = (unsigned)ShownText;
    ++B200Ball_Status.textSet;
}

// GetCategoryItemCount's head call: VF2GetExpandedFleaMarketCount(inventory, category).
static int __cdecl BallCount(void *inventory, int category) {
    if (Inside || category != (int)BALL_FLEA_MARKET_CATEGORY)
        return ((ExpandedCountFn)CountHelper)(inventory, category);
    Inside = 1;
    int count = ((CategoryCountFn)CountFn)(inventory, 0, category);
    Inside = 0;
    if (count < 0) count = 0;
    ++B200Ball_Status.counts;
    return count + 1;
}

// GetCategoryItem's head call: VF2GetExpandedFleaMarketItem(inventory, category, index).
static int __cdecl BallItem(void *inventory, int category, int index) {
    if (Inside || category != (int)BALL_FLEA_MARKET_CATEGORY)
        return ((ExpandedItemFn)ItemHelper)(inventory, category, index);
    if (index == 0) {
        ShowBallText();
        ++B200Ball_Status.rows;
        return (int)BALL_ITEM;
    }
    if (index < 0) return 0;
    Inside = 1;
    int item = ((CategoryItemFn)ItemFn)(inventory, 0, category, index - 1);
    Inside = 0;
    return item == -1 ? 0 : item;   // -1 would send the head on to the game's body with the unshifted row
}

// ================================================================ install
struct HookWrite {
    unsigned va;              // the call's 32-bit displacement
    unsigned value;
    unsigned original;
};
struct Plan {
    HookWrite writes[2];
    unsigned count;
};

static void PlanCall(Plan &plan, unsigned call, const void *to) {
    HookWrite &w = plan.writes[plan.count++];
    w.va = call + 1;
    w.value = (unsigned)to - (call + 5);
    w.original = 0;
}

// 0 = setting off (nothing planned); -1 = could not be proved (nothing planned); 1 = planned.
static int BuildPlan(bool enabled, Plan &plan) {
    plan.count = 0;
    if (!enabled) return 0;
    if (!Resolve()) return -1;
    PlanCall(plan, CountCall, (const void *)&BallCount);
    PlanCall(plan, ItemCall, (const void *)&BallItem);
    return 1;
}

// The ONLY function that writes the executable's code. The page is writable for this write alone and gets its
// original protection back before returning.
static bool WriteCode(unsigned va, unsigned value) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, 4, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(volatile unsigned *)va = value;
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, 4, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, 4);
    return restored != FALSE;
}

// All or nothing.
static bool Apply(Plan &plan) {
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        w.original = *(const unsigned *)w.va;
        if (!WriteCode(w.va, w.value)) {
            Log("a write failed; restoring the earlier writes");
            for (unsigned j = 0; j < i; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original);
            WriteCode(w.va, w.original);
            B200Ball_Status.writeMask = 0;
            return false;
        }
        B200Ball_Status.writeMask |= 1u << i;
    }
    return true;
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    if (!InFolder(L"vf2ball.ini", path)) return false;
    return GetPrivateProfileIntW(L"Patches", L"RedBall", 0, path) == 1;
}

// Called once by vf2outfits_b200.dll's startup (from the executable's loader), before the game loop starts.
extern "C" __declspec(dllexport) int __cdecl B200Ball_Startup() {
    static bool started = false;
    if (started) return (int)B200Ball_Status.installed;
    started = true;

    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return 0;
    Folder[cut] = 0;

    Log("vf2ball_b200 started");
    bool on = SettingOn();
    B200Ball_Status.requested = on ? 1u : 0u;
    static Plan plan;
    int built = BuildPlan(on, plan);
    if (built == 0) { Log("RedBall is off: the game is stock"); return 0; }
    if (built < 0) { Log("the executable could not be proved: installing nothing"); return 0; }
    B200Ball_Status.resolved = 1;
    if (!Apply(plan)) return 0;
    B200Ball_Status.installed = 1;
    Log("Add the Red Ball installed (2 writes)");
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200BALL_TEST
// The rows without an executable: the harness hands the DLL its own stand-ins for the two game functions and the two
// executable functions (the stand-in heads call back through *countCall / *itemCall as the real heads call through
// their displacement), and a stand-in record of line 39Bh.
extern "C" __declspec(dllexport) void __cdecl B200Ball_TestSetGame(unsigned countFn, unsigned itemFn,
                                                                   unsigned countHelper, unsigned itemHelper,
                                                                   unsigned *record) {
    CountFn = countFn; ItemFn = itemFn; CountHelper = countHelper; ItemHelper = itemHelper;
    LongDescRecord = record;
    RecordSearched = true;
    ShownText = 0;
}
extern "C" __declspec(dllexport) unsigned __cdecl B200Ball_TestCount() { return (unsigned)&BallCount; }
extern "C" __declspec(dllexport) unsigned __cdecl B200Ball_TestItem() { return (unsigned)&BallItem; }
// The text the DLL last put in line 39Bh's override (without vf2tr_b200.dll: TRA's English, which the harness
// compares with its own copy of the English).
extern "C" __declspec(dllexport) const char *__cdecl B200Ball_TestText() { return ShownText; }
#endif
