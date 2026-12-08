// vf2freeplace_b200.dll -- "Free Placement", the companion DLL for the B200 Virtual Families 2 executable. One
// feature, one DLL: nothing else is installed here.
//
// The owner (2026-12-07): "and free placement of everything!!! (both these patches default on in owners defaults and
// defaults)".
//
// The stock game (runtime/b200_freeplace_sites.py has every step; tests/test_b200_free_placement.py runs the game's own
// code): a piece of furniture in the hand moves by whole pixels and is kept to the pixel where it is let go, but only
// where CFurnitureManager::IsLegalSpot says yes: its content block (the 8-pixel cells it writes into the house's
// content map) must not meet another object, and each of its cells must match the kind of map cell its rule names
// (a wall hanging on a wall, and so on). So two pieces never overlap and many places are refused.
//
// What this DLL does: the IsLegalSpot calls of MoveFurniture (each move of a piece in the hand) and of the rotate
// buttons go to FreeLegal. The game's own IsLegalSpot answers first; its yes is kept as it is. A no is looked at
// again (Relaxed) with the rules that keep the piece where the game can still use it and where it loads the same:
//   * the game's own limits stay: a piece of furniture in the hand, not a pet; the middle of its picture at y 7Eh or
//     lower; its y at least 74h (the stock game's LoadState puts a piece higher than that at 74h);
//   * every non-zero cell of its block, at the cells CContentMap::ApplyContentBlock will write ((x - block x) / 8,
//     (y - block y) / 8), is on the map and not of material 5;
//   * it may cover another piece of furniture (the cell rules and the object rule are lifted), but never an object of
//     the house itself (one no other piece's block wrote there), never another thing's hotspot with a cell it makes
//     unwalkable, and never with a hotspot of its own where one already is (the game keeps the old one);
//   * the guard: with the piece written in (blocking when either blocks, the new material when it has one), every
//     region of at least 16 walkable cells (not blocking, not material 5: CWorldPath::PathIsBlocked) stays one region
//     (no doorway, hallway or room is closed off and nobody is shut in), and a walkable cell next to the piece belongs
//     to a region of at least 256 cells (it can be reached).
// The game's own DropFurniture does the rest: a yes keeps the place to the pixel and writes the block; a no makes it
// search for the nearest place the game itself allows. A piece the game refuses to load, or loads elsewhere, cannot
// come from here: a free place is one LoadState keeps exactly (its x and y are kept as they are, and y >= 74h), and
// overlapping blocks are written and taken back in the list's order by the game's own code.
//
// The B200 executable is RELOCATED (DYNAMICBASE) and each of the 32 matrix variants links to different addresses, so
// this DLL holds NO game address: b200freeplace_sites.h (generated and proved by runtime/tools/gen_b200_freeplace_
// sites.py) holds pinned runs with wildcards, and Resolve() finds every one in the live image exactly once and derives
// each address from where they were found. vf2outfits_b200.dll (Fix Vanilla Game Bugs) loads this DLL when the patcher
// put it beside it (the setting is on) and calls B200FreePlace_Startup(). All or nothing: resolve -> plan -> apply.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200freeplace_sites.h"

// ---------------------------------------------------------------- status
// writeMask: bit i set while hook i's bytes are in the game's code; protectMask: bit i set when the page protection
// around hook i could not be put back. stockYes: places the game itself allowed; freeYes: places only this DLL allowed;
// refused: places both refused; guarded: of those, the ones only the guard refused.
struct FpStatus {
    unsigned magic, version, resolved, installed, writeMask, protectMask, stockYes, freeYes, refused, guarded;
};
extern "C" __declspec(dllexport) volatile FpStatus B200FreePlace_Status = { FP_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0, 0 };

static unsigned Sites[FP_SITE_COUNT];
#define SITE(name) (Sites[FP_SITE_##name])
static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];

// ---------------------------------------------------------------- log
// vf2freeplace.log beside the DLL: what this launch installed. Not in the emulator test build.
#ifdef B200FREEPLACE_TEST
static void Log(const char *) {}
#else
static void Log(const char *text) {
    if (!Folder[0]) return;                                    // the DLL's own folder is not known: no log
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 20 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *name = L"vf2freeplace.log";
    for (unsigned i = 0; name[i]; ++i) path[n++] = name[i];
    path[n] = 0;
    HANDLE h = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    unsigned len = 0;
    while (text[len]) ++len;
    DWORD written = 0;
    WriteFile(h, text, len, &written, 0);
    WriteFile(h, "\r\n", 2, &written, 0);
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

static const unsigned kPinCount = sizeof(FP_PINS) / sizeof(FP_PINS[0]);
static unsigned PinAt[kPinCount];
static unsigned ItemSpan;          // IsLegalSpot's own furniture span (the pin's wildcard): item - 1ADh <= span

static unsigned CallTarget(unsigned at) {
    if (*(const unsigned char *)at != 0xE8) return 0;
    return at + 5 + *(const unsigned *)(at + 1);
}

static bool Resolve() {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    for (unsigned i = 0; i < kPinCount; ++i) {
        const FPPin &pin = FP_PINS[i];
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) return false;
        PinAt[i] = at;
    }
    bool have[FP_SITE_COUNT];
    for (unsigned i = 0; i < FP_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(FP_EVIDENCE) / sizeof(FP_EVIDENCE[0]); ++e) {
        const FPEvidence &ev = FP_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : ev.kind == 'C' ? CallTarget(at) : ev.kind == 'G' ? *(const unsigned *)at : 0;
        if (!v || !InImage(v)) return false;
        if (have[ev.site] && Sites[ev.site] != v) return false;
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < FP_SITE_COUNT; ++i) if (!have[i]) return false;
    ItemSpan = *(const unsigned *)(PinAt[FP_PIN_fm_is_legal] + FP_ITEM_SPAN_AT);
    return ItemSpan > 0 && ItemSpan < 0x400;
}

// ================================================================ the game
typedef bool (__thiscall *LegalFn)(void *manager, int x, int y);
typedef bool (__thiscall *IsPetFn)(void *manager, int item);
typedef unsigned char *(__cdecl *LookupFn)(int item);
typedef void *(__cdecl *GraphicsGetFn)();
typedef void *(__thiscall *ImageGridFn)(void *graphics, int image);
typedef void (__thiscall *CellRectFn)(void *grid, int cell, int *rect);

static int I32(const void *p, unsigned off) { return *(const int *)((const unsigned char *)p + off); }

// ---------------------------------------------------------------- the content map's cells
// The fields CContentMap::Read(SContent &) takes from a cell (the prover checks the game's own Read(row, column) ends
// by copying the raw cell at ContentMap + 0Ch + (row * 256 + column) * 4).
static unsigned Blocking(unsigned c) { return c & 1u; }
static unsigned Material(unsigned c) { return ((c & 0xEu) | ((c >> 26) & 0x30u)) >> 1; }
static unsigned Object(unsigned c) { return ((c & 0x3F800u) | ((c >> 11) & 0x40000u)) >> 11; }
static unsigned Hotspot(unsigned c) { return (c >> 18) & 0x7Fu; }
static bool Walkable(unsigned blocking, unsigned material) { return !blocking && material != FP_NO_WALK_MATERIAL; }

static const unsigned kSide = FP_MAP_SIDE;
static const unsigned kCells = FP_MAP_SIDE * FP_MAP_SIDE;
static unsigned MapCell(unsigned row, unsigned column) {
    return *(const unsigned *)(SITE(CONTENT_MAP) + FP_MAP_CELLS + (row * kSide + column) * 4);
}

// A piece's block for its orientation (the game's own choice: orientation 0..3, else 0), or 0.
static const unsigned char *BlockOf(const unsigned char *info, int orientation) {
    if (!I32(info, FP_INFO_FMAP_COUNT)) return 0;
    if (orientation < 0 || orientation >= (int)FP_ORIENTATIONS) orientation = 0;
    return *(const unsigned char *const *)(info + FP_INFO_BLOCKS + (unsigned)orientation * 4);
}

static const unsigned char *Record(const unsigned char *manager, int index) {
    return manager + FP_FM_RECORDS + (unsigned)index * FP_FM_RECORD_SIZE;
}

// Whether another piece of furniture in the world wrote `object` at (row, column) with its block.
static bool FurnitureObjectAt(const unsigned char *manager, int held, int row, int column, unsigned object) {
    int count = I32(manager, FP_FM_COUNT);
    for (int j = 0; j < count; ++j) {
        if (j == held) continue;
        const unsigned char *rec = Record(manager, j);
        if (!(I32(rec, FP_REC_FLAGS) & 1)) continue;
        const unsigned char *info = ((LookupFn)SITE(LOOKUP_INFO))(I32(rec, FP_REC_ITEM));
        const unsigned char *block = info ? BlockOf(info, I32(rec, FP_REC_ORIENTATION)) : 0;
        if (!block) continue;
        int w = I32(block, FP_BLOCK_WIDTH), h = I32(block, FP_BLOCK_HEIGHT);
        int c0 = (I32(rec, FP_REC_X) - I32(block, FP_BLOCK_X)) / (int)FP_CELL;
        int r0 = (I32(rec, FP_REC_Y) - I32(block, FP_BLOCK_Y)) / (int)FP_CELL;
        if (row < r0 || row >= r0 + h || column < c0 || column >= c0 + w) continue;
        unsigned cell = *(const unsigned *)(block + FP_BLOCK_CELLS + (unsigned)((row - r0) * w + (column - c0)) * 4);
        if (cell && Object(cell) == object) return true;
    }
    return false;
}

// ---------------------------------------------------------------- the guard
static unsigned char Walk0[kCells], Walk1[kCells];
static unsigned short Region0[kCells], Region1[kCells];    // region number + 1 (0: not walkable)
static unsigned RegionSize0[kCells + 1], RegionSize1[kCells + 1];
static unsigned First1[kCells + 1];                        // per region of the map now: its region with the piece
static unsigned Queue[kCells];

// Numbers the 4-connected regions of walkable cells; returns how many.
static unsigned Regions(const unsigned char *walk, unsigned short *region, unsigned *size) {
    for (unsigned i = 0; i < kCells; ++i) region[i] = 0;
    unsigned count = 0;
    for (unsigned start = 0; start < kCells; ++start) {
        if (!walk[start] || region[start]) continue;
        ++count;
        unsigned head = 0, tail = 0, n = 0;
        region[start] = (unsigned short)count;
        Queue[tail++] = start;
        while (head < tail) {
            unsigned c = Queue[head++];
            ++n;
            unsigned row = c / kSide, column = c % kSide;
            unsigned next[4];
            unsigned k = 0;
            if (row > 0) next[k++] = c - kSide;
            if (row + 1 < kSide) next[k++] = c + kSide;
            if (column > 0) next[k++] = c - 1;
            if (column + 1 < kSide) next[k++] = c + 1;
            for (unsigned i = 0; i < k; ++i) {
                if (walk[next[i]] && !region[next[i]]) { region[next[i]] = (unsigned short)count; Queue[tail++] = next[i]; }
            }
        }
        size[count] = n;
    }
    return count;
}

// ================================================================ the relaxed rules
enum { FREE_NO = 0, FREE_YES = 1, FREE_GUARDED = 2 };

static int Relaxed(const unsigned char *manager, int x, int y) {
    int held = I32(manager, FP_FM_HELD);
    int count = I32(manager, FP_FM_COUNT);
    if (held < 0 || held >= count) return FREE_NO;
    const unsigned char *rec = Record(manager, held);
    int item = I32(rec, FP_REC_ITEM);
    if ((unsigned)(item - (int)FP_FIRST_FURNITURE) > ItemSpan) return FREE_NO;
    if (((IsPetFn)SITE(IS_PET))((void *)manager, item)) return FREE_NO;
    const unsigned char *info = ((LookupFn)SITE(LOOKUP_INFO))(item);
    if (!info) return FREE_NO;
    void *grid = ((ImageGridFn)SITE(GET_IMAGE_GRID))(((GraphicsGetFn)SITE(GRAPHICS_GET))(), I32(info, FP_INFO_IMAGE));
    int rect[4] = { 0, 0, 0, 0 };
    if (!grid) return FREE_NO;
    ((CellRectFn)SITE(GET_CELL_RECT))(grid, 0, rect);
    if (y + (rect[3] - rect[1]) / 2 < (int)FP_LOWEST_MIDDLE) return FREE_NO;
    if (y < (int)FP_LOWEST_Y) return FREE_NO;
    const unsigned char *block = BlockOf(info, I32(rec, FP_REC_ORIENTATION));
    if (!block) return FREE_NO;                    // the game itself says yes to a piece with no block
    int w = I32(block, FP_BLOCK_WIDTH), h = I32(block, FP_BLOCK_HEIGHT);
    if (w < 0 || h < 0 || w > (int)kSide || h > (int)kSide) return FREE_NO;
    int c0 = (x - I32(block, FP_BLOCK_X)) / (int)FP_CELL;
    int r0 = (y - I32(block, FP_BLOCK_Y)) / (int)FP_CELL;
    // The map now (the piece in the hand is not in it).
    for (unsigned i = 0; i < kCells; ++i) {
        unsigned c = *(const unsigned *)(SITE(CONTENT_MAP) + FP_MAP_CELLS + i * 4);
        Walk0[i] = Walk1[i] = Walkable(Blocking(c), Material(c)) ? 1 : 0;
    }
    bool any = false;
    for (int r = 0; r < h; ++r) {
        for (int c = 0; c < w; ++c) {
            unsigned cell = *(const unsigned *)(block + FP_BLOCK_CELLS + (unsigned)(r * w + c) * 4);
            if (!cell) continue;
            int row = r0 + r, column = c0 + c;
            if (row < 0 || row >= (int)kSide || column < 0 || column >= (int)kSide) return FREE_NO;
            unsigned old = MapCell((unsigned)row, (unsigned)column);
            if (Material(old) == FP_NO_WALK_MATERIAL) return FREE_NO;
            unsigned object = Object(cell), oldObject = Object(old);
            if (object && oldObject && object != oldObject
                && !FurnitureObjectAt(manager, held, row, column, oldObject)) return FREE_NO;
            unsigned material = Material(cell) ? Material(cell) : Material(old);
            bool walk = Walkable(Blocking(cell) | Blocking(old), material);
            unsigned at = (unsigned)row * kSide + (unsigned)column;
            if (Hotspot(old) && Walk0[at] && !walk) return FREE_NO;
            if (Hotspot(cell) && Hotspot(old)) return FREE_NO;
            Walk1[at] = walk ? 1 : 0;
            any = true;
        }
    }
    if (!any) return FREE_NO;
    unsigned regions0 = Regions(Walk0, Region0, RegionSize0);
    Regions(Walk1, Region1, RegionSize1);
    for (unsigned k = 0; k <= regions0; ++k) First1[k] = 0;
    for (unsigned i = 0; i < kCells; ++i) {
        if (!Walk0[i] || !Walk1[i]) continue;
        unsigned r = Region0[i];
        if (RegionSize0[r] < FP_REGION_MIN) continue;
        if (!First1[r]) First1[r] = Region1[i];
        else if (First1[r] != Region1[i]) return FREE_GUARDED;      // a region would be cut in two
    }
    for (int row = r0 - 1; row <= r0 + h; ++row) {
        for (int column = c0 - 1; column <= c0 + w; ++column) {
            if (row < 0 || row >= (int)kSide || column < 0 || column >= (int)kSide) continue;
            unsigned at = (unsigned)row * kSide + (unsigned)column;
            if (Walk1[at] && RegionSize1[Region1[at]] >= FP_REACH_MIN) return FREE_YES;
        }
    }
    return FREE_GUARDED;                                             // nothing walkable reaches it
}

// IsLegalSpot's two calls (MoveFurniture and the rotate buttons): thiscall(manager, x, y), ret 8.
static bool __fastcall FreeLegal(void *manager, void *, int x, int y) {
    if (((LegalFn)SITE(IS_LEGAL))(manager, x, y)) { ++B200FreePlace_Status.stockYes; return true; }
    int r = Relaxed((const unsigned char *)manager, x, y);
    if (r == FREE_YES) { ++B200FreePlace_Status.freeYes; return true; }
    ++B200FreePlace_Status.refused;
    if (r == FREE_GUARDED) ++B200FreePlace_Status.guarded;
    return false;
}

// ================================================================ plan and apply
static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned n, bool *restored) {
    *restored = true;
    DWORD old = 0;
    if (!VirtualProtect((void *)va, n, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < n; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    *restored = VirtualProtect((void *)va, n, old, &ignored) != FALSE;
    FlushInstructionCache(GetCurrentProcess(), (void *)va, n);
    return true;
}

static const unsigned kHooks = sizeof(FP_CALL_HOOKS) / sizeof(FP_CALL_HOOKS[0]);
struct HookWrite { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
struct Plan { HookWrite writes[kHooks]; unsigned count; };

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < kHooks; ++h) {
        const FPCallHook &hook = FP_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        if (hook.kind != 'l' || CallTarget(site) != Sites[hook.function]) return false;   // another DLL took it
        HookWrite &w = plan.writes[plan.count++];
        w.va = site;
        w.bytes[0] = 0xE8;
        *(int *)(w.bytes + 1) = (int)((unsigned)&FreeLegal - (site + 5));
    }
    return plan.count == kHooks;
}

// All or nothing: when a hook cannot be written, every hook written before it is taken back.
static bool Apply(Plan &plan) {
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < 5; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        bool restored = true;
        bool written = WriteCode(w.va, w.bytes, 5, &restored);
        if (!restored) B200FreePlace_Status.protectMask |= 1u << i;
        if (!written) {
            for (unsigned j = i; j-- > 0;) {
                bool back = true;
                if (WriteCode(plan.writes[j].va, plan.writes[j].original, 5, &back))
                    B200FreePlace_Status.writeMask &= ~(1u << j);
                if (!back) B200FreePlace_Status.protectMask |= 1u << j;
            }
            return false;
        }
        B200FreePlace_Status.writeMask |= 1u << i;
    }
    return true;
}

static int BuildPlan(Plan &plan) {
    plan.count = 0;
    if (!Resolve()) return -1;
    if (!PlanHooks(plan)) return -1;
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
// setting: the patcher puts it beside vf2outfits_b200.dll only while Free Placement is on. 1: installed.
extern "C" __declspec(dllexport) int __cdecl B200FreePlace_Startup() {
    static bool started = false;
    if (started) return B200FreePlace_Status.installed ? 1 : 0;
    started = true;
    FindFolder();
    static Plan plan;
    if (BuildPlan(plan) <= 0) { Log("vf2freeplace_b200: the executable could not be proved; installing nothing"); return 0; }
    B200FreePlace_Status.resolved = 1;
    if (Apply(plan)) B200FreePlace_Status.installed = 1;
    Log(B200FreePlace_Status.installed ? "vf2freeplace_b200: Free Placement installed"
                                       : "vf2freeplace_b200: a hook could not be written; installing nothing");
    return B200FreePlace_Status.installed ? 1 : 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200FREEPLACE_TEST
// Plans without writing. out: [status, count, then per write: va, the handler it calls]. sites: every derived site.
extern "C" __declspec(dllexport) int __cdecl B200FreePlace_TestPlan(unsigned *out, unsigned *sites) {
    static Plan plan;
    int built = BuildPlan(plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 2] = plan.writes[i].va;
        out[3 + i * 2] = plan.writes[i].va + 5 + *(const unsigned *)(plan.writes[i].bytes + 1);
    }
    for (unsigned i = 0; i < FP_SITE_COUNT; ++i) sites[i] = Sites[i];
    return built;
}
// The relaxed rules alone for the piece in the hand at (x, y): 0 no, 1 yes, 2 the guard says no.
extern "C" __declspec(dllexport) int __cdecl B200FreePlace_TestRelaxed(void *manager, int x, int y) {
    return Relaxed((const unsigned char *)manager, x, y);
}
#endif
