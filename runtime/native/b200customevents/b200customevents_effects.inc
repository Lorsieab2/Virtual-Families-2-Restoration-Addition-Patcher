// b200customevents_effects.inc -- included by b200customevents.cpp after b200customevents_mail.inc.
//
// The effects a player's event of format version 3 can have for its person beyond the earlier ones (CE_LIKE and on;
// src/vf2_custom_events.py EFFECT_KEYWORDS_3), in the Virtual Families 1 patcher's words (its
// custom_event_effects.inc):
//   Like / Dislike  the first free place of the three, the same word taken out of the other list (Grant Running's
//                   writes, b200upgrades.cpp BuyRunning); no free place: nothing changes.
//   Age             a grown-up never under 18, a child never under 5 (Grant Youth's floors), nobody aged past
//                   CE_AGE_SET_HIGH.
// A new hairstyle (CE_HAIR), a collectible and a tray item are More Events' own.
//
// THE AGE. The game keeps two: the age (villager +6A54h) and the age unit lived through so far (state +8). Its upkeep
// (AllVillagersRealtimePhysiologyAndProductivityUpkeep) lives through every unit between them, one at a time: hunger,
// salary, sickness, birthdays. So both move together: with the age alone, five years more would be a hundred units of
// hunger at once, and five years fewer a hundred units with none. A pregnancy's age at conception (state +24h, the
// birth comes 20 units later on the second one) moves with them, so a pregnancy goes on
// (PersonAgeMove, ../shared/person_changes.h).
#include "../b200upgrades/b200upgrades_sites.h"
#include "../shared/person_changes.h"

enum { CE_STRING_LIKES = 0x7AF, CE_STRING_DISLIKES = 0x7B0 };   // the game's comma lists of the words

// ---- the words
// The game's own list in English (strings 7AFh and 7B0h hold the same words; src/vf2_game_mechanics_family.py
// LIKE_WORDS): for the Family History log, and when the game's strings cannot be read.
static const char kCeLikeWords[] =
    "ants, crowds, resting, laundry, medicine, turnips, butterflies, flowers, bees, the dark, snakes, wind, rocks, "
    "heights, playing, exploring, blue, green, red, yellow, bushes, sand, sunlight, wood, crab meat, fish, fruit, "
    "flies, swimming, running, studying, dancing, birds, work, lifting, surprises, jokes, sleeping, jumping, cooking, "
    "eating, dreaming, talking, holidays, vegetables, quiet, clouds, dirt, plants, rain, fog, sitting, stories, "
    "thunder, lightning, stars, water exercising, strolling, toys, insects, grass, spiders, roses, crickets, bathing, "
    "shaving, combing hair, makeup, flossing, brushing teeth, cleaning, loose socks, dusting, organizing, TV, "
    "Internet, spam, reading, technology, snacking, tools, computers, carbs, meat, milk, eggs, BBQ, burgers, pizza, "
    "sweets, pasta, soup, chocolate, peanut butter, soda, coffee, rice, bread, chicken, solitude, trains, cars, "
    "airplanes, robots, trash, fixing, shopping, pinball, music, art, gophers, outdoors, gardening, babies, drinking, "
    "piano, guitar, apples, moon, billiards";

// Word `at` of a comma list, in `out`; false when the list has no such word.
static bool CeWordAt(const char *list, int at, char *out, int cap) {
    for (; at > 0 && *list; ++list) if (*list == ',') --at;
    while (*list == ' ') ++list;
    int n = 0;
    for (; *list && *list != ','; ++list) if (n < cap - 1) out[n++] = *list;
    while (n && out[n - 1] == ' ') --n;
    out[n] = 0;
    return at == 0 && n > 0;
}

// Word `at` as the game shows it (in English for the Family History log), or "?".
static const wchar_t *CeLikeWord(int at, bool dislike) {
    static wchar_t word[64];
    char s[64];
    const char *shown = 0;
    if (!gCeEnglish && EvFindGroup(EV_GROUP_STRING))
        shown = ((const char *(__stdcall *)(int))(size_t)gEvAt[EV_GET_STRING])(dislike ? CE_STRING_DISLIKES : CE_STRING_LIKES);
    if ((!shown || !CeWordAt(shown, at, s, sizeof(s))) && !CeWordAt(kCeLikeWords, at, s, sizeof(s))) return L"?";
    int w = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, word, 64);
    if (w <= 0) w = MultiByteToWideChar(1252, 0, s, -1, word, 64);
    return w > 0 ? word : L"?";
}

// Their two lists with the like (or dislike) given: false when nothing changes (no free place, or they had it already
// and nothing to take out of the other list), or a list the game would not have.
static bool CeLikeLists(const unsigned char *v, int at, bool dislike, int to[3], int from[3]) {
    memcpy(to, v + (dislike ? UP_VILLAGER_DISLIKES : UP_VILLAGER_LIKES), 12);
    memcpy(from, v + (dislike ? UP_VILLAGER_LIKES : UP_VILLAGER_DISLIKES), 12);
    if (!PersonWordsValid(to) || !PersonWordsValid(from)) return false;
    int room = -1;
    bool has = false, changed = false;
    for (int i = 0; i < 3; ++i) {
        if (to[i] == at) has = true;
        else if (to[i] == -1 && room < 0) room = i;
    }
    if (!has) {
        if (room < 0) return false;
        to[room] = at;
        changed = true;
    }
    for (int i = 0; i < 3; ++i) if (from[i] == at) { from[i] = -1; changed = true; }
    return changed;
}

// ---- the age
// The age (in units) an Age effect gives someone of `age`: `years` more (or fewer), or set to `years`. Pure.
static int CeAgeTarget(int age, bool grown, int years, bool set) {
    const int floor = grown ? UP_GROWN_UP_UNITS : UP_YOUTH_FLOOR_UNITS, most = CE_AGE_SET_HIGH * UP_UNITS_PER_YEAR;
    int target = (set ? 0 : age) + years * UP_UNITS_PER_YEAR;
    if (target > most) target = age > most && !set ? age : most;
    if (target < floor && (set || target < age)) target = !set && age < floor ? age : floor;
    return target;
}
static int CeAgeNew(const unsigned char *v, const CeEffect &x) {
    const int age = PersonI32(v, UP_VILLAGER_AGE);
    return age < 0 ? age : CeAgeTarget(age, PersonGrown(v), x.a, x.b == 1);
}

// ---- making one, and its line
static bool CeMadeHere(int code) { return code == CE_LIKE || code == CE_DISLIKE || code == CE_AGE; }

// Whether the effect changes anything for the person now.
static bool CePersonReady(const CeEffect &x, int person) {
    const unsigned char *v = MeVillager(person);
    int to[3], from[3];
    if (!v) return false;
    return x.code == CE_AGE ? CeAgeNew(v, x) != PersonI32(v, UP_VILLAGER_AGE)
                            : CeLikeLists(v, x.a, x.code == CE_DISLIKE, to, from);
}

// 1 made, -1 not: nobody there, or nothing to change.
static int CePersonMake(const CeEffect &x, int person) {
    unsigned char *v = (unsigned char *)MeVillager(person);
    if (!v || !CePersonReady(x, person)) return -1;
    if (x.code == CE_AGE) {
        typedef void (__cdecl *ValuesFn)(int slot, const wchar_t *how, const int before[5], const int after[5]);
        int before[5], after[5];
        PersonValues(v, before);
        PersonAgeMove(v, CeAgeNew(v, x));
        PersonValues(v, after);
        if (ValuesFn values = (ValuesFn)gCeLook(L"vf2history_b200.dll", "B200History_Values"))
            values(person, LOG_TEXT(L"Custom Event"), before, after);
        return 1;
    }
    const bool dislike = x.code == CE_DISLIKE;
    int to[3], from[3];
    CeLikeLists(v, x.a, dislike, to, from);
    memcpy(v + (dislike ? UP_VILLAGER_DISLIKES : UP_VILLAGER_LIKES), to, 12);
    memcpy(v + (dislike ? UP_VILLAGER_LIKES : UP_VILLAGER_DISLIKES), from, 12);
    return 1;
}

// The line of effect `x` (x.made as CePersonMake gave it; 0: as it can be made now).
static void CePersonLine(const CeEffect &x, int person, wchar_t *out, int cap) {
    const unsigned char *v = MeVillager(person);
    const bool will = v && (x.made > 0 || (!x.made && CePersonReady(x, person)));
    out[0] = 0;
    if (x.code == CE_AGE) {
        if (!will) wcsncpy_s(out, cap, TRW(L"{name}'s age could not be changed."), _TRUNCATE);
        else _snwprintf_s(out, cap, _TRUNCATE, TRW(L"{name} is now %d years old."),
                          (x.made ? PersonI32(v, UP_VILLAGER_AGE) : CeAgeNew(v, x)) / UP_UNITS_PER_YEAR);
    } else if (will) {                     // nothing changed: no line ("(no effect)" when it is the only one)
        _snwprintf_s(out, cap, _TRUNCATE, x.code == CE_LIKE ? TRW(L"{name} now likes %s.") : TRW(L"{name} now dislikes %s."),
                     CeLikeWord(x.a, x.code == CE_DISLIKE));
    }
}

// ---- a stat set to a number (CE_HAPPINESS_SET ..), and the deaths
// Health goes through the game's own SetHealth with cause -1, "Unknown" (kept only at 0), as the Story page's Set exact
// values: at 0 the game treats them as it does everyone who died, and Revive keeps its record of them. The others are the
// state's fields; the game's own setters stop at 1, so a 0 is written, as the Story page does.
// Whoever dies does so once the event is over and written in the Family History: its later pages still have their name and
// picture, and nothing a later page does brings them back.
enum { CE_CAUSE_UNKNOWN = -1 };
static unsigned gCeDying;      // bit k = the family member in slot k dies when the event is over

static bool CeCanKill() { return EvFindGroup(EV_GROUP_HEALTH); }

static void CeStatSet(int code, int value, int slot) {
    unsigned char *v = (unsigned char *)MeVillager(slot);
    if (!v) return;
    value = ClampTo(value, 0, 100);
    int *const state = (int *)(v + UP_VILLAGER_STATE);
    switch (code) {
    case CE_HAPPINESS_SET: state[UP_STATE_HAPPINESS / 4] = value; return;
    case CE_ENERGY_SET: state[UP_STATE_ENERGY / 4] = value; return;
    case CE_FED_SET: state[UP_STATE_HUNGER / 4] = 100 - value; return;
    case CE_HEALTH_SET:
        if (value) state[UP_STATE_HEALTH / 4] = value;
        else if (slot < 32) gCeDying |= 1u << slot;
        return;
    }
}

// Happiness or energy lowered by the executable, which stops at 1: 0 when that much was there.
static void CeStatLower(int code, int amount, int slot) {
    const unsigned at = UP_VILLAGER_STATE + (code == CE_ENERGY ? UP_STATE_ENERGY : UP_STATE_HAPPINESS);
    const unsigned char *v = MeVillager(slot);
    const bool none = v && PersonI32(v, at) + amount <= 0;
    gHost->effect(code, amount, slot);
    if (none) *(int *)(v + at) = 0;
}

static void CeDeathsNow() {
    const unsigned dying = gCeDying;
    gCeDying = 0;
    if (!dying || !CeCanKill()) return;
    typedef void (__fastcall *SetHealthFn)(void *state, void *edx, int health, int cause);
    for (int slot = 0; slot < 32; ++slot) {
        if (!(dying >> slot & 1)) continue;
        if (unsigned char *v = (unsigned char *)MeVillager(slot))
            ((SetHealthFn)(size_t)gEvAt[EV_SET_HEALTH])(v + UP_VILLAGER_STATE, 0, 0, CE_CAUSE_UNKNOWN);
    }
}
