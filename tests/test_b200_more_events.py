"""More Events for the B200 executable: the owner's new Random Events (src/vf2_more_events.py), built into the Custom
Events DLL (runtime/native/b200customevents) and offered at natural Random Events and by Pick an Event. Nothing here
starts the game; there is no live test.

* always: the list (84 written events, all valid, 30 Email and 54 Popup, 17 of them in the two packs, and the 3 mixers; the draft's names turned into placeholders), the generated
  table is up to date and every text in it is in the patch-strings scan; the executable's host struct matches the
  DLL's field for field; both natural calls are retargeted to helpers that fall back to the game's own call; Pick an
  Event offers the added events after the game's own; the effects call the game's own routines; the history DLL's
  export; the exporter's row and the patcher's "More Events.ini";
* with Visual Studio (VF2_VCVARS32): the DLL's own source, built into a harness with a stand-in host, plays the events
  without windows: the replacement chance (30 by default, the ini's ReplacePercent 0..100: about that many in 100
  over many rolls), the same kind only, the Who: ages and the Needs:, the
  If: conditions, "everyone else", every placeholder (and the Last Names' last name), the Content Filters, Pick an
  Event's lines, the achievements count and the Family History record of each event played.
"""
from __future__ import annotations

import argparse
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(ROOT / "runtime" / "tools"))

import vf2_custom_events as ce  # noqa: E402
import vf2_more_events as me  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8")
INC = ROOT / me.NATIVE_INC
HISTORY = (ROOT / "runtime" / "native" / "b200history" / "b200history.cpp").read_text(encoding="utf-8")


def gen_text() -> str:
    return (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")


def gen_block() -> str:
    gen = gen_text()
    return gen.split('special_upgrade_helper_cpp = r"""', 1)[1].split('""".lstrip()', 1)[0]


def func(text: str, head: str) -> str:
    return text.split(head, 1)[1].split("\n}\n", 1)[0]


# ===================================================================== the list
def test_the_list_is_the_drafts_and_all_build_in_virtual_families_2():
    events = me.events_for("VF2")
    assert len(me.all_events()) == len(events) == 95
    assert all(ev.ok for ev in events), [(ev.title, ev.problems) for ev in events if not ev.ok]
    assert sorted(ev.more.id for ev in events) == [f"E{i:02d}" for i in range(1, 31)] + [f"P{i:02d}" for i in range(1, 66)]
    assert [ev.more.kind for ev in events].count("email") == 30
    assert [(m.title, m.kind) for m in me.mixers_for("VF2")] == [
        ("The Family Trip", "popup"), ("Milestone", "popup"), ("Good News From School / Work", "email")]
    assert me.GAME == "VF2" and me.ce is ce
    # the owner, 2026-12-05: "Slider, 50% in OD" -- 30 by default, 50 in Owner's Defaults, 0..100 in steps of 5
    assert (me.REPLACE_PERCENT_DEFAULT, me.REPLACE_PERCENT_OWNERS_DEFAULT) == (30, 50)
    assert (me.REPLACE_PERCENT_STEP, me.REPLACE_PERCENT_MAX, me.REPLACE_KEY) == (5, 100, "ReplacePercent")
    assert not hasattr(me, "REPLACE_PERCENT_LOW") and not hasattr(me, "REPLACE_PERCENT_HIGH")
    # the weather needs stay in Virtual Families 2 (Virtual Families 1 has no weather)
    needs = {ev.title: me.needs_for(ev) for ev in events}
    assert needs["Snow Day"] == ("snow",) and needs["Rainy Day Puddles"] == ("rain or storm",)
    assert needs["Weather Gadget"] == ("normal or sunny",) and needs["Movie Night"] == ("tv",)


PACK_EVENTS = {   # the owner's items #10 and #27 (2026-12-14): the family-friendly packs, in the list's order
    "families": ["P40", "E29", "P51", "P52", "P53", "E30", "P54", "P55", "P56", "P57", "P58"],
    "names": ["P41", "P42", "P43", "P44", "P45", "P46", "P47", "P48", "P49", "P50", "P59", "P60", "P61", "P62",
              "P63", "P64", "P65"],
}


def test_the_packs_are_named_in_one_place_and_count_as_one_slot_each():
    # each pack event says its pack; PACKS names each pack and the row that turns it on: Family Event Packs (the
    # owner, Q62 of 2026-12-14: "the packs get their own row like VV's")
    import export_offline_patch_bundle as exporter
    assert {k: v[1] for k, v in me.PACKS.items()} == {"families": "family_event_packs", "names": "family_event_packs"}
    assert me.PACKS_SETTING == "family_event_packs" and me.PACKS_KEY == "FamilyEventPacks"
    assert {s["id"] for s in exporter.SETTINGS} >= {row for _, row in me.PACKS.values()}
    assert {pack: [ev.more.id for ev in me.pack_events(pack, "VF2")] for pack in me.PACKS} == PACK_EVENTS
    packed = [ev.more.id for ev in me.events_for("VF2") if ev.more.pack]
    assert sorted(packed) == sorted(sum(PACK_EVENTS.values(), []))
    # the natural draw's slots: a pack's events of one kind are one slot, everything else one each
    slots = {kind: me.draw_slots(kind, "VF2") for kind in ("email", "popup")}
    assert ("P40", "P51", "P52", "P53", "P54", "P55", "P56", "P57", "P58") in slots["popup"]
    assert ("E29", "E30") in slots["email"]
    assert tuple(f"P{i}" for i in [*range(41, 51), *range(59, 66)]) in slots["popup"]
    assert ("M03",) in slots["email"] and ("M01",) in slots["popup"]
    every = [i for kind in slots for slot in slots[kind] for i in slot]
    assert sorted(every) == sorted([ev.more.id for ev in me.events_for("VF2")] + ["M01", "M02", "M03"])
    assert sum(len(s) for s in slots.values()) == len(me.events_for("VF2")) + 3 - 25   # each pack: 1 slot a kind
    # a pack the list does not know is refused, and a player's own file never reads Pack:
    bad = ce.parse("Event: A\nId: P90\nGames: VF2\nKind: Popup\nWho: adult\nPack: robots\nText: x\n", "More",
                   more=me.MoreSyntax)
    assert any("Pack: write families, names" in p for p in bad[0].problems)
    own = ce.parse("Event: A\nText: x\nPack: names\n", "t.txt")
    assert own[0].more is None and any("unknown line Pack:" in p for p in own[0].problems)


COUPLE_EVENTS = {   # plan step 5 (the owner's items #10 and #27): who each couple event is about (title, Who, Needs)
    "P55": ("A Close Friend", "adult", ("single",)),                                   # VV anrel04_same_sex_crush
    "P56": ("Still Sweethearts", "elder", ("a same-sex spouse at home",)),             # VV anrel26_two_elders
    "P57": ("Renewing Their Vows", "adult", ("a same-sex spouse at home",)),           # VV blf36_blessing_two
    "P58": ("Family Day at School", "adult", ("their child 5+", "a same-sex spouse at home")),   # VF only (Q7)
}


def _effects(ev) -> list[list[tuple[str, int, int]]]:
    return [[(f.kind, f.a, f.target) for f in o.effects] for c in ev.pages[0].choices for o in c.outcomes]


def test_the_couple_events_need_who_they_are_about_and_name_the_spouse():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: (by_id[eid].title, by_id[eid].more.who, by_id[eid].more.needs) for eid in COUPLE_EVENTS} == \
        COUPLE_EVENTS
    assert {by_id[eid].more.pack for eid in COUPLE_EVENTS} == {"families"}
    assert {by_id[eid].more.games for eid in COUPLE_EVENTS} == {("VF1", "VF2")}
    # Happy Without Romance is any single adult's: a relative asks when they will settle down
    assert (by_id["P51"].more.who, by_id["P51"].more.needs) == ("adult", ("single",))
    # the spouse is named ({spouse}), never "(Name)'s spouse"; only an event whose person has one at home names them
    spouse_named = ["P50", "P56", "P57", "P58", "P63", "P64"]
    assert sorted(eid for eid, ev in by_id.items() if me.uses_spouse(ev)) == spouse_named
    for eid in spouse_named:
        assert not any(re.search(r"(?i)(?<![({])\bspouse\b", w) for w in me._event_words(by_id[eid])), eid
    # a crush is never on someone at home (the friend lives elsewhere), and never someone married's (single)
    crush = by_id["P55"]
    assert "a close friend" in crush.pages[0].text and "at home" not in " ".join(me._event_words(crush))
    assert [c.label for c in crush.pages[0].choices] == [
        "Tell the Friend", "Spend More Time Together", "Speak with a Trusted Relative", "Reflect Before Acting"]
    assert len([o for c in crush.pages[0].choices for o in c.outcomes]) == 8          # VV's 4 x 2, VF1's limit
    assert _effects(crush) == [[], [], [], [("happiness", 10, ce.TARGET_PERSON)], [], [], [], []]   # VV's B2
    # the two elders: VV's mood on both (A1, B1, C1) is the person's and everyone else's at home (the spouse's)
    both = [("happiness", 10, ce.TARGET_PERSON), ("happiness", 10, me.TARGET_OTHERS)]
    assert _effects(by_id["P56"]) == [both, [], both, [], both, [], [], []]
    # VV's two choices for the vow renewal, its fish a cake: everyone celebrates, and everyone eats far too much
    vows = by_id["P57"]
    assert [c.label for c in vows.pages[0].choices] == ["The Friend Says Yes at Once", "The Friend Asks What They'd Like"]
    party = [("happiness", 15, ce.TARGET_EVERYONE), ("food", -10, ce.TARGET_PERSON)]
    assert _effects(vows) == [party, party]
    assert "fish" not in " ".join(me._event_words(vows)) and "cake" in vows.pages[0].choices[1].outcomes[0].result
    # Family Day: the whole family is happy, whichever way the poster is made
    day = _effects(by_id["P58"])
    assert len(day) == 3 and day == [[("happiness", 10, ce.TARGET_EVERYONE)]] * 3


PRESENTATION_EVENTS = {   # plan step 7 (the owner's item #27; Q60, Q63): title, Who, Needs, and VV's event
    "P59": ("The Clothes That Felt Right", "teen or adult", ()),                # VV anrel36 (anrel13 merged in, Q6)
    "P60": ("A New Beginning at Seventeen", "teen 17+", ()),                    # VV anrel16
    "P61": ("A Different Look After All These Years", "elder", ()),             # VV anrel18
    "P62": ("The Person They Have Always Been", "adult", ("two people",)),      # VV anrel15
    "P63": ("Changing Together", "adult", ("a spouse at home",)),               # VV anrel20
    "P64": ("New to the Family, New Name", "adult", ("a spouse at home",)),     # VV anrel31 (no presentation)
}
# The outcomes that change the person's presentation: (choice, outcome), in the list's order
PRESENTATION_OUTCOMES = {"P59": [(0, 0)], "P60": [(1, 0)], "P61": [(0, 0), (0, 1)], "P62": [(1, 0)], "P63": [(0, 0)]}
PRONOUN = re.compile(r"(?i)\((?:he/she|his/her|him/her|himself/herself)\)")


def _has_presentation(o) -> bool:
    return any(x.kind == "presentation" for x in o.effects)


def test_the_presentation_events_change_only_the_look_and_name_the_person():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: (by_id[eid].title, by_id[eid].more.who, by_id[eid].more.needs) for eid in PRESENTATION_EVENTS} == \
        PRESENTATION_EVENTS
    assert {by_id[eid].more.pack for eid in PRESENTATION_EVENTS} == {"names"}
    assert {by_id[eid].more.games for eid in PRESENTATION_EVENTS} == {("VF1", "VF2")}
    assert {by_id[eid].more.kind for eid in PRESENTATION_EVENTS} == {"popup"}
    found = {ev.more.id: [(ci, oi) for ci, c in enumerate(ev.pages[0].choices) for oi, o in enumerate(c.outcomes)
                          if _has_presentation(o)] for ev in me.all_events()}
    assert {eid: where for eid, where in found.items() if where} == PRESENTATION_OUTCOMES
    # the other style only (the recorded sex never changes, Q60): Presentation: other, the event's person
    other = ("presentation", 1, ce.TARGET_PERSON)
    happy = ("happiness", 10, ce.TARGET_PERSON)
    both = [happy, ("happiness", 10, me.TARGET_OTHERS)]
    assert _effects(by_id["P59"]) == [[other, happy], [], [], [], [], [], [], []]
    assert _effects(by_id["P60"]) == [[happy], [], [other], [], [], [], [], []]
    assert _effects(by_id["P61"]) == [[other, happy], [other, happy], [], [], [], [], [], []]
    assert _effects(by_id["P62"]) == [[], [], [other, happy], [], both, [], [], []]
    assert _effects(by_id["P63"]) == [[other], [], [], [], both, [], [], []]
    assert _effects(by_id["P64"]) == [[happy], [], [], [], [happy], [], [happy], []]
    assert [c.label for c in by_id["P59"].pages[0].choices][0] == "Try the New Look"
    assert [c.label for c in by_id["P60"].pages[0].choices][1] == "Try a Look That Can Be Changed Back"
    # an event that can change (Name)'s look names (Name), never a pronoun: the game's pronouns follow the recorded
    # sex, and the look may be the other one (plan rule 7)
    for eid in PRESENTATION_OUTCOMES:
        words = " ".join(me._event_words(by_id[eid]))
        assert not PRONOUN.search(words), eid
    # nobody is renamed, and no romance in the seventeen-year-old's event
    assert not {x.kind for ev in me.all_events() for c in ev.pages[0].choices for o in c.outcomes
                for x in o.effects} & {"name", "rename", "sex", "sex_change"}
    assert not re.search(r"(?i)\b(date|dating|crush|romance|romantic|sweetheart|kiss)", " ".join(
        me._event_words(by_id["P60"])))
    # Changing Together is the couple's playful afternoon (VV's A1), with (Spouse) naming the other
    assert "playful afternoon" in by_id["P63"].pages[0].choices[0].outcomes[0].result
    assert me.uses_spouse(by_id["P63"]) and me.uses_spouse(by_id["P64"])


def test_every_presentation_outcome_has_an_if_fallback_in_its_choice():
    native = {eid: conds for conds, eid in re.findall(
        r'^    \{ TRN\(L"[^"]*"\), \d, -?\d+, -?\d+, 0x[0-9A-F]+u, 0x[0-9A-F]+u, \{ [^}]* \}, \{ ([^}]*) \}, '
        r'.*// (\w\d\d)$', INC.read_text(encoding="utf-8"), re.M)}
    vf2 = {ev.more.id for ev in me.events_for("VF2")}
    seen = 0
    for ev in me.all_events():
        outcomes = [o for c in ev.pages[0].choices for o in c.outcomes]
        assert len(outcomes) <= 8, ev.more.id              # the shared text: Virtual Families 1 holds 8 an event
        for c in ev.pages[0].choices:
            shown = [o for o in c.outcomes if _has_presentation(o)]
            for o in shown:
                seen += 1
                # drawn only while Change Sex and Gender Presentation is installed and started (the If:), and
                # Content Filter F27 drops it
                assert o.conditions == ["presentation available"], (ev.more.id, c.label)
                assert "F27" in ce.outcome_tags(o), (ev.more.id, c.label)
            if shown:
                # another outcome of the same choice comes without it: no If:, no presentation, no F27
                fallback = [o for o in c.outcomes if not o.conditions and not _has_presentation(o)]
                assert fallback and all("F27" not in ce.outcome_tags(o) for o in fallback), (ev.more.id, c.label)
            assert all(_has_presentation(o) for o in c.outcomes if o.conditions == ["presentation available"]), \
                (ev.more.id, c.label)
        if ev.more.id in vf2:   # the table's If: codes, 5 (presentation available) on each presentation outcome
            want = [str(me.CONDITIONS[o.conditions[0]]) if o.conditions else "0" for o in outcomes]
            assert native[ev.more.id].split(", ") == want, ev.more.id
            assert all(code == "5" for code, o in zip(want, outcomes) if _has_presentation(o)), ev.more.id
    assert seen == 6


def test_the_extra_lines_are_refused_in_a_players_own_file():
    # a player's Custom Events file never reads More Events' lines
    ev = ce.parse("Event: A\nText: x\nWho: adult\nMoney: +5\n", "t.txt")
    assert ev[0].more is None and any("unknown line Who:" in p for p in ev[0].problems)
    bad = ce.parse("Event: A\nId: E01\nGames: VF2\nKind: Email\nWho: robot\nText: x\n", "More", more=me.MoreSyntax)
    assert any("Who: write" in p for p in bad[0].problems)


def test_every_draft_name_is_a_placeholder_and_no_text_is_left_with_one():
    events = me.events_for("VF2")
    texts = []
    for ev in events:
        page = ev.pages[0]
        texts.append(me.with_placeholders(page.text))
        for c in page.choices:
            texts.append(me.with_placeholders(c.label))
            texts.extend(me.with_placeholders(o.result) for o in c.outcomes)
    joined = "\n".join(texts)
    for draft in me.PLACEHOLDERS:
        assert draft not in joined
    assert set(re.findall(r"\{\w+\}", joined)) <= set(me.PLACEHOLDERS.values())
    assert "{family}" in joined and "{Him}" in joined


def test_the_dlls_table_is_up_to_date_and_every_text_is_in_the_patch_strings():
    import gen_vf2_patch_strings as ps
    assert INC.read_text(encoding="utf-8") == me.native_table()
    marked = {r["english"] for r in ps.marked_texts()}
    for ev in me.events_for("VF2"):
        assert ev.title in marked
        page = ev.pages[0]
        assert me.with_placeholders(page.text) in marked
        for c in page.choices:
            for words in [c.label] + [o.result for o in c.outcomes]:
                if words:
                    assert me.with_placeholders(words) in marked, words
    for word in ("he", "she", "He", "She", "his", "her", "His", "Her", "him", "Him", "himself", "herself",
                 "Email Event", "Popup Event"):
        assert word in marked
    # More Events 2's mixers: every pool line, the titles and the trip's own words
    lines = [me.with_placeholders(line) for line in me.mixer_lines()]
    assert len(lines) > 100
    missing = [line for line in lines if line not in marked]
    assert missing == [], missing[:5]
    for words in ("The Family Trip", "Milestone", "Good News From School / Work", "Maybe Next Year",
                  "Go on the Trip ($%d)", "(no effect)"):
        assert words in marked, words
    # the mixers' printf templates are listed as formats, so a translation's plain '%' is escaped (Codex on #582)
    fmt = {r["english"]: r["is_format"] for r in ps.marked_texts()}
    for form in ("Go on the Trip ($%d)", "The family is thinking about a getaway: %ls.",
                 "Subject: %ls\n\n{name} %ls.\n\n%ls"):
        assert fmt[form] is True, form
    # Science Fair Ribbon's ants: the creepy-crawlies filter keeps it out (Codex on #582)
    assert next(ev for ev in me.events_for("VF2") if ev.title == "Science Fair Ribbon").content == ["F26"]


# ===================================================================== the DLL's source
def struct_fields(text: str) -> list[str]:
    body = text.split("struct VF2CustomEventsHost {", 1)[1].split("};", 1)[0]
    return [re.sub(r"\s+", " ", line.split("//")[0]).strip() for line in body.splitlines() if line.split("//")[0].strip()]



# Random Events Scale With Money (the owner's Q55; the main PC on VF1 #318 and VF2 #776, 2026-12-15): a More Event's
# money is scaled, except where its WORDS fix the amount -- a price its button names ("Buy Ice Cream for Everyone
# ($15)") or a small amount its text, button or result names (a coin, a tip, pocket change, a few dollars...), an
# event with no choice included. Each (event, choice, outcome) that keeps its amount, and the words that say so.
KEPT = {("P01", 0, 0), ("P20", 1, 0), ("P27", 0, 0),          # the button names the price
        ("P19", 0, 0), ("E02", 0, 0), ("E04", 0, 0), ("E07", 0, 0),
        ("P36", 0, 1)}                                         # its result: "went out for ice cream anyway"
SMALL = {"P19": "a coin under the pillow", "E02": "a small thank-you", "E04": "your loose change",
         "E07": "we forgive every late fee"}


def _table_rows():
    """The ids of gMoreEvents' rows, in order (b200moreevents_data.inc), with each row's text."""
    table = INC.read_text(encoding="utf-8").split("static const MeInfo gMoreEvents[ME_COUNT] = {", 1)[1]
    table = table.split("\n};", 1)[0]
    return [(m.group(2), m.group(1)) for m in re.finditer(r"^    (\{ .*\}),   // ([EP]\d\d)$", table, re.M)]


def test_an_amount_the_words_name_or_call_small_is_never_scaled():
    events = {ev.more.id: ev for ev in me.events_for("VF2")}
    kept = {(ev.more.id, c_i, o_i) for ev in events.values() for c_i, c in enumerate(ev.pages[0].choices)
            for o_i, o in enumerate(c.outcomes) if me.keeps_its_amount(ev.pages[0], c, o)}
    assert kept == KEPT
    for eid, words in SMALL.items():
        assert words in events[eid].pages[0].text and me.names_a_small_amount(events[eid].pages[0].text), eid
    for words in ("a tip", "some pocket change", "a few dollars", "two coins", "$5", "went out for ice cream anyway",
                  "an ice-cream cone"):
        assert me.names_a_small_amount(words), words
    for words in ("Help Set It Up", "Go Out to Dinner", "Tidy Town Award", "Enjoy the Free Watering"):
        assert not me.names_a_small_amount(words), words
    # The Big Game's loss is its result's ice cream (the main PC, 2026-12-15); Anniversary Dinner's dinner out stays
    # scaled: neither its text nor its button names a small amount
    big = events["P36"].pages[0].choices[0].outcomes[1]
    assert "ice cream" in big.result and me.names_a_small_amount(big.result)
    dinner = events["P33"].pages[0]
    assert not any(me.names_a_small_amount(w) for w in [dinner.text] + [c.label for c in dinner.choices])
    # the table marks them: bit k of the row's last value is outcome k, in choice order (as outcomeFilters)
    rows = _table_rows()
    assert len(rows) == len(events)
    for eid, row in rows:
        mask = int(re.search(r", (0x[0-9A-F]+)u \}$", row).group(1), 16)
        outs = [(c_i, o_i) for c_i, c in enumerate(events[eid].pages[0].choices) for o_i in range(len(c.outcomes))]
        assert mask == sum(1 << k for k, (c_i, o_i) in enumerate(outs) if (eid, c_i, o_i) in KEPT), eid
    assert "unsigned kept;" in DLL.split("struct MeInfo {", 1)[1].split("};", 1)[0]
    # MePlay draws each choice's outcome with it, so the line and the money made agree
    play = func(DLL, "static int MePlay(int index, int person) {")
    # a choice with no outcome left shows "(no effect)" (kCeNoOutcome), which has no amount to keep
    assert play.index("gMeKeptAmount = outcome[k] >= 0 && MeKeepsItsAmount(m, k, outcome[k]);") < \
        play.index("CeResultText(o,") < \
        play.index("gMeKeptAmount = false;")
    scaled = func(DLL, "static int MeMoneyScaled(int amount) {")
    assert "if (gMeKeptAmount) return amount;" in scaled
    # whether the family can pay: each loss as it will be made (VF1's MeCostNow), kept or grown
    cost = func(DLL, "static int MeCost(const MeInfo &m) {")
    assert "bool named = MeKeepsItsAmount(m, c, o);" in cost and "named ? -least : -MeMoneyGrown(least)" in cost

def test_the_host_is_version_3_in_both_and_a_version_1_executable_gets_no_more_events():
    assert struct_fields(gen_block()) == struct_fields(DLL)
    assert struct_fields(DLL)[-3:] == ["int (__cdecl *query)(int what, int slot);",
                                       "const char *(__cdecl *familyName)();",
                                       "int (__cdecl *popup)(const VF2CustomEventsPopup *popup);"]
    host = gen_block().split("static VF2CustomEventsHost gVF2CustomEventsHost = {", 1)[1].split("};", 1)[0]
    assert host.split()[0] == "3," and "VF2CustomEventsQuery, VF2CustomEventsFamilyName, VF2CustomEventsPopupShow" in host
    assert "if (host->version >= 3 && !host->popup) return 0;" in DLL
    read = func(DLL, "static void ReadMoreEvents() {")
    assert "gHost->version < 2" in read and 'L"More Events.ini"' in read
    assert 'GetPrivateProfileIntW(L"MoreEvents", L"EveryEventCanHappen", 0, ini) == 1' in DLL
    # the replacement chance: back to the default first, then the ini's ReplacePercent kept to 0..100
    assert read.index("gMeReplacePercent = ME_REPLACE_DEFAULT;") < read.index("gHost->version < 2")
    assert ('GetPrivateProfileIntW(L"MoreEvents", L"ReplacePercent", ME_REPLACE_DEFAULT, path)' in read)
    assert "gMeReplacePercent = percent < 0 ? 0 : percent > 100 ? 100 : percent;" in read


def test_the_table_holds_the_default_chance_and_no_share():
    inc = INC.read_text(encoding="utf-8")
    assert "enum { ME_COUNT = 95, ME_REPLACE_DEFAULT = 30 };" in inc
    assert "ME_REPLACE_LOW" not in inc + DLL and "ME_REPLACE_HIGH" not in inc + DLL
    assert "static int gMeReplacePercent = ME_REPLACE_DEFAULT;" in DLL


def test_the_table_marks_each_pack_event_and_the_dll_keeps_them_out_without_the_row():
    """Family Event Packs (the owner, Q62 of 2026-12-14): the pack events are built into the DLL with the rest, each
    marked in the table; the DLL reads FamilyEventPacks=1 from More Events.ini and, without it, keeps every marked event
    out the way a ticked Content Filter keeps one out (MeKeptOut): never drawn, never listed by Pick an Event, never
    played from a pick kept from before."""
    marks = {i: int(m) for m, i in re.findall(r"gMeP\d+, ([01]), 0x[0-9A-F]+u \},\s+// ([EP]\d\d)$",
                                              INC.read_text(encoding="utf-8"), re.M)}
    assert len(marks) == len(me.events_for("VF2"))
    assert {i for i, m in marks.items() if m} == {ev.more.id for ev in me.events_for("VF2") if ev.more.pack}
    assert "int pack;" in DLL.split("struct MeInfo {", 1)[1].split("};", 1)[0]
    read = func(DLL, "static void ReadMoreEvents() {")
    assert read.index("gMePacksOn = gMeCustomNatural = false;") < read.index("gHost->version < 2")
    assert 'gMePacksOn = GetPrivateProfileIntW(L"MoreEvents", L"FamilyEventPacks", 0, path) == 1;' in read
    kept = func(DLL, "static bool MeKeptOut(const MeInfo &m) {")
    assert kept.splitlines()[1].split("//")[0].strip() == "if (m.pack && !gMePacksOn) return true;"
    # every way in asks MeKeptOut: the draw (MeCanHappen), Pick an Event's list and a kept pick (MoreCan)
    assert "MeKeptOut(m)" in func(DLL, "static int MeCanHappen(const MeInfo &m) {")
    assert "!MeKeptOut(gMoreEvents[i])" in func(DLL, "static void MeListBuild() {")
    assert "MeKeptOut(gMoreEvents[index])" in func(DLL, 'extern "C" __declspec(dllexport) int __cdecl '
                                                        'B200CustomEvents_MoreCan(int index) {')


def test_the_replacement_chance_is_kept_on_its_steps():
    rp = me.replace_percent
    assert [rp(v) for v in (0, 5, 30, 50, 100)] == [0, 5, 30, 50, 100]
    assert [rp(v) for v in (-10, 101, 1e9, float("inf"), float("-inf"))] == [0, 100, 100, 100, 0]
    assert [rp(v) for v in (42, 42.5, 43, 2, 2.5, 97.5)] == [40, 45, 45, 0, 5, 100]
    assert [rp(v) for v in ("50", " 50% ", "35", "abc", "", None, True, float("nan"))] == [50, 50, 35, 30, 30, 30, 30,
                                                                                           30]


def test_only_the_natural_draw_reads_the_chance():
    # Pick an Event (MorePlay), Roll the Dice (the game's own FireEvent) and Custom Events (Play) never roll it
    heads = [h for h in DLL.splitlines() if h.startswith('extern "C" __declspec(dllexport)')]
    readers = [h for h in heads if "gMeReplacePercent" in func(DLL, h)]
    assert readers == ['extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Natural(int kind) {']
    assert any("B200CustomEvents_MorePlay(" in h for h in heads)


def test_the_dll_rolls_with_its_own_numbers_only():
    natural = func(DLL, 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Natural(int kind) {')
    assert "if ((int)CeRandom(100) >= gMeReplacePercent) return 0;" in natural
    assert natural.index("!gMoreOn") < natural.index("CeRandom(100) >= gMeReplacePercent")
    assert "MeKind(i) != kind" in natural and "CeRandom((unsigned)n + custom)" in natural   # the mixers and the player's own too
    assert "rand(" not in DLL.replace("CeRandom(", "").replace("rand()", "")   # the comments' "rand()" only
    assert "GetRandom" not in DLL


# ===================================================================== the executable (the generator)
def test_both_natural_calls_go_through_helpers_that_fall_back_to_the_games_own():
    gen = gen_text()
    patch = func(gen, "def patch_more_events_callsites(manifest):")
    assert "MORE_EVENTS_UPDATE_SCENE" in patch and "len(found) != 1" in patch and "0xE8" in patch
    assert 'MORE_EVENTS_FIRE_EVENT_HELPER = "@VF2MoreEventsFireEvent@16"' in gen
    assert 'MORE_EVENTS_FIRE_EMAIL_EVENT_HELPER = "@VF2MoreEventsFireEmailEvent@12"' in gen
    assert "    patch_more_events_callsites(manifest)\n" in gen.replace("\r\n", "\n")
    block = gen_block()
    popup = func(block, 'extern "C" bool __fastcall VF2MoreEventsFireEvent(void *events, void *, void *scene, bool test) {')
    assert "if (!test) {" in popup and "int played = VF2MoreEventsNatural(2);" in popup
    assert "gVF2EventScene = scene;" in popup and "if (played) return true;" in popup
    assert "&VF2PickEventFireEventSymbol)(events, 0, scene, test);" in popup
    email = func(block, 'extern "C" bool __fastcall VF2MoreEventsFireEmailEvent(void *events, void *, void *scene) {')
    assert "int played = VF2MoreEventsNatural(1);" in email and "if (played) return true;" in email
    assert "&VF2PickEventFireEmailEventSymbol)(events, 0, scene);" in email
    # a picked Email Event waiting for this family is the opened e-mail first
    assert email.index("int waiting = VF2PendingFind(true);") < email.index("VF2MoreEventsNatural(1)")
    assert 'EVENTS_DELIVER_PENDING_HELPER = "@VF2EventsDeliverPending@8"' in gen
    # Pick an Event and Roll the Dice call the game's own FireEvent, never the helpers
    assert "VF2MoreEventsFireEvent(" not in func(block, "static bool VF2PickEventFire(void *scene, int index, bool force = false) {")


def test_pick_an_event_offers_the_added_events_after_the_games_own():
    pick = func(gen_block(), 'extern "C" void __cdecl VF2PurchasePickEvent() {')
    # one Windows dialog lists them all (2026-12-08): the game's own first, then More Events'
    assert "int added = VF2MoreEventsCount();" in pick
    assert "for (int i = 1; i < stockEnd + added && list.count < kVF2PickDialogMax; ++i) {" in pick
    assert "VF2MoreEventsLabel(i - stockEnd, label, sizeof(label));" in pick
    assert "picked = VF2PickEventDialog(utf8);" in pick
    # the pick is kept and plays once the store is closed (VF2PendingPlay), or the money comes back now
    assert "} else if (!VF2PendingAddPick(scene, picked, stockEnd, paid, gVF2PickForced)) {" in pick
    assert "if (paid > 0) Money.Adjust((float)paid, false);" in pick
    play = func(gen_block(), "static void VF2PendingPlay(void *scene, const VF2PendingEvent &event) {")
    assert '"B200CustomEvents_MorePlayIndex"' in play and "VF2PickEventLog(event.paid);" in play
    assert "if (event.paid > 0) Money.Adjust((float)event.paid, false);" in play


def test_the_effects_are_the_games_own_routines():
    effect = func(gen_block(), "static void VF2MoreEventsEffect(int code, int amount) {")
    assert "VF2EventCollectableAddImpl(&CollectableItem, -1, 0, 0, 1);" in effect
    assert "if (amount < 24 || amount > 29 || !VF2MoreEventsTrayFree()) return;" in effect
    assert "(&VillagerManager, 0, 0x3E, 7, 7, -1, 0, 0)" in effect                  # TV Night's
    assert "ldwRect yard = { 0xAE, 0x10D, 0xF0, 0x135 };" in effect                  # The Rare Bird's
    assert "(&VillagerManager, 0, 0x7D, 7, 7, -1, 0, 0)" in effect
    assert "if (amount != 2 && amount != 4) return;" in effect                     # the Weather Machine's two
    assert "Achievement.IncrementProgress((EAchievement)4, 1);" in effect
    assert "Achievement.IncrementProgress((EAchievement)5, 1);" in effect
    tv = func(gen_block(), "static bool VF2MoreEventsHaveTv() {")
    assert "(CContentMap::EObject)0x0D, origin, info, true, 0, false" in tv and "info.padding[0] == 0x0D" in tv
    assert "CollectableItem.Remove(2 + slot);" in func(gen_block(), "static bool VF2MoreEventsRemoveSock() {")


def test_the_history_dll_writes_an_added_event_as_a_random_event():
    added = func(HISTORY, 'extern "C" __declspec(dllexport) void __cdecl B200History_AddedEvent(int email, const char *title, int choice) {')
    assert 'gEventKind = email ? "Email Event" : "Popup Event";' in added
    assert "EventRecord(slot, gEventKind, gEventTitle, choice);" in added
    assert "(char)('A' + choice)" in func(HISTORY, "static void EventRecord(int slot, const char *kind, const char *title, int choice) {")
    assert '"B200History_AddedEvent"' in DLL
    # the person and the effects go through B200History_AddedEventEx first; a player's own event is a Custom Event
    assert '"B200History_AddedEventEx"' in DLL
    assert "if (CeLogEvent(MeKind(index) == 1 ? 1 : 0, MeTitle(index), choice, person)) return;" in DLL
    assert "if (happened) CeLogEvent(2, ev.title, -1, person);" in DLL


def test_an_event_that_happened_is_logged_with_its_person_and_effects(harness):
    lines = [line.split("|") for line in run(harness, "history").splitlines() if line.startswith("H|")]
    assert [(k, t, c, s) for _h, k, t, c, s, _l in lines] == [("1", "Pen Pal", "-1", "3"),   # an e-mail, no choices
                                                              ("0", "The Broken Sprinkler", "1", "5")]
    for *_head, text in lines:
        effects = text.split("\\n")[:-1]
        assert effects and all(e.startswith("Effect: ") for e in effects), text


# ===================================================================== the exporter and the patcher
def test_the_row_needs_custom_events_and_says_how_the_events_come():
    import export_offline_patch_bundle as exporter
    row = next(s for s in exporter.SETTINGS if s["id"] == "more_events")
    assert (row["label"], row["default"], row["category"]) == ("More Events", False, "optional")
    for words in ("the replacement chance is rolled (30% by default, 50% in Owner's Defaults; 0 to 100% in steps of 5",
                  "events you pick are never replaced",
                  "They come only two ways: as natural Random Events, and from Pick an Event",
                  "**Needs Custom Events", "Off by default; Select All and Owner's Defaults tick it.",
                  "Not yet tested in a running game."):
        assert words in row["description"], words
    assert exporter.PATCHER_FILE_SETTINGS["more_events"] == ("custom_events", "render_unicode_in_game_fonts")   # owner 12-05
    assert "more_events" in exporter.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert "vf2_more_events.py" in exporter.GUI_TOOL_FILES


def ns(**kw):
    base = dict(progress_callback=lambda message: None, content_filters=None, custom_events_dir=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_the_patcher_writes_more_events_ini_only_with_custom_events(tmp_path):
    import offline_vf2_patcher as patcher
    folder = tmp_path / patcher.SKIN_TONES_FOLDER
    folder.mkdir()
    (folder / patcher.CUSTOM_EVENTS_DLL).write_bytes(b"MZ")
    events = tmp_path / "events"
    events.mkdir()
    log: list = []
    ini = folder / patcher.MORE_EVENTS_FILE
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path, {"custom_events", "more_events"}, log)
    assert ini.read_bytes() == (b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=0\r\nFamilyEventPacks=0\r\n"
                                b"ReplacePercent=30\r\n")
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path,
                                {"custom_events", "more_events", "content_notes"}, log)
    assert ini.read_bytes() == (b"[MoreEvents]\r\nOn=1\r\nNotes=1\r\nEveryEventCanHappen=0\r\nFamilyEventPacks=0\r\n"
                                b"ReplacePercent=30\r\n")
    # Every Random Event Can Happen: the row writes the key the DLL reads (MeEveryEventCanHappen)
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path,
                                {"custom_events", "more_events", "every_event_can_happen"}, log)
    assert ini.read_bytes() == (b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=1\r\nFamilyEventPacks=0\r\n"
                                b"ReplacePercent=30\r\n")
    assert log[-1]["every_event_can_happen"] is True and log[-1]["more_events_replace_percent"] == 30
    assert log[-1]["family_event_packs"] is False
    # Family Event Packs: the row writes the key the DLL reads (FamilyEventPacks=1); without it the packs stay out
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path,
                                {"custom_events", "more_events", "family_event_packs"}, log)
    assert ini.read_bytes() == (b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=0\r\nFamilyEventPacks=1\r\n"
                                b"ReplacePercent=30\r\n")
    assert log[-1]["family_event_packs"] is True
    assert patcher.more_events_ini(False, packs=True) == patcher.more_events_ini(False, False, None, True)
    assert b"\r\n" + me.PACKS_KEY.encode() + b"=1\r\n" in patcher.more_events_ini(False, packs=True)
    # the replacement chance: the one given, else the folder's own (read before the refresh), else 30
    patcher.write_custom_events(ns(custom_events_dir=str(events), more_events_replace_percent=50), tmp_path,
                                {"custom_events", "more_events"}, log)
    assert ini.read_bytes().endswith(b"\r\nReplacePercent=50\r\n")
    assert patcher.read_more_events_replace_percent(tmp_path) == 50
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path, {"custom_events", "more_events"}, log,
                                kept_replace_percent=patcher.read_more_events_replace_percent(tmp_path))
    assert ini.read_bytes().endswith(b"\r\nReplacePercent=50\r\n")                  # kept
    patcher.write_custom_events(ns(custom_events_dir=str(events), more_events_replace_percent=0), tmp_path,
                                {"custom_events", "more_events"}, log)
    assert ini.read_bytes().endswith(b"\r\nReplacePercent=0\r\n")
    for bad in (42, 105, -5, True):
        with pytest.raises(patcher.PatchError):
            patcher.more_events_replace_percent_for(ns(more_events_replace_percent=bad), None)
    # without More Events the row has nothing to lift: no file
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path,
                                {"custom_events", "every_event_can_happen"}, log)
    assert not ini.exists()
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path,
                                {"custom_events", "family_event_packs"}, log)
    assert not ini.exists()
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path, {"custom_events"}, log)
    assert not ini.exists()
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path, {"more_events"}, log)
    assert not ini.exists()
    assert f"{patcher.SKIN_TONES_FOLDER}/{patcher.MORE_EVENTS_FILE}" in patcher.custom_events_paths()


def test_the_owners_defaults_and_select_all_tick_it():
    import offline_vf2_patcher_gui as gui
    assert "more_events" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "every_event_can_happen" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_the_family_event_packs_row_is_off_by_default_and_owners_defaults_and_select_all_tick_it():
    """The owner (Q62, 2026-12-14): "the packs get their own row like VV's: off by default, and Owner's Defaults and
    Select All tick it" -- the Virtual Villagers patcher's Isola Grand Event Collection row, which needs the rows that
    run its events. Here the packs' events need More Events (and so Custom Events): ticking the row ticks them."""
    import export_offline_patch_bundle as exporter
    import offline_vf2_patcher as patcher
    import offline_vf2_patcher_gui as gui
    row = next(s for s in exporter.SETTINGS if s["id"] == "family_event_packs")
    assert (row["label"], row["default"], row["category"]) == ("Family Event Packs", False, "optional")
    for words in ("Families of Every Kind", "Names, Coming Out and Presentation", "Nobody is ever renamed",
                  "With this row off, none of them can come, and Pick an Event does not list them",
                  "**Needs More Events (and Custom Events); ticking this ticks it.**",
                  "Off by default; Owner's Defaults and Select All Patches tick it.",
                  "Not yet tested in a running game."):
        assert words in row["description"], words
    ids = [s["id"] for s in exporter.SETTINGS]
    assert ids.index("family_event_packs") == ids.index("every_event_can_happen") + 1
    assert exporter.PATCHER_FILE_SETTINGS["family_event_packs"] == ("custom_events", "more_events")
    assert "family_event_packs" in exporter.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert "family_event_packs" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS | gui.SELECT_ALL_OFF_SETTING_IDS
    assert patcher.FAMILY_EVENT_PACKS_SETTING == me.PACKS_SETTING
    # the patcher's own dependencies: ticking the row ticks More Events (and what that needs); without More Events
    # the row is never enabled, so the packs never come alone
    rows = ("core_executable", "render_unicode_in_game_fonts", "custom_events", "more_events", "family_event_packs")
    manifest = {
        "settings": [{"id": i, "label": i, "description": "", "default": False, "category": "optional"} for i in rows],
        "asset_patches": [{"file_path": "a", "requires": ["core_executable", "custom_events"]},
                          {"file_path": "b", "requires": ["core_executable", "render_unicode_in_game_fonts"]}],
        "export_summary": {"patcher_file_settings": {k: list(v) for k, v in exporter.PATCHER_FILE_SETTINGS.items()
                                                     if k in rows}},
    }
    settings = patcher.manifest_settings(manifest)
    assert patcher.setting_dependencies(manifest, settings)["family_event_packs"] >= {"custom_events", "more_events"}
    assert "family_event_packs" in gui.owners_default_selection(settings)
    on = patcher.effective_settings_report(manifest, settings, set(rows))
    assert "family_event_packs" in on["enabled"]
    off = patcher.effective_settings_report(manifest, settings, set(rows) - {"more_events"})
    assert "family_event_packs" not in off["enabled"]


def test_a_patcher_file_setting_whose_requirement_is_selected_is_never_called_inactive():
    """The patch log said "selected but inactive: requires more_events" for Every Random Event Can Happen and Family
    Event Packs with More Events ticked (More Events.ini was right). The built manifest lists patcher_file_settings
    alphabetically, so More Events came after the rows that need it; a requirement is resolved from the whole
    selection, never from the order the rows are listed in. A requirement that really is missing still says so."""
    import export_offline_patch_bundle as exporter
    import offline_vf2_patcher as patcher
    rows = ("core_executable", "render_unicode_in_game_fonts", "custom_events", "more_events",
            "every_event_can_happen", "family_event_packs", "content_filters", "content_notes")
    file_settings = {k: list(v) for k, v in exporter.PATCHER_FILE_SETTINGS.items() if k in rows}
    for order in (sorted(file_settings), sorted(file_settings, reverse=True), list(file_settings)):
        manifest = {
            "settings": [{"id": i, "label": i, "description": "", "default": False, "category": "optional"}
                         for i in rows],
            "asset_patches": [{"file_path": "a", "requires": ["core_executable", "custom_events"]},
                              {"file_path": "b", "requires": ["core_executable", "render_unicode_in_game_fonts"]}],
            "export_summary": {"patcher_file_settings": {k: file_settings[k] for k in order}},
        }
        settings = patcher.manifest_settings(manifest)
        on = patcher.effective_settings_report(manifest, settings, set(rows))
        for setting_id in ("more_events", "every_event_can_happen", "family_event_packs", "content_filters",
                           "content_notes"):
            assert setting_id in on["enabled"], (order, setting_id)
            assert setting_id not in on["inactive"], (order, setting_id, on["inactive"].get(setting_id))
        # More Events really missing: the rows that need it say so
        off = patcher.effective_settings_report(manifest, settings, set(rows) - {"more_events"})
        for setting_id in ("every_event_can_happen", "family_event_packs"):
            assert setting_id not in off["enabled"], (order, setting_id)
            assert off["inactive"][setting_id] == "selected but inactive: requires more_events", (order, setting_id)
        # More Events selected but itself inactive (no in-game fonts): the rows that need it are inactive too
        dark = patcher.effective_settings_report(manifest, settings, set(rows) - {"render_unicode_in_game_fonts"})
        assert dark["inactive"]["more_events"] == "selected but inactive: requires render_unicode_in_game_fonts"
        for setting_id in ("every_event_can_happen", "family_event_packs"):
            assert setting_id not in dark["enabled"], (order, setting_id)
            assert dark["inactive"][setting_id] == "selected but inactive: requires more_events", (order, setting_id)
        assert {"content_filters", "content_notes"} <= dark["enabled"]


def test_every_random_event_can_happen_is_a_real_row_wired_to_the_dll():
    """Virtual Families 1's #125 row (EveryEventCanHappen): the same label, off by default, ticked by Owner's Defaults and
    Select All. In Virtual Families 2 it lifts More Events' age limits and needs (all but the impossible: a TV, a free
    tray slot); the spam e-mail "Funny" already comes (as a popup), so nothing changes for it."""
    import export_offline_patch_bundle as exporter
    row = next(s for s in exporter.SETTINGS if s["id"] == "every_event_can_happen")
    assert (row["label"], row["default"], row["category"]) == ("Every Random Event Can Happen", False, "optional")
    for words in ("age limits", "needs a TV", "free slot in the tray", '"Funny"', "**Needs More Events",
                  "Owner's Defaults and Select All Patches tick it", "Not yet tested in a running game."):
        assert words in row["description"], words
    ids = [s["id"] for s in exporter.SETTINGS]
    assert ids.index("every_event_can_happen") == ids.index("more_events") + 1
    assert exporter.PATCHER_FILE_SETTINGS["every_event_can_happen"] == ("custom_events", "more_events")
    assert "every_event_can_happen" in exporter.SOURCE_BACKED_OPTIONAL_SETTINGS
    import offline_vf2_patcher as patcher
    assert patcher.EVERY_EVENT_SETTING == "every_event_can_happen"
    assert b"\r\nEveryEventCanHappen=1\r\n" in patcher.more_events_ini(False, True)
    # the DLL reads exactly that key, and when it is on skips ages and needs but keeps the TV and the tray
    assert 'L"EveryEventCanHappen"' in DLL
    can = DLL[DLL.index("static int MeCanHappen("):]
    can = can[:can.index("\n}\n")]
    assert "every" in can and "ME_Q_TV" in can and "ME_Q_TRAY_FREE" in can


# ===================================================================== the DLL's own source, built
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    static char b[1 << 16]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
// the stand-in game: three at home (slot 3 a girl of 8, slot 5 a woman of 30, slot 9 a boy teen of 16)
static int gSlots[3] = { 3, 5, 9 }, gAges[3] = { 8 * 20, 30 * 20, 16 * 20 }, gGender[3] = { 1, 1, 0 };
static int gCount = 3, gTv = 0, gNight = 0, gWeather = 0, gWeeds = 0, gTrash = 0, gTray = 1, gMoney = 100000;
static int gEffects[32][3], gEffectCount, gDone, gChoice;
// the woman has a career and the girl and the boy are hers; nobody is married (no spouse at home)
static int gCareer[3] = { 0, 3, 0 }, gMarried[3] = { 0, 0, 0 }, gChildOf[3][3] = { { 0, 1, 0 }, { 0, 0, 0 }, { 0, 1, 0 } };
static int gSpouse[3] = { -1, -1, -1 };   // each one's spouse at home (ME_Q_SPOUSE): nobody's
static int gWatch, gSaw;   // the trip's words for a baby: a line that has the person talk
static const wchar_t *const kTalk[] = { L"is still telling", L"wished they could stay", L"are we there yet" };
static const char *__cdecl TestName(int slot) { return slot == 3 ? "Zo\xc3\xab Smith" : slot == 5 ? "Ann Smith" : "Bo Lee"; }
static int __cdecl TestPeople(int *slots, int) { for (int i = 0; i < gCount; ++i) slots[i] = gSlots[i]; return gCount; }
static void __cdecl TestEffect(int code, int amount, int slot) {
    if (code == 20) { ++gDone; return; }
    if (gEffectCount < 32) { gEffects[gEffectCount][0] = code; gEffects[gEffectCount][1] = amount; gEffects[gEffectCount][2] = slot; ++gEffectCount; }
}
static int Index(int slot) { for (int i = 0; i < 3; ++i) if (gSlots[i] == slot) return i; return -1; }
static int __cdecl TestQuery(int what, int slot) {
    switch (what) {
    case ME_Q_AGE: return Index(slot) >= 0 ? gAges[Index(slot)] : -1;
    case ME_Q_GENDER: return Index(slot) >= 0 ? gGender[Index(slot)] : -1;
    case ME_Q_TV: return gTv; case ME_Q_NIGHT: return gNight; case ME_Q_WEATHER: return gWeather;
    case ME_Q_WEEDS: return gWeeds; case ME_Q_TRASH: return gTrash; case ME_Q_TRAY_FREE: return gTray;
    case ME_Q_MONEY: return gMoney;
    case ME_Q_CAREER: return Index(slot) >= 0 ? gCareer[Index(slot)] : -1;
    case ME_Q_MARRIED: return Index(slot) >= 0 ? gMarried[Index(slot)] : 0;
    case ME_Q_SPOUSE: return Index(slot) >= 0 ? gSpouse[Index(slot)] : -1;
    case ME_Q_CHILD_OF: return Index(slot & 0xFF) >= 0 && Index(slot >> 8) >= 0 ? gChildOf[Index(slot & 0xFF)][Index(slot >> 8)] : 0;
    }
    return 0;
}
static const char *__cdecl TestFamily() { return "Lorna"; }
static bool gPrint, gPrintEscaped;
static void PutEscaped(const wchar_t *s) {   // one line: a line break written as \n, a CR left out
    static wchar_t b[1 << 15]; int n = 0;
    for (; *s && n < (1 << 15) - 3; ++s) {
        if (*s == L'\r') continue;
        if (*s == L'\n') { b[n++] = L'\\'; b[n++] = L'n'; } else b[n++] = *s;
    }
    b[n] = 0;
    Put(b);
}
static int gWindows;          // this DLL's own (Windows-font) window: never with the game's popup (host version 3)
static int gGamePopups, gGameAnswer, gGameEmail, gGameBad;
static char gLastText[1 << 16], gLastResults[4][1 << 13];   // the last popup's words, its choices and their results
static int gLastChoices;
static int __cdecl TestGamePopup(const VF2CustomEventsPopup *p) {   // the executable's in-game popup, stood in
    ++gGamePopups;
    if (p && p->text) {
        strncpy_s(gLastText, p->text, _TRUNCATE);
        gLastChoices = p->choices;
        for (int k = 0; k < 4; ++k)
            strncpy_s(gLastResults[k], k < p->choices && p->results[k] ? p->results[k] : "", _TRUNCATE);
    }
    if (!p || p->size != (int)sizeof(VF2CustomEventsPopup) || !p->title || !p->title[0] || !p->text || !p->text[0] ||
        p->choices < 0 || p->choices > 4) ++gGameBad;
    for (int k = 0; p && k < p->choices; ++k) if (!p->labels[k] || !p->results[k]) ++gGameBad;
    if (p && strchr(p->text, '{')) ++gGameBad;                 // the placeholders are filled before the game gets it
    if (p) gGameEmail += p->email;
    return gGameAnswer;
}
static const wchar_t *gLastTitle;   // the title of the last event shown in this DLL's own window
static int __cdecl TestPopup(const wchar_t *title, const wchar_t *text, const CePage *page) {
    gLastTitle = title;
    if (gWatch) for (int k = 0; k < 3; ++k) if (wcsstr(text, kTalk[k])) ++gSaw;
    ++gWindows;
    if (gPrintEscaped) {
        printf("T|"); PutEscaped(title); printf("|"); PutEscaped(text);
        for (int k = 0; page && k < page->choiceCount; ++k) { printf("|"); PutEscaped(page->choices[k].label); }
        printf("\n");
    }
    if (gPrint) {
        printf("T|"); Put(title); printf("|"); Put(text);
        for (int k = 0; page && k < page->choiceCount; ++k) { printf("|"); Put(page->choices[k].label); }
        printf("\n");
    }
    return gChoice;
}
static int Find(const wchar_t *title) { for (int i = 0; i < ME_COUNT; ++i) if (!wcscmp(gMoreEvents[i].title, title)) return i; return -1; }
static int Person(const wchar_t *title) { return MeCanHappen(gMoreEvents[Find(title)]); }
static void Effects() { for (int i = 0; i < gEffectCount; ++i) printf("X|%d|%d|%d\n", gEffects[i][0], gEffects[i][1], gEffects[i][2]); gEffectCount = 0; }
// "facts": stand-in villagers (the bio at +0x6A54, its name at +0x6A64, the slot at +0x1BB48) and Up to 28 Children's table
static unsigned char *gFactVillagers;
static int gFactExtra = -1;
static const char *__cdecl FactName(int slot) {
    int i = Index(slot);
    return i < 0 ? 0 : (const char *)(gFactVillagers + i * 0x1BB50 + 0x6A64);
}
static const volatile MeKidsTable *FactTable() {
    static MeKidsTable t;
    t.magic = 0x544B3256u; t.version = 1u; t.count = gFactExtra >= 0 ? 1 : 0; t.slots[0] = gFactExtra;
    return &t;
}
static void Bio(unsigned char *v, const char *name, int head, int body, const char *father, const char *mother,
                int fatherHead, int fatherBody) {
    unsigned char *b = v + 0x6A54;
    memset(b + 0x10, 0, 0x60);
    strcpy_s((char *)b + 0x10, 0x19, name); *(int *)(b + 0x2C) = head; *(int *)(b + 0x30) = body;
    strcpy_s((char *)b + 0x34, 0x1A, father); strcpy_s((char *)b + 0x4E, 0x1A, mother);
    *(int *)(b + 0x68) = fatherHead; *(int *)(b + 0x6C) = fatherBody;
}
// plan step 5: the slots event `m` may pick with these needs and words, over many draws ("-": nobody)
static void Fits(const char *label, MeInfo &m, unsigned needs, CePage *page) {
    m.needs = needs;
    m.page = page;
    unsigned seen = 0;
    for (int r = 0; r < 300; ++r) { int p = MeCanHappen(m); if (p >= 0 && p < 32) seen |= 1u << p; }
    printf(" %s=", label);
    if (!seen) printf("-");
    for (int s = 0, first = 1; s < 32; ++s)
        if ((seen >> s) & 1u) { printf(first ? "%d" : ",%d", s); first = 0; }
}
static char gWhole[1300];   // the Names file's whole name of the stored "Bea" (the Family History DLL, stood in)
static int __cdecl TestLogName(const char *stored, char *out, int cap) {
    const char *w = strcmp(stored, "Bea") == 0 ? gWhole : stored;
    int n = (int)strlen(w);
    if (n >= cap) return 0;
    memcpy(out, w, (size_t)n + 1);
    return n;
}
static FARPROC TestHistory(const char *name) {
    return strcmp(name, "B200History_LogName") == 0 ? (FARPROC)&TestLogName : 0;
}
static void PrintFill(const wchar_t *text, int person) {
    wchar_t *filled = MeFill(text, person);
    printf("F|"); Put(filled ? filled : L"(none)"); printf("\n");
    free(filled);
}
static void PrintNamed(const wchar_t *text, int person) {   // a Custom Event's words (CeWithName)
    wchar_t *filled = CeWithName(text, person);
    printf("C|"); Put(filled ? filled : L"(none)"); printf("\n");
    free(filled);
}
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    static VF2CustomEventsHost host = { 2, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily };
    gHost = &host;
    gMoreOn = true;
    gMePacksOn = true;                            // Family Event Packs ticked: the "packs" mode turns it off
    gTestPopup = TestPopup;
    gMeFact = TestQuery;                          // the stand-in's career, marriage and children ("facts": the DLL's own)
    gCeSeed = 12345;
    const wchar_t *what = argc > 1 ? argv[1] : L"";
    if (!wcscmp(what, L"startup")) {             // the ini beside the harness, read by B200CustomEvents_Startup
        static void *list[0x61];
        for (int i = 1; i < 0x61; ++i) list[i] = (void *)(size_t)(0x1000 + i);
        host.eventList = list; host.eventListEnd = 0x61;
        gMoreOn = true;
        int started = B200CustomEvents_Startup(&host);   // first: a call's arguments are read in no set order
        printf("%d %d %d %d %d\n", started, gMoreOn ? 1 : 0, gMoreNotes ? 1 : 0, gEveryEventCanHappen ? 1 : 0,
               gMeReplacePercent);
        static VF2CustomEventsHost old = { 1, list, 0x61, TestPeople, TestName, TestEffect, 0, 0 };
        started = B200CustomEvents_Startup(&old);
        printf("%d %d\n", started, gMoreOn ? 1 : 0);
        return 0;
    }
    if (!wcscmp(what, L"who")) {                  // Who: and Needs:
        printf("child %d teen %d adult %d anyone_count_ok %d\n", Person(L"The Ice Cream Truck"), Person(L"The Garage Band"),
               Person(L"Power Nap"), Person(L"Lost Cat Found") >= 0);
        printf("tv %d", Person(L"Movie Night")); gTv = 1; printf(" %d\n", Person(L"Movie Night"));
        printf("night %d", Person(L"Fireflies")); gNight = 1; printf(" %d\n", Person(L"Fireflies"));
        printf("snow %d", Person(L"Snow Day")); gWeather = 5; printf(" %d", Person(L"Snow Day"));
        printf(" sunny %d", Person(L"Weather Gadget")); gWeather = 3; printf(" rain %d\n", Person(L"Rainy Day Puddles"));
        printf("tray %d", Person(L"Wrong Address Package")); gTray = 0; printf(" %d\n", Person(L"Wrong Address Package"));
        gCount = 1; printf("two %d", Person(L"The Board Game Night")); gCount = 3; printf(" %d\n", Person(L"The Board Game Night") >= 0);
        printf("tooth %d", Person(L"Lost Tooth")); gAges[0] = 11 * 20; printf(" %d\n", Person(L"Lost Tooth"));
        gEveryEventCanHappen = true; gTv = 0; gWeather = 0; gNight = 0;
        printf("every %d %d %d %d\n", Person(L"Lost Tooth") >= 0, Person(L"Snow Day") >= 0, Person(L"Fireflies") >= 0,
               Person(L"Movie Night"));
        return 0;
    }
    if (!wcscmp(what, L"fill")) {                 // the placeholders, in the text and the choice labels
        gPrint = true;
        gChoice = 0;
        MePlay(Find(L"The Talent Show"), 3);
        MePlay(Find(L"Fix-It Afternoon"), 9);
        Effects();
        return 0;
    }
    if (!wcscmp(what, L"weeds")) {                // a player's own "Weeds: 5" (no upper bound) and a range
        CeEffect fixed = { CE_WEEDS, 5, 0, 0 }, range = { CE_WEEDS, 3, 6, 0 };
        for (int k = 0; k < 16; ++k) { CeApply(fixed, -1); CeApply(range, -1); }
        Effects();
        return 0;
    }
    if (!wcscmp(what, L"effects")) {              // If:, everyone else, a range, the tray, the weather, a sock
        gChoice = 0;
        gWeeds = 3; MePlay(Find(L"The Garden Club Newsletter"), 5); Effects();
        gWeeds = 8; MePlay(Find(L"The Garden Club Newsletter"), 5); Effects();
        gWeeds = 0; gTrash = 0; MePlay(Find(L"A Letter From the Mayor"), 5); Effects();
        gTrash = 1; MePlay(Find(L"A Letter From the Mayor"), 5); Effects();
        MePlay(Find(L"The Garage Band"), 9); Effects();
        gChoice = 1; MePlay(Find(L"The Broken Sprinkler"), 5); Effects();
        gChoice = 0; MePlay(Find(L"Wrong Address Package"), 5); Effects();
        MePlay(Find(L"Weather Gadget"), 5); Effects();
        MePlay(Find(L"Pen Pal"), 3); Effects();
        MePlay(Find(L"Movie Night"), 3); Effects();
        MePlay(Find(L"Fireflies"), 3); Effects();
        return 0;
    }
    if (!wcscmp(what, L"natural")) {              // many natural popups and e-mails: how often, and which
        if (argc > 2) gMeReplacePercent = _wtoi(argv[2]);   // the replacement chance (the default 30 without one)
        gTv = 1; gNight = 1;
        int played[2] = { 0, 0 };
        const int rolls = 20000;
        for (int kind = 1; kind <= 2; ++kind)
            for (int r = 0; r < rolls; ++r) {
                int before = gDone;
                int one = B200CustomEvents_Natural(kind);
                played[kind - 1] += one;
                if (gDone - before != one) printf("count!\n");
            }
        gEffectCount = 0;
        printf("%d %d %d %d\n", rolls, played[0], played[1], gDone);
        gCount = 0;
        int none = 0;
        for (int r = 0; r < 1000; ++r) none += B200CustomEvents_Natural(2);
        printf("nobody %d\n", none);
        gMoreOn = false; gCount = 3;
        for (int r = 0; r < 1000; ++r) none += B200CustomEvents_Natural(2);
        printf("off %d\n", none);
        return 0;
    }
    if (!wcscmp(what, L"tr")) {                   // every popup with a stand-in vf2tr_b200.dll: what it is asked, what shows
        HMODULE tr = LoadLibraryW(argc > 2 ? argv[2] : L"");
        typedef int (__cdecl *CountFn)();
        typedef const wchar_t *(__cdecl *AskedFn)(int);
        CountFn count = tr ? (CountFn)GetProcAddress(tr, "StubCount") : 0;
        AskedFn asked = tr ? (AskedFn)GetProcAddress(tr, "StubAsked") : 0;
        if (!count || !asked) return 2;
        // a stand-in vf2gender_b200.dll (argv[3]): If: presentation available holds, so those outcomes come too
        if (argc > 3 && !LoadLibraryW(argv[3])) return 3;
        // the three as villagers the DLL can read (MeVillager), so If: hair available holds and the new-hairstyle
        // outcomes come too
        static unsigned char v[3][0x1BB50];
        for (int i = 0; i < 3; ++i) {
            *(int *)(v[i] + 0x6A54) = gAges[i]; *(int *)(v[i] + 0x1BB48) = gSlots[i]; *(int *)(v[i] + 0x6A80) = 7;
            strcpy_s((char *)v[i] + 0x6A64, 0x19, TestName(gSlots[i]));
        }
        gFactVillagers = &v[0][0];
        host.name = FactName;
        gPrintEscaped = true;
        gMoreNotes = true;                        // a content note too, where an event has one
        for (int m = 0; m < MX_COUNT; ++m)                    // the mixers: many times each, both trip choices
            for (int s = 0; s < 3; ++s)                       // the girl, the woman, the teen
                for (int r = 0; r < 40; ++r) { gChoice = r & 1; MxPlay(m, gSlots[s]); gEffectCount = 0; }
        for (int k = 0; k < ME_COUNT; ++k)
            for (int slot = 5; slot <= 9; slot += 4)          // a woman, then a boy
                for (int c = 0; c < (gMoreEvents[k].page->choiceCount ? gMoreEvents[k].page->choiceCount : 1); ++c)
                    for (int mess = 0; mess < 2; ++mess) {    // no weeds or trash, then plenty (every If:)
                        gWeeds = mess ? 8 : 0; gTrash = mess;
                        for (int r = 0; r < 12; ++r) { gChoice = c; MePlay(k, slot); gEffectCount = 0; }
                    }
        for (int i = 0; i < count(); ++i) { printf("A|"); PutEscaped(asked(i)); printf("\n"); }
        return 0;
    }
    if (!wcscmp(what, L"mixers")) {               // More Events 2's mixers: the trip's price, Who, filters, effects
        // the trip: offered only at a place the family can pay for
        int dearest[4] = { -1, -1, -1, -1 }, purses[4] = { 0, 99, 150, 100000 }, seen[4] = { 0, 0, 0, 0 };
        for (int b = 0; b < 4; ++b) {
            gMoney = purses[b];
            unsigned mask = 0;
            for (int r = 0; r < 2000; ++r) {
                int p = MxPickPlace(5);
                if (p < 0) continue;
                mask |= 1u << p;
                if (gMxTripPlaces[p].cost > dearest[b]) dearest[b] = gMxTripPlaces[p].cost;
            }
            for (int p = 0; p < MX_TRIP_PLACES; ++p) seen[b] += (mask >> p) & 1;
            printf("purse %d can %d dearest %d places %d\n", purses[b], MxCanHappen(MX_TRIP) >= 0 ? 1 : 0, dearest[b], seen[b]);
        }
        // the trip played: go (0) and Maybe Next Year (1)
        gMoney = 100000; gPrint = true;
        gChoice = 0; printf("go %d\n", MxPlay(MX_TRIP, 5)); Effects();
        gChoice = 1; printf("not now %d\n", MxPlay(MX_TRIP, 5)); Effects();
        gPrint = false;
        // Who fits: every milestone and piece of news drawn fits the person's age
        int bad = 0, work[3] = { 0, 0, 0 }, school[3] = { 0, 0, 0 };
        for (int s = 0; s < 3; ++s)
            for (int r = 0; r < 500; ++r) {
                int age = gAges[s];
                const MxLine &ms = gMxMsLines[MxPick(gMxMsLines, MX_LEN(gMxMsLines), gSlots[s], MX_ANY)];
                if ((ms.ageLow >= 0 && age < ms.ageLow) || (ms.ageHigh >= 0 && age >= ms.ageHigh)) ++bad;
                const MxLine &nw = gMxNewsLines[MxPick(gMxNewsLines, MX_LEN(gMxNewsLines), gSlots[s], MX_ANY)];
                if ((nw.ageLow >= 0 && age < nw.ageLow) || (nw.ageHigh >= 0 && age >= nw.ageHigh)) ++bad;
                ++((nw.flags & MX_FLAG_WORK) ? work : school)[s];
            }
        printf("who bad %d work %d %d %d school %d %d %d\n", bad, work[0], work[1], work[2], school[0], school[1], school[2]);
        // the Content Filters: with every filter ticked, no drawn line has one
        gContentFilters = 0xFFFFFFFFu;
        int filtered = 0, drawn = 0;
        const MxLine *pools[3] = { gMxMsLines, gMxNewsLines, gMxTripNice };
        int sizes[3] = { MX_LEN(gMxMsLines), MX_LEN(gMxNewsLines), MX_LEN(gMxTripNice) };
        for (int k = 0; k < 3; ++k)
            for (int r = 0; r < 300; ++r) {
                int i = MxPick(pools[k], sizes[k], -1, MX_ANY);
                if (i < 0) continue;
                ++drawn;
                if (pools[k][i].filters) ++filtered;
            }
        int places = 0;
        for (int p = 0; p < MX_TRIP_PLACES; ++p) places += MxPlaceOpen(p) ? 1 : 0;
        gContentFilters = 0;
        int all = 0;
        for (int p = 0; p < MX_TRIP_PLACES; ++p) all += MxPlaceOpen(p) ? 1 : 0;
        printf("filters drawn %d filtered %d places %d of %d\n", drawn, filtered, places, all);
        // a milestone and the news, their effects
        printf("milestone %d\n", MxPlay(MX_MILESTONE, 3)); Effects();
        printf("news adult %d\n", MxPlay(MX_NEWS, 5)); Effects();
        printf("news child %d\n", MxPlay(MX_NEWS, 3)); Effects();
        // the closings: bittersweet about 1 time in 4
        int sad = 0;
        for (int r = 0; r < 8000; ++r) {
            const MxLine &c = MxClosing(gMxMsNice, MX_LEN(gMxMsNice), gMxMsBitter, MX_LEN(gMxMsBitter), 5, MX_ANY);
            for (int i = 0; i < MX_LEN(gMxMsBitter); ++i) if (&c == &gMxMsBitter[i]) ++sad;
        }
        printf("bittersweet %d of 8000\n", sad);
        printf("codes money %d happiness %d energy %d promote %d\n", CE_MONEY, CE_HAPPINESS, CE_ENERGY, CE_PROMOTE);
        return 0;
    }
    if (!wcscmp(what, L"ages")) {                 // the owner's age rule: a baby is never the person of a line it can't do
        gAges[0] = 3 * 20;                        // slot 3: a baby girl of 3 (under 5: the game's diaper age)
        gTv = 1; gNight = 1; gWeather = 3;        // every need met
        for (int k = 0; k < ME_COUNT; ++k) {      // how often each event picks the baby, of 300 draws
            int baby = 0;
            for (int r = 0; r < 300; ++r) baby += MeCanHappen(gMoreEvents[k]) == 3;
            printf("E|"); Put(gMoreEvents[k].title); printf("|%d\n", baby);
        }
        int tripBaby = 0;
        for (int r = 0; r < 600; ++r) tripBaby += MxCanHappen(MX_TRIP) == 3;
        unsigned places = 0;
        for (int r = 0; r < 2000; ++r) { int p = MxPickPlace(3); if (p >= 0) places |= 1u << p; }
        int named = 0;                            // an opening or closing that names the baby
        for (int r = 0; r < 2000; ++r) {
            int o = MxPick(gMxTripOpenings, MX_LEN(gMxTripOpenings), 3, MX_ANY);
            const MxLine &c = MxClosing(gMxTripNice, MX_LEN(gMxTripNice), gMxTripBitter, MX_LEN(gMxTripBitter), 3,
                                            MX_ANY);
            named += (o >= 0 && wcsstr(gMxTripOpenings[o].text, L"{name}") != 0) + (wcsstr(c.text, L"{name} said") != 0);
        }
        printf("trip baby %d places", tripBaby);
        for (int p = 0; p < MX_TRIP_PLACES; ++p) if ((places >> p) & 1) { printf("|"); Put(gMxTripPlaces[p].name); }
        printf("\nnamed %d\n", named);
        gCount = 1;                               // the baby alone at home: still a trip (a line fits any age)
        printf("alone trip %d\n", MxCanHappen(MX_TRIP));
        gCount = 3;
        gWatch = 1; gChoice = 0;                  // the trip played for the baby: no line has her talk
        gSaw = 0;
        for (int r = 0; r < 400; ++r) { MxPlay(MX_TRIP, 3); gEffectCount = 0; }
        int babyTalk = gSaw;
        gSaw = 0;                                 // and for the woman, those lines do come
        for (int r = 0; r < 400; ++r) { MxPlay(MX_TRIP, 5); gEffectCount = 0; }
        gWatch = 0;
        printf("trip talk baby %d woman %d\n", babyTalk, gSaw);
        gAges[0] = 8 * 20;
        // Sweet Sixteen is for someone who is 16: a teen of 14 never, of 16 yes
        gAges[2] = 14 * 20; int fourteen = Person(L"Sweet Sixteen");
        gAges[2] = 16 * 20; int sixteen = Person(L"Sweet Sixteen");
        printf("sixteen %d %d\n", fourteen, sixteen);
        // deep water (F22): its event and the places by the water are left out, and the swimming milestone
        gContentFilters = 1u << 21;
        int open = 0, swim = 0;
        for (int p = 0; p < MX_TRIP_PLACES; ++p) open += MxPlaceOpen(p) ? 1 : 0;
        for (int r = 0; r < 500; ++r) {
            int i = MxPick(gMxMsLines, MX_LEN(gMxMsLines), 3, MX_ANY);
            swim += i >= 0 && wcsstr(gMxMsLines[i].text, L"swim") != 0;
        }
        printf("water %d open %d swim %d\n", MeCanHappen(gMoreEvents[Find(L"Old Photo Found")]), open, swim);
        gContentFilters = 0;
        open = 0;
        for (int p = 0; p < MX_TRIP_PLACES; ++p) open += MxPlaceOpen(p) ? 1 : 0;
        printf("dry %d open %d\n", MeCanHappen(gMoreEvents[Find(L"Old Photo Found")]), open);
        return 0;
    }
    if (!wcscmp(what, L"facts")) {                // the DLL's own reading of villagers and the Family Tree (MeFactFromGame)
        printf("tree %d\n", MeCurrentFamily() ? 1 : 0);   // no pin in this executable: no Family Tree
        static unsigned char v[3][0x1BB50];               // slot 3 Cy (8), slot 5 Ann (30), slot 9 Bo (now 40)
        gAges[2] = 40 * 20;
        for (int i = 0; i < 3; ++i) { *(int *)(v[i] + 0x6A54) = gAges[i]; *(int *)(v[i] + 0x1BB48) = gSlots[i]; }
        gFactVillagers = &v[0][0];
        host.name = FactName;
        Bio(v[1], "Ann", 4, 7, "", "", 0, 0);
        Bio(v[2], "Bo", 9, 2, "", "", 0, 0);
        Bio(v[0], "Cy", 1, 1, "Joey", "Ann", 9, 2);          // born: "Joey", Bo's head and body
        static unsigned char tree[0x6C8 * 2];
        gMeTreeTried = true; gMeTree = tree;
        *(int *)(tree + 4) = 1;
        unsigned char *rec = tree + 0x6C8 - 0x6C0;          // generation 1; rec[0] 0: no current family yet
        gMeExtraChildren = FactTable;
        printf("names %d %d", MeFactFromGame(ME_Q_CHILD_OF, 3 | 5 << 8), MeFactFromGame(ME_Q_CHILD_OF, 3 | 9 << 8));
        *(int *)(v[2] + 0x6A54 + 0x2C) = 5;                   // Bo's look changed: no longer his by the look
        printf(" %d", MeFactFromGame(ME_Q_CHILD_OF, 3 | 9 << 8));
        rec[0] = 1;                                           // Ann and Bo, the recorded couple: his as Ann's spouse
        rec[0x04 + 0x1A] = 1; *(int *)(rec + 0x04 + 0x28) = 5;
        rec[0xDC + 0x1A] = 1; *(int *)(rec + 0xDC + 0x28) = 9;
        printf(" %d\n", MeFactFromGame(ME_Q_CHILD_OF, 3 | 9 << 8));
        printf("married %d %d %d", MeFactFromGame(ME_Q_MARRIED, 5), MeFactFromGame(ME_Q_MARRIED, 9),
               MeFactFromGame(ME_Q_MARRIED, 3));
        gCount = 2;                                           // Bo away: no spouse at home
        printf(" %d", MeFactFromGame(ME_Q_MARRIED, 5));
        gCount = 3; rec[0xDC + 0x1A] = 0;                     // only one parent recorded: not a married couple
        printf(" %d\n", MeFactFromGame(ME_Q_MARRIED, 5));
        rec[0xDC + 0x1A] = 1;
        Bio(v[0], "Cy", 1, 1, "Max", "Zara", 9, 2);           // named parents: a look like Bo's never makes her his
        *(int *)(v[2] + 0x6A54 + 0x2C) = 9;
        printf("others %d %d\n", MeFactFromGame(ME_Q_CHILD_OF, 3 | 9 << 8), MeFactFromGame(ME_Q_CHILD_OF, 3 | 5 << 8));
        Bio(v[0], "Cy", 1, 1, "", "", 0, 0);                  // adopted: no parent names, only the Family Tree
        printf("adopted %d", MeFactFromGame(ME_Q_CHILD_OF, 3 | 5 << 8));
        *(int *)(rec + 0x1B4) = 1; rec[0x1B8 + 0x1A] = 1; *(int *)(rec + 0x1B8 + 0x28) = 3;
        printf(" %d %d", MeFactFromGame(ME_Q_CHILD_OF, 3 | 5 << 8), MeFactFromGame(ME_Q_CHILD_OF, 3 | 9 << 8));
        printf(" %d", MeFactFromGame(ME_Q_CHILD_OF, 5 | 3 << 8));   // never the other way round
        *(int *)(rec + 0x1B4) = 0; gFactExtra = 3;            // Up to 28 Children's seventh: in its table only
        printf(" %d", MeFactFromGame(ME_Q_CHILD_OF, 3 | 5 << 8));
        *(int *)(rec + 0xDC + 0x28) = -1;                     // Bo died (ReportDeath): no longer a recorded parent
        printf(" %d\n", MeFactFromGame(ME_Q_CHILD_OF, 3 | 9 << 8));
        int careers[4] = { -1, 0x10, 0x30, 0x70 };
        printf("career");
        for (int k = 0; k < 4; ++k) { *(int *)(v[1] + 0x6B8C) = careers[k]; printf(" %d", MeFactFromGame(ME_Q_CAREER, 5)); }
        *(int *)(v[1] + 0x1BB48) = 4;                         // not the member it says: nothing is read
        printf(" %d", MeFactFromGame(ME_Q_CAREER, 5));
        *(int *)(v[1] + 0x1BB48) = 5; *(int *)(v[1] + 0x6A54) = 31 * 20;
        printf(" %d\n", MeFactFromGame(ME_Q_CAREER, 5));
        return 0;
    }
    if (!wcscmp(what, L"couples")) {              // plan step 5: single, a same-sex spouse at home and {spouse}
        static unsigned char v[3][0x1BB50];               // slot 3 Cy (8), slot 5 Ann (30), slot 9 Bea (40)
        gAges[2] = 40 * 20; gGender[2] = 1;               // Ann and Bea: two women (the recorded sex, +0x6A58)
        for (int i = 0; i < 3; ++i) { *(int *)(v[i] + 0x6A54) = gAges[i]; *(int *)(v[i] + 0x1BB48) = gSlots[i]; }
        gFactVillagers = &v[0][0];
        host.name = FactName;
        gMeFact = MeFactFromGame;                         // the DLL's own reading: the Family Tree's couple record
        Bio(v[0], "Cy", 1, 1, "", "", 0, 0);
        Bio(v[1], "Ann", 4, 7, "", "", 0, 0);
        Bio(v[2], "Bea", 9, 2, "", "", 0, 0);
        static unsigned char tree[0x6C8 * 2];
        gMeTreeTried = true; gMeTree = tree;
        *(int *)(tree + 4) = 1;
        unsigned char *rec = tree + 0x6C8 - 0x6C0;
        rec[0] = 1;                                       // Ann and Bea, the recorded couple (UpdateParents wrote it)
        rec[0x04 + 0x1A] = 1; *(int *)(rec + 0x04 + 0x28) = 5;
        rec[0xDC + 0x1A] = 1; *(int *)(rec + 0xDC + 0x28) = 9;
        static wchar_t plainText[] = L"{name} takes a walk.", namedText[] = L"{name} and {spouse} take a walk.";
        static CePage plain = { plainText, 0, 0 }, named = { namedText, 0, 0 };
        static MeInfo m;
        m.title = L"Test"; m.kind = 2; m.ageLow = -1; m.ageHigh = -1;
        const unsigned single = 1u << ME_NEED_SINGLE, same = 1u << ME_NEED_SAME_SEX_SPOUSE, spouse = 1u << ME_NEED_SPOUSE;
        printf("couple");
        Fits("same", m, same, &plain); Fits("single", m, single, &plain); Fits("spouse", m, spouse, &named);
        gGender[2] = 0;                                   // Bea's recorded sex male: a man and a woman
        printf("\nmixed"); Fits("same", m, same, &plain); Fits("spouse", m, spouse, &named);
        gGender[2] = 1;
        gCount = 2;                                       // Bea not at home (no longer a family member)
        printf("\naway"); Fits("same", m, same, &plain); Fits("single", m, single, &plain);
        Fits("named", m, spouse, &named);
        gCount = 3;
        rec[0x04 + 0x1A] = 0; rec[0xDC + 0x1A] = 0;       // nobody recorded married: two single adults, a child
        printf("\nunmarried"); Fits("single", m, single, &plain); Fits("same", m, same, &plain);
        rec[0x04 + 0x1A] = 1; rec[0xDC + 0x1A] = 1;
        gEveryEventCanHappen = true;                      // never skips who the event is about
        printf("\nevery"); Fits("single", m, single, &plain); Fits("same", m, same, &plain);
        Fits("spouse", m, spouse, &plain); Fits("named", m, spouse, &named);
        gGender[2] = 0; Fits("mixed", m, same, &plain); gGender[2] = 1;
        gCount = 2; Fits("away", m, spouse, &named); gCount = 3;
        gEveryEventCanHappen = false;
        printf("\n");
        PrintFill(L"{name} and {spouse} renew their vows.", 5);
        PrintFill(L"{spouse} smiles at {name}.", 9);
        PrintFill(L"{name} and {spouse}", 3);             // no spouse: "someone", as {name} with nobody
        PrintNamed(L"{name} gains 5 happiness.", 9);      // Custom Events' {name}: the stored name
        strcpy_s(gWhole, sizeof(gWhole), "Beatrix ");
        for (int k = 0; k < 110; ++k) strcat_s(gWhole, sizeof(gWhole), "Alexandra-");
        strcat_s(gWhole, sizeof(gWhole), "Rose");
        gMeHistory = TestHistory;                         // Bea's whole name in the Names file: never put in the text
        PrintFill(L"{name} and {spouse} renew their vows.", 5);
        PrintFill(L"{spouse} smiles at {name}.", 9);      // the stored names (the draw step shows them whole)
        PrintNamed(L"{name} gains 5 happiness.", 9);      // and Custom Events' {name}
        gMeHistory = MeHistoryExport;
        return 0;
    }
    if (!wcscmp(what, L"elders")) {               // one rule for needs 9, 11 and {spouse}: a spouse at home, any generation
        static unsigned char v[3][0x1BB50];               // slot 3 Cy (25, the heir), slot 5 Ann (70), slot 9 Bea (72)
        gAges[0] = 25 * 20; gAges[1] = 70 * 20; gAges[2] = 72 * 20; gGender[2] = 1;   // Ann and Bea: two women
        for (int i = 0; i < 3; ++i) { *(int *)(v[i] + 0x6A54) = gAges[i]; *(int *)(v[i] + 0x1BB48) = gSlots[i]; }
        gFactVillagers = &v[0][0];
        host.name = FactName;
        gMeFact = MeFactFromGame;                         // the DLL's own reading of the Family Tree: no stand-in spouse
        Bio(v[0], "Cy", 1, 1, "", "", 0, 0);
        Bio(v[1], "Ann", 4, 7, "", "", 0, 0);
        Bio(v[2], "Bea", 9, 2, "", "", 0, 0);
        static unsigned char tree[0x6C8 * 3];
        gMeTreeTried = true; gMeTree = tree;
        *(int *)(tree + 4) = 2;                           // two generations: Ann and Bea's, then their heir Cy's
        unsigned char *old = tree + 0x6C8 - 0x6C0, *now = tree + 2 * 0x6C8 - 0x6C0;
        old[0] = 1; now[0] = 1;
        strcpy_s((char *)old + 0x04, 0x19, "Ann"); old[0x04 + 0x1A] = 1; *(int *)(old + 0x04 + 0x28) = 5;
        strcpy_s((char *)old + 0xDC, 0x19, "Bea"); old[0xDC + 0x1A] = 1; *(int *)(old + 0xDC + 0x28) = 9;
        strcpy_s((char *)now + 0x04, 0x19, "Cy"); now[0x04 + 0x1A] = 1; *(int *)(now + 0x04 + 0x28) = 3;   // unmarried
        static wchar_t plainText[] = L"{name} takes a walk.", namedText[] = L"{name} and {spouse} take a walk.";
        static CePage plain = { plainText, 0, 0 }, named = { namedText, 0, 0 };
        static MeInfo m;
        m.title = L"Test"; m.kind = 2; m.ageLow = -1; m.ageHigh = -1;
        const unsigned single = 1u << ME_NEED_SINGLE, same = 1u << ME_NEED_SAME_SEX_SPOUSE, spouse = 1u << ME_NEED_SPOUSE;
        printf("elders");                                 // no Family History DLL: only the Family Tree's records
        Fits("single", m, single, &plain); Fits("same", m, same, &plain); Fits("spouse", m, spouse, &plain);
        Fits("named", m, spouse, &named);
        printf(" married %d %d %d\n", MeFactFromGame(ME_Q_MARRIED, 5), MeFactFromGame(ME_Q_MARRIED, 9),
               MeFactFromGame(ME_Q_MARRIED, 3));
        PrintFill(L"{name} and {spouse}", 9);
        gGender[2] = 0;                                   // Bea's recorded sex male: a man and a woman
        printf("mixed"); Fits("same", m, same, &plain); Fits("spouse", m, spouse, &plain);
        gGender[2] = 1;
        strcpy_s((char *)old + 0xDC, 0x19, "Zed");        // the record's slot 9 is someone else's now: a stale record
        printf("\nstale"); Fits("single", m, single, &plain); Fits("same", m, same, &plain);
        strcpy_s((char *)old + 0xDC, 0x19, "Bea"); *(int *)(old + 0xDC + 0x28) = -1;   // Bea died (ReportDeath)
        printf("\nwidowed"); Fits("single", m, single, &plain); Fits("spouse", m, spouse, &plain);
        printf("\n");
        return 0;
    }
    if (!wcscmp(what, L"needs")) {                // what an event's words take for granted about its person
        printf("card %d", Person(L"The Handmade Card"));                         // the woman: her children are home
        gChildOf[0][1] = 0; printf(" %d", Person(L"The Handmade Card"));         // only the boy is hers
        gChildOf[2][1] = 0; printf(" %d", Person(L"The Handmade Card"));         // neither: no card
        gChildOf[0][1] = 1; gAges[0] = 3 * 20; printf(" %d", Person(L"The Handmade Card"));   // hers, but 3
        gAges[0] = 8 * 20; gChildOf[2][1] = 1;
        printf("\njob %d", Person(L"Employee of the Month"));
        gCareer[1] = 0; printf(" %d", Person(L"Employee of the Month"));
        printf(" presentation %d", Person(L"The Big Presentation"));
        gCareer[1] = 3; printf(" %d", Person(L"The Big Presentation"));
        gChildOf[0][1] = gChildOf[2][1] = 0; printf(" %d", Person(L"The Big Presentation"));
        gChildOf[0][1] = gChildOf[2][1] = 1;
        printf("\nanniversary %d", Person(L"Anniversary Dinner"));
        gMarried[1] = 1; printf(" %d", Person(L"Anniversary Dinner"));
        gMoney = 39; printf(" money %d", Person(L"Anniversary Dinner"));         // $40 for dinner out
        gMoney = 40; printf(" %d", Person(L"Anniversary Dinner"));
        gMoney = 14; printf(" ice %d", Person(L"The Ice Cream Truck"));          // $15 for everyone's ice cream
        gEveryEventCanHappen = true;
        printf(" every %d", Person(L"The Ice Cream Truck"));                     // the price is never skipped
        gMoney = 100000; gMarried[1] = 0; gCareer[1] = 0; gChildOf[0][1] = gChildOf[2][1] = 0;
        printf(" %d %d %d\n", Person(L"The Handmade Card"), Person(L"Employee of the Month"), Person(L"Anniversary Dinner"));
        gEveryEventCanHappen = false;
        int news = 0, work = 0;                   // the woman with no job: never work news, so never the news' person
        for (int r = 0; r < 300; ++r) news += MxCanHappen(MX_NEWS) == 5;
        gCareer[1] = 3;
        for (int r = 0; r < 300; ++r) work += MxCanHappen(MX_NEWS) == 5;
        printf("news jobless %d job %d\n", news, work);
        return 0;
    }
    if (!wcscmp(what, L"history")) {              // what each event that happened hands the Family History DLL
        struct H {
            static void __cdecl Added(int kind, const char *title, int choice, int slot, const char *lines) {
                printf("H|%d|%s|%d|%d|", kind, title, choice, slot);
                for (const char *s = lines; *s; ++s) { if (*s == '\n') printf("\\n"); else putchar(*s); }
                printf("\n");
            }
        };
        gTestHistory = H::Added;
        gChoice = 0; MeHappen(Find(L"Pen Pal"), 3);
        gChoice = 1; MeHappen(Find(L"The Broken Sprinkler"), 5);
        gGameAnswer = -1;
        static VF2CustomEventsHost v3 = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestGamePopup };
        gHost = &v3;
        MeHappen(Find(L"Pen Pal"), 3);            // not shown: nothing happened, nothing logged
        return 0;
    }
    if (!wcscmp(what, L"money")) {                // Random Events Scale With Money, with a stand-in money DLL (+$500)
        if (argc < 3 || !LoadLibraryW(argv[2])) return 2;
        static const struct { const wchar_t *title; int choice, person; } kPlay[] = {
            { L"The Ice Cream Truck", 0, 3 }, { L"Fix-It Afternoon", 1, 5 }, { L"The Lost Tooth", 0, 3 },
            { L"Lost Tooth", 0, 3 }, { L"Lost Cat Found", 0, 5 }, { L"Neighborhood Yard Sale", 0, 5 },
            { L"Library Late Fee Amnesty", 0, 5 }, { L"Utility Rebate", 0, 5 }, { L"The Lemonade Stand", 0, 3 },
            { L"Anniversary Dinner", 0, 5 } };
        for (const auto &p : kPlay) {
            gChoice = p.choice;
            gEffectCount = 0;
            MeHappen(Find(p.title), p.person);
            for (int i = 0; i < gEffectCount; ++i)
                if (gEffects[i][0] == CE_MONEY) { printf("M|"); Put(p.title); printf("|%d\n", gEffects[i][1]); }
            gEffectCount = 0;
        }
        for (int r = 0; r < 64; ++r) {            // The Big Game, until it is lost (its second outcome: ice cream)
            gChoice = 0;
            gEffectCount = 0;
            MeHappen(Find(L"The Big Game"), 3);
            int lost = 0;
            for (int i = 0; i < gEffectCount; ++i)
                if (gEffects[i][0] == CE_MONEY) { printf("M|The Big Game|%d\n", gEffects[i][1]); lost = 1; }
            gEffectCount = 0;
            if (lost) break;
        }
        gMarried[1] = 1;                          // whether the family can pay: as the money will be made
        gMoney = 539; printf("A|%d", Person(L"Anniversary Dinner"));      // its $40 grows to $540
        gMoney = 540; printf(" %d", Person(L"Anniversary Dinner"));
        gMoney = 14; printf(" %d", Person(L"The Ice Cream Truck"));       // its button's $15 does not grow
        gMoney = 15; printf(" %d\n", Person(L"The Ice Cream Truck"));
        gMoney = 100000; gMarried[1] = 0;
        return 0;
    }
    if (!wcscmp(what, L"override")) {             // Pick an Event's override: only the time of day and the weather
        gTv = 0; gNight = 0; gWeather = 3;        // no TV, daytime, a storm
        int fire = Find(L"Fireflies"), snow = Find(L"Snow Day"), sunny = Find(L"Weather Gadget");
        printf("night %d %d %d\n", B200CustomEvents_MoreCan(fire), B200CustomEvents_MoreCanOverride(fire),
               B200CustomEvents_MoreCan(fire));  // the flag is off again after the call
        printf("weather %d %d %d %d\n", B200CustomEvents_MoreCan(snow), B200CustomEvents_MoreCanOverride(snow),
               B200CustomEvents_MoreCan(sunny), B200CustomEvents_MoreCanOverride(sunny));
        int tv = Find(L"Movie Night");
        printf("tv %d\n", B200CustomEvents_MoreCanOverride(tv));
        gMoney = 14;
        printf("money %d\n", B200CustomEvents_MoreCanOverride(Find(L"The Ice Cream Truck")));   // $15 it may take
        gMoney = 100000;
        gCount = 1;
        printf("two %d\n", B200CustomEvents_MoreCanOverride(Find(L"The Board Game Night")));
        gCount = 3;
        int girl = gAges[0];
        gAges[0] = 11 * 20;                       // no one of 5 to 10 at home
        printf("ages %d\n", B200CustomEvents_MoreCanOverride(Find(L"Lost Tooth")));
        gAges[0] = girl;
        gContentFilters = 1u << 7;                // F08: Pollen Day is all sickness
        printf("filters %d\n", B200CustomEvents_MoreCanOverride(Find(L"Pollen Day")));
        gContentFilters = 0;
        gChoice = 0;
        int done = gDone;
        int plain = B200CustomEvents_MorePlayIndex(fire);
        int forced = B200CustomEvents_MorePlayIndexOverride(fire);
        printf("play %d %d done %d after %d\n", plain, forced, gDone - done, B200CustomEvents_MoreCan(fire));
        printf("tvplay %d done %d\n", B200CustomEvents_MorePlayIndexOverride(tv), gDone - done);
        return 0;
    }
    if (!wcscmp(what, L"packs")) {                // Family Event Packs: the ini's key, then each way in, off and on
        static void *list[0x61];
        for (int i = 1; i < 0x61; ++i) list[i] = (void *)(size_t)(0x1000 + i);
        host.eventList = list; host.eventListEnd = 0x61;
        B200CustomEvents_Startup(&host);
        printf("ini %d %d\n", gMoreOn ? 1 : 0, gMePacksOn ? 1 : 0);
        gMoreOn = true;
        gMeReplacePercent = 100;
        int pack = Find(L"The Name That Fits"), plain = Find(L"Power Nap"), packs = 0;
        for (int i = 0; i < ME_COUNT; ++i) packs += gMoreEvents[i].pack ? 1 : 0;
        for (int on = 0; on < 2; ++on) {
            gMePacksOn = on != 0;
            int drawn = 0, natural = 0;
            for (int k = 0; k < 400; ++k) {       // natural popups: a pack event is never among those drawn
                int before = gDone;
                gLastTitle = 0;
                B200CustomEvents_Natural(2);
                natural += gDone - before;
                int shown = gLastTitle ? Find(gLastTitle) : -1;
                if (shown >= 0 && gMoreEvents[shown].pack) ++drawn;
            }
            int listed = 0;
            for (int n = 0; B200CustomEvents_MoreIndex(n) >= 0; ++n)
                if (B200CustomEvents_MoreIndex(n) < ME_COUNT && gMoreEvents[B200CustomEvents_MoreIndex(n)].pack) ++listed;
            printf("on %d count %d packs %d listed %d can %d plain %d person %d drawn %d natural %d play %d\n", on,
                   B200CustomEvents_MoreCount(), packs, listed, B200CustomEvents_MoreCan(pack),
                   B200CustomEvents_MoreCan(plain), MeCanHappen(gMoreEvents[pack]), drawn, natural > 0 ? 1 : 0,
                   B200CustomEvents_MorePlayIndexOverride(pack));
        }
        return 0;
    }
    if (!wcscmp(what, L"pick")) {                 // Pick an Event's lines, the filters, playing one
        char line[256];
        int n = B200CustomEvents_MoreCount();
        B200CustomEvents_MoreLabel(0, line, 256); printf("%d|%s|", n, line);
        B200CustomEvents_MoreLabel(n - 1, line, 256); printf("%s|", line);
        printf("%d\n", B200CustomEvents_MoreLabel(n, line, 256));
        gContentFilters = 1u << 7;                // F08: the sickness outcomes (Pollen Day is all sickness)
        printf("filtered %d\n", B200CustomEvents_MoreCount());
        gContentFilters = 0;
        gChoice = 0;
        int played = B200CustomEvents_MorePlay(1);
        printf("play %d done %d\n", played, gDone);
        gTray = 0;
        int tray = -1;
        for (int k = 0; k < n; ++k) { B200CustomEvents_MoreLabel(k, line, 256); if (strstr(line, "Wrong Address Package")) tray = k; }
        played = B200CustomEvents_MorePlay(tray);
        printf("cannot %d done %d\n", played, gDone);
        return 0;
    }
    if (!wcscmp(what, L"ingame")) {               // host version 3: every event in the game's own popup, fonts and all
        static VF2CustomEventsHost v3 = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestGamePopup };
        static VF2CustomEventsHost none = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, 0 };
        printf("nopopup %d\n", B200CustomEvents_Startup(&none));   // a version 3 host without its popup is refused
        gHost = &v3;
        gMoreOn = true;
        gTv = 1; gNight = 1; gWeeds = 8; gTrash = 1;
        int emails = 0;
        for (int k = 0; k < ME_COUNT; ++k)
            for (int c = 0; c < (gMoreEvents[k].page->choiceCount ? gMoreEvents[k].page->choiceCount : 1); ++c) {
                gGameAnswer = c;
                int before = gGamePopups;
                int r = MePlay(k, 5);
                if (r == CE_NOT_SHOWN || gGamePopups == before) ++gGameBad;
                emails += gMoreEvents[k].kind == 1 ? gGamePopups - before : 0;
            }
        printf("shown %d windows %d bad %d email %d\n", gGamePopups > 0, gWindows, gGameBad, gGameEmail == emails);
        // the game's popup could not show it: nothing at all happens (no effects, not counted), and no window instead
        gGameAnswer = -1;
        gEffectCount = 0;
        int done = gDone, shownAnyway = 0;
        for (int k = 0; k < ME_COUNT; ++k) if (MePlay(k, 5) != CE_NOT_SHOWN) ++shownAnyway;
        int pen = B200CustomEvents_MorePlayIndex(Find(L"Pen Pal"));
        int natural = 0;
        for (int r = 0; r < 200; ++r) natural += B200CustomEvents_Natural(1 + r % 2);
        printf("refused %d effects %d done %d play %d natural %d windows %d\n", shownAnyway, gEffectCount,
               gDone - done, pen, natural, gWindows);
        gGameAnswer = 0;
        printf("played %d windows %d\n", B200CustomEvents_MorePlayIndex(Find(L"Pen Pal")), gWindows);
        // More Events 2's mixers (The Family Trip, Milestone, Good News): the game's popup too, nothing when refused
        gMoney = 100000;
        int mixers = 0, mixersShown = 0, mixersRefused = 0, mixerEffects = 0;
        for (int i = ME_COUNT; i < ME_ALL; ++i) {
            int person = MeCanHappenAt(i);
            if (person < 0) continue;
            ++mixers;
            gGameAnswer = -1; gEffectCount = 0;
            mixersRefused += MeHappen(i, person) == 0;
            mixerEffects += gEffectCount;
            gGameAnswer = 0; int before = gGamePopups;
            mixersShown += MeHappen(i, person) == 1 && gGamePopups > before;
        }
        printf("mixers %d shown %d refused %d effects %d windows %d\n", mixers, mixersShown == mixers,
               mixersRefused == mixers, mixerEffects, gWindows);
        return 0;
    }
    if (!wcscmp(what, L"onepopup")) {             // the owner (12-08): every event ONE popup, e-mail or popup
        static VF2CustomEventsHost v3 = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestGamePopup };
        gHost = &v3;
        gMoreOn = true;
        gTv = 1; gNight = 1; gWeeds = 8; gTrash = 1; gMoney = 100000;
        int split = 0, okOnly = 0, okJoined = 0;
        for (int k = 0; k < ME_COUNT; ++k) {
            const CePage &pg = gMoreEvents[k].page[0];
            bool labelled = pg.choiceCount > 0 && pg.choices[0].label[0];
            for (int c = 0; c < (pg.choiceCount ? pg.choiceCount : 1); ++c) {
                gGameAnswer = c;
                int before = gGamePopups;
                if (MePlay(k, 5) == CE_NOT_SHOWN) continue;
                if (gGamePopups - before != 1) ++split;
                if (labelled) continue;
                ++okOnly;
                okJoined += gLastChoices == 0 && strstr(gLastText, "\n\n") != 0;
            }
        }
        printf("split %d okonly %d joined %d\n", split, okOnly > 0, okJoined == okOnly);
        // Report Card Day (an e-mail with only OK): the letter, then its result and effect line, in one popup
        gGameAnswer = 0;
        int before = gGamePopups;
        MePlay(Find(L"Report Card Day"), 3);
        const char *after = strstr(gLastText, "several at once.\"\n\n");
        printf("report %d %d %d\n", gGamePopups - before, gLastChoices,
               after && (strstr(after, "Straight A's!") || strstr(after, "Good grades")) && strstr(after, "happiness"));
        // The Family Trip: the offer, then the story or "(no effect)" in that same popup
        for (int choice = 0; choice < 2; ++choice) {
            gGameAnswer = choice; gEffectCount = 0;
            before = gGamePopups;
            int r = MxPlay(MX_TRIP, 5);
            printf("trip %d popups %d choices %d story %d none %d effects %d\n", r, gGamePopups - before, gLastChoices,
                   strstr(gLastResults[0], "\n\n") != 0 && strlen(gLastResults[0]) > 40,
                   strcmp(gLastResults[1], "(no effect)") == 0, gEffectCount);
        }
        printf("windows %d\n", gWindows);
        return 0;
    }
    if (!wcscmp(what, L"speed")) {                // the owner (2026-12-05): "the games freeze or get slow"
        // Pick an Event's list: the executable asks for the count and every line, then the pick's own calls; the
        // list is made once for the filters, never again for each line (it was 70 x 70 checks for one list)
        char line[256];
        int total = 0;
        for (int r = 0; r < 100; ++r) {
            int n = B200CustomEvents_MoreCount();
            for (int k = 0; k < n; ++k) total += B200CustomEvents_MoreLabel(k, line, 256) > 0;
            int index = B200CustomEvents_MoreIndex(n - 1);
            total += B200CustomEvents_MoreKind(index) + B200CustomEvents_MoreCan(index);
        }
        printf("lists %d lines %d\n", gTestListBuilds, total > 0);
        gContentFilters = 1u << 7;                // other filters: listed again, once
        int filtered = B200CustomEvents_MoreCount();
        for (int r = 0; r < 100; ++r) total += B200CustomEvents_MoreCount() == filtered;
        printf("filtered lists %d\n", gTestListBuilds);
        gContentFilters = 0;
        // a waiting custom pick, found again by its fingerprint: every event hashed once, never for each delivery
        static wchar_t titles[3][16] = { L"One", L"Two", L"Three" }, text[] = L"Page one.";
        static CePage page = { text, 0, 0 };
        gCustomEventsLoaded = true;
        gCustomEventCount = 3;
        for (int i = 0; i < 3; ++i) { gCustomEvents[i].title = titles[i]; gCustomEvents[i].pageCount = 1; gCustomEvents[i].pages = &page; }
        int check = B200CustomEvents_CustomCheck(2), found = 0;
        for (int r = 0; r < 100; ++r) found += B200CustomEvents_CustomFind(check) == 2;
        printf("found %d hashed %d\n", found, gTestFingerprints);
        // the same events as before the caches, under every Content Filter alone, none, all and mixed ones, switched
        // back and forth: main's MeListed (a walk for each ask) and CustomCheck (a hash for each ask), side by side
        unsigned masks[40];
        int m = 0, same = 1, listedTotal = 0;
        masks[m++] = 0;
        for (int b = 0; b < 32; ++b) masks[m++] = 1u << b;
        masks[m++] = 0xFFFFFFFFu; masks[m++] = 0x55555555u; masks[m++] = 0xAAAAAAAAu; masks[m++] = 0;
        for (int r = 0; r < 2; ++r)
            for (int j = 0; j < m; ++j) {
                gContentFilters = masks[j];
                int old = 0;
                for (int i = 0; i < ME_ALL; ++i) old += MeIsMixer(i) || !MeKeptOut(gMoreEvents[i]);
                same &= B200CustomEvents_MoreCount() == old;
                for (int n = -1; n <= ME_ALL; ++n) {
                    int want = -1, left = n;
                    for (int i = 0; n >= 0 && i < ME_ALL; ++i)
                        if ((MeIsMixer(i) || !MeKeptOut(gMoreEvents[i])) && left-- == 0) { want = i; break; }
                    same &= MeListed(n) == want;
                }
                listedTotal += old;
            }
        gContentFilters = 0;
        for (int i = -1; i <= 3; ++i) {
            int want = i >= 0 && i < 3 ? CeFingerprint(gCustomEvents[i].title, gCustomEvents[i].pages[0].text) : 0;
            same &= B200CustomEvents_CustomCheck(i) == want;
        }
        printf("same %d masks %d listed %d\n", same, m, listedTotal > 0);
        return 0;
    }
    return 1;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("more_events")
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


def run(harness, what: str, *extra: str) -> str:
    out = subprocess.run([str(harness), what, *extra], capture_output=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return out.stdout.decode("utf-8")


@pytest.fixture(scope="module")
def money_stand_in(harness):
    """A stand-in vf2moneyevents_b200.dll: B200MoneyEvents_Scale adds $500 to a gain or a loss (the rule with $5,000)."""
    tmp = harness.parent / "money"
    tmp.mkdir(exist_ok=True)
    src = tmp / "money.cpp"
    src.write_text('extern "C" __declspec(dllexport) int __cdecl B200MoneyEvents_Scale(int a) '
                   "{ return a > 0 ? a + 500 : a < 0 ? a - 500 : 0; }\n", encoding="utf-8")
    dll = tmp / "vf2moneyevents_b200.dll"
    bat = tmp / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /LD "{src}" /Fo"{tmp}\\\\" /Fe"{dll}" || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


def test_more_events_money_is_scaled_except_where_its_words_fix_it(harness, money_stand_in):
    got, afford = {}, None
    for line in run(harness, "money", str(money_stand_in)).splitlines():
        if line.startswith("M|"):
            _m, title, amount = line.split("|")
            got[title] = int(amount)
        elif line.startswith("A|"):
            afford = line[2:].split()
    assert got["The Ice Cream Truck"] == -15 and got["Fix-It Afternoon"] == -20   # the button's price
    assert got["The Lost Tooth"] == -1                                               # "Leave a Dollar Under the Pillow"
    assert got["Lost Tooth"] == 1                                                    # "a coin under the pillow"
    assert 15 <= got["Lost Cat Found"] <= 40                                         # "a small thank-you"
    assert 10 <= got["Neighborhood Yard Sale"] <= 60                                 # "your loose change"
    assert 5 <= got["Library Late Fee Amnesty"] <= 25                                # "every late fee"
    assert 520 <= got["Utility Rebate"] <= 545                                       # words that fix nothing: scaled
    assert 505 <= got["The Lemonade Stand"] <= 530
    assert got["Anniversary Dinner"] == -540
    assert got["The Big Game"] == -10                                                # "went out for ice cream anyway"
    # whether it can happen: Anniversary Dinner's $40 is $540 now; The Ice Cream Truck's $15 stays $15
    assert afford[:3] == ["-1", "5", "-1"] and afford[3] != "-1", afford


def test_the_ini_turns_it_on_and_a_version_1_host_never_does(harness):
    ini = harness.parent / "More Events.ini"
    ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nNotes=1\r\n")
    try:
        assert run(harness, "startup").split() == ["1", "1", "1", "0", "30", "1", "0"]   # no ReplacePercent: 30
        ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=1\r\n")
        assert run(harness, "startup").split()[:4] == ["1", "1", "0", "1"]
        # the replacement chance the patcher writes, kept to 0..100
        for written, read in ((b"50", "50"), (b"0", "0"), (b"100", "100"), (b"250", "100"), (b"-5", "0")):
            ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=0\r\nReplacePercent=" + written
                            + b"\r\n")
            assert run(harness, "startup").split()[4] == read, written
    finally:
        ini.unlink()
    assert run(harness, "startup").split()[:2] == ["1", "0"]


def test_who_and_needs_pick_the_right_person(harness):
    lines = run(harness, "who").splitlines()
    assert lines[0] == "child 3 teen 9 adult 5 anyone_count_ok 1"   # the girl of 8, the teen of 16, the woman of 30
    assert lines[1].startswith("tv -1 ") and not lines[1].endswith(" -1")
    assert lines[2].startswith("night -1 ") and not lines[2].endswith(" -1")
    snow = lines[3].split()
    assert snow[1] == "-1" and snow[2] == "3" and snow[4] == "-1" and snow[6] == "3"   # snow; not sunny; rain/storm
    assert lines[4].split()[1] != "-1" and lines[4].split()[2] == "-1"                # a full tray: no package
    assert lines[5] == "two -1 1"
    assert lines[6] == "tooth 3 -1"                                                   # 5 to 10: 8 yes, 11 no
    assert lines[7].split()[1:4] == ["1", "1", "1"] and lines[7].split()[4] == "-1"   # every event, but a TV still


def test_every_placeholder_is_filled_in_the_text_and_the_choices(harness):
    out = run(harness, "fill")
    talent = out[out.index("T|The Talent Show|"):out.index("T|The Talent Show|A ")]    # the text keeps its line breaks
    assert "Dear Lorna family, Zoë Smith has signed up for the talent show. She has not told us" in talent
    assert "{" not in talent
    fix = next(line for line in out.splitlines() if line.startswith("T|Fix-It Afternoon|"))
    assert "|Let Him Try|" in fix and "{" not in fix
    assert "\r\n" in out                                     # "\n" became the text box's own line break


def test_a_players_own_fixed_weeds_amount_is_kept(harness):
    """Codex on #576: a custom event's "Weeds: 5" compiles with no upper bound (b = 0); it stays 5, never a range."""
    effects = [tuple(int(v) for v in line.split("|")[1:]) for line in run(harness, "weeds").splitlines()
               if line.startswith("X|")]
    fixed, ranged = effects[0::2], effects[1::2]
    assert len(fixed) == len(ranged) == 16 and set(fixed) == {(12, 5, -1)}
    assert {e[1] for e in ranged} <= {3, 4, 5, 6} and len({e[1] for e in ranged}) > 1


def test_if_others_ranges_tray_weather_sock_and_groups(harness):
    out = run(harness, "effects").splitlines()
    effects = [tuple(int(v) for v in line.split("|")[1:]) for line in out if line.startswith("X|")]
    # Garden Club: at most 5 weeds pays $10; more than 5 nothing. The Mayor: $50 only with no weeds and no trash
    assert effects[0] == (1, 10, -1) and effects[1] == (1, 50, -1)
    garage = [e for e in effects if e[0] == 6]
    assert {e[2] for e in garage} == {3, 5}                  # "-5 energy everyone else": not the teen (slot 9)
    weeds = [e for e in effects if e[0] == 12]
    assert len(weeds) == 1 and 3 <= weeds[0][1] <= 6
    tray = [e for e in effects if e[0] == 16]
    assert len(tray) == 1 and 24 <= tray[0][1] <= 29
    weather = [e for e in effects if e[0] == 19]
    assert len(weather) == 1 and weather[0][1] in (2, 4)
    assert (17, 1, -1) in effects                            # Pen Pal: one sock picked up
    assert (18, 1, -1) in effects and (18, 2, -1) in effects  # TV Night's group; The Rare Bird's run to the yard


@pytest.mark.parametrize("percent", [None, "0", "50", "100"])
def test_natural_events_replace_the_chance_in_a_hundred_and_only_when_one_can(harness, percent):
    lines = run(harness, "natural", *([percent] if percent else [])).splitlines()
    assert "count!" not in lines
    rolls, email, popup, done = (int(v) for v in lines[0].split())
    chance = int(percent or "30") / 100                      # 30 by default (no ReplacePercent)
    for played in (email, popup):
        if chance in (0, 1):
            assert played == rolls * chance                  # 0%: never; 100%: every time one can happen
        else:
            assert chance - 0.03 < played / rolls < chance + 0.03
    assert done == email + popup                             # each one counts the game's two event achievements
    assert lines[1] == "nobody 0" and lines[2] == "off 0"


def test_the_mixers_trip_price_who_filters_and_effects(harness):
    out = run(harness, "mixers")
    lines = out.splitlines()
    costs = sorted(p.cost for p in me.TRIP_PLACES)
    purse = {int(l.split()[1]): l.split() for l in lines if l.startswith("purse ")}
    assert purse[0][3] == "0" and purse[0][5] == "-1"                           # no money: no trip
    assert purse[99][3] == "0" and purse[99][7] == "0"                          # the cheapest is $100
    assert purse[150][3] == "1" and int(purse[150][5]) <= 150                   # only the places it can pay for
    assert int(purse[150][7]) == sum(c <= 150 for c in costs)
    assert purse[100000][7] == str(len(costs)) and int(purse[100000][5]) == costs[-1] == 500
    codes = dict(zip(lines[-1].split()[1::2], (int(v) for v in lines[-1].split()[2::2])))
    effects = {}
    key = None
    for line in lines:
        if line.startswith(("go ", "not now ", "milestone ", "news ")):
            key = line.rsplit(" ", 1)[0]
            effects[key] = []
        elif line.startswith("X|") and key:
            effects[key].append(tuple(int(v) for v in line.split("|")[1:]))
    go = effects["go"]
    money = [e for e in go if e[0] == codes["money"]]
    assert len(money) == 1 and -500 <= money[0][1] <= -100
    assert sorted(e[2] for e in go if e[0] == codes["happiness"]) == [3, 5, 9]  # everyone
    assert {e[1] for e in go if e[0] == codes["happiness"]} == {20}
    assert {e[1] for e in go if e[0] == codes["energy"]} == {-10} and len([e for e in go if e[0] == codes["energy"]]) == 3
    assert effects["not now"] == []
    assert "|(no effect)" in out                                               # Maybe Next Year
    assert "|Maybe Next Year" in out and re.search(r"\|Go on the Trip \(\$\d+\)", out)
    who = next(l for l in lines if l.startswith("who ")).split()
    assert who[2] == "0"                                                        # every line fits the person's age
    work, school = who[4:7], who[8:11]                                          # the girl, the woman, the teen
    assert work == ["0", "500", "0"] and school == ["500", "0", "500"]          # work news for the adult only
    filt = next(l for l in lines if l.startswith("filters ")).split()
    assert int(filt[2]) > 0 and filt[4] == "0"
    milestone = effects["milestone"]
    assert (codes["happiness"], 15, 3) in milestone
    assert sorted(e[2] for e in milestone if e[1] == 5) == [3, 5, 9]
    adult = effects["news adult"]
    assert (codes["happiness"], 10, 5) in adult
    assert any(e[0] == codes["money"] and 25 <= e[1] <= 75 for e in adult)
    assert effects["news child"] == [(codes["happiness"], 15, 3)]
    sad = int(next(l for l in lines if l.startswith("bittersweet ")).split()[1])
    assert 0.22 < sad / 8000 < 0.28                                             # 1 time in 4
    assert "CeRandom(MX_PROMOTE_ONE_IN) == 0" in DLL and me.PROMOTE_ONE_IN == 5


AGE_FIXES = {   # fix/more-events-age-and-water: the owner's age rule (a child under 5 is still a baby)
    "E06": "child 6+ or teen", "E15": "anyone 5+", "E22": "teen 16+", "E23": "child 5+ or teen",
    "E24": "child 6+ or teen", "P01": "child 5+", "P02": "child 5+", "P09": "anyone 5+", "P16": "child 5+",
    "P21": "teen or adult", "P22": "child 5+", "P23": "anyone 5+", "P26": "anyone 10+", "P30": "age 16",
    "P31": "teen 17+", "P36": "child 5+ or teen",
}


def test_the_elder_is_45_the_age_of_the_old_head():
    # the owner's elder (2026-12-14): 45 or more, where the game itself draws the old head (900 age units)
    assert me.WHO["elder"] == (45, None) and me.age_bounds("elder") == (45, None)
    sites = (ROOT / "runtime" / "native" / "b200headlook" / "b200headlook_sites.h").read_text(encoding="utf-8")
    assert re.search(r"#define HL_OLD_HEAD_UNITS 0x384\b", sites) and 45 * 20 == 0x384
    assert sorted(ev.more.id for ev in me.all_events() if ev.more.who == "elder") == ["P46", "P48", "P56", "P61"]
    rows = re.findall(r"^    \{ TRN\(L\"[^\"]*\"\), \d, (-?\d+), (-?\d+), .*// (\w\d\d)$", INC.read_text(encoding="utf-8"), re.M)
    assert {eid: (int(lo), int(hi)) for lo, hi, eid in rows if eid in ("P46", "P48", "P56", "P61")} == {
        "P46": (900, -1), "P48": (900, -1), "P56": (900, -1), "P61": (900, -1)}


def test_the_age_limited_events_and_lines_are_the_fixes():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: by_id[eid].more.who for eid in AGE_FIXES} == AGE_FIXES
    assert me.age_bounds("age 16") == (16, 17) and me.age_bounds("teen 17+") == (17, 19)
    road = next(p for p in me.TRIP_PLACES if p.name == "a road trip")
    assert road.funny.who == "anyone 5+" and "are we there yet" in road.funny.text
    assert sorted(p.name for p in me.TRIP_PLACES if p.funny.who == "anyone") == ["the aquarium", "the beach", "the zoo"]
    assert [p.name for p in me.TRIP_PLACES if "F22" in p.content] == [
        "a tropical island", "a water park", "the beach", "a lake cabin", "a cruise"]
    assert set(by_id["E13"].content) == {"F22"}
    assert [x.text for x in me.MILESTONE_LINES if "F22" in x.content] == ["learned to swim without the floaties"]


def test_an_age_limited_event_or_line_never_picks_a_baby_and_deep_water_is_filtered(harness):
    out = run(harness, "ages").splitlines()
    picks = {line.split("|")[1]: int(line.split("|")[2]) for line in out if line.startswith("E|")}
    by_id = {ev.more.id: ev for ev in me.events_for("VF2")}
    for eid in AGE_FIXES:
        assert picks[by_id[eid].title] == 0, eid                       # never the baby of 3
    for eid in ("E02", "P24", "P15"):                                   # an event for anyone: the baby too, sometimes
        assert picks[by_id[eid].title] > 0, eid
    trip = next(line for line in out if line.startswith("trip baby ")).split("|")
    assert int(trip[0].split()[2]) > 0                                  # the baby may be the trip's person ...
    assert sorted(trip[1:]) == ["the aquarium", "the beach", "the zoo"]  # ... only where the funny line fits any age
    assert "named 0" in out                                             # no opening or closing has the baby talk
    assert not next(line for line in out if line.startswith("alone trip ")).endswith(" -1")
    water = next(line for line in out if line.startswith("water ")).split()
    assert water[1] == "-1" and water[3] == "11" and water[5] == "0"   # F22: Old Photo Found, 5 places, the swim
    dry = next(line for line in out if line.startswith("dry ")).split()
    assert dry[1] != "-1" and dry[3] == "16"


def test_the_new_age_checks_reach_the_trip_text_and_sweet_sixteen(harness):
    # Mutation check of #603: a trip played for a baby never has her talk (the opening and closing drawn for her),
    # and Sweet Sixteen is for someone who is 16, not any teen.
    out = run(harness, "ages").splitlines()
    talk = next(line for line in out if line.startswith("trip talk ")).split()
    assert talk[3] == "0" and int(talk[5]) > 0
    assert "sixteen -1 9" in out


def test_src_and_work_hold_the_same_more_events():
    # the tests read work/ first (sys.path): the two copies are one file, CRLF in the checkout
    src = (ROOT / "src" / "vf2_more_events.py").read_bytes().replace(b"\r\n", b"\n")
    assert src == (ROOT / "work" / "vf2_more_events.py").read_bytes().replace(b"\r\n", b"\n")


PERSON_NEEDS = {   # fix/more-events-needs-child: what an event's words take for granted about its person
    "E21": ("their child 5+",), "E26": ("a job",), "E27": ("a job",), "E28": ("a job",),
    "P38": ("a job", "their child 5+"), "P33": ("two people", "a spouse at home"),
    "P44": ("their child 5+",),                  # The Parent Who Wanted to Understand: "Hug Your Child First"
    "P47": ("a job",),                           # A New Name at Work: "at work"
    "P50": ("a spouse at home",),                # The Couple and the New Name: "(Spouse) has been thinking"
    "P51": ("single",),                          # Happy Without Romance: "when (Name) will settle down"
    "P55": ("single",),                          # A Close Friend: feelings for a friend, never someone married
    "P56": ("a same-sex spouse at home",),       # Still Sweethearts: "(Name) and (Spouse)", two elders
    "P57": ("a same-sex spouse at home",),       # Renewing Their Vows: "vows"
    "P58": ("their child 5+", "a same-sex spouse at home"),   # Family Day at School: "the kids", "(Spouse)"
    "P63": ("a spouse at home",),                # Changing Together: "(Name) and (Spouse)"
    "P64": ("a spouse at home",),                # New to the Family, New Name: "Since marrying (Spouse)"
}


def test_an_event_needs_what_its_words_take_for_granted_and_the_money_it_takes():
    by_id = {ev.more.id: ev for ev in me.all_events()}
    assert {eid: by_id[eid].more.needs for eid in PERSON_NEEDS} == PERSON_NEEDS
    assert {eid: me.money_needed(ev) for eid, ev in by_id.items() if me.money_needed(ev)} == {
        "P01": 15, "P20": 20, "P27": 1, "P33": 40, "P36": 10}
    # the DLL reads them itself: the executable is unchanged (no query beyond ME_Q_MONEY, 9)
    query = func(gen_block(), "static int __cdecl VF2CustomEventsQuery(int what, int slot) {")
    assert "case 9:" in query and "case 10:" not in query and "VF2MoreEvents" + "ChildOf" not in gen_text()
    src = DLL.replace("\r\n", "\n")
    for what in ("ME_Q_CAREER", "ME_Q_MARRIED", "ME_Q_CHILD_OF", "ME_Q_SPOUSE"):
        assert f"gHost->query({what}" not in src and f"gMeFact({what}" in src
    assert "static int (__cdecl *gMeFact)(int what, int slot) = MeFactFromGame;" in src
    # the Family Tree's address: only Last Names' proven FAMILY_TREE pins, each found once, all the same address
    assert '#include "../b200lastnames/b200lastnames_sites.h"' in src
    tree = func(src, "static unsigned char *MeFindTree() {")
    assert "ev.site != LN_SITE_FAMILY_TREE || ev.kind != 'A'" in tree and "if (hits != 1) return 0;" in tree
    assert "(tree && tree != v)) return 0;" in tree
    # only a recorded marriage: the executable's same-sex fallback pair also pairs an open or abandoned proposal
    assert "VF2MarriagePair(" not in src
    spouse = func(src, "static int MeSpouseAtHome(int slot) {")
    assert "MeHome(other)" in spouse and "if (slot == a || slot == b) return -1;" in spouse
    # then an earlier generation's couple (each slot checked with its record's name), and only then the log
    walk = spouse.index("for (int g = MeGenerations() - 1; g >= 1; --g) {")
    assert walk < spouse.index("int p = MeRecordedAtHome(old, 0), q = MeRecordedAtHome(old, 1);") < \
        spouse.index("return MeLoggedSpouseAtHome(slot);")
    recorded = func(src, "static int MeRecordedAtHome(const unsigned char *rec, int place) {")
    assert "MeVillager(slot)" in recorded and "MeSameName(peep, v + ME_V_NAME)" in recorded
    # someone outside the recorded couple (an earlier generation's parent): the spouse the Family History log last named
    logged = func(src, "static int MeLoggedSpouseAtHome(int slot) {")
    assert 'MeHistory("B200History_LoggedSpouse")' in logged and "gHost->people(" in logged


def _matrix_family_tree(exe: bytes) -> int:
    """MeFindTree, in Python: every FAMILY_TREE pin of b200lastnames_sites.h found exactly once in the executable's
    code, all naming the same address (0: refused)."""
    import pefile
    header = (ROOT / "runtime" / "native" / "b200lastnames" / "b200lastnames_sites.h").read_text(encoding="utf-8")
    arrays = {n: bytes(int(b, 16) for b in body.split(", "))
              for n, body in re.findall(r"static const unsigned char (\w+)\[\] = \{ ([^}]*) \};", header)}
    pins = re.findall(r'\{ "\w+", \d+u, (\w+), (\w+) \}', header)
    evidence = [(int(p), int(o, 16)) for p, o in re.findall(r"\{ LN_SITE_FAMILY_TREE, 'A', (\d+), 0x([0-9A-F]+)u \}",
                                                             header)]
    pe = pefile.PE(data=exe, fast_load=True)
    code = [(pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress, s.get_data()) for s in pe.sections
            if s.Characteristics & 0x20000000]
    tree = 0
    for pin, offset in evidence:
        pattern, mask = arrays[pins[pin][0]], arrays[pins[pin][1]]
        rx = re.compile(b"".join(b"." if m else re.escape(bytes([b])) for b, m in zip(pattern, mask)), re.S)
        hits = [(va, m.start()) for va, data in code for m in rx.finditer(data)]
        if len(hits) != 1:
            return 0
        va, at = hits[0]
        data = next(d for v, d in code if v == va)
        value = struct.unpack_from("<I", data, at + offset)[0]
        if not 0 <= value - pe.OPTIONAL_HEADER.ImageBase < pe.OPTIONAL_HEADER.SizeOfImage or (tree and tree != value):
            return 0
        tree = value
    return tree


def test_the_family_tree_is_found_in_every_matrix_executable():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    if not pattern:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix executables")
    import glob
    exes = sorted(glob.glob(pattern))
    assert exes
    found = {Path(exe).parent.name: _matrix_family_tree(Path(exe).read_bytes()) for exe in exes}
    assert all(found.values()), [name for name, tree in found.items() if not tree]


def test_the_person_has_what_the_words_take_for_granted(harness):
    out = run(harness, "needs").splitlines()
    assert out[0] == "card 5 5 -1 -1"            # a child of hers, 5 or more, at home: the boy will do; none, no card
    assert out[1] == "job 5 -1 presentation -1 5 -1"
    third = out[2].split()   # Every Random Event Can Happen skips ages and needs (anyone may be picked), never the price
    assert third[:9] == ["anniversary", "-1", "5", "money", "-1", "5", "ice", "-1", "every"]
    assert third[9] == "-1" and all(int(slot) in (3, 5, 9) for slot in third[10:13])
    news = out[3].split()
    assert news[2] == "0" and int(news[4]) > 0


def test_the_dll_reads_the_job_the_spouse_and_the_children_itself(harness):
    # MeFactFromGame against stand-in villagers and a stand-in Family Tree record (the harness has no pins: no tree)
    assert run(harness, "facts").splitlines() == [
        "tree 0",
        "names 1 1 0 1",          # the mother by name; Bo by his head and body; not once his look changed; as Ann's spouse
        "married 1 1 0 0 0",      # the recorded couple; not the child; not with Bo away; not with one parent recorded
        "others 0 0",             # named parents who are not theirs: never theirs by a look
        "adopted 0 1 1 0 1 0",    # no names: only the Family Tree (six, or Up to 28 Children's); a dead parent no more
        "career 0 1 2 3 -1 -1",   # CareerType's own bands; nothing read for a villager that is not the member it says
    ]


# ---------------------------------------------------------------- plan step 5: couples and {spouse}
EVENT = """Event: Test
Id: P99
Games: VF1, VF2
Kind: Popup
Who: adult
{needs}Text: (Name) and (Spouse) take a walk.
Choice: Go
Outcome: 1
Result: They enjoy it. (no effect)
"""


def _parsed(needs: str):
    return me.checked(ce.parse(EVENT.format(needs=needs), "More Events", more=me.MoreSyntax))[0]


def test_the_new_needs_and_the_spouse_placeholder():
    assert me.NEEDS["single"] == 10 and me.NEEDS["a same-sex spouse at home"] == 11
    assert me.PLACEHOLDERS["(Spouse)"] == "{spouse}"
    assert me.with_placeholders("(Name) and (Spouse) renew their vows.") == "{name} and {spouse} renew their vows."
    words = {n: me.describe(_parsed(f"Needs: {n}\n"), "VF2") for n in me.NEEDS}   # a missing word: KeyError
    assert "needs no spouse (an adult)" in words["single"]
    assert "needs their same-sex spouse at home" in words["a same-sex spouse at home"]


def test_an_event_that_names_the_spouse_needs_one_at_home():
    bare = _parsed("")
    assert not bare.ok and any("(Spouse)" in p for p in bare.problems)
    for need in ("a spouse at home", "a same-sex spouse at home"):
        ev = _parsed(f"Needs: {need}\n")
        assert ev.ok and me.uses_spouse(ev)
    with pytest.raises(AssertionError):
        me.check_spouse_needs(bare)                       # the native table refuses one without


def test_the_need_bits_are_the_same_in_python_and_the_dll():
    src = DLL.replace("\r\n", "\n")
    first = src.split("enum { ME_NEED_TV = 1, ", 1)[1].split("};", 1)[0]
    names = ["TV"] + [n.strip().removeprefix("ME_NEED_") for n in first.split("//")[0].split(",") if n.strip()]
    bits = {name: k + 1 for k, name in enumerate(names)}
    bits.update({k: int(v) for k, v in re.findall(r"ME_NEED_(\w+) = (\d+)", src) if k != "TV"})
    assert bits == {"TV": me.NEEDS["tv"], "NIGHT": me.NEEDS["night"], "TWO_PEOPLE": me.NEEDS["two people"],
                    "RAIN_OR_STORM": me.NEEDS["rain or storm"], "SNOW": me.NEEDS["snow"],
                    "NORMAL_OR_SUNNY": me.NEEDS["normal or sunny"], "CHILD": me.NEEDS["their child 5+"],
                    "JOB": me.NEEDS["a job"], "SPOUSE": me.NEEDS["a spouse at home"], "SINGLE": me.NEEDS["single"],
                    "SAME_SEX_SPOUSE": me.NEEDS["a same-sex spouse at home"]}


def test_every_random_event_can_happen_never_skips_the_couple_needs():
    src = DLL.replace("\r\n", "\n")
    hold = func(src, "static bool MePersonNeedsHold(const MeInfo &m, int person, const int *people, int n, bool every) {")
    skip = hold.index("if (every) return true;")
    for check in ("MeNeeds(m, ME_NEED_SINGLE) && !MeSingle(person)",
                  "MeNeeds(m, ME_NEED_SAME_SEX_SPOUSE) && !MeSameSexSpouse(person)",
                  "MeNeeds(m, ME_NEED_SPOUSE) && MeUsesSpouse(m) && MeSpouse(person) < 0"):
        assert hold.index(check) < skip, check
    assert skip < hold.index("MeNeeds(m, ME_NEED_JOB)")
    can = func(src, "static int MeCanHappen(const MeInfo &m) {")
    assert "MePersonNeedsHold(m, people[i], people, n, every)" in can
    # the recorded sex of both (ME_Q_GENDER: +0x6A58), never the gender presentation
    same = func(src, "static bool MeSameSexSpouse(int person) {")
    assert "gHost->query(ME_Q_GENDER, person), theirs = gHost->query(ME_Q_GENDER, s)" in same
    assert "return mine >= 0 && mine == theirs;" in same
    assert "gHost->query(ME_Q_AGE, person) >= 380 && MeSpouse(person) < 0" in func(src, "static bool MeSingle(")
    # the spouse: the Family Tree's couple record (a same-sex marriage is in it), never the executable's fallback pair
    assert "if (what == ME_Q_SPOUSE) return MeVillager(slot) ? MeSpouseAtHome(slot) : -1;" in src
    assert "VF2MarriagePair(" not in src
    # the generator writes the same-sex couple into that record: Accept's finalization through UpdateParents
    gen = gen_text()
    assert "patch_marriage_finalization_for_same_sex(manifest)\n" in gen
    assert "CFamilyTree::UpdateParents" in func(gen, "def patch_marriage_finalization_for_same_sex(manifest):")
    # {spouse}: filled only when the words have it, by the whole name
    fill = func(src, "static wchar_t *MeFill(const wchar_t *text, int person) {")
    assert 'L"{spouse}"' in fill and 'if (wcsstr(text, L"{spouse}")) MeSpouseName(' in fill
    assert "PersonName(s, out, cap);" in func(src, "static void MeSpouseName(")   # the stored name, as {name}


SAME_SEX_WORDS = re.compile(r"(?i)\btwo moms\b|\btwo dads\b|\bvows\b")


def test_an_event_about_a_same_sex_couple_at_home_needs_one():
    """The words taken for granted (VF1 test_more_events.TAKEN_FOR_GRANTED, the shared text): "two moms", "two dads"
    and "vows" in an event's title, text or choices are about the family's own same-sex couple. The couple's own events
    say who it is with (Spouse) rather than those words (Still Sweethearts, Family Day at School)."""
    assert "a same-sex spouse at home" in me.NEEDS
    for ev in me.all_events():
        page = ev.pages[0]
        words = " ".join([ev.title, page.text] + [c.label for c in page.choices])
        has = "a same-sex spouse at home" in ev.more.needs
        assert not SAME_SEX_WORDS.search(words) or has, ev.more.id
        assert not has or me.uses_spouse(ev), ev.more.id


def test_couples_and_the_spouse_name_in_the_dll(harness):
    out = run(harness, "couples").splitlines()
    assert out[0] == "couple same=5,9 single=- spouse=5,9"   # Ann and Bea, two women at home; Cy is a child
    assert out[1] == "mixed same=- spouse=5,9"                # a man and a woman: not a same-sex couple
    assert out[2] == "away same=- single=5 named=-"           # Bea gone: Ann is single, and has no one to name
    assert out[3] == "unmarried single=5,9 same=-"
    # Every Random Event Can Happen skips "a spouse at home" only for an event that does not name the spouse
    assert out[4] == "every single=- same=5,9 spouse=3,5,9 named=5,9 mixed=- away=-"
    assert out[5] == "F|Ann and Bea renew their vows."
    assert out[6] == "F|Ann smiles at Bea."
    assert out[7] == "F|Cy and someone"
    assert out[8] == "C|Bea gains 5 happiness."              # Custom Events' {name}: the name the save holds
    # With a whole name in the Names file the text still holds the stored name, once per placeholder: the Unicode DLL
    # draws each short form as its whole name (b200names.inc Expand), as VV does (story_graph.inc fills the stored
    # short form; long_names.inc / text_hooks.inc draw it whole). Never the whole name too, so never twice.
    assert out[9] == "F|Ann and Bea renew their vows."
    assert out[10] == "F|Ann smiles at Bea."
    assert out[11] == "C|Bea gains 5 happiness."
    assert len(out) == 12 and not any("Beatrix" in line for line in out)


UNICODE_DLL = ROOT / "runtime" / "native" / "b200unicode"


def test_name_and_spouse_are_the_stored_names_the_unicode_dll_draws_whole():
    """VV's way: {name} and {spouse} put in the name the save holds (a short form for a longer name), and the Unicode
    DLL draws and measures each short form as its whole name from the Names file. The text never holds the whole name
    as well, so it is drawn once, never twice; the buffers keep room for a whole name (the name boxes' 1,200 bytes)."""
    src = DLL.replace("\r\n", "\n")
    assert "WholeName" not in src
    names, spouse = func(src, "static void MeNames("), func(src, "static void MeSpouseName(")
    named = func(src, "static wchar_t *CeWithName(")
    fill = func(src, "static wchar_t *MeFill(const wchar_t *text, int person) {")
    assert "PersonName(person, name, cap);" in names and "PersonName(s, out, cap);" in spouse
    assert "PersonName(person, name, CE_WHOLE_NAME)" in named
    for body in (names, spouse, named, fill):
        assert "LogName" not in body and "MeHistory(" not in body
    # the draw step: DrawString, GetWidth and DrawStringJustified expand short forms (b200unicode.cpp) ...
    uni = (UNICODE_DLL / "b200unicode.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    for hook in ("static void __fastcall UniDrawString(", "static int __fastcall UniGetWidth(",
                 "static int __fastcall UniDrawJustified("):
        assert "Expand(" in func(uni, hook), hook
    # ... and only a short form: a text with no "..." is drawn as it is (a whole name is never expanded again), and the
    # short form's start is taken out before its whole name goes in (never both)
    expand = func((UNICODE_DLL / "b200names.inc").read_text(encoding="utf-8").replace("\r\n", "\n"),
                  "static const unsigned char *Expand(")
    assert "if (!mark) return 0;" in expand
    assert expand.index("o -= bestLen - 3;") < expand.index("for (unsigned j = 0; j < wc; ++j) ocps[o++] = wcps[j];")
    assert "[64]" not in fill and "MeNames(person, name, family, CE_WHOLE_NAME)" in fill
    assert "[64]" not in func(src, "static wchar_t *CeWithName(") and "[128]" not in func(src, "static wchar_t *CeWithName(")
    assert re.search(r"enum \{ CE_WHOLE_NAME = 1300 \};", src)
    # the filled text is allocated at its exact length (each placeholder's word, a line break 2), never the text's
    # length times the longest word
    assert "wcslen(text) * (longest + 2)" not in fill and "longest" not in fill
    assert fill.index("size_t cap = 1;") < fill.index("wchar_t *out = (wchar_t *)malloc(cap * sizeof(wchar_t));")


def test_a_spouse_at_home_is_one_rule_in_every_generation_in_the_dll(harness):
    """Needs 9 and 11 and {spouse} share one rule (the main PC's ruling; VV keeps no marriage, so it has no such need):
    anyone with a living spouse at home, any generation. The DLL's REAL walk of the Family Tree's earlier records
    (MeFactFromGame, never the harness's ME_Q_SPOUSE stand-in), with no Family History DLL: the grandparents who live
    on after a Next Generation are a couple, never "single"; a record whose slot holds someone else is nobody's."""
    out = run(harness, "elders").splitlines()
    assert out[0] == "elders single=3 same=5,9 spouse=5,9 named=5,9 married 1 1 0"
    assert out[1] == "F|Bea and Ann"
    assert out[2] == "mixed same=- spouse=5,9"
    assert out[3] == "stale single=3,5,9 same=-"
    assert out[4] == "widowed single=3,5,9 spouse=-"


def test_a_title_never_holds_a_placeholder():
    """A title is shown as it is written (native_table writes it as is): a name in it would show as "(Spouse)"."""
    for title in ("(Spouse)'s Birthday", "(Name) Wins", "Dinner for {spouse}"):
        ev = me.checked(ce.parse(EVENT.format(needs="Needs: a spouse at home\n").replace("Event: Test", f"Event: {title}"),
                                 "More Events", more=me.MoreSyntax))[0]
        assert not ev.ok and any(p.startswith("Event: the title is shown as written") for p in ev.problems), \
            (title, ev.problems)
    assert not any(me.title_problem(ev) for ev in me.all_events())


def test_single_never_goes_with_a_spouse_need():
    """"single" and a spouse need can never both hold: such an event could never be cast."""
    for other in ("a spouse at home", "a same-sex spouse at home"):
        for needs in (f"Needs: single\nNeeds: {other}\n", f"Needs: {other}\nNeeds: single\n"):
            ev = _parsed(needs)
            assert not ev.ok and f"Needs: single can't go with Needs: {other} (nobody is both)" in ev.problems, \
                ev.problems
    assert not any(me.needs_problem(ev) for ev in me.all_events())


def test_no_mixer_line_names_the_spouse(monkeypatch):
    """A mixer has no needs, so (Spouse) in any of its lines could name nobody: the native table refuses it."""
    import dataclasses
    assert me.mixer_problems() == []
    me.mixer_table("VF2")
    monkeypatch.setattr(me, "TRIP_TITLES", me.TRIP_TITLES + (me.Line("(Name) and (Spouse) Get Away"),))
    assert me.mixer_problems() == ["(Name) and (Spouse) Get Away"]
    with pytest.raises(AssertionError):
        me.mixer_table("VF2")
    monkeypatch.undo()
    place = me.TRIP_PLACES[0]
    monkeypatch.setattr(me, "TRIP_PLACES", (dataclasses.replace(place, souvenir="mug for {spouse}"),) + me.TRIP_PLACES[1:])
    assert me.mixer_problems() == ["mug for {spouse}"]
    with pytest.raises(AssertionError):
        me.mixer_table("VF2")


def test_a_translation_keeps_the_englishs_names():
    """The DLL checks the English for {spouse} (MeUsesSpouse) but shows the translation (TRW): the translation format
    already refuses a translation that adds or drops a {...} name, so the two always name the same people."""
    import vf2_translation_format as tf
    english = "{name} and {spouse} take a walk."
    assert tf.check_translation(english, "{name} et {spouse} se promènent.", "fr")[0] == []
    assert "missing {spouse}" in tf.check_translation(english, "{name} se promène.", "fr")[0]
    assert "{spouse} is not in the English" in tf.check_translation("{name} takes a walk.", "{name} et {spouse} se promènent.",
                                                                    "fr")[0]


def test_work_news_needs_a_job():
    work = [x.text for x in me.NEWS_LINES if x.flag & me.MX_FLAG_WORK]
    assert len(work) == 5
    assert [x.text for x in me.NEWS_LINES if me.fits(x, 30, job=False)] == []      # an adult with no job: no news
    assert [x.text for x in me.NEWS_LINES if me.fits(x, 30)] == work


def test_pick_an_event_lines_filters_and_refunds(harness):
    lines = run(harness, "pick").splitlines()
    n, first, last, past = lines[0].split("|")
    assert int(n) == 98 and first == "Email Event: The Garden Club Newsletter"
    assert last == "Email Event: Good News From School / Work" and past == "0"   # the mixers come last
    assert lines[1] == "filtered 97"                         # Pollen Day's only outcome is a sickness (F08)
    assert lines[2] == "play 1 done 1"
    assert lines[3] == "cannot 0 done 1"                     # can't happen now: nothing, and the price comes back


def test_without_the_family_event_packs_row_no_pack_event_is_drawn_listed_or_played(harness):
    ini = harness.parent / "More Events.ini"
    ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=0\r\nFamilyEventPacks=1\r\n")
    try:
        assert run(harness, "packs").splitlines()[0] == "ini 1 1"
        ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=0\r\n")   # no key: off
        lines = run(harness, "packs").splitlines()
    finally:
        ini.unlink()
    assert lines[0] == "ini 1 0"
    off, on = (dict(zip(line.split()[::2], map(int, line.split()[1::2]))) for line in lines[1:3])
    packs = sum(1 for ev in me.events_for("VF2") if ev.more.pack)
    assert off["packs"] == on["packs"] == packs
    # off: the list is the rest, no pack event can happen, none is drawn, a kept pick is not played
    assert (off["count"], off["listed"], off["can"], off["person"], off["drawn"], off["play"]) == (
        on["count"] - packs, 0, 0, -1, 0, 0)
    assert off["plain"] == on["plain"] == 1 and off["natural"] == on["natural"] == 1
    # on (with More Events): all of them listed, and they can happen and be drawn
    assert (on["listed"], on["can"], on["play"]) == (packs, 1, 1) and on["person"] >= 0 and on["drawn"] > 0


def test_pick_an_events_override_skips_only_the_time_of_day_and_the_weather(harness):
    """The reviewer on #680 (VV's VvfpMoreIslandEventsPickInfoOverride): B200CustomEvents_MoreCanOverride and
    MorePlayIndexOverride skip only the night and weather needs; a TV, the money the event may take, two people, the
    Who: ages and the Content Filters still keep an event out; the flag is off again after every call."""
    lines = run(harness, "override").splitlines()
    assert lines[0] == "night 0 1 0"
    assert lines[1] == "weather 0 1 0 1"
    assert lines[2:7] == ["tv 0", "money 0", "two 0", "ages 0", "filters 0"], lines
    assert lines[7] == "play 0 1 done 1 after 0"
    assert lines[8] == "tvplay 0 done 1"


def test_with_the_games_popup_no_event_ever_gets_a_windows_window(harness):
    """The owner: every island event is drawn in the game's own fonts. With host version 3 every More Events popup and
    e-mail goes to the executable's in-game popup (never this DLL's Windows window); when the game can't show one,
    nothing happens at all (no effects, not counted), and still no window."""
    lines = run(harness, "ingame").splitlines()
    assert lines[0] == "nopopup 0"
    assert lines[1] == "shown 1 windows 0 bad 0 email 1"
    assert lines[2] == "refused 0 effects 0 done 0 play 0 natural 0 windows 0"
    assert lines[3] == "played 1 windows 0"
    mixers = lines[4].split()
    assert int(mixers[1]) == 3 and mixers[2:] == ["shown", "1", "refused", "1", "effects", "0", "windows", "0"], lines[4]



def test_every_event_is_one_popup_its_result_in_the_same_popup(harness):
    """The owner (2026-12-08): "all this should be in a single popup, with scrollbars ... no matter if email or popup
    event ... use vvs approach". Every More Events event is one call to the game's popup: with choices each result
    follows the click in it; with only OK the result and its effect lines are under the text (Report Card Day was a
    letter, then a second popup "straight A's!"); The Family Trip's story or "(no effect)" follows its offer there."""
    lines = run(harness, "onepopup").splitlines()
    assert lines[0] == "split 0 okonly 1 joined 1"
    assert lines[1] == "report 1 0 1"
    go, not_now = lines[2].split(), lines[3].split()
    assert go[:10] == ["trip", "0", "popups", "1", "choices", "2", "story", "1", "none", "1"], lines[2]
    assert int(go[11]) > 0                                                      # the price, happiness, tiredness
    assert not_now == ["trip", "1", "popups", "1", "choices", "2", "story", "1", "none", "1", "effects", "0"]
    assert lines[4] == "windows 0"
    for words in ("if (!labelled && results[pick][0]) CeAsk(title, results[pick]",
                  "MxShow(MX_TRIP, gMixers[MX_TRIP].title, none, person, 0)"):
        assert words not in DLL                                                 # no second popup left


# ===================================================================== translated where shown
STUB_TR = r"""
#include <windows.h>
// A stand-in vf2tr_b200.dll: every text it is asked for comes back as "@@" and the English, and it remembers each.
static const wchar_t *gAsked[1 << 14];
static int gCount;
extern "C" __declspec(dllexport) const wchar_t *__cdecl B200Tr_TextW(const wchar_t *english) {
    size_t n = lstrlenW(english);
    wchar_t *out = (wchar_t *)HeapAlloc(GetProcessHeap(), 0, (n + 3) * sizeof(wchar_t));
    if (!out) return english;
    out[0] = L'@'; out[1] = L'@';
    memcpy(out + 2, english, (n + 1) * sizeof(wchar_t));
    for (int i = 0; i < gCount; ++i) if (gAsked[i] == english) return out;   // each text once
    if (gCount < (1 << 14)) gAsked[gCount++] = english;
    return out;
}
extern "C" __declspec(dllexport) int __cdecl StubCount() { return gCount; }
extern "C" __declspec(dllexport) const wchar_t *__cdecl StubAsked(int i) { return gAsked[i]; }
"""


@pytest.fixture(scope="module")
def stub_tr(harness):
    src = harness.parent / "stub_tr.cpp"
    src.write_text(STUB_TR, encoding="utf-8")
    dll = harness.parent / "vf2tr_b200.dll"
    bat = harness.parent / "build_stub.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /W4 /WX /LD "{src}" /Fo"{harness.parent}\\\\" /Fe"{dll}" '
                   "/link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


GENDER_STAND_IN = r"""
#include <windows.h>
// vf2gender_b200.dll, installed and started: every family member's presentation is known and can be set
extern "C" __declspec(dllexport) int __cdecl B200Gender_SetPresentation(int, int) { return 1; }
extern "C" __declspec(dllexport) int __cdecl B200Gender_Presentation(int) { return 0; }
"""


@pytest.fixture(scope="module")
def gender_stand_in(harness):
    folder = harness.parent / "gender"
    folder.mkdir(exist_ok=True)
    src = folder / "gender_stand_in.cpp"
    src.write_text(GENDER_STAND_IN, encoding="utf-8")
    dll = folder / "vf2gender_b200.dll"
    bat = folder / "build_gender.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /W4 /WX /LD "{src}" /Fo"{folder}\\\\" /Fe"{dll}" '
                   "/link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return dll


def test_every_text_is_translated_where_it_is_shown_each_by_its_own_english(harness, stub_tr, gender_stand_in):
    """With a Translations DLL that answers every text as "@@" and its English: every More Events popup (its title,
    text, content note, choice labels and every result), for a woman and a boy, holds only answers, with the person's
    words put in; and every marked text of the table (each title, text, label and result, each pronoun) was asked for
    by its own English. The same rule as the Virtual Families 1 patcher's sentinel test."""
    # with Change Sex and Gender Presentation's DLL standing in, so the presentation outcomes (If: presentation
    # available) are drawn and shown too
    out = subprocess.run([str(harness), "tr", str(stub_tr), str(gender_stand_in)], capture_output=True, timeout=300)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.decode("utf-8").splitlines()
    shown = [line.split("|")[1:] for line in lines if line.startswith("T|")]
    asked = {line[2:].replace("\\n", "\n") for line in lines if line.startswith("A|")}
    assert len(shown) > 40 * 2 * 2
    untranslated = [part for popup in shown for part in popup if part and not part.startswith("@@")]   # "": no label (OK)
    assert untranslated == [], untranslated[:5]
    assert not any("{" in part for popup in shown for part in popup)             # every placeholder filled
    want = set()
    for ev in me.events_for("VF2"):
        want.add(ev.title)
        page = ev.pages[0]
        want.add(me.with_placeholders(page.text))
        for c in page.choices:
            for words in [c.label] + [o.result for o in c.outcomes]:
                if words:
                    want.add(me.with_placeholders(words))
    want |= {"he", "she", "He", "She", "his", "her", "His", "Her", "him", "Him", "himself", "herself"}
    assert want - asked == set()


# ===================================================================== no work is ever done again and again
# The owner (2026-12-05, relayed for Virtual Villagers and both Virtual Families games): "when loading all the added
# events + the override toggle in vv the games freeze or get slow". Measured with every added event and 200 custom
# events (500 written): nothing here ran per frame, but Pick an Event's list was walked again for every line and a
# waiting custom pick hashed every event again at each delivery. These keep each to once.
def test_pick_an_events_list_and_the_custom_fingerprints_are_made_once(harness):
    out = run(harness, "speed").splitlines()
    assert out[0] == "lists 1 lines 1"                     # 100 lists' counts, lines and picks: listed once
    assert out[1] == "filtered lists 2"                    # other Content Filters: listed again, once
    assert out[2] == "found 100 hashed 3"                  # 100 finds: each event hashed once
    assert out[3] == "same 1 masks 37 listed 1"            # the same events, count and order as main's walk, each filter
    listed = func(DLL, "static int MeListed(int n) {")
    assert "for (" not in listed and "MeListBuild();" in listed


def test_nothing_per_frame_reads_a_file_or_lays_a_text_out_again():
    """Every frame the executable asks for a waiting pick (UpdateScene's IsPending call) and draws the popup: the
    "Pending Events.dat" file is read once, the popup's lines are wrapped once when it opens, and the DLL reads its
    files only at startup or once (the custom events)."""
    gen = gen_text()
    deliver = func(gen, 'extern "C" bool __fastcall VF2EventsDeliverPending(void *community, void *) {')
    assert "VF2PendingSync();" in deliver and "VF2PendingLoad" not in deliver and "CreateFileW" not in deliver
    sync = func(gen, "static void VF2PendingSync() {")
    assert sync.lstrip().startswith("if (!gVF2PendingLoaded) {") and sync.count("VF2PendingLoad();") == 1
    for name in ("static int VF2PendingFind(bool email) {", "static bool VF2PendingMine(const VF2PendingEvent &event) {"):
        assert "CreateFileW" not in func(gen, name) and "VF2PendingLoad" not in func(gen, name)
    draw = func(gen, "static void __fastcall VF2EventPopupDraw(void *dialog, void *) {")
    for layout in ("VF2EventPopupWrap", "VF2EventPopupBreakWords", "DrawStringJustified", "VF2EventPopupWidth"):
        assert layout not in draw, layout                  # drawn: only the lines now shown, wrapped when it opened
    assert "i < s.visibleLines && s.firstLine + i < text.lineCount" in draw
    # the DLL: its files only at startup (the filters, More Events.ini) or once (Custom Events.dat)
    # 7 reads, each named: ReadContentFilters' F01..F28 (1); ReadMoreEvents' On, Notes, ReplacePercent (the
    # replacement slider, #614), FamilyEventPacks (the packs' row) and CustomNatural (the player's own events) (5); MeEveryEventCanHappen's EveryEventCanHappen
    # (1), which only ReadMoreEvents calls. Both readers run only from B200CustomEvents_Startup (theGame::Init, once):
    # an eighth read, or one anywhere else (a per-frame path), fails here.
    assert DLL.count("GetPrivateProfileIntW(") == 7
    reads = {"static unsigned ReadContentFilters() {": ['L"ContentFilters", key'],
             "static void ReadMoreEvents() {": ['L"MoreEvents", L"On"', 'L"MoreEvents", L"Notes"',
                                                'L"MoreEvents", L"ReplacePercent"', 'L"MoreEvents", L"FamilyEventPacks"',
                                                'L"MoreEvents", L"CustomNatural"'],
             "static bool MeEveryEventCanHappen(const wchar_t *ini) {": ['L"MoreEvents", L"EveryEventCanHappen"']}
    for name, keys in reads.items():
        body = func(DLL, name)
        assert body.count("GetPrivateProfileIntW(") == len(keys), name
        for key in keys:
            assert "GetPrivateProfileIntW(" + key in body, key
    assert DLL.count("ReadContentFilters()") == 2 and DLL.count("ReadMoreEvents()") == 2   # defined, then called once
    assert DLL.count("MeEveryEventCanHappen(") == 2
    startup = func(DLL, 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Startup(')
    assert "gContentFilters = ReadContentFilters();" in startup and "ReadMoreEvents();" in startup
    assert "gEveryEventCanHappen = MeEveryEventCanHappen(path);" in func(DLL, "static void ReadMoreEvents() {")
    assert DLL.count("CreateFileW(") == 1
    # the events written in the game (b200customevents_writer.inc): read by that same one read, and written only when
    # the player clicks OK in Write an Event, Queue event in the Custom Event editor (taken back when an e-mail could not
    # be kept), or deletes one (CeSaveWritten
    # through CeCommit), never on a game path
    writer = (DLL_SOURCE.parent / "b200customevents_writer.inc").read_text(encoding="utf-8")
    assert writer.count("CreateFileW(") == 1 and "CreateFileW(" in func(writer, "static bool CeSaveWritten(")
    assert writer.count("CeSaveWritten(") == 2 and writer.count("CeCommit(") == 2 and DLL.count("CeCommit(") == 3
    queue = func(DLL, "static bool CeEditorQueue(")
    assert "CeCommit(-1, &s->e)" in queue and "CeCommit(at, 0);" in queue
    assert "GetPrivateProfile" not in writer
    load = func(DLL, "static void LoadCustomEvents() {")
    assert "CreateFileW(" in load and load.lstrip().startswith("if (gCustomEventsLoaded) return;")
    for name in ('extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Natural(int kind) {',
                 "static int MeCanHappen(const MeInfo &m) {"):
        assert "LoadCustomEvents" not in func(DLL, name) and "GetPrivateProfile" not in func(DLL, name)
    check = func(DLL, 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomCheck(int index) {')
    assert "if (gCustomChecksMade != gCustomEventCount) {" in check
    assert "WM_SETREDRAW, FALSE" in func(DLL, "static INT_PTR CALLBACK CustomEventsProc(HWND dlg, UINT msg, WPARAM wp, LPARAM) {")
