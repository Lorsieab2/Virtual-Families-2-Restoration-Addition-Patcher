"""Repair Saves & Logs: "Renamed" records for family members renamed with none written, recovered from the save's
previous save and its backups (src/vf2_retro_renames.py; the Virtual Villagers patcher's src/vv_log_retro_records.py
plan_renames, and the Virtual Families 1 patcher's tests/test_retro_renames.py). Only a rename the copies prove is
added, once, marked as recorded afterwards; never a guess.

Every save, log and folder here is synthetic or a copy of a repository fixture, built in tmp_path; no real save, game
or process is touched.
"""
from __future__ import annotations

import gzip
import struct
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_family_history as FH  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_retro_renames as retro  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_repair_backfills import Processes, in_range  # noqa: E402
from test_revive import blank_save, peep, put_str, villager  # noqa: E402

NOW = datetime(2026, 12, 8, 12, 0, 0)
DAY = 24 * 60 * 60
LOOKS = {0: dict(sex=1, head=3, body=3), 1: dict(sex=0, head=2, body=2), 2: dict(sex=1, head=5, body=5)}


def save(names: dict[int, str], ages: dict[int, int] | None = None, earlier: int = 0,
         people: dict[int, dict] | None = None) -> bytes:
    """Ann (slot 0) and Bob (slot 1), and a third (slot 2) when named, by the names given (`people`: other looks);
    saved `earlier` seconds before the save now (the header's clock)."""
    looks = dict(LOOKS)
    looks.update(people or {})
    b = blank_save()
    for slot, name in names.items():
        villager(b, slot, name, age=(ages or {}).get(slot, 600 + slot), **looks[slot])
    in_range(b)
    peep(b, 0, 0, names[0], sex=1, head=3, body=3, slot=0)
    peep(b, 0, 1, names[1], sex=0, head=2, body=2, slot=1)
    struct.pack_into("<q", b, 4, struct.unpack_from("<q", b, 4)[0] - earlier)
    return bytes(b)


def make_folder(root: Path, now: bytes) -> Path:
    folder = root / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    folder.mkdir(parents=True)
    (folder / r.save_file_name(1)).write_bytes(now)
    return folder


def backup(folder: Path, name: str, data: bytes, number: int = 1) -> Path:
    where = folder / sb.BACKUPS_FOLDER / name
    where.mkdir(parents=True, exist_ok=True)
    path = where / r.save_file_name(number)
    path.write_bytes(data)
    return path


def log_path(folder: Path) -> Path:
    path = folder / "Virtual Families 2 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_log(folder: Path, records: str = "") -> Path:
    path = log_path(folder)
    path.write_bytes(("Family: Testfamily (Save 1)\r\n\r\n" + records).encode("utf-8"))
    return path


def fix_of(folder: Path):
    return next((f for f in lt.check(folder, 1).repairs if f.id == lt.RENAMED_ID), None)


def row(folder: Path):
    return next(x for x in lt.check(folder, 1).rows if x.id == lt.RENAMED_ID)


@pytest.fixture
def renamed(tmp_path):
    """Ann is "Ann Smith" now; a backup from a day before holds her as "Ann"; Bob is Bob in both."""
    folder = make_folder(tmp_path, save({0: "Ann Smith", 1: "Bob"}))
    backup(folder, "Backup 2026-12-01 10-00-00 (before last names)", save({0: "Ann", 1: "Bob"}, earlier=DAY))
    return folder


def test_a_rename_a_backup_proves_gets_one_record_marked_recorded_afterwards(renamed):
    log = write_log(renamed)
    fix = fix_of(renamed)
    assert fix is not None and fix.addition and fix.default and fix.found == 1
    assert row(renamed).text == ("Add renamed records for family members renamed between two saves with none written: "
                                 "1 decided")
    assert "1 rename(s) the save's previous save and backups prove have no record: Ann -> Ann Smith." in \
        lt.check(renamed, 1).text
    kept = {p: p.read_bytes() for p in (renamed / sb.BACKUPS_FOLDER).rglob("*.ldw")}
    save_now = (renamed / r.save_file_name(1)).read_bytes()
    before = log.read_bytes()
    lt.repair(renamed, 1, {lt.RENAMED_ID}, processes=Processes(), now=NOW)
    added = log.read_bytes()[len(before):].decode("utf-8")
    assert added.startswith(
        "[backfilled, no date] Renamed 1\r\n"
        "  Old name: Ann\r\n  New name: Ann Smith\r\n  Age: (unknown)\r\n  Sex: Female\r\n  Head: 3\r\n"
        "  Body: 3\r\n  Generation: 1\r\n"
        "  Note: Recorded afterwards (Ann in Backups\\Backup 2026-12-01 10-00-00 (before last names)\\Virtual "
        "Families 21.ldw, saved ")
    assert ("aged 30; Ann Smith in Virtual Families 21.ldw, saved " in added
            and ", aged 30: the same sex, head, body and parents' looks; when the name changed is not known, so the "
                "age is unknown)\r\n\r\n[2026-12-08 12:00:00] Repaired 1\r\n" in added)
    assert log.read_bytes().startswith(before), "nothing already written is changed"
    assert (renamed / r.save_file_name(1)).read_bytes() == save_now, "the save is only read"
    assert all(p.read_bytes() == data for p, data in kept.items()), "a backup is only read"
    assert fix_of(renamed) is None, "running it again adds nothing"
    assert row(renamed).note == "every rename the save's previous save and backups prove has a record."
    history = FH.read(renamed, 1)
    assert ("Ann", "Ann Smith", "Female") in history.renamed, "the Family Tree reads it as a rename"


def test_the_games_own_previous_save_proves_it_too(tmp_path):
    folder = make_folder(tmp_path, save({0: "Ann Smith", 1: "Bob"}))
    (folder / r.save_file_name(1 + r.PREVIOUS_SAVE_OFFSET)).write_bytes(save({0: "Ann", 1: "Bob"}, earlier=600))
    write_log(folder)
    fix = fix_of(folder)
    assert fix.found == 1 and fix.lines[0].startswith("Ann -> Ann Smith (Female, head 3, body 3): Virtual "
                                                      "Families 221.ldw (")


def test_a_chain_of_renames_gives_each_change_once_oldest_first(tmp_path):
    folder = make_folder(tmp_path, save({0: "Ann Rua", 1: "Bob"}))
    backup(folder, "Backup 2026-12-01 10-00-00", save({0: "Ann", 1: "Bob"}, earlier=2 * DAY))
    backup(folder, "Backup 2026-12-02 10-00-00", save({0: "Ann Moana", 1: "Bob"}, earlier=DAY))
    log = write_log(folder)
    assert [line.split(" (")[0] for line in fix_of(folder).lines] == ["Ann -> Ann Moana", "Ann Moana -> Ann Rua"]
    lt.repair(folder, 1, {lt.RENAMED_ID}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    assert "Renamed 1\r\n  Old name: Ann\r\n  New name: Ann Moana\r\n" in text
    assert "Renamed 2\r\n  Old name: Ann Moana\r\n  New name: Ann Rua\r\n" in text
    assert fix_of(folder) is None


@pytest.mark.parametrize("record", [
    ("[2026-12-01 11:00:00] Renamed 1\r\n  Old name: Ann\r\n  New name: Ann Smith\r\n  Age: 30\r\n  Sex: Female\r\n"
     "  Head: 3\r\n  Body: 3\r\n  Generation: 1\r\n\r\n"),
    ("[2026-12-01 11:00:00] Repaired 1\r\n  What: Something\r\n  Done: Ann -> Ann Smith (why)\r\n"
     "  How: Repair Saves & Logs\r\n\r\n"),
])
def test_a_rename_already_in_the_log_is_never_added_again(renamed, record):
    write_log(renamed, record)
    assert fix_of(renamed) is None


THEN = dict(names={0: "Ann", 1: "Bob"}, earlier=DAY)
NEVER = {
    # Two who could be her now: the same sex, head, body and parents' looks.
    "two now": (dict(names={0: "Ann Smith", 1: "Bob", 2: "Eve"}, people={2: dict(sex=1, head=3, body=3)}), THEN),
    # Two who could be her then.
    "two then": (dict(names={0: "Ann Smith", 1: "Bob"}),
                 dict(names={0: "Ann", 1: "Bob", 2: "Eve"}, earlier=DAY, people={2: dict(sex=1, head=3, body=3)})),
    # Another head: someone else, never a rename.
    "other looks": (dict(names={0: "Ann Smith", 1: "Bob"}),
                    dict(names={0: "Ann", 1: "Bob"}, earlier=DAY, people={0: dict(sex=1, head=7, body=3)})),
    # Younger now than then: never her.
    "younger": (dict(names={0: "Ann Smith", 1: "Bob"}, ages={0: 100}), THEN),
    # Nobody of the copy is in the save now under the same name: not the same family.
    "another family": (dict(names={0: "Ann Smith", 1: "Bob Smith"}), THEN),
    # Saved after the save now: another branch (a backup put back), never a rename.
    "saved later": (dict(names={0: "Ann Smith", 1: "Bob"}), dict(names={0: "Ann", 1: "Bob"}, earlier=-DAY)),
    # The old name is someone's now: they are another person.
    "old name taken": (dict(names={0: "Ann Smith", 1: "Bob", 2: "Ann"}), THEN),
}


@pytest.mark.parametrize("label", sorted(NEVER))
def test_never_a_guess(tmp_path, label):
    now, then = NEVER[label]
    folder = make_folder(tmp_path, save(**now))
    backup(folder, "Backup 2026-12-01 10-00-00", save(**then))
    write_log(folder)
    assert fix_of(folder) is None


def test_an_old_name_a_later_record_names_is_someone_elses(renamed):
    """After the save now was made the log still names an "Ann": that is another person, so the rename is left (a
    Renamed record would rename her records too)."""
    write_log(renamed, "[2099-01-01 10:00:00] Birth 1\r\n  Child: Ann\r\n    Sex: Female\r\n    Head: 5\r\n"
                       "    Body: 6\r\n  Mother: Ann Smith\r\n    Head: 3\r\n    Body: 3\r\n  Generation: 1\r\n\r\n")
    assert fix_of(renamed) is None


def test_a_short_form_with_no_whole_name_is_never_compared(tmp_path):
    folder = make_folder(tmp_path, save({0: "Annabelle Smi...", 1: "Bob"}))
    backup(folder, "Backup 2026-12-01 10-00-00", save({0: "Annabelle", 1: "Bob"}, earlier=DAY))
    write_log(folder)
    assert fix_of(folder) is None


def test_no_log_means_no_records(renamed):
    assert lt.RENAMED_ID not in [f.id for f in lt.check(renamed, 1).repairs]
    assert row(renamed).note == "there is no Family History log to add them to."


def test_with_last_names_given_in_the_same_repair(tmp_path):
    """The Renamed records are planned before the last names (the names as they were); the last names the repair
    gives have their own Renamed records, so neither the repair's own check nor a later one takes them for a rename
    with no record."""
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    folder.mkdir(parents=True)
    fixtures = ROOT / "tests" / "fixtures" / "vf2_saves"
    (folder / r.save_file_name(0)).write_bytes(gzip.decompress((fixtures / "settings_slot0.ldw.gz").read_bytes()))
    now = gzip.decompress((fixtures / "ten_generations_slot4.ldw.gz").read_bytes())
    (folder / r.save_file_name(1)).write_bytes(now)
    parsed = r.parse_family_save(now)
    living = [v for v in parsed.villagers if v.active and v.name]
    one = next(v for v in living if sum(1 for u in living if retro.identity(u) == retro.identity(v)) == 1)
    then = bytearray(now)
    put_str(then, r.gs_to_file(r.GS_VILLAGERS) + one.slot * r.VILLAGER_RECORD_SIZE + 8 + 0x10, "Zedekiah", 25)
    struct.pack_into("<q", then, 4, struct.unpack_from("<q", then, 4)[0] - DAY)
    backup(folder, "Backup 2026-12-01 10-00-00", bytes(then))
    log = write_log(folder)
    assert [c.split(" (")[0] for c in fix_of(folder).lines] == [f"Zedekiah -> {one.name}"]
    done = lt.repair(folder, 1, {lt.RENAMED_ID, "tree_last_names"}, processes=Processes(), now=NOW)
    assert [f.id for f in done.done] == [lt.RENAMED_ID, "tree_last_names"]
    text = log.read_bytes().decode("utf-8")
    # The last names then rename the earlier records, this one among them, to the newest name (src/vf2_last_names.py),
    # and add their own Renamed record from the name it had.
    newest = next(v.name for v in r.parse_family_save((folder / r.save_file_name(1)).read_bytes()).villagers
                  if v.slot == one.slot)
    assert newest != one.name
    assert f"[backfilled, no date] Renamed 1\r\n  Old name: Zedekiah\r\n  New name: {newest}\r\n" in text
    assert f"  Old name: {one.name}\r\n  New name: {newest}\r\n" in text
    assert fix_of(folder) is None
    # The game saves again: the backup made before the repair is older than the save now and holds the names before
    # the last names; their Renamed records say each one.
    later = bytearray((folder / r.save_file_name(1)).read_bytes())
    struct.pack_into("<q", later, 4, struct.unpack_from("<q", later, 4)[0] + DAY)
    (folder / r.save_file_name(1)).write_bytes(bytes(later))
    assert fix_of(folder) is None
