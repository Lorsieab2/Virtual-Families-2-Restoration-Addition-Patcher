"""Name answers carried out as the Virtual Villagers patcher carries them out (the owner's answer to Q59, 2026-12-14:
"carry out name answers like VV. Back up first, then apply the answer to the save and the logs, matching VV's code").

The Virtual Villagers patcher's Repair Saves & Logs (src/vv_log_tools.py approve_repair; src/vv_reconcile.py remember
and give_names_back): of the read-only reconciliation's answers, only "<the record's name> is right (give the name back)"
changes anything. That family member gets the name back in the save and the logs through the patcher's own renames,
the save folder backed up first ("(before last names)"); only then is every answer kept. A rename that fails keeps no
answer, so every question is asked again. Every other answer changes nothing in the save.

As VV also does: the rename is remembered as an alias entry in the answers file (src/vv_last_names.py _plan_answers),
so an answer follows the family member it renamed; every answer kept, changed or cleared is written in the Repairs log
(VF: the Family History log's "Repaired" record; src/vv_log_tools.py:638-641 and :660-662), only while the game is
closed; and someone who is not a living family member gets the name back in the logs only, the save untouched (VV's
plan_renames with dead=False), the backup first all the same.

Every save folder here is built in tmp_path from a real save's fixture (tests/fixtures/vf2_saves) with a fake process
list; no real save, game or process is touched.
"""
from __future__ import annotations

import sys
import json
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_answered_questions as aq  # noqa: E402
import vf2_reconcile as rc  # noqa: E402
import vf2_rename_family as rename  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_answered_questions import app, checklist_of  # noqa: E402,F401
from test_log_tools import BIRTH, SAVE1, Processes, folder, history_file, history_text, tree  # noqa: E402,F401

NOW = datetime(2026, 12, 14, 10, 0, 0)
RENAME = "rename|Snip|11|48|Snap"
KEEP = "Keep as is: Snap is right (I renamed them)"
GIVE_BACK = "Snip is right (give the name back)"
# A later record that names him by the save's name, with his looks: renamed with him.
CONCEPTION = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Elsa\r\n    Sex: Female\r\n    Head: 26\r\n    Body: 35\r\n"
              "  Father: Snap\r\n    Sex: Male\r\n    Head: 11\r\n    Body: 48\r\n  Generation: 1\r\n\r\n")


@pytest.fixture
def renamed(folder):
    """The fixture's family (Snap: male, head 11, body 48, at home) and a Family History log whose Birth record calls
    him Snip: the reconciliation asks which is right."""
    birth = BIRTH.format(name="Snip").replace("Sex: Female", "Sex: Male", 1)
    history_file(folder).write_bytes(history_text(birth + CONCEPTION))
    return folder


def asked_of(folder):
    rec = rc.reconcile(folder, 1)
    return rec, aq.questions(rec)


def names_in_save(path: Path) -> list[str]:
    save = r.parse_family_save(path.read_bytes())
    return [v.name for v in save.household()]


def log_text(folder) -> str:
    return history_file(folder).read_bytes().decode("utf-8")


def test_the_rename_question_says_whom_give_the_name_back_renames(renamed):
    _rec, asked = asked_of(renamed)
    question = next(q for q in asked if q.qid == RENAME)
    assert question.options_en == [KEEP, GIVE_BACK, rc.DONT_KNOW]
    # (the save's whole name, head, body, sex, the record's name): the Virtual Villagers patcher's rename=(new.key,
    # old.name) (src/vv_reconcile.py rename_question)
    assert question.rename == ("Snap", 11, 48, 0, "Snip")
    assert aq.give_backs(asked, {RENAME: GIVE_BACK}) == {("Snap", 11, 48, 0): "Snip"}
    assert aq.give_backs(asked, {RENAME: KEEP}) == {}
    assert aq.give_backs(asked, {RENAME: rc.DONT_KNOW}) == {}


def test_a_name_answer_backs_up_first_then_renames_in_the_save_and_logs_then_is_kept(renamed, monkeypatch):
    rec, asked = asked_of(renamed)
    events = []
    real_backup, real_write, real_keep = sb.copy_save_folder, rename._write_atomically, aq._write

    def backup(folder, *args, **kwargs):
        events.append("backup")
        result = real_backup(folder, *args, **kwargs)
        events.append(("backup holds", "Snap" in names_in_save(result.backup_folder / SAVE1)))
        return result

    def write(path, data):
        events.append(("write", path.name))
        real_write(path, data)

    def keep(target, decisions):
        events.append("answers kept")
        real_keep(target, decisions)

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", write)
    monkeypatch.setattr(aq, "_write", keep)
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW)

    # The order the Virtual Villagers patcher keeps: the backup, then the save and the logs, then the answer.
    assert events[:2] == ["backup", ("backup holds", True)]
    writes = [e[1] for e in events if isinstance(e, tuple) and e[0] == "write"]
    assert SAVE1 in writes and "Family History 1.txt" in writes
    assert events[-1] == "answers kept" and events.count("answers kept") == 1
    # The save: his name given back; the log: every line naming him with his looks, and one record of the rename.
    assert "Snip" in names_in_save(renamed / SAVE1) and "Snap" not in names_in_save(renamed / SAVE1)
    text = log_text(renamed)
    assert "  Father: Snip\r\n    Sex: Male\r\n    Head: 11\r\n    Body: 48\r\n" in text
    assert "Snap" not in text.split("] Renamed 1")[0]
    record = text.split("] Renamed 1\r\n")[1]
    assert record.startswith("  Old name: Snap\r\n  New name: Snip\r\n")
    assert f"  How: {aq.GIVE_BACK_HOW}\r\n" in record
    # Kept: the answer, and the result says what was renamed and where the backup is.
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    assert done.lines == [f"Answered: {next(q.english for q in asked if q.qid == RENAME)} -- {GIVE_BACK}"]
    assert done.renamed == {("Snap", 11, 48, "Male"): "Snip"}
    assert done.result.backup.backup_folder.name.endswith("(before last names)")
    assert done.result.backup.backup_folder.is_dir()
    # The contradiction is gone: the save and the log agree now.
    assert RENAME not in [q.qid for q in rc.reconcile(renamed, 1).questions]


def test_a_failed_backup_changes_nothing_and_keeps_no_answer(renamed, monkeypatch):
    rec, asked = asked_of(renamed)
    before = tree(renamed)

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    with pytest.raises(aq.GiveBackError, match="could not be given back"):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK, asked[1].qid: asked[1].options_en[0]},
                  processes=Processes(), now=NOW)
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == \
        {k: v for k, v in before.items() if "/Reconciliation/" not in k}
    assert not aq.path(renamed, 1).exists(), "no answer kept: every question is asked again"
    assert not (renamed / sb.BACKUPS_FOLDER).exists()


def test_a_running_game_refuses_the_rename_and_keeps_no_answer(renamed):
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    with pytest.raises(aq.GameRunningError, match="Close the game first"):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(running=True), now=NOW)
    assert tree(renamed) == before and not aq.path(renamed, 1).exists()


def test_repair_gives_the_name_back_and_lists_it_in_the_run_log(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    assert RENAME in [q.qid for q in checklist._vf2_asked]
    checklist._vf2_answers[RENAME] = GIVE_BACK
    checklist._vf2_start()
    assert "Snip" in names_in_save(renamed / SAVE1)
    assert [p.name for p in (renamed / sb.BACKUPS_FOLDER).iterdir()][0].endswith("(before last names)")
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and "  Snap -> Snip\n" in log
    assert "(nothing in the save or the logs was changed)" not in log
    assert app.shown[-1][0] == "showinfo" and "Snap -> Snip" in app.shown[-1][1][1]
    dialog.destroy()


def test_repair_with_a_failed_backup_says_so_and_changes_nothing(app, renamed, monkeypatch):
    dialog, checklist = checklist_of(app, renamed)
    before = {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k}

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    checklist._vf2_answers[RENAME] = GIVE_BACK
    checklist._vf2_start()
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(renamed, 1).exists()
    assert app.shown[-1][0] == "showerror" and "could not be given back" in app.shown[-1][1][1]
    assert "the names were not given back" in app.log_text.get("1.0", "end")
    dialog.destroy()


# ---------------------------------------------------------------------------
# Remembered as the Virtual Villagers patcher remembers it: an alias entry in the answers file
# (src/vv_last_names.py _plan_answers; src/vv_log_decisions.py ALIAS_KIND, aliases, forward)
# ---------------------------------------------------------------------------

def decisions(folder) -> list[dict]:
    return json.loads(aq.path(folder, 1).read_bytes().decode("utf-8"))["decisions"]


def test_a_name_given_back_is_remembered_as_an_alias(renamed):
    rec, asked = asked_of(renamed)
    aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW)
    alias = [d for d in decisions(renamed) if d.get("kind") == aq.ALIAS_KIND]
    # VV's entry: {"kind": "answered_alias", "name": <old>, "head", "body", "field": <new>, "verdict": "renamed"}
    assert alias == [{"kind": "answered_alias", "family": rec.family, "name": "Snap", "head": 11, "body": 48,
                      "field": "Snip", "verdict": "renamed", "edited": False, "date": "2026-12-14 10:00:00"}]
    assert aq.aliases(renamed, 1) == {("Snap", 11, 48): ("Snip", 11, 48)}
    # The alias is not an answer: the answers, the count and Answered questions are as before.
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK} and aq.count(renamed, 1) == 1
    assert [r.ident for r in aq.listing(renamed, 1)] == [RENAME]


def test_an_old_answers_file_loads_unchanged(folder):
    """A file written before the alias kind (version 1, answers only) is read and kept exactly as before."""
    old = {"version": 1, "decisions": [
        {"kind": "reconcile", "family": "Lorsieab2", "field": "lost|('Zelda', 99, 98)|log", "question": "Zelda?",
         "options": ["Keep as is (they left or died without a record)"],
         "verdict": "Keep as is (they left or died without a record)", "edited": False, "date": "2026-12-13 10:20:30"},
        {"kind": "something else", "field": "x", "verdict": "y"}]}
    target = aq.path(folder, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(json.dumps(old, indent=1).replace("\n", "\r\n").encode("utf-8"))
    assert aq.answered(folder, 1) == {"lost|('Zelda', 99, 98)|log": "Keep as is (they left or died without a record)"}
    assert aq.count(folder, 1) == 1 and aq.aliases(folder, 1) == {}
    assert [r.ident for r in aq.listing(folder, 1)] == ["lost|('Zelda', 99, 98)|log"]
    # Keeping a new answer adds it, and every entry already there stays as it was.
    question = aq.Question("file|x", "X?", ["A", rc.DONT_KNOW], "X?", ["A", rc.DONT_KNOW])
    aq.keep(folder, 1, "Lorsieab2", [question], {"file|x": "A"}, now=NOW)
    assert decisions(folder)[:2] == old["decisions"]
    assert aq.aliases(folder, 1) == {}


def test_an_answer_follows_the_family_member_an_alias_renamed():
    """VV's _canon_qid: a question id naming (name, head, body) is read under the latest name the renames gave."""
    renames = {("Snap", 11, 48): ("Snip", 11, 48)}
    assert aq.canon_qid("sex|('Snap', 11, 48)", renames) == "sex|('Snip', 11, 48)"
    assert aq.canon_qid("sex|('Elsa', 26, 35)", renames) == "sex|('Elsa', 26, 35)"
    b = rc._Builder({"sex|('Snap', 11, 48)": "Keep as is"}, renames)
    b.ask("sex", "sex|('Snip', 11, 48)", lambda tr: "Which sex?", [lambda tr: "Keep as is"])
    found = b.findings["sex|('Snip', 11, 48)"]
    assert found.kind == "note" and found.answer == "Keep as is"


# ---------------------------------------------------------------------------
# The Repairs log: the Family History log's "Repaired" record (VV: src/vv_log_tools.py:638-641 and :659-662,
# note_word_repair at :987-1011), written for every answer kept, changed or cleared
# ---------------------------------------------------------------------------

def repaired_records(folder) -> list[str]:
    return [part.split("\r\n\r\n")[0] for part in log_text(folder).split("] Repaired ")[1:]]


def test_every_answer_kept_is_written_in_the_repaired_record(renamed, monkeypatch):
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("no backup for these answers"))
    answers = {RENAME: KEEP, asked[1].qid: asked[1].options_en[0]}
    done = aq.answer(renamed, 1, rec.family, asked, answers, processes=Processes(), now=NOW)
    assert done.renamed == {} and done.result is None and len(done.lines) == 2
    records = repaired_records(renamed)
    assert len(records) == 1
    assert records[0] == ("1\r\n" + f"  Checked: {aq.ANSWERS_CHECKED}\r\n"
                          + "".join(f"  {line}\r\n" for line in done.lines)
                          + "  How: Repair Saves & Logs\r\n  Generation: 1")
    assert done.record == history_file(renamed)
    # The save and everything else as they were; no backup (none was made, so the record names none).
    after = tree(renamed)
    assert set(after) - set(before) == {aq.path(renamed, 1).relative_to(renamed).as_posix()}
    assert all(after[k] == v for k, v in before.items() if "/Reconciliation/" not in k and "Family History" not in k)
    assert aq.answered(renamed, 1) == answers


def test_a_name_given_back_is_in_the_repaired_record_with_its_backup(renamed):
    rec, asked = asked_of(renamed)
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW)
    records = repaired_records(renamed)
    assert len(records) == 1
    assert f"  Answered: {next(q.english for q in asked if q.qid == RENAME)} -- {GIVE_BACK}\r\n" in records[0]
    assert f"  Backup: {done.result.backup.backup_folder.name}\r\n" in records[0]


def test_dont_know_writes_no_record(renamed):
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: rc.DONT_KNOW}, processes=Processes(), now=NOW)
    assert done.lines == [] and done.record is None
    assert {k: v for k, v in tree(renamed).items() if "/Reconciliation/" not in k} == \
        {k: v for k, v in before.items() if "/Reconciliation/" not in k}


def test_a_running_game_keeps_no_answer_at_all(renamed):
    """The record is written only while the game is closed: with the game running nothing is kept or written."""
    rec, asked = asked_of(renamed)
    before = tree(renamed)
    with pytest.raises(OSError, match="Close the game first"):
        aq.answer(renamed, 1, rec.family, asked, {RENAME: KEEP}, processes=Processes(running=True), now=NOW)
    assert tree(renamed) == before and not aq.path(renamed, 1).exists()


def test_repair_says_the_answers_are_in_the_repaired_record(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    checklist._vf2_answers[RENAME] = KEEP
    checklist._vf2_start()
    assert len(repaired_records(renamed)) == 1
    log = app.log_text.get("1.0", "end")
    assert "the Family History log's Repaired record" in log
    dialog.destroy()


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Someone who is not a living family member at home: the logs only, as VV does (plan_renames with dead=False renames
# only the living in the save, src/vv_last_names.py:1417-1638; their records in the logs, :2190-2294, but never a Death
# record, :2247-2248); the backup first all the same
# ---------------------------------------------------------------------------

AWAY = "rename|Lula|48|9|Lola"
AWAY_GIVE_BACK = "Lula is right (give the name back)"
AWAY_BIRTH = ("[2026-10-24 12:34:56] Birth 1\r\n  Child: Lula\r\n    Sex: Female\r\n    Head: 48\r\n    Body: 9\r\n"
              "  Mother: Elsa\r\n    Head: 26\r\n    Body: 35\r\n  Father: (unknown)\r\n  Born as: Single birth\r\n"
              "  Generation: 1\r\n\r\n")
AWAY_CONCEPTION = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Lola\r\n    Sex: Female\r\n    Head: 48\r\n"
                   "    Body: 9\r\n  Father: Snap\r\n    Sex: Male\r\n    Head: 11\r\n    Body: 48\r\n"
                   "  Generation: 1\r\n\r\n")
AWAY_LEFT = ("[2026-10-26 09:00:00] Left Home 1\r\n  Name: Lola\r\n  Age: 18\r\n  Sex: Female\r\n  Head: 48\r\n"
             "  Body: 9\r\n  What happened: Lola is going to college!\r\n  Generation: 1\r\n\r\n")


@pytest.fixture
def gone(folder):
    """Lola (female, head 48, body 9) has left home, so she is not a living family member at home; the log's Birth
    record calls her Lula."""
    data = bytearray((folder / SAVE1).read_bytes())
    lola = next(v for v in r.parse_family_save(bytes(data)).villagers if v.name == "Lola")
    data[r.gs_to_file(r.GS_VILLAGERS) + lola.slot * r.VILLAGER_RECORD_SIZE + 1] = 1      # her left-home flag
    (folder / SAVE1).write_bytes(bytes(data))
    history_file(folder).write_bytes(history_text(AWAY_BIRTH + AWAY_CONCEPTION + AWAY_LEFT))
    return folder


def test_a_name_given_back_to_someone_not_at_home_renames_the_logs_only(gone, monkeypatch):
    rec, asked = asked_of(gone)
    assert next(q for q in asked if q.qid == AWAY).rename == ("Lola", 48, 9, 1, "Lula")
    save_before = (gone / SAVE1).read_bytes()
    events = []
    real_backup, real_write = sb.copy_save_folder, rename._write_atomically

    def backup(folder, *args, **kwargs):
        events.append("backup")
        return real_backup(folder, *args, **kwargs)

    def write(path, data):
        events.append(("write", path.name))
        real_write(path, data)

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    monkeypatch.setattr(rename, "_write_atomically", write)
    done = aq.answer(gone, 1, rec.family, asked, {AWAY: AWAY_GIVE_BACK}, processes=Processes(), now=NOW)
    assert events[0] == "backup" and ("write", "Family History 1.txt") in events
    assert not any(e == ("write", SAVE1) for e in events)
    assert (gone / SAVE1).read_bytes() == save_before, "the save is not touched for her"
    text = log_text(gone)
    assert "  Mother: Lula\r\n    Sex: Female\r\n    Head: 48\r\n    Body: 9\r\n" in text
    assert "] Left Home 1\r\n  Name: Lola\r\n" in text, "a Left Home record is never renamed (VV: Death, Disappeared)"
    record = text.split("] Renamed 1\r\n")[1]
    assert record.startswith("  Old name: Lola\r\n  New name: Lula\r\n")
    assert f"  How: {aq.GIVE_BACK_LOGS_HOW}\r\n" in record
    assert done.renamed == {("Lola", 48, 9, "Female"): "Lula"} and done.logs_only == done.renamed
    assert done.result.backup.backup_folder.name.endswith("(before last names)")
    assert aq.answered(gone, 1) == {AWAY: AWAY_GIVE_BACK}
    assert aq.aliases(gone, 1) == {("Lola", 48, 9): ("Lula", 48, 9)}


def test_a_failed_backup_before_a_logs_only_rename_changes_nothing(gone, monkeypatch):
    rec, asked = asked_of(gone)
    before = {k: v for k, v in tree(gone).items() if "/Reconciliation/" not in k}

    def broken(*_args, **_kwargs):
        raise sb.BackupError("disk full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    with pytest.raises(aq.GiveBackError, match="could not be given back"):
        aq.answer(gone, 1, rec.family, asked, {AWAY: AWAY_GIVE_BACK}, processes=Processes(), now=NOW)
    assert {k: v for k, v in tree(gone).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(gone, 1).exists()
