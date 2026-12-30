// vf2unicode_b200.dll -- "Render Unicode with In-Game Fonts" and "Use Unicode Font (overrides in-game fonts)", the
// companion DLL for the B200 Virtual Families 2 executable. One feature (Unicode text), one DLL.
//
// What it does (runtime/b200_unicode_sites.py has the full account; src/vf2_game_text.py is the same rules in Python,
// proved equal to the game's own text code by emulation, and b200unicode_text.h is proved equal to the Python):
//
//   * text is stored as the patcher's one rule says: UTF-8 when it is valid UTF-8 with a byte of 80h or more, else
//     one byte per character (Latin-1, Windows-1252 for 80h..9Fh); ASCII never changes;
//   * DrawString, DrawChars, GetWidth and GetNextJustifiedLine are the stock functions with a CHARACTER (a grapheme
//     cluster) in place of a byte; DrawStringJustified (dialogs, store, events) is the stock function, handed a copy
//     of the text in which each character beyond ASCII is one byte the font answers with that character's glyph;
//   * a character the game's font has is drawn from the game's sheet; one it lacks is a patcher-made glyph
//     ("Unicode Text\<font>.png", made by the patcher in the font's own style), or drawn now with GDI from the first
//     Windows font that has it (Segoe UI, Segoe UI Historic, Segoe UI Symbol, Segoe UI Emoji, the CJK fonts, Nirmala UI,
//     Ebrima ..., Noto if installed) at the game font's fitted size, weight and offset, with the sheet's own alpha
//     levels, or the missing-glyph box. Those glyphs go into a taller copy of the font's sheet (the stock pixels
//     unchanged at the top), so the game's own tinting and blitting draw them;
//   * typing: SDL_TEXTINPUT of anything but one ASCII byte (accented keys, dead keys, Alt codes, the IME) reaches the
//     focused text box one character at a time; a character is added only if the box's whole text still fits the
//     box's own byte limit in the stored form; Backspace removes a whole character; GetText cuts at a character.
//
// "Use Unicode Font (overrides in-game fonts)" (Mode=2) draws every character, ASCII too, with the chosen Windows font
// (then the same fallback chain) at each game font's fitted size, so layouts keep their sizes.
//
// The B200 executable is RELOCATED and each of the 32 matrix variants links to different addresses: this DLL holds NO
// game address. b200unicode_sites.h (runtime/tools/gen_b200_unicode_sites.py) holds whole stock functions with
// wildcards for relocated fields; Resolve() finds each exactly once and derives every site. Installing is: setting ->
// resolve -> plan -> apply, all or nothing. With the setting off, or anything the resolver cannot prove, NOTHING is
// written and the game is B200's own bytes.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200unicode_sites.h"
#include "b200unicode_text.h"
#include "b200shape.h"         // shaped and right-to-left runs (Arabic, Hebrew, Indic, Thai ...)
#include "b200icu.h"
#include "b200words.h"         // without icu.dll: the ICU word lists for Thai, Lao, Khmer and Burmese
#include "b200name_limit.h"    // kNameBoxBytes: the one name limit (src/vf2_game_text.py)
#include "b200names_file.h"     // the Names file: header, CRC-32, one record (also read by the Family History DLL)
#include "../common/save_layout.h"   // where the Names file is read and written (the one native router)

// ================================================================ SDL (SDL2.dll / SDL2_image.dll, as the game links)
struct SDL_PixelFormat {
    unsigned format; void *palette; unsigned char BitsPerPixel, BytesPerPixel, padding[2];
    unsigned Rmask, Gmask, Bmask, Amask;
};
struct SDL_Surface {
    unsigned flags; SDL_PixelFormat *format; int w, h, pitch; void *pixels;
};
struct SDL_Rect { int x, y, w, h; };

typedef SDL_Surface *(__cdecl *CreateRGBSurfaceFn)(unsigned, int, int, int, unsigned, unsigned, unsigned, unsigned);
typedef void (__cdecl *FreeSurfaceFn)(SDL_Surface *);
typedef int (__cdecl *LockSurfaceFn)(SDL_Surface *);
typedef void (__cdecl *UnlockSurfaceFn)(SDL_Surface *);
typedef unsigned (__cdecl *MapRGBAFn)(const SDL_PixelFormat *, unsigned char, unsigned char, unsigned char,
                                      unsigned char);
typedef void (__cdecl *GetRGBAFn)(unsigned, const SDL_PixelFormat *, unsigned char *, unsigned char *,
                                  unsigned char *, unsigned char *);
typedef int (__cdecl *UpperBlitFn)(SDL_Surface *, const SDL_Rect *, SDL_Surface *, SDL_Rect *);
typedef int (__cdecl *PollEventFn)(void *);
typedef SDL_Surface *(__cdecl *ImgLoadFn)(const char *);

static CreateRGBSurfaceFn SdlCreate;
static FreeSurfaceFn SdlFree;
static LockSurfaceFn SdlLock;
static UnlockSurfaceFn SdlUnlock;
static MapRGBAFn SdlMapRGBA;
static GetRGBAFn SdlGetRGBA;
static ImgLoadFn ImgLoad;

// ================================================================ the game's functions (derived sites)
static unsigned Sites[UNI_SITE_COUNT];
#define SITE(name) (Sites[UNI_SITE_##name])
static unsigned FontVtable, TextVtable, PollSlot;

typedef SDL_Surface *(__thiscall *GetImageFn)(void *impl, unsigned color);
typedef bool (__thiscall *ClipRectFn)(void *window, int *rect, int *x, int *y);
typedef void (__thiscall *BlitAlphaFn)(void *window, SDL_Surface *, int, int, int, int, int, int, float, float, bool);
typedef void (__thiscall *CharRectFn)(void *impl, int ch, int *rect);
typedef bool (__thiscall *HandleKeyFn)(void *ctl, int type, int code, int sym);
typedef void *(__cdecl *EventsGetFn)();
typedef void (__thiscall *EventsHandleKeyFn)(void *events, int type, int code, int sym);
typedef void (__thiscall *PostMessageFn)(void *events, int message, long value);
typedef int (__fastcall *JustifiedFn)(void *self, void *, const char *, int, int, int, unsigned, void *, int, int, int);

static PollEventFn RealPoll;
static unsigned char JustifiedTrampoline[32];
static unsigned char SetTextTrampoline[16];

// ================================================================ status
// B200Unicode_Status: magic 'UNXT', version, mode (0 off, 1 in-game fonts, 2 Unicode font), resolved, installed,
// writeMask, fonts (font objects given glyph room), patcherGlyphs (loaded), runtimeGlyphs (drawn with GDI), boxes
// (missing-glyph boxes), typed (characters added by typing), refused (characters refused: the box was full),
// fittedCuts (GetText cuts that ended at a character before the field's end), keptNames (GetText calls that kept a
// set-in name too long for the box instead of cutting it; version 2); version 3, the long names (b200names.inc):
// names (1: the name boxes take 1,200 bytes), nameBoxes (name boxes made), shortForms (GetText gave a short form),
// namesWritten (Names files written), expanded (texts drawn or measured with whole names), boxCopies (name boxes
// drawn from a fitted copy); version 4: colourGlyphs (characters drawn in colour by Direct2D, b200colour.inc);
// version 5: shapedRuns (runs of Arabic, Hebrew, Indic, Thai ... drawn whole, b200shape.h); version 6: screenMoves
// (texts moved to end at the screen's edge), screenCuts (texts cut to the screen with "…"; b200screen.inc)
struct UnicodeStatus {
    unsigned magic, version, mode, resolved, installed, writeMask, fonts, patcherGlyphs, runtimeGlyphs, boxes, typed,
        refused, fittedCuts, keptNames, names, nameBoxes, shortForms, namesWritten, expanded, boxCopies, colourGlyphs, shapedRuns, screenMoves, screenCuts;
};
extern "C" __declspec(dllexport) volatile UnicodeStatus B200Unicode_Status = {
    UNI_STATUS_MAGIC, 6u, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };

static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];
static unsigned Mode;                       // 1 = Render Unicode with In-Game Fonts, 2 = Use Unicode Font
static wchar_t OverrideFace[LF_FACESIZE];

static void *Alloc(unsigned n) { return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n); }
static void Release(void *p) { if (p) HeapFree(GetProcessHeap(), 0, p); }

static bool InFolder(const wchar_t *name, wchar_t *path) {
    unsigned n = 0;
    while (Folder[n]) { if (n + 1 >= MAX_PATH) return false; path[n] = Folder[n]; ++n; }
    for (unsigned i = 0; name[i]; ++i) { if (n + 1 >= MAX_PATH) return false; path[n++] = name[i]; }
    path[n] = 0;
    return true;
}

#ifdef B200UNICODE_TEST
static void Log(const char *) {}
#else
static bool LogStarted;
static void Log(const char *line) {
    wchar_t path[MAX_PATH];
#ifdef B200UNICODE_CLIP
    if (!InFolder(L"vf2clip.log", path)) return;
#else
    if (!InFolder(L"vf2unicode.log", path)) return;
#endif
    HANDLE f = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (f == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    unsigned n = 0;
    while (line[n]) ++n;
    DWORD wrote = 0;
    WriteFile(f, line, n, &wrote, 0);
    WriteFile(f, "\r\n", 2, &wrote, 0);
    CloseHandle(f);
}
#endif

// ================================================================ resolver
struct ImageRange { unsigned base, size; };
static const unsigned kMaxRanges = 24;

static bool LiveSections(ImageRange *code, unsigned *codeCount, ImageRange *data, unsigned *dataCount,
                         ImageRange *rodata, unsigned *rodataCount, unsigned *imageBase, unsigned *imageEnd) {
    HMODULE exe = GetModuleHandleW(0);
    *codeCount = *dataCount = *rodataCount = 0;
    if (!exe) return false;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    *imageBase = (unsigned)exe;
    *imageEnd = (unsigned)exe + nt->OptionalHeader.SizeOfImage;
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        if (s[i].SizeOfRawData < size) size = s[i].SizeOfRawData;
        ImageRange r = { (unsigned)exe + s[i].VirtualAddress, size };
        DWORD ch = s[i].Characteristics;
        if (ch & IMAGE_SCN_MEM_EXECUTE) {
            if (*codeCount < kMaxRanges) code[(*codeCount)++] = r;
        } else if (ch & IMAGE_SCN_MEM_READ) {
            if (*dataCount < kMaxRanges) data[(*dataCount)++] = r;
            if (!(ch & IMAGE_SCN_MEM_WRITE) && *rodataCount < kMaxRanges) rodata[(*rodataCount)++] = r;
        }
    }
    return *codeCount != 0;
}

#ifdef B200UNICODE_TEST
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

#ifdef B200UNICODE_TEST
__declspec(noinline)
#endif
static unsigned NextDword(unsigned from, unsigned end, unsigned value) {
    for (unsigned at = from; at + 4 <= end; at += 4)
        if (*(const unsigned *)at == value) return at;
    return 0;
}

// True when `va` lies inside an executable section. A vtable's first slot always does; a dword in a string that
// only happens to equal the locator's address (" NW\0" is 0x00574E20) does not.
static bool InCode(unsigned va, const ImageRange *code, unsigned codeCount) {
    for (unsigned r = 0; r < codeCount; ++r)
        if (va >= code[r].base && va < code[r].base + code[r].size) return true;
    return false;
}

// A class's vtable through its RTTI: the one type descriptor named `name`, the one complete object locator at
// offset 0 pointing to it, and the one vtable whose slot -1 points to that locator and whose slot 0 points into
// the code. 0 if any is not exactly one.
static unsigned VtableOf(const char *name, unsigned len, const ImageRange *code, unsigned codeCount,
                         const ImageRange *data, unsigned dataCount, const ImageRange *rodata,
                         unsigned rodataCount) {
    static unsigned char zeros[64];
    if (len > sizeof(zeros)) return 0;
    unsigned hits = 0, at = 0;
    for (unsigned r = 0; r < dataCount && hits < 2; ++r) {
        unsigned h = 0;
        unsigned found = ScanPattern((const unsigned char *)data[r].base, data[r].size, (const unsigned char *)name,
                                     zeros, len, &h);
        if (h) { if (!hits) at = found; hits += h; }
    }
    if (hits != 1 || at < 8) return 0;
    unsigned td = at - 8, cols = 0, col = 0;
    for (unsigned r = 0; r < rodataCount; ++r) {
        unsigned end = rodata[r].base + rodata[r].size;
        for (unsigned p = NextDword(rodata[r].base + 12, end, td); p; p = NextDword(p + 4, end, td)) {
            unsigned c = p - 12;
            if (((const unsigned *)c)[0] == 0 && ((const unsigned *)c)[1] == 0) { ++cols; col = c; }
        }
    }
    if (cols != 1) return 0;
    unsigned vts = 0, vt = 0;
    for (unsigned r = 0; r < rodataCount; ++r) {
        unsigned end = rodata[r].base + rodata[r].size;
        for (unsigned p = NextDword(rodata[r].base, end, col); p; p = NextDword(p + 4, end, col)) {
            if (p + 8 > end || !InCode(*(const unsigned *)(p + 4), code, codeCount)) continue;
            ++vts;
            vt = p + 4;
        }
    }
    return vts == 1 ? vt : 0;
}

static bool Resolve() {
    static ImageRange code[kMaxRanges], data[kMaxRanges], rodata[kMaxRanges];
    unsigned codeCount = 0, dataCount = 0, rodataCount = 0, imageBase = 0, imageEnd = 0;
    if (!LiveSections(code, &codeCount, data, &dataCount, rodata, &rodataCount, &imageBase, &imageEnd)) return false;
    static unsigned loc[UNI_PIN_COUNT];
    for (unsigned i = 0; i < UNI_PIN_COUNT; ++i) {
        const UniPin &pin = UNI_PINS[i];
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) { Log("a pinned function is not found exactly once"); Log(pin.name); return false; }
        loc[i] = at;
    }
    bool have[UNI_SITE_COUNT];
    for (unsigned i = 0; i < UNI_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(UNI_EVIDENCE) / sizeof(UNI_EVIDENCE[0]); ++e) {
        const UniEvidence &ev = UNI_EVIDENCE[e];
        unsigned at = loc[ev.pin] + ev.offset, v;
        if (ev.kind == 'L') v = at;
        else if (ev.kind == 'A') v = *(const unsigned *)at;
        else v = at + 4 + *(const unsigned *)at;
        if (have[ev.site] && Sites[ev.site] != v) { Log("two derivations of a site disagree"); return false; }
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < UNI_SITE_COUNT; ++i) if (!have[i]) { Log("a site is underived"); return false; }
    static const char fontName[] = UNI_FONT_TYPE_NAME;
    static const char textName[] = UNI_TEXT_TYPE_NAME;
    FontVtable = VtableOf(fontName, sizeof(fontName), code, codeCount, data, dataCount, rodata, rodataCount);
    TextVtable = VtableOf(textName, sizeof(textName), code, codeCount, data, dataCount, rodata, rodataCount);
    if (!FontVtable || !TextVtable) { Log("a vtable is not found exactly once"); return false; }
    if (*(const unsigned *)(FontVtable + 4 * UNI_FONT_VSLOT_CHAR_RECT) != SITE(CHAR_RECT) ||
        *(const unsigned *)(TextVtable + 4 * UNI_TEXT_VSLOT_HANDLE_KEY) != SITE(TEXT_HANDLE_KEY)) {
        Log("a vtable slot does not hold the pinned function");
        return false;
    }
    const unsigned char *thunk = (const unsigned char *)SITE(POLL_EVENT);
    if (thunk[0] != 0xFF || thunk[1] != 0x25) { Log("SDL_PollEvent is not called through an import thunk"); return false; }
    PollSlot = *(const unsigned *)(thunk + 2);
    if (PollSlot < imageBase || PollSlot + 4 > imageEnd) { Log("the SDL_PollEvent import slot is outside the image"); return false; }
    static const unsigned char head[UNI_JUSTIFIED_STEAL] = { 0x55, 0x8B, 0xEC, 0x81, 0xEC, 0x50, 0x05, 0x00, 0x00 };
    for (unsigned k = 0; k < UNI_JUSTIFIED_STEAL; ++k)
        if (((const unsigned char *)SITE(DRAW_JUSTIFIED))[k] != head[k]) { Log("DrawStringJustified's start differs"); return false; }
    static const unsigned char setHead[UNI_SET_TEXT_STEAL] = { 0x55, 0x8B, 0xEC, 0x56, 0x57 };
    for (unsigned k = 0; k < UNI_SET_TEXT_STEAL; ++k)
        if (((const unsigned char *)SITE(SET_TEXT))[k] != setHead[k]) { Log("ldwTextControlImpl::SetText's start differs"); return false; }
    return true;
}

static bool LoadSdl() {
    HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
    if (!sdl) return false;
    SdlCreate = (CreateRGBSurfaceFn)GetProcAddress(sdl, "SDL_CreateRGBSurface");
    SdlFree = (FreeSurfaceFn)GetProcAddress(sdl, "SDL_FreeSurface");
    SdlLock = (LockSurfaceFn)GetProcAddress(sdl, "SDL_LockSurface");
    SdlUnlock = (UnlockSurfaceFn)GetProcAddress(sdl, "SDL_UnlockSurface");
    SdlMapRGBA = (MapRGBAFn)GetProcAddress(sdl, "SDL_MapRGBA");
    SdlGetRGBA = (GetRGBAFn)GetProcAddress(sdl, "SDL_GetRGBA");
    HMODULE img = GetModuleHandleW(L"SDL2_image.dll");
    ImgLoad = img ? (ImgLoadFn)GetProcAddress(img, "IMG_Load") : 0;
    return SdlCreate && SdlFree && SdlLock && SdlUnlock && SdlMapRGBA && SdlGetRGBA;
}

// ================================================================ GDI: a character in a Windows font
// The shared fallback chain (docs/UNICODE_TEXT.md, the same list and order as src/vf2_glyph_render.FALLBACK_CHAIN;
// tests/test_fallback_chain.py checks it): a face that is not installed is skipped. The last four are the bundled
// fonts InstallBundledFonts loads for this game only (runtime/fonts; Noto Sans Cuneiform is bundled too, in its
// place above); Unifont and Last Resort have a glyph for every code point, so they only draw assigned,
// non-control characters.
static const wchar_t *const kChain[] = {
    L"Segoe UI", L"Segoe UI Historic", L"Segoe UI Symbol", L"Segoe UI Emoji", L"Yu Gothic UI", L"Meiryo",
    L"Microsoft YaHei UI", L"Microsoft JhengHei UI", L"Malgun Gothic", L"SimSun-ExtB", L"Nirmala UI", L"Ebrima",
    L"Gadugi", L"Leelawadee UI", L"Myanmar Text", L"Javanese Text", L"Mongolian Baiti", L"Microsoft Himalaya",
    L"Microsoft Yi Baiti", L"Microsoft New Tai Lue", L"Microsoft Tai Le", L"Microsoft PhagsPa", L"Sylfaen",
    L"Cambria Math", L"Noto Sans", L"Noto Sans Symbols", L"Noto Sans Symbols 2", L"Noto Sans CJK JP",
    L"Noto Sans CJK SC", L"Noto Sans Math", L"Noto Sans Cuneiform", L"Noto Color Emoji",
    L"Noto Serif Tangut", L"Unifont", L"Unifont Upper", L"Last Resort High-Efficiency",
};
static const unsigned kChainCount = sizeof(kChain) / sizeof(kChain[0]);
static const unsigned kBundledFirst = kChainCount - 4;      // Noto Serif Tangut: the first of the four bundled faces

// The bundled font files (runtime/fonts, shipped in "<setting folder>\Fonts\" beside the DLL by
// work/export_offline_patch_bundle.bundled_font_records).
static const wchar_t *const kBundledFonts[] = {
    L"NotoSansCuneiform-Regular.otf", L"NotoSerifTangut-Regular.otf", L"unifont-18.0.01.otf",
    L"unifont_upper-18.0.01.otf", L"LastResortHE-Regular.ttf",
};

static bool IsAssigned(unsigned cp) { return ut::InRanges(UT_ASSIGNED, UT_ASSIGNED_COUNT, cp); }

// The weight a face is drawn at for a game font of `weight` (src/vf2_glyph_render.weight_for): Unifont's 64-unit
// outlines smear into solid blocks under GDI's synthetic bold, so the two Unifont faces are always drawn regular.
static int WeightFor(const wchar_t *face, int weight) {
    // by name: in Use Unicode Font `face` may be the chosen face's own buffer (OverrideFace), not a kChain entry
    return lstrcmpiW(face, kChain[kBundledFirst + 1]) == 0 || lstrcmpiW(face, kChain[kBundledFirst + 2]) == 0
               ? FW_NORMAL : weight;
}

struct CmapCache { const wchar_t *face; int weight; unsigned char *table; unsigned size; unsigned sub12, sub13, sub4; bool loaded; };
static CmapCache Cmaps[2 * (sizeof(kChain) / sizeof(kChain[0]) + 1)];

static unsigned BE16(const unsigned char *p) { return (p[0] << 8) | p[1]; }
static unsigned BE32(const unsigned char *p) { return ((unsigned)p[0] << 24) | (p[1] << 16) | (p[2] << 8) | p[3]; }

static HFONT MakeFont(const wchar_t *face, int px, int weight) {
    return CreateFontW(-px, 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, 0, 0, ANTIALIASED_QUALITY, 0, face);
}

// The font's "cmap" (src/vf2_glyph_render.Cmap): the first Unicode format 12 subtable, else the first format 4.
static CmapCache *CmapOf(const wchar_t *face, int weight) {
    unsigned free = 0xFFFFFFFF;
    for (unsigned i = 0; i < sizeof(Cmaps) / sizeof(Cmaps[0]); ++i) {
        if (Cmaps[i].loaded && Cmaps[i].face == face && Cmaps[i].weight == weight) return &Cmaps[i];
        if (!Cmaps[i].loaded && free == 0xFFFFFFFF) free = i;
    }
    if (free == 0xFFFFFFFF) return 0;
    CmapCache &c = Cmaps[free];
    c.face = face; c.weight = weight; c.loaded = true; c.table = 0; c.size = 0; c.sub12 = c.sub13 = c.sub4 = 0;
    HDC dc = CreateCompatibleDC(0);
    if (!dc) return &c;
    HFONT f = MakeFont(face, 16, weight);
    HGDIOBJ old = SelectObject(dc, f);
    wchar_t got[LF_FACESIZE];
    if (GetTextFaceW(dc, LF_FACESIZE, got) && lstrcmpiW(got, face) == 0) {
        DWORD tag = 0x70616D63;                      // 'cmap'
        DWORD n = GetFontData(dc, tag, 0, 0, 0);
        if (n != GDI_ERROR && n) {
            c.table = (unsigned char *)Alloc(n);
            if (c.table && GetFontData(dc, tag, 0, c.table, n) == n) c.size = n;
        }
    }
    SelectObject(dc, old);
    DeleteObject(f);
    DeleteDC(dc);
    if (c.size >= 4) {
        unsigned count = BE16(c.table + 2);
        for (unsigned k = 0; k < count && 4 + 8 * k + 8 <= c.size; ++k) {
            const unsigned char *rec = c.table + 4 + 8 * k;
            unsigned pid = BE16(rec), eid = BE16(rec + 2), off = BE32(rec + 4);
            if (off + 2 > c.size || !(pid == 0 || (pid == 3 && (eid == 1 || eid == 10)))) continue;
            unsigned fmt = BE16(c.table + off);
            if (fmt == 12 && !c.sub12) c.sub12 = off;
            else if (fmt == 13 && !c.sub13) c.sub13 = off;      // many-to-one groups (Last Resort)
            else if (fmt == 4 && !c.sub4) c.sub4 = off;
        }
    }
    return &c;
}

static unsigned GlyphIndex(CmapCache *c, unsigned cp) {
    if (!c || !c->size) return 0;
    const unsigned char *t = c->table;
    // formats 12 and 13 share one layout of sorted groups {first, last, glyph}: 12 maps first..last to glyph,
    // glyph+1, ...; 13 maps every code point of the group to that one glyph
    unsigned grp = c->sub12 ? c->sub12 : c->sub13;
    if (grp && grp + 16 <= c->size) {
        unsigned n = BE32(t + grp + 12);
        unsigned lo = 0, hi = n;
        while (lo < hi) {
            unsigned mid = (lo + hi) / 2;
            unsigned at = grp + 16 + 12 * mid;
            if (at + 12 > c->size) return 0;
            unsigned first = BE32(t + at), last = BE32(t + at + 4);
            if (cp < first) hi = mid;
            else if (cp > last) lo = mid + 1;
            else return BE32(t + at + 8) + (c->sub12 ? cp - first : 0);
        }
        return 0;
    }
    if (c->sub4 && c->sub4 + 14 <= c->size && cp <= 0xFFFF) {
        unsigned off = c->sub4, segx2 = BE16(t + off + 6);
        unsigned ends = off + 14, starts = ends + segx2 + 2, deltas = starts + segx2, offsets = deltas + segx2;
        if (offsets + segx2 > c->size) return 0;
        for (unsigned k = 0; k < segx2 / 2; ++k) {
            unsigned end = BE16(t + ends + 2 * k), start = BE16(t + starts + 2 * k);
            if (start > end || start == 0xFFFF || cp < start || cp > end) continue;
            int delta = (short)BE16(t + deltas + 2 * k);
            unsigned ro = BE16(t + offsets + 2 * k);
            if (ro == 0) return (cp + delta) & 0xFFFF;
            unsigned at = offsets + 2 * k + ro + 2 * (cp - start);
            unsigned g = at + 2 <= c->size ? BE16(t + at) : 0;
            return g ? ((g + delta) & 0xFFFF) : 0;
        }
    }
    return 0;
}

static bool Ignorable(unsigned cp) {
    return cp == 0x200B || cp == 0x200C || cp == 0x200D || cp == 0x2060 || cp == 0xFEFF ||
           (cp >= 0xFE00 && cp <= 0xFE0F) || (cp >= 0xE0000 && cp <= 0xE0FFF);
}

// The face that draws a character: the first of the chain whose normal-weight cmap has `base` (an override face
// first in Mode 2). 0 = none.
static const wchar_t *FaceFor(unsigned base) {
    if (Mode == 2 && OverrideFace[0] && GlyphIndex(CmapOf(OverrideFace, FW_NORMAL), base)) return OverrideFace;
    for (unsigned i = 0; i < kChainCount; ++i) {
        if (i == kBundledFirst && !IsAssigned(base)) break;    // unassigned, controls, surrogates: the box
        if (GlyphIndex(CmapOf(kChain[i], FW_NORMAL), base)) return kChain[i];
    }
    return 0;
}

// GNU Unifont, a thin 16-pixel design, is made to look like the game's letters (the owner's decision, B209;
// src/vf2_glyph_render.unifont_px / embolden): as a fallback face it is drawn at the size that gives its "H" the
// height of Segoe UI's "H" (GDI scales its outlines with grey anti-aliasing: smoothing), and for a bold game font its
// strokes are thickened by (size + 7) / 14 pixels to the right (synthetic bold), before the font's alpha levels.
static bool IsUnifont(const wchar_t *face) {
    return lstrcmpiW(face, kChain[kBundledFirst + 1]) == 0 || lstrcmpiW(face, kChain[kBundledFirst + 2]) == 0;
}

// The rows of "H" (glyph by glyph number, top at row 0, pen at x = px) with a grey of 128 or more.
static int InkHeight(const wchar_t *face, int px) {
    int width = 10 * (px > 1 ? px : 1), h = 3 * (px > 1 ? px : 1), rows = 0;
    unsigned g = GlyphIndex(CmapOf(face, FW_NORMAL), 'H');
    HDC dc = g ? CreateCompatibleDC(0) : 0;
    if (!dc) return 0;
    BITMAPINFO bmi;
    for (unsigned k = 0; k < sizeof(bmi); ++k) ((unsigned char *)&bmi)[k] = 0;
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = width;
    bmi.bmiHeader.biHeight = -h;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    void *bits = 0;
    HBITMAP bmp = CreateDIBSection(dc, &bmi, DIB_RGB_COLORS, &bits, 0, 0);
    if (bmp && bits) {
        HGDIOBJ oldBmp = SelectObject(dc, bmp);
        HFONT f = MakeFont(face, px, FW_NORMAL);
        HGDIOBJ oldFont = SelectObject(dc, f);
        SetTextColor(dc, 0x00FFFFFF);
        SetBkColor(dc, 0);
        SetBkMode(dc, OPAQUE);
        SetTextAlign(dc, 0);
        unsigned char *b = (unsigned char *)bits;
        for (int k = 0; k < width * h * 4; ++k) b[k] = 0;
        WORD gi = (WORD)g;
        ExtTextOutW(dc, px, 0, ETO_GLYPH_INDEX, 0, (LPCWSTR)&gi, 1, 0);
        GdiFlush();
        for (int y = 0; y < h; ++y) {
            bool ink = false;
            for (int x = 0; x < width && !ink; ++x) ink = b[(y * width + x) * 4 + 1] >= 128;
            if (ink) ++rows;
        }
        SelectObject(dc, oldFont);
        DeleteObject(f);
        SelectObject(dc, oldBmp);
    }
    if (bmp) DeleteObject(bmp);
    DeleteDC(dc);
    return rows;
}

static int UnifontPx(int px) {
    static int cache[256];
    if (px <= 0 || px >= 256) return px;
    if (!cache[px]) {
        int s = InkHeight(kChain[0], px), u = InkHeight(kChain[kBundledFirst + 1], px);
        cache[px] = s > 0 && u > 0 ? (px * s * 2 + u) / (2 * u) : px;
    }
    return cache[px];
}

// src/vf2_glyph_render.render + src/vf2_game_text.runtime_glyph: the cluster drawn glyph by glyph on a 10 x px canvas
// (pen from x = px, the text's top at ty; baseline: the text's baseline at ty, TA_BASELINE - Use Unicode Font), cut to
// its advance, grey -> the sheet's alpha levels. alpha gets width * lineHeight bytes (at most cap). Returns the
// width, or -1 when no font has the character.
static int RenderRuntime(const ut::Unit &u, const UniFont &font, int px, int ty, bool baseline, unsigned char *alpha,
                         unsigned cap) {
    unsigned base = u.cps[0];
    for (unsigned i = 0; i < u.ncp && i < ut::kMaxClusterCps; ++i)
        if (!ut::IsExtend(u.cps[i]) || u.ncp == 1) { base = u.cps[i]; break; }
    const wchar_t *face = FaceFor(base);
    if (!face) return -1;
    bool unifont = IsUnifont(face);
    if (unifont && face != OverrideFace) px = UnifontPx(px);         // a fallback Unifont: the game's letter height
    int h = font.lineHeight, width = 10 * (px > 1 ? px : 1);
    int weight = WeightFor(face, font.weight);
    CmapCache *cm = CmapOf(face, weight);
    HDC dc = CreateCompatibleDC(0);
    if (!dc) return -1;
    BITMAPINFO bmi;
    for (unsigned k = 0; k < sizeof(bmi); ++k) ((unsigned char *)&bmi)[k] = 0;
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = width;
    bmi.bmiHeader.biHeight = -h;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    void *bits = 0;
    HBITMAP bmp = CreateDIBSection(dc, &bmi, DIB_RGB_COLORS, &bits, 0, 0);
    if (!bmp || !bits) { DeleteDC(dc); return -1; }
    HGDIOBJ oldBmp = SelectObject(dc, bmp);
    HFONT f = MakeFont(face, px, weight);
    HGDIOBJ oldFont = SelectObject(dc, f);
    SetTextColor(dc, 0x00FFFFFF);
    SetBkColor(dc, 0);
    SetBkMode(dc, OPAQUE);
    SetTextAlign(dc, baseline ? TA_BASELINE : 0);
    unsigned char *b = (unsigned char *)bits;
    for (int k = 0; k < width * h * 4; ++k) b[k] = 0;
    int pen = px;
    for (unsigned i = 0; i < u.ncp && i < ut::kMaxClusterCps; ++i) {
        if (Ignorable(u.cps[i])) continue;
        unsigned g = GlyphIndex(cm, u.cps[i]);
        if (!g) continue;
        WORD gi = (WORD)g;
        ExtTextOutW(dc, pen, ty, ETO_GLYPH_INDEX, 0, (LPCWSTR)&gi, 1, 0);
        ABC abc;
        if (GetCharABCWidthsI(dc, gi, 1, 0, &abc)) pen += abc.abcA + (int)abc.abcB + abc.abcC;
    }
    GdiFlush();
    int adv = pen - px;
    if (unifont && font.weight >= 600) {
        // a bold game font: each row's strokes thickened d pixels to the right (synthetic bold), the cell as much wider
        int d = (px + 7) / 14;
        static unsigned char row[4096];
        for (int y = 0; y < h && width <= 4096; ++y) {
            for (int x = 0; x < width; ++x) row[x] = b[(y * width + x) * 4 + 1];
            for (int x = 0; x < width; ++x) {
                unsigned char m = row[x];
                for (int k = 1; k <= d && k <= x; ++k) if (row[x - k] > m) m = row[x - k];
                b[(y * width + x) * 4 + 1] = m;
            }
        }
        adv += d;
    }
    if (adv > width - px) adv = width - px;
    if (adv < 0) adv = 0;
    if ((unsigned)(adv * h) <= cap) {
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < adv; ++x) alpha[y * adv + x] = font.alpha[b[(y * width + px + x) * 4 + 1]];
    } else {
        adv = -1;
    }
    SelectObject(dc, oldFont);
    DeleteObject(f);
    SelectObject(dc, oldBmp);
    DeleteObject(bmp);
    DeleteDC(dc);
    return adv;
}

// src/vf2_game_text.missing_box
static int MissingBox(const UniFont &font, unsigned char *alpha, unsigned cap) {
    int px = font.px, h = font.lineHeight;
    int w = (px * 6 + 5) / 10; if (w < 4) w = 4;
    int ascent = (px * 7 + 5) / 10; if (ascent < 2) ascent = 2;
    int base = -font.top + (px * 108 + 50) / 100; if (base > h - 1) base = h - 1;
    int top = base - ascent; if (top < 0) top = 0;
    if ((unsigned)(w * h) > cap) return -1;
    for (int k = 0; k < w * h; ++k) alpha[k] = 0;
    for (int y = top; y <= base; ++y)
        for (int x = 1; x < w - 1; ++x)
            if (y == top || y == base || x == 1 || x == w - 2) alpha[y * w + x] = 255;
    return w;
}

// ================================================================ the fonts' glyph room
struct GlyphSlot { unsigned key[ut::kMaxClusterCps]; unsigned nk; int x, y, w; bool used; };
static const unsigned kSlots = 16384;

struct PatcherGlyph { unsigned cp; int x, y, w; };

struct FontRec {
    unsigned impl;            // the ldwFontImpl
    SDL_Surface *patcherSurf; // "Unicode Text\<font>.png", loaded once
    PatcherGlyph *patcher;    // its glyphs, by code point
    unsigned patcherCount;
    int index;                // UNI_FONTS index, -1 = not one of the four (left stock)
    int lineHeight, sheetW, stockH, nextX, nextY;
    int px, base;             // Use Unicode Font: the fitted pixel size and the baseline row (FitOverride)
    SDL_Surface *sheet;
    GlyphSlot *slots;
    // colour emoji (b200colour.inc): their cells on the sheet, and how many of them each tinted copy holds unchanged
    struct Cell { int x, y, w, probeX, probeY; } *colour;     // probe: its most opaque pixel
    unsigned colourCount;
    struct Stamp { SDL_Surface *surface; unsigned count; } stamps[16];
    struct RunSlot *runs;     // shaped runs drawn whole (RunGlyph), by their bytes
};
static const unsigned kColourCells = 1024;
static FontRec Fonts[16];
static unsigned FontCount;

#define IMPL_FIELD(impl, off) (*(int *)((unsigned)(impl) + (off)))

static unsigned HashKey(const unsigned *k, unsigned n) {
    unsigned h = 2166136261u;
    for (unsigned i = 0; i < n; ++i) { h ^= k[i]; h *= 16777619u; }
    return h ^ n;
}

static GlyphSlot *FindSlot(FontRec &f, const unsigned *key, unsigned n, bool insert) {
    if (!f.slots || n == 0 || n > ut::kMaxClusterCps) return 0;
    unsigned at = HashKey(key, n) & (kSlots - 1);
    for (unsigned probe = 0; probe < kSlots; ++probe) {
        GlyphSlot &s = f.slots[(at + probe) & (kSlots - 1)];
        if (!s.used) {
            if (!insert) return 0;
            s.used = true; s.nk = n;
            for (unsigned i = 0; i < n; ++i) s.key[i] = key[i];
            s.w = -1;
            return &s;
        }
        if (s.nk == n) {
            unsigned i = 0;
            while (i < n && s.key[i] == key[i]) ++i;
            if (i == n) return &s;
        }
    }
    return 0;
}

// GetImage's tint: every pixel AND (r, g, b, FFh) of the colour.
static SDL_Surface *Tinted(SDL_Surface *src, unsigned color) {
    SDL_PixelFormat *fmt = src->format;
    SDL_Surface *dst = SdlCreate(0, src->w, src->h, fmt->BitsPerPixel, fmt->Rmask, fmt->Gmask, fmt->Bmask, fmt->Amask);
    if (!dst) return 0;
    SdlLock(dst); SdlLock(src);
    unsigned mask = SdlMapRGBA(dst->format, (unsigned char)color, (unsigned char)(color >> 8),
                               (unsigned char)(color >> 16), 0xFF);
    for (int y = 0; y < src->h; ++y) {
        const unsigned *s = (const unsigned *)((unsigned char *)src->pixels + y * src->pitch);
        unsigned *d = (unsigned *)((unsigned char *)dst->pixels + y * dst->pitch);
        for (int x = 0; x < src->w; ++x) d[x] = s[x] & mask;
    }
    SdlUnlock(src); SdlUnlock(dst);
    return dst;
}

// HD Graphics (vf2sharp_b200.dll's renderer, the Virtual Villagers Fun Patcher's) sees only the game's own SDL calls;
// a surface this file frees with SDL directly it is told of first, through VV's VvfpHdOffscreen export (op 3: the
// surface is freed), so a picture SDL makes next at the same address is never taken for the old one. Looked up once
// that DLL is loaded (it is loaded by vf2outfits_b200.dll at the game's start); no DLL is loaded for it.
typedef void (__stdcall *HdOffscreenFn)(int op, void *surface, void *target, const int *args);

static HdOffscreenFn HdOffscreen() {
    static bool found;
    static HdOffscreenFn fn;
    if (!found) {
        HMODULE sharp = GetModuleHandleW(L"vf2sharp_b200.dll");
        if (!sharp) return 0;
        found = true;
        fn = (HdOffscreenFn)(void *)GetProcAddress(sharp, "VvfpHdOffscreen");
    }
    return fn;
}

// The font's tint cache (ldwFontImpl +41Ch: nodes { colour, surface, next }): every cached copy remade from the sheet.
static void RebuildTints(unsigned impl, SDL_Surface *sheet) {
    for (unsigned *node = *(unsigned **)(impl + 0x41C); node; node = (unsigned *)node[2]) {
        SDL_Surface *fresh = Tinted(sheet, node[0]);
        if (!fresh) continue;
        if (HdOffscreenFn hd = HdOffscreen()) hd(3, (void *)node[1], 0, 0);   // before the free (see above)
        SdlFree((SDL_Surface *)node[1]);
        node[1] = (unsigned)fresh;
    }
}

// A taller copy of the font's sheet: the stock pixels at the top, `extra` clear rows below; the font's image and
// height take it, and every tinted copy is remade. The old sheet is kept (never freed while the game may hold it).
static bool GrowSheet(FontRec &f, int extra) {
    unsigned imageImpl = (unsigned)IMPL_FIELD(f.impl, 0x0C);
    if (!imageImpl) return false;
    SDL_Surface *old = *(SDL_Surface **)imageImpl;
    if (!old || old->format->BytesPerPixel != 4) return false;
    SDL_PixelFormat *fmt = old->format;
    SDL_Surface *sheet = SdlCreate(0, old->w, old->h + extra, fmt->BitsPerPixel, fmt->Rmask, fmt->Gmask, fmt->Bmask,
                                   fmt->Amask);
    if (!sheet) return false;
    SdlLock(sheet); SdlLock(old);
    unsigned clear = SdlMapRGBA(sheet->format, 255, 255, 255, 0);
    for (int y = 0; y < sheet->h; ++y) {
        unsigned *d = (unsigned *)((unsigned char *)sheet->pixels + y * sheet->pitch);
        if (y < old->h) {
            const unsigned *s = (const unsigned *)((unsigned char *)old->pixels + y * old->pitch);
            for (int x = 0; x < old->w; ++x) d[x] = s[x];
        } else {
            for (int x = 0; x < sheet->w; ++x) d[x] = clear;
        }
    }
    SdlUnlock(old); SdlUnlock(sheet);
    *(SDL_Surface **)imageImpl = sheet;
    IMPL_FIELD(f.impl, 0x18) = sheet->h;
    f.sheet = sheet;
    RebuildTints(f.impl, sheet);
    for (unsigned i = 0; i < 16; ++i) f.stamps[i].surface = 0;      // every tinted copy is new: stamp them again
    return true;
}

// A glyph cell (white, alpha) into the sheet and every tinted copy; returns its slot's place.
static bool PlaceGlyph(FontRec &f, GlyphSlot *slot, const unsigned char *alpha, int w) {
    if (w <= 0) { slot->w = 0; slot->x = slot->y = 0; return true; }
    if (w > f.sheetW) w = f.sheetW;
    if (f.nextX + w > f.sheetW) { f.nextX = 0; f.nextY += f.lineHeight; }
    if (f.nextY + f.lineHeight > f.sheet->h) {
        int extra = f.sheet->h - f.stockH;               // double the glyph room
        if (extra < 8 * f.lineHeight) extra = 8 * f.lineHeight;
        if (!GrowSheet(f, extra)) return false;
    }
    int gx = f.nextX, gy = f.nextY;
    f.nextX += w;
    SDL_Surface *s = f.sheet;
    SdlLock(s);
    for (int y = 0; y < f.lineHeight; ++y) {
        unsigned *row = (unsigned *)((unsigned char *)s->pixels + (gy + y) * s->pitch);
        for (int x = 0; x < w; ++x) row[gx + x] = SdlMapRGBA(s->format, 255, 255, 255, alpha[y * w + x]);
    }
    SdlUnlock(s);
    for (unsigned *node = *(unsigned **)(f.impl + 0x41C); node; node = (unsigned *)node[2]) {
        SDL_Surface *t = (SDL_Surface *)node[1];
        if (!t || t->h < gy + f.lineHeight) continue;
        unsigned color = node[0];
        unsigned mask = SdlMapRGBA(t->format, (unsigned char)color, (unsigned char)(color >> 8),
                                   (unsigned char)(color >> 16), 0xFF);
        SdlLock(t);
        for (int y = 0; y < f.lineHeight; ++y) {
            unsigned *row = (unsigned *)((unsigned char *)t->pixels + (gy + y) * t->pitch);
            for (int x = 0; x < w; ++x) row[gx + x] = SdlMapRGBA(t->format, 255, 255, 255, alpha[y * w + x]) & mask;
        }
        SdlUnlock(t);
    }
    slot->x = gx; slot->y = gy; slot->w = w;
    return true;
}

// Every colour cell into every tinted copy of the sheet, unchanged (the game's tint ANDs its colour with each pixel,
// which would recolour an emoji): each copy is stamped once per cell; a copy the game made since (a new text colour),
// or one whose first cell no longer matches the sheet, is stamped whole.
static void StampColour(FontRec &f) {
    if (!f.colourCount || !f.sheet) return;
    SDL_Surface *sheet = f.sheet;
    for (unsigned *node = *(unsigned **)(f.impl + 0x41C); node; node = (unsigned *)node[2]) {
        SDL_Surface *t = (SDL_Surface *)node[1];
        if (!t || t == sheet || t->w != sheet->w || t->h < sheet->h || t->format->BytesPerPixel != 4) continue;
        FontRec::Stamp *st = 0;
        for (unsigned i = 0; i < 16 && !st; ++i) if (f.stamps[i].surface == t) st = &f.stamps[i];
        unsigned from = 0;
        if (st) {
            const FontRec::Cell &c = f.colour[0];
            int y = c.probeY, x = c.probeX;
            unsigned a = *(const unsigned *)((const unsigned char *)sheet->pixels + y * sheet->pitch + 4 * x);
            unsigned b = *(const unsigned *)((const unsigned char *)t->pixels + y * t->pitch + 4 * x);
            if (a == b) from = st->count;
            if (from >= f.colourCount) continue;
        } else {
            unsigned slot = 0;
            for (unsigned i = 0; i < 16; ++i) if (!f.stamps[i].surface) { slot = i; break; }
            if (f.stamps[slot].surface) slot = (unsigned)(((unsigned)t >> 4) % 16);     // all in use: replace one
            st = &f.stamps[slot];
            st->surface = t;
        }
        SdlLock(t); SdlLock(sheet);
        for (unsigned k = from; k < f.colourCount; ++k) {
            const FontRec::Cell &c = f.colour[k];
            for (int y = 0; y < f.lineHeight; ++y) {
                const unsigned *s = (const unsigned *)((const unsigned char *)sheet->pixels + (c.y + y) * sheet->pitch) + c.x;
                unsigned *d = (unsigned *)((unsigned char *)t->pixels + (c.y + y) * t->pitch) + c.x;
                for (int x = 0; x < c.w; ++x) d[x] = s[x];
            }
        }
        SdlUnlock(sheet); SdlUnlock(t);
        st->count = f.colourCount;
    }
}

// A colour cell (straight R, G, B, A) into the sheet with its own colours, and into every tinted copy unchanged.
static bool PlaceColour(FontRec &f, GlyphSlot *slot, const unsigned char *rgba, int w) {
    if (w <= 0 || w > f.sheetW) return false;
    if (!f.colour) f.colour = (FontRec::Cell *)Alloc(sizeof(FontRec::Cell) * kColourCells);
    if (!f.colour || f.colourCount >= kColourCells) return false;
    static unsigned char none[512 * 64];                 // clear: PlaceGlyph reserves the room
    if ((unsigned)(w * f.lineHeight) > sizeof(none) || !PlaceGlyph(f, slot, none, w)) return false;
    SDL_Surface *s = f.sheet;
    SdlLock(s);
    for (int y = 0; y < f.lineHeight; ++y) {
        unsigned *row = (unsigned *)((unsigned char *)s->pixels + (slot->y + y) * s->pitch);
        for (int x = 0; x < w; ++x) {
            const unsigned char *p = rgba + (y * w + x) * 4;
            row[slot->x + x] = SdlMapRGBA(s->format, p[0], p[1], p[2], p[3]);
        }
    }
    SdlUnlock(s);
    int best = -1, bx = 0, by = 0;
    for (int k = 0; k < w * f.lineHeight; ++k) if (rgba[4 * k + 3] > best) { best = rgba[4 * k + 3]; bx = k % w; by = k / w; }
    FontRec::Cell c = { slot->x, slot->y, w, slot->x + bx, slot->y + by };
    f.colour[f.colourCount++] = c;
    StampColour(f);
    return true;
}

// "Unicode Text\<font>.png" + ".txt": the patcher-made glyphs. The picture stays loaded; a glyph is copied into the
// font's room the first time it is drawn (so the room, and every tinted copy of it, holds only what is used).
static void LoadPatcherGlyphs(FontRec &f) {
    if (!ImgLoad) return;
    const char *name = UNI_FONTS[f.index].name;
    wchar_t rel[64] = L"Unicode Text\\";
    unsigned n = 0;
    while (rel[n]) ++n;
    for (unsigned i = 0; name[i] && n < 50; ++i) rel[n++] = (wchar_t)name[i];
    rel[n] = 0;
    wchar_t txt[MAX_PATH], png[MAX_PATH], tmp[64];
    for (unsigned i = 0; i <= n; ++i) tmp[i] = rel[i];
    lstrcatW(tmp, L".txt");
    if (!InFolder(tmp, txt)) return;
    for (unsigned i = 0; i <= n; ++i) tmp[i] = rel[i];
    lstrcatW(tmp, L".png");
    if (!InFolder(tmp, png)) return;
    HANDLE h = CreateFileW(txt, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD size = GetFileSize(h, 0), got = 0;
    char *text = size && size < (8u << 20) ? (char *)Alloc(size + 1) : 0;
    bool ok = text && ReadFile(h, text, size, &got, 0) && got == size;
    CloseHandle(h);
    if (!ok) { Release(text); return; }
    char utf8[MAX_PATH * 3];
    if (!WideCharToMultiByte(CP_UTF8, 0, png, -1, utf8, sizeof(utf8), 0, 0)) { Release(text); return; }
    SDL_Surface *src = ImgLoad(utf8);
    if (!src) { Release(text); Log("a patcher-made glyph picture could not be read"); return; }
    unsigned cap = 0;
    for (DWORD i = 0; i < size; ++i) if (text[i] == '\n') ++cap;
    f.patcher = (PatcherGlyph *)Alloc(sizeof(PatcherGlyph) * (cap + 1));
    if (!f.patcher) { SdlFree(src); Release(text); return; }
    int height = -1;
    for (char *line = text; line && *line;) {
        char *end = line;
        while (*end && *end != '\n') ++end;
        char keep = *end;
        *end = 0;
        if (line[0] == 'h' && line[1] == 'e') {                       // "height N"
            height = 0;
            for (char *p = line + 7; *p >= '0' && *p <= '9'; ++p) height = height * 10 + (*p - '0');
        } else if (line[0] != '#' && line[0] != 'f' && line[0] != 'c' && height == f.lineHeight) {
            unsigned v[4] = { 0, 0, 0, 0 };
            unsigned field = 0;
            for (char *p = line; *p && field < 4; ++p) {
                if (*p == '\t') { ++field; continue; }
                unsigned d = (*p >= '0' && *p <= '9') ? (unsigned)(*p - '0') :
                             (*p >= 'A' && *p <= 'F') ? (unsigned)(*p - 'A' + 10) : 99;
                if (d == 99) continue;
                v[field] = v[field] * (field == 0 ? 16u : 10u) + d;
            }
            int gx = (int)v[1], gy = (int)v[2], gw = (int)v[3];
            if (field == 3 && gw > 0 && gw <= f.sheetW && gx + gw <= src->w && gy + f.lineHeight <= src->h &&
                f.patcherCount < cap + 1) {
                PatcherGlyph &g = f.patcher[f.patcherCount++];
                g.cp = v[0]; g.x = gx; g.y = gy; g.w = gw;
            }
        }
        *end = keep;
        line = keep ? end + 1 : 0;
    }
    Release(text);
    // the file lists the code points in rising order; keep only a sorted list (a binary search finds them)
    for (unsigned i = 1; i < f.patcherCount; ++i)
        if (f.patcher[i].cp <= f.patcher[i - 1].cp) { f.patcherCount = 0; break; }
    if (!f.patcherCount) { SdlFree(src); return; }
    f.patcherSurf = src;
    B200Unicode_Status.patcherGlyphs += f.patcherCount;
}

// The patcher-made glyph of cp as an alpha cell, or -1.
static int PatcherCell(FontRec &f, unsigned cp, unsigned char *cell, unsigned cap) {
    if (!f.patcherSurf) return -1;
    unsigned lo = 0, hi = f.patcherCount;
    while (lo < hi) {
        unsigned mid = (lo + hi) / 2;
        if (f.patcher[mid].cp < cp) lo = mid + 1; else hi = mid;
    }
    if (lo >= f.patcherCount || f.patcher[lo].cp != cp) return -1;
    const PatcherGlyph &g = f.patcher[lo];
    if ((unsigned)(g.w * f.lineHeight) > cap) return -1;
    SDL_Surface *src = f.patcherSurf;
    SdlLock(src);
    for (int y = 0; y < f.lineHeight; ++y) {
        const unsigned char *row = (const unsigned char *)src->pixels + (g.y + y) * src->pitch;
        for (int x = 0; x < g.w; ++x) {
            unsigned pixel = 0;
            const unsigned char *p = row + (g.x + x) * src->format->BytesPerPixel;
            for (unsigned k = 0; k < src->format->BytesPerPixel && k < 4; ++k) pixel |= (unsigned)p[k] << (8 * k);
            unsigned char r, gg, b, a;
            SdlGetRGBA(pixel, src->format, &r, &gg, &b, &a);
            cell[y * g.w + x] = a;
        }
    }
    SdlUnlock(src);
    return g.w;
}
static void FitOverride(FontRec &f, unsigned impl);    // Use Unicode Font: below
static int FaceMeasure(const wchar_t *face, int px, int weight, const char *text, bool ascent);

// The record of a font object; the first time, the font is recognised by its glyph widths and given its room.
static FontRec *Ensure(unsigned impl) {
    if (!impl) return 0;
    for (unsigned i = 0; i < FontCount; ++i) if (Fonts[i].impl == impl) return &Fonts[i];
    if (FontCount >= sizeof(Fonts) / sizeof(Fonts[0])) return 0;
    FontRec &f = Fonts[FontCount++];
    f.impl = impl; f.index = -1; f.sheet = 0; f.slots = 0; f.patcherSurf = 0; f.patcher = 0; f.patcherCount = 0;
    f.colour = 0; f.colourCount = 0; f.runs = 0;
    for (unsigned i = 0; i < 16; ++i) f.stamps[i].surface = 0;
    const int *table = (const int *)IMPL_FIELD(impl, 0x10);
    int lineHeight = IMPL_FIELD(impl, 0x04);
    if (!table || !IMPL_FIELD(impl, 0x0C)) return &f;
    for (unsigned k = 0; k < sizeof(UNI_FONTS) / sizeof(UNI_FONTS[0]); ++k) {
        const UniFont &u = UNI_FONTS[k];
        if (u.lineHeight != lineHeight) continue;
        unsigned j = 0;
        while (j < 24 && table[5 * j] && table[5 * j + 3] - table[5 * j + 1] == u.signature[j]) ++j;
        if (j == 24) { f.index = (int)k; break; }
    }
    if (f.index < 0) return &f;
    SDL_Surface *old = *(SDL_Surface **)IMPL_FIELD(impl, 0x0C);
    f.slots = (GlyphSlot *)Alloc(sizeof(GlyphSlot) * kSlots);
    if (!old || !f.slots) { f.index = -1; return &f; }
    f.lineHeight = lineHeight;
    f.sheetW = old->w;
    f.stockH = old->h;
    if (!GrowSheet(f, 16 * lineHeight)) { f.index = -1; return &f; }
    f.nextX = 0;
    f.nextY = f.stockH;
    f.px = UNI_FONTS[f.index].px;
    // the game font's baseline row: its fitted Segoe UI's (src/vf2_game_text.unicode_baseline); every Windows face
    // is drawn on it (TA_BASELINE), so a face with another ascent (the bundled fonts) sits where the game's letters do
    f.base = UNI_FONTS[f.index].top + FaceMeasure(L"Segoe UI", f.px, UNI_FONTS[f.index].weight, 0, true);
    if (Mode == 2) FitOverride(f, impl);
    LoadPatcherGlyphs(f);
    ++B200Unicode_Status.fonts;
    return &f;
}

static FontRec *Find(unsigned impl) {
    for (unsigned i = 0; i < FontCount; ++i) if (Fonts[i].impl == impl) return &Fonts[i];
    return 0;
}

// ================================================================ which glyph a character uses
struct Rect { int l, t, r, b; };

static bool HasStock(unsigned impl, unsigned cp) {
    if (cp >= 0x100) return false;
    if (cp < 0x20 || cp == 0x7F) return true;
    const int *charmap = (const int *)(impl + 0x1C);
    const int *table = (const int *)IMPL_FIELD(impl, 0x10);
    int k = charmap[cp];
    return (unsigned)table[5 * k] == cp || (k == 0 && (unsigned)table[0] == cp);
}

static Rect StockRect(unsigned impl, unsigned b) {
    const int *charmap = (const int *)(impl + 0x1C);
    const int *table = (const int *)IMPL_FIELD(impl, 0x10);
    const int *e = table + 5 * charmap[b & 0xFF];
    Rect r = { e[1], e[2], e[3], e[4] };
    return r;
}

// ================================================================ Use Unicode Font
// src/vf2_game_text.fit_unicode_font / unicode_baseline (VF1's FitChosenFont, the same arithmetic): the size at
// which kFitReference is as wide in the chosen face as the game font draws it, within 60% to 130% of the game
// font's fitted Segoe UI size (that size when the face is not installed); every face's baseline where Segoe UI's
// falls in the game font's line.
static const char kFitReference[] = "The quick brown fox jumps over the lazy dog 0123456789";

// GetTextExtentPoint32W of text in face (0 when Windows has no font of that name), or tmAscent when ascent.
static int FaceMeasure(const wchar_t *face, int px, int weight, const char *text, bool ascent) {
    HDC dc = CreateCompatibleDC(0);
    if (!dc) return 0;
    HFONT f = MakeFont(face, px, weight);
    HGDIOBJ old = SelectObject(dc, f);
    int out = 0;
    if (ascent) {
        TEXTMETRICW tm;
        if (GetTextMetricsW(dc, &tm)) out = tm.tmAscent;
    } else {
        wchar_t got[LF_FACESIZE], w[64];
        int n = 0;
        while (text[n] && n < 63) { w[n] = (wchar_t)(unsigned char)text[n]; ++n; }
        SIZE size = { 0, 0 };
        if (GetTextFaceW(dc, LF_FACESIZE, got) && lstrcmpiW(got, face) == 0 && GetTextExtentPoint32W(dc, w, n, &size))
            out = size.cx;
    }
    SelectObject(dc, old);
    DeleteObject(f);
    DeleteDC(dc);
    return out;
}

static void FitOverride(FontRec &f, unsigned impl) {
    const UniFont &font = UNI_FONTS[f.index];
    f.base = font.top + FaceMeasure(L"Segoe UI", font.px, font.weight, 0, true);
    int game = 0;
    for (const char *p = kFitReference; *p; ++p) {
        Rect r = StockRect(impl, (unsigned char)*p);
        game += r.r - r.l;
    }
    int width = OverrideFace[0] ? FaceMeasure(OverrideFace, font.px, font.weight, kFitReference, false) : 0;
    if (width <= 0 || game <= 0) return;
    int em = (font.px * game * 2 + width) / (2 * width);
    int lo = font.px * 6 / 10, hi = font.px * 13 / 10;
    f.px = em < lo ? lo : em > hi ? hi : em;
}

#ifndef B200UNICODE_CLIP
#include "b200colour.inc"     // colour emoji: Direct2D / DirectWrite, never tinted
#endif

// src/vf2_game_text.GameFont.glyph. create: false = never make a glyph now (while the game holds a tinted sheet).
static bool GlyphFor(FontRec *f, unsigned impl, const ut::Unit &u, const unsigned char *raw, bool create, Rect &out) {
    bool known = f && f->index >= 0;
    if (!known || Mode != 2) {
        if (u.size == 1 && (raw[u.start] < 0x80 || HasStock(impl, u.cps[0]))) { out = StockRect(impl, raw[u.start]); return true; }
        if (!known) { out = StockRect(impl, raw[u.start]); return true; }
        unsigned cp = u.ncp == 1 ? u.cps[0] : ut::Composed(u);
        if (cp && cp < 0x100 && HasStock(impl, cp)) { out = StockRect(impl, cp); return true; }
        if (cp) {
            GlyphSlot *s = FindSlot(*f, &cp, 1, false);
            if (s && s->w >= 0) { Rect r = { s->x, s->y, s->x + s->w, s->y + f->lineHeight }; out = r; return true; }
            if (create && !s) {
                static unsigned char pcell[512 * 64];
                int w = PatcherCell(*f, cp, pcell, sizeof(pcell));
                if (w >= 0) {
                    s = FindSlot(*f, &cp, 1, true);
                    if (s && PlaceGlyph(*f, s, pcell, w)) {
                        Rect r = { s->x, s->y, s->x + s->w, s->y + f->lineHeight };
                        out = r;
                        return true;
                    }
                }
            }
        }
    }
    unsigned n = u.ncp < ut::kMaxClusterCps ? u.ncp : ut::kMaxClusterCps;
    unsigned key[ut::kMaxClusterCps];
    for (unsigned i = 0; i < n; ++i) key[i] = u.cps[i];
    if (Mode == 2) key[0] |= 0x80000000u;        // the override face's glyphs are their own (never the sheet's)
    GlyphSlot *s = FindSlot(*f, key, n, create);
    if (!s) return false;
    if (s->w < 0) {
        if (!create) return false;
        static unsigned char cell[512 * 64];
#ifndef B200UNICODE_CLIP
        static unsigned char rgba[4 * 512 * 64];
        int cw = ColourGlyph(u, *f, rgba, sizeof(rgba));                          // a colour emoji (b200colour.inc)
        if (cw > 0 && PlaceColour(*f, s, rgba, cw)) {
            ++B200Unicode_Status.colourGlyphs;
            Rect r = { s->x, s->y, s->x + s->w, s->y + f->lineHeight };
            out = r;
            return true;
        }
#endif
        const UniFont &font = UNI_FONTS[f->index];
        int w = RenderRuntime(u, font, f->px, f->base, true, cell, sizeof(cell));     // both modes: on the baseline
        if (w < 0) { w = MissingBox(font, cell, sizeof(cell)); ++B200Unicode_Status.boxes; }
        else ++B200Unicode_Status.runtimeGlyphs;
        if (w < 0 || !PlaceGlyph(*f, s, cell, w)) { s->w = 0; }
    }
    Rect r = { s->x, s->y, s->x + s->w, s->y + f->lineHeight };
    out = r;
    return true;
}

static int WidthOf(FontRec *f, unsigned impl, const ut::Unit &u, const unsigned char *raw) {
    Rect r;
    if (!GlyphFor(f, impl, u, raw, true, r)) return 0;
    return r.r - r.l;
}

struct WidthCtx { FontRec *f; unsigned impl; const unsigned char *raw; };
static int CtxWidth(void *ctx, const ut::Unit &u) {
    WidthCtx *c = (WidthCtx *)ctx;
    if (u.ncp == 1 && u.cps[0] == 0x20 && u.size == 1 && c->raw[u.start] != ' ') {
        // the space a line break became (GetNextJustifiedLine measures it as ' ')
        static const unsigned char space[2] = { ' ', 0 };
        ut::Unit s = u;
        s.start = 0;
        return WidthOf(c->f, c->impl, s, space);
    }
    return WidthOf(c->f, c->impl, u, c->raw);
}

// ================================================================ shaped runs (b200shape.h; src/vf2_game_text.run_glyph)
// A run of Arabic, Hebrew, Indic, Thai ... letters drawn whole by ExtTextOutW of its text (Uniscribe shapes it and puts
// it in visual order) in the first face of the chain that has every letter of it (Use Unicode Font: the chosen face
// first), at the font's em on its baseline row, cut to its extent, with the sheet's alpha levels; kept in the font's
// glyph room like any glyph, by its bytes. A run no face has whole, or wider than the font's sheet, is drawn a
// character at a time, as before.
struct RunSlot { unsigned hash, len; unsigned char *bytes; int x, y, w; bool fits; };
static const unsigned kRunSlots = 2048;

static const wchar_t *FaceForRun(const unsigned *cps, unsigned n) {
    bool assigned = true;
    for (unsigned i = 0; i < n; ++i) if (cps[i] != 0x20 && !Ignorable(cps[i]) && !IsAssigned(cps[i])) assigned = false;
    for (int k = Mode == 2 && OverrideFace[0] ? -1 : 0; k < (int)kChainCount; ++k) {
        const wchar_t *face = k < 0 ? OverrideFace : kChain[k];
        if (k == (int)kBundledFirst && !assigned) break;
        CmapCache *cm = CmapOf(face, FW_NORMAL);
        unsigned i = 0;
        while (i < n && (cps[i] == 0x20 || Ignorable(cps[i]) || GlyphIndex(cm, cps[i]))) ++i;
        if (i == n) return face;
    }
    return 0;
}

// The run's cell (alpha, width x lineHeight) into a new buffer; returns the width (its extent), or -1.
static int RenderRun(const wchar_t *face, const FontRec &f, const wchar_t *text, int units, unsigned char **cell) {
    const UniFont &font = UNI_FONTS[f.index];
    // Unifont as RenderRuntime draws it: a fallback at the game's letter height, thickened for a bold game font
    bool unifont = IsUnifont(face);
    int px = unifont && face != OverrideFace ? UnifontPx(f.px) : f.px;
    int bold = unifont && font.weight >= 600 ? (px + 7) / 14 : 0;
    int h = f.lineHeight, pad = px > 1 ? px : 1;
    HDC dc = CreateCompatibleDC(0);
    if (!dc) return -1;
    HFONT hf = MakeFont(face, px, WeightFor(face, font.weight));
    HGDIOBJ oldFont = SelectObject(dc, hf);
    SIZE size = { 0, 0 };
    int adv = GetTextExtentPoint32W(dc, text, units, &size) ? size.cx : 0;
    if (adv > 0) adv += bold;
    int out = -1;
    if (adv > 0 && adv <= f.sheetW) {
        int width = adv + 2 * pad;
        BITMAPINFO bmi;
        for (unsigned k = 0; k < sizeof(bmi); ++k) ((unsigned char *)&bmi)[k] = 0;
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = width;
        bmi.bmiHeader.biHeight = -h;
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        void *bits = 0;
        HBITMAP bmp = CreateDIBSection(dc, &bmi, DIB_RGB_COLORS, &bits, 0, 0);
        *cell = (unsigned char *)Alloc((unsigned)(adv * h));
        if (bmp && bits && *cell) {
            HGDIOBJ oldBmp = SelectObject(dc, bmp);
            SetTextColor(dc, 0x00FFFFFF);
            SetBkColor(dc, 0);
            SetBkMode(dc, OPAQUE);
            SetTextAlign(dc, TA_BASELINE);
            unsigned char *b = (unsigned char *)bits;
            for (int k = 0; k < width * h * 4; ++k) b[k] = 0;
            ExtTextOutW(dc, pad, f.base, 0, 0, text, (UINT)units, 0);
            GdiFlush();
            for (int y = 0; y < h; ++y)
                for (int x = 0; x < adv; ++x) {
                    unsigned char m = 0;
                    for (int k = 0; k <= bold && k <= pad + x; ++k) {
                        unsigned char v = b[(y * width + pad + x - k) * 4 + 1];
                        if (v > m) m = v;
                    }
                    (*cell)[y * adv + x] = font.alpha[m];
                }
            SelectObject(dc, oldBmp);
            out = adv;
        }
        if (bmp) DeleteObject(bmp);
    }
    SelectObject(dc, oldFont);
    DeleteObject(hf);
    DeleteDC(dc);
    return out;
}

// The glyph of the run raw[start .. end), made now when create (else only when made already); false: it is drawn a
// character at a time.
static bool RunGlyph(FontRec *f, const unsigned char *raw, unsigned start, unsigned end, bool create, Rect &out) {
    if (!f || f->index < 0 || end <= start || end - start > sh::kMaxRunBytes) return false;
    if (!f->runs) f->runs = (RunSlot *)Alloc(sizeof(RunSlot) * kRunSlots);
    if (!f->runs) return false;
    unsigned n = end - start, h = HashKey(0, 0);
    for (unsigned i = 0; i < n; ++i) { h ^= raw[start + i]; h *= 16777619u; }
    RunSlot *slot = 0;
    for (unsigned probe = 0; probe < kRunSlots && !slot; ++probe) {
        RunSlot &s = f->runs[(h + probe) & (kRunSlots - 1)];
        if (!s.bytes) { slot = &s; break; }
        if (s.hash != h || s.len != n) continue;
        unsigned i = 0;
        while (i < n && s.bytes[i] == raw[start + i]) ++i;
        if (i < n) continue;
        if (!s.fits) return false;
        Rect r = { s.x, s.y, s.x + s.w, s.y + f->lineHeight };
        out = r;
        return true;
    }
    if (!slot || !create) return false;
    slot->bytes = (unsigned char *)Alloc(n);
    if (!slot->bytes) return false;
    for (unsigned i = 0; i < n; ++i) slot->bytes[i] = raw[start + i];
    slot->hash = h; slot->len = n; slot->fits = false;
    static unsigned cps[sh::kMaxRunBytes];
    static wchar_t text[2 * sh::kMaxRunBytes + 2];
    unsigned count = ut::Decode(raw + start, n, cps, sh::kMaxRunBytes);
    int units = 0;
    for (unsigned i = 0; i < count; ++i) {
        unsigned cp = cps[i];
        if (cp >= 0x10000) { text[units++] = (wchar_t)(0xD800 + ((cp - 0x10000) >> 10)); text[units++] = (wchar_t)(0xDC00 + ((cp - 0x10000) & 0x3FF)); }
        else text[units++] = (wchar_t)cp;
    }
    const wchar_t *face = FaceForRun(cps, count);
    unsigned char *cell = 0;
    int w = face ? RenderRun(face, *f, text, units, &cell) : -1;
    GlyphSlot place;
    place.w = -1;
    if (w > 0 && PlaceGlyph(*f, &place, cell, w)) {
        slot->x = place.x; slot->y = place.y; slot->w = place.w; slot->fits = true;
        ++B200Unicode_Status.shapedRuns;
    }
    Release(cell);
    if (!slot->fits) return false;
    Rect r = { slot->x, slot->y, slot->x + slot->w, slot->y + f->lineHeight };
    out = r;
    return true;
}

// At the character u (`it` just after it): when a shaped run starts here and is drawn whole, its glyph, and `it`
// moved past it (src/vf2_game_text._pieces).
static bool RunPiece(FontRec *f, ut::Units &it, const ut::Unit &u, const unsigned char *raw, bool create, Rect &g,
                     unsigned *size) {
    if (!f || f->index < 0 || !sh::Group(u.cps[0])) return false;
    unsigned end = sh::RunEnd(it, u);
    if (!end || !RunGlyph(f, raw, u.start, end, create, g)) return false;
    it.pos = end;
    *size = end - u.start;
    return true;
}

// ================================================================ long names (b200names.inc)
#ifdef B200UNICODE_CLIP
static const unsigned char *Expand(unsigned, const unsigned char *, unsigned char *, unsigned, bool) { return 0; }
static bool NameGetText(unsigned, const unsigned char *, unsigned, char *, int) { return false; }
static void NameSetText(unsigned, const char **) {}
static bool IsNameBox(unsigned) { return false; }
static unsigned WindowFont() { return 0; }
static void FlushNames() {}
#else
static const unsigned char *Expand(unsigned impl, const unsigned char *text, unsigned char *out, unsigned cap,
                                   bool justified);
static bool NameGetText(unsigned impl, const unsigned char *src, unsigned n, char *dst, int size);
static void NameSetText(unsigned impl, const char **text);
static bool IsNameBox(unsigned impl);
static unsigned WindowFont();          // the game window's font (a box without its own is drawn in it), or 0
static void FlushNames();
#endif

// ================================================================ drawing
static void BlitGlyph(void *window, SDL_Surface *surf, const Rect &g, int x, int y, unsigned color) {
    int rect[4] = { g.l, g.t, g.r, g.b };
    int cx = x, cy = y;
    if (!((ClipRectFn)SITE(CLIP_RECT))(window, rect, &cx, &cy)) return;
    if ((color >> 24) == 0xFF) {
        SDL_Rect s = { rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1] };
        SDL_Rect d = { cx, cy, s.w, s.h };
        ((UpperBlitFn)SITE(UPPER_BLIT))(surf, &s, *(SDL_Surface **)((unsigned)window + 0x30), &d);
    } else {
        float alpha = (float)(color >> 24) / 255.0f;
        ((BlitAlphaFn)SITE(BLIT_ALPHA))(window, surf, cx, cy, rect[0], rect[1], rect[2], rect[3], alpha, 1.0f, true);
    }
}

// Make every glyph a text needs before the game's tinted sheet is taken (a new glyph may remake the sheet).
static bool JustMapped(const ut::Unit &u, const unsigned char *raw, const ut::Unit **mapped);

static void Prepare(FontRec *f, unsigned impl, const unsigned char *text, unsigned limit) {
    ut::Units it;
    it.Init(text, ut::Length(text));
    ut::Unit u;
    Rect r;
    const ut::Unit *mapped;
    unsigned size;
    while (it.Next(u) && u.start + u.size <= limit) {
        if (u.IsNewline() || JustMapped(u, text, &mapped)) continue;
        if (RunPiece(f, it, u, text, true, r, &size)) continue;                     // a shaped run, drawn whole
        GlyphFor(f, impl, u, text, true, r);
    }
}

static unsigned FontOf(void *window, void *font) {
    if (!font) font = *(void **)((unsigned)window + 0x5C);
    return font ? *(unsigned *)((unsigned)font + 4) : 0;
}

#include "b200screen.inc"     // nothing runs off the screen

// ldwGameWindowImpl::DrawString(text, x, y, colour, font) per character.
static void __fastcall UniDrawString(void *window, void *, const char *text, int x, int y, unsigned color, void *font) {
    unsigned impl = FontOf(window, font);
    if (!impl || !IMPL_FIELD(impl, 0x0C) || !text) return;
    const unsigned char *raw = (const unsigned char *)text;
    static unsigned char whole[4096];
    FlushNames();                                                                              // pending Names records
    if (const unsigned char *e = Expand(impl, raw, whole, sizeof(whole), false)) raw = e;     // whole names
    if ((color >> 24) == 0) color = *(const unsigned *)SITE(WHITE);
    FontRec *f = Ensure(impl);
    raw = OnScreen(window, f, impl, raw, &x, &y);             // never off the screen (b200screen.inc)
    Prepare(f, impl, raw, 0xFFFFFFFF);
    SDL_Surface *surf = ((GetImageFn)SITE(GET_IMAGE))((void *)impl, color);
    if (!surf) return;
    if (f && f->index >= 0) StampColour(*f);                  // colour emoji keep their colours in this tint too
    int kern = IMPL_FIELD(impl, 0x08), x0 = x;
    ut::Units it;
    it.Init(raw, ut::Length(raw));
    ut::Unit u;
    while (it.Next(u)) {
        if (u.IsNewline()) { y += IMPL_FIELD(impl, 0x04); x = x0; continue; }
        Rect g;
        unsigned size;
        if (!RunPiece(f, it, u, raw, false, g, &size) && !GlyphFor(f, impl, u, raw, false, g)) continue;
        int w = g.r - g.l;
        if (!w) continue;
        BlitGlyph(window, surf, g, x, y, color);
        x += w + kern;
    }
}

struct JustState { bool active; unsigned impl; unsigned count; ut::Unit units[128]; bool run[128];
                   const unsigned char *raw; };
static JustState Just;

// The glyph of mapped byte b's character (a run: raw[start .. start + size), drawn whole).
static bool MappedGlyph(FontRec *f, unsigned impl, unsigned b, Rect &g) {
    const ut::Unit &m = Just.units[b];
    return Just.run[b] ? RunGlyph(f, Just.raw, m.start, m.start + m.size, false, g)
                       : GlyphFor(f, impl, m, Just.raw, false, g);
}

// Inside DrawStringJustified's call (the only stock caller of DrawChars, which it calls on a literal " " to measure a
// space), a byte 80h..FFh of the mapped copy is the character it stands for.
static bool JustMapped(const ut::Unit &u, const unsigned char *raw, const ut::Unit **mapped) {
    if (!Just.active || u.size != 1 || raw[u.start] < 0x80 || raw[u.start] - 0x80u >= Just.count) return false;
    *mapped = &Just.units[raw[u.start] - 0x80];
    return true;
}

// ldwGameWindowImpl::DrawChars(text, count, x, y, measureOnly, colour, font): at most `count` bytes, never part of a
// character; returns how far x moved.
static int __fastcall UniDrawChars(void *window, void *, const char *text, int count, int x, int y, int measureOnly,
                                   unsigned color, void *font) {
    unsigned impl = FontOf(window, font);
    if (!impl || !IMPL_FIELD(impl, 0x0C) || !text) return 0;
    const unsigned char *raw = (const unsigned char *)text;
    if ((color >> 24) == 0) color = *(const unsigned *)SITE(WHITE);
    FontRec *f = Ensure(impl);
    Prepare(f, impl, raw, count > 0 ? (unsigned)count : 0);
    SDL_Surface *surf = ((GetImageFn)SITE(GET_IMAGE))((void *)impl, color);
    if (!surf) return 0;
    if (f && f->index >= 0) StampColour(*f);                  // colour emoji keep their colours in this tint too
    int kern = IMPL_FIELD(impl, 0x08), x0 = x;
    unsigned used = 0;
    ut::Units it;
    it.Init(raw, ut::Length(raw));
    ut::Unit u;
    while (it.Next(u)) {
        Rect g;
        const ut::Unit *mapped = 0;
        unsigned size = u.size;
        bool ok;
        if (JustMapped(u, raw, &mapped)) {
            ok = MappedGlyph(f, impl, (unsigned)(mapped - Just.units), g);
        } else {
            ut::Units before = it;
            ok = RunPiece(f, it, u, raw, false, g, &size);
            if (ok && (int)(used + size) > count) { it = before; break; }           // a run is never cut by count
            if (!ok) ok = GlyphFor(f, impl, u, raw, false, g);
        }
        if ((int)(used + size) > count) break;
        used += size;
        if (u.IsNewline()) { y += IMPL_FIELD(impl, 0x04); x = x0; continue; }
        if (!ok) continue;
        int w = g.r - g.l;
        if (!w) continue;
        if (!(measureOnly & 0xFF)) BlitGlyph(window, surf, g, x, y, color);
        x += w + kern;
    }
    return x - x0;
}

// ldwFont::GetWidth(text, scale)
static int __fastcall UniGetWidth(void *font, void *, const char *text, float scale) {
    unsigned impl = *(unsigned *)((unsigned)font + 4);
    if (!impl || !IMPL_FIELD(impl, 0x0C) || !text) return 0;
    static unsigned char whole[4096];
    if (const unsigned char *e = Expand(impl, (const unsigned char *)text, whole, sizeof(whole), false))
        text = (const char *)e;                                                     // whole names
    WidthCtx c = { Ensure(impl), impl, (const unsigned char *)text };
    // ut::GetWidth's arithmetic, a shaped run being one piece of its whole width (src/vf2_game_text.get_width)
    const unsigned char *raw = (const unsigned char *)text;
    int kerning = IMPL_FIELD(impl, 0x08), widest = 0, cur = 0;
    ut::Units it;
    it.Init(raw, ut::Length(raw));
    ut::Unit u;
    while (it.Next(u)) {
        if (u.IsNewline()) {
            if (cur && cur > widest) widest = cur;
            cur = 0;
            continue;
        }
        Rect g;
        unsigned size;
        int w = RunPiece(c.f, it, u, raw, true, g, &size) ? g.r - g.l : CtxWidth(&c, u);
        cur += (int)ut::F32(ut::F32((float)(kerning + w)) * scale);
    }
    if (widest > cur) cur = widest;
    return cur ? cur - kerning : 0;
}

static ut::LineState LineScratch;

// ldwFont::GetNextJustifiedLine(src, out, maxChars, maxWidth, bool &doubleBreak, keepNewline, scale)
static const char *__fastcall UniNextLine(void *font, void *, const char *src, char *out, int maxChars, int maxWidth,
                                          bool *doubleBreak, int keep, float scale) {
    unsigned impl = *(unsigned *)((unsigned)font + 4);
    if (!impl || !IMPL_FIELD(impl, 0x0C)) return 0;
    ut::IcuLoader() = &icu::Install;                     // ICU is looked for when a text has an ideograph (UAX #14)
    WidthCtx c = { Ensure(impl), impl, (const unsigned char *)src };
    bool dbl = false;
    unsigned used = ut::NextLine((const unsigned char *)src, (unsigned char *)out, maxChars, maxWidth, &dbl,
                                 (keep & 0xFF) != 0, scale, IMPL_FIELD(impl, 0x08), &CtxWidth, &c, LineScratch);
    *doubleBreak = dbl;
    return src + used;
}

// ---------------------------------------------------------------- DrawStringJustified: one byte per character

static void __fastcall UniCharRect(void *impl, void *, int ch, int *rect) {
    if (ch < 0x100) {
        unsigned b = ch < 0 ? (unsigned)(ch & 0xFF) : (unsigned)ch;
        FontRec *f = Find((unsigned)impl);
        Rect g;
        if (Just.active && Just.impl == (unsigned)impl && b >= 0x80 && b - 0x80 < Just.count && f &&
            MappedGlyph(f, (unsigned)impl, b - 0x80, g)) {
            rect[0] = g.l; rect[1] = g.t; rect[2] = g.r; rect[3] = g.b;
            return;
        }
        if (Just.active && Mode == 2 && f && b < 0x80 && b != 0x0A) {
            ut::Unit u;
            u.start = 0; u.size = 1; u.ncp = 1; u.cps[0] = b;
            static unsigned char one[1];
            one[0] = (unsigned char)b;
            if (GlyphFor(f, (unsigned)impl, u, one, false, g)) {
                rect[0] = g.l; rect[1] = g.t; rect[2] = g.r; rect[3] = g.b;
                return;
            }
        }
    }
    ((CharRectFn)SITE(CHAR_RECT))(impl, ch, rect);
}

static int __fastcall UniDrawJustified(void *self, void *, const char *text, int x, int y, int width, unsigned color,
                                       void *font, int b1, int b2, int extra) {
    JustifiedFn stock = (JustifiedFn)(void *)JustifiedTrampoline;
    if (!text) return stock(self, 0, text, x, y, width, color, font, b1, b2, extra);
    static unsigned char whole[4096];
    {
        void *w0 = *(void **)self;
        unsigned fi = FontOf(w0, font);
        if (const unsigned char *e = fi && IMPL_FIELD(fi, 0x0C) ? Expand(fi, (const unsigned char *)text, whole,
                                                                          sizeof(whole), true) : 0)
            text = (const char *)e;                     // whole names, each in its short form's width
    }
    const unsigned char *raw = (const unsigned char *)text;
    void *window = *(void **)self;
    unsigned impl = FontOf(window, font);
    if (impl && IMPL_FIELD(impl, 0x0C)) {
        // never off the screen (b200screen.inc): the box moved, a text taller than the screen cut
        raw = WrapOnScreen(window, Ensure(impl), impl, raw, &x, &y, &width);
        text = (const char *)raw;
    }
    unsigned n = ut::Length(raw);
    bool ascii = true;
    for (unsigned i = 0; i < n && ascii; ++i) if (raw[i] >= 0x80) ascii = false;
    if ((ascii && Mode != 2) || !impl || !IMPL_FIELD(impl, 0x0C)) return stock(self, 0, text, x, y, width, color, font, b1, b2, extra);
    FontRec *f = Ensure(impl);
    if (!f || f->index < 0) return stock(self, 0, text, x, y, width, color, font, b1, b2, extra);
    unsigned char *copy = (unsigned char *)Alloc(n + 1);
    if (!copy) return stock(self, 0, text, x, y, width, color, font, b1, b2, extra);
    JustState saved = Just;
    Just.active = false;
    Just.impl = impl;
    Just.count = 0;
    Just.raw = raw;
    ut::Units it;
    it.Init(raw, n);
    ut::Unit u;
    unsigned k = 0;
    Rect g;
    while (it.Next(u)) {
        if (u.IsNewline() || (u.size == 1 && raw[u.start] < 0x80)) {
            copy[k++] = raw[u.start];
            if (Mode == 2 && !u.IsNewline()) GlyphFor(f, impl, u, raw, true, g);
            continue;
        }
        if (sh::Group(u.cps[0])) {
            unsigned end = sh::RunEnd(it, u), take = 0;
            // the longest start of the run, ending where a space follows, that is drawn whole and fits the width
            for (unsigned e = end; e > u.start && !take; --e) {
                if (e != end && !(raw[e] == ' ' && raw[e - 1] != ' ')) continue;
                if (RunGlyph(f, raw, u.start, e, true, g) && (width <= 0 || g.r - g.l <= width)) take = e;
            }
            unsigned size = take ? take - u.start : 0, at = 0;
            for (; at < Just.count; ++at) {              // the same run before: its byte again
                if (!Just.run[at] || Just.units[at].size != size) continue;
                unsigned i = 0;
                while (i < size && raw[Just.units[at].start + i] == raw[u.start + i]) ++i;
                if (i == size) break;
            }
            if (take && at < 128) {
                if (at == Just.count) {
                    Just.units[at] = u;
                    Just.units[at].size = size;
                    Just.run[at] = true;
                    ++Just.count;
                }
                copy[k++] = (unsigned char)(0x80 + at);
                it.pos = take;
                continue;
            }
        }
        unsigned slot = 0xFFFFFFFF;
        for (unsigned j = 0; j < Just.count && slot == 0xFFFFFFFF; ++j) {
            if (Just.run[j]) continue;
            const ut::Unit &v = Just.units[j];
            if (v.ncp != u.ncp) continue;
            unsigned i = 0;
            while (i < u.ncp && i < ut::kMaxClusterCps && v.cps[i] == u.cps[i]) ++i;
            if (i == u.ncp || i == ut::kMaxClusterCps) slot = j;
        }
        if (slot == 0xFFFFFFFF && Just.count < 128) { slot = Just.count; Just.run[slot] = false; Just.units[Just.count++] = u; }
        if (slot == 0xFFFFFFFF) slot = 127;          // more than 128 different characters: the last one's glyph
        if (Just.run[slot]) { copy[k++] = '?'; continue; }                        // never a whole run's
        GlyphFor(f, impl, Just.units[slot], raw, true, g);
        copy[k++] = (unsigned char)(0x80 + slot);
    }
    copy[k] = 0;
    if (f->colourCount) {
        // the stock function blits from the tinted copy of its colour: make it now and keep colour emoji untinted
        ((GetImageFn)SITE(GET_IMAGE))((void *)impl, (color >> 24) ? color : *(const unsigned *)SITE(WHITE));
        StampColour(*f);
    }
    Just.active = true;
    int r = stock(self, 0, (const char *)copy, x, y, width, color, font, b1, b2, extra);
    Just = saved;
    Release(copy);
    return r;
}

// ================================================================ names the game put into a box
// The text boxes whose text the game set (ldwTextControlImpl::SetText) and the player has not changed since. Such a
// text is the stored name itself: GetText never cuts it (UniGetText). Any key that changes the text takes the box off
// the list (UniHandleKey); SetText puts it back.
static const unsigned kSetIn = 64;
static const int kNameGetSize = 0x13;   // GetText(buf, 13h): theVillagerScene, CAdoptionScene, CDatingScene
static unsigned SetIn[kSetIn];

static bool IsSetIn(unsigned impl) {
    for (unsigned i = 0; i < kSetIn; ++i) if (SetIn[i] == impl) return true;
    return false;
}

static void MarkSetIn(unsigned impl, bool on) {
    unsigned free = kSetIn;
    for (unsigned i = 0; i < kSetIn; ++i) {
        if (SetIn[i] == impl) { if (!on) SetIn[i] = 0; return; }
        if (!SetIn[i] && free == kSetIn) free = i;
    }
    if (on) SetIn[free < kSetIn ? free : (impl >> 4) % kSetIn] = impl;    // full: replace one (it then may be cut)
}

static unsigned RefusedBox;          // the box whose last typed character was refused (see typing, below)

typedef void (__thiscall *SetTextFn)(void *impl, const char *text);
// ldwTextControlImpl::SetText's first 5 bytes jump here; the stock function runs through the trampoline.
static void __fastcall UniSetText(void *impl, void *, const char *text) {
    MarkSetIn((unsigned)impl, true);
    if (RefusedBox == (unsigned)impl) RefusedBox = 0;    // a new text: nothing typed into it was refused
    NameSetText((unsigned)impl, &text);                  // a name box given a short form opens with the whole name
    ((SetTextFn)(void *)SetTextTrampoline)(impl, text);
}

// A typed name is never wider than the widest name the stock game allows in that box: the box's limit in its font's
// widest plain letter (W). A wide character (a Cuneiform sign is up to five W wide) that would draw the name past
// that is refused, so a name always fits the places the game draws names (tests/test_b200_unicode_dll.py).
static bool FitsWidth(unsigned font, unsigned char *text, int n, int max) {
    if (!font || n <= 0 || max <= 0) return true;
    unsigned impl = *(unsigned *)(font + 4);
    if (!impl || !IMPL_FIELD(impl, 0x0C) || !IMPL_FIELD(impl, 0x10)) return true;
    int kerning = IMPL_FIELD(impl, 0x08), widest = 0;
    for (unsigned b = 0x20; b < 0x7F; ++b) {
        Rect r = StockRect(impl, b);
        if (r.r - r.l > widest) widest = r.r - r.l;
    }
    unsigned char keep = text[n];
    text[n] = 0;
    int width = UniGetWidth((void *)font, 0, (const char *)text, 1.0f);
    text[n] = keep;
    return width <= max * (widest + kerning) - kerning;
}

// A box that is not a name box takes a typed character only when its text then still fits: the W cap above, and the
// box itself. While a box is editable (+24h) the stock Draw cuts its text a byte at a time until it fits (Draw+147h..
// +163h: while GetWidth(text, +58h scale) + x > right; x is left + margin at alignment 0, the centred start at 1, and
// never past the right edge at 2), so a character that would not fit is refused here, whole (Refuse: its marks with
// it), instead of being cut there and leaving its marks behind. A box without its own font is measured in the game
// window's font, as the stock Draw draws it.
static bool FitsBox(unsigned c, unsigned char *text, int n, int max) {
    unsigned font = *(unsigned *)(c + 0x3C);
    if (!font) font = WindowFont();
    if (!FitsWidth(font, text, n, max)) return false;
    int align = *(int *)(c + 0x40);
    if (!font || n <= 0 || !*(unsigned char *)(c + 0x24) || align < 0 || align > 1) return true;
    unsigned char keep = text[n];
    text[n] = 0;
    int width = UniGetWidth((void *)font, 0, (const char *)text, *(float *)(c + 0x58));
    text[n] = keep;
    int left = *(int *)(c + 0x08), right = *(int *)(c + 0x10);
    int x = align == 0 ? left + *(int *)(c + 0x44) : left + (right - left - width) / 2;
    return width + x <= right;
}

// ================================================================ typing
// A box whose last typed character was refused (its byte limit, or a box's width): every code point typed next that
// belongs to the refused character (a combining mark, a joiner and what it joins, a variation selector, an emoji
// modifier, a flag's second letter) is refused too, so it never lands on the box's last character or starts a
// character with nothing before it. RefusedCps is the refused character as typed so far. A paste goes in whole
// characters the same way (b200clip.inc), so typing and a paste leave the same text (tests/test_clip_text_boxes.py).
static unsigned RefusedN, RefusedCps[ut::kMaxClusterCps + 1];

static void Refuse(unsigned box, const unsigned *cps, unsigned n) {     // cps[n - 1] was refused: its character
    unsigned start = 0, last = 0;
    while (start < n) { last = start; start = ut::ClusterEnd(cps, n, start); }
    if (n - last > ut::kMaxClusterCps) last = n - ut::kMaxClusterCps;
    RefusedBox = box;
    RefusedN = n - last;
    for (unsigned i = 0; i < RefusedN; ++i) RefusedCps[i] = cps[last + i];
}

static bool JoinsRefused(unsigned box, unsigned cp) {          // cp continues the refused character: refused too
    if (RefusedBox != box || !RefusedN) return false;
    RefusedCps[RefusedN] = cp;
    if (ut::ClusterEnd(RefusedCps, RefusedN + 1, 0) != RefusedN + 1) return false;
    if (RefusedN < ut::kMaxClusterCps) ++RefusedN;
    ++B200Unicode_Status.refused;
    return true;
}

static bool __fastcall UniHandleKey(void *ctl, void *, int type, int code, int sym) {
    unsigned c = (unsigned)ctl;
    if (type == UNI_KEY_TYPE_CHARACTER && (((unsigned)code & UNI_KEY_MARK) || sym == 8 || (sym >= 0x20 && sym <= 0xFF)))
        MarkSetIn(c, false);                                               // the player changes the text
    bool editing = *(unsigned char *)(c + 0x25) && *(unsigned *)(c + 0x1C) && *(unsigned char *)(*(unsigned *)(c + 0x1C) + 8);
    if (type == UNI_KEY_TYPE_CHARACTER && editing && !*(unsigned char *)(c + 0x2F) &&
        (((unsigned)code & UNI_KEY_MARK) || sym == 8)) {
        char *buf = *(char **)(c + 0x30);
        int max = *(int *)(c + 0x28);
        if (!buf || max <= 0) return true;
        static unsigned cps[1300];
        static unsigned char next[1300];
        unsigned n = ut::Length((const unsigned char *)buf);
        unsigned count = ut::Decode((const unsigned char *)buf, n, cps, 1290);
        if (sym == 8 && !((unsigned)code & UNI_KEY_MARK)) {
            if (!count) return true;
            unsigned start = 0, last = 0;
            while (start < count) { last = start; start = ut::ClusterEnd(cps, count, start); }
            count = last;
        } else {
            unsigned cp = (unsigned)code & 0x1FFFFF;
            if (*(unsigned char *)(c + 0x2D)) return true;              // a number-only box
            if (cp < 0x20 || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return true;
            if (JoinsRefused(c, cp)) return true;                        // a mark of a refused character
            cps[count++] = cp;
        }
        bool name = IsNameBox(c), typed = sym != 8;
        int k = ut::Encode(cps, count, next, (unsigned)max < sizeof(next) ? (unsigned)max : sizeof(next) - 1);
        if (k < 0 && !typed) { ++B200Unicode_Status.refused; return true; }
        if (k < 0) { Refuse(c, cps, count); ++B200Unicode_Status.refused; return true; }
        // a name box scrolls (b200names.inc); another box takes no character that would draw it past its width
        if (typed && !name && !FitsBox(c, next, k, max)) { Refuse(c, cps, count); ++B200Unicode_Status.refused; return true; }
        RefusedBox = 0;
        for (int i = 0; i < k; ++i) buf[i] = (char)next[i];
        buf[k] = 0;
        if (sym != 8) ++B200Unicode_Status.typed;
        void *events = ((EventsGetFn)SITE(EVENTS_GET))();
        ((PostMessageFn)SITE(POST_MESSAGE))(events, 0x0C, *(long *)(c + 4));
        return true;
    }
    if (type == UNI_KEY_TYPE_CHARACTER && editing && code == 0 && sym >= 0x20 && sym < 0x7F && !*(unsigned char *)(c + 0x2D)) {
        // a plain letter (the stock code adds it): refused when it would draw the name wider than the cap
        const char *buf = *(const char **)(c + 0x30);
        int max = *(int *)(c + 0x28);
        static unsigned char with[1300];
        unsigned n = buf ? ut::Length((const unsigned char *)buf) : 0, letter = (unsigned)sym;
        if (JoinsRefused(c, letter)) return true;                        // it joins a refused character (after a ZWJ)
        if (buf && (int)n >= max) Refuse(c, &letter, 1);                 // the stock code refuses it: the box is full
        if (buf && n + 1 < sizeof(with) && (int)n < max) {
            for (unsigned i = 0; i < n; ++i) with[i] = (unsigned char)buf[i];
            with[n] = (unsigned char)sym;
            if (!IsNameBox(c) && !FitsBox(c, with, (int)n + 1, max)) {
                Refuse(c, &letter, 1);
                ++B200Unicode_Status.refused;
                return true;
            }
            RefusedBox = 0;
        }
    }
    return ((HandleKeyFn)SITE(TEXT_HANDLE_KEY))(ctl, type, code, sym);
}

// ldwTextControl::GetText(buffer, size): the text cut to size - 1 bytes at a character, the rest zeros.
// A text the game set (SetText) and the player has not changed that does not fit is never cut: GetText gives an empty
// text. The stock game shows a family member's name (char[25], up to 24 bytes) in the family member screen's box
// and on Done / another member copies GetText(buf, 13h) - 18 bytes - over the name: viewing a member with a longer
// name would shorten it. Every such caller (theVillagerScene's Done and UpdateSelection, CAdoptionScene /
// CDatingScene's accept) skips an empty text and keeps the stored name (tests/test_name_boxes.py).
static void __fastcall UniGetText(void *ctl, void *, char *dst, int size) {
    unsigned impl = *(unsigned *)((unsigned)ctl + 0x10);
    const char *src = impl ? *(const char **)(impl + 0x30) : 0;
    if (!dst || size <= 0) return;
    for (int i = 0; i < size; ++i) dst[i] = 0;
    if (!src) return;
    static unsigned cps[1300];
    static unsigned char cut[1300];
    unsigned n = ut::Length((const unsigned char *)src);
    // a name box: the short form of a longer name, the whole name in the Names file (b200names.inc)
    if (NameGetText(impl, (const unsigned char *)src, n, dst, size)) return;
    // only the family member name boxes' GetText(buf, 13h): their callers skip an empty text. (The Family Tree note's
    // GetText(record + 86h, 50h) writes straight into the record: there an empty text would erase the note.)
    if (size == kNameGetSize && n > (unsigned)size - 1 && IsSetIn(impl)) { ++B200Unicode_Status.keptNames; return; }
    unsigned room = (unsigned)size - 1 < sizeof(cut) ? (unsigned)size - 1 : sizeof(cut);
    unsigned k = ut::Fit((const unsigned char *)src, n, room, cut, cps, 1290);     // cut also holds failed tries
    for (unsigned i = 0; i < k; ++i) dst[i] = (char)cut[i];
    if (k < n) ++B200Unicode_Status.fittedCuts;
}

// The game's SDL2.dll (2.0.3) makes its text from each WM_KEYDOWN with ToUnicode, one UTF-16 unit at a time and
// each unit as if it were a whole character: a character beyond U+FFFF (an emoji, Cuneiform) typed through
// SendInput(KEYEVENTF_UNICODE) - as input methods and the touch keyboard send it - arrives as two SDL_TEXTINPUT
// events, ED A0..AF xx (the high surrogate) then ED B0..BF xx (the low one): not UTF-8, so the text rule would type
// each as three odd letters. JoinSurrogates rewrites a text into UTF-8: a high half followed by a low half (in the same
// text, or the high one at the end of the previous text) becomes the one character; a half without its partner is
// left out. Returns the new length; `pending` keeps a high half for the next text. The two events are what the real
// SDL2.dll gives for SendInput (tests/sdl_surrogate_probe.c, tests/test_b200_unicode_dll.py).
static unsigned PendingHigh;

static unsigned SurrogateAt(const unsigned char *t, unsigned n, unsigned i) {
    if (i + 2 < n && t[i] == 0xED && t[i + 1] >= 0xA0 && t[i + 1] <= 0xBF && (t[i + 2] & 0xC0) == 0x80)
        return 0xD000u | ((t[i + 1] & 0x3Fu) << 6) | (t[i + 2] & 0x3Fu);
    return 0;
}

static unsigned JoinSurrogates(const unsigned char *t, unsigned n, unsigned char *out, unsigned &pending,
                               bool &changed) {
    unsigned o = 0;
    changed = false;
    for (unsigned i = 0; i < n;) {
        unsigned s = SurrogateAt(t, n, i);
        if (!s) {
            if (pending) { pending = 0; changed = true; }                 // a high half without its low one
            out[o++] = t[i++];
            continue;
        }
        changed = true;
        i += 3;
        if (s < 0xDC00) { pending = s; continue; }                         // high: wait for the low one
        if (!pending) continue;                                            // a low half without its high one
        unsigned cp = 0x10000 + ((pending - 0xD800) << 10) + (s - 0xDC00);
        pending = 0;
        out[o++] = (unsigned char)(0xF0 | (cp >> 18));
        out[o++] = (unsigned char)(0x80 | ((cp >> 12) & 0x3F));
        out[o++] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        out[o++] = (unsigned char)(0x80 | (cp & 0x3F));
    }
    return o;
}

static int __cdecl UniPollEvent(void *event) {
    int r = RealPoll(event);
    if (!r || !event || *(unsigned *)event != UNI_SDL_TEXTINPUT) return r;
    const unsigned char *raw = (const unsigned char *)event + UNI_TEXT_FIELD;
    unsigned rn = 0;
    while (rn < 32 && raw[rn]) ++rn;
    unsigned char text[48];                  // a 3-byte half becomes at most 4 bytes: 32 bytes in, 43 out
    bool joined = false;
    unsigned n = JoinSurrogates(raw, rn, text, PendingHigh, joined);
    if (!joined && n == 1 && text[0] < 0x80) return r;                  // one ASCII key: the stock path
    unsigned cps[32];
    unsigned count = ut::Decode(text, n, cps, 32);
    void *events = ((EventsGetFn)SITE(EVENTS_GET))();
    for (unsigned i = 0; i < count; ++i) {
        if (cps[i] < 0x80) ((EventsHandleKeyFn)SITE(EVENTS_HANDLE_KEY))(events, UNI_KEY_TYPE_CHARACTER, 0, (int)cps[i]);
        else ((EventsHandleKeyFn)SITE(EVENTS_HANDLE_KEY))(events, UNI_KEY_TYPE_CHARACTER, (int)(cps[i] | UNI_KEY_MARK), 0);
    }
    *(unsigned *)event = UNI_SDL_HIDDEN_EVENT;                          // the stock code would drop it anyway
    return r;
}

#ifdef B200UNICODE_CLIP
#include "b200clip.inc"       // Copy and Paste in Text Boxes: built as vf2clip_b200.dll (build_b200unicode.bat clip)
#endif

// ================================================================ plan and install
static const unsigned kMaxWrites = 13;
struct HookWrite { unsigned va, len; bool data; unsigned char bytes[12], original[12]; };
struct Plan { HookWrite writes[kMaxWrites]; unsigned count; bool ok; };

static void PlanJump(Plan &p, unsigned va, const void *to, unsigned len) {
    if (!p.ok || p.count >= kMaxWrites || len < 5 || len > 12) { p.ok = false; return; }
    HookWrite &w = p.writes[p.count++];
    w.va = va; w.len = len; w.data = false;
    w.bytes[0] = 0xE9;
    *(int *)(w.bytes + 1) = (int)((unsigned)to - (va + 5));
    for (unsigned i = 5; i < len; ++i) w.bytes[i] = 0x90;
}

static void PlanSlot(Plan &p, unsigned va, const void *to) {
    if (!p.ok || p.count >= kMaxWrites) { p.ok = false; return; }
    HookWrite &w = p.writes[p.count++];
    w.va = va; w.len = 4; w.data = true;
    *(unsigned *)w.bytes = (unsigned)to;
}

#ifndef B200UNICODE_CLIP
#include "b200names.inc"      // names up to 1,200 bytes: SetCanEdit and the box's Draw (its own pins)
#endif

static int BuildPlan(unsigned mode, Plan &plan) {
    plan.count = 0;
    plan.ok = true;
#ifdef B200UNICODE_CLIP
    if (mode != 3) return 0;
    if (!Resolve()) return -1;
    PlanSlot(plan, PollSlot, (const void *)&ClipPollEvent);              // the clipboard keys: nothing else
#else
    if (mode != 1 && mode != 2) return 0;
    if (!Resolve()) return -1;
    // the trampoline: DrawStringJustified's first 9 bytes, then a jump back after them
    for (unsigned i = 0; i < UNI_JUSTIFIED_STEAL; ++i) JustifiedTrampoline[i] = ((const unsigned char *)SITE(DRAW_JUSTIFIED))[i];
    JustifiedTrampoline[UNI_JUSTIFIED_STEAL] = 0xE9;
    *(int *)(JustifiedTrampoline + UNI_JUSTIFIED_STEAL + 1) =
        (int)((SITE(DRAW_JUSTIFIED) + UNI_JUSTIFIED_STEAL) - ((unsigned)JustifiedTrampoline + UNI_JUSTIFIED_STEAL + 5));
    PlanJump(plan, SITE(DRAW_STRING), (const void *)&UniDrawString, 5);
    PlanJump(plan, SITE(DRAW_CHARS), (const void *)&UniDrawChars, 5);
    PlanJump(plan, SITE(GET_WIDTH), (const void *)&UniGetWidth, 5);
    PlanJump(plan, SITE(NEXT_LINE), (const void *)&UniNextLine, 5);
    PlanJump(plan, SITE(GET_TEXT), (const void *)&UniGetText, 5);
    PlanJump(plan, SITE(DRAW_JUSTIFIED), (const void *)&UniDrawJustified, UNI_JUSTIFIED_STEAL);
    for (unsigned i = 0; i < UNI_SET_TEXT_STEAL; ++i) SetTextTrampoline[i] = ((const unsigned char *)SITE(SET_TEXT))[i];
    SetTextTrampoline[UNI_SET_TEXT_STEAL] = 0xE9;
    *(int *)(SetTextTrampoline + UNI_SET_TEXT_STEAL + 1) =
        (int)((SITE(SET_TEXT) + UNI_SET_TEXT_STEAL) - ((unsigned)SetTextTrampoline + UNI_SET_TEXT_STEAL + 5));
    PlanJump(plan, SITE(SET_TEXT), (const void *)&UniSetText, UNI_SET_TEXT_STEAL);
    PlanSlot(plan, FontVtable + 4 * UNI_FONT_VSLOT_CHAR_RECT, (const void *)&UniCharRect);
    PlanSlot(plan, TextVtable + 4 * UNI_TEXT_VSLOT_HANDLE_KEY, (const void *)&UniHandleKey);
    PlanSlot(plan, PollSlot, (const void *)&UniPollEvent);
    if (plan.ok) PlanNames(plan);          // the long names: their own group, never a reason to install nothing
#endif
    return plan.ok ? 1 : -1;
}

static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned len, bool data) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, len, data ? PAGE_READWRITE : PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < len; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, len, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, len);
    return restored != FALSE;
}

static bool Apply(Plan &plan) {
    DWORD old = 0;
    if (!VirtualProtect(JustifiedTrampoline, sizeof(JustifiedTrampoline), PAGE_EXECUTE_READWRITE, &old)) return false;
    if (!VirtualProtect(SetTextTrampoline, sizeof(SetTextTrampoline), PAGE_EXECUTE_READWRITE, &old)) return false;
    // The long names' two trampolines are code as well: without this the first call through them is an
    // access violation on a no-execute data page (DEP), which no emulation of the DLL shows.
#ifndef B200UNICODE_CLIP
    if (!VirtualProtect(SetCanEditTrampoline, sizeof(SetCanEditTrampoline), PAGE_EXECUTE_READWRITE, &old)) return false;
    if (!VirtualProtect(BoxDrawTrampoline, sizeof(BoxDrawTrampoline), PAGE_EXECUTE_READWRITE, &old)) return false;
#endif
    RealPoll = *(PollEventFn *)PollSlot;
    if (!RealPoll) return false;
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < w.len; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        if (!WriteCode(w.va, w.bytes, w.len, w.data)) {
            Log("a write failed; restoring the earlier writes");
            for (unsigned j = 0; j < i; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original, plan.writes[j].len, plan.writes[j].data);
            WriteCode(w.va, w.original, w.len, w.data);
            B200Unicode_Status.writeMask = 0;
            return false;
        }
        B200Unicode_Status.writeMask |= 1u << i;
    }
    return true;
}

// [Patches] Mode=1 (Render Unicode with In-Game Fonts) or 2 (Use Unicode Font); [Font] Face=<a Windows font
// name>, File=<a .ttf/.otf in "Unicode Text\" beside the DLL, added for this game only>.
// The two settings are exclusive and each installs its own ini: vf2unicodefont.ini (Mode=2) with Use Unicode Font,
// vf2unicode.ini (Mode=1) with Render Unicode with In-Game Fonts.
// The font chosen with the patcher's Unicode Font tool (src/vf2_unicode_font.py) is "Unicode Font\Unicode Font.ini"
// [UnicodeFont] Face=, File=<a .ttf/.otf/.ttc copied into "Unicode Font\">; it wins over [Font] when it names a face.
static unsigned ReadSettings() {
    wchar_t path[MAX_PATH];
    unsigned mode = 0;
#ifdef B200UNICODE_CLIP
    // Copy and Paste in Text Boxes: its own ini, [Patches] Mode=3
    (void)mode;
    return InFolder(L"vf2clip.ini", path) && GetPrivateProfileIntW(L"Patches", L"Mode", 0, path) == 3 ? 3u : 0u;
#else
    if (InFolder(L"vf2unicodefont.ini", path) && GetPrivateProfileIntW(L"Patches", L"Mode", 0, path) == 2) mode = 2;
    else if (InFolder(L"vf2unicode.ini", path)) mode = GetPrivateProfileIntW(L"Patches", L"Mode", 0, path) == 1 ? 1u : 0u;
    OverrideFace[0] = 0;
    if (mode == 2) {
        wchar_t choice[MAX_PATH];
        if (InFolder(L"Unicode Font\\Unicode Font.ini", choice)
                && GetPrivateProfileStringW(L"UnicodeFont", L"Face", L"", OverrideFace, LF_FACESIZE, choice)
                && OverrideFace[0]) {
            wchar_t file[MAX_PATH], rel[MAX_PATH] = L"Unicode Font\\", full[MAX_PATH];
            if (GetPrivateProfileStringW(L"UnicodeFont", L"File", L"", file, MAX_PATH, choice) && file[0]) {
                bool plain = true;
                for (unsigned i = 0; file[i]; ++i) if (file[i] == L'\\' || file[i] == L'/' || file[i] == L':') plain = false;
                if (plain && lstrlenW(rel) + lstrlenW(file) < MAX_PATH - 1) {
                    lstrcatW(rel, file);
                    if (InFolder(rel, full)) AddFontResourceExW(full, FR_PRIVATE, 0);
                }
            }
            return mode;
        }
        GetPrivateProfileStringW(L"Font", L"Face", L"Segoe UI", OverrideFace, LF_FACESIZE, path);
        wchar_t file[MAX_PATH], rel[MAX_PATH] = L"Unicode Text\\", full[MAX_PATH];
        if (GetPrivateProfileStringW(L"Font", L"File", L"", file, MAX_PATH, path) && file[0]) {
            bool plain = true;
            for (unsigned i = 0; file[i]; ++i) if (file[i] == L'\\' || file[i] == L'/' || file[i] == L':') plain = false;
            if (plain && lstrlenW(rel) + lstrlenW(file) < MAX_PATH - 1) {
                lstrcatW(rel, file);
                if (InFolder(rel, full)) AddFontResourceExW(full, FR_PRIVATE, 0);
            }
        }
    }
    return mode;
#endif
}

#ifndef B200UNICODE_CLIP
// The word lists each setting ships in its own folder beside the DLL, read only when a Thai, Lao, Khmer or Burmese
// line is wrapped on a Windows without icu.dll (b200words.h).
static void InstallWordLists() {
    wchar_t lists[MAX_PATH];
    if (InFolder(Mode == 2 ? L"Unicode Font Text\\Word Lists\\" : L"Unicode Text\\Word Lists\\", lists))
        words::Install(lists);
}

// The bundled fonts (kBundledFonts) each setting ships in its own "Fonts\" folder beside the DLL, added for this
// process only (FR_PRIVATE: never installed in Windows), so the end of the fallback chain is there on every PC.
static void InstallBundledFonts() {
    const wchar_t *dir = Mode == 2 ? L"Unicode Font Text\\Fonts\\" : L"Unicode Text\\Fonts\\";
    for (unsigned i = 0; i < sizeof(kBundledFonts) / sizeof(kBundledFonts[0]); ++i) {
        wchar_t rel[MAX_PATH], full[MAX_PATH];
        unsigned n = 0;
        for (unsigned k = 0; dir[k]; ++k) rel[n++] = dir[k];
        for (unsigned k = 0; kBundledFonts[i][k] && n + 1 < MAX_PATH; ++k) rel[n++] = kBundledFonts[i][k];
        rel[n] = 0;
        if (InFolder(rel, full) && !AddFontResourceExW(full, FR_PRIVATE, 0)) Log("a bundled font was not loaded");
    }
}
#endif

extern "C" __declspec(dllexport) void __cdecl B200Unicode_Startup() {
    static bool started = false;
    if (started) return;
    started = true;
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return;
    Folder[cut] = 0;
    Log("vf2unicode_b200 started");
    Mode = ReadSettings();
    B200Unicode_Status.mode = Mode;
#ifdef B200UNICODE_CLIP
    if (Mode != 3) { Log("Copy and Paste in Text Boxes is off: the game is stock"); return; }
#else
    if (Mode != 1 && Mode != 2) { Log("Unicode text is off: the game is stock"); return; }
    InstallWordLists();
    InstallBundledFonts();
#endif
    if (!LoadSdl()) { Log("SDL2.dll's functions were not found: installing nothing"); return; }
    static Plan plan;
    int built = BuildPlan(Mode, plan);
    if (built < 0) { Log("the executable could not be proved: installing nothing"); return; }
    B200Unicode_Status.resolved = 1;
    if (Apply(plan)) {
        B200Unicode_Status.installed = 1;
#ifndef B200UNICODE_CLIP
        B200Unicode_Status.names = NamesOn ? 1u : 0u;
#endif
        Log(Mode == 3 ? "Copy and Paste in Text Boxes installed" :
            Mode == 2 ? "Use Unicode Font installed" : "Render Unicode with In-Game Fonts installed");
    }
}

#ifndef B200UNICODE_CLIP
// The Translations <-> Unicode contract (docs/UNICODE_SPEC row 8): nonzero only once Startup has installed every
// hook of Render Unicode with In-Game Fonts or Use Unicode Font, so the text the game is handed is drawn as UTF-8.
// The Translations DLL (b200tr.c unicode_text_active) and Copy and Paste (b200clip.inc UnicodeOn) ask it. Exported
// undecorated (stdcall, no arguments).
extern "C" int __stdcall B200Unicode_UnicodeTextActive(void) {
    return B200Unicode_Status.installed && (Mode == 1 || Mode == 2) ? 1 : 0;
}
#pragma comment(linker, "/EXPORT:B200Unicode_UnicodeTextActive=_B200Unicode_UnicodeTextActive@0")
#endif

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    if (reason == DLL_PROCESS_DETACH && !reserved) StopDllWatch();      // unloaded (FreeLibrary), not process exit
    return TRUE;
}

#ifdef B200UNICODE_TEST
extern "C" __declspec(dllexport) unsigned __cdecl B200Unicode_TestScanAddress() { return (unsigned)&ScanPattern; }
extern "C" __declspec(dllexport) unsigned __cdecl B200Unicode_TestNextDwordAddress() { return (unsigned)&NextDword; }
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestSetModule(unsigned module) { ThisModule = (HMODULE)module; }
// out: [status, count, then per write: va, len, data, bytes 0..3, bytes 4..7]
extern "C" __declspec(dllexport) int __cdecl B200Unicode_TestPlan(int mode, unsigned *out) {
    static Plan plan;
    Mode = (unsigned)mode;
    int built = BuildPlan((unsigned)mode, plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 5 + 0] = plan.writes[i].va;
        out[2 + i * 5 + 1] = plan.writes[i].len;
        out[2 + i * 5 + 2] = plan.writes[i].data ? 1u : 0u;
        out[2 + i * 5 + 3] = *(unsigned *)plan.writes[i].bytes;
        out[2 + i * 5 + 4] = *(unsigned *)(plan.writes[i].bytes + 4);
    }
    return built;
}
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestSites(unsigned *out) {
    for (unsigned i = 0; i < UNI_SITE_COUNT; ++i) out[i] = Sites[i];
    out[UNI_SITE_COUNT] = FontVtable;
    out[UNI_SITE_COUNT + 1] = TextVtable;
    out[UNI_SITE_COUNT + 2] = PollSlot;
}
// the settings as Startup reads them, from `folder` (with its trailing backslash): the mode
extern "C" __declspec(dllexport) unsigned __cdecl B200Unicode_TestReadSettings(const wchar_t *folder) {
    unsigned n = 0;
    while (folder[n] && n + 1 < MAX_PATH) { Folder[n] = folder[n]; ++n; }
    Folder[n] = 0;
    Mode = ReadSettings();
    return Mode;
}
#ifndef B200UNICODE_CLIP
// the word lists as Startup installs them, for the mode and folder TestReadSettings set
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestWordLists() { InstallWordLists(); }
// the bundled fonts as Startup loads them, for the mode and folder TestReadSettings set
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestBundledFonts() { InstallBundledFonts(); }
#endif
#ifndef B200UNICODE_CLIP
// colour emoji: [LoadColour, ColourCell]'s addresses (the emulator carries them out with this machine's real
// Direct2D, or answers that it failed to start)
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestColour(unsigned *out) {
    out[0] = (unsigned)&LoadColour;
    out[1] = (unsigned)&ColourCell;
}
// rundll32 vf2unicode_b200_test.dll,B200Unicode_RunColour <out>|<face>|<em>|<baseline>|<height>|<letters>: each
// letter (its code points in hex joined by "+", letters separated by "/") drawn by ColourCell; writes for each
// "w height" and, when w > 0, its straight RGBA rows. One process pays Direct2D's start-up once.
#pragma comment(linker, "/EXPORT:B200Unicode_RunColourW=_B200Unicode_RunColourW@16")
extern "C" void CALLBACK B200Unicode_RunColourW(HWND, HINSTANCE, LPWSTR line, int) {
    wchar_t *field[6];
    int k = 0;
    while (*line == L' ' || *line == L'"') ++line;
    for (int e = lstrlenW(line); e > 0 && (line[e - 1] == L'"' || line[e - 1] == L' '); --e) line[e - 1] = 0;
    field[k++] = line;
    for (wchar_t *p = line; *p && k < 6; ++p) if (*p == L'|') { *p = 0; field[k++] = p + 1; }
    if (k < 6) return;
    struct Num { static int Of(const wchar_t *p) { int v = 0; while (*p >= L'0' && *p <= L'9') v = v * 10 + (*p++ - L'0'); return v; } };
    HANDLE h = CreateFileW(field[0], GENERIC_WRITE, 0, 0, CREATE_ALWAYS, 0, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    int em = Num::Of(field[2]), baseline = Num::Of(field[3]), height = Num::Of(field[4]);
    static unsigned char rgba[4 * 512 * 64];
    for (wchar_t *p = field[5]; *p;) {
        wchar_t text[40];
        int units = 0;
        while (*p && *p != L'/' && units < 36) {
            unsigned v = 0;
            while ((*p >= L'0' && *p <= L'9') || (*p >= L'A' && *p <= L'F'))
                { v = v * 16 + (unsigned)(*p <= L'9' ? *p - L'0' : *p - L'A' + 10); ++p; }
            if (v >= 0x10000) { text[units++] = (wchar_t)(0xD800 + ((v - 0x10000) >> 10)); text[units++] = (wchar_t)(0xDC00 + ((v - 0x10000) & 0x3FF)); }
            else text[units++] = (wchar_t)v;
            if (*p == L'+') ++p; else break;
        }
        text[units] = 0;
        while (*p && *p != L'/') ++p;
        if (*p == L'/') ++p;
        int w = ColourCell(field[1], em, baseline, height, text, units, rgba, sizeof(rgba));
        DWORD wrote;
        int head[2] = { w, height };
        WriteFile(h, head, sizeof head, &wrote, 0);
        if (w > 0) WriteFile(h, rgba, (DWORD)(w * height * 4), &wrote, 0);
    }
    CloseHandle(h);
}
#endif
// SDL2.dll / SDL2_image.dll' functions, as Startup finds them
extern "C" __declspec(dllexport) int __cdecl B200Unicode_TestLoadSdl() { return LoadSdl() ? 1 : 0; }
// the real SDL_PollEvent the hook calls (Apply sets it from the import slot)
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestSetPoll(unsigned fn) { RealPoll = (PollEventFn)fn; }
// the hooks' own addresses, so a test can call them under the emulator
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestHooks(unsigned *out) {
    out[0] = (unsigned)&UniDrawString; out[1] = (unsigned)&UniDrawChars; out[2] = (unsigned)&UniGetWidth;
    out[3] = (unsigned)&UniNextLine; out[4] = (unsigned)&UniGetText; out[5] = (unsigned)&UniDrawJustified;
    out[6] = (unsigned)&UniCharRect; out[7] = (unsigned)&UniHandleKey; out[8] = (unsigned)&UniPollEvent;
    out[9] = (unsigned)&UniSetText;
#ifdef B200UNICODE_CLIP
    out[10] = (unsigned)&ClipPollEvent;
    out[11] = out[12] = 0;
#else
    out[10] = 0;
    out[11] = (unsigned)&UniSetCanEdit; out[12] = (unsigned)&UniBoxDraw;
#endif
}
#ifndef B200UNICODE_CLIP
// the long names as the plan proved them: [on, SET_CAN_EDIT, BOX_DRAW, GAME_STATE_INSTANCE, then each name box's
// return address]
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestNames(unsigned *out) {
    out[0] = NamesOn ? 1u : 0u;
    for (unsigned i = 0; i < UNI_NSITE_COUNT; ++i) out[1 + i] = NSites[i];
    for (unsigned i = 0; i < UNI_NAME_BOX_COUNT; ++i) out[1 + UNI_NSITE_COUNT + i] = NameReturns[i];
}
// the Names table: forget it (a game started again reads the files anew)
extern "C" __declspec(dllexport) void __cdecl B200Unicode_TestForgetNames() {
    for (unsigned i = 0; i < NameCount; ++i) Release(Names[i].whole);
    NameCount = 0;
    PendingNames = false;
    LastFlush = 0;
    for (unsigned s = 0; s < 6; ++s) SlotLoaded[s] = false;
    for (unsigned i = 0; i < kNameBoxes; ++i) Boxes[i].impl = 0;
}
// the long names' rule: the short form for the whole name w in a field of room bytes (nothing recorded)
extern "C" __declspec(dllexport) unsigned __cdecl B200Unicode_TestShortFor(const unsigned char *w, unsigned room,
                                                                          unsigned char *out) {
    EnsureNames();
    unsigned k = ShortFor(w, ut::Length(w), room, out);
    out[k] = 0;
    return k;
}
// the text drawn for `text` in the font object `font` (0 when unchanged); justified as DrawStringJustified
extern "C" __declspec(dllexport) const unsigned char *__cdecl B200Unicode_TestExpand(unsigned font,
                                                                                     const unsigned char *text,
                                                                                     int justified) {
    static unsigned char out[4096];
    return Expand(*(unsigned *)(font + 4), text, out, sizeof(out), justified != 0);
}
#endif
#endif
