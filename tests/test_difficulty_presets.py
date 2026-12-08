"""The Difficulty presets (Easy / Normal / Hard) and Learning Skills Never Fails (the owner, 2026-12-03).

* the presets: a table of all eleven Difficulty Sliders' numbers per level (the owner approved the numbers
  on 2026-12-03), Normal the normal game; the GUI's "Difficulty:" line above the first slider row sets them, saves
  them, and ticks exactly the sliders a level moves; Owner's Defaults stays its own;
* Learning Skills Never Fails: the Virtual Villagers patcher's row, off in Default Patches and Owner's Defaults,
  ticked by Select All (as VV's, 2026-12-08); it writes the Skill/Career Practice Success slider's word as 10x (every work session's practice roll
  passes at every career level) and wins over the slider's own number, even while the slider's row is unticked.
"""
from __future__ import annotations

import hashlib
import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import vf2_difficulty_sliders as ds  # noqa: E402
import offline_vf2_patcher as patcher  # noqa: E402

NEVER = ds.NEVER_FAILS_SETTING_ID
SKILL = ds.NEVER_FAILS_SLIDER_SETTING


# ===================================================================== the presets' table
def test_the_approved_table():
    assert ds.PRESET_NAMES == ("Easy", "Normal", "Hard")
    by_key = {name: {ds.SLIDER_BY_SETTING[s].key: v for s, v in ds.PRESETS[name].items()} for name in ds.PRESET_NAMES}
    assert by_key["Easy"] == {"prices": 0.5, "sickness": 0.5, "food_eaten": 0.5, "career_progress": 2, "salary": 2,
                              "interest_rate": 11, "food_gain": 2, "age_speed": 1, "skill_success": 2,
                              "event_frequency": 1, "collectible_frequency": 1}
    assert by_key["Hard"] == {"prices": 2, "sickness": 2, "food_eaten": 2, "career_progress": 0.5, "salary": 0.5,
                              "interest_rate": 5, "food_gain": 0.5, "age_speed": 1, "skill_success": 0.5,
                              "event_frequency": 1, "collectible_frequency": 1}
    # Normal is the normal game: every slider at its own default (1x, the bank's 10%)
    assert ds.PRESETS["Normal"] == {s.setting_id: s.default_number for s in ds.SLIDERS}
    assert ds.preset_ticks("Normal") == set()
    for name in ds.PRESET_NAMES:
        assert set(ds.PRESETS[name]) == set(ds.SETTING_IDS)
        for slider in ds.SLIDERS:                       # every number is one the slider takes
            assert slider.word(ds.PRESETS[name][slider.setting_id]) is not None, (name, slider.key)
    assert ds.preset_ticks("Easy") == ds.preset_ticks("Hard") == set(ds.SETTING_IDS) - {
        "age_speed_slider", "event_frequency_slider", "collectible_frequency_slider"}
    for name in ds.PRESET_NAMES:          # the owner, 2026-12-03: both new sliders at 1x, unticked, in every level
        assert ds.PRESETS[name]["event_frequency_slider"] == ds.PRESETS[name]["collectible_frequency_slider"] == 1
    # Owner's Defaults is separate: no preset is it
    od = {s.setting_id: s.number(s.owners_default) for s in ds.SLIDERS}
    assert all(ds.PRESETS[name] != od for name in ds.PRESET_NAMES)


# ===================================================================== the GUI
@pytest.fixture
def app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    window = gui.VF2PatcherGUI(root)
    rows = [{"id": "revive", "label": "Revive", "description": "d", "default": True, "category": "optional"},
            {"id": NEVER, "label": ds.NEVER_FAILS_LABEL, "description": "d", "default": False,
             "category": "optional"}]
    rows += [{"id": s.setting_id, "label": s.label, "description": "d", "default": False, "category": "optional",
              "slider": {"key": s.key}} for s in ds.SLIDERS]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
    window.manifest_var.set(str(manifest))
    window._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
    window.gui_module = gui
    window.saved_path = tmp_path / "s.json"
    yield window
    root.destroy()


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def test_the_difficulty_line_sits_above_the_first_slider_row(app):
    assert "difficulty_presets" not in app.help_keys
    assert app.load_manifest_settings()
    assert "difficulty_presets" in app.help_keys
    buttons = [str(w.cget("text")) for w in _walk(app.settings_inner) if w.winfo_class() == "TButton"]
    start = buttons.index("Easy")
    assert buttons[start:start + 3] == ["Easy", "Normal", "Hard"]
    assert start < buttons.index("Settings...")                         # above the first slider row
    labels = [str(w.cget("text")) for w in _walk(app.settings_inner) if w.winfo_class() == "TLabel"]
    assert "Difficulty:" in labels
    # one line, even after the rows are built again, and Apply's busy switch never touches a destroyed button
    assert app.load_manifest_settings()
    assert [str(w.cget("text")) for w in _walk(app.settings_inner)
            if w.winfo_class() == "TButton"].count("Easy") == 1
    app._set_busy(True)
    app._set_busy(False)


def test_each_preset_sets_and_ticks_the_sliders(app):
    assert app.load_manifest_settings()
    app.setting_vars["revive"].set(True)
    for name in ("Hard", "Easy", "Normal"):
        app.select_difficulty_preset(name)
        assert {s for s in ds.SETTING_IDS if app.setting_vars[s].get()} == ds.preset_ticks(name), name
        assert app.slider_values == {ds.SLIDER_BY_SETTING[s].key: v for s, v in ds.PRESETS[name].items()}, name
        saved = json.loads(app.saved_path.read_text(encoding="utf-8"))["difficulty_sliders"]
        assert saved["prices_multiplier"] == ds.PRESETS[name]["prices_slider"]
        assert saved["interest_rate_percent"] == ds.PRESETS[name]["bank_interest_rate"]
        assert app.setting_vars["revive"].get()                         # only the sliders change
        assert not app.setting_vars[NEVER].get()
    # Owner's Defaults is still its own numbers: Event Frequency ticked at 4x, Collectible Frequency at 1x
    app.select_owners_default_settings()
    assert app.slider_values == {s.key: s.number(s.owners_default) for s in ds.SLIDERS}
    assert (app.slider_values["event_frequency"], app.slider_values["collectible_frequency"]) == (4, 1)
    assert app.setting_vars["event_frequency_slider"].get() and app.setting_vars["collectible_frequency_slider"].get()
    for name in ds.PRESET_NAMES:                                         # every level: both back to 1x, unticked
        app.select_owners_default_settings()
        app.select_difficulty_preset(name)
        for key in ("event_frequency", "collectible_frequency"):
            assert app.slider_values[key] == 1 and not app.setting_vars[key + "_slider"].get(), (name, key)
    window = app._show_how_to_use("difficulty_presets")
    assert "Difficulty" in window.title()
    window.destroy()


def test_learning_skills_never_fails_is_ticked_only_by_select_all(app):
    """As the Virtual Villagers patcher: off by default and in Owner's Defaults; Select All ticks it (it is not in its
    SELECT_ALL_OFF_FUN_PATCH_IDS; the owner, 2026-12-08: "use the same defaults as vv")."""
    assert app.load_manifest_settings()
    for preset in (app.select_default_settings, app.select_owners_default_settings,
                   lambda: app.select_category_settings("optional")):
        app.clear_all_settings()
        preset()
        assert not app.setting_vars[NEVER].get()
    app.select_all_settings()
    assert app.setting_vars[NEVER].get()
    app.clear_all_settings()
    app.setting_vars[NEVER].set(True)                                    # the player's own tick
    assert app.setting_vars[NEVER].get()
    assert NEVER in app.help_keys                                        # its "?" on its row


# ===================================================================== Learning Skills Never Fails in the patcher
def _record(slider, sha, offset):
    return {"file_path": "Game.exe", "requires": ["core_executable", slider.setting_id],
            "note": "slider", "slider": {"setting": slider.setting_id, "index": slider.index,
                                         "encoding": "u32le_percent" if slider.percent else "u32le_tenths",
                                         "minimum": slider.minimum, "maximum": slider.maximum, "default": 10},
            "variants": [{"asset_sha256": sha, "offset": hex(offset), "expected_asset_bytes": "0A000000",
                          "replacement_bytes": "0A000000"}]}


def _settings():
    return ({s.setting_id: patcher.PatchSetting(s.setting_id, s.label, "", False, "optional", slider_key=s.key)
             for s in ds.SLIDERS}
            | {"core_executable": patcher.PatchSetting("core_executable", "core", "", True),
               NEVER: patcher.PatchSetting(NEVER, ds.NEVER_FAILS_LABEL, "", False, "optional")})


def _written(tmp_path, enabled, values):
    data = b"MZ" + b"\x00" * 0x30 + ds.section_bytes()
    exe = tmp_path / "payload.exe"
    exe.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    manifest = {"post_asset_patches": [_record(s, sha, 0x32 + 4 * s.index) for s in ds.SLIDERS]}
    patches = patcher.manifest_post_asset_patches(manifest, _settings(), enabled)
    args = Namespace(slider_values=values, progress_callback=None)
    checks = patcher.verify_post_asset_patches(
        tmp_path, patches, [{"output_file_path": "Game.exe", "file_path": "Game.exe", "source_sha256": sha,
                             "source_path": "payload.exe", "index": 0}], args, [])
    return {c["slider"]: int.from_bytes(c["replacement"], "little") for c in checks}, args


def test_never_fails_writes_the_skill_word_as_10x_and_wins(tmp_path):
    # the slider's row unticked: never-fails alone writes the word
    words, args = _written(tmp_path, {"core_executable", NEVER}, {})
    assert words == {SKILL: ds.NEVER_FAILS_TENTHS}
    assert patcher.slider_choices_report(args, {"core_executable", NEVER}) == {
        "skill_success_multiplier": "always (Learning Skills Never Fails)"}
    # the slider ticked at 0.5x: never-fails wins
    words, _ = _written(tmp_path, {"core_executable", NEVER, SKILL, "prices_slider"},
                        {SKILL: 0.5, "prices_slider": 2})
    assert words == {SKILL: ds.NEVER_FAILS_TENTHS, "prices_slider": 20}
    # unticked: the slider's own number, or nothing at all
    words, _ = _written(tmp_path, {"core_executable", SKILL}, {SKILL: 0.5})
    assert words == {SKILL: 5}
    assert _written(tmp_path, {"core_executable"}, {SKILL: 0.5})[0] == {}
    # it still needs the patched game
    assert _written(tmp_path, {NEVER}, {})[0] == {}


def test_never_fails_does_not_depend_on_the_slider_row():
    # Codex, #575: ticking never-fails must not tick the slider's row, unticking the row (the Normal preset) must not
    # untick never-fails, and never-fails alone is reported as working.
    settings = _settings()
    manifest = {"asset_patches": [{"file_path": "Game.exe", "requires": ["core_executable"]}],   # the patched game
                "post_asset_patches": [_record(s, "0" * 64, 0x32 + 4 * s.index) for s in ds.SLIDERS],
                "export_summary": {"patcher_file_settings": {NEVER: ["core_executable"]}}}
    deps = patcher.setting_dependencies(manifest, settings)
    assert deps[NEVER] == frozenset({"core_executable"})
    assert NEVER not in deps[SKILL]
    report = patcher.effective_settings_report(manifest, settings, {"core_executable", NEVER})
    assert NEVER in report["enabled"] and NEVER not in report["inactive"]
    report = patcher.effective_settings_report(manifest, settings, {NEVER})
    assert NEVER not in report["enabled"] and "core_executable" in report["inactive"][NEVER]


def test_10x_passes_the_practice_roll_at_every_level_and_every_roll():
    # CVillagerSkills::ChanceOfCareerSuccess: rand(160) < 10 x (level + 9); the lowest threshold is 90 (level 0)
    for roll in range(160):
        for u in range(10):
            assert ds.roll_low(roll, ds.NEVER_FAILS_TENTHS, u) < 90


def test_the_bundle_row():
    import export_offline_patch_bundle as exporter
    rows = {row["id"]: row for row in exporter.SETTINGS}
    row = rows[NEVER]
    assert row["label"] == "Learning Skills Never Fails" and row["default"] is False
    assert row["category"] == "optional" and "requires" not in row
    assert "wins over the 0.1-10x Skill/Career Practice Success slider" in row["description"]
    assert NEVER in exporter.SOURCE_BACKED_OPTIONAL_SETTINGS
    # it needs the patched game, not the slider's row (Codex, #575): available only where the slider is built
    assert exporter.PATCHER_FILE_SETTINGS[NEVER] == ("core_executable",)
    assert exporter.PATCHER_FILE_SETTING_BUILT_WITH[NEVER] == (SKILL,)
    assert NEVER not in exporter.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    import offline_vf2_patcher_gui as gui
    assert NEVER in gui.OWNERS_DEFAULT_OFF_SETTING_IDS and NEVER not in gui.SELECT_ALL_OFF_SETTING_IDS
    assert "Select All Patches ticks it, as in the Virtual Villagers patcher" in row["description"]
