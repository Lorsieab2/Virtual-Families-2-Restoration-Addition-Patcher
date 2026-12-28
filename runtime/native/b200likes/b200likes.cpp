// vf2likes_b200.dll -- Custom Stuff: Your Own Likes and Dislikes, a companion DLL for the B200 executable. One feature,
// one DLL. The rule, the player's list, who has which word and the hooks are shared/custom_likes.h's;
// vf2outfits_b200.dll starts it (StartFixCompanion); the patcher ships it only while its setting and Fix Vanilla Game
// Bugs are on. With an empty list, people who have a word already still show it.
//
// The B200 executable is relocated and each matrix variant links to different addresses, so this DLL holds no game
// address: each routine is found once in the live image by its own bytes, with the operands that move left open (`??`
// below). Any of them not found exactly once: nothing is done. The words that stand in for a cosmetic one are asked for
// by no code of the game or of this patcher: tests/test_custom_likes.py.
#pragma warning(disable : 4505)
#define LOOKS_WORDS 4                            // likes and dislikes a new person can have: 2 + 2
#include "../b200looks/looks_common.h"
#include "../shared/install_sites.h"

#define CL_LIKES 0x1BC34u
#define CL_DISLIKES 0x1BC40u
#define CL_GAME_WORDS 120                        // the rolls are of 121: the last gives no word
#define CL_CARRIERS { 8, 11, 16, 17, 18, 19, 20, 46, 50, 53, 61, 62 }
#include "../shared/custom_likes.h"

static HINSTANCE gSelf;
static int gStatus;                              // 0 not started, 1 no game found, 2 another executable, 3 installed

// CLikeList / CDislikeList::GetListAsString, up to the string they read.
static const char kLikesText[] =
    "55 8B EC 83 EC 10 53 56 57 8B F1 C6 05 ?? ?? ?? ?? 00 68 AF 07 00 00";
static const char kDislikesText[] =
    "55 8B EC 83 EC 10 53 56 57 8B F1 C6 05 ?? ?? ?? ?? 00 68 B0 07 00 00";
// CLikeList's pick of one new like, whole; its roll (push bound) at +4.
static const char kLikesPick[] =
    "56 57 8B F9 6A ?? E8 ?? ?? ?? ?? 83 C4 04 8B F0 8B CF 56 E8 ?? ?? ?? ?? 84 C0 75 E8 56 8B CF E8 ?? ?? ?? ?? "
    "83 C9 FF 84 C0 5F 0F 45 CE 8B C1 5E C3";
// CDislikeList's pick, whole; its roll at +31h.
static const char kDislikesPick[] =
    "55 8B EC 51 53 56 8B C1 57 89 45 FC E8 ?? ?? ?? ?? 33 F6 8D 7E 02 6A 64 E8 ?? ?? ?? ?? 83 C4 04 83 F8 19 7D 01 46 "
    "83 EF 01 75 EB 33 DB 85 F6 7E 34 6A ?? E8 ?? ?? ?? ?? 8B 4D FC 83 C4 04 8B F8 57 E8 ?? ?? ?? ?? 84 C0 75 E7 "
    "8B 4D 08 57 E8 ?? ?? ?? ?? 84 C0 75 DA 8B 4D FC 57 E8 ?? ?? ?? ?? 43 3B DE 7C CC 5F 5E 5B 8B E5 5D C2 04 00";
// CVillager::Init's calls of the two: push esi (the likes); lea ecx, [edi + 1BC40h]; call (at +Ch).
static const char kInitCall[] = "E8 ?? ?? ?? ?? 56 8D 8F 40 BC 01 00 E8 ?? ?? ?? ?? 8D 87";
// CVillager::InitTwin's copy of the first one's likes, 88h into it.
static const char kTwinCopy[] = "F3 0F 7E 87 34 BC 01 00 8D 8B 54 6A 00 00 66 0F D6 83 34 BC 01 00";
enum { LIKES_BOUND = 0x4, DISLIKES_BOUND = 0x31, INIT_CALL = 0xC, TWIN_COPY = 0x88 };

static int Hex(char c) { return c <= '9' ? c - '0' : c - 'A' + 10; }

static bool Matches(const unsigned char *at, const char *pattern) {
    for (; *pattern; pattern += pattern[2] ? 3 : 2, ++at)
        if (pattern[0] != '?' && *at != (unsigned char)(Hex(pattern[0]) << 4 | Hex(pattern[1]))) return false;
    return true;
}

// Where the pattern (`chars`: its text, the 0 too) is in the executable's code: 0 unless exactly once.
static unsigned Find(const char *pattern, unsigned chars) {
    const unsigned length = chars / 3;
    unsigned at = 0;
    for (unsigned r = 0; r < gCodeCount; ++r) {
        if (gCodeSize[r] < length) continue;
        const unsigned char *base = (const unsigned char *)gCodeBase[r];
        for (unsigned pos = 0; pos + length <= gCodeSize[r]; ++pos) {
            if (!Matches(base + pos, pattern)) continue;
            if (at) return 0;
            at = (unsigned)(base + pos);
        }
    }
    return at;
}

// The one call of `routine` in the executable's code: 0 unless exactly one.
static unsigned FindCall(unsigned routine) {
    unsigned at = 0;
    for (unsigned r = 0; r < gCodeCount; ++r)
        for (unsigned pos = 0; pos + 5 <= gCodeSize[r]; ++pos) {
            const unsigned char *p = (const unsigned char *)gCodeBase[r] + pos;
            if (*p != 0xE8 || *(const unsigned *)(p + 1) != routine - ((unsigned)p + 5)) continue;
            if (at) return 0;
            at = (unsigned)p;
        }
    return at;
}

static bool FindSites(ClSites &s) {
    static const unsigned char kEntry[6] = { 0x55, 0x8B, 0xEC, 0x83, 0xEC, 0x10 };
    s.likesText = Find(kLikesText, sizeof kLikesText);
    s.dislikesText = Find(kDislikesText, sizeof kDislikesText);
    s.entry = sizeof kEntry;
    memcpy(s.stock, kEntry, sizeof kEntry);
    unsigned likes = Find(kLikesPick, sizeof kLikesPick), init = Find(kInitCall, sizeof kInitCall);
    s.pickRoutine = Find(kDislikesPick, sizeof kDislikesPick);
    unsigned twin = Find(kTwinCopy, sizeof kTwinCopy);
    if (!s.likesText || !s.dislikesText || !likes || !init || !s.pickRoutine || !twin) return false;
    s.twinRoutine = twin - TWIN_COPY;
    static const unsigned char kStart[3] = { 0x55, 0x8B, 0xEC };
    if (memcmp((const void *)s.twinRoutine, kStart, sizeof kStart)) return false;
    s.twinCall = FindCall(s.twinRoutine);
    if (!s.twinCall) return false;
    s.bounds[0] = likes + LIKES_BOUND;
    s.bounds[1] = s.pickRoutine + DISLIKES_BOUND;
    s.pickCall = init + INIT_CALL;
    return *(const unsigned *)(s.pickCall + 1) == s.pickRoutine - (s.pickCall + 5);
}

extern "C" __declspec(dllexport) int __cdecl B200Likes_Status() { return gStatus; }

extern "C" __declspec(dllexport) int __cdecl B200Likes_Startup() {
    if (gStatus) return gStatus == 3;
    gStatus = 1;
    ClSites sites;
    ClReadList(gSelf);
    if (!LooksResolve()) return 0;
    gStatus = 2;
    if (!FindSites(sites) || !ClInstall(sites)) return 0;
    gStatus = 3;
    if (!InstallRenameHooks()) OutputDebugStringA("vf2likes: a new name is followed by the look alone\n");
    StartTick();
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        gSelf = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}
