// person_changes.h -- a family member's age, likes and dislikes, changed by the patcher: the rules that Details Screen
// Upgrades (b200upgrades.cpp) and a player's Custom Events (b200customevents_effects.inc) share. The places in the
// villager's record are b200upgrades_sites.h's (UP_*), included before this.
#pragma once

static int PersonI32(const unsigned char *p, unsigned at) { return *(const int *)(p + at); }

// Whether the game counts them grown up: 18 or older, or with a career or a baby on the way.
static bool PersonGrown(const unsigned char *v) {
    return PersonI32(v, UP_VILLAGER_AGE) >= UP_GROWN_UP_UNITS || PersonI32(v, UP_VILLAGER_CAREER) != -1
        || PersonI32(v, UP_VILLAGER_STATE + UP_STATE_PREGNANT) != 0;
}

// The values the Family History's "Values changed" record shows: age in years, health, happiness, energy, Fed.
static void PersonValues(const unsigned char *v, int out[5]) {
    const unsigned s = UP_VILLAGER_STATE;
    out[0] = PersonI32(v, UP_VILLAGER_AGE) / UP_UNITS_PER_YEAR;
    out[1] = PersonI32(v, s + UP_STATE_HEALTH);
    out[2] = PersonI32(v, s + UP_STATE_HAPPINESS);
    out[3] = PersonI32(v, s + UP_STATE_ENERGY);
    out[4] = 100 - PersonI32(v, s + UP_STATE_HUNGER);
}

// A list of 3 likes or dislikes as the game keeps it: -1 for an empty place, else a word's number.
static bool PersonWordsValid(const int *list) {
    for (int i = 0; i < 3; ++i)
        if (list[i] != -1 && (list[i] < 0 || list[i] >= UP_LIKE_COUNT)) return false;
    return true;
}
