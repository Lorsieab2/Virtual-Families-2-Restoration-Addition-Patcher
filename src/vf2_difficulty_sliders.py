"""The eleven 0.1x-10x Difficulty Sliders (the owner, 2026-11-29; the Virtual Villagers patcher's sliders, for VF2;
2026-12-03: Event and Collectible Frequency split in two, Event Frequency and Collectible Frequency).

Each slider is its own Optional patch row: off for players, ticked by Owner's Defaults (Select All ticks only Sickness
Speed and Food Eaten, as the Virtual Villagers patcher's Select All ticks its 0.1-10x Sickness and Hungrier
Villagers), and
its number (0.1x to 10x in tenths, 1x the normal game) is chosen in the row's own Settings... window: a track and a
number box, with a "?" guide.  The number is written into the executable when the patch is applied: the
executable's ".vf2sldr" section holds one little-endian 32-bit word per slider, the multiplier in TENTHS (10 = 1x),
and every patched executable carries the hooks, dormant.  A row that is not ticked leaves its word at 10, so the
game is the normal game there; a word of 10 makes its hook give back exactly what the game itself computed and draw
no number of its own.

The sliders multiply AFTER the game's own rules and items (the price cheats, Food Club, the Health Plan, the
Brokerage Account ...): they stack, never replace.  A chance the sliders add is drawn from the hooks' own xorshift
numbers: the game's rand() is called exactly as often as in the normal game (each hooked roll is the game's own
single GetRandom call, passed on).  The same hooks run in the game's catch-up paths (time away, the store's time
skip), because they sit on the game's own code those paths run.

This module is the one table every part reads (the generator, the bundle exporter, the patcher, the GUI and the
tests); src/ and work/ hold identical copies.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

SECTION = ".vf2sldr"          # the executable's section: SLIDER_COUNT words, tenths
SECTION_SYMBOL = "_gVF2SliderTenths"
SLOT_BYTES = 4
ONE_TENTHS = 10               # 1x, the normal game
MINIMUM_TENTHS = 1            # 0.1x
MAXIMUM_TENTHS = 100          # 10x
SETTINGS_SUFFIX = "_multiplier"     # the GUI settings file's key: "<key>_multiplier"


@dataclass(frozen=True)
class Slider:
    index: int            # its word in .vf2sldr
    key: str              # settings file "<key>_multiplier" (or "<key>_percent"), --<key>-multiplier
    setting_id: str       # the manifest row; its "?" guide has the same key
    label: str            # the row's and the slider's name
    owners_default: int   # the word Owner's Defaults sets (tenths, or whole percent)
    meaning: str          # what N does, for the command line, the log and the Transparency Log
    unit: str = "x"       # "x": a 0.1x-10x multiplier in tenths; "%": a whole percent (the bank's interest rate)
    minimum: int = MINIMUM_TENTHS     # the word's range
    maximum: int = MAXIMUM_TENTHS

    @property
    def percent(self) -> bool:
        return self.unit == "%"

    @property
    def settings_key(self) -> str:
        return self.key + ("_percent" if self.percent else SETTINGS_SUFFIX)

    @property
    def cli_option(self) -> str:
        return "--" + self.settings_key.replace("_", "-")

    # Every word defaults to 10: 1x, or the game's own 10% interest. A word of 10 is the normal game.
    def number(self, word: int) -> int | float:
        """What a word stands for: a multiplier (20 -> 2) or a percent (1 -> 1)."""
        return word if self.percent else number_of(word)

    def word(self, value) -> int | None:
        """The word for a number (2 -> 20, or 1% -> 1), or None when it is not one this slider takes."""
        if self.percent:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value \
                    or value != int(value):
                return None
            word = int(value)
        else:
            word = tenths_of(value)
        return word if word is not None and self.minimum <= word <= self.maximum else None

    def clamp(self, value) -> int | float | None:
        """`value` kept within this slider's range (a multiplier to a tenth, a percent to a whole), or None."""
        if not self.percent:
            return clamp(value)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            return None
        if value in (float("inf"), float("-inf")):
            return self.maximum if value > 0 else self.minimum
        return max(self.minimum, min(self.maximum, int(round(value))))

    def parse(self, text: str) -> int | float | None:
        """What the number box was given, kept within the range, or None."""
        if not self.percent:
            return parse_typed(text)
        cleaned = str(text).strip().rstrip("%").strip().replace(",", ".")
        try:
            value = float(cleaned) if cleaned and cleaned.isascii() else None
        except ValueError:
            value = None
        return None if value is None or value != value else self.clamp(value)

    def label_for(self, value) -> str:
        """The box's text: "-2" / "2" for a multiplier, "1%" for a percent."""
        return f"{int(value)}%" if self.percent else label_of(value)

    def text_for(self, value) -> str:
        return str(int(value)) if self.percent else text_of(value)

    @property
    def default_number(self) -> int | float:
        return self.number(ONE_TENTHS)


SLIDERS = (
    Slider(0, "prices", "prices_slider", "0.1-10x Prices", 20,
           "everything in the store costs this many times its price (after Food Club, the Health Plan, sales and "
           "the price cheats; rounded to the nearest dollar, never below $1 for an item that costs something)"),
    Slider(1, "sickness", "sickness_slider", "0.1-10x Sickness Speed", 20,
           "a healthy family member catches a symptom or an infection this many times as often"),
    Slider(2, "food_eaten", "food_eaten_slider", "0.1-10x Food Eaten", 20,
           "each meal and each bit of wasted food takes this many times the food from the pantry"),
    Slider(3, "career_progress", "career_progress_slider", "0.1-10x Career Progress Speed", 10,
           "each piece of work done (and each career boost) moves the promotion bar this many times as far"),
    Slider(4, "salary", "salary_slider", "0.1-10x Salary Payouts", 5,
           "the salary paid every half hour and the pay for each job done are this many times the normal pay, at "
           "every career level"),
    # The coordinator, 2026-11-29 (to match the Virtual Families 1 patcher): a whole-percent rate, not a multiplier,
    # so the Brokerage Account still adds 2% a purchase up to 11% from it.
    Slider(5, "interest_rate", "bank_interest_rate", "1-11% Bank Interest Rate", 1,
           "the family's daily bank interest rate until they buy the Brokerage Account (the game's own is 10%); "
           "each Brokerage Account purchase then adds 2% up to 11% as in the game", unit="%", minimum=1,
           maximum=11),
    Slider(6, "food_gain", "food_gain_slider", "0.1-10x Food Gained per Food Source", 10,
           "every food source gives this many times its food: groceries, Food Club deliveries and top-ups, "
           "events and the food cheats' + 100 and + 10,000 (their Max sets the most food there can be)"),
    Slider(7, "age_speed", "age_speed_slider", "0.1-10x Age Timer Speed", 10,
           "the family's age clock runs this many times as fast: growing up, needs, pay, pregnancy and old age "
           "all follow it"),
    Slider(8, "skill_success", "skill_success_slider", "0.1-10x Skill/Career Practice Success", 10,
           "each piece of work succeeds this many times as often (never more than every time)"),
    # Event Frequency and Collectible Frequency (the owner, 2026-12-03: the one "Event and Collectible Frequency"
    # slider split in two, as the Virtual Villagers patcher's More Frequent Island Events and Collectible and Mushroom
    # Frequency; Owner's Defaults ticks both, Random Events at 4x and collectibles at 1x). Event Frequency keeps the
    # old slider's word, row and keys, so a saved number still reaches it; Collectible Frequency is a new word, 10,
    # and takes the old number too when a settings file has none of its own (collectible_migrated).
    Slider(9, "event_frequency", "event_frequency_slider", "0.1-10x Event Frequency", 40,
           "Random Events (e-mail and pop-up) come this many times as often"),
    Slider(10, "collectible_frequency", "collectible_frequency_slider", "0.1-10x Collectible Frequency", 10,
           "collectibles come this many times as often"),
)
SLIDER_COUNT = len(SLIDERS)
SLIDER_BY_SETTING = {slider.setting_id: slider for slider in SLIDERS}
SLIDER_BY_KEY = {slider.key: slider for slider in SLIDERS}
SETTING_IDS = tuple(slider.setting_id for slider in SLIDERS)
EVENT_FREQUENCY = SLIDER_BY_SETTING["event_frequency_slider"]
COLLECTIBLE_FREQUENCY = SLIDER_BY_SETTING["collectible_frequency_slider"]

# Learning Skills Never Fails (the owner, 2026-12-03: the Virtual Villagers patcher's row of that name, in both Virtual
# Families patchers): every work session's practice roll succeeds. It is the very roll the Skill/Career Practice
# Success slider scales (CVillagerSkills::ChanceOfCareerSuccess's rand(160) < 10 x (level + 9), at least 90), so it
# needs no code of its own: the patcher writes that slider's word as 10x, where (10 x 159 + 9) / 100 = 16 is below
# 90 at every career level. It wins over the slider: while it is ticked the slider's own number is not used.
NEVER_FAILS_SETTING_ID = "learning_skills_never_fails"
NEVER_FAILS_LABEL = "Learning Skills Never Fails"
NEVER_FAILS_SLIDER_SETTING = "skill_success_slider"
NEVER_FAILS_TENTHS = MAXIMUM_TENTHS

# The Difficulty presets (the owner, 2026-12-03: Easy / Normal / Hard, as the Virtual Villagers games' Options dialog
# names them; the owner approved these numbers on 2026-12-03). Each sets all eleven sliders at once:
# a slider at its normal number (1x, or the game's own 10%) is unticked, any other is ticked. Normal is the normal
# game. Owner's Defaults is separate and unchanged.
PRESET_NAMES = ("Easy", "Normal", "Hard")
PRESETS: dict[str, dict[str, int | float]] = {
    "Easy": {"prices_slider": 0.5, "sickness_slider": 0.5, "food_eaten_slider": 0.5, "career_progress_slider": 2,
             "salary_slider": 2, "bank_interest_rate": 11, "food_gain_slider": 2, "age_speed_slider": 1,
             "skill_success_slider": 2, "event_frequency_slider": 1, "collectible_frequency_slider": 1},
    "Normal": {"prices_slider": 1, "sickness_slider": 1, "food_eaten_slider": 1, "career_progress_slider": 1,
               "salary_slider": 1, "bank_interest_rate": 10, "food_gain_slider": 1, "age_speed_slider": 1,
               "skill_success_slider": 1, "event_frequency_slider": 1, "collectible_frequency_slider": 1},
    "Hard": {"prices_slider": 2, "sickness_slider": 2, "food_eaten_slider": 2, "career_progress_slider": 0.5,
             "salary_slider": 0.5, "bank_interest_rate": 5, "food_gain_slider": 0.5, "age_speed_slider": 1,
             "skill_success_slider": 0.5, "event_frequency_slider": 1, "collectible_frequency_slider": 1},
}
PRESETS_INTRO = ("Difficulty: Easy, Normal or Hard sets all eleven Difficulty Sliders at once; Normal is the normal "
                 "game. Owner's Defaults is separate.")


def preset_numbers(name: str) -> dict[str, int | float]:
    """The eleven numbers a preset gives, by setting id (KeyError for an unknown preset)."""
    return dict(PRESETS[name])


def preset_ticks(name: str) -> set[str]:
    """The slider rows a preset ticks: those whose number is not the slider's normal one."""
    numbers = PRESETS[name]
    return {slider.setting_id for slider in SLIDERS if numbers[slider.setting_id] != slider.default_number}

# The Settings... window's lines (shown above the slider).
SETTINGS_BUTTON = "Settings..."
RATE_SETTINGS_INTRO = (
    "Drag the slider or type a whole percent, 1% to 11%, in the box. It is used only while this patch is ticked. "
    "Apply the patches again after changing it.")
SETTINGS_INTRO = (
    "The slider reads -10 to 10: 10 is 10 times, -10 a tenth, -2 half, and 1, in the middle, the normal game. Drag "
    "it or type a number in the box (0.5 and -2 both mean half). It is used only while this patch is ticked. Apply "
    "the patches again after changing it.")


# ---------------------------------------------------------------- numbers
def tenths_of(value) -> int | None:
    """A multiplier as whole tenths (2 -> 20, 0.5 -> 5), or None when it is not a number of at most one decimal place."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    if value in (float("inf"), float("-inf")):
        return None
    tenths = round(value * 10)
    if abs(value * 10 - tenths) > 1e-6:
        return None
    return int(tenths)


def number_of(tenths: int) -> int | float:
    """The multiplier `tenths` stand for: an int when whole (20 -> 2), else one decimal place (5 -> 0.5)."""
    return tenths // 10 if tenths % 10 == 0 else round(tenths / 10, 1)


def text_of(value) -> str:
    """A multiplier as players read it and the settings file keeps it: "2", "0.5"."""
    tenths = tenths_of(value)
    if tenths is None:
        raise ValueError(f"not a multiplier: {value!r}")
    return str(tenths // 10) if tenths % 10 == 0 else f"{tenths // 10}.{tenths % 10}"


def label_of(value) -> str:
    """The slider's label for a multiplier, as the Virtual Villagers patcher shows it: "2", "-2" for half, "1"."""
    if value >= 1:
        return text_of(value)
    divisor = round(1 / value, 1)
    return "-" + (str(int(divisor)) if divisor == int(divisor) else f"{divisor:g}")


def clamp(value) -> int | float | None:
    """`value` rounded to a tenth and kept within 0.1..10 (a saved 0 is 0.1, a saved 500 is 10), or None when it is
    not a number (a bool, text, NaN)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return None
    if value in (float("inf"), float("-inf")):
        return number_of(MAXIMUM_TENTHS if value > 0 else MINIMUM_TENTHS)
    tenths = round(value * 10)
    return number_of(max(MINIMUM_TENTHS, min(MAXIMUM_TENTHS, tenths)))


def parse_typed(text: str) -> int | float | None:
    """What the number box was given ("0.5", ".5", "2", "2x", "1,5", "-2"): the multiplier, rounded to a tenth and
    kept within 0.1..10, or None when nothing like a number was typed.  -2 is half (the slider's own labels); -1 to 0
    is the middle, 1x."""
    cleaned = str(text).strip().rstrip("xX").strip().replace(",", ".")
    if not cleaned or not cleaned.isascii():
        return None
    sign = 1
    if cleaned[0] in "+-":
        sign = -1 if cleaned[0] == "-" else 1
        cleaned = cleaned[1:]
    whole, dot, fraction = cleaned.partition(".")
    if not (whole or fraction) or (whole and not whole.isdigit()) or (fraction and not fraction.isdigit()):
        return None
    value = sign * float((whole or "0") + "." + (fraction or "0"))
    value = max(-1e12, min(1e12, value))
    if value <= -1:
        value = 1 / -value
    elif value <= 0:
        value = 1
    return clamp(value)


SETTINGS_GROUP = "difficulty_sliders"     # the GUI settings file keeps the numbers under this key (as VF1)


def collectible_migrated(group: dict) -> dict:
    """A settings file's "difficulty_sliders" group with Collectible Frequency's number carried over from Event
    Frequency's when only the old single slider's number is there (a file written before the owner split "Event and
    Collectible Frequency" in two, 2026-12-03): nothing changes for that player."""
    event_key, collectible_key = EVENT_FREQUENCY.settings_key, COLLECTIBLE_FREQUENCY.settings_key
    if collectible_key in group or event_key not in group:
        return group
    return {**group, collectible_key: group[event_key]}


def saved_value(settings, slider: Slider) -> int | float:
    """The slider's number a settings file holds ({"difficulty_sliders": {"prices_multiplier": 2, ...}}), kept within
    its range, or its normal-game number (1x; 10%) when missing or not a number. A file from before the split keeps
    its event_frequency_multiplier for Collectible Frequency too (collectible_migrated)."""
    group = settings.get(SETTINGS_GROUP) if isinstance(settings, dict) else None
    group = collectible_migrated(group) if isinstance(group, dict) else None
    value = group.get(slider.settings_key) if isinstance(group, dict) else None
    clamped = slider.clamp(value)
    return slider.default_number if clamped is None else clamped


# The track is logarithmic (as in the Virtual Villagers patcher): 1,000 steps from 0.1 to 10, 1 in the middle.
TRACK_STEPS = 1000


def track_position(value) -> int:
    """The track step (0..TRACK_STEPS) nearest a multiplier."""
    low, high = MINIMUM_TENTHS / 10, MAXIMUM_TENTHS / 10
    value = min(max(float(value), low), high)
    return round(math.log(value / low) / math.log(high / low) * TRACK_STEPS)


def track_value(position) -> int | float:
    """The multiplier at a track step, rounded to a tenth."""
    low, high = MINIMUM_TENTHS / 10, MAXIMUM_TENTHS / 10
    position = min(max(float(position), 0.0), TRACK_STEPS)
    return clamp(low * (high / low) ** (position / TRACK_STEPS))


def section_bytes(tenths_by_index: dict[int, int] | None = None) -> bytes:
    """The .vf2sldr words for the given tenths (every other slider at 1x)."""
    words = [ONE_TENTHS] * SLIDER_COUNT
    for index, tenths in (tenths_by_index or {}).items():
        if not MINIMUM_TENTHS <= tenths <= MAXIMUM_TENTHS:
            raise ValueError(f"slider {index}: {tenths} tenths is outside {MINIMUM_TENTHS}..{MAXIMUM_TENTHS}")
        words[index] = tenths
    return b"".join(int(word).to_bytes(SLOT_BYTES, "little") for word in words)


def word_bytes(tenths: int) -> bytes:
    if not MINIMUM_TENTHS <= tenths <= MAXIMUM_TENTHS:
        raise ValueError(f"{tenths} tenths is outside {MINIMUM_TENTHS}..{MAXIMUM_TENTHS}")
    return int(tenths).to_bytes(SLOT_BYTES, "little")


def word_is_valid(data: bytes) -> bool:
    """Whether 4 bytes are a slider word the patcher could have written (1..100 tenths)."""
    return len(data) == SLOT_BYTES and MINIMUM_TENTHS <= int.from_bytes(data, "little") <= MAXIMUM_TENTHS


# ---------------------------------------------------------------- the executable's arithmetic, mirrored
# These four mirror VF2_SLIDER_MATH_C exactly (tests/test_difficulty_sliders.py compiles the C and compares).
def scale(x: int, tenths: int, u: int) -> int:
    """x (>= 0) times tenths/10 ON AVERAGE: the whole part, plus one when u (0..9, the hook's own number) is below
    the rest (3 food at 0.5x: 1 or 2, 1.5 on average).  Capped at 0x7FFFFFFF."""
    product = x * tenths
    whole = product // 10 + (1 if u < product % 10 else 0)
    return min(whole, 0x7FFFFFFF)


def scale_signed(x: int, tenths: int, u: int) -> int:
    """scale() keeping the sign (a food loss stays a loss)."""
    return scale(x, tenths, u) if x >= 0 else -scale(-x, tenths, u)


def scale_round(x: int, tenths: int) -> int:
    """x times tenths/10 rounded to the nearest whole (half up), never below 1 when x > 0; 0 and below unchanged
    (a free item stays free).  Capped at 0x7FFFFFFF.  No chance at all: a price is the same every time it is shown."""
    if x <= 0:
        return x
    whole = (x * tenths + 5) // 10
    return min(max(whole, 1), 0x7FFFFFFF)


def roll_low(r: int, tenths: int, u: int) -> int:
    """A roll r of the game's rand(M) for a test that passes when the roll is LOW (r < T): (10 r + u) / tenths.  10 r
    + u is spread evenly over 0..10M-1, so the test passes tenths/10 times as often (every time, at most)."""
    if r < 0:
        return r
    return (r * 10 + u) // tenths


def interval(seconds: int, tenths: int, u: int) -> int:
    """An interval divided by tenths/10: seconds x 10 / tenths, plus one when u (0..tenths-1) is below the rest; at
    least 1."""
    product = seconds * 10
    whole = product // tenths + (1 if u < product % tenths else 0)
    return max(whole, 1)


def career_progress_delta(level: int, room_tech: int, career_type: int) -> int:
    """What CVillagerSkills::AdvanceCareer adds to the promotion bar (its object code, pinned by the generator):
    (4 x room tech + 20) / (level + 1), times 7 / 3 / 2 at levels 0 / 1 / 2, once at 3..6, nothing at 7.  A career
    of type 0 (none) counts room tech 1."""
    tech = room_tech if career_type in (1, 2, 3) else 1
    divisor = level + 1 if level + 1 != 0 else 1
    step = int((tech * 4 + 20) / divisor)          # idiv: truncates toward zero
    if level == 0:
        return step * 7
    if level == 1:
        return step * 3
    if level == 2:
        return step * 2
    if level >= 7:
        return 0
    return step


VF2_SLIDER_MATH_C = r"""
/* vf2_slider_math: the Difficulty Sliders' arithmetic (src/vf2_difficulty_sliders.py mirrors it). */
#define VF2S_ONE 10u
#define VF2S_MIN 1u
#define VF2S_MAX 100u
static unsigned int vf2s_clamp_tenths(unsigned int t) {
    return t < VF2S_MIN ? VF2S_MIN : (t > VF2S_MAX ? VF2S_MAX : t);
}
static unsigned int vf2s_scale(unsigned int x, unsigned int t, unsigned int u) {
    unsigned __int64 p = (unsigned __int64)x * t;
    unsigned __int64 w = p / 10u;
    if (u < (unsigned int)(p % 10u)) ++w;
    return w > 0x7FFFFFFFu ? 0x7FFFFFFFu : (unsigned int)w;
}
static int vf2s_scale_signed(int x, unsigned int t, unsigned int u) {
    if (x >= 0) return (int)vf2s_scale((unsigned int)x, t, u);
    return -(int)vf2s_scale((unsigned int)(-(__int64)x > 0x7FFFFFFF ? 0x7FFFFFFF : -(__int64)x), t, u);
}
static int vf2s_scale_round(int x, unsigned int t) {
    unsigned __int64 w;
    if (x <= 0) return x;
    w = ((unsigned __int64)x * t + 5u) / 10u;
    if (w < 1u) w = 1u;
    return w > 0x7FFFFFFFu ? 0x7FFFFFFF : (int)w;
}
static int vf2s_roll_low(int r, unsigned int t, unsigned int u) {
    if (r < 0) return r;
    return (int)(((unsigned __int64)(unsigned int)r * 10u + u) / t);
}
static unsigned int vf2s_interval(unsigned int seconds, unsigned int t, unsigned int u) {
    unsigned __int64 p = (unsigned __int64)seconds * 10u;
    unsigned __int64 w = p / t;
    if (u < (unsigned int)(p % t)) ++w;
    if (w < 1u) w = 1u;
    return w > 0x7FFFFFFFu ? 0x7FFFFFFFu : (unsigned int)w;
}
static int vf2s_career_delta(int level, int room_tech, int career_type) {
    int tech = (career_type == 1 || career_type == 2 || career_type == 3) ? room_tech : 1;
    int divisor = level + 1 != 0 ? level + 1 : 1;
    int step = (tech * 4 + 20) / divisor;
    if (level == 0) return step * 7;
    if (level == 1) return step * 3;
    if (level == 2) return step * 2;
    if (level >= 7) return 0;
    return step;
}
"""


# The executable's hooks (appended to vf2_special_upgrade_effects.cpp by the generator; CFoodStore, CMoney,
# ldwGameState, CVillagerSkills, CTech and the two money/food wrappers are declared there).  Every symbol a site is
# retargeted to is named in HOOK_SYMBOLS below.
VF2_SLIDER_HOOKS_CPP = r"""
// ---------------------------------------------------------------- Difficulty Sliders (src/vf2_difficulty_sliders.py)
// .vf2sldr: one word per slider, the multiplier in tenths (10 = 1x), written by the patcher when the row is ticked.
// A word of 10 gives back exactly what the game computed and draws no number of its own.
#pragma section(".vf2sldr", read, write)
extern "C" __declspec(allocate(".vf2sldr"))
volatile unsigned int gVF2SliderTenths[__VF2_SLIDER_COUNT__] = {__VF2_SLIDER_DEFAULTS__};

// The Money Doubler and the Food Doubler (the owner, 2026-12-13: the Virtual Villagers patcher's Tech and Food Point
// Doublers, in money; src/vf2_difficulty_sliders.py DOUBLERS_*). .vf2dbl: "VDBL", its version (1), the bits the family
// owns (bit 0 the Money Doubler, bit 1 the Food Doubler) and a spare word. vf2upgrades_b200.dll finds the section in
// the running executable and writes the bits from the save's Doublers file after each load and at each purchase;
// theGameState::Init (a new family, Start Over) clears them here. 0, or a game without the DLL: the normal game.
#pragma section(".vf2dbl", read, write)
extern "C" __declspec(allocate(".vf2dbl"))
volatile unsigned int gVF2Doublers[4] = {__VF2_DOUBLERS_DEFAULTS__};

__VF2_SLIDER_MATH__

extern "C" unsigned __int64 __rdtsc(void);
#pragma intrinsic(__rdtsc)
// The real member functions the hooks pass on to (thiscall called as fastcall: ecx = this, edx unused).
#pragma comment(linker, "/alternatename:@VF2SliderNativeAdvanceCareer@20=?AdvanceCareer@CVillagerSkills@@QAEXAAVCVillager@@_N1@Z")
#pragma comment(linker, "/alternatename:@VF2SliderNativeSeconds@8=?Seconds@CGameTime@@QAE?BIXZ")
#pragma comment(linker, "/alternatename:@VF2SliderNativeUpdateInterest@8=?UpdateInterest@CMoney@@AAEXXZ")
#pragma comment(linker, "/alternatename:@VF2SliderNativeBankingDlg@8=??0CBankingDlg@@QAE@XZ")
extern "C" void __fastcall VF2SliderNativeAdvanceCareer(void *skills, void *, void *villager, int paid, int promote);
extern "C" unsigned int __fastcall VF2SliderNativeSeconds(void *gameTime, void *);
extern "C" void __fastcall VF2SliderNativeUpdateInterest(CMoney *money, void *);
extern "C" void *__fastcall VF2SliderNativeBankingDlg(void *dialog, void *);

static unsigned int gVF2SliderSeed = 0;

// The hooks' own numbers (xorshift32): the game's rand() is never drawn for them.
static unsigned int VF2SliderNext() {
    unsigned int x = gVF2SliderSeed;
    if (x == 0) {
        x = (unsigned int)__rdtsc() ^ 0x9E3779B9u;
        if (x == 0) x = 0x9E3779B9u;
    }
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    gVF2SliderSeed = x;
    return x;
}

static unsigned int VF2SliderTenths(int index) {
    return vf2s_clamp_tenths(gVF2SliderTenths[index]);
}

// 0 Prices: VF2ApplyPriceMultiplier (every store price, after the game's own price and the price cheats).
extern "C" int __cdecl VF2SliderScalePrice(int price) {
    unsigned int t = VF2SliderTenths(0);
    return t == VF2S_ONE ? price : vf2s_scale_round(price, t);
}

// 1 Sickness Speed: CVillagerState::UpdateDisease's rand(1000) < chance, for a healthy villager.
extern "C" int __cdecl VF2SliderSicknessRoll(int limit) {
    int roll = ldwGameState::GetRandom(limit);
    unsigned int t = VF2SliderTenths(1);
    return t == VF2S_ONE ? roll : vf2s_roll_low(roll, t, VF2SliderNext() % 10u);
}

// 2 Food Eaten: the physiology upkeep's meal (-3) and waste (-3) and CVillagerPlans' meal (-hunger / 2).
extern "C" void __fastcall VF2SliderFoodEatenAdjust(CFoodStore *store, void *, int amount) {
    unsigned int t = VF2SliderTenths(2);
    if (t != VF2S_ONE) amount = vf2s_scale_signed(amount, t, VF2SliderNext() % 10u);
    VF2FoodAdjustAndAward(store, 0, amount);
}

// 3 Career Progress Speed: every call of CVillagerSkills::AdvanceCareer.  The bar is moved by the difference first,
// so the game's own promotion check (3,000) inside AdvanceCareer sees the scaled total.
extern "C" void __fastcall VF2SliderAdvanceCareer(CVillagerSkills *skills, void *, void *villager, int paid, int promote) {
    unsigned int t = VF2SliderTenths(3);
    if (t != VF2S_ONE && skills) {
        unsigned char *raw = (unsigned char *)skills;
        int type = (int)skills->CareerType();
        int tech = 1;
        if (type == 1) tech = Tech.Level((ETech)0);
        else if (type == 2) tech = Tech.Level((ETech)1);
        else if (type == 3) tech = Tech.Level((ETech)2);
        int delta = vf2s_career_delta(*(int *)(raw + 4), tech, type);
        if (delta > 0) *(int *)(raw + 8) += vf2s_scale_signed(delta, t, VF2SliderNext() % 10u) - delta;
    }
    VF2SliderNativeAdvanceCareer(skills, 0, villager, paid, promote);
}

// 4 Salary Payouts: the physiology upkeep's salary (salary / 4 every 3 units) and AdvanceCareer's pay (salary x 0.06).
extern "C" void __fastcall VF2SliderSalaryAdjust(CMoney *money, void *, float amount, bool advanceAchievements) {
    unsigned int t = VF2SliderTenths(4);
    if (t != VF2S_ONE) amount = amount * (float)t / 10.0f;
    if ((gVF2Doublers[2] & 1u) && amount > 0.0f) amount *= 2.0f;   // the Money Doubler: a payment, never a loss
    VF2MoneyAdjustAndAward(money, 0, amount, advanceAchievements);
}

// 5 Bank Interest Rate (whole percent, 1..11; 10 = the game's own 10%): the rate of a family whose stored rate is still
// the game's untouched 10% (CMoney::Reset's 0x3DCCCCCD; the Brokerage Account never leaves exactly that). The saved
// rate is never changed by the slider: it is put in place only while the game pays or shows interest, so unticking the
// row is the normal game again. A Brokerage Account purchase climbs from it (VF2SliderBankBaseRate).
static unsigned int VF2SliderInterestPercent() {
    unsigned int p = gVF2SliderTenths[5];
    return p < 1u ? 1u : (p > 11u ? 11u : p);
}

extern "C" float __cdecl VF2SliderBankBaseRate(float stored) {
    union { float f; unsigned int u; } bits;
    bits.f = stored;
    if (bits.u != 0x3DCCCCCDu) return stored;
    unsigned int p = VF2SliderInterestPercent();
    return p == 10u ? stored : (float)p / 100.0f;
}

// Every call of CMoney::UpdateInterest (the payment: balance x rate x days, at most 2 days).
extern "C" void __fastcall VF2SliderUpdateInterest(CMoney *money, void *) {
    float stored = money->bankingInterest;
    float rate = VF2SliderBankBaseRate(stored);
    money->bankingInterest = rate;
    VF2SliderNativeUpdateInterest(money, 0);
    if (money->bankingInterest == rate) money->bankingInterest = stored;
}

// The Bank window (CBankingDlg's constructor): it shows the rate and the next payment from the same field.
extern "C" void *__fastcall VF2SliderBankingDlg(void *dialog, void *) {
    float stored = Money.bankingInterest;
    float rate = VF2SliderBankBaseRate(stored);
    Money.bankingInterest = rate;
    void *result = VF2SliderNativeBankingDlg(dialog, 0);
    if (Money.bankingInterest == rate) Money.bankingInterest = stored;
    return result;
}

// 6 Food Gained per Food Source: VF2FoodAdjustAndAward, for a gain (every CFoodStore::Adjust of the game goes there).
extern "C" int __cdecl VF2SliderScaleFoodGain(int amount) {
    unsigned int t = VF2SliderTenths(6);
    if (t == VF2S_ONE || amount <= 0) return amount;
    return (int)vf2s_scale((unsigned int)amount, t, VF2SliderNext() % 10u);
}

// The Food Doubler: the grocery bag's food (+150, an organic one +250), the one food source Virtual Families 2 has (the
// Virtual Villagers patcher's scope: never a purchase, the Food Club, a cheat or an event). Then VF2FoodAdjustAndAward,
// as every food gain (the Food Gained slider stacks).
extern "C" void __fastcall VF2DoublerFoodSourceAdjust(CFoodStore *store, void *, int amount) {
    if ((gVF2Doublers[2] & 2u) && amount > 0) amount = amount > 0x3FFFFFFF ? 0x7FFFFFFF : amount * 2;
    VF2FoodAdjustAndAward(store, 0, amount);
}

// theGameState::Init's Achievement.Reset (VF2ResetAchievementsForNewVillage): a new family or Start Over owns no
// Doubler. A load goes on to the DLL, which writes the save's own bits.
extern "C" void __cdecl VF2DoublersNewVillage() {
    gVF2Doublers[2] = 0u;
}

// 7 Age Timer Speed: AllVillagersTimeflowUpkeep's `call GetSecondsFromGameStart; sub eax, edi; add [accumulator],
// eax`, with edi = the villager's stamp.  The clock it returns is the stamp plus the scaled time since it, so the
// accumulator gains the scaled seconds; the game's own caps and pause rule come after, unchanged.
extern "C" unsigned int __cdecl VF2SliderAgeNowC(ldwGameState *clock, unsigned int stamp) {
    unsigned int now = clock->GetSecondsFromGameStart();
    unsigned int t = VF2SliderTenths(7);
    if (t == VF2S_ONE || now <= stamp) return now;
    unsigned int scaled = vf2s_scale(now - stamp, t, VF2SliderNext() % 10u);
    if (scaled > 0xFFFFFFFFu - stamp) scaled = 0xFFFFFFFFu - stamp;
    return stamp + scaled;
}

extern "C" __declspec(naked) void VF2SliderAgeNow() {
    __asm {
        push edi                        // the villager's stamp
        push ecx                        // the game state (its clock)
        call VF2SliderAgeNowC
        add esp, 8
        ret
    }
}

// 8 Skill/Career Practice Success: CVillagerSkills::ChanceOfCareerSuccess's rand(160) < 10 x (level + 9).
extern "C" int __cdecl VF2SliderCareerSuccessRoll(int limit) {
    int roll = ldwGameState::GetRandom(limit);
    unsigned int t = VF2SliderTenths(8);
    return t == VF2S_ONE ? roll : vf2s_roll_low(roll, t, VF2SliderNext() % 10u);
}

// 10 Collectible Frequency (the owner, 2026-12-03: its own slider, no longer word 9's): CCollectableItem::Update's
// spawn roll (rand(6,600 or 3,300) < 3).
extern "C" int __cdecl VF2SliderCollectibleRoll(int limit) {
    int roll = ldwGameState::GetRandom(limit);
    unsigned int t = VF2SliderTenths(10);
    return t == VF2S_ONE ? roll : vf2s_roll_low(roll, t, VF2SliderNext() % 10u);
}

// 9 Event Frequency: theMainScene::UpdateScene's next Random Event check (now + 3,600 game seconds, three places):
// the clock it reads there is moved so that now + 3,600 becomes now + 3,600 / N.
extern "C" unsigned int __fastcall VF2SliderEventTimerSeconds(void *gameTime, void *) {
    unsigned int now = VF2SliderNativeSeconds(gameTime, 0);
    unsigned int t = VF2SliderTenths(9);
    if (t == VF2S_ONE) return now;
    return now + vf2s_interval(3600u, t, VF2SliderNext() % t) - 3600u;
}
"""

# The symbols the generator retargets call sites to (the object files' names for the hooks above).
HOOK_SYMBOLS = {
    "sickness": "_VF2SliderSicknessRoll",
    "food_eaten": "@VF2SliderFoodEatenAdjust@12",
    "career_progress": "@VF2SliderAdvanceCareer@20",
    "salary": "@VF2SliderSalaryAdjust@16",
    "interest_rate": "@VF2SliderUpdateInterest@8",
    "bank_window": "@VF2SliderBankingDlg@8",
    "age_speed": "_VF2SliderAgeNow",
    "skill_success": "_VF2SliderCareerSuccessRoll",
    "collectibles": "_VF2SliderCollectibleRoll",
    "events": "@VF2SliderEventTimerSeconds@8",
    "food_source": "@VF2DoublerFoodSourceAdjust@12",
}

# The Money Doubler and the Food Doubler (the owner, 2026-12-13): the executable's .vf2dbl section, four words.
DOUBLERS_SECTION = ".vf2dbl"
DOUBLERS_SYMBOL = "_gVF2Doublers"
DOUBLERS_MAGIC = 0x4C424456           # "VDBL"
DOUBLERS_VERSION = 1
DOUBLERS_BITS_WORD = 2                # bit 0 the Money Doubler, bit 1 the Food Doubler
DOUBLER_MONEY_BIT = 1
DOUBLER_FOOD_BIT = 2
DOUBLERS_WORDS = (DOUBLERS_MAGIC, DOUBLERS_VERSION, 0, 0)
DOUBLERS_NEW_VILLAGE_SYMBOL = "_VF2DoublersNewVillage"


def hooks_cpp() -> str:
    """The hooks' C++ with the shared arithmetic in place and one .vf2sldr word per slider, each 10 (1x)."""
    return (VF2_SLIDER_HOOKS_CPP.replace("__VF2_SLIDER_MATH__", VF2_SLIDER_MATH_C.strip())
            .replace("__VF2_SLIDER_COUNT__", str(SLIDER_COUNT))
            .replace("__VF2_DOUBLERS_DEFAULTS__", ", ".join(f"{w:#x}u" for w in DOUBLERS_WORDS))
            .replace("__VF2_SLIDER_DEFAULTS__", ", ".join([str(ONE_TENTHS)] * SLIDER_COUNT)))
