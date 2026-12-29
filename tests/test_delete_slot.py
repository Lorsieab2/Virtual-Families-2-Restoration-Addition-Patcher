#!/usr/bin/env python3
"""Delete Player Slot (src/vf2_delete_slot.py): every file tied to a slot goes to the Recycle Bin; pictures stay.

The fake save folder is Copy Player Slot's (tests/test_copy_slot.py Base). The Recycle Bin is always a stand-in that
moves the files into a temp "bin" folder: no test ever calls Windows' Recycle Bin.
"""
from __future__ import annotations

import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_copy_slot as tc  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_delete_slot as ds  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402

WHEN = tc.WHEN
PATCHER, DATA = tc.PATCHER, tc.DATA


class FakeBin:
    """Moves each file into a temp folder beside the save folder, as the Recycle Bin keeps it; ``refuse`` makes the
    n-th call fail before anything moves."""

    def __init__(self, folder: Path, refuse: int | None = None):
        self.root = folder.parent / "bin"
        self.folder = folder
        self.calls: list[list[Path]] = []        # what each call was handed: files, or whole folders
        self.files: list[Path] = []              # every file those held
        self.kept: dict[Path, Path] = {}
        self.refuse = refuse

    def __call__(self, paths):
        self.calls.append(list(paths))
        if self.refuse is not None and len(self.calls) > self.refuse:
            raise OSError("the stand-in Recycle Bin refused")
        for path in paths:
            self.files += sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
            place = self.root / str(len(self.kept))
            place.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(place))
            self.kept[path] = place

    def put_back(self) -> None:
        for path, place in self.kept.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(place), str(path))


class Base(tc.Base):
    def setUp(self):
        super().setUp()
        self.put(f"{DATA}/Names/Virtual Families 21.ldw.txt", b"VF2 Names 2\n")
        # A whole-folder backup (every slot) and a folder Copy set aside from Save 1, and one from Save 2.
        self.backup = sb.copy_save_folder(self.folder, WHEN, suffix=sb.BEFORE_COPY).backup_folder
        self.aside = self.put(f"Backups/{cs.aside_name(WHEN, 1, 'Old')}/Virtual Families 21.ldw", b"old family").parent
        self.other_aside = self.put(f"Backups/{cs.aside_name(WHEN, 2, 'A - Save 1 - B')}/Virtual Families 22.ldw",
                                    b"slot 2's").parent

    def delete(self, slot=1, **kw):
        kw.setdefault("processes", tc.NoGame())
        kw.setdefault("recycle", FakeBin(self.folder))
        return ds.delete_slot(self.folder, slot, **kw)


class DeleteTests(Base):
    def test_the_doublers_file_goes_with_the_slot(self):
        """The Money and Food Doublers files of the slot (its save's and the previous save's) go to the Recycle Bin
        with the slot; another slot's stays."""
        from test_sidecar_rekey import doublers_sidecar
        for number in (1, 21, 2):
            self.put(f"{DATA}/Doublers/Virtual Families 2{number}.ldw.dat",
                     doublers_sidecar((self.folder / r.save_file_name(number)).read_bytes()))
        fake = FakeBin(self.folder)
        self.assertIsNone(self.delete(recycle=fake).problem)
        after = self.snapshot(backups=True)
        for number in (1, 21):
            path = Path(f"{DATA}/Doublers/Virtual Families 2{number}.ldw.dat")
            self.assertNotIn(path, after)
            self.assertIn(self.folder / path, fake.kept)
        self.assertIn(Path(f"{DATA}/Doublers/Virtual Families 22.ldw.dat"), after)

    def test_every_file_of_the_slot_goes_to_the_recycle_bin_but_pictures(self):
        before = self.snapshot(backups=True)
        fake = FakeBin(self.folder)
        result = self.delete(recycle=fake)
        self.assertIsNone(result.problem)
        after = self.snapshot(backups=True)
        gone = set(before) - set(after)
        slot1 = [Path("Virtual Families 21.ldw"), Path("Virtual Families 221.ldw"),
                 Path(f"{DATA}/Children/Virtual Families 21.ldw.dat"), Path(f"{DATA}/Children/Virtual Families 221.ldw.dat"),
                 Path(f"{DATA}/Outfits/Virtual Families 21.ldw.dat"), Path(f"{DATA}/Outfits/Virtual Families 221.ldw.dat"),
                 Path(f"{DATA}/Names/Virtual Families 21.ldw.txt"),
                 Path(f"{PATCHER}/Save 1/Logs/Family History/Family History 1.txt"),
                 Path(f"{PATCHER}/Save 1/Logs/Family History/Family History 2.txt"),
                 Path(f"{PATCHER}/Save 1/Data/Family Tree/Virtual Families 2 Family Tree - Save 1.tree"),
                 Path(f"{PATCHER}/Save 1/Data/Family Tree/Virtual Families 2 Family Tree Edits - Save 1.json")]
        backup = self.backup.relative_to(self.folder)
        expected = set(slot1) | {backup / p for p in slot1} | {Path("Backups") / self.aside.name / "Virtual Families 21.ldw"}
        self.assertEqual(gone, expected)
        self.assertEqual(set(fake.kept), {self.folder / p for p in expected})       # only through the Recycle Bin
        picture = Path(f"{PATCHER}/Save 1/Family Tree/Virtual Families 2 Family Tree - Save 1.png")
        self.assertIn(picture, after)                                       # pictures stay
        self.assertIn(backup / picture, after)
        self.assertEqual(len(result.pictures), 2)
        # Other slots, shared files and other slots' set-aside folders are untouched.
        for key in (Path("Virtual Families 22.ldw"), Path("ldwLog.txt"), backup / "Virtual Families 22.ldw",
                    Path("Backups") / self.other_aside.name / "Virtual Families 22.ldw"):
            self.assertEqual(after[key], before[key])
        self.assertFalse(self.aside.exists())                                # its emptied set-aside folder removed
        self.assertFalse((self.folder / PATCHER / "Save 1" / "Logs").exists())
        # The settings file, last: NEW PLAYER, not in use. No new backup was made.
        settings = r.parse_settings(after[Path("Virtual Families 20.ldw")])
        self.assertEqual(settings.player_names[0], "NEW PLAYER")
        self.assertFalse(settings.slot_in_use[0])
        self.assertEqual(settings.player_names[1:], r.parse_settings(before[Path("Virtual Families 20.ldw")]).player_names[1:])
        self.assertEqual([b.path for b in sb.list_backups(self.folder)], [self.backup])
        self.assertEqual(result.backups_touched, 1)
        self.assertEqual(result.asides, [self.aside])

    def test_a_last_names_record_waiting_to_be_set_aside_goes_with_its_waiting_files(self):
        """vf2lastnames_b200.dll's waiting file and numbered "(earlier family)" files go to the Recycle Bin with the
        slot's record; another slot's stay."""
        names = ("Virtual Families 2 Last Names - Save {n}.dat",
                 "Virtual Families 2 Last Names - Save {n} (waiting to be set aside).dat",
                 "Virtual Families 2 Last Names - Save {n} (earlier family) 2.dat")
        mine = [self.put(f"{PATCHER}/Save 1/Data/Last Names/{name.format(n=1)}", b"VF2 LAST NAMES v1\n")
                for name in names]
        other = self.put(f"{PATCHER}/Save 2/Data/Last Names/{names[1].format(n=2)}", b"VF2 LAST NAMES v1\n")
        fake = FakeBin(self.folder)
        result = self.delete(recycle=fake)
        self.assertIsNone(result.problem)
        for path in mine:
            with self.subTest(path=path.name):
                self.assertFalse(path.exists())
                self.assertIn(path, fake.kept)
        self.assertTrue(other.exists())

    def test_a_number_names_file_waiting_to_be_set_aside_goes_with_its_waiting_files(self):
        """The Number Names file's waiting file and numbered "(earlier family)" files go to the Recycle Bin with the
        slot's file, as the Last Names ones do; another slot's stay."""
        names = ("Virtual Families 2 Number Names - Save {n}.dat",
                 "Virtual Families 2 Number Names - Save {n} (earlier family).dat",
                 "Virtual Families 2 Number Names - Save {n} (waiting to be set aside).dat",
                 "Virtual Families 2 Number Names - Save {n} (earlier family) 2.dat")
        mine = [self.put(f"{PATCHER}/Save 1/Data/Number Names/{name.format(n=1)}", b"VF2 NUMBER NAMES v1\n")
                for name in names]
        other = self.put(f"{PATCHER}/Save 2/Data/Number Names/{names[2].format(n=2)}", b"VF2 NUMBER NAMES v1\n")
        fake = FakeBin(self.folder)
        result = self.delete(recycle=fake)
        self.assertIsNone(result.problem)
        for path in mine:
            with self.subTest(path=path.name):
                self.assertFalse(path.exists())
                self.assertIn(path, fake.kept)
        self.assertTrue(other.exists())

    def test_a_recycle_bin_restore_brings_every_file_back(self):
        before = self.snapshot(backups=True)
        fake = FakeBin(self.folder)
        self.delete(recycle=fake)
        fake.put_back()
        after = self.snapshot(backups=True)
        for key, data in before.items():
            if key.name != "Virtual Families 20.ldw":
                self.assertEqual(after.get(key), data, str(key))

    def test_a_running_game_or_a_changed_slot_is_refused(self):
        before = self.snapshot(backups=True)
        fake = FakeBin(self.folder)
        with self.assertRaises(ds.GameRunning):
            self.delete(processes=tc.Running(), recycle=fake)
        shown = ds.plan_delete(self.folder, 1).signature()
        self.put(f"{PATCHER}/Save 1/Logs/Family History/Family History 3.txt", b"new")
        with self.assertRaisesRegex(ds.DeleteError, "changed after you confirmed"):
            self.delete(expected=shown, recycle=fake)
        self.assertEqual(fake.calls, [])
        (self.folder / f"{PATCHER}/Save 1/Logs/Family History/Family History 3.txt").unlink()
        self.assertEqual(self.snapshot(backups=True), before)

    def test_a_refused_batch_stops_and_says_what_went(self):
        result = self.delete(recycle=FakeBin(self.folder, refuse=1))
        self.assertIn("could not send every file", result.problem)
        self.assertTrue(result.recycled)
        self.assertTrue(result.not_recycled)
        self.assertTrue(all(not p.exists() for p in result.recycled))
        self.assertTrue(all(p.exists() for p in result.not_recycled))
        # The save itself went in the first batch, so the settings no longer list it.
        self.assertFalse(r.parse_settings((self.folder / "Virtual Families 20.ldw").read_bytes()).slot_in_use[0])

    def test_a_refused_first_batch_leaves_the_settings_alone(self):
        before = self.snapshot(backups=True)
        result = self.delete(recycle=FakeBin(self.folder, refuse=0))
        self.assertEqual(result.recycled, [])
        self.assertEqual(self.snapshot(backups=True), before)


class FastTests(Base):
    """The Virtual Villagers patcher's PR #876 (the owner, 2026-11-25: "almost instant"): one Recycle Bin call for
    each part (the save folder, each backup, each set-aside folder), a folder holding nothing but 30 or more of the
    slot's files sent whole -- the same files, every one still checked afterwards."""

    def many_logs(self, count=300):
        for n in range(count):
            self.put(f"{PATCHER}/Save 1/Logs/Family History/Family History {n + 3}.txt", b"Family: Lorsieab2 (Save 1)\r\n")

    def test_one_call_for_each_part_and_a_slot_folder_goes_whole(self):
        self.many_logs()
        plan = ds.plan_delete(self.folder, 1)
        fake = FakeBin(self.folder)
        result = self.delete(recycle=fake)
        self.assertIsNone(result.problem)
        self.assertEqual(len(fake.calls), len([g for g in plan.groups if g.files]))
        history = self.folder / PATCHER / "Save 1" / "Logs"
        self.assertIn(history, fake.calls[0])                      # 300+ files, one item
        self.assertLess(len(fake.calls[0]), 40)
        # Exactly the planned files went: no more, no fewer.
        self.assertEqual(sorted(str(p).casefold() for p in fake.files), sorted(str(p).casefold() for p in plan.files))
        self.assertEqual(sorted(map(str, result.recycled)), sorted(map(str, plan.files)))
        self.assertEqual(result.not_recycled, [])

    def test_a_folder_with_a_picture_another_file_or_few_files_is_never_sent_whole(self):
        self.many_logs(ds.WHOLE_FOLDER_FROM)
        slot = self.folder / PATCHER / "Save 1"
        plan = ds.plan_delete(self.folder, 1)
        (main,) = [g for g in plan.groups if g.where == ""]
        items = [place for place, _held in ds._recycle_items(main.root, main.files)]
        self.assertNotIn(slot, items)                               # its Family Tree picture stays
        self.assertNotIn(slot / "Family Tree", items)
        self.assertIn(slot / "Logs", items)                         # the logs beside it still go whole
        small = slot / "Data" / "Family Tree"                       # two files: sent one by one
        self.assertNotIn(small, items)
        self.assertTrue({p for p in main.files if small in p.parents} <= set(items))
        # A file the plan does not list keeps its folder from going whole.
        logs = [p for p in main.files if (slot / "Logs") in p.parents]
        items = [place for place, _held in ds._recycle_items(main.root, logs[1:])]
        self.assertNotIn(slot / "Logs", items)
        self.assertNotIn(logs[0], items)
        self.assertEqual({p for _place, held in ds._recycle_items(main.root, logs[1:]) for p in held}, set(logs[1:]))
        fake = FakeBin(self.folder)
        result = self.delete(recycle=fake)
        self.assertIsNone(result.problem)
        picture = slot / "Family Tree" / "Virtual Families 2 Family Tree - Save 1.png"
        self.assertEqual(picture.read_bytes(), b"\x89PNG picture")
        self.assertNotIn(str(picture).casefold(), {str(p).casefold() for p in fake.files})

    def test_files_left_behind_by_a_call_that_said_yes_are_reported_exactly(self):
        fake = FakeBin(self.folder)
        stuck = self.folder / "Virtual Families 21.ldw"

        def leaves_the_save(paths):              # Windows says yes, but one file is still there
            fake([p for p in paths if p != stuck])

        plan = ds.plan_delete(self.folder, 1)
        result = self.delete(recycle=leaves_the_save)
        self.assertIn("could not send every file", result.problem)
        later = {str(p) for g in plan.groups if g.where for p in g.files}       # the backups', never sent
        self.assertEqual(sorted(map(str, result.not_recycled)), sorted(later | {str(stuck)}))
        self.assertEqual(sorted(map(str, result.recycled + result.not_recycled)), sorted(map(str, plan.files)))
        self.assertEqual(len(fake.calls), 1)     # stopped: no backup was touched
        self.assertTrue(stuck.is_file())

    def test_a_running_game_sends_nothing(self):
        self.many_logs()
        before = self.snapshot(backups=True)
        fake = FakeBin(self.folder)
        with self.assertRaises(ds.GameRunning):
            self.delete(processes=tc.Running(), recycle=fake)
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.snapshot(backups=True), before)

    def test_the_drive_question_is_asked_early_only_for_the_real_recycle_bin(self):
        from unittest import mock
        with mock.patch.object(ds, "warm_recycle_bin") as warm:
            ds.confirm_and_delete(lambda *a: False, lambda *a: False, lambda work: work(), self.folder, 1,
                                  processes=tc.NoGame(), recycle=FakeBin(self.folder))
            warm.assert_not_called()
            ds.confirm_and_delete(lambda *a: False, lambda *a: False, lambda work: work(), self.folder, 1,
                                  processes=tc.NoGame())
            warm.assert_called_once_with(self.folder)


class DeletableSlotsTests(Base):
    def test_every_slot_with_files_is_listed(self):
        self.put(f"{DATA}/Outfits/Virtual Families 25.ldw.dat", b"leftover")
        labels = dict(ds.deletable_slots(self.folder))
        self.assertEqual(labels[1], "Save 1: Lorsieab2")
        self.assertEqual(labels[5], f"Save 5: {ds.NO_SAVE}")
        self.assertNotIn(3, labels)                       # nothing at all
        self.assertIn(2, labels)

    def test_a_stopped_delete_can_be_finished(self):
        self.delete(recycle=FakeBin(self.folder, refuse=1))
        self.assertIn(1, dict(ds.deletable_slots(self.folder)))
        result = self.delete()
        self.assertIsNone(result.problem)
        self.assertNotIn(1, dict(ds.deletable_slots(self.folder)))


class ConfirmationTests(Base):
    def test_two_questions_and_no_at_either_changes_nothing(self):
        before = self.snapshot(backups=True)
        for answers in ((False, True), (True, False)):
            with self.subTest(answers=answers):
                fake = FakeBin(self.folder)
                asked, shown = [], []
                result = ds.confirm_and_delete(
                    lambda parent, title, text: asked.append(text) or answers[1],
                    lambda parent, title, text, lines, question: shown.append((text, question)) or answers[0],
                    lambda work: work(), self.folder, 1, processes=tc.NoGame(), recycle=fake)
                self.assertIsNone(result)
                self.assertEqual(len(shown), 1)
                self.assertEqual(shown[0][1], "Delete it?")
                self.assertEqual(len(asked), 0 if not answers[0] else 1)
                self.assertEqual(fake.calls, [])
        self.assertEqual(self.snapshot(backups=True), before)

    def test_yes_to_both_recycles_and_the_words_name_everything(self):
        fake = FakeBin(self.folder)
        asked, shown = [], []
        result = ds.confirm_and_delete(
            lambda parent, title, text: asked.append(text) or True,
            lambda parent, title, text, lines, question: shown.append((text, lines)) or True,
            lambda work: work(), self.folder, 1, processes=tc.NoGame(), recycle=fake)
        text, lines = shown[0]
        self.assertIn("Every file of Save 1 (Lorsieab2) goes to the Recycle Bin", text)
        # The end-to-end check (2026-11-27): the backups' copies and a move's undo copy are named plainly.
        self.assertIn("this slot's copies inside 1 earlier backup(s) of the save folder, even a backup made when the "
                      "slot held an older family, and a move's \"(before move)\" backup", text)
        self.assertIn("1 folder(s) of files a copy or a move set aside from this slot", text)
        self.assertIn("a move's undo copy", text)
        self.assertIn("Pictures stay", text)
        self.assertEqual(sum(line.startswith("Recycled:") for line in lines), len(result.recycled))
        self.assertEqual(sum(line.startswith("Kept (pictures):") for line in lines), 2)
        self.assertTrue(asked[0].startswith("Delete Lorsieab2 from Save 1?"))
        self.assertIsNone(result.problem)

    def test_a_slot_with_no_save_is_named_as_the_vf1_patcher_names_it(self):
        # A slot whose save is gone is not "a family the game cannot load": the Virtual Families 1 patcher's words.
        cs.save_path(self.folder, 1).unlink()
        text = ds.delete_text(ds.plan_delete(self.folder, 1))
        self.assertIn("Every file of Save 1 (no family, leftover files) goes to the Recycle Bin", text)
        self.assertNotIn("cannot load", text)
        self.assertTrue(ds.delete_final_text(ds.plan_delete(self.folder, 1)).startswith("Delete the files from Save 1?"))
        cs.save_path(self.folder, 1).write_bytes(b"ldwg damaged")
        self.assertIn("(an unreadable save)", ds.delete_text(ds.plan_delete(self.folder, 1)))

    def test_the_question_names_the_revive_and_skin_tones_files(self):
        text = ds.delete_text(ds.plan_delete(self.folder, 1))
        self.assertIn("the Revive snapshots, the skin tones,", text)


class TimeSkipTests(Base):
    def test_the_time_skip_files_go_to_the_recycle_bin_with_the_slot(self):
        """b200time's Time Skip files of N and N+20, in the save folder and in a whole-folder backup, go to the
        Recycle Bin as the sidecars do; another slot's stays."""
        ours = [Path(f"{tc.TIME_SKIP}/Virtual Families 21.ldw.dat"), Path(f"{tc.TIME_SKIP}/Virtual Families 221.ldw.dat")]
        for relative in ours:
            self.put(str(relative), tc.time_skip_file())
        other = self.put(f"{tc.TIME_SKIP}/Virtual Families 22.ldw.dat", tc.time_skip_file(5, 1))
        backup = sb.copy_save_folder(self.folder, tc.datetime(2026, 11, 1, 9, 0, 0)).backup_folder
        inside = {relative: path for relative, path in sb.backup_contents(backup).items()}
        plan = ds.plan_delete(self.folder, 1)
        listed = set(plan.files)
        self.assertTrue({self.folder / p for p in ours} <= listed and {inside[p] for p in ours} <= listed)
        self.assertNotIn(other, listed)
        fake = FakeBin(self.folder)
        result = self.delete(recycle=fake)
        self.assertIsNone(result.problem)
        for relative in ours:
            self.assertFalse((self.folder / relative).exists())
            self.assertFalse(inside[relative].exists())
            self.assertIn(self.folder / relative, fake.files)
        self.assertEqual(other.read_bytes(), tc.time_skip_file(5, 1))


if __name__ == "__main__":
    unittest.main()
