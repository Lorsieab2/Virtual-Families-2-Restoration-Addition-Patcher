// vf2mailhint_b200.dll -- the e-mail hint names the person, a fix of the Fix Vanilla Game Bugs setting for the B200
// Virtual Families 2 executable (the Virtual Families 1 Fun Patcher's #165 fixes the same bug there). One fix, one DLL:
// nothing else is installed here. vf2outfits_b200.dll, which the executable's loader starts while Fix Vanilla Game
// Bugs is on, starts this DLL (StartFixCompanion) when it is there; the patcher ships it only with that setting on.
//
// The stock bug (runtime/b200_mailhint_sites.py has every step; tests/test_b200_mail_hint.py runs the game's own
// code): clicking the envelope that floats at the top right when an e-mail is waiting shows the hint line "Drag
// {him/her} to the computer to read message!" through CDealerSay::Say(StringId, int), which copies the line as it is,
// so the player reads the braces. The game's own Say(StringId, name, EGender, name2) fills such a line for a person.
//
// The fix, at two calls of the click's pinned run (no other byte of the game is changed):
//   * CheckForVillagerClick: `edi` holds the family member selected before the click (theGameState+25CC4h, loaded
//     by the run and not written until this call); a thunk keeps it, then jumps to the game's own function, which
//     clears the selection as before;
//   * the hint's Say(71Fh, -1): the person is the member kept above, else the one family member at home (one of the
//     30 household slots, active, not left home, the byte +1BB50h clear, alive: the ones the player could click);
//     with a person, the game's own Say(id, name, EGender, "") shows the line, so the game itself fills "{him/her}"
//     (or a translation's own "{le/la}") for them; with no one
//     to name (several at home, none selected), the game's own Say(id, -1) shows it and each "{a/b}" (or "{a/2/b}")
//     in it becomes "a/b". Any other brace ("{name}") is kept.
//
// The B200 executable is RELOCATED and each matrix variant links to different addresses, so this DLL holds NO game
// address: b200mailhint_sites.h (generated and proved by runtime/tools/gen_b200_mailhint_sites.py) holds pinned runs
// with wildcards, and Resolve() finds every run exactly once in the live image. All or nothing: resolve -> plan ->
// apply; every hooked call must go to the function the pins derive.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200mailhint_sites.h"

// ---------------------------------------------------------------- status
// writeMask: bit i set while hook i's bytes are in the game's code (written and not taken back); protectMask: bit i
// set when the page protection around hook i (its write or its roll back) could not be put back as it was; the bytes
// count all the same. named: hints shown for a person; open: hints shown with "him/her" (no one to name).
struct MhStatus { unsigned magic, version, resolved, installed, writeMask, named, open, protectMask; };
extern "C" __declspec(dllexport) volatile MhStatus B200MailHint_Status = { MH_STATUS_MAGIC, 2u, 0, 0, 0, 0, 0, 0 };

static unsigned Sites[MH_SITE_COUNT];
#define SITE(name) (Sites[MH_SITE_##name])

// ================================================================ resolver
struct ImageRange { unsigned base, size; };
static const unsigned kMaxRanges = 24;
static unsigned ImageBase, ImageSize;

static unsigned ExecutableSections(ImageRange *code, unsigned *count) {
    HMODULE exe = GetModuleHandleW(0);
    *count = 0;
    if (!exe) return 0;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    ImageBase = (unsigned)exe;
    ImageSize = nt->OptionalHeader.SizeOfImage;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        if ((s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) && *count < kMaxRanges) {
            code[*count].base = (unsigned)exe + s[i].VirtualAddress;
            code[*count].size = size;
            ++*count;
        }
    }
    return (unsigned)exe;
}

static bool InImage(unsigned va) { return va >= ImageBase && va - ImageBase < ImageSize; }

static unsigned ScanPattern(const unsigned char *base, unsigned size, const unsigned char *pat,
                            const unsigned char *mask, unsigned len, unsigned *hits) {
    unsigned first = 0, key = 0;
    while (key < len && mask[key]) ++key;
    if (key == len || size < len) return 0;
    unsigned last = size - len;
    for (unsigned pos = 0; pos <= last; ++pos) {
        if (base[pos + key] != pat[key]) continue;
        unsigned i = 0;
        while (i < len && (mask[i] || base[pos + i] == pat[i])) ++i;
        if (i == len) {
            if (!*hits) first = (unsigned)base + pos;
            if (++*hits >= 2) return first;
        }
    }
    return first;
}

static const unsigned kPinCount = sizeof(MH_PINS) / sizeof(MH_PINS[0]);
static unsigned PinAt[kPinCount];

static unsigned CallTarget(unsigned at) {
    if (*(const unsigned char *)at != 0xE8) return 0;
    return at + 5 + *(const unsigned *)(at + 1);
}

static bool Resolve() {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    for (unsigned i = 0; i < kPinCount; ++i) {
        const MhPin &pin = MH_PINS[i];
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) return false;
        PinAt[i] = at;
    }
    bool have[MH_SITE_COUNT];
    for (unsigned i = 0; i < MH_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(MH_EVIDENCE) / sizeof(MH_EVIDENCE[0]); ++e) {
        const MhEvidence &ev = MH_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : ev.kind == 'C' ? CallTarget(at) : ev.kind == 'G' ? *(const unsigned *)at : 0;
        if (!v || !InImage(v)) return false;
        if (have[ev.site] && Sites[ev.site] != v) return false;
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < MH_SITE_COUNT; ++i) if (!have[i]) return false;
    return true;
}

// ================================================================ the game's functions
typedef void (__thiscall *SayLineFn)(void *say, int id, int n);
typedef void (__thiscall *SayPersonFn)(void *say, int id, const char *name, int gender, const char *name2);

// ================================================================ who the hint means
static volatile int gClickFocus = -1;           // the family member selected before the click (-1: none)
static unsigned gCheckClick;                    // CVillagerManager::CheckForVillagerClick (the thunk jumps there)
static const char kNoName[1] = { 0 };

// CheckForVillagerClick (thiscall, ret 10h): the call's own arguments and ecx are left as they are.
__declspec(naked) static void KeepFocus() {
    __asm {
        mov gClickFocus, edi
        jmp dword ptr [gCheckClick]
    }
}

static unsigned char *Villager(int slot) {
    return (unsigned char *)SITE(VILLAGER_MANAGER) + MH_VILLAGER_ARRAY_OFFSET + (unsigned)slot * MH_VILLAGER_STRIDE;
}

// A family member at home the player could click: active, not left home (college, boarding school, moved out), the
// byte +1BB50h clear and alive. Exactly the conditions CheckForVillagerClick reads before anyone can be clicked.
static bool AtHome(int slot) {
    const unsigned char *v = Villager(slot);
    return v[MH_VILLAGER_ACTIVE] != 0 && v[MH_VILLAGER_LEFT_HOME] == 0 && v[MH_VILLAGER_NO_CLICK] == 0 &&
           *(const int *)(v + MH_VILLAGER_HEALTH) > 0;
}

// The slot the hint names: the member selected before the click, else the one member at home; -1 for no one.
static int HintPerson() {
    int who = gClickFocus;
    if (who >= 0 && who < (int)MH_HOUSEHOLD_SLOTS && AtHome(who)) return who;
    who = -1;
    for (int i = 0; i < (int)MH_HOUSEHOLD_SLOTS; ++i) {
        if (!AtHome(i)) continue;
        if (who >= 0) return -1;                        // more than one: no one to name
        who = i;
    }
    return who;
}

// Each "{a/b}" or "{a/2/b}" (the game's person choices) in text (at most cap bytes with its nul) becomes "a/b";
// any other brace ("{name}", or one never closed) is kept as it is. The text only gets shorter.
static void OpenChoices(char *text, unsigned cap) {
    unsigned r = 0, w = 0;
    while (r + 1 < cap && text[r]) {
        if (text[r] == '{') {
            unsigned close = r + 1, slash = 0, slashes = 0;
            bool plain = true;
            while (close + 1 < cap && text[close] && text[close] != '}') {
                char c = text[close];
                if (c == '{' || c == '|' || c == '\\') plain = false;
                if (c == '/') { if (!slashes) slash = close; ++slashes; }
                ++close;
            }
            bool second = slashes == 2 && text[slash + 1] == '2' && text[slash + 2] == '/';
            if (plain && text[close] == '}' && (slashes == 1 || second)) {
                for (unsigned i = r + 1; i < slash; ++i) text[w++] = text[i];
                text[w++] = '/';
                for (unsigned i = slash + (second ? 3u : 1u); i < close; ++i) text[w++] = text[i];
                r = close + 1;
                continue;
            }
        }
        text[w++] = text[r++];
    }
    text[w] = 0;
}

// The hint's CDealerSay::Say(StringId, int) call (thiscall, ret 8).
static void __fastcall SayHint(void *say, void *, int id, int n) {
    int who = HintPerson();
    if (who >= 0) {
        const unsigned char *v = Villager(who);
        int gender = *(const int *)(v + MH_VILLAGER_GENDER);
        if (gender == 0 || gender == (int)MH_FEMALE) {
            ((SayPersonFn)SITE(SAY_PERSON))(say, id, (const char *)(v + MH_VILLAGER_NAME), gender, kNoName);
            ++B200MailHint_Status.named;
            return;
        }
    }
    ((SayLineFn)SITE(SAY_LINE))(say, id, n);
    OpenChoices((char *)say, MH_HINT_BYTES);
    ++B200MailHint_Status.open;
}

// ================================================================ plan and apply
// Writes n bytes of code. Returns whether the bytes were written (nothing is written when the page cannot be made
// writable); *restored says whether the page's protection was put back afterwards. A failed restore does not undo
// the write: the bytes are in the game's code and are counted as such.
static bool WriteCode(unsigned va, const unsigned char *bytes, unsigned n, bool *restored) {
    *restored = true;
    DWORD old = 0;
    if (!VirtualProtect((void *)va, n, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < n; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    *restored = VirtualProtect((void *)va, n, old, &ignored) != FALSE;
    FlushInstructionCache(GetCurrentProcess(), (void *)va, n);
    return true;
}

struct HookWrite { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
struct Plan { HookWrite writes[2]; unsigned count; };

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(MH_CALL_HOOKS) / sizeof(MH_CALL_HOOKS[0]); ++h) {
        const MhCallHook &hook = MH_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void *handler = hook.kind == 'k' ? (void *)&KeepFocus : hook.kind == 's' ? (void *)&SayHint : 0;
        if (!handler || plan.count >= 2 || CallTarget(site) != Sites[hook.function]) return false;
        HookWrite &w = plan.writes[plan.count++];
        w.va = site;
        w.bytes[0] = 0xE8;
        *(int *)(w.bytes + 1) = (int)((unsigned)handler - (site + 5));
    }
    return plan.count == 2;
}

// All or nothing: when a hook cannot be written, every hook written before it is taken back. The status always says
// what is in the game's code: a hook's bit stays set only while its bytes are there.
static bool Apply(Plan &plan) {
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < 5; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        bool restored = true;
        bool written = WriteCode(w.va, w.bytes, 5, &restored);
        if (!restored) B200MailHint_Status.protectMask |= 1u << i;
        if (!written) {
            for (unsigned j = i; j-- > 0;) {
                bool back = true;
                if (WriteCode(plan.writes[j].va, plan.writes[j].original, 5, &back))
                    B200MailHint_Status.writeMask &= ~(1u << j);
                if (!back) B200MailHint_Status.protectMask |= 1u << j;
            }
            return false;
        }
        B200MailHint_Status.writeMask |= 1u << i;
    }
    return true;
}

static int BuildPlan(Plan &plan) {
    plan.count = 0;
    if (!Resolve()) return -1;
    gCheckClick = SITE(CHECK_CLICK);
    if (!PlanHooks(plan)) return -1;
    return 1;
}

// Called once by vf2outfits_b200.dll, on the game's thread, before the game loop starts. 1: installed.
extern "C" __declspec(dllexport) int __cdecl B200MailHint_Startup() {
    static bool started = false;
    if (started) return B200MailHint_Status.installed ? 1 : 0;
    started = true;
    static Plan plan;
    if (BuildPlan(plan) <= 0) return 0;
    B200MailHint_Status.resolved = 1;
    if (Apply(plan)) B200MailHint_Status.installed = 1;
    return B200MailHint_Status.installed ? 1 : 0;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(instance);
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200MAILHINT_TEST
// Plans without writing. out: [status, count, then per write: va, the handler it calls]. sites: every derived site.
extern "C" __declspec(dllexport) int __cdecl B200MailHint_TestPlan(unsigned *out, unsigned *sites) {
    static Plan plan;
    int built = BuildPlan(plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 2] = plan.writes[i].va;
        out[3 + i * 2] = plan.writes[i].va + 5 + *(const unsigned *)(plan.writes[i].bytes + 1);
    }
    for (unsigned i = 0; i < MH_SITE_COUNT; ++i) sites[i] = Sites[i];
    return built;
}
// The selection the thunk kept at the last click (-1: none).
extern "C" __declspec(dllexport) int __cdecl B200MailHint_TestKept() { return gClickFocus; }
// OpenChoices on a caller's text.
extern "C" __declspec(dllexport) void __cdecl B200MailHint_TestOpen(char *text, unsigned cap) {
    OpenChoices(text, cap);
}
#endif
