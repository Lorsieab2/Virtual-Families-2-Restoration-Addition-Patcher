"""A backup's Long Paths folder (src/vf2_save_backup.py LONG_PATHS, backup_contents, long_places).

Ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py copy_save_folder, backup_contents and long_places;
its tests/test_long_paths.py DeepSlotSaves): a file whose place in a backup would run past 259 characters is kept
under "<n> <its name, at most 30 letters>" in the backup's "Patcher Long" folder, its own place named in
that folder's "Index.txt". Every reader of a backup finds it there: the list, Restore Saves (and a failed
restore's roll-back), the backup's game speed and details, Delete Player Slot, Revive's backfill and Repair's renames.

Every test runs on Copy Player Slot's fake save folder (tests/test_copy_slot.py Base), moved deep, as on a machine
without long paths turned on (test_save_long_paths.no_long_paths). No real save, game, process or Recycle Bin is
touched.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import test_copy_slot as tc  # noqa: E402
import vf2_backup_details as details  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_delete_slot as ds  # noqa: E402
import vf2_game_speed as gs  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_move_slot as ms  # noqa: E402
import vf2_rename_family as rf  # noqa: E402
import vf2_retro_renames as rr  # noqa: E402
import vf2_revive as revive  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_save_long_paths import L, no_long_paths, short, tree  # noqa: E402,F401 -- the shared fixture

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ form is Windows'")
WHEN = tc.WHEN
LATER = datetime(2026, 10, 31, 13, 0, 0)
SAVE = {n: r.save_file_name(n) for n in range(42)}
LOG1 = Path(tc.PATCHER, "Save 1", "Logs", "Family History", "Family History 1.txt")
LOG2 = Path(tc.PATCHER, "Save 2", "Logs", "Family History", "Family History 1.txt")
KIDS1 = Path(tc.DATA, "Children", SAVE[1] + ".dat")
KIDS2 = Path(tc.DATA, "Children", SAVE[2] + ".dat")            # Save 2 is at Normal: its backup copy is paused


def at_depth(folder: Path, tmp_path: Path, length: int) -> Path:
    """The save folder moved so that its own path is ``length`` characters long."""
    base = tmp_path / "m"
    pad = length - len(str(base)) - len("\\\\LDW\\") - len(folder.name)
    if not 1 <= pad <= 200:
        pytest.skip(f"the temporary folder is {len(str(base))} characters deep")
    target = base / ("p" * pad) / "LDW" / folder.name
    os.makedirs(L(target.parent))
    os.rename(L(folder), L(target))
    assert len(str(target)) == length
    return target


@pytest.fixture
def medium(short, tmp_path):
    """160 characters deep: the saves fit at their own places in a backup, the logs, sidecars and tree files do not
    -- and each of those fits in the Long Paths folder."""
    return at_depth(short, tmp_path, 160)


@pytest.fixture
def recyclable(short, tmp_path):
    """157 characters deep: as medium, but every file of the save folder's own is short enough for the Recycle Bin."""
    return at_depth(short, tmp_path, 157)


@pytest.fixture
def deep_saves(short, tmp_path):
    """210 characters deep: the saves themselves are too long at their places in a backup (the Virtual Villagers
    patcher's DeepSlotSaves); the save folder is still not."""
    return at_depth(short, tmp_path, 210)


def own(folder: Path) -> dict[str, bytes]:
    return {k: v for k, v in tree(folder).items() if not k.startswith("Backups/")}


def held(backup: Path) -> dict[str, bytes]:
    """A backup's files at their own places (backup_contents), as tree() names them."""
    return {relative.as_posix(): L(path).read_bytes() for relative, path in sb.backup_contents(backup).items()}


# ------------------------------------------------------------------ the backup


@windows_only
def test_a_long_file_is_kept_under_a_short_name_with_the_index(medium, monkeypatch):
    no_long_paths(monkeypatch)
    before = own(medium)
    result = sb.back_up_save_folder(medium, processes=tc.NoGame(), now=WHEN)
    backup = result.backup_folder
    # Measured where the backup is made, under its "... tmp" name (longer than the name it ends with, so
    # every file fits at its final place too).
    staging = backup.with_name(backup.name + sb.IN_PROGRESS)
    long_ones = {Path(k) for k in before if lp.too_long(staging / k)}
    assert {LOG1, LOG2, KIDS1} <= long_ones and Path(SAVE[1]) not in long_ones
    # Every file at its own place for the list and the restore; the unpaused ones byte for byte.
    assert result.file_count == len(before) and set(held(backup)) == set(before)
    changed = {p.as_posix() for p in result.unpaused_bytes}
    assert all(held(backup)[k] == v for k, v in before.items() if k not in changed)
    # The long ones in the Long Paths folder under "<n> <name>", the index naming each one's place; nothing in the
    # backup runs past 259 characters.
    places = sb.long_places(backup)
    assert set(places) == long_ones
    for relative, stored in places.items():
        assert stored.parent == backup / sb.LONG_PATHS
        assert stored.name == sb._long_path_name(int(stored.name.split(" ", 1)[0]), relative.name)
        assert not L(backup / relative).exists()
    index = L(backup / sb.LONG_PATHS / sb.LONG_PATHS_INDEX).read_bytes().decode("utf-8")
    assert index.endswith("\r\n") and sorted(index.splitlines()) == sorted(
        f"{stored.name}\t{relative}" for relative, stored in places.items())
    assert not any(lp.too_long(p) for p in lp.rglob(backup, "*"))
    # The paused save's sidecars were re-keyed where they are.
    assert result.paused_slots == [SAVE[2]] and KIDS2 in result.rematched_sidecars
    assert cs.sidecar_describes("Children", L(places[KIDS2]).read_bytes(), L(backup / SAVE[2]).read_bytes())
    # The list counts every file once, at its own place.
    [info] = sb.list_backups(medium)
    assert (info.file_count, info.slots) == (len(before), [1, 2])
    assert info.size == sum(len(v) for v in held(backup).values())


def test_the_short_name_drops_the_games_name_and_keeps_30_letters():
    assert sb._long_path_name(3, "Virtual Families 2 Family Tree - Save 1.tree") == "3 Family Tree - Save 1.tree"
    assert sb._long_path_name(1, "Virtual Families 21.ldw") == "1 Virtual Families 21.ldw"
    assert sb._long_path_name(12, "Virtual Families - x " + "y" * 60) == "12 x " + "y" * 28
    assert sb._long_path_name(2, "a" * 39 + " .txt") == "2 " + "a" * 30


@windows_only
def test_restore_puts_each_long_file_back_at_its_own_place(medium, monkeypatch):
    no_long_paths(monkeypatch)
    before = own(medium)
    backup = sb.back_up_save_folder(medium, processes=tc.NoGame(), now=WHEN).backup_folder
    L(medium / LOG1).write_bytes(b"changed since")
    L(medium / LOG2).unlink()
    # One slot: only Save 1's long log comes back.
    plan = sb.plan_restore(medium, backup, slot=1)
    assert LOG1 in plan.replace and LOG2 not in plan.add and plan.sources[LOG1].parent.name == sb.LONG_PATHS
    sb.restore_backup(medium, backup, slot=1, processes=tc.NoGame(), now=LATER)
    assert L(medium / LOG1).read_bytes().startswith(before[LOG1.as_posix()])     # and its "Backup restored" note
    assert not L(medium / LOG2).exists()
    # The whole folder: Save 2's long log is put back at its own place too.
    result = sb.restore_backup(medium, backup, processes=tc.NoGame(), now=datetime(2026, 10, 31, 14, 0, 0))
    assert LOG2 in result.plan.add
    assert L(medium / LOG2).read_bytes().startswith(before[LOG2.as_posix()])
    assert not L(medium / sb.LONG_PATHS).exists()                   # never restored as a folder of its own
    # The safety backup made before it keeps the long files the same way.
    safety = result.before_restore.backup_folder
    assert LOG1 in sb.long_places(safety) and LOG2.as_posix() not in held(safety)


@windows_only
def test_a_failed_restore_puts_long_files_back_from_the_safety_backup(medium, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(medium, processes=tc.NoGame(), now=WHEN).backup_folder
    L(medium / LOG1).write_bytes(b"changed since")
    L(medium / LOG2).write_bytes(b"changed too")
    real = sb._place
    calls = []

    def failing(source, target):
        calls.append(target)
        if len(calls) == 2:
            raise OSError("the disk is full")
        real(source, target)

    monkeypatch.setattr(sb, "_place", failing)
    with pytest.raises(sb.BackupError) as raised:
        sb.restore_backup(medium, backup, processes=tc.NoGame(), now=LATER)
    assert "Every file was put back as it was" in str(raised.value)
    assert L(medium / LOG1).read_bytes() == b"changed since" and L(medium / LOG2).read_bytes() == b"changed too"


# ------------------------------------------------------------------ the saves in the Long Paths folder


@windows_only
def test_a_long_save_is_paused_and_read_where_it_is(deep_saves, monkeypatch):
    no_long_paths(monkeypatch)
    folder = deep_saves
    live = L(folder / SAVE[2]).read_bytes()
    live_names = [s.name for s in rf.read_slots(folder)]
    result = sb.back_up_save_folder(folder, processes=tc.NoGame(), now=WHEN)
    backup = result.backup_folder
    places = sb.long_places(backup)
    stored = places[Path(SAVE[2])]
    assert stored.parent.name == sb.LONG_PATHS and lp.too_long(backup / SAVE[2])
    # Paused where it is, its record that of the paused copy, its sidecars re-keyed where they are.
    copy = L(stored).read_bytes()
    assert sb.pause_save_bytes(copy) is None and result.paused_slots == [SAVE[2]]
    assert result.unpaused_bytes[Path(SAVE[2])] == live
    record = next(c for c in result.files if c.relative == Path(SAVE[2]))
    assert (record.size, record.sha256) == sb._hash_file(stored)
    assert KIDS2 in result.rematched_sidecars
    assert cs.sidecar_describes("Children", L(places[KIDS2]).read_bytes(), copy)
    assert L(folder / SAVE[2]).read_bytes() == live                # the live save untouched
    # The list, Restore Saves' families and the details read the saves there.
    [info] = sb.list_backups(folder)
    assert info.slots == [1, 2]
    assert [s.name for s in rf.read_slots(backup, places)] == live_names
    read = details.read_backup(info, now=WHEN.timestamp())
    assert [s.slot for s in read.slots] == [1, 2] and all(s.family for s in read.slots)
    assert read.slots[0].speed == gs.PAUSED and read.slots[0].logs == {"Family History": 2} and read.engine_log
    assert set(details.families(info)) == {1, 2} and "(no name)" not in details.families(info).values()
    # The backup's game speed is set where the save is; Repair then finds it unpaused, and pauses it again.
    assert gs.backup_slot_saves(backup) == [(1, places[Path(SAVE[1])]), (2, stored)]
    assert [s.name for s in gs.read_backup_slots(backup)] == live_names[:2]
    outcome = gs.set_backup_speed(folder, backup, gs.NORMAL_NAME, 2, int(WHEN.timestamp()))
    assert [name for name, _old, _new in outcome.changed] == [SAVE[2]], outcome.skipped
    assert cs.sidecar_describes("Children", L(places[KIDS2]).read_bytes(), L(stored).read_bytes())
    assert gs.unpaused_backup_saves(folder) == [stored]
    paused = gs.pause_saves([stored], tc.NoGame())
    assert paused.paused == [stored], paused.skipped
    assert cs.sidecar_describes("Children", L(places[KIDS2]).read_bytes(), L(stored).read_bytes())


@windows_only
def test_repairs_renames_and_revive_read_a_backups_long_save(deep_saves, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(deep_saves, processes=tc.NoGame(), now=WHEN).backup_folder
    stored = sb.long_places(backup)[Path(SAVE[1])]
    read: list[Path] = []
    real = rr._read
    monkeypatch.setattr(rr, "_read", lambda path, label, order: read.append(path) or real(path, label, order))
    rr.copies(deep_saves, 1)
    assert stored in read and backup / SAVE[1] not in read
    # Revive's backfill plans each backup's snapshot file from the save where it is, and writes it there.
    planned = revive.plan(backup, deep_saves, 1, 1, True)
    assert planned is not None and planned.save.path == stored
    assert planned.path == revive._at(backup, revive.sidecar_path(Path(), 1))


# ------------------------------------------------------------------ Delete, Copy and Move Player Slot


@windows_only
def test_delete_player_slot_finds_a_backups_long_files(recyclable, monkeypatch):
    medium = recyclable
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(medium, processes=tc.NoGame(), now=WHEN).backup_folder
    places = sb.long_places(backup)
    plan = ds.plan_delete(medium, 1)
    group = next(g for g in plan.groups if g.root == backup)
    ones = {stored for relative, stored in places.items() if ms.slot_of_relative(relative, 1)}
    twos = {stored for relative, stored in places.items() if ms.slot_of_relative(relative, 2)}
    assert places[LOG1] in ones and places[LOG2] in twos
    assert ones <= set(group.files + group.pictures) and not twos & set(group.files + group.pictures)
    picture = Path(tc.PATCHER, "Save 1", "Family Tree", "Virtual Families 2 Family Tree - Save 1.png")
    assert places[picture] in group.pictures                       # a picture by its own name: kept
    assert backup / SAVE[1] in group.files
    handed: list[Path] = []
    place = medium.parents[2] / "bin"

    def recycle(paths):
        for path in paths:
            handed.append(Path(path))
            os.makedirs(L(place), exist_ok=True)
            os.rename(L(path), L(place / f"{len(handed)}-{Path(path).name}"))

    result = ds.delete_slot(medium, 1, processes=tc.NoGame(), now=LATER, expected=plan.signature(), recycle=recycle)
    assert not result.not_recycled and set(group.files) <= set(handed)
    # Save 2's backup copies are still there, at their own places for a restore.
    left = sb.long_places(backup)
    assert set(left.values()) == {s for r, s in places.items() if s not in ones or r == picture}
    assert sb.plan_restore(medium, backup, slot=2).sources[LOG2] == places[LOG2]


def test_a_long_file_is_the_slots_by_its_own_place():
    data = Path(tc.DATA)
    for relative, slot in ((Path(SAVE[21]), 1), (LOG2, 2), (data / "Outfits" / (SAVE[23] + ".dat"), 3),
                           (data / "Children" / (SAVE[4] + ".unreadable-2.dat"), 4),
                           (data / "Names" / (SAVE[5] + ".txt"), 5),
                           (Path(tc.PATCHER, "Save 1", "Data", "Family Tree", "x.tree"), 1)):
        assert [s for s in cs.SLOTS if ms.slot_of_relative(relative, s)] == [slot], relative
    for relative in (Path(SAVE[0]), Path("ldwLog.txt"), Path("wc.dat"), data / "Children" / "notes.txt",
                     Path(tc.PATCHER, "Save 1"), Path("Other", SAVE[1]), data / "Names" / (SAVE[21] + ".txt")):
        assert not any(ms.slot_of_relative(relative, s) for s in cs.SLOTS), relative


@windows_only
def test_slot_of_relative_agrees_with_slot_files(medium):
    """Every file Move and Delete find for a slot is the slot's by its own place too."""
    for slot in (1, 2):
        found = [p.relative_to(medium) for p in ms.slot_files(medium, slot)]
        assert found and all(ms.slot_of_relative(p, slot) for p in found)
        assert not any(ms.slot_of_relative(p, 3 - slot) for p in found)


@windows_only
def test_copy_and_move_back_up_long_files_under_short_names(medium, monkeypatch):
    no_long_paths(monkeypatch)
    cs.copy_slot(medium, 1, 4, "The Copies", processes=tc.NoGame(), now=WHEN)
    [info] = [i for i in sb.list_backups(medium) if i.before_copy]
    assert LOG1 in sb.long_places(info.path) and info.file_count == len(sb.backup_contents(info.path))
    ms.move_slot(medium, 2, 5, processes=tc.NoGame(), now=LATER)
    [moved] = [i for i in sb.list_backups(medium) if i.before_move]
    places = sb.long_places(moved.path)
    assert LOG2 in places and L(places[LOG2]).read_bytes().startswith(b"Family: test (Save 2)\r\n")
    after = own(medium)
    assert SAVE[2] not in after and SAVE[5] in after


# ------------------------------------------------------------------ the index is only trusted for what it can be


@windows_only
def test_a_forged_index_line_is_ignored(medium, monkeypatch):
    no_long_paths(monkeypatch)
    backup = sb.back_up_save_folder(medium, processes=tc.NoGame(), now=WHEN).backup_folder
    good = sb.long_places(backup)
    index = backup / sb.LONG_PATHS / sb.LONG_PATHS_INDEX
    L(backup / sb.LONG_PATHS / "99 kept.txt").write_bytes(b"forged")
    forged = [f"sub/99 kept.txt\t{SAVE[3]}",                   # a stored name with a slash
              f"sub\\99 kept.txt\t{SAVE[3]}",
              f"..\\{SAVE[1]}\t{SAVE[3]}",
              f"98 missing.txt\t{SAVE[3]}",                    # a file that is not there
              "99 kept.txt\t..\\..\\outside.txt",              # a place outside the save folder
              "99 kept.txt\tC:\\outside.txt",
              "99 kept.txt\t\\outside.txt",
              "99 kept.txt\tBackups\\x.txt",
              "99 kept.txt\t",
              "99 kept.txt",                                   # no tab
              f"\t{SAVE[3]}"]
    L(index).write_bytes(L(index).read_bytes() + "".join(f"{line}\r\n" for line in forged).encode("utf-8"))
    assert sb.long_places(backup) == good
    assert {p.as_posix() for p in sb.backup_contents(backup)} == set(own(medium))
    sb.restore_backup(medium, backup, processes=tc.NoGame(), now=LATER)
    assert not L(medium.parent / "outside.txt").exists() and not L(medium / SAVE[3]).exists()


# ------------------------------------------------------------------ older backups


def test_an_older_backup_without_long_paths_lists_and_restores_as_before(short):
    """A backup made before the Long Paths folder (or of a short save folder) holds every file at its own place."""
    before = own(short)
    old = short / sb.BACKUPS_FOLDER / "Backup 2026-09-01 10-00-00"
    for relative, data in before.items():
        os.makedirs(L((old / relative).parent), exist_ok=True)
        L(old / relative).write_bytes(data)
    assert sb.long_places(old) == {}
    assert sb.backup_contents(old) == {Path(k): old / k for k in before}
    [info] = sb.list_backups(short)
    assert (info.path, info.file_count, info.slots) == (old, len(before), [1, 2])
    L(short / LOG1).write_bytes(b"changed since")
    result = sb.restore_backup(short, old, slot=1, processes=tc.NoGame(), now=WHEN)
    assert LOG1 in result.plan.replace
    assert L(short / LOG1).read_bytes().startswith(before[LOG1.as_posix()])
