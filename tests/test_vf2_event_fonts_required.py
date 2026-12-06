"""More Events, Custom Events and Pick an Event require Render Unicode with In-Game Fonts (the owner, 12-05: "sure",
as Virtual Families 1 #163): every event is drawn in the game's own fonts, and that setting draws any letter they lack.

* the exporter adds it to every record of the three settings (require_event_fonts), so the patcher's dependencies,
  derived from the records, make it their prerequisite; More Events' patcher-file entry names it too;
* ticking an event patch ticks it (and so unticks Use Unicode Font, which excludes it); ticking Use Unicode Font
  unticks it and the three event patches; unticking it unticks them;
* Default Patches, Select All and Owner's Defaults end in no conflict: the three, Render Unicode on, Use Unicode Font off;
* the command-line patcher: Use Unicode Font leaves the three inactive;
* each description has the bold "Requires:" note.
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import offline_vf2_patcher as patcher  # noqa: E402

TEXT, FONT = "render_unicode_in_game_fonts", "use_unicode_font"
EVENTS = ("more_events", "custom_events", "pick_an_event")


@pytest.fixture(scope="module")
def exporter():
    spec = importlib.util.spec_from_file_location("vf2_exporter_event_fonts", ROOT / "work" / "export_offline_patch_bundle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _records():
    """The records an export makes for these settings (their real shapes: runtime flags, the DLLs)."""
    return [
        {"file_path": "Game.exe", "requires": ["core_executable"]},
        {"file_path": "Game.exe", "requires": ["core_executable", "pick_an_event"]},              # .vf2pkev
        {"file_path": "Game.exe", "requires": ["core_executable", "custom_events"]},              # .vf2cuev
        {"file_path": "P/vf2customevents_b200.dll", "requires": ["core_executable", "custom_events"]},
        {"file_path": "Game.exe", "requires": ["core_executable", TEXT]},                         # .vf2utxt
        {"file_path": "P/vf2unicode_b200.dll", "requires": ["core_executable", TEXT]},
        {"file_path": "Game.exe", "requires": ["core_executable", FONT]},                         # .vf2ufnt
        {"file_path": "P/vf2unicodefont_b200.dll", "requires": ["core_executable", FONT]},
        {"file_path": "Game.exe", "requires": ["core_executable", "other"]},
    ]


def _manifest(exporter, records=None):
    rows = {r["id"]: r for r in exporter.SETTINGS}
    ids = ("core_executable", *EVENTS, TEXT, FONT, "other")
    settings = []
    for i in ids:
        row = rows.get(i, {"id": i, "label": i, "description": "", "default": True})
        settings.append({k: row[k] for k in ("id", "label", "description", "default", "excludes") if k in row})
    records = copy.deepcopy(_records() if records is None else records)
    exporter.require_event_fonts(records)
    return {
        "settings": settings,
        "post_asset_patches": records,
        "export_summary": {"patcher_file_settings": {"more_events": list(exporter.PATCHER_FILE_SETTINGS["more_events"])}},
    }


def test_every_record_of_the_three_requires_it_and_no_other(exporter):
    m = _manifest(exporter)
    for r in m["post_asset_patches"]:
        needs_fonts = any(s in r["requires"] for s in EVENTS)
        assert (TEXT in r["requires"]) == (needs_fonts or r["requires"][-1] == TEXT), r
    assert exporter.PATCHER_FILE_SETTINGS["more_events"] == ("custom_events", TEXT)


def test_a_build_without_its_records_needs_nothing(exporter):
    records = [r for r in _records() if TEXT not in r["requires"]]
    before = copy.deepcopy(records)
    exporter.require_event_fonts(records)
    assert records == before


def test_it_is_their_prerequisite(exporter):
    m = _manifest(exporter)
    settings = patcher.manifest_settings(m)
    direct = patcher.setting_dependencies(m, settings)
    assert direct["pick_an_event"] == {"core_executable", TEXT}
    assert direct["custom_events"] == {"core_executable", TEXT}
    assert direct["more_events"] == {"custom_events", TEXT}
    assert direct[TEXT] == {"core_executable"} and direct[FONT] == {"core_executable"}


class _Var:
    def __init__(self, v=False):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


def _gui(exporter):
    gui = pytest.importorskip("offline_vf2_patcher_gui")
    m = _manifest(exporter)
    c = object.__new__(gui.VF2PatcherGUI)
    c.settings = patcher.manifest_settings(m)
    c.setting_vars = {k: _Var(v.default) for k, v in c.settings.items()}
    c.setting_prerequisites, c.informational_settings = gui.setting_closure_maps(m, c.settings)
    return gui, c


def _ticked(c):
    return {k for k, v in c.setting_vars.items() if v.get()}


def _no_conflict(c):
    on = _ticked(c)
    assert not (TEXT in on and FONT in on)
    for s in EVENTS:
        assert s not in on or (TEXT in on and FONT not in on), (s, on)


def _click(gui, c, setting_id, value):
    c.setting_vars[setting_id].set(value)
    gui.VF2PatcherGUI._on_setting_toggled(c, setting_id)


def test_ticking_an_event_patch_ticks_it_and_unticks_use_unicode_font(exporter):
    for s in EVENTS:
        gui, c = _gui(exporter)
        for k in c.setting_vars:
            c.setting_vars[k].set(k in ("core_executable", FONT))
        _click(gui, c, s, True)
        on = _ticked(c)
        assert s in on and TEXT in on and FONT not in on, (s, on)
        _no_conflict(c)


def test_use_unicode_font_or_unticking_it_unticks_the_three(exporter):
    gui, c = _gui(exporter)
    assert {"custom_events", "pick_an_event", TEXT} <= _ticked(c)   # Default Patches (More Events is off by default)
    _no_conflict(c)
    _click(gui, c, "more_events", True)
    _click(gui, c, FONT, True)
    assert FONT in _ticked(c) and not (set(EVENTS) | {TEXT}) & _ticked(c)
    _no_conflict(c)
    gui, c = _gui(exporter)
    _click(gui, c, "more_events", True)
    _click(gui, c, TEXT, False)
    assert not (set(EVENTS) | {TEXT}) & _ticked(c)
    _no_conflict(c)


def test_select_all_and_owners_defaults_have_no_conflict(exporter):
    gui, c = _gui(exporter)
    # Select All: every box ticked, then made consistent once (its _bulk_setting_change)
    for v in c.setting_vars.values():
        v.set(True)
    gui.VF2PatcherGUI._normalize_setting_selection(c)
    assert set(EVENTS) | {TEXT} <= _ticked(c) and FONT not in _ticked(c)
    _no_conflict(c)
    # Owner's Defaults: its selection is already consistent (normalizing changes nothing)
    wanted = gui.owners_default_selection(c.settings)
    assert FONT not in wanted and set(EVENTS) | {TEXT} <= wanted
    for k, v in c.setting_vars.items():
        v.set(k in wanted)
    gui.VF2PatcherGUI._normalize_setting_selection(c)
    assert _ticked(c) == wanted
    _no_conflict(c)


def test_the_command_line_patcher_leaves_the_three_off_with_use_unicode_font(exporter):
    m = _manifest(exporter)
    args = argparse.Namespace(enable=[FONT], disable=[], enable_all=False, disable_all=False,
                              final_playtest_all_enabled=False)
    settings, selected = patcher.resolve_enabled_settings(m, args)
    report = patcher.effective_settings_report(m, settings, selected)
    assert FONT in report["enabled"] and TEXT not in report["enabled"]
    assert not set(EVENTS) & set(report["enabled"])


def test_each_description_says_it_in_bold(exporter):
    rows = {r["id"]: r for r in exporter.SETTINGS}
    for s in EVENTS:
        assert "**Requires: Render Unicode with In-Game Fonts" in rows[s]["description"] or (
            "Requires: Render Unicode with In-Game Fonts" in rows[s]["description"].split("**")[-2]), s
        assert "Use Unicode Font cannot be on with this" in rows[s]["description"], s
    assert "More Events, Custom Events and Pick an Event need it" in rows[TEXT]["description"]
    assert "not with More Events, Custom Events or Pick an Event" in rows[FONT]["description"]
