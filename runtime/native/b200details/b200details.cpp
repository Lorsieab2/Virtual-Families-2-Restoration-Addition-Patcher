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
// and a child's are each centred where the name was. A parent's two lines sit around the one line, 15 pixels apart,
// inside the 33-pixel plate. A name with no space is drawn as before. Every name is drawn whole: a short form (a long
// name kept by Render Unicode with In-Game Fonts or Use Unicode Font) is its whole name (B200Unicode_WholeName), and
// these draws are never fitted with "...".
//
// A child's plate holds one line (its inside is rows 53..70 of familytree_childframe.png, 74 rows), and the portrait,
// drawn after the name, covered the first line's letters (the owner, 2026-12-28, on Virtual Families 1's tree, which is
// the same: the children's names half hidden by their portraits). So under a child whose name takes two lines the plate
// is drawn 7 pixels taller, down to row 79 (the next row's frame starts at 80), and the lines are at rows 49 and 62,
// below the portrait's own last row (46). The taller plate is the same picture drawn in slices, each held to its rows
// by the window's clip rectangle: the rows above its lower edge as they are, rows 66..68 (the plate's plain inside)
// twice more, then its lower edge. A child who has died is shaded in the same slices.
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

// The name's last name (after its first run of spaces) and its first word's length, or 0 when it is one word.
static const char *TreeLastName(const char *text, unsigned *first) {
    unsigned n = 0;
    while (text[n] && text[n] != ' ') ++n;
    *first = n;
    const char *rest = text + n;
    while (*rest == ' ') ++rest;
    return *rest ? rest : 0;
}

// raise: the first line's top above y, or -1 to put the two lines' middle at the one line's; tight: how many pixels
// closer than the font's height the lines are.
static void TreeName(unsigned draw, void *window, const char *text, int x, int y, unsigned colour, void *font,
                     int raise, int tight) {
    TreeDrawFn stock = (TreeDrawFn)draw;
    if (!text || !window) { stock(window, text, x, y, colour, font); return; }
    text = TreeWhole(text);
    static char first[1300];
    unsigned n = 0;
    const char *rest = TreeLastName(text, &n);
    void *f = font ? font : *(void **)(*(unsigned char **)window + DN_WINDOW_FONT_FIELD);
    int step = (f ? ((HeightFn)SITE(FONT_GET_HEIGHT))(f, 0) : 0) - tight;
    if (!rest || step <= 0) { stock(window, text, x, y, colour, font); return; }
    if (n > sizeof first - 1) n = sizeof first - 1;
    for (unsigned i = 0; i < n; ++i) first[i] = text[i];
    first[n] = 0;
    int top = y - (raise < 0 ? step / 2 : raise);
    stock(window, first, x, top, colour, font);
    stock(window, rest, x, top + step, colour, font);
    ++B200Details_Status.treeNames;
}

struct TreeRect { int left, top, right, bottom; };         // right and bottom are outside
typedef void (__thiscall *TreeFrameFn)(void *images, int id, int x, int y, float scale, int alpha);
typedef void (__thiscall *TreeShadeFn)(void *window, void *surface, int x, int y, unsigned colour, float a, float b,
                                       int flag);
typedef void (__thiscall *TreeClipFn)(void *window, TreeRect clip);

// The taller plate's slices: the frame picture's rows from `top` up to `bottom`, drawn `down` pixels lower.
struct TreeSlice { int top, bottom, down; };
static const TreeSlice TreeSlices[] = { { 0, 69, 0 }, { 69, 72, 3 }, { 72, 75, 6 }, { 75, 81, 7 } };
static const int kTreeSlices = sizeof TreeSlices / sizeof TreeSlices[0];
static bool gTreeTall;          // the child being drawn has the taller plate
static TreeRect gTreeView;      // the screen's own clip rectangle: the child's draws are held to it

// Holds the drawing to one slice of the frame whose top is y; false when none of it is on the screen.
static bool TreeClipSlice(void *window, const TreeSlice &s, int y) {
    TreeRect r = gTreeView;
    if (r.top < y + s.top) r.top = y + s.top;
    if (r.bottom > y + s.bottom) r.bottom = y + s.bottom;
    if (r.top >= r.bottom) return false;
    ((TreeClipFn)SITE(SET_CLIP))(window, r);
    return true;
}

static void __stdcall TreeChildFrame(const char *name, const TreeRect *view, void *images, int id, int x, int y,
                                     float scale, int alpha) {
    TreeFrameFn stock = (TreeFrameFn)SITE(DRAW_IMAGE);
    unsigned n;
    gTreeTall = name && TreeLastName(TreeWhole(name), &n) != 0;
    void *window = gTreeTall ? ((WindowGetFn)SITE(WINDOW_GET))() : 0;
    if (!window) { gTreeTall = false; stock(images, id, x, y, scale, alpha); return; }
    gTreeView = *view;
    for (int i = 0; i < kTreeSlices; ++i)
        if (TreeClipSlice(window, TreeSlices[i], y)) stock(images, id, x, y + TreeSlices[i].down, scale, alpha);
    ((TreeClipFn)SITE(SET_CLIP))(window, gTreeView);
}

// The child's frame (ecx: the images; 5 arguments): DrawFamily has the scene in esi (its clip rectangle at +0Ch), the
// child's number in edi and the generation's record at [ebp+10h].
__declspec(naked) static void TreeChildFrameHook() {
    __asm {
        imul eax, edi, DN_CHILD_SIZE
        add eax, [ebp + 0x10]
        add eax, DN_CHILD_NAME
        pop edx                         // the return address: three more arguments go under it
        push ecx
        lea ecx, [esi + DN_SCENE_VIEW]
        push ecx
        push eax
        push edx
        jmp TreeChildFrame
    }
}

static void __fastcall TreeChildShade(void *window, void *, void *surface, int x, int y, unsigned colour, float a,
                                      float b, int flag) {
    TreeShadeFn stock = (TreeShadeFn)SITE(DRAW_SHADE);
    if (!gTreeTall) { stock(window, surface, x, y, colour, a, b, flag); return; }
    for (int i = 0; i < kTreeSlices; ++i)
        if (TreeClipSlice(window, TreeSlices[i], y))
            stock(window, surface, x, y + TreeSlices[i].down, colour, a, b, flag);
    ((TreeClipFn)SITE(SET_CLIP))(window, gTreeView);
}

static void __fastcall TreeParentName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                      void *font) {
    TreeName(SITE(DRAW_STRING), window, text, x, y, colour, font, -1, 4);
}
static void __fastcall TreeChildName(void *window, void *, const char *text, int x, int y, unsigned colour,
                                     void *font) {
    TreeName(SITE(DRAW_STRING_CENTERED), window, text, x, y, colour, font, 4, 6);
}

// ================================================================ names in the household bar and the Bank window
// The owner, 2026-12-28: with last names, the bar showed "Zodiac Gosling, 3" and "Approx. daily income from Paulory
// Harding:" ran off the Bank window's left edge.
//
// The bar: the frame around the name is a picture drawn after the name, and its right edge hid the age. The name label
// is now the last of the screen's controls to be drawn, so the whole name and age run over the frame (the owner,
// 2026-12-07: "make sure the text runs over the button for the person's name age career etc"). Only a name that
// would run into the word "Action" beside it loses its end to "...", never the age.
//
// The Bank window: a label too long for the window loses the end of the name to "...", never the ":". The game draws
// text at one size only (a label's scale changes where it goes, not how big it is) and has no smaller font.
static void *FontOf(void *font) {
    if (font) return font;
    void *window = ((WindowGetFn)SITE(WINDOW_GET))();
    return window ? ((WindowFontFn)SITE(WINDOW_FONT))(window) : 0;
}

// The text, or a copy at most `room` pixels wide in which the end of what stands before the last `mark` is "...".
static const char *FitBefore(void *font, const char *text, char mark, int room) {
    static char whole[1400], out[1400];
    unsigned n = Len(text, 1000), at = n;
    for (unsigned i = 0; i < n; ++i) if (text[i] == mark) at = i;
    if (!font || at == n) return text;
    // The name in it may be a short form of a long name (TreeWhole): it starts at some word before the mark.
    for (unsigned from = 0; from < at; ++from) {
        if (from && text[from - 1] != ' ') continue;
        static char name[1001];
        for (unsigned i = from; i < at; ++i) name[i - from] = text[i];
        name[at - from] = 0;
        const char *full = TreeWhole(name);
        if (full == name || Equal(full, name)) continue;
        unsigned m = 0, tail = n - at;
        for (; m < from; ++m) whole[m] = text[m];
        for (unsigned i = 0; full[i] && m + tail + 1 < sizeof whole; ++i) whole[m++] = full[i];
        for (unsigned i = 0; i <= tail; ++i) whole[m + i] = i < tail ? text[at + i] : 0;
        text = whole; at = m; n = m + tail;
        break;
    }
    if (Width(font, 1.0f, text) <= room) return text;
    for (unsigned keep = at; --keep > 0 && at;) {
        if (((unsigned char)text[keep] & 0xC0) == 0x80 || text[keep - 1] == ' ') continue;   // inside a letter; a space
        unsigned m = 0;
        for (; m < keep; ++m) out[m] = text[m];
        for (unsigned i = 0; i < 3 && m + 1 < sizeof out; ++i) out[m++] = '.';
        for (unsigned i = at; i < n && m + 1 < sizeof out; ++i) out[m++] = text[i];
        out[m] = 0;
        if (Width(font, 1.0f, out) <= room) return out;
    }
    return text;
}

// Moves the control to the end of the scene's list (the nodes stay, the controls in them move up by one).
static void DrawLast(unsigned char *scene, void *control) {
    unsigned char *impl = scene ? *(unsigned char **)(scene + DN_SCENE_IMPL) : 0;
    unsigned char *node = impl ? *(unsigned char **)(impl + DN_SCENE_CONTROL_LIST) : 0;
    while (node && *(void **)node != control) node = *(unsigned char **)(node + DN_NODE_NEXT);
    if (!node) return;
    for (unsigned char *next; (next = *(unsigned char **)(node + DN_NODE_NEXT)) != 0; node = next)
        *(void **)node = *(void **)next;
    *(void **)node = control;
}

// The household bar's label: "name, age".
static void __fastcall StatusName(void *control, void *, unsigned char *scene, const char *text) {
    unsigned char *impl = ImplOf(control);
    if (impl) DrawLast(scene, control);
    if (impl && text) text = FitBefore(FontOf(*(void **)(impl + DN_TEXT_FONT)), text, ',', (int)DN_STATUS_NAME_ROOM);
    ((SetTextFn)SITE(SET_TEXT))(control, text);
}

// The call (ecx: the label; the text) has the screen in ebx: it goes under the text as one more argument.
__declspec(naked) static void StatusNameHook() {
    __asm {
        pop edx
        push ebx
        push edx
        jmp StatusName
    }
}

// The Bank window's labels: right-aligned, so one too long ran out at the left.
typedef void *(__thiscall *MakeTextFn)(void *control, void *scene, int x, int y, const char *text, int justify,
                                       void *font, float scale);
static void *__fastcall BankLabel(void *control, void *, void *scene, int x, int y, const char *text, int justify,
                                  void *font, float scale) {
    if (text) text = FitBefore(FontOf(font), text, ':', (int)DN_BANK_LABEL_ROOM);
    return ((MakeTextFn)SITE(MAKE_TEXT))(control, scene, x, y, text, justify, font, scale);
}

// ================================================================ plan and apply
struct HookWrite { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
static const unsigned kMaxWrites = 16;
struct Plan { HookWrite writes[kMaxWrites]; unsigned count; };

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(DN_CALL_HOOKS) / sizeof(DN_CALL_HOOKS[0]); ++h) {
        const DnCallHook &hook = DN_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void *handler = hook.kind == 'f' ? (void *)&Fill : hook.kind == 'k' ? (void *)&Keep :
                        hook.kind == 'p' ? (void *)&TreeParentName : hook.kind == 'c' ? (void *)&TreeChildName :
                        hook.kind == 'o' ? (void *)&TreeChildFrameHook : hook.kind == 'h' ? (void *)&TreeChildShade :
                        hook.kind == 's' ? (void *)&StatusNameHook : hook.kind == 'r' ? (void *)&BankLabel : 0;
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
            // this write too: it may be in place with only its page's protection not put back
            for (unsigned j = 0; j <= i; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, 5);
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
