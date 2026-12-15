"""Check Saves & Logs and Repair Saves & Logs (src/vf2_log_tools.py), the Virtual Families 1 patcher's
patcher/vf1_log_tools.py on Virtual Families 2's formats.

Every test works on a save folder built in tmp_path from a real save's fixture (tests/fixtures/vf2_saves) with a fake
process list; no real save, game or process is touched. The repairs are checked to make the backup first, to change
only what was ticked, and to put every file back when anything fails.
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
import vf2_copy_slot as cs  # noqa: E402
import vf2_family_history as fh  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as ln  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_names as names  # noqa: E402
import vf2_revive as revive  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from save_snapshots import wait_for_reports  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
NOW = datetime(2026, 12, 4, 12, 0, 0)
LONG = "Alexandrina Montgomery"


@pytest.fixture(autouse=True)
def _repairs_only(monkeypatch):
    """These tests are about the repairs; the additions of what older records lack (Give last names to everyone in the
    family tree) are tested in tests/test_tree_last_names.py."""
    monkeypatch.setattr(lt, "KINDS", tuple(k for k in lt.KINDS if not k.addition))


SAVE1 = r.save_file_name(1)


class Processes:
    """A fake process list (vf2_save_backup.ProcessController)."""

    def __init__(self, running=False):
        self.running = running

    def find_game(self, save_folder_name):
        return [(4242, save_folder_name + ".exe")] if self.running else []

    def suspend(self, pid, exe_name):
        raise AssertionError("Repair Saves & Logs never pauses a game")

    def resume(self, handle):
        pass


def fixture(name: str = "one_generation_slot3") -> bytes:
    return gzip.decompress((FIX / f"{name}.ldw.gz").read_bytes())


def with_value(data: bytes, slot: int, state_offset: int, value: int) -> bytes:
    out = bytearray(data)
    struct.pack_into("<i", out, lt.record_offset(slot) + lt.STATE_AT + state_offset, value)
    return bytes(out)


def with_name(data: bytes, slot: int, name: str) -> bytes:
    out = bytearray(data)
    at = lt.record_offset(slot) + 0x08 + 0x10                     # bio+0x10, char[25] (vf2_save_reader)
    out[at:at + 25] = name.encode("ascii").ljust(25, b"\0")
    return bytes(out)


def history_text(records: str) -> bytes:
    return ("Family: Lorsieab2 (Save 1)\r\n" + records).encode("utf-8")


# Snap (head 11, body 48) and Elsa (26, 35) are family members of the fixture's family.
BIRTH = ("[2026-10-24 12:34:56] Birth 1\r\n  Child: {name}\r\n    Sex: Female\r\n    Head: 11\r\n    Body: 48\r\n"
         "  Mother: Elsa\r\n    Head: 26\r\n    Body: 35\r\n  Father: (unknown)\r\n  Born as: Single birth\r\n"
         "  Generation: 1\r\n\r\n")


@pytest.fixture
def folder(tmp_path):
    save = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    save.mkdir(parents=True)
    (save / SAVE1).write_bytes(fixture())
    (save / r.save_file_name(0)).write_bytes(fixture("settings_slot0"))
    return save


def history_file(folder: Path, k: int = 1) -> Path:
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / f"Family History {k}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def sidecar(folder: Path, kind: str, number: int = 1) -> Path:
    path = cs.sidecar_path(folder, kind, number)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def tree(folder: Path) -> dict[str, bytes]:
    wait_for_reports()                      # no reconciliation report half-written while the folder is read
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


def lines(result, verdict):
    return [line for line in result.text.splitlines() if line.strip().startswith(verdict)]


# ------------------------------------------------------------------ Check Saves & Logs


def test_a_clean_family_has_nothing_wrong_and_nothing_to_repair(folder):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Snap")))
    (folder / sb.ENGINE_LOG).write_bytes(b"a line\r\n")
    before = tree(folder)
    result = lt.check(folder, 1)
    assert result.wrong == 0 and result.repairs == []
    assert result.family == "Lorsieab2"
    assert result.summary.startswith("Save 1: nothing is confirmed wrong (")
    assert f"== {SAVE1}" in result.text and "reads as a save: generation 1, 8 family member(s) at home." in result.text
    assert "1 record(s), each whole." in result.text
    assert "the slot menu's name for Save 1 is the save's." in result.text
    assert "within the game's ranges" in result.text
    assert "the log and the save are both at generation 1." in result.text
    assert tree(folder) == before                                       # only read


@pytest.mark.parametrize("name", ["ten_generations_slot4", "pending_birth_slot1"])
def test_the_other_real_saves_hold_no_value_out_of_range(folder, name):
    # ten_generations_slot4 holds "Wants kids?" 100 (docs say 1..99): live data outranks the doc, so it is no WRONG.
    data = fixture(name)
    (folder / SAVE1).write_bytes(data)
    assert lt.out_of_range(data) == []
    assert lt.check(folder, 1).wrong == 0


def test_check_refuses_a_slot_with_no_family(folder):
    with pytest.raises(lt.LogToolError, match="has no family"):
        lt.check(folder, 2)
    with pytest.raises(lt.LogToolError, match="no save slot 6"):
        lt.check(folder, 6)


def test_a_save_cut_short_is_wrong_and_not_repairable(folder):
    path = folder / SAVE1
    path.write_bytes(path.read_bytes()[:5000])
    result = lt.check(folder, 1)
    assert any("is cut short: 5,000 of 154,408 bytes" in line and "not repairable" in line
               for line in lines(result, "WRONG"))
    assert result.repairs == []


def test_a_legacy_header_save_is_wrong(folder):
    (folder / SAVE1).write_bytes(fixture("legacy_header_slot5"))
    result = lt.check(folder, 1)
    assert any("is not a save the game loads" in line for line in lines(result, "WRONG"))


def test_the_previous_save_cut_short_is_only_a_note(folder):
    (folder / r.save_file_name(21)).write_bytes(fixture()[:300])
    result = lt.check(folder, 1)
    assert result.wrong == 0
    assert any("previous save, which the game never loads" in line and "cut short" in line
               for line in lines(result, "NOTE"))


def test_a_whole_previous_save_is_ok(folder):
    (folder / r.save_file_name(21)).write_bytes(fixture())
    result = lt.check(folder, 1)
    assert "== Virtual Families 221.ldw" in result.text and "reads as a save (the previous save" in result.text


def test_a_slot_menu_that_differs_is_a_note(folder):
    settings = bytearray((folder / r.save_file_name(0)).read_bytes())
    at = r.HEADER_SIZE + 0x10                                           # slot 1's entry (vf2_rename_family.MENU_FIRST)
    settings[at:at + 0x15] = b"Somebody".ljust(0x15, b"\0")
    (folder / r.save_file_name(0)).write_bytes(bytes(settings))
    result = lt.check(folder, 1)
    assert any("the slot menu says \"Somebody\" for Save 1, the save \"Lorsieab2\"" in line
               for line in lines(result, "NOTE"))
    assert result.wrong == 0


def test_values_outside_the_games_ranges_are_wrong_and_repairable(folder):
    data = with_value(with_value(with_value(fixture(), 0, 0x0C, 150), 3, 0x50, -7), 4, 0x34, 0)
    (folder / SAVE1).write_bytes(data)
    result = lt.check(folder, 1)
    wrong = lines(result, "WRONG")
    assert any("Elsa: health 150" in line and "reset to 100" in line for line in wrong)
    assert any("Pierur: \"Wants kids?\" -7" in line and "reset to 1" in line for line in wrong)
    assert any("Stephor: energy 0" in line and "reset to 1" in line for line in wrong)
    assert [r_.id for r_ in result.repairs] == ["reset_values"]


def test_only_the_established_end_of_a_range_is_checked(folder):
    # happiness and hunger: only the low end (1) is established; "Wants kids?": a real save holds 100.
    data = with_value(with_value(with_value(fixture(), 0, 0x38, 150), 1, 0x40, 250), 2, 0x50, 100)
    assert lt.out_of_range(data) == []
    low = with_value(with_value(fixture(), 0, 0x38, 0), 1, 0x40, -3)
    assert [(what, value, fixed) for _at, value, fixed, _who, what in lt.out_of_range(low)] == [
        ("happiness", 0, 1), ("hunger", -3, 1)]
    # the trend's two ends (docs/vf2-save-format.md: -500..500)
    trend = with_value(with_value(fixture(), 0, 0x3C, 501), 1, 0x3C, -501)
    assert [fixed for _at, _v, fixed, _who, _what in lt.out_of_range(trend)] == [500, -500]


DAILY = ("[2026-10-25 14:00:00] Daily changes 1\r\n  Name: Snap\r\n  From: 2026-10-24 12:00:00\r\n"
         "  To: 2026-10-25 14:00:00\r\n  Game days: 2\r\n  Age: 3\r\n  Sex: Female\r\n  Head: 11\r\n  Body: 48\r\n"
         "  Health: 90 -> 80\r\n  Became sick: between 2026-10-24 12:00:00 and 2026-10-24 18:00:00\r\n"
         "  Recovered: 2026-10-24 19:00:00\r\n  Changed by: Everyday life\r\n  Generation: 1\r\n\r\n")


def test_a_daily_changes_record_is_read_and_never_flagged(folder):
    """The Daily changes record (area 7, the Virtual Villagers patcher's; runtime/native/b200history): read whole,
    nothing wrong about it, nothing to repair and nothing to backfill; its own file beside the log is no sidecar."""
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Snap") + DAILY))
    kept = gen.slot_root(folder, 1) / "Daily Changes" / "Daily Changes.dat"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"VFD2" + bytes(60))
    result = lt.check(folder, 1)
    assert result.wrong == 0 and result.repairs == []
    assert "2 record(s), each whole." in result.text
    assert not [line for line in lines(result, "NOTE") if "Daily" in line]
    e = fh.entries(history_text(DAILY).decode("utf-8"))[0]
    assert (e.kind, e.number, e.get("Name"), e.get("Health"), e.get("Changed by")) == \
        ("Daily changes", 1, "Snap", "90 -> 80", "Everyday life")
    assert e.get("Became sick") == "between 2026-10-24 12:00:00 and 2026-10-24 18:00:00"
    h = fh.parse(history_text(BIRTH.format(name="Snap") + DAILY).decode("utf-8"))
    assert [x.kind for x in h.entries] == ["Birth", "Daily changes"] and len(h.births) == 1


def test_a_cut_off_record_is_wrong_and_a_missing_blank_line_a_note(folder):
    history_file(folder, 1).write_bytes(history_text(BIRTH.format(name="Snap"))[:-30])
    history_file(folder, 2).write_bytes(history_text(BIRTH.format(name="Elsa"))[:-2])
    result = lt.check(folder, 1)
    assert any("ends in the middle of a line" in line for line in lines(result, "WRONG"))
    assert any("no blank line after it" in line for line in lines(result, "NOTE"))
    fix = next(r_ for r_ in result.repairs if r_.id == "end_cut_records")
    assert len(fix.changes) == 2


def test_nul_bytes_at_the_end_of_a_log_are_wrong(folder):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Snap")) + b"\0" * 7)
    result = lt.check(folder, 1)
    assert any("ends in 7 NUL byte(s)" in line for line in lines(result, "WRONG"))
    fix = next(r_ for r_ in result.repairs if r_.id == "end_cut_records")
    assert fix.changes[0].updated == history_text(BIRTH.format(name="Snap"))


def test_the_log_against_the_save(folder):
    # Snap has a record; a Death of the living Lola; the log one generation ahead of the save.
    death = ("[2026-10-25 08:00:00] Death 1\r\n  Name: Lola\r\n  Age at death: 30\r\n  Sex: Female\r\n"
             "  Cause of death: Old age\r\n  Head: 48\r\n  Body: 9\r\n  Generation: 2\r\n\r\n")
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Snap") + death))
    result = lt.check(folder, 1)
    notes = "\n".join(lines(result, "NOTE"))
    assert "Lola is recorded as dead (Death 1) but is alive in the save" in notes
    missing = next(line for line in lines(result, "NOTE") if "have no record in the log" in line)
    assert "5 family member(s)" in missing and "Paulolo" in missing                # Elsa is the Birth's mother
    assert not any(name in missing for name in ("Snap", "Elsa", "Lola"))
    assert "the log reaches generation 2, the save 1" in notes
    assert result.wrong == 0                     # a log is a lower bound: none of this is proof of an error


def test_a_revived_family_member_is_not_called_dead(folder):
    death = ("[2026-10-25 08:00:00] Death 1\r\n  Name: Lola\r\n  Head: 48\r\n  Body: 9\r\n  Generation: 1\r\n\r\n"
             "[2026-10-26 08:00:00] Revived 1\r\n  Name: Lola\r\n  Head: 48\r\n  Body: 9\r\n  Generation: 1\r\n\r\n")
    history_file(folder).write_bytes(history_text(death))
    assert not any("recorded as dead" in line for line in lt.check(folder, 1).text.splitlines())


def test_a_damaged_sidecar_is_wrong_and_a_stale_one_a_note(folder):
    data = (folder / SAVE1).read_bytes()
    sidecar(folder, "Children").write_bytes(gen.make_children_sidecar(data[:-1] + b"\x01", 1, 0, 0, []))
    sidecar(folder, "Revive").write_bytes(b"VF2REVIV not a revive file")
    sidecar(folder, "Skin Tones").write_bytes(b"")
    result = lt.check(folder, 1)
    wrong = lines(result, "WRONG")
    assert any("Revive snapshots file is damaged" in line for line in wrong)
    assert any("skin tones file is damaged" in line for line in wrong)
    assert any("describes another version" in line for line in lines(result, "NOTE"))
    fix = next(r_ for r_ in result.repairs if r_.id == "set_aside")
    assert [c.moved_to.name for c in fix.changes] == ["Virtual Families 21.ldw.unreadable-1.dat"] * 2


def test_a_sidecar_that_describes_its_save_is_ok(folder):
    data = (folder / SAVE1).read_bytes()
    sidecar(folder, "Children").write_bytes(gen.make_children_sidecar(data, 1, 0, 0, []))
    sidecar(folder, "Revive").write_bytes(revive.make_file(data, []))
    sidecar(folder, "Children", 21).write_bytes(gen.make_children_sidecar(data, 1, 0, 0, []))
    result = lt.check(folder, 1)
    assert "the Up to 28 Children file describes the save beside it." in result.text
    assert "the Revive snapshots file describes the save beside it." in result.text
    assert any("belongs to Virtual Families 221.ldw, which is not there" in line for line in lines(result, "NOTE"))


def test_a_short_form_the_names_file_lost_is_proved_by_the_log(folder):
    short = names.short_form(LONG, names.MEMBER_ROOM, {})
    assert short == "Alexandrina Mon..."
    (folder / SAVE1).write_bytes(with_name(fixture(), 7, short))      # Snap (11, 48)
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG)))
    result = lt.check(folder, 1)
    assert any(f"the Family History log names \"{LONG}\"" in line for line in lines(result, "NOTE"))
    assert [r_.id for r_ in result.repairs] == ["restore_whole_names"]


def test_short_form_of_follows_the_games_rule():
    assert lt.short_form_of(LONG, "Alexandrina Mon...", names.MEMBER_ROOM)
    assert lt.short_form_of("Alexandrina Monroeville", "Alexandrina Mon...", names.MEMBER_ROOM)
    assert not lt.short_form_of("Alexandra", "Alexandrina Mon...", names.MEMBER_ROOM)
    assert not lt.short_form_of("Short", "Short", names.MEMBER_ROOM)
    assert lt.short_form_of(LONG, "Alexandrina Mo2...", names.MEMBER_ROOM)
    taken = {"Alexandrina Mon...": "Alexandrina Monroeville"}
    assert lt.short_form_of(LONG, names.short_form(LONG, names.MEMBER_ROOM, taken), names.MEMBER_ROOM)


def test_two_whole_names_for_one_short_form_are_not_guessed(folder):
    short = names.short_form(LONG, names.MEMBER_ROOM, {})
    (folder / SAVE1).write_bytes(with_name(fixture(), 7, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG) + BIRTH.format(name="Alexandrina Monroeville")
                                                  .replace("Birth 1", "Birth 2")))
    result = lt.check(folder, 1)
    assert result.repairs == [] and any("so it is left as it is" in line for line in lines(result, "NOTE"))


def test_a_file_that_is_not_a_names_file_is_wrong(folder):
    path = names.names_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"garbage\n")
    result = lt.check(folder, 1)
    assert any("is not a Names file" in line and "not repairable" in line for line in lines(result, "WRONG"))


def test_a_file_that_is_not_a_last_names_file_is_wrong_and_not_repairable(folder):
    path = ln.record_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"garbage\n")
    result = lt.check(folder, 1)
    assert any("is not a Last Names file" in line and "not repairable" in line for line in lines(result, "WRONG"))
    assert result.repairs == []


def test_a_last_names_file_with_a_clash_and_an_unknown_line(folder):
    path = ln.record_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(f"{ln.RECORD_HEADER}\nperson\tElsa\t26\t35\tF\tfather\nperson\tElsa\t26\t35\tF\tmother\n"
                     "later\tsomething\n".encode("utf-8"))
    notes = "\n".join(lines(lt.check(folder, 1), "NOTE"))
    assert "two lines for one person that disagree" in notes and "Elsa" in notes
    assert "1 line(s) nothing reads" in notes
    path.write_bytes(f"{ln.RECORD_HEADER}\nrule\tmother\nused\tLee\n".encode("utf-8"))
    assert "the family's rule (From the mother), 0 own rule(s) and 1 last name(s) used." in lt.check(folder, 1).text


def test_statistics_and_the_game_log(folder):
    stats = gen.slot_root(folder, 1) / "Statistics" / "Family Statistics.dat"
    stats.parent.mkdir(parents=True)
    stats.write_bytes(b"VF FAMILY STATISTICS v1 game=1\n")         # Virtual Families 1's, not this game's
    (stats.parent / "Family Statistics.txt.tmp").write_bytes(b"x")
    (folder / sb.ENGINE_LOG).write_bytes(b"line\r\n\0\0\0")
    result = lt.check(folder, 1)
    notes = "\n".join(lines(result, "NOTE"))
    assert "is not a Family Statistics state file" in notes and "3 NUL byte(s)" in notes
    assert "1 temporary file(s) left" in notes
    stats.write_bytes(b"VF FAMILY STATISTICS v1 game=2\r\nlog=-\r\n")
    assert "the state file's version line is right." in lt.check(folder, 1).text


# ------------------------------------------------------------------ Repair Saves & Logs


def test_repair_is_refused_while_the_game_runs(folder):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Snap"))[:-30])
    before = tree(folder)
    with pytest.raises(lt.GameRunning, match="Quit the game first"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(running=True), now=NOW)
    assert tree(folder) == before and not (folder / sb.BACKUPS_FOLDER).exists()


def test_repair_backs_up_first_and_does_only_what_was_ticked(folder, monkeypatch):
    data = with_value(fixture(), 0, 0x0C, 150)
    (folder / SAVE1).write_bytes(data)
    log = history_file(folder)
    cut = history_text(BIRTH.format(name="Snap"))[:-30]
    log.write_bytes(cut)
    seen = {}
    real = sb.copy_save_folder

    def spy(*args, **kwargs):
        seen["at backup"] = log.read_bytes()
        seen["suffix"] = kwargs.get("suffix")
        return real(*args, **kwargs)

    monkeypatch.setattr(sb, "copy_save_folder", spy)
    result = lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert seen["at backup"] == cut and seen["suffix"] == sb.BEFORE_REPAIR    # the backup was made before the write
    repaired = log.read_bytes()
    assert repaired.startswith(cut + b"\r\n\r\n")                       # the line ended, nothing else changed
    # then the repair's own record (the owner, 2026-12-06: "everything is important and must be logged for
    # everything"): one Repaired record, after everything the log held
    record = repaired[len(cut) + 4:].decode("utf-8")
    assert record.startswith("[2026-12-04 12:00:00] Repaired 1\r\n  What: End cut-off records in the Family History "
                             "log\r\n  Done: ") and record.endswith("  How: Repair Saves & Logs\r\n\r\n")
    assert record.count("[") == 1                                       # one record
    assert (folder / SAVE1).read_bytes() == data                        # not ticked: left as it is
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_repair and backups[0].label.endswith("(before repair)")
    assert backups[0].path.name == "Backup 2026-12-04 12-00-00 (before repair)"
    # (at its own place, or kept under a short name in the backup's Long Paths folder when that place is too long)
    assert lp.long_path(sb.backup_contents(backups[0].path)[log.relative_to(folder)]).read_bytes() == cut
    assert [r_.id for r_ in result.done] == ["end_cut_records"]
    assert "(before repair)" in lt.describe(result)
    assert [r_.id for r_ in lt.check(folder, 1).repairs] == ["reset_values"]


def test_reset_values_clamps_and_rematches_the_sidecars(folder):
    data = with_value(with_value(fixture(), 0, 0x0C, 150), 4, 0x3C, -900)
    path = folder / SAVE1
    path.write_bytes(data)
    kids = sidecar(folder, "Children")
    kids.write_bytes(gen.make_children_sidecar(data, 1, 0, 0, []))
    snapshots = sidecar(folder, "Revive")
    snapshots.write_bytes(revive.make_file(data, []))
    stale = sidecar(folder, "Outfits")
    stale.write_bytes(b"not an outfits file")                             # damaged: not ticked, so left as it is
    lt.repair(folder, 1, {"reset_values"}, processes=Processes(), now=NOW)
    fixed = path.read_bytes()
    changed = [i for i in range(len(data)) if data[i] != fixed[i]]
    health = lt.record_offset(0) + lt.STATE_AT + 0x0C
    trend = lt.record_offset(4) + lt.STATE_AT + 0x3C
    assert changed and set(changed) <= set(range(health, health + 4)) | set(range(trend, trend + 4))
    save = r.parse_family_save(fixed)
    assert save.villagers[0].health == 100 and save.villagers[4].happiness_trend == -500
    assert cs.sidecar_describes("Children", kids.read_bytes(), fixed)
    assert cs.sidecar_describes("Revive", snapshots.read_bytes(), fixed)
    assert stale.read_bytes() == b"not an outfits file"
    after = lt.check(folder, 1)
    assert [r_.id for r_ in after.repairs] == ["set_aside"]
    assert not any("(values)" in line for line in lines(after, "WRONG"))


def test_set_aside_never_deletes(folder):
    path = sidecar(folder, "Revive")
    path.write_bytes(b"VF2REVIV not a revive file")
    (path.parent / "Virtual Families 21.ldw.unreadable-1.dat").write_bytes(b"set aside before")
    lt.repair(folder, 1, {"set_aside"}, processes=Processes(), now=NOW)
    assert not path.exists()
    assert (path.parent / "Virtual Families 21.ldw.unreadable-1.dat").read_bytes() == b"set aside before"
    assert (path.parent / "Virtual Families 21.ldw.unreadable-2.dat").read_bytes() == b"VF2REVIV not a revive file"
    assert any("2 damaged file(s) set aside earlier are kept" in line for line in lt.check(folder, 1).text.splitlines())


def test_a_damaged_item_slots_file_is_set_aside_never_deleted(folder):
    (folder / SAVE1).write_bytes(fixture())
    path = sidecar(folder, "Item Slots")
    path.write_bytes(b"VF2SLOTS not an item slots file")
    assert "set_aside" in [r_.id for r_ in lt.check(folder, 1).repairs]
    lt.repair(folder, 1, {"set_aside"}, processes=Processes(), now=NOW)
    assert not path.exists()
    assert (path.parent / "Virtual Families 21.ldw.unreadable-1.dat").read_bytes() == b"VF2SLOTS not an item slots file"


def test_restore_whole_names_only_adds_lines(folder):
    short = names.short_form(LONG, names.MEMBER_ROOM, {})
    (folder / SAVE1).write_bytes(with_name(fixture(), 7, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG)))
    path = names.names_path(folder, 1)
    path.parent.mkdir(parents=True)
    other = names.Entry("Bartholomew Fit...", 18, "Bartholomew Fitzgerald")
    old = names.render([other]) + b"cut short line\n"
    path.write_bytes(old)
    lt.repair(folder, 1, {"restore_whole_names"}, processes=Processes(), now=NOW)
    assert path.read_bytes().startswith(old)                           # nothing in the file changed
    assert names.Book(folder).full(1, short) == LONG
    assert names.parse(path.read_bytes()) == [other, names.Entry(short, names.MEMBER_ROOM, LONG)]
    assert lt.check(folder, 1).repairs == []


def test_restore_whole_names_writes_a_version_1_file_in_its_own_layout(folder):
    short = names.short_form(LONG, names.MEMBER_ROOM, {})
    (folder / SAVE1).write_bytes(with_name(fixture(), 7, short))
    history_file(folder).write_bytes(history_text(BIRTH.format(name=LONG)))
    path = names.names_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(f"{names.HEADER_V1}\n".encode("utf-8"))
    lt.repair(folder, 1, {"restore_whole_names"}, processes=Processes(), now=NOW)
    assert path.read_bytes() == f"{names.HEADER_V1}\n{short}\t18\t{LONG}\n".encode("utf-8")
    assert names.Book(folder).full(1, short) == LONG


def test_a_failed_backup_changes_nothing(folder, monkeypatch):
    history_file(folder).write_bytes(history_text(BIRTH.format(name="Snap"))[:-30])
    before = tree(folder)

    def broken(*args, **kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    with pytest.raises(lt.LogToolError, match="backup before repairing failed"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert tree(folder) == before


def test_a_failure_part_way_puts_every_file_back(folder, monkeypatch):
    first, second = history_file(folder, 1), history_file(folder, 2)
    first.write_bytes(history_text(BIRTH.format(name="Snap"))[:-30])
    second.write_bytes(history_text(BIRTH.format(name="Elsa"))[:-30])
    path = sidecar(folder, "Revive")
    path.write_bytes(b"VF2REVIV not a revive file")
    before = tree(folder)
    real = lt._write
    calls = []

    def flaky(target, data):
        calls.append(target)
        if len(calls) == 2:
            raise OSError("the disk said no")
        real(target, data)

    monkeypatch.setattr(lt, "_write", flaky)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(folder, 1, {"set_aside", "end_cut_records"}, processes=Processes(), now=NOW)
    assert tree(folder) == before                                        # the first log is put back; nothing moved
    assert sb.list_backups(folder)                                       # the backup is kept


def test_a_repair_the_check_still_finds_is_undone_moves_too(folder, monkeypatch):
    path = sidecar(folder, "Revive")
    path.write_bytes(b"VF2REVIV not a revive file")
    before = tree(folder)
    real = lt.check
    first = real(folder, 1)
    calls = []

    def check(*args):
        calls.append(args)
        return first if len(calls) == 3 else real(*args)    # the check after repairing still finds it

    monkeypatch.setattr(lt, "check", check)
    with pytest.raises(lt.LogToolError, match="still finds: Set damaged data files aside"):
        lt.repair(folder, 1, {"set_aside"}, processes=Processes(), now=NOW)
    assert len(calls) == 3 and tree(folder) == before                    # the moved file is back in its place
    assert not (path.parent / "Virtual Families 21.ldw.unreadable-1.dat").exists()


def test_nothing_to_repair_is_said(folder):
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(folder, 1, {"end_cut_records"}, processes=Processes(), now=NOW)
    assert not (folder / sb.BACKUPS_FOLDER).exists()


def test_the_backup_label_is_known_to_back_up_saves():
    assert sb.BEFORE_REPAIR == lt.BACKUP_LABEL == "(before repair)"
    assert sb._parse_backup_name("Backup 2026-12-04 12-00-00 (2) (before repair)")[2] == "(before repair)"


def test_the_save_format_doc_records_the_old_no_per_slot_file_claim_as_wrong():
    # AGENTS.md section 11: a corrected claim stays written down as wrong, so it is not re-derived.
    doc = (ROOT / "docs" / "vf2-save-format.md").read_text(encoding="utf-8")
    section = doc[doc.index("**The patcher's per-slot files**"):doc.index("### Where the Back Up / Restore tool's rule")]
    flat = " ".join(section.split())
    assert "Time Skip\\<save file name>.dat" in flat                   # the corrected claim
    assert '"The Time Controls DLL keeps nothing per slot"' in flat     # the superseded one, quoted
    assert "was wrong" in flat
