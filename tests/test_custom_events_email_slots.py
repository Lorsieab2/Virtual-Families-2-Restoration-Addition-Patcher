"""The bought Custom Events e-mails that wait on a family's computer (mail.dat, one file for every family) follow the
family through the Save Folder tools: Rename Family, Copy, Move and Delete Player Slot (vf2_rename_family.mail_change).
The fake save folder is Copy Player Slot's (tests/test_copy_slot.py Base); no owner save is ever opened."""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_copy_slot as tc  # noqa: E402
import vf2_copy_slot as cs  # noqa: E402
import vf2_delete_slot as ds  # noqa: E402
import vf2_move_slot as ms  # noqa: E402
import vf2_rename_family as rf  # noqa: E402
import vf2_save_backup as sb  # noqa: E402

BOUGHT, WAITING = 1, 2


def record(state: int, slot: int, family: bytes, paid: int) -> bytes:
    """A record as b200customevents_mail.inc's CeMail lays it out."""
    return struct.pack("<ii32siii128s", state, slot, family, 12345, paid, 3, "Ann".encode("utf-16-le"))


def mail(*records: bytes) -> bytes:
    body = b"VF2WMAIL" + struct.pack("<II", 1, len(records)) + b"".join(records)
    return body + struct.pack("<Q", cs.fnv1a64(body))


class Folder(tc.Base):
    def runTest(self):
        pass


@pytest.fixture
def family():
    """The fake save folder; Save 1's family has one letter waiting and one just bought, Save 2's has one letter."""
    f = Folder()
    f.setUp()
    f.one = rf.save_name(f.save.read_bytes())
    f.two = rf.save_name(f.other.read_bytes())
    f.records = [record(WAITING, 1, f.one, 500), record(BOUGHT, 1, f.one, 600), record(WAITING, 2, f.two, 700),
                 record(WAITING, 1, b"An earlier family", 800)]
    f.path = f.put(f"{tc.DATA}/Custom Events/mail.dat", mail(*f.records))
    assert f.path == rf.mail_path(f.folder) and len(f.records[0]) == rf.MAIL_RECORD
    yield f
    f.doCleanups()


def waiting(f) -> list[tuple]:
    data = f.path.read_bytes()
    records = rf._mail_records(data)
    assert records is not None
    out = []
    for r in records:
        state, slot, name, _check, paid, who, _their = struct.unpack("<ii32siii128s", r)
        assert who == 3 and r[-128:] == "Ann".encode("utf-16-le").ljust(128, b"\0")
        out.append((state, slot, name.rstrip(b"\0"), paid))
    return out


def test_the_dlls_own_layout():
    source = (ROOT / "runtime/native/b200customevents/b200customevents_mail.inc").read_text(encoding="utf-8")
    assert "sizeof(CeMail) == 180" in source and "CE_MAIL_VERSION = 1, CE_MAIL_ROOM = 256" in source
    assert "CE_MAIL_BOUGHT = 1, CE_MAIL_MAILED = 2" in source and rf.MAIL_RECORD == 180 and rf.MAIL_ROOM == 256


def test_a_renamed_family_keeps_its_letters(family):
    result = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN)
    assert waiting(family) == [(2, 1, b"Newname", 500), (1, 1, family.one, 600), (2, 2, family.two, 700),
                               (2, 1, b"An earlier family", 800)]
    assert family.path not in result.changed


def test_a_copy_has_the_familys_letters_too(family):
    cs.copy_slot(family.folder, 1, 2, "Copy", processes=tc.NoGame(), now=tc.WHEN, replace=True)
    assert waiting(family) == [(2, 1, family.one, 500), (2, 2, b"Copy", 500), (1, 1, family.one, 600),
                               (2, 1, b"An earlier family", 800)]      # the replaced family's went with it


def test_a_moved_family_takes_its_letters_along(family):
    ms.move_slot(family.folder, 1, 4, processes=tc.NoGame(), now=tc.WHEN)
    assert waiting(family) == [(2, 4, family.one, 500), (1, 1, family.one, 600), (2, 2, family.two, 700),
                               (2, 1, b"An earlier family", 800)]


def test_a_deleted_familys_letters_go(family):
    ds.delete_slot(family.folder, 1, processes=tc.NoGame(), recycle=lambda paths: [
        __import__("shutil").rmtree(p) if p.is_dir() else p.unlink() for p in paths])
    assert waiting(family) == [(2, 2, family.two, 700)]


@pytest.mark.parametrize("data", [b"", b"VF2WMAIL", None])
def test_a_file_that_is_not_whole_is_left_as_it_is(family, data):
    data = mail(*family.records)[:-1] + b"\x99" if data is None else data
    family.path.write_bytes(data)
    rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN)
    ms.move_slot(family.folder, 1, 4, processes=tc.NoGame(), now=tc.WHEN)
    assert family.path.read_bytes() == data


def test_no_file_is_made_when_none_waits(family):
    family.path.unlink()
    rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN)
    cs.copy_slot(family.folder, 1, 4, "Copy", processes=tc.NoGame(), now=tc.WHEN)
    assert not family.path.exists()


@pytest.mark.parametrize("tool", ["rename", "copy", "move"])
def test_a_failure_puts_the_letters_back(family, tool):
    before = family.snapshot()
    real = rf._write_atomically
    failed = []

    def write(path, data):
        if path == rf.settings_path(family.folder) and not failed:      # the settings file, written last
            failed.append(path)
            raise OSError("the disk is full")
        real(path, data)
    with mock.patch.object(rf, "_write_atomically", write), pytest.raises((rf.RenameError, cs.CopyError)):
        if tool == "rename":
            rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN)
        elif tool == "copy":
            cs.copy_slot(family.folder, 1, 4, "Copy", processes=tc.NoGame(), now=tc.WHEN)
        else:
            ms.move_slot(family.folder, 1, 4, processes=tc.NoGame(), now=tc.WHEN)
    assert failed and family.snapshot() == before


def test_a_copy_with_no_room_for_its_letters_is_refused(family):
    """Never truncated: the records at the end are other families' paid letters."""
    earlier = [record(WAITING, 3, b"Earlier %d" % k, 1) for k in range(rf.MAIL_ROOM - 2)]
    family.path.write_bytes(mail(record(WAITING, 1, family.one, 500), *earlier, record(WAITING, 2, family.two, 700)))
    before = family.snapshot()
    with pytest.raises(cs.CopyError, match="no room left"):
        cs.copy_slot(family.folder, 1, 4, "Copy", processes=tc.NoGame(), now=tc.WHEN)
    assert family.snapshot() == before


def restore(f, backup, slot=1):
    return sb.restore_backup(f.folder, backup, slot, processes=tc.NoGame(), now=tc.WHEN)


def test_one_slots_restore_brings_its_letters_back(family):
    backup = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN).backup.backup_folder
    family.path.write_bytes(mail(*rf._mail_records(family.path.read_bytes()), record(WAITING, 1, b"Newname", 900),
                                 record(WAITING, 2, family.two, 950)))        # both families bought one since
    result = restore(family, backup)
    assert rf.save_name(family.save.read_bytes()) == family.one
    assert waiting(family) == [(1, 1, family.one, 600), (2, 2, family.two, 700), (2, 2, family.two, 950),
                               (2, 1, family.one, 500), (2, 1, b"An earlier family", 800)]
    assert result.before_restore is not None


def test_one_slots_restore_when_only_one_side_has_the_file(family):
    backup = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN).backup.backup_folder
    family.path.unlink()
    restore(family, backup)
    assert waiting(family) == [(2, 1, family.one, 500), (2, 1, b"An earlier family", 800)]     # Save 1's alone


def test_a_backup_from_before_any_letter_takes_the_slots_away(family):
    kept = family.path.read_bytes()
    family.path.unlink()
    backup = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN).backup.backup_folder
    family.path.write_bytes(kept)
    restore(family, backup)
    assert waiting(family) == [(1, 1, family.one, 600), (2, 2, family.two, 700)]


@pytest.mark.parametrize("broken", ["now", "backup"])
def test_a_restore_leaves_a_mail_file_it_cannot_read(family, broken):
    backup = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN).backup.backup_folder
    target = family.path if broken == "now" else backup / family.path.relative_to(family.folder)
    target.write_bytes(b"VF2WMAIL")
    data = family.path.read_bytes()
    restore(family, backup)
    assert family.path.read_bytes() == data and rf.save_name(family.save.read_bytes()) == family.one


def test_a_failed_restore_puts_the_letters_back(family):
    backup = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN).backup.backup_folder
    before = family.path.read_bytes()
    with mock.patch.object(sb, "_place_made", side_effect=OSError("the disk is full")), pytest.raises(sb.BackupError):
        restore(family, backup)
    assert family.path.read_bytes() == before and rf.save_name(family.save.read_bytes()) == b"Newname"


def test_one_slots_restore_while_the_move_to_short_names_is_half_done(family):
    """The Patcher folder is there and mail.dat is still at its longer place, where the game goes on reading it."""
    backup = rf.rename_family(family.folder, 1, "Newname", processes=tc.NoGame(), now=tc.WHEN).backup.backup_folder
    (family.folder / "Patcher").mkdir()
    assert rf.mail_path(family.folder) == family.path
    restore(family, backup)
    assert rf.mail_path(family.folder) == family.path
    assert waiting(family) == [(1, 1, family.one, 600), (2, 2, family.two, 700), (2, 1, family.one, 500),
                               (2, 1, b"An earlier family", 800)]
