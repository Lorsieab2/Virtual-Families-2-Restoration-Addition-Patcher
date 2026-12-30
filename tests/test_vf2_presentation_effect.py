"""The gender presentation effect and If: presentation available (owner's answers Q60 and Q63, 2026-12-14).

The Virtual Villagers patcher's effect "presentation" (code 23; VVFP-ref origin/main docs/event-collection/
cie-v6-binary.md section 34, src/vv_player_events.py OTHER PRESENTATION <who> / OWN PRESENTATION <who>): the person
keeps the sex the game records and is drawn with the other sex's look, or their own again. "The Person They Have
Always Been changes presentation only (look and clothes); the recorded sex stays", so there is no sex change effect.
Players' Custom Events have it as well as More Events (Q63). The Virtual Families 1 patcher's
tests/test_presentation_effect.py checks the same, word for word.

* the parser reads Presentation: other / own and If: presentation available in a player's file and in More Events,
  and refuses a choice whose every outcome has an If:;
* the numbers are the DLL's (CE_PRESENTATION 21, after the executable's 1..20; CE_IF_PRESENTATION 5), and the
  executable is never asked to make it (vf2gender_b200.dll's writer is this DLL's own call);
* F27 "Lasting changes to a villager" drops a presentation outcome, in the patcher and for an event written in the
  game;
* vf2gender_b200.dll is only looked up (GetModuleHandle, GetProcAddress), never loaded;
* in a process built from b200customevents.cpp (VF2_VCVARS32): without vf2gender_b200.dll the If: leaves the outcome
  out and the effect says it could not be made (in the popup and the Family History); with a stand-in
  vf2gender_b200.dll the writer is called once with (person, 1) or (person, 0), and only for the choice picked; the
  DLL's reader reads the If: the patcher wrote;
* the Custom Event Library offers it and writes it (and an If:) back as the patcher reads it;
* the in-game Write an Event window's Effect window offers it as the Virtual Villagers patcher's event editor does
  (VVFP-ref origin/main src/vv_cie_library_window.py:123-136, :347-349 and :2775-2787: "A villager's gender
  presentation", the other sex's look or their own again; its in-game Custom Island Event editor,
  native/vvfp_story_upgrades/story_custom_ui.inc with dialog 303, offers none), and a written event keeps
  Presentation: other / own (tests/test_b200_custom_events.py's round trip, MSVC only).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_custom_event_library as lib  # noqa: E402
import vf2_custom_events as ce  # noqa: E402
import vf2_more_events as me  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
WRITER = (ROOT / "runtime" / "native" / "b200customevents" / "b200customevents_writer.inc").read_text(
    encoding="utf-8").replace("\r\n", "\n")

EVENT = """\
Event: A New Look
Version: 2
Text: {name} tries clothes in another style.
Choice: Try the New Look
    Outcome: 1
    If: presentation available
    Result: It feels right.
    Presentation: other
    Happiness: +10 person
    Outcome: 1
    Result: Maybe another day.
Choice: Change Back
    Presentation: own person
"""
REFUSED = "The change to {name}'s style could not be made."
# why, in the Family History only (CePresentationWhy)
NOT_RUNNING = "Change Sex and Gender Presentation is not running for them."
NOT_WRITTEN = "Its Gender Presentation file could not be written."
# the library's "Not offered:" note for the event while F27 is ticked (CeNotOffered)
NOT_OFFERED = ["not offered|Not offered:",
               "A New Look: your Content Filters keep out lasting changes to a villager (F27 Lasting changes to a "
               "villager)."]


def one(text: str, more=None) -> ce.CustomEvent:
    events = ce.parse(text, "t.txt", more=more)
    assert len(events) == 1
    return events[0]


# ===================================================================== the format
@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
def test_the_effect_and_the_condition_are_read_in_both_lists(more):
    ev = one(EVENT, more)
    assert ev.ok, ev.problems
    first, plain = ev.pages[0].choices[0].outcomes
    assert first.conditions == ["presentation available"] and plain.conditions == []
    assert [(x.kind, x.a, x.b, x.target) for x in first.effects] == [("presentation", 1, 0, 0), ("happiness", 10, 0, 0)]
    back = ev.pages[0].choices[1].outcomes[0]
    assert [(x.kind, x.a) for x in back.effects] == [("presentation", 0)]
    assert one("Event: X\nVersion: 2\nText: y\nPresentation: on\n", more).pages[0].choices[0].outcomes[0].effects[0].a == 1
    assert one("Event: X\nVersion: 2\nText: y\nPresentation: off\n", more).pages[0].choices[0].outcomes[0].effects[0].a == 0


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
@pytest.mark.parametrize("line", ["Presentation: sideways", "Presentation: other everyone", "Presentation:"])
def test_a_wrong_presentation_line_is_refused(more, line):
    assert one(f"Event: X\nVersion: 2\nText: y\n{line}\n", more).problems == \
        ["line 4: Presentation: write other or own (the event's person)"]


def test_a_player_file_has_only_the_presentation_condition():
    ev = one("Event: X\nVersion: 2\nText: y\nChoice: A\n    Outcome: 1\n    If: at most 5 weeds\n    Outcome: 1\n")
    assert ev.problems == ["line 6: If: write presentation available"]
    ev = one("Event: X\nVersion: 2\nText: y\nChoice: A\n    Outcome: 1\n    If: presentation available\n"
             "    If: presentation available\n    Outcome: 1\n")
    assert ev.problems == ["line 7: this outcome already has an If:"]


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
def test_a_choice_needs_an_outcome_for_when_the_condition_fails(more):
    ev = one("Event: X\nVersion: 2\nText: y\nChoice: Try\n    If: presentation available\n    Presentation: other\n", more)
    assert ev.problems == ["line 4: a choice with an If: outcome needs another outcome with no If: (it comes when "
                           "the If: is not true)"]


def test_the_compiled_line_carries_the_condition_only_when_there_is_one():
    data, report = ce.compile_events([one(EVENT)])
    lines = data.decode("utf-8").split("\r\n")
    assert report == ["t.txt: A New Look: ready"]
    assert "O\t1\t-1\t2\tIt feels right.\t5" in lines and "X\t21\t1\t0\t0" in lines
    assert "O\t1\t-1\t0\tMaybe another day." in lines
    assert "X\t21\t0\t0\t0" in lines


# ===================================================================== the numbers are the DLL's
def test_the_numbers_agree_with_the_dll():
    assert ce.EFFECT_CODES["presentation"] == me.EFFECT_CODES["presentation"] == 21
    assert "enum { CE_PRESENTATION = 21 };" in DLL
    assert "enum { ME_COLLECTIBLE = 15, ME_TRAY_ITEM, ME_REMOVE_SOCK, ME_GROUP, ME_WEATHER, ME_EVENT_DONE };" in DLL
    assert 'static_assert(CE_PRESENTATION == ME_EVENT_DONE + 1, "");' in DLL
    assert ce.CONDITIONS == {"presentation available": 5} and me.CONDITIONS["presentation available"] == 5
    assert list(me.CONDITIONS.values()) == [1, 2, 3, 4, 5, 6]   # 6: hair available (More Events only)
    assert "enum { CE_IF_PRESENTATION = 5 };" in DLL
    holds = DLL.split("static bool MeConditionHolds(int condition, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (condition == CE_IF_PRESENTATION) return CePresentationReady(person);" in holds
    ev = one(EVENT, me.MoreSyntax)
    assert [me.CONDITIONS[o.conditions[0]] if o.conditions else 0 for c in ev.pages[0].choices for o in c.outcomes] \
        == [5, 0, 0]
    # the executable is never asked to make it: this DLL calls vf2gender_b200.dll itself
    apply = DLL.split("static void CeApply(const CeEffect &x, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert apply.index("if (x.code == CE_PRESENTATION) {") < apply.index("if (!gHost) return;")


def test_the_gender_dll_is_only_looked_up_never_loaded():
    helpers = DLL.split("// ---- the gender presentation (CE_PRESENTATION)", 1)[1].split("\n// One effect:", 1)[0]
    assert 'HMODULE m = GetModuleHandleW(L"vf2gender_b200.dll");' in helpers
    assert "GetProcAddress(m, name)" in helpers and "LoadLibrary" not in helpers
    assert 'CeGenderProc("B200Gender_SetPresentation")' in helpers and 'CeGenderProc("B200Gender_Presentation")' in helpers
    assert "if (!CePresentationReady(person)) return -1;" in helpers
    assert "int done = set ? set(person, on ? 1 : 0) : -1;" in helpers
    assert "LoadLibrary" not in DLL and "LoadLibrary" not in WRITER


def test_the_effect_lines_words():
    line = DLL.split("static void CeEffectLine(", 1)[1].split("\n}\n", 1)[0]
    case = line.split("case CE_PRESENTATION:", 1)[1]
    for words in (REFUSED, "{name} now dresses in the other style.", "{name} is back to their own style."):
        assert f'TRW(L"{words}")' in case


# ===================================================================== F27
def test_f27_drops_a_presentation_outcome():
    ev = one(EVENT)
    assert ce.outcome_tags(ev.pages[0].choices[0].outcomes[0]) == {"F27"}
    assert ce.filters_mask({"F27"}) == 1 << 26
    kept = ce.apply_filters(ev, {"F27"})
    assert kept.event is None and kept.reason == "content filters F27 (every outcome of a choice)"
    ev = one(EVENT.split("Choice: Change Back")[0])
    out = ce.apply_filters(ev, {"F27"}).event
    assert [o.result for o in out.pages[0].choices[0].outcomes] == ["Maybe another day."]
    data, report = ce.compile_events([ev], {"F27"})
    assert "X\t21" not in data.decode() and report == ["t.txt: A New Look: ready"]
    ev = one(EVENT, me.MoreSyntax)
    assert ce.filters_mask(ce.outcome_tags(ev.pages[0].choices[0].outcomes[0])) == 1 << 26
    assert "enum { CE_FILTER_F27 = 1u << 26 };" in WRITER
    assert "x.code == CE_PRESENTATION || x.code == CE_SEX_CHANGE || x.code == CE_HAIR ? (unsigned)CE_FILTER_F27" in WRITER


# ===================================================================== the Custom Event Library
def test_the_library_offers_it_and_writes_it_back():
    assert "presentation" in lib.EFFECT_ORDER and set(lib.EFFECT_ORDER) == set(ce.EFFECT_CODES)
    assert lib.effect_line(lib.new_effect("presentation")) == "Presentation: other"
    assert lib.effect_line(ce.Effect("presentation", 0)) == "Presentation: own"
    assert lib.describe_effect(ce.Effect("presentation", 1)) == "The event's family member dresses in the other style"
    text = lib.write_event(one(EVENT)).text
    assert "    If: presentation available\n" in text and "    Presentation: own\n" in text
    again = one(text)
    assert again.ok and [(o.conditions, [(x.kind, x.a) for x in o.effects]) for o in again.pages[0].choices[0].outcomes] \
        == [(["presentation available"], [("presentation", 1), ("happiness", 10)]), ([], [])]


# ===================================================================== the in-game Write an Event window
CUSTOM_TESTS = (ROOT / "tests" / "test_b200_custom_events.py").read_text(encoding="utf-8").replace("\r\n", "\n")


def _writer_body(name: str) -> str:
    return WRITER.split(name, 1)[1].split("\n}\n", 1)[0]


def _joined(code: str) -> str:
    """C source with its string literals' line continuations joined ("..." L"..." becomes one literal)."""
    return re.sub(r'"\s*\n\s*L"', "", code)


def test_the_effect_window_offers_the_presentation_as_vvs_editor_does():
    names = WRITER.split("} gCeEffectRows[] = {", 1)[1].split("};", 1)[0]
    assert '{ CE_CLEAN_YARD, TRN(L"Clean yard") }, { CE_PRESENTATION, TRN(L"Presentation") },' in names
    kind = _writer_body("static int CeEffectKind(HWND dlg) {")
    assert "gCeEffectRows[k].code" in kind                                # each row has its own effect beside its words
    assert "enum { CE_EFFECT_ROWS = sizeof(gCeEffectRows) / sizeof(gCeEffectRows[0]) };" in WRITER
    init = _writer_body("static INT_PTR CALLBACK CeEffectProc(")
    assert "for (int k = 0; k < CE_EFFECT_ROWS; ++k)" in init
    assert "CB_SETCURSEL, (WPARAM)CeEffectRow(x.code), 0" in init
    # the choice box is the sickness's or the style's (VV: the other sex's look, or their own again)
    choice = _writer_body("static void CeEffectChoice(HWND dlg, int list, int pick) {")
    assert choice.index('TRW(L"The other style")') < choice.index('TRW(L"Their own style")')
    assert "code == CE_PRESENTATION ? CE_CHOICE_STYLE" in _writer_body("static int CeChoiceList(int code) {")
    assert 'list == CE_CHOICE_STYLE ? TRW(L"Style:")' in choice and 'TRW(L"Sickness:")' in choice
    fields = _writer_body("static void CeEffectFields(HWND dlg) {")
    assert "EnableWindow(GetDlgItem(dlg, ID_EF_SYMPTOM), code == CE_SICK || list != CE_CHOICE_SICKNESS);" in fields
    hint = _joined(fields.split("case CE_PRESENTATION:", 1)[1])
    assert ('TRW(L"The event\'s person dresses in the other sex\'s style, or in their own again; the recorded sex '
            'stays. It needs Change Sex and Gender Presentation: without it the change is not made. Content filter '
            'F27 (Lasting changes to a villager) keeps it out.")') in hint
    read = _joined(_writer_body("static bool CeEffectRead(HWND dlg, CeEffect &x) {"))
    assert "x.a = k == 1 ? 0 : 1; x.b = 0; x.target = 0;" in read.split("case CE_PRESENTATION:", 1)[1]
    assert ('TRW(L"Your Content Filters keep lasting changes to a villager out (F27), so this effect cannot be '
            'used. To use it, untick that filter in the patcher\'s Content Filters settings and patch again.")') in read
    template = _writer_body("static Template &CeEffectTemplate() {")
    assert 'ID_EF_CHOICE_LABEL, TRW(L"Sickness:")' in template


def test_the_shared_refusals_name_the_filter_that_keeps_the_event_out():
    """Codex on #765: with F27 ticked, an event whose only blocked effect is a Presentation was refused as sickness
    ("This event has a Sick effect", "remove the Sick effect, or untick F08") by the purchase's check (CeConfirm), the
    library's Play (CeLibraryProc) and the writer's OK, and the library's note said F08. Each now names the filter
    (and the effect) that keeps it out: F08, F27 or both (CeFilteredWhy)."""
    why = _writer_body("static const wchar_t *CeFilteredWhy(")
    assert "return TRW(f08 && f27 ? both : f27 ? lasting : sick);" in why
    f08_only = 'TRW(L"This event has a Sick effect'
    sites = {
        "CeConfirm": DLL.split("static bool CeConfirm(HWND owner, unsigned filters, bool risky, bool family) {", 1)[1].split("\n}\n", 1)[0],
        "the library's Play": DLL.split("if (const unsigned blocked = CeEventFilters(gCustomEvents[index]) & gContentFilters)",
                                        1)[1].split("return TRUE;", 1)[0] if "if (const unsigned blocked" in DLL else "",
        "the writer's OK": WRITER.split("if (blocked && !s->purchase)", 1)[1].split("}", 1)[0],
    }
    for name, body in sites.items():
        body = _joined(body)
        assert "CeFilteredWhy(" in body and f08_only not in body, name
        literals = re.findall(r'TRN\(L"((?:[^"\\]|\\.)*)"\)', body)
        assert len(literals) == 3, name
        sick, lasting, both = literals
        assert "(F08 Serious illness and medical emergencies)" in sick and "F27" not in sick, name
        assert "(F27 Lasting changes to a villager)" in lasting and "F08" not in lasting and "Sick" not in lasting, name
        assert "F08 Serious illness" in both and "F27 Lasting changes" in both and "those filters" in both, name
    assert DLL.count(f08_only) == 0
    note = _joined(DLL.split("static void CeNotOffered(CeWide &w) {", 1)[1].split("\n}\n", 1)[0])
    assert 'TRW(L"your Content Filters keep out lasting changes to a villager (F27 Lasting changes to a villager).")' \
        in note
    assert "f == 0 ? (unsigned)CE_FILTER_F08 : f == 1 ? (unsigned)CE_FILTER_F27 : (unsigned)CE_FILTER_DEATHS" in note


def test_a_written_event_keeps_its_presentation_lines():
    roundtrip = CUSTOM_TESTS.split('ROUNDTRIP = """\\\n', 1)[1].split('"""', 1)[0].replace("\\\\", "\\")
    assert "    Presentation: other\n    Presentation: own\n" in roundtrip
    events = ce.parse(roundtrip, "t.txt")
    assert all(e.ok for e in events), [e.problems for e in events]
    lines = ce.compile_events(events)[0].decode("utf-8").split("\r\n")
    assert "X\t21\t1\t0\t0" in lines and "X\t21\t0\t0\t0" in lines
    # the harness saves those events through the writer, reads them back and saves them again from the dialogs' form
    # (tests/test_b200_custom_events.py, MSVC only)

# ===================================================================== the review (2026-12-14)
# 1. If: presentation available is the effect's own readiness: vf2gender_b200.dll installed AND started (its Startup
#    succeeded) and the event's person known to it -- B200Gender_Presentation(person) >= 0, which is -1 until Startup
#    has installed its draws (b200gender.cpp gInstalled), as VV's VvfpGenderPresentationInstalled
#    (gender_presentation.h).
def test_the_condition_is_the_effects_own_readiness_for_the_events_person():
    ready = DLL.split("static bool CePresentationReady(int person) {", 1)[1].split("\n}\n", 1)[0]
    assert 'CeGenderProc("B200Gender_SetPresentation")' in ready and "now(person) >= 0" in ready
    holds = DLL.split("static bool CeConditionHolds(int condition, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert "CePresentationReady(person)" in holds
    roll = DLL.split("static int CeRollOutcome(const CeChoice &c, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert roll.count("CeConditionHolds(c.outcomes[o].condition, person)") == 2
    assert "outcome[c] = CeRollOutcome(p.choices[c], person);" in DLL
    more = DLL.split("static bool MeConditionHolds(int condition, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (condition == CE_IF_PRESENTATION) return CePresentationReady(person);" in more
    assert "MeConditionHolds(m.conditions[first + o], person)" in DLL
    assert "outcome[k] = MeRollOutcome(m, k, person);" in DLL
    # the export alone is never enough: the DLL is loaded even when its Startup failed
    assert "CePresentationAvailable" not in DLL


# 2. A ticked filter can leave a choice only outcomes with an If:: the event is then kept out, as when a choice loses
#    every outcome (when the If: is not true, nothing could come).
FALLBACK = """\
Event: Fallback Dropped
Version: 2
Text: y
Choice: Try
    Outcome: 1
    If: presentation available
    Presentation: other
    Outcome: 1
    Sick: allergies person
"""


def test_a_filter_that_drops_the_fallback_keeps_the_event_out():
    ev = one(FALLBACK)
    assert ev.ok, ev.problems
    kept = ce.apply_filters(ev, {"F08"})
    assert kept.event is None
    assert kept.reason == "content filters F08 (every outcome of a choice that has no If:)"
    data, report = ce.compile_events([ev], {"F08"})
    assert report == ["t.txt: Fallback Dropped: kept out by your content filters F08 (every outcome of a choice that "
                      "has no If:)"]
    assert data.decode() == "VF2CE\t1\r\n"
    assert ce.apply_filters(ev, {"F02"}).event is not None                  # a filter it does not touch


def test_an_answer_with_no_outcome_left_shows_no_effect_and_logs_it():
    assert "static const CeOutcome kCeNoOutcome = { 1, -1, 0, (wchar_t *)L\"\", 0, 0 };" in DLL
    assert "kNothing" not in DLL
    play = DLL.split("static bool PlayCustomPages(const CeEvent &ev, int person, bool email) {", 1)[1].split("\n}\n", 1)[0]
    assert play.count("outcome[pick] >= 0 ? p.choices[pick].outcomes[outcome[pick]] : kCeNoOutcome") == 1
    assert 'if (outcome[pick] < 0) CeLogAdd("Effect", L"No outcome of this answer could come.");' in play
    more = DLL.split("static int MePlay(int index, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert "const CeOutcome &o = outcome[k] >= 0 ? src.choices[k].outcomes[outcome[k]] : kCeNoOutcome;" in more
    assert 'if (outcome[pick] < 0) CeLogAdd("Effect", L"No outcome of this answer could come.");' in more
    assert "if (choiceCount > 0 && outcome[pick] >= 0) {" not in more


# 3. The library tells an If: outcome apart, and says when it can come.
def test_the_library_shows_and_compares_the_if():
    ev = one(EVENT)
    first, plain = ev.pages[0].choices[0].outcomes
    assert lib._outcome_shape(first) != lib._outcome_shape(ce.Outcome(**{**first.__dict__, "conditions": []}))
    assert lib.outcome_summary(first).endswith(", only when the gender presentation can be made")
    assert "only when" not in lib.outcome_summary(plain)
    c = ev.pages[0].choices[0]
    assert lib.chance(c, 0) == lib.chance(c, 1) == 50.0
    assert lib.chance(c, 0, available=False) == 0.0 and lib.chance(c, 1, available=False) == 100.0
    text = lib.chances_text(ev)
    assert ", only when the gender presentation can be made" in text
    assert ", 100% when the gender presentation cannot be made" in text


# 4. One popup only (the owner, 2026-12-14). The Virtual Villagers patcher makes each effect when the page that tells
#    of it is built, after the click (story_graph.inc:8442-8450), and says "could not be made" for one it could not
#    make (:5680-5690, :7887-7899). Here the game's popup is given every result before the click
#    (VF2CustomEventsPopup results[]), and the owner keeps it one popup: the presentation's line is written before the
#    click, as it can be made then (CePresentationReady: installed, started and knowing the person, so an outcome with
#    it is never drawn otherwise). Only a change that fails as it is made (its file not written) can then differ from
#    its line: the Family History says what really happened, "could not be made", with why.
def test_one_popup_and_the_family_history_says_what_was_made():
    for gone in ("CeTellsLater", "CeTellMade", "CeMadeText", "later["):
        assert gone not in DLL, gone
    play = DLL.split("static bool PlayCustomPages(const CeEvent &ev, int person, bool email) {", 1)[1].split("\n}\n", 1)[0]
    assert 'results[c] = shown[c] ? shown[c] : L"";' in play
    assert "wchar_t *joined = labelled ? 0 : CeWithResult(words, results[0]);" in play   # words: the page's text
    more = DLL.split("static int MePlay(int index, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert 'results[k] = shown[k] ? shown[k] : L"";' in more
    make = DLL.split("static int CePresentationMake(int person, int on) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (!CePresentationReady(person)) return -1;" in make
    apply = DLL.split("static void CeApplyAll(const CeEffect *fx, int n, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert "made[k].b = done == 1 ? 1 : done == 0 ? CE_REFUSED_FILE : CE_REFUSED_NOT_READY;" in apply
    log = DLL.split("static void CeLogEffects(const CeEffect *fx, int n, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert 'CeLogAdd("Why", CePresentationWhy(fx[k].b));' in log
    why = DLL.split("static const wchar_t *CePresentationWhy(int b) {", 1)[1].split("\n}\n", 1)[0]
    assert f'L"{NOT_WRITTEN}"' in why and f'L"{NOT_RUNNING}"' in why


# 5. Versions. VV's .cieg has a header version (cie-v6-binary.md section 1, story_graph.inc cg_load refuses a version
#    it does not know) and its text a Version: line (vv_player_events.py TOP_KEYS). An event that uses Presentation:
#    or If: is version 2 (version 3 is tests/test_custom_events_v3.py's): its file says "Version: 2" (a line every
#    released patcher refuses as unknown, so it never
#    reads the event in part), and its compiled lines "VF2CE 2" (which every released DLL refuses whole).
NEWER = "This event file was written by a newer patcher; update to use it."


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
def test_a_newer_version_is_refused_with_the_plain_message(more):
    assert one("Event: X\nVersion: 4\nText: y\n", more).problems == [f"line 2: {NEWER}"]
    assert one("Event: X\nVersion: 2\nText: y\n", more).ok and one("Event: X\nVersion: 1\nText: y\n", more).ok
    assert one("Event: X\nVersion: two\nText: y\n", more).problems == ["line 2: Version: write 1, 2 or 3"]
    assert one("Event: X\n    Version: 2\nText: y\n", more).problems == \
        ["line 2: Version: write it at the start of its line"]


@pytest.mark.parametrize("more", [None, me.MoreSyntax], ids=["player file", "More Events"])
@pytest.mark.parametrize("version", ["²", "①", "٢", "２"], ids=["superscript", "circled", "arabic-indic", "fullwidth"])
def test_a_version_in_other_digits_is_a_problem_and_the_next_event_is_still_read(more, version):
    # "²".isdigit() is True but int("²") raises (as VF1's #313): only 0-9 are a version, and the next event is read
    events = ce.parse(f"Event: X\nVersion: {version}\nText: y\nEvent: Z\nVersion: 2\nText: w\n", "t.txt", more=more)
    assert [e.title for e in events] == ["X", "Z"]
    assert events[0].problems == ["line 2: Version: write 1, 2 or 3"]
    assert events[1].ok and events[1].version == 2


def test_a_player_event_with_the_new_lines_says_version_2():
    why = ("line 1: an event with Presentation: or If: starts with Version: 2 (older patchers then leave it out "
           "instead of misreading it)")
    assert one("Event: X\nText: y\nPresentation: other\n").problems == [why]
    assert one("Event: X\nText: y\nChoice: A\n    Outcome: 1\n    If: presentation available\n    Outcome: 1\n") \
        .problems == [why]
    assert one("Event: X\nText: y\nPresentation: other\n", me.MoreSyntax).ok        # More Events ship with the DLL


def test_the_compiled_header_is_the_lowest_version_that_holds_the_file():
    plain = ce.compile_events([one("Event: X\nText: y\nMoney: +5\n")])[0].decode()
    assert plain.startswith("VF2CE\t1\r\n")
    newer = ce.compile_events([one("Event: X\nText: y\nMoney: +5\n"), one(EVENT)])[0].decode()
    assert newer.startswith("VF2CE\t2\r\n")
    assert ce.FORMAT_LINE == "VF2CE\t1" and ce.FORMAT_LINE_2 == "VF2CE\t2"


def test_the_library_writes_version_2_when_it_is_needed():
    text = lib.write_event(one(EVENT)).text
    assert text.startswith("Event: A New Look\nVersion: 2\n")
    assert "Version:" not in lib.write_event(one("Event: X\nText: y\nMoney: +5\n")).text


def test_the_dll_reads_versions_1_and_2_and_refuses_a_newer_one_plainly():
    reader = DLL.split("static bool CeParseEvents(char *data, int limit, bool written, bool *newer) {", 1)[1] \
        .split("\n}\n", 1)[0]
    assert 'version = n == 2 && len[0] == 5 && strncmp(field[0], "VF2CE", 5) == 0 ? atoi(field[1]) : 0;' in reader
    assert "if (version > CE_FILE_VERSION) {" in reader and "*newer = true;" in reader
    assert "enum { CE_FILE_VERSION = 3 };" in DLL
    assert "(n == 6 && (version < 2 || outcome->condition != CE_IF_PRESENTATION))" in reader
    assert "(x->code == CE_PRESENTATION && version < 2)" in reader
    note = DLL.split("static void CeNotOffered(CeWide &w) {", 1)[1].split("\n}\n", 1)[0]
    assert f'TRW(L"{NEWER}")' in note
    assert 'b.Str("VF2CE\\t"); b.Int(version); b.End();' in WRITER and "static int CeNeededVersion(" in WRITER


# ===================================================================== in a process built from b200customevents.cpp
STAND_IN = r'''
#include <windows.h>
static int gCalls, gSlot = -1, gOn = -1, gNow;
// STAND_IN_WRITE_FAILS: its file cannot be written (b200gender.cpp SetPresentation returns 0, nothing changes)
extern "C" __declspec(dllexport) int __cdecl B200Gender_SetPresentation(int slot, int on) {
    ++gCalls; gSlot = slot; gOn = on;
    if (GetEnvironmentVariableA("STAND_IN_WRITE_FAILS", 0, 0)) return 0;
    gNow = on;
    return 1;
}
// STAND_IN_NOT_STARTED: loaded, its exports there, but its Startup failed (b200gender.cpp: -1 until gInstalled)
extern "C" __declspec(dllexport) int __cdecl B200Gender_Presentation(int slot) {
    if (GetEnvironmentVariableA("STAND_IN_NOT_STARTED", 0, 0)) return -1;
    return slot == 5 ? gNow : -1;
}
extern "C" __declspec(dllexport) int __cdecl T_Calls(int *slot, int *on) { *slot = gSlot; *on = gOn; return gCalls; }
'''

HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[8192]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static int __cdecl TestPeople(int *slots, int) { slots[0] = 5; return 1; }
static const char *__cdecl TestName(int) { return "Ann"; }
static void __cdecl TestEffect(int code, int amount, int slot) { printf("host|%d|%d|%d\n", code, amount, slot); }
typedef int (__cdecl *CallsFn)(int *, int *);
static HMODULE gStand;
static void Calls() {
    int slot = -1, on = -1, n = gStand ? ((CallsFn)GetProcAddress(gStand, "T_Calls"))(&slot, &on) : 0;
    printf("calls|%d|%d|%d\n", n, slot, on);
}
static void PutLine(const char *s) {          // one output line: each line break shown as " / "
    for (; *s; ++s) if (*s == '\n') printf(" / "); else putchar(*s);
}
// The game's popup (VF2CustomEventsPopup): what it is given, and the button gPick pressed.
static int gPick;
static int TestPopup(const VF2CustomEventsPopup *p) {
    printf("popup|");
    if (p->choices) { PutLine(p->labels[gPick]); printf("|"); PutLine(p->results[gPick]); }
    else PutLine(p->text);
    printf("\n");
    return p->choices ? gPick : 0;
}
// A whole event played (PlayCustomPages), button `pick` pressed, with its Family History lines.
static void PlayEvent(const CeEvent &ev, int pick) {
    gTestGamePopup = TestPopup;
    gPick = pick;
    CeLogReset();
    gCeLogging = true;
    PlayCustomPages(ev, 5, false);
    gCeLogging = false;
    printf("history|");
    PutLine(gCeLog);
    printf("\n");
    gTestGamePopup = 0;
}
// One outcome as the popup shows it (drawn before the click), then made as a picked choice is (CeApplyAll), with
// its Family History lines.
static void Play(int on, int person) {
    CeEffect fx[1] = { { CE_PRESENTATION, on, 0, 0 } };
    CeOutcome o = { 1, -1, 1, (wchar_t *)L"", fx, 0 };
    CeDrawn drawn;
    wchar_t *text = CeResultText(o, L"", person, true, drawn);
    printf("shown|"); Put(text ? text : L""); printf("\n");
    free(text);
    Calls();
    gCeLogging = true;
    CeLogReset();
    CeApplyAll(drawn.fx, drawn.count, person);
    gCeLogging = false;
    printf("log|%s", gCeLog);
    Calls();
}
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    static VF2CustomEventsHost host = { 1, 0, 0, TestPeople, TestName, TestEffect };
    gHost = &host;
    gStand = argc > 1 ? LoadLibraryW(argv[1]) : 0;   // the test's stand-in vf2gender_b200.dll, or none
    printf("loaded|%d\n", gStand ? 1 : 0);
    printf("available|%d|%d|%d\n", CePresentationReady(5) ? 1 : 0, CeConditionHolds(CE_IF_PRESENTATION, 5) ? 1 : 0,
           MeConditionHolds(CE_IF_PRESENTATION, 5) ? 1 : 0);
    LoadCustomEvents();                                  // "Custom Events.dat" beside the harness
    printf("events|%d\n", gCustomEventCount);
    if (!gCustomEventCount) {
        CeWide note;
        CeNotOffered(note);
        printf("note|");
        Put(note.p ? note.p : L"");
        printf("\n");
        return 0;
    }
    const CeChoice &c = gCustomEvents[0].pages[0].choices[0];
    for (int o = 0; o < c.outcomeCount; ++o) {
        printf("outcome|%d|%d", c.outcomes[o].weight, c.outcomes[o].condition);
        for (int k = 0; k < c.outcomes[o].effectCount; ++k)
            printf("|%d:%d", c.outcomes[o].effects[k].code, c.outcomes[o].effects[k].a);
        printf("\n");
    }
    int first = 0;
    for (int k = 0; k < 400; ++k) if (CeRollOutcome(c, 5) == 0) ++first;
    printf("rolled first|%d of 400\n", first);
    Play(1, 5);
    Play(0, 5);
    Play(1, -1);                    // nobody: never made
    gContentFilters = CE_FILTER_F27;
    printf("kept out|%d\n", (CeEventFilters(gCustomEvents[0]) & gContentFilters) ? 1 : 0);
    {
        CeWide note;                                 // the library's note names F27, never the sickness (Codex on #765)
        CeNotOffered(note);
        printf("not offered|");
        Put(note.p ? note.p : L"");
        printf("\n");
    }
    gContentFilters = 0;
    PlayEvent(gCustomEvents[0], 1);                    // Change Back: Presentation: own
    if (!CePresentationReady(5)) {                     // both outcomes If:, and it is not true: neither can come
        gCustomEvents[0].pages[0].choices[0].outcomes[1].condition = CE_IF_PRESENTATION;
        PlayEvent(gCustomEvents[0], 0);
    }
    return 0;
}
'''


def _build(tmp: Path, name: str, source: str, dll: bool) -> Path:
    src = tmp / f"{name}.cpp"
    src.write_text(source, encoding="utf-8")
    out = tmp / (name + (".dll" if dll else ".exe"))
    bat = tmp / f"build_{name}.bat"
    test = "" if dll else "/DB200CUSTOMEVENTS_TEST "
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX {test}{"/LD " if dll else ""}/utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{out}" /link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return out


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("presentation")
    exe = _build(tmp, "presentation", HARNESS.replace("@SOURCE@", DLL_SOURCE.as_posix()), False)
    stand = tmp / "stand-in"
    stand.mkdir()
    dll = _build(stand, "vf2gender_b200", STAND_IN, True)
    data, _ = ce.compile_events([one(EVENT.replace("Outcome: 1\n    If:", "Outcome: 1000\n    If:"))])
    (tmp / ce.COMPILED_NAME).write_bytes(data)
    return exe, dll


def _run(built, *extra) -> list[str]:
    run = subprocess.run([str(built[0]), *map(str, extra)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return run.stdout.decode("utf-8").splitlines()


def test_without_the_gender_dll_the_outcome_is_left_out_and_the_change_is_not_made(built):
    out = _run(built)
    assert out[:2] == ["loaded|0", "available|0|0|0"]
    assert out[2:5] == ["events|1", "outcome|1000|5|21:1|4:10", "outcome|1|0"]     # the reader read the If:
    assert out[5] == "rolled first|0 of 400"                                       # never drawn: the other comes
    refused = [f"shown|{REFUSED}", "calls|0|-1|-1", f"log|Effect: {REFUSED}", f"Why: {NOT_RUNNING}", "calls|0|-1|-1"]
    assert out[6:] == refused * 3 + ["kept out|1"] + NOT_OFFERED + NOT_MADE_PLAYED
    assert not any(line.startswith("host|") for line in out)                       # never the executable's


def test_with_the_gender_dll_its_writer_is_called_once_for_each_change(built):
    out = _run(built, built[1])
    assert out[:2] == ["loaded|1", "available|1|1|1"]
    assert out[2:5] == ["events|1", "outcome|1000|5|21:1|4:10", "outcome|1|0"]
    assert 390 <= int(re.match(r"rolled first\|(\d+) of 400", out[5]).group(1)) <= 400   # 1000 to 1
    assert out[6:] == [
        "shown|{name} now dresses in the other style.", "calls|0|-1|-1",               # shown first, made on the click
        "log|Effect: {name} now dresses in the other style.", "calls|1|5|1",
        "shown|{name} is back to their own style.", "calls|1|5|1",
        "log|Effect: {name} is back to their own style.", "calls|2|5|0",
        f"shown|{REFUSED}", "calls|2|5|0", f"log|Effect: {REFUSED}", f"Why: {NOT_RUNNING}", "calls|2|5|0",  # nobody
        "kept out|1", *NOT_OFFERED,
        # one popup: its result written before the click, as it can be made then; made on the click
        "popup|Change Back|Ann is back to their own style.",
        "history|Effect: {name} is back to their own style. / "]
    assert not any(line.startswith("host|") for line in out)

# Played whole when the change cannot be made: one popup, which says so before the click, and the Family History says
# why; and a choice whose every outcome has an If: that is not true says "(no effect)" and the Family History says why
# (the review, 2026-12-14).
NOT_MADE_PLAYED = [
    "popup|Change Back|The change to Ann's style could not be made.",
    f"history|Effect: {REFUSED} / Why: {NOT_RUNNING} / ",
    "popup|Try the New Look|(no effect)",
    "history|Effect: No outcome of this answer could come. / Effect: (no effect) / "]


def test_loaded_but_not_started_is_not_available(built, monkeypatch):
    # vf2gender_b200.dll is loaded and exports its writer, but its Startup failed
    monkeypatch.setenv("STAND_IN_NOT_STARTED", "1")
    out = _run(built, built[1])
    assert out[:2] == ["loaded|1", "available|0|0|0"]
    assert out[5] == "rolled first|0 of 400"                                       # the other outcome comes
    refused = [f"shown|{REFUSED}", "calls|0|-1|-1", f"log|Effect: {REFUSED}", f"Why: {NOT_RUNNING}", "calls|0|-1|-1"]
    assert out[6:] == refused * 3 + ["kept out|1"] + NOT_OFFERED + NOT_MADE_PLAYED


def test_a_change_whose_file_write_fails_is_one_popup_and_the_family_history_says_so(built, monkeypatch):
    # the owner (2026-12-14): one popup only. Its line was written before the click, as the change could be made
    # then; the file write fails as it is made, and the Family History says what really happened, and why.
    monkeypatch.setenv("STAND_IN_WRITE_FAILS", "1")
    out = _run(built, built[1])
    assert out[:2] == ["loaded|1", "available|1|1|1"]
    assert out[6:] == [
        "shown|{name} now dresses in the other style.", "calls|0|-1|-1",
        f"log|Effect: {REFUSED}", f"Why: {NOT_WRITTEN}", "calls|1|5|1",
        "shown|{name} is back to their own style.", "calls|1|5|1",
        f"log|Effect: {REFUSED}", f"Why: {NOT_WRITTEN}", "calls|2|5|0",
        f"shown|{REFUSED}", "calls|2|5|0", f"log|Effect: {REFUSED}", f"Why: {NOT_RUNNING}", "calls|2|5|0",
        "kept out|1", *NOT_OFFERED,
        "popup|Change Back|Ann is back to their own style.",                    # one popup
        f"history|Effect: {REFUSED} / Why: {NOT_WRITTEN} / "]


def test_a_newer_compiled_file_is_refused_with_the_plain_message(built, tmp_path):
    exe = tmp_path / built[0].name
    exe.write_bytes(built[0].read_bytes())
    (tmp_path / ce.COMPILED_NAME).write_bytes(b"VF2CE\t4\r\nE\tX\t0\t1\r\nP\ty\t0\r\n")
    run = subprocess.run([str(exe)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.decode("utf-8").splitlines()[2:] == [
        "events|0", "note|Not offered:", "Custom Events.dat: This event file was written by a newer patcher; update to "
        "use it."]
