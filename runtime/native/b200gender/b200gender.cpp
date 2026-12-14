// vf2gender_b200.dll -- "Change Sex and Gender Presentation", a companion DLL for the B200 Virtual Families 2
// executable. One feature, one DLL (the Virtual Villagers patcher's "VVFP Gender Presentation.dll" and its Change sex).
// The Story / Cheat Upgrades page (vf2story_b200.dll) asks; this DLL does.
//
// CHANGE SEX writes the person's sex field (CVillager +6A58h: 0 male, 1 female) to the other value. The head and body
// numbers stay (each sex has as many rows). The current generation's own Family Tree entries of that person (valid,
// the slot, the name: the game's own peep match) take the new sex too; earlier generations, and the parent names on
// children's records, stay as recorded. A "Sex Changes" line is appended, the birth sex is kept (first change only) in
// the Gender Presentation file, and every loaded companion is told (VvfpFamilyMemberSexChanged, game 2); Skin Tones,
// which has no such export, keeps the tone and the birth tone through its own B200Skin_ToneOf / B200Skin_ToneGive.
// Family History writes "Appearance changed" (How: Change sex). Nothing else changes: the name, history, parents,
// marriage, skills and career stay. A pregnant person stays pregnant (the birth reads the mother's own fields, not her
// sex). Babies follow the game's own rule, which reads the sex field: no gate is added and none removed.
//
// GENDER PRESENTATION is a flag per person in the Gender Presentation file; the sex field is never written. The three
// draws that read the sex (b200_looks_sites.py: DrawVillager, DrawDetailVillager, the Random Event picture) are
// spliced to read the DRAWN sex: the other value while the flag is on. Everything else reads the field as before.
//
// Started by vf2outfits_b200.dll (Fix Vanilla Game Bugs) when this file is beside it, so Change Appearance offers it
// without Cheat Upgrades (the owner, 2026-12-13, #28); also loaded by the Story / Cheat Upgrades DLL while vf2gender.ini
// says [Patches] ChangeSexAndGender=1. B200Gender_Startup installs once. Files and people: looks_common.h.

#include "../b200looks/looks_common.h"

static Store gStore = { "Gender Presentation", "VFP GENDER PRESENTATION 1", 2 };
static bool gInstalled;

// ================================================================ the drawn sex
static bool gFlip[LOOKS_HOUSEHOLD_SLOTS];
static Name gFlipName[LOOKS_HOUSEHOLD_SLOTS];

static void RebuildFlips() {
    for (unsigned s = 0; s < LOOKS_HOUSEHOLD_SLOTS; ++s) gFlip[s] = false;
    if (!gStore.bound) return;
    for (unsigned i = 0; i < gStore.count; ++i) {
        const Entry &e = gStore.e[i];
        if (e.slot < 0 || e.v[0] == 0) continue;
        gFlip[e.slot] = true;
        gFlipName[e.slot] = e.name;
    }
}

// The sex a draw shows for villager `v`: the field, or the other value while their gender presentation is on (checked
// by name too, so a newcomer in the slot is never drawn with it).
static int __cdecl DrawnSex(const unsigned char *v) {
    int sex = I32(v, LOOKS_VILLAGER_GENDER);
    int slot = SlotOf(v);
    if (slot < 0 || !gFlip[slot] || (sex != 0 && sex != 1)) return sex;
    return NameIs(v + LOOKS_VILLAGER_NAME, gFlipName[slot]) ? 1 - sex : sex;
}

static int gDrawn;
static unsigned gResume[3];

// Each stub: every register (and xmm0-xmm7) as it was, the drawn sex asked for, the stock compare made against it
// (`cmp field, zero` -> `cmp drawn, 0`: the same flags for the setne that follows), back to the next instruction.
#define LOOKS_SAVE_XMM __asm sub esp, 128 __asm movdqu [esp], xmm0 __asm movdqu [esp + 16], xmm1 \
    __asm movdqu [esp + 32], xmm2 __asm movdqu [esp + 48], xmm3 __asm movdqu [esp + 64], xmm4 \
    __asm movdqu [esp + 80], xmm5 __asm movdqu [esp + 96], xmm6 __asm movdqu [esp + 112], xmm7
#define LOOKS_LOAD_XMM __asm movdqu xmm0, [esp] __asm movdqu xmm1, [esp + 16] __asm movdqu xmm2, [esp + 32] \
    __asm movdqu xmm3, [esp + 48] __asm movdqu xmm4, [esp + 64] __asm movdqu xmm5, [esp + 80] \
    __asm movdqu xmm6, [esp + 96] __asm movdqu xmm7, [esp + 112] __asm add esp, 128

// DrawVillager: cmp [esi+ebx+236C8h], eax -- the villager is esi + ebx + 1CC70h.
static __declspec(naked) void StubDrawVillager() {
    __asm pushad
    LOOKS_SAVE_XMM
    __asm {
        lea eax, [esi + ebx + LOOKS_DV_VILLAGER_DISP]
        push eax
        call DrawnSex
        add esp, 4
        mov gDrawn, eax
    }
    LOOKS_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, 0
        jmp dword ptr [gResume]
    }
}

// DrawDetailVillager: cmp [edi+6A58h], ebx -- the villager is edi.
static __declspec(naked) void StubDetail() {
    __asm pushad
    LOOKS_SAVE_XMM
    __asm {
        push edi
        call DrawnSex
        add esp, 4
        mov gDrawn, eax
    }
    LOOKS_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, 0
        jmp dword ptr [gResume + 4]
    }
}

// The Random Event picture: cmp [ebx+6A58h], eax -- the villager is ebx.
static __declspec(naked) void StubEvent() {
    __asm pushad
    LOOKS_SAVE_XMM
    __asm {
        push ebx
        call DrawnSex
        add esp, 4
        mov gDrawn, eax
    }
    LOOKS_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, 0
        jmp dword ptr [gResume + 8]
    }
}

// The three splices, all or none: each site must still hold the stock compare.
static bool InstallSplices() {
    static const unsigned kPins[3] = { LOOKS_PIN_DV_SEX, LOOKS_PIN_DETAIL_SEX, LOOKS_PIN_EVENT_SEX };
    void *stubs[3] = { (void *)StubDrawVillager, (void *)StubDetail, (void *)StubEvent };
    unsigned at[3];
    for (int k = 0; k < 3; ++k) {
        const LooksPin &p = kLooksPins[kPins[k]];
        at[k] = gPin[kPins[k]] + p.splice_offset;
        const unsigned char *now = (const unsigned char *)at[k];
        for (unsigned i = 0; i < p.splice_len; ++i)
            if (now[i] != p.bytes[p.splice_offset + i]) return false;
    }
    for (int k = 0; k < 3; ++k) {
        const LooksPin &p = kLooksPins[kPins[k]];
        gResume[k] = at[k] + p.splice_len;
        unsigned char patch[8];
        patch[0] = 0xE9;
        *(unsigned *)(patch + 1) = (unsigned)stubs[k] - (at[k] + 5);
        for (unsigned i = 5; i < p.splice_len; ++i) patch[i] = 0x90;
        DWORD old = 0;
        if (!VirtualProtect((void *)at[k], p.splice_len, PAGE_EXECUTE_READWRITE, &old)) return false;
        for (unsigned i = 0; i < p.splice_len; ++i) ((unsigned char *)at[k])[i] = patch[i];
        VirtualProtect((void *)at[k], p.splice_len, old, &old);
        FlushInstructionCache(GetCurrentProcess(), (void *)at[k], p.splice_len);
    }
    return true;
}

// ================================================================ the store
static void Observe() {
    if (gInstalled) CarryRename(gStore);
    if (!gInstalled || !Bind(gStore)) { RebuildFlips(); return; }
    Live live[LOOKS_HOUSEHOLD_SLOTS];
    ReadLive(live);
    Follow(gStore, live, 0);               // nobody gets an entry by being seen: only by a change
    RebuildFlips();
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

// ================================================================ the changes
static const wchar_t *const kCompanions[] = {
    L"vf2kids_b200.dll", L"vf2revive_b200.dll", L"vf2lastnames_b200.dll", L"vf2skin_b200.dll",
    L"vf2origlook_b200.dll", L"vf2history_b200.dll", L"vf2stats_b200.dll", L"vf2customevents_b200.dll",
    L"vf2story_b200.dll",
};

static void PatcherChange(int slot) {
    if (void *fn = Export(L"vf2origlook_b200.dll", "B200OrigLook_PatcherChange")) CallSafe(fn, slot, 0, 0, 0);
}

// The sex `to` and/or presentation off for the person in `slot`. The file first (the birth sex, the flag): when it
// cannot be written nothing is changed. `how` names the Family History record (0: none, the caller writes its own).
// 1 done, 0 the file could not be written, -1 nobody (or a sex the game does not use).
static int Change(int slot, int to, bool presentationOff, const char *how) {
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    if (!gStore.bound) return 0;
    int from = I32(v, LOOKS_VILLAGER_GENDER);
    if ((from != 0 && from != 1) || (to != 0 && to != 1)) return -1;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    bool sexChanges = to != from;
    bool flagChanges = presentationOff && i >= 0 && gStore.e[i].v[0] != 0;
    if (!sexChanges && !flagChanges) return 1;
    unsigned keepCount = gStore.count;
    bool keepDirty = gStore.dirty;
    Entry keep;
    if (i < 0) {
        int none[3] = { 0, -1, 0 };
        i = AddEntry(gStore, slot, name, none);
        if (i < 0) return 0;               // 400 kept: the birth sex could not be kept
    }
    keep = gStore.e[i];
    if (sexChanges && gStore.e[i].v[1] == -1) gStore.e[i].v[1] = from;
    if (flagChanges) gStore.e[i].v[0] = 0;
    gStore.dirty = true;
    if (!Flush(gStore)) {
        gStore.e[i] = keep;
        gStore.count = keepCount;
        gStore.dirty = keepDirty;
        gStore.failed = false;
        return 0;
    }
    PatcherChange(slot);
    RebuildFlips();
    if (!sexChanges) return 1;
    int tone = -1;
    if (void *toneOf = Export(L"vf2skin_b200.dll", "B200Skin_ToneOf")) tone = CallSafe(toneOf, slot, 0, 0, 0);
    *(int *)(v + LOOKS_VILLAGER_GENDER) = to;
    ForOwnPeeps(slot, name, [&](unsigned char *peep) { *(int *)(peep + LOOKS_PEEP_GENDER) = to; });
    char path[MAX_PATH + 80], line[64];
    if (DataPath(gStore.slot, "Sex Changes", ".txt", path, sizeof(path))) {
        Text t;
        t.Init(line, sizeof(line));
        t.C(from ? 'F' : 'M').C('\t').C(to ? 'F' : 'M').C('\t').Bytes(name.b, name.n).S("\r\n");
        Append(path, line, t.n);
    }
    if (tone > 0 && (tone & 0xFF) != 0)
        if (void *give = Export(L"vf2skin_b200.dll", "B200Skin_ToneGive")) CallSafe(give, slot, tone & 0xFF, (tone >> 8) & 0xFF, 0);
    for (const wchar_t *dll : kCompanions)
        if (void *told = Export(dll, "VvfpFamilyMemberSexChanged")) CallSafe(told, 2, slot, from, to);
    if (how) {
        typedef void (__cdecl *ChangedFn)(int, int, int, int, int, int, int, const char *);
        if (ChangedFn changed = (ChangedFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChanged")) {
            int head = I32(v, LOOKS_VILLAGER_HEAD), body = I32(v, LOOKS_VILLAGER_BODY);
            changed(slot, head, body, head, body, from, to, how);
        }
    }
    return 1;
}

// ---------------------------------------------------------------- exports
extern "C" __declspec(dllexport) int __cdecl B200Gender_Startup() {
    if (gInstalled) return 1;
    if (!LooksResolve() || !InstallSplices() || !InstallRenameHooks()) return 0;
    gInstalled = true;
    StartTick();
    return 1;
}

// The person's sex, head and body now: 1 and the three filled; 0 when the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl B200Gender_Now(int slot, int *sex, int *head, int *body) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v) || !sex || !head || !body) return 0;
    *sex = I32(v, LOOKS_VILLAGER_GENDER);
    *head = I32(v, LOOKS_VILLAGER_HEAD);
    *body = I32(v, LOOKS_VILLAGER_BODY);
    return 1;
}

// The sex the three draws show for the person in `slot` now (the other one while their gender presentation is on),
// for Skin Tones' Holiday outfits; -1 nobody. Reads nothing but memory: safe inside a draw.
extern "C" __declspec(dllexport) int __cdecl B200Gender_DrawnSex(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    return DrawnSex(v);
}

// The person in `slot` (the game's own villager, read only), for Last Names' VvfpFamilyMemberSexChanged; 0 nobody.
extern "C" __declspec(dllexport) const unsigned char *__cdecl B200Gender_Villager(int slot) {
    const unsigned char *v = Villager(slot);
    return gInstalled && Active(v) ? v : 0;
}

// Gender presentation of the person in `slot`: 1 on, 0 off, -1 nobody.
extern "C" __declspec(dllexport) int __cdecl B200Gender_Presentation(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    return i >= 0 && gStore.e[i].v[0] != 0 ? 1 : 0;
}

// Gender presentation on or off: 1 done, 0 the file could not be written (nothing changed), -1 nobody.
extern "C" __declspec(dllexport) int __cdecl B200Gender_SetPresentation(int slot, int on) {
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    if (!gStore.bound) return 0;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    int want = on ? 1 : 0;
    if ((i >= 0 ? gStore.e[i].v[0] : 0) == want) return 1;
    unsigned keepCount = gStore.count;
    bool keepDirty = gStore.dirty;
    if (i < 0) {
        int none[3] = { 0, -1, 0 };
        i = AddEntry(gStore, slot, name, none);
        if (i < 0) return 0;
    }
    Entry keep = gStore.e[i];
    gStore.e[i].v[0] = want;
    gStore.dirty = true;
    if (!Flush(gStore)) {
        gStore.e[i] = keep;
        gStore.count = keepCount;
        gStore.dirty = keepDirty;
        gStore.failed = false;
        return 0;
    }
    PatcherChange(slot);
    RebuildFlips();
    // The Family History's "Appearance changed" record: the head, body and sex stay; VV's "Old gender presentation" /
    // "New gender presentation" lines (native/shared/look_change_log.h), and how says what changed. A Family History
    // DLL without B200History_PresentationChanged writes the record without those two lines.
    const char *how = want ? "Gender presentation on" : "Gender presentation off";
    typedef void (__cdecl *PresentationFn)(int, int, int, const char *);
    typedef void (__cdecl *ChangedFn)(int, int, int, int, int, int, int, const char *);
    if (PresentationFn logged = (PresentationFn)Export(L"vf2history_b200.dll", "B200History_PresentationChanged")) {
        logged(slot, 1 - want, want, how);
    } else if (ChangedFn changed = (ChangedFn)Export(L"vf2history_b200.dll", "B200History_AppearanceChanged")) {
        int head = I32(v, LOOKS_VILLAGER_HEAD), body = I32(v, LOOKS_VILLAGER_BODY), sex = I32(v, LOOKS_VILLAGER_GENDER);
        changed(slot, head, body, head, body, sex, sex, how);
    }
    return 1;
}

// Change sex: the other value. 1 done, 0 the file could not be written (nothing changed), -1 nobody.
extern "C" __declspec(dllexport) int __cdecl B200Gender_ChangeSex(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    return Change(slot, 1 - I32(v, LOOKS_VILLAGER_GENDER), false, "Change sex");
}

// For Original Looks' Reset to original: gender presentation off and the sex `sex` (through Change sex, everything
// above follows), with no record of its own (Reset writes one). 1 done, 0 not written (nothing changed), -1 nobody.
extern "C" __declspec(dllexport) int __cdecl B200Gender_ResetSex(int slot, int sex) {
    return Change(slot, sex, true, 0);
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
