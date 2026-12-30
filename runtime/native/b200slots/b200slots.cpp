// vf2slots_b200.dll -- "Scrollable Item Slots (like the Decorate tab)", the companion DLL for the B200 Virtual
// Families 2 executable. One feature, one DLL: nothing else is installed here.
//
// The owner (2026-12-04): "Add a scrollable items list (the item slots on the left) that acts like the vf2 decorate
// tab!!! For both vf1 and 2". How many: "should have the same amount of slots as the decorate tab. Items are
// remembered in a dll". And: "use dlls and outside files unless necessary!!!"
//
// The stock game (every step proved by a pin of runtime/b200_slots_sites.py): the tool tray down the left of the
// play screen (CToolTray ToolTray) has nine places of (item, uses); places 0 and 1 hold the two fixed tools, so
// the player's things fit in seven. With those seven full the store refuses a buy ("tray full") and an island
// event's or an upgrade's item is lost. The Decorate tab's tray (CFurnitureManager's storage) holds 512 and
// scrolls: a press on its drawer away from an item drags it, and an added item scrolls it into view.
//
// What this DLL does: the seven places become a window onto a list of 512 places (the Decorate tab's 512) kept
// here, in memory:
//   * scrolling: a press on an empty place, dragged up or down, moves the list one place per place's height
//     (the Decorate drawer is dragged the same way, from anywhere but an item); the mouse wheel over the tray
//     moves it one place per notch (SDL's own event watch: the game itself ignores the wheel). Only while
//     nothing is in the hand; the fixed tools never move. A scroll writes the seven places back into the list,
//     then fills them from the new position, and tells the game each place's new hint (UpdateHintText);
//   * room: when the seven places are full and the list has room, CToolTray::AddItem and PickupTool get a
//     place: the window first scrolls to the list's first free place (the Decorate tab also scrolls to what was
//     added). IsSlotAvailable says yes while the list has room (and nothing is in the hand), and the store's
//     ItemInTray sees the whole list, so the store's two refusals count the whole list;
//   * outfits: Outfit Pictures (vf2outfits_b200.dll) keeps one picture per tray place. A scroll asks it for the
//     picture of each outfit going out of sight and gives it back when the outfit comes back
//     (B200Outfits_PlacePicture / B200Outfits_SetPlacePicture), so every outfit keeps its own;
//   * a new family (CToolTray::Reset's two new-game calls) empties the list.
//
// The game's save keeps the nine places the tray shows, exactly as the stock game does: the save loads in the
// original game, where the items out of sight are simply not there. The rest of the list is kept beside the save
// in "<save folder>\Virtual Families 2 Patcher Data\Item Slots\<save file>.dat", never in the save: versioned and
// checksummed, written after theGameState::Save (a temp file, then a replace), and used after a load only when it
// describes the save just loaded (the save file's hash and size, and the nine places the save holds). The game's
// own backup of the previous save (slot + 20) gets the previous file the same way. A damaged file is moved aside,
// a file another program holds is never replaced or moved, and a save with no file has an empty list. These are
// the Outfit Pictures file's rules, word for word.
//
// The B200 executable is RELOCATED (DYNAMICBASE) and each of the 32 matrix variants links to different addresses,
// so this DLL holds NO game address. b200slots_sites.h (generated and proved by runtime/tools/gen_b200_slots_sites.py)
// holds whole stock functions and runs of the core variant with wildcards where a relocated field or a call
// displacement sits; Resolve() finds every one in the live image exactly once and derives each address from where
// they were found.
//
// vf2outfits_b200.dll (Fix Vanilla Game Bugs) loads this DLL when the patcher put it beside it (the setting is on)
// and calls B200Slots_Startup() before installing its own hooks. Installing is: resolve -> plan -> apply, all or
// nothing. With anything the resolver cannot prove, NOTHING is written and the game is B200's own bytes.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200slots_sites.h"
#include "../common/save_layout.h"   // where a save's file is read and written (the one native router)

// ---------------------------------------------------------------- the sites
static unsigned Sites[SLOT_SITE_COUNT];
#define SITE(name) (Sites[SLOT_SITE_##name])

// ---------------------------------------------------------------- status block
// B200Slots_Status: what this launch installed, and what the list, the last load and the last save did.
//   magic 'B2LS', version, resolved, installed, writeMask, offset (the list place tray place 2 shows), hidden
//   (items out of sight), scrolls, lastLoad (0 none, 1 the file of this save, 2 the backup's file, 3 the file of
//   another copy of this save whose tray matches, 4 nothing to use, 5 a damaged file moved aside, 6 file shut
//   (in use: left as it is), 7 a damaged file that could not be moved aside), lastSave (0 none, 1 written, 2
//   nothing to write, 3 write failed, 4 a file was shut or could not be moved aside: nothing written), wheel
//   (notches used), wheelWatch (1: SDL's event watch is set)
struct SlotsStatus {
    unsigned magic;
    unsigned version;
    unsigned resolved;
    unsigned installed;
    unsigned writeMask;
    unsigned offset;
    unsigned hidden;
    unsigned scrolls;
    unsigned lastLoad;
    unsigned lastSave;
    unsigned wheel;
    unsigned wheelWatch;
};
extern "C" __declspec(dllexport) volatile SlotsStatus B200Slots_Status = {
    SLOT_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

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
// vf2slots.log beside the DLL: what this launch installed, and one line per load and save that used or wrote a
// file. Not in the emulator test build.
static bool LogStarted;

#ifdef B200SLOTS_TEST
// the last log line asked for (B200Slots_TestLastLog): the emulator test build writes no file
static const char *TestLogFormat, *TestLogText;
static unsigned TestLogA, TestLogB;
static void Log(const char *fmt, unsigned a = 0, unsigned b = 0, const char *text = 0) {
    TestLogFormat = fmt;
    TestLogA = a;
    TestLogB = b;
    TestLogText = text;
}
#else
static unsigned Append(char *out, unsigned n, unsigned cap, const char *s) {
    while (s && *s && n + 1 < cap) out[n++] = *s++;
    return n;
}

static unsigned AppendNumber(char *out, unsigned n, unsigned cap, unsigned v) {
    char digits[12];
    unsigned k = 0;
    do { digits[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
    while (k && n + 1 < cap) out[n++] = digits[--k];
    return n;
}

// fmt: %u = a, then b; %s = text.
static void Log(const char *fmt, unsigned a = 0, unsigned b = 0, const char *text = 0) {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 16 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *name = L"vf2slots.log";
    for (unsigned i = 0; name[i]; ++i) path[n++] = name[i];
    path[n] = 0;
    char line[800];
    unsigned len = 0;
    unsigned which = 0;
    for (const char *f = fmt; *f && len + 2 < sizeof(line); ++f) {
        if (f[0] == '%' && f[1] == 'u') { len = AppendNumber(line, len, sizeof(line), which++ ? b : a); ++f; }
        else if (f[0] == '%' && f[1] == 's') { len = Append(line, len, sizeof(line), text); ++f; }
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

#ifdef B200SLOTS_TEST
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

static const unsigned kPinCount = sizeof(SLOT_PINS) / sizeof(SLOT_PINS[0]);
static unsigned PinAt[kPinCount];

static bool Resolve() {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    for (unsigned i = 0; i < kPinCount; ++i) PinAt[i] = 0;
    for (unsigned i = 0; i < kPinCount; ++i) {
        const SlotPin &pin = SLOT_PINS[i];
        if (pin.parent >= 0) continue;
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) { Log("pin %s was not found exactly once", 0, 0, pin.name); return false; }
        PinAt[i] = at;
    }
    for (unsigned pass = 0; pass < kPinCount; ++pass) {
        for (unsigned i = 0; i < kPinCount; ++i) {
            const SlotPin &pin = SLOT_PINS[i];
            if (pin.parent < 0 || PinAt[i] || !PinAt[pin.parent]) continue;
            unsigned target = 0;
            if (!CallTarget(code, codeCount, PinAt[pin.parent] + pin.call_offset, &target)) {
                Log("pin %s: its parent has no call there", 0, 0, pin.name);
                return false;
            }
            if (!Inside(code, codeCount, target, pin.len)) { Log("pin %s lies outside the code", 0, 0, pin.name); return false; }
            for (unsigned k = 0; k < pin.len; ++k) {
                if (!pin.mask[k] && ((const unsigned char *)target)[k] != pin.bytes[k]) {
                    Log("pin %s: the call target's bytes differ", 0, 0, pin.name);
                    return false;
                }
            }
            PinAt[i] = target;
        }
    }
    for (unsigned i = 0; i < kPinCount; ++i) if (!PinAt[i]) { Log("pin %s never resolved", 0, 0, SLOT_PINS[i].name); return false; }
    bool have[SLOT_SITE_COUNT];
    for (unsigned i = 0; i < SLOT_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(SLOT_EVIDENCE) / sizeof(SLOT_EVIDENCE[0]); ++e) {
        const SlotEvidence &ev = SLOT_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : *(const unsigned *)at;
        if (have[ev.site] && Sites[ev.site] != v) { Log("site %u: derivations disagree", ev.site); return false; }
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < SLOT_SITE_COUNT; ++i) if (!have[i]) { Log("site %u is underived", i); return false; }
    for (unsigned c = 0; c < sizeof(SLOT_CALLS) / sizeof(SLOT_CALLS[0]); ++c) {
        const SlotCall &call = SLOT_CALLS[c];
        unsigned target = 0;
        if (!CallTarget(code, codeCount, PinAt[call.pin] + call.offset, &target)) { Log("call %u is not a call", c); return false; }
        if (target != Sites[call.function]) { Log("call %u targets another function", c); return false; }
    }
    if (!InImage(SITE(TOOL_TRAY)) || !InImage(SITE(GS_VTABLE))) {
        Log("a global lies outside the executable");
        return false;
    }
    return true;
}

// ================================================================ the game
typedef int (__thiscall *AvailableFn)(void *tray);
typedef bool (__thiscall *InTrayFn)(void *tray, int item);
typedef void (__thiscall *TrayFn)(void *tray);
typedef void (__thiscall *HintFn)(void *tray, int place);
typedef bool (__thiscall *MouseFn)(void *tray, int x, int y);
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);

// What each retargeted call called before (the game's own function).
static AvailableFn NextAvailable;
static InTrayFn NextInTray;
static TrayFn NextDraw;
static TrayFn NextReset;
static MouseFn NextMouseDown;
static MouseFn NextMouseMove;
static MouseFn NextMouseUp;
static GameStateSlotFn NextSave;
static GameStateSlotFn NextLoad;

static unsigned char *Tray() { return (unsigned char *)SITE(TOOL_TRAY); }
static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }
static int TrayItem(unsigned place) { return I32(Tray(), place * SLOT_TRAY_PLACE_SIZE); }
static int TrayUses(unsigned place) { return I32(Tray(), place * SLOT_TRAY_PLACE_SIZE + 4); }
static void SetTray(unsigned place, int item, int uses) {
    *(int *)(Tray() + place * SLOT_TRAY_PLACE_SIZE) = item;
    *(int *)(Tray() + place * SLOT_TRAY_PLACE_SIZE + 4) = uses;
}

static bool IsOutfit(int item) { return item == (int)SLOT_MALE_OUTFIT || item == (int)SLOT_FEMALE_OUTFIT; }
static bool IsPicture(int picture) { return picture >= 0 && picture < (int)SLOT_PICTURE_LIMIT; }
static bool KeptItem(int item) { return item > 0 && item < (int)SLOT_TRAY_ITEM_LIMIT; }

// Something is in the hand (or in use): the places must not move under it.
static bool Busy() {
    const unsigned char *t = Tray();
    return I32(t, SLOT_TRAY_HELD) != -1 || t[SLOT_TRAY_IN_HAND] || t[SLOT_TRAY_IN_USE];
}

// ---------------------------------------------------------------- Outfit Pictures' places
// vf2outfits_b200.dll's two exports, asked for once it is loaded (it starts this DLL, so it is). Without them
// (Outfit Pictures off or an older file) every outfit shows the stock picture, as without this DLL.
typedef int (__cdecl *PlacePictureFn)(int place);
typedef void (__cdecl *SetPlacePictureFn)(int place, int item, int picture);
static PlacePictureFn OutfitPicture;
static SetPlacePictureFn SetOutfitPicture;
static bool OutfitsAsked;

static void AskOutfits() {
    if (OutfitsAsked) return;
    OutfitsAsked = true;
    HMODULE outfits = GetModuleHandleW(L"vf2outfits_b200.dll");
    if (!outfits) return;
    OutfitPicture = (PlacePictureFn)GetProcAddress(outfits, "B200Outfits_PlacePicture");
    SetOutfitPicture = (SetPlacePictureFn)GetProcAddress(outfits, "B200Outfits_SetPlacePicture");
    if (!OutfitPicture || !SetOutfitPicture) { OutfitPicture = 0; SetOutfitPicture = 0; }
}

// ================================================================ the list
// The scrolling places of the tray, 512 of them. Tray place 2 + k shows list place Offset + k (k < 7); while a
// list place is in the window, the tray's own place is the truth and the list's entry is stale.
struct Entry { int item; int uses; int picture; };
static Entry List[SLOT_LIST_PLACES];
static int Offset;
static const int kWindow = (int)SLOT_WINDOW_PLACES;
static const int kFirst = (int)SLOT_TRAY_FIRST_FREE;
static const int kMaxOffset = (int)SLOT_LIST_PLACES - (int)SLOT_WINDOW_PLACES;

static bool InWindow(int p) { return p >= Offset && p < Offset + kWindow; }

static unsigned CountHidden() {
    unsigned n = 0;
    for (int p = 0; p < (int)SLOT_LIST_PLACES; ++p) if (!InWindow(p) && List[p].item) ++n;
    return n;
}

static void Counted() {
    B200Slots_Status.offset = (unsigned)Offset;
    B200Slots_Status.hidden = CountHidden();
}

static void Clear() {
    for (unsigned p = 0; p < SLOT_LIST_PLACES; ++p) { List[p].item = 0; List[p].uses = 0; List[p].picture = -1; }
    Offset = 0;
    Counted();
}

// The list's first free place out of sight (the window's are the tray's: they are asked of the game), or -1.
static int FreeOutside() {
    for (int p = 0; p < (int)SLOT_LIST_PLACES; ++p) if (!InWindow(p) && !List[p].item) return p;
    return -1;
}

// The farthest the window may go: one empty place after the last item, as the Decorate drawer stops one empty
// cube after its last item; never less than where it is.
static int MaxOffset() {
    int last = -1;
    for (int p = 0; p < (int)SLOT_LIST_PLACES; ++p) {
        int item = InWindow(p) ? TrayItem((unsigned)(kFirst + p - Offset)) : List[p].item;
        if (item) last = p;
    }
    int most = last + 2 - kWindow;
    if (most < Offset) most = Offset;
    if (most > kMaxOffset) most = kMaxOffset;
    return most < 0 ? 0 : most;
}

static void Hint(unsigned place) { ((HintFn)SITE(TT_UPDATE_HINT))(Tray(), (int)place); }

// The seven tray places back into the list (each outfit's picture asked of Outfit Pictures first).
static void Stash() {
    AskOutfits();
    for (int k = 0; k < kWindow; ++k) {
        unsigned place = (unsigned)(kFirst + k);
        Entry &e = List[Offset + k];
        e.item = TrayItem(place);
        e.uses = TrayUses(place);
        e.picture = -1;
        if (OutfitPicture && IsOutfit(e.item)) {
            int picture = OutfitPicture((int)place);
            if (IsPicture(picture)) e.picture = picture;
        }
    }
}

// The seven tray places from the list (each place's picture given to Outfit Pictures: -1 forgets it).
static void Show() {
    AskOutfits();
    for (int k = 0; k < kWindow; ++k) {
        unsigned place = (unsigned)(kFirst + k);
        const Entry &e = List[Offset + k];
        SetTray(place, e.item, e.item ? e.uses : 0);
        if (SetOutfitPicture) SetOutfitPicture((int)place, e.item, IsOutfit(e.item) ? e.picture : -1);
        Hint(place);
    }
}

// Moves the window to list place `to` (kept within 0 .. kMaxOffset). False when nothing moved.
static bool ScrollTo(int to) {
    if (to < 0) to = 0;
    if (to > kMaxOffset) to = kMaxOffset;
    if (to == Offset || Busy()) return false;
    Stash();
    Offset = to;
    Show();
    ++B200Slots_Status.scrolls;
    Counted();
    return true;
}

// A player's scroll: never past one empty place after the last item.
static bool ScrollBy(int places) {
    int to = Offset + places;
    int most = MaxOffset();
    if (to > most) to = most;
    return ScrollTo(to);
}

// ================================================================ the wheel
// SDL 2.0.3's event watch sees every event the game's window gets, the mouse wheel too, which the game reads
// nowhere. A notch over the tray, while the tray is being drawn (the play screen), is kept here and used by the
// tray's next draw, on the game's own thread, so the places move only between frames.
static volatile LONG Wheel;
static volatile LONG LastX = -1, LastY = -1;
static volatile DWORD LastDraw;
static volatile LONG Drawn;

static bool OnTray(int x, int y) {
    const unsigned char *t = Tray();
    return x >= I32(t, SLOT_TRAY_HIT_LEFT) && x <= I32(t, SLOT_TRAY_HIT_RIGHT) && y >= I32(t, SLOT_TRAY_HIT_TOP)
        && y <= I32(t, SLOT_TRAY_HIT_BOTTOM);
}

static int __cdecl WheelWatch(void *, void *event) {
    if (!event || *(const unsigned *)event != SLOT_SDL_MOUSEWHEEL) return 1;
    int y = *(const int *)((const unsigned char *)event + SLOT_WHEEL_Y);
    if (!y || !Drawn || GetTickCount() - LastDraw > SLOT_DRAW_FRESH_MS) return 1;
    if (!OnTray((int)LastX, (int)LastY)) return 1;
    InterlockedExchangeAdd(&Wheel, y);
    return 1;
}

#ifndef B200SLOTS_TEST
typedef int (__cdecl *SdlWatchFn)(void *userdata, void *event);
typedef void (__cdecl *SdlAddEventWatchFn)(SdlWatchFn filter, void *userdata);

static void WatchWheel() {
    HMODULE sdl = GetModuleHandleA("SDL2.dll");
    SdlAddEventWatchFn add = sdl ? (SdlAddEventWatchFn)GetProcAddress(sdl, "SDL_AddEventWatch") : 0;
    if (!add) { Log("SDL2.dll has no SDL_AddEventWatch: the mouse wheel is not used"); return; }
    add(&WheelWatch, 0);
    B200Slots_Status.wheelWatch = 1;
}
#endif

// ================================================================ hooks
// CToolTray::AddItem and PickupTool: the game's own first free place; with the seven full and the list not, the
// window first scrolls to the list's first free place (it lands as the last of the seven, or the first when it is
// before the window), and the game's own answer is asked again.
static int __fastcall MakeRoom(void *tray, void *) {
    int place = NextAvailable(tray);
    if (place != -1 || tray != (void *)Tray() || Busy()) return place;
    int p = FreeOutside();
    if (p < 0) return -1;
    ScrollTo(p < Offset ? p : p - (kWindow - 1));
    return NextAvailable(tray);
}

// CToolTray::IsSlotAvailable: room in the seven, or anywhere in the list while nothing is in the hand (AddItem
// can then make room). Only its != -1 is used.
static int __fastcall HasRoom(void *tray, void *) {
    int place = NextAvailable(tray);
    if (place != -1 || tray != (void *)Tray() || Busy()) return place;
    return FreeOutside() >= 0 ? kFirst : -1;
}

// The store's ItemInTray(item): the game's own answer for the seven, then the list out of sight (the store outfit
// rows 12h..14h / 15h..17h are the tray's 49h / 4Ah, as the game itself asks).
static bool __fastcall InTray(void *tray, void *, int item) {
    if (NextInTray(tray, item)) return true;
    if (tray != (void *)Tray()) return false;
    int want = item;
    if (item >= (int)SLOT_STORE_MALE_FIRST && item <= (int)(SLOT_STORE_MALE_FIRST + SLOT_STORE_OUTFIT_SPAN))
        want = (int)SLOT_MALE_OUTFIT;
    else if (item >= (int)SLOT_STORE_FEMALE_FIRST && item <= (int)(SLOT_STORE_FEMALE_FIRST + SLOT_STORE_OUTFIT_SPAN))
        want = (int)SLOT_FEMALE_OUTFIT;
    for (int p = 0; p < (int)SLOT_LIST_PLACES; ++p) if (!InWindow(p) && List[p].item == want) return true;
    return false;
}

// CToolTray::Draw, from the play screen's draw: the wheel's notches since the last frame move the window first.
static void __fastcall DrawTray(void *tray, void *) {
    if (tray == (void *)Tray()) {
        LastDraw = GetTickCount();
        Drawn = 1;
        LONG notches = InterlockedExchange(&Wheel, 0);
        if (notches && !Busy() && ScrollBy(-(int)notches)) B200Slots_Status.wheel += (unsigned)(notches < 0 ? -notches : notches);
    }
    NextDraw(tray);
}

// The drag: a press on an empty place of the seven (the Decorate drawer is dragged from anywhere but an item),
// while nothing is in the hand and there is something to scroll to.
static bool Dragging;
static int DragY;

static int PlaceAt(int y) {
    const unsigned char *t = Tray();
    int h = I32(t, SLOT_TRAY_HEIGHT);
    int rel = y - I32(t, SLOT_TRAY_TOP);
    if (h <= 0 || rel < 0) return -1;
    int place = rel / h;
    return place < I32(t, SLOT_TRAY_COUNT) && place < (int)SLOT_TRAY_PLACES ? place : -1;
}

static bool ButtonDown() {
    int button = GetSystemMetrics(SM_SWAPBUTTON) ? VK_RBUTTON : VK_LBUTTON;
    return (GetAsyncKeyState(button) & 0x8000) != 0;
}

static bool __fastcall MouseDown(void *tray, void *, int x, int y) {
    LastX = x;
    LastY = y;
    if (tray == (void *)Tray() && !Busy() && OnTray(x, y)) {
        int place = PlaceAt(y);
        if (place >= kFirst && !TrayItem((unsigned)place) && (CountHidden() || Offset)) {
            Dragging = true;
            DragY = y;
            return true;
        }
    }
    return NextMouseDown(tray, x, y);
}

static bool __fastcall MouseMove(void *tray, void *, int x, int y) {
    LastX = x;
    LastY = y;
    if (Dragging && tray == (void *)Tray()) {
        if (!ButtonDown()) {
            Dragging = false;
            return NextMouseMove(tray, x, y);
        }
        int h = I32(Tray(), SLOT_TRAY_HEIGHT);
        if (h > 0) {
            int steps = (DragY - y) / h;            // up the screen shows the places further down the list
            if (steps) {
                ScrollBy(steps);
                DragY -= steps * h;
            }
        }
        return true;
    }
    return NextMouseMove(tray, x, y);
}

static bool __fastcall MouseUp(void *tray, void *, int x, int y) {
    if (Dragging && tray == (void *)Tray()) {
        Dragging = false;
        return true;
    }
    return NextMouseUp(tray, x, y);
}

static unsigned long long ShutHash;     // the save a file found shut was loaded with, ShutSize bytes long
static unsigned ShutSize;               // (0: not known, or a new family since)
// CToolTray::Reset from a new family or a new game: the list goes with the tray.
static void __fastcall ResetTray(void *tray, void *) {
    if (tray == (void *)Tray()) {
        Clear();
        ShutSize = 0;
        Dragging = false;
        InterlockedExchange(&Wheel, 0);
    }
    NextReset(tray);
}

// ================================================================ the sidecar
// Little-endian, all fields 32-bit unless said otherwise:
//   0  "VF2SLOTS"          8  version (1)       12 "VF2B200\0"        20 file size
//   24 save file FNV-1a 64 (8)                 32 save file size
//   36 what it describes: the tray's 9 places as the save holds them (item, uses; an item LoadState would not
//      keep is 0): 72 bytes
//   108 the window's place (Offset)            112 the count of records
//   116 the records, 16 bytes each: list place (out of the window), item, uses, picture (-1: not known)
//   then the FNV-1a 64 of every byte before it (8).
static const unsigned kBind = 36;
static const unsigned kBindSize = SLOT_TRAY_PLACES * 8;
static const unsigned kOffsetAt = kBind + kBindSize;
static const unsigned kCountAt = kOffsetAt + 4;
static const unsigned kRecords = SLOT_SIDECAR_HEADER;
static const unsigned kMaxRecords = SLOT_LIST_PLACES - SLOT_WINDOW_PLACES;
static const unsigned kMaxFileSize = kRecords + kMaxRecords * SLOT_SIDECAR_RECORD + 8;
static unsigned char FileBuffer[kMaxFileSize];
static unsigned char ReadBuffer[0x10000];

struct Sidecar {
    unsigned long long saveHash;
    unsigned saveSize;
    unsigned char bind[kBindSize];
    int offset;
    Entry list[SLOT_LIST_PLACES];
};
static Sidecar Loaded;

static const unsigned long long kFnvBasis = 0xCBF29CE484222325ull;
static const unsigned long long kFnvPrime = 0x100000001B3ull;

static unsigned long long Fnv(unsigned long long h, const unsigned char *p, unsigned n) {
    for (unsigned i = 0; i < n; ++i) { h ^= p[i]; h *= kFnvPrime; }
    return h;
}

static void Put32(unsigned char *p, unsigned v) { p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24); }
static unsigned Get32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((unsigned)p[3] << 24); }

// The tray as a save holds it, as it is in memory now. After a save it is what the save holds; after a load it is
// what the load made of it (CToolTray::LoadState keeps an item 0..E0h and makes anything else 0).
static void Binding(unsigned char *out) {
    for (unsigned k = 0; k < SLOT_TRAY_PLACES; ++k) {
        int item = TrayItem(k);
        if (item < 0 || item >= (int)SLOT_TRAY_ITEM_LIMIT) item = 0;
        Put32(out + k * 8, (unsigned)item);
        Put32(out + k * 8 + 4, (unsigned)TrayUses(k));
    }
}

static bool Binds(const Sidecar &file) {
    static unsigned char now[kBindSize];
    Binding(now);
    for (unsigned i = 0; i < kBindSize; ++i) if (now[i] != file.bind[i]) return false;
    return true;
}

// What reading a file found. FILE_SHUT: it is there but could not be opened or read (another program holds it: a
// backup tool, a virus scan, a cloud sync). A shut file is never judged damaged, never set aside and never
// replaced; only a file that opened and then failed validation is damaged.
enum { FILE_MISSING = 0, FILE_OK = 1, FILE_DAMAGED = -1, FILE_SHUT = -2, FILE_FOREIGN = -3 };

static const unsigned kOpenTries = 5;          // about a second in all
static const DWORD kOpenWaitMs[4] = { 10, 40, 200, 750 };   // about a second in all, as before; a short hold waits 10 ms, not 250

static bool Transient(DWORD e) {
    return e == ERROR_SHARING_VIOLATION || e == ERROR_LOCK_VIOLATION || e == ERROR_ACCESS_DENIED;
}

// Opens for reading, trying a file another program holds open again a few times.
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
// (../common/save_layout.h): <save folder>\Virtual Families 2 Patcher Data\Item Slots\<save file name>.dat, or the
// same name in the save's own Virtual Families 2 Patcher\Save <S>\Data\Item Slots. `folder` (optional) receives
// the folder it is in; `link` (optional, kSidecarPathCap) the link that kept it out of the save's own folder.
static bool SidecarPath(void *state, int slot, char *out, unsigned cap, char *saveOut, char *folder,
                        char *link = 0) {
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[SLOT_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save) return false;
    unsigned n = Length(save);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    if (saveOut) Copy(saveOut, save, n + 1);
    if (!vf2_layout_place(save, VF2_KIND_ITEM_SLOTS, out, cap, 0, link, link ? kSidecarPathCap : 0)) return false;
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

static void EnsureFolders(const char *slots) {
    char path[kSidecarPathCap];
    unsigned n = Length(slots);
    if (n + 1 >= kSidecarPathCap) return;
    Copy(path, slots, n + 1);
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != '\\') --cut;
    if (cut > 1) {
        path[cut - 1] = 0;
        vf2_long_CreateDirectory(path, 0);   // the Patcher Data folder, or the save's own Data (an existing one is fine)
        path[cut - 1] = '\\';
    }
    vf2_long_CreateDirectory(path, 0);
}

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
    static const unsigned char magic[8] = { 'V', 'F', '2', 'S', 'L', 'O', 'T', 'S' };
    static const unsigned char tag[8] = { 'V', 'F', '2', 'B', '2', '0', '0', 0 };
    for (unsigned k = 0; k < 8; ++k) if (FileBuffer[k] != magic[k] || FileBuffer[12 + k] != tag[k]) return FILE_DAMAGED;
    unsigned count = Get32(FileBuffer + kCountAt);
    if (Get32(FileBuffer + 8) != SLOT_SIDECAR_VERSION || Get32(FileBuffer + 20) != got || count > kMaxRecords
        || got != kRecords + count * SLOT_SIDECAR_RECORD + 8)
        return FILE_DAMAGED;
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, got - 8);
    if (Get32(FileBuffer + got - 8) != (unsigned)sum || Get32(FileBuffer + got - 4) != (unsigned)(sum >> 32))
        return FILE_DAMAGED;
    int offset = (int)Get32(FileBuffer + kOffsetAt);
    if (offset < 0 || offset > kMaxOffset) return FILE_DAMAGED;
    out->saveHash = Get32(FileBuffer + 24) | ((unsigned long long)Get32(FileBuffer + 28) << 32);
    out->saveSize = Get32(FileBuffer + 32);
    Copy(out->bind, FileBuffer + kBind, kBindSize);
    out->offset = offset;
    for (unsigned p = 0; p < SLOT_LIST_PLACES; ++p) { out->list[p].item = 0; out->list[p].uses = 0; out->list[p].picture = -1; }
    for (unsigned r = 0; r < count; ++r) {
        const unsigned char *rec = FileBuffer + kRecords + r * SLOT_SIDECAR_RECORD;
        int place = (int)Get32(rec);
        int item = (int)Get32(rec + 4);
        int uses = (int)Get32(rec + 8);
        int picture = (int)Get32(rec + 12);
        // A place out of the window, once; an item the game keeps; a picture only for an outfit, a body row.
        if (place < 0 || place >= (int)SLOT_LIST_PLACES || (place >= offset && place < offset + kWindow)
            || out->list[place].item || !KeptItem(item) || (picture != -1 && (!IsOutfit(item) || !IsPicture(picture))))
            return FILE_DAMAGED;
        out->list[place].item = item;
        out->list[place].uses = uses;
        out->list[place].picture = picture;
    }
    return FILE_OK;
}

static bool WriteSidecar(const char *path, const char *folder, const char *link, unsigned long long saveHash,
                         unsigned saveSize) {
    unsigned count = 0;
    for (int p = 0; p < (int)SLOT_LIST_PLACES; ++p) {
        if (InWindow(p) || !KeptItem(List[p].item)) continue;
        unsigned char *rec = FileBuffer + kRecords + count * SLOT_SIDECAR_RECORD;
        Put32(rec, (unsigned)p);
        Put32(rec + 4, (unsigned)List[p].item);
        Put32(rec + 8, (unsigned)List[p].uses);
        Put32(rec + 12, (unsigned)(IsOutfit(List[p].item) && IsPicture(List[p].picture) ? List[p].picture : -1));
        ++count;
    }
    unsigned size = kRecords + count * SLOT_SIDECAR_RECORD + 8;
    Zero(FileBuffer, kRecords);
    Copy(FileBuffer, "VF2SLOTS", 8);
    Put32(FileBuffer + 8, SLOT_SIDECAR_VERSION);
    Copy(FileBuffer + 12, "VF2B200\0", 8);
    Put32(FileBuffer + 20, size);
    Put32(FileBuffer + 24, (unsigned)saveHash);
    Put32(FileBuffer + 28, (unsigned)(saveHash >> 32));
    Put32(FileBuffer + 32, saveSize);
    Binding(FileBuffer + kBind);
    Put32(FileBuffer + kOffsetAt, (unsigned)Offset);
    Put32(FileBuffer + kCountAt, count);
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

// The file's list becomes the DLL's (the file describes the tray exactly as it is now).
static void Adopt(const Sidecar &file) {
    Clear();
    Offset = file.offset;
    for (unsigned p = 0; p < SLOT_LIST_PLACES; ++p) if (!InWindow((int)p)) List[p] = file.list[p];
    Counted();
}

// FILE_OK only when the file validates and was written with `save` as it is on disk now; FILE_FOREIGN when it
// validates but belongs to another save (or to none); FILE_SHUT when either could not be read.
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
    B200Slots_Status.lastLoad = 4;
    if (!SidecarPath(state, slot, path, sizeof(path), save, folder)) return;
    unsigned long long hash = 0;
    unsigned size = 0;
    bool hashed = HashFile(save, &hash, &size) == FILE_OK;
    int r = ReadSidecar(path, &Loaded);
    if (r == FILE_SHUT) {
        ShutSlot = slot;
        ShutHash = hash;
        ShutSize = hashed ? size : 0;
        B200Slots_Status.lastLoad = 6;
        Log("slot %u: the item slots file could not be opened (in use?); it is left as it is", (unsigned)slot);
    } else if (r == FILE_DAMAGED) {
        bool moved = MoveAside(path);
        B200Slots_Status.lastLoad = moved ? 5 : 7;
        Log(moved ? "slot %u: an unreadable item slots file was moved aside"
                  : "slot %u: an unreadable item slots file could not be moved aside (Windows error %u); it is left as it is",
            (unsigned)slot, AsideError);
    }
    if (r == FILE_OK && hashed && Loaded.saveHash == hash && Loaded.saveSize == size && Binds(Loaded)) {
        Adopt(Loaded);
        B200Slots_Status.lastLoad = 1;
        Log("slot %u: %u items out of sight from the file", (unsigned)slot, B200Slots_Status.hidden);
        return;
    }
    // The game's own backup (slot + 20) is the previous save: a restored backup has its file there.
    static Sidecar backupFile;
    if (hashed && SidecarPath(state, slot + (int)SLOT_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0)
        && ReadSidecar(backup, &backupFile) == FILE_OK && backupFile.saveHash == hash && backupFile.saveSize == size
        && Binds(backupFile)) {
        Adopt(backupFile);
        if (r != FILE_SHUT) B200Slots_Status.lastLoad = 2;
        Log("slot %u: %u items out of sight from the backup's file", (unsigned)slot, B200Slots_Status.hidden);
        return;
    }
    // The same save changed by a tool that leaves the tray alone (Rename Family, Game Speed): the file no longer
    // hashes the same, but the nine places are exactly the ones it describes.
    if (r == FILE_OK && Binds(Loaded)) {
        Adopt(Loaded);
        B200Slots_Status.lastLoad = 3;
        Log("slot %u: %u items out of sight from the file of this tray (the save file was changed)",
            (unsigned)slot, B200Slots_Status.hidden);
    }
}

static bool __fastcall LoadHook(void *state, void *, int slot) {
    if (slot <= 0) return NextLoad(state, slot);            // the settings file
    // Whatever the load makes of the tray, the list held now is not that save's.
    Clear();
    Dragging = false;
    InterlockedExchange(&Wheel, 0);
    bool loaded = NextLoad(state, slot);
    if (loaded) AfterLoad(state, slot);
    return loaded;
}

// Before the game's own save rotates its files (it removes the save at slot + 20 and renames this slot's save to
// it), the two files are checked. Only a file that validated and belongs to its save is rotated with it (or removed
// with it); a damaged or foreign one is set aside; a shut one is left as it is, and while this slot's is shut no
// file is written for it. Returns false when none may be written.
static bool RotateSidecars(int slot, const char *path, const char *save, const char *backup, const char *backupSave) {
    static Sidecar mineFile, oldFile;
    int mine = Classify(path, save, &mineFile);
    bool backups = mine == FILE_FOREIGN && Describes(mineFile, backupSave) == FILE_OK;
    if (ShutSlot == slot && mine != FILE_SHUT) {         // read at last: what it holds for the save that was loaded
        ShutSlot = -1;
        // Its items out of sight: the whole list when nothing changed, else each in a free place.
        const bool his = (mine == FILE_OK || mine == FILE_FOREIGN) && ShutSize && mineFile.saveHash == ShutHash
            && mineFile.saveSize == ShutSize;
        if (his && !CountHidden() && Binds(mineFile)) {
            Adopt(mineFile);
        } else if (his) {
            for (unsigned p = 0; p < SLOT_LIST_PLACES; ++p) {
                const int to = mineFile.list[p].item ? FreeOutside() : -1;
                if (to >= 0) List[to] = mineFile.list[p];
            }
            Counted();
        }
    }
    if (mine == FILE_SHUT || ShutSlot == slot) {
        Log("slot %u: the item slots file could not be opened (in use?); it is left as it is", (unsigned)slot);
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
            Log("slot %u: an item slots file could not be moved aside (Windows error %u); it is left as it is",
                (unsigned)slot, AsideError);
            return false;
        }
    }
    vf2_layout_moved(path);         // rotated or set aside, maybe none written now: no earlier copy takes its place
    return true;
}

static bool __fastcall SaveHook(void *state, void *, int slot) {
    if (slot <= 0) return NextSave(state, slot);            // the settings file
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap], link[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    bool named = SidecarPath(state, slot, path, sizeof(path), save, folder, link)
        && SidecarPath(state, slot + (int)SLOT_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0);
    bool writable = named && RotateSidecars(slot, path, save, backup, backupSave);
    bool saved = NextSave(state, slot);
    if (!saved || !named) return saved;
    if (!writable) { B200Slots_Status.lastSave = 4; return saved; }
    Counted();
    if (!B200Slots_Status.hidden) { B200Slots_Status.lastSave = 2; return saved; }
    unsigned long long hash = 0;
    unsigned size = 0;
    if (HashFile(save, &hash, &size) == FILE_OK && WriteSidecar(path, folder, link, hash, size)) {
        B200Slots_Status.lastSave = 1;
        if (link[0]) LogLink(link, path);
    } else {
        B200Slots_Status.lastSave = 3;
        static char why[64];                        // static: the test build keeps the line's text
        Log("slot %u: the item slots file could not be written (%s)", (unsigned)slot, 0,
            vf2_long_write_why(why, sizeof(why), WriteError, WriteDone, WriteSize));
    }
    return saved;
}

// ================================================================ plan and install
static const unsigned kMaxWrites = 16;

struct HookWrite {
    unsigned va;
    unsigned len;          // 5 (a call) or 4 (a vtable slot)
    bool data;
    unsigned char bytes[5];
    unsigned char original[5];
};

struct Plan {
    HookWrite writes[kMaxWrites];
    unsigned count;
};

static void *CallHandler(unsigned site) {
    switch (site) {
    case SLOT_SITE_CALL_ADD_AVAILABLE: return (void *)&MakeRoom;
    case SLOT_SITE_CALL_PICKUP_AVAILABLE: return (void *)&MakeRoom;
    case SLOT_SITE_CALL_IS_AVAILABLE: return (void *)&HasRoom;
    case SLOT_SITE_CALL_ITEM_IN_TRAY: return (void *)&InTray;
    case SLOT_SITE_CALL_DRAW: return (void *)&DrawTray;
    case SLOT_SITE_CALL_MOUSE_DOWN: return (void *)&MouseDown;
    case SLOT_SITE_CALL_MOUSE_MOVE: return (void *)&MouseMove;
    case SLOT_SITE_CALL_MOUSE_UP: return (void *)&MouseUp;
    case SLOT_SITE_CALL_RESET_NEW_FAMILY: return (void *)&ResetTray;
    case SLOT_SITE_CALL_RESET_NEW_GAME: return (void *)&ResetTray;
    }
    return 0;
}

static void SetCallNext(unsigned site, unsigned target) {
    switch (site) {
    case SLOT_SITE_CALL_ADD_AVAILABLE:
    case SLOT_SITE_CALL_PICKUP_AVAILABLE:
    case SLOT_SITE_CALL_IS_AVAILABLE: NextAvailable = (AvailableFn)target; break;
    case SLOT_SITE_CALL_ITEM_IN_TRAY: NextInTray = (InTrayFn)target; break;
    case SLOT_SITE_CALL_DRAW: NextDraw = (TrayFn)target; break;
    case SLOT_SITE_CALL_MOUSE_DOWN: NextMouseDown = (MouseFn)target; break;
    case SLOT_SITE_CALL_MOUSE_MOVE: NextMouseMove = (MouseFn)target; break;
    case SLOT_SITE_CALL_MOUSE_UP: NextMouseUp = (MouseFn)target; break;
    case SLOT_SITE_CALL_RESET_NEW_FAMILY:
    case SLOT_SITE_CALL_RESET_NEW_GAME: NextReset = (TrayFn)target; break;
    }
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

// A vtable slot holds the stock function, or a handler outside the executable (another companion DLL's): either is
// chained to.
static bool SlotChain(unsigned slotVa, unsigned stock, unsigned *now) {
    *now = *(const unsigned *)slotVa;
    return *now == stock || (*now && !InImage(*now));
}

// Builds every write (nothing of the game is written here).
static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(SLOT_CALL_HOOKS) / sizeof(SLOT_CALL_HOOKS[0]); ++h) {
        const SlotCallHook &hook = SLOT_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void *handler = CallHandler(hook.site);
        if (!handler || *(const unsigned char *)site != 0xE8) return false;
        unsigned target = site + 5 + *(const unsigned *)(site + 1);
        if (target != Sites[hook.function]) return false;     // another DLL took this call: leave it alone
        SetCallNext(hook.site, target);
        HookWrite *w = AddWrite(plan, site, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE8;
        *(int *)(w->bytes + 1) = (int)((unsigned)handler - (site + 5));
    }
    unsigned vt = SITE(GS_VTABLE);
    unsigned load = 0, save = 0;
    if (!SlotChain(vt + SLOT_GS_LOAD_VSLOT, SITE(GS_LOAD), &load)) return false;
    if (!SlotChain(vt + SLOT_GS_SAVE_VSLOT, SITE(GS_SAVE), &save)) return false;
    NextLoad = (GameStateSlotFn)load;
    NextSave = (GameStateSlotFn)save;
    HookWrite *wl = AddWrite(plan, vt + SLOT_GS_LOAD_VSLOT, 4, true);
    if (!wl) return false;
    *(unsigned *)wl->bytes = (unsigned)&LoadHook;
    HookWrite *ws = AddWrite(plan, vt + SLOT_GS_SAVE_VSLOT, 4, true);
    if (!ws) return false;
    *(unsigned *)ws->bytes = (unsigned)&SaveHook;
    return true;
}

// -1 = could not be proved (nothing planned); 1 = planned.
static int BuildPlan(Plan &plan) {
    plan.count = 0;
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
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < w.len; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        if (!WriteCode(w, w.bytes)) {
            Log("write %u failed; restoring the earlier writes", i);
            // this write too: it may be in place with only its page's protection not put back
            for (unsigned j = 0; j <= i; ++j) WriteCode(plan.writes[j], plan.writes[j].original);
            B200Slots_Status.writeMask = 0;
            return false;
        }
        B200Slots_Status.writeMask |= 1u << i;
    }
    return true;
}

// The installed writes (0 until every one is written).
static const Plan *Applied;

// For vf2outfits_b200.dll, which proves the game after this DLL changed its calls: the game's own target of a call
// this DLL retargeted (from the bytes it replaced), 0 for any other address.
extern "C" __declspec(dllexport) unsigned __cdecl B200Slots_StockTarget(unsigned site) {
    if (!Applied) return 0;
    for (unsigned i = 0; i < Applied->count; ++i) {
        const HookWrite &w = Applied->writes[i];
        if (!w.data && w.va == site && w.original[0] == 0xE8) return site + 5 + *(const unsigned *)(w.original + 1);
    }
    return 0;
}

// Called once by vf2outfits_b200.dll, on the game's thread, before the game loop starts. The file being here is
// the setting: the patcher puts it beside vf2outfits_b200.dll only while Scrollable Item Slots is on.
extern "C" __declspec(dllexport) int __cdecl B200Slots_Startup() {
    static bool started = false;
    if (started) return B200Slots_Status.installed ? 1 : 0;
    started = true;
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 0;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return 0;
    Folder[cut] = 0;
    Log("vf2slots_b200 started");
    Clear();
    static Plan plan;
    if (BuildPlan(plan) < 0) { Log("the executable could not be proved: installing nothing"); return 0; }
    B200Slots_Status.resolved = 1;
    if (!Apply(plan)) return 0;
    Applied = &plan;
    B200Slots_Status.installed = 1;
    Log("Scrollable Item Slots installed (%u writes)", plan.count);
#ifndef B200SLOTS_TEST
    WatchWheel();
#endif
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200SLOTS_TEST
extern "C" __declspec(dllexport) void __cdecl B200Slots_TestLastLog(unsigned *out) {
    out[0] = (unsigned)TestLogFormat;
    out[1] = TestLogA;
    out[2] = TestLogB;
    out[3] = (unsigned)TestLogText;
}
extern "C" __declspec(dllexport) unsigned __cdecl B200Slots_TestScanAddress() { return (unsigned)&ScanPattern; }
extern "C" __declspec(dllexport) void __cdecl B200Slots_TestSetModule(unsigned module) { ThisModule = (HMODULE)module; }
extern "C" __declspec(dllexport) void __cdecl B200Slots_TestSites(unsigned *out) {
    for (unsigned i = 0; i < SLOT_SITE_COUNT; ++i) out[i] = Sites[i];
}
// Plans without writing. out: [status, count, then per write: va, len, data, bytes0..3, byte4].
extern "C" __declspec(dllexport) int __cdecl B200Slots_TestPlan(unsigned *out) {
    static Plan plan;
    int built = BuildPlan(plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 5 + 0] = plan.writes[i].va;
        out[2 + i * 5 + 1] = plan.writes[i].len;
        out[2 + i * 5 + 2] = plan.writes[i].data ? 1u : 0u;
        out[2 + i * 5 + 3] = *(unsigned *)plan.writes[i].bytes;
        out[2 + i * 5 + 4] = plan.writes[i].bytes[4];
    }
    if (built > 0) Clear();
    return built;
}
// The list: out[0] = Offset, then (item, uses, picture) for each of the 512 places (the window's are stale).
extern "C" __declspec(dllexport) void __cdecl B200Slots_TestList(int *out) {
    out[0] = Offset;
    for (unsigned p = 0; p < SLOT_LIST_PLACES; ++p) {
        out[1 + p * 3] = List[p].item;
        out[2 + p * 3] = List[p].uses;
        out[3 + p * 3] = List[p].picture;
    }
}
// One SDL mouse wheel event (type 403h, y at +14h) through the event watch, as SDL2.dll gives it.
extern "C" __declspec(dllexport) int __cdecl B200Slots_TestWheel(int y) {
    unsigned event[14];
    for (unsigned i = 0; i < 14; ++i) event[i] = 0;
    event[0] = SLOT_SDL_MOUSEWHEEL;
    event[SLOT_WHEEL_Y / 4] = (unsigned)y;
    return WheelWatch(0, event);
}
#endif
