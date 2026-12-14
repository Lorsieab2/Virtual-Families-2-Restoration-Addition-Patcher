// vf2origlook_b200.dll -- "Original Looks", a companion DLL for the B200 Virtual Families 2 executable. One feature,
// one DLL (the Virtual Villagers patcher's "VVFP Original Look.dll").
//
// It keeps each family member's original look -- sex, head and body, the first time it saw them -- for "Reset to
// original" in Change Appearance (Details Screen Upgrades) and on the Story / Cheat Upgrades page. It writes nothing to the game except when Reset to original is chosen
// (then the head and body numbers, and the current generation's own Family Tree entries of that person). The skin
// tone is not part of the original (Skin Tones keeps its own birth tone). To follow a rename on the Details screen it
// retargets theVillagerScene's two calls of CFamilyTree::ChangeName to a handler that calls on (looks_common.h).
//
// THE GAME'S OWN CHANGES ARE KEPT (the Virtual Villagers rule, owner 2026-10-28: "Keep game changes"): a look change
// it sees that no patcher writer announced is the game's own (an outfit, the game's own clothing) and is folded into
// the original. Every patcher writer (Change sex, Gender presentation, Reset to original) calls
// B200OrigLook_PatcherChange(slot) BEFORE it writes, so its change is not folded. When a save is loaded the look it
// last saw is the save's look (nothing is folded across sessions: an entry seen again starts from what it sees).
//
// Started by vf2outfits_b200.dll (Fix Vanilla Game Bugs) when this file is beside it, so Change Appearance's Reset to
// original needs no Cheat Upgrades (the owner, 2026-12-13, #28); also loaded by the Story / Cheat Upgrades DLL
// (vf2story_b200.dll) while vf2origlook.ini says [Patches] OriginalLooks=1. B200OrigLook_Startup installs once. The
// file and the people: looks_common.h.

#include "../b200looks/looks_common.h"

static Store gStore = { "Original Looks", "VFP ORIGINAL LOOKS 1", 3 };
static bool gAnnounced[LOOKS_HOUSEHOLD_SLOTS];
static bool gInstalled;

static bool MakeOriginal(const Live &w, int *v) {
    v[0] = w.sex;
    v[1] = w.head;
    v[2] = w.body;
    return true;
}

// One look at the family: entries follow the people, newcomers get their original, the game's own changes are folded.
static void Observe() {
    if (gInstalled) CarryRename(gStore);
    if (!gInstalled || !Bind(gStore)) return;
    Live live[LOOKS_HOUSEHOLD_SLOTS];
    ReadLive(live);
    Follow(gStore, live, MakeOriginal);
    for (unsigned i = 0; i < gStore.count; ++i) {
        Entry &e = gStore.e[i];
        if (e.slot < 0) continue;
        const Live &w = live[e.slot];
        int now[3] = { w.sex, w.head, w.body };
        if (!e.seen) {
            for (int k = 0; k < 3; ++k) e.last[k] = now[k];
            e.seen = true;
            continue;
        }
        bool changed = false;
        for (int k = 0; k < 3; ++k) changed = changed || now[k] != e.last[k];
        if (!changed) continue;
        if (!gAnnounced[e.slot]) {
            for (int k = 0; k < 3; ++k)
                if (now[k] != e.last[k] && e.v[k] != now[k]) { e.v[k] = now[k]; gStore.dirty = true; }
        }
        for (int k = 0; k < 3; ++k) e.last[k] = now[k];
    }
    for (unsigned s = 0; s < LOOKS_HOUSEHOLD_SLOTS; ++s) gAnnounced[s] = false;
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

static int EntryOf(int slot) {
    const unsigned char *v = Villager(slot);
    if (!Active(v)) return -1;
    Name n;
    NameOf(v + LOOKS_VILLAGER_NAME, n);
    return FindEntry(gStore, slot, n);
}

// ---------------------------------------------------------------- exports
extern "C" __declspec(dllexport) int __cdecl B200OrigLook_Startup() {
    if (gInstalled) return 1;
    if (!LooksResolve() || !InstallRenameHooks()) return 0;
    gInstalled = true;
    StartTick();
    return 1;
}

// A patcher writer is about to change this person's look or sex: what it writes is not folded into the original.
// The family is looked at first, so the look before the change is the one known.
extern "C" __declspec(dllexport) void __cdecl B200OrigLook_PatcherChange(int slot) {
    Observe();
    if (slot >= 0 && slot < (int)LOOKS_HOUSEHOLD_SLOTS) gAnnounced[slot] = true;
}

// The original look of the person in `slot`: 1 and the three filled; 0 when none is kept for them yet.
extern "C" __declspec(dllexport) int __cdecl B200OrigLook_Get(int slot, int *sex, int *head, int *body) {
    Observe();
    int i = EntryOf(slot);
    if (i < 0 || !sex || !head || !body) return 0;
    *sex = gStore.e[i].v[0];
    *head = gStore.e[i].v[1];
    *body = gStore.e[i].v[2];
    return 1;
}

// The person's look now: 1 and the three filled; 0 when the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl B200OrigLook_Now(int slot, int *sex, int *head, int *body) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v) || !sex || !head || !body) return 0;
    *sex = I32(v, LOOKS_VILLAGER_GENDER);
    *head = I32(v, LOOKS_VILLAGER_HEAD);
    *body = I32(v, LOOKS_VILLAGER_BODY);
    return 1;
}

// Reset to original: the original head and body, gender presentation off and, when the original sex differs from
// the sex now, the sex back too (through Change sex: vf2gender_b200.dll's B200Gender_ResetSex). Then Skin Tones'
// reset-to-birth-tone export when it has one. One "Appearance changed" record (How: Reset to original).
// 1 done; 0 the patcher's file could not be written (nothing was changed); -1 no original is kept for them yet;
// -2 the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl B200OrigLook_Reset(int slot) {
    Observe();
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -2;
    int i = EntryOf(slot);
    if (i < 0) return -1;
    if (!Flush(gStore)) return 0;
    int oldSex = I32(v, LOOKS_VILLAGER_GENDER), oldHead = I32(v, LOOKS_VILLAGER_HEAD);
    int oldBody = I32(v, LOOKS_VILLAGER_BODY);
    const int sex = gStore.e[i].v[0], head = gStore.e[i].v[1], body = gStore.e[i].v[2];
    // The gender presentation before (Change Sex and Gender Presentation's B200Gender_Presentation: 1 on, 0 off; -1
    // not known): B200Gender_ResetSex turns it off, and the record says so in VV's words.
    int oldPresentation = -1;
    if (void *presentation = Export(L"vf2gender_b200.dll", "B200Gender_Presentation"))
        oldPresentation = CallSafe(presentation, slot, 0, 0, 0);
    if (void *resetSex = Export(L"vf2gender_b200.dll", "B200Gender_ResetSex")) {
        if (CallSafe(resetSex, slot, sex, 0, 0) == 0) return 0;     // its file could not be written: nothing changed
    }
    Observe();
    gAnnounced[slot] = true;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    *(int *)(v + LOOKS_VILLAGER_HEAD) = head;
    *(int *)(v + LOOKS_VILLAGER_BODY) = body;
    ForOwnPeeps(slot, name, [&](unsigned char *peep) {
        *(int *)(peep + LOOKS_PEEP_HEAD) = head;
        *(int *)(peep + LOOKS_PEEP_BODY) = body;
    });
    // Revive keys the family's snapshots by the first parent's look: int __cdecl B200Revive_HeirLookChanged(int slot,
    // int oldHead, int oldBody) moves them to the new one (Revive off, or an older DLL: skipped quietly).
    if (void *revive = Export(L"vf2revive_b200.dll", "B200Revive_HeirLookChanged"))
        CallSafe(revive, slot, oldHead, oldBody, 0);
    // Last Names keeps a person's own rule by name, head, body and sex: int __cdecl B200LastNames_LookChanged(const
    // unsigned char *villager, int oldHead, int oldBody) moves their lines to the new look (Last Names off: skipped).
    typedef int (__cdecl *LookChangedFn)(const unsigned char *, int, int);
    if (LookChangedFn last = (LookChangedFn)Export(L"vf2lastnames_b200.dll", "B200LastNames_LookChanged"))
        last(v, oldHead, oldBody);
    // Skin Tones' reset to the birth tone, int __cdecl B200Skin_ToneReset(int slot) (free; it writes its own
    // "Appearance changed" record); not there (Skin Tones off, or an older DLL): skipped quietly.
    if (void *skin = Export(L"vf2skin_b200.dll", "B200Skin_ToneReset")) CallSafe(skin, slot, 0, 0, 0);
    // The record, with VV's "Old gender presentation" / "New gender presentation" lines when Reset turned it off (a
    // Family History DLL without B200History_AppearanceChangedEx writes it without them).
    typedef void (__cdecl *ChangedExFn)(int, int, int, int, int, int, int, int, int, const char *);
    typedef void (__cdecl *ChangedFn)(int, int, int, int, int, int, int, const char *);
    int newPresentation = -1;
    if (void *presentation = Export(L"vf2gender_b200.dll", "B200Gender_Presentation"))
        newPresentation = CallSafe(presentation, slot, 0, 0, 0);
    if (ChangedExFn changedEx = (ChangedExFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChangedEx"))
        changedEx(slot, oldHead, oldBody, head, body, oldSex, I32(v, LOOKS_VILLAGER_GENDER), oldPresentation,
                  newPresentation, "Reset to original");
    else if (ChangedFn changed = (ChangedFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChanged"))
        changed(slot, oldHead, oldBody, head, body, oldSex, I32(v, LOOKS_VILLAGER_GENDER), "Reset to original");
    return 1;
}

// Change Sex and Gender Presentation tells every companion (VvfpFamilyMemberSexChanged, game 2 = Virtual Families 2):
// the change was announced, so the sex it now sees is not folded.
extern "C" __declspec(dllexport) int __cdecl VvfpFamilyMemberSexChanged(int game, int slot, int, int newSex) {
    if (game != 2 || slot < 0 || slot >= (int)LOOKS_HOUSEHOLD_SLOTS) return 0;
    int i = EntryOf(slot);
    if (i >= 0 && gStore.e[i].seen) gStore.e[i].last[0] = newSex;
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
