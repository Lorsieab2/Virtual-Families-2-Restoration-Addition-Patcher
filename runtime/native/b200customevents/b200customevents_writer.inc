// b200customevents_writer.inc -- included by b200customevents.cpp: the Custom Events window's own events, written in
// the game (the owner, 2026-12-07: "i also want this to match vv!! it has the ability to write your own event in the
// window etc!!!" and "and put a cancel button for those too!!!!").
//
// The Virtual Villagers Fun Patcher's Custom Island Event dialogs (VVFP native/vvfp_story_upgrades: 302 the event, 310
// its Choices, story_custom_ui.inc) for a family: "Write an Event" (a title with its counter, the text, the answers),
// "Answer" (the button's words and its outcomes, each with a chance), "Outcome" (the chance, the Result text and its
// effects) and "Effect". Every dialog has OK and Cancel: Cancel (Esc, the X) keeps nothing of what it changed. As in
// the Virtual Villagers patcher every value is checked when OK is clicked, and one out of range is refused with a
// message naming the range, never cut or clamped. The rules and the effects are exactly src/vf2_custom_events.py's
// (MAX_TITLE, MAX_CHOICE, MAX_TEXT, MAX_CHOICES, MAX_OUTCOMES, MAX_EFFECTS, MAX_WEIGHT, MAX_MONEY, MAX_FOOD,
// MAX_MESS and _effect), so a written event is one the patcher would have compiled from a Custom Events file.
//
// A written event has one page (pages that branch stay a Custom Events folder feature). OK in "Write an Event" saves
// it at once in CeWrittenPath's file, in exactly the compiled file's lines (a new file, then moved over the old one:
// a save cut short leaves the old file whole), which the same reader then reads back. The file is in the game's own
// save folder, <Documents, or the copy's picked save folder>\LDW\<the game's name>\Virtual Families 2 Patcher Data\
// Custom Events, which patching never touches (the patcher replaces its "Virtual Families 2 Patcher Files" folder each
// time). The save folder is runtime/native/common/save_folder.h's, the one native resolver (Custom Save Folder).

#include "../common/save_folder.h"
#include "../common/long_path.h"
#pragma comment(lib, "gdi32.lib")     // a list's widest row (its horizontal scroll bar)

static const wchar_t kCeWrittenFile[] = L"Written Events.dat";
#ifdef B200CUSTOMEVENTS_TEST
static const wchar_t *gTestWrittenFolder;   // the harness's folder for the file (none: no written events at all)
#endif

// The written events' file: <the save folder: Documents, or the copy's picked folder>\LDW\<the game's file name cut
// at its first dot, as the game's own ldwGameState::MakePath>\Virtual Families 2 Patcher Data\Custom Events\Written
// Events.dat (the save folder from vf_save_folder_w, the one native resolver). `make`: its folders are made (only when
// an event is saved). `out` has CE_PATH_ROOM characters: the plain path, which a deep save folder can take past
// MAX_PATH; every file call goes by CeLongName's form of it (and of each name made from it).
enum { CE_PATH_ROOM = VF2_LONG_ROOM };

// `plain`'s name for a file call: itself, or past MAX_PATH its long form (runtime/native/common/long_path.h, the one
// long-path helper). False when even that cannot be made.
static bool CeLongName(const wchar_t *plain, wchar_t *out) {
    return vf2_long_path_w(plain, out, CE_PATH_ROOM) != 0;
}

static void CeMakeFolder(const wchar_t *plain) {
    wchar_t name[CE_PATH_ROOM];
    if (CeLongName(plain, name)) CreateDirectoryW(name, 0);
}

// Every file this DLL keeps beside the save is in that one folder (`name`: "Written Events.dat", mail.dat).
static bool CeDataPath(wchar_t *out, const wchar_t *name, bool make) {
#ifdef B200CUSTOMEVENTS_TEST
    if (!gTestWrittenFolder) return false;
    if (make) CeMakeFolder(gTestWrittenFolder);
    return _snwprintf_s(out, CE_PATH_ROOM, _TRUNCATE, L"%s\\%s", gTestWrittenFolder, name) > 0;
#else
    // the game's own save folder, then two of ours.
    wchar_t path[CE_PATH_ROOM];
    if (!vf_save_folder_w(path, CE_PATH_ROOM, make ? 1 : 0)) return false;
    const wchar_t *parts[2] = { L"\\Virtual Families 2 Patcher Data", L"\\Custom Events" };
    for (int k = 0; k < 2; ++k)
        if (wcscat_s(path, CE_PATH_ROOM, parts[k]) != 0) return false;
    if (wcscat_s(path, CE_PATH_ROOM, L"\\") != 0 || wcscat_s(path, CE_PATH_ROOM, name) != 0) return false;
    vf2_layout_file_w(path, CE_PATH_ROOM);          // or its short place, "Patcher\Events\Written.dat" and "mail.dat"
    wchar_t *last = wcsrchr(path, L'\\'), *above = last;
    while (make && above > path && *--above != L'\\') {}
    if (make && last && above > path) {
        *above = 0; CeMakeFolder(path); *above = L'\\';
        *last = 0; CeMakeFolder(path); *last = L'\\';
    }
    return wcscpy_s(out, CE_PATH_ROOM, path) == 0;
#endif
}

static bool CeWrittenPath(wchar_t *out, bool make) { return CeDataPath(out, kCeWrittenFile, make); }

// ---------------------------------------------------------------- the rules (src/vf2_custom_events.py)
enum { CE_MAX_TITLE = 60, CE_MAX_CHOICE = 60, CE_MAX_TEXT = 20000, CE_MAX_WEIGHT = 1000, CE_MAX_MONEY = 1000000,
       CE_MAX_FOOD = 100000, CE_MAX_MESS = 15, CE_MAX_STAT = 100, CE_LIKE_COUNT = 120 };
enum { CE_SYMPTOM_STOMACH = 2, CE_SYMPTOM_RASH = 5, CE_SYMPTOM_NOSE = 6 };   // vf2_custom_events.SYMPTOMS
enum { CE_FILTER_F08 = 1u << 7 };                                          // EFFECT_FILTERS: "sick" carries F08
enum { CE_FILTER_DEATHS = 1u << 0 | 1u << 2 };   // DEATH_FILTERS: a health of 0, F01 and F03 (it may be a child)
enum { CE_FILTER_F27 = 1u << 26 };                               // EFFECT_FILTERS: "presentation", "sex_change", "hairstyle": F27

// An effect's Content Filters (bit k = F(k+1)): sickness carries F08, a gender presentation, a sex change and a hairstyle F27
// ("Lasting changes to a villager"), as in the Virtual Villagers patcher.
static unsigned CeEffectFilters(const CeEffect &x) {
    return x.code == CE_SICK ? (unsigned)CE_FILTER_F08
         : CeKills(x) ? (unsigned)CE_FILTER_DEATHS
         : x.code == CE_PRESENTATION || x.code == CE_SEX_CHANGE || x.code == CE_HAIR ? (unsigned)CE_FILTER_F27 : 0u;
}
static bool CeEffectRisky(const CeEffect &x) {           // Effect.risky: lowering health, setting it or the food to 0
    return (x.code == CE_HEALTH && x.a < 0) || (x.code == CE_HEALTH_SET && x.a < 100) || (x.code == CE_FOOD_SET && x.a == 0);
}
// Effect.changes_family: it changes a family member for good, so the event asks "at your own risk" first too.
static bool CeEffectForGood(const CeEffect &x) { return x.code == CE_SEX_CHANGE || x.code == CE_AGE; }
static bool CeWeightValid(int weight) { return weight >= 1 && weight <= CE_MAX_WEIGHT; }
// An effect as the compiler's _effect and CeEffectRead allow it (a file's line is checked again when it is read).
static bool CeEffectValid(const CeEffect &x) {
    if (x.target != 0 && x.target != 1) return false;
    switch (x.code) {
    case CE_MONEY: case CE_FOOD: {
        int limit = x.code == CE_MONEY ? CE_MAX_MONEY : CE_MAX_FOOD;
        return x.target == 0 && x.a <= x.b && x.a >= -limit && x.b <= limit && (x.a != 0 || x.b != 0);
    }
    case CE_FOOD_SET: return x.target == 0 && x.a >= 0 && x.a <= CE_MAX_FOOD;
    case CE_HAPPINESS: case CE_HEALTH: case CE_ENERGY: case CE_FED:
        return x.a >= -CE_MAX_STAT && x.a <= CE_MAX_STAT && x.a != 0;
    case CE_HAPPINESS_SET: case CE_HEALTH_SET: case CE_ENERGY_SET: case CE_FED_SET:
        return x.a >= 0 && x.a <= CE_MAX_STAT && x.b == 0;
    case CE_SICK: return x.a == CE_SYMPTOM_STOMACH || x.a == CE_SYMPTOM_RASH || x.a == CE_SYMPTOM_NOSE;
    case CE_CURE: case CE_PROMOTE: return true;
    case CE_HOUSE_MESS: case CE_WEEDS: return x.target == 0 && x.a >= 1 && x.a <= CE_MAX_MESS;
    case CE_CLEAN_HOUSE: case CE_CLEAN_YARD: return x.target == 0;
    case CE_PRESENTATION: return x.target == 0 && (x.a == 0 || x.a == 1) && x.b == 0;
    case CE_SEX_CHANGE: case CE_HAIR: case CE_GIVE_COLLECTIBLE: case CE_GIVE_TRAY_ITEM:
        return x.target == 0 && x.a == 0 && x.b == 0;
    case CE_LIKE: case CE_DISLIKE: return x.target == 0 && x.a >= 0 && x.a < CE_LIKE_COUNT && x.b == 0;
    case CE_AGE:
        return x.target == 0 && (x.b ? x.b == 1 && x.a >= CE_AGE_SET_LOW && x.a <= CE_AGE_SET_HIGH
                                     : x.a && x.a >= -CE_MAX_AGE_CHANGE && x.a <= CE_MAX_AGE_CHANGE);
    default: return false;
    }
}

// How many characters a text has, as the compiler counts them (Python's len: a letter outside the Basic Multilingual
// Plane, two UTF-16 units, is one).
static int CeLength(const wchar_t *s) {
    int n = 0;
    for (; s && *s; ++s) if (*s < 0xDC00 || *s > 0xDFFF) ++n;
    return n;
}

static wchar_t *CeDup(const wchar_t *s) {
    size_t n = wcslen(s ? s : L"");
    wchar_t *out = (wchar_t *)malloc((n + 1) * sizeof(wchar_t));
    if (out) memcpy(out, s ? s : L"", (n + 1) * sizeof(wchar_t));
    return out;
}

// The text of a dialog's control, its spaces, tabs and line breaks at both ends taken off (the compiler's strip()). A
// new string the caller frees (0 only when memory runs out).
static wchar_t *CeControlText(HWND dlg, int id) {
    HWND box = GetDlgItem(dlg, id);
    int n = box ? GetWindowTextLengthW(box) : 0;
    wchar_t *text = (wchar_t *)malloc(((size_t)n + 1) * sizeof(wchar_t));
    if (!text) return 0;
    text[0] = 0;
    if (n > 0) GetWindowTextW(box, text, n + 1);
    size_t len = wcslen(text), start = 0;
    while (len && wcschr(L" \t\r\n", text[len - 1])) --len;
    text[len] = 0;
    while (text[start] && wcschr(L" \t\r\n", text[start])) ++start;
    if (start) memmove(text, text + start, (len - start + 1) * sizeof(wchar_t));
    return text;
}

// A whole number as the compiler's _number reads it ("+50", "-20", "1,000", "$5"): false for anything else (or more
// than nine digits, which no rule allows).
static bool CeNumber(const wchar_t *s, int *out) {
    wchar_t plain[32];
    int n = 0;
    for (; s && *s; ++s) {
        if (*s == L' ' || *s == L'\t' || *s == L',' || *s == L'$') continue;
        if (n >= 31) return false;
        plain[n++] = *s;
    }
    plain[n] = 0;
    int k = plain[0] == L'+' || plain[0] == L'-' ? 1 : 0;
    if (!plain[k] || n - k > 9) return false;
    for (int i = k; i < n; ++i) if (plain[i] < L'0' || plain[i] > L'9') return false;
    long value = wcstol(plain + k, 0, 10);
    *out = plain[0] == L'-' ? (int)-value : (int)value;
    return true;
}

// "20,000" (the patcher's own way to write a limit).
static void CeThousands(int v, wchar_t *out, int cap) {
    wchar_t digits[16];
    _snwprintf_s(digits, 16, _TRUNCATE, L"%d", v < 0 ? -v : v);
    int n = (int)wcslen(digits), o = 0;
    if (v < 0 && o < cap - 1) out[o++] = L'-';
    for (int i = 0; i < n && o < cap - 1; ++i) {
        out[o++] = digits[i];
        if ((n - i - 1) % 3 == 0 && i < n - 1 && o < cap - 1) out[o++] = L',';
    }
    out[o] = 0;
}

#ifdef B200CUSTOMEVENTS_TEST
// The harness answers this DLL's questions itself (no message box): the text shown, and the button it clicks.
static int (*gTestMessage)(HWND owner, const wchar_t *text, UINT flags);
// The harness drives the dialogs: called when one opens (`which` CE_DLG_*) and when the list is back from another.
static void (*gTestDialog)(HWND dlg, int which);
#endif
enum { CE_DLG_LIST = 0, CE_DLG_WRITER, CE_DLG_ANSWER, CE_DLG_OUTCOME, CE_DLG_EFFECT, CE_DLG_LIST_BACK, CE_DLG_EDITOR,
       CE_DLG_EDITOR_BACK, CE_DLG_TEXT };

static void CeTestStep(HWND dlg, int which) {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestDialog) gTestDialog(dlg, which);
#else
    (void)dlg; (void)which;
#endif
}

// A Windows message box over `owner` with `title` (Custom Events' own title when 0).
static int CeMessageTitled(HWND owner, const wchar_t *text, const wchar_t *title, UINT flags) {
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestMessage) return gTestMessage(owner, text, flags);
#endif
    return MessageBoxW(owner, text, title ? title : TRW(L"Custom Events"), flags);
}
static int CeMessage(HWND owner, const wchar_t *text, UINT flags) { return CeMessageTitled(owner, text, 0, flags); }

// A value refused: the reason (it names the valid range); the dialog stays open with everything as it was.
static void CeRefuse(HWND owner, const wchar_t *text) { CeMessage(owner, text, MB_OK | MB_ICONWARNING); }

// ---------------------------------------------------------------- a written event, as the dialogs edit it
// `condition`: a written event's outcome keeps the If: its file line had (CeOutcome::condition), written back as read.
struct WOutcome { int weight; wchar_t *result; int effectCount; CeEffect effects[CE_MAX_EFFECTS]; int condition; };
struct WAnswer { wchar_t *label; int outcomeCount; WOutcome outcomes[CE_MAX_OUTCOMES]; };
// `email`, `subject`, `from`: how it comes (a popup keeps its two words 0 or typed, never written); `drawWeight` 0 is 1;
// `unnatural`: it never comes by itself. An event all 0 is a popup as one written before version 3 was.
struct WEvent {
    wchar_t *title; wchar_t *text; int answerCount; WAnswer answers[CE_MAX_CHOICES];
    bool email; wchar_t *subject, *from; int drawWeight; bool unnatural;
};

// Every word the game will draw: without the Unicode text patch the game draws Windows-1252 (CeGameText), so a letter
// that code page does not have would show as "?". Such an event is refused before it is saved (the VV-to-VF porting
// audit, 2026-12-10); with the Unicode text patch every letter is drawn.
static bool MeUnicodeText();
static bool CeDrawable(const wchar_t *s) {
    if (!s || !s[0] || MeUnicodeText()) return true;
    BOOL lost = FALSE;
    int n = WideCharToMultiByte(1252, WC_NO_BEST_FIT_CHARS, s, -1, 0, 0, 0, &lost);
    return n > 0 && !lost;
}
static bool CeEventDrawable(const wchar_t *title, const wchar_t *text, const WEvent &e) {
    if (!CeDrawable(title) || !CeDrawable(text)) return false;
    if (e.email && (!CeDrawable(e.subject) || !CeDrawable(e.from))) return false;
    for (int a = 0; a < e.answerCount; ++a) {
        if (!CeDrawable(e.answers[a].label)) return false;
        for (int o = 0; o < e.answers[a].outcomeCount; ++o)
            if (!CeDrawable(e.answers[a].outcomes[o].result)) return false;
    }
    return true;
}

static void WFreeOutcome(WOutcome &o) { free(o.result); o.result = 0; }
static void WFreeAnswer(WAnswer &a) {
    free(a.label); a.label = 0;
    for (int k = 0; k < a.outcomeCount; ++k) WFreeOutcome(a.outcomes[k]);
    a.outcomeCount = 0;
}
static void WFreeEvent(WEvent &e) {
    free(e.title); free(e.text); e.title = e.text = 0;
    free(e.subject); free(e.from); e.subject = e.from = 0;
    for (int k = 0; k < e.answerCount; ++k) WFreeAnswer(e.answers[k]);
    e.answerCount = 0;
}

static bool WCopyOutcome(WOutcome &to, const WOutcome &from) {
    to = from;
    to.result = CeDup(from.result);
    return to.result != 0;
}
static bool WCopyAnswer(WAnswer &to, const WAnswer &from) {
    memset(&to, 0, sizeof(to));
    to.label = CeDup(from.label);
    bool ok = to.label != 0;
    for (int k = 0; k < from.outcomeCount && ok; ++k) { ok = WCopyOutcome(to.outcomes[k], from.outcomes[k]); ++to.outcomeCount; }
    return ok;
}

// A written event's first (only) page as the dialogs edit it. False when memory runs out.
static bool WFromEvent(WEvent &to, const CeEvent &ev) {
    memset(&to, 0, sizeof(to));
    const CePage *p = ev.pageCount > 0 ? &ev.pages[0] : 0;
    to.title = CeDup(ev.title);
    to.text = CeDup(p ? p->text : L"");
    to.email = CeIsEmail(ev);
    to.subject = CeDup(ev.subject);
    to.from = CeDup(ev.from);
    to.drawWeight = ev.drawWeight;
    to.unnatural = !ev.natural;
    bool ok = to.title && to.text && to.subject && to.from;
    for (int c = 0; p && ok && c < p->choiceCount && c < CE_MAX_CHOICES; ++c) {
        const CeChoice &from = p->choices[c];
        WAnswer &a = to.answers[to.answerCount++];
        a.label = CeDup(from.label);
        ok = a.label != 0;
        for (int o = 0; ok && o < from.outcomeCount && o < CE_MAX_OUTCOMES; ++o) {
            const CeOutcome &src = from.outcomes[o];
            WOutcome &w = a.outcomes[a.outcomeCount++];
            w.weight = src.weight;
            w.condition = src.condition;
            w.result = CeDup(src.result);
            ok = w.result != 0;
            w.effectCount = src.effectCount < CE_MAX_EFFECTS ? src.effectCount : CE_MAX_EFFECTS;
            for (int x = 0; x < w.effectCount; ++x) w.effects[x] = src.effects[x];
        }
    }
    return ok;
}

static bool WRisky(const WEvent &e) {
    for (int a = 0; a < e.answerCount; ++a)
        for (int o = 0; o < e.answers[a].outcomeCount; ++o)
            for (int x = 0; x < e.answers[a].outcomes[o].effectCount; ++x)
                if (CeEffectRisky(e.answers[a].outcomes[o].effects[x])) return true;
    return false;
}

static bool WForGood(const WEvent &e) {
    for (int a = 0; a < e.answerCount; ++a)
        for (int o = 0; o < e.answers[a].outcomeCount; ++o)
            for (int x = 0; x < e.answers[a].outcomes[o].effectCount; ++x)
                if (CeEffectForGood(e.answers[a].outcomes[o].effects[x])) return true;
    return false;
}
static bool CeEventForGood(const CeEvent &e) {
    for (int p = 0; p < e.pageCount; ++p)
        for (int c = 0; c < e.pages[p].choiceCount; ++c)
            for (int o = 0; o < e.pages[p].choices[c].outcomeCount; ++o)
                for (int x = 0; x < e.pages[p].choices[c].outcomes[o].effectCount; ++x)
                    if (CeEffectForGood(e.pages[p].choices[c].outcomes[o].effects[x])) return true;
    return false;
}

// An event's effects' Content Filters, all of them (bit k = F(k+1)).
static unsigned CeEventFilters(const CeEvent &e) {
    unsigned bits = 0;
    for (int p = 0; p < e.pageCount; ++p)
        for (int c = 0; c < e.pages[p].choiceCount; ++c)
            for (int o = 0; o < e.pages[p].choices[c].outcomeCount; ++o)
                for (int x = 0; x < e.pages[p].choices[c].outcomes[o].effectCount; ++x)
                    bits |= CeEffectFilters(e.pages[p].choices[c].outcomes[o].effects[x]);
    return bits;
}

// The refusal for an event or a draft whose effects carry the ticked Content Filters `blocked`, translated: `sick`
// when only F08 keeps it out (its Sick effect), `lasting` when only F27 does (its Presentation effect), `both` when
// both do. So the player is told which effect to remove or which filter to untick (Codex on #765: an event with only
// a Presentation effect was refused as sickness).
static const wchar_t *CeFilteredWhy(unsigned blocked, const wchar_t *sick, const wchar_t *lasting,
                                    const wchar_t *both) {
    if (blocked & CE_FILTER_DEATHS)
        return TRW(L"Your Content Filters keep deaths out (F01 Child and baby deaths or F03 All deaths in events): take out "
                   L"the effect that sets health to 0, or untick those filters in the patcher.");
    const bool f08 = (blocked & CE_FILTER_F08) != 0, f27 = (blocked & CE_FILTER_F27) != 0;
    return TRW(f08 && f27 ? both : f27 ? lasting : sick);
}

// ---------------------------------------------------------------- the file: the compiled lines (compile_events)
struct CeBytes {
    char *p; size_t n, cap; bool ok;
    CeBytes() : p(0), n(0), cap(0), ok(true) {}
    ~CeBytes() { free(p); }
    void Raw(const char *s, size_t k) {
        if (!ok) return;
        if (n + k + 1 > cap) {
            size_t want = (n + k + 1) * 2 + 256;
            char *grown = (char *)realloc(p, want);
            if (!grown) { ok = false; return; }
            p = grown; cap = want;
        }
        memcpy(p + n, s, k);
        n += k;
        p[n] = 0;
    }
    void Str(const char *s) { Raw(s, strlen(s)); }
    void Int(int v) { char b[16]; _snprintf_s(b, 16, _TRUNCATE, "%d", v); Str(b); }
    // A field, escaped as _esc: "\\" and "\n" written as two characters, a carriage return dropped; UTF-8. A tab is
    // written as the space the reader shows for one (CeText), so saving an event again never changes its lines.
    void Text(const wchar_t *s) {
        for (; s && *s; ++s) {
            wchar_t c = *s;
            if (c == L'\r') continue;
            if (c == L'\\') { Str("\\\\"); continue; }
            if (c == L'\t') { Str(" "); continue; }
            if (c == L'\n') { Str("\\n"); continue; }
            wchar_t pair[3] = { c, 0, 0 };
            if (c >= 0xD800 && c <= 0xDBFF && s[1] >= 0xDC00 && s[1] <= 0xDFFF) pair[1] = *++s;
            char u[8];
            int w = WideCharToMultiByte(CP_UTF8, 0, pair, -1, u, (int)sizeof(u), 0, 0);
            if (w > 1) Raw(u, (size_t)w - 1);
        }
    }
    void End() { Str("\r\n"); }
};

// The lines of written events, exactly as src/vf2_custom_events.py compile_events writes an event of one page: an
// answer with no outcome gets the one empty outcome the compiler gives it (the button just closes the event).
// The version the written events need (src/vf2_custom_events.py needed_version): 3 for an e-mail, a draw weight, one that
// never comes by itself, a page of more than 4 answers, a Sex change or a new effect (CeIsNewEffect), 2 for an If: or a
// Presentation; a file without them stays version 1, which every vf2customevents_b200.dll reads.
static int CeNeededVersion(const WEvent *const *events, int n) {
    int version = 1;
    for (int e = 0; e < n; ++e) {
        const WEvent &v = *events[e];
        if (v.email || v.drawWeight > 1 || v.unnatural || v.answerCount > CE_CHOICES_BEFORE_3) return 3;
        for (int a = 0; a < v.answerCount; ++a)
            for (int o = 0; o < v.answers[a].outcomeCount; ++o) {
                const WOutcome &w = v.answers[a].outcomes[o];
                if (w.condition) version = 2;
                for (int k = 0; k < w.effectCount; ++k) {
                    if (w.effects[k].code == CE_SEX_CHANGE || CeIsNewEffect(w.effects[k].code)) return 3;
                    if (w.effects[k].code == CE_PRESENTATION) version = 2;
                }
            }
    }
    return version;
}
static void CeWriteEvents(CeBytes &b, const WEvent *const *events, int n) {
    const int version = CeNeededVersion(events, n);
    b.Str("VF2CE\t"); b.Int(version); b.End();
    for (int e = 0; e < n; ++e) {
        const WEvent &v = *events[e];
        b.Str("E\t"); b.Text(v.title); b.Str(WRisky(v) ? "\t1\t1" : "\t0\t1");
        if (version >= 3) {                         // the 5 fields every version 3 E line goes on with
            b.Str(v.email ? "\t2\t" : "\t1\t"); if (v.email) b.Text(v.subject);
            b.Str("\t"); if (v.email) b.Text(v.from);
            b.Str("\t"); b.Int(v.drawWeight > 1 ? v.drawWeight : 1); b.Str(v.unnatural ? "\t0" : "\t1");
        }
        b.End();
        b.Str("P\t"); b.Text(v.text); b.Str("\t"); b.Int(v.answerCount); b.End();
        for (int a = 0; a < v.answerCount; ++a) {
            const WAnswer &ans = v.answers[a];
            b.Str("C\t"); b.Text(ans.label); b.Str("\t"); b.Int(ans.outcomeCount ? ans.outcomeCount : 1); b.End();
            if (!ans.outcomeCount) { b.Str("O\t1\t-1\t0\t"); b.End(); }
            for (int o = 0; o < ans.outcomeCount; ++o) {
                const WOutcome &w = ans.outcomes[o];
                b.Str("O\t"); b.Int(w.weight); b.Str("\t-1\t"); b.Int(w.effectCount); b.Str("\t"); b.Text(w.result);
                if (w.condition) { b.Str("\t"); b.Int(w.condition); }   // its If: (compile_events: only when it has one)
                b.End();
                for (int x = 0; x < w.effectCount; ++x) {
                    const CeEffect &f = w.effects[x];
                    b.Str("X\t"); b.Int(f.code); b.Str("\t"); b.Int(f.a); b.Str("\t"); b.Int(f.b); b.Str("\t");
                    b.Int(f.target); b.End();
                }
            }
        }
    }
}

static void CeFreeEvent(CeEvent &e) {
    for (int p = 0; p < e.pageCount; ++p) {
        CePage &page = e.pages[p];
        for (int c = 0; c < page.choiceCount; ++c) {
            CeChoice &ch = page.choices[c];
            for (int o = 0; o < ch.outcomeCount; ++o) { free(ch.outcomes[o].result); free(ch.outcomes[o].effects); }
            free(ch.outcomes); free(ch.label);
        }
        free(page.choices); free(page.text);
    }
    free(e.pages); free(e.title); free(e.subject); free(e.from);
    memset(&e, 0, sizeof(e));
}

#ifdef B200CUSTOMEVENTS_TEST
static int gTestSaveFails;   // the harness makes the next save fail (a full disk, a locked file)
static int gTestReplaceFails;   // ... or fail only at its end, after the new file was written (the old one kept)
#endif
static bool gCeWrittenKept;     // the damaged written file is copied aside already (CeSaveWritten)

// The written events become `events` (n of them): the file is written whole (a new file beside it, then moved over
// it, so a save cut short leaves the old one), then the written events in memory are read back from those very lines
// with the file's own reader. False, and nothing changed (the file nor the events), when it could not be saved.
static bool CeSaveWritten(const WEvent *const *events, int n) {
    CeBytes b;
    CeWriteEvents(b, events, n);
    wchar_t plain[CE_PATH_ROOM], plainTemp[CE_PATH_ROOM], path[CE_PATH_ROOM], temp[CE_PATH_ROOM];
    if (!b.ok || !CeWrittenPath(plain, true)) return false;
    if (_snwprintf_s(plainTemp, CE_PATH_ROOM, _TRUNCATE, L"%s.new", plain) <= 0) return false;
    if (!CeLongName(plain, path) || !CeLongName(plainTemp, temp)) return false;
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestSaveFails) { --gTestSaveFails; return false; }
#endif
    // A file that was not read whole is never written over (only the events before the damage are in memory): it is
    // COPIED first, beside it as "Written Events.dat.damaged" (then .damaged2 ...), kept for the player; when it
    // cannot be copied nothing is saved. The file itself stays where it is until the new one replaces it, so a save
    // that fails after the copy still leaves it (the VV-to-VF porting audit, 2026-12-10; the reviewer on #669). It is
    // copied once: a save that failed after the copy does not copy it again.
    if (gCeWrittenDamaged && !gCeWrittenKept) {
        // Not there at all: nothing to keep. Any other reason its attributes cannot be read (access denied, for
        // example) is not "not there": nothing is saved, so it is never written over without a copy.
        bool copied = false;
        if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) {
            DWORD why = GetLastError();
            if (why != ERROR_FILE_NOT_FOUND && why != ERROR_PATH_NOT_FOUND) return false;
            copied = true;
        }
        for (int k = 1; k <= 99 && !copied; ++k) {
            wchar_t plainKept[CE_PATH_ROOM], kept[CE_PATH_ROOM];
            if (_snwprintf_s(plainKept, CE_PATH_ROOM, _TRUNCATE, k == 1 ? L"%s.damaged" : L"%s.damaged%d", plain,
                             k) <= 0 || !CeLongName(plainKept, kept))
                return false;
            if (GetFileAttributesW(kept) != INVALID_FILE_ATTRIBUTES) continue;   // an earlier one: kept as it is
            if (!CopyFileW(path, kept, TRUE)) return false;                     // never over another file
            copied = true;
        }
        if (!copied) return false;
        gCeWrittenKept = true;
    }
    HANDLE f = CreateFileW(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) return false;
    DWORD wrote = 0;
    bool ok = WriteFile(f, b.p, (DWORD)b.n, &wrote, 0) && wrote == (DWORD)b.n && FlushFileBuffers(f);
    CloseHandle(f);
#ifdef B200CUSTOMEVENTS_TEST
    if (gTestReplaceFails) { --gTestReplaceFails; ok = false; }
#endif
    if (!ok || !MoveFileExW(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(temp);
        return false;
    }
    gCeWrittenDamaged = false;      // replaced: the file is the events in memory now
    gCeWrittenKept = false;
    // memory follows the file: the patcher's events stay as they are, the written ones are read again
    int kept = 0;
    for (int i = 0; i < gCustomEventCount; ++i) {
        if (gCustomEvents[i].written) CeFreeEvent(gCustomEvents[i]);
        else gCustomEvents[kept++] = gCustomEvents[i];
    }
    for (int i = kept; i < gCustomEventCount; ++i) memset(&gCustomEvents[i], 0, sizeof(gCustomEvents[i]));
    gCustomEventCount = kept;
    // the same rules wrote it, so it reads whole; were an event ever refused, memory would hold fewer than the file,
    // so the file counts as damaged and is copied aside before it is next written over
    gCeWrittenDamaged = !CeParseEvents(b.p, kept + CE_MAX_WRITTEN, true, &gCeNewer[1]);   // never newer: written here
    gCustomChecksMade = -1;     // the fingerprints are made again (a waiting pick plays only that same event)
    return true;
}

// The written events with event `index` replaced by `changed` (index -1: `changed` added at the end; changed 0: the
// event deleted), saved (CeSaveWritten). The new event's place in the list, or -1 when nothing could be saved.
static int CeCommit(int index, const WEvent *changed) {
    WEvent *copies = (WEvent *)calloc(CE_MAX_WRITTEN, sizeof(WEvent));
    const WEvent *list[CE_MAX_WRITTEN];
    int n = 0, made = 0, at = -1;
    bool ok = copies != 0;
    for (int i = 0; i < gCustomEventCount && ok; ++i) {
        if (!gCustomEvents[i].written) continue;
        if (i == index) {
            if (changed) { at = n; list[n++] = changed; }
            continue;
        }
        if (n >= CE_MAX_WRITTEN) { ok = false; break; }
        ok = WFromEvent(copies[made], gCustomEvents[i]);
        list[n++] = &copies[made++];
    }
    if (ok && index < 0 && changed) {
        if (n >= CE_MAX_WRITTEN) ok = false;
        else { at = n; list[n++] = changed; }
    }
    ok = ok && CeSaveWritten(list, n);
    for (int k = 0; k < made; ++k) WFreeEvent(copies[k]);
    free(copies);
    if (!ok) return -1;
    if (at < 0) return -2;                      // deleted
    for (int i = 0, w = 0; i < gCustomEventCount; ++i)
        if (gCustomEvents[i].written && w++ == at) return i;
    return -1;
}

// Before a written event is deleted: the file as it is, copied beside it as "Written Events.dat.before delete.bak"
// (over any older copy), so a delete can be undone by hand (the area 1 spec). False when there was a file and it could
// not be copied: then nothing is deleted.
static bool CeKeepBeforeDelete() {
    wchar_t plain[CE_PATH_ROOM], plainKept[CE_PATH_ROOM], path[CE_PATH_ROOM], kept[CE_PATH_ROOM];
    if (!CeWrittenPath(plain, false) || !CeLongName(plain, path)) return false;
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) return true;   // nothing written yet: nothing to keep
    if (_snwprintf_s(plainKept, CE_PATH_ROOM, _TRUNCATE, L"%s.before delete.bak", plain) <= 0) return false;
    if (!CeLongName(plainKept, kept)) return false;
    return CopyFileW(path, kept, FALSE) != 0;
}

static int CeWrittenCount() {
    int n = 0;
    for (int i = 0; i < gCustomEventCount; ++i) n += gCustomEvents[i].written ? 1 : 0;
    return n;
}

// ---------------------------------------------------------------- words for an effect (the lists, the window's box)
// The Effect dialog's list, in its order: the first version's effects, then the gender presentation, as the Virtual
// Villagers patcher's event editor offers "A villager's gender presentation" (vv_cie_library_window.py), the sex change
// and the effects of version 3 (CeIsNewEffect).
static const struct { int code; const wchar_t *name; } gCeEffectRows[] = {
    { CE_MONEY, TRN(L"Money") }, { CE_FOOD, TRN(L"Food") }, { CE_FOOD_SET, TRN(L"Food: set to") },
    { CE_HAPPINESS, TRN(L"Happiness") }, { CE_HEALTH, TRN(L"Health") }, { CE_ENERGY, TRN(L"Energy") },
    { CE_FED, TRN(L"Fed") }, { CE_HAPPINESS_SET, TRN(L"Happiness: set to") }, { CE_HEALTH_SET, TRN(L"Health: set to") },
    { CE_ENERGY_SET, TRN(L"Energy: set to") }, { CE_FED_SET, TRN(L"Fed: set to") }, { CE_SICK, TRN(L"Sick") }, { CE_CURE, TRN(L"Cure") }, { CE_PROMOTE, TRN(L"Promote") },
    { CE_HOUSE_MESS, TRN(L"House mess") }, { CE_WEEDS, TRN(L"Weeds") }, { CE_CLEAN_HOUSE, TRN(L"Clean house") },
    { CE_CLEAN_YARD, TRN(L"Clean yard") }, { CE_PRESENTATION, TRN(L"Presentation") },
    { CE_SEX_CHANGE, TRN(L"Sex change") }, { CE_LIKE, TRN(L"Give a like") }, { CE_DISLIKE, TRN(L"Give a dislike") },
    { CE_AGE, TRN(L"Change age (years)") }, { CE_HAIR, TRN(L"New hairstyle") },
    { CE_GIVE_COLLECTIBLE, TRN(L"A collectible") }, { CE_GIVE_TRAY_ITEM, TRN(L"A tray item") },
};
enum { CE_EFFECT_ROWS = sizeof(gCeEffectRows) / sizeof(gCeEffectRows[0]) };
static const wchar_t *CeLikeWord(int at, bool dislike);
static const int gCeSymptoms[3] = { CE_SYMPTOM_NOSE, CE_SYMPTOM_STOMACH, CE_SYMPTOM_RASH };
static const wchar_t *const gCeSymptomNames[3] = {
    TRN(L"runny nose (allergies)"), TRN(L"upset stomach"), TRN(L"skin rash"),
};

static const wchar_t *CeSymptomName(int symptom) {
    for (int k = 0; k < 3; ++k) if (gCeSymptoms[k] == symptom) return TRW(gCeSymptomNames[k]);
    return L"?";
}

// "Money: 5 to 50", "Happiness: +20, everyone", "Sick: skin rash, the person" ... (" (at your own risk)" after a
// risky one).
// Marks and spacing, never words: built from characters so no translatable text is left unmarked.
static const wchar_t kCePlus[] = { L'+', 0 };
static const wchar_t kCeIndent[] = { L' ', L' ', L' ', L' ', 0 };
static const wchar_t kCeDash[] = { L' ', L'-', L' ', 0 };

static void CeEffectWords(const CeEffect &x, wchar_t *out, int cap) {
    wchar_t amount[64], who[64];
    if ((x.code == CE_MONEY || x.code == CE_FOOD) && x.b != x.a)
        _snwprintf_s(amount, 64, _TRUNCATE, TRW(L"%d to %d"), x.a, x.b);
    else
        _snwprintf_s(amount, 64, _TRUNCATE, L"%s%d", x.a > 0 ? kCePlus : L"", x.a);
    wcsncpy_s(who, 64, x.target == 1 ? TRW(L"everyone") : TRW(L"the person"), _TRUNCATE);
    out[0] = 0;
    switch (x.code) {
    case CE_MONEY: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Money: %s"), amount); break;
    case CE_FOOD: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Food: %s"), amount); break;
    case CE_FOOD_SET: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Food: set to %d"), x.a); break;
    case CE_HAPPINESS: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Happiness: %s, %s"), amount, who); break;
    case CE_HEALTH: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Health: %s, %s"), amount, who); break;
    case CE_ENERGY: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Energy: %s, %s"), amount, who); break;
    case CE_FED: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Fed: %s, %s"), amount, who); break;
    case CE_HAPPINESS_SET: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Happiness: set to %d, %s"), x.a, who); break;
    case CE_HEALTH_SET:
        if (x.a) _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Health: set to %d, %s"), x.a, who);
        else _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Health: set to 0 (a death), %s"), who);
        break;
    case CE_ENERGY_SET: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Energy: set to %d, %s"), x.a, who); break;
    case CE_FED_SET: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Fed: set to %d, %s"), x.a, who); break;
    case CE_SICK: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Sick: %s, %s"), CeSymptomName(x.a), who); break;
    case CE_CURE: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Cure: %s"), who); break;
    case CE_PROMOTE:
        wcsncpy_s(out, cap, x.target == 1 ? TRW(L"Promote: everyone with a career")
                                          : TRW(L"Promote: the person, if they have a career"), _TRUNCATE);
        break;
    case CE_HOUSE_MESS: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"House mess: %d"), x.a); break;
    case CE_WEEDS: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Weeds: %d"), x.a); break;
    case CE_CLEAN_HOUSE: wcsncpy_s(out, cap, TRW(L"Clean house"), _TRUNCATE); break;
    case CE_CLEAN_YARD: wcsncpy_s(out, cap, TRW(L"Clean yard"), _TRUNCATE); break;
    case CE_PRESENTATION:
        wcsncpy_s(out, cap, x.a ? TRW(L"Gender presentation: the other style")
                                : TRW(L"Gender presentation: their own style"), _TRUNCATE);
        break;
    case CE_SEX_CHANGE: wcsncpy_s(out, cap, TRW(L"Sex change: the person"), _TRUNCATE); break;
    case CE_HAIR: wcsncpy_s(out, cap, TRW(L"New hairstyle: the person"), _TRUNCATE); break;
    case CE_LIKE: _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Give a like: %s, the person"), CeLikeWord(x.a, false)); break;
    case CE_DISLIKE:
        _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Give a dislike: %s, the person"), CeLikeWord(x.a, true));
        break;
    case CE_AGE:
        if (x.b) _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Change age (years): set to %d, the person"), x.a);
        else _snwprintf_s(out, cap, _TRUNCATE, TRW(L"Change age (years): %s, the person"), amount);
        break;
    case CE_GIVE_COLLECTIBLE: wcsncpy_s(out, cap, TRW(L"A collectible"), _TRUNCATE); break;
    case CE_GIVE_TRAY_ITEM: wcsncpy_s(out, cap, TRW(L"A tray item"), _TRUNCATE); break;
    default: _snwprintf_s(out, cap, _TRUNCATE, L"%d", x.code); break;
    }
    if (CeEffectRisky(x) || CeEffectForGood(x)) {
        wcsncat_s(out, cap, L" ", _TRUNCATE);
        wcsncat_s(out, cap, TRW(L"(at your own risk)"), _TRUNCATE);
    }
}

// A growing wide text (the window's description box).
struct CeWide {
    wchar_t *p; size_t n, cap; bool ok;
    CeWide() : p(0), n(0), cap(0), ok(true) {}
    ~CeWide() { free(p); }
    void Add(const wchar_t *s) {
        size_t k = wcslen(s ? s : L"");
        if (!ok) return;
        if (n + k + 1 > cap) {
            size_t want = (n + k + 1) * 2 + 256;
            wchar_t *grown = (wchar_t *)realloc(p, want * sizeof(wchar_t));
            if (!grown) { ok = false; return; }
            p = grown; cap = want;
        }
        memcpy(p + n, s ? s : L"", k * sizeof(wchar_t));
        n += k;
        p[n] = 0;
    }
    void Line(const wchar_t *s) { Add(s); Add(L"\r\n"); }
    void Text(const wchar_t *s) {   // a text with "\n" line breaks: each "\r\n" for the box
        for (; s && *s; ++s) {
            if (*s == L'\r') continue;
            wchar_t c[2] = { *s, 0 };
            Add(*s == L'\n' ? L"\r\n" : c);
        }
    }
};

// What the window shows beside the list for event `i`: where it comes from, whether it asks first or is kept out,
// its text, and each answer's outcomes (chance, Result text, effects). Never shown in the game: only here.
// An event's title row: its title, or an e-mail's subject.
static const wchar_t *CeTitleRow(const CeEvent &ev, bool email) {
    return email && ev.subject && ev.subject[0] ? ev.subject : ev.title;
}
static const wchar_t *CeSender(const CeEvent &ev) {
    return ev.from && ev.from[0] ? ev.from : TRW(L"Your Neighbors");
}

static void CeDescribe(int i, CeWide &w) {
    const CeEvent &e = gCustomEvents[i];
    wchar_t line[CE_LINE_CAP + 1];
    w.Line(e.title);
    if (CeIsEmail(e)) {
        w.Add(TRW(L"Subject:")); w.Add(L" "); w.Line(CeTitleRow(e, true));
        w.Add(TRW(L"From:")); w.Add(L" "); w.Line(CeSender(e));
    }
    w.Line(e.written ? TRW(L"Written in the game: Edit... and Delete change it.")
                     : TRW(L"From the patcher's Custom Events folder: change it there, then click Enable/Disable "
                           L"Patches."));
    if (e.risky) w.Line(TRW(L"Risky: it asks you to go on at your own risk before it is queued (it can lower health or "
                            L"set the food to 0)."));
    if (CeEventForGood(e))
        w.Line(TRW(L"It can change a family member or the family for good, so it asks \"at your own risk\" before it "
                   L"plays."));
    if (CeEventFilters(e) & CE_FILTER_DEATHS) w.Line(TRW(L"A family member can die in it."));
    if (CeEventFilters(e) & gContentFilters & CE_FILTER_DEATHS)
        w.Line(TRW(L"Kept out by your Content Filters (F01 Child and baby deaths or F03 All deaths in events): it cannot be "
                   L"played. Edit it, or untick those filters in the patcher."));
    if (CeEventFilters(e) & gContentFilters & CE_FILTER_F08)
        w.Line(TRW(L"Kept out by your Content Filters (F08 Serious illness and medical emergencies): it cannot be "
                   L"played. Edit it, or untick the filter in the patcher."));
    if (CeEventFilters(e) & gContentFilters & CE_FILTER_F27)
        w.Line(TRW(L"Kept out by your Content Filters (F27 Lasting changes to a villager): it cannot be played. Edit "
                   L"it, or untick the filter in the patcher."));
    for (int p = 0; p < e.pageCount; ++p) {
        const CePage &page = e.pages[p];
        w.Add(L"\r\n");
        if (e.pageCount > 1) {
            _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"Page %d:"), p + 1);
            w.Line(line);
        }
        w.Text(page.text);
        w.Add(L"\r\n");
        bool labelled = page.choiceCount > 0 && page.choices[0].label && page.choices[0].label[0];
        if (!labelled) w.Line(TRW(L"One OK button."));
        for (int c = 0; c < page.choiceCount; ++c) {
            const CeChoice &ch = page.choices[c];
            if (labelled) {
                _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"Answer %d: %s"), c + 1, ch.label);
                w.Line(line);
            }
            long long total = 0;
            for (int o = 0; o < ch.outcomeCount; ++o) total += ch.outcomes[o].weight > 0 ? ch.outcomes[o].weight : 0;
            for (int o = 0; o < ch.outcomeCount; ++o) {
                const CeOutcome &oc = ch.outcomes[o];
                if (ch.outcomeCount > 1) {
                    _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"Outcome %d (chance %d in %d):"), o + 1,
                                 oc.weight, (int)total);
                    w.Add(L"  "); w.Line(line);
                }
                if (oc.result && oc.result[0]) { w.Add(kCeIndent); w.Text(oc.result); w.Add(L"\r\n"); }
                for (int x = 0; x < oc.effectCount; ++x) {
                    CeEffectWords(oc.effects[x], line, CE_LINE_CAP + 1);
                    w.Add(kCeIndent); w.Line(line);
                }
                if (!oc.effectCount) { w.Add(kCeIndent); w.Line(TRW(L"(no effect)")); }
                if (oc.next >= 0) {
                    _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"Then page %d."), oc.next + 1);
                    w.Add(kCeIndent); w.Line(line);
                }
            }
        }
    }
}

// ---------------------------------------------------------------- the dialogs' controls
enum {
    ID_CE_ABOUT = 880, ID_CE_WRITE, ID_CE_EDIT, ID_CE_DELETE, ID_CE_NOT_OFFERED,
    ID_WR_TITLE = 900, ID_WR_TITLE_COUNT, ID_WR_TEXT, ID_WR_TEXT_COUNT, ID_WR_ANSWERS, ID_WR_ADD, ID_WR_CHANGE,
    ID_WR_REMOVE, ID_WR_NOTE, ID_WR_WHO, ID_WR_OMITTED, ID_WR_LIBRARY, ID_WR_HELP, ID_WR_POPUP,
    ID_WR_EMAIL, ID_WR_SUBJECT, ID_WR_FROM,
    ID_AN_LABEL = 930, ID_AN_LABEL_COUNT, ID_AN_OUTCOMES, ID_AN_ADD, ID_AN_CHANGE, ID_AN_REMOVE, ID_AN_NOTE,
    ID_OC_CHANCE = 950, ID_OC_RESULT, ID_OC_RESULT_COUNT, ID_OC_EFFECTS, ID_OC_ADD, ID_OC_CHANGE, ID_OC_REMOVE,
    ID_EF_KIND = 970, ID_EF_FROM, ID_EF_TO, ID_EF_SYMPTOM, ID_EF_WHO, ID_EF_HINT, ID_EF_FROM_LABEL, ID_EF_TO_LABEL,
    ID_EF_CHOICE_LABEL,
};

static const DWORD kCeMultiline = ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN | WS_VSCROLL | WS_BORDER | WS_TABSTOP;
static const DWORD kCeLine = ES_AUTOHSCROLL | WS_BORDER | WS_TABSTOP;
static const DWORD kCeList = LBS_NOTIFY | LBS_NOINTEGRALHEIGHT | WS_VSCROLL | WS_HSCROLL | WS_BORDER | WS_TABSTOP;

// "12 / 60 characters" (" - too long" past the limit), as the Virtual Villagers patcher's title counter.
static void CeShowCount(HWND dlg, int box, int counter, int limit) {
    wchar_t *text = CeControlText(dlg, box);
    int n = text ? CeLength(text) : 0;
    free(text);
    wchar_t most[16], shown[160];
    CeThousands(limit, most, 16);
    _snwprintf_s(shown, 160, _TRUNCATE, n > limit ? TRW(L"%d / %s characters - too long") : TRW(L"%d / %s characters"),
                 n, most);
    SetDlgItemTextW(dlg, counter, shown);
}

static int CeListPick(HWND dlg, int id) {
    int row = (int)SendDlgItemMessageW(dlg, id, LB_GETCURSEL, 0, 0);
    return row < 0 ? -1 : row;
}

// A list's rows again, row `select` chosen; the Edit and Remove buttons follow.
static void CeListRows(HWND dlg, int id, int select, int edit, int remove) {
    int count = (int)SendDlgItemMessageW(dlg, id, LB_GETCOUNT, 0, 0);
    if (select >= count) select = count - 1;
    SendDlgItemMessageW(dlg, id, LB_SETCURSEL, (WPARAM)select, 0);
    EnableWindow(GetDlgItem(dlg, edit), select >= 0);
    EnableWindow(GetDlgItem(dlg, remove), select >= 0);
}

// A list box's widest row, so its scroll bar reaches the end of a long one.
static void CeListWidth(HWND dlg, int id) {
    HWND list = GetDlgItem(dlg, id);
    HDC dc = GetDC(list);
    HGDIOBJ old = SelectObject(dc, (HGDIOBJ)SendMessageW(list, WM_GETFONT, 0, 0));
    int count = (int)SendMessageW(list, LB_GETCOUNT, 0, 0), widest = 0;
    for (int i = 0; i < count; ++i) {
        int n = (int)SendMessageW(list, LB_GETTEXTLEN, (WPARAM)i, 0);
        if (n <= 0) continue;
        wchar_t *row = (wchar_t *)malloc(((size_t)n + 1) * sizeof(wchar_t));
        if (!row) continue;
        SendMessageW(list, LB_GETTEXT, (WPARAM)i, (LPARAM)row);
        SIZE size;
        if (GetTextExtentPoint32W(dc, row, n, &size) && size.cx > widest) widest = size.cx;
        free(row);
    }
    SelectObject(dc, old);
    ReleaseDC(list, dc);
    SendMessageW(list, LB_SETHORIZONTALEXTENT, (WPARAM)(widest + 8), 0);
}

// ---------------------------------------------------------------- Effect
struct CeEffectEdit { CeEffect x; };

static int CeEffectKind(HWND dlg) {
    int k = (int)SendDlgItemMessageW(dlg, ID_EF_KIND, CB_GETCURSEL, 0, 0);
    return k >= 0 && k < CE_EFFECT_ROWS ? gCeEffectRows[k].code : (int)CE_MONEY;
}
// The row of an effect's code (Money's for one the window does not make).
static int CeEffectRow(int code) {
    for (int k = 0; k < CE_EFFECT_ROWS; ++k) if (gCeEffectRows[k].code == code) return k;
    return 0;
}

// The choice box (ID_EF_SYMPTOM): the sickness, or for a gender presentation the style -- as the Virtual Villagers
// patcher's event editor offers it, the other sex's look or their own again --, the like or dislike, or how the age
// changes. Row `pick` chosen; the box remembers which list it holds (GWLP_USERDATA, CeChoiceList).
enum { CE_CHOICE_SICKNESS = 1, CE_CHOICE_STYLE, CE_CHOICE_LIKE, CE_CHOICE_DISLIKE, CE_CHOICE_AGE };
static int CeChoiceList(int code) {
    return code == CE_PRESENTATION ? CE_CHOICE_STYLE : code == CE_LIKE ? CE_CHOICE_LIKE
         : code == CE_DISLIKE ? CE_CHOICE_DISLIKE : code == CE_AGE ? CE_CHOICE_AGE : CE_CHOICE_SICKNESS;
}
static void CeEffectChoice(HWND dlg, int list, int pick) {
    HWND box = GetDlgItem(dlg, ID_EF_SYMPTOM);
    SendMessageW(box, CB_RESETCONTENT, 0, 0);
    if (list == CE_CHOICE_STYLE) {
        SendMessageW(box, CB_ADDSTRING, 0, (LPARAM)TRW(L"The other style"));
        SendMessageW(box, CB_ADDSTRING, 0, (LPARAM)TRW(L"Their own style"));
    } else if (list == CE_CHOICE_AGE) {
        SendMessageW(box, CB_ADDSTRING, 0, (LPARAM)TRW(L"Add or take years"));
        SendMessageW(box, CB_ADDSTRING, 0, (LPARAM)TRW(L"Set the age"));
    } else if (list == CE_CHOICE_LIKE || list == CE_CHOICE_DISLIKE) {
        for (int k = 0; k < CE_LIKE_COUNT; ++k)
            SendMessageW(box, CB_ADDSTRING, 0, (LPARAM)CeLikeWord(k, list == CE_CHOICE_DISLIKE));
    } else {
        for (int k = 0; k < 3; ++k) SendMessageW(box, CB_ADDSTRING, 0, (LPARAM)TRW(gCeSymptomNames[k]));
    }
    SendMessageW(box, CB_SETCURSEL, (WPARAM)pick, 0);
    SetWindowLongPtrW(box, GWLP_USERDATA, list);
    SetDlgItemTextW(dlg, ID_EF_CHOICE_LABEL, list == CE_CHOICE_STYLE ? TRW(L"Style:")
                                             : list == CE_CHOICE_LIKE ? TRW(L"Like:")
                                             : list == CE_CHOICE_DISLIKE ? TRW(L"Dislike:")
                                             : list == CE_CHOICE_AGE ? TRW(L"How:") : TRW(L"Sickness:"));
}

// The fields the chosen effect uses, and what it takes.
static void CeEffectFields(HWND dlg) {
    int code = CeEffectKind(dlg);
    bool range = code == CE_MONEY || code == CE_FOOD;
    bool number = range || code == CE_FOOD_SET || (code >= CE_HAPPINESS && code <= CE_FED) || code == CE_HOUSE_MESS
                  || code == CE_WEEDS || code == CE_AGE || CeIsStatSet(code);
    bool who = (code >= CE_HAPPINESS && code <= CE_PROMOTE) || CeIsStatSet(code);
    EnableWindow(GetDlgItem(dlg, ID_EF_FROM), number);
    EnableWindow(GetDlgItem(dlg, ID_EF_FROM_LABEL), number);
    EnableWindow(GetDlgItem(dlg, ID_EF_TO), range);
    EnableWindow(GetDlgItem(dlg, ID_EF_TO_LABEL), range);
    const int list = CeChoiceList(code);
    if (GetWindowLongPtrW(GetDlgItem(dlg, ID_EF_SYMPTOM), GWLP_USERDATA) != list)
        CeEffectChoice(dlg, list, 0);    // the other list: its first row
    EnableWindow(GetDlgItem(dlg, ID_EF_SYMPTOM), code == CE_SICK || list != CE_CHOICE_SICKNESS);
    EnableWindow(GetDlgItem(dlg, ID_EF_WHO), who);
    const wchar_t *hint = L"";
    switch (code) {
    case CE_MONEY: hint = TRW(L"From -1,000,000 to 1,000,000 (not 0). Fill in To for a random amount from Amount to "
                              L"To; leave To empty for that exact amount."); break;
    case CE_FOOD: hint = TRW(L"From -100,000 to 100,000 (not 0). Fill in To for a random amount from Amount to To; "
                             L"leave To empty for that exact amount. The food never goes below 0."); break;
    case CE_FOOD_SET: hint = TRW(L"The family's food becomes this number, from 0 to 100,000. Setting it to 0 is "
                                 L"risky: the event then asks you to go on at your own risk first."); break;
    case CE_HEALTH: hint = TRW(L"From -100 to +100 (not 0). Lowering health is risky: the event then asks you to go "
                               L"on at your own risk first. This stops at 1: to let someone die, use Health: set to, with 0."); break;
    case CE_HEALTH_SET: hint = TRW(L"From 0 to 100. Warning: 0 means they die (content filters F01 and F03 keep that "
                                   L"out). Anything under 100 is risky: the event then asks you to go on at your own "
                                   L"risk first."); break;
    case CE_HAPPINESS_SET: case CE_ENERGY_SET: case CE_FED_SET:
        hint = TRW(L"It becomes this number, from 0 to 100, for the event's person or everyone at home."); break;
    case CE_HAPPINESS: case CE_ENERGY: case CE_FED:
        hint = TRW(L"From -100 to +100 (not 0), for the event's person or everyone at home."); break;
    case CE_SICK: hint = TRW(L"Sickness is content filter F08 (Serious illness and medical emergencies): it cannot be "
                             L"used while that filter is ticked."); break;
    case CE_CURE: hint = TRW(L"Cures the event's person, or everyone at home."); break;
    case CE_PROMOTE: hint = TRW(L"Only those who have a career are promoted."); break;
    case CE_HOUSE_MESS: hint = TRW(L"Pieces of mess in the house: 1 to 15."); break;
    case CE_WEEDS: hint = TRW(L"Weeds in the yard: 1 to 15."); break;
    case CE_CLEAN_HOUSE: case CE_CLEAN_YARD: hint = TRW(L"Nothing to fill in."); break;
    case CE_PRESENTATION:
        hint = TRW(L"The event's person dresses in the other sex's style, or in their own again; the recorded sex "
                   L"stays. It needs Change Sex and Gender Presentation: without it the change is not made. Content "
                   L"filter F27 (Lasting changes to a villager) keeps it out.");
        break;
    case CE_SEX_CHANGE:
        hint = TRW(L"The event's person's sex changes, as Change sex does: the same head and body numbers, and a "
                   L"pregnancy goes on. It needs Change Sex and Gender Presentation: without it the change is not "
                   L"made. Content filter F27 (Lasting changes to a villager) keeps it out. The event asks \"at your "
                   L"own risk\" first.");
        break;
    case CE_LIKE:
        hint = TRW(L"The event's person likes it from now on, and no longer dislikes it. With no free place among their "
                   L"likes, nothing changes.");
        break;
    case CE_DISLIKE:
        hint = TRW(L"The event's person dislikes it from now on, and no longer likes it. With no free place among their "
                   L"dislikes, nothing changes.");
        break;
    case CE_AGE:
        hint = TRW(L"From -35 to 35 years, not 0, or an age from 5 to 75. A grown-up stays 18 or older and a child 5 or "
                   L"older. The event asks \"at your own risk\" first.");
        break;
    case CE_HAIR:
        hint = TRW(L"Another hairstyle of their own sex, at random. Content filter F27 (Lasting changes to a villager) "
                   L"keeps it out.");
        break;
    case CE_GIVE_COLLECTIBLE: hint = TRW(L"A collectible appears in the yard."); break;
    case CE_GIVE_TRAY_ITEM: hint = TRW(L"An item is put in the tray. With no free place there, nothing changes."); break;
    }
    SetDlgItemTextW(dlg, ID_EF_HINT, hint);
}

// The dialog's values as an effect, exactly as the compiler's _effect checks a line; false (and the reason shown)
// when one is refused.
static bool CeEffectRead(HWND dlg, CeEffect &x) {
    memset(&x, 0, sizeof(x));
    x.code = CeEffectKind(dlg);
    wchar_t *from = CeControlText(dlg, ID_EF_FROM), *to = CeControlText(dlg, ID_EF_TO);
    int a = 0, b = 0;
    bool hasA = from && CeNumber(from, &a), toEmpty = !to || !to[0], hasB = !toEmpty && CeNumber(to, &b);
    free(from); free(to);
    int who = (int)SendDlgItemMessageW(dlg, ID_EF_WHO, CB_GETCURSEL, 0, 0);
    x.target = who == 1 ? 1 : 0;
    const wchar_t *refused = 0;
    switch (x.code) {
    case CE_MONEY: case CE_FOOD: {
        int limit = x.code == CE_MONEY ? CE_MAX_MONEY : CE_MAX_FOOD;
        if (toEmpty) b = a;
        if (!hasA || (!toEmpty && !hasB)) b = a = limit + 1;
        if (a > b) { int t = a; a = b; b = t; }
        if (a < -limit || b > limit)
            refused = x.code == CE_MONEY ? TRW(L"The money must be a whole number from -1,000,000 to 1,000,000.")
                                         : TRW(L"The food must be a whole number from -100,000 to 100,000.");
        else if (a == 0 && b == 0) refused = TRW(L"0 changes nothing: the amount must not be 0.");
        x.a = a; x.b = b; x.target = 0;
        break;
    }
    case CE_FOOD_SET:
        if (!hasA || a < 0 || a > CE_MAX_FOOD) refused = TRW(L"The food can be set to a whole number from 0 to 100,000.");
        x.a = a; x.target = 0;
        break;
    case CE_HAPPINESS: case CE_HEALTH: case CE_ENERGY: case CE_FED:
        if (!hasA || a < -CE_MAX_STAT || a > CE_MAX_STAT || a == 0)
            refused = hasA && a == 0
                    ? TRW(L"0 changes nothing here. To make it 0, pick the same effect with \"set to\" in the list.")
                    : TRW(L"The amount must be a whole number from -100 to +100, and not 0.");
        x.a = a;
        break;
    case CE_HAPPINESS_SET: case CE_HEALTH_SET: case CE_ENERGY_SET: case CE_FED_SET:
        if (!hasA || a < 0 || a > CE_MAX_STAT) refused = TRW(L"It can be set to a whole number from 0 to 100.");
        x.a = a;
        break;
    case CE_SICK: {
        int k = (int)SendDlgItemMessageW(dlg, ID_EF_SYMPTOM, CB_GETCURSEL, 0, 0);
        x.a = gCeSymptoms[k >= 0 && k < 3 ? k : 0];
        break;
    }
    case CE_CURE: case CE_PROMOTE: break;
    case CE_HOUSE_MESS: case CE_WEEDS:
        if (!hasA || a < 1 || a > CE_MAX_MESS) refused = TRW(L"The number must be a whole number from 1 to 15.");
        x.a = a; x.target = 0;
        break;
    case CE_PRESENTATION: {   // the Style box: 0 the other style, 1 their own
        int k = (int)SendDlgItemMessageW(dlg, ID_EF_SYMPTOM, CB_GETCURSEL, 0, 0);
        x.a = k == 1 ? 0 : 1; x.b = 0; x.target = 0;
        break;
    }
    case CE_LIKE: case CE_DISLIKE: {
        int k = (int)SendDlgItemMessageW(dlg, ID_EF_SYMPTOM, CB_GETCURSEL, 0, 0);
        x.a = k < 0 ? 0 : k; x.target = 0;
        break;
    }
    case CE_AGE:
        x.a = a; x.target = 0;
        x.b = SendDlgItemMessageW(dlg, ID_EF_SYMPTOM, CB_GETCURSEL, 0, 0) == 1 ? 1 : 0;
        if (!hasA || !CeEffectValid(x))
            refused = TRW(L"Change age is a whole number of years from -35 to 35, not 0, or an age from 5 to 75.");
        break;
    default: x.target = 0; break;     // the cleanings and the like: nothing to fill in
    }
    if (!refused && (CeEffectFilters(x) & gContentFilters))
        refused = CeKills(x)
                ? TRW(L"Your Content Filters keep deaths out (F01 Child and baby deaths or F03 All deaths in events), so "
                      L"health cannot be set to 0. To use it, untick those filters in the patcher's Content Filters "
                      L"settings and patch again.")
                : CeEffectFilters(x) == (unsigned)CE_FILTER_F27
                ? TRW(L"Your Content Filters keep lasting changes to a villager out (F27), so this effect cannot be "
                      L"used. To use it, untick that filter in the patcher's Content Filters settings and patch again.")
                : TRW(L"Your Content Filters keep sickness out (F08 Serious illness and medical emergencies), so "
                      L"this effect cannot be used. To use it, untick that filter in the patcher's Content Filters "
                      L"settings and patch again.");
    if (refused) { CeRefuse(dlg, refused); return false; }
    return true;
}

static INT_PTR CALLBACK CeEffectProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeEffectEdit *s = (CeEffectEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        s = (CeEffectEdit *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)s);
        for (int k = 0; k < CE_EFFECT_ROWS; ++k)
            SendDlgItemMessageW(dlg, ID_EF_KIND, CB_ADDSTRING, 0, (LPARAM)TRW(gCeEffectRows[k].name));
        SendDlgItemMessageW(dlg, ID_EF_WHO, CB_ADDSTRING, 0, (LPARAM)TRW(L"The event's person"));
        SendDlgItemMessageW(dlg, ID_EF_WHO, CB_ADDSTRING, 0, (LPARAM)TRW(L"Everyone at home"));
        const CeEffect &x = s->x;
        SendDlgItemMessageW(dlg, ID_EF_KIND, CB_SETCURSEL, (WPARAM)CeEffectRow(x.code), 0);
        const int code = CeEffectKind(dlg);
        int symptom = 0;
        for (int k = 0; k < 3; ++k) if (gCeSymptoms[k] == x.a && code == CE_SICK) symptom = k;
        CeEffectChoice(dlg, CeChoiceList(code), code == CE_PRESENTATION ? (x.a ? 0 : 1)   // the other style first
                                                : code == CE_LIKE || code == CE_DISLIKE ? x.a
                                                : code == CE_AGE ? x.b : symptom);
        SendDlgItemMessageW(dlg, ID_EF_WHO, CB_SETCURSEL, x.target == 1 ? 1 : 0, 0);
        if (x.code && code != CE_SICK && code != CE_CURE && code != CE_PROMOTE && code != CE_CLEAN_HOUSE
            && code != CE_CLEAN_YARD && code != CE_PRESENTATION && code != CE_SEX_CHANGE
            && (code == CE_AGE || CeIsStatSet(code) || !CeIsNewEffect(code))) {
            wchar_t number[16];
            _snwprintf_s(number, 16, _TRUNCATE, L"%d", x.a);
            SetDlgItemTextW(dlg, ID_EF_FROM, number);
            if ((code == CE_MONEY || code == CE_FOOD) && x.b != x.a) {
                _snwprintf_s(number, 16, _TRUNCATE, L"%d", x.b);
                SetDlgItemTextW(dlg, ID_EF_TO, number);
            }
        }
        CeEffectFields(dlg);
        CeTestStep(dlg, CE_DLG_EFFECT);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND:
        switch (LOWORD(wp)) {
        case ID_EF_KIND: if (HIWORD(wp) == CBN_SELCHANGE) CeEffectFields(dlg); return TRUE;
        case IDOK: {
            CeEffect x;
            if (CeEffectRead(dlg, x)) { s->x = x; EndDialog(dlg, IDOK); }
            return TRUE;
        }
        case IDCANCEL: EndDialog(dlg, IDCANCEL); return TRUE;
        }
        break;
    case WM_CLOSE: EndDialog(dlg, IDCANCEL); return TRUE;
    }
    return FALSE;
}

static Template &CeEffectTemplate() {
    static Template t;
    t.Begin(TRW(L"Effect"), 300, 176);
    t.Item(STATIC, SS_LEFT, 10, 12, 60, 10, -1, TRW(L"Effect:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 74, 10, 216, 200, ID_EF_KIND, L"");
    t.Item(STATIC, SS_LEFT, 10, 30, 60, 10, ID_EF_FROM_LABEL, TRW(L"Amount:"));
    t.Item(EDIT, kCeLine, 74, 28, 70, 13, ID_EF_FROM, L"");
    t.Item(STATIC, SS_RIGHT, 150, 30, 60, 10, ID_EF_TO_LABEL, TRW(L"To:"));
    t.Item(EDIT, kCeLine, 214, 28, 76, 13, ID_EF_TO, L"");
    t.Item(STATIC, SS_LEFT, 10, 48, 60, 10, ID_EF_CHOICE_LABEL, TRW(L"Sickness:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 74, 46, 216, 80, ID_EF_SYMPTOM, L"");
    t.Item(STATIC, SS_LEFT, 10, 66, 60, 10, -1, TRW(L"Who:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 74, 64, 216, 60, ID_EF_WHO, L"");
    t.Item(EDIT, ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL, 10, 84, 280, 64, ID_EF_HINT, L"");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 156, 154, 64, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 226, 154, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return t;
}

// The Effect dialog on `x`: true (and `x` changed) with OK.
static bool CeEditEffect(HWND owner, CeEffect &x) {
    CeEffectEdit s = { x };
    if (DialogBoxIndirectParamW(gModule, CeEffectTemplate().Get(), owner, CeEffectProc, (LPARAM)&s) != IDOK) return false;
    x = s.x;
    return true;
}

// ---------------------------------------------------------------- Outcome
struct CeOutcomeEdit { WOutcome o; };

static void CeOutcomeRows(HWND dlg, CeOutcomeEdit *s, int select) {
    SendDlgItemMessageW(dlg, ID_OC_EFFECTS, LB_RESETCONTENT, 0, 0);
    wchar_t line[CE_LINE_CAP + 1];
    for (int k = 0; k < s->o.effectCount; ++k) {
        CeEffectWords(s->o.effects[k], line, CE_LINE_CAP + 1);
        SendDlgItemMessageW(dlg, ID_OC_EFFECTS, LB_ADDSTRING, 0, (LPARAM)line);
    }
    CeListWidth(dlg, ID_OC_EFFECTS);
    CeListRows(dlg, ID_OC_EFFECTS, select, ID_OC_CHANGE, ID_OC_REMOVE);
}

static INT_PTR CALLBACK CeOutcomeProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeOutcomeEdit *s = (CeOutcomeEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG: {
        s = (CeOutcomeEdit *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)s);
        SendDlgItemMessageW(dlg, ID_OC_RESULT, EM_SETLIMITTEXT, 0, 0);   // never cut a paste: OK names the limit
        wchar_t number[16];
        _snwprintf_s(number, 16, _TRUNCATE, L"%d", s->o.weight);
        SetDlgItemTextW(dlg, ID_OC_CHANCE, number);
        SetDlgItemTextW(dlg, ID_OC_RESULT, s->o.result ? s->o.result : L"");
        CeShowCount(dlg, ID_OC_RESULT, ID_OC_RESULT_COUNT, CE_MAX_TEXT);
        CeOutcomeRows(dlg, s, 0);
        CeTestStep(dlg, CE_DLG_OUTCOME);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    }
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_OC_RESULT && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_OC_RESULT, ID_OC_RESULT_COUNT, CE_MAX_TEXT); return TRUE; }
        if (id == ID_OC_EFFECTS && HIWORD(wp) == LBN_SELCHANGE) { CeListRows(dlg, ID_OC_EFFECTS, CeListPick(dlg, ID_OC_EFFECTS), ID_OC_CHANGE, ID_OC_REMOVE); return TRUE; }
        if (id == ID_OC_ADD) {
            if (s->o.effectCount >= CE_MAX_EFFECTS) { CeRefuse(dlg, TRW(L"An outcome can have at most 16 effects.")); return TRUE; }
            CeEffect x = { 0, 0, 0, 0 };
            if (CeEditEffect(dlg, x)) { s->o.effects[s->o.effectCount++] = x; CeOutcomeRows(dlg, s, s->o.effectCount - 1); }
            return TRUE;
        }
        if (id == ID_OC_CHANGE || (id == ID_OC_EFFECTS && HIWORD(wp) == LBN_DBLCLK)) {
            int k = CeListPick(dlg, ID_OC_EFFECTS);
            if (k >= 0 && k < s->o.effectCount && CeEditEffect(dlg, s->o.effects[k])) CeOutcomeRows(dlg, s, k);
            return TRUE;
        }
        if (id == ID_OC_REMOVE) {
            int k = CeListPick(dlg, ID_OC_EFFECTS);
            if (k < 0 || k >= s->o.effectCount) return TRUE;
            memmove(&s->o.effects[k], &s->o.effects[k + 1], (size_t)(s->o.effectCount - k - 1) * sizeof(CeEffect));
            --s->o.effectCount;
            CeOutcomeRows(dlg, s, k);
            return TRUE;
        }
        if (id == IDOK) {
            wchar_t *chance = CeControlText(dlg, ID_OC_CHANCE);
            int weight = 0;
            bool good = chance && CeNumber(chance, &weight) && weight >= 1 && weight <= CE_MAX_WEIGHT;
            free(chance);
            if (!good) { CeRefuse(dlg, TRW(L"The chance must be a whole number from 1 to 1,000.")); return TRUE; }
            wchar_t *result = CeControlText(dlg, ID_OC_RESULT);
            if (!result) return TRUE;
            if (CeLength(result) > CE_MAX_TEXT) {
                free(result);
                CeRefuse(dlg, TRW(L"The result text can be at most 20,000 characters long."));
                return TRUE;
            }
            s->o.weight = weight;
            free(s->o.result);
            s->o.result = result;
            EndDialog(dlg, IDOK);
            return TRUE;
        }
        if (id == IDCANCEL) { EndDialog(dlg, IDCANCEL); return TRUE; }
        break;
    }
    case WM_CLOSE: EndDialog(dlg, IDCANCEL); return TRUE;
    }
    return FALSE;
}

static Template &CeOutcomeTemplate() {
    static Template t;
    t.Begin(TRW(L"Outcome"), 400, 306);
    t.Item(STATIC, SS_LEFT, 10, 12, 140, 10, -1, TRW(L"Chance (1 to 1,000):"));
    t.Item(EDIT, kCeLine, 154, 10, 60, 13, ID_OC_CHANCE, L"");
    t.Item(STATIC, SS_LEFT, 222, 12, 168, 18, -1, TRW(L"Against the answer's other outcomes."));
    t.Item(STATIC, SS_LEFT, 10, 32, 380, 10, -1, TRW(L"Result text (optional; shown after the answer, {name} is the "
                                                     L"event's person):"));
    t.Item(EDIT, kCeMultiline, 10, 44, 380, 84, ID_OC_RESULT, L"");
    t.Item(STATIC, SS_LEFT, 10, 130, 380, 10, ID_OC_RESULT_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 10, 146, 380, 10, -1, TRW(L"Effects (up to 16; double-click to edit):"));
    t.Item(LISTBOX, kCeList, 10, 158, 296, 112, ID_OC_EFFECTS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 314, 158, 76, 16, ID_OC_ADD, TRW(L"Add..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 314, 178, 76, 16, ID_OC_CHANGE, TRW(L"Edit..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 314, 198, 76, 16, ID_OC_REMOVE, TRW(L"Remove"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 256, 282, 64, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 326, 282, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return t;
}

// The Outcome dialog on a copy of `o`: with OK the copy replaces it; with Cancel nothing changes.
static bool CeEditOutcome(HWND owner, WOutcome &o) {
    CeOutcomeEdit s;
    if (!WCopyOutcome(s.o, o)) return false;
    bool ok = DialogBoxIndirectParamW(gModule, CeOutcomeTemplate().Get(), owner, CeOutcomeProc, (LPARAM)&s) == IDOK;
    if (ok) { WFreeOutcome(o); o = s.o; }
    else WFreeOutcome(s.o);
    return ok;
}

// ---------------------------------------------------------------- Answer
struct CeAnswerEdit { WAnswer a; int others; bool otherIsOk; };   // the event's other answers; one of them is its OK

static void CeAnswerRows(HWND dlg, CeAnswerEdit *s, int select) {
    SendDlgItemMessageW(dlg, ID_AN_OUTCOMES, LB_RESETCONTENT, 0, 0);
    long long total = 0;
    for (int k = 0; k < s->a.outcomeCount; ++k) total += s->a.outcomes[k].weight;
    for (int k = 0; k < s->a.outcomeCount; ++k) {
        const WOutcome &o = s->a.outcomes[k];
        wchar_t words[64], line[CE_LINE_CAP + 1];
        if (o.result && o.result[0]) {
            int n = 0;
            for (const wchar_t *p = o.result; *p && n < 60; ++p) words[n++] = *p == L'\r' || *p == L'\n' ? L' ' : *p;
            words[n] = 0;
            if (n == 60) wcscpy_s(words + 57, 7, L"...");
        } else {
            wcsncpy_s(words, 64, TRW(L"(no result text)"), _TRUNCATE);
        }
        if (o.effectCount == 1)
            _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"%d. Chance %d in %d, 1 effect: %s"), k + 1, o.weight,
                         (int)total, words);
        else
            _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"%d. Chance %d in %d, %d effects: %s"), k + 1,
                         o.weight, (int)total, o.effectCount, words);
        SendDlgItemMessageW(dlg, ID_AN_OUTCOMES, LB_ADDSTRING, 0, (LPARAM)line);
    }
    CeListWidth(dlg, ID_AN_OUTCOMES);
    CeListRows(dlg, ID_AN_OUTCOMES, select, ID_AN_CHANGE, ID_AN_REMOVE);
}

static INT_PTR CALLBACK CeAnswerProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeAnswerEdit *s = (CeAnswerEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG:
        s = (CeAnswerEdit *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)s);
        SetDlgItemTextW(dlg, ID_AN_LABEL, s->a.label ? s->a.label : L"");
        CeShowCount(dlg, ID_AN_LABEL, ID_AN_LABEL_COUNT, CE_MAX_CHOICE);
        CeAnswerRows(dlg, s, 0);
        CeTestStep(dlg, CE_DLG_ANSWER);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (id == ID_AN_LABEL && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_AN_LABEL, ID_AN_LABEL_COUNT, CE_MAX_CHOICE); return TRUE; }
        if (id == ID_AN_OUTCOMES && HIWORD(wp) == LBN_SELCHANGE) { CeListRows(dlg, ID_AN_OUTCOMES, CeListPick(dlg, ID_AN_OUTCOMES), ID_AN_CHANGE, ID_AN_REMOVE); return TRUE; }
        if (id == ID_AN_ADD) {
            if (s->a.outcomeCount >= CE_MAX_OUTCOMES) { CeRefuse(dlg, TRW(L"An answer can have at most 8 outcomes.")); return TRUE; }
            WOutcome o;
            memset(&o, 0, sizeof(o));
            o.weight = 1;
            o.result = CeDup(L"");
            if (o.result && CeEditOutcome(dlg, o)) { s->a.outcomes[s->a.outcomeCount++] = o; CeAnswerRows(dlg, s, s->a.outcomeCount - 1); }
            else WFreeOutcome(o);
            return TRUE;
        }
        if (id == ID_AN_CHANGE || (id == ID_AN_OUTCOMES && HIWORD(wp) == LBN_DBLCLK)) {
            int k = CeListPick(dlg, ID_AN_OUTCOMES);
            if (k >= 0 && k < s->a.outcomeCount && CeEditOutcome(dlg, s->a.outcomes[k])) CeAnswerRows(dlg, s, k);
            return TRUE;
        }
        if (id == ID_AN_REMOVE) {
            int k = CeListPick(dlg, ID_AN_OUTCOMES);
            if (k < 0 || k >= s->a.outcomeCount) return TRUE;
            WFreeOutcome(s->a.outcomes[k]);
            memmove(&s->a.outcomes[k], &s->a.outcomes[k + 1], (size_t)(s->a.outcomeCount - k - 1) * sizeof(WOutcome));
            --s->a.outcomeCount;
            CeAnswerRows(dlg, s, k);
            return TRUE;
        }
        if (id == IDOK) {
            wchar_t *label = CeControlText(dlg, ID_AN_LABEL);
            if (!label) return TRUE;
            const wchar_t *refused = 0;
            if (CeLength(label) > CE_MAX_CHOICE) refused = TRW(L"The button's words can be at most 60 characters long.");
            else if (!label[0] && s->others > 0)
                refused = TRW(L"Only an event's one answer can be left without words: it is then its single OK "
                              L"button. Write the button's words.");
            else if (label[0] && s->otherIsOk)
                refused = TRW(L"This event's other answer is its single OK button (it has no words). Give it words "
                              L"first, or remove it.");
            if (refused) { free(label); CeRefuse(dlg, refused); return TRUE; }
            free(s->a.label);
            s->a.label = label;
            EndDialog(dlg, IDOK);
            return TRUE;
        }
        if (id == IDCANCEL) { EndDialog(dlg, IDCANCEL); return TRUE; }
        break;
    }
    case WM_CLOSE: EndDialog(dlg, IDCANCEL); return TRUE;
    }
    return FALSE;
}

static Template &CeAnswerTemplate() {
    static Template t;
    t.Begin(TRW(L"Answer"), 380, 262);
    t.Item(STATIC, SS_LEFT, 10, 12, 70, 10, -1, TRW(L"Button words:"));
    // the counter as wide as the Write an Event window's title counter: "61 / 60 characters - too long" on one line
    t.Item(EDIT, kCeLine, 84, 10, 172, 13, ID_AN_LABEL, L"");
    t.Item(STATIC, SS_LEFT, 262, 12, 108, 10, ID_AN_LABEL_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 10, 28, 360, 20, ID_AN_NOTE,
           TRW(L"Leave the words empty only for an event's one answer: it is then a single OK button. With no "
               L"outcome, the button just closes the event."));
    t.Item(STATIC, SS_LEFT, 10, 52, 360, 10, -1,
           TRW(L"Outcomes (up to 8; one of them happens, picked by the chances; double-click to edit):"));
    t.Item(LISTBOX, kCeList, 10, 64, 276, 164, ID_AN_OUTCOMES, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 294, 64, 76, 16, ID_AN_ADD, TRW(L"Add..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 294, 84, 76, 16, ID_AN_CHANGE, TRW(L"Edit..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 294, 104, 76, 16, ID_AN_REMOVE, TRW(L"Remove"));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 236, 238, 64, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 306, 238, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return t;
}

// The Answer dialog on a copy of `a` (`others`: the event's other answers, `otherIsOk`: one of them is its OK button).
static bool CeEditAnswer(HWND owner, WAnswer &a, int others, bool otherIsOk) {
    CeAnswerEdit s;
    if (!WCopyAnswer(s.a, a)) { WFreeAnswer(s.a); return false; }
    s.others = others;
    s.otherIsOk = otherIsOk;
    bool ok = DialogBoxIndirectParamW(gModule, CeAnswerTemplate().Get(), owner, CeAnswerProc, (LPARAM)&s) == IDOK;
    if (ok) { WFreeAnswer(a); a = s.a; }
    else WFreeAnswer(s.a);
    return ok;
}

// ---------------------------------------------------------------- Write an Event
// index: the event edited (-1 a new one); saved: its place. `purchase`: the Custom Event editor the bought row opens
// (VV's dialog 302: the draft, Who, "Not in this game...", "From the library...", Queue event); `who` its family member
// in the picture (-1 Random); `pick` an event chosen in the library (-1 none).
struct CeWriterEdit { WEvent e; int index; int saved; bool purchase; int who; int pick; };

// The Custom Event editor's own parts (b200customevents.cpp, after the library window it opens).
static void CeEditorInit(HWND dlg, CeWriterEdit *s);
static void CeEditorCommand(HWND dlg, CeWriterEdit *s, int id);
static bool CeEditorQueue(HWND dlg, CeWriterEdit *s);       // true: queued (the editor closes)
static void CeEditorKeep(HWND dlg, CeWriterEdit *s);        // the words typed kept as the draft

static bool CeOtherIsOk(const WEvent &e, int except) {
    for (int k = 0; k < e.answerCount; ++k) if (k != except && !e.answers[k].label[0]) return true;
    return false;
}

static void CeWriterRows(HWND dlg, CeWriterEdit *s, int select) {
    SendDlgItemMessageW(dlg, ID_WR_ANSWERS, LB_RESETCONTENT, 0, 0);
    for (int k = 0; k < s->e.answerCount; ++k) {
        const WAnswer &a = s->e.answers[k];
        wchar_t line[CE_LINE_CAP + 1];
        const wchar_t *words = a.label[0] ? a.label : TRW(L"(a single OK button)");
        if (a.outcomeCount == 1) _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"%d. %s - 1 outcome"), k + 1, words);
        else _snwprintf_s(line, CE_LINE_CAP + 1, _TRUNCATE, TRW(L"%d. %s - %d outcomes"), k + 1, words, a.outcomeCount);
        SendDlgItemMessageW(dlg, ID_WR_ANSWERS, LB_ADDSTRING, 0, (LPARAM)line);
    }
    CeListWidth(dlg, ID_WR_ANSWERS);
    CeListRows(dlg, ID_WR_ANSWERS, select, ID_WR_CHANGE, ID_WR_REMOVE);
}

// "How it comes:": the subject and the sender only with Email (their words stay in the boxes), and the editor's note.
static void CeHowItComes(HWND dlg, bool purchase) {
    const bool email = IsDlgButtonChecked(dlg, ID_WR_EMAIL) == BST_CHECKED;
    EnableWindow(GetDlgItem(dlg, ID_WR_SUBJECT), email);
    EnableWindow(GetDlgItem(dlg, ID_WR_FROM), email);
    if (!purchase) return;
    SetDlgItemTextW(dlg, ID_WR_NOTE,
        email ? TRW(L"It comes as an e-mail: drop a family member on the computer to read it. Queue event also keeps it "
                    L"on this computer (From the library... lists it); Cancel keeps what you typed for the next time.")
              : TRW(L"It happens shortly, once the store is closed, as a bought event does. Queue event also keeps it on "
                    L"this computer (From the library... lists it); Cancel keeps what you typed for the next time."));
}

// How it comes, its subject and its sender, from the boxes to the event being written. False when memory runs out.
static bool CeKeepHeader(HWND dlg, WEvent &e) {
    wchar_t *subject = CeControlText(dlg, ID_WR_SUBJECT), *from = CeControlText(dlg, ID_WR_FROM);
    if (!subject || !from) { free(subject); free(from); return false; }
    free(e.subject); free(e.from);
    e.subject = subject; e.from = from;
    e.email = IsDlgButtonChecked(dlg, ID_WR_EMAIL) == BST_CHECKED;
    return true;
}

static INT_PTR CALLBACK CeWriterProc(HWND dlg, UINT msg, WPARAM wp, LPARAM lp) {
    CeWriterEdit *s = (CeWriterEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    switch (msg) {
    case WM_INITDIALOG:
        s = (CeWriterEdit *)lp;
        SetWindowLongPtrW(dlg, DWLP_USER, (LONG_PTR)s);
        SendDlgItemMessageW(dlg, ID_WR_TEXT, EM_SETLIMITTEXT, 0, 0);      // never cut a paste: OK names the limit
        SetDlgItemTextW(dlg, ID_WR_TITLE, s->e.title);
        SetDlgItemTextW(dlg, ID_WR_TEXT, s->e.text);
        CeShowCount(dlg, ID_WR_TITLE, ID_WR_TITLE_COUNT, CE_MAX_TITLE);
        CeShowCount(dlg, ID_WR_TEXT, ID_WR_TEXT_COUNT, CE_MAX_TEXT);
        CheckRadioButton(dlg, ID_WR_POPUP, ID_WR_EMAIL, s->e.email ? ID_WR_EMAIL : ID_WR_POPUP);
        SetDlgItemTextW(dlg, ID_WR_SUBJECT, s->e.subject ? s->e.subject : L"");
        SetDlgItemTextW(dlg, ID_WR_FROM, s->e.from ? s->e.from : L"");
        CeHowItComes(dlg, s->purchase);
        CeWriterRows(dlg, s, 0);
        if (s->purchase) CeEditorInit(dlg, s);
        CeTestStep(dlg, s->purchase ? CE_DLG_EDITOR : CE_DLG_WRITER);
        scroll_both_attach(dlg);   // both scroll bars, always (the owner, 2026-12-12)
        return TRUE;
    case WM_COMMAND: {
        int id = LOWORD(wp);
        if (s->purchase && (id == ID_WR_OMITTED || id == ID_WR_LIBRARY || id == ID_WR_HELP)) {
            CeEditorCommand(dlg, s, id);
            return TRUE;
        }
        if ((id == ID_WR_POPUP || id == ID_WR_EMAIL) && HIWORD(wp) == BN_CLICKED) { CeHowItComes(dlg, s->purchase); return TRUE; }
        if (id == ID_WR_TITLE && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WR_TITLE, ID_WR_TITLE_COUNT, CE_MAX_TITLE); return TRUE; }
        if (id == ID_WR_TEXT && HIWORD(wp) == EN_CHANGE) { CeShowCount(dlg, ID_WR_TEXT, ID_WR_TEXT_COUNT, CE_MAX_TEXT); return TRUE; }
        if (id == ID_WR_ANSWERS && HIWORD(wp) == LBN_SELCHANGE) { CeListRows(dlg, ID_WR_ANSWERS, CeListPick(dlg, ID_WR_ANSWERS), ID_WR_CHANGE, ID_WR_REMOVE); return TRUE; }
        if (id == ID_WR_ADD) {
            if (s->e.answerCount >= CE_MAX_CHOICES) { CeRefuse(dlg, TRW(L"An event has at most 7 answers.")); return TRUE; }
            WAnswer a;
            memset(&a, 0, sizeof(a));
            a.label = CeDup(L"");
            if (a.label && CeEditAnswer(dlg, a, s->e.answerCount, CeOtherIsOk(s->e, -1))) {
                s->e.answers[s->e.answerCount++] = a;
                CeWriterRows(dlg, s, s->e.answerCount - 1);
            } else {
                WFreeAnswer(a);
            }
            return TRUE;
        }
        if (id == ID_WR_CHANGE || (id == ID_WR_ANSWERS && HIWORD(wp) == LBN_DBLCLK)) {
            int k = CeListPick(dlg, ID_WR_ANSWERS);
            if (k >= 0 && k < s->e.answerCount
                && CeEditAnswer(dlg, s->e.answers[k], s->e.answerCount - 1, CeOtherIsOk(s->e, k)))
                CeWriterRows(dlg, s, k);
            return TRUE;
        }
        if (id == ID_WR_REMOVE) {
            int k = CeListPick(dlg, ID_WR_ANSWERS);
            if (k < 0 || k >= s->e.answerCount) return TRUE;
            WFreeAnswer(s->e.answers[k]);
            memmove(&s->e.answers[k], &s->e.answers[k + 1], (size_t)(s->e.answerCount - k - 1) * sizeof(WAnswer));
            --s->e.answerCount;
            CeWriterRows(dlg, s, k);
            return TRUE;
        }
        if (id == IDOK) {
            wchar_t *title = CeControlText(dlg, ID_WR_TITLE), *text = CeControlText(dlg, ID_WR_TEXT);
            const wchar_t *refused = 0;
            if (!title || !text || !CeKeepHeader(dlg, s->e)) refused = TRW(L"There is not enough memory to save the event.");
            else if (!title[0] || CeLength(title) > CE_MAX_TITLE) refused = TRW(L"The title must be 1 to 60 characters long.");
            else if (s->e.email && CeLength(s->e.subject) > CE_MAX_HEADER) refused = TRW(L"The subject is longer than 60 characters.");
            else if (s->e.email && CeLength(s->e.from) > CE_MAX_HEADER) refused = TRW(L"The sender is longer than 60 characters.");
            else if (!text[0] || CeLength(text) > CE_MAX_TEXT) refused = TRW(L"The text must be 1 to 20,000 characters long.");
            else if (s->e.answerCount > 1 && CeOtherIsOk(s->e, -1))
                refused = TRW(L"Only an event's one answer can be left without words. Write the button's words.");
            if (!refused && !CeEventDrawable(title, text, s->e))
                refused = TRW(L"Some letters in this event cannot be shown by the game without the Unicode text "
                              L"patch (they would show as \"?\"). Turn on the Unicode patch in the patcher, or "
                              L"use other letters.");
            if (!refused) {
                unsigned blocked = 0;
                for (int a = 0; a < s->e.answerCount; ++a)
                    for (int o = 0; o < s->e.answers[a].outcomeCount; ++o)
                        for (int x = 0; x < s->e.answers[a].outcomes[o].effectCount; ++x)
                            blocked |= CeEffectFilters(s->e.answers[a].outcomes[o].effects[x]) & gContentFilters;
                // the Custom Event editor refuses it among the purchase's checks (CeEditorQueue: it is logged)
                if (blocked && !s->purchase)
                    refused = CeFilteredWhy(blocked,
                        TRN(L"Your Content Filters keep sickness out (F08 Serious illness and medical emergencies): "
                            L"remove the Sick effect, or untick that filter in the patcher."),
                        TRN(L"Your Content Filters keep out lasting changes to a villager (F27 Lasting changes to a "
                            L"villager): remove the Presentation, Sex change or New hairstyle effect, or untick that filter in the patcher."),
                        TRN(L"Your Content Filters keep sickness and lasting changes to a villager out (F08 Serious "
                            L"illness and medical emergencies, F27 Lasting changes to a villager): remove the Sick, "
                            L"Presentation, Sex change and New hairstyle effects, or untick those filters in the patcher."));
            }
            if (refused) { free(title); free(text); CeRefuse(dlg, refused); return TRUE; }
            free(s->e.title); free(s->e.text);
            s->e.title = title; s->e.text = text;
            if (s->purchase) {                      // the risk, the price, the save: the editor closes when queued
                if (CeEditorQueue(dlg, s)) EndDialog(dlg, IDOK);
                return TRUE;
            }
            int at = CeCommit(s->index, &s->e);
            if (at < 0) {
                CeRefuse(dlg, TRW(L"The event could not be saved in your Documents folder, so nothing was changed. "
                                  L"Check that the folder can be written to, then click OK again."));
                return TRUE;
            }
            s->saved = at;
            EndDialog(dlg, IDOK);
            return TRUE;
        }
        if (id == IDCANCEL) {
            if (s->purchase) CeEditorKeep(dlg, s);  // the words typed wait for the next time (VV's draft)
            EndDialog(dlg, IDCANCEL);
            return TRUE;
        }
        break;
    }
    case WM_CLOSE:
        if (s && s->purchase) CeEditorKeep(dlg, s);
        EndDialog(dlg, IDCANCEL);
        return TRUE;
    }
    return FALSE;
}

// The two rows under the title: how the event comes, and an e-mail's subject and sender.
static void CeHeaderItems(Template &t) {
    t.Item(STATIC, SS_LEFT, 10, 28, 86, 10, -1, TRW(L"How it comes:"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, 98, 27, 100, 12, ID_WR_POPUP, TRW(L"Popup"));
    t.Item(BUTTON, BS_AUTORADIOBUTTON, 204, 27, 100, 12, ID_WR_EMAIL, TRW(L"Email"));
    t.Item(STATIC, SS_LEFT | WS_GROUP, 10, 44, 50, 10, -1, TRW(L"Subject:"));
    t.Item(EDIT, kCeLine, 62, 42, 148, 13, ID_WR_SUBJECT, L"");
    t.Item(STATIC, SS_LEFT, 218, 44, 40, 10, -1, TRW(L"From:"));
    t.Item(EDIT, kCeLine, 262, 42, 148, 13, ID_WR_FROM, L"");
}

static Template &CeWriterTemplate() {
    static Template t;
    t.Begin(TRW(L"Write an Event"), 420, 362);
    t.Item(STATIC, SS_LEFT, 10, 12, 40, 10, -1, TRW(L"Title:"));
    t.Item(EDIT, kCeLine, 52, 10, 244, 13, ID_WR_TITLE, L"");
    t.Item(STATIC, SS_LEFT, 302, 12, 108, 10, ID_WR_TITLE_COUNT, L"");
    CeHeaderItems(t);
    t.Item(STATIC, SS_LEFT, 10, 62, 400, 10, -1,
           TRW(L"Text (what the popup says; {name} is the event's person's name):"));
    t.Item(EDIT, kCeMultiline, 10, 74, 400, 110, ID_WR_TEXT, L"");
    t.Item(STATIC, SS_LEFT, 10, 186, 400, 10, ID_WR_TEXT_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 10, 202, 400, 10, -1,
           TRW(L"Answers (up to 7 buttons; none: one OK button; double-click to edit):"));
    t.Item(LISTBOX, kCeList, 10, 214, 316, 80, ID_WR_ANSWERS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 334, 214, 76, 16, ID_WR_ADD, TRW(L"Add..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 334, 234, 76, 16, ID_WR_CHANGE, TRW(L"Edit..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 334, 254, 76, 16, ID_WR_REMOVE, TRW(L"Remove"));
    t.Item(STATIC, SS_LEFT, 10, 300, 400, 30, ID_WR_NOTE,
           TRW(L"An event written here has one page. Pages that branch are written in the patcher's Custom Events "
               L"folder. OK saves the event on this computer; Cancel keeps nothing of what you changed here."));
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 276, 338, 64, 16, IDOK, TRW(L"OK"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 346, 338, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return t;
}

// The Custom Event editor the bought row opens first (area 1 spec: VV's dialog 302, "Custom Island Event", for a
// family): the title and the description with their counters, the answers (Answer, Outcome, Effect), the family member
// in the picture, "Not in this game...", "From the library...", Queue event (the default) and Cancel.
static Template &CeEditorTemplate() {
    static Template t;
    t.Begin(TRW(L"Custom Event"), 420, 382);
    t.Item(STATIC, SS_LEFT, 10, 12, 86, 10, -1, TRW(L"Event title:"));
    t.Item(EDIT, kCeLine, 98, 10, 198, 13, ID_WR_TITLE, L"");
    t.Item(STATIC, SS_LEFT, 302, 12, 108, 10, ID_WR_TITLE_COUNT, L"");
    CeHeaderItems(t);
    t.Item(STATIC, SS_LEFT, 10, 60, 400, 10, -1, TRW(L"Description:"));
    t.Item(STATIC, SS_LEFT, 10, 71, 400, 10, -1, TRW(L"(what the popup says; {name} is the name of the family "
                                                     L"member in the picture)"));
    t.Item(EDIT, kCeMultiline, 10, 83, 400, 101, ID_WR_TEXT, L"");
    t.Item(STATIC, SS_LEFT, 10, 186, 400, 10, ID_WR_TEXT_COUNT, L"");
    t.Item(STATIC, SS_LEFT, 10, 202, 400, 10, -1,
           TRW(L"Answers (up to 7 buttons; none: one OK button; double-click to edit):"));
    t.Item(LISTBOX, kCeList, 10, 214, 316, 80, ID_WR_ANSWERS, L"");
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 334, 214, 76, 16, ID_WR_ADD, TRW(L"Add..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 334, 234, 76, 16, ID_WR_CHANGE, TRW(L"Edit..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 334, 254, 76, 16, ID_WR_REMOVE, TRW(L"Remove"));
    t.Item(STATIC, SS_LEFT, 10, 302, 120, 10, -1, TRW(L"Family member in the picture:"));
    t.Item(COMBOBOX, CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 132, 300, 194, 120, ID_WR_WHO, L"");
    t.Item(STATIC, SS_LEFT, 10, 320, 400, 30, ID_WR_NOTE, L"");   // CeHowItComes
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 10, 356, 84, 16, ID_WR_OMITTED, TRW(L"Not in this game..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 100, 356, 100, 16, ID_WR_LIBRARY, TRW(L"From the library..."));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 206, 356, 16, 16, ID_WR_HELP, L"?");
    t.Item(BUTTON, BS_DEFPUSHBUTTON | WS_TABSTOP, 266, 356, 74, 16, IDOK, TRW(L"Queue event"));
    t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 346, 356, 64, 16, IDCANCEL, TRW(L"Cancel"));
    return t;
}

// "Write an Event" on written event `index` (-1: a new one). Its place in the list once saved, or -1 (Cancel, or
// nothing could be saved: then nothing changed).
static int CeRunWriter(HWND owner, int index) {
    CeWriterEdit s;
    memset(&s, 0, sizeof(s));
    s.index = index;
    s.saved = -1;
    bool ready = index >= 0 ? WFromEvent(s.e, gCustomEvents[index]) : (s.e.title = CeDup(L""), s.e.text = CeDup(L""),
                                                                        s.e.title && s.e.text);
    if (ready) DialogBoxIndirectParamW(gModule, CeWriterTemplate().Get(), owner, CeWriterProc, (LPARAM)&s);
    WFreeEvent(s.e);
    return s.saved;
}
