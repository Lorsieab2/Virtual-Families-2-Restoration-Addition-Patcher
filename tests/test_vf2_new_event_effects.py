"""The effects a custom event of format version 3 can have beyond the earlier ones: a like, a dislike, the age, a
hairstyle, a collectible and a tray item (the Virtual Families 1 patcher's words and numbers; its rename and child
effects cannot be made here and say so).

* the patcher reads, writes and compiles them, only in an event with Version: 3;
* in a process built from b200customevents.cpp (VF2_VCVARS32), with a stand-in family member: each change is made once,
  its line and the Family History say what came of it, and one that cannot be made changes nothing;
* an age moves the age unit lived through and a pregnancy's start with it (the game lives through every unit between the
  two ages at once, hunger and all), pinned in the game's own upkeep code."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runtime" / "native" / "b200customevents"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "runtime"))

import b200_events_sites as S  # noqa: E402
import vf2_custom_event_library as lib  # noqa: E402
import vf2_custom_events as ce  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
RUNNING, SNAKES = ce.like_words().index("running"), ce.like_words().index("snakes")
EFFECTS = {
    "Like: running person": ("like", RUNNING, 0),
    "Dislike: snakes person": ("dislike", SNAKES, 0),
    "Age: -5 person": ("age", -5, 0),
    "Age: +35 person": ("age", 35, 0),
    "Age: set 18 person": ("age", 18, 1),
    "Hairstyle: random person": ("hairstyle", 0, 0),
    "Collectible: yes": ("give_collectible", 0, 0),
    "Tray item: yes": ("give_tray_item", 0, 0),
}


def one(text: str) -> ce.CustomEvent:
    [ev] = ce.parse(text, "t.txt")
    return ev


def with_effect(line: str, version: str = "Version: 3\n") -> str:
    return f"Event: X\n{version}Text: Hello {{name}}.\n{line}\n"


# ===================================================================== the format
@pytest.mark.parametrize("line", EFFECTS)
def test_each_line_is_read_written_and_compiled(line):
    ev = one(with_effect(line))
    assert ev.ok, ev.problems
    [x] = ev.pages[0].choices[0].outcomes[0].effects
    kind, a, b = EFFECTS[line]
    assert (x.kind, x.a, x.b, x.target) == (kind, a, b, 0)
    assert lib.effect_line(x) == line and lib.describe_effect(x) != kind
    assert lib.shape(one(lib.write_event(ev).text)) == lib.shape(ev)
    data = ce.compile_events([ev])[0].decode()
    assert data.startswith("VF2CE\t3\r\n") and f"\r\nX\t{ce.EFFECT_CODES[kind]}\t{a}\t{b}\t0\r\n" in data


@pytest.mark.parametrize("line, why", (
    ("Like: unicorns person", "Like: write one of the game's own words, such as running or snakes, then person"),
    ("Like: running everyone", "Like: write one of the game's own words, such as running or snakes, then person"),
    ("Age: 0 person", "Age: needs years from -35 to +35 (not 0), or set and an age"),
    ("Age: 36", "Age: needs years from -35 to +35 (not 0), or set and an age"),
    ("Age: set 4 person", "Age: set needs a number of years from 5 to 75"),
    ("Age: set 76 person", "Age: set needs a number of years from 5 to 75"),
    ("Hairstyle: blue person", "Hairstyle: write random person"),
    ("Collectible: 3", "Collectible: write yes"),
    ("Tray item: no", "Tray item: write yes"),
    ("Rename: Maya person", "Rename: works in Virtual Families 1 only"),
    ("Adopt: girl 5 house", "Adopt: works in Virtual Families 1 only"),
    ("Child: girl 5 house", "Child: works in Virtual Families 1 only"),
))
def test_anything_else_is_refused(line, why):
    assert one(with_effect(line)).problems == [f"line 4: {why}"]


def test_they_are_keywords_only_in_version_3():
    """An old event whose text has such a line, indented, keeps it, byte for byte."""
    ev = one("Event: X\nText: They wrote:\n  Age: 5\n  Child: yes\n  Like: always\n  Rename: never\n")
    assert ev.ok and ev.pages[0].text == "They wrote: Age: 5 Child: yes Like: always Rename: never"
    assert ce.compile_events([ev])[0].startswith(b"VF2CE\t1\r\n")
    assert one(with_effect("Age: 5 person", "")).problems[0].startswith("line 3: Age: needs Version: 3 (")


def test_a_hairstyle_carries_f27_and_the_lasting_ones_ask_first():
    assert ce.outcome_tags(one(with_effect("Hairstyle: random person")).pages[0].choices[0].outcomes[0]) == {"F27"}
    asks = {line for line in EFFECTS if one(with_effect(line)).changes_family}
    assert asks == {line for line in EFFECTS if line.startswith("Age")}
    assert one(with_effect("Sex change: yes")).changes_family
    assert not any(one(with_effect(line)).risky for line in EFFECTS)      # the compiled flag is the old question's
    assert ce.compile_events([one(with_effect("Age: 5 person"))])[1] == ["t.txt: X: ready (asks 'at your own risk' first)"]


# ===================================================================== a stat set to 0..100 (the owner, 2026-12-30)
SETS = {"Happiness": 33, "Health": 34, "Energy": 35, "Fed": 36}


@pytest.mark.parametrize("stat", SETS)
@pytest.mark.parametrize("who, target", (("person", 0), ("everyone", 1)))
@pytest.mark.parametrize("n", (0, 1, 100))
def test_every_stat_can_be_set_to_0(stat, who, target, n):
    line = f"{stat}: set {n} {who}"
    ev = one(with_effect(line))
    assert ev.ok, ev.problems
    [x] = ev.pages[0].choices[0].outcomes[0].effects
    kills = stat == "Health" and n == 0
    assert (x.kind, x.a, x.b, x.target, x.kills) == (stat.lower() + "_set", n, 0, target, kills)
    assert ev.risky == (stat == "Health" and n < 100)
    assert ce.outcome_tags(ev.pages[0].choices[0].outcomes[0]) == ({"F01", "F03"} if kills else set())
    assert lib.effect_line(x) == line and ("dies" in lib.describe_effect(x)) == kills
    assert lib.shape(one(lib.write_event(ev).text)) == lib.shape(ev)
    data = ce.compile_events([ev])[0].decode()
    assert data.startswith("VF2CE\t3\r\n") and f"\r\nX\t{SETS[stat]}\t{n}\t0\t{target}\r\n" in data


@pytest.mark.parametrize("stat", SETS)
def test_a_set_outside_0_to_100_is_refused_and_older_versions_say_so(stat):
    why = f"line 4: {stat}: set needs a number from 0 to 100, then everyone or person"
    for wrong in ("set 101 person", "set -1 person", "set person", "set"):
        assert one(with_effect(f"{stat}: {wrong}")).problems == [why], wrong
    assert one(with_effect(f"{stat}: 0 person")).problems == [
        f"line 4: {stat}: the number must be from -100 to +100 (not 0; write set 0 to make it 0)"]
    for version in ("", "Version: 2\n"):
        [said] = one(with_effect(f"{stat}: set 0 person", version)).problems
        assert "with set needs Version: 3" in said


@pytest.mark.parametrize("ticked", ("F01", "F03"))
def test_a_death_is_kept_out_by_either_filter(ticked):
    ev = one("Event: X\nVersion: 3\nText: a\nChoice: b\nHealth: set 0 person\n")
    assert ce.apply_filters(ev, {ticked}).event is None and ce.apply_filters(ev, {"F08", "F27"}).event is not None
    assert ce.apply_filters(one("Event: X\nVersion: 3\nText: a\nChoice: b\nHealth: set 1 person\n"), {ticked}).event is not None


# ===================================================================== the places in the game
def test_the_dlls_words_are_the_games():
    text = (SRC / "b200customevents_effects.inc").read_text(encoding="utf-8")
    words = "".join(re.findall(r'"([^"]*)"', text.split("kCeLikeWords[] =", 1)[1].split(";", 1)[0]))
    assert tuple(w.strip() for w in words.split(",")) == ce.like_words() and len(ce.like_words()) == 120
    assert len(set(ce.like_words())) == 120 and "CE_LIKE_COUNT = 120" in \
        (SRC / "b200customevents_writer.inc").read_text(encoding="utf-8")


def test_the_upkeep_lives_through_every_unit_between_the_two_ages():
    """AllVillagersRealtimePhysiologyAndProductivityUpkeep: ebx is a villager's state, whose +8 is compared with the age
    (state -0A0h) and counted up by one each turn; a birth comes when +24h, when not 0, plus 20 is under it."""
    path = os.environ.get("VF2_B200_CORE_EXE")
    if not path:
        pytest.skip("set VF2_B200_CORE_EXE")
    exe = Path(path).read_bytes()
    assert 0x6A54 == 0x6AF4 - 0xA0                                       # UP_VILLAGER_AGE, UP_VILLAGER_STATE
    for code in ("8B 4B 08 8D BB 60 FF FF FF 89 BD ?? ?? ?? ?? 3B 0F 0F 8D",
                 "8B 43 24 85 C0 0F 84 ?? ?? ?? ?? 83 C0 14 3B 43 08 0F 8D",
                 "FF 43 08 8B 06 3D BC 02 00 00"):
        pattern = b"".join(b"." if b == "??" else re.escape(bytes([int(b, 16)])) for b in code.split())
        assert len(re.findall(pattern, exe, re.S)) == 1, code


# ===================================================================== in a process built from the DLL's source
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
// one family member at home: slot 5
static unsigned char *gV;
static int gTray = 1;
static int __cdecl TPeople(int *slots, int) { slots[0] = 5; return 1; }
static const char *__cdecl TName(int slot) { return slot == 5 ? (const char *)(gV + ME_V_NAME) : 0; }
static void __cdecl TEffect(int code, int a, int slot) { printf("host|%d|%d|%d\n", code, a >= 24 && a < 30 ? 24 : a, slot); }
static int __cdecl TQuery(int what, int slot) {
    if (what == ME_Q_AGE) return slot == 5 ? *(int *)(gV + ME_V_BIO) : -1;
    if (what == ME_Q_TRAY_FREE) return gTray;
    return 0;
}
static const char *__cdecl TFamily() { return "Lorna"; }
static void __cdecl SValues(int slot, const wchar_t *how, const int was[5], const int now[5]) {
    printf("values|%d|%ls|%d>%d|%d>%d\n", slot, how, was[0], now[0], was[4], now[4]);
}
static void __cdecl SLook(int, int, int, int, int, int, int, const char *how) { printf("look|%s\n", how); }
static FARPROC TLook(const wchar_t *dll, const char *name) {
    if (wcscmp(dll, L"vf2history_b200.dll")) return 0;
    return !strcmp(name, "B200History_Values") ? (FARPROC)SValues
         : !strcmp(name, "B200History_AppearanceChanged") ? (FARPROC)SLook : 0;
}
static const char *__stdcall TString(int id) {
    static char list[4096];
    strcpy_s(list, id == CE_STRING_LIKES ? "Ameisen, Mengen, Ruhe" : id == CE_STRING_DISLIKES ? "x, y" : "");
    return list;
}
static void Put(const wchar_t *s) {
    char b[8192]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    for (int i = 0; i + 1 < n; ++i) putchar(b[i] == '\n' ? '^' : b[i]);
}
static int &At(unsigned at) { return *(int *)(gV + at); }
static void State() {
    printf("state|%d|%d|%d|", At(UP_VILLAGER_AGE), At(UP_VILLAGER_STATE + UP_STATE_LIVED),
           At(UP_VILLAGER_STATE + UP_STATE_PREGNANT));
    for (int i = 0; i < 6; ++i) printf("%d%s", At(UP_VILLAGER_LIKES + 4 * i), i < 5 ? "," : "\n");
}
static int gStatTarget;
static void __fastcall TSetHealth(void *state, void *, int health, int cause) {
    printf("sethealth|%d|%d|%d\n", (int)((unsigned char *)state - gV) == UP_VILLAGER_STATE, health, cause);
    *(int *)((unsigned char *)state + UP_STATE_HEALTH) = health;
}
// One effect as the popup shows it (before the click), then as the picked answer makes it.
static void Play(int code, int a, int b, int person) {
    CeEffect fx[1] = { { code, a, b, gStatTarget } };
    CeOutcome o = { 1, -1, 1, (wchar_t *)L"", fx, 0 };
    CeDrawn drawn;
    wchar_t *text = CeResultText(o, L"", person, true, drawn);
    printf("shown|"); Put(text ? text : L""); printf("\n");
    free(text);
    CeLogReset();
    gCeLogging = true;
    CeApplyAll(drawn.fx, drawn.count, person);
    gCeLogging = false;
    for (char *p = gCeLog; *p; ++p) if (*p == '\n') *p = ';';
    printf("log|%s\n", gCeLog);
    State();
}
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    static VF2CustomEventsHost host = { 2, 0, 0, TPeople, TName, TEffect, TQuery, TFamily, 0 };
    gHost = &host;
    gCeLook = TLook;
    gEvFound[EV_GROUP_STRING] = -1;
    gMeTreeTried = true;
    gV = (unsigned char *)calloc(1, ME_V_SLOT + 16);
    strcpy_s((char *)gV + ME_V_NAME, ME_NAME_LEN, "Ann");
    At(ME_V_SLOT) = 5;
    At(UP_VILLAGER_CAREER) = -1;
    At(UP_VILLAGER_STATE + UP_STATE_HUNGER) = 30;
    for (int i = 0; i < 6; ++i) At(UP_VILLAGER_LIKES + 4 * i) = -1;
    // argv: age, lived, pregnant, the six words "l,l,l,d,d,d" or -, code, a, b, person, flags
    if (!wcscmp(argv[1], L"target")) {
        printf("%d\n", CeAgeTarget(_wtoi(argv[2]), _wtoi(argv[3]) != 0, _wtoi(argv[4]), _wtoi(argv[5]) != 0));
        return 0;
    }
    // stats: code, a, person, target; how it is shown, what is made, and the state after the event
    if (!wcscmp(argv[1], L"stat")) {
        if (wcscmp(argv[6], L"no")) { gEvFound[EV_GROUP_HEALTH] = 1; gEvAt[EV_SET_HEALTH] = (unsigned)(size_t)&TSetHealth; }
        else gEvFound[EV_GROUP_HEALTH] = -1;
        At(UP_VILLAGER_STATE + UP_STATE_HEALTH) = 50;
        At(UP_VILLAGER_STATE + UP_STATE_HAPPINESS) = 50;
        At(UP_VILLAGER_STATE + UP_STATE_ENERGY) = 50;
        At(ME_V_BIO) = 600;
        gStatTarget = _wtoi(argv[5]);
        Play(_wtoi(argv[2]), _wtoi(argv[3]), 0, _wtoi(argv[4]));
        for (int k = 0; k < 2; ++k) {
            printf("stats|%d|%d|%d|%d\n", At(UP_VILLAGER_STATE + UP_STATE_HEALTH), At(UP_VILLAGER_STATE + UP_STATE_HAPPINESS),
                   At(UP_VILLAGER_STATE + UP_STATE_ENERGY), At(UP_VILLAGER_STATE + UP_STATE_HUNGER));
            if (!k) CeDeathsNow();
        }
        CeDeathsNow();
        return 0;
    }
    if (!wcscmp(argv[1], L"load")) {
        gTestWrittenFolder = argv[2];
        LoadCustomEvents();
        printf("events|%d\n", gCustomEventCount);
        for (int i = 0; i < gCustomEventCount; ++i) {
            WEvent w;
            WFromEvent(w, gCustomEvents[i]);
            const WEvent *list[1] = { &w };
            CeBytes b;
            CeWriteEvents(b, list, 1);
            printf("%d|%d|%d\n", gCustomEvents[i].risky ? 1 : 0, CeEventForGood(gCustomEvents[i]) ? 1 : 0,
                   CeEventFilters(gCustomEvents[i]) == CE_FILTER_F27 ? 1 : 0);
            fwrite(b.p, 1, b.n, stdout);
        }
        return 0;
    }
    At(UP_VILLAGER_AGE) = _wtoi(argv[1]);
    At(UP_VILLAGER_STATE + UP_STATE_LIVED) = _wtoi(argv[2]);
    At(UP_VILLAGER_STATE + UP_STATE_PREGNANT) = _wtoi(argv[3]);
    wchar_t *s = argv[4];
    for (int i = 0; i < 6 && wcscmp(argv[4], L"-"); ++i) { At(UP_VILLAGER_LIKES + 4 * i) = wcstol(s, &s, 10); if (*s) ++s; if (!*s) break; }
    if (argc > 9 && wcschr(argv[9], L't')) gTray = 0;
    if (argc > 9 && wcschr(argv[9], L's')) { gEvFound[EV_GROUP_STRING] = 1; gEvAt[EV_GET_STRING] = (unsigned)(size_t)&TString; }
    Play(_wtoi(argv[5]), _wtoi(argv[6]), _wtoi(argv[7]), _wtoi(argv[8]));
    return 0;
}
'''


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    from test_vf2_sex_change_effect import build
    return build(tmp_path_factory.mktemp("effects"), "effects",
                 HARNESS.replace("@SOURCE@", (SRC / "b200customevents.cpp").as_posix()), False)


def run(exe, *args) -> list[str]:
    done = subprocess.run([str(exe), *map(str, args)], capture_output=True, timeout=60)
    assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
    return done.stdout.decode("utf-8").splitlines()


def play(exe, code, a=0, b=0, *, age=600, lived=598, pregnant=0, words="-", person=5, flags="") -> list[str]:
    return run(exe, age, lived, pregnant, words, code, a, b, person, flags)


NONE = "-1,-1,-1,-1,-1,-1"


def test_a_like_is_given_and_the_same_dislike_goes(built):
    assert play(built, 23, RUNNING, words=f"3,-1,-1,-1,{RUNNING},7") == [
        "shown|{name} now likes running.", "log|Effect: {name} now likes running.;",
        f"state|600|598|0|3,{RUNNING},-1,-1,-1,7"]
    assert play(built, 24, SNAKES, words=f"{SNAKES},-1,-1,1,2,-1") == [
        "shown|{name} now dislikes snakes.", "log|Effect: {name} now dislikes snakes.;", f"state|600|598|0|-1,-1,-1,1,2,{SNAKES}"]


@pytest.mark.parametrize("words", ("1,2,3,-1,-1,-1", f"1,2,3,{RUNNING},-1,-1", f"{RUNNING},-1,-1,-1,-1,-1", "1,2,500,-1,-1,-1"),
                         ids=["full", "full and disliked", "has it", "not the game's list"])
def test_a_like_with_no_place_changes_nothing(built, words):
    assert play(built, 23, RUNNING, words=words) == [
        "shown|(no effect)", "log|Effect: (no effect);", f"state|600|598|0|{words}"]


def test_the_words_are_shown_as_the_game_shows_them_and_logged_in_english(built):
    assert play(built, 23, 1, words=NONE, flags="s")[:2] == [
        "shown|{name} now likes Mengen.", "log|Effect: {name} now likes crowds.;"]


def test_an_age_moves_what_was_lived_through_and_a_pregnancy(built):
    assert play(built, 25, 5, pregnant=590) == [
        "shown|{name} is now 35 years old.", "values|5|Custom Event|30>35|70>70",
        "log|Effect: {name} is now 35 years old.;", f"state|700|698|690|{NONE}"]
    assert play(built, 25, -35, pregnant=590)[-1] == f"state|360|358|350|{NONE}"          # a grown-up: never under 18
    assert play(built, 25, 40, 1)[-1] == f"state|800|798|0|{NONE}"                        # set, not pregnant: stays 0


def test_an_age_that_would_not_change_says_so(built):
    said = "{name}'s age could not be changed."
    for age, a, b in ((360, -5, 0), (600, 30, 1), (1500, 5, 0)):
        assert play(built, 25, a, b, age=age, lived=age) == [f"shown|{said}", f"log|Effect: {said};",
                                                              f"state|{age}|{age}|0|{NONE}"]


@pytest.mark.parametrize("age, grown, years, is_set, want", (
    (600, 1, 5, 0, 700), (600, 1, -35, 0, 360), (240, 0, -35, 0, 100), (240, 0, 10, 0, 440), (60, 0, -1, 0, 60),
    (60, 0, 1, 0, 80), (1400, 1, 35, 0, 1500), (1600, 1, 5, 0, 1600), (1600, 1, 75, 1, 1500), (600, 1, 5, 1, 360),
    (240, 0, 5, 1, 100)))
def test_the_age_rules(built, age, grown, years, is_set, want):
    assert run(built, "target", age, grown, years, is_set) == [str(want)]


def test_the_houses_own_and_a_hairstyle(built):
    assert play(built, 31)[:2] == ["shown|A collectible appears in the yard.", "host|15|0|-1"]
    assert play(built, 32)[:2] == ["shown|An item is put in the tray.", "host|16|24|-1"]
    assert play(built, 32, flags="t")[:2] == ["shown|(no effect)", "log|Effect: (no effect);"]        # no free place
    assert play(built, 28)[:2] == ["shown|{name}'s hairstyle changes.", "look|Custom Event"]


def test_nobody_there_nothing_changes(built):
    assert play(built, 23, RUNNING, person=6)[0] == "shown|(no effect)"
    assert play(built, 25, 5, person=6) == ["shown|{name}'s age could not be changed.",
                                            "log|Effect: {name}'s age could not be changed.;", f"state|600|598|0|{NONE}"]


def test_the_file_is_read_checked_and_written_back_the_same(built):
    def load(data: bytes) -> list[str]:
        (built.parent / ce.COMPILED_NAME).write_bytes(data)
        return run(built, "load", built.parent / "none")
    for line, (kind, a, b) in EFFECTS.items():
        data = ce.compile_events([one(with_effect(line))])[0]
        out = load(data)
        assert out[0] == "events|1" and out[1] == f"0|{int(kind == 'age')}|{int(kind == 'hairstyle')}", line
        assert out[2:] == data.decode().splitlines(), line
        x = f"X\t{ce.EFFECT_CODES[kind]}\t{a}\t{b}\t0"
        assert load(data.replace(b"VF2CE\t3", b"VF2CE\t2"))[0] == "events|0"
        for wrong in (x[:-1] + "1", f"X\t{ce.EFFECT_CODES[kind]}\t{a + 200}\t{b}\t0", f"X\t{ce.EFFECT_CODES[kind]}\t{a}\t2\t0"):
            assert load(data.replace(x.encode(), wrong.encode()))[0] == "events|0", wrong
    for code in (26, 27, 29, 30, 37):
        assert load(data.replace(b"X\t32\t", b"X\t%d\t" % code))[0] == "events|0", code


@pytest.mark.parametrize("target, who", ((0, "{name}'s"), (1, "Everyone's")))
@pytest.mark.parametrize("n", (0, 7, 100))
def test_a_stat_is_set(built, target, who, n):
    for code, word, stats in ((33, "happiness", (50, n, 50, 30)), (35, "energy", (50, 50, n, 30)),
                              (36, "Fed", (50, 50, 50, 100 - n))) + (((34, "health", (n, 50, 50, 30)),) if n else ()):
        out = run(built, "stat", code, n, 5, target, "yes")
        assert out[:2] == [f"shown|{who} {word} is now {n}.", f"log|Effect: {who} {word} is now {n}.;"]
        assert out[3:] == ["stats|" + "|".join(map(str, stats))] * 2, word


@pytest.mark.parametrize("target, words", ((0, "{name} dies."), (1, "Everyone dies.")))
def test_a_health_of_0_is_a_death_once_the_event_is_over(built, target, words):
    out = run(built, "stat", 34, 0, 5, target, "yes")
    assert out[:2] == [f"shown|{words}", f"log|Effect: {words};"]
    assert out[3:] == ["stats|50|50|50|30", "sethealth|1|0|-1", "stats|0|50|50|30"]              # once, by the game's own


def test_with_no_set_health_nobody_dies_and_the_line_says_so(built):
    out = run(built, "stat", 34, 0, 5, 0, "no")
    assert out[0] == "shown|The health could not be set to 0." and out[3:] == ["stats|50|50|50|30"] * 2


def test_happiness_and_energy_can_be_lowered_to_0(built):
    """The executable's setters stop at 1 (the stand-in changes nothing here): all of it taken is 0."""
    assert run(built, "stat", 4, -50, 5, 0, "yes")[-1] == "stats|50|0|50|30"
    assert run(built, "stat", 6, -100, 5, 1, "yes")[-1] == "stats|50|50|0|30"
    assert run(built, "stat", 6, -49, 5, 0, "yes")[-1] == "stats|50|50|50|30"
    assert run(built, "stat", 5, -100, 5, 0, "yes")[-1] == "stats|50|50|50|30"                    # health stops at 1


def test_the_pages_after_a_death_still_know_them():
    play_for = (SRC / "b200customevents.cpp").read_text(encoding="utf-8").split(
        "static bool PlayCustomEventFor(int index, int person, bool email) {", 1)[1].split("\n}\n", 1)[0]
    assert play_for.index("PlayCustomPages(") < play_for.index("CeLogEvent(") < play_for.index("CeDeathsNow();")
