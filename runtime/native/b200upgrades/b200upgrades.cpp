// vf2upgrades_b200.dll -- "Details Screen Upgrades", a companion DLL for the B200 Virtual Families 2 executable.
// One feature, one DLL.
//
// The owner (2026-12-07): "put the upgrades button that vv has in its details screen (vf2 should use its Upgrade Me!
// button) to implement the following: change appearance / set age to 18 / the upgrade that makes people up to 35
// years younger / grant running", and "implement change appearance that vv does in vf 1 and 2". The model is the
// Virtual Villagers patcher's Villager Details "Upgrades" window (native/vv2_origins_icons.c: dialog 212,
// ConfirmVV2Upgrade, ShowVV2UpgradeResult; the Change Appearance chooser, dialog 218, ShowVV2AppearanceChooser): the
// same rows, prices, questions and results, in dollars (Virtual Families has no tech points).
//
// The Details screen's Upgrade Me! button (theVillagerScene::HandleMouse, b200upgrades_sites.h) plays its sound and
// then opens this DLL's Upgrades window for the family member shown. Its rows:
//   Grant Youth (-35 years, min age 5;   $50,000   35 years younger, never under 5 (VV's rule); a grown-up never under
//     grown-ups min 18)                            18 (Virtual Families 1's; the owner, 2026-12-13)
//   Grant Running                        $40,000   "running" (like 1Dh) added to the Likes, a Running dislike removed
//   Set Age to 18                        $50,000   the age exactly 18 (360 age units, as the store's own row)
//   Change Appearance                    $5,000    the chooser: head and body with live pictures (the game's own),
//                                                  gender presentation and skin tone (free); Change sex asks Yes / No
//                                                  and is done at once (free), as VV's and Virtual Families 1's
//   Upgrade Me! (the store)              the game's own Upgrade Me! page, exactly as before
// and for the whole family (the owner, 2026-12-13: VV's Tech screen rows "Grant Running to All" and "Everyone Exactly
// 18", $1,000,000 each; Virtual Families 2 has no Tech screen, so they are here, with Choose Time Skip Amount):
//   Grant Running to All Family Members  $1,000,000  VV2's ApplyVV2RunningToAll (vv2_origins_icons.c:540-593)
//   All Family Members are Exactly 18    $1,000,000  VV2's ApplyVV2AgeToAll (vv2_origins_icons.c:632-677)
//   Choose Time Skip Amount              Time Controls' own purchase (vf2time_b200.dll)
//   Money Doubler                        $500,000   VV's Tech Point Doubler, in money: every salary payment and the pay
//                                                   for each job done doubled
//   Food Doubler                         $500,000   VV's Food Point Doubler: the food of every grocery bag doubled
// The two Doublers (the owner, 2026-12-13) are owned by the family, kept per save in a file beside it (the Scrollable
// Item Slots file's rules: "the Doublers file" below). An owned one's button reads Remove, which asks first and gives no
// refund (Virtual Families 1's words). This DLL does the doubling: it retargets the game's two salary payments and its
// two food sources (UP_PIN_PAY_UPKEEP and the next three) to handlers that double the amount while the Doubler is owned
// and then call what the game called; theGameState::Init (a new family, Start Over) clears both.
// Each row has VV's picture beside it and VV's checkmark badge on the picture (the owner, 2026-12-13): the Virtual
// Villagers patcher's own icons (assets/origins), byte for byte in b200upgrades/origins (b200upgrades.rc;
// data/origins_icons_source.json), the same picture per row as VV2's dialog 212 (vv2_origins_icons.rc:152-176: Grant
// Youth, Set Age to 18 and Change Appearance 106, Grant Running 108; the badge 109 on the first three rows). VV shows
// the badge only on an owned Tech or Food Point Doubler, never on a Villager Upgrades row
// (vv2_origins_icons.c:341-350), so here it is hidden.
//
// The family member's age is the only thing that sets their life stage in Virtual Families 2 (every draw reads it:
// smaller below 14, the old head from 45), so writing the age moves the stage, as the store's own Set Age to 18 row does.
// The age lived through and a pregnancy move with it (PersonAgeMove, ../shared/person_changes.h). The store's own row
// writes only the age: while this DLL is installed, that write goes to the same function (FixSetAgeRow).
// Virtual Families 2 has no running speed of its own: a family member runs (CBehavior::RunningAround, the treadmill)
// when they like running, so Grant Running gives the like, as the Virtual Villagers patcher's Grant Running does.
//
// Loaded by vf2outfits_b200.dll (Fix Vanilla Game Bugs) while vf2upgrades.ini says [Patches] DetailsUpgrades=1. It
// holds no game address: b200upgrades_sites.h (runtime/tools/gen_b200_upgrades_sites.py) and the family's header
// (b200looks_sites.h) are found in the live image, all or nothing.

#define WIN32_LEAN_AND_MEAN
#ifndef B200UPGRADES_TEST
#define ISOLATION_AWARE_ENABLED 1
#endif
#include <windows.h>
#include <limits.h>
// Both scroll bars, always shown, on every Windows dialog made here (the owner, 2026-12-12): the Virtual
// Villagers patcher's header, byte for byte (data/scroll_both_native_source.json). Each dialog calls
// scroll_both_attach at WM_INITDIALOG.
#include "../shared/scroll_both.h"
#include <new>
#include <objidl.h>
#pragma warning(push, 3)
#include <gdiplus.h>
#pragma warning(pop)
#include "b200upgrades_sites.h"
#include "../shared/person_changes.h"
#include "../common/save_layout.h"   // where the Doublers file is read and written; long paths
#include "../b200looks/b200looks_sites.h"

#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "gdiplus.lib")

static HINSTANCE gModule;

// ---------------------------------------------------------------- status
struct UpStatus {
    unsigned magic, version;
    unsigned requested;     // DetailsUpgrades=1 in vf2upgrades.ini
    unsigned installed;     // the Upgrade Me! call retargeted
    unsigned opened;        // times the Upgrades window opened
    unsigned bought;        // rows that changed something
    unsigned doublers;      // 1: the payments and the new family's reset are hooked (the Doublers can be bought)
    unsigned chained;       // 1: theGameState's Load and Save are chained (the Doublers file is read and written)
    unsigned lastLoad;      // the Doublers file at the last load: 0 none, 1 this save's, 2 the backup's, 4 no file,
                            // 5 a damaged or foreign file moved aside, 6 file shut (in use), 7 one that could not be moved
    unsigned lastSave;      // 0 none, 1 written, 2 nothing owned (no file), 3 the write failed, 4 a file was shut or
                            // could not be moved aside: nothing written
};
extern "C" __declspec(dllexport) volatile UpStatus B200Upgrades_Status = { UP_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0, 0 };

// ---------------------------------------------------------------- vf2upgrades.log, beside the DLL: only what went wrong
static void Log(const char *line, const char *detail = 0) {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(gModule, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return;
    while (n && path[n - 1] != L'\\') --n;
    static const wchar_t name[] = L"vf2upgrades.log";
    if (!n || n + sizeof(name) / sizeof(name[0]) > MAX_PATH) return;
    lstrcpyW(path + n, name);
    static bool started;
    HANDLE h = CreateFileW(path, started ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           started ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    started = true;
    DWORD written = 0;
    WriteFile(h, line, (DWORD)lstrlenA(line), &written, 0);
    if (detail) {
        WriteFile(h, ": ", 2, &written, 0);
        WriteFile(h, detail, (DWORD)lstrlenA(detail), &written, 0);
    }
    WriteFile(h, "\r\n", 2, &written, 0);
    CloseHandle(h);
}

// ---------------------------------------------------------------- the game in the live image
static unsigned gUpPin[UP_PIN_COUNT];
static unsigned char *gManagerBase, *gTreeBase;
static unsigned char *gMoney;                            // the CMoney static: its balance is the double at +0
typedef void (__thiscall *SpendFn)(void *money, float amount, bool flag);
static SpendFn gSpend;                                   // the money wrapper (CMoney::Adjust, then the goals)
static unsigned gPlay, gStoreResume, gClickTail;         // CSound::Play; HandleMouse +63h and +160h

// The prices go through the store's own VF2ApplyPriceMultiplier (the price cheats and the Difficulty Sliders' 0.1-10x
// Prices: the number the store shows and charges) and are $0 with the patcher's Free and Guaranteed Cheats, as Virtual
// Families 1's Upgrades rows (vf1fun DuPrice) and Time Controls' Time Warp.
typedef int (__cdecl *PriceFn)(int price);
static PriceFn gPriceMultiplier;                         // VF2ApplyPriceMultiplier (from CalcPrice's stub)
static bool gFreeCheats;
static unsigned gGsVtable;                               // theGameState's vtable (gs_ctor +3Ah)
// The Money Doubler and the Food Doubler: this DLL's own four words (UP_DOUBLERS_BITS_WORD: the bits owned) once the
// five hooks are in, or 0: a run they need was not found (the two rows then refuse, and say why).
static volatile unsigned *gDoublers;
static volatile unsigned gDoublerWords[4];

// Free and Guaranteed Cheats: the running executable's own 1-byte ".vf2free" section holds 1 (Time Controls' test).
// No such section, an empty one, or any other byte: not free.
static bool FreeAndGuaranteedCheats() {
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    if (!exe) return false;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    static const char kName[IMAGE_SIZEOF_SHORT_NAME] = { '.', 'v', 'f', '2', 'f', 'r', 'e', 'e' };
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned k = 0;
        while (k < IMAGE_SIZEOF_SHORT_NAME && s[i].Name[k] == (BYTE)kName[k]) ++k;
        if (k != IMAGE_SIZEOF_SHORT_NAME) continue;
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        return size >= 1 && exe[s[i].VirtualAddress] == 1;
    }
    return false;
}

static bool Match(const unsigned char *at, unsigned len, const unsigned char *bytes, const unsigned char *mask,
                  unsigned spliceAt, unsigned spliceLen) {
    for (unsigned i = 0; i < len; ++i) {
        if (mask[i] || (i >= spliceAt && i < spliceAt + spliceLen)) continue;
        if (at[i] != bytes[i]) return false;
    }
    return true;
}

// How often the run is in the executable's code (stops at 2); *where the first.
static unsigned Count(unsigned len, const unsigned char *bytes, const unsigned char *mask, unsigned spliceAt,
                      unsigned spliceLen, unsigned *where) {
    HMODULE exe = GetModuleHandleW(0);
    if (!exe) return 0;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe
                                                                + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    unsigned hits = 0;
    unsigned key = 0;
    while (key < len && (mask[key] || (key >= spliceAt && key < spliceAt + spliceLen))) ++key;
    if (key == len) return 0;
    for (unsigned k = 0; k < nt->FileHeader.NumberOfSections && hits < 2; ++k) {
        if (!(s[k].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        const unsigned char *base = (const unsigned char *)exe + s[k].VirtualAddress;
        unsigned size = s[k].Misc.VirtualSize ? s[k].Misc.VirtualSize : s[k].SizeOfRawData;
        for (unsigned pos = 0; pos + len <= size && hits < 2; ++pos) {
            if (base[pos + key] != bytes[key]) continue;
            if (!Match(base + pos, len, bytes, mask, spliceAt, spliceLen)) continue;
            if (!hits) *where = (unsigned)(base + pos);
            ++hits;
        }
    }
    return hits;
}

static bool InExe(unsigned va) {
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    if (!exe) return false;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    return va >= (unsigned)exe && va - (unsigned)exe < nt->OptionalHeader.SizeOfImage;
}

// The patcher's generated price code (CalcPrice's two returns jump to its stub, whose call is VF2ApplyPriceMultiplier),
// or 0: then the rows charge the base prices.
static PriceFn PriceMultiplier(unsigned price) {
    if (!price) return 0;
    const unsigned jumps[2] = { UP_PRICE_JUMP0, UP_PRICE_JUMP1 };
    for (unsigned j : jumps)
        if (*(const unsigned char *)(price + j) != 0xE9
            || price + j + 5 + *(const unsigned *)(price + j + 1) != price + UP_PRICE_STUB) return 0;
    const unsigned multiplier = price + UP_PRICE_CALL + 5 + *(const unsigned *)(price + UP_PRICE_CALL + 1);
    return InExe(multiplier) ? (PriceFn)multiplier : 0;
}

// Every stock pin found exactly once and every derivation proved: true. Nothing is written. The family's two pins are
// matched with their splice range as a wildcard (another companion may have spliced it). A generated pin not found
// once is left at 0 (an executable without the patcher's price code: the base prices).
static bool Resolve() {
    for (unsigned k = 0; k < UP_PIN_COUNT; ++k) {
        unsigned at = 0;
        if (Count(kUpPins[k].len, kUpPins[k].bytes, kUpPins[k].mask, 0, 0, &at) != 1) {
            if (!kUpPins[k].generated) return false;
            at = 0;
        }
        gUpPin[k] = at;
    }
    unsigned family[2] = { 0, 0 };
    for (unsigned k = 0; k < 2; ++k) {
        const LooksPin &p = kLooksPins[k];
        if (Count(p.len, p.bytes, p.mask, p.splice_offset, p.splice_len, &family[k]) != 1) return false;
    }
    gTreeBase = *(unsigned char **)(family[LOOKS_GLOBAL_FAMILY_TREE_PIN] + LOOKS_GLOBAL_FAMILY_TREE_OFFSET);
    gManagerBase = *(unsigned char **)(family[LOOKS_GLOBAL_VILLAGER_MANAGER_PIN] + LOOKS_GLOBAL_VILLAGER_MANAGER_OFFSET);
    const unsigned spend = gUpPin[UP_PIN_PURCHASE_SPEND];
    gMoney = *(unsigned char **)(spend + UP_MONEY_OPERAND);
    const unsigned wrapper = spend + UP_MONEY_CALL + 5 + *(const unsigned *)(spend + UP_MONEY_CALL + 1);
    if (wrapper != gUpPin[UP_PIN_MONEY_SPEND_WRAPPER] || !gMoney || !InExe((unsigned)gMoney)) return false;
    gSpend = (SpendFn)wrapper;
    const unsigned site = gUpPin[UP_PIN_VS_HANDLE_MOUSE] + UP_SOUND_CALL;
    if (*(const unsigned char *)site != 0xE8) return false;
    gPlay = site + 5 + *(const unsigned *)(site + 1);
    if (!InExe(gPlay)) return false;                     // another DLL already took this call: leave it alone
    gStoreResume = gUpPin[UP_PIN_VS_HANDLE_MOUSE] + UP_STORE_RESUME;
    gClickTail = gUpPin[UP_PIN_VS_HANDLE_MOUSE] + UP_CLICK_TAIL;
    gPriceMultiplier = PriceMultiplier(gUpPin[UP_PIN_CALC_PRICE]);
    gFreeCheats = FreeAndGuaranteedCheats();
    // theGameState: its vtable, and the constructor's Load(0) is the pinned Load (the Doublers file's two hooks)
    const unsigned ctor = gUpPin[UP_PIN_GS_CTOR];
    gGsVtable = *(const unsigned *)(ctor + UP_GS_VTABLE_FIELD);
    if (*(const unsigned char *)(ctor + UP_GS_CTOR_LOAD_CALL) != 0xE8
        || ctor + UP_GS_CTOR_LOAD_CALL + 5 + *(const unsigned *)(ctor + UP_GS_CTOR_LOAD_CALL + 1) != gUpPin[UP_PIN_GS_LOAD]
        || !InExe(gGsVtable)) return false;
    return gTreeBase && gManagerBase;
}

// ---------------------------------------------------------------- the family
static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }
static int *P32(unsigned char *p, unsigned off) { return (int *)(p + off); }

static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)LOOKS_HOUSEHOLD_SLOTS || !gManagerBase) return 0;
    return gManagerBase + LOOKS_VILLAGER_ARRAY_OFFSET + (unsigned)slot * LOOKS_VILLAGER_STRIDE;
}
static int SlotOf(const void *villager) {
    if (!villager || !gManagerBase) return -1;
    unsigned off = (unsigned)villager - (unsigned)(gManagerBase + LOOKS_VILLAGER_ARRAY_OFFSET);
    if (off % LOOKS_VILLAGER_STRIDE || off / LOOKS_VILLAGER_STRIDE >= LOOKS_HOUSEHOLD_SLOTS) return -1;
    return (int)(off / LOOKS_VILLAGER_STRIDE);
}
// In the household and alive (a health of 0 is how the game marks someone who has died).
static bool Living(const unsigned char *v) {
    return v && v[LOOKS_VILLAGER_ACTIVE] != 0 && I32(v, UP_VILLAGER_STATE + UP_STATE_HEALTH) > 0;
}

static unsigned char *Record(int gen) {
    if (gen <= 0 || gen > (int)LOOKS_TREE_GENERATIONS || !gTreeBase) return 0;
    unsigned char *rec = gTreeBase + (unsigned)gen * LOOKS_FAMILY_RECORD_SIZE - LOOKS_FAMILY_RECORD_BASE;
    return rec[0] ? rec : 0;
}
// The current generation's own Family Tree entries of this person (valid, the slot, the same stored name): their head
// and body follow the person, as Original Looks' Reset to original and Virtual Families 1's Change Appearance do.
static void SyncTree(int slot, const unsigned char *v, int head, int body) {
    if (!gTreeBase) return;
    int g = I32(gTreeBase, LOOKS_TREE_GENERATIONS_FIELD);
    if (g <= 0 || g > (int)LOOKS_TREE_GENERATIONS) return;
    unsigned char *rec = Record(g);
    if (!rec) return;
    int children = I32(rec, LOOKS_RECORD_CHILD_COUNT);
    children = children < 0 ? 0 : children > (int)LOOKS_TREE_CHILDREN ? (int)LOOKS_TREE_CHILDREN : children;
    for (int k = 0; k < 2 + children; ++k) {
        unsigned char *peep = k == 0 ? rec + LOOKS_RECORD_PARENT1 : k == 1 ? rec + LOOKS_RECORD_PARENT2
                            : rec + LOOKS_RECORD_CHILDREN + (unsigned)(k - 2) * LOOKS_PEEP_RECORD_SIZE;
        if (!peep[LOOKS_PEEP_VALID] || I32(peep, LOOKS_PEEP_SLOT) != slot) continue;
        bool same = true;
        for (unsigned i = 0; i < LOOKS_VILLAGER_NAME_LEN && same; ++i) {
            same = peep[i] == v[LOOKS_VILLAGER_NAME + i];
            if (!v[LOOKS_VILLAGER_NAME + i]) break;
        }
        if (!same) continue;
        *P32(peep, LOOKS_PEEP_HEAD) = head;
        *P32(peep, LOOKS_PEEP_BODY) = body;
    }
}

// ---------------------------------------------------------------- the other companions
static void *Export(const wchar_t *dll, const char *name) {
#ifdef B200UPGRADES_TEST
    (void)dll;                                           // the harness answers for every companion
    return (void *)GetProcAddress(GetModuleHandleW(0), name);
#else
    HMODULE m = GetModuleHandleW(dll);
    return m ? (void *)GetProcAddress(m, name) : 0;
#endif
}
// The Family History log's own English (a file read back, never shown in the game): LogLine marks those words.
static const wchar_t *LogLine(const wchar_t *english) { return english; }
static const char *LogLine(const char *english) { return english; }
typedef void (__cdecl *HistValuesFn)(int slot, const wchar_t *how, const int oldv[5], const int newv[5]);
typedef void (__cdecl *HistCheatFn)(int slot, const wchar_t *what, const wchar_t *detail);
typedef void (__cdecl *HistLookFn)(int, int, int, int, int, int, int, const char *);
typedef void (__cdecl *HistToneFn)(int slot, int oldTone, int newTone, int how);
typedef int (__cdecl *LogNameFn)(const char *stored, char *out, int cap);
typedef int (__cdecl *SlotFn)(int slot);
typedef int (__cdecl *SlotIntFn)(int slot, int value);
typedef int (__cdecl *ToneGiveFn)(int slot, int tone, int birth);
typedef const char *(__cdecl *ToneNameFn)(int tone);
typedef int (__cdecl *OrigGetFn)(int slot, int *sex, int *head, int *body);
typedef int (__cdecl *ReviveLookFn)(int slot, int oldHead, int oldBody);
typedef int (__cdecl *LastLookFn)(const unsigned char *villager, int oldHead, int oldBody);

// ---------------------------------------------------------------- money
static double Balance() { return gMoney ? *(const double *)gMoney : 0.0; }
static void Pay(int dollars) { if (dollars > 0) gSpend(gMoney, -(float)dollars, false); }

// A base price as the store would charge it now (never below 0): the Virtual Villagers patcher's base prices (the owner:
// "use the same defaults as vv") through the store's own multiplier, or $0 with Free and Guaranteed Cheats.
static int Priced(int base) {
    if (gFreeCheats) return 0;
    const int p = gPriceMultiplier ? gPriceMultiplier(base) : base;
    return p < 0 ? 0 : p;
}

// ---------------------------------------------------------------- Translations (vf2tr_b200.dll)
typedef const wchar_t *(__cdecl *TrTextWFn)(const wchar_t *);
static const wchar_t *TrTextW(const wchar_t *english) {
#ifdef B200UPGRADES_TEST
    return english;
#else
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextWFn fn = module ? (TrTextWFn)GetProcAddress(module, "B200Tr_TextW") : 0;
    const wchar_t *shown = fn ? fn(english) : english;
    return shown ? shown : english;
#endif
}
#define TRW(text) TrTextW(text)

// "%s" takes the next of `args`, "%%" is a percent sign (Story / Cheat Upgrades' FormatW).
static void FormatW(wchar_t *out, int cap, const wchar_t *format, const wchar_t *const *args, int count) {
    int n = 0, taken = 0;
    for (const wchar_t *f = format; *f && n < cap - 1; ++f) {
        if (f[0] == L'%' && f[1] == L'%') {
            out[n++] = L'%';
            ++f;
        } else if (f[0] == L'%' && f[1] == L's') {
            const wchar_t *s = taken < count ? args[taken] : 0;
            ++taken;
            ++f;
            while (s && *s && n < cap - 1) out[n++] = *s++;
        } else {
            out[n++] = *f;
        }
    }
    out[n] = 0;
}

// "$1,234,567".
static void PutDollars(wchar_t *out, long long v) {
    wchar_t digits[24];
    int n = 0;
    unsigned long long u = v < 0 ? (unsigned long long)(-v) : (unsigned long long)v;
    if (v < 0) *out++ = L'-';
    do { digits[n++] = (wchar_t)(L'0' + u % 10); u /= 10; } while (u);
    *out++ = L'$';
    while (n) {
        *out++ = digits[--n];
        if (n && n % 3 == 0) *out++ = L',';
    }
    *out = 0;
}
static void PutInt(wchar_t *out, int v) {
    wchar_t digits[16];
    int n = 0;
    unsigned u = v < 0 ? (unsigned)(-v) : (unsigned)v;
    if (v < 0) *out++ = L'-';
    do { digits[n++] = (wchar_t)(L'0' + u % 10); u /= 10; } while (u);
    while (n) *out++ = digits[--n];
    *out = 0;
}

// The family member's name as the Family History writes it (the whole name of a short form), else the stored one.
static void NameW(const unsigned char *v, wchar_t *out, int cap) {
    char stored[LOOKS_VILLAGER_NAME_LEN + 1];
    unsigned n = 0;
    while (n < LOOKS_VILLAGER_NAME_LEN && v[LOOKS_VILLAGER_NAME + n]) { stored[n] = (char)v[LOOKS_VILLAGER_NAME + n]; ++n; }
    stored[n] = 0;
    char whole[256];
    LogNameFn logName = (LogNameFn)Export(L"vf2history_b200.dll", "B200History_LogName");
    if (logName && logName(stored, whole, (int)sizeof(whole)) > 0
        && MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, whole, -1, out, cap) > 0) return;
    if (MultiByteToWideChar(1252, 0, stored, -1, out, cap) <= 0) out[0] = 0;
}

// ---------------------------------------------------------------- message boxes
#ifdef B200UPGRADES_TEST
typedef int (__cdecl *TestBoxFn)(const wchar_t *title, const wchar_t *text, unsigned flags);
static TestBoxFn gTestBox;
#endif
static int BoxTitled(HWND owner, const wchar_t *title, const wchar_t *text, unsigned flags) {
#ifdef B200UPGRADES_TEST
    (void)owner;
    return gTestBox ? gTestBox(title, text, flags) : IDCANCEL;
#else
    return MessageBoxW(owner, text, title, flags | MB_TOPMOST | MB_SETFOREGROUND);
#endif
}
// Every box of the Upgrades window is titled as the window is: "Villager Upgrades" (VV's, and Virtual Families 1's;
// the owner, 2026-12-13).
static int Box(HWND owner, const wchar_t *text, unsigned flags) {
    return BoxTitled(owner, TRW(L"Villager Upgrades"), text, flags);
}

// ---------------------------------------------------------------- the rows
enum { ROW_YOUTH = 1000, ROW_RUNNING = 1002, ROW_AGE18 = 1003, ROW_APPEARANCE = 1004, ROW_STORE = 1005 };
enum { RES_SUCCESS, RES_NO_CHANGE, RES_INSUFFICIENT, RES_INVALID, RES_NO_SLOT, RES_DISLIKE_ONLY, RES_CANCELLED,
       RES_BAD_RECORD, RES_RUNNING_DISLIKE_REMOVED };

static const wchar_t *RowName(int row) {
    switch (row) {
    case ROW_YOUTH: return TRW(L"Grant Youth");
    case ROW_RUNNING: return TRW(L"Grant Running");
    case ROW_AGE18: return TRW(L"Set Age to 18");
    default: return TRW(L"Change Appearance");
    }
}
static int RowCost(int row) {
    switch (row) {
    case ROW_YOUTH: return UP_COST_YOUTH;
    case ROW_RUNNING: return UP_COST_RUNNING;
    case ROW_AGE18: return UP_COST_AGE_18;
    default: return UP_COST_APPEARANCE;
    }
}
static int RowPrice(int row) { return Priced(RowCost(row)); }

// "Paid: $1,234" for the Family History's records.
static void PaidLine(wchar_t *out, int cap, int price) {
    wchar_t dollars[32];
    PutDollars(dollars, price);
    const wchar_t *arg = dollars;
    FormatW(out, cap, LogLine(L"Paid: %s"), &arg, 1);
}

// VV's ShowVV2UpgradeResult, in dollars and about a family member.
static void ShowResult(HWND owner, int row, int result) {
    wchar_t text[640];
    const wchar_t *name = RowName(row);
    switch (result) {
    case RES_SUCCESS: FormatW(text, 640, TRW(L"%s completed."), &name, 1); break;
    case RES_NO_CHANGE:
        lstrcpynW(text, row == ROW_YOUTH ? TRW(L"This family member is already full of youth. No money has been deducted.")
                        : row == ROW_RUNNING ? TRW(L"This family member already likes Running. No money has been deducted.")
                        : row == ROW_AGE18 ? TRW(L"No changes were needed. No money has been deducted.")
                        : TRW(L"The appearance is unchanged. No money has been deducted."), 640);
        break;
    case RES_INSUFFICIENT: lstrcpynW(text, TRW(L"Not enough money."), 640); break;
    case RES_INVALID:
        lstrcpynW(text, TRW(L"No valid living family member is selected. No money has been deducted."), 640);
        break;
    case RES_NO_SLOT:
        lstrcpynW(text, TRW(L"This family member already has full Likes slots. Running can not be added."), 640);
        break;
    case RES_DISLIKE_ONLY:
        lstrcpynW(text, TRW(L"This family member's Likes are full, so Running could not be added, but its Running "
                            L"dislike was removed. No money has been deducted."), 640);
        break;
    case RES_RUNNING_DISLIKE_REMOVED:
        lstrcpynW(text, TRW(L"This family member already likes Running, but its Running dislike was removed. No money "
                            L"has been deducted."), 640);
        break;
    case RES_BAD_RECORD:
        lstrcpynW(text, TRW(L"This family member's record does not look right, so nothing was changed. No money has "
                            L"been deducted."), 640);
        break;
    default: return;                                     // Cancel: nothing to say
    }
    Box(owner, text, MB_OK | MB_ICONINFORMATION);
}

// A row that was not bought, in the Family History log (vf2history_b200.dll's B200History_Purchase: 0 "Purchase
// cancelled", 1 "Purchase refused"; the owner's rule, everything is logged; the VV-to-VF porting audit, 2026-12-10).
// Nothing is paid before the purchase is made, so nothing is given back. English words (the log's).
typedef void (__cdecl *HistPurchaseFn)(int what, const char *item, const char *event, int eventKind,
                                       const char *detail, int price, int givenBack, const char *how);
enum { PURCHASE_CANCELLED = 0, PURCHASE_REFUSED = 1 };
static void LogNotBought(int what, int row, const char *how) {
    HistPurchaseFn logged = (HistPurchaseFn)Export(L"vf2history_b200.dll", "B200History_Purchase");
    if (!logged) return;
    const char *item = row == ROW_YOUTH ? LogLine("Grant Youth") : row == ROW_RUNNING ? LogLine("Grant Running")
                     : row == ROW_AGE18 ? LogLine("Set Age to 18") : LogLine("Change Appearance");
    logged(what, item, 0, -1, 0, RowPrice(row), 0, how);
}
// The log's words for a result that bought nothing (0: none to log: bought, or logged with its own record).
static const char *NotBoughtHow(int row, int result) {
    switch (result) {
    case RES_NO_CHANGE:
        return row == ROW_YOUTH ? LogLine("already full of youth") : row == ROW_RUNNING ? LogLine("already likes Running")
             : LogLine("no change was needed");
    case RES_INSUFFICIENT: return LogLine("not enough money");
    case RES_INVALID: return LogLine("no living family member was selected");
    case RES_NO_SLOT: return LogLine("the Likes are full");
    case RES_BAD_RECORD: return LogLine("the family member's record does not look right");
    default: return 0;
    }
}

// VV's ConfirmVV2Upgrade: OK / Cancel.
static bool ConfirmBuy(HWND owner, int row) {
    wchar_t price[32], text[512];
    PutDollars(price, RowPrice(row));
    const wchar_t *args[2] = { RowName(row), price };
    FormatW(text, 512, TRW(L"Do you want to buy %s for %s?\nPress OK to confirm, or Cancel."), args, 2);
    return Box(owner, text, MB_OKCANCEL | MB_ICONQUESTION) == IDOK;
}

// The age a row gives (the rules, pure): Grant Youth 35 years younger but never under the floor, 5 years for a child
// and 18 for a grown-up (the owner, 2026-12-13, as Virtual Families 1's DuYouthTarget: the game never makes a grown-up
// young again), and never older: someone already at the floor or under it is "already full of youth"; Set Age to 18
// exactly 18. -1: no change is needed.
static int NewAge(int row, int ageUnits, bool grown) {
    if (row == ROW_YOUTH) {
        const int lowest = grown ? UP_GROWN_UP_UNITS : UP_YOUTH_FLOOR_UNITS;
        if (ageUnits <= lowest) return -1;
        int younger = ageUnits - UP_YOUTH_UNITS;
        return younger < lowest ? lowest : younger;
    }
    return ageUnits == UP_AGE_18_UNITS ? -1 : UP_AGE_18_UNITS;
}

static int BuyAge(int slot, int row) {
    unsigned char *v = Villager(slot);
    const int age = I32(v, UP_VILLAGER_AGE);
    if (age < 0) return RES_BAD_RECORD;
    const int want = NewAge(row, age, PersonGrown(v));
    if (want < 0) return RES_NO_CHANGE;
    const int price = RowPrice(row);
    if (Balance() < (double)price) return RES_INSUFFICIENT;
    int before[5], after[5];
    PersonValues(v, before);
    Pay(price);
    PersonAgeMove(v, want);
    PersonValues(v, after);
    if (HistValuesFn values = (HistValuesFn)Export(L"vf2history_b200.dll", "B200History_Values"))
        values(slot, LogLine(row == ROW_YOUTH ? L"Grant Youth (Upgrades)" : L"Set Age to 18 (Upgrades)"), before, after);
    return RES_SUCCESS;
}

// VV2's Grant Running for one villager: the Running dislike is always cleared (free when nothing else changes); the
// like goes in the first empty place (CLikeList::Add's own rule), and is paid for.
static int BuyRunning(int slot) {
    unsigned char *v = Villager(slot);
    int *likes = P32(v, UP_VILLAGER_LIKES), *dislikes = P32(v, UP_VILLAGER_DISLIKES);
    if (!PersonWordsValid(likes) || !PersonWordsValid(dislikes)) return RES_BAD_RECORD;
    int has = 0, freePlace = -1, disliked = 0;
    for (int i = 0; i < 3; ++i) {
        if (likes[i] == UP_RUNNING_LIKE) has = 1;
        if (likes[i] == -1 && freePlace < 0) freePlace = i;
        if (dislikes[i] == UP_RUNNING_LIKE) disliked = 1;
    }
    const bool add = !has && freePlace >= 0;
    const int price = RowPrice(ROW_RUNNING);
    if (add && Balance() < (double)price) return RES_INSUFFICIENT;
    for (int i = 0; i < 3; ++i)
        if (dislikes[i] == UP_RUNNING_LIKE) dislikes[i] = -1;
    if (add) {
        Pay(price);
        likes[freePlace] = UP_RUNNING_LIKE;
    }
    if (add || disliked) {
        wchar_t detail[256], paid[64];
        detail[0] = 0;
        if (add) {
            PaidLine(paid, 64, price);
            lstrcatW(detail, LogLine(L"Likes Running: no -> yes\n"));
            lstrcatW(detail, paid);
        }
        if (disliked) lstrcatW(detail, LogLine(add ? L"\nRunning dislike removed" : L"Running dislike removed\nPaid: $0"));
        if (HistCheatFn cheat = (HistCheatFn)Export(L"vf2history_b200.dll", "B200History_Cheat"))
            cheat(slot, LogLine(L"Grant Running (Upgrades)"), detail);
    }
    if (add) return RES_SUCCESS;
    if (has) return disliked ? RES_RUNNING_DISLIKE_REMOVED : RES_NO_CHANGE;
    return disliked ? RES_DISLIKE_ONLY : RES_NO_SLOT;
}

// ---------------------------------------------------------------- the whole family's rows
// VV2's Tech screen rows "Grant Running to All Villagers" and "All Villagers are Exactly 18", for every living member of
// the household (VV's vv2_record_eligible: in the game, health above 0; here Living):
//   * Running: a Running dislike is always removed; then the like goes into the first free like place, unless they
//     like running already or their three like places are full (VV2: "already have 3 likes").
//   * Age: exactly 18 (360 age units), written as Set Age to 18 writes it (the game takes every life stage from it).
// A record whose likes or age do not look right is left untouched (as the single rows). Paid once, only on OK and only
// when it changes someone (VV2 charges when its pass returns 1: a dislike removed counts); VV2's result words, in family
// members and money. Every family member changed has their own Family History record (as the single rows: "Values
// changed" or "Cheat", how: the row), and the purchase one more (a "Cheat" record: the price, the money, how many).
enum { ROW_RUNNING_ALL = 1010, ROW_AGE18_ALL = 1011 };
struct AllCounts { int changed, dislikes, already, full, members; };   // VV2's four counts (a, b, c, d); members changed

static const wchar_t *AllName(int row) {
    return row == ROW_AGE18_ALL ? TRW(L"All Family Members are Exactly 18") : TRW(L"Grant Running to All Family Members");
}
static const wchar_t *AllLogName(int row) {
    return row == ROW_AGE18_ALL ? LogLine(L"All Family Members are Exactly 18") : LogLine(L"Grant Running to All Family Members");
}
static int AllPrice(int) { return Priced(UP_COST_ALL); }
// Change Appearance for All (its window is after the Change Appearance chooser's): VV2's Tech screen row, $450,000.
enum { ROW_APPEARANCE_ALL = 1014 };
static const wchar_t *AllAppearanceName() { return TRW(L"Change Appearance for All"); }
static int AllAppearancePrice() { return Priced(UP_COST_APPEARANCE_ALL); }
static bool AllChanges(const AllCounts &n) { return n.changed > 0 || n.dislikes > 0; }

// One pass over the household (VV2's loop): what the row would change (apply false), or the change (apply true: each
// family member changed logged).
static AllCounts AllPass(int row, bool apply) {
    AllCounts n = { 0, 0, 0, 0, 0 };
    for (int slot = 0; slot < (int)LOOKS_HOUSEHOLD_SLOTS; ++slot) {
        unsigned char *v = Villager(slot);
        if (!Living(v)) continue;
        if (row == ROW_AGE18_ALL) {
            const int age = I32(v, UP_VILLAGER_AGE);
            if (age < 0) continue;                                   // a record that does not look right
            if (age == UP_AGE_18_UNITS) { ++n.already; continue; }
            ++n.changed;
            ++n.members;
            if (!apply) continue;
            int before[5], after[5];
            PersonValues(v, before);
            PersonAgeMove(v, UP_AGE_18_UNITS);
            PersonValues(v, after);
            if (HistValuesFn values = (HistValuesFn)Export(L"vf2history_b200.dll", "B200History_Values"))
                values(slot, LogLine(L"All Family Members are Exactly 18 (Upgrades)"), before, after);
            continue;
        }
        int *likes = P32(v, UP_VILLAGER_LIKES), *dislikes = P32(v, UP_VILLAGER_DISLIKES);
        if (!PersonWordsValid(likes) || !PersonWordsValid(dislikes)) continue;   // a record that does not look right
        int has = 0, freePlace = -1, disliked = 0;
        for (int i = 0; i < 3; ++i) {
            if (likes[i] == UP_RUNNING_LIKE) has = 1;
            if (likes[i] == -1 && freePlace < 0) freePlace = i;
            if (dislikes[i] == UP_RUNNING_LIKE) disliked = 1;
        }
        const bool add = !has && freePlace >= 0;
        if (disliked) ++n.dislikes;                                  // always, even when the like cannot be added (VV2)
        if (has) ++n.already;
        else if (!add) ++n.full;
        else ++n.changed;
        if (add || disliked) ++n.members;
        if (!apply || !(add || disliked)) continue;
        for (int i = 0; i < 3; ++i)
            if (dislikes[i] == UP_RUNNING_LIKE) dislikes[i] = -1;
        if (add) likes[freePlace] = UP_RUNNING_LIKE;
        wchar_t detail[128];
        detail[0] = 0;
        if (add) lstrcatW(detail, LogLine(L"Likes Running: no -> yes"));
        if (disliked) lstrcatW(detail, LogLine(add ? L"\nRunning dislike removed" : L"Running dislike removed"));
        if (HistCheatFn cheat = (HistCheatFn)Export(L"vf2history_b200.dll", "B200History_Cheat"))
            cheat(slot, LogLine(L"Grant Running to All Family Members (Upgrades)"), detail);
    }
    return n;
}

// "family member" or "family members", for VV2's "%u %s" (vv2_villager_word).
static void Members(wchar_t *out, int n) {
    wchar_t count[16];
    PutInt(count, n);
    const wchar_t *args[1] = { count };
    FormatW(out, 64, n == 1 ? TRW(L"%s family member") : TRW(L"%s family members"), args, 1);
}
static void AllLine(wchar_t *text, int cap, const wchar_t *format, int n) {
    wchar_t who[64], line[200];
    Members(who, n);
    const wchar_t *arg = who;
    FormatW(line, 200, format, &arg, 1);
    if (text[0]) lstrcatW(text, L"\r\n\r\n");
    if (lstrlenW(text) + lstrlenW(line) < cap) lstrcatW(text, line);
}

// VV2's result words (ShowVV2UpgradeResult, vv2_origins_icons.c:1017-1046 and 1069-1083), in family members and money.
static void ShowAllResult(HWND owner, int row, int result, const AllCounts &n) {
    wchar_t text[800];
    text[0] = 0;
    if (result == RES_INSUFFICIENT) {
        lstrcpynW(text, TRW(L"Not enough money."), 800);
    } else if (result != RES_SUCCESS) {
        lstrcpynW(text, row == ROW_AGE18_ALL ? TRW(L"Everyone is already exactly 18. No money has been deducted.")
                        : TRW(L"Everyone already likes running, or has full Likes slots. No money has been deducted."), 800);
    } else if (row == ROW_AGE18_ALL) {
        AllLine(text, 800, TRW(L"Set %s to Age 18."), n.changed);
        AllLine(text, 800, TRW(L"Skipped %s: already exactly 18."), n.already);
    } else {
        AllLine(text, 800, TRW(L"Granted Running to %s."), n.changed);
        AllLine(text, 800, TRW(L"Removed a Running dislike from %s."), n.dislikes);
        AllLine(text, 800, TRW(L"Skipped %s: already like Running."), n.already);
        AllLine(text, 800, TRW(L"Skipped %s: already have 3 likes."), n.full);
    }
    Box(owner, text, MB_OK | MB_ICONINFORMATION);
}

static void LogAllNotBought(int what, int row, const char *how) {
    HistPurchaseFn logged = (HistPurchaseFn)Export(L"vf2history_b200.dll", "B200History_Purchase");
    if (!logged) return;
    logged(what, row == ROW_AGE18_ALL ? LogLine("All Family Members are Exactly 18")
                                      : LogLine("Grant Running to All Family Members"), 0, -1, 0, AllPrice(row), 0, how);
}

// A whole-family row, from start to finish (the single rows' order: nothing to change says so without asking; then
// VV's price question, the money, the change, one charge, VV2's result). Returns the result shown.
static int BuyAll(HWND owner, int row) {
    AllCounts n = AllPass(row, false);
    if (!AllChanges(n)) {
        LogAllNotBought(PURCHASE_REFUSED, row, LogLine("no family member to change"));
        ShowAllResult(owner, row, RES_NO_CHANGE, n);
        return RES_NO_CHANGE;
    }
    const int price = AllPrice(row);
    wchar_t dollars[32], text[512];
    PutDollars(dollars, price);
    const wchar_t *args[2] = { AllName(row), dollars };
    FormatW(text, 512, TRW(L"Do you want to buy %s for %s?\nPress OK to confirm, or Cancel."), args, 2);
    if (Box(owner, text, MB_OKCANCEL | MB_ICONQUESTION) != IDOK) {
        LogAllNotBought(PURCHASE_CANCELLED, row, LogLine("Cancel on the price question"));
        return RES_CANCELLED;
    }
    if (Balance() < (double)price) {
        LogAllNotBought(PURCHASE_REFUSED, row, LogLine("not enough money"));
        ShowAllResult(owner, row, RES_INSUFFICIENT, n);
        return RES_INSUFFICIENT;
    }
    if (!AllChanges(AllPass(row, false))) {            // asked again after the question: nothing written unchecked
        LogAllNotBought(PURCHASE_REFUSED, row, LogLine("after OK it had nothing left to change"));
        ShowAllResult(owner, row, RES_NO_CHANGE, n);
        return RES_NO_CHANGE;
    }
    const double before = Balance();
    Pay(price);
    n = AllPass(row, true);
    ++B200Upgrades_Status.bought;
    if (HistCheatFn cheat = (HistCheatFn)Export(L"vf2history_b200.dll", "B200History_Cheat")) {
        wchar_t detail[400], line[160], a[32], b[32], c[16];
        PutDollars(a, (long long)before);
        PutDollars(b, (long long)Balance());
        PaidLine(detail, 400, price);
        PutInt(c, n.members);
        const wchar_t *count = c;
        FormatW(line, 160, LogLine(L"\nFamily members changed: %s"), &count, 1);
        lstrcatW(detail, line);
        if (row == ROW_RUNNING_ALL) {
            wchar_t g[16], d[16];
            PutInt(g, n.changed);
            PutInt(d, n.dislikes);
            const wchar_t *gd[2] = { g, d };
            FormatW(line, 160, LogLine(L"\nRunning granted: %s\nRunning dislikes removed: %s"), gd, 2);
            lstrcatW(detail, line);
        }
        const wchar_t *ab[2] = { a, b };
        FormatW(line, 160, LogLine(L"\nMoney: %s -> %s"), ab, 2);
        lstrcatW(detail, line);
        cheat(-1, AllLogName(row), detail);
    }
    ShowAllResult(owner, row, RES_SUCCESS, n);
    return RES_SUCCESS;
}

// One row bought (after the window closed): the question, then the row. The result is shown.
static int BuyRow(HWND owner, int slot, int row) {
    if (!Living(Villager(slot))) {
        LogNotBought(PURCHASE_REFUSED, row, NotBoughtHow(row, RES_INVALID));
        ShowResult(owner, row, RES_INVALID);
        return RES_INVALID;
    }
    if (!ConfirmBuy(owner, row)) {
        LogNotBought(PURCHASE_CANCELLED, row, LogLine("Cancel on the price question"));
        return RES_CANCELLED;
    }
    if (!Living(Villager(slot))) {
        LogNotBought(PURCHASE_REFUSED, row, NotBoughtHow(row, RES_INVALID));
        ShowResult(owner, row, RES_INVALID);
        return RES_INVALID;
    }
    int result = row == ROW_RUNNING ? BuyRunning(slot) : BuyAge(slot, row);
    if (result == RES_SUCCESS) ++B200Upgrades_Status.bought;
    else if (const char *how = NotBoughtHow(row, result)) LogNotBought(PURCHASE_REFUSED, row, how);
    ShowResult(owner, row, result);
    return result;
}

// ---------------------------------------------------------------- the Money Doubler and the Food Doubler
// The owner (2026-12-13): the Virtual Villagers patcher's Tech Point Doubler and Food Point Doubler, in money, $500,000
// each (VV2's 500,000 tech points), with VV's words and behavior (vv2_origins_icons.c ShowVV2UpgradeResult and its Tech
// menu): not owned, VV's price question, then "Not enough money." or the purchase and "<row> completed."; owned, the
// button reads Remove, which asks first and gives no refund ("<row> was removed. No refund was issued."), as Virtual
// Families 1. VV's scope (the owner, 2026-11-17): money only from work (the salary and each job's pay, a career event's
// too, which is a salary), food only from a food source (a grocery bag, the School Fund-raiser): purchases, cheats, the
// Food Club and other events are never doubled. The family owns them: kept per save in the Doublers file below; Family
// History records each purchase and removal ("Money Doubler: off -> on").
enum { ROW_MONEY_DOUBLER = 1012, ROW_FOOD_DOUBLER = 1013 };
static unsigned DoublerBit(int row) { return row == ROW_FOOD_DOUBLER ? UP_DOUBLER_FOOD_BIT : UP_DOUBLER_MONEY_BIT; }
static unsigned DoublerBits() { return gDoublers ? gDoublers[UP_DOUBLERS_BITS_WORD] : 0u; }
static bool DoublerOwned(int row) { return (DoublerBits() & DoublerBit(row)) != 0; }
static void SetDoublerBits(unsigned bits) {
    if (gDoublers) gDoublers[UP_DOUBLERS_BITS_WORD] = bits & (UP_DOUBLER_MONEY_BIT | UP_DOUBLER_FOOD_BIT);
}
static const wchar_t *DoublerName(int row) {
    return row == ROW_FOOD_DOUBLER ? TRW(L"Food Doubler") : TRW(L"Money Doubler");
}
static const wchar_t *DoublerLogName(int row) {
    return row == ROW_FOOD_DOUBLER ? LogLine(L"Food Doubler") : LogLine(L"Money Doubler");
}
static int DoublerPrice(int) { return Priced(UP_COST_DOUBLER); }

// ---- the doubling: a payment, never a loss
static float DoubledPay(float amount) { return DoublerOwned(ROW_MONEY_DOUBLER) && amount > 0.0f ? amount * 2.0f : amount; }
static int DoubledFood(int amount) {
    if (!DoublerOwned(ROW_FOOD_DOUBLER) || amount <= 0) return amount;
    return amount > INT_MAX / 2 ? INT_MAX : amount * 2;
}
typedef void (__thiscall *PayFn)(void *money, float amount, int earned);
typedef void (__thiscall *FoodFn)(void *store, int amount);
typedef void (__thiscall *ResetFn)(void *self);
static PayFn gNextPay;                                   // what the four payments and the reset called before
static FoodFn gNextFood;
static ResetFn gNextReset;
static void __fastcall DoublerPay(void *money, void *, float amount, int earned) { gNextPay(money, DoubledPay(amount), earned); }
static void __fastcall DoublerFood(void *store, void *, int amount) { gNextFood(store, DoubledFood(amount)); }
// theGameState::Init: a new family, Start Over or the start of a load owns none; a load then reads its save's file.
static unsigned gShutSize;                                // below: the unread file is the family's before this one
static void __fastcall DoublerNewFamily(void *self, void *) {
    SetDoublerBits(0);
    gShutSize = 0;
    gNextReset(self);
}

static unsigned Dword(unsigned at) { return *(const unsigned *)at; }
static unsigned BranchTarget(unsigned at) { return at + 5 + Dword(at + 1); }
static bool Retarget(unsigned at, unsigned to) {
    DWORD old = 0;
    if (!VirtualProtect((void *)(at + 1), 4, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(volatile unsigned *)(at + 1) = to - (at + 5);
    DWORD ignored = 0;
    VirtualProtect((void *)(at + 1), 4, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)at, 5);
    return true;
}

enum { DOUBLER_HOOKS = 5 };
static unsigned gDoublerAt[DOUBLER_HOOKS], gDoublerWas[DOUBLER_HOOKS];

static void RemoveDoublerHooks(unsigned count) { while (count--) Retarget(gDoublerAt[count], gDoublerWas[count]); }

// The five branches, all or none: every run found once, one CMoney (the store's own) and one CFoodStore named, both
// salaries paid through one routine and both food sources through one.
static bool InstallDoublerHooks() {
    const unsigned up = gUpPin[UP_PIN_PAY_UPKEEP], job = gUpPin[UP_PIN_PAY_CAREER], bag = gUpPin[UP_PIN_FOOD_GROCERY],
        fund = gUpPin[UP_PIN_FOOD_FUNDRAISER], start = gUpPin[UP_PIN_GS_NEW_FAMILY];
    if (!up || !job || !bag || !fund || !start) return false;
    if (Dword(up + UP_PAY_UPKEEP_MONEY) != (unsigned)gMoney || Dword(job + UP_PAY_CAREER_MONEY) != (unsigned)gMoney
        || Dword(bag + UP_FOOD_GROCERY_STORE) != Dword(fund + UP_FOOD_FUND_STORE)) return false;
    gDoublerAt[0] = up + UP_PAY_UPKEEP_CALL;
    gDoublerAt[1] = job + UP_PAY_CAREER_CALL;
    gDoublerAt[2] = bag + UP_FOOD_GROCERY_CALL;
    gDoublerAt[3] = fund + UP_FOOD_FUND_JUMP;
    gDoublerAt[4] = start + UP_NEW_FAMILY_CALL;
    for (unsigned k = 0; k < DOUBLER_HOOKS; ++k) {
        gDoublerWas[k] = BranchTarget(gDoublerAt[k]);
        if (!InExe(gDoublerWas[k])) return false;        // another DLL already took it: leave it alone
    }
    if (gDoublerWas[0] != gDoublerWas[1] || gDoublerWas[2] != gDoublerWas[3]) return false;
    gNextPay = (PayFn)gDoublerWas[0];
    gNextFood = (FoodFn)gDoublerWas[2];
    gNextReset = (ResetFn)gDoublerWas[4];
    const unsigned to[DOUBLER_HOOKS] = { (unsigned)&DoublerPay, (unsigned)&DoublerPay, (unsigned)&DoublerFood,
                                         (unsigned)&DoublerFood, (unsigned)&DoublerNewFamily };
    for (unsigned k = 0; k < DOUBLER_HOOKS; ++k)
        if (!Retarget(gDoublerAt[k], to[k])) { RemoveDoublerHooks(k); return false; }
    return true;
}

static void LogDoublerNotBought(int what, int row, const char *how) {
    HistPurchaseFn logged = (HistPurchaseFn)Export(L"vf2history_b200.dll", "B200History_Purchase");
    if (!logged) return;
    logged(what, row == ROW_FOOD_DOUBLER ? LogLine("Food Doubler") : LogLine("Money Doubler"), 0, -1, 0,
           DoublerPrice(row), 0, how);
}

// A Doubler's row, from start to finish. Returns RES_SUCCESS (bought, or removed), RES_CANCELLED, RES_INSUFFICIENT or
// RES_INVALID (the hooks are not in).
static int BuyDoubler(HWND owner, int row) {
    if (!gDoublers) {
        LogDoublerNotBought(PURCHASE_REFUSED, row, LogLine("this version of the game does not have the code the Doublers need"));
        Box(owner, TRW(L"The Doublers do not work with this version of the game. Nothing was bought and no money "
                       L"has been deducted."), MB_OK | MB_ICONINFORMATION);
        return RES_INVALID;
    }
    const wchar_t *name = DoublerName(row);
    HistCheatFn cheat = (HistCheatFn)Export(L"vf2history_b200.dll", "B200History_Cheat");
    wchar_t text[512], detail[400], line[160];
    const wchar_t *logName = DoublerLogName(row);
    if (DoublerOwned(row)) {                             // asks first (Virtual Families 1's question), no refund
        FormatW(text, 512, TRW(L"Remove %s? It is not refunded, and you can buy it again later."), &name, 1);
        if (Box(owner, text, MB_YESNO | MB_ICONQUESTION) != IDYES) return RES_CANCELLED;
        SetDoublerBits(DoublerBits() & ~DoublerBit(row));
        if (cheat) {
            FormatW(detail, 400, LogLine(L"Removed: %s"), &logName, 1);
            FormatW(line, 160, LogLine(L"\n%s: on -> off"), &logName, 1);
            lstrcatW(detail, line);
            cheat(-1, logName, detail);
        }
        FormatW(text, 512, TRW(L"%s was removed. No refund was issued."), &name, 1);
        Box(owner, text, MB_OK | MB_ICONINFORMATION);
        return RES_SUCCESS;
    }
    const int price = DoublerPrice(row);
    wchar_t dollars[32];
    PutDollars(dollars, price);
    const wchar_t *args[2] = { name, dollars };
    FormatW(text, 512, TRW(L"Do you want to buy %s for %s?\nPress OK to confirm, or Cancel."), args, 2);
    if (Box(owner, text, MB_OKCANCEL | MB_ICONQUESTION) != IDOK) {
        LogDoublerNotBought(PURCHASE_CANCELLED, row, LogLine("Cancel on the price question"));
        return RES_CANCELLED;
    }
    if (Balance() < (double)price) {
        LogDoublerNotBought(PURCHASE_REFUSED, row, LogLine("not enough money"));
        Box(owner, TRW(L"Not enough money."), MB_OK | MB_ICONINFORMATION);
        return RES_INSUFFICIENT;
    }
    const double before = Balance();
    Pay(price);
    SetDoublerBits(DoublerBits() | DoublerBit(row));
    ++B200Upgrades_Status.bought;
    if (cheat) {
        wchar_t a[32], b[32];
        PutDollars(a, (long long)before);
        PutDollars(b, (long long)Balance());
        PaidLine(detail, 400, price);
        const wchar_t *ab[2] = { a, b };
        FormatW(line, 160, LogLine(L"\nMoney: %s -> %s"), ab, 2);
        lstrcatW(detail, line);
        FormatW(line, 160, LogLine(L"\n%s: off -> on"), &logName, 1);
        lstrcatW(detail, line);
        cheat(-1, logName, detail);
    }
    FormatW(text, 512, TRW(L"%s completed."), &name, 1);
    Box(owner, text, MB_OK | MB_ICONINFORMATION);
    return RES_SUCCESS;
}

// ---- the Doublers file
// "<save folder>\Virtual Families 2 Patcher Data\Doublers\<save file>.dat", beside each save that owns a Doubler, never
// in the save (it still loads in the unpatched game, which doubles nothing). Little-endian, 48 bytes:
//   0  "VF2DBLRS"          8  version (1)       12 "VF2B200\0"        20 file size (48)
//   24 save file FNV-1a 64 (8)                 32 save file size     36 the bits (bit 0 Money, bit 1 Food)
//   40 the FNV-1a 64 of every byte before it (8).
// Written after theGameState::Save (a temp file, then a replace); read after a load. The Scrollable Item Slots and
// Furniture Layering files' rules: the game's own backup of the previous save (slot + 20) gets the previous file; a
// damaged or foreign file is moved aside ("<name>.unreadable-N.dat"), never deleted; a file another program holds is
// never replaced or moved; a save with no file (an old save, a new family) owns no Doubler. Copy, Move and Delete Player
// Slot and Back Up Saves carry it (src/vf2_copy_slot.py SIDECAR_FOLDERS). Where it is read and written is the router's
// answer (../common/save_layout.h), as every per-save file's: the older place above while the router has no other for
// this kind. What could not be read, moved or written is said in vf2upgrades.log.
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);
static GameStateSlotFn gNextLoad, gNextSave;

static const unsigned long long kFnvBasis = 0xCBF29CE484222325ull;
static const unsigned long long kFnvPrime = 0x100000001B3ull;
static unsigned long long Fnv(unsigned long long h, const unsigned char *p, unsigned n) {
    for (unsigned i = 0; i < n; ++i) { h ^= p[i]; h *= kFnvPrime; }
    return h;
}
static void Put32(unsigned char *p, unsigned v) {
    p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24);
}
static unsigned Get32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((unsigned)p[3] << 24); }
static unsigned LengthA(const char *s) { unsigned n = 0; while (s[n]) ++n; return n; }
static void CopyA(char *dst, const char *src, unsigned n) { for (unsigned i = 0; i < n; ++i) dst[i] = src[i]; }

enum { FILE_MISSING = 0, FILE_OK = 1, FILE_DAMAGED = -1, FILE_SHUT = -2, FILE_FOREIGN = -3 };
struct DoublersFile { unsigned long long saveHash; unsigned saveSize, bits; };
static const unsigned kSidecarPathCap = VF2_LAYOUT_CAP;
// a failed write: WriteError its Windows error, read at once; 0 a short write (WriteDone of WriteSize bytes)
static DWORD gWriteError, gWriteDone, gWriteSize;
static unsigned char gHashBuffer[0x10000];

static bool Transient(DWORD e) { return e == ERROR_SHARING_VIOLATION || e == ERROR_LOCK_VIOLATION || e == ERROR_ACCESS_DENIED; }
static HANDLE OpenForRead(const char *path, DWORD *error) {
    for (unsigned k = 0;; ++k) {
        HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
        if (h != INVALID_HANDLE_VALUE) { *error = 0; return h; }
        DWORD e = GetLastError();
        if (!Transient(e) || k + 1 >= 5) { *error = e; return h; }   // about a second in all
        Sleep(250);
    }
}
static int OpenFailure(DWORD e) { return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? FILE_MISSING : FILE_SHUT; }

static int HashFile(const char *path, unsigned long long *hash, unsigned *size) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    unsigned long long v = kFnvBasis;
    unsigned total = 0;
    int r = FILE_OK;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, gHashBuffer, sizeof(gHashBuffer), &got, 0)) { r = FILE_SHUT; break; }
        if (!got) break;
        v = Fnv(v, gHashBuffer, got);
        total += got;
    }
    CloseHandle(h);
    *hash = v;
    *size = total;
    return r;
}

// The Doublers file of the save the game uses for `slot`, where the router says it is; `folder` (optional) receives the
// folder it is in, `link` (optional, kSidecarPathCap) the link that kept it out of the save's own folder.
static bool DoublersPath(void *state, int slot, char *out, unsigned cap, char *saveOut, char *folder, char *link = 0) {
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[UP_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save) return false;
    unsigned n = LengthA(save);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    if (saveOut) CopyA(saveOut, save, n + 1);
    unsigned cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (cut == 0 || cut == n) return false;
    static const char middle[] = "Virtual Families 2 Patcher Data\\Doublers\\";
    char older[kSidecarPathCap];
    unsigned m = sizeof(middle) - 1;
    if (n + m + 5 >= sizeof(older)) return false;
    CopyA(older, save, cut);
    CopyA(older + cut, middle, m);
    CopyA(older + cut + m, save + cut, n - cut);
    CopyA(older + cut + m + (n - cut), ".dat", 5);
    if (vf2_layout_route(older, out, cap, link, link ? kSidecarPathCap : 0) == VF2_LAYOUT_FAILED) return false;
    if (folder) {
        cut = LengthA(out);
        while (cut > 0 && out[cut - 1] != '\\') --cut;
        if (cut < 2) return false;
        CopyA(folder, out, cut - 1);
        folder[cut - 1] = 0;
    }
    return true;
}

static void EnsureFolders(const char *doublers) {
    char path[kSidecarPathCap];
    unsigned n = LengthA(doublers);
    if (n + 1 >= kSidecarPathCap) return;
    CopyA(path, doublers, n + 1);
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != '\\') --cut;
    if (cut > 1) {
        path[cut - 1] = 0;
        vf2_long_CreateDirectory(path, 0);   // the folder above it (an existing one is fine)
        path[cut - 1] = '\\';
    }
    vf2_long_CreateDirectory(path, 0);
}

// FILE_OK (read and valid), FILE_MISSING, FILE_DAMAGED (opened, failed validation) or FILE_SHUT.
static int ReadDoublers(const char *path, DoublersFile *out) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    unsigned char buf[UP_DOUBLERS_FILE_SIZE + 1];
    DWORD got = 0;
    BOOL ok = ReadFile(h, buf, sizeof(buf), &got, 0);
    CloseHandle(h);
    if (!ok) return FILE_SHUT;
    if (got != UP_DOUBLERS_FILE_SIZE) return FILE_DAMAGED;
    static const char magic[] = UP_DOUBLERS_MAGIC;
    static const unsigned char tag[8] = { 'V', 'F', '2', 'B', '2', '0', '0', 0 };
    for (unsigned k = 0; k < 8; ++k) if (buf[k] != (unsigned char)magic[k] || buf[12 + k] != tag[k]) return FILE_DAMAGED;
    if (Get32(buf + 8) != UP_DOUBLERS_FILE_VERSION || Get32(buf + 20) != UP_DOUBLERS_FILE_SIZE) return FILE_DAMAGED;
    unsigned long long sum = Fnv(kFnvBasis, buf, UP_DOUBLERS_FILE_SIZE - 8);
    if (Get32(buf + 40) != (unsigned)sum || Get32(buf + 44) != (unsigned)(sum >> 32)) return FILE_DAMAGED;
    unsigned bits = Get32(buf + 36);
    if (bits & ~(unsigned)(UP_DOUBLER_MONEY_BIT | UP_DOUBLER_FOOD_BIT)) return FILE_DAMAGED;
    out->saveHash = Get32(buf + 24) | ((unsigned long long)Get32(buf + 28) << 32);
    out->saveSize = Get32(buf + 32);
    out->bits = bits;
    return FILE_OK;
}

// A link kept the file out of the save's own folder: where it went (save_layout.h).
static void LogLink(const char *link, const char *written) {
    char note[2 * kSidecarPathCap + 64];
    Log(vf2_layout_link_note(link, written, note, sizeof(note)));
}

static bool WriteDoublers(const char *path, const char *folder, const char *link, unsigned long long saveHash,
                          unsigned saveSize, unsigned bits) {
    unsigned char buf[UP_DOUBLERS_FILE_SIZE];
    static const char magic[] = UP_DOUBLERS_MAGIC;
    for (unsigned k = 0; k < sizeof(buf); ++k) buf[k] = 0;
    CopyA((char *)buf, magic, 8);
    Put32(buf + 8, UP_DOUBLERS_FILE_VERSION);
    CopyA((char *)buf + 12, "VF2B200\0", 8);
    Put32(buf + 20, UP_DOUBLERS_FILE_SIZE);
    Put32(buf + 24, (unsigned)saveHash);
    Put32(buf + 28, (unsigned)(saveHash >> 32));
    Put32(buf + 32, saveSize);
    Put32(buf + 36, bits);
    unsigned long long sum = Fnv(kFnvBasis, buf, UP_DOUBLERS_FILE_SIZE - 8);
    Put32(buf + 40, (unsigned)sum);
    Put32(buf + 44, (unsigned)(sum >> 32));
    EnsureFolders(folder);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_layout.h)
    char temp[kSidecarPathCap + 8], helperLink[kSidecarPathCap + 8];
    gWriteError = ERROR_FILENAME_EXCED_RANGE;
    if (!vf2_layout_temp(path, link, ".tmp", temp, sizeof(temp), helperLink, sizeof(helperLink))) return false;
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) { gWriteError = GetLastError(); return false; }
    gWriteSize = UP_DOUBLERS_FILE_SIZE;
    BOOL ok = vf2_long_write_all(h, buf, UP_DOUBLERS_FILE_SIZE, &gWriteDone, &gWriteError);
    CloseHandle(h);
    if (!ok) { vf2_long_DeleteFile(temp); return false; }
    if (!vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        gWriteError = GetLastError();
        vf2_long_DeleteFile(temp);
        return false;
    }
    if (helperLink[0]) LogLink(helperLink, temp);
    return true;
}

// A damaged or foreign file is kept, renamed beside itself: "<name>.unreadable-N.dat". False leaves it where it was.
static bool MoveAside(const char *path) {
    char aside[kSidecarPathCap + 32];
    unsigned n = LengthA(path);
    DWORD error = ERROR_FILENAME_EXCED_RANGE;
    if (n >= 4 && n + 17 <= sizeof(aside)) {
        CopyA(aside, path, n - 4);
        for (unsigned k = 1; k < 1000; ++k) {
            unsigned m = n - 4;
            static const char mid[] = ".unreadable-";
            CopyA(aside + m, mid, sizeof(mid) - 1);
            m += sizeof(mid) - 1;
            char digits[4];
            unsigned d = 0, v = k;
            do { digits[d++] = (char)('0' + v % 10); v /= 10; } while (v);
            while (d) aside[m++] = digits[--d];
            CopyA(aside + m, ".dat", 5);
            if (vf2_long_MoveFileEx(path, aside, 0)) return true;
            error = GetLastError();
            if (error != ERROR_ALREADY_EXISTS && error != ERROR_FILE_EXISTS) break;
        }
    }
    char note[VF2_LAYOUT_ASIDE_NOTE];
    Log(vf2_layout_aside_note(path, error, note, sizeof(note)));
    return false;
}

static int Describes(const DoublersFile &file, const char *save) {
    unsigned long long hash = 0;
    unsigned size = 0;
    int h = HashFile(save, &hash, &size);
    if (h == FILE_SHUT) return FILE_SHUT;
    return h == FILE_OK && file.saveHash == hash && file.saveSize == size ? FILE_OK : FILE_FOREIGN;
}
static int Classify(const char *path, const char *save, DoublersFile *out) {
    int r = ReadDoublers(path, out);
    return r == FILE_OK ? Describes(*out, save) : r;
}

// A load found this slot's file shut: it is unread, and no save replaces or moves it until it is read.
static int gShutSlot = -1;
static unsigned long long gShutHash;        // the save it was loaded with, gShutSize bytes long (0: not known, or a new
                                            // family since)

// After a family's load: the bits are the save's own (its file, or the backup's file when the save is the backup's
// save, else none). A file that describes another save is not used: it is moved aside at the next save.
static void AfterLoad(void *state, int slot) {
    char path[kSidecarPathCap], save[MAX_PATH], backup[kSidecarPathCap], backupSave[MAX_PATH];
    gShutSlot = -1;
    B200Upgrades_Status.lastLoad = 4;
    if (!DoublersPath(state, slot, path, sizeof(path), save, 0)) return;
    unsigned long long hash = 0;
    unsigned size = 0;
    bool hashed = HashFile(save, &hash, &size) == FILE_OK;
    DoublersFile file = { 0, 0, 0 };
    int r = ReadDoublers(path, &file);
    if (r == FILE_SHUT) {
        gShutSlot = slot;
        gShutHash = hash;
        gShutSize = hashed ? size : 0;
        B200Upgrades_Status.lastLoad = 6;
        Log("The Doublers file could not be opened (in use?); it is left as it is", path);
    } else if (r == FILE_DAMAGED) {
        B200Upgrades_Status.lastLoad = MoveAside(path) ? 5 : 7;
    }
    if (r == FILE_OK && hashed && file.saveHash == hash && file.saveSize == size) {
        SetDoublerBits(file.bits);
        B200Upgrades_Status.lastLoad = 1;
        return;
    }
    DoublersFile older = { 0, 0, 0 };
    if (hashed && DoublersPath(state, slot + (int)UP_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0)
        && ReadDoublers(backup, &older) == FILE_OK && older.saveHash == hash && older.saveSize == size) {
        SetDoublerBits(older.bits);
        if (r != FILE_SHUT) B200Upgrades_Status.lastLoad = 2;
    }
}

static bool __fastcall DoublersLoadHook(void *state, void *, int slot) {
    if (slot <= 0) return gNextLoad(state, slot);       // the settings file
    SetDoublerBits(0);                                   // whatever the load makes, the bits held now are not its
    bool loaded = gNextLoad(state, slot);
    if (loaded) AfterLoad(state, slot);
    return loaded;
}

// Before the game's own save rotates its files (the save at slot + 20 removed, this slot's save renamed to it), the
// two files are rotated with them. False: none may be written.
static bool RotateDoublers(int slot, const char *path, const char *save, const char *backup, const char *backupSave) {
    DoublersFile mineFile = { 0, 0, 0 }, oldFile = { 0, 0, 0 };
    int mine = Classify(path, save, &mineFile);
    bool backups = mine == FILE_FOREIGN && Describes(mineFile, backupSave) == FILE_OK;
    if (gShutSlot == slot && mine != FILE_SHUT) {        // read at last: what it holds for the save that was loaded
        gShutSlot = -1;
        if (mine != FILE_DAMAGED && mine != FILE_MISSING && gShutSize && mineFile.saveHash == gShutHash
            && mineFile.saveSize == gShutSize)
            SetDoublerBits(DoublerBits() | mineFile.bits);                   // and any Doubler bought since
    }
    if (mine == FILE_SHUT || gShutSlot == slot) return false;
    int old = Classify(backup, backupSave, &oldFile);
    bool clear = old == FILE_MISSING;
    if (old == FILE_OK) clear = vf2_long_DeleteFile(backup) != 0;       // its save is the one the game removes now
    else if (old == FILE_DAMAGED || old == FILE_FOREIGN) clear = MoveAside(backup);
    vf2_layout_moved(backup);       // gone: the other place's earlier copy goes too, never read back (save_layout.h)
    if (mine == FILE_OK) {
        if (clear) vf2_long_MoveFileEx(path, backup, 0);
    } else if (backups) {
        vf2_long_DeleteFile(path);                                       // validated, and its save is removed now
    } else if (mine == FILE_DAMAGED || mine == FILE_FOREIGN) {
        if (!MoveAside(path)) return false;
    }
    vf2_layout_moved(path);         // rotated or set aside, maybe none written now: no earlier copy takes its place
    return true;
}

static bool __fastcall DoublersSaveHook(void *state, void *, int slot) {
    if (slot <= 0 || !gDoublers) return gNextSave(state, slot);   // the settings file
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap], link[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    bool named = DoublersPath(state, slot, path, sizeof(path), save, folder, link)
        && DoublersPath(state, slot + (int)UP_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0);
    bool writable = named && RotateDoublers(slot, path, save, backup, backupSave);
    bool saved = gNextSave(state, slot);
    if (!saved || !named) return saved;
    if (!writable) { B200Upgrades_Status.lastSave = 4; return saved; }
    const unsigned bits = DoublerBits();
    if (!bits) { B200Upgrades_Status.lastSave = 2; return saved; }   // no file: owns no Doubler
    unsigned long long hash = 0;
    unsigned size = 0;
    if (HashFile(save, &hash, &size) == FILE_OK && WriteDoublers(path, folder, link, hash, size, bits)) {
        B200Upgrades_Status.lastSave = 1;
        if (link[0]) LogLink(link, path);
    } else {
        B200Upgrades_Status.lastSave = 3;
        char why[64];
        Log("The Doublers file could not be written", vf2_long_write_why(why, sizeof(why), gWriteError, gWriteDone, gWriteSize));
    }
    return saved;
}

// A vtable slot holds the stock function, or a handler outside the executable (another companion DLL's): either is
// chained to. Both or neither.
static bool ChainGameState() {
    if (!gGsVtable) return false;
    const unsigned loadSlot = gGsVtable + UP_GS_LOAD_VSLOT, saveSlot = gGsVtable + UP_GS_SAVE_VSLOT;
    const unsigned load = *(const unsigned *)loadSlot, save = *(const unsigned *)saveSlot;
    if (!(load == gUpPin[UP_PIN_GS_LOAD] || (load && !InExe(load)))) return false;
    if (!(save == gUpPin[UP_PIN_GS_SAVE] || (save && !InExe(save)))) return false;
    gNextLoad = (GameStateSlotFn)load;
    gNextSave = (GameStateSlotFn)save;
    DWORD old = 0;
    if (!VirtualProtect((void *)loadSlot, 8, PAGE_READWRITE, &old)) return false;
    *(volatile unsigned *)loadSlot = (unsigned)&DoublersLoadHook;
    *(volatile unsigned *)saveSlot = (unsigned)&DoublersSaveHook;
    DWORD ignored = 0;
    VirtualProtect((void *)loadSlot, 8, old, &ignored);
    return true;
}

// ---------------------------------------------------------------- Change Appearance: the choice
// presentation / tone / headLook -1: not available (its DLL is not loaded)
struct Look { int sex, head, body, presentation, tone, headLook; };
enum { LOOK_AUTO, LOOK_YOUNG, LOOK_OLD };

static bool HolidayBody(int body) { return body >= UP_HOLIDAY_FIRST && body < UP_HOLIDAY_FIRST + UP_HOLIDAY_COUNT; }
static bool BodyValid(int body) { return (body >= 0 && body < UP_BODY_COUNT) || HolidayBody(body); }

// The game's folder (the executable's), with a trailing backslash.
static bool GameFile(const wchar_t *relative, wchar_t *out, unsigned cap) {
    DWORD n = GetModuleFileNameW(0, out, cap);
    if (!n || n >= cap) return false;
    while (n && out[n - 1] != L'\\') --n;
    if (!n || n + lstrlenW(relative) + 1 > cap) return false;
    lstrcpyW(out + n, relative);
    return true;
}
// A Holiday outfit's Details picture (the patcher's, installed with the Holiday outfits).
static bool HolidayPicture(int sex, int body, wchar_t *out, unsigned cap) {
    wchar_t rel[96];
    wchar_t num[8];
    PutInt(num, body);
    lstrcpyW(rel, L"Images\\VillagerDetailBodies\\");
    lstrcatW(rel, sex ? L"Female" : L"Male");
    lstrcatW(rel, L"\\Body_");
    lstrcatW(rel, num);
    lstrcatW(rel, L"\\Frame00.png");
    return GameFile(rel, out, cap);
}
static bool HolidayHere(int sex, int body) {
#ifdef B200UPGRADES_TEST
    (void)sex; (void)body;
    return false;
#else
    wchar_t path[MAX_PATH];
    return HolidayPicture(sex, body, path, MAX_PATH) && GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES;
#endif
}

// The next body after `body` (step +1 or -1): 0-49, then the Holiday outfits whose pictures are there.
static int StepBody(int body, int step, int sex) {
    const int count = UP_BODY_COUNT + UP_HOLIDAY_COUNT;
    int at = body;
    for (int k = 0; k < count; ++k) {
        at = ((at + step) % count + count) % count;
        if (at < UP_BODY_COUNT || HolidayHere(sex, at) || at == body) return at;
    }
    return body;
}
static int StepHead(int head, int step) { return ((head + step) % UP_HEAD_COUNT + UP_HEAD_COUNT) % UP_HEAD_COUNT; }

static Look Current(int slot) {
    const unsigned char *v = Villager(slot);
    Look l = { I32(v, LOOKS_VILLAGER_GENDER), I32(v, LOOKS_VILLAGER_HEAD), I32(v, LOOKS_VILLAGER_BODY), -1, -1, -1 };
    if (SlotFn headLook = (SlotFn)Export(L"vf2headlook_b200.dll", "B200HeadLook_Get")) {
        int h = headLook(slot);
        l.headLook = h >= LOOK_AUTO && h <= LOOK_OLD ? h : -1;
    }
    if (SlotFn pres = (SlotFn)Export(L"vf2gender_b200.dll", "B200Gender_Presentation")) {
        int p = pres(slot);
        l.presentation = p < 0 ? -1 : p ? 1 : 0;
    }
    if (SlotFn toneOf = (SlotFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneOf")) {
        int t = toneOf(slot);
        l.tone = t < 0 ? -1 : (t & 0xFF) ? (t & 0xFF) : 15;
    }
    return l;
}
static int BirthTone(int slot) {
    SlotFn toneOf = (SlotFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneOf");
    int t = toneOf ? toneOf(slot) : -1;
    return t < 0 ? 0 : (t >> 8) & 0xFF;
}

static const char *LookWord(int look) {
    return look == LOOK_YOUNG ? LogLine("Young") : look == LOOK_OLD ? LogLine("Old") : LogLine("Auto");
}

// Change Appearance not bought: logged "Purchase refused" with the reason, then the message (the reviewer on #669:
// everything is logged).
static int RefuseLook(HWND owner, int result) {
    if (const char *how = NotBoughtHow(ROW_APPEARANCE, result)) LogNotBought(PURCHASE_REFUSED, ROW_APPEARANCE, how);
    ShowResult(owner, ROW_APPEARANCE, result);
    return result;
}
// Cancel, Esc or the window's X in the chooser: "Purchase cancelled", as Virtual Families 1 logs it.
static void LogChooserCancelled() {
    LogNotBought(PURCHASE_CANCELLED, ROW_APPEARANCE,
                 LogLine("Cancel, Esc or the window's X in the Change Appearance window"));
}

// OK in the chooser: VV's ShowVV2AppearanceChooser. Nothing changed: "unchanged", nothing written or paid. A new
// head: the genetics warning first (Cancel: nothing written or paid). The price is paid once for a new head, body or
// head look (VV and Virtual Families 1: the head look is part of the looks; the gender presentation and the skin tone
// are free, the owner 2026-12-04); not enough money: nothing is written. Only free changes: they are made with no
// message (as VV). The chooser closes whatever OK did. The sex is not OK's: Change sex... makes it at once
// (ChangeSexNow).
static int CommitLook(HWND owner, int slot, const Look &want) {
    unsigned char *v = Villager(slot);
    if (!Living(v)) return RefuseLook(owner, RES_INVALID);
    const Look was = Current(slot);
    const bool head = want.head != was.head, body = want.body != was.body;
    const bool pres = want.presentation >= 0 && was.presentation >= 0 && want.presentation != was.presentation;
    const bool tone = want.tone > 0 && was.tone > 0 && want.tone != was.tone;
    bool look = want.headLook >= 0 && was.headLook >= 0 && want.headLook != was.headLook;
    if (!head && !body && !pres && !tone && !look) return RefuseLook(owner, RES_NO_CHANGE);
    if ((want.head < 0 || want.head >= UP_HEAD_COUNT) || !BodyValid(want.body) || (look && want.headLook > LOOK_OLD))
        return RefuseLook(owner, RES_BAD_RECORD);
    if (head && Box(owner, TRW(L"Warning: This will change the family member's head genetics."),
                    MB_OKCANCEL | MB_ICONWARNING) != IDOK) {
        LogNotBought(PURCHASE_CANCELLED, ROW_APPEARANCE, LogLine("Cancel on the head genetics warning"));
        return RES_CANCELLED;
    }
    const int price = RowPrice(ROW_APPEARANCE);
    if ((head || body || look) && Balance() < (double)price) {
        LogNotBought(PURCHASE_REFUSED, ROW_APPEARANCE, NotBoughtHow(ROW_APPEARANCE, RES_INSUFFICIENT));
        ShowResult(owner, ROW_APPEARANCE, RES_INSUFFICIENT);
        return RES_INSUFFICIENT;
    }
    // Gender presentation through its own DLL (it writes its own record).
    if (pres) {
        if (SlotIntFn set = (SlotIntFn)Export(L"vf2gender_b200.dll", "B200Gender_SetPresentation"))
            set(slot, want.presentation);
    }
    // The head look: Head Look's file is written at once; a file that cannot be written leaves the look (and its price)
    // out.
    if (look) {
        SlotIntFn setLook = (SlotIntFn)Export(L"vf2headlook_b200.dll", "B200HeadLook_Set");
        if (!setLook || setLook(slot, want.headLook) != 1) {
            look = false;
            if (!head && !body && !pres && !tone) return RefuseLook(owner, RES_BAD_RECORD);
        }
    }
    const bool paid = head || body || look;
    char how[192];
    {
        wchar_t dollars[32];
        PutDollars(dollars, price);
        char money[32];
        if (WideCharToMultiByte(CP_UTF8, 0, dollars, -1, money, 32, 0, 0) <= 0) money[0] = 0;
        lstrcpynA(how, LogLine("Change Appearance ("), 192);
        lstrcatA(how, money);
        lstrcatA(how, ")");
        if (look) {
            lstrcatA(how, LogLine("; Head look: "));
            lstrcatA(how, LookWord(was.headLook));
            lstrcatA(how, LogLine(" -> "));
            lstrcatA(how, LookWord(want.headLook));
        }
    }
    if (paid) {
        const int oldHead = I32(v, LOOKS_VILLAGER_HEAD), oldBody = I32(v, LOOKS_VILLAGER_BODY);
        const int sexNow = I32(v, LOOKS_VILLAGER_GENDER);
        Pay(price);
        if (head || body) {
            if (SlotFn announce = (SlotFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_PatcherChange")) announce(slot);
            *P32(v, LOOKS_VILLAGER_HEAD) = want.head;
            *P32(v, LOOKS_VILLAGER_BODY) = want.body;
            SyncTree(slot, v, want.head, want.body);
            if (ReviveLookFn revive = (ReviveLookFn)Export(L"vf2revive_b200.dll", "B200Revive_HeirLookChanged"))
                revive(slot, oldHead, oldBody);
            if (LastLookFn last = (LastLookFn)Export(L"vf2lastnames_b200.dll", "B200LastNames_LookChanged"))
                last(v, oldHead, oldBody);
        }
        const int newHead = I32(v, LOOKS_VILLAGER_HEAD), newBody = I32(v, LOOKS_VILLAGER_BODY);
        if (HistLookFn changed = (HistLookFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChanged"))
            changed(slot, oldHead, oldBody, newHead, newBody, sexNow, sexNow, how);
    }
    if (tone) {
        const int birth = BirthTone(slot);
        SlotFn reset = (SlotFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneReset");
        ToneGiveFn give = (ToneGiveFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneGive");
        if (want.tone == birth && reset) {
            reset(slot);                                 // writes its own "Reset to birth tone" record
        } else if (give && give(slot, want.tone, birth) == 1) {
            if (HistToneFn logTone = (HistToneFn)Export(L"vf2history_b200.dll", "B200History_ToneChanged"))
                logTone(slot, was.tone, want.tone, 0);
        }
    }
    if (paid) {
        ++B200Upgrades_Status.bought;
        ShowResult(owner, ROW_APPEARANCE, RES_SUCCESS);
    }
    return RES_SUCCESS;
}

// Change Appearance's Buy: VV's price question first (ConfirmVV2Upgrade before the chooser,
// build_vv2_origins_feature.py), as the other rows ask; true when the chooser opens. OK in the chooser is still the
// purchase (CommitLook): the money is checked and paid there. Cancel is logged "Purchase cancelled".
static bool AppearanceAsked(HWND owner, int slot) {
    if (!Living(Villager(slot))) {
        RefuseLook(owner, RES_INVALID);
        return false;
    }
    if (!ConfirmBuy(owner, ROW_APPEARANCE)) {
        LogNotBought(PURCHASE_CANCELLED, ROW_APPEARANCE, LogLine("Cancel on the price question"));
        return false;
    }
    return true;
}

// The chooser's state: what is picked (nothing is written until OK) and what Undo goes back to.
// ---- Head by hair color
// The Virtual Villagers patcher's "Head by hair colour" buttons (the owner, 2026-12-13): Black, Brown, Red / Ginger,
// Blonde, Other (VV's appearance_extras.h VVFP_AX_HAIR_FIRST 3510..3514; vv2_origins_icons.rc:297-302,
// vv2_origins_icons.c:3225-3261). Each picks a head of the drawn sex whose hair is that color, another one than now when
// the group holds another (VV's vvfp_ax_pick_from). The groups: the game's 50 heads of each sex (bigheads00.png, men
// column 0, women column 3) sorted by the hair in the game's own pictures, as VV sorted its heads ("adjust an index if
// any head is miscategorised"). Black-and-white, purple, cyan, multicolored, bald and the mohawk are Other.
enum { HAIR_BLACK, HAIR_BROWN, HAIR_RED, HAIR_BLONDE, HAIR_OTHER, HAIRS, HAIR_MAX = 16 };
static const unsigned char kHair[2][HAIRS][HAIR_MAX] = {
    {   // men
        { 0, 1, 2, 4, 5, 6, 7, 8, 9 },                                           // Black
        { 10, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21, 22, 23, 24, 25 },          // Brown
        { 18, 31, 32, 33, 34, 35, 36, 37 },                                      // Red / Ginger
        { 26, 27, 28, 29, 38, 39, 40, 41, 42, 43, 44, 45 },                      // Blonde
        { 3, 30, 46, 47, 48, 49 },                                               // Other
    },
    {   // women
        { 0, 1, 2, 4, 5, 6, 7 },                                                 // Black
        { 8, 9, 10, 11, 12, 13, 14, 15, 16, 19, 20, 21, 23, 24, 25, 26 },        // Brown
        { 17, 18, 22, 31, 32, 33, 34, 35, 36, 37 },                              // Red / Ginger
        { 27, 28, 29, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47 },                  // Blonde
        { 3, 30, 48, 49 },                                                       // Other
    },
};
static const unsigned char kHairN[2][HAIRS] = { { 9, 15, 8, 12, 6 }, { 7, 16, 10, 13, 4 } };

// A head of `color` for `sex` (0 men, 1 women): rows[roll % n], once more when that is the head now (VV's
// vvfp_ax_pick_from).
static int HairHead(int sex, int color, int now, unsigned roll, unsigned again) {
    if (color < 0 || color >= HAIRS) return now;
    const int s = sex == 1 ? 1 : 0;
    const int n = kHairN[s][color];
    int v = kHair[s][color][roll % (unsigned)n];
    if (v == now && n > 1) v = kHair[s][color][again % (unsigned)n];
    return v;
}

struct Picker {
    int slot;
    Look start, now;
    void Begin(int s) { slot = s; start = now = Current(s); }
    void Head(int step) { now.head = StepHead(now.head, step); }
    // Head by hair color: a head of that color for the sex the pictures show.
    void Hair(int color, unsigned roll, unsigned again) { now.head = HairHead(DrawnSex(), color, now.head, roll, again); }
    void Body(int step) { now.body = StepBody(now.body, step, DrawnSex()); }
    void Undo() { now = start; }
    // Change sex was made (at once, by its own DLL): the window shows the new sex, and Undo changes keeps it.
    void SexChanged(int sex) { now.sex = start.sex = sex; }
    void HeadLook(int look) { if (now.headLook >= 0 && look >= LOOK_AUTO && look <= LOOK_OLD) now.headLook = look; }
    // VV's Random in the Head look group (appearance_extras.h vvfp_ax_random_look): Young or Old, the other one when
    // it is already one of them; from Auto, `roll` picks.
    void RandomLook(unsigned roll) {
        if (now.headLook < 0) return;
        now.headLook = now.headLook == LOOK_YOUNG ? LOOK_OLD : now.headLook == LOOK_OLD ? LOOK_YOUNG
                     : (roll & 1) ? LOOK_OLD : LOOK_YOUNG;
    }
    // The head the pictures show: Old, or Auto from 45 (900 age units); without Head Look the game's own rule.
    bool ShowsOld(int ageUnits) const {
        return now.headLook == LOOK_OLD || (now.headLook != LOOK_YOUNG && ageUnits >= UP_OLD_HEAD_AGE);
    }
    // Original Looks' look (sex, head, body): true when it is known.
    bool OriginalKnown(int *sex, int *head, int *body) const {
        OrigGetFn get = (OrigGetFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_Get");
        return get && get(slot, sex, head, body) == 1;
    }
    // Reset to original, but the sex (ResetToOriginal changes it at once): the head and body, the Auto head look,
    // gender presentation off, the birth tone.
    void Original(int head, int body) {
        if (head >= 0 && head < UP_HEAD_COUNT && BodyValid(body)) {
            now.head = head;
            now.body = body;
        }
        if (now.presentation >= 0) now.presentation = 0;
        if (now.headLook >= 0) now.headLook = LOOK_AUTO;
        int birth = BirthTone(slot);
        if (now.tone > 0 && birth > 0) now.tone = birth;
    }
    // The sex whose pictures show: the other one while gender presentation is on (Change Sex's own rule).
    int DrawnSex() const { return now.presentation == 1 ? 1 - now.sex : now.sex; }
};

// ---------------------------------------------------------------- Change Appearance: Change sex
// VV's sex_change_ui.h (and Virtual Families 1's Change Appearance): Change sex... asks Yes / No (No the default) and
// is then made AT ONCE through Change Sex's own B200Gender_ChangeSex (the field, the Family Tree, the Sex Changes log,
// the companions, its own "Appearance changed" record) -- not by OK or Cancel, and Undo changes does not undo it:
// pressing it again changes it back. The words are the Story / Cheat Upgrades page's (story_looks.inc), with VV's
// "not by OK or Cancel" paragraph.

// `s` added to the end of `out` (`cap` letters in all), cut only when it does not fit.
static void Cat(wchar_t *out, int cap, const wchar_t *s) {
    const int n = lstrlenW(out);
    if (n < cap - 1) lstrcpynW(out + n, s, cap - n);
}

// The question's paragraphs from "This changes the sex" on, for `name`, `to` the new sex's word.
static void SexQuestionRest(wchar_t *out, int cap, const wchar_t *name, const wchar_t *to, bool pregnant) {
    wchar_t part[1200];
    const wchar_t *three[3] = { name, name, to };
    FormatW(out, cap, TRW(L"This changes the sex the game keeps for %s. The game then draws %s with the %s "
                          L"hairstyles and outfits (the same head and body numbers)."), three, 3);
    Cat(out, cap, L"\n\n");
    if (pregnant) {
        const wchar_t *two[2] = { name, name };
        FormatW(part, 1200, TRW(L"%s is pregnant. %s stays pregnant, and the baby is born as before."), two, 2);
        Cat(out, cap, part);
        Cat(out, cap, L"\n\n");
    }
    Cat(out, cap, TRW(L"Babies follow the game's own rule, which reads the sex it keeps: the game gives a couple a baby "
                      L"only when one of them is female and the other male. Nothing else changes with the sex."));
    Cat(out, cap, L"\n\n");
    Cat(out, cap, TRW(L"It is done at once, not by OK or Cancel, and Undo changes does not undo it. Press Change sex "
                      L"again to change it back."));
    Cat(out, cap, L"\n\n");
    const wchar_t *one[1] = { name };
    FormatW(part, 1200, TRW(L"These stay as they are: the name, the head and body numbers, the skills, the career, the "
                            L"marriage and every parent record. Children keep %s as the parent recorded at their "
                            L"birth."), one, 1);
    Cat(out, cap, part);
    Cat(out, cap, L"\n\n");
    FormatW(part, 1200, TRW(L"The patcher's own records follow %s: the Family Tree, the logs, the skin tone and the "
                            L"original look."), one, 1);
    Cat(out, cap, part);
}

static const wchar_t *SexWord(int sex) { return sex == 1 ? TRW(L"female") : TRW(L"male"); }

// The sex changed to the other one, at once, after `text` was answered Yes (`title` the box's). True when it was made
// (the picker then shows the new sex); No, a person no longer there or a file that could not be written: nothing.
static bool ChangeSexAsked(HWND owner, Picker &p, const wchar_t *text, const wchar_t *title) {
    SlotFn change = (SlotFn)Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex");
    if (!change || BoxTitled(owner, title, text, MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) != IDYES) return false;
    const unsigned char *v = Villager(p.slot);
    if (!Living(v)) {
        ShowResult(owner, ROW_APPEARANCE, RES_INVALID);
        return false;
    }
    if (change(p.slot) != 1) {
        BoxTitled(owner, title, TRW(L"The look could not be kept: the patcher's file for this save could not be "
                                    L"written. Nothing was changed."), MB_OK | MB_ICONWARNING);
        return false;
    }
    p.SexChanged(I32(v, LOOKS_VILLAGER_GENDER));
    return true;
}

// The Change sex... button.
static bool ChangeSexNow(HWND owner, Picker &p) {
    const unsigned char *v = Villager(p.slot);
    if (!Living(v) || !Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex")) return false;
    wchar_t name[128], text[6000], rest[5000];
    NameW(v, name, 128);
    const wchar_t *first[2] = { name, SexWord(p.now.sex ? 0 : 1) };
    FormatW(text, 6000, TRW(L"Change %s's sex to %s?"), first, 2);
    Cat(text, 6000, L"\n\n");
    SexQuestionRest(rest, 5000, name, first[1], I32(v, UP_VILLAGER_STATE + UP_STATE_PREGNANT) != 0);
    Cat(text, 6000, rest);
    return ChangeSexAsked(owner, p, text, TRW(L"Change sex"));
}

// The Reset to original button: VV's wording when the original look is not known. A known original of the other sex
// (with Change Sex and Gender Presentation) asks first, as Change sex does, and the sex is changed at once; No changes
// nothing. The rest of the original look shows in the window and OK keeps it, as any change.
static void ResetToOriginal(HWND owner, Picker &p) {
    int sex = -1, head = -1, body = -1;
    if (!p.OriginalKnown(&sex, &head, &body)) {
        Box(owner, TRW(L"Original look not known. Nothing was changed."), MB_OK | MB_ICONINFORMATION);
        return;
    }
    const unsigned char *v = Villager(p.slot);
    if ((sex == 0 || sex == 1) && sex != p.now.sex && Living(v)
        && Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex")) {
        wchar_t name[128], text[6000], part[1200], rest[5000];
        NameW(v, name, 128);
        const wchar_t *who = name;
        FormatW(text, 6000, TRW(L"Reset %s to their original look?"), &who, 1);
        Cat(text, 6000, L"\n\n");
        const wchar_t *to = SexWord(sex);
        FormatW(part, 1200, TRW(L"Their original sex is %s, so the sex is changed back at once. The rest of the "
                                L"original look shows here, and OK keeps it."), &to, 1);
        Cat(text, 6000, part);
        Cat(text, 6000, L"\n\n");
        SexQuestionRest(rest, 5000, name, to, I32(v, UP_VILLAGER_STATE + UP_STATE_PREGNANT) != 0);
        Cat(text, 6000, rest);
        if (!ChangeSexAsked(owner, p, text, TRW(L"Reset to original"))) return;
    }
    p.Original(head, body);
}

// ---------------------------------------------------------------- the windows
class Template {
    __declspec(align(4)) WORD buf[12288];
    int n;
    void Str(const wchar_t *s) { do buf[n++] = *s; while (*s++); }
public:
    DLGTEMPLATE *Begin(const wchar_t *title, int w, int h) {
        DLGTEMPLATE *t = (DLGTEMPLATE *)buf;
        t->style = DS_MODALFRAME | DS_CENTER | DS_SETFONT | WS_POPUP | WS_CAPTION | WS_SYSMENU;
        t->dwExtendedStyle = 0;
        t->cdit = 0;
        t->x = 0; t->y = 0; t->cx = (short)w; t->cy = (short)h;
        n = sizeof(DLGTEMPLATE) / 2;
        buf[n++] = 0; buf[n++] = 0;  // no menu, default class
        Str(title);
        buf[n++] = 9;                // point size
        Str(L"Segoe UI");
        return t;
    }
    void Item(WORD cls, DWORD style, int x, int y, int w, int h, int id, const wchar_t *text) {
        ++((DLGTEMPLATE *)buf)->cdit;
        if (n % 2) buf[n++] = 0;
        DLGITEMTEMPLATE *it = (DLGITEMTEMPLATE *)(buf + n);
        it->style = style | WS_CHILD | WS_VISIBLE;
        it->dwExtendedStyle = 0;
        it->x = (short)x; it->y = (short)y; it->cx = (short)w; it->cy = (short)h;
        it->id = (WORD)id;
        n += sizeof(DLGITEMTEMPLATE) / 2;
        buf[n++] = 0xFFFF; buf[n++] = cls;
        Str(text);
        buf[n++] = 0;
    }
    DLGTEMPLATE *Get() { return (DLGTEMPLATE *)buf; }
};
enum { BUTTON = 0x80, EDIT = 0x81, STATIC = 0x82, LISTBOX = 0x83, COMBOBOX = 0x85 };

// While a window of this DLL is open the game leaves fullscreen (Time Controls' own class; the game's SDL2.dll).
class LeaveFullscreen {
    typedef void *(__cdecl *GetWindowFn)();
    typedef unsigned (__cdecl *GetFlagsFn)(void *);
    typedef int (__cdecl *SetFullscreenFn)(void *, unsigned);
    void *window;
    unsigned mode;
    SetFullscreenFn setFullscreen;
public:
    LeaveFullscreen() : window(0), mode(0), setFullscreen(0) {
        HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
        if (!sdl) return;
        GetWindowFn focus = (GetWindowFn)GetProcAddress(sdl, "SDL_GetKeyboardFocus");
        GetWindowFn current = (GetWindowFn)GetProcAddress(sdl, "SDL_GL_GetCurrentWindow");
        GetFlagsFn flags = (GetFlagsFn)GetProcAddress(sdl, "SDL_GetWindowFlags");
        setFullscreen = (SetFullscreenFn)GetProcAddress(sdl, "SDL_SetWindowFullscreen");
        if (!flags || !setFullscreen) return;
        void *w = focus ? focus() : 0;
        if (!w && current) w = current();
        if (!w) return;
        const unsigned SDL_WINDOW_FULLSCREEN_DESKTOP = 0x1001, SDL_WINDOW_FULLSCREEN = 0x1;
        unsigned f = flags(w);
        if (f & SDL_WINDOW_FULLSCREEN) {
            mode = f & SDL_WINDOW_FULLSCREEN_DESKTOP;
            if (setFullscreen(w, 0) == 0) window = w;
        }
    }
    ~LeaveFullscreen() {
        if (window) setFullscreen(window, mode);
    }
};

// ---- Choose Time Skip Amount (area 1 spec: the owner, 2026-12-11, put it in Upgrade Me!, priced in money; it stays on
// Time Controls too). It is Time Controls' purchase (vf2time_b200.dll): B200Time_TimeSkipPrice for the label (-2 Time
// Controls is not installed, -1 the price cannot be read, 0 free, else the store's Time Warp price) and
// B200Time_ChooseTimeSkip for the click (its years box, price question, refusals and log records). The row is grayed
// out without Time Controls. Nothing is bought or logged here.
typedef int (__cdecl *TimeSkipPriceFn)();
typedef int (__cdecl *ChooseTimeSkipFn)(HWND owner);
static int TimeSkipPrice() {
    TimeSkipPriceFn price = (TimeSkipPriceFn)Export(L"vf2time_b200.dll", "B200Time_TimeSkipPrice");
    return price ? price() : -2;
}
// "Choose Time Skip Amount ($N)...", "(free)...", "(unavailable)..." (the price cannot be read), or
// "Choose Time Skip Amount..." without Time Controls; the same words as Time Controls' own button.
static void TimeSkipLabel(wchar_t *out, int cap, int price) {
    wchar_t cost[32];
    const wchar_t *arg = cost;
    if (price == 0) { lstrcpynW(out, TRW(L"Choose Time Skip Amount (free)..."), cap); return; }
    if (price < -1) { lstrcpynW(out, TRW(L"Choose Time Skip Amount..."), cap); return; }
    if (price > 0) PutDollars(cost, price);
    else lstrcpynW(cost, TRW(L"unavailable"), 32);
    FormatW(out, cap, TRW(L"Choose Time Skip Amount (%s)..."), &arg, 1);
}
static int BuyTimeSkip(HWND owner) {
    ChooseTimeSkipFn choose = (ChooseTimeSkipFn)Export(L"vf2time_b200.dll", "B200Time_ChooseTimeSkip");
    return choose ? choose(owner) : 0;
}

// ---- the Upgrades window (VV's dialog 212)
// A row's picture is its row + 200, its badge VV's id, the row + 100 (ID_CHECK_FIRST + row: 1100, 1102, 1103).
enum { ID_UP_SKIP_NOTE = 1101, ROW_TIME_SKIP = 1006, ID_UP_ICON = 200, ID_UP_CHECK = 100 };
static const int kRows[] = { ROW_YOUTH, ROW_RUNNING, ROW_AGE18, ROW_APPEARANCE };
// VV's icon resources (vv1_origins_icons.rc:6-9): b200upgrades.rc holds the ones used here.
enum { ICON_YOUTH = 106, ICON_RUNNING = 108, ICON_CHECK = 109 };
static const int kRowIcons[] = { ICON_YOUTH, ICON_RUNNING, ICON_YOUTH, ICON_YOUTH };
static const int kBadgeRows = 3;                         // VV2's dialog 212: no badge on Change Appearance
// The whole family's rows: VV2's Tech screen pictures and badges (vv2_origins_icons.rc:79-97: 108 and 106, each with
// the checkmark badge 109; Change Appearance for All: 106, no badge).
static const int kAllRows[] = { ROW_RUNNING_ALL, ROW_AGE18_ALL, ROW_APPEARANCE_ALL };
static const int kAllIcons[] = { ICON_RUNNING, ICON_YOUTH, ICON_YOUTH };
static const int kAllCount = 3, kAllBadgeRows = 2;
// The Doublers: VV's pictures (vv2_origins_icons.rc:62-69: 104 the Tech Point Doubler, 105 the Food Point Doubler),
// and VV's checkmark badge on the picture while the family owns it (vv2_origins_icons.c:345-350).
enum { ICON_MONEY_DOUBLER = 104, ICON_FOOD_DOUBLER = 105 };
static const int kDoublerRows[] = { ROW_MONEY_DOUBLER, ROW_FOOD_DOUBLER };
static const int kDoublerIcons[] = { ICON_MONEY_DOUBLER, ICON_FOOD_DOUBLER };

// A row's picture, as the dialog manager draws VV's ICON statement: the icon resource at the system's icon size (the
// static control takes that size). Not in this build (built without b200upgrades.rc): no picture.
static void SetIcon(HWND dlg, int id, int resource) {
    HICON icon = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(resource), IMAGE_ICON, 0, 0, LR_DEFAULTSIZE | LR_SHARED);
    if (icon) SendDlgItemMessageW(dlg, id, STM_SETICON, (WPARAM)icon, 0);
}

// Whether a row shows VV's checkmark badge: VV shows it only on an owned Tech or Food Point Doubler (vv2_origins_icons.c:
// 345-350), so here only on an owned Money or Food Doubler.
static bool RowChecked(int row) {
    return (row == ROW_MONEY_DOUBLER || row == ROW_FOOD_DOUBLER) && DoublerOwned(row);
}

#ifdef B200UPGRADES_TEST
// The test's look at the window as it opens (B200Upgrades_TestIcons): each row's picture and badge, then it closes.
static bool gTestIcons;
static char gTestIconsSeen[160];
static void TestIconsSeen(HWND dlg) {
    char *at = gTestIconsSeen;
    *at = 0;
    for (int i = 0; i < 4; ++i) {
        HICON want = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(kRowIcons[i]), IMAGE_ICON, 0, 0,
                                       LR_DEFAULTSIZE | LR_SHARED);
        HICON check = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(ICON_CHECK), IMAGE_ICON, 0, 0,
                                        LR_DEFAULTSIZE | LR_SHARED);
        HWND pic = GetDlgItem(dlg, kRows[i] + ID_UP_ICON), badge = GetDlgItem(dlg, kRows[i] + ID_UP_CHECK);
        const bool shown = want && (HICON)SendMessageW(pic, STM_GETICON, 0, 0) == want &&
                           (GetWindowLongW(pic, GWL_STYLE) & WS_VISIBLE);
        const char b = !badge ? '-' : (HICON)SendMessageW(badge, STM_GETICON, 0, 0) != check ? '?'
                     : (GetWindowLongW(badge, GWL_STYLE) & WS_VISIBLE) ? 's' : 'h';
        at += wsprintfA(at, "%s%d:%d:%c", i ? " " : "", kRowIcons[i], shown ? 1 : 0, b);
    }
    for (int i = 0; i < kAllCount; ++i) {
        HICON want = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(kAllIcons[i]), IMAGE_ICON, 0, 0,
                                       LR_DEFAULTSIZE | LR_SHARED);
        HICON check = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(ICON_CHECK), IMAGE_ICON, 0, 0,
                                        LR_DEFAULTSIZE | LR_SHARED);
        HWND pic = GetDlgItem(dlg, kAllRows[i] + ID_UP_ICON), badge = GetDlgItem(dlg, kAllRows[i] + ID_UP_CHECK);
        const bool shown = want && (HICON)SendMessageW(pic, STM_GETICON, 0, 0) == want &&
                           (GetWindowLongW(pic, GWL_STYLE) & WS_VISIBLE);
        const char b = !badge ? '-' : (HICON)SendMessageW(badge, STM_GETICON, 0, 0) != check ? '?'
                     : (GetWindowLongW(badge, GWL_STYLE) & WS_VISIBLE) ? 's' : 'h';
        at += wsprintfA(at, " %d:%d:%c", kAllIcons[i], shown ? 1 : 0, b);
    }
    for (int i = 0; i < 2; ++i) {
        HICON want = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(kDoublerIcons[i]), IMAGE_ICON, 0, 0,
                                       LR_DEFAULTSIZE | LR_SHARED);
        HICON check = (HICON)LoadImageW(gModule, MAKEINTRESOURCEW(ICON_CHECK), IMAGE_ICON, 0, 0,
                                        LR_DEFAULTSIZE | LR_SHARED);
        HWND pic = GetDlgItem(dlg, kDoublerRows[i] + ID_UP_ICON), badge = GetDlgItem(dlg, kDoublerRows[i] + ID_UP_CHECK);
        const bool shown = want && (HICON)SendMessageW(pic, STM_GETICON, 0, 0) == want &&
                           (GetWindowLongW(pic, GWL_STYLE) & WS_VISIBLE);
        const char b = !badge ? '-' : (HICON)SendMessageW(badge, STM_GETICON, 0, 0) != check ? '?'
                     : (GetWindowLongW(badge, GWL_STYLE) & WS_VISIBLE) ? 's' : 'h';
        wchar_t button[32];
        GetDlgItemTextW(dlg, kDoublerRows[i], button, 32);
        at += wsprintfA(at, " %d:%d:%c:%S", kDoublerIcons[i], shown ? 1 : 0, b, button);
    }
}
#endif

// lp: Time Controls' time skip price (-2: not installed, the row is grayed out).
static INT_PTR CALLBACK UpgradesProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_INITDIALOG) {
        EnableWindow(GetDlgItem(dlg, ROW_TIME_SKIP), (int)lp >= -1);
        for (int i = 0; i < 4; ++i) {
            SetIcon(dlg, kRows[i] + ID_UP_ICON, kRowIcons[i]);
            SetIcon(dlg, kRows[i] + ID_UP_CHECK, ICON_CHECK);        // the first three rows only (none: nothing set)
            ShowWindow(GetDlgItem(dlg, kRows[i] + ID_UP_CHECK), RowChecked(kRows[i]) ? SW_SHOW : SW_HIDE);
        }
        for (int i = 0; i < kAllCount; ++i) {
            SetIcon(dlg, kAllRows[i] + ID_UP_ICON, kAllIcons[i]);
            SetIcon(dlg, kAllRows[i] + ID_UP_CHECK, ICON_CHECK);
            ShowWindow(GetDlgItem(dlg, kAllRows[i] + ID_UP_CHECK), RowChecked(kAllRows[i]) ? SW_SHOW : SW_HIDE);
        }
        for (int i = 0; i < 2; ++i) {                    // the Doublers: the badge and Remove while owned
            SetIcon(dlg, kDoublerRows[i] + ID_UP_ICON, kDoublerIcons[i]);
            SetIcon(dlg, kDoublerRows[i] + ID_UP_CHECK, ICON_CHECK);
            ShowWindow(GetDlgItem(dlg, kDoublerRows[i] + ID_UP_CHECK), RowChecked(kDoublerRows[i]) ? SW_SHOW : SW_HIDE);
            SetDlgItemTextW(dlg, kDoublerRows[i], DoublerOwned(kDoublerRows[i]) ? TRW(L"Remove") : TRW(L"Buy"));
        }
#ifdef B200UPGRADES_TEST
        if (gTestIcons) { TestIconsSeen(dlg); EndDialog(dlg, IDCANCEL); return TRUE; }
#endif
        SetForegroundWindow(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    if (msg == WM_COMMAND && HIWORD(wp) == BN_CLICKED) {
        int id = LOWORD(wp);
        if (id == IDCANCEL || id == ROW_STORE || id == ROW_TIME_SKIP) { EndDialog(dlg, id); return TRUE; }
        for (int row : kRows)
            if (id == row) { EndDialog(dlg, id); return TRUE; }
        for (int row : kAllRows)
            if (id == row) { EndDialog(dlg, id); return TRUE; }
        for (int row : kDoublerRows)
            if (id == row) { EndDialog(dlg, id); return TRUE; }
    }
    if (msg == WM_CLOSE) { EndDialog(dlg, IDCANCEL); return TRUE; }
    return FALSE;
}

// VV's caption, "Villager Upgrades" (vv2_origins_icons.rc dialog 212; the owner, 2026-12-13: it was "Upgrades for <name>").
static int ShowUpgrades(HWND owner) {
    static Template t;
    const int skipPrice = TimeSkipPrice();
    wchar_t skipLabel[160];
    TimeSkipLabel(skipLabel, 160, skipPrice);
    t.Begin(TRW(L"Villager Upgrades"), 310, 412);
    wchar_t price[4][32], allPrice[3][32], doublerPrice[2][32];
    for (int i = 0; i < 4; ++i) {
        int y = 10 + 32 * i;
        PutDollars(price[i], RowPrice(kRows[i]));
        // VV's row (dialog 212): the picture at x 8, its badge on it at x 22, 12 units lower (below), the words from x 40
        t.Item(STATIC, SS_ICON, 8, y - 2, 24, 24, kRows[i] + ID_UP_ICON, L"");
        t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1, i == 0 ? TRW(L"Grant Youth (-35 years, min age 5; grown-ups min 18)")
                                                    : i == 1 ? TRW(L"Grant Running")
                                                    : i == 2 ? TRW(L"Set Age to 18") : TRW(L"Change Appearance"));
        t.Item(STATIC, SS_LEFT, 40, y + 12, 150, 9, -1, price[i]);
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, kRows[i], TRW(L"Buy"));
    }
    for (int i = 0; i < kBadgeRows; ++i)                 // VV's badges, on Grant Youth, Grant Running and Set Age to 18
        t.Item(STATIC, SS_ICON, 22, 20 + 32 * i, 12, 12, kRows[i] + ID_UP_CHECK, L"");
    t.Item(STATIC, SS_LEFT, 40, 138, 195, 10, -1, TRW(L"Upgrade Me! (the store)"));
    t.Item(STATIC, SS_LEFT, 40, 150, 195, 9, -1, TRW(L"The game's own upgrades for this family member"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, 139, 55, 18, ROW_STORE, TRW(L"Open"));
    // the whole family's rows: VV2's Tech screen rows (their picture and badge as there), then Choose Time Skip Amount
    t.Item(STATIC, SS_LEFT, 10, 170, 290, 10, -1, TRW(L"For the whole family:"));
    for (int i = 0; i < kAllCount; ++i) {
        int y = 186 + 32 * i;
        PutDollars(allPrice[i], i == 2 ? AllAppearancePrice() : AllPrice(kAllRows[i]));
        t.Item(STATIC, SS_ICON, 8, y - 2, 24, 24, kAllRows[i] + ID_UP_ICON, L"");
        t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1, i == 2 ? AllAppearanceName() : AllName(kAllRows[i]));
        t.Item(STATIC, SS_LEFT, 40, y + 12, 150, 9, -1, allPrice[i]);
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, kAllRows[i], TRW(L"Buy"));
    }
    for (int i = 0; i < kAllBadgeRows; ++i)              // VV2's badges (none on Change Appearance for All)
        t.Item(STATIC, SS_ICON, 22, 196 + 32 * i, 12, 12, kAllRows[i] + ID_UP_CHECK, L"");
    // the Doublers (VV's Tech menu rows, in money): their picture, the badge while owned, Buy or Remove
    for (int i = 0; i < 2; ++i) {
        int y = 282 + 32 * i;
        PutDollars(doublerPrice[i], DoublerPrice(kDoublerRows[i]));
        t.Item(STATIC, SS_ICON, 8, y - 2, 24, 24, kDoublerRows[i] + ID_UP_ICON, L"");
        t.Item(STATIC, SS_ICON, 22, y + 10, 12, 12, kDoublerRows[i] + ID_UP_CHECK, L"");
        t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1, DoublerName(kDoublerRows[i]));
        t.Item(STATIC, SS_LEFT, 40, y + 12, 195, 9, -1, doublerPrice[i]);
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, kDoublerRows[i], TRW(L"Buy"));
    }
    // Choose Time Skip Amount: the whole family, not only this member (Time Controls' own purchase)
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 40, 346, 255, 16, ROW_TIME_SKIP, skipLabel);
    t.Item(STATIC, SS_LEFT, 40, 364, 255, 9, ID_UP_SKIP_NOTE,
           skipPrice < -1 ? TRW(L"Needs the Time Controls patch.")
                          : TRW(L"The whole family moves forward 1 to 72 years, one Time Warp at a time."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 120, 378, 70, 14, IDCANCEL, TRW(L"Cancel"));
    t.Item(STATIC, SS_CENTER, 10, 398, 290, 9, -1, TRW(L"Press ESC to exit this menu."));
    return (int)DialogBoxIndirectParamW(gModule, t.Get(), owner, UpgradesProc, (LPARAM)skipPrice);
}

// ---- the Change Appearance chooser (VV's dialog 218, without what Virtual Families 2 does not have)
enum { ID_CA_BODY = 3101, ID_CA_HEAD = 3102, ID_CA_BODY_PREV = 3103, ID_CA_BODY_NEXT = 3104, ID_CA_HEAD_PREV = 3105,
       ID_CA_HEAD_NEXT = 3106, ID_CA_BODY_TEXT = 3110, ID_CA_HEAD_TEXT = 3111, ID_CA_UNDO = 3500, ID_CA_ORIGINAL = 3501,
       ID_CA_RANDOM_HEAD = 3502, ID_CA_RANDOM_BODY = 3503, ID_CA_RANDOM = 3505, ID_CA_SEX = 3506,
       ID_CA_PRESENTATION = 3507, ID_CA_TONE_LABEL = 3508, ID_CA_TONE = 3509, ID_CA_HAIR_BLACK = 3510,
       ID_CA_HAIR_BROWN = 3511, ID_CA_HAIR_RED = 3512, ID_CA_HAIR_BLONDE = 3513, ID_CA_HAIR_OTHER = 3514,
       ID_CA_BIRTH_TONE = 3515,
       ID_CA_LOOK_AUTO = 3520, ID_CA_LOOK_YOUNG = 3521, ID_CA_LOOK_OLD = 3522, ID_CA_PRICE_NOTE = 3530 };
static const int kTones[] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15 };
static const wchar_t kYoungHeads[] = L"bigheads00.png", kOldHeads[] = L"bigheads10.png",
                     kBodies[] = L"highrez_bodies_final2.png";      // in the game's Images folder

// One person's pictures of one row of a sheet, recoloured in a skin tone by Skin Tones (vf2skin_b200.dll's
// B200Skin_TonePicture: the game's own recolour and masks, never changed), kept until the pick changes.
struct TonedRow {
    Gdiplus::Bitmap *bitmap;
    unsigned char *pixels;
    const wchar_t *sheet;
    int row, person, tone;
};

struct Chooser {
    Picker pick;
    int ageUnits;
    ULONG_PTR gdiplus;
    Gdiplus::Bitmap *bodies, *young, *old, *holiday;
    int holidaySex, holidayBody;
    TonedRow tonedHead, tonedBody;
};

static void DropToned(TonedRow &t) {
    delete t.bitmap;
    delete[] t.pixels;
    t.bitmap = 0;
    t.pixels = 0;
    t.sheet = 0;
}

typedef int (__cdecl *TonePictureFn)(const wchar_t *sheet, int left, int top, int width, int height, void *pixels,
                                     int pitch, unsigned rMask, unsigned gMask, unsigned bMask, unsigned aMask, int tone);

// Person `person` (of `people` across) of row `row` of `sheet` (`file`, `rows` rows), in `tone` (1..10): the cached
// picture, or 0 (drawn as the sheet has it) when Skin Tones is not loaded, the tone is Default/Base Game, or it could not
// be recoloured.
static Gdiplus::Bitmap *Toned(TonedRow &cache, Gdiplus::Bitmap *sheet, const wchar_t *file, int people, int rows,
                              int row, int person, int tone) {
    if (!sheet || tone < 1 || tone > 10 || people <= 0 || rows <= 0) return 0;
    if (cache.bitmap && cache.sheet == file && cache.row == row && cache.person == person && cache.tone == tone)
        return cache.bitmap;
    DropToned(cache);
    TonePictureFn tonePicture = (TonePictureFn)Export(L"vf2skin_b200.dll", "B200Skin_TonePicture");
    const int pw = (int)sheet->GetWidth() / people, ph = (int)sheet->GetHeight() / rows;
    if (!tonePicture || pw <= 0 || ph <= 0 || row < 0 || row >= rows || person < 0 || person >= people) return 0;
    const int stride = pw * 4;
    unsigned char *pixels = new (std::nothrow) unsigned char[(size_t)stride * (size_t)ph];
    if (!pixels) return 0;
    Gdiplus::BitmapData data = {};
    data.Width = (UINT)pw;
    data.Height = (UINT)ph;
    data.Stride = stride;
    data.PixelFormat = PixelFormat32bppARGB;
    data.Scan0 = pixels;
    Gdiplus::Rect rect(person * pw, row * ph, pw, ph);
    if (sheet->LockBits(&rect, Gdiplus::ImageLockModeRead | Gdiplus::ImageLockModeUserInputBuf, PixelFormat32bppARGB,
                        &data) != Gdiplus::Ok) {
        delete[] pixels;
        return 0;
    }
    sheet->UnlockBits(&data);
    if (tonePicture(file, person * pw, row * ph, pw, ph, pixels, stride, 0xFF0000u, 0xFF00u, 0xFFu, 0xFF000000u,
                    tone) != 1) {
        delete[] pixels;
        return 0;
    }
    Gdiplus::Bitmap *made = new Gdiplus::Bitmap(pw, ph, stride, PixelFormat32bppARGB, pixels);   // GdipAlloc: 0, never a throw
    if (!made || made->GetLastStatus() != Gdiplus::Ok) {
        delete made;
        delete[] pixels;
        return 0;
    }
    cache.bitmap = made;
    cache.pixels = pixels;
    cache.sheet = file;
    cache.row = row;
    cache.person = person;
    cache.tone = tone;
    return made;
}

static Gdiplus::Bitmap *LoadPicture(const wchar_t *relative) {
    wchar_t path[MAX_PATH];
    if (!GameFile(relative, path, MAX_PATH)) return 0;
    Gdiplus::Bitmap *b = Gdiplus::Bitmap::FromFile(path);
    if (b && b->GetLastStatus() != Gdiplus::Ok) { delete b; b = 0; }
    return b;
}

// A Holiday outfit's Details picture by its path under Images, as Skin Tones' B200Skin_TonePicture knows it (0: not a
// Holiday body). One string each, so the toned picture's cache can tell them apart.
static const wchar_t *HolidayDetailName(int sex, int body) {
    static const wchar_t *const kNames[2][4] = {
        { L"VillagerDetailBodies\\Male\\Body_50\\Frame00.png", L"VillagerDetailBodies\\Male\\Body_51\\Frame00.png",
          L"VillagerDetailBodies\\Male\\Body_52\\Frame00.png", L"VillagerDetailBodies\\Male\\Body_53\\Frame00.png" },
        { L"VillagerDetailBodies\\Female\\Body_50\\Frame00.png", L"VillagerDetailBodies\\Female\\Body_51\\Frame00.png",
          L"VillagerDetailBodies\\Female\\Body_52\\Frame00.png", L"VillagerDetailBodies\\Female\\Body_53\\Frame00.png" },
    };
    const int b = body - UP_HOLIDAY_FIRST;
    return b >= 0 && b < 4 && b < UP_HOLIDAY_COUNT ? kNames[sex ? 1 : 0][b] : 0;
}

// One cell of a sheet (or a whole picture), as large as fits in the box and centered, on white.
static void DrawCell(HDC dc, const RECT &box, Gdiplus::Bitmap *sheet, int cols, int rows, int col, int row) {
    FillRect(dc, &box, (HBRUSH)GetStockObject(WHITE_BRUSH));
    if (!sheet || col < 0 || col >= cols || row < 0 || row >= rows) return;
    const int cw = (int)sheet->GetWidth() / cols, ch = (int)sheet->GetHeight() / rows;
    if (cw <= 0 || ch <= 0) return;
    const int bw = box.right - box.left, bh = box.bottom - box.top;
    if (bw <= 0 || bh <= 0) return;
    int w = bw, h = ch * bw / cw;
    if (h > bh) { h = bh; w = cw * bh / ch; }
    Gdiplus::Graphics g(dc);
    g.SetInterpolationMode(Gdiplus::InterpolationModeHighQualityBicubic);
    g.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHalf);
    Gdiplus::Rect dest(box.left + (bw - w) / 2, box.top + (bh - h) / 2, w, h);
    g.DrawImage(sheet, dest, col * cw, row * ch, cw, ch, Gdiplus::UnitPixel);
}

static void ShowChoice(HWND dlg, Chooser &c) {
    wchar_t text[128], num[16];
    PutInt(num, c.pick.now.body);
    const wchar_t *a1 = num;
    FormatW(text, 128, HolidayBody(c.pick.now.body) ? TRW(L"Body %s (Holiday)") : TRW(L"Body %s"), &a1, 1);
    SetDlgItemTextW(dlg, ID_CA_BODY_TEXT, text);
    PutInt(num, c.pick.now.head);
    FormatW(text, 128, c.pick.ShowsOld(c.ageUnits) ? TRW(L"Head %s (old)") : TRW(L"Head %s"), &a1, 1);
    SetDlgItemTextW(dlg, ID_CA_HEAD_TEXT, text);
    if (c.pick.now.headLook >= 0)
        CheckRadioButton(dlg, ID_CA_LOOK_AUTO, ID_CA_LOOK_OLD, ID_CA_LOOK_AUTO + c.pick.now.headLook);
    if (c.pick.now.presentation >= 0)
        CheckDlgButton(dlg, ID_CA_PRESENTATION, c.pick.now.presentation == 1 ? BST_CHECKED : BST_UNCHECKED);
    if (c.pick.now.tone > 0)
        for (int i = 0; i < (int)(sizeof(kTones) / sizeof(kTones[0])); ++i)
            if (kTones[i] == c.pick.now.tone) SendDlgItemMessageW(dlg, ID_CA_TONE, CB_SETCURSEL, (WPARAM)i, 0);
    InvalidateRect(GetDlgItem(dlg, ID_CA_BODY), 0, FALSE);
    InvalidateRect(GetDlgItem(dlg, ID_CA_HEAD), 0, FALSE);
}

static void DrawChoice(Chooser &c, const DRAWITEMSTRUCT *di) {
    const int sex = c.pick.DrawnSex();
    const int tone = c.pick.now.tone;
    if (di->CtlID == ID_CA_HEAD) {
        // bigheads00 (young) / bigheads10 (old): 6 columns (0-2 male, 3-5 female, turned), one row per head; a person
        // is 3 columns (Skin Tones' own table).
        const bool old = c.pick.ShowsOld(c.ageUnits);
        Gdiplus::Bitmap *sheet = old ? c.old : c.young;
        if (Gdiplus::Bitmap *toned = Toned(c.tonedHead, sheet, old ? kOldHeads : kYoungHeads, 2, UP_HEAD_COUNT,
                                           c.pick.now.head, sex ? 1 : 0, tone)) {
            DrawCell(di->hDC, di->rcItem, toned, 3, 1, 0, 0);
            return;
        }
        DrawCell(di->hDC, di->rcItem, sheet, 6, UP_HEAD_COUNT, sex ? 3 : 0, c.pick.now.head);
        return;
    }
    const int body = c.pick.now.body;
    if (HolidayBody(body)) {
        if (!c.holiday || c.holidaySex != sex || c.holidayBody != body) {
            delete c.holiday;
            c.holiday = 0;
            wchar_t path[MAX_PATH];
            if (HolidayPicture(sex, body, path, MAX_PATH)) {
                c.holiday = Gdiplus::Bitmap::FromFile(path);
                if (c.holiday && c.holiday->GetLastStatus() != Gdiplus::Ok) { delete c.holiday; c.holiday = 0; }
            }
            c.holidaySex = sex;
            c.holidayBody = body;
        }
        // in the person's tone too, as the game's Details screen draws it (Skin Tones' Holiday portrait mask)
        if (Gdiplus::Bitmap *toned = Toned(c.tonedBody, c.holiday, HolidayDetailName(sex, body), 1, 1, 0, 0, tone)) {
            DrawCell(di->hDC, di->rcItem, toned, 1, 1, 0, 0);
            return;
        }
        DrawCell(di->hDC, di->rcItem, c.holiday, 1, 1, 0, 0);
        return;
    }
    // highrez_bodies_final2.png: 2 columns (male, female), one row per body.
    if (Gdiplus::Bitmap *toned = Toned(c.tonedBody, c.bodies, kBodies, 2, UP_BODY_COUNT, body, sex, tone)) {
        DrawCell(di->hDC, di->rcItem, toned, 1, 1, 0, 0);
        return;
    }
    DrawCell(di->hDC, di->rcItem, c.bodies, 2, UP_BODY_COUNT, sex, body);
}

static INT_PTR CALLBACK ChooserProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    Chooser *c = (Chooser *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        c = (Chooser *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)c);
        // Change Sex and Gender Presentation off: its two controls are not shown at all (VV's sex_change_ui.h,
        // Virtual Families 1's Change Appearance), not greyed out.
        const bool genderHere = Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex") != 0;
        ShowWindow(GetDlgItem(dlg, ID_CA_SEX), genderHere ? SW_SHOW : SW_HIDE);
        ShowWindow(GetDlgItem(dlg, ID_CA_PRESENTATION), genderHere ? SW_SHOW : SW_HIDE);
        EnableWindow(GetDlgItem(dlg, ID_CA_PRESENTATION), c->pick.now.presentation >= 0);
        EnableWindow(GetDlgItem(dlg, ID_CA_ORIGINAL), Export(L"vf2origlook_b200.dll", "B200OrigLook_Get") != 0);
        ToneNameFn toneName = (ToneNameFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneName");
        const bool tones = c->pick.now.tone > 0 && toneName;
        for (int i = 0; tones && i < (int)(sizeof(kTones) / sizeof(kTones[0])); ++i) {
            wchar_t w[64];
            const char *n = toneName(kTones[i]);
            if (!n || MultiByteToWideChar(CP_UTF8, 0, n, -1, w, 64) <= 0) PutInt(w, kTones[i]);
            SendDlgItemMessageW(dlg, ID_CA_TONE, CB_ADDSTRING, 0, (LPARAM)w);
        }
        EnableWindow(GetDlgItem(dlg, ID_CA_TONE), tones);
        EnableWindow(GetDlgItem(dlg, ID_CA_TONE_LABEL), tones);
        EnableWindow(GetDlgItem(dlg, ID_CA_BIRTH_TONE), tones && BirthTone(c->pick.slot) > 0);
        for (int look = ID_CA_LOOK_AUTO; look <= ID_CA_LOOK_OLD; ++look)
            EnableWindow(GetDlgItem(dlg, look), c->pick.now.headLook >= 0);
        EnableWindow(GetDlgItem(dlg, ID_CA_RANDOM), c->pick.now.headLook >= 0);
        wchar_t note[320], dollars[32];
        PutDollars(dollars, RowPrice(ROW_APPEARANCE));
        const wchar_t *price = dollars;
        FormatW(note, 320, TRW(L"OK pays %s when the head, body or head look changes. Gender presentation and skin "
                               L"tone are free. Cancel changes nothing."), &price, 1);
        SetDlgItemTextW(dlg, ID_CA_PRICE_NOTE, note);
        ShowChoice(dlg, *c);
        SetForegroundWindow(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_DRAWITEM:
        if (c) DrawChoice(*c, (const DRAWITEMSTRUCT *)lp);
        return TRUE;
    case WM_COMMAND: {
        if (!c) break;
        const int id = LOWORD(wp);
        if (id == ID_CA_TONE && HIWORD(wp) == CBN_SELCHANGE) {
            LRESULT i = SendDlgItemMessageW(dlg, ID_CA_TONE, CB_GETCURSEL, 0, 0);
            if (i >= 0 && i < (LRESULT)(sizeof(kTones) / sizeof(kTones[0]))) c->pick.now.tone = kTones[i];
            ShowChoice(dlg, *c);                         // the preview in the new tone
            return TRUE;
        }
        if (HIWORD(wp) != BN_CLICKED) break;
        switch (id) {
        case ID_CA_LOOK_AUTO: c->pick.HeadLook(LOOK_AUTO); break;
        case ID_CA_LOOK_YOUNG: c->pick.HeadLook(LOOK_YOUNG); break;
        case ID_CA_LOOK_OLD: c->pick.HeadLook(LOOK_OLD); break;
        case ID_CA_BODY_PREV: c->pick.Body(-1); break;
        case ID_CA_BODY_NEXT: c->pick.Body(1); break;
        case ID_CA_HEAD_PREV: c->pick.Head(-1); break;
        case ID_CA_HEAD_NEXT: c->pick.Head(1); break;
        case ID_CA_RANDOM_HEAD: c->pick.Head(1 + (int)(GetTickCount() % (UP_HEAD_COUNT - 1))); break;
        case ID_CA_RANDOM_BODY: c->pick.Body(1 + (int)(GetTickCount() % (UP_BODY_COUNT - 1))); break;
        case ID_CA_RANDOM: c->pick.RandomLook(GetTickCount()); break;
        case ID_CA_HAIR_BLACK: case ID_CA_HAIR_BROWN: case ID_CA_HAIR_RED: case ID_CA_HAIR_BLONDE: case ID_CA_HAIR_OTHER: {
            const unsigned roll = GetTickCount();
            c->pick.Hair(id - ID_CA_HAIR_BLACK, roll, roll / 7 + 1);
            break;
        }
        case ID_CA_UNDO: c->pick.Undo(); break;
        case ID_CA_ORIGINAL: ResetToOriginal(dlg, c->pick); break;
        case ID_CA_SEX: ChangeSexNow(dlg, c->pick); break;
        case ID_CA_PRESENTATION:
            if (c->pick.now.presentation >= 0)
                c->pick.now.presentation = IsDlgButtonChecked(dlg, ID_CA_PRESENTATION) == BST_CHECKED ? 1 : 0;
            break;
        case ID_CA_BIRTH_TONE: {
            int birth = BirthTone(c->pick.slot);
            if (birth > 0) c->pick.now.tone = birth;
            break;
        }
        case IDOK: {
            CommitLook(dlg, c->pick.slot, c->pick.now);
            EndDialog(dlg, IDOK);
            return TRUE;
        }
        case IDCANCEL: LogChooserCancelled(); EndDialog(dlg, IDCANCEL); return TRUE;
        default: return FALSE;
        }
        ShowChoice(dlg, *c);
        return TRUE;
    }
    case WM_CLOSE: LogChooserCancelled(); EndDialog(dlg, IDCANCEL); return TRUE;
    }
    return FALSE;
}

static void ShowChooser(HWND owner, int slot) {
    static Chooser c;
    c.pick.Begin(slot);
    c.ageUnits = I32(Villager(slot), UP_VILLAGER_AGE);
    c.bodies = c.young = c.old = c.holiday = 0;
    c.holidaySex = c.holidayBody = -1;
    Gdiplus::GdiplusStartupInput input;
    c.gdiplus = 0;
    const bool gdi = Gdiplus::GdiplusStartup(&c.gdiplus, &input, 0) == Gdiplus::Ok;
    if (gdi) {
        c.bodies = LoadPicture(L"Images\\highrez_bodies_final2.png");
        c.young = LoadPicture(L"Images\\bigheads00.png");
        c.old = LoadPicture(L"Images\\bigheads10.png");
    }
    static Template t;
    wchar_t name[128], caption[256];
    NameW(Villager(slot), name, 128);
    const wchar_t *who = name;
    FormatW(caption, 256, TRW(L"Change Appearance: %s"), &who, 1);
    t.Begin(caption, 330, 334);
    t.Item(STATIC, SS_CENTER, 50, 8, 100, 9, ID_CA_BODY_TEXT, L"");
    t.Item(STATIC, SS_OWNERDRAW, 65, 20, 70, 118, ID_CA_BODY, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 45, 72, 16, 16, ID_CA_BODY_PREV, L"<");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 139, 72, 16, 16, ID_CA_BODY_NEXT, L">");
    t.Item(STATIC, SS_CENTER, 180, 8, 100, 9, ID_CA_HEAD_TEXT, L"");
    t.Item(STATIC, SS_OWNERDRAW, 195, 20, 70, 118, ID_CA_HEAD, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 175, 72, 16, 16, ID_CA_HEAD_PREV, L"<");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 269, 72, 16, 16, ID_CA_HEAD_NEXT, L">");
    t.Item(BUTTON, BS_GROUPBOX, 16, 140, 298, 26, -1, TRW(L"Head look"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, 26, 151, 104, 10, ID_CA_LOOK_AUTO,
           TRW(L"Auto (old from 45)"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 134, 151, 56, 10, ID_CA_LOOK_YOUNG, TRW(L"Young"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 194, 151, 50, 10, ID_CA_LOOK_OLD, TRW(L"Old"));
    // VV's Random (Young or Old), in the Head look group as in VV (its control id, 3505)
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP | WS_GROUP, 248, 149, 58, 13, ID_CA_RANDOM, TRW(L"Random"));
    t.Item(BUTTON, BS_GROUPBOX | WS_GROUP, 16, 172, 298, 56, -1, TRW(L"Randomize"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 26, 183, 80, 13, ID_CA_RANDOM_HEAD, TRW(L"Random head"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 114, 183, 80, 13, ID_CA_RANDOM_BODY, TRW(L"Random body"));
    // VV's Head by hair colour row (vv2_origins_icons.rc:297-302: its ids 3510-3514), its words on a line of their own
    t.Item(STATIC, SS_LEFT, 26, 200, 280, 9, -1, TRW(L"Head by hair color:"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 26, 211, 52, 13, ID_CA_HAIR_BLACK, TRW(L"Black"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 82, 211, 52, 13, ID_CA_HAIR_BROWN, TRW(L"Brown"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 138, 211, 60, 13, ID_CA_HAIR_RED, TRW(L"Red / Ginger"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 202, 211, 52, 13, ID_CA_HAIR_BLONDE, TRW(L"Blonde"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 258, 211, 48, 13, ID_CA_HAIR_OTHER, TRW(L"Other"));
    t.Item(BUTTON, BS_AUTOCHECKBOX | WS_TABSTOP, 20, 234, 290, 10, ID_CA_PRESENTATION,
           TRW(L"Gender presentation: use the other sex's look"));
    t.Item(STATIC, SS_LEFT, 20, 251, 44, 9, ID_CA_TONE_LABEL, TRW(L"Skin tone:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 66, 249, 110, 160, ID_CA_TONE, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 182, 248, 100, 13, ID_CA_BIRTH_TONE, TRW(L"Reset to birth tone"));
    t.Item(STATIC, SS_CENTER, 16, 268, 298, 18, ID_CA_PRICE_NOTE, L"");
    // the row's three buttons share the window's width, so a longer translation ("Annuler les changements") fits
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 16, 292, 96, 16, ID_CA_UNDO, TRW(L"Undo changes"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 117, 292, 96, 16, ID_CA_ORIGINAL, TRW(L"Reset to original"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 218, 292, 96, 16, ID_CA_SEX, TRW(L"Change sex..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 196, 312, 54, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 260, 312, 54, 16, IDCANCEL, TRW(L"Cancel"));
    DialogBoxIndirectParamW(gModule, t.Get(), owner, ChooserProc, (LPARAM)&c);
    DropToned(c.tonedHead);
    DropToned(c.tonedBody);
    delete c.bodies; delete c.young; delete c.old; delete c.holiday;
    c.bodies = c.young = c.old = c.holiday = 0;
    if (gdi) Gdiplus::GdiplusShutdown(c.gdiplus);
}

// ---------------------------------------------------------------- Change Appearance for All (VV2's dialog 214)
// The owner (2026-12-13): VV2's Tech screen row "Change Appearance for All", for the whole family, $450,000, through
// the looks writers Change Appearance already uses (the record's head and body with Original Looks' patcher change, the
// Family Tree, Revive's heir and Last Names; Head Look's file; Skin Tones' file) and no file of its own. VV2's window
// (vv2_origins_icons.rc:280-373, vv2_origins_icons.c:3204-3760) without its masks (Virtual Families 2 has none): for
// men and for women a Body and a Head cycler, each with VV2's "No change" before the first; the family-wide Heads (Off,
// Random, All Black / Brown / Red / Ginger / Blonde / Other hair: kHair) and Bodies (Off, Random) that gray the cyclers they
// replace; the Head look rows (Leave as is, Auto, Young, Old, Random); the Skin tone list (a skin tone alone is free,
// VV's SKIN_TONE_FOR_ALL_FREE); Undo changes and Reset to original. VV's price question first, as every row here; OK
// pays once and only when someone's head, body or head look changed. Each family member changed has one record of
// their own ("Appearance changed", or a "Cheat" record for a head look alone; a skin tone is Skin Tones' own record),
// and the purchase one more.
enum { ALL_NONE = -1, ALL_HEADS_RANDOM = 1, ALL_HEADS_HAIR = 2, ALL_LOOK_RANDOM = 3 };
struct AllPick {
    int body[2], head[2];        // [0] men, [1] women (the sex drawn); ALL_NONE: No change
    int headMode, bodyMode;      // 0 Off; heads ALL_HEADS_RANDOM or ALL_HEADS_HAIR + the color; bodies 1 Random
    int look[2];                 // ALL_NONE Leave as is, LOOK_AUTO / YOUNG / OLD, ALL_LOOK_RANDOM
    int tone;                    // 0 Leave as is, else the tone for everyone (1..10, 15 Default/Base Game)
    bool reset;                  // Reset to original: each one's original look, the Auto head look, the birth tone
};
struct AllPlan { int slot, head, body, look, tone, oldHead, oldBody, oldLook, oldTone, sex; };

// The dice: the shipped build's own (xorshift from the clock); the test build counts 0, 1, 2, ...
static unsigned gAllRoll;
static unsigned AllRoll(unsigned n) {
    if (!n) return 0;
#ifdef B200UPGRADES_TEST
    return gAllRoll++ % n;
#else
    if (!gAllRoll) gAllRoll = GetTickCount() | 1u;
    gAllRoll ^= gAllRoll << 13;
    gAllRoll ^= gAllRoll >> 17;
    gAllRoll ^= gAllRoll << 5;
    return gAllRoll % n;
#endif
}

static bool AllChosen(const AllPick &p) {        // anything at all chosen (a skin tone too)
    return p.body[0] >= 0 || p.body[1] >= 0 || p.head[0] >= 0 || p.head[1] >= 0 || p.headMode || p.bodyMode ||
           p.look[0] != ALL_NONE || p.look[1] != ALL_NONE || p.tone || p.reset;
}
static bool AllLooksChanged(const AllPlan &m) {
    return m.head != m.oldHead || m.body != m.oldBody || m.look != m.oldLook;
}

// Every living family member's new look, worked out before anything is written (VV2's vv2_caf_build_plan: Reset to
// original first, then the cyclers, then the family-wide Heads and Bodies; then the head look and the skin tone).
static int AllPlanFamily(const AllPick &p, AllPlan *out, int cap) {
    int n = 0;
    OrigGetFn orig = (OrigGetFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_Get");
    for (int slot = 0; slot < (int)LOOKS_HOUSEHOLD_SLOTS && n < cap; ++slot) {
        unsigned char *v = Villager(slot);
        if (!Living(v)) continue;
        const Look was = Current(slot);
        if (was.head < 0 || was.head >= UP_HEAD_COUNT || !BodyValid(was.body)) continue;   // a record that looks wrong
        AllPlan &m = out[n++];
        const int s = (was.presentation == 1 ? 1 - was.sex : was.sex) == 1 ? 1 : 0;      // the sex drawn
        m.slot = slot;
        m.sex = was.sex;
        m.head = m.oldHead = was.head;
        m.body = m.oldBody = was.body;
        m.look = m.oldLook = was.headLook;
        m.tone = m.oldTone = was.tone > 0 ? was.tone : 0;
        int os = 0, oh = 0, ob = 0;
        if (p.reset && orig && orig(slot, &os, &oh, &ob) == 1 && oh >= 0 && oh < UP_HEAD_COUNT && BodyValid(ob)) {
            m.head = oh;
            m.body = ob;
            if (m.look >= 0) m.look = LOOK_AUTO;
            const int birth = BirthTone(slot);
            if (m.tone > 0 && birth > 0) m.tone = birth;
        }
        if (p.head[s] >= 0) m.head = p.head[s];
        if (p.body[s] >= 0) m.body = p.body[s];
        if (p.headMode == ALL_HEADS_RANDOM) {
            m.head = (int)AllRoll(UP_HEAD_COUNT);
        } else if (p.headMode >= ALL_HEADS_HAIR && p.headMode < ALL_HEADS_HAIR + HAIRS) {
            const int c = p.headMode - ALL_HEADS_HAIR;
            m.head = kHair[s][c][AllRoll(kHairN[s][c])];
        }
        if (p.bodyMode) m.body = (int)AllRoll(UP_BODY_COUNT);
        if (m.look >= 0 && p.look[s] == ALL_LOOK_RANDOM)
            m.look = m.look == LOOK_YOUNG ? LOOK_OLD : m.look == LOOK_OLD ? LOOK_YOUNG
                   : (AllRoll(2) ? LOOK_OLD : LOOK_YOUNG);
        else if (m.look >= 0 && p.look[s] >= LOOK_AUTO && p.look[s] <= LOOK_OLD)
            m.look = p.look[s];
        if (m.tone > 0 && p.tone) m.tone = p.tone;
    }
    return n;
}

static void LogAllAppearanceNotBought(int what, const char *how) {
    if (HistPurchaseFn bought = (HistPurchaseFn)Export(L"vf2history_b200.dll", "B200History_Purchase"))
        bought(what, LogLine("Change Appearance for All"), "", -1, "", AllAppearancePrice(), 0, how);
}

// OK: the plan, the money, VV2's head genetics warning, then the head looks (the only writes that can fail: one that
// fails puts the others back and nothing is changed or paid), the heads and bodies, the skin tones, one charge and the
// records. RES_SUCCESS, RES_NO_CHANGE (said), RES_INSUFFICIENT (said; the window stays open), RES_CANCELLED (the
// warning's Cancel; the window stays open) or RES_BAD_RECORD (a head look could not be kept; said).
static int CommitAll(HWND owner, const AllPick &p) {
    const wchar_t *title = AllAppearanceName();
    if (!AllChosen(p)) {                         // VV2's words, in money
        LogAllAppearanceNotBought(PURCHASE_REFUSED, LogLine("no appearance options were selected"));
        BoxTitled(owner, title, TRW(L"No appearance options were selected. No money has been deducted."),
                  MB_OK | MB_ICONINFORMATION);
        return RES_NO_CHANGE;
    }
    static AllPlan plan[LOOKS_HOUSEHOLD_SLOTS];
    const int n = AllPlanFamily(p, plan, (int)LOOKS_HOUSEHOLD_SLOTS);
    int others = 0, tones = 0;
    bool heads = false;
    for (int k = 0; k < n; ++k) {
        if (AllLooksChanged(plan[k])) ++others;
        if (plan[k].tone != plan[k].oldTone) ++tones;
        if (plan[k].head != plan[k].oldHead) heads = true;
    }
    if (others + tones == 0) {
        LogAllAppearanceNotBought(PURCHASE_REFUSED, LogLine("no family member to change"));
        BoxTitled(owner, title,
                  TRW(L"No family members matched the selected appearance options. No money has been deducted."),
                  MB_OK | MB_ICONINFORMATION);
        return RES_NO_CHANGE;
    }
    const int price = others ? AllAppearancePrice() : 0;
    if (others && Balance() < (double)price) {
        LogAllAppearanceNotBought(PURCHASE_REFUSED, LogLine("not enough money"));
        BoxTitled(owner, title, TRW(L"Not enough money."), MB_OK | MB_ICONINFORMATION);
        return RES_INSUFFICIENT;
    }
    if (heads && BoxTitled(owner, title, TRW(L"Warning: This will change the head genetics of every family member of "
                                             L"the selected sex, affecting their descendants.\n\nProceed?"),
                           MB_OKCANCEL | MB_ICONWARNING) != IDOK) {
        LogAllAppearanceNotBought(PURCHASE_CANCELLED, LogLine("Cancel on the head genetics warning"));
        return RES_CANCELLED;
    }
    SlotIntFn setLook = (SlotIntFn)Export(L"vf2headlook_b200.dll", "B200HeadLook_Set");
    for (int k = 0; k < n; ++k) {
        if (plan[k].look == plan[k].oldLook || (setLook && setLook(plan[k].slot, plan[k].look) == 1)) continue;
        for (int j = 0; j < k; ++j)
            if (plan[j].look != plan[j].oldLook && setLook) setLook(plan[j].slot, plan[j].oldLook);
        LogAllAppearanceNotBought(PURCHASE_REFUSED, LogLine("the head looks could not be kept"));
        BoxTitled(owner, title, TRW(L"The head looks could not be kept: the patcher's file for this save could not be "
                                    L"written. Nothing was changed and no money has been deducted."),
                  MB_OK | MB_ICONINFORMATION);
        return RES_BAD_RECORD;
    }
    const double before = Balance();
    if (others) Pay(price);
    HistLookFn changed = (HistLookFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChanged");
    HistCheatFn cheat = (HistCheatFn)Export(L"vf2history_b200.dll", "B200History_Cheat");
    for (int k = 0; k < n; ++k) {
        const AllPlan &m = plan[k];
        unsigned char *v = Villager(m.slot);
        if (AllLooksChanged(m)) {
            char how[160];
            lstrcpynA(how, LogLine("Change Appearance for All"), 160);
            if (m.look != m.oldLook) {
                lstrcatA(how, LogLine("; Head look: "));
                lstrcatA(how, LookWord(m.oldLook));
                lstrcatA(how, LogLine(" -> "));
                lstrcatA(how, LookWord(m.look));
            }
            if (m.head != m.oldHead || m.body != m.oldBody) {
                if (SlotFn announce = (SlotFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_PatcherChange"))
                    announce(m.slot);
                *P32(v, LOOKS_VILLAGER_HEAD) = m.head;
                *P32(v, LOOKS_VILLAGER_BODY) = m.body;
                SyncTree(m.slot, v, m.head, m.body);
                if (ReviveLookFn revive = (ReviveLookFn)Export(L"vf2revive_b200.dll", "B200Revive_HeirLookChanged"))
                    revive(m.slot, m.oldHead, m.oldBody);
                if (LastLookFn last = (LastLookFn)Export(L"vf2lastnames_b200.dll", "B200LastNames_LookChanged"))
                    last(v, m.oldHead, m.oldBody);
                if (changed) changed(m.slot, m.oldHead, m.oldBody, m.head, m.body, m.sex, m.sex, how);
            } else if (cheat) {                  // the head look alone: its own record
                wchar_t line[96];
                MultiByteToWideChar(CP_UTF8, 0, how + lstrlenA(LogLine("Change Appearance for All; ")), -1, line, 96);
                cheat(m.slot, LogLine(L"Change Appearance for All"), line);
            }
        }
        if (m.tone != m.oldTone) {               // as Change Appearance: Skin Tones' file and its own record
            const int birth = BirthTone(m.slot);
            SlotFn reset = (SlotFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneReset");
            ToneGiveFn give = (ToneGiveFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneGive");
            if (m.tone == birth && reset) {
                reset(m.slot);
            } else if (give && give(m.slot, m.tone, birth) == 1) {
                if (HistToneFn logTone = (HistToneFn)Export(L"vf2history_b200.dll", "B200History_ToneChanged"))
                    logTone(m.slot, m.oldTone, m.tone, 0);
            }
        }
    }
    wchar_t text[300];
    if (others) {
        ++B200Upgrades_Status.bought;
        if (cheat) {
            wchar_t detail[400], line[160], a[32], b[32], c[16];
            PutDollars(a, (long long)before);
            PutDollars(b, (long long)Balance());
            PaidLine(detail, 400, price);
            PutInt(c, others);
            const wchar_t *count = c;
            FormatW(line, 160, LogLine(L"\nFamily members changed: %s"), &count, 1);
            lstrcatW(detail, line);
            const wchar_t *ab[2] = { a, b };
            FormatW(line, 160, LogLine(L"\nMoney: %s -> %s"), ab, 2);
            lstrcatW(detail, line);
            cheat(-1, LogLine(L"Change Appearance for All"), detail);
        }
        wchar_t who[64];
        Members(who, others);
        const wchar_t *arg = who;
        FormatW(text, 300, TRW(L"Change Appearance for All applied to %s."), &arg, 1);
    } else {
        lstrcpynW(text, TRW(L"The skin tones were changed. A skin tone alone is free: no money has been deducted."),
                  300);
    }
    BoxTitled(owner, title, text, MB_OK | MB_ICONINFORMATION);
    return RES_SUCCESS;
}

// The row's Buy: VV's price question first (as Change Appearance asks it); true when the window opens. Cancel is
// logged "Purchase cancelled".
static bool AllAppearanceAsked(HWND owner) {
    wchar_t dollars[32], text[512];
    PutDollars(dollars, AllAppearancePrice());
    const wchar_t *args[2] = { AllAppearanceName(), dollars };
    FormatW(text, 512, TRW(L"Do you want to buy %s for %s?\nPress OK to confirm, or Cancel."), args, 2);
    if (Box(owner, text, MB_OKCANCEL | MB_ICONQUESTION) == IDOK) return true;
    LogAllAppearanceNotBought(PURCHASE_CANCELLED, LogLine("Cancel on the price question"));
    return false;
}

enum { ID_ALL_PREVIEW = 3201,                    // + sex * 3 + part (0 body, 1 head), VV2's ids
       ID_ALL_PREV = 3211, ID_ALL_NEXT = 3221,   // + sex * 3 + part
       ID_ALL_HEADS = 3250, ID_ALL_BODIES = 3260, // + the mode
       ID_ALL_LOOK = 3520,                       // + sex * 10 + 0 Leave as is, 1 Auto, 2 Young, 3 Old, 4 Random
       ID_ALL_UNDO = 3500, ID_ALL_RESET = 3501, ID_ALL_TONE_LABEL = 3508, ID_ALL_TONE = 3509, ID_ALL_PRICE = 3510 };

struct AllChooser {
    AllPick pick;
    bool lookOffered, toneOffered, origOffered;
    Gdiplus::Bitmap *bodies, *young;
};

// A family-wide group (VV2's caf_set_group): its radio checked; any but Off grays the cyclers it replaces and clears
// them.
static void AllSetMode(HWND dlg, AllChooser &c, int part, int mode) {
    const int first = part ? ID_ALL_HEADS : ID_ALL_BODIES, count = part ? ALL_HEADS_HAIR + HAIRS : 2;
    CheckRadioButton(dlg, first, first + count - 1, first + mode);
    (part ? c.pick.headMode : c.pick.bodyMode) = mode;
    for (int s = 0; s < 2; ++s) {
        EnableWindow(GetDlgItem(dlg, ID_ALL_PREV + s * 3 + part), mode == 0);
        EnableWindow(GetDlgItem(dlg, ID_ALL_NEXT + s * 3 + part), mode == 0);
        if (mode) (part ? c.pick.head : c.pick.body)[s] = ALL_NONE;
        InvalidateRect(GetDlgItem(dlg, ID_ALL_PREVIEW + s * 3 + part), 0, FALSE);
    }
}

// Every control to its start: the window opening, and Undo changes (VV2's caf_start).
static void AllStart(HWND dlg, AllChooser &c) {
    c.pick.body[0] = c.pick.body[1] = c.pick.head[0] = c.pick.head[1] = ALL_NONE;
    c.pick.look[0] = c.pick.look[1] = ALL_NONE;
    c.pick.tone = 0;
    c.pick.reset = false;
    AllSetMode(dlg, c, 1, 0);
    AllSetMode(dlg, c, 0, 0);
    for (int s = 0; s < 2; ++s)
        CheckRadioButton(dlg, ID_ALL_LOOK + s * 10, ID_ALL_LOOK + s * 10 + 4, ID_ALL_LOOK + s * 10);
    SendDlgItemMessageW(dlg, ID_ALL_TONE, CB_SETCURSEL, 0, 0);
}

// Reset to original (VV's vvfp_ax_reset_all_ask): how many originals are known; nothing is written before OK.
static void AllAskReset(HWND dlg, AllChooser &c) {
    OrigGetFn orig = (OrigGetFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_Get");
    int known = 0, unknown = 0;
    for (int slot = 0; slot < (int)LOOKS_HOUSEHOLD_SLOTS; ++slot) {
        if (!Living(Villager(slot))) continue;
        int s = 0, h = 0, b = 0;
        if (orig && orig(slot, &s, &h, &b) == 1) ++known; else ++unknown;
    }
    const wchar_t *title = AllAppearanceName();
    if (!known) {
        BoxTitled(dlg, title, TRW(L"Original look not known. Nothing was changed."), MB_OK | MB_ICONINFORMATION);
        return;
    }
    wchar_t text[600], who[64], more[300];
    Members(who, known);
    const wchar_t *arg = who;
    FormatW(text, 600, TRW(L"Reset %s to their original look (head, body, the Auto head look and the birth skin tone) "
                           L"when you press OK? The other choices here are applied over it."), &arg, 1);
    if (unknown) {
        Members(who, unknown);
        FormatW(more, 300, TRW(L"The original look of %s is not known; they keep theirs."), &arg, 1);
        lstrcatW(text, L"\n\n");
        lstrcatW(text, more);
    }
    if (BoxTitled(dlg, title, text, MB_OKCANCEL | MB_ICONQUESTION) == IDOK) c.pick.reset = true;
}

static INT_PTR CALLBACK AllChooserProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    AllChooser *c = (AllChooser *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        c = (AllChooser *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)c);
        HWND tone = GetDlgItem(dlg, ID_ALL_TONE);
        int row = (int)SendMessageW(tone, CB_ADDSTRING, 0, (LPARAM)TRW(L"Leave as is"));
        SendMessageW(tone, CB_SETITEMDATA, row, 0);
        ToneNameFn toneName = (ToneNameFn)Export(L"vf2skin_b200.dll", "B200Skin_ToneName");
        for (int i = 0; c->toneOffered && toneName && i < (int)(sizeof(kTones) / sizeof(kTones[0])); ++i) {
            wchar_t w[64];                       // the Change Appearance chooser's list
            const char *n = toneName(kTones[i]);
            if (!n || MultiByteToWideChar(CP_UTF8, 0, n, -1, w, 64) <= 0) PutInt(w, kTones[i]);
            row = (int)SendMessageW(tone, CB_ADDSTRING, 0, (LPARAM)w);
            SendMessageW(tone, CB_SETITEMDATA, row, kTones[i]);
        }
        EnableWindow(tone, c->toneOffered && toneName);   // grayed out, as in Change Appearance, never hidden
        EnableWindow(GetDlgItem(dlg, ID_ALL_TONE_LABEL), c->toneOffered && toneName);
        for (int s = 0; s < 2; ++s)
            for (int k = 0; k <= 4; ++k) EnableWindow(GetDlgItem(dlg, ID_ALL_LOOK + s * 10 + k), c->lookOffered);
        EnableWindow(GetDlgItem(dlg, ID_ALL_RESET), c->origOffered);
        wchar_t dollars[32], text[200];
        PutDollars(dollars, AllAppearancePrice());
        const wchar_t *arg = dollars;
        FormatW(text, 200, TRW(L"OK charges %s. Cancel changes nothing."), &arg, 1);
        SetDlgItemTextW(dlg, ID_ALL_PRICE, text);
        AllStart(dlg, *c);
        SetForegroundWindow(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_DRAWITEM: {
        const DRAWITEMSTRUCT *di = (const DRAWITEMSTRUCT *)lp;
        const int id = (int)wp - ID_ALL_PREVIEW, s = id / 3, part = id % 3;
        if (!c || id < 0 || s > 1 || part > 1) return FALSE;
        const int pickNow = part ? c->pick.head[s] : c->pick.body[s];
        if (pickNow < 0) {                       // VV2's "No change"
            FillRect(di->hDC, &di->rcItem, (HBRUSH)GetStockObject(WHITE_BRUSH));
            RECT box = di->rcItem;
            SetBkMode(di->hDC, TRANSPARENT);
            HGDIOBJ font = SelectObject(di->hDC, (HFONT)SendMessageW(di->hwndItem, WM_GETFONT, 0, 0));
            DrawTextW(di->hDC, TRW(L"No change"), -1, &box, DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
            SelectObject(di->hDC, font);
        } else if (part) {                       // bigheads00: 6 columns (0-2 male, 3-5 female), one row per head
            DrawCell(di->hDC, di->rcItem, c->young, 6, UP_HEAD_COUNT, s ? 3 : 0, pickNow);
        } else {                                 // highrez_bodies_final2: 2 columns (male, female), one row per body
            DrawCell(di->hDC, di->rcItem, c->bodies, 2, UP_BODY_COUNT, s, pickNow);
        }
        FrameRect(di->hDC, &di->rcItem, (HBRUSH)GetStockObject(GRAY_BRUSH));
        return TRUE;
    }
    case WM_COMMAND: {
        if (!c) return FALSE;
        const int id = LOWORD(wp);
        if ((id >= ID_ALL_PREV && id < ID_ALL_PREV + 6) || (id >= ID_ALL_NEXT && id < ID_ALL_NEXT + 6)) {
            const int k = id >= ID_ALL_NEXT ? id - ID_ALL_NEXT : id - ID_ALL_PREV, s = k / 3, part = k % 3;
            if (part > 1) return TRUE;
            int &v = (part ? c->pick.head : c->pick.body)[s];
            const int count = part ? UP_HEAD_COUNT : UP_BODY_COUNT;
            v += id >= ID_ALL_NEXT ? 1 : -1;     // VV2's caf_cycle: No change, then 0 .. 49
            if (v < ALL_NONE) v = count - 1;
            if (v >= count) v = ALL_NONE;
            InvalidateRect(GetDlgItem(dlg, ID_ALL_PREVIEW + k), 0, FALSE);
        } else if (id >= ID_ALL_HEADS && id < ID_ALL_HEADS + ALL_HEADS_HAIR + HAIRS) {
            AllSetMode(dlg, *c, 1, id - ID_ALL_HEADS);
        } else if (id >= ID_ALL_BODIES && id < ID_ALL_BODIES + 2) {
            AllSetMode(dlg, *c, 0, id - ID_ALL_BODIES);
        } else if (id >= ID_ALL_LOOK && id < ID_ALL_LOOK + 15 && (id - ID_ALL_LOOK) % 10 <= 4) {
            const int s = (id - ID_ALL_LOOK) / 10, k = (id - ID_ALL_LOOK) % 10;
            c->pick.look[s] = k == 0 ? ALL_NONE : k == 4 ? ALL_LOOK_RANDOM : k - 1;
        } else if (id == ID_ALL_TONE && HIWORD(wp) == CBN_SELCHANGE) {
            const int sel = (int)SendDlgItemMessageW(dlg, ID_ALL_TONE, CB_GETCURSEL, 0, 0);
            c->pick.tone = sel < 0 ? 0 : (int)SendDlgItemMessageW(dlg, ID_ALL_TONE, CB_GETITEMDATA, sel, 0);
        } else if (id == ID_ALL_UNDO) {
            AllStart(dlg, *c);
        } else if (id == ID_ALL_RESET) {
            AllAskReset(dlg, *c);
        } else if (id == IDOK) {
            const int r = CommitAll(dlg, c->pick);
            if (r != RES_INSUFFICIENT && r != RES_CANCELLED) EndDialog(dlg, IDOK);
        } else if (id == IDCANCEL) {
            LogAllAppearanceNotBought(PURCHASE_CANCELLED,
                                      LogLine("Cancel, Esc or the window's X in the Change Appearance for All window"));
            EndDialog(dlg, IDCANCEL);
        }
        return TRUE;
    }
    case WM_CLOSE:
        LogAllAppearanceNotBought(PURCHASE_CANCELLED,
                                  LogLine("Cancel, Esc or the window's X in the Change Appearance for All window"));
        EndDialog(dlg, IDCANCEL);
        return TRUE;
    }
    return FALSE;
}

// VV2's dialog 214, without the masks: the men's and the women's cyclers (each with its Head look row), the family-wide
// Heads and Bodies and the Skin tone list on the right, the price, then Undo changes / Reset to original / OK / Cancel.
static void ShowAllChooser(HWND owner) {
    static AllChooser c;
    c.pick = AllPick();
    c.lookOffered = Export(L"vf2headlook_b200.dll", "B200HeadLook_Set") != 0;
    c.toneOffered = Export(L"vf2skin_b200.dll", "B200Skin_ToneGive") != 0 &&
                    Export(L"vf2skin_b200.dll", "B200Skin_ToneOf") != 0;
    c.origOffered = Export(L"vf2origlook_b200.dll", "B200OrigLook_Get") != 0;
    c.bodies = c.young = 0;
    Gdiplus::GdiplusStartupInput input;
    ULONG_PTR token = 0;
    const bool gdi = Gdiplus::GdiplusStartup(&token, &input, 0) == Gdiplus::Ok;
    if (gdi) {
        c.bodies = LoadPicture(L"Images\\highrez_bodies_final2.png");
        c.young = LoadPicture(L"Images\\bigheads00.png");
    }
    static Template t;
    t.Begin(TRW(L"Change Appearance for All"), 486, 304);
    for (int s = 0; s < 2; ++s) {
        int y = 4 + s * 132;
        t.Item(BUTTON, BS_GROUPBOX, 6, y, 296, 128, -1,
               s ? TRW(L"Female Family Members") : TRW(L"Male Family Members"));
        for (int part = 0; part < 2; ++part) {
            int x = 22 + part * 140;
            t.Item(STATIC, SS_CENTER, x, y + 12, 70, 9, -1, part ? TRW(L"Head") : TRW(L"Body"));
            t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, x - 14, y + 46, 12, 20, ID_ALL_PREV + s * 3 + part, L"<");
            t.Item(STATIC, SS_OWNERDRAW, x, y + 22, 70, 74, ID_ALL_PREVIEW + s * 3 + part, L"");
            t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, x + 72, y + 46, 12, 20, ID_ALL_NEXT + s * 3 + part, L">");
        }
        t.Item(STATIC, SS_LEFT, 12, y + 100, 120, 9, -1, TRW(L"Head look:"));
        for (int k = 0; k < 5; ++k)
            t.Item(BUTTON, BS_AUTORADIOBUTTON | (k ? 0 : WS_GROUP | WS_TABSTOP),
                   k == 0 ? 12 : k == 1 ? 78 : k == 2 ? 172 : k == 3 ? 212 : 248, y + 112,
                   k == 0 ? 64 : k == 1 ? 92 : k == 2 ? 38 : k == 3 ? 34 : 50, 10, ID_ALL_LOOK + s * 10 + k,
                   k == 0 ? TRW(L"Leave as is") : k == 1 ? TRW(L"Auto (old from 45)") : k == 2 ? TRW(L"Young")
                   : k == 3 ? TRW(L"Old") : TRW(L"Random"));
    }
    t.Item(BUTTON, BS_GROUPBOX, 310, 4, 170, 100, -1, TRW(L"Family-wide Heads"));
    for (int k = 0; k < ALL_HEADS_HAIR + HAIRS; ++k)
        t.Item(BUTTON, BS_AUTORADIOBUTTON | (k ? 0 : WS_GROUP | WS_TABSTOP), 318, 16 + k * 12, 156, 10,
               ID_ALL_HEADS + k,
               k == 0 ? TRW(L"Off (use Head selectors at left)") : k == 1 ? TRW(L"Random (by sex)")
               : k == 2 ? TRW(L"All Black Hair") : k == 3 ? TRW(L"All Brown Hair")
               : k == 4 ? TRW(L"All Red / Ginger Hair") : k == 5 ? TRW(L"All Blonde Hair")
               : TRW(L"All Other Hair / Styles"));
    t.Item(BUTTON, BS_GROUPBOX, 310, 108, 170, 40, -1, TRW(L"Family-wide Bodies"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, 318, 120, 156, 10, ID_ALL_BODIES,
           TRW(L"Off (use Body selectors at left)"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 318, 132, 156, 10, ID_ALL_BODIES + 1, TRW(L"Random (by sex)"));
    t.Item(STATIC, SS_LEFT, 312, 158, 40, 9, ID_ALL_TONE_LABEL, TRW(L"Skin tone:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP | WS_GROUP, 354, 156, 126, 160, ID_ALL_TONE, L"");
    t.Item(STATIC, SS_LEFT, 312, 176, 168, 60, -1,
           TRW(L"A skin tone alone is free. The head look and the skin tone need Head Look and Skin Tones."));
    t.Item(STATIC, SS_CENTER, 6, 268, 474, 9, ID_ALL_PRICE, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 8, 282, 92, 16, ID_ALL_UNDO, TRW(L"Undo changes"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 104, 282, 92, 16, ID_ALL_RESET, TRW(L"Reset to original"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 374, 282, 50, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 430, 282, 50, 16, IDCANCEL, TRW(L"Cancel"));
    DialogBoxIndirectParamW(gModule, t.Get(), owner, AllChooserProc, (LPARAM)&c);
    delete c.bodies;
    delete c.young;
    c.bodies = c.young = 0;
    if (gdi) Gdiplus::GdiplusShutdown(token);
}

// ---------------------------------------------------------------- the Upgrade Me! button
// 1: the game opens its own Upgrade Me! page (the store), as before; 0: the Details screen stays.
static int __cdecl OnUpgradeMe(unsigned char *villager) {
    const int slot = SlotOf(villager);
    if (slot < 0 || !Living(villager)) return 1;         // not a household member we know: the stock button
    ++B200Upgrades_Status.opened;
    LeaveFullscreen windowed;
    HWND owner = GetActiveWindow();
    // VV's Villager Upgrades loop (build_vv2_origins_feature.py: jmp detail_loop): after a row the Upgrades window opens
    // again, until Cancel, Esc, the window's X or the store row. A time skip on its way goes back to the game, which
    // runs it.
    for (;;) {
        const int row = ShowUpgrades(owner);
        if (row == ROW_STORE) return 1;
        if (row == ROW_TIME_SKIP) {
            if (BuyTimeSkip(owner)) return 0;            // Time Controls asks, refuses, logs and starts it
        } else if (row == ROW_APPEARANCE) {
            if (AppearanceAsked(owner, slot)) ShowChooser(owner, slot);   // VV's price question, then the chooser
        } else if (row == ROW_YOUTH || row == ROW_RUNNING || row == ROW_AGE18) {
            BuyRow(owner, slot, row);
        } else if (row == ROW_RUNNING_ALL || row == ROW_AGE18_ALL) {
            BuyAll(owner, row);                          // the whole family
        } else if (row == ROW_APPEARANCE_ALL) {
            if (AllAppearanceAsked(owner)) ShowAllChooser(owner);   // VV's price question, then VV2's window 214
        } else if (row == ROW_MONEY_DOUBLER || row == ROW_FOOD_DOUBLER) {
            BuyDoubler(owner, row);                      // bought, or removed at once
        } else {
            return 0;                                    // Cancel, Esc or the window's X
        }
        if (!Living(Villager(slot))) return 0;
    }
}

// Retargets HandleMouse's CSound::Play(5Bh) of the Upgrade Me! button. On entry: the return address (+63h) and the
// 5Bh on the stack, ecx the CSound static, ebx the member shown. The sound plays as before; then the Upgrades window;
// then on to +63h (the store page) or the function's own tail (+160h, the Details screen stays).
__declspec(naked) static void UpgradeMeStub() {
    __asm {
        add esp, 4
        call dword ptr [gPlay]
        pushad
        push ebx
        call OnUpgradeMe
        add esp, 4
        test eax, eax
        popad
        jz stay
        jmp dword ptr [gStoreResume]
    stay:
        jmp dword ptr [gClickTail]
    }
}

// Makes the code at `site` a call to `to`, and the rest of its `len` bytes nothing (NOP).
static bool WriteCall(unsigned site, const void *to, unsigned len) {
    DWORD old = 0;
    if (!VirtualProtect((void *)site, len, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(volatile unsigned char *)site = 0xE8;
    *(volatile unsigned *)(site + 1) = (unsigned)to - (site + 5);
    for (unsigned i = 5; i < len; ++i) *(volatile unsigned char *)(site + i) = 0x90;
    DWORD ignored = 0;
    VirtualProtect((void *)site, len, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)site, len);
    return true;
}

static bool Install() {
    return WriteCall(gUpPin[UP_PIN_VS_HANDLE_MOUSE] + UP_SOUND_CALL, (const void *)&UpgradeMeStub, 5);
}

// ---------------------------------------------------------------- the store's own Set Age to 18 row
// It writes only the age (mov dword [eax + the age], 18 years). This in its place, on the same villager (eax), moves the
// age lived through and a pregnancy too, as the Upgrades window's row does. Every register and flag stays.
static void __cdecl OnSetAge18(unsigned char *villager) { PersonAgeMove(villager, UP_AGE_18_UNITS); }
__declspec(naked) static void SetAge18Stub() {
    __asm {
        pushfd
        pushad
        cld
        push eax
        call OnSetAge18
        add esp, 4
        popad
        popfd
        ret
    }
}
static bool SetAgeRow(unsigned write) {
    return WriteCall(write, (const void *)&SetAge18Stub, sizeof(kUpBytes_set_age_18) - UP_SET_AGE_WRITE);
}
static void FixSetAgeRow() {
    unsigned at = 0;
    if (Count(sizeof(kUpBytes_set_age_18), kUpBytes_set_age_18, kUpMask_set_age_18, 0, 0, &at) == 1)
        SetAgeRow(at + UP_SET_AGE_WRITE);
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(gModule, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return false;
    while (n && path[n - 1] != L'\\') --n;
    static const wchar_t ini[] = L"vf2upgrades.ini";
    if (!n || n + sizeof(ini) / sizeof(ini[0]) > MAX_PATH) return false;
    lstrcpyW(path + n, ini);
    return GetPrivateProfileIntW(L"Patches", L"DetailsUpgrades", 0, path) == 1;
}

// Head Look (vf2headlook_b200.dll, beside this DLL): Change Appearance's head look, installed with this setting. Not
// there, or it installs nothing: the chooser's head look is greyed out and the game's own rule draws.
static void StartHeadLook() {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(gModule, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return;
    while (n && path[n - 1] != L'\\') --n;
    static const wchar_t dll[] = L"vf2headlook_b200.dll";
    if (!n || n + sizeof(dll) / sizeof(dll[0]) > MAX_PATH) return;
    lstrcpyW(path + n, dll);
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) return;
    HMODULE m = LoadLibraryW(path);
    typedef int (__cdecl *StartupFn)();
    StartupFn start = m ? (StartupFn)GetProcAddress(m, "B200HeadLook_Startup") : 0;
    if (start) start();
}

// Called once by vf2outfits_b200.dll's startup (from the executable's loader), before the game loop starts.
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_Startup() {
    static bool started = false;
    if (started) return (int)B200Upgrades_Status.installed;
    started = true;
    if (!SettingOn()) return 0;
    B200Upgrades_Status.requested = 1;
    if (!Resolve() || !Install()) return 0;
    B200Upgrades_Status.installed = 1;
    FixSetAgeRow();
    // the Doublers: their five hooks and the file around the game's Load and Save, all or none
    if (InstallDoublerHooks()) {
        if (ChainGameState()) {
            gDoublers = gDoublerWords;
            B200Upgrades_Status.doublers = B200Upgrades_Status.chained = 1;
        } else {
            RemoveDoublerHooks(DOUBLER_HOOKS);
        }
    }
    if (!gDoublers) Log("The Money Doubler and the Food Doubler are off: this version of the game does not have the code they need");
    StartHeadLook();
    return 1;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200UPGRADES_TEST
// The harness (upgrades_harness.cpp) hands over its villager records (30, laid out as CVillager), its money (a double
// and a thiscall spend), and its message box; then runs a row or the chooser as the windows would.
extern "C" __declspec(dllexport) void __cdecl B200Upgrades_TestSetup(unsigned char *villagers, unsigned char *money,
                                                                    void *spend, void *box) {
    gManagerBase = villagers - LOOKS_VILLAGER_ARRAY_OFFSET;
    gTreeBase = 0;
    gMoney = money;
    gSpend = (SpendFn)spend;
    gTestBox = (TestBoxFn)box;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestBuy(int slot, int row) {
    return BuyRow(0, slot, row);
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestNewAge(int row, int ageUnits, int grown) {
    return NewAge(row, ageUnits, grown != 0);
}
// The store row's own code, in memory of the harness's: its write (at `code` + UP_SET_AGE_WRITE) is replaced as in the game.
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestSetAgeRow(unsigned char *code) {
    return SetAgeRow((unsigned)code + UP_SET_AGE_WRITE) ? 1 : 0;
}
// The store's multiplier (0: none) and Free and Guaranteed Cheats, as Resolve finds them in the game.
extern "C" __declspec(dllexport) void __cdecl B200Upgrades_TestPrices(void *multiplier, int freeCheats) {
    gPriceMultiplier = (PriceFn)multiplier;
    gFreeCheats = freeCheats != 0;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestPrice(int row) { return RowPrice(row); }
// The Choose Time Skip Amount row: its label (from Time Controls' price) and its Buy (Time Controls' purchase).
extern "C" __declspec(dllexport) const wchar_t *__cdecl B200Upgrades_TestTimeSkipLabel() {
    static wchar_t label[160];
    TimeSkipLabel(label, 160, TimeSkipPrice());
    return label;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestTimeSkip() { return BuyTimeSkip(0); }
// The whole family's rows: 1010 Grant Running to All Family Members, 1011 All Family Members are Exactly 18.
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestBuyAll(int row) { return BuyAll(0, row); }
// The Upgrades window as it opens: "icon:shown:badge" per row (badge h hidden, s shown, - none, ? not the checkmark).
extern "C" __declspec(dllexport) const char *__cdecl B200Upgrades_TestIcons() {
    gTestIcons = true;
    ShowUpgrades(0);
    gTestIcons = false;
    return gTestIconsSeen;
}
// The five hooks over the real executable (tests/test_b200_details_upgrades.py, emulated): 1 when they are in, with
// `words` as the DLL's own.
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestDoublerHooks(unsigned *words) {
    if (!Resolve() || !InstallDoublerHooks()) return 0;
    gDoublers = words;
    return 1;
}
// The Doublers: the DLL's words (0: the hooks are not in), a row (1012 Money, 1013 Food), the bits now.
extern "C" __declspec(dllexport) void __cdecl B200Upgrades_TestDoublers(unsigned *words) {
    gDoublers = words;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestBuyDoubler(int row) { return BuyDoubler(0, row); }
// The Doublers file around the game's own Load and Save (the harness's theGameState: its vtable's MakePath, and the
// two functions the hooks pass on to).
extern "C" __declspec(dllexport) void __cdecl B200Upgrades_TestChain(void *load, void *save) {
    gNextLoad = (GameStateSlotFn)load;
    gNextSave = (GameStateSlotFn)save;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestLoad(void *state, int slot) {
    return DoublersLoadHook(state, 0, slot) ? 1 : 0;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestSave(void *state, int slot) {
    return DoublersSaveHook(state, 0, slot) ? 1 : 0;
}
// Change Appearance's Buy in the Upgrades window: 1 when the chooser would open (after the price question).
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestAppearanceBuy(int slot) {
    return AppearanceAsked(0, slot) ? 1 : 0;
}
// The chooser, by its buttons: h / H next / previous head, b / B body, s Change sex..., p gender presentation,
// a / y / O the head look Auto / Young / Old, R the head look's Random (from Auto: Young), 1-5 Head by hair color
// (Black, Brown, Red / Ginger, Blonde, Other; the group's first head, its second when that is the head now), r Reset to original,
// u Undo changes, o OK (the chooser stays open unless OK closes it), c Cancel. The result of the last OK, or -1.
// Change Appearance for All, by its controls (the dice count 0, 1, 2, ... from the start): q the price question
// (RESULT 1: the window opens); Hm<n> / Hf<n> the men's / women's head n (- No change), Bm<n> / Bf<n> the bodies;
// X Heads Random, C<k> Heads All of hair color k (0 Black .. 4 Other), O Heads Off, Y Bodies Random, N Bodies Off;
// Lm<k> / Lf<k> the head look (0 Leave as is, 1 Auto, 2 Young, 3 Old, 4 Random); T<n> the skin tone; Z Reset to
// original; u Undo changes; o OK; c Cancel. The result of the last OK (or q), or -1.
static int TestNumber(const char *&k) {
    int sign = 1, n = 0;
    if (k[1] == '-') { sign = -1; ++k; }
    while (k[1] >= '0' && k[1] <= '9') n = n * 10 + (*++k - '0');
    return sign * n;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestAll(const char *keys) {
    AllPick p = AllPick();
    p.body[0] = p.body[1] = p.head[0] = p.head[1] = p.look[0] = p.look[1] = ALL_NONE;
    gAllRoll = 0;
    int result = -1;
    for (const char *k = keys; *k; ++k) {
        switch (*k) {
        case 'q': result = AllAppearanceAsked(0) ? 1 : 0; break;
        case 'H': case 'B': case 'L': {
            const char what = *k;
            const int s = *++k == 'f' ? 1 : 0;
            const int n = TestNumber(k);
            if (what == 'H') p.head[s] = n < 0 ? ALL_NONE : n;
            else if (what == 'B') p.body[s] = n < 0 ? ALL_NONE : n;
            else p.look[s] = n == 0 ? ALL_NONE : n == 4 ? ALL_LOOK_RANDOM : n - 1;
            break;
        }
        case 'X': p.headMode = ALL_HEADS_RANDOM; p.head[0] = p.head[1] = ALL_NONE; break;
        case 'C': p.headMode = ALL_HEADS_HAIR + TestNumber(k); p.head[0] = p.head[1] = ALL_NONE; break;
        case 'O': p.headMode = 0; break;
        case 'Y': p.bodyMode = 1; p.body[0] = p.body[1] = ALL_NONE; break;
        case 'N': p.bodyMode = 0; break;
        case 'T': p.tone = TestNumber(k); break;
        case 'Z': p.reset = true; break;
        case 'u':
            p = AllPick();
            p.body[0] = p.body[1] = p.head[0] = p.head[1] = p.look[0] = p.look[1] = ALL_NONE;
            break;
        case 'o': result = CommitAll(0, p); break;
        case 'c':
            LogAllAppearanceNotBought(PURCHASE_CANCELLED,
                                      LogLine("Cancel, Esc or the window's X in the Change Appearance for All window"));
            return RES_CANCELLED;
        }
    }
    return result;
}
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestChooser(int slot, const char *keys) {
    if (!Living(Villager(slot))) return RES_INVALID;
    Picker p;
    p.Begin(slot);
    for (const char *k = keys; *k; ++k) {
        switch (*k) {
        case 'h': p.Head(1); break;
        case 'H': p.Head(-1); break;
        case 'b': p.Body(1); break;
        case 'B': p.Body(-1); break;
        case 's': ChangeSexNow(0, p); break;
        case 'p': if (p.now.presentation >= 0) p.now.presentation = 1 - p.now.presentation; break;
        case 'a': p.HeadLook(LOOK_AUTO); break;
        case 'y': p.HeadLook(LOOK_YOUNG); break;
        case 'O': p.HeadLook(LOOK_OLD); break;
        case 'R': p.RandomLook(0); break;
        case '1': case '2': case '3': case '4': case '5': p.Hair(*k - '1', 0, 1); break;   // Head by hair color
        case 'r': ResetToOriginal(0, p); break;
        case 'u': p.Undo(); break;
        case 'o': return CommitLook(0, slot, p.now);    // OK closes the chooser, whatever it did
        case 'c': LogChooserCancelled(); return RES_CANCELLED;
        }
    }
    return -1;
}
#endif

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        gModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
