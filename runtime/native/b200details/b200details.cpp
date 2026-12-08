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
//   * mode 1: the Unicode text DLL is told which box is the Details box (B200Unicode_DrawWholeName), so it draws
//     the whole name there, never fitted with an ellipsis;
//   * mode 2: the box's Draw draws the whole name, never cutting the box's own text and never shortening it with
//     "...": centred as before when it fits, else from the box's left edge past its right edge (the stock Draw with
//     its cut test off for that one draw; owner, 2026-12-07: "i dont care if it overflows visually"); each fill notes
//     the text the box was given and puts its limit back to 18 bytes (the stock SetText raises it to a longer
//     text's length; the copy back keeps 18); the two copies back (Done, UpdateSelection: GetText(local, 13h)) give
//     "" while the box holds exactly that text, and the game then skips both copies (cmp byte [local], 0; je), so
//     the name, the Family Tree's copy and the save stay exactly as they were. A changed name is stored as before.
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
struct DnStatus { unsigned magic, version, resolved, installed, writeMask, mode, fills, kept, treeNames; };
extern "C" __declspec(dllexport) volatile DnStatus B200Details_Status = { DN_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0 };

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

// The stock Draw's own cut test: where it puts text `w` pixels wide (by its justification), and whether that ends
// inside the box.
static bool Fits(unsigned char *impl, int w) {
    int left = Field(impl, DN_TEXT_LEFT), right = Field(impl, DN_TEXT_RIGHT), inset = Field(impl, DN_TEXT_INSET);
    int x;
    switch (Field(impl, DN_TEXT_JUSTIFY)) {
    case 0: x = left + inset; break;
    case 1: x = (right - left - w) / 2 + left; break;
    case 2: x = right - inset - w; break;
    default: return true;
    }
    return x + w <= right;
}

// The stock Draw with its cut test off for this one draw: editable cleared, left-justified with no inset, so the whole
// text starts at the box's left edge and runs past its right edge; the caret, drawn by the same code at the text's
// end, follows it. All three are put back.
static void DrawWhole(unsigned char *impl) {
    unsigned char editable = impl[DN_TEXT_EDITABLE];
    int justify = Field(impl, DN_TEXT_JUSTIFY), inset = Field(impl, DN_TEXT_INSET);
    impl[DN_TEXT_EDITABLE] = 0;
    Field(impl, DN_TEXT_JUSTIFY) = 0;
    Field(impl, DN_TEXT_INSET) = 0;
    DrawStock(impl);
    impl[DN_TEXT_EDITABLE] = editable;
    Field(impl, DN_TEXT_JUSTIFY) = justify;
    Field(impl, DN_TEXT_INSET) = inset;
}

// ldwTextControlImpl::Draw (thiscall, no argument, plain ret), mode 2: its first 7 bytes jump here. The whole name,
// never shortened with "..." (owner, 2026-12-07: "put the whole name in the details screen. i dont care if it
// overflows visually"): centred as before when it fits, else from the box's left edge, past its right edge.
static void __fastcall BoxDraw(unsigned char *impl) {
    char *text = impl == gImpl ? *(char **)(impl + DN_TEXT_TEXT) : 0;
    if (!text || !text[0] || !impl[DN_TEXT_EDITABLE] || impl[DN_TEXT_PASSWORD]) { DrawStock(impl); return; }
    void *font = *(void **)(impl + DN_TEXT_FONT);
    if (!font) {
        void *window = ((WindowGetFn)SITE(WINDOW_GET))();
        font = window ? ((WindowFontFn)SITE(WINDOW_FONT))(window) : 0;
    }
    if (font && Fits(impl, Width(font, *(float *)(impl + DN_TEXT_SCALE), text))) { DrawStock(impl); return; }
    DrawWhole(impl);
}

// Mode 1 (the Unicode text DLL draws the box): it is told which box is the Details box, so it draws the whole name
// there too (B200Unicode_DrawWholeName), never fitted with an ellipsis.
static void TellUnicode(unsigned char *impl) {
    static const wchar_t *const names[2] = { L"vf2unicode_b200.dll", L"vf2unicodefont_b200.dll" };
    for (int k = 0; k < 2; ++k) {
        HMODULE module = GetModuleHandleW(names[k]);
        FARPROC p = module ? GetProcAddress(module, "B200Unicode_DrawWholeName") : 0;
        if (p) ((void (__cdecl *)(void *))(void *)p)(impl);
    }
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
    if (B200Details_Status.mode != 2) { TellUnicode(impl); return; }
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

// ================================================================ the Family Tree screen's names
// Owner, 2026-12-08: "Can you put the last names on a new line below the last name in family trees?" (below the first
// name). CFamilyTreeScene::DrawFamily draws each name on one line (b200_details_sites.py): the parents left-aligned
// with ldwGameWindow::DrawString, each child centred with DrawStringCentered, in Segoe24Bold (19 pixels high). Those
// three calls come here: the first word is drawn on one line and the rest of the name (a hyphenated or multi-word last
// name stays together) on the line below, each with the same stock draw, so a parent's two lines start at the same x
// and a child's are each centred where the name was. The two lines sit where the one line sat, half a line above and
// below it: a child's second line then ends 81 pixels below its frame's top, above the next row's portrait oval (85),
// and the first line covers the bottom of the child's own portrait; a parent's lines leave its 33-pixel plate by a
// few pixels above and below, far from the spouse's frame. A name with no space is drawn as before. Every name is
// drawn whole: a short form (a long name kept by Render Unicode with In-Game Fonts or Use Unicode Font) is its whole
// name (B200Unicode_WholeName), and these draws are never fitted with "...".
typedef void (__thiscall *TreeDrawFn)(void *window, const char *text, int x, int y, unsigned colour, void *font);
typedef int (__thiscall *HeightFn)(void *font, const char *text);
typedef const char *(__cdecl *WholeNameFn)(const char *stored);

static const char *TreeWhole(const char *text) {
    static const wchar_t *const names[2] = { L"vf2unicode_b200.dll", L"vf2unicodefont_b200.dll" };
    for (int k = 0; k < 2; ++k) {
        HMODULE module = GetModuleHandleW(names[k]);
        WholeNameFn whole = module ? (WholeNameFn)(void *)GetProcAddress(module, "B200Unicode_WholeName") : 0;
        const char *w = whole ? whole(text) : 0;
        if (w && w != text) return w;
    }
    return text;
}

static void TreeName(unsigned draw, void *window, const char *text, int x, int y, unsigned colour, void *font) {
    TreeDrawFn stock = (TreeDrawFn)draw;
    if (!text || !window) { stock(window, text, x, y, colour, font); return; }
    text = TreeWhole(text);
    static char first[1300];
    unsigned n = 0;
    while (text[n] && text[n] != ' ' && n < sizeof first - 1) { first[n] = text[n]; ++n; }
    first[n] = 0;
    const char *rest = text + n;
    while (*rest == ' ') ++rest;
    void *f = font ? font : *(void **)(*(unsigned char **)window + DN_WINDOW_FONT_FIELD);
    int h = f ? ((HeightFn)SITE(FONT_GET_HEIGHT))(f, 0) : 0;
    if (text[n] != ' ' || !*rest || h <= 0) { stock(window, text, x, y, colour, font); return; }
    int top = y - h / 2;
    stock(window, first, x, top, colour, font);
    stock(window, rest, x, top + h, colour, font);
    ++B200Details_Status.treeNames;
}

static void __fastcall TreeParentName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                      void *font) {
    TreeName(SITE(DRAW_STRING), window, text, x, y, colour, font);
}
static void __fastcall TreeChildName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                     void *font) {
    TreeName(SITE(DRAW_STRING_CENTERED), window, text, x, y, colour, font);
}

// ================================================================ plan and apply
struct HookWrite { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
static const unsigned kMaxWrites = 8;
struct Plan { HookWrite writes[kMaxWrites]; unsigned count; };

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(DN_CALL_HOOKS) / sizeof(DN_CALL_HOOKS[0]); ++h) {
        const DnCallHook &hook = DN_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void *handler = hook.kind == 'f' ? (void *)&Fill : hook.kind == 'k' ? (void *)&Keep :
                        hook.kind == 'p' ? (void *)&TreeParentName : hook.kind == 'c' ? (void *)&TreeChildName : 0;
        if (!handler || plan.count >= kMaxWrites || CallTarget(site) != Sites[hook.function]) return false;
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
