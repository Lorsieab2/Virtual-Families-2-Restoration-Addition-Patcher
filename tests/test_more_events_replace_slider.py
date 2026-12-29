"""More Events' replacement chance slider (the owner, 2026-12-05: "Raise the island event replacement chance to 50%,
same rules all games even vf", "In owners defaults only", "Slider, 50% in OD"): one number, 0 to 100% in steps of 5,
set in More Events' Settings... window; 30 by default (Default Patches; Select All Patches leaves it), 50 in Owner's
Defaults. The patcher writes it into "More Events.ini" [MoreEvents] ReplacePercent beside the Custom Events DLL; the
DLL reads it at start (its roll and reading are checked, built and run, in tests/test_b200_more_events.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import offline_vf2_patcher as patcher  # noqa: E402
import vf2_more_events as me  # noqa: E402

ROW_ID = "more_events"


def test_the_command_line_takes_it():
    parse = patcher.build_parser().parse_args
    args = parse(["apply", "--manifest", "m.json", "--output-dir", "x", "--more-events-replace-percent", "50"])
    assert args.more_events_replace_percent == 50
    assert parse(["apply", "--manifest", "m.json", "--output-dir", "x", "--more-events-replace-percent", "0%"]).more_events_replace_percent == 0
    assert parse(["apply", "--manifest", "m.json", "--output-dir", "x"]).more_events_replace_percent is None
    for bad in ("42", "105", "-5", "half"):
        with pytest.raises(SystemExit):
            parse(["apply", "--manifest", "m.json", "--output-dir", "x", "--more-events-replace-percent", bad])


def test_the_ini_and_the_folders_own_choice(tmp_path):
    assert patcher.more_events_ini(False).endswith(b"\r\nReplacePercent=30\r\n")
    assert patcher.more_events_ini(True, True, 50) == \
        b"[MoreEvents]\r\nOn=1\r\nNotes=1\r\nEveryEventCanHappen=1\r\nFamilyEventPacks=0\r\nReplacePercent=50\r\n"
    assert patcher.read_more_events_replace_percent(None) is None
    assert patcher.read_more_events_replace_percent(tmp_path) is None                 # no file
    folder = tmp_path / patcher.SKIN_TONES_FOLDER
    folder.mkdir()
    ini = folder / patcher.MORE_EVENTS_FILE
    ini.write_bytes(patcher.more_events_ini(False, False, 75))
    assert patcher.read_more_events_replace_percent(tmp_path) == 75
    ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nNotes=0\r\nEveryEventCanHappen=0\r\n")    # an older file: none
    assert patcher.read_more_events_replace_percent(tmp_path) is None
    ini.write_bytes(b"[MoreEvents]\r\nOn=1\r\nReplacePercent=lots\r\n")
    assert patcher.read_more_events_replace_percent(tmp_path) is None
    for given, kept, wanted in ((None, None, 30), (None, 75, 75), (50, 75, 50), (0, None, 0), (None, 250, 100)):
        args = patcher.argparse.Namespace(more_events_replace_percent=given)
        assert patcher.more_events_replace_percent_for(args, kept) == wanted


def test_the_gui_keeps_the_chance_and_passes_it(tmp_path):
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "patcher_local_settings.json"
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Game"}), encoding="utf-8")
    assert gui.load_saved_more_events_replace_percent(path) == 30
    gui.save_saved_more_events_replace_percent(50, path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["more_events_replace_percent"] == 50 and saved["vanilla_game_dir"] == "C:/Game"
    assert gui.load_saved_more_events_replace_percent(path) == 50
    path.write_text(json.dumps({"more_events_replace_percent": 250}), encoding="utf-8")
    assert gui.load_saved_more_events_replace_percent(path) == 100
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", more_events_replace_percent=50)
    assert args.more_events_replace_percent == 50
    assert gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json").more_events_replace_percent is None


def test_the_settings_window_owners_defaults_and_default_patches(tmp_path, monkeypatch):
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
        rows = [{"id": ROW_ID, "label": "More Events", "description": "d", "default": False,
                 "category": "optional"},
                {"id": "custom_events", "label": "Custom Events", "description": "d", "default": True,
                 "category": "optional"}]
        manifest = tmp_path / "manifest.json"
        manifest.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
        app.manifest_var.set(str(manifest))
        app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
        assert app.load_manifest_settings()
        buttons = []

        def walk(widget, found):
            for child in widget.winfo_children():
                found.append(child)
                walk(child, found)
        walk(app.settings_inner, buttons)
        settings_buttons = [b for b in buttons if b.winfo_class() == "TButton"
                            and b.cget("text") == gui.difficulty_sliders.SETTINGS_BUTTON]
        assert len(settings_buttons) == 2                                   # More Events' and Custom Events'
        assert app.more_events_replace_percent == 30
        window = app.open_more_events_settings()
        assert "More Events" in window.title()
        assert app.open_more_events_settings() is window                    # a second click brings it forward
        assert "more_events_replace_percent" in app.help_keys
        widgets = []
        walk(window, widgets)
        texts = [w.cget("text") for w in widgets if w.winfo_class() == "TLabel"]
        assert gui.MORE_EVENTS_SETTINGS_INTRO in texts and gui.more_events_settings_note() in texts
        assert gui.more_events_settings_note() == "Default 30%; Owner's Defaults 50%."
        assert gui.MORE_EVENTS_REPLACE_LABEL + ":" in texts and "0%" in texts and "100%" in texts
        scale, box = window._vf2_scale, window._vf2_box
        assert (float(scale.cget("from")), float(scale.cget("to")), float(scale.cget("resolution"))) == (0, 100, 5)
        assert box.get() == "30%"
        scale.set(55)                                                       # the track: saved at once
        window.update()
        assert app.more_events_replace_percent == 55 and box.get() == "55%"
        assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["more_events_replace_percent"] == 55
        box.delete(0, "end")
        box.insert(0, "42")
        window._vf2_commit()                                                # a typed number: on a step
        assert app.more_events_replace_percent == 40 and box.get() == "40%" and int(float(scale.get())) == 40
        box.delete(0, "end")
        box.insert(0, "lots")
        window._vf2_commit()                                                # not a number: put back
        assert app.more_events_replace_percent == 40 and box.get() == "40%"
        app.select_owners_default_settings()                                # 50, and the open window follows
        assert app.setting_vars[ROW_ID].get() and app.more_events_replace_percent == 50
        assert box.get() == "50%" and int(float(scale.get())) == 50
        app.select_default_settings()                                       # back to 30
        assert not app.setting_vars[ROW_ID].get() and app.more_events_replace_percent == 30
        app.select_all_settings()                                           # ticks the row, never raises it
        assert app.setting_vars[ROW_ID].get() and app.more_events_replace_percent == 30
        window._vf2_close()
        assert app.more_events_window is None
    finally:
        root.destroy()


def test_the_guides_say_it():
    data = json.loads((ROOT / "src" / "vf2_how_to_use.json").read_text(encoding="utf-8"))["controls"]
    control = data["more_events_replace_percent"]
    assert control["title"] == "Replacement chance" and control["setting"] is True
    words = " ".join(control["guide"])
    assert "0 to 100% in steps of 5" in words and "Default 30%" in words and "Owner's Defaults sets 50%" in words
    assert "never replaced" in words
    assert any("30% chance (50% in Owner's Defaults" in line for line in data[ROW_ID]["guide"])
    text = (ROOT / "How to Use.txt").read_text(encoding="utf-8")
    assert "30% to 50%" not in text and "50% in Owner's Defaults" in text
    for name in ("vf2_how_to_use.json", "vf2_more_events.py", "offline_vf2_patcher.py", "offline_vf2_patcher_gui.py",
                 "vf2_game_mechanics.py"):
        assert (ROOT / "work" / name).read_bytes().replace(b"\r\n", b"\n") == \
            (ROOT / "src" / name).read_bytes().replace(b"\r\n", b"\n"), name
    assert me.REPLACE_PERCENT_OWNERS_DEFAULT == 50
