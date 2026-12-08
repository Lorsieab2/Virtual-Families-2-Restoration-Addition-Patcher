// vf2headlook_b200.dll -- "Head Look", a companion DLL for the B200 Virtual Families 2 executable. One feature, one DLL
// (the Virtual Villagers patcher's "VVFP Head Look.dll", Virtual Families 1's vf1headlook.dll). Details Screen
// Upgrades' Change Appearance (vf2upgrades_b200.dll) asks; this DLL keeps and draws.
//
// Each family member's head look: Auto (the game's own rule: the old head from 45 years, 900 age units), Young (always
// the young head) or Old (always the old head). The look is kept per person in the Head Look file beside the save
// (looks_common.h: <save folder>\Virtual Families 2 Patcher\Save <S>\Data\Head Look\Head Look - Save <S>.dat,
// "VFP HEAD LOOK 1", one value: 0 Auto, 1 Young, 2 Old) and follows the person as Original Looks' and Gender
// Presentation's entries do. The head value, the age and the save file are never written.
//
// The three draws that choose the young or the old head (b200headlook_sites.h: DrawVillager, DrawDetailVillager,
// DrawEventVillager) are spliced to compare the DRAWN age: the age under Auto, 0 under Young, 900 under Old (checked by
// name too, so a newcomer in the slot is never drawn with someone else's look). Everything else reads the age as
// before: work, marriage, babies and old age follow the real age.
//
// Change Sex and Gender Presentation (vf2gender_b200.dll) splices the sex compare a few bytes before two of these
// tests. The splices never overlap; the shared pins mark this DLL's test as a wildcard and this DLL matches the shared
// pins with their splice as a wildcard, so the two start in either order, and each writes only after checking that
// its own site still holds the stock instruction.
//
// Loaded by vf2upgrades_b200.dll while the DetailsUpgrades setting is on.

// The shared header's helpers this DLL does not use.
#pragma warning(disable : 4505)
#include "../b200looks/looks_common.h"
#include "b200headlook_sites.h"

struct HeadStatus {
    unsigned magic, version;
    unsigned installed;     // the three splices written
    unsigned refused;       // a pin not found once, or a site not the stock compare: nothing written
};
extern "C" __declspec(dllexport) volatile HeadStatus B200HeadLook_Status = { HL_STATUS_MAGIC, 1u, 0, 0 };

static Store gStore = { "Head Look", "VFP HEAD LOOK 1", 1 };
static bool gInstalled;

enum { HEAD_AUTO = 0, HEAD_YOUNG = 1, HEAD_OLD = 2 };

// ================================================================ the drawn age
static int gLook[LOOKS_HOUSEHOLD_SLOTS];
static Name gLookName[LOOKS_HOUSEHOLD_SLOTS];

static void RebuildLooks() {
    for (unsigned s = 0; s < LOOKS_HOUSEHOLD_SLOTS; ++s) gLook[s] = HEAD_AUTO;
    if (!gStore.bound) return;
    for (unsigned i = 0; i < gStore.count; ++i) {
        const Entry &e = gStore.e[i];
        if (e.slot < 0 || (e.v[0] != HEAD_YOUNG && e.v[0] != HEAD_OLD)) continue;
        gLook[e.slot] = e.v[0];
        gLookName[e.slot] = e.name;
    }
}

// The age a head draw compares for villager `v`. Reads nothing but memory: safe inside a draw.
static int __cdecl DrawnAge(const unsigned char *v) {
    int age = I32(v, LOOKS_VILLAGER_AGE);
    int slot = SlotOf(v);
    if (slot < 0 || gLook[slot] == HEAD_AUTO || !NameIs(v + LOOKS_VILLAGER_NAME, gLookName[slot])) return age;
    return gLook[slot] == HEAD_OLD ? HL_OLD_HEAD_UNITS : 0;
}

static int gDrawn;
static unsigned gResume[HL_PIN_COUNT];

#define HEAD_SAVE_XMM __asm sub esp, 128 __asm movdqu [esp], xmm0 __asm movdqu [esp + 16], xmm1 \
    __asm movdqu [esp + 32], xmm2 __asm movdqu [esp + 48], xmm3 __asm movdqu [esp + 64], xmm4 \
    __asm movdqu [esp + 80], xmm5 __asm movdqu [esp + 96], xmm6 __asm movdqu [esp + 112], xmm7
#define HEAD_LOAD_XMM __asm movdqu xmm0, [esp] __asm movdqu xmm1, [esp + 16] __asm movdqu xmm2, [esp + 32] \
    __asm movdqu xmm3, [esp + 48] __asm movdqu xmm4, [esp + 64] __asm movdqu xmm5, [esp + 80] \
    __asm movdqu xmm6, [esp + 96] __asm movdqu xmm7, [esp + 112] __asm add esp, 128

// Each stub: every register (and xmm0-xmm7) as it was, the drawn age asked for, the stock compare made against it
// (`cmp [villager+6A54h], 384h` -> `cmp drawn, 384h`: the same flags for the jl / cmovge that follows), back to the next
// instruction. popad and jmp leave the flags as the compare set them.
static __declspec(naked) void StubDrawVillager() {   // the villager is esi + ebx + 1CC70h
    __asm pushad
    HEAD_SAVE_XMM
    __asm {
        lea eax, [esi + ebx + HL_DV_VILLAGER_DISP]
        push eax
        call DrawnAge
        add esp, 4
        mov gDrawn, eax
    }
    HEAD_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, HL_OLD_HEAD_UNITS
        jmp dword ptr [gResume]
    }
}

static __declspec(naked) void StubDetail() {         // the villager is esi
    __asm pushad
    HEAD_SAVE_XMM
    __asm {
        push esi
        call DrawnAge
        add esp, 4
        mov gDrawn, eax
    }
    HEAD_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, HL_OLD_HEAD_UNITS
        jmp dword ptr [gResume + 4]
    }
}

static __declspec(naked) void StubEvent() {          // the villager is ebx
    __asm pushad
    HEAD_SAVE_XMM
    __asm {
        push ebx
        call DrawnAge
        add esp, 4
        mov gDrawn, eax
    }
    HEAD_LOAD_XMM
    __asm {
        popad
        cmp gDrawn, HL_OLD_HEAD_UNITS
        jmp dword ptr [gResume + 8]
    }
}

// ================================================================ finding the game
static unsigned gHeadPin[HL_PIN_COUNT];

static bool Matches(const unsigned char *at, unsigned len, const unsigned char *bytes, const unsigned char *mask,
                    unsigned spliceAt, unsigned spliceLen) {
    for (unsigned i = 0; i < len; ++i) {
        if (mask[i] || (i >= spliceAt && i < spliceAt + spliceLen)) continue;
        if (at[i] != bytes[i]) return false;
    }
    return true;
}

// How often the run is in the executable's code sections (stops at 2); *where the first. `spliceLen` bytes from
// `spliceAt` are a wildcard (another companion may have spliced them).
static unsigned CountRun(unsigned len, const unsigned char *bytes, const unsigned char *mask, unsigned spliceAt,
                         unsigned spliceLen, unsigned *where) {
    unsigned key = 0;
    while (key < len && (mask[key] || (key >= spliceAt && key < spliceAt + spliceLen))) ++key;
    if (key == len) return 0;
    unsigned hits = 0;
    for (unsigned r = 0; r < gCodeCount && hits < 2; ++r) {
        const unsigned char *base = (const unsigned char *)gCodeBase[r];
        for (unsigned pos = 0; pos + len <= gCodeSize[r] && hits < 2; ++pos) {
            if (base[pos + key] != bytes[key] || !Matches(base + pos, len, bytes, mask, spliceAt, spliceLen)) continue;
            if (!hits) *where = (unsigned)(base + pos);
            ++hits;
        }
    }
    return hits;
}

// The family's pins (the shared header, each with its own splice as a wildcard: Change Sex may have written it) and
// this DLL's three, every one exactly once, every global read. Nothing is written.
static bool HeadResolve() {
    HMODULE exe = GetModuleHandleW(0);
    if (!exe) return false;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe
                                                                + ((const IMAGE_DOS_HEADER *)exe)->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    gCodeCount = 0;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections && gCodeCount < 8; ++i) {
        if (!(s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        gCodeBase[gCodeCount] = (unsigned)exe + s[i].VirtualAddress;
        gCodeSize[gCodeCount] = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        ++gCodeCount;
    }
    for (unsigned k = 0; k < LOOKS_PIN_COUNT; ++k) {
        const LooksPin &p = kLooksPins[k];
        if (CountRun(p.len, p.bytes, p.mask, p.splice_offset, p.splice_len, &gPin[k]) != 1) return false;
    }
    for (unsigned k = 0; k < HL_PIN_COUNT; ++k) {
        const HeadPin &p = kHeadPins[k];
        if (CountRun(p.len, p.bytes, p.mask, p.splice_offset, p.splice_len, &gHeadPin[k]) != 1) return false;
    }
    gTreeBase = *(unsigned char **)(gPin[LOOKS_GLOBAL_FAMILY_TREE_PIN] + LOOKS_GLOBAL_FAMILY_TREE_OFFSET);
    gManagerBase = *(unsigned char **)(gPin[LOOKS_GLOBAL_VILLAGER_MANAGER_PIN] + LOOKS_GLOBAL_VILLAGER_MANAGER_OFFSET);
    gStateHolder = *(unsigned char *const **)(gPin[LOOKS_GLOBAL_GAME_STATE_INSTANCE_PIN]
                                             + LOOKS_GLOBAL_GAME_STATE_INSTANCE_OFFSET);
    return gTreeBase && gManagerBase && gStateHolder;
}

// The three splices, all or none: each site must still hold the stock compare.
static bool InstallSplices() {
    void *stubs[HL_PIN_COUNT] = { (void *)StubDrawVillager, (void *)StubDetail, (void *)StubEvent };
    unsigned at[HL_PIN_COUNT];
    for (unsigned k = 0; k < HL_PIN_COUNT; ++k) {
        const HeadPin &p = kHeadPins[k];
        at[k] = gHeadPin[k] + p.splice_offset;
        const unsigned char *now = (const unsigned char *)at[k];
        for (unsigned i = 0; i < p.splice_len; ++i)
            if (now[i] != p.bytes[p.splice_offset + i]) return false;
    }
    for (unsigned k = 0; k < HL_PIN_COUNT; ++k) {
        const HeadPin &p = kHeadPins[k];
        gResume[k] = at[k] + p.splice_len;
        unsigned char patch[16];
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
    if (!gInstalled || !Bind(gStore)) { RebuildLooks(); return; }
    Live live[LOOKS_HOUSEHOLD_SLOTS];
    ReadLive(live);
    Follow(gStore, live, 0);               // nobody gets an entry by being seen: only by a choice
    RebuildLooks();
}

static void LooksTick() {
    Observe();
    if (gStore.bound && gStore.dirty && GetTickCount() - gStore.lastWrite >= 2000) Flush(gStore);
}

// ---------------------------------------------------------------- exports
// Called by vf2upgrades_b200.dll's own startup, on the game's thread. 1 installed; 0 nothing written.
extern "C" __declspec(dllexport) int __cdecl B200HeadLook_Startup() {
    if (gInstalled) return 1;
    if (!HeadResolve() || !InstallSplices()) {
        B200HeadLook_Status.refused = 1;
        return 0;
    }
    gInstalled = true;
    InstallRenameHooks();                  // a rename the hook cannot follow only leaves that person Auto
    StartTick();
    B200HeadLook_Status.installed = 1;
    return 1;
}

// The head look of the person in `slot`: 0 Auto, 1 Young, 2 Old; -1 nobody (or not installed).
extern "C" __declspec(dllexport) int __cdecl B200HeadLook_Get(int slot) {
    const unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v)) return -1;
    Observe();
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    return i >= 0 && (gStore.e[i].v[0] == HEAD_YOUNG || gStore.e[i].v[0] == HEAD_OLD) ? gStore.e[i].v[0] : HEAD_AUTO;
}

// Keeps `look` (0 Auto, 1 Young, 2 Old) for the person in `slot`, the file written at once: 1 done, 0 the file could not
// be written (nothing changed), -1 nobody or no such look. The caller logs the change.
extern "C" __declspec(dllexport) int __cdecl B200HeadLook_Set(int slot, int look) {
    unsigned char *v = Villager(slot);
    if (!gInstalled || !Active(v) || look < HEAD_AUTO || look > HEAD_OLD) return -1;
    Observe();
    if (!gStore.bound) return 0;
    Name name;
    NameOf(v + LOOKS_VILLAGER_NAME, name);
    int i = FindEntry(gStore, slot, name);
    if ((i >= 0 ? gStore.e[i].v[0] : HEAD_AUTO) == look) return 1;
    unsigned keepCount = gStore.count;
    bool keepDirty = gStore.dirty;
    if (i < 0) {
        int none[3] = { HEAD_AUTO, 0, 0 };
        i = AddEntry(gStore, slot, name, none);
        if (i < 0) return 0;
    }
    Entry keep = gStore.e[i];
    gStore.e[i].v[0] = look;
    gStore.dirty = true;
    if (!Flush(gStore)) {
        gStore.e[i] = keep;
        gStore.count = keepCount;
        gStore.dirty = keepDirty;
        gStore.failed = false;
        return 0;
    }
    RebuildLooks();
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}
