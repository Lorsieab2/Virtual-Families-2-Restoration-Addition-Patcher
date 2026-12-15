"""Every Python reader and writer of a save's data files asks the router (src/vf2_save_layout.py; the source scan is
in tests/test_save_layout.py): a file the player moved into "Virtual Families 2 Patcher\\Save <S>\\Data\\<Kind>" is
found there, a writer writes where route() says, the readers of both places see either, and Copy, Move, Delete,
Back Up and Restore carry both places. Where everything is still in the shared place (the default), every one of
them reads and writes there, as before.

Every test works on Copy Player Slot's save folder in a temporary folder (tests/test_copy_slot.py Base), with one or
more files moved into the save's own folder by hand; nothing real is touched.
"""
from __future__ import annotations

import os
import shutil
import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_copy_slot as tc  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_delete_slot as ds  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_log_tools as log_tools  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_move_slot as ms  # noqa: E402
import vf2_names as names  # noqa: E402
import vf2_people_pictures as pp  # noqa: E402
import vf2_revive as revive  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_layout as layout  # noqa: E402
import vf2_skin_tones as skin  # noqa: E402

OWN = layout.SAVES
LATER = datetime(2026, 11, 2, 9, 0, 0)


class Callers(tc.Base):
    def own(self, kind: str, name: str, slot: int = 1) -> Path:
        return self.folder / OWN / f"Save {slot}" / "Data" / kind / name

    def older(self, kind: str, name: str) -> Path:
        return self.folder / layout.DATA / kind / name

    def move_in(self, kind: str, name: str, slot: int = 1) -> Path:
        """What "Move Files to Save Folders" will do for one file: into the save's own folder, nothing left behind."""
        target = self.own(kind, name, slot)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(self.older(kind, name), target)
        return target

    def rel(self, path: Path) -> Path:
        return Path(path).relative_to(self.folder)


# ------------------------------------------------------------------ the readers of one file


class OneFileReaders(Callers):
    READERS = (
        ("Children", "Virtual Families 21.ldw.dat", lambda f: gen.children_sidecar_path(f, 1)),
        ("Names", "Virtual Families 21.ldw.txt", lambda f: names.names_path(f, 1)),
        ("Outfits", "Virtual Families 21.ldw.dat", lambda f: pp.outfit_sidecar_path(f, 1)),
        ("Skin Tones", "Virtual Families 221.ldw.dat", lambda f: skin.sidecar_path(f, 21)),
        ("Revive", "Virtual Families 21.ldw.dat", lambda f: revive.sidecar_path(f, 1)),
        ("Item Slots", "Virtual Families 21.ldw.dat", lambda f: cs.sidecar_path(f, "Item Slots", 1)),
        ("Furniture Layers", "Virtual Families 221.ldw.dat", lambda f: cs.sidecar_path(f, "Furniture Layers", 21)),
        ("Time Skip", "Virtual Families 21.ldw.dat", lambda f: cs.sidecar_path(f, "Time Skip", 1)),
    )

    def test_each_reader_finds_a_file_only_in_the_saves_own_folder(self):
        for kind, name, read in self.READERS:
            with self.subTest(kind=kind):
                self.assertEqual(read(self.folder), self.older(kind, name))      # the default: the older layout
                self.put(str(self.rel(self.older(kind, name))), b"x")
                moved = self.move_in(kind, name)
                self.assertEqual(read(self.folder), moved)

    def test_the_names_file_and_the_children_file_are_read_where_they_were_moved(self):
        whole = "Smithington-Fortescue-Longname"
        book = names.Book(self.folder)
        stored, entry = book.store(1, whole, names.FAMILY_ROOM)
        names.write(names.names_path(self.folder, 1), [entry])
        self.move_in("Names", "Virtual Families 21.ldw.txt")
        self.assertEqual(names.full_name(stored, names.read_slot(self.folder, 1)), whole)
        self.assertEqual(names.Book(self.folder).slots[1], [entry])
        kids = self.older("Children", "Virtual Families 21.ldw.dat").read_bytes()
        self.move_in("Children", "Virtual Families 21.ldw.dat")
        self.assertEqual(gen._sidecar(self.folder, 1), gen.read_children_sidecar(kids))

    def test_the_revive_reader_finds_a_moved_children_file_in_a_backup_too(self):
        moved = self.move_in("Children", "Virtual Families 21.ldw.dat")
        self.assertEqual(revive._data_at(self.folder, "Children", "Virtual Families 21.ldw.dat"), moved)
        backup = sb.copy_save_folder(self.folder, tc.WHEN).backup_folder
        self.assertEqual(revive._data_at(backup, "Children", "Virtual Families 21.ldw.dat"),
                         backup / self.rel(moved))


# ------------------------------------------------------------------ the writers


class Writers(Callers):
    def test_a_writer_writes_where_route_says(self):
        book = names.Book(self.folder)
        book.add(3, book.store(3, "Aaaaaaaaaaaaaaaaaaaaaaaaa", names.FAMILY_ROOM)[1])
        book.write_slot(3)
        self.assertTrue(self.older("Names", "Virtual Families 23.ldw.txt").is_file())    # the default: the older one
        self.own("Names", "x", 4).parent.mkdir(parents=True)                          # the kind moved for Save 4
        book.add(4, book.store(4, "Bbbbbbbbbbbbbbbbbbbbbbbbb", names.FAMILY_ROOM)[1])
        book.write_slot(4)
        self.assertTrue(self.own("Names", "Virtual Families 24.ldw.txt", 4).is_file())
        self.assertFalse(self.older("Names", "Virtual Families 24.ldw.txt").exists())
        self.assertEqual(list(self.folder.rglob("*.tmp")), [])

    def test_a_writer_writes_the_newer_of_two_places(self):
        book = names.Book(self.folder)
        old = book.store(1, "Oooooooooooooooooooooooooo One", names.FAMILY_ROOM)[1]
        new = book.store(1, "Nnnnnnnnnnnnnnnnnnnnnnnnnnn Two", names.FAMILY_ROOM)[1]
        stale = self.older("Names", "Virtual Families 21.ldw.txt")
        names.write(stale, [old])
        newer = self.own("Names", "Virtual Families 21.ldw.txt")
        newer.parent.mkdir(parents=True)
        names.write(newer, [new])
        os.utime(stale, (1, 1))                                     # written first: the save's own folder wins
        book = names.Book(self.folder)
        self.assertEqual(book.slots[1], [new])
        three = book.store(1, "Tttttttttttttttttttttttttt Three", names.FAMILY_ROOM)[1]
        book.add(1, three)
        book.write_slot(1)
        self.assertEqual(names.read(newer), [new, three])
        self.assertEqual(names.read(stale), [old])


# ------------------------------------------------------------------ the readers of both places


class BothPlaces(Callers):
    def test_the_rekeys_see_both_places(self):
        moved = self.move_in("Children", "Virtual Families 221.ldw.dat")
        before = self.previous.read_bytes()
        after = before[:-1] + bytes([before[-1] ^ 1])
        found = [path for path, _kind, _old, _new in cs.sidecar_rekeys(self.folder, 1, [(before, after)])]
        self.assertIn(moved, found)

    def test_the_checks_read_a_moved_sidecar_and_its_set_aside_files(self):
        self.move_in("Children", "Virtual Families 21.ldw.dat")
        self.put(f"{OWN}/Save 1/Data/Children/Virtual Families 21.ldw.unreadable-1.dat", b"set aside")
        report = log_tools.Report()
        saves = {n: self.folder.joinpath(f"Virtual Families 2{n}.ldw").read_bytes() for n in (1, 21)}
        log_tools._check_sidecars(report, self.folder, 1, saves)
        lines = "\n".join(f"{file} | {verdict} | {text}" for file, verdict, text in report.lines)
        self.assertIn("Save 1\\Data\\Children\\Virtual Families 21.ldw.dat | OK", lines)
        self.assertIn("Virtual Families 21.ldw.unreadable-1.dat", lines)

    def test_the_checks_name_a_second_copy_in_the_other_place(self):
        stale = self.older("Outfits", "Virtual Families 21.ldw.dat")
        self.put(f"{OWN}/Save 1/Data/Outfits/Virtual Families 21.ldw.dat", stale.read_bytes())
        os.utime(stale, (1, 1))
        report = log_tools.Report()
        saves = {1: self.save.read_bytes()}
        log_tools._check_sidecars(report, self.folder, 1, saves)
        found = {file: (verdict, text) for file, verdict, text in report.lines if "Outfits" in file
                 and file.endswith("Virtual Families 21.ldw.dat")}
        self.assertEqual(found[f"{OWN}\\Save 1\\Data\\Outfits\\Virtual Families 21.ldw.dat"][0], "OK")
        self.assertIn("in the other place", found[f"{layout.DATA}\\Outfits\\Virtual Families 21.ldw.dat"][1])

    def test_slot_of_relative_and_file_slot_know_both_places(self):
        for relative, slot in ((Path(layout.DATA, "Children", "Virtual Families 221.ldw.dat"), 1),
                               (Path(layout.DATA, "Names", "Virtual Families 23.ldw.txt"), 3),
                               (Path(layout.DATA, "Item Slots", "Virtual Families 22.ldw.unreadable-2.dat"), 2),
                               (Path(OWN, "Save 3", "Data", "Children", "Virtual Families 23.ldw.dat"), 3)):
            with self.subTest(relative=relative):
                self.assertTrue(ms.slot_of_relative(relative, slot))
                self.assertFalse(ms.slot_of_relative(relative, 5))
                if "unreadable" not in relative.name:
                    self.assertEqual(sb.file_slot(relative), slot)
        self.assertFalse(ms.slot_of_relative(Path(layout.DATA, "Custom Events", "Written Events.dat"), 1))


# ------------------------------------------------------------------ Copy, Move, Delete, Back Up, Restore


class CopyMoveDelete(Callers):
    def test_a_copy_carries_a_moved_file_under_the_targets_numbers(self):
        self.move_in("Children", "Virtual Families 21.ldw.dat")
        self.move_in("Outfits", "Virtual Families 21.ldw.dat")
        self.copy()
        after = self.snapshot()
        kids = Path(OWN, "Save 4", "Data", "Children", "Virtual Families 24.ldw.dat")
        side = gen.read_children_sidecar(after[kids])
        self.assertEqual(side.save_hash, gen.fnv1a64(after[Path("Virtual Families 24.ldw")]))    # matched to the copy
        self.assertIn(Path(OWN, "Save 4", "Data", "Outfits", "Virtual Families 24.ldw.dat"), after)
        self.assertFalse([k for k in after if k.parts[:2] == (OWN, "Save 4") and "Families 21.ldw" in k.name])
        self.assertIn(Path(layout.DATA, "Children", "Virtual Families 224.ldw.dat"), after)   # left in the older one
        self.assertIn(Path(OWN, "Save 1", "Data", "Children", "Virtual Families 21.ldw.dat"), after)   # the source
        self.assertEqual(gen.children_sidecar_path(self.folder, 4), self.folder / kids)

    def test_a_copy_reads_only_the_routed_one_of_two_places(self):
        stale = self.older("Outfits", "Virtual Families 21.ldw.dat")
        newer = self.put(f"{OWN}/Save 1/Data/Outfits/Virtual Families 21.ldw.dat",
                         tc.outfits_sidecar(self.save.read_bytes(), (9,) + (-1,) * 8))
        os.utime(stale, (1, 1))                                     # written first: the save's own folder wins
        result = self.copy()
        after = self.snapshot()
        copied = after[Path(OWN, "Save 4", "Data", "Outfits", "Virtual Families 24.ldw.dat")]
        self.assertEqual(copied[144:148], newer.read_bytes()[144:148])
        self.assertNotIn(Path(layout.DATA, "Outfits", "Virtual Families 24.ldw.dat"), after)
        self.assertIn((stale, cs.OTHER_PLACE_WHY), result.skipped)

    def test_a_copy_writes_the_names_file_where_the_sources_is(self):
        entry = names.Book(self.folder).store(1, "Bartholomew Whole-Name-Longer", names.MEMBER_ROOM)[1]
        names.write(self.older("Names", "Virtual Families 21.ldw.txt"), [entry])
        self.move_in("Names", "Virtual Families 21.ldw.txt")
        self.copy()
        copied = self.own("Names", "Virtual Families 24.ldw.txt", 4)
        self.assertIn(entry, names.read(copied))
        self.assertFalse(self.older("Names", "Virtual Families 24.ldw.txt").exists())
        self.assertEqual(names.names_path(self.folder, 4), copied)

    def test_a_copy_leaves_a_moved_time_skip_out(self):
        self.put(f"{OWN}/Save 1/Data/Time Skip/Virtual Families 21.ldw.dat", b"damaged")
        result = self.copy()
        self.assertIn((self.own("Time Skip", "Virtual Families 21.ldw.dat"), cs.TIME_SKIP_DAMAGED), result.skipped)
        self.assertFalse([k for k in self.snapshot() if "Time Skip" in k.parts and "Save 4" in k.parts])

    def test_a_copy_over_a_family_sets_both_places_of_the_target_aside(self):
        self.write(4, self.other.read_bytes())
        older_kids = self.put(f"{layout.DATA}/Children/Virtual Families 24.ldw.dat", b"old place")
        own_kids = self.put(f"{OWN}/Save 4/Data/Outfits/Virtual Families 24.ldw.dat", b"own place")
        found = cs.leftovers(self.folder, 4, replace=True)
        self.assertIn(older_kids, found)
        self.assertNotIn(own_kids, found)                           # it goes with Save 4, listed whole
        self.assertIn(cs.slot_root(self.folder, 4), found)
        result = self.copy(replace=True)
        kept = result.aside_folder
        self.assertEqual((kept / self.rel(older_kids)).read_bytes(), b"old place")
        self.assertEqual((kept / self.rel(own_kids)).read_bytes(), b"own place")

    def test_a_move_renumbers_a_moved_file_into_the_targets_own_folder(self):
        self.move_in("Children", "Virtual Families 221.ldw.dat")
        plan = ms.plan_move(self.folder, 1, 4)
        ms.move_slot(self.folder, 1, 4, processes=tc.NoGame(), now=tc.WHEN, expected=plan.signature(),
                     recycle=lambda paths: [])
        after = self.snapshot()
        self.assertIn(Path(OWN, "Save 4", "Data", "Children", "Virtual Families 224.ldw.dat"), after)
        self.assertIn(Path(layout.DATA, "Children", "Virtual Families 24.ldw.dat"), after)
        self.assertFalse([k for k in after if "Families 221.ldw" in k.name or "Families 21.ldw" in k.name])

    def test_a_delete_takes_both_places(self):
        stale = self.put(f"{OWN}/Save 1/Data/Children/Virtual Families 21.ldw.dat", b"stale")
        files = ds.plan_delete(self.folder, 1).files
        self.assertIn(stale, files)
        self.assertIn(self.older("Children", "Virtual Families 21.ldw.dat"), files)

    def test_a_backup_and_a_slot_restore_carry_both_places(self):
        moved = self.move_in("Children", "Virtual Families 21.ldw.dat")
        backup = sb.copy_save_folder(self.folder, tc.WHEN).backup_folder
        relative = self.rel(moved)
        data = (backup / relative).read_bytes()
        self.assertEqual(data, moved.read_bytes())
        self.assertEqual(sb.file_slot(relative), 1)
        # after the backup, an older patch wrote the file in the older layout again; the restore puts the slot back as
        # it was: the moved file, and no copy in the older layout the router would pick instead
        moved.unlink()
        self.put(str(self.rel(self.older("Children", "Virtual Families 21.ldw.dat"))), b"written later")
        plan = sb.plan_restore(self.folder, backup, slot=1)
        self.assertIn(relative, plan.add)
        self.assertIn(Path(layout.DATA, "Children", "Virtual Families 21.ldw.dat"), plan.remove)
        sb.restore_backup(self.folder, backup, slot=1, processes=tc.NoGame(), now=LATER)
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), moved)
        self.assertEqual(moved.read_bytes(), data)


# ------------------------------------------------------------------ the second review (FP laptop 2): A, B, F, G, H


class Reviewed(Callers):
    def junction(self, link: Path, target: Path) -> Path:
        """A directory junction (mklink /J) inside the test's folder; skips when one cannot be made. It is removed by
        itself (never recursively) before the temporary folder is."""
        import subprocess
        link.parent.mkdir(parents=True, exist_ok=True)
        target.mkdir(parents=True, exist_ok=True)
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if made.returncode != 0 or not lp.is_link(link):
            self.skipTest(f"mklink /J is not available here: {made.stdout}{made.stderr}".strip())
        self.addCleanup(lambda: lp.is_link(link) and os.rmdir(link))
        return link

    def test_a_link_at_the_saves_own_kind_folder_is_never_used(self):
        """A: Save 1\\Data\\Children a junction to the shared Children folder: one file, never listed twice, read
        and re-keyed at the older place only."""
        older = self.older("Children", "Virtual Families 21.ldw.dat")
        self.junction(self.own("Children", "x").parent, older.parent)
        self.assertEqual(layout.places(self.folder, "Children", older.name), [older])
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), older)
        before = self.save.read_bytes()
        after = before[:-1] + bytes([before[-1] ^ 1])
        found = [path for path, kind, _old, _new in cs.sidecar_rekeys(self.folder, 1, [(before, after)])
                 if kind == "Children"]
        self.assertEqual(found, [older])

    def test_a_writer_never_writes_through_a_link_at_the_saves_own_folder(self):
        """A: Save 3\\Data a junction to a folder outside: the Names file is written at the older place."""
        outside = Path(self._tmp.name) / "Outside"
        self.junction(self.folder / OWN / "Save 3" / "Data", outside)
        (outside / "Names").mkdir()                           # "the kind was moved" behind the link
        book = names.Book(self.folder)
        book.add(3, book.store(3, "Aaaaaaaaaaaaaaaaaaaaaaaaa", names.FAMILY_ROOM)[1])
        book.write_slot(3)
        self.assertTrue(self.older("Names", "Virtual Families 23.ldw.txt").is_file())
        self.assertEqual(list((outside / "Names").iterdir()), [])

    def test_a_rewrite_never_flips_the_routers_choice(self):
        """B, I: both places hold the Children file and the older one is newer (routed): only it is re-keyed, so
        after the rewrite the router still reads it."""
        older = self.older("Children", "Virtual Families 21.ldw.dat")
        stale = self.put(str(self.rel(self.own("Children", older.name))), older.read_bytes())
        os.utime(stale, (1, 1))
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), older)
        before = self.save.read_bytes()
        after = before[:-1] + bytes([before[-1] ^ 1])
        found = [path for path, kind, _old, _new in cs.sidecar_rekeys(self.folder, 1, [(before, after)])
                 if kind == "Children"]
        self.assertEqual(found, [older])

    def test_the_tree_last_names_rewrite_only_the_routed_data_files(self):
        """B: Repair's last names for the whole tree plan no change to a stale copy in the other place."""
        import vf2_tree_last_names as tree_names
        for kind in ("Children", "Outfits"):
            older = self.older(kind, "Virtual Families 21.ldw.dat")
            stale = self.put(str(self.rel(self.own(kind, older.name))), older.read_bytes())
            os.utime(stale, (1, 1))
        found = tree_names.suggest(self.folder, 1)
        if not found.renamed:
            self.skipTest("the fixture's tree has no one to give a last name")
        work = tree_names.plan_everyone(self.folder, 1, found.renamed)
        own = self.folder / OWN / "Save 1" / "Data"
        self.assertEqual([c.path for c in work.changes if c.path.is_relative_to(own / "Children")
                          or c.path.is_relative_to(own / "Outfits")], [])

    def test_the_checks_do_not_call_the_only_copy_a_second_one(self):
        """F (the checks): only the save's own place has the file, but the router cannot use it (here: too long):
        it is not "a second copy" beside one the game reads."""
        from unittest import mock
        self.move_in("Outfits", "Virtual Families 21.ldw.dat")
        with mock.patch.object(layout, "_fits", lambda path: OWN + "\\" not in str(path)):
            report = log_tools.Report()
            log_tools._check_sidecars(report, self.folder, 1, {1: self.save.read_bytes()})
        found = [text for file, _verdict, text in report.lines if file.endswith("Outfits\\Virtual Families 21.ldw.dat")]
        self.assertTrue(found, report.lines)
        self.assertFalse([t for t in found if "a second" in t], found)
        self.assertTrue([t for t in found if "never reads it" in t], found)

    def test_a_backups_file_is_found_whatever_its_length_there(self):
        """F: in a backup a moved file is read where it is, even when the backup's own path for it would not fit
        MAX_PATH (that limit is the live save folder's); the live folder keeps the rule."""
        from unittest import mock
        moved = self.move_in("Revive", "Virtual Families 21.ldw.dat") if self.older(
            "Revive", "Virtual Families 21.ldw.dat").exists() else self.put(
            f"{OWN}/Save 1/Data/Revive/Virtual Families 21.ldw.dat", b"revive")
        backup = sb.copy_save_folder(self.folder, tc.WHEN).backup_folder
        with mock.patch.object(layout, "_fits", lambda path: "Backups" not in str(path)):
            self.assertEqual(revive._data_at(backup, "Revive", moved.name), backup / self.rel(moved))
            self.assertEqual(revive._data_at(self.folder, "Revive", moved.name), moved)
        with mock.patch.object(layout, "_fits", lambda path: OWN + "\\" not in str(path)):
            self.assertEqual(revive._data_at(self.folder, "Revive", moved.name),
                             self.older("Revive", moved.name))          # live: a place that does not fit is unused

    def test_a_restore_puts_back_the_times_of_both_places(self):
        """G: both places hold the file, the older one routed (written last). After the backup the other copy is
        written again with the same bytes (newer now, so routed); restoring the slot gives it back its time, so the
        router reads what it read when the backup was made."""
        older = self.older("Children", "Virtual Families 21.ldw.dat")
        own = self.put(str(self.rel(self.own("Children", older.name))), b"the other copy")
        os.utime(own, (1_000_000_000, 1_000_000_000))
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), older)
        backup = sb.copy_save_folder(self.folder, tc.WHEN).backup_folder
        own.write_bytes(b"the other copy")                      # the same bytes, written now
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), own)
        self.save.write_bytes(b"changed")                       # something for the restore to put back
        plan = sb.plan_restore(self.folder, backup, slot=1)
        self.assertIn(self.rel(own), plan.replace)                # the same bytes, the backup's time
        sb.restore_backup(self.folder, backup, slot=1, processes=tc.NoGame(), now=LATER)
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), older)

    def restored_as_backed_up(self) -> Path:
        """A backup, restored once: the save folder then holds exactly its bytes (the backup pauses the family in its
        own copy), so a plan against it counts only what changes afterwards. The Family History logs go first (a
        restore adds its note to a slot's log)."""
        for log in list((self.folder / OWN).rglob("Family History *.txt")):
            log.unlink()
        backup = sb.copy_save_folder(self.folder, tc.WHEN).backup_folder
        sb.restore_backup(self.folder, backup, processes=tc.NoGame(), now=LATER)
        self.assertEqual(sb.plan_restore(self.folder, backup).changes, 0)
        return backup

    def restore_with_no_other_change(self, slot: int | None) -> None:
        """Codex (#772): both places hold the Names file, the older one routed (written last). After the backup the
        other copy is written again with the same bytes and nothing else changes: the restore is not "nothing to
        restore" (the plan's count is what Restore Saves asks about), it replaces that copy with the backup's (the
        same bytes, the backup's time), and the router reads what it read when the backup was made."""
        name = "Virtual Families 21.ldw.txt"
        entry = names.Book(self.folder).store(1, "Smithington-Fortescue-Longname", names.FAMILY_ROOM)[1]
        names.write(names.names_path(self.folder, 1), [entry])
        other = self.put(str(self.rel(self.own("Names", name))), self.older("Names", name).read_bytes())
        os.utime(other, (1_000_000_000, 1_000_000_000))
        self.assertEqual(names.names_path(self.folder, 1), self.older("Names", name))
        backup = self.restored_as_backed_up()
        other.write_bytes(other.read_bytes())                   # the same bytes, written now
        self.assertEqual(names.names_path(self.folder, 1), other)
        plan = sb.plan_restore(self.folder, backup, slot=slot)
        self.assertEqual((plan.changes, plan.replace), (1, [self.rel(other)]))
        result = sb.restore_backup(self.folder, backup, slot=slot, processes=tc.NoGame(), now=LATER)
        self.assertIsNotNone(result.before_restore)
        self.assertEqual(names.names_path(self.folder, 1), self.older("Names", name))

    def test_a_slot_restore_with_no_other_change_still_puts_back_the_routers_choice(self):
        self.restore_with_no_other_change(1)

    def test_a_whole_folder_restore_with_no_other_change_still_puts_back_the_routers_choice(self):
        self.restore_with_no_other_change(None)

    def test_a_copy_written_again_that_keeps_the_routers_choice_is_nothing_to_restore(self):
        """The routed copy written again with the same bytes (still the one written last): the router reads what it
        read when the backup was made, so there is nothing to restore."""
        name = "Virtual Families 21.ldw.dat"
        other = self.put(str(self.rel(self.own("Children", name))), b"the other copy")
        os.utime(other, (1_000_000_000, 1_000_000_000))
        routed = self.older("Children", name)
        backup = self.restored_as_backed_up()
        routed.write_bytes(routed.read_bytes())
        self.assertEqual(gen.children_sidecar_path(self.folder, 1), routed)
        self.assertEqual(sb.plan_restore(self.folder, backup, slot=1).changes, 0)

    def test_a_backups_names_file_is_read_where_the_backup_keeps_it(self):
        """H: a Book of a backup reads a Names file the backup keeps under a short name in its Long Paths folder."""
        book = names.Book(self.folder)
        stored, entry = book.store(1, "Smithington-Fortescue-Longname", names.FAMILY_ROOM)
        kept = Path(self._tmp.name) / "Kept" / "1 Names.txt"
        kept.parent.mkdir()
        names.write(kept, [entry])
        relative = layout.older_place("", names.FOLDER, names.file_name(1))
        self.assertEqual(names.Book(self.folder, {relative: kept}).full(1, stored), "Smithington-Fortescue-Longname")
        self.assertEqual(names.Book(self.folder).full(1, stored), stored)


class LinkLines(Callers):
    """The main PC's rule (2026-12-15): a writer that asks the router, with a link on the way to the save's own place
    (Save 3\\Data\\<Kind>, Save 3\\Data or Save 3), writes the older place, never through the link, and logs one line
    saying so (vf2_save_layout.log_written, at each routed write: the Names file, rename_family's and Repair's file
    changes, Skin Tones, Revive); none without a link. The Run Log shows the line."""
    junction = Reviewed.junction
    WRITERS = (
        ("Names", "Virtual Families 23.ldw.txt", lambda f: LinkLines.write_names(f)),
        ("Children", "Virtual Families 23.ldw.dat",
         lambda f: __import__("vf2_rename_family")._write_atomically(gen.children_sidecar_path(f, 3), b"data")),
        ("Item Slots", "Virtual Families 23.ldw.dat",
         lambda f: log_tools._write(cs.sidecar_path(f, "Item Slots", 3), b"data")),
        ("Skin Tones", "Virtual Families 23.ldw.dat",
         lambda f: skin._write_atomically(skin.sidecar_path(f, 3), b"data")),
        ("Revive", "Virtual Families 23.ldw.dat", lambda f: revive._swap_in(revive.sidecar_path(f, 3), b"data")),
    )

    @staticmethod
    def write_names(folder: Path) -> None:
        book = names.Book(folder)
        book.add(3, book.store(3, "Aaaaaaaaaaaaaaaaaaaaaaaaa", names.FAMILY_ROOM)[1])
        book.write_slot(3)

    def link(self, kind: str, levels: int) -> tuple[Path, Path]:
        """A junction at Save 3 (levels 0), Save 3\\Data (1) or Save 3\\Data\\<kind> (2), to a folder outside, where
        the kind's folder is made ("the kind was moved" behind the link)."""
        outside = Path(self._tmp.name) / f"Outside {kind} {levels}"
        link = self.folder / OWN / "Save 3"
        for part in ("Data", kind)[:levels]:
            link = link / part
        self.junction(link, outside)
        (outside / Path(*("Data", kind)[levels:])).mkdir(parents=True, exist_ok=True)
        return link, outside

    def line(self, link: Path, written: Path) -> str:
        return ("A link (a junction or a symbolic link) was found at " + str(self.rel(link)) + ", so " + written.name
                + " was written in the older place, " + str(self.rel(written.parent)) + ", instead.")

    def files(self, folder: Path) -> list[Path]:
        return [p for p in folder.rglob("*") if p.is_file()]

    def test_a_link_at_the_saves_own_folder_data_or_kind_folder_is_logged_by_the_writer(self):
        for levels in (2, 1, 0):
            with self.subTest(levels=levels):
                link, outside = self.link("Names", levels)
                older = self.older("Names", "Virtual Families 23.ldw.txt")
                with self.assertLogs(layout.LOG, "WARNING") as logs:
                    self.write_names(self.folder)
                self.assertTrue(older.is_file())
                self.assertEqual(self.files(outside), [])                   # never through the link
                self.assertEqual([r.getMessage() for r in logs.records], [self.line(link, older)])
                older.unlink()
                os.rmdir(link)                                              # the link by itself, then its folders
                shutil.rmtree(self.folder / OWN)

    def test_every_routed_writer_logs_the_older_place_it_wrote(self):
        for kind, name, write in self.WRITERS:
            with self.subTest(kind=kind):
                link, outside = self.link(kind, 2)
                older = self.older(kind, name)
                older.parent.mkdir(parents=True, exist_ok=True)             # Skin Tones only writes over a file
                with self.assertLogs(layout.LOG, "WARNING") as logs:
                    write(self.folder)
                self.assertTrue(older.is_file())
                self.assertEqual(self.files(outside), [])
                self.assertEqual([r.getMessage() for r in logs.records], [self.line(link, older)])

    def test_no_line_without_a_link(self):
        for kind, name, write in self.WRITERS:
            with self.subTest(kind=kind, place="older"):
                self.older(kind, name).parent.mkdir(parents=True, exist_ok=True)
                with self.assertNoLogs(layout.LOG, "WARNING"):
                    write(self.folder)
                self.assertTrue(self.older(kind, name).is_file())
            with self.subTest(kind=kind, place="own"):
                self.older(kind, name).unlink()
                self.own(kind, "x", 3).parent.mkdir(parents=True, exist_ok=True)      # the kind moved for Save 3
                with self.assertNoLogs(layout.LOG, "WARNING"):
                    write(self.folder)
                self.assertTrue(self.own(kind, name, 3).is_file())

    def test_the_run_log_shows_the_line(self):
        import offline_vf2_patcher_gui as gui

        class Text:
            def __init__(self):
                self.text = ""

            def insert(self, _where, text):
                self.text += text

            def configure(self, **_options):
                pass

            def see(self, _where):
                pass

        window = type("Window", (), {"_append_log": gui.VF2PatcherGUI._append_log})()
        window.log_text = Text()
        gui.show_router_lines(window)
        self.addCleanup(layout.LOG.removeHandler, gui.ROUTER_LINES)
        link, _outside = self.link("Names", 2)
        self.write_names(self.folder)
        self.assertEqual(window.log_text.text, self.line(link, self.older("Names", "Virtual Families 23.ldw.txt"))
                         + "\n")


class Shipped(unittest.TestCase):
    def test_the_router_ships_with_the_patcher(self):
        sys.path.insert(0, str(ROOT / "work"))
        import export_offline_patch_bundle as X
        import verify_offline_bundle_zip as V
        self.assertIn("vf2_save_layout.py", X.GUI_TOOL_FILES)
        self.assertIn("vf2_save_layout.py", V.REQUIRED_RUNNERS)


if __name__ == "__main__":
    unittest.main()
