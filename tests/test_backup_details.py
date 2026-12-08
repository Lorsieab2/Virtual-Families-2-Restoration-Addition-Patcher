#!/usr/bin/env python3
"""Backups... Details (src/vf2_backup_details.py, src/vf2_backup_details_window.py): what each family save in a
backup holds, read-only, as the Virtual Villagers Fun Patcher's Backups window (and the Virtual Families 1 patcher's)
shows it.

The saves are the committed real-save fixtures (tests/fixtures/vf2_saves, made by scripts/make_vf2_save_fixtures.py)
copied into a temporary Documents\\LDW folder's Backups; no real save is read or committed.
"""
import gzip
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_backup_details as bd  # noqa: E402
import vf2_names  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as sr  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "vf2_saves"
FOLDER = "Virtual Families 2 - Modded B210"


def fixture(name: str) -> bytes:
    return gzip.decompress((FIXTURES / f"{name}.ldw.gz").read_bytes())


def snapshot(folder: Path) -> dict:
    return {str(p.relative_to(folder)): (p.read_bytes() if p.is_file() else b"", p.stat().st_mtime_ns)
            for p in sorted(folder.rglob("*"))}


class Case(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.docs = Path(self._tmp.name) / "Documents"
        self.save_folder = self.docs / "LDW" / FOLDER
        self.save_folder.mkdir(parents=True)

    def backup(self, stamp: str, slots: dict, label: str = "") -> Path:
        folder = self.save_folder / sb.BACKUPS_FOLDER / (f"Backup {stamp}" + (f" {label}" if label else ""))
        folder.mkdir(parents=True)
        for slot, data in slots.items():
            (folder / sr.save_file_name(slot)).write_bytes(data)
        return folder

    def old_backup(self) -> Path:
        """Family saves, a save the game cannot load, the settings file and a log, all a month old."""
        backup = self.backup("2026-11-01 10-00-00", {1: fixture("pending_birth_slot1"),
                                                     4: fixture("ten_generations_slot4"), 5: b"junk"})
        (backup / sr.save_file_name(0)).write_bytes(fixture("settings_slot0"))
        logs = backup / "Virtual Families 2 Patcher" / "Save 4" / "Logs" / "Family History"
        logs.mkdir(parents=True)
        (logs / "Family History 1.txt").write_text("log\n", encoding="utf-8")
        old = time.time() - 30 * 86400
        for path in backup.rglob("*"):
            os.utime(path, (old, old))
        return backup


class ReaderTests(Case):
    def test_a_backup_shows_what_the_save_reader_reads(self):
        data = fixture("ten_generations_slot4")
        backup = self.backup("2026-11-01 10-00-00", {4: data})
        logs = backup / "Virtual Families 2 Patcher" / "Save 4" / "Logs" / "Family History"
        logs.mkdir(parents=True)
        (logs / "Family History 1.txt").write_text("log\n", encoding="utf-8")
        (logs / "Family History 2.txt").write_text("log\n", encoding="utf-8")
        [info] = sb.list_backups(self.save_folder)
        got = bd.read_backup(info)
        [slot] = got.slots
        save = sr.parse_family_save(data)
        active = [v for v in save.villagers if v.active]
        self.assertEqual(slot.slot, 4)
        self.assertEqual(slot.notes, [])
        self.assertEqual(slot.family, save.nickname)
        self.assertTrue(slot.family)
        self.assertEqual(slot.generation, save.family_tree.num_generations)
        self.assertEqual(slot.at_home, len(save.household()))
        self.assertEqual(slot.away, sum(1 for v in save.away() if v.health > 0))
        self.assertEqual(slot.died, sum(1 for v in active if v.health <= 0))
        self.assertEqual(slot.money, save.money.amount)
        self.assertEqual(slot.food, save.food.food)
        self.assertEqual(slot.game_seconds, save.clock.game_seconds_at_save)
        self.assertEqual(slot.last_played, float(save.header.start_time + save.clock.real_seconds_at_save))
        self.assertAlmostEqual(slot.saved, (backup / sr.save_file_name(4)).stat().st_mtime)
        self.assertEqual(slot.logs, {"Family History": 2})
        text = "\n".join(bd.backup_lines(got))
        self.assertIn(f"Save 4: {save.nickname}", text)
        self.assertIn(f"Family members: {slot.living:,} living ({slot.at_home:,} at home, {slot.away:,} away from "
                      "home)", text)
        self.assertIn(f"Money: ${save.money.amount:,}", text)
        self.assertIn(f"Generation: {save.family_tree.num_generations}", text)
        self.assertIn("Patcher logs: Family History (2 files)", text)
        self.assertIn("(the save file's own time)", text)
        self.assertIn("Save slots held: 4", text)
        self.assertNotIn("None", text)

    def test_babies_on_the_way_are_counted_apart(self):
        data = fixture("pending_birth_slot1")
        self.backup("2026-11-01 10-00-00", {1: data})
        [slot] = bd.read_backup(sb.list_backups(self.save_folder)[0]).slots
        unborn = [s for s in sr.parse_family_save(data).pending_baby_slots if 0 <= s < sr.VILLAGER_SLOTS]
        self.assertTrue(unborn)
        self.assertEqual(slot.babies, len(unborn))
        self.assertIn(f"{len(unborn)} bab{'ies' if len(unborn) != 1 else 'y'} on the way", bd.members_words(slot))

    def test_a_long_name_is_shown_whole_from_the_backups_names_file(self):
        data = bytearray(fixture("one_generation_slot3"))
        whole = "The Very Long Player Name Of Many Generations"
        short, entry = vf2_names.Book(self.save_folder).store(3, whole, 19)
        self.assertIsNotNone(entry)
        self.assertNotEqual(short, whole)
        at = sr.gs_to_file(sr.GS_NICKNAME)
        raw = short.encode("utf-8")
        data[at:at + 20] = raw + b"\0" * (20 - len(raw))
        backup = self.backup("2026-11-01 10-00-00", {3: bytes(data)})
        names = vf2_names.names_path(backup, 3)
        names.parent.mkdir(parents=True)
        names.write_bytes(vf2_names.render([entry]))
        info = sb.list_backups(self.save_folder)[0]
        [slot] = bd.read_backup(info).slots
        self.assertEqual(slot.family, whole)
        self.assertIn(f"Save 3: {whole}", bd.summary(info))

    def test_an_unreadable_save_shows_unknown_and_the_rest_of_the_backup(self):
        self.backup("2026-11-01 10-00-00", {1: fixture("pending_birth_slot1"), 5: fixture("legacy_header_slot5"),
                                            2: b"ldwg" + b"\0" * 64})
        got = bd.read_backup(sb.list_backups(self.save_folder)[0])
        self.assertEqual([s.slot for s in got.slots], [1, 2, 5])
        good = got.slots[0]
        self.assertTrue(good.family)
        self.assertEqual(good.notes, [])
        for bad in got.slots[1:]:
            with self.subTest(slot=bad.slot):
                for value in (bad.family, bad.money, bad.food, bad.living, bad.generation, bad.last_played,
                              bad.speed):
                    self.assertIsNone(value)
                self.assertIsNotNone(bad.saved)           # the file's own time is still known
                text = "\n".join(bd.slot_lines(bad))
                self.assertIn(f"Save {bad.slot}: unknown", text)
                self.assertIn("is not a Virtual Families 2 save this tool can read", text)
                for words in ("Family members: unknown", "Money: unknown", "Food: unknown", "Game speed: unknown",
                              "Last played: unknown", "Generation: unknown"):
                    self.assertIn(words, text)
                self.assertNotIn("None", text)

    def test_real_hours_played_run_from_family_began_to_last_played(self):
        """The Virtual Villagers patcher's Real Hours Played (real time since the village was founded, time the game
        was closed included), as it stood when the save was written: the game's own "real game hours" statistic
        (GetStatRealGameHoursThisGame), whole hours from the save's start stamp to its own time."""
        data = fixture("ten_generations_slot4")
        self.backup("2026-11-01 10-00-00", {4: data})
        [slot] = bd.read_backup(sb.list_backups(self.save_folder)[0]).slots
        save = sr.parse_family_save(data)
        self.assertIsNotNone(slot.began)
        self.assertEqual(slot.hours_played, (save.clock.real_seconds_at_save - save.stats.real_start_stamp) // 3600)
        self.assertEqual(slot.hours_played, 3_524)
        lines = bd.slot_lines(slot)
        line = "  Real hours played: 3,524 (real time since the family began, to when the save was written)"
        self.assertIn(line, lines)
        self.assertTrue(lines[lines.index(line) - 1].startswith("  Last saved:"))

    def test_real_hours_played_are_left_out_when_a_time_is_unknown(self):
        """Nothing is shown (never a guess) when the save cannot be read or the start stamp is unknown."""
        self.backup("2026-11-01 10-00-00", {1: fixture("pending_birth_slot1"), 2: b"ldwg" + b"\0" * 64})
        with mock.patch.object(sr.GameStats, "real_start_stamp", property(lambda self: 0)):
            good, bad = bd.read_backup(sb.list_backups(self.save_folder)[0]).slots
        self.assertIsNone(good.began)
        self.assertIsNotNone(good.last_played)
        for slot in (good, bad):
            with self.subTest(slot=slot.slot):
                self.assertIsNone(slot.hours_played)
                self.assertFalse(any("Real hours played" in line for line in bd.slot_lines(slot)))

    def test_a_missing_save_says_it_could_not_be_read(self):
        got = bd.read_slot(Path(self._tmp.name) / "no such folder", 4)
        self.assertIsNone(got.saved)
        self.assertTrue(got.notes[0].startswith("The save could not be read"))
        self.assertIn("Save 4: unknown", bd.slot_lines(got))

    def test_a_slot_with_only_an_older_copy_is_not_shown_as_a_family_save(self):
        # The game's older copy of slot 2 (slot 22) without slot 2's own save: Restore Saves lists the slot, but
        # Details shows only the saves the backup itself holds (as the Virtual Families 1 patcher does).
        backup = self.backup("2026-11-01 10-00-00", {1: fixture("pending_birth_slot1")})
        (backup / sr.save_file_name(22)).write_bytes(fixture("pending_birth_slot1"))
        [info] = sb.list_backups(self.save_folder)
        self.assertIn(2, info.slots)
        self.assertEqual([s.slot for s in bd.read_backup(info).slots], [1])

    def test_an_impossible_time_is_unknown(self):
        now = time.time()
        self.assertIsNone(bd._plausible(12, now))
        self.assertIsNone(bd._plausible(now + 20 * 365 * 86400, now))
        self.assertAlmostEqual(bd._plausible(now - 3600, now), now - 3600)

    def test_the_backup_label_and_summary(self):
        info = sb.BackupInfo(Path("x"), datetime(2026, 12, 3, 14, 3, 9), True, 3, 2048, [])
        self.assertEqual(bd.backup_label(info), "3 December 2026, 2:03:09 PM (before restore)")
        self.assertTrue(bd.summary(info).startswith(
            "3 December 2026, 2:03:09 PM (before restore)   no family saves   3 files"))

    def test_reading_details_never_changes_a_backup(self):
        """The backup's bytes and modified times are the same after Details read it."""
        self.old_backup()
        before = snapshot(self.save_folder)
        for info in sb.list_backups(self.save_folder):
            self.assertEqual(len(bd.read_backup(info).slots), 3)
            bd.backup_lines(bd.read_backup(info))
            bd.summary(info)
        self.assertEqual(snapshot(self.save_folder), before)

    def test_the_reader_and_window_only_read(self):
        for name in ("vf2_backup_details.py", "vf2_backup_details_window.py"):
            code = (ROOT / "src" / name).read_text(encoding="utf-8")
            for writes in ("write_bytes", "write_text", ".unlink(", "rename(", "replace(", "mkdir(", "shutil",
                           "open("):
                self.assertNotIn(writes, code, f"{name}: {writes}")
            self.assertEqual(code, (ROOT / "work" / name).read_text(encoding="utf-8"), f"{name}: src and work differ")


class WindowTests(Case):
    def setUp(self):
        super().setUp()
        try:
            import tkinter as tk
        except ImportError:  # pragma: no cover
            self.skipTest("tkinter is not available")
        try:
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display available for Tk")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def test_the_details_window_never_changes_a_backup(self):
        import vf2_backup_details_window as w
        backup = self.old_backup()
        before = snapshot(self.save_folder)
        window = w.show_backup_details(self.root, [self.save_folder], self.save_folder, backup)
        window.withdraw()
        window.backups_select()
        self.assertIn("Save 5: unknown", window.backups_text.get("1.0", "end"))
        window.backups_refresh()
        window.backups_close()
        self.assertEqual(snapshot(self.save_folder), before)

    def test_the_window_lists_backups_newest_first_and_shows_the_one_asked_for(self):
        import vf2_backup_details_window as w
        older = self.backup("2026-11-01 10-00-00", {4: fixture("ten_generations_slot4")})
        self.backup("2026-11-02 10-00-00", {1: fixture("pending_birth_slot1")}, "(before restore)")
        window = w.show_backup_details(self.root, [self.save_folder], self.save_folder, older)
        window.withdraw()
        try:
            self.assertEqual(window.backups_list.size(), 2)
            self.assertTrue(window.backups_list.get(0).startswith("2 November 2026, 10:00:00 AM (before restore)"))
            self.assertEqual(window.backups_list.curselection(), (1,))
            shown = window.backups_text.get("1.0", "end")
            self.assertIn("Backup: 1 November 2026, 10:00:00 AM", shown)
            self.assertIn("Save 4: ", shown)
            self.assertIn("Family members:", shown)
            self.assertIn("Money: $", shown)
            window.backups_list.selection_clear(0, "end")
            window.backups_list.selection_set(0)
            window.backups_select()
            self.assertIn("Save 1: ", window.backups_text.get("1.0", "end"))
            self.assertGreaterEqual(int(window.minsize()[1]), w.MIN_HEIGHT)
        finally:
            window.backups_close()

    def test_a_folder_with_no_backups_says_so(self):
        import vf2_backup_details_window as w
        window = w.show_backup_details(self.root, [self.save_folder])
        window.withdraw()
        try:
            self.assertEqual(window.backups_list.size(), 0)
            self.assertIn("has no backups yet", window.backups_text.get("1.0", "end"))
        finally:
            window.backups_close()

    def test_details_in_restore_saves_and_back_up_saves_open_the_backup(self):
        import offline_vf2_patcher_gui as gui
        import vf2_backup_details_window as w

        (self.save_folder / sr.save_file_name(4)).write_bytes(fixture("ten_generations_slot4"))
        older = self.backup("2026-11-01 10-00-00", {4: fixture("ten_generations_slot4")})
        self.backup("2026-11-02 10-00-00", {1: fixture("pending_birth_slot1")})
        opened = []
        real = w.show_backup_details
        with mock.patch.object(sb, "documents_folder", return_value=self.docs), \
                mock.patch.object(w, "show_backup_details",
                                  side_effect=lambda *a, **k: opened.append(real(*a, **k)) or opened[-1]):
            app = gui.VF2PatcherGUI(self.root)
            dialog = app.restore_saves()
            dialog.withdraw()
            dialog._vf2_listbox.selection_clear(0, "end")
            dialog._vf2_listbox.selection_set(1)
            dialog._vf2_details()
            window = opened[-1]
            window.withdraw()
            self.assertEqual(window.backups_list.curselection(), (1,))
            self.assertIn("Backup: 1 November 2026, 10:00:00 AM", window.backups_text.get("1.0", "end"))
            window.backups_close()
            later = app._backup_details(dialog, self.save_folder, older)
            later.withdraw()
            self.assertIn("Save 4: ", later.backups_text.get("1.0", "end"))
            later.backups_close()
            dialog.destroy()

    def test_the_tools_open_details(self):
        gui = (ROOT / "src" / "vf2_tools_gui.py").read_text(encoding="utf-8")
        self.assertIn('ttk.Button(buttons, text="Details...", command=show_details)', gui)
        self.assertIn("vf2_backup_details_window.show_backup_details(dialog, folders, item[0], item[1].path)", gui)
        self.assertIn('frame, "Details...",', gui)


if __name__ == "__main__":
    unittest.main()
