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
import struct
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

import b200_headlook_sites as HS  # noqa: E402
import b200_looks_sites as LS  # noqa: E402
import b200_upgrades_sites as S  # noqa: E402
import gen_b200_headlook_sites as HG  # noqa: E402
import gen_b200_upgrades_sites as G  # noqa: E402
import offline_vf2_patcher as patcher  # noqa: E402

SOURCE = (NATIVE / "b200upgrades.cpp").read_text(encoding="utf-8")
HEAD_SOURCE = (RUNTIME / "native" / "b200headlook" / "b200headlook.cpp").read_text(encoding="utf-8")
SKIN_SOURCE = (RUNTIME / "native" / "b200skin" / "b200skin.cpp").read_text(encoding="utf-8")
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


def test_the_dll_holds_no_game_address_and_writes_two_calls():
    code = _c(SOURCE)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", code) if int(x, 16) >= 0x400000]
    assert not found, found
    for word in ("VirtualAlloc", "HeapAlloc", "WriteProcessMemory"):
        assert word not in code, word
    assert code.count("VirtualProtect(") == 6                  # one writer: a call's bytes, then the old protection back,
    #                                                            the same for the Doublers' calls, and their two
    #                                                            theGameState vtable slots
    assert "*(volatile unsigned *)(site + 1) =" in code
    calls = re.findall(r"WriteCall\((.*?), \(const void \*\)&(\w+), (.*?)\);", code)
    assert [c[1:] for c in calls] == [("UpgradeMeStub", "5"),  # the Upgrade Me! call, and the store's Set Age to 18 write
                                      ("SetAge18Stub", "sizeof(kUpBytes_set_age_18) - UP_SET_AGE_WRITE")]
    assert "if (!InExe(gPlay)) return false;" in code          # a call another DLL already took is left alone


def test_the_rules_are_vvs():
    assert (S.COST_YOUTH, S.COST_RUNNING, S.COST_AGE_18, S.COST_APPEARANCE) == (50_000, 40_000, 50_000, 5_000)
    assert S.YOUTH_UNITS == 35 * S.UNITS_PER_YEAR and S.YOUTH_FLOOR_UNITS == 5 * S.UNITS_PER_YEAR
    assert S.AGE_18_UNITS == 18 * S.UNITS_PER_YEAR
    assert S.GROWN_UP_UNITS == 18 * S.UNITS_PER_YEAR          # a grown-up's Grant Youth floor (Virtual Families 1's)
    for text in ("Grant Youth (-35 years, min age 5; grown-ups min 18)", "Grant Running", "Set Age to 18",
                 "Change Appearance",
                 "Do you want to buy %s for %s?\\nPress OK to confirm, or Cancel.",
                 "Press ESC to exit this menu.", "Warning: This will change the family member's head genetics.",
                 "This family member is already full of youth. No money has been deducted.", "Not enough money."):
        assert f'L"{text}"' in SOURCE, text
    # no "at your own risk" question: a grown-up is never made younger than 18 (the owner, 2026-12-13)
    assert "AtOwnRisk" not in SOURCE and "own risk" not in SOURCE
    assert "const int lowest = grown ? UP_GROWN_UP_UNITS : UP_YOUTH_FLOOR_UNITS;" in SOURCE
    assert "const int want = NewAge(row, age, PersonGrown(v));" in SOURCE


def test_there_is_no_debug_text():
    assert "(TEST)" not in SOURCE and "printf" not in _c(SOURCE.split("#ifdef B200UPGRADES_TEST")[0])
    assert not re.search(r"[A-Za-z]:\\\\(Users|Claude)", SOURCE)
    assert "(TEST)" not in HEAD_SOURCE and "printf" not in _c(HEAD_SOURCE)


# ===================================================================== the prices
def test_the_prices_follow_the_store_and_free_cheats():
    G.check()                                            # CalcPrice's two returns jump to the multiplier stub
    cp = S.CALC_PRICE.bytes
    assert cp[S.PRICE_STUB:S.PRICE_STUB + 2] == b"\x50\xE8" and cp.endswith(bytes.fromhex("C20800"))
    code = _c(SOURCE)
    assert "static int RowPrice(int row) { return Priced(RowCost(row)); }" in code
    assert "if (gFreeCheats) return 0;" in code and "gPriceMultiplier(base)" in code
    assert "gFreeCheats = FreeAndGuaranteedCheats();" in code
    # every price shown, asked, checked and paid is RowPrice's; the base prices only feed it
    assert code.count("RowCost(") == 2                   # its definition and RowPrice
    assert "UP_COST_RUNNING)" not in code.replace("case ROW_RUNNING: return UP_COST_RUNNING;", "")
    assert "UP_COST_APPEARANCE)" not in code


# ===================================================================== Head Look
def test_the_head_look_header_is_a_fresh_render():
    HG.check()
    header = (RUNTIME / "native" / "b200headlook" / "b200headlook_sites.h").read_bytes()
    assert header.replace(b"\r\n", b"\n").decode("ascii") == HG.render_header()


def test_the_head_look_and_change_sex_share_drawvillager_without_overlap():
    """Change Sex splices dv_sex +0Fh (7 bytes); Head Look the old-head test at dv_sex +2Bh (11 bytes). The shared pin
    leaves Head Look's test wild, Head Look's own pin starts after Change Sex's setne, and each DLL matches the other's
    splice as a wildcard: either may start first, neither writes the other's bytes."""
    dv = next(p for p in LS.PINS if p.name == "dv_sex")
    assert LS.DV_OLD_HEAD_TEST in dv.wild and dv.splice == (0x0F, 7)
    off, n = LS.DV_OLD_HEAD_TEST
    assert dv.bytes[off:off + n] == HS.DV_AGE.compare
    start = off - HS.DV_AGE.splice[0]                    # Head Look's pin inside dv_sex
    assert start == 0x1C and start >= dv.splice[0] + dv.splice[1]
    assert dv.bytes[start:] == HS.DV_AGE.bytes[:len(dv.bytes) - start]
    for name in ("detail_sex", "event_sex"):              # the other two sex compares are outside Head Look's pins
        pin = next(p for p in LS.PINS if p.name == name)
        assert pin.splice and HS.DETAIL_AGE.compare not in pin.bytes and HS.EVENT_AGE.compare not in pin.bytes
    header = (RUNTIME / "native" / "b200looks" / "b200looks_sites.h").read_text(encoding="ascii")
    mask = header[header.index("kLooksMask_dv_sex[57] = {"):]
    mask = [int(x, 16) for x in re.findall(r"0x([0-9A-F]{2})", mask[:mask.index("};")])]
    assert mask[off:off + n] == [1] * n and mask[dv.splice[0]:dv.splice[0] + dv.splice[1]] == [0] * dv.splice[1]
    code = _c(HEAD_SOURCE)
    assert "p.splice_offset, p.splice_len, &gPin[k]" in code      # the shared pins, their splice as a wildcard
    assert "if (now[i] != p.bytes[p.splice_offset + i]) return false;" in code   # its own sites: stock, or nothing


def test_the_head_look_stubs_use_the_registers_the_pins_hold():
    code = HEAD_SOURCE
    assert "lea eax, [esi + ebx + HL_DV_VILLAGER_DISP]" in code
    assert HS.DV_VILLAGER_DISP == LS.DV_VILLAGER_DISP == LS.VILLAGER_ARRAY_OFFSET
    stub = code[code.index("void StubDetail()"):code.index("void StubEvent()")]
    assert "push esi" in stub
    stub = code[code.index("void StubEvent()"):code.index("// ================================================================ finding")]
    assert "push ebx" in stub
    assert code.count("cmp gDrawn, HL_OLD_HEAD_UNITS") == 3 and code.count("movdqu [esp + 112], xmm7") == 1
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", _c(code)) if int(x, 16) >= 0x400000]
    assert not found, found


def test_the_upgrades_dll_starts_head_look_and_the_release_ships_it():
    code = _c(SOURCE)
    assert "StartHeadLook();" in code and '"B200HeadLook_Startup"' in SOURCE
    assert f'L"{HS.DLL_NAME}"' in SOURCE
    bat = (RUNTIME / "native" / "build_b200upgrades.bat").read_text(encoding="utf-8")
    assert "b200headlook\\b200headlook.cpp" in bat and "vf2headlook_b200.dll" in bat
    ex = exporter()
    assert ex.HEAD_LOOK_DLL_NAME == HS.DLL_NAME
    src = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = src[src.index("def details_upgrades_asset_patches("):src.index('DETAILS_NAMES_DLL_NAME = ')]
    assert "staged_head" in body and 'b"B200HeadLook_Startup"' in body


def test_the_preview_tones_through_skin_tones_and_never_changes_a_mask():
    """The chooser's pictures are recoloured by Skin Tones' own MakeRow (B200Skin_TonePicture), in place in the
    chooser's copy of the pixels; the masks are read, never written."""
    body = SKIN_SOURCE[SKIN_SOURCE.index("B200Skin_TonePicture("):]
    body = body[:body.index("\n}\n")]
    # the mask a thread published once (Published, the pre-warm's sheets) is handed to MakeRow
    assert "MakeRow(*Published(i)," in body and "PictureReady(i)" in body
    assert ".skin" not in body and "Pictures[i] =" not in body           # the mask is only handed to MakeRow
    assert '"B200Skin_TonePicture"' in SOURCE and "kYoungHeads" in SOURCE and "kBodies" in SOURCE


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
    for text in ("Grant Youth (-35 years, min age 5; grown-ups min 18)", "Not enough money.", "Villager Upgrades"):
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


def matrix_executables() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    return sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name) if pattern else []


@pytest.mark.skipif(not executables(), reason="no B200 executable (VF2_B200_CORE_EXE / VF2_B200_MATRIX_GLOB)")
@pytest.mark.parametrize("exe", executables())
def test_every_stock_pin_is_found_once_in_the_executable(exe):
    sites = G.resolve(Path(exe))                         # raises unless every stock pin is found once
    assert sites["sound_call"] == sites["handle_mouse"] + S.SOUND_CALL


@pytest.mark.skipif(not matrix_executables(), reason="the patcher's own row: proved on the published executables")
@pytest.mark.parametrize("exe", matrix_executables())
def test_the_stores_own_set_age_to_18_is_found_once_in_the_executable(exe):
    assert len(G.set_age_sites(Path(exe))) == 1
    assert "    FixSetAgeRow();" in SOURCE.split("B200Upgrades_Startup()")[1]


@pytest.mark.skipif(not matrix_executables(),
                    reason="calc_price is the patcher's generated price code: it is proved on the patched matrix "
                           "executables only (VF2_B200_MATRIX_GLOB); the stock B200 core has none")
@pytest.mark.parametrize("exe", matrix_executables())
def test_the_generated_price_code_is_found_once_in_every_matrix_executable(exe):
    assert S.GENERATED_PINS == (S.CALC_PRICE.name,)
    sites = G.resolve(Path(exe))
    assert sites["price_multiplier"]                     # CalcPrice's two returns reach VF2ApplyPriceMultiplier


def test_without_the_generated_price_code_the_rows_charge_the_base_prices():
    """The DLL installs without calc_price (a stock-like executable) and charges VV's base prices; Free and Guaranteed
    Cheats is read from the executable's own section either way."""
    assert G.render_header().count(", 1 },") == len(S.OPTIONAL_PINS) == 1 + len(S.DOUBLER_PINS) and '{ "calc_price", 156u, ' in G.render_header()
    code = _c(SOURCE)
    assert "if (!kUpPins[k].generated) return false;" in code
    assert "gPriceMultiplier = PriceMultiplier(gUpPin[UP_PIN_CALC_PRICE]);" in code
    assert "if (!price) return 0;" in code
    assert "const int p = gPriceMultiplier ? gPriceMultiplier(base) : base;" in code


@pytest.mark.skipif(not executables(), reason="no B200 executable (VF2_B200_CORE_EXE / VF2_B200_MATRIX_GLOB)")
@pytest.mark.parametrize("exe", executables())
def test_every_head_look_pin_is_found_once_in_the_executable(exe):
    sites = HG.resolve(Path(exe))                        # also: DrawVillager's sex compare 0Dh before its pin
    assert set(sites) == {"dv_age", "detail_age", "event_age"}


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
            "head": int(d[14]), "body": int(d[16]), "sex": int(d[18]), "money": int(d[20]), "spends": int(d[22]),
            "lived": int(d[24]), "pregnant": int(d[26])}


def test_each_row_shows_vvs_picture_and_a_hidden_checkmark(harness):
    """The owner (2026-12-13): VV's icon and checkmark beside each upgrade. The window as it opens (b200upgrades.rc
    linked in): Grant Youth, Set Age to 18 and Change Appearance show VV's 106, Grant Running 108; the first three
    rows carry VV's checkmark badge (109), hidden, as VV hides it on every Villager Upgrades row; Change Appearance has
    none (VV2's dialog 212). The whole family's rows: VV2's Tech screen pictures, 108 and 106, each with its hidden
    badge; Change Appearance for All 106, with no badge (as VV2's Tech screen). The Doublers: VV's Tech and Food Point
    Doublers' pictures (104, 105), the badge hidden and Buy."""
    out = [x for x in harness("", "icons") if x.startswith("ICONS ")]
    assert out == ["ICONS 106:1:h 108:1:h 106:1:h 106:1:- 108:1:h 106:1:h 106:1:- 104:1:h:Buy 105:1:h:Buy"], out


def test_cancel_at_the_question_changes_and_pays_nothing(harness):
    for row in (YOUTH, RUNNING, AGE18):
        out = harness("n", "money", "100000", "buy", "0", str(row), "dump", "0")
        assert results(out) == [CANCELLED]
        d = dump(out)
        assert d["spends"] == 0 and d["money"] == 100000 and d["age"] == 700 and d["likes"] == [-1, -1, -1]
        # nothing changed, so no change record: only the "Purchase cancelled" one (everything is logged)
        assert [x for x in out if x.startswith("LOG")] == [x for x in out if x.startswith("LOG Purchase cancelled")]


def test_a_row_not_bought_is_logged_cancelled_or_refused(harness):
    """Everything must be logged (the owner, 2026-12-06; the VV-to-VF porting audit, 2026-12-10, as Virtual Families 1):
    a Details upgrade called off or refused writes vf2history_b200.dll's "Purchase cancelled" / "Purchase refused"
    record, with the row's English name, its price, nothing charged (nothing is paid before the purchase) and why."""
    def logged(out):
        return [x for x in out if x.startswith("LOG Purchase")]
    out = harness("n", "money", "100000", "buy", "0", str(AGE18))
    assert logged(out) == ["LOG Purchase cancelled item Set Age to 18 event  kind -1 detail  price 50000 back 0 "
                           "how Cancel on the price question"]
    out = harness("y", "money", "49999", "set", "0", "age", "200", "buy", "0", str(AGE18))
    assert logged(out) == ["LOG Purchase refused item Set Age to 18 event  kind -1 detail  price 50000 back 0 "
                           "how not enough money"]
    out = harness("y", "money", "100000", "set", "0", "age", "100", "buy", "0", str(YOUTH))
    assert logged(out) == ["LOG Purchase refused item Grant Youth event  kind -1 detail  price 50000 back 0 "
                           "how already full of youth"]
    out = harness("y", "money", "100000", "buy", "5", str(AGE18))
    assert logged(out) == ["LOG Purchase refused item Set Age to 18 event  kind -1 detail  price 50000 back 0 "
                           "how no living family member was selected"]
    out = harness("y", "money", "40000", "set", "0", "like0", "1", "set", "0", "like1", "2", "set", "0", "like2", "3",
                  "buy", "0", str(RUNNING))
    assert logged(out) == ["LOG Purchase refused item Grant Running event  kind -1 detail  price 40000 back 0 "
                           "how the Likes are full"]
    # Change Appearance: the genetics warning's Cancel, and not enough money
    out = harness("n", "money", "5000", "chooser", "0", "ho")
    assert logged(out) == ["LOG Purchase cancelled item Change Appearance event  kind -1 detail  price 5000 back 0 "
                           "how Cancel on the head genetics warning"]
    out = harness("y", "money", "4999", "chooser", "0", "Ho")
    assert logged(out) == ["LOG Purchase refused item Change Appearance event  kind -1 detail  price 5000 back 0 "
                           "how not enough money"]
    # the reviewer on #669: the chooser's Cancel (Esc, the window's X), OK with nothing changed, and a record that does
    # not look right (here a body number out of range) are logged too
    out = harness("y", "money", "5000", "chooser", "0", "hc")
    assert logged(out) == ["LOG Purchase cancelled item Change Appearance event  kind -1 detail  price 5000 back 0 "
                           "how Cancel, Esc or the window's X in the Change Appearance window"]
    out = harness("y", "money", "5000", "chooser", "0", "o")
    assert logged(out) == ["LOG Purchase refused item Change Appearance event  kind -1 detail  price 5000 back 0 "
                           "how no change was needed"]
    out = harness("y", "money", "5000", "set", "0", "body", "99", "chooser", "0", "ho")
    assert logged(out) == ["LOG Purchase refused item Change Appearance event  kind -1 detail  price 5000 back 0 "
                           "how the family member's record does not look right"]
    # Change Appearance's own price question (VV's, before the chooser opens): Cancel
    out = harness("n", "money", "5000", "appearance", "0")
    assert logged(out) == ["LOG Purchase cancelled item Change Appearance event  kind -1 detail  price 5000 back 0 "
                           "how Cancel on the price question"]
    # bought: its own record only; the Running dislike alone: its own Cheat record only
    out = harness("y", "money", "50000", "set", "0", "age", "200", "buy", "0", str(AGE18))
    assert logged(out) == []
    out = harness("y", "money", "40000", "set", "0", "like0", "1", "set", "0", "like1", "2", "set", "0", "like2", "3",
                  "set", "0", "dislike0", "29", "buy", "0", str(RUNNING))
    assert logged(out) == []


def test_the_price_is_paid_only_on_ok_and_only_when_something_changes(harness):
    out = harness("y", "money", "100000", "set", "0", "age", "360", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert any("No changes were needed. No money has been deducted." in x for x in out)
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
    assert "BOX [Villager Upgrades] Set Age to 18 completed." in out


@pytest.mark.parametrize("row, age, lived, pregnant, then", [
    (YOUTH, 1500, 1497, 0, (800, 797, 0)),
    (YOUTH, 1100, 1100, 1090, (400, 400, 390)),        # born 10 units on, as before
    (YOUTH, 101, 101, 0, (100, 100, 0)),
    (AGE18, 700, 699, 695, (360, 359, 355)),
    (AGE18, 200, 200, 0, (360, 360, 0)),               # older: no year of hunger at once
    (AGE18, 700, 300, 310, (360, 0, 1)),               # never under 0, and a pregnancy never becomes none
])
def test_the_age_lived_through_and_a_pregnancy_move_with_the_age(harness, row, age, lived, pregnant, then):
    """The game's upkeep lives through every unit between the two ages: left behind, someone made younger had no hunger,
    salary or birth until they passed their old age."""
    was = ("set", "0", "age", str(age), "set", "0", "lived", str(lived), "set", "0", "pregnant", str(pregnant))
    d = dump(harness("yy", "money", "50000", *was, "buy", "0", str(row), "dump", "0"))
    assert (d["age"], d["lived"], d["pregnant"]) == then and d["spends"] == 1
    if row == AGE18:                                   # the store's own row, its write replaced: the same
        out = harness("", *was, "store18", "0", "dump", "0")
        d = dump(out)
        assert (d["age"], d["lived"], d["pregnant"]) == then and "KEPT 1" in out
        d = dump(harness("", *was, "store18raw", "0", "dump", "0"))
        assert (d["age"], d["lived"], d["pregnant"]) == (360, lived, pregnant)      # the executable's own: the age only


def test_grant_youth_rules(harness):
    """Grant Youth: 35 years younger, never under 5 for a child and never under 18 for a grown-up (18 or older, a
    career or a baby on the way), as Virtual Families 1's DuYouthTarget (the owner, 2026-12-13: the "at your own
    risk" question is gone); never older: someone at their floor or under it is "already full of youth"."""
    run = harness

    def age(row, units, grown):
        return [l for l in run("", "newage", str(row), str(units), str(grown)) if l.startswith("AGE")]
    assert age(YOUTH, 2000, 1) == ["AGE 1300"]       # 100 -> 65
    assert age(YOUTH, 720, 1) == ["AGE 360"]         # a grown-up's floor: 18
    assert age(YOUTH, 361, 1) == ["AGE 360"]
    assert age(YOUTH, 360, 1) == ["AGE -1"]          # 18 already: full of youth
    assert age(YOUTH, 320, 1) == ["AGE -1"]          # a 16-year-old grown-up (a career): never made older
    assert age(YOUTH, 720, 0) == ["AGE 100"]         # a child's floor: 5
    assert age(YOUTH, 101, 0) == ["AGE 100"]
    assert age(YOUTH, 100, 0) == ["AGE -1"]          # full of youth
    assert age(AGE18, 360, 0) == ["AGE -1"]
    # an elder: 35 years younger, the price question only
    out = run("y", "money", "50000", "set", "0", "age", "1500", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 800 and dump(out)["money"] == 0
    assert "LOG Values slot 0 how Grant Youth (Upgrades) old 75 100 80 70 60 new 40 100 80 70 60" in out
    # already 5: nothing asked twice, nothing paid
    out = run("y", "money", "50000", "set", "0", "age", "100", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert any("already full of youth" in x for x in out)
    # a grown-up of 35 becomes 18, never a child; no second question
    out = run("y", "money", "50000", "buy", "0", str(YOUTH), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 360 and dump(out)["money"] == 0
    assert "LOG Values slot 0 how Grant Youth (Upgrades) old 35 100 80 70 60 new 18 100 80 70 60" in out
    assert len(boxes(out)) == 2 and not any("own risk" in x for x in out)
    # a grown-up of 18, a 16-year-old with a career and a pregnant 17-year-old: already full of youth, nothing paid
    for grown in (("set", "0", "age", "360"), ("set", "0", "age", "320", "set", "0", "career", "3"),
                  ("set", "0", "age", "340", "set", "0", "pregnant", "1")):
        out = run("y", "money", "50000", *grown, "buy", "0", str(YOUTH), "dump", "0")
        assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
        assert dump(out)["age"] == int(grown[3]) and any("already full of youth" in x for x in out)
        assert [x for x in out if x.startswith("LOG Purchase")] == [
            "LOG Purchase refused item Grant Youth event  kind -1 detail  price 50000 back 0 how already full of youth"]
    # a pregnant 20-year-old: 18
    out = run("y", "money", "50000", "set", "0", "age", "400", "set", "0", "pregnant", "1", "buy", "0", str(YOUTH),
              "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 360
    # a child made younger: down to 5, no question beyond the price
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


def _dumps(lines):
    out = {}
    for x in lines:
        if x.startswith("DUMP"):
            d = x.split()
            out[int(d[2])] = {"age": int(d[4]), "likes": [int(v) for v in d[6:9]],
                              "dislikes": [int(v) for v in d[10:13]], "money": int(d[20]), "spends": int(d[22])}
    return out


# Four living family members (slot 0 is Ann; 1, 2 and 3 brought in): VV2's Running to All cases.
FAMILY = ["set", "1", "active", "1", "set", "1", "health", "100", "set", "1", "age", "360",
          "set", "2", "active", "1", "set", "2", "health", "100", "set", "2", "age", "100",
          "set", "3", "active", "1", "set", "3", "health", "100", "set", "3", "age", "600",
          "set", "4", "age", "200"]                                       # slot 4: not in the household
RUNNING_CASES = ["set", "0", "like0", "29",                                         # likes running already
                 "set", "1", "like0", "1", "set", "1", "like1", "2", "set", "1", "like2", "3",
                 "set", "1", "dislike1", "29",                                      # full likes, a Running dislike
                 "set", "2", "like0", "4",                                          # a free place
                 "set", "3", "dislike2", "29"]                                      # a free place and the dislike
ALL_DUMPS = ["dump", "0", "dump", "1", "dump", "2", "dump", "3", "dump", "4"]


def test_the_whole_familys_rows_are_vvs_running_and_age_to_all(harness):
    """The owner (2026-12-13): VV's "Grant Running to All" and "Everyone Exactly 18", $1,000,000 each, for the whole
    family: VV2's passes over every living family member (a Running dislike always removed; the like into a free place
    unless liked already or the likes are full; the age exactly 18), paid once, only on OK and only when someone
    changed (a dislike alone counts, as VV2); VV2's words; each member changed and the purchase in the log."""
    out = harness("y", "money", "1000000", *FAMILY, *RUNNING_CASES, "buyall", "1010", *ALL_DUMPS)
    assert results(out) == [OK]
    d = _dumps(out)
    assert d[0]["likes"] == [S.RUNNING_LIKE, -1, -1]
    assert d[1]["likes"] == [1, 2, 3] and d[1]["dislikes"] == [-1, -1, -1]
    assert d[2]["likes"] == [4, S.RUNNING_LIKE, -1]
    assert d[3]["likes"] == [S.RUNNING_LIKE, -1, -1] and d[3]["dislikes"] == [-1, -1, -1]
    assert d[4]["likes"] == [-1, -1, -1] and d[3]["money"] == 0 and d[3]["spends"] == 1
    boxes = [x for x in out if x.startswith("BOX")]
    assert boxes[0] == ("BOX [Villager Upgrades] Do you want to buy Grant Running to All Family Members for $1,000,000?|"
                        "Press OK to confirm, or Cancel. -> OK")
    assert boxes[1] == ("BOX [Villager Upgrades] Granted Running to 2 family members. | |Removed a Running dislike from 2 "
                        "family members. | |Skipped 1 family member: already like Running. | |Skipped 1 family member: "
                        "already have 3 likes.")
    logs = [x for x in out if x.startswith("LOG")]
    assert logs == [
        "LOG Cheat slot 1 what Grant Running to All Family Members (Upgrades) detail Running dislike removed",
        "LOG Cheat slot 2 what Grant Running to All Family Members (Upgrades) detail Likes Running: no -> yes",
        "LOG Cheat slot 3 what Grant Running to All Family Members (Upgrades) detail Likes Running: no -> yes|"
        "Running dislike removed",
        "LOG Cheat slot -1 what Grant Running to All Family Members detail Paid: $1,000,000|Family members changed: 3|"
        "Running granted: 2|Running dislikes removed: 2|Money: $1,000,000 -> $0"], logs
    # Cancel on the question, and not enough money: nothing changed or paid, each logged
    out = harness("n", "money", "1000000", *FAMILY, *RUNNING_CASES, "buyall", "1010", *ALL_DUMPS)
    assert results(out) == [CANCELLED] and _dumps(out)[2]["likes"] == [4, -1, -1] and _dumps(out)[0]["spends"] == 0
    assert any(x.startswith("LOG Purchase cancelled item Grant Running to All Family Members ") and
               x.endswith("price 1000000 back 0 how Cancel on the price question") for x in out)
    out = harness("y", "money", "999999", *FAMILY, *RUNNING_CASES, "buyall", "1010", *ALL_DUMPS)
    assert results(out) == [INSUFFICIENT] and _dumps(out)[3]["dislikes"] == [-1, -1, 29]
    assert any(x.endswith("how not enough money") for x in out)
    # nothing to change: said without asking, nothing paid
    out = harness("y", "money", "1000000", "set", "0", "like0", "29", "buyall", "1010", "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert [x for x in out if x.startswith("BOX")] == [
        "BOX [Villager Upgrades] Everyone already likes running, or has full Likes slots. No money has been deducted."]
    # a Running dislike alone is a change, and is paid for (VV2)
    out = harness("y", "money", "1000000", "set", "0", "like0", "29", "set", "0", "dislike0", "29", "buyall", "1010",
                  "dump", "0")
    assert results(out) == [OK] and dump(out)["dislikes"] == [-1, -1, -1] and dump(out)["spends"] == 1
    # All Family Members are Exactly 18: every living member 360 age units, slot 4 (not in the household) untouched
    out = harness("y", "money", "1500000", *FAMILY, "buyall", "1011", *ALL_DUMPS)
    assert results(out) == [OK]
    d = _dumps(out)
    assert [d[s]["age"] for s in range(5)] == [360, 360, 360, 360, 200] and d[0]["money"] == 500000
    assert [x for x in out if x.startswith("BOX")][1] == (
        "BOX [Villager Upgrades] Set 3 family members to Age 18. | |Skipped 1 family member: already exactly 18.")
    assert sum(x.startswith("LOG Values slot ") and " how All Family Members are Exactly 18 (Upgrades) " in x
               for x in out) == 3
    out = harness("y", "money", "1500000", "set", "0", "age", "360", "buyall", "1011", "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert [x for x in out if x.startswith("BOX")] == [
        "BOX [Villager Upgrades] Everyone is already exactly 18. No money has been deducted."]
    # the prices follow the store and Free and Guaranteed Cheats
    out = harness("y", "money", "0", "prices", "100", "1", "buyall", "1011", "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 360 and dump(out)["money"] == 0


MONEY_DOUBLER, FOOD_DOUBLER = "1012", "1013"


def _bits(lines):
    return [int(x.split()[1]) for x in lines if x.startswith("BITS")]


def test_the_doublers_are_vvs_buy_and_remove(harness):
    """The owner (2026-12-13): VV's Tech and Food Point Doublers as the Money and Food Doublers, $500,000 each: VV2's
    question, "%s completed."; owned, the row says Remove and shows the checkmark; Remove asks first and gives
    no refund; Cancel and not enough money change and pay nothing; each one logged."""
    assert S.COST_DOUBLER == 500_000
    out = harness("y", "money", "600000", "buydoubler", MONEY_DOUBLER, "bits", "icons", "dump", "0")
    assert results(out) == [OK] and _bits(out) == [S.DOUBLER_MONEY_BIT] and dump(out)["money"] == 100000
    assert [x for x in out if x.startswith("BOX")] == [
        "BOX [Villager Upgrades] Do you want to buy Money Doubler for $500,000?|Press OK to confirm, or Cancel. -> OK",
        "BOX [Villager Upgrades] Money Doubler completed."]
    assert [x for x in out if x.startswith("LOG")] == [
        "LOG Cheat slot -1 what Money Doubler detail Paid: $500,000|Money: $600,000 -> $100,000|"
        "Money Doubler: off -> on"]
    assert [x for x in out if x.startswith("ICONS ")] == [
        "ICONS 106:1:h 108:1:h 106:1:h 106:1:- 108:1:h 106:1:h 106:1:- 104:1:s:Remove 105:1:h:Buy"]
    # owned: Remove asks first (Virtual Families 1's words) and gives no refund; the other Doubler stays
    out = harness("n", "money", "0", "setbits", "3", "buydoubler", FOOD_DOUBLER, "bits")
    assert results(out) == [CANCELLED] and _bits(out) == [3] and not [x for x in out if x.startswith("LOG")]
    out = harness("y", "money", "0", "setbits", "3", "buydoubler", FOOD_DOUBLER, "bits", "icons", "dump", "0")
    assert results(out) == [OK] and _bits(out) == [S.DOUBLER_MONEY_BIT] and dump(out)["spends"] == 0
    assert [x for x in out if x.startswith("BOX")] == [
        "BOX [Villager Upgrades] Remove Food Doubler? It is not refunded, and you can buy it again later. -> Yes",
        "BOX [Villager Upgrades] Food Doubler was removed. No refund was issued."]
    assert [x for x in out if x.startswith("LOG")] == [
        "LOG Cheat slot -1 what Food Doubler detail Removed: Food Doubler|Food Doubler: on -> off"]
    assert [x for x in out if x.startswith("ICONS ")] == [
        "ICONS 106:1:h 108:1:h 106:1:h 106:1:- 108:1:h 106:1:h 106:1:- 104:1:s:Remove 105:1:h:Buy"]
    # Cancel, not enough money, and a game the hooks are not in: nothing bought or paid, each logged
    out = harness("n", "money", "500000", "buydoubler", FOOD_DOUBLER, "bits", "dump", "0")
    assert results(out) == [CANCELLED] and _bits(out) == [0] and dump(out)["spends"] == 0
    assert any(x == "LOG Purchase cancelled item Food Doubler event  kind -1 detail  price 500000 back 0 how Cancel on "
               "the price question" for x in out)
    out = harness("y", "money", "499999", "buydoubler", MONEY_DOUBLER, "bits", "dump", "0")
    assert results(out) == [INSUFFICIENT] and _bits(out) == [0] and dump(out)["spends"] == 0
    assert "BOX [Villager Upgrades] Not enough money." in out and any(x.endswith("how not enough money") for x in out)
    out = harness("y", "doublers", "0", "money", "500000", "buydoubler", MONEY_DOUBLER, "dump", "0")
    assert results(out) == [INVALID] and dump(out)["spends"] == 0
    assert [x for x in out if x.startswith("BOX")] == [
        "BOX [Villager Upgrades] The Doublers do not work with this version of the game. Nothing was bought and "
        "no money has been deducted."]
    # the prices follow the store and Free and Guaranteed Cheats
    out = harness("y", "money", "0", "prices", "100", "1", "buydoubler", FOOD_DOUBLER, "bits")
    assert results(out) == [OK] and _bits(out) == [S.DOUBLER_FOOD_BIT]


def _doublers_file(folder, number):
    return folder / "Virtual Families 2 Patcher Data" / S.DOUBLERS_FOLDER / f"Virtual Families 2{number}.ldw.dat"


def test_the_doublers_file_follows_the_save_its_backup_and_a_new_family(harness, tmp_path):
    """The Doublers file (b200slots-style, Virtual Families 2 Patcher Data\\Doublers\\<save>.dat): written beside each
    save the game makes while a Doubler is owned, moved with the save to its backup (N + 20) as the game rotates it,
    read back on load (this save's file, else the backup's when it matches); a new family (theGameState::Init clears
    the bits) writes none, so the old family's Doublers stay with the old family's backup only."""
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_copy_slot as cs
    folder = str(tmp_path)
    out = harness("y", "folder", folder, "money", "500000", "buydoubler", FOOD_DOUBLER, "save", "1", "bits")
    assert _bits(out) == [S.DOUBLER_FOOD_BIT] and "SAVED 1" in out
    side = _doublers_file(tmp_path, 1).read_bytes()
    save = (tmp_path / "Virtual Families 21.ldw").read_bytes()
    assert len(side) == S.DOUBLERS_FILE_SIZE and side[:8] == S.DOUBLERS_MAGIC
    assert cs.read_sidecar("Doublers", side) == cs.Sidecar(cs.fnv1a64(save), len(save))
    # load: a fresh game reads the bits back from the file
    out = harness("", "folder", folder, "load", "1", "bits")
    assert "LOADED 1" in out and _bits(out) == [S.DOUBLER_FOOD_BIT]
    # the next save: the file goes with the old save to slot 21, and a new one describes the new save
    out = harness("", "folder", folder, "setbits", "3", "save", "1")
    assert cs.read_sidecar("Doublers", _doublers_file(tmp_path, 21).read_bytes()) == cs.Sidecar(
        cs.fnv1a64(save), len(save))
    newer = (tmp_path / "Virtual Families 21.ldw").read_bytes()
    assert cs.read_sidecar("Doublers", _doublers_file(tmp_path, 1).read_bytes()) == cs.Sidecar(
        cs.fnv1a64(newer), len(newer))
    out = harness("", "folder", folder, "load", "21", "bits", "load", "1", "bits")
    assert _bits(out) == [S.DOUBLER_FOOD_BIT, S.DOUBLER_MONEY_BIT | S.DOUBLER_FOOD_BIT]
    # Start Over / a new family: no Doubler, so its save writes no file; the old family's file is the backup's
    out = harness("", "folder", folder, "setbits", "0", "save", "1", "load", "1", "bits", "load", "21", "bits")
    assert not _doublers_file(tmp_path, 1).exists()
    assert _bits(out) == [0, S.DOUBLER_MONEY_BIT | S.DOUBLER_FOOD_BIT]
    # a file that does not describe the save is never used: a load of another save gets no Doubler
    _doublers_file(tmp_path, 2).write_bytes(_doublers_file(tmp_path, 21).read_bytes())
    (tmp_path / "Virtual Families 22.ldw").write_bytes(b"another family")
    out = harness("", "folder", folder, "setbits", "3", "load", "2", "bits")
    assert _bits(out) == [0]


@pytest.mark.parametrize("saves", [0, 1, 2], ids=["at once", "a save later", "two saves later"])
def test_a_doublers_file_read_only_after_the_load_gives_its_doublers_back(harness, tmp_path, saves):
    """Codex on #820: another program held the file while the family loaded; the first save that can read it takes its
    Doublers over (with any bought since) before it is rotated."""
    folder, side = str(tmp_path), _doublers_file(tmp_path, 1)
    harness("", "folder", folder, "setbits", str(S.DOUBLER_MONEY_BIT), "save", "1")
    out = harness("", "folder", folder, "hold", str(side), "load", "1", "bits", *["save", "1"] * saves, "setbits",
                  str(S.DOUBLER_FOOD_BIT), "release", "save", "1", "bits", "load", "1", "bits")
    both = S.DOUBLER_MONEY_BIT | S.DOUBLER_FOOD_BIT
    assert _bits(out) == [0, both, both]
    # a file of another family's, put there meanwhile, gives nothing
    held = side.read_bytes()
    (tmp_path / "Virtual Families 22.ldw").write_bytes(b"another family")
    _doublers_file(tmp_path, 2).write_bytes(held)
    out = harness("", "folder", folder, "hold", str(_doublers_file(tmp_path, 2)), "load", "2", "release", "save", "2",
                  "bits")
    assert _bits(out) == [0]


def test_the_doublers_hook_the_game_state_as_the_other_companions_do():
    code = _c(SOURCE)
    for name in ("gs_ctor", "gs_load", "gs_save"):
        assert any(p.name == name for p in S.PINS), name
    assert (S.GS_LOAD_VSLOT, S.GS_SAVE_VSLOT, S.LDW_PATH_VSLOT, S.SAVE_BACKUP_OFFSET) == (0x34, 0x38, 0x0C, 0x14)
    assert "if (!(load == gUpPin[UP_PIN_GS_LOAD] || (load && !InExe(load)))) return false;" in code
    assert "if (!(save == gUpPin[UP_PIN_GS_SAVE] || (save && !InExe(save)))) return false;" in code
    # the five hooks and the chain, all or none; without them a save's Doublers file is never touched
    assert "RemoveDoublerHooks(DOUBLER_HOOKS);" in code
    assert "if (slot <= 0 || !gDoublers) return gNextSave(state, slot);" in code
    assert set(S.DOUBLER_PINS) <= set(S.OPTIONAL_PINS) and set(S.DOUBLER_PINS) <= {p.name for p in S.PINS}
    assert (S.DOUBLER_MONEY_BIT, S.DOUBLER_FOOD_BIT, S.DOUBLERS_BITS_WORD) == (1, 2, 2)


class DoublerWorld:
    """The real executable and the real test DLL in one emulated process (tests/b200_time_emu.py): the game's own code
    around each payment runs, up to the routine it pays through, which is a seam."""

    def __init__(self, exe, damage=None):
        from b200_time_emu import Emu
        self.sites = G.resolve(Path(exe))
        self.pins = {p.name: G._find(Path(exe).read_bytes(), G._code_ranges(Path(exe).read_bytes()), p)[0]
                     for p in S.PINS if p.name in S.DOUBLER_PINS}
        self.e = e = Emu(exe, str(BUILD / "vf2upgrades_test.dll"), 0x1A0000)
        e.imports.update({"VirtualProtect": lambda em: (em.w32(em.arg(3), 0x20) or 1, 16),
                          "FlushInstructionCache": lambda em: (1, 12), "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0)})
        if damage:
            va = e.a(self.pins[damage])
            e.write(va, bytes([e.read(va, 1)[0] ^ 0xFF]))
        self.words = e.alloc(16)
        self.before = {name: e.read(e.a(va), 0x5C) for name, va in self.pins.items()}
        self.installed = e.call(e.dll_export("B200Upgrades_TestDoublerHooks"), [self.words])
        self.paid, self.fed = [], []
        e.seam(self.sites["doublers_pay"], lambda em: (
            self.paid.append((em.ecx, struct.unpack("<f", struct.pack("<I", em.arg(0)))[0], em.arg(1))) or 0, 8))
        e.seam(self.sites["doublers_food"], lambda em: (self.fed.append((em.ecx, em.arg(0))) or 0, 4))

    def run(self, name, start, stop, **regs):
        """The game's code from pin+start up to pin+stop, on a stack of its own."""
        import unicorn.x86_const as x86
        e, at = self.e, self.e.a(self.pins[name])
        e.setreg(x86.UC_X86_REG_ESP, e.sp_top - 0x200)
        for reg, value in regs.items():
            e.setreg(getattr(x86, "UC_X86_REG_" + reg.upper()), value)
        e.uc.emu_start(at + start, at + stop)
        return e.reg(x86.UC_X86_REG_ESP) - (e.sp_top - 0x200)

    def all_payments(self):
        """An hourly salary of 24 x 100, a job's pay of $30 and a loss of $30, a 150 grocery bag, the Fund-raiser."""
        e = self.e
        self.paid.clear(), self.fed.clear()
        self.member = member = e.alloc(0x100)
        e.w32(member + 0xA4, 2400)
        assert self.run("pay_upkeep", 0, S.PAY_UPKEEP_CALL + 5, ebx=member) == 0
        frame = e.alloc(0x40)
        for amount in (30.0, -30.0):
            e.write(frame + 0x3C, struct.pack("<f", amount))
            assert self.run("pay_career", 0, S.PAY_CAREER_CALL + 5, ebp=frame + 0x40) == 0
        assert self.run("food_grocery", 0x0C, S.FOOD_GROCERY_CALL + 5, esi=150) == 0
        spent = len(self.paid)
        e.seam(self.sites["money_spend"], lambda em: (0, 8))
        e.call(e.a(self.pins["food_fundraiser"]), [0])
        assert len(self.paid) == spent                                   # its $25 price is not a salary
        return [amount for _money, amount, _e in self.paid], [amount for _store, amount in self.fed]


@pytest.mark.skipif(not matrix_executables(), reason="VF2_B200_MATRIX_GLOB is not set")
def test_the_doublers_double_the_games_own_payments(harness):
    """Over the real published executable: a salary, a job's pay, a grocery bag and the School Fund-raiser's food are
    doubled only while the Doubler is owned, through the routine the game pays with; a loss never; a new family's
    reset clears both; the stack is the game's own after each."""
    w = DoublerWorld(matrix_executables()[-1])
    assert w.installed == 1
    normal = ([w0 for w0 in w.all_payments()[0]], [150, 100])
    assert normal[0][1:] == [30.0, -30.0] and normal[0][0] > 0 and w.fed == [(w.fed[0][0], 150), (w.fed[0][0], 100)]
    assert {m for m, _a, _e in w.paid} == {w.e.a(w.sites["money"])} and {earned & 0xFF for _m, _a, earned in w.paid} == {1}
    w.e.w32(w.words + 8, S.DOUBLER_MONEY_BIT)
    assert w.all_payments() == ([normal[0][0] * 2, 60.0, -30.0], [150, 100])
    w.e.w32(w.words + 8, S.DOUBLER_FOOD_BIT)
    assert w.all_payments() == (normal[0], [300, 200])
    # theGameState::Init's reset: both cleared, and the game's own reset still called once with its object
    seen = []
    w.e.seam(w.sites["doublers_reset"], lambda em: (seen.append(em.ecx) or 0, 0))
    assert w.run("gs_new_family", S.NEW_FAMILY_CALL - 5, S.NEW_FAMILY_CALL + 5) == 0
    assert w.e.r32(w.words + 8) == 0 and len(seen) == 1 and seen[0]
    assert w.all_payments() == normal


@pytest.mark.skipif(not matrix_executables(), reason="VF2_B200_MATRIX_GLOB is not set")
@pytest.mark.parametrize("damage", S.DOUBLER_PINS)
def test_a_payment_that_is_not_the_games_own_leaves_every_one_alone(harness, damage):
    w = DoublerWorld(matrix_executables()[0], damage)
    assert w.installed == 0
    assert all(w.e.read(w.e.a(va), 0x5C) == w.before[name] for name, va in w.pins.items())


@pytest.mark.skipif(not matrix_executables(), reason="VF2_B200_MATRIX_GLOB is not set")
@pytest.mark.parametrize("exe", matrix_executables())
def test_the_doublers_payments_are_found_in_every_published_executable(exe):
    sites = G.resolve(Path(exe))
    assert sites["doublers_pay"] and sites["doublers_food"] and sites["doublers_reset"]


def test_the_upgrades_window_has_the_whole_familys_rows():
    code = _c(SOURCE)
    assert "static const int kAllRows[] = { ROW_RUNNING_ALL, ROW_AGE18_ALL, ROW_APPEARANCE_ALL };" in code
    assert "enum { ROW_RUNNING_ALL = 1010, ROW_AGE18_ALL = 1011 };" in code
    assert 'TRW(L"For the whole family:")' in SOURCE
    assert "BuyAll(owner, row);" in code
    assert "static int AllPrice(int) { return Priced(UP_COST_ALL); }" in code
    assert S.COST_ALL == 1_000_000


# Three living family members for Change Appearance for All: Ann (slot 0, a man, head 3, body 4, Head Look's
# stand-in), Beth (slot 1, a woman, head 8, body 2), Carl (slot 2, a man, head 0, body 0); slot 3 is not in the
# household.
ALL_FAMILY = ["set", "1", "active", "1", "set", "1", "health", "100", "set", "1", "age", "360", "set", "1", "sex", "1",
              "set", "1", "head", "8", "set", "1", "body", "2",
              "set", "2", "active", "1", "set", "2", "health", "100", "set", "2", "age", "100", "set", "2", "head", "0",
              "set", "2", "body", "0", "set", "3", "age", "200"]
LOOK_DUMPS = ["dump", "0", "dump", "1", "dump", "2", "dump", "3"]


def _looks(lines):
    out = {}
    for x in lines:
        if x.startswith("DUMP"):
            d = x.split()
            out[int(d[2])] = (int(d[14]), int(d[16]))
    return out


def test_change_appearance_for_all_is_vv2s_window_paid_once_when_someone_changed(harness):
    """The owner (2026-12-13): VV2's "Change Appearance for All" (dialog 214, without masks), $450,000, through the
    looks writers Change Appearance already uses (no file of its own): VV's price question first; OK plans every living
    family member's look (Reset to original, the cyclers, the family-wide Heads by hair color or Random, Random bodies,
    the head look, the skin tone), then VV2's head genetics warning, then pays once and only when someone's head, body
    or head look changed; one record for each family member changed and one for the purchase; a head look that cannot
    be kept puts the others back and nothing is paid; everything not bought is logged."""
    # VV's price question; Cancel is logged
    out = harness("n", "money", "500000", "all", "q")
    assert results(out) == [0]
    assert out[0] == ("BOX [Villager Upgrades] Do you want to buy Change Appearance for All for $450,000?|"
                      "Press OK to confirm, or Cancel. -> Cancel")
    assert out[1].startswith("LOG Purchase cancelled item Change Appearance for All ")
    assert out[1].endswith("price 450000 back 0 how Cancel on the price question")
    assert results(harness("y", "money", "500000", "all", "q")) == [1]
    # nothing chosen, and nobody matching: VV2's words, refused and logged, nothing paid
    out = harness("y", "money", "500000", "all", "o", "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert "BOX [Change Appearance for All] No appearance options were selected. No money has been deducted." in out
    assert any(x.endswith("how no appearance options were selected") for x in out)
    out = harness("y", "money", "500000", "all", "Hm3o", "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    assert ("BOX [Change Appearance for All] No family members matched the selected appearance options. No money has "
            "been deducted.") in out
    # All Black Hair: every man and woman a black-haired head of their own sex (the dice count 0, 1, 2), once paid
    out = harness("y", "money", "500000", *ALL_FAMILY, "all", "C0o", *LOOK_DUMPS)
    assert results(out) == [OK]
    assert _looks(out) == {0: (0, 4), 1: (1, 2), 2: (2, 0), 3: (0, 0)}
    assert [x for x in out if x.startswith(("BOX", "SPEND", "LOG"))] == [
        "BOX [Change Appearance for All] Warning: This will change the head genetics of every family member of the "
        "selected sex, affecting their descendants.||Proceed? -> OK",
        "SPEND -450000 flag 0",
        "LOG Appearance slot 0 head 3->0 body 4->4 sex 0->0 how Change Appearance for All",
        "LOG Appearance slot 1 head 8->1 body 2->2 sex 1->1 how Change Appearance for All",
        "LOG Appearance slot 2 head 0->2 body 0->0 sex 0->0 how Change Appearance for All",
        "LOG Cheat slot -1 what Change Appearance for All detail Paid: $450,000|Family members changed: 3|"
        "Money: $500,000 -> $50,000",
        "BOX [Change Appearance for All] Change Appearance for All applied to 3 family members."]
    # the women's body cycler only: the men keep theirs; no head changes, so no warning
    out = harness("y", "money", "500000", *ALL_FAMILY, "all", "Bf5o", *LOOK_DUMPS)
    assert results(out) == [OK] and _looks(out) == {0: (3, 4), 1: (8, 5), 2: (0, 0), 3: (0, 0)}
    assert not any("Warning" in x for x in out)
    assert sum(x.startswith("LOG Appearance ") for x in out) == 1
    # Reset to original (Original Looks knows Ann's) and Random bodies; slot 3 untouched
    out = harness("y", "money", "500000", "orig", "0", "10", "11", *ALL_FAMILY, "all", "ZYo", *LOOK_DUMPS)
    assert results(out) == [OK] and _looks(out) == {0: (10, 0), 1: (8, 1), 2: (0, 2), 3: (0, 0)}
    # the head look alone (Head Look's file through B200HeadLook_Set): paid, its own "Cheat" record
    out = harness("y", "money", "500000", "all", "Lm3o", "dump", "0")
    assert results(out) == [OK] and dump(out)["money"] == 50000
    assert "HEADLOOK slot 0 look 2" in out
    assert "LOG Cheat slot 0 what Change Appearance for All detail Head look: Auto -> Old" in out
    # a head look that cannot be kept: nothing changed or paid, refused and logged
    out = harness("y", "money", "500000", "headlook", "fail", *ALL_FAMILY, "all", "Lm3Bf5o", *LOOK_DUMPS)
    assert results(out) == [BAD_RECORD] and _looks(out)[1] == (8, 2) and dump(out)["spends"] == 0
    assert any(x.endswith("how the head looks could not be kept") for x in out)
    # not enough money, and Cancel on the warning: nothing changed or paid, each logged; the window stays open
    out = harness("y", "money", "449999", *ALL_FAMILY, "all", "Bf5o", *LOOK_DUMPS)
    assert results(out) == [INSUFFICIENT] and _looks(out)[1] == (8, 2)
    assert "BOX [Change Appearance for All] Not enough money." in out
    assert any(x.endswith("how not enough money") for x in out)
    out = harness("n", "money", "500000", "all", "Hm7o", "dump", "0")
    assert results(out) == [CANCELLED] and dump(out)["head"] == 3 and dump(out)["spends"] == 0
    assert any(x.endswith("how Cancel on the head genetics warning") for x in out)
    # Cancel in the window
    out = harness("", "all", "Hm7c")
    assert results(out) == [CANCELLED]
    assert out[0].endswith("how Cancel, Esc or the window's X in the Change Appearance for All window")
    # Undo changes: nothing chosen
    assert results(harness("y", "money", "500000", "all", "Hm7uo")) == [NO_CHANGE]
    # free with Free and Guaranteed Cheats
    out = harness("y", "money", "0", "prices", "100", "1", "all", "Bm9o", "dump", "0")
    assert results(out) == [OK] and dump(out)["body"] == 9 and dump(out)["money"] == 0


def test_change_appearance_for_all_uses_only_the_existing_looks_writers():
    """No file of its own: the heads and bodies as Change Appearance writes them (Original Looks' patcher change, the
    Family Tree, Revive's heir, Last Names, the Family History record), Head Look's B200HeadLook_Set and Skin Tones'
    B200Skin_ToneGive / B200Skin_ToneReset; the hair groups are Change Appearance's Head by hair color groups."""
    code = _c(SOURCE)
    body = SOURCE[SOURCE.index("static int CommitAll(HWND owner, const AllPick &p) {"):]
    body = body[:body.index("\n}\n")]
    for want in ('"B200OrigLook_PatcherChange"', "SyncTree(m.slot, v, m.head, m.body);", '"B200Revive_HeirLookChanged"',
                 '"B200LastNames_LookChanged"', '"B200History_AppearanceChanged"', '"B200HeadLook_Set"',
                 '"B200Skin_ToneGive"', '"B200Skin_ToneReset"'):
        assert want in body, want
    for never in ("CreateFile", "WriteFile", "fopen", "_wfopen"):
        assert never not in body, never
    assert "Pay(price);" in body and body.count("Pay(") == 1
    assert S.COST_APPEARANCE_ALL == 450_000
    assert "static int AllAppearancePrice() { return Priced(UP_COST_APPEARANCE_ALL); }" in code
    assert "if (AllAppearanceAsked(owner)) ShowAllChooser(owner);" in code
    assert "scroll_both_attach(dlg);" in code[code.index("static INT_PTR CALLBACK AllChooserProc("):]
def test_head_by_hair_color_groups_every_head_once():
    """The owner (2026-12-13): VV's Head by hair colour buttons. Every head of each sex is in exactly one of VV's five
    groups; the buttons are VV's ids (3510-3514) and words, in American spelling."""
    m = re.search(r"static const unsigned char kHair\[2\]\[HAIRS\]\[HAIR_MAX\] = \{(.*?)\n\};", SOURCE, re.S)
    sexes = re.findall(r"\{   // (?:men|women)\n(.*?)\n    \}", m.group(1), re.S)
    assert len(sexes) == 2
    counts = re.search(r"kHairN\[2\]\[HAIRS\] = \{ \{ ([\d, ]+) \}, \{ ([\d, ]+) \} \};", SOURCE)
    for s, body in enumerate(sexes):
        groups = [[int(v) for v in g.split(",")] for g in re.findall(r"\{ ([\d, ]+) \},", body)]
        assert len(groups) == 5
        heads = sorted(h for g in groups for h in g)
        assert heads == list(range(50)), (s, heads)
        assert [len(g) for g in groups] == [int(v) for v in counts.group(s + 1).split(",")]
        assert max(len(g) for g in groups) <= 16
    assert ("ID_CA_HAIR_BLACK = 3510,\n       ID_CA_HAIR_BROWN = 3511, ID_CA_HAIR_RED = 3512, ID_CA_HAIR_BLONDE = 3513, "
            "ID_CA_HAIR_OTHER = 3514,") in SOURCE
    for words in ("Head by hair color:", "Black", "Brown", "Red / Ginger", "Blonde", "Other"):
        assert f'TRW(L"{words}")' in SOURCE, words
    assert "c->pick.Hair(id - ID_CA_HAIR_BLACK, roll, roll / 7 + 1);" in SOURCE


def test_head_by_hair_color_picks_a_head_of_that_color(harness):
    """A press picks a head of the group for the sex the pictures show, once more when that is the head now (VV's
    vvfp_ax_pick_from); Cancel leaves it, OK keeps it (paid as any head change)."""
    out = harness("y", "money", "5000", "chooser", "0", "1o", "dump", "0")        # Ann (male) head 3: Black's first, 0
    assert results(out) == [OK] and dump(out)["head"] == 0 and dump(out)["spends"] == 1
    out = harness("y", "money", "5000", "set", "0", "head", "10", "chooser", "0", "2o", "dump", "0")   # Brown: 10 now
    assert results(out) == [OK] and dump(out)["head"] == 11
    out = harness("", "money", "5000", "chooser", "0", "4c", "dump", "0")        # Cancel: unchanged
    assert results(out) == [CANCELLED] and dump(out)["head"] == 3 and dump(out)["spends"] == 0
    out = harness("y", "money", "5000", "set", "0", "sex", "1", "chooser", "0", "3o", "dump", "0")     # women's Red
    assert results(out) == [OK] and dump(out)["head"] == 17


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


def test_the_prices_go_through_the_multiplier_and_free_cheats_make_them_free(harness):
    base = harness("", "price", "1000", "price", "1002", "price", "1003", "price", "1004")
    assert [l for l in base if l.startswith("PRICE")] == ["PRICE 50000", "PRICE 40000", "PRICE 50000", "PRICE 5000"]
    out = harness("", "prices", "250", "0", "price", "1000", "price", "1004")
    assert [l for l in out if l.startswith("PRICE")] == ["PRICE 125000", "PRICE 12500"]
    out = harness("", "prices", "250", "1", "price", "1000", "price", "1002", "price", "1003", "price", "1004")
    assert [l for l in out if l.startswith("PRICE")] == ["PRICE 0"] * 4
    # no generated price code (no multiplier): VV's base prices; Free and Guaranteed Cheats still makes them free
    out = harness("", "noprices", "0", "price", "1000", "price", "1002", "price", "1003", "price", "1004")
    assert [l for l in out if l.startswith("PRICE")] == ["PRICE 50000", "PRICE 40000", "PRICE 50000", "PRICE 5000"]
    out = harness("", "noprices", "1", "price", "1000", "price", "1004")
    assert [l for l in out if l.startswith("PRICE")] == ["PRICE 0"] * 2
    # the question, the check, the payment and the log all use the price now
    out = harness("y", "money", "20000", "prices", "50", "0", "buy", "0", str(RUNNING), "dump", "0")
    assert results(out) == [OK] and dump(out)["money"] == 0 and "SPEND -20000 flag 0" in out
    assert any("Grant Running for $20,000?" in x for x in out)
    assert any(x.startswith("LOG Cheat slot 0 what Grant Running (Upgrades) detail Likes Running: no -> yes|"
                            "Paid: $20,000") for x in out)
    # free: done with no money, nothing spent
    out = harness("y", "money", "0", "prices", "100", "1", "buy", "0", str(AGE18), "dump", "0")
    assert results(out) == [OK] and dump(out)["age"] == 360 and dump(out)["spends"] == 0


def test_the_head_look_is_part_of_the_looks_price(harness):
    out = harness("", "money", "10000", "prices", "200", "0", "chooser", "0", "Oo", "dump", "0")
    assert results(out) == [OK] and "HEADLOOK slot 0 look 2" in out and "SPEND -10000 flag 0" in out
    assert ("LOG Appearance slot 0 head 3->3 body 4->4 sex 0->0 how Change Appearance ($10,000); Head look: Auto -> Old"
            in out)
    # a new head and a head look: paid once
    out = harness("y", "money", "5000", "chooser", "0", "hyo", "dump", "0")
    assert results(out) == [OK] and dump(out)["spends"] == 1 and dump(out)["money"] == 0 and dump(out)["head"] == 4
    assert "LOG Appearance slot 0 head 3->4 body 4->4 sex 0->0 how Change Appearance ($5,000); Head look: Auto -> Young" in out
    # picked and put back: unchanged, nothing paid
    out = harness("", "money", "5000", "headlook", "1", "chooser", "0", "Oyo", "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0 and not any(x.startswith("HEADLOOK") for x in out)
    # not enough money: nothing kept
    out = harness("", "money", "4999", "chooser", "0", "Oo")
    assert results(out) == [INSUFFICIENT] and not any(x.startswith("HEADLOOK") for x in out)
    # its file cannot be written: nothing paid
    out = harness("", "money", "5000", "headlook", "fail", "chooser", "0", "Oo", "dump", "0")
    assert results(out) == [BAD_RECORD] and dump(out)["spends"] == 0 and "HEADLOOK slot 0 look 2 refused" in out
    # Head Look not loaded: the look cannot be picked
    out = harness("", "money", "5000", "headlook", "none", "chooser", "0", "Oo", "dump", "0")
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0


# ===================================================================== VV parity (area 4): Change Appearance
def boxes(lines):
    return [x for x in lines if x.startswith("BOX")]


def test_change_appearance_asks_the_price_first(harness):
    """VV's ConfirmVV2Upgrade before its chooser (build_vv2_origins_feature.py): "Do you want to buy Change Appearance
    for $5,000?" OK opens the chooser; Cancel opens nothing and is logged; nothing is paid either way (OK in the chooser
    is the purchase)."""
    out = harness("y", "money", "5000", "appearance", "0", "dump", "0")
    assert results(out) == [1] and dump(out)["spends"] == 0 and not any(x.startswith("LOG") for x in out)
    assert boxes(out) == ["BOX [Villager Upgrades] Do you want to buy Change Appearance for $5,000?|Press OK to confirm, or "
                          "Cancel. -> OK"]
    out = harness("n", "money", "5000", "appearance", "0", "dump", "0")
    assert results(out) == [0] and dump(out)["spends"] == 0
    # the price the store would charge now, and nobody living: refused before the question
    out = harness("y", "prices", "200", "0", "appearance", "0")
    assert any("Change Appearance for $10,000?" in x for x in boxes(out))
    out = harness("y", "set", "0", "health", "0", "appearance", "0")
    assert results(out) == [0] and not any("Do you want to buy" in x for x in out)
    assert any(x.endswith("how no living family member was selected") for x in out)


def test_change_sex_asks_yes_no_and_is_done_at_once(harness):
    """VV's sex_change_ui.h, as Virtual Families 1 and VF2's own Story page: Yes / No (No the default), then made at
    once by Change Sex's DLL: not by OK or Cancel, and Undo changes does not undo it."""
    out = harness("n", "chooser", "0", "s", "dump", "0")
    assert not any(x.startswith("GENDER") for x in out) and dump(out)["sex"] == 0
    (box,) = boxes(out)
    assert box.startswith("BOX [Change sex] Change Ann's sex to female?||This changes the sex the game keeps for Ann.")
    assert "It is done at once, not by OK or Cancel, and Undo changes does not undo it." in box
    assert box.endswith(" -> No") and "is pregnant" not in box
    # Yes: at once, free; then OK with nothing else changed: unchanged, nothing paid
    out = harness("y", "money", "5000", "chooser", "0", "so", "dump", "0")
    assert "GENDER change slot 0" in out and dump(out)["sex"] == 1
    assert results(out) == [NO_CHANGE] and dump(out)["spends"] == 0
    # Undo changes and Cancel keep it; pressing it again changes it back (the question says "to male")
    out = harness("y", "chooser", "0", "suc", "dump", "0")
    assert results(out) == [CANCELLED] and dump(out)["sex"] == 1
    out = harness("yy", "chooser", "0", "ssc", "dump", "0")
    assert dump(out)["sex"] == 0 and "Change Ann's sex to male?" in boxes(out)[1]
    # a pregnant family member is told; a file that cannot be written changes nothing
    out = harness("n", "set", "0", "pregnant", "1", "chooser", "0", "s")
    assert "Ann is pregnant. Ann stays pregnant, and the baby is born as before." in boxes(out)[0]
    out = harness("y", "gender", "fail", "chooser", "0", "so", "dump", "0")
    assert "GENDER change slot 0 refused" in out and dump(out)["sex"] == 0
    assert any("The look could not be kept" in x and "Nothing was changed." in x for x in boxes(out))


def test_reset_to_original_uses_vvs_words_and_asks_before_the_sex(harness):
    # not known: VV's words, nothing changed
    out = harness("", "chooser", "0", "ro", "dump", "0")
    assert "BOX [Villager Upgrades] Original look not known. Nothing was changed." in out
    assert results(out) == [NO_CHANGE] and dump(out)["head"] == 3
    # known, the same sex: no question; OK keeps it like any change (the genetics warning, the price)
    out = harness("y", "money", "5000", "orig", "0", "10", "11", "chooser", "0", "ro", "dump", "0")
    assert not any("[Reset to original]" in x for x in out) and not any(x.startswith("GENDER") for x in out)
    assert results(out) == [OK] and (dump(out)["head"], dump(out)["body"], dump(out)["money"]) == (10, 11, 0)
    # known, the other sex: asked first; No changes nothing at all
    out = harness("n", "money", "5000", "orig", "1", "10", "11", "chooser", "0", "ro", "dump", "0")
    box, unchanged = boxes(out)                 # the question, then OK's own "unchanged" notice
    assert unchanged == "BOX [Villager Upgrades] The appearance is unchanged. No money has been deducted."
    assert box.startswith("BOX [Reset to original] Reset Ann to their original look?||Their original sex is female, "
                          "so the sex is changed back at once.")
    assert results(out) == [NO_CHANGE] and (dump(out)["head"], dump(out)["sex"]) == (3, 0)
    # Yes: the sex at once, the rest by OK
    out = harness("yy", "money", "5000", "orig", "1", "10", "11", "chooser", "0", "ro", "dump", "0")
    assert "GENDER change slot 0" in out and results(out) == [OK]
    d = dump(out)
    assert (d["sex"], d["head"], d["body"], d["money"]) == (1, 10, 11, 0)


def test_the_head_look_random_is_vvs(harness):
    """VV's Random in the Head look group (id 3505): Young or Old, the other one when it is one of them."""
    out = harness("", "money", "5000", "chooser", "0", "Ro")
    assert "HEADLOOK slot 0 look 1" in out and results(out) == [OK]                     # Auto: rolled (here Young)
    out = harness("", "money", "5000", "headlook", "1", "chooser", "0", "Ro")
    assert "HEADLOOK slot 0 look 2" in out                                              # Young -> Old
    out = harness("", "money", "5000", "headlook", "2", "chooser", "0", "Ro")
    assert "HEADLOOK slot 0 look 1" in out                                              # Old -> Young
    out = harness("", "money", "5000", "headlook", "none", "chooser", "0", "Ro")
    assert results(out) == [NO_CHANGE] and not any(x.startswith("HEADLOOK") for x in out)


def test_the_chooser_matches_vv():
    code = _c(SOURCE)
    chooser = SOURCE[SOURCE.index("static void ShowChooser("):]
    chooser = chooser[:chooser.index("DialogBoxIndirectParamW")]
    # Random (3505) sits in the Head look group (16..314, 140..166) and rolls the head look; Randomize keeps head, body
    assert re.search(r"t\.Item\(BUTTON, BS_PUSHBUTTON \| WS_TABSTOP \| WS_GROUP, 248, 149, 58, 13, ID_CA_RANDOM, "
                     r'TRW\(L"Random"\)\);', chooser)
    assert chooser.count("ID_CA_RANDOM,") == 1
    assert "case ID_CA_RANDOM: c->pick.RandomLook(GetTickCount()); break;" in code
    assert "EnableWindow(GetDlgItem(dlg, ID_CA_RANDOM), c->pick.now.headLook >= 0);" in code
    # Change sex is no longer OK's: no sex in the picker's OK, no "sex" in the price note
    commit = code[code.index("static int CommitLook("):code.index("struct Picker {")]
    assert "B200Gender_ChangeSex" not in SOURCE[SOURCE.index("static int CommitLook("):SOURCE.index("struct Picker {")]
    assert "want.sex" not in commit and "ToggleSex" not in code
    assert "case ID_CA_SEX: ChangeSexNow(dlg, c->pick); break;" in code
    assert "case ID_CA_ORIGINAL: ResetToOriginal(dlg, c->pick); break;" in code
    assert 'L"OK pays %s when the head, body or head look changes. Gender presentation and skin "' in SOURCE
    assert "No original look is kept" not in SOURCE and 'TRW(L"Original look not known. Nothing was changed.")' in SOURCE
    # the price question before the chooser, then back to the Upgrades window after every row (VV's detail loop)
    on = code[code.index("static int __cdecl OnUpgradeMe("):]
    on = on[:on.index("\n}\n")]
    assert "for (;;) {" in on and "const int row = ShowUpgrades(owner);" in on
    assert "if (AppearanceAsked(owner, slot)) ShowChooser(owner, slot);" in on
    assert "if (!Living(Villager(slot))) return 0;" in on


def test_the_change_sex_words_are_the_story_pages_and_translatable():
    import json
    story = (RUNTIME / "native" / "b200story" / "story_looks.inc").read_text(encoding="utf-8")
    shared = ("Change %s's sex to %s?", "Babies follow the game's own rule", "These stay as they are: the name",
              "The patcher's own records follow %s", "Reset %s to their original look?",
              "The look could not be kept: the patcher's file")
    for words in shared:
        assert words in story and words in SOURCE, words
    rows = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))["literals"]
    english = {r["english"] for r in rows}
    for text in ("Original look not known. Nothing was changed.",
                 "It is done at once, not by OK or Cancel, and Undo changes does not undo it. Press Change sex again "
                 "to change it back.",
                 "Their original sex is %s, so the sex is changed back at once. The rest of the original look shows "
                 "here, and OK keeps it."):
        assert text in english, text
    assert "No original look is kept for this family member yet." not in english
    fr = (ROOT / "translations" / "fr.tsv").read_text(encoding="utf-8-sig")
    assert "\tOriginal look not known. Nothing was changed.\t" in fr
    assert "\tNo original look is kept for this family member yet.\t" not in fr


# ===================================================================== Choose Time Skip Amount (area 1 spec)
def test_choose_time_skip_amount_is_an_upgrade_me_row(harness):
    """The owner (2026-12-11): Choose Time Skip Amount goes in Upgrade Me!, priced in money (not the Story page), and
    stays on Time Controls. The row is Time Controls' own purchase: its label from B200Time_TimeSkipPrice (the same words
    as Time Controls' button), its Buy is B200Time_ChooseTimeSkip (which asks, refuses, logs and starts); nothing is
    paid or logged here."""
    def label(*setup):
        return [x[6:] for x in harness("", *setup, "skiplabel") if x.startswith("LABEL ")]
    assert label("timeskip", "2000", "0") == ["Choose Time Skip Amount ($2,000)..."]
    assert label("timeskip", "0", "0") == ["Choose Time Skip Amount (free)..."]
    assert label("timeskip", "-1", "0") == ["Choose Time Skip Amount (unavailable)..."]
    assert label("timeskip", "-2", "0") == ["Choose Time Skip Amount..."]      # no Time Controls: grayed out
    for result in ("1", "0"):
        out = harness("", "money", "5000", "timeskip", "2000", result, "skip", "dump", "0")
        assert f"TIMESKIP owner 0 result {result}" in out and results(out) == [int(result)]
        assert dump(out)["spends"] == 0 and not any(x.startswith(("LOG", "BOX")) for x in out)


def test_the_time_skip_row_is_in_the_upgrades_window_only():
    code = _c(SOURCE)
    assert "EnableWindow(GetDlgItem(dlg, ROW_TIME_SKIP), (int)lp >= -1);" in code          # grayed out: no Time Controls
    assert "UpgradesProc, (LPARAM)skipPrice);" in code
    assert "if (id == IDCANCEL || id == ROW_STORE || id == ROW_TIME_SKIP) { EndDialog(dlg, id); return TRUE; }" in code
    on = code[code.index("static int __cdecl OnUpgradeMe("):]
    assert "if (row == ROW_TIME_SKIP) {\n            if (BuyTimeSkip(owner)) return 0;" in on[:on.index("\n}\n")]
    assert 'Export(L"vf2time_b200.dll", "B200Time_TimeSkipPrice")' in SOURCE
    assert 'Export(L"vf2time_b200.dll", "B200Time_ChooseTimeSkip")' in SOURCE
    # never on the Story / Cheat Upgrades page (the owner's placement, 2026-12-11)
    story = (RUNTIME / "native" / "b200story" / "b200story.cpp").read_text(encoding="utf-8")
    assert "Time Skip" not in story and "B200Time_" not in story
    # the same words as Time Controls' own button
    time_src = (RUNTIME / "native" / "b200time" / "b200time_time.inc").read_text(encoding="utf-8")
    for words in ('TRW(L"Choose Time Skip Amount (free)...")', 'TRW(L"Choose Time Skip Amount (%s)...")'):
        assert words in time_src and words in SOURCE, words


# ===================================================================== Head Look's own code over a fake family
HEADLOOK_TEST = r"""
// The stubs as the game reaches them: the villager in the register the stock compare uses, a jmp into the stub, then
// what the game does with the flags (setl: the young head).
static int gAfterLess, gAfterEax;
static unsigned gSavedEsp;
static __declspec(align(16)) float gXmmIn[4] = { 1.5f, 2.5f, 3.5f, 4.5f };
static __declspec(align(16)) float gXmmOut[4];
static __declspec(naked) void AfterStub() {
    __asm {
        setl cl
        movzx ecx, cl
        mov gAfterLess, ecx
        mov gAfterEax, eax
        movups gXmmOut, xmm0
        mov esp, gSavedEsp
        ret
    }
}
static __declspec(naked) void TrampDv() { __asm { mov gSavedEsp, esp } __asm { jmp StubDrawVillager } }
static __declspec(naked) void TrampDetail() { __asm { mov gSavedEsp, esp } __asm { jmp StubDetail } }
static __declspec(naked) void TrampEvent() { __asm { mov gSavedEsp, esp } __asm { jmp StubEvent } }
static int RunStub(int which, unsigned char *v) {
    gResume[0] = gResume[1] = gResume[2] = (unsigned)AfterStub;
    __asm {
        pushad
        movups xmm0, gXmmIn
        mov edx, v
        mov eax, 1234
        cmp which, 0
        je dv
        cmp which, 1
        je det
        mov ebx, edx
        call TrampEvent
        jmp done
    det:
        mov esi, edx
        call TrampDetail
        jmp done
    dv:
        xor ebx, ebx
        mov esi, edx
        sub esi, HL_DV_VILLAGER_DISP
        call TrampDv
    done:
        popad
    }
    return gAfterLess;
}
// Every draw sees the head `young` (1) or old (0), every register and xmm0 as they were.
static bool StubsDraw(unsigned char *v, int young) {
    for (int k = 0; k < 3; ++k) {
        gXmmOut[0] = 0;
        if (RunStub(k, v) != young || gAfterEax != 1234) return false;
        if (memcmp(gXmmIn, gXmmOut, sizeof(gXmmIn))) return false;
    }
    return true;
}
int main(int, char **argv) {
    Setup(argv[1]);
    Family("Ann");
    gInstalled = true;
    Person(0, "Ann", 1, 3, 4);
    Person(1, "Bob", 0, 7, 8);
    SetPeep(1, "Bob", 1, 0, 7, 8);
    *(int *)(Vill(0) + LOOKS_VILLAGER_AGE) = 1000;               // 50: the old head
    *(int *)(Vill(1) + LOOKS_VILLAGER_AGE) = 400;                // 20: the young head
    Observe();
    CHECK(gStore.count == 0);                                    // nobody gets an entry by being seen
    CHECK(B200HeadLook_Get(0) == 0 && B200HeadLook_Get(1) == 0);
    CHECK(StubsDraw(Vill(0), 0) && StubsDraw(Vill(1), 1));      // Auto: the game's own rule
    CHECK(B200HeadLook_Set(0, 1) == 1 && B200HeadLook_Get(0) == 1);
    CHECK(StubsDraw(Vill(0), 1) && *(int *)(Vill(0) + LOOKS_VILLAGER_AGE) == 1000);   // Young; the age stays
    CHECK(B200HeadLook_Set(1, 2) == 1 && StubsDraw(Vill(1), 0));                      // Old
    CHECK(!strcmp(FileText("Head Look", ".dat"),
                  "VFP HEAD LOOK 1\r\nGame: VF2\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\nP 0 416E6E 1 L 1 3 4\r\nP 1 426F62 2 L 0 7 8\r\n"));
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Zed");              // a newcomer in the slot is never drawn with it
    Observe();
    CHECK(DrawnAge(Vill(0)) == 1000 && StubsDraw(Vill(0), 0) && B200HeadLook_Get(0) == 0);
    SetName(Vill(0) + LOOKS_VILLAGER_NAME, "Ann");
    Observe();
    CHECK(B200HeadLook_Get(0) == 1);                             // Ann back with her last-seen look: her entry
    CHECK(B200HeadLook_Set(0, 2) == 1 && B200HeadLook_Set(0, 0) == 1 && StubsDraw(Vill(0), 0));   // Auto again
    CHECK(B200HeadLook_Set(0, 3) == -1 && B200HeadLook_Set(9, 1) == -1);
    // the file cannot be written: nothing is changed
    char path[MAX_PATH + 80];
    DataPath(1, "Head Look", ".dat", path, sizeof(path));
    HANDLE lock = CreateFileA(path, GENERIC_READ, 0, 0, OPEN_EXISTING, 0, 0);
    CHECK(lock != INVALID_HANDLE_VALUE);
    CHECK(B200HeadLook_Set(1, 1) == 0 && B200HeadLook_Get(1) == 2 && StubsDraw(Vill(1), 0));
    CloseHandle(lock);
    // a rename on the Details screen keeps the look
    BeforeRename(Vill(1));
    SetName(Vill(1) + LOOKS_VILLAGER_NAME, "Bob Lee");
    SetName(PeepAt(1), "Bob Lee");
    Observe();
    CHECK(B200HeadLook_Get(1) == 2 && StubsDraw(Vill(1), 0));
    printf("headlook: ok\n");
    return 0;
}
"""


def test_head_look_keeps_follows_and_draws(tmp_path):
    import test_b200_looks as looks
    source = looks.FAKE + HEADLOOK_TEST
    saves = looks._run(tmp_path, source, RUNTIME / "native" / "b200headlook" / "b200headlook.cpp", "headlook",
                       "headlook: ok")
    data = saves / "Virtual Families 2 Patcher" / "Save 1" / "Data"
    assert sorted(p.name for p in data.iterdir()) == ["Head Look"]


def test_a_row_that_would_change_nothing_stays_clickable_with_vvs_words():
    """The owner (2026-12-13, upgrade-menu batch A #18): rows that would change nothing stay clickable, as VV's
    (data/upgrade_menu_parity_contract.json: VV2's and VV4's Details rows "remain visible and clickable; checkmarks are
    informational and no-op outcomes remain action-specific"). No Buy button is ever grayed; a click on a row that would
    change nothing says so in VV's words (vv2_origins_icons.c ShowVV2UpgradeResult: "This villager is already full of
    youth. No tech points have been deducted.", with money for tech points and family member for villager) and charges
    nothing. Only the time skip, when it cannot run, is grayed (VV: unavailable rows are disabled)."""
    src = SOURCE.replace("\r\n", "\n")
    proc = src.split("static INT_PTR CALLBACK UpgradesProc(", 1)[1].split("\n}\n", 1)[0]
    build = src.split("static int ShowUpgrades(", 1)[1].split("\n}\n", 1)[0]
    assert re.findall(r"EnableWindow\(GetDlgItem\(dlg, (\w+)\)", proc) == ["ROW_TIME_SKIP"]
    assert "WS_DISABLED" not in build
    # only the check badge over a row's picture comes and goes, never a button
    assert all(what.endswith("+ ID_UP_CHECK") for what in re.findall(r"ShowWindow\(GetDlgItem\(dlg, ([^)]*)\)", proc))
    assert proc.count("ShowWindow") == proc.count("ShowWindow(GetDlgItem(dlg, ")
    assert "t.Item(BUTTON, BS_PUSHBUTTON | WS_TABSTOP, 240, y + 1, 55, 18, kRows[i], TRW(L\"Buy\"));" in build
    for words in ("This family member is already full of youth. No money has been deducted.",
                  "This family member already likes Running. No money has been deducted.",
                  "No changes were needed. No money has been deducted.",
                  "The appearance is unchanged. No money has been deducted."):
        assert f'TRW(L"{words}")' in src
