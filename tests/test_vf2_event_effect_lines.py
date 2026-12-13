"""Effect lines on every event outcome (the owner, 2026-12-05: "Like VV: on every outcome").

Every outcome Custom Events, More Events and More Events 2's mixers play lists one generated line per effect under its
Result text, with the amount actually made ("Ann loses 5 happiness.", "Everyone gains 10 happiness.", "The family
gains 30 food."), as the Virtual Villagers patcher's CG_AUTO_LINES do; an outcome that changes nothing ends with
"(no effect)" (never twice); an outcome with effects and no Result text shows just its lines. The words are the
Virtual Families 1 patcher's, word for word, and each line is translated by its own key.

* always: the wording table, and every line in the patch-strings list (a %d line as a format);
* with Visual Studio (VF2_VCVARS32): the DLL's own source, built into a harness whose stand-in game popup records what
  the player is shown, plays a custom event, More Events and the mixers, and checks each line against the effect the
  executable is asked to make.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_translation_format as tf  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8")

# The Virtual Families 1 patcher's lines (its native/vf1fun/custom_events.inc CeEffectLine), and VV's two weather lines.
LINES = [
    "{name} gains %d happiness.", "{name} loses %d happiness.", "Everyone gains %d happiness.",
    "Everyone loses %d happiness.", "Everyone else gains %d happiness.", "Everyone else loses %d happiness.",
    "{name} gains %d health.", "{name} loses %d health.", "Everyone gains %d health.", "Everyone loses %d health.",
    "Everyone else gains %d health.", "Everyone else loses %d health.",
    "{name} gains %d energy.", "{name} loses %d energy.", "Everyone gains %d energy.", "Everyone loses %d energy.",
    "Everyone else gains %d energy.", "Everyone else loses %d energy.",
    "{name}'s Fed rises by %d.", "{name}'s Fed falls by %d.", "Everyone's Fed rises by %d.",
    "Everyone's Fed falls by %d.", "Everyone else's Fed rises by %d.", "Everyone else's Fed falls by %d.",
    "{name} becomes sick.", "Everyone becomes sick.", "Everyone else becomes sick.",
    "{name} is cured.", "Everyone is cured.", "Everyone else is cured.",
    "{name} is promoted.", "Everyone with a career is promoted.", "Everyone else with a career is promoted.",
    "The family gains $%d.", "The family loses $%d.", "The family gains %d food.", "The family loses %d food.",
    "The family's food is now %d.", "The house gets messier.", "1 weed grows in the yard.",
    "%d weeds grow in the yard.", "The house is cleaned.", "The yard is cleaned.",
    "A collectible appears in the yard.", "An item is put in the tray.", "1 sock is picked up.",
    "%d socks are picked up.", "Everyone watches TV.", "Everyone goes out to the yard.",
    "It starts to rain.", "Fog rolls in.", "(no effect)",
    # the Virtual Villagers patcher's sex change and gender presentation lines (CG_AUTO_LINES; the owner, 2026-12-13)
    "{name} is now male.", "{name} is now female.", "{name}'s gender presentation changes.",
]


def _c(s: str) -> str:
    return 'L"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def test_every_line_is_in_the_dll_word_for_word():
    for line in LINES:
        assert _c(line) in DLL, line


def test_every_line_is_a_patch_string_and_each_amount_line_a_format():
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    rows = {r["english"]: r for r in data["literals"]}
    work = json.loads((ROOT / "work" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    assert work == data
    header = (ROOT / "runtime" / "native" / "b200tr" / "b200tr_patch_formats.h").read_text(encoding="utf-8")
    for line in LINES:
        assert line in rows, line
        assert rows[line]["wide"], line
        if "%d" in line:
            assert rows[line]["is_format"], line
            assert f"0x{tf.key_hash(line)}u" in header, line


def test_lines_are_drawn_before_the_popup_and_made_as_they_say():
    # PlayCustomEvent logs the event; its pages are played by PlayCustomPages
    play = DLL[DLL.index("static bool PlayCustomPages(const CeEvent &ev, int person) {"):]
    play = play[:play.index("\n}\n")]
    assert "CeResultText(" in play and "CeApplyAll(drawn[pick]" in play and "CeApply(o.effects" not in play
    me = DLL[DLL.index("static int MePlay("):]
    me = me[:me.index("\n}\n")]
    assert "CeResultText(" in me and "CeApplyAll(drawn[pick]" in me and "CeApply(out.effects" not in me
    for mixer in ("static int MxTrip(", "static bool MxMilestone(", "static bool MxNews("):
        body = DLL[DLL.index(mixer):]
        body = body[:body.index("\n}\n")]
        assert "MxWithLines(" in body, mixer


HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static int gSlots[2] = { 5, 9 }, gCount = 1, gCareer[2] = { 3, 0 }, gAnswer;
static int __cdecl TestPeople(int *slots, int) { for (int i = 0; i < gCount; ++i) slots[i] = gSlots[i]; return gCount; }
static const char *__cdecl TestName(int slot) { return slot == 5 ? "Ann" : "Bo"; }
static void __cdecl TestEffect(int code, int amount, int slot) {
    if (code != ME_EVENT_DONE) printf("X|%d|%d|%d\n", code, amount, slot);
}
static int __cdecl TestQuery(int what, int slot) {
    if (what == ME_Q_CAREER) return slot == 5 ? gCareer[0] : slot == 9 ? gCareer[1] : -1;
    if (what == ME_Q_AGE) return slot == 5 ? 30 * 20 : 40 * 20;
    if (what == ME_Q_MONEY) return 100000;
    if (what == ME_Q_TRAY_FREE) return 1;
    return 0;
}
static const char *__cdecl TestFamily() { return "Lee"; }
static void Esc(const char *s) {   // one line: a line break as \n
    for (; s && *s; ++s) { if (*s == '\n') printf("\\n"); else putchar(*s); }
}
static int __cdecl TestGamePopup(const VF2CustomEventsPopup *p) {
    printf("P|"); Esc(p->title); printf("|"); Esc(p->text); printf("|%d", p->choices);
    for (int k = 0; k < p->choices; ++k) { printf("|"); Esc(p->results[k]); }
    printf("\n");
    return gAnswer;
}
static int Find(const wchar_t *title) { for (int i = 0; i < ME_COUNT; ++i) if (!wcscmp(gMoreEvents[i].title, title)) return i; return -1; }
// a custom event: four choices (every kind of line; no effect; "(no effect)" already; effects and no words)
static CeEffect gFx0[] = { { CE_MONEY, 10, 60, 0 }, { CE_HAPPINESS, -5, 0, 0 }, { CE_HAPPINESS, 10, 0, 1 },
                           { CE_FOOD, 30, 30, 0 }, { CE_HEALTH, 3, 0, 2 }, { CE_SICK, 6, 0, 0 }, { CE_PROMOTE, 0, 0, 1 },
                           { CE_WEEDS, 1, 0, 0 }, { CE_ENERGY, -250, 0, 0 }, { CE_FOOD_SET, 0, 0, 0 } };
static CeEffect gFx3[] = { { CE_FOOD, -20, -20, 0 } };
static CeOutcome gOut[4] = { { 1, -1, 10, (wchar_t *)L"A good day.", gFx0 }, { 1, -1, 0, (wchar_t *)L"", 0 },
                             { 1, -1, 0, (wchar_t *)L"Nothing happens. (no effect)", 0 }, { 1, -1, 1, (wchar_t *)L"", gFx3 } };
static CeChoice gChoices[4] = { { (wchar_t *)L"One", 1, &gOut[0] }, { (wchar_t *)L"Two", 1, &gOut[1] },
                                { (wchar_t *)L"Three", 1, &gOut[2] }, { (wchar_t *)L"Four", 1, &gOut[3] } };
// a two-page event: the first page's choice has no words and no effect and goes on (nothing shown for it)
static CeOutcome gOnOut = { 1, 1, 0, (wchar_t *)L"", 0 }, gLastOut = { 1, -1, 0, (wchar_t *)L"", 0 };
static CeChoice gOn = { (wchar_t *)L"Go on", 1, &gOnOut }, gLast = { (wchar_t *)L"Done", 1, &gLastOut };
static CePage gPages[1] = { { (wchar_t *)L"What now, {name}?", 4, gChoices } };
static CePage gTwo[2] = { { (wchar_t *)L"First page.", 1, &gOn }, { (wchar_t *)L"Second page.", 1, &gLast } };
// Codex on #615: a Result of 20,000 letters (Custom Events allows it) with every effect an outcome can have (16), in a
// labelled popup and in an unlabelled one (its result then under its text, one popup): never a fixed buffer on the way
static CeEffect gLongFx[CE_MAX_EFFECTS];
static CeOutcome gLongOut = { 1, -1, CE_MAX_EFFECTS, 0, gLongFx };
static CeChoice gLongChoice = { (wchar_t *)L"Read it", 1, &gLongOut }, gLongPlain = { (wchar_t *)L"", 1, &gLongOut };
static CePage gLongPage = { (wchar_t *)L"A long one.", 1, &gLongChoice }, gLongPlainPage = { (wchar_t *)L"Plain.", 1, &gLongPlain };
// Codex on #615: a version-1 host's table ends at `effect`. Here it is followed by poison where version 2's calls
// would be, so a read past it shows (a call prints BAD, as a real read would be out of bounds).
static int __cdecl Poison(int what, int) { printf("BAD|query %d\n", what); return 3; }
static const char *__cdecl PoisonName() { printf("BAD|familyName\n"); return "Bad"; }
struct V1Block {
    int version; void **eventList; int eventListEnd;
    int (__cdecl *people)(int *, int); const char *(__cdecl *name)(int); void (__cdecl *effect)(int, int, int);
    void *after[3];
};
static V1Block gV1 = { 1, 0, 0, TestPeople, TestName, TestEffect, { (void *)Poison, (void *)PoisonName, (void *)Poison } };
// A stand-in vf2gender_b200.dll (the owner, 2026-12-13, item 26): its exports as the Story / Cheat Upgrades page calls
// them; each change it makes prints a G row. gGenderOn 0: not loaded; gGenderFail: its file cannot be written.
static int gGenderOn, gGenderFail, gSex[10], gPres[10];
static int __cdecl TgNow(int slot, int *sex, int *head, int *body) { *sex = gSex[slot]; *head = 1; *body = 2; return 1; }
static int __cdecl TgPresentation(int slot) { return gPres[slot]; }
static int __cdecl TgChange(int slot) {
    if (gGenderFail) return 0;
    gSex[slot] = 1 - gSex[slot]; printf("G|sex|%d|%d\n", slot, gSex[slot]); return 1;
}
static int __cdecl TgSet(int slot, int on) {
    if (gGenderFail) return 0;
    gPres[slot] = on; printf("G|presentation|%d|%d\n", slot, on); return 1;
}
static FARPROC TgProc(const char *name) {
    if (!gGenderOn) return 0;
    if (!strcmp(name, "B200Gender_Now")) return (FARPROC)TgNow;
    if (!strcmp(name, "B200Gender_Presentation")) return (FARPROC)TgPresentation;
    if (!strcmp(name, "B200Gender_ChangeSex")) return (FARPROC)TgChange;
    if (!strcmp(name, "B200Gender_SetPresentation")) return (FARPROC)TgSet;
    return 0;
}
static void __cdecl TestHistory(int, const char *, int, int slot, const char *lines) {
    printf("H|%d|", slot); Esc(lines); printf("\n");
}
static CeEffect gLooksSex[] = { { CE_SEX_CHANGE, 0, 0, 0 } }, gLooksOther[] = { { CE_PRESENTATION, 1, 0, 0 } },
                gLooksOwn[] = { { CE_PRESENTATION, 0, 0, 0 } },
                gLooksBoth[] = { { CE_SEX_CHANGE, 0, 0, 0 }, { CE_PRESENTATION, 1, 0, 0 } };
static CeOutcome gLooksOut[4] = { { 1, -1, 1, (wchar_t *)L"", gLooksSex }, { 1, -1, 1, (wchar_t *)L"", gLooksOther },
                                  { 1, -1, 1, (wchar_t *)L"", gLooksOwn }, { 1, -1, 2, (wchar_t *)L"", gLooksBoth } };
static CeChoice gLooksChoices[4] = { { (wchar_t *)L"Sex", 1, &gLooksOut[0] }, { (wchar_t *)L"Other", 1, &gLooksOut[1] },
                                     { (wchar_t *)L"Own", 1, &gLooksOut[2] }, { (wchar_t *)L"Both", 1, &gLooksOut[3] } };
static CePage gLooksPage = { (wchar_t *)L"Looks, {name}?", 4, gLooksChoices };
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    if (argc > 1 && !wcscmp(argv[1], L"v1")) {
        gHost = (const VF2CustomEventsHost *)&gV1;   // the game's own MeFactFromGame asks (no stand-in)
        gTestGamePopup = TestGamePopup;              // the popup stands in for this DLL's window
        gCeSeed = 4242;
        gCustomEventsLoaded = true;
        gCustomEvents[0].title = (wchar_t *)L"Test Event"; gCustomEvents[0].pageCount = 1; gCustomEvents[0].pages = gPages;
        gCustomEventCount = 1;
        gCount = 1;
        gAnswer = 0; printf("V|1\n"); PlayCustomEvent(0);
        return 0;
    }
    static VF2CustomEventsHost host = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestGamePopup };
    gHost = &host;
    gMeFact = TestQuery;
    gCeSeed = 4242;
    const wchar_t *what = argc > 1 ? argv[1] : L"";
    if (!wcscmp(what, L"custom")) {
        gCustomEventsLoaded = true;
        gCustomEvents[0].title = (wchar_t *)L"Test Event"; gCustomEvents[0].pageCount = 1; gCustomEvents[0].pages = gPages;
        gCustomEvents[1].title = (wchar_t *)L"Two Pages"; gCustomEvents[1].pageCount = 2; gCustomEvents[1].pages = gTwo;
        gCustomEventCount = 2;
        gCount = 1;
        for (int c = 0; c < 4; ++c) { gAnswer = c; printf("C|%d\n", c); PlayCustomEvent(0); }
        gCount = 2;                                   // Bo at home too: "everyone else" reaches him
        gAnswer = 0; printf("C|two\n"); PlayCustomEvent(0);
        gAnswer = 0; printf("C|pages\n"); PlayCustomEvent(1);
        return 0;
    }
    if (!wcscmp(what, L"looks")) {                   // a sex change and a gender presentation (vf2gender_b200.dll's)
        gTestGenderProc = TgProc;
        gTestHistory = TestHistory;
        gCustomEventsLoaded = true;
        gCustomEvents[0].title = (wchar_t *)L"Looks"; gCustomEvents[0].pageCount = 1; gCustomEvents[0].pages = &gLooksPage;
        gCustomEventCount = 1;
        gCount = 1;
        gGenderOn = 1;
        for (int c = 0; c < 4; ++c) { gAnswer = c; printf("K|%d\n", c); PlayCustomEvent(0); }
        gGenderOn = 0;
        gAnswer = 1; printf("K|none\n"); PlayCustomEvent(0);
        gGenderOn = 1; gGenderFail = 1;
        gAnswer = 0; printf("K|fail\n"); PlayCustomEvent(0);
        gGenderFail = 0; gAnswer = 1; printf("K|already\n"); PlayCustomEvent(0);   // the other look already: nothing to make
        return 0;
    }
    if (!wcscmp(what, L"long")) {
        static wchar_t words[20001];
        for (int i = 0; i < 20000; ++i) words[i] = (wchar_t)(L'a' + i % 26);
        words[20000] = 0;
        gLongOut.result = words;
        for (int k = 0; k < CE_MAX_EFFECTS; ++k) {
            CeEffect x = { k % 2 ? CE_HAPPINESS : CE_MONEY, k % 2 ? -(k + 1) : 1000, k % 2 ? 0 : 5000, k % 2 ? 0 : 0 };
            gLongFx[k] = x;
        }
        gCustomEventsLoaded = true;
        gCustomEvents[0].title = (wchar_t *)L"Long"; gCustomEvents[0].pageCount = 1; gCustomEvents[0].pages = &gLongPage;
        gCustomEvents[1].title = (wchar_t *)L"Plain"; gCustomEvents[1].pageCount = 1; gCustomEvents[1].pages = &gLongPlainPage;
        gCustomEventCount = 2;
        gCount = 1;
        gAnswer = 0; printf("L|labelled\n"); PlayCustomEvent(0);
        gAnswer = 0; printf("L|plain\n"); PlayCustomEvent(1);
        return 0;
    }
    if (!wcscmp(what, L"more")) {
        gMoreOn = true;
        gCount = 1;
        const wchar_t *titles[] = { L"The Wrong Pizza", L"Lost Cat Found", L"Neighborhood Yard Sale" };
        for (int t = 0; t < 3; ++t)
            for (int c = 0; c < 2; ++c) {
                gAnswer = c;
                printf("E|%d|%d\n", t, c);
                MePlay(Find(titles[t]), 5);
            }
        return 0;
    }
    if (!wcscmp(what, L"nochoice")) {               // a page with no choices at all: it ends the event
        static CePage plain = { (wchar_t *)L"Just words.", 0, 0 }, said = { (wchar_t *)L"Words. (no effect)", 0, 0 };
        gCustomEventsLoaded = true;
        gCustomEvents[0].title = (wchar_t *)L"Plain"; gCustomEvents[0].pageCount = 1; gCustomEvents[0].pages = &plain;
        gCustomEvents[1].title = (wchar_t *)L"Said"; gCustomEvents[1].pageCount = 1; gCustomEvents[1].pages = &said;
        gCustomEventCount = 2;
        gAnswer = 0; printf("N|plain\n"); PlayCustomEvent(0);
        gAnswer = 0; printf("N|said\n"); PlayCustomEvent(1);
        return 0;
    }
    if (!wcscmp(what, L"drawable")) {                // the editor's check (no Unicode text DLL here: Windows-1252)
        static WEvent e;
        memset(&e, 0, sizeof(e));
        static wchar_t label[] = L"Café – yes", result[] = L"“Fine” €5";
        e.answerCount = 1; e.answers[0].label = label; e.answers[0].outcomeCount = 1;
        e.answers[0].outcomes[0].result = result;
        printf("D|cp1252|%d\n", CeEventDrawable(L"Naïve", L"{name} smiles.", e) ? 1 : 0);
        printf("D|title|%d\n", CeEventDrawable(L"Ω day", L"Words.", e) ? 1 : 0);
        printf("D|text|%d\n", CeEventDrawable(L"Day", L"你好", e) ? 1 : 0);
        static wchar_t arrow[] = L"Go →";
        e.answers[0].label = arrow;
        printf("D|label|%d\n", CeEventDrawable(L"Day", L"Words.", e) ? 1 : 0);
        static wchar_t smile[] = L"Fun \U0001F600";
        e.answers[0].label = label; e.answers[0].outcomes[0].result = smile;
        printf("D|result|%d\n", CeEventDrawable(L"Day", L"Words.", e) ? 1 : 0);
        return 0;
    }
    if (!wcscmp(what, L"unanswered")) {              // the game window closed while the question was up
        gAnswer = -3;
        gCustomEventsLoaded = true;
        gCustomEvents[0].title = (wchar_t *)L"Test Event"; gCustomEvents[0].pageCount = 1; gCustomEvents[0].pages = gPages;
        gCustomEventCount = 1;
        gCount = 1;
        printf("U|custom\n"); printf("R|%d\n", PlayCustomEvent(0) ? 1 : 0);
        gMoreOn = true;
        printf("U|more\n"); printf("R|%d\n", MePlay(Find(L"Neighborhood Yard Sale"), 5));
        printf("U|trip\n"); printf("R|%d\n", MxPlay(MX_TRIP, 5));
        return 0;
    }
    if (!wcscmp(what, L"mixers")) {
        gMoreOn = true;
        gCount = 2;
        printf("M|milestone\n"); MxPlay(MX_MILESTONE, 5);
        printf("M|news\n"); MxPlay(MX_NEWS, 5);
        gAnswer = 0; printf("M|trip\n"); MxPlay(MX_TRIP, 5);
        gAnswer = 1; printf("M|nottrip\n"); MxPlay(MX_TRIP, 5);
        return 0;
    }
    return 1;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("effect_lines")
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


def run(harness, what: str) -> list[list[str]]:
    out = subprocess.run([str(harness), what], capture_output=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return [line.split("|") for line in out.stdout.decode("cp1252").splitlines()]


def blocks(rows: list[list[str]], tag: str) -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    key = None
    for r in rows:
        if r[0] == tag:
            key = "|".join(r[1:])
            out[key] = []
        else:
            out[key].append(r)
    return out


def popups(rows):
    return [r for r in rows if r[0] == "P"]


def effects(rows):
    return [(int(r[1]), int(r[2]), int(r[3])) for r in rows if r[0] == "X"]


def looks_rows(rows, kind):
    return [r for r in rows if r[0] == kind]


def test_a_sex_change_and_a_gender_presentation_are_made_by_the_gender_dll_and_logged(harness):
    got = blocks(run(harness, "looks"), "K")
    # Ann (slot 5) is male (0), her own look: each result says what it makes before it is made
    [p] = popups(got["0"])
    assert p[4:8] == ["Ann is now female.", "Ann's gender presentation changes.", "(no effect)",
                      "Ann is now female.\\nAnn's gender presentation changes."]
    assert looks_rows(got["0"], "G") == [["G", "sex", "5", "1"]]
    assert looks_rows(got["0"], "H") == [["H", "5", "Choice: Sex\\nEffect: {name} is now female.\\n"]]
    assert effects(got["0"]) == []                                  # never the executable's own effect call
    # now female: the sex change line says male; the presentation goes on, then off, then both
    assert popups(got["1"])[0][4] == "Ann is now male."
    assert looks_rows(got["1"], "G") == [["G", "presentation", "5", "1"]]
    assert looks_rows(got["2"], "G") == [["G", "presentation", "5", "0"]]
    assert looks_rows(got["3"], "G") == [["G", "sex", "5", "0"], ["G", "presentation", "5", "1"]]
    assert looks_rows(got["3"], "H") == [["H", "5", "Choice: Both\\nEffect: {name} is now male.\\n"
                                                   "Effect: {name}'s gender presentation changes.\\n"]]
    # without Change Sex and Gender Presentation: nothing changes, the popup says so and the log says why
    assert popups(got["none"])[0][4:8] == ["(no effect)"] * 4
    assert looks_rows(got["none"], "G") == []
    assert looks_rows(got["none"], "H") == [["H", "5", "Choice: Other\\nEffect: (no effect)\\nNot made: {name}'s gender "
                                                      "presentation (Change Sex and Gender Presentation is not in this "
                                                      "game).\\n"]]
    # its file cannot be written: nothing changes, and the log says why
    assert looks_rows(got["fail"], "G") == []
    assert looks_rows(got["fail"], "H") == [["H", "5", "Choice: Sex\\nEffect: {name} is now female.\\nNot made: {name}'s "
                                                      "sex change (the patcher's file for this save could not be "
                                                      "written).\\n"]]
    # the other sex's look already: no line, no call, "(no effect)"
    assert looks_rows(got["already"], "G") == [] and popups(got["already"])[0][5] == "(no effect)"


def test_the_gender_effects_go_through_the_gender_dll_never_the_executable():
    apply = DLL[DLL.index("static void CeApplyLooks("):]
    apply = apply[:apply.index("\n}\n")]
    assert '"B200Gender_ChangeSex"' in apply and '"B200Gender_SetPresentation"' in apply and "gHost->effect" not in apply
    assert 'GetModuleHandleW(L"vf2gender_b200.dll")' in DLL and "LoadLibrary" not in DLL[DLL.index("CeGenderProc"):][:600]
    assert "case CE_SEX_CHANGE: case CE_PRESENTATION: CeApplyLooks(x, person); return;" in DLL


def test_a_custom_outcome_lists_one_line_per_effect_with_the_amount_made(harness):
    got = blocks(run(harness, "custom"), "C")
    one = got["0"]
    [p] = popups(one)
    fx = effects(one)
    money = next(a for c, a, s in fx if c == 1)
    assert 10 <= money <= 60
    # Ann alone at home: "everyone else" reaches nobody (no line, no effect); energy kept to -100; food set to 0
    assert p[4] == ("A good day.\\n\\n"
                    f"The family gains ${money}.\\nAnn loses 5 happiness.\\nEveryone gains 10 happiness.\\n"
                    "The family gains 30 food.\\nAnn becomes sick.\\nEveryone with a career is promoted.\\n"
                    "1 weed grows in the yard.\\nAnn loses 100 energy.\\nThe family's food is now 0.")
    assert fx == [(1, money, -1), (4, -5, 5), (4, 10, 5), (2, 30, -1), (8, 6, 5), (10, 0, 5), (12, 1, -1),
                  (6, -100, 5), (3, 0, -1)]
    # the other choices' results were in the same popup: no effect, "(no effect)" never twice, lines with no words
    assert p[5] == "(no effect)"
    assert p[6] == "Nothing happens. (no effect)"
    assert p[7] == "The family loses 20 food."
    assert popups(got["1"])[0][5] == "(no effect)" and effects(got["1"]) == []
    assert effects(got["2"]) == []
    assert effects(got["3"]) == [(2, -20, -1)]


def test_everyone_else_reaches_the_others_at_home(harness):
    got = blocks(run(harness, "custom"), "C")["two"]
    [p] = popups(got)
    fx = effects(got)
    person = next(s for c, a, s in fx if c == 4 and a == -5)
    other = 9 if person == 5 else 5
    name = "Ann" if person == 5 else "Bo"
    assert f"\\n{name} loses 5 happiness.\\nEveryone gains 10 happiness.\\n" in p[4]
    assert "\\nEveryone else gains 3 health.\\n" in p[4]
    assert (5, 3, other) in fx and (5, 3, person) not in fx


def test_a_choice_that_goes_on_with_nothing_to_say_shows_nothing(harness):
    got = blocks(run(harness, "custom"), "C")["pages"]
    ps = popups(got)
    assert [p[2] for p in ps] == ["First page.", "Second page."]
    assert ps[0][4] == ""                      # it goes on to the second page: no "(no effect)" page in between
    assert ps[1][4] == "(no effect)"           # the event ends there with nothing changed


def test_more_events_outcomes_show_their_lines(harness):
    got = blocks(run(harness, "more"), "E")
    # The Wrong Pizza (Food: +30, an e-mail with OK): its line under the letter, in the same (one) popup
    [p] = popups(got["0|0"])
    assert p[2].startswith("Subject: Delivery Mix-Up\\n\\n") and p[2].endswith("\\n\\nThe family gains 30 food.")
    assert effects(got["0|0"]) == [(2, 30, -1)]
    # Lost Cat Found (Money: 15 to 40): the line says the amount the family gets
    [p] = popups(got["1|0"])
    [(code, money, slot)] = effects(got["1|0"])
    assert code == 1 and 15 <= money <= 40 and p[2].endswith(f"\\n\\nThe family gains ${money}.")
    # Neighborhood Yard Sale: Sell (Money: 10 to 60, no words) and Stay Home ("(no effect)", once)
    sell, stay = got["2|0"], got["2|1"]
    [p] = popups(sell)
    [(code, money, slot)] = effects(sell)
    assert code == 1 and 10 <= money <= 60
    assert p[4] == f"The family gains ${money}." and p[5] == "(no effect)"
    assert effects(stay) == [] and popups(stay)[0][5] == "(no effect)"


def test_the_mixers_show_their_lines_under_the_story(harness):
    got = blocks(run(harness, "mixers"), "M")
    [p] = popups(got["milestone"])
    fx = effects(got["milestone"])
    assert fx[0][0] == 4 and fx[0][2] == 5 and all(c == 4 for c, a, s in fx)
    everyone = fx[-1][1]
    assert p[2].endswith(f"\\n\\nAnn gains {fx[0][1]} happiness.\\nEveryone gains {everyone} happiness.")
    [p] = popups(got["news"])
    fx = effects(got["news"])
    money = next(a for c, a, s in fx if c == 1)
    assert f"\\n\\nAnn gains {fx[0][1]} happiness.\\nThe family gains ${money}." in p[2]
    # The Family Trip: one popup, the story (the offer's first result) or "(no effect)" (its second) after the click
    [offer] = popups(got["trip"])
    fx = effects(got["trip"])
    price, happy, tired = fx[0], fx[1], fx[-1]
    assert price[0] == 1 and price[1] < 0 and happy[0] == 4 and tired[0] == 6
    assert offer[3] == "2" and offer[4].endswith(f"\\n\\nThe family loses ${-price[1]}.\\nEveryone gains {happy[1]} "
                                                 f"happiness.\\nEveryone loses {-tired[1]} energy.")
    [offer] = popups(got["nottrip"])
    assert offer[5] == "(no effect)" and effects(got["nottrip"]) == []


def test_a_20000_letter_result_with_every_effect_is_shown_whole(harness):
    """Codex on #615: PlayCustomEvent copied each result into an 8,192-letter buffer (wcscpy_s: the CRT handler, the
    game killed). Every text on the way is now as long as it is: the Result, a blank line, then all 16 lines."""
    got = blocks(run(harness, "long"), "L")
    words = "".join(chr(ord("a") + i % 26) for i in range(20000))
    for case in ("labelled", "plain"):
        fx = effects(got[case])
        assert len(fx) == 16, case
        lines = [f"The family gains ${a}." if c == 1 else f"Ann loses {-a} happiness." for c, a, s in fx]
        text = words + "\\n\\n" + "\\n".join(lines)
        [p] = popups(got[case])                        # one popup: an OK-only page's result is under its text
        shown = p[4] if case == "labelled" else p[2]
        assert shown == (text if case == "labelled" else "Plain.\\n\\n" + text), case


def test_a_page_with_no_choices_says_no_effect_in_its_popup(harness):
    """The VV-to-VF porting audit (2026-12-10): a custom event page with no choices ends the event with no effect, and
    the log said "(no effect)" but its popup did not. The popup now says it too (once: never after a text that already
    ends with it), as every other ending with nothing changed does."""
    got = blocks(run(harness, "nochoice"), "N")
    [p] = popups(got["plain"])
    assert p[2] == "Just words.\\n\\n(no effect)" and effects(got["plain"]) == []
    [p] = popups(got["said"])
    assert p[2] == "Words. (no effect)"


def test_letters_the_game_cannot_draw_are_refused_before_saving(harness):
    """The VV-to-VF porting audit (2026-12-10): without the Unicode text patch the game draws Windows-1252, so a letter
    outside it showed as "?" in the popup. Write an Event now refuses such an event before it is saved (title, text,
    every button and every result); Windows-1252's own letters (accents, dashes, curly quotes, the euro) still save."""
    got = {r[1]: r[2] for r in run(harness, "drawable") if r[0] == "D"}
    assert got == {"cp1252": "1", "title": "0", "text": "0", "label": "0", "result": "0"}
    writer = (DLL_SOURCE.parent / "b200customevents_writer.inc").read_text(encoding="utf-8")
    ok = writer[writer.index("if (id == IDOK) {\n            wchar_t *title = CeControlText"):]
    assert ok.index("CeEventDrawable(title, text, s->e)") < ok.index("CeCommit(s->index, &s->e)")


def test_a_question_closed_without_an_answer_makes_no_effect(harness):
    """The VV-to-VF porting audit (2026-12-10): closing the game window while an event's question was up gave the
    DLL choice 0, and choice 0's effects were made (and saved as the game closed). The executable now says the question
    was not answered (-3): no choice's effects are made, and the event still counts as shown (it was)."""
    got = blocks(run(harness, "unanswered"), "U")
    for case in ("custom", "more", "trip"):
        assert len(popups(got[case])) == 1, case
        assert effects(got[case]) == [], case
    assert [r for r in got["custom"] if r[0] == "R"] == [["R", "1"]]       # shown: it happened, nothing changed
    assert [r for r in got["more"] if r[0] == "R"] == [["R", "-1"]]        # no choice was made
    # no trip, nothing paid, and no choice: the record says none was made, never "Maybe Next Year" (the reviewer on #669)
    assert [r for r in got["trip"] if r[0] == "R"] == [["R", "-1"]]


def test_every_effect_line_format_is_registered_for_the_translation_checks():
    """Codex on VF1 #166: lines kept in a table (gCeStatLines) were missed as formats. Every %d line on the effect-line
    path, table or call, is a literal marked as a format and in b200tr_patch_formats.h."""
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    rows = {r["english"]: r for r in data["literals"]}
    header = (ROOT / "runtime" / "native" / "b200tr" / "b200tr_patch_formats.h").read_text(encoding="utf-8")
    path = DLL[DLL.index("gCeStatLines[4][3][2]"):DLL.index("static void CeApplyAll(")]
    found = set(re.findall(r'L"((?:[^"\\]|\\.)*%d(?:[^"\\]|\\.)*)"', path))
    assert len(found) == 31
    for english in found:
        assert rows[english]["is_format"], english
        assert f"0x{tf.key_hash(english)}u" in header, english


def test_effect_lines_never_use_a_fixed_result_buffer():
    """Each line's write truncates at CE_LINE_CAP; the result and the lines are allocated to their real length."""
    line = DLL[DLL.index("static void CeEffectLine("):DLL.index("static wchar_t *CeLinesFor(")]
    assert "swprintf(out" not in line and "wcscpy_s(out" not in line
    assert line.count("_TRUNCATE") >= 15
    assert "CE_LINE_CAP = 1024" in DLL
    assert "[8192]" not in DLL[DLL.index("static bool PlayCustomEvent("):DLL.index("static bool PlayCustomEvent(") + 4000]
    me = DLL[DLL.index("static int MePlay("):]
    assert "[8192]" not in me[:me.index("\n}\n")]


def test_a_version_1_host_is_never_asked_what_only_version_2_has(harness):
    """Codex on #615 (b200customevents.cpp:1270): the promotion line asked MeFactFromGame -> MeVillager, which read
    gHost->query, a call a version-1 host's table does not have. Version-aware now: with no query the career check is
    skipped (the game's own promotion still reaches only those with a career) and {he}/{his} words as "he"."""
    got = blocks(run(harness, "v1"), "V")["1"]
    assert not [r for r in got if r[0] == "BAD"], got
    [p] = popups(got)
    assert "\\nEveryone with a career is promoted.\\n" in p[4]
    assert (10, 0, 5) in effects(got)
