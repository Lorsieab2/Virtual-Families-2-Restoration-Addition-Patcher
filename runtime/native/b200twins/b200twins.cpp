// vf2twins_b200.dll -- Fraternal Twins/Triplets, a companion DLL for the B200 executable. One feature, one DLL. The
// rule is shared/fraternal_twins.h's, the same as the Virtual Families 1 patcher's. vf2outfits_b200.dll starts it
// (StartFixCompanion); the patcher ships it only while its setting and Fix Vanilla Game Bugs are on.
//
// The B200 executable is relocated and each matrix variant links to different addresses, so this DLL holds no game
// address: CVillager::Impregnate's three spawns and its twin roll are each found once in the live image by their own
// bytes, with the operands that move left open (`??`). Any of them not found exactly once, or not in the one routine's
// order: nothing is done and every twin is the game's own copy.
#pragma warning(disable : 4505)             // install_sites.h has more than this DLL needs
#include <windows.h>
#include <string.h>

#include "../shared/fraternal_twins.h"
#include "../shared/install_sites.h"

static int gStatus;                          // 0 not started, 2 another executable, 3 installed

// The first baby: push [edi+6A60h]; mov ecx, the manager; call (at +Bh); mov esi, eax; the other two places = -1.
static const char kFirst[] =
    "FF B7 60 6A 00 00 B9 ?? ?? ?? ?? E8 ?? ?? ?? ?? 8B F0 C7 83 B4 5A 02 00 FF FF FF FF";
// The second: push eax; call (at +1); its place = eax; cmp eax, -1; je.
static const char kSecond[] = "50 E8 ?? ?? ?? ?? 89 83 B4 5A 02 00 83 F8 FF 0F 84";
// The third: push ebx; mov ecx, the manager; call (at +6); mov edx, [ebp+14h]; its place = eax.
static const char kThird[] = "53 B9 ?? ?? ?? ?? E8 ?? ?? ?? ?? 8B 55 14 89 82 B8 5A 02 00";
// The twin roll: push 64h; babies carried = 1; call GetRandom (at +Ch).
static const char kRoll[] = "6A 64 C7 87 1C 6B 00 00 01 00 00 00 E8 ?? ?? ?? ?? 8D 4E 07";
// The copy the second and the third call reach, SpawnSpecificPeep(CVillager &), as far as its villager's place: the
// size of a villager and where the manager keeps the first.
static const char kCopy[] =
    "55 8B EC 56 57 8B F9 E8 ?? ?? ?? ?? 8B F0 85 F6 78 ?? FF 75 08 69 C6 0C CC 01 00 8D 8F 70 CC 01 00 03 C8 E8";
enum { FIRST_CALL = 0xB, SECOND_CALL = 1, THIRD_CALL = 6, ROLL_CALL = 0xC, ROUTINE_BYTES = 0x400 };

static int Hex(char c) { return c <= '9' ? c - '0' : c - 'A' + 10; }
static bool Matches(const unsigned char *at, const char *pattern) {
    for (; *pattern; pattern += pattern[2] ? 3 : 2, ++at)
        if (pattern[0] != '?' && *at != (unsigned char)(Hex(pattern[0]) << 4 | Hex(pattern[1]))) return false;
    return true;
}

struct Code { const unsigned char *base; unsigned size; };
static Code gCode[8];
static unsigned gCodes;

static void FindCode() {
    const unsigned char *image = (const unsigned char *)GetModuleHandleW(0);
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)(image + ((const IMAGE_DOS_HEADER *)image)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    gCodes = 0;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections && gCodes < 8; ++i)
        if (s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) {
            gCode[gCodes].base = image + s[i].VirtualAddress;
            gCode[gCodes++].size = s[i].Misc.VirtualSize;
        }
}

// Where the pattern (`chars`: its text, the 0 too) is in the executable's code: 0 unless exactly once.
static unsigned Find(const char *pattern, unsigned chars) {
    const unsigned length = chars / 3;
    unsigned at = 0;
    for (unsigned r = 0; r < gCodes; ++r)
        for (unsigned pos = 0; pos + length <= gCode[r].size; ++pos) {
            if (!Matches(gCode[r].base + pos, pattern)) continue;
            if (at) return 0;
            at = (unsigned)(gCode[r].base + pos);
        }
    return at;
}

static bool InCode(unsigned at, unsigned length) {
    for (unsigned r = 0; r < gCodes; ++r) {
        const unsigned base = (unsigned)gCode[r].base;
        if (at >= base && at - base < gCode[r].size && length <= gCode[r].size - (at - base)) return true;
    }
    return false;
}

static unsigned CallTarget(unsigned call) { return call + 5 + *(const unsigned *)(call + 1); }

static bool Install() {
    FindCode();
    const unsigned first = Find(kFirst, sizeof kFirst), second = Find(kSecond, sizeof kSecond),
                   third = Find(kThird, sizeof kThird), roll = Find(kRoll, sizeof kRoll);
    if (!first || !second || !third || !roll) return false;
    if (!(roll < first && first < second && second < third && third - roll < ROUTINE_BYTES)) return false;
    const unsigned calls[3] = { first + FIRST_CALL, second + SECOND_CALL, third + THIRD_CALL };
    const unsigned spawn = CallTarget(calls[0]), copy = CallTarget(calls[1]), random = CallTarget(roll + ROLL_CALL);
    if (copy != CallTarget(calls[2]) || !InCode(spawn, 1) || !InCode(random, 1)) return false;
    if (!InCode(copy, sizeof kCopy / 3) || !Matches((const unsigned char *)copy, kCopy)) return false;
    const FtGame game = { 0x1CC70, 0x1CC0C, 0x6A64, 0x6B1C, (FtRandomFn)random, (FtSpawnFn)spawn, (FtCopyFn)copy };
    Ft = game;
    static vvfp_site_write sites[3];
    static unsigned char stock[3][5];
    const void *const to[3] = { (const void *)&FtFirstBaby, (const void *)&FtNextBaby, (const void *)&FtNextBaby };
    for (int i = 0; i < 3; ++i) {
        memcpy(stock[i], (const void *)calls[i], 5);
        vvfp_site_branch(&sites[i], calls[i], 5, stock[i], 0xE8, to[i]);
    }
    return vvfp_install_sites(sites, 3) != 0;      // all three or none
}

extern "C" __declspec(dllexport) int __cdecl B200Twins_Status() { return gStatus; }

extern "C" __declspec(dllexport) int __cdecl B200Twins_Startup() {
    if (!gStatus) gStatus = Install() ? 3 : 2;
    return gStatus == 3;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
