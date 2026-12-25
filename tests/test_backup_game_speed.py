#!/usr/bin/env python3
"""The game speed in backups (src/vf2_game_speed.py set_backup_speed, unpaused_backup_saves, pause_saves), ported from
the Virtual Villagers Fun Patcher's Repair Saves & Logs (src/vv_save_backup.py) as the Virtual Families 1 patcher does.

Only a backup's own copies change, never the live saves. Every save here is a temp copy of a real save fixture
(tests/fixtures/vf2_saves) in a synthetic save folder; no owner save is ever opened.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import vf2_copy_slot as cs  # noqa: E402
import vf2_game_speed as gs  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_layout as layout  # noqa: E402
from test_sidecar_rekey import NORMAL, PAUSED, fixture, kids_sidecar, unix_after  # noqa: E402

OLD_BACKUP = "Backup 2026-01-02 03-04-05"
OLD_TIME = 1_600_000_000_000_000_000
KIDS = f"{layout.DATA}/Children/Virtual Families 22.ldw.dat"


class NoGame:
    def find_game(self, save_folder_name):
        return []


class Running(NoGame):
    def find_game(self, save_folder_name):
        return [(7, save_folder_name + ".exe")]


def old_backup(folder: Path) -> Path:
    """A backup made before the patcher paused its backups: Save 1 Paused, Save 2 at Normal with a Children file that
    names its bytes, and Save 2's previous save (never touched)."""
    backup = folder / sb.BACKUPS_FOLDER / OLD_BACKUP
    backup.mkdir(parents=True)
    normal = fixture(NORMAL)
    (backup / "Virtual Families 21.ldw").write_bytes(fixture(PAUSED))
    (backup / "Virtual Families 22.ldw").write_bytes(normal)
    (backup / "Virtual Families 222.ldw").write_bytes(normal)
    kids = backup / KIDS
    kids.parent.mkdir(parents=True)
    kids.write_bytes(kids_sidecar(normal))
    for path in backup.rglob("*"):
        if path.is_file():
            os.utime(path, ns=(OLD_TIME, OLD_TIME))
    return backup


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def live(folder: Path) -> dict[str, bytes]:
    return {k: v for k, v in files(folder).items() if not k.startswith(sb.BACKUPS_FOLDER + "/")}


class BackupSpeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "Documents" / "LDW" / "Virtual Families 2 - Modded B203"
        self.folder.mkdir(parents=True)
        (self.folder / "Virtual Families 21.ldw").write_bytes(fixture(PAUSED))
        (self.folder / "Virtual Families 22.ldw").write_bytes(fixture(NORMAL))
        self.backup = old_backup(self.folder)

    def test_a_backups_save_is_paused_and_only_that_copy_and_its_sidecar_change(self):
        before, live_before = files(self.backup), live(self.folder)
        done = gs.set_backup_speed(self.folder, self.backup, gs.PAUSED, 2)
        self.assertEqual(done.changed, [("Virtual Families 22.ldw", "Normal", "Paused")])
        self.assertEqual(done.skipped, [])
        after = files(self.backup)
        self.assertEqual({k for k in after if after[k] != before[k]}, {"Virtual Families 22.ldw", KIDS})
        new = after["Virtual Families 22.ldw"]
        self.assertEqual(new, sb.pause_save_bytes(before["Virtual Families 22.ldw"]))
        self.assertTrue(cs.sidecar_describes("Children", after[KIDS], new))
        self.assertEqual(gen.read_children_sidecar(after[KIDS]).children,
                         gen.read_children_sidecar(before[KIDS]).children)
        self.assertEqual((self.backup / "Virtual Families 22.ldw").stat().st_mtime_ns, OLD_TIME)
        self.assertEqual((self.backup / KIDS).stat().st_mtime_ns, OLD_TIME)
        self.assertEqual(live(self.folder), live_before)                 # the live saves never change
        self.assertEqual([p for p in self.backup.rglob("*") if p.name.endswith("tmp")], [])

    def test_normal_is_the_games_unpause_and_no_slot_means_every_save(self):
        unix = unix_after(fixture(PAUSED), 60)
        done = gs.set_backup_speed(self.folder, self.backup, gs.NORMAL_NAME, None, unix)
        self.assertEqual(done.changed, [("Virtual Families 21.ldw", "Paused", "Normal")])
        self.assertEqual(done.already, ["Virtual Families 22.ldw"])
        self.assertEqual((self.backup / "Virtual Families 21.ldw").read_bytes(),
                         gs.changed_bytes(fixture(PAUSED), gs.NORMAL_NAME, unix))
        self.assertEqual((self.backup / "Virtual Families 222.ldw").read_bytes(), fixture(NORMAL))

    def test_a_foreign_backup_a_missing_slot_and_another_speed_are_refused(self):
        stranger = Path(self.tmp.name) / "elsewhere" / OLD_BACKUP
        shutil.copytree(self.backup, stranger)
        before = files(stranger)
        with self.assertRaisesRegex(sb.BackupError, "not one of the backups"):
            gs.set_backup_speed(self.folder, stranger, gs.PAUSED)
        self.assertEqual(files(stranger), before)
        with self.assertRaisesRegex(sb.BackupError, "holds no save for Save 4"):
            gs.set_backup_speed(self.folder, self.backup, gs.PAUSED, 4)
        with self.assertRaises(gs.SpeedError):
            gs.set_backup_speed(self.folder, self.backup, "Fast")

    def test_a_save_that_cannot_be_changed_is_listed_and_left_as_it_is(self):
        (self.backup / "Virtual Families 23.ldw").write_bytes(b"not a save")
        before = files(self.backup)
        done = gs.set_backup_speed(self.folder, self.backup, gs.NORMAL_NAME, 3)
        self.assertEqual(done.skipped, [("Virtual Families 23.ldw", "not a save whose speed can be read")])
        done = gs.set_backup_speed(self.folder, self.backup, gs.NORMAL_NAME, 1, unix_after(fixture(PAUSED), -10))
        self.assertIn("clock is earlier", done.skipped[0][1])
        self.assertEqual(files(self.backup), before)

    def test_a_failed_sidecar_write_puts_everything_back(self):
        before = files(self.backup)
        real = sb._write_save
        calls = {"n": 0}

        def failing(path, data, original):
            calls["n"] += 1
            if calls["n"] == 2:
                raise sb.BackupError("disk full")
            return real(path, data, original)

        with mock.patch.object(sb, "_write_save", failing):
            done = gs.set_backup_speed(self.folder, self.backup, gs.PAUSED, 2)
        self.assertEqual(done.changed, [])
        self.assertIn("put back exactly as it was", done.skipped[0][1])
        self.assertEqual(files(self.backup), before)

    def test_unpaused_backup_saves_finds_only_backups_saves_at_normal(self):
        sb.copy_save_folder(self.folder, datetime(2026, 10, 26, 12, 0, 0))     # a new backup: already paused
        found = gs.unpaused_backup_saves(self.folder)
        self.assertEqual(found, [self.backup / "Virtual Families 22.ldw"])

    def test_pause_saves_pauses_backups_saves_and_never_a_live_or_loose_save(self):
        live_before = live(self.folder)
        loose = Path(self.tmp.name) / "Virtual Families 22.ldw"
        loose.write_bytes(fixture(NORMAL))
        picked = [self.backup / "Virtual Families 22.ldw", self.backup / "Virtual Families 21.ldw",
                  self.folder / "Virtual Families 22.ldw", loose, self.backup / "Virtual Families 222.ldw"]
        done = gs.pause_saves(picked, NoGame())
        self.assertEqual(done.paused, [self.backup / "Virtual Families 22.ldw"])
        self.assertEqual(done.already, [self.backup / "Virtual Families 21.ldw"])
        self.assertEqual([p for p, _why in done.skipped],
                         [self.folder / "Virtual Families 22.ldw", loose, self.backup / "Virtual Families 222.ldw"])
        self.assertEqual(live(self.folder), live_before)
        self.assertEqual(loose.read_bytes(), fixture(NORMAL))
        self.assertEqual(gs.unpaused_backup_saves(self.folder), [])

    def test_pause_saves_leaves_a_save_whose_game_is_running(self):
        before = files(self.backup)
        done = gs.pause_saves([self.backup / "Virtual Families 22.ldw"], Running())
        self.assertIn("is running", done.skipped[0][1])
        self.assertEqual(files(self.backup), before)

    def test_read_backup_slots_names_each_save_and_its_speed(self):
        labels = [s.label for s in gs.read_backup_slots(self.backup)]
        self.assertEqual(len(labels), 2)
        self.assertTrue(labels[0].startswith("Save 1: ") and labels[0].endswith("- Paused"))
        self.assertTrue(labels[1].startswith("Save 2: ") and labels[1].endswith("- Normal"))


if __name__ == "__main__":
    unittest.main()
