"""Skin Tones (the release after B210): the Preferred skin tone (its rule, the file beside the DLL, the command line, the
GUI's Settings... window and its "?"), and the recolour module the DLL is held to (src/vf2_skin_art.py: soft masks,
the mask reader, the ten-tone preview). The DLL itself is tested in tests/test_b200_skin_tones.py.
"""
from __future__ import annotations

import json
import os
import struct
import sys
import zlib
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import offline_vf2_patcher as patcher  # noqa: E402
import vf2_skin_art as art  # noqa: E402
import vf2_skin_tones as tones  # noqa: E402


# ===================================================================== the rule
def test_the_preferred_tone_rule_is_the_virtual_villagers_patchers():
    assert tones.PREFERRED_PERCENT == 80 and tones.CHOICE_FILE == "vf2skin_preferred.txt"
    eleven = set(range(1, 11)) | {15}
    assert {tones.random_tone(0, 0, rn) for rn in range(11)} == eleven       # no preference: any of the eleven
    for preferred in sorted(eleven):
        assert all(tones.random_tone(preferred, r, 0) == preferred for r in range(80))
        others = {tones.random_tone(preferred, 80 + r, 0, rn10) for r in range(20) for rn10 in range(10)}
        assert others == eleven - {preferred}                               # one of the other ten, never it
    assert sum(tones.random_tone(3, r, 0, r % 10) == 3 for r in range(100)) == 80


def test_the_choice_text_and_labels():
    assert tones.choice_text(0) == "0\n" and tones.choice_text(10) == "10\n" and tones.choice_text(15) == "15\n"
    for bad in (-1, 11, 14, True, "3", 2.0):
        with pytest.raises(ValueError):
            tones.choice_text(bad)
    # No preference, then the eleven in scale order: Default/Base Game first (the owner, 2026-12-04)
    assert tones.PREFERENCE_CHOICES[:3] == ("No preference", "Default/Base Game", "S1 Porcelain")
    assert tones.PREFERENCE_CHOICES[-1] == "S10 Ebony" and len(tones.PREFERENCE_CHOICES) == 12
    assert tones.PREFERENCE_VALUES == (0, 15) + tuple(range(1, 11))
    for value, label in zip(tones.PREFERENCE_VALUES, tones.PREFERENCE_CHOICES):
        assert tones.preference_label(value) == label and tones.preference_from(label) == value
    assert tones.preference_from("7") == 7 and tones.preference_from(11) == 0 and tones.preference_from(None) == 0
    assert tones.preference_from(15) == 15 and tones.preference_from("15") == 15
    assert tones.preference_from(True) == 0 and tones.preference_label(99) == "No preference"


# ===================================================================== the patcher
def _output(tmp_path, dll=True):
    folder = tmp_path / "out" / patcher.SKIN_TONES_FOLDER
    folder.mkdir(parents=True)
    if dll:
        (folder / patcher.SKIN_TONES_DLL).write_bytes(b"MZ")
    return tmp_path / "out", folder / tones.CHOICE_FILE


def test_the_patcher_writes_the_choice_beside_the_dll(tmp_path):
    out, target = _output(tmp_path)
    log: list = []
    patcher.write_skin_tone_preference(Namespace(skin_tone_preference=4), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"4\n"
    assert log[-1]["kind"] == "skin_tone_preference" and log[-1]["preferred"] == 4
    patcher.write_skin_tone_preference(Namespace(skin_tone_preference=0), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"0\n"
    # not given (the command line without --skin-tone-preference): the folder's own choice is kept
    target.write_bytes(b"9\n")
    patcher.write_skin_tone_preference(Namespace(), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"9\n"
    # Skin Tones off: the file is taken out with the DLL
    patcher.write_skin_tone_preference(Namespace(skin_tone_preference=4), out, {"revive"}, log)
    assert not target.exists() and log[-1]["status"] == "removed"


def test_without_the_dll_nothing_is_written_and_a_bad_value_is_refused(tmp_path):
    out, target = _output(tmp_path, dll=False)
    patcher.write_skin_tone_preference(Namespace(skin_tone_preference=4), out, {"skin_tones"}, [])
    assert not target.exists()
    out2, _ = _output(tmp_path / "b")
    for bad in (11, 14, -1, True, "3"):
        with pytest.raises(patcher.PatchError):
            patcher.write_skin_tone_preference(Namespace(skin_tone_preference=bad), out2, {"skin_tones"}, [])
    patcher.write_skin_tone_preference(Namespace(skin_tone_preference=15), out2, {"skin_tones"}, [])
    assert (out2 / patcher.SKIN_TONES_FOLDER / tones.CHOICE_FILE).read_bytes() == b"15\n"


def test_the_patcher_writes_random_inheritance_beside_the_dll(tmp_path):
    """The owner, 2026-12-04: Random Inheritance's chance, "0" off, "1".."100", beside the DLL while Skin Tones is on;
    kept when the run names none; taken out with the DLL; a bad chance refused."""
    out, _ = _output(tmp_path)
    target = out / patcher.SKIN_TONES_FOLDER / tones.RANDOM_FILE
    log: list = []
    patcher.write_skin_tone_random(Namespace(skin_tone_random_inheritance=100), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"100\n"
    assert log[-1]["kind"] == "skin_tone_random_inheritance" and log[-1]["chance"] == 100
    patcher.write_skin_tone_random(Namespace(skin_tone_random_inheritance=0), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"0\n"
    target.write_bytes(b"35\n")
    patcher.write_skin_tone_random(Namespace(), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"35\n"
    assert patcher.read_skin_tone_random(out) == 35
    patcher.write_skin_tone_random(Namespace(skin_tone_random_inheritance=20), out, {"revive"}, log)
    assert not target.exists() and log[-1]["status"] == "removed"
    for bad in (101, -1, True, "3"):
        with pytest.raises(patcher.PatchError):
            patcher.write_skin_tone_random(Namespace(skin_tone_random_inheritance=bad), out, {"skin_tones"}, [])
    paths = patcher._skin_tone_preference_backup_paths(out, {"skin_tones"})
    assert paths == (patcher.skin_tone_preference_path(), patcher.skin_tone_random_path(),
                     patcher.skin_tone_twins_path())


def test_the_twins_rule_is_the_virtual_villagers_patchers():
    """The owner, 2026-12-08: one outcome per multiple birth, each one's chance its slider over the sum of the three;
    all three at 0: Same tone. Defaults 100 / 0 / 0; Owner's Defaults 100 / 100 / 100 (each a third)."""
    assert tones.TWINS_NAMES == ("Same tone", "Each inherits from the parents", "Each random")
    assert tones.TWINS_DEFAULT == (100, 0, 0) and tones.TWINS_OWNERS_DEFAULT == (100, 100, 100)
    assert (tones.TWINS_MAX, tones.TWINS_STEP, tones.TWINS_FILE) == (100, 5, "vf2skin_twins.txt")
    count = {o: sum(tones.twins_outcome(20, 30, 50, r) == o for r in range(100)) for o in (1, 2, 3)}
    assert count == {1: 20, 2: 30, 3: 50}
    assert all(tones.twins_outcome(0, 0, 0, r) == tones.TWINS_SAME for r in range(50))
    assert {tones.twins_outcome(100, 100, 100, r) for r in range(300)} == {1, 2, 3}
    assert tones.twins_percentages(100, 100, 100) == (33, 33, 33)
    assert tones.twins_percentages(0, 0, 0) == (100, 0, 0) and tones.twins_percentages(25, 0, 75) == (25, 0, 75)
    # Same: the first baby's; Inherit: the newborn rule; Random: any of the eleven
    assert tones.extra_baby(tones.TWINS_SAME, 7, 2, 6, 0, 0, 50, 1, 0) == 7
    assert tones.extra_baby(tones.TWINS_INHERIT, 7, 2, 6, 0, 0, 50, 1, 0) == tones.newborn(2, 6, 0, 0, 50, 1, 0)
    assert {tones.extra_baby(tones.TWINS_RANDOM, 7, 2, 6, 0, 0, 0, 0, rn) for rn in range(11)} == set(range(1, 11)) | {15}
    # Each random: every baby random, the first one too (as Virtual Families 1); otherwise the first by the baby rule
    assert {tones.first_baby(tones.TWINS_RANDOM, 2, 2, 6, 0, 0, 50, 1, rn) for rn in range(11)} == set(range(1, 11)) | {15}
    for outcome, babies in ((tones.TWINS_SAME, 2), (tones.TWINS_INHERIT, 3), (tones.TWINS_RANDOM, 1)):
        assert tones.first_baby(outcome, babies, 2, 6, 0, 0, 50, 1, 4) == tones.newborn(2, 6, 0, 0, 50, 1, 4)
    assert tones.twins_mark(Namespace(gen=(0, 0), place=(0, 3))) == 3
    assert tones.twins_mark(Namespace(gen=(2, 3), place=(2, 3))) == 0
    assert tones.twins_mark(Namespace(gen=(0, 0), place=(0, 0))) == 0
    assert tones.twins_text((20, 30, 50)) == "20 30 50\n"
    for bad in ((101, 0, 0), (3, 0, 0), (-5, 0, 0), (100, 0), (True, 0, 0), "100 0 0"):
        with pytest.raises(ValueError):
            tones.twins_text(bad)
    assert tones.twins_from("0,50,100\r\n") == (0, 50, 100) and tones.twins_from("5 5") is None
    assert tones.twins_from([100, 100, 100]) == (100, 100, 100) and tones.twins_from("7 0 0") is None


def test_the_patcher_writes_the_twins_sliders_beside_the_dll(tmp_path):
    out, _ = _output(tmp_path)
    target = out / patcher.SKIN_TONES_FOLDER / tones.TWINS_FILE
    log: list = []
    patcher.write_skin_tone_twins(Namespace(skin_tone_twins=[100, 100, 100]), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"100 100 100\n"
    assert log[-1]["kind"] == "skin_tone_twins" and log[-1]["weights"] == [100, 100, 100]
    patcher.write_skin_tone_twins(Namespace(skin_tone_twins=[0, 0, 0]), out, {"skin_tones"}, log)
    assert target.read_bytes() == b"0 0 0\n"
    target.write_bytes(b"20 30 50\n")
    patcher.write_skin_tone_twins(Namespace(), out, {"skin_tones"}, log, patcher.read_skin_tone_twins(out))
    assert target.read_bytes() == b"20 30 50\n" and patcher.read_skin_tone_twins(out) == (20, 30, 50)
    patcher.write_skin_tone_twins(Namespace(skin_tone_twins=[100, 0, 0]), out, {"revive"}, log)
    assert not target.exists() and log[-1]["status"] == "removed"
    for bad in ([101, 0, 0], [3, 0, 0], [100, 0], [True, 0, 0]):
        with pytest.raises(patcher.PatchError):
            patcher.write_skin_tone_twins(Namespace(skin_tone_twins=bad), out, {"skin_tones"}, [])
    parser = patcher.build_parser()
    base = ["apply", "--game-dir", "C:/Game", "--manifest", "m.json"]
    assert parser.parse_args(base + ["--skin-tone-twins", "100", "100", "100"]).skin_tone_twins == [100, 100, 100]
    assert parser.parse_args(base).skin_tone_twins is None


def test_an_apply_writes_the_twins_file_and_keeps_it_when_none_is_given(tmp_path):
    game, manifest = _bundle(tmp_path)
    out = tmp_path / "modded"
    target = out / patcher.SKIN_TONES_FOLDER / tones.TWINS_FILE
    _apply("--game-dir", str(game), "--output-dir", str(out), "--manifest", str(manifest), "--disable-all",
           "--enable", "skin_tones,other", "--skin-tone-twins", "100", "100", "100")
    assert target.read_bytes() == b"100 100 100\n"
    _apply("--game-dir", str(game), "--output-dir", str(out), "--manifest", str(manifest), "--disable-all",
           "--enable", "skin_tones,other")
    assert target.read_bytes() == b"100 100 100\n"
    _apply("--game-dir", str(game), "--output-dir", str(out), "--manifest", str(manifest), "--disable-all",
           "--enable", "other")
    assert not target.exists()


def test_the_command_line_takes_the_preference():
    parser = patcher.build_parser()
    base = ["apply", "--game-dir", "C:/Game", "--manifest", "m.json"]
    assert parser.parse_args(base + ["--skin-tone-preference", "3"]).skin_tone_preference == 3
    assert parser.parse_args(base + ["--skin-tone-preference", "15"]).skin_tone_preference == 15
    assert parser.parse_args(base).skin_tone_preference is None
    assert parser.parse_args(base + ["--skin-tone-random-inheritance", "100"]).skin_tone_random_inheritance == 100
    assert parser.parse_args(base).skin_tone_random_inheritance is None
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--skin-tone-random-inheritance", "101"])
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--skin-tone-preference", "11"])


def _bundle(tmp_path, byte_patch=True):
    """A vanilla game folder (one file) and a manifest whose skin_tones row installs a stand-in Skin Tones DLL (and,
    with `byte_patch`, whose other row changes a byte of the executable: only from a vanilla folder)."""
    import hashlib
    game = tmp_path / "game"
    game.mkdir()
    original = b"\x00\x01\x03\x04"
    (game / "Virtual Families 2.exe").write_bytes(original)
    payload = tmp_path / "payload"
    payload.mkdir()
    dll = b"MZ stand-in Skin Tones DLL"
    (payload / "vf2skin_b200.dll").write_bytes(dll)
    manifest = {
        "manifest_version": 1,
        "name": "skin tone preference test",
        "settings": [{"id": "skin_tones", "label": "Skin Tones", "default": False, "category": "optional"},
                     {"id": "other", "label": "Other", "default": True, "category": "optional"}],
        "target_files": [{"path": "Virtual Families 2.exe", "sha256": hashlib.sha256(original).hexdigest(),
                          "size": len(original)}],
        "patches": [{"file_path": "Virtual Families 2.exe", "offset": "0x2", "expected_original_bytes": "03",
                     "replacement_bytes": "AA", "note": "a byte", "requires": ["other"]}] if byte_patch else [],
        "asset_patches": [{"file_path": "Virtual Families 2 Patcher Files/vf2skin_b200.dll",
                           "source_path": "payload/vf2skin_b200.dll",
                           "source_sha256": hashlib.sha256(dll).hexdigest(), "source_size": len(dll),
                           "overwrite_existing": True, "allow_missing_target": True, "remove_when_disabled": True,
                           "requires": ["skin_tones"]}],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return game, path


def _apply(*argv):
    args = patcher.build_parser().parse_args(["apply", *argv])
    assert args.func(args) == 0
    return args


def test_a_refreshed_output_keeps_its_preference_when_none_is_given(tmp_path):
    """Codex (#562): patching from the vanilla folder into the same modded folder again, without
    --skin-tone-preference, keeps the folder's choice (the refresh would otherwise take the file away)."""
    game, manifest = _bundle(tmp_path)
    out = tmp_path / "modded"
    choice = out / patcher.SKIN_TONES_FOLDER / tones.CHOICE_FILE
    _apply("--game-dir", str(game), "--output-dir", str(out), "--manifest", str(manifest), "--disable-all",
           "--enable", "skin_tones,other", "--skin-tone-preference", "5")
    assert choice.read_bytes() == b"5\n"
    _apply("--game-dir", str(game), "--output-dir", str(out), "--manifest", str(manifest), "--disable-all",
           "--enable", "skin_tones,other")
    assert choice.read_bytes() == b"5\n"
    _apply("--game-dir", str(game), "--output-dir", str(out), "--manifest", str(manifest), "--disable-all",
           "--enable", "other")
    assert not choice.exists()                       # Skin Tones off: the file goes with the DLL


def test_restore_backup_puts_the_preference_back(tmp_path):
    """Codex (#562): every apply backs up the Preferred skin tone file (or that it was not there), so Restore Backup
    gives back the previous choice, or takes out a file the run made."""
    game, manifest = _bundle(tmp_path, byte_patch=False)          # patched in place, twice
    choice = game / patcher.SKIN_TONES_FOLDER / tones.CHOICE_FILE
    first = _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest),
                   "--disable-all", "--enable", "skin_tones", "--skin-tone-preference", "4")
    assert choice.read_bytes() == b"4\n"
    second = _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest),
                    "--disable-all", "--enable", "skin_tones", "--skin-tone-preference", "8")
    assert choice.read_bytes() == b"8\n"
    for args, want in ((second, b"4\n"), (first, None)):
        backup = Path(json.loads(Path(args.last_apply_log_path).read_text(encoding="utf-8"))["backup_dir"])
        rows = json.loads((backup / patcher.BACKUP_MANIFEST).read_text(encoding="utf-8"))["files"]
        row = next(r for r in rows if r["file_path"] == patcher.skin_tone_preference_path())
        assert row["existed"] is (want is not None)
        restore = patcher.build_parser().parse_args(["restore", "--backup-dir", str(backup)])
        assert restore.func(restore) == 0
        assert (choice.read_bytes() if choice.exists() else None) == want


def test_the_folders_own_choice_is_read():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        assert patcher.read_skin_tone_preference(out) is None and patcher.read_skin_tone_preference(None) is None
        folder = out / patcher.SKIN_TONES_FOLDER
        folder.mkdir()
        for text, want in (("7\n", 7), ("0", 0), ("15\n", 15), ("11\n", None), ("x", None)):
            (folder / tones.CHOICE_FILE).write_text(text, encoding="ascii")
            assert patcher.read_skin_tone_preference(out) == want, text


# ===================================================================== the GUI
def test_the_gui_keeps_the_preference_and_passes_it(tmp_path):
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "patcher_local_settings.json"
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Game"}), encoding="utf-8")
    assert gui.load_saved_skin_tone_preference(path) == 0
    gui.save_saved_skin_tone_preference(6, path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["skin_tone_preference"] == 6 and saved["vanilla_game_dir"] == "C:/Game"
    assert gui.load_saved_skin_tone_preference(path) == 6
    path.write_text(json.dumps({"skin_tone_preference": 42}), encoding="utf-8")
    assert gui.load_saved_skin_tone_preference(path) == 0
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", skin_tone_preference=6)
    assert args.skin_tone_preference == 6
    # Random Inheritance: off at the slider's first place (20) when missing; kept under its two keys
    assert gui.load_saved_skin_tone_random(path) == (False, tones.RANDOM_SLIDER_DEFAULT)
    gui.save_saved_skin_tone_random(True, 100, path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["skin_tone_random_inheritance"] is True and saved["skin_tone_random_percent"] == 100
    assert gui.load_saved_skin_tone_random(path) == (True, 100)
    path.write_text(json.dumps({"skin_tone_random_inheritance": 1, "skin_tone_random_percent": 0}), encoding="utf-8")
    assert gui.load_saved_skin_tone_random(path) == (False, tones.RANDOM_SLIDER_DEFAULT)
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", skin_tone_random_inheritance=100)
    assert args.skin_tone_random_inheritance == 100


def test_the_settings_window_and_its_guide(tmp_path, monkeypatch):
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
        rows = [{"id": "skin_tones", "label": "Skin Tones", "description": "d", "default": False,
                 "category": "optional"},
                {"id": "revive", "label": "Revive", "description": "d", "default": True, "category": "optional"}]
        manifest = tmp_path / "manifest.json"
        manifest.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
        app.manifest_var.set(str(manifest))
        app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
        assert app.load_manifest_settings()
        # off by default and in Select All; Owner's Defaults ticks it (as the Virtual Villagers patcher; the owner,
        # 2026-12-08: "use the same defaults as vv")
        app.select_default_settings()
        assert not app.setting_vars["skin_tones"].get()
        app.select_all_settings()
        assert not app.setting_vars["skin_tones"].get()
        app.clear_all_settings()
        app.select_owners_default_settings()
        assert app.setting_vars["skin_tones"].get()
        assert "skin_tones" in app.help_keys                     # the row's "?"
        buttons = []

        def walk(widget):
            for child in widget.winfo_children():
                if child.winfo_class() == "TButton":
                    buttons.append(str(child.cget("text")))
                walk(child)
        walk(app.settings_inner)
        assert buttons.count("Settings...") == 1
        window = app.open_skin_tone_settings()
        assert "Skin Tones" in window.title() and window._vf2_box.get() == "No preference"
        assert tuple(window._vf2_box.cget("values")) == tones.PREFERENCE_CHOICES
        assert "skin_tone_preference" in app.help_keys
        window._vf2_box.set("S3 Light golden")
        window._vf2_box.event_generate("<<ComboboxSelected>>")
        root.update()
        assert app.skin_tone_preference == 3
        assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["skin_tone_preference"] == 3
        # Random inheritance (on at 100 from Owner's Defaults above): unticking turns the slider off, ticking on;
        # the slider sets the chance
        assert app.skin_tone_random_on and str(window._vf2_chance.cget("state")) == "normal"
        window._vf2_random.invoke()
        root.update()
        assert not app.skin_tone_random_on and str(window._vf2_chance.cget("state")) == "disabled"
        window._vf2_random.invoke()
        root.update()
        assert app.skin_tone_random_on and str(window._vf2_chance.cget("state")) == "normal"
        window._vf2_chance.set(55)
        root.update()
        assert app.skin_tone_random_percent == 55
        saved = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
        assert saved["skin_tone_random_inheritance"] is True and saved["skin_tone_random_percent"] == 55
        # Owner's Defaults: No preference, Random inheritance on at 50 (the owner, 2026-12-04: "maybe for owners
        # defaults there should be a 50:50 random:head inheritance chance.")
        app.select_owners_default_settings()
        root.update()
        assert (app.skin_tone_preference, app.skin_tone_random_on, app.skin_tone_random_percent) == (0, True, 50)
        assert window._vf2_box.get() == "No preference" and window._vf2_chance.get() == 50
        # Default Patches: No preference, Random inheritance off
        app.set_skin_tone_preference(3)
        app.select_default_settings()
        assert (app.skin_tone_preference, app.skin_tone_random_on) == (0, False)
        app.select_all_settings()                                # Select All leaves them as they are
        assert (app.skin_tone_preference, app.skin_tone_random_on) == (0, False)
        assert app.open_skin_tone_settings() is window           # a second click brings it forward
        window._vf2_close()
        # the "?" guides show the ten tones (here: no game folder chosen, so the line says so)
        app.game_dir_var.set("")
        for key in ("skin_tones", "skin_tone_preference"):
            guide = app._show_how_to_use(key)
            texts = []

            def labels(widget):
                for child in widget.winfo_children():
                    if child.winfo_class() == "TLabel":
                        texts.append(str(child.cget("text")))
                    labels(child)
            labels(guide)
            assert any("Choose the game folder first" in t for t in texts), key
            guide.destroy()
    finally:
        root.destroy()


def test_the_gui_keeps_the_twins_sliders_and_passes_them(tmp_path):
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Game"}), encoding="utf-8")
    assert gui.load_saved_skin_tone_twins(path) == (100, 0, 0)
    gui.save_saved_skin_tone_twins((20, 30, 50), path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert (saved["skin_tone_twins_same"], saved["skin_tone_twins_inherit"], saved["skin_tone_twins_random"]) == (20, 30, 50)
    assert saved["vanilla_game_dir"] == "C:/Game" and gui.load_saved_skin_tone_twins(path) == (20, 30, 50)
    path.write_text(json.dumps({"skin_tone_twins_same": 7, "skin_tone_twins_inherit": True,
                                "skin_tone_twins_random": 200}), encoding="utf-8")
    assert gui.load_saved_skin_tone_twins(path) == (100, 0, 0)
    assert [gui.snap_skin_tone_twins(v) for v in (0, 2, 3, 37, 99, 140, -4, "x", "55.0")] == [0, 0, 5, 35, 100, 100, 0,
                                                                                              0, 55]
    assert gui.skin_tone_twins_chances_text((100, 100, 100)) == "Chance of each: 33% / 33% / 33%"
    assert gui.skin_tone_twins_slider_text(50, 25) == "50 (25%)"
    assert gui.SKIN_TONE_TWINS_SLIDER_LABELS == ("Same tone", "Each inherits from the parents", "Each random")
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", skin_tone_twins=(100, 100, 100))
    assert args.skin_tone_twins == [100, 100, 100]
    assert gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json").skin_tone_twins is None


def test_the_settings_window_twins_sliders_and_the_two_defaults(tmp_path, monkeypatch):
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
        rows = [{"id": "skin_tones", "label": "Skin Tones", "description": "d", "default": False,
                 "category": "optional"}]
        manifest = tmp_path / "manifest.json"
        manifest.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
        app.manifest_var.set(str(manifest))
        app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
        assert app.load_manifest_settings()
        assert app.skin_tone_twins == (100, 0, 0)
        window = app.open_skin_tone_settings()
        same, inherit, rand = window._vf2_twins
        assert [int(float(s.cget(k))) for s in window._vf2_twins for k in ("from", "to", "resolution")] == [0, 100, 5] * 3
        assert window._vf2_twins_chances.get() == "Chance of each: 100% / 0% / 0%"
        texts = []

        def labels(widget):
            for child in widget.winfo_children():
                if child.winfo_class() == "TLabel":
                    texts.append(str(child.cget("text")))
                labels(child)
        labels(window)
        for words in ("Twins and triplets", "Same tone", "Each inherits from the parents", "Each random"):
            assert words in texts, words
        inherit.set(50)
        root.update()
        assert app.skin_tone_twins == (100, 50, 0)
        assert window._vf2_twins_chances.get() == "Chance of each: 67% / 33% / 0%"
        saved = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
        assert saved["skin_tone_twins_inherit"] == 50
        # all three at 0: the note shows; any above 0: it goes
        app.set_skin_tone_twins((0, 0, 0))
        root.update()
        assert window._vf2_twins_zero.winfo_manager() == "pack"
        assert window._vf2_twins_chances.get() == "Chance of each: 100% / 0% / 0%"
        assert "Same tone" in str(window._vf2_twins_zero.cget("text"))
        app.set_skin_tone_twins((0, 0, 5))
        root.update()
        assert window._vf2_twins_zero.winfo_manager() == ""
        # Owner's Defaults: equal chance of all three; Default Patches: Same tone only (the Virtual Villagers patcher's)
        app.select_owners_default_settings()
        root.update()
        assert app.skin_tone_twins == (100, 100, 100) and [s.get() for s in window._vf2_twins] == [100, 100, 100]
        app.select_default_settings()
        root.update()
        assert app.skin_tone_twins == (100, 0, 0) and [s.get() for s in window._vf2_twins] == [100, 0, 0]
        window._vf2_close()
    finally:
        root.destroy()


# ===================================================================== the recolour module
def test_a_soft_edged_cut_gives_part_of_the_tone():
    """The Virtual Villagers patcher's test_a_soft_edged_cut_gives_part_of_the_tone (2026-11-30), on vf2_skin_art: a
    wholly painted pixel is wholly toned; a half-painted one gets half the tone over the game's own colour."""
    data = bytearray()
    colours = [(200, 150, 120, 255), (190, 140, 110, 255), (180, 135, 100, 255), (170, 120, 95, 255)]
    for c in colours:
        data += bytes(c)
    full, half = 1, 2
    soft = art.Band(bytes(data), {0: 255, full: 255, half: art.share(128, 255), 3: 255}).toned(10)
    whole = art.Band(bytes(data), {0: 255, full: 255, half: 255, 3: 255}).toned(10)
    assert soft[full] == whole[full]
    assert soft[half] == tuple(int(round((t * 128 + o * 127) / 255)) for t, o in zip(whole[half], colours[half][:3]))


def test_the_share_is_against_the_sprites_own_alpha_and_weak_pixels_do_not_shade():
    assert art.share(255, 255) == 255 and art.share(255, 40) == 255 and art.share(0, 255) == 0
    assert art.share(64, 128) == 128 and art.share(1, 255) == 1 and art.share(100, 0) == 0
    assert art.share(129, 255) == 129 and art.share(127, 254) == 128      # rounded up, as VV
    data = bytes([250, 200, 180, 255, 100, 60, 40, 255, 30, 20, 10, 255])
    solid_only = art.Band(data, {0: 255, 1: 255})
    with_weak = art.Band(data, {0: 255, 1: 255, 2: 60})                   # a weak, dark edge pixel
    (_p, *shading), = with_weak.cells
    assert shading == list(solid_only.cells[0][1:])                       # the same reach and the same middle
    assert {i: with_weak.toned(7)[i] for i in (0, 1)} == solid_only.toned(7)
    only_weak = art.Band(data, {2: 60})                                    # none solid: every pixel counts
    assert only_weak.cells[0][1:] == (art.lightness(30, 20, 10), art.lightness(30, 20, 10),
                                      [(art.lightness(30, 20, 10), 1 / art.FRAME_FULL)], 1)   # one pixel


def _png(width, height, depth, rows):
    raw = b"".join(b"\0" + r for r in rows)
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_the_mask_reader_takes_black_and_white_and_soft_masks():
    w, h, m = art.read_mask(_png(10, 2, 1, [bytes([0b10100000, 0b01000000]), bytes([0, 0])]))
    assert (w, h) == (10, 2) and list(m[:10]) == [255, 0, 255, 0, 0, 0, 0, 0, 0, 255] and not any(m[10:])
    w, h, m = art.read_mask(_png(3, 1, 8, [bytes([0, 128, 255])]))
    assert (w, h, list(m)) == (3, 1, [0, 128, 255])
    with pytest.raises(art.pi.PictureError):
        art.read_mask(_png(3, 1, 16, [bytes(6)]))


def test_every_shipped_mask_reads_and_the_masks_record_is_the_guis():
    info = art.mask_info(ROOT / "patcher_assets" / "skin_masks" / "masks.json")
    assert art.mask_info() == info
    for name, entry in info.items():
        w, h, m = art.read_mask(art.mask_file(entry["sheet"]).read_bytes())
        assert (w, h) == (entry["width"], entry["height"])      # a 1-bit mask reads as 0 and 255, a soft one as its alpha
        assert sum(1 for v in m if v) == entry["skin_pixels"], name


def test_the_preview_from_the_vanilla_game():
    vanilla = os.environ.get("VF2_VANILLA_GAME_DIR")
    if not vanilla or not (Path(vanilla) / "Images" / "male_bodies00.png").is_file():
        pytest.skip("VF2_VANILLA_GAME_DIR is not set to the vanilla game (its Images are read)")
    picture = art.preview(Path(vanilla))
    assert 300 < picture.width < 1200 and 100 < picture.height < 600
    assert picture.bbox() is not None
    with pytest.raises(art.PreviewError):
        art.preview(ROOT / "no such game folder")
