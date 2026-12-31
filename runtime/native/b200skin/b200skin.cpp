// vf2skin_b200.dll -- "Skin Tones", the companion DLL for the B200 Virtual Families 2 executable. One feature, one
// DLL: nothing else is installed here. docs/SKIN_TONES.md is the whole design; runtime/tools/gen_b200_skin_sites.py
// proves every site, runtime/tools/gen_b200_skin_masks.py makes the masks. It is the Virtual Families 1 patcher's
// vf1skin.dll (the same method, file and rules) on Virtual Families 2.
//
// WHAT IT DOES (the owner's decisions, 2026-11-26 and 2026-12-04). Every family member has a skin tone: one of
// eleven, Default/Base Game (the game's own skin, first on the scale), then Porcelain ... Ebony light to dark. All bare skin is drawn in it -- the house (walking,
// actions, sitting, the Holiday outfits too), the portraits (Details, Adoption, the marriage proposal: the big heads
// and big bodies), the event pop-up's and the main screen's portrait, the Family Tree (and Revive's revived family
// members under the current spouse), the menu's family -- and each baby a mother holds is drawn in that baby's own
// tone (twins and triplets each in theirs).
//
// WHO GETS WHICH TONE. Founders, arrivals, candidates and everybody already in a family when the setting is first on
// get a random tone of the eleven, from this DLL's own generator (never the game's rand(), so the game's own events
// never shift); with the patcher's Preferred skin tone (vf2skin_preferred.txt beside this DLL, 1..10 or 15, the owner,
// 2026-11-28) 4 in 5 of them get that tone and the rest one of the other ten.
// A baby's tone is rolled ONCE, at the conception (CVillager::Impregnate makes the babies' records at once, hidden in
// the reserved slots), on RANKS (Default/Base Game 1, Porcelain 2 ... Ebony 11): 95% the parents' average rank +
// rand(3) - 1, held to 1..11; 5% any of the eleven (the Virtual Villagers patcher's rule). With Random Inheritance
// (vf2skin_random_inheritance.txt, the chance 1..100, the owner, 2026-12-04) that share of babies get any of the
// eleven instead. A parent with no tone counts as the other parent. Nothing depends on sex. A copy the game makes of someone (Next Generation's adult heir) has their tone.
//
// TWINS AND TRIPLETS (the owner, 2026-12-08: "twins and triplets can get either the same skin tone, inherit from
// parents or random skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3
// OUTCOMES", "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100"; the Virtual Villagers
// patcher's skin_tone_twins.h): vf2skin_twins.txt beside this DLL holds three weights "<same> <inherit> <random>",
// 0..100 each (missing or unreadable: 100 0 0, the rule before). Each multiple birth rolls ONE outcome at the
// conception, each outcome's chance its weight over the sum (all three 0: Same tone): Same tone (the extra babies copy
// the first baby), Each inherits from the parents (each extra baby rolls by the baby rule) or Each random (EVERY baby
// any of the eleven, the first one too, as Virtual Families 1). For Same tone and Each inherits the first baby rolls by
// the baby rule. The outcome is kept in the file with each baby from the conception (MarkTwins), so the Family History's
// Birth record names it after a load too.
//
// RANDOM NEW PEOPLE (the owner, 2026-12-07/08: random villagers, "random adoptions (all ways, events, buying it in the
// cheat menu etc!!!!)", "and marriage propsals too"): the game makes every brand-new random person through the
// three-argument CVillagerManager::SpawnSpecificPeep (runtime/b200_skin_spawn_sites.py: the Adoption Certificate's
// candidate and its Try Again, the marriage proposal's suitor and its Reject, The Little Visitor 1 and 2, Adoption
// Services, Revive). Its one call is retargeted: the new person gets a random tone the moment they are made (RandomTone),
// so the certificate and the proposal show it, every re-roll rolls again, and the tone stays theirs through Accept's
// typed name, a last name and a suitor's flipped sex. The visiting workers (the Maid, the Gardener and the others
// CVillagerManager::SpawnTempWorkersDoing makes, slots 1Eh..24h) are random new people too: SpawnTempWorkersDoing's
// CVillager::Init call (runtime/b200_staff_sites.py, the Last Names DLL's site, chained) counts each visit, and each
// one gets a random tone rolled from the visit's own record (WorkerToneOf: slot, sex, whole name), the same after a
// save and load, new each visit (they are never in the family or the file).
//
// THE FILE. The tones are never in the save. They live beside each save FILE, in the Up to 28 Children file's layout
// (b200kids.cpp), written right after theGameState::Save (temp file, then replace), rotated with the save (N ->
// N+20), naming the FNV-1a 64 hash and size of the save it was written with:
//
//   <save folder>\Virtual Families 2 Patcher Data\Skin Tones\<save file>.dat
//
// or, once the player moved it, the same name in the save's own Virtual Families 2 Patcher\Save <S>\Data\Skin Tones
// (SidecarPath asks the one native router, ../common/save_layout.h).
//
// One entry per person, the Virtual Villagers patcher's two bytes (value: 0 none, 1..10 the tone, 15 Default/Base Game
// chosen; birth: the tone they were born with or first given), keyed by the villager slot + sex + name (a rename
// follows the game's CFamilyTree::ChangeName), with up to two Family Tree places (generation, place). The patcher's
// Skin Tones window (src/vf2_skin_tones.py) edits the same file while the game is closed. A file that does not
// validate is set aside (".unreadable-<k>.dat"), never overwritten or deleted; a file another program holds open is
// left exactly as it is (and nothing is toned or written for that save this session).
//
// HOW IT DRAWS. Each sheet of people is ONE picture the game keeps in memory for everybody; every draw of a cell ends
// in ldwGameWindowImpl::BlitRectWithAlpha. While a toned person is drawn, a blit from a sheet of people is given a
// kept copy of that ONE ROW of the sheet (one head, one outfit) with the skin recoloured (the Virtual Villagers
// patcher's final method, number for number, src/vf2_skin_art.py: the tone's hue and chroma in OKLCh, the art's own
// shading kept as lightness offsets from the row's middle skin, the sheen on its lit half, never ashy), made the
// first time it is needed; the rectangle moves up to the copy's only row. A Holiday outfit's frame is its
// own one-cell picture: the copy is of that picture. At most 96 MB of copies are kept (least recently used go
// first). The game's own surfaces, its files, and every draw of someone with no tone are never touched.
//
// What is skin comes from a mask picture per sheet ("Skin Masks\<sheet>.png" beside this DLL, and "Skin
// Masks\Holiday\..." for the Holiday outfits: 1-bit pictures, white where the picture has bare skin; they hold no
// game art. An 8-bit grey mask is a soft one: each pixel gets that share of the tone over the game's own colour). A mask is used only when the player's file is the very file it was made from (size and FNV-1a 64,
// skin_masks.h) and the mask is that picture's size; any other picture is drawn as the game draws it.
//
// The B200 executable is RELOCATED (DYNAMICBASE) and each matrix variant links to different addresses, so this DLL
// holds NO game address: b200skin_sites.h (generated and proved by runtime/tools/gen_b200_skin_sites.py) holds pinned
// runs of the B209 core variant with wildcards; Resolve() finds every run in the live image exactly once and derives
// each address from where they were found. The executable's loader (the dormant .vf2skin byte, from B210) loads
// this DLL right after the Family History DLL (it does not need it) and calls B200Skin_Startup() once: setting -> resolve -> plan -> apply, all or
// nothing. Every buffer of code this DLL writes or runs is VirtualProtect-ed PAGE_EXECUTE_READWRITE.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <intrin.h>
#include <math.h>

#include "b200skin_sites.h"
#include "../common/save_layout.h"   // where a save's file is read and written (the one native router)
#include "../shared/baby_alike.h"
#include "b200skin_spawn.h"
#include "../b200lastnames/b200lastnames_staff.h"     // the visiting workers' site (runtime/b200_staff_sites.py)      // the random new people's site (runtime/b200_skin_spawn_sites.py)
#include "skin_masks.h"
#include "skin_tables.h"

static unsigned Sites[SKIN_SITE_COUNT];
#define SITE(name) (Sites[SKIN_SITE_##name])

enum { TONE_NONE = 0, TONE_DEFAULT = 15 };

struct SkinStatus {
    unsigned magic, version;
    unsigned requested;  // the setting is on
    unsigned resolved;   // every pin matched and the plan was made
    unsigned installed;  // every hook is in
    unsigned entries;    // people held now
    unsigned sheets;     // pictures whose mask is in use
    unsigned refused;    // pictures whose file or mask did not match (drawn as the game draws them)
    unsigned rows;       // recoloured rows kept now
    unsigned bytes;      // their pixels' bytes
    unsigned swapped;    // blits given a recoloured row
    unsigned made;       // rows recoloured so far
    unsigned lastLoad;   // 0 none, 1 the save's own file, 2 the backup's, 3 another save of this family, 4 no file
                         // (everybody given a tone), 5 moved aside, 6 shut (left as it is), 7 damaged, not moved
    unsigned lastSave;   // 0 none, 1 written, 2 nothing to write, 3 write failed, 4 shut or not movable: nothing
    unsigned babies;     // babies given a tone this session
    unsigned writeMask;  // bit w: write w of the plan is live
    unsigned preferred;  // the Preferred skin tone setting: 0 none, 1..10 or 15
    unsigned randomPercent;  // Random Inheritance's chance: 0 off, 1..100 (status version 3)
    unsigned spawnHooked;    // 1 when the random new people's call is hooked (status version 4)
    unsigned randomPeople;   // random new people given a tone the moment they were made, this session
    unsigned twins[3];       // the Twins and triplets weights: Same tone, Each inherits, Each random (0..100)
    unsigned twinBirths;     // multiple births given their tones this session
    unsigned staffHooked;    // 1 when the visiting workers' call is hooked (the Maid, the Gardener ...)
    unsigned staffPeople;    // visiting workers made this session (each toned from their record)
};
extern "C" __declspec(dllexport) volatile SkinStatus B200Skin_Status = { SKIN_STATUS_MAGIC, 4u, 0, 0, 0, 0, 0, 0, 0,
                                                                          0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                                                                          { 100u, 0, 0 }, 0, 0, 0 };

static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];      // this DLL's folder, with the closing backslash
static wchar_t GameFolder[MAX_PATH];  // the game's folder (the executable's), with the closing backslash

// ================================================================ small helpers (no C runtime)
static void Copy(void *dst, const void *src, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    const volatile unsigned char *s = (const volatile unsigned char *)src;
    for (unsigned i = 0; i < n; ++i) d[i] = s[i];
}

static void Zero(void *dst, unsigned n) {
    volatile unsigned char *d = (volatile unsigned char *)dst;
    for (unsigned i = 0; i < n; ++i) d[i] = 0;
}

static unsigned Length(const char *s) { unsigned n = 0; while (s && s[n]) ++n; return n; }

static bool NameEquals(const char *a, const char *b) {
    for (unsigned i = 0; i < SKIN_VILLAGER_NAME_LEN; ++i) {
        if (a[i] != b[i]) return false;
        if (!a[i]) return true;
    }
    return true;
}

static void CopyName(char *out, const char *name) {     // strncpy(out, name, 25) and a closing NUL
    unsigned i = 0;
    for (; i < SKIN_VILLAGER_NAME_LEN && name[i]; ++i) out[i] = name[i];
    for (; i <= SKIN_VILLAGER_NAME_LEN; ++i) out[i] = 0;
}

static int I32(const unsigned char *p, unsigned off) { return *(const int *)(p + off); }

static void Append(wchar_t *out, unsigned cap, const wchar_t *a, const wchar_t *b = 0, const wchar_t *c = 0) {
    unsigned n = 0;
    const wchar_t *parts[3] = { a, b, c };
    for (unsigned k = 0; k < 3; ++k)
        for (const wchar_t *p = parts[k]; p && *p && n + 1 < cap; ++p) out[n++] = *p;
    out[n] = 0;
}

// ---------------------------------------------------------------- the DLL's own log (vf2skin.log beside it)
static bool LogStarted;
// fmt: %u = a, then b; %s = text.
static void Log(const char *fmt, unsigned a = 0, unsigned b = 0, const char *text = 0) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"vf2skin.log");
    char line[800];
    unsigned len = 0, which = 0;
    for (const char *f = fmt; *f && len + 14 < sizeof(line); ++f) {
        if (f[0] == '%' && f[1] == 's') {
            for (const char *t = text; t && *t && len + 3 < sizeof(line); ++t) line[len++] = *t;
            ++f;
        } else if (f[0] == '%' && f[1] == 'u') {
            char d[12];
            unsigned k = 0, v = which++ ? b : a;
            do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v && k < 11);
            while (k) line[len++] = d[--k];
            ++f;
        } else {
            line[len++] = *f;
        }
    }
    line[len++] = '\r';
    line[len++] = '\n';
    HANDLE h = CreateFileW(path, LogStarted ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, 0,
                           LogStarted ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    LogStarted = true;
    DWORD written = 0;
    WriteFile(h, line, len, &written, 0);
    CloseHandle(h);
}

// ================================================================ resolver (Family History's, b200history.cpp)
struct ImageRange { unsigned base, size; };
static const unsigned kMaxRanges = 24;
static unsigned ImageBase, ImageSize;
static ImageRange Code[kMaxRanges];
static unsigned CodeCount;

static unsigned ExecutableSections() {
    HMODULE exe = GetModuleHandleW(0);
    CodeCount = 0;
    if (!exe) return 0;
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)exe;
    const IMAGE_NT_HEADERS32 *nt = (const IMAGE_NT_HEADERS32 *)((const unsigned char *)exe + dos->e_lfanew);
    const IMAGE_SECTION_HEADER *s = IMAGE_FIRST_SECTION(nt);
    ImageBase = (unsigned)exe;
    ImageSize = nt->OptionalHeader.SizeOfImage;
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        unsigned size = s[i].Misc.VirtualSize ? s[i].Misc.VirtualSize : s[i].SizeOfRawData;
        if ((s[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) && CodeCount < kMaxRanges) {
            Code[CodeCount].base = (unsigned)exe + s[i].VirtualAddress;
            Code[CodeCount].size = size;
            ++CodeCount;
        }
    }
    return (unsigned)exe;
}

static bool InImage(unsigned va) { return va >= ImageBase && va - ImageBase < ImageSize; }

#ifdef B200SKIN_TEST
__declspec(noinline)
#endif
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

static bool Inside(unsigned va, unsigned len) {
    for (unsigned r = 0; r < CodeCount; ++r)
        if (va >= Code[r].base && va + len <= Code[r].base + Code[r].size) return true;
    return false;
}

static bool CallTarget(unsigned at, unsigned *target) {
    if (!Inside(at, 5) || *(const unsigned char *)at != 0xE8) return false;
    *target = at + 5 + *(const unsigned *)(at + 1);
    return true;
}

// A call to `target` reaches `function`: it is the function, or a thunk or small wrapper that calls or jumps to it
// within its first 40h bytes (gen_b200_skin_sites.reaches; the B209 jmp thunk, Cheat Upgrades' pregnancy wrapper).
// The wrapper's bytes are walked as the prover walks them: a `call` / `jmp rel32` is E8 / E9, the scan stops at a
// ret or int3 byte that starts an instruction it recognises (push [esp+n], call, jmp, ret, test, je, mov reg, reg, and, int3).
static bool Reaches(unsigned target, unsigned function) {
    if (target == function) return true;
    if (!Inside(target, 0x40)) return false;
    const unsigned char *p = (const unsigned char *)target;
    for (unsigned k = 0; k + 5 <= 0x40;) {
        unsigned char op = p[k];
        if (op == 0xE8 || op == 0xE9) {
            if (target + k + 5 + *(const unsigned *)(p + k + 1) == function) return true;
            k += 5;
        } else if (op == 0xFF && p[k + 1] == 0x74 && p[k + 2] == 0x24) {
            k += 4;                                            // push dword ptr [esp + n]
        } else if (op == 0x84 && p[k + 1] == 0xC0) {
            k += 2;                                            // test al, al
        } else if (op == 0x8B && p[k + 1] >= 0xC0) {
            k += 2;                                            // mov reg, reg (one pregnancy per house, since B213)
        } else if (op == 0x74 || op == 0x75) {
            k += 2;                                            // je / jne short
        } else if (op == 0x81 && p[k + 1] == 0x25) {
            k += 10;                                           // and dword ptr [abs], imm32
        } else {
            return false;                                      // ret, int3 or anything else: not reached
        }
    }
    return false;
}

static const unsigned kPinCount = sizeof(SKIN_PINS) / sizeof(SKIN_PINS[0]);
static unsigned PinAt[kPinCount];

static bool Resolve() {
    if (!ExecutableSections() || !CodeCount) return false;
    bool done[kPinCount];
    for (unsigned i = 0; i < kPinCount; ++i) { PinAt[i] = 0; done[i] = false; }
    for (unsigned i = 0; i < kPinCount; ++i) {
        const SkinPin &pin = SKIN_PINS[i];
        if (pin.parent >= 0 || pin.alt_of >= 0) continue;
        unsigned hits = 0, at = 0;
        for (unsigned r = 0; r < CodeCount && hits < 2; ++r) {
            unsigned h = 0;
            unsigned found = ScanPattern((const unsigned char *)Code[r].base, Code[r].size, pin.bytes, pin.mask,
                                         pin.len, &h);
            if (h) { if (!hits) at = found; hits += h; }
        }
        if (hits != 1) { Log("a pin was not found exactly once"); return false; }
        PinAt[i] = at;
        done[i] = true;
    }
    // A pin found through a call: its own bytes, or one of its alternatives' (another compiler's build of the same
    // function, gen_b200_skin_sites.locate); exactly one of them matches. The one that matched holds the address,
    // the others stay 0 and give no derivation.
    for (unsigned pass = 0; pass < kPinCount; ++pass) {
        for (unsigned i = 0; i < kPinCount; ++i) {
            const SkinPin &pin = SKIN_PINS[i];
            if (pin.parent < 0 || pin.alt_of >= 0 || done[i] || !PinAt[pin.parent]) continue;
            unsigned target = 0;
            if (!CallTarget(PinAt[pin.parent] + pin.call_offset, &target)) { Log("a pin's parent has no call there"); return false; }
            unsigned matched = 0, which = 0;
            for (unsigned j = 0; j < kPinCount; ++j) {
                const SkinPin &cand = SKIN_PINS[j];
                if (j != i && cand.alt_of != (int)i) continue;
                if (!Inside(target, cand.len)) continue;
                bool same = true;
                for (unsigned k = 0; k < cand.len && same; ++k)
                    if (!cand.mask[k] && ((const unsigned char *)target)[k] != cand.bytes[k]) same = false;
                if (same) { ++matched; which = j; }
            }
            if (matched != 1) {
                Log(matched ? "more than one alternative matches a call target" : "a call target's bytes differ");
                return false;
            }
            PinAt[which] = target;
            done[i] = true;
        }
    }
    for (unsigned i = 0; i < kPinCount; ++i)
        if (SKIN_PINS[i].alt_of < 0 && !done[i]) { Log("a pin never resolved"); return false; }
    bool have[SKIN_SITE_COUNT];
    for (unsigned i = 0; i < SKIN_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(SKIN_EVIDENCE) / sizeof(SKIN_EVIDENCE[0]); ++e) {
        const SkinEvidence &ev = SKIN_EVIDENCE[e];
        if (!PinAt[ev.pin]) continue;                  // the one of a pin and its alternatives that did not match
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : *(const unsigned *)at;
        if (have[ev.site] && Sites[ev.site] != v) { Log("two derivations of a site disagree"); return false; }
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < SKIN_SITE_COUNT; ++i) if (!have[i]) { Log("a site is underived"); return false; }
    for (unsigned c = 0; c < sizeof(SKIN_CALLS) / sizeof(SKIN_CALLS[0]); ++c) {
        const SkinCall &call = SKIN_CALLS[c];
        unsigned target = 0;
        if (!PinAt[call.pin]) continue;
        if (!CallTarget(PinAt[call.pin] + call.offset, &target)) { Log("a call is not a call"); return false; }
        if (target != Sites[call.function]) { Log("a call targets another function"); return false; }
    }
    // the globals this DLL reads are the executable's own memory
    if (!InImage(SITE(FAMILY_TREE)) || !InImage(SITE(VILLAGER_MANAGER)) || !InImage(SITE(GAME_STATE_INSTANCE)) ||
        !InImage(SITE(GS_VTABLE)) || !InImage(SITE(IMAGE_TABLE)) || !InImage(SITE(IMAGE_TABLE_END) - 1) ||
        !InImage(SITE(HOL_FRAME_IDS)) || !InImage(SITE(HOL_DETAIL_IDS)) || SITE(IMAGE_TABLE) >= SITE(IMAGE_TABLE_END) ||
        (SITE(IMAGE_TABLE_END) - SITE(IMAGE_TABLE)) % SKIN_IMAGE_ENTRY_SIZE) {
        Log("a global lies outside the executable");
        return false;
    }
    const unsigned *roles = (const unsigned *)SITE(HOL_ROLE_FRAMES), *offsets = (const unsigned *)SITE(HOL_ROLE_OFFSETS);
    if (roles[0] != 32 || roles[1] != 15 || roles[2] != 9 || offsets[0] != 0 || offsets[1] != 32 || offsets[2] != 47) {
        Log("the Holiday helper's tables differ");
        return false;
    }
    return true;
}

// ================================================================ the game
static unsigned char *Manager() { return (unsigned char *)SITE(VILLAGER_MANAGER); }
static unsigned char *Tree() { return (unsigned char *)SITE(FAMILY_TREE); }
static unsigned char *GameState() { return *(unsigned char **)SITE(GAME_STATE_INSTANCE); }

static unsigned char *Villager(int slot) {
    if (slot < 0 || slot >= (int)SKIN_HOUSEHOLD_SLOTS) return 0;
    return Manager() + SKIN_VILLAGER_ARRAY_OFFSET + (unsigned)slot * SKIN_VILLAGER_STRIDE;
}

static int SlotOf(const void *villager) {
    if (!villager) return -1;
    unsigned off = (unsigned)villager - (unsigned)(Manager() + SKIN_VILLAGER_ARRAY_OFFSET);
    if (off % SKIN_VILLAGER_STRIDE || off / SKIN_VILLAGER_STRIDE >= SKIN_HOUSEHOLD_SLOTS) return -1;
    return (int)(off / SKIN_VILLAGER_STRIDE);
}

// The visiting workers (CVillagerManager::SpawnTempWorkersDoing, runtime/b200_staff_sites.py): villager slots 1Eh..24h
// after the household's thirty (the Maid 23h, the Gardener 24h); never in the family, the Family Tree or the file.
enum { SKIN_WORKER_FIRST = 0x1E, SKIN_WORKER_COUNT = 7 };
static unsigned char *Worker(int slot) {
    if (slot < SKIN_WORKER_FIRST || slot >= SKIN_WORKER_FIRST + SKIN_WORKER_COUNT) return 0;
    return Manager() + SKIN_VILLAGER_ARRAY_OFFSET + (unsigned)slot * SKIN_VILLAGER_STRIDE;
}
static int WorkerSlotOf(const void *villager) {
    if (!villager) return -1;
    unsigned off = (unsigned)villager - (unsigned)(Manager() + SKIN_VILLAGER_ARRAY_OFFSET);
    if (off % SKIN_VILLAGER_STRIDE) return -1;
    int slot = (int)(off / SKIN_VILLAGER_STRIDE);
    return Worker(slot) ? slot : -1;
}

static bool Reserved(int slot) {      // a baby she holds already has its record (made active at the birth)
    const unsigned char *gs = GameState();
    for (int k = 0; gs && k < 3; ++k)
        if (I32(gs, SKIN_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k) == slot) return true;
    return false;
}

static bool Exists(int slot) {
    const unsigned char *v = Villager(slot);
    return v && (v[SKIN_VILLAGER_ACTIVE] || Reserved(slot)) && v[SKIN_VILLAGER_NAME] != 0;
}

static int Generations() {
    int g = I32(Tree(), SKIN_TREE_GENERATIONS_FIELD);
    return g < 0 || g > (int)SKIN_TREE_GENERATIONS ? 0 : g;
}

static unsigned char *Record(int gen) {
    if (gen < 1 || gen > Generations()) return 0;
    return Tree() + (unsigned)gen * SKIN_FAMILY_RECORD_SIZE - SKIN_FAMILY_RECORD_BASE;
}

enum { PLACES = 2 + (int)SKIN_TREE_CHILDREN };      // 0 parent 1, 1 parent 2, 2..7 the six children
static unsigned char *Peep(unsigned char *rec, int place) {
    if (place == 0) return rec + SKIN_RECORD_PARENT1;
    if (place == 1) return rec + SKIN_RECORD_PARENT2;
    return rec + SKIN_RECORD_CHILDREN + (unsigned)(place - 2) * SKIN_PEEP_RECORD_SIZE;
}

static int PlaceCount(const unsigned char *rec) {
    int n = I32(rec, SKIN_RECORD_CHILD_COUNT);
    return 2 + (n < 0 ? 0 : n > (int)SKIN_TREE_CHILDREN ? (int)SKIN_TREE_CHILDREN : n);
}

// A tree entry's generation and place from its address (the tree is one static array).
static bool PlaceOf(const unsigned char *peep, int *gen, int *place) {
    unsigned off = (unsigned)peep - (unsigned)Tree();
    if ((unsigned)peep < (unsigned)Tree() || off < SKIN_RECORD_PARENT1) return false;
    int g = (int)((off + SKIN_FAMILY_RECORD_BASE) / SKIN_FAMILY_RECORD_SIZE);
    if (g < 1 || g > (int)SKIN_TREE_GENERATIONS) return false;
    unsigned in = off + SKIN_FAMILY_RECORD_BASE - (unsigned)g * SKIN_FAMILY_RECORD_SIZE;
    int p = -1;
    if (in == SKIN_RECORD_PARENT1) p = 0;
    else if (in == SKIN_RECORD_PARENT2) p = 1;
    else if (in >= SKIN_RECORD_CHILDREN && (in - SKIN_RECORD_CHILDREN) % SKIN_PEEP_RECORD_SIZE == 0
             && (in - SKIN_RECORD_CHILDREN) / SKIN_PEEP_RECORD_SIZE < SKIN_TREE_CHILDREN)
        p = 2 + (int)((in - SKIN_RECORD_CHILDREN) / SKIN_PEEP_RECORD_SIZE);
    if (p < 0) return false;
    *gen = g;
    *place = p;
    return true;
}

// ================================================================ the DLL's own random numbers
static unsigned RandomState;
static void Seed() {
    LARGE_INTEGER c;
    QueryPerformanceCounter(&c);
    RandomState = c.LowPart ^ (c.HighPart * 0x9E3779B9u) ^ GetTickCount() ^ (GetCurrentProcessId() << 16);
    if (!RandomState) RandomState = 0x2545F491u;
}
static unsigned Random(unsigned n) {        // xorshift32, 0..n-1
    unsigned x = RandomState;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    RandomState = x;
    return (unsigned)(((unsigned long long)x * n) >> 32);
}

// THE SCALE (the owner, 2026-12-04: "Game default's skin tone is considered a tone ... it can be inherited by villagers
// too.", "i think default should be skin tone 1, then porcelain etc."; the Virtual Villagers patcher's
// skin_tone_rules.h): Default/Base Game (15) is rank 1, then tone n is rank n + 1. src/vf2_skin_tones.py has the same
// rules (rank, tone_at, random_tone, inherit, newborn).
enum { SKIN_SCALE = SKIN_TONE_COUNT + 1 };
static bool IsTone(int tone) { return (tone >= 1 && tone <= SKIN_TONE_COUNT) || tone == TONE_DEFAULT; }
static int Rank(int tone) { return tone == TONE_DEFAULT ? 1 : tone >= 1 && tone <= SKIN_TONE_COUNT ? tone + 1 : 0; }
static int ToneAt(int rank) {
    rank = rank < 1 ? 1 : rank > SKIN_SCALE ? SKIN_SCALE : rank;
    return rank == 1 ? TONE_DEFAULT : rank - 1;
}

// The patcher's "Preferred skin tone" (vf2skin_preferred.txt beside this DLL, "0".."10" or "15", the owner, 2026-11-28;
// the Virtual Villagers patcher's rule, src/vf2_skin_tones.py random_tone): 0 no preference (each of the eleven as
// likely), else a tone. With one, 80 in 100 randomly made family members get it and the other 20 one of the OTHER ten
// (never the preferred one), so exactly 4 in 5 have it. Babies inherit (Newborn, below), whatever the preference.
static int PreferredTone;
enum { PREFERRED_IN = 80, PREFERRED_OF = 100 };

static int RandomTone() {
    const int want = Rank(PreferredTone);
    if (!want) return ToneAt((int)Random(SKIN_SCALE) + 1);
    if (Random(PREFERRED_OF) < PREFERRED_IN) return PreferredTone;
    const int other = (int)Random(SKIN_SCALE - 1) + 1;            // one of the other ten
    return ToneAt(other >= want ? other + 1 : other);
}

// The Virtual Villagers patcher's rule (skin_tone_rules.h vvfp_skin_tone_inherit), on ranks: `father`, `mother` tones
// (1..10 or 15), anything else for not known.
static int Inherit(int father, int mother) {
    father = Rank(father);
    mother = Rank(mother);
    unsigned r100 = Random(100), r3 = Random(3), rn = Random(SKIN_SCALE);
    if (r100 < 5 || (!father && !mother)) return ToneAt((int)rn + 1);
    if (!father) father = mother;
    if (!mother) mother = father;
    return ToneAt((father + mother) / 2 + (int)r3 - 1);
}

// RANDOM INHERITANCE (the owner, 2026-12-04; vf2skin_random_inheritance.txt beside this DLL, "0".."100"; missing or
// 0: off): that share of babies get any of the eleven, each as likely; the rest the head rule (Inherit).
static unsigned RandomPercent;

static int Newborn(int father, int mother) {
    if (RandomPercent && Random(100) < RandomPercent) return ToneAt((int)Random(SKIN_SCALE) + 1);
    return Inherit(father, mother);
}

// TWINS AND TRIPLETS (the header's rule; the Virtual Villagers patcher's skin_tone_twins.h, src/vf2_skin_tones.py
// twins_outcome): the weights of Same tone, Each inherits from the parents and Each random, 0..100 each.
enum { TWINS_SAME = 1, TWINS_INHERIT = 2, TWINS_RANDOM = 3, TWINS_MAX = 100 };
static unsigned TwinsWeight[3] = { TWINS_MAX, 0, 0 };

// A multiple birth's one outcome: each one's chance its weight over the sum of the three; all three 0: Same tone.
static int TwinsOutcome() {
    const unsigned sum = TwinsWeight[0] + TwinsWeight[1] + TwinsWeight[2];
    if (!sum) return TWINS_SAME;
    const unsigned roll = Random(sum);
    if (roll < TwinsWeight[0]) return TWINS_SAME;
    return roll < TwinsWeight[0] + TwinsWeight[1] ? TWINS_INHERIT : TWINS_RANDOM;
}

// A second or third baby's tone by the birth's outcome (`first` the first baby's).
static int ExtraBaby(int outcome, int first, int father, int mother) {
    if (outcome == TWINS_INHERIT) return Newborn(father, mother);
    if (outcome == TWINS_RANDOM) return ToneAt((int)Random(SKIN_SCALE) + 1);
    return first;
}

// ================================================================ the people
// One entry, exactly as the file holds it (src/vf2_skin_tones.py ENTRY is the same table).
struct Entry {
    int slot;              // the villager slot while they are in the house, else -1
    int gender;            // 0 male, 1 female
    char name[26];         // the stored name (25 bytes) and a NUL
    unsigned char tone;    // 0 none, 1..10, 15 Default/Base Game
    unsigned char birth;   // the tone they were born with or first given (0 none)
    int head, body;        // as last seen
    int gen[2], place[2];  // their Family Tree places (generation 0: none)
    unsigned person;       // the same person (a copy the game made of them shares it)
};
enum { kEntry = 64, kMaxEntries = 400 };
typedef char EntrySizeCheck[sizeof(Entry) == kEntry ? 1 : -1];

static Entry Entries[kMaxEntries];
static unsigned EntryCount;
static unsigned NextPerson = 1;
static int SlotEntry[SKIN_HOUSEHOLD_SLOTS];       // index + 1 into Entries of each slot's person, 0 for none
static bool Suspended;                            // the save's file is shut: nothing toned, nothing written
// A slot whose person the game made as a random new person (SpawnHook) and gave their tone then: they keep it while
// they are a candidate (inactive) and through Accept's typed name, a last name or a suitor's flipped sex.
static bool Spawned[SKIN_HOUSEHOLD_SLOTS];
// The Twins and triplets outcome that gave the baby in this slot its tone this session (0: none, or a single birth),
// for the Family History DLL's Birth record (B200Skin_TwinsOutcome).
static unsigned char BabyOutcome[SKIN_HOUSEHOLD_SLOTS];
// An event's conception announced by B200Skin_EventConceptionBegin, just before the effect's Impregnate: the carrier's
// slot (-1: none announced), the partner's, and the Twins and triplets outcome rolled for it; or, when the carrier was
// already expecting at the Begin (PendingExpecting; nothing announced), her slot, so the after-call leaves her babies
// alone. Forgotten by B200Skin_EventConception (whether the conception happened or not), by the next conception
// through a retargeted call, by the next Begin, and with the entries (a load).
static int PendingMother = -1, PendingPartner = -1, PendingOutcome;
static bool PendingExpecting;
static void ForgetPending() {
    PendingMother = PendingPartner = -1;
    PendingOutcome = 0;
    PendingExpecting = false;
}

static void ClearEntries() {
    EntryCount = 0;
    ForgetPending();
    for (unsigned s = 0; s < SKIN_HOUSEHOLD_SLOTS; ++s) { SlotEntry[s] = 0; Spawned[s] = false; BabyOutcome[s] = 0; }
    B200Skin_Status.entries = 0;
}

static bool IsVillager(const Entry &e, const unsigned char *v) {
    return e.gender == I32(v, SKIN_VILLAGER_GENDER) && NameEquals(e.name, (const char *)(v + SKIN_VILLAGER_NAME));
}

static bool IsPeep(const Entry &e, const unsigned char *peep) {
    return peep[SKIN_PEEP_VALID] && e.gender == I32(peep, SKIN_PEEP_GENDER) && NameEquals(e.name, (const char *)peep);
}

static bool HasPlace(const Entry &e, int gen, int place) {
    return (e.gen[0] == gen && e.place[0] == place) || (e.gen[1] == gen && e.place[1] == place);
}

static void AddPlace(Entry &e, int gen, int place) {
    if (HasPlace(e, gen, place)) return;
    int k = e.gen[0] == 0 ? 0 : 1;
    e.gen[k] = gen;
    e.place[k] = place;
}

// A twin's or triplet's Twins and triplets outcome (1..3), kept in the file with the baby from the conception so the
// birth is logged with it after a load too: the second tree place's place number while that place has no generation
// (generation 0 is "no place"; place 1..3 is valid there for every reader of the file, an older DLL included, and no
// place lookup ever asks for generation 0). The baby's second real tree place, given long after the birth, replaces it.
static void MarkTwins(Entry &e, int outcome) {
    if (!e.gen[1] && outcome >= TWINS_SAME && outcome <= TWINS_RANDOM) e.place[1] = outcome;
}
static int TwinsMark(const Entry &e) {
    return !e.gen[1] && e.place[1] >= TWINS_SAME && e.place[1] <= TWINS_RANDOM ? e.place[1] : 0;
}

static Entry *SlotPerson(int slot) {
    const unsigned char *v = Villager(slot);
    if (!v) return 0;
    int i = SlotEntry[slot] - 1;
    if (i >= 0 && (unsigned)i < EntryCount && Entries[i].slot == slot && IsVillager(Entries[i], v)) return &Entries[i];
    SlotEntry[slot] = 0;
    for (unsigned k = 0; k < EntryCount; ++k)
        if (Entries[k].slot == slot && IsVillager(Entries[k], v)) {
            SlotEntry[slot] = (int)k + 1;
            return &Entries[k];
        }
    // A random new person (Spawned): the name or sex the game gave them after they were made (Accept's typed name, a
    // last name, a suitor's flipped sex) -- the slot's entry with their head and body follows it.
    if (Spawned[slot])
        for (unsigned k = 0; k < EntryCount; ++k) {
            Entry &e = Entries[k];
            if (e.slot != slot || e.head != I32(v, SKIN_VILLAGER_HEAD) || e.body != I32(v, SKIN_VILLAGER_BODY)) continue;
            e.gender = I32(v, SKIN_VILLAGER_GENDER);
            CopyName(e.name, (const char *)(v + SKIN_VILLAGER_NAME));
            SlotEntry[slot] = (int)k + 1;
            return &e;
        }
    return 0;
}

static void Reindex() {
    for (unsigned s = 0; s < SKIN_HOUSEHOLD_SLOTS; ++s) SlotEntry[s] = 0;
    B200Skin_Status.entries = EntryCount;
}

static void Remove(unsigned i) {
    for (unsigned k = i; k + 1 < EntryCount; ++k) Entries[k] = Entries[k + 1];
    --EntryCount;
    Reindex();
}

// Room for one more: the first one with no slot and no tree place goes, else the first with no slot.
static Entry *NewEntry() {
    if (EntryCount >= kMaxEntries) {
        unsigned drop = kMaxEntries;
        for (unsigned i = 0; i < EntryCount && drop == kMaxEntries; ++i)
            if (Entries[i].slot < 0 && !Entries[i].gen[0] && !Entries[i].gen[1]) drop = i;
        for (unsigned i = 0; i < EntryCount && drop == kMaxEntries; ++i)
            if (Entries[i].slot < 0) drop = i;
        if (drop == kMaxEntries) return 0;
        Remove(drop);
    }
    Entry &e = Entries[EntryCount++];
    Zero(&e, sizeof e);
    e.slot = -1;
    B200Skin_Status.entries = EntryCount;
    return &e;
}

// Whoever held this slot before is not in it any more (their tree places keep them).
static void Detach(int slot) {
    for (unsigned k = 0; k < EntryCount; ++k)
        if (Entries[k].slot == slot) Entries[k].slot = -1;
    if (slot >= 0 && slot < (int)SKIN_HOUSEHOLD_SLOTS) { SlotEntry[slot] = 0; Spawned[slot] = false; BabyOutcome[slot] = 0; }
}

static Entry *Bind(int slot, int tone, int birth, unsigned person) {
    const unsigned char *v = Villager(slot);
    Detach(slot);
    Entry *e = NewEntry();
    if (!e) return 0;
    e->slot = slot;
    e->gender = I32(v, SKIN_VILLAGER_GENDER);
    CopyName(e->name, (const char *)(v + SKIN_VILLAGER_NAME));
    e->head = I32(v, SKIN_VILLAGER_HEAD);
    e->body = I32(v, SKIN_VILLAGER_BODY);
    e->tone = (unsigned char)tone;
    e->birth = (unsigned char)birth;
    e->person = person ? person : NextPerson++;
    SlotEntry[slot] = (int)(e - Entries) + 1;
    return e;
}

// A parent's tone for the inheritance: 1..10 or 15 (Default/Base Game is a tone on the scale), 0 none yet.
static int KnownTone(const Entry *e) { return e && IsTone(e->tone) ? e->tone : 0; }

// A villager who has no entry yet: a copy the game made of someone keeps their tone; anyone else is given a random
// tone. Babies are given theirs at the conception (BabiesMade).
static Entry *Newcomer(int slot) {
    const unsigned char *v = Villager(slot);
    for (int t = 0; t < (int)SKIN_HOUSEHOLD_SLOTS; ++t) {
        if (t == slot || !Exists(t)) continue;
        const unsigned char *o = Villager(t);
        if (I32(o, SKIN_VILLAGER_HEAD) != I32(v, SKIN_VILLAGER_HEAD) || I32(o, SKIN_VILLAGER_BODY) != I32(v, SKIN_VILLAGER_BODY))
            continue;
        Entry *source = SlotPerson(t);
        if (source && IsVillager(*source, v)) {
            Entry copy = *source;
            return Bind(slot, copy.tone, copy.birth, copy.person);
        }
    }
    int tone = RandomTone();
    return Bind(slot, tone, tone, 0);
}

static Entry *Person(int slot) {
    if (Suspended || !Exists(slot)) return 0;
    Entry *e = SlotPerson(slot);
    if (!e) e = Newcomer(slot);
    if (e) {
        const unsigned char *v = Villager(slot);
        e->head = I32(v, SKIN_VILLAGER_HEAD);
        e->body = I32(v, SKIN_VILLAGER_BODY);
    }
    return e;
}

// Anyone the game shows: the person in the house, or a random new person the game keeps inactive while it offers
// them (the Adoption Certificate's candidate, the marriage proposal's suitor: their portrait and their tone).
static bool Offered(int slot) {
    const unsigned char *v = Villager(slot);
    return v && Spawned[slot] && v[SKIN_VILLAGER_NAME] != 0;
}
static Entry *Shown(int slot) {
    if (Suspended) return 0;
    if (Exists(slot)) return Person(slot);
    return Offered(slot) ? SlotPerson(slot) : 0;
}

// Who a Family Tree entry is: the person in the house it names (its villager slot, while the name and sex are theirs),
// the person who has this place, or the same person one generation over (Next Generation's heir is a child of one
// generation and a parent of the next). 0 when nobody is held for it.
static Entry *TreePerson(const unsigned char *peep, int g, int p) {
    int slot = I32(peep, SKIN_PEEP_SLOT);
    if (slot >= 0 && Exists(slot)) {
        Entry *e = Person(slot);
        if (e && IsPeep(*e, peep)) return e;
    }
    for (unsigned k = 0; k < EntryCount; ++k)
        if (HasPlace(Entries[k], g, p) && IsPeep(Entries[k], peep)) return &Entries[k];
    for (unsigned k = 0; k < EntryCount; ++k) {
        const Entry &e = Entries[k];
        if (!IsPeep(e, peep) || e.head != I32(peep, SKIN_PEEP_HEAD) || e.body != I32(peep, SKIN_PEEP_BODY)) continue;
        for (int j = 0; j < 2; ++j)
            if (e.gen[j] && (e.gen[j] == g + 1 || e.gen[j] == g - 1) && (e.place[j] < 2) != (p < 2))
                return &Entries[k];
    }
    return 0;
}

// The tree places of everybody held; for every tree entry of every generation nobody holds yet (`everyone`: the first
// load of a family), a random tone.
static void TreePass(bool everyone) {
    int gens = Generations();
    for (int g = 1; g <= gens; ++g) {
        unsigned char *rec = Record(g);
        if (!rec) continue;
        int n = PlaceCount(rec);
        for (int p = 0; p < n; ++p) {
            unsigned char *peep = Peep(rec, p);
            if (!peep[SKIN_PEEP_VALID]) continue;
            Entry *e = TreePerson(peep, g, p);
            if (e) { AddPlace(*e, g, p); continue; }
            if (!everyone) continue;
            Entry *made = NewEntry();
            if (!made) return;
            made->gender = I32(peep, SKIN_PEEP_GENDER);
            CopyName(made->name, (const char *)peep);
            made->head = I32(peep, SKIN_PEEP_HEAD);
            made->body = I32(peep, SKIN_PEEP_BODY);
            made->tone = made->birth = (unsigned char)RandomTone();
            made->person = NextPerson++;
            AddPlace(*made, g, p);
        }
    }
}

static void Reconcile(bool everyone) {
    for (int s = 0; s < (int)SKIN_HOUSEHOLD_SLOTS; ++s) Person(s);
    TreePass(everyone);
}

// Before a save: only who is in the house or in the tree is kept.
static void Tidy() {
    Reconcile(false);
    for (unsigned i = 0; i < EntryCount;) {
        Entry &e = Entries[i];
        if (e.slot >= 0 && !(Exists(e.slot) && IsVillager(e, Villager(e.slot))) && !(Offered(e.slot) && SlotPerson(e.slot) == &e))
            e.slot = -1;
        for (int k = 0; k < 2; ++k) {
            if (k == 1 && TwinsMark(e)) continue;            // a twin's outcome, not a place (MarkTwins)
            unsigned char *rec = Record(e.gen[k]);
            if (!rec || e.place[k] < 0 || e.place[k] >= PlaceCount(rec) || !IsPeep(e, Peep(rec, e.place[k]))) {
                e.gen[k] = 0;
                e.place[k] = 0;
            }
        }
        if (!e.gen[0] && e.gen[1]) { e.gen[0] = e.gen[1]; e.place[0] = e.place[1]; e.gen[1] = e.place[1] = 0; }
        if (e.slot < 0 && !e.gen[0]) { Remove(i); continue; }
        ++i;
    }
    Reindex();
}

// ---------------------------------------------------------------- the person a draw is for
// A draw notes ONE word: the tone (bits 0..7, 0 for none), the sex (bit 8: 1 female) and the outfit (bits 16..23),
// so the Holiday outfits' own pictures (bodies 50 to 53) can be told apart.
static unsigned Packed(unsigned tone, int gender, int body) {
    if (!tone) return 0;
    return tone | (gender == 1 ? 0x100u : 0u) | ((unsigned)(body & 0xFF) << 16);
}

static unsigned Drawn(const Entry *e) { return e && e->tone >= 1 && e->tone <= SKIN_TONE_COUNT ? e->tone : 0; }

// Change Sex and Gender Presentation (vf2gender_b200.dll, when it is loaded): the sex the three villager draws show
// -- the other one while the person's gender presentation is on -- so a Holiday outfit (bodies 50 to 53) is looked
// for in the sex's pictures the game draws. Only the draw's note changes; the person (the entry's sex) never does.
typedef int (__cdecl *DrawnSexFn)(int slot);
static DrawnSexFn GenderDrawnSex;
static DWORD GenderLooked;

static int DrawnSexOf(int slot, int gender) {
    if (!GenderDrawnSex) {
        DWORD now = GetTickCount();
        if (GenderLooked && now - GenderLooked < 1000) return gender;     // looked for at most once a second
        GenderLooked = now | 1;
        HMODULE gender_dll = GetModuleHandleW(L"vf2gender_b200.dll");
        GenderDrawnSex = gender_dll ? (DrawnSexFn)GetProcAddress(gender_dll, "B200Gender_DrawnSex") : 0;
        if (!GenderDrawnSex) return gender;
    }
    int drawn = GenderDrawnSex(slot);
    return drawn == 0 || drawn == 1 ? drawn : gender;
}

// DrawVillager, DrawDetailVillager and the Random Event picture: the person in the slot, with the drawn sex.
// A visiting worker's tone, 0 for nobody there. A random tone (RandomTone: the Preferred skin tone 4 in 5) rolled from
// a seed made of what the save keeps for this visit -- the slot, the sex and the whole name (the random first name
// Init gives each visit, with the Last Names DLL's last name) -- so the same visit has the same tone after a save and
// load, and a new visit (a new first name) rolls again. Nothing is kept: it is worked out the same way each time.
static int WorkerToneOf(int slot) {
    const unsigned char *v = Worker(slot);
    if (Suspended || !v || !v[SKIN_VILLAGER_NAME]) return 0;
    unsigned h = 2166136261u;                                       // FNV-1a
    const unsigned char head[2] = { (unsigned char)slot, (unsigned char)I32(v, SKIN_VILLAGER_GENDER) };
    for (unsigned i = 0; i < 2; ++i) h = (h ^ head[i]) * 16777619u;
    for (unsigned i = 0; i < SKIN_VILLAGER_NAME_LEN && v[SKIN_VILLAGER_NAME + i]; ++i)
        h = (h ^ v[SKIN_VILLAGER_NAME + i]) * 16777619u;
    h ^= h >> 16; h *= 0x85EBCA6Bu; h ^= h >> 13; h *= 0xC2B2AE35u; h ^= h >> 16;   // spread every bit
    const unsigned kept = RandomState;
    RandomState = h ? h : 0x2545F491u;
    const int tone = RandomTone();
    RandomState = kept;
    return tone;
}

static unsigned __cdecl ToneForSlot(int slot) {
    if (Suspended) return 0;
    if (Worker(slot)) {
        const int tone = WorkerToneOf(slot);
        const unsigned char *v = Worker(slot);
        return tone >= 1 && tone <= SKIN_TONE_COUNT
            ? Packed((unsigned)tone, I32(v, SKIN_VILLAGER_GENDER), I32(v, SKIN_VILLAGER_BODY)) : 0;
    }
    const Entry *e = Shown(slot);
    const unsigned tone = Drawn(e);
    return tone ? Packed(tone, DrawnSexOf(slot, e->gender), e->body) : 0;
}

static unsigned __cdecl ToneForVillager(const unsigned char *v) {
    const int slot = SlotOf(v);
    return ToneForSlot(slot >= 0 ? slot : WorkerSlotOf(v));
}

static unsigned ToneForPeep(const unsigned char *peep) {
    int gen = 0, place = 0;
    if (Suspended || !peep[SKIN_PEEP_VALID]) return 0;
    if (!PlaceOf(peep, &gen, &place)) return 0;
    Entry *e = TreePerson(peep, gen, place);
    if (!e) return 0;
    AddPlace(*e, gen, place);
    return Packed(Drawn(e), I32(peep, SKIN_PEEP_GENDER), I32(peep, SKIN_PEEP_BODY));
}

// Revive's revived family members (vf2revive_b200.dll B200Revive_Members), drawn by the executable with DrawParent
// under the current spouse: the one with this sex, head and body is that household slot.
struct ReviveMember { int slot, sex, head, body; char name[28]; const unsigned char *entry; };
typedef int (__cdecl *ReviveMembersFn)(ReviveMember *out, int max);

static unsigned ToneForMember(int sex, int head, int body) {
    HMODULE revive = GetModuleHandleW(L"vf2revive_b200.dll");
    ReviveMembersFn members = revive ? (ReviveMembersFn)GetProcAddress(revive, "B200Revive_Members") : 0;
    if (!members) return 0;
    ReviveMember list[4];
    int n = members(list, 4);
    for (int i = 0; i < n && i < 4; ++i) {
        if (list[i].sex != sex || list[i].head != head || list[i].body != body) continue;
        Entry *e = Person(list[i].slot);
        if (e && IsVillager(*e, Villager(list[i].slot))) return Packed(Drawn(e), sex, body);
    }
    return 0;
}

// DrawParent / DrawChild, from the registers and stack at their entry (pushad, then the return address and the
// seven arguments: rect, x, y, sex, head, body, scale). DrawFamily's own calls keep the generation's record in ebx
// (the parents) or at [ebp+10h] with the child's offset in edi.
struct TreeFrame { unsigned edi, esi, ebp, esp, ebx, edx, ecx, eax, ret, rect, x, y; int sex, head, body; };

static unsigned __cdecl ToneForTreeDraw(const TreeFrame *f) {
    if (Suspended) return 0;
    if (f->ret == SITE(RET_PARENT1)) return ToneForPeep((const unsigned char *)f->ebx + SKIN_RECORD_PARENT1);
    if (f->ret == SITE(RET_PARENT2)) return ToneForPeep((const unsigned char *)f->ebx + SKIN_RECORD_PARENT2);
    if (f->ret == SITE(RET_CHILD)) {
        const unsigned char *rec = *(const unsigned char *const *)(f->ebp + 0x10);
        return ToneForPeep(rec + SKIN_RECORD_CHILDREN + f->edi);
    }
    return ToneForMember(f->sex, f->head, f->body);
}

// The babies a mother holds: theGameState's reserved slots hold the babies of the one pregnancy there is, and
// DrawCarriedItems draws one bundle (carrying.png cell 3) for each, in the slots' order (CVillager::Impregnate fills
// them first, second, third; the birth frees them in the same order): bundle k is the baby in reserved slot k, drawn
// in that baby's own tone.
enum { SKIN_RESERVED_BABIES = 3 };
static unsigned __cdecl BabyTone(const unsigned char *mother, unsigned k) {
    if (Suspended || !mother || !I32(mother, SKIN_VILLAGER_PREGNANT) || k >= SKIN_RESERVED_BABIES) return 0;
    const unsigned char *gs = GameState();
    if (!gs) return 0;
    int baby = I32(gs, SKIN_GAME_STATE_RESERVED_BABY + 4u * k);
    Entry *e = baby >= 0 && baby < (int)SKIN_HOUSEHOLD_SLOTS && Exists(baby) ? Person(baby) : 0;
    return e ? Packed(Drawn(e), e->gender, -1) : 0;
}

// ================================================================ the masks (a 1-bit or 8-bit grey PNG each)
// inflate: RFC 1951, the whole stream into one buffer of the size the picture needs.
struct Bits { const unsigned char *p, *end; unsigned bit, n; bool bad; };
static unsigned Take(Bits &b, unsigned n) {
    while (b.n < n) {
        if (b.p >= b.end) { b.bad = true; return 0; }
        b.bit |= (unsigned)*b.p++ << b.n;
        b.n += 8;
    }
    unsigned v = b.bit & ((1u << n) - 1);
    b.bit >>= n;
    b.n -= n;
    return v;
}
struct Huffman { unsigned short count[16], symbol[320]; };
static bool Build(Huffman &h, const unsigned char *lengths, unsigned n) {
    unsigned short offs[16];
    for (unsigned k = 0; k < 16; ++k) h.count[k] = 0;
    for (unsigned k = 0; k < n; ++k) ++h.count[lengths[k]];
    if (h.count[0] == n) return true;
    int left = 1;
    for (unsigned len = 1; len < 16; ++len) {
        left <<= 1;
        left -= h.count[len];
        if (left < 0) return false;
    }
    offs[1] = 0;
    for (unsigned len = 1; len < 15; ++len) offs[len + 1] = (unsigned short)(offs[len] + h.count[len]);
    for (unsigned k = 0; k < n; ++k)
        if (lengths[k]) h.symbol[offs[lengths[k]]++] = (unsigned short)k;
    return true;
}
static int Decode(Bits &b, const Huffman &h) {
    int code = 0, first = 0, index = 0;
    for (unsigned len = 1; len < 16; ++len) {
        code |= (int)Take(b, 1);
        int count = h.count[len];
        if (code - count < first) return h.symbol[index + (code - first)];
        index += count;
        first += count;
        first <<= 1;
        code <<= 1;
        if (b.bad) return -1;
    }
    return -1;
}
static const unsigned short LengthBase[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59,
                                               67, 83, 99, 115, 131, 163, 195, 227, 258 };
static const unsigned char LengthExtra[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4,
                                               5, 5, 5, 5, 0 };
static const unsigned short DistBase[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513,
                                             769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
static const unsigned char DistExtra[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10,
                                             11, 11, 12, 12, 13, 13 };

static bool Codes(Bits &b, unsigned char *out, unsigned cap, unsigned &at, const Huffman &lit, const Huffman &dist) {
    for (;;) {
        int sym = Decode(b, lit);
        if (sym < 0 || b.bad) return false;
        if (sym < 256) {
            if (at >= cap) return false;
            out[at++] = (unsigned char)sym;
        } else if (sym == 256) {
            return true;
        } else {
            sym -= 257;
            if (sym >= 29) return false;
            unsigned len = LengthBase[sym] + Take(b, LengthExtra[sym]);
            int d = Decode(b, dist);
            if (d < 0 || d >= 30 || b.bad) return false;
            unsigned back = DistBase[d] + Take(b, DistExtra[d]);
            if (b.bad || back > at || len > cap - at) return false;
            for (unsigned k = 0; k < len; ++k, ++at) out[at] = out[at - back];
        }
    }
}

static bool Inflate(const unsigned char *in, unsigned n, unsigned char *out, unsigned cap, unsigned *made) {
    Bits b = { in, in + n, 0, 0, false };
    unsigned at = 0;
    Huffman lit = {}, dist = {};             // the calling thread's own (the pre-warm worker reads masks too)
    for (;;) {
        unsigned last = Take(b, 1), type = Take(b, 2);
        if (b.bad) return false;
        if (type == 0) {
            b.bit = 0;
            b.n = 0;
            if (b.end - b.p < 4) return false;
            unsigned len = b.p[0] | b.p[1] << 8, nlen = b.p[2] | b.p[3] << 8;
            b.p += 4;
            if (len != (~nlen & 0xFFFF) || (unsigned)(b.end - b.p) < len || len > cap - at) return false;
            Copy(out + at, b.p, len);
            b.p += len;
            at += len;
        } else if (type == 1) {
            unsigned char lengths[288];
            unsigned k = 0;
            for (; k < 144; ++k) lengths[k] = 8;
            for (; k < 256; ++k) lengths[k] = 9;
            for (; k < 280; ++k) lengths[k] = 7;
            for (; k < 288; ++k) lengths[k] = 8;
            Build(lit, lengths, 288);
            for (k = 0; k < 30; ++k) lengths[k] = 5;
            Build(dist, lengths, 30);
            if (!Codes(b, out, cap, at, lit, dist)) return false;
        } else if (type == 2) {
            static const unsigned char order[19] = { 16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15 };
            unsigned nlen = Take(b, 5) + 257, ndist = Take(b, 5) + 1, ncode = Take(b, 4) + 4;
            if (b.bad || nlen > 286 || ndist > 30) return false;
            unsigned char lengths[320];
            Zero(lengths, sizeof lengths);
            for (unsigned k = 0; k < ncode; ++k) lengths[order[k]] = (unsigned char)Take(b, 3);
            Huffman code;
            if (!Build(code, lengths, 19)) return false;
            Zero(lengths, sizeof lengths);
            for (unsigned k = 0; k < nlen + ndist;) {
                int sym = Decode(b, code);
                if (sym < 0 || b.bad) return false;
                if (sym < 16) { lengths[k++] = (unsigned char)sym; continue; }
                unsigned char v = 0;
                unsigned rep;
                if (sym == 16) {
                    if (!k) return false;
                    v = lengths[k - 1];
                    rep = 3 + Take(b, 2);
                } else if (sym == 17) {
                    rep = 3 + Take(b, 3);
                } else {
                    rep = 11 + Take(b, 7);
                }
                if (k + rep > nlen + ndist) return false;
                while (rep--) lengths[k++] = v;
            }
            if (!lengths[256] || !Build(lit, lengths, nlen) || !Build(dist, lengths + nlen, ndist)) return false;
            if (!Codes(b, out, cap, at, lit, dist)) return false;
        } else {
            return false;
        }
        if (last) break;
    }
    *made = at;
    return true;
}

// CRC-32 a byte at a time from a table (the same number as eight shifts a byte; the table is the caller's own, so any
// thread may check a mask).
static unsigned Crc32(const unsigned char *p, unsigned n, unsigned crc = 0xFFFFFFFFu) {
    unsigned table[256];
    for (unsigned b = 0; b < 256; ++b) {
        unsigned c = b;
        for (int k = 0; k < 8; ++k) c = c & 1 ? (c >> 1) ^ 0xEDB88320u : c >> 1;
        table[b] = c;
    }
    for (unsigned i = 0; i < n; ++i) crc = table[(crc ^ p[i]) & 0xFF] ^ (crc >> 8);
    return crc;
}
static unsigned Big32(const unsigned char *p) { return (unsigned)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

static unsigned char *ReadWhole(const wchar_t *path, unsigned *size, unsigned most) {
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return 0;
    DWORD high = 0, low = GetFileSize(h, &high);
    unsigned char *data = 0;
    if (low != INVALID_FILE_SIZE && !high && low && low <= most)
        data = (unsigned char *)VirtualAlloc(0, low, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    DWORD got = 0;
    if (data && (!ReadFile(h, data, low, &got, 0) || got != low)) {
        VirtualFree(data, 0, MEM_RELEASE);
        data = 0;
    }
    CloseHandle(h);
    *size = low;
    return data;
}

static const unsigned long long kFnvBasis = 0xCBF29CE484222325ull;
static const unsigned long long kFnvPrime = 0x100000001B3ull;
// FNV-1a 64: h ^= byte, h *= kFnvPrime (2^40 + 0x1B3), the multiply done in 32-bit halves -- the same number, without
// a 64-bit multiply call for every byte of a sheet of several megabytes.
static unsigned long long Fnv(unsigned long long h, const unsigned char *p, unsigned n) {
    unsigned lo = (unsigned)h, hi = (unsigned)(h >> 32);
    for (unsigned i = 0; i < n; ++i) {
        lo ^= p[i];
        const unsigned long long m = __emulu(lo, 0x1B3u);         // kFnvPrime's low half; its high half is 1 << 8
        hi = hi * 0x1B3u + (unsigned)(m >> 32) + (lo << 8);
        lo = (unsigned)m;
    }
    return (unsigned long long)hi << 32 | lo;
}

// The game's file `file` (under Images\) is the very file a mask was made from.
static bool SameFile(const wchar_t *file, unsigned fileSize, unsigned long long fileHash) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, GameFolder, L"Images\\", file);
    unsigned size = 0;
    unsigned char *data = ReadWhole(path, &size, 64u << 20);
    if (!data) return false;
    bool same = size == fileSize && Fnv(kFnvBasis, data, size) == fileHash;
    VirtualFree(data, 0, MEM_RELEASE);
    return same;
}

// A mask picture (`name` under Skin Masks\), row after row, `stride` bytes a row: a black and white one (the shipped
// masks) one bit a pixel, the leftmost pixel in the top bit, 1 = wholly skin; a soft one (an 8-bit grey picture, *soft
// set) one byte a pixel, 0..255 = how much of the tone the pixel gets (the Virtual Villagers patcher's soft cuts,
// 2026-11-30). 0 unless it is a 1-bit or 8-bit grey picture of `width` x `height`.
static unsigned char *LoadMaskPicture(const wchar_t *name, int width, int height, unsigned *strideOut, bool *soft) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"Skin Masks\\", name);
    unsigned size = 0;
    unsigned char *png = ReadWhole(path, &size, 8u << 20);
    if (!png) return 0;
    static const unsigned char signature[8] = { 0x89, 'P', 'N', 'G', 13, 10, 26, 10 };
    unsigned char *result = 0, *idat = 0, *raw = 0;
    unsigned w = 0, h = 0, idatSize = 0, pos = 8, depth = 0;
    bool ok = size > 8;
    for (unsigned k = 0; ok && k < 8; ++k) ok = png[k] == signature[k];
    if (ok) idat = (unsigned char *)VirtualAlloc(0, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    ok = ok && idat;
    bool header = false, end = false;
    while (ok && !end) {
        if (size - pos < 12) { ok = false; break; }
        unsigned n = Big32(png + pos);
        if (n > size - pos - 12) { ok = false; break; }
        const unsigned char *kind = png + pos + 4, *body = png + pos + 8;
        if ((Crc32(kind, n + 4) ^ 0xFFFFFFFFu) != Big32(body + n)) { ok = false; break; }
        if (kind[0] == 'I' && kind[1] == 'H' && kind[2] == 'D' && kind[3] == 'R') {
            ok = n == 13 && (body[8] == 1 || body[8] == 8) && body[9] == 0 && body[10] == 0 && body[11] == 0 &&
                 body[12] == 0;
            depth = body[8];
            w = Big32(body);
            h = Big32(body + 4);
            header = true;
        } else if (kind[0] == 'I' && kind[1] == 'D' && kind[2] == 'A' && kind[3] == 'T') {
            Copy(idat + idatSize, body, n);
            idatSize += n;
        } else if (kind[0] == 'I' && kind[1] == 'E' && kind[2] == 'N' && kind[3] == 'D') {
            end = true;
        }
        pos += n + 12;
    }
    ok = ok && header && end && (int)w == width && (int)h == height && idatSize > 6;
    const unsigned stride = depth == 8 ? w : (w + 7) / 8, line = stride + 1;
    unsigned made = 0;
    if (ok) ok = (idat[0] & 0x0F) == 8 && ((idat[0] << 8) | idat[1]) % 31 == 0 && !(idat[1] & 0x20);
    if (ok) raw = (unsigned char *)VirtualAlloc(0, line * h, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (ok && raw) ok = Inflate(idat + 2, idatSize - 6, raw, line * h, &made) && made == line * h;
    if (ok && raw) {
        unsigned a = 1, b = 0;            // Adler-32, reduced every 5552 bytes (zlib's NMAX: b cannot overflow)
        for (unsigned i = 0; i < made;) {
            const unsigned stop = made - i > 5552 ? i + 5552 : made;
            for (; i < stop; ++i) { a += raw[i]; b += a; }
            a %= 65521;
            b %= 65521;
        }
        ok = (b << 16 | a) == Big32(idat + idatSize - 4);
    }
    if (ok && raw) {
        // unfilter (bpp 1 byte for a 1-bit or an 8-bit grey picture), then pack the rows together
        for (unsigned y = 0; y < h && ok; ++y) {
            unsigned char *row = raw + y * line + 1, *up = y ? raw + (y - 1) * line + 1 : 0;
            unsigned f = row[-1];
            for (unsigned x = 0; x < stride; ++x) {
                unsigned left = x ? row[x - 1] : 0, above = up ? up[x] : 0, corner = x && up ? up[x - 1] : 0;
                unsigned v = row[x];
                if (f == 1) v += left;
                else if (f == 2) v += above;
                else if (f == 3) v += (left + above) / 2;
                else if (f == 4) {
                    int p = (int)left + (int)above - (int)corner;
                    int pa = p > (int)left ? p - (int)left : (int)left - p;
                    int pb = p > (int)above ? p - (int)above : (int)above - p;
                    int pc = p > (int)corner ? p - (int)corner : (int)corner - p;
                    v += pa <= pb && pa <= pc ? left : pb <= pc ? above : corner;
                } else if (f != 0) {
                    ok = false;
                }
                row[x] = (unsigned char)v;
            }
        }
        if (ok) {
            for (unsigned y = 0; y < h; ++y) Copy(raw + y * stride, raw + y * line + 1, stride);
            result = raw;
            raw = 0;
            *strideOut = stride;
            *soft = depth == 8;
        }
    }
    if (raw) VirtualFree(raw, 0, MEM_RELEASE);
    if (idat) VirtualFree(idat, 0, MEM_RELEASE);
    VirtualFree(png, 0, MEM_RELEASE);
    return result;
}

// ================================================================ SDL (the game's own copies)
struct SdlFormat { unsigned format; void *palette; unsigned char bits, bytes, pad[2]; unsigned r, g, b, a; };
struct SdlSurface { unsigned flags; SdlFormat *format; int w, h, pitch; void *pixels; };
typedef SdlSurface *(__cdecl *CreateSurfaceFn)(unsigned flags, int w, int h, int depth, unsigned r, unsigned g,
                                               unsigned b, unsigned a);
typedef void (__cdecl *FreeSurfaceFn)(SdlSurface *);
static CreateSurfaceFn CreateSurface;
static FreeSurfaceFn FreeSurface;

// ---------------------------------------------------------------- the pictures of people
// 0..SKIN_SHEET_COUNT-1: the sheets; then one per Holiday outfit (sex x body): its 56 frames' mask; then one per
// Holiday portrait body.
enum { PIC_HOLIDAY = SKIN_SHEET_COUNT, PIC_PORTRAIT = SKIN_SHEET_COUNT + 2 * SKIN_HOLIDAY_BODIES,
       PIC_COUNT = SKIN_SHEET_COUNT + 4 * SKIN_HOLIDAY_BODIES };
enum { PIC_UNREAD = 0, PIC_READY = 1, PIC_REFUSED = 2 };
struct Picture { int state; unsigned char *skin; unsigned stride; bool soft; };
// Each picture's mask is read once a session, by whichever thread wants it first: the game's (PictureCopies[0]) or the
// pre-warm worker's ([1], ahead of the first draw). Each thread reads into its own copy, then the first to finish
// publishes it (PictureFrom: 0 none yet, else 1 + whose) in one step; a later one throws its own away. A published
// picture never changes.
static Picture PictureCopies[2][PIC_COUNT];
static volatile LONG PictureFrom[PIC_COUNT];
static bool OnWorker();

static const Picture *Published(int pic) {
    const LONG from = PictureFrom[pic];
    return from ? &PictureCopies[from - 1][pic] : 0;
}
static volatile LONG FrameState[SKIN_HOLIDAY_FRAME_COUNT + SKIN_HOLIDAY_PORTRAIT_COUNT];   // the file: PIC_*

static unsigned EntryCache[0x800];        // image id -> its table entry (0 unread, 1 none)

static const unsigned char *ImageEntry(unsigned image) {
    if (image < sizeof(EntryCache) / sizeof(EntryCache[0]) && EntryCache[image])
        return EntryCache[image] == 1 ? 0 : (const unsigned char *)EntryCache[image];
    unsigned found = 1;
    for (unsigned va = SITE(IMAGE_TABLE); va < SITE(IMAGE_TABLE_END); va += SKIN_IMAGE_ENTRY_SIZE)
        if (*(const unsigned *)(va + SKIN_IMAGE_ENTRY_ID) == image) { found = va; break; }
    if (image < sizeof(EntryCache) / sizeof(EntryCache[0])) EntryCache[image] = found;
    return found == 1 ? 0 : (const unsigned char *)found;
}

// The surface the game draws file `part` of image `image` from now, and its grid (0 when the game has not loaded it).
// Only read: the image table's grid (+2Ch) is made by the game's GetImageGrid on first use.
static SdlSurface *LiveSurface(unsigned image, unsigned part, const unsigned char **gridOut) {
    const unsigned char *entry = ImageEntry(image);
    if (!entry) return 0;
    const unsigned char *grid = *(const unsigned char *const *)(entry + SKIN_IMAGE_ENTRY_GRID);
    if (!grid) return 0;
    void **holder;
    void ***parts = *(void ****)(grid + SKIN_GRID_TILES);
    if (parts) holder = part < (unsigned)*(const int *)(grid + SKIN_GRID_TILES_ACROSS) ? parts[part] : 0;
    else if (part == 0) holder = *(void ***)(grid + SKIN_GRID_HOLDER);
    else return 0;
    if (!holder || !*holder) return 0;
    *gridOut = grid;
    return (SdlSurface *)*holder;
}

static unsigned Shift(unsigned mask) {
    unsigned n = 0;
    while (mask && !(mask & 1)) { mask >>= 1; ++n; }
    return n;
}

// ---------------------------------------------------------------- the recolour (src/vf2_skin_art.py, one row)
// The Virtual Villagers Fun Patcher's final method, number for number (its vv_skin_tone_art.py shade / recolour /
// tone_scales / oklch_to_rgb, the sheen and the soft cuts; tests/test_b200_skin_tones.py holds these pixels to
// vf2_skin_art.py's on the real sheets).
static double CubeRoot(double v) {
    if (v <= 0) return 0;
    double x = v < 0.008 ? 0.2 : (v < 0.125 ? 0.4 : 0.8);
    for (int i = 0; i < 40; ++i) {
        double next = x - (x * x * x - v) / (3 * x * x);
        if (next == x) break;
        x = next;
    }
    return x;
}

static double Lightness(unsigned r, unsigned g, unsigned b) {       // OKLab lightness of an 8-bit colour
    const double lin[3] = { SkinLinear[r], SkinLinear[g], SkinLinear[b] };
    double L = 0;
    for (int i = 0; i < 3; ++i)
        L += SkinToLab[0][i] * CubeRoot(SkinToLms[i][0] * lin[0] + SkinToLms[i][1] * lin[1] + SkinToLms[i][2] * lin[2]);
    return L;
}

static bool Linear(double L, double chroma, const SkinTone &t, double out[3]) {
    const double lab[3] = { L, chroma * t.cosHue, chroma * t.sinHue };
    double lms[3];
    for (int i = 0; i < 3; ++i) {
        double v = SkinLabToLms[i][0] * lab[0] + SkinLabToLms[i][1] * lab[1] + SkinLabToLms[i][2] * lab[2];
        lms[i] = v * v * v;
    }
    bool inside = true;
    for (int i = 0; i < 3; ++i) {
        out[i] = SkinLmsToLinear[i][0] * lms[0] + SkinLmsToLinear[i][1] * lms[1] + SkinLmsToLinear[i][2] * lms[2];
        if (out[i] < -1e-4 || out[i] > 1 + 1e-4) inside = false;
    }
    return inside;
}

static unsigned Stored(double light) {
    unsigned lo = 0, hi = 255;
    while (lo < hi) {
        unsigned mid = (lo + hi) / 2;
        if (SkinEncode[mid] <= light) lo = mid + 1; else hi = mid;
    }
    return lo;
}

static double Min(double a, double b) { return a < b ? a : b; }
static double Max(double a, double b) { return a > b ? a : b; }

// oklch_to_rgb: the hue always kept; chroma gives way first, never below `floor`, then lightness moves toward `toward`.
static unsigned ToRgb(double L, double c, const SkinTone &t, double floor, double toward) {
    double out[3];
    floor = Min(floor, c);
    if (!Linear(L, floor, t, out)) {
        double lo = L, hi = toward;
        for (int i = 0; i < 14; ++i) {
            double mid = (lo + hi) / 2;
            if (Linear(mid, floor, t, out)) hi = mid; else lo = mid;
        }
        L = hi;
    }
    if (!Linear(L, c, t, out)) {
        double lo = floor, hi = c;
        for (int i = 0; i < 14; ++i) {
            double mid = (lo + hi) / 2;
            if (Linear(L, mid, t, out)) lo = mid; else hi = mid;
        }
        c = lo;
    }
    Linear(L, c, t, out);
    unsigned v[3];
    for (int i = 0; i < 3; ++i) v[i] = Stored(out[i] < 0 ? 0 : (out[i] > 1 ? 1 : out[i]));
    return v[0] | v[1] << 8 | v[2] << 16;
}

// One person's part of a row of cells (all their frames): each skin colour once, with how many of the part's skin
// pixels have it -- `count` of those with a share of SkinSolid or more, `all` of every one (the percentiles and the
// middle count pixels: the solid ones, or every one when the part has none).
struct Colour { unsigned key; unsigned count, all; double light; unsigned value; double weight; };
enum { COLOUR_BITS = 17, COLOUR_SLOTS = 1 << COLOUR_BITS, COLOUR_MOST = COLOUR_SLOTS / 4 * 3 };
enum { LIP_ROW_MOST = 1 << 17, LIP_PIECE_MOST = 1 << 14, LIP_STEP_MOST = 64, LIP_TALL_MOST = 64 };

// ---- the recolour's working tables: one set for each thread that recolours, the game's own (GameWork) and the
// pre-warm worker's (WarmWork: "the pre-warm" below), so the two never share a byte. Each function that uses them takes
// its thread's set once (`SkinWork &W = Work();`) or is handed it; each name below is a macro for that set's table.
struct SkinWork {
    Colour colours[COLOUR_SLOTS];
    unsigned colourOrder[COLOUR_SLOTS], colourCount;
    bool countAll;                 // the person has no solid skin pixel: every skin pixel counts
    unsigned char lipFlag[LIP_ROW_MOST], lipRedAt[LIP_ROW_MOST];   // lipRedAt: 0 not yet known, 1 red, 2 not
    unsigned lipList[LIP_ROW_MOST], lipStart[LIP_ROW_MOST + 1], lipTodo[LIP_ROW_MOST], lipVisit[LIP_ROW_MOST];
    unsigned lipStamp;
    int lipRowMin[256], lipRowMax[256], lipLowest[256];
    double ringValues[3][LIP_PIECE_MOST];
    double pieceLab[3][LIP_PIECE_MOST], pieceC[LIP_PIECE_MOST], pieceHue[LIP_PIECE_MOST], pieceSorted[LIP_PIECE_MOST];
    unsigned pieceRgb[LIP_PIECE_MOST], pieceMade[LIP_PIECE_MOST], pieceBest[LIP_PIECE_MOST];
    unsigned pieceAt[LIP_PIECE_MOST];
};
static SkinWork GameWork;
static SkinWork *WarmWork;                 // made once when the worker is first started; never freed
static volatile DWORD WarmThread;          // the worker's thread id, 0 before it runs
static bool OnWorker() { return WarmThread && GetCurrentThreadId() == WarmThread; }
static SkinWork &Work() { return OnWorker() ? *WarmWork : GameWork; }
#define Colours (W.colours)
#define ColourOrder (W.colourOrder)
#define ColourCount (W.colourCount)
#define CountAll (W.countAll)
#define LipFlag (W.lipFlag)
#define LipRedAt (W.lipRedAt)
#define LipList (W.lipList)
#define LipStart (W.lipStart)
#define LipTodo (W.lipTodo)
#define LipVisit (W.lipVisit)
#define LipStamp (W.lipStamp)
#define LipRowMin (W.lipRowMin)
#define LipRowMax (W.lipRowMax)
#define LipLowest (W.lipLowest)
#define RingValues (W.ringValues)
#define PieceLab (W.pieceLab)
#define PieceC (W.pieceC)
#define PieceHue (W.pieceHue)
#define PieceSorted (W.pieceSorted)
#define PieceRgb (W.pieceRgb)
#define PieceMade (W.pieceMade)
#define PieceBest (W.pieceBest)
#define PieceAt (W.pieceAt)

static void ClearColours(SkinWork &W) {
    for (unsigned k = 0; k < ColourCount; ++k) Colours[ColourOrder[k]].key = 0;
    ColourCount = 0;
}

static Colour *FindColour(SkinWork &W, unsigned rgb, bool add) {
    const unsigned key = rgb + 1;
    unsigned at = (key * 2654435761u) >> (32 - COLOUR_BITS);
    for (;;) {
        Colour &c = Colours[at];
        if (c.key == key) return &c;
        if (!c.key) {
            if (!add || ColourCount >= COLOUR_MOST) return 0;
            c.key = key;
            c.count = c.all = 0;
            c.weight = 0;
            c.light = Lightness(rgb & 0xFF, (rgb >> 8) & 0xFF, (rgb >> 16) & 0xFF);
            ColourOrder[ColourCount++] = at;
            return &c;
        }
        at = (at + 1) & (COLOUR_SLOTS - 1);
    }
}

// lighter, or as light and of a greater r + 256 g + 65536 b: one order, so Middle adds the colours up as Python does
static bool Lighter(SkinWork &W, unsigned a, unsigned b) {
    return Colours[a].light > Colours[b].light || (Colours[a].light == Colours[b].light && Colours[a].key > Colours[b].key);
}

static void SiftDown(SkinWork &W, unsigned *o, unsigned root, unsigned end) {
    while (2 * root + 1 < end) {
        unsigned child = 2 * root + 1;
        if (child + 1 < end && Lighter(W, o[child + 1], o[child])) ++child;
        if (!Lighter(W, o[child], o[root])) return;
        unsigned t = o[root]; o[root] = o[child]; o[child] = t;
        root = child;
    }
}

static void SortColours(SkinWork &W) {        // ColourOrder by lightness, darkest first (a heap sort: no library)
    unsigned *o = ColourOrder;
    const unsigned n = ColourCount;
    for (unsigned start = n / 2; start-- > 0;) SiftDown(W, o, start, n);
    for (unsigned end = n; end-- > 1;) {
        unsigned t = o[0]; o[0] = o[end]; o[end] = t;
        SiftDown(W, o, 0, end);
    }
}

static double LightAt(SkinWork &W, unsigned index) {       // the index-th of the counted skin lightnesses, darkest first
    unsigned seen = 0, last = 0;
    for (unsigned k = 0; k < ColourCount; ++k) {
        const Colour &c = Colours[ColourOrder[k]];
        const unsigned n = CountAll ? c.all : c.count;
        if (!n) continue;
        seen += n;
        last = ColourOrder[k];
        if (index < seen) return c.light;
    }
    return Colours[last].light;
}

static double Percentile(SkinWork &W, unsigned pixels, unsigned q) {         // _percentile: between neighbours in a straight line
    const double at = (double)((pixels - 1) * q) / 100;
    const unsigned lo = (unsigned)at, hi = lo + 1 < pixels ? lo + 1 : pixels - 1;
    const double a = LightAt(W, lo), b = LightAt(W, hi);
    return a + (b - a) * (at - lo);
}

// tone_scales: how much of the art's shading below (`sDown`) and above (`sUp`) the middle a tone keeps, for a reach
// `down` and `up`, the floor `floor` and the give `give`.
static void ToneScales(const SkinTone &t, double down, double up, double floor, double give, double *sDown,
                       double *sUp) {
    const double sDown0 = Max(Min(1.0, (t.L - floor) / Max(down, 1e-6)), 0.0);
    const double sUp0 = Max(Min(1.0, (SkinCeil - t.L) / Max(up, 1e-6)), 0.0);
    const double moreUp = Min(1 + give * (1 - sDown0), (SkinCeil - t.L) / Max(up, 1e-6));
    const double moreDown = Min(1 + give * (1 - sUp0), (t.L - floor) / Max(down, 1e-6));
    *sDown = sUp0 < 1 ? moreDown : sDown0;
    *sUp = sDown0 < 1 ? moreUp : sUp0;
}

// scales (the owner, 2026-12-07: "make sure the facial features are apparent. The mouths and eyes disappear."; the
// Virtual Villagers patcher's shade()): for the skin's raw reach `down` and `up`, the lit side at SkinShading strength
// as before, the shadows at SkinShadowShading down to SkinShadowFloor, given SkinFeatureGive of what the ceiling takes
// from the lit side.
static void Scales(const SkinTone &t, double down, double up, double *sDown, double *sUp) {
    double unused;
    ToneScales(t, down * SkinShading, up * SkinShading, SkinFloor, SkinGive, &unused, sUp);
    ToneScales(t, down * SkinShadowShading, up * SkinShading + SkinSheenMax, SkinShadowFloor, SkinFeatureGive, sDown,
               &unused);
}

// toned_light (with the sheen): the lightness in tone t of skin `raw` from the middle, the skin reaching `rawUp` above
// it; a tone keeps t.litKeep of its lit rise (LIT_KEEP), softly capped at t.litCap (LIT_CAP:
// t.litCap * tanh(rise / t.litCap), 0: no cap). `lit`: the sheen's share.
static double ToneLight(const SkinTone &t, double raw, double rawUp, double sDown, double sUp, double *lit) {
    const double litBase = Min(Max(raw / Max(rawUp, 1e-6), 0.0), 1.0);
    *lit = litBase > 0 ? pow(litBase, SkinSheenPower) : 0.0;
    const double offset = raw * (raw < 0 ? SkinShadowShading : SkinShading);
    double light = Min(Max(t.L + (offset < 0 ? offset * sDown : offset * sUp) + *lit * SkinSheenMax, SkinShadowFloor),
                       SkinCeil);
    if (light > t.L) light = t.L + t.litKeep * (light - t.L);    // LIT_KEEP: Ebony keeps 85%
    if (light > t.L && t.litCap > 0)    // LIT_CAP: Ebony's lit rise softly capped (the owner, 2026-12-04)
        light = t.L + t.litCap * tanh((light - t.L) / t.litCap);
    return light;
}

// middle (the owner, 2026-12-06: a face must come out the same tone as the body): the lightness, from lo to hi, at
// which a person's skin takes the tone's own lightness, so that their frames' toned skin averages t.meanAbove above
// it, every frame counting alike (a colour's `weight`: 1 / its frame's counted pixels, at least SkinFrameFull, for
// each of its counted pixels: a frame with fewer counts in proportion); the reach halved SkinAnchorSteps times (the
// toned skin is darker the higher the middle). `frames`: the frames' counted pixels, each at most SkinFrameFull.
static double Middle(SkinWork &W, const SkinTone &t, double lo, double hi, unsigned frames) {
    const double target = t.L + t.meanAbove;
    double a = lo, b = hi;
    for (unsigned step = 0; step < SkinAnchorSteps; ++step) {
        const double mid = (a + b) / 2, up = hi - mid;
        double sDown, sUp, lit, total = 0;
        Scales(t, mid - lo, up, &sDown, &sUp);
        for (unsigned k = 0; k < ColourCount; ++k) {
            const Colour &c = Colours[ColourOrder[k]];
            total += c.weight * ToneLight(t, c.light - mid, up, sDown, sUp, &lit);
        }
        if (total / ((double)frames / (double)SkinFrameFull) > target) a = mid; else b = mid;
    }
    return (a + b) / 2;
}

// shade: one skin lightness `raw` from the middle in tone t, the reach `down` and `up`, with Scales' sDown and sUp.
static unsigned ShadeOne(const SkinTone &t, double raw, double down, double up, double sDown, double sUp) {
    double lit;
    const double light = ToneLight(t, raw, up, sDown, sUp, &lit);
    const double depth = Min(Max(-raw / Max(down, 1e-6), 0.0), 1.0);
    SkinTone u = t;                     // SHADOW_TINT: the shadows blend toward the tint's chroma and hue
    if (t.tint && depth > 0) {
        u.chroma = t.chroma + (t.tintChroma - t.chroma) * depth;
        const double h = t.hue + t.tintTurn * depth;
        u.cosHue = cos(h);
        u.sinHue = sin(h);
    }
    return ToRgb(light, u.chroma * (1 + SkinShadowChroma * depth) * (1 + SkinSheenChroma * lit), u,
                 SkinChromaFloor * u.chroma * Min(1.0, light / t.L), t.L);
}

// shade: every colour of the person in tone t, their middle skin `mid`, its reach `down` and `up`.
static void ShadeColours(SkinWork &W, const SkinTone &t, double mid, double down, double up) {
    double sDown, sUp;
    Scales(t, down, up, &sDown, &sUp);
    for (unsigned k = 0; k < ColourCount; ++k) {
        Colour &c = Colours[ColourOrder[k]];
        c.value = ShadeOne(t, c.light - mid, down, up, sDown, sUp);
    }
}

// ---------------------------------------------------------------- the lips (vf2_skin_art.lip_pixels, lip_piece)
// The owner, 2026-12-07: "Make sure the lips in porcelain are visible like the base skin tone!!! Across all skin
// tones!!!" (the Virtual Villagers patcher's lip_pixels / lip_piece / _lip_steps, its 2026-12-08 rules, plus
// LIP_CROWN). On a head sheet each head's lips (unmasked, opaque, red to pink, colourful, over the chin, inside the
// face; no brow, hair, eye outline or glasses frame; a small mouth drawn inside the mask pulled out of it) keep their
// own hue and chroma and, one step for each 8-connected piece, take the lightness a skin pixel that far below the
// person's middle takes, then lighter or darker until they stand off the toned cheek round them as far (OKLab) as on
// the art. Pixel numbers here are the row's (y * the sheet's width + x), as vf2_skin_art's band numbers.
static void Lab(unsigned rgb, double out[3]) {          // OKLab of an 8-bit colour (r | g << 8 | b << 16)
    const double lin[3] = { SkinLinear[rgb & 0xFF], SkinLinear[(rgb >> 8) & 0xFF], SkinLinear[(rgb >> 16) & 0xFF] };
    double cr[3];
    for (int i = 0; i < 3; ++i)
        cr[i] = CubeRoot(SkinToLms[i][0] * lin[0] + SkinToLms[i][1] * lin[1] + SkinToLms[i][2] * lin[2]);
    for (int k = 0; k < 3; ++k) {
        double v = 0;
        for (int i = 0; i < 3; ++i) v += SkinToLab[k][i] * cr[i];
        out[k] = v;
    }
}

static const double SkinPi = 3.14159265358979323846;
static double HueOf(const double lab[3]) {              // OKLCh hue in degrees, 0..360
    double h = atan2(lab[2], lab[1]) * (180.0 / SkinPi);
    if (h < 0) h += 360.0;
    return h;
}
static double Distance(const double a[3], const double b[3]) {
    const double d0 = a[0] - b[0], d1 = a[1] - b[1], d2 = a[2] - b[2];
    return sqrt(d0 * d0 + d1 * d1 + d2 * d2);
}

enum { LF_OWN = 1, LF_INSIDE = 2, LF_EDGE = 4, LF_EYE = 8, LF_FOUND = 16, LF_PULL = 32, LF_TALL = 64, LF_SEEN = 128 };

static double MedianOf(double *v, unsigned n) {         // _median (v is reordered)
    for (unsigned i = 1; i < n; ++i) {                  // insertion sort: a cheek ring is small
        const double x = v[i];
        unsigned j = i;
        while (j > 0 && v[j - 1] > x) { v[j] = v[j - 1]; --j; }
        v[j] = x;
    }
    return n % 2 ? v[n / 2] : (v[n / 2 - 1] + v[n / 2]) / 2;
}

template <typename T> static void HeapSort(T *v, unsigned n) {     // ascending
    if (n < 2) return;
    for (unsigned start = n / 2; start-- > 0;)
        for (unsigned root = start;;) {
            unsigned child = 2 * root + 1;
            if (child >= n) break;
            if (child + 1 < n && v[child] < v[child + 1]) ++child;
            if (!(v[root] < v[child])) break;
            const T t = v[root]; v[root] = v[child]; v[child] = t;
            root = child;
        }
    for (unsigned end = n - 1; end > 0; --end) {
        const T t = v[0]; v[0] = v[end]; v[end] = t;
        for (unsigned root = 0;;) {
            unsigned child = 2 * root + 1;
            if (child >= end) break;
            if (child + 1 < end && v[child] < v[child + 1]) ++child;
            if (!(v[root] < v[child])) break;
            const T u = v[root]; v[root] = v[child]; v[child] = u;
            root = child;
        }
    }
}

// _pieces: the row's pixels with any of flag bits `bits` split into 8-connected pieces (neighbours by pixel number,
// as vf2_skin_art's), each found from its smallest pixel number, in that order. Returns the count; piece k is
// LipList[LipStart[k] .. LipStart[k + 1]), in sheet order.
static unsigned Pieces(SkinWork &W, unsigned char bits, unsigned n, int w) {
    const int d8[8] = { -w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1 };
    unsigned count = 0, used = 0;
    for (unsigned i = 0; i < n; ++i) LipFlag[i] &= (unsigned char)~LF_SEEN;
    for (unsigned s = 0; s < n; ++s) {
        if (!(LipFlag[s] & bits) || (LipFlag[s] & LF_SEEN)) continue;
        const unsigned first = used;
        LipStart[count++] = first;
        LipFlag[s] |= LF_SEEN;
        LipList[used++] = s;
        for (unsigned next = first; next < used; ++next)
            for (int k = 0; k < 8; ++k) {
                const int j = (int)LipList[next] + d8[k];
                if (j < 0 || j >= (int)n || !(LipFlag[j] & bits) || (LipFlag[j] & LF_SEEN)) continue;
                LipFlag[j] |= LF_SEEN;
                LipList[used++] = (unsigned)j;
            }
        HeapSort(LipList + first, used - first);
    }
    LipStart[count] = used;
    return count;
}

// _lip_steps: the lightnesses a piece of lips tries, in order; returns how many.
static unsigned LipSteps(double shaded, double top, double cheekL, double gap, double *out) {
    unsigned n = 0;
    double darker[LIP_STEP_MOST];
    unsigned nd = 0;
    if (shaded > SkinShadowFloor)
        for (unsigned k = 0; k <= SkinLipSteps; ++k) darker[nd++] = shaded + (SkinShadowFloor - shaded) * k / SkinLipSteps;
    else
        darker[nd++] = shaded;
    if (cheekL >= SkinLipLightFirst) {
        for (unsigned k = 0; k < nd; ++k) out[n++] = darker[k];
        if (top > shaded)
            for (unsigned k = 1; k <= 2 * SkinLipSteps; ++k) out[n++] = shaded + (top - shaded) * k / (2 * SkinLipSteps);
        return n;
    }
    const double start = Min(Max(shaded, cheekL + Max(SkinLipLift, gap)), top);
    for (unsigned k = 0; k <= 2 * SkinLipSteps; ++k) out[n++] = start + (top - start) * k / (2 * SkinLipSteps);
    for (unsigned k = 0; k < nd; ++k) out[n++] = darker[k];
    return n;
}

// lip_piece: the colours (into `made`) of one piece of lips, `rgb` in sheet order, as one: its middle pixel (the
// median lightness) walks the steps, every pixel keeping its own hue, chroma and lightness offset from it, to the
// first step at which the piece's mean OKLab distance from the toned cheek reaches the art's (and LIP_MARGIN more), or
// the farthest. `centre` the person's middle, `cheek` / `toned` the cheek round the piece on the art and on the tone.
static void LipPiece(SkinWork &W, const unsigned *rgb, unsigned count, double centre, const double cheek[3],
                     const double toned[3], const SkinTone &t, double down, double up, double sDown, double sUp,
                     unsigned *made) {
    double target = 0, darkest = 0;
    for (unsigned n = 0; n < count; ++n) {
        double lab[3];
        Lab(rgb[n], lab);
        for (int j = 0; j < 3; ++j) PieceLab[j][n] = lab[j];
        PieceC[n] = sqrt(lab[1] * lab[1] + lab[2] * lab[2]);
        PieceHue[n] = HueOf(lab);
        PieceSorted[n] = lab[0];
        target += Distance(lab, cheek);
        if (!n || lab[0] < darkest) darkest = lab[0];
    }
    target /= count;
    HeapSort(PieceSorted, count);
    const double refL = PieceSorted[count / 2];
    const double gap = fabs(refL - cheek[0]);
    const unsigned s = ShadeOne(t, refL - centre, down, up, sDown, sUp);
    const double shaded = Lightness(s & 0xFF, (s >> 8) & 0xFF, (s >> 16) & 0xFF);
    const double top = Min(toned[0] + Max(gap, target * (1 + SkinLipMargin)) + refL - darkest, SkinCeil);
    double steps[2 * LIP_STEP_MOST];
    const unsigned stepCount = LipSteps(shaded, top, toned[0], gap, steps);
    double bestD = -1.0;
    for (unsigned k = 0; k < stepCount; ++k) {
        double d = 0;
        for (unsigned n = 0; n < count; ++n) {
            const double L = Min(Max(steps[k] + PieceLab[0][n] - refL, 0.0), SkinCeil);
            SkinTone u = t;
            u.cosHue = cos(PieceHue[n] * (SkinPi / 180.0));
            u.sinHue = sin(PieceHue[n] * (SkinPi / 180.0));
            PieceMade[n] = ToRgb(L, PieceC[n], u, 0.0, L);
            double m[3];
            Lab(PieceMade[n], m);
            d += Distance(m, toned);
        }
        d /= count;
        if (d >= target * (1 + SkinLipMargin)) {
            for (unsigned n = 0; n < count; ++n) made[n] = PieceMade[n];
            return;
        }
        if (d > bestD) {
            bestD = d;
            for (unsigned n = 0; n < count; ++n) PieceBest[n] = PieceMade[n];
        }
    }
    for (unsigned n = 0; n < count; ++n) made[n] = PieceBest[n];
}

// How much of the tone a mask pixel gives (0..255): its mask value against the sprite's own alpha, rounded up
// (vf2_skin_art.share). A black and white mask's skin is always 255.
static unsigned Share(unsigned mask, unsigned alpha) {
    if (!mask || !alpha) return 0;
    const unsigned s = (mask * 255 + alpha - 1) / alpha;
    return s > 255 ? 255 : s;
}

// A skin pixel (mask value `mask`, its share `share`) counts in its person's percentiles, middle and frame sizes: a
// share of SkinSolid or more, and not the skin's see-through outline, which an 8-bit mask marks with SkinOutline (it
// is toned all the same, but never moves the colour of the rest of the skin; vf2_skin_art.Band.counted).
static bool Counted(unsigned mask, unsigned share) {
    return share >= SkinSolid && mask != SkinOutline;
}

// ---------------------------------------------------------------- the recoloured rows
// A kept row: of picture `pic`, row `row` (a sheet's cell row, or a Holiday frame's index), in `tone`.
struct Row { SdlSurface *surface; unsigned short pic, row; unsigned char tone; unsigned used; };
enum { ROW_COUNT = 1024 };
static const unsigned ROW_BYTES_MOST = 96u << 20;
static Row Rows[ROW_COUNT];
static unsigned RowClock, RowBytes;

static unsigned RowSize(const SdlSurface *s) { return (unsigned)s->pitch * (unsigned)s->h; }

// HD Graphics (vf2sharp_b200.dll), when it follows this DLL's blit hook (B200Skin_ChainBlit): told when a row is kept (it
// never changes after, so HD makes its HD art once, from the sheet's: the sheet, the row's height and index) and when
// it is freed. Null otherwise.
typedef void (__cdecl *HdRowKeptFn)(void *row, const void *sheet, int cellHeight, int index);
typedef void (__cdecl *HdRowFn)(void *);
static HdRowKeptFn HdRowKept;
static HdRowFn HdRowFreed;

static void DropOldest(const Row *keep) {
    Row *oldest = 0;
    for (int i = 0; i < ROW_COUNT; ++i)
        if (Rows[i].surface && &Rows[i] != keep && (!oldest || Rows[i].used < oldest->used)) oldest = &Rows[i];
    if (!oldest) return;
    RowBytes -= RowSize(oldest->surface);
    if (HdRowFreed) HdRowFreed(oldest->surface);   // HD Graphics lets its copy go (B200Skin_ChainBlit)
    FreeSurface(oldest->surface);
    oldest->surface = 0;
    --B200Skin_Status.rows;
}

// The mask's value (0..255) of pixel (x, y) of a mask picture.
static unsigned MaskAt(const Picture &mask, unsigned x, unsigned y) {
    const unsigned char *row = mask.skin + y * mask.stride;
    if (mask.soft) return row[x];
    return (row[x >> 3] >> (7 - (x & 7))) & 1 ? 255u : 0u;
}

// Each sheet of people, in skin_masks.h's order: how many cells (frames, views) across (vf2_skin_art.COLUMNS) and how
// many people side by side (vf2_skin_art.PEOPLE_ACROSS). Each person is shaded once for all their frames, so a
// colour is toned the same in every frame of theirs: a head row is one head's views, a body, action or sitting
// row one outfit's frames, a big-head row two people (three views each), a portrait row two bodies.
// `lips`: a head sheet, whose heads' lips are toned too (vf2_skin_art.HEAD_SHEETS).
struct SheetColumns { const wchar_t *file; int columns, people; bool lips; };
static const SheetColumns SkinColumns[SKIN_SHEET_COUNT] = {
    { L"female_heads00.png", 12, 1, true }, { L"female_heads10.png", 12, 1, true },
    { L"female_bodies00.png", 32, 1, false }, { L"female_actions00.png", 15, 1, false },
    { L"female_sit00.png", 9, 1, false }, { L"male_heads00.png", 12, 1, true }, { L"male_heads10.png", 12, 1, true },
    { L"male_bodies00.png", 32, 1, false }, { L"male_actions00.png", 15, 1, false }, { L"male_sit00.png", 9, 1, false },
    { L"bigheads00.png", 6, 2, true }, { L"bigheads10.png", 6, 2, true },
    { L"highrez_bodies_final2.png", 2, 2, false }, { L"carrying.png", 13, 13, false },
};
enum { SKIN_MOST_FRAMES = 32 };   // the most frames one person has in a row (an outfit's 32 walking frames)

// A cell's width in sheet i (0: the sheet is not one this table knows, and is drawn as the game draws it).
static int CellWidth(int i, int width) {
    const wchar_t *a = SkinColumns[i].file, *b = SkinSheetInfos[i].file;
    while (*a && *a == *b) { ++a; ++b; }
    return *a || *b ? 0 : width / SkinColumns[i].columns;
}

// The width of one person's pictures in a row of sheet i (0: as CellWidth).
static int PersonWidth(int i, int width) {
    return CellWidth(i, width) ? width / SkinColumns[i].people : 0;
}

// One head's lips (lip_pixels; the head: the mask in the cell from column cx0 to cx1 of the row): found on `from`,
// written to `made`, the cheek round each piece of them (the mask within 2 px, in the cell, the lips not counted) read
// from both. t, centre, down, up: the person's tone, middle and reach.
static void ToneLips(SkinWork &W, const Picture &mask, unsigned mx0, unsigned my0, const SdlSurface *from, int y0,
                     int height, int cx0, int cx1, unsigned char *out, int outPitch, const SkinTone &t, double centre,
                     double down, double up) {
    const SdlFormat *f = from->format;
    const unsigned rs = Shift(f->r), gs = Shift(f->g), bs = Shift(f->b), as = Shift(f->a);
    const int w = from->w, cw = cx1 - cx0;
    if (cw <= 0 || cx0 < 0 || cx1 > w || height <= 0 || height > 256 || cw > 256 || w * height > LIP_ROW_MOST) return;
    const unsigned n = (unsigned)(w * height);
    const int d8[8] = { -w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1 };
#define SKIN_IN(x, y) (((const unsigned *)((const unsigned char *)from->pixels + (y0 + (y)) * from->pitch))[x])
#define SKIN_OUT(x, y) (((unsigned *)(out + (y) * outPitch))[x])
#define SKIN_ALPHA(p) (f->a ? ((p) >> as) & 0xFF : 255u)
#define SKIN_RGB(p) ((((p) >> rs) & 0xFF) | (((p) >> gs) & 0xFF) << 8 | (((p) >> bs) & 0xFF) << 16)
    auto pixel = [&](int i) -> unsigned { return SKIN_IN(i % w, i / w); };
    auto alpha = [&](int i) -> unsigned { return SKIN_ALPHA(pixel(i)); };
    auto marked = [&](int i) -> bool {                  // the skin's outline (SkinOutline) is not skin to the lips
        const unsigned m = MaskAt(mask, mx0 + (unsigned)(i % w), my0 + (unsigned)(i / w));
        return m != SkinOutline && Share(m, alpha(i)) != 0;
    };
    auto lab = [&](int i, double out[3]) { Lab(SKIN_RGB(pixel(i)), out); };
    auto light = [&](int i) -> double { double v[3]; lab(i, v); return v[0]; };
    auto chroma = [&](int i) -> double { double v[3]; lab(i, v); return sqrt(v[1] * v[1] + v[2] * v[2]); };
    auto red = [&](int i) -> bool {                     // _lip_red
        if (!LipRedAt[i]) {
            double v[3];
            lab(i, v);
            const double c = sqrt(v[1] * v[1] + v[2] * v[2]), hue = HueOf(v);
            LipRedAt[i] = alpha(i) != 0 && c >= SkinLipChroma && (hue >= SkinLipHueFrom || hue <= SkinLipHueTo) ? 1 : 2;
        }
        return LipRedAt[i] == 1;
    };
    auto warm = [&](int i) -> bool { double v[3]; lab(i, v); const double h = HueOf(v); return h > SkinLipWarm && h < SkinLipHueFrom; };
    auto white = [&](int i) -> bool { return light(i) >= SkinLipEyeL && chroma(i) < SkinLipEyeC; };
    auto lowest = [&](int x) -> int { return x >= cx0 && x < cx1 ? LipLowest[x - cx0] : -1; };

    for (unsigned i = 0; i < n; ++i) { LipFlag[i] = 0; LipRedAt[i] = 0; }
    int top = -1, bottom = -1, headCount = 0, widest = 0;
    for (int x = 0; x < cw; ++x) LipLowest[x] = -1;
    for (int y = 0; y < height; ++y) {
        LipRowMin[y] = -1;
        LipRowMax[y] = -1;
        for (int x = cx0; x < cx1; ++x)
            if (marked(y * w + x)) {
                LipFlag[y * w + x] |= LF_OWN;
                ++headCount;
                if (LipRowMin[y] < 0) LipRowMin[y] = x;
                LipRowMax[y] = x;
                LipLowest[x - cx0] = y;
                if (top < 0) top = y;
                bottom = y;
            }
        if (LipRowMin[y] >= 0 && LipRowMax[y] - LipRowMin[y] + 1 > widest) widest = LipRowMax[y] - LipRowMin[y] + 1;
    }
    if (top < 0) return;
    int hx0 = cx1, hx1 = cx0;                           // the head's columns
    for (int x = cx0; x < cx1; ++x)
        if (LipLowest[x - cx0] >= 0) { if (x < hx0) hx0 = x; hx1 = x; }

    auto standsOff = [&](int i, bool both) -> bool {    // against the cheek next to it (the head's mask within 2 px)
        double ls[24], cs[24];
        unsigned k = 0;
        for (int dy = -2; dy <= 2; ++dy)
            for (int dx = -2; dx <= 2; ++dx) {
                const int j = i + dy * w + dx, dj = j % w - i % w;
                if (j == i || j < 0 || j >= (int)n || !(LipFlag[j] & LF_OWN) || dj > 2 || dj < -2) continue;
                ls[k] = light(j);
                cs[k++] = chroma(j);
            }
        if (!k) return false;
        const bool dark = light(i) <= MedianOf(ls, k) - SkinLipStandL;
        const bool more = chroma(i) >= MedianOf(cs, k) + SkinLipStandC;
        return both ? dark && more : dark || more;
    };

    // the candidates: inside the face (the mask left and right in the row), or on its edge (within LIP_EDGE)
    for (int y = 0; y < height; ++y) {
        if (LipRowMin[y] < 0) continue;
        const int lo = LipRowMin[y], hi = LipRowMax[y];
        for (int x = lo - SkinLipEdge < 0 ? 0 : lo - SkinLipEdge; x < w && x <= hi + SkinLipEdge; ++x) {
            const int i = y * w + x;
            if (marked(i) || alpha(i) == 0 || lowest(x) <= y || !red(i)) continue;
            if (warm(i) && (chroma(i) < SkinLipWarmC || !standsOff(i, false))) continue;
            LipFlag[i] |= lo < x && x < hi ? LF_INSIDE : LF_EDGE;
        }
    }
    // the eyes: unmasked whites inside the face
    int eyeCount = 0, ey1 = -1, ex0 = w, ex1 = -1;
    for (int y = 0; y < height; ++y) {
        if (LipRowMin[y] < 0) continue;
        for (int x = LipRowMin[y] + 1; x < LipRowMax[y]; ++x) {
            const int i = y * w + x;
            if (!marked(i) && alpha(i) && lowest(x) > y && white(i)) {
                LipFlag[i] |= LF_EYE;
                ++eyeCount;
                if (y > ey1) ey1 = y;
                if (x < ex0) ex0 = x;
                if (x > ex1) ex1 = x;
            }
        }
    }
    // an eye's white LIP_EYE_TALL rows tall or more (teeth are not)
    int tall[LIP_TALL_MOST][4], tallCount = 0;
    const unsigned eyePieces = Pieces(W, LF_EYE, n, w);
    for (unsigned k = 0; k < eyePieces && tallCount < LIP_TALL_MOST; ++k) {
        int t0 = height, t1 = -1, x0 = w, x1 = -1;
        for (unsigned m = LipStart[k]; m < LipStart[k + 1]; ++m) {
            const int y = (int)LipList[m] / w, x = (int)LipList[m] % w;
            if (y < t0) t0 = y;
            if (y > t1) t1 = y;
            if (x < x0) x0 = x;
            if (x > x1) x1 = x;
        }
        if (t1 - t0 + 1 >= SkinLipEyeTall) {
            tall[tallCount][0] = t0; tall[tallCount][1] = t1; tall[tallCount][2] = x0; tall[tallCount][3] = x1;
            ++tallCount;
        }
    }
    int tx0 = w, tx1 = -1, tTop = height;
    for (unsigned i = 0; i < n; ++i)
        if (LipFlag[i] & LF_EYE)
            for (int k = 0; k < tallCount; ++k)
                if (tall[k][0] <= (int)i / w && (int)i / w <= tall[k][1] && tall[k][2] <= (int)i % w && (int)i % w <= tall[k][3]) {
                    LipFlag[i] |= LF_TALL;
                    break;
                }
    for (int k = 0; k < tallCount; ++k) {
        if (tall[k][2] < tx0) tx0 = tall[k][2];
        if (tall[k][3] > tx1) tx1 = tall[k][3];
        if (tall[k][0] < tTop) tTop = tall[k][0];
    }
    const double reach = SkinLipReach * widest;

    // the tests of one piece (LipList[from .. to))
    auto overAnEye = [&](unsigned from, unsigned to) -> bool {      // a brow: an unmasked white just below it
        for (unsigned m = from; m < to; ++m)
            for (int k = 1; k <= SkinLipEyeRows; ++k)
                for (int d = -1; d <= 1; ++d) {
                    const int j = (int)LipList[m] + k * w + d;
                    if (j >= 0 && j < (int)n && !marked(j) && alpha(j) && lowest(j % w) > j / w && white(j)) return true;
                }
        return false;
    };
    auto alone = [&](unsigned from, unsigned to) -> bool {          // a mouth does not run on into a wide red (hair)
        ++LipStamp;
        unsigned seen = 0, used = 0;
        for (unsigned m = from; m < to; ++m) { LipVisit[LipList[m]] = LipStamp; LipTodo[used++] = LipList[m]; ++seen; }
        while (used) {
            const int i = (int)LipTodo[--used];
            for (int k = 0; k < 8; ++k) {
                const int j = i + d8[k];
                if (j < 0 || j >= (int)n || LipVisit[j] == LipStamp || marked(j) || !red(j)) continue;
                LipVisit[j] = LipStamp;
                LipTodo[used++] = (unsigned)j;
                if (++seen > SkinLipShare * headCount) return false;
            }
        }
        return true;
    };
    auto byAnEye = [&](unsigned from, unsigned to, int low) -> bool {
        if (!tallCount) return false;
        for (int k = 0; k < tallCount; ++k)            // an eye's outline: beside a tall white, not reaching below it
            if (low <= tall[k][1])
                for (unsigned m = from; m < to; ++m) {
                    const int x = (int)LipList[m] % w;
                    if (tall[k][2] - SkinLipEdge <= x && x <= tall[k][3] + SkinLipEdge) return true;
                }
        for (unsigned m = from; m < to; ++m)           // a glasses rim or a lower lid right under an eye's white
            for (int k = 1; k <= SkinLipEyeGap; ++k)
                for (int d = -1; d <= 1; ++d) {
                    const int j = (int)LipList[m] - k * w + d;
                    if (j >= 0 && j < (int)n && (LipFlag[j] & LF_TALL)) return true;
                }
        if (low <= tTop) return true;                  // LIP_REACH: under the eyes, not far out past them
        for (unsigned m = from; m < to; ++m) {
            const int x = (int)LipList[m] % w;
            if (tx0 - reach <= x && x <= tx1 + reach) return false;
        }
        return true;
    };
    auto lowOf = [&](unsigned from, unsigned to) -> int {
        int low = -1;
        for (unsigned m = from; m < to; ++m) if ((int)LipList[m] / w > low) low = (int)LipList[m] / w;
        return low;
    };

    bool found = false;
    for (int pool = 0; pool < 2 && !found; ++pool) {
        const unsigned char bit = (unsigned char)(pool ? LF_EDGE : LF_INSIDE);
        const unsigned count = Pieces(W, bit, n, w);
        int lowestPiece = -1;
        for (unsigned k = 0; k < count; ++k) {
            const int low = lowOf(LipStart[k], LipStart[k + 1]);
            if (low > lowestPiece) lowestPiece = low;
        }
        for (unsigned k = 0; k < count; ++k) {
            const unsigned from_ = LipStart[k], to = LipStart[k + 1];
            const int low = lowOf(from_, to);
            if (overAnEye(from_, to) || !alone(from_, to) || byAnEye(from_, to, low)) continue;
            const bool lowFace = !pool && low >= top + SkinLipLow * (bottom - top);
            const bool highFace = (!pool || low == lowestPiece) && low >= top + SkinLipHigh * (bottom - top);
            if (lowFace || highFace) {
                for (unsigned m = from_; m < to; ++m) LipFlag[LipList[m]] |= LF_FOUND;
                found = true;
            }
        }
        if (found) {                                   // and the mouth's corner where it runs on past the face's edge
            const unsigned all = Pieces(W, LF_INSIDE | LF_EDGE, n, w);
            for (unsigned k = 0; k < all; ++k) {
                bool touches = false;
                for (unsigned m = LipStart[k]; m < LipStart[k + 1] && !touches; ++m)
                    touches = (LipFlag[LipList[m]] & LF_FOUND) != 0;
                if (touches)
                    for (unsigned m = LipStart[k]; m < LipStart[k + 1]; ++m)
                        if (LipFlag[LipList[m]] & LF_EDGE) LipFlag[LipList[m]] |= LF_FOUND;
            }
        }
    }
    // LIP_CROWN (VF2's own): a piece whose red runs up to the crown is hair or a glasses frame
    if (found) {
        const double crown = top + SkinLipCrown * (bottom - top);
        const int gx0 = hx0 - SkinLipEdge, gx1 = hx1 + SkinLipEdge;
        const unsigned count = Pieces(W, LF_FOUND, n, w);
        for (unsigned k = 0; k < count; ++k) {
            ++LipStamp;
            unsigned used = 0;
            bool high = false;
            for (unsigned m = LipStart[k]; m < LipStart[k + 1]; ++m) {
                LipVisit[LipList[m]] = LipStamp;
                LipTodo[used++] = LipList[m];
            }
            while (used && !high) {
                const int i = (int)LipTodo[--used];
                high = i / w < crown;
                for (int d = 0; d < 8; ++d) {
                    const int j = i + d8[d];
                    if (j < 0 || j >= (int)n || j % w < gx0 || j % w > gx1 || LipVisit[j] == LipStamp || marked(j)
                        || !red(j)) continue;
                    LipVisit[j] = LipStamp;
                    LipTodo[used++] = (unsigned)j;
                }
            }
            if (high)
                for (unsigned m = LipStart[k]; m < LipStart[k + 1]; ++m) LipFlag[LipList[m]] &= (unsigned char)~LF_FOUND;
        }
        found = false;
        for (unsigned i = 0; i < n && !found; ++i) found = (LipFlag[i] & LF_FOUND) != 0;
    }
    // one mouth (LIP_NEAR): where the lips lie in groups more than LIP_NEAR px apart, the group with the most pixels
    // (then the lowest, then the first) is the mouth
    if (found) {
        const unsigned passStart = LipStamp + 1;
        unsigned bestStamp = 0, bestCount = 0;
        int bestLow = -1;
        for (unsigned s = 0; s < n; ++s) {
            if (!(LipFlag[s] & LF_FOUND) || LipVisit[s] >= passStart) continue;
            const unsigned stamp = ++LipStamp;
            unsigned used = 0, count = 0;
            int low = -1;
            LipVisit[s] = stamp;
            LipTodo[used++] = s;
            while (used) {
                const int i = (int)LipTodo[--used], y = i / w, x = i % w;
                ++count;
                if (y > low) low = y;
                for (int dy = -SkinLipNear; dy <= SkinLipNear; ++dy)
                    for (int dx = -SkinLipNear; dx <= SkinLipNear; ++dx) {
                        const int yy = y + dy, xx = x + dx;
                        if (yy < 0 || yy >= height || xx < 0 || xx >= w) continue;
                        const int j = yy * w + xx;
                        if (!(LipFlag[j] & LF_FOUND) || LipVisit[j] >= passStart) continue;
                        LipVisit[j] = stamp;
                        LipTodo[used++] = (unsigned)j;
                    }
            }
            if (!bestStamp || count > bestCount || (count == bestCount && low > bestLow)) {
                bestStamp = stamp; bestCount = count; bestLow = low;
            }
        }
        for (unsigned i = 0; i < n; ++i)
            if ((LipFlag[i] & LF_FOUND) && LipVisit[i] != bestStamp) LipFlag[i] &= (unsigned char)~LF_FOUND;
    }
    // a small mouth drawn inside the mask (LIP_PULL): below the eyes, between their outer whites, in the lower face
    if (eyeCount) {
        for (unsigned i = 0; i < n; ++i) {
            const int y = (int)i / w, x = (int)i % w;
            if ((LipFlag[i] & LF_OWN) && ey1 < y && ex0 <= x && x <= ex1 && lowest(x) > y
                && y >= top + SkinLipLow * (bottom - top) && red((int)i) && !warm((int)i) && standsOff((int)i, true))
                LipFlag[i] |= LF_PULL;
        }
        const unsigned count = Pieces(W, LF_PULL, n, w);
        if (found) {
            unsigned add = 0;
            for (unsigned k = 0; k < count; ++k) {
                if (LipStart[k + 1] - LipStart[k] > (unsigned)SkinLipPull) continue;
                bool touching = false;
                for (unsigned m = LipStart[k]; m < LipStart[k + 1] && !touching; ++m)
                    for (int d = 0; d < 8 && !touching; ++d) {
                        const int j = (int)LipList[m] + d8[d];
                        touching = j >= 0 && j < (int)n && (LipFlag[j] & LF_FOUND);
                    }
                if (touching)
                    for (unsigned m = LipStart[k]; m < LipStart[k + 1]; ++m) PieceAt[add++] = LipList[m];
            }
            for (unsigned m = 0; m < add; ++m) LipFlag[PieceAt[m]] |= LF_FOUND;
        } else {
            // the one nearest the eyes' middle, the lowest of those
            const double mid = (ex0 + ex1) / 2.0;
            int best = -1;
            double bestNear = 0;
            int bestLow = 0;
            for (unsigned k = 0; k < count; ++k) {
                if (LipStart[k + 1] - LipStart[k] > (unsigned)SkinLipPull) continue;
                double nearest = 1e9;
                const int low = lowOf(LipStart[k], LipStart[k + 1]);
                for (unsigned m = LipStart[k]; m < LipStart[k + 1]; ++m) {
                    const double dx = fabs((int)LipList[m] % w - mid);
                    if (dx < nearest) nearest = dx;
                }
                if (best < 0 || nearest < bestNear || (nearest == bestNear && low > bestLow)) {
                    best = (int)k; bestNear = nearest; bestLow = low;
                }
            }
            if (best >= 0)
                for (unsigned m = LipStart[best]; m < LipStart[best + 1]; ++m) LipFlag[LipList[m]] |= LF_FOUND;
            found = best >= 0;
        }
    }
    if (!found) return;

    // each piece of the lips in its own colour on the tone
    double sDown, sUp;
    Scales(t, down, up, &sDown, &sUp);
    const unsigned keep = ~(f->r | f->g | f->b);
    const unsigned pieces = Pieces(W, LF_FOUND, n, w);
    for (unsigned k = 0; k < pieces; ++k) {
        const unsigned from_ = LipStart[k], count = LipStart[k + 1] - from_;
        if (count > LIP_PIECE_MOST) continue;
        ++LipStamp;
        unsigned ringCount = 0;
        for (unsigned m = from_; m < from_ + count; ++m) {
            const int ly = (int)LipList[m] / w, lx = (int)LipList[m] % w;
            for (int dy = -2; dy <= 2; ++dy)
                for (int dx = -2; dx <= 2; ++dx) {
                    const int y = ly + dy, x = lx + dx;
                    if (y < 0 || y >= height || x < cx0 || x >= cx1) continue;
                    const int j = y * w + x;
                    if (LipVisit[j] == LipStamp || (LipFlag[j] & LF_FOUND) || !marked(j)) continue;
                    LipVisit[j] = LipStamp;
                    if (ringCount < LIP_PIECE_MOST) PieceAt[ringCount++] = (unsigned)j;
                }
        }
        if (!ringCount) continue;
        double cheek[3], toned[3], v[3];
        for (int pass = 0; pass < 2; ++pass) {          // the cheek on the art (0), then on the tone (1)
            for (unsigned r = 0; r < ringCount; ++r) {
                const int y = (int)PieceAt[r] / w, x = (int)PieceAt[r] % w;
                Lab(SKIN_RGB(pass ? SKIN_OUT(x, y) : SKIN_IN(x, y)), v);
                for (int j = 0; j < 3; ++j) RingValues[j][r] = v[j];
            }
            for (int j = 0; j < 3; ++j) (pass ? toned : cheek)[j] = MedianOf(RingValues[j], ringCount);
        }
        for (unsigned m = 0; m < count; ++m) PieceRgb[m] = SKIN_RGB(pixel((int)LipList[from_ + m]));
        LipPiece(W, PieceRgb, count, centre, cheek, toned, t, down, up, sDown, sUp, PieceMade + 0);
        for (unsigned m = 0; m < count; ++m) {
            const int y = (int)LipList[from_ + m] / w, x = (int)LipList[from_ + m] % w;
            const unsigned p = SKIN_IN(x, y), c = PieceMade[m];
            SKIN_OUT(x, y) = (p & keep) | (c & 0xFF) << rs | ((c >> 8) & 0xFF) << gs | ((c >> 16) & 0xFF) << bs;
        }
    }
#undef SKIN_IN
#undef SKIN_OUT
#undef SKIN_ALPHA
#undef SKIN_RGB
}

// A copy of rows y0 .. y0 + height of `from` with the skin of the mask (its rows my0.., its columns mx0..) recoloured,
// each person (`personWidth` pixels across, cells `cellWidth`) on their own skin, once for all their frames: each
// frame's skin pixels counted (0), the person's skin colours counted (1), their reach, middle and each colour in the
// tone (2), then the copy of the person (3). More colours than the table holds: 0, and the row is
// drawn as the game draws it.
// ToneCells: the recolour itself, into `outRow` (`outPitch` bytes a line), on the calling thread's own tables; false
// when the person has more colours than the table holds. MakeRow: the same into a new surface.
static bool ToneCells(const Picture &mask, unsigned mx0, unsigned my0, const SdlSurface *from, int y0, int height,
                      int cellWidth, int personWidth, unsigned tone, bool lips, unsigned char *outRow, int outPitch) {
    SkinWork &W = Work();
    const SdlFormat *f = from->format;
    unsigned short control = 0, precise = 0x27F;        // the recolour at double precision, whatever the game set
    __asm { fnstcw control }
    __asm { fldcw precise }
    const unsigned rs = Shift(f->r), gs = Shift(f->g), bs = Shift(f->b), as = Shift(f->a);
    const unsigned keep = ~(f->r | f->g | f->b);
    bool ok = true;
    for (int x0 = 0; x0 < from->w && ok; x0 += personWidth) {        // each person on their own skin
        const int x1 = x0 + personWidth < from->w ? x0 + personWidth : from->w;
        // 0. how many skin pixels each of the person's frames has (the middle counts every frame alike)
        unsigned frameAll[SKIN_MOST_FRAMES] = { 0 }, frameSolid[SKIN_MOST_FRAMES] = { 0 }, anySolid = 0, frames = 0;
        for (int y = 0; y < height; ++y) {
            const unsigned *in = (const unsigned *)((const unsigned char *)from->pixels + (y0 + y) * from->pitch);
            for (int x = x0; x < x1; ++x) {
                const unsigned m = MaskAt(mask, mx0 + (unsigned)x, my0 + (unsigned)y);
                const unsigned share = Share(m, f->a ? (in[x] >> as) & 0xFF : 255);
                if (!share) continue;
                ++frameAll[(x - x0) / cellWidth];
                if (Counted(m, share)) { ++frameSolid[(x - x0) / cellWidth]; ++anySolid; }
            }
        }
        const unsigned *frameCounted = anySolid ? frameSolid : frameAll;
        for (int k = 0; k < SKIN_MOST_FRAMES; ++k)
            frames += frameCounted[k] < SkinFrameFull ? frameCounted[k] : SkinFrameFull;
        // 1. the person's skin colours, each with how many skin pixels have it and its weight in the middle
        unsigned solid = 0, every = 0;
        for (int y = 0; y < height && ok; ++y) {
            const unsigned *in = (const unsigned *)((const unsigned char *)from->pixels + (y0 + y) * from->pitch);
            for (int x = x0; x < x1; ++x) {
                const unsigned p = in[x];
                const unsigned m = MaskAt(mask, mx0 + (unsigned)x, my0 + (unsigned)y);
                const unsigned share = Share(m, f->a ? (p >> as) & 0xFF : 255);
                if (!share) continue;
                Colour *c = FindColour(W, ((p >> rs) & 0xFF) | ((p >> gs) & 0xFF) << 8 | ((p >> bs) & 0xFF) << 16, true);
                if (!c) { ok = false; break; }
                ++c->all;
                ++every;
                const bool counted = Counted(m, share);
                if (counted) { ++c->count; ++solid; }
                if (!anySolid || counted) {
                    const unsigned n = frameCounted[(x - x0) / cellWidth];
                    c->weight += 1.0 / (double)(n < SkinFrameFull ? SkinFrameFull : n);
                }
            }
        }
        // 2. the person's reach (2nd and 98th percentiles), their middle, and each colour in the tone
        double lo = 0, hi = 0, mid = 0;
        if (ok && every) {
            CountAll = solid == 0;
            const unsigned pixels = CountAll ? every : solid;
            SortColours(W);
            lo = Percentile(W, pixels, SkinPercentiles[0]);
            hi = Percentile(W, pixels, SkinPercentiles[2]);
            mid = Middle(W, SkinTones[tone], lo, hi, frames);
            ShadeColours(W, SkinTones[tone], mid, mid - lo, hi - mid);
        }
        // 3. the copy: the skin in the tone (a part share blended over the game's own colour), everything else and
        // all alpha as it is
        for (int y = 0; y < height && ok; ++y) {
            const unsigned *in = (const unsigned *)((const unsigned char *)from->pixels + (y0 + y) * from->pitch);
            unsigned *out = (unsigned *)(outRow + y * outPitch);
            for (int x = x0; x < x1; ++x) {
                unsigned p = in[x];
                const unsigned share = Share(MaskAt(mask, mx0 + (unsigned)x, my0 + (unsigned)y),
                                             f->a ? (p >> as) & 0xFF : 255);
                if (share) {
                    const unsigned r = (p >> rs) & 0xFF, g = (p >> gs) & 0xFF, b = (p >> bs) & 0xFF;
                    unsigned c = FindColour(W, r | g << 8 | b << 16, false)->value;
                    if (share < 255) {     // round((toned * share + own * (255 - share)) / 255): never a half
                        const unsigned own[3] = { r, g, b };
                        unsigned v[3];
                        for (int k = 0; k < 3; ++k) {
                            const unsigned t = (c >> (8 * k)) & 0xFF;
                            v[k] = ((t * share + own[k] * (255 - share)) * 2 + 255) / 510;
                        }
                        c = v[0] | v[1] << 8 | v[2] << 16;
                    }
                    p = (p & keep) | (c & 0xFF) << rs | ((c >> 8) & 0xFF) << gs | ((c >> 16) & 0xFF) << bs;
                }
                out[x] = p;
            }
        }
        // 4. on a head sheet, each head's lips in their own colour on the tone
        if (ok && every && lips)
            for (int k = 0; x0 + k * cellWidth < x1; ++k)
                if (frameCounted[k] >= SkinHeadMin)
                    ToneLips(W, mask, mx0, my0, from, y0, height, x0 + k * cellWidth,
                             x0 + (k + 1) * cellWidth < x1 ? x0 + (k + 1) * cellWidth : x1, outRow, outPitch,
                             SkinTones[tone], mid, mid - lo, hi - mid);
        ClearColours(W);
    }
    __asm { fldcw control }
    return ok;
}

static SdlSurface *MakeRow(const Picture &mask, unsigned mx0, unsigned my0, const SdlSurface *from, int y0, int height,
                           int cellWidth, int personWidth, unsigned tone, bool lips) {
    if (cellWidth <= 0 || personWidth <= 0 || (personWidth + cellWidth - 1) / cellWidth > SKIN_MOST_FRAMES)
        return 0;
    const SdlFormat *f = from->format;
    SdlSurface *made = CreateSurface(0, from->w, height, 32, f->r, f->g, f->b, f->a);
    if (!made) return 0;
    if (made->w != from->w || made->h != height || made->pitch < from->w * 4 || made->format->bytes != 4 ||
        !ToneCells(mask, mx0, my0, from, y0, height, cellWidth, personWidth, tone, lips,
                   (unsigned char *)made->pixels, made->pitch)) {        // this row is drawn as the game draws it
        FreeSurface(made);
        return 0;
    }
    ++B200Skin_Status.made;
    return made;
}

// ---------------------------------------------------------------- the pre-warm
// One worker thread (StartWarm, at start-up) reads every sheet's mask ahead of the first draw, and after each load
// (Prewarm) checks the Holiday outfits the family wears (their files and masks) and makes the rows the family's toned
// people will be drawn from -- the house, the Details screen and the Family Tree -- with the very same ToneCells on its
// own tables (SkinWork), from a copy of the game's pixels the game's thread made when it queued the row: it never
// touches the game's memory, Rows, SDL or a file other than the pictures and masks it checks. The game's thread takes
// a finished one when it first draws that row (TakeWarm: a copy into a surface of its own, then into Rows as if it had
// made it); one not finished yet it makes itself, as without the worker, and never waits.
// A row's state: who may touch it. FREE, WAITING and READY rows are the game thread's to change; MAKING ones the
// worker's (the game may only mark one DROPPED: the worker then throws it away). Whoever lets a row go frees its `in`
// and `pixels` (each 0 or a VirtualAlloc).
enum { WARM_FREE = 0, WARM_WAITING = 1, WARM_MAKING = 2, WARM_READY = 3, WARM_DROPPED = 4, WARM_TAKEN = 5 };
enum { WARM_MOST = 512 };
static const unsigned WARM_BYTES_MOST = 48u << 20;     // a load's queued rows (each counted twice: copy and made row)
struct WarmRow {
    volatile LONG state;
    int pic, row, height, frame;  // frame: the Holiday file the row is drawn from (FrameFileReady), -1 for a sheet
    unsigned tone, mx0, my0;      // as RowFor's
    int cellWidth, personWidth;
    bool lips;
    SdlFormat format;
    const unsigned char *source;  // the game's picture the row was copied from (its first line): only compared
    int width, sourcePitch;
    unsigned char *in;            // the copy of the game's pixels, width * 4 bytes a line (freed once the row is made)
    unsigned char *pixels;        // the made row, the same size
};
static WarmRow WarmRows[WARM_MOST];
static HANDLE WarmWake;                    // set: the worker has something to do (0: there is no worker)
static volatile LONG WarmSheets;           // bit i: the worker reads sheet i
static volatile LONG WarmOutfits;          // bit k: the worker checks Holiday outfit k (sex * BODIES + body - 50)
static volatile unsigned WarmCsr;          // the game thread's SSE control word, the worker's too
static bool PictureReady(int pic);
static bool FrameFileReady(unsigned k);

static void WarmFree(WarmRow &r) {
    if (r.in) VirtualFree(r.in, 0, MEM_RELEASE);
    if (r.pixels) VirtualFree(r.pixels, 0, MEM_RELEASE);
    r.in = r.pixels = 0;
}

static bool WarmTone(WarmRow &r) {
    if ((r.frame >= 0 && !FrameFileReady((unsigned)r.frame)) || !PictureReady(r.pic) || r.cellWidth <= 0
        || r.personWidth <= 0 || (r.personWidth + r.cellWidth - 1) / r.cellWidth > SKIN_MOST_FRAMES)
        return false;
    r.pixels = (unsigned char *)VirtualAlloc(0, (unsigned)r.width * 4u * (unsigned)r.height, MEM_COMMIT | MEM_RESERVE,
                                             PAGE_READWRITE);
    const SdlSurface from = { 0, &r.format, r.width, r.height, r.width * 4, r.in };
    return r.pixels && ToneCells(*Published(r.pic), r.mx0, r.my0, &from, 0, r.height, r.cellWidth, r.personWidth, r.tone,
                                 r.lips, r.pixels, r.width * 4);
}

static DWORD WINAPI WarmMain(void *) {
    WarmWork = (SkinWork *)VirtualAlloc(0, sizeof(SkinWork), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!WarmWork) return 0;                // the game's thread makes every row itself
    WarmThread = GetCurrentThreadId();
    for (;;) {
        _mm_setcsr(WarmCsr);                // the same arithmetic as the game thread's, bit for bit
        for (int i = 0; i < SKIN_SHEET_COUNT; ++i)
            if (WarmSheets & (1L << i)) {
                PictureReady(i);
                _InterlockedAnd(&WarmSheets, ~(1L << i));
            }
        for (int k = 0; k < 2 * (int)SKIN_HOLIDAY_BODIES; ++k)
            if (WarmOutfits & (1L << k)) {
                for (unsigned f = 0; f < SKIN_HOLIDAY_FRAMES_PER_BODY; ++f)
                    FrameFileReady((unsigned)k * SKIN_HOLIDAY_FRAMES_PER_BODY + f);
                FrameFileReady(SKIN_HOLIDAY_FRAME_COUNT + (unsigned)k);
                PictureReady(PIC_HOLIDAY + k);
                PictureReady(PIC_PORTRAIT + k);
                _InterlockedAnd(&WarmOutfits, ~(1L << k));
            }
        for (int k = 0; k < WARM_MOST; ++k) {
            WarmRow &r = WarmRows[k];
            if (_InterlockedCompareExchange(&r.state, WARM_MAKING, WARM_WAITING) != WARM_WAITING) continue;
            const bool made = WarmTone(r);
            VirtualFree(r.in, 0, MEM_RELEASE);                  // the copy: done with
            r.in = 0;
            if (made && _InterlockedCompareExchange(&r.state, WARM_READY, WARM_MAKING) == WARM_MAKING) continue;
            WarmFree(r);                                        // not made, or no longer wanted (DROPPED)
            _InterlockedExchange(&r.state, WARM_FREE);
        }
        WaitForSingleObject(WarmWake, INFINITE);
    }
}

// The worker, once (from B200Skin_Startup): it reads every sheet now. Nothing when a thread cannot be made.
static void StartWarm() {
    WarmWake = CreateEventW(0, FALSE, FALSE, 0);
    if (!WarmWake) return;
    WarmCsr = _mm_getcsr();
    WarmSheets = (1L << SKIN_SHEET_COUNT) - 1;
    HANDLE thread = CreateThread(0, 0, WarmMain, 0, 0, 0);
    if (!thread) {
        CloseHandle(WarmWake);
        WarmWake = 0;
        return;
    }
    HMODULE pinned = 0;                    // the worker's code stays loaded for as long as the process lives
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN, (LPCWSTR)&WarmMain,
                       &pinned);
    SetThreadPriority(thread, THREAD_PRIORITY_BELOW_NORMAL);
    CloseHandle(thread);
}

// Every row queued and not drawn yet is let go (a new load: another family).
static void DropWarm() {
    for (int k = 0; k < WARM_MOST; ++k) {
        WarmRow &r = WarmRows[k];
        if (_InterlockedCompareExchange(&r.state, WARM_DROPPED, WARM_MAKING) == WARM_MAKING) continue;
        if (_InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_WAITING) == WARM_WAITING
            || _InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_READY) == WARM_READY) {
            WarmFree(r);
            _InterlockedExchange(&r.state, WARM_FREE);
        }
    }
}

static bool Cached(int pic, int row, unsigned tone) {
    const unsigned at = ((unsigned)pic * 131u + (unsigned)row * 11u + tone) % ROW_COUNT;
    for (int probe = 0; probe < ROW_COUNT; ++probe) {
        const Row &r = Rows[(at + probe) % ROW_COUNT];
        if (r.surface && r.pic == pic && r.row == row && r.tone == tone) return true;
    }
    return false;
}

// RowFor(pic, row, tone, mx0, my0, live, y0, height, cellWidth, personWidth, lips)'s row, the Holiday file `frame`'s
// (-1: a sheet), for the worker to make, unless it is made or queued already or the queue is full. `bytes`: what is
// queued so far.
static void WarmAdd(int pic, int row, unsigned tone, unsigned mx0, unsigned my0, const SdlSurface *live, int y0,
                    int height, int cellWidth, int personWidth, bool lips, int frame, unsigned *bytes) {
    if (row < 0 || tone < 1 || tone > SKIN_TONE_COUNT || !live || !live->pixels || live->format->bytes != 4
        || y0 < 0 || height <= 0 || y0 + height > live->h || Cached(pic, row, tone))
        return;
    const unsigned size = (unsigned)live->w * 4u * (unsigned)height;
    if (*bytes + 2 * size > WARM_BYTES_MOST) return;
    WarmRow *free_ = 0;
    for (int k = 0; k < WARM_MOST; ++k) {
        WarmRow &r = WarmRows[k];
        const LONG state = r.state;
        if (state == WARM_FREE) { if (!free_) free_ = &r; continue; }
        if (state != WARM_DROPPED && r.pic == pic && r.row == row && r.tone == tone) return;
    }
    if (!free_) return;
    unsigned char *own = (unsigned char *)VirtualAlloc(0, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!own) return;
    const unsigned char *source = (const unsigned char *)live->pixels + y0 * live->pitch;
    for (int y = 0; y < height; ++y)
        Copy(own + (unsigned)y * (unsigned)live->w * 4u, source + y * live->pitch, (unsigned)live->w * 4u);
    free_->pic = pic;
    free_->row = row;
    free_->tone = tone;
    free_->mx0 = mx0;
    free_->my0 = my0;
    free_->height = height;
    free_->cellWidth = cellWidth;
    free_->personWidth = personWidth;
    free_->lips = lips;
    free_->frame = frame;
    free_->format = *live->format;
    free_->source = source;
    free_->width = live->w;
    free_->sourcePitch = live->pitch;
    free_->in = own;
    free_->pixels = 0;
    *bytes += 2 * size;
    _InterlockedExchange(&free_->state, WARM_WAITING);
}

static SdlSurface *LiveSurface(unsigned image, unsigned part, const unsigned char **gridOut);

// Row `row` of sheet `pic` as SwapBlit draws it.
static void WarmQueue(int pic, int row, unsigned tone, unsigned *bytes) {
    const SkinSheetInfo &info = SkinSheetInfos[pic];
    const unsigned char *grid = 0;
    const SdlSurface *live = LiveSurface(info.image, info.part, &grid);
    if (!live || live->w != info.width || live->h != info.height) return;
    const int cellHeight = *(const int *)(grid + SKIN_GRID_CELL_HEIGHT);
    if (cellHeight <= 0) return;
    WarmAdd(pic, row, tone, 0, (unsigned)(row * cellHeight), live, row * cellHeight, cellHeight,
            CellWidth(pic, live->w), PersonWidth(pic, live->w), SkinColumns[pic].lips, -1, bytes);
}

// Holiday outfit `k` (sex * BODIES + body - 50) as SwapHoliday draws it: its Details picture, or its frames (those the
// game has loaded).
static void WarmOutfit(int k, unsigned tone, bool portrait, unsigned *bytes) {
    const unsigned char *grid = 0;
    if (portrait) {
        const SdlSurface *live = LiveSurface(((const unsigned *)SITE(HOL_DETAIL_IDS))[k], 0, &grid);
        if (live && live->w == SKIN_PORTRAIT && live->h == SKIN_PORTRAIT)
            WarmAdd(PIC_PORTRAIT + k, 0, tone, 0, 0, live, 0, live->h, live->w, live->w, false,
                    (int)SKIN_HOLIDAY_FRAME_COUNT + k, bytes);
        return;
    }
    for (int f = 0; f < (int)SKIN_HOLIDAY_FRAMES_PER_BODY; ++f) {
        const unsigned at = (unsigned)k * SKIN_HOLIDAY_FRAMES_PER_BODY + (unsigned)f;
        const SdlSurface *live = LiveSurface(((const unsigned *)SITE(HOL_FRAME_IDS))[at], 0, &grid);
        if (live && live->w == SKIN_FRAME && live->h == SKIN_FRAME)
            WarmAdd(PIC_HOLIDAY + k, f, tone, (unsigned)f * SKIN_FRAME, 0, live, 0, live->h, live->w, live->w, false,
                    (int)at, bytes);
    }
}

// After a load: the rows of everybody in the house who is drawn in a tone -- the Details screen's first, then the
// heads, the actions and sitting, and the bodies (a Holiday outfit's own pictures for bodies 50 to 53) -- then the
// Family Tree's people. The sheets, rows and columns are vf2_people_pictures.py's: one row per head or body value; the
// ..10 head sheets from age 900; the Family Tree draws the young big head and the big body, row 49 for an outfit past
// it. Nothing else: a row nobody in this family is drawn with is never made ahead.
static void Prewarm() {
    if (!WarmWake || Suspended) return;
    DropWarm();
    enum { F_HEADS = 0, F_BODIES = 2, F_ACTIONS = 3, F_SIT = 4, M_HEADS = 5, M_BODIES = 7, M_ACTIONS = 8, M_SIT = 9,
           BIG_HEADS = 10, BIG_BODIES = 12, LAST_ROW = 49 };
    unsigned bytes = 0;
    LONG outfits = 0;
    for (int pass = 0; pass < 4; ++pass)
        for (int slot = 0; slot < (int)SKIN_HOUSEHOLD_SLOTS; ++slot) {
            const unsigned packed = Exists(slot) ? ToneForSlot(slot) : 0;
            const unsigned tone = packed & 0xFF;
            if (!tone) continue;
            const unsigned char *v = Villager(slot);
            const bool female = (packed & 0x100u) != 0, old = I32(v, SKIN_VILLAGER_AGE) >= 900;
            const int head = I32(v, SKIN_VILLAGER_HEAD), body = (int)((packed >> 16) & 0xFF);
            const int outfit = body >= (int)SKIN_HOLIDAY_FIRST_BODY
                && body < (int)(SKIN_HOLIDAY_FIRST_BODY + SKIN_HOLIDAY_BODIES)
                ? (female ? 0 : 1) * (int)SKIN_HOLIDAY_BODIES + body - (int)SKIN_HOLIDAY_FIRST_BODY : -1;
            if (outfit >= 0) outfits |= 1L << outfit;
            if (pass == 0) {
                WarmQueue(BIG_HEADS + (old ? 1 : 0), head, tone, &bytes);
                if (outfit >= 0) WarmOutfit(outfit, tone, true, &bytes);
                else WarmQueue(BIG_BODIES, body, tone, &bytes);
            } else if (pass == 1) {
                WarmQueue((female ? F_HEADS : M_HEADS) + (old ? 1 : 0), head, tone, &bytes);
            } else if (outfit >= 0) {
                if (pass == 2) WarmOutfit(outfit, tone, false, &bytes);
            } else if (pass == 2) {
                WarmQueue(female ? F_ACTIONS : M_ACTIONS, body, tone, &bytes);
                WarmQueue(female ? F_SIT : M_SIT, body, tone, &bytes);
            } else {
                WarmQueue(female ? F_BODIES : M_BODIES, body, tone, &bytes);
            }
        }
    for (unsigned k = 0; k < EntryCount; ++k) {
        const Entry &e = Entries[k];
        const unsigned tone = Drawn(&e);
        if (!tone || !e.gen[0]) continue;
        WarmQueue(BIG_HEADS, e.head, tone, &bytes);
        WarmQueue(BIG_BODIES, e.body < LAST_ROW ? e.body : LAST_ROW, tone, &bytes);
    }
    _InterlockedOr(&WarmOutfits, outfits);
    WarmCsr = _mm_getcsr();
    SetEvent(WarmWake);
}

// A row the worker made for this draw (0: none; the game's thread then makes it itself). Never waits: one still
// queued is taken off the queue, one being made is let go.
static SdlSurface *TakeWarm(int pic, int row, unsigned tone, const SdlSurface *from, int y0, int height) {
    for (int k = 0; k < WARM_MOST; ++k) {
        WarmRow &r = WarmRows[k];
        for (;;) {
            const LONG state = r.state;
            if (state == WARM_FREE || state == WARM_DROPPED || r.pic != pic || r.row != row || r.tone != tone)
                break;
            if (state == WARM_WAITING) {
                if (_InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_WAITING) != WARM_WAITING) continue;
                WarmFree(r);
                _InterlockedExchange(&r.state, WARM_FREE);
                return 0;
            }
            if (state == WARM_MAKING) {
                if (_InterlockedCompareExchange(&r.state, WARM_DROPPED, WARM_MAKING) == WARM_MAKING) return 0;
                continue;
            }
            if (_InterlockedCompareExchange(&r.state, WARM_TAKEN, WARM_READY) != WARM_READY) continue;
            const SdlFormat *f = from->format;
            SdlSurface *made = 0;
            if (r.source == (const unsigned char *)from->pixels + y0 * from->pitch && r.width == from->w
                && r.sourcePitch == from->pitch && r.height == height && r.format.r == f->r && r.format.g == f->g
                && r.format.b == f->b && r.format.a == f->a)
                made = CreateSurface(0, from->w, height, 32, f->r, f->g, f->b, f->a);
            if (made && (made->w != from->w || made->h != height || made->pitch < from->w * 4
                         || made->format->bytes != 4)) {
                FreeSurface(made);
                made = 0;
            }
            for (int y = 0; made && y < height; ++y)
                Copy((unsigned char *)made->pixels + y * made->pitch, r.pixels + y * from->w * 4, (unsigned)from->w * 4u);
            WarmFree(r);
            _InterlockedExchange(&r.state, WARM_FREE);
            if (made) ++B200Skin_Status.made;
            return made;
        }
    }
    return 0;
}

static SdlSurface *RowFor(int pic, int row, unsigned tone, unsigned mx0, unsigned my0, const SdlSurface *from, int y0,
                          int height, int cellWidth, int personWidth, bool lips = false) {
    unsigned at = ((unsigned)pic * 131u + (unsigned)row * 11u + tone) % ROW_COUNT;
    Row *free_ = 0;
    for (int probe = 0; probe < ROW_COUNT; ++probe) {
        Row &r = Rows[(at + probe) % ROW_COUNT];
        if (r.surface && r.pic == pic && r.row == row && r.tone == tone) { r.used = ++RowClock; return r.surface; }
        if (!r.surface && !free_) free_ = &r;
    }
    if (!free_) { DropOldest(0); return 0; }       // full: this draw is the game's own, the next finds room
    SdlSurface *made = TakeWarm(pic, row, tone, from, y0, height);
    if (!made) made = MakeRow(*Published(pic), mx0, my0, from, y0, height, cellWidth, personWidth, tone, lips);
    if (!made) return 0;
    if (HdRowKept) HdRowKept(made, from, height, y0 / height);   // HD Graphics makes its HD art once (B200Skin_ChainBlit)
    free_->surface = made;
    free_->pic = (unsigned short)pic;
    free_->row = (unsigned short)row;
    free_->tone = (unsigned char)tone;
    free_->used = ++RowClock;
    RowBytes += RowSize(made);
    ++B200Skin_Status.rows;
    while (RowBytes > ROW_BYTES_MOST) DropOldest(free_);
    B200Skin_Status.bytes = RowBytes;
    return made;
}

static bool PictureReady(int pic) {
    const Picture *done = Published(pic);
    if (done) return done->state == PIC_READY;
    const int mine = OnWorker() ? 1 : 0;
    Picture &p = PictureCopies[mine][pic];
    {
        if (pic < SKIN_SHEET_COUNT) {
            const SkinSheetInfo &info = SkinSheetInfos[pic];
            if (SameFile(info.file, info.fileSize, info.fileHash))
                p.skin = LoadMaskPicture(info.file, info.width, info.height, &p.stride, &p.soft);
        } else {
            bool portrait = pic >= PIC_PORTRAIT;
            const wchar_t *name = SkinHolidayMaskFiles[pic - PIC_HOLIDAY];
            p.skin = portrait ? LoadMaskPicture(name, SKIN_PORTRAIT, SKIN_PORTRAIT, &p.stride, &p.soft)
                              : LoadMaskPicture(name, SKIN_FRAME * (int)SKIN_HOLIDAY_FRAMES_PER_BODY, SKIN_FRAME, &p.stride,
                                                &p.soft);
        }
        p.state = p.skin ? PIC_READY : PIC_REFUSED;
    }
    if (_InterlockedCompareExchange(&PictureFrom[pic], mine + 1, 0) == 0) {
        _InterlockedIncrement((volatile LONG *)(p.skin ? &B200Skin_Status.sheets : &B200Skin_Status.refused));
    } else if (p.skin) {
        VirtualFree(p.skin, 0, MEM_RELEASE);
        p.skin = 0;
    }
    return Published(pic)->state == PIC_READY;
}

// A Holiday picture's own file (frame k of the helpers' table, or portrait k after them) is the one its mask was
// made from. Checked once a session, by whichever thread wants it first (the pre-warm worker, ahead of the first draw
// of an outfit the family wears); the first answer is the one kept.
static bool FrameFileReady(unsigned k) {
    if (FrameState[k] == PIC_UNREAD) {
        const SkinFrameInfo &info = k < SKIN_HOLIDAY_FRAME_COUNT ? SkinHolidayFrames[k]
                                                                : SkinHolidayPortraits[k - SKIN_HOLIDAY_FRAME_COUNT];
        const LONG s = SameFile(info.file, info.fileSize, info.fileHash) ? PIC_READY : PIC_REFUSED;
        if (_InterlockedCompareExchange(&FrameState[k], s, PIC_UNREAD) == PIC_UNREAD && s == PIC_REFUSED)
            _InterlockedIncrement((volatile LONG *)&B200Skin_Status.refused);
    }
    return FrameState[k] == PIC_READY;
}

// ================================================================ the hooks
static volatile unsigned CurrentTone;      // the person being drawn (Packed), 0 for none
// Inside the carried-items draw: TONE_BUNDLES while any of the babies held has a tone; each bundle then takes the tone
// of its own baby (BabyTone(Carrier, k), k counting the bundles drawn so far), so twins and triplets of different tones
// are each drawn in theirs and a Default/Base Game baby beside a toned one keeps the game's own skin.
enum { TONE_BUNDLES = 0xFF };
static const unsigned char *Carrier;       // whose carried-items draw is running, 0 for none
static unsigned BundlesDrawn;              // bundles (carrying.png cell 3) drawn so far in it

struct BlitArgs { SdlSurface *surface; int x, y, left, top, right, bottom; };

static bool Swap(BlitArgs *a, SdlSurface *made, int top) {
    if (!made) return false;
    a->surface = made;
    a->top -= top;
    a->bottom -= top;
    ++B200Skin_Status.swapped;
    return true;
}

// A Holiday outfit's picture (the person's own outfit, 50 to 53): a frame of the house or a portrait body.
static void SwapHoliday(BlitArgs *a, unsigned tone, int female, int body) {
    const int b = body - (int)SKIN_HOLIDAY_FIRST_BODY;
    const int sex = female ? 0 : 1;                // the helpers' tables: female first
    const unsigned *frames = (const unsigned *)SITE(HOL_FRAME_IDS);
    const unsigned *details = (const unsigned *)SITE(HOL_DETAIL_IDS);
    for (int f = 0; f < (int)SKIN_HOLIDAY_FRAMES_PER_BODY; ++f) {
        unsigned k = (unsigned)(sex * (int)SKIN_HOLIDAY_BODIES + b) * SKIN_HOLIDAY_FRAMES_PER_BODY + (unsigned)f;
        const unsigned char *grid = 0;
        SdlSurface *live = LiveSurface(frames[k], 0, &grid);
        if (live != a->surface) continue;
        const int pic = PIC_HOLIDAY + sex * (int)SKIN_HOLIDAY_BODIES + b;
        if (live->w != SKIN_FRAME || live->h != SKIN_FRAME || live->format->bytes != 4 || a->top < 0 ||
            a->bottom > live->h || a->top >= a->bottom || !FrameFileReady(k) || !PictureReady(pic))
            return;
        Swap(a, RowFor(pic, f, tone, (unsigned)f * SKIN_FRAME, 0, live, 0, live->h, live->w, live->w), 0);     // one cell
        return;
    }
    unsigned k = (unsigned)(sex * (int)SKIN_HOLIDAY_BODIES + b);
    const unsigned char *grid = 0;
    SdlSurface *live = LiveSurface(details[k], 0, &grid);
    if (live != a->surface) return;
    const int pic = PIC_PORTRAIT + (int)k;
    if (live->w != SKIN_PORTRAIT || live->h != SKIN_PORTRAIT || live->format->bytes != 4 || a->top < 0 ||
        a->bottom > live->h || a->top >= a->bottom || !FrameFileReady(SKIN_HOLIDAY_FRAME_COUNT + k) ||
        !PictureReady(pic))
        return;
    Swap(a, RowFor(pic, 0, tone, 0, 0, live, 0, live->h, live->w, live->w), 0);  // one cell
}

static void __cdecl SwapBlit(BlitArgs *a) {
    const unsigned packed = CurrentTone;
    unsigned tone = packed & 0xFF;
    if (!tone || (tone > SKIN_TONE_COUNT && tone != TONE_BUNDLES) || !a->surface) return;
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        const SkinSheetInfo &info = SkinSheetInfos[i];
        const unsigned char *grid = 0;
        SdlSurface *live = LiveSurface(info.image, info.part, &grid);
        if (live != a->surface) continue;
        const int cellHeight = *(const int *)(grid + SKIN_GRID_CELL_HEIGHT);
        if (!PictureReady(i) || live->w != info.width || live->h != info.height || cellHeight <= 0
            || live->format->bytes != 4 || a->top < 0 || a->bottom > live->h || a->top >= a->bottom)
            return;
        if (info.image == SKIN_CARRYING_IMAGE) {          // carrying.png: only the held babies (cell 3) are toned,
            const int cell = live->w / SKIN_CARRYING_COLUMNS;     // each in its own baby's tone, never the carrier's
            if (tone != TONE_BUNDLES || a->right <= (int)SKIN_BABY_CELL * cell ||
                a->left >= ((int)SKIN_BABY_CELL + 1) * cell)
                return;
            tone = BabyTone(Carrier, BundlesDrawn++) & 0xFF;
            if (!tone) return;
        } else if (tone == TONE_BUNDLES) {
            return;                                       // in the carried-items draw nothing else is a person's skin
        }
        const int row = a->top / cellHeight;
        if (a->bottom > (row + 1) * cellHeight) return;      // more than one row: not a cell
        Swap(a, RowFor(i, row, tone, 0, (unsigned)(row * cellHeight), live, row * cellHeight, cellHeight,
                       CellWidth(i, live->w), PersonWidth(i, live->w), SkinColumns[i].lips), row * cellHeight);
        return;
    }
    if (tone == TONE_BUNDLES) return;
    const int body = (int)((packed >> 16) & 0xFF);
    if (body >= (int)SKIN_HOLIDAY_FIRST_BODY && body < (int)(SKIN_HOLIDAY_FIRST_BODY + SKIN_HOLIDAY_BODIES))
        SwapHoliday(a, tone, (packed >> 8) & 1, body);
}

// Inline assembly cannot read the generated header's enums: the indices it uses, checked.
#define E_BLIT 0
#define E_DRAW 1
#define E_DETAIL 2
#define E_EVENT 3
#define E_PARENT 4
#define E_CHILD 5

// ---- the trampolines and the entry hooks' frames (one per hook: none of these functions is ever re-entered)
__declspec(align(4096)) static unsigned char Trampolines[4096];
static void *EntryNext[6];                 // where each hooked function's own code goes on (its trampoline)
static unsigned EntryReturn[6], EntryTone[6];

static __declspec(naked) void BlitHook() {
    __asm {
        cmp dword ptr [CurrentTone], 0
        je go
        pushad
        lea eax, [esp + 24h]
        push eax
        call SwapBlit
        add esp, 4
        popad
    go:
        jmp dword ptr [EntryNext + 4 * E_BLIT]
    }
}

// HD Graphics (vf2sharp_b200.dll) goes after this DLL's blit hook, so it records the toned row this hook swapped in:
// `handler` becomes where the hook goes on (the game's BlitRectWithAlpha, with the same stack), and the address it went
// on to is returned for HD to call in its place. HD is also told when a row is kept or freed (HdRowKept, HdRowFreed).
// Called again with that returned address (and nulls) to undo. Null when Skin Tones is not installed (nothing changed).
extern "C" __declspec(dllexport) void *__cdecl B200Skin_ChainBlit(void *handler, HdRowKeptFn kept, HdRowFn freed) {
    if (!handler || !B200Skin_Status.installed) return 0;
    HdRowKept = kept;
    HdRowFreed = freed;
    return InterlockedExchangePointer(&EntryNext[E_BLIT], handler);
}

// Each hook: work out the tone, note it (keeping the one before), run the game's own function with the very same
// stack, put the tone before back.
#define TONED_CALL(k)                                                       \
    __asm mov edx, dword ptr [CurrentTone]                                  \
    __asm mov dword ptr [EntryTone + 4 * k], edx                            \
    __asm mov dword ptr [CurrentTone], eax                                  \
    __asm popad                                                             \
    __asm pop dword ptr [EntryReturn + 4 * k]                               \
    __asm call dword ptr [EntryNext + 4 * k]                                \
    __asm push eax                                                          \
    __asm mov eax, dword ptr [EntryTone + 4 * k]                            \
    __asm mov dword ptr [CurrentTone], eax                                  \
    __asm pop eax                                                           \
    __asm jmp dword ptr [EntryReturn + 4 * k]

static __declspec(naked) void DrawVillagerHook() {
    __asm {
        pushad
        push dword ptr [esp + 24h]
        call ToneForSlot
        add esp, 4
    }
    TONED_CALL(E_DRAW)
}

static __declspec(naked) void DetailHook() {
    __asm {
        pushad
        push ecx
        call ToneForVillager
        add esp, 4
    }
    TONED_CALL(E_DETAIL)
}

static __declspec(naked) void EventHook() {
    __asm {
        pushad
        push ecx
        call ToneForVillager
        add esp, 4
    }
    TONED_CALL(E_EVENT)
}

static __declspec(naked) void DrawParentHook() {
    __asm {
        pushad
        push esp
        call ToneForTreeDraw
        add esp, 4
    }
    TONED_CALL(E_PARENT)
}

static __declspec(naked) void DrawChildHook() {
    __asm {
        pushad
        push esp
        call ToneForTreeDraw
        add esp, 4
    }
    TONED_CALL(E_CHILD)
}

// ---- the retargeted calls: each calls what the call called before (the stock function or another companion's)
static unsigned CallNext[6];               // SKIN_CALL_HOOKS order

// The carried-items draw: inside it only the held babies (carrying.png cell 3) may be toned, each in its own tone.
typedef void (__thiscall *CarriedFn)(void *manager, void *villager, int x, int y);
static void Carried(int k, void *manager, void *villager, int x, int y) {
    const unsigned before = CurrentTone, drawn = BundlesDrawn;
    const unsigned char *carrier = Carrier;
    Carrier = (const unsigned char *)villager;
    BundlesDrawn = 0;
    unsigned any = 0;
    for (unsigned b = 0; b < SKIN_RESERVED_BABIES; ++b) any |= BabyTone(Carrier, b) & 0xFF;
    CurrentTone = any ? TONE_BUNDLES : 0;
    ((CarriedFn)CallNext[k])(manager, villager, x, y);
    CurrentTone = before;
    Carrier = carrier;
    BundlesDrawn = drawn;
}
static void __fastcall Carried1Hook(void *manager, void *, void *villager, int x, int y) { Carried(0, manager, villager, x, y); }
static void __fastcall Carried2Hook(void *manager, void *, void *villager, int x, int y) { Carried(1, manager, villager, x, y); }

// ---- the conception: the babies are made, hidden, in the reserved slots; each is given its tone now, once.
// The father: the household villager whose head and body are the ones Impregnate was given (both callers pass the
// father's own), the mother's spouse in the Family Tree first (as the Family History DLL finds him).
static Entry *FatherOf(const unsigned char *mother, int head, int body) {
    unsigned char *rec = Record(Generations());
    int ms = SlotOf(mother);
    if (rec) {
        for (int k = 0; k < 2; ++k) {
            unsigned char *peep = Peep(rec, k);
            int s = I32(peep, SKIN_PEEP_SLOT);
            if (!peep[SKIN_PEEP_VALID] || s == ms) continue;
            unsigned char *v = Villager(s);
            if (v && v[SKIN_VILLAGER_ACTIVE] && I32(v, SKIN_VILLAGER_HEAD) == head && I32(v, SKIN_VILLAGER_BODY) == body)
                return Person(s);
        }
    }
    for (int s = 0; s < (int)SKIN_HOUSEHOLD_SLOTS; ++s) {
        unsigned char *v = Villager(s);
        if (s == ms || !v[SKIN_VILLAGER_ACTIVE] || I32(v, SKIN_VILLAGER_HEALTH) <= 0) continue;
        if (I32(v, SKIN_VILLAGER_HEAD) == head && I32(v, SKIN_VILLAGER_BODY) == body) return Person(s);
    }
    return 0;
}

// The conception under way (Conceive): its mother's slot and the Twins and triplets outcome rolled for it, which the
// Family History DLL's Conception record names while the game's Impregnate runs (B200Skin_ConceptionTwins).
static int ConceivingMother = -1, ConceivingOutcome;

// The babies of the conception under way: the records made and hidden in the reserved slots until the birth.
static int ConceptionBabies(int motherSlot, int babies[3]) {
    const unsigned char *gs = GameState();
    int n = 0;
    for (int k = 0; gs && k < 3; ++k) {
        int slot = I32(gs, SKIN_GAME_STATE_RESERVED_BABY + 4u * (unsigned)k);
        const unsigned char *v = Villager(slot);
        if (!v || slot == motherSlot || !v[SKIN_VILLAGER_NAME] || v[SKIN_VILLAGER_ACTIVE]) continue;
        babies[n++] = slot;
    }
    return n;
}

// Whether two babies of the birth are identical, as the game's own twins are (InitTwin copies the likes at +1BC34h).
static bool Alike(int a, int b) {
    return BabiesAlike(Villager(a), Villager(b), SKIN_VILLAGER_GENDER, SKIN_VILLAGER_HEAD, SKIN_VILLAGER_BODY, 0x1BC34);
}

static int BabiesMade(const unsigned char *mother, int father, int outcome) {
    const unsigned char *gs = GameState();
    if (!gs || Suspended) return 0;
    int motherSlot = SlotOf(mother);
    int m = KnownTone(motherSlot >= 0 ? Person(motherSlot) : 0);
    int babies[3];
    const int n = ConceptionBabies(motherSlot, babies);
    int tones[3] = { 0, 0, 0 };
    for (int i = 0; i < n; ++i) {
        // Same tone is for identical babies. With Fraternal Twins/Triplets a baby like none before it has a tone of its
        // own, as a baby born alone; one like nobody in the birth is kept as Each inherits, which its record then says.
        int like = -1, others = 0;
        for (int j = 0; j < n; ++j) {
            if (j == i || !Alike(babies[i], babies[j])) continue;
            ++others;
            if (j < i && like < 0) like = j;
        }
        const int own = n > 1 && outcome == TWINS_SAME && !others ? TWINS_INHERIT : outcome;
        // the first baby by the baby rule, the others by the birth's one outcome; Each random: every baby of twins or
        // triplets random, the first one too (the owner's rule, as Virtual Families 1)
        int tone = like < 0 && !(n > 1 && outcome == TWINS_RANDOM)
            ? Newborn(father, m) : ExtraBaby(outcome, like < 0 ? 0 : tones[like], father, m);
        tones[i] = tone;
        Entry *e = Bind(babies[i], tone, tone, 0);
        if (n > 1) {
            BabyOutcome[babies[i]] = (unsigned char)own;
            if (e) MarkTwins(*e, own);     // kept in the file: the birth is logged with it after a load too
        }
        ++B200Skin_Status.babies;
    }
    if (n > 1) ++B200Skin_Status.twinBirths;
    return n;
}

// Whether the babies waiting in the reserved slots are `motherSlot`'s: the game keeps the babies of one pregnancy
// there and nothing in a baby's record names its mother, so they are hers only while nobody else in the house (alive)
// is expecting too.
static bool HerBabies(int motherSlot) {
    for (int s = 0; s < (int)SKIN_HOUSEHOLD_SLOTS; ++s) {
        const unsigned char *v = Villager(s);
        if (s != motherSlot && v && v[SKIN_VILLAGER_ACTIVE] && I32(v, SKIN_VILLAGER_HEALTH) > 0 &&
            I32(v, SKIN_VILLAGER_PREGNANT))
            return false;
    }
    return true;
}

// Why the after-call of an event's conception gives the babies waiting no tones from their parents (each then gets
// its own when first shown, or keeps the one it has): 0 nothing refused; EVENT_TONES_EXPECTING the carrier was already
// expecting at the Begin, EVENT_TONES_NOT_HERS someone else in the house is expecting too, EVENT_TONES_KEPT a baby
// waiting already has an entry (its slot in *baby).
enum { EVENT_TONES_EXPECTING = 1, EVENT_TONES_NOT_HERS = 2, EVENT_TONES_KEPT = 3 };
static int EventRefusal(int motherSlot, bool wasExpecting, const int *babies, int n, int *baby) {
    if (wasExpecting) return EVENT_TONES_EXPECTING;
    if (!HerBabies(motherSlot)) return EVENT_TONES_NOT_HERS;
    for (int i = 0; i < n; ++i)
        if (SlotPerson(babies[i])) {
            if (baby) *baby = babies[i];
            return EVENT_TONES_KEPT;
        }
    return 0;
}

// The refusal the after-call of the event's conception announced for `motherSlot` (the Begin) will make, as it would
// find it now that the game's Impregnate has made her babies; 0 when no event's conception is announced for her, she
// is not expecting, no baby waits, or nothing is refused.
static int PendingRefusal(int motherSlot) {
    if (!B200Skin_Status.installed || Suspended || motherSlot < 0 || motherSlot != PendingMother || !Exists(motherSlot))
        return 0;
    const unsigned char *mother = Villager(motherSlot);
    if (!mother[SKIN_VILLAGER_ACTIVE] || !I32(mother, SKIN_VILLAGER_PREGNANT)) return 0;
    int babies[3];
    const int n = ConceptionBabies(motherSlot, babies);
    return n ? EventRefusal(motherSlot, PendingExpecting, babies, n, 0) : 0;
}

typedef bool (__thiscall *ImpregnateFn)(void *villager, int one, const char *father, int head, int body, int flag);
static bool Conceive(int k, void *mother, int one, const char *father, int head, int body, int flag) {
    ForgetPending();                                // an event's announcement never outlives the next conception
    int f = Suspended ? 0 : KnownTone(FatherOf((const unsigned char *)mother, head, body));
    const int outcome = TwinsOutcome();             // rolled before the game makes the babies, for its log record
    ConceivingMother = SlotOf(mother);
    ConceivingOutcome = outcome;
    bool ok = ((ImpregnateFn)CallNext[k])(mother, one, father, head, body, flag);
    ConceivingMother = -1;
    ConceivingOutcome = 0;
    if (ok) BabiesMade((const unsigned char *)mother, f, outcome);
    return ok;
}
static bool __fastcall ConceiveMainHook(void *m, void *, int one, const char *father, int head, int body, int flag) {
    return Conceive(2, m, one, father, head, body, flag);
}
static bool __fastcall ConceivePlanHook(void *m, void *, int one, const char *father, int head, int body, int flag) {
    return Conceive(3, m, one, father, head, body, flag);
}

// ---- renames: the entry follows the name the game gives (it calls ChangeName first, then copies the name in)
typedef void (__thiscall *ChangeNameFn)(void *tree, void *villager, const char *name);
static void Renamed(const void *villager, const char *name) {
    int slot = SlotOf(villager);
    if (slot < 0 || !name || !name[0]) return;
    Entry *e = SlotPerson(slot);
    if (!e) return;
    CopyName(e->name, name);
    for (unsigned k = 0; k < EntryCount; ++k)          // a copy of them (the same person) follows too
        if (&Entries[k] != e && Entries[k].person == e->person && Entries[k].slot < 0) CopyName(Entries[k].name, name);
}
static void __fastcall Rename1Hook(void *tree, void *, void *villager, const char *name) {
    ((ChangeNameFn)CallNext[4])(tree, villager, name);
    Renamed(villager, name);
}
static void __fastcall Rename2Hook(void *tree, void *, void *villager, const char *name) {
    ((ChangeNameFn)CallNext[5])(tree, villager, name);
    Renamed(villager, name);
}

// ---- a random new person (runtime/b200_skin_spawn_sites.py): the three-argument SpawnSpecificPeep's call of the
// twelve-argument one, which returns the household slot it made the person in (or -1). They get a random tone now,
// whatever was in the slot before: a Try Again, a Reject or any re-roll rolls again.
static unsigned SpawnSite, SpawnNext;          // the retargeted call (0: not hooked) and what it called
typedef int (__thiscall *SpawnFn)(void *manager, int a1, int a2, int a3, int a4, int a5, int a6, int a7, int a8, int a9,
                                  int a10, int a11, int a12);
static void NewPerson(int slot) {
    const unsigned char *v = Villager(slot);
    if (Suspended || !v || !v[SKIN_VILLAGER_NAME]) return;
    const int tone = RandomTone();
    if (!Bind(slot, tone, tone, 0)) return;
    Spawned[slot] = true;
    ++B200Skin_Status.randomPeople;
}
// Row `row` of sheet `i` in tone `tone` as SwapBlit draws it, made now and kept in Rows (RowFor), so the first draw of
// it only copies. Nothing when the game has not loaded the sheet's picture yet (the first draw then makes it).
static void RowNow(int i, int row, unsigned tone) {
    const SkinSheetInfo &info = SkinSheetInfos[i];
    const unsigned char *grid = 0;
    SdlSurface *live = LiveSurface(info.image, info.part, &grid);
    if (!live || live->w != info.width || live->h != info.height || live->format->bytes != 4) return;
    const int cellHeight = *(const int *)(grid + SKIN_GRID_CELL_HEIGHT);
    if (cellHeight <= 0 || row < 0 || (row + 1) * cellHeight > live->h || !PictureReady(i)) return;
    RowFor(i, row, tone, 0, (unsigned)(row * cellHeight), live, row * cellHeight, cellHeight, CellWidth(i, live->w),
           PersonWidth(i, live->w), SkinColumns[i].lips);
}

// A random new person's portrait (DrawDetailVillager: the Adoption Certificate's and the proposal's big head and big
// body, rows head and body of bigheads00/10.png and highrez_bodies_final2.png) made the moment they are rolled, before
// the scene can draw them: their very first frame is drawn in their tone and only copies kept rows. (A Holiday outfit's
// own Details picture is made at its first draw, as before: Init never gives a new person one.)
static void PortraitRowsNow(int slot) {
    enum { BIG_HEADS = 10, BIG_BODIES = 12 };
    const unsigned char *v = Villager(slot);
    const unsigned tone = slot >= 0 && slot < (int)SKIN_HOUSEHOLD_SLOTS && v ? ToneForSlot(slot) & 0xFF : 0;
    if (!tone) return;
    const int body = I32(v, SKIN_VILLAGER_BODY);
    RowNow(BIG_HEADS + (I32(v, SKIN_VILLAGER_AGE) >= 900 ? 1 : 0), I32(v, SKIN_VILLAGER_HEAD), tone);
    if (body < (int)SKIN_HOLIDAY_FIRST_BODY || body >= (int)(SKIN_HOLIDAY_FIRST_BODY + SKIN_HOLIDAY_BODIES))
        RowNow(BIG_BODIES, body, tone);
}

static int __fastcall SpawnHook(void *manager, void *, int a1, int a2, int a3, int a4, int a5, int a6, int a7, int a8,
                                int a9, int a10, int a11, int a12) {
    const int slot = ((SpawnFn)SpawnNext)(manager, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12);
    NewPerson(slot);
    PortraitRowsNow(slot);
    return slot;
}

// ---- a visiting worker (runtime/b200_staff_sites.py, the Last Names DLL's site too): CVillagerManager::
// SpawnTempWorkersDoing's call of CVillager::Init (ecx the villager, esi the slot, twelve arguments, ret 30h). The
// visit is counted (staffPeople); the worker's tone itself comes from the visit's record (WorkerToneOf), so it is the
// same before and after a save and load. The stub keeps every register as the game set it -- the Last Names DLL's
// handler, loaded before this one and so called by it, reads the slot from esi -- and makes the call with the game's
// own arguments in place.
static unsigned StaffSite, StaffNext, StaffReturn;
static void __cdecl StaffMade(const void *villager) {
    const int slot = WorkerSlotOf(villager);
    if (Suspended || slot < 0) return;
    ++B200Skin_Status.staffPeople;
}
static __declspec(naked) void StaffStub() {
    __asm {
        pushad
        push ecx
        call StaffMade
        add esp, 4
        popad
        pop StaffReturn
        call dword ptr [StaffNext]
        push StaffReturn
        ret
    }
}

// ================================================================ the file
// The Up to 28 Children file's layout (b200kids.cpp) with its own tag: "VF2SKIN\0", version 1, "VF2B200\0", file
// size, save file FNV-1a 64 and size, generations, parent 1 slot and gender, entry count, the entries (kEntry bytes
// each), FNV-1a 64 of everything before it.
typedef bool (__thiscall *GameStateSlotFn)(void *state, int slot);
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);
static GameStateSlotFn NextLoad, NextSave;

static const unsigned kHeader = 52;
static const unsigned kMaxFile = kHeader + kMaxEntries * kEntry + 8;
static const unsigned kVersion = 1;
static unsigned char FileBuffer[kMaxFile];
static unsigned char HashBuffer[0x10000];

struct Sidecar { unsigned long long saveHash; unsigned saveSize; int generations, parentSlot, parentGender; unsigned count;
                 Entry entries[kMaxEntries]; };
static Sidecar Loaded, BackupFile, MineFile, OldFile;

static void Put32(unsigned char *p, unsigned v) { p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24); }
static unsigned Get32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((unsigned)p[3] << 24); }

enum { FILE_MISSING = 0, FILE_OK = 1, FILE_DAMAGED = -1, FILE_SHUT = -2, FILE_FOREIGN = -3 };
static const unsigned kOpenTries = 5;
static const DWORD kOpenWaitMs[4] = { 10, 40, 200, 750 };   // about a second in all, as before; a short hold waits 10 ms, not 250

static bool Transient(DWORD e) { return e == ERROR_SHARING_VIOLATION || e == ERROR_LOCK_VIOLATION || e == ERROR_ACCESS_DENIED; }

static HANDLE OpenForRead(const char *path, DWORD *error) {
    for (unsigned k = 0;; ++k) {
        HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL,
                                       0);
        if (h != INVALID_HANDLE_VALUE) { *error = 0; return h; }
        DWORD e = GetLastError();
        if (!Transient(e) || k + 1 >= kOpenTries) { *error = e; return h; }
        Sleep(kOpenWaitMs[k]);
    }
}

static int OpenFailure(DWORD e) { return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? FILE_MISSING : FILE_SHUT; }

static int HashFile(const char *path, unsigned long long *hash, unsigned *size) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    unsigned long long v = kFnvBasis;
    unsigned total = 0;
    int r = FILE_OK;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, HashBuffer, sizeof(HashBuffer), &got, 0)) { r = FILE_SHUT; break; }
        if (!got) break;
        v = Fnv(v, HashBuffer, got);
        total += got;
    }
    CloseHandle(h);
    *hash = v;
    *size = total;
    return r;
}

// Every path buffer of the file: the router's own (../common/save_layout.h), so its deepest place fits; a path
// past MAX_PATH (a deep save folder) is read and written by its long form (../common/long_path.h).
static const unsigned kSidecarPathCap = VF2_LAYOUT_CAP;

// The Windows error of the last write or set-aside that failed (logged with it: nothing fails silently).
// a failed write: WriteError its Windows error, read at once; 0 a short write (WriteDone of WriteSize bytes)
static DWORD WriteError, WriteDone, WriteSize, AsideError;

static bool SidecarPath(void *state, int slot, char *out, unsigned cap, char *saveOut, char *folder,
                        char *link = 0) {
    if (!state) return false;
    void **vtable = *(void ***)state;
    const char *save = ((MakePathFn)vtable[SKIN_LDW_PATH_VSLOT / 4])(state, slot);
    if (!save) return false;
    unsigned n = Length(save);
    if (n == 0 || n + 1 >= MAX_PATH) return false;
    if (saveOut) Copy(saveOut, save, n + 1);
    if (!vf2_layout_place(save, VF2_KIND_SKIN_TONES, out, cap, 0, link, link ? kSidecarPathCap : 0)) return false;
    if (folder) {
        unsigned cut = Length(out);
        while (cut > 0 && out[cut - 1] != '\\') --cut;
        if (cut < 2) return false;
        Copy(folder, out, cut - 1);
        folder[cut - 1] = 0;
    }
    return true;
}

// A link kept the file out of the save's own folder: the writer says where it went (save_layout.h).
static void LogLink(const char *link, const char *written) {
    char note[2 * kSidecarPathCap + 64];
    Log("%s", 0, 0, vf2_layout_link_note(link, written, note, sizeof(note)));
}

// An unreadable file that could not be set aside: the file, Windows' error, and that it was kept where it is
// (save_layout.h). Never silent.
static void LogAside(const char *path, DWORD error) {
    char note[VF2_LAYOUT_ASIDE_NOTE];
    Log("%s", 0, 0, vf2_layout_aside_note(path, error, note, sizeof(note)));
}

static void EnsureFolders(const char *tones) {
    char path[kSidecarPathCap];
    unsigned n = Length(tones);
    if (n + 1 >= kSidecarPathCap) return;
    Copy(path, tones, n + 1);
    unsigned cut = n;
    while (cut > 0 && path[cut - 1] != '\\') --cut;
    if (cut > 1) {
        path[cut - 1] = 0;
        vf2_long_CreateDirectory(path, 0);   // the Patcher Data folder, or the save's own Data (an existing one is fine)
        path[cut - 1] = '\\';
    }
    vf2_long_CreateDirectory(path, 0);
}

static bool EntryValid(const Entry &e) {
    if (e.slot < -1 || e.slot >= (int)SKIN_HOUSEHOLD_SLOTS || (e.gender != 0 && e.gender != 1) || e.name[25] != 0) return false;
    if (!((e.tone >= 1 && e.tone <= SKIN_TONE_COUNT) || e.tone == TONE_DEFAULT || e.tone == TONE_NONE)) return false;
    if (e.birth != TONE_NONE && !IsTone(e.birth)) return false;      // 15 since 2026-12-04; older files hold 0..10
    for (int k = 0; k < 2; ++k)
        if (e.gen[k] < 0 || e.gen[k] > (int)SKIN_TREE_GENERATIONS || e.place[k] < 0 || e.place[k] >= PLACES) return false;
    return true;
}

static int ReadSidecar(const char *path, Sidecar *out) {
    DWORD error = 0;
    HANDLE h = OpenForRead(path, &error);
    if (h == INVALID_HANDLE_VALUE) return OpenFailure(error);
    DWORD got = 0;
    BOOL ok = ReadFile(h, FileBuffer, kMaxFile, &got, 0);
    DWORD more = 0;
    unsigned char extra[1];
    BOOL okMore = TRUE;
    if (ok && got == kMaxFile) okMore = ReadFile(h, extra, 1, &more, 0);
    CloseHandle(h);
    if (!ok || !okMore) return FILE_SHUT;
    if (more) return FILE_DAMAGED;
    static const unsigned char magic[8] = { 'V', 'F', '2', 'S', 'K', 'I', 'N', 0 };
    static const unsigned char tag[8] = { 'V', 'F', '2', 'B', '2', '0', '0', 0 };
    if (got < kHeader + 8) return FILE_DAMAGED;
    for (unsigned k = 0; k < 8; ++k) if (FileBuffer[k] != magic[k] || FileBuffer[12 + k] != tag[k]) return FILE_DAMAGED;
    if (Get32(FileBuffer + 8) != kVersion || Get32(FileBuffer + 20) != got) return FILE_DAMAGED;
    unsigned count = Get32(FileBuffer + 48);
    if (count > kMaxEntries || got != kHeader + count * kEntry + 8) return FILE_DAMAGED;
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, got - 8);
    if (Get32(FileBuffer + got - 8) != (unsigned)sum || Get32(FileBuffer + got - 4) != (unsigned)(sum >> 32))
        return FILE_DAMAGED;
    for (unsigned i = 0; i < count; ++i) {
        Copy(&out->entries[i], FileBuffer + kHeader + i * kEntry, kEntry);
        if (!EntryValid(out->entries[i])) return FILE_DAMAGED;
    }
    out->saveHash = Get32(FileBuffer + 24) | ((unsigned long long)Get32(FileBuffer + 28) << 32);
    out->saveSize = Get32(FileBuffer + 32);
    out->generations = (int)Get32(FileBuffer + 36);
    out->parentSlot = (int)Get32(FileBuffer + 40);
    out->parentGender = (int)Get32(FileBuffer + 44);
    out->count = count;
    return FILE_OK;
}

static bool WriteSidecar(const char *path, const char *folder, const char *link, unsigned long long saveHash,
                         unsigned saveSize) {
    unsigned char *rec = Record(Generations());
    unsigned size = kHeader + EntryCount * kEntry + 8;
    Zero(FileBuffer, kHeader);
    Copy(FileBuffer, "VF2SKIN\0", 8);
    Put32(FileBuffer + 8, kVersion);
    Copy(FileBuffer + 12, "VF2B200\0", 8);
    Put32(FileBuffer + 20, size);
    Put32(FileBuffer + 24, (unsigned)saveHash);
    Put32(FileBuffer + 28, (unsigned)(saveHash >> 32));
    Put32(FileBuffer + 32, saveSize);
    Put32(FileBuffer + 36, (unsigned)Generations());
    Put32(FileBuffer + 40, rec ? (unsigned)I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_SLOT) : 0xFFFFFFFFu);
    Put32(FileBuffer + 44, rec ? (unsigned)I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_GENDER) : 0xFFFFFFFFu);
    Put32(FileBuffer + 48, EntryCount);
    Copy(FileBuffer + kHeader, Entries, EntryCount * kEntry);
    unsigned long long sum = Fnv(kFnvBasis, FileBuffer, size - 8);
    Put32(FileBuffer + size - 8, (unsigned)sum);
    Put32(FileBuffer + size - 4, (unsigned)(sum >> 32));
    EnsureFolders(folder);
    // its temporary file: beside it, or in the older place when that file's own place is a link (save_layout.h)
    char temp[kSidecarPathCap + 8], helperLink[kSidecarPathCap + 8];
    WriteError = ERROR_FILENAME_EXCED_RANGE;
    if (!vf2_layout_temp(path, link, ".tmp", temp, sizeof(temp), helperLink, sizeof(helperLink))) return false;
    HANDLE h = vf2_long_CreateFile(temp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) { WriteError = GetLastError(); return false; }
    WriteSize = size;
    BOOL ok = vf2_long_write_all(h, FileBuffer, size, &WriteDone, &WriteError);   // its error read at once
    CloseHandle(h);
    if (!ok) { vf2_long_DeleteFile(temp); return false; }
    if (!vf2_long_MoveFileEx(temp, path, MOVEFILE_REPLACE_EXISTING)) {
        WriteError = GetLastError();               // the file itself is kept as it was; the temporary file goes
        vf2_long_DeleteFile(temp);
        return false;
    }
    if (helperLink[0]) LogLink(helperLink, temp);   // its temporary file was written in the older place (a link)
    return true;
}

static bool MoveAside(const char *path) {
    char aside[kSidecarPathCap + 32];
    unsigned n = Length(path);
    DWORD error = ERROR_FILENAME_EXCED_RANGE;
    if (n >= 4 && n + 17 <= sizeof(aside)) {
        Copy(aside, path, n - 4);
        for (unsigned k = 1; k < 1000; ++k) {
            unsigned m = n - 4;
            static const char mid[] = ".unreadable-";
            Copy(aside + m, mid, sizeof(mid) - 1);
            m += sizeof(mid) - 1;
            char digits[4];
            unsigned d = 0, v = k;
            do { digits[d++] = (char)('0' + v % 10); v /= 10; } while (v);
            while (d) aside[m++] = digits[--d];
            Copy(aside + m, ".dat", 5);
            if (vf2_long_MoveFileEx(path, aside, 0)) return true;
            error = GetLastError();
            if (error != ERROR_ALREADY_EXISTS && error != ERROR_FILE_EXISTS) break;
        }
    }
    AsideError = error;
    LogAside(path, error);
    return false;
}

static bool SameFamily(const Sidecar &file) {
    unsigned char *rec = Record(Generations());
    if (!rec) return false;
    return file.generations == Generations()
        && file.parentSlot == I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_SLOT)
        && file.parentGender == I32(rec, SKIN_RECORD_PARENT1 + SKIN_PEEP_GENDER);
}

static void Adopt(const Sidecar &file) {
    ClearEntries();
    for (unsigned i = 0; i < file.count; ++i) Entries[i] = file.entries[i];
    EntryCount = file.count;
    NextPerson = 1;
    for (unsigned i = 0; i < EntryCount; ++i)
        if (Entries[i].person >= NextPerson) NextPerson = Entries[i].person + 1;
    Reindex();
}

static int Describes(const Sidecar &file, const char *save) {
    unsigned long long hash = 0;
    unsigned size = 0;
    int h = HashFile(save, &hash, &size);
    if (h == FILE_SHUT) return FILE_SHUT;
    return h == FILE_OK && file.saveHash == hash && file.saveSize == size ? FILE_OK : FILE_FOREIGN;
}

static int Classify(const char *path, const char *save, Sidecar *out) {
    int r = ReadSidecar(path, out);
    return r == FILE_OK ? Describes(*out, save) : r;
}

static void AfterLoad(void *state, int slot) {
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    Suspended = false;
    ClearEntries();
    if (!SidecarPath(state, slot, path, sizeof(path), save, folder)) { Reconcile(true); return; }
    unsigned long long hash = 0;
    unsigned size = 0;
    bool hashed = HashFile(save, &hash, &size) == FILE_OK;
    int r = ReadSidecar(path, &Loaded);
    B200Skin_Status.lastLoad = 4;
    if (r == FILE_SHUT) {
        Suspended = true;
        B200Skin_Status.lastLoad = 6;
        Log("slot %u: the skin tones' file could not be opened (in use?); it is left as it is and nobody is toned", (unsigned)slot);
        return;
    }
    if (r == FILE_DAMAGED) {
        bool moved = MoveAside(path);
        B200Skin_Status.lastLoad = moved ? 5 : 7;
        Log(moved ? "slot %u: an unreadable skin tones' file was moved aside"
                  : "slot %u: an unreadable skin tones' file could not be moved aside (Windows error %u); it is left as it is",
            (unsigned)slot, AsideError);
        if (!moved) { Suspended = true; return; }
    }
    if (r == FILE_OK && hashed && Loaded.saveHash == hash && Loaded.saveSize == size) {
        Adopt(Loaded);
        Reconcile(false);
        B200Skin_Status.lastLoad = 1;
        return;
    }
    if (hashed && SidecarPath(state, slot + (int)SKIN_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0)
        && ReadSidecar(backup, &BackupFile) == FILE_OK && BackupFile.saveHash == hash && BackupFile.saveSize == size) {
        Adopt(BackupFile);
        Reconcile(false);
        B200Skin_Status.lastLoad = 2;
        return;
    }
    if (r == FILE_OK && SameFamily(Loaded)) {
        Adopt(Loaded);
        Reconcile(false);
        B200Skin_Status.lastLoad = 3;
        return;
    }
    Reconcile(true);          // no file for this save: everybody of the family is given a random tone, once
}

static bool __fastcall GameStateLoad(void *state, void *, int slot) {
    bool loaded = NextLoad(state, slot);
    if (loaded && slot >= 1 && slot <= 5) { AfterLoad(state, slot); Prewarm(); }
    return loaded;
}

// b200kids.cpp RotateSidecars, for this folder (a save while the loaded save's file is shut never comes here).
static bool RotateSidecars(const char *path, const char *save, const char *backup, const char *backupSave) {
    int mine = Classify(path, save, &MineFile);
    bool backups = mine == FILE_FOREIGN && Describes(MineFile, backupSave) == FILE_OK;
    if (mine == FILE_SHUT) return false;
    int old = Classify(backup, backupSave, &OldFile);
    bool clear = old == FILE_MISSING;
    if (old == FILE_OK) clear = vf2_long_DeleteFile(backup) != 0;
    else if (old == FILE_DAMAGED || old == FILE_FOREIGN) clear = MoveAside(backup);
    vf2_layout_moved(backup);       // gone: the other place's earlier copy goes too, never read back (save_layout.h)
    if (mine == FILE_OK) {
        if (clear) vf2_long_MoveFileEx(path, backup, 0);
    } else if (backups) {
        vf2_long_DeleteFile(path);
    } else if (mine == FILE_DAMAGED || mine == FILE_FOREIGN) {
        if (!MoveAside(path)) return false;
    }
    vf2_layout_moved(path);         // rotated or set aside, maybe none written now: no earlier copy takes its place
    return true;
}

static bool __fastcall GameStateSave(void *state, void *, int slot) {
    if (slot <= 0) return NextSave(state, slot);       // 0 is the options; every save FILE has its own (N, N + 20)
    if (Suspended) {                                   // the loaded save's file is shut: no file of it is touched
        B200Skin_Status.lastSave = 4;
        return NextSave(state, slot);
    }
    char path[kSidecarPathCap], save[MAX_PATH], folder[kSidecarPathCap], link[kSidecarPathCap];
    char backup[kSidecarPathCap], backupSave[MAX_PATH];
    bool named = SidecarPath(state, slot, path, sizeof(path), save, folder, link)
        && SidecarPath(state, slot + (int)SKIN_SAVE_BACKUP_OFFSET, backup, sizeof(backup), backupSave, 0);
    bool writable = named && RotateSidecars(path, save, backup, backupSave);
    bool saved = NextSave(state, slot);
    if (!saved || !named) return saved;
    if (!writable) { B200Skin_Status.lastSave = 4; return saved; }
    Tidy();
    if (!EntryCount) { B200Skin_Status.lastSave = 2; return saved; }
    unsigned long long hash = 0;
    unsigned size = 0;
    if (HashFile(save, &hash, &size) == FILE_OK && WriteSidecar(path, folder, link, hash, size)) {
        B200Skin_Status.lastSave = 1;
        if (link[0]) LogLink(link, path);
    } else {
        B200Skin_Status.lastSave = 3;
        static char why[64];                        // static: the test build keeps the line's text
        Log("slot %u: the skin tones' file could not be written (%s)", (unsigned)slot, 0,
            vf2_long_write_why(why, sizeof(why), WriteError, WriteDone, WriteSize));
    }
    return saved;
}

// ================================================================ for Revive (vf2revive_b200.dll)
// At a death: the two bytes Revive keeps in its snapshot, packed: the tone (0 none yet, 1..10, 15 Default/Base Game) in
// bits 0..7 and the birth tone (0 none, 1..10, 15) in bits 8..15. -1 when Skin Tones is not installed (or this save's file is shut) or
// the slot holds nobody.
extern "C" __declspec(dllexport) int __cdecl B200Skin_ToneOf(int slot) {
    if (!B200Skin_Status.installed || Suspended) return -1;
    if (Worker(slot)) {                       // a visiting worker (the Family History's Staff record): no birth tone
        const int tone = WorkerToneOf(slot);
        return tone ? tone : -1;
    }
    Entry *e = Shown(slot);
    if (!e) return -1;
    return (int)e->tone | ((int)e->birth << 8);
}

// ================================================================ Twins and triplets, for the Family History log
// (vf2history_b200.dll; the log's English words live there): 1 Same tone, 2 Each inherits from the parents, 3 Each
// random.
// The outcome rolled for the conception under way of the mother in `motherSlot` (asked while the game's Impregnate
// runs, for the Conception record); 0 when no conception of hers is under way or Skin Tones is not installed.
// An event's conception (B200Skin_EventConceptionBegin) answers the same way while it is announced, unless its
// after-call will give the babies no tones from their parents (B200Skin_EventTonesRefused): then no outcome is used.
extern "C" __declspec(dllexport) int __cdecl B200Skin_ConceptionTwins(int motherSlot) {
    if (!B200Skin_Status.installed || Suspended || motherSlot < 0) return 0;
    const int outcome = motherSlot == ConceivingMother ? ConceivingOutcome
        : motherSlot == PendingMother && !PendingRefusal(motherSlot) ? PendingOutcome : 0;
    // Same tone, and no two of the babies identical (Fraternal Twins/Triplets): each inherits (BabiesMade)
    int babies[3];
    const int n = outcome == TWINS_SAME ? ConceptionBabies(motherSlot, babies) : 0;
    if (n < 2 || Alike(babies[0], babies[1]) || (n > 2 && (Alike(babies[0], babies[2]) || Alike(babies[1], babies[2]))))
        return outcome;
    return TWINS_INHERIT;
}
// The outcome that gave the twin or triplet in household slot `slot` their tone (for the Birth record): this
// session's, else the one kept in the file with them since the conception (MarkTwins); 0 for a single birth or anyone
// else.
extern "C" __declspec(dllexport) int __cdecl B200Skin_TwinsOutcome(int slot) {
    if (!B200Skin_Status.installed || Suspended || slot < 0 || slot >= (int)SKIN_HOUSEHOLD_SLOTS) return 0;
    if (BabyOutcome[slot]) return BabyOutcome[slot];
    const Entry *e = Exists(slot) ? SlotPerson(slot) : 0;
    return e ? TwinsMark(*e) : 0;
}

// ================================================================ an event's conception (owner items #8 and #9)
// The Custom Events pregnancy effect makes a couple's babies through the game's Impregnate itself, not through the two
// conception calls this DLL retargets (theMainScene's try-for-a-baby and the plans'), so their babies would get no
// tone at the conception: each would be a newcomer when first drawn (a random tone). It calls two exports, as the
// retargeted calls do the two halves themselves (Conceive):
//
// B200Skin_EventConceptionBegin, just BEFORE its Impregnate: rolls the conception's Twins and triplets outcome now, so
// the Family History DLL's Conception record, written while the game's Impregnate runs, names it (B200Skin_ConceptionTwins
// answers it for the carrier, as for a conception through a retargeted call). Writes nothing but this DLL's own note
// of the announcement (Pending*). Returns the outcome (1..3); 0 (nothing announced) when Skin Tones is not installed,
// the save's file is shut, the carrier is not in the house or already expecting, or the partner is not valid.
static bool PartnerOk(int motherSlot, int partnerSlot) {
    return partnerSlot == -1 || (partnerSlot != motherSlot && Exists(partnerSlot) && Villager(partnerSlot)[SKIN_VILLAGER_ACTIVE]);
}
extern "C" __declspec(dllexport) int __cdecl B200Skin_EventConceptionBegin(int motherSlot, int partnerSlot) {
    ForgetPending();
    if (!B200Skin_Status.installed || Suspended || !Exists(motherSlot)) return 0;
    const unsigned char *mother = Villager(motherSlot);
    if (!mother[SKIN_VILLAGER_ACTIVE] || !PartnerOk(motherSlot, partnerSlot)) return 0;
    if (I32(mother, SKIN_VILLAGER_PREGNANT)) {          // already expecting: her babies are not this conception's
        PendingMother = motherSlot;
        PendingExpecting = true;
        return 0;
    }
    PendingMother = motherSlot;
    PendingPartner = partnerSlot;
    PendingOutcome = TwinsOutcome();
    return PendingOutcome;
}

// B200Skin_EventConception, right AFTER its Impregnate, whether it succeeded or not (it forgets the announcement
// either way): `motherSlot` the partner who carries, `partnerSlot` the other partner (-1: none known). The
// babies of that conception (in the reserved slots, hidden until the birth) are given their tones NOW, by the baby rule
// from BOTH partners' tones (Inherit on ranks, Random Inheritance, and the Twins and triplets outcome: the one the Begin
// for the same carrier and partner rolled, never a second roll; without a Begin, one rolled now). Nothing depends on
// sex, so two women's baby inherits from both. This DLL makes nobody pregnant: it only reads the conception the game
// already made.
// What it writes: each baby's entry (the tone, and the same tone as the birth tone), the Twins and triplets mark of a
// multiple birth's babies (MarkTwins), all in this DLL's memory, saved in the save's Skin Tones file at the next save as
// every baby's; and the babies and twinBirths counts in B200Skin_Status. Nothing else.
// Returns the babies given their tones; 0 (nothing written) when Skin Tones is not installed, the save's file is shut,
// the mother is not in the house expecting, the partner is the mother or not in the house, no baby is waiting in the
// reserved slots, she was already expecting at the Begin (the effect's Impregnate made no babies of its own), the
// babies waiting are not shown to be hers (someone else in the house is expecting too), or any of them already has
// an entry (given their tones by a conception through a retargeted call, a second call, or kept in the save's Skin
// Tones file from before a load). The last three are logged.
extern "C" __declspec(dllexport) int __cdecl B200Skin_EventConception(int motherSlot, int partnerSlot) {
    const bool told = PendingMother >= 0 && PendingMother == motherSlot;
    const bool wasExpecting = told && PendingExpecting;
    const bool announced = told && !PendingExpecting && PendingPartner == partnerSlot;
    const int outcome = PendingOutcome;
    ForgetPending();
    if (!B200Skin_Status.installed || Suspended || !Exists(motherSlot)) return 0;
    const unsigned char *mother = Villager(motherSlot);
    if (!mother[SKIN_VILLAGER_ACTIVE] || !I32(mother, SKIN_VILLAGER_PREGNANT) || !PartnerOk(motherSlot, partnerSlot)) return 0;
    int babies[3];
    const int n = ConceptionBabies(motherSlot, babies);
    if (!n) return 0;
    int baby = -1;
    switch (EventRefusal(motherSlot, wasExpecting, babies, n, &baby)) {
    case EVENT_TONES_EXPECTING:
        Log("an event's conception: slot %u was already expecting at its Begin; her babies are left as they are",
            (unsigned)motherSlot);
        return 0;
    case EVENT_TONES_NOT_HERS:
        Log("an event's conception: the babies waiting may not be slot %u's (someone else is expecting); none is toned",
            (unsigned)motherSlot);
        return 0;
    case EVENT_TONES_KEPT:
        Log("an event's conception: the baby in slot %u already has its tone; none is toned", (unsigned)baby);
        return 0;
    }
    const int partner = partnerSlot == -1 ? 0 : KnownTone(Person(partnerSlot));
    return BabiesMade(mother, partner, announced ? outcome : TwinsOutcome());
}

// For the Family History DLL's Conception record (asked while the game's Impregnate runs, as B200Skin_ConceptionTwins
// is; the owner: everything is logged): why the after-call of the event's conception announced for the mother in
// `motherSlot` will give her babies no tones from their parents, so the record says so where the player reads it.
// 1 she was already expecting at the Begin, 2 someone else in the house is expecting too, 3 a baby waiting already
// has its tone; 0 when no event's conception is announced for her or nothing is refused. The log is English by
// design, so the words live in the Family History DLL. Reads only.
extern "C" __declspec(dllexport) int __cdecl B200Skin_EventTonesRefused(int motherSlot) {
    return PendingRefusal(motherSlot);
}

// ... and to give them back to the villager it revived (in `slot`), as they were. Nothing is logged. Returns 1 when
// given; 0 when Skin Tones is not installed or the values are not a tone's. A tone of 0 (none was held) is refused:
// the revived villager is then a newcomer (a random tone).
extern "C" __declspec(dllexport) int __cdecl B200Skin_ToneGive(int slot, int tone, int birth) {
    if (!B200Skin_Status.installed || Suspended || !Exists(slot)) return 0;
    if (!IsTone(tone)) return 0;
    if (birth != TONE_NONE && !IsTone(birth)) return 0;
    return Bind(slot, tone, birth ? birth : tone, 0) != 0;
}

// ================================================================ for Story / Cheat Upgrades
// Add children's Spawn child in house (the Virtual Families 1 Fun Patcher's Family page): the couple's own child it
// just made in household slot `slot` (the twelve-argument SpawnSpecificPeep, which no hook here sees) gets a tone now
// as a baby of theirs would: the baby rule (Newborn: the Virtual Villagers patcher's inheritance, or Random
// inheritance's share) from the parents in household slots `a` and `b` (one parent in the house stands for both, as
// Inherit treats a parent with no tone). The child then keeps it through the name it is given and its last name, as a
// random new person keeps theirs (Spawned). Nothing is logged here (the child's Arrived record names the tone).
// Returns the tone given (1..10 or 15); 0 when Skin Tones is not installed (or this save's file is shut) or the slot
// holds nobody. The sidecar file is written as before, at the game's next save.
extern "C" __declspec(dllexport) int __cdecl B200Skin_ToneInherit(int slot, int a, int b) {
    if (!B200Skin_Status.installed || Suspended || !Exists(slot)) return 0;
    const int father = a >= 0 && a != slot ? KnownTone(Person(a)) : 0;
    const int mother = b >= 0 && b != slot ? KnownTone(Person(b)) : 0;
    const int tone = Newborn(father, mother);
    if (!Bind(slot, tone, tone, 0)) return 0;
    Spawned[slot] = true;
    return tone;
}

// ================================================================ Reset to birth tone (Change Appearance's "Reset to
// Original", which asks for this by GetProcAddress, as the Virtual Villagers patcher's VvfpSkinToneReset)
// The family member in household slot `slot` gets their birth tone back (the tone they were born with or first given:
// 1..10 or 15) on every entry of that person, and an "Appearance changed" record ("Old skin tone" / "New skin tone",
// "How: Reset to birth tone") goes to the Family History log when its DLL is loaded and the tone shown changes. A skin
// tone change costs nothing (the owner, 2026-12-04: "Changing tone gender appearance is free"). Returns 1 when the
// birth tone is kept now (already or reset); 0 when Skin Tones is not installed (or this save's file is shut), the
// slot holds nobody, or no birth tone is kept.
// how: 1 = Reset to birth tone (the Family History DLL holds the log's English words)
typedef void (__cdecl *HistoryToneFn)(int slot, int oldTone, int newTone, int how);
extern "C" __declspec(dllexport) int __cdecl B200Skin_ToneReset(int slot) {
    if (!B200Skin_Status.installed || Suspended) return 0;
    Entry *e = Person(slot);
    if (!e || !IsTone(e->birth)) return 0;
    const unsigned char before = e->tone, birth = e->birth;
    const unsigned person = e->person;
    for (unsigned k = 0; k < EntryCount; ++k)
        if (&Entries[k] == e || (person && Entries[k].person == person)) Entries[k].tone = birth;
    const int shownBefore = IsTone(before) ? before : TONE_DEFAULT;
    if (shownBefore != birth) {
        HMODULE logs = GetModuleHandleW(L"vf2history_b200.dll");
        HistoryToneFn note = logs ? (HistoryToneFn)GetProcAddress(logs, "B200History_ToneChanged") : 0;
        if (note) note(slot, shownBefore, birth, 1);
    }
    return 1;
}

// A tone's name as the patcher and the logs write it: "Copper", or "Default/Base Game" (15, or 0 for none yet).
extern "C" __declspec(dllexport) const char *__cdecl B200Skin_ToneName(int tone) {
    return tone >= 1 && tone <= SKIN_TONE_COUNT ? SkinTones[tone].name : SkinTones[0].name;
}

// ================================================================ for Change Appearance's preview (vf2upgrades_b200.dll)
// One person's pictures of one row of a people sheet, recoloured in `tone` (1..10) exactly as the game draws them: the
// same masks (never changed), the same MakeRow. `sheet` is one of the sheets this DLL knows ("bigheads00.png",
// "bigheads10.png", "highrez_bodies_final2.png", ..., or a Holiday outfit's Details picture by its path under Images,
// "VillagerDetailBodies\Female\Body_50\Frame00.png", the whole picture); `pixels` (32 bits a pixel, `pitch` bytes a line, the colour
// channels in `rMask` / `gMask` / `bMask` and alpha in `aMask`, as GDI+'s 32bppARGB: 0xFF0000, 0xFF00, 0xFF,
// 0xFF000000) hold the sheet's own pixels from (`left`, `top`), `width` by `height`: one person's cells of one row
// (left a multiple of the person's width, width that width, top a multiple of the row height, height that height).
// They are recoloured in place. Returns 1 when recoloured; 0 (the pixels as they were) when Skin Tones is not
// installed, the tone is not one of the ten, the sheet or its mask is not the one this DLL proves, or the region is
// not one person's row. On the game's thread only (the recolour's colour table is not shared).
extern "C" __declspec(dllexport) int __cdecl B200Skin_TonePicture(const wchar_t *sheet, int left, int top, int width,
                                                                  int height, void *pixels, int pitch, unsigned rMask,
                                                                  unsigned gMask, unsigned bMask, unsigned aMask,
                                                                  int tone) {
    if (!B200Skin_Status.installed || Suspended || !sheet || !pixels || !CreateSurface || !FreeSurface) return 0;
    if (tone < 1 || tone > SKIN_TONE_COUNT || width <= 0 || height <= 0 || left < 0 || top < 0 || pitch < width * 4)
        return 0;
    for (int i = 0; i < SKIN_SHEET_COUNT; ++i) {
        const SkinSheetInfo &info = SkinSheetInfos[i];
        if (lstrcmpiW(info.file, sheet) != 0) continue;
        const int cellWidth = CellWidth(i, info.width), personWidth = PersonWidth(i, info.width);
        const int rowHeight = info.rows > 0 ? info.height / info.rows : 0;
        if (!cellWidth || !personWidth || rowHeight <= 0 || width != personWidth || height != rowHeight
            || left % personWidth || top % rowHeight || left + width > info.width || top + height > info.height
            || !PictureReady(i))
            return 0;
        SdlFormat format = {};
        format.bits = 32;
        format.bytes = 4;
        format.r = rMask; format.g = gMask; format.b = bMask; format.a = aMask;
        SdlSurface from = { 0, &format, width, height, pitch, pixels };
        SdlSurface *made = MakeRow(*Published(i), (unsigned)left, (unsigned)top, &from, 0, height, cellWidth,
                                   personWidth, (unsigned)tone, SkinColumns[i].lips);
        if (!made) return 0;
        for (int y = 0; y < height; ++y)
            CopyMemory((unsigned char *)pixels + y * pitch, (const unsigned char *)made->pixels + y * made->pitch,
                       (SIZE_T)width * 4);
        FreeSurface(made);
        return 1;
    }
    // A Holiday outfit's Details picture (bodies 50 to 53: "VillagerDetailBodies\Female\Body_50\Frame00.png", ...): the
    // whole picture, with the mask the game's own portrait draw uses (SwapHoliday).
    for (int k = 0; k < (int)SKIN_HOLIDAY_PORTRAIT_COUNT; ++k) {
        if (lstrcmpiW(SkinHolidayPortraits[k].file, sheet) != 0) continue;
        const int pic = PIC_PORTRAIT + k;
        if (left || top || width != SKIN_PORTRAIT || height != SKIN_PORTRAIT ||
            !FrameFileReady(SKIN_HOLIDAY_FRAME_COUNT + (unsigned)k) || !PictureReady(pic))
            return 0;
        SdlFormat format = {};
        format.bits = 32;
        format.bytes = 4;
        format.r = rMask; format.g = gMask; format.b = bMask; format.a = aMask;
        SdlSurface from = { 0, &format, width, height, pitch, pixels };
        SdlSurface *made = MakeRow(*Published(pic), 0, 0, &from, 0, height, width, width, (unsigned)tone, false);
        if (!made) return 0;
        for (int y = 0; y < height; ++y)
            CopyMemory((unsigned char *)pixels + y * pitch, (const unsigned char *)made->pixels + y * made->pitch,
                       (SIZE_T)width * 4);
        FreeSurface(made);
        return 1;
    }
    return 0;
}

// ================================================================ plan and install
static const unsigned kMaxWrites = 20;
struct HookWrite { unsigned va, len; bool data; unsigned char bytes[5], original[5]; };
struct Plan { HookWrite writes[kMaxWrites]; unsigned count; unsigned load, save; };

static void *const EntryHandlers[6] = { (void *)&BlitHook, (void *)&DrawVillagerHook, (void *)&DetailHook,
                                        (void *)&EventHook, (void *)&DrawParentHook, (void *)&DrawChildHook };
static void *const CallHandlers[6] = { (void *)&Carried1Hook, (void *)&Carried2Hook, (void *)&ConceiveMainHook,
                                       (void *)&ConceivePlanHook, (void *)&Rename1Hook, (void *)&Rename2Hook };

static HookWrite *AddWrite(Plan &plan, unsigned va, unsigned len, bool data) {
    if (plan.count >= kMaxWrites) return 0;
    HookWrite &w = plan.writes[plan.count++];
    Zero(&w, sizeof(w));
    w.va = va;
    w.len = len;
    w.data = data;
    return &w;
}

static unsigned PinOfSite(unsigned site) {
    for (unsigned e = 0; e < sizeof(SKIN_EVIDENCE) / sizeof(SKIN_EVIDENCE[0]); ++e)
        if (SKIN_EVIDENCE[e].site == site && SKIN_EVIDENCE[e].kind == 'L' && SKIN_EVIDENCE[e].offset == 0 &&
            PinAt[SKIN_EVIDENCE[e].pin])
            return SKIN_EVIDENCE[e].pin;
    return 0xFFFFFFFFu;
}

// A vtable slot holds the stock function, or a handler outside the executable (another companion's): either is
// chained to.
static bool SlotChain(unsigned slotVa, unsigned stock, unsigned *now) {
    *now = *(const unsigned *)slotVa;
    return *now == stock || (*now && !InImage(*now));
}

// The three-argument SpawnSpecificPeep (b200skin_spawn.h), found exactly once: the address of its one call, and in
// *next what it calls -- a function that starts as the twelve-argument SpawnSpecificPeep, or another companion's
// handler outside the executable. 0 when it is not so.
static unsigned FindSpawnCall(unsigned *next) {
    unsigned hits = 0, at = 0;
    for (unsigned r = 0; r < CodeCount && hits < 2; ++r) {
        unsigned h = 0;
        unsigned found = ScanPattern((const unsigned char *)Code[r].base, Code[r].size, kSpawnPin, kSpawnMask,
                                     SKIN_SPAWN_PIN_LEN, &h);
        if (h) { if (!hits) at = found; hits += h; }
    }
    unsigned target = 0;
    if (hits != 1 || !CallTarget(at + SKIN_SPAWN_CALL, &target)) return 0;
    if (InImage(target)) {
        if (!Inside(target, SKIN_SPAWN_TARGET_HEAD_LEN)) return 0;
        for (unsigned k = 0; k < SKIN_SPAWN_TARGET_HEAD_LEN; ++k)
            if (((const unsigned char *)target)[k] != kSpawnTargetHead[k]) return 0;
    } else if (!target) {
        return 0;
    }
    *next = target;
    return at + SKIN_SPAWN_CALL;
}

// CVillagerManager::SpawnTempWorkersDoing (b200lastnames_staff.h, the Last Names DLL's pin), found exactly once: the
// address of its CVillager::Init call, and in *next what it calls -- Init (its first instructions as pinned) or another
// companion's handler outside the executable (the Last Names DLL's). 0 when it is not so.
static unsigned FindStaffCall(unsigned *next) {
    unsigned hits = 0, at = 0;
    for (unsigned r = 0; r < CodeCount && hits < 2; ++r) {
        unsigned h = 0;
        unsigned found = ScanPattern((const unsigned char *)Code[r].base, Code[r].size, kStaffPin, kStaffMask,
                                     LN_STAFF_PIN_LEN, &h);
        if (h) { if (!hits) at = found; hits += h; }
    }
    unsigned target = 0;
    if (hits != 1 || !CallTarget(at + LN_STAFF_CALL_INIT, &target)) return 0;
    if (InImage(target)) {
        if (!Inside(target, LN_STAFF_INIT_HEAD_LEN)) return 0;
        for (unsigned k = 0; k < LN_STAFF_INIT_HEAD_LEN; ++k)
            if (((const unsigned char *)target)[k] != kStaffInitHead[k]) return 0;
    } else if (!target) {
        return 0;
    }
    *next = target;
    return at + LN_STAFF_CALL_INIT;
}

// Builds every write and the trampolines (the trampolines are this DLL's memory; nothing of the game is written here).
static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    const unsigned entries = sizeof(SKIN_ENTRY_HOOKS) / sizeof(SKIN_ENTRY_HOOKS[0]);
    const unsigned calls = sizeof(SKIN_CALL_HOOKS) / sizeof(SKIN_CALL_HOOKS[0]);
    if (entries != 6 || calls != 6) return false;
    unsigned char *t = Trampolines;
    for (unsigned h = 0; h < entries; ++h) {
        const SkinEntryHook &hook = SKIN_ENTRY_HOOKS[h];
        unsigned entry = Sites[hook.site];
        unsigned pin = PinOfSite(hook.site);
        if (pin >= kPinCount || hook.steal < 5 || hook.steal > 16) return false;
        for (unsigned k = 0; k < hook.steal; ++k)     // the stolen bytes are exactly the proved ones
            if (SKIN_PINS[pin].mask[k] || ((const unsigned char *)entry)[k] != SKIN_PINS[pin].bytes[k]) return false;
        EntryNext[h] = t;
        Copy(t, (const void *)entry, hook.steal);    // whole, position-independent instructions (the prover)
        t[hook.steal] = 0xE9;
        *(int *)(t + hook.steal + 1) = (int)((entry + hook.steal) - ((unsigned)t + hook.steal + 5));
        t += 32;
        HookWrite *w = AddWrite(plan, entry, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE9;
        *(int *)(w->bytes + 1) = (int)((unsigned)EntryHandlers[h] - (entry + 5));
    }
    for (unsigned h = 0; h < calls; ++h) {
        const SkinCallHook &hook = SKIN_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        if (*(const unsigned char *)site != 0xE8) return false;
        unsigned now = site + 5 + *(const unsigned *)(site + 1);
        // the stock function (or a thunk or wrapper of it), or a companion's handler of it
        if (InImage(now) && !Reaches(now, Sites[hook.function])) return false;
        CallNext[h] = now;
        HookWrite *w = AddWrite(plan, site, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE8;
        *(int *)(w->bytes + 1) = (int)((unsigned)CallHandlers[h] - (site + 5));
    }
    // the random new people's call: on its own, so an executable without the site still gets every tone as before
    SpawnSite = SpawnNext = 0;
    unsigned spawnNext = 0, spawnSite = FindSpawnCall(&spawnNext);
    if (spawnSite) {
        HookWrite *w = AddWrite(plan, spawnSite, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE8;
        *(int *)(w->bytes + 1) = (int)((unsigned)&SpawnHook - (spawnSite + 5));
        SpawnSite = spawnSite;
        SpawnNext = spawnNext;
    } else {
        Log("the random new people's call was not found: they get a tone when first drawn");
    }
    // the visiting workers' call: on its own too (without it a worker gets a random tone when first drawn)
    StaffSite = StaffNext = 0;
    unsigned staffNext = 0, staffSite = FindStaffCall(&staffNext);
    if (staffSite) {
        HookWrite *w = AddWrite(plan, staffSite, 5, false);
        if (!w) return false;
        w->bytes[0] = 0xE8;
        *(int *)(w->bytes + 1) = (int)((unsigned)&StaffStub - (staffSite + 5));
        StaffSite = staffSite;
        StaffNext = staffNext;
    } else {
        Log("the visiting workers' call was not found: they get a tone when first drawn");
    }
    unsigned vt = SITE(GS_VTABLE);
    if (!SlotChain(vt + SKIN_GS_LOAD_VSLOT, SITE(GS_LOAD), &plan.load)) return false;
    if (!SlotChain(vt + SKIN_GS_SAVE_VSLOT, SITE(GS_SAVE), &plan.save)) return false;
    HookWrite *wl = AddWrite(plan, vt + SKIN_GS_LOAD_VSLOT, 4, true);
    HookWrite *ws = AddWrite(plan, vt + SKIN_GS_SAVE_VSLOT, 4, true);
    if (!wl || !ws) return false;
    *(unsigned *)wl->bytes = (unsigned)&GameStateLoad;
    *(unsigned *)ws->bytes = (unsigned)&GameStateSave;
    return true;
}

// 0 = setting off (nothing planned); -1 = could not be proved (nothing planned); 1 = planned.
static int BuildPlan(bool enabled, Plan &plan) {
    plan.count = 0;
    if (!enabled) return 0;
    if (!Resolve()) return -1;
    DWORD old = 0;
    if (!VirtualProtect(Trampolines, sizeof(Trampolines), PAGE_EXECUTE_READWRITE, &old)) return -1;
    if (!PlanHooks(plan)) { Log("the hooks could not be planned"); return -1; }
    FlushInstructionCache(GetCurrentProcess(), Trampolines, sizeof(Trampolines));
    return 1;
}

static bool WriteCode(const HookWrite &w, const unsigned char *bytes) {
    DWORD old = 0;
    if (!VirtualProtect((void *)w.va, w.len, w.data ? PAGE_READWRITE : PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < w.len; ++i) ((volatile unsigned char *)w.va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)w.va, w.len, old, &ignored);
    if (!w.data) FlushInstructionCache(GetCurrentProcess(), (void *)w.va, w.len);
    return restored != FALSE;
}

// All or nothing.
static bool Apply(Plan &plan) {
    NextLoad = (GameStateSlotFn)plan.load;
    NextSave = (GameStateSlotFn)plan.save;
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < w.len; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        if (!WriteCode(w, w.bytes)) {
            Log("a write failed; restoring the earlier writes");
            // this write too: it may be in place with only its page's protection not put back
            for (unsigned j = 0; j <= i; ++j) WriteCode(plan.writes[j], plan.writes[j].original);
            B200Skin_Status.writeMask = 0;
            return false;
        }
        B200Skin_Status.writeMask |= 1u << i;
    }
    return true;
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"vf2skin.ini");
    return GetPrivateProfileIntW(L"Patches", L"SkinTones", 0, path) == 1;
}

// A small number file beside this DLL ("<digits>" and an optional line end): the number, or -1 when it is missing or
// anything else.
static int NumberFile(const wchar_t *name) {
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, name);
    unsigned size = 0;
    unsigned char *text = ReadWhole(path, &size, 64);
    if (!text) return -1;
    int value = 0;
    unsigned k = 0, digits = 0;
    while (k < size && text[k] >= '0' && text[k] <= '9' && digits < 3) { value = value * 10 + (text[k] - '0'); ++k; ++digits; }
    while (k < size && (text[k] == '\r' || text[k] == '\n' || text[k] == ' ')) ++k;
    VirtualFree(text, 0, MEM_RELEASE);
    return digits && k == size ? value : -1;
}

// vf2skin_preferred.txt beside this DLL: "0" (no preference), "1".."10" or "15" (Default/Base Game); missing or
// anything else: none.
static int PreferredSetting() {
    const int tone = NumberFile(L"vf2skin_preferred.txt");
    return IsTone(tone) ? tone : 0;
}

// vf2skin_random_inheritance.txt beside this DLL: Random Inheritance's chance, "0".."100"; missing or anything else: off.
static unsigned RandomSetting() {
    const int percent = NumberFile(L"vf2skin_random_inheritance.txt");
    return percent >= 1 && percent <= 100 ? (unsigned)percent : 0u;
}

// vf2skin_twins.txt beside this DLL: the Twins and triplets weights "<same> <inherit> <random>", whole numbers apart by
// spaces, tabs or commas, each held to 0..100 (skin_tone_twins.h vvfp_skin_tone_twins_parse). Missing or anything
// else: 100 0 0, the rule before (twins and triplets copy the first baby).
static void TwinsSetting(unsigned out[3]) {
    out[0] = TWINS_MAX;
    out[1] = out[2] = 0;
    wchar_t path[MAX_PATH];
    Append(path, MAX_PATH, Folder, L"vf2skin_twins.txt");
    unsigned size = 0;
    unsigned char *text = ReadWhole(path, &size, 64);
    if (!text) return;
    unsigned got[3], i = 0;
    bool ok = true;
    for (unsigned k = 0; k < 3 && ok; ++k) {
        while (i < size && (text[i] == ' ' || text[i] == '\t' || text[i] == ',')) ++i;
        unsigned value = 0, digits = 0;
        for (; i < size && text[i] >= '0' && text[i] <= '9'; ++i, ++digits)
            if (value <= TWINS_MAX) value = value * 10 + (unsigned)(text[i] - '0');
        if (!digits) ok = false;
        got[k] = value > TWINS_MAX ? (unsigned)TWINS_MAX : value;
    }
    while (ok && i < size && (text[i] == '\r' || text[i] == '\n' || text[i] == ' ' || text[i] == '\t')) ++i;
    if (ok && i == size) for (unsigned k = 0; k < 3; ++k) out[k] = got[k];
    VirtualFree(text, 0, MEM_RELEASE);
}

static bool Folders() {
    HMODULE self = 0;              // this DLL, from one of its own addresses (whoever loaded it, however)
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            (LPCWSTR)&B200Skin_Status, &self))
        self = ThisModule;
    DWORD n = GetModuleFileNameW(self, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    while (n && Folder[n - 1] != L'\\') --n;
    if (!n) return false;
    Folder[n] = 0;
    n = GetModuleFileNameW(0, GameFolder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    while (n && GameFolder[n - 1] != L'\\') --n;
    if (!n) return false;
    GameFolder[n] = 0;
    return true;
}

// Called once by the executable's loader (the .vf2skin byte), before the game loop starts.
extern "C" __declspec(dllexport) int __cdecl B200Skin_Startup() {
    static bool started = false;
    if (started) return (int)B200Skin_Status.installed;
    started = true;
    if (!Folders()) return 0;
    bool on = SettingOn();
    B200Skin_Status.requested = on ? 1u : 0u;
    if (!on) return 0;
    PreferredTone = PreferredSetting();
    B200Skin_Status.preferred = (unsigned)PreferredTone;
    RandomPercent = RandomSetting();
    B200Skin_Status.randomPercent = RandomPercent;
    TwinsSetting(TwinsWeight);
    for (unsigned k = 0; k < 3; ++k) B200Skin_Status.twins[k] = TwinsWeight[k];
    HMODULE sdl = GetModuleHandleW(L"SDL2.dll");
    if (sdl) {
        CreateSurface = (CreateSurfaceFn)GetProcAddress(sdl, "SDL_CreateRGBSurface");
        FreeSurface = (FreeSurfaceFn)GetProcAddress(sdl, "SDL_FreeSurface");
    }
    if (!CreateSurface || !FreeSurface) { Log("SDL2.dll is not as expected: installing nothing"); return 0; }
    static Plan plan;
    int built = BuildPlan(true, plan);
    if (built < 0) { Log("the executable could not be proved: installing nothing"); return 0; }
    B200Skin_Status.resolved = 1;
    Seed();
    ClearEntries();
    if (Apply(plan)) {
        B200Skin_Status.installed = 1;
        B200Skin_Status.spawnHooked = SpawnSite ? 1u : 0u;
        B200Skin_Status.staffHooked = StaffSite ? 1u : 0u;
        StartWarm();
        Log("Skin Tones installed");
    }
    return (int)B200Skin_Status.installed;
}

BOOL WINAPI DllMain(HINSTANCE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = module;
        DisableThreadLibraryCalls(module);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200SKIN_TEST
// The resolver's scan, so the emulated tests can answer it in Python (the real scan runs in one scenario too).
extern "C" __declspec(dllexport) unsigned __cdecl B200Skin_TestScanAddress() { return (unsigned)&ScanPattern; }
#endif
