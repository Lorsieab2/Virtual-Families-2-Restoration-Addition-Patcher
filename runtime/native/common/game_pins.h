// game_pins.h -- the runs of the live executable a companion DLL finds, reads and retargets.
//
// A companion holds no game address: its generated sites header has runs of the executable (mask 1: any byte, for a
// relocated address or a call's displacement), each of which must be in the live executable exactly once. Included once
// by a DLL's one source file, after <windows.h>; everything is static. Used by vf2story_b200.dll, vf2outfits_b200.dll
// and vf2kids_b200.dll.
#pragma once

namespace pins {

struct GamePin { const char *name; unsigned len; const unsigned char *bytes; const unsigned char *mask; };

struct ImageRange { unsigned base, size; };
enum { MAX_RANGES = 24 };
static ImageRange gCode[MAX_RANGES], gData[MAX_RANGES];      // the executable sections, and the others
static unsigned gCodeCount, gDataCount;

static inline void ReadSections() {
    gCodeCount = gDataCount = 0;
    const unsigned char *exe = (const unsigned char *)GetModuleHandleW(0);
    if (!exe) return;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(exe + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        ImageRange r = { (unsigned)exe + s[i].VirtualAddress, s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData };
        if (s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) { if (gCodeCount < MAX_RANGES) gCode[gCodeCount++] = r; }
        else if ((s[i].Characteristics & IMAGE_SCN_MEM_READ) && gDataCount < MAX_RANGES) gData[gDataCount++] = r;
    }
}

static inline bool In(const ImageRange *ranges, unsigned count, unsigned va, unsigned size) {
    for (unsigned i = 0; i < count; ++i)
        if (va >= ranges[i].base && va - ranges[i].base <= ranges[i].size && size <= ranges[i].size - (va - ranges[i].base))
            return true;
    return false;
}

// The one place of these bytes (mask 1: any byte) in the ranges; 0 when there is none or more than one.
static inline unsigned FindOnce(const ImageRange *ranges, unsigned count, const unsigned char *bytes, const unsigned char *mask,
                         unsigned len) {
    unsigned hits = 0, at = 0, key = 0;
    while (mask && key < len && mask[key]) ++key;
    if (key == len) return 0;
    for (unsigned r = 0; r < count; ++r) {
        if (ranges[r].size < len) continue;
        const unsigned char *base = (const unsigned char *)ranges[r].base;
        for (unsigned pos = 0; pos <= ranges[r].size - len; ++pos) {
            if (base[pos + key] != bytes[key]) continue;
            unsigned i = 0;
            while (i < len && ((mask && mask[i]) || base[pos + i] == bytes[i])) ++i;
            if (i != len) continue;
            if (++hits > 1) return 0;
            at = (unsigned)base + pos;
        }
    }
    return at;
}

// The places of `count` pins into `at`, each found exactly once; false as soon as one is not.
static inline bool Find(const GamePin *list, unsigned count, unsigned *at) {
    ReadSections();
    for (unsigned i = 0; i < count; ++i) {
        at[i] = FindOnce(gCode, gCodeCount, list[i].bytes, list[i].mask, list[i].len);
        if (!at[i]) return false;
    }
    return true;
}

static inline unsigned Dword(unsigned at) { return *(const unsigned *)at; }
static inline unsigned Target(unsigned at) {                    // where a call or jmp rel32 goes; 0: not in the game's code
    unsigned to = at + 5 + Dword(at + 1);
    return In(gCode, gCodeCount, to, 1) ? to : 0;
}
static inline unsigned CallNow(unsigned at) { return at + 5 + Dword(at + 1); }     // the same, another companion's handler too
static inline bool Retarget(unsigned at, unsigned to) {
    DWORD old = 0;
    if (!VirtualProtect((void *)(at + 1), 4, PAGE_EXECUTE_READWRITE, &old)) return false;
    *(volatile unsigned *)(at + 1) = to - (at + 5);
    DWORD ignored = 0;
    VirtualProtect((void *)(at + 1), 4, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)at, 5);
    return true;
}
// Several calls at once, all or none: a write that fails puts the earlier ones back.
struct NewCall { unsigned at, to; };
static inline bool RetargetAll(const NewCall *calls, unsigned count) {
    unsigned was[8];
    if (count > 8) return false;
    for (unsigned i = 0; i < count; ++i) was[i] = CallNow(calls[i].at);
    for (unsigned i = 0; i < count; ++i) {
        if (Retarget(calls[i].at, calls[i].to)) continue;
        while (i--) Retarget(calls[i].at, was[i]);
        return false;
    }
    return true;
}

}   // namespace pins
