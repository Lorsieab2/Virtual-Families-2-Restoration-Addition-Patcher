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
import dataclasses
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


L = lp.long_path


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


def _refused(value) -> OSError:
    """What Windows raises for an ordinary path past MAX_PATH when long paths are off: ERROR_PATH_NOT_FOUND."""
    return OSError(errno.ENOENT, "The system cannot find the path specified", os.fspath(value), 3)


def exists_as_312(path) -> bool:
    """Path.exists() as Python 3.12 has it (the tests' CI runs 3.12): os.stat, with only these errors meaning "no"."""
    try:
        os.stat(path)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP) or \
                getattr(exc, "winerror", None) in (21, 123, 1921):
            return False
        raise
    return True


def no_long_paths(monkeypatch) -> None:
    """From here on the test runs as on a machine without long paths, whatever this machine's own setting: a file call
    handed an ordinary path past 259 characters fails as Windows' own do there, with ERROR_PATH_NOT_FOUND
    (FileNotFoundError, WinError 3), and os.path's questions and os.access answer False. The stand-in decides by the path's length
    alone; it never asks Windows."""
    def refusing(real, count=1):
        def call(*args, **kwargs):
            for value in args[:count]:
                if _too_long(value):
                    raise _refused(value)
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
    monkeypatch.setattr(os, "access", answering_no(os.access))      # "no", as for a read-only file
    monkeypatch.setattr(io, "open", refusing(io.open))
    monkeypatch.setattr(builtins, "open", refusing(builtins.open))
    try:
        import _winapi
    except ImportError:
        return
    if hasattr(_winapi, "CopyFile2"):
        monkeypatch.setattr(_winapi, "CopyFile2", refusing(_winapi.CopyFile2, 2))


def prefixed(value) -> list[str]:
    """Every path or text in ``value`` (a tool's result, at any depth) in the \\\\?\\ form: as str() writes it
    ("\\\\?\\C:\\...") or as pathlib's repr() and as_posix() do ("//?/C:/...")."""
    found: list[str] = []

    def visit(item, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(item, (str, os.PathLike)):
            text = os.fspath(item)
            if isinstance(text, str) and (PREFIX in text or "//?/" in text.replace("\\", "/")):
                found.append(text)
        elif isinstance(item, dict):
            for key, inner in item.items():
                visit(key, depth + 1)
                visit(inner, depth + 1)
        elif isinstance(item, (list, tuple, set, frozenset)):
            for inner in item:
                visit(inner, depth + 1)
        elif dataclasses.is_dataclass(item) and not isinstance(item, type):
            for field in dataclasses.fields(item):
                visit(getattr(item, field.name), depth + 1)

    visit(value)
    return found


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
    for already in ("\\\\?\\C:\\a\\b", "\\\\?\\UNC\\server\\share\\x", "\\\\.\\pipe\\x"):
        assert str(L(already)) == already                           # as it is: already the form Windows takes
    monkeypatch.chdir(tmp_path)
    assert L("rel\\x") == Path(PREFIX + str(tmp_path / "rel" / "x"))
    assert L(Path("rel")) == L(tmp_path / "rel")
    # Every path, short or long, gets the prefix (the Virtual Villagers patcher's rule).
    assert L(tmp_path / "f") == Path(PREFIX + str(tmp_path / "f"))
    assert L("C:\\" + "x" * 300) == Path(PREFIX + "C:\\" + "x" * 300)
    assert lp.LIMIT == 259 and not lp.too_long("C:\\" + "x" * 256) and lp.too_long("C:\\" + "x" * 257)
    assert lp.too_long(L("C:\\" + "x" * 257)) and not lp.too_long(L("C:\\x"))   # measured without the prefix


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
    # What the patcher shows and logs stays ordinary though its file calls use the prefix.
    assert str(vp.PatchError(f"Could not read {L('C:\\a\\b')}")) == "Could not read C:\\a\\b"
    shown, log = [], []
    vp.emit_progress(type("Args", (), {"progress_callback": shown.append})(), f"Reading {L('C:\\a')}")
    vp.log_process_event(log, phase="apply", kind="copy", status="ok", source_path=str(L("C:\\a")), count=1)
    assert shown == ["Reading C:\\a"] and log[0]["source_path"] == "C:\\a" and log[0]["count"] == 1
    assert sf.long_path("C:\\a") == Path("\\\\?\\C:\\a") and sf.shown is lp.shown_path


@windows_only
def test_an_8_3_short_name_works_in_every_form(tmp_path):
    """A folder named by its 8.3 short name (as a CI runner's C:\\Users\\RUNNER~1): prefixed, back, shown, read."""
    import ctypes
    folder = tmp_path / "a folder with a long name"
    folder.mkdir()
    (folder / "file.txt").write_text("x")
    buffer = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(folder), buffer, 1024) or buffer.value == str(folder):
        pytest.skip("this drive makes no 8.3 names")
    short = Path(buffer.value)
    assert "~" in short.name and L(short) == Path(PREFIX + str(short)) and lp.plain_path(L(short)) == short
    assert lp.plain_path(L(short).as_posix()) == short and lp.shown_path(repr(L(short))) == repr(short)
    assert (L(short) / "file.txt").read_text() == "x"
    assert lp.resolve_path(short) == folder.resolve() and lp.resolve_path(L(short)) == folder.resolve()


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
    with pytest.raises(FileNotFoundError) as refused:
        save.read_bytes()
    assert refused.value.winerror == 3 and refused.value.errno == errno.ENOENT
    assert not save.exists() and not deep.is_dir() and not save.is_file()
    assert not exists_as_312(save) and not exists_as_312(deep)          # Python 3.12's rule says "no" too
    assert exists_as_312(L(save)) and exists_as_312(L(deep))
    assert L(save).read_bytes() and lp.long_path(save).read_bytes() and L(deep).is_dir()


# ------------------------------------------------------------------ the save tools in a deep folder


@windows_only
def test_back_up_restore_and_delete_a_backup_past_max_path(deep, monkeypatch):
    no_long_paths(monkeypatch)
    before = tree(deep)
    result = sb.back_up_save_folder(deep, processes=tc.NoGame(), now=WHEN)
    backup = result.backup_folder
    assert backup.parent == deep / sb.BACKUPS_FOLDER and PREFIX not in str(backup)    # the ordinary form
    # Every file's place in the backup is past 259 characters: each is kept under a short name in its Long Paths
    # folder (the Virtual Villagers patcher's rule; tests/test_backup_long_places.py), at its own place for the list
    # and the restore.
    contents = sb.backup_contents(backup)
    assert result.file_count == len(before) and {p.as_posix() for p in contents} == set(before)
    assert {path.parent.name for path in contents.values()} == {sb.LONG_PATHS}
    assert [info.path for info in sb.list_backups(deep)] == [backup]
    # Restore one slot: the save changed since is put back from the backup.
    L(deep / SAVE[2]).write_bytes(b"changed since")
    restored = sb.restore_backup(deep, backup, slot=2, processes=tc.NoGame(), now=LATER)
    assert Path(SAVE[2]) in restored.plan.replace
    assert L(deep / SAVE[2]).read_bytes() == L(contents[Path(SAVE[2])]).read_bytes()
    safety = restored.before_restore.backup_folder
    assert L(sb.backup_contents(safety)[Path(SAVE[2])]).read_bytes() == b"changed since"
    assert PREFIX not in str(safety)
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
    settings = L(deep / SAVE[0]).read_bytes()
    result = ds.delete_slot(deep, 1, processes=tc.NoGame(), now=WHEN, expected=plan.signature(), recycle=recycle)
    # Every file here is past MAX_PATH, which the Recycle Bin cannot take: none is handed to it, every one stays
    # (never deleted for good), and the settings are left as they are, since the save is still there.
    assert handed == [] and result.recycled == [] and sorted(result.not_recycled) == sorted(plan.files)
    assert L(deep / SAVE[1]).is_file() and L(deep / SAVE[0]).read_bytes() == settings


@windows_only
def test_the_recycle_bin_refuses_a_path_it_cannot_take_and_touches_nothing(deep):
    import vf2_translations as tr
    save1 = deep / SAVE[1]

    def shell(_op):
        raise AssertionError("Windows' shell is never handed a path it cannot take")

    with pytest.raises(OSError) as raised:
        tr.recycle([save1], operation=shell)
    assert str(raised.value) == ("The Recycle Bin cannot take a path of 260 characters or more, so nothing was moved: "
                                 + save1.name)
    assert L(save1).is_file()


@windows_only
def test_a_file_the_recycle_bin_cannot_take_is_left_listed_and_logged(deep, monkeypatch):
    """Delete Player Slot as the Virtual Villagers patcher's: the file stays, never deleted for good; the message
    names the first 25 and "...and N more", the Run Log every one by its full path."""
    import vf2_translations as tr
    for n in range(30):                                                  # more than the message names
        path = deep / tc.PATCHER / "Save 1" / "Logs" / "More" / f"note {n:02}.txt"
        os.makedirs(L(path.parent), exist_ok=True)
        L(path).write_bytes(b"kept")
    no_long_paths(monkeypatch)

    def shell(_op):
        raise AssertionError("Windows' shell is never handed a path it cannot take")

    plan = ds.plan_delete(deep, 1)
    before = tree(deep)
    result = ds.delete_slot(deep, 1, processes=tc.NoGame(), now=WHEN, expected=plan.signature(),
                            recycle=lambda paths: tr.recycle(paths, operation=shell))
    assert result.recycled == [] and sorted(result.not_recycled) == sorted(plan.files) and len(plan.files) > 25
    assert result.problem == (f"{len(plan.files)} file(s) have a path of 260 characters or more, which the Recycle "
                              "Bin cannot take, so they were left where they are.")
    assert tree(deep) == before                                          # nothing moved, nothing deleted
    shown = ds.left_text(result).splitlines()
    assert shown[:25] == [f"  {p.relative_to(deep)}" for p in result.not_recycled[:25]]
    assert shown[25:] == [f"  ...and {len(plan.files) - 25} more"]
    logged = ds.run_log_text(result)
    assert logged.startswith(f"Delete Player Slot: Save 1 was only partly deleted. {result.problem} 0 file(s) are in "
                             f"the Recycle Bin; {len(plan.files)} are still here:")
    assert all(f"\n  {p}\n" in logged for p in plan.files) and PREFIX not in logged
    gui = (ROOT / "src" / "vf2_tools_gui.py").read_text(encoding="utf-8")
    assert "self._append_log(vf2_delete_slot.run_log_text(result))" in gui and "vf2_delete_slot.left_text(result)" in gui


@windows_only
def test_a_long_file_never_holds_back_its_short_neighbors(short, monkeypatch):
    """A slot whose files are partly 260 characters or more: the short ones go to the Recycle Bin as usual (through
    the real recycle call, with a stand-in for Windows' shell), and only the long ones stay, listed and logged."""
    import ctypes
    import vf2_translations as tr
    folder = short
    nest = folder / f"{tc.PATCHER}/Save 1" / "Logs"
    while len(str(nest)) < 230:
        nest = nest / ("deep " + "d" * 30)
    long_files = [nest / f"a long note {n:02} {'x' * 24}.txt" for n in range(30)]
    for path in long_files:
        os.makedirs(L(path.parent), exist_ok=True)
        L(path).write_bytes(b"kept")
    assert all(lp.too_long(path) for path in long_files)
    no_long_paths(monkeypatch)
    handed: list[Path] = []
    place = folder.parent / "bin"

    def shell(reference):
        """SHFileOperationW's stand-in: moves every path of pFrom (double-NUL ended) into a temp "bin"."""
        at = reference._obj.pFrom
        while name := ctypes.wstring_at(at):
            at += (len(name) + 1) * ctypes.sizeof(ctypes.c_wchar)
            handed.append(Path(name))
            os.makedirs(L(place), exist_ok=True)
            os.rename(L(name), L(place / f"{len(handed)}-{Path(name).name}"))
        return 0

    plan = ds.plan_delete(folder, 1)
    short_files = [path for path in plan.files if not lp.too_long(path)]
    assert short_files and set(long_files) <= set(plan.files)
    result = ds.delete_slot(folder, 1, processes=tc.NoGame(), now=WHEN, expected=plan.signature(),
                            recycle=lambda paths: tr.recycle(paths, operation=shell))
    assert handed and not any(lp.too_long(path) for path in handed)          # Windows is never handed a long one
    assert sorted(result.recycled) == sorted(short_files) and not any(L(path).exists() for path in short_files)
    assert sorted(result.not_recycled) == sorted(long_files)
    assert all(L(path).read_bytes() == b"kept" for path in long_files)       # left, never deleted for good
    assert result.problem == (f"30 file(s) have a path of 260 characters or more, which the Recycle "
                              "Bin cannot take, so they were left where they are.")
    shown = ds.left_text(result).splitlines()
    assert len(shown) == 26 and shown[-1].endswith("...and 5 more")
    logged = ds.run_log_text(result)
    assert all(f"\n  {path}\n" in logged for path in long_files) and PREFIX not in logged


def test_the_message_names_25_files_then_how_many_more(tmp_path):
    for count, more in ((25, None), (26, 1), (40, 15)):
        result = ds.DeleteResult(tmp_path, 1, "Smith", not_recycled=[tmp_path / f"file {n}" for n in range(count)])
        lines = ds.left_text(result).splitlines()
        assert lines[:25] == [f"  file {n}" for n in range(min(count, 25))]
        assert lines[25:] == ([] if more is None else [f"  ...and {more} more"])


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
    assert L(sb.backup_contents(backups[0].path)[Path(SAVE[1])]).is_file()
    assert PREFIX not in str(backups[0].path)
    assert "reset_values" not in {fix.id for fix in lt.check(deep, 1).repairs}


@windows_only
@pytest.mark.parametrize("where", ["short", "deep"])
def test_no_returned_path_is_in_the_prefixed_form(where, request, monkeypatch):
    """Copy, move, back up and restore: every path they return or keep is the ordinary one, short folder or deep."""
    folder = request.getfixturevalue(where)
    no_long_paths(monkeypatch)
    at = [datetime(2026, 10, 31, 15, n, 0) for n in range(5)]
    backup = sb.back_up_save_folder(folder, processes=tc.NoGame(), now=at[0])
    results = [backup, sb.list_backups(folder),
               cs.copy_slot(folder, 1, 4, "The Copies", processes=tc.NoGame(), now=at[1]),
               ms.move_slot(folder, 2, 5, processes=tc.NoGame(), now=at[2])]
    L(folder / SAVE[1]).write_bytes(b"changed since")
    results += [sb.restore_backup(folder, backup.backup_folder, slot=1, processes=tc.NoGame(), now=at[3]),
                sb.list_backups(folder), ds.plan_delete(folder, 4), list(lp.iterdir(folder)),
                list(lp.rglob(folder, "*.ldw")), lp.resolve_path(folder)]
    assert prefixed(results) == []
    assert prefixed([Path(PREFIX + "C:\\a"), {"k": "//?/C:/a"}]) == [PREFIX + "C:\\a", "//?/C:/a"]   # it does look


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


# ------------------------------------------------------------------ the Picture Maker and the Family Tree Maker


def deep_save_folder(tmp_path: Path, fixture: str, slot: int, data: bytes | None = None) -> Path:
    """A save folder past MAX_PATH holding one fixture save (tests/fixtures/vf2_saves) in ``slot``."""
    import gzip
    base = tmp_path / "deep"
    while len(str(base)) < 240:
        base = base / ("a deep folder " + "d" * 36)
    folder = base / "LDW" / "Virtual Families 2"
    os.makedirs(L(folder))
    fixtures = ROOT / "tests" / "fixtures" / "vf2_saves"
    save = data if data is not None else gzip.decompress((fixtures / fixture).read_bytes())
    L(folder / r.save_file_name(slot)).write_bytes(save)
    assert len(str(folder)) > 260
    return folder


def test_the_picture_maker_reads_a_save_and_its_outfits_file_past_max_path(tmp_path, monkeypatch):
    """Picture Studio's "saved" list (vf2_picture_maker.saved_items) reads the save and its Outfit Pictures file
    ("Virtual Families 2 Patcher Data\\Outfits") through vf2_long_paths: a tray outfit keeps its own picture."""
    import gzip
    import test_picture_maker as tpm
    import vf2_people_pictures as pp
    import vf2_picture_maker as pm
    base = gzip.decompress((ROOT / "tests" / "fixtures" / "vf2_saves" / "one_generation_slot3.ldw.gz").read_bytes())
    save = tpm._tray_save(base, {2: pp.MALE_OUTFIT, 3: pp.FEMALE_OUTFIT}, male=33, female=48)
    folder = deep_save_folder(tmp_path, "", 3, save)
    sidecar = pp.outfit_sidecar_path(folder, 3)
    os.makedirs(L(sidecar.parent))
    L(sidecar).write_bytes(tpm._sidecar(save, [-1, -1, 12, -1, -1, -1, -1, -1, -1]))
    no_long_paths(monkeypatch)
    items = pm.saved_items(folder, 3)
    tray = [(it.tray.place, it.tray.picture, it.tray.own) for it in items if it.tray is not None]
    assert tray == [(2, 12, True), (3, 48, False)]
    assert [it.label for it in items if it.group == "At home"][:2] == ["Elsa", "Paulolo"]


def test_a_pasted_picture_is_kept_past_max_path(tmp_path, monkeypatch):
    """The Family Tree Maker keeps a pasted picture in the save's own "Data\\Family Tree\\Pictures" folder
    (vf2_tree_editor_tools.keep_pasted_picture), made and written through vf2_long_paths; the path it gives back is
    the ordinary one."""
    import vf2_family_tree as ft
    import vf2_tree_editor_tools as te
    folder = deep_save_folder(tmp_path, "one_generation_slot3.ldw.gz", 3)
    no_long_paths(monkeypatch)
    pictures = ft.Edits.path(folder, 2, 3).parent / "Pictures"
    kept = te.keep_pasted_picture(pictures, b"\x89PNG picture", datetime(2026, 12, 14, 9, 30, 0, 123456))
    assert kept == pictures / "Pasted 2026-12-14 09-30-00-123456.png"
    assert prefixed(kept) == []
    assert L(kept).read_bytes() == b"\x89PNG picture"

