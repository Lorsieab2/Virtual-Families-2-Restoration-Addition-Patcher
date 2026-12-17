"""Random Events Scale With Money (vf2moneyevents_b200.dll, runtime/b200_money_events_sites.py; the owner's Q55).

* always: the sites' own checks and the header as a fresh render; every pin marked PROVEN with its B200 address (and
  the exporter accepting the DLL, then checking the file itself); the pins that overlap Family History's proven pins agree with its bytes; the
  events listed print the amount they scale; the setting row (off in Default Patches and Owner's Defaults, ticked by
  Select All, needing the Family History log) and its records; the Family History DLL starting it only after its own
  pins were proved; More Events scaled through the DLL and Custom Events not; no game address in the new DLL; the
  guides, Game Mechanics, README and Transparency Log;
* with the B200 and B209 core executables (VF2_B200_CORE_EXE, VF2_B209_CORE_EXE): every pin found exactly once, every
  derivation agreeing, and each run at its proven address (the same in both); skipped where they are not set;
* with VF2_VCVARS32: the DLL builds with /W4 /WX and exports its entry points.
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
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200moneyevents"
VCVARS = os.environ.get("VF2_VCVARS32")
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(ROOT / "src"))
import b200_history_sites as H  # noqa: E402
import b200_money_events_sites as S  # noqa: E402
import gen_b200_money_events_sites as G  # noqa: E402

ROW = "events_scale_with_money"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def english(string_id: int) -> str:
    for line in text(ROOT / "translations" / "fr.tsv").splitlines():
        if line.startswith(f"strings/{string_id}~"):
            return line.split("\t")[1]
    raise AssertionError(f"strings/{string_id} not in fr.tsv")


# ===================================================================== always
def test_the_sites_check_and_the_header_is_a_fresh_render():
    G.check()
    assert G.render_header() == text(SRC / "b200moneyevents_sites.h")


PROVEN_B200 = {"ied_open_compose": 0x46CA47, "ied_click_compose": 0x470A88, "ie_event_list": 0x46F371,
               "ev_bill_money": 0x46E440, "ev_scout_pay": 0x471F40, "ev_window_pay": 0x4713E0}


def test_every_pin_is_marked_proven():
    import export_offline_patch_bundle as X
    assert S.PROVEN is True and X.MONEY_EVENTS_PINS_PROVEN is S.PROVEN
    assert {p.name: p.va for p in S.PINS} == PROVEN_B200
    assert "\nPROVEN. " in S.__doc__
    assert "#define ME_PROVEN 1" in text(SRC / "b200moneyevents_sites.h")
    assert "// PROVEN (ME_PROVEN 1)" in text(SRC / "b200moneyevents.cpp")
    assert "rem PROVEN:" in text(RUNTIME / "native" / "build_b200moneyevents.bat")
    assert "\nPROVEN: " in (G.__doc__ or "")
    for name in ("b200moneyevents.cpp", "b200moneyevents_sites.h"):
        assert "NOT PROVEN" not in text(SRC / name), name


def _same_where_both_fixed(ours: S.Pin, theirs: bytes, at: int) -> None:
    mask = ours.mask()
    for i, b in enumerate(ours.bytes):
        if at + i < len(theirs) and not mask[i]:
            assert theirs[at + i] == b, (ours.name, hex(i))


def test_the_pins_agree_with_family_historys_proven_bytes():
    pins = {p.name: p for p in H.PINS}

    def hist(name):
        return pins[name].bytes

    handle, scan, scout = hist("ied_handle_message"), hist("ie_scan"), hist("ev_talent_scout")
    _same_where_both_fixed(S.IED_CLICK_COMPOSE, handle, 0x78)
    assert S.IED_CLICK_COMPOSE.va == pins["ied_handle_message"].va + 0x78
    _same_where_both_fixed(S.IE_EVENT_LIST, scan, 0)
    assert S.IE_EVENT_LIST.va == pins["ie_scan"].va
    _same_where_both_fixed(S.EV_SCOUT_PAY, scout, 0)
    assert len(S.EV_SCOUT_PAY.bytes) == len(scout) and S.EV_SCOUT_PAY.va == pins["ev_talent_scout"].va
    assert S.IED_OPEN_COMPOSE.va == pins["ie_dialog_ctor"].va + 0x477
    # Family History reads HandleMessage's compose call (its pin holds the call's bytes): this DLL retargets it only
    # after Family History resolved (test_the_history_dll_starts_it_after_its_own_pins).
    assert handle[0x78 + S.IED_CLICK_COMPOSE.hook] == 0xE8


def test_the_events_scaled_print_the_amount():
    results = {2409: 2413, 2502: 2505, 2422: 2426}   # the CLICK events' result words (GetResultDescription)
    for sid, name, when in S.EVENTS:
        if when & S.OPEN:
            assert "{award}" in english(sid), name
        if when & (S.CLICK | S.CLICK_B):
            assert "{award}" in english(results.get(sid, sid)), name
    assert len(S.EVENTS) == 29
    assert not re.search(r"\d", english(S.BROKEN_WINDOW_DESCRIPTION)), "The Broken Window names no amount"
    # prices the words name before the choice: never listed
    for named in (2409, 2365, 2434, 2471, 2477):          # lottery ticket text, contests, career training, trainer
        assert re.search(r"\d+ coins", english(named))
    assert {e[0] for e in S.EVENTS}.isdisjoint({2365, 2434, 2471, 2477})


def test_the_setting_row():
    import export_offline_patch_bundle as X
    ids = [s["id"] for s in X.SETTINGS]
    row = next(s for s in X.SETTINGS if s["id"] == ROW)
    assert row["label"] == "Random Events Scale With Money"
    assert row["default"] is False and row["category"] == "optional"
    # after the More Events rows: Every Random Event Can Happen, then Family Event Packs (More Events' own packs)
    assert ids.index(ROW) == ids.index("family_event_packs") + 1 == ids.index("every_event_can_happen") + 2
    assert ROW in X.SOURCE_BACKED_OPTIONAL_SETTINGS and ROW not in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert ROW not in X.RUNTIME_FLAG_SECTION_BY_SETTING, "no executable byte of its own"
    d = row["description"]
    for words in ("plus a tenth of the family's money", "never less than the game's own amount",
                  "with $5,000 a gain of $50 becomes $550, and a loss of $50 becomes a loss of $550",
                  "the $20 lottery ticket", "the $10 contest entries and the contests' named prizes",
                  "the cleaning and landscaping services", "the career training, the trainer",
                  "the sellers and the fundraiser at the door",
                  "Professional Network, Professional Association Award or Professional Career Training",
                  "The Family Trip's price stays what its button says", "Custom Events keep their own amounts",
                  "**Needs the Family History log (its DLL loads this patch's DLL).**",
                  "Off by default and in Owner's Defaults",
                  "Select All Patches ticks it", "Not yet tested in a running game"):
        assert words in d, words
    assert X.MONEY_EVENTS_INI_TEXT == "[Patches]\r\nEventsScaleWithMoney=1\r\n"
    assert X.MONEY_EVENTS_DLL_NAME == S.DLL_NAME and X.MONEY_EVENTS_INI_NAME == S.INI_NAME


def test_owners_defaults_leave_it_off_and_select_all_ticks_it():
    for rel in ("src/offline_vf2_patcher_gui.py", "work/offline_vf2_patcher_gui.py"):
        body = text(ROOT / rel)
        start = body.index("OWNERS_DEFAULT_OFF_SETTING_IDS = frozenset({")
        assert f'"{ROW}"' in body[start:body.index("})", start)], rel
    sys.path.insert(0, str(ROOT / "src"))
    import offline_vf2_patcher_gui as gui
    assert ROW in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert ROW not in getattr(gui, "SELECT_ALL_OFF_SETTING_IDS", frozenset())


def test_the_records_need_the_family_history_log_and_proven_pins(tmp_path):
    import export_offline_patch_bundle as X
    assert X.money_events_asset_patches(tmp_path, None, {}) == []
    assert X.money_events_asset_patches(tmp_path, None, {"FamilyHistory": {}}) == []
    dll = tmp_path / S.DLL_NAME
    dll.write_bytes(b"MZ")
    assert X.money_events_asset_patches(tmp_path, dll, {}) == [], "no Family History loader: no records"
    # The pins are proven, so the exporter goes on to check the DLL itself: a file that is not a PE32 is refused.
    with pytest.raises(ValueError, match="is not a valid PE32 executable"):
        X.money_events_asset_patches(tmp_path / "bundle", dll, {"FamilyHistory": {}})
    with pytest.raises(ValueError, match="must be an existing vf2moneyevents_b200.dll"):
        X.money_events_asset_patches(tmp_path / "bundle", tmp_path / "missing" / S.DLL_NAME, {"FamilyHistory": {}})
    body = text(ROOT / "work" / "export_offline_patch_bundle.py")
    assert X.MONEY_EVENTS_REQUIRES == ["core_executable", "family_history", "events_scale_with_money"]
    assert '"requires": list(MONEY_EVENTS_REQUIRES),' in body
    rel = text(ROOT / "work" / "export_release_bundle.py")
    assert 'parser.add_argument("--money-events-dll", default=None,' in rel


def test_the_history_dll_starts_it_after_its_own_pins():
    cpp = text(RUNTIME / "native" / "b200history" / "b200history.cpp")
    assert 'Beside(L"vf2moneyevents.ini", path);' in cpp
    assert 'GetPrivateProfileIntW(L"Patches", L"EventsScaleWithMoney", 0, path) != 1) return;' in cpp
    assert 'Beside(L"vf2moneyevents_b200.dll", path);' in cpp
    assert 'GetProcAddress(money, "B200MoneyEvents_Startup")' in cpp
    built = cpp.index("int built = BuildPlan(on, plan);")
    calls = [m.start() for m in re.finditer(r"\n\s+StartMoneyEvents\(\);", cpp)]
    assert len(calls) == 2 and all(c > built for c in calls)
    assert cpp.index("if (Apply(plan)) {") < calls[1]


def test_more_events_are_scaled_through_the_dll_and_custom_events_are_not():
    cpp = text(RUNTIME / "native" / "b200customevents" / "b200customevents.cpp")
    assert 'GetModuleHandleW(L"vf2moneyevents_b200.dll")' in cpp
    assert '(MoneyScaleFn)GetProcAddress(money, "B200MoneyEvents_Scale")' in cpp
    assert "if (!gMePlaying || gMeTripPrice) return amount;" in cpp
    assert "if (x.code == CE_MONEY) x.a = x.b = MeMoneyScaled(x.a);" in cpp
    assert ("    gMePlaying = true;\n    int choice = MeIsMixer(index) ? MxPlay(index - ME_COUNT, person) : "
            "MePlay(index, person);\n    gMePlaying = false;") in cpp
    assert "gMeTripPrice = true;              // the trip's price stays what its button says\n" in cpp


def test_the_rule_and_the_handlers():
    cpp = text(SRC / "b200moneyevents.cpp")
    assert "long long tenth = Money() / 10;" in cpp
    assert "long long out = amount > 0 ? (long long)amount + tenth : (long long)amount - tenth;" in cpp
    assert "if (out > 0x7FFFFFFFLL) out = 0x7FFFFFFFLL;" in cpp and "if (amount == 0) return 0;" in cpp
    assert "if (!(money > 0.0)) return 0;" in cpp
    assert "if (!own) return 0;                          // a Custom Event's or More Event's popup" in cpp
    assert "if ((rule & ME_CLAMP) && scaled > 0 && (long long)scaled > Money()) scaled = (int)Money();" in cpp
    assert "if (choice == 0) ScaleAward(dialog, ME_CLICK);" in cpp
    assert "else if (choice == 1) ScaleAward(dialog, ME_CLICK_B);" in cpp


def test_the_new_dll_holds_no_game_address():
    for name in ("b200moneyevents.cpp", "b200moneyevents_sites.h"):
        body = text(SRC / name)
        assert not re.search(r"0x4[0-9A-Fa-f]{5}\b|0x5[0-9A-Fa-f]{5}\b|0x6[0-9A-Fa-f]{5}\b", body), name


def test_guides_mechanics_and_docs_describe_it():
    for rel in ("src/vf2_how_to_use.json", "work/vf2_how_to_use.json"):
        guide = json.loads(text(ROOT / rel))["controls"][ROW]
        words = " ".join(guide["guide"])
        assert guide["setting"] is True and guide["title"] == "Random Events Scale With Money"
        for w in ("the $20 lottery ticket", "career pay", "Custom Events keep their own amounts",
                  "Off by default and in Owner's Defaults", "Select All Patches ticks it"):
            assert w in words, (rel, w)
    assert text(ROOT / "src/vf2_how_to_use.json") == text(ROOT / "work/vf2_how_to_use.json")
    assert text(ROOT / "src/vf2_game_mechanics.py") == text(ROOT / "work/vf2_game_mechanics.py")
    import vf2_game_mechanics as M
    facts = [f.text for f in M.facts()]
    mech = text(ROOT / "src/vf2_game_mechanics.py")
    for w in ("Random Events Scale With Money (off by default and in Owner's Defaults", "the $20 lottery",
              "the career pay that Professional Network, Professional Association Award and Professional ",
              "Custom Events never"):
        assert w in mech, w
    assert any("Random Events Scale With Money" in f for f in facts)
    assert "Random Events Scale With Money" in text(ROOT / "README.md")
    assert "vf2moneyevents_b200.dll" in text(ROOT / "Transparency Log.txt")
    assert '"build_b200moneyevents.bat"' in text(ROOT / "work" / "release_parallel.ps1")


# ===================================================================== with the core executable
@pytest.mark.parametrize("env", ["VF2_B200_CORE_EXE", "VF2_B209_CORE_EXE"])
def test_the_pins_are_proved_on_the_core_executable(env):
    exe = os.environ.get(env)
    if not exe or not Path(exe).is_file():
        pytest.skip(f"{env} is not set to a core executable")
    sites = G.resolve(Path(exe))
    assert 1 <= sites["event_count"] <= S.EVENT_LIST_MAX
    if "B200" in Path(exe).name or "B209" in Path(exe).name:   # B200 and B209 link every pin at the same address
        assert G.expected_mismatches(sites) == []
        assert {name: sites[name] for name in PROVEN_B200} == PROVEN_B200


# ===================================================================== built
def test_the_shipped_dll_builds_and_exports_its_entry_points(tmp_path):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    env = dict(os.environ, VF2_MONEY_EVENTS_BUILD_DIR=str(tmp_path))
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200moneyevents.bat")],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    data = (tmp_path / S.DLL_NAME).read_bytes()
    for export in (S.STARTUP_EXPORT, S.SCALE_EXPORT, S.STATUS_EXPORT):
        assert export.encode() in data, export
