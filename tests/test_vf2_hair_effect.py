"""A Bold New Hair Color (P65) and More Events' "Hair: random" with "If: hair available" (the owner: "hairstyles can
change. same as vv"). The Virtual Families 1 patcher's tests/test_hair_effect.py checks the same.

The Virtual Villagers patcher's "The Changing Hair Color" (VVFP-ref origin/main
data/event_collection/anthology/an_rel/anrel30_changing_hair.json) gives the villager a random head through its
`appearance` effect with "head": "random" (docs/event-collection/cie-v6-binary.md section 22): any row of the game's
own sheet but the current one, every row fitting every age, the walk's roll k in 0 .. rows - 2 taken one up from the
current row on (native/vvfp_story_upgrades/story_graph.inc CG_LOOK_RANDOM, CGE_APPEARANCE), its line
"<R>'s head changes." and the log's "<name>'s look changed." with the companion's "Appearance changed" record.
Virtual Families 2 has no hair field and no dye: the head row (CVillager +0x6A80, 0-49 for each sex, young and old) is
the face and hairstyle, as the store's Change Appearance writes it (b200upgrades.cpp CommitLook).

* the event: VV's four answers, three giving a new hairstyle, each behind If: hair available with an outcome for when
  it is not; its hair outcomes carry F27 (EFFECT_FILTERS "hair"), as VV's anrel30 (the main PC, 2026-12-15);
* the codes are the next free ones: effect 22 (after the event achievements' 20 and Presentation's 21), condition 6;
  a player's Custom Events file never holds them;
* the change is written as Change Appearance writes a head: Original Looks told first, then the Family Tree, Revive
  (B200Revive_HeirLookChanged: its snapshots follow the heir's look), Last Names and the Family History's
  "Appearance changed"; the body and the head look never;
* in a process built from b200customevents.cpp (VF2_VCVARS32): the new row is any allowed row but the current one;
  If: hair available is false when no other row is allowed (and the hair outcome then never comes); the companions
  are told, Revive after the Family Tree holds the new head; the popup and the Family History say what was made.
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
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
import vf2_custom_events as ce  # noqa: E402
import vf2_more_events as me  # noqa: E402

DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")
TABLE = (ROOT / me.NATIVE_INC).read_text(encoding="utf-8").replace("\r\n", "\n")
VCVARS = os.environ.get("VF2_VCVARS32")
CHANGED = "{name}'s hairstyle changes."
REFUSED = "The change to {name}'s hairstyle could not be made."


def _event():
    return next(ev for ev in me.all_events() if ev.more.id == "P65")


def _has_hair(o) -> bool:
    return any(x.kind == "hair" for x in o.effects)


def _body(src: str, signature: str) -> str:
    start = src.index(signature)
    return src[start:src.index("\n}\n", start)]


# ===================================================================== always
def test_the_event_is_vvs_changing_hair_color_word_for_word_virtual_families_1s():
    ev = _event()
    assert ev.title == "A Bold New Hair Color"
    assert (ev.more.who, ev.more.needs, ev.more.pack, ev.more.kind, ev.more.games) == \
        ("teen or adult", (), "names", "popup", ("VF1", "VF2"))
    choices = ev.pages[0].choices
    assert [c.label for c in choices] == ["Try a Vivid Dye", "Ask a Friend to Help", "Choose a Subtle Change",
                                          "Keep the Natural Color"]
    hair = ("hair", 0, ce.TARGET_PERSON)
    happy = ("happiness", 10, ce.TARGET_PERSON)
    got = [[(x.kind, x.a, x.target) for x in o.effects] for c in choices for o in c.outcomes]
    assert got == [[hair, happy], [], [hair], [], [hair], [], [], []]      # VV's A1 (with mood good), B1, C1
    assert not re.search(r"(?i)\((?:he/she|his/her|him/her|himself/herself)\)", " ".join(me._event_words(ev)))
    assert ev in me.events_for("VF2")


def test_the_hair_outcomes_carry_f27_as_vvs():
    """The main PC (2026-12-15): P65 is tagged F27, as VV's anrel30 (VVFP-ref origin/main
    data/event_collection/content_tags/anthology.json: F27 on the event and its hair outcomes a1, b1, c1). As the
    pack's other F27 events (the Presentation ones), the tag is the effect's (EFFECT_FILTERS "hair"): with F27 ticked
    the hair outcomes are left out and each choice's other outcome comes."""
    ev = _event()
    assert ev.content == [] and ev.tags() == {"F27"}
    assert ce.EFFECT_FILTERS["hair"] == ("F27",)
    for c in ev.pages[0].choices:
        for o in c.outcomes:
            assert ce.outcome_tags(o) == ({"F27"} if _has_hair(o) else set()), (c.label, o.result)
    kept = ce.apply_filters(ev, {"F27"}).event                             # F27 ticked: no hair outcome
    assert kept is not None and not any(_has_hair(o) for c in kept.pages[0].choices for o in c.outcomes)
    assert len(kept.pages[0].choices) == 4
    others = set(ce.FILTER_IDS) - {"F27"}
    kept = ce.apply_filters(ev, others).event                              # every other filter: all of it
    assert kept is not None and sum(_has_hair(o) for c in kept.pages[0].choices for o in c.outcomes) == 3
    row = re.search(r'^    \{ TRN\(L"A Bold New Hair Color"\), 2, -?\d+, -?\d+, 0x[0-9A-F]+u, (0x[0-9A-F]+u), '
                    r'\{ ([^}]*) \}, \{ ([^}]*) \}, .*// P65$', TABLE, re.M)
    assert row, "P65's table row"
    assert row.group(1) == "0x00000000u"
    assert row.group(2).split(", ") == ["0x04000000u", "0x00000000u"] * 3 + ["0x00000000u"] * 2


def test_every_hair_outcome_has_an_if_and_a_fallback_in_its_choice():
    seen = 0
    for ev in me.all_events():
        for c in ev.pages[0].choices:
            for o in c.outcomes:
                if _has_hair(o):
                    seen += 1
                    assert o.conditions == ["hair available"], (ev.more.id, c.label)
                if o.conditions == ["hair available"]:
                    assert _has_hair(o), (ev.more.id, c.label)
            if any(_has_hair(o) for o in c.outcomes):
                assert [o for o in c.outcomes if not o.conditions and not _has_hair(o)], (ev.more.id, c.label)
    assert seen == 3
    row = re.search(r'^    \{ TRN\(L"A Bold New Hair Color"\), .*\}, \{ ([0-9, ]+) \}, \d+, \d+, gMeP\d+, 1, '
                    r'0x[0-9A-F]+u \},\s+// P65$',
                    TABLE, re.M)
    assert row and row.group(1).split(", ")[:8] == ["6", "0", "6", "0", "6", "0", "0", "0"]


def test_the_codes_are_their_own():
    codes = dict(me.EFFECT_CODES)
    assert codes.pop("hair") == 28
    # a player's Hairstyle: is the same effect, so it has the same number (tests/test_vf2_new_event_effects.py: the rest)
    assert codes["hairstyle"] == 28 and codes["sex_change"] == 22 and "enum { ME_COLLECTIBLE = 15, ME_TRAY_ITEM, ME_REMOVE_SOCK, ME_GROUP, " \
        "ME_WEATHER, ME_EVENT_DONE };" in DLL                              # 20: the event achievements' (host)
    assert len(set(codes.values())) == len(codes) and 20 not in codes.values()
    conds = dict(me.CONDITIONS)
    assert conds.pop("hair available") == 6 == max(conds.values()) + 1
    assert "enum { CE_HAIR = 28 };" in DLL and "enum { CE_PRESENTATION = 21 };" in DLL
    assert "enum { ME_IF_HAIR = CE_IF_PRESENTATION + 1 };" in DLL
    assert "if (condition == ME_IF_HAIR) return CeHairReady(person);" in DLL
    assert "{ 28, 0, 0, 0 }" in TABLE and "{ 22, 0, 0, 0 }" not in TABLE
    # the words Hair: and If: hair available are More Events' only (a player writes Hairstyle: random, Version: 3)
    assert "hair" not in ce.EFFECT_CODES and "hair available" not in ce.CONDITIONS
    mine = ce.parse("Event: Mine\nVersion: 2\nText: hi\nChoice: Go\nOutcome: 1\nIf: hair available\nResult: x\n"
                    "Hair: random\nOutcome: 1\nResult: y\n", "mine.txt")
    assert mine[0].problems and mine[0].more is None
    writer = (DLL_SOURCE.parent / "b200customevents_writer.inc").read_text(encoding="utf-8").replace("\r\n", "\n")
    valid = _body(writer, "static bool CeEffectValid(const CeEffect &x) {")
    assert "case CE_SEX_CHANGE: case CE_HAIR: case CE_GIVE_COLLECTIBLE: case CE_GIVE_TRAY_ITEM:" in valid and "outcome->condition != CE_IF_PRESENTATION" in DLL
    # the rows are the store's Change Appearance's
    sites = (ROOT / "runtime" / "native" / "b200upgrades" / "b200upgrades_sites.h").read_text(encoding="utf-8")
    assert "#define UP_HEAD_COUNT 50" in sites and "enum { CE_HAIR_ROWS = 50 };" in DLL


@pytest.mark.parametrize("line", ["Hair: blue", "Hair: random everyone"])
def test_a_wrong_hair_line_is_refused(line):
    text = me.EVENTS_TEXT.split("\nEvent: A Bold New Hair Color\n", 1)[1]
    ev = ce.parse("Event: A Bold New Hair Color\n" + text.replace("Hair: random", line, 1), "x.txt",
                  more=me.MoreSyntax)[0]
    assert any("Hair: write random" in p for p in ev.problems), ev.problems


def test_the_text_fits_and_every_line_can_be_translated():
    import gen_vf2_patch_strings as ps
    ev = _event()
    assert len(ev.title) <= ce.MAX_TITLE and all(len(c.label) <= 60 for c in ev.pages[0].choices)
    marked = {r["english"] for r in ps.marked_texts()}
    for words in (CHANGED, REFUSED, ev.title, me.with_placeholders(ev.pages[0].text)):
        assert words in marked, words
    for name in ("src", "work"):
        listed = json.loads((ROOT / name / "vf2_patch_strings.json").read_text(encoding="utf-8"))
        text = json.dumps(listed, ensure_ascii=False)
        assert CHANGED in text and REFUSED in text and "A Bold New Hair Color" in text, name
    fr = (ROOT / "translations" / "fr.tsv").read_text(encoding="utf-8")
    for words in (CHANGED, REFUSED, "A Bold New Hair Color", "Try a Vivid Dye", "Keep the Natural Color"):
        assert f"\t{words}\t" in fr, words


def test_the_change_is_written_as_change_appearance_writes_a_head():
    make = _body(DLL, "static bool CeHairMake(int person) {")
    assert "if (!v || !CeHairReady(person)) return false;" in make
    announce = make.index('"B200OrigLook_PatcherChange"')
    write = make.index("*(int *)(v + LN_VILLAGER_HEAD) = head;")
    tree = make.index("CeHairTree(person, v, head);")
    revive = make.index('"B200Revive_HeirLookChanged"')
    last = make.index('"B200LastNames_LookChanged"')
    history = make.index('"B200History_AppearanceChanged"')
    assert announce < write < tree < revive < last < history
    assert "revive(person, oldHead, oldBody);" in make and "last(v, oldHead, oldBody);" in make
    assert 'changed(person, oldHead, oldBody, head, oldBody, sex, sex, ' \
        'gMePlaying ? LOG_TEXT("Random Event") : LOG_TEXT("Custom Event"));' in make
    assert "LN_VILLAGER_BODY) =" not in make and "HeadLook" not in make
    assert "CeRandom((unsigned)CeHairChoices(CE_HAIR_ROWS, oldHead))" in make
    # made first (CeApplyAll), so the popup's line was what could be made and the Family History says what was
    apply = _body(DLL, "static void CeApplyAll(const CeEffect *fx, int n, int person) {")
    assert "if (made[k].code == CE_HAIR && !made[k].b) made[k].b = CeHairMake(person) ? 1 : CE_REFUSED_NOT_READY;" \
        in apply
    # the companions are only looked up, never loaded
    assert "LoadLibrary" not in _body(DLL, "static FARPROC CeLookExport(")


def test_the_counts_say_28():
    how = (ROOT / "How to Use.txt").read_text(encoding="utf-8")
    assert "adds 28 family-friendly Random Events, 2\n   Email Events and 26 Popup Events" in how.replace("\r\n", "\n")
    for name in ("src", "work"):
        guide = (ROOT / name / "vf2_how_to_use.json").read_text(encoding="utf-8")
        assert "Adds 28 family-friendly Random Events (2 Email Events and 26 Popup Events)" in guide, name
    bundle = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert "28 family-friendly Random Events (2 Email Events and 26 Popup Events)" in bundle
    assert "Packs the packs' 28 more" in DLL


# ===================================================================== built
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
// one family member at home: slot 5, a woman of 30 (600 age units), head 7, body 3; slot 6 is not at home
static unsigned char *gV, *gTree;
static int gHome = 1;
static int __cdecl TPeople(int *slots, int) { if (!gHome) return 0; slots[0] = 5; return 1; }
static const char *__cdecl TName(int slot) { return slot == 5 ? (const char *)(gV + ME_V_NAME) : 0; }
static void __cdecl TEffect(int, int, int) {}
static int __cdecl TQuery(int what, int slot) {
    if (what == ME_Q_AGE) return slot == 5 ? 600 : -1;
    if (what == ME_Q_GENDER) return slot == 5 ? 1 : -1;
    return 0;
}
static const char *__cdecl TFamily() { return "Lorna"; }
static int Head() { return *(int *)(gV + LN_VILLAGER_HEAD); }
static int TreeHead() { return *(int *)(gTree + 8 + LN_RECORD_PARENT1 + LN_PEEP_HEAD); }
// the companions, stood in: each call printed with the head the villager and the Family Tree hold then
static void __cdecl SAnnounce(int slot) { printf("call|announce|%d|%d\n", slot, Head()); }
static int __cdecl SRevive(int slot, int oh, int ob) {
    printf("call|revive|%d|%d|%d|%d|%d\n", slot, oh, ob, Head(), TreeHead());
    return 1;
}
static int __cdecl SLast(const unsigned char *v, int oh, int ob) {
    printf("call|last|%d|%d|%d\n", v == gV ? 1 : 0, oh, ob);
    return 1;
}
static void __cdecl SHistory(int slot, int oh, int ob, int nh, int nb, int os, int ns, const char *how) {
    printf("call|history|%d|%d|%d|%d|%d|%d|%d|%s\n", slot, oh, ob, nh, nb, os, ns, how);
}
static int gCompanions;
static FARPROC TLook(const wchar_t *dll, const char *name) {
    if (!gCompanions) return 0;
    if (!wcscmp(dll, L"vf2origlook_b200.dll") && !strcmp(name, "B200OrigLook_PatcherChange")) return (FARPROC)SAnnounce;
    if (!wcscmp(dll, L"vf2revive_b200.dll") && !strcmp(name, "B200Revive_HeirLookChanged")) return (FARPROC)SRevive;
    if (!wcscmp(dll, L"vf2lastnames_b200.dll") && !strcmp(name, "B200LastNames_LookChanged")) return (FARPROC)SLast;
    if (!wcscmp(dll, L"vf2history_b200.dll") && !strcmp(name, "B200History_AppearanceChanged")) return (FARPROC)SHistory;
    return 0;
}
static void Put(const wchar_t *s) {
    char b[8192]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static void PutLine(const char *s) { for (; *s; ++s) if (*s == '\n') printf(" / "); else putchar(*s); }
static int Find(const wchar_t *title) { for (int i = 0; i < ME_COUNT; ++i) if (!wcscmp(gMoreEvents[i].title, title)) return i; return -1; }
// One hair outcome as the popup shows it (drawn before the click), then made as a picked choice is (CeApplyAll).
static void Play(int person) {
    CeEffect fx[2] = { { CE_HAIR, 0, 0, 0 }, { CE_HAPPINESS, 10, 0, 0 } };
    CeOutcome o = { 1, -1, 2, (wchar_t *)L"", fx, 0 };
    CeDrawn drawn;
    wchar_t *text = CeResultText(o, L"", person, true, drawn);
    for (wchar_t *c = text; c && *c; ++c) if (*c == L'\n') *c = L'^';
    printf("shown|"); Put(text ? text : L""); printf("\n");
    free(text);
    gCeLogging = true;
    CeLogReset();
    CeApplyAll(drawn.fx, drawn.count, person);
    gCeLogging = false;
    printf("log|"); PutLine(gCeLog); printf("\n");
    printf("look|%d|%d|%d|%d\n", Head(), *(int *)(gV + LN_VILLAGER_BODY), *(int *)(gV + LN_VILLAGER_GENDER), TreeHead());
}
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    static VF2CustomEventsHost host = { 2, 0, 0, TPeople, TName, TEffect, TQuery, TFamily, 0 };
    gHost = &host;
    gCeLook = TLook;
    gV = (unsigned char *)calloc(1, ME_V_SLOT + 16);
    *(int *)(gV + ME_V_BIO) = 600;
    strcpy_s((char *)gV + ME_V_NAME, ME_NAME_LEN, "Ann");
    *(int *)(gV + ME_V_SLOT) = 5;
    *(int *)(gV + LN_VILLAGER_GENDER) = 1;
    *(int *)(gV + LN_VILLAGER_HEAD) = 7;
    *(int *)(gV + LN_VILLAGER_BODY) = 3;
    // the Family Tree: one generation, Ann its first parent (slot 5, head 7, body 3)
    gTree = (unsigned char *)calloc(1, 8 + LN_FAMILY_RECORD_SIZE + 16);
    *(int *)(gTree + LN_TREE_GENERATIONS_FIELD) = 1;
    unsigned char *rec = gTree + 8, *peep = rec + LN_RECORD_PARENT1;
    rec[0] = 1;
    strcpy_s((char *)peep, ME_NAME_LEN, "Ann");
    peep[LN_PEEP_VALID] = 1;
    *(int *)(peep + LN_PEEP_SLOT) = 5;
    *(int *)(peep + LN_PEEP_HEAD) = 7;
    *(int *)(peep + LN_PEEP_BODY) = 3;
    gMeTreeTried = true;
    gMeTree = gTree;
    const wchar_t *what = argc > 1 ? argv[1] : L"";
    if (!wcscmp(what, L"rows")) {
        static const int nows[] = { 0, 7, 48, 49, 60 };
        for (int now : nows) {
            int n = CeHairChoices(CE_HAIR_ROWS, now);
            printf("rows|%d|%d|", now, n);
            for (int k = 0; k < n; ++k) printf("%d,", CeHairRow(now, k));
            printf("\n");
        }
        printf("none|%d|%d\n", CeHairChoices(1, 0), CeHairChoices(0, 0));
    } else if (!wcscmp(what, L"ready")) {
        printf("ready|%d|%d|%d|%d|%d\n", CeHairReady(5) ? 1 : 0, CeHairReady(6) ? 1 : 0, CeHairReady(-1) ? 1 : 0,
               MeConditionHolds(ME_IF_HAIR, 5) ? 1 : 0, MeConditionHolds(ME_IF_HAIR, 6) ? 1 : 0);
        gHome = 0;
        printf("away|%d\n", CeHairReady(5) ? 1 : 0);
    } else if (!wcscmp(what, L"roll")) {
        int k = Find(L"A Bold New Hair Color");
        printf("found|%d\n", k >= 0 ? 1 : 0);
        for (int c = 0; k >= 0 && c < 3; ++c) {
            int here[3] = { 0 }, gone[3] = { 0 };
            for (int i = 0; i < 200; ++i) { ++here[MeRollOutcome(gMoreEvents[k], c, 5) + 1]; ++gone[MeRollOutcome(gMoreEvents[k], c, 6) + 1]; }
            printf("roll|%d|%d|%d|%d|%d\n", c, here[1], here[2], gone[1], gone[2]);
        }
    } else if (!wcscmp(what, L"make")) {
        gMePlaying = true;
        gCompanions = 1;
        for (int i = 0; i < 12; ++i) Play(5);
    } else if (!wcscmp(what, L"nobody")) {
        gCompanions = 1;
        Play(6);
    }
    return 0;
}
'''


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("hair")
    src = tmp / "hair.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", DLL_SOURCE.as_posix()), encoding="utf-8")
    exe = tmp / "hair.exe"
    bat = tmp / "build_hair.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


def _run(exe, what) -> list[str]:
    run = subprocess.run([str(exe), what], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    return run.stdout.decode("utf-8").splitlines()


def test_the_new_row_is_any_allowed_row_but_the_current_one(built):
    out = _run(built, "rows")
    for line in out[:4]:
        _, now, n, rows = line.split("|")
        assert int(n) == 49
        got = [int(r) for r in rows.rstrip(",").split(",")]
        assert sorted(got) == [r for r in range(50) if r != int(now)]    # each allowed row once, never the current
    assert out[4] == "rows|60|50|" + "".join(f"{r}," for r in range(50))   # a row outside the sheet: any row
    assert out[5] == "none|0|0"                                          # no row but the current one: none


def test_if_hair_available_is_false_when_no_other_style_is_allowed(built):
    assert _run(built, "ready") == ["ready|1|0|0|1|0", "away|0"]


def test_the_hair_outcome_never_comes_when_it_is_not_available(built):
    out = _run(built, "roll")
    assert out[0] == "found|1"
    for c, line in enumerate(out[1:]):
        _, choice, here0, here1, gone0, gone1 = line.split("|")
        assert int(choice) == c
        assert int(gone0) == 0 and int(gone1) == 200                      # only the outcome for when it cannot
        assert int(here0) > 0 and int(here1) > 0


def test_the_hairstyle_changes_and_revive_and_every_companion_are_told(built):
    out = _run(built, "make")
    plays = [out[k:k + 7] for k in range(0, len(out), 7)]
    assert len(plays) == 12
    head, seen = 7, set()
    for play in plays:
        assert play[0] == f"shown|{CHANGED}^{{name}} gains 10 happiness."
        calls = play[1:5]
        look = play[6].split("|")
        new = int(look[1])
        assert new != head and 0 <= new < 50
        assert look[2:] == ["3", "1", str(new)]                            # the body and sex kept; the tree follows
        assert calls == [f"call|announce|5|{head}",                        # Original Looks first, before the write
                         f"call|revive|5|{head}|3|{new}|{new}",            # Revive once the tree holds the new head
                         f"call|last|1|{head}|3",
                         f"call|history|5|{head}|3|{new}|3|1|1|Random Event"]
        assert play[5] == f"log|Effect: {CHANGED} / Effect: {{name}} gains 10 happiness. / "
        seen.add(new)
        head = new
    assert len(seen) > 3                                                 # drawn, not one fixed row


def test_nothing_is_written_for_someone_not_at_home(built):
    out = _run(built, "nobody")
    assert out == [f"shown|{REFUSED}", f"log|Effect: {REFUSED} / ", "look|7|3|1|7"]
