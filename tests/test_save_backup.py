#!/usr/bin/env python3
"""Back Up Saves / Restore Saves for Virtual Families 2 (src/vf2_save_backup.py).

Every test works on a temp copy built here: the player's real Documents\\LDW is never read or written.
"""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_save_backup as sb
import vf2_save_layout as layout

FOLDER = "Virtual Families 2 - Modded B202"


class FakeProcesses:
    def __init__(self, running=0, exes=None):
        self.running = running
        self.exes = exes if exes is not None else [FOLDER + ".exe"]     # every running exe, as the OS lists them
        self.suspended = []
        self.resumed = []
        self.refuse = False
        self.fail_resume = False

    def find_game(self, save_folder_name):
        self.last_folder = save_folder_name
        # like the real thing: an exe belongs to the folder named by its name cut at the first dot
        mine = [e for e in self.exes if e.casefold().endswith(".exe") and e.split(".", 1)[0].casefold() == save_folder_name.casefold()]
        return [(100 + i, mine[i % len(mine)]) for i in range(self.running)] if mine else []

    def suspend(self, pid, exe_name):
        if self.refuse:
            raise sb.PauseRefused(f"{exe_name} could not be paused")
        self.suspended.append(pid)
        return pid

    def resume(self, handle):
        if self.fail_resume:
            raise sb.BackupError("could not resume")
        self.resumed.append(handle)


class TempSaves(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.docs = Path(self._tmp.name) / "Documents"
        self.folder = self.docs / "LDW" / FOLDER
        self.folder.mkdir(parents=True)
        self.clock = datetime(2026, 10, 24, 12, 0, 0)

    def write(self, relative, data):
        path = self.folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def populate(self):
        self.write("Virtual Families 20.ldw", b"settings")
        self.write("Virtual Families 21.ldw", b"family one")
        self.write("Virtual Families 21 - Copy.ldw", b"family one copy")
        self.write("Virtual Families 25.ldw", b"family five")
        self.write("Virtual Families 225.ldw", b"family five previous")
        self.write("ldwLog.txt", b"log")
        self.write(Path(layout.DATA) / "Children" / "Virtual Families 25.ldw.dat", b"kids five")
        self.write(Path(layout.DATA) / "Children" / "Virtual Families 21.ldw.dat", b"kids one")

    def tick(self):
        self.clock += timedelta(seconds=5)
        return self.clock


class FindingFolders(TempSaves):
    def test_lists_vf2_folders_and_never_vf1(self):
        ldw = self.docs / "LDW"
        for name in ("Virtual Families 2", "Virtual Families", "Virtual Families - Modded", "Virtual Families 2 - Copy (5)",
                     "Virtual Villagers - A New Home", "Plant Tycoon"):
            (ldw / name).mkdir()
        names = [p.name for p in sb.find_save_folders(self.docs)]
        self.assertEqual(names, [FOLDER, "Virtual Families 2", "Virtual Families 2 - Copy (5)"])

    def test_modded_folders_are_the_ticked_ones(self):
        self.assertTrue(sb.is_patcher_save_folder(FOLDER))
        self.assertTrue(sb.is_patcher_save_folder("virtual families 2 - modded playtest"))
        self.assertFalse(sb.is_patcher_save_folder("Virtual Families 2"))
        self.assertFalse(sb.is_patcher_save_folder("Virtual Families 2 - Copy (5)"))

    def test_no_documents_or_no_ldw_is_an_empty_list(self):
        self.assertEqual(sb.find_save_folders(None), [])
        self.assertEqual(sb.find_save_folders(Path(self._tmp.name) / "nowhere"), [])

    def test_exe_name_is_cut_at_its_first_dot_to_find_the_folder(self):
        self.assertEqual(sb.exe_save_folder_name(FOLDER + ".exe"), FOLDER)
        self.assertEqual(sb.exe_save_folder_name("Virtual Families 2.B202.test.exe"), "Virtual Families 2")
        self.assertFalse(hasattr(sb, "game_exe_name"))     # the exe is never guessed from a folder

    def test_a_dotted_exe_is_found_by_its_cut_name_and_a_lookalike_is_not(self):
        folder = self.docs / "LDW" / "Virtual Families 2"
        folder.mkdir()
        procs = FakeProcesses(running=1, exes=["Virtual Families 2.B202.exe", "Virtual Families 2 - Modded.exe", "Other.exe"])
        self.assertEqual(sb.running_games(folder, procs), [(100, "Virtual Families 2.B202.exe")])
        self.assertEqual(sb.running_game_names(folder, procs), "Virtual Families 2.B202.exe")
        self.assertEqual(sb.running_game_count(folder, procs), 1)
        self.assertEqual(sb.running_games(self.folder, procs), [])       # "- Modded" is another folder
        (folder / "Virtual Families 21.ldw").write_bytes(b"one")
        procs = FakeProcesses(running=1, exes=["Virtual Families 2.B202.exe"])
        self.assertEqual(sb.back_up_save_folder(folder, procs, self.clock).paused, 1)
        self.assertEqual(procs.resumed, procs.suspended)
        with self.assertRaises(sb.RestoreRefused):
            sb.restore_backup(folder, sb.list_backups(folder)[0].path, None, procs, self.tick())


class Backing(TempSaves):
    def test_backup_copies_saves_and_patcher_data_verified(self):
        self.populate()
        result = sb.back_up_save_folder(self.folder, FakeProcesses(), self.clock)
        self.assertEqual(result.file_count, 8)
        backup = result.backup_folder
        self.assertEqual(backup, self.folder / "Backups" / "2026-10-24 12-00-00")
        for relative in sb.files_to_back_up(self.folder):
            self.assertEqual((backup / relative).read_bytes(), (self.folder / relative).read_bytes())
        self.assertTrue((backup / layout.DATA / "Children" / "Virtual Families 25.ldw.dat").is_file())
        self.assertEqual(result.paused, 0)

    def test_backup_keeps_file_times(self):
        self.populate()
        before = (self.folder / "Virtual Families 21.ldw").stat().st_mtime_ns
        result = sb.back_up_save_folder(self.folder, FakeProcesses(), self.clock)
        after = (result.backup_folder / "Virtual Families 21.ldw").stat().st_mtime_ns
        self.assertLess(abs(after - before), 2_000_000_000)

    def test_a_backup_never_contains_the_backups_folder_or_overwrites_an_older_one(self):
        self.populate()
        first = sb.back_up_save_folder(self.folder, FakeProcesses(), self.clock)
        second = sb.back_up_save_folder(self.folder, FakeProcesses(), self.clock)   # the same second
        self.assertNotEqual(first.backup_folder, second.backup_folder)
        self.assertTrue(second.backup_folder.name.endswith(" 2"))
        self.assertEqual(second.file_count, 8)       # the first backup is not inside the second
        self.assertEqual(len(sb.list_backups(self.folder)), 2)

    def test_running_game_is_paused_then_resumed(self):
        self.populate()
        procs = FakeProcesses(running=2)
        result = sb.back_up_save_folder(self.folder, procs, self.clock)
        self.assertEqual(result.paused, 2)
        self.assertEqual(sorted(procs.resumed), sorted(procs.suspended))
        self.assertEqual(procs.last_folder, FOLDER)

    def test_game_that_cannot_be_paused_is_never_copied(self):
        self.populate()
        procs = FakeProcesses(running=1)
        procs.refuse = True
        with self.assertRaises(sb.PauseRefused):
            sb.back_up_save_folder(self.folder, procs, self.clock)
        self.assertFalse((self.folder / "Backups").exists())

    def test_a_failed_resume_is_reported_but_the_backup_stands(self):
        self.populate()
        procs = FakeProcesses(running=1)
        procs.fail_resume = True
        result = sb.back_up_save_folder(self.folder, procs, self.clock)
        self.assertEqual(len(result.resume_problems), 1)
        self.assertEqual(len(sb.list_backups(self.folder)), 1)

    def test_empty_folder_is_refused(self):
        with self.assertRaises(sb.BackupError):
            sb.copy_save_folder(self.folder, self.clock)

    def test_incomplete_copy_is_set_aside_and_never_listed(self):
        self.populate()
        original = sb._copy_one

        def broken(source, destination):
            if source.name.endswith("25.ldw"):
                raise sb.BackupError("disk full")
            return original(source, destination)

        sb._copy_one = broken
        try:
            with self.assertRaises(sb.BackupError):
                sb.copy_save_folder(self.folder, self.clock)
        finally:
            sb._copy_one = original
        self.assertEqual(sb.list_backups(self.folder), [])
        self.assertTrue(any(p.name.endswith(sb.INCOMPLETE) for p in (self.folder / "Backups").iterdir()))

    def test_list_is_newest_first_and_labels_before_restore(self):
        self.populate()
        a = sb.copy_save_folder(self.folder, self.clock)
        b = sb.copy_save_folder(self.folder, self.tick(), suffix=sb.BEFORE_RESTORE)
        listed = sb.list_backups(self.folder)
        self.assertEqual([i.path for i in listed], [b.backup_folder, a.backup_folder])
        self.assertTrue(listed[0].before_restore)
        self.assertIn("(before restore)", listed[0].label)
        self.assertEqual(listed[1].slots, [1, 5])


class Slots(unittest.TestCase):
    def test_slot_attribution(self):
        slot = lambda name: sb.file_slot(Path(name))
        self.assertEqual(slot("Virtual Families 25.ldw"), 5)
        self.assertEqual(slot("virtual families 25.ldw"), 5)
        self.assertEqual(slot("Virtual Families 225.ldw"), 5)            # slot 5's previous save
        self.assertEqual(slot("Virtual Families 221.ldw"), 1)
        self.assertEqual(slot("Virtual Families 20.ldw"), "settings")
        self.assertEqual(slot("Virtual Families 2 Patcher Data/Children/Virtual Families 23.ldw.dat"), 3)
        self.assertIsNone(slot("Virtual Families 2 Patcher Data/Children/notes.txt"))
        self.assertEqual(sb.file_slot(Path("ldwLog.txt")), "engine log")
        self.assertIsNone(sb.file_slot(Path("sub/ldwLog.txt")))

    def test_a_name_without_the_exact_pattern_is_unknown(self):
        slot = lambda name: sb.file_slot(Path(name))
        for name in ("Virtual Families221.ldw",          # the player's own copy: no space after "Families"
                     "Virtual Families21.ldw", "Virtual Families 21 - Copy.ldw", "Virtual Families 205.ldw",
                     "Virtual Families 226.ldw", "Virtual Families 220.ldw", "Virtual Families 245.ldw",
                     "Virtual Families 26.ldw", "Virtual Families 2 1.ldw", "Virtual Families 21.ldw.bak",
                     "Virtual Families 21.ldw.dat", "Virtual Families 2 Patcher Data/Virtual Families 21.ldw.dat",
                     "Virtual Families 2 Patcher Data/Children/Virtual Families 21 - Copy.ldw.dat",
                     "Virtual Families 2 Patcher Data/Children/Virtual Families 226.ldw.dat",
                     "Virtual Families 2 Patcher Data/Other/Virtual Families 21.ldw.dat",
                     "sub/Virtual Families 21.ldw"):
            self.assertIsNone(slot(name), name)
        # The previous save's sidecars (the DLLs rotate them with it) are its slot's, in both sidecar folders.
        self.assertEqual(slot("Virtual Families 2 Patcher Data/Children/Virtual Families 221.ldw.dat"), 1)
        self.assertEqual(slot("Virtual Families 2 Patcher Data/Outfits/Virtual Families 225.ldw.dat"), 5)

    def test_shared_files_belong_to_no_family(self):
        self.assertEqual(sb.file_slot(Path("wc.dat")), "shared")
        self.assertEqual(sb.file_slot(Path("WC.DAT")), "shared")
        self.assertIsNone(sb.file_slot(Path("sub/wc.dat")))
        self.assertEqual(sb.slots_in([Path("wc.dat"), Path("Virtual Families 20.ldw"), Path("ldwLog.txt"),
                                      Path("Virtual Families221.ldw"), Path("Virtual Families 223.ldw")]), [3])


class SlotRestoreLeavesUnknownAndSharedFiles(TempSaves):
    def test_a_slot_restore_never_touches_unknown_or_shared_files_but_a_whole_restore_does(self):
        self.populate()
        self.write("Virtual Families221.ldw", b"player copy")
        self.write("wc.dat", b"wc")
        self.write("Virtual Families 20.ldw", b"settings")
        backup = sb.copy_save_folder(self.folder, self.clock).backup_folder
        for name in ("Virtual Families221.ldw", "wc.dat", "Virtual Families 20.ldw", "Virtual Families 21.ldw"):
            self.write(name, b"CHANGED")
        plan = sb.plan_restore(self.folder, backup, 1)
        self.assertEqual({p.name for p in plan.replace}, {"Virtual Families 21.ldw"})
        sb.restore_backup(self.folder, backup, 1, FakeProcesses(), self.tick())
        for name in ("Virtual Families221.ldw", "wc.dat", "Virtual Families 20.ldw"):
            self.assertEqual((self.folder / name).read_bytes(), b"CHANGED", name)
        sb.restore_backup(self.folder, backup, None, FakeProcesses(), self.tick())
        self.assertEqual((self.folder / "Virtual Families221.ldw").read_bytes(), b"player copy")
        self.assertEqual((self.folder / "wc.dat").read_bytes(), b"wc")
        self.assertEqual((self.folder / "Virtual Families 20.ldw").read_bytes(), b"settings")


class Restoring(TempSaves):
    def backup_then_change(self):
        self.populate()
        backup = sb.copy_save_folder(self.folder, self.clock).backup_folder
        self.write("Virtual Families 21.ldw", b"family one CHANGED")
        self.write("Virtual Families 25.ldw", b"family five CHANGED")
        self.write("Virtual Families 24.ldw", b"a family born after the backup")
        self.write("ldwLog.txt", b"newer log")
        return backup

    def test_plan_lists_exactly_the_changes(self):
        backup = self.backup_then_change()
        plan = sb.plan_restore(self.folder, backup)
        self.assertEqual({p.name for p in plan.replace}, {"Virtual Families 21.ldw", "Virtual Families 25.ldw"})
        self.assertEqual([p.name for p in plan.remove], ["Virtual Families 24.ldw"])
        self.assertEqual(plan.add, [])
        self.assertNotIn(Path("ldwLog.txt"), plan.replace + plan.remove)
        self.assertTrue(plan.changes)

    def test_planning_changes_nothing(self):
        backup = self.backup_then_change()
        before = {p: (self.folder / p).read_bytes() for p in sb.files_to_back_up(self.folder)}
        sb.plan_restore(self.folder, backup)
        sb.plan_restore(self.folder, backup, 5)
        after = {p: (self.folder / p).read_bytes() for p in sb.files_to_back_up(self.folder)}
        self.assertEqual(before, after)

    def test_whole_restore_backs_up_what_it_replaces_first(self):
        backup = self.backup_then_change()
        result = sb.restore_backup(self.folder, backup, None, FakeProcesses(), self.tick())
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), b"family one")
        self.assertFalse((self.folder / "Virtual Families 24.ldw").exists())
        self.assertEqual((self.folder / "ldwLog.txt").read_bytes(), b"newer log")
        saved = result.before_restore.backup_folder
        self.assertTrue(saved.name.endswith("Before Restore"))
        self.assertEqual((saved / "Virtual Families 21.ldw").read_bytes(), b"family one CHANGED")
        self.assertEqual((saved / "Virtual Families 24.ldw").read_bytes(), b"a family born after the backup")
        self.assertEqual((backup / "Virtual Families 21.ldw").read_bytes(), b"family one")   # the backup is untouched

    def test_a_restore_can_be_undone_from_the_before_restore_backup(self):
        backup = self.backup_then_change()
        changed = {p: (self.folder / p).read_bytes() for p in sb.files_to_back_up(self.folder)}
        result = sb.restore_backup(self.folder, backup, None, FakeProcesses(), self.tick())
        sb.restore_backup(self.folder, result.before_restore.backup_folder, None, FakeProcesses(), self.tick())
        self.assertEqual(changed, {p: (self.folder / p).read_bytes() for p in sb.files_to_back_up(self.folder)})

    def test_one_slot_restore_touches_only_that_family(self):
        backup = self.backup_then_change()
        sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        self.assertEqual((self.folder / "Virtual Families 25.ldw").read_bytes(), b"family five")
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), b"family one CHANGED")
        self.assertEqual((self.folder / "Virtual Families 24.ldw").read_bytes(), b"a family born after the backup")

    def test_one_slot_plan_includes_that_slots_sidecar_and_previous_save(self):
        self.populate()
        backup = sb.copy_save_folder(self.folder, self.clock).backup_folder
        self.write(Path(layout.DATA) / "Children" / "Virtual Families 25.ldw.dat", b"kids five CHANGED")
        self.write("Virtual Families 225.ldw", b"previous CHANGED")
        plan = sb.plan_restore(self.folder, backup, 5)
        self.assertEqual({p.name for p in plan.replace}, {"Virtual Families 25.ldw.dat", "Virtual Families 225.ldw"})

    def test_a_slot_the_backup_lacks_is_refused(self):
        backup = self.backup_then_change()
        with self.assertRaises(sb.RestoreRefused):
            sb.plan_restore(self.folder, backup, 3)

    def test_nothing_to_restore_changes_nothing_and_makes_no_extra_backup(self):
        self.populate()
        backup = sb.copy_save_folder(self.folder, self.clock).backup_folder
        result = sb.restore_backup(self.folder, backup, None, FakeProcesses(), self.tick())
        self.assertIsNone(result.before_restore)
        self.assertEqual(len(sb.list_backups(self.folder)), 1)

    def test_a_running_game_blocks_the_restore_before_anything_changes(self):
        backup = self.backup_then_change()
        with self.assertRaises(sb.RestoreRefused):
            sb.restore_backup(self.folder, backup, None, FakeProcesses(running=1), self.tick())
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), b"family one CHANGED")
        self.assertEqual(len(sb.list_backups(self.folder)), 1)      # no before-restore backup either

    def test_a_failure_part_way_puts_every_file_back(self):
        backup = self.backup_then_change()
        changed = {p: (self.folder / p).read_bytes() for p in sb.files_to_back_up(self.folder)}
        original = sb._place
        calls = []

        def flaky(source, target):
            calls.append(target.name)
            if len(calls) == 2 and source.is_relative_to(backup):
                raise sb.BackupError("simulated disk error")
            return original(source, target)

        sb._place = flaky
        try:
            with self.assertRaises(sb.BackupError) as caught:
                sb.restore_backup(self.folder, backup, None, FakeProcesses(), self.tick())
        finally:
            sb._place = original
        self.assertIn("nothing changed", str(caught.exception))
        self.assertEqual(changed, {p: (self.folder / p).read_bytes() for p in sb.files_to_back_up(self.folder)})

    def test_only_this_folders_backups_can_be_restored_or_deleted(self):
        self.populate()
        other = self.docs / "LDW" / "Virtual Families 2"
        other.mkdir()
        (other / "Virtual Families 21.ldw").write_bytes(b"x")
        foreign = sb.copy_save_folder(other, self.clock).backup_folder
        with self.assertRaises(sb.RestoreRefused):
            sb.plan_restore(self.folder, foreign)
        with self.assertRaises(sb.RestoreRefused):
            sb.delete_backup(self.folder, foreign)
        with self.assertRaises(sb.RestoreRefused):
            sb.plan_restore(self.folder, self.folder)

    def test_delete_removes_one_backup_only(self):
        self.populate()
        a = sb.copy_save_folder(self.folder, self.clock).backup_folder
        b = sb.copy_save_folder(self.folder, self.tick()).backup_folder
        sb.delete_backup(self.folder, a)
        self.assertEqual([i.path for i in sb.list_backups(self.folder)], [b])
        self.assertTrue((self.folder / "Virtual Families 21.ldw").is_file())


class RestoreIsLogged(TempSaves):
    LOG = Path(sb.PATCHER_FOLDER) / "Save 5" / "Logs" / "Family History" / "Family History 1.txt"
    OLD = b"[2026-10-20 08:00:00] Death 1\r\n  Name: Ann\r\n\r\n"

    def backup_then_play(self):
        self.populate()
        self.write(self.LOG, self.OLD)
        backup = sb.copy_save_folder(self.folder, self.clock).backup_folder
        self.write("Virtual Families 21.ldw", b"family one CHANGED")
        self.write("Virtual Families 25.ldw", b"family five CHANGED")
        self.write(self.LOG, self.OLD + b"[2026-10-21 08:00:00] Death 2\r\n  Name: Bob\r\n\r\n")
        return backup

    def record(self, number, backup, restored, before):
        return (f"[{self.clock:%Y-%m-%d %H:%M:%S}] Backup restored {number}\r\n  Restored from: {backup.name}\r\n"
                f"  Restored: {restored}\r\n  The saves before the restore: {before.name}\r\n"
                "  How: Restore Saves\r\n\r\n").encode()

    def test_a_slot_restore_adds_one_record_to_the_backups_log(self):
        backup = self.backup_then_play()
        result = sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        self.assertEqual((self.folder / self.LOG).read_bytes(),
                         self.OLD + self.record(1, backup, "Save 5", result.before_restore.backup_folder))
        self.assertEqual((backup / self.LOG).read_bytes(), self.OLD)                # the backup is untouched
        self.assertFalse(list((self.folder / self.LOG).parent.glob("*.tmp")))

    def test_a_whole_restore_logs_each_changed_slot_that_has_a_log_and_starts_none(self):
        backup = self.backup_then_play()
        result = sb.restore_backup(self.folder, backup, None, FakeProcesses(), self.tick())
        self.assertEqual((self.folder / self.LOG).read_bytes(), self.OLD + self.record(
            1, backup, "the whole save folder", result.before_restore.backup_folder))
        self.assertFalse((self.folder / sb.PATCHER_FOLDER / "Save 1").exists())    # slot 1 changed but has no log

    def test_a_just_restored_backup_already_matches_and_numbers_go_on(self):
        backup = self.backup_then_play()
        first = sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        plan = sb.plan_restore(self.folder, backup, 5)
        self.assertEqual(plan.changes, 0)
        self.assertIn(self.LOG, plan.unchanged)
        self.assertEqual(sb.plan_restore(self.folder, backup).replace, [Path("Virtual Families 21.ldw")])    # slot 1 still differs
        again = sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        self.assertIsNone(again.before_restore)                                    # nothing done, nothing logged
        self.write("Virtual Families 25.ldw", b"family five again")
        third = sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        log = (self.folder / self.LOG).read_bytes()
        self.assertTrue(log.startswith(self.OLD + b"[2026-10-24 12:00:05] Backup restored 1\r\n"))
        self.assertTrue(log.endswith(self.record(2, backup, "Save 5", third.before_restore.backup_folder)))
        self.assertIn(first.before_restore.backup_folder.name.encode(), log)

    def test_only_trailing_restore_records_are_ignored(self):
        backup = self.backup_then_play()
        sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        log = self.folder / self.LOG
        restored = log.read_bytes()
        for extra in (b"[2026-10-25 08:00:00] Death 2\r\n  Name: Bob\r\n\r\n",       # a family event after it
                      b"[2026-10-25 08:00:00] Backup restored 2\r\n  How: Restore Saves\r\n",   # cut short
                      b"stray text\r\n"):
            with self.subTest(extra=extra):
                log.write_bytes(restored + extra)
                self.assertIn(self.LOG, sb.plan_restore(self.folder, backup, 5).replace)
        log.write_bytes(b"[2026-10-19 08:00:00] Backup restored 1\r\n  How: Restore Saves\r\n\r\n" + self.OLD)
        self.assertIn(self.LOG, sb.plan_restore(self.folder, backup, 5).replace)   # not after the backup's own

    def test_a_log_that_cannot_be_written_leaves_the_restore_done(self):
        self.populate()
        self.write(self.LOG, self.OLD)
        backup = sb.copy_save_folder(self.folder, self.clock).backup_folder
        self.write("Virtual Families 25.ldw", b"family five CHANGED")
        log = self.folder / self.LOG
        log.chmod(0o444)                                     # the log cannot be replaced
        self.addCleanup(log.chmod, 0o666)
        result = sb.restore_backup(self.folder, backup, 5, FakeProcesses(), self.tick())
        self.assertEqual([p.name for p in result.plan.replace], ["Virtual Families 25.ldw"])
        self.assertEqual((self.folder / "Virtual Families 25.ldw").read_bytes(), b"family five")
        self.assertEqual(log.read_bytes(), self.OLD)
        self.assertFalse(list(log.parent.glob("*.tmp")))


class RestoreIsLoggedWithShortNames(RestoreIsLogged):
    """The same, with the log at its short place ("Patcher\\Save 5\\Logs\\History 1.txt")."""
    LOG = Path("Patcher") / "Save 5" / "Logs" / "History 1.txt"


if __name__ == "__main__":
    unittest.main()
