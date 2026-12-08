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
//   Grant Youth (-35 years, min age 5)   $50,000   35 years younger, never under 5 (VV's rule)
//   Grant Running                        $40,000   "running" (like 1Dh) added to the Likes, a Running dislike removed
//   Set Age to 18                        $50,000   the age exactly 18 (360 age units, as the game's own row writes it)
//   Change Appearance                    $5,000    the chooser: head and body with live pictures (the game's own),
//                                                  sex, gender presentation and skin tone (free)
//   Upgrade Me! (the store)              the game's own Upgrade Me! page, exactly as before
// The price is paid only when the player says OK and something changes, the way the store pays
// (CScrollingStoreScene::HandlePurchaseItem's money call). Every change goes to the Family History log.
//
// The family member's age is the only thing that sets their life stage in Virtual Families 2 (every draw reads it:
// smaller below 14, the old head from 45), so writing the age moves the stage, as the game's own Set Age to 18 row does.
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
#include <objidl.h>
#pragma warning(push, 3)
#include <gdiplus.h>
#pragma warning(pop)
#include "b200upgrades_sites.h"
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
};
extern "C" __declspec(dllexport) volatile UpStatus B200Upgrades_Status = { UP_STATUS_MAGIC, 1u, 0, 0, 0, 0 };

// ---------------------------------------------------------------- the game in the live image
static unsigned gUpPin[UP_PIN_COUNT];
static unsigned char *gManagerBase, *gTreeBase;
static unsigned char *gMoney;                            // the CMoney static: its balance is the double at +0
typedef void (__thiscall *SpendFn)(void *money, float amount, bool flag);
static SpendFn gSpend;                                   // the money wrapper (CMoney::Adjust, then the goals)
static unsigned gPlay, gStoreResume, gClickTail;         // CSound::Play; HandleMouse +63h and +160h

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

// Every pin found exactly once and every derivation proved: true. Nothing is written. The family's two pins are
// matched with their splice range as a wildcard (another companion may have spliced it).
static bool Resolve() {
    for (unsigned k = 0; k < UP_PIN_COUNT; ++k) {
        unsigned at = 0;
        if (Count(kUpPins[k].len, kUpPins[k].bytes, kUpPins[k].mask, 0, 0, &at) != 1) return false;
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
static void Pay(int dollars) { gSpend(gMoney, -(float)dollars, false); }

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
static int Box(HWND owner, const wchar_t *text, unsigned flags) {
    const wchar_t *title = TRW(L"Upgrades");
#ifdef B200UPGRADES_TEST
    (void)owner;
    return gTestBox ? gTestBox(title, text, flags) : IDCANCEL;
#else
    return MessageBoxW(owner, text, title, flags | MB_TOPMOST | MB_SETFOREGROUND);
#endif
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

// VV's ShowVV2UpgradeResult, in dollars and about a family member.
static void ShowResult(HWND owner, int row, int result) {
    wchar_t text[640];
    const wchar_t *name = RowName(row);
    switch (result) {
    case RES_SUCCESS: FormatW(text, 640, TRW(L"%s completed."), &name, 1); break;
    case RES_NO_CHANGE:
        lstrcpynW(text, row == ROW_YOUTH ? TRW(L"This family member is already full of youth. No money has been spent.")
                        : row == ROW_RUNNING ? TRW(L"This family member already likes Running. No money has been spent.")
                        : row == ROW_AGE18 ? TRW(L"No changes were needed. No money has been spent.")
                        : TRW(L"The appearance is unchanged. No money has been spent."), 640);
        break;
    case RES_INSUFFICIENT: lstrcpynW(text, TRW(L"Not enough money."), 640); break;
    case RES_INVALID:
        lstrcpynW(text, TRW(L"No valid living family member is selected. No money has been spent."), 640);
        break;
    case RES_NO_SLOT:
        lstrcpynW(text, TRW(L"This family member already has full Likes slots. Running can not be added."), 640);
        break;
    case RES_DISLIKE_ONLY:
        lstrcpynW(text, TRW(L"This family member's Likes are full, so Running could not be added, but its Running "
                            L"dislike was removed. No money has been spent."), 640);
        break;
    case RES_RUNNING_DISLIKE_REMOVED:
        lstrcpynW(text, TRW(L"This family member already likes Running, but its Running dislike was removed. No money "
                            L"has been spent."), 640);
        break;
    case RES_BAD_RECORD:
        lstrcpynW(text, TRW(L"This family member's record does not look right, so nothing was changed. No money has "
                            L"been spent."), 640);
        break;
    default: return;                                     // Cancel: nothing to say
    }
    Box(owner, text, MB_OK | MB_ICONINFORMATION);
}

// VV's ConfirmVV2Upgrade: OK / Cancel.
static bool ConfirmBuy(HWND owner, int row) {
    wchar_t price[32], text[512];
    PutDollars(price, RowCost(row));
    const wchar_t *args[2] = { RowName(row), price };
    FormatW(text, 512, TRW(L"Do you want to buy %s for %s?\nPress OK to confirm, or Cancel."), args, 2);
    return Box(owner, text, MB_OKCANCEL | MB_ICONQUESTION) == IDOK;
}

// The owner's own "do this at your own risk" words (Story / Cheat Upgrades' StoryRisk): OK / Cancel, Cancel the default.
static bool AtOwnRisk(HWND owner, const wchar_t *risk) {
    wchar_t text[1536];
    const wchar_t *args[2] = { risk, TRW(L"Recommended to make a backup of the save. May cause issues with gameplay. "
                                         L"Continue at your own risk!") };
    FormatW(text, 1536, L"%s\n\n%s", args, 2);
    return Box(owner, text, MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2) == IDOK;
}

// The values the Family History's "Values changed" record shows: age in years, health, happiness, energy, Fed.
static void ReadValues(const unsigned char *v, int out[5]) {
    const unsigned s = UP_VILLAGER_STATE;
    out[0] = I32(v, UP_VILLAGER_AGE) / UP_UNITS_PER_YEAR;
    out[1] = I32(v, s + UP_STATE_HEALTH);
    out[2] = I32(v, s + UP_STATE_HAPPINESS);
    out[3] = I32(v, s + UP_STATE_ENERGY);
    out[4] = 100 - I32(v, s + UP_STATE_HUNGER);
}

static bool Grown(const unsigned char *v) {
    return I32(v, UP_VILLAGER_AGE) >= UP_GROWN_UP_UNITS || I32(v, UP_VILLAGER_CAREER) != -1
        || I32(v, UP_VILLAGER_STATE + UP_STATE_PREGNANT) != 0;
}

// The age a row gives (the rules, pure): Grant Youth 35 years younger but never under 5 (and never older: someone
// already 5 or younger is "already full of youth"); Set Age to 18 exactly 18. -1: no change is needed.
static int NewAge(int row, int ageUnits) {
    if (row == ROW_YOUTH) {
        if (ageUnits <= UP_YOUTH_FLOOR_UNITS) return -1;
        int younger = ageUnits - UP_YOUTH_UNITS;
        return younger < UP_YOUTH_FLOOR_UNITS ? UP_YOUTH_FLOOR_UNITS : younger;
    }
    return ageUnits == UP_AGE_18_UNITS ? -1 : UP_AGE_18_UNITS;
}

static int BuyAge(HWND owner, int slot, int row) {
    unsigned char *v = Villager(slot);
    const int age = I32(v, UP_VILLAGER_AGE);
    if (age < 0) return RES_BAD_RECORD;
    const int want = NewAge(row, age);
    if (want < 0) return RES_NO_CHANGE;
    if (Grown(v) && want < UP_GROWN_UP_UNITS
        && !AtOwnRisk(owner, TRW(L"They are a grown-up (18 or older, or with a career or a baby on the way). The game "
                                 L"never makes a grown-up young again, so a child with a career or a pregnancy is "
                                 L"something the game itself never has."))) return RES_CANCELLED;
    if (Balance() < (double)RowCost(row)) return RES_INSUFFICIENT;
    int before[5], after[5];
    ReadValues(v, before);
    Pay(RowCost(row));
    *P32(v, UP_VILLAGER_AGE) = want;
    ReadValues(v, after);
    if (HistValuesFn values = (HistValuesFn)Export(L"vf2history_b200.dll", "B200History_Values"))
        values(slot, LogLine(row == ROW_YOUTH ? L"Grant Youth (Upgrades)" : L"Set Age to 18 (Upgrades)"), before, after);
    return RES_SUCCESS;
}

static bool LikesValid(const int *list) {
    for (int i = 0; i < 3; ++i)
        if (list[i] != -1 && (list[i] < 0 || list[i] >= UP_LIKE_COUNT)) return false;
    return true;
}

// VV2's Grant Running for one villager: the Running dislike is always cleared (free when nothing else changes); the
// like goes in the first empty place (CLikeList::Add's own rule), and is paid for.
static int BuyRunning(int slot) {
    unsigned char *v = Villager(slot);
    int *likes = P32(v, UP_VILLAGER_LIKES), *dislikes = P32(v, UP_VILLAGER_DISLIKES);
    if (!LikesValid(likes) || !LikesValid(dislikes)) return RES_BAD_RECORD;
    int has = 0, freePlace = -1, disliked = 0;
    for (int i = 0; i < 3; ++i) {
        if (likes[i] == UP_RUNNING_LIKE) has = 1;
        if (likes[i] == -1 && freePlace < 0) freePlace = i;
        if (dislikes[i] == UP_RUNNING_LIKE) disliked = 1;
    }
    const bool add = !has && freePlace >= 0;
    if (add && Balance() < (double)UP_COST_RUNNING) return RES_INSUFFICIENT;
    for (int i = 0; i < 3; ++i)
        if (dislikes[i] == UP_RUNNING_LIKE) dislikes[i] = -1;
    if (add) {
        Pay(UP_COST_RUNNING);
        likes[freePlace] = UP_RUNNING_LIKE;
    }
    if (add || disliked) {
        wchar_t detail[256];
        detail[0] = 0;
        if (add) lstrcatW(detail, LogLine(L"Likes Running: no -> yes\nPaid: $40,000"));
        if (disliked) lstrcatW(detail, LogLine(add ? L"\nRunning dislike removed" : L"Running dislike removed\nPaid: $0"));
        if (HistCheatFn cheat = (HistCheatFn)Export(L"vf2history_b200.dll", "B200History_Cheat"))
            cheat(slot, LogLine(L"Grant Running (Upgrades)"), detail);
    }
    if (add) return RES_SUCCESS;
    if (has) return disliked ? RES_RUNNING_DISLIKE_REMOVED : RES_NO_CHANGE;
    return disliked ? RES_DISLIKE_ONLY : RES_NO_SLOT;
}

// One row bought (after the window closed): the question, then the row. The result is shown.
static int BuyRow(HWND owner, int slot, int row) {
    if (!Living(Villager(slot))) { ShowResult(owner, row, RES_INVALID); return RES_INVALID; }
    if (!ConfirmBuy(owner, row)) return RES_CANCELLED;
    if (!Living(Villager(slot))) { ShowResult(owner, row, RES_INVALID); return RES_INVALID; }
    int result = row == ROW_RUNNING ? BuyRunning(slot) : BuyAge(owner, slot, row);
    if (result == RES_SUCCESS) ++B200Upgrades_Status.bought;
    ShowResult(owner, row, result);
    return result;
}

// ---------------------------------------------------------------- Change Appearance: the choice
struct Look { int sex, head, body, presentation, tone; };   // presentation / tone -1: not available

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
    Look l = { I32(v, LOOKS_VILLAGER_GENDER), I32(v, LOOKS_VILLAGER_HEAD), I32(v, LOOKS_VILLAGER_BODY), -1, -1 };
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

// OK in the chooser: VV's ShowVV2AppearanceChooser. Nothing changed: "unchanged", nothing written or paid. A new
// head: the genetics warning first (Cancel: nothing written or paid). The price is paid only for a new head or body
// (the sex, the gender presentation and the skin tone are free, the owner 2026-12-04); not enough money: nothing is
// written. Only free changes: they are made with no message (as VV). The chooser closes whatever OK did.
static int CommitLook(HWND owner, int slot, const Look &want) {
    unsigned char *v = Villager(slot);
    if (!Living(v)) { ShowResult(owner, ROW_APPEARANCE, RES_INVALID); return RES_INVALID; }
    const Look was = Current(slot);
    const bool sex = want.sex != was.sex, head = want.head != was.head, body = want.body != was.body;
    const bool pres = want.presentation >= 0 && was.presentation >= 0 && want.presentation != was.presentation;
    const bool tone = want.tone > 0 && was.tone > 0 && want.tone != was.tone;
    if (!sex && !head && !body && !pres && !tone) {
        ShowResult(owner, ROW_APPEARANCE, RES_NO_CHANGE);
        return RES_NO_CHANGE;
    }
    if ((want.head < 0 || want.head >= UP_HEAD_COUNT) || !BodyValid(want.body) || (want.sex != 0 && want.sex != 1)) {
        ShowResult(owner, ROW_APPEARANCE, RES_BAD_RECORD);
        return RES_BAD_RECORD;
    }
    const bool paid = head || body;
    if (head && Box(owner, TRW(L"Warning: This will change the family member's head genetics."),
                    MB_OKCANCEL | MB_ICONWARNING) != IDOK) return RES_CANCELLED;
    if (paid && Balance() < (double)UP_COST_APPEARANCE) {
        ShowResult(owner, ROW_APPEARANCE, RES_INSUFFICIENT);
        return RES_INSUFFICIENT;
    }
    // Change sex and gender presentation through their own DLL (each writes its own record).
    if (sex) {
        SlotFn change = (SlotFn)Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex");
        if (!change || change(slot) != 1) { ShowResult(owner, ROW_APPEARANCE, RES_BAD_RECORD); return RES_BAD_RECORD; }
    }
    if (pres) {
        if (SlotIntFn set = (SlotIntFn)Export(L"vf2gender_b200.dll", "B200Gender_SetPresentation"))
            set(slot, want.presentation);
    }
    if (paid) {
        if (SlotFn announce = (SlotFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_PatcherChange")) announce(slot);
        const int oldHead = I32(v, LOOKS_VILLAGER_HEAD), oldBody = I32(v, LOOKS_VILLAGER_BODY);
        const int sexNow = I32(v, LOOKS_VILLAGER_GENDER);
        Pay(UP_COST_APPEARANCE);
        *P32(v, LOOKS_VILLAGER_HEAD) = want.head;
        *P32(v, LOOKS_VILLAGER_BODY) = want.body;
        SyncTree(slot, v, want.head, want.body);
        if (ReviveLookFn revive = (ReviveLookFn)Export(L"vf2revive_b200.dll", "B200Revive_HeirLookChanged"))
            revive(slot, oldHead, oldBody);
        if (LastLookFn last = (LastLookFn)Export(L"vf2lastnames_b200.dll", "B200LastNames_LookChanged"))
            last(v, oldHead, oldBody);
        if (HistLookFn changed = (HistLookFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChanged"))
            changed(slot, oldHead, oldBody, want.head, want.body, sexNow, sexNow, LogLine("Change Appearance ($5,000)"));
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

// The chooser's state: what is picked (nothing is written until OK) and what Undo goes back to.
struct Picker {
    int slot;
    Look start, now;
    void Begin(int s) { slot = s; start = now = Current(s); }
    void Head(int step) { now.head = StepHead(now.head, step); }
    void Body(int step) { now.body = StepBody(now.body, step, DrawnSex()); }
    void Undo() { now = start; }
    void ToggleSex() { now.sex = now.sex ? 0 : 1; }
    // Reset to original: Original Looks' look (sex, head, body), gender presentation off, the birth tone.
    bool Original() {
        OrigGetFn get = (OrigGetFn)Export(L"vf2origlook_b200.dll", "B200OrigLook_Get");
        int sex = 0, head = 0, body = 0;
        if (!get || get(slot, &sex, &head, &body) != 1) return false;
        if ((sex == 0 || sex == 1) && head >= 0 && head < UP_HEAD_COUNT && BodyValid(body)) {
            now.sex = sex;
            now.head = head;
            now.body = body;
        }
        if (now.presentation >= 0) now.presentation = 0;
        int birth = BirthTone(slot);
        if (now.tone > 0 && birth > 0) now.tone = birth;
        return true;
    }
    // The sex whose pictures show: the other one while gender presentation is on (Change Sex's own rule).
    int DrawnSex() const { return now.presentation == 1 ? 1 - now.sex : now.sex; }
};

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

// ---- the Upgrades window (VV's dialog 212)
enum { ID_UP_NAME = 1100 };
static const int kRows[] = { ROW_YOUTH, ROW_RUNNING, ROW_AGE18, ROW_APPEARANCE };

static INT_PTR CALLBACK UpgradesProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    if (msg == WM_INITDIALOG) {
        SetForegroundWindow(dlg);
        return TRUE;
    }
    if (msg == WM_COMMAND && HIWORD(wp) == BN_CLICKED) {
        int id = LOWORD(wp);
        if (id == IDCANCEL || id == ROW_STORE) { EndDialog(dlg, id); return TRUE; }
        for (int row : kRows)
            if (id == row) { EndDialog(dlg, id); return TRUE; }
    }
    if (msg == WM_CLOSE) { EndDialog(dlg, IDCANCEL); return TRUE; }
    return FALSE;
}

static int ShowUpgrades(HWND owner, int slot) {
    static Template t;
    wchar_t name[128], caption[256];
    NameW(Villager(slot), name, 128);
    const wchar_t *who = name;
    FormatW(caption, 256, TRW(L"Upgrades for %s"), &who, 1);
    t.Begin(caption, 310, 204);
    wchar_t price[4][32];
    for (int i = 0; i < 4; ++i) {
        int y = 10 + 32 * i;
        PutDollars(price[i], RowCost(kRows[i]));
        t.Item(STATIC, SS_LEFT, 40, y, 195, 10, -1, i == 0 ? TRW(L"Grant Youth (-35 years, min age 5)")
                                                    : i == 1 ? TRW(L"Grant Running")
                                                    : i == 2 ? TRW(L"Set Age to 18") : TRW(L"Change Appearance"));
        t.Item(STATIC, SS_LEFT, 40, y + 12, 150, 9, -1, price[i]);
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, kRows[i], TRW(L"Buy"));
    }
    t.Item(STATIC, SS_LEFT, 40, 138, 195, 10, -1, TRW(L"Upgrade Me! (the store)"));
    t.Item(STATIC, SS_LEFT, 40, 150, 195, 9, -1, TRW(L"The game's own upgrades for this family member"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, 139, 55, 18, ROW_STORE, TRW(L"Open"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 120, 170, 70, 14, IDCANCEL, TRW(L"Cancel"));
    t.Item(STATIC, SS_CENTER, 10, 190, 290, 9, -1, TRW(L"Press ESC to exit this menu."));
    return (int)DialogBoxIndirectParamW(gModule, t.Get(), owner, UpgradesProc, 0);
}

// ---- the Change Appearance chooser (VV's dialog 218, without what Virtual Families 2 does not have)
enum { ID_CA_BODY = 3101, ID_CA_HEAD = 3102, ID_CA_BODY_PREV = 3103, ID_CA_BODY_NEXT = 3104, ID_CA_HEAD_PREV = 3105,
       ID_CA_HEAD_NEXT = 3106, ID_CA_BODY_TEXT = 3110, ID_CA_HEAD_TEXT = 3111, ID_CA_UNDO = 3500, ID_CA_ORIGINAL = 3501,
       ID_CA_RANDOM_HEAD = 3502, ID_CA_RANDOM_BODY = 3503, ID_CA_RANDOM = 3505, ID_CA_SEX = 3506,
       ID_CA_PRESENTATION = 3507, ID_CA_TONE_LABEL = 3508, ID_CA_TONE = 3509, ID_CA_BIRTH_TONE = 3515 };
static const int kTones[] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15 };

struct Chooser {
    Picker pick;
    int ageUnits;
    ULONG_PTR gdiplus;
    Gdiplus::Bitmap *bodies, *young, *old, *holiday;
    int holidaySex, holidayBody;
};

static Gdiplus::Bitmap *LoadPicture(const wchar_t *relative) {
    wchar_t path[MAX_PATH];
    if (!GameFile(relative, path, MAX_PATH)) return 0;
    Gdiplus::Bitmap *b = Gdiplus::Bitmap::FromFile(path);
    if (b && b->GetLastStatus() != Gdiplus::Ok) { delete b; b = 0; }
    return b;
}

// One cell of a sheet (or a whole picture), as large as fits in the box and centered, on white.
static void DrawCell(HDC dc, const RECT &box, Gdiplus::Bitmap *sheet, int cols, int rows, int col, int row) {
    FillRect(dc, &box, (HBRUSH)GetStockObject(WHITE_BRUSH));
    if (!sheet || col < 0 || col >= cols || row < 0 || row >= rows) return;
    const int cw = (int)sheet->GetWidth() / cols, ch = (int)sheet->GetHeight() / rows;
    if (cw <= 0 || ch <= 0) return;
    const int bw = box.right - box.left, bh = box.bottom - box.top;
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
    FormatW(text, 128, c.ageUnits >= UP_OLD_HEAD_AGE ? TRW(L"Head %s (old: 45 or older)") : TRW(L"Head %s"), &a1, 1);
    SetDlgItemTextW(dlg, ID_CA_HEAD_TEXT, text);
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
    if (di->CtlID == ID_CA_HEAD) {
        // bigheads00 (young) / bigheads10 (old): 6 columns (0-2 male, 3-5 female, turned), one row per head.
        DrawCell(di->hDC, di->rcItem, c.ageUnits >= UP_OLD_HEAD_AGE ? c.old : c.young, 6, UP_HEAD_COUNT, sex ? 3 : 0,
                 c.pick.now.head);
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
        DrawCell(di->hDC, di->rcItem, c.holiday, 1, 1, 0, 0);
        return;
    }
    // highrez_bodies_final2.png: 2 columns (male, female), one row per body.
    DrawCell(di->hDC, di->rcItem, c.bodies, 2, UP_BODY_COUNT, sex, body);
}

static INT_PTR CALLBACK ChooserProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    Chooser *c = (Chooser *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        c = (Chooser *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)c);
        const bool genderHere = Export(L"vf2gender_b200.dll", "B200Gender_ChangeSex") != 0;
        EnableWindow(GetDlgItem(dlg, ID_CA_SEX), genderHere);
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
        ShowChoice(dlg, *c);
        SetForegroundWindow(dlg);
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
            return TRUE;
        }
        if (HIWORD(wp) != BN_CLICKED) break;
        switch (id) {
        case ID_CA_BODY_PREV: c->pick.Body(-1); break;
        case ID_CA_BODY_NEXT: c->pick.Body(1); break;
        case ID_CA_HEAD_PREV: c->pick.Head(-1); break;
        case ID_CA_HEAD_NEXT: c->pick.Head(1); break;
        case ID_CA_RANDOM_HEAD: c->pick.Head(1 + (int)(GetTickCount() % (UP_HEAD_COUNT - 1))); break;
        case ID_CA_RANDOM_BODY: c->pick.Body(1 + (int)(GetTickCount() % (UP_BODY_COUNT - 1))); break;
        case ID_CA_RANDOM:
            c->pick.Head(1 + (int)(GetTickCount() % (UP_HEAD_COUNT - 1)));
            c->pick.Body(1 + (int)((GetTickCount() / 7) % (UP_BODY_COUNT - 1)));
            break;
        case ID_CA_UNDO: c->pick.Undo(); break;
        case ID_CA_ORIGINAL:
            if (!c->pick.Original())
                Box(dlg, TRW(L"No original look is kept for this family member yet."), MB_OK | MB_ICONINFORMATION);
            break;
        case ID_CA_SEX: c->pick.ToggleSex(); break;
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
        case IDCANCEL: EndDialog(dlg, IDCANCEL); return TRUE;
        default: return FALSE;
        }
        ShowChoice(dlg, *c);
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, IDCANCEL); return TRUE;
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
    t.Begin(caption, 330, 290);
    t.Item(STATIC, SS_CENTER, 50, 8, 100, 9, ID_CA_BODY_TEXT, L"");
    t.Item(STATIC, SS_OWNERDRAW, 65, 20, 70, 118, ID_CA_BODY, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 45, 72, 16, 16, ID_CA_BODY_PREV, L"<");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 139, 72, 16, 16, ID_CA_BODY_NEXT, L">");
    t.Item(STATIC, SS_CENTER, 180, 8, 100, 9, ID_CA_HEAD_TEXT, L"");
    t.Item(STATIC, SS_OWNERDRAW, 195, 20, 70, 118, ID_CA_HEAD, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 175, 72, 16, 16, ID_CA_HEAD_PREV, L"<");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 269, 72, 16, 16, ID_CA_HEAD_NEXT, L">");
    t.Item(STATIC, SS_CENTER, 16, 142, 298, 9, -1,
           TRW(L"The head is shown young or old by age, as the game draws it (old from 45)."));
    t.Item(BUTTON, BS_GROUPBOX, 16, 156, 298, 28, -1, TRW(L"Randomize"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 26, 167, 80, 13, ID_CA_RANDOM_HEAD, TRW(L"Random head"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 114, 167, 80, 13, ID_CA_RANDOM_BODY, TRW(L"Random body"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 202, 167, 80, 13, ID_CA_RANDOM, TRW(L"Random"));
    t.Item(BUTTON, BS_AUTOCHECKBOX | WS_TABSTOP, 20, 190, 290, 10, ID_CA_PRESENTATION,
           TRW(L"Gender presentation: use the other sex's look"));
    t.Item(STATIC, SS_LEFT, 20, 207, 44, 9, ID_CA_TONE_LABEL, TRW(L"Skin tone:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 66, 205, 110, 160, ID_CA_TONE, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 182, 204, 100, 13, ID_CA_BIRTH_TONE, TRW(L"Reset to birth tone"));
    t.Item(STATIC, SS_CENTER, 16, 224, 298, 18, -1,
           TRW(L"OK pays $5,000 when the head or body changes. The sex, gender presentation and skin tone are free. "
               L"Cancel changes nothing."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 16, 248, 64, 16, ID_CA_UNDO, TRW(L"Undo changes"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 84, 248, 78, 16, ID_CA_ORIGINAL, TRW(L"Reset to original"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 166, 248, 64, 16, ID_CA_SEX, TRW(L"Change sex..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 196, 268, 54, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 260, 268, 54, 16, IDCANCEL, TRW(L"Cancel"));
    DialogBoxIndirectParamW(gModule, t.Get(), owner, ChooserProc, (LPARAM)&c);
    delete c.bodies; delete c.young; delete c.old; delete c.holiday;
    c.bodies = c.young = c.old = c.holiday = 0;
    if (gdi) Gdiplus::GdiplusShutdown(c.gdiplus);
}

// ---------------------------------------------------------------- the Upgrade Me! button
// 1: the game opens its own Upgrade Me! page (the store), as before; 0: the Details screen stays.
static int __cdecl OnUpgradeMe(unsigned char *villager) {
    const int slot = SlotOf(villager);
    if (slot < 0 || !Living(villager)) return 1;         // not a household member we know: the stock button
    ++B200Upgrades_Status.opened;
    LeaveFullscreen windowed;
    HWND owner = GetActiveWindow();
    const int row = ShowUpgrades(owner, slot);
    if (row == ROW_STORE) return 1;
    if (row == ROW_APPEARANCE) {
        ShowChooser(owner, slot);                        // VV opens the chooser at once: OK is the purchase
    } else if (row == ROW_YOUTH || row == ROW_RUNNING || row == ROW_AGE18) {
        BuyRow(owner, slot, row);
    }
    return 0;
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

static bool Install() {
    const unsigned site = gUpPin[UP_PIN_VS_HANDLE_MOUSE] + UP_SOUND_CALL;
    DWORD old = 0;
    if (!VirtualProtect((void *)site, 5, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(volatile unsigned *)(site + 1) = (unsigned)&UpgradeMeStub - (site + 5);
    DWORD ignored = 0;
    VirtualProtect((void *)site, 5, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)site, 5);
    return true;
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

// Called once by vf2outfits_b200.dll's startup (from the executable's loader), before the game loop starts.
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_Startup() {
    static bool started = false;
    if (started) return (int)B200Upgrades_Status.installed;
    started = true;
    if (!SettingOn()) return 0;
    B200Upgrades_Status.requested = 1;
    if (!Resolve() || !Install()) return 0;
    B200Upgrades_Status.installed = 1;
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
extern "C" __declspec(dllexport) int __cdecl B200Upgrades_TestNewAge(int row, int ageUnits) {
    return NewAge(row, ageUnits);
}
// The chooser, by its buttons: h / H next / previous head, b / B body, s change sex, p gender presentation,
// u Undo changes, o OK (the chooser stays open unless OK closes it), c Cancel. The result of the last OK, or -1.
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
        case 's': p.ToggleSex(); break;
        case 'p': if (p.now.presentation >= 0) p.now.presentation = 1 - p.now.presentation; break;
        case 'u': p.Undo(); break;
        case 'o': return CommitLook(0, slot, p.now);    // OK closes the chooser, whatever it did
        case 'c': return RES_CANCELLED;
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
