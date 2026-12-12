// Popup lag, the text side: included after runtime/native/b200unicode/b200unicode.cpp (the code before the fix, read
// from git, or today's; B200UNICODE_TEST) by tests/test_b200_popup_lag_bench.py, in one translation unit, so the
// DLL's own functions run natively. Prints one line per measurement: its name, microseconds per call, and a checksum
// of every result (the test asks that the two builds give the same checksums).
//
//   wrap <text>   a popup's text wrapped line by line three times per frame, as WrapOnScreen (BreakInsideWords,
//                 WrappedHeight) and the game's own drawing do (GetNextJustifiedLine), frame after frame;
//   icu           icu::Boundaries over texts that are all different (nothing to look up: one ICU call each);
//   translation   TranslationChosen() while no Translations DLL is loaded (every stock English draw asks it).
#include <stdio.h>

namespace bench {

static double Micros() {
    LARGE_INTEGER c, f;
    QueryPerformanceCounter(&c);
    QueryPerformanceFrequency(&f);
    return (double)c.QuadPart * 1e6 / (double)f.QuadPart;
}

static unsigned Fnv(unsigned h, const void *p, unsigned n) {
    const unsigned char *b = (const unsigned char *)p;
    for (unsigned i = 0; i < n; ++i) { h ^= b[i]; h *= 16777619u; }
    return h;
}

// tests/test_b200_unicode_text.py's test font
static int Width(void *, const ut::Unit &u) {
    if (u.IsSpace()) return 4;
    unsigned sum = 0;
    for (unsigned i = 0; i < u.ncp && i < ut::kMaxClusterCps; ++i) sum += u.cps[i];
    return (int)((7u * sum + 3u * u.ncp) % 13u);
}

static unsigned Text(const unsigned *cps, unsigned count, unsigned repeat, unsigned char *out, unsigned cap) {
    unsigned n = 0;
    for (unsigned r = 0; r < repeat; ++r)
        for (unsigned i = 0; i < count && n + 5 < cap; ++i) n += ut::PutUtf8(cps[i], out + n);
    out[n] = 0;
    return n;
}

static ut::LineState State;

static unsigned Frame(const unsigned char *text, int width, unsigned h, unsigned *calls) {
    static unsigned char out[4096];
    unsigned n = ut::Length(text);
    for (int pass = 0; pass < 3; ++pass) {
        unsigned at = 0;
        while (at < n) {
            bool dbl = false;
            unsigned used = ut::NextLine(text + at, out, 0x3FF, width, &dbl, false, 1.0f, 1, &Width, 0, State);
            ++*calls;
            h = Fnv(h, out, ut::Length(out));
            h = Fnv(h, &used, 4);
            h = Fnv(h, &dbl, 1);
            if (!used) break;
            at += used;
        }
    }
    return h;
}

static void Wrap(const char *name, const unsigned char *text, int width, int frames) {
    unsigned calls = 0, h = 2166136261u;
    h = Frame(text, width, h, &calls);                                   // the popup's first frame
    calls = 0;
    double t0 = Micros();
    for (int f = 0; f < frames; ++f) h = Frame(text, width, h, &calls);
    double t = Micros() - t0;
    printf("wrap_%s %.3f %.3f %08x\n", name, t / frames, t / calls, h);
}

}  // namespace bench

int main() {
    using namespace bench;
    ut::IcuLoader() = &icu::Install;
    icu::Install();
    bool haveIcu = ut::Icu() != 0;
    printf("icu_present %d\n", haveIcu ? 1 : 0);
    static unsigned char cjk[4096], cjkLong[4096], thai[4096], latin[4096], english[4096];
    static const unsigned kCjk[] = { 0x65E5, 0x672C, 0x8A9E, 0x306E, 0x6587, 0x7AE0, 0x3067, 0x3059, 0x3002, 0x300C,
                                     0x5BB6, 0x65CF, 0x300D, 0x3001, 0x304D, 0x3083, 0x3063, 0x3068, 0x30FC, 0x0020 };
    static const unsigned kThai[] = { 0x0E2A, 0x0E27, 0x0E31, 0x0E2A, 0x0E14, 0x0E35, 0x0E04, 0x0E23, 0x0E31, 0x0E1A,
                                      0x0E02, 0x0E2D, 0x0E1A, 0x0E04, 0x0E38, 0x0E13, 0x0E21, 0x0E32, 0x0E01, 0x0020 };
    static const unsigned kLatin[] = { 'Z', 'o', 0xEB, ' ', 'M', 0xFC, 'l', 'l', 'e', 'r', ' ', 'a', ' ', 0xE9, 't',
                                       0xE9, ' ', 'n', 'a', 0xEF, 'v', 'e', ' ' };
    static const unsigned kEnglish[] = { 'T', 'h', 'e', ' ', 'S', 'm', 'i', 't', 'h', ' ', 'f', 'a', 'm', 'i', 'l',
                                         'y', ' ', 'i', 's', ' ', 'h', 'a', 'p', 'p', 'y', '.', ' ' };
    Text(kCjk, 20, 24, cjk, sizeof(cjk));
    Text(kCjk, 20, 60, cjkLong, sizeof(cjkLong));                       // a long event: about 25 lines
    Text(kThai, 20, 16, thai, sizeof(thai));
    Text(kLatin, 23, 20, latin, sizeof(latin));
    Text(kEnglish, 27, 20, english, sizeof(english));
    Wrap("cjk", cjk, 300, 200);
    Wrap("cjk_long", cjkLong, 300, 100);
    Wrap("thai", thai, 300, 200);
    Wrap("latin_accents", latin, 300, 200);
    Wrap("english_ascii", english, 300, 200);

    if (haveIcu) {
        static wchar_t text[512];
        static unsigned char out[513];
        unsigned h = 2166136261u;
        const int count = 4000;
        double t0 = Micros();
        for (int k = 0; k < count; ++k) {
            int len = 64 + k % 64;
            for (int i = 0; i < len; ++i) text[i] = (wchar_t)(i % 7 == 6 ? 0x20 : (i % 3 ? 0x0E01 + (i + k) % 40 : 0x65E5 + (i * k) % 50));
            for (int i = 0; i <= len; ++i) out[i] = 0;
            bool ok = icu::Boundaries(text, len, out);
            h = Fnv(h, out, (unsigned)len + 1);
            h = Fnv(h, &ok, 1);
        }
        double t = Micros() - t0;
        printf("icu_boundaries %.3f %.3f %08x\n", t / count, t / count, h);
    }

    {
        const int count = 200000;
        unsigned chosen = 0;
        TranslationChosen();
        double t0 = Micros();
        for (int k = 0; k < count; ++k) chosen += TranslationChosen() ? 1u : 0u;
        double t = Micros() - t0;
        printf("translation_chosen %.4f %.4f %08x\n", t / count, t / count, chosen);
    }
    return 0;
}
