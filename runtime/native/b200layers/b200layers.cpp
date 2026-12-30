// vf2layers_b200.dll -- "Furniture Layering", the companion DLL for the B200 Virtual Families 2 executable. One
// feature, one DLL: nothing else is installed here.
//
// The owner (2026-12-07): "and allow layering of furniture in vf2!!! (i want to be able to show things above/below
// other furniture!!!)" and "both these patches default on in owners defaults and defaults".
//
// The stock game (runtime/b200_layers_sites.py has every step; tests/test_b200_furniture_layering.py runs the game's
// own code): CFurnitureManager::Draw(bool) gives the scene each piece of furniture in view with
// CSceneManager::AddElement(9, index, priority, y); the scene draws everything of the frame in the order of the key
// (priority << 16) + y. So the piece lower on the screen is always drawn in front, and the player cannot change it.
//
// What this DLL does:
//   * the AddElement call of Draw(bool) goes to LayerStub, which adds the piece's own step to that key (a piece with
//     no step keeps the game's own key, exactly);
//   * while a piece is in the hand or selected (the Decorate tab), Page Up puts it in front of the next piece whose
//     picture overlaps its own, Page Down behind the next one, Home in front of all of them, End behind all of them,
//     and Insert gives it back the game's own order. Each key gives the smallest step that does it, so the piece moves
//     past the pieces it touches and no further. Only while the game's window is the one in front;
//   * the game's own hint line (CDealerSay, the line the Decorate tab's own messages use, in the game's font) names
//     the keys when a piece is picked up or selected (only while the game is not saying something of its own) and
//     says what each key did;
//   * the steps are kept beside the save in "<save folder>\Virtual Families 2 Patcher Data\Furniture Layers\<save
//     file>.dat", never in the save: versioned and checksummed, written after theGameState::Save (a temp file, then a
//     replace), and used after a load for each piece the file describes exactly (its place in the list, item, x, y
//     and orientation, as the game's LoadState gives them back). The game's own backup of the previous save (slot +
//     20) gets the previous file the same way. A damaged file is moved aside, a file another program holds is never
//     replaced or moved, and a save with no file has every piece in the game's own order. These are the Scrollable
//     Item Slots file's rules. The save loads in the unpatched game, which draws every piece in its own order.
//
// The B200 executable is RELOCATED (DYNAMICBASE) and each of the 32 matrix variants links to different addresses, so
// this DLL holds NO game address: b200layers_sites.h (generated and proved by runtime/tools/gen_b200_layers_sites.py)
// holds pinned runs with wildcards, and Resolve() finds every one in the live image exactly once and derives each
// address from where they were found. vf2outfits_b200.dll (Fix Vanilla Game Bugs) loads this DLL when the patcher
// put it beside it (the setting is on) and calls B200Layers_Startup(). All or nothing: resolve -> plan -> apply.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200layers_sites.h"
#include "../common/save_layout.h"   // where a save's file is read and written (the one native router)

// ---------------------------------------------------------------- status
// writeMask: bit i set while write i (the call, then the two vtable slots) is in the game; protectMask: bit i set when
// the page protection around write i could not be put back. steps: pieces with a step now; keys: key presses that
// changed a step; lastLoad (0 none, 1 the file of this save, 2 the backup's file, 3 the file of this save changed by
// a tool (its pieces checked one by one), 4 nothing to use, 5 a damaged file moved aside, 6 file shut (in use: left
// as it is), 7 a damaged file that could not be moved aside); applied: steps the last load gave back; lastSave (0
// none, 1 written, 2 nothing to write, 3 write failed, 4 a file was shut or could not be moved aside: nothing
// written).
struct LayersStatus {
    unsigned magic, version, resolved, installed, writeMask, protectMask, steps, keys, lastLoad, applied, lastSave;
};
extern "C" __declspec(dllexport) volatile LayersStatus B200Layers_Status = {
    LY_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

static unsigned Sites[LY_SITE_COUNT];
#define SITE(name) (Sites[LY_SITE_##name])
static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];

static void Copy(void *dst, const void *src, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const volatile unsigned char *s = (const volatile unsigned char *)src;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}

static void Zero(void *dst, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    for (unsigned i = 0; i < n; ++i) d[i] = 0;
}

// ---------------------------------------------------------------- log
// vf2layers.log beside the DLL: what this launch installed, and one line per load and save that used or wrote a
// file. Not in the emulator test build.
#ifdef B200LAYERS_TEST
// the last log line asked for (B200Layers_TestLastLog): the emulator test build writes no file
static const char *TestLogFormat, *TestLogText;
static unsigned TestLogA, TestLogB;
static void Log(const char *fmt, unsigned a = 0, unsigned b = 0, const char *text = 0) {
    TestLogFormat = fmt;
    TestLogA = a;
    TestLogB = b;
    TestLogText = text;
}
#else
static bool LogStarted;

static unsigned AppendNumber(char *out, unsigned n, unsigned cap, unsigned v) {
    char digits[12];
    unsigned k = 0;
    do { digits[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
    while (k && n + 1 < cap) out[n++] = digits[--k];
    return n;
}

// fmt: %u = a, then b; %s = text.
static void Log(const char *fmt, unsigned a = 0, unsigned b = 0, const char *text = 0) {
    if (!Folder[0]) return;                                    // the DLL's own folder is not known: no log
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 16 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *name = L"vf2layers.log";
    for (unsigned i = 0; name[i]; ++i) path[n++] = name[i];
    path[n] = 0;
    char line[800];
    unsigned len = 0, which = 0;
    for (const char *f = fmt; *f && len + 2 < sizeof(line); ++f) {
        if (f[0] == '%' && f[1] == 'u') { len = AppendNumber(line, len, sizeof(line), which++ ? b : a); ++f; }
        else if (f[0] == '%' && f[1] == 's') {
            for (const char *t = text; t && *t && len + 3 < sizeof(line); ++t) line[len++] = *t;
            ++f;
        }
        else line[len++] = *f;
    }
    line[len++] = '\r';
    line[len++] = '\n';
    HANDLE h = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    DWORD written = 0;
    WriteFile(h, line, len, &written, 0);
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

static const unsigned kPinCount = sizeof(LY_PINS) / sizeof(LY_PINS[0]);
static unsigned PinAt[kPinCount];

static unsigned CallTarget(unsigned at) {
    if (*(const unsigned char *)at != 0xE8) return 0;
    return at + 5 + *(const unsigned *)(at + 1);
}

static bool Resolve() {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    for (unsigned i = 0; i < kPinCount; ++i) {
        const LYPin &pin = LY_PINS[i];
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) { Log("a pin was not found exactly once"); return false; }
        PinAt[i] = at;
    }
    bool have[LY_SITE_COUNT];
    for (unsigned i = 0; i < LY_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(LY_EVIDENCE) / sizeof(LY_EVIDENCE[0]); ++e) {
        const LYEvidence &ev = LY_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : ev.kind == 'C' ? CallTarget(at) : ev.kind == 'G' ? *(const unsigned *)at : 0;
        if (!v || !InImage(v)) return false;
        if (have[ev.site] && Sites[ev.site] != v) { Log("site %u: derivations disagree", ev.site); return false; }
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < LY_SITE_COUNT; ++i) if (!have[i]) return false;
    return true;
}

// ================================================================ the game
typedef bool (__thiscall *IsPetFn)(void *manager, int item);
typedef unsigned char *(__cdecl *LookupFn)(int item);
typedef void *(__cdecl *GraphicsGetFn)();
typedef void *(__thiscall *ImageGridFn)(void *graphics, int image);
typedef void (__thiscall *CellRectFn)(void *grid, int cell, int *rect);
typedef void *(__cdecl *GameStateGetFn)();
typedef unsigned (__thiscall *SecondsFn)(void *state);
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);

static GameStateSlotFn NextSave;
static GameStateSlotFn NextLoad;
static unsigned AddElement;                     // CSceneManager::AddElement (the stub jumps there)

static int I32(const void *p, unsigned off) { return *(const int *)((const unsigned char *)p + off); }
static unsigned char *Record(unsigned char *manager, int index) {
    return manager + LY_FM_RECORDS + (unsigned)index * LY_FM_RECORD_SIZE;
}
static int Count(const unsigned char *manager) { return I32(manager, LY_FM_COUNT); }

// ================================================================ the steps
// One per piece with a step: its id (+4) and item; the step is added to the piece's key.
struct Step { int id; int item; int step; };
static Step Steps[LY_FM_MAX_RECORDS];
static unsigned StepCount;

// Every frame asks each piece's step: an index of Steps by (id, item), open addressing (twice as many slots as there
// can be steps), made again only after Steps changed. A slot holds a place in Steps + 1, 0 = empty.
static const unsigned kStepSlots = 2 * LY_FM_MAX_RECORDS;
static unsigned short StepSlots[kStepSlots];
static bool StepIndexStale = true;

static unsigned StepSlot(int id, int item) {
    return (((unsigned)id * 0x9E3779B1u) ^ ((unsigned)item * 0x85EBCA77u)) % kStepSlots;
}

static void IndexSteps() {
    for (unsigned s = 0; s < kStepSlots; ++s) StepSlots[s] = 0;
    for (unsigned i = 0; i < StepCount; ++i) {
        unsigned s = StepSlot(Steps[i].id, Steps[i].item);
        while (StepSlots[s]) s = (s + 1) % kStepSlots;
        StepSlots[s] = (unsigned short)(i + 1);
    }
    StepIndexStale = false;
}

static int FindStep(int id, int item) {
    if (!StepCount) return 0;
    if (StepIndexStale) IndexSteps();
    for (unsigned s = StepSlot(id, item); StepSlots[s]; s = (s + 1) % kStepSlots) {
        const Step &st = Steps[StepSlots[s] - 1];
        if (st.id == id && st.item == item) return st.step;
    }
    return 0;
}

// The index is made again only when a step is added or removed (a new step for one already listed keeps its place).
static void SetStep(int id, int item, int step) {
    for (unsigned i = 0; i < StepCount; ++i) {
        if (Steps[i].id != id || Steps[i].item != item) continue;
        if (step) Steps[i].step = step;
        else { Steps[i] = Steps[--StepCount]; StepIndexStale = true; }
        B200Layers_Status.steps = StepCount;
        return;
    }
    if (step && StepCount < LY_FM_MAX_RECORDS) {
        Steps[StepCount].id = id;
        Steps[StepCount].item = item;
        Steps[StepCount].step = step;
        ++StepCount;
        StepIndexStale = true;
    }
    B200Layers_Status.steps = StepCount;
}

static void ClearSteps() { StepCount = 0; StepIndexStale = true; B200Layers_Status.steps = 0; }

// A load's records, given to the pieces at the next frame (the furniture is loaded by then).
struct LayerRecord { int place, item, x, y, orientation, step; };
static LayerRecord Pending[LY_FM_MAX_RECORDS];
static unsigned PendingCount;
static bool PendingActive;

// The y the game's LoadState gives a piece back: a piece in the world higher than 74h comes back at 74h.
static const int kLoadTop = 0x74;
static int LoadedY(const unsigned char *rec) {
    int y = I32(rec, LY_REC_Y);
    return (I32(rec, LY_REC_FLAGS) & 1) && y < kLoadTop ? kLoadTop : y;
}

static void ApplyPending(unsigned char *manager) {
    if (!PendingActive) return;
    PendingActive = false;
    unsigned applied = 0;
    int count = Count(manager);
    for (unsigned r = 0; r < PendingCount; ++r) {
        const LayerRecord &p = Pending[r];
        if (p.place < 0 || p.place >= count) continue;
        const unsigned char *rec = Record(manager, p.place);
        if (I32(rec, LY_REC_ITEM) != p.item || I32(rec, LY_REC_X) != p.x || LoadedY(rec) != p.y
            || I32(rec, LY_REC_ORIENTATION) != p.orientation || FindStep(I32(rec, LY_REC_ID), p.item)) continue;
        SetStep(I32(rec, LY_REC_ID), p.item, p.step);
        ++applied;
    }
    B200Layers_Status.applied = applied;
}

// ================================================================ the hint line
static unsigned char *Say() { return (unsigned char *)SITE(DEALER_SAY); }
static unsigned Now() { return ((SecondsFn)SITE(GET_SECONDS))(((GameStateGetFn)SITE(GS_GET))()); }

// The game says nothing now (its line is empty or its time is over).
static bool LineFree() {
    return !Say()[0] || Now() >= *(const unsigned *)(Say() + LY_SAY_TIMER);
}

// What CDealerSay::Say does with a line: at most 0FFh bytes, then the timer.
static void SayLine(const char *text) {
    unsigned char *say = Say();
    unsigned n = 0;
    while (text[n] && n < LY_SAY_LINE_BYTES) { say[n] = (unsigned char)text[n]; ++n; }
    say[n] = 0;
    *(unsigned *)(say + LY_SAY_TIMER) = Now() + LY_SAY_SECONDS;
}


// The hints are asked of the Translations DLL (vf2tr_b200.dll) by their English (TRA marks each; the translations
// template lists them: runtime/tools/gen_vf2_patch_strings.py). Without it, or with no translation, the English.
typedef const char *(__cdecl *TrTextAFn)(const char *, int);
static const char *TrTextA(const char *english, int room) {
    HMODULE module = GetModuleHandleW(L"vf2tr_b200.dll");
    TrTextAFn fn = module ? (TrTextAFn)GetProcAddress(module, "B200Tr_TextA") : 0;
    const char *shown = fn ? fn(english, room) : english;
    return shown ? shown : english;
}
#define TRA(text, room) TrTextA(text, room)

// ================================================================ the pieces
struct Piece { int key, base, id, item; int rect[4]; };

// A piece as the scene sees it: its key (with its step) and its picture's rectangle where Draw(int) puts it. False
// for a pet or a piece not in the world (unless `any`).
static bool PieceAt(unsigned char *manager, int index, bool any, Piece *out) {
    unsigned char *rec = Record(manager, index);
    if (!any && !(I32(rec, LY_REC_FLAGS) & 1)) return false;
    int item = I32(rec, LY_REC_ITEM);
    if (((IsPetFn)SITE(IS_PET))(manager, item)) return false;
    const unsigned char *info = ((LookupFn)SITE(LOOKUP_INFO))(item);
    if (!info) return false;
    int x = I32(rec, LY_REC_X), y = I32(rec, LY_REC_Y), orientation = I32(rec, LY_REC_ORIENTATION);
    out->item = item;
    out->id = I32(rec, LY_REC_ID);
    out->base = (int)(((unsigned)I32(info, LY_INFO_PRIORITY) << LY_KEY_SHIFT) + (unsigned)y);
    out->key = out->base + FindStep(out->id, item);
    if (I32(info, LY_INFO_FMAP_COUNT)) {
        int o = orientation >= 0 && orientation < (int)LY_ORIENTATIONS ? orientation : 0;
        const unsigned char *block = *(const unsigned char *const *)(info + LY_INFO_BLOCKS + (unsigned)o * 4);
        if (block) {
            x += I32(block, 0) % (int)LY_GRID - (int)LY_GRID;
            y += I32(block, 4) % (int)LY_GRID - (int)LY_GRID;
        }
    }
    int cell[4] = { 0, 0, 0, 0 };
    void *grid = ((ImageGridFn)SITE(GET_IMAGE_GRID))(((GraphicsGetFn)SITE(GRAPHICS_GET))(), I32(info, LY_INFO_IMAGE));
    if (!grid) return false;
    ((CellRectFn)SITE(GET_CELL_RECT))(grid, orientation, cell);
    out->rect[0] = x;
    out->rect[1] = y;
    out->rect[2] = x + (cell[2] - cell[0]);
    out->rect[3] = y + (cell[3] - cell[1]);
    return true;
}

static bool Overlap(const int *a, const int *b) {
    return a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
}

enum { KEY_FORWARD, KEY_BACKWARD, KEY_FRONT, KEY_BACK, KEY_RESET, KEY_COUNT };
static const int kKeys[KEY_COUNT] = { LY_KEY_FORWARD, LY_KEY_BACKWARD, LY_KEY_FRONT, LY_KEY_BACK, LY_KEY_RESET };

// Drawn after the target: a larger key, or the same key later in the list (the scene's sort keeps the list's order).
static bool After(const Piece &q, int j, const Piece &t, int target) {
    return q.key > t.key || (q.key == t.key && j > target);
}

static void Act(unsigned char *manager, int target, int key) {
    Piece t;
    if (!PieceAt(manager, target, true, &t)) return;
    if (key == KEY_RESET) {
        SetStep(t.id, t.item, 0);
        ++B200Layers_Status.keys;
        SayLine(TRA("Back to the game's own order.", 56));
        return;
    }
    bool overlaps = false, haveAfter = false, haveBefore = false;
    int nextAfter = 0, nextAfterIndex = 0, nextBefore = 0, nextBeforeIndex = 0, high = 0, low = 0;
    int count = Count(manager);
    for (int j = 0; j < count; ++j) {
        Piece q;
        if (j == target || !PieceAt(manager, j, false, &q) || !Overlap(t.rect, q.rect)) continue;
        if (!overlaps) { high = low = q.key; }
        overlaps = true;
        if (q.key > high) high = q.key;
        if (q.key < low) low = q.key;
        if (After(q, j, t, target)) {
            if (!haveAfter || q.key < nextAfter || (q.key == nextAfter && j < nextAfterIndex)) {
                nextAfter = q.key; nextAfterIndex = j;
            }
            haveAfter = true;
        } else {
            if (!haveBefore || q.key > nextBefore || (q.key == nextBefore && j > nextBeforeIndex)) {
                nextBefore = q.key; nextBeforeIndex = j;
            }
            haveBefore = true;
        }
    }
    if (!overlaps) { SayLine(TRA("Nothing else touches it here.", 56)); return; }
    int want = t.key;
    const char *said = 0;
    switch (key) {
    case KEY_FORWARD:
        if (!haveAfter) { SayLine(TRA("Already in front.", 56)); return; }
        want = nextAfter + 1;
        said = TRA("In front of the next piece.", 56);
        break;
    case KEY_BACKWARD:
        if (!haveBefore) { SayLine(TRA("Already behind.", 56)); return; }
        want = nextBefore - 1;
        said = TRA("Behind the next piece.", 56);
        break;
    case KEY_FRONT:
        if (!haveAfter) { SayLine(TRA("Already in front.", 56)); return; }
        want = high + 1;
        said = TRA("In front of everything it touches.", 56);
        break;
    case KEY_BACK:
        if (!haveBefore) { SayLine(TRA("Already behind.", 56)); return; }
        want = low - 1;
        said = TRA("Behind everything it touches.", 56);
        break;
    default: return;
    }
    int step = want - t.base;
    if (step > (int)LY_STEP_LIMIT || step < -(int)LY_STEP_LIMIT) return;
    SetStep(t.id, t.item, step);
    ++B200Layers_Status.keys;
    SayLine(said);
}

// The piece the keys move: the one in the hand, else the selected one; -1 for none.
static int Target(const unsigned char *manager) {
    int count = Count(manager);
    int held = I32(manager, LY_FM_HELD), selected = I32(manager, LY_FM_SELECTED);
    if (manager[LY_FM_HOLDING] && held >= 0 && held < count) return held;
    if (manager[LY_FM_SELECT_MODE] && selected >= 0 && selected < count) return selected;
    return -1;
}

#ifdef B200LAYERS_TEST
static int TestKeys[KEY_COUNT];                 // the test build's keyboard
static bool GameInFront() { return true; }
static bool KeyDown(unsigned k) { return TestKeys[k] != 0; }
#else
static bool GameInFront() {
    HWND front = GetForegroundWindow();
    DWORD process = 0;
    if (!front) return false;
    GetWindowThreadProcessId(front, &process);
    return process == GetCurrentProcessId();
}
static bool KeyDown(unsigned k) { return (GetAsyncKeyState(kKeys[k]) & 0x8000) != 0; }
#endif

static bool WasDown[KEY_COUNT];
static int LastTarget = -1;
static const int kNoIndex = (int)(~0u >> 1);           // more than any place in the list
static int LastIndex = kNoIndex;
static int LastNextId;
static unsigned char *Manager;
static unsigned long long ShutHash;     // the save a file found shut was loaded with, ShutSize bytes long
static unsigned ShutSize;               // (0: not known, or a new family since)

// Once per frame (the first piece of Draw(bool)'s loop): a new family forgets every step, a load's steps are given
// to their pieces, then the keys.
static void NewFrame(unsigned char *manager) {
    Manager = manager;
    int nextId = I32(manager, LY_FM_NEXT_ID);
    if (nextId < LastNextId && !PendingActive) {                  // the ids start again: a new family
        ClearSteps();
        ShutSize = 0;
    }
    LastNextId = nextId;
    ApplyPending(manager);
    int target = Target(manager);
    bool front = GameInFront();
    for (unsigned k = 0; k < KEY_COUNT; ++k) {
        bool down = front && KeyDown(k);
        bool pressed = down && !WasDown[k];
        WasDown[k] = down;
        if (pressed && target >= 0) Act(manager, target, (int)k);
    }
    if (target != LastTarget) {
        LastTarget = target;
        if (target >= 0 && LineFree()) SayLine(TRA("Page Up/Down: in front of or behind. Home/End: all.", 56));
    }
}

// The key AddElement gets for piece `index`: the game's own (priority << 16) + y, plus the piece's step.
extern "C" int __cdecl LayerKey(unsigned char *manager, int index, int priority, int y) {
    int key = (int)(((unsigned)priority << LY_KEY_SHIFT) + (unsigned)y);
    if (!manager || index < 0 || index >= Count(manager)) return key;
    if (index <= LastIndex) NewFrame(manager);
    LastIndex = index;
    const unsigned char *rec = Record(manager, index);
    int step = FindStep(I32(rec, LY_REC_ID), I32(rec, LY_REC_ITEM));
    if (!step) return key;
    // Draw(bool) raises the selected piece (not in the hand) to priority 6, over everything; a piece with a layer of
    // its own is shown in that layer instead, so the player sees what the keys did while it is still selected.
    if (priority == (int)LY_SELECTED_PRIORITY) {
        const unsigned char *info = ((LookupFn)SITE(LOOKUP_INFO))(I32(rec, LY_REC_ITEM));
        if (info) key = (int)(((unsigned)I32(info, LY_INFO_PRIORITY) << LY_KEY_SHIFT) + (unsigned)y);
    }
    return key + step;
}

// The AddElement(9, index, priority, y) call of Draw(bool) (esi: the manager): the key becomes LayerKey's; the
// priority and y given on are its high and low halves, so AddElement's (priority << 16) + y is that key.
__declspec(naked) static void LayerStub() {
    __asm {
        push ecx
        push dword ptr [esp + 14h]
        push dword ptr [esp + 14h]
        push dword ptr [esp + 14h]
        push esi
        call LayerKey
        add esp, 10h
        pop ecx
        mov edx, eax
        sar edx, 10h
        and eax, 0FFFFh
        mov dword ptr [esp + 0Ch], edx
        mov dword ptr [esp + 10h], eax
        jmp dword ptr [AddElement]
    }
}

// ================================================================ the sidecar
// Little-endian, all fields 32-bit unless said otherwise:
//   0  "VF2LAYER"          8  version (1)       12 "VF2B200\0"        20 file size
//   24 save file FNV-1a 64 (8)                 32 save file size     36 the count of records
//   40 the records, 24 bytes each: the piece's place in the list, item, x, y (as LoadState gives it back),
//      orientation, step (not 0)
//   then the FNV-1a 64 of every byte before it (8).
static const unsigned kRecords = LY_SIDECAR_HEADER;
static const unsigned kMaxFileSize = kRecords + LY_FM_MAX_RECORDS * LY_SIDECAR_RECORD + 8;
static unsigned char FileBuffer[kMaxFileSize];
static unsigned char ReadBuffer[0x10000];

struct Sidecar {
    unsigned long long saveHash;
    unsigned saveSize;
    unsigned count;
    LayerRecord records[LY_FM_MAX_RECORDS];
};
static Sidecar Loaded;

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

enum { FILE_MISSING = 0, FILE_OK = 1, FILE_DAMAGED = -1, FILE_SHUT = -2, FILE_FOREIGN = -3 };

static const unsigned kOpenTries = 5;          // about a second in all
static const DWORD kOpenWaitMs[4] = { 10, 40, 200, 750 };   // about a second in all, as before; a short hold waits 10 ms, not 250

static bool Transient(DWORD e) {
    return e == ERROR_SHARING_VIOLATION || e == ERROR_LOCK_VIOLATION || e == ERROR_ACCESS_DENIED;
}

static HANDLE OpenForRead(const char *path, DWORD *error) {
    for (unsigned k = 0;; ++k) {
        HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL,
                                       0);
        if (h != INVALID_HANDLE_VALUE) { *error = 0; return h; }
        DWORD e = GetLastError();
        if (!Transient(e) || k + 1 >= kOpenTries) { *error = e; return h; }
        Sleep(kOpenWaitMs[k]);
    }
}

static int OpenFailure(DWORD e) {
    return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? FILE_MISSING : FILE_SHUT;
}

static int HashFile(const char *path, unsigned long long *hash, unsigned *size) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    unsigned long long v = kFnvBasis;
    unsigned total = 0;
    int r = FILE_OK;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, ReadBuffer, sizeof(ReadBuffer), &got, 0)) { r = FILE_SHUT; break; }
        if (!got) break;
        v = Fnv(v, ReadBuffer, got);
        total += got;
    }
    CloseHandle(h);
    *hash = v;
    *size = total;
    return r;
}

// Every path buffer of the file: the router's own (../common/save_layout.h), so its deepest place fits; a path
// past MAX_PATH (a deep save folder) is read and written by its long form (../common/long_path.h).
static const unsigned kSidecarPathCap = VF2_LAYOUT_CAP;

// The Windows error of the last write or set-aside that failed (logged with it: nothing fails silently).
// a failed write: WriteError its Windows error, read at once; 0 a short write (WriteDone of WriteSize bytes)
static DWORD WriteError, WriteDone, WriteSize, AsideError;

static unsigned Length(const char *s) { unsigned n = 0; while (s[n]) ++n; return n; }

// The file of the save the game uses for `slot`, where the router says it is read and written
// (../common/save_layout.h): <save folder>\Virtual Families 2 Patcher Data\Furniture Layers\<save file name>.dat,
// or the same name in the save's own Virtual Families 2 Patcher\Save <S>\Data\Furniture Layers. `folder`
// (optional) receives the folder it is in; `link` (optional, kSidecarPathCap) the link that kept it out of the
// save's own folder.
static bool SidecarPath(void *state, int slot, char *out, unsigned cap, char *saveOut, char *folder,
                        char *link = 0) {
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[LY_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save) return false;
    unsigned n = Length(save);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    if (saveOut) Copy(saveOut, save, n + 1);
    if (!vf2_layout_place(save, VF2_KIND_FURNITURE_LAYERS, out, cap, 0, link, link ? kSidecarPathCap : 0)) return false;
    if (folder) {
        unsigned cut = Length(out);
        while (cut > 0 && out[cut - 1] != '\\') --cut;
        if (cut < 2) return false;
        Copy(folder, out, cut - 1);
        folder[cut - 1] = 0;
    }
    return true;
}

// A link kept the file out of the save's own folder: the writer says where it went (save_layout.h).
static void LogLink(const char *link, const char *written) {
    char note[2 * kSidecarPathCap + 64];
    Log("%s", 0, 0, vf2_layout_link_note(link, written, note, sizeof(note)));
}

// An unreadable file that could not be set aside: the file, Windows' error, and that it was kept where it is
// (save_layout.h). Never silent.
static void LogAside(const char *path, DWORD error) {
    char note[VF2_LAYOUT_ASIDE_NOTE];
    Log("%s", 0, 0, vf2_layout_aside_note(path, error, note, sizeof(note)));
}

static void EnsureFolders(const char *layers) {
    char path[kSidecarPathCap];
    unsigned n = Length(layers);
    if (n + 1 >= kSidecarPathCap) return;
    Copy(path, layers, n + 1);
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != '\\') --cut;
    if (cut > 1) {
        path[cut - 1] = 0;
        vf2_long_CreateDirectory(path, 0);   // the Patcher Data folder, or the save's own Data (an existing one is fine)
        path[cut - 1] = '\\';
    }
    vf2_long_CreateDirectory(path, 0);
}

static bool StepOk(int step) { return step != 0 && step <= (int)LY_STEP_LIMIT && step >= -(int)LY_STEP_LIMIT; }

// FILE_OK (read and valid), FILE_MISSING, FILE_DAMAGED (opened, failed validation) or FILE_SHUT.
static int ReadSidecar(const char *path, Sidecar *out) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    DWORD got = 0;
    BOOL ok = ReadFile(h, FileBuffer, kMaxFileSize, &got, 0);
    DWORD more = 0;
    unsigned char extra[1];
    BOOL okMore = TRUE;
    if (ok && got == kMaxFileSize) okMore = ReadFile(h, extra, 1, &more, 0);
    CloseHandle(h);
    if (!ok || !okMore) return FILE_SHUT;
    if (more || got < kRecords + 8) return FILE_DAMAGED;
    static const unsigned char magic[8] = { 'V', 'F', '2', 'L', 'A', 'Y', 'E', 'R' };
    static const unsigned char tag[8] = { 'V', 'F', '2', 'B', '2', '0', '0', 0 };
    for (unsigned k = 0; k < 8; ++k) if (FileBuffer[k] != magic[k] || FileBuffer[12 + k] != tag[k]) return FILE_DAMAGED;
    unsigned count = Get32(FileBuffer + 36);
    if (Get32(FileBuffer + 8) != LY_SIDECAR_VERSION || Get32(FileBuffer + 20) != got || count > LY_FM_MAX_RECORDS
        || got != kRecords + count * LY_SIDECAR_RECORD + 8)
        return FILE_DAMAGED;
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, got - 8);
    if (Get32(FileBuffer + got - 8) != (unsigned)sum || Get32(FileBuffer + got - 4) != (unsigned)(sum >> 32))
        return FILE_DAMAGED;
    out->saveHash = Get32(FileBuffer + 24) | ((unsigned long long)Get32(FileBuffer + 28) << 32);
    out->saveSize = Get32(FileBuffer + 32);
    out->count = count;
    static bool seen[LY_FM_MAX_RECORDS];
    for (unsigned p = 0; p < LY_FM_MAX_RECORDS; ++p) seen[p] = false;
    for (unsigned r = 0; r < count; ++r) {
        const unsigned char *rec = FileBuffer + kRecords + r * LY_SIDECAR_RECORD;
        LayerRecord &o = out->records[r];
        o.place = (int)Get32(rec);
        o.item = (int)Get32(rec + 4);
        o.x = (int)Get32(rec + 8);
        o.y = (int)Get32(rec + 12);
        o.orientation = (int)Get32(rec + 16);
        o.step = (int)Get32(rec + 20);
        if (o.place < 0 || o.place >= (int)LY_FM_MAX_RECORDS || seen[o.place] || !StepOk(o.step)) return FILE_DAMAGED;
        seen[o.place] = true;
    }
    return FILE_OK;
}

// The pieces with a step, as the save just written holds them (a load's steps not yet given to their pieces are
// written as they were read: nothing was drawn, so nothing changed).
static unsigned Collect(LayerRecord *out) {
    if (PendingActive) {
        for (unsigned r = 0; r < PendingCount; ++r) out[r] = Pending[r];
        return PendingCount;
    }
    if (!Manager || !StepCount) return 0;
    unsigned n = 0;
    int count = Count(Manager);
    for (int i = 0; i < count && i < (int)LY_FM_MAX_RECORDS; ++i) {
        const unsigned char *rec = Record(Manager, i);
        int step = FindStep(I32(rec, LY_REC_ID), I32(rec, LY_REC_ITEM));
        if (!StepOk(step)) continue;
        LayerRecord &o = out[n++];
        o.place = i;
        o.item = I32(rec, LY_REC_ITEM);
        o.x = I32(rec, LY_REC_X);
        o.y = LoadedY(rec);
        o.orientation = I32(rec, LY_REC_ORIENTATION);
        o.step = step;
    }
    return n;
}

static bool WriteSidecar(const char *path, const char *folder, const char *link, unsigned long long saveHash,
                         unsigned saveSize, const LayerRecord *records, unsigned count) {
    unsigned size = kRecords + count * LY_SIDECAR_RECORD + 8;
    Zero(FileBuffer, kRecords);
    Copy(FileBuffer, "VF2LAYER", 8);
    Put32(FileBuffer + 8, LY_SIDECAR_VERSION);
    Copy(FileBuffer + 12, "VF2B200\0", 8);
    Put32(FileBuffer + 20, size);
    Put32(FileBuffer + 24, (unsigned)saveHash);
    Put32(FileBuffer + 28, (unsigned)(saveHash >> 32));
    Put32(FileBuffer + 32, saveSize);
    Put32(FileBuffer + 36, count);
    for (unsigned r = 0; r < count; ++r) {
        unsigned char *rec = FileBuffer + kRecords + r * LY_SIDECAR_RECORD;
        Put32(rec, (unsigned)records[r].place);
        Put32(rec + 4, (unsigned)records[r].item);
        Put32(rec + 8, (unsigned)records[r].x);
        Put32(rec + 12, (unsigned)records[r].y);
        Put32(rec + 16, (unsigned)records[r].orientation);
        Put32(rec + 20, (unsigned)records[r].step);
    }
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, size - 8);
    Put32(FileBuffer + size - 8, (unsigned)sum);
    Put32(FileBuffer + size - 4, (unsigned)(sum >> 32));
    EnsureFolders(folder);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_layout.h)
    char temp[kSidecarPathCap + 8], helperLink[kSidecarPathCap + 8];
    WriteError = ERROR_FILENAME_EXCED_RANGE;
    if (!vf2_layout_temp(path, link, ".tmp", temp, sizeof(temp), helperLink, sizeof(helperLink))) return false;
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) { WriteError = GetLastError(); return false; }
    WriteSize = size;
    BOOL ok = vf2_long_write_all(h, FileBuffer, size, &WriteDone, &WriteError);   // its error read at once
    CloseHandle(h);
    if (!ok) { vf2_long_DeleteFile(temp); return false; }
    if (!vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING)) {
        WriteError = GetLastError();               // the file itself is kept as it was; the temporary file goes
        vf2_long_DeleteFile(temp);
        return false;
    }
    if (helperLink[0]) LogLink(helperLink, temp);   // its temporary file was written in the older place (a link)
    return true;
}

// A damaged or foreign file is kept, renamed beside itself: "<name>.unreadable-N.dat".
// True when the file is now beside itself; false leaves it exactly where it was (it is never deleted).
static bool MoveAside(const char *path) {
    char aside[kSidecarPathCap + 32];
    unsigned n = Length(path);
    DWORD error = ERROR_FILENAME_EXCED_RANGE;
    if (n >= 4 && n + 17 <= sizeof(aside)) {
        Copy(aside, path, n - 4);
        for (unsigned k = 1; k < 1000; ++k) {
            unsigned m = n - 4;
            static const char mid[] = ".unreadable-";
            Copy(aside + m, mid, sizeof(mid) - 1);
            m += sizeof(mid) - 1;
            char digits[4];
            unsigned d = 0, v = k;
            do { digits[d++] = (char)('0' + v % 10); v /= 10; } while (v);
            while (d) aside[m++] = digits[--d];
            Copy(aside + m, ".dat", 5);
            if (vf2_long_MoveFileEx(path, aside, 0)) return true;
            error = GetLastError();
            if (error != ERROR_ALREADY_EXISTS && error != ERROR_FILE_EXISTS) break;
        }
    }
    AsideError = error;
    LogAside(path, error);
    return false;
}

static void Adopt(const Sidecar &file) {
    for (unsigned r = 0; r < file.count; ++r) Pending[r] = file.records[r];
    PendingCount = file.count;
    PendingActive = true;
}

static int Describes(const Sidecar &file, const char *save) {
    unsigned long long hash = 0;
    unsigned size = 0;
    int h = HashFile(save, &hash, &size);
    if (h == FILE_SHUT) return FILE_SHUT;
    return h == FILE_OK && file.saveHash == hash && file.saveSize == size ? FILE_OK : FILE_FOREIGN;
}

static int Classify(const char *path, const char *save, Sidecar *out) {
    int r = ReadSidecar(path, out);
    return r == FILE_OK ? Describes(*out, save) : r;
}

// A load found this slot's file shut: it is unread, and no save replaces or moves it until it is read.
static int ShutSlot = -1;

static void AfterLoad(void *state, int slot) {
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    ShutSlot = -1;
    B200Layers_Status.lastLoad = 4;
    if (!SidecarPath(state, slot, path, sizeof(path), save, folder)) return;
    unsigned long long hash = 0;
    unsigned size = 0;
    bool hashed = HashFile(save, &hash, &size) == FILE_OK;
    int r = ReadSidecar(path, &Loaded);
    if (r == FILE_SHUT) {
        ShutSlot = slot;
        ShutHash = hash;
        ShutSize = hashed ? size : 0;
        B200Layers_Status.lastLoad = 6;
        Log("slot %u: the furniture layers file could not be opened (in use?); it is left as it is", (unsigned)slot);
    } else if (r == FILE_DAMAGED) {
        bool moved = MoveAside(path);
        B200Layers_Status.lastLoad = moved ? 5 : 7;
        if (moved) Log("slot %u: an unreadable furniture layers file was moved aside", (unsigned)slot);
        else Log("slot %u: an unreadable furniture layers file could not be moved aside (Windows error %u); it is left as it is",
                 (unsigned)slot, AsideError);
    }
    if (r == FILE_OK && hashed && Loaded.saveHash == hash && Loaded.saveSize == size) {
        Adopt(Loaded);
        B200Layers_Status.lastLoad = 1;
        Log("slot %u: %u furniture layers from the file", (unsigned)slot, Loaded.count);
        return;
    }
    // The game's own backup (slot + 20) is the previous save: a restored backup has its file there.
    static Sidecar backupFile;
    if (hashed && SidecarPath(state, slot + (int)LY_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0)
        && ReadSidecar(backup, &backupFile) == FILE_OK && backupFile.saveHash == hash && backupFile.saveSize == size) {
        Adopt(backupFile);
        if (r != FILE_SHUT) B200Layers_Status.lastLoad = 2;
        Log("slot %u: %u furniture layers from the backup's file", (unsigned)slot, backupFile.count);
        return;
    }
    // The same save changed by a tool (Rename Family, Game Speed): the file no longer hashes the same, but each record
    // is used only for the piece it describes exactly.
    if (r == FILE_OK) {
        Adopt(Loaded);
        B200Layers_Status.lastLoad = 3;
        Log("slot %u: %u furniture layers from the file of this save (the save file was changed)", (unsigned)slot,
            Loaded.count);
    }
}

static bool __fastcall LoadHook(void *state, void *, int slot) {
    if (slot <= 0) return NextLoad(state, slot);            // the settings file
    // Whatever the load makes of the furniture, the steps held now are not that save's.
    ClearSteps();
    PendingActive = false;
    PendingCount = 0;
    B200Layers_Status.applied = 0;
    bool loaded = NextLoad(state, slot);
    if (loaded) AfterLoad(state, slot);
    LastNextId = 0;
    return loaded;
}

// Before the game's own save rotates its files (it removes the save at slot + 20 and renames this slot's save to it),
// the two files are checked: Scrollable Item Slots' rules. Returns false when none may be written.
static bool RotateSidecars(int slot, const char *path, const char *save, const char *backup, const char *backupSave) {
    static Sidecar mineFile, oldFile;
    int mine = Classify(path, save, &mineFile);
    bool backups = mine == FILE_FOREIGN && Describes(mineFile, backupSave) == FILE_OK;
    if (ShutSlot == slot && mine != FILE_SHUT) {         // read at last: what it holds for the save that was loaded
        ShutSlot = -1;
        // Its steps go to the pieces still where it describes them, but for the ones given a step since.
        if ((mine == FILE_OK || mine == FILE_FOREIGN) && ShutSize && mineFile.saveHash == ShutHash
            && mineFile.saveSize == ShutSize && !PendingActive) {
            Adopt(mineFile);
            if (Manager) ApplyPending(Manager);
        }
    }
    if (mine == FILE_SHUT || ShutSlot == slot) {
        Log("slot %u: the furniture layers file could not be opened (in use?); it is left as it is", (unsigned)slot);
        return false;
    }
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
        if (!MoveAside(path)) {
            Log("slot %u: a furniture layers file could not be moved aside (Windows error %u); it is left as it is",
                (unsigned)slot, AsideError);
            return false;
        }
    }
    vf2_layout_moved(path);         // rotated or set aside, maybe none written now: no earlier copy takes its place
    return true;
}

static LayerRecord Collected[LY_FM_MAX_RECORDS];

static bool __fastcall SaveHook(void *state, void *, int slot) {
    if (slot <= 0) return NextSave(state, slot);            // the settings file
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap], link[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    bool named = SidecarPath(state, slot, path, sizeof(path), save, folder, link)
        && SidecarPath(state, slot + (int)LY_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0);
    bool writable = named && RotateSidecars(slot, path, save, backup, backupSave);
    bool saved = NextSave(state, slot);
    if (!saved || !named) return saved;
    if (!writable) { B200Layers_Status.lastSave = 4; return saved; }
    unsigned count = Collect(Collected);
    if (!count) { B200Layers_Status.lastSave = 2; return saved; }
    unsigned long long hash = 0;
    unsigned size = 0;
    if (HashFile(save, &hash, &size) == FILE_OK && WriteSidecar(path, folder, link, hash, size, Collected, count)) {
        B200Layers_Status.lastSave = 1;
        if (link[0]) LogLink(link, path);
        Log("slot %u: %u furniture layers written", (unsigned)slot, count);
    } else {
        B200Layers_Status.lastSave = 3;
        static char why[64];                        // static: the test build keeps the line's text
        Log("slot %u: the furniture layers file could not be written (%s)", (unsigned)slot, 0,
            vf2_long_write_why(why, sizeof(why), WriteError, WriteDone, WriteSize));
    }
    return saved;
}

// ================================================================ plan and apply
struct HookWrite { unsigned va, len; bool data; unsigned char bytes[5], original[5]; };
struct Plan { HookWrite writes[3]; unsigned count; };

// A vtable slot holds the stock function, or a handler outside the executable (another companion DLL's): either is
// chained to.
static bool SlotChain(unsigned slotVa, unsigned stock, unsigned *now) {
    *now = *(const unsigned *)slotVa;
    return *now == stock || (*now && !InImage(*now));
}

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    const LYCallHook &hook = LY_CALL_HOOKS[0];
    unsigned site = Sites[hook.site];
    if (hook.kind != 'l' || CallTarget(site) != Sites[hook.function]) return false;   // another DLL took this call
    AddElement = Sites[hook.function];
    HookWrite &c = plan.writes[plan.count++];
    c.va = site; c.len = 5; c.data = false;
    c.bytes[0] = 0xE8;
    *(int *)(c.bytes + 1) = (int)((unsigned)&LayerStub - (site + 5));
    unsigned vt = SITE(GS_VTABLE);
    unsigned load = 0, save = 0;
    if (!SlotChain(vt + LY_GS_LOAD_VSLOT, SITE(GS_LOAD), &load)) return false;
    if (!SlotChain(vt + LY_GS_SAVE_VSLOT, SITE(GS_SAVE), &save)) return false;
    NextLoad = (GameStateSlotFn)load;
    NextSave = (GameStateSlotFn)save;
    HookWrite &l = plan.writes[plan.count++];
    l.va = vt + LY_GS_LOAD_VSLOT; l.len = 4; l.data = true;
    *(unsigned *)l.bytes = (unsigned)&LoadHook;
    HookWrite &s = plan.writes[plan.count++];
    s.va = vt + LY_GS_SAVE_VSLOT; s.len = 4; s.data = true;
    *(unsigned *)s.bytes = (unsigned)&SaveHook;
    return true;
}

static bool WriteBytes(const HookWrite &w, const unsigned char *bytes, bool *restored) {
    *restored = true;
    DWORD old = 0;
    if (!VirtualProtect((void *)w.va, w.len, w.data ? PAGE_READWRITE : PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < w.len; ++i) ((volatile unsigned char *)w.va)[i] = bytes[i];
    DWORD ignored = 0;
    *restored = VirtualProtect((void *)w.va, w.len, old, &ignored) != FALSE;
    if (!w.data) FlushInstructionCache(GetCurrentProcess(), (void *)w.va, w.len);
    return true;
}

// All or nothing: when a write fails, every write before it is taken back.
static bool Apply(Plan &plan) {
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < w.len; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        bool restored = true;
        bool written = WriteBytes(w, w.bytes, &restored);
        if (!restored) B200Layers_Status.protectMask |= 1u << i;
        if (!written) {
            for (unsigned j = i; j-- > 0;) {
                bool back = true;
                if (WriteBytes(plan.writes[j], plan.writes[j].original, &back))
                    B200Layers_Status.writeMask &= ~(1u << j);
                if (!back) B200Layers_Status.protectMask |= 1u << j;
            }
            return false;
        }
        B200Layers_Status.writeMask |= 1u << i;
    }
    return true;
}

static int BuildPlan(Plan &plan) {
    plan.count = 0;
    if (!Resolve()) return -1;
    if (!PlanHooks(plan)) { Log("the hooks could not be planned"); return -1; }
    return 1;
}

static void FindFolder() {
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) { Folder[0] = 0; return; }
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    Folder[cut] = 0;
}

// Called once by vf2outfits_b200.dll, on the game's thread, before the game loop starts. The file being here is the
// setting: the patcher puts it beside vf2outfits_b200.dll only while Furniture Layering is on. 1: installed.
extern "C" __declspec(dllexport) int __cdecl B200Layers_Startup() {
    static bool started = false;
    if (started) return B200Layers_Status.installed ? 1 : 0;
    started = true;
    FindFolder();
    Log("vf2layers_b200 started");
    static Plan plan;
    if (BuildPlan(plan) <= 0) { Log("the executable could not be proved: installing nothing"); return 0; }
    B200Layers_Status.resolved = 1;
    if (Apply(plan)) B200Layers_Status.installed = 1;
    Log(B200Layers_Status.installed ? "Furniture Layering installed" : "a write failed: installing nothing");
    return B200Layers_Status.installed ? 1 : 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200LAYERS_TEST
// Plans without writing. out: [status, count, then per write: va, len, data, the first four bytes]. sites: every site.
extern "C" __declspec(dllexport) void __cdecl B200Layers_TestLastLog(unsigned *out) {
    out[0] = (unsigned)TestLogFormat;
    out[1] = TestLogA;
    out[2] = TestLogB;
    out[3] = (unsigned)TestLogText;
}
extern "C" __declspec(dllexport) int __cdecl B200Layers_TestPlan(unsigned *out, unsigned *sites) {
    static Plan plan;
    int built = BuildPlan(plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 4] = plan.writes[i].va;
        out[3 + i * 4] = plan.writes[i].len;
        out[4 + i * 4] = plan.writes[i].data ? 1u : 0u;
        out[5 + i * 4] = *(const unsigned *)plan.writes[i].bytes;
    }
    for (unsigned i = 0; i < LY_SITE_COUNT; ++i) sites[i] = Sites[i];
    return built;
}
// The test build's keyboard: key k (Page Up, Page Down, Home, End, Insert) down or up.
extern "C" __declspec(dllexport) void __cdecl B200Layers_TestKey(int k, int down) {
    if (k >= 0 && k < KEY_COUNT) TestKeys[k] = down;
}
// The step of piece (id, item).
extern "C" __declspec(dllexport) int __cdecl B200Layers_TestStep(int id, int item) { return FindStep(id, item); }
extern "C" __declspec(dllexport) void __cdecl B200Layers_TestSetStep(int id, int item, int step) { SetStep(id, item, step); }
extern "C" __declspec(dllexport) unsigned __cdecl B200Layers_TestStub() { return (unsigned)&LayerStub; }
// Loads and saves with a stand-in for the game's own (the test's theGameState vtable functions).
extern "C" __declspec(dllexport) int __cdecl B200Layers_TestLoad(void *state, int slot) { return LoadHook(state, 0, slot); }
extern "C" __declspec(dllexport) int __cdecl B200Layers_TestSave(void *state, int slot) { return SaveHook(state, 0, slot); }
extern "C" __declspec(dllexport) void __cdecl B200Layers_TestChain(unsigned load, unsigned save) {
    NextLoad = (GameStateSlotFn)load;
    NextSave = (GameStateSlotFn)save;
}
extern "C" __declspec(dllexport) void __cdecl B200Layers_TestFrame() { LastIndex = kNoIndex; }
#endif
