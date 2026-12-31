// vf2history_b200.dll -- "Family History", the companion DLL for the B200 Virtual Families 2 executable. One
// feature, one DLL: nothing else is installed here.
//
// It writes ONE log, the Family History, of every family event Virtual Families 2 has, for the Family Tree Maker,
// in the records of the Virtual Families 1 Family History log (vf1logs.dll, VF1 feat/family-history), which are the
// Virtual Villagers Fun Patcher's records with family words: a heading "[YYYY-MM-DD HH:MM:SS] <Kind> <n>" (numbered
// per kind across the slot's files), its "  Label: value" lines (a family member's own lines one step further in),
// then a blank line; a family member is written as the Virtual Villagers patcher writes a villager (the name, then
// the age, sex, head and body). Virtual Families 2 keeps no history (docs/vf2-save-format.md section 9), so each
// record is written at the moment the game makes the event, from the game's own memory, with the game's own words
// where it has them (theStringManager: "Male", "Female", "Nursing", the causes of death, "New Generation",
// "{name} is going to college!", "Adoption Services", "The Little Visitor", "The Talent Scout", and each Random
// Event's own title). Virtual Families 2 has no family surname: the header names the family by the player name the
// save holds (gs+25ABCh), as Rename Family does. Per save slot, beside the save, and nothing else:
//
//   <save folder>\Virtual Families 2 Patcher\Save <N>\Logs\Family History\Family History <k>.txt
//
// The file opens with "Family: <name> (Save <N>)"; after 2000 records the next one opens file <k+1>. A new family
// (the adoption of a founder, unless it follows Evict Family) and Start Over delete that slot's folder, Backups and
// pictures excepted (WipeSlot); an existing family seen for the first time gets its Family Tree as "[backfilled, no
// date] Family Tree <n>" records, once (never when the log already holds a record).
//
// The B200 executable is RELOCATED (DYNAMICBASE) and each matrix variant links to different addresses, so this
// DLL holds NO game address. b200history_sites.h (generated and proved by runtime/tools/gen_b200_history_sites.py)
// holds pinned runs of the core variant with wildcards where a relocated field, a call displacement or another
// companion's entry hook sits; Resolve() finds every run in the live image exactly once and derives each
// address from where they were found.
//
// The executable's dormant loader (.vf2hist byte, 0 as built) loads this DLL only when the patcher setting is
// on, after the Time Controls and Up to 28 Children DLLs, and calls B200History_Startup() once before the game
// loop. Installing is: setting -> resolve -> plan -> apply, all or nothing. With the setting off, or anything
// the resolver cannot prove, NOTHING is written and the game is B200's own bytes. What it writes: 18 call
// retargets (each call goes to a handler here that makes the same call), one entry jmp (CVillager::Impregnate,
// 6 bytes stolen into a trampoline), and theGameState's Load vtable slot (chained to whatever it holds: the
// stock function or the Time Controls handler).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stddef.h>

#include "b200history_sites.h"
#include "b200name_limit.h"      // kNameBoxBytes: the one name limit (src/vf2_game_text.py)
#include "b200names_file.h"      // the Names file: header, CRC-32, one record (the Unicode text DLL writes it)
#include "b200unicode_text.h"    // the stored form and characters, as the Unicode text DLL reads the Names file
#include "../b200stats/family_stats_live.h"   // Family Statistics: what this DLL hands vf2stats_b200.dll at a save
#include "../shared/baby_alike.h"
#include "../common/save_layout.h"   // where the Names file is (the one native router)

// Names (docs/UNICODE_TEXT.md, "Names up to 1,200 bytes"; runtime/native/b200unicode/b200names.inc): with a Unicode
// text setting on, a name longer than its save field is kept in the save as a SHORT FORM ("Maximilianus Fi...",
// "2...") and whole in the slot's Names file, <save folder>\Virtual Families 2 Patcher Data\Names\<save file>.txt.
// The log writes WHOLE names, as the Virtual Families 1 Family History does and as the game shows them: a name that
// ends with "..." is looked up in the Names file the way the Unicode text DLL's draw path looks it up (the current
// slot's file first, then the others'; the file read again when a short form is not yet known, since the Unicode
// text DLL writes it the moment a name is typed). A name the file does not hold, or no file, is written exactly as
// the save holds it (the patcher's readers, src/vf2_family_history.py, still expand old short forms themselves).

// ---------------------------------------------------------------- the sites
static unsigned Sites[HIST_SITE_COUNT];
#define SITE(name) (Sites[HIST_SITE_##name])

// ---------------------------------------------------------------- status block
// B200History_Status: what this launch installed and what the log did.
//   magic 'B2HI', version, requested, resolved, installed, writeMask (bit w: write w live),
//   records (Family History records written this session), lastLoad (0 none, 1 log created / found,
//   2 backfilled), wipes.
struct HistStatus {
    unsigned magic;
    unsigned version;
    unsigned requested;
    unsigned resolved;
    unsigned installed;
    unsigned writeMask;
    unsigned records;
    unsigned lastLoad;
    unsigned wipes;
};
extern "C" __declspec(dllexport) volatile HistStatus B200History_Status = { HIST_STATUS_MAGIC, 2u, 0, 0, 0, 0, 0, 0, 0 };

static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];

// Every path buffer of a save's files: room for the slot folder below a save folder up to MAX_PATH and the deepest
// name in it (SlotRoot keeps 120 more). A path past MAX_PATH (a deep save folder) is read and written by its long
// form (../common/long_path.h, through save_layout.h), as the wipe's own.
static const unsigned kHistPathCap = MAX_PATH + 192;

static void *Alloc(unsigned n) { return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n); }
static void Release(void *p) { if (p) HeapFree(GetProcessHeap(), 0, p); }

// The whole name a stored name (at most `max` bytes) is the short form of, nul-terminated; 0 when it is none.
static const char *WholeName(const char *stored, unsigned max);

// ================================================================ small helpers (no C runtime)
static void Copy(void *dst, const void *src, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const volatile unsigned char *s = (const volatile unsigned char *)src;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}

static void Zero(void *dst, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    for (unsigned i = 0; i < n; ++i) d[i] = 0;
}

static unsigned Length(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }

static bool SameText(const char *a, const char *b, unsigned max) {
    for (unsigned i = 0; i < max; ++i) {
        if (a[i] != b[i]) return false;
        if (!a[i]) return true;
    }
    return true;
}

static bool StartsWith(const char *s, const char *prefix) {
    for (unsigned i = 0; prefix[i]; ++i) if (s[i] != prefix[i]) return false;
    return true;
}

static char Lower(char c) { return c >= 'A' && c <= 'Z' ? (char)(c - 'A' + 'a') : c; }

// The wipe walks wide (DeleteTree): a name or path read as UTF-16 against an ASCII name, any case; only A-Z fold, and
// a character past ASCII never equals one.
static unsigned Length(const wchar_t *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }

static wchar_t LowerW(wchar_t c) { return c >= L'A' && c <= L'Z' ? (wchar_t)(c - L'A' + L'a') : c; }

static bool SameNameIgnoringCase(const wchar_t *a, const char *b) {
    for (unsigned i = 0;; ++i) {
        wchar_t c = a[i] >= L'A' && a[i] <= L'Z' ? (wchar_t)(a[i] - L'A' + L'a') : a[i];
        if (c != (wchar_t)(unsigned char)Lower(b[i])) return false;
        if (!a[i]) return true;
    }
}

// A text being built in a fixed buffer; anything past the end is dropped, never overrun.
struct Text {
    char *buf;
    unsigned cap;
    unsigned n;
    void Init(char *b, unsigned c) { buf = b; cap = c; n = 0; buf[0] = 0; }
    Text &S(const char *s) {
        while (s && *s && n + 1 < cap) buf[n++] = *s++;
        buf[n] = 0;
        return *this;
    }
    Text &Name(const char *s, unsigned max) {   // a game text field: at most `max` bytes, tabs and line ends dropped
        for (unsigned i = 0; s && i < max && s[i] && n + 1 < cap; ++i)
            if (s[i] != '\t' && s[i] != '\r' && s[i] != '\n') buf[n++] = s[i];
        buf[n] = 0;
        return *this;
    }
    // Game text (a name, a title) in the log's UTF-8: read with the stored form's per-sequence rule (a valid UTF-8
    // sequence stays, any other byte is its Windows-1252 character), at most `max` bytes, tabs and line ends dropped.
    Text &Utf8(const char *s, unsigned max) {
        const unsigned char *u = (const unsigned char *)s;
        unsigned len = 0;
        while (u && len < max && u[len]) ++len;
        unsigned cp, k;
        unsigned char seq[4];
        for (unsigned i = 0; i < len; i += k) {
            k = ut::ReadChar(u, len, i, &cp);
            if (cp == '\t' || cp == '\r' || cp == '\n') continue;
            unsigned m = ut::PutUtf8(cp, seq);
            if (n + m >= cap) break;
            for (unsigned j = 0; j < m; ++j) buf[n++] = (char)seq[j];
        }
        buf[n] = 0;
        return *this;
    }
    Text &Whole(const char *s, unsigned max) {  // a name field: the whole name its short form stands for, else itself
        const char *w = WholeName(s, max);
        return w ? Utf8(w, kNameBoxBytes) : Utf8(s, max);
    }
    Text &U(unsigned v) {
        char d[12];
        unsigned k = 0;
        do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
        while (k && n + 1 < cap) buf[n++] = d[--k];
        buf[n] = 0;
        return *this;
    }
    Text &I(int v) {
        if (v < 0) { S("-"); return U(0u - (unsigned)v); }
        return U((unsigned)v);
    }
    Text &Two(unsigned v) { if (v < 10) S("0"); return U(v); }
    Text &NL() { return S("\r\n"); }
    // Another companion's words (UTF-16) in the log's UTF-8, at most `max` characters, tabs and line ends dropped.
    Text &W(const wchar_t *s, unsigned max = 0x4000) {
        unsigned char seq[4];
        for (unsigned i = 0; s && s[i] && i < max; ++i) {
            unsigned cp = (unsigned short)s[i];
            if (cp >= 0xD800 && cp < 0xDC00 && s[i + 1] >= 0xDC00 && s[i + 1] < 0xE000)
                cp = 0x10000 + ((cp - 0xD800) << 10) + ((unsigned short)s[++i] - 0xDC00);
            else if (cp >= 0xD800 && cp < 0xE000) cp = 0xFFFD;
            if (cp == '\t' || cp == '\r' || cp == '\n') continue;
            unsigned m = ut::PutUtf8(cp, seq);
            if (n + m >= cap) break;
            for (unsigned j = 0; j < m; ++j) buf[n++] = (char)seq[j];
        }
        buf[n] = 0;
        return *this;
    }
};

// ---------------------------------------------------------------- install log
// vf2history.log beside the DLL: what this launch installed (as vf2time.log and vf2kids.log). Not in the
// emulator test build.
static bool LogStarted;

#ifdef B200HISTORY_TEST
static void Log(const char *, const char * = 0) {}
#else
static void Log(const char *what, const char *name = 0) {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 16 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *file = L"vf2history.log";
    for (unsigned i = 0; file[i]; ++i) path[n++] = file[i];
    path[n] = 0;
    char line[300];
    Text t;
    t.Init(line, sizeof(line));
    t.S(what);
    if (name) t.S(": ").S(name);
    t.NL();
    HANDLE h = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    DWORD written = 0;
    WriteFile(h, line, t.n, &written, 0);
    CloseHandle(h);
}
#endif

// ================================================================ resolver
struct ImageRange { unsigned base, size; };
static const unsigned kMaxRanges = 24;
static unsigned ImageBase, ImageSize;

static unsigned ExecutableSections(ImageRange *code, unsigned *count) {
    HMODULE exe = GetModuleHandleW(0);
    *count = 0;
    if (!exe) return 0;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    ImageBase = (unsigned)exe;
    ImageSize = nt->OptionalHeader.SizeOfImage;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        if ((s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) && *count < kMaxRanges) {
            code[*count].base = (unsigned)exe + s[i].VirtualAddress;
            code[*count].size = size;
            ++*count;
        }
    }
    return (unsigned)exe;
}

static bool InImage(unsigned va) { return va >= ImageBase && va - ImageBase < ImageSize; }

#ifdef B200HISTORY_TEST
__declspec(noinline)
#endif
static unsigned ScanPattern(const unsigned char *base, unsigned size, const unsigned char *pat,
                            const unsigned char *mask, unsigned len, unsigned *hits) {
    unsigned first = 0, key = 0;
    while (key < len && mask[key]) ++key;
    if (key == len || size < len) return 0;
    unsigned last = size - len;
    for (unsigned pos = 0; pos <= last; ++pos) {
        if (base[pos + key] != pat[key]) continue;
        unsigned i = 0;
        while (i < len && (mask[i] || base[pos + i] == pat[i])) ++i;
        if (i == len) {
            if (!*hits) first = (unsigned)base + pos;
            if (++*hits >= 2) return first;
        }
    }
    return first;
}

static bool Inside(const ImageRange *code, unsigned count, unsigned va, unsigned len) {
    for (unsigned r = 0; r < count; ++r)
        if (va >= code[r].base && va + len <= code[r].base + code[r].size) return true;
    return false;
}

static bool CallTarget(const ImageRange *code, unsigned count, unsigned at, unsigned *target) {
    if (!Inside(code, count, at, 5) || *(const unsigned char *)at != 0xE8) return false;
    *target = at + 5 + *(const unsigned *)(at + 1);
    return true;
}

static const unsigned kPinCount = sizeof(HIST_PINS) / sizeof(HIST_PINS[0]);
static unsigned PinAt[kPinCount];

static bool Resolve() {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    for (unsigned i = 0; i < kPinCount; ++i) PinAt[i] = 0;
    for (unsigned i = 0; i < kPinCount; ++i) {
        const HistPin &pin = HIST_PINS[i];
        if (pin.parent >= 0) continue;
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) { Log("a pin was not found exactly once", pin.name); return false; }
        PinAt[i] = at;
    }
    for (unsigned pass = 0; pass < kPinCount; ++pass) {
        for (unsigned i = 0; i < kPinCount; ++i) {
            const HistPin &pin = HIST_PINS[i];
            if (pin.parent < 0 || PinAt[i] || !PinAt[pin.parent]) continue;
            unsigned target = 0;
            if (!CallTarget(code, codeCount, PinAt[pin.parent] + pin.call_offset, &target)) {
                Log("a pin's parent has no call there", pin.name);
                return false;
            }
            if (!Inside(code, codeCount, target, pin.len)) { Log("a pin lies outside the code", pin.name); return false; }
            for (unsigned k = 0; k < pin.len; ++k) {
                if (!pin.mask[k] && ((const unsigned char *)target)[k] != pin.bytes[k]) {
                    Log("a call target's bytes differ", pin.name);
                    return false;
                }
            }
            PinAt[i] = target;
        }
    }
    for (unsigned i = 0; i < kPinCount; ++i) if (!PinAt[i]) { Log("a pin never resolved", HIST_PINS[i].name); return false; }
    bool have[HIST_SITE_COUNT];
    for (unsigned i = 0; i < HIST_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(HIST_EVIDENCE) / sizeof(HIST_EVIDENCE[0]); ++e) {
        const HistEvidence &ev = HIST_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : *(const unsigned *)at;
        if (have[ev.site] && Sites[ev.site] != v) { Log("two derivations of a site disagree"); return false; }
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < HIST_SITE_COUNT; ++i) if (!have[i]) { Log("a site is underived"); return false; }
    for (unsigned c = 0; c < sizeof(HIST_CALLS) / sizeof(HIST_CALLS[0]); ++c) {
        const HistCall &call = HIST_CALLS[c];
        unsigned target = 0;
        if (!CallTarget(code, codeCount, PinAt[call.pin] + call.offset, &target)) { Log("a call is not a call"); return false; }
        if (target != Sites[call.function]) { Log("a call targets another function"); return false; }
    }
    unsigned phys = SITE(VM_PHYSIOLOGY);
    if (!(SITE(VM_BIRTH) > phys && SITE(VM_BIRTH) < phys + HIST_PHYSIOLOGY_SPAN) ||
        !(SITE(VM_BIRTH_END) > phys && SITE(VM_BIRTH_END) < phys + HIST_PHYSIOLOGY_SPAN)) {
        Log("the delivery is not inside the physiology pass");
        return false;
    }
    return true;
}

// ================================================================ the game
typedef bool (__thiscall *ImpregnateFn)(void *mother, int one, const char *father, int head, int body, int flag);
typedef void (__thiscall *ThisVoidFn)(void *self);
typedef void (__thiscall *TreeVillagerFn)(void *tree, void *villager);
typedef bool (__thiscall *TreeVillagerBoolFn)(void *tree, void *villager);
typedef bool (__thiscall *UpdateParentsFn)(void *tree, void *a, void *b);
typedef bool (__thiscall *NextGenerationFn)(void *tree, void *villager, int source);
typedef int (__thiscall *DoModalFn)(void *dialog, void *scene, int flag);
typedef void (__thiscall *ChangeNameFn)(void *tree, void *villager, const char *name);
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);
typedef const char *(__stdcall *GetStringFn)(int id);
typedef void *(__cdecl *SingletonFn)();
typedef bool (__thiscall *ThisBoolFn)(const void *self);

static ImpregnateFn OrigImpregnate;
static ThisVoidFn NextPhysiology;
static TreeVillagerFn NextDeathTimeflow, NextDeathBehavior;
static ThisVoidFn NextCollege, NextBoardingSchool, NextTalentScout;
static UpdateParentsFn NextMarriage;
static ThisVoidFn NextDivorce;
static TreeVillagerBoolFn NextNewFamily, NextLittleVisitor1, NextLittleVisitor2, NextAdoption;
static NextGenerationFn NextNextGeneration;
static DoModalFn NextRandomEvent;
static ChangeNameFn NextRenameMessage, NextRenameSelection;
static ThisVoidFn NextEvict, NextStartOver;
static GameStateSlotFn NextLoad, NextSave;

static unsigned char *Tree() { return (unsigned char *)SITE(FAMILY_TREE); }
static unsigned char *Manager() { return (unsigned char *)SITE(VILLAGER_MANAGER); }
static unsigned char *GameState() { return *(unsigned char **)SITE(GAME_STATE_INSTANCE); }
static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }

static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)HIST_HOUSEHOLD_SLOTS) return 0;
    return Manager() + HIST_VILLAGER_ARRAY_OFFSET + (unsigned)slot * HIST_VILLAGER_STRIDE;
}

static int SlotOf(const void *villager) {
    if (!villager) return -1;
    unsigned off = (unsigned)villager - (unsigned)(Manager() + HIST_VILLAGER_ARRAY_OFFSET);
    if (off % HIST_VILLAGER_STRIDE || off / HIST_VILLAGER_STRIDE >= HIST_HOUSEHOLD_SLOTS) return -1;
    return (int)(off / HIST_VILLAGER_STRIDE);
}

static bool Active(const unsigned char *v) { return v && v[HIST_VILLAGER_ACTIVE] != 0; }

static int Generations() {
    int g = I32(Tree(), HIST_TREE_GENERATIONS_FIELD);
    return g < 0 || g > (int)HIST_TREE_GENERATIONS ? 0 : g;
}

static bool Evicted() { return I32(Tree(), HIST_TREE_EVICTED) != 0; }

static unsigned char *Record(int gen) {
    if (gen <= 0 || gen > (int)HIST_TREE_GENERATIONS) return 0;
    unsigned char *rec = Tree() + (unsigned)gen * HIST_FAMILY_RECORD_SIZE - HIST_FAMILY_RECORD_BASE;
    return rec[0] ? rec : 0;
}

static int RecordChildren(const unsigned char *rec) {
    int n = I32(rec, HIST_RECORD_CHILD_COUNT);
    return n < 0 ? 0 : n > (int)HIST_TREE_CHILDREN ? (int)HIST_TREE_CHILDREN : n;
}

static unsigned char *Peep(unsigned char *rec, int which) {    // 0 parent 1, 1 parent 2, 2.. children
    if (which == 0) return rec + HIST_RECORD_PARENT1;
    if (which == 1) return rec + HIST_RECORD_PARENT2;
    return rec + HIST_RECORD_CHILDREN + (unsigned)(which - 2) * HIST_PEEP_RECORD_SIZE;
}

static bool PeepValid(const unsigned char *peep) { return peep && peep[HIST_PEEP_VALID] != 0; }

static int CurrentSlot() {
    unsigned char *gs = GameState();
    if (!gs) return 0;
    int s = I32(gs, HIST_GAME_STATE_SLOT);
    return s >= 1 && s <= 5 ? s : 0;
}

// The family's name in the log's header: the player's name the save slot carries (Virtual Families 2
// villagers have one name each and the save has no family name; docs/vf2-save-format.md section 4).
static const char *FamilyName() {
    unsigned char *gs = GameState();
    return gs ? (const char *)(gs + HIST_GAME_STATE_NICKNAME) : "";
}

// Translations (vf2tr_b200.dll, loaded after this DLL, so it is looked up when a word is written): the log is a file
// the Family Tree Maker reads back, so it is written in English whatever the game shows. B200Tr_English(id) is the
// line's English, B200Tr_EnglishOf(shown) the English of a translated line the game showed; without that DLL (or a
// translation) both leave the game's own words as they are.
typedef const char *(__cdecl *TrEnglishFn)(int);
typedef const char *(__cdecl *TrEnglishOfFn)(const char *);
static const char *EnglishOfId(unsigned id) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrEnglishFn fn = module ? (TrEnglishFn)GetProcAddress(module, "B200Tr_English") : 0;
    return fn ? fn((int)id) : 0;
}
static const char *EnglishOfShown(const char *shown) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrEnglishOfFn fn = module ? (TrEnglishOfFn)GetProcAddress(module, "B200Tr_EnglishOf") : 0;
    const char *english = fn ? fn(shown) : 0;
    return english ? english : shown;
}

// The executable's own words.
static const char *Word(unsigned id) {
    ((SingletonFn)SITE(SM_GET))();
    const char *s = ((GetStringFn)SITE(SM_GET_STRING))((int)id);
    if (!s || (unsigned)s == SITE(STRING_MISSING)) return "";
    const char *english = EnglishOfId(id);
    return english ? english : s;
}
static const char *SexWord(int sex) { return Word(sex == 1 ? HIST_STR_FEMALE : HIST_STR_MALE); }
static const char *CauseWord(int cause) {
    int id = (int)HIST_STR_CAUSE_UNKNOWN + 1 + cause;      // -1 Unknown causes .. 4 Act of Nature
    if (id < (int)HIST_STR_CAUSE_UNKNOWN || id > (int)HIST_STR_CAUSE_LAST) id = (int)HIST_STR_CAUSE_UNKNOWN;
    return Word((unsigned)id);
}

struct Person {
    int slot;
    int sex;
    int age;
    int head;
    int body;
    char name[28];
};

static void Capture(const unsigned char *v, Person &p) {
    Zero(&p, sizeof(p));
    p.slot = SlotOf(v);
    if (!v) { p.slot = -1; return; }
    p.sex = I32(v, HIST_VILLAGER_GENDER);
    p.age = I32(v, HIST_VILLAGER_AGE);
    p.head = I32(v, HIST_VILLAGER_HEAD);
    p.body = I32(v, HIST_VILLAGER_BODY);
    Copy(p.name, v + HIST_VILLAGER_NAME, HIST_VILLAGER_NAME_LEN);
    p.name[HIST_VILLAGER_NAME_LEN] = 0;
}

static unsigned Years(int units) { return units < 0 ? 0u : (unsigned)units / HIST_UNITS_PER_YEAR; }

// Up to 28 Children (vf2kids_b200.dll) keeps children 7..28 out of the record: the executable's .vf2kidt section
// holds that DLL's table of the living ones' villager slots (magic "V2KT", version 1, the count, 22 slots). Null
// when the executable has no such table (built without Up to 28 Children).
struct ExtraChildren {
    unsigned magic;
    unsigned version;
    int count;
    int slots[28 - HIST_TREE_CHILDREN];
};

static const volatile ExtraChildren *ExtraChildrenTable() {
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    if (!exe) return 0;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    const volatile ExtraChildren *found = 0;
    unsigned hits = 0;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        if (!SameText((const char *)s[i].Name, ".vf2kidt", 8)) continue;
        ++hits;
        if (s[i].Misc.VirtualSize >= sizeof(ExtraChildren)) found = (const volatile ExtraChildren *)(exe + s[i].VirtualAddress);
    }
    const unsigned magic = ((unsigned)'T' << 24) | ((unsigned)'K' << 16) | ((unsigned)'2' << 8) | (unsigned)'V';
    return hits == 1 && found && found->magic == magic && found->version == 1 ? found : 0;
}

enum { ROLE_GRANDPARENT = -2 };

// Where the villager stands in the Family Tree: 0 parent 1, 1 parent 2, 2.. a child (children 7..28 from Up to 28
// Children's table), ROLE_GRANDPARENT a parent of the generation before, -1 none of these. A record's slot is
// checked with the name, as the game's own records go stale.
static int TreeRole(const Person &p) {
    unsigned char *rec = Record(Generations());
    if (!rec || p.slot < 0) return -1;
    int n = 2 + RecordChildren(rec);
    for (int k = 0; k < n; ++k) {
        unsigned char *peep = Peep(rec, k);
        if (PeepValid(peep) && I32(peep, HIST_PEEP_SLOT) == p.slot && SameText((const char *)peep, p.name, 25))
            return k;
    }
    if (const volatile ExtraChildren *extra = ExtraChildrenTable()) {
        int count = extra->count < 0 ? 0 : extra->count > 28 - (int)HIST_TREE_CHILDREN ? 28 - (int)HIST_TREE_CHILDREN
                                                                                      : extra->count;
        for (int i = 0; i < count; ++i)
            if (extra->slots[i] == p.slot) return 2 + (int)HIST_TREE_CHILDREN + i;
    }
    if (unsigned char *before = Record(Generations() - 1)) {
        for (int k = 0; k < 2; ++k) {
            unsigned char *peep = Peep(before, k);
            if (PeepValid(peep) && I32(peep, HIST_PEEP_SLOT) == p.slot && SameText((const char *)peep, p.name, 25))
                return ROLE_GRANDPARENT;
        }
    }
    return -1;
}

static const char *RoleText(int role) {
    return role == 0 ? "Parent" : role == 1 ? "Parent (married in)" : role >= 2 ? "Child" :
           role == ROLE_GRANDPARENT ? "Grandparent" : "(not in the Family Tree)";
}

// ---- the Virtual Villagers patcher's record lines ("  Label: value"), a family member as it writes a villager:
// the name, then (one step further in) the age, sex, head and body. The same writers as vf1logs.dll.
static void Field(Text &t, const char *indent, const char *label, const char *value) {
    t.S(indent).S(label).S(": ").S(value).NL();
}

static void Member(Text &t, const char *indent, const char *label, const Person &p, const char *ageLabel) {
    char deeper[12];
    Text d;
    d.Init(deeper, sizeof(deeper));
    d.S(indent).S("  ");
    t.S(indent).S(label).S(": ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    if (ageLabel) t.S(deeper).S(ageLabel).S(": ").U(Years(p.age)).NL();
    t.S(deeper).S("Sex: ").S(SexWord(p.sex)).NL();
    t.S(deeper).S("Head: ").I(p.head).NL();
    t.S(deeper).S("Body: ").I(p.body).NL();
}

// A family member at the top of a record: "  Name: ..", "  <age label>: ..", "  Sex: ..", "  Head: ..", "  Body: ..".
static void Self(Text &t, const Person &p, const char *ageLabel) {
    t.S("  Name: ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    t.S("  ").S(ageLabel).S(": ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    t.S("  Head: ").I(p.head).NL();
    t.S("  Body: ").I(p.body).NL();
}

// A Family Tree record inside a record (it keeps no age): "  <label>: <name>", Sex, Head, Body one step in.
static void PeepLines(Text &t, const char *label, const unsigned char *peep) {
    t.S("  ").S(label).S(": ").Whole((const char *)peep, 25).NL();
    t.S("    Sex: ").S(SexWord(I32(peep, HIST_PEEP_GENDER))).NL();
    t.S("    Head: ").I(I32(peep, HIST_PEEP_HEAD)).NL().S("    Body: ").I(I32(peep, HIST_PEEP_BODY)).NL();
}

static void Generation(Text &t, int g) { t.S("  Generation: ").I(g).NL(); }

// ================================================================ the Family History files
// A file is read whole, however long its names make it (it ends at 2000 records, not at a size): the buffer is this
// one until a file needs more, then a heap buffer kept for the next file. Past kReadMost, or when there is no memory
// for more, a file is read as far as the buffer goes.
static char ReadFirst[0x100000];
static char *ReadBuffer = ReadFirst;
static unsigned ReadRoom = sizeof(ReadFirst);
static const unsigned kReadMost = 256u << 20;

// A record's lines and the text appended to the file: heap buffers of kRecordBytes each (every write into them is
// bounded by Text, so a record that would not fit is cut, never written past the buffer). The largest record is
// Evict Family's, every household member's whole name (up to 30 of kNameBoxBytes, each stored byte up to three in
// UTF-8: 108,000 bytes) on one line, with the heading and a new file's header.
static const unsigned kRecordBytes = 0x20000;
static char *Line, *Body;

static bool EnsureBuffers() {
    if (!Line) Line = (char *)Alloc(kRecordBytes);
    if (!Body) Body = (char *)Alloc(kRecordBytes);
    return Line && Body;
}

// A record's lines begin: t over Body. False (nothing written) when the buffers could not be made.
static bool Begin(Text &t) {
    if (!EnsureBuffers()) return false;
    t.Init(Body, kRecordBytes);
    return true;
}

static const unsigned kMaxFiles = 4096;

static bool ReadWhole(const char *path, unsigned *got) {
    *got = 0;
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD size = GetFileSize(h, 0), n = 0;
    if (size != INVALID_FILE_SIZE && size + 1 >= ReadRoom && size < kReadMost) {
        unsigned room = size + 0x100000;                 // the file goes on growing
        if (char *more = (char *)Alloc(room)) {
            if (ReadBuffer != ReadFirst) Release(ReadBuffer);
            ReadBuffer = more;
            ReadRoom = room;
        }
    }
    BOOL ok = ReadFile(h, ReadBuffer, ReadRoom - 1, &n, 0);
    CloseHandle(h);
    if (!ok) return false;
    ReadBuffer[n] = 0;
    *got = n;
    return true;
}

static bool Exists(const char *path) { return vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES; }

// Every folder from the save folder's drive down to `path`'s own folder.
static void MakeParents(const char *path) {
    char p[kHistPathCap];
    unsigned n = Length(path);
    if (n >= sizeof(p)) return;
    Copy(p, path, n + 1);
    for (unsigned i = 3; i < n; ++i) {
        if (p[i] == '\\') {
            p[i] = 0;
            vf2_long_CreateDirectory(p, 0);
            p[i] = '\\';
        }
    }
}

static bool AppendText(const char *path, const char *text, unsigned len) {
    MakeParents(path);
    HANDLE h = vf2_long_CreateFile(path, FILE_APPEND_DATA, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    BOOL ok = WriteFile(h, text, len, &written, 0) && written == len;
    CloseHandle(h);
    return ok != FALSE;
}

// ---- what the slot's log holds, kept between records, so a record costs its append and not a read of every file:
// each kind's highest number (NextNumber), the newest file's number and its records (NewestFile), worked out by one
// read of the files (HistoryScan) and moved on by each record WriteNow appends (HistoryTrack). Trusted only while
// every file of the log is as this DLL last saw it (HistoryFresh: the same save folder and slot, each file's size and
// last-write time, no newer file); anything else that writes or wipes the folder, a load and a revival forget it, and
// the files are read again.
struct FileStamp { DWORD attributes, sizeHigh, sizeLow; FILETIME written; };
struct KindHigh { unsigned len, high; char name[48]; };
static const unsigned kMaxKinds = 128;
static struct {
    bool ready;                      // the values below are what the files hold, while HistoryFresh says so
    char first[kHistPathCap];       // the slot's "Family History 1.txt" (its save folder and slot)
    unsigned newest, records;        // NewestFile's two
    unsigned size;                   // the newest file's size
    char last;                       // its last byte ('\n' when it is empty)
    bool overflow;                   // kinds[] was full: a kind not there is read from the files
    unsigned kindCount;
    KindHigh kinds[kMaxKinds];
    FileStamp stamps[kMaxFiles + 1];
} Known;

static void HistoryForget() { Known.ready = false; }

// Text appended to the log by anything but WriteNow (the first file's header, a kept Start Over record).
static bool Append(const char *path, const char *text, unsigned len) {
    HistoryForget();
    return AppendText(path, text, len);
}

// <save folder>\ (from the game's own save path, MakeGameStatePath, theGameState vtable +0Ch).
static bool SaveFolder(char *out, unsigned cap) {
    unsigned char *state = GameState();
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[HIST_LDW_PATH_VSLOT / 4])(state, 1);
    unsigned n = Length(save);
    if (!save || n == 0 || n + 1 >= MAX_PATH) return false;
    unsigned cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (cut == 0 || cut + 1 >= cap) return false;
    Copy(out, save, cut);
    out[cut] = 0;
    return true;
}

// ================================================================ whole names (the slot's Names file)
// The Unicode text DLL's own rule, read the same way (b200names.inc LoadSlot): "VF2 Names 2" (or 1), then one line per short
// form, short<TAB>room<TAB>whole name, in UTF-8; a line that is not a valid short form (ends with "...", at most 24
// bytes stored, fits its room) for a valid name (at least one character, at most kNameBoxBytes bytes stored, no
// control characters) is left out; the first line of a short form in a slot's file counts. Each name is kept in the
// stored form (b200unicode_text.h Encode: the bytes the save would hold), the form every line of the log is in.
struct WholeEntry { unsigned slot, shortLen, wholeLen; char *shortForm, *whole; };
static const unsigned kMaxWhole = 1024;
static WholeEntry Wholes[kMaxWhole];
static unsigned WholeCount;
static bool WholeLoaded[6];

static unsigned FieldLength(const char *s, unsigned max) {
    unsigned n = 0;
    while (s && n < max && s[n]) ++n;
    return n;
}

static bool SameBytes(const char *a, unsigned an, const char *b, unsigned bn) {
    if (an != bn) return false;
    for (unsigned i = 0; i < an; ++i) if (a[i] != b[i]) return false;
    return true;
}

static bool EndsWithMark(const char *s, unsigned n) {
    return n >= 3 && s[n - 1] == '.' && s[n - 2] == '.' && s[n - 3] == '.';
}

// The slot's Names file, where the router says it is (../common/save_layout.h, as b200names.inc NamesPath asks it):
// <save folder>\Virtual Families 2 Patcher Data\Names\<the slot's save file>.txt, or the same name in the save's own
// Virtual Families 2 Patcher\Save <S>\Data\Names. Read only.
static bool NamesPath(int slot, char *out, unsigned cap) {
    unsigned char *state = GameState();
    if (!state || slot < 1 || slot > 5) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[HIST_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save || !Length(save)) return false;
    for (unsigned i = 0; save[i]; ++i)
        if (save[i] == '\t' || save[i] == '\r' || save[i] == '\n') return false;   // never a path's
    return vf2_layout_place(save, VF2_KIND_NAMES, out, cap, 0, 0, 0) != 0;
}

// A whole name the Names file may hold (b200names.inc NameOk).
static bool NameOk(const unsigned *cps, unsigned n, unsigned storedLen) {
    if (!n || storedLen > kNameBoxBytes) return false;
    for (unsigned i = 0; i < n; ++i)
        if (cps[i] < 0x20 || (cps[i] >= 0x7F && cps[i] < 0xA0) || (cps[i] >= 0xD800 && cps[i] <= 0xDFFF)) return false;
    return true;
}

// UTF-8 text -> the stored form (into out, cap bytes): its length, or -1 when it is not valid (b200names.inc FromUtf8).
static int FromUtf8(const unsigned char *s, unsigned n, unsigned char *out, unsigned cap, bool name) {
    static unsigned cps[1300];
    unsigned count = 0, i = 0, cp;
    while (i < n) {
        unsigned k = ut::Utf8Seq(s + i, n - i, &cp);
        if (!k || count >= 1300) return -1;
        cps[count++] = cp;
        i += k;
    }
    int len = ut::Encode(cps, count, out, cap);
    if (len < 0) return -1;
    if (name && !NameOk(cps, count, (unsigned)len)) return -1;
    return len;
}

static bool WholeInSlot(unsigned slot, const char *s, unsigned n) {
    for (unsigned i = 0; i < WholeCount; ++i)
        if (Wholes[i].slot == slot && SameBytes(Wholes[i].shortForm, Wholes[i].shortLen, s, n)) return true;
    return false;
}

static bool AddWhole(unsigned slot, const char *s, unsigned sn, const char *w, unsigned wn) {
    if (WholeCount >= kMaxWhole || wn > kNameBoxBytes) return false;
    char *copy = (char *)Alloc(sn + 1 + wn + 1);
    if (!copy) return false;
    WholeEntry &e = Wholes[WholeCount++];
    e.slot = slot; e.shortLen = sn; e.wholeLen = wn; e.shortForm = copy; e.whole = copy + sn + 1;
    Copy(e.shortForm, s, sn);
    e.shortForm[sn] = 0;
    Copy(e.whole, w, wn);
    e.whole[wn] = 0;
    return true;
}

static void ForgetWhole(int slot) {
    unsigned k = 0;
    for (unsigned i = 0; i < WholeCount; ++i) {
        if (slot > 0 && Wholes[i].slot != (unsigned)slot) { Wholes[k++] = Wholes[i]; continue; }
        Release(Wholes[i].shortForm);
    }
    WholeCount = k;
    for (int s = 1; s <= 5; ++s) if (slot <= 0 || s == slot) WholeLoaded[s] = false;
}

static void LoadWhole(int slot) {
    char path[kHistPathCap];
    if (slot < 1 || slot > 5 || !NamesPath(slot, path, sizeof(path))) return;
    WholeLoaded[slot] = true;
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD size = GetFileSize(h, 0), got = 0;
    unsigned char *text = size && size < (4u << 20) ? (unsigned char *)Alloc(size + 1) : 0;
    bool ok = text && ReadFile(h, text, size, &got, 0) && got == size;
    CloseHandle(h);
    if (!ok) { Release(text); return; }
    unsigned at = 0;
    int version = nf::Header(text, size, &at);
    if (!version) { Release(text); return; }
    static unsigned char shortForm[64], whole[kNameBoxBytes + 8];
    while (at < size) {
        unsigned end = at;
        while (end < size && text[end] != '\n') ++end;
        unsigned stop = end > at && text[end - 1] == '\r' ? end - 1 : end;
        unsigned tab1, tab2, body, room;
        // a record cut short, merged with another or with a wrong checksum is skipped (b200names_file.h)
        if (nf::Split(text, at, stop, version, &tab1, &tab2, &body, &room) && room >= 1 &&
            room < kNameBoxBytes) {
            int sn = FromUtf8(text + at, tab1 - at, shortForm, room < sizeof(shortForm) ? room : 0, false);
            int wn = FromUtf8(text + tab2 + 1, body - tab2 - 1, whole, kNameBoxBytes, true);
            if (sn > 0 && wn > 0 && sn <= 24 && EndsWithMark((const char *)shortForm, (unsigned)sn) &&
                !WholeInSlot((unsigned)slot, (const char *)shortForm, (unsigned)sn))
                AddWhole((unsigned)slot, (const char *)shortForm, (unsigned)sn, (const char *)whole, (unsigned)wn);
        }
        at = end + 1;
    }
    Release(text);
}

static void EnsureWhole() {
    for (int s = 1; s <= 5; ++s) if (!WholeLoaded[s]) LoadWhole(s);
}

// The entry whose short form is s (n bytes): the current slot's first, else any slot's (b200names.inc FindShort).
static int FindWhole(const char *s, unsigned n) {
    int any = -1;
    unsigned prefer = (unsigned)CurrentSlot();
    for (unsigned i = 0; i < WholeCount; ++i)
        if (SameBytes(Wholes[i].shortForm, Wholes[i].shortLen, s, n)) {
            if (Wholes[i].slot == prefer) return (int)i;
            if (any < 0) any = (int)i;
        }
    return any;
}

static const char *WholeName(const char *stored, unsigned max) {
    unsigned n = FieldLength(stored, max);
    if (!EndsWithMark(stored, n)) return 0;
    EnsureWhole();
    int e = FindWhole(stored, n);
    if (e < 0) {                       // not known yet: the Unicode text DLL may have written it since
        int slot = CurrentSlot();
        if (slot) { ForgetWhole(slot); LoadWhole(slot); e = FindWhole(stored, n); }
    }
    return e < 0 ? 0 : Wholes[e].whole;
}

static const char kSaves[] = "Virtual Families 2 Patcher\\Save ";

// <save folder>\Virtual Families 2 Patcher\Save <slot>
static bool SlotRoot(int slot, Text &t) {
    char folder[MAX_PATH];
    if (slot < 1 || slot > 5 || !SaveFolder(folder, sizeof(folder))) return false;
    t.S(folder).S(kSaves).U((unsigned)slot);
    return t.n + 120 < t.cap;
}

// ...\Logs\Family History\Family History <k>.txt
static bool HistoryFile(int slot, unsigned number, char *out, unsigned cap) {
    Text t;
    t.Init(out, cap);
    if (!SlotRoot(slot, t)) return false;
    t.S("\\Logs\\Family History\\Family History ").U(number).S(".txt");
    if (t.n + 8 >= cap) return false;
    vf2_layout_file(out, cap);                 // or its short name, "Patcher\Save <S>\Logs\History <k>.txt"
    return true;
}

// "Family: <name> (Save <N>)" -- the header every file opens with (the Virtual Villagers logs'
// "Village: <name> (Save <S>)").
static void Header(Text &t, int slot) {
    const char *name = FamilyName();
    t.S("Family: ");
    if (name[0]) t.Whole(name, HIST_GAME_STATE_NICKNAME_LEN - 1); else t.S("(no name)");
    t.S(" (Save ").U((unsigned)slot).S(")").NL();
}

// The records of the text: their heading lines start with "[" (the dated and backfilled ones).
static unsigned CountRecords(const char *text, unsigned len) {
    unsigned count = 0;
    for (unsigned i = 0; i < len; ++i)
        if ((i == 0 || text[i - 1] == '\n') && text[i] == '[') ++count;
    return count;
}

// The newest file's number (0 when there is none) and how many records it holds.
static unsigned NewestFile(int slot, unsigned *records) {
    char path[kHistPathCap];
    unsigned newest = 0;
    *records = 0;
    for (unsigned k = 1; k <= kMaxFiles; ++k) {
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Exists(path)) break;
        newest = k;
    }
    unsigned got = 0;
    if (newest && HistoryFile(slot, newest, path, sizeof(path)) && ReadWhole(path, &got))
        *records = CountRecords(ReadBuffer, got);
    return newest;
}

// The first file, with its header, when the slot has none.
static void CreateLog(int slot) {
    char path[kHistPathCap];
    unsigned records = 0;
    if (NewestFile(slot, &records) || !HistoryFile(slot, 1, path, sizeof(path)) || !EnsureBuffers()) return;
    Text t;
    t.Init(Line, kRecordBytes);
    Header(t, slot);
    Append(path, Line, t.n);
}

// The highest number of a record kind ("Birth" in "[...] Birth 12") in every file of the slot's log: the next
// record of that kind gets the number after it.
static unsigned NextNumber(int slot, const char *kind) {
    char path[kHistPathCap];
    unsigned highest = 0, m = Length(kind);
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got)) continue;
        for (unsigned i = 0; i < got; ++i) {
            if ((i && ReadBuffer[i - 1] != '\n') || ReadBuffer[i] != '[') continue;
            unsigned j = i;
            while (j < got && ReadBuffer[j] != ']' && ReadBuffer[j] != '\n') ++j;
            j += 2;
            if (j + m + 1 > got || !StartsWith(ReadBuffer + j, kind) || ReadBuffer[j + m] != ' ') continue;
            unsigned v = 0;
            for (j += m + 1; j < got && ReadBuffer[j] >= '0' && ReadBuffer[j] <= '9' && v < 100000000u; ++j)
                v = v * 10 + (unsigned)(ReadBuffer[j] - '0');
            if (v > highest && (j >= got || ReadBuffer[j] == '\r' || ReadBuffer[j] == '\n')) highest = v;
        }
    }
    return highest + 1;
}

// ---- the log in memory (Known, above)
static const unsigned kWindow = kReadMost - 1;    // the most of a file ReadWhole reads

static bool Stamp(const char *path, FileStamp *s) {
    WIN32_FILE_ATTRIBUTE_DATA d;
    if (!vf2_long_GetFileAttributesEx(path, GetFileExInfoStandard, &d)) return false;
    s->attributes = d.dwFileAttributes;
    s->sizeHigh = d.nFileSizeHigh;
    s->sizeLow = d.nFileSizeLow;
    s->written = d.ftLastWriteTime;
    return true;
}

// The same file as last seen: still a file, the same size, the same last-write time (an attribute alone, such as
// OneDrive's online-only flags, changes no text).
static bool SameStamp(const FileStamp &a, const FileStamp &b) {
    return ((a.attributes ^ b.attributes) & FILE_ATTRIBUTE_DIRECTORY) == 0 && a.sizeHigh == b.sizeHigh &&
           a.sizeLow == b.sizeLow &&
           a.written.dwLowDateTime == b.written.dwLowDateTime && a.written.dwHighDateTime == b.written.dwHighDateTime;
}

static void NoteKind(const char *kind, unsigned n, unsigned v) {
    for (unsigned i = 0; i < Known.kindCount; ++i) {
        KindHigh &k = Known.kinds[i];
        if (k.len != n) continue;
        unsigned c = 0;
        while (c < n && k.name[c] == kind[c]) ++c;
        if (c < n) continue;
        if (v > k.high) k.high = v;
        return;
    }
    if (n >= sizeof(Known.kinds[0].name)) return;        // longer than any kind KnownHigh is asked for
    if (Known.kindCount >= kMaxKinds) { Known.overflow = true; return; }
    KindHigh &k = Known.kinds[Known.kindCount++];
    k.len = n;
    k.high = v;
    Copy(k.name, kind, n);
}

// The headings of `text` (`start`: its first byte begins a line) into Known.kinds, each kind's number as NextNumber
// reads it ("<kind> <n>" after the "[...] ", the line ending after the number); returns how many headings there are
// (CountRecords). *open: a heading NextNumber would read differently with more text after it.
static unsigned NoteText(const char *b, unsigned got, bool start, bool *open) {
    unsigned count = 0;
    for (unsigned i = 0; i < got; ++i) {
        if ((i ? b[i - 1] != '\n' : !start) || b[i] != '[') continue;
        ++count;
        unsigned j = i;
        while (j < got && b[j] != ']' && b[j] != '\n') ++j;
        j += 2;
        if (j >= got) { *open = true; continue; }
        unsigned e = j;
        while (e < got && b[e] != '\r' && b[e] != '\n') ++e;
        if (e >= got) *open = true;
        unsigned s = e;                                  // after the line's last space: the number
        while (s > j && b[s - 1] != ' ') --s;
        if (s == j) continue;
        unsigned v = 0, d = s;
        for (; d < e && b[d] >= '0' && b[d] <= '9' && v < 100000000u; ++d) v = v * 10 + (unsigned)(b[d] - '0');
        if (d == e && v) NoteKind(b + j, s - 1 - j, v);
    }
    return count;
}

// Every file of the slot's log read once into Known. False when a file could not be read whole as it stood (the
// files are then read the old way); Known.ready only when the next record can be counted on from memory.
static bool HistoryScan(int slot) {
    char path[kHistPathCap];
    Known.ready = false;
    Known.overflow = false;
    Known.kindCount = 0;
    if (!HistoryFile(slot, 1, Known.first, sizeof(Known.first))) return false;
    unsigned newest = 0;
    for (unsigned k = 1; k <= kMaxFiles; ++k) {
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Exists(path)) break;
        newest = k;
    }
    Known.newest = newest;
    Known.records = Known.size = 0;
    Known.last = '\n';
    bool open = false;
    for (unsigned k = 1; k <= newest; ++k) {
        FileStamp before, after;
        unsigned got = 0;
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Stamp(path, &before) || !ReadWhole(path, &got) ||
            !Stamp(path, &after) || !SameStamp(before, after) || before.sizeHigh ||
            got != (before.sizeLow < kWindow ? before.sizeLow : kWindow))
            return false;
        Known.stamps[k] = before;
        bool cut = false;
        unsigned count = NoteText(ReadBuffer, got, true, &cut);
        if (k == newest) {
            Known.records = count;
            Known.size = before.sizeLow;
            if (got) Known.last = ReadBuffer[got - 1];
            open = cut && before.sizeLow < kWindow;      // past the window, nothing more is ever read
        }
    }
    Known.ready = !open;
    return true;
}

// Known is still what the slot's files hold: the same first file, every file as last seen, no newer file.
static bool HistoryFresh(int slot) {
    char path[kHistPathCap];
    if (!Known.ready || !HistoryFile(slot, 1, path, sizeof(path)) || !SameText(path, Known.first, sizeof(path)))
        return false;
    for (unsigned k = 1; k <= Known.newest; ++k) {
        FileStamp now;
        if (!HistoryFile(slot, k, path, sizeof(path)) || !Stamp(path, &now) || !SameStamp(now, Known.stamps[k]))
            return false;
    }
    return Known.newest >= kMaxFiles || !HistoryFile(slot, Known.newest + 1, path, sizeof(path)) || !Exists(path);
}

// The highest number of `kind` in Known; false when only the files can say.
static bool KnownHigh(const char *kind, unsigned *high) {
    unsigned m = Length(kind);
    *high = 0;
    if (m >= sizeof(Known.kinds[0].name)) return false;
    for (unsigned i = 0; i < Known.kindCount; ++i) {
        const KindHigh &k = Known.kinds[i];
        if (k.len != m) continue;
        unsigned c = 0;
        while (c < m && k.name[c] == kind[c]) ++c;
        if (c == m) { *high = k.high; return true; }
    }
    return !Known.overflow;
}

// The record WriteNow appended (`written`: whole) moves Known on; anything unexpected (a failed or short write, the
// file not the size it should be) forgets it.
static void HistoryTrack(int slot, unsigned file, const char *text, unsigned len, bool written) {
    char path[kHistPathCap];
    if (!Known.ready) return;
    Known.ready = false;
    FileStamp now;
    if (!written || file > kMaxFiles || (file != Known.newest && file != Known.newest + 1) ||
        !HistoryFile(slot, file, path, sizeof(path)) || !Stamp(path, &now) || now.sizeHigh)
        return;
    bool fresh = file != Known.newest;
    unsigned before = fresh ? 0 : Known.size;
    if (now.sizeLow < before || now.sizeLow - before != len) return;
    if (fresh) {
        Known.newest = file;
        Known.records = 0;
        Known.last = '\n';
    }
    if (before < kWindow) {
        unsigned seen = len < kWindow - before ? len : kWindow - before;
        bool open = false;
        Known.records += NoteText(text, seen, before == 0 || Known.last == '\n', &open);
        if (open && len < kWindow - before) return;
    }
    Known.size = now.sizeLow;
    if (len) Known.last = text[len - 1];
    Known.stamps[file] = now;
    Known.ready = true;
}

// One record, written now: the heading "[YYYY-MM-DD HH:MM:SS] <kind> <n>" (numbered per kind, as the Virtual
// Villagers logs number theirs) and its "  Label: value" lines, then a blank line; appended to the newest file, or
// to a new numbered file when the newest holds 2000 records.
static void WriteNow(int slot, const char *kind, const char *lines, bool backfilled) {
    char path[kHistPathCap];
    if (slot < 1) return;
    unsigned number, records = 0, newest, high = 0;
    if (HistoryFresh(slot) || HistoryScan(slot)) {
        number = KnownHigh(kind, &high) ? high + 1 : NextNumber(slot, kind);
        newest = Known.newest;
        records = Known.records;
    } else {
        number = NextNumber(slot, kind);
        newest = NewestFile(slot, &records);
    }
    unsigned file = !newest ? 1 : records >= HIST_HISTORY_RECORDS_PER_FILE ? newest + 1 : newest;
    if (!HistoryFile(slot, file, path, sizeof(path)) || !EnsureBuffers()) return;
    Text t;
    t.Init(Line, kRecordBytes);
    if (!Exists(path)) Header(t, slot);
    if (backfilled) {
        t.S("[backfilled, no date] ");
    } else {
        SYSTEMTIME now;
        GetLocalTime(&now);
        t.S("[").U(now.wYear).S("-").Two(now.wMonth).S("-").Two(now.wDay).S(" ").Two(now.wHour).S(":")
            .Two(now.wMinute).S(":").Two(now.wSecond).S("] ");
    }
    t.S(kind).S(" ").U(number).NL().S(lines).NL();
    bool written = AppendText(path, Line, t.n);
    if (written) ++B200History_Status.records;
    HistoryTrack(slot, file, Line, t.n, written);
}

// ---- "Appearance changed" waits for the family's next save (the owner, #13: as the Virtual Villagers patcher, whose
// Parentage Export holds the record until the village is next saved: native/shared/appearance_log.h,
// look_change_log.h). The game keeps a new look in the save only when it saves, so the log never runs ahead of the
// save. Each record is made at once (the name, age and looks as they were at the change), kept here in order with
// its save slot, and written by that slot's next save (SaveHook, before the Daily changes record), dated and numbered
// then. A save of another slot leaves it waiting for its own. Start Over and a new family drop the slot's waiting
// records with the rest of its history (WipeSlot). One still waiting when the game closes without saving is not
// written: the save never kept that look either. When this store is full (or cannot be made), a record is written at
// once (never lost).
static const char kLooksKind[] = "Appearance changed";
static const unsigned kHeldRecords = 512, kHeldBytes = 0x40000;
static struct { int slot; unsigned at; } Held[kHeldRecords];
static char *HeldText;                 // a heap buffer of kHeldBytes, made at the first record held
static unsigned HeldCount, HeldUsed;

static bool HoldUntilSave(int slot, const char *lines) {
    unsigned n = Length(lines) + 1;
    if (!HeldText) HeldText = (char *)Alloc(kHeldBytes);
    if (!HeldText || HeldCount >= kHeldRecords || n > kHeldBytes - HeldUsed) return false;
    Copy(HeldText + HeldUsed, lines, n);
    Held[HeldCount].slot = slot;
    Held[HeldCount].at = HeldUsed;
    ++HeldCount;
    HeldUsed += n;
    return true;
}

// The "Appearance changed" records waiting for `slot`'s save: written now, in order (`write`: the save keeps their
// looks now), or dropped with the slot's history (WipeSlot). Another slot's stay, in order.
static void ReleaseHeld(int slot, bool write) {
    unsigned kept = 0, used = 0;
    for (unsigned i = 0; i < HeldCount; ++i) {
        const char *lines = HeldText + Held[i].at;
        if (Held[i].slot == slot) {
            if (write) WriteNow(slot, kLooksKind, lines, false);
            continue;
        }
        unsigned n = Length(lines) + 1;
        if (used != Held[i].at) Copy(HeldText + used, lines, n);    // moves down: never over text still to read
        Held[kept].slot = Held[i].slot;
        Held[kept].at = used;
        ++kept;
        used += n;
    }
    HeldCount = kept;
    HeldUsed = used;
}

// While a Random Event's dialog is open, the records its choice makes (a child who arrives or leaves home) wait,
// and follow the event's own record, as vf1logs.dll orders them. An "Appearance changed" record waits for the next
// save instead (HoldUntilSave).
struct Pending { int slot; char kind[24]; char *lines; };    // lines: a heap buffer of kRecordBytes, made once
static Pending Waiting[8];
static unsigned WaitingCount;
static int gInEvent;
static char gEventTitle[256];          // the open Random Event's title, as the player sees it
static const char *gEventKind = "Popup Event";

static void Write(int slot, const char *kind, const char *lines, bool backfilled = false) {
    if (slot >= 1 && !backfilled && SameText(kind, kLooksKind, sizeof(kLooksKind)) &&
        HoldUntilSave(slot, lines))
        return;
    if (gInEvent && !backfilled && WaitingCount < sizeof(Waiting) / sizeof(Waiting[0])) {
        Pending &w = Waiting[WaitingCount];
        if (!w.lines) w.lines = (char *)Alloc(kRecordBytes);
        if (w.lines) {
            ++WaitingCount;
            w.slot = slot;
            Text k, l;
            k.Init(w.kind, sizeof(w.kind));
            k.S(kind);
            l.Init(w.lines, kRecordBytes);
            l.S(lines);
            return;
        }
    }
    WriteNow(slot, kind, lines, backfilled);
}

static void FlushWaiting() {
    for (unsigned i = 0; i < WaitingCount; ++i) WriteNow(Waiting[i].slot, Waiting[i].kind, Waiting[i].lines, false);
    WaitingCount = 0;
}

// ---- a pending Start Over, read from the slot's own log, so it belongs to that slot alone and outlives the game
// being closed before the next adoption: the slot's last record that ends or begins a family ("Start Over",
// "Evict Family", "Generation", "New Generation") is the Start Over. Its whole record (with its own date) is kept, to
// open the new family's log. `whole`: every file was read to its end; false when not, and then nothing is known to be
// pending (WipeSlot deletes nothing).
static char Kept[0x1000];
static unsigned KeptLength;

static bool PendingStartOver(int slot, bool &whole) {
    char path[kHistPathCap];
    bool over = false;
    whole = true;
    KeptLength = 0;
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got) || got + 1 >= ReadRoom) { whole = false; continue; }   // full: there may be more
        for (unsigned i = 0; i < got; ++i) {
            if ((i && ReadBuffer[i - 1] != '\n') || ReadBuffer[i] != '[') continue;
            unsigned j = i;
            while (j < got && ReadBuffer[j] != ']' && ReadBuffer[j] != '\n') ++j;
            j += 2;
            if (j >= got) continue;
            const char *kind = ReadBuffer + j;
            bool start = StartsWith(kind, "Start Over ");
            if (!start && !StartsWith(kind, "Evict Family ") && !StartsWith(kind, "Generation ") &&
                !StartsWith(kind, "New Generation "))
                continue;
            over = start;
            KeptLength = 0;
            if (start) {
                unsigned end = i + 1;
                while (end < got && !(ReadBuffer[end - 1] == '\n' && ReadBuffer[end] == '[')) ++end;
                if (end - i < sizeof(Kept)) {
                    Copy(Kept, ReadBuffer + i, end - i);
                    KeptLength = end - i;
                }
            }
        }
    }
    return whole && over && KeptLength;
}

// ---- remarriage: the spouse a person married before in the same generation and why they left ("died" or
// "divorced"), from this slot's own Family History (the save forgets a spouse who left or died before any child,
// and a remarriage overwrites the record's second parent). Records after the last eviction, and after the last
// record that began a generation ("Generation", "New Generation"), only: a generation's number alone does not tell
// generations apart (the tree keeps 30 records, so every generation from the 30th says 30). A Death or Divorce says
// why the earlier spouse left only when it is in the same generation, and a Death only when it is not a child's: a
// namesake (a son named after his father) is never the earlier spouse.
// The names in the log are whole (or, in a log written before whole names, short forms), in UTF-8 (a log an
// earlier build wrote holds the stored form: read per sequence, the same text). `head` (the save's stored name) is
// compared as its whole name in UTF-8. earlier gets the whole name as the log wrote it, in UTF-8 (kNameBytes room: a stored
// byte is at most three UTF-8 bytes).
static const unsigned kNameBytes = 3 * kNameBoxBytes + 1;
static char EarlierA[kNameBytes], EarlierB[kNameBytes], EarlierHead[kNameBytes], ValueRaw[kNameBytes];

static bool Value(const char *p, const char *label, char *out, unsigned cap) {   // "  <label>: <value>", in UTF-8
    if (!StartsWith(p, label)) return false;
    p += Length(label);
    unsigned k = 0;
    while (*p && *p != '\r' && *p != '\n') { if (k + 1 < kNameBytes) ValueRaw[k++] = *p; ++p; }
    ValueRaw[k] = 0;
    Text t;
    t.Init(out, cap);
    t.Utf8(ValueRaw, k);
    return true;
}

// A name field of the log: a short form an earlier build wrote is read as the whole name it stands for, as the save's
// own stored name is (Text::Whole).
static bool NameValue(const char *p, const char *label, char *out) {
    if (!Value(p, label, out, kNameBytes)) return false;
    unsigned n = Length(out);
    unsigned char stored[64];
    if (n > 3 * 24 || !EndsWithMark(out, n)) return true;
    int m = FromUtf8((const unsigned char *)out, n, stored, sizeof(stored), false);
    if (m <= 0) return true;
    EnsureWhole();
    int e = FindWhole((const char *)stored, (unsigned)m);
    if (e < 0) return true;
    Text t;
    t.Init(out, kNameBytes);
    t.Utf8(Wholes[e].whole, kNameBoxBytes);
    return true;
}

// The marriages of the generation, both sides by the names they have now: a "Renamed" record after the marriage gives
// that side its new name. A rename is a namesake child's, not theirs, when its sex is another or its age is below the
// one at the marriage; one who died or was divorced (`how`) is renamed no more.
struct Spouse { char name[kNameBytes]; char sex[16]; int age; char how[12]; };
struct Couple { Spouse side[2]; };
static const unsigned kCouples = 8;                     // the newest are kept
static Couple Couples[kCouples];
static unsigned CoupleCount;

// The one called `name` left their newest marriage that has not ended yet.
static void LeftCouple(const char *name, const char *how) {
    for (unsigned c = CoupleCount; c-- > 0;)
        for (int i = 1; i >= 0; --i) {
            Spouse &s = Couples[c].side[i];
            if (s.how[0] || !SameText(s.name, name, kNameBytes)) continue;
            Copy(s.how, how, Length(how) + 1);
            return;
        }
}

static bool EarlierSpouse(int slot, int gen, const char *stored, char *earlier, char *how) {
    char path[kHistPathCap];
    earlier[0] = how[0] = 0;
    Text h;
    h.Init(EarlierHead, kNameBytes);
    h.Whole(stored, 25);
    const char *head = EarlierHead;
    char kind[16], g[12], role[32], sex[2][16], years[2][12];
    char *a = EarlierA, *b = EarlierB;
    int who = 0;                                        // whose lines follow: 0 the first name's, 1 the second's
    CoupleCount = 0;
    kind[0] = a[0] = b[0] = g[0] = role[0] = 0;
    sex[0][0] = sex[1][0] = years[0][0] = years[1][0] = 0;
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got)) continue;
        for (const char *p = ReadBuffer;; ) {
            bool heading = *p == '[' || *p == 0;
            if (heading && kind[0]) {                  // the record before ends: what it says
                int gn = 0, age[2] = { -1, -1 };
                for (const char *q = g; *q >= '0' && *q <= '9'; ++q) gn = gn * 10 + (*q - '0');
                for (int i = 0; i < 2; ++i)
                    for (const char *q = years[i]; *q >= '0' && *q <= '9'; ++q)
                        age[i] = (age[i] < 0 ? 0 : age[i]) * 10 + (*q - '0');
                if (SameText(kind, "Marriage", 16) && gn == gen) {
                    if (CoupleCount == kCouples) {
                        for (unsigned c = 1; c < kCouples; ++c) Copy(&Couples[c - 1], &Couples[c], sizeof(Couple));
                        --CoupleCount;
                    }
                    Couple &c = Couples[CoupleCount++];
                    for (int i = 0; i < 2; ++i) {
                        Copy(c.side[i].name, i ? b : a, kNameBytes);
                        Copy(c.side[i].sex, sex[i], sizeof(sex[i]));
                        c.side[i].age = age[i];
                        c.side[i].how[0] = 0;
                    }
                } else if (SameText(kind, "Death", 16) && gn == gen && !SameText(role, "Child", 32)) {
                    LeftCouple(a, "died");
                } else if (SameText(kind, "Divorce", 16) && gn == gen) {
                    LeftCouple(b, "divorced");
                } else if (SameText(kind, "Renamed", 16) && gn == gen && a[0] && b[0]) {
                    for (unsigned c = 0; c < CoupleCount; ++c)
                        for (int i = 0; i < 2; ++i) {
                            Spouse &s = Couples[c].side[i];
                            if (s.how[0] || !SameText(s.name, a, kNameBytes) || (age[0] >= 0 && age[0] < s.age) ||
                                (s.sex[0] && sex[0][0] && !SameText(s.sex, sex[0], sizeof(s.sex))))
                                continue;
                            Copy(s.name, b, kNameBytes);
                        }
                } else if (SameText(kind, "Evict Family", 16) || SameText(kind, "Generation", 16) ||
                           SameText(kind, "New Generation", 16)) {
                    CoupleCount = 0;
                }
                kind[0] = a[0] = b[0] = g[0] = role[0] = 0;
                sex[0][0] = sex[1][0] = years[0][0] = years[1][0] = 0;
                who = 0;
            }
            if (!*p) break;
            if (*p == '[') {
                const char *q = p;
                while (*q && *q != ']') ++q;
                if (*q) q += 2;
                unsigned n = 0;
                while (*q && *q != '\r' && *q != '\n' && !(*q == ' ' && q[1] >= '0' && q[1] <= '9') && n < 15) kind[n++] = *q++;
                kind[n] = 0;
            } else if (NameValue(p, "  Family member: ", a) || NameValue(p, "  Name: ", a) ||
                       NameValue(p, "  Old name: ", a)) {
                who = 0;
            } else if (NameValue(p, "  Married: ", b) || NameValue(p, "  Divorced: ", b)) {
                who = 1;
            } else {
                NameValue(p, "  New name: ", b) || Value(p, "    Age: ", years[who], sizeof(years[who])) ||
                    Value(p, "    Sex: ", sex[who], sizeof(sex[who])) || Value(p, "  Age: ", years[0], sizeof(years[0])) ||
                    Value(p, "  Sex: ", sex[0], sizeof(sex[0])) || Value(p, "  Generation: ", g, sizeof(g)) ||
                    Value(p, "  Family role: ", role, sizeof(role));
            }
            while (*p && *p != '\n') ++p;
            if (*p) ++p;
        }
    }
    for (unsigned c = CoupleCount; c-- > 0;) {
        const Couple &m = Couples[c];
        if (!(SameText(m.side[0].name, head, kNameBytes) || SameText(m.side[1].name, head, kNameBytes))) continue;
        const Spouse &s = m.side[SameText(m.side[0].name, head, kNameBytes) ? 1 : 0];
        Copy(earlier, s.name, kNameBytes);
        Copy(how, s.how, sizeof(s.how));
        break;
    }
    return earlier[0] != 0;
}

// ---- reading the slot's own log back: every record in order, f.Begin(kind) at its heading, f.Line(line) for each
// of its lines (the line runs to its "\r\n"; Value reads one), f.End() after its last line.
template <class F> static void EachRecord(int slot, F &f) {
    char path[kHistPathCap];
    char kind[24];
    for (unsigned k = 1; k <= kMaxFiles && HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (!ReadWhole(path, &got)) continue;
        bool open = false;
        for (const char *p = ReadBuffer;; ) {
            if ((*p == '[' || *p == 0) && open) { f.End(); open = false; }
            if (!*p) break;
            if (*p == '[') {
                const char *q = p;
                while (*q && *q != ']' && *q != '\n') ++q;
                if (*q == ']') q += 2;
                unsigned n = 0;
                while (*q && *q != '\r' && *q != '\n' && !(*q == ' ' && q[1] >= '0' && q[1] <= '9') && n + 1 < sizeof(kind))
                    kind[n++] = *q++;
                kind[n] = 0;
                f.Begin(kind);
                open = true;
            } else if (open && p[0] == ' ') {
                f.Line(p);
            }
            while (*p && *p != '\n') ++p;
            if (*p) ++p;
        }
    }
}

static int Number(const char *s) {
    int v = 0;
    bool minus = *s == '-';
    if (minus) ++s;
    for (; *s >= '0' && *s <= '9' && v < 100000000; ++s) v = v * 10 + (*s - '0');
    return minus ? -v : v;
}

// The father the slot's log named at the mother's last conception in this generation (a "Conception" record whose
// Mother is her whole name): his whole name (UTF-8), sex, head and body. Known only when that record names him (not
// "(unknown)") and his head and body are the ones the game kept on her at that conception (+6AF0h / +6AECh), so a
// later conception the log never saw is never taken for it.
static char LoggedFatherName[kNameBytes];
struct ConceptionReader {
    const char *mother;
    int gen;
    bool isConception, motherMatch, inFather, known;
    int recGen, sex, head, body;
    char name[kNameBytes], value[kNameBytes];
    bool found;
    int fSex, fHead, fBody;
    void Begin(const char *kind) {
        isConception = SameText(kind, "Conception", 16);
        motherMatch = inFather = known = false;
        recGen = sex = head = body = 0;
        name[0] = 0;
    }
    void Line(const char *p) {
        if (!isConception) return;
        if (NameValue(p, "  Mother: ", value)) { motherMatch = SameText(value, mother, kNameBytes); inFather = false; }
        else if (NameValue(p, "  Father: ", name)) { inFather = true; known = !SameText(name, "(unknown)", 10); }
        else if (Value(p, "  Generation: ", value, 16)) recGen = Number(value);
        else if (StartsWith(p, "  ") && p[2] != ' ') inFather = false;
        else if (inFather && Value(p, "    Sex: ", value, 16)) sex = SameText(value, SexWord(1), 16) ? 1 : 0;
        else if (inFather && Value(p, "    Head: ", value, 16)) head = Number(value);
        else if (inFather && Value(p, "    Body: ", value, 16)) body = Number(value);
    }
    void End() {
        if (!isConception || !motherMatch || recGen != gen) return;
        found = known;                                   // her last conception decides, named or not
        if (known) { Copy(LoggedFatherName, name, kNameBytes); fSex = sex; fHead = head; fBody = body; }
    }
};

static bool LoggedFather(int slot, const Person &mother, Person &out) {
    const unsigned char *m = Villager(mother.slot);
    if (slot < 1 || !m) return false;
    static char whole[kNameBytes];
    Text w;
    w.Init(whole, kNameBytes);
    w.Whole(mother.name, 25);
    static ConceptionReader r;
    Zero(&r, sizeof(r));
    r.mother = whole;
    r.gen = Generations();
    EachRecord(slot, r);
    if (!r.found || r.fHead != I32(m, HIST_VILLAGER_FATHER_HEAD) || r.fBody != I32(m, HIST_VILLAGER_FATHER_BODY))
        return false;
    Zero(&out, sizeof(out));
    out.slot = -1;
    out.sex = r.fSex;
    out.head = r.fHead;
    out.body = r.fBody;
    return true;
}

// ================================================================ wiping a slot (Start Over, a new family)
// Deletes everything in <save folder>\Virtual Families 2 Patcher\Save <slot>\ but what the Virtual Villagers Fun
// Patcher's Start Over keeps (its native/shared/save_reset.c, wipe_walk and wipe_file), in any folder of it:
//   * a folder named Backups, never entered (Copy Player Slot's "Backups\Replaced by copy <date> ..." is there; the
//     copies Repair Saves & Logs makes first, "Backup <date> (before repair)", are in the save folder's own Backups,
//     never in a slot's folder);
//   * every picture, by its name's end: .png, .jpg, .jpeg, .bmp, .gif (VV's list, the Family Tree Maker's
//     PICTURE_TYPES): the tree pictures in Family Tree ("Virtual Families 2 Family Tree - Save <N>.png" and its
//     " - Page <k>.png"), the pictures Export as Picture saves in Data\Family Tree (its first folder) and the pasted
//     pictures the tree shows, Data\Family Tree\Pictures\Pasted <date>.png.
//   * the Last Names DLL's earlier family's record, "Data\Last Names\Virtual Families 2 Last Names - Save <N>
//     (earlier family).dat" (b200lastnames.cpp SetAside: moved aside when a new family begins, never deleted),
//     matched by that folder of the slot folder and that whole name, nothing else (EarlierLastNames); the numbered
//     "... (earlier family) <k>.dat" files and the waiting file "... (waiting to be set aside).dat" that DLL writes
//     while it cannot set a record aside (b200lastnames.cpp Waiting); and the family's own record beside them,
//     "... - Save <N>.dat", when Start Over could not set it aside, at the next family's wipe after a Start Over and
//     while the waiting file is there (LiveLastNamesKept, WipeForNewFamily).
//   * the Number Names files the Last Names DLL sets aside (b200lastnames.cpp SetAside, "Number Names"): the earlier
//     family's "Data\Number Names\Virtual Families 2 Number Names - Save <N> (earlier family).dat", the waiting file
//     "... (waiting to be set aside).dat" and the numbered "... (earlier family) <k>.dat" files (the numbers given while
//     the earlier family's Number Names file waits to be set aside), by that folder and those whole names
//     (KeptNumberNames).
//   * the files the other DLLs set aside and never delete, each by its folder of the slot folder and its whole name:
//     a looks store they could not read, "Data\<Kind>\<Kind> - Save <N>.other-<k>.dat" (AsideLooks); the statistics
//     of an earlier family or a damaged state, "Statistics\Family Statistics.previous-family-<stamp>-<k>.dat" (and
//     .txt) and "...\Family Statistics.unreadable-<stamp>-<k>.dat" (AsideStatistics); and a save's file a per-save DLL
//     could not read, "Data\<Kind>\Virtual Families 2<number>.ldw.unreadable-<k>.dat" (AsideUnreadable).
// The short layout's folder, "Patcher\Save <slot>" (../common/save_layout.h), is wiped with it (`shorter`): there the
// same files stay by their short names (KeptShort), and the kinds' files that the older layout keeps outside the slot's
// folder stay too (vf2_layout_wipe_keeps).
// Everything else goes: the logs, the statistics, every data file (the .tree file and the tree's edits, Last Names,
// Sex Changes, the looks) and the tree's page and report (.html, .txt). A link or junction is never followed or
// deleted (as VV's). A folder that still holds something kept stays (RemoveDirectory refuses it). What it did is
// counted, for the record that says so (`backups`: the slot folder's own Backups folder was there and kept;
// `deeper`: a Backups folder further down was; `earlier`: how many of the earlier families' Last Names files were
// kept; `aside`: how many set-aside files of the other DLLs were; `root`: the slot folder's path length, set by the outermost DeleteTree; `why`/`whyCount`: each Windows error a
// file could not be deleted with (GetLastError), and how many files had it, for the "Not removed" line; `refused`:
// nothing was wiped, the slot folder or a folder above it being a link, WipeFolder, or the slot's history not read
// whole, WipeSlot).
// The folder is walked by its wide "\\?\" form (the long-path form; DeleteTree's entry makes it from the slot
// folder's path): a file whose path is past MAX_PATH (260) in a deep save folder is deleted like any other, never left
// behind and called "in use".
static const unsigned kWipeReasons = 4;
static struct {
    unsigned removed, pictures, failed, backups, deeper, earlier, numbers, aside, root, refused, shorter;
    unsigned why[kWipeReasons], whyCount[kWipeReasons];
} Wiped;
enum { REFUSED_LINK = 1, REFUSED_UNREAD = 2 };      // Wiped.refused
static wchar_t WipePath[32768];                 // the longest "\\?\" path Windows takes
// What SetFileAttributes may set back on a read-only file that could not be deleted after all.
static const DWORD kSettableAttributes = FILE_ATTRIBUTE_READONLY | FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM |
    FILE_ATTRIBUTE_ARCHIVE | FILE_ATTRIBUTE_TEMPORARY | FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_NOT_CONTENT_INDEXED;

// The slot (1-5) whose own Last Names record Start Over could not set aside (SetAsideLastNames): the wipe that follows
// keeps it where it is, as it keeps the "(earlier family)" file, so the family that was started over is never lost;
// 0: none. Forgotten after that wipe; the next family's wipe sets it again (WipeForNewFamily).
static int LiveLastNamesKept;
// Why Start Over's set-aside kept the record where it is (SetAsideLastNames, LiveLastNamesKept): the Windows error
// (GetLastError) it could not be looked at or moved with; 0, set aside or nothing to set aside. Said in the Start Over
// record (SetAsideLines).
static unsigned LastNamesNotSetAside;

static bool EndsWithNameIgnoringCase(const wchar_t *name, const char *tail) {
    unsigned n = Length(name), t = Length(tail);
    return n >= t && SameNameIgnoringCase(name + n - t, tail);
}

static bool IsPicture(const wchar_t *name) {
    return EndsWithNameIgnoringCase(name, ".png") || EndsWithNameIgnoringCase(name, ".jpg")
        || EndsWithNameIgnoringCase(name, ".jpeg") || EndsWithNameIgnoringCase(name, ".bmp")
        || EndsWithNameIgnoringCase(name, ".gif");
}

// `rest` (`r` characters, what follows "... - Save <N>") is " (earlier family) <k>.dat", any case, k from 2 with no
// leading zero and at most 9 digits: the numbered file b200lastnames.cpp NumberedAside names.
static bool NumberedAside(const wchar_t *rest, unsigned r) {
    static const char numbered[] = " (earlier family) ";
    const unsigned k = sizeof(numbered) - 1;
    if (r <= k + 4 || r > k + 4 + 9 || !SameNameIgnoringCase(rest + r - 4, ".dat")) return false;
    bool same = true;
    for (unsigned i = 0; i < k && same; ++i) same = LowerW(rest[i]) == (wchar_t)(unsigned char)Lower(numbered[i]);
    unsigned digits = r - k - 4;
    for (unsigned i = 0; i < digits && same; ++i) same = rest[k + i] >= L'0' && rest[k + i] <= L'9';
    return same && rest[k] != L'0' && !(digits == 1 && rest[k] == L'1');
}

// The earlier family's Last Names record: `name` in the folder `path` (`len` characters) is
// "<slot folder>\Data\Last Names\Virtual Families 2 Last Names - Save <1-5> (earlier family).dat", any case; or a
// numbered one, "... (earlier family) <k>.dat", k from 2 with no leading zero (the waiting lines of a family that
// began while the record still waited to be set aside, b200lastnames.cpp SetAside); or "... - Save <N>.dat"
// for the slot whose record Start Over could not set aside (LiveLastNamesKept); or the Last Names DLL's waiting file,
// "... - Save <1-5> (waiting to be set aside).dat" (b200lastnames.cpp Waiting: the new family's record while the
// earlier family's beside it waits to be set aside; it outlives the wipe, as the record it waits on does).
static bool EarlierLastNames(const wchar_t *path, unsigned len, const wchar_t *name) {
    static const char folder[] = "\\Data\\Last Names";
    static const char head[] = "Virtual Families 2 Last Names - Save ", tail[] = " (earlier family).dat";
    static const char waiting[] = " (waiting to be set aside).dat";
    const unsigned f = sizeof(folder) - 1, h = sizeof(head) - 1, t = sizeof(tail) - 1, w = sizeof(waiting) - 1;
    if (len != Wiped.root + f || !SameNameIgnoringCase(path + Wiped.root, folder)) return false;
    unsigned n = Length(name);
    if (n < h + 1 || name[h] < '1' || name[h] > '5') return false;
    for (unsigned i = 0; i < h; ++i)
        if (LowerW(name[i]) != (wchar_t)(unsigned char)Lower(head[i])) return false;
    const wchar_t *rest = name + h + 1;
    unsigned r = n - h - 1;
    if (r == w && SameNameIgnoringCase(rest, waiting)) return true;
    if (r == t) return SameNameIgnoringCase(rest, tail);
    if (NumberedAside(rest, r)) return true;
    return name[h] - L'0' == LiveLastNamesKept && SameNameIgnoringCase(rest, ".dat");
}

// The Number Names files the Last Names DLL keeps while the earlier family's Number Names file waits to be set aside
// (b200lastnames.cpp SetAside, "Number Names"; docs/NUMBER_NAMES.md): `name` in the folder `path` (`len`
// characters) is "<slot folder>\Data\Number Names\Virtual Families 2 Number Names - Save <1-5> (waiting to be set
// aside).dat" (the new family's numbers), or a numbered "... (earlier family) <k>.dat", k from 2 with no leading zero
// (the waiting numbers of the family before, moved there when a new family began while the file still waited), any
// case; or the earlier family's own, "... (earlier family).dat" (set aside when a new family began, the first of
// them). Kept by every wipe, as the Last Names ones (EarlierLastNames), so no number given is ever lost (Codex on
// #777). The file DataPath(slot, "Number Names") names; nothing else of that folder is kept.
static bool KeptNumberNames(const wchar_t *path, unsigned len, const wchar_t *name) {
    static const char folder[] = "\\Data\\Number Names";
    static const char head[] = "Virtual Families 2 Number Names - Save ", waiting[] = " (waiting to be set aside).dat";
    static const char tail[] = " (earlier family).dat";
    const unsigned f = sizeof(folder) - 1, h = sizeof(head) - 1, w = sizeof(waiting) - 1, t = sizeof(tail) - 1;
    if (len != Wiped.root + f || !SameNameIgnoringCase(path + Wiped.root, folder)) return false;
    unsigned n = Length(name);
    if (n < h + 1 || name[h] < '1' || name[h] > '5') return false;
    for (unsigned i = 0; i < h; ++i)
        if (LowerW(name[i]) != (wchar_t)(unsigned char)Lower(head[i])) return false;
    const wchar_t *rest = name + h + 1;
    unsigned r = n - h - 1;
    return (r == w && SameNameIgnoringCase(rest, waiting)) || (r == t && SameNameIgnoringCase(rest, tail)) ||
           NumberedAside(rest, r);
}

// Whether the wide `s` begins with the ASCII `head`, any case (it stops at the first difference, the nul included).
static bool HeadIgnoringCase(const wchar_t *s, const char *head) {
    for (; *head; ++s, ++head)
        if (LowerW(*s) != (wchar_t)(unsigned char)Lower(*head)) return false;
    return true;
}

// The length of the decimal number `s` begins with, as the DLLs write one (no leading zero but "0" itself), at most
// `most` digits; 0 when there is none.
static unsigned NumberAt(const wchar_t *s, unsigned most) {
    unsigned n = 0;
    while (s[n] >= L'0' && s[n] <= L'9') ++n;
    return n == 0 || n > most || (n > 1 && s[0] == L'0') ? 0 : n;
}

// Whether the folder `path` (`len` characters) is the slot folder's `folder` ("\Data\<Kind>", "\Statistics").
static bool InSlotFolder(const wchar_t *path, unsigned len, const char *folder) {
    return len == Wiped.root + Length(folder) && SameNameIgnoringCase(path + Wiped.root, folder);
}

// A looks store the looks DLLs could not read and set aside (looks_common.h RenameAside: never deleted, never
// overwritten): `name` in the folder `path` (`len` characters) is "<slot folder>\Data\<Kind>\<Kind> - Save
// <1-5>.other-<1-999>.dat" for Original Looks, Gender Presentation and Head Look, any case.
static bool AsideLooks(const wchar_t *path, unsigned len, const wchar_t *name) {
    static const char *const kinds[][2] = { { "\\Data\\Original Looks", "Original Looks" },
                                            { "\\Data\\Gender Presentation", "Gender Presentation" },
                                            { "\\Data\\Head Look", "Head Look" } };
    for (unsigned k = 0; k < sizeof(kinds) / sizeof(kinds[0]); ++k) {
        if (!InSlotFolder(path, len, kinds[k][0])) continue;
        const unsigned n = Length(kinds[k][1]);
        if (!HeadIgnoringCase(name, kinds[k][1]) || !HeadIgnoringCase(name + n, " - Save ")) return false;
        const wchar_t *s = name + n + 8;
        if (*s < L'1' || *s > L'5' || !HeadIgnoringCase(s + 1, ".other-")) return false;
        s += 8;
        const unsigned m = NumberAt(s, 3);
        return m && *s != L'0' && SameNameIgnoringCase(s + m, ".dat");
    }
    return false;
}

// A statistics file the Statistics DLL set aside (family_stats.h FsMoveAside: never deleted, never overwritten):
// `name` in the folder `path` (`len` characters) is "<slot folder>\Statistics\Family Statistics.previous-family-
// <stamp>-<0-999>.dat" (or .txt), or "...\Family Statistics.unreadable-<stamp>-<0-999>.dat", any case.
static bool IsAsideStatistics(const wchar_t *name, const char *head);

static bool AsideStatistics(const wchar_t *path, unsigned len, const wchar_t *name) {
    // the slot folder's own Statistics folder, where the Statistics DLL writes (not a per-save kind of
    // "Virtual Families 2 Patcher Data"; two literals so tests/test_save_layout.py's kind scan does not read it as one)
    static const char folder[] = "\\" "Statistics";
    return InSlotFolder(path, len, folder) && IsAsideStatistics(name, "Family Statistics.");
}

static bool IsAsideStatistics(const wchar_t *name, const char *head) {
    if (!HeadIgnoringCase(name, head)) return false;
    const wchar_t *s = name + Length(head);
    const bool unreadable = HeadIgnoringCase(s, "unreadable-");
    if (unreadable) s += 11;
    else if (HeadIgnoringCase(s, "previous-family-")) s += 16;
    else if (HeadIgnoringCase(s, "previous-")) s += 9;          // beside its short name
    else return false;
    unsigned m = NumberAt(s, 20);                       // the stamp, GetTickCount64
    if (!m || s[m] != L'-') return false;
    s += m + 1;
    m = NumberAt(s, 3);
    if (!m) return false;
    return SameNameIgnoringCase(s + m, ".dat") || (!unreadable && SameNameIgnoringCase(s + m, ".txt"));
}

// A save's file a per-save DLL could not read and set aside beside itself (never deleted, never overwritten:
// b200kids, b200outfits, b200skin, b200slots, b200layers MoveAside; b200revive SetAside): `name` in the folder `path`
// (`len` characters) is "<slot folder>\Data\<Kind>\Virtual Families 2<number>.ldw.unreadable-<1-999>.dat" (the save's
// own place, save_layout.h vf2_layout_unit) for Children, Outfits, Skin Tones, Item Slots, Furniture Layers and
// Revive, any case.
static bool AsideUnreadable(const wchar_t *path, unsigned len, const wchar_t *name) {
    // the kinds' folders as the one router builds them (save_layout.h vf2_layout_kind_folder)
    static const int kinds[] = { VF2_KIND_CHILDREN, VF2_KIND_OUTFITS, VF2_KIND_SKIN_TONES, VF2_KIND_ITEM_SLOTS,
                                 VF2_KIND_FURNITURE_LAYERS, VF2_KIND_REVIVE };
    bool in = false;
    char folder[64];
    for (unsigned k = 0; k < sizeof(kinds) / sizeof(kinds[0]) && !in; ++k)
        in = vf2_layout_kind_folder(kinds[k], folder, sizeof(folder)) && InSlotFolder(path, len, folder);
    if (!in || !HeadIgnoringCase(name, "Virtual Families 2")) return false;
    const wchar_t *s = name + 18;
    unsigned m = NumberAt(s, 3);
    if (!m || !HeadIgnoringCase(s + m, ".ldw.unreadable-")) return false;
    s += m + 16;
    m = NumberAt(s, 3);
    return m && *s != L'0' && SameNameIgnoringCase(s + m, ".dat");
}

// A file directly in the short layout's slot folder ("Patcher\Save <S>") that a wipe keeps, counted as its longer name
// is: a kind's file (not counted: no wipe reaches the older layout's either), the Last Names and Number Names files
// (EarlierLastNames, KeptNumberNames) and what the other DLLs set aside (AsideLooks, AsideStatistics).
static bool KeptShort(const wchar_t *name) {
    static const char lastNames[] = "Last Names", numbers[] = "Number Names";
    static const char *const looks[] = { "Original Looks", "Gender", "Head Look" };
    char ansi[MAX_PATH];
    if (WideCharToMultiByte(CP_ACP, 0, name, -1, ansi, sizeof(ansi), 0, 0) > 0 && vf2_layout_wipe_keeps(ansi)) return true;
    for (unsigned k = 0; k < 2; ++k) {
        const char *head = k ? numbers : lastNames;
        if (!HeadIgnoringCase(name, head)) continue;
        const wchar_t *rest = name + Length(head);
        if (SameNameIgnoringCase(rest, " (earlier family).dat") || SameNameIgnoringCase(rest, " (waiting).dat")
            || NumberedAside(rest, Length(rest)) || (!k && LiveLastNamesKept && SameNameIgnoringCase(rest, ".dat"))) {
            ++(k ? Wiped.numbers : Wiped.earlier);
            return true;
        }
    }
    bool aside = IsAsideStatistics(name, "Statistics.");
    for (unsigned k = 0; k < sizeof(looks) / sizeof(looks[0]) && !aside; ++k) {
        if (!HeadIgnoringCase(name, looks[k]) || !HeadIgnoringCase(name + Length(looks[k]), ".other-")) continue;
        const wchar_t *s = name + Length(looks[k]) + 7;
        const unsigned m = NumberAt(s, 3);
        aside = m && *s != L'0' && SameNameIgnoringCase(s + m, ".dat");
    }
    if (aside) ++Wiped.aside;
    return aside;
}

// A file the wipe could not delete, with the Windows error it gave (GetLastError), for the "Not removed" line.
static void WipeFailed(unsigned code) {
    ++Wiped.failed;
    for (unsigned i = 0; i < kWipeReasons; ++i) {
        if (Wiped.whyCount[i] && Wiped.why[i] != code) continue;
        Wiped.why[i] = code;
        ++Wiped.whyCount[i];
        return;
    }
    // more kinds of error than the line names: counted in `failed` alone ("for other reasons")
}

// The walk, on the wide "\\?\" form of the folder (`path`, `len` characters, in a buffer of `cap`).
static void DeleteTree(wchar_t *path, unsigned len, unsigned cap) {
    if (len + 4 >= cap) return;
    if (!Wiped.root) Wiped.root = len;
    path[len] = L'\\'; path[len + 1] = L'*'; path[len + 2] = 0;
    WIN32_FIND_DATAW found;
    HANDLE h = FindFirstFileW(path, &found);
    path[len] = 0;
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        const wchar_t *name = found.cFileName;
        if (name[0] == '.' && (name[1] == 0 || (name[1] == '.' && name[2] == 0))) continue;
        if (found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;   // a link: never followed or deleted
        bool dir = (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
        if (dir && SameNameIgnoringCase(name, "Backups")) {
            if (len == Wiped.root) Wiped.backups = 1;   // the slot folder's own
            else Wiped.deeper = 1;
            continue;
        }
        if (!dir && IsPicture(name)) { ++Wiped.pictures; continue; }
        if (!dir && Wiped.shorter && len == Wiped.root && KeptShort(name)) continue;
        if (!dir && EarlierLastNames(path, len, name)) { ++Wiped.earlier; continue; }
        if (!dir && KeptNumberNames(path, len, name)) { ++Wiped.numbers; continue; }
        if (!dir && (AsideLooks(path, len, name) || AsideStatistics(path, len, name) ||
                     AsideUnreadable(path, len, name))) { ++Wiped.aside; continue; }
        unsigned n = Length(name);
        if (len + 1 + n + 1 >= cap) {                   // past even the long form: said, never passed over silently
            if (!dir) WipeFailed(ERROR_FILENAME_EXCED_RANGE);
            continue;
        }
        path[len] = L'\\';
        volatile wchar_t *to = path + len + 1;          // volatile: no CRT memcpy (as Copy)
        for (unsigned i = 0; i <= n; ++i) to[i] = name[i];
        if (dir) {
            DeleteTree(path, len + 1 + n, cap);
            RemoveDirectoryW(path);
        } else {
            const DWORD readOnly = found.dwFileAttributes & FILE_ATTRIBUTE_READONLY;
            if (readOnly) SetFileAttributesW(path, FILE_ATTRIBUTE_NORMAL);
            if (DeleteFileW(path)) ++Wiped.removed;
            else {
                WipeFailed(GetLastError());
                if (readOnly) SetFileAttributesW(path, found.dwFileAttributes & kSettableAttributes);   // as it was
            }
        }
        path[len] = 0;
    } while (FindNextFileW(h, &found));
    FindClose(h);
}

// The wide long-path form of the folder `path` (`len` characters) in `out` (`room` characters): "\\?\C:\..." (or
// "\\?\UNC\server\share\..."), never ending in a backslash; a path that is not a whole one (no drive or server) as
// it is. Its length; 0 when it cannot be made (does not fit or does not convert). The one shared helper's
// (../common/long_path.h vf2_long_form), which every DLL's file calls use past MAX_PATH.
static unsigned LongPath(const char *path, unsigned len, wchar_t *out, unsigned room) {
    return vf2_long_form(path, len, out, room);
}

// `s` (ASCII) added to the wide path `out` (`n` characters, `room` in all); false when it does not fit.
static bool WideAscii(wchar_t *out, unsigned room, unsigned &n, const char *s) {
    return vf2_long_ascii(out, room, &n, s) != 0;
}
// GetFileAttributesW; `error`: 0 when it answered or the path is not there (file or path not found), else the Windows
// error it could not be looked at with.
static DWORD AttributesW(const wchar_t *path, unsigned &error) {
    error = 0;
    DWORD at = GetFileAttributesW(path);
    if (at == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        if (e != ERROR_FILE_NOT_FOUND && e != ERROR_PATH_NOT_FOUND) error = e ? e : (unsigned)ERROR_GEN_FAILURE;
    }
    return at;
}

// Start Over's and a new family's wipe of the slot folder `path` (`len` characters; `cap`, its buffer): walked by
// its wide long-path form (LongPath), in WipePath.
static void DeleteTree(char *path, unsigned len, unsigned cap) {
    if (len == 0 || len + 4 >= cap) return;
    const unsigned room = sizeof(WipePath) / sizeof(WipePath[0]);
    unsigned at = LongPath(path, len, WipePath, room);
    if (at) DeleteTree(WipePath, at, room);
}

// ---- never through a link
// DeleteTree skips every link inside the folder it is given, but not that folder: when the slot folder, or a folder
// above it up to the save folder ("Virtual Families 2 Patcher"), is a link, everything in the place the link names
// would go. The wipe is then refused before anything is changed: nothing is deleted (nor set aside: SetAsideLastNamesOf
// asks the same), vf2history.log names the folder, and the record says the history was not cleared. A link is FP's
// rule (the patchers' vf2_long_paths.is_link): a reparse point whose tag has the name-surrogate bit (a directory
// junction, a symbolic link); a OneDrive placeholder is a reparse point but not a link. The save folder itself is not
// asked about: it may be kept elsewhere through a link, and the patchers' own walks (vf2_long_paths) begin at it too.
// Asked by the wipe's own long-path form (LongPath), so a folder past MAX_PATH is asked as it is.
static const DWORD kNameSurrogate = 0x20000000u;      // IsReparseTagNameSurrogate

// Whether the folder that is the first `n` characters of `path` is a link; one that cannot be asked about (its path
// does not convert, its attributes cannot be read though it is there, or a reparse point whose tag cannot be read) counts as one: it is never wiped.
static bool IsLinkFolder(const char *path, unsigned n) {
    const unsigned room = sizeof(WipePath) / sizeof(WipePath[0]);
    if (!LongPath(path, n, WipePath, room)) return true;
    DWORD a = GetFileAttributesW(WipePath);
    if (a == INVALID_FILE_ATTRIBUTES) {
        DWORD error = GetLastError();
        return error != ERROR_FILE_NOT_FOUND && error != ERROR_PATH_NOT_FOUND;   // not there: nothing to wipe through
    }
    if (!(a & FILE_ATTRIBUTE_REPARSE_POINT)) return false;
    WIN32_FIND_DATAW found;
    HANDLE h = FindFirstFileW(WipePath, &found);       // the folder's own entry: its reparse tag in dwReserved0
    if (h == INVALID_HANDLE_VALUE) return true;
    FindClose(h);
    return (found.dwReserved0 & kNameSurrogate) != 0;
}

// The first link among the folders of `path` (`len` characters), from the folder itself up to, not including, the
// save folder (its first `keep` characters): that link's length, 0 when there is none.
static unsigned LinkOnTheWay(const char *path, unsigned len, unsigned keep) {
    unsigned end = len;
    while (end > keep) {
        if (IsLinkFolder(path, end)) return end;
        while (end > keep && path[end - 1] != '\\' && path[end - 1] != '/') --end;
        if (end > keep) --end;                         // the separator
    }
    return 0;
}

// The slot folder's path (SlotRoot) in `path` (`cap`), its length in `len` and the save folder's in `keep`.
static bool SlotFolder(int slot, char *path, unsigned cap, unsigned &len, unsigned &keep) {
    Text t;
    t.Init(path, cap);
    if (!SlotRoot(slot, t)) return false;
    len = t.n;
    keep = t.n - (unsigned)(sizeof(kSaves) - 1) - 1;  // "<save folder>Virtual Families 2 Patcher\Save <1-5>"
    return true;
}

// The short layout's: "<save folder>Patcher\Save <1-5>".
static bool ShortSlotFolder(int slot, char *path, unsigned cap, unsigned &len, unsigned &keep) {
    char folder[MAX_PATH];
    Text t;
    t.Init(path, cap);
    if (slot < 1 || slot > 5 || !SaveFolder(folder, sizeof(folder))) return false;
    t.S(folder).S(VF2_LAYOUT_SHORT "\\Save ").U((unsigned)slot);
    len = t.n;
    keep = Length(folder) - 1;
    return t.n + 120 < t.cap;
}

// The folder a wipe was last refused at (WipeFolder), for the log.
static char WipeRefusedAt[kHistPathCap];

// The wipe of the folder `path` (`len` characters, the save folder its first `keep`; `cap`, its buffer): DeleteTree,
// or, when the folder or one above it is a link, nothing at all, with a line in vf2history.log naming that folder
// (and Wiped.refused for the record). False when refused.
static bool WipeRefused(const char *path, unsigned len, unsigned keep) {
    unsigned link = LinkOnTheWay(path, len, keep);
    if (!link) return false;
    unsigned n = link < sizeof(WipeRefusedAt) ? link : (unsigned)sizeof(WipeRefusedAt) - 1;
    Copy(WipeRefusedAt, path, n);
    WipeRefusedAt[n] = 0;
    Wiped.refused = REFUSED_LINK;
    Log("Family History wipe refused: this folder is a link (a junction or a symbolic link) to another place, "
        "and nothing is ever deleted through a link, so nothing was changed", WipeRefusedAt);
    return true;
}

static bool WipeFolder(char *path, unsigned len, unsigned keep, unsigned cap) {
    if (WipeRefused(path, len, keep)) return false;
    DeleteTree(path, len, cap);
    return true;
}

// Deaths already logged this session (each villager once).
struct Logged { int valid; int sex; int age; char name[28]; };
static Logged DeathLogged[HIST_HOUSEHOLD_SLOTS];

static bool WasLogged(const Person &p) {
    if (p.slot < 0) return false;
    const Logged &l = DeathLogged[p.slot];
    return l.valid && l.sex == p.sex && l.age == p.age && SameText(l.name, p.name, 25);
}

static void MarkLogged(const Person &p) {
    if (p.slot < 0) return;
    Logged &l = DeathLogged[p.slot];
    l.valid = 1;
    l.sex = p.sex;
    l.age = p.age;
    Copy(l.name, p.name, 28);
}

// ---- conception: the father kept per mother for her births this session
struct Conceived { int valid; char mother[28]; Person father; };
static Conceived Fathers[HIST_HOUSEHOLD_SLOTS];

static void ClearSession() {
    HistoryForget();                       // a load, a wipe, an install: the log's files are read again
    Zero(DeathLogged, sizeof(DeathLogged));
    Zero(Fathers, sizeof(Fathers));
}

// ---- Last Names (vf2lastnames_b200.dll): where the last name it just gave a family member came from
// (B200History_LastNameGiven), kept for that person's next record (their Birth, Arrived, Generation or Marriage):
// "Last name from: <where>". Kept per household slot with the name as it is after the last name was given, so it
// is written for that person alone; forgotten at a load (a name given before a load is not this session's).
struct GivenLast { int valid; char name[28]; char from[96]; };
static GivenLast LastGiven[HIST_HOUSEHOLD_SLOTS];

static void LastNameLine(Text &t, const char *indent, const Person &p) {
    if (p.slot < 0 || p.slot >= (int)HIST_HOUSEHOLD_SLOTS) return;
    GivenLast &g = LastGiven[p.slot];
    if (!g.valid || !SameText(g.name, p.name, 25)) return;
    t.S(indent).S("Last name from: ").S(g.from).NL();
    g.valid = 0;
}

// ================================================================ Daily changes
// The Virtual Villagers patcher's "Daily changes" record (its native/vvfp_cause_of_death/cod_daily.inc; the owner,
// 2026-12-06: "everything is important and must be logged for everything in all vv and vf games"): the slow everyday
// changes nothing else logs -- health going up and down, sickness starting and ending -- in ONE record per family
// member per game day, only for one whose health or sickness changed that day. Virtual Families 2 has no skills, so a
// record holds health and sickness only. Virtual Families 1's vf1logs.dll writes the same record.
//
// THE GAME DAY: the game's own clock, CGameTime::Seconds (the clock the bank's daily interest and the store's sales
// count days by; the save keeps it, a Time Warp moves it), over 86,400. Both come from CVillager::SetLeftHome's own
// call (the v_set_left_home pin: mov ecx, theGameTime; call CGameTime::Seconds), so no address is added; when those
// bytes are not there, no Daily changes record is written and the rest of the log works as before.
//
// WHEN: at every save of a family slot (theGameState's Save, 1..5: the autosave, the quit, a Start Over's): the first
// save of a new game day ends the day before, each family member's health at the start of their day (the save that
// began it, or when they came) against now. A save several game days after the last (time away, a Time Warp) ends one
// day: ONE record covering the whole jump, "Game days: <n>". While Time Controls' Choose Time Skip Amount is under way
// (its "Time Skip" record began it, or a step's "Time Warp" record says "Choose Time Skip Amount", and no "Time Skip"
// record has ended it), no day ends: the whole skip is one record. A family member who is gone (died and was taken
// away, left home, or another took their place) gets their record at the next save, with their values as last seen;
// one who came starts their day then ("(arrived)").
//
// SICKNESS: after each physiology pass (where the game's sickness check runs) each family member's symptoms and
// infections (CVillagerState +0x5C..+0x62, +0x80, +0x81: the fields the game's own cures clear; the state is the
// villager's +0x6AF4, health its +0x0C) are looked at, and the time each became sick or recovered is kept. A change
// the first pass after a load finds (the game catching up on the time away) is "between" the last save's time and
// then.
//
// KEPT: <save folder>\Virtual Families 2 Patcher\Save <N>\Daily Changes\Daily Changes.dat (the format below), written
// at each save BEFORE any record of that save (a temporary file, then moved over the last), so a quit and a load
// neither lose a day nor write one twice; a load starts again from it (what an unsaved session changed is not
// counted). Start Over and a new family wipe the slot's folder, and it with it. Its header also keeps whether a time
// skip is under way, written the moment that changes, so a load after a quit or a crash mid-skip ends no day early.
//
// THE DEAD: a family member whose health is 0 or less is not followed (VV's daily_day_now, cod_daily.inc 501): one
// who died is gone as last seen alive, even while the body is still in the house.
//
// NEVER TWICE: a change a feature made and logged in its own record is not the day's: a "Values changed" record's
// health (B200History_Values), a "Cheat" record (B200History_Cheat: the cheat's health and its cures), a More Events or
// Custom Events record (B200History_AddedEventEx: its effect lines). The day ends where the feature found them
// ("Health: <start> -> <before it>") and goes on from where it left them; a sickness a feature started or ended is
// the state from then on, never written as "Became sick" or "Recovered". (A game Random Event's record has no effect
// lines: what it did to health and sickness is the day's.)
static const unsigned kDailyMagic = 'V' | 'F' << 8 | 'D' << 16 | (unsigned)'2' << 24;   // "VFD2"
static const unsigned kDailyVersion = 2u;         // 1: entries without `parts` (DailyRead still takes one)
static const unsigned kDailyParts = 7;
static const unsigned kDailySeconds = 86400u;     // VV's DAILY_SECONDS (cod_daily.inc 65)
static const unsigned kDailyEvents = 8;
static const unsigned kDailyGone = 32;
static const unsigned kDailyState = HIST_VILLAGER_HEALTH - 0x0Cu;      // CVillagerState in the villager
enum { DAILY_SICK = 1, DAILY_WELL = 2, DAILY_SET_SICK = 3, DAILY_SET_WELL = 4 };
enum { DAILY_ARRIVED = 1 };

typedef int (__thiscall *SecondsFn)(void *gameTime);
static SecondsFn DailySecondsFn;  // CGameTime::Seconds, and theGameTime it is called on (0: no Daily changes)
static void *DailyGameTime;

#pragma pack(push, 4)
struct DailyEvent {
    SYSTEMTIME when;
    SYSTEMTIME since;             // wYear 0: seen when it happened; else between `since` and `when`
    unsigned what;                // DAILY_SICK .. DAILY_SET_WELL
};
struct DailyEntry {
    unsigned who;                 // the name's hash (0: nobody)
    unsigned char flags;          // DAILY_ARRIVED
    unsigned char count;          // events kept
    unsigned short spare;
    int health;                   // at the start of the day (or where the day's feature left it)
    unsigned more;                // sickness changes beyond the events kept
    SYSTEMTIME from;              // when the day began for them
    DailyEvent events[kDailyEvents];
    unsigned early;               // a feature changed the health that day: the day's part before it,
    int earlyFrom, earlyTo;       // earlyFrom -> earlyTo (and `parts`, between that feature and the later ones)
    int seenHealth, seenSick;     // as last seen
    Person seen;                  // ... and who they were then (name, age, sex, head, body)
    SYSTEMTIME goneAt;            // when the look found them gone
    unsigned partCount;           // version 2, from here: the day's parts between one feature's change and the next,
    struct { int from, to; } parts[kDailyParts];   // each from where a feature left the health to where the next found it
};
// The file: this header, then one entry per household slot (HIST_HOUSEHOLD_SLOTS).
struct DailyHeader {
    unsigned magic, version, game, count;
    unsigned day;                 // the game day the entries' days began in
    unsigned skip;                // 1: a time skip was under way (no day ends until its end record)
    SYSTEMTIME saved;             // when it was written
};
#pragma pack(pop)

static struct {
    int slot;                     // the slot these days are of (0: none)
    bool known;                   // the entries hold a day (the file, or this session's first save)
    bool firstPass;               // the next physiology pass is the first after a load
    bool skip;                    // a Choose Time Skip Amount run is under way
    unsigned day;
    SYSTEMTIME saved;             // the last save's time
    DailyEntry e[HIST_HOUSEHOLD_SLOTS];
    DailyEntry gone[kDailyGone];  // gone since the last save: their record is written at the next
    unsigned goneCount;
} Daily;
static struct {
    DailyHeader head;
    DailyEntry e[HIST_HOUSEHOLD_SLOTS];
} DailyFile;
static const unsigned kDailyEntry1 = offsetof(DailyEntry, partCount);    // a version 1 entry's size
static DailyEntry DailyEnded[HIST_HOUSEHOLD_SLOTS];
static unsigned char DailyEndedWrite[HIST_HOUSEHOLD_SLOTS];

// The game's clock, from CVillager::SetLeftHome's own bytes (the v_set_left_home pin proved them): its
// "mov ecx, theGameTime" at +3 and its "call CGameTime::Seconds" at +0Fh.
static bool DailyClockFind() {
    DailySecondsFn = 0;
    DailyGameTime = 0;
    const unsigned char *p = (const unsigned char *)SITE(V_SET_LEFT_HOME);
    if (!p || p[3] != 0xB9 || p[0x0F] != 0xE8) return false;
    unsigned target = (unsigned)(p + 0x14) + *(const unsigned *)(p + 0x10);
    void *gameTime = *(void *const *)(p + 4);
    if (!InImage(target) || !InImage((unsigned)gameTime)) return false;
    DailySecondsFn = (SecondsFn)target;
    DailyGameTime = gameTime;
    return true;
}

static void DailyForget() {
    Zero(&Daily, sizeof(Daily));
}

static unsigned DailyWho(const unsigned char *v) {   // FNV-1a of the stored name
    unsigned h = 2166136261u;
    const unsigned char *name = v + HIST_VILLAGER_NAME;
    for (unsigned i = 0; i < HIST_VILLAGER_NAME_LEN && name[i]; ++i) h = (h ^ name[i]) * 16777619u;
    return h ? h : 1u;
}

// A family member the day follows: in the house (active, not left home).
static bool DailyMember(const unsigned char *v) {
    return Active(v) && !v[HIST_VILLAGER_LEFT_HOME];
}

static int DailySick(const unsigned char *v) {
    const unsigned char *state = v + kDailyState;
    for (unsigned s = 0; s < 7; ++s) if (state[0x5C + s]) return 1;
    return state[0x80] || state[0x81] ? 1 : 0;
}

static void DailyBegin(DailyEntry &e, const unsigned char *v, unsigned char flags, const SYSTEMTIME &from) {
    Zero(&e, sizeof(e));
    e.who = DailyWho(v);
    e.flags = flags;
    e.health = I32(v, HIST_VILLAGER_HEALTH);
    e.from = from;
    e.seenHealth = e.health;
    e.seenSick = DailySick(v);
    Capture(v, e.seen);
}

static void DailyAdd(DailyEntry &e, unsigned what, const SYSTEMTIME &when, const SYSTEMTIME *since) {
    if (e.count >= kDailyEvents) { ++e.more; return; }
    DailyEvent &ev = e.events[e.count++];
    Zero(&ev, sizeof(ev));
    ev.when = when;
    if (since) ev.since = *since;
    ev.what = what;
}

// Household slot `s`'s family member is gone from it: their day waits for the next save, as last seen.
static void DailyGoneFrom(int s) {
    DailyEntry &e = Daily.e[s];
    if (e.who && Daily.goneCount < kDailyGone) {
        DailyEntry &g = Daily.gone[Daily.goneCount++];
        g = e;
        GetLocalTime(&g.goneAt);
    }
    Zero(&e, sizeof(e));
}

// The look after each physiology pass (and at a save): who is in the house, and each one's sickness.
static void DailyLook() {
    if (!Daily.known || Daily.slot != CurrentSlot()) return;
    SYSTEMTIME now;
    bool stamped = false;           // the time is asked for only when something happened
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        DailyEntry &e = Daily.e[s];
        bool member = DailyMember(v) && I32(v, HIST_VILLAGER_HEALTH) > 0;   // a body in the house is gone
        if (e.who && (!member || DailyWho(v) != e.who)) DailyGoneFrom(s);
        if (!member) continue;
        int health = I32(v, HIST_VILLAGER_HEALTH);
        if (!e.who) {
            if (health <= 0) continue;
            if (!stamped) { GetLocalTime(&now); stamped = true; }
            DailyBegin(e, v, DAILY_ARRIVED, now);    // came since the last save
            continue;
        }
        int sick = DailySick(v);
        if (sick != e.seenSick) {
            if (!stamped) { GetLocalTime(&now); stamped = true; }
            DailyAdd(e, sick ? DAILY_SICK : DAILY_WELL, now, Daily.firstPass ? &Daily.saved : 0);
            e.seenSick = sick;
        }
        e.seenHealth = health;
        Capture(v, e.seen);
    }
}

// A feature changed household slot `s`'s family member and its own record says so: `was` -> `now` health (`given`;
// else from as last seen to now) and, with `sickness`, their sickness, are not the day's.
static void DailyFeature(int s, bool sickness, bool given, int was, int now) {
    if (!Daily.known || Daily.slot != CurrentSlot() || s < 0 || s >= (int)HIST_HOUSEHOLD_SLOTS) return;
    const unsigned char *v = Villager(s);
    DailyEntry &e = Daily.e[s];
    if (!e.who || !DailyMember(v) || DailyWho(v) != e.who || I32(v, HIST_VILLAGER_HEALTH) <= 0)
        return;                                                        // the next look sees them
    int health = I32(v, HIST_VILLAGER_HEALTH);
    if (!given) { was = e.seenHealth; now = health; }
    if (was != now) {
        if (!e.early) {
            e.early = 1;
            e.earlyFrom = e.health;
            e.earlyTo = was;
            e.health = now;
        } else if (e.health == was || e.partCount < kDailyParts) {    // a later feature that day
            if (e.health != was) {
                e.parts[e.partCount].from = e.health;
                e.parts[e.partCount++].to = was;
            }
            e.health = now;
        } else {
            e.health += now - was;           // more than are kept: the change alone
        }
    }
    e.seenHealth = health;
    if (sickness) {
        int sick = DailySick(v);
        if (sick != e.seenSick) {
            SYSTEMTIME t;
            GetLocalTime(&t);
            DailyAdd(e, sick ? DAILY_SET_SICK : DAILY_SET_WELL, t, 0);
            e.seenSick = sick;
        }
    }
}

// Each family member's change since the last look as a feature's (its record's lines say it all).
static void DailyFeatureAll(bool sickness) {
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) DailyFeature(s, sickness, false, 0, 0);
}

// Anything to say about `e` (health `health` now, or as last seen).
static bool DailyChanged(const DailyEntry &e, int health) {
    if (e.more || e.partCount || e.health != health || (e.early && e.earlyFrom != e.earlyTo)) return true;
    for (unsigned k = 0; k < e.count; ++k)
        if (e.events[k].what == DAILY_SICK || e.events[k].what == DAILY_WELL) return true;   // a feature's is not
    return false;
}

static void DailyWhen(Text &t, const SYSTEMTIME &w) {
    t.U(w.wYear).S("-").Two(w.wMonth).S("-").Two(w.wDay).S(" ").Two(w.wHour).S(":").Two(w.wMinute).S(":")
        .Two(w.wSecond);
}

// The record of `e`: `p` the family member now (or as last seen, `gone`), health `health`, the day ending `to`.
static void DailyRecord(int slot, const DailyEntry &e, const Person &p, int health, bool gone, const SYSTEMTIME &to,
                        unsigned days) {
    Text t;
    if (!Begin(t)) return;
    t.S("  Name: ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    t.S("  From: ");
    DailyWhen(t, e.from);
    if (e.flags & DAILY_ARRIVED) t.S(" (arrived)");
    t.NL().S("  To: ");
    DailyWhen(t, to);
    if (gone) t.S(" (last seen)");
    t.NL();
    if (days >= 2) t.S("  Game days: ").U(days).NL();
    t.S("  Age: ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    t.S("  Head: ").I(p.head).NL();
    t.S("  Body: ").I(p.body).NL();
    if (e.early && e.earlyFrom != e.earlyTo) t.S("  Health: ").I(e.earlyFrom).S(" -> ").I(e.earlyTo).NL();
    for (unsigned k = 0; k < e.partCount; ++k)
        t.S("  Health: ").I(e.parts[k].from).S(" -> ").I(e.parts[k].to).NL();
    if (e.health != health) t.S("  Health: ").I(e.health).S(" -> ").I(health).NL();
    for (unsigned k = 0; k < e.count; ++k) {
        const DailyEvent &ev = e.events[k];
        if (ev.what != DAILY_SICK && ev.what != DAILY_WELL) continue;     // a feature's: its own record says it
        t.S(ev.what == DAILY_SICK ? "  Became sick: " : "  Recovered: ");
        if (ev.since.wYear) {
            t.S("between ");
            DailyWhen(t, ev.since);
            t.S(" and ");
        }
        DailyWhen(t, ev.when);
        t.NL();
    }
    if (e.more) t.S("  More sickness changes that day: ").U(e.more).NL();
    t.S("  Changed by: Everyday life").NL();
    Generation(t, Generations());
    Write(slot, "Daily changes", Body);
}

static bool DailyPath(int slot, char *out, unsigned cap, bool temporary) {
    Text t;
    t.Init(out, cap);
    if (!SlotRoot(slot, t)) return false;
    t.S("\\Daily Changes\\Daily Changes.dat");
    if (temporary) t.S(".tmp");
    if (t.n + 8 >= cap) return false;
    vf2_layout_file(out, cap);
    return true;
}

// The kept days, written whole beside the last (a temporary file moved over it: never half written).
static bool DailyPublish(int slot) {
    char path[kHistPathCap], temp[kHistPathCap];
    if (!DailyPath(slot, path, sizeof(path), false) || !DailyPath(slot, temp, sizeof(temp), true)) return false;
    MakeParents(path);
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    BOOL ok = WriteFile(h, &DailyFile, sizeof(DailyFile), &written, 0) && written == sizeof(DailyFile);
    CloseHandle(h);
    if (!ok || !vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING)) {
        vf2_long_DeleteFile(temp);
        return false;
    }
    return true;
}

// The file at `path` into DailyFile, a version 1 file's entries made version 2's. False when there is none, or it is not
// a whole file of ours.
static bool DailyRead(const char *path) {
    HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD got = 0;
    BOOL ok = ReadFile(h, &DailyFile, sizeof(DailyFile), &got, 0);
    char extra;
    DWORD more = 0;
    if (ok && got == sizeof(DailyFile)) ok = ReadFile(h, &extra, 1, &more, 0) && more == 0;
    CloseHandle(h);
    DailyHeader &head = DailyFile.head;
    if (!ok || got < sizeof(head) || head.magic != kDailyMagic || head.game != 2 || head.count != HIST_HOUSEHOLD_SLOTS ||
        head.skip > 1)
        return false;
    if (head.version == 1 && got == sizeof(head) + kDailyEntry1 * HIST_HOUSEHOLD_SLOTS) {
        for (unsigned s = HIST_HOUSEHOLD_SLOTS; s-- > 0;) {        // from the last: each moves up, never over one unread
            static unsigned char one[kDailyEntry1];
            Copy(one, (const unsigned char *)DailyFile.e + s * kDailyEntry1, kDailyEntry1);
            Zero(&DailyFile.e[s], sizeof(DailyEntry));
            Copy(&DailyFile.e[s], one, kDailyEntry1);
        }
        head.version = kDailyVersion;
        return true;
    }
    return head.version == kDailyVersion && got == sizeof(DailyFile);
}

// A load of `slot`: its days as its last save kept them.
static void DailyLoaded(int slot) {
    DailyForget();
    Daily.slot = slot;
    char path[kHistPathCap];
    if (!DailyPath(slot, path, sizeof(path), false)) return;
    if (!DailyRead(path)) return;                    // none, or not ours: the next save begins the days again
    const DailyHeader &head = DailyFile.head;
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        const DailyEntry &k = DailyFile.e[s];
        if (k.count > kDailyEvents || (k.flags & ~DAILY_ARRIVED) || k.early > 1 || k.partCount > kDailyParts) return;
        for (unsigned n = 0; n < k.count; ++n)
            if (k.events[n].what < DAILY_SICK || k.events[n].what > DAILY_SET_WELL) return;
    }
    Daily.known = true;
    Daily.firstPass = true;
    Daily.day = head.day;
    Daily.saved = head.saved;
    Daily.skip = head.skip != 0;                 // a time skip a quit or a crash cut off goes on
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        bool member = DailyMember(v) && I32(v, HIST_VILLAGER_HEALTH) > 0;
        if (DailyFile.e[s].who && member && DailyFile.e[s].who == DailyWho(v)) Daily.e[s] = DailyFile.e[s];
        else if (member) DailyBegin(Daily.e[s], v, 0, Daily.saved);   // the save holds them, the file not: from then
    }
}

// A save of `slot` (1..5) was written: the day's end when a new game day began, and the days kept for the next save.
// A save while a Random Event's dialog is open (the autosave) ends no day: the next save does, so no Daily changes
// record comes between the event's record and the records its choice made.
static void DailySaved(int slot) {
    if (!DailySecondsFn || gInEvent || slot != CurrentSlot()) return;
    if (Daily.slot != slot) { DailyForget(); Daily.slot = slot; }
    SYSTEMTIME now;
    GetLocalTime(&now);
    unsigned day = (unsigned)DailySecondsFn(DailyGameTime) / kDailySeconds;
    if (!Daily.known) {
        // The first save this family is seen at (a family played before this log kept days, or a new one): every
        // family member's day begins now. Nobody at home (a Start Over's save): nothing is kept yet.
        bool anyone = false;
        Zero(&DailyFile, sizeof(DailyFile));
        for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
            const unsigned char *v = Villager(s);
            if (!DailyMember(v) || I32(v, HIST_VILLAGER_HEALTH) <= 0) continue;
            DailyBegin(DailyFile.e[s], v, 0, now);
            anyone = true;
        }
        if (!anyone) return;
        DailyFile.head.magic = kDailyMagic;
        DailyFile.head.version = kDailyVersion;
        DailyFile.head.game = 2;
        DailyFile.head.count = HIST_HOUSEHOLD_SLOTS;
        DailyFile.head.day = day;
        DailyFile.head.saved = now;
        DailyFile.head.skip = Daily.skip ? 1u : 0u;
        if (!DailyPublish(slot)) return;
        Copy(Daily.e, DailyFile.e, sizeof(Daily.e));
        Daily.known = true;
        Daily.day = day;
        Daily.saved = now;
        Daily.goneCount = 0;
        return;
    }
    DailyLook();
    bool rollover = day > Daily.day && !Daily.skip;
    unsigned days = rollover ? day - Daily.day : 0;
    Zero(&DailyFile, sizeof(DailyFile));
    Zero(DailyEndedWrite, sizeof(DailyEndedWrite));
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        const DailyEntry &e = Daily.e[s];
        if (!e.who) continue;
        if (rollover) {
            const unsigned char *v = Villager(s);
            DailyEnded[s] = e;
            DailyEndedWrite[s] = DailyChanged(e, I32(v, HIST_VILLAGER_HEALTH)) ? 1 : 0;
            DailyBegin(DailyFile.e[s], v, 0, now);
        } else {
            DailyFile.e[s] = e;
        }
    }
    DailyFile.head.magic = kDailyMagic;
    DailyFile.head.version = kDailyVersion;
    DailyFile.head.game = 2;
    DailyFile.head.count = HIST_HOUSEHOLD_SLOTS;
    DailyFile.head.day = rollover ? day : Daily.day;
    DailyFile.head.saved = now;
    DailyFile.head.skip = Daily.skip ? 1u : 0u;
    if (!DailyPublish(slot)) return;                 // nothing kept: the next save ends the day
    // Kept: now the records, each of a day the file has moved past.
    Copy(Daily.e, DailyFile.e, sizeof(Daily.e));
    Daily.day = DailyFile.head.day;
    Daily.saved = now;
    Daily.firstPass = false;
    for (unsigned k = 0; k < Daily.goneCount; ++k) {
        const DailyEntry &g = Daily.gone[k];
        if (DailyChanged(g, g.seenHealth)) DailyRecord(slot, g, g.seen, g.seenHealth, true, g.goneAt, 0);
    }
    Daily.goneCount = 0;
    for (int s = 0; rollover && s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        if (!DailyEndedWrite[s]) continue;
        Person p;
        Capture(Villager(s), p);
        DailyRecord(slot, DailyEnded[s], p, I32(Villager(s), HIST_VILLAGER_HEALTH), false, now, days);
    }
}

// A time skip began (`on`) or ended in save slot `slot`: the days in memory (the slot being played) and, at once, the
// slot's Daily Changes file, so a save during the skip, or a load of the slot after a quit or a crash in it, never
// ends a day early. Only the file's header changes (the days it keeps are the last save's).
static void DailyMarkFile(int slot, bool on) {
    char path[kHistPathCap];
    if (!DailyPath(slot, path, sizeof(path), false)) return;
    if (!DailyRead(path)) return;                    // no save kept days yet: the first save writes the flag
    DailyHeader &head = DailyFile.head;
    if (head.skip == (on ? 1u : 0u)) return;
    head.skip = on ? 1u : 0u;
    DailyPublish(slot);
}

static void DailySkipSet(int slot, bool on) {
    if (slot < 1 || slot > 5) return;
    if (slot == CurrentSlot()) {
        if (Daily.slot != slot) { DailyForget(); Daily.slot = slot; }
        if (Daily.skip == on) return;               // the file has it already (each step says so again)
        Daily.skip = on;
    }
    DailyMarkFile(slot, on);
}

// `readable` false: the slot's history could not be read whole, so a Start Over in it may be missed: nothing is deleted.
static void WipeSlot(int slot, bool readable = true) {
    char path[kHistPathCap], shorter[kHistPathCap];
    unsigned len = 0, keep = 0, shortLen = 0;
    Zero(&Wiped, sizeof(Wiped));
    if (!SlotFolder(slot, path, sizeof(path), len, keep) ||
        !ShortSlotFolder(slot, shorter, sizeof(shorter), shortLen, keep))
        return;
    if (!readable) {
        Wiped.refused = REFUSED_UNREAD;
        Log("Wipe refused (nothing deleted): the slot's Family History could not be read whole");
    // never through a link: refused, nothing deleted in either
    } else if (!WipeRefused(shorter, shortLen, keep) && WipeFolder(path, len, keep, sizeof(path))) {
        Wiped.root = 0;
        Wiped.shorter = 1;
        WipeFolder(shorter, shortLen, keep, sizeof(shorter));
    }
    LiveLastNamesKept = 0;
    ClearSession();
    if (slot == Daily.slot) DailyForget();     // its Daily Changes file went with the folder
    ReleaseHeld(slot, false);                  // its waiting "Appearance changed" records went with its history
    ++B200History_Status.wipes;
}

// What the last WipeSlot removed and kept, as a record's lines (the Start Over record; a new family's first record
// when an earlier family's files were there): "  Removed: <n> files (...)"; "  Kept: " with the Backups folder when
// the slot folder has one, else "a Backups folder" when only a deeper one was kept, "<k> pictures" (every kept
// picture) when any, "the earlier family's Last Names file" when it was there, "the set-aside Number Names
// file" ("files") when any (KeptNumberNames), and "<k> set-aside file(s) of other patches" when any (AsideLooks,
// AsideStatistics, AsideUnreadable), joined with ", " and a last
// " and ", left out when nothing was kept; "  Not removed: everything (...)" when the wipe was refused (WipeFolder: the
// slot folder or a folder above it is a link; WipeSlot: a history not read whole); and
// "  Not removed: <f> files (<why>)" when any could not be deleted: <why> is the Windows error each was refused with,
// "in use by another program, Windows error 32" (one kind), or with how many had each, "2 in use by another program,
// Windows error 32; 1 access denied, Windows error 5".
static const char *WipeReason(unsigned code) {
    switch (code) {
    case ERROR_SHARING_VIOLATION: case ERROR_LOCK_VIOLATION: return "in use by another program";
    case ERROR_ACCESS_DENIED: return "access denied";
    case ERROR_FILENAME_EXCED_RANGE: return "path too long";
    case ERROR_WRITE_PROTECT: return "the drive is write-protected";
    default: return 0;
    }
}

static void WipedLines(Text &t) {
    t.S("  Removed: ").U(Wiped.removed).S(Wiped.removed == 1 ? " file" : " files")
        .S(" (the logs, the statistics, the data, and the Family Tree page and report)").NL();
    if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.numbers || Wiped.aside) {
        t.S("  Kept: ");
        if (Wiped.backups) t.S("the Backups folder");
        else if (Wiped.deeper) t.S("a Backups folder");
        if ((Wiped.backups || Wiped.deeper) && Wiped.pictures)
            t.S(Wiped.earlier || Wiped.numbers || Wiped.aside ? ", " : " and ");
        if (Wiped.pictures) t.U(Wiped.pictures).S(Wiped.pictures == 1 ? " picture" : " pictures");
        if ((Wiped.backups || Wiped.deeper || Wiped.pictures) && Wiped.earlier)
            t.S(Wiped.numbers || Wiped.aside ? ", " : " and ");
        if (Wiped.earlier) t.S(Wiped.earlier == 1 ? "the earlier family's Last Names file"
                                                  : "the earlier families' Last Names files");
        if ((Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier) && Wiped.numbers)
            t.S(Wiped.aside ? ", " : " and ");
        if (Wiped.numbers)
            t.S(Wiped.numbers == 1 ? "the set-aside Number Names file" : "the set-aside Number Names files");
        if ((Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.numbers) && Wiped.aside)
            t.S(" and ");
        if (Wiped.aside) t.U(Wiped.aside).S(Wiped.aside == 1 ? " set-aside file of another patch"
                                                             : " set-aside files of other patches");
        t.NL();
    }
    if (Wiped.refused == REFUSED_UNREAD)
        t.S("  Not removed: everything (the slot's Family History could not be read whole)").NL();
    else if (Wiped.refused) t.S("  Not removed: everything (the slot's folder, or a folder above it, is a link to another "
                           "place, a junction or a symbolic link, and nothing is ever deleted through a link)").NL();
    if (!Wiped.failed) return;
    t.S("  Not removed: ").U(Wiped.failed).S(Wiped.failed == 1 ? " file" : " files").S(" (");
    unsigned named = 0, kinds = 0;
    for (unsigned i = 0; i < kWipeReasons; ++i) if (Wiped.whyCount[i]) ++kinds;
    for (unsigned i = 0; i < kWipeReasons; ++i) {
        if (!Wiped.whyCount[i]) continue;
        if (named) t.S("; ");
        if (kinds > 1 || Wiped.whyCount[i] != Wiped.failed) t.U(Wiped.whyCount[i]).S(" ");
        const char *why = WipeReason(Wiped.why[i]);
        if (why) t.S(why).S(", ");
        t.S("Windows error ").U(Wiped.why[i]);
        named += Wiped.whyCount[i];
    }
    if (named < Wiped.failed) t.S(named ? "; " : "").U(Wiped.failed - named).S(" for other reasons");
    t.S(")").NL();
}

// The Start Over record's line when the family's Last Names record could not be set aside (SetAsideLastNames, kept
// where it is): "  Last Names: the family's record could not be set aside (<why>, Windows error <code>); it was kept
// where it is" (<why> as the "Not removed" line's, left out for an error it does not name).
static void SetAsideLines(Text &t) {
    if (!LastNamesNotSetAside) return;
    t.S("  Last Names: the family's record could not be set aside (");
    const char *why = WipeReason(LastNamesNotSetAside);
    if (why) t.S(why).S(", ");
    t.S("Windows error ").U(LastNamesNotSetAside).S("); it was kept where it is").NL();
}

// ================================================================ the events
static int gInLoad;
// A Start Over or an eviction belongs to one save slot and never reaches another slot's log (the end-to-end check,
// 2026-11-26: Start Over in Save 1, then Save 2 whose save the game could not load, then a family adopted there:
// Save 2's log opened with Save 1's Start Over, and Save 1 never got its record). A Start Over is read from the
// slot's own log (PendingStartOver); the evicted flag counts while gTreeSlot is the slot.
static int gTreeSlot;        // the slot whose family the game's Family Tree in memory is (its evicted flag too):
                             // set by a load of that slot, its Start Over, its eviction and its new family

// Skin Tones' answer for an event's conception (owner items #8 and #9; the owner: everything is logged): why its
// babies get no tones from their parents (B200Skin_EventTonesRefused: 1 the mother was already expecting when the
// event began, 2 someone else in the house is expecting too, 3 a baby already had a tone), for the Conception's
// "Babies' skin tones" line; 0 when Skin Tones is not in the game or refuses nothing.
static const char *SkinEventRefusal(int motherSlot) {
    static const char *const kWhy[3] = {
        "Their own, given when first shown, not from their parents (the mother was already expecting when the event "
        "began)",
        "Their own, given when first shown, not from their parents (someone else in the house is expecting too)",
        "Not from their parents (a baby already had a skin tone and keeps it; any other gets its own when first "
        "shown)" };
    typedef int (__cdecl *RefusedFn)(int motherSlot);
    HMODULE skin = GetModuleHandleW(L"vf2skin_b200.dll");
    RefusedFn of = skin ? (RefusedFn)GetProcAddress(skin, "B200Skin_EventTonesRefused") : 0;
    const int why = of && motherSlot >= 0 ? of(motherSlot) : 0;
    return why >= 1 && why <= 3 ? kWhy[why - 1] : 0;
}

// ---- conception (the babies expected: one, twins or triplets)
// The father: the household villager whose head and body are the ones Impregnate was given (both of its callers
// pass the father's own), the mother's spouse in the Family Tree first.
static unsigned char *FindFather(const unsigned char *mother, int head, int body) {
    unsigned char *rec = Record(Generations());
    int ms = SlotOf(mother);
    if (rec) {
        for (int k = 0; k < 2; ++k) {
            unsigned char *peep = Peep(rec, k);
            int s = I32(peep, HIST_PEEP_SLOT);
            if (!PeepValid(peep) || s == ms) continue;
            unsigned char *v = Villager(s);
            if (Active(v) && I32(v, HIST_VILLAGER_HEAD) == head && I32(v, HIST_VILLAGER_BODY) == body) return v;
        }
    }
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        unsigned char *v = Villager(s);
        if (s == ms || !Active(v) || I32(v, HIST_VILLAGER_HEALTH) <= 0) continue;
        if (I32(v, HIST_VILLAGER_HEAD) == head && I32(v, HIST_VILLAGER_BODY) == body) return v;
    }
    return 0;
}

static const char *SkinTwinsWord(const char *exportName, int slot);   // below, with the other Skin Tones lines

// A couple pregnancy made by an event (owner items #8 and #9; the effect itself is a later step), told through
// B200History_ConceptionNote just before the event's Impregnate call: how it came about (the Conception's "How" line,
// UTF-8), the other parent's household slot (-1: none told) and whether the couple's PARTNER carries (the carry roll
// gave the babies to the partner instead of the villager the event named). The game stores the carrier as the
// babies' Mother and "Joey" as their father's name; only the log names the parents. For the conception in progress
// only: ImpregnateHook forgets it after the call.
static char gConceptionHow[128];
static int gConceptionPartner = -1;
static int gPartnerCarries;
static void ForgetConceptionNote() {
    gConceptionHow[0] = 0;
    gConceptionPartner = -1;
    gPartnerCarries = 0;
}

// A villager's whole name in a record line, or "(unknown)" when the villager is not known.
static Text &WholeOr(Text &t, const Person &p, bool known) {
    return known ? t.Whole(p.name, 25) : t.S("(unknown)");
}

static void OnConception(const unsigned char *mother, const unsigned char *father) {
    int slot = CurrentSlot();
    if (!slot) return;
    Person m, f;
    Capture(mother, m);
    Capture(father, f);
    if (m.slot >= 0) {
        Conceived &c = Fathers[m.slot];
        c.valid = father != 0;
        Copy(c.mother, m.name, 28);
        c.father = f;
    }
    Text t;
    if (!Begin(t)) return;
    Member(t, "  ", "Mother", m, "Age at conception");
    if (father) Member(t, "  ", "Father", f, "Age at conception");
    else Field(t, "  ", "Father", "(unknown)");
    t.S("  Babies ").S(Word(HIST_STR_NURSING)).S(": ").I(I32(mother, HIST_VILLAGER_CARRIED)).NL();
    if (const char *why = SkinEventRefusal(m.slot)) t.S("  Babies' skin tones: ").S(why).NL();
    // twins or triplets: Skin Tones' outcome for their tones, rolled for this conception
    if (I32(mother, HIST_VILLAGER_CARRIED) > 1)
        if (const char *how = SkinTwinsWord("B200Skin_ConceptionTwins", m.slot))
            t.S("  Twins and triplets skin tone: ").S(how).NL();
    if (gConceptionHow[0]) t.S("  How: ").Utf8(gConceptionHow, sizeof(gConceptionHow)).NL();
    Generation(t, Generations());
    // Who carries (the Virtual Villagers patcher's notes, word for word): the carrier is always the record's Mother
    // (the villager the game made pregnant, whatever their sex) and the partner its Father, so a man who carries, and
    // a couple's pregnancy in which the partner carries, each get a note naming both.
    const bool male = m.sex != 1;
    if (gPartnerCarries) {
        t.S("  Note: The partner carries (").Whole(m.name, 25).S(" carries the babies instead of ");
        WholeOr(t, f, father != 0).S("; ").Whole(m.name, 25).S(" is named as the Mother)").NL();
    } else if (male) {
        t.S("  Note: Carried by ").Whole(m.name, 25).S(", who is male (named as the Mother; ");
        WholeOr(t, f, father != 0).S(" is named as the Father)").NL();
    }
    if (gPartnerCarries && male) t.S("  Note: ").Whole(m.name, 25).S(", who carries, is male").NL();
    Write(slot, "Conception", Body);
}

// ---- births: what the physiology pass delivered (single, twins, triplets)
struct PassState {
    int reserved[3];
    int pregnant[HIST_HOUSEHOLD_SLOTS];
    unsigned char present[HIST_HOUSEHOLD_SLOTS];
};
static PassState Before;

static void SnapshotPass(PassState &s) {
    const unsigned char *gs = GameState();
    for (int k = 0; k < 3; ++k) s.reserved[k] = gs ? I32(gs, HIST_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k) : -1;
    for (int i = 0; i < (int)HIST_HOUSEHOLD_SLOTS; ++i) {
        const unsigned char *v = Villager(i);
        s.pregnant[i] = I32(v, HIST_VILLAGER_PREGNANT);
        s.present[i] = v[HIST_VILLAGER_ACTIVE];
    }
}

// The father: the one this session saw at the conception, else the one the slot's own log named at her last
// conception (LoggedFather: after the game was closed and loaded again), else the current generation's other parent
// whose head and body are the ones the game kept at conception (Impregnate stores the head and body it is given, the
// father's, at +6AF0h / +6AECh; the name it is given is the constant "Joey"). FATHER_NONE when none is known;
// FATHER_LOGGED: his whole name is LoggedFatherName.
enum { FATHER_NONE = 0, FATHER_KNOWN = 1, FATHER_LOGGED = 2 };
static int Father(const Person &mother, Person &out) {
    Zero(&out, sizeof(out));
    if (mother.slot >= 0 && Fathers[mother.slot].valid && SameText(Fathers[mother.slot].mother, mother.name, 28)) {
        out = Fathers[mother.slot].father;
        return FATHER_KNOWN;
    }
    if (LoggedFather(CurrentSlot(), mother, out)) return FATHER_LOGGED;
    unsigned char *rec = Record(Generations());
    const unsigned char *m = Villager(mother.slot);
    if (!rec || !m) return FATHER_NONE;
    for (int k = 0; k < 2; ++k) {
        unsigned char *peep = Peep(rec, k);
        unsigned char *other = Peep(rec, 1 - k);
        if (!PeepValid(peep) || !SameText((const char *)peep, mother.name, 25) || !PeepValid(other)) continue;
        if (I32(other, HIST_PEEP_HEAD) != I32(m, HIST_VILLAGER_FATHER_HEAD) ||
            I32(other, HIST_PEEP_BODY) != I32(m, HIST_VILLAGER_FATHER_BODY)) return FATHER_NONE;
        Copy(out.name, other, 25);
        out.sex = I32(other, HIST_PEEP_GENDER);
        out.head = I32(other, HIST_PEEP_HEAD);
        out.body = I32(other, HIST_PEEP_BODY);
        return FATHER_KNOWN;
    }
    return FATHER_NONE;
}

// Skin Tones (vf2skin_b200.dll, when it is loaded): a household member's tone as the logs write it ("Copper",
// "Default/Base Game"), or 0 when Skin Tones is not in the game or holds no tone for them.
typedef int (__cdecl *SkinToneOfFn)(int slot);
typedef const char *(__cdecl *SkinToneNameFn)(int tone);
static const char *SkinToneName(int tone) {
    HMODULE skin = GetModuleHandleW(L"vf2skin_b200.dll");
    SkinToneNameFn name = skin ? (SkinToneNameFn)GetProcAddress(skin, "B200Skin_ToneName") : 0;
    return name ? name(tone) : 0;
}
static const char *SkinToneOfSlot(int slot) {
    HMODULE skin = GetModuleHandleW(L"vf2skin_b200.dll");
    SkinToneOfFn of = skin ? (SkinToneOfFn)GetProcAddress(skin, "B200Skin_ToneOf") : 0;
    const int kept = of ? of(slot) : -1;
    return kept > 0 && (kept & 0xFF) ? SkinToneName(kept & 0xFF) : 0;
}

// Skin Tones' Twins and triplets outcome (the owner, 2026-12-08; the Virtual Villagers patcher's "Twins and triplets
// skin tone" line): the word for the code its export gives (1 Same tone, 2 Each inherits from the parents, 3 Each
// random), or 0 when Skin Tones is not in the game or gives none.
static const char *SkinTwinsWord(const char *exportName, int slot) {
    static const char *const kWords[3] = { "Same tone", "Each inherits from the parents", "Each random" };
    typedef int (__cdecl *TwinsFn)(int slot);
    HMODULE skin = GetModuleHandleW(L"vf2skin_b200.dll");
    TwinsFn of = skin ? (TwinsFn)GetProcAddress(skin, exportName) : 0;
    const int outcome = of ? of(slot) : 0;
    return outcome >= 1 && outcome <= 3 ? kWords[outcome - 1] : 0;
}

// A family member's "Skin tone: <tone>" line (as a Birth's), when Skin Tones holds a tone for them.
static void ToneLine(Text &t, const char *indent, const Person &p) {
    if (p.slot < 0) return;
    if (const char *tone = SkinToneOfSlot(p.slot)) t.S(indent).S("Skin tone: ").S(tone).NL();
}

// The other parent's name as Father() found it: the whole name the log named (FATHER_LOGGED), else theirs.
static Text &PartnerName(Text &t, int known, const Person &f) {
    return known == FATHER_LOGGED ? t.Utf8(LoggedFatherName, kNameBytes) : t.Whole(f.name, 25);
}

// "Identical to Ann; fraternal to Bob": a baby of a birth with Fraternal Twins/Triplets, for its Birth record; nothing
// when every baby of the birth is alike, as the game's own twins are (the record is then as it always was).
static bool Alike(int a, int b) {                        // InitTwin copies the likes at +1BC34h
    return BabiesAlike(Villager(a), Villager(b), HIST_VILLAGER_GENDER, HIST_VILLAGER_HEAD, HIST_VILLAGER_BODY, 0x1BC34);
}
static void AlikeLine(Text &t, const int *born, int n, int i) {
    bool mixed = false;
    for (int j = 1; j < n; ++j) mixed = mixed || !Alike(born[0], born[j]);
    if (!mixed) return;
    t.S("  Birth type: ");
    bool any = false;
    for (int pass = 0; pass < 2; ++pass) {
        bool begun = false;
        for (int j = 0; j < n; ++j) {
            if (j == i || Alike(born[i], born[j]) != (pass == 0)) continue;
            Person o;
            Capture(Villager(born[j]), o);
            if (begun) t.S(" and ");
            else t.S(pass == 0 ? "Identical to " : any ? "; fraternal to " : "Fraternal to ");
            t.Whole(o.name, 25);
            begun = any = true;
        }
    }
    t.NL();
}

static void OnBirths(int mother) {
    int slot = CurrentSlot();
    const unsigned char *gs = GameState();
    if (!slot || !gs) return;
    int born[3], n = 0;
    for (int k = 0; k < 3; ++k) {
        int b = Before.reserved[k];
        if (b < 0 || b >= (int)HIST_HOUSEHOLD_SLOTS || b == mother) continue;
        if (I32(gs, HIST_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k) != -1) continue;
        if (Before.present[b] || !Active(Villager(b))) continue;
        born[n++] = b;
    }
    if (!n) return;
    Person m, f;
    Capture(Villager(mother), m);
    int known = Father(m, f);
    if (m.slot >= 0) Fathers[m.slot].valid = 0;
    // Parents by their sex, in the log only (the Virtual Villagers patcher's parents_follow_sex): a man who carried a
    // woman's baby is the child's Father and she its Mother, each with their own head and body, and the record says
    // who carried (its CARRIED_BY_FATHER_FORMAT, which a reader pairing the carrier's Conception with this Birth looks
    // for). Two of one sex, or a partner not known, keep the carrier as the Mother, as the game recorded it. The save
    // is not changed: the game keeps the carrier as the baby's Mother.
    const bool bySex = known != FATHER_NONE && m.sex != 1 && f.sex == 1;
    for (int i = 0; i < n; ++i) {
        Person c;
        Capture(Villager(born[i]), c);
        Text t;
        if (!Begin(t)) return;
        t.S("  Child: ").Whole(c.name, 25).NL();
        t.S("    Sex: ").S(SexWord(c.sex)).NL().S("    Head: ").I(c.head).NL().S("    Body: ").I(c.body).NL();
        // the baby's skin tone, rolled at the conception (Skin Tones; the Virtual Villagers patcher's "Skin tone")
        if (const char *tone = SkinToneOfSlot(born[i])) t.S("    Skin tone: ").S(tone).NL();
        if (n > 1)
            if (const char *how = SkinTwinsWord("B200Skin_TwinsOutcome", born[i]))
                t.S("    Twins and triplets skin tone: ").S(how).NL();
        LastNameLine(t, "    ", c);
        if (bySex) {
            PartnerName(t.S("  Mother: "), known, f).NL().S("    Head: ").I(f.head).NL().S("    Body: ").I(f.body).NL();
            t.S("  Father: ").Whole(m.name, 25).NL().S("    Head: ").I(m.head).NL().S("    Body: ").I(m.body).NL();
        } else {
            t.S("  Mother: ").Whole(m.name, 25).NL().S("    Head: ").I(m.head).NL().S("    Body: ").I(m.body).NL();
            if (known) PartnerName(t.S("  Father: "), known, f).NL();
            if (known) t.S("    Head: ").I(f.head).NL().S("    Body: ").I(f.body).NL();
            else Field(t, "  ", "Father", "(unknown)");
        }
        Field(t, "  ", "Born as", n == 1 ? "Single birth" : n == 2 ? "Twin" : "Triplet");
        if (n > 1) AlikeLine(t, born, n, i);
        Generation(t, Generations());
        if (bySex) {
            t.S("  Note: Carried by ").Whole(m.name, 25).S(", who is male (named as the Father; ");
            PartnerName(t, known, f).S(" is named as the Mother)").NL();
        }
        Write(slot, "Birth", Body);
    }
}

// ---- deaths (both callers deactivate the villager right after reporting it, so each death is reported once)
// Babies lost with their mother (the Virtual Villagers patcher's cod_lost.inc lost_line): a mother who dies while
// expecting keeps her pregnancy field (+6B18h) set, since its only write of 0 is the delivery inside the physiology
// pass, which runs for the living only; so her babies are never born, and her Death record says so. How many she
// carried (+6B1Ch: 1, 2 or 3; any other value is one baby), or 0 when she was not expecting.
static int LostBabies(const unsigned char *v) {
    if (!v || !I32(v, HIST_VILLAGER_PREGNANT)) return 0;
    const int carried = I32(v, HIST_VILLAGER_CARRIED);
    return carried == 2 || carried == 3 ? carried : 1;
}

static void ReportDeath(TreeVillagerFn next, void *tree, void *villager) {
    const unsigned char *v = (const unsigned char *)villager;
    Person p;
    Capture(v, p);
    bool dead = v && I32(v, HIST_VILLAGER_HEALTH) <= 0;
    int cause = v ? I32(v, HIST_VILLAGER_CAUSE) : -1;
    const int lost = LostBabies(v);                    // read before the game's own ReportDeath runs
    int role = TreeRole(p);
    int gen = Generations();
    char widowed[28];
    widowed[0] = 0;
    if (dead && (role == 0 || role == 1)) {            // the other parent, alive, is left with no spouse
        unsigned char *rec = Record(gen);
        unsigned char *other = rec ? Peep(rec, 1 - role) : 0;
        if (PeepValid(other) && I32(other, HIST_PEEP_SLOT) != -1) {
            Copy(widowed, other, 25);
            widowed[25] = 0;
        }
    }
    // The babies' father, as their Birth record would name him, while the tree still holds him (the game's own
    // ReportDeath may take the dead parent's place).
    Person father;
    Zero(&father, sizeof(father));
    const int fatherKnown = dead && lost && !gInLoad ? Father(p, father) : FATHER_NONE;
    next(tree, villager);
    int slot = CurrentSlot();
    if (!dead || p.slot < 0 || !slot || gInLoad || WasLogged(p)) return;
    MarkLogged(p);
    Text t;
    if (!Begin(t)) return;
    t.S("  Name: ").Whole(p.name, 25).NL();
    t.S("  Age at death: ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    Field(t, "  ", "Cause of death", CauseWord(cause));
    if (lost)
        t.S("  ").S(Word(HIST_STR_NURSING)).S(": yes, ").I(lost).S(lost == 1 ? " baby" : " babies")
            .S(" (never born: lost with their mother)").NL();
    t.S("  Head: ").I(p.head).NL().S("  Body: ").I(p.body).NL();
    Field(t, "  ", "Family role", RoleText(role));
    Generation(t, gen);
    if (widowed[0]) t.S("  Current spouse of ").Whole(widowed, 25).S(": (none)").NL();
    Write(slot, "Death", Body);
    if (!lost) return;
    // ... and a "Lost before birth" record after it (the Virtual Villagers patcher's cod_lost.inc lost_record): the
    // mother, the father, the babies and what happened. The babies get no record of their own.
    Fathers[p.slot].valid = 0;
    if (!Begin(t)) return;
    t.S("  Mother: ").Whole(p.name, 25).NL().S("    Head: ").I(p.head).NL().S("    Body: ").I(p.body).NL();
    if (fatherKnown == FATHER_LOGGED) t.S("  Father: ").Utf8(LoggedFatherName, kNameBytes).NL();
    else if (fatherKnown) t.S("  Father: ").Whole(father.name, 25).NL();
    if (fatherKnown) t.S("    Head: ").I(father.head).NL().S("    Body: ").I(father.body).NL();
    else Field(t, "  ", "Father", "(unknown)");
    t.S("  Babies ").S(Word(HIST_STR_NURSING)).S(": ").I(lost).NL();
    Field(t, "  ", "What happened", "the mother died while nursing; never born");
    Generation(t, gen);
    Write(slot, "Lost before birth", Body);
}

// ---- marriage and remarriage (UpdateParents: the one it writes into the record's second parent married in;
// either sex, the patcher's same-sex marriage included)
static void OnMarriage(const Person &head, const Person &spouse, int gen) {
    int slot = CurrentSlot();
    if (!slot) return;
    static char earlier[kNameBytes];
    char how[12];
    bool again = EarlierSpouse(slot, gen, head.name, earlier, how);
    Text t;
    if (!Begin(t)) return;
    Member(t, "  ", "Family member", head, "Age");
    ToneLine(t, "    ", head);
    Member(t, "  ", "Married", spouse, "Age");
    ToneLine(t, "    ", spouse);
    LastNameLine(t, "    ", spouse);
    if (again) {
        t.S("  Remarried: yes").NL().S("  Earlier spouse: ").Utf8(earlier, kNameBytes);
        if (how[0]) t.S(" (").S(how).S(")");
        t.NL();
    }
    t.S("  Current spouse of ").Whole(head.name, 25).S(": ").Whole(spouse.name, 25).NL();
    Generation(t, gen);
    Write(slot, "Marriage", Body);
}

// ---- divorce (the patcher's Divorce Spouse): before the spouse leaves, the record still holds the generation's
// other parent. Divorce Spouse takes parent 2 whenever that villager lives, so a widowed parent 2 (parent 1 died
// with children: the game keeps parent 1 with slot -1) can be divorced too; then nobody living is left behind.
static void OnDivorce(const unsigned char *spouseVillager) {
    int slot = CurrentSlot();
    if (!slot) return;
    Person p;
    Capture(spouseVillager, p);
    unsigned char *rec = Record(Generations());
    unsigned char *head = rec ? Peep(rec, 0) : 0;
    bool known = PeepValid(head);
    const unsigned char *hv = known ? Villager(I32(head, HIST_PEEP_SLOT)) : 0;
    bool living = Active(hv) && I32(hv, HIST_VILLAGER_HEALTH) > 0 &&
                  SameText((const char *)head, (const char *)(hv + HIST_VILLAGER_NAME), 25);
    Text t;
    if (!Begin(t)) return;
    if (living) PeepLines(t, "Family member", head); else Field(t, "  ", "Family member", known ? "(none)" : "(unknown)");
    Member(t, "  ", "Divorced", p, "Age");
    Field(t, "  ", "How", "Divorce Spouse");
    if (living) t.S("  Current spouse of ").Whole((const char *)head, 25).S(": (none)").NL();
    Generation(t, Generations());
    Write(slot, "Divorce", Body);
}

// ---- a family member who joined the family from outside (VV's "Arrived")
// `a`, `b`: the child's parents in the house (Story / Cheat Upgrades' Spawn child in house, B200History_Arrived), each
// a "Mother" or "Father" line by their own sex as Virtual Families 1's record writes them; 0 for none (an adopted child).
static void OnArrived(const unsigned char *v, const char *how, const Person *a = 0, const Person *b = 0) {
    int slot = CurrentSlot();
    if (!slot || !v) return;
    Person c;
    Capture(v, c);
    Text t;
    if (!Begin(t)) return;
    Self(t, c, "Age at arrival");
    ToneLine(t, "  ", c);
    LastNameLine(t, "  ", c);
    Field(t, "  ", "How", how);
    if (a && a->slot >= 0) {
        t.S("  Parents:").NL();
        const Person *both[2] = { a, b };
        for (int k = 0; k < 2; ++k) {
            const Person *q = both[k];
            if (!q || q->slot < 0 || (k == 1 && q->slot == a->slot)) continue;   // one parent stands for both
            t.S("    ").S(q->sex == 1 ? "Mother" : "Father").S(": ").Whole(q->name, HIST_VILLAGER_NAME_LEN).NL();
            t.S("      Head: ").I(q->head).NL().S("      Body: ").I(q->body).NL();
        }
    }
    Field(t, "  ", "Family role", RoleText(TreeRole(c)));
    Generation(t, Generations());
    Write(slot, "Arrived", Body);
}

// The wipe for a brand-new family in the slot (WipeSlot): true when it follows a Start Over (PendingStartOver, read
// from the slot's own log, so it outlives the game being closed in between; Kept then holds the Start Over record).
// After a Start Over the slot's own Last Names record is kept as it is (LiveLastNamesKept), as Start Over's wipe kept
// it: one still there is the family that was started over when Start Over could not set it aside (and the Last Names
// DLL's own set-aside at the founder's StartFamilyTree call failed the same way, or the DLL is off), so it is never
// lost; else it is the new family's own, begun at that call. Kept too while the Last Names DLL's waiting file is there
// (LastNamesWaiting): that DLL could not move the record at this founder's StartFamilyTree call either (a new game in
// a used slot), so it is the earlier family's, and the new family's lines are in the waiting file. Looked for by the
// wipe's own long-path form (LongPath), so a waiting file past MAX_PATH in a deep save folder is found as any other;
// when it cannot be looked at (any error but "not there") or its path does not fit, the record is kept all the same.
// In either place it can be (the short one: "Patcher\Save <N>\Last Names (waiting).dat").
static bool LastNamesWaiting(int slot) {
    for (int shorter = 0; shorter < 2; ++shorter) {
        char root[kHistPathCap];
        wchar_t path[MAX_PATH + 256];
        const unsigned room = sizeof(path) / sizeof(path[0]);
        unsigned len = 0, keep = 0, error = 0;
        if (!(shorter ? ShortSlotFolder : SlotFolder)(slot, root, sizeof(root), len, keep)) return false;
        unsigned n = LongPath(root, len, path, room);
        char number[2] = { shorter ? (char)0 : (char)('0' + slot), 0 };
        if (!n || !WideAscii(path, room, n, shorter ? "\\Last Names" :
                             "\\Data\\Last Names\\Virtual Families 2 Last Names - Save ") ||
            !WideAscii(path, room, n, number) ||
            !WideAscii(path, room, n, shorter ? " (waiting).dat" : " (waiting to be set aside).dat"))
            return true;                                                // cannot be looked for: kept all the same
        DWORD at = AttributesW(path, error);
        if (error != 0 || at != INVALID_FILE_ATTRIBUTES) return true;
    }
    return false;
}
static bool WipeForNewFamily(int slot) {
    bool whole;
    bool over = PendingStartOver(slot, whole);
    if (over || LastNamesWaiting(slot)) LiveLastNamesKept = slot;
    WipeSlot(slot, whole);
    return over;
}

// ---- a generation begins: a new family, Next Generation (the heir chosen)
static void OnGeneration(const unsigned char *v, bool newFamily, bool afterEviction) {
    int slot = CurrentSlot();
    if (!slot || !v) return;
    Person p;
    Capture(v, p);
    const char *how;
    bool cleared = false;
    // The evicted flag is this slot's only when the tree in memory is this slot's family (a load that failed leaves
    // the slot before's tree there); before any of those this session (0) the flag is trusted, as it always was.
    if (newFamily && afterEviction && (gTreeSlot == slot || gTreeSlot == 0)) {
        how = "Founder (after the eviction)";
    } else if (newFamily) {
        // A brand-new family in this slot (a new game, or after Start Over): the folder is the new family's.
        // After Start Over its own record (written then, with its date) opens the new log.
        bool over = WipeForNewFamily(slot);
        // an earlier family's files (not after Start Over, whose own record already says what went): said
        cleared = !over && (Wiped.removed || Wiped.failed || Wiped.refused);
        char path[kHistPathCap];
        bool gone = HistoryFile(slot, 1, path, sizeof(path)) && !Exists(path);   // else the record is still in it
        CreateLog(slot);
        if (over && gone && Append(path, Kept, KeptLength))
            ++B200History_Status.records;
        how = "Founder (adopted and started the family)";
    } else {
        how = "Heir (inherited the house)";
    }
    if (newFamily) gTreeSlot = slot;
    Text t;
    if (!Begin(t)) return;
    Self(t, p, "Age");
    ToneLine(t, "  ", p);
    LastNameLine(t, "  ", p);
    Field(t, "  ", "How", how);
    if (cleared) WipedLines(t);
    Generation(t, Generations());
    Write(slot, newFamily ? "Generation" : Word(HIST_STR_NEW_GENERATION), Body);
}

// ---- leaving home: college (the game's own picture caption, "{name} is going to college!"), The Talent Scout,
// Boarding School
enum { LEFT_COLLEGE = 0, LEFT_BOARDING_SCHOOL = 1, LEFT_TALENT_SCOUT = 2 };

static void OnLeftHome(const unsigned char *v, int why) {
    int slot = CurrentSlot();
    if (!slot || !v) return;
    Person p;
    Capture(v, p);
    Text t;
    if (!Begin(t)) return;
    Self(t, p, "Age");
    t.S("  What happened: ");
    if (why == LEFT_COLLEGE) {
        for (const char *s = Word(HIST_STR_COLLEGE_TITLE); *s;) {
            if (StartsWith(s, "{name}")) { t.Whole(p.name, 25); s += 6; }
            else { char c[2] = { *s++, 0 }; t.S(c); }
        }
    } else if (why == LEFT_TALENT_SCOUT) {
        t.S("Left home with ").Utf8(gInEvent ? gEventTitle : Word(HIST_STR_TALENT_SCOUT), 200).S(" (").S(gEventKind).S(")");
    } else {
        t.S("Sent to Boarding School");
    }
    t.NL();
    Generation(t, Generations());
    Write(slot, "Left Home", Body);
}

// ---- a rename in the Details box (the game calls ChangeName whenever the box closes or the selection changes;
// a record only when the name really changes)
static void OnRename(const Person &p, const char *name) {
    int slot = CurrentSlot();
    if (!slot || p.slot < 0) return;
    Text t;
    if (!Begin(t)) return;
    t.S("  Old name: ").Whole(p.name, 25).NL();
    t.S("  New name: ").Whole(name, 24).NL();
    t.S("  Age: ").U(Years(p.age)).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    t.S("  Head: ").I(p.head).NL();
    t.S("  Body: ").I(p.body).NL();
    Generation(t, Generations());
    Write(slot, "Renamed", Body);
}

// ---- a Random Event: an Email Event when the event is an e-mail (its vtable +14h, which FireEvent's own scan and
// the dialog's draw ask), else a Popup Event; the title as the dialog draws it (+54h); the choice (+830h, 0 A, 1 B)
// on an event with choices (vtable +10h), as CIslandEventDialog::HandleMessage keeps it. More Events' events (up to
// four choices: A, B, C, D) come through B200History_AddedEvent.
static void EventRecord(int slot, const char *kind, const char *title, int choice) {
    Text t;
    if (!Begin(t)) return;
    t.S("  ").S(kind).S(": ").Utf8(title, 200).NL();
    if (choice >= 0 && choice < 4) {
        char letter[2] = { (char)('A' + choice), 0 };
        t.S("  Choice: ").S(letter).NL();
    }
    Generation(t, Generations());
    Write(slot, "Random Event", Body);
}

// ---- Evict Family: the household is sent away and the Family Tree starts again
static void OnEvict() {
    int slot = CurrentSlot();
    if (!slot) return;
    Text t;
    if (!Begin(t)) return;
    t.S("  Family members:");
    bool any = false;
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        unsigned char *v = Villager(s);
        if (!Active(v) || I32(v, HIST_VILLAGER_HEALTH) <= 0) continue;
        t.S(any ? ", " : " ").Whole((const char *)(v + HIST_VILLAGER_NAME), HIST_VILLAGER_NAME_LEN);
        any = true;
    }
    if (!any) t.S(" (none)");
    t.NL();
    Generation(t, Generations());
    ReleaseHeld(slot, true);              // "Appearance changed" records waiting for a save: this family's, so before it
    Write(slot, "Evict Family", Body);
    gTreeSlot = slot;
}

// ================================================================ an existing family's first log
// What the save's Family Tree holds, once, when the slot's log has no records yet: one record per generation, its
// parents, its children (a slot of -1: "Died: yes") and the newest generation's current spouse. Nothing the tree
// does not hold (no dates, ages, causes, twins or earlier spouses).
static void BackfillPeep(Text &t, const char *label, const unsigned char *peep) {
    PeepLines(t, label, peep);
    if (I32(peep, HIST_PEEP_SLOT) == -1) t.S("    Died: yes").NL();
}

static void Backfill(int slot) {
    int gens = Generations();
    for (int g = 1; g <= gens; ++g) {
        unsigned char *rec = Record(g);
        if (!rec) continue;
        unsigned char *p1 = Peep(rec, 0), *p2 = Peep(rec, 1);
        bool v1 = PeepValid(p1), v2 = PeepValid(p2);
        Text t;
        if (!Begin(t)) return;
        if (v1) BackfillPeep(t, "Parent", p1);
        if (v2) BackfillPeep(t, "Parent (married in)", p2);
        int n = RecordChildren(rec);
        for (int c = 0; c < n; ++c)
            if (PeepValid(Peep(rec, 2 + c))) BackfillPeep(t, "Child", Peep(rec, 2 + c));
        if (g == gens && v1 && v2 && I32(p1, HIST_PEEP_SLOT) != -1 && I32(p2, HIST_PEEP_SLOT) != -1)
            t.S("  Current spouse of ").Whole((const char *)p1, 25).S(": ").Whole((const char *)p2, 25).NL();
        Generation(t, g);
        t.S("  Note: Recorded afterwards (from the save's Family Tree: no dates, ages, causes, twins or earlier spouses)")
            .NL();
        Write(slot, "Family Tree", Body, true);
    }
}

static void OnLoaded(int slot) {
    ClearSession();
    ForgetConceptionNote();
    DailyLoaded(slot);                     // the Daily changes its last save kept
    Zero(LastGiven, sizeof(LastGiven));
    gTreeSlot = slot;
    if (Generations() <= 0) return;        // no family: the new family's adoption starts the log
    CreateLog(slot);
    B200History_Status.lastLoad = 1;
    char path[kHistPathCap];
    for (unsigned k = 1; HistoryFile(slot, k, path, sizeof(path)) && Exists(path); ++k) {
        unsigned got = 0;
        if (ReadWhole(path, &got) && CountRecords(ReadBuffer, got)) return;   // never backfilled twice
    }
    Backfill(slot);
    B200History_Status.lastLoad = 2;
}

// ================================================================ the hooks
static int gConceiving, gConceivingMother = -1, gConceivingFather = -1;   // B200History_ConceivingFather

static bool __fastcall ImpregnateHook(void *mother, void *, int one, const char *father, int head, int body, int flag) {
    unsigned char *dad = 0;
    if (gConceptionPartner >= 0) {
        // An event's couple pregnancy: the partner it told, when the call passes the partner's head and body. Any
        // other call is not the conception it was told for (the event's own call never came): the note is forgotten
        // and the father found as for any conception, so a stale partner never reaches the record or Last Names.
        unsigned char *p = Villager(gConceptionPartner);
        if (p != mother && Active(p) && I32(p, HIST_VILLAGER_HEAD) == head && I32(p, HIST_VILLAGER_BODY) == body)
            dad = p;
        else
            ForgetConceptionNote();
    }
    if (!dad) dad = FindFather((const unsigned char *)mother, head, body);
    gConceivingMother = SlotOf(mother);
    gConceivingFather = SlotOf(dad);
    ++gConceiving;
    bool ok = OrigImpregnate(mother, one, father, head, body, flag);
    --gConceiving;
    if (ok && !gInLoad) OnConception((const unsigned char *)mother, dad);
    ForgetConceptionNote();
    return ok;
}

static void __fastcall PhysiologyHook(void *manager, void *) {
    SnapshotPass(Before);
    NextPhysiology(manager);
    for (int i = 0; i < (int)HIST_HOUSEHOLD_SLOTS; ++i)
        if (Before.pregnant[i] && !I32(Villager(i), HIST_VILLAGER_PREGNANT)) OnBirths(i);
    if (!gInLoad) {
        DailyLook();                  // who is in the house, and each one's sickness (Daily changes)
        Daily.firstPass = false;
    }
}

static void __fastcall DeathTimeflowHook(void *tree, void *, void *villager) { ReportDeath(NextDeathTimeflow, tree, villager); }
static void __fastcall DeathBehaviorHook(void *tree, void *, void *villager) { ReportDeath(NextDeathBehavior, tree, villager); }

static void LeftHome(ThisVoidFn next, void *villager, int why) {
    bool was = ((unsigned char *)villager)[HIST_VILLAGER_LEFT_HOME] != 0;
    next(villager);
    if (!was && !gInLoad) OnLeftHome((const unsigned char *)villager, why);
}
static void __fastcall CollegeHook(void *villager, void *) { LeftHome(NextCollege, villager, LEFT_COLLEGE); }
static void __fastcall BoardingSchoolHook(void *villager, void *) { LeftHome(NextBoardingSchool, villager, LEFT_BOARDING_SCHOOL); }
static void __fastcall TalentScoutHook(void *villager, void *) { LeftHome(NextTalentScout, villager, LEFT_TALENT_SCOUT); }

static bool __fastcall MarriageHook(void *tree, void *, void *a, void *b) {
    Person pa, pb;
    Capture((const unsigned char *)a, pa);
    Capture((const unsigned char *)b, pb);
    bool ok = NextMarriage(tree, a, b);
    unsigned char *rec = Record(Generations());
    if (ok && !gInLoad && rec) {
        // The one who married in is the one UpdateParents wrote into the record's second parent; either sex.
        unsigned char *spouse = Peep(rec, 1);
        bool bIn = I32(spouse, HIST_PEEP_SLOT) == pb.slot && SameText((const char *)spouse, pb.name, 25);
        if (bIn) OnMarriage(pa, pb, Generations()); else OnMarriage(pb, pa, Generations());
    }
    return ok;
}

static void __fastcall DivorceHook(void *spouse, void *) {
    if (!gInLoad) OnDivorce((const unsigned char *)spouse);
    NextDivorce(spouse);
}

static bool __fastcall NewFamilyHook(void *tree, void *, void *villager) {
    bool afterEviction = Evicted();
    bool ok = NextNewFamily(tree, villager);
    if (ok && !gInLoad) OnGeneration((const unsigned char *)villager, true, afterEviction);
    return ok;
}

static bool __fastcall NextGenerationHook(void *tree, void *, void *villager, int source) {
    bool ok = NextNextGeneration(tree, villager, source);
    if (ok && !gInLoad) OnGeneration((const unsigned char *)villager, false, false);
    return ok;
}

// A child who joins: The Little Visitor (inside its Popup Event: "Adopted (Popup Event: The Little Visitor)") and
// Adoption Services ("Adopted (Adoption Services)").
static bool Joined(TreeVillagerBoolFn next, void *tree, void *villager, unsigned title) {
    bool ok = next(tree, villager);
    if (ok && !gInLoad) {
        char how[300];
        Text h;
        h.Init(how, sizeof(how));
        h.S("Adopted (");
        if (gInEvent) h.S(gEventKind).S(": ").Utf8(gEventTitle, 200); else h.S(Word(title));
        h.S(")");
        OnArrived((const unsigned char *)villager, how);
    }
    return ok;
}
static bool __fastcall LittleVisitor1Hook(void *tree, void *, void *v) { return Joined(NextLittleVisitor1, tree, v, HIST_STR_LITTLE_VISITOR); }
static bool __fastcall LittleVisitor2Hook(void *tree, void *, void *v) { return Joined(NextLittleVisitor2, tree, v, HIST_STR_LITTLE_VISITOR); }
static bool __fastcall AdoptionHook(void *tree, void *, void *v) { return Joined(NextAdoption, tree, v, HIST_STR_ADOPTION); }

// A Random Event's dialog, shown: its kind and title now, its record after the player's choice, then the records
// the choice made.
static int __fastcall RandomEventHook(void *dialog, void *, void *scene, int flag) {
    const unsigned char *d = (const unsigned char *)dialog;
    const void *event = *(const void *const *)(d + HIST_DIALOG_EVENT);
    const char *title = *(const char *const *)(d + HIST_DIALOG_TITLE);
    if (title && title[0] && (unsigned)title != SITE(STRING_MISSING)) title = EnglishOfShown(title);
    Text t;
    t.Init(gEventTitle, sizeof(gEventTitle));
    if (title && title[0] && (unsigned)title != SITE(STRING_MISSING)) t.Name(title, sizeof(gEventTitle) - 1);
    else t.S("(no title)");
    bool email = event && ((ThisBoolFn)(*(void *const *const *)event)[HIST_EVENT_IS_EMAIL_VSLOT / 4])(event);
    bool choices = event && ((ThisBoolFn)(*(void *const *const *)event)[HIST_EVENT_HAS_CHOICES_VSLOT / 4])(event);
    gEventKind = email ? "Email Event" : "Popup Event";
    WaitingCount = 0;
    ++gInEvent;
    int result = NextRandomEvent(dialog, scene, flag);
    --gInEvent;
    int slot = CurrentSlot();
    if (slot && !gInLoad) EventRecord(slot, gEventKind, gEventTitle, choices ? I32(d, HIST_DIALOG_CHOICE) : -1);
    FlushWaiting();
    return result;
}

static void Rename(ChangeNameFn next, void *tree, void *villager, const char *name) {
    Person p;
    Capture((const unsigned char *)villager, p);
    next(tree, villager, name);
    if (!gInLoad && name && name[0] && !SameText(p.name, name, 25)) OnRename(p, name);
}
static void __fastcall RenameMessageHook(void *tree, void *, void *v, const char *name) { Rename(NextRenameMessage, tree, v, name); }
static void __fastcall RenameSelectionHook(void *tree, void *, void *v, const char *name) { Rename(NextRenameSelection, tree, v, name); }

// Evict Family keeps the slot's log: everything before the "Evict Family" record belongs to the family that left
// (written before the household is removed), and the next family's first generation is "after the eviction".
static void __fastcall EvictHook(void *tree, void *) {
    if (!gInLoad) OnEvict();
    NextEvict(tree);
}

// Start Over's set-aside of the family's Last Names record (vf2lastnames_b200.dll, docs/LAST_NAMES.md), by the rule a
// new family in a used slot follows (b200lastnames.cpp SetAside, at the new family's StartFamilyTree call):
// "<slot folder>\Data\Last Names\Virtual Families 2 Last Names - Save <N>.dat" is moved to "... - Save <N> (earlier
// family).dat" beside it, or, when an older one is there, to the first free numbered "... (earlier family) <k>.dat"
// (k from 2): an earlier family's file is never replaced (before 2026-12-17 the record replaced it); with no record,
// nothing is moved. Never deleted: the wipe that follows keeps every "(earlier family)" file (EarlierLastNames), and
// the new family's StartFamilyTree then finds no record to move. A record that cannot be moved (open elsewhere, its
// folder read-only, no name left) stays where it is and the wipe keeps it too (LiveLastNamesKept). As the wipe, never through
// a link or junction: with Data or Data\Last Names one (or the record one), nothing is moved, and the wipe does not
// enter it either. A path that does not fit is kept where it is, as one that cannot be moved.
// Everything is reached by the wide long-path form, as the wipe walks (LongPath, DeleteTree): a record past MAX_PATH
// (260) in a deep save folder is set aside like any other, never left for the wipe to delete. Whenever the record
// cannot be looked at or moved for any reason but "not there", it is kept where it is (LiveLastNamesKept) and the Start
// Over record says why (LastNamesNotSetAside, SetAsideLines).
static void KeepLastNames(int slot, unsigned error) {
    LiveLastNamesKept = slot;                                           // not set aside: kept where it is
    LastNamesNotSetAside = error ? error : (unsigned)ERROR_GEN_FAILURE;
}
// `shorter`: `root` is the short layout's slot folder, where the record is "Last Names.dat".
static void SetAsideLastNames(const char *root, int slot, bool shorter) {
    wchar_t path[MAX_PATH + 256], aside[MAX_PATH + 256];
    const unsigned room = sizeof(path) / sizeof(path[0]);
    if (slot < 1 || slot > 5) return;
    unsigned n = LongPath(root, Length(root), path, room), error = 0;
    if (!n) { KeepLastNames(slot, ERROR_FILENAME_EXCED_RANGE); return; }
    const unsigned r = n;
    if (!shorter && !WideAscii(path, room, n, "\\Data\\Last Names")) { KeepLastNames(slot, ERROR_FILENAME_EXCED_RANGE); return; }
    const unsigned folders[] = { r + 5, r + 16 };                       // "\Data", "\Data\Last Names"
    for (unsigned i = 0; i < 2 && !shorter; ++i) {
        wchar_t c = path[folders[i]];
        path[folders[i]] = 0;
        DWORD at = AttributesW(path, error);
        path[folders[i]] = c;
        if (error) { KeepLastNames(slot, error); return; }
        if (at == INVALID_FILE_ATTRIBUTES) return;                      // not there: no record to set aside
        if (at & FILE_ATTRIBUTE_REPARSE_POINT) return;                  // a link: never followed (nor by the wipe)
    }
    char number[2] = { (char)('0' + slot), 0 };
    if (shorter) number[0] = 0;
    if (!WideAscii(path, room, n, shorter ? "\\Last Names" : "\\Virtual Families 2 Last Names - Save ") ||
        !WideAscii(path, room, n, number)) {
        KeepLastNames(slot, ERROR_FILENAME_EXCED_RANGE);
        return;
    }
    volatile wchar_t *to = aside;                                       // volatile: no CRT memcpy (as Copy)
    for (unsigned i = 0; i <= n; ++i) to[i] = path[i];
    const unsigned stem = n;                                            // "...Save <N>", before ".dat"
    unsigned a = n;
    if (!WideAscii(path, room, n, ".dat") || !WideAscii(aside, room, a, " (earlier family).dat")) {
        KeepLastNames(slot, ERROR_FILENAME_EXCED_RANGE);
        return;
    }
    DWORD at = AttributesW(path, error);
    if (error) { KeepLastNames(slot, error); return; }
    if (at == INVALID_FILE_ATTRIBUTES || (at & FILE_ATTRIBUTE_REPARSE_POINT)) return;   // none; a link is never moved
    DWORD old = AttributesW(aside, error);
    if (error) { KeepLastNames(slot, error); return; }
    // An older "(earlier family)" file (or anything at that name) is never replaced: the record goes to the first free
    // numbered "... (earlier family) <k>.dat", k from 2 (b200lastnames.cpp AsideTarget), which every wipe keeps too.
    for (unsigned k = 2; old != INVALID_FILE_ATTRIBUTES; ++k) {
        if (k >= 10000) { KeepLastNames(slot, ERROR_ALREADY_EXISTS); return; }   // no name left: kept where it is
        char digits[8];
        unsigned d = 0;
        for (unsigned v = k; v; v /= 10) ++d;
        digits[d] = 0;
        for (unsigned v = k, i = d; i; v /= 10) digits[--i] = (char)('0' + v % 10);
        a = stem;
        if (!WideAscii(aside, room, a, " (earlier family) ") || !WideAscii(aside, room, a, digits) ||
            !WideAscii(aside, room, a, ".dat")) {
            KeepLastNames(slot, ERROR_FILENAME_EXCED_RANGE);
            return;
        }
        old = AttributesW(aside, error);
        if (error) { KeepLastNames(slot, error); return; }
    }
    if (!MoveFileExW(path, aside, MOVEFILE_WRITE_THROUGH)) {
        DWORD e = GetLastError();
        if (e != ERROR_FILE_NOT_FOUND) KeepLastNames(slot, e);          // gone meanwhile: nothing left to keep
    }
}

// Never through a link (WipeFolder's rule): when the slot folder or a folder above it is one, nothing is moved, and
// the wipe that follows refuses too, so everything there is kept as it is.
static void SetAsideLastNamesOf(int slot) {
    char root[kHistPathCap], shorter[kHistPathCap];
    unsigned len = 0, keep = 0, shortLen = 0;
    if (!SlotFolder(slot, root, sizeof(root), len, keep) ||
        !ShortSlotFolder(slot, shorter, sizeof(shorter), shortLen, keep))
        return;
    LiveLastNamesKept = 0;
    LastNamesNotSetAside = 0;
    if (LinkOnTheWay(root, len, keep) || LinkOnTheWay(shorter, shortLen, keep)) return;
    SetAsideLastNames(root, slot, false);
    SetAsideLastNames(shorter, slot, true);
}

// Start Over: the family's Last Names record is set aside as the "(earlier family)" one first (SetAsideLastNamesOf,
// as a new family's is), then the slot's folder is the next family's alone (Backups, pictures and that file kept:
// WipeSlot), and its log holds only the Start Over record, dated now, saying what was removed and kept, until the
// slot's next family opens a new log with it (PendingStartOver). The game saves the emptied family at once: after
// this Init call the stub calls 0x49AB50, which is Save(0) and Save(current slot) through theGameState's vtable slot
// 14 (+38h), so the record never sits over a family that is still played.
static void __fastcall StartOverHook(void *state, void *) {
    int slot = CurrentSlot();
    if (slot) {
        SetAsideLastNamesOf(slot);
        WipeSlot(slot);
        Text t;
        if (Begin(t)) {
            t.S(Wiped.refused ? "  The earlier family's history was not cleared." :
                                "  The earlier family's history was cleared.").NL();
            WipedLines(t);
            SetAsideLines(t);
            Write(slot, "Start Over", Body);
        }
        gTreeSlot = slot;
    }
    NextStartOver(state);
}

// Last Names (vf2lastnames_b200.dll), when it is loaded: an earlier family's record that could not be set aside is
// tried again after each load and save (B200LastNames_Retry; docs/LAST_NAMES.md).
static void LastNamesRetry() {
    typedef void (__cdecl *RetryFn)();
    HMODULE names = GetModuleHandleW(L"vf2lastnames_b200.dll");
    RetryFn retry = names ? (RetryFn)GetProcAddress(names, "B200LastNames_Retry") : 0;
    if (retry) retry();
}

static bool __fastcall LoadHook(void *state, void *, int slot) {
    ++gInLoad;
    bool ok = NextLoad(state, slot);
    --gInLoad;
    if (ok && slot >= 1 && slot <= 5) {
        OnLoaded(slot);
        LastNamesRetry();
    }
    return ok;
}

// ---- Family Statistics (vf2stats_b200.dll, docs/FAMILY_STATISTICS.md). That DLL owns the feature (the counting,
// the same-family rules, the files) and holds no game address, so no executable byte changes for it; this DLL, which
// the executable already loads and which already reads the family from the game, loads it while vf2stats.ini says
// [Patches] FamilyStatistics=1, chains theGameState's Save slot (14) for it, and after each successful save of a
// family slot (1..5: never the settings file 0 nor the backup N+20) hands it the living family at home -- each
// one's slot, a fingerprint of sex, head and body, age in years and whole name, as the log writes them -- the
// Family Tree's generation and the family's name (the player name the save holds).
static FsAfterSaveFn StatsAfterSave;
static FsPerson StatsPeople[HIST_HOUSEHOLD_SLOTS];
static char StatsRoot[kHistPathCap], StatsFamily[256], StatsWhen[32];
extern "C" __declspec(dllexport) volatile unsigned B200History_StatisticsSaves = 0;

static void StatisticsAfterSave(int slot) {
    Text root;
    root.Init(StatsRoot, sizeof(StatsRoot));
    if (!StatsAfterSave || !SlotRoot(slot, root)) return;
    int n = 0;
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        if (!Active(v) || v[HIST_VILLAGER_LEFT_HOME] || I32(v, HIST_VILLAGER_HEALTH) <= 0) continue;
        Person p;
        Capture(v, p);
        FsPerson &f = StatsPeople[n++];
        f.slot = s;
        f.fp = FsFingerprint(p.sex, p.head, p.body);
        f.age = (int)Years(p.age);
        Text name;
        name.Init(f.name, sizeof(f.name));
        name.Whole(p.name, HIST_VILLAGER_NAME_LEN);
    }
    Text family;
    family.Init(StatsFamily, sizeof(StatsFamily));
    if (FamilyName()[0]) family.Whole(FamilyName(), HIST_GAME_STATE_NICKNAME_LEN - 1);
    SYSTEMTIME now;
    GetLocalTime(&now);
    Text when;
    when.Init(StatsWhen, sizeof(StatsWhen));
    when.U(now.wYear).S("-").Two(now.wMonth).S("-").Two(now.wDay).S(" ").Two(now.wHour).S(":").Two(now.wMinute)
        .S(":").Two(now.wSecond);
    FsLive live;
    live.game = 2;
    live.saveSlot = slot;
    live.generation = Generations();
    live.family = StatsFamily;
    live.people = StatsPeople;
    live.count = n;
    live.when = StatsWhen;
    StatsAfterSave(StatsRoot, &live);
    ++B200History_StatisticsSaves;
}

static bool __fastcall SaveHook(void *state, void *, int slot) {
    bool ok = NextSave(state, slot);
    if (ok && slot >= 1 && slot <= 5) {
        ReleaseHeld(slot, true);           // "Appearance changed": the save keeps the new looks now
        DailySaved(slot);                  // the Daily changes record (a day's end), its file first
        LastNamesRetry();
        StatisticsAfterSave(slot);
    }
    return ok;
}

// ================================================================ plan and install
static const unsigned kMaxWrites = 24;

struct HookWrite {
    unsigned va;
    unsigned len;          // 5 (code) or 4 (a vtable slot)
    bool data;
    unsigned char bytes[5];
    unsigned char original[5];
};

struct Plan {
    HookWrite writes[kMaxWrites];
    unsigned count;
};

// The trampoline of the entry hook: the stolen instructions, then a jmp back. In a page of this DLL's own
// data that is made executable for it.
__declspec(align(4096)) static unsigned char Trampolines[4096];

static void *CallHandler(unsigned site) {
    switch (site) {
    case HIST_SITE_CALL_PHYSIOLOGY: return (void *)&PhysiologyHook;
    case HIST_SITE_CALL_DEATH_TIMEFLOW: return (void *)&DeathTimeflowHook;
    case HIST_SITE_CALL_DEATH_BEHAVIOR: return (void *)&DeathBehaviorHook;
    case HIST_SITE_CALL_COLLEGE: return (void *)&CollegeHook;
    case HIST_SITE_CALL_BOARDING_SCHOOL: return (void *)&BoardingSchoolHook;
    case HIST_SITE_CALL_TALENT_SCOUT: return (void *)&TalentScoutHook;
    case HIST_SITE_CALL_MARRIAGE: return (void *)&MarriageHook;
    case HIST_SITE_CALL_DIVORCE: return (void *)&DivorceHook;
    case HIST_SITE_CALL_NEW_FAMILY: return (void *)&NewFamilyHook;
    case HIST_SITE_CALL_NEXT_GENERATION: return (void *)&NextGenerationHook;
    case HIST_SITE_CALL_LITTLE_VISITOR1: return (void *)&LittleVisitor1Hook;
    case HIST_SITE_CALL_LITTLE_VISITOR2: return (void *)&LittleVisitor2Hook;
    case HIST_SITE_CALL_ADOPTION: return (void *)&AdoptionHook;
    case HIST_SITE_CALL_RANDOM_EVENT: return (void *)&RandomEventHook;
    case HIST_SITE_CALL_RENAME_MESSAGE: return (void *)&RenameMessageHook;
    case HIST_SITE_CALL_RENAME_SELECTION: return (void *)&RenameSelectionHook;
    case HIST_SITE_CALL_EVICT: return (void *)&EvictHook;
    case HIST_SITE_CALL_START_OVER: return (void *)&StartOverHook;
    }
    return 0;
}

static void SetCallNext(unsigned site, unsigned target) {
    switch (site) {
    case HIST_SITE_CALL_PHYSIOLOGY: NextPhysiology = (ThisVoidFn)target; break;
    case HIST_SITE_CALL_DEATH_TIMEFLOW: NextDeathTimeflow = (TreeVillagerFn)target; break;
    case HIST_SITE_CALL_DEATH_BEHAVIOR: NextDeathBehavior = (TreeVillagerFn)target; break;
    case HIST_SITE_CALL_COLLEGE: NextCollege = (ThisVoidFn)target; break;
    case HIST_SITE_CALL_BOARDING_SCHOOL: NextBoardingSchool = (ThisVoidFn)target; break;
    case HIST_SITE_CALL_TALENT_SCOUT: NextTalentScout = (ThisVoidFn)target; break;
    case HIST_SITE_CALL_MARRIAGE: NextMarriage = (UpdateParentsFn)target; break;
    case HIST_SITE_CALL_DIVORCE: NextDivorce = (ThisVoidFn)target; break;
    case HIST_SITE_CALL_NEW_FAMILY: NextNewFamily = (TreeVillagerBoolFn)target; break;
    case HIST_SITE_CALL_NEXT_GENERATION: NextNextGeneration = (NextGenerationFn)target; break;
    case HIST_SITE_CALL_LITTLE_VISITOR1: NextLittleVisitor1 = (TreeVillagerBoolFn)target; break;
    case HIST_SITE_CALL_LITTLE_VISITOR2: NextLittleVisitor2 = (TreeVillagerBoolFn)target; break;
    case HIST_SITE_CALL_ADOPTION: NextAdoption = (TreeVillagerBoolFn)target; break;
    case HIST_SITE_CALL_RANDOM_EVENT: NextRandomEvent = (DoModalFn)target; break;
    case HIST_SITE_CALL_RENAME_MESSAGE: NextRenameMessage = (ChangeNameFn)target; break;
    case HIST_SITE_CALL_RENAME_SELECTION: NextRenameSelection = (ChangeNameFn)target; break;
    case HIST_SITE_CALL_EVICT: NextEvict = (ThisVoidFn)target; break;
    case HIST_SITE_CALL_START_OVER: NextStartOver = (ThisVoidFn)target; break;
    }
}

static unsigned PinOfSite(unsigned site) {
    for (unsigned e = 0; e < sizeof(HIST_EVIDENCE) / sizeof(HIST_EVIDENCE[0]); ++e)
        if (HIST_EVIDENCE[e].site == site && HIST_EVIDENCE[e].kind == 'L' && HIST_EVIDENCE[e].offset == 0)
            return HIST_EVIDENCE[e].pin;
    return 0xFFFFFFFFu;
}

static HookWrite *AddWrite(Plan &plan, unsigned va, unsigned len, bool data) {
    if (plan.count >= kMaxWrites) return 0;
    HookWrite &w = plan.writes[plan.count++];
    Zero(&w, sizeof(w));
    w.va = va;
    w.len = len;
    w.data = data;
    return &w;
}

// A vtable slot holds the stock function, or a handler outside the executable (the Time Controls DLL's):
// either is chained to.
static bool SlotChain(unsigned slotVa, unsigned stock, unsigned *now) {
    *now = *(const unsigned *)slotVa;
    return *now == stock || (*now && !InImage(*now));
}

// Builds every write and the trampoline (the trampoline is this DLL's memory; nothing of the game is
// written here).
static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(HIST_CALL_HOOKS) / sizeof(HIST_CALL_HOOKS[0]); ++h) {
        const HistCallHook &hook = HIST_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void *handler = CallHandler(hook.site);
        if (!handler || *(const unsigned char *)site != 0xE8) return false;
        unsigned target = site + 5 + *(const unsigned *)(site + 1);
        if (target != Sites[hook.function]) return false;
        SetCallNext(hook.site, target);
        HookWrite *w = AddWrite(plan, site, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE8;
        *(int *)(w->bytes + 1) = (int)((unsigned)handler - (site + 5));
    }
    unsigned used = 0;
    for (unsigned h = 0; h < sizeof(HIST_ENTRY_HOOKS) / sizeof(HIST_ENTRY_HOOKS[0]); ++h) {
        const HistEntryHook &hook = HIST_ENTRY_HOOKS[h];
        unsigned entry = Sites[hook.site];
        unsigned pin = PinOfSite(hook.site);
        if (pin >= kPinCount || hook.site != HIST_SITE_V_IMPREGNATE || hook.steal < 5 || hook.steal > 16) return false;
        for (unsigned k = 0; k < hook.steal; ++k)
            if (HIST_PINS[pin].mask[k] || ((const unsigned char *)entry)[k] != HIST_PINS[pin].bytes[k]) return false;
        if (used + hook.steal + 5 > sizeof(Trampolines)) return false;
        unsigned char *t = Trampolines + used;
        Copy(t, (const void *)entry, hook.steal);
        t[hook.steal] = 0xE9;
        *(int *)(t + hook.steal + 1) = (int)((entry + hook.steal) - ((unsigned)t + hook.steal + 5));
        OrigImpregnate = (ImpregnateFn)(void *)t;
        used += (hook.steal + 5 + 15) & ~15u;
        HookWrite *w = AddWrite(plan, entry, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE9;
        *(int *)(w->bytes + 1) = (int)((unsigned)&ImpregnateHook - (entry + 5));
    }
    unsigned load = 0;
    unsigned vt = SITE(GS_VTABLE);
    if (!SlotChain(vt + HIST_GS_LOAD_VSLOT, SITE(GS_LOAD), &load)) return false;
    NextLoad = (GameStateSlotFn)load;
    HookWrite *wl = AddWrite(plan, vt + HIST_GS_LOAD_VSLOT, 4, true);
    if (!wl) return false;
    *(unsigned *)wl->bytes = (unsigned)&LoadHook;
    // theGameState's Save slot, for the Daily changes record and Family Statistics: the stock function, or a
    // handler outside the executable (the Time Controls DLL's), chained. Other code of the executable's there: no
    // Daily changes record (the log installs without it), and Family Statistics cannot be planned.
    unsigned save = 0;
    bool chainSave = SlotChain(vt + HIST_GS_SAVE_VSLOT, SITE(GS_SAVE), &save);
    if (StatsAfterSave && !chainSave) return false;
    DailySecondsFn = 0;
    if (!chainSave && !StatsAfterSave)
        Log("theGameState's Save slot holds other code of the executable's: no Daily changes record (the Family "
            "History log installs without it)");
    else if (chainSave && !DailyClockFind())
        Log("CVillager::SetLeftHome's call of CGameTime::Seconds is not there: no Daily changes record (the "
            "Family History log installs without it)");
    if (chainSave) {
        NextSave = (GameStateSlotFn)save;
        HookWrite *ws = AddWrite(plan, vt + HIST_GS_SAVE_VSLOT, 4, true);
        if (!ws) return false;
        *(unsigned *)ws->bytes = (unsigned)&SaveHook;
    }
    return true;
}

// 0 = setting off (nothing planned); -1 = could not be proved (nothing planned); 1 = planned.
static int BuildPlan(bool enabled, Plan &plan) {
    plan.count = 0;
    if (!enabled) return 0;
    if (!Resolve()) return -1;
    if (!PlanHooks(plan)) { Log("the hooks could not be planned"); return -1; }
    return 1;
}

static bool WriteCode(const HookWrite &w, const unsigned char *bytes) {
    DWORD old = 0;
    if (!VirtualProtect((void *)w.va, w.len, w.data ? PAGE_READWRITE : PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < w.len; ++i) ((volatile unsigned char *)w.va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)w.va, w.len, old, &ignored);
    if (!w.data) FlushInstructionCache(GetCurrentProcess(), (void *)w.va, w.len);
    return restored != FALSE;
}

// All or nothing.
static bool Apply(Plan &plan) {
    DWORD old = 0;
    if (!VirtualProtect(Trampolines, sizeof(Trampolines), PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < w.len; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        if (!WriteCode(w, w.bytes)) {
            Log("a write failed; restoring the earlier writes");
            // this write too: it may be in place with only its page's protection not put back
            for (unsigned j = 0; j <= i; ++j) WriteCode(plan.writes[j], plan.writes[j].original);
            B200History_Status.writeMask = 0;
            return false;
        }
        B200History_Status.writeMask |= 1u << i;
    }
    return true;
}

// A file beside this DLL (the Virtual Families 2 Patcher Files folder).
static void Beside(const wchar_t *name, wchar_t *path) {
    unsigned n = 0;
    while (Folder[n] && n + 20 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    for (unsigned i = 0; name[i] && n + 1 < MAX_PATH; ++i) path[n++] = name[i];
    path[n] = 0;
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    Beside(L"vf2history.ini", path);
    return GetPrivateProfileIntW(L"Patches", L"FamilyHistory", 0, path) == 1;
}

// Family Statistics: vf2stats_b200.dll beside this one, while its own switch, vf2stats.ini, says [Patches]
// FamilyStatistics=1 (the patcher places both files only while the setting is on). Without it (the setting off, a
// file missing or not that DLL) nothing of it is installed and the Save slot is left alone.
static void LoadStatistics() {
    StatsAfterSave = 0;
    wchar_t path[MAX_PATH];
    Beside(L"vf2stats.ini", path);
    if (GetPrivateProfileIntW(L"Patches", L"FamilyStatistics", 0, path) != 1) return;
    Beside(L"vf2stats_b200.dll", path);
    HMODULE stats = LoadLibraryW(path);
    if (stats) StatsAfterSave = (FsAfterSaveFn)GetProcAddress(stats, "B200Stats_AfterSave");
    Log(StatsAfterSave ? "Family Statistics: vf2stats_b200.dll loaded" : "Family Statistics: vf2stats_b200.dll not loaded");
}

// Random Events Scale With Money: vf2moneyevents_b200.dll beside this one, while its own switch, vf2moneyevents.ini,
// says [Patches] EventsScaleWithMoney=1 (the patcher places both files only while the setting is on). Started after
// this DLL's own pins were proved, never before: it retargets CIslandEventDialog::HandleMessage's result compose call,
// which this DLL's ied_handle_message pin reads. It holds no game address and installs all or nothing.
static void StartMoneyEvents() {
    wchar_t path[MAX_PATH];
    Beside(L"vf2moneyevents.ini", path);
    if (GetPrivateProfileIntW(L"Patches", L"EventsScaleWithMoney", 0, path) != 1) return;
    Beside(L"vf2moneyevents_b200.dll", path);
    HMODULE money = LoadLibraryW(path);
    typedef int(__cdecl *MoneyStartupFn)();
    MoneyStartupFn start = money ? (MoneyStartupFn)GetProcAddress(money, "B200MoneyEvents_Startup") : 0;
    if (!start) { Log("Random Events Scale With Money: vf2moneyevents_b200.dll not loaded"); return; }
    Log(start() == 1 ? "Random Events Scale With Money: installed"
                     : "Random Events Scale With Money: the executable could not be proved: installing nothing");
}

// ---- Check logs automatically
// The Virtual Villagers Fun Patcher's setting of that name, for a family (the Virtual Families 1 patcher's vf1logs.dll
// StartCloseCheck, the same): when the game closes, the families played are checked and, only if Repair Saves & Logs
// can put something right, the player is asked Repair or Not now. The check is the patcher's own (src/
// vf2_close_check.py, with vf2_log_tools' very checks and repairs); all this DLL does is start it once, as the game
// opens, while vf2checklogs.ini beside it says [CheckLogs] Automatic=1 and names the Python and the patcher folder it
// was patched with (offline_vf2_patcher.write_check_logs). That program only waits for this game to end (its process
// id), so nothing is read, shown or written while the game runs, and the game's own quit is never held up. Anything
// missing (the setting off, Python or the patcher moved): nothing is started. No game address and no executable byte
// is involved. B200History_CloseCheck: 0 not asked for, 1 started, 2 asked for but could not be started.
extern "C" __declspec(dllexport) volatile unsigned B200History_CloseCheck = 0;

static bool WideAdd(wchar_t *out, unsigned cap, unsigned &n, const wchar_t *s) {
    for (unsigned i = 0; s[i]; ++i) {
        if (n + 1 >= cap) return false;
        out[n++] = s[i];
    }
    out[n] = 0;
    return true;
}

static bool WideNumber(wchar_t *out, unsigned cap, unsigned &n, unsigned value) {
    wchar_t digits[12];
    unsigned k = 0;
    do { digits[k++] = (wchar_t)(L'0' + value % 10); value /= 10; } while (value && k < 11);
    wchar_t text[12];
    for (unsigned i = 0; i < k; ++i) text[i] = digits[k - 1 - i];
    text[k] = 0;
    return WideAdd(out, cap, n, text);
}

static bool IsFile(const wchar_t *path) {
    DWORD a = GetFileAttributesW(path);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static void StartCloseCheck() {
    wchar_t ini[MAX_PATH];
    Beside(L"vf2checklogs.ini", ini);
    if (GetPrivateProfileIntW(L"CheckLogs", L"Automatic", 0, ini) != 1) return;
    B200History_CloseCheck = 2;
    static wchar_t python[MAX_PATH], patcher[MAX_PATH], script[MAX_PATH], exe[MAX_PATH], line[4 * MAX_PATH + 64];
    if (!GetPrivateProfileStringW(L"CheckLogs", L"Python", L"", python, MAX_PATH, ini) || !IsFile(python)) {
        Log("Check logs automatically: the Python it was patched with is not there; nothing started");
        return;
    }
    if (!GetPrivateProfileStringW(L"CheckLogs", L"Patcher", L"", patcher, MAX_PATH, ini)) return;
    unsigned n = 0;
    if (!WideAdd(script, MAX_PATH, n, patcher)) return;
    if (n && script[n - 1] != L'\\' && !WideAdd(script, MAX_PATH, n, L"\\")) return;
    if (!WideAdd(script, MAX_PATH, n, L"vf2_close_check.py") || !IsFile(script)) {
        Log("Check logs automatically: the patcher it was patched with is not there; nothing started");
        return;
    }
    DWORD got = GetModuleFileNameW(0, exe, MAX_PATH);
    if (got == 0 || got >= MAX_PATH) return;
    unsigned cap = sizeof(line) / sizeof(line[0]);
    n = 0;
    if (!WideAdd(line, cap, n, L"\"") || !WideAdd(line, cap, n, python) || !WideAdd(line, cap, n, L"\" \"")
        || !WideAdd(line, cap, n, script) || !WideAdd(line, cap, n, L"\" --pid ")
        || !WideNumber(line, cap, n, GetCurrentProcessId()) || !WideAdd(line, cap, n, L" --exe \"")
        || !WideAdd(line, cap, n, exe) || !WideAdd(line, cap, n, L"\"")) return;
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    Zero(&si, sizeof(si));
    Zero(&pi, sizeof(pi));
    si.cb = sizeof(si);
    if (!CreateProcessW(python, line, 0, 0, FALSE, CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, 0, patcher, &si, &pi)) {
        Log("Check logs automatically: the check could not be started");
        return;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    B200History_CloseCheck = 1;
    Log("Check logs automatically: the check when the game closes is started");
}

// Called once by the executable's loader, before the game loop starts.
extern "C" __declspec(dllexport) void __cdecl B200History_Startup() {
    static bool started = false;
    if (started) return;
    started = true;
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return;
    Folder[cut] = 0;
    Log("vf2history_b200 started");
    bool on = SettingOn();
    B200History_Status.requested = on ? 1u : 0u;
    if (on) LoadStatistics();
    static Plan plan;
    int built = BuildPlan(on, plan);
    if (built == 0) { Log("Family History is off: the game is stock"); return; }
    if (built < 0) {
        Log("the executable could not be proved: installing nothing");
        StartMoneyEvents();
        return;
    }
    B200History_Status.resolved = 1;
    ClearSession();
    if (Apply(plan)) {
        B200History_Status.installed = 1;
        Log("Family History installed");
        StartCloseCheck();   // Check logs automatically: only with the log installed (what it checks is mostly its own)
    }
    StartMoneyEvents();
}

// ---- for the Revive DLL (vf2revive_b200.dll), which asks for these when this DLL is loaded
// A family member is alive again in household slot `slot` (Revive a Family Member): the death this session logged
// for that slot is forgotten, so a second death of the same person is logged when it happens (a revived child comes
// back at the very age it died at, so name, sex and age alone would call it the same death).
extern "C" __declspec(dllexport) void __cdecl B200History_Revived(int slot) {
    HistoryForget();                       // a revival reads the log's files again
    if (slot >= 0 && slot < (int)HIST_HOUSEHOLD_SLOTS) DeathLogged[slot].valid = 0;
}

// ---- for Story / Cheat Upgrades (Add children; the Virtual Families 1 Fun Patcher's Family page):
// a child it put in the house, in household slot `slot`, after the Family Tree took them (AddOffspring). Virtual
// Families 1's "Arrived" record: `how` 1 Spawn child in house, the couple's own child ("How: Spawn Child", then
// "Parents:" with `a` and `b`, the parents' household slots: one parent in the house stands for both); 2 Spawn
// outside child in house, an adopted child with no parents ("How: Adopted (Adopt Outside Child)"). Nothing else.
static const unsigned char *AtHome(int slot);
extern "C" __declspec(dllexport) void __cdecl B200History_Arrived(int slot, int how, int a, int b) {
    if (!B200History_Status.installed || gInLoad || (how != 1 && how != 2)) return;   // the sites are found
    const unsigned char *v = AtHome(slot);
    if (!v) return;
    if (how == 2) { OnArrived(v, "Adopted (Adopt Outside Child)"); return; }
    const unsigned char *va = AtHome(a), *vb = AtHome(b);
    if (!va) va = vb;
    if (!vb) vb = va;
    Person pa, pb;
    Capture(va, pa);
    Capture(vb, pb);
    OnArrived(v, "Spawn Child", va ? &pa : 0, vb ? &pb : 0);
}

// A gender presentation in the log, in the Virtual Villagers patcher's words (native/shared/look_change_log.h): 1 the
// other sex's look, 0 the family member's own.
static const char *PresentationWord(int on) { return on ? "Other sex's look" : "Own look"; }

// One "Appearance changed" record (the Virtual Villagers patcher's: the old and new head, body and sex; then, when the
// gender presentation changed (each 0 or 1, and different), VV's "Old gender presentation" / "New gender
// presentation" lines; then how).
static void AppearanceRecord(int slot, int oldHead, int oldBody, int newHead, int newBody, int oldSex, int newSex,
                             int oldPresentation, int newPresentation, const char *how) {
    int save = CurrentSlot();
    const unsigned char *v = Villager(slot);
    if (!save || !v || gInLoad || !how) return;
    Person p;
    Capture(v, p);
    Text t;
    if (!Begin(t)) return;
    t.S("  Name: ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    t.S("  Old head: ").I(oldHead).NL();
    t.S("  Old body: ").I(oldBody).NL();
    t.S("  New head: ").I(newHead).NL();
    t.S("  New body: ").I(newBody).NL();
    t.S("  Old sex: ").S(SexWord(oldSex)).NL();
    t.S("  New sex: ").S(SexWord(newSex)).NL();
    if ((oldPresentation == 0 || oldPresentation == 1) && (newPresentation == 0 || newPresentation == 1)
        && oldPresentation != newPresentation) {
        t.S("  Old gender presentation: ").S(PresentationWord(oldPresentation)).NL();
        t.S("  New gender presentation: ").S(PresentationWord(newPresentation)).NL();
    }
    Field(t, "  ", "How", how);
    Generation(t, Generations());
    Write(save, "Appearance changed", Body);
}

// ---- for Change Sex and Gender Presentation (vf2gender_b200.dll) and Original Looks (vf2origlook_b200.dll): a
// family member's look or sex was changed by Change sex or Reset to original ("Appearance changed", the Virtual
// Villagers patcher's record: the old and new head, body and sex, and how). Called after the change.
extern "C" __declspec(dllexport) void __cdecl B200History_AppearanceChanged(int slot, int oldHead, int oldBody,
                                                                           int newHead, int newBody, int oldSex,
                                                                           int newSex, const char *how) {
    AppearanceRecord(slot, oldHead, oldBody, newHead, newBody, oldSex, newSex, -1, -1, how);
}

// ---- the same, with the gender presentation before and after (1 the other sex's look, 0 their own, -1 not known):
// for Original Looks' Reset to original, which turns it off (VV's two lines when it changed).
extern "C" __declspec(dllexport) void __cdecl B200History_AppearanceChangedEx(int slot, int oldHead, int oldBody,
                                                                             int newHead, int newBody, int oldSex,
                                                                             int newSex, int oldPresentation,
                                                                             int newPresentation, const char *how) {
    AppearanceRecord(slot, oldHead, oldBody, newHead, newBody, oldSex, newSex, oldPresentation, newPresentation, how);
}

// ---- for Change Sex and Gender Presentation (vf2gender_b200.dll): a family member's gender presentation was turned
// on or off (1 the other sex's look, 0 their own). The "Appearance changed" record with the head, body and sex as they
// are (unchanged) and VV's two lines: "Old gender presentation: Own look" / "New gender presentation: Other sex's look"
// (native/shared/look_change_log.h). Called after the change.
extern "C" __declspec(dllexport) void __cdecl B200History_PresentationChanged(int slot, int oldPresentation,
                                                                             int newPresentation, const char *how) {
    const unsigned char *v = Villager(slot);
    if (!v) return;
    const int head = I32(v, HIST_VILLAGER_HEAD), body = I32(v, HIST_VILLAGER_BODY), sex = I32(v, HIST_VILLAGER_GENDER);
    AppearanceRecord(slot, head, body, head, body, sex, sex, oldPresentation, newPresentation, how);
}

// The name the log writes for a stored name (at most 25 bytes, a save's name field): the whole name the slot's Names
// file holds for a short form, else the name itself, in UTF-8, as every record of this DLL writes it. Returns its
// length in bytes; 0 when the log is off (its setting, or an executable it could not prove).
extern "C" __declspec(dllexport) int __cdecl B200History_LogName(const char *stored, char *out, int cap) {
    if (!stored || !out || cap < 2) return 0;
    if (!SITE(GAME_STATE_INSTANCE)) return 0;          // the log is off: the caller has the name from elsewhere
    Text t;
    t.Init(out, (unsigned)cap);
    t.Whole(stored, 25);
    return (int)t.n;
}

// ---- for Skin Tones (vf2skin_b200.dll): a family member's skin tone changed in the game (its B200Skin_ToneReset,
// how 1, "Reset to birth tone"). An "Appearance changed" record, as the patcher's Skin Tones window writes it
// (src/vf2_skin_tones.py history_record): Name, Age, Sex, Head, Body, Old skin tone, New skin tone, How, Generation.
// The log is English by design, so the words live here and the Skin Tones DLL passes only the code.
extern "C" __declspec(dllexport) void __cdecl B200History_ToneChanged(int slot, int oldTone, int newTone, int how) {
    int save = CurrentSlot();
    unsigned char *v = slot >= 0 && slot < (int)HIST_HOUSEHOLD_SLOTS ? Villager(slot) : 0;
    const char *was = SkinToneName(oldTone), *now = SkinToneName(newTone);
    if (!save || gInLoad || !v || !was || !now) return;
    Person p;
    Capture(v, p);
    Text t;
    if (!Begin(t)) return;
    Self(t, p, "Age");
    Field(t, "  ", "Old skin tone", was);
    Field(t, "  ", "New skin tone", now);
    Field(t, "  ", "How", how == 1 ? "Reset to birth tone" : "Change Appearance");
    Generation(t, Generations());
    Write(save, "Appearance changed", Body);
}

// ---- for More Events (vf2customevents_b200.dll), right after one of its events has happened: its Random Event
// record, as a game event's (the kind, the English title, the choice: 0 A, 1 B ..., -1 for an event with one OK). It
// is kept as the last event shown, so Pick an Event's record after it names it.
extern "C" __declspec(dllexport) void __cdecl B200History_AddedEvent(int email, const char *title, int choice) {
    if (!title || gInLoad) return;
    Text t;
    t.Init(gEventTitle, sizeof(gEventTitle));
    if (title[0]) t.Name(title, sizeof(gEventTitle) - 1); else t.S("(no title)");
    gEventKind = email ? "Email Event" : "Popup Event";
    int slot = CurrentSlot();
    if (slot) EventRecord(slot, gEventKind, gEventTitle, choice);
}

// ---- for the executable's Pick an Event (VF2PurchasePickEvent), right after the event it picked has happened
// A "Pick an Event" record after the event's own Random Event record: what was paid, and the event as its dialog
// showed it (the kind and title RandomEventHook kept), as Virtual Families 1's vf1logs.dll kind 9 writes it.
extern "C" __declspec(dllexport) void __cdecl B200History_PickedEvent(int cost) {
    if (!gEventTitle[0] || gInLoad) return;          // no event was shown through this DLL's hook: nothing to name
    int slot = CurrentSlot();
    if (!slot) return;
    Text t;
    if (!Begin(t)) return;
    t.S("  Cost: $").I(cost < 0 ? 0 : cost).NL();
    t.S("  ").S(gEventKind).S(": ").Utf8(gEventTitle[0] ? gEventTitle : "(none)", 200).NL();
    t.S("  Changed by: Pick an Event").NL();         // every Pick record, as VV's (the reviewer on #680)
    Generation(t, Generations());
    Write(slot, "Pick an Event", Body);
}

// ---- for the executable's store purchases (Pick an Event, Custom Events, Revive, the Story / Cheat Upgrades page) and
// Time Controls (vf2time_b200.dll: Time Warp, Choose Time Skip Amount): a paid purchase that did not happen (the
// owner's rule: everything is logged; the VV-to-VF porting audit, 2026-12-10, as Virtual Families 1's vf1logs records
// of the same name). A delivered purchase keeps its own record (Pick an Event, Custom Event, Time Warp, Cheat).
//   what 0 "Purchase cancelled"  the player called it off (Cancel, Esc, the window's X, No on the price question)
//   what 1 "Purchase refused"    it could not be bought (not enough money, already under way ...)
//   what 2 "Purchase refunded"   it was paid for, then it could not happen: the money given back
// `item` the row's English name; `event` the event's title as the game showed it (0 for none: written in English, as
// every event title of this log), `eventKind` 0 a Popup Event, 1 an Email Event, -1 not known; `detail` one more
// "Label: value" line in English (or 0); `price` the row's price; `givenBack` the money the store had taken and gave
// back (0: nothing was charged); `how` what happened, in English. New kinds, so the family statistics' Pick an Event
// count does not change.
//   what 3 "Purchase made"       (the area 1 spec, 2026-12-11) a pick was accepted and paid for: `givenBack` is then
//                                what was charged, `detail` "Override: on" when the override was used, `how` unused;
//                                the record ends "Changed by: <item>".
// The reason is written as "Reason: <plain sentence>" (VV's pl_reason_line, 069aea73f): a capital first letter and a
// full stop at the end, whatever the caller gave ("it could not happen now" becomes "It could not happen now.").
static void ReasonLine(Text &t, const char *how) {
    char line[240];
    int n = 0;
    for (const char *s = how && how[0] ? how : "unknown"; *s && n < (int)sizeof(line) - 2; ++s) line[n++] = *s;
    while (n > 0 && line[n - 1] == ' ') --n;
    if (n > 0 && line[0] >= 'a' && line[0] <= 'z') line[0] = (char)(line[0] - 'a' + 'A');
    if (n > 0 && line[n - 1] != '.' && line[n - 1] != '!' && line[n - 1] != '?') line[n++] = '.';
    line[n] = '\0';
    t.S("  Reason: ").Name(line, 200).NL();
}

extern "C" __declspec(dllexport) void __cdecl B200History_Purchase(int what, const char *item, const char *event,
                                                                   int eventKind, const char *detail, int price,
                                                                   int givenBack, const char *how) {
    static const char *const kKinds[4] = { "Purchase cancelled", "Purchase refused", "Purchase refunded",
                                           "Purchase made" };
    if (what < 0 || what > 3 || !item || !item[0] || gInLoad) return;
    int slot = CurrentSlot();
    if (!slot) return;
    Text t;
    if (!Begin(t)) return;
    t.S("  Item: ").Name(item, 120).NL();
    if (event && event[0]) {
        t.S("  Event: ").Utf8(EnglishOfShown(event), 200);
        if (eventKind == 0 || eventKind == 1) t.S(" (").S(eventKind ? "Email Event" : "Popup Event").S(")");
        t.NL();
    }
    if (what != 3 && detail && detail[0]) t.S("  ").Name(detail, 200).NL();
    t.S("  Price: $").I(price < 0 ? 0 : price).NL();
    if (what == 3) {
        t.S("  Charged: $").I(givenBack < 0 ? 0 : givenBack).NL();
        if (detail && detail[0]) t.S("  ").Name(detail, 200).NL();
        t.S("  Changed by: ").Name(item, 120).NL();
    } else {
        if (givenBack > 0) t.S("  Charged: $").I(givenBack).S(", given back").NL();
        else t.S("  Charged: nothing").NL();
        ReasonLine(t, how);
        // every Pick an Event record ends so, as VV's Pick Island Event records (the reviewer on #680)
        static const char kPick[] = "Pick an Event";     // compared here: no new import
        int k = 0;
        while (kPick[k] && item[k] == kPick[k]) ++k;
        if (!kPick[k] && !item[k]) t.S("  Changed by: ").Name(item, 120).NL();
    }
    Generation(t, Generations());
    Write(slot, kKinds[what], Body);
}

// ---- for Last Names (vf2lastnames_b200.dll), the first time the visiting Maid or Gardener gets their last name
// (runtime/b200_staff_sites.py): who they are ("Maid", "Gardener") and their whole name as it now shows.
extern "C" __declspec(dllexport) void __cdecl B200History_StaffLastName(const char *role, const char *whole) {
    if (!role || !whole || !whole[0] || gInLoad) return;
    int slot = CurrentSlot();
    if (!slot) return;
    Text t;
    if (!Begin(t)) return;
    t.S("  Staff: ").Name(role, 16).NL();
    t.S("  Name: ").Whole(whole, 25).NL();
    // Skin Tones gives each visiting worker a random tone every visit (the Maid in villager slot 23h, the Gardener 24h)
    const bool gardener = role[0] == 'G';
    if (const char *tone = SkinToneOfSlot(gardener ? 0x24 : 0x23)) t.S("  Skin tone (this visit): ").S(tone).NL();
    t.S("  Last name from: The list of last names").NL();
    Generation(t, Generations());
    Write(slot, "Staff last name", Body);
}

// ================================================================ the other companions' records
// A family member at home in household slot `slot` (the game's own villager), or 0.
static const unsigned char *AtHome(int slot) {
    const unsigned char *v = slot >= 0 && slot < (int)HIST_HOUSEHOLD_SLOTS ? Villager(slot) : 0;
    return Active(v) ? v : 0;
}

// Another DLL's lines ('\n' apart, each "Label: value", UTF-8) as the record's "  Label: value" lines; "{name}" is
// the person's whole name ("someone" with nobody). An empty line is left out.
static void NamedLines(Text &t, const char *lines, const Person *p) {
    for (const char *s = lines; s && *s;) {
        const char *e = s;
        while (*e && *e != '\n') ++e;
        bool any = false;
        for (const char *q = s; q < e && !any; ++q) any = *q != '\r' && *q != ' ' && *q != '\t';
        if (any) {
            t.S("  ");
            for (const char *q = s; q < e;) {
                if (e - q >= 6 && StartsWith(q, "{name}")) {
                    if (p) t.Whole(p->name, HIST_VILLAGER_NAME_LEN); else t.S("someone");
                    q += 6;
                } else {
                    char c[2] = { *q++, 0 };
                    if (c[0] != '\r' && c[0] != '\t') t.S(c);
                }
            }
            t.NL();
        }
        s = *e ? e + 1 : e;
    }
}

// ---- for Custom Events and More Events (vf2customevents_b200.dll), right after one of their events has happened:
// kind 0 a Popup Event, 1 an Email Event (More Events: a "Random Event" record, as a game event's, kept as the last
// event shown so Pick an Event's record after it names it), 2 a player's own Custom Event (a "Custom Event" record).
// The English title; the choice (0 A, 1 B ..., -1 none: the lines then hold each page's own "Choice:"); the person
// (household slot, -1 none: "Person:"); and the event's lines, each "Label: value" ('\n' apart, "{name}" the person),
// every effect it made as its popup said it ("Effect: Ann gains 5 happiness.", "Effect: (no effect)").
extern "C" __declspec(dllexport) void __cdecl B200History_AddedEventEx(int kind, const char *title, int choice, int slot,
                                                                     const char *lines) {
    if (!title || gInLoad || kind < 0 || kind > 2) return;
    const char *label = kind == 2 ? "Custom Event" : kind == 1 ? "Email Event" : "Popup Event";
    if (kind != 2) {
        Text e;
        e.Init(gEventTitle, sizeof(gEventTitle));
        if (title[0]) e.Name(title, sizeof(gEventTitle) - 1); else e.S("(no title)");
        gEventKind = label;
    }
    int save = CurrentSlot();
    if (!save) return;
    DailyFeatureAll(true);                // its effect lines tell each health and sickness it changed
    Person p;
    const unsigned char *v = AtHome(slot);
    if (v) Capture(v, p);
    Text t;
    if (!Begin(t)) return;
    t.S("  ").S(label).S(": ");
    if (title[0]) t.Name(title, 200); else t.S("(no title)");
    t.NL();
    if (v) t.S("  Person: ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    if (choice >= 0 && choice < 4) t.S("  Choice: ").S(choice == 0 ? "A" : choice == 1 ? "B" : choice == 2 ? "C" : "D").NL();
    NamedLines(t, lines, v ? &p : 0);
    Generation(t, Generations());
    Write(save, kind == 2 ? "Custom Event" : "Random Event", Body);
}

// ---- for the executable's Story / Cheat Upgrades and the other companions: one cheat the player used ("Cheat",
// the Virtual Villagers patcher's record for a cheat): the family member it was used on (household slot, -1 none),
// what it was, and its details (one "Detail:" line for each line of `detail`). Nothing without `what`.
extern "C" __declspec(dllexport) void __cdecl B200History_Cheat(int slot /* -1 none */, const wchar_t *what,
                                                                const wchar_t *detail) {
    int save = CurrentSlot();
    if (!save || gInLoad || !what || !what[0]) return;
    const unsigned char *v = AtHome(slot);
    if (v) DailyFeature(slot, true, false, 0, 0);       // its details tell what it changed: not the day's
    else DailyFeatureAll(true);
    Text t;
    if (!Begin(t)) return;
    if (v) {
        Person p;
        Capture(v, p);
        Self(t, p, "Age");
    }
    t.S("  Cheat: ").W(what, 400).NL();
    for (const wchar_t *s = detail; s && *s;) {
        const wchar_t *e = s;
        while (*e && *e != L'\n') ++e;
        bool any = false;
        for (const wchar_t *q = s; q < e && !any; ++q) any = *q != L'\r' && *q != L' ' && *q != L'\t';
        if (any) t.S("  Detail: ").W(s, (unsigned)(e - s)).NL();
        s = *e ? e + 1 : e;
    }
    Generation(t, Generations());
    Write(save, "Cheat", Body);
}

// ---- for Story / Cheat Upgrades' Set exact values (and the executable's other value cheats): a family member's
// age, health, happiness, energy and Fed (in that order, as the window shows them: age in years) before and after.
// A "Values changed" record with only the fields that changed ("Old age: 5", "New age: 6"); nothing when none did.
extern "C" __declspec(dllexport) void __cdecl B200History_Values(int slot, const wchar_t *how, const int oldv[5],
                                                                 const int newv[5]) {
    static const char *const kLabels[5] = { "age", "health", "happiness", "energy", "Fed" };
    int save = CurrentSlot();
    const unsigned char *v = AtHome(slot);
    if (!save || gInLoad || !v || !oldv || !newv) return;
    bool any = false;
    for (int f = 0; f < 5; ++f) any = any || oldv[f] != newv[f];
    if (!any) return;
    DailyFeature(slot, false, true, oldv[1], newv[1]);   // this record tells the health: not the day's
    Person p;
    Capture(v, p);
    Text t;
    if (!Begin(t)) return;
    t.S("  Name: ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    t.S("  Sex: ").S(SexWord(p.sex)).NL();
    t.S("  Head: ").I(p.head).NL();
    t.S("  Body: ").I(p.body).NL();
    for (int f = 0; f < 5; ++f) {
        if (oldv[f] == newv[f]) continue;
        t.S("  Old ").S(kLabels[f]).S(": ").I(oldv[f]).NL();
        t.S("  New ").S(kLabels[f]).S(": ").I(newv[f]).NL();
    }
    t.S("  How: ");
    if (how && how[0]) t.W(how, 200); else t.S("(unknown)");
    t.NL();
    Generation(t, Generations());
    Write(save, "Values changed", Body);
}

// ---- for Time Controls (vf2time_b200.dll): its Time Warp, right after the player said yes and it was paid. `who`:
// bit i, household slot i was queued; `ticks` the age units each gets; `cost` the dollars paid; `isFree` 1 with Free
// and Guaranteed Cheats. A "Time Warp" record; nothing when nobody was queued.
static void TimeWarpRecord(unsigned who, int ticks, int cost, int isFree, const char *changedBy) {
    int save = CurrentSlot();
    if (!save || gInLoad || !who || ticks <= 0) return;
    Text t;
    if (!Begin(t)) return;
    t.S("  Age added: ").U(Years(ticks)).S(Years(ticks) == 1 ? " year (" : " years (").I(ticks).S(" age units)").NL();
    t.S("  Cost: $").I(isFree ? 0 : cost < 0 ? 0 : cost);
    if (isFree) t.S(" (free: Free and Guaranteed Cheats)");
    t.NL();
    t.S("  Family members:");
    bool any = false;
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS && s < 32; ++s) {
        const unsigned char *v = (who >> s) & 1u ? AtHome(s) : 0;
        if (!v) continue;
        t.S(any ? ", " : " ").Whole((const char *)(v + HIST_VILLAGER_NAME), HIST_VILLAGER_NAME_LEN);
        any = true;
    }
    if (!any) t.S(" (none)");
    t.NL();
    if (changedBy && changedBy[0]) t.S("  Changed by: ").Name(changedBy, 120).NL();
    Generation(t, Generations());
    Write(save, "Time Warp", Body);
}

extern "C" __declspec(dllexport) void __cdecl B200History_TimeWarp(unsigned who, int ticks, int cost, int isFree) {
    TimeWarpRecord(who, ticks, cost, isFree, 0);
}

// The same record with what made it (area 1 spec, 2026-12-11): "Changed by: Time Warp", or "Changed by: Choose Time
// Skip Amount (years X to Y of N)" for a step of a time skip. Time Controls calls this one when it is there, else
// B200History_TimeWarp (an older Family History DLL), so both DLLs of any two releases work together.
extern "C" __declspec(dllexport) void __cdecl B200History_TimeWarpBy(unsigned who, int ticks, int cost, int isFree,
                                                                     const char *changedBy) {
    if (!gInLoad && changedBy && StartsWith(changedBy, "Choose Time Skip Amount"))
        DailySkipSet(CurrentSlot(), true);       // a step of a time skip (after a load, the first says it goes on)
    TimeWarpRecord(who, ticks, cost, isFree, changedBy);
}

// ---- for Time Controls' Choose Time Skip Amount (vf2time_b200.dll): a "Time Skip" record when it starts (its first
// step is given and paid: `ended` 0, "Years asked for" and "Cost") and when it ends (`ended` the plain sentence after
// "Ended: ", "finished." or "stopped early. <why>.": "Years asked for", "Years lived" and "Ended"). Area 1 spec,
// 2026-12-11: these replace the "Cheat" records the time skip wrote before.
extern "C" __declspec(dllexport) void __cdecl B200History_TimeSkip(int years, int cost, int lived, const char *ended) {
    int save = CurrentSlot();
    if (!save || gInLoad || years <= 0) return;
    DailySkipSet(save, ended == 0);       // no game day ends during a time skip: it is one Daily changes record
    Text t;
    if (!Begin(t)) return;
    t.S("  Years asked for: ").I(years).NL();
    if (!ended) {
        t.S("  Cost: $").I(cost < 0 ? 0 : cost).NL();
    } else {
        t.S("  Years lived: ").I(lived < 0 ? 0 : lived).NL();
        t.S("  Ended: ").Name(ended[0] ? ended : "finished.", 200).NL();
    }
    Generation(t, Generations());
    Write(save, "Time Skip", Body);
}

// ---- for the executable's All Children Collect Together, right after a child was dropped on a yard collectible and
// every other child got one copy: the dropped child (household slot), the item (the game's own number for it and its
// rarity: 0 common, 1 uncommon, 2 rare), `who` (bit i: household slot i got a copy), `firsts` (bit i: that copy was
// the first in the Collection) and the money the duplicates were sold for. A "Collected Together" record; nothing when
// nobody got a copy.
extern "C" __declspec(dllexport) void __cdecl B200History_CollectTogether(int slot, int kind, int rarity, unsigned who,
                                                                          unsigned firsts, int money) {
    int save = CurrentSlot();
    if (!save || gInLoad || !who) return;
    Text t;
    if (!Begin(t)) return;
    const unsigned char *v = AtHome(slot);
    if (v) {
        Person p;
        Capture(v, p);
        t.S("  Dropped on it: ").Whole(p.name, HIST_VILLAGER_NAME_LEN).NL();
    }
    t.S("  Item: collectible ").I(kind).S(rarity == 2 ? " (rare)" : rarity == 1 ? " (uncommon)" : " (common)").NL();
    t.S("  Children who got one:");
    bool any = false;
    for (int s = 0; s < (int)HIST_HOUSEHOLD_SLOTS && s < 32; ++s) {
        const unsigned char *c = (who >> s) & 1u ? AtHome(s) : 0;
        if (!c) continue;
        t.S(any ? ", " : " ").Whole((const char *)(c + HIST_VILLAGER_NAME), HIST_VILLAGER_NAME_LEN);
        if ((firsts >> s) & 1u) t.S(" (new in the Collection)");
        any = true;
    }
    if (!any) t.S(" (none)");
    t.NL();
    if (money > 0) t.S("  Duplicates sold for: $").I(money).NL();
    t.S("  How: All Children Collect Together").NL();
    Generation(t, Generations());
    Write(save, "Collected Together", Body);
}

// ---- for Last Names (vf2lastnames_b200.dll), right after it gave the family member in household slot `slot` a last
// name: where it came from ("The father", "The list of last names" ...). Written as "Last name from:" in that
// person's next record (LastNameLine).
extern "C" __declspec(dllexport) void __cdecl B200History_LastNameGiven(int slot, const char *rule) {
    const unsigned char *v = slot >= 0 && slot < (int)HIST_HOUSEHOLD_SLOTS ? Villager(slot) : 0;
    if (!v || !rule || !rule[0]) return;
    GivenLast &g = LastGiven[slot];
    Copy(g.name, v + HIST_VILLAGER_NAME, HIST_VILLAGER_NAME_LEN);
    g.name[HIST_VILLAGER_NAME_LEN] = 0;
    Text t;
    t.Init(g.from, sizeof(g.from));
    t.Name(rule, sizeof(g.from) - 1);
    g.valid = 1;
}

// ================================================================ the log, read for the other companions
// Every name the slot's log names a family member by (whole names, UTF-8), each once, '\n' after each: for Last
// Names' "names the family has ever used" (people the Family Tree's 30 records no longer hold). Returns the bytes.
static const char *const kPersonLabels[] = { "  Name: ", "  Child: ", "  Mother: ", "  Father: ", "  Family member: ",
                                             "  Married: ", "  Divorced: ", "  Parent: ", "  Parent (married in): ",
                                             "  Old name: ", "  New name: " };
struct NamesReader {
    char *out;
    unsigned cap, n;
    char value[kNameBytes];
    void Begin(const char *) {}
    void End() {}
    bool Has(const char *v, unsigned len) const {
        for (unsigned i = 0; i + len <= n; ++i) {
            if (i && out[i - 1] != '\n') continue;
            if (i + len < n && out[i + len] != '\n') continue;
            unsigned k = 0;
            while (k < len && out[i + k] == v[k]) ++k;
            if (k == len) return true;
        }
        return false;
    }
    void Line(const char *p) {
        for (const char *label : kPersonLabels) {
            if (!Value(p, label, value, kNameBytes)) continue;
            unsigned len = Length(value);
            if (!len || value[0] == '(' || Has(value, len) || n + len + 2 > cap) return;
            Copy(out + n, value, len);
            n += len;
            out[n++] = '\n';
            out[n] = 0;
            return;
        }
    }
};

extern "C" __declspec(dllexport) int __cdecl B200History_LoggedNames(char *out, int cap) {
    int save = CurrentSlot();
    if (!out || cap < 2) return 0;
    out[0] = 0;
    if (!save) return 0;
    static NamesReader r;
    r.out = out;
    r.cap = (unsigned)cap;
    r.n = 0;
    EachRecord(save, r);
    return (int)r.n;
}

// Whether the slot's log has a Birth record of `child` (a stored name) whose Mother or Father is `parent`: 1 yes, 0
// no (for More Events' "a child of the person's own", after the Family Tree has forgotten them).
struct ParentReader {
    const char *child, *parent;
    bool birth, isChild, isParent, found;
    char value[kNameBytes];
    void Begin(const char *kind) { birth = SameText(kind, "Birth", 16); isChild = isParent = false; }
    void Line(const char *p) {
        if (!birth) return;
        if (NameValue(p, "  Child: ", value)) isChild = SameText(value, child, kNameBytes);
        else if (NameValue(p, "  Mother: ", value) || NameValue(p, "  Father: ", value))
            isParent = isParent || SameText(value, parent, kNameBytes);
    }
    void End() { if (birth && isChild && isParent) found = true; }
};

extern "C" __declspec(dllexport) int __cdecl B200History_LoggedParent(const char *child, const char *parent) {
    int save = CurrentSlot();
    if (!save || !child || !parent || !child[0] || !parent[0]) return 0;
    static char c[kNameBytes], p[kNameBytes];
    Text t;
    t.Init(c, kNameBytes);
    t.Whole(child, 25);
    t.Init(p, kNameBytes);
    t.Whole(parent, 25);
    static ParentReader r;
    Zero(&r, sizeof(r));
    r.child = c;
    r.parent = p;
    EachRecord(save, r);
    return r.found ? 1 : 0;
}

// The spouse the slot's log last named for `stored` (a stored name): its last "Current spouse of <name>: <spouse>"
// line, the spouse's whole name in UTF-8 into `out`. Returns its length; 0 when the log names none or "(none)".
struct SpouseReader {
    const char *prefix;      // "  Current spouse of <name>: "
    unsigned len;
    char value[kNameBytes];
    bool any;
    void Begin(const char *) {}
    void End() {}
    void Line(const char *p) {
        unsigned k = 0;
        while (k < len && p[k] == prefix[k]) ++k;
        if (k < len) return;
        Value(p, prefix, value, kNameBytes);
        any = true;
    }
};

extern "C" __declspec(dllexport) int __cdecl B200History_LoggedSpouse(const char *stored, char *out, int cap) {
    int save = CurrentSlot();
    if (!out || cap < 2) return 0;
    out[0] = 0;
    if (!save || !stored || !stored[0]) return 0;
    static char prefix[kNameBytes + 32];
    Text t;
    t.Init(prefix, sizeof(prefix));
    t.S("  Current spouse of ").Whole(stored, 25).S(": ");
    static SpouseReader r;
    Zero(&r, sizeof(r));
    r.prefix = prefix;
    r.len = t.n;
    EachRecord(save, r);
    if (!r.any || !r.value[0] || r.value[0] == '(') return 0;
    t.Init(out, (unsigned)cap);
    t.S(r.value);
    return (int)t.n;
}

// An event's couple pregnancy, just before the event's Impregnate call (this DLL's hook in the chain): `how` (UTF-8;
// 0 or "" none) is the Conception's "How" line, `partner` the other parent's household slot, `partnerCarries` 1 when
// the carry roll gave the babies to the couple's partner instead of the villager the event named. LOGS ONLY: it
// stores these three for the next Impregnate call and nothing else, so it can never make anybody pregnant. The
// Conception names the partner as its Father (whatever the partner's sex) and says who carries; the babies' Birth
// records name the parents by their sex. A partner out of range is not used; a call that does not pass the partner's
// head and body is not the one told for: the whole note is forgotten and that conception is logged as any other.
// `how` is cut to 127 bytes at a character's start. Forgotten after that call and at a load.
extern "C" __declspec(dllexport) void __cdecl B200History_ConceptionNote(const char *how, int partner, int partnerCarries) {
    ForgetConceptionNote();
    if (how) {
        unsigned n = 0;
        while (how[n] && n + 1 < sizeof(gConceptionHow)) ++n;
        if (how[n])                        // cut short: at a character's first byte, never inside a character
            while (n && ((unsigned char)how[n] & 0xC0) == 0x80) --n;
        Copy(gConceptionHow, how, n);
        gConceptionHow[n] = 0;
    }
    gConceptionPartner = partner >= 0 && partner < (int)HIST_HOUSEHOLD_SLOTS ? partner : -1;
    gPartnerCarries = gConceptionPartner >= 0 && partnerCarries != 0;
}

// The father this DLL found for the conception under way (B200History's Impregnate hook, while the game's Impregnate
// runs: Last Names gives the babies their last names inside it): his household slot, or -1 (no conception under way,
// another mother, or no father found).
extern "C" __declspec(dllexport) int __cdecl B200History_ConceivingFather(int motherSlot) {
    return gConceiving && motherSlot >= 0 && motherSlot == gConceivingMother ? gConceivingFather : -1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200HISTORY_TEST
// Family Statistics without its DLL: a stand-in receives what StatisticsAfterSave hands over, so the emulator sees the
// family this DLL reads from the game (who is at home, their fingerprints, ages and whole names).
static int TestStatsCalls;
static FsLive TestStatsLive;
static FsPerson TestStatsPeople[HIST_HOUSEHOLD_SLOTS];
static char TestStatsRoot[kHistPathCap], TestStatsFamily[256];
static int __cdecl TestStatsStandIn(const char *root, const FsLive *live) {
    ++TestStatsCalls;
    TestStatsLive = *live;
    Text t;
    t.Init(TestStatsRoot, sizeof(TestStatsRoot));
    t.S(root);
    t.Init(TestStatsFamily, sizeof(TestStatsFamily));
    t.S(live->family);
    for (int i = 0; i < live->count && i < (int)HIST_HOUSEHOLD_SLOTS; ++i) TestStatsPeople[i] = live->people[i];
    return 1;
}
// on: the stand-in is the Family Statistics DLL (the next plan chains the Save slot); off: no Family Statistics.
extern "C" __declspec(dllexport) void __cdecl B200History_TestStatistics(int on) {
    StatsAfterSave = on ? (FsAfterSaveFn)&TestStatsStandIn : 0;
}
// What a save of `slot` hands over: [calls, game, save slot, generation, count, root, family, people, person size].
extern "C" __declspec(dllexport) void __cdecl B200History_TestStatisticsSave(int slot, unsigned *out) {
    StatisticsAfterSave(slot);
    out[0] = (unsigned)TestStatsCalls; out[1] = (unsigned)TestStatsLive.game; out[2] = (unsigned)TestStatsLive.saveSlot;
    out[3] = (unsigned)TestStatsLive.generation; out[4] = (unsigned)TestStatsLive.count;
    out[5] = (unsigned)TestStatsRoot; out[6] = (unsigned)TestStatsFamily; out[7] = (unsigned)TestStatsPeople;
    out[8] = sizeof(FsPerson);
}
extern "C" __declspec(dllexport) unsigned __cdecl B200History_TestScanAddress() { return (unsigned)&ScanPattern; }
extern "C" __declspec(dllexport) void __cdecl B200History_TestSetModule(unsigned module) { ThisModule = (HMODULE)module; }
extern "C" __declspec(dllexport) void __cdecl B200History_TestSites(unsigned *out) {
    for (unsigned i = 0; i < HIST_SITE_COUNT; ++i) out[i] = Sites[i];
}
// The whole names read so far are forgotten (the Names files are read again on the next record).
extern "C" __declspec(dllexport) void __cdecl B200History_TestForgetNames() { ForgetWhole(0); }
// The record buffers: [Line, Body, kRecordBytes, the Pending lines buffers (8)] (made now when not yet).
extern "C" __declspec(dllexport) void __cdecl B200History_TestBuffers(unsigned *out) {
    EnsureBuffers();
    out[0] = (unsigned)Line; out[1] = (unsigned)Body; out[2] = kRecordBytes;
    for (unsigned i = 0; i < 8; ++i) out[3 + i] = (unsigned)Waiting[i].lines;
}
// Plans without writing. out: [status, count, then per write: va, len, data, bytes0..3, byte4].
extern "C" __declspec(dllexport) int __cdecl B200History_TestPlan(int enabled, unsigned *out) {
    static Plan plan;
    int built = BuildPlan(enabled != 0, plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 5 + 0] = plan.writes[i].va;
        out[2 + i * 5 + 1] = plan.writes[i].len;
        out[2 + i * 5 + 2] = plan.writes[i].data ? 1u : 0u;
        out[2 + i * 5 + 3] = *(unsigned *)plan.writes[i].bytes;
        out[2 + i * 5 + 4] = plan.writes[i].bytes[4];
    }
    if (built > 0) {
        DWORD old = 0;
        VirtualProtect(Trampolines, sizeof(Trampolines), PAGE_EXECUTE_READWRITE, &old);
        ClearSession();
    }
    return built;
}
#endif
