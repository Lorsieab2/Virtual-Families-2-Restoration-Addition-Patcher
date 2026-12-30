// vf2customevents_b200.dll -- Custom Events and Content Filters for the B200 Virtual Families 2 executable.
//
// The Virtual Families 1 patcher's Custom Events (native/vf1fun/custom_events.inc, PR #113), itself the Virtual
// Villagers patcher's Custom Island Events, content filters and Scrolling Popups. The compiled file's reader, this
// DLL's own random numbers and the popups are the Virtual Families 1 code; src/vf2_custom_events.py is the format,
// its checks and the compiler (the same in both games).
//
// The executable holds every game call. This DLL writes nothing to the game and holds NO game address; it READS two
// things itself (More Events' person needs: MeFact): the Family Tree, found by the Last Names DLL's proven
// `mov ecx, FamilyTree` pins, and a member's villager, from the host's name pointer. The executable's dormant
// .vf2cuev loader (one byte, the Custom Events setting) loads it in theGame::Init's wrapper and hands it a VF2CustomEventsHost: the event
// list and its end, and three callbacks the executable implements with the game's own classes (the family members at
// home, a member's name, and one effect). The store's Special Upgrades row "Custom Events" (listed only while the
// byte is 1) calls B200CustomEvents_Play after the store took its price (Pick an Event's: $2,000, free with Free and
// Guaranteed Cheats, times the price cheats and the Prices slider); nothing played gives the money back.
//
// MORE EVENTS ("More Events.ini" beside this DLL, written by the patcher only while More Events is on: [MoreEvents]
// On=1, Notes=0/1, EveryEventCanHappen=0/1: Every Random Event Can Happen, FamilyEventPacks=0/1: Family Event Packs,
// ReplacePercent=0..100: the replacement chance from the slider in More Events' Settings... window). 70 added Random
// Events (67 written, and More Events 2's three mixers, whose text is put together each time), and with Family Event
// Packs the packs' 28 more
// (src/vf2_more_events.py, generated into b200moreevents_data.inc by runtime/tools/gen_vf2_more_events.py) need
// host version 2 (its query and family-name calls). UpdateScene's natural
// FireEvent and FireEmailEvent calls are retargeted to executable helpers that ask B200CustomEvents_Natural first: the
// replacement chance (30 by default, 50 in Owner's Defaults) is rolled with this DLL's own random numbers, and on a
// pass an eligible added event of the
// same kind (all equally likely) plays in place of the stock one; otherwise the game's own call runs unchanged.
// Pick an Event lists them after the stock events (B200CustomEvents_MoreCount/_MoreLabel/_MorePlay).
//
// CONTENT FILTERS ("Content Filters.ini" beside this DLL, written by the patcher only while the Content Filters row
// is on: [ContentFilters] F01..F28 = 1 for a ticked filter). The game's own events whose words or effects touch a
// ticked filter (StockEventFilters, src/vf2_custom_events.py STOCK_EVENT_FILTERS bit for bit) are taken out of
// CIslandEvents::mEventList once, at startup: the game's scan skips an empty entry (the same rule Pick an Event
// uses), so the natural draw, Roll the Dice and Pick an Event never show them. The list is a global the game builds
// only on the first CIslandEvents::Get (not at startup) and never saves; the executable's loader calls Get before
// this DLL's startup, so it is built here. The filtered objects are kept here and never freed.
//
// CUSTOM EVENTS ("Custom Events.dat" beside this DLL, compiled by the patcher): a custom event happens when the player
// picks it and, with More Events and CustomNatural=1, also by itself in More Events' draw (B200CustomEvents_Natural); it
// is never part of the game's own draw, so the game's own events keep exactly their odds among themselves.
// With host version 3 every event (custom and More Events) shows in the game's own island-event popup (or, for an
// Email Event, the game's e-mail look once a family member reads the e-mail at the computer), drawn by the executable
// (VF2CustomEventsHost::popup), in the game's own fonts; its text scrolls there, so no text is ever cut. No event is
// ever drawn in a Windows font then: one the popup refuses is not shown and makes no effect. Only an older executable
// (host version 1 or 2) gets this DLL's own window. The list window also writes, edits and deletes the player's own
// one-page events in the game (b200customevents_writer.inc, the Virtual Villagers patcher's Custom Island Event
// dialogs), kept in the game's save folder; only those choosers and editors are Windows dialogs, never an event. The
// person ({name}, the
// "person" effects), an outcome among several and an amount "5 to 50" come from this DLL's own random numbers: the
// game's rand() is never called more often.
//
// A GENDER PRESENTATION (CE_PRESENTATION, the Virtual Villagers patcher's effect "presentation", code 23: VVFP-ref
// origin/main docs/event-collection/cie-v6-binary.md section 34) goes through vf2gender_b200.dll's own
// B200Gender_SetPresentation, as Story / Cheat Upgrades' Looks area does (b200story story_looks.inc): only that DLL's
// Gender Presentation file is written, never the save. The DLL is found with GetModuleHandle and GetProcAddress, never
// loaded here; without it the change is not made and the outcome's line says so (CePresentationMake).
//
// A SEX CHANGE (CE_SEX_CHANGE, the Virtual Villagers patcher's "sex_change", code 22: cie-v6-binary.md section 29) goes
// through the same DLL's B200Gender_ChangeSex, as the store's Change sex does: that DLL writes the sex the game keeps,
// tells the other companions and writes the Family History record (CeSexChangeMake).
//
// A NEW HAIRSTYLE (CE_HAIR, More Events' "Hair: random"; the owner: "hairstyles can change. same as vv") is the Virtual
// Villagers patcher's appearance effect with "head": "random" (VVFP-ref origin/main docs/event-collection/
// cie-v6-binary.md section 22; story_graph.inc CG_LOOK_RANDOM, CGE_APPEARANCE): the person's head row becomes any row
// of the game's own sheet but the current one, written as the store's Change Appearance writes it (b200upgrades.cpp
// CommitLook), Revive told through B200Revive_HeirLookChanged (CeHairMake).

#define WIN32_LEAN_AND_MEAN
#ifndef B200CUSTOMEVENTS_TEST
#define ISOLATION_AWARE_ENABLED 1
#endif
#include <windows.h>
// Both scroll bars, always shown, on every Windows dialog made here (the owner, 2026-12-12): the Virtual
// Villagers patcher's header, byte for byte (data/scroll_both_native_source.json). Each dialog calls
// scroll_both_attach at WM_INITDIALOG.
#include "../shared/scroll_both.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include "../common/save_layout.h" // where the written events are; long_path.h, their file in a deep save folder (CeLongName)

#pragma comment(lib, "user32.lib")

static HINSTANCE gModule;

// ---------------------------------------------------------------- the executable's side (VF2CustomEventsHost)
// One event's popup in the game's own island-event dialog (host version 3, VF2CustomEventsPopup in the executable):
// the words as the game draws them (UTF-8 with the Unicode settings, else Windows-1252), up to four choices, and each
// choice's result, shown in the same popup after the click (the result drawn before the click, as the game's own
// events know their result when the player answers). Must match the executable's generated struct.
struct VF2CustomEventsPopup {
    int size;                                           // sizeof(VF2CustomEventsPopup)
    int email;                                          // 1: an Email Event (the game's e-mail look), 0: a popup
    int person;                                         // the family member it is about (the picture), -1 none
    const char *title;
    const char *text;
    int choices;                                        // 0: only OK; 1..4 choice buttons
    const char *labels[4];
    const char *results[4];                             // each choice's result ("" none)
};

// Must match the executable's generated struct (work/patch_mobile_furniture_pack.py, VF2CustomEventsHost).
struct VF2CustomEventsHost {
    int version;                                        // 3 (2: no in-game popup; 1: no More Events)
    void **eventList;                                   // CIslandEvents::mEventList
    int eventListEnd;                                   // its exclusive end in this executable
    int (__cdecl *people)(int *slots, int cap);         // the family members at home (living), their slots
    const char *(__cdecl *name)(int slot);              // a member's name as the save holds it
    void (__cdecl *effect)(int code, int amount, int slot);   // one effect (slot -1: the house)
    int (__cdecl *query)(int what, int slot);           // version 2: what the game is now (ME_Q_*)
    const char *(__cdecl *familyName)();                // version 2: the save's player name (the family's name)
    // version 3: the event in the game's own island-event dialog; the choice made (0 the first; 0 with only OK), or
    // -1 when the dialog could not be made (this DLL's window shows it then), or -3 when its question was never
    // answered (the game window was closed while it was up: CE_UNANSWERED)
    int (__cdecl *popup)(const VF2CustomEventsPopup *popup);
};
static const VF2CustomEventsHost *gHost;

// The host's version-2 calls (query, familyName) exist only from version 2: a version-1 host's table ends at `effect`,
// so they are never read then (Codex on #615: the promotion line read past a version-1 table).
static bool MeCanQuery() { return gHost && gHost->version >= 2 && gHost->query; }
static bool MeHasFamilyName() { return gHost && gHost->version >= 2 && gHost->familyName; }

// ---------------------------------------------------------------- Translations
// Every text this DLL shows is asked of the Translations DLL (vf2tr_b200.dll) by its English (TRW marks it; the
// translations template lists it: runtime/tools/gen_vf2_patch_strings.py). Without it, the English comes back.
typedef const wchar_t *(__cdecl *TrTextWFn)(const wchar_t *);
static int gCeEnglish;   // the Family History's lines are being written: the English, never a translation (the log is English)
static const wchar_t *TrTextW(const wchar_t *english) {
    if (gCeEnglish) return english;
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextWFn fn = module ? (TrTextWFn)GetProcAddress(module, "B200Tr_TextW") : 0;
    const wchar_t *shown = fn ? fn(english) : english;
    return shown ? shown : english;
}
#define TRW(text) TrTextW(text)
// A text kept in a table: its English is the key the patch-strings list holds (runtime/tools/gen_vf2_patch_strings.py
// reads TRN as it reads TRW); it is translated with TRW where it is shown.
#define TRN(text) text
// A text only the Family History log says (English, as its records are), never shown: not in the template.
#define LOG_TEXT(english) english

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
    int Used() const { return n; }   // WORDs written (at most 8192)
};
enum { BUTTON = 0x80, EDIT = 0x81, STATIC = 0x82, LISTBOX = 0x83, COMBOBOX = 0x85 };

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

// A file beside this DLL (the Virtual Families 2 Patcher Files folder).
static bool FolderFile(wchar_t *out, const wchar_t *name) {
    DWORD n = GetModuleFileNameW(gModule, out, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    wchar_t *slash = wcsrchr(out, L'\\');
    if (!slash) return false;
    return wcscpy_s(slash + 1, MAX_PATH - (slash + 1 - out), name) == 0;
}

// ---------------------------------------------------------------- Content Filters
// Each stock event's filters as bits (bit k = F(k+1)), by its mEventList index; 0 for every event not listed.
static unsigned StockEventFilters(int index) {
    switch (index) {
    case 5: return 0x00000080u;    // "Oh So Clever!": a stomach symptom: F08
    case 25: return 0x00400040u;   // "How've you been?" (Sam): F07, F23
    case 26: return 0x00008000u;   // "Remember me?": F16
    case 49: return 0x00000014u;   // The Funeral Book: F03, F05
    case 52: return 0x00100000u;   // The Earthquake: F21
    case 55: return 0x00000080u;   // Allergy Season: F08
    case 64: return 0x00040000u;   // The Little Visitor (boy): F19
    case 65: return 0x00040000u;   // The Little Visitor (girl): F19
    case 66: return 0x00000080u;   // The EPA Visit: F08
    case 67: return 0x00000080u;   // The Chemical Manifest: F08
    case 68: return 0x00000080u;   // Little Boy Selling Cupcakes: F08
    case 71: return 0x02000000u;   // The Bug Whisperer: F26
    case 93: return 0x00000080u;   // The Power Failure: F08
    }
    return 0;
}
enum { kStockEventEnd = 0x61 };            // the game's own events: mEventList[1..0x60]
static unsigned gContentFilters;           // bit k = filter F(k+1) ticked
static void *gFilteredEvents[kStockEventEnd];

static unsigned ReadContentFilters() {
    wchar_t path[MAX_PATH];
    if (!FolderFile(path, L"Content Filters.ini")) return 0;
    unsigned mask = 0;
    for (int k = 0; k < 28; ++k) {
        wchar_t key[8];
        swprintf(key, 8, L"F%02d", k + 1);
        if (GetPrivateProfileIntW(L"ContentFilters", key, 0, path) == 1) mask |= 1u << k;
    }
    return mask;
}

// The filtered stock events' entries emptied, once. Nothing happens unless every stock entry is there (the list is
// the game's global, built by the executable's loader through CIslandEvents::Get just before this DLL's startup: a
// missing entry means another layout, which is left as it is).
static int ApplyStockContentFilters(void **list, int end, unsigned filters) {
    if (!list || !filters || end < kStockEventEnd) return 0;
    for (int i = 1; i < kStockEventEnd; ++i)
        if (!list[i]) return 0;
    int taken = 0;
    for (int i = 1; i < kStockEventEnd; ++i) {
        if (StockEventFilters(i) & filters) {
            gFilteredEvents[i] = list[i];
            list[i] = 0;
            ++taken;
        }
    }
    return taken;
}

// ---- the compiled events
// `made` (CE_LIKE, CE_DISLIKE, CE_AGE, while their outcome is shown): 1 made, -1 not, 0 not yet; never in a file.
struct CeEffect { int code, a, b, target, made; };
// `condition`: its If: (0 none, CE_IF_PRESENTATION), the last field of its compiled line when it has one
struct CeOutcome { int weight, next, effectCount; wchar_t *result; CeEffect *effects; int condition; };
struct CeChoice { wchar_t *label; int outcomeCount; CeOutcome *outcomes; };
struct CePage { wchar_t *text; int choiceCount; CeChoice *choices; };
// `written`: an event the player wrote in the game (the Custom Events window's Write a New Event...), read from
// CeWrittenPath's file after the patcher's compiled ones; only those can be edited or deleted in the game.
// `kind`: CE_KIND_POPUP or CE_KIND_EMAIL; `subject` and `from`: an e-mail's ("" or 0: the title, "Your Neighbors");
// `drawWeight` and `natural`: how it comes by itself. A version 1 or 2 file has none of these: a popup, weight 1, natural.
struct CeEvent {
    wchar_t *title; bool risky; int pageCount; CePage *pages; bool written;
    int kind; wchar_t *subject, *from; int drawWeight; bool natural;
};
enum { CE_KIND_POPUP = 1, CE_KIND_EMAIL = 2 };   // the compiled file's numbers (src/vf2_custom_events.py KINDS)
static bool CeIsEmail(const CeEvent &ev) { return ev.kind == CE_KIND_EMAIL; }
// CE_MAX_EVENTS: the patcher's compiled events (src/vf2_custom_events.py MAX_EVENTS); CE_MAX_WRITTEN more written in
// the game.
enum { CE_MAX_EVENTS = 200, CE_MAX_WRITTEN = 200, CE_MAX_PAGES = 32, CE_MAX_CHOICES = 7, CE_MAX_OUTCOMES = 8,
       CE_MAX_EFFECTS = 16 };
// CE_CHOICES_BEFORE_3: a page's most answers in a version 1 or 2 file. CE_POPUP_CHOICES: the most the executable's popup
// takes at once (VF2CustomEventsPopup's own arrays; it leaves out any more), so no more are ever passed to it.
enum { CE_CHOICES_BEFORE_3 = 4, CE_POPUP_CHOICES = 4, CE_MAX_HEADER = 60, CE_MAX_DRAW_WEIGHT = 10000 };
enum { CE_MONEY = 1, CE_FOOD, CE_FOOD_SET, CE_HAPPINESS, CE_HEALTH, CE_ENERGY, CE_FED, CE_SICK, CE_CURE, CE_PROMOTE,
       CE_HOUSE_MESS, CE_WEEDS, CE_CLEAN_HOUSE, CE_CLEAN_YARD };
// The gender presentation (src/vf2_custom_events.py EFFECT_CODES "presentation", after More Events' 15..19 and
// ME_EVENT_DONE 20): a = 1 the other sex's style, 0 their own again; b = 0 in a file (CeApplyAll keeps 1 made / -1
// refused there while it is made). Both lists have it.
enum { CE_PRESENTATION = 21 };
// A sex change for the event's person (EFFECT_CODES "sex_change"; Virtual Families 1's and the Virtual Villagers
// patcher's number too): a = b = 0 in a file; b while it is made as CE_PRESENTATION's.
enum { CE_SEX_CHANGE = 22 };
// A new hairstyle for the event's person (src/vf2_more_events.py MORE_CODES "hair", and a player's
// "Hairstyle: random", EFFECT_CODES "hairstyle"); b as CE_PRESENTATION's: 1 made, -1 refused (CeApplyAll).
enum { CE_HAIR = 28 };
// The other effects of a version 3 file (src/vf2_custom_events.py EFFECT_KEYWORDS_3), for the event's person: a like or a
// dislike (a: its place in the game's list), the age (a: years, b 1: set); for the house: a collectible and a tray item
// (as ME_COLLECTIBLE, ME_TRAY_ITEM). 26, 29 and 30 are the Virtual Families 1 patcher's rename, adoption and child.
enum { CE_LIKE = 23, CE_DISLIKE, CE_AGE, CE_GIVE_COLLECTIBLE = 31, CE_GIVE_TRAY_ITEM };
enum { CE_MAX_AGE_CHANGE = 35, CE_AGE_SET_LOW = 5, CE_AGE_SET_HIGH = 75 };
// A stat set to a number, 0 to 100 (EFFECT_CODES "happiness_set" ..), for the event's person or everyone at home. Health 0
// is a death (CeKills): the owner, 2026-12-30.
enum { CE_HAPPINESS_SET = CE_GIVE_TRAY_ITEM + 1, CE_HEALTH_SET, CE_ENERGY_SET, CE_FED_SET };
static bool CeIsStatSet(int code) { return code >= CE_HAPPINESS_SET && code <= CE_FED_SET; }
static bool CeIsNewEffect(int code) {
    return CeIsStatSet(code) || (code >= CE_LIKE && code <= CE_AGE) || code == CE_HAIR || code == CE_GIVE_COLLECTIBLE || code == CE_GIVE_TRAY_ITEM;
}

// An outcome's If: (src/vf2_custom_events.py CONDITIONS): the presentation can be made for the event's person now
// (CePresentationReady).
enum { CE_IF_PRESENTATION = 5 };
// The newest VF2CE version this reads (src/vf2_custom_events.py FORMAT_LINE_3): 1, 2 (If: and Presentation) and 3 (E lines
// of 9 fields: the kind, subject, from, draw weight and natural; up to 7 answers on a page).
enum { CE_FILE_VERSION = 3 };
static CeEvent gCustomEvents[CE_MAX_EVENTS + CE_MAX_WRITTEN];
static int gCustomEventCount;
static bool gCustomEventsLoaded;
static bool CeDataPath(wchar_t *out, const wchar_t *name, bool make);   // a file of ours beside the save, and
static bool CeWrittenPath(wchar_t *out, bool make);   // the written events' file (b200customevents_writer.inc)
static bool CeLongName(const wchar_t *plain, wchar_t *out);   // its name for a file call (past MAX_PATH: long form)
// The written events' file was not read whole (damaged, or edited by hand past the rules): only the events before the
// damage are in memory, so the next save first sets the file aside (CeSaveWritten), never writing over the rest.
static bool gCeWrittenDamaged;
// Custom Events.dat [0] and the written events' file [1] were written by a newer patcher: none of their events were
// read (CeParseEvents), and the library's note says so plainly (CeNotOffered).
static bool gCeNewer[2];
#ifdef B200CUSTOMEVENTS_TEST
static int gTestReadFails;    // the harness makes the written file unreadable (as if another program held it)
#endif
static int gCustomChecks[CE_MAX_EVENTS + CE_MAX_WRITTEN];   // the events' fingerprints (B200CustomEvents_CustomCheck)
static int gCustomChecksMade = -1;   // for how many events (gCustomEventCount when they were made); -1: make them again

// A field of a compiled line, unescaped ("\n" becomes a line break the text box shows), as a new wide string.
static wchar_t *CeText(const char *s, int n) {
    char *u = (char *)malloc((size_t)n * 2 + 1);
    if (!u) return 0;
    int m = 0;
    for (int i = 0; i < n; ++i) {
        if (s[i] == '\\' && i + 1 < n) {
            char c = s[++i];
            if (c == 'n') { u[m++] = '\r'; u[m++] = '\n'; }
            else if (c == 't') u[m++] = ' ';
            else u[m++] = c;
        } else {
            u[m++] = s[i];
        }
    }
    int w = MultiByteToWideChar(CP_UTF8, 0, u, m, 0, 0);
    wchar_t *out = (wchar_t *)malloc(((size_t)w + 1) * sizeof(wchar_t));
    if (out) { MultiByteToWideChar(CP_UTF8, 0, u, m, out, w); out[w] = 0; }
    free(u);
    return out;
}

// Splits a line at its tabs: returns the number of fields (at most `max`).
static int CeFields(char *line, char **field, int *len, int max) {
    int k = 0;
    char *p = line;
    while (k < max) {
        char *tab = strchr(p, '\t');
        field[k] = p;
        len[k] = tab ? (int)(tab - p) : (int)strlen(p);
        ++k;
        if (!tab) break;
        p = tab + 1;
    }
    return k;
}

// The rules the Write an Event window and the patcher's compiler keep (b200customevents_writer.inc): a file's values
// are checked again as it is read, never trusted (the VV-to-VF porting audit, 2026-12-10).
static bool CeEffectValid(const CeEffect &x);
static bool CeEffectRisky(const CeEffect &x);
static bool CeWeightValid(int weight);
static int CeLength(const wchar_t *s);

// A field that is only digits, `low` to `high`; else false.
static bool CeFieldNumber(const char *s, int n, int low, int high, int *out) {
    if (n < 1 || n > 9) return false;
    int v = 0;
    for (int i = 0; i < n; ++i) {
        if (s[i] < '0' || s[i] > '9') return false;
        v = v * 10 + (s[i] - '0');
    }
    *out = v;
    return v >= low && v <= high;
}

// A version 3 E line's fields past the page count (src/vf2_custom_events.py compile_events): kind, subject, from, draw
// weight and natural. False when one is not what the patcher writes; only an e-mail has a subject or a sender.
static bool CeReadHeader(CeEvent &ev, char **field, const int *len) {
    int natural = 0;
    if (!CeFieldNumber(field[4], len[4], CE_KIND_POPUP, CE_KIND_EMAIL, &ev.kind)
        || !CeFieldNumber(field[7], len[7], 1, CE_MAX_DRAW_WEIGHT, &ev.drawWeight)
        || !CeFieldNumber(field[8], len[8], 0, 1, &natural))
        return false;
    ev.natural = natural == 1;
    ev.subject = CeText(field[5], len[5]);
    ev.from = CeText(field[6], len[6]);
    if (!ev.subject || !ev.from) return false;
    if (!CeIsEmail(ev) && (ev.subject[0] || ev.from[0])) return false;
    return CeLength(ev.subject) <= CE_MAX_HEADER && CeLength(ev.from) <= CE_MAX_HEADER;
}

// One file's events (its whole text, `data`, changed in place), after those already read, up to `limit` events in
// all; an event that is not complete or breaks a limit stops the reading (the earlier ones stay). True when the whole
// file was read; false when the reading stopped early (the rest of the file was not read). `newer`: the file was
// written by a newer patcher (its VF2CE version is past CE_FILE_VERSION), so none of it was read -- it is never called
// damaged. The Virtual Villagers patcher refuses a .cieg version it does not know the same way (story_graph.inc
// cg_load).
static bool CeParseEvents(char *data, int limit, bool written, bool *newer) {
    const int first = gCustomEventCount;
    enum { FIELDS = 10 };                 // one more than the longest line has (E in version 3: 9)
    char *line = data, *field[FIELDS];
    int len[FIELDS];
    bool header = false;
    int version = 0;                      // the file's VF2CE version: 2 when it can hold Presentation and If:, 3 more
    *newer = false;
    CeEvent *ev = 0;
    CePage *page = 0;
    CeChoice *choice = 0;
    CeOutcome *outcome = 0;
    int pages = 0, choices = 0, outcomes = 0, effects = 0;   // how many of each the current parent still expects
    bool bad = false;
    while (*line && !bad) {
        char *end = strchr(line, '\n');
        char *next = end ? end + 1 : line + strlen(line);
        if (end) { *end = 0; if (end > line && end[-1] == '\r') end[-1] = 0; }
        int n = CeFields(line, field, len, FIELDS);
        char kind = len[0] == 1 ? field[0][0] : 0;
        if (!header) {
            version = n == 2 && len[0] == 5 && strncmp(field[0], "VF2CE", 5) == 0 ? atoi(field[1]) : 0;
            if (version > CE_FILE_VERSION) {
                *newer = true;
                return false;
            }
            header = version >= 1;
            if (!header) bad = true;
        } else if (kind == 'E' && n == (version >= 3 ? 9 : 4) && !pages && !choices && !outcomes && !effects
                   && gCustomEventCount < limit) {
            int count = atoi(field[3]);
            if (count < 1 || count > CE_MAX_PAGES) { bad = true; break; }
            ev = &gCustomEvents[gCustomEventCount];
            memset(ev, 0, sizeof(*ev));
            ev->written = written;
            ev->title = CeText(field[1], len[1]);
            ev->risky = field[2][0] == '1';
            ev->kind = CE_KIND_POPUP;
            ev->drawWeight = 1;
            ev->natural = true;
            ev->pageCount = 0;
            ev->pages = (CePage *)calloc(count, sizeof(CePage));
            pages = count;
            if (!ev->title || !ev->pages || (version >= 3 && !CeReadHeader(*ev, field, len))) bad = true;
        } else if (kind == 'P' && n == 3 && ev && pages && !choices && !outcomes && !effects) {
            int count = atoi(field[2]);
            if (count < 0 || count > (version >= 3 ? CE_MAX_CHOICES : CE_CHOICES_BEFORE_3)) { bad = true; break; }
            page = &ev->pages[ev->pageCount++];
            --pages;
            page->text = CeText(field[1], len[1]);
            page->choices = count ? (CeChoice *)calloc(count, sizeof(CeChoice)) : 0;
            page->choiceCount = 0;
            choices = count;
            if (!page->text || (count && !page->choices)) bad = true;
        } else if (kind == 'C' && n == 3 && page && choices && !outcomes && !effects) {
            int count = atoi(field[2]);
            if (count < 1 || count > CE_MAX_OUTCOMES) { bad = true; break; }
            choice = &page->choices[page->choiceCount++];
            --choices;
            choice->label = CeText(field[1], len[1]);
            choice->outcomes = (CeOutcome *)calloc(count, sizeof(CeOutcome));
            choice->outcomeCount = 0;
            outcomes = count;
            if (!choice->label || !choice->outcomes) bad = true;
        } else if (kind == 'O' && (n == 5 || n == 6) && choice && outcomes && !effects) {
            int count = atoi(field[3]);
            if (count < 0 || count > CE_MAX_EFFECTS) { bad = true; break; }
            outcome = &choice->outcomes[choice->outcomeCount++];
            --outcomes;
            outcome->weight = atoi(field[1]);
            outcome->next = atoi(field[2]);
            outcome->result = CeText(field[4], len[4]);
            outcome->effects = count ? (CeEffect *)calloc(count, sizeof(CeEffect)) : 0;
            outcome->effectCount = 0;
            outcome->condition = n == 6 ? atoi(field[5]) : 0;
            effects = count;
            if (!CeWeightValid(outcome->weight) || outcome->next < -1 || outcome->next >= CE_MAX_PAGES
                || !outcome->result || (count && !outcome->effects)
                || (n == 6 && (version < 2 || outcome->condition != CE_IF_PRESENTATION)))
                bad = true;
        } else if (kind == 'X' && n == 5 && outcome && effects) {
            CeEffect *x = &outcome->effects[outcome->effectCount++];
            --effects;
            x->code = atoi(field[1]); x->a = atoi(field[2]); x->b = atoi(field[3]); x->target = atoi(field[4]);
            if (!CeEffectValid(*x) || (x->code == CE_PRESENTATION && version < 2) || ((x->code == CE_SEX_CHANGE || CeIsNewEffect(x->code)) && version < 3))
                bad = true;
            else if (ev && CeEffectRisky(*x)) ev->risky = true;   // asked at the player's own risk, whatever the file says
        } else if (n == 1 && len[0] == 0) {
            // a blank line
        } else {
            bad = true;
        }
        if (!bad && ev && !pages && !choices && !outcomes && !effects) { ++gCustomEventCount; ev = 0; }
        line = next;
    }
    // an outcome's next page must be one of its event's pages: an event that breaks it is dropped (with the rest)
    for (int e = first; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        for (int p = 0; p < v.pageCount; ++p)
            for (int c = 0; c < v.pages[p].choiceCount; ++c)
                for (int o = 0; o < v.pages[p].choices[c].outcomeCount; ++o)
                    if (v.pages[p].choices[c].outcomes[o].next >= v.pageCount) { gCustomEventCount = e; return false; }
    }
    // read to its end: every line read and no event left half-read (a file cut inside an event is not whole)
    return !bad && !*line && !ev;
}

// Reads, once: the patcher's compiled "Custom Events.dat" (beside this DLL), then the events the player wrote in the
// game (CeWrittenPath; the same lines, so the same reader). Either file may be missing.
static void LoadCustomEvents() {
    if (gCustomEventsLoaded) return;
    gCustomEventsLoaded = true;
    for (int which = 0; which < 2; ++which) {
        wchar_t path[VF2_LONG_ROOM], plain[VF2_LONG_ROOM];      // the written file's: a deep save folder's, long
        if (which == 0 ? !FolderFile(path, L"Custom Events.dat")
                       : !CeWrittenPath(plain, false) || !CeLongName(plain, path)) continue;
        // The written file is never written over unless it was read whole (CeSaveWritten sets a damaged one aside
        // first): a file that is there but could not be opened or read, one too big to read, or one with a NUL inside
        // it (the reader would stop there) counts as damaged. Only a file that is not there at all is a fresh start.
        HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
#ifdef B200CUSTOMEVENTS_TEST
        if (which == 1 && gTestReadFails && f != INVALID_HANDLE_VALUE) {
            CloseHandle(f);
            f = INVALID_HANDLE_VALUE;
            SetLastError(ERROR_SHARING_VIOLATION);
        }
#endif
        if (f == INVALID_HANDLE_VALUE) {
            DWORD why = GetLastError();
            if (which == 1 && why != ERROR_FILE_NOT_FOUND && why != ERROR_PATH_NOT_FOUND) gCeWrittenDamaged = true;
            continue;
        }
        DWORD size = GetFileSize(f, 0), got = 0;
        char *data = size != INVALID_FILE_SIZE && size < (64u << 20) ? (char *)malloc(size + 1) : 0;
        bool read = data && ReadFile(f, data, size, &got, 0) && got == size;
        CloseHandle(f);
        if (!read) {
            free(data);
            if (which == 1) gCeWrittenDamaged = true;
            continue;
        }
        data[size] = 0;
        const bool noNul = strlen(data) == size;   // before the reader, which cuts its lines in place
        int compiled = gCustomEventCount;
        bool whole = CeParseEvents(data, which == 0 ? CE_MAX_EVENTS : compiled + CE_MAX_WRITTEN, which == 1,
                                   &gCeNewer[which]);
        if (which == 1 && (!whole || !noNul)) gCeWrittenDamaged = true;   // a newer one too: kept aside, never lost
        free(data);
    }
}

// ---- this DLL's own random numbers (never the game's rand())
static unsigned gCeSeed;
static unsigned CeRandom(unsigned n) {    // 0..n-1
    if (!gCeSeed) {
        LARGE_INTEGER t;
        QueryPerformanceCounter(&t);
        gCeSeed = (unsigned)t.LowPart ^ GetTickCount() ^ 0x9E3779B9u;
        if (!gCeSeed) gCeSeed = 1;
    }
    gCeSeed ^= gCeSeed << 13; gCeSeed ^= gCeSeed >> 17; gCeSeed ^= gCeSeed << 5;
    return n ? gCeSeed % n : 0;
}

// A random amount from a to b (both included); exactly a when b is not above it. The span is counted in 64 bits, so
// no range can overflow or reach a division by 0 (CeRandom(0) is 0 too).
static int CeAmount(const CeEffect &x) {
    long long span = (long long)x.b - (long long)x.a + 1;
    if (span <= 1 || span > 0xFFFFFFFFLL) return x.a;
    return (int)((long long)x.a + (long long)CeRandom((unsigned)span));
}

static int ClampTo(int v, int low, int high) { return v < low ? low : v > high ? high : v; }

// ---- More Events' own effects (src/vf2_more_events.py MORE_CODES), through the executable's version 2 effect
enum { ME_COLLECTIBLE = 15, ME_TRAY_ITEM, ME_REMOVE_SOCK, ME_GROUP, ME_WEATHER, ME_EVENT_DONE };
static_assert(CE_PRESENTATION == ME_EVENT_DONE + 1, "");   // the gender presentation follows the host's effects
static void MeApply(const CeEffect &x) {
    if (!gHost || gHost->version < 2) return;
    switch (x.code) {
    case ME_COLLECTIBLE: gHost->effect(ME_COLLECTIBLE, 0, -1); return;        // Oh! A collectible!'s own spawn
    // A Small Package's list: its items 24..29 (the event draws one of the six with the game's numbers; here this
    // DLL's own draw it, CeLinesFor, before its line is written; one not drawn yet is drawn here).
    case ME_TRAY_ITEM:
        gHost->effect(ME_TRAY_ITEM, x.a >= 24 && x.a < 30 ? x.a : 24 + (int)CeRandom(6), -1);
        return;
    case ME_REMOVE_SOCK: gHost->effect(ME_REMOVE_SOCK, ClampTo(x.a, 1, 15), -1); return;
    case ME_GROUP: gHost->effect(ME_GROUP, x.a == 2 ? 2 : 1, -1); return;    // 1 TV Night's, 2 The Rare Bird's
    // The Weather Machine's own two (Raining 2 or Foggy 4), one of them drawn by CeLinesFor before its line is
    // written (one not drawn yet is drawn here).
    case ME_WEATHER: gHost->effect(ME_WEATHER, x.a == 2 || x.a == 4 ? x.a : (CeRandom(2) ? 4 : 2), -1); return;
    }
}

// ---- the gender presentation (CE_PRESENTATION): vf2gender_b200.dll's own exports, looked up by name, never loaded
static void *CeGenderProc(const char *name) {
    HMODULE m = GetModuleHandleW(L"vf2gender_b200.dll");
    return m ? (void *)GetProcAddress(m, name) : 0;
}
// Whether the person's gender presentation can be set now (If: presentation available): vf2gender_b200.dll is in the
// game (its row, Change Sex and Gender Presentation, is on), its draws are installed (its Startup succeeded:
// B200Gender_Presentation is -1 until then, and for anyone it does not know), and its writer is there. The export
// alone is not enough: the DLL is loaded even when its Startup failed. The Virtual Villagers patcher's check is the
// same: "installed", not "loaded" (gender_presentation.h VVFP_GP_INSTALLED, VvfpGenderPresentationInstalled).
static bool CePresentationReady(int person) {
    typedef int (__cdecl *PresentationFn)(int);
    PresentationFn now = (PresentationFn)CeGenderProc("B200Gender_Presentation");
    return person >= 0 && CeGenderProc("B200Gender_SetPresentation") && now && now(person) >= 0;
}
static bool CeConditionHolds(int condition, int person) {
    return condition == 0 || (condition == CE_IF_PRESENTATION && CePresentationReady(person));
}
// The person's gender presentation set (on 1: the other sex's style; 0: their own again), once, as the Looks area
// sets it (the DLL writes the Family History log's "Appearance changed" itself). 1 made; 0 not made, its file could
// not be written (B200Gender_SetPresentation's 0); -1 not made, it is not ready for them (nobody, the DLL not in the
// game or not started, or it does not know the person).
static int CePresentationMake(int person, int on) {
    typedef int (__cdecl *SetFn)(int, int);
    SetFn set = (SetFn)CeGenderProc("B200Gender_SetPresentation");
    if (!CePresentationReady(person)) return -1;
    int done = set ? set(person, on ? 1 : 0) : -1;
    return done == 1 ? 1 : done == 0 ? 0 : -1;
}
// ---- a sex change (CE_SEX_CHANGE): vf2gender_b200.dll's B200Gender_ChangeSex, looked up the same way
// The sex the game keeps for `person` now (0 male, 1 female), or -1: the DLL is not in the game or not started, nobody at
// home there, or a sex the game does not use.
static int CeSexNow(int person) {
    typedef int (__cdecl *NowFn)(int slot, int *sex, int *head, int *body);
    NowFn now = (NowFn)CeGenderProc("B200Gender_Now");
    int sex = -1, head = 0, body = 0;
    if (person < 0 || !now || now(person, &sex, &head, &body) != 1) return -1;
    return sex == 0 || sex == 1 ? sex : -1;
}
static bool CeSexChangeReady(int person) { return CeGenderProc("B200Gender_ChangeSex") && CeSexNow(person) >= 0; }
// The person's sex changed to the other one, once. 1 made; 0 its file could not be written; -1 not ready for them.
static int CeSexChangeMake(int person) {
    typedef int (__cdecl *ChangeFn)(int);
    if (!CeSexChangeReady(person)) return -1;
    const int done = ((ChangeFn)CeGenderProc("B200Gender_ChangeSex"))(person);
    return done == 1 ? 1 : done == 0 ? 0 : -1;
}
// A presentation effect's b once it was made (CeApplyAll): 1 made, or why it was not.
enum { CE_REFUSED_NOT_READY = -1, CE_REFUSED_FILE = -2 };
// A new hairstyle (CE_HAIR, below the Family Tree's helpers): If: hair available for `person` now, and the change made.
static bool CeHairReady(int person);
static bool CeHairMake(int person);
// b200customevents_effects.inc: CE_LIKE, CE_DISLIKE and CE_AGE made (once), and their line
static bool CeMadeHere(int code);
static int CePersonMake(const CeEffect &x, int person);
static void CePersonLine(const CeEffect &x, int person, wchar_t *out, int cap);
// b200customevents_effects.inc: a stat set (CE_HAPPINESS_SET ..), one lowered to 0, and the deaths
static bool CeKills(const CeEffect &x) { return x.code == CE_HEALTH_SET && x.a == 0; }
static bool CeCanKill();
static void CeStatSet(int code, int value, int slot);
static void CeStatLower(int code, int amount, int slot);
// Why it could not be made, for the Family History only (the popup's line says "could not be made").
static const wchar_t *CePresentationWhy(int b) {
    return b == CE_REFUSED_FILE ? L"Its Gender Presentation file could not be written."
                                : L"Change Sex and Gender Presentation is not running for them.";
}

// One effect: the house's (money, food, mess, cleaning) through the executable at slot -1, or each person's.
static void CeApply(const CeEffect &x, int person) {
    if (x.code == CE_PRESENTATION) {   // made by CeApplyAll (b 1 or -1) before its line is logged; else here
        if (!x.b) CePresentationMake(person, x.a);
        return;
    }
    if (x.code == CE_SEX_CHANGE) {     // the same
        if (!x.b) CeSexChangeMake(person);
        return;
    }
    if (x.code == CE_HAIR) {           // the same
        if (!x.b) CeHairMake(person);
        return;
    }
    if (CeMadeHere(x.code)) {          // the same
        if (!x.made) CePersonMake(x, person);
        return;
    }
    if (!gHost) return;
    switch (x.code) {
    case CE_MONEY: gHost->effect(CE_MONEY, CeAmount(x), -1); return;
    case CE_FOOD: gHost->effect(CE_FOOD, CeAmount(x), -1); return;
    case CE_FOOD_SET: gHost->effect(CE_FOOD_SET, x.a < 0 ? 0 : x.a, -1); return;
    case CE_HOUSE_MESS: gHost->effect(CE_HOUSE_MESS, ClampTo(x.a, 1, 15), -1); return;
    // A range "3 to 6" (More Events); a player's own "Weeds: 5" has no upper bound (b is 0) and stays exactly 5.
    case CE_WEEDS: gHost->effect(CE_WEEDS, ClampTo(x.b > x.a ? CeAmount(x) : x.a, 1, 15), -1); return;
    case CE_CLEAN_HOUSE: gHost->effect(CE_CLEAN_HOUSE, 0, -1); return;
    case CE_CLEAN_YARD: gHost->effect(CE_CLEAN_YARD, 0, -1); return;
    }
    if (x.code > CE_CLEAN_YARD && !CeIsStatSet(x.code)) { MeApply(x); return; }   // More Events' own effects
    int amount = x.code == CE_SICK ? x.a : ClampTo(x.a, -100, 100);
    void (*const each)(int, int, int) = CeIsStatSet(x.code) ? CeStatSet
        : (x.code == CE_HAPPINESS || x.code == CE_ENERGY) && amount < 0 ? CeStatLower : gHost->effect;
    if (x.code == CE_SICK && amount != 2 && amount != 5 && amount != 6) return;
    if (x.target == 1 || x.target == 2) {     // everyone at home; 2: everyone but the event's person (More Events)
        int slots[30];
        int n = gHost->people(slots, 30);
        for (int k = 0; k < n && k < 30; ++k)
            if (x.target == 1 || slots[k] != person) each(x.code, amount, slots[k]);
    } else if (person >= 0) {
        each(x.code, amount, person);
    }
}

// A member's name, as the save holds it (UTF-8 with the Unicode settings, else Windows-1252), for {name}.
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

static wchar_t *MeFill(const wchar_t *text, int person);
static bool gMeFill;   // the popup being shown is a More Event's: all its placeholders, and "\n" as a line break
enum { CE_WHOLE_NAME = 1300 };   // room for a whole name: up to the name boxes' 1,200 bytes

// "{name}" becomes the person's name as the save holds it (or "someone" with nobody at home); a new string the caller
// frees. A longer name is held as its short form, which the Unicode DLL draws as the whole name from the Names file
// (b200names.inc Expand), as the Virtual Villagers patcher does (VVFP-ref origin/main
// native/vvfp_story_upgrades/story_graph.inc fills the stored name; native/vvfp_unicode_text/long_names.inc draws it
// whole): the text never holds the whole name too, so it is never shown twice.
static wchar_t *CeWithName(const wchar_t *text, int person) {
    static wchar_t name[CE_WHOLE_NAME];
    const wchar_t *who = person >= 0 ? PersonName(person, name, CE_WHOLE_NAME) : TRW(L"someone");
    if (!who) who = L"";
    size_t n = wcslen(text), w = wcslen(who), count = 0;
    for (const wchar_t *p = wcsstr(text, L"{name}"); p; p = wcsstr(p + 6, L"{name}")) ++count;
    wchar_t *out = (wchar_t *)malloc((n + count * (w + 1) + 1) * sizeof(wchar_t));
    if (!out) return 0;
    wchar_t *o = out;
    for (const wchar_t *p = text; *p;) {
        if (wcsncmp(p, L"{name}", 6) == 0) { wcscpy_s(o, w + 1, who); o += w; p += 6; }
        else *o++ = *p++;
    }
    *o = 0;
    return out;
}

// ---- every outcome's effect lines (the VV way; the owner, 2026-12-05: "Like VV: on every outcome")
// The Virtual Villagers patcher shows every island-event outcome with one automatic line per effect under its own
// words, its exact amount written out (VVFP-ref origin/main native/vvfp_story_upgrades/story_graph.inc
// CG_AUTO_LINES: "<R> gains <N> health.", "The village gains <N> food.", "Everyone celebrates."), and "(no effect)"
// when nothing changes; only a food / tech line whose amount the text already states as "(award)" is hidden, and
// Virtual Families events have no "(award)". These are the same lines for a family, word for word the Virtual
// Families 1 patcher's (its custom_events.inc CeEffectLine): generated, never new event text. Each is translated by
// its own key; {name} (and More Events' pronouns) are filled as the event's words are.
enum { CE_LINE_GAIN = 0, CE_LINE_LOSE = 1 };
static const wchar_t *const gCeStatLines[4][3][2] = {   // [happiness, health, energy, fed][person, everyone, others]
    { { TRN(L"{name} gains %d happiness."), TRN(L"{name} loses %d happiness.") },
      { TRN(L"Everyone gains %d happiness."), TRN(L"Everyone loses %d happiness.") },
      { TRN(L"Everyone else gains %d happiness."), TRN(L"Everyone else loses %d happiness.") } },
    { { TRN(L"{name} gains %d health."), TRN(L"{name} loses %d health.") },
      { TRN(L"Everyone gains %d health."), TRN(L"Everyone loses %d health.") },
      { TRN(L"Everyone else gains %d health."), TRN(L"Everyone else loses %d health.") } },
    { { TRN(L"{name} gains %d energy."), TRN(L"{name} loses %d energy.") },
      { TRN(L"Everyone gains %d energy."), TRN(L"Everyone loses %d energy.") },
      { TRN(L"Everyone else gains %d energy."), TRN(L"Everyone else loses %d energy.") } },
    { { TRN(L"{name}'s Fed rises by %d."), TRN(L"{name}'s Fed falls by %d.") },
      { TRN(L"Everyone's Fed rises by %d."), TRN(L"Everyone's Fed falls by %d.") },
      { TRN(L"Everyone else's Fed rises by %d."), TRN(L"Everyone else's Fed falls by %d.") } },
};
static const wchar_t *const gCeWhoLines[3][3] = {        // [sick, cure, promote][person, everyone, others]
    { TRN(L"{name} becomes sick."), TRN(L"Everyone becomes sick."), TRN(L"Everyone else becomes sick.") },
    { TRN(L"{name} is cured."), TRN(L"Everyone is cured."), TRN(L"Everyone else is cured.") },
    { TRN(L"{name} is promoted."), TRN(L"Everyone with a career is promoted."),
      TRN(L"Everyone else with a career is promoted.") },
};
static const wchar_t *const gCeSetLines[4][2] = {        // [happiness, health, energy, fed][person, everyone]
    { TRN(L"{name}'s happiness is now %d."), TRN(L"Everyone's happiness is now %d.") },
    { TRN(L"{name}'s health is now %d."), TRN(L"Everyone's health is now %d.") },
    { TRN(L"{name}'s energy is now %d."), TRN(L"Everyone's energy is now %d.") },
    { TRN(L"{name}'s Fed is now %d."), TRN(L"Everyone's Fed is now %d.") },
};
enum { ME_WEATHER_RAINING = 2, ME_WEATHER_FOGGY = 4, ME_TRAY_FIRST = 24, ME_TRAY_ITEMS = 6 };
static bool CeHasCareer(int slot);   // More Events' own question (below)

// Whether an effect on family members (CeApply's target: 0 the person, 1 everyone at home, 2 everyone else) reaches
// anyone now.
static bool CeReachesAnyone(const CeEffect &x, int person) {
    int slots[30];
    int n = gHost ? gHost->people(slots, 30) : 0;
    for (int k = 0; k < n && k < 30; ++k) {
        bool in = x.target == 1 ? true : x.target == 2 ? slots[k] != person : slots[k] == person;
        if (in && (x.code != CE_PROMOTE || CeHasCareer(slots[k]))) return true;
    }
    return false;
}

// The line for effect `x` with its amount already drawn (x.a), in `out` (empty: the effect changes nothing now).
static void CeEffectLine(const CeEffect &x, int person, wchar_t *out, int cap) {
    out[0] = 0;
    int n = x.a, size = n < 0 ? -n : n;
    int who = x.target == 1 ? 1 : x.target == 2 ? 2 : 0;
    int sign = n < 0 ? CE_LINE_LOSE : CE_LINE_GAIN;
    switch (x.code) {
    case CE_MONEY:
        if (n) _snwprintf_s(out, cap, _TRUNCATE, n > 0 ? TRW(L"The family gains $%d.") : TRW(L"The family loses $%d."), size);
        return;
    case CE_FOOD:
        if (n) _snwprintf_s(out, cap, _TRUNCATE, n > 0 ? TRW(L"The family gains %d food.") : TRW(L"The family loses %d food."), size);
        return;
    case CE_FOOD_SET: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"The family's food is now %d."), n < 0 ? 0 : n); return;
    case CE_HAPPINESS: case CE_HEALTH: case CE_ENERGY: case CE_FED: {
        n = ClampTo(n, -100, 100);                               // CeApply's own bounds
        size = n < 0 ? -n : n;
        if (!n || !CeReachesAnyone(x, person)) return;
        int stat = x.code == CE_HAPPINESS ? 0 : x.code == CE_HEALTH ? 1 : x.code == CE_ENERGY ? 2 : 3;
        _snwprintf_s(out, cap, _TRUNCATE, TRW(gCeStatLines[stat][who][sign]), size);
        return;
    }
    case CE_SICK: case CE_CURE: case CE_PROMOTE:
        if (x.code == CE_SICK && x.a != 2 && x.a != 5 && x.a != 6) return;   // CeApply's three symptoms only
        if (!CeReachesAnyone(x, person)) return;
        wcsncpy_s(out, cap, TRW(gCeWhoLines[x.code == CE_SICK ? 0 : x.code == CE_CURE ? 1 : 2][who]), _TRUNCATE);
        return;
    case CE_HOUSE_MESS: if (n > 0) wcsncpy_s(out, cap, TRW(L"The house gets messier."), _TRUNCATE); return;
    case CE_WEEDS: {
        int w = ClampTo(n, 1, 15);                               // CeApply's own bounds
        if (w == 1) wcsncpy_s(out, cap, TRW(L"1 weed grows in the yard."), _TRUNCATE);
        else _snwprintf_s(out, cap, _TRUNCATE, TRW(L"%d weeds grow in the yard."), w);
        return;
    }
    case CE_CLEAN_HOUSE: wcsncpy_s(out, cap, TRW(L"The house is cleaned."), _TRUNCATE); return;
    case CE_CLEAN_YARD: wcsncpy_s(out, cap, TRW(L"The yard is cleaned."), _TRUNCATE); return;
    case ME_COLLECTIBLE: wcsncpy_s(out, cap, TRW(L"A collectible appears in the yard."), _TRUNCATE); return;
    case ME_TRAY_ITEM: wcsncpy_s(out, cap, TRW(L"An item is put in the tray."), _TRUNCATE); return;
    case ME_REMOVE_SOCK: {
        int s = ClampTo(n, 1, 15);                               // MeApply's own bounds
        if (s == 1) wcsncpy_s(out, cap, TRW(L"1 sock is picked up."), _TRUNCATE);
        else _snwprintf_s(out, cap, _TRUNCATE, TRW(L"%d socks are picked up."), s);
        return;
    }
    case ME_GROUP:
        wcsncpy_s(out, cap, x.a == 2 ? TRW(L"Everyone goes out to the yard.") : TRW(L"Everyone watches TV."), _TRUNCATE);
        return;
    // The Virtual Villagers patcher's own two weather lines (CG_AUTO_LINES weather_rain, weather_fog).
    case ME_WEATHER:
        wcsncpy_s(out, cap, x.a == ME_WEATHER_FOGGY ? TRW(L"Fog rolls in.") : TRW(L"It starts to rain."), _TRUNCATE);
        return;
    // b: 1 made, -1 refused (CeApplyAll); 0 not made yet (the popup, drawn before the click): as it can be made now.
    // A refusal is the Virtual Villagers patcher's "could not be made" (story_graph.inc ce_compose_in_once).
    case CE_PRESENTATION:
        if (x.b < 0 || (x.b == 0 && !CePresentationReady(person)))
            wcsncpy_s(out, cap, TRW(L"The change to {name}'s style could not be made."), _TRUNCATE);
        else
            wcsncpy_s(out, cap, x.a ? TRW(L"{name} now dresses in the other style.")
                                    : TRW(L"{name} is back to their own style."), _TRUNCATE);
        return;
    // VV's "<R> is now male." / "<R> is now female." (CG_AUTO_LINES "sex_change"); made: the sex now is the new one
    case CE_SEX_CHANGE:
        if (x.b < 0 || (x.b == 0 && !CeSexChangeReady(person)))
            wcsncpy_s(out, cap, TRW(L"The change to {name}'s sex could not be made."), _TRUNCATE);
        else
            wcsncpy_s(out, cap, (CeSexNow(person) == 0) == (x.b > 0) ? TRW(L"{name} is now male.")
                                                                    : TRW(L"{name} is now female."), _TRUNCATE);
        return;
    // VV's "<R>'s head changes." (story_graph.inc CG_AUTO_LINES "head"), for a hairstyle; b as the presentation's
    case CE_HAIR:
        if (x.b < 0 || (x.b == 0 && !CeHairReady(person)))
            wcsncpy_s(out, cap, TRW(L"The change to {name}'s hairstyle could not be made."), _TRUNCATE);
        else
            wcsncpy_s(out, cap, TRW(L"{name}'s hairstyle changes."), _TRUNCATE);
        return;
    case CE_LIKE: case CE_DISLIKE: case CE_AGE: CePersonLine(x, person, out, cap); return;
    case CE_HAPPINESS_SET: case CE_HEALTH_SET: case CE_ENERGY_SET: case CE_FED_SET:
        if (!CeReachesAnyone(x, person)) return;
        if (!CeKills(x)) _snwprintf_s(out, cap, _TRUNCATE, TRW(gCeSetLines[x.code - CE_HAPPINESS_SET][who == 1]), n);
        else if (!CeCanKill()) wcsncpy_s(out, cap, TRW(L"The health could not be set to 0."), _TRUNCATE);
        else wcsncpy_s(out, cap, who == 1 ? TRW(L"Everyone dies.") : TRW(L"{name} dies."), _TRUNCATE);
        return;
    }
}

// Random Events Scale With Money (vf2moneyevents_b200.dll, loaded by the Family History DLL only while that setting is
// on; runtime/b200_money_events_sites.py): a More Event's money gain or loss grows by a tenth of the family's money,
// by the rule that DLL keeps (B200MoneyEvents_Scale), drawn once in CeLinesFor so the line says what is made. The
// Family Trip's price stays what its button says, and so does an amount a More Event's words fix (MeKeepsItsAmount: a
// price its button names, or a small amount its words name, "a coin under the pillow"); Custom Events (the player's
// own) keep their own amounts.
static bool gMePlaying;     // a More Event or mixer is being played (MeHappen)
static bool gMeTripPrice;   // The Family Trip is being drawn (MxPlay)
static bool gMeKeptAmount;  // an outcome whose words fix its money is being drawn (MePlay)

// The amount as the money DLL grows it now (B200MoneyEvents_Scale), or as it is when that DLL is not loaded (the
// setting off): what an event that plays now will make, so MeCost can ask it before the event happens.
static int MeMoneyGrown(int amount) {
    HMODULE money = GetModuleHandleW(L"vf2moneyevents_b200.dll");
    typedef int(__cdecl *MoneyScaleFn)(int);
    MoneyScaleFn scale = money ? (MoneyScaleFn)GetProcAddress(money, "B200MoneyEvents_Scale") : 0;
    return scale ? scale(amount) : amount;
}

static int MeMoneyScaled(int amount) {
    if (!gMePlaying || gMeTripPrice) return amount;
    if (gMeKeptAmount) return amount;   // its words fix the amount (MeKeepsItsAmount)
    return MeMoneyGrown(amount);
}

// A line is cut at this many letters (a translation that long is a mistake; the line is still shown, never the
// game killed by an overlong copy). Each line's write truncates (_snwprintf_s / wcsncpy_s with _TRUNCATE).
enum { CE_LINE_CAP = 1024 };

// The lines of effects `fx` (n of them, changed in place): each amount the DLL draws (money, food and weeds ranges,
// A Small Package's item, The Weather Machine's weather) drawn once here, so the line says exactly what CeApplyAll
// then makes. A new string (the caller frees it) with one line per effect that changes something, or 0 for none.
static wchar_t *CeLinesFor(CeEffect *fx, int n, int person) {
    if (n <= 0) return 0;
    size_t cap = (size_t)n * (CE_LINE_CAP + 1) + 1;           // every line at its longest, a "\n" after each
    wchar_t *text = (wchar_t *)malloc(cap * sizeof(wchar_t));
    if (!text) return 0;
    text[0] = 0;
    size_t used = 0;
    for (int k = 0; k < n; ++k) {
        CeEffect &x = fx[k];
        bool ranged = x.code == CE_MONEY || x.code == CE_FOOD || x.code == CE_WEEDS;
        if (ranged && x.b > x.a) x.a = CeAmount(x);
        if (ranged) x.b = x.a;
        if (x.code == CE_MONEY) x.a = x.b = MeMoneyScaled(x.a);   // More Events only (Random Events Scale With Money)
        if (x.code == ME_WEATHER) x.a = CeRandom(2) ? ME_WEATHER_FOGGY : ME_WEATHER_RAINING;
        if (x.code == ME_TRAY_ITEM) x.a = ME_TRAY_FIRST + (int)CeRandom(ME_TRAY_ITEMS);
        wchar_t line[CE_LINE_CAP + 1];
        CeEffectLine(x, person, line, CE_LINE_CAP + 1);            // before anything is made: who it reaches now
        if (!line[0]) continue;
        size_t w = wcslen(line);
        if (used) text[used++] = L'\n';
        memcpy(text + used, line, w * sizeof(wchar_t));
        used += w;
        text[used] = 0;
    }
    if (used) return text;
    free(text);
    return 0;
}

// ---- the event's Family History lines (vf2history_b200.dll's B200History_AddedEventEx): while an event plays
// (gCeLogging), each choice made and each effect made, as "Label: value" lines in UTF-8, '\n' after each. The effect
// lines are the popup's own lines in English ("{name}" left for the log to fill with the whole name), each written
// before the effect is made (who it reaches now, as the popup said it), "(no effect)" when a choice made none.
static bool gCeLogging;
static char gCeLog[16384];
static int gCeLogUsed;
static int gCeLogEffects;   // the effect lines so far

static void CeLogReset() { gCeLogUsed = 0; gCeLog[0] = 0; gCeLogEffects = 0; }

static void CeLogAdd(const char *label, const wchar_t *value) {
    if (!gCeLogging) return;
    int room = (int)sizeof(gCeLog) - gCeLogUsed;
    int n = (int)strlen(label);
    if (n + 4 >= room) return;
    memcpy(gCeLog + gCeLogUsed, label, (size_t)n);
    gCeLog[gCeLogUsed + n] = ':';
    gCeLog[gCeLogUsed + n + 1] = ' ';
    int w = WideCharToMultiByte(CP_UTF8, 0, value, -1, gCeLog + gCeLogUsed + n + 2, room - n - 3, 0, 0);
    if (w <= 0) { gCeLog[gCeLogUsed] = 0; return; }
    gCeLogUsed += n + 2 + w - 1;                 // w counts the terminating 0
    for (int i = gCeLogUsed - (w - 1); i < gCeLogUsed; ++i) if (gCeLog[i] == '\n' || gCeLog[i] == '\r') gCeLog[i] = ' ';
    gCeLog[gCeLogUsed++] = '\n';
    gCeLog[gCeLogUsed] = 0;
}

static void CeLogEffects(const CeEffect *fx, int n, int person) {
    if (!gCeLogging) return;
    int written = 0;
    ++gCeEnglish;
    for (int k = 0; k < n; ++k) {
        wchar_t line[CE_LINE_CAP + 1];
        CeEffectLine(fx[k], person, line, CE_LINE_CAP + 1);   // the amounts are drawn already (CeLinesFor)
        if (!line[0]) continue;
        CeLogAdd("Effect", line);
        if ((fx[k].code == CE_PRESENTATION || fx[k].code == CE_SEX_CHANGE) && fx[k].b < 0) CeLogAdd("Why", CePresentationWhy(fx[k].b));
        ++written;
    }
    if (!written) CeLogAdd("Effect", L"(no effect)");
    --gCeEnglish;
    gCeLogEffects += written ? written : 1;
}

// A gender presentation, a sex change, a hairstyle, a like, a dislike or an age is made first, so the Family History says
// what was made (b, or made, 1; or why it was not: CE_REFUSED_*). The popup is one page (the owner, 2026-12-14: "one popup only"): its line was written before the
// click, as the change could be made then (CePresentationReady), so only a change that fails as it is made (its file
// not written) differs from it, and the Family History says so, and why.
static void CeApplyAll(const CeEffect *fx, int n, int person) {
    CeEffect made[CE_MAX_EFFECTS];
    if (n > CE_MAX_EFFECTS) n = CE_MAX_EFFECTS;
    for (int k = 0; k < n; ++k) {
        made[k] = fx[k];
        if ((made[k].code == CE_PRESENTATION || made[k].code == CE_SEX_CHANGE) && !made[k].b) {
            int done = made[k].code == CE_SEX_CHANGE ? CeSexChangeMake(person) : CePresentationMake(person, made[k].a);
            made[k].b = done == 1 ? 1 : done == 0 ? CE_REFUSED_FILE : CE_REFUSED_NOT_READY;
        }
        if (CeMadeHere(made[k].code) && !made[k].made) made[k].made = CePersonMake(made[k], person);
        if (made[k].code == CE_HAIR && !made[k].b) made[k].b = CeHairMake(person) ? 1 : CE_REFUSED_NOT_READY;
    }
    CeLogEffects(made, n, person);
    for (int k = 0; k < n; ++k) CeApply(made[k], person);
}

// The event's record in the Family History log (vf2history_b200.dll, when it is loaded; else nothing): kind 0 a Popup
// Event, 1 an Email Event, 2 a player's own Custom Event; the English title; the choice (-1: none, or the lines hold
// it); the person; the lines gathered while it played (an event that made no effect line says "(no effect)").
typedef void (__cdecl *HistoryAddedExFn)(int kind, const char *title, int choice, int slot, const char *lines);
#ifdef B200CUSTOMEVENTS_TEST
static HistoryAddedExFn gTestHistory;   // the harness's stand-in for the Family History DLL
#endif
static HistoryAddedExFn CeHistoryEx() {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestHistory) return gTestHistory;
#endif
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    return history ? (HistoryAddedExFn)GetProcAddress(history, "B200History_AddedEventEx") : 0;
}

static bool CeLogEvent(int kind, const wchar_t *title, int choice, int person) {
    HistoryAddedExFn added = CeHistoryEx();
    if (!added) return false;
    if (!gCeLogEffects) {                        // it made no effect at all: said so
        bool was = gCeLogging;
        gCeLogging = true;
        CeLogAdd("Effect", L"(no effect)");
        gCeLogging = was;
    }
    char text[512];
    if (!WideCharToMultiByte(CP_UTF8, 0, title ? title : L"", -1, text, (int)sizeof(text), 0, 0)) text[0] = 0;
    added(kind, text, choice, person, gCeLog);
    return true;
}

static bool CeEndsNoEffect(const wchar_t *s) {
    const wchar_t *english = TRN(L"(no effect)");
    const wchar_t *marks[2] = { english, TRW(english) };   // as written, and as translated
    size_t n = wcslen(s);
    while (n && (s[n - 1] == L' ' || s[n - 1] == L'\n' || s[n - 1] == L'\r')) --n;
    for (const wchar_t *m : marks) {
        size_t k = wcslen(m);
        if (k && n >= k && wcsncmp(s + n - k, m, k) == 0) return true;
    }
    return false;
}

// An outcome's effects, drawn: the copy CeResultText's lines were written from, made by CeApplyAll as they say.
struct CeDrawn { int count; CeEffect fx[CE_MAX_EFFECTS]; };
static bool CeTrayFree();   // More Events' own question (below)

// The answer when no outcome of it can come (a choice with no outcome, or every If: not true and nothing else left:
// the patcher keeps such an event out, so only a file it did not check can hold one): nothing is made, the event
// ends, and the popup says "(no effect)" -- never a popup that closes with nothing said.
static const CeOutcome kCeNoOutcome = { 1, -1, 0, (wchar_t *)L"", 0, 0 };

// Outcome `o`'s result as shown: `words` (its Result text, already translated for More Events), then a line for each
// effect, or "(no effect)" when it changes nothing and ends the event (`ends`). `drawn` gets its effects with every
// amount drawn, for CeApplyAll once the choice is made. Empty: nothing to show (no Result text, no effect, and the
// event goes on to its next page). A new string the caller frees, as long as all of it (a Result may be 20,000
// letters: nothing here has a fixed size); 0 only when memory runs out.
static wchar_t *CeResultText(const CeOutcome &o, const wchar_t *words, int person, bool ends, CeDrawn &drawn) {
    drawn.count = 0;
    for (int k = 0; k < o.effectCount && k < CE_MAX_EFFECTS; ++k) {
        CeEffect x = o.effects[k];
        // a player's collectible and tray item are More Events' own; with no free place in the tray, nothing changes
        if (x.code == CE_GIVE_TRAY_ITEM && !CeTrayFree()) continue;
        if (x.code == CE_GIVE_COLLECTIBLE) x.code = ME_COLLECTIBLE;
        else if (x.code == CE_GIVE_TRAY_ITEM) x.code = ME_TRAY_ITEM;
        drawn.fx[drawn.count++] = x;
    }
    wchar_t *lines = CeLinesFor(drawn.fx, drawn.count, person);
    if (!words) words = L"";
    const wchar_t *tail = lines ? lines : ends && !CeEndsNoEffect(words) ? TRW(L"(no effect)") : L"";
    size_t w = wcslen(words), t = wcslen(tail);
    wchar_t *text = (wchar_t *)malloc((w + 2 + t + 1) * sizeof(wchar_t));
    if (text) {
        memcpy(text, words, w * sizeof(wchar_t));
        size_t at = w;
        if (t && w) { text[at++] = L'\n'; text[at++] = L'\n'; }
        memcpy(text + at, tail, t * sizeof(wchar_t));
        text[at + t] = 0;
    }
    free(lines);
    return text;
}

// A page with only OK (no labelled choice) and its result: the result under the page's text, after a blank line, so
// the whole event is ONE popup (the owner, 2026-12-08: "all this should be in a single popup, with scrollbars ... no
// matter if email or popup event"; VV's one popup). A new string the caller frees; 0 when there is no result (or
// memory runs out: the caller then shows the result after the text, as before).
static wchar_t *CeWithResult(const wchar_t *text, const wchar_t *result) {
    if (!text || !result || !result[0]) return 0;
    size_t t = wcslen(text), r = wcslen(result);
    wchar_t *joined = (wchar_t *)malloc((t + 2 + r + 1) * sizeof(wchar_t));
    if (!joined) return 0;
    memcpy(joined, text, t * sizeof(wchar_t));
    joined[t] = L'\n';
    joined[t + 1] = L'\n';
    memcpy(joined + t + 2, result, (r + 1) * sizeof(wchar_t));
    return joined;
}

// ---- the event's popup: the title, a scrolling text box, up to four choice buttons (or one OK)
enum { ID_CE_TEXT = 860, ID_CE_CHOICE1, ID_CE_CHOICE2, ID_CE_CHOICE3, ID_CE_CHOICE4, ID_CE_LIST, ID_CE_PLAY,
       ID_CE_NOTE };
struct CePopup { const wchar_t *title; const wchar_t *text; const CePage *page; };   // page 0: only OK

static INT_PTR CALLBACK CePopupProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG: {
        const CePopup *p = (const CePopup *)lp;
        SetWindowTextW(dlg, p->title);
        SetDlgItemTextW(dlg, ID_CE_TEXT, p->text);
        int choices = p->page ? p->page->choiceCount : 0;
        bool labelled = choices > 0 && p->page->choices[0].label[0];
        for (int k = 0; k < 4; ++k) {
            HWND b = GetDlgItem(dlg, ID_CE_CHOICE1 + k);
            if (labelled && k < choices) SetWindowTextW(b, p->page->choices[k].label);
            else ShowWindow(b, SW_HIDE);
        }
        ShowWindow(GetDlgItem(dlg, IDOK), labelled ? SW_HIDE : SW_SHOW);
        SetFocus(GetDlgItem(dlg, labelled ? ID_CE_CHOICE1 : IDOK));
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return FALSE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) >= ID_CE_CHOICE1 && LOWORD(wp) <= ID_CE_CHOICE4) EndDialog(dlg, LOWORD(wp) - ID_CE_CHOICE1);
        else if (LOWORD(wp) == IDOK && IsWindowVisible(GetDlgItem(dlg, IDOK))) EndDialog(dlg, 0);
        return TRUE;
    case WM_CLOSE:
        if (IsWindowVisible(GetDlgItem(dlg, IDOK))) EndDialog(dlg, 0);   // a question waits for its answer
        return TRUE;
    }
    return FALSE;
}

static Template &CustomEventPopupTemplate() {
    static Template t;
    t.Begin(TRW(L"Custom Event"), 320, 250);
    // The text box scrolls (Scrolling Popups): any amount of text, never cut.
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 300, 150,
           ID_CE_TEXT, L"");
    for (int k = 0; k < 4; ++k)
        t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 166 + 18 * k, 300, 16, ID_CE_CHOICE1 + k, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 235, 228, 75, 16, IDOK, TRW(L"Close"));
    return t;
}

#ifdef B200CUSTOMEVENTS_TEST
// The test harness answers the popups itself (no window): the shown title and text, and the choice it makes.
static int (*gTestPopup)(const wchar_t *title, const wchar_t *text, const CePage *page);
#endif

// This DLL's own window: only with an executable older than host version 3 (no in-game popup), or when the game could
// not make its dialog.
static int CeShowPopup(const wchar_t *title, const wchar_t *text, int person, const CePage *page) {
    wchar_t *shown = gMeFill ? MeFill(text, person) : CeWithName(text, person);
    CePopup p = { title, shown ? shown : text, page };
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestPopup) { int pick = gTestPopup(title, p.text, page); free(shown); return pick; }
#endif
    LeaveFullscreen windowed;
    INT_PTR r = DialogBoxIndirectParamW(gModule, CustomEventPopupTemplate().Get(), GetActiveWindow(), CePopupProc, (LPARAM)&p);
    free(shown);
    return r < 0 ? 0 : (int)r;
}

// ---- the event in the game's own popup (the Virtual Villagers patcher's way: native/vvfp_more_island_events and
// native/shared/one_popup.h show a new island event in the game's own island-event dialog, its whole text, its choices
// and then the chosen one's result in that same popup; the executable does it here with CIslandEventDialog)
static bool MeUnicodeText();

// A text as the game draws it: placeholders filled, "\r\n" as "\n", UTF-8 with the Unicode settings, else
// Windows-1252. A new string the caller frees.
static char *CeGameText(const wchar_t *text, int person) {
    wchar_t *filled = gMeFill ? MeFill(text ? text : L"", person) : CeWithName(text ? text : L"", person);
    const wchar_t *from = filled ? filled : (text ? text : L"");
    size_t n = wcslen(from);
    wchar_t *plain = (wchar_t *)malloc((n + 1) * sizeof(wchar_t));
    char *out = 0;
    if (plain) {
        size_t m = 0;
        for (size_t i = 0; i < n; ++i)
            if (from[i] != L'\r') plain[m++] = from[i];
        plain[m] = 0;
        UINT page = MeUnicodeText() ? CP_UTF8 : 1252;
        int bytes = WideCharToMultiByte(page, 0, plain, -1, 0, 0, 0, 0);
        out = bytes > 0 ? (char *)malloc((size_t)bytes) : 0;
        if (out && WideCharToMultiByte(page, 0, plain, -1, out, bytes, 0, 0) <= 0) out[0] = 0;
        free(plain);
    }
    free(filled);
    return out;
}

#ifdef B200CUSTOMEVENTS_TEST
// The test harness sees what the game's popup would get (title, text, the choices and their results, the person, the
// e-mail look) and answers it.
static int (*gTestGamePopup)(const VF2CustomEventsPopup *popup);
#endif

static const int CE_NOT_SHOWN = -2;   // CeAsk: the game's popup could not show it (nothing happened)
// CeAsk: the question was shown but never answered (the game window was closed while it was up; the executable's
// popup says -3): no choice's effects are made, and the event was shown (the VV-to-VF porting audit, 2026-12-10)
static const int CE_UNANSWERED = -3;

static int CeAnswersKeys(const VF2CustomEventsPopup &p);
static int CeAnswersInOne(const VF2CustomEventsPopup &question, int count, const char *const *labels);

// One popup: its text, up to four choices and each one's result. With the game's popup (host version 3) all of it
// is one popup (the result replaces the text after the click, as in the game's own events); without it, this DLL's
// window asks and then shows the result in a second window, as before. The choice made (0 with no choices).
static int CeAskFour(const wchar_t *title, const wchar_t *text, int person, bool email, int count,
                     const wchar_t *const *labels, const wchar_t *const *results) {
    if (count < 0) count = 0;
    if (count > CE_POPUP_CHOICES) count = CE_POPUP_CHOICES;
    bool game = gHost && gHost->version >= 3 && gHost->popup;
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestGamePopup) game = true;
#endif
    if (game) {
        VF2CustomEventsPopup p;
        memset(&p, 0, sizeof(p));
        p.size = (int)sizeof(p);
        p.email = email ? 1 : 0;
        p.person = person;
        char *owned[2 + 2 * CE_MAX_CHOICES] = { 0 };
        owned[0] = CeGameText(title, -1);
        owned[1] = CeGameText(text, person);
        bool ok = owned[0] && owned[1];
        for (int k = 0; k < count && ok; ++k) {
            owned[2 + k] = CeGameText(labels[k], person);
            owned[2 + CE_MAX_CHOICES + k] = CeGameText(results && results[k] ? results[k] : L"", person);
            ok = owned[2 + k] && owned[2 + CE_MAX_CHOICES + k];
        }
        int pick = -1;
        if (ok) {
            p.title = owned[0];
            p.text = owned[1];
            p.choices = count;
            for (int k = 0; k < count; ++k) { p.labels[k] = owned[2 + k]; p.results[k] = owned[2 + CE_MAX_CHOICES + k]; }
#ifdef B200CUSTOMEVENTS_TEST
            if (gTestGamePopup) pick = gTestGamePopup(&p);
            else
#endif
            pick = CeAnswersKeys(p);
        }
        for (int k = 0; k < 2 + 2 * CE_MAX_CHOICES; ++k) free(owned[k]);
        if (pick >= 0) return count ? (pick < count ? pick : 0) : 0;
        if (pick == CE_UNANSWERED && count > 0) return CE_UNANSWERED;
        // The owner's rule: every event is drawn in the game's own fonts, never a Windows font. With the game's popup
        // (host version 3) an event it could not show is not shown at all (CE_NOT_SHOWN): the caller makes none of
        // its effects, and the executable gives the money back or lets the game's own event come.
        return CE_NOT_SHOWN;
    }
    // An older executable (host version 1 or 2) only: this DLL's window, the question, then the chosen one's result.
    CeChoice choices[CE_MAX_CHOICES];
    wchar_t *filled[CE_MAX_CHOICES] = { 0 };
    for (int k = 0; k < count; ++k) {
        filled[k] = gMeFill ? MeFill(labels[k], person) : CeWithName(labels[k], person);
        choices[k].label = filled[k] ? filled[k] : (wchar_t *)labels[k];
        choices[k].outcomeCount = 0;
        choices[k].outcomes = 0;
    }
    CePage page = { (wchar_t *)text, count, choices };
    int pick = CeShowPopup(title, text, person, count ? &page : 0);
    for (int k = 0; k < count; ++k) free(filled[k]);
    if (pick < 0 || pick >= count) pick = 0;
    if (count && results && results[pick] && results[pick][0]) CeShowPopup(title, results[pick], person, 0);
    return pick;
}

// 5 to 7 answers in one of the game's popups (b200customevents_answers.inc), then the chosen one's result in a second.
// CE_NOT_SHOWN: they do not fit in one.
static int CeAskInOne(const wchar_t *title, const wchar_t *text, int person, bool email, int count,
                      const wchar_t *const *labels, const wchar_t *const *results) {
    char *owned[2 + CE_MAX_CHOICES] = { 0 };
    owned[0] = CeGameText(title, -1);
    owned[1] = CeGameText(text, person);
    bool ok = owned[0] && owned[1];
    for (int k = 0; k < count && ok; ++k) ok = (owned[2 + k] = CeGameText(labels[k], person)) != 0;
    int pick = CE_NOT_SHOWN;
    if (ok) {
        VF2CustomEventsPopup p;
        memset(&p, 0, sizeof(p));
        p.size = (int)sizeof(p);
        p.email = email ? 1 : 0;
        p.person = person;
        p.title = owned[0];
        p.text = owned[1];
        p.choices = CE_POPUP_CHOICES;
        for (int k = 0; k < CE_POPUP_CHOICES; ++k) { p.labels[k] = owned[2 + k]; p.results[k] = ""; }
        pick = CeAnswersInOne(p, count, owned + 2);
    }
    for (int k = 0; k < 2 + CE_MAX_CHOICES; ++k) free(owned[k]);
    if (pick >= 0 && results && results[pick] && results[pick][0]) CeAskFour(title, results[pick], person, email, 0, 0, 0);
    return pick;
}

// One question with up to CE_MAX_CHOICES answers: the choice made (0 with no choices), CE_NOT_SHOWN or CE_UNANSWERED.
// More than the popup's four that do not fit in one go on two: the first three and "More answers...", then the others
// under the same text. A second popup that is not answered, or not shown, is a question not answered.
static int CeAsk(const wchar_t *title, const wchar_t *text, int person, bool email, int count,
                 const wchar_t *const *labels, const wchar_t *const *results) {
    if (count > CE_MAX_CHOICES) count = CE_MAX_CHOICES;
    if (count <= CE_POPUP_CHOICES) return CeAskFour(title, text, person, email, count, labels, results);
    int pick = CeAskInOne(title, text, person, email, count, labels, results);
    if (pick != CE_NOT_SHOWN) return pick;
    const int first = CE_POPUP_CHOICES - 1;
    const wchar_t *names[CE_POPUP_CHOICES], *says[CE_POPUP_CHOICES];
    for (int k = 0; k < first; ++k) { names[k] = labels[k]; says[k] = results ? results[k] : L""; }
    names[first] = TRW(L"More answers...");
    says[first] = TRW(L"(The other answers come next.)");
    pick = CeAskFour(title, text, person, email, CE_POPUP_CHOICES, names, says);
    if (pick != first) return pick;
    pick = CeAskFour(title, text, person, email, count - first, labels + first, results ? results + first : 0);
    return pick < 0 ? CE_UNANSWERED : first + pick;
}

// One of the choice's outcomes whose If: holds now for the event's person (CeConditionHolds), by their chances
// (weights); -1 when it has none. Weights below 1 (never read from a file: the reader refuses them) count as nothing, and with no chance at all
// the first outcome left comes: never a division by 0.
static int CeRollOutcome(const CeChoice &c, int person) {
    if (c.outcomeCount <= 0 || !c.outcomes) return -1;
    long long total = 0;
    int first = -1, last = -1;
    for (int o = 0; o < c.outcomeCount; ++o) {
        if (!CeConditionHolds(c.outcomes[o].condition, person)) continue;
        if (first < 0) first = o;
        last = o;
        if (c.outcomes[o].weight > 0) total += c.outcomes[o].weight;
    }
    if (first < 0) return -1;
    if (total <= 0 || total > 0x7FFFFFFFLL) return first;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < c.outcomeCount; ++o) {
        if (c.outcomes[o].weight <= 0 || !CeConditionHolds(c.outcomes[o].condition, person)) continue;
        roll -= c.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return last;
}

// A family member at home, by this DLL's own random numbers (-1: nobody).
static int CePickPerson() {
    int present[30];
    int n = gHost ? gHost->people(present, 30) : 0;
    return n > 0 ? present[CeRandom((unsigned)n)] : -1;
}

// Pick an Event's price: free with Free and Guaranteed Cheats, else x the Prices slider (PickAnEventCost).
// ---- the list (the Special Upgrades row was bought: the store took its price already)
// The window: the patcher's compiled events and the ones written in the game, the chosen one described beside the
// list, Write a New Event... / Edit... / Delete for the written ones (b200customevents_writer.inc), Play This Event,
// and Cancel (Esc, the X): no event, and the executable gives the money back.
#include "b200customevents_writer.inc"

enum { CE_REFILL = WM_APP + 1 };   // the list again; wp: the event to choose (-1: the first)

// ---- the purchase's questions (the area 1 spec, 2026-12-11: the Virtual Villagers patcher's Custom Island Event)
// Why the last B200CustomEvents_Choose / _ChooseFor picked none (B200CustomEvents_ChooseWhy), for the purchase's record.
enum { CE_WHY_CANCEL = 0, CE_WHY_CANCEL_NONE_LISTED, CE_WHY_NO_WINDOW, CE_WHY_NOT_STARTED, CE_WHY_PRICE_NO,
       CE_WHY_RISK_CANCEL, CE_WHY_FILTERED };
static int gCeChooseWhy;
static int gCePaid = -1;        // what the store took for the row (B200CustomEvents_ChooseFor); -1: an older executable
static bool gCeEditing;         // the library was opened from the Custom Event editor: a pick ends the purchase there

// "$2,000"
static void CeDollars(int v, wchar_t *out, int cap) {
    wchar_t digits[16], text[24];
    int n = 0, k = 0;
    unsigned u = v < 0 ? 0u : (unsigned)v;
    do { digits[n++] = (wchar_t)(L'0' + u % 10); u /= 10; } while (u && n < 15);
    text[k++] = L'$';
    while (n) {
        text[k++] = digits[--n];
        if (n && n % 3 == 0) text[k++] = L',';
    }
    text[k] = 0;
    wcsncpy_s(out, (size_t)cap, text, _TRUNCATE);
}

// The risk question, before a risky event is queued: VV's own box (its caption, OK/Cancel, Cancel the default, on
// top). True: go on.
// `body`: its health or food effects; `family`: one that changes a family member for good (CeEffectForGood); `kills`:
// a health of 0.
static bool CeRiskOk(HWND owner, bool body, bool family, bool kills) {
    CeWide text;
    if (kills) { text.Add(TRW(L"A family member can die in this event.")); text.Add(L"\n"); }
    if (family) text.Add(TRW(L"This event can change a family member or the family for good."));
    if (family && body) text.Add(L"\n");
    if (body) text.Add(TRW(L"This event can lower health or set the food to 0."));
    text.Add(L"\n\n");
    text.Add(TRW(L"Recommended to make a backup of the save. May cause issues with gameplay. Continue at your own "
                 L"risk!"));
    return CeMessageTitled(owner, text.p ? text.p : L"", TRW(L"Custom Event: do at your own risk"),
                           MB_OKCANCEL | MB_DEFBUTTON2 | MB_ICONWARNING | MB_TOPMOST) == IDOK;
}

// The price question, last before the event is queued (the store took the price when the row was bought; Cancel here
// gives it back). Not asked when nothing was charged (Free and Guaranteed Cheats) or by an older executable.
static bool CePriceOk(HWND owner) {
    if (gCePaid <= 0) return true;
    wchar_t dollars[24], text[400];
    CeDollars(gCePaid, dollars, 24);
    _snwprintf_s(text, 400, _TRUNCATE, TRW(L"Do you want to buy Custom Event for %s?\n\nPress OK to confirm, or Cancel."),
                 dollars);
    return CeMessageTitled(owner, text, TRW(L"Custom Event"), MB_OKCANCEL | MB_ICONQUESTION) == IDOK;
}

// The checks in VV's order once an event is picked or queued: the Content Filters (a refusal), the risk, the price.
// True: it goes ahead; false: the purchase ends (gCeChooseWhy says why; the executable gives the money back and logs
// it).
static bool CeConfirm(HWND owner, unsigned filters, bool risky, bool family) {
    if (filters & gContentFilters & CE_FILTER_DEATHS) {
        CeRefuse(owner, TRW(L"Someone can die in this event, and your Content Filters keep deaths out (F01 Child and baby "
                            L"deaths or F03 All deaths in events). Edit it, or untick those filters in the patcher. Your "
                            L"money is given back."));
        gCeChooseWhy = CE_WHY_FILTERED;
        return false;
    }
    if (filters & gContentFilters) {
        CeRefuse(owner, CeFilteredWhy(filters & gContentFilters,
            TRN(L"This event has a Sick effect, and your Content Filters keep sickness out (F08 Serious illness and "
                L"medical emergencies). Edit it, or untick that filter in the patcher. Your money is given back."),
            TRN(L"This event has a Presentation, Sex change or New hairstyle effect, and your Content Filters keep lasting changes to "
                L"a villager out (F27 Lasting changes to a villager). Edit it, or untick that filter in the patcher. "
                L"Your money is given back."),
            TRN(L"This event has a Sick effect and a Presentation, Sex change or New hairstyle effect, and your Content Filters keep both out (F08 "
                L"Serious illness and medical emergencies, F27 Lasting changes to a villager). Edit it, or untick "
                L"those filters in the patcher. Your money is given back.")));
        gCeChooseWhy = CE_WHY_FILTERED;
        return false;
    }
    if ((risky || family) && !CeRiskOk(owner, risky, family, (filters & CE_FILTER_DEATHS) != 0)) { gCeChooseWhy = CE_WHY_RISK_CANCEL; return false; }
    if (!CePriceOk(owner)) { gCeChooseWhy = CE_WHY_PRICE_NO; return false; }
    return true;
}

// The family member each queued event shows (the editor's "Family member in the picture:"), by the event's
// fingerprint and the family's name, kept in memory until it plays: a slot, and the name it had (another member in that
// slot: Random). Every bought event has its entry, Random (-1) too, so the same event bought twice plays each with its
// own: a family's waiting events play in the order they were bought. At most 32 wait at once.
struct CeWho { int check, family, slot; wchar_t name[64]; };
static CeWho gCeWho[32];
static int gCeWhoNext;          // the oldest entry, the next one written
static CeWho *gCeWhoNew;        // the last purchase's, until it is queued (B200CustomEvents_Said)
static int CeFingerprint(const wchar_t *title, const wchar_t *text);

static int CeWhoFamily() {
    unsigned h = 2166136261u;
    for (const char *s = MeHasFamilyName() ? gHost->familyName() : 0; s && *s; ++s) {
        h ^= (unsigned char)*s;
        h *= 16777619u;
    }
    return (int)h;
}

static void CeKeepWho(int index, int slot) {
    if (index < 0 || index >= gCustomEventCount) return;
    const CeEvent &e = gCustomEvents[index];
    CeWho &w = gCeWho[gCeWhoNext];
    gCeWhoNext = (gCeWhoNext + 1) % 32;
    gCeWhoNew = &w;
    w.check = CeFingerprint(e.title, e.pageCount > 0 ? e.pages[0].text : L"");
    w.family = CeWhoFamily();
    w.slot = slot;
    w.name[0] = 0;
    if (slot >= 0) PersonName(slot, w.name, 64);
}

// `slot` when it is still at home under that name, else -1.
static int CeStillHome(int slot, const wchar_t *name) {
    int slots[30];
    int n = slot >= 0 && gHost ? gHost->people(slots, 30) : 0;
    wchar_t now[64];
    for (int i = 0; i < n && i < 30; ++i)
        if (slots[i] == slot && !wcscmp(PersonName(slot, now, 64), name)) return slot;
    return -1;
}

// The member picked for event `index` when still at home under the same name (that pick is used up), else -1.
static int CeTakeWho(int index) {
    if (index < 0 || index >= gCustomEventCount) return -1;
    const CeEvent &e = gCustomEvents[index];
    int check = CeFingerprint(e.title, e.pageCount > 0 ? e.pages[0].text : L"");
    int family = CeWhoFamily();
    for (int k = 0; k < 32; ++k) {
        CeWho &w = gCeWho[(gCeWhoNext + k) % 32];       // the one bought first
        if (!w.check || w.check != check || w.family != family) continue;
        w.check = 0;
        return CeStillHome(w.slot, w.name);
    }
    return -1;
}

// An e-mail event's carrying (b200customevents_mail.inc).
static bool CeMailCan(HWND owner);                  // one can be queued now; if not, why was said
static bool CeMailBuy(int index, int paid);         // the event just chosen is kept in mail.dat
static wchar_t *CeMailText(const CeEvent &ev, const wchar_t *text);

// The library's "Not offered:" note: one line "<file or event>: <why>" for each event that cannot be played now (an
// event two Content Filters keep out has a line for each: F08 its Sick effect, F27 its Presentation effect).
static void CeNotOffered(CeWide &w) {
    w.Add(TRW(L"Not offered:"));
    int lines = 0;
    for (int i = 0; i < gCustomEventCount; ++i) {
        const unsigned blocked = CeEventFilters(gCustomEvents[i]) & gContentFilters;
        for (int f = 0; f < 3; ++f) {
            if (!(blocked & (f == 0 ? (unsigned)CE_FILTER_F08 : f == 1 ? (unsigned)CE_FILTER_F27 : (unsigned)CE_FILTER_DEATHS)))
                continue;
            w.Add(L"\r\n");
            w.Add(gCustomEvents[i].title);
            w.Add(L": ");
            w.Add(f == 0 ? TRW(L"your Content Filters keep sickness out (F08 Serious illness and medical emergencies).")
                 : f == 1 ? TRW(L"your Content Filters keep out lasting changes to a villager (F27 Lasting changes to a "
                                L"villager).")
                          : TRW(L"your Content Filters keep deaths out (F01 Child and baby deaths or F03 All deaths in "
                                L"events)."));
            ++lines;
        }
    }
    for (int which = 0; which < 2; ++which) {
        if (!gCeNewer[which]) continue;
        w.Add(L"\r\n");
        w.Add(which == 0 ? L"Custom Events.dat: " : L"Written Events.dat: ");
        w.Add(TRW(L"This event file was written by a newer patcher; update to use it."));
        ++lines;
    }
    if (gCeWrittenDamaged && !gCeNewer[1]) {
        w.Add(L"\r\n");
        w.Add(L"Written Events.dat: ");
        w.Add(TRW(L"part of it could not be read; the events after that part are not listed (a copy of the file is "
                  L"kept beside it before it is next saved)."));
        ++lines;
    }
    if (!lines) { w.Add(L" "); w.Add(TRW(L"none.")); }
}

static int CeListChosenEvent(HWND dlg) {
    HWND list = GetDlgItem(dlg, ID_CE_LIST);
    int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    int index = row >= 0 ? (int)SendMessageW(list, LB_GETITEMDATA, (WPARAM)row, 0) : -1;
    return index >= 0 && index < gCustomEventCount ? index : -1;
}

// The description box and the buttons follow the chosen event.
static void CeListChosen(HWND dlg) {
    int index = CeListChosenEvent(dlg);
    bool written = index >= 0 && gCustomEvents[index].written;
    EnableWindow(GetDlgItem(dlg, ID_CE_EDIT), written);
    EnableWindow(GetDlgItem(dlg, ID_CE_DELETE), written);
    EnableWindow(GetDlgItem(dlg, ID_CE_PLAY), index >= 0);
    CeWide about;
    if (index >= 0) CeDescribe(index, about);
    else about.Add(TRW(L"No events yet. Click Write a New Event... to write one here, or write them in the patcher's "
                       L"Custom Events folder (see the example file there) and click Enable/Disable Patches."));
    SetDlgItemTextW(dlg, ID_CE_ABOUT, about.p ? about.p : L"");
}

static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG:
        SetDlgItemTextW(dlg, ID_CE_NOTE,
            TRW(L"Events from the patcher's Custom Events folder, and events written here (kept on this computer; "
                L"only those can be edited or deleted here). A picked Popup Event comes once the store is closed; an "
                L"Email Event waits on the computer. Cancel plays none."));
        SendMessageW(dlg, CE_REFILL, (WPARAM)-1, 0);
        CeTestStep(dlg, CE_DLG_LIST);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case CE_REFILL: {
        HWND list = GetDlgItem(dlg, ID_CE_LIST);
        SendMessageW(list, WM_SETREDRAW, FALSE, 0);   // filled in one go (200 lines: 19 ms one by one, 2 ms so)
        SendMessageW(list, LB_RESETCONTENT, 0, 0);
        int select = 0;
        for (int i = 0; i < gCustomEventCount; ++i) {
            wchar_t line[CE_LINE_CAP + 1], title[CE_LINE_CAP + 1];
            const CeEvent &e = gCustomEvents[i];
            _snwprintf_s(title, CE_LINE_CAP + 1, _TRUNCATE, L"%s: %s",
                         CeIsEmail(e) ? TRW(L"Email Event") : TRW(L"Popup Event"), e.title ? e.title : L"");
            if (e.written) _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"%s (written in the game)"), title);
            else wcscpy_s(line, CE_LINE_CAP + 1, title);
            if (CeEventFilters(e) & gContentFilters) {
                wcsncat_s(line, CE_LINE_CAP + 1, kCeDash, _TRUNCATE);
                wcsncat_s(line, CE_LINE_CAP + 1, TRW(L"kept out by your Content Filters"), _TRUNCATE);
            }
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
            if (row >= 0) SendMessageW(list, LB_SETITEMDATA, (WPARAM)row, i);
            if (row >= 0 && (int)wp == i) select = row;
        }
        SendMessageW(list, WM_SETREDRAW, TRUE, 0);
        InvalidateRect(list, 0, TRUE);
        SendMessageW(list, LB_SETCURSEL, gCustomEventCount ? (WPARAM)select : (WPARAM)-1, 0);
        CeListWidth(dlg, ID_CE_LIST);
        CeListChosen(dlg);
        CeWide note;
        CeNotOffered(note);
        SetDlgItemTextW(dlg, ID_CE_NOT_OFFERED, note.p ? note.p : L"");
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp), index = CeListChosenEvent(dlg);
        if (id == ID_CE_LIST && HIWORD(wp) == LBN_SELCHANGE) {
            CeListChosen(dlg);
        } else if (id == ID_CE_WRITE) {
            if (CeWrittenCount() >= CE_MAX_WRITTEN) {
                CeRefuse(dlg, TRW(L"At most 200 events can be written here. Delete one first."));
                return TRUE;
            }
            int at = CeRunWriter(dlg, -1);
            if (at >= 0) SendMessageW(dlg, CE_REFILL, (WPARAM)at, 0);
            CeTestStep(dlg, CE_DLG_LIST_BACK);
        } else if (id == ID_CE_EDIT && index >= 0 && gCustomEvents[index].written) {
            int at = CeRunWriter(dlg, index);
            if (at >= 0) SendMessageW(dlg, CE_REFILL, (WPARAM)at, 0);
            CeTestStep(dlg, CE_DLG_LIST_BACK);
        } else if (id == ID_CE_DELETE && index >= 0 && gCustomEvents[index].written) {
            wchar_t question[CE_LINE_CAP + 1];
            _snwprintf_s(question, CE_LINE_CAP + 1, _TRUNCATE,
                         TRW(L"Delete \"%s\"? It is gone for good: this cannot be undone."), gCustomEvents[index].title);
            if (CeMessageTitled(dlg, question, TRW(L"Custom Event"), MB_YESNO | MB_DEFBUTTON2 | MB_ICONWARNING) == IDYES) {
                // the file as it was, kept beside it first (the area 1 spec): "<file>.before delete.bak", over any
                // older copy; no copy, no delete
                if (!CeKeepBeforeDelete())
                    CeRefuse(dlg, TRW(L"A copy of your written events could not be kept in your Documents folder "
                                      L"first, so nothing was deleted."));
                else if (CeCommit(index, 0) == -1)
                    CeRefuse(dlg, TRW(L"The event could not be deleted from your Documents folder, so nothing was "
                                      L"changed."));
                else
                    SendMessageW(dlg, CE_REFILL, (WPARAM)(index < gCustomEventCount ? index : gCustomEventCount - 1), 0);
            }
            CeTestStep(dlg, CE_DLG_LIST_BACK);
        } else if (id == ID_CE_PLAY || id == IDOK || (id == ID_CE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            if (index < 0) return TRUE;
            if (CeIsEmail(gCustomEvents[index]) && !CeMailCan(dlg)) return TRUE;
            // From the Custom Event editor: the purchase's checks in VV's order (a refusal, the risk, the price); a
            // No ends the purchase (1), and the executable gives the money back and logs why.
            if (gCeEditing) {
                EndDialog(dlg, CeConfirm(dlg, CeEventFilters(gCustomEvents[index]), gCustomEvents[index].risky,
                                         CeEventForGood(gCustomEvents[index])) ? 2 + index : 1);
                return TRUE;
            }
            if (const unsigned blocked = CeEventFilters(gCustomEvents[index]) & gContentFilters) {
                CeRefuse(dlg, CeFilteredWhy(blocked,
                    TRN(L"This event has a Sick effect, and your Content Filters keep sickness out (F08 Serious "
                        L"illness and medical emergencies). Edit it, or untick that filter in the patcher."),
                    TRN(L"This event has a Presentation, Sex change or New hairstyle effect, and your Content Filters keep lasting "
                        L"changes to a villager out (F27 Lasting changes to a villager). Edit it, or untick that filter in the "
                        L"patcher."),
                    TRN(L"This event has a Sick effect and a Presentation, Sex change or New hairstyle effect, and your Content Filters keep both "
                        L"out (F08 Serious illness and medical emergencies, F27 Lasting changes to a villager). Edit "
                        L"it, or untick those filters in the patcher.")));
                return TRUE;
            }
            // The Virtual Villagers patcher's rule for risky (never crashing) effects: allowed, at the player's own risk.
            const bool risky = gCustomEvents[index].risky, family = CeEventForGood(gCustomEvents[index]);
            if ((risky || family) && !CeRiskOk(dlg, risky, family, (CeEventFilters(gCustomEvents[index]) & CE_FILTER_DEATHS) != 0)) return TRUE;
            EndDialog(dlg, 2 + index);
        } else if (id == IDCANCEL) {
            EndDialog(dlg, 0);                         // nothing played: the money is given back
        }
        return TRUE;
    }
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &CustomEventsTemplate() {
    static Template t;
    t.Begin(TRW(L"Custom Events"), 460, 276);
    // "Not offered:" (read-only, scrolling), above the list
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER, 10, 10, 440, 32,
           ID_CE_NOT_OFFERED, L"");
    t.Item(LISTBOX, kCeList, 10, 48, 206, 168, ID_CE_LIST, L"");
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER, 224, 48, 226, 168, ID_CE_ABOUT,
           L"");
    t.Item(STATIC, SS_LEFT, 10, 222, 440, 28, ID_CE_NOTE, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 254, 120, 16, ID_CE_WRITE, TRW(L"Write a New Event..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 136, 254, 56, 16, ID_CE_EDIT, TRW(L"Edit..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 198, 254, 56, 16, ID_CE_DELETE, TRW(L"Delete"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 286, 254, 94, 16, ID_CE_PLAY, TRW(L"Play This Event"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 386, 254, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return t;
}

// ---- the Custom Event editor: what the bought row opens first (VV's dialog 302; b200customevents_writer.inc draws it)
static WEvent gCeDraft;            // what was typed, kept between openings until it is queued (VV's draft)
static bool gCeDraftKept;
static int gCeDraftWho = -1;       // its family member (-1 Random)
static int gCeWhoSlots[30], gCeWhoCount;   // the Who list's members, in its order after Random

// A scrolling text in a window of its own, with Close (the "Not in this game..." list, and the editor's help).
static INT_PTR CALLBACK CeTextProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_INITDIALOG:
        SetDlgItemTextW(dlg, ID_CE_ABOUT, (const wchar_t *)lp);
        CeTestStep(dlg, CE_DLG_TEXT);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND:
        if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) EndDialog(dlg, IDOK);
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, IDOK); return TRUE;
    }
    return FALSE;
}

static Template &CeTextTemplate(const wchar_t *caption) {
    static Template t;
    t.Begin(caption, 360, 236);
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL | WS_BORDER, 10, 10, 340, 194, ID_CE_ABOUT,
           L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 286, 212, 64, 16, IDOK, TRW(L"Close"));
    return t;
}

static void CeShowText(HWND owner, const wchar_t *caption, CeWide &text) {
    DialogBoxIndirectParamW(gModule, CeTextTemplate(caption).Get(), owner, CeTextProc, (LPARAM)(text.p ? text.p : L""));
}

// What the Virtual Villagers patcher's Custom Island Event can do that a family's game cannot, and why.
static void CeNotInThisGame(CeWide &w) {
    w.Line(TRW(L"The Virtual Villagers patcher's Custom Island Event can do some things this game cannot:"));
    w.Add(L"\r\n");
    w.Line(TRW(L"- Tech points: this game has none. Prices and gifts are money here (the Money effect)."));
    w.Line(TRW(L"- New villagers: an event cannot add a family member. Family members come only in the game's own "
               L"ways."));
    w.Line(TRW(L"- Disappearances: nobody ever just vanishes. An event can let someone die: the effect Health: set to, "
               L"with 0."));
    w.Line(TRW(L"- Bringing someone back: that is the store's Revive row, not an event."));
    w.Line(TRW(L"- Puzzles, technologies and food sources: this game has none of them."));
    w.Line(TRW(L"- Villager skills: this game has none to raise. Promote moves someone up at work."));
    w.Line(TRW(L"- A new name, an adoption or a child of the couple: only the Virtual Families 1 patcher's events have "
               L"them."));
    w.Line(TRW(L"- Pages that branch: an event written here has one page. Pages are written in the patcher's Custom "
               L"Events folder (see the example file there)."));
}

static void CeEditorHelp(CeWide &w) {
    w.Line(TRW(L"Write your own event here: its title, what the popup says, and up to 7 answers. Each answer can have "
               L"outcomes (each with its chance) and each outcome its effects."));
    w.Add(L"\r\n");
    w.Line(TRW(L"Family member in the picture: Random, or the family member the event is about ({name} in the "
               L"text). Someone who is not at home when it plays is replaced by a random family member."));
    w.Line(TRW(L"From the library...: the events from the patcher's Custom Events folder and the ones written here. "
               L"Play This Event queues that one instead; Edit... and Delete change the written ones."));
    w.Line(TRW(L"Not in this game...: what the Virtual Villagers patcher's events can do that this game cannot."));
    w.Add(L"\r\n");
    w.Line(TRW(L"Queue event: risky events (lowering or setting health, setting the food to 0, changing an age or a sex) ask first, then the price is asked. "
               L"The event is kept on this computer too, and pops up once the store is closed. Cancel, Esc or the "
               L"window's X: nothing is queued, the money is given back, and what you typed waits for the next "
               L"time."));
}

// The family member picked in the editor: a slot, or -1 for Random.
static int CeEditorWho(HWND dlg) {
    int row = (int)SendDlgItemMessageW(dlg, ID_WR_WHO, CB_GETCURSEL, 0, 0);
    return row >= 1 && row <= gCeWhoCount ? gCeWhoSlots[row - 1] : -1;
}

static void CeEditorInit(HWND dlg, CeWriterEdit *s) {
    HWND who = GetDlgItem(dlg, ID_WR_WHO);
    SendMessageW(who, CB_ADDSTRING, 0, (LPARAM)TRW(L"Random"));
    int n = gHost ? gHost->people(gCeWhoSlots, 30) : 0;
    gCeWhoCount = n < 0 ? 0 : n > 30 ? 30 : n;
    int select = 0;
    for (int i = 0; i < gCeWhoCount; ++i) {
        wchar_t name[64];
        PersonName(gCeWhoSlots[i], name, 64);
        SendMessageW(who, CB_ADDSTRING, 0, (LPARAM)(name[0] ? name : TRW(L"someone")));
        if (gCeWhoSlots[i] == s->who) select = i + 1;   // the draft's member, when still at home
    }
    SendMessageW(who, CB_SETCURSEL, (WPARAM)select, 0);
}

// The words typed and the member picked, kept in the draft (the answers are kept as they are made).
static void CeEditorKeep(HWND dlg, CeWriterEdit *s) {
    wchar_t *title = CeControlText(dlg, ID_WR_TITLE), *text = CeControlText(dlg, ID_WR_TEXT);
    if (title && text) {
        free(s->e.title); free(s->e.text);
        s->e.title = title; s->e.text = text;
    } else {
        free(title); free(text);
    }
    CeKeepHeader(dlg, s->e);
    s->who = CeEditorWho(dlg);
}

static void CeNotKept(HWND dlg) {
    CeRefuse(dlg, TRW(L"The event could not be saved in your Documents folder, so it was not queued. Check that the folder "
                      L"can be written to, then click Queue event again."));
}

static void CeEditorCommand(HWND dlg, CeWriterEdit *s, int id) {
    if (id == ID_WR_OMITTED || id == ID_WR_HELP) {
        CeWide text;
        if (id == ID_WR_OMITTED) CeNotInThisGame(text);
        else CeEditorHelp(text);
        CeShowText(dlg, id == ID_WR_OMITTED ? TRW(L"Not in This Game") : TRW(L"Custom Event Help"), text);
        return;
    }
    // From the library...: its Play This Event ends the editor with that event (after the purchase's checks)
    gCeEditing = true;
    INT_PTR picked = DialogBoxIndirectParamW(gModule, CustomEventsTemplate().Get(), dlg, CustomEventsProc, 0);
    gCeEditing = false;
    if (picked >= 2 || picked == 1) {
        CeEditorKeep(dlg, s);
        if (picked >= 2) {
            s->pick = (int)picked - 2;
            CeKeepWho(s->pick, s->who);
            if (CeIsEmail(gCustomEvents[s->pick]) && !CeMailBuy(s->pick, gCePaid)) {
                s->pick = -1;
                CeNotKept(dlg);
                CeTestStep(dlg, CE_DLG_EDITOR_BACK);
                return;
            }
        }
        EndDialog(dlg, picked >= 2 ? IDOK : IDABORT);
    }
    CeTestStep(dlg, CE_DLG_EDITOR_BACK);
}

// Queue event, once the event's words and answers passed the writer's checks: the purchase's checks in VV's order (a
// refusal, the risk, the price), then it is saved with the written events (VF's saving on OK) and queued. True: queued
// (the editor closes). A No ends the purchase (the editor closes; the draft is kept).
static bool CeEditorQueue(HWND dlg, CeWriterEdit *s) {
    if (CeWrittenCount() >= CE_MAX_WRITTEN) {
        CeRefuse(dlg, TRW(L"At most 200 events can be written here. Delete one first (From the library...)."));
        return false;
    }
    if (s->e.email && !CeMailCan(dlg)) return false;
    unsigned filters = 0;
    for (int a = 0; a < s->e.answerCount; ++a)
        for (int o = 0; o < s->e.answers[a].outcomeCount; ++o)
            for (int x = 0; x < s->e.answers[a].outcomes[o].effectCount; ++x)
                filters |= CeEffectFilters(s->e.answers[a].outcomes[o].effects[x]);
    s->who = CeEditorWho(dlg);
    if (!CeConfirm(dlg, filters, WRisky(s->e), WForGood(s->e))) {
        EndDialog(dlg, IDABORT);
        return false;
    }
    int at = CeCommit(-1, &s->e);
    if (at < 0) {
        CeNotKept(dlg);
        return false;
    }
    CeKeepWho(at, s->who);
    if (s->e.email && !CeMailBuy(at, gCePaid)) {
        CeCommit(at, 0);                // clicked again, it is saved again
        CeNotKept(dlg);
        return false;
    }
    s->saved = at;
    return true;
}

// The editor, for a purchase: the event queued or picked (its number + 1), or 0 (gCeChooseWhy says why).
static int CeRunEditor(HWND owner) {
    CeWriterEdit s;
    memset(&s, 0, sizeof(s));
    s.index = -1;
    s.saved = -1;
    s.pick = -1;
    s.purchase = true;
    s.who = gCeDraftWho;
    if (gCeDraftKept) {
        s.e = gCeDraft;                 // the draft moves into the editor
        memset(&gCeDraft, 0, sizeof(gCeDraft));
        gCeDraftKept = false;
    } else {
        s.e.title = CeDup(L"");
        s.e.text = CeDup(L"");
        s.e.subject = CeDup(L"");
        s.e.from = CeDup(L"");
    }
    if (!s.e.title || !s.e.text) { WFreeEvent(s.e); gCeChooseWhy = CE_WHY_NO_WINDOW; return 0; }
    gCeChooseWhy = CE_WHY_CANCEL;
    INT_PTR shown = DialogBoxIndirectParamW(gModule, CeEditorTemplate().Get(), owner, CeWriterProc, (LPARAM)&s);
    if (shown == -1) gCeChooseWhy = CE_WHY_NO_WINDOW;
    if (shown == IDOK && s.saved >= 0) {    // queued: the draft is done
        WFreeEvent(s.e);
        gCeDraftWho = -1;
        return s.saved + 1;
    }
    gCeDraft = s.e;                         // anything else: kept for the next time
    gCeDraftKept = true;
    gCeDraftWho = s.who;
    return shown == IDOK && s.pick >= 0 ? s.pick + 1 : 0;
}

// The picked event, page by page (once the store is closed: the executable delivers it). Each page is one popup: its
// text and choices, then the chosen one's result in the same popup. Each choice's outcome is drawn before the popup
// (so its result can follow the click); only the chosen one's effects are made. A page whose one choice has no label
// shows OK, and its outcome's result, if any, in a popup of its own, as before.
// False when its first page could not be shown (the game's popup refused it): nothing happened then.
// It is logged once it happened (CeLogEvent: a "Custom Event" record with the person, and on each page its number
// when the event has more than one, the choice made and every effect made).
// The choices made, by their button words: "<words>", or on pages "<words>, then <words>" (the area 1 spec). It is the
// record's first line, before the pages' effects.
static CeWide *gCeChoices;
static const wchar_t kCeThen[] = L", then ";   // between two pages' choices (the log is English by design)

static void CeChoiceAdd(const wchar_t *words) {
    if (!gCeChoices) return;
    if (gCeChoices->n) gCeChoices->Add(kCeThen);
    gCeChoices->Add(words);
}

static void CeLogPrepend(const char *label, const wchar_t *value) {
    static char rest[sizeof(gCeLog)];
    int used = gCeLogUsed;
    memcpy(rest, gCeLog, (size_t)used);
    gCeLogUsed = 0;
    gCeLog[0] = 0;
    bool was = gCeLogging;
    gCeLogging = true;
    CeLogAdd(label, value);
    gCeLogging = was;
    int room = (int)sizeof(gCeLog) - 1 - gCeLogUsed;
    if (used > room) used = room;
    memcpy(gCeLog + gCeLogUsed, rest, (size_t)used);
    gCeLogUsed += used;
    gCeLog[gCeLogUsed] = 0;
}

// `email`: in the game's e-mail look, its first page under the letter's head (CeMailText).
static bool PlayCustomPages(const CeEvent &ev, int person, bool email);
static void CeDeathsNow();   // b200customevents_effects.inc
static bool PlayCustomEventFor(int index, int person, bool email) {
    if (index < 0 || index >= gCustomEventCount) return false;
    const CeEvent &ev = gCustomEvents[index];
    if (person < 0) person = CePickPerson();
    CeLogReset();
    CeWide choices;
    gCeChoices = &choices;
    gCeLogging = true;
    bool happened = PlayCustomPages(ev, person, email);
    gCeLogging = false;
    gCeChoices = 0;
    if (happened && choices.p && choices.p[0]) CeLogPrepend("Choice", choices.p);
    if (happened) CeLogEvent(2, ev.title, -1, person);
    CeDeathsNow();
    return happened;
}

// A bought event, now: with the editor's "Family member in the picture:", when still at home.
static bool PlayCustomEvent(int index) { return PlayCustomEventFor(index, CeTakeWho(index), false); }

static bool PlayCustomPages(const CeEvent &ev, int person, bool email) {
    int page = 0;
    const wchar_t *title = CeTitleRow(ev, email);
    for (int steps = 0; page >= 0 && page < ev.pageCount && steps < CE_MAX_PAGES; ++steps) {
        const CePage &p = ev.pages[page];
        int shownPage = page;
        page = -1;
        wchar_t *letter = email && steps == 0 ? CeMailText(ev, p.text) : 0;
        const wchar_t *words = letter ? letter : p.text;
        int count = p.choiceCount < CE_MAX_CHOICES ? p.choiceCount : CE_MAX_CHOICES;
        if (count <= 0) {
            // no choices: the event ends here with nothing changed, and its popup says so as the log does ("(no
            // effect)", never after a text that already ends with it; the VV-to-VF porting audit, 2026-12-10)
            wchar_t *said = CeEndsNoEffect(p.text) ? 0 : CeWithResult(words, TRW(L"(no effect)"));
            int shownNone = CeAsk(title, said ? said : words, person, email, 0, 0, 0);
            free(said);
            free(letter);
            if (shownNone == CE_NOT_SHOWN && steps == 0) return false;
            break;
        }
        bool labelled = p.choices[0].label[0] != 0;
        int outcome[CE_MAX_CHOICES];
        const wchar_t *labels[CE_MAX_CHOICES], *results[CE_MAX_CHOICES];
        // Each choice's result with its effect lines (every amount drawn now, so the line says what is made).
        wchar_t *shown[CE_MAX_CHOICES] = { 0 };
        static CeDrawn drawn[CE_MAX_CHOICES];
        for (int c = 0; c < count; ++c) {
            outcome[c] = CeRollOutcome(p.choices[c], person);
            labels[c] = p.choices[c].label;
            const CeOutcome &o = outcome[c] >= 0 ? p.choices[c].outcomes[outcome[c]] : kCeNoOutcome;
            bool ends = o.next < 0 || o.next >= ev.pageCount || steps + 1 >= CE_MAX_PAGES;
            shown[c] = CeResultText(o, o.result, person, ends, drawn[c]);
            results[c] = shown[c] ? shown[c] : L"";
        }
        // A page with only OK: its result in the same popup, under its text (CeWithResult).
        wchar_t *joined = labelled ? 0 : CeWithResult(words, results[0]);
        int pick = labelled ? CeAsk(title, words, person, email, count, labels, results)
                            : CeAsk(title, joined ? joined : words, person, email, 0, 0, 0);
        if (pick == CE_NOT_SHOWN || pick == CE_UNANSWERED) {   // not shown, or not answered: none of its effects
            free(joined);
            free(letter);
            for (int c = 0; c < count; ++c) free(shown[c]);
            return pick == CE_UNANSWERED || steps > 0;
        }
        if (pick < 0 || pick >= count) pick = 0;
        const CeOutcome &o = outcome[pick] >= 0 ? p.choices[pick].outcomes[outcome[pick]] : kCeNoOutcome;
        if (ev.pageCount > 1) {
            wchar_t number[12];
            _snwprintf_s(number, 12, _TRUNCATE, L"%d", shownPage + 1);
            CeLogAdd("Page", number);
        }
        if (labelled) CeChoiceAdd(labels[pick]);    // the button's own words, never a letter
        if (outcome[pick] < 0) CeLogAdd("Effect", L"No outcome of this answer could come.");
        CeApplyAll(drawn[pick].fx, drawn[pick].count, person);   // each as its line says
        if (!labelled && !joined && results[pick][0]) CeAsk(title, results[pick], person, email, 0, 0, 0);
        free(joined);
        free(letter);
        for (int c = 0; c < count; ++c) free(shown[c]);
        page = o.next;
    }
    return true;
}

// ---------------------------------------------------------------- More Events (src/vf2_more_events.py)
// The owner's 70 new Random Events, the Virtual Villagers patcher's "More Island Events" for this game (and the
// packs' 27, only with Family Event Packs: the Virtual Villagers patcher's Isola Grand Event Collection). They are
// Custom Events' own structures (b200moreevents_data.inc, written by runtime/tools/gen_vf2_more_events.py), shown in
// the same popups with the same effects, and they come in two ways only:
//
//   * NATURALLY (B200CustomEvents_Natural): the executable asks at each natural popup (theMainScene::UpdateScene's
//     FireEvent call) and each opened e-mail (its FireEmailEvent call). The replacement chance (gMeReplacePercent in
//     100: ReplacePercent, 0..100, ME_REPLACE_DEFAULT 30 when missing) is rolled; on a pass one added event of the
//     same kind that
//     can happen now is played, every one of them equally likely. When none can, or the roll fails, the game's own
//     call runs exactly as before, so the game's own events keep their own odds among themselves;
//   * PICK AN EVENT (B200CustomEvents_MoreCount / _MoreLabel / _MorePlay): listed after the game's own events.
//
// Every roll and draw (the roll, the event, the person, an outcome, an amount "5 to 50", the tray item and
// the weather) is CeRandom, this DLL's own numbers: the game's rand() is never called for them. An added event counts
// the game's two event achievements as the game's FireEvent counts a natural one, and the Family History log writes
// it as a Random Event (vf2history_b200.dll's B200History_AddedEvent).
//
// "More Events.ini" beside this DLL (written by the patcher only while More Events and Custom Events are both on):
// [MoreEvents] On=1, Notes=1 with Content Notes, FamilyEventPacks=1 with Family Event Packs, CustomNatural=1 when the
// player's own events join the draw (each weighs its Draw weight:, an added event 1), ReplacePercent=N (the
// replacement chance). Without it, or with a version 1 executable, nothing here happens.

// A More Events text is marked TRN (above): it is translated with TRW where it is shown.

struct MeInfo {
    const wchar_t *title;
    int kind;                    // 1 an Email Event, 2 a Popup Event
    int ageLow, ageHigh;         // the person's age [low, high) in the game's age units (20 a year); -1: no bound
    unsigned needs;              // bit k: src/vf2_more_events.py NEEDS k
    unsigned filters;            // the event's own Content Filters (bit k = F(k+1))
    unsigned outcomeFilters[CE_MAX_CHOICES * CE_MAX_OUTCOMES];   // each outcome's, in choice order
    unsigned char conditions[CE_MAX_CHOICES * CE_MAX_OUTCOMES];  // each outcome's If: (CONDITIONS; 0 none)
    const wchar_t *note;         // "Content note: ..." or 0
    int chosen;                  // {chosen}'s list (src/vf2_more_events.py CHOSEN, ME_CHOSEN_*): 0 none
    CePage *page;
    int pack;                    // 1: a pack event (src/vf2_more_events.py PACKS), only with Family Event Packs
    unsigned kept;               // bit k: outcome k (choice order) whose words fix its money (keeps_its_amount)
};
// More Events 2's mixers (the draft's Part B; src/vf2_more_events.py MIXERS): their pools' lines.
struct MxInfo { const wchar_t *title; int kind; };
// A line's tags (src/vf2_more_events.py MX_TAGS): on a place, a milestone or a piece of news, what it is; on any other
// line, what it needs (MxSuits).
struct MxLine { const wchar_t *text; int ageLow, ageHigh; unsigned filters; int flags; unsigned tags; };
struct MxPlace {
    const wchar_t *name;
    int cost;                    // dollars (the owner's TRIP COST)
    unsigned filters;            // the place's own Content Filters (by the sea, a lake or a pool: F22)
    int activityCount;
    const MxLine *activities;
    MxLine funny;                // its Who: the trip's person (the line names them)
    const wchar_t *souvenir;
    unsigned tags;               // what the place is (a day out, by the sea...): the trip's lines must suit it
};
#define MX_LEN(a) ((int)(sizeof(a) / sizeof((a)[0])))
#include "b200moreevents_data.inc"

// The natural roll and Pick an Event number the events 0..ME_COUNT-1, then the mixers ME_COUNT..+MX_COUNT-1.
enum { ME_ALL = ME_COUNT + MX_COUNT };
static bool MeIsMixer(int i) { return i >= ME_COUNT && i < ME_ALL; }
static int MeKind(int i) { return MeIsMixer(i) ? gMixers[i - ME_COUNT].kind : gMoreEvents[i].kind; }
static const wchar_t *MeTitle(int i) { return MeIsMixer(i) ? gMixers[i - ME_COUNT].title : gMoreEvents[i].title; }

// The executable's version 2 query (VF2CustomEventsQuery): what the game is now. ME_Q_MONEY: the family's money in
// whole dollars (More Events 2's trips are offered only where the family can pay).
// ME_Q_CAREER, ME_Q_MARRIED, ME_Q_CHILD_OF and ME_Q_SPOUSE are not the executable's: this DLL reads them itself
// (MeFact, below).
enum { ME_Q_AGE = 1, ME_Q_GENDER, ME_Q_TV, ME_Q_NIGHT, ME_Q_WEATHER, ME_Q_WEEDS, ME_Q_TRASH, ME_Q_TRAY_FREE, ME_Q_MONEY,
       ME_Q_CAREER, ME_Q_MARRIED, ME_Q_CHILD_OF, ME_Q_SPOUSE };
enum { ME_NEED_TV = 1, ME_NEED_NIGHT, ME_NEED_TWO_PEOPLE, ME_NEED_RAIN_OR_STORM, ME_NEED_SNOW, ME_NEED_NORMAL_OR_SUNNY,
       ME_NEED_CHILD, ME_NEED_JOB, ME_NEED_SPOUSE };   // 7..9: the person's own (what the event's words take for granted)
enum { ME_NEED_SINGLE = 10, ME_NEED_SAME_SEX_SPOUSE = 11 };   // who the event is about: never skipped

static bool gMoreOn, gMoreNotes, gEveryEventCanHappen;
// Family Event Packs (the row family_event_packs, the owner's Q62 of 2026-12-14: "the packs get their own row like
// VV's"; the patcher writes FamilyEventPacks=1 in More Events.ini while it is on): without it every pack event is
// kept out (MeKeptOut), as a ticked Content Filter keeps an event out.
static bool gMePacksOn;
// The replacement chance in 100 (ReadMoreEvents reads it): 0 never replaces, 100 always tries.
static int gMeReplacePercent = ME_REPLACE_DEFAULT;
// "My custom events also come by themselves" (Custom Events' Settings... window; CustomNatural=1, off when missing).
static bool gMeCustomNatural;

// Every Random Event Can Happen (the row every_event_can_happen; the patcher writes EveryEventCanHappen=1 in More
// Events.ini while it is on). An added event then skips its Who: ages and every Needs: but a TV (an event that shows
// the TV needs one) and who the event is about: "single", "a same-sex spouse at home", and "a spouse at home" for an
// event that names the spouse ({spouse}); a package still needs a free tray slot.
static bool MeEveryEventCanHappen(const wchar_t *ini) {
    return GetPrivateProfileIntW(L"MoreEvents", L"EveryEventCanHappen", 0, ini) == 1;
}

static void ReadMoreEvents() {
    gMoreOn = gMoreNotes = gEveryEventCanHappen = false;
    gMePacksOn = gMeCustomNatural = false;
    gMeReplacePercent = ME_REPLACE_DEFAULT;
    wchar_t path[MAX_PATH];
    if (!gHost || gHost->version < 2 || !FolderFile(path, L"More Events.ini")) return;
    gMoreOn = GetPrivateProfileIntW(L"MoreEvents", L"On", 0, path) == 1;
    gMoreNotes = GetPrivateProfileIntW(L"MoreEvents", L"Notes", 0, path) == 1;
    gEveryEventCanHappen = MeEveryEventCanHappen(path);
    gMePacksOn = GetPrivateProfileIntW(L"MoreEvents", L"FamilyEventPacks", 0, path) == 1;
    gMeCustomNatural = GetPrivateProfileIntW(L"MoreEvents", L"CustomNatural", 0, path) == 1;
    // The replacement chance (ReplacePercent), kept to 0..100.
    int percent = (int)GetPrivateProfileIntW(L"MoreEvents", L"ReplacePercent", ME_REPLACE_DEFAULT, path);
    gMeReplacePercent = percent < 0 ? 0 : percent > 100 ? 100 : percent;
}

static bool MeNeeds(const MeInfo &m, int need) { return ((m.needs >> need) & 1u) != 0; }

static bool MeHasEffect(const MeInfo &m, int code) {
    const CePage &p = m.page[0];
    for (int c = 0; c < p.choiceCount; ++c)
        for (int o = 0; o < p.choices[c].outcomeCount; ++o)
            for (int k = 0; k < p.choices[c].outcomes[o].effectCount; ++k)
                if (p.choices[c].outcomes[o].effects[k].code == code) return true;
    return false;
}

static bool CeTrayFree() { return MeCanQuery() && gHost->query(ME_Q_TRAY_FREE, -1) != 0; }

static int MeFirstOutcome(const MeInfo &m, int choice) {   // the choice's first outcome in the flat (choice) order
    int flat = 0;
    for (int c = 0; c < choice; ++c) flat += m.page[0].choices[c].outcomeCount;
    return flat;
}

// An outcome's If: (src/vf2_more_events.py CONDITIONS): the weeds in the yard and the trash in the house now, or
// whether the presentation can be made for the event's person now (5, presentation available, a player's If: too).
enum { ME_IF_HAIR = CE_IF_PRESENTATION + 1 };   // hair available (More Events only)
static bool MeConditionHolds(int condition, int person) {
    if (!condition) return true;
    if (condition == CE_IF_PRESENTATION) return CePresentationReady(person);   // presentation available
    if (condition == ME_IF_HAIR) return CeHairReady(person);                   // another hairstyle can be given
    int weeds = gHost->query(ME_Q_WEEDS, -1), trash = gHost->query(ME_Q_TRASH, -1);
    switch (condition) {
    case 1: return weeds <= 5;                    // at most 5 weeds
    case 2: return weeds > 5;                     // more than 5 weeds
    case 3: return weeds == 0 && trash == 0;      // no weeds and no trash
    case 4: return weeds > 0 || trash > 0;        // weeds or trash
    }
    return false;
}

// A pack event is kept out without Family Event Packs. The ticked Content Filters keep the event out: its own filters,
// or a choice whose every outcome they drop (as src/vf2_custom_events.py apply_filters keeps a custom event out).
static bool MeKeptOut(const MeInfo &m) {
    if (m.pack && !gMePacksOn) return true;      // a pack event without Family Event Packs
    if (m.filters & gContentFilters) return true;
    const CePage &p = m.page[0];
    for (int c = 0; c < p.choiceCount; ++c) {
        bool kept = false;
        for (int o = 0, flat = MeFirstOutcome(m, c); o < p.choices[c].outcomeCount; ++o, ++flat)
            if (!(m.outcomeFilters[flat] & gContentFilters)) kept = true;
        if (!kept) return true;
    }
    return false;
}

// The words fix the money of choice `c`'s outcome `o` (MeInfo.kept; src/vf2_more_events.py keeps_its_amount): its
// button names its price ("Buy Ice Cream for Everyone ($15)") or the event's words name a small amount ("a coin under
// the pillow"), so Random Events Scale With Money leaves it as they say (MeMoneyScaled).
static bool MeKeepsItsAmount(const MeInfo &m, int c, int o) {
    const CePage &p = m.page[0];
    if (c < 0 || c >= p.choiceCount || o < 0 || o >= p.choices[c].outcomeCount) return false;
    int k = o;
    for (int i = 0; i < c; ++i) k += p.choices[i].outcomeCount;
    return k < 32 && ((m.kept >> k) & 1u) != 0;
}

// The dollars the event's dearest choice or outcome takes now (0: none; src/vf2_more_events.py money_needed): each
// loss as it will be made (the Virtual Families 1 patcher's MeCostNow), the amount its words fix (MeKeepsItsAmount)
// as they say and any other grown by Random Events Scale With Money (MeMoneyGrown), so an event the family cannot pay
// for never happens.
static int MeCost(const MeInfo &m) {
    const CePage &p = m.page[0];
    int cost = 0;
    for (int c = 0; c < p.choiceCount; ++c)
        for (int o = 0; o < p.choices[c].outcomeCount; ++o) {
            bool named = MeKeepsItsAmount(m, c, o);
            for (int k = 0; k < p.choices[c].outcomes[o].effectCount; ++k) {
                const CeEffect &f = p.choices[c].outcomes[o].effects[k];
                int least = f.b < f.a ? f.b : f.a;
                if (f.code != CE_MONEY || least >= 0) continue;
                int take = named ? -least : -MeMoneyGrown(least);
                if (take > cost) cost = take;
            }
        }
    return cost;
}

// ---- the person's own: a job, a spouse at home, a child of theirs (what an event's words take for granted)
// Read by this DLL alone, with no executable change. The villager: the host's name(slot) is the member's bio name, in
// the CVillager itself (villager +0x6A54 bio, +0x10 name: VF2CustomEventsName), checked against the member's own slot
// (+0x1BB48) and age (+0x6A54, as ME_Q_AGE). The Family Tree: its address from the Last Names DLL's proven pins
// (b200lastnames_sites.h, every `mov ecx, FamilyTree` there, proved on every matrix executable by
// gen_b200_lastnames_sites.py), only those, read only. Up to 28 Children's extra children: the executable's .vf2kidt
// table, as the Up to 28 Children DLL finds it.
#include "../b200lastnames/b200lastnames_sites.h"

enum { ME_V_BIO = 0x6A54, ME_V_NAME = 0x6A64, ME_V_CAREER = 0x6B8C, ME_V_SLOT = 0x1BB48 };
enum { ME_B_FATHER = 0x34, ME_B_MOTHER = 0x4E, ME_B_HEAD = 0x2C, ME_B_BODY = 0x30, ME_B_FATHER_HEAD = 0x68,
       ME_B_FATHER_BODY = 0x6C, ME_NAME_LEN = 0x19 };
static int MeI32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }

static bool MeHome(int slot) {   // a family member at home (gHost->people)
    int people[30];
    int n = gHost && gHost->people ? gHost->people(people, 30) : 0;
    for (int i = 0; i < n && i < 30; ++i) if (people[i] == slot) return true;
    return false;
}

static const unsigned char *MeVillager(int slot) {
    if (slot < 0 || !MeCanQuery() || !gHost->name || !MeHome(slot)) return 0;
    const char *name = gHost->name(slot);
    if (!name) return 0;
    const unsigned char *v = (const unsigned char *)name - ME_V_NAME;
    if (MeI32(v, ME_V_SLOT) != slot || MeI32(v, ME_V_BIO) != gHost->query(ME_Q_AGE, slot)) return 0;
    return v;
}

// The Family Tree (CFamilyTree), resolved once: every FAMILY_TREE pin found exactly once in the executable's code and
// all naming the same address, else none (and the events that need it never come).
static bool gMeTreeTried;
static unsigned char *gMeTree;

static unsigned MeScan(const unsigned char *base, unsigned size, const LnPin &pin, unsigned *hits) {
    unsigned first = 0;
    if (size < pin.len) return 0;
    for (unsigned pos = 0; pos <= size - pin.len && *hits < 2; ++pos) {
        unsigned i = 0;
        while (i < pin.len && (pin.mask[i] || base[pos + i] == pin.bytes[i])) ++i;
        if (i == pin.len && !(*hits)++) first = (unsigned)(size_t)(base + pos);
    }
    return first;
}

static unsigned char *MeFindTree() {
    HMODULE exe = GetModuleHandleW(0);
    if (!exe) return 0;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    unsigned tree = 0, base = (unsigned)(size_t)exe, size = nt->OptionalHeader.SizeOfImage;
    for (unsigned e = 0; e < sizeof(LN_EVIDENCE) / sizeof(LN_EVIDENCE[0]); ++e) {
        const LnEvidence &ev = LN_EVIDENCE[e];
        if (ev.site != LN_SITE_FAMILY_TREE || ev.kind != 'A') continue;
        unsigned hits = 0, at = 0;
        for (unsigned k = 0; k < nt->FileHeader.NumberOfSections && hits < 2; ++k) {
            if (!(s[k].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
            unsigned len = s[k].Misc.VirtualSize ? s[k].Misc.VirtualSize : s[k].SizeOfRawData;
            unsigned h = 0, found = MeScan((const unsigned char *)exe + s[k].VirtualAddress, len, LN_PINS[ev.pin], &h);
            if (h && !hits) at = found;
            hits += h;
        }
        if (hits != 1) return 0;
        unsigned v = *(const unsigned *)(size_t)(at + ev.offset);
        if (v - base >= size || (tree && tree != v)) return 0;
        tree = v;
    }
    return (unsigned char *)(size_t)tree;
}

// The Family Tree's generations (at +4; 0 with no Family Tree), as Last Names reads them (b200lastnames.cpp
// Generations, RecordOf).
static int MeGenerations() {
    if (!gMeTreeTried) { gMeTreeTried = true; gMeTree = MeFindTree(); }
    if (!gMeTree) return 0;
    int g = MeI32(gMeTree, LN_TREE_GENERATIONS_FIELD);
    return g < 1 || g > (int)LN_TREE_GENERATIONS ? 0 : g;
}

// Generation g's record (1 the first .. the current one: at g * 0x6C8 - 0x6C0, used when its first byte is set), or 0.
static const unsigned char *MeFamilyRecord(int g) {
    if (g < 1 || g > MeGenerations()) return 0;
    const unsigned char *rec = gMeTree + g * LN_FAMILY_RECORD_SIZE - LN_FAMILY_RECORD_BASE;
    return rec[0] ? rec : 0;
}

// The current generation's record (CFamilyTree::GetCurrentFamily), or 0.
static const unsigned char *MeCurrentFamily() { return MeFamilyRecord(MeGenerations()); }

// A recorded parent's slot (place 0 the first, 1 the second; -1 none, or no longer living: ReportDeath writes -1).
static int MeParentSlot(const unsigned char *rec, int place) {
    const unsigned char *peep = rec + (place == 0 ? LN_RECORD_PARENT1 : LN_RECORD_PARENT2);
    return peep[LN_PEEP_VALID] ? MeI32(peep, LN_PEEP_SLOT) : -1;
}

// `slot`'s recorded spouse at home (-1: not one of a recorded couple, or the other is away or gone). Only a recorded
// marriage: the executable's same-sex fallback pair (VF2MarriagePair) also pairs an open or abandoned proposal.
// The Family History DLL (vf2history_b200.dll), when it is loaded: what its log says about the family, for a
// question the Family Tree can no longer answer (its records keep one couple and six children per generation).
static FARPROC MeHistoryExport(const char *name) {
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    return history ? GetProcAddress(history, name) : 0;
}
static FARPROC (*gMeHistory)(const char *name) = MeHistoryExport;   // the tests' harness stands in for the DLL
static FARPROC MeHistory(const char *name) { return gMeHistory(name); }
static const unsigned char *MeVillager(int slot);

// The log's spouse of `slot` (its last "Current spouse of" line, a recorded marriage too) when that one is at home:
// their slot, else -1.
static int MeLoggedSpouseAtHome(int slot) {
    typedef int (__cdecl *SpouseFn)(const char *stored, char *out, int cap);
    typedef int (__cdecl *LogNameFn)(const char *stored, char *out, int cap);
    SpouseFn spouse = (SpouseFn)MeHistory("B200History_LoggedSpouse");
    LogNameFn whole = (LogNameFn)MeHistory("B200History_LogName");
    const unsigned char *v = MeVillager(slot);
    if (!spouse || !whole || !v || !gHost) return -1;
    static char want[4096], name[4096];
    int n = spouse((const char *)v + ME_V_NAME, want, (int)sizeof(want));
    if (n <= 0) return -1;
    int people[30];
    int count = gHost->people(people, 30);
    for (int i = 0; i < count && i < 30; ++i) {
        const unsigned char *o = MeVillager(people[i]);
        if (people[i] == slot || !o) continue;
        int m = whole((const char *)o + ME_V_NAME, name, (int)sizeof(name));
        if (m == n && memcmp(name, want, (size_t)n) == 0) return people[i];
    }
    return -1;
}

static bool MeSameName(const unsigned char *a, const unsigned char *b);

// One of an earlier generation's two recorded parents (place 0 the first, 1 the second) who is still that family
// member at home: the record's slot holds the villager the record names, as the Family History DLL's TreeRole checks
// it (the game never writes -1 into an earlier record for someone it no longer counts: the slot may hold someone
// else by now); else -1.
static int MeRecordedAtHome(const unsigned char *rec, int place) {
    int slot = MeParentSlot(rec, place);
    const unsigned char *v = MeVillager(slot);
    const unsigned char *peep = rec + (place == 0 ? LN_RECORD_PARENT1 : LN_RECORD_PARENT2);
    return v && MeSameName(peep, v + ME_V_NAME) ? slot : -1;
}

// The one rule of needs 9 and 11 and {spouse} (the main PC's ruling; VV keeps no marriage, so it has no such need):
// anyone with a living spouse at home, any generation. The current couple first; then each earlier generation's
// couple (the grandparents who live on with the family after a Next Generation); then, for anyone of no recorded
// couple, the Family History log's "Current spouse of" (when that DLL is loaded).
static int MeSpouseAtHome(int slot) {
    const unsigned char *rec = MeCurrentFamily();
    if (slot < 0) return -1;
    int a = rec ? MeParentSlot(rec, 0) : -1, b = rec ? MeParentSlot(rec, 1) : -1;
    if (a >= 0 && b >= 0 && a != b && (slot == a || slot == b)) {
        int other = slot == a ? b : a;
        return MeHome(other) ? other : -1;
    }
    if (slot == a || slot == b) return -1;   // of the current couple, with no spouse left
    for (int g = MeGenerations() - 1; g >= 1; --g) {
        const unsigned char *old = MeFamilyRecord(g);
        if (!old) continue;
        int p = MeRecordedAtHome(old, 0), q = MeRecordedAtHome(old, 1);
        if (slot == p || slot == q) return p >= 0 && q >= 0 && p != q ? (slot == p ? q : p) : -1;
    }
    return MeLoggedSpouseAtHome(slot);   // of no recorded couple: the log may know their spouse
}

// A child of the current generation: one of the record's six (+0x1B8, 0xD8 apart) or one of Up to 28 Children's.
struct MeKidsTable { unsigned magic, version; int count; int slots[22]; };
static const volatile MeKidsTable *MeExtraChildren() {
    HMODULE exe = GetModuleHandleW(0);
    if (!exe) return 0;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    const volatile MeKidsTable *found = 0;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        if (memcmp(s[i].Name, ".vf2kidt", 8) != 0) continue;
        if (found || s[i].Misc.VirtualSize < sizeof(MeKidsTable)) return 0;
        found = (const volatile MeKidsTable *)((const unsigned char *)exe + s[i].VirtualAddress);
    }
    return found && found->magic == 0x544B3256u && found->version == 1u ? found : 0;
}
static const volatile MeKidsTable *(*gMeExtraChildren)() = MeExtraChildren;

static bool MeGenerationChild(const unsigned char *rec, int slot) {
    int kids = MeI32(rec, LN_RECORD_CHILD_COUNT);
    for (int k = 0; k < kids && k < (int)LN_TREE_CHILDREN; ++k) {
        const unsigned char *peep = rec + LN_RECORD_CHILDREN + k * LN_PEEP_RECORD_SIZE;
        if (peep[LN_PEEP_VALID] && MeI32(peep, LN_PEEP_SLOT) == slot) return true;
    }
    const volatile MeKidsTable *extra = gMeExtraChildren();
    int n = extra ? extra->count : 0;
    for (int i = 0; i < n && i < 22; ++i) if (extra->slots[i] == slot) return true;
    return false;
}

static bool MeSameName(const unsigned char *a, const unsigned char *b) {
    if (!a[0]) return false;
    for (int i = 0; i < ME_NAME_LEN; ++i) {
        if (a[i] != b[i]) return false;
        if (!a[i]) return true;
    }
    return true;
}

// ---- a new hairstyle (CE_HAIR): the Virtual Villagers patcher's "head": "random". Virtual Families 2 has no hair field
// and no dye: the head row (CVillager +0x6A80) is the face and hairstyle, one of the 50 rows of the person's own sex's
// sheets, young and old alike (the store's Change Appearance, b200upgrades_sites.h UP_HEAD_COUNT), so every row fits
// every age. VV's rule (story_graph.inc CGE_APPEARANCE): any row of the game's count but the villager's current one --
// the roll k in 0 .. rows - 2, taken one up from the current row on.
enum { CE_HAIR_ROWS = 50 };
// The rows `now` may change to among `rows` (0: none).
static int CeHairChoices(int rows, int now) { return rows < 1 ? 0 : rows - (now >= 0 && now < rows ? 1 : 0); }
// The row roll `roll` (0 .. CeHairChoices - 1) gives: never `now`.
static int CeHairRow(int now, int roll) { return now >= 0 && roll >= now ? roll + 1 : roll; }
// The looks companions' exports, looked up by name, never loaded (each one off, or an older DLL: skipped quietly).
static FARPROC CeLookExport(const wchar_t *dll, const char *name) {
    HMODULE m = GetModuleHandleW(dll);
    return m ? GetProcAddress(m, name) : 0;
}
static FARPROC (*gCeLook)(const wchar_t *dll, const char *name) = CeLookExport;   // the tests' harness stands in
// If: hair available -- another hairstyle can be given to `person` now: a living family member at home (MeVillager:
// the host's own list, the villager's slot and age checked) with a row other than their own to change to.
static bool CeHairReady(int person) {
    const unsigned char *v = MeVillager(person);
    return v && CeHairChoices(CE_HAIR_ROWS, MeI32(v, LN_VILLAGER_HEAD)) > 0;
}
// The current generation's own Family Tree entries of this person (valid, the slot, the same stored name) get the new
// head, as Change Appearance's SyncTree (b200upgrades.cpp) and Original Looks' Reset to original do.
static void CeHairTree(int slot, const unsigned char *v, int head) {
    unsigned char *rec = (unsigned char *)MeCurrentFamily();
    if (!rec) return;
    int children = MeI32(rec, LN_RECORD_CHILD_COUNT);
    children = children < 0 ? 0 : children > (int)LN_TREE_CHILDREN ? (int)LN_TREE_CHILDREN : children;
    for (int k = 0; k < 2 + children; ++k) {
        unsigned char *peep = k == 0 ? rec + LN_RECORD_PARENT1 : k == 1 ? rec + LN_RECORD_PARENT2
                            : rec + LN_RECORD_CHILDREN + (unsigned)(k - 2) * LN_PEEP_RECORD_SIZE;
        if (!peep[LN_PEEP_VALID] || MeI32(peep, LN_PEEP_SLOT) != slot || !MeSameName(peep, v + ME_V_NAME)) continue;
        *(int *)(peep + LN_PEEP_HEAD) = head;
    }
}
// The new hairstyle, drawn with this DLL's own random numbers (never the game's rand()) and written as the store's
// Change Appearance writes a head (b200upgrades.cpp CommitLook): Original Looks told first (the patcher's change, never
// folded into the original look), then the head and the Family Tree, Revive (its snapshots are keyed by the heir's
// look: B200Revive_HeirLookChanged reads the new one from the Family Tree), Last Names, and the Family History's
// "Appearance changed" record. The body, the head look (vf2headlook_b200.dll) and the skin tone are never touched.
// False: not made (nobody at home, or no other row).
static bool CeHairMake(int person) {
    unsigned char *v = (unsigned char *)MeVillager(person);
    if (!v || !CeHairReady(person)) return false;
    const int oldHead = MeI32(v, LN_VILLAGER_HEAD), oldBody = MeI32(v, LN_VILLAGER_BODY);
    const int sex = MeI32(v, LN_VILLAGER_GENDER);
    const int head = CeHairRow(oldHead, (int)CeRandom((unsigned)CeHairChoices(CE_HAIR_ROWS, oldHead)));
    typedef void (__cdecl *AnnounceFn)(int slot);
    typedef int (__cdecl *ReviveLookFn)(int slot, int oldHead, int oldBody);
    typedef int (__cdecl *LastLookFn)(const unsigned char *villager, int oldHead, int oldBody);
    typedef void (__cdecl *HistLookFn)(int, int, int, int, int, int, int, const char *);
    if (AnnounceFn announce = (AnnounceFn)gCeLook(L"vf2origlook_b200.dll", "B200OrigLook_PatcherChange"))
        announce(person);
    *(int *)(v + LN_VILLAGER_HEAD) = head;
    CeHairTree(person, v, head);
    if (ReviveLookFn revive = (ReviveLookFn)gCeLook(L"vf2revive_b200.dll", "B200Revive_HeirLookChanged"))
        revive(person, oldHead, oldBody);
    if (LastLookFn last = (LastLookFn)gCeLook(L"vf2lastnames_b200.dll", "B200LastNames_LookChanged"))
        last(v, oldHead, oldBody);
    if (HistLookFn changed = (HistLookFn)gCeLook(L"vf2history_b200.dll", "B200History_AppearanceChanged"))
        changed(person, oldHead, oldBody, head, oldBody, sex, sex, gMePlaying ? LOG_TEXT("Random Event") : LOG_TEXT("Custom Event"));
    return true;
}

// `child` is `parent`'s own: the Family Tree lists it as a child of the current generation and the parent as one of
// that generation's two (an adopted child has no parent names: SpawnSpecificPeep, then AddOffspring); or one of its
// two parents' names (bio +0x34, +0x4E) is the parent's; or its first parent is the constant "Joey" (every born
// child: the try-for-a-baby step's) and the parent is the one whose head and body the step passed (bio +0x68, +0x6C),
// or the mother's recorded spouse.
static bool MeChildOf(int child, int parent) {
    const unsigned char *cv = MeVillager(child), *pv = MeVillager(parent);
    if (!cv || !pv || child == parent) return false;
    const unsigned char *rec = MeCurrentFamily();
    if (rec && (MeParentSlot(rec, 0) == parent || MeParentSlot(rec, 1) == parent) && MeGenerationChild(rec, child))
        return true;
    const unsigned char *c = cv + ME_V_BIO, *p = pv + ME_V_BIO;
    if (MeSameName(c + ME_B_FATHER, p + 0x10) || MeSameName(c + ME_B_MOTHER, p + 0x10)) return true;
    static const unsigned char joey[5] = { 0x4A, 0x6F, 0x65, 0x79, 0 };   // "Joey"
    if (MeSameName(c + ME_B_FATHER, joey)) {
        if (MeI32(c, ME_B_FATHER_HEAD) == MeI32(p, ME_B_HEAD) && MeI32(c, ME_B_FATHER_BODY) == MeI32(p, ME_B_BODY))
            return true;
        const unsigned char *sv = MeVillager(MeSpouseAtHome(parent));
        if (sv && MeSameName(c + ME_B_MOTHER, sv + ME_V_NAME)) return true;
    }
    // Else the Family History log's Birth records: the child's own, naming the parent as its mother or father.
    typedef int (__cdecl *ParentFn)(const char *child, const char *parent);
    ParentFn logged = (ParentFn)MeHistory("B200History_LoggedParent");
    return logged && logged((const char *)cv + ME_V_NAME, (const char *)pv + ME_V_NAME) == 1;
}

// ME_Q_CAREER: CVillagerSkills::CareerType (villager +0x6B8C: -1 none 0; up to 0x25 1; up to 0x5E 2; else 3).
// ME_Q_MARRIED: 1 with a spouse at home (MeSpouseAtHome: a couple of any generation). ME_Q_CHILD_OF (slot = child | parent << 8).
// ME_Q_SPOUSE: that spouse's slot (MeSpouseAtHome), -1 none.
static int __cdecl MeFactFromGame(int what, int slot) {
    if (what == ME_Q_CAREER) {
        const unsigned char *v = MeVillager(slot);
        if (!v) return -1;
        int c = MeI32(v, ME_V_CAREER);
        return c == -1 ? 0 : c <= 0x25 ? 1 : c <= 0x5E ? 2 : 3;
    }
    if (what == ME_Q_MARRIED) return MeVillager(slot) && MeSpouseAtHome(slot) >= 0 ? 1 : 0;
    if (what == ME_Q_SPOUSE) return MeVillager(slot) ? MeSpouseAtHome(slot) : -1;
    if (what == ME_Q_CHILD_OF) return MeChildOf(slot & 0xFF, slot >> 8) ? 1 : 0;
    return 0;
}
static int (__cdecl *gMeFact)(int what, int slot) = MeFactFromGame;

// A family member with a career (who a promotion reaches: the executable's effect 10).
// A version-1 host has no question to ask: the career check is skipped (the line names the person; the game's own
// promotion still reaches only those with a career).
static bool CeHasCareer(int slot) { return !MeCanQuery() || gMeFact(ME_Q_CAREER, slot) > 0; }

// A child of the person's own at home, 5 or more (old enough to make a card) and under 19 (a child or teen).
static bool MeHasOwnChild(int person, const int *people, int n) {
    for (int i = 0; i < n; ++i) {
        if (people[i] == person) continue;
        int age = gHost->query(ME_Q_AGE, people[i]);
        if (age >= 100 && age < 380 && gMeFact(ME_Q_CHILD_OF, people[i] | (person << 8)) == 1) return true;
    }
    return false;
}

// The spouse at home MeSpouseAtHome finds: a Family Tree couple record of any generation, which holds a same-sex
// marriage too (the executable's Accept finalization writes it through CFamilyTree::UpdateParents once its same-sex
// pair is resolved: patch_marriage_finalization_for_same_sex), else the Family History log's "Current spouse of".
// Never the executable's same-sex fallback pair, which also pairs a proposal never accepted. -1: none at home.
static int MeSpouse(int person) {
    if (person < 0 || !MeCanQuery()) return -1;
    int s = gMeFact(ME_Q_SPOUSE, person);
    return s >= 0 && s != person ? s : -1;
}

// "single": an adult (19 or more) with no current spouse. Never someone married, so a crush is never an affair.
static bool MeSingle(int person) { return gHost->query(ME_Q_AGE, person) >= 380 && MeSpouse(person) < 0; }

// "a same-sex spouse at home": the spouse is at home and both RECORDED sex fields (+0x6A58, ME_Q_GENDER: the sex the
// pronouns follow) are the same; never the gender presentation (vf2gender_b200.dll's look).
static bool MeSameSexSpouse(int person) {
    int s = MeSpouse(person);
    if (s < 0) return false;
    int mine = gHost->query(ME_Q_GENDER, person), theirs = gHost->query(ME_Q_GENDER, s);
    return mine >= 0 && mine == theirs;
}

// The event names the person's spouse: {spouse} in its text, a choice or a result, or its new name is of the spouse's
// sex (the spouse chooses it: Chosen: the spouse's sex).
enum { ME_CHOSEN_SAME = 1, ME_CHOSEN_OTHER, ME_CHOSEN_SPOUSE, ME_CHOSEN_EITHER };
static bool MeUsesSpouse(const MeInfo &m) {
    if (m.chosen == ME_CHOSEN_SPOUSE) return true;
    const CePage &p = m.page[0];
    if (p.text && wcsstr(p.text, L"{spouse}")) return true;
    for (int c = 0; c < p.choiceCount; ++c) {
        if (p.choices[c].label && wcsstr(p.choices[c].label, L"{spouse}")) return true;
        for (int o = 0; o < p.choices[c].outcomeCount; ++o) {
            const wchar_t *result = p.choices[c].outcomes[o].result;
            if (result && wcsstr(result, L"{spouse}")) return true;
        }
    }
    return false;
}

// What the event is about and its words take for granted about the person (src/vf2_more_events.py NEEDS 7..11).
// With Every Random Event Can Happen (`every`) only who the event is about is kept: "single", "a same-sex spouse at
// home", and "a spouse at home" when the event names the spouse ({spouse} always has someone to name).
static bool MePersonNeedsHold(const MeInfo &m, int person, const int *people, int n, bool every) {
    if (MeNeeds(m, ME_NEED_SINGLE) && !MeSingle(person)) return false;
    if (MeNeeds(m, ME_NEED_SAME_SEX_SPOUSE) && !MeSameSexSpouse(person)) return false;
    if (MeNeeds(m, ME_NEED_SPOUSE) && MeUsesSpouse(m) && MeSpouse(person) < 0) return false;
    if (every) return true;
    if (MeNeeds(m, ME_NEED_JOB) && gMeFact(ME_Q_CAREER, person) <= 0) return false;
    if (MeNeeds(m, ME_NEED_SPOUSE) && gMeFact(ME_Q_MARRIED, person) != 1) return false;
    if (MeNeeds(m, ME_NEED_CHILD) && !MeHasOwnChild(person, people, n)) return false;
    return true;
}

// The person an added event picks now (-1: it can't happen now): the Content Filters leave it, its Needs: are met,
// the family can pay what it may take, and a family member at home is of its Who: ages and has what its words take
// for granted (drawn among them).
// Pick an Event's override (the area 1 spec, 2026-12-11, VV's VvfpMoreIslandEventsPickInfoOverride): while it is set,
// only the time of day and the weather are skipped. Everything the event's code needs stays: the Content Filters, a TV,
// the money it may take, a free tray spot, two people when it needs two, and a family member of its Who: ages and
// Needs: (with Every Random Event Can Happen, still who the event is about: MePersonNeedsHold).
static bool gMeOverride;

static int MeCanHappen(const MeInfo &m) {
    if (!gHost || gHost->version < 2 || MeKeptOut(m)) return -1;
    int people[30];
    int n = gHost->people(people, 30);
    if (n <= 0) return -1;
    if (n > 30) n = 30;
    bool every = gEveryEventCanHappen;
    if (MeNeeds(m, ME_NEED_TV) && !gHost->query(ME_Q_TV, -1)) return -1;
    int cost = MeCost(m);   // never skipped, as a trip's price (Pick an Event has taken its own price already)
    if (cost > 0 && cost > gHost->query(ME_Q_MONEY, -1)) return -1;
    if (!every) {
        int weather = gHost->query(ME_Q_WEATHER, -1);     // 0 Normal, 1 Sunny, 2 Raining, 3 Stormy, 4 Foggy, 5 Snowing
        if (MeNeeds(m, ME_NEED_TWO_PEOPLE) && n < 2) return -1;
        if (!gMeOverride) {
            if (MeNeeds(m, ME_NEED_NIGHT) && !gHost->query(ME_Q_NIGHT, -1)) return -1;
            if (MeNeeds(m, ME_NEED_RAIN_OR_STORM) && weather != 2 && weather != 3) return -1;
            if (MeNeeds(m, ME_NEED_SNOW) && weather != 5) return -1;
            if (MeNeeds(m, ME_NEED_NORMAL_OR_SUNNY) && weather != 0 && weather != 1) return -1;
        }
    }
    // A tray item needs a free tray slot, as the game's own A Small Package (its AddItem gives nothing without one).
    if (MeHasEffect(m, ME_TRAY_ITEM) && !gHost->query(ME_Q_TRAY_FREE, -1)) return -1;
    int fit[30], k = 0;
    for (int i = 0; i < n; ++i) {
        int age = gHost->query(ME_Q_AGE, people[i]);
        if ((every || ((m.ageLow < 0 || age >= m.ageLow) && (m.ageHigh < 0 || age < m.ageHigh))) &&
            MePersonNeedsHold(m, people[i], people, n, every)) fit[k++] = people[i];
    }
    return k ? fit[CeRandom((unsigned)k)] : -1;
}

// ---- the placeholders
static bool MeLastNamesOn() {    // the Last Names DLL is loaded and installed (its status block's `installed`)
    HMODULE module = GetModuleHandleW(L"vf2lastnames_b200.dll");
    const volatile unsigned *status = module ? (const volatile unsigned *)GetProcAddress(module, "B200LastNames_Status") : 0;
    return status && status[4] != 0;
}

static void MeStoredText(const char *stored, int n, wchar_t *out, int cap) {   // UTF-8 with the Unicode settings, else 1252
    int w = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, stored, n, out, cap - 1);
    if (w <= 0) w = MultiByteToWideChar(1252, 0, stored, n, out, cap - 1);
    out[w > 0 ? w : 0] = 0;
}

// {name}: the person's name as the save holds it (drawn whole by the Unicode DLL, as CeWithName's); with Last Names
// on, the part before the last name. {family}: with Last Names on, the person's last name (the part after the name's
// last space); else the family's name, the save's player name. That is also {family} when Last Names is on but the
// name cannot be split (no last name in it, or a short form whose whole name the Names file does not have): then it
// can be another family's name than the person's own (a spouse who married in and kept a last name, P64), as it was
// before Last Names split it (the FP review's finding 5: kept, documented).
static bool MeSplitLastName(int slot, wchar_t *name, wchar_t *family, int cap);

static void MeNames(int person, wchar_t *name, wchar_t *family, int cap) {
    PersonName(person, name, cap);
    family[0] = 0;
    if (MeSplitLastName(person, name, family, cap)) return;
    const char *stored = MeHasFamilyName() ? gHost->familyName() : 0;
    if (stored) {
        int n = 0;
        while (n < 20 && stored[n]) ++n;
        MeStoredText(stored, n, family, cap);
    }
}

// {spouse}: the person's spouse at home (MeSpouse) by the name the save holds, as {name} (drawn whole by the Unicode
// DLL); with Last Names on, the part before the last name, as {name}. Empty with no spouse at home.
static void MeSpouseName(int person, wchar_t *out, int cap) {
    out[0] = 0;
    int s = MeSpouse(person);
    if (s < 0) return;
    PersonName(s, out, cap);
    MeSplitLastName(s, out, 0, cap);
}

// With Last Names on, `name` (slot's name as the save holds it) becomes the part before its last name, and `family`
// (when given) the last name; true when it was split. A short form (a name too long for the save: its first words and
// "...", which the Unicode DLL draws whole, b200names.inc Expand) hides its last name in the part the "..." stands
// for, so its last word is not the last name (Codex on #768: 'Mary Elizabeth...' must never become 'Mary'): the whole
// name the Names file keeps (the Family History DLL's B200History_LogName) is split instead, and without it the short
// form stays whole, "..." and all.
static bool MeSplitLastName(int slot, wchar_t *name, wchar_t *family, int cap) {
    if (!MeLastNamesOn()) return false;
    size_t n = wcslen(name);
    if (n >= 3 && wcscmp(name + n - 3, L"...") == 0) {
        const char *stored = slot >= 0 && gHost && gHost->name ? gHost->name(slot) : 0;
        typedef int (__cdecl *LogNameFn)(const char *stored, char *out, int cap);
        LogNameFn whole = stored ? (LogNameFn)MeHistory("B200History_LogName") : 0;
        static char bytes[4096];
        int got = whole ? whole(stored, bytes, (int)sizeof(bytes)) : 0;
        if (got <= 0 || got >= (int)sizeof(bytes)) return false;
        static wchar_t full[CE_WHOLE_NAME];
        MeStoredText(bytes, got, full, CE_WHOLE_NAME);
        size_t f = wcslen(full);
        if (f >= 3 && wcscmp(full + f - 3, L"...") == 0) return false;   // the Names file has no whole name for it
        wchar_t *space = wcsrchr(full, L' ');
        if (!space || !space[1] || space == full) return false;
        if (family) wcscpy_s(family, cap, space + 1);
        *space = 0;
        wcsncpy_s(name, cap, full, _TRUNCATE);
        return true;
    }
    wchar_t *space = wcsrchr(name, L' ');
    if (!space || !space[1] || space == name) return false;
    if (family) wcscpy_s(family, cap, space + 1);
    *space = 0;
    return true;
}

// ---- {chosen}: the new name a name event shows (plan step 8; the owner's answer to Q2, 2026-12-14: "Show a name,
// like VV"). The Virtual Villagers patcher's new-name role (VVFP-ref origin/main docs/event-collection/
// cie-v6-binary.md 28; native/vvfp_story_upgrades/story_graph.inc cg_new_name, cg_stranger_name, cg_name_taken): the
// sex of the list first, then a first name no family member has, ignoring case, else any of the list; with Last Names
// on, a last name after it (MeDrawChosen). Drawn once when the event starts (MePlay), so every line of it shows the
// same name; nobody is renamed. The name is text only: it is kept in gMeChosen alone, never in the save, the Names
// file or any other file. The lists are the game's own (b200moreevents_data.inc kMeNames: src/vf2_more_events.py
// FIRST_NAMES, pinned to the stock executable's); this DLL holds no game address, so it keeps them built in. Room: a
// first name of the lists, a space and a whole last name.
static wchar_t gMeChosen[ME_CHOSEN_ROOM + 1 + CE_WHOLE_NAME];

static char MeFold(char c) { return c >= 'a' && c <= 'z' ? (char)(c - 'a' + 'A') : c; }

// Whether `name` (n letters) is a family member's first name: the word before any space of the name the save holds
// (a short form's first word is the whole name's), ignoring case. Every family member gHost->people lists. A short
// form keeps at least the field's 18 bytes less "999..." of the whole name, and a list name and its space always fit
// in those (ME_CHOSEN_ROOM + 1 <= 12: tests/test_b200_more_events_chosen.py
// test_the_new_name_room_fits_a_short_forms_kept_start), so a first word is never cut by the "...".
static bool MeNameTaken(const char *name, int n) {
    int people[30];
    int count = gHost && gHost->people && gHost->name ? gHost->people(people, 30) : 0;
    for (int i = 0; i < count && i < 30; ++i) {
        const char *stored = gHost->name(people[i]);
        if (!stored) continue;
        int k = 0;
        while (k < n && stored[k] && stored[k] != ' ' && MeFold(stored[k]) == MeFold(name[k])) ++k;
        if (k == n && (!stored[k] || stored[k] == ' ')) return true;
    }
    return false;
}

// One name of the comma list into gMeChosen, each equally likely (CeRandom): first among those no family member has,
// else among them all (VV's two passes). A name longer than ME_CHOSEN_ROOM is never taken.
static void MeChosenFrom(const char *list) {
    gMeChosen[0] = 0;
    for (int pass = 0; pass < 2; ++pass) {
        int count = 0;
        for (const char *s = list; *s;) {
            const char *e = s;
            while (*e && *e != ',') ++e;
            int n = (int)(e - s);
            if (n > 0 && n <= ME_CHOSEN_ROOM && (pass == 1 || !MeNameTaken(s, n))) ++count;
            s = *e ? e + 1 : e;
        }
        if (!count) continue;
        int pick = (int)CeRandom((unsigned)count), k = 0;
        for (const char *s = list; *s;) {
            const char *e = s;
            while (*e && *e != ',') ++e;
            int n = (int)(e - s);
            if (n > 0 && n <= ME_CHOSEN_ROOM && (pass == 1 || !MeNameTaken(s, n)) && k++ == pick) {
                for (int j = 0; j < n; ++j) gMeChosen[j] = (wchar_t)(unsigned char)s[j];
                gMeChosen[n] = 0;
                return;
            }
            s = *e ? e + 1 : e;
        }
    }
}

// 1 when the slot's recorded sex (ME_Q_GENDER, the sex the pronouns follow) is female, 0 male, -1 unknown.
static int MeFemale(int slot) {
    if (slot < 0 || !MeCanQuery()) return -1;
    int g = gHost->query(ME_Q_GENDER, slot);
    return g == 1 ? 1 : g == 0 ? 0 : -1;
}

// Last Names' own list of last names (the one it names new family members from: src/vf2_last_names.POOL, the owner's
// list then the Virtual Villagers games' 50), for the last name of a new name nobody in the family has.
#include "../b200lastnames/b200lastnames_pool.h"

// `slot`'s own last name with Last Names on (MeSplitLastName: the part after the name's last space, or the Names
// file's whole name's for a short form), else empty.
static void MeOwnLastName(int slot, wchar_t *last, int cap) {
    static wchar_t name[CE_WHOLE_NAME];
    last[0] = 0;
    if (slot < 0) return;
    PersonName(slot, name, CE_WHOLE_NAME);
    if (!MeSplitLastName(slot, name, last, cap)) last[0] = 0;
}

// The event's new name for `person`: a first name from the list of the sex its Chosen: line says (the person's, the
// other one, the spouse's, or either by a coin). A sex this DLL cannot know (nobody cast, no spouse at home, a sex
// neither 0 nor 1) is male, as VV's cg_new_name starts female_of at 0 (story_graph.inc 3539-3547): "same sex" then
// draws a man's name and "other sex" a woman's (the FP review's finding 2).
// With Last Names on, a last name after it, as cg_new_name's modes give one (story_graph.inc 3550-3590; the main PC's
// decision on the FP review's finding 1): a new name of the person's own (same sex, other sex) gets the person's own
// last name and the spouse's (the spouse's sex) the spouse's, as VV's name events do ("last_name": "same": anrel09,
// anrel10, anrel19's partner); a coworker's or a teacher's (either sex), whom the family does not know, any of Last
// Names' list (VV's "random"). With Last Names off, or no last name to take, the first name only.
static void MeDrawChosen(const MeInfo &m, int person) {
    gMeChosen[0] = 0;
    if (!m.chosen) return;
    int sex = MeFemale(m.chosen == ME_CHOSEN_SPOUSE ? MeSpouse(person) : person);
    if (sex < 0) sex = 0;
    int female = m.chosen == ME_CHOSEN_EITHER ? (int)CeRandom(2) : m.chosen == ME_CHOSEN_OTHER ? 1 - sex : sex;
    MeChosenFrom(kMeNames[female ? 1 : 0]);
    if (!gMeChosen[0] || !MeLastNamesOn()) return;
    static wchar_t last[CE_WHOLE_NAME];
    last[0] = 0;
    if (m.chosen == ME_CHOSEN_EITHER) {
        const char *pick = kPool[CeRandom(kPoolCount)];
        int n = 0;
        while (pick[n] && n < CE_WHOLE_NAME - 1) { last[n] = (wchar_t)(unsigned char)pick[n]; ++n; }
        last[n] = 0;
    } else {
        MeOwnLastName(m.chosen == ME_CHOSEN_SPOUSE ? MeSpouse(person) : person, last, CE_WHOLE_NAME);
    }
    if (!last[0]) return;
    const size_t room = sizeof(gMeChosen) / sizeof(gMeChosen[0]);
    wcscat_s(gMeChosen, room, L" ");
    wcsncat_s(gMeChosen, room, last, _TRUNCATE);
}

// The text with every placeholder filled for the person and "\n" as the text box's line break; a new string the
// caller frees.
static wchar_t *MeFill(const wchar_t *text, int person) {
    static wchar_t name[CE_WHOLE_NAME], family[CE_WHOLE_NAME], spouse[CE_WHOLE_NAME];   // room for whole names
    MeNames(person, name, family, CE_WHOLE_NAME);
    spouse[0] = 0;
    if (wcsstr(text, L"{spouse}")) MeSpouseName(person, spouse, CE_WHOLE_NAME);
    bool she = MeCanQuery() && person >= 0 && gHost->query(ME_Q_GENDER, person) == 1;
    const wchar_t *keys[] = { L"{name}", L"{family}", L"{spouse}", L"{chosen}", L"{he}", L"{He}", L"{his}", L"{His}",
                              L"{him}", L"{Him}", L"{himself}" };
    const wchar_t *words[] = {
        name[0] ? name : TRW(L"someone"), family, spouse[0] ? spouse : TRW(L"someone"),
        gMeChosen[0] ? gMeChosen : TRW(L"someone"),
        she ? TRW(L"she") : TRW(L"he"), she ? TRW(L"She") : TRW(L"He"),
        she ? TRW(L"her") : TRW(L"his"), she ? TRW(L"Her") : TRW(L"His"),
        she ? TRW(L"her") : TRW(L"him"), she ? TRW(L"Her") : TRW(L"Him"),
        she ? TRW(L"herself") : TRW(L"himself"),
    };
    const int count = (int)(sizeof(keys) / sizeof(keys[0]));
    size_t cap = 1;   // the filled text's exact length: each placeholder's word, a line break 2, and its end
    for (const wchar_t *p = text; *p;) {
        int k = 0;
        while (k < count && wcsncmp(p, keys[k], wcslen(keys[k])) != 0) ++k;
        if (k < count) { cap += wcslen(words[k]); p += wcslen(keys[k]); continue; }
        cap += *p == L'\n' && (p == text || p[-1] != L'\r') ? 2 : 1;
        ++p;
    }
    wchar_t *out = (wchar_t *)malloc(cap * sizeof(wchar_t));
    if (!out) return 0;
    wchar_t *o = out;
    for (const wchar_t *p = text; *p;) {
        bool done = false;
        for (int k = 0; k < count && !done; ++k) {
            size_t n = wcslen(keys[k]);
            if (wcsncmp(p, keys[k], n) == 0) {
                size_t w = wcslen(words[k]);
                memcpy(o, words[k], w * sizeof(wchar_t));
                o += w;
                p += n;
                done = true;
            }
        }
        if (done) continue;
        if (*p == L'\n' && (p == text || p[-1] != L'\r')) *o++ = L'\r';
        *o++ = *p++;
    }
    *o = 0;
    return out;
}

// ---- playing one
// The event's popup (its note first with Content Notes), the choice, one outcome the filters leave and whose If:
// holds, its effects and its words. The choice made (0 A, 1 B ...), or -1 for an event with one OK.
// One outcome of choice `pick` that the Content Filters leave and whose If: holds, drawn by weight; -1 none.
static int MeRollOutcome(const MeInfo &m, int pick, int person) {
    const CeChoice &c = m.page[0].choices[pick];
    int first = MeFirstOutcome(m, pick), total = 0;
    bool usable[CE_MAX_OUTCOMES] = { false };
    for (int o = 0; o < c.outcomeCount && o < CE_MAX_OUTCOMES; ++o) {
        usable[o] = !(m.outcomeFilters[first + o] & gContentFilters)
                    && MeConditionHolds(m.conditions[first + o], person);
        if (usable[o]) total += c.outcomes[o].weight;
    }
    if (total <= 0) return -1;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < c.outcomeCount && o < CE_MAX_OUTCOMES; ++o) {
        if (!usable[o]) continue;
        roll -= c.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return -1;
}

// The event in one popup (the game's own: the e-mail look for an Email Event), its note first with Content Notes;
// each choice's outcome is drawn before the popup, so the chosen one's words follow the click in the same popup, and
// only its effects are made. An event with one unlabelled choice shows OK, its outcome's words and effect lines under
// its text in that same popup (never a second one). The choice made (0 A, 1 B ...), or -1 for an event with one OK.
static int MePlay(int index, int person) {
    const MeInfo &m = gMoreEvents[index];
    const CePage &src = m.page[0];
    MeDrawChosen(m, person);          // {chosen}: once, before its first line, so every line shows the same name
    int choiceCount = src.choiceCount < CE_MAX_CHOICES ? src.choiceCount : CE_MAX_CHOICES;
    bool labelled = choiceCount > 0 && src.choices[0].label[0];
    int outcome[CE_MAX_CHOICES];
    const wchar_t *labels[CE_MAX_CHOICES], *results[CE_MAX_CHOICES];
    // Each choice's result, translated, with its effect lines (every amount drawn now; every outcome ends the event);
    // a choice with no outcome left says "(no effect)" (kCeNoOutcome).
    wchar_t *shown[CE_MAX_CHOICES] = { 0 };
    static CeDrawn drawn[CE_MAX_CHOICES];
    for (int k = 0; k < choiceCount; ++k) {
        outcome[k] = MeRollOutcome(m, k, person);
        labels[k] = TRW(src.choices[k].label);
        const CeOutcome &o = outcome[k] >= 0 ? src.choices[k].outcomes[outcome[k]] : kCeNoOutcome;
        gMeKeptAmount = outcome[k] >= 0 && MeKeepsItsAmount(m, k, outcome[k]);   // its words fix the amount: never scaled
        shown[k] = CeResultText(o, o.result[0] ? TRW(o.result) : L"", person, true, drawn[k]);
        gMeKeptAmount = false;
        results[k] = shown[k] ? shown[k] : L"";
    }
    const wchar_t *text = TRW(src.text);
    wchar_t *withNote = 0;
    if (m.note && gMoreNotes) {
        const wchar_t *note = TRW(m.note);
        size_t n = wcslen(note) + 2 + wcslen(text) + 1;
        withNote = (wchar_t *)malloc(n * sizeof(wchar_t));
        if (withNote) swprintf(withNote, n, L"%s\n\n%s", note, text);
    }
    const wchar_t *title = TRW(m.title);
    bool email = m.kind == 1;
    // An event with only OK: its outcome's words under its text, in the same popup (CeWithResult).
    wchar_t *joined = !labelled && choiceCount > 0 ? CeWithResult(withNote ? withNote : text, results[0]) : 0;
    gMeFill = true;
    int pick = labelled ? CeAsk(title, withNote ? withNote : text, person, email, choiceCount, labels, results)
                        : CeAsk(title, joined ? joined : withNote ? withNote : text, person, email, 0, 0, 0);
    if (pick == CE_NOT_SHOWN || pick == CE_UNANSWERED) {   // refused (nothing happened) or not answered (no effect)
        gMeFill = false;
        gMeChosen[0] = 0;
        free(joined);
        free(withNote);
        for (int k = 0; k < choiceCount; ++k) free(shown[k]);
        return pick == CE_UNANSWERED ? -1 : CE_NOT_SHOWN;
    }
    if (pick < 0 || pick >= choiceCount) pick = 0;
    if (choiceCount > 0) {
        if (outcome[pick] < 0) CeLogAdd("Effect", L"No outcome of this answer could come.");
        CeApplyAll(drawn[pick].fx, drawn[pick].count, person);   // each as its line says
        if (!labelled && !joined && results[pick][0]) CeAsk(title, results[pick], person, email, 0, 0, 0);
    }
    gMeFill = false;
    gMeChosen[0] = 0;                 // text only: forgotten once the event ends
    free(joined);
    free(withNote);
    for (int k = 0; k < choiceCount; ++k) free(shown[k]);
    return labelled ? pick : -1;
}

// The Family History log's Random Event record (vf2history_b200.dll, when it is loaded): the kind, the English title
// (the log is written in English), the choice, the person and every effect made (B200History_AddedEventEx); a
// Family History DLL without that export gets the kind, title and choice (B200History_AddedEvent).
static void MeLog(int index, int choice, int person) {
    if (CeLogEvent(MeKind(index) == 1 ? 1 : 0, MeTitle(index), choice, person)) return;
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    typedef void (__cdecl *AddedFn)(int email, const char *title, int choice);
    AddedFn added = history ? (AddedFn)GetProcAddress(history, "B200History_AddedEvent") : 0;
    if (!added) return;
    char title[256];
    if (!WideCharToMultiByte(CP_UTF8, 0, MeTitle(index), -1, title, (int)sizeof(title), 0, 0)) return;
    added(MeKind(index) == 1, title, choice);
}

// ---------------------------------------------------------------- More Events 2's mixers
// The draft's Part B (The Family Trip, Milestone, Good News From School / Work): each time, the text is put together
// from its pools (b200moreevents_data.inc gMx*), every draw by CeRandom, only as the draft groups the lines: a trip's
// activities, funny line and souvenir are its own place's; a milestone or a piece of news is one whose Who fits the
// person; a closing is BITTERSWEET 1 time in MX_BITTERSWEET_ONE_IN, else NICE. A line that touches a ticked Content
// Filter is never drawn. Every line is translated as it is put in (TRW), and the names are filled as an event's
// (MeFill). A trip is offered only at a place the family can pay for (ME_Q_MONEY; Pick an Event has taken its own
// price already, and gives it back when nothing happens). The combos make sense (the owner, 2026-12-11): a title,
// opening, reaction, closing or signature is drawn only where it suits the place, the milestone or the news (MxSuits;
// runtime/tools/mixer_sense_check.py checks every combination these picks can make).

// A pool line the ticked Content Filters leave, whose Who fits the person (person -1: any age).
static bool MxFits(const MxLine &l, int person) {
    if (l.filters & gContentFilters) return false;
    if (person < 0) return true;
    if ((l.flags & MX_FLAG_WORK) && gMeFact(ME_Q_CAREER, person) <= 0) return false;   // work news: a job
    int age = gHost->query(ME_Q_AGE, person);
    return (l.ageLow < 0 || age >= l.ageLow) && (l.ageHigh < 0 || age < l.ageHigh);
}

// With Every Random Event Can Happen on, a person no line's Who fits may still have one (its age limits skipped, as
// an event's are: MeCanHappen).
static bool MxAnyFits(const MxLine *pool, int n, int person) {
    for (int i = 0; i < n; ++i) if (MxFits(pool[i], person)) return true;
    return person >= 0 && gEveryEventCanHappen && MxAnyFits(pool, n, -1);
}

// A line drawn with a place, a milestone or a piece of news that has the tags `has`: every tag it needs is one of them.
static bool MxSuits(const MxLine &l, unsigned has) { return (l.tags & ~has) == 0; }

static const unsigned MX_ANY = ~0u;   // no place, milestone or news to suit: any line

// A line of the pool for the person that suits `has`, each equally likely (-1: none). Every Random Event Can Happen
// skips the person's age, never the suiting.
static int MxPick(const MxLine *pool, int n, int person, unsigned has) {
    int fit[32], k = 0;
    for (int i = 0; i < n && k < 32; ++i) if (MxFits(pool[i], person) && MxSuits(pool[i], has)) fit[k++] = i;
    if (!k && person >= 0 && gEveryEventCanHappen) return MxPick(pool, n, -1, has);
    return k ? fit[CeRandom((unsigned)k)] : -1;
}

// A closing for the person that suits `has`: BITTERSWEET now and then, NICE most of the time. When no bittersweet one
// suits (an adult's milestone; a cruise's souvenir), a NICE one comes instead: each NICE pool always has one for any
// age and any place, milestone or news (runtime/tools/mixer_sense_check.py, R7).
static const MxLine &MxClosing(const MxLine *nice, int niceCount, const MxLine *bitter, int bitterCount, int person,
                               unsigned has) {
    int k = CeRandom(MX_BITTERSWEET_ONE_IN) == 0 ? MxPick(bitter, bitterCount, person, has) : -1;
    if (k >= 0) return bitter[k];
    k = MxPick(nice, niceCount, person, has);
    return nice[k < 0 ? 0 : k];
}

// A place the trip may offer: the family can pay its price, and the filters leave the place itself and two of its
// activities. Every Random Event Can Happen never skips the price.
static bool MxPlaceOpen(int p) {
    const MxPlace &pl = gMxTripPlaces[p];
    if (pl.filters & gContentFilters) return false;
    if (pl.cost > gHost->query(ME_Q_MONEY, -1)) return false;
    int kept = 0;
    for (int a = 0; a < pl.activityCount; ++a) if (MxFits(pl.activities[a], -1)) ++kept;
    return kept >= MX_TRIP_PICKED;
}

// An open place whose funny line (it names the person) fits the person's age (the owner's age rule; Every Random
// Event Can Happen skips it, as it skips an event's ages).
static bool MxPlaceFor(int p, int person) {
    return MxPlaceOpen(p) && (MxFits(gMxTripPlaces[p].funny, person) || gEveryEventCanHappen);
}

static int MxPickPlace(int person) {
    int open[MX_TRIP_PLACES], n = 0;
    for (int p = 0; p < MX_TRIP_PLACES; ++p) if (MxPlaceFor(p, person)) open[n++] = p;
    return n ? open[CeRandom((unsigned)n)] : -1;
}

// The person (-1: the mixer cannot happen now): for a trip, someone at home a place the family can afford fits; for
// a Milestone or Good News, someone a line fits.
static int MxCanHappen(int m) {
    if (!gHost || gHost->version < 2) return -1;
    int people[30];
    int n = gHost->people(people, 30);
    if (n > 30) n = 30;
    int fit[30], k = 0;
    for (int i = 0; i < n; ++i) {
        if (m == MX_TRIP) {
            bool any = false;
            for (int p = 0; p < MX_TRIP_PLACES && !any; ++p) any = MxPlaceFor(p, people[i]);
            if (!any) continue;
        }
        if (m == MX_MILESTONE && !MxAnyFits(gMxMsLines, MX_LEN(gMxMsLines), people[i])) continue;
        if (m == MX_NEWS && !MxAnyFits(gMxNewsLines, MX_LEN(gMxNewsLines), people[i])) continue;
        fit[k++] = people[i];
    }
    return k ? fit[CeRandom((unsigned)k)] : -1;
}

// ---- the mixers' texts (each a new string the caller frees; 0 when out of memory)
static wchar_t *MxCopy(const wchar_t *s) {
    size_t n = wcslen(s) + 1;
    wchar_t *out = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (out) memcpy(out, s, n * sizeof(wchar_t));
    return out;
}

static wchar_t *MxCat(wchar_t *s, const wchar_t *add) {   // s (freed) and add, together
    if (!s || !add) { free(s); return 0; }
    size_t a = wcslen(s), b = wcslen(add);
    wchar_t *out = (wchar_t *)malloc((a + b + 1) * sizeof(wchar_t));
    if (out) { memcpy(out, s, a * sizeof(wchar_t)); memcpy(out + a, add, (b + 1) * sizeof(wchar_t)); }
    free(s);
    return out;
}

static wchar_t *MxReplace(const wchar_t *text, const wchar_t *token, const wchar_t *value) {
    size_t t = wcslen(token), v = wcslen(value), n = 0;
    for (const wchar_t *p = wcsstr(text, token); p; p = wcsstr(p + t, token)) ++n;
    size_t room = wcslen(text) + n * v + 1;
    wchar_t *out = (wchar_t *)malloc(room * sizeof(wchar_t));
    if (!out) return 0;
    wchar_t *o = out;
    for (const wchar_t *p = text; *p;) {
        if (wcsncmp(p, token, t) == 0) { memcpy(o, value, v * sizeof(wchar_t)); o += v; p += t; }
        else *o++ = *p++;
    }
    *o = 0;
    return out;
}

// The trip's story: an opening at the place, two of its activities, its funny line, a closing (with its souvenir).
static wchar_t *MxTripStory(int place, int opening, int act1, int act2, const MxLine &closing) {
    const MxPlace &pl = gMxTripPlaces[place];
    wchar_t *s = MxReplace(TRW(gMxTripOpenings[opening].text), L"{DESTINATION}", TRW(pl.name));
    s = MxCat(MxCat(s, L" "), TRW(pl.activities[act1].text));
    s = MxCat(MxCat(s, L" "), TRW(pl.activities[act2].text));
    s = MxCat(MxCat(MxCat(s, L"\n\n"), TRW(pl.funny.text)), L"\n\n");
    wchar_t *end = MxReplace(TRW(closing.text), L"{SOUVENIR}", TRW(pl.souvenir));
    s = MxCat(s, end);
    free(end);
    return s;
}

// The milestone: an opening (the person's name after one that ends without it), the milestone, a reaction, a closing.
static wchar_t *MxMilestoneText(int opening, int line, int reaction, const MxLine &closing) {
    const MxLine &o = gMxMsOpenings[opening];
    wchar_t *s = MxCopy(TRW(o.text));
    if (o.flags & MX_FLAG_NAME) s = MxCat(s, L" {name}");
    s = MxCat(MxCat(MxCat(s, L" "), TRW(gMxMsLines[line].text)), L". ");
    return MxCat(MxCat(MxCat(s, TRW(gMxMsReactions[reaction].text)), L" "), TRW(closing.text));
}

// The Good News e-mail: its subject, the person's news, its signature.
static wchar_t *MxNewsText(int subject, int line, int signature) {
    const wchar_t *form = TRW(L"Subject: %ls\n\n{name} %ls.\n\n%ls");
    const wchar_t *subj = TRW(gMxNewsSubjects[subject].text), *news = TRW(gMxNewsLines[line].text),
                  *sign = TRW(gMxNewsSignatures[signature].text);
    size_t n = wcslen(form) + wcslen(subj) + wcslen(news) + wcslen(sign) + 1;
    wchar_t *s = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (s) swprintf(s, n, form, subj, news, sign);
    return s;
}

// A mixer's popup: its title and text with the person's names; its choices when `page` has them. As every event,
// CeAsk: the game's own popup (host version 3), so the pick, or CE_NOT_SHOWN when the game could not show it (then
// the caller makes none of its effects); an older executable's window otherwise.
static int MxShow(int m, const wchar_t *title, wchar_t *text, int person, const CePage *page,
                  const wchar_t *const *results = 0) {
    if (!text) return CE_NOT_SHOWN;
    wchar_t *named = MeFill(TRW(title), person);
    const wchar_t *labels[CE_MAX_CHOICES];
    int count = page ? page->choiceCount : 0;
    if (count > CE_MAX_CHOICES) count = CE_MAX_CHOICES;
    for (int k = 0; k < count; ++k) labels[k] = page->choices[k].label;
    int pick = CeAsk(named ? named : TRW(title), text, person, gMixers[m].kind == 1, count, labels, results);
    free(named);
    free(text);
    return pick;
}

// The trip's offer: the place, "Go on the Trip ($X)" or "Maybe Next Year" (0: go; anything else: not now), each
// answer's result shown after the click in the same popup (`results`: the trip's story, "(no effect)").
static int MxTripOffer(int place, int person, const wchar_t *const *results) {
    const MxPlace &pl = gMxTripPlaces[place];
    const wchar_t *form = TRW(L"The family is thinking about a getaway: %ls."), *where = TRW(pl.name);
    size_t n = wcslen(form) + wcslen(where) + 1;
    wchar_t *text = (wchar_t *)malloc(n * sizeof(wchar_t));
    if (text) swprintf(text, n, form, where);
    wchar_t go[160];
    swprintf(go, 160, TRW(L"Go on the Trip ($%d)"), pl.cost);
    CeChoice choices[2] = { { go, 1, 0 }, { (wchar_t *)TRW(L"Maybe Next Year"), 1, 0 } };
    CePage page = { text, 2, choices };
    return MxShow(MX_TRIP, gMixers[MX_TRIP].title, text, person, &page, results);
}

static CeEffect MxEffect(int code, int a, int b, int target) {
    CeEffect x = { code, a, b, target };
    return x;
}

// A mixer's text (freed here) with its effects' lines under it (CeLinesFor: each amount drawn now, so the lines say
// exactly what CeApplyAll then makes), as every event outcome shows them.
static wchar_t *MxWithLines(wchar_t *text, CeEffect *fx, int n, int person) {
    wchar_t *lines = CeLinesFor(fx, n, person);
    if (text && lines) text = MxCat(MxCat(text, L"\n\n"), lines);
    free(lines);
    return text;
}

// The Family Trip, in ONE popup: the offer; Go on the Trip shows the trip's story (under its own title) in that same
// popup, Maybe Next Year "(no effect)". The story is drawn before the offer (as every event's outcome is), and only
// when the family goes are the price, happiness and tiredness for all made.
static int MxTrip(int person) {
    int place = MxPickPlace(person);
    if (place < 0) return -2;
    const MxPlace &pl = gMxTripPlaces[place];
    CeEffect fx[3] = { MxEffect(CE_MONEY, -pl.cost, -pl.cost, 0), MxEffect(CE_HAPPINESS, MX_TRIP_HAPPINESS, 0, 1),
                       MxEffect(CE_ENERGY, MX_TRIP_ENERGY, 0, 1) };
    int acts[8], n = 0;
    for (int a = 0; a < pl.activityCount && n < 8; ++a) if (MxFits(pl.activities[a], -1)) acts[n++] = a;
    int first = (int)CeRandom((unsigned)n);
    int second = (first + 1 + (int)CeRandom((unsigned)(n - 1))) % n;   // another one (MxPlaceOpen: n >= 2)
    int title = MxPick(gMxTripTitles, MX_LEN(gMxTripTitles), -1, pl.tags);
    int opening = MxPick(gMxTripOpenings, MX_LEN(gMxTripOpenings), person, pl.tags);
    const MxLine &closing = MxClosing(gMxTripNice, MX_LEN(gMxTripNice), gMxTripBitter, MX_LEN(gMxTripBitter), person,
                                      pl.tags);
    wchar_t *story = MxWithLines(MxTripStory(place, opening < 0 ? 0 : opening, acts[first], acts[second], closing),
                                 fx, 3, person);
    // the story's own title as its first line (the popup keeps the offer's title)
    wchar_t *going = story ? MxCat(MxCat(MxCopy(TRW(gMxTripTitles[title < 0 ? 0 : title].text)), L"\n\n"), story) : 0;
    free(story);
    const wchar_t *results[2] = { going ? going : L"", TRW(L"(no effect)") };
    int offer = MxTripOffer(place, person, results);
    free(going);
    if (offer == CE_NOT_SHOWN) return -2;                 // not shown: no trip, nothing paid
    if (offer == CE_UNANSWERED) return -1;                // never answered (the game was closed): no choice, nothing paid
    if (offer != 0) return 1;                            // Maybe Next Year: "(no effect)"
    CeLogEffects(fx, 1, person);                          // the price's line, as the story says it
    CeApply(fx[0], person);                               // the price, paid as the family goes
    CeApplyAll(fx + 1, 2, person);
    return 0;
}

// Milestone: a milestone that fits the person; happiness for the person and for everyone.
static bool MxMilestone(int person) {
    int line = MxPick(gMxMsLines, MX_LEN(gMxMsLines), person, MX_ANY);
    if (line < 0) return false;
    unsigned has = gMxMsLines[line].tags;                 // the reaction and the closing suit the milestone
    int opening = MxPick(gMxMsOpenings, MX_LEN(gMxMsOpenings), -1, has);
    int reaction = MxPick(gMxMsReactions, MX_LEN(gMxMsReactions), -1, has);
    const MxLine &closing = MxClosing(gMxMsNice, MX_LEN(gMxMsNice), gMxMsBitter, MX_LEN(gMxMsBitter), person, has);
    CeEffect fx[2] = { MxEffect(CE_HAPPINESS, MX_MILESTONE_PERSON, 0, 0),
                       MxEffect(CE_HAPPINESS, MX_MILESTONE_EVERYONE, 0, 1) };
    wchar_t *text = MxWithLines(MxMilestoneText(opening < 0 ? 0 : opening, line, reaction < 0 ? 0 : reaction, closing),
                                fx, 2, person);
    if (MxShow(MX_MILESTONE, gMixers[MX_MILESTONE].title, text, person, 0) == CE_NOT_SHOWN)
        return false;                                     // not shown: none of its effects
    CeApplyAll(fx, 2, person);
    return true;
}

// A signature of the news' own kind that suits it: the school's for school news, the office's for work news (a raise
// only the manager's).
static int MxPickSignature(int work, unsigned has) {
    int fit[8], k = 0;
    for (int i = 0; i < MX_LEN(gMxNewsSignatures) && k < 8; ++i)
        if ((gMxNewsSignatures[i].flags & MX_FLAG_WORK) == work && MxFits(gMxNewsSignatures[i], -1)
            && MxSuits(gMxNewsSignatures[i], has)) fit[k++] = i;
    return k ? fit[CeRandom((unsigned)k)] : 0;
}

// Good News From School / Work: school news for a child or teen, work news for an adult. "got a raise" also promotes
// the person 1 time in MX_PROMOTE_ONE_IN (only someone with a career: the executable's effect 10).
static bool MxNews(int person) {
    int line = MxPick(gMxNewsLines, MX_LEN(gMxNewsLines), person, MX_ANY);
    if (line < 0) return false;
    const MxLine &news = gMxNewsLines[line];
    int subject = MxPick(gMxNewsSubjects, MX_LEN(gMxNewsSubjects), -1, news.tags);
    CeEffect fx[3];
    int n = 0;
    if (news.flags & MX_FLAG_WORK) {
        fx[n++] = MxEffect(CE_HAPPINESS, MX_WORK_HAPPINESS, 0, 0);
        fx[n++] = MxEffect(CE_MONEY, MX_WORK_MONEY_LOW, MX_WORK_MONEY_HIGH, 0);
        if ((news.flags & MX_FLAG_RAISE) && CeRandom(MX_PROMOTE_ONE_IN) == 0)
            fx[n++] = MxEffect(CE_PROMOTE, 0, 0, 0);
    } else {
        fx[n++] = MxEffect(CE_HAPPINESS, MX_SCHOOL_HAPPINESS, 0, 0);
    }
    wchar_t *text = MxWithLines(MxNewsText(subject < 0 ? 0 : subject, line,
                                           MxPickSignature(news.flags & MX_FLAG_WORK, news.tags)), fx, n, person);
    if (MxShow(MX_NEWS, gMixers[MX_NEWS].title, text, person, 0) == CE_NOT_SHOWN)
        return false;                                     // not shown: none of its effects
    CeApplyAll(fx, n, person);
    return true;
}

// A mixer, played: the Family History record's choice (the trip's 0 go, 1 not now; -1 none), or -2 when nothing
// could be shown.
static int MxPlay(int m, int person) {
    gMeFill = true;                       // (an older executable's window leaves full screen itself: CeShowPopup)
    int choice = -1;
    if (m == MX_TRIP) {
        gMeTripPrice = true;              // the trip's price stays what its button says
        choice = MxTrip(person);
        gMeTripPrice = false;
    }
    else if (m == MX_MILESTONE) choice = MxMilestone(person) ? -1 : -2;
    else choice = MxNews(person) ? -1 : -2;
    gMeFill = false;
    return choice;
}

// The event (or mixer) i: 1 when it happened (counted and logged), 0 when nothing could be shown.
static int MeHappen(int index, int person) {
    CeLogReset();
    gCeLogging = true;
    gMePlaying = true;
    int choice = MeIsMixer(index) ? MxPlay(index - ME_COUNT, person) : MePlay(index, person);
    gMePlaying = false;
    gCeLogging = false;
    if (choice == CE_NOT_SHOWN) return 0;   // the game could not show it: no effects, not counted
    gHost->effect(ME_EVENT_DONE, 0, -1);    // the game's two event achievements, as its FireEvent counts an event
    MeLog(index, choice, person);
    return 1;
}

// The person event (or mixer) i picks now, or -1.
static int MeCanHappenAt(int i) { return MeIsMixer(i) ? MxCanHappen(i - ME_COUNT) : MeCanHappen(gMoreEvents[i]); }

// The events Pick an Event lists, in order (the Content Filters leave them; a mixer touches no filter itself): made
// once for the filters read at startup, never again for each line, each count or each pick (the executable asks for
// every line: a count that walked the whole list for each line made one list's lines 70 x 70 checks).
static int gMeListed[ME_ALL];
static int gMeListedCount = -1;
static unsigned gMeListedFilters;
static bool gMeListedPacks;
#ifdef B200CUSTOMEVENTS_TEST
static int gTestListBuilds;
#endif

static void MeListBuild() {
    if (gMeListedCount >= 0 && gMeListedFilters == gContentFilters && gMeListedPacks == gMePacksOn) return;
#ifdef B200CUSTOMEVENTS_TEST
    ++gTestListBuilds;
#endif
    gMeListedFilters = gContentFilters;
    gMeListedPacks = gMePacksOn;
    gMeListedCount = 0;
    for (int i = 0; i < ME_ALL; ++i)
        if (MeIsMixer(i) || !MeKeptOut(gMoreEvents[i])) gMeListed[gMeListedCount++] = i;
}

// The n-th event Pick an Event lists, or -1.
static int MeListed(int n) {
    if (!gHost || !gMoreOn || n < 0) return -1;
    MeListBuild();
    return n < gMeListedCount ? gMeListed[n] : -1;
}

static bool MeUnicodeText() {     // the game draws UTF-8 (the Unicode text DLL is installed), else Windows-1252
    static const wchar_t *const names[2] = { L"vf2unicode_b200.dll", L"vf2unicodefont_b200.dll" };
    for (int k = 0; k < 2; ++k) {
        HMODULE module = GetModuleHandleW(names[k]);
        FARPROC p = module ? GetProcAddress(module, "B200Unicode_UnicodeTextActive") : 0;
        if (p && ((int (__stdcall *)())(void *)p)() != 0) return true;
    }
    return false;
}

#include "b200customevents_mail.inc"
#include "b200customevents_effects.inc"
#include "b200customevents_answers.inc"

// ---------------------------------------------------------------- More Events: the executable's calls
// A custom event that comes by itself (gMeCustomNatural): only the patcher's own files' events, never one written in the
// game, and never one with Natural: no.

// Event `ev` can come by itself now about `person`: every answer of its first page has an outcome that can come.
static bool CeCanComeNow(const CeEvent &ev, bool email, int person) {
    if (ev.written || !ev.natural || CeIsEmail(ev) != email || person < 0 || ev.pageCount <= 0) return false;
    for (int c = 0; c < ev.pages[0].choiceCount; ++c) {
        const CeChoice &choice = ev.pages[0].choices[c];
        bool comes = false;
        for (int o = 0; o < choice.outcomeCount && !comes; ++o) comes = CeConditionHolds(choice.outcomes[o].condition, person);
        if (!comes) return false;
    }
    return true;
}

// The weights of every custom event that can come by itself now, added up; or, with `at` below that sum, the place in
// gCustomEvents of the one it falls on (*found).
static unsigned CeNaturalWeights(bool email, int person, unsigned at = 0, int *found = 0) {
    LoadCustomEvents();
    unsigned sum = 0;
    for (int i = 0; i < gCustomEventCount; ++i) {
        if (!CeCanComeNow(gCustomEvents[i], email, person)) continue;
        sum += (unsigned)gCustomEvents[i].drawWeight;
        if (found && at < sum) { *found = i; return sum; }
    }
    return sum;
}

// A natural event is due (kind 1: the player opened an Email Event's e-mail; 2: a Popup Event). 1 when an added event
// was played instead (the executable then skips the game's own call), 0 when the game's own event comes. An e-mail event
// the player bought comes first, whatever More Events is (CeMailOpen).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Natural(int kind) {
    if (kind == 1 && CeMailOpen()) return 1;
    if (!gHost || !gMoreOn || (kind != 1 && kind != 2)) return 0;
    if ((int)CeRandom(100) >= gMeReplacePercent) return 0;
    int which[ME_ALL], who[ME_ALL], n = 0;
    for (int i = 0; i < ME_ALL; ++i) {        // the events and the mixers: each one of its kind equally likely
        if (MeKind(i) != kind) continue;
        int person = MeCanHappenAt(i);
        if (person >= 0) { which[n] = i; who[n] = person; ++n; }
    }
    // the player's own events in the same draw: each as likely as its Draw weight: says, an added event weighing 1
    const int someone = gMeCustomNatural ? CePickPerson() : -1;
    const unsigned custom = someone >= 0 ? CeNaturalWeights(kind == 1, someone) : 0;
    if (!n && !custom) return 0;
    const unsigned k = CeRandom((unsigned)n + custom);
    if (k < (unsigned)n) return MeHappen(which[k], who[k]);
    int index = -1;
    CeNaturalWeights(kind == 1, someone, k - (unsigned)n, &index);
    if (index < 0 || !PlayCustomEventFor(index, someone, kind == 1)) return 0;    // free: nothing is asked or charged
    gHost->effect(ME_EVENT_DONE, 0, -1);          // the game's two event achievements, as an added event
    return 1;
}

// Pick an Event: how many added events it lists after the game's own (0 with More Events off).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreCount() {
    int n = 0;
    while (MeListed(n) >= 0) ++n;
    return n;
}

// Its line, "Email Event: <title>" / "Popup Event: <title>", as the game draws text. The length, 0 for no such event.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreLabel(int n, char *out, int cap) {
    int index = MeListed(n);
    if (!out || cap < 2) return 0;
    out[0] = 0;
    if (index < 0) return 0;
    wchar_t line[256];
    swprintf(line, 256, L"%s: %s", MeKind(index) == 1 ? TRW(L"Email Event") : TRW(L"Popup Event"),
             TRW(MeTitle(index)));
    int written = WideCharToMultiByte(MeUnicodeText() ? CP_UTF8 : 1252, 0, line, -1, out, cap, 0, 0);
    if (written <= 0) { out[0] = 0; return 0; }
    return written - 1;
}

// The picked one: 1 when it happened (counted and logged as a natural one), 0 when it can't happen now.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MorePlay(int n) {
    int index = MeListed(n);
    if (index < 0) return 0;
    int person = MeCanHappenAt(index);
    if (person < 0) return 0;
    return MeHappen(index, person);
}

// Pick an Event, host version 3: the executable keeps the pick and plays it later (a Popup Event once the store is
// closed, an Email Event when a family member reads the e-mail at the computer), so it asks by the event's own number
// (its place in the More Events list, events then mixers, the same in every session): the n-th listed one's, or -1.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreIndex(int n) {
    return MeListed(n);
}

// Its kind: 1 an Email Event, 2 a Popup Event, 0 no such event (or More Events off).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreKind(int index) {
    if (!gHost || !gMoreOn || index < 0 || index >= ME_ALL) return 0;
    return MeKind(index);
}

// 1 when it can happen now (the Content Filters leave it, its Needs: are met, someone is of its Who: ages).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreCan(int index) {
    if (!gHost || !gMoreOn || index < 0 || index >= ME_ALL) return 0;
    if (!MeIsMixer(index) && MeKeptOut(gMoreEvents[index])) return 0;
    return MeCanHappenAt(index) >= 0 ? 1 : 0;
}

// The kept pick, now: 1 when it happened (counted and logged as a natural one), 0 when it can't happen now or the
// game's popup could not show it.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MorePlayIndex(int index) {
    if (!B200CustomEvents_MoreCan(index)) return 0;
    return MeHappen(index, MeCanHappenAt(index));
}

// The same two with Pick an Event's override on (gMeOverride: the time of day and the weather are not asked). A mixer
// is asked as always.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreCanOverride(int index) {
    gMeOverride = true;
    int can = B200CustomEvents_MoreCan(index);
    gMeOverride = false;
    return can;
}

extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MorePlayIndexOverride(int index) {
    gMeOverride = true;
    int person = B200CustomEvents_MoreCan(index) ? MeCanHappenAt(index) : -1;
    gMeOverride = false;
    return person >= 0 ? MeHappen(index, person) : 0;
}

// ---------------------------------------------------------------- the executable's calls
// theGame::Init's wrapper, once (the .vf2cuev byte is 1): the host, and the Content Filters.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Startup(const VF2CustomEventsHost *host) {
    if (!host || host->version < 1 || !host->people || !host->name || !host->effect) return 0;
    if (host->version >= 2 && (!host->query || !host->familyName)) return 0;
    if (host->version >= 3 && !host->popup) return 0;
    gHost = host;
    gContentFilters = ReadContentFilters();
    ReadMoreEvents();
    ApplyStockContentFilters(host->eventList, host->eventListEnd, gContentFilters);
    CeMailStart();
    return 1;
}

// The Special Upgrades row was bought: the list, then the picked event. 1 when an event was played (the price is
// kept), 0 when none was (the executable gives the money back).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Play() {
    if (!gHost) return 0;
    LoadCustomEvents();
    INT_PTR picked;
    {
        LeaveFullscreen windowed;
        picked = DialogBoxIndirectParamW(gModule, CustomEventsTemplate().Get(), GetActiveWindow(), CustomEventsProc, 0);
    }
    if (picked < 2) return 0;
    return PlayCustomEvent((int)picked - 2) ? 1 : 0;
}

// Host version 3 (the Special Upgrades row was bought; the store took `paid`): the Custom Event editor (the area 1
// spec: VV's Custom Island Event), which queues the event written there or one picked From the library..., after the
// risk and price questions. The event's number + 1, or 0 when none was (the executable gives the money back). The
// executable plays it once the store is closed (B200CustomEvents_CustomPlay), so nothing shows while the store is open.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_ChooseFor(int paid) {
    gCeChooseWhy = CE_WHY_NOT_STARTED;
    gCePaid = paid;
    gCeWhoNew = 0;
    gCeMailNew = false;
    if (!gHost) return 0;
    LoadCustomEvents();
    LeaveFullscreen windowed;
    return CeRunEditor(GetActiveWindow());
}

// An older executable's call: the same editor, with no price question (its price is not known here).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Choose() { return B200CustomEvents_ChooseFor(-1); }

// After B200CustomEvents_Choose(For) gave 0: 0 Cancel (Esc, the window's X), 1 the same with no event to pick, 2 the
// window could not be shown, 3 the DLL was not started (the reviewer on #669: the log says the real reason), 4 No on
// the price question, 5 Cancel on the risk question, 6 the Content Filters keep the event out.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_ChooseWhy() { return gCeChooseWhy; }

// What the purchase came to, in a Windows box (the area 1 spec): `what` 1 queued, "Your custom event is on its way.";
// 0 none was queued, 2 a queued one could not happen when it was due, 3 32 bought events already wait, so the editor
// was not opened: the money given back (`paid`), or nothing charged. 1 when it was said.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Said(int what, int paid) {
    if (!gHost) return 0;
    if (what == 0 && gCeWhoNew) gCeWhoNew->check = 0;   // chosen, but it could not be queued: its member goes with it
    if (what != 2) gCeWhoNew = 0;
    const bool email = gCeMailNew;
    if (what == 0) CeMailUnbuy();
    if (what != 2) gCeMailNew = false;
    wchar_t text[400], dollars[24];
    CeDollars(paid, dollars, 24);
    if (what == 1 && email)
        wcsncpy_s(text, 400, TRW(L"Your custom event is on its way. It comes as an e-mail: drop a family member on the "
                                 L"computer to read it."), _TRUNCATE);
    else if (what == 1)
        wcsncpy_s(text, 400, TRW(L"Your custom event is on its way."), _TRUNCATE);
    else if (what == 3 && paid > 0)
        _snwprintf_s(text, 400, _TRUNCATE, TRW(L"32 bought events are already waiting to happen, so no more can be "
                                               L"queued now. Your %s was given back."), dollars);
    else if (what == 3)
        wcsncpy_s(text, 400, TRW(L"32 bought events are already waiting to happen, so no more can be queued now. "
                                 L"Nothing was charged."), _TRUNCATE);
    else if (what == 2 && paid > 0)
        _snwprintf_s(text, 400, _TRUNCATE, TRW(L"Your custom event could not happen, so it was not played. Your %s "
                                               L"was given back."), dollars);
    else if (what == 2)
        wcsncpy_s(text, 400, TRW(L"Your custom event could not happen, so it was not played. Nothing was charged."),
                  _TRUNCATE);
    else if (paid > 0)
        _snwprintf_s(text, 400, _TRUNCATE, TRW(L"No custom event was queued. Your %s was given back."), dollars);
    else
        wcsncpy_s(text, 400, TRW(L"No custom event was queued. Nothing was charged."), _TRUNCATE);
    LeaveFullscreen windowed;
    CeMessageTitled(GetActiveWindow(), text, TRW(L"Custom Event"), MB_OK | MB_ICONINFORMATION);
    return 1;
}

// An event's fingerprint: FNV-1a of its title and its first page's text, never 0. The executable keeps it with a
// waiting pick, so a pick plays only that same event, even when the player's Custom Events folder (or a newer DLL's
// More Events list) changed the events' order meanwhile (Codex on #611).
static int CeFingerprint(const wchar_t *title, const wchar_t *text) {
    unsigned h = 2166136261u;
    for (const wchar_t *s = title; s && *s; ++s) { h ^= (unsigned)*s; h *= 16777619u; }
    h ^= 0xFFFFu; h *= 16777619u;
    for (const wchar_t *s = text; s && *s; ++s) { h ^= (unsigned)*s; h *= 16777619u; }
    return h ? (int)h : 1;
}

// More Events: event (or mixer) `index`'s fingerprint, 0 for no such event. A mixer's text is put together each time,
// so its title and its place among the mixers stand for it.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreCheck(int index) {
    if (!gHost || !gMoreOn || index < 0 || index >= ME_ALL) return 0;
    if (MeIsMixer(index)) {
        int h = CeFingerprint(MeTitle(index), 0) ^ (0x40000 + index - ME_COUNT);
        return h ? h : 1;
    }
    return CeFingerprint(gMoreEvents[index].title, gMoreEvents[index].page ? gMoreEvents[index].page->text : L"");
}

// Each custom event's fingerprint, made once (gCustomChecks, above): the files are read once and the events change
// after only when the player saves or deletes a written one (CeSaveWritten makes them again), so a waiting pick's
// delivery (B200CustomEvents_CustomFind) never hashes every title and first page again (up to 400 x 20,000 letters).
#ifdef B200CUSTOMEVENTS_TEST
static int gTestFingerprints;
#endif

// Custom event `index`'s fingerprint (of the list just shown by B200CustomEvents_Choose), 0 for no such event.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomCheck(int index) {
    if (!gHost || index < 0 || index >= gCustomEventCount) return 0;
    if (gCustomChecksMade != gCustomEventCount) {
        for (int i = 0; i < gCustomEventCount; ++i) {
            const CeEvent &e = gCustomEvents[i];
            gCustomChecks[i] = CeFingerprint(e.title, e.pageCount > 0 ? e.pages[0].text : L"");
#ifdef B200CUSTOMEVENTS_TEST
            ++gTestFingerprints;
#endif
        }
        gCustomChecksMade = gCustomEventCount;
    }
    return gCustomChecks[index];
}

// The custom event with that fingerprint in the file as it is now: its number, or -1 when it is gone.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomFind(int check) {
    if (!gHost || !check) return -1;
    LoadCustomEvents();
    for (int i = 0; i < gCustomEventCount; ++i)
        if (B200CustomEvents_CustomCheck(i) == check) return i;
    CeMailGone(check);                  // the executable gives its money back
    return -1;
}

// The picked custom event, now (the store is closed): 1 when it was played, or its e-mail is on the computer.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomPlay(int index) {
    if (!gHost) return 0;
    LoadCustomEvents();
    if (index < 0 || index >= gCustomEventCount) return 0;
    const int check = B200CustomEvents_CustomCheck(index), posted = CeMailPost(check);
    if (posted >= 0) return posted;
    for (int i = index; CeIsEmail(gCustomEvents[index]); ++i) {   // bought as a popup: one with the same words
        if (i >= gCustomEventCount) return 0;                     // an e-mail is never shown as a popup
        if (!CeIsEmail(gCustomEvents[i]) && B200CustomEvents_CustomCheck(i) == check) index = i;
    }
    return PlayCustomEvent(index) ? 1 : 0;   // 0: the game's popup could not show it
}

#ifdef B200CUSTOMEVENTS_TEST
// The test harness: the reader and the filters without a game.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_TestLoad(const wchar_t *folder) {
    (void)folder;
    LoadCustomEvents();
    return gCustomEventCount;
}
#endif

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        gModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
