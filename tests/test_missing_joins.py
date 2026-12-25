"""Birth, Arrived and Marriage records of family members with none written (src/vf2_missing_joins.py, Repair Saves &
Logs): what the save proves is added as recorded afterwards; what it does not say is listed, never guessed; and every
reader of the log takes the records for what they are. Synthetic saves and logs in tmp_path only."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_family_history as history  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_missing_joins as joins  # noqa: E402
import vf2_names as names  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_repair_backfills import NOW, Processes, row, write_log  # noqa: E402
from test_revive import blank_save, peep, put_str, villager  # noqa: E402

START = ("[2021-01-01 09:00:00] Generation 1\r\n  Name: Ann\r\n  Age: 20\r\n  Sex: Female\r\n  Head: 43\r\n  Body: 3\r\n"
         "  How: Founder (adopted and started the family)\r\n  Generation: 1\r\n\r\n")
BIRTH = ("[2021-01-01 10:00:00] Birth 1\r\n  Child: Dee\r\n    Sex: Female\r\n    Head: 13\r\n    Body: 14\r\n"
         "  Mother: Ann\r\n    Head: 43\r\n    Body: 3\r\n  Father: Bob\r\n    Head: 12\r\n    Body: 19\r\n"
         "  Born as: Single birth\r\n  Generation: 1\r\n\r\n")
NOBODY = ("", 0, 0, 0, -1, 0, -1)
# (name, sex, head, body, slot, present, heir index)
ANN, BOB = ("Ann", 1, 43, 3, 0, 1, -1), ("Bob", 0, 12, 19, 1, 1, -1)


def seat(b, g, place, who):
    name, sex, head, body, slot, present, heir = who
    peep(b, g, place, name, sex=sex, head=head, body=body, slot=slot, present=present)
    at = r.gs_to_file(r.GS_FAMILY_TREE) + 4 + g * r.FAMILY_RECORD_SIZE + ((0x04, 0xDC)[place] if place < 2 else
                                                                          0x1B8 + (place - 2) * r.PEEP_RECORD_SIZE)
    struct.pack_into("<i", b, at + 0x2C, heir)


def make(root, kids, couple=(ANN, BOB), records=None, bob_dead=False):
    """Slot 1: Ann, Bob and ``kids`` ((name, sex, head, body, their record's father, mother) each at home); ``records``:
    ((couple, children) of each generation) in place of the one."""
    folder = root / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    folder.mkdir(parents=True)
    b = blank_save()
    villager(b, 0, "Ann", sex=1, head=43, body=3)
    villager(b, 1, "Bob", head=12, body=19, active=int(not bob_dead), health=0 if bob_dead else 90)
    for k, (name, sex, head, body, father, mother) in enumerate(kids, 2):
        villager(b, k, name, sex=sex, age=200, head=head, body=body)
        bio = r.gs_to_file(r.GS_VILLAGERS) + k * r.VILLAGER_RECORD_SIZE + 8
        for off, text in ((0x34, father), (0x4E, mother)):
            b[bio + off:bio + off + 25] = bytes(25)
            put_str(b, bio + off, text, 25)
        struct.pack_into("<4i", b, bio + 0x68, 11, 12, 13, 14)
    children = [(k[0], *k[1:4], n, 1, 0) for n, k in enumerate(kids, 2)]
    for g, (parents, born) in enumerate(records or [(couple, children)]):
        for place, who in enumerate((*parents, *born)):
            if who[0]:
                seat(b, g, place, who)
    (folder / "Virtual Families 21.ldw").write_bytes(bytes(b))
    return folder


def fix(folder):
    return next((x for x in lt.check(folder, 1).repairs if x.id == lt.MISSING_JOINS_ID), None)


def repair(folder):
    lt.repair(folder, 1, {lt.MISSING_JOINS_ID}, processes=Processes(), now=NOW)


KIDS = [("Dee", 1, 13, 14, "Joey", "Ann"), ("Eli", 0, 5, 6, "", ""), ("Fay", 1, 7, 8, "", "")]


def test_births_adoptions_and_a_marriage_are_added(tmp_path):
    folder = make(tmp_path, KIDS)
    log = write_log(folder, START)
    before = log.read_bytes()
    result = lt.check(folder, 1)
    assert row(result, lt.MISSING_JOINS_ID).text == ("Add birth, arrival and marriage records of family members with none "
                                                     "written: 4 decided")
    assert "4 family member(s) have no record of how they joined (the Family History log patch was off then)" in result.text
    repair(folder)
    after = log.read_bytes()
    assert after.startswith(before), "nothing already written is changed"
    added = after[len(before):].decode("utf-8").split("[2026-12-08 12:00:00] Repaired 1")[0]
    assert added == (
        "[backfilled, no date] Marriage 1\r\n"
        "  Family member: Ann\r\n    Sex: Female\r\n    Head: 43\r\n    Body: 3\r\n"
        "  Married: Bob\r\n    Sex: Male\r\n    Head: 12\r\n    Body: 19\r\n  Generation: 1\r\n"
        "  Note: Recorded afterwards (from the save's Family Tree: no date, ages or earlier spouses)\r\n\r\n"
        "[backfilled, no date] Birth 1\r\n"
        "  Child: Dee\r\n    Sex: Female\r\n    Head: 13\r\n    Body: 14\r\n"
        "  Mother: Ann\r\n    Head: 13\r\n    Body: 14\r\n  Father: (unknown)\r\n  Generation: 1\r\n"
        "  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date, father, twins "
        "or triplets)\r\n\r\n"
        "[backfilled, no date] Arrived 1\r\n"
        "  Name: Eli\r\n  Sex: Male\r\n  Head: 5\r\n  Body: 6\r\n  How: Adopted\r\n  Family role: Child\r\n"
        "  Generation: 1\r\n"
        "  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date or age)\r\n\r\n"
        "[backfilled, no date] Arrived 2\r\n"
        "  Name: Fay\r\n  Sex: Female\r\n  Head: 7\r\n  Body: 8\r\n  How: Adopted\r\n  Family role: Child\r\n  Generation: 1\r\n"
        "  Note: Recorded afterwards (from the save: the child's own record and the Family Tree; no date or age)\r\n\r\n")
    again = lt.check(folder, 1)
    assert fix(folder) is None and again.wrong == result.wrong, "never twice"
    assert "every family member has a record of how they joined." in again.text


def test_the_numbers_go_on_and_only_who_has_none_gets_one(tmp_path):
    folder = make(tmp_path, KIDS)
    log = write_log(folder, START + BIRTH.replace("Birth 1", "Birth 6"))           # Dee's birth is written
    assert [j.split(" (")[0] for j in fix(folder).lines] == ["Bob", "Eli", "Fay"]
    log.write_bytes(log.read_bytes().replace(b"Child: Dee", b"Child: Zed").replace(b"Head: 13", b"Head: 99"))
    repair(folder)
    assert b"[backfilled, no date] Birth 7\r\n  Child: Dee\r\n" in log.read_bytes()


def test_the_family_tree_backfill_and_an_heirs_generation_record_count(tmp_path):
    folder = make(tmp_path, KIDS)
    write_log(folder, "[backfilled, no date] Family Tree 1\r\n  Parent: Ann\r\n    Head: 43\r\n  Parent (married in): "
                      "Bob\r\n    Head: 12\r\n  Child: Dee\r\n    Head: 13\r\n  Child: Eli\r\n    Head: 5\r\n  Child: Fay\r\n"
                      "    Head: 7\r\n  Generation: 1\r\n\r\n")
    assert fix(folder) is None


def test_what_the_save_does_not_say_is_listed_and_never_guessed(tmp_path):
    # Cal died and his own record is gone; Dee is an earlier generation's child who never inherited and has moved away.
    # Gus's own record still says whose child he is.
    records = [((ANN, BOB), [("Gus", 0, 9, 9, 2, 1, 0), ("Dee", 1, 13, 14, 9, 1, 0)]),
               ((("Gus", 0, 9, 9, 2, 1, 0), ("Hope", 1, 4, 4, 3, 1, -1)), [("Cal", 0, 11, 12, -1, 1, 0)])]
    folder = make(tmp_path, [("Gus", 0, 9, 9, "Joey", "Ann"), ("Hope", 1, 4, 4, "", "")], records=records)
    write_log(folder, START)
    result = lt.check(folder, 1)
    assert [line.split(" (")[0] for line in fix(folder).lines] == ["Bob", "Gus", "Hope"]
    assert ("2 family member(s) have no record of how they joined, and the save does not say whether they were born, "
            "adopted or married in, so nothing is added: Dee, Cal.") in result.text


def test_namesakes_and_changed_names_are_never_guessed(tmp_path):
    twins = [("Dee", 1, 13, 14, "Joey", "Ann"), ("Dee", 1, 13, 20, "Joey", "Ann")]
    folder = make(tmp_path / "a", twins)
    log = write_log(folder, START + BIRTH)
    assert "which of these names has no record of how they joined cannot be told" in lt.check(folder, 1).text
    assert [x.split(" (")[0] for x in fix(folder).lines] == ["Bob"]
    log.write_bytes(log.read_bytes() + BIRTH.replace("Birth 1", "Birth 2").encode())
    assert "cannot be told" not in lt.check(folder, 1).text, "two births, two people"
    # one of two namesakes with another head: she is the one without a record
    folder = make(tmp_path / "b", [twins[0], ("Dee", 1, 30, 2, "Joey", "Ann")])
    write_log(folder, START + BIRTH)
    assert [x.split(":")[0] for x in fix(folder).lines] == ["Bob (head 12, body 19)", "Dee (head 30, body 2)"]
    # the log has a birth of that look under a name nobody has now
    folder = make(tmp_path / "c", [("Zoe", 1, 13, 14, "Joey", "Ann")])
    log = write_log(folder, START + BIRTH)
    assert [x.split(" (")[0] for x in fix(folder).lines] == ["Bob"]
    assert "nothing is added: Zoe." in lt.check(folder, 1).text
    # ... which a Renamed record says is her
    log.write_bytes(log.read_bytes() + b"[2021-02-01 10:00:00] Renamed 1\r\n  Old name: Dee\r\n  New name: Zoe\r\n\r\n")
    assert "nothing is added" not in lt.check(folder, 1).text and len(fix(folder).lines) == 1


def test_a_spouse_moved_into_the_founders_place_is_listed(tmp_path):
    moved = ("Bob", 0, 12, 19, 1, 1, 0)
    folder = make(tmp_path, [], couple=(moved, (*moved[:5], 0, 0)))
    write_log(folder, START)
    assert fix(folder) is None and "nothing is added: Bob." in lt.check(folder, 1).text


def test_the_dead_get_both_records_in_one_repair(tmp_path):
    folder = make(tmp_path, [KIDS[0]], couple=(ANN, ("Bob", 0, 12, 19, -1, 1, -1)), bob_dead=True)
    log = write_log(folder, START + BIRTH)
    lt.repair(folder, 1, {lt.MISSING_JOINS_ID, lt.MISSING_DEATHS_ID}, processes=Processes(), now=NOW)
    text = log.read_bytes().decode("utf-8")
    assert text.index("[backfilled, no date] Marriage 1") < text.index("[backfilled, no date] Death 1")


def test_no_log_and_an_evicted_familys_records(tmp_path):
    folder = make(tmp_path, KIDS)
    assert row(lt.check(folder, 1), lt.MISSING_JOINS_ID).note == "there is no Family History log to add them to."
    write_log(folder, START + BIRTH + "[2021-05-01 06:00:00] Evict Family 1\r\n  Family members: Dee\r\n\r\n" + START)
    assert len(fix(folder).lines) == 4


def test_the_tree_and_the_other_readers_take_the_records_for_what_they_are(tmp_path):
    folder = make(tmp_path, KIDS)
    write_log(folder, START)
    before = {p.name: p for p in gen.load_village(folder, slot=1).people.values()}
    repair(folder)
    after = {p.name: p for p in gen.load_village(folder, slot=1).people.values()}
    for name in ("Dee", "Eli", "Fay"):
        assert (after[name].father, after[name].mother) == (before[name].father, before[name].mother), name
        assert after[name].unknowns == before[name].unknowns, name
        assert (after[name].how, after[name].event) == (before[name].how, before[name].event), name
        assert after[name].litter is None
    assert after["Bob"].spouse_number is None, "an earlier marriage could have gone unrecorded"
    kept = history.read(folder, 1)
    assert [b.size for b in kept.births] == [1] and kept.births[0].backfilled


def test_a_random_event_before_the_records_did_not_bring_them(tmp_path):
    folder = make(tmp_path, KIDS)
    write_log(folder, START + "[2021-03-01 10:00:00] Random Event 1\r\n  Popup Event: The Stranger\r\n  Choice: A\r\n"
                              "  Generation: 1\r\n\r\n")
    repair(folder)
    eli = next(p for p in gen.load_village(folder, slot=1).people.values() if p.name == "Eli")
    assert "Stranger" not in f"{eli.event} {eli.event_title}"


def test_a_spouse_and_a_child_of_one_name_are_told_apart(tmp_path):
    """Codex, on this change: the Marriage record added afterwards made a third person in the family tree."""
    folder = make(tmp_path, [("Bob", 0, 30, 2, "Joey", "Ann")])
    write_log(folder, START)
    before = {p.seat for p in gen.load_village(folder, slot=1).people.values()}
    assert [x.split(")")[0] for x in fix(folder).lines] == ["Bob (head 12, body 19", "Bob (head 30, body 2"]
    repair(folder)
    people = gen.load_village(folder, slot=1).people.values()
    assert {p.seat for p in people} == before
    assert next(p for p in people if p.head == 12).partner is not None and fix(folder) is None


def test_an_heir_in_two_generations_of_the_family_tree_record_is_one_person(tmp_path):
    """Codex, on this change: counted twice, he hid a later child of his name with no birth record."""
    gus = ("Gus", 0, 9, 9, 2, 1, 0)
    records = [((ANN, BOB), [gus]), ((gus, ("Hope", 1, 4, 4, 3, 1, -1)), [("Gus", 0, 20, 21, 4, 1, 0)])]
    folder = make(tmp_path, [("Gus", 0, 9, 9, "Joey", "Ann"), ("Hope", 1, 4, 4, "", ""), ("Gus", 0, 20, 21, "Joey", "Hope")],
                  records=records)
    write_log(folder, "[backfilled, no date] Family Tree 1\r\n  Parent: Ann\r\n    Head: 43\r\n  Parent (married in): "
                      "Bob\r\n    Head: 12\r\n  Child: Gus\r\n    Head: 9\r\n  Generation: 1\r\n\r\n"
                      "[backfilled, no date] Family Tree 2\r\n  Parent: Gus\r\n    Head: 9\r\n  Parent (married in): "
                      "Hope\r\n    Head: 4\r\n  Generation: 2\r\n\r\n")
    assert [x.split(":")[0] for x in fix(folder).lines] == ["Gus (head 20, body 21)"]


RENAMED = ("[2021-02-01 10:00:00] Renamed 1\r\n  Old name: Dee\r\n  New name: Zoe\r\n  Age: 5\r\n  Sex: Female\r\n"
           "  Head: {head}\r\n  Body: 14\r\n\r\n")


def named_lines(folder):
    found = fix(folder)
    return [x.split(")")[0] + ")" for x in found.lines] if found else []


def test_a_record_is_only_ever_one_persons(tmp_path):
    """Codex, on this change: a record counted for two people hid someone who had none."""
    bob = "Bob (head 12, body 19)"
    # Dee, renamed Zoe; then a younger Dee: the logged birth is Zoe's alone
    folder = make(tmp_path / "a", [("Zoe", 1, 13, 14, "Joey", "Ann"), ("Dee", 1, 30, 2, "Joey", "Ann")])
    write_log(folder, START + BIRTH + RENAMED.format(head=13))
    assert named_lines(folder) == [bob, "Dee (head 30, body 2)"]
    # a boy and a girl named Dee, and the girl renamed: the boy's birth stays his
    boy = BIRTH.replace("Sex: Female\r\n    Head: 13", "Sex: Male\r\n    Head: 13")
    folder = make(tmp_path / "b", [("Dee", 0, 13, 14, "Joey", "Ann"), ("Zoe", 1, 30, 14, "Joey", "Ann")])
    write_log(folder, START + boy + RENAMED.format(head=30))
    assert named_lines(folder) == [bob, "Zoe (head 30, body 14)"]
    # an earlier spouse of the same name whose marriage was logged: whose the record is cannot be told
    folder = make(tmp_path / "c", [])
    write_log(folder, START + "[2021-01-01 09:30:00] Marriage 1\r\n  Family member: Ann\r\n    Sex: Female\r\n"
                              "  Married: Bob\r\n    Sex: Male\r\n    Head: 30\r\n    Body: 5\r\n  Generation: 1\r\n\r\n")
    assert named_lines(folder) == [] and "so nothing is added: Bob." in lt.check(folder, 1).text


def test_a_mother_renamed_since_is_written_by_her_name_now(tmp_path):
    """Codex, on this change: her former name, now a younger child's, made that child the mother in the family tree."""
    folder = make(tmp_path, [("Dee", 1, 13, 14, "Joey", "Ada"), ("Ada", 1, 30, 2, "Joey", "Ann")])
    log = write_log(folder, START.replace("Name: Ann", "Name: Ada")
                    + "[2021-02-01 10:00:00] Renamed 1\r\n  Old name: Ada\r\n  New name: Ann\r\n  Sex: Female\r\n"
                      "  Head: 43\r\n  Body: 3\r\n\r\n")
    mothers = lambda: {p.name: p.mother for p in gen.load_village(folder, slot=1).people.values()}  # noqa: E731
    before = mothers()
    repair(folder)
    assert mothers() == before
    assert b"Mother: Ada" not in log.read_bytes().split(b"[backfilled", 1)[1]


def test_a_child_of_an_earlier_spouse_keeps_their_own_mother(tmp_path):
    """Codex, on this change: the Family Tree's parent is the spouse now, not always the mother."""
    folder = make(tmp_path / "a", [("Dee", 1, 13, 14, "Joey", "Eve")])
    log = write_log(folder, START)
    repair(folder)
    assert b"Mother: Eve\r\n" in log.read_bytes() and b"Mother: Ann" not in log.read_bytes()
    # Eve's name is a younger child's now, and no Renamed record says who she became: not told, so not added
    folder = make(tmp_path / "b", [("Dee", 1, 13, 14, "Joey", "Eve"), ("Eve", 1, 30, 2, "Joey", "Ann")])
    write_log(folder, START)
    assert [x.split(" (")[0] for x in fix(folder).lines] == ["Bob", "Eve"]
    assert "so nothing is added: Dee." in lt.check(folder, 1).text
    # Eve was renamed, but not to the parent the Family Tree has
    folder = make(tmp_path / "c", [("Dee", 1, 13, 14, "Joey", "Eve")])
    write_log(folder, START + "[2021-02-01 10:00:00] Renamed 1\r\n  Old name: Eve\r\n  New name: Ida\r\n  Sex: Female\r\n\r\n")
    assert [x.split(" (")[0] for x in fix(folder).lines] == ["Bob"]


def test_an_earlier_spouse_of_the_same_name_is_never_the_one_now(tmp_path):
    """Codex, on this change: with a child of that name too, an earlier Bob's divorce ended the marriage of today's."""
    folder = make(tmp_path, [("Bob", 0, 30, 14, "Joey", "Ann")])
    who = "  Family member: Ann\r\n    Sex: Female\r\n  {}: Bob\r\n    Sex: Male\r\n    Head: 50\r\n  Generation: 1\r\n\r\n"
    write_log(folder, START + "[2021-01-02 10:00:00] Marriage 1\r\n" + who.format("Married")
              + "[2021-01-03 10:00:00] Divorce 1\r\n" + who.format("Divorced"))
    village = gen.load_village(folder, slot=1)
    now = next(p for p in village.people.values() if p.seat == "g1.p2")
    assert now.alive and not now.divorced
    assert [p.alive for p in village.people.values() if p.name == "Bob" and p.divorced] == [False]


def test_an_adoption_recorded_afterwards_leaves_a_revival_as_it_is(tmp_path):
    """Codex, on this change: the undated record, written after a dated Revived one, took its place."""
    folder = make(tmp_path, [("Cid", 0, 21, 22, "", "")])
    name = "Arrived 1\r\n  Name: Cid\r\n  Sex: Male\r\n  Head: 21\r\n  Body: 22\r\n"
    write_log(folder, START + "[2021-01-02 10:00:00] " + name + "  How: Revived (Revive a Family Member)\r\n\r\n"
              + "[backfilled 2021-02-02 10:00:00] " + name + "  How: Adopted\r\n\r\n")
    cid = next(p for p in gen.load_village(folder, slot=1).people.values() if p.name == "Cid")
    assert cid.how == cid.event == "Revived (Revive a Family Member)"


def test_a_second_record_of_one_person_never_hides_a_namesakes(tmp_path):
    """Codex, on this change: a revival counted as a second person's record. So did the Family Tree record's child."""
    kids = [("Dee", 1, 13, 14, "Joey", "Ann"), ("Dee", 1, 13, 20, "Joey", "Ann")]
    revived = ("[2021-01-02 10:00:00] Arrived 1\r\n  Name: Dee\r\n  Sex: Female\r\n  Head: 13\r\n  Body: 14\r\n"
               "  How: Revived (Revive a Family Member)\r\n\r\n")
    tree = ("[backfilled 2021-01-02 10:00:00] Family Tree 1\r\n  Child: Dee\r\n    Sex: Female\r\n    Head: 13\r\n"
            "    Body: 14\r\n  Generation: 1\r\n\r\n")
    for n, more in enumerate(("", revived, tree)):
        folder = make(tmp_path / str(n), kids)
        write_log(folder, START + BIRTH + more)
        assert "so nothing is added: Dee." in lt.check(folder, 1).text, more


def test_a_record_with_a_names_short_form_is_theirs(tmp_path):
    """Codex, on this change: an older log gives the short form the save keeps, so with new looks a second Birth came."""
    whole = "Alexandria Bartholomew-Montgomery"
    short, entry = names.Book(tmp_path).store(1, whole, names.MEMBER_ROOM)
    assert short != whole
    folder = make(tmp_path, [(short, 1, 13, 20, "Joey", "Ann")])
    book = names.Book(folder)
    book.add(1, entry)
    book.write_slot(1)
    log = write_log(folder, START + BIRTH.replace("Child: Dee", f"Child: {short}"))
    assert [x.split(" (")[0] for x in fix(folder).lines] == ["Bob"]
    repair(folder)
    assert log.read_bytes().count(b"  Child: ") == 1


def test_the_generations_the_family_tree_remembers_are_written(tmp_path, monkeypatch):
    """Codex, on this change: the game keeps the latest 30 generations, and the oldest one left was written as the 1st."""
    import vf2_tree_memory
    folder = make(tmp_path, [("Dee", 1, 13, 14, "Joey", "Ann")])
    log = write_log(folder, START.replace("Generation 1\r\n", "Generation 2\r\n").replace("Generation: 1", "Generation: 2"))
    monkeypatch.setattr(vf2_tree_memory, "first_generation", lambda *_a: 2)
    assert [x.rsplit(" ", 1)[1] for x in fix(folder).lines] == ["2", "2"]
    repair(folder)
    added = log.read_bytes().split(b"[backfilled", 1)[1]
    assert added.count(b"  Generation: 2\r\n") == 2 and b"Generation: 1\r\n" not in added


@pytest.mark.parametrize("now", ("Dee", "Dot"))
def test_a_sex_change_only_the_log_tells_of_keeps_the_record_theirs(tmp_path, now):
    """Codex, on this change: with no Sex Changes file, a Female Birth and a Male family member were two people."""
    folder = make(tmp_path, [(now, 0, 13, 14, "Joey", "Ann")])
    change = ("[2021-01-02 10:00:00] Appearance changed 1\r\n  Name: Dee\r\n  Sex: Male\r\n  Head: 13\r\n  Body: 14\r\n"
              "  Old sex: Female\r\n  New sex: Male\r\n\r\n")
    renamed = ("[2021-01-03 10:00:00] Renamed 1\r\n  Old name: Dee\r\n  New name: Dot\r\n  Sex: Male\r\n  Head: 13\r\n"
               "  Body: 14\r\n\r\n") if now == "Dot" else ""
    write_log(folder, START + BIRTH + change + renamed)
    assert [x.split(" (")[0] for x in fix(folder).lines] == ["Bob"]


def test_a_birth_recorded_afterwards_never_closes_a_pregnancy():
    conception = ("[2021-03-01 10:00:00] Conception 1\r\n  Mother: Ann\r\n    Age at conception: 26\r\n    Sex: Female\r\n"
                  "    Head: 43\r\n    Body: 3\r\n  Father: (unknown)\r\n  Babies Nursing: 2\r\n  Generation: 1\r\n\r\n")
    dead = ("[2021-04-01 06:00:00] Death 1\r\n  Name: Ann\r\n  Age at death: 26\r\n  Sex: Female\r\n  Cause of death: "
            "Disease\r\n  Head: 43\r\n  Body: 3\r\n  Family role: Parent\r\n  Generation: 1\r\n\r\n")
    late = BIRTH.replace("[2021-01-01 10:00:00]", "[backfilled, no date]")
    asked = [len(lt.plan_lost_babies([conception + extra + dead], [], lambda s: s)[2]) for extra in ("", late, BIRTH)]
    assert asked == [1, 1, 0]


@pytest.mark.parametrize("kind", joins.KINDS)
def test_the_layout_document_shows_each_record(kind):
    text = (ROOT / "docs" / "FAMILY_HISTORY.md").read_text("utf-8")
    assert f"[backfilled, no date] {kind} " in text
    for note in (joins.BIRTH_NOTE, joins.ARRIVED_NOTE, joins.MARRIAGE_NOTE):
        assert f"  Note: {note}" in text
