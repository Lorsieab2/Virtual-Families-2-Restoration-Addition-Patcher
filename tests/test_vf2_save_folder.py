"""Custom Save Folder, the patcher side (src/vf2_save_folder.py): the Virtual Villagers patcher's src/vv_save_folder.py
with this game's names, as the Virtual Families 1 patcher's patcher/vf1_save_folder.py (the owner, 2026-12-11: "all
patchers MUST use the SAME APPROACH!"). No DLL is built or loaded here; every folder is a temp folder, so nothing reads
or writes the player's Documents.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "work"))
import offline_vf2_patcher as patcher  # noqa: E402
import vf2_close_check as close_check  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_folder as sf  # noqa: E402

STEM = "Virtual Families 2 - Modded"


@pytest.fixture(autouse=True)
def _no_remembered_roots():
    sf.remember_roots([])
    yield
    sf.remember_roots([])


def _copy(tmp_path: Path, exe_name: str = STEM + ".exe") -> Path:
    game = tmp_path / "game"
    (game / sf.PATCHER_FILES_FOLDER).mkdir(parents=True)
    exe = game / exe_name
    exe.write_bytes(b"MZ")
    (game / sf.PATCHER_FILES_FOLDER / sf.COMPANION).write_bytes(b"MZ")
    return exe


def test_the_names_are_this_patchers():
    assert sf.PATCHER_FILES_FOLDER == "Virtual Families 2 Patcher Files"
    assert sf.COMPANION == "VF2 Save Folder.dll" and sf.CHOICE_FILE == "VF2 Save Folder.txt"
    assert sf.LOG_FILE == "VF2 Save Folder Log.txt" and sf.SWITCH_LOG == "VF2 Save Folder Switch Log.txt"
    assert sf.BACKUPS == "Save Folder Backups" and sf.ROOT_LIMIT == 150
    assert patcher.save_folder_choice_path() == "Virtual Families 2 Patcher Files/VF2 Save Folder.txt"


def test_the_stem_is_cut_at_the_first_dot():
    assert sf.exe_stem(STEM + " B2.1.exe") == STEM + " B2"
    assert sf.exe_stem(r"C:\x.y\%s.exe" % STEM) == STEM
    assert sb.exe_save_folder_name(STEM + " B2.1.exe") == STEM + " B2"
    assert patcher.manifest_output_save_folder_name({}, STEM + " B2.1.exe") == STEM + " B2"


def test_no_choice_file_means_documents(tmp_path):
    exe = _copy(tmp_path)
    docs = tmp_path / "Documents"
    assert sf.read_choice(exe) == sf.Choice(None)
    assert sf.save_folder_for(exe, docs) == docs / "LDW" / STEM
    assert close_check.save_folder_for(exe, docs) == docs / "LDW" / STEM


def test_the_choice_file_holds_the_root_and_the_game_adds_ldw_and_its_name(tmp_path):
    exe = _copy(tmp_path)
    written = sf.write_choice(sf.patcher_files_folder(exe), "D:\\My Saves\\\\")
    assert Path(sf.shown(written)) == sf.choice_path(exe)
    text = Path(sf.shown(written)).read_text(encoding="utf-8")
    assert "version=1\n" in text and "folder=D:\\My Saves\n" in text
    assert sf.read_choice(exe) == sf.Choice(Path(r"D:\My Saves"))
    assert sf.save_folder_for(exe, tmp_path) == Path(r"D:\My Saves\LDW") / STEM
    assert close_check.save_folder_for(exe, tmp_path) == Path(r"D:\My Saves\LDW") / STEM


def test_an_empty_folder_line_is_the_default_and_a_bad_file_is_not_usable(tmp_path):
    exe = _copy(tmp_path)
    sf.write_choice(sf.patcher_files_folder(exe), None)
    assert sf.read_choice(exe) == sf.Choice(None)
    for data in (b"folder=D:\\x\n", b"version=2\nfolder=D:\\x\n", b"\xff\xfe", b"version=1\nfolder=relative\n"):
        sf.choice_path(exe).write_bytes(data)
        assert sf.read_choice(exe) == sf.Choice(None, usable=False)
    sf.choice_path(exe).write_bytes(b"\xef\xbb\xbf; note\r\nversion=1\r\nfolder=E:\\\r\n")
    assert sf.read_choice(exe) == sf.Choice(Path("E:\\"))


def test_normalize_root_refuses_what_the_game_cannot_use():
    assert sf.normalize_root("D:") == Path("D:\\")
    assert sf.normalize_root("D:/Saves/") == Path(r"D:\Saves")
    for bad in ("Saves", r"D:\a|b", "D:\\" + "x" * 160, r"\\?\D:\x"):
        with pytest.raises(sf.SaveRootError):
            sf.normalize_root(bad)


def test_check_root_makes_and_writes_and_refuses_ldw_and_the_game_folder(tmp_path):
    root, warnings = sf.check_root(tmp_path / "Saves")
    assert root == tmp_path / "Saves" and root.is_dir() and not list(root.iterdir())
    assert sf.CLOUD_NOTE not in warnings
    with pytest.raises(sf.SaveRootError):
        sf.check_root(tmp_path / "Saves" / "LDW")
    with pytest.raises(sf.SaveRootError):
        sf.check_root(tmp_path / "game" / "inside", game_folders=[tmp_path / "game"])


def test_a_onedrive_folder_gets_the_one_line_note(tmp_path, monkeypatch):
    monkeypatch.setenv("OneDrive", str(tmp_path / "OneDrive"))
    _root, warnings = sf.check_root(tmp_path / "OneDrive" / "Saves")
    assert warnings == [sf.CLOUD_NOTE]


def test_the_save_tools_look_in_remembered_roots_and_skip_backups(tmp_path):
    docs, picked = tmp_path / "Documents", tmp_path / "Picked"
    (docs / "LDW" / STEM).mkdir(parents=True)
    (docs / "LDW" / "Virtual Families").mkdir()                       # the first game: never listed
    (picked / "LDW" / STEM).mkdir(parents=True)
    (picked / "LDW" / sf.BACKUPS / (STEM + " 2026-12-11 10-00")).mkdir(parents=True)
    assert sb.find_save_folders(docs) == [docs / "LDW" / STEM]
    sf.remember_roots([str(picked), str(picked) + "\\", "not a root"])
    assert sf.remembered_roots() == [picked]
    found = sb.find_save_folders(docs)
    assert sorted(found) == sorted([docs / "LDW" / STEM, picked / "LDW" / STEM])
    labels = [sf.folder_label(f, found) for f in found]
    assert len(set(labels)) == 2
    assert sf.is_backup_folder(picked / "LDW" / sf.BACKUPS / "x")
    assert not sf.is_backup_folder(picked / "LDW" / STEM)
    # the backups' folder name never matches the scan's prefix
    assert not sf.BACKUPS.casefold().startswith(sb.GAME_TITLE.casefold())
    assert sb.find_save_folders(None) == [picked / "LDW" / STEM]   # no Documents: the picked roots still


def _folder(path: Path, files: dict[str, bytes]) -> Path:
    for rel, data in files.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_bytes(data)
    return path


def test_a_switch_copies_everything_and_verifies_and_leaves_the_originals(tmp_path):
    old = _folder(tmp_path / "a" / "LDW" / "G", {"Virtual Families 21.ldw": b"one", "ldwLog.txt": b"log",
                                                 "Virtual Families 2 Patcher Data/x.dat": b"data"})
    new = tmp_path / "b" / "LDW" / "G"
    lines: list[str] = []
    plan = sf.plan_switch(old, new)
    assert plan.clashes == [] and len(plan.files) == 3
    result = sf.apply_switch(plan, log=lines.extend)
    assert sorted(map(str, result.copied)) == sorted(map(str, plan.files)) and result.backup is None
    for rel in plan.files:                      # relative to LDW: the same layout under the new one
        assert (new.parent / rel).read_bytes() == (old.parent / rel).read_bytes()
    assert (old / "Virtual Families 21.ldw").read_bytes() == b"one"
    assert lines and "3 file(s)" in lines[0]


def test_a_clash_is_backed_up_first_then_replaced_or_kept(tmp_path):
    old = _folder(tmp_path / "a" / "LDW" / "G", {"s1.ldw": b"new", "s2.ldw": b"only here"})
    for keep, expected in ((sf.KEEP_COPIED, b"new"), (sf.KEEP_EXISTING, b"there")):
        root = tmp_path / keep
        new = _folder(root / "LDW" / "G", {"s1.ldw": b"there"})
        plan = sf.plan_switch(old, new)
        assert plan.clashes == [Path("G", "s1.ldw")]
        assert plan.backup.parent == root / "LDW" / sf.BACKUPS and plan.backup.name.startswith("G ")
        assert sf.clash_lines(plan)[0].startswith("s1.ldw: being copied ")
        result = sf.apply_switch(plan, keep)
        assert (new / "s1.ldw").read_bytes() == expected
        assert (new / "s2.ldw").read_bytes() == b"only here"
        assert (plan.backup / "G" / "s1.ldw").read_bytes() == b"there"      # the backup keeps the LDW layout
        assert result.backup == plan.backup
        assert result.kept == ([Path("G", "s1.ldw")] if keep == sf.KEEP_EXISTING else [])


def test_a_failed_copy_raises_and_names_the_folder_still_in_use(tmp_path, monkeypatch):
    old = _folder(tmp_path / "a" / "LDW" / "G", {"s1.ldw": b"one"})
    plan = sf.plan_switch(old, tmp_path / "b" / "LDW" / "G")

    def fail(_source, _destination):
        raise OSError("disk full")

    monkeypatch.setattr(sf, "_copy_verified", fail)
    with pytest.raises(sf.SwitchError) as caught:
        sf.apply_switch(plan)
    assert "NOT changed" in str(caught.value) and str(old) in str(caught.value)


def test_the_switch_log_and_last_problem_live_beside_the_companion(tmp_path):
    exe = _copy(tmp_path)
    sf.switch_log(exe, ["Switch: a -> b"])
    log = sf.patcher_files_folder(exe) / sf.SWITCH_LOG
    assert "Switch: a -> b" in log.read_text(encoding="utf-8")
    assert sf.last_problem(exe) is None
    (sf.patcher_files_folder(exe) / sf.LOG_FILE).write_text("first\nthe drive was not there\n\n", encoding="utf-8")
    assert sf.last_problem(exe) == "the drive was not there"


# ===================================================================== the apply
def _bundle(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    original = b"\x00\x01\x03\x04"
    (game / "Virtual Families 2.exe").write_bytes(original)
    (tmp_path / "payload").mkdir()
    (tmp_path / "payload" / "other.txt").write_bytes(b"other")
    manifest = {
        "manifest_version": 1, "name": "save folder test",
        "settings": [{"id": "fix_vanilla_game_bugs", "label": "Fix", "default": True, "category": "optional"}],
        "target_files": [{"path": "Virtual Families 2.exe", "sha256": hashlib.sha256(original).hexdigest(),
                          "size": len(original)}],
        "patches": [],
        "asset_patches": [{"file_path": "other.txt", "source_path": "payload/other.txt",
                           "source_sha256": hashlib.sha256(b"other").hexdigest(), "source_size": 5,
                           "overwrite_existing": True, "allow_missing_target": True}],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return game, path


def _apply(*argv):
    args = patcher.build_parser().parse_args(["apply", *argv])
    assert args.func(args) == 0


def test_an_apply_writes_no_choice_and_keeps_a_copys_choice_byte_for_byte(tmp_path):
    game, manifest = _bundle(tmp_path)
    choice = game / sf.PATCHER_FILES_FOLDER / sf.CHOICE_FILE
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest))
    assert not choice.exists()                                                   # nothing chosen: Documents
    kept = b"; the player's own note\r\nversion=1\r\nfolder=D:\\My Saves\r\n"
    choice.parent.mkdir(parents=True, exist_ok=True)
    choice.write_bytes(kept)
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest))
    assert choice.read_bytes() == kept
    _apply("--output-dir", str(game), "--manifest", str(manifest))                    # reconfiguring
    assert choice.read_bytes() == kept


def test_the_choice_helpers(tmp_path):
    out = tmp_path / "copy"
    assert patcher.read_save_folder_choice(None) is None
    assert patcher.read_save_folder_choice(out) is None
    log: list = []
    patcher.keep_save_folder_choice(out, None, log)
    assert not (out / sf.PATCHER_FILES_FOLDER / sf.CHOICE_FILE).exists() and log[-1]["status"] == "none"
    patcher.keep_save_folder_choice(out, b"version=1\nfolder=E:\\\n", log)
    assert patcher.read_save_folder_choice(out) == b"version=1\nfolder=E:\\\n"
    assert log[-1]["kind"] == "save_folder_choice" and log[-1]["status"] == "kept"


def test_the_apply_and_the_tools_take_the_save_roots_from_the_local_settings(tmp_path):
    import offline_vf2_patcher_gui as gui
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"other": 1}), encoding="utf-8")
    assert gui.load_save_roots(settings) == []
    gui.save_save_roots([r"D:\A", r"E:\B"], settings)
    assert gui.load_save_roots(settings) == [r"D:\A", r"E:\B"]
    assert json.loads(settings.read_text(encoding="utf-8"))["other"] == 1
    assert gui.SAVE_ROOTS_KEY == "save_roots"


def test_the_modded_copy_is_found_in_the_output_folder(tmp_path):
    import vf2_tools_gui as tools
    assert tools.modded_copy_exe("") is None
    game = tmp_path / "game"
    game.mkdir()
    (game / "Virtual Families 2.exe").write_bytes(b"MZ")
    assert tools.modded_copy_exe(game) is None                          # no patcher files folder: not patched
    (game / sf.PATCHER_FILES_FOLDER).mkdir()
    (game / (STEM + " B2.exe")).write_bytes(b"MZ")
    assert tools.modded_copy_exe(game) == game / (STEM + " B2.exe")


def test_the_save_folder_window_opens_on_the_copy(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception as exc:
        pytest.skip(f"no display available for Tk ({exc})")
    root.withdraw()
    try:
        import vf2_save_folder_window as window
        exe = _copy(tmp_path)
        monkeypatch.setattr(sf, "documents_folder", lambda: tmp_path / "Documents")
        dialog = window.open_save_folder(root, exe)
        assert dialog.title() == "Save Folder" and dialog._vf2_exe_var.get() == str(exe)
        assert str(tmp_path / "Documents" / "LDW" / STEM) in window.describe(exe, tmp_path / "Documents")
        dialog.destroy()
    finally:
        root.destroy()


def test_apply_ships_the_companion_through_the_manifest_and_keeps_the_choice():
    import export_offline_patch_bundle as X
    assert X.SAVE_FOLDER_DLL_NAME == sf.COMPANION
    assert os.path.normcase(patcher.save_folder_choice_path()).endswith(os.path.normcase(sf.CHOICE_FILE))
    source = Path(patcher.__file__).read_text(encoding="utf-8")
    assert "kept_save_folder = read_save_folder_choice(output_dir)" in source
    assert "keep_save_folder_choice(output_dir, kept_save_folder, process_log)" in source
