// A test DLL (any bitness) of b200unicode_text.h alone: the rules the Unicode Text DLL uses in the game, called by
// tests/test_b200_unicode_text.py next to src/vf2_game_text.py. Never shipped.
//   cl /nologo /O2 /LD /EHsc b200unicode_texttest.cpp /Fe:vf2unicode_texttest.dll
#include <windows.h>
#include "b200unicode_text.h"
#include "b200icu.h"
#include "b200words.h"
#include "b200shape.h"

#define EXPORT extern "C" __declspec(dllexport)

// The shaped runs of a text (b200shape.h RunEnd at every character): ends[k] = the byte end of the run starting at
// unit k, or 0. Returns the unit count.
EXPORT unsigned UtRuns(const unsigned char *s, unsigned n, unsigned *ends, unsigned cap) {
    ut::Units it;
    it.Init(s, n);
    ut::Unit u;
    unsigned k = 0;
    while (k < cap && it.Next(u)) ends[k++] = sh::RunEnd(it, u);
    return k;
}


// starts, sizes, counts: one per unit; cps: kMaxClusterCps per unit. Returns the unit count.
EXPORT unsigned UtUnits(const unsigned char *s, unsigned n, unsigned *starts, unsigned *sizes, unsigned *counts,
                        unsigned *cps, unsigned cap) {
    ut::Units it;
    it.Init(s, n);
    ut::Unit u;
    unsigned k = 0;
    while (k < cap && it.Next(u)) {
        starts[k] = u.start; sizes[k] = u.size; counts[k] = u.ncp;
        for (unsigned i = 0; i < ut::kMaxClusterCps; ++i) cps[k * ut::kMaxClusterCps + i] = i < u.ncp ? u.cps[i] : 0;
        ++k;
    }
    return k;
}

EXPORT int UtEncode(const unsigned *cps, unsigned count, unsigned char *out, unsigned cap) {
    return ut::Encode(cps, count, out, cap);
}

EXPORT unsigned UtDecode(const unsigned char *s, unsigned n, unsigned *cps, unsigned cap) {
    return ut::Decode(s, n, cps, cap);
}

EXPORT unsigned UtComposed(const unsigned *cps, unsigned count) {
    ut::Unit u;
    u.start = 0; u.size = 0; u.ncp = count;
    for (unsigned i = 0; i < count && i < ut::kMaxClusterCps; ++i) u.cps[i] = cps[i];
    return ut::Composed(u);
}

// The test font: a character's width is (7 x the sum of its code points + 3 x their count) mod 13, a space 4.
static int TestWidth(void *, const ut::Unit &u) {
    if (u.IsSpace()) return 4;
    unsigned sum = 0;
    for (unsigned i = 0; i < u.ncp && i < ut::kMaxClusterCps; ++i) sum += u.cps[i];
    return (int)((7u * sum + 3u * u.ncp) % 13u);
}

EXPORT int UtGetWidth(const unsigned char *text, float scale, int kerning) {
    return ut::GetWidth(text, scale, kerning, &TestWidth, 0);
}

static ut::LineState State;

// 1: line breaking asks Windows' ICU (when this Windows has icu.dll; returns whether it does), 0: the built-in table
EXPORT int UtIcu(int on) {
    if (!on) { ut::Icu() = 0; ut::IcuLoader() = 0; return 0; }
    icu::Install();
    if (icu::Open && icu::First && icu::Next && icu::Close && icu::Property) ut::Icu() = &icu::kApi;   // on again
    ut::IcuLoader() = &icu::Install;
    return ut::Icu() != 0 ? 1 : 0;
}

// the word lists' folder (with its trailing backslash; empty: no lists), as the DLL's Startup sets it
EXPORT void UtWords(const wchar_t *folder) { words::Install(folder); }
// whether list i was read (looked for), and how many words it has
EXPORT unsigned UtWordsRead(int i) { return words::Lists[i].looked ? 1u + words::Lists[i].count : 0u; }

EXPORT unsigned UtNextLine(const unsigned char *src, unsigned char *out, int maxBytes, int maxWidth, int keep,
                           float scale, int kerning, int *doubleBreak) {
    bool dbl = false;
    unsigned used = ut::NextLine(src, out, maxBytes, maxWidth, &dbl, keep != 0, scale, kerning, &TestWidth, 0, State);
    *doubleBreak = dbl ? 1 : 0;
    return used;
}

// The places a line may break in a text (ut::ComputeBreaks): flags[k], k = 0..units, between unit k - 1 and k. Returns the
// unit count.
EXPORT unsigned UtBreaks(const unsigned char *s, unsigned n, unsigned char *flags, unsigned cap) {
    ut::ComputeBreaks(s, n, State);
    ut::Units it;
    it.Init(s, n);
    ut::Unit u;
    unsigned k = 0;
    while (k < ut::kMaxLineUnits && it.Next(u)) ++k;
    for (unsigned i = 0; i <= k && i < cap; ++i) flags[i] = State.brk[i];
    return k;
}

// ut::ComputeBreaks without the remembered breaks (the work it did for every call before): st.brk[0..cap) after it.
EXPORT void UtBreaksFresh(const unsigned char *s, unsigned n, unsigned char *flags, unsigned cap) {
    static ut::LineState fresh;
    for (unsigned k = 0; k <= ut::kMaxLineUnits; ++k) fresh.brk[k] = 0;
    bool ascii = true;
    for (unsigned i = 0; i < n && ascii; ++i) if (s[i] >= 0x80) ascii = false;
    if (!ascii) {
        if (void (*load)() = ut::IcuLoader()) load();
        ut::ComputeBreaksOnce(s, n, fresh);
    }
    for (unsigned i = 0; i < cap && i <= ut::kMaxLineUnits; ++i) flags[i] = fresh.brk[i];
}

// ut::ComputeBreaks as the game calls it (remembered breaks): st.brk[0..cap) after it.
EXPORT void UtBreaksAll(const unsigned char *s, unsigned n, unsigned char *flags, unsigned cap) {
    ut::ComputeBreaks(s, n, State);
    for (unsigned i = 0; i < cap && i <= ut::kMaxLineUnits; ++i) flags[i] = State.brk[i];
}

// ICU's breaks of a UTF-16 text with a new iterator each time (as icu::Boundaries did before it kept one), and with
// icu::Boundaries itself. Returns 1 or 2 when both agree on whether ICU could be used, -1 when not, 0 without icu.dll.
EXPORT int UtIcuBoundaries(const wchar_t *text, int length, unsigned char *fresh, unsigned char *kept) {
    icu::Install();
    if (!(icu::Open && icu::First && icu::Next && icu::Close && icu::Property)) return 0;
    int status = 0;
    void *it = icu::Open(2, "", text, length, &status);
    bool ok = it != 0 && status <= 0;
    if (ok) for (int b = icu::First(it); b >= 0 && b <= length; b = icu::Next(it)) fresh[b] = 1;
    if (it) icu::Close(it);
    bool ok2 = icu::Boundaries(text, length, kept);
    return ok == ok2 ? (ok ? 1 : 2) : -1;
}

// whether icu.dll gave ubrk_setText (one iterator is kept and given each text)
EXPORT int UtIcuKeeps() { icu::Install(); return icu::SetText != 0 ? 1 : 0; }

EXPORT unsigned UtFit(const unsigned char *s, unsigned n, unsigned maxBytes, unsigned char *out) {
    static unsigned cps[4096];
    return ut::Fit(s, n, maxBytes, out, cps, 4096);
}
