"""Repair Saves & Logs' backfills and its checklist (src/vf2_log_tools.py, vf2_tools_gui.py), ported from the
Virtual Villagers patcher's _repair_checklist, vv_missing_deaths and the revival backfill it runs inside Repair (and
kept as the Virtual Families 1 patcher's tests/test_repair_backfills.py):

* Missing Death records: a family member the save's Family Tree shows dead with no Death record in the Family History
  log gets one, marked as recorded afterwards (docs/FAMILY_HISTORY.md); never guessed.
* Babies lost with their mother: a mother the save proves died expecting (her dead record keeps its pregnancy field)
  gets "Nursing: yes, N babies (never born: lost with their mother)" on her Death record and a "Lost before birth"
  record after it, as b200history.cpp writes them today; never guessed, never twice. When only the log hints at it (her
  Conception with no Birth, then her Death, and no record of her in the save), Repair Saves & Logs asks the player, as
  the Virtual Villagers patcher's plan_lost does (the owner's answer to Q47: "Ask like VV").
* Revive records: Check says "N who died have no Revive record"; Repair runs Add Earlier Deaths to Revive's backfill
  (vf2_revive) for this family's saves only.
* The checklist always opens; every kind is a row (disabled, with a gray note, when it has nothing to do); a long
  preview shows 8 lines, "... and N more" and Show the list...; Backups... and Game speed... rows.

Every save, log and folder here is synthetic, built in tmp_path; no real save, game or process is touched.
"""
from __future__ import annotations

import re
import struct
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_log_tools as lt  # noqa: E402
import vf2_names  # noqa: E402
import vf2_revive as rv  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_revive import FAY, FAY_SHORT, blank_save, family, peep, villager  # noqa: E402

NOW = datetime(2026, 12, 8, 12, 0, 0)
BIRTH = ("[2026-10-01 10:00:00] Birth 1\r\n  Child: Cal\r\n    Sex: Male\r\n    Head: 4\r\n    Body: 4\r\n"
         "  Mother: Ann\r\n    Head: 1\r\n    Body: 1\r\n  Father: Bob\r\n    Head: 2\r\n    Body: 2\r\n"
         "  Born as: Single birth\r\n  Generation: 1\r\n\r\n")


class Processes:
    def __init__(self, running=False):
        self.running = running

    def find_game(self, _name):
        return [(1234, "Virtual Families 2.exe")] if self.running else []


def death(n, name, sex, head, body, role="Child"):
    return (f"[2026-11-01 10:00:00] Death {n}\r\n  Name: {name}\r\n  Age at death: 3\r\n  Sex: {sex}\r\n"
            f"  Cause of death: Disease\r\n  Head: {head}\r\n  Body: {body}\r\n  Family role: {role}\r\n"
            f"  Generation: 1\r\n\r\n")


def log_path(folder: Path) -> Path:
    return folder / "Virtual Families 2 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"


def write_log(folder: Path, records: str) -> Path:
    path = log_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("Family: Testfamily (Save 1)\r\n\r\n" + records).encode("utf-8"))
    return path


def in_range(b: bytearray) -> None:
    """Slot 0's energy, happiness and hunger within the game's ranges (test_revive.villager leaves them 0)."""
    v = r.gs_to_file(r.GS_VILLAGERS)
    struct.pack_into("<ii", b, v + 0xA8 + 0x34, 50, 50)
    struct.pack_into("<i", b, v + 0xA8 + 0x40, 50)


def lone_family() -> bytes:
    """Ann Testfamily alone: nothing for any kind to do."""
    b = blank_save()
    villager(b, 0, "Ann Testfamily", sex=1)
    in_range(b)
    peep(b, 0, 0, "Ann Testfamily", sex=1, slot=0)
    return bytes(b)


def make_folder(root: Path, save: bytes | None = None) -> Path:
    """test_revive's family: Ann (alive), Bob (her spouse, dead: Family Tree place -1, his record still in the save),
    Cal and Dee alive, Fay (a child with a long name, dead: place -1)."""
    folder = root / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    folder.mkdir(parents=True)
    (folder / "Virtual Families 21.ldw").write_bytes(save if save is not None else family())
    path = vf2_names.names_path(folder, 1)
    path.parent.mkdir(parents=True)
    vf2_names.write(path, [vf2_names.Entry(FAY_SHORT, 18, FAY)])
    return folder


@pytest.fixture
def folder(tmp_path):
    return make_folder(tmp_path)


def row(result, kind_id):
    return next(r for r in result.rows if r.id == kind_id)


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


# ------------------------------------------------------------------ Missing Death records


def test_deaths_the_family_tree_shows_with_no_record_are_added_as_recorded_afterwards(folder):
    log = write_log(folder, BIRTH)
    result = lt.check(folder, 1)
    fix = next(r for r in result.repairs if r.id == lt.MISSING_DEATHS_ID)
    assert fix.addition and fix.default and fix.found == 2
    assert row(result, lt.MISSING_DEATHS_ID).text == ("Add death records of family members the Family Tree shows dead "
                                                      "with none written: 2 decided")
    before = log.read_bytes()
    lt.repair(folder, 1, {lt.MISSING_DEATHS_ID}, processes=Processes(), now=NOW)
    added = log.read_bytes()[len(before):].decode("utf-8")
    note = "  Note: Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)\r\n\r\n"
    assert added.startswith(
        "[backfilled, no date] Death 1\r\n  Name: Bob\r\n  Sex: Male\r\n  Head: 2\r\n  Body: 2\r\n"
        "  Family role: Parent (married in)\r\n  Generation: 1\r\n" + note
        + f"[backfilled, no date] Death 2\r\n  Name: {FAY}\r\n  Sex: Female\r\n  Head: 9\r\n  Body: 9\r\n"
        "  Family role: Child\r\n  Generation: 1\r\n" + note)
    assert "] Repaired 1\r\n" in added
    assert log.read_bytes().startswith(before), "nothing already written is changed"
    again = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in again.repairs]
    assert row(again, lt.MISSING_DEATHS_ID).note == "everyone the Family Tree shows dead has a Death record."


def test_a_death_record_already_written_counts_whatever_body_it_names(folder):
    write_log(folder, BIRTH + death(1, FAY, "Female", 9, 30) + death(2, "Bob", "Male", 2, 2, "Parent (married in)"))
    assert lt.MISSING_DEATHS_ID not in [r.id for r in lt.check(folder, 1).repairs]


def test_namesakes_that_cannot_be_told_apart_are_never_guessed(tmp_path):
    b = bytearray(family())
    peep(b, 0, 5, "Bob", head=2, body=7, slot=-1)                  # a son named after his father, also dead
    folder = make_folder(tmp_path, bytes(b))
    write_log(folder, BIRTH + death(1, FAY, "Female", 9, 9) + death(2, "Bob", "Male", 2, 2))
    result = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]
    assert "which one has none cannot be told, so nothing is added" in result.text


def test_only_with_a_log(folder):
    result = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]
    assert row(result, lt.MISSING_DEATHS_ID).note == "there is no Family History log to add them to."


# ------------------------------------------------------------------ Revive records


def test_check_says_who_died_with_no_revive_record_and_repair_adds_them_for_this_family_only(folder):
    (folder / "Virtual Families 22.ldw").write_bytes(family())          # another family, also with deaths
    write_log(folder, BIRTH + death(1, FAY, "Female", 9, 9) + death(2, "Bob", "Male", 2, 2, "Parent (married in)"))
    result = lt.check(folder, 1)
    assert "2 who died have no Revive record:" in result.text
    fix = next(r for r in result.repairs if r.id == lt.REVIVE_ID)
    assert fix.addition and fix.default and fix.found == 2
    assert row(result, lt.REVIVE_ID).text == "Add revive records of family members who died with none made: 2 decided"
    lt.repair(folder, 1, {lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert set(rv.read_file(rv.sidecar_path(folder, 1).read_bytes()).entries[i].name_text for i in range(2)) \
        == {"Bob", FAY}
    assert not rv.sidecar_path(folder, 2).exists(), "only the family repaired"
    backup = Path(sb.list_backups(folder)[0].path)
    assert not rv.sidecar_path(backup, 1).exists(), "a backup is never changed by Repair Saves & Logs"
    again = lt.check(folder, 1)
    assert lt.REVIVE_ID not in [r.id for r in again.repairs]
    assert "everyone who died has a Revive record." in again.text


def test_death_records_and_revive_records_in_one_repair(folder):
    log = write_log(folder, BIRTH)
    done = lt.repair(folder, 1, {lt.MISSING_DEATHS_ID, lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert [r.id for r in done.done] == [lt.MISSING_DEATHS_ID, lt.REVIVE_ID]
    assert log.read_bytes().decode("utf-8").count("[backfilled, no date] Death ") == 2
    assert rv.sidecar_path(folder, 1).exists()
    assert not [r for r in lt.check(folder, 1).repairs if r.id in (lt.MISSING_DEATHS_ID, lt.REVIVE_ID)]


def test_a_failed_revive_write_puts_the_death_records_back_too(folder, monkeypatch):
    write_log(folder, BIRTH)
    before = files(folder)
    real = lt._write

    def flaky(path, data):
        if "Revive" in path.parts:
            raise OSError("the disk said no")
        real(path, data)

    monkeypatch.setattr(lt, "_write", flaky)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(folder, 1, {lt.MISSING_DEATHS_ID, lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert files(folder) == before


# ------------------------------------------------------------------ Babies lost with their mother

ZOE = "Zo\u00eb"
ZOE_LINE = "  Nursing: yes, 2 babies (never born: lost with their mother)"


def conception(n, mother, age, babies=2, head=6, body=6, when="2026-10-01 10:00:00"):
    return (f"[{when}] Conception {n}\r\n  Mother: {mother}\r\n    Age at conception: {age}\r\n    Sex: Female\r\n"
            f"    Head: {head}\r\n    Body: {body}\r\n  Father: Bob\r\n    Age at conception: 30\r\n    Sex: Male\r\n"
            f"    Head: 2\r\n    Body: 2\r\n  Babies Nursing: {babies}\r\n  Generation: 1\r\n\r\n")


def mother_death(n, name, age, head=6, body=6, extra=""):
    return (f"[2026-11-01 10:00:00] Death {n}\r\n  Name: {name}\r\n  Age at death: {age}\r\n  Sex: Female\r\n"
            f"  Cause of death: Disease\r\n{extra}  Head: {head}\r\n  Body: {body}\r\n  Family role: Parent\r\n"
            f"  Generation: 1\r\n\r\n")


def lost_record(n, name, babies=2, head=6, body=6, when="2026-11-01 10:00:00"):
    return (f"[{when}] Lost before birth {n}\r\n  Mother: {name}\r\n    Head: {head}\r\n    Body: {body}\r\n"
            f"  Father: (unknown)\r\n  Babies Nursing: {babies}\r\n"
            "  What happened: the mother died while nursing; never born\r\n  Generation: 1\r\n\r\n")


def dead(name, expecting=0, babies=0, head=6, body=6):
    return type("V", (), dict(name=name, health=0, pregnancy_mark=expecting, babies_expected=babies, head=head,
                              body=body))()


def plan(text, villagers=(), answers=None):
    found, notes, _asked = lt.plan_lost_babies([text], list(villagers), lambda s: s, answers)
    return found, notes


def asks(text, villagers=(), answers=None):
    return lt.plan_lost_babies([text], list(villagers), lambda s: s, answers)[2]


BACKFILLED_LOST = ("[backfilled, no date] Lost before birth 1\r\n  Mother: Zo\u00eb\r\n    Head: 6\r\n    Body: 6\r\n"
                   "  Father: Bob\r\n    Head: 2\r\n    Body: 2\r\n  Babies Nursing: 2\r\n"
                   "  What happened: the mother died while nursing; never born\r\n  Generation: 1\r\n"
                   "  Note: Recorded afterwards (from the save: her record still holds the pregnancy)\r\n\r\n")


def test_the_save_proves_it_the_line_goes_before_her_head_and_the_record_after_her_death():
    text = "Family: T (Save 1)\r\n" + conception(1, ZOE, 25) + mother_death(1, ZOE, 26)
    found, notes = plan(text, [dead(ZOE, 500, 2)])
    assert notes == [] and [(p.name, p.babies, p.line, p.lost, p.father) for p in found] == [
        (ZOE, 2, True, True, ("Bob", "2", "2"))]
    assert found[0].describe() == (f"{ZOE} (head 6, body 6): died expecting 2 babies; Death 1 gets its Nursing line "
                                   "and a Lost before birth record after it")
    raw = text.encode("utf-8")
    new = lt.lost_babies_files([raw], found, 1)[0]
    assert new == raw.replace(b"  Cause of death: Disease\r\n", b"  Cause of death: Disease\r\n"
                              + ZOE_LINE.encode("utf-8") + b"\r\n") + BACKFILLED_LOST.encode("utf-8")
    assert plan(new.decode("utf-8"), [dead(ZOE, 500, 2)]) == ([], []), "never twice"


def test_the_record_goes_between_her_death_and_the_next_record():
    text = mother_death(1, ZOE, 26) + death(2, "Bob", "Male", 2, 2)
    found, _ = plan(text, [dead(ZOE, 500, 2)])
    assert found[0].father is None, "no Conception in the log: the father is unknown"
    new = lt.lost_babies_files([text.encode("utf-8")], found, 4)[0].decode("utf-8")
    assert "\r\n\r\n[backfilled, no date] Lost before birth 4\r\n  Mother: Zo\u00eb\r\n" in new
    assert "  Father: (unknown)\r\n  Babies Nursing: 2\r\n" in new
    assert new.index("Lost before birth 4") < new.index("Death 2") and "\r\n\r\n[2026-11-01 10:00:00] Death 2" in new


def test_one_baby_and_any_other_count_is_one_baby():
    found, _ = plan(mother_death(1, "Ann", 25), [dead("Ann", 500, 1)])
    assert lt.lost_line(found[0].babies) == "  Nursing: yes, 1 baby (never born: lost with their mother)"
    assert found[0].describe().startswith("Ann (head 6, body 6): died expecting 1 baby; ")
    found, _ = plan(mother_death(1, "Ann", 25), [dead("Ann", 500, 0)])
    assert found[0].babies == 1


def test_a_mother_not_expecting_gets_nothing():
    assert plan(mother_death(1, ZOE, 26)) == ([], []), "no conception, nothing in the save: not expecting"
    assert plan(mother_death(1, ZOE, 40), [dead(ZOE, 0, 0)]) == ([], []), "a dead record not expecting: nothing"
    born = BIRTH.replace("Ann", ZOE).replace("    Head: 1\r\n    Body: 1", "    Head: 6\r\n    Body: 6")
    assert plan(conception(1, ZOE, 25) + born + mother_death(1, ZOE, 26)) == ([], [])


def test_only_what_is_missing_is_added_never_twice():
    with_line = mother_death(1, ZOE, 26, extra=ZOE_LINE + "\r\n")
    assert plan(with_line + lost_record(1, ZOE), [dead(ZOE, 500, 2)]) == ([], [])
    found, _ = plan(with_line, [dead(ZOE, 500, 2)])
    assert [(p.line, p.lost) for p in found] == [(False, True)]
    assert found[0].describe().endswith("; a Lost before birth record goes after Death 1")
    found, _ = plan(mother_death(1, ZOE, 26) + lost_record(1, ZOE), [dead(ZOE, 500, 2)])
    assert [(p.line, p.lost) for p in found] == [(True, False)]
    assert found[0].describe().endswith("; Death 1 gets its Nursing line")


QID = "lost_babies|('Zoë', 6, 6)|conceived 2026-10-01 10:00:00|died 2026-11-01 10:00:00"
YES_26 = "Yes: her Death record, age 26"
ASKED_26 = (f"{ZOE} (head 6, body 6) was expecting 2 babies, and no Birth follows; she died before they were due, but "
            "the save no longer holds her record to prove it. Were the babies lost with her, never born?")


def test_the_log_alone_is_a_question_like_the_virtual_villagers_patchers():
    """The owner (Q47, 2026-12-14): "Ask like VV". Her Conception with no Birth, then her Death, and no record of her
    in the save: nothing is added unasked; the question has VV's words (src/vv_log_additions.py plan_lost), one "Yes"
    per Death record and "Don't know (add nothing)"."""
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 26)
    assert plan(text) == ([], []), "nothing is added unasked, and it is no longer a note"
    (q,) = asks(text)
    assert q.qid == QID
    assert q.question(None) == ASKED_26 and q.text(None) == ASKED_26
    assert q.choices(None) == [YES_26, "Don't know (add nothing)"]


def test_vv_asks_too_when_her_age_cannot_settle_it():
    (q,) = asks(conception(1, ZOE, 25) + mother_death(1, ZOE, 28))
    assert ("was expecting 2 babies, and no Birth follows; she died 3 year(s) after it, after the baby was due (its "
            "Birth may be missing). Were the babies lost with her, never born?") in q.question(None)
    assert q.choices(None) == ["Yes: her Death record, age 28", "Don't know (add nothing)"]
    (q,) = asks(conception(1, ZOE, 25) + mother_death(1, ZOE, 26).replace("  Age at death: 26\r\n", ""))
    assert "no Birth follows; her records do not say how old she was. Were" in q.question(None)
    assert q.choices(None) == ["Yes: her Death record", "Don't know (add nothing)"]


def test_the_save_still_settles_what_it_can():
    found, notes = plan(conception(1, ZOE, 25) + mother_death(1, ZOE, 26), [dead(ZOE)])
    assert found == [] and "the save says she was not expecting" in notes[0]
    assert asks(conception(1, ZOE, 25) + mother_death(1, ZOE, 26), [dead(ZOE)]) == []
    divorce = ("[2026-10-02 10:00:00] Divorce 1\r\n  Family member: Bob\r\n    Head: 12\r\n    Body: 19\r\n"
               f"  Divorced: {ZOE}\r\n    Age: 25\r\n    Head: 6\r\n    Body: 6\r\n\r\n")
    assert plan(conception(1, ZOE, 25) + divorce + mother_death(1, ZOE, 26)) == ([], [])
    assert asks(conception(1, ZOE, 25) + divorce + mother_death(1, ZOE, 26)) == []


def test_yes_adds_what_vv_adds_and_says_it_was_the_players_answer():
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 26)
    found, notes = plan(text, answers={QID: YES_26})
    assert notes == [] and asks(text, answers={QID: YES_26}) == [], "answered: not asked again"
    assert [(p.name, p.babies, p.line, p.lost, p.father, p.answer) for p in found] == [
        (ZOE, 2, True, True, ("Bob", "2", "2"), YES_26)]
    assert found[0].describe() == (f"{ZOE} (head 6, body 6): died expecting 2 babies; Death 1 gets its Nursing "
                                       "line and a Lost before birth record after it (your answer)")
    new = lt.lost_babies_files([text.encode("utf-8")], found, 1)[0].decode("utf-8")
    assert ZOE_LINE + "\r\n  Head: 6" in new
    assert new.endswith("  What happened: the mother died while nursing; never born\r\n  Generation: 1\r\n"
                        "  Note: Recorded afterwards (her Conception had no Birth, and her Death record follows it; "
                        "your answer in Repair Saves & Logs)\r\n\r\n")
    assert plan(new) == ([], []) and asks(new) == [], "never twice, never asked again"


def test_dont_know_adds_nothing_and_asks_again():
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 26)
    for answer in ("Don't know (add nothing)", None, "Yes: her Death record, age 99"):
        assert plan(text, answers={QID: answer}) == ([], [])
        assert [q.qid for q in asks(text, answers={QID: answer})] == [QID]


def test_a_man_who_carried_is_his_births_father_and_his_conception_is_closed():
    """b200history's parents by their sex, in the log only (owner items #8, #9): Bob carried Ann's baby, so his
    Conception names him as its Mother and the Birth names him as its Father, with the Virtual Villagers patcher's note
    that pairs them. His Conception is closed by that Birth: his later death asks nothing (it was "may have been
    expecting" until Q47; now the question asked like VV). A Birth naming him as its Father without the note closes
    nothing (a father who did not carry)."""
    carried = ("[2026-10-01 10:00:00] Conception 1\r\n  Mother: Bob\r\n    Age at conception: 25\r\n    Sex: Male\r\n"
               "    Head: 2\r\n    Body: 2\r\n  Father: Ann\r\n    Age at conception: 24\r\n    Sex: Female\r\n"
               "    Head: 6\r\n    Body: 6\r\n  Babies Nursing: 1\r\n  Generation: 1\r\n"
               "  Note: Carried by Bob, who is male (named as the Mother; Ann is named as the Father)\r\n\r\n")
    birth = ("[2026-10-20 10:00:00] Birth 1\r\n  Child: Cid\r\n    Sex: Male\r\n    Head: 3\r\n    Body: 4\r\n"
             "  Mother: Ann\r\n    Head: 6\r\n    Body: 6\r\n  Father: Bob\r\n    Head: 2\r\n    Body: 2\r\n"
             "  Born as: Single birth\r\n  Generation: 1\r\n")
    note = "  Note: Carried by Bob, who is male (named as the Father; Ann is named as the Mother)\r\n"
    bob_dies = mother_death(1, "Bob", 25, head=2, body=2)
    assert plan(carried + birth + note + "\r\n" + bob_dies) == ([], [])
    assert asks(carried + birth + note + "\r\n" + bob_dies) == []
    assert plan(carried + birth + "\r\n" + bob_dies) == ([], [])
    assert [q.qid.split("|conceived")[0] for q in asks(carried + birth + "\r\n" + bob_dies)] == [
        "lost_babies|('Bob', 2, 2)"]


def test_the_birth_bob_carried_leaves_anns_own_conception_open():
    """Ann, the Mother of the Birth Bob carried, did not give birth: her own Conception stays open, so her later death
    is still open: asked about, as VV asks (until Q47, "may have been expecting")."""
    carried = ("[2026-10-01 10:00:00] Conception 1\r\n  Mother: Bob\r\n    Age at conception: 25\r\n    Sex: Male\r\n"
               "    Head: 2\r\n    Body: 2\r\n  Father: Ann\r\n    Age at conception: 24\r\n    Sex: Female\r\n"
               "    Head: 6\r\n    Body: 6\r\n  Babies Nursing: 1\r\n  Generation: 1\r\n"
               "  Note: Carried by Bob, who is male (named as the Mother; Ann is named as the Father)\r\n\r\n")
    birth = ("[2026-10-20 10:00:00] Birth 1\r\n  Child: Cid\r\n    Sex: Male\r\n    Head: 3\r\n    Body: 4\r\n"
             "  Mother: Ann\r\n    Head: 6\r\n    Body: 6\r\n  Father: Bob\r\n    Head: 2\r\n    Body: 2\r\n"
             "  Born as: Single birth\r\n  Generation: 1\r\n"
             "  Note: Carried by Bob, who is male (named as the Father; Ann is named as the Mother)\r\n\r\n")
    anns_own = conception(2, "Ann", 24, when="2026-10-05 10:00:00")
    text = carried + anns_own + birth + mother_death(1, "Ann", 24)
    assert plan(text) == ([], [])
    assert [q.qid.split("|died")[0] for q in asks(text)] == [
        "lost_babies|('Ann', 6, 6)|conceived 2026-10-05 10:00:00"]


def test_a_new_look_carries_the_conceptions_father_over():
    looks = (f"[2026-10-02 10:00:00] Appearance changed 1\r\n  Name: {ZOE}\r\n  Old head: 6\r\n  Old body: 6\r\n"
             "  New head: 9\r\n  New body: 8\r\n  How: Change Appearance\r\n\r\n")
    found, _ = plan(conception(1, ZOE, 25) + looks + mother_death(1, ZOE, 25, head=9, body=8),
                    [dead(ZOE, 500, 2, head=9, body=8)])
    assert [(p.head, p.body, p.father) for p in found] == [("9", "8", ("Bob", "2", "2"))]


NAMESAKES = "more than one record with her name and looks says she died"


def test_namesakes_with_her_looks_are_asked_like_vv():
    """The owner (Q47 follow-up): namesakes as the Virtual Villagers patcher has them. Its plan_lost asks when "more
    than one record with her name and looks says she died or disappeared", one "Yes: her ... record, age A" per record
    (src/vv_log_additions.py plan_lost): never guessed, nothing added unasked."""
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 40) + mother_death(2, ZOE, 60)
    for villagers in ([dead(ZOE, 500, 2)], []):              # the save proves she died expecting; the log alone
        found, notes = plan(text, villagers)
        assert found == [] and notes == []
        (q,) = asks(text, villagers)
        assert q.question(None) == (f"{ZOE} (head 6, body 6) was expecting 2 babies, and no Birth follows; "
                                    f"{NAMESAKES}. Were the babies lost with her, never born?")
        assert q.choices(None) == ["Yes: her Death record, age 40", "Yes: her Death record, age 60",
                                   "Don't know (add nothing)"]
    (q,) = asks(mother_death(1, ZOE, 40) + mother_death(2, ZOE, 60), [dead(ZOE, 500, 2)])
    assert q.choices(None)[:2] == ["Yes: her Death record, age 40", "Yes: her Death record, age 60"]


def test_namesakes_of_the_same_age_are_told_apart_like_vv():
    (q,) = asks(mother_death(1, ZOE, 40) + mother_death(2, ZOE, 40), [dead(ZOE, 500, 2)])
    assert q.choices(None) == ["Yes: her Death record, age 40", "Yes: her Death record, age 40 (another)",
                               "Don't know (add nothing)"]


def test_a_namesake_gone_before_the_conception_is_not_her():
    """VV: "A namesake with her looks who was gone before this conception is not her" (plan_lost)."""
    text = mother_death(1, ZOE, 20) + conception(1, ZOE, 25) + mother_death(2, ZOE, 26)
    (p,), notes = plan(text, [dead(ZOE, 500, 2)])
    assert p.record.entry.get("Age at death") == "26" and p.answer is None and notes == []
    assert asks(text, [dead(ZOE, 500, 2)]) == []
    (q,) = asks(text)
    assert q.choices(None) == [YES_26, "Don't know (add nothing)"] and NAMESAKES not in q.question(None)


def test_the_namesake_her_lost_record_follows_is_hers():
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 40) + lost_record(1, ZOE) + mother_death(2, ZOE, 60)
    (p,), notes = plan(text, [dead(ZOE, 500, 2)])
    assert p.record.entry.get("Age at death") == "40" and p.line and not p.lost and notes == []
    assert asks(text, [dead(ZOE, 500, 2)]) == []
    assert [q.choices(None) for q in asks(text)] == [["Yes: her Death record, age 40", "Don't know (add nothing)"]]


def test_yes_names_the_namesake_and_adds_to_that_record_only():
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 40) + mother_death(2, ZOE, 60)
    (q,) = asks(text, [dead(ZOE, 500, 2)])
    assert q.qid == (f"lost_babies|('{ZOE}', 6, 6)|conceived 2026-10-01 10:00:00|died 2026-11-01 10:00:00, "
                     "2026-11-01 10:00:00")
    (p,), notes = plan(text, [dead(ZOE, 500, 2)], {q.qid: "Yes: her Death record, age 60"})
    assert p.record.entry.get("Age at death") == "60" and p.answer == "Yes: her Death record, age 60"
    assert p.line and p.lost and p.father == ("Bob", "2", "2") and notes == []
    assert asks(text, [dead(ZOE, 500, 2)], {q.qid: "Yes: her Death record, age 60"}) == []
    assert plan(text, [dead(ZOE, 500, 2)], {q.qid: "Don't know (add nothing)"}) == ([], [])
    assert len(asks(text, [dead(ZOE, 500, 2)], {q.qid: "Don't know (add nothing)"})) == 1


def test_a_kept_namesake_answer_is_found_again_when_only_her_nursing_line_is_missing():
    """A log-only mother with two Death records of her name and looks: her kept Yes adds the Nursing line and the Lost
    before birth record to the one it names. When that record's Nursing line alone goes missing, the Lost before birth
    record the repair added narrows the records that may be hers to that one, but the question keeps its id (the
    records that might have been hers before), so the kept Yes is carried out again, unasked (Codex on #773)."""
    for ages, answer, number in (((40, 60), "Yes: her Death record, age 40", 1),
                                 ((40, 60), "Yes: her Death record, age 60", 2),
                                 ((40, 40), "Yes: her Death record, age 40 (another)", 2)):
        text = conception(1, ZOE, 25) + mother_death(1, ZOE, ages[0]) + mother_death(2, ZOE, ages[1])
        (q,) = asks(text)
        kept = {q.qid: answer}
        found, _ = plan(text, answers=kept)
        new = lt.lost_babies_files([text.encode("utf-8")], found, 1)[0].decode("utf-8")
        assert plan(new, answers=kept) == ([], []) and asks(new, answers=kept) == [], "carried out: nothing more"
        missing = new.replace(ZOE_LINE + "\r\n", "", 1)
        assert ZOE_LINE not in missing and missing.count("] Lost before birth 1\r\n") == 1
        assert asks(missing, answers=kept) == [], f"{answer}: the kept Yes is used, not asked"
        (p,), notes = plan(missing, answers=kept)
        assert p.describe().endswith(f"Death {number} gets its Nursing line (your answer)") and notes == []
        assert (p.line, p.lost, p.answer) == (True, False, answer)
        (again,) = asks(missing)
        # The narrowed question names its record as the question about every record did ("age 40 (another)"), so
        # an answer given there means the same record when the records narrow no more (Codex on #773).
        assert again.qid == q.qid and again.choices(None) == [answer, "Don't know (add nothing)"], "unanswered: asked"
        (p,), _ = plan(missing, answers={q.qid: again.choices(None)[0]})
        assert p.describe().endswith(f"Death {number} gets its Nursing line (your answer)"), "answered there"


def test_an_answer_to_a_narrowed_namesake_question_replays_onto_the_same_record():
    """Two age-40 namesake Death records; her Lost before birth record follows the second, which lacks its Nursing
    line, so she is asked about it alone. The answer given there is kept in the second record's words ("age 40
    (another)"), so when her Lost before birth record later goes missing, the kept answer adds it back to the second
    record, never to the first (Codex on #773)."""
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 40) + mother_death(2, ZOE, 40)
    (q,) = asks(text)
    kept = {q.qid: "Yes: her Death record, age 40 (another)"}
    found, _ = plan(text, answers=kept)
    new = lt.lost_babies_files([text.encode("utf-8")], found, 1)[0].decode("utf-8")
    missing = new.replace(ZOE_LINE + "\r\n", "", 1)
    (narrowed,) = asks(missing)
    answer = narrowed.choices(None)[0]
    assert answer == "Yes: her Death record, age 40 (another)"
    found, _ = plan(missing, answers={q.qid: answer})
    restored = lt.lost_babies_files([missing.encode("utf-8")], found, 1)[0].decode("utf-8")
    gone = re.sub(r"\[[^\]]*\] Lost before birth 1\r\n.*?\r\n\r\n", "", restored, count=1, flags=re.S)
    assert "] Lost before birth " not in gone and ZOE_LINE in gone
    (p,), notes = plan(gone, answers={q.qid: answer})
    assert (p.line, p.lost, p.answer) == (False, True, answer) and notes == []
    assert p.describe().endswith("a Lost before birth record goes after Death 2 (your answer)"), p.describe()


def test_only_the_family_in_the_save_counts():
    evict = "[2026-10-15 10:00:00] Evict Family 1\r\n  Family members: Zo\u00eb\r\n  Generation: 1\r\n\r\n"
    assert plan(mother_death(1, ZOE, 26) + evict, [dead(ZOE, 500, 2)]) == ([], [])


def test_check_and_repair_add_the_line_and_the_record_to_an_older_death(tmp_path):
    b = bytearray(family())
    villager(b, 5, ZOE, sex=1, head=6, body=6, age=520, active=0, health=0, cause=0)
    v = r.gs_to_file(r.GS_VILLAGERS) + 5 * r.VILLAGER_RECORD_SIZE
    struct.pack_into("<ii", b, v + 0xA8 + 0x24, 500, 2)            # the pregnancy field and the babies expected
    folder = make_folder(tmp_path, bytes(b))
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    before = log.read_bytes()
    result = lt.check(folder, 1)
    fix = next(f for f in result.repairs if f.id == lt.LOST_ID)
    assert fix.addition and fix.default and fix.found == 1
    assert row(result, lt.LOST_ID).text == "Add babies lost with their mother (never born): 1 decided"
    assert "1 mother(s) the save shows died expecting lack the babies lost with them in the log" in result.text
    lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW)
    after = log.read_bytes()
    line = ZOE_LINE.encode("utf-8") + b"\r\n"
    assert after.startswith(before.replace(b"  Cause of death: Disease\r\n  Head: 6", b"  Cause of death: Disease\r\n"
                                           + line + b"  Head: 6") + BACKFILLED_LOST.encode("utf-8"))
    assert after.count(b"Nursing: yes") == 1 and after.count(b"] Lost before birth ") == 1
    assert "  Done: " + fix.lines[0] in after.decode("utf-8"), "the Repaired record says what was added"
    again = lt.check(folder, 1)
    assert lt.LOST_ID not in [f.id for f in again.repairs]
    assert row(again, lt.LOST_ID).note == "no mother who died expecting is missing the babies lost with her."


def test_check_asks_about_a_mother_the_log_alone_shows(tmp_path):
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    result = lt.check(folder, 1)
    assert lt.LOST_ID not in [f.id for f in result.repairs]
    assert [q.qid for q in result.questions] == [QID]
    lost = row(result, lt.LOST_ID)
    assert lost.fix is None and lost.questions == 1
    assert lost.text == "Add babies lost with their mother (never born): 0 decided, 1 question(s) for you"
    assert f"{ASKED_26} Repair Saves & Logs asks you; nothing is added until you answer." in result.text
    assert "may have been expecting" not in result.text
    before = log.read_bytes()
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW)
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW,
                  answers={QID: "Don't know (add nothing)"})
    assert log.read_bytes() == before and not (folder / sb.BACKUPS_FOLDER).exists()


def test_repair_carries_out_yes_and_the_repaired_record_says_it_was_your_answer(tmp_path):
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    done = lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW, answers={QID: YES_26})
    text = log.read_bytes().decode("utf-8")
    assert text.count("Nursing: yes, 2 babies") == 1 and text.count("] Lost before birth 1\r\n") == 1
    assert "your answer in Repair Saves & Logs)\r\n" in text
    changed = (f"  Done: {ZOE} (head 6, body 6): died expecting 2 babies; Death 1 gets its Nursing line and a Lost "
               "before birth record after it (your answer)")
    assert "  What: Babies lost with their mother (never born)\r\n" + changed in text
    assert changed.strip().removeprefix("Done: ") in lt.describe(done), "the result and the Run Log say it too"
    again = lt.check(folder, 1)
    assert again.questions == [] and lt.LOST_ID not in [f.id for f in again.repairs]


def test_repair_carries_out_the_namesake_the_player_names(tmp_path):
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26) + mother_death(2, ZOE, 30))
    (q,) = lt.check(folder, 1).questions
    assert q.choices(None)[:2] == [YES_26, "Yes: her Death record, age 30"]
    done = lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW,
                     answers={q.qid: "Yes: her Death record, age 30"})
    text = log.read_bytes().decode("utf-8")
    assert text.count("Nursing: yes, 2 babies") == 1 and text.count("] Lost before birth 1\r\n") == 1
    death2 = text[text.index("] Death 2\r\n"):]
    assert "  Nursing: yes, 2 babies" in death2 and "] Lost before birth 1\r\n" in death2
    assert "Death 2 gets its Nursing line and a Lost before birth record after it (your answer)" in lt.describe(done)
    assert lt.check(folder, 1).questions == []


def test_a_kept_answer_is_not_asked_again_and_is_carried_out_as_given(tmp_path):
    """The Virtual Villagers patcher's hold_back: a question answered before is not asked; its kept answer is given to
    Repair as if the player had chosen it again (src/vv_answered_questions.py)."""
    import vf2_answered_questions as aq
    folder = make_folder(tmp_path, family())
    write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    asked = aq.log_questions(lt.check(folder, 1))
    assert [q.qid for q in asked] == [QID] and asked[0].options_en == [YES_26, "Don't know (add nothing)"]
    assert asked[0].default == "Don't know (add nothing)"
    assert aq.keep(folder, 1, "Testfamily", asked, {QID: "Don't know (add nothing)"}, now=NOW) == []
    assert [q.qid for q in lt.check(folder, 1).questions] == [QID], "\"Don't know\" is never kept"
    lines = aq.keep(folder, 1, "Testfamily", asked, {QID: YES_26}, now=NOW)
    assert lines == [f"Answered: {ASKED_26[:aq.SHORT]} -- {YES_26}"]
    result = lt.check(folder, 1)
    assert result.questions == [] and row(result, lt.LOST_ID).questions == 0
    fix = next(f for f in result.repairs if f.id == lt.LOST_ID)
    assert fix.found == 1 and fix.lines[0].endswith("(your answer)")


def test_a_kept_yes_cleared_while_another_mother_is_answered_yes_is_not_undone_by_the_check_after(tmp_path):
    """One mother's kept Yes cleared ("Don't know") and another's answered Yes in the same Repair: only the second is
    added, and the check read back after repairing uses the same answers, so the cleared kept Yes on disk is not taken
    for something still to add (which would put every file back; Codex on VF1 #315, the same here)."""
    import vf2_answered_questions as aq
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26)
                    + conception(2, "Ivy", 25, head=7, body=7) + mother_death(2, "Ivy", 26, head=7, body=7))
    asked = aq.log_questions(lt.check(folder, 1))
    ivy = next(q.qid for q in asked if q.qid != QID)
    assert QID in [q.qid for q in asked]
    aq.keep(folder, 1, "Testfamily", asked, {QID: YES_26}, now=NOW)
    assert [q.qid for q in lt.check(folder, 1).questions] == [ivy], "the kept Yes is used, not asked"
    lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW,
              answers={QID: "Don't know (add nothing)", ivy: YES_26})
    text = log.read_bytes().decode("utf-8")
    assert text.count("] Lost before birth ") == 1 and "] Lost before birth 1\r\n  Mother: Ivy\r\n" in text
    assert text.count("Nursing: yes, 2 babies") == 1 and "Nursing: yes" in text[text.index("] Death 2\r\n"):]


def test_a_death_with_its_nursing_line_but_no_lost_record_is_still_asked_and_answered():
    """Her Death record has its Nursing line but no Lost before birth record follows it: her Conception is still open,
    as the Virtual Villagers patcher's plan_lost reads it (only a Birth or a Lost before birth record closes it), so
    the log alone still asks, and a Yes adds only the record (Codex on #773)."""
    text = conception(1, ZOE, 25) + mother_death(1, ZOE, 26, extra=ZOE_LINE + "\r\n")
    assert [q.qid for q in asks(text)] == [QID]
    found, _ = plan(text, answers={QID: YES_26})
    assert [(p.line, p.lost, p.answer) for p in found] == [(False, True, YES_26)]
    assert plan(text + lost_record(1, ZOE), answers={QID: YES_26}) == ([], []), "never twice"
    assert asks(text + lost_record(1, ZOE)) == []


def test_a_kept_yes_is_carried_out_again_when_only_her_lost_record_is_missing(tmp_path):
    """A kept Yes carried out, then her Lost before birth record lost while her Death record keeps its Nursing line:
    the kept Yes adds the record again, unasked (Codex on #773)."""
    import vf2_answered_questions as aq
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    asked = aq.log_questions(lt.check(folder, 1))
    lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW, answers={QID: YES_26})
    aq.keep(folder, 1, "Testfamily", asked, {QID: YES_26}, now=NOW)
    text = log.read_bytes().decode("utf-8")
    start = text.index("[backfilled, no date] Lost before birth 1\r\n")
    log.write_bytes((text[:start] + text[text.index("\r\n\r\n", start) + 4:]).encode("utf-8"))
    after = log.read_bytes().decode("utf-8")
    assert "] Lost before birth " not in after and after.count(ZOE_LINE) == 1, "only her record is missing"
    result = lt.check(folder, 1)
    assert result.questions == [], "the kept Yes is used, not asked"
    fix = next(f for f in result.repairs if f.id == lt.LOST_ID)
    assert fix.found == 1 and fix.lines[0].endswith("; a Lost before birth record goes after Death 1 (your answer)")
    lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    assert text.count("] Lost before birth 1\r\n") == 1 and text.count(ZOE_LINE) == 1


def test_a_kept_yes_follows_her_name_given_back(tmp_path):
    """A Yes kept under her old name, then her name given back ("give the name back": her records renamed, and the
    rename kept as an alias entry beside the answers): the kept Yes is found through the alias, as the reconciliation
    finds its own (vf2_answered_questions.canon_qid), so it is carried out, not asked again (Codex on #773)."""
    import vf2_answered_questions as aq
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    asked = aq.log_questions(lt.check(folder, 1))
    aq.keep(folder, 1, "Testfamily", asked, {QID: YES_26}, now=NOW)
    aq.keep(folder, 1, "Testfamily", [], {}, now=NOW, renamed={(ZOE, 6, 6): "Zoey"})
    assert aq.aliases(folder, 1) == {(ZOE, 6, 6): ("Zoey", 6, 6)}
    log.write_bytes(log.read_bytes().decode("utf-8").replace(ZOE, "Zoey").encode("utf-8"))
    result = lt.check(folder, 1)
    assert result.questions == [], "the Yes kept under her old name is used, not asked again"
    fix = next(f for f in result.repairs if f.id == lt.LOST_ID)
    assert fix.found == 1 and fix.lines[0].startswith("Zoey (head 6, body 6)")
    assert fix.lines[0].endswith("(your answer)")
    lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    assert text.count("] Lost before birth 1\r\n  Mother: Zoey\r\n") == 1 and text.count("Nursing: yes, 2 babies") == 1
    assert lt.check(folder, 1).questions == []


def test_a_kept_yes_cleared_after_her_name_was_given_back_is_not_carried_out(tmp_path):
    """Her kept Yes sits under her old name and her name was given back; clearing it in Answered questions passes the
    clear ("Don't know") under the id it was kept under. The answers given in this Repair go through the same alias
    mapping as the kept ones and win over them, so the cleared Yes is not carried out (Codex on #773)."""
    import vf2_answered_questions as aq
    folder = make_folder(tmp_path, family())
    log = write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    asked = aq.log_questions(lt.check(folder, 1))
    aq.keep(folder, 1, "Testfamily", asked, {QID: YES_26}, now=NOW)
    aq.keep(folder, 1, "Testfamily", [], {}, now=NOW, renamed={(ZOE, 6, 6): "Zoey"})
    log.write_bytes(log.read_bytes().decode("utf-8").replace(ZOE, "Zoey").encode("utf-8"))
    cleared = {QID: "Don't know (add nothing)"}
    result = lt.check(folder, 1, answers=cleared)
    assert lt.LOST_ID not in [f.id for f in result.repairs], "the cleared Yes is not offered as a repair"
    assert len(result.questions) == 1, "she is asked again"
    before = log.read_bytes()
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(folder, 1, {lt.LOST_ID}, processes=Processes(), now=NOW, answers=cleared)
    assert log.read_bytes() == before


# ------------------------------------------------------------------ every kind is a row


def test_every_kind_has_a_row_with_a_note_when_it_has_nothing_to_do(tmp_path):
    folder = make_folder(tmp_path, lone_family())
    result = lt.check(folder, 1)
    assert [r.id for r in result.rows] == [k.id for k in lt.KINDS]
    assert [r.id for r in result.rows if r.fix is not None] == [r.id for r in result.repairs]
    empty = row(result, "reset_values")
    assert empty.fix is None and empty.text == "Reset values the game cannot hold: 0 found"
    assert empty.note == "every family member's values are within the game's ranges."


# ------------------------------------------------------------------ the window


@pytest.fixture
def app(tmp_path, folder, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    monkeypatch.setattr(tools.messagebox, "showinfo", lambda *a, **k: shown.append(("showinfo", a)))
    monkeypatch.setattr(tools.messagebox, "showerror", lambda *a, **k: shown.append(("showerror", a)))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    window = gui.VF2PatcherGUI(root)
    window._run_with_wait = lambda message, work, keep_open=False: work()
    window.shown = shown
    yield window
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def open_checklist(app, folder):
    import vf2_rename_family
    dialog = app.repair_saves_and_logs()
    info = next(i for i in vf2_rename_family.read_slots(folder) if i.slot == 1)
    return app._repair_logs(dialog, folder, info)


def texts(widget):
    return [str(w.cget("text")) for w in walk(widget) if w.winfo_class() in ("TLabel", "TCheckbutton", "TButton")]


def test_the_checklist_always_opens_and_shows_every_kind(app, folder):
    (folder / "Virtual Families 21.ldw").write_bytes(lone_family())
    checklist = open_checklist(app, folder)
    assert checklist is not None and not app.shown, "no \"nothing to repair\" box"
    # Every kind's row, and the numbering setting's own tick just before Number duplicate names (always
    # changeable: it is a setting, not a repair)
    rows = [kind_id for kind_id, _t in checklist._vf2_rows]
    assert rows.index("number_names_auto") + 1 == rows.index("number_names")
    assert [kind_id for kind_id in rows if kind_id != "number_names_auto"] == [k.id for k in lt.KINDS]
    assert [kind_id for kind_id, tick in checklist._vf2_rows if not tick.instate(["disabled"])] == \
        ["number_names_auto"]
    assert checklist._vf2_ticks == []
    shown = texts(checklist)
    assert "Reset values the game cannot hold: 0 found" in shown
    assert "Reset values the game cannot hold: every family member's values are within the game's ranges." in shown
    assert "Backups…" in shown and "Game speed…" in shown
    checklist._vf2_start()                  # nothing ticked: backed up, as the Virtual Villagers patcher's Repair
    assert app.shown[-1][0] == "showinfo" and app.shown[-1][1][1].startswith("Backup: ")


def test_found_rows_are_ticked_and_repaired(app, folder):
    log = write_log(folder, BIRTH)
    checklist = open_checklist(app, folder)
    ticked = [kind_id for kind_id, var in checklist._vf2_ticks if var.get()]
    assert ticked[-2:] == [lt.MISSING_DEATHS_ID, lt.REVIVE_ID]      # (the synthetic family's values are reset too)
    checklist._vf2_start()
    assert b"[backfilled, no date] Death 1\r\n" in log.read_bytes() and rv.sidecar_path(folder, 1).exists()
    assert app.shown[-1][0] == "showinfo" and "(before repair)" in app.shown[-1][1][1]


def test_a_long_preview_shows_eight_lines_and_the_whole_list_on_request(app, folder, monkeypatch):
    long = lt.Kind("long_one", "A long one", lambda ctx: lt.Repair("long_one", "A long one",
                                                                   [f"line {n}" for n in range(1, 13)]))
    monkeypatch.setattr(lt, "KINDS", lt.KINDS + (long,))
    checklist = open_checklist(app, folder)
    shown = texts(checklist)
    preview = next(t for t in shown if t.startswith("line 1\n"))
    assert preview.splitlines() == [f"line {n}" for n in range(1, 9)] + ["... and 4 more"]
    assert "Show the list…" in shown
    listing = checklist._vf2_lists["long_one"]()
    assert listing._vf2_text.get("1.0", "end").split() == " ".join(f"line {n}" for n in range(1, 13)).split()
    listing._vf2_close()


def test_backups_and_game_speed_open_the_existing_windows(app, folder, monkeypatch):
    import vf2_backup_details_window as bdw
    opened = []
    monkeypatch.setattr(bdw, "show_backup_details", lambda *a, **k: opened.append(a))
    checklist = open_checklist(app, folder)
    checklist._vf2_backups()
    assert opened and opened[0][0] is checklist and opened[0][2] == folder
    speed = checklist._vf2_speed()
    assert speed.title() == "Game Speed"
    assert speed._vf2_slot_list.curselection() == (0,) and speed._vf2_slot_list.get(0).startswith("Save 1")
    speed.destroy()

def test_choose_on_the_give_last_names_row_opens_the_last_names_window_at_this_family(app, folder):
    """The Virtual Villagers patcher's "Give villagers last names" row has Choose..., which opens its last names
    window: here it opens the Last Names window, at this save folder and family."""
    checklist = open_checklist(app, folder)
    tick = dict(checklist._vf2_rows)["tree_last_names"]
    assert "Choose…" in texts(tick.master)
    names = checklist._vf2_choose_names()
    assert names.title() == "Last Names"
    assert names._vf2_folder_var.get() == folder.name
    lists = [w for w in walk(names) if w.winfo_class() == 'Listbox']
    assert lists[0].curselection() == (0,) and lists[0].get(0).startswith("Save 1")
    names.destroy()


# ------------------------------------------------------------------ the window asks about babies lost with their mother


def lost_checklist(app, folder):
    """The checklist of a family whose log alone hints that Zoe's babies were lost with her; only that row ticked."""
    (folder / "Virtual Families 21.ldw").write_bytes(lone_family())
    write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    checklist = open_checklist(app, folder)
    for kind_id, var in checklist._vf2_ticks:
        var.set(kind_id == lt.LOST_ID)
    return checklist


def test_the_window_asks_like_vv_and_yes_adds_the_babies_and_keeps_the_answer(app, folder):
    import vf2_answered_questions as aq
    checklist = lost_checklist(app, folder)
    tick = dict(checklist._vf2_rows)[lt.LOST_ID]
    assert not tick.instate(["disabled"]), "a row with a question for you is ticked, as VV's is"
    assert str(tick.cget("text")) == "Add babies lost with their mother (never born): 0 decided, 1 question(s) for you"
    assert QID in [q.qid for q in checklist._vf2_asked]
    assert checklist._vf2_answers[QID] == "Don't know (add nothing)"
    window = checklist._vf2_answer_questions()
    question, var = window._vf2_choices[QID]
    assert var.get() == "Don't know (add nothing)"
    assert f"Babies lost with their mother (never born): {ASKED_26}" in texts(window), "VV's kind label, then its words"
    var.set(question.options[0])
    window._vf2_keep()
    checklist._vf2_start()
    text = log_path(folder).read_bytes().decode("utf-8")
    assert text.count("] Lost before birth 1\r\n") == 1 and ZOE_LINE in text
    assert "  Done: " + f"{ZOE} (head 6, body 6): died expecting 2 babies; Death 1 gets its Nursing line and a " \
        "Lost before birth record after it (your answer)" in text
    assert aq.answered(folder, 1) == {QID: YES_26}
    log = app.log_text.get("1.0", "end")
    assert "(your answer)" in log and f"  Answered: {ASKED_26[:aq.SHORT]} -- {YES_26}" in log
    assert "your answers about babies lost with their mother, kept in Virtual Families 2 Patcher" in log
    assert app.shown[-1][0] == "showinfo" and "(your answer)" in app.shown[-1][1][1]
    again = open_checklist(app, folder)
    assert QID not in [q.qid for q in again._vf2_asked], "a kept answer is not asked again"
    assert dict(again._vf2_rows)[lt.LOST_ID].instate(["disabled"])


def test_the_window_dont_know_adds_nothing_keeps_nothing_and_asks_again(app, folder):
    import vf2_answered_questions as aq
    checklist = lost_checklist(app, folder)
    before = log_path(folder).read_bytes()
    checklist._vf2_start()
    # A Repair always runs and backs up first (#762, as the Virtual Villagers patcher's); it adds and keeps nothing.
    assert app.shown[-1][0] == "showinfo" and app.shown[-1][1][1].startswith("Backup: ")
    assert log_path(folder).read_bytes() == before and not aq.path(folder, 1).exists()
    assert (folder / sb.BACKUPS_FOLDER).is_dir(), "backed up first, as the Virtual Villagers patcher's Repair"
    assert QID in [q.qid for q in open_checklist(app, folder)._vf2_asked]


def test_the_window_unticked_row_leaves_its_answer_unused_and_unkept(app, folder):
    import vf2_answered_questions as aq
    checklist = lost_checklist(app, folder)
    checklist._vf2_answers[QID] = YES_26
    for _kind_id, var in checklist._vf2_ticks:
        var.set(False)
    before = log_path(folder).read_bytes()
    checklist._vf2_start()
    # A Repair always runs and backs up first (#762); the unticked row's answer is neither carried out nor kept.
    assert app.shown[-1][0] == "showinfo" and app.shown[-1][1][1].startswith("Backup: ")
    assert log_path(folder).read_bytes() == before and not aq.path(folder, 1).exists()


def test_the_window_unticked_rows_answer_is_not_kept_with_the_reconciliations(app, folder):
    """The row unticked and a reconciliation question answered too: only the reconciliation's answer is kept; the
    row's Yes is neither carried out nor kept, so it is asked again (Codex on #773)."""
    import vf2_answered_questions as aq
    checklist = lost_checklist(app, folder)
    others = [q for q in checklist._vf2_asked if q.qid != QID]
    assert others, "a reconciliation question to answer as well"
    checklist._vf2_answers[QID] = YES_26
    checklist._vf2_answers[others[0].qid] = others[0].options_en[0]
    for _kind_id, var in checklist._vf2_ticks:
        var.set(False)
    checklist._vf2_start()
    assert app.shown[-1][0] == "showinfo"
    assert "] Lost before birth 1\r\n" not in log_path(folder).read_bytes().decode("utf-8")
    assert aq.answered(folder, 1) == {others[0].qid: others[0].options_en[0]}
    assert QID in [q.qid for q in open_checklist(app, folder)._vf2_asked]


def test_the_window_a_kept_yes_cleared_in_answered_questions_adds_nothing(app, folder):
    """A kept Yes whose babies are missing from the log again: the row offers to add them with it. Cleared in Answered
    questions, Repair carries out the clear, not the kept Yes: nothing is added and the question is asked again (Codex
    on #773)."""
    import vf2_answered_questions as aq
    (folder / "Virtual Families 21.ldw").write_bytes(lone_family())
    write_log(folder, BIRTH + conception(1, ZOE, 25) + mother_death(1, ZOE, 26))
    options = [YES_26, "Don't know (add nothing)"]
    aq.keep(folder, 1, None, [aq.Question(QID, ASKED_26, options, ASKED_26, options)], {QID: YES_26}, now=NOW)
    checklist = open_checklist(app, folder)
    assert QID not in [q.qid for q in checklist._vf2_asked], "the kept Yes is used, not asked"
    for kind_id, var in checklist._vf2_ticks:
        var.set(kind_id == lt.LOST_ID)
    assert any(kind_id == lt.LOST_ID and var.get() for kind_id, var in checklist._vf2_ticks)
    before = log_path(folder).read_bytes()
    answered = checklist._vf2_answered_list()
    assert QID in answered._vf2_clears
    answered._vf2_clears[QID].set(True)
    answered._vf2_keep()
    checklist._vf2_start()
    assert app.shown[-1][0] == "showinfo", app.shown[-1]
    after = log_path(folder).read_bytes()
    assert after.startswith(before)
    added = after[len(before):].decode("utf-8")
    assert "Lost before birth" not in added and "Nursing:" not in added, "the cleared Yes added nothing"
    # Only the answers' Repaired record, which writes every answer kept, changed or cleared (the owner's Q59).
    assert "Repaired" in added and "Answer cleared (asked again): " in added
    assert (folder / sb.BACKUPS_FOLDER).is_dir(), "nothing was repaired, but Repair always backs up first (#762)"
    assert QID not in aq.answered(folder, 1)
    assert "Answer cleared (asked again): " in app.log_text.get("1.0", "end")
    assert QID in [q.qid for q in open_checklist(app, folder)._vf2_asked]


def test_the_window_a_yes_kept_in_a_repair_that_renamed_her_follows_her_new_name(app, folder, monkeypatch):
    """A Yes answered in the same Repair as a ticked rename (Give last names to everyone in the family tree...) that
    gives her a new name: her answer is kept under the question it was asked as, so the rename is kept beside it as an
    alias entry, as "give the name back" keeps its own; the kept Yes is then found under her new name, not asked again
    (Codex on #773)."""
    import vf2_answered_questions as aq
    new = f"{ZOE} Watchford"
    real = lt.repair

    def repair(where, slot, ids, **kwargs):
        # The real repair carries out her Yes; then the rename the ticked last names make (her records in the log, and
        # the rename in what Repair returns, as vf2_log_tools._kind_tree_last_names gives it).
        done = real(where, slot, ids, **kwargs)
        log = log_path(where)
        log.write_bytes(log.read_bytes().decode("utf-8").replace(ZOE, new).encode("utf-8"))
        done.done.append(lt.Repair("tree_last_names", "Give last names", [f"{ZOE} -> {new}"],
                                   renamed=[(ZOE, new, 26, "Female", 6, 6)]))
        return done

    checklist = lost_checklist(app, folder)
    checklist._vf2_answers[QID] = YES_26
    monkeypatch.setattr(lt, "repair", repair)
    checklist._vf2_start()
    assert app.shown[-1][0] == "showinfo", app.shown[-1]
    assert aq.answered(folder, 1) == {QID: YES_26}
    assert aq.aliases(folder, 1) == {(ZOE, 6, 6): (new, 6, 6)}, "the rename this Repair made is kept beside the Yes"
    # Her Lost before birth record lost again, her Death record keeping its Nursing line: the kept Yes adds it back.
    log = log_path(folder)
    text = log.read_bytes().decode("utf-8")
    start = text.index("[backfilled, no date] Lost before birth 1\r\n")
    log.write_bytes((text[:start] + text[text.index("\r\n\r\n", start) + 4:]).encode("utf-8"))
    result = lt.check(folder, 1)
    assert result.questions == [], "the Yes kept in the Repair that renamed her is used, not asked again"
    fix = next(f for f in result.repairs if f.id == lt.LOST_ID)
    assert fix.found == 1 and fix.lines[0].startswith(f"{new} (head 6, body 6)")
    assert fix.lines[0].endswith("(your answer)")


def test_a_single_death_is_asked_about_when_only_one_of_two_dead_namesakes_was_expecting():
    """The save holds two dead of one name and look, one expecting and one not; the log has one Death record and no
    Conception: whose it is cannot be told, so nothing is added unasked."""
    both = [dead(ZOE, 500, 2), dead(ZOE, 0, 0)]
    for villagers in (both, both[::-1]):
        text = mother_death(1, ZOE, 26)
        assert plan(text, villagers) == ([], [])
        (q,) = asks(text, villagers)
        assert q.choices(None) == [YES_26, "Don't know (add nothing)"] and NAMESAKES in q.question(None)
        (p,), _notes = plan(text, villagers, {q.qid: YES_26})
        assert p.line and p.lost and p.answer == YES_26
        new = lt.lost_babies_files([text.encode("utf-8")], [p], 1)[0].decode("utf-8")
        assert plan(new, villagers) == ([], []) and asks(new, villagers) == [], "never asked again"
        # her Conception in the log leads to that Death record: it is hers
        (p,), _notes = plan(conception(1, ZOE, 25) + text, villagers)
        assert p.answer is None and asks(conception(1, ZOE, 25) + text, villagers) == []


def test_a_rename_carries_a_mothers_conception_over():
    def rename(when, old=ZOE, new="Beth"):
        return (f"[{when}] Renamed 1\r\n  Old name: {old}\r\n  New name: {new}\r\n  Age: 25\r\n  Sex: Female\r\n"
                "  Head: 6\r\n  Body: 6\r\n  Generation: 1\r\n\r\n")
    text = conception(1, ZOE, 25) + rename("2026-10-02 10:00:00") + mother_death(1, "Beth", 26)
    (q,) = asks(text)
    assert q.name == "Beth" and q.babies == 2 and q.father == ("Bob", "2", "2")
    (p,), _notes = plan(text, [dead("Beth", 500, 2)])
    assert p.father == ("Bob", "2", "2")
    # one recorded afterwards does not say when it was
    assert asks(conception(1, ZOE, 25) + rename("backfilled, no date") + mother_death(1, "Beth", 26)) == []
