"""The eleven 0.1x-10x Difficulty Sliders (src/vf2_difficulty_sliders.py).

Layers (nothing here starts the game; there is no live test):

* always: the table (keys, labels, the owner's Owner's Defaults numbers), the numbers (clamping, rounding, typing,
  the track), the arithmetic the executable's hooks use (exact averages and odds over every own-number), the
  stacking with the price cheats, the hooks' source (one GetRandom per roll, none added, 1x gives the game's value
  back), the patcher (a slider record writes the chosen word; reconfiguring accepts any written word), the bundle
  exporter's rows and the GUI's settings file and apply namespace;
* with the desktop object files (work/desktop_obj_files in the main clone, or VF2_DESKTOP_OBJ_DIR): the generator's
  patch_difficulty_sliders finds every call site and changes NO byte of any section's code, only relocation
  targets;
* with Visual Studio (VF2_VCVARS32): the hooks themselves are compiled (/W4 /WX) into a harness with stand-ins for
  the game's classes; GetRandom is counted (exactly one call per hooked roll, at every multiplier), every hook at 1x
  gives back exactly the game's value, and the C arithmetic equals this module's mirror.
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import vf2_difficulty_sliders as ds  # noqa: E402
import offline_vf2_patcher as patcher  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or (ROOT / "work" / "desktop_obj_files"))


# ===================================================================== the table
def test_eleven_sliders_with_the_owners_numbers():
    assert [s.key for s in ds.SLIDERS] == [
        "prices", "sickness", "food_eaten", "career_progress", "salary", "interest_rate", "food_gain", "age_speed",
        "skill_success", "event_frequency", "collectible_frequency"]
    assert [s.index for s in ds.SLIDERS] == list(range(11))
    # the owner, 2026-11-29: Prices 2x, Sickness 2x, Food eaten 2x, Career 1x, Salary 0.5x, Interest 1% (a whole
    # percent, the coordinator's decision to match VF1), Food gained 1x, Age 1x, Skill 1x; 2026-12-03: Event and
    # Collectible Frequency split in two, Events 4x and Collectibles 1x (the Virtual Villagers patcher's More Frequent
    # Island Events and Collectible and Mushroom Frequency in its Owner's Defaults)
    assert {s.key: s.owners_default for s in ds.SLIDERS} == {
        "prices": 20, "sickness": 20, "food_eaten": 20, "career_progress": 10, "salary": 5, "interest_rate": 1,
        "food_gain": 10, "age_speed": 10, "skill_success": 10, "event_frequency": 40, "collectible_frequency": 10}
    # the keys and labels of the Virtual Families 1 patcher (its PR #106)
    assert [s.settings_key for s in ds.SLIDERS] == [
        "prices_multiplier", "sickness_multiplier", "food_eaten_multiplier", "career_progress_multiplier",
        "salary_multiplier", "interest_rate_percent", "food_gain_multiplier", "age_speed_multiplier",
        "skill_success_multiplier", "event_frequency_multiplier", "collectible_frequency_multiplier"]
    assert [s.label for s in ds.SLIDERS] == [
        "0.1-10x Prices", "0.1-10x Sickness Speed", "0.1-10x Food Eaten", "0.1-10x Career Progress Speed",
        "0.1-10x Salary Payouts", "1-11% Bank Interest Rate", "0.1-10x Food Gained per Food Source",
        "0.1-10x Age Timer Speed", "0.1-10x Skill/Career Practice Success", "0.1-10x Event Frequency",
        "0.1-10x Collectible Frequency"]
    assert [s.cli_option for s in ds.SLIDERS][5] == "--interest-rate-percent"
    assert all(s.setting_id == s.key + "_slider" for s in ds.SLIDERS if not s.percent)
    assert ds.SLIDER_BY_KEY["interest_rate"].setting_id == "bank_interest_rate"
    assert len({s.label for s in ds.SLIDERS}) == 11
    assert ds.SECTION == ".vf2sldr" and len(ds.SECTION) <= 8


def test_the_section_default_is_eleven_words_of_1x():
    assert ds.section_bytes() == b"\x0a\x00\x00\x00" * 11
    assert ds.section_bytes({0: 20, 4: 5})[:4] == b"\x14\x00\x00\x00"
    assert ds.section_bytes({0: 20, 4: 5})[16:20] == b"\x05\x00\x00\x00"
    with pytest.raises(ValueError):
        ds.word_bytes(0)
    with pytest.raises(ValueError):
        ds.word_bytes(101)
    assert ds.word_is_valid(ds.word_bytes(1)) and ds.word_is_valid(ds.word_bytes(100))
    assert not ds.word_is_valid(b"\x00\x00\x00\x00") and not ds.word_is_valid(b"\x65\x00\x00\x00")


# ===================================================================== the numbers
def test_clamping_and_rounding():
    assert ds.clamp(0) == 0.1 and ds.clamp(-5) == 0.1 and ds.clamp(500) == 10
    assert ds.clamp(2) == 2 and ds.clamp(0.5) == 0.5 and ds.clamp(1.04) == 1 and ds.clamp(1.06) == 1.1
    assert ds.clamp(float("inf")) == 10 and ds.clamp(float("-inf")) == 0.1
    for bad in (True, "2", None, float("nan")):
        assert ds.clamp(bad) is None
    assert ds.text_of(2) == "2" and ds.text_of(0.5) == "0.5" and ds.text_of(10) == "10"
    assert ds.label_of(0.5) == "-2" and ds.label_of(0.1) == "-10" and ds.label_of(2) == "2" and ds.label_of(1) == "1"


def test_the_number_box():
    assert ds.parse_typed("2") == 2 and ds.parse_typed("2x") == 2 and ds.parse_typed(" 1,5 ") == 1.5
    assert ds.parse_typed("-2") == 0.5 and ds.parse_typed("-10") == 0.1 and ds.parse_typed(".5") == 0.5
    assert ds.parse_typed("0") == 1 and ds.parse_typed("-0.5") == 1          # the middle is 1x
    assert ds.parse_typed("99") == 10 and ds.parse_typed("0.04") == 0.1     # kept within 0.1..10
    for bad in ("", "abc", "2..5", "x", "\u0662"):
        assert ds.parse_typed(bad) is None


def test_the_track_is_logarithmic_with_1x_in_the_middle():
    assert ds.track_position(0.1) == 0 and ds.track_position(10) == ds.TRACK_STEPS
    assert ds.track_position(1) == ds.TRACK_STEPS // 2
    assert ds.track_value(ds.TRACK_STEPS // 2) == 1
    for tenths in range(1, 101):
        value = ds.number_of(tenths)
        assert ds.track_value(ds.track_position(value)) == value     # every tenth can be reached


def test_saved_values():
    slider = ds.SLIDER_BY_KEY["prices"]
    group = ds.SETTINGS_GROUP
    assert group == "difficulty_sliders"
    assert ds.saved_value({}, slider) == 1
    assert ds.saved_value({group: {"prices_multiplier": 2}}, slider) == 2
    assert ds.saved_value({group: {"prices_multiplier": 0}}, slider) == 0.1
    assert ds.saved_value({group: {"prices_multiplier": "2"}}, slider) == 1
    assert ds.saved_value({"prices_multiplier": 2}, slider) == 1          # only under "difficulty_sliders"
    assert ds.saved_value(None, slider) == 1
    rate = ds.SLIDER_BY_KEY["interest_rate"]
    assert ds.saved_value({}, rate) == 10                                  # the game's own 10%
    assert ds.saved_value({group: {"interest_rate_percent": 1}}, rate) == 1
    assert ds.saved_value({group: {"interest_rate_percent": 40}}, rate) == 11


def test_the_bank_rate_is_a_whole_percent_from_1_to_11():
    rate = ds.SLIDER_BY_KEY["interest_rate"]
    assert rate.percent and rate.unit == "%" and (rate.minimum, rate.maximum) == (1, 11)
    assert rate.word(1) == 1 and rate.word(11) == 11 and rate.word(10) == 10
    for bad in (0, 12, 1.5, True, "1", float("nan")):
        assert rate.word(bad) is None
    assert rate.clamp(0) == 1 and rate.clamp(99) == 11 and rate.clamp(2.6) == 3
    assert rate.parse("3%") == 3 and rate.parse(" 7 ") == 7 and rate.parse("x") is None and rate.parse("50") == 11
    assert rate.label_for(1) == "1%" and rate.default_number == 10
    # the multipliers keep their own ranges
    prices = ds.SLIDER_BY_KEY["prices"]
    assert prices.word(2) == 20 and prices.word(0.05) is None and prices.word(11) is None


# ===================================================================== the arithmetic
@pytest.mark.parametrize("tenths", [1, 3, 5, 10, 15, 20, 37, 100])
def test_scale_is_exact_on_average_and_never_negative(tenths):
    for x in (0, 1, 2, 3, 7, 60, 150, 500, 0x7FFFFFFF):
        results = [ds.scale(x, tenths, u) for u in range(10)]
        assert all(r >= 0 for r in results)
        if x * tenths // 10 + 1 <= 0x7FFFFFFF:
            assert sum(results) == x * tenths        # x times N on average, exactly
        assert max(results) - min(results) <= 1
    assert ds.scale(0x7FFFFFFF, 100, 9) == 0x7FFFFFFF
    assert ds.scale_signed(-3, 20, 0) == -6 and ds.scale_signed(-3, 5, 0) in (-1, -2)


def test_prices_round_and_never_become_free():
    assert ds.scale_round(10, 20) == 20 and ds.scale_round(5, 5) == 3 and ds.scale_round(1, 1) == 1
    assert ds.scale_round(0, 20) == 0 and ds.scale_round(-4, 20) == -4         # free stays free
    assert all(ds.scale_round(x, t) >= 1 for x in range(1, 50) for t in range(1, 101))
    assert ds.scale_round(0x7FFFFFFF, 100) == 0x7FFFFFFF


def test_prices_stack_with_the_price_cheats():
    """The executable applies the cheat multiplier first, then the slider (VF2ApplyPriceMultiplier)."""
    text = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    body = text.split('extern "C" int __cdecl VF2ApplyPriceMultiplier(int price) {{', 1)[1].split("\n}}", 1)[0]
    assert body.index("multiplier = 100") < body.index("return VF2SliderScalePrice(price);")
    assert "if (!kVF2EnableB150CheatUpgrades) return price;" not in body       # the slider works without cheats
    cheat = 5
    assert ds.scale_round(100 * cheat, 20) == 1000                              # 5x cheat, then 2x slider


@pytest.mark.parametrize("tenths", [1, 2, 5, 10, 20, 33, 100])
def test_roll_low_multiplies_the_chance_exactly(tenths):
    """Counted over every raw roll and every own-number: the test passes tenths/10 times as often (capped)."""
    for limit, threshold in ((1000, 10), (160, 90), (6600, 3), (100, 50)):
        passing = sum(1 for r in range(limit) for u in range(10) if ds.roll_low(r, tenths, u) < threshold)
        assert passing == min(threshold * tenths, limit * 10)


@pytest.mark.parametrize("tenths", [1, 3, 7, 10, 20, 100])
def test_event_interval_divides_on_average(tenths):
    results = [ds.interval(3600, tenths, u) for u in range(tenths)]
    assert sum(results) == 3600 * 10
    assert min(results) >= 1
    assert ds.interval(3600, 20, 0) == 1800 and ds.interval(3600, 1, 0) == 36000


def test_career_delta_is_advance_careers_formula():
    # (4 x tech + 20) / (level + 1) x 7 / 3 / 2 / 1 / 0 (spec section 7)
    assert ds.career_progress_delta(0, 2, 1) == (28 // 1) * 7
    assert ds.career_progress_delta(1, 2, 2) == (28 // 2) * 3
    assert ds.career_progress_delta(2, 5, 3) == (40 // 3) * 2
    assert ds.career_progress_delta(4, 5, 3) == 40 // 5
    assert ds.career_progress_delta(7, 5, 3) == 0
    assert ds.career_progress_delta(0, 9, 0) == 24 * 7                          # no career: room tech counts 1


# ===================================================================== the hooks' source
def hooks() -> str:
    return ds.hooks_cpp()


def test_every_hooked_roll_draws_the_games_random_once_and_nothing_else_does():
    import re
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", hooks(), flags=re.S)       # code only
    assert "rand(" not in text.replace("GetRandom(", "") and "srand" not in text
    assert text.count("ldwGameState::GetRandom(") == 3
    for name in ("VF2SliderSicknessRoll", "VF2SliderCareerSuccessRoll", "VF2SliderCollectibleRoll"):
        body = text.split(f"int __cdecl {name}(int limit) {{", 1)[1].split("\n}", 1)[0]
        assert body.count("ldwGameState::GetRandom(limit)") == 1
        assert body.index("GetRandom") < body.index("t == VF2S_ONE ? roll")     # drawn before 1x decides


def test_every_hook_symbol_is_defined_by_the_hooks():
    text = hooks()
    for symbol in ds.HOOK_SYMBOLS.values():
        name = symbol.lstrip("_@").split("@")[0]
        assert f" {name}(" in text, symbol
    assert '#pragma section(".vf2sldr", read, write)' in text
    assert "gVF2SliderTenths[11] = {10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10}" in text
    assert "__VF2_SLIDER" not in text
    # the Doublers' words: their own section, found by vf2upgrades_b200.dll by its name and magic
    assert '#pragma section(".vf2dbl", read, write)' in text
    assert "gVF2Doublers[4] = {0x4c424456u, 0x1u, 0x0u, 0x0u}" in text and "__VF2_DOUBLERS" not in text
    assert ds.HOOK_SYMBOLS["food_source"] == "@VF2DoublerFoodSourceAdjust@12"
    assert (ds.DOUBLERS_SECTION, ds.DOUBLERS_MAGIC, ds.DOUBLER_MONEY_BIT, ds.DOUBLER_FOOD_BIT) == (
        ".vf2dbl", 0x4C424456, 1, 2)


# ===================================================================== the generator's sites
@pytest.mark.skipif(not OBJ_DIR.is_dir(), reason="the desktop object files are only in the main clone")
def test_the_generator_retargets_calls_and_writes_no_code_byte():
    import patch_mobile_furniture_pack as gen
    from coff_patch import CoffObject

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for path in OBJ_DIR.glob("*.obj"):
            shutil.copy2(path, tmp / path.name)
        before = {path.name: CoffObject(path) for path in tmp.glob("*.obj")}
        old = gen.PATCHED
        gen.PATCHED = tmp
        try:
            manifest = {}
            gen.patch_difficulty_sliders(manifest)
        finally:
            gen.PATCHED = old
        contract = manifest["DifficultySliders"]
        parts = [site["slider"] for site in contract["call_sites"]]
        assert sorted(parts) == sorted(["sickness", "salary", "food_eaten", "food_eaten", "age_speed", "food_eaten",
                                        "salary", "skill_success", "collectibles", "events", "events", "events"])
        assert len(contract["advance_career_calls"]) == 9
        assert len(contract["update_interest_calls"]) == 28 and len(contract["bank_window_calls"]) == 2
        # the Food Doubler: the grocery bag's one CFoodStore::Adjust call (push edi; mov ecx, FoodStore; call;
        # cmp dword ptr [...]), as in the vanilla executable at 0x442BF6
        assert len(manifest["Doublers"]["food"]) == 1 and manifest["Doublers"]["section"] == ".vf2dbl"
        assert contract["runtime_words"]["source_section"] == ".vf2sldr"
        assert [row["owners_default_tenths"] for row in contract["sliders"]] == [s.owners_default for s in ds.SLIDERS]
        changed_relocs = 0
        for name, old_obj in before.items():
            new_obj = CoffObject(tmp / name)
            for old_sec, new_sec in zip(old_obj.sections, new_obj.sections):
                assert old_sec.raw_size == new_sec.raw_size, name
                if old_sec.raw_ptr == 0:
                    continue                            # no file data (.bss)
                old_code = bytes(old_obj.buf[old_sec.raw_ptr:old_sec.raw_ptr + old_sec.raw_size])
                new_code = bytes(new_obj.buf[new_sec.raw_ptr:new_sec.raw_ptr + new_sec.raw_size])
                assert old_code == new_code, f"{name} {old_sec.name}: a code byte changed"
                for i in range(old_sec.nreloc):
                    a = struct.unpack_from("<IIH", old_obj.buf, old_sec.reloc_ptr + i * 10)
                    b = struct.unpack_from("<IIH", new_obj.buf, new_sec.reloc_ptr + i * 10)
                    assert a[0] == b[0] and a[2] == b[2]
                    if a[1] != b[1]:
                        changed_relocs += 1
                        assert new_obj.symbol_by_index[b[1]].name in ds.HOOK_SYMBOLS.values()
        assert changed_relocs == 12 + 9 + 28 + 2 + 1             # and the Food Doubler's grocery bag


def test_the_generator_runs_the_sliders_before_the_goal_wrappers():
    text = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    main = text.split("\ndef main():", 1)[1]
    assert main.index("patch_difficulty_sliders(manifest)") < main.index("patch_maximum_resource_achievement_callsites(manifest)")
    assert main.index("patch_scrolling_store_scene(manifest)") < main.index("patch_difficulty_sliders(manifest)")
    assert "foodStore->Adjust(VF2SliderScaleFoodGain(amount));" in text
    assert 'special_upgrade_helper_cpp += "\\n" + difficulty_sliders.hooks_cpp()' in text


# ===================================================================== the patcher
def _record(slider, sha, offset):
    return {"file_path": "Game.exe", "requires": ["core_executable", slider.setting_id],
            "note": "slider", "slider": {"setting": slider.setting_id, "index": slider.index,
                                         "encoding": "u32le_percent" if slider.percent else "u32le_tenths",
                                         "minimum": slider.minimum, "maximum": slider.maximum, "default": 10},
            "variants": [{"asset_sha256": sha, "offset": hex(offset), "expected_asset_bytes": "0A000000",
                          "replacement_bytes": "0A000000"}]}


def _settings():
    return {s.setting_id: patcher.PatchSetting(s.setting_id, s.label, "", False, "optional", slider_key=s.key)
            for s in ds.SLIDERS} | {"core_executable": patcher.PatchSetting("core_executable", "core", "", True)}


def test_a_slider_record_writes_the_chosen_word(tmp_path):
    import hashlib
    data = b"MZ" + b"\x00" * 0x30 + ds.section_bytes()
    exe = tmp_path / "payload.exe"
    exe.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    base = 0x32
    manifest = {"post_asset_patches": [_record(s, sha, base + 4 * s.index) for s in ds.SLIDERS]}
    enabled = {"core_executable", "prices_slider", "salary_slider", "bank_interest_rate"}
    patches = patcher.manifest_post_asset_patches(manifest, _settings(), enabled)
    assert [p.slider_setting for p in patches] == ["prices_slider", "salary_slider", "bank_interest_rate"]
    args = Namespace(slider_values={"prices_slider": 2, "salary_slider": 0.5, "bank_interest_rate": 1},
                     progress_callback=None)
    checks = patcher.verify_post_asset_patches(
        tmp_path, patches, [{"output_file_path": "Game.exe", "file_path": "Game.exe", "source_sha256": sha,
                             "source_path": "payload.exe", "index": 0}], args, [])
    assert [c["replacement"] for c in checks] == [b"\x14\x00\x00\x00", b"\x05\x00\x00\x00", b"\x01\x00\x00\x00"]
    assert patcher.slider_choices_report(args, enabled) == {
        "prices_multiplier": "2", "salary_multiplier": "0.5", "interest_rate_percent": "1"}
    # a number outside 0.1..10 writes nothing
    with pytest.raises(patcher.PatchError):
        patcher.verify_post_asset_patches(
            tmp_path, patches, [{"output_file_path": "Game.exe", "file_path": "Game.exe", "source_sha256": sha,
                                 "source_path": "payload.exe", "index": 0}],
            Namespace(slider_values={"prices_slider": 11}, progress_callback=None), [])
    # no number given: 1x
    assert patcher.slider_tenths_for(Namespace(), "prices_slider") == 10


def test_a_slider_record_that_is_not_known_is_refused():
    record = _record(ds.SLIDERS[0], "0" * 64, 0x40)
    record["slider"]["index"] = 3
    with pytest.raises(patcher.PatchError):
        patcher.manifest_post_asset_patches({"post_asset_patches": [record]}, _settings(),
                                            {"core_executable", "prices_slider"})
    record = _record(ds.SLIDERS[0], "0" * 64, 0x40)
    record["variants"][0]["expected_asset_bytes"] = "14000000"
    record["variants"][0]["replacement_bytes"] = "14000000"
    with pytest.raises(patcher.PatchError):
        patcher.manifest_post_asset_patches({"post_asset_patches": [record]}, _settings(),
                                            {"core_executable", "prices_slider"})


def test_reconfiguring_accepts_any_written_word_and_nothing_else():
    sha = "a" * 64
    raw = [_record(ds.SLIDERS[0], sha, 0x10)]
    ranges = patcher._post_asset_ranges_for_payload(raw, patcher.canonical_rel_path_key("Game.exe"), sha)
    assert ranges == [(0x10, b"\x0a\x00\x00\x00", None)]
    sections = {".vf2sldr": (0x10, 0x28)}
    current = bytearray(b"\x00" * 0x10 + ds.section_bytes({0: 20}))
    normalized = patcher._normalize_rebased_post_ranges(bytes(current), sections, sections, ranges)
    assert bytes(normalized[0x10:0x14]) == b"\x0a\x00\x00\x00"
    current[0x10:0x14] = b"\x00\x00\x00\x00"
    assert patcher._normalize_rebased_post_ranges(bytes(current), sections, sections, ranges) is None


def test_the_command_line_takes_each_multiplier():
    args = patcher.build_parser().parse_args(["apply", "--manifest", "m.json", "--prices-multiplier", "2",
                                              "--interest-rate-percent", "1", "--event-frequency-multiplier", "3.5"])
    assert patcher.slider_tenths_for(args, "prices_slider") == 20
    assert patcher.slider_tenths_for(args, "bank_interest_rate") == 1
    assert patcher.slider_tenths_for(args, "event_frequency_slider") == 35
    assert patcher.slider_tenths_for(args, "age_speed_slider") == 10
    for bad in ("0.5", "12", "0"):
        bad_args = patcher.build_parser().parse_args(["apply", "--manifest", "m.json", "--interest-rate-percent", bad])
        with pytest.raises(patcher.PatchError):
            patcher.slider_tenths_for(bad_args, "bank_interest_rate")


def test_a_manifest_setting_carries_its_slider():
    rows = [{"id": "prices_slider", "label": "0.1-10x Prices", "slider": {"key": "prices"}}]
    assert patcher.manifest_settings({"settings": rows})["prices_slider"].slider_key == "prices"
    with pytest.raises(patcher.PatchError):
        patcher.manifest_settings({"settings": [{"id": "prices_slider", "slider": {"key": "salary"}}]})


# ===================================================================== the exporter
def test_the_bundle_rows_are_off_with_owners_defaults_numbers():
    import export_offline_patch_bundle as exporter
    rows = {row["id"]: row for row in exporter.SETTINGS if "slider" in row}
    assert list(rows) == list(ds.SETTING_IDS)
    for slider in ds.SLIDERS:
        row = rows[slider.setting_id]
        assert row["default"] is False and row["category"] == "optional"
        assert row["slider"]["key"] == slider.key and row["slider"]["default"] == slider.default_number
        assert row["slider"]["owners_default"] == slider.number(slider.owners_default)
        assert row["slider"]["unit"] == slider.unit
        assert "**" in row["description"]                     # its dependency, in bold
    assert set(ds.SETTING_IDS) <= exporter.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert "vf2_difficulty_sliders.py" in exporter.GUI_TOOL_FILES
    assert exporter.difficulty_slider_post_asset_patches([], output_exe_name="x.exe", build_manifest_data={}) == []
    with pytest.raises(ValueError):
        exporter.difficulty_slider_post_asset_patches(
            [], output_exe_name="x.exe", build_manifest_data={"DifficultySliders": {"runtime_words": {}}})


# ===================================================================== the GUI
def test_the_gui_keeps_the_numbers_and_passes_them(tmp_path):
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "patcher_local_settings.json"
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Game", "difficulty_sliders": {"prices_multiplier": 2}}),
                    encoding="utf-8")
    loaded = gui.load_saved_sliders(path)
    assert loaded["prices"] == 2 and loaded["salary"] == 1 and loaded["interest_rate"] == 10
    gui.save_saved_sliders({"prices": 3, "salary": 0.5, "interest_rate": 0, "age_speed": 0}, path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    group = saved["difficulty_sliders"]
    assert group["prices_multiplier"] == 3 and group["salary_multiplier"] == 0.5
    assert group["interest_rate_percent"] == 1 and group["age_speed_multiplier"] == 0.1
    assert saved["vanilla_game_dir"] == "C:/Game"
    gui.save_saved_paths(modded_output_dir="C:/Out", settings_path=path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["difficulty_sliders"]["prices_multiplier"] == 3 and saved["modded_output_dir"] == "C:/Out"
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", settings=_settings(),
                                     selected_settings={"prices_slider"}, slider_values={"prices": 2})
    assert args.slider_values["prices_slider"] == 2 and args.slider_values["salary_slider"] == 1
    assert args.slider_values["bank_interest_rate"] == 10
    assert patcher.slider_tenths_for(args, "prices_slider") == 20
    # As the Virtual Villagers patcher's Select All (the owner, 2026-12-08: "use the same defaults as vv"): every slider
    # but Sickness Speed and Food Eaten (VV's 0.1-10x Sickness and Hungrier Villagers), and the Owner's-Defaults-only
    # rows; Learning Skills Never Fails is ticked (tests/test_difficulty_presets.py)
    assert gui.SELECT_ALL_SLIDER_SETTING_IDS == {"sickness_slider", "food_eaten_slider"}
    assert gui.SELECT_ALL_OFF_SETTING_IDS == (frozenset(ds.SETTING_IDS) - {"sickness_slider", "food_eaten_slider"}) | {
        "skin_tones", "change_sex_and_gender", "content_notes", "content_filters"}
    assert ds.NEVER_FAILS_SETTING_ID not in gui.SELECT_ALL_OFF_SETTING_IDS
    # Enable all Optional Content keeps its rule: no slider, no Never Fails
    assert gui.CATEGORY_SELECT_OFF_SETTING_IDS == frozenset(ds.SETTING_IDS) | {ds.NEVER_FAILS_SETTING_ID}


def test_the_gui_window_presets_and_box(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    try:
        app = gui.VF2PatcherGUI(root)
        rows = [{"id": s.setting_id, "label": s.label, "description": "d", "default": False, "category": "optional",
                 "slider": {"key": s.key}} for s in ds.SLIDERS]
        rows.append({"id": "revive", "label": "Revive", "description": "d", "default": True, "category": "optional"})
        manifest = tmp_path / "manifest.json"
        manifest.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
        app.manifest_var.set(str(manifest))
        app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
        assert app.load_manifest_settings()
        app.select_all_settings()
        # Select All ticks only Sickness Speed and Food Eaten of the sliders (VV's), and changes no number
        assert {s for s in ds.SETTING_IDS if app.setting_vars[s].get()} == {"sickness_slider", "food_eaten_slider"}
        assert app.setting_vars["revive"].get()
        assert app.slider_values == {s.key: s.default_number for s in ds.SLIDERS}
        app.select_owners_default_settings()
        assert all(app.setting_vars[s].get() for s in ds.SETTING_IDS)
        assert app.slider_values == {s.key: s.number(s.owners_default) for s in ds.SLIDERS}
        app.select_all_settings()                                   # the owner's numbers stay
        assert app.slider_values == {s.key: s.number(s.owners_default) for s in ds.SLIDERS}
        saved = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["difficulty_sliders"]
        assert saved["salary_multiplier"] == 0.5 and saved["interest_rate_percent"] == 1 and saved["prices_multiplier"] == 2
        app.setting_vars["prices_slider"].set(True)             # (Select All left it unticked: its window is grayed)
        window = app.open_slider_settings("prices_slider")
        assert "0.1-10x Prices" in window.title()
        assert window._vf2_box.get() == "2"
        window._vf2_box.delete(0, "end")
        window._vf2_box.insert(0, "-2")
        window._vf2_commit()
        assert app.slider_values["prices"] == 0.5
        window._vf2_box.delete(0, "end")
        window._vf2_box.insert(0, "nonsense")
        window._vf2_commit()
        assert app.slider_values["prices"] == 0.5 and window._vf2_box.get() == "-2"
        assert "prices_slider" in app.help_keys
        app.select_default_settings()
        assert not any(app.setting_vars[s].get() for s in ds.SETTING_IDS)
        assert app.slider_values == {s.key: s.default_number for s in ds.SLIDERS}
        window._vf2_close()
        app.setting_vars["bank_interest_rate"].set(True)        # a row's window is grayed while it is unticked
        rate = app.open_slider_settings("bank_interest_rate")
        assert "1-11% Bank Interest Rate" in rate.title() and rate._vf2_box.get() == "10%"
        rate._vf2_box.delete(0, "end")
        rate._vf2_box.insert(0, "1")
        rate._vf2_commit()
        assert app.slider_values["interest_rate"] == 1 and rate._vf2_box.get() == "1%"
        assert int(rate._vf2_scale.cget("to")) == 10
        rate._vf2_close()
    finally:
        root.destroy()


def test_owners_defaults_guide_is_the_owners_text():
    import vf2_how_to_use as guides
    guide = guides.guide("owners_defaults")
    assert guide.warning == ("This setting modifies the game to be generally harder, more expanded and different "
                             "from the vanilla games. AKA: the preferred way the patcher creator likes to play. Not "
                             "recommended for new players!",)
    assert guide.lines[0] == ("Get ready to backup saves and double-collect collectibles a lot. I hope you have a good "
                              "understanding of the game's mechanics. You will need them to survive. -Lorsieab2, the "
                              "Creator of the Patcher")
    for slider in ds.SLIDERS:
        assert slider.setting_id in guides.setting_keys()
        assert guides.control_title(slider.setting_id) == slider.label


# ===================================================================== Event and Collectible Frequency, split in two
def test_event_and_collectible_frequency_are_two_sliders_named_as_the_owner_asked():
    """The owner, 2026-12-03 (both Virtual Families patchers): "0.1-10x Event Frequency" (Random Events, e-mail and
    pop-up; word 9, the old row) and "0.1-10x Collectible Frequency" (collectibles; a new word 10)."""
    event, collectible = ds.EVENT_FREQUENCY, ds.COLLECTIBLE_FREQUENCY
    assert (event.setting_id, event.index, event.label) == ("event_frequency_slider", 9, "0.1-10x Event Frequency")
    assert (collectible.setting_id, collectible.index, collectible.label) == (
        "collectible_frequency_slider", 10, "0.1-10x Collectible Frequency")
    assert "Random Events" in event.meaning and "collectible" not in event.meaning
    assert "collectibles" in collectible.meaning and "Random Events" not in collectible.meaning
    assert (event.number(event.owners_default), collectible.number(collectible.owners_default)) == (4, 1)
    assert ds.SLIDER_COUNT == 11 and not any("Event and Collectible" in s.label for s in ds.SLIDERS)


def test_each_timer_reads_its_own_word():
    """The event check reads word 9 and the collectible roll word 10, and neither reads the other's."""
    text = hooks()
    roll = text.split("extern \"C\" int __cdecl VF2SliderCollectibleRoll(int limit) {", 1)[1].split("\n}", 1)[0]
    timer = text.split("extern \"C\" unsigned int __fastcall VF2SliderEventTimerSeconds(void *gameTime, void *) {",
                       1)[1].split("\n}", 1)[0]
    assert "VF2SliderTenths(10)" in roll and "VF2SliderTenths(9)" not in roll
    assert "VF2SliderTenths(9)" in timer and "VF2SliderTenths(10)" not in timer
    assert ds.HOOK_SYMBOLS["collectibles"] == "_VF2SliderCollectibleRoll"
    assert ds.HOOK_SYMBOLS["events"] == "@VF2SliderEventTimerSeconds@8"


def test_a_settings_file_from_before_the_split_keeps_its_number_for_both(tmp_path):
    """A patcher_local_settings.json written before the split has only event_frequency_multiplier: both sliders take
    it, so nothing changes for that player; saving writes both keys. A file with both keeps each its own."""
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "patcher_local_settings.json"
    path.write_text(json.dumps({"difficulty_sliders": {"prices_multiplier": 2, "event_frequency_multiplier": 3.5}}),
                    encoding="utf-8")
    loaded = gui.load_saved_sliders(path)
    assert loaded["event_frequency"] == 3.5 and loaded["collectible_frequency"] == 3.5 and loaded["prices"] == 2
    gui.save_saved_sliders(loaded, path)
    group = json.loads(path.read_text(encoding="utf-8"))["difficulty_sliders"]
    assert group["event_frequency_multiplier"] == group["collectible_frequency_multiplier"] == 3.5
    path.write_text(json.dumps({"difficulty_sliders": {"event_frequency_multiplier": 3.5,
                                                       "collectible_frequency_multiplier": 0.5}}), encoding="utf-8")
    loaded = gui.load_saved_sliders(path)
    assert loaded["event_frequency"] == 3.5 and loaded["collectible_frequency"] == 0.5
    path.write_text(json.dumps({"difficulty_sliders": {"prices_multiplier": 2}}), encoding="utf-8")
    assert gui.load_saved_sliders(path)["collectible_frequency"] == 1
    path.write_text(json.dumps({"difficulty_sliders": {"event_frequency_multiplier": 50}}), encoding="utf-8")
    assert gui.load_saved_sliders(path)["collectible_frequency"] == 10       # kept in range
    # and the numbers reach both rows' words
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", settings=_settings(),
                                     selected_settings={"event_frequency_slider", "collectible_frequency_slider"},
                                     slider_values=gui.load_saved_sliders(path))
    assert patcher.slider_tenths_for(args, "event_frequency_slider") == 100
    assert patcher.slider_tenths_for(args, "collectible_frequency_slider") == 100


def test_the_command_line_takes_each_frequency_on_its_own():
    args = patcher.build_parser().parse_args(["apply", "--manifest", "m.json", "--event-frequency-multiplier", "4",
                                              "--collectible-frequency-multiplier", "0.5"])
    assert patcher.slider_tenths_for(args, "event_frequency_slider") == 40
    assert patcher.slider_tenths_for(args, "collectible_frequency_slider") == 5


def test_an_executable_with_ten_words_has_no_collectible_record():
    """An executable built before the split has a ten-word .vf2sldr: the bundle exporter refuses it (the matrix must
    be rebuilt), so no Collectible Frequency record could ever write past its section."""
    import export_offline_patch_bundle as exporter
    contract = {"DifficultySliders": {"runtime_words": {"source_section": ds.SECTION, "count": 10,
                                                          "word_bytes": ds.SLOT_BYTES},
                                      "sliders": [{"offline_patcher_setting": s.setting_id, "index": s.index}
                                                  for s in ds.SLIDERS[:10]]}}
    with pytest.raises(ValueError):
        exporter.difficulty_slider_post_asset_patches([], output_exe_name="x.exe", build_manifest_data=contract)


# ===================================================================== the hooks, compiled
HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
enum ETech { eTechKitchen = 0, eTechOffice = 1, eTechWorkshop = 2 };
enum ECareerType { eCareerNone = 0 };
static int g_rand_calls = 0;
static int g_next_roll = 0;
class ldwGameState {
public:
    static int __cdecl GetRandom(int limit) { ++g_rand_calls; return g_next_roll % limit; }
    unsigned int GetSecondsFromGameStart() { return now; }
    unsigned int now;
};
class CFoodStore { public: int food; };
class CMoney { public: double balance; float bankingInterest; };
CMoney Money = {0.0, 0.1f};
static float g_rate_seen = 0;
class CVillagerSkills {
public:
    int career, level, progress;
    ECareerType const CareerType() { return (ECareerType)career; }
};
class CTech { public: int levels[3]; int Level(ETech t) const { return levels[t]; } };
static unsigned int xorshift32(unsigned int x) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }
CTech Tech = {{3, 4, 5}};
static int g_food_adjust = 0;
static float g_money_adjust = 0;
extern "C" void __fastcall VF2FoodAdjustAndAward(CFoodStore *, void *, int amount) { g_food_adjust = amount; }
extern "C" void __fastcall VF2MoneyAdjustAndAward(CMoney *, void *, float amount, bool) { g_money_adjust = amount; }
extern "C" void __fastcall VF2SliderNativeAdvanceCareer(void *skills, void *, void *, int, int) {
    ((CVillagerSkills *)skills)->progress += 1000;     /* stands in for the game's own delta below */
}
extern "C" unsigned int __fastcall VF2SliderNativeSeconds(void *, void *) { return 100000u; }
extern "C" void __fastcall VF2SliderNativeUpdateInterest(CMoney *money, void *) { g_rate_seen = money->bankingInterest; }
extern "C" void *__fastcall VF2SliderNativeBankingDlg(void *dialog, void *) { g_rate_seen = Money.bankingInterest; return dialog; }
__HOOKS__
int main(void) {
    int t, r, i;
    CFoodStore store; CMoney money; ldwGameState clock;
    for (t = 1; t <= 100; ++t) {
        gVF2SliderTenths[1] = t; gVF2SliderTenths[8] = t; gVF2SliderTenths[9] = t; gVF2SliderTenths[10] = t;
        for (r = 0; r < 50; ++r) {
            g_next_roll = r * 37;
            int before = g_rand_calls;
            VF2SliderSicknessRoll(1000); VF2SliderCareerSuccessRoll(160); VF2SliderCollectibleRoll(6600);
            if (g_rand_calls - before != 3) { printf("EXTRA_RAND %d %d\n", t, g_rand_calls - before); return 1; }
        }
    }
    for (i = 0; i < 11; ++i) gVF2SliderTenths[i] = 10;
    g_rand_calls = 0;
    for (r = 0; r < 1000; ++r) {
        g_next_roll = r;
        if (VF2SliderSicknessRoll(1000) != r || VF2SliderCareerSuccessRoll(160) != r % 160
            || VF2SliderCollectibleRoll(6600) != r) { printf("NOT_1X_ROLL %d\n", r); return 1; }
    }
    if (g_rand_calls != 3000) { printf("RAND_COUNT %d\n", g_rand_calls); return 1; }
    if (VF2SliderScalePrice(123) != 123 || VF2SliderScaleFoodGain(150) != 150) { printf("NOT_1X\n"); return 1; }
    VF2SliderFoodEatenAdjust(&store, 0, -3); if (g_food_adjust != -3) { printf("NOT_1X_FOOD\n"); return 1; }
    VF2SliderSalaryAdjust(&money, 0, 12.5f, true); if (g_money_adjust != 12.5f) { printf("NOT_1X_PAY\n"); return 1; }
    money.bankingInterest = 0.1f; VF2SliderUpdateInterest(&money, 0);
    if (g_rate_seen != 0.1f || money.bankingInterest != 0.1f) { printf("NOT_10PCT\n"); return 1; }
    clock.now = 5000; if (VF2SliderAgeNowC(&clock, 4000) != 5000) { printf("NOT_1X_AGE\n"); return 1; }
    if (VF2SliderEventTimerSeconds(0, 0) != 100000u) { printf("NOT_1X_EVENT\n"); return 1; }
    {
        CVillagerSkills s = {2, 1, 0};
        VF2SliderAdvanceCareer(&s, 0, 0, 1, 0);
        if (s.progress != 1000) { printf("NOT_1X_CAREER\n"); return 1; }
        gVF2SliderTenths[3] = 20; s.progress = 0;
        VF2SliderAdvanceCareer(&s, 0, 0, 1, 0);
        /* level 1, office (Tech 4): delta (16 + 20) / 2 x 3 = 54; doubled -> +54 before the game's own add */
        if (s.progress != 1054) { printf("CAREER_2X %d\n", s.progress); return 1; }
    }
    gVF2SliderTenths[0] = 20; if (VF2SliderScalePrice(123) != 246) { printf("PRICE_2X\n"); return 1; }
    gVF2SliderTenths[4] = 5; VF2SliderSalaryAdjust(&money, 0, 12.0f, true); if (g_money_adjust != 6.0f) { printf("PAY\n"); return 1; }
    /* the Doublers (.vf2dbl word 2): the Money Doubler doubles a payment after the slider, never a loss; the Food
       Doubler the grocery bag's food before the Food Gained slider; a new family owns neither */
    if (gVF2Doublers[0] != 0x4C424456u || gVF2Doublers[1] != 1u || gVF2Doublers[2] != 0u) { printf("DBL_WORDS\n"); return 1; }
    gVF2Doublers[2] = 1u; VF2SliderSalaryAdjust(&money, 0, 12.0f, true); if (g_money_adjust != 12.0f) { printf("DBL_PAY\n"); return 1; }
    VF2SliderSalaryAdjust(&money, 0, -4.0f, true); if (g_money_adjust != -2.0f) { printf("DBL_LOSS\n"); return 1; }
    VF2DoublerFoodSourceAdjust(&store, 0, 150); if (g_food_adjust != 150) { printf("DBL_FOOD_OFF\n"); return 1; }
    gVF2Doublers[2] = 2u; VF2SliderSalaryAdjust(&money, 0, 12.0f, true); if (g_money_adjust != 6.0f) { printf("DBL_PAY_OFF\n"); return 1; }
    VF2DoublerFoodSourceAdjust(&store, 0, 150); if (g_food_adjust != 300) { printf("DBL_FOOD\n"); return 1; }
    VF2DoublerFoodSourceAdjust(&store, 0, 0x40000000); if (g_food_adjust != 0x7FFFFFFF) { printf("DBL_CAP\n"); return 1; }
    VF2DoublerFoodSourceAdjust(&store, 0, -3); if (g_food_adjust != -3) { printf("DBL_FOOD_LOSS\n"); return 1; }
    gVF2Doublers[2] = 3u; VF2DoublersNewVillage(); if (gVF2Doublers[2] != 0u) { printf("DBL_NEW\n"); return 1; }
    gVF2SliderTenths[5] = 1;
    money.bankingInterest = 0.1f; VF2SliderUpdateInterest(&money, 0);       /* untouched 10%: paid at 1% */
    if (g_rate_seen != 0.01f || money.bankingInterest != 0.1f) { printf("RATE_1PCT\n"); return 1; }
    money.bankingInterest = 0.11f; VF2SliderUpdateInterest(&money, 0);      /* bought the Brokerage: its own */
    if (g_rate_seen != 0.11f || money.bankingInterest != 0.11f) { printf("RATE_BROKER\n"); return 1; }
    money.bankingInterest = 0.03f; VF2SliderUpdateInterest(&money, 0);
    if (g_rate_seen != 0.03f) { printf("RATE_BROKER3\n"); return 1; }
    if (VF2SliderBankBaseRate(0.1f) != 0.01f || VF2SliderBankBaseRate(0.05f) != 0.05f) { printf("BASE\n"); return 1; }
    Money.bankingInterest = 0.1f; VF2SliderBankingDlg(&money, 0);           /* the Bank window shows 1% */
    if (g_rate_seen != 0.01f || Money.bankingInterest != 0.1f) { printf("BANK_WINDOW\n"); return 1; }
    gVF2SliderTenths[5] = 11; if (VF2SliderBankBaseRate(0.1f) != 0.11f) { printf("BASE11\n"); return 1; }
    gVF2SliderTenths[5] = 0; if (VF2SliderBankBaseRate(0.1f) != 0.01f) { printf("CLAMP1\n"); return 1; }
    gVF2SliderTenths[5] = 50; if (VF2SliderBankBaseRate(0.1f) != 0.11f) { printf("CLAMP11\n"); return 1; }
    gVF2SliderTenths[2] = 20; VF2SliderFoodEatenAdjust(&store, 0, -3); if (g_food_adjust != -6) { printf("FOOD\n"); return 1; }
    gVF2SliderTenths[6] = 20; if (VF2SliderScaleFoodGain(150) != 300 || VF2SliderScaleFoodGain(-5) != -5) { printf("GAIN\n"); return 1; }
    gVF2SliderTenths[7] = 20; clock.now = 5000; if (VF2SliderAgeNowC(&clock, 4000) != 6000) { printf("AGE\n"); return 1; }
    /* Event Frequency (word 9) and Collectible Frequency (word 10), each its own timer only (the owner, 2026-12-03) */
    gVF2SliderTenths[9] = 20; if (VF2SliderEventTimerSeconds(0, 0) != 100000u - 1800u) { printf("EVENT\n"); return 1; }
    for (r = 0; r < 6600; ++r) {                       /* events at 2x leave the collectible roll the game's own */
        g_next_roll = r; if (VF2SliderCollectibleRoll(6600) != r) { printf("COLLECT_FOLLOWS_EVENTS %d\n", r); return 1; }
    }
    gVF2SliderTenths[9] = 10; gVF2SliderTenths[10] = 30;
    if (VF2SliderEventTimerSeconds(0, 0) != 100000u) { printf("EVENT_FOLLOWS_COLLECT\n"); return 1; }
    {
        int below = 0;                                /* rand(6600) < 3 passes 3 x 3 times as often over every roll */
        for (r = 0; r < 6600; ++r) for (i = 0; i < 10; ++i) {
            g_next_roll = r; gVF2SliderSeed = 0;
            if (vf2s_roll_low(r, 30, (unsigned)i) < 3) ++below;
        }
        if (below != 3 * 30) { printf("COLLECT_ODDS %d\n", below); return 1; }
        g_next_roll = 5; gVF2SliderSeed = 12345u;    /* the hook reshapes with word 10: (5 x 10 + u) / 30 */
        if (VF2SliderCollectibleRoll(6600) != (int)((5u * 10u + (xorshift32(12345u) % 10u)) / 30u)) {
            printf("COLLECT_WORD10\n"); return 1;
        }
    }
    gVF2SliderTenths[10] = 10; gVF2SliderTenths[9] = 40;
    if (VF2SliderEventTimerSeconds(0, 0) != 100000u - 2700u) { printf("EVENT_4X\n"); return 1; }
    /* the arithmetic, for the Python mirror */
    for (t = 1; t <= 100; t += 3)
        for (r = 0; r < 400; r += 7)
            for (i = 0; i < 10; ++i)
                printf("%d %d %d %u %d %d %d\n", t, r, i, vf2s_scale((unsigned)r, t, i), vf2s_scale_round(r, t),
                       vf2s_roll_low(r, t, i), vf2s_career_delta(r % 8, t % 10, r % 4));
    printf("OK\n");
    return 0;
}
"""


@pytest.mark.skipif(not VCVARS, reason="VF2_VCVARS32 (Visual Studio's vcvars32.bat) is not set")
def test_the_hooks_compile_and_never_draw_an_extra_random(tmp_path):
    hooks_text = ds.hooks_cpp().replace("extern \"C\" __declspec(naked) void VF2SliderAgeNow()",
                                        "extern \"C\" __declspec(naked) void VF2SliderAgeNow()")
    source = tmp_path / "harness.cpp"
    source.write_text(HARNESS.replace("__HOOKS__", hooks_text), encoding="ascii")
    exe = tmp_path / "harness.exe"
    script = tmp_path / "build.bat"
    script.write_text(f'@call "{VCVARS}" >nul\r\n@cl /nologo /O2 /W4 /WX /wd4100 /EHsc "{source}" '
                      f'/Fo"{tmp_path / "harness.obj"}" /Fe"{exe}"\r\n', encoding="ascii")
    build = subprocess.run(["cmd.exe", "/c", str(script)], capture_output=True, text=True, cwd=tmp_path)
    assert build.returncode == 0 and exe.is_file(), build.stdout + build.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    lines = run.stdout.strip().splitlines()
    assert run.returncode == 0 and lines[-1] == "OK", run.stdout[-2000:]
    for line in lines[:-1]:
        t, r, u, scaled, rounded, low, career = (int(x) for x in line.split())
        assert scaled == ds.scale(r, t, u)
        assert rounded == ds.scale_round(r, t)
        assert low == ds.roll_low(r, t, u)
        assert career == ds.career_progress_delta(r % 8, t % 10, r % 4)


# ===================================================================== Cheat Upgrades' Max food
def _between(text: str, start: str, end: str) -> str:
    assert text.count(start) == 1, start
    head = text.index(start)
    return text[head:text.index(end, head)]


def test_max_food_sets_food_and_the_other_food_cheats_stay_scaled():
    """Cheat Upgrades' "Add max amount of food" (0x122) SETS food to 2,147,483,647, as Virtual Families 1's Max does;
    + 100 (0x120) and + 10,000 (0x121) still go through VF2FoodAdjustAndAward and the Food Gained slider."""
    text = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    cases = _between(text, "    case 0x120:\n", "    case 0x123:")
    assert "case 0x120:\n        VF2FoodAdjustAndAward(&FoodStore, 0, 100);" in cases
    assert "case 0x121:\n        VF2FoodAdjustAndAward(&FoodStore, 0, 10000);" in cases
    max_case = cases[cases.index("case 0x122:"):]
    assert "VF2FoodSetMaxAndAward(&FoodStore);" in max_case
    assert "VF2FoodAdjustAndAward(" not in max_case
    setter = _between(text, "static void VF2FoodSetMaxAndAward(CFoodStore *foodStore) {", "\n}\n")
    assert "foodStore->food = 0x7FFFFFFF;" in setter and "VF2CheckMaximumResourceAchievements();" in setter


MAX_FOOD_HARNESS = r"""
#include <stdio.h>
static int g_max_checks = 0;
class CFoodStore {
public:
    int food;
    /* the game's own: adds the amount and clamps the stock at 0 and at INT_MAX */
    void Adjust(int amount) {
        long long next = (long long)food + amount;
        food = next < 0 ? 0 : next > 0x7FFFFFFF ? 0x7FFFFFFF : (int)next;
    }
};
CFoodStore FoodStore = {0};
static void VF2CheckMaximumResourceAchievements() { ++g_max_checks; }
static int gTenths = 10;
extern "C" int __cdecl VF2SliderScaleFoodGain(int amount) {
    return amount > 0 ? (int)((long long)amount * gTenths / 10) : amount;
}
extern "C" float __cdecl VF2SliderBankBaseRate(float stored) { return stored; }
__FOOD__
static void Buy(int item) {
    switch (item) {
__CASES__
    }
}
int main(void) {
    int tenths;
    for (tenths = 1; tenths <= 100; tenths += 33) {
        gTenths = tenths;
        FoodStore.food = 0; Buy(0x120);
        if (FoodStore.food != 100 * tenths / 10) { printf("ADD100 %d %d\n", tenths, FoodStore.food); return 1; }
        FoodStore.food = 0; Buy(0x121);
        if (FoodStore.food != 10000 * tenths / 10) { printf("ADD10K %d %d\n", tenths, FoodStore.food); return 1; }
        FoodStore.food = 0; Buy(0x122);
        if (FoodStore.food != 0x7FFFFFFF) { printf("MAX %d %d\n", tenths, FoodStore.food); return 1; }
        FoodStore.food = 500; Buy(0x122);
        if (FoodStore.food != 0x7FFFFFFF) { printf("MAX500 %d %d\n", tenths, FoodStore.food); return 1; }
    }
    if (g_max_checks != 4 * 4) { printf("ACHIEVEMENT_CHECKS %d\n", g_max_checks); return 1; }
    printf("OK\n");
    return 0;
}
"""


@pytest.mark.skipif(not VCVARS, reason="VF2_VCVARS32 (Visual Studio's vcvars32.bat) is not set")
def test_max_food_fills_up_at_every_food_gained_setting_compiled(tmp_path):
    """The real cheat cases and food helpers, compiled: at 0.1x, 3.4x and 6.7x and 10x Food Gained, + 100 and
    + 10,000 give that many times their food and Max always leaves food at 2,147,483,647 (before the fix Max added
    214,748,364 at 0.1x)."""
    text = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    food = _between(text, "extern \"C\" void __fastcall VF2FoodAdjustAndAward(",
                    "extern \"C\" bool __fastcall VF2MoneyLoadStateAndReconcile(")
    cases = _between(text, "    case 0x120:\n", "    case 0x123:")
    source = tmp_path / "max_food.cpp"
    source.write_text(MAX_FOOD_HARNESS.replace("__FOOD__", food).replace("__CASES__", cases), encoding="ascii")
    exe = tmp_path / "max_food.exe"
    script = tmp_path / "build.bat"
    script.write_text(f'@call "{VCVARS}" >nul\r\n@cl /nologo /O2 /W4 /WX /wd4100 /wd4505 /EHsc "{source}" '
                      f'/Fo"{tmp_path / "max_food.obj"}" /Fe"{exe}"\r\n', encoding="ascii")
    build = subprocess.run(["cmd.exe", "/c", str(script)], capture_output=True, text=True, cwd=tmp_path)
    assert build.returncode == 0 and exe.is_file(), build.stdout + build.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout.strip().splitlines()[-1] == "OK", run.stdout
