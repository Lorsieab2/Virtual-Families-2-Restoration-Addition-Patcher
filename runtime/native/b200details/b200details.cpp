// vf2details_b200.dll -- "Full Names on the Details Screen", the companion DLL for the B200 Virtual Families 2
// executable (the Virtual Villagers Fun Patcher's "Full Names on the Details Screen", vv*_details_full_names, and the
// Virtual Families Patcher's FullNamesOnDetailsScreen). One fix, one DLL: nothing else is installed here. The
// setting full_names_on_details_screen (its own row, on by default; it needs Fix Vanilla Game Bugs):
// vf2outfits_b200.dll, which the executable's loader starts while Fix Vanilla Game Bugs is on, starts this DLL
// (StartFixCompanion) when it is there; the patcher ships it only with both settings on.
//
// The stock bug (runtime/b200_details_sites.py has every step; tests/test_b200_details_names.py runs the game's own
// code): the Details screen's name box is 147 pixels wide (21 spaces of the window's font), its Draw deletes bytes
// from the end of the box's own text until the text fits, and the screen copies the box back into the member (18
// bytes, then CFamilyTree::ChangeName and strncpy) when it closes and before another member is picked. So merely
// opening the screen cut, for good, every name wider than the box and every name longer than 18 bytes.
//
// The fix, at the game's four calls (no other byte of the game is changed until the first fill):
//   * the two fills (Activate, UpdateSelection: ldwTextControl::SetText(villager name)): the box gets the name as
//     before and is then made DN_DETAILS_BOX_WIDTH wide (the name plate), centred where it was;
//   * at the first fill the DLL decides, once: when the box Draw's first 7 bytes are still the stock ones (no
//     Unicode setting is installed; the Unicode text DLL, started after this one, keeps and fits the whole name
//     itself and hooks those bytes), it hooks them (mode 2); otherwise the wider box is all it does (mode 1);
//   * mode 2: the box's Draw draws a copy that fits (its start with "...", or the end that fits while the box has
//     the caret and its text is no longer the name it was given), never cutting the box's own text; each fill notes
//     the text the box was given and puts its limit back to 18 bytes (the stock SetText raises it to a longer
//     text's length; the copy back keeps 18); the two copies back (Done, UpdateSelection: GetText(local, 13h)) give
//     "" while the box holds exactly that text, and the game then skips both copies (cmp byte [local], 0; je), so
//     the name, the Family Tree's copy and the save stay exactly as they were. A changed name is stored as before.
// "..." because the game's fonts have no glyph for the Windows-1252 ellipsis (85h maps to none in Segoe32Bold).
//
// The B200 executable is RELOCATED and each matrix variant links to different addresses, so this DLL holds NO game
// address: b200details_sites.h (generated and proved by runtime/tools/gen_b200_details_sites.py) holds pinned runs
// with wildcards, and Resolve() finds every run exactly once in the live image. All or nothing: resolve -> plan ->
// apply; every hooked call must go to the function the pins derive.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200details_sites.h"

// ---------------------------------------------------------------- status
// mode: 0 no fill yet, 1 the wider box only (the box Draw was not the stock one), 2 the whole fix.
struct DnStatus { unsigned magic, version, resolved, installed, writeMask, mode, fills, kept; };
extern "C" __declspec(dllexport) volatile DnStatus B200Details_Status = { DN_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0 };

static unsigned Sites[DN_SITE_COUNT];
#define SITE(name) (Sites[DN_SITE_##name])

// ================================================================ small helpers (no C runtime)
static unsigned Len(const char *s, unsigned max) { unsigned n = 0; while (n < max && s[n]) ++n; return n; }
static bool Equal(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && a[i] == b[i]) ++i;
    return a[i] == b[i];
}
static bool Same(const unsigned char *a, const unsigned char *b, unsigned n) {
    for (unsigned i = 0; i < n; ++i) if (a[i] != b[i]) return false;
    return true;
}
static int &Field(unsigned char *impl, unsigned off) { return *(int *)(impl + off); }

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

static const unsigned kPinCount = sizeof(DN_PINS) / sizeof(DN_PINS[0]);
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
        const DnPin &pin = DN_PINS[i];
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
    bool have[DN_SITE_COUNT];
    for (unsigned i = 0; i < DN_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(DN_EVIDENCE) / sizeof(DN_EVIDENCE[0]); ++e) {
        const DnEvidence &ev = DN_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : CallTarget(at);
        if (!v || !InImage(v)) return false;
        if (have[ev.site] && Sites[ev.site] != v) return false;
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < DN_SITE_COUNT; ++i) if (!have[i]) return false;
    return true;
}

// ================================================================ the game's functions
typedef void (__thiscall *SetTextFn)(void *control, const char *text);
typedef void (__thiscall *GetTextFn)(void *control, char *buffer, int size);
typedef void *(__cdecl *WindowGetFn)();
typedef void *(__thiscall *WindowFontFn)(void *window);
typedef int (__thiscall *WidthFn)(void *font, const char *text, float scale);
typedef void (__thiscall *DrawFn)(void *impl);

static const unsigned char kDrawHead[DN_DRAW_STEAL] = { 0x55, 0x8B, 0xEC, 0x83, 0xEC, 0x38, 0x56 };
static DrawFn DrawStock;                        // the 7 stock bytes, then a jmp to Draw + 7

// ================================================================ the box
static unsigned char *gImpl;                    // the Details box's ldwTextControlImpl
static char gGiven[64];                         // the text the box was given by the last fill
static bool gGivenOk;

static unsigned char *ImplOf(void *control) {
    return control ? *(unsigned char **)((unsigned char *)control + DN_CONTROL_IMPL) : 0;
}

static void Widen(unsigned char *impl) {
    int left = Field(impl, DN_TEXT_LEFT), right = Field(impl, DN_TEXT_RIGHT);
    if (right - left >= (int)DN_DETAILS_BOX_WIDTH) return;
    int wide = (left + right - (int)DN_DETAILS_BOX_WIDTH) / 2;
    Field(impl, DN_TEXT_LEFT) = wide;
    Field(impl, DN_TEXT_RIGHT) = wide + (int)DN_DETAILS_BOX_WIDTH;
}

static int Width(void *font, float scale, const char *text) {
    return text[0] ? ((WidthFn)SITE(FONT_GET_WIDTH))(font, text, scale) : 0;
}

// The copy the box draws: `text` when it fits `room`, else (typing) its end that fits, else its start that fits with
// "...", trailing spaces dropped. 0 when not even "..." fits.
static const char *Fitted(void *font, float scale, const char *text, int room, bool typing) {
    static char copy[0x100];
    unsigned n = Len(text, sizeof copy);
    if (n + 4 > sizeof copy || Width(font, scale, text) <= room) return text;
    if (typing) {
        for (unsigned start = 1; start < n; ++start)
            if (Width(font, scale, text + start) <= room) return text + start;
        return 0;
    }
    for (unsigned keep = n; keep-- > 0;) {
        unsigned k = keep;
        while (k > 0 && text[k - 1] == ' ') --k;
        for (unsigned i = 0; i < k; ++i) copy[i] = text[i];
        copy[k] = '.'; copy[k + 1] = '.'; copy[k + 2] = '.'; copy[k + 3] = 0;
        if (Width(font, scale, copy) <= room) return copy;
    }
    return 0;
}

// ldwTextControlImpl::Draw (thiscall, no argument, plain ret), mode 2: its first 7 bytes jump here.
static void __fastcall BoxDraw(unsigned char *impl) {
    char *text = impl == gImpl ? *(char **)(impl + DN_TEXT_TEXT) : 0;
    if (!text || !impl[DN_TEXT_EDITABLE] || impl[DN_TEXT_PASSWORD]) { DrawStock(impl); return; }
    void *font = *(void **)(impl + DN_TEXT_FONT);
    if (!font) {
        void *window = ((WindowGetFn)SITE(WINDOW_GET))();
        font = window ? ((WindowFontFn)SITE(WINDOW_FONT))(window) : 0;
    }
    int room = Field(impl, DN_TEXT_RIGHT) - Field(impl, DN_TEXT_LEFT);
    if (Field(impl, DN_TEXT_JUSTIFY) != 1) room -= Field(impl, DN_TEXT_INSET);
    bool typing = impl[DN_TEXT_FOCUS] && !(gGivenOk && Equal(text, gGiven));
    const char *shown = font ? Fitted(font, *(float *)(impl + DN_TEXT_SCALE), text, room, typing) : text;
    if (!shown || shown == text) { DrawStock(impl); return; }
    *(const char **)(impl + DN_TEXT_TEXT) = shown;
    DrawStock(impl);
    *(char **)(impl + DN_TEXT_TEXT) = text;
}

static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned n) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, n, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < n; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, n, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, n);
    return restored != FALSE;
}

// Once, at the first fill: every companion has started by then, the Unicode text DLL among them.
static void Decide() {
    if (B200Details_Status.mode) return;
    B200Details_Status.mode = 1;
    unsigned draw = SITE(BOX_DRAW);
    if (!Same((const unsigned char *)draw, kDrawHead, DN_DRAW_STEAL)) return;   // the Unicode long names draw it
    unsigned char *tramp = (unsigned char *)VirtualAlloc(0, 16, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!tramp) return;
    for (unsigned i = 0; i < DN_DRAW_STEAL; ++i) tramp[i] = kDrawHead[i];
    tramp[DN_DRAW_STEAL] = 0xE9;
    *(int *)(tramp + DN_DRAW_STEAL + 1) = (int)(draw + DN_DRAW_STEAL - ((unsigned)tramp + DN_DRAW_STEAL + 5));
    FlushInstructionCache(GetCurrentProcess(), tramp, 16);
    DrawStock = (DrawFn)(void *)tramp;
    unsigned char jump[DN_DRAW_STEAL] = { 0xE9, 0, 0, 0, 0, 0x90, 0x90 };
    *(int *)(jump + 1) = (int)((unsigned)&BoxDraw - (draw + 5));
    if (WriteCode(draw, jump, DN_DRAW_STEAL)) B200Details_Status.mode = 2;
}

// The two fills (ldwTextControl::SetText, thiscall, ret 4).
static void __fastcall Fill(void *control, void *, const char *text) {
    ((SetTextFn)SITE(SET_TEXT))(control, text);
    unsigned char *impl = ImplOf(control);
    if (!impl) return;
    ++B200Details_Status.fills;
    Widen(impl);
    Decide();
    gImpl = impl;
    gGivenOk = false;
    if (B200Details_Status.mode != 2) return;
    const char *now = *(const char **)(impl + DN_TEXT_TEXT);
    unsigned n = now ? Len(now, sizeof gGiven) : sizeof gGiven;
    if (n < sizeof gGiven) {
        for (unsigned i = 0; i <= n; ++i) gGiven[i] = now[i];
        gGivenOk = true;
    }
    if (Field(impl, DN_TEXT_LIMIT) > (int)DN_TYPED_BYTES) Field(impl, DN_TEXT_LIMIT) = (int)DN_TYPED_BYTES;
}

// The two copies back (ldwTextControl::GetText(buffer, size), thiscall, ret 8).
static void __fastcall Keep(void *control, void *, char *buffer, int size) {
    unsigned char *impl = ImplOf(control);
    const char *now = impl ? *(const char **)(impl + DN_TEXT_TEXT) : 0;
    if (B200Details_Status.mode == 2 && size > 0 && gGivenOk && impl == gImpl && now && Equal(now, gGiven)) {
        for (int i = 0; i < size; ++i) buffer[i] = 0;          // "": the game keeps the stored name
        ++B200Details_Status.kept;
        return;
    }
    ((GetTextFn)SITE(GET_TEXT))(control, buffer, size);
}

// ================================================================ plan and apply
struct HookWrite { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
struct Plan { HookWrite writes[4]; unsigned count; };

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(DN_CALL_HOOKS) / sizeof(DN_CALL_HOOKS[0]); ++h) {
        const DnCallHook &hook = DN_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void *handler = hook.kind == 'f' ? (void *)&Fill : hook.kind == 'k' ? (void *)&Keep : 0;
        if (!handler || plan.count >= 4 || CallTarget(site) != Sites[hook.function]) return false;
        HookWrite &w = plan.writes[plan.count++];
        w.va = site;
        w.bytes[0] = 0xE8;
        *(int *)(w.bytes + 1) = (int)((unsigned)handler - (site + 5));
    }
    return true;
}

static bool Apply(Plan &plan) {
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < 5; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        if (!WriteCode(w.va, w.bytes, 5)) {
            for (unsigned j = 0; j < i; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, 5);
            B200Details_Status.writeMask = 0;
            return false;
        }
        B200Details_Status.writeMask |= 1u << i;
    }
    return true;
}

static int BuildPlan(Plan &plan) {
    plan.count = 0;
    if (!Resolve()) return -1;
    if (!PlanHooks(plan)) return -1;
    return 1;
}

// Called once by vf2outfits_b200.dll, on the game's thread, before the game loop starts. 1: installed.
extern "C" __declspec(dllexport) int __cdecl B200Details_Startup() {
    static bool started = false;
    if (started) return B200Details_Status.installed ? 1 : 0;
    started = true;
    static Plan plan;
    if (BuildPlan(plan) <= 0) return 0;
    B200Details_Status.resolved = 1;
    if (Apply(plan)) B200Details_Status.installed = 1;
    return B200Details_Status.installed ? 1 : 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200DETAILS_TEST
// Plans without writing. out: [status, count, then per write: va, the handler it calls]. sites: every derived site.
extern "C" __declspec(dllexport) int __cdecl B200Details_TestPlan(unsigned *out, unsigned *sites) {
    static Plan plan;
    int built = BuildPlan(plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 2] = plan.writes[i].va;
        out[3 + i * 2] = plan.writes[i].va + 5 + *(const unsigned *)(plan.writes[i].bytes + 1);
    }
    for (unsigned i = 0; i < DN_SITE_COUNT; ++i) sites[i] = Sites[i];
    return built;
}
// The handler Draw's first bytes jump to in mode 2.
extern "C" __declspec(dllexport) unsigned __cdecl B200Details_TestBoxDraw() { return (unsigned)&BoxDraw; }
#endif
