// vf2customevents_b200.dll -- Custom Events and Content Filters for the B200 Virtual Families 2 executable.
//
// The Virtual Families 1 patcher's Custom Events (native/vf1fun/custom_events.inc, PR #113), itself the Virtual
// Villagers patcher's Custom Island Events, content filters and Scrolling Popups. The compiled file's reader, this
// DLL's own random numbers and the popups are the Virtual Families 1 code; src/vf2_custom_events.py is the format,
// its checks and the compiler (the same in both games).
//
// The executable holds every game call. This DLL has NO game address: the executable's dormant .vf2cuev loader (one
// byte, the Custom Events setting) loads it in theGame::Init's wrapper and hands it a VF2CustomEventsHost: the event
// list and its end, and three callbacks the executable implements with the game's own classes (the family members at
// home, a member's name, and one effect). The store's Special Upgrades row "Custom Events" (listed only while the
// byte is 1) calls B200CustomEvents_Play after the store took its price (Pick an Event's: $2,000, free with Free and
// Guaranteed Cheats, times the price cheats and the Prices slider); nothing played gives the money back.
//
// MORE EVENTS ("More Events.ini" beside this DLL, written by the patcher only while More Events is on: [MoreEvents]
// On=1, Notes=0/1, EveryEventCanHappen=0/1: Every Random Event Can Happen). Forty added Random Events
// (src/vf2_more_events.py, generated into b200moreevents_data.inc by runtime/tools/gen_vf2_more_events.py) need
// host version 2 (its query and family-name calls). UpdateScene's natural
// FireEvent and FireEmailEvent calls are retargeted to executable helpers that ask B200CustomEvents_Natural first: a
// share drawn in 30..50 is rolled with this DLL's own random numbers, and on a pass an eligible added event of the
// same kind (all equally likely) plays in place of the stock one; otherwise the game's own call runs unchanged.
// Pick an Event lists them after the stock events (B200CustomEvents_MoreCount/_MoreLabel/_MorePlay).
//
// CONTENT FILTERS ("Content Filters.ini" beside this DLL, written by the patcher only while the Content Filters row
// is on: [ContentFilters] F01..F28 = 1 for a ticked filter). The game's own events whose words or effects touch a
// ticked filter (StockEventFilters, src/vf2_custom_events.py STOCK_EVENT_FILTERS bit for bit) are taken out of
// CIslandEvents::mEventList once, at startup: the game's scan skips an empty entry (the same rule Pick an Event
// uses), so the natural draw, Roll the Dice and Pick an Event never show them. The list is a global the game builds
// before theGame::Init and never saves; the filtered objects are kept here and never freed.
//
// CUSTOM EVENTS ("Custom Events.dat" beside this DLL, compiled by the patcher): a custom event happens only when the
// player picks it, so it is never part of the game's random draw and the game's own events keep exactly their odds.
// With host version 3 every event (custom and More Events) shows in the game's own island-event popup (or, for an
// Email Event, the game's e-mail look once a family member reads the e-mail at the computer), drawn by the executable
// (VF2CustomEventsHost::popup), in the game's own fonts; its text scrolls there, so no text is ever cut. No event is
// ever drawn in a Windows font then: one the popup refuses is not shown and makes no effect. Only an older executable
// (host version 1 or 2) gets this DLL's own window. The person ({name}, the
// "person" effects), an outcome among several and an amount "5 to 50" come from this DLL's own random numbers: the
// game's rand() is never called more often.

#define WIN32_LEAN_AND_MEAN
#ifndef B200CUSTOMEVENTS_TEST
#define ISOLATION_AWARE_ENABLED 1
#endif
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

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
    // -1 when the dialog could not be made (this DLL's window shows it then)
    int (__cdecl *popup)(const VF2CustomEventsPopup *popup);
};
static const VF2CustomEventsHost *gHost;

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
// the game's global, built before theGame::Init: a missing entry means another layout, which is left as it is).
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
struct CeEffect { int code, a, b, target; };
struct CeOutcome { int weight, next, effectCount; wchar_t *result; CeEffect *effects; };
struct CeChoice { wchar_t *label; int outcomeCount; CeOutcome *outcomes; };
struct CePage { wchar_t *text; int choiceCount; CeChoice *choices; };
struct CeEvent { wchar_t *title; bool risky; int pageCount; CePage *pages; };
enum { CE_MAX_EVENTS = 200, CE_MAX_PAGES = 32, CE_MAX_CHOICES = 4, CE_MAX_OUTCOMES = 8, CE_MAX_EFFECTS = 16 };
enum { CE_MONEY = 1, CE_FOOD, CE_FOOD_SET, CE_HAPPINESS, CE_HEALTH, CE_ENERGY, CE_FED, CE_SICK, CE_CURE, CE_PROMOTE,
       CE_HOUSE_MESS, CE_WEEDS, CE_CLEAN_HOUSE, CE_CLEAN_YARD };
static CeEvent gCustomEvents[CE_MAX_EVENTS];
static int gCustomEventCount;
static bool gCustomEventsLoaded;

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

// Reads the whole file; an event that is not complete or breaks a limit stops the reading (the earlier ones stay).
static void LoadCustomEvents() {
    if (gCustomEventsLoaded) return;
    gCustomEventsLoaded = true;
    wchar_t path[MAX_PATH];
    if (!FolderFile(path, L"Custom Events.dat")) return;
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (f == INVALID_HANDLE_VALUE) return;
    DWORD size = GetFileSize(f, 0), got = 0;
    char *data = size != INVALID_FILE_SIZE && size < (64u << 20) ? (char *)malloc(size + 1) : 0;
    bool read = data && ReadFile(f, data, size, &got, 0) && got == size;
    CloseHandle(f);
    if (!read) { free(data); return; }
    data[size] = 0;
    char *line = data, *field[6];
    int len[6];
    bool header = false;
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
        int n = CeFields(line, field, len, 6);
        char kind = len[0] == 1 ? field[0][0] : 0;
        if (!header) {
            header = n == 2 && len[0] == 5 && strncmp(field[0], "VF2CE", 5) == 0 && atoi(field[1]) == 1;
            if (!header) bad = true;
        } else if (kind == 'E' && n == 4 && !pages && !choices && !outcomes && !effects
                   && gCustomEventCount < CE_MAX_EVENTS) {
            int count = atoi(field[3]);
            if (count < 1 || count > CE_MAX_PAGES) { bad = true; break; }
            ev = &gCustomEvents[gCustomEventCount];
            ev->title = CeText(field[1], len[1]);
            ev->risky = field[2][0] == '1';
            ev->pageCount = 0;
            ev->pages = (CePage *)calloc(count, sizeof(CePage));
            pages = count;
            if (!ev->title || !ev->pages) bad = true;
        } else if (kind == 'P' && n == 3 && ev && pages && !choices && !outcomes && !effects) {
            int count = atoi(field[2]);
            if (count < 0 || count > CE_MAX_CHOICES) { bad = true; break; }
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
        } else if (kind == 'O' && n == 5 && choice && outcomes && !effects) {
            int count = atoi(field[3]);
            if (count < 0 || count > CE_MAX_EFFECTS) { bad = true; break; }
            outcome = &choice->outcomes[choice->outcomeCount++];
            --outcomes;
            outcome->weight = atoi(field[1]);
            outcome->next = atoi(field[2]);
            outcome->result = CeText(field[4], len[4]);
            outcome->effects = count ? (CeEffect *)calloc(count, sizeof(CeEffect)) : 0;
            outcome->effectCount = 0;
            effects = count;
            if (outcome->weight < 1 || outcome->next < -1 || outcome->next >= CE_MAX_PAGES || !outcome->result
                || (count && !outcome->effects))
                bad = true;
        } else if (kind == 'X' && n == 5 && outcome && effects) {
            CeEffect *x = &outcome->effects[outcome->effectCount++];
            --effects;
            x->code = atoi(field[1]); x->a = atoi(field[2]); x->b = atoi(field[3]); x->target = atoi(field[4]);
            if (x->code < CE_MONEY || x->code > CE_CLEAN_YARD) bad = true;
        } else if (n == 1 && len[0] == 0) {
            // a blank line
        } else {
            bad = true;
        }
        if (!bad && ev && !pages && !choices && !outcomes && !effects) { ++gCustomEventCount; ev = 0; }
        line = next;
    }
    free(data);
    // an outcome's next page must be one of its event's pages: an event that breaks it is dropped (with the rest)
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        for (int p = 0; p < v.pageCount; ++p)
            for (int c = 0; c < v.pages[p].choiceCount; ++c)
                for (int o = 0; o < v.pages[p].choices[c].outcomeCount; ++o)
                    if (v.pages[p].choices[c].outcomes[o].next >= v.pageCount) { gCustomEventCount = e; return; }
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

static int CeAmount(const CeEffect &x) { return x.a + (int)CeRandom((unsigned)(x.b - x.a + 1)); }

static int ClampTo(int v, int low, int high) { return v < low ? low : v > high ? high : v; }

// ---- More Events' own effects (src/vf2_more_events.py MORE_CODES), through the executable's version 2 effect
enum { ME_COLLECTIBLE = 15, ME_TRAY_ITEM, ME_REMOVE_SOCK, ME_GROUP, ME_WEATHER, ME_EVENT_DONE };
static void MeApply(const CeEffect &x) {
    if (!gHost || gHost->version < 2) return;
    switch (x.code) {
    case ME_COLLECTIBLE: gHost->effect(ME_COLLECTIBLE, 0, -1); return;        // Oh! A collectible!'s own spawn
    // A Small Package's list: its items 24..29 (the event draws one of the six with the game's numbers; here this
    // DLL's own draw it).
    case ME_TRAY_ITEM: gHost->effect(ME_TRAY_ITEM, 24 + (int)CeRandom(6), -1); return;
    case ME_REMOVE_SOCK: gHost->effect(ME_REMOVE_SOCK, ClampTo(x.a, 1, 15), -1); return;
    case ME_GROUP: gHost->effect(ME_GROUP, x.a == 2 ? 2 : 1, -1); return;    // 1 TV Night's, 2 The Rare Bird's
    // The Weather Machine's own two (Raining 2 or Foggy 4), one of them drawn here.
    case ME_WEATHER: gHost->effect(ME_WEATHER, CeRandom(2) ? 4 : 2, -1); return;
    }
}

// One effect: the house's (money, food, mess, cleaning) through the executable at slot -1, or each person's.
static void CeApply(const CeEffect &x, int person) {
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
    if (x.code > CE_CLEAN_YARD) { MeApply(x); return; }   // More Events' own effects
    int amount = x.code == CE_SICK ? x.a : ClampTo(x.a, -100, 100);
    if (x.code == CE_SICK && amount != 2 && amount != 5 && amount != 6) return;
    if (x.target == 1 || x.target == 2) {     // everyone at home; 2: everyone but the event's person (More Events)
        int slots[30];
        int n = gHost->people(slots, 30);
        for (int k = 0; k < n && k < 30; ++k)
            if (x.target == 1 || slots[k] != person) gHost->effect(x.code, amount, slots[k]);
    } else if (person >= 0) {
        gHost->effect(x.code, amount, person);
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

// "{name}" becomes the person's name (or "someone" with nobody at home); a new string the caller frees.
static wchar_t *CeWithName(const wchar_t *text, int person) {
    wchar_t whole[64];
    const wchar_t *name = person >= 0 ? PersonName(person, whole, 64) : TRW(L"someone");
    wchar_t who[128];
    wcscpy_s(who, 128, name ? name : L"");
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

// One question: its text, up to four choices and each one's result. With the game's popup (host version 3) all of it
// is one popup (the result replaces the text after the click, as in the game's own events); without it, this DLL's
// window asks and then shows the result in a second window, as before. The choice made (0 with no choices).
static int CeAsk(const wchar_t *title, const wchar_t *text, int person, bool email, int count,
                 const wchar_t *const *labels, const wchar_t *const *results) {
    if (count < 0) count = 0;
    if (count > CE_MAX_CHOICES) count = CE_MAX_CHOICES;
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
            pick = gHost->popup(&p);
        }
        for (int k = 0; k < 2 + 2 * CE_MAX_CHOICES; ++k) free(owned[k]);
        if (pick >= 0) return count ? (pick < count ? pick : 0) : 0;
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

static int CeRollOutcome(const CeChoice &c) {
    int total = 0;
    for (int o = 0; o < c.outcomeCount; ++o) total += c.outcomes[o].weight;
    int roll = (int)CeRandom((unsigned)total);
    for (int o = 0; o < c.outcomeCount; ++o) {
        roll -= c.outcomes[o].weight;
        if (roll < 0) return o;
    }
    return c.outcomeCount - 1;
}

// A family member at home, by this DLL's own random numbers (-1: nobody).
static int CePickPerson() {
    int present[30];
    int n = gHost ? gHost->people(present, 30) : 0;
    return n > 0 ? present[CeRandom((unsigned)n)] : -1;
}

// Pick an Event's price: free with Free and Guaranteed Cheats, else x the Prices slider (PickAnEventCost).
// ---- the list (the Special Upgrades row was bought: the store took its price already)
static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {
    switch (msg) {
    case WM_INITDIALOG: {
        HWND list = GetDlgItem(dlg, ID_CE_LIST);
        for (int i = 0; i < gCustomEventCount; ++i) {
            int row = (int)SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)gCustomEvents[i].title);
            if (row >= 0) SendMessageW(list, LB_SETITEMDATA, row, i);
        }
        SendMessageW(list, LB_SETCURSEL, 0, 0);
        SetDlgItemTextW(dlg, ID_CE_NOTE, gCustomEventCount
            ? TRW(L"Your own events, from the patcher's Custom Events folder. The picked one happens at once. Close "
                  L"without playing one and your money is given back.")
            : TRW(L"No custom events yet. Write them in the patcher's Custom Events folder (see the example file "
                  L"there), then click Enable/Disable Patches. Your money is given back."));
        EnableWindow(GetDlgItem(dlg, ID_CE_PLAY), gCustomEventCount > 0);
        return TRUE;
    }
    case WM_COMMAND:
        if (LOWORD(wp) == ID_CE_PLAY || (LOWORD(wp) == ID_CE_LIST && HIWORD(wp) == LBN_DBLCLK)) {
            HWND list = GetDlgItem(dlg, ID_CE_LIST);
            int row = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
            if (row < 0) break;
            int index = (int)SendMessageW(list, LB_GETITEMDATA, row, 0);
            if (index < 0 || index >= gCustomEventCount) break;
            // The Virtual Villagers patcher's rule for risky (never crashing) effects: allowed, at the player's own risk.
            if (gCustomEvents[index].risky
                && MessageBoxW(dlg, TRW(L"This event can lower health or set the food to 0. Do this at your own risk?"),
                               TRW(L"Virtual Families 2 Fun Patcher"),
                               MB_OKCANCEL | MB_DEFBUTTON2 | MB_ICONWARNING) != IDOK)
                break;
            EndDialog(dlg, 2 + index);
        } else if (LOWORD(wp) == IDOK || LOWORD(wp) == IDCANCEL) {
            EndDialog(dlg, 0);
        }
        return TRUE;
    case WM_CLOSE: EndDialog(dlg, 0); return TRUE;
    }
    return FALSE;
}

static Template &CustomEventsTemplate() {
    static Template t;
    t.Begin(TRW(L"Custom Events"), 300, 222);
    t.Item(LISTBOX, LBS_NOTIFY | WS_VSCROLL | WS_BORDER | WS_TABSTOP, 10, 10, 280, 150, ID_CE_LIST, L"");
    t.Item(STATIC, SS_LEFT, 10, 164, 280, 32, ID_CE_NOTE, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 10, 200, 90, 16, ID_CE_PLAY, TRW(L"Play This Event"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 215, 200, 75, 16, IDOK, TRW(L"Close"));
    return t;
}

// The picked event, page by page (once the store is closed: the executable delivers it). Each page is one popup: its
// text and choices, then the chosen one's result in the same popup. Each choice's outcome is drawn before the popup
// (so its result can follow the click); only the chosen one's effects are made. A page whose one choice has no label
// shows OK, and its outcome's result, if any, in a popup of its own, as before.
// False when its first page could not be shown (the game's popup refused it): nothing happened then.
static bool PlayCustomEvent(int index) {
    if (index < 0 || index >= gCustomEventCount) return false;
    const CeEvent &ev = gCustomEvents[index];
    int person = CePickPerson();
    int page = 0;
    for (int steps = 0; page >= 0 && page < ev.pageCount && steps < CE_MAX_PAGES; ++steps) {
        const CePage &p = ev.pages[page];
        page = -1;
        int count = p.choiceCount < CE_MAX_CHOICES ? p.choiceCount : CE_MAX_CHOICES;
        if (count <= 0) {
            if (CeAsk(ev.title, p.text, person, false, 0, 0, 0) == CE_NOT_SHOWN && steps == 0) return false;
            break;
        }
        bool labelled = p.choices[0].label[0] != 0;
        int outcome[CE_MAX_CHOICES];
        const wchar_t *labels[CE_MAX_CHOICES], *results[CE_MAX_CHOICES];
        for (int c = 0; c < count; ++c) {
            outcome[c] = CeRollOutcome(p.choices[c]);
            labels[c] = p.choices[c].label;
            results[c] = p.choices[c].outcomes[outcome[c]].result;
        }
        int pick = labelled ? CeAsk(ev.title, p.text, person, false, count, labels, results)
                            : CeAsk(ev.title, p.text, person, false, 0, 0, 0);
        if (pick == CE_NOT_SHOWN) return steps > 0;   // not shown: none of this page's effects
        if (pick < 0 || pick >= count) pick = 0;
        const CeOutcome &o = p.choices[pick].outcomes[outcome[pick]];
        for (int k = 0; k < o.effectCount; ++k) CeApply(o.effects[k], person);
        if (!labelled && o.result[0]) CeAsk(ev.title, o.result, person, false, 0, 0, 0);
        page = o.next;
    }
    return true;
}

// ---------------------------------------------------------------- More Events (src/vf2_more_events.py)
// The owner's 40 new Random Events, the Virtual Villagers patcher's "More Island Events" for this game. They are
// Custom Events' own structures (b200moreevents_data.inc, written by runtime/tools/gen_vf2_more_events.py), shown in
// the same popups with the same effects, and they come in two ways only:
//
//   * NATURALLY (B200CustomEvents_Natural): the executable asks at each natural popup (theMainScene::UpdateScene's
//     FireEvent call) and each opened e-mail (its FireEmailEvent call). The share is drawn each time in
//     ME_REPLACE_LOW..ME_REPLACE_HIGH (30..50 in 100), then rolled; on a pass one added event of the same kind that
//     can happen now is played, every one of them equally likely. When none can, or the roll fails, the game's own
//     call runs exactly as before, so the game's own events keep their own odds among themselves;
//   * PICK AN EVENT (B200CustomEvents_MoreCount / _MoreLabel / _MorePlay): listed after the game's own events.
//
// Every roll and draw (the share, the roll, the event, the person, an outcome, an amount "5 to 50", the tray item and
// the weather) is CeRandom, this DLL's own numbers: the game's rand() is never called for them. An added event counts
// the game's two event achievements as the game's FireEvent counts a natural one, and the Family History log writes
// it as a Random Event (vf2history_b200.dll's B200History_AddedEvent).
//
// "More Events.ini" beside this DLL (written by the patcher only while More Events and Custom Events are both on):
// [MoreEvents] On=1, Notes=1 with Content Notes. Without it, or with a version 1 executable, nothing here happens.

// A More Events text: its English is the key the patch-strings list holds (runtime/tools/gen_vf2_patch_strings.py
// reads TRN as it reads TRW); it is translated with TRW where it is shown.
#define TRN(text) text

struct MeInfo {
    const wchar_t *title;
    int kind;                    // 1 an Email Event, 2 a Popup Event
    int ageLow, ageHigh;         // the person's age [low, high) in the game's age units (20 a year); -1: no bound
    unsigned needs;              // bit k: src/vf2_more_events.py NEEDS k
    unsigned filters;            // the event's own Content Filters (bit k = F(k+1))
    unsigned outcomeFilters[CE_MAX_CHOICES * CE_MAX_OUTCOMES];   // each outcome's, in choice order
    unsigned char conditions[CE_MAX_CHOICES * CE_MAX_OUTCOMES];  // each outcome's If: (CONDITIONS; 0 none)
    const wchar_t *note;         // "Content note: ..." or 0
    CePage *page;
};
#include "b200moreevents_data.inc"

// The executable's version 2 query (VF2CustomEventsQuery): what the game is now.
enum { ME_Q_AGE = 1, ME_Q_GENDER, ME_Q_TV, ME_Q_NIGHT, ME_Q_WEATHER, ME_Q_WEEDS, ME_Q_TRASH, ME_Q_TRAY_FREE };
enum { ME_NEED_TV = 1, ME_NEED_NIGHT, ME_NEED_TWO_PEOPLE, ME_NEED_RAIN_OR_STORM, ME_NEED_SNOW, ME_NEED_NORMAL_OR_SUNNY };

static bool gMoreOn, gMoreNotes, gEveryEventCanHappen;

// Every Random Event Can Happen (the row every_event_can_happen; the patcher writes EveryEventCanHappen=1 in More
// Events.ini while it is on). An added event then skips its Who: ages and every Needs: but a TV (an event that shows
// the TV needs one); a package still needs a free tray slot.
static bool MeEveryEventCanHappen(const wchar_t *ini) {
    return GetPrivateProfileIntW(L"MoreEvents", L"EveryEventCanHappen", 0, ini) == 1;
}

static void ReadMoreEvents() {
    gMoreOn = gMoreNotes = gEveryEventCanHappen = false;
    wchar_t path[MAX_PATH];
    if (!gHost || gHost->version < 2 || !FolderFile(path, L"More Events.ini")) return;
    gMoreOn = GetPrivateProfileIntW(L"MoreEvents", L"On", 0, path) == 1;
    gMoreNotes = GetPrivateProfileIntW(L"MoreEvents", L"Notes", 0, path) == 1;
    gEveryEventCanHappen = MeEveryEventCanHappen(path);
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

static int MeFirstOutcome(const MeInfo &m, int choice) {   // the choice's first outcome in the flat (choice) order
    int flat = 0;
    for (int c = 0; c < choice; ++c) flat += m.page[0].choices[c].outcomeCount;
    return flat;
}

// An outcome's If: (src/vf2_more_events.py CONDITIONS): the weeds in the yard and the trash in the house now.
static bool MeConditionHolds(int condition) {
    if (!condition) return true;
    int weeds = gHost->query(ME_Q_WEEDS, -1), trash = gHost->query(ME_Q_TRASH, -1);
    switch (condition) {
    case 1: return weeds <= 5;                    // at most 5 weeds
    case 2: return weeds > 5;                     // more than 5 weeds
    case 3: return weeds == 0 && trash == 0;      // no weeds and no trash
    case 4: return weeds > 0 || trash > 0;        // weeds or trash
    }
    return false;
}

// The ticked Content Filters keep the event out: its own filters, or a choice whose every outcome they drop (as
// src/vf2_custom_events.py apply_filters keeps a custom event out).
static bool MeKeptOut(const MeInfo &m) {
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

// The person an added event picks now (-1: it can't happen now): the Content Filters leave it, its Needs: are met,
// and a family member at home is of its Who: ages (drawn among them).
static int MeCanHappen(const MeInfo &m) {
    if (!gHost || gHost->version < 2 || MeKeptOut(m)) return -1;
    int people[30];
    int n = gHost->people(people, 30);
    if (n <= 0) return -1;
    if (n > 30) n = 30;
    bool every = gEveryEventCanHappen;
    if (MeNeeds(m, ME_NEED_TV) && !gHost->query(ME_Q_TV, -1)) return -1;
    if (!every) {
        int weather = gHost->query(ME_Q_WEATHER, -1);     // 0 Normal, 1 Sunny, 2 Raining, 3 Stormy, 4 Foggy, 5 Snowing
        if (MeNeeds(m, ME_NEED_NIGHT) && !gHost->query(ME_Q_NIGHT, -1)) return -1;
        if (MeNeeds(m, ME_NEED_TWO_PEOPLE) && n < 2) return -1;
        if (MeNeeds(m, ME_NEED_RAIN_OR_STORM) && weather != 2 && weather != 3) return -1;
        if (MeNeeds(m, ME_NEED_SNOW) && weather != 5) return -1;
        if (MeNeeds(m, ME_NEED_NORMAL_OR_SUNNY) && weather != 0 && weather != 1) return -1;
    }
    // A tray item needs a free tray slot, as the game's own A Small Package (its AddItem gives nothing without one).
    if (MeHasEffect(m, ME_TRAY_ITEM) && !gHost->query(ME_Q_TRAY_FREE, -1)) return -1;
    int fit[30], k = 0;
    for (int i = 0; i < n; ++i) {
        int age = gHost->query(ME_Q_AGE, people[i]);
        if (every || ((m.ageLow < 0 || age >= m.ageLow) && (m.ageHigh < 0 || age < m.ageHigh))) fit[k++] = people[i];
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

// {name}: the person's name; with Last Names on, the part before the last name. {family}: with Last Names on, the
// person's last name (the part after the name's last space); else the family's name, the save's player name.
static void MeNames(int person, wchar_t *name, wchar_t *family, int cap) {
    PersonName(person, name, cap);
    family[0] = 0;
    wchar_t *space = wcsrchr(name, L' ');
    if (MeLastNamesOn() && space && space[1] && space > name) {
        wcscpy_s(family, cap, space + 1);
        *space = 0;
        return;
    }
    const char *stored = gHost && gHost->familyName ? gHost->familyName() : 0;
    if (stored) {
        int n = 0;
        while (n < 20 && stored[n]) ++n;
        MeStoredText(stored, n, family, cap);
    }
}

// The text with every placeholder filled for the person and "\n" as the text box's line break; a new string the
// caller frees.
static wchar_t *MeFill(const wchar_t *text, int person) {
    wchar_t name[64], family[64];
    MeNames(person, name, family, 64);
    bool she = gHost && gHost->query && person >= 0 && gHost->query(ME_Q_GENDER, person) == 1;
    const wchar_t *keys[] = { L"{name}", L"{family}", L"{he}", L"{He}", L"{his}", L"{His}", L"{him}", L"{Him}",
                              L"{himself}" };
    const wchar_t *words[] = {
        name[0] ? name : TRW(L"someone"), family,
        she ? TRW(L"she") : TRW(L"he"), she ? TRW(L"She") : TRW(L"He"),
        she ? TRW(L"her") : TRW(L"his"), she ? TRW(L"Her") : TRW(L"His"),
        she ? TRW(L"her") : TRW(L"him"), she ? TRW(L"Her") : TRW(L"Him"),
        she ? TRW(L"herself") : TRW(L"himself"),
    };
    const int count = (int)(sizeof(keys) / sizeof(keys[0]));
    size_t longest = 2;
    for (int k = 0; k < count; ++k) if (wcslen(words[k]) > longest) longest = wcslen(words[k]);
    size_t cap = wcslen(text) * (longest + 2) + 1;   // a placeholder is at least 4 letters; a line break 2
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
static int MeRollOutcome(const MeInfo &m, int pick) {
    const CeChoice &c = m.page[0].choices[pick];
    int first = MeFirstOutcome(m, pick), total = 0;
    bool usable[CE_MAX_OUTCOMES] = { false };
    for (int o = 0; o < c.outcomeCount && o < CE_MAX_OUTCOMES; ++o) {
        usable[o] = !(m.outcomeFilters[first + o] & gContentFilters) && MeConditionHolds(m.conditions[first + o]);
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
// only its effects are made. An event with one unlabelled choice shows OK, and its outcome's words, if any, in a
// popup of their own, as before. The choice made (0 A, 1 B ...), or -1 for an event with one OK.
static int MePlay(int index, int person) {
    const MeInfo &m = gMoreEvents[index];
    const CePage &src = m.page[0];
    int choiceCount = src.choiceCount < CE_MAX_CHOICES ? src.choiceCount : CE_MAX_CHOICES;
    bool labelled = choiceCount > 0 && src.choices[0].label[0];
    int outcome[CE_MAX_CHOICES];
    const wchar_t *labels[CE_MAX_CHOICES], *results[CE_MAX_CHOICES];
    for (int k = 0; k < choiceCount; ++k) {
        outcome[k] = MeRollOutcome(m, k);
        labels[k] = TRW(src.choices[k].label);
        const wchar_t *result = outcome[k] >= 0 ? src.choices[k].outcomes[outcome[k]].result : L"";
        results[k] = result[0] ? TRW(result) : L"";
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
    gMeFill = true;
    int pick = labelled ? CeAsk(title, withNote ? withNote : text, person, email, choiceCount, labels, results)
                        : CeAsk(title, withNote ? withNote : text, person, email, 0, 0, 0);
    if (pick == CE_NOT_SHOWN) {                // the game's popup refused it: nothing happened
        gMeFill = false;
        free(withNote);
        return CE_NOT_SHOWN;
    }
    if (pick < 0 || pick >= choiceCount) pick = 0;
    if (choiceCount > 0 && outcome[pick] >= 0) {
        const CeOutcome &out = src.choices[pick].outcomes[outcome[pick]];
        for (int k = 0; k < out.effectCount; ++k) CeApply(out.effects[k], person);
        if (!labelled && results[pick][0]) CeAsk(title, results[pick], person, email, 0, 0, 0);
    }
    gMeFill = false;
    free(withNote);
    return labelled ? pick : -1;
}

// The Family History log's Random Event record (vf2history_b200.dll, when it is loaded): the kind, the English title
// (the log is written in English) and the choice.
static void MeLog(int index, int choice) {
    HMODULE history = GetModuleHandleW(L"vf2history_b200.dll");
    typedef void (__cdecl *AddedFn)(int email, const char *title, int choice);
    AddedFn added = history ? (AddedFn)GetProcAddress(history, "B200History_AddedEvent") : 0;
    if (!added) return;
    char title[256];
    if (!WideCharToMultiByte(CP_UTF8, 0, gMoreEvents[index].title, -1, title, (int)sizeof(title), 0, 0)) return;
    added(gMoreEvents[index].kind == 1, title, choice);
}

// False when the game's popup could not show it: nothing happened (not counted, not logged).
static bool MeHappen(int index, int person) {
    int choice = MePlay(index, person);
    if (choice == CE_NOT_SHOWN) return false;
    gHost->effect(ME_EVENT_DONE, 0, -1);    // the game's two event achievements, as its FireEvent counts an event
    MeLog(index, choice);
    return true;
}

// The n-th event Pick an Event lists (the Content Filters leave it), or -1.
static int MeListed(int n) {
    if (!gHost || !gMoreOn || n < 0) return -1;
    for (int i = 0; i < ME_COUNT; ++i)
        if (!MeKeptOut(gMoreEvents[i]) && n-- == 0) return i;
    return -1;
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

// ---------------------------------------------------------------- More Events: the executable's calls
// A natural event is due (kind 1: the player opened an Email Event's e-mail; 2: a Popup Event). 1 when an added event
// was played instead (the executable then skips the game's own call), 0 when the game's own event comes.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Natural(int kind) {
    if (!gHost || !gMoreOn || (kind != 1 && kind != 2)) return 0;
    int share = ME_REPLACE_LOW + (int)CeRandom((unsigned)(ME_REPLACE_HIGH - ME_REPLACE_LOW + 1));
    if ((int)CeRandom(100) >= share) return 0;
    int which[ME_COUNT], who[ME_COUNT], n = 0;
    for (int i = 0; i < ME_COUNT; ++i) {
        if (gMoreEvents[i].kind != kind) continue;
        int person = MeCanHappen(gMoreEvents[i]);
        if (person >= 0) { which[n] = i; who[n] = person; ++n; }
    }
    if (!n) return 0;
    int k = (int)CeRandom((unsigned)n);
    return MeHappen(which[k], who[k]) ? 1 : 0;   // not shown: the game's own event comes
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
    swprintf(line, 256, L"%s: %s", gMoreEvents[index].kind == 1 ? TRW(L"Email Event") : TRW(L"Popup Event"),
             TRW(gMoreEvents[index].title));
    int written = WideCharToMultiByte(MeUnicodeText() ? CP_UTF8 : 1252, 0, line, -1, out, cap, 0, 0);
    if (written <= 0) { out[0] = 0; return 0; }
    return written - 1;
}

// The picked one: 1 when it happened (counted and logged as a natural one), 0 when it can't happen now.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MorePlay(int n) {
    int index = MeListed(n);
    if (index < 0) return 0;
    int person = MeCanHappen(gMoreEvents[index]);
    if (person < 0) return 0;
    return MeHappen(index, person) ? 1 : 0;
}

// Pick an Event, host version 3: the executable keeps the pick and plays it later (a Popup Event once the store is
// closed, an Email Event when a family member reads the e-mail at the computer), so it asks by the event's own number
// (its place in the More Events list, the same in every session): the n-th listed one's number, or -1.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreIndex(int n) {
    return MeListed(n);
}

// Its kind: 1 an Email Event, 2 a Popup Event, 0 no such event (or More Events off).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreKind(int index) {
    if (!gHost || !gMoreOn || index < 0 || index >= ME_COUNT) return 0;
    return gMoreEvents[index].kind;
}

// 1 when it can happen now (the Content Filters leave it, its Needs: are met, someone is of its Who: ages).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MoreCan(int index) {
    if (!gHost || !gMoreOn || index < 0 || index >= ME_COUNT) return 0;
    return MeCanHappen(gMoreEvents[index]) >= 0 ? 1 : 0;
}

// The kept pick, now: 1 when it happened (counted and logged as a natural one), 0 when it can't happen now.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_MorePlayIndex(int index) {
    if (!gHost || !gMoreOn || index < 0 || index >= ME_COUNT || MeKeptOut(gMoreEvents[index])) return 0;
    int person = MeCanHappen(gMoreEvents[index]);
    if (person < 0) return 0;
    return MeHappen(index, person) ? 1 : 0;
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

// Host version 3: the list only (the Special Upgrades row was bought). The picked event's number + 1, or 0 when none
// was picked (the executable gives the money back). The executable plays it once the store is closed
// (B200CustomEvents_CustomPlay), so nothing shows while the store is open.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Choose() {
    if (!gHost) return 0;
    LoadCustomEvents();
    LeaveFullscreen windowed;
    INT_PTR picked = DialogBoxIndirectParamW(gModule, CustomEventsTemplate().Get(), GetActiveWindow(), CustomEventsProc, 0);
    return picked < 2 ? 0 : (int)picked - 1;
}

// The picked custom event, now (the store is closed): 1 when it was played.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomPlay(int index) {
    if (!gHost) return 0;
    LoadCustomEvents();
    if (index < 0 || index >= gCustomEventCount) return 0;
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
