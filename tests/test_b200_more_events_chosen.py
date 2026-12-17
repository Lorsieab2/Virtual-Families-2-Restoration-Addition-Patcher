"""More Events' new name, {chosen} ((Chosen) in the draft): plan step 8, the owner's answer to Q2 ("Show a name, like
VV", relayed by the VV lead on 2026-12-14). A name event shows a first name drawn for it instead of "a new name", as
the Virtual Villagers patcher's new-name role does (VVFP-ref origin/main docs/event-collection/cie-v6-binary.md 28;
native/vvfp_story_upgrades/story_graph.inc cg_new_name, cg_stranger_name, cg_name_taken). Nobody is ever renamed:
the name is text only, never written to the save, the Names file or any other file.

- The name comes from the game's own first-name lists, the two its new-person routine names from (the stock
  executable's 0x5191B0 and 0x5195D0), built into the Custom Events DLL (the patched executable is relinked, and the
  DLL holds no game address); of the sex the event's Chosen: line says (the person's, the other, the spouse's, either).
- It is one no family member has as a first name (ignoring case), else any of the list (VV's two passes).
- It is drawn once, when the event starts (MePlay), so every line of the event shows the same name.

The table and source checks run everywhere; the draws build the DLL's source into a harness with a stand-in host
(VF2_VCVARS32), as tests/test_b200_more_events.py does."""
from __future__ import annotations

import dataclasses
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_custom_events as ce  # noqa: E402
import vf2_more_events as me  # noqa: E402
import vf2_translation_format as tf  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
INC = (ROOT / me.NATIVE_INC).read_text(encoding="utf-8")

# The name events (the plan's P41, P46, P47, P48, P49, P54, P60, P62 and P63, by their real Ids) and the sex of the
# list each one's new name comes from (VV anrel09, anrel17 and anrel31 "same"; anrel16 and anrel15 "other"; anrel19
# the partner who chooses it; a coworker or a teacher the game does not know, either). The plan's P49 (here P48,
# Coming Out After All These Years) has nobody choosing a name.
CHOSEN_EVENTS = {
    "P41": "same sex",           # The Name That Fits
    "P46": "same sex",           # A New Name at Last
    "P47": "either sex",         # A New Name at Work: the coworker's
    "P49": "either sex",         # Why Does Someone Have a New Name?: the teacher's
    "P50": "the spouse's sex",   # The Couple and the New Name: the spouse's
    "P60": "other sex",          # A New Beginning at Seventeen
    "P62": "other sex",          # The Person They Have Always Been
    "P64": "same sex",           # New to the Family, New Name
}

EVENT = """Event: Test
Id: P99
Games: VF1, VF2
Kind: Popup
Who: adult
{lines}Text: {text}
Choice: Go
Outcome: 1
Result: Fine. (no effect)
"""


def _parse(text: str, lines: str = "") -> ce.CustomEvent:
    return me.checked(ce.parse(EVENT.format(lines=lines, text=text), "More Events", more=me.MoreSyntax))[0]


def _body(signature: str) -> str:
    start = DLL.index(signature)
    return DLL[start:DLL.index("\n}\n", start)]


# ===================================================================== always
def test_the_chosen_placeholder_and_its_line():
    assert me.PLACEHOLDERS["(Chosen)"] == "{chosen}"
    assert me.CHOSEN == {"same sex": 1, "other sex": 2, "the spouse's sex": 3, "either sex": 4}
    for value, code in me.CHOSEN.items():
        spouse = "Needs: a spouse at home\n" if code == 3 else ""
        ev = _parse("(Name) goes by (Chosen) now.", f"Chosen: {value}\n{spouse}")
        assert ev.ok and ev.more.chosen == value, ev.problems
    bad = _parse("(Name) goes by (Chosen) now.", "Chosen: robots\n")
    assert any("Chosen: write same sex, other sex, the spouse's sex or either sex" in p for p in bad.problems)
    own = ce.parse("Event: A\nText: x\nChosen: same sex\n", "t.txt")
    assert own[0].more is None and any("unknown line Chosen:" in p for p in own[0].problems)


def test_an_event_that_shows_a_new_name_says_whose_sex_it_is():
    bare = _parse("(Name) goes by (Chosen) now.")
    assert not bare.ok and any("(Chosen) needs a Chosen: line" in p for p in bare.problems), bare.problems
    unused = _parse("(Name) goes by a new name now.", "Chosen: same sex\n")
    assert not unused.ok and any("Chosen: but no (Chosen)" in p for p in unused.problems), unused.problems
    lonely = _parse("(Name) goes by (Chosen) now.", "Chosen: the spouse's sex\n")
    assert not lonely.ok and any("Chosen: the spouse's sex needs Needs: a spouse at home" in p
                                 for p in lonely.problems), lonely.problems
    for need in me.SPOUSE_NEEDS:
        assert _parse("(Spouse) goes by (Chosen) now.", f"Chosen: the spouse's sex\nNeeds: {need}\n").ok
    with pytest.raises(AssertionError):
        me.check_chosen(bare)


def test_a_title_and_a_mixer_line_never_hold_the_new_name(monkeypatch):
    for title in ("(Chosen)'s Day", "Hello, {chosen}"):
        text = EVENT.format(lines="Chosen: same sex\n", text="(Name) is (Chosen).").replace("Event: Test",
                                                                                          f"Event: {title}")
        ev = me.checked(ce.parse(text, "More Events", more=me.MoreSyntax))[0]
        assert not ev.ok and any(p.startswith("Event: the title is shown as written") for p in ev.problems), title
    assert me.mixer_problems() == []
    monkeypatch.setattr(me, "TRIP_TITLES", me.TRIP_TITLES + (me.Line("(Chosen) Gets Away"),))
    assert me.mixer_problems() == ["(Chosen) Gets Away"]
    with pytest.raises(AssertionError):
        me.mixer_table("VF2")
    monkeypatch.undo()
    place = me.TRIP_PLACES[0]
    monkeypatch.setattr(me, "TRIP_PLACES", (dataclasses.replace(place, souvenir="mug for {chosen}"),)
                        + me.TRIP_PLACES[1:])
    assert me.mixer_problems() == ["mug for {chosen}"]


def test_unknown_names_are_still_refused():
    for word in ("{chosenname}", "{newname}", "{Chosen}", "{CHOSEN}"):
        ev = _parse(f"(Name) goes by {word} now.")
        assert not ev.ok and any(f"{word} is not a name the game fills" in p for p in ev.problems), (word, ev.problems)
    assert not any(me.token_problem(ev) for ev in me.all_events())
    tokens = set(re.findall(r"\{[A-Za-z]+\}", INC))
    assert "{chosen}" in tokens and "(Chosen)" not in INC
    assert tokens <= set(me.PLACEHOLDERS.values()) | {"{DESTINATION}", "{SOUVENIR}"}
    fill = _body("static wchar_t *MeFill(const wchar_t *text, int person) {")
    assert 'L"{chosen}"' in fill and 'gMeChosen[0] ? gMeChosen : TRW(L"someone")' in fill


def test_a_mis_cased_placeholder_is_refused():
    """FP review finding 4: "(chosen)" or "(CHOSEN)" passed the checks and showed as written. A "(...)" that is a
    placeholder but for its letters' case is refused; the real ones, both cases of the pronouns among them, pass."""
    for word, right in (("(chosen)", "(Chosen)"), ("(CHOSEN)", "(Chosen)"), ("(name)", "(Name)"),
                        ("(SPOUSE)", "(Spouse)"), ("(HE/SHE)", "(he/she)"), ("(His/her)", "(his/her)")):
        ev = _parse(f"(Name) goes by {word} now.")
        assert not ev.ok and any(f"{word} is written in the wrong case" in p and right in p
                                 for p in ev.problems), (word, ev.problems)
    for word in ("(he/she)", "(He/She)", "(his/her)", "(His/Her)", "(Family)"):
        assert _parse(f"(Name) says {word} now.").ok, word
    assert _parse("(Name) waves (a little) at the neighbors.").ok          # words in brackets are no placeholder
    assert not any(me.token_problem(ev) for ev in me.all_events())


def test_a_translation_keeps_the_new_name():
    english = "{name} goes by {chosen} now."
    assert tf.check_translation(english, "{name} s'appelle {chosen} maintenant.", "fr")[0] == []
    assert "missing {chosen}" in tf.check_translation(english, "{name} change de nom.", "fr")[0]
    assert "{chosen} is not in the English" in tf.check_translation("{name} goes by a new name.",
                                                                    "{name} s'appelle {chosen}.", "fr")[0]


def test_the_name_events_show_the_new_name():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {i: ev.more.chosen for i, ev in by_id.items() if ev.more.chosen} == CHOSEN_EVENTS
    for i, ev in by_id.items():
        assert me.uses_chosen(ev) == (i in CHOSEN_EVENTS), i
    for i in CHOSEN_EVENTS:
        ev = by_id[i]
        page = ev.pages[0]
        assert "(Chosen)" in page.text or any("(Chosen)" in o.result for c in page.choices for o in c.outcomes), i
        assert "(Chosen)" not in ev.title and not any("(Chosen)" in c.label for c in page.choices), i
        assert ev.more.pack == "names", i
    kinds = {x.kind for i in CHOSEN_EVENTS for c in by_id[i].pages[0].choices for o in c.outcomes for x in o.effects}
    assert kinds <= {"happiness", "presentation"}, kinds          # nobody is renamed
    rows = re.findall(r"^    \{ [^\n]*, ([0-4]), gMeP\d+, [01], 0x[0-9A-F]+u \},\s+// ([EP]\d\d)$", INC, re.M)
    assert {i: int(c) for c, i in rows if int(c)} == {i: me.CHOSEN[s] for i, s in CHOSEN_EVENTS.items()}
    assert len(rows) == len(me.events_for("VF2"))


def test_the_spouse_rule_keeps_the_spouse_need():
    uses = _body("static bool MeUsesSpouse(const MeInfo &m) {")
    assert "if (m.chosen == ME_CHOSEN_SPOUSE) return true;" in uses
    assert uses.index("m.chosen == ME_CHOSEN_SPOUSE") < uses.index("const CePage &p = m.page[0];")


def test_the_draw_is_vvs_and_never_writes_a_name():
    draw = _body("static void MeDrawChosen(const MeInfo &m, int person) {")
    assert "MeChosenFrom(kMeNames[female ? 1 : 0]);" in draw and "CeRandom(2)" in draw
    for rule in ("ME_CHOSEN_OTHER", "ME_CHOSEN_SPOUSE", "ME_CHOSEN_EITHER", "MeSpouse(person)"):   # same: the person's
        assert rule in draw, rule
    pick = _body("static void MeChosenFrom(const char *list) {")
    assert "for (int pass = 0; pass < 2; ++pass)" in pick and "MeNameTaken(" in pick and "CeRandom(" in pick
    taken = _body("static bool MeNameTaken(const char *name, int n) {")
    assert "gHost->people(" in taken and "gHost->name(" in taken
    play = _body("static int MePlay(int index, int person) {")
    assert play.count("MeDrawChosen(") == 1
    assert play.index("MeDrawChosen(m, person);") < play.index("CeResultText(") < play.index("CeAsk(")
    assert play.count("gMeChosen[0] = 0;") == 2                      # both ways out
    for fn in ("static wchar_t *MeFill(const wchar_t *text, int person) {", "static wchar_t *CeResultText("):
        assert "MeDrawChosen(" not in _body(fn), fn
    assert DLL.count("MeDrawChosen(") == 2                           # its definition and MePlay's one call
    for body in (draw, pick, taken):
        for writer in ("WriteFile", "WritePrivateProfile", "fopen", "->effect(", "strcpy", "B200History"):
            assert writer not in body, writer
    assert "static wchar_t gMeChosen[ME_CHOSEN_ROOM + 1 + CE_WHOLE_NAME];" in DLL


def test_an_unknown_sex_is_male_as_vvs():
    """FP review finding 2: VV's cg_new_name starts female_of at 0 (story_graph.inc 3539-3547), so with nobody cast
    "same" draws a man's name and "other" a woman's; only "either" tosses a coin. The DLL tossed a coin for any sex it
    could not know (nobody cast, no spouse at home, or ME_Q_GENDER neither 0 nor 1)."""
    draw = _body("static void MeDrawChosen(const MeInfo &m, int person) {")
    assert "if (sex < 0) sex = 0;" in draw                              # unknown: male, as VV's female_of = 0
    assert draw.count("CeRandom(2)") == 1
    assert "m.chosen == ME_CHOSEN_EITHER ? (int)CeRandom(2)" in draw    # only either sex is a coin
    assert "m.chosen == ME_CHOSEN_OTHER ? 1 - sex : sex" in draw
    assert "if (female < 0) female = (int)CeRandom(2);" not in draw


def test_with_last_names_the_new_name_gets_a_last_name_as_vvs():
    """FP review finding 1, the main PC's decision (b): match VV. With Last Names on, VV's cg_new_name (story_graph.inc
    3550-3590) gives the new name a last name by its role's mode: anrel09, anrel10 and anrel19 use "same", the
    villager's own. Here: a new name of the person's own (same sex, other sex) gets the person's last name, the
    spouse's (the spouse's sex) the spouse's, and a coworker's or a teacher's (either sex), whom the family does not
    know, any of Last Names' own list (VV's "random"). With Last Names off, the first name only."""
    draw = _body("static void MeDrawChosen(const MeInfo &m, int person) {")
    assert "if (!gMeChosen[0] || !MeLastNamesOn()) return;" in draw
    assert "MeOwnLastName(m.chosen == ME_CHOSEN_SPOUSE ? MeSpouse(person) : person, last, CE_WHOLE_NAME);" in draw
    assert "kPool[CeRandom(kPoolCount)]" in draw
    assert draw.index("MeChosenFrom(") < draw.index("MeLastNamesOn()")
    own = _body("static void MeOwnLastName(int slot, wchar_t *last, int cap) {")
    assert "MeSplitLastName(slot, name, last, cap)" in own and "PersonName(slot, name, CE_WHOLE_NAME);" in own
    assert '#include "../b200lastnames/b200lastnames_pool.h"' in DLL
    pool = (ROOT / "runtime" / "native" / "b200lastnames" / "b200lastnames_pool.h").read_text(encoding="utf-8")
    assert "static const char *const kPool[]" in pool and "static const unsigned kPoolCount" in pool


def test_the_new_name_room_fits_a_short_forms_kept_start():
    """FP review finding 3: MeNameTaken compares a list name with the first word of the name the save holds, which for
    a long name is its short form: the longest start that fits the 18-byte field with "..." up to "999..." (6 bytes;
    vf2_names.short_form, b200names.inc ShortFor), so at least MEMBER_ROOM - 6 bytes of the whole name. A list name
    and the space after it always fit in those, so a family member's first word is never cut by the "..."."""
    import vf2_names as names

    def fits(room: int) -> bool:
        return room + 1 <= names.MEMBER_ROOM - 6
    assert names.MEMBER_ROOM == 18 and fits(me.chosen_room())
    assert not fits(12)                                                # a 12-letter name would be cut: refused
    head = names.short_form("Capadocia Wolfeschlegel", names.MEMBER_ROOM, {})
    assert head.startswith("Capadocia ") and head.endswith("...")


def test_the_lists_are_the_games_own():
    male, female = me.FIRST_NAMES
    assert len(male) == len(female) == 158 and male[0] == "Ajax" and female[0] == "Ada"
    assert all(re.fullmatch(r"[A-Za-z]+", n) for n in male + female)
    assert me.chosen_room() == max(len(n) for n in male + female) == 9      # Capadocia
    assert f'"{",".join(male)},"' in INC and f'"{",".join(female)},"' in INC
    assert "enum { ME_CHOSEN_ROOM = 9 };" in INC
    exe = os.environ.get("VF2_VANILLA_EXE")
    if not exe or not Path(exe).is_file():
        pytest.skip("set VF2_VANILLA_EXE to compare with the game's own lists")
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(exe, fast_load=True)
    for va, names in zip(me.FIRST_NAMES_STOCK_VA, me.FIRST_NAMES):
        data = pe.get_data(va - pe.OPTIONAL_HEADER.ImageBase, 2048).split(b"\0", 1)[0].decode("ascii")
        assert data == ",".join(names) + ",", hex(va)


def test_the_worst_case_fits_the_popup():
    """Every line with the new name in it, each name at its longest (a whole name of the Names file's 1,200 bytes for
    (Name) and (Spouse), the longest list name for (Chosen)), fits the room the test popup's stand-in gives a result
    (8 KB), and MeFill allocates each text's exact filled length (it counts each word's)."""
    whole = "W" * 1200
    worst = {"{name}": whole, "{spouse}": whole, "{family}": whole,
             "{chosen}": "W" * me.chosen_room() + " " + whole,          # with Last Names: a whole last name
             "{he}": "she", "{He}": "She", "{his}": "her", "{His}": "Her", "{him}": "her", "{Him}": "Her",
             "{himself}": "herself"}

    def filled(text: str) -> int:
        text = me.with_placeholders(text)
        for token, word in worst.items():
            text = text.replace(token, word)
        return len(text.replace("\n", "\r\n").encode("utf-8"))
    for ev in me.events_for("VF2"):
        if not me.uses_chosen(ev):
            continue
        page = ev.pages[0]
        lines = [page.text] + [c.label for c in page.choices] + [o.result for c in page.choices for o in c.outcomes]
        for line in lines:
            assert filled(line) < (1 << 13), (ev.more.id, line)
    assert "cap += wcslen(words[k]);" in _body("static wchar_t *MeFill(const wchar_t *text, int person) {")


def test_game_mechanics_says_whose_sex_the_new_name_has():
    by_id = {ev.more.id: ev for ev in me.events_for("VF2")}
    words = {"same sex": "a new name of the person's sex", "other sex": "a new name of the other sex",
             "the spouse's sex": "a new name of the spouse's sex", "either sex": "a new name of either sex"}
    for i, sex in CHOSEN_EVENTS.items():
        assert f"shows {words[sex]} (from the game's own first names; nobody is renamed)" in me.describe(by_id[i]), i
    assert "new name" not in me.describe(by_id["P40"])


def test_src_and_work_hold_the_same_more_events():
    assert (ROOT / "src" / "vf2_more_events.py").read_bytes() == (ROOT / "work" / "vf2_more_events.py").read_bytes()


# ===================================================================== the harness
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    static char b[1 << 16]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
// the stand-in family: slot 3 Ann (a woman) and slot 5 Max (a man), married; slot 9 "LUNA Lee", a girl of 8;
// slot 11 zoe, a girl of 17
static int gSlots[4] = { 3, 5, 9, 11 }, gAges[4] = { 30 * 20, 30 * 20, 8 * 20, 17 * 20 }, gGender[4] = { 1, 0, 1, 1 };
static int gSpouse[4] = { 5, 3, -1, -1 }, gCount = 4;
static const char *gNames[4] = { "Ann Smith", "Max Smith", "LUNA Lee", "zoe" };
static int Index(int slot) { for (int i = 0; i < gCount; ++i) if (gSlots[i] == slot) return i; return -1; }
static const char *__cdecl TestName(int slot) { return Index(slot) >= 0 ? gNames[Index(slot)] : 0; }
static int __cdecl TestPeople(int *slots, int) { for (int i = 0; i < gCount; ++i) slots[i] = gSlots[i]; return gCount; }
static void __cdecl TestEffect(int, int, int) {}
static int __cdecl TestQuery(int what, int slot) {
    int i = Index(slot);
    switch (what) {
    case ME_Q_AGE: return i >= 0 ? gAges[i] : -1;
    case ME_Q_GENDER: return i >= 0 ? gGender[i] : -1;
    case ME_Q_SPOUSE: return i >= 0 ? gSpouse[i] : -1;
    case ME_Q_MONEY: return 100000;
    case ME_Q_CAREER: return 1;
    case ME_Q_MARRIED: return i >= 0 && gSpouse[i] >= 0;
    }
    return 0;
}
static const char *__cdecl TestFamily() { return "Smith"; }
static char gLastText[1 << 16], gLastResults[4][1 << 13], gLastLabels[4][1 << 10];
static int gLastChoices, gPopups;
static int __cdecl TestGamePopup(const VF2CustomEventsPopup *p) {
    ++gPopups;
    strncpy_s(gLastText, p->text ? p->text : "", _TRUNCATE);
    gLastChoices = p->choices;
    for (int k = 0; k < 4; ++k) {
        strncpy_s(gLastResults[k], k < p->choices && p->results[k] ? p->results[k] : "", _TRUNCATE);
        strncpy_s(gLastLabels[k], k < p->choices && p->labels[k] ? p->labels[k] : "", _TRUNCATE);
    }
    return 0;
}
static void Line(const char *s) {   // one line: a line break written as \n, a CR left out
    for (; *s; ++s) { if (*s == '\r') continue; if (*s == '\n') fputs("\\n", stdout); else fputc(*s, stdout); }
    fputc('\n', stdout);
}
static int Find(const wchar_t *title) { for (int i = 0; i < ME_COUNT; ++i) if (!wcscmp(gMoreEvents[i].title, title)) return i; return -1; }
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    static VF2CustomEventsHost host = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestGamePopup };
    gHost = &host;
    gMoreOn = true;
    gMePacksOn = true;
    gMeFact = TestQuery;
    gCeSeed = 12345;
    const wchar_t *what = argc > 1 ? argv[1] : L"";
    if (!wcscmp(what, L"draw")) {                 // D|chosen|person|name, 40 draws each
        static MeInfo m;
        int persons[] = { 3, 5, 9, -1 };
        for (int c = 1; c <= 4; ++c)
            for (int p : persons)
                for (int r = 0; r < 40; ++r) {
                    m.chosen = c;
                    MeDrawChosen(m, p);
                    printf("D|%d|%d|", c, p); Put(gMeChosen); printf("\n");
                }
        return 0;
    }
    if (!wcscmp(what, L"last")) {                 // N|chosen|person|name: with the Last Names stand-in (argv[2])
        if (argc < 3 || !LoadLibraryW(argv[2])) return 3;
        static MeInfo m;
        int persons[] = { 3, 9, 11, -1 };
        for (int c = 1; c <= 4; ++c)
            for (int p : persons)
                for (int r = 0; r < 20; ++r) {
                    m.chosen = c;
                    MeDrawChosen(m, p);
                    printf("N|%d|%d|", c, p); Put(gMeChosen); printf("\n");
                }
        return 0;
    }
    if (!wcscmp(what, L"from")) {                 // L|name: one list (argv[2], ASCII), 30 draws; F|a line filled
        static char list[256];
        WideCharToMultiByte(CP_ACP, 0, argv[2], -1, list, sizeof list, 0, 0);
        if (argc > 3) gCount = _wtoi(argv[3]);    // fewer at home
        for (int r = 0; r < 30; ++r) { MeChosenFrom(list); printf("L|"); Put(gMeChosen); printf("\n"); }
        wchar_t *f = MeFill(L"{name} goes by {chosen}, says {chosen}.", 3);
        printf("F|"); Put(f ? f : L"(none)"); printf("\n");
        free(f);
        return 0;
    }
    if (!wcscmp(what, L"event")) {                // the event's popup three times: text, labels, results; the name after
        int k = Find(argv[2]), person = _wtoi(argv[3]);
        if (k < 0) return 2;
        for (int r = 0; r < 3; ++r) {
            gPopups = 0;
            int pick = MePlay(k, person);
            printf("P|%d|%d\n", pick, gPopups);
            printf("T|"); Line(gLastText);
            for (int c = 0; c < gLastChoices; ++c) { printf("A|"); Line(gLastLabels[c]); printf("R|"); Line(gLastResults[c]); }
            printf("E|"); Put(gMeChosen); printf("\n");
        }
        return 0;
    }
    return 1;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("chosen")
    src = tmp / "harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", DLL_SOURCE.as_posix()), encoding="utf-8")
    exe = tmp / "harness.exe"
    bat = tmp / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


# Last Names "installed" (its status block's `installed`, word 4: b200customevents.cpp MeLastNamesOn)
LAST_NAMES_STAND_IN = r'''
extern "C" __declspec(dllexport) volatile unsigned B200LastNames_Status[9] = { 0, 1u, 0, 0, 1u, 0, 0, 0, 0 };
int __stdcall DllMain(void *, unsigned long, void *) { return 1; }
'''


@pytest.fixture(scope="module")
def last_names(harness):
    tmp = harness.parent / "stand-in"
    tmp.mkdir(exist_ok=True)
    src = tmp / "vf2lastnames_b200.cpp"
    src.write_text(LAST_NAMES_STAND_IN, encoding="utf-8")
    dll = tmp / "vf2lastnames_b200.dll"
    bat = tmp / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /LD /MT "{src}" /Fo"{tmp}\\\\" /Fe"{dll}" || exit /b 1\r\n',
                   encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0 and dll.is_file(), build.stdout + build.stderr
    return dll


def run(harness, *args: str) -> list[list[str]]:
    out = subprocess.run([str(harness), *args], capture_output=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return [line.split("|") for line in out.stdout.decode("utf-8").splitlines()]


FAMILY = {"ann", "max", "luna", "zoe"}


def test_the_sex_rule(harness):
    male, female = set(me.FIRST_NAMES[0]), set(me.FIRST_NAMES[1])
    draws: dict[tuple[int, int], set[str]] = {}
    for _d, c, p, name in run(harness, "draw"):
        draws.setdefault((int(c), int(p)), set()).add(name)
    assert draws[(1, 3)] <= female and draws[(1, 5)] <= male and draws[(1, 9)] <= female     # the person's own
    assert draws[(2, 3)] <= male and draws[(2, 5)] <= female and draws[(2, 9)] <= male       # the other one
    assert draws[(3, 3)] <= male and draws[(3, 5)] <= female                                 # the spouse's
    # a sex it cannot know is male, as VV's (female_of 0): nobody cast, or no spouse at home
    assert draws[(1, -1)] <= male and draws[(2, -1)] <= female and draws[(3, -1)] <= male
    assert draws[(3, 9)] <= male
    either = draws[(4, 3)] | draws[(4, 5)] | draws[(4, 9)] | draws[(4, -1)]
    assert either & (male - female) and either & (female - male)                              # either: both lists
    for names in draws.values():
        assert not {n.lower() for n in names} & FAMILY, names


def test_with_last_names_the_new_name_has_a_last_name(harness, last_names):
    """With Last Names on (its stand-in installed): a new name of the person's own gets the person's last name ("Ann
    Smith" draws "<name> Smith", "LUNA Lee" "<name> Lee"), the spouse's the spouse's ("Max Smith"), a coworker's or a
    teacher's one of Last Names' list; a person with no last name ("zoe") gets the first name only, and so does
    nobody cast. The first name is still the list's of the sex the line says."""
    male, female = set(me.FIRST_NAMES[0]), set(me.FIRST_NAMES[1])
    pool = set(re.findall(r'"([A-Za-z]+)"', (ROOT / "runtime" / "native" / "b200lastnames" /
                                              "b200lastnames_pool.h").read_text(encoding="utf-8")))
    draws: dict[tuple[int, int], list[list[str]]] = {}
    for _n, c, p, name in run(harness, "last", str(last_names)):
        draws.setdefault((int(c), int(p)), []).append(name.split(" "))
    assert all(len(n) == 2 and n[0] in female and n[1] == "Smith" for n in draws[(1, 3)])       # Ann's own
    assert all(len(n) == 2 and n[0] in male and n[1] == "Lee" for n in draws[(2, 9)])           # LUNA Lee's own
    assert all(len(n) == 2 and n[0] in male and n[1] == "Smith" for n in draws[(3, 3)])         # Max Smith's
    assert all(len(n) == 1 and n[0] in female for n in draws[(1, 11)])                          # zoe: none
    assert all(len(n) == 1 and n[0] in male for n in draws[(1, -1)])                            # nobody cast
    either = draws[(4, 3)] + draws[(4, 9)] + draws[(4, 11)] + draws[(4, -1)]
    assert all(len(n) == 2 and n[0] in male | female and n[1] in pool for n in either)
    assert len({n[1] for n in either}) > 1                                                      # drawn, not fixed


def test_the_name_differs_from_every_family_members(harness):
    assert {r[1] for r in run(harness, "from", "Ann,Luna,Zoe,Max,Nell,") if r[0] == "L"} == {"Nell"}
    assert {r[1] for r in run(harness, "from", "Ann,Luna,Zoe,Max,") if r[0] == "L"} <= {"Ann", "Luna", "Zoe", "Max"}
    assert {r[1] for r in run(harness, "from", "Ann,Luna,Zoe,Max,", "3") if r[0] == "L"} == {"Zoe"}   # zoe gone


def test_the_worst_case_name_comes_out_whole(harness):
    longest = max(me.FIRST_NAMES[0] + me.FIRST_NAMES[1], key=len)
    rows = run(harness, "from", longest + ",")
    assert {r[1] for r in rows if r[0] == "L"} == {longest}
    assert ["F", f"Ann Smith goes by {longest}, says {longest}."] in rows


def _pattern(english: str) -> re.Pattern:
    pattern = re.escape(english)
    for token in set(me.PLACEHOLDERS.values()) - {"{chosen}"}:
        pattern = pattern.replace(re.escape(token), ".+?")
    return re.compile(pattern.replace(re.escape("{chosen}"), "([A-Za-z]+)"), re.S)


def test_the_same_name_is_on_every_line_of_the_event(harness):
    """Each name event, played three times in the game's popup (MePlay): wherever its English has {chosen}, the same
    name shows, one of the list its Chosen: line says and no family member's; it is forgotten when the event ends."""
    male, female = me.FIRST_NAMES
    by_id = {ev.more.id: ev for ev in me.events_for("VF2")}
    persons = {"P41": 3, "P46": 3, "P47": 5, "P49": 9, "P50": 3, "P60": 11, "P62": 5, "P64": 5}
    assert set(persons) == set(CHOSEN_EVENTS)
    women = (3, 9, 11)
    for i, person in persons.items():
        ev = by_id[i]
        page = ev.pages[0]
        english = [me.with_placeholders(t) for t in [page.text] + [o.result for c in page.choices for o in c.outcomes]]
        english = [t for t in english if "{chosen}" in t]
        rows = run(harness, "event", ev.title, str(person))
        starts = [k for k, r in enumerate(rows) if r[0] == "P"]
        assert len(starts) == 3, (i, rows[:3])
        seen = 0
        for a, b in zip(starts, starts[1:] + [len(rows)]):
            play = rows[a:b]
            assert int(play[0][2]) >= 1, (i, play[0])                     # shown in the game's popup
            assert play[-1] == ["E", ""], (i, play[-1])                   # forgotten once the event ends
            shown = "\n".join("|".join(r[1:]).replace("\\n", "\n") for r in play[1:-1])
            assert "{" not in shown, (i, shown)
            names = set()
            for line in english:
                names.update(m.group(1) for m in _pattern(line).finditer(shown))
            seen += bool(names)
            assert len(names) <= 1, (i, names)                            # one draw: the same name on every line
            want = {"same sex": female if person in women else male,
                    "other sex": male if person in women else female,
                    "the spouse's sex": male if person == 3 else female, "either sex": male + female}[ev.more.chosen]
            for name in names:
                assert name in want and name.lower() not in FAMILY, (i, name)
        assert seen, (i, rows)
