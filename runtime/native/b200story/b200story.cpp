// vf2story_b200.dll -- Story / Cheat Upgrades for the B200 Virtual Families 2 executable.
//
// The Virtual Families 1 Fun Patcher's Story / Cheat Upgrades page (native/vf1fun/story_page.inc, its PR #115 and the
// translated reasons of #118), itself the Virtual Villagers patcher's Story / Cheat Upgrades window ("anything Cheat
// Engine can set is supportable"; "do this at your own risk" before anything risky that does not crash or corrupt).
// Virtual Families 2 already has the story features as Special Upgrades rows, so this page does not copy them:
//   * Story: buttons for the rows Revive a Family Member, Pick an Event and Custom Events. The page closes with the
//     row's number and the executable buys that row exactly as the store does: the row's own price (free with Free and
//     Guaranteed Cheats; the price cheats and the Prices slider apply), then the row's own purchase, which gives the
//     money back when nothing happens. A button whose row is not listed (its setting off) is greyed out here too.
//   * Owned Upgrades... (owned_upgrades.inc): a tick box for every one-time upgrade the family can own.
//   * Set exact values: what is new. One family member's age (in years), health, happiness, energy and Fed, each any
//     value the game's own fields hold (StoryCheck). A blank box keeps the value. A value that would break the
//     family's records is refused with the reason; a risky one asks first, with the owner's VV words, Cancel the
//     default. Health 0 (the owner, 2026-12-03) asks Yes / No first, No the default: it is how the game marks
//     someone who has died, so the game may let them die or behave unpredictably. Yes hands 0 to the executable,
//     which writes it through the game's own CVillagerState::SetHealth (cause -1, "Unknown", the cause the game's own
//     health damage passes) and nothing more: the game does whatever it does with a health of 0 (its own old-age
//     death is SetHealth(0, OldAge)). Happiness and energy 0 (the owner, 2026-12-07: "allow us to set these values to 0
//     for both games") ask first too, OK / Cancel with Cancel the default: the game's own setters keep them at 1 or
//     more, so the executable writes a 0 into the field itself, and the game raises it again the next time it changes
//     it. Nothing the game does with them divides by them (every reader compares, subtracts from a constant or
//     multiplies; the audit is in docs/discoveries.md).
//   * Add children (age 2-13) (the owner's item #12, 2026-12-13): the Virtual Families 1 Fun Patcher's four buttons,
//     words and refusals (native/vf1fun/family_page.inc, family.inc SpawnChild and AdoptOutsideChild). Spawn child in
//     house: the couple's own child, made as a birth makes one (the parents' names, heads and bodies, so the look and
//     the skin tone are inherited), put straight into the Family Tree. Spawn outside child in house: a child from
//     outside with no parents, adopted as the game's own Little Visitor event's "Adopt" choice does (its two
//     achievements' progress too), without its popup. Free, as in Virtual Families 1; no event, e-mail or popup. The
//     checks are Virtual Families 1's, in its order, and the work is the game's own calls (story_game.inc); in a game
//     whose code is not the one it knows the area is grayed out. An optional name goes through Unicode Text's long names (a
//     short form and the family's Names file) when that DLL runs, else it is cut to the name field in whole characters.
//
// Two features came after the published executables and are done by this DLL alone (story_game.inc): Marriage Candidates
// (the store row Enable Same-Sex Marriage with three choices) and Add children.
//
// For the rest the executable holds every game call. This DLL has NO game address: the executable's Time Controls wrapper loads it
// in every executable with Cheat Upgrades built (the Cheat Upgrades setting picks that executable) and hands it a
// VF2StoryHost. The store's Special Upgrades row "Story / Cheat Upgrades" (free; listed only while this DLL runs) calls
// B200Story_Show.
//
// The fields are the cheats' own (work/patch_mobile_furniture_pack.py): age in age units at CVillager +0x6A54 (20 a
// year; Set Age to 18 writes 360 there the same way), and in the villager state (+0x6AF4) health +0x0C, energy +0x34,
// happiness +0x38 and hunger +0x40, written through the game's own setters (CVillagerState::SetHealth, SetEnergy,
// SetHappiness, SetHunger), which keep each of them from 1 to 100 (a happiness or energy of 0 is written into the field
// directly). Fed = 100 - hunger.

#define WIN32_LEAN_AND_MEAN
#ifndef B200STORY_TEST
#define ISOLATION_AWARE_ENABLED 1
#endif
#include <windows.h>
// Both scroll bars, always shown, on every Windows dialog made here (the owner, 2026-12-12): the Virtual
// Villagers patcher's header, byte for byte (data/scroll_both_native_source.json). Each dialog calls
// scroll_both_attach at WM_INITDIALOG.
#include "../shared/scroll_both.h"
#include "../b200unicode/b200unicode_text.h"   // the stored form of a typed name (ut::Encode, ut::Fit)
#include "../b200unicode/b200name_limit.h"     // kNameBoxBytes: the one name limit (Add children's Name box)
#include <stdio.h>
#include <string.h>
#include <wchar.h>

#pragma comment(lib, "user32.lib")

static HINSTANCE gModule;

// ---------------------------------------------------------------- the executable's side (VF2StoryHost)
// Must match the executable's generated struct (work/patch_mobile_furniture_pack.py, VF2StoryHost).
struct VF2StoryHost {
    int version;                                        // 1, or 2 with owned / setOwned
    int (__cdecl *people)(int *slots, int cap);         // the family members at home (living), their slots
    const char *(__cdecl *name)(int slot);              // a member's name as the save holds it
    int (__cdecl *value)(int slot, int field);          // STORY_FIELD_* below
    void (__cdecl *set)(int slot, int field, int value);    // STORY_FIELD_AGE_UNITS .. STORY_FIELD_HUNGER
    int (__cdecl *rowPrice)(int row);                   // a Story row's price now (STORY_ROW_*), -1 when not listed
    int (__cdecl *money)();                             // the family's money, whole dollars
    int (__cdecl *setting)(int which);                  // STORY_SETTING_*: 1 when on
    // version 2 (Owned Upgrades, owned_upgrades.inc): a one-time upgrade by its store item id
    int (__cdecl *owned)(int item);                     // 1 owned, 0 not, -1 not in this executable
    int (__cdecl *setOwned)(int item, int on);          // the store's own way, free; owned afterwards
};
static const VF2StoryHost *gHost;

enum { STORY_FIELD_AGE_UNITS, STORY_FIELD_HEALTH, STORY_FIELD_HAPPINESS, STORY_FIELD_ENERGY, STORY_FIELD_HUNGER,
       STORY_FIELD_CAREER, STORY_FIELD_PREGNANT };
enum { STORY_ROW_REVIVE, STORY_ROW_PICK_EVENT, STORY_ROW_CUSTOM_EVENTS, STORY_ROW_COUNT };
enum { STORY_SETTING_MORTALITY_CURVE, STORY_SETTING_FREE_CHEATS };
// Add children puts a child in the house (story_game.inc's SpawnChild; 0 when this game's code is not the one it knows).
// outside 0: the couple's own child, 1: an adopted child from outside; gender 0 male, 1 female; age in age units (20 a
// year); name: the stored form for the 24-byte name field, "" for the game's own name. Returns SPAWN_* below
// (SPAWN_DONE when the child is in the house).
typedef int (__cdecl *SpawnChildFn)(int outside, int gender, int ageUnits, const char *name);
static SpawnChildFn gSpawnChild;
static const int kNameField = 24;                       // the bio's 25-byte name field, its last byte the terminator
enum { SPAWN_DONE, SPAWN_NO_FAMILY, SPAWN_FULL_SIX, SPAWN_FULL_28, SPAWN_AGE, SPAWN_NO_PARENT, SPAWN_HOUSE_FULL };

// ---------------------------------------------------------------- Translations
// Every text this DLL shows is asked of the Translations DLL (vf2tr_b200.dll) by its English (TRW marks it; the
// translations template lists it: runtime/tools/gen_vf2_patch_strings.py). Without it, the English comes back.
typedef const wchar_t *(__cdecl *TrTextWFn)(const wchar_t *);
static const wchar_t *TrTextW(const wchar_t *english) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextWFn fn = module ? (TrTextWFn)GetProcAddress(module, "B200Tr_TextW") : 0;
    const wchar_t *shown = fn ? fn(english) : english;
    return shown ? shown : english;
}
#define TRW(text) TrTextW(text)
// The game draws the store row's own words: TRA marks a narrow text and its room (b200ball.cpp has the same).
typedef const char *(__cdecl *TrTextAFn)(const char *, int);
static const char *TrTextA(const char *english, int room) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextAFn fn = module ? (TrTextAFn)GetProcAddress(module, "B200Tr_TextA") : 0;
    const char *shown = fn ? fn(english, room) : english;
    return shown ? shown : english;
}
#define TRA(text, room) TrTextA(text, room)

// "%s" takes the next of `args`, "%%" is a percent sign; the result is cut to cap - 1 characters (Time Controls'
// FormatW, for any number of places: no C runtime formatting of a translated text).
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

// "1,234,567"; with `dollar` "$1,234,567".
static void PutNumber(wchar_t *out, long long v, bool dollar) {
    wchar_t digits[24];
    int n = 0;
    bool negative = v < 0;
    unsigned long long u = negative ? (unsigned long long)(-v) : (unsigned long long)v;
    do { digits[n++] = (wchar_t)(L'0' + u % 10); u /= 10; } while (u);
    if (negative) *out++ = L'-';
    if (dollar) *out++ = L'$';
    while (n) {
        *out++ = digits[--n];
        if (n && n % 3 == 0) *out++ = L',';
    }
    *out = 0;
}

// ---------------------------------------------------------------- dialogs
// Built in memory (no resource script), like the Virtual Families 1 patcher's; the template counts its own controls.
class Template {
    __declspec(align(4)) WORD buf[8192];
    int n;
    void Str(const wchar_t *s) { do buf[n++] = *s; while (*s++); }
public:
    DLGTEMPLATE *Begin(const wchar_t *title, int w, int h) {
        n = 0;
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
        if (n % 2) buf[n++] = 0;     // DLGITEMTEMPLATE is DWORD aligned (n counts WORDs)
        DLGITEMTEMPLATE *it = (DLGITEMTEMPLATE *)(buf + n);
        it->style = style | WS_CHILD | WS_VISIBLE;
        it->dwExtendedStyle = 0;
        it->x = (short)x; it->y = (short)y; it->cx = (short)w; it->cy = (short)h;
        it->id = (WORD)id;
        n += sizeof(DLGITEMTEMPLATE) / 2;
        buf[n++] = 0xFFFF; buf[n++] = cls;
        Str(text);
        buf[n++] = 0;                // no creation data
    }
    DLGTEMPLATE *Get() { return (DLGTEMPLATE *)buf; }
};
enum { BUTTON = 0x80, EDIT = 0x81, STATIC = 0x82, LISTBOX = 0x83 };

// While a window of this DLL is open the game leaves fullscreen, so the window cannot end up hidden behind it; the
// exact fullscreen mode is restored afterwards (Time Controls' own class). Uses the game's own SDL2.dll.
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

static void Message(HWND owner, const wchar_t *text) {
    MessageBoxW(owner, text, TRW(L"Virtual Families 2 Fun Patcher"), MB_OK | MB_ICONINFORMATION);
}
static bool Confirm(HWND owner, const wchar_t *text) {
    return MessageBoxW(owner, text, TRW(L"Virtual Families 2 Fun Patcher"), MB_YESNO | MB_ICONQUESTION) == IDYES;
}

enum { ID_ST_REVIVE = 800, ID_ST_PICK, ID_ST_CUSTOM, ID_ST_LIST, ID_ST_AGE, ID_ST_HEALTH, ID_ST_HAPPY, ID_ST_ENERGY,
       ID_ST_FED, ID_ST_SET, ID_ST_NOTE, ID_ST_ZERO };

// The Family History DLL (vf2history_b200.dll), when it is loaded: its "Values changed" record of Set exact values.
// (Owned Upgrades is logged by the executable's VF2StorySetOwned, one "Cheat" record per upgrade: never here too.)
static FARPROC StoryHistory(const char *name) {
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    return history ? GetProcAddress(history, name) : 0;
}
typedef void (__cdecl *HistoryValuesFn)(int slot, const wchar_t *how, const int oldv[5], const int newv[5]);

#include "owned_upgrades.inc"   // the Owned Upgrades... window (its button is ID_ST_OWNED)

// The Story buttons and the Special Upgrades row each one buys (STORY_ROW_*).
// `item`: the row's English name in the Family History log.
#define LOG_TEXT(english) english             // a text only the log says (English), never shown
static const struct { int id; int row; const char *item; } kStoryLinks[] = {
    { ID_ST_REVIVE, STORY_ROW_REVIVE, LOG_TEXT("Revive a Family Member") },
    { ID_ST_PICK, STORY_ROW_PICK_EVENT, LOG_TEXT("Pick an Event") },
    { ID_ST_CUSTOM, STORY_ROW_CUSTOM_EVENTS, LOG_TEXT("Custom Events") },
};
// A purchase that did not happen, in the Family History log (vf2history_b200.dll's "Purchase refused" record: the
// owner's rule, everything is logged; the VV-to-VF porting audit, 2026-12-10).
typedef void (__cdecl *HistoryPurchaseFn)(int what, const char *item, const char *event, int eventKind,
                                          const char *detail, int price, int givenBack, const char *how);

#include "story_game.inc"        // Marriage Candidates and Add children's SpawnChild

// ---------------------------------------------------------------- the values and their ranges
enum { SF_AGE, SF_HEALTH, SF_HAPPY, SF_ENERGY, SF_FED, SF_COUNT };
enum { STORY_OK, STORY_RISK, STORY_REFUSE };
static const int kGrownUpUnits = 18 * 20;           // 18 years: the game's grown-up age (mating, a mother's care)
// The game's own old age (docs/game-mechanics/spec.md, section 4): from 55 + N (N = the food groups counted, at most
// 5) each birthday takes 10% more, 100% at 65 + N, so nobody lives past 70.
static const int kStockOldestYears = 70;
// Older Villager Mortality Curve: each birthday from 150 on takes 94 in 100 or more (93.59% at 150, emulated), so
// they are likely to die at their next birthday.
static const int kCurveLikelyYears = 150;
// The Oldest Villager record (record 0xA8's top 16 bits: 0xFFFF age units) holds at most 3,276 years.
static const int kOldestRecordYears = 0xFFFF / 20;
// The widest age the age field holds: years x 20 and the catch-up's ticks (at most 144 at a time) stay under 2^31.
static const long long kMaxAgeYears = 100000000;
static const struct { long long low, high; } kStoryRange[SF_COUNT] = {
    { 0, kMaxAgeYears },   // age, years
    { 0, 100 },            // health: 0 is how the game marks someone who has died (SetHealth stores the cause): asks
    { 0, 100 },            // happiness: SetHappiness keeps it from 1 to 100; 0 (written directly) asks first
    { 0, 100 },            // energy: SetEnergy keeps it from 1 to 100; 0 (written directly) asks first
    { 0, 99 },             // Fed: hunger 1-100 (SetHunger's minimum is 1)
};

// What StoryCheck knows of the family member.
struct StoryWho {
    int ageUnits;          // their age now
    bool career;           // a career (CareerType is not 0): the game's own grown-up test (GetMatriarch, GetPatriarch)
    bool pregnant;         // the state's +0x24 is not 0
    bool mortalityCurve;   // Older Villager Mortality Curve is on (old age past 70 is possible)
};

// Whether `value` may be written to `field` for `who`: STORY_OK, STORY_RISK (ask first; *why says the risk) or
// STORY_REFUSE (*why says why), the reason already translated. Pure: tests/test_b200_story.py runs it.
static int StoryCheck(int field, long long value, const StoryWho &who, const wchar_t **why) {
    *why = 0;
    if (field < 0 || field >= SF_COUNT) return STORY_REFUSE;
    if (value < kStoryRange[field].low || value > kStoryRange[field].high) {
        // translated here, where the reason is made (TRW is the translation call itself)
        switch (field) {
        case SF_AGE: *why = TRW(L"Age is a number of years from 0 to 100,000,000."); break;
        case SF_HEALTH:
            *why = TRW(L"Health is a number from 0 to 100.");
            break;
        case SF_HAPPY: *why = TRW(L"Happiness is a number from 0 to 100."); break;
        case SF_ENERGY: *why = TRW(L"Energy is a number from 0 to 100."); break;
        default: *why = TRW(L"Fed is a number from 0 (starving) to 99 (the game's fullest)."); break;
        }
        return STORY_REFUSE;
    }
    if (field == SF_HEALTH && value == 0) {
        *why = TRW(L"A health of 0 is how the game marks someone who has died. Setting it may make this family "
                   L"member die, or the game may behave unpredictably. Set health to 0 anyway?");
        return STORY_RISK;
    }
    if (field == SF_HAPPY && value == 0) {
        *why = TRW(L"The game itself keeps happiness at 1 or more; 0 is allowed, and the game raises it again the next "
                   L"time it changes it.");
        return STORY_RISK;
    }
    if (field == SF_ENERGY && value == 0) {
        *why = TRW(L"The game itself keeps energy at 1 or more; 0 is allowed, and the game raises it again the next time "
                   L"it changes it.");
        return STORY_RISK;
    }
    if (field != SF_AGE) return STORY_OK;
    long long units = value * 20;
    bool grown = who.ageUnits >= kGrownUpUnits || who.career || who.pregnant;
    if (grown && units < kGrownUpUnits) {
        *why = TRW(L"They are a grown-up (18 or older, or with a career or a baby on the way). The game never makes a "
                   L"grown-up young again, so a child with a career or a pregnancy is something the game itself "
                   L"never has.");
        return STORY_RISK;
    }
    if (!grown && units > kGrownUpUnits) {
        *why = TRW(L"They are a child. The game's own step at 19 (leaving for college when there is no career) happens "
                   L"when a child turns 19, so a child made older than 18 may skip it and stay at home as a grown-up "
                   L"with no career. (Set Age to 18 on the Details screen makes them exactly 18.)");
        return STORY_RISK;
    }
    if (value > kOldestRecordYears) {
        *why = TRW(L"Older than 3,276 years: the Oldest Villager record holds no more than 3,276 years, and old age is "
                   L"likely to take them at their next birthday.");
        return STORY_RISK;
    }
    if (value > kCurveLikelyYears && who.mortalityCurve) {
        *why = TRW(L"Older than 150 years: with Older Villager Mortality Curve, old age takes 94 in 100 or more at "
                   L"each birthday from 150 on, so they are likely to die at their next birthday.");
        return STORY_RISK;
    }
    if (value > kStockOldestYears && !who.mortalityCurve) {
        *why = TRW(L"Older than 70 years: the game's own old age lets nobody live past 70, so they are likely to die "
                   L"at their next birthday (Older Villager Mortality Curve lets them live longer).");
        return STORY_RISK;
    }
    return STORY_OK;
}

// A number typed in a box: -1 when blank (keep the value), -2 when not a whole number, else the number (at most
// one more than the widest range, so a long number is still refused as out of range).
static long long StoryNumber(const wchar_t *text) {
    while (*text == L' ') ++text;
    if (!*text) return -1;
    long long n = 0;
    for (const wchar_t *p = text; *p; ++p) {
        if (*p == L' ') { while (*p == L' ') ++p; if (*p) return -2; break; }
        if (*p == L',') continue;   // 1,000 as the page writes it
        if (*p < L'0' || *p > L'9') return -2;
        n = n * 10 + (*p - L'0');
        if (n > kMaxAgeYears + 1) n = kMaxAgeYears + 1;
    }
    return n;
}

// The owner's own "do this at your own risk" words (VV, 2026-10-06): the risk, then the advice; OK / Cancel with
// Cancel the default. True when the player chose OK.
static bool StoryRisk(HWND owner, const wchar_t *risk) {
    wchar_t text[2048];
    const wchar_t *args[2] = { risk, TRW(L"Recommended to make a backup of the save. May cause issues with gameplay. "
                                         L"Continue at your own risk!") };
    FormatW(text, 2048, L"%s\n\n%s", args, 2);
    return MessageBoxW(owner, text, TRW(L"Story / Cheat Upgrades: do at your own risk"),
                       MB_OKCANCEL | MB_ICONWARNING | MB_DEFBUTTON2) == IDOK;
}

// Health 0's own question (the owner, 2026-12-03): StoryCheck's words as they are, Yes / No with No the default.
// True when the player chose Yes.
static bool StoryHealthZero(HWND owner, const wchar_t *warning) {
    return MessageBoxW(owner, warning, TRW(L"Story / Cheat Upgrades: do at your own risk"),
                       MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES;
}

// ---------------------------------------------------------------- the page
static const int kStoryBoxes[SF_COUNT] = { ID_ST_AGE, ID_ST_HEALTH, ID_ST_HAPPY, ID_ST_ENERGY, ID_ST_FED };

static int StoryValue(int slot, int field) {
    switch (field) {
    case SF_AGE: return gHost->value(slot, STORY_FIELD_AGE_UNITS) / 20;
    case SF_HEALTH: return gHost->value(slot, STORY_FIELD_HEALTH);
    case SF_HAPPY: return gHost->value(slot, STORY_FIELD_HAPPINESS);
    case SF_ENERGY: return gHost->value(slot, STORY_FIELD_ENERGY);
    case SF_FED: return 100 - gHost->value(slot, STORY_FIELD_HUNGER);
    }
    return 0;
}

static StoryWho StoryWhoOf(int slot) {
    StoryWho w;
    w.ageUnits = gHost->value(slot, STORY_FIELD_AGE_UNITS);
    w.career = gHost->value(slot, STORY_FIELD_CAREER) != 0;
    w.pregnant = gHost->value(slot, STORY_FIELD_PREGNANT) != 0;
    w.mortalityCurve = gHost->setting(STORY_SETTING_MORTALITY_CURVE) == 1;
    return w;
}

// A member's name, as the save holds it (UTF-8 with the Unicode settings, else Windows-1252): Custom Events' reader.
static const wchar_t *PersonName(int slot, wchar_t *out, int cap) {
    out[0] = 0;
    const char *name = gHost ? gHost->name(slot) : 0;
    if (!name) return out;
    char copy[32];
    int n = 0;
    while (n < 31 && name[n]) { copy[n] = name[n]; ++n; }
    copy[n] = 0;
    int w = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, copy, n, out, cap - 1);
    if (w <= 0) w = MultiByteToWideChar(1252, 0, copy, n, out, cap - 1);
    out[w > 0 ? w : 0] = 0;
    return out;
}

// Whether `slot` is still a family member at home.
static bool StoryPresent(int slot) {
    int slots[30];
    int n = gHost->people(slots, 30);
    for (int k = 0; k < n && k < 30; ++k)
        if (slots[k] == slot) return true;
    return false;
}

static int StorySelected(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_ST_LIST);
    int sel = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int who = sel < 0 ? -1 : (int)SendMessageW(list, LB_GETITEMDATA, sel, 0);
    return who >= 0 && StoryPresent(who) ? who : -1;
}

static void FillStoryList(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_ST_LIST);
    int keep = StorySelected(dlg);
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    int slots[30];
    int n = gHost->people(slots, 30);
    for (int k = 0; k < n && k < 30; ++k) {
        int i = slots[k];
        wchar_t name[64], numbers[SF_COUNT][24], line[400];
        PersonName(i, name, 64);
        for (int f = 0; f < SF_COUNT; ++f) PutNumber(numbers[f], StoryValue(i, f), false);
        const wchar_t *args[1 + SF_COUNT] = { name, numbers[SF_AGE], numbers[SF_HEALTH], numbers[SF_HAPPY],
                                              numbers[SF_ENERGY], numbers[SF_FED] };
        FormatW(line, 400, TRW(L"%s\tAge %s  Health %s  Happy %s  Energy %s  Fed %s"), args, 1 + SF_COUNT);
        int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
        SendMessageW(list, LB_SETITEMDATA, row, i);
        if (i == keep) SendMessageW(list, LB_SETCURSEL, row, 0);
    }
}

static void ShowStoryValues(HWND dlg) {
    int who = StorySelected(dlg);
    for (int f = 0; f < SF_COUNT; ++f) {
        if (who < 0) SetDlgItemTextW(dlg, kStoryBoxes[f], L"");
        else SetDlgItemInt(dlg, kStoryBoxes[f], StoryValue(who, f), FALSE);
        EnableWindow(GetDlgItem(dlg, kStoryBoxes[f]), who >= 0);
    }
    EnableWindow(GetDlgItem(dlg, ID_ST_SET), who >= 0);
}

// Set these values: every box is checked first; nothing is written when one is refused or a risk is cancelled. What
// changed is logged ("Values changed": age, health, happiness, energy and Fed before and after, as the list shows them).
static void SetStoryValues(HWND dlg) {
    int who = StorySelected(dlg);
    if (who < 0) { Message(dlg, TRW(L"Pick a family member first.")); return; }
    StoryWho w = StoryWhoOf(who);
    long long value[SF_COUNT];
    bool any = false;
    for (int f = 0; f < SF_COUNT; ++f) {
        wchar_t text[32];
        GetDlgItemTextW(dlg, kStoryBoxes[f], text, 32);
        value[f] = StoryNumber(text);
        if (value[f] == -1) continue;            // blank: kept
        if (value[f] == StoryValue(who, f)) { value[f] = -1; continue; }   // unchanged: nothing to ask about
        const wchar_t *why;
        // not a whole number: refused with the box's range (-1 is outside every range)
        int verdict = StoryCheck(f, value[f] == -2 ? -1 : value[f], w, &why);
        if (verdict == STORY_REFUSE) { Message(dlg, why); return; }
        if (verdict == STORY_RISK && !(f == SF_HEALTH ? StoryHealthZero(dlg, why) : StoryRisk(dlg, why))) return;
        any = true;
    }
    if (!any) { Message(dlg, TRW(L"Nothing to change: every box holds the value they already have.")); return; }
    wchar_t name[64], ask[400];
    const wchar_t *args[1] = { PersonName(who, name, 64) };
    FormatW(ask, 400, TRW(L"Set these values for %s?"), args, 1);
    if (!Confirm(dlg, ask)) return;
    if (!StoryPresent(who)) return;              // gone while the question was open
    int before[SF_COUNT], after[SF_COUNT];
    for (int f = 0; f < SF_COUNT; ++f) before[f] = StoryValue(who, f);
    if (value[SF_AGE] >= 0) gHost->set(who, STORY_FIELD_AGE_UNITS, (int)(value[SF_AGE] * 20));
    if (value[SF_HAPPY] >= 0) gHost->set(who, STORY_FIELD_HAPPINESS, (int)value[SF_HAPPY]);
    if (value[SF_ENERGY] >= 0) gHost->set(who, STORY_FIELD_ENERGY, (int)value[SF_ENERGY]);
    if (value[SF_FED] >= 0) gHost->set(who, STORY_FIELD_HUNGER, 100 - (int)value[SF_FED]);
    // Health last: the host never writes to someone at health 0, so a 0 written first would drop the other values.
    if (value[SF_HEALTH] >= 0) gHost->set(who, STORY_FIELD_HEALTH, (int)value[SF_HEALTH]);
    for (int f = 0; f < SF_COUNT; ++f) after[f] = StoryValue(who, f);   // what the game kept (its own clamps)
    if (HistoryValuesFn HistoryLogValues = (HistoryValuesFn)StoryHistory("B200History_Values"))
        HistoryLogValues(who, L"Set exact values", before, after);   // SF_AGE .. SF_FED: the export's order
    FillStoryList(dlg);
    ShowStoryValues(dlg);
}

// Change sex, Gender presentation and Reset to original (the Looks area).
#include "story_looks.inc"

// ---------------------------------------------------------------- Add children (age 2-13)
// The Virtual Families 1 Fun Patcher's Family page area, its words and its refusals (family.inc, FamilyFullText).
enum { ID_ST_CHILDNAME = 820, ID_ST_CHILDAGE, ID_ST_CHILD_BOY, ID_ST_CHILD_GIRL, ID_ST_ADOPT_BOY, ID_ST_ADOPT_GIRL };
static const int kChildIds[] = { ID_ST_CHILDNAME, ID_ST_CHILDAGE, ID_ST_CHILD_BOY, ID_ST_CHILD_GIRL, ID_ST_ADOPT_BOY,
                                 ID_ST_ADOPT_GIRL };

static bool ChildrenAvailable() { return gHost && gSpawnChild; }

// Why the child was not put in the house (0 when it did).
static const wchar_t *SpawnRefusal(int reason) {
    switch (reason) {
    case SPAWN_DONE: return 0;
    case SPAWN_NO_FAMILY: return TRW(L"There is no family yet.");
    case SPAWN_FULL_SIX: return TRW(L"This family already has six children.");
    case SPAWN_FULL_28: return TRW(L"This family has no room for another child (28 at most).");
    case SPAWN_AGE: return TRW(L"Enter an age from 2 to 13.");
    case SPAWN_NO_PARENT: return TRW(L"A child needs at least one parent in the house.");
    default: return TRW(L"The house is full.");
    }
}
// The same refusal in English, for the Family History log (Virtual Families 1 logs its refusals too: the owner's rule,
// everything is logged, 2026-12-13).
static const char *SpawnRefusalLog(int reason) {
    switch (reason) {
    case SPAWN_DONE: return 0;
    case SPAWN_NO_FAMILY: return LOG_TEXT("There is no family yet.");
    case SPAWN_FULL_SIX: return LOG_TEXT("This family already has six children.");
    case SPAWN_FULL_28: return LOG_TEXT("This family has no room for another child (28 at most).");
    case SPAWN_AGE: return LOG_TEXT("Enter an age from 2 to 13.");
    case SPAWN_NO_PARENT: return LOG_TEXT("A child needs at least one parent in the house.");
    default: return LOG_TEXT("The house is full.");
    }
}
// Each button's English name in the Family History log (its label as the page shows it untranslated).
static const char *SpawnButtonLog(int id) {
    switch (id) {
    case ID_ST_CHILD_BOY: return LOG_TEXT("Spawn child in house (male)");
    case ID_ST_CHILD_GIRL: return LOG_TEXT("Spawn child in house (female)");
    case ID_ST_ADOPT_BOY: return LOG_TEXT("Spawn outside child in house (male)");
    default: return LOG_TEXT("Spawn outside child in house (female)");
    }
}

// A refused spawn in the Family History log (vf2history_b200.dll's "Purchase refused" record, B200History_Purchase
// kind 1, as a Story row the family cannot pay for): the button, the age box as typed ("Age typed: 5", "(blank)" for
// an empty box; anything but printable ASCII written as "?"), free so nothing charged, and the refusal in English. With
// no family loaded the log has no file to write to, so "There is no family yet." is said but not logged.
static void LogSpawnRefusal(int id, const wchar_t *age, int reason) {
    const char *why = SpawnRefusalLog(reason);
    HistoryPurchaseFn logged = why ? (HistoryPurchaseFn)StoryHistory("B200History_Purchase") : 0;
    if (!logged) return;
    char detail[40] = LOG_TEXT("Age typed: ");
    int n = (int)strlen(detail);
    const int start = n;
    for (const wchar_t *s = age; s && *s && n < (int)sizeof(detail) - 1; ++s)
        detail[n++] = *s >= 0x20 && *s < 0x7F ? (char)*s : '?';
    while (n > start && detail[n - 1] == ' ') --n;
    detail[n] = 0;
    if (n == start) strcpy_s(detail + start, sizeof(detail) - start, LOG_TEXT("(blank)"));
    logged(1, SpawnButtonLog(id), 0, -1, detail, 0, 0, why);
}

typedef int (__cdecl *StoreNameFn)(const char *stored, int n, int room, char *out);

// A typed name into the 24-byte name field (out: 25 bytes, nul-terminated): the name cut to the one limit
// (kNameBoxBytes as stored), then its short form and the family's Names file when Unicode Text runs (its
// B200Unicode_StoreName, as its own name boxes record a long name), else what fits the field in whole characters
// (Virtual Families 1's StoreTypedName). Returns the length; 0 for a blank name (the game's own name is kept).
static int ChildName(const wchar_t *typed, char *out) {
    out[0] = 0;
    static unsigned cps[kNameBoxBytes + 2];
    static unsigned char whole[4 * kNameBoxBytes + 8], fitted[kNameBoxBytes + 8];
    unsigned count = 0;
    for (const wchar_t *s = typed; s && *s && count < kNameBoxBytes; ++s) {
        unsigned cp = (unsigned)*s;
        if (cp >= 0xD800 && cp < 0xDC00 && s[1] >= 0xDC00 && s[1] < 0xE000) {
            cp = 0x10000 + ((cp - 0xD800) << 10) + ((unsigned)s[1] - 0xDC00);
            ++s;
        }
        if (cp < 0x20) continue;                    // no control character in a name
        cps[count++] = cp;
    }
    while (count && cps[count - 1] == L' ') --count;
    unsigned first = 0;
    while (first < count && cps[first] == L' ') ++first;
    if (first == count) return 0;
    int n = ut::Encode(cps + first, count - first, whole, sizeof whole);
    if (n <= 0) return 0;
    unsigned k = ut::Fit(whole, (unsigned)n, kNameBoxBytes, fitted, cps, kNameBoxBytes + 2);
    if (!k) return 0;
    static const wchar_t *const unicode[2] = { L"vf2unicode_b200.dll", L"vf2unicodefont_b200.dll" };
    for (int u = 0; u < 2; ++u) {
        HMODULE module = GetModuleHandleW(unicode[u]);
        StoreNameFn store = module ? (StoreNameFn)(void *)GetProcAddress(module, "B200Unicode_StoreName") : 0;
        int got = store ? store((const char *)fitted, (int)k, kNameField, out) : 0;
        if (got > 0 && got <= kNameField) return got;
    }
    unsigned cut = ut::Fit(fitted, k, kNameField, (unsigned char *)out, cps, kNameBoxBytes + 2);
    out[cut] = 0;
    return (int)cut;
}

// One of the four buttons: SpawnChild checks and puts the child in the house; a refusal is said and logged, nothing
// else (as in Virtual Families 1: a child put in the house shows in the list, with no message; SpawnChild has its
// "Arrived" record written). The age box as Virtual Families 1 reads it: blank or not a number is 0, refused with the 2-13 range.
static int SpawnFromPage(HWND dlg, int id, const wchar_t *age, const wchar_t *typed) {
    if (!ChildrenAvailable()) return -1;
    const int outside = id == ID_ST_ADOPT_BOY || id == ID_ST_ADOPT_GIRL ? 1 : 0;
    const int gender = id == ID_ST_CHILD_GIRL || id == ID_ST_ADOPT_GIRL ? 1 : 0;
    long long years = 0;
    for (const wchar_t *s = age; s && *s >= L'0' && *s <= L'9' && years < 1000; ++s) years = years * 10 + (*s - L'0');
    char name[kNameField + 1];
    ChildName(typed, name);
    int reason = gSpawnChild(outside, gender, (int)years * 20, name);
    LogSpawnRefusal(id, age, reason);        // logged first: the record does not wait for the box to be closed
    if (const wchar_t *why = SpawnRefusal(reason)) Message(dlg, why);
    return reason;
}

// A Story button's label: its row's price now ("(free)" with Free and Guaranteed Cheats or a price of 0).
static void LabelStoryButton(HWND dlg, int id, int price) {
    wchar_t label[200], cost[32];
    if (price <= 0) {
        SetDlgItemTextW(dlg, id, id == ID_ST_REVIVE ? TRW(L"Revive a Family Member (free)...")
                               : id == ID_ST_PICK ? TRW(L"Pick an Event (free)...")
                               : TRW(L"Custom Events (free)..."));
        return;
    }
    const wchar_t *format = id == ID_ST_REVIVE ? TRW(L"Revive a Family Member (%s)...")
                          : id == ID_ST_PICK ? TRW(L"Pick an Event (%s)...")
                          : TRW(L"Custom Events (%s)...");
    PutNumber(cost, price, true);
    const wchar_t *args[1] = { cost };
    FormatW(label, 200, format, args, 1);
    SetDlgItemTextW(dlg, id, label);
}

static INT_PTR CALLBACK StoryProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        for (const auto &link : kStoryLinks) {
            int price = gHost->rowPrice(link.row);
            if (price >= 0) LabelStoryButton(dlg, link.id, price);
            EnableWindow(GetDlgItem(dlg, link.id), price >= 0);   // its row is not listed: greyed out here too
        }
        int stop = 90;
        SendMessageW(GetDlgItem(dlg, ID_ST_LIST), LB_SETTABSTOPS, 1, (LPARAM)&stop);
        EnableWindow(GetDlgItem(dlg, ID_ST_OWNED), OwnedAvailable());
        SetDlgItemTextW(dlg, ID_ST_CHILDAGE, L"5");
        SendDlgItemMessageW(dlg, ID_ST_CHILDNAME, EM_LIMITTEXT, kNameBoxBytes, 0);
        for (int child : kChildIds) EnableWindow(GetDlgItem(dlg, child), ChildrenAvailable());   // a game not known
        FillStoryList(dlg);
        ShowStoryValues(dlg);
        ShowLooks(dlg);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_ST_LIST && HIWORD(wp) == LBN_SELCHANGE) { ShowStoryValues(dlg); ShowLooks(dlg); return TRUE; }
        if (HIWORD(wp) != BN_CLICKED) return TRUE;
        for (const auto &link : kStoryLinks) {
            if (link.id != id) continue;
            int price = gHost->rowPrice(link.row);
            if (price < 0) return TRUE;
            if (price > gHost->money()) {
                // the area 1 spec (2026-12-11), VV's "Not enough tech points" box with money: checked before the row's
                // own window opens, in a box of its own title, and logged as Purchase refused
                wchar_t cost[32], has[32], text[400];
                PutNumber(cost, price, true);
                PutNumber(has, gHost->money(), true);
                const wchar_t *args[2] = { cost, has };
                FormatW(text, 400, TRW(L"This costs %s, and your family has %s."), args, 2);
                MessageBoxW(dlg, text, TRW(L"Not enough money"), MB_OK | MB_ICONINFORMATION);
                if (HistoryPurchaseFn logged = (HistoryPurchaseFn)StoryHistory("B200History_Purchase")) {
                    char how[120];
                    _snprintf_s(how, sizeof(how), _TRUNCATE, LOG_TEXT("The family had $%d, not enough money."),
                                gHost->money());
                    logged(1, link.item, 0, -1, 0, price, 0, how);
                }
                return TRUE;
            }
            EndDialog(dlg, 1 + link.row);        // the executable buys the row as the store does
            return TRUE;
        }
        if (LooksCommand(dlg, id)) return TRUE;
        if (id == ID_ST_CHILD_BOY || id == ID_ST_CHILD_GIRL || id == ID_ST_ADOPT_BOY || id == ID_ST_ADOPT_GIRL) {
            static wchar_t typed[kNameBoxBytes + 1];
            wchar_t age[8];
            GetDlgItemTextW(dlg, ID_ST_CHILDNAME, typed, kNameBoxBytes + 1);
            GetDlgItemTextW(dlg, ID_ST_CHILDAGE, age, 8);
            SpawnFromPage(dlg, id, age, typed);
            FillStoryList(dlg);
            ShowStoryValues(dlg);
            ShowLooks(dlg);
        } else if (id == ID_ST_SET) SetStoryValues(dlg);
        else if (id == ID_ST_OWNED) ShowOwnedUpgrades(dlg);
        else if (id == IDOK || id == IDCANCEL) EndDialog(dlg, 0);
        return TRUE;
    }
    case WM_CLOSE:
        EndDialog(dlg, 0);
        return TRUE;
    }
    return FALSE;
}

static Template &StoryTemplate() {
    static Template t;
    const DWORD push = BS_PUSHBUTTON | WS_TABSTOP, number = ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP;
    t.Begin(TRW(L"Story / Cheat Upgrades"), 340, 494);
    t.Item(BUTTON, BS_GROUPBOX, 6, 4, 328, 84, -1, TRW(L"Story: the Special Upgrades rows for events and family moments"));
    t.Item(BUTTON, push, 14, 18, 312, 16, ID_ST_REVIVE, TRW(L"Revive a Family Member..."));
    t.Item(BUTTON, push, 14, 38, 312, 16, ID_ST_PICK, TRW(L"Pick an Event..."));
    t.Item(BUTTON, push, 14, 58, 312, 16, ID_ST_CUSTOM, TRW(L"Custom Events..."));
    t.Item(BUTTON, BS_GROUPBOX, 6, 92, 328, 190, -1,
           TRW(L"Set exact values for one family member (a blank box keeps the value)"));
    t.Item(LISTBOX, LBS_NOTIFY | LBS_USETABSTOPS | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 14, 106, 312, 62, ID_ST_LIST, L"");
    t.Item(STATIC, SS_LEFT, 14, 176, 72, 12, -1, TRW(L"Age (years):"));
    t.Item(EDIT, number, 88, 174, 54, 14, ID_ST_AGE, L"");
    t.Item(STATIC, SS_LEFT, 150, 176, 76, 12, -1, TRW(L"Health (0-100):"));
    t.Item(EDIT, number, 228, 174, 54, 14, ID_ST_HEALTH, L"");
    t.Item(STATIC, SS_LEFT, 14, 194, 72, 12, -1, TRW(L"Happiness (0-100):"));
    t.Item(EDIT, number, 88, 192, 54, 14, ID_ST_HAPPY, L"");
    t.Item(STATIC, SS_LEFT, 150, 194, 76, 12, -1, TRW(L"Energy (0-100):"));
    t.Item(EDIT, number, 228, 192, 54, 14, ID_ST_ENERGY, L"");
    t.Item(STATIC, SS_LEFT, 14, 212, 72, 12, -1, TRW(L"Fed (0-99):"));
    t.Item(EDIT, number, 88, 210, 54, 14, ID_ST_FED, L"");
    t.Item(BUTTON, push, 150, 209, 132, 16, ID_ST_SET, TRW(L"Set these values..."));
    t.Item(STATIC, SS_LEFT, 14, 228, 312, 32, ID_ST_NOTE,
           TRW(L"Age is 0 to 100,000,000 years. A value the game itself never makes (a grown-up made a child, a "
               L"child made older than 18, an age past the game's oldest) asks first: do this at your own risk."));
    // what 0 does (VV's Custom Island Event dialog has its warning line under the Health box)
    t.Item(STATIC, SS_LEFT, 14, 262, 312, 18, ID_ST_ZERO,
           TRW(L"Warning: health 0 is how the game marks a death (it asks Yes / No first). Happiness or energy 0 "
               L"asks first; the game raises them again."));
    LooksTemplate(t, 286);
    // Add children (the Virtual Families 1 Fun Patcher's Family page area). Both Spawn rows put the child straight
    // into the house; no game event, e-mail or popup is shown:
    //   Spawn child in house          the couple's own child (their names as parents, an inherited look)
    //   Spawn outside child in house  a child from outside, adopted (no parents, the game's random look), as the
    //                                 game's own Little Visitor event's "Adopt" choice does, without its popup
    t.Item(BUTTON, BS_GROUPBOX, 6, 356, 328, 110, -1, TRW(L"Add children (age 2-13)"));
    t.Item(STATIC, SS_LEFT, 14, 370, 88, 12, -1, TRW(L"Name (optional):"));
    t.Item(EDIT, ES_LEFT | ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP | WS_GROUP, 104, 368, 160, 14, ID_ST_CHILDNAME, L"");
    t.Item(STATIC, SS_LEFT, 14, 388, 44, 12, -1, TRW(L"Age 2-13:"));
    t.Item(EDIT, ES_LEFT | ES_NUMBER | WS_BORDER | WS_TABSTOP, 58, 386, 24, 14, ID_ST_CHILDAGE, L"");
    t.Item(BUTTON, push, 14, 404, 154, 16, ID_ST_CHILD_BOY, TRW(L"Spawn child in house (male)"));
    t.Item(BUTTON, push, 172, 404, 154, 16, ID_ST_CHILD_GIRL, TRW(L"Spawn child in house (female)"));
    t.Item(BUTTON, push, 14, 424, 312, 16, ID_ST_ADOPT_BOY, TRW(L"Spawn outside child in house (male)"));
    t.Item(BUTTON, push, 14, 444, 312, 16, ID_ST_ADOPT_GIRL, TRW(L"Spawn outside child in house (female)"));
    t.Item(BUTTON, push, 6, 472, 120, 16, ID_ST_OWNED, TRW(L"Owned Upgrades..."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 259, 472, 75, 16, IDOK, TRW(L"Close"));
    return t;
}

// ---------------------------------------------------------------- the executable's calls
// theGame::Init's wrapper, once (an executable with Cheat Upgrades built): the host.
extern "C" __declspec(dllexport) int __cdecl B200Story_Startup(const VF2StoryHost *host) {
    if (!host || host->version < 1 || host->version > 2 || !host->people || !host->name || !host->value || !host->set || !host->rowPrice
        || !host->money || !host->setting)
        return 0;
    if (host->version >= 2 && (!host->owned || !host->setOwned)) return 0;
    gHost = host;
    LoadLooksCompanions();
    StartStoryGame();
    return 1;
}

// The Special Upgrades row "Story / Cheat Upgrades" was bought (it is free): the page. 0 when it closed, else
// 1 + the STORY_ROW_* whose button was clicked (the executable buys that row as the store does).
extern "C" __declspec(dllexport) int __cdecl B200Story_Show() {
    if (!gHost) return 0;
    LeaveFullscreen windowed;
    INT_PTR chosen = DialogBoxIndirectParamW(gModule, StoryTemplate().Get(), GetActiveWindow(), StoryProc, 0);
    return chosen >= 1 && chosen <= STORY_ROW_COUNT ? (int)chosen : 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        gModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
