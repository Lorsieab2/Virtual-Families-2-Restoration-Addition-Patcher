"""Long paths in the save tools (src/vf2_long_paths.py; the Virtual Villagers patcher's src/vv_long_paths.py).

A save folder deeper than MAX_PATH (260 characters) must still back up, restore, copy, move and delete a slot and make
the repair backup. Windows refuses such a path unless long paths are turned on for the whole machine; the machines
the tests run on may have them on, so `no_long_paths` stands in for one that does not: every file call handed an
ordinary path past 259 characters fails, as Windows' own does there, and only the \\\\?\\ form gets through.

Every test works on a temp copy: Copy Player Slot's fake save folder (tests/test_copy_slot.py Base, built from
tests/fixtures/vf2_saves), moved deep; a stand-in takes the Recycle Bin's place. No owner save, game, process or
Recycle Bin is touched.
"""
from __future__ import annotations

import builtins
import errno
import io
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import offline_vf2_patcher as vp  # noqa: E402
import test_copy_slot as tc  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_delete_slot as ds  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_move_slot as ms  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_folder as sf  # noqa: E402
import vf2_save_reader as r  # noqa: E402

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ form is Windows'")
PREFIX = "\\\\?\\"
LIMIT = 259                   # the longest path Windows takes without long paths turned on
WHEN = tc.WHEN
LATER = datetime(2026, 10, 31, 13, 0, 0)
SAVE = {n: r.save_file_name(n) for n in range(6)}


def L(path) -> Path:
    return lp.long_path(path, force=True)


def _too_long(value) -> bool:
    if isinstance(value, int):
        return False                         # a file descriptor
    try:
        text = os.fspath(value)
    except TypeError:
        return False
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return not text.startswith(PREFIX) and len(os.path.abspath(text)) > LIMIT


def no_long_paths(monkeypatch) -> None:
    """From here on the test runs as on a machine without long paths: a file call handed an ordinary path past 259
    characters fails (os.path's questions answer False), as Windows' own do there."""
    def refusing(real, count=1):
        def call(*args, **kwargs):
            for value in args[:count]:
                if _too_long(value):
                    raise OSError(errno.ENAMETOOLONG, "The filename or extension is too long", os.fspath(value))
            return real(*args, **kwargs)
        return call

    def answering_no(real):
        def call(value, *args, **kwargs):
            return False if _too_long(value) else real(value, *args, **kwargs)
        return call

    for name in ("stat", "lstat", "open", "scandir", "listdir", "mkdir", "rmdir", "unlink", "remove", "utime", "chmod"):
        monkeypatch.setattr(os, name, refusing(getattr(os, name)))
    for name in ("rename", "replace"):
        monkeypatch.setattr(os, name, refusing(getattr(os, name), 2))
    for name in ("exists", "lexists", "isfile", "isdir", "islink"):
        monkeypatch.setattr(os.path, name, answering_no(getattr(os.path, name)))
    monkeypatch.setattr(io, "open", refusing(io.open))
    monkeypatch.setattr(builtins, "open", refusing(builtins.open))
    try:
        import _winapi
    except ImportError:
        return
    if hasattr(_winapi, "CopyFile2"):
        monkeypatch.setattr(_winapi, "CopyFile2", refusing(_winapi.CopyFile2, 2))


def tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): L(p).read_bytes() for p in lp.rglob(folder, "*") if L(p).is_file()}


@pytest.fixture
def short():
    """Copy Player Slot's fake save folder (Save 1 with its previous save and every per-slot file, Save 2, the
    settings), in a temp folder of its own."""
    base = tc.Base()
    base.setUp()
    yield base.folder
    base.doCleanups()


@pytest.fixture
def deep(short, tmp_path):
    """The same save folder, moved so that the folder itself is past MAX_PATH: every file in it, and every backup, is
    deeper still."""
    base = tmp_path / "deep"
    while len(str(base)) < 240:
        base = base / ("a deep folder " + "d" * 36)
    target = base / "LDW" / short.name
    os.makedirs(L(target.parent))
    os.rename(L(short), L(target))
    assert len(str(target)) > 260
    return target


# ------------------------------------------------------------------ the helper


@windows_only
def test_long_path_drive_unc_already_prefixed_and_relative(tmp_path, monkeypatch):
    assert str(L("C:\\a\\b")) == "\\\\?\\C:\\a\\b"
    assert str(L("C:/a/./b/../c")) == "\\\\?\\C:\\a\\c"        # made whole first: \\?\ takes no "/" or ".."
    assert str(L("\\\\server\\share\\x")) == "\\\\?\\UNC\\server\\share\\x"
    for already in ("\\\\?\\C:\\a\\b", "\\\\?\\UNC\\server\\share\\x"):
        assert str(lp.long_path(already)) == already and str(L(already)) == already
    long = "C:\\" + "x" * 250
    assert str(lp.long_path(long)) == PREFIX + long                 # long enough to need it: made long by itself
    assert str(lp.long_path("\\\\server\\share\\" + "x" * 250)) == "\\\\?\\UNC\\server\\share\\" + "x" * 250
    monkeypatch.chdir(tmp_path)
    assert L("rel\\x") == Path(PREFIX + str(tmp_path / "rel" / "x"))
    deep_relative = "\\".join(["r" * 50] * 4)
    assert lp.long_path(deep_relative) == Path(PREFIX + str(tmp_path / deep_relative))


@windows_only
def test_the_ordinary_form_comes_back_for_the_player():
    for path in ("C:\\a\\b", "\\\\server\\share\\x"):
        assert lp.plain_path(L(path)) == Path(path) and lp.plain_path(path) == Path(path)
    assert lp.shown_path("see \\\\?\\C:\\a and \\\\?\\UNC\\s\\h") == "see C:\\a and \\\\s\\h"
    error = FileNotFoundError(2, "gone", str(L("C:\\a\\b")))            # quotes its path as repr() does
    assert lp.shown_path(error) == str(FileNotFoundError(2, "gone", "C:\\a\\b"))
    assert lp.resolve_path(L("C:\\a\\b")) == Path("C:\\a\\b").resolve()
    # One helper: the patcher's are the same functions, and Save Folder's is it, made long whatever the length.
    assert vp.long_path is lp.long_path and vp.plain_path is lp.plain_path and vp.resolve_path is lp.resolve_path
    assert sf.long_path("C:\\a") == Path("\\\\?\\C:\\a") and sf.shown is lp.shown_path


def test_short_paths_are_left_as_they_are(tmp_path, monkeypatch):
    short = tmp_path / "f"
    assert lp.long_path(short) == short and lp.long_path(str(short)) == short
    monkeypatch.chdir(tmp_path)
    assert lp.long_path("f\\x") == Path("f\\x")                     # not even made absolute: as before


def test_listings_give_ordinary_paths_under_the_folder_as_given(tmp_path, monkeypatch):
    (tmp_path / "f" / "sub").mkdir(parents=True)
    (tmp_path / "f" / "a.txt").write_text("a")
    (tmp_path / "f" / "sub" / "b.txt").write_text("b")
    monkeypatch.chdir(tmp_path)
    assert sorted(lp.iterdir("f")) == [Path("f/a.txt"), Path("f/sub")]
    assert list(lp.glob(Path("f"), "*.txt")) == [Path("f/a.txt")]
    assert sorted(lp.rglob("f", "*.txt")) == [Path("f/a.txt"), Path("f/sub/b.txt")]
    with pytest.raises(OSError):
        lp.iterdir(tmp_path / "missing")          # at once, as Path.iterdir


@windows_only
def test_the_stand_in_refuses_what_windows_refuses(deep, monkeypatch):
    no_long_paths(monkeypatch)
    save = deep / SAVE[1]
    with pytest.raises(OSError):
        save.read_bytes()
    assert not save.exists() and not deep.is_dir()
    assert L(save).read_bytes() and lp.long_path(save).read_bytes() and L(deep).is_dir()


# ------------------------------------------------------------------ the save tools in a deep folder


@windows_only
def test_back_up_restore_and_delete_a_backup_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    before = tree(deep)
    result = sb.back_up_save_folder(deep, processes=tc.NoGame(), now=WHEN)
    backup = result.backup_folder
    assert backup.parent == deep / sb.BACKUPS_FOLDER and PREFIX not in str(backup)    # the ordinary form
    assert result.file_count == len(before) and set(tree(backup)) == set(before)
    assert [info.path for info in sb.list_backups(deep)] == [backup]
    # Restore one slot: the save changed since is put back from the backup.
    L(deep / SAVE[2]).write_bytes(b"changed since")
    restored = sb.restore_backup(deep, backup, slot=2, processes=tc.NoGame(), now=LATER)
    assert Path(SAVE[2]) in restored.plan.replace
    assert L(deep / SAVE[2]).read_bytes() == tree(backup)[SAVE[2]]
    safety = restored.before_restore.backup_folder
    assert L(safety / SAVE[2]).read_bytes() == b"changed since" and PREFIX not in str(safety)
    sb.delete_backup(deep, backup)
    assert not L(backup).exists() and [info.path for info in sb.list_backups(deep)] == [safety]


@windows_only
def test_copy_and_move_a_slot_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    before = tree(deep)
    result = cs.copy_slot(deep, 1, 4, "The Copies", processes=tc.NoGame(), now=WHEN)
    after = tree(deep)
    assert r.parse_family_save(after[SAVE[4]]).nickname == "The Copies"
    assert cs.same_but_name(before[SAVE[1]], after[SAVE[4]], "The Copies")
    logs = f"{tc.PATCHER}/Save 4/Logs/Family History/"
    old_log = before[f"{tc.PATCHER}/Save 1/Logs/Family History/Family History 1.txt"]
    assert after[logs + "Family History 1.txt"] == old_log.replace(b"(Save 1)", b"(Save 4)")
    assert any(info.before_copy for info in sb.list_backups(deep))
    assert PREFIX not in repr(result)
    moved = ms.move_slot(deep, 2, 5, processes=tc.NoGame(), now=LATER)
    after = tree(deep)
    assert SAVE[2] not in after
    assert r.parse_family_save(after[SAVE[5]]).nickname == r.parse_family_save(before[SAVE[2]]).nickname
    assert PREFIX not in repr(moved)


@windows_only
def test_delete_a_slot_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    handed: list[Path] = []
    place = deep.parents[1] / "bin"

    def recycle(paths):
        """The Recycle Bin stand-in: it is handed the ordinary paths and moves each away."""
        for path in paths:
            assert PREFIX not in str(path) and L(path).exists()
            handed.append(Path(path))
            os.makedirs(L(place), exist_ok=True)
            os.rename(L(path), L(place / f"{len(handed)}-{Path(path).name}"))

    plan = ds.plan_delete(deep, 1)
    assert plan.files
    result = ds.delete_slot(deep, 1, processes=tc.NoGame(), now=WHEN, expected=plan.signature(), recycle=recycle)
    assert result.problem is None and sorted(result.recycled) == sorted(plan.files)
    assert not L(deep / SAVE[1]).exists() and L(deep / SAVE[2]).is_file()
    settings = r.parse_settings(L(deep / SAVE[0]).read_bytes())
    assert not settings.slot_in_use[0] and settings.slot_in_use[1]
    assert not L(deep / tc.PATCHER / "Save 1" / "Logs").exists()          # the emptied folders are removed too


@windows_only
def test_the_repair_backup_past_max_path(deep, monkeypatch):
    import test_log_tools as tlt
    monkeypatch.setattr(lt, "KINDS", tuple(k for k in lt.KINDS if not k.addition))
    data = tlt.with_value(tlt.fixture(), 0, 0x0C, 150)        # a health past its range: Reset values repairs it
    L(deep / SAVE[1]).write_bytes(data)
    no_long_paths(monkeypatch)
    assert "reset_values" in {fix.id for fix in lt.check(deep, 1).repairs}
    result = lt.repair(deep, 1, {"reset_values"}, processes=tlt.Processes(), now=WHEN)
    assert [fix.id for fix in result.done] == ["reset_values"]
    assert L(deep / SAVE[1]).read_bytes() != data
    backups = sb.list_backups(deep)
    assert len(backups) == 1 and backups[0].before_repair
    assert L(backups[0].path / SAVE[1]).is_file() and PREFIX not in str(backups[0].path)
    assert "reset_values" not in {fix.id for fix in lt.check(deep, 1).repairs}


# ------------------------------------------------------------------ short paths: as before


def test_short_paths_read_and_show_as_before(short, monkeypatch):
    no_long_paths(monkeypatch)                     # never bites a short path
    result = sb.back_up_save_folder(short, processes=tc.NoGame(), now=WHEN)
    assert result.backup_folder == short / sb.BACKUPS_FOLDER / "Backup 2026-10-31 12-00-00"
    assert [info.path for info in sb.list_backups(short)] == [result.backup_folder]
    assert sorted(lp.iterdir(short)) == sorted(short.iterdir())
    missing = short.parent / "Not There"
    with pytest.raises(sb.BackupError) as raised:
        sb.copy_save_folder(missing)
    assert str(raised.value) == f"The save folder does not exist: {missing}"
