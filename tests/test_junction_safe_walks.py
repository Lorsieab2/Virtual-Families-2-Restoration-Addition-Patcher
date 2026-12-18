#!/usr/bin/env python3
"""Links in save folders (src/vf2_long_paths.py: is_link, walk, rglob, copy_tree, remove_tree): a directory junction,
or a symbolic link where one can be made, is never entered, read, copied, moved or deleted through by any save tool --
Back Up Saves, Restore Saves, Delete Backup, Copy, Move and Delete Player Slot, Save Folder's copy, the backup
readers, the picture and game-folder walks and the patcher's own output folder -- and a junction that points at its
own parent never makes a walk loop.

The fake save folder is Copy Player Slot's (tests/test_copy_slot.py Base). Every junction here is made with
`mklink /J` inside the test's own temp folder and points at a folder OUTSIDE the save folder holding a sentinel file
(and an empty folder, which a walk that went in would remove as "left empty"). Every junction is removed with
os.rmdir on the link itself (never recursively) before the temp folder is cleaned, so a cleanup can never delete what
one points at. The tests skip when `mklink /J` is not available (not Windows).
"""
from __future__ import annotations

import ctypes
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_copy_slot as tc  # noqa: E402
import test_delete_slot as td  # noqa: E402
import offline_vf2_patcher as vp  # noqa: E402
import vf2_backup_details as bd  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_delete_slot as ds  # noqa: E402
import vf2_game_pictures as gp  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_move_slot as ms  # noqa: E402
import vf2_picture_maker as pm  # noqa: E402
import vf2_retro_renames as rr  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_folder as sf  # noqa: E402
import vf2_tools_gui as tools_gui  # noqa: E402

WHEN = tc.WHEN
LATER = datetime(2026, 11, 1, 9, 0, 0)
PATCHER, DATA = tc.PATCHER, tc.DATA
SAVE1 = f"{PATCHER}/Save 1"


def remove_links(root: Path) -> None:
    """Every link under ``root`` removed as a link (os.rmdir / os.unlink on the link itself, never recursively)."""
    links: list[Path] = []
    for _folder, _dirs, _files in lp.walk(root, links):
        pass
    for link in links:
        lp.unlink_link(link)


def make_junction(link: Path, target: Path) -> Path:
    """A directory junction at ``link`` pointing at ``target``; the test is skipped when mklink /J cannot make one."""
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if result.returncode != 0 or not lp.is_link(link):
        raise unittest.SkipTest(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
    return link


def make_outside(where: Path) -> Path:
    """A folder outside every save folder: a sentinel file, a Family History log and an empty folder."""
    (where / "empty").mkdir(parents=True)
    (where / "sentinel.txt").write_bytes(b"not a save file")
    (where / "Family History 1.txt").write_bytes(b"Family: Outsider (Save 1)\r\n")
    return where


def contents(folder: Path) -> dict[str, bytes | None]:
    """Every file (its bytes) and folder (None) under ``folder``, never through a link."""
    out: dict[str, bytes | None] = {}
    for here, dirs, files in lp.walk(folder):
        for name in dirs:
            out[(here / name).relative_to(folder).as_posix()] = None
        for name in files:
            out[(here / name).relative_to(folder).as_posix()] = (here / name).read_bytes()
    return out


@contextmanager
def held(path: Path):
    """``path`` held open with no sharing: anything that reads, writes, moves or deletes it fails meanwhile."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                     ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)   # GENERIC_READ, no share
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
    try:
        yield
    finally:
        kernel32.CloseHandle(handle)


ONEDRIVE_TAG = 0x9000701A          # IO_REPARSE_TAG_CLOUD_7: a OneDrive placeholder, not a name surrogate
_real_lstat = os.lstat


def placeholder_lstat(tag: int, marked: str):
    """os.lstat as Windows reports a reparse point with ``tag`` for every path whose text contains ``marked``."""
    def fake(path, *args, **kwargs):
        found = _real_lstat(path, *args, **kwargs)
        if marked not in os.fspath(path):
            return found
        return SimpleNamespace(st_mode=found.st_mode, st_size=found.st_size, st_mtime=found.st_mtime,
                               st_file_attributes=getattr(found, "st_file_attributes", 0)
                               | lp.FILE_ATTRIBUTE_REPARSE_POINT, st_reparse_tag=tag)
    return fake


def no_outside_file(paths) -> bool:
    names = {"sentinel.txt", "empty"}
    return not any(Path(p).name in names or "Linked" in Path(p).parts for p in paths)


@unittest.skipUnless(os.name == "nt", "directory junctions are Windows'")
class Base(tc.Base):
    """Copy Player Slot's save folder, and a folder outside it (``self.outside``)."""

    def setUp(self):
        super().setUp()
        self.addCleanup(remove_links, Path(self._tmp.name))    # runs before the temp folder is cleaned
        self.outside = make_outside(Path(self._tmp.name) / "outside")

    def junction(self, link: Path, target: Path | None = None) -> Path:
        return make_junction(link, target or self.outside)

    def linked(self) -> None:
        """Three junctions: "Linked" in the save folder and "Logs\\Linked" in Save 1 (both to the outside folder),
        and "Data\\Loop" in Save 1 pointing at its own parent folder."""
        self.junction(self.folder / "Linked")
        self.junction(self.folder / SAVE1 / "Logs" / "Linked")
        self.junction(self.folder / SAVE1 / "Data" / "Loop", self.folder / SAVE1 / "Data")

    def relative(self, paths) -> set[str]:
        return {Path(p).relative_to(self.folder).as_posix() for p in paths}

    def assertOutsideUntouched(self, before) -> None:
        self.assertEqual(contents(self.outside), before)


class IsLinkTests(Base):
    def test_a_file_a_folder_and_a_junction(self):
        link = self.junction(Path(self._tmp.name) / "link")
        self.assertFalse(lp.is_link(self.outside / "sentinel.txt"))
        self.assertFalse(lp.is_link(self.outside))
        self.assertTrue(lp.is_link(link))
        self.assertFalse(lp.is_link(Path(self._tmp.name) / "missing"))
        with os.scandir(self._tmp.name) as scan:
            self.assertEqual({e.name for e in scan if lp.is_link(e)}, {"link"})
        lp.unlink_link(link)
        self.assertFalse(os.path.lexists(link))
        self.assertTrue((self.outside / "sentinel.txt").is_file())

    def test_symbolic_links(self):
        tmp = Path(self._tmp.name)
        try:
            os.symlink(self.outside, tmp / "dir link", target_is_directory=True)
            os.symlink(self.outside / "sentinel.txt", tmp / "file link")
        except OSError as exc:
            self.skipTest(f"no symbolic link can be made here without the privilege: {exc}")
        self.assertTrue(lp.is_link(tmp / "dir link"))
        self.assertTrue(lp.is_link(tmp / "file link"))

    # Ported from the Virtual Villagers patcher's tests/test_junction_safe_links.py (IsLinkTests: a long junction, a
    # cloud placeholder and a stat without Windows' fields), so a change to the name-surrogate rule is caught here too.

    def test_a_junction_past_max_path_is_seen(self):
        deep = Path(self._tmp.name) / ("d" * 120) / ("e" * 120)
        lp.long_path(deep).mkdir(parents=True)
        link = deep / ("junction " + "j" * 40)
        self.assertTrue(lp.too_long(link))
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(lp.long_path(link)), str(self.outside)],
                              capture_output=True, text=True)
        if made.returncode != 0:
            self.skipTest(f"mklink /J does not take a long path here: {made.stdout}{made.stderr}".strip())
        self.addCleanup(os.rmdir, lp.long_path(link))          # the link itself, never what it points at
        self.assertTrue(lp.is_link(link))
        self.assertTrue(lp.is_link(str(link)))
        self.assertTrue(lp.is_link(lp.long_path(link)))

    def test_a_cloud_placeholder_is_not_a_link(self):
        with mock.patch.object(os, "lstat", placeholder_lstat(ONEDRIVE_TAG, "outside")):
            self.assertFalse(lp.is_link(self.outside))
            self.assertFalse(lp.is_link(self.outside / "sentinel.txt"))
        # The same stand-in with the name-surrogate bit is a link: the stand-in is what is read.
        with mock.patch.object(os, "lstat", placeholder_lstat(ONEDRIVE_TAG | lp.NAME_SURROGATE_BIT, "outside")):
            self.assertTrue(lp.is_link(self.outside))
            self.assertTrue(lp.is_link(self.outside / "sentinel.txt"))

    def test_without_windows_fields_it_is_islinks_answer(self):
        plain = SimpleNamespace(st_mode=stat.S_IFDIR | 0o755)
        symlink = SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        with mock.patch.object(os, "lstat", return_value=plain):
            self.assertFalse(lp.is_link(self._tmp.name))
        with mock.patch.object(os, "lstat", return_value=symlink):
            self.assertTrue(lp.is_link(self._tmp.name))

    def test_a_walk_never_enters_a_link_and_a_loop_ends(self):
        self.linked()
        links: list[Path] = []
        seen = [here for here, _dirs, _files in lp.walk(self.folder, links)]
        self.assertEqual(self.relative(links), {"Linked", f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop"})
        self.assertFalse(any("Linked" in p.parts or "Loop" in p.parts for p in seen))
        self.assertFalse(any(p.name == "sentinel.txt" for p in lp.rglob(self.folder, "*")))

    def test_copy_tree_and_remove_tree(self):
        self.linked()
        before = contents(self.outside)
        copy = Path(self._tmp.name) / "copy"
        links: list[Path] = []
        lp.copy_tree(self.folder, copy, links)
        self.assertEqual(self.relative(links), {"Linked", f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop"})
        self.assertFalse(os.path.lexists(copy / "Linked"))
        self.assertTrue((copy / tc.r.save_file_name(1)).is_file())
        with held(self.outside / "sentinel.txt"):
            lp.remove_tree(self.folder)
        self.assertFalse(os.path.lexists(self.folder))
        self.assertOutsideUntouched(before)
        lp.remove_tree(copy)


class BackupTests(Base):
    def test_a_backup_skips_every_link(self):
        self.linked()
        before = contents(self.outside)
        with held(self.outside / "sentinel.txt"):
            result = sb.copy_save_folder(self.folder, WHEN)
        self.assertEqual(self.relative(result.links), {"Linked", f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop"})
        self.assertTrue(no_outside_file(f.relative for f in result.files))
        self.assertFalse(any(lp.is_link(p) for p in lp.rglob(result.backup_folder, "*")))
        self.assertOutsideUntouched(before)

    def test_a_restore_never_writes_or_removes_through_a_link(self):
        backup = sb.copy_save_folder(self.folder, WHEN).backup_folder
        save2 = self.folder / PATCHER / "Save 2"
        lp.remove_tree(save2)
        self.junction(save2)                       # Save 2's folder is a link now; the backup has its files
        self.junction(backup / "Linked")           # and the backup holds a link
        before = contents(self.outside)
        with held(self.outside / "sentinel.txt"):
            # Save 2's files would be written through the link: the whole-folder restore is refused, nothing changed
            with self.assertRaisesRegex(sb.RestoreRefused, "a link"):
                sb.plan_restore(self.folder, backup)
            with self.assertRaisesRegex(sb.RestoreRefused, "a link"):
                sb.restore_backup(self.folder, backup, processes=tc.NoGame(), now=LATER)
            self.assertTrue(lp.is_link(save2))
            # Save 1 writes nothing near the link: restored, the backup's own link skipped
            plan = sb.plan_restore(self.folder, backup, slot=1)
            self.assertIn(f"Backups/{backup.name}/Linked", self.relative(plan.links))
            self.assertFalse(any("Linked" in p.parts for p in plan.add + plan.replace + plan.remove))
            sb.restore_backup(self.folder, backup, slot=1, processes=tc.NoGame(), now=LATER)
        self.assertOutsideUntouched(before)

    def test_delete_backup_removes_a_link_in_it_as_the_link(self):
        backup = sb.copy_save_folder(self.folder, WHEN).backup_folder
        self.junction(backup / "Linked")
        self.junction(backup / SAVE1 / "Linked")
        before = contents(self.outside)
        sb.delete_backup(self.folder, backup)
        self.assertFalse(os.path.lexists(backup))
        self.assertEqual(sb.list_backups(self.folder), [])
        self.assertOutsideUntouched(before)

    def test_a_linked_long_paths_folder_is_never_read(self):
        """A backup's Long Paths folder (vf2_save_backup.long_places) that is a link: its index and files are never
        read, so no restore puts them back and no delete sends them to the Recycle Bin."""
        stored = Path(self._tmp.name) / "stored"
        stored.mkdir()
        (stored / "1 Virtual Families 21.ldw").write_bytes(b"not this save")
        (stored / sb.LONG_PATHS_INDEX).write_bytes(b"1 Virtual Families 21.ldw\tVirtual Families 21.ldw\r\n")
        backup = sb.copy_save_folder(self.folder, WHEN).backup_folder
        self.junction(backup / sb.LONG_PATHS, stored)
        before = contents(stored)
        links: list[Path] = []
        self.assertEqual(sb.long_places(backup, links), {})
        self.assertEqual(links, [backup / sb.LONG_PATHS])
        self.assertFalse(any(sb.LONG_PATHS in p.parts for p in sb.backup_contents(backup).values()))
        plan = sb.plan_restore(self.folder, backup)
        self.assertIn(f"Backups/{backup.name}/{sb.LONG_PATHS}", self.relative(plan.links))
        self.assertFalse(any(sb.LONG_PATHS in p.parts for p in plan.sources.values()))
        deleting = ds.plan_delete(self.folder, 1)
        self.assertFalse(any(sb.LONG_PATHS in p.parts for p in deleting.files + deleting.pictures))
        self.assertEqual(contents(stored), before)


class SlotToolTests(Base):
    def test_copy_slot_never_copies_through_a_link(self):
        self.linked()
        before = contents(self.outside)
        with held(self.outside / "sentinel.txt"):
            result = self.copy()
        self.assertTrue(no_outside_file(entry.path for entry in result.files))
        self.assertGreaterEqual(self.relative(result.links), {f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop"})
        self.assertFalse(os.path.lexists(self.folder / PATCHER / "Save 4" / "Logs" / "Linked"))
        self.assertOutsideUntouched(before)

    def test_copy_into_a_slot_whose_folder_is_a_link_sets_the_link_aside(self):
        self.junction(self.folder / PATCHER / "Save 4")
        before = contents(self.outside)
        result = self.copy()
        self.assertIsNotNone(result.aside_folder)
        self.assertTrue(lp.is_link(result.aside_folder / PATCHER / "Save 4"))
        self.assertFalse(lp.is_link(self.folder / PATCHER / "Save 4"))
        self.assertOutsideUntouched(before)

    def test_nothing_is_written_or_set_aside_through_a_link(self):
        save4 = self.junction(self.folder / PATCHER / "Save 4")
        inside = save4 / "Logs" / "x.txt"
        with self.assertRaisesRegex(cs.CopyError, "is a link"):
            cs.refuse_links_in_the_way(self.folder, [inside])
        cs.refuse_links_in_the_way(self.folder, [inside], set_aside=[save4])          # moved aside first
        cs.refuse_links_in_the_way(self.folder, [inside / "deeper"], set_aside=[save4.parent])
        with self.assertRaisesRegex(ms.MoveError, "is a link"):
            cs.refuse_links_in_the_way(self.folder, [inside / "deeper"], error=ms.MoveError)

    def test_a_link_inside_a_folder_set_aside_goes_with_it(self):
        (self.folder / PATCHER / "Save 4").mkdir()
        self.junction(self.folder / PATCHER / "Save 4" / "Logs")
        before = contents(self.outside)
        result = self.copy()
        self.assertTrue(lp.is_link(result.aside_folder / PATCHER / "Save 4" / "Logs"))
        self.assertFalse(lp.is_link(self.folder / PATCHER / "Save 4" / "Logs"))
        self.assertOutsideUntouched(before)

    def test_move_slot_never_moves_or_empties_through_a_link(self):
        self.linked()
        before = contents(self.outside)
        with held(self.outside / "sentinel.txt"):
            result = ms.move_slot(self.folder, 1, 4, processes=tc.NoGame(), now=WHEN)
        self.assertTrue(no_outside_file(target for _source, target in result.moved))
        self.assertGreaterEqual(self.relative(result.links), {f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop"})
        self.assertTrue(lp.is_link(self.folder / SAVE1 / "Logs" / "Linked"))
        self.assertOutsideUntouched(before)

    def test_delete_slot_never_deletes_through_a_link(self):
        self.linked()
        backup = sb.copy_save_folder(self.folder, WHEN).backup_folder
        self.junction(backup / SAVE1 / "Linked")
        self.junction(self.folder / "Backups" / "Backup 2026-10-30 10-00-00")
        before = contents(self.outside)
        plan = ds.plan_delete(self.folder, 1)
        self.assertTrue(no_outside_file(plan.files + plan.pictures))
        with held(self.outside / "sentinel.txt"):
            result = ds.delete_slot(self.folder, 1, processes=tc.NoGame(), now=WHEN, recycle=td.FakeBin(self.folder))
        # (a deep temp folder can leave a backup's file of 260 characters or more where it is: never a failed send)
        self.assertTrue(result.problem is None or "260 characters" in result.problem, result.problem)
        self.assertTrue(no_outside_file(result.recycled + result.not_recycled))
        self.assertGreaterEqual(self.relative(result.links), {f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop",
                                                              "Backups/Backup 2026-10-30 10-00-00"})
        self.assertTrue(lp.is_link(self.folder / SAVE1 / "Logs" / "Linked"))
        self.assertOutsideUntouched(before)

    def _delete_with_a_linked(self, linked: str) -> None:
        """The Family History wipe's rule (b200history.cpp WipeFolder; the offline laptop's 2f7fec0f), in the patcher:
        when ``linked`` (the slot's own folder, or the patcher folder above it) is a junction, Delete sends nothing
        from the place it names to the Recycle Bin, and the link is left as it is."""
        place = self.outside / ("moved " + Path(linked).name)
        os.rename(self.folder / linked, place)                         # the slot's files, now behind the link
        link = self.junction(self.folder / linked, place)
        before = contents(self.outside)
        plan = ds.plan_delete(self.folder, 1)
        self.assertFalse([p for p in plan.files + plan.pictures if PATCHER in Path(p).parts], plan.files)
        result = ds.delete_slot(self.folder, 1, processes=tc.NoGame(), now=WHEN, recycle=td.FakeBin(self.folder))
        self.assertFalse([p for p in result.recycled + result.not_recycled if PATCHER in Path(p).parts])
        self.assertTrue(lp.is_link(link))
        self.assertOutsideUntouched(before)

    def test_delete_slot_never_deletes_through_a_linked_slot_folder(self):
        self._delete_with_a_linked(SAVE1)

    def test_delete_slot_never_deletes_through_a_linked_patcher_folder(self):
        self._delete_with_a_linked(PATCHER)


class ReaderTests(Base):
    def test_save_folder_copy_never_copies_through_a_link(self):
        self.linked()
        links: list[Path] = []
        files = sf.files_in(self.folder, links)
        self.assertTrue(no_outside_file(files))
        self.assertEqual(self.relative(self.folder / p for p in links),
                         {"Linked", f"{SAVE1}/Logs/Linked", f"{SAVE1}/Data/Loop"})
        ldw = Path(self._tmp.name) / "LDW"
        ldw.mkdir()
        self.junction(ldw / self.folder.name, self.folder)        # the save folder kept elsewhere: still listed
        found = sf.inventory(ldw, self.folder.name, links=links)
        self.assertTrue(found)
        self.assertTrue(no_outside_file(relative for relative, _path in found))

    def test_the_backup_readers_never_read_through_a_link(self):
        backup = sb.copy_save_folder(self.folder, WHEN).backup_folder
        self.junction(self.folder / "Backups" / "Backup 2026-10-30 10-00-00")
        self.junction(self.folder / SAVE1 / "Logs" / "Linked")
        self.assertNotIn("Linked", bd.logs_in(self.folder, 1))
        self.assertEqual([b.name for b in rr._backups(self.folder)], [backup.name])
        self.assertEqual([b.name for b in ds._backups(self.folder)], [backup.name])

    def test_game_folder_walks_never_loop(self):
        game = Path(self._tmp.name) / "game"
        (game / "Images" / "furniture").mkdir(parents=True)
        (game / "Images" / "furniture" / "chair.png").write_bytes(b"\x89PNG chair")
        self.junction(game / "Images" / "Loop", game / "Images")
        self.junction(game / "Images" / "Linked")
        self.assertEqual(set(gp.GameFiles(game).names()), {"furniture/chair.png"})
        self.assertEqual(pm._files_under(game, "Images"), ["Images/furniture/chair.png"])

    def test_the_output_folder_refresh_removes_a_link_as_the_link(self):
        output = Path(self._tmp.name) / "output"
        output.mkdir()
        before = contents(self.outside)
        vp.remove_output_entry(self.junction(output / "Linked"))
        self.assertFalse(os.path.lexists(output / "Linked"))
        (output / "folder").mkdir()
        self.junction(output / "folder" / "Linked")
        vp.remove_output_entry(output / "folder")
        self.assertFalse(os.path.lexists(output / "folder"))
        self.junction(output / "Linked")
        self.assertEqual(vp.count_files(output), 0)
        self.assertOutsideUntouched(before)


    def test_a_linked_patcher_files_folder_is_never_emptied_by_a_refresh(self):
        import argparse
        game = Path(self._tmp.name) / "game"
        game.mkdir()
        (game / "Virtual Families 2.exe").write_bytes(b"MZ")
        output = Path(self._tmp.name) / "VF2-B206-Modded"
        (output / vp.DEFAULT_BACKUP_ROOT).mkdir(parents=True)
        (self.outside / vp.KEPT_ON_REFRESH[1]).mkdir()      # looks like a kept Unicode Font folder
        self.junction(output / vp.KEPT_ON_REFRESH[0])
        before = contents(self.outside)
        vp.prepare_output_dir(game, output, set(), argparse.Namespace(json=False, quiet=True))
        self.assertFalse(os.path.lexists(output / vp.KEPT_ON_REFRESH[0]))       # went as the link
        self.assertEqual((output / "Virtual Families 2.exe").read_bytes(), b"MZ")
        self.assertOutsideUntouched(before)


class RunLogTests(unittest.TestCase):
    def test_each_skipped_link_gets_a_run_log_line(self):
        lines: list[str] = []

        class Window(tools_gui.ToolsTabMixin):
            def _append_log(self, text):
                lines.append(text)

        Window()._log_links("Copy Player Slot", [Path(tempfile.gettempdir()) / "Linked"])
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("Copy Player Slot: skipped "))
        self.assertIn("is a link (a junction or a symbolic link)", lines[0])
        self.assertTrue(lines[0].endswith("\n"))


if __name__ == "__main__":
    unittest.main()
