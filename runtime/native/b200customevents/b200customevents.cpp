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
// CONTENT FILTERS ("Content Filters.ini" beside this DLL, written by the patcher only while the Content Filters row
// is on: [ContentFilters] F01..F28 = 1 for a ticked filter). The game's own events whose words or effects touch a
// ticked filter (StockEventFilters, src/vf2_custom_events.py STOCK_EVENT_FILTERS bit for bit) are taken out of
// CIslandEvents::mEventList once, at startup: the game's scan skips an empty entry (the same rule Pick an Event
// uses), so the natural draw, Roll the Dice and Pick an Event never show them. The list is a global the game builds
// before theGame::Init and never saves; the filtered objects are kept here and never freed.
//
// CUSTOM EVENTS ("Custom Events.dat" beside this DLL, compiled by the patcher): a custom event happens only when the
// player picks it, so it is never part of the game's random draw and the game's own events keep exactly their odds.
// Its popups are this DLL's own windows; their text box scrolls, so no text is ever cut. The person ({name}, the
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
// Must match the executable's generated struct (work/patch_mobile_furniture_pack.py, VF2CustomEventsHost).
struct VF2CustomEventsHost {
    int version;                                        // 1
    void **eventList;                                   // CIslandEvents::mEventList
    int eventListEnd;                                   // its exclusive end in this executable
    int (__cdecl *people)(int *slots, int cap);         // the family members at home (living), their slots
    const char *(__cdecl *name)(int slot);              // a member's name as the save holds it
    void (__cdecl *effect)(int code, int amount, int slot);   // one effect (slot -1: the house)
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

// One effect: the house's (money, food, mess, cleaning) through the executable at slot -1, or each person's.
static void CeApply(const CeEffect &x, int person) {
    if (!gHost) return;
    switch (x.code) {
    case CE_MONEY: gHost->effect(CE_MONEY, CeAmount(x), -1); return;
    case CE_FOOD: gHost->effect(CE_FOOD, CeAmount(x), -1); return;
    case CE_FOOD_SET: gHost->effect(CE_FOOD_SET, x.a < 0 ? 0 : x.a, -1); return;
    case CE_HOUSE_MESS: gHost->effect(CE_HOUSE_MESS, ClampTo(x.a, 1, 15), -1); return;
    case CE_WEEDS: gHost->effect(CE_WEEDS, ClampTo(x.a, 1, 15), -1); return;
    case CE_CLEAN_HOUSE: gHost->effect(CE_CLEAN_HOUSE, 0, -1); return;
    case CE_CLEAN_YARD: gHost->effect(CE_CLEAN_YARD, 0, -1); return;
    }
    int amount = x.code == CE_SICK ? x.a : ClampTo(x.a, -100, 100);
    if (x.code == CE_SICK && amount != 2 && amount != 5 && amount != 6) return;
    if (x.target == 1) {
        int slots[30];
        int n = gHost->people(slots, 30);
        for (int k = 0; k < n && k < 30; ++k) gHost->effect(x.code, amount, slots[k]);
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

static int CeShowPopup(const wchar_t *title, const wchar_t *text, int person, const CePage *page) {
    wchar_t *shown = CeWithName(text, person);
    CePopup p = { title, shown ? shown : text, page };
    INT_PTR r = DialogBoxIndirectParamW(gModule, CustomEventPopupTemplate().Get(), GetActiveWindow(), CePopupProc, (LPARAM)&p);
    free(shown);
    return r < 0 ? 0 : (int)r;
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

// After the list closed with an event picked: the event, page by page.
static void PlayCustomEvent(int index) {
    if (index < 0 || index >= gCustomEventCount) return;
    const CeEvent &ev = gCustomEvents[index];
    int person = CePickPerson();
    int page = 0;
    for (int steps = 0; page >= 0 && page < ev.pageCount && steps < CE_MAX_PAGES; ++steps) {
        const CePage &p = ev.pages[page];
        int pick = CeShowPopup(ev.title, p.text, person, &p);
        page = -1;
        if (pick < 0 || pick >= p.choiceCount) break;
        const CeChoice &c = p.choices[pick];
        const CeOutcome &o = c.outcomes[CeRollOutcome(c)];
        for (int k = 0; k < o.effectCount; ++k) CeApply(o.effects[k], person);
        if (o.result[0]) CeShowPopup(ev.title, o.result, person, 0);
        page = o.next;
    }
}

// ---------------------------------------------------------------- the executable's calls
// theGame::Init's wrapper, once (the .vf2cuev byte is 1): the host, and the Content Filters.
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Startup(const VF2CustomEventsHost *host) {
    if (!host || host->version != 1 || !host->people || !host->name || !host->effect) return 0;
    gHost = host;
    gContentFilters = ReadContentFilters();
    ApplyStockContentFilters(host->eventList, host->eventListEnd, gContentFilters);
    return 1;
}

// The Special Upgrades row was bought: the list, then the picked event. 1 when an event was played (the price is
// kept), 0 when none was (the executable gives the money back).
extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Play() {
    if (!gHost) return 0;
    LoadCustomEvents();
    LeaveFullscreen windowed;
    INT_PTR picked = DialogBoxIndirectParamW(gModule, CustomEventsTemplate().Get(), GetActiveWindow(), CustomEventsProc, 0);
    if (picked < 2) return 0;
    PlayCustomEvent((int)picked - 2);
    return 1;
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
