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
    assert [n[3:].lower() for n in names] == list(ce.EFFECT_CODES)
    effect = gen_block().split("static void __cdecl VF2CustomEventsEffect(", 1)[1].split("\n}\n", 1)[0]
    cases = {int(c) for c in re.findall(r"case (\d+):", effect)}
    # Custom Events' codes, and More Events' own (15..19) and its event-done count (20): tests/test_b200_more_events.py
    assert cases == set(ce.EFFECT_CODES.values()) | set(range(15, 21))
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
    assert "if (paid > 0) Money.Adjust((float)paid, false);" in purchase.split(
        "if (!chosen || !check || !VF2PendingAdd(kVF2PendingCustom, chosen - 1, check, paid, false)) {", 1)[1]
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
