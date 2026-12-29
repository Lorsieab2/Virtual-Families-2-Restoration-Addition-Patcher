// vf2lastnames_b200.dll -- "Last Names", the companion DLL for the B200 Virtual Families 2 executable. One feature,
// one DLL: nothing else is installed here. The rules are src/vf2_last_names.py (the same rules in Python, which the
// patcher's Last Names window uses), the design docs/LAST_NAMES.md; both are the Virtual Villagers patcher's Last
// Names (native/vvfp_last_names/vvfp_last_names.c of v1.35.101) on Virtual Families 2.
//
// Virtual Families 2 has no last names of its own (a family member has one name, CVillagerBio+10h char[25]). This DLL
// gives each new family member one, the moment the game makes them, before the game copies the name anywhere:
//
//   * a BIRTH (CVillager::Impregnate's three CFamilyTree::AddOffspring calls, the mother in edi): the family name by
//     the parents' rules -- the father's (the default), the mother's, a fair coin between the two, a draw from the
//     pool, or a draw from the names the family has ever used. A parent's own rule always beats the family rule; when
//     the parents' own rules disagree, a fair coin for each child picks one of them. "From the father" and "From the
//     mother" never give the other parent's last name; a father the game does not know leaves the mother's;
//   * a MARRIED-IN SPOUSE (CDatingScene's CFamilyTree::UpdateParents call) and a FOUNDER (CAdoptionScene's
//     StartFamilyTree call): a last name drawn at random from the pool (b200lastnames_pool.h: the owner's list and
//     the Virtual Villagers games' names), every name that fits equally likely;
//   * an ADOPTED CHILD (The Little Visitor 1 and 2, Adoption Services: their AddOffspring calls; the owner,
//     2026-12-03): the family's last name -- the one a baby of the current generation's couple (the current record's
//     two parents, living or not) would get by the same rules; when that gives none (the parent the rule names has
//     none, or no couple), the family's name: the founder's last name, else the current head of the family's.
//
// A last name is added only when "<name> <last name>" fits 18 bytes in the save's stored form (src/vf2_game_text: a
// Windows-1252 letter one byte, anything else UTF-8); a name that already has a space (the player typed a last name)
// or is a long name's short form ("...") is kept as it is. The random numbers are this DLL's own (xorshift), so the
// game's rand() is never called more or less often.
//
// The rules are read, at each new person, from the slot's record (src/vf2_last_names.py):
//   <save folder>\Virtual Families 2 Patcher\Save <N>\Data\Last Names\Virtual Families 2 Last Names - Save <N>.dat
// and every last name given is added to its "used" lines (only ever added). Without a record the rule is From the
// father. A new family's set-aside of the earlier family's record that fails leaves that record unchanged and the new
// family's lines in "... - Save <N> (waiting to be set aside).dat" beside it until it can be moved (Waiting; logged in
// vf2lastnames.log beside the DLL); the Number Names file the same (SetAside).
//
// The B200 executable is RELOCATED and each matrix variant links to different addresses, so this DLL holds NO game
// address: b200lastnames_sites.h (generated and proved by runtime/tools/gen_b200_lastnames_sites.py) holds pinned
// runs with wildcards, and Resolve() finds every run exactly once in the live image. The executable's dormant
// loader (.vf2lnam byte, 0 as built) loads this DLL only when the patcher setting is on, AFTER the Family History DLL
// (which retargets three of the same calls and requires the stock target), and calls B200LastNames_Startup() once.
// Installing is: setting -> resolve -> plan -> apply, all or nothing; each hooked call may go to the stock function
// or to a handler outside the executable (another companion's), and the handler here calls whichever it found.
//
// NUMBER DUPLICATE NAMES AUTOMATICALLY (docs/NUMBER_NAMES.md): while vf2numbers.ini beside this DLL says [Patches]
// NumberNamesAutomatically=1, this DLL loads vf2numbers_b200.dll from its own folder and, right after a baby's last
// name (each birth's AddOffspring call, before the call), asks it for the baby's number: a baby named like a living
// family member takes the next number ("Chip Kenobi" is born "Chip Kenobi II"), written into the baby's name before
// the Family Tree, Up to 28 Children's record or any log sees it. The Virtual Villagers patcher's companion that names
// a baby calls its "VVFP Number Names.dll" at the same point, right after the last-name rule. Everyone else living at
// home is read from the household array the baby is in (its slot field gives its place; every other villager there
// is checked to hold its own place).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "b200lastnames_sites.h"
#include "b200lastnames_pool.h"
#include "b200lastnames_staff.h"      // the Maid's and the Gardener's site (runtime/b200_staff_sites.py)
#include "b200unicode_text.h"    // the stored form (Encode / Decode), as every B200 companion reads names
#include "../common/long_path.h"   // a file past MAX_PATH (a deep save folder) by its long form
#include "../common/save_layout.h"  // where the file is: its longer place or its short name

// ---------------------------------------------------------------- status
struct LnStatus {
    unsigned magic, version, requested, resolved, installed, writeMask, births, arrivals, given, numbered;
};
extern "C" __declspec(dllexport) volatile LnStatus B200LastNames_Status = { LN_STATUS_MAGIC, 1u, 0, 0, 0, 0, 0, 0, 0,
                                                                            0 };

static unsigned Sites[LN_SITE_COUNT];
#define SITE(name) (Sites[LN_SITE_##name])
static HMODULE ThisModule;
static wchar_t Folder[MAX_PATH];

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
static unsigned Len(const char *s, unsigned max) { unsigned n = 0; while (n < max && s[n]) ++n; return n; }
static bool Same(const unsigned char *a, unsigned an, const unsigned char *b, unsigned bn) {
    if (an != bn) return false;
    for (unsigned i = 0; i < an; ++i) if (a[i] != b[i]) return false;
    return true;
}
static int I32(const void *p, unsigned off) { return *(const int *)((const unsigned char *)p + off); }

// The DLL's own random numbers (never the game's rand()): xorshift32, seeded once at startup.
static unsigned Rng = 0x9E3779B9u;
static unsigned NextRandom() {
    unsigned x = Rng ? Rng : 0x9E3779B9u;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    Rng = x;
    return x;
}
static unsigned Below(unsigned n) { return n ? NextRandom() % n : 0; }

// ================================================================ names (the stored form)
static const unsigned kNameMax = 48;            // a stored name or last name here (the field holds 24)
struct Name { unsigned char b[kNameMax + 1]; unsigned n; };

static void SetName(Name &out, const unsigned char *s, unsigned n) {
    if (n > kNameMax) n = kNameMax;
    Copy(out.b, s, n);
    out.b[n] = 0;
    out.n = n;
}

// UTF-8 (the record's text) into the stored form; false when it is not valid UTF-8 or too long.
static bool FromUtf8(const unsigned char *s, unsigned n, Name &out) {
    unsigned cps[64];
    unsigned count = 0;
    for (unsigned i = 0; i < n;) {
        unsigned cp = 0, k = ut::Utf8Seq(s + i, n - i, &cp);
        if (!k || count >= 64) return false;
        cps[count++] = cp;
        i += k;
    }
    int len = ut::Encode(cps, count, out.b, kNameMax);
    if (len < 0) return false;
    out.n = (unsigned)len;
    out.b[out.n] = 0;
    return true;
}

static bool IsNumeral(const unsigned char *w, unsigned n) {
    if (!n) return false;
    for (unsigned i = 0; i < n; ++i) {
        unsigned char c = w[i];
        if (c != 'I' && c != 'V' && c != 'X' && c != 'L' && c != 'C' && c != 'D' && c != 'M') return false;
    }
    return true;
}

static bool EndsWithMark(const unsigned char *s, unsigned n) {
    return n >= 3 && s[n - 1] == '.' && s[n - 2] == '.' && s[n - 3] == '.';
}
static bool HasSpace(const unsigned char *s, unsigned n) { for (unsigned i = 0; i < n; ++i) if (s[i] == ' ') return true; return false; }

// ================================================================ the record
static const unsigned kMaxPersons = 64, kMaxWhole = 64, kMaxUsed = 256;
struct Person { Name name; int head, body, gender; char rule; };
struct Record {
    bool present;
    char rule;                                   // 'f' father, 'm' mother, 'r' 50:50, 'v' used names; 0 none
    Person persons[kMaxPersons]; unsigned personCount;
    Name whole[kMaxWhole]; unsigned wholeCount;
    Name used[kMaxUsed]; unsigned usedCount;
    Name staff[2]; bool staffHave[2];            // the Maid's (0) and the Gardener's (1) last name
};
static const char *const kStaffRoles[2] = { "maid", "gardener" };
static Record Rec;
static const unsigned kRecordMax = 65536;
static unsigned char RecordText[kRecordMax + 1];
static unsigned RecordSize;

static char RuleOf(const unsigned char *s, unsigned n, bool own) {
    struct { const char *word; char rule; bool ownOnly; } rules[] = {
        { "father", 'f', false }, { "mother", 'm', false }, { "random", 'r', false }, { "village", 'v', false },
        { "list", 'l', true },
    };
    for (unsigned r = 0; r < sizeof(rules) / sizeof(rules[0]); ++r) {
        unsigned k = Len(rules[r].word, 16);
        if (k == n && Same(s, n, (const unsigned char *)rules[r].word, k) && (own || !rules[r].ownOnly)) return rules[r].rule;
    }
    return 0;
}

static bool ParseInt(const unsigned char *s, unsigned n, int *out) {
    if (!n) return false;
    bool neg = s[0] == '-';
    unsigned i = neg ? 1 : 0, v = 0;
    if (i >= n) return false;
    for (; i < n; ++i) {
        if (s[i] < '0' || s[i] > '9' || v > 100000000u) return false;
        v = v * 10 + (s[i] - '0');
    }
    *out = neg ? -(int)v : (int)v;
    return true;
}

static void AddUsed(Record &r, const Name &n) {
    for (unsigned i = 0; i < r.usedCount; ++i) if (Same(r.used[i].b, r.used[i].n, n.b, n.n)) return;
    if (r.usedCount < kMaxUsed) r.used[r.usedCount++] = n;
}

// The record's text (RecordText, RecordSize bytes) into r (src/vf2_last_names.parse_record: a damaged line of a known
// kind is left out; two "person" lines for one person that disagree give none).
static void ParseRecord(Record &r) {
    Zero(&r, sizeof(r));
    static const char header[] = "VF2 LAST NAMES v1";
    unsigned h = sizeof(header) - 1, at = 0;
    if (RecordSize < h || !Same(RecordText, h, (const unsigned char *)header, h)) return;
    at = h;
    if (at < RecordSize && RecordText[at] == '\r') ++at;
    if (at >= RecordSize || RecordText[at] != '\n') return;
    ++at;
    r.present = true;
    bool clash[kMaxPersons];
    for (unsigned i = 0; i < kMaxPersons; ++i) clash[i] = false;
    while (at < RecordSize) {
        unsigned end = at;
        while (end < RecordSize && RecordText[end] != '\n') ++end;
        unsigned stop = end;
        if (stop > at && RecordText[stop - 1] == '\r') --stop;
        unsigned tabs[8], tc = 0;
        for (unsigned i = at; i < stop && tc < 8; ++i) if (RecordText[i] == '\t') tabs[tc++] = i;
        const unsigned char *line = RecordText + at;
        unsigned kind = tc ? tabs[0] - at : stop - at;
        if (tc == 1 && kind == 4 && Same(line, 4, (const unsigned char *)"rule", 4)) {
            char rule = RuleOf(RecordText + tabs[0] + 1, stop - tabs[0] - 1, false);
            if (rule) r.rule = rule;
        } else if (tc == 1 && kind == 5 && Same(line, 5, (const unsigned char *)"whole", 5) && r.wholeCount < kMaxWhole) {
            Name n;
            if (stop > tabs[0] + 1 && FromUtf8(RecordText + tabs[0] + 1, stop - tabs[0] - 1, n)) r.whole[r.wholeCount++] = n;
        } else if (tc == 1 && kind == 4 && Same(line, 4, (const unsigned char *)"used", 4)) {
            Name n;
            unsigned s = tabs[0] + 1;
            if (stop > s && FromUtf8(RecordText + s, stop - s, n) && !HasSpace(n.b, n.n) && n.n <= kNameRoom - 2)
                AddUsed(r, n);
        } else if (tc == 2 && kind == 5 && Same(line, 5, (const unsigned char *)"staff", 5)) {
            // staff<TAB>maid|gardener<TAB><last name>: the first line of a role counts
            const unsigned char *role = RecordText + tabs[0] + 1;
            unsigned rn = tabs[1] - tabs[0] - 1, s = tabs[1] + 1;
            for (unsigned k = 0; k < 2; ++k) {
                unsigned kn = Len(kStaffRoles[k], 16);
                Name n;
                if (rn == kn && Same(role, rn, (const unsigned char *)kStaffRoles[k], kn) && !r.staffHave[k] &&
                    stop > s && FromUtf8(RecordText + s, stop - s, n) && !HasSpace(n.b, n.n) && n.n <= kNameRoom - 2) {
                    r.staff[k] = n;
                    r.staffHave[k] = true;
                }
            }
        } else if (tc == 5 && kind == 6 && Same(line, 6, (const unsigned char *)"person", 6)) {
            Person p;
            Zero(&p, sizeof(p));
            unsigned sexAt = tabs[3] + 1;
            bool ok = tabs[1] > tabs[0] + 1 && FromUtf8(RecordText + tabs[0] + 1, tabs[1] - tabs[0] - 1, p.name)
                      && ParseInt(RecordText + tabs[1] + 1, tabs[2] - tabs[1] - 1, &p.head)
                      && ParseInt(RecordText + tabs[2] + 1, tabs[3] - tabs[2] - 1, &p.body)
                      && tabs[4] == sexAt + 1 && (RecordText[sexAt] == 'M' || RecordText[sexAt] == 'F');
            p.gender = RecordText[sexAt] == 'F' ? 1 : 0;
            p.rule = ok ? RuleOf(RecordText + tabs[4] + 1, stop - tabs[4] - 1, true) : 0;
            if (ok && p.rule) {
                bool known = false;
                for (unsigned i = 0; i < r.personCount; ++i) {
                    Person &q = r.persons[i];
                    if (Same(q.name.b, q.name.n, p.name.b, p.name.n) && q.head == p.head && q.body == p.body &&
                        q.gender == p.gender) {
                        if (q.rule != p.rule) clash[i] = true;
                        known = true;
                    }
                }
                if (!known && r.personCount < kMaxPersons) r.persons[r.personCount++] = p;
            }
        }
        at = end + 1;
    }
    unsigned k = 0;
    for (unsigned i = 0; i < r.personCount; ++i) if (!clash[i]) r.persons[k++] = r.persons[i];
    r.personCount = k;
}

// A person's own rule (0 none; src/vf2_last_names.own_rule): the line whose name, head, body and sex all match; else,
// as a person's looks change and they stay the same person (a new outfit changes the body, a new hairstyle the head,
// and the Family Tree keeps the look a person had when it recorded them), the lines with their name and sex: the rule
// they all give, else the one their lines with the same head give, else the one those with the same body give.
static char OwnRule(const Record &r, const unsigned char *name, unsigned n, int head, int body, int gender) {
    char any = 0, byHead = 0, byBody = 0;
    bool anyMixed = false, headMixed = false, bodyMixed = false;
    for (unsigned i = 0; i < r.personCount; ++i) {
        const Person &p = r.persons[i];
        if (!Same(p.name.b, p.name.n, name, n) || p.gender != gender) continue;
        if (p.head == head && p.body == body) return p.rule;
        if (any && any != p.rule) anyMixed = true;
        any = any ? any : p.rule;
        if (p.head == head) { if (byHead && byHead != p.rule) headMixed = true; byHead = byHead ? byHead : p.rule; }
        if (p.body == body) { if (byBody && byBody != p.rule) bodyMixed = true; byBody = byBody ? byBody : p.rule; }
    }
    if (!anyMixed) return any;
    if (byHead && !headMixed) return byHead;
    if (byBody && !bodyMixed) return byBody;
    return 0;
}

// The last name a stored name carries (src/vf2_last_names.last_of): the last word after the first that is no Roman
// numeral; none for a one-word name or a name the record says is one first name.
static void LastOf(const Record &r, const unsigned char *s, unsigned n, Name &out) {
    out.n = 0; out.b[0] = 0;
    unsigned end = n;
    for (;;) {                                   // drop trailing numerals
        unsigned sp = end;
        while (sp > 0 && s[sp - 1] != ' ') --sp;
        if (sp == 0 || !IsNumeral(s + sp, end - sp)) break;
        end = sp - 1;
    }
    for (unsigned i = 0; i < r.wholeCount; ++i) if (Same(r.whole[i].b, r.whole[i].n, s, end)) return;
    unsigned sp = end;
    while (sp > 0 && s[sp - 1] != ' ') --sp;
    if (sp == 0 || sp >= end) return;
    SetName(out, s + sp, end - sp);
}

// "<first> <last>" in the stored form, if it fits kNameRoom bytes; false otherwise.
static bool Joined(const unsigned char *first, unsigned fn, const Name &last, unsigned char *out, unsigned *outLen) {
    unsigned cps[96];
    unsigned a = ut::Decode(first, fn, cps, 40);
    if (a >= 40) return false;
    cps[a++] = ' ';
    unsigned b = ut::Decode(last.b, last.n, cps + a, 40);
    if (b >= 40) return false;
    int len = ut::Encode(cps, a + b, out, kNameRoom);
    if (len < 0) return false;
    *outLen = (unsigned)len;
    return true;
}

static bool Fits(const unsigned char *first, unsigned fn, const Name &last) {
    unsigned char out[kNameRoom + 8];
    unsigned len = 0;
    return last.n && Joined(first, fn, last, out, &len);
}

// A usable last name: one word, no "%" and no mark.
static bool Usable(const Name &last) {
    if (!last.n || HasSpace(last.b, last.n)) return false;
    for (unsigned i = 0; i < last.n; ++i) if (last.b[i] == '%' || last.b[i] < 0x20 || last.b[i] == '\t') return false;
    return !EndsWithMark(last.b, last.n);
}

// The pool a random last name is drawn from: the patcher's own, then the player's (Custom Stuff: vf2custom_b200.dll,
// asked when a name is needed, so it does not matter which DLL started first; not there: the patcher's own only).
typedef int (__cdecl *CustomCountFn)();
typedef const char *(__cdecl *CustomNameFn)(int i);
static unsigned PoolCount() {
    HMODULE m = GetModuleHandleW(L"vf2custom_b200.dll");
    CustomCountFn count = m ? (CustomCountFn)GetProcAddress(m, "CustomNames_LastCount") : 0;
    int n = count ? count() : 0;
    return kPoolCount + (n > 0 ? (unsigned)n : 0);
}
static void PoolName(unsigned i, Name &out) {
    static CustomNameFn name = 0;
    const char *s = i < kPoolCount ? kPool[i] : 0;
    if (!s && !name) name = (CustomNameFn)GetProcAddress(GetModuleHandleW(L"vf2custom_b200.dll"), "CustomNames_LastName");
    if (!s && name) s = name((int)(i - kPoolCount));
    if (!s) s = "";
    SetName(out, (const unsigned char *)s, Len(s, 40));
}

// A draw from the pool among the names that fit after `first`; false when none fits.
static bool DrawPool(const unsigned char *first, unsigned fn, Name &out) {
    const unsigned count = PoolCount();
    unsigned fit = 0;
    Name n;
    for (unsigned i = 0; i < count; ++i) { PoolName(i, n); if (Fits(first, fn, n)) ++fit; }
    if (!fit) return false;
    unsigned pick = Below(fit);
    for (unsigned i = 0; i < count; ++i) {
        PoolName(i, n);
        if (Fits(first, fn, n) && pick-- == 0) { out = n; return true; }
    }
    return false;
}

// Where a last name came from, as the Family History's "Last name from:" line writes it.
static const char kFromFather[] = "The father", kFromMother[] = "The mother",
                  kFromMotherNoFather[] = "The mother (the father is unknown)",
                  kFromFather5050[] = "The father (50:50)", kFromMother5050[] = "The mother (50:50)",
                  kFromUsed[] = "The names the family has ever used", kFromList[] = "The list of last names",
                  kFromFamily[] = "The family's last name";

// BirthLastName (src/vf2_last_names.birth_last_name): the last name a baby gets by `rule`; `from` (when given) gets
// where it came from.
static void BirthLastName(char rule, const Name &fatherLast, const Name &motherLast, bool fatherKnown,
                          const unsigned char *first, unsigned fn, const Name *used, unsigned usedCount, Name &out,
                          const char **from = 0) {
    const char *got = 0;
    out.n = 0; out.b[0] = 0;
    if (rule == 'f') {
        out = fatherKnown ? fatherLast : motherLast;
        got = fatherKnown ? kFromFather : kFromMotherNoFather;
    } else if (rule == 'm') {
        out = motherLast;
        got = kFromMother;
    } else if (rule == 'r') {
        bool dad = fatherKnown && fatherLast.n && motherLast.n ? Below(2) == 0 : fatherKnown && fatherLast.n;
        out = dad ? fatherLast : motherLast;
        got = fatherKnown && fatherLast.n && motherLast.n ? (dad ? kFromFather5050 : kFromMother5050)
              : dad ? kFromFather : fatherKnown ? kFromMother : kFromMotherNoFather;
    } else {
        if (rule == 'v') {
            unsigned fit = 0;
            for (unsigned i = 0; i < usedCount; ++i) if (Usable(used[i]) && Fits(first, fn, used[i])) ++fit;
            if (fit) {
                unsigned pick = Below(fit);
                for (unsigned i = 0; i < usedCount; ++i)
                    if (Usable(used[i]) && Fits(first, fn, used[i]) && pick-- == 0) { out = used[i]; got = kFromUsed; break; }
            }
        }
        if (!got) { DrawPool(first, fn, out); got = kFromList; }
    }
    if (from) *from = got;
}

// decide (src/vf2_last_names.decide): a parent's own rule beats the family's; disagreeing parents, a fair coin.
static char Decide(char fatherRule, char motherRule, char familyRule) {
    if (fatherRule && motherRule) return fatherRule == motherRule || Below(2) == 0 ? fatherRule : motherRule;
    if (fatherRule) return fatherRule;
    if (motherRule) return motherRule;
    return familyRule ? familyRule : 'f';
}

// AppendLastName (src/vf2_last_names.appended): the name field (25 bytes) gets " <last>" when it is one word, no short
// form, and the whole name fits. True when the name changed.
static bool AppendLastName(unsigned char *field, const Name &last) {
    unsigned n = Len((const char *)field, LN_VILLAGER_NAME_LEN - 1);
    if (!n || HasSpace(field, n) || EndsWithMark(field, n) || !Usable(last)) return false;
    unsigned char out[kNameRoom + 8];
    unsigned len = 0;
    if (!Joined(field, n, last, out, &len)) return false;
    Zero(field, LN_VILLAGER_NAME_LEN);
    Copy(field, out, len);
    return true;
}

// ================================================================ the save slot's record file
typedef const char *(__thiscall *MakePathFn)(void *state, int slot);

static unsigned GameState() { return *(const unsigned *)SITE(GAME_STATE_INSTANCE); }
static int CurrentSlot() {
    unsigned gs = GameState();
    if (!gs) return 0;
    int slot = I32((const void *)gs, LN_GAME_STATE_SLOT);
    return slot >= 1 && slot <= 5 ? slot : 0;
}

static unsigned Append(char *out, unsigned at, unsigned cap, const char *s) {
    for (unsigned i = 0; s[i] && at + 1 < cap; ++i) out[at++] = s[i];
    out[at] = 0;
    return at;
}

// "<save folder>\Virtual Families 2 Patcher\Save <N>\Data\<what>\Virtual Families 2 <what> - Save <N>.dat".
static bool DataPath(int slot, const char *what, char *out, unsigned cap) {
    unsigned gs = GameState();
    if (!gs || slot < 1 || slot > 5) return false;
    const unsigned *vtable = *(const unsigned *const *)gs;
    if (!vtable) return false;
    const char *save = ((MakePathFn)vtable[LN_LDW_PATH_VSLOT / 4])((void *)gs, slot);
    if (!save) return false;
    unsigned n = Len(save, 400), cut = n;
    while (cut > 0 && save[cut - 1] != '\\' && save[cut - 1] != '/') --cut;
    if (!cut || cut >= cap) return false;
    unsigned at = 0;
    for (unsigned i = 0; i < cut; ++i) out[at++] = save[i];
    out[at] = 0;
    char digit[2] = { (char)('0' + slot), 0 };
    at = Append(out, at, cap, "Virtual Families 2 Patcher\\Save ");
    at = Append(out, at, cap, digit);
    at = Append(out, at, cap, "\\Data\\");
    at = Append(out, at, cap, what);
    at = Append(out, at, cap, "\\Virtual Families 2 ");
    at = Append(out, at, cap, what);
    at = Append(out, at, cap, " - Save ");
    at = Append(out, at, cap, digit);
    at = Append(out, at, cap, ".dat");
    if (at + 1 >= cap) return false;
    vf2_layout_file(out, cap);              // or its short name, "Patcher\Save <N>\<what>.dat"
    return true;
}

// ---------------------------------------------------------------- vf2lastnames.log
// Beside the DLL, in plain words, added to at the end: what became of a file that could not be set aside (below).
static char LogLine[3072];
static unsigned LogAt;
static void LogBegin() { LogAt = 0; LogLine[0] = 0; }
static void LogS(const char *s) { LogAt = Append(LogLine, LogAt, sizeof(LogLine), s); }
static void LogU(unsigned v) {
    char d[12], r[12];
    unsigned k = 0;
    do { d[k++] = (char)('0' + v % 10); v /= 10; } while (v);
    for (unsigned i = 0; i < k; ++i) r[i] = d[k - 1 - i];
    r[k] = 0;
    LogS(r);
}
// "Windows error <n>: <its text>"
static void LogError(DWORD err) {
    LogS("Windows error ");
    LogU(err);
    char text[256];
    DWORD n = FormatMessageA(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, 0, err, 0, text,
                             sizeof(text), 0);
    if (n >= sizeof(text)) n = 0;
    while (n && (text[n - 1] == '\r' || text[n - 1] == '\n' || text[n - 1] == ' ' || text[n - 1] == '.')) --n;
    text[n] = 0;
    if (n) { LogS(": "); LogS(text); }
}
static void LogEnd() {
    if (!Folder[0]) return;
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 20 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *file = L"vf2lastnames.log";
    for (unsigned i = 0; file[i]; ++i) path[n++] = file[i];
    path[n] = 0;
    HANDLE h = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return;
    SYSTEMTIME now;
    GetLocalTime(&now);
    char stamp[32];
    unsigned k = 0;
    unsigned parts[6] = { now.wYear, now.wMonth, now.wDay, now.wHour, now.wMinute, now.wSecond };
    const char seps[6] = { '-', '-', ' ', ':', ':', ' ' };
    stamp[k++] = '[';
    for (unsigned i = 0; i < 6; ++i) {
        unsigned v = parts[i];
        if (i == 0) { stamp[k++] = (char)('0' + v / 1000 % 10); stamp[k++] = (char)('0' + v / 100 % 10); }
        stamp[k++] = (char)('0' + v / 10 % 10);
        stamp[k++] = (char)('0' + v % 10);
        if (i == 5) stamp[k++] = ']';
        stamp[k++] = seps[i];
    }
    DWORD written = 0;
    WriteFile(h, stamp, k, &written, 0);
    WriteFile(h, LogLine, LogAt, &written, 0);
    WriteFile(h, "\r\n", 2, &written, 0);
    CloseHandle(h);
}

// ---------------------------------------------------------------- a file that could not be set aside
// A new family's set-aside (SetAside, below) of the earlier family's Last Names record, and of its Number Names file
// (the numbers it gave, docs/NUMBER_NAMES.md), can fail: the file open in another program, or its folder read-only.
// (An older "(earlier family)" file never stops it, and is never replaced: the file then goes to the first free
// numbered "(earlier family) <k>.dat", AsideTarget; before 2026-12-17 it replaced that older file, and a read-only,
// open or linked one stopped the move.) The earlier family's file then stays where it is, byte for byte: nothing of
// the new family is ever added to it, and no file is ever started over it. The new family's own lines go to a file of their own beside it instead,
// the waiting file
//   "... - Save <N> (waiting to be set aside).dat"
// (the same format; LoadRecord reads the Last Names one and every line is added to it while it is there, and
// vf2numbers_b200.dll is given the Number Names one (NumberBorn), so the new family's rules, names and numbers
// outlive the game being closed; the Family History DLL's wipes keep the Last Names record, both waiting files and
// every numbered file below). The
// set-aside is tried again each time the file is wanted (a new family member, the Maid or the Gardener, a sex or look
// change, a baby numbered) and after each load and save (the Family History DLL calls B200LastNames_Retry). Once the
// earlier family's file is moved (or is not there any more), the waiting file is moved into its place: the new
// family's file. A new family while one still waits: the waiting lines of the family before are kept, never dropped,
// in the first free numbered file
//   "... - Save <N> (earlier family) <k>.dat"   (k = 2, 3, ...)
// and the new family starts a fresh waiting file. The slot waits (Blocked) from the failed set-aside until the earlier
// family's file is moved or gone, even when the waiting file itself cannot be written (the slot then waits in memory
// alone, for as long as the game stays open; each Last Names line that could not be kept is logged) or is removed
// (by hand: it is written again, never the earlier family's file). Everything is logged in vf2lastnames.log.
static const char kAsideTail[] = " (earlier family).dat", kWaitingTail[] = " (waiting to be set aside).dat";
static const char kShortWaitingTail[] = " (waiting).dat";          // beside its short name, "Patcher\Save <N>\<what>.dat"
static const char kHeader[] = "VF2 LAST NAMES v1\n", kNumbersHeader[] = "VF2 NUMBER NAMES v1\n";
// The two kinds of file set aside: 0 the Last Names record, 1 the Number Names file (DataPath's `what`).
static const char *const kKindHeader[2] = { kHeader, kNumbersHeader };
static const char *const kKindFile[2] = { "record", "file" };
static const char *const kKindLines[2] = { "last names", "numbers" };
static bool WaitLogged[2][6], Blocked[2][6];

static unsigned KindOf(const char *what) {
    static const char numbers[] = "Number Names";
    unsigned n = Len(what, 32);
    return n == sizeof(numbers) - 1 && Same((const unsigned char *)what, n, (const unsigned char *)numbers, n) ? 1u
                                                                                                              : 0u;
}

static bool Exists(const char *path) { return vf2_long_GetFileAttributes(path) != INVALID_FILE_ATTRIBUTES; }

// "<the file's path without .dat><tail>", beside the file.
static bool Beside(const char *path, const char *tail, char *out, unsigned cap) {
    unsigned n = Len(path, cap), k = 0;
    if (n < 4) return false;
    for (unsigned i = 0; i + 4 < n && k + 1 < cap; ++i) out[k++] = path[i];
    out[k] = 0;
    return Append(out, k, cap, tail) + 1 < cap;
}

static bool SidePaths(int slot, const char *what, char *path, unsigned pcap, char *aside, unsigned acap, char *waiting,
                      unsigned wcap) {
    if (slot < 1 || slot > 5 || !DataPath(slot, what, path, pcap) || !Beside(path, kAsideTail, aside, acap)) return false;
    unsigned name = Len(path, pcap), n = Len(what, 32);
    while (name && path[name - 1] != '\\') --name;
    const bool shorter = Len(path + name, pcap) > n
        && Same((const unsigned char *)path + name, n, (const unsigned char *)what, n);
    return Beside(path, shorter ? kShortWaitingTail : kWaitingTail, waiting, wcap);
}

// "... (earlier family) <k>.dat" beside the file, the first k from 2 with no file there.
static bool NumberedAside(const char *path, char *out, unsigned cap) {
    for (unsigned k = 2; k < 10000; ++k) {
        char tail[48], digits[8];
        unsigned d = 0;
        for (unsigned v = k; v; v /= 10) digits[d++] = (char)('0' + v % 10);
        unsigned t = Append(tail, 0, sizeof(tail), " (earlier family) ");
        while (d) tail[t++] = digits[--d];
        tail[t] = 0;
        Append(tail, t, sizeof(tail), ".dat");
        if (!Beside(path, tail, out, cap)) return false;
        if (!Exists(out)) return true;
    }
    return false;
}

// Where the earlier family's file `path` is set aside: "... (earlier family).dat" (`aside`) when no file is there,
// else the first free numbered "... (earlier family) <k>.dat" (NumberedAside). An earlier family's file is never
// replaced by a newer one: the move never replaces anything (no MOVEFILE_REPLACE_EXISTING). False: no name is free.
static bool AsideTarget(const char *path, const char *aside, char *out, unsigned cap) {
    out[0] = 0;
    if (Exists(aside) ? NumberedAside(path, out, cap) : Append(out, 0, cap, aside) + 1 < cap) return true;
    SetLastError(ERROR_ALREADY_EXISTS);                 // for the log: no name left beside it
    return false;
}

static void MakeFolders(char *path) {
    for (unsigned i = 0; path[i]; ++i) {
        if (path[i] != '\\' || i < 3) continue;
        path[i] = 0;
        vf2_long_CreateDirectory(path, 0);
        path[i] = '\\';
    }
}

// "the earlier family's <what> <record|file> \"<path>\""
static void LogEarlier(unsigned k, const char *what, const char *path) {
    LogS("the earlier family's ");
    LogS(what);
    LogS(" ");
    LogS(kKindFile[k]);
    LogS(" \"");
    LogS(path);
    LogS("\"");
}

static void LogNotSetAside(unsigned k, const char *what, const char *path, const char *aside, const char *waiting,
                           DWORD err, bool again) {
    LogBegin();
    LogS(again ? "Still not set aside: " : "Not set aside: ");
    LogEarlier(k, what, path);
    LogS(" could not be moved to \"");
    LogS(aside);
    LogS("\" (");
    LogError(err);
    LogS("). The earlier family's ");
    LogS(kKindFile[k]);
    LogS(" was kept unchanged. The ");
    LogS(kKindLines[k]);
    LogS(" of the family playing now are written to \"");
    LogS(waiting);
    LogS("\" instead until it can be moved; that is tried again at each new family member, load and save. Close any "
         "program that has the file open (or make its folder writable) to let it.");
    LogEnd();
}

// The whole file `path` is `out` (`n` bytes), written through "<file>.tmp" and MoveFileEx. False: nothing changed.
static bool WriteWhole(const char *path, const unsigned char *out, unsigned n) {
    char tmp[MAX_PATH + 176];
    if (n > kRecordMax) return false;
    unsigned k = Append(tmp, 0, sizeof(tmp), path);
    if (Append(tmp, k, sizeof(tmp), ".tmp") != k + 4) {     // never a cut name: nothing is written
        SetLastError(ERROR_FILENAME_EXCED_RANGE);
        return false;
    }
    HANDLE h = vf2_long_CreateFile(tmp, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    BOOL ok = WriteFile(h, out, n, &written, 0) && written == n;
    CloseHandle(h);
    if (!ok || !vf2_long_MoveFileEx(tmp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DWORD err = GetLastError();
        vf2_long_DeleteFile(tmp);
        SetLastError(err);                  // the failure's, for the log
        return false;
    }
    return true;
}

// A fresh waiting file (the new family's while the earlier family's file waits): just the header.
static bool WriteWaiting(unsigned k, const char *waiting) {
    char make[MAX_PATH + 160];
    Append(make, 0, sizeof(make), waiting);
    MakeFolders(make);
    return WriteWhole(waiting, (const unsigned char *)kKindHeader[k], Len(kKindHeader[k], 64));
}

// The slot waits from here until the earlier family's file is moved or gone (Waiting).
static void StartWaiting(int slot, unsigned k, const char *waiting) {
    Blocked[k][slot] = true;
    if (WriteWaiting(k, waiting)) return;
    DWORD err = GetLastError();
    LogBegin();
    LogS("The waiting file \"");
    LogS(waiting);
    LogS("\" could not be written (");
    LogError(err);
    LogS("). The earlier family's ");
    LogS(kKindFile[k]);
    LogS(" still waits to be set aside and is never written to; writing that file is tried again at each new ");
    LogS(k ? "number" : "last name");
    LogS(k ? "." : ", and each one that cannot be kept is logged.");
    LogEnd();
}

// True while the slot's earlier family's `what` file waits to be set aside; it is tried again first, and once it is
// moved (or gone) the waiting file is moved into its place.
static bool Waiting(int slot, const char *what) {
    if (slot < 1 || slot > 5) return false;
    unsigned k = KindOf(what);
    char path[MAX_PATH + 128], aside[MAX_PATH + 160], waiting[MAX_PATH + 160];
    if (!SidePaths(slot, what, path, sizeof(path), aside, sizeof(aside), waiting, sizeof(waiting)))
        return Blocked[k][slot];
    bool queued = Exists(waiting);
    if (!queued && !Blocked[k][slot]) return false;
    if (Exists(path)) {
        char to[MAX_PATH + 176];
        if (!AsideTarget(path, aside, to, sizeof(to)) || !vf2_long_MoveFileEx(path, to, MOVEFILE_WRITE_THROUGH)) {
            DWORD err = GetLastError();
            if (!WaitLogged[k][slot]) {
                WaitLogged[k][slot] = true;
                LogNotSetAside(k, what, path, to, waiting, err, true);
            }
            Blocked[k][slot] = true;
            if (!queued) WriteWaiting(k, waiting);    // removed (a wipe) or never written: again, so it outlives the game
            return true;
        }
        LogBegin();
        LogS("Set aside now: ");
        LogEarlier(k, what, path);
        LogS(" was moved to \"");
        LogS(to);
        LogS("\".");
        LogEnd();
    }
    if (queued && !vf2_long_MoveFileEx(waiting, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DWORD err = GetLastError();
        Blocked[k][slot] = true;
        if (!WaitLogged[k][slot]) {
            WaitLogged[k][slot] = true;
            LogBegin();
            LogS("The lines that wait in \"");
            LogS(waiting);
            LogS("\" could not be moved to \"");
            LogS(path);
            LogS("\" yet (");
            LogError(err);
            LogS("); they stay in that file, which keeps every new line, and that is tried again.");
            LogEnd();
        }
        return true;
    }
    Blocked[k][slot] = false;
    WaitLogged[k][slot] = false;
    LogBegin();
    if (queued) {
        LogS("The lines that waited in \"");
        LogS(waiting);
        LogS("\" are now the ");
        LogS(kKindFile[k]);
        LogS(" \"");
        LogS(path);
        LogS("\" of the family playing now.");
    } else {
        LogS("Nothing waits to be set aside any more: the new ");
        LogS(kKindLines[k]);
        LogS(" are written to \"");
        LogS(path);
        LogS("\".");
    }
    LogEnd();
    return false;
}

// The file the slot's family's `what` lines are read from and written to: its own, or, while the earlier family's
// waits to be set aside (Waiting), the waiting file (`*waiting` says which). False: no path.
static bool KeptPath(int slot, const char *what, char *out, unsigned cap, bool *waiting) {
    char path[MAX_PATH + 128], aside[MAX_PATH + 160], held[MAX_PATH + 160];
    if (!slot || !SidePaths(slot, what, path, sizeof(path), aside, sizeof(aside), held, sizeof(held))) return false;
    bool w = Waiting(slot, what);
    if (waiting) *waiting = w;
    return Append(out, 0, cap, w ? held : path) + 1 < cap;
}

// What became of a line written while the earlier family's record waits (`text`: the line, without its end).
static void LogWaitingLine(const char *waiting, const unsigned char *line, unsigned n, bool kept, DWORD err) {
    char text[200];
    unsigned k = 0;
    for (unsigned i = 0; i < n && k + 1 < sizeof(text); ++i)
        if (line[i] != '\n' && line[i] != '\r') text[k++] = line[i] == '\t' ? ' ' : (char)line[i];
    text[k] = 0;
    LogBegin();
    LogS(kept ? "Written to \"" : "Not kept: \"");
    if (kept) {
        LogS(waiting);
        LogS("\" while the earlier family's record waits: \"");
        LogS(text);
        LogS("\".");
    } else {
        LogS(text);
        LogS("\" could not be written to \"");
        LogS(waiting);
        LogS("\" (");
        LogError(err);
        LogS("); the earlier family's record waits to be set aside and is never written to.");
    }
    LogEnd();
}

static void LoadRecord(int slot) {
    RecordSize = 0;
    char path[MAX_PATH + 160];
    if (KeptPath(slot, "Last Names", path, sizeof(path), 0)) {
        HANDLE h = vf2_long_CreateFile(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                                       FILE_ATTRIBUTE_NORMAL, 0);
        if (h != INVALID_HANDLE_VALUE) {
            DWORD got = 0;
            if (!ReadFile(h, RecordText, kRecordMax, &got, 0)) got = 0;
            CloseHandle(h);
            RecordSize = got;
        }
    }
    RecordText[RecordSize] = 0;
    ParseRecord(Rec);
}

// A NEW FAMILY in the slot (a new game, Start Over, after Evict Family: CAdoptionScene's StartFamilyTree call): the
// earlier family's record -- its rules and the names it used -- is not this family's. It is moved aside, never
// deleted, to "...Save <N> (earlier family).dat" beside it, or, when an older one is there, to the first free numbered
// "...Save <N> (earlier family) <k>.dat" (AsideTarget: an earlier family's file is never replaced), so the new family
// starts with the defaults, whether or not the Family History DLL (which empties the slot's folder for a new family) is on.
// The Number Names file (the numbers the earlier family gave) is set aside the same way while numbering is on.
// A file that cannot be moved stays where it is, unchanged, and waits (Waiting, above): the new family's lines go to
// the waiting file. A new family while an earlier one still waits: the file stays as it is, the waiting lines of the
// family before are kept in a numbered "(earlier family) <k>.dat" file, and the new family starts a fresh waiting
// file.
static void SetAside(int slot, const char *what) {
    char path[MAX_PATH + 128], aside[MAX_PATH + 160], waiting[MAX_PATH + 160];
    if (!SidePaths(slot, what, path, sizeof(path), aside, sizeof(aside), waiting, sizeof(waiting))) return;
    unsigned k = KindOf(what);
    if (Waiting(slot, what)) {
        LogBegin();
        LogS("A new family begins while ");
        LogEarlier(k, what, path);
        LogS(" still waits to be set aside: it is kept unchanged");
        if (Exists(waiting)) {
            char side[MAX_PATH + 176];
            if (!NumberedAside(path, side, sizeof(side))
                || !vf2_long_MoveFileEx(waiting, side, MOVEFILE_WRITE_THROUGH)) {
                DWORD err = GetLastError();
                LogS(". The lines of the family before this one could not be moved out of \"");
                LogS(waiting);
                LogS("\" (");
                LogError(err);
                LogS("), so they stay there and the new family's ");
                LogS(kKindLines[k]);
                LogS(" are added to them.");
                LogEnd();
                return;
            }
            LogS(", and the lines of the family before this one, which waited in \"");
            LogS(waiting);
            LogS("\", are kept in \"");
            LogS(side);
            LogS("\"");
        }
        LogS(". The new family's ");
        LogS(kKindLines[k]);
        LogS(" are written to \"");
        LogS(waiting);
        LogS("\" until it can be moved.");
        LogEnd();
        StartWaiting(slot, k, waiting);
        return;
    }
    if (vf2_long_GetFileAttributes(path) == INVALID_FILE_ATTRIBUTES) return;
    char to[MAX_PATH + 176];
    if (AsideTarget(path, aside, to, sizeof(to)) && vf2_long_MoveFileEx(path, to, MOVEFILE_WRITE_THROUGH)) return;
    DWORD err = GetLastError();
    WaitLogged[k][slot] = true;
    LogNotSetAside(k, what, path, to, waiting, err, false);
    StartWaiting(slot, k, waiting);
}

// The record with a "used" line for `last` when it has none (the names a family has used are only ever added):
// written through "<file>.tmp" and MoveFileEx; the folders are made when there is no record yet.
static bool AppendRecordLine(int slot, const char *prefix, const Name &last);
static void RememberUsed(int slot, const Name &last) {
    for (unsigned i = 0; i < Rec.usedCount; ++i) if (Same(Rec.used[i].b, Rec.used[i].n, last.b, last.n)) return;
    if (AppendRecordLine(slot, "used\t", last)) AddUsed(Rec, last);
}

static bool StoreRecord(const char *path, const unsigned char *out, unsigned n);

// The record with one more line, `prefix` + `last` (UTF-8), at its end (a new record when there is none). While the
// earlier family's record waits to be set aside, the waiting file's (KeptPath): that record is never added to.
static bool AppendRecordLine(int slot, const char *prefix, const Name &last) {
    char path[MAX_PATH + 160];
    bool waiting = false;
    if (!KeptPath(slot, "Last Names", path, sizeof(path), &waiting)) return false;
    static unsigned char out[kRecordMax + 256];
    unsigned n = 0;
    if (Rec.present) {
        Copy(out, RecordText, RecordSize);
        n = RecordSize;
        if (n && out[n - 1] != '\n') out[n++] = '\n';
    } else {
        Copy(out, kHeader, sizeof(kHeader) - 1);
        n = sizeof(kHeader) - 1;
        char make[MAX_PATH + 160];
        Append(make, 0, sizeof(make), path);
        MakeFolders(make);
    }
    unsigned cps[64];
    unsigned count = ut::Decode(last.b, last.n, cps, 64);
    unsigned pn = Len(prefix, 32);
    if (n + pn + 4 + count * 4 > sizeof(out)) return false;
    unsigned line = n;
    Copy(out + n, prefix, pn);
    n += pn;
    for (unsigned i = 0; i < count; ++i) n += ut::PutUtf8(cps[i], out + n);
    out[n++] = '\n';
    if (!StoreRecord(path, out, n)) {
        if (waiting) LogWaitingLine(path, out + line, n - line, false, GetLastError());
        return false;
    }
    if (waiting) LogWaitingLine(path, out + line, n - line, true, 0);
    Rec.present = true;
    return true;
}

// A change to the slot's record (a sex or look change): written to the record, or to the waiting file while the
// earlier family's record waits to be set aside (KeptPath).
static bool KeepRecord(int slot, const unsigned char *out, unsigned n) {
    char path[MAX_PATH + 160];
    bool waiting = false;
    if (!KeptPath(slot, "Last Names", path, sizeof(path), &waiting)) return false;
    static const char what[] = "a change to the rules of the family playing now";
    if (!StoreRecord(path, out, n)) {
        if (waiting) LogWaitingLine(path, (const unsigned char *)what, sizeof(what) - 1, false, GetLastError());
        return false;
    }
    if (waiting) LogWaitingLine(path, (const unsigned char *)what, sizeof(what) - 1, true, 0);
    return true;
}

// The record's new text, written through "<file>.tmp" and MoveFileEx (WriteWhole); RecordText follows. False: nothing
// changed.
static bool StoreRecord(const char *path, const unsigned char *out, unsigned n) {
    if (!WriteWhole(path, out, n)) return false;
    Copy(RecordText, out, n);
    RecordSize = n;
    RecordText[n] = 0;
    return true;
}

// ================================================================ a sex change (Change Sex and Gender Presentation)
// A line kept for one person, by their name, head, body and sex: their own rule ("person", with the rule after the sex)
// or a last name the player gave them ("given", which Fix wrong last names never changes). `tabs`: where its `tc` tabs
// are; `stop`: its end.
static bool PersonLine(const unsigned char *text, unsigned at, unsigned stop, const unsigned *tabs, unsigned tc) {
    if (tc == 5) return tabs[0] - at == 6 && Same(text + at, 6, (const unsigned char *)"person", 6)
                     && tabs[4] == tabs[3] + 2;
    return tc == 4 && tabs[0] - at == 5 && Same(text + at, 5, (const unsigned char *)"given", 5) && stop == tabs[3] + 2;
}

// A person's own rule, and a last name the player gave them, follow them through a sex change: each "person" and
// "given" line of theirs (the name, head and body, and the sex they had) takes the new sex, so their rule keeps
// applying to their babies (a baby on the way too: the birth reads the mother's sex as it is then) and in the Last
// Names window. Nothing else in the record changes. `text` is changed in place; returns how many lines changed.
static unsigned SexChangedText(unsigned char *text, unsigned size, const unsigned char *name, unsigned n, int head,
                               int body, int from, int to) {
    unsigned changed = 0, at = 0;
    while (at < size) {
        unsigned end = at;
        while (end < size && text[end] != '\n') ++end;
        unsigned stop = end;
        if (stop > at && text[stop - 1] == '\r') --stop;
        unsigned tabs[8], tc = 0;
        for (unsigned i = at; i < stop && tc < 8; ++i) if (text[i] == '\t') tabs[tc++] = i;
        if (PersonLine(text, at, stop, tabs, tc)) {
            Name p;
            int h = 0, b = 0;
            unsigned sexAt = tabs[3] + 1;
            if (tabs[1] > tabs[0] + 1 && FromUtf8(text + tabs[0] + 1, tabs[1] - tabs[0] - 1, p)
                && ParseInt(text + tabs[1] + 1, tabs[2] - tabs[1] - 1, &h)
                && ParseInt(text + tabs[2] + 1, tabs[3] - tabs[2] - 1, &b)
                && text[sexAt] == (from ? 'F' : 'M') && Same(p.b, p.n, name, n) && h == head && b == body) {
                text[sexAt] = to ? 'F' : 'M';
                ++changed;
            }
        }
        at = end + 1;
    }
    return changed;
}

// ================================================================ a look change (Reset to original)
// The same through a head or body change: each "person" and "given" line of theirs (the name, the old
// head and body, their sex) takes the new head and body. Nothing else in the record changes. `out` (room for `cap`
// bytes) gets the new text; returns how many lines changed (0: `out` is not to be used).
static unsigned PutNum(unsigned char *out, int v) {
    unsigned char d[12];
    unsigned k = 0, n = 0;
    unsigned u = v < 0 ? 0u - (unsigned)v : (unsigned)v;
    do { d[k++] = (unsigned char)('0' + u % 10); u /= 10; } while (u);
    if (v < 0) out[n++] = '-';
    while (k) out[n++] = d[--k];
    return n;
}
static unsigned LookChangedText(const unsigned char *text, unsigned size, unsigned char *out, unsigned cap,
                                unsigned *outSize, const unsigned char *name, unsigned n, int sex, int oldHead,
                                int oldBody, int head, int body) {
    unsigned changed = 0, at = 0, m = 0;
    while (at < size) {
        unsigned end = at;
        while (end < size && text[end] != '\n') ++end;
        unsigned stop = end;
        if (stop > at && text[stop - 1] == '\r') --stop;
        unsigned tabs[8], tc = 0;
        for (unsigned i = at; i < stop && tc < 8; ++i) if (text[i] == '\t') tabs[tc++] = i;
        unsigned next = end < size ? end + 1 : end;
        bool mine = false;
        if (PersonLine(text, at, stop, tabs, tc)) {
            Name p;
            int h = 0, b = 0;
            unsigned sexAt = tabs[3] + 1;
            mine = tabs[1] > tabs[0] + 1 && FromUtf8(text + tabs[0] + 1, tabs[1] - tabs[0] - 1, p)
                && ParseInt(text + tabs[1] + 1, tabs[2] - tabs[1] - 1, &h)
                && ParseInt(text + tabs[2] + 1, tabs[3] - tabs[2] - 1, &b)
                && text[sexAt] == (sex ? 'F' : 'M') && Same(p.b, p.n, name, n) && h == oldHead && b == oldBody;
        }
        if (mine) {
            if (m + (tabs[1] + 1 - at) + 26 + (next - tabs[3]) > cap) return 0;
            Copy(out + m, text + at, tabs[1] + 1 - at);
            m += tabs[1] + 1 - at;
            m += PutNum(out + m, head);
            out[m++] = '\t';
            m += PutNum(out + m, body);
            Copy(out + m, text + tabs[3], next - tabs[3]);
            m += next - tabs[3];
            ++changed;
        } else {
            if (m + (next - at) > cap) return 0;
            Copy(out + m, text + at, next - at);
            m += next - at;
        }
        at = next;
        if (next == end) break;
    }
    *outSize = m;
    return changed;
}

// ================================================================ the Family History DLL (vf2history_b200.dll)
// When it is loaded: it logs where a given last name came from, and reads its log for the rest.
static FARPROC History(const char *name) {
    HMODULE h = GetModuleHandleW(L"vf2history_b200.dll");
    return h ? GetProcAddress(h, name) : 0;
}
typedef void (__cdecl *HistoryLastNameGivenFn)(int slot, const char *from);
typedef int (__cdecl *HistoryLoggedNamesFn)(char *out, int cap);
typedef int (__cdecl *HistoryConceivingFatherFn)(int motherSlot);

// ================================================================ the family (CFamilyTree, read only)
static unsigned char *Tree() { return (unsigned char *)SITE(FAMILY_TREE); }
static int Generations() { return I32(Tree(), LN_TREE_GENERATIONS_FIELD); }
static unsigned char *RecordOf(int g) {
    if (g < 1 || g > (int)LN_TREE_GENERATIONS) return 0;
    unsigned char *rec = Tree() + g * LN_FAMILY_RECORD_SIZE - LN_FAMILY_RECORD_BASE;
    return rec[0] ? rec : 0;
}
static unsigned char *Peep(unsigned char *rec, unsigned k) {
    return k == 0 ? rec + LN_RECORD_PARENT1 : k == 1 ? rec + LN_RECORD_PARENT2
                  : rec + LN_RECORD_CHILDREN + (k - 2) * LN_PEEP_RECORD_SIZE;
}
static bool PeepValid(const unsigned char *p) { return p[LN_PEEP_VALID] != 0 && p[0] != 0; }

// The used names of this birth: the record's, every last name the save's Family Tree holds, and the parents'.
static Name UsedNow[kMaxUsed];
static unsigned UsedNowCount;
static void AddUsedNow(const Name &n) {
    if (!Usable(n)) return;
    for (unsigned i = 0; i < UsedNowCount; ++i) if (Same(UsedNow[i].b, UsedNow[i].n, n.b, n.n)) return;
    if (UsedNowCount < kMaxUsed) UsedNow[UsedNowCount++] = n;
}
static void CollectUsed() {
    UsedNowCount = 0;
    for (unsigned i = 0; i < Rec.usedCount; ++i) AddUsedNow(Rec.used[i]);
    for (unsigned k = 0; k < 2; ++k)                // the Maid's and the Gardener's: nobody new shares theirs
        if (Rec.staffHave[k]) AddUsedNow(Rec.staff[k]);
    int gens = Generations();
    for (int g = 1; g <= gens && g <= (int)LN_TREE_GENERATIONS; ++g) {
        unsigned char *rec = RecordOf(g);
        if (!rec) continue;
        int kids = I32(rec, LN_RECORD_CHILD_COUNT);
        if (kids < 0) kids = 0;
        if (kids > (int)LN_TREE_CHILDREN) kids = (int)LN_TREE_CHILDREN;
        for (int k = 0; k < 2 + kids; ++k) {
            unsigned char *p = Peep(rec, (unsigned)k);
            if (!PeepValid(p)) continue;
            Name last;
            LastOf(Rec, p, Len((const char *)p, LN_VILLAGER_NAME_LEN - 1), last);
            AddUsedNow(last);
        }
    }
    // And every last name the slot's Family History log names someone by: people the tree's records no longer hold.
    HistoryLoggedNamesFn logged = (HistoryLoggedNamesFn)History("B200History_LoggedNames");
    static char names[32768];
    int got = logged ? logged(names, (int)sizeof(names)) : 0;
    if (got < 0 || got > (int)sizeof(names)) got = 0;
    for (int at = 0; at < got;) {
        int end = at;
        while (end < got && names[end] != '\n') ++end;
        int word = end;
        while (word > at && names[word - 1] != ' ') --word;
        Name last;
        if (word > at && end > word && FromUtf8((const unsigned char *)names + word, (unsigned)(end - word), last))
            AddUsedNow(last);
        at = end + 1;
    }
}

// ================================================================ the new people
// A given last name is logged with where it came from, on the person's next Family History record. Family History
// keeps the name as it is when told, and writes the line only on a record with that very name: it is told once the
// name is final (a baby's after its number: Born).
static void Tell(unsigned char *villager, const char *from) {
    HistoryLastNameGivenFn given = (HistoryLastNameGivenFn)History("B200History_LastNameGiven");
    if (given && from) given(I32(villager, LN_VILLAGER_SLOT), from);
}
static bool Give(unsigned char *villager, const Name &last, int slot, const char *from) {
    if (!last.n || !AppendLastName(villager + LN_VILLAGER_NAME, last)) return false;
    ++B200LastNames_Status.given;
    RememberUsed(slot, last);
    Tell(villager, from);
    return true;
}

static bool UsedNowHas(const Name &n) {
    for (unsigned i = 0; i < UsedNowCount; ++i) if (Same(UsedNow[i].b, UsedNow[i].n, n.b, n.n)) return true;
    return false;
}

// A newcomer's draw (src/vf2_last_names.arrival_last_name): from the pool names that fit, those the family has not
// used (the record's, the Family Tree's, the log's) while any is left -- a spouse or a founder brings a last name of
// their own, as the Virtual Villagers patcher's unique last names.
static bool DrawFresh(const unsigned char *first, unsigned fn, Name &out) {
    CollectUsed();
    const unsigned count = PoolCount();
    unsigned fit = 0;
    Name n;
    for (unsigned i = 0; i < count; ++i) { PoolName(i, n); if (Fits(first, fn, n) && !UsedNowHas(n)) ++fit; }
    if (!fit) return DrawPool(first, fn, out);
    unsigned pick = Below(fit);
    for (unsigned i = 0; i < count; ++i) {
        PoolName(i, n);
        if (Fits(first, fn, n) && !UsedNowHas(n) && pick-- == 0) { out = n; return true; }
    }
    return false;
}

static void OnArrival(unsigned char *villager) {
    if (!villager) return;
    ++B200LastNames_Status.arrivals;
    unsigned char *field = villager + LN_VILLAGER_NAME;
    unsigned n = Len((const char *)field, LN_VILLAGER_NAME_LEN - 1);
    if (!n || HasSpace(field, n) || EndsWithMark(field, n)) return;
    int slot = CurrentSlot();
    LoadRecord(slot);
    Name last;
    if (DrawFresh(field, n, last)) Give(villager, last, slot, kFromList);
}

// An adopted child: the family's last name (the owner, 2026-12-03; src/vf2_last_names.adopted_last_name). The couple
// who adopt it stand in for the parents it has none of in the family. Not `adopted`: the couple's own child that Story
// / Cheat Upgrades' Spawn child in house made (B200LastNames_Spawned), by the same rules as a baby of theirs, from its
// parents in the house only (household slots `a` and `b`: one parent stands for both), with no family name when the
// rules give none (a birth gets none then either).
static void FromTheCouple(unsigned char *villager, bool adopted, int a = -1, int b = -1) {
    if (!villager) return;
    if (adopted) ++B200LastNames_Status.arrivals;
    else ++B200LastNames_Status.births;
    unsigned char *field = villager + LN_VILLAGER_NAME;
    unsigned n = Len((const char *)field, LN_VILLAGER_NAME_LEN - 1);
    if (!n || HasSpace(field, n) || EndsWithMark(field, n)) return;
    int slot = CurrentSlot();
    LoadRecord(slot);
    unsigned char *rec = RecordOf(Generations());
    // Father and mother as src/vf2_genealogy._parents_by_sex gives them, in the tree's order: a woman is the mother
    // and a man the father while that place is free; a same-sex couple (Allow Same-Sex Marriage) fills both.
    const unsigned char *father = 0, *mother = 0;
    for (unsigned k = 0; rec && k < 2; ++k) {
        unsigned char *p = Peep(rec, k);
        if (!PeepValid(p)) continue;
        if (!adopted && I32(p, LN_PEEP_SLOT) != a && I32(p, LN_PEEP_SLOT) != b) continue;   // not in the house
        bool female = I32(p, LN_PEEP_GENDER) != 0;
        if (female && !mother) mother = p;
        else if (!female && !father) father = p;
        else if (!father) father = p;
        else if (!mother) mother = p;
    }
    Name fatherLast, motherLast, last;
    fatherLast.n = motherLast.n = 0; fatherLast.b[0] = motherLast.b[0] = 0;
    char fatherRule = 0, motherRule = 0;
    if (father) {
        unsigned fn = Len((const char *)father, LN_VILLAGER_NAME_LEN - 1);
        LastOf(Rec, father, fn, fatherLast);
        fatherRule = OwnRule(Rec, father, fn, I32(father, LN_PEEP_HEAD), I32(father, LN_PEEP_BODY),
                             I32(father, LN_PEEP_GENDER));   // each parent's own rule by their own sex
    }
    if (mother) {
        unsigned mn = Len((const char *)mother, LN_VILLAGER_NAME_LEN - 1);
        LastOf(Rec, mother, mn, motherLast);
        motherRule = OwnRule(Rec, mother, mn, I32(mother, LN_PEEP_HEAD), I32(mother, LN_PEEP_BODY),
                             I32(mother, LN_PEEP_GENDER));
    }
    last.n = 0; last.b[0] = 0;
    const char *from = 0;
    if (father || mother) {
        char rule = Decide(fatherRule, motherRule, Rec.rule);
        if (rule == 'v') { CollectUsed(); AddUsedNow(fatherLast); AddUsedNow(motherLast); }
        BirthLastName(rule, fatherLast, motherLast, father != 0, field, n, UsedNow, rule == 'v' ? UsedNowCount : 0,
                      last, &from);
    }
    // None by the rule: the family's name, the founder's (generation 1's first parent), else the current head's.
    unsigned char *founders = RecordOf(1);
    unsigned char *heads[2] = { founders ? Peep(founders, 0) : 0, rec ? Peep(rec, 0) : 0 };
    for (unsigned k = 0; adopted && k < 2 && !last.n; ++k)
        if (heads[k] && PeepValid(heads[k])) {
            LastOf(Rec, heads[k], Len((const char *)heads[k], LN_VILLAGER_NAME_LEN - 1), last);
            from = kFromFamily;
        }
    if (last.n && Fits(field, n, last)) Give(villager, last, slot, from);
}
static void OnAdopted(unsigned char *villager) { FromTheCouple(villager, true); }

// The baby's last name. Returns where it came from when one was given (Born tells Family History once the baby is
// numbered), else 0.
static const char *OnBirth(unsigned char *mother, unsigned char *baby) {
    if (!mother || !baby) return 0;
    ++B200LastNames_Status.births;
    unsigned char *field = baby + LN_VILLAGER_NAME;
    unsigned n = Len((const char *)field, LN_VILLAGER_NAME_LEN - 1);
    if (!n || HasSpace(field, n) || EndsWithMark(field, n)) return 0;
    int slot = CurrentSlot();
    LoadRecord(slot);
    const unsigned char *mname = mother + LN_VILLAGER_NAME;
    unsigned mn = Len((const char *)mname, LN_VILLAGER_NAME_LEN - 1);
    Name motherLast, fatherLast;
    LastOf(Rec, mname, mn, motherLast);
    fatherLast.n = 0; fatherLast.b[0] = 0;
    // The father: the current record's other parent with the head and body Impregnate stored on the mother.
    const unsigned char *father = 0;
    unsigned char *rec = RecordOf(Generations());
    int mslot = I32(mother, LN_VILLAGER_SLOT);
    for (unsigned k = 0; rec && k < 2 && !father; ++k) {
        unsigned char *p = Peep(rec, k);
        if (PeepValid(p) && I32(p, LN_PEEP_SLOT) != mslot && I32(p, LN_PEEP_HEAD) == I32(mother, LN_VILLAGER_FATHER_HEAD)
            && I32(p, LN_PEEP_BODY) == I32(mother, LN_VILLAGER_FATHER_BODY))
            father = p;
    }
    // Else the father the Family History DLL found for this conception (it wraps Impregnate, inside which the babies
    // are named): the record's other parent in his household slot (his look may have changed since he was stored).
    HistoryConceivingFatherFn conceiving = father ? 0 : (HistoryConceivingFatherFn)History("B200History_ConceivingFather");
    int fslot = conceiving ? conceiving(mslot) : -1;
    for (unsigned k = 0; rec && k < 2 && !father && fslot >= 0 && fslot != mslot; ++k) {
        unsigned char *p = Peep(rec, k);
        if (PeepValid(p) && I32(p, LN_PEEP_SLOT) == fslot) father = p;
    }
    char fatherRule = 0;
    if (father) {
        unsigned fn = Len((const char *)father, LN_VILLAGER_NAME_LEN - 1);
        LastOf(Rec, father, fn, fatherLast);
        fatherRule = OwnRule(Rec, father, fn, I32(father, LN_PEEP_HEAD), I32(father, LN_PEEP_BODY),
                             I32(father, LN_PEEP_GENDER));
    }
    char motherRule = OwnRule(Rec, mname, mn, I32(mother, LN_VILLAGER_HEAD), I32(mother, LN_VILLAGER_BODY),
                              I32(mother, LN_VILLAGER_GENDER));
    char rule = Decide(fatherRule, motherRule, Rec.rule);
    if (rule == 'v') { CollectUsed(); AddUsedNow(fatherLast); AddUsedNow(motherLast); }
    Name last;
    const char *from = 0;
    BirthLastName(rule, fatherLast, motherLast, father != 0, field, n, UsedNow, rule == 'v' ? UsedNowCount : 0, last,
                  &from);
    return last.n && Fits(field, n, last) && Give(baby, last, slot, 0) ? from : 0;
}

// ================================================================ Number Duplicate Names Automatically
// vf2numbers_b200.dll (loaded by B200LastNames_Startup while vf2numbers.ini says NumberNamesAutomatically=1). Names
// cross in UTF-8; the save's file is
//   <save folder>\Virtual Families 2 Patcher\Save <N>\Data\Number Names\Virtual Families 2 Number Names - Save <N>.dat
typedef int (__cdecl *NumbersNextFn)(const char *file, const char *name, const char *const *living, int count);
typedef int (__cdecl *NumbersNumeralFn)(int number, char *out, int cap);
typedef int (__cdecl *NumbersGivenFn)(const char *file, const char *name, int number);
static NumbersNextFn NumbersNext;
static NumbersNumeralFn NumbersNumeral;
static NumbersGivenFn NumbersGiven;

// A stored name (`n` bytes) in UTF-8, without trailing spaces; false when it does not fit or is empty.
static bool StoredUtf8(const unsigned char *s, unsigned n, char *out, unsigned cap) {
    unsigned cps[64];
    unsigned count = ut::Decode(s, n, cps, 64), m = 0;
    for (unsigned i = 0; i < count; ++i) {
        unsigned char b[4];
        unsigned k = ut::PutUtf8(cps[i], b);
        if (!k || m + k >= cap) return false;
        Copy(out + m, b, k);
        m += k;
    }
    while (m && out[m - 1] == ' ') --m;
    out[m] = 0;
    return m != 0;
}

// The Number Names file a baby's number is read from and kept in: the family's own, or its waiting file while the
// earlier family's waits to be set aside (KeptPath, SetAside): the earlier family's file is never given a number of the
// family playing now. False: the save is not known yet (only the living count).
static bool NumbersFile(int slot, char *file, unsigned cap) {
    return slot && KeptPath(slot, "Number Names", file, cap, 0);
}

// The baby numbered when someone living at home has their full name (vf2numbers_b200.dll decides; nothing happens
// without it). Right after the baby's last name, so the name numbered is the name the baby keeps.
static bool InImage(unsigned va);
static char NumbersLiving[LN_HOUSEHOLD_SLOTS][4 * kNameMax + 4];
// The babies of this conception named so far (Born; the first baby's call starts the list). Impregnate names every
// baby at the conception and each stays inactive until the delivery (it writes the baby's active byte 0 right after
// its AddOffspring), so an earlier twin is a namesake though not active yet.
static unsigned char *Siblings[3];
static unsigned SiblingCount;
static bool IsSibling(const unsigned char *v) {
    for (unsigned k = 0; k < SiblingCount; ++k)
        if (Siblings[k] == v) return true;
    return false;
}
static void NumberBorn(unsigned char *baby) {
    if (!NumbersNext || !NumbersNumeral || !NumbersGiven || !baby) return;
    unsigned char *field = baby + LN_VILLAGER_NAME;
    unsigned n = Len((const char *)field, LN_VILLAGER_NAME_LEN - 1);
    while (n && field[n - 1] == ' ') --n;
    static char u[4 * kNameMax + 4], file[MAX_PATH + 160], numeral[24];
    if (!n || EndsWithMark(field, n) || !StoredUtf8(field, n, u, sizeof(u))) return;
    int place = I32(baby, LN_VILLAGER_SLOT);
    if (place < 0 || place >= (int)LN_HOUSEHOLD_SLOTS) return;
    unsigned char *first = baby - (unsigned)place * LN_VILLAGER_STRIDE;
    // the household array is the villager manager's, a global of the executable: a baby anywhere else is not numbered
    if (!InImage((unsigned)first) || !InImage((unsigned)first + LN_HOUSEHOLD_SLOTS * LN_VILLAGER_STRIDE - 1)) return;
    const char *living[LN_HOUSEHOLD_SLOTS];
    int count = 0;
    for (int i = 0; i < (int)LN_HOUSEHOLD_SLOTS; ++i) {
        unsigned char *v = first + (unsigned)i * LN_VILLAGER_STRIDE;
        if (v == baby || I32(v, LN_VILLAGER_SLOT) != i) continue;      // not the household array's own villager
        // an earlier baby of this conception counts though not delivered yet; any other inactive slot never does
        if (!IsSibling(v) && (!v[LN_VILLAGER_ACTIVE] || v[LN_VILLAGER_LEFT_HOME] || I32(v, LN_VILLAGER_HEALTH) <= 0))
            continue;
        const unsigned char *other = v + LN_VILLAGER_NAME;
        if (StoredUtf8(other, Len((const char *)other, LN_VILLAGER_NAME_LEN - 1), NumbersLiving[count],
                       sizeof(NumbersLiving[count])))
            living[count] = NumbersLiving[count], ++count;
    }
    int slot = CurrentSlot();
    bool known = NumbersFile(slot, file, sizeof(file));
    int number = NumbersNext(known ? file : 0, u, living, count);
    int nl = number >= 2 ? NumbersNumeral(number, numeral, (int)sizeof(numeral)) : 0;
    if (nl <= 0 || n + 1 + (unsigned)nl > LN_NAME_ROOM) return;   // no number, or no room: left for Repair
    unsigned char out[LN_VILLAGER_NAME_LEN];
    Zero(out, sizeof(out));
    Copy(out, field, n);
    out[n] = ' ';
    Copy(out + n + 1, numeral, (unsigned)nl);
    Copy(field, out, LN_VILLAGER_NAME_LEN);
    ++B200LastNames_Status.numbered;
    NumbersGiven(known ? file : 0, u, number);
}

// vf2numbers_b200.dll beside this one, while vf2numbers.ini says [Patches] NumberNamesAutomatically=1. Without it (the
// setting off, the file missing or not that DLL) no baby is numbered.
static void LoadNumbers() {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 24 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *ini = L"vf2numbers.ini";
    for (unsigned i = 0; i <= 14; ++i) path[n + i] = ini[i];
    if (GetPrivateProfileIntW(L"Patches", L"NumberNamesAutomatically", 0, path) != 1) return;
    const wchar_t *dll = L"vf2numbers_b200.dll";
    for (unsigned i = 0; i <= 19; ++i) path[n + i] = dll[i];
    HMODULE numbers = LoadLibraryW(path);
    if (!numbers) return;
    NumbersNext = (NumbersNextFn)GetProcAddress(numbers, "B200Numbers_Next");
    NumbersNumeral = (NumbersNumeralFn)GetProcAddress(numbers, "B200Numbers_Numeral");
    NumbersGiven = (NumbersGivenFn)GetProcAddress(numbers, "B200Numbers_Given");
    if (!NumbersNext || !NumbersNumeral || !NumbersGiven) NumbersNext = 0;
}

// ================================================================ the hooks
typedef bool (__thiscall *TreeVillagerFn)(void *tree, void *villager);
typedef bool (__thiscall *TreeTwoFn)(void *tree, void *a, void *b);
static TreeVillagerFn NextBirth[3], NextNewFamily, NextArrival[3];
static TreeTwoFn NextMarriage;
static unsigned char *gMother;

// Each baby: its last name (OnBirth), then its number (NumberBorn), before AddOffspring records it; then Family
// History is told where the last name came from, for the name the baby keeps (numbered or not). The baby then counts
// for its twins' numbers (Siblings).
static void Born(void *baby) {
    unsigned char *b = (unsigned char *)baby;
    const char *from = OnBirth(gMother, b);
    NumberBorn(b);
    Tell(b, from);
    if (SiblingCount < 3) Siblings[SiblingCount++] = b;
}
static bool __fastcall Birth1(void *tree, void *, void *baby) {     // the first baby of a conception
    SiblingCount = 0;
    Born(baby);
    return NextBirth[0](tree, baby);
}
static bool __fastcall Birth2(void *tree, void *, void *baby) { Born(baby); return NextBirth[1](tree, baby); }
static bool __fastcall Birth3(void *tree, void *, void *baby) { Born(baby); return NextBirth[2](tree, baby); }
static void *BirthHandlers[3] = { (void *)&Birth1, (void *)&Birth2, (void *)&Birth3 };
// Impregnate's mother is edi at each of its AddOffspring calls (this, kept in edi through the whole function): the
// stub keeps it and goes on to the handler with the stack as the call left it (the return address, the baby).
__declspec(naked) static void BirthStub1() { __asm { mov gMother, edi } __asm { jmp dword ptr [BirthHandlers] } }
__declspec(naked) static void BirthStub2() { __asm { mov gMother, edi } __asm { jmp dword ptr [BirthHandlers + 4] } }
__declspec(naked) static void BirthStub3() { __asm { mov gMother, edi } __asm { jmp dword ptr [BirthHandlers + 8] } }

static bool __fastcall Marriage(void *tree, void *, void *a, void *b) {
    // The spouse is the one of the two who is not the record's first parent (UpdateParents writes them into parent 2).
    unsigned char *rec = RecordOf(Generations());
    if (rec && PeepValid(Peep(rec, 0))) {
        int first = I32(Peep(rec, 0), LN_PEEP_SLOT);
        unsigned char *va = (unsigned char *)a, *vb = (unsigned char *)b;
        bool aIn = va && I32(va, LN_VILLAGER_SLOT) == first, bIn = vb && I32(vb, LN_VILLAGER_SLOT) == first;
        if (aIn && !bIn) OnArrival(vb);
        else if (bIn && !aIn) OnArrival(va);
    }
    return NextMarriage(tree, a, b);
}
static bool __fastcall NewFamily(void *tree, void *, void *villager) {
    SetAside(CurrentSlot(), "Last Names");  // the earlier family's rules are not the new family's
    // nor the numbers it gave: while numbering is on, or while an earlier family's file still waits to be set aside
    if (NumbersNext || Waiting(CurrentSlot(), "Number Names")) SetAside(CurrentSlot(), "Number Names");
    OnArrival((unsigned char *)villager);
    return NextNewFamily(tree, villager);
}
// The Little Visitor 1 and 2 and Adoption Services: an adopted child (OnAdopted).
static bool __fastcall Arrival1(void *tree, void *, void *v) { OnAdopted((unsigned char *)v); return NextArrival[0](tree, v); }
static bool __fastcall Arrival2(void *tree, void *, void *v) { OnAdopted((unsigned char *)v); return NextArrival[1](tree, v); }
static bool __fastcall Arrival3(void *tree, void *, void *v) { OnAdopted((unsigned char *)v); return NextArrival[2](tree, v); }

// ================================================================ the Maid and the Gardener (runtime/b200_staff_sites.py)
// SpawnTempWorkersDoing's CVillager::Init call (+9Ah): ecx the worker, esi their villager slot (23h the Maid, 24h the
// Gardener); Init rolls a first name. Then the worker gets their last name: the one the slot's record keeps for them,
// else a fresh draw from the pool (one the family has not used while any is left), kept there as a "staff" line and
// logged once (the Family History's "Staff last name" record).
typedef void (__thiscall *StaffInitFn)(void *v, int, int, int, const char *, const char *, int, int, int, int, int,
                                       int, int);
typedef void (__cdecl *HistoryStaffFn)(const char *role, const char *whole);
static StaffInitFn NextStaffInit;
static int gStaffSlot;

static void OnStaff(unsigned char *villager, int vslot) {
    int role = vslot == LN_STAFF_MAID_SLOT ? 0 : vslot == LN_STAFF_GARDENER_SLOT ? 1 : -1;
    if (role < 0 || !villager) return;
    unsigned char *field = villager + LN_VILLAGER_NAME;
    unsigned n = Len((const char *)field, LN_VILLAGER_NAME_LEN - 1);
    if (!n || HasSpace(field, n) || EndsWithMark(field, n)) return;
    int slot = CurrentSlot();
    if (!slot) return;
    LoadRecord(slot);
    Name last;
    bool fresh = false;
    if (Rec.staffHave[role]) {
        last = Rec.staff[role];
    } else {
        if (!DrawFresh(field, n, last)) return;
        char prefix[24];
        unsigned k = Append(prefix, 0, sizeof(prefix), "staff\t");
        k = Append(prefix, k, sizeof(prefix), kStaffRoles[role]);
        Append(prefix, k, sizeof(prefix), "\t");
        if (!AppendRecordLine(slot, prefix, last)) return;     // not kept: not given (it would change each visit)
        Rec.staff[role] = last;
        Rec.staffHave[role] = true;
        fresh = true;
    }
    if (!AppendLastName(field, last)) return;              // a first name too long for it: their first name alone
    ++B200LastNames_Status.given;
    if (fresh) {
        HistoryStaffFn logged = (HistoryStaffFn)History("B200History_StaffLastName");
        if (logged) logged(role ? "Gardener" : "Maid", (const char *)field);
    }
}

static void __fastcall StaffInit(void *v, void *, int a1, int a2, int a3, const char *a4, const char *a5, int a6,
                                 int a7, int a8, int a9, int a10, int a11, int a12) {
    int vslot = gStaffSlot;
    NextStaffInit(v, a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12);
    OnStaff((unsigned char *)v, vslot);
}
static void *StaffHandler = (void *)&StaffInit;
__declspec(naked) static void StaffStub() { __asm { mov gStaffSlot, esi } __asm { jmp dword ptr [StaffHandler] } }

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

static const unsigned kPinCount = sizeof(LN_PINS) / sizeof(LN_PINS[0]);
static unsigned PinAt[kPinCount];

static bool Resolve() {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    for (unsigned i = 0; i < kPinCount; ++i) {
        const LnPin &pin = LN_PINS[i];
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
    bool have[LN_SITE_COUNT];
    for (unsigned i = 0; i < LN_SITE_COUNT; ++i) have[i] = false;
    for (unsigned e = 0; e < sizeof(LN_EVIDENCE) / sizeof(LN_EVIDENCE[0]); ++e) {
        const LnEvidence &ev = LN_EVIDENCE[e];
        unsigned at = PinAt[ev.pin] + ev.offset;
        unsigned v = ev.kind == 'L' ? at : *(const unsigned *)at;
        if (have[ev.site] && Sites[ev.site] != v) return false;
        Sites[ev.site] = v;
        have[ev.site] = true;
    }
    for (unsigned i = 0; i < LN_SITE_COUNT; ++i) if (!have[i]) return false;
    return SITE(GAME_STATE_INSTANCE) && SITE(FAMILY_TREE) && SITE(GS_VTABLE);
}

// ================================================================ plan and apply
struct HookWrite { unsigned va; unsigned char bytes[5]; unsigned char original[5]; };
struct Plan { HookWrite writes[16]; unsigned count; };

// The handler for each hooked call (in LN_CALL_HOOKS order) and where it keeps the call's own target.
static void *HandlerOf(unsigned h, void ***next) {
    static void *births[3] = { (void *)&BirthStub1, (void *)&BirthStub2, (void *)&BirthStub3 };
    static void *arrivals[3] = { (void *)&Arrival1, (void *)&Arrival2, (void *)&Arrival3 };
    static unsigned b = 0, a = 0;
    if (h == 0) { b = 0; a = 0; }
    switch (LN_CALL_HOOKS[h].kind) {
    case 'b': if (b >= 3) return 0; *next = (void **)&NextBirth[b]; return births[b++];
    case 'a': if (a >= 3) return 0; *next = (void **)&NextArrival[a]; return arrivals[a++];
    case 'm': *next = (void **)&NextMarriage; return (void *)&Marriage;
    case 'f': *next = (void **)&NextNewFamily; return (void *)&NewFamily;
    }
    return 0;
}

static bool PlanHooks(Plan &plan) {
    plan.count = 0;
    for (unsigned h = 0; h < sizeof(LN_CALL_HOOKS) / sizeof(LN_CALL_HOOKS[0]); ++h) {
        const LnCallHook &hook = LN_CALL_HOOKS[h];
        unsigned site = Sites[hook.site];
        void **next = 0;
        void *handler = HandlerOf(h, &next);
        if (!handler || !next || *(const unsigned char *)site != 0xE8 || plan.count >= 16) return false;
        unsigned target = site + 5 + *(const unsigned *)(site + 1);
        // The stock function, or another companion's handler (outside the executable) that calls it.
        if (target != Sites[hook.function] && InImage(target)) return false;
        *next = (void *)target;
        HookWrite &w = plan.writes[plan.count++];
        w.va = site;
        w.bytes[0] = 0xE8;
        *(int *)(w.bytes + 1) = (int)((unsigned)handler - (site + 5));
    }
    return true;
}

static bool WriteCode(unsigned va, const unsigned char *bytes) {
    DWORD old = 0;
    if (!VirtualProtect((void *)va, 5, PAGE_EXECUTE_READWRITE, &old)) return false;
    for (unsigned i = 0; i < 5; ++i) ((volatile unsigned char *)va)[i] = bytes[i];
    DWORD ignored = 0;
    BOOL restored = VirtualProtect((void *)va, 5, old, &ignored);
    FlushInstructionCache(GetCurrentProcess(), (void *)va, 5);
    return restored != FALSE;
}

static bool Apply(Plan &plan) {
    for (unsigned i = 0; i < plan.count; ++i) {
        HookWrite &w = plan.writes[i];
        for (unsigned j = 0; j < 5; ++j) w.original[j] = ((const unsigned char *)w.va)[j];
        if (!WriteCode(w.va, w.bytes)) {
            // this write too: it may be in place with only its page's protection not put back
            for (unsigned j = 0; j <= i; ++j) WriteCode(plan.writes[j].va, plan.writes[j].original);
            B200LastNames_Status.writeMask = 0;
            return false;
        }
        B200LastNames_Status.writeMask |= 1u << i;
    }
    return true;
}

// The Maid's and the Gardener's hook: SpawnTempWorkersDoing found exactly once, its Init call a call to a function
// that starts as CVillager::Init does, or to another companion's handler outside the executable. 0: none.
extern "C" __declspec(dllexport) volatile unsigned B200LastNames_StaffInstalled = 0;
static bool PlanStaff(HookWrite &w) {
    static ImageRange code[kMaxRanges];
    unsigned codeCount = 0;
    if (!ExecutableSections(code, &codeCount) || !codeCount) return false;
    unsigned hits = 0, at = 0;
    for (unsigned r = 0; r < codeCount && hits < 2; ++r) {
        unsigned h = 0;
        unsigned found = ScanPattern((const unsigned char *)code[r].base, code[r].size, kStaffPin, kStaffMask,
                                     LN_STAFF_PIN_LEN, &h);
        if (h) { if (!hits) at = found; hits += h; }
    }
    if (hits != 1) return false;
    unsigned site = at + LN_STAFF_CALL_INIT;
    if (*(const unsigned char *)site != 0xE8) return false;
    unsigned target = site + 5 + *(const unsigned *)(site + 1);
    if (InImage(target)) {
        if (target - ImageBase + LN_STAFF_INIT_HEAD_LEN > ImageSize) return false;
        for (unsigned i = 0; i < LN_STAFF_INIT_HEAD_LEN; ++i)
            if (((const unsigned char *)target)[i] != kStaffInitHead[i]) return false;
    }
    NextStaffInit = (StaffInitFn)target;
    w.va = site;
    w.bytes[0] = 0xE8;
    *(int *)(w.bytes + 1) = (int)((unsigned)&StaffStub - (site + 5));
    return true;
}

static int BuildPlan(bool enabled, Plan &plan) {
    plan.count = 0;
    if (!enabled) return 0;
    if (!Resolve()) return -1;
    if (!PlanHooks(plan)) return -1;
    return 1;
}

static bool SettingOn() {
    wchar_t path[MAX_PATH];
    unsigned n = 0;
    while (Folder[n] && n + 20 < MAX_PATH) { path[n] = Folder[n]; ++n; }
    const wchar_t *name = L"vf2lastnames.ini";
    for (unsigned i = 0; name[i]; ++i) path[n++] = name[i];
    path[n] = 0;
    return GetPrivateProfileIntW(L"Patches", L"LastNames", 0, path) == 1;
}

// Change Sex and Gender Presentation (vf2gender_b200.dll, the only caller) changed the sex of the person in `slot`:
// their own-rule lines follow (SexChangedText). The person is read through B200Gender_Villager. Returns the lines
// changed; 0 when none, or the record could not be written (it is then left as it was).
extern "C" __declspec(dllexport) int __cdecl VvfpFamilyMemberSexChanged(int game, int slot, int oldSex, int newSex) {
    if (game != 2 || !B200LastNames_Status.resolved || oldSex == newSex || ((oldSex | newSex) & ~1)) return 0;
    typedef const unsigned char *(__cdecl *VillagerFn)(int);
    HMODULE gender = GetModuleHandleW(L"vf2gender_b200.dll");
    VillagerFn villager = gender ? (VillagerFn)GetProcAddress(gender, "B200Gender_Villager") : 0;
    const unsigned char *v = villager ? villager(slot) : 0;
    int save = CurrentSlot();
    if (!v || !save) return 0;
    LoadRecord(save);
    if (!Rec.present) return 0;
    static unsigned char out[kRecordMax + 1];
    unsigned size = RecordSize;
    Copy(out, RecordText, size);
    const unsigned char *name = v + LN_VILLAGER_NAME;
    unsigned changed = SexChangedText(out, size, name, Len((const char *)name, LN_VILLAGER_NAME_LEN - 1),
                                      I32(v, LN_VILLAGER_HEAD), I32(v, LN_VILLAGER_BODY), oldSex, newSex);
    if (!changed || !KeepRecord(save, out, size)) return 0;
    ParseRecord(Rec);
    return (int)changed;
}

// Reset to original (vf2origlook_b200.dll, the only caller) set back the head and body of `villager` (the game's own
// villager, read only: it holds the new head and body and the sex now): their own-rule lines follow
// (LookChangedText). Returns the lines changed; 0 when none, or the record could not be written (left as it was).
extern "C" __declspec(dllexport) int __cdecl B200LastNames_LookChanged(const unsigned char *villager, int oldHead,
                                                                      int oldBody) {
    if (!B200LastNames_Status.resolved || !villager) return 0;
    int head = I32(villager, LN_VILLAGER_HEAD), body = I32(villager, LN_VILLAGER_BODY);
    int sex = I32(villager, LN_VILLAGER_GENDER);
    int save = CurrentSlot();
    if (!save || (head == oldHead && body == oldBody) || (sex & ~1)) return 0;
    LoadRecord(save);
    if (!Rec.present) return 0;
    static unsigned char out[kRecordMax + 1];
    unsigned size = 0;
    const unsigned char *name = villager + LN_VILLAGER_NAME;
    unsigned changed = LookChangedText(RecordText, RecordSize, out, kRecordMax, &size, name,
                                       Len((const char *)name, LN_VILLAGER_NAME_LEN - 1), sex, oldHead, oldBody, head,
                                       body);
    if (!changed || !KeepRecord(save, out, size)) return 0;
    ParseRecord(Rec);
    return (int)changed;
}

// The Family History DLL (vf2history_b200.dll), after each load and save of a family slot: every slot's earlier
// family's Last Names record and Number Names file that waits to be set aside is tried again (Waiting), and the lines
// held for it written once it is.
extern "C" __declspec(dllexport) void __cdecl B200LastNames_Retry() {
    if (!B200LastNames_Status.installed) return;
    for (int slot = 1; slot <= 5; ++slot) {
        Waiting(slot, "Last Names");
        Waiting(slot, "Number Names");
    }
}

// Called once by the executable's loader, before the game loop starts.
// ---- for Story / Cheat Upgrades (Add children; the Virtual Families 1 Fun Patcher's Family page): the
// child it just made in the house, before CFamilyTree::AddOffspring copies the name into the Family Tree. `adopted` 1:
// Spawn outside child in house, an adopted child (the family's last name, as The Little Visitor's); 0: Spawn child in
// house, the couple's own child (the parents' rules, as a baby of theirs), its parents in household slots `a` and `b`
// (one parent in the house: the same slot twice). Returns 1 when a last name was given.
extern "C" __declspec(dllexport) int __cdecl B200LastNames_Spawned(void *villager, int adopted, int a, int b) {
    if (!B200LastNames_Status.installed || !villager) return 0;
    const unsigned before = B200LastNames_Status.given;
    FromTheCouple((unsigned char *)villager, adopted != 0, a, b);
    return B200LastNames_Status.given != before ? 1 : 0;
}

extern "C" __declspec(dllexport) void __cdecl B200LastNames_Startup() {
    static bool started = false;
    if (started) return;
    started = true;
    DWORD n = GetModuleFileNameW(ThisModule, Folder, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return;
    unsigned cut = n;
    while (cut > 0 && Folder[cut - 1] != L'\\') --cut;
    if (!cut) return;
    Folder[cut] = 0;
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    Rng = GetTickCount() ^ now.LowPart ^ (unsigned)(UINT_PTR)&now;
    bool on = SettingOn();
    B200LastNames_Status.requested = on ? 1u : 0u;
    static Plan plan;
    if (BuildPlan(on, plan) <= 0) return;
    B200LastNames_Status.resolved = 1;
    if (!Apply(plan)) return;
    B200LastNames_Status.installed = 1;
    LoadNumbers();
    // the Maid and the Gardener: on their own, so a game without the site still gets the family's last names
    static HookWrite staff;
    if (PlanStaff(staff)) {
        for (unsigned j = 0; j < 5; ++j) staff.original[j] = ((const unsigned char *)staff.va)[j];
        if (WriteCode(staff.va, staff.bytes)) B200LastNames_StaffInstalled = 1;
    }
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        ThisModule = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

// ---------------------------------------------------------------- test builds only
#ifdef B200LASTNAMES_TEST
// A sex change on a record's text (names in the stored form): the text changed in place, the lines changed returned.
extern "C" __declspec(dllexport) int __cdecl B200LastNames_TestSexChanged(char *text, const char *name, int head,
                                                                         int body, int from, int to) {
    return (int)SexChangedText((unsigned char *)text, Len(text, kRecordMax), (const unsigned char *)name,
                               Len(name, kNameMax), head, body, from, to);
}
// A look change on a record's text (names in the stored form): the new text into `out`, the lines changed returned.
extern "C" __declspec(dllexport) int __cdecl B200LastNames_TestLookChanged(const char *text, char *out, int cap,
                                                                          const char *name, int sex, int oldHead,
                                                                          int oldBody, int head, int body) {
    unsigned size = 0;
    unsigned n = LookChangedText((const unsigned char *)text, Len(text, kRecordMax), (unsigned char *)out,
                                 (unsigned)cap - 1, &size, (const unsigned char *)name, Len(name, kNameMax), sex,
                                 oldHead, oldBody, head, body);
    out[n ? size : 0] = 0;
    return (int)n;
}
// The rules, for tests/test_b200_last_names.py to run beside src/vf2_last_names.py (names in the stored form).
extern "C" __declspec(dllexport) void __cdecl B200LastNames_TestSeed(unsigned seed) { Rng = seed; }
extern "C" __declspec(dllexport) int __cdecl B200LastNames_TestAppend(char *field, const char *last) {
    Name l;
    SetName(l, (const unsigned char *)last, Len(last, kNameMax));
    return AppendLastName((unsigned char *)field, l) ? 1 : 0;
}
extern "C" __declspec(dllexport) int __cdecl B200LastNames_TestDecide(int fatherRule, int motherRule, int familyRule) {
    return Decide((char)fatherRule, (char)motherRule, (char)familyRule);
}
// used: the used names, each nul-terminated, an empty one last. Returns the length of the last name written to out.
static const char *TestFrom;
extern "C" __declspec(dllexport) int __cdecl B200LastNames_TestBirth(int rule, const char *fatherLast,
                                                                    const char *motherLast, int fatherKnown,
                                                                    const char *first, const char *used, char *out) {
    static Name list[kMaxUsed];
    unsigned count = 0;
    for (const char *u = used; u && *u && count < kMaxUsed; u += Len(u, 64) + 1)
        SetName(list[count++], (const unsigned char *)u, Len(u, 64));
    Name f, m, got;
    SetName(f, (const unsigned char *)fatherLast, Len(fatherLast, 64));
    SetName(m, (const unsigned char *)motherLast, Len(motherLast, 64));
    BirthLastName((char)rule, f, m, fatherKnown != 0, (const unsigned char *)first, Len(first, 64), list, count, got,
                  &TestFrom);
    Copy(out, got.b, got.n);
    out[got.n] = 0;
    return (int)got.n;
}
// Where the last test birth's name came from, as the Family History writes it ("Last name from:").
extern "C" __declspec(dllexport) const char *__cdecl B200LastNames_TestFrom() { return TestFrom ? TestFrom : ""; }
// A record's text (UTF-8, size bytes) parsed: [present, rule, persons, wholes, used] into info; the rule of the
// person (name stored, head, body, gender) into info[5]; the last name of `name` (stored) into last.
extern "C" __declspec(dllexport) void __cdecl B200LastNames_TestRecord(const char *text, unsigned size, const char *name,
                                                                      int head, int body, int gender, unsigned *info,
                                                                      char *last) {
    if (size > kRecordMax) size = kRecordMax;
    Copy(RecordText, text, size);
    RecordSize = size;
    RecordText[size] = 0;
    ParseRecord(Rec);
    unsigned n = Len(name, 64);
    info[0] = Rec.present; info[1] = (unsigned)(unsigned char)Rec.rule; info[2] = Rec.personCount;
    info[3] = Rec.wholeCount; info[4] = Rec.usedCount;
    info[5] = (unsigned)(unsigned char)OwnRule(Rec, (const unsigned char *)name, n, head, body, gender);
    Name l;
    LastOf(Rec, (const unsigned char *)name, n, l);
    Copy(last, l.b, l.n);
    last[l.n] = 0;
}
// Plans without writing. out: [status, count, then per write: va, the handler it calls]. sites: every derived site.
extern "C" __declspec(dllexport) int __cdecl B200LastNames_TestPlan(int enabled, unsigned *out, unsigned *sites) {
    static Plan plan;
    int built = BuildPlan(enabled != 0, plan);
    out[0] = (unsigned)built;
    out[1] = built > 0 ? plan.count : 0;
    for (unsigned i = 0; built > 0 && i < plan.count; ++i) {
        out[2 + i * 2] = plan.writes[i].va;
        out[3 + i * 2] = plan.writes[i].va + 5 + *(const unsigned *)(plan.writes[i].bytes + 1);
    }
    for (unsigned i = 0; i < LN_SITE_COUNT; ++i) sites[i] = Sites[i];
    return built;
}
#endif
