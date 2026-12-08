"""Details Screen Upgrades (vf2upgrades_b200.dll): the Upgrade Me! button opens the Virtual Villagers patcher's
Upgrades window (Grant Youth, Grant Running, Set Age to 18, Change Appearance, and the game's own store page).

* always: the names agree everywhere, the header is a fresh render of runtime/b200_upgrades_sites.py and every
  offset it uses is proved against the pinned bytes, the DLL holds no game address and writes one call, the
  exporter's row (on by default, Owner's Defaults ticks it, its need in bold) and records, the Outfit Pictures DLL
  starts it, the release scripts build and pass it, the translations template lists its texts;
* with an executable (VF2_B200_CORE_EXE or VF2_B200_MATRIX_GLOB): every pin is found exactly once and the money
  derivations agree (gen_b200_upgrades_sites.resolve, the DLL's own algorithm);
* with Visual Studio (VF2_VCVARS32): the real DLL is built (/W4 /WX) and its test build runs in its harness
  (upgrades_harness.cpp: villager records, the money and its spend, a scripted message box, the Family History's
  exports): the price is paid only on OK, Cancel changes nothing, the Grant Youth and Set Age to 18 rules (who may,
  the 5-year floor), Grant Running's like and dislike, and the log lines.
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native" / "b200upgrades"
BUILD = RUNTIME / "build"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))

import b200_upgrades_sites as S  # noqa: E402
import gen_b200_upgrades_sites as G  # noqa: E402
import offline_vf2_patcher as patcher  # noqa: E402

SOURCE = (NATIVE / "b200upgrades.cpp").read_text(encoding="utf-8")
OUTFITS = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32")
OK, NO_CHANGE, INSUFFICIENT, INVALID, NO_SLOT, DISLIKE_ONLY, CANCELLED, BAD_RECORD, DISLIKE_REMOVED = range(9)
YOUTH, RUNNING, AGE18 = 1000, 1002, 1003


def exporter():
    import export_offline_patch_bundle as ex
    return ex


def row() -> dict:
    return next(s for s in exporter().SETTINGS if s["id"] == S.SETTING)


def _c(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)


# ===================================================================== names, sites and the DLL's source
def test_the_names_agree():
    ex = exporter()
    assert ex.DETAILS_UPGRADES_DLL_NAME == S.DLL_NAME and ex.DETAILS_UPGRADES_INI_NAME == S.INI_NAME
    assert ex.DETAILS_UPGRADES_INI_TEXT == f"[{S.INI_SECTION}]\r\n{S.INI_KEY}=1\r\n"
    assert f'L"{S.INI_NAME}"' in SOURCE and f'L"{S.INI_SECTION}", L"{S.INI_KEY}"' in SOURCE
    assert f"{S.STARTUP}()" in SOURCE and f"{S.STATUS_EXPORT} =" in SOURCE


def test_the_header_is_a_fresh_render_and_every_offset_is_proved():
    G.check()
    header = (NATIVE / "b200upgrades_sites.h").read_bytes().replace(b"\r\n", b"\n").decode("ascii")
    assert header == G.render_header()
    hm = S.HANDLE_MOUSE.bytes
    assert hm[S.SOUND_CALL - 7:S.SOUND_CALL - 5] == bytes([0x6A, S.SOUND_ID])      # push 5Bh
    assert hm[S.CLICK_TAIL:] == bytes.fromhex("5F5E32C05B5DC20C00")               # the function's own tail


def test_the_dll_holds_no_game_address_and_writes_one_call():
    code = _c(SOURCE)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", code) if int(x, 16) >= 0x400000]
    assert not found, found
    for word in ("VirtualAlloc", "HeapAlloc", "WriteProcessMemory"):
        assert word not in code, word
    assert code.count("VirtualProtect(") == 2                  # the call's 5 bytes, then the old protection back
    assert "*(volatile unsigned *)(site + 1) =" in code        # its displacement, nothing else
    assert "if (!InExe(gPlay)) return false;" in code          # a call another DLL already took is left alone


def test_the_rules_are_vvs():
    assert (S.COST_YOUTH, S.COST_RUNNING, S.COST_AGE_18, S.COST_APPEARANCE) == (50_000, 40_000, 50_000, 5_000)
    assert S.YOUTH_UNITS == 35 * S.UNITS_PER_YEAR and S.YOUTH_FLOOR_UNITS == 5 * S.UNITS_PER_YEAR
    assert S.AGE_18_UNITS == 18 * S.UNITS_PER_YEAR
    for text in ("Grant Youth (-35 years, min age 5)", "Grant Running", "Set Age to 18", "Change Appearance",
                 "Do you want to buy %s for %s?\\r\\nPress OK to confirm, or Cancel.",
                 "Press ESC to exit this menu.", "Warning: This will change the family member's head genetics.",
                 "This family member is already full of youth. No money has been spent.", "Not enough money."):
        assert f'L"{text}"' in SOURCE, text


def test_there_is_no_debug_text():
    assert "(TEST)" not in SOURCE and "printf" not in _c(SOURCE.split("#ifdef B200UPGRADES_TEST")[0])
    assert not re.search(r"[A-Za-z]:\\\\(Users|Claude)", SOURCE)


# ===================================================================== the row, the exporter and the release
def test_the_row_is_on_by_default_and_names_its_need_in_bold():
    r = row()
    assert r["label"] == "Details Screen Upgrades"
    assert r["default"] is True and r["category"] == "optional"
    assert "**Needs Fix Vanilla Game Bugs**" in r["description"] and "Upgrade Me!" in r["description"]


def test_owners_defaults_tick_it():
    import offline_vf2_patcher_gui as gui
    assert S.SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS and S.SETTING not in gui.SELECT_ALL_OFF_SETTING_IDS
    setting = patcher.PatchSetting(id=S.SETTING, label="x", description="d", default=True, category="optional")
    assert S.SETTING in gui.owners_default_selection({S.SETTING: setting})


def test_the_exporters_record_needs_both_settings(tmp_path):
    ex = exporter()
    assert ex.details_upgrades_asset_patches(tmp_path, None, {}) == []
    with pytest.raises(ValueError, match="--details-upgrades-dll"):
        ex.details_upgrades_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    bad = tmp_path / "other.dll"
    bad.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        ex.details_upgrades_asset_patches(tmp_path, bad, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def details_upgrades_asset_patches("):source.index('DETAILS_NAMES_DLL_NAME = ')]
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs", "details_upgrades"]' in body
    assert '"remove_when_disabled": True' in body
    assert 'b"B200Upgrades_TestSetup" in data' in body                  # the test build is refused
    assert '"--details-upgrades-dll"' in source and source.count("details_upgrades_asset_patches(") == 2


def test_the_release_scripts_build_and_pass_it():
    ps1 = (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert '"build_b200upgrades.bat"' in ps1
    bundle = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--details-upgrades-dll", args.details_upgrades_dll)' in bundle
    assert 'ROOT / "runtime" / "build" / "vf2upgrades_b200.dll"' in bundle


def test_the_outfit_pictures_dll_starts_it():
    startup = OUTFITS[OUTFITS.index('extern "C" __declspec(dllexport) void __cdecl B200Outfits_Startup() {'):]
    startup = startup[:startup.index("\n}\n")]
    assert startup.count(f'StartFixCompanion(L"{S.DLL_NAME}", "{S.STARTUP}");') == 1


def test_the_translations_template_lists_its_texts():
    import gen_vf2_patch_strings as ps
    assert "b200upgrades" in ps.DLL_WHERE
    import json
    rows = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))["literals"]
    english = {r["english"] for r in rows}
    for text in ("Grant Youth (-35 years, min age 5)", "Not enough money.", "Upgrades for %s"):
        assert text in english, text
    assert {r["english"] for r in ps.marked_texts()} <= english


# ===================================================================== the sites on real executables
def executables() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name) if pattern else []
    one = os.environ.get("VF2_B200_CORE_EXE")
    if one and Path(one).is_file() and one not in exes:
        exes.append(one)
    return exes


@pytest.mark.skipif(not executables(), reason="no B200 executable (VF2_B200_CORE_EXE / VF2_B200_MATRIX_GLOB)")
@pytest.mark.parametrize("exe", executables())
def test_every_pin_is_found_once_in_the_executable(exe):
    sites = G.resolve(Path(exe))
    assert sites["sound_call"] == sites["handle_mouse"] + S.SOUND_CALL


# ===================================================================== the real DLL in its harness
@pytest.fixture(scope="module")
def harness():
    if not VCVARS:
        pytest.skip("VF2_VCVARS32 is not set")
    done = subprocess.run(["cmd", "/c", str(RUNTIME / "native" / "build_b200upgrades.bat"), "test"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    exe = BUILD / "vf2upgrades_harness.exe"
    shipped = (BUILD / S.DLL_NAME).read_bytes()
    assert b"B200Upgrades_Startup" in shipped and b"B200Upgrades_TestSetup" not in shipped

    def run(answers: str, *commands: str) -> list[str]:
        out = subprocess.run([str(exe), answers or "-", *commands], capture_output=True, text=True,
                             encoding="utf-8")
        assert out.returncode == 0, out.stdout + out.stderr
        return out.stdout.splitlines()
    return run


def results(lines):
    return [int(x.split()[1]) for x in lines if x.startswith("RESULT")]


def dump(lines):
    d = [x for x in lines if x.startswith("DUMP")][-1].split()
    return {"age": int(d[4]), "likes": [int(x) for x in d[6:9]], "dislikes": [int(x) for x in d[10:13]],
            "head": int(d[14]), "body": int(d[16]), "money": int(d[20]), "spends": int(d[22])}


def test_cancel_at_the_question_changes_and_pays_nothing(harness):
    for row in (YOUTH, RUNNING, AGE18):
        out = harness("n", "money", "100000", "buy", "0", str(row), "dump", "0")
        assert results(out) == [CANCELLED]
        d = dump(out)
        assert d["spends"] == 0 and d["money"] == 100000 and d["age"] == 700 and d["likes"] == [-1, -1, -1]
        assert not any(x.startswith("LOG") for x in out)


def test_the_price_is_paid_only_on_ok_and_only_when_something_changes(harness):
    out = harness("y", "money", "100000", "set", "0", "age", "360", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert any("No changes were needed. No money has been spent." in x for x in out)
    out = harness("y", "money", "49999", "set", "0", "age", "200", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [INSUFFICIENT] and dump(out)["age"] == 200 and dump(out)["spends"] == 0
    out = harness("y", "money", "50000", "set", "0", "age", "200", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [OK]
    d = dump(out)
    assert d["age"] == 360 and d["money"] == 0 and d["spends"] == 1
    assert "SPEND -50000 flag 0" in out


def test_set_age_to_18_and_its_log_line(harness):
    out = harness("y", "money", "60000", "set", "0", "age", "1300", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 360
    assert "LOG Values slot 0 how Set Age to 18 (Upgrades) old 65 100 80 70 60 new 18 100 80 70 60" in out
    assert "BOX [Upgrades] Set Age to 18 completed." in out


def test_grant_youth_rules(harness):
    run = harness
    assert [l for l in run("", "newage", str(YOUTH), "2000") if l.startswith("AGE")] == ["AGE 1300"]   # 100 -> 65
    assert [l for l in run("", "newage", str(YOUTH), "720") if l.startswith("AGE")] == ["AGE 100"]     # floor 5
    assert [l for l in run("", "newage", str(YOUTH), "101") if l.startswith("AGE")] == ["AGE 100"]
    assert [l for l in run("", "newage", str(YOUTH), "100") if l.startswith("AGE")] == ["AGE -1"]      # full of youth
    assert [l for l in run("", "newage", str(AGE18), "360") if l.startswith("AGE")] == ["AGE -1"]
    # an elder stays grown-up: no second question
    out = run("y", "money", "50000", "set", "0", "age", "1500", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 800 and dump(out)["money"] == 0
    assert "LOG Values slot 0 how Grant Youth (Upgrades) old 75 100 80 70 60 new 40 100 80 70 60" in out
    # already 5: nothing asked twice, nothing paid
    out = run("y", "money", "50000", "set", "0", "age", "100", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert any("already full of youth" in x for x in out)
    # a grown-up made a child asks at their own risk first: Cancel changes nothing, OK pays and moves the stage
    out = run("yn", "money", "50000", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [CANCELLED] and dump(out)["age"] == 700 and dump(out)["spends"] == 0
    assert any("Continue at your own risk!" in x for x in out)
    out = run("yy", "money", "50000", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 100
    # a child made younger: no risk question
    out = run("y", "money", "50000", "set", "0", "age", "300", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 100
    assert not any("own risk" in x for x in out)


def test_only_a_living_member_is_upgraded(harness):
    out = harness("y", "money", "100000", "set", "0", "health", "0", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [INVALID] and dump(out)["spends"] == 0
    out = harness("y", "money", "100000", "buy", "5", str(AGE18))
    assert results(out) == [INVALID]


def test_grant_running_sets_the_running_like(harness):
    out = harness("y", "money", "40000", "set", "0", "like0", "5", "set", "0", "dislike2", "29",
                  "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [OK]
    d = dump(out)
    assert d["likes"] == [5, S.RUNNING_LIKE, -1] and d["dislikes"] == [-1, -1, -1] and d["money"] == 0
    assert any(x.startswith("LOG Cheat slot 0 what Grant Running (Upgrades) detail Likes Running: no -> yes|"
                            "Paid: $40,000|Running dislike removed") for x in out)
    out = harness("y", "money", "40000", "set", "0", "like2", "29", "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    out = harness("y", "money", "40000", "set", "0", "like0", "1", "set", "0", "like1", "2", "set", "0", "like2", "3",
                  "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [NO_SLOT] and dump(out)["spends"] == 0
    out = harness("y", "money", "40000", "set", "0", "like0", "1", "set", "0", "like1", "2", "set", "0", "like2", "3",
                  "set", "0", "dislike0", "29", "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [DISLIKE_ONLY] and dump(out)["spends"] == 0 and dump(out)["dislikes"][0] == -1
    out = harness("y", "money", "39999", "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [INSUFFICIENT] and dump(out)["likes"] == [-1, -1, -1]
    out = harness("y", "money", "40000", "set", "0", "like1", "999", "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [BAD_RECORD] and dump(out)["spends"] == 0          # a record that is not right: untouched


def test_change_appearance_pays_only_on_ok_and_cancel_reverts(harness):
    out = harness("", "money", "5000", "chooser", "0", "hhbbc", "dump", "0")
    assert results(out) == [CANCELLED]
    d = dump(out)
    assert (d["head"], d["body"], d["spends"], d["money"]) == (3, 4, 0, 5000)
    out = harness("", "money", "5000", "chooser", "0", "hbuo", "dump", "0")          # Undo, then OK: unchanged
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    out = harness("", "money", "5000", "chooser", "0", "bo", "dump", "0")             # a body only: no warning
    assert results(out) == [OK]
    d = dump(out)
    assert (d["head"], d["body"], d["money"]) == (3, 5, 0)
    assert "LOG Appearance slot 0 head 3->3 body 4->5 sex 0->0 how Change Appearance ($5,000)" in out
    out = harness("n", "money", "5000", "chooser", "0", "ho", "dump", "0")            # the genetics warning: Cancel
    assert results(out) == [CANCELLED] and dump(out)["head"] == 3 and dump(out)["spends"] == 0
    assert any("head genetics" in x for x in out)
    out = harness("y", "money", "4999", "chooser", "0", "Ho", "dump", "0")
    assert results(out) == [INSUFFICIENT] and dump(out)["head"] == 3
    out = harness("y", "money", "5000", "chooser", "0", "Ho", "dump", "0")
    assert results(out) == [OK] and dump(out)["head"] == 2 and dump(out)["money"] == 0
