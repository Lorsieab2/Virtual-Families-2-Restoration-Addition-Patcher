// The Unicode text DLL's own source, and with B200UNICODE_CLIP the Copy and Paste DLL's, without the game
// (tests/test_b200_unicode_native.py): the game's side is a few objects in memory. The real clipboard is never opened:
// the clipboard calls below are the harness's own. `b200_unicode_harness <what> <arguments>`.
#define B200UNICODE_TEST
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#ifdef B200UNICODE_CLIP
static HGLOBAL TestBlock;
static int __stdcall TestActive() { return 1; }
static HMODULE TestModule(const wchar_t *) { return (HMODULE)1; }
static FARPROC TestProc(HMODULE, const char *) { return (FARPROC)&TestActive; }
#define OpenClipboard(owner) (TRUE)
#define CloseClipboard() ((void)0)
#define GetClipboardData(format) (TestBlock)
#define EmptyClipboard() ((void)0)
#define SetClipboardData(format, block) ((HANDLE)0)
#define GetModuleHandleW TestModule
#define GetProcAddress TestProc
#endif
#include "../../runtime/native/b200unicode/b200unicode.cpp"
#undef GetModuleHandleW
#undef GetProcAddress
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// "61 62 .." -> bytes, their count
static unsigned Bytes(const char *hex, unsigned char *out, unsigned cap) {
    unsigned n = 0;
    for (; hex[0] && hex[1] && n < cap; hex += 2) {
        char two[3] = { hex[0], hex[1], 0 };
        out[n++] = (unsigned char)strtoul(two, 0, 16);
    }
    return n;
}
static void Print(const unsigned char *s, unsigned n) {
    for (unsigned i = 0; i < n; ++i) printf("%02x", s[i]);
    printf("\n");
}

#ifdef B200UNICODE_CLIP
// A name box that types as the Unicode text DLL's HandleKey does: a character goes in while the whole text fits.
static unsigned char TestBox[0x40], TestText[8192];
static void *__cdecl TestEvents() { return TestBox; }
static void __fastcall TestPost(void *, void *, int, long) {}
static void __fastcall TestKey(void *, void *, int, int code, int sym) {
    static unsigned cps[1400];
    static unsigned char out[1400];
    unsigned n = ut::Decode(TestText, ut::Length(TestText), cps, 1300);
    cps[n++] = code & UNI_KEY_MARK ? (unsigned)code & 0x1FFFFF : (unsigned)sym;
    int k = ut::Encode(cps, n, out, sizeof(out) - 1);
    if (k < 0 || k > *(int *)(TestBox + 0x28)) return;
    for (int i = 0; i < k; ++i) TestText[i] = out[i];
    TestText[k] = 0;
}

int main(int argc, char **argv) {               // <box limit> <clipboard as UTF-16LE hex, from a file>
    if (argc < 3) return 2;
    static char hex[80000];
    static unsigned char raw[40000];
    FILE *f = 0;
    if (fopen_s(&f, argv[2], "rb") || !f) return 2;
    hex[fread(hex, 1, sizeof(hex) - 1, f)] = 0;
    fclose(f);
    unsigned n = Bytes(hex, raw, sizeof(raw));
    TestBlock = GlobalAlloc(GMEM_MOVEABLE, n);
    void *to = GlobalLock(TestBlock);
    memcpy(to, raw, n);
    GlobalUnlock(TestBlock);
    SITE(EVENTS_GET) = (unsigned)&TestEvents;
    SITE(EVENTS_HANDLE_KEY) = (unsigned)&TestKey;
    SITE(POST_MESSAGE) = (unsigned)&TestPost;
    *(int *)(TestBox + 0x28) = atoi(argv[1]);
    *(unsigned char **)(TestBox + 0x30) = TestText;
    ClipPaste((unsigned)TestBox);
    Print(TestText, ut::Length(TestText));
    return 0;
}
#else
static unsigned char TestImpl[0x500], TestFont[0x10], TestWindow[0x80];
static int TestTable[5 * 256];
static void *TestSelf[1] = { TestWindow };
static const unsigned char *TestRaw;

// The game's DrawStringJustified: what each byte of its text would be drawn as.
static int __fastcall TestStock(void *, void *, const char *text, int, int, int, unsigned, void *, int, int, int) {
    for (const unsigned char *s = (const unsigned char *)text; *s; ++s) {
        if (*s < 0x80) { printf("char %02x\n", *s); continue; }
        unsigned b = *s - 0x80;
        if (b >= Just.count) { printf("bad %u\n", b); continue; }
        printf(Just.run[b] ? "run " : "char ");
        Print(TestRaw + Just.units[b].start, Just.units[b].size);
    }
    return 0;
}

int main(int argc, char **argv) {
    static unsigned char text[8192], out[64];
    if (argc > 2 && !strcmp(argv[1], "justified")) {                 // <text as UTF-8 hex>
        unsigned n = Bytes(argv[2], text, sizeof(text) - 1);
        TestRaw = text;
        *(unsigned *)(TestFont + 4) = (unsigned)TestImpl;
        *(void **)(TestWindow + 0x5C) = TestFont;
        *(unsigned *)(TestImpl + 0x0C) = (unsigned)TestImpl;
        *(unsigned *)(TestImpl + 0x10) = (unsigned)TestTable;
        FontRec &f = Fonts[FontCount++];                             // a font whose glyphs are all made already
        f.impl = (unsigned)TestImpl;
        f.lineHeight = 19;
        f.slots = (GlyphSlot *)Alloc(sizeof(GlyphSlot) * kSlots);
        f.runs = (RunSlot *)Alloc(sizeof(RunSlot) * kRunSlots);
        ut::Units it;
        it.Init(text, n);
        ut::Unit u;
        while (it.Next(u)) {
            GlyphSlot *g = FindSlot(f, u.cps, u.ncp, true);
            g->w = 9;
            if (!sh::Group(u.cps[0])) continue;
            unsigned end = sh::RunEnd(it, u), h = HashKey(0, 0);
            if (!end) continue;
            for (unsigned i = u.start; i < end; ++i) { h ^= text[i]; h *= 16777619u; }
            RunSlot *r = 0;
            for (unsigned k = 0; !r; ++k) if (!f.runs[(h + k) & (kRunSlots - 1)].bytes) r = &f.runs[(h + k) & (kRunSlots - 1)];
            r->bytes = text + u.start;
            r->len = end - u.start;
            r->hash = h;
            r->w = 9;
            r->fits = true;
        }
        JustifiedTrampoline[0] = 0xE9;
        *(int *)(JustifiedTrampoline + 1) = (int)&TestStock - (int)(JustifiedTrampoline + 5);
        DWORD old = 0;
        VirtualProtect(JustifiedTrampoline, sizeof(JustifiedTrampoline), PAGE_EXECUTE_READWRITE, &old);
        Mode = 1;
        UniDrawJustified(TestSelf, 0, (const char *)text, 0, 0, 0, 0xFFFFFFFF, TestFont, 0, 0, 0);
        return 0;
    }
    if (argc > 6 && !strcmp(argv[1], "shaped")) {                    // <font> <chosen face or -> <em> <fonts folder> <hex>
        FontRec f;
        memset(&f, 0, sizeof(f));
        while (strcmp(UNI_FONTS[f.index].name, argv[2])) ++f.index;
        const UniFont &font = UNI_FONTS[f.index];
        for (const wchar_t *file : kBundledFonts) {
            wchar_t path[MAX_PATH];
            swprintf_s(path, L"%hs\\%ls", argv[5], file);
            AddFontResourceExW(path, FR_PRIVATE, 0);
        }
        if (strcmp(argv[3], "-")) {
            Mode = 2;
            swprintf_s(OverrideFace, L"%hs", argv[3]);
        }
        f.px = atoi(argv[4]);
        f.lineHeight = font.lineHeight;
        f.sheetW = 512;
        f.base = font.top + FaceMeasure(L"Segoe UI", font.px, font.weight, 0, true);
        static unsigned cps[256];
        static wchar_t wide[512];
        unsigned count = ut::Decode(text, Bytes(argv[6], text, sizeof(text) - 1), cps, 256);
        int units = 0;
        for (unsigned i = 0; i < count; ++i) {
            unsigned c = cps[i];
            if (c >= 0x10000) { wide[units++] = (wchar_t)(0xD7C0 + (c >> 10)); c = 0xDC00 + (c & 0x3FF); }
            wide[units++] = (wchar_t)c;
        }
        const wchar_t *face = FaceForRun(cps, count);
        unsigned char *cell = 0;
        int w = face ? RenderRun(face, f, wide, units, &cell) : -1;
        printf("%ls|%d|", face ? face : L"", w);
        if (w > 0) Print(cell, (unsigned)(w * f.lineHeight));
        return 0;
    }
    if (argc > 3 && !strcmp(argv[1], "store")) {                     // <names held already> <name's bytes as hex>
        static const char other[] = "Another Quite Long Family Name";
        for (int i = 0; i < atoi(argv[2]); ++i) {
            char shortForm[24];
            sprintf_s(shortForm, "Someone %d...", i);
            if (!AddEntry(2, 18, (const unsigned char *)shortForm, (unsigned)strlen(shortForm),
                          (const unsigned char *)other, sizeof(other) - 1, false)) return 3;
        }
        unsigned n = Bytes(argv[3], text, sizeof(text) - 1);
        unsigned k = StoreName(text, n, 18, 1, true, out);
        printf("%u of %u %.*s\n", k, NameCount, (int)k, (const char *)out);
        return 0;
    }
    return 2;
}
#endif
