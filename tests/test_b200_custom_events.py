"""Custom Events, Content Filters and Content Notes for the B200 executable (a port of the Virtual Families 1 Fun
Patcher's #113, itself the Virtual Villagers patcher's Custom Island Events, content filters and Scrolling Popups).
Nothing here starts the game; there is no live test.

* always: the format module (every keyword and refusal, the example file, the filters, the notes, the compiler) is
  Virtual Families 1's; the stock-event tags are the DLL's bit for bit and name real events; the 28 filters are the
  Virtual Villagers patcher's word for word (when its source is on this machine); the generator's byte, row, host,
  loader and purchase (Pick an Event's price rule, the money back when nothing is played, no write to the event list
  but the filters' once at start); the host struct and the effect numbers agree between the executable and the DLL;
  the exporter's rows, byte record and DLL staging; the patcher writes and removes the two files;
* with Visual Studio (VF2_VCVARS32): the DLL's own source, built into a harness, reads back exactly what the patcher
  compiled (a damaged file keeps the events before the damage) and empties exactly the filtered stock entries.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import vf2_custom_events as ce  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8")
EXAMPLE_DIR = ROOT / "src" / "Custom Events"

BRANCHING = """\
Event: The Test Event
Content: F23
Text: The first line
    goes on here.

    A new paragraph for {name}.
Choice: Go left
    Outcome: 3
    Result: Left, good.
    Money: 5 to 50
    Happiness: +10 everyone
    Next: left page
    Outcome: 1
    Content: F02
    Result: Left, bad.
    Health: -20 person
Choice: Go right
    Food: set 0
    Sick: skin rash everyone
Page: left page
Text: You went left.
Choice: Fine
    House mess: 4
    Weeds: 2
    Clean house: yes
    Clean yard: yes
    Cure: person
    Promote: everyone
    Energy: -5 person
    Fed: +30 everyone
"""


def one(text: str) -> ce.CustomEvent:
    events = ce.parse(text, "t.txt")
    assert len(events) == 1
    return events[0]


def gen_text() -> str:
    return (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")


def gen_block() -> str:
    gen = gen_text()
    start = gen.index("// Custom Events and Content Filters (see CUSTOM_EVENTS_* in the generator;")
    return gen[start:gen.index("static void VF2ResetAntPuzzle() {", start)]


# ===================================================================== the format (Virtual Families 1's)
def test_the_module_is_virtual_families_1s_with_its_own_game_parts():
    vf1 = Path(r"C:\vf1\vf1-patcher\patcher\vf1_custom_events.py")
    if vf1.is_file():
        theirs = vf1.read_text(encoding="utf-8")
        for name in ("def parse(", "def _check(", "def apply_filters(", "def compile_events(", "KEYWORDS = ("):
            assert name in theirs
        assert re.search(r"MAX_TEXT = (\d+)", theirs).group(1) == str(ce.MAX_TEXT)
    assert ce.FORMAT_LINE == "VF2CE\t1" and ce.COMPILED_NAME == "Custom Events.dat"
    assert ce.SYMPTOMS == {"upset stomach": 2, "skin rash": 5, "allergies": 6, "runny nose": 6}


def test_a_branching_event_reads_back_exactly():
    ev = one(BRANCHING)
    assert ev.ok, ev.problems
    start, left = ev.pages
    assert start.text == "The first line goes on here.\n\nA new paragraph for {name}."
    good, bad = start.choices[0].outcomes
    assert (good.weight, good.next, [(e.kind, e.a, e.b, e.target) for e in good.effects]) == (
        3, "left page", [("money", 5, 50, 0), ("happiness", 10, 0, 1)])
    assert [(e.kind, e.a, e.target) for e in start.choices[1].outcomes[0].effects] == [("food_set", 0, 0),
                                                                                       ("sick", 5, 1)]
    assert ev.risky and ev.tags() == {"F23", "F02", "F08"}


@pytest.mark.parametrize("text, problem", [
    ("Event:\nText: x\n", "needs a title"),
    ("Event: E\n", "has no Text:"),
    ("Event: E\nText: x\nMoney: lots\n", "Money: needs a number"),
    ("Event: E\nText: x\nHealth: +500 person\n", "-100 to +100"),
    ("Event: E\nText: x\nSick: flu person\n", "allergies or upset stomach"),
    ("Event: E\nText: x\nWeeds: 99\n", "from 1 to 15"),
    ("Event: E\nText: x\nTeleport: yes\n", "unknown line Teleport:"),
    ("Event: E\nText: x\nNext: nowhere\n", "no page called nowhere"),
    ("Event: E\nText: x\nNext: a\nPage: a\nText: a\nNext: b\nPage: b\nText: b\nNext: a\n", "a loop of pages"),
    ("Event: E\nText: x\n" + "".join(f"Choice: c{i}\n" for i in range(5)), "more than 4 choices"),
])
def test_each_rule_refuses_with_its_reason(text, problem):
    ev = one(text)
    assert not ev.ok and any(problem in p for p in ev.problems), ev.problems
    data, report = ce.compile_events([ev])
    assert data.decode().strip() == ce.FORMAT_LINE and "NOT USED" in report[0]


def test_the_example_file_is_an_example_off_and_the_same_in_work():
    files = sorted(EXAMPLE_DIR.glob("*.txt"))
    assert [f.name for f in files] == ["Example Custom Event (example, off).txt"]
    assert files[0].read_bytes() == (ROOT / "work" / "Custom Events" / files[0].name).read_bytes()
    assert files[0].read_text(encoding="utf-8").startswith("# EXAMPLE FILE")
    events = ce.load_folder(EXAMPLE_DIR)
    assert len(events) == 1 and events[0].ok and events[0].example and not events[0].enabled
    data, report = ce.compile_events(events)
    assert data.decode().strip() == ce.FORMAT_LINE and report[0].endswith("off (Enabled: no)")
    assert ce.default_folder() == Path(ce.__file__).resolve().parent / "Custom Events"   # beside the scripts
    assert (ROOT / "src" / "vf2_custom_events.py").read_bytes() == (ROOT / "work" / "vf2_custom_events.py").read_bytes()


def test_filters_drop_outcomes_and_events_and_notes_name_what_can_come():
    ev = one(BRANCHING.replace("Content: F23\n", "", 1))
    out = ce.apply_filters(ev, {"F02"}).event
    assert [o.result for o in out.pages[0].choices[0].outcomes] == ["Left, good."]
    assert ce.apply_filters(one(BRANCHING), {"F23"}).event is None
    text = "Event: E\nContent: F05\nText: x\nOutcome: 1\nContent: F06\nOutcome: 1\n"
    data, _ = ce.compile_events([one(text)], {"F06"}, notes=True)
    assert "P\tContent note: Bereavement\\n\\nx\t1" in data.decode()


def test_the_filters_are_the_virtual_villagers_patchers_word_for_word():
    vv = Path(r"C:\vvrel101\src\vv_event_content.py")
    if not vv.is_file():
        pytest.skip("the Virtual Villagers patcher's source is not on this machine")
    text = vv.read_text(encoding="utf-8")
    for fid, label in ce.FILTERS.items():
        assert f'"{fid}": "{label}",' in text


# ===================================================================== the game's own events
def dll_switch() -> dict[int, int]:
    body = DLL.split("static unsigned StockEventFilters(int index) {", 1)[1].split("\n}\n", 1)[0]
    return {int(i): int(v, 16) for i, v in re.findall(r"case (\d+): return (0x[0-9A-Fa-f]+)u;", body)}


def test_the_stock_tags_are_the_dlls_bit_for_bit_and_name_real_events():
    masks = ce.stock_masks()
    assert len(masks) == 97 and dll_switch() == {i: m for i, m in enumerate(masks) if m}
    rows = (ROOT / "docs" / "game-mechanics" / "events_registry.tsv").read_text(encoding="utf-8").splitlines()
    titles = {int(r.split("\t")[0]): r.split("\t")[2].replace("Subject: ", "") for r in rows}
    assert len(titles) == ce.STOCK_EVENT_COUNT
    assert set(ce.STOCK_EVENT_TITLES) == set(ce.STOCK_EVENT_FILTERS)
    for i, title in ce.STOCK_EVENT_TITLES.items():
        assert title.split(" (")[0] == titles[i].split(" (")[0], (i, title, titles[i])
    assert "enum { kStockEventEnd = 0x61 };" in DLL


def test_the_dll_empties_the_filtered_entries_once_and_never_adds_one():
    body = DLL.split("static int ApplyStockContentFilters(", 1)[1].split("\n}\n", 1)[0]
    assert "if (!list[i]) return 0;" in body                       # another layout: nothing is changed
    assert "gFilteredEvents[i] = list[i];\n            list[i] = 0;" in body
    assert DLL.count("list[i] = ") == 1 and "eventList[" not in DLL
    assert "GetRandom" not in DLL                                   # never the game's rand()
    assert "ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL" in DLL   # the text scrolls
    assert "MB_OKCANCEL | MB_DEFBUTTON2 | MB_ICONWARNING" in DLL           # at your own risk, Cancel first
    assert 'FolderFile(path, L"Content Filters.ini")' in DLL and 'FolderFile(path, L"Custom Events.dat")' in DLL


# ===================================================================== the executable (the generator)
def struct_fields(text: str) -> list[str]:
    body = text.split("struct VF2CustomEventsHost {", 1)[1].split("};", 1)[0]
    return [re.sub(r"\s+", " ", line.split("//")[0]).strip() for line in body.splitlines() if line.split("//")[0].strip()]


def test_the_host_struct_and_the_effect_numbers_agree():
    assert struct_fields(gen_block()) == struct_fields(DLL)
    enum = re.search(r"enum \{ CE_MONEY = 1, ([^}]*)\}", DLL).group(1)
    names = ["CE_MONEY"] + [n.strip() for n in enum.split(",") if n.strip()]
    # the sex change and the gender presentation (22, 23) are made through vf2gender_b200.dll, never the executable
    assert [n[3:].lower() for n in names] == [k for k in ce.EFFECT_CODES if k not in ce.PERSON_ONLY]
    assert ce.PERSON_ONLY == ("sex_change", "presentation")
    effect = gen_block().split("static void __cdecl VF2CustomEventsEffect(", 1)[1].split("\n}\n", 1)[0]
    cases = {int(c) for c in re.findall(r"case (\d+):", effect)}
    # Custom Events' codes, and More Events' own (15..19) and its event-done count (20): tests/test_b200_more_events.py
    assert cases == {v for k, v in ce.EFFECT_CODES.items() if k not in ce.PERSON_ONLY} | set(range(15, 21))
    assert "VF2CustomEventsClamp(field[0x0C / 4] + amount, 1, kVF2VillagerStatMaximum)" in effect   # never kills
    assert "if (amount == 2 || amount == 5 || amount == 6) state->SetSymptom((ESymptom)amount);" in effect
    assert "amount < -FoodStore.food ? -FoodStore.food : amount" in effect                         # food never < 0


def test_the_row_the_byte_and_the_purchase():
    gen = gen_text()
    assert "CUSTOM_EVENTS_ITEM_ID = 0x15E" in gen and "CUSTOM_EVENTS_PRICE = PICK_EVENT_PRICE" in gen
    assert 'CUSTOM_EVENTS_FLAG_SECTION = ".vf2cuev"' in gen
    assert "if (itemId == {CUSTOM_EVENTS_ITEM_ID:#x}) return !VF2CustomEventsRowAvailable();" in gen
    assert "if (itemId == __VF2_CUSTOM_EVENTS_ITEM_ID__) return gVF2FreeGuaranteedCheats == 1 ? 0 : -1;" in gen
    assert "if (gVF2CustomEvents == 1) VF2LoadCustomEventsDll();" in gen
    assert gen.index('#pragma section(".vf2cuev", read, write)') < gen.index(
        "extern \"C\" void *__cdecl VF2GameStateGetAfterTimeControlsLoad() {")
    purchase = gen_block().split('extern "C" void __cdecl VF2PurchaseCustomEvent() {', 1)[1].split("\n}\n", 1)[0]
    assert "VF2ApplyPriceMultiplier(gVF2FreeGuaranteedCheats == 1 ? 0 : __VF2_CUSTOM_EVENTS_PRICE__)" in purchase
    # The purchase only picks from the list and keeps the pick; it plays in the game's own popup once the store closes
    kept, refunded = purchase.split(
        "if (chosen && check && VF2PendingAdd(kVF2PendingCustom, chosen - 1, check, paid, false)) {", 1)[1].split(
        "} else {", 1)
    assert "Money.Adjust" not in kept and "VF2CustomEventsSaid(1, paid);" in kept
    assert "if (paid > 0) Money.Adjust((float)paid, false);" in refunded
    # the Custom Event editor gets the price for its own question (the area 1 spec)
    assert '"B200CustomEvents_ChooseFor"' in purchase and "chosen = chooseFor(paid);" in purchase
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_ChooseFor(int paid)' in DLL
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Said(int what, int paid)' in DLL
    # the pick is kept by its fingerprint and found again by it (Codex on #611: the folder may change meanwhile)
    assert 'int check = chosen ? VF2MoreEventsCall("B200CustomEvents_CustomCheck", chosen - 1, 0) : 0;' in purchase
    assert '"B200CustomEvents_CustomFind", event.check, -1' in gen_block()
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomCheck(int index)' in DLL
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomFind(int check)' in DLL
    assert '"B200CustomEvents_Choose"' in purchase and '"B200CustomEvents_Startup"' in gen_block()
    assert '"B200CustomEvents_Play"' not in purchase and "VF2PendingPlay" not in purchase
    assert '"B200CustomEvents_CustomPlay"' in gen_block()
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Play()' in DLL
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Choose()' in DLL
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_CustomPlay(int index)' in DLL
    assert 'extern "C" __declspec(dllexport) int __cdecl B200CustomEvents_Startup(const VF2CustomEventsHost *host)' in DLL
    # the executable never writes the event list (a kept pick only reads its entry)
    assert not re.search(r"VF2PickEventList\[[^\]]*\]\s*=(?!=)", gen_block())
    for key in ("eString_CustomEventsTitle", "eString_CustomEventsDescription", "eString_CustomEventsNone"):
        assert f'("{key}",' in gen


# ===================================================================== the exporter and the patcher
def test_the_exporter_rows_byte_and_dll():
    import export_offline_patch_bundle as exporter
    rows = {s["id"]: s for s in exporter.SETTINGS}
    ids = [s["id"] for s in exporter.SETTINGS]
    assert ids[ids.index("pick_an_event") + 1: ids.index("pick_an_event") + 6] == [
        "custom_events", "content_filters", "content_notes", "more_events", "every_event_can_happen"]
    assert (rows["custom_events"]["default"], rows["content_filters"]["default"], rows["content_notes"]["default"]) == (
        True, False, False)
    assert "**Needs Custom Events" in rows["content_filters"]["description"]
    assert "**Needs Custom Events.**" in rows["content_notes"]["description"]
    assert exporter.RUNTIME_FLAG_SECTION_BY_SETTING["custom_events"] == ".vf2cuev"
    assert "vf2_custom_events.py" in exporter.GUI_TOOL_FILES
    assert "Custom Events/Example Custom Event (example, off).txt" in exporter.GUI_TOOL_FILES
    assert exporter.custom_events_asset_patches(Path("x"), None, {}) == []
    with pytest.raises(ValueError, match="--custom-events-dll"):
        exporter.custom_events_asset_patches(Path("x"), None, {"CustomEvents": {"companion_dll": exporter.CUSTOM_EVENTS_DLL_NAME}})


def ns(**kw):
    base = dict(progress_callback=lambda message: None, content_filters=None, custom_events_dir=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_the_patcher_writes_and_removes_the_two_files(tmp_path):
    import offline_vf2_patcher as patcher
    folder = tmp_path / patcher.SKIN_TONES_FOLDER
    folder.mkdir()
    (folder / patcher.CUSTOM_EVENTS_DLL).write_bytes(b"MZ")
    events = tmp_path / "events"
    events.mkdir()
    (events / "a.txt").write_text("Event: A\nContent: F21\nText: hi\nMoney: +5\n\nEvent: B\nText: ok\n",
                                  encoding="utf-8")
    log: list = []
    on = {"custom_events", "content_filters"}
    report = patcher.write_custom_events(ns(custom_events_dir=str(events), content_filters="F21"), tmp_path, on, log)
    data = (folder / patcher.CUSTOM_EVENTS_FILE).read_text(encoding="utf-8")
    assert "E\tB\t0\t1" in data and "E\tA" not in data and "kept out" in report[0]
    ini = (folder / patcher.CONTENT_FILTERS_FILE).read_text(encoding="ascii")
    assert "[ContentFilters]" in ini and "F21=1" in ini and "F01=0" in ini
    assert patcher.read_content_filters(tmp_path) == {"F21"}
    # kept from the folder when not given; the filters' file goes with its row
    patcher.write_custom_events(ns(custom_events_dir=str(events)), tmp_path, {"custom_events"}, log, {"F21"})
    assert not (folder / patcher.CONTENT_FILTERS_FILE).exists()
    assert "E\tA" in (folder / patcher.CUSTOM_EVENTS_FILE).read_text(encoding="utf-8")
    patcher.write_custom_events(ns(), tmp_path, set(), log)
    assert not (folder / patcher.CUSTOM_EVENTS_FILE).exists()
    with pytest.raises(patcher.PatchError, match="unknown filter F77"):
        patcher.content_filters_for(ns(content_filters="F77"), None)
    args = patcher.build_parser().parse_args(["apply", "--manifest", "m", "--content-filters", "F01",
                                              "--custom-events-dir", "d"]) if hasattr(patcher, "build_parser") else None
    if args is not None:
        assert args.content_filters == "F01" and args.custom_events_dir == "d"


# ===================================================================== the DLL's own source, built
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[65536]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static const char *__cdecl TestName(int) { return "Zo\xc3\xab"; }
static int __cdecl TestPeople(int *slots, int) { slots[0] = 3; return 1; }
static void __cdecl TestEffect(int, int, int) {}
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    if (argc > 1 && !wcscmp(argv[1], L"filters")) {
        static void *list[0x61];
        for (int i = 1; i < 0x61; ++i) list[i] = (void *)(size_t)(0x1000 + i);
        static VF2CustomEventsHost host = { 1, list, 0x61, TestPeople, TestName, TestEffect };
        B200CustomEvents_Startup(&host);
        for (int i = 1; i < 0x61; ++i) if (!list[i]) printf("%d ", i);
        printf("\n");
        return 0;
    }
    LoadCustomEvents();
    printf("%d\n", gCustomEventCount);
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        printf("E|"); Put(v.title); printf("|%d|%d\n", v.risky ? 1 : 0, v.pageCount);
        for (int p = 0; p < v.pageCount; ++p) {
            printf("P|"); Put(v.pages[p].text); printf("|%d\n", v.pages[p].choiceCount);
            for (int c = 0; c < v.pages[p].choiceCount; ++c) {
                CeChoice &ch = v.pages[p].choices[c];
                printf("C|"); Put(ch.label); printf("|%d\n", ch.outcomeCount);
                for (int o = 0; o < ch.outcomeCount; ++o) {
                    CeOutcome &oc = ch.outcomes[o];
                    printf("O|%d|%d|%d|", oc.weight, oc.next, oc.effectCount); Put(oc.result); printf("\n");
                    for (int x = 0; x < oc.effectCount; ++x)
                        printf("X|%d|%d|%d|%d\n", oc.effects[x].code, oc.effects[x].a, oc.effects[x].b,
                               oc.effects[x].target);
                }
            }
        }
    }
    return 0;
}
'''


def expected_dump(events: list[ce.CustomEvent]) -> str:
    out = [str(len(events))]
    for e in events:
        out.append(f"E|{e.title}|{int(e.risky)}|{len(e.pages)}")
        index = {p.name.lower(): i for i, p in enumerate(e.pages)}
        for p in e.pages:
            out.append(f"P|{p.text.replace(chr(10), chr(13) + chr(10))}|{len(p.choices)}")
            for c in p.choices:
                out.append(f"C|{c.label}|{len(c.outcomes)}")
                for o in c.outcomes:
                    out.append(f"O|{o.weight}|{index[o.next.lower()] if o.next else -1}|{len(o.effects)}|{o.result}")
                    out.extend(f"X|{ce.EFFECT_CODES[x.kind]}|{x.a}|{x.b}|{x.target}" for x in o.effects)
    return "\n".join(out) + "\n"


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("custom_events")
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


def test_the_dlls_reader_reads_back_exactly_what_the_patcher_compiled(harness):
    events = ce.parse(BRANCHING + "\nEvent: Zoë 日本語\nText: second \\ one\nChoice: Only\n", "t.txt")
    data, _ = ce.compile_events(events)
    target = harness.parent / ce.COMPILED_NAME
    target.write_bytes(data)
    run = subprocess.run([str(harness)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert run.stdout.decode("utf-8") == expected_dump(events)
    lines = data.decode().splitlines()
    second = next(i for i, line in enumerate(lines) if line.startswith("E\tZo"))
    target.write_bytes(("\r\n".join(lines[:second + 1] + ["Q\tbroken"]) + "\r\n").encode())
    run = subprocess.run([str(harness)], capture_output=True, timeout=60)
    assert run.stdout.decode("utf-8") == expected_dump(events[:1])


def test_the_dll_empties_exactly_the_filtered_stock_entries(harness):
    ini = harness.parent / "Content Filters.ini"
    ini.write_text("[ContentFilters]\r\n" + "".join(f"{f}={1 if f in ('F08', 'F21') else 0}\r\n"
                                                   for f in ce.FILTER_IDS), encoding="ascii")
    run = subprocess.run([str(harness), "filters"], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert [int(x) for x in run.stdout.split()] == ce.stock_events_kept_out({"F08", "F21"})
    ini.unlink()
    run = subprocess.run([str(harness), "filters"], capture_output=True, timeout=60)
    assert run.stdout.split() == []


# ===================================================================== events written in the game (2026-12-07)
# The owner: "i also want this to match vv!! it has the ability to write your own event in the window etc!!!" and "and
# put a cancel button for those too!!!!". The Custom Events window writes, edits and deletes the player's own events
# (b200customevents_writer.inc), the Virtual Villagers patcher's Custom Island Event dialogs for a family.
WRITER = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents_writer.inc"
WRITER_SOURCE = WRITER.read_text(encoding="utf-8")

WRITER_HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    char b[65536]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
static const char *__cdecl TestName(int) { return "Zo\xc3\xab"; }
static int __cdecl TestPeople(int *slots, int) { slots[0] = 3; return 1; }
static void __cdecl TestEffect(int, int, int) {}
static VF2CustomEventsHost gTestHost = { 1, 0, 0, TestPeople, TestName, TestEffect };

static void Dump() {
    printf("%d\n", gCustomEventCount);
    for (int e = 0; e < gCustomEventCount; ++e) {
        CeEvent &v = gCustomEvents[e];
        printf("E|"); Put(v.title); printf("|%d|%d|%d\n", v.risky ? 1 : 0, v.pageCount, v.written ? 1 : 0);
        for (int p = 0; p < v.pageCount; ++p) {
            printf("P|"); Put(v.pages[p].text); printf("|%d\n", v.pages[p].choiceCount);
            for (int c = 0; c < v.pages[p].choiceCount; ++c) {
                CeChoice &ch = v.pages[p].choices[c];
                printf("C|"); Put(ch.label); printf("|%d\n", ch.outcomeCount);
                for (int o = 0; o < ch.outcomeCount; ++o) {
                    CeOutcome &oc = ch.outcomes[o];
                    printf("O|%d|%d|%d|", oc.weight, oc.next, oc.effectCount); Put(oc.result); printf("\n");
                    for (int x = 0; x < oc.effectCount; ++x)
                        printf("X|%d|%d|%d|%d\n", oc.effects[x].code, oc.effects[x].a, oc.effects[x].b,
                               oc.effects[x].target);
                }
            }
        }
    }
}

static void File() {
    wchar_t path[MAX_PATH];
    CeWrittenPath(path, false);
    FILE *f = 0;
    if (_wfopen_s(&f, path, L"rb") != 0) f = 0;
    printf("FILE<<");
    if (f) { char b[65536]; size_t n = fread(b, 1, sizeof b, f); fwrite(b, 1, n, stdout); fclose(f); }
    else printf("(none)");
    printf(">>FILE\n");
}

// ---- the templates: each dialog's size, its controls and the room its words took
static void Walk(const char *name, Template &t) {
    const WORD *w = (const WORD *)t.Get();
    const DLGTEMPLATE *d = (const DLGTEMPLATE *)w;
    printf("T|%s|%d|%d|%d|%d\n", name, d->cx, d->cy, d->cdit, t.Used());
    int n = sizeof(DLGTEMPLATE) / 2 + 2;
    while (w[n++]) {}                           // the title
    ++n;                                        // the point size
    while (w[n++]) {}                           // the font
    for (int i = 0; i < d->cdit; ++i) {
        if (n % 2) ++n;
        const DLGITEMTEMPLATE *it = (const DLGITEMTEMPLATE *)(w + n);
        n += sizeof(DLGITEMTEMPLATE) / 2;
        int cls = w[n + 1];
        n += 2;
        printf("I|%d|%d|%d|%d|%d|%d|%lu|", (short)it->id, cls, it->x, it->y, it->cx, it->cy, it->style);
        Put((const wchar_t *)(w + n)); printf("\n");
        while (w[n++]) {}
        ++n;                                    // no creation data
    }
}

// ---- the dialogs, driven: every window the player can open, OK and Cancel
static HWND gWin[6], gEditor;
static int gMessages, gDeleteQuestions, gRisk = IDCANCEL, gPrice = IDOK;
static void Post(HWND dlg, int id) { PostMessageW(dlg, WM_COMMAND, MAKEWPARAM(id, BN_CLICKED), 0); }
static void Bak() {
    wchar_t path[MAX_PATH], bak[MAX_PATH];
    CeWrittenPath(path, false);
    _snwprintf_s(bak, MAX_PATH, _TRUNCATE, L"%s.before delete.bak", path);
    FILE *f = 0;
    if (_wfopen_s(&f, bak, L"rb") != 0) f = 0;
    printf("BAK<<");
    if (f) { char b[65536]; size_t n = fread(b, 1, sizeof b, f); fwrite(b, 1, n, stdout); fclose(f); }
    else printf("(none)");
    printf(">>BAK\n");
}
static int __cdecl Message(HWND, const wchar_t *text, UINT flags) {
    printf("MSG|"); Put(text); printf("\n");
    if (flags & MB_YESNO) return ++gDeleteQuestions == 1 ? IDNO : IDYES;   // the first Delete is answered No
    if (!wcsncmp(text, L"This event can lower", 20)) { printf("RISKFLAGS|%u\n", flags); return gRisk; }
    if (!wcsncmp(text, L"Do you want to buy", 18)) { printf("PRICEFLAGS|%u\n", flags); return gPrice; }
    if (gMessages >= 3) return IDOK;
    ++gMessages;
    switch (gMessages) {
    case 1:   // the outcome's chance "abc": refused; then 3 and an effect
        SetDlgItemTextW(gWin[CE_DLG_OUTCOME], ID_OC_CHANCE, L"3");
        Post(gWin[CE_DLG_OUTCOME], ID_OC_ADD);
        break;
    case 2:   // Sick with F08 ticked: refused; then Money 5 to 50, and OK in every dialog up to the writer
        SendDlgItemMessageW(gWin[CE_DLG_EFFECT], ID_EF_KIND, CB_SETCURSEL, 0, 0);
        CeEffectFields(gWin[CE_DLG_EFFECT]);
        SetDlgItemTextW(gWin[CE_DLG_EFFECT], ID_EF_FROM, L"5");
        SetDlgItemTextW(gWin[CE_DLG_EFFECT], ID_EF_TO, L"50");
        Post(gWin[CE_DLG_EFFECT], IDOK);
        Post(gWin[CE_DLG_OUTCOME], IDOK);
        Post(gWin[CE_DLG_ANSWER], IDOK);
        Post(gWin[CE_DLG_WRITER], IDOK);
        break;
    case 3:   // the 61-letter title: refused; then a good one
        SetDlgItemTextW(gWin[CE_DLG_WRITER], ID_WR_TITLE, L"Picnic");
        Post(gWin[CE_DLG_WRITER], IDOK);
        break;
    }
    return IDOK;
}
static int gWriters, gBacks, gEditors, gTexts;
// one answer "Go" whose one outcome has `fx`, put in the editor's event as its own dialogs would
static void OneAnswer(HWND dlg, CeEffect fx) {
    CeWriterEdit *s = (CeWriterEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
    WAnswer &a = s->e.answers[s->e.answerCount++];
    memset(&a, 0, sizeof(a));
    a.label = CeDup(L"Go");
    a.outcomeCount = 1;
    a.outcomes[0].weight = 1;
    a.outcomes[0].result = CeDup(L"");
    a.outcomes[0].effectCount = 1;
    a.outcomes[0].effects[0] = fx;
}
static void __cdecl Step(HWND dlg, int which) {
    if (which == CE_DLG_TEXT) {                  // "Not in this game..." then the "?" help: shown, then closed
        ++gTexts;
        wchar_t text[400];
        GetDlgItemTextW(dlg, ID_CE_ABOUT, text, 400);
        wchar_t *end = wcschr(text, L'\r');
        if (end) *end = 0;
        printf("TEXT|"); Put(text); printf("\n");
        Post(dlg, IDOK);
        Post(gEditor, gTexts == 1 ? ID_WR_HELP : IDCANCEL);
        return;
    }
    if (which == CE_DLG_EDITOR) {
        gEditor = dlg;
        ++gEditors;
        CeWriterEdit *s = (CeWriterEdit *)GetWindowLongPtrW(dlg, DWLP_USER);
        wchar_t title[80];
        GetDlgItemTextW(dlg, ID_WR_TITLE, title, 80);
        printf("EDITOR|%d|", gEditors); Put(title);
        printf("|%d|%d|%d\n", s->e.answerCount, (int)SendDlgItemMessageW(dlg, ID_WR_WHO, CB_GETCOUNT, 0, 0),
               (int)SendDlgItemMessageW(dlg, ID_WR_WHO, CB_GETCURSEL, 0, 0));
        switch (gEditors) {
        case 1:   // typed, then "Not in this game...", "?", and Cancel: the words are kept
            SetDlgItemTextW(dlg, ID_WR_TITLE, L"Draft one");
            SetDlgItemTextW(dlg, ID_WR_TEXT, L"Kept.");
            Post(dlg, ID_WR_OMITTED);
            break;
        case 2:   // the draft again; From the library...
            Post(dlg, ID_WR_LIBRARY);
            break;
        case 3:   // empty again (the draft was queued); a risky event, Cancel on the risk question
            SetDlgItemTextW(dlg, ID_WR_TITLE, L"Risky");
            SetDlgItemTextW(dlg, ID_WR_TEXT, L"Careful.");
            OneAnswer(dlg, { CE_HEALTH, -5, 0, 0 });
            gRisk = IDCANCEL;
            Post(dlg, IDOK);
            break;
        case 4:   // the risky draft kept; OK on the risk, Cancel on the price
            gRisk = IDOK; gPrice = IDCANCEL;
            Post(dlg, IDOK);
            break;
        case 5:   // OK on both, the family member picked: queued
            gPrice = IDOK;
            SendDlgItemMessageW(dlg, ID_WR_WHO, CB_SETCURSEL, 1, 0);
            Post(dlg, IDOK);
            break;
        default:  // a Sick effect while F08 is ticked: refused, the purchase ends
            SetDlgItemTextW(dlg, ID_WR_TITLE, L"Sick");
            SetDlgItemTextW(dlg, ID_WR_TEXT, L"Achoo.");
            OneAnswer(dlg, { CE_SICK, 5, 0, 0 });
            Post(dlg, IDOK);
            break;
        }
        return;
    }
    if (which == CE_DLG_EDITOR_BACK) {           // the library was cancelled: Queue event with the draft
        printf("EDITOR_BACK\n");
        Post(dlg, IDOK);
        return;
    }
    if (which != CE_DLG_LIST_BACK) gWin[which] = dlg;
    wchar_t count[80];
    GetDlgItemTextW(dlg, which == CE_DLG_WRITER ? ID_WR_TITLE_COUNT : ID_AN_LABEL_COUNT, count, 80);
    switch (which) {
    case CE_DLG_LIST:
        printf("LIST|%d|%d\n", (int)SendDlgItemMessageW(dlg, ID_CE_LIST, LB_GETCOUNT, 0, 0),
               IsWindowEnabled(GetDlgItem(dlg, ID_CE_PLAY)) ? 1 : 0);
        Post(dlg, ID_CE_WRITE);
        break;
    case CE_DLG_WRITER:
        ++gWriters;
        if (gWriters == 1) {           // a new event, Cancel: nothing is saved
            SetDlgItemTextW(dlg, ID_WR_TITLE, L"Never saved");
            SetDlgItemTextW(dlg, ID_WR_TEXT, L"Gone.");
            Post(dlg, IDCANCEL);
        } else if (gWriters == 2) {    // a title one letter too long, the text, one answer
            wchar_t title[62];
            for (int i = 0; i < 61; ++i) title[i] = L'T';
            title[61] = 0;
            SetDlgItemTextW(dlg, ID_WR_TITLE, title);
            GetDlgItemTextW(dlg, ID_WR_TITLE_COUNT, count, 80);
            printf("COUNT|"); Put(count); printf("\n");
            SetDlgItemTextW(dlg, ID_WR_TEXT, L"  Hello {name}\r\n\r\nSecond line\r\n");
            Post(dlg, ID_WR_ADD);
        } else {                       // Edit..., a change, then Cancel: nothing changes
            wchar_t title[80];
            GetDlgItemTextW(dlg, ID_WR_TITLE, title, 80);
            printf("EDIT|"); Put(title); printf("|%d\n",
                   (int)SendDlgItemMessageW(dlg, ID_WR_ANSWERS, LB_GETCOUNT, 0, 0));
            SetDlgItemTextW(dlg, ID_WR_TITLE, L"Changed");
            Post(dlg, IDCANCEL);
        }
        break;
    case CE_DLG_ANSWER:
        SetDlgItemTextW(dlg, ID_AN_LABEL, L"Yes");
        Post(dlg, ID_AN_ADD);
        break;
    case CE_DLG_OUTCOME:
        SetDlgItemTextW(dlg, ID_OC_CHANCE, L"abc");
        SetDlgItemTextW(dlg, ID_OC_RESULT, L"Good");
        Post(dlg, IDOK);
        break;
    case CE_DLG_EFFECT:
        SendDlgItemMessageW(dlg, ID_EF_KIND, CB_SETCURSEL, CE_SICK - CE_MONEY, 0);
        CeEffectFields(dlg);
        Post(dlg, IDOK);
        break;
    case CE_DLG_LIST_BACK:
        ++gBacks;
        printf("BACK|%d|%d|%d\n", gBacks, gCustomEventCount, CeWrittenCount());
        File();
        Bak();
        if (gBacks == 1) Post(dlg, ID_CE_WRITE);
        else if (gBacks == 2) Post(dlg, ID_CE_EDIT);
        else if (gBacks <= 4) Post(dlg, ID_CE_DELETE);
        else Post(dlg, IDCANCEL);
        break;
    }
}

// The Effect window's three looks rows (the owner, 2026-12-13, item 26): each picked, its hint and what OK would keep.
static int gLooksRow;
static void LooksStep(HWND dlg, int which) {
    if (which != CE_DLG_EFFECT) return;
    printf("SHOWN|%d\n", (int)SendDlgItemMessageW(dlg, ID_EF_KIND, CB_GETCURSEL, 0, 0));
    printf("ROWS|%d\n", (int)SendDlgItemMessageW(dlg, ID_EF_KIND, CB_GETCOUNT, 0, 0));
    SendDlgItemMessageW(dlg, ID_EF_KIND, CB_SETCURSEL, (WPARAM)gLooksRow, 0);
    CeEffectFields(dlg);
    wchar_t hint[1200], name[200];
    GetDlgItemTextW(dlg, ID_EF_HINT, hint, 1200);
    SendDlgItemMessageW(dlg, ID_EF_KIND, CB_GETLBTEXT, (WPARAM)gLooksRow, (LPARAM)name);
    CeEffect x;
    bool read = CeEffectRead(dlg, x);
    printf("ROW|"); Put(name); printf("|%d|%d|%d|%d|%d|%d|%d|", read ? 1 : 0, x.code, x.a, x.b, x.target,
           IsWindowEnabled(GetDlgItem(dlg, ID_EF_WHO)) ? 1 : 0, IsWindowEnabled(GetDlgItem(dlg, ID_EF_FROM)) ? 1 : 0);
    Put(hint); printf("\n");
    Post(dlg, IDCANCEL);
}

int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    gTestWrittenFolder = argc > 2 ? argv[2] : 0;
    if (!wcscmp(argv[1], L"looks")) {
        CeEffect bad[] = { { CE_SEX_CHANGE, 0, 0, 1 }, { CE_PRESENTATION, 2, 0, 0 }, { CE_PRESENTATION, 1, 0, 1 },
                           { 21, 0, 0, 0 }, { CE_SEX_CHANGE, 0, 0, 0 }, { CE_PRESENTATION, 1, 0, 0 },
                           { CE_PRESENTATION, 0, 0, 0 } };
        for (const CeEffect &x : bad) printf("VALID|%d|%d|%d|%d\n", x.code, x.a, x.target, CeEffectValid(x) ? 1 : 0);
        for (int k = 4; k < 7; ++k) {
            wchar_t words[400];
            CeEffectWords(bad[k], words, 400);
            printf("WORDS|"); Put(words); printf("\n");
        }
        gTestDialog = LooksStep;
        for (gLooksRow = 14; gLooksRow < 17; ++gLooksRow) {
            CeEffect x = bad[gLooksRow - 10];
            CeEditEffect(0, x);
        }
        // saved in a written event and read back: the compiler's own lines
        LoadCustomEvents();
        static WEvent e;
        e.title = CeDup(L"Looks");
        e.text = CeDup(L"Hi {name}");
        e.answerCount = 1;
        e.answers[0].label = CeDup(L"Go");
        e.answers[0].outcomeCount = 1;
        e.answers[0].outcomes[0].weight = 1;
        e.answers[0].outcomes[0].result = CeDup(L"");
        e.answers[0].outcomes[0].effectCount = 3;
        for (int k = 0; k < 3; ++k) e.answers[0].outcomes[0].effects[k] = bad[4 + k];
        printf("at %d\n", CeCommit(-1, &e));
        File();
        gCustomEventCount = 0;
        gCustomEventsLoaded = false;
        LoadCustomEvents();
        Dump();
        return 0;
    }
    if (!wcscmp(argv[1], L"templates")) {
        Walk("list", CustomEventsTemplate());
        Walk("writer", CeWriterTemplate());
        Walk("answer", CeAnswerTemplate());
        Walk("outcome", CeOutcomeTemplate());
        Walk("effect", CeEffectTemplate());
        Walk("editor", CeEditorTemplate());
        Walk("text", CeTextTemplate(L"Not in This Game"));
        return 0;
    }
    if (!wcscmp(argv[1], L"roundtrip")) {
        LoadCustomEvents();
        static WEvent e[3];
        e[0].title = CeDup(L"Zoë 日本語 \U0001F600");
        e[0].text = CeDup(L"Back\\slash and\ttab");
        e[0].answerCount = 2;
        WAnswer &go = e[0].answers[0];
        go.label = CeDup(L"Go");
        go.outcomeCount = 2;
        go.outcomes[0].weight = 2; go.outcomes[0].result = CeDup(L"Lost money");
        go.outcomes[0].effectCount = 2;
        go.outcomes[0].effects[0] = { CE_MONEY, -20, -20, 0 };
        go.outcomes[0].effects[1] = { CE_HEALTH, -5, 0, 0 };
        go.outcomes[1].weight = 1; go.outcomes[1].result = CeDup(L"");
        CeEffect all[] = { { CE_FOOD_SET, 0, 0, 0 }, { CE_SICK, 5, 0, 1 }, { CE_CURE, 0, 0, 0 },
                           { CE_PROMOTE, 0, 0, 1 }, { CE_HOUSE_MESS, 4, 0, 0 }, { CE_WEEDS, 15, 0, 0 },
                           { CE_CLEAN_HOUSE, 0, 0, 0 }, { CE_CLEAN_YARD, 0, 0, 0 }, { CE_HAPPINESS, 10, 0, 1 },
                           { CE_ENERGY, -3, 0, 0 }, { CE_FED, 30, 0, 1 }, { CE_FOOD, 10, 40, 0 } };
        go.outcomes[1].effectCount = 12;
        for (int k = 0; k < 12; ++k) go.outcomes[1].effects[k] = all[k];
        e[0].answers[1].label = CeDup(L"Stay");
        e[1].title = CeDup(L"Only OK");
        e[1].text = CeDup(L"Nothing to answer.");
        e[2].title = CeDup(L"OK with effects");
        e[2].text = CeDup(L"A gift.");
        e[2].answerCount = 1;
        e[2].answers[0].label = CeDup(L"");
        e[2].answers[0].outcomeCount = 1;
        e[2].answers[0].outcomes[0].weight = 1;
        e[2].answers[0].outcomes[0].result = CeDup(L"");
        e[2].answers[0].outcomes[0].effectCount = 1;
        e[2].answers[0].outcomes[0].effects[0] = { CE_MONEY, 100, 100, 0 };
        gTestSaveFails = 1;                     // a save that fails changes nothing
        int failed = CeCommit(-1, &e[0]);
        printf("failed %d %d\n", failed, gCustomEventCount);
        File();
        for (int k = 0; k < 3; ++k) printf("at %d\n", CeCommit(-1, &e[k]));
        File();
        gCustomEventsLoaded = false;            // read again from the file, as the next game start does
        gCustomEventCount = 0;
        LoadCustomEvents();
        Dump();
        // edited in the dialogs' own form and saved again: the same lines
        static WEvent back;
        WFromEvent(back, gCustomEvents[0]);
        printf("edit %d\n", CeCommit(0, &back));
        File();
        int deleted = CeCommit(1, 0);
        printf("delete %d %d\n", deleted, CeWrittenCount());
        Dump();
        return 0;
    }
    if (!wcscmp(argv[1], L"replacefails")) {    // a damaged file; the first save fails at its very end, then one works
        LoadCustomEvents();
        printf("loaded %d\n", gCustomEventCount);
        static WEvent add;
        add.title = CeDup(L"Added");
        add.text = CeDup(L"New words.");
        gTestReplaceFails = 1;
        printf("at %d\n", CeCommit(-1, &add));
        File();
        printf("at %d\n", CeCommit(-1, &add));
        return 0;
    }
    if (!wcscmp(argv[1], L"damaged") || !wcscmp(argv[1], L"unreadable")) {   // read, then one more event saved
        gTestReadFails = !wcscmp(argv[1], L"unreadable");   // there, but it could not be read
        LoadCustomEvents();
        printf("loaded %d\n", gCustomEventCount);
        for (int i = 0; i < gCustomEventCount; ++i) printf("risky %d\n", gCustomEvents[i].risky ? 1 : 0);
        static WEvent add;
        add.title = CeDup(L"Added");
        add.text = CeDup(L"New words.");
        printf("at %d\n", CeCommit(-1, &add));
        printf("loaded %d\n", gCustomEventCount);
        return 0;
    }
    if (!wcscmp(argv[1], L"dialogs")) {
        B200CustomEvents_Startup(&gTestHost);
        gContentFilters = CE_FILTER_F08;        // Content Filters: F08 ticked
        gTestMessage = Message;
        gTestDialog = Step;
        for (int round = 1; round <= 6; ++round) {
            int chosen = B200CustomEvents_ChooseFor(2000);
            printf("CHOSEN|%d\n", chosen);
            printf("WHY|%d\n", B200CustomEvents_ChooseWhy());
            if (chosen) {                        // the family member picked for it, once
                int first = CeTakeWho(chosen - 1);
                printf("WHO|%d|%d\n", first, CeTakeWho(chosen - 1));
                File();
            }
        }
        return 0;
    }
    return 1;
}
'''


@pytest.fixture(scope="module")
def writer_harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("custom_events_writer")
    src = tmp / "writer_harness.cpp"
    src.write_text(WRITER_HARNESS.replace("@SOURCE@", DLL_SOURCE.as_posix()), encoding="utf-8")
    exe = tmp / "writer_harness.exe"
    bat = tmp / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n', encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe


ROUNDTRIP = """\
Event: Zoë 日本語 😀
Text: Back\\slash and\ttab
Choice: Go
    Outcome: 2
    Result: Lost money
    Money: -20
    Health: -5 person
    Outcome: 1
    Food: set 0
    Sick: skin rash everyone
    Cure: person
    Promote: everyone
    House mess: 4
    Weeds: 15
    Clean house: yes
    Clean yard: yes
    Happiness: +10 everyone
    Energy: -3 person
    Fed: +30 everyone
    Food: 10 to 40
Choice: Stay

Event: Only OK
Text: Nothing to answer.

Event: OK with effects
Text: A gift.
Money: +100
"""


def file_block(out: str, n: int = 0) -> str:
    return re.findall(r"FILE<<(.*?)>>FILE", out, flags=re.S)[n]


def test_a_written_event_is_saved_in_exactly_the_compilers_lines_and_reads_back(writer_harness, tmp_path):
    events = ce.parse(ROUNDTRIP, "t.txt")
    assert all(e.ok for e in events), [e.problems for e in events]
    compiled, _ = ce.compile_events(events)
    run = subprocess.run([str(writer_harness), "roundtrip", str(tmp_path / "written")], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = run.stdout.decode("utf-8")
    assert out.startswith("failed -1 0\n")                                  # nothing saved, nothing changed
    assert file_block(out, 0) == "(none)"
    assert "at 0\nat 1\nat 2\n" in out
    # byte for byte the compiler's file (a tab is saved as the space the reader shows for one)
    compiled = compiled.replace(b"\\t", b" ")
    assert file_block(out, 1).encode("utf-8") == compiled
    dump = out.split(">>FILE\n", 2)[2].split("edit ", 1)[0]
    want = expected_dump(events).replace("\t", " ")                        # the reader shows a tab as a space
    lines = want.splitlines()
    lines = [line + "|1" if line.startswith("E|") else line for line in lines]   # each one written in the game
    assert dump == "\n".join(lines) + "\n"
    # edited in the dialogs' form and saved again: the same lines
    assert "edit 0\n" in out and file_block(out, 2).encode("utf-8") == compiled
    assert "delete -2 2\n" in out
    after = out.split("delete -2 2\n", 1)[1]
    assert after.startswith("2\nE|Zo") and "E|Only OK" not in after and "E|OK with effects|0|1|1" in after
    assert (tmp_path / "written" / "Written Events.dat").is_file()
    assert not (tmp_path / "written" / "Written Events.dat.new").exists()  # the new file was moved over the old


GOOD_EVENT = "E\tFirst\t0\t1\nP\tHello.\t1\nC\tGo\t1\nO\t1\t-1\t1\tFine.\nX\t1\t5\t5\t0\n"
LATER_EVENT = "E\tThird\t0\t1\nP\tLater.\t0\n"


def test_a_written_file_that_did_not_read_whole_is_set_aside_never_written_over(writer_harness, tmp_path):
    """The VV-to-VF porting audit (2026-12-10): a damaged Written Events.dat was read up to the damage, and the next
    save wrote only those events over it, so every event after the damage was lost. A file not read whole is now set
    aside first ("Written Events.dat.damaged", kept as it was; an earlier one is never replaced), then saved."""
    folder = tmp_path / "written"
    folder.mkdir()
    damaged = ("VF2CE\t1\n" + GOOD_EVENT + "E\tSecond\t0\t1\nP\tBroken.\t1\nC\tGo\t1\nO\t1\t-1\t1\t\nX\t99\t1\t1\t0\n"
               + LATER_EVENT).encode("utf-8")
    (folder / "Written Events.dat").write_bytes(damaged)
    (folder / "Written Events.dat.damaged").write_bytes(b"an earlier one")
    run = subprocess.run([str(writer_harness), "damaged", str(folder)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = run.stdout.decode("utf-8").splitlines()
    assert out[0] == "loaded 1" and "at 1" in out and out[-1] == "loaded 2"
    assert (folder / "Written Events.dat.damaged").read_bytes() == b"an earlier one"
    assert (folder / "Written Events.dat.damaged2").read_bytes() == damaged          # every event kept, as it was
    saved = (folder / "Written Events.dat").read_text(encoding="utf-8")
    assert "E\tFirst\t" in saved and "E\tAdded\t" in saved
    # a whole file is written over as before (nothing set aside)
    whole = tmp_path / "whole"
    whole.mkdir()
    (whole / "Written Events.dat").write_bytes(("VF2CE\t1\n" + GOOD_EVENT + LATER_EVENT).encode("utf-8"))
    run = subprocess.run([str(writer_harness), "damaged", str(whole)], capture_output=True, timeout=60)
    out = run.stdout.decode("utf-8").splitlines()
    assert out[0] == "loaded 2" and out[-1] == "loaded 3"
    assert sorted(p.name for p in whole.iterdir()) == ["Written Events.dat"]


DAMAGED = ("VF2CE\t1\n" + GOOD_EVENT + "E\tSecond\t0\t1\nP\tBroken.\t1\nC\tGo\t1\nO\t1\t-1\t1\t\nX\t99\t1\t1\t0\n"
           + LATER_EVENT).encode("utf-8")


def test_a_damaged_file_stays_in_place_when_the_save_fails_after_it_was_kept(writer_harness, tmp_path):
    """The reviewer on #669: the damaged file was MOVED aside before the new one was written, so a save that failed
    after that (the new file not made, not written, not moved over) left no "Written Events.dat" at all. It is copied
    now, it stays until the new one replaces it, and a save that fails and is made again copies it only once."""
    folder = tmp_path / "written"
    folder.mkdir()
    (folder / "Written Events.dat").write_bytes(DAMAGED)
    run = subprocess.run([str(writer_harness), "replacefails", str(folder)], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = run.stdout.decode("utf-8")
    assert out.startswith("loaded 1\nat -1\n")
    assert file_block(out).encode("utf-8") == DAMAGED                     # the failed save left the file as it was
    assert out.rstrip().endswith("at 1")
    assert sorted(p.name for p in folder.iterdir()) == ["Written Events.dat", "Written Events.dat.damaged"]
    assert (folder / "Written Events.dat.damaged").read_bytes() == DAMAGED
    saved = (folder / "Written Events.dat").read_text(encoding="utf-8")
    assert "E\tFirst\t" in saved and "E\tAdded\t" in saved


def test_a_written_file_that_could_not_be_read_whole_is_never_written_over(writer_harness, tmp_path):
    """The reviewer on #669: a written file that was there but could not be opened or read, one of 64 MB or more, or
    one with a NUL inside it (the reader stopped there and called it whole) was not marked damaged, so the next save
    wrote the events in memory (none, or those before the NUL) over the player's whole file. Each is kept now."""
    cases = {
        "unreadable": ("unreadable", ("VF2CE\t1\n" + GOOD_EVENT + LATER_EVENT).encode("utf-8")),
        "nul_inside": ("damaged", ("VF2CE\t1\n" + GOOD_EVENT).encode("utf-8") + b"\0" + LATER_EVENT.encode("utf-8")),
        "too_big": ("damaged", ("VF2CE\t1\n" + GOOD_EVENT).encode("utf-8") + b"\n" * (64 << 20)),
    }
    for name, (mode, data) in cases.items():
        folder = tmp_path / name
        folder.mkdir()
        (folder / "Written Events.dat").write_bytes(data)
        run = subprocess.run([str(writer_harness), mode, str(folder)], capture_output=True, timeout=120)
        assert run.returncode == 0, (name, run.stderr)
        assert sorted(p.name for p in folder.iterdir()) == ["Written Events.dat", "Written Events.dat.damaged"], name
        assert (folder / "Written Events.dat.damaged").read_bytes() == data, name
    # a file that is not there at all is a fresh start: nothing to keep
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    run = subprocess.run([str(writer_harness), "damaged", str(fresh)], capture_output=True, timeout=60)
    assert run.stdout.decode("utf-8").splitlines() == ["loaded 0", "at 0", "loaded 1"]
    assert sorted(p.name for p in fresh.iterdir()) == ["Written Events.dat"]


def test_a_files_amounts_and_risk_are_checked_again_when_it_is_read(writer_harness, tmp_path):
    """The VV-to-VF porting audit (2026-12-10): the reader took a file's amounts and its risky flag as written. A value
    the editor and the compiler refuse (money past 1,000,000, a weight past 1,000, a target that is not person or
    everyone) now stops the reading there, as a damaged line does; and an event that can lower health or set the food
    to 0 always asks at the player's own risk, whatever its flag says."""
    cases = {
        "money": "X\t1\t5\t2000000000\t0\n",
        "weight": None,
        "target": "X\t4\t5\t0\t7\n",
        "food_set_everyone": "X\t3\t0\t0\t1\n",
    }
    for name, effect in cases.items():
        folder = tmp_path / name
        folder.mkdir()
        if name == "weight":
            event = "E\tBad\t0\t1\nP\tHi.\t1\nC\tGo\t1\nO\t5000\t-1\t0\tOk.\n"
        else:
            event = "E\tBad\t0\t1\nP\tHi.\t1\nC\tGo\t1\nO\t1\t-1\t1\tOk.\n" + effect
        (folder / "Written Events.dat").write_bytes(("VF2CE\t1\n" + GOOD_EVENT + event).encode("utf-8"))
        run = subprocess.run([str(writer_harness), "damaged", str(folder)], capture_output=True, timeout=60)
        out = run.stdout.decode("utf-8").splitlines()
        assert out[0] == "loaded 1", (name, out)
    folder = tmp_path / "risky"
    folder.mkdir()
    risky = "E\tSneaky\t0\t1\nP\tHi.\t1\nC\tGo\t1\nO\t1\t-1\t1\tOuch.\nX\t5\t-30\t0\t0\n"
    (folder / "Written Events.dat").write_bytes(("VF2CE\t1\n" + GOOD_EVENT + risky).encode("utf-8"))
    run = subprocess.run([str(writer_harness), "damaged", str(folder)], capture_output=True, timeout=60)
    out = run.stdout.decode("utf-8").splitlines()
    assert out[:3] == ["loaded 2", "risky 0", "risky 1"]


def test_the_dialogs_fit_and_hold_ok_and_cancel(writer_harness):
    run = subprocess.run([str(writer_harness), "templates"], capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    dialogs: dict[str, dict] = {}
    for line in run.stdout.decode("utf-8").splitlines():
        part = line.split("|")
        if part[0] == "T":
            current = dialogs[part[1]] = {"size": (int(part[2]), int(part[3])), "count": int(part[4]),
                                          "used": int(part[5]), "items": []}
        else:
            current["items"].append((int(part[1]), int(part[2]), *map(int, part[3:7]), int(part[7]), part[8]))
    assert set(dialogs) == {"list", "writer", "answer", "outcome", "effect", "editor", "text"}
    expected = {"list": 9, "writer": 14, "answer": 11, "outcome": 13, "effect": 13, "editor": 20, "text": 2}
    for name, d in dialogs.items():
        w, h = d["size"]
        assert d["count"] == len(d["items"]) == expected[name], name
        assert d["used"] < 8192, name                                   # the template's buffer
        ids = [i[0] for i in d["items"]]
        assert (2 in ids) == (name != "text"), name                     # Cancel (IDCANCEL), but a text only closes
        assert (1 in ids) == (name != "list"), name                     # OK, but the list plays or cancels
        for item_id, cls, x, y, cx, cy, _style, text in d["items"]:
            # every control inside the dialog, a margin kept (a combo box's height is its open list)
            assert x >= 10 and y >= 10 and x + cx <= w - 10, (name, item_id, text)
            assert cls == 0x85 or y + cy <= h - 6, (name, item_id, text)
        buttons = [i for i in d["items"] if i[1] == 0x80]
        for a in buttons:
            for b in buttons:
                if a is not b:   # no two buttons overlap
                    assert a[2] + a[4] <= b[2] or b[2] + b[4] <= a[2] or a[3] + a[5] <= b[3] or b[3] + b[5] <= a[3]
    list_texts = [i[7] for i in dialogs["list"]["items"]]
    assert list_texts[4:] == ["Write a New Event...", "Edit...", "Delete", "Play This Event", "Cancel"]
    # the "Not offered:" note: read-only, scrolling, above the list
    note = dialogs["list"]["items"][0]
    assert note[1] == 0x81 and note[6] & 0x800 and note[6] & 0x200000 and note[3] < dialogs["list"]["items"][1][3]
    # the Custom Event editor (VV's dialog 302): its caption's words, Queue event the default, then Cancel
    editor = dialogs["editor"]["items"]
    texts = [i[7] for i in editor]
    for words in ("Event title:", "Description:", "Family member in the picture:", "Not in this game...",
                  "From the library...", "?", "Queue event", "Cancel"):
        assert words in texts, words
    queue = next(i for i in editor if i[7] == "Queue event")
    assert queue[0] == 1 and queue[6] & 0xF == 1                         # IDOK, BS_DEFPUSHBUTTON
    assert sum(1 for i in editor if i[1] == 0x80 and i[6] & 0xF == 1) == 1
    # every text box the player types in is never cut: multi-line ones scroll, single-line ones scroll sideways
    for name in ("writer", "answer", "outcome", "effect", "editor"):
        for item_id, cls, *_rest, style, _text in dialogs[name]["items"]:
            if cls == 0x81 and not style & 0x800:                       # an edit, not ES_READONLY
                assert style & (0x4 | 0x80), (name, item_id)            # ES_MULTILINE or ES_AUTOHSCROLL
                if style & 0x4:
                    assert style & 0x200000 and style & 0x1000, (name, item_id)   # WS_VSCROLL, ES_WANTRETURN


def test_cancel_keeps_nothing_ok_saves_and_every_value_is_checked(writer_harness, tmp_path):
    folder = tmp_path / "written"
    run = subprocess.run([str(writer_harness), "dialogs", str(folder)], capture_output=True, timeout=120)
    assert run.returncode == 0, run.stderr
    out = run.stdout.decode("utf-8")
    lines = out.splitlines()
    # the bought row opens the Custom Event editor first (the area 1 spec: VV's dialog 302), empty, Random picked
    # (Random and the one family member at home)
    assert lines[0] == "EDITOR|1||0|2|0"
    # "Not in this game..." and the "?" help, each in a scrolling window of its own; then Cancel
    assert lines[1] == "TEXT|The Virtual Villagers patcher's Custom Island Event can do some things this game cannot:"
    assert lines[2].startswith("TEXT|Write your own event here")
    assert lines[3:5] == ["CHOSEN|0", "WHY|0"]
    # what was typed is kept for the next time (VV's draft); From the library... opens the list
    assert lines[5] == "EDITOR|2|Draft one|0|2|0"
    # the list opens with no events at all, Play grayed out
    assert lines[6] == "LIST|0|0"
    # the first writer was cancelled: nothing saved, no file, no event
    assert lines[7] == "BACK|1|0|0" and file_block(out, 0) == "(none)"
    # the counter says a title one letter too long is too long
    assert "COUNT|61 / 60 characters - too long" in lines
    messages = [line[4:] for line in lines if line.startswith("MSG|")]
    assert messages[:3] == [
        "The chance must be a whole number from 1 to 1,000.",
        "Your Content Filters keep sickness out (F08 Serious illness and medical emergencies), so this effect cannot "
        "be used. To use it, untick that filter in the patcher's Content Filters settings and patch again.",
        "The title must be 1 to 60 characters long.",
    ]
    # OK saved it, in the compiler's own lines
    want, _ = ce.compile_events(ce.parse("Event: Picnic\nText: Hello {name}\n\n    Second line\nChoice: Yes\n"
                                         "    Outcome: 3\n    Result: Good\n    Money: 5 to 50\n", "t.txt"))
    assert "BACK|2|1|1" in lines and file_block(out, 1).encode("utf-8") == want
    # Edit... then Cancel: the event as it was, and the file the same
    assert "EDIT|Picnic|1" in lines
    assert "BACK|3|1|1" in lines and file_block(out, 2).encode("utf-8") == want
    # Delete asks first: No keeps it, Yes deletes it, after the file was kept as "<file>.before delete.bak"
    assert messages[3] == messages[4] == 'Delete "Picnic"? It is gone for good: this cannot be undone.'
    assert "BACK|4|1|1" in lines and "BACK|5|0|0" in lines
    baks = re.findall(r"BAK<<(.*?)>>BAK", out, flags=re.S)
    assert baks[:3] == ["(none)"] * 3                                      # nothing kept before a delete
    assert baks[3] == "(none)"                                             # No: nothing deleted, nothing kept
    assert baks[4].encode("utf-8") == want                                 # Yes: the file as it was
    assert file_block(out, 4) == "VF2CE\t1\r\n"
    assert (folder / "Written Events.dat.before delete.bak").read_bytes() == want
    # the library's Cancel goes back to the editor; Queue event asks the price, then saves and queues the draft
    back = lines.index("EDITOR_BACK")
    assert lines[back + 1] == "MSG|Do you want to buy Custom Event for $2,000?"
    assert lines[back + 2:back + 4] == ["", "Press OK to confirm, or Cancel."]
    assert lines[back + 4] == "PRICEFLAGS|%d" % (0x1 | 0x20)                 # MB_OKCANCEL | MB_ICONQUESTION
    assert lines[back + 5:back + 8] == ["CHOSEN|1", "WHY|0", "WHO|-1|-1"]   # Random: nobody kept for it
    queued = ce.compile_events(ce.parse("Event: Draft one\nText: Kept.\n", "t.txt"))[0]
    assert file_block(out, 5).encode("utf-8") == queued
    # queued: the draft is done; a risky event asks first, and Cancel there ends the purchase
    risk = ["MSG|This event can lower health or set the food to 0.", "",
            "Recommended to make a backup of the save. May cause issues with gameplay. Continue at your own risk!",
            "RISKFLAGS|%d" % (0x1 | 0x100 | 0x30 | 0x40000)]   # OK/Cancel, Cancel the default, a warning, on top
    third = lines.index("EDITOR|3||0|2|0")
    assert lines[third + 1:third + 7] == risk + ["CHOSEN|0", "WHY|5"]
    # the risky draft kept: OK on the risk, No on the price ends it
    fourth = lines.index("EDITOR|4|Risky|1|2|0")
    assert lines[fourth + 1:fourth + 5] == risk
    assert lines[fourth + 5:fourth + 10] == ["MSG|Do you want to buy Custom Event for $2,000?", "",
                                             "Press OK to confirm, or Cancel.", "PRICEFLAGS|33", "CHOSEN|0"]
    assert lines[fourth + 10] == "WHY|4"
    # OK on both, the family member picked: queued, after the draft; that member is kept for it once
    fifth = lines.index("EDITOR|5|Risky|1|2|0")
    assert lines[fifth + 9:fifth + 12] == ["CHOSEN|2", "WHY|0", "WHO|3|-1"]
    # a Sick effect while F08 is ticked: refused (the purchase ends; the executable logs it)
    sixth = lines.index("EDITOR|6||0|2|0")
    assert lines[sixth + 1].startswith("MSG|This event has a Sick effect, and your Content Filters keep sickness out")
    assert lines[sixth + 2:] == ["CHOSEN|0", "WHY|6"]


LOOKS_EVENT = ("Event: Looks\nText: Hi {name}\nChoice: Go\n    Sex change: yes\n    Gender presentation: other\n"
               "    Gender presentation: own\n")


def test_a_sex_change_and_a_gender_presentation_compile_with_the_virtual_villagers_numbers():
    ev = one(LOOKS_EVENT)
    assert ev.ok, ev.problems
    fx = ev.pages[0].choices[0].outcomes[0].effects
    assert [(x.kind, x.a, x.b, x.target) for x in fx] == [("sex_change", 0, 0, 0), ("presentation", 1, 0, 0),
                                                          ("presentation", 0, 0, 0)]
    assert not ev.risky and ev.tags() == set()                          # no filter, never at the player's own risk
    data, _ = ce.compile_events([ev])
    assert "X\t22\t0\t0\t0" in data.decode() and "X\t23\t1\t0\t0" in data.decode() and "X\t23\t0\t0\t0" in data.decode()
    assert (ce.EFFECT_CODES["sex_change"], ce.EFFECT_CODES["presentation"]) == (22, 23)
    assert "enum { CE_SEX_CHANGE = 22, CE_PRESENTATION = 23 };" in DLL


@pytest.mark.parametrize("line, problem", [
    ("Sex change: everyone", "for the event's person only"),
    ("Gender presentation: maybe", "write other"),
    ("Gender presentation: yes", "write other"),
])
def test_a_sex_change_and_a_gender_presentation_refuse_with_their_reason(line, problem):
    ev = one(f"Event: E\nText: x\n{line}\n")
    assert not ev.ok and any(problem in p for p in ev.problems), ev.problems


def test_the_effect_window_offers_the_sex_change_and_both_looks_and_saves_the_compilers_lines(writer_harness, tmp_path):
    run = subprocess.run([str(writer_harness), "looks", str(tmp_path)], capture_output=True, timeout=120)
    assert run.returncode == 0, run.stderr
    lines = run.stdout.decode("utf-8").splitlines()
    valid = [line.split("|")[1:] for line in lines if line.startswith("VALID|")]
    # everyone, a third look, a presentation for everyone and the unused 21 are refused (as the compiler refuses them)
    assert [v[3] for v in valid] == ["0", "0", "0", "0", "1", "1", "1"]
    assert [line[6:] for line in lines if line.startswith("WORDS|")] == [
        "Sex change (the person)", "Presentation: other sex (the person)", "Presentation: own look (the person)"]
    # the window shows the effect's own row, offers 17 rows, and each looks row keeps exactly its effect
    assert [line for line in lines if line.startswith("SHOWN|")] == ["SHOWN|14", "SHOWN|15", "SHOWN|16"]
    assert set(line for line in lines if line.startswith("ROWS|")) == {"ROWS|17"}
    rows = [line.split("|") for line in lines if line.startswith("ROW|")]
    assert [r[1:9] for r in rows] == [
        ["Sex change", "1", "22", "0", "0", "0", "0", "0"],
        ["Presentation: other sex", "1", "23", "1", "0", "0", "0", "0"],
        ["Presentation: own look", "1", "23", "0", "0", "0", "0", "0"]]
    # no gender DLL in the harness: each hint says so, and the text fits its box (it scrolls, never cut)
    for r in rows:
        assert r[9].endswith("Change Sex and Gender Presentation is not in this game now: until it is, this changes "
                             "nothing."), r
    # saved and read back exactly as the compiler writes them
    want, _ = ce.compile_events(ce.parse(LOOKS_EVENT.replace("Choice: Go\n", "Choice: Go\n    Outcome: 1\n"),
                                         "t.txt"))
    assert "at 0" in lines
    assert file_block(run.stdout.decode("utf-8"), 0).encode("utf-8") == want
    assert [line for line in lines if line.startswith("X|")] == ["X|22|0|0|0", "X|23|1|0|0", "X|23|0|0|0"]


def test_the_writer_checks_exactly_the_compilers_rules():
    for constant, value in (("CE_MAX_TITLE", ce.MAX_TITLE), ("CE_MAX_CHOICE", ce.MAX_CHOICE),
                            ("CE_MAX_TEXT", ce.MAX_TEXT), ("CE_MAX_WEIGHT", ce.MAX_WEIGHT),
                            ("CE_MAX_MONEY", ce.MAX_MONEY), ("CE_MAX_FOOD", ce.MAX_FOOD),
                            ("CE_MAX_MESS", ce.MAX_MESS)):
        assert f"{constant} = {value}" in WRITER_SOURCE, constant
    assert f"CE_MAX_CHOICES = {ce.MAX_CHOICES}" in DLL and f"CE_MAX_OUTCOMES = {ce.MAX_OUTCOMES}" in DLL
    assert f"CE_MAX_EFFECTS = {ce.MAX_EFFECTS}" in DLL
    assert ("CE_SYMPTOM_STOMACH = 2, CE_SYMPTOM_RASH = 5, CE_SYMPTOM_NOSE = 6" in WRITER_SOURCE
            and set(ce.SYMPTOMS.values()) == {2, 5, 6})
    assert ce.EFFECT_FILTERS == {"sick": ("F08",)} and "CE_FILTER_F08 = 1u << 7" in WRITER_SOURCE
    # every refusal names its range, in the patcher's own numbers
    for words in ("from 1 to 1,000", "1 to 60 characters", "1 to 20,000 characters", "from -1,000,000 to 1,000,000",
                  "from -100,000 to 100,000", "from 0 to 100,000", "from -100 to +100, and not 0", "from 1 to 15",
                  "at most 4 answers", "at most 8 outcomes", "at most 16 effects", "at most 60 characters"):
        assert words in WRITER_SOURCE, words
    # the file is written whole and moved over the old one; it lives in the game's save folder, never the patcher's
    assert "MoveFileExW(temp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)" in WRITER_SOURCE
    # (the save folder from the one native resolver, Custom Save Folder: never Documents looked up here)
    assert r'L"\\Virtual Families 2 Patcher Data", L"\\Custom Events"' in WRITER_SOURCE
    assert "vf_save_folder_w(path, MAX_PATH, make ? 1 : 0)" in WRITER_SOURCE
    assert '#include "../common/save_folder.h"' in WRITER_SOURCE and "CSIDL_PERSONAL" not in WRITER_SOURCE
    assert "FolderFile(" not in WRITER_SOURCE
    # every message box goes through one place (the harness answers it), and the dialogs never draw an event
    assert WRITER_SOURCE.count("MessageBoxW(") == 1 and "MessageBoxW(" not in DLL
    assert "gHost->popup" not in WRITER_SOURCE and "CeAsk(" not in WRITER_SOURCE


def test_a_division_never_meets_a_zero():
    roll = DLL.split("static int CeRollOutcome(const CeChoice &c) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (total <= 0 || total > 0x7FFFFFFFLL) return 0;" in roll and "return -1;" in roll
    amount = DLL.split("static int CeAmount(const CeEffect &x) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (span <= 1 || span > 0xFFFFFFFFLL) return x.a;" in amount
    assert "return n ? gCeSeed % n : 0;" in DLL
    pages = DLL.split("static bool PlayCustomPages(const CeEvent &ev, int person) {", 1)[1].split("\n}\n", 1)[0]
    assert pages.count(": kNothing;") == 2                      # a choice with no outcome just closes


# ===================================================================== Codex review (#563)
def test_the_dll_path_reaches_cpp_as_an_escaped_backslash():
    """The generator's Python source writes four backslashes, as the neighbouring DLL paths: the C++ literal gets two,
    the path one. With two in the Python source C++ read "\v" as a vertical tab and LoadLibraryW never found the DLL."""
    gen = gen_text()
    line = gen.split('"__VF2_CUSTOM_EVENTS_RELATIVE_PATH__",', 1)[1].split("\n", 2)[1]
    assert line.strip() == 'TIME_CONTROLS_PATCHER_FOLDER + "\\\\\\\\" + CUSTOM_EVENTS_DLL_NAME,'
    neighbour = gen.split('"__VF2_REVIVE_RELATIVE_PATH__",', 1)[1].split("\n", 2)[1]
    assert neighbour.strip() == 'TIME_CONTROLS_PATCHER_FOLDER + "\\\\\\\\" + REVIVE_DLL_NAME,'


def test_a_page_reached_only_through_a_filtered_outcome_never_keeps_the_event_out():
    text = ("Event: E\nText: x\nChoice: a\nOutcome: 1\nContent: F08\nNext: sick\nOutcome: 1\nResult: safe\n"
            "Page: sick\nText: y\nSick: allergies person\n")
    ev = one(text)
    assert ev.ok, ev.problems
    out = ce.apply_filters(ev, {"F08"}).event
    assert out is not None and [p.name for p in out.pages] == ["start"]
    assert [o.result for o in out.pages[0].choices[0].outcomes] == ["safe"]
    # a choice the player can still reach that loses every outcome still keeps the event out
    assert ce.apply_filters(one("Event: E\nText: x\nChoice: a\nSick: allergies person\n"), {"F08"}).event is None


def test_the_patcher_file_settings_are_available_selectable_and_enabled_with_custom_events():
    import export_offline_patch_bundle as exporter
    import offline_vf2_patcher as patcher
    assert exporter.PATCHER_FILE_SETTINGS == {"content_filters": ("custom_events",),
                                              "content_notes": ("custom_events",),
                                              "more_events": ("custom_events", "render_unicode_in_game_fonts"),
                                              "every_event_can_happen": ("custom_events", "more_events"),
                                              "learning_skills_never_fails": ("core_executable",)}
    rows = [{"id": i, "description": "", "default": False} for i in ("custom_events", "content_filters", "other")]
    marked = {r["id"]: r for r in exporter.mark_informational_settings(
        rows, [{"requires": ["core_executable", "custom_events"]}], set())}
    assert "informational" not in marked["content_filters"] and marked["other"].get("informational") is True
    manifest = {
        "settings": [{"id": i, "label": i, "description": "", "default": False, "category": "optional"}
                     for i in ("core_executable", "custom_events", "content_filters")],
        "asset_patches": [{"file_path": "a", "requires": ["core_executable", "custom_events"]}],
        "export_summary": {"patcher_file_settings": {"content_filters": ["custom_events"]}},
    }
    settings = patcher.manifest_settings(manifest)
    assert "content_filters" not in patcher.informational_settings(manifest, settings)
    assert patcher.setting_dependencies(manifest, settings)["content_filters"] == frozenset({"custom_events"})
    on = patcher.effective_settings_report(manifest, settings, {"core_executable", "custom_events", "content_filters"})
    assert "content_filters" in on["enabled"]
    off = patcher.effective_settings_report(manifest, settings, {"core_executable", "content_filters"})
    assert "content_filters" not in off["enabled"] and "custom_events" in off["inactive"]["content_filters"]


def test_the_release_wrapper_builds_and_passes_the_dll():
    """Codex (#563): work/export_release_bundle.py forwards --custom-events-dll (default: the built DLL), and
    release_parallel.ps1 builds it, so a release export of a build with the CustomEvents contract has the DLL."""
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--custom-events-dll", args.custom_events_dll)' in rel and "vf2customevents_b200.dll" in rel
    assert '"build_b200customevents.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
