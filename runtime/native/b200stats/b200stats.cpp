// vf2stats_b200.dll -- "Family Statistics", the companion DLL for the B200 Virtual Families 2 executable. One
// feature, one DLL: the counting, the same-family rules and the files (family_stats.h, word for word the Virtual
// Families 1 patcher's). It holds NO game address and installs no hook of its own, so no executable byte changes:
// the Family History DLL (vf2history_b200.dll), which the executable already loads and which already reads the
// family from the game, loads this file when vf2stats.ini says [Patches] FamilyStatistics=1, chains theGameState's
// Save vtable slot, and after each successful save of slot 1..5 hands over the living family (FsLive) and the slot
// folder. See docs/FAMILY_STATISTICS.md.

#include "family_stats.h"

struct StatsStatus {
    unsigned magic;        // 'B2ST'
    unsigned version;
    unsigned saves;        // saves handed over this session
    unsigned last;         // the last FS_* result
};
extern "C" __declspec(dllexport) volatile StatsStatus B200Stats_Status = { 0x54533242u, 1u, 0, 0 };

extern "C" __declspec(dllexport) int __cdecl B200Stats_AfterSave(const char *root, const FsLive *live) {
    if (!root || !root[0] || !live || live->game != 2 || live->saveSlot < 1 || live->saveSlot > 5) return FS_FAILED;
    int r = FsAfterSave(root, *live);
    ++B200Stats_Status.saves;
    B200Stats_Status.last = (unsigned)r;
    return r;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
