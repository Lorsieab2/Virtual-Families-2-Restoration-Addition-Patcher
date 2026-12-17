"""Name answers carried out as the Virtual Villagers patcher carries them out (the owner's answer to Q59, 2026-12-14:
"carry out name answers like VV. Back up first, then apply the answer to the save and the logs, matching VV's code").

The Virtual Villagers patcher's Repair Saves & Logs (src/vv_log_tools.py approve_repair; src/vv_reconcile.py remember
and give_names_back): of the read-only reconciliation's answers, only "<the record's name> is right (give the name back)"
changes anything. That family member gets the name back in the save and the logs through the patcher's own renames,
the save folder backed up first (in a Repair, the Repair's own "(before repair)" backup and no other: one backup per
Repair, as VV; "(before last names)" only with no Repair backup handed in); only then is every answer kept. A rename that fails keeps no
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
    # ONE backup per Repair, as the Virtual Villagers patcher's (the VF chat's parity call): the name given back uses
    # the Repair's own "(before repair)" backup and makes no "(before last names)" one. Sorted: Windows lists a folder
    # in order and Linux does not.
    made = sorted(p.name for p in (renamed / sb.BACKUPS_FOLDER).iterdir())
    assert len(made) == 1 and made[0].endswith(sb.BEFORE_REPAIR), made
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and "  Snap -> Snip\n" in log
    assert "(nothing in the save or the logs was changed)" not in log
    assert f"the save folder was backed up first, into {renamed / sb.BACKUPS_FOLDER / made[0]}" in log
    assert sb.BEFORE_LAST_NAMES not in log
    # The Family History log's Repaired record names that one backup.
    records = repaired_records(renamed)
    assert len(records) == 1 and f"  Backup: {made[0]}\r\n" in records[0]
    assert app.shown[-1][0] == "showinfo" and "Snap -> Snip" in app.shown[-1][1][1]
    dialog.destroy()


def test_a_name_given_back_reuses_the_repairs_own_backup(renamed, monkeypatch):
    """answer() handed the backup Repair made first gives the name back without another backup, and the Repaired
    record and the result name that backup."""
    import vf2_log_tools as lt
    rec, asked = asked_of(renamed)
    first = lt.back_up(renamed, processes=Processes(), now=NOW, slot=1)
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("one backup per Repair"))
    done = aq.answer(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, processes=Processes(), now=NOW,
                     backup=first)
    assert "Snip" in names_in_save(renamed / SAVE1)
    assert done.result.backups == [first] and done.result.backup is first
    assert first.backup_folder.name.endswith(sb.BEFORE_REPAIR)
    assert sorted(p.name for p in (renamed / sb.BACKUPS_FOLDER).iterdir()) == [first.backup_folder.name]
    records = repaired_records(renamed)
    assert len(records) == 1 and f"  Backup: {first.backup_folder.name}\r\n" in records[0]
    assert "Snap" in names_in_save(first.backup_folder / SAVE1), "the Repair's backup holds the save as it was"


def test_the_last_names_tool_alone_still_backs_up_before_last_names(renamed):
    """The Last Names tool, run on its own (no Repair), keeps its own "(before last names)" backup."""
    import vf2_last_names as ln
    import vf2_tree_last_names as tln
    result = tln.give_everyone(renamed, 1, {("Snap", 11, 48, "Male"): "Lee"}, ln.read_record(renamed, 1),
                               processes=Processes(), now=NOW)
    made = sorted(p.name for p in (renamed / sb.BACKUPS_FOLDER).iterdir())
    assert len(made) == 1 and made[0].endswith(sb.BEFORE_LAST_NAMES), made
    assert result.backup.backup_folder.name == made[0]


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
    # Every Repair backs the save folder up first, whatever is ticked or answered (vv_log_tools.approve_repair), so a
    # failed backup stops it before any name is given back: nothing given back, nothing changed, no answer kept.
    assert app.shown[-1][0] == "showerror" and "The backup before repairing failed" in app.shown[-1][1][1]
    assert "disk full" in app.shown[-1][1][1]
    assert app.status_var.get() == "Repair Saves & Logs: nothing was repaired."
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


def test_every_repair_that_renames_keeps_its_renames_as_aliases(renamed):
    """A Repair that renames anyone (here Give last names to everyone in the family tree) keeps each rename as an
    alias entry beside the answers, whether or not any answer is kept with it, so an answer kept before under the old
    name follows the family member (Codex on #773). A Repair that renames nobody adds nothing."""
    import vf2_log_tools as lt
    done = lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    moved = [(old, new, head, body) for old, new, _age, _sex, head, body in done.people_renamed() if new != old]
    assert ("Snap", 11, 48) in [(old, head, body) for old, _new, head, body in moved]
    assert aq.aliases(renamed, 1) == {(old, head, body): (new, head, body) for old, new, head, body in moved}
    assert aq.answered(renamed, 1) == {}, "an alias is not an answer"
    assert aq.path(renamed, 1) in done.changed
    before = aq.path(renamed, 1).read_bytes()
    with pytest.raises(lt.LogToolError, match="nothing to repair"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert aq.path(renamed, 1).read_bytes() == before


def _files_outside_backups(folder) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and "Backups" not in p.relative_to(folder).parts}


def _fail_the_answers_read_back(monkeypatch, folder):
    """The repair's read-back of the answers file after keep() wrote it raises OSError (Codex on VF1 #324)."""
    import vf2_log_tools as lt
    real, target, seen = lt._read, aq.path(folder, 1), []

    def failing(path):
        if path == target:
            seen.append(path)
            if len(seen) >= 2:
                raise OSError("read back failed")
        return real(path)
    monkeypatch.setattr(lt, "_read", failing)
    return seen


def test_a_repair_whose_aliases_fail_to_read_back_puts_the_answers_file_back(renamed, monkeypatch):
    """When the answers file cannot be read back after its aliases were kept, the Repair fails and puts back every
    file, the answers file too: no alias is left naming a last name the restored family members do not have (Codex
    on VF1 #324; the same here)."""
    import vf2_log_tools as lt
    before = _files_outside_backups(renamed)
    assert not aq.path(renamed, 1).exists()
    seen = _fail_the_answers_read_back(monkeypatch, renamed)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert len(seen) >= 2, "the read back was reached"
    assert not aq.path(renamed, 1).exists()
    assert aq.aliases(renamed, 1) == {}
    assert _files_outside_backups(renamed) == before


def test_a_failed_repair_moves_an_unreadable_answers_file_back(renamed, monkeypatch):
    """keep() moves an unreadable answers file aside (".unreadable") before it writes the aliases; when the Repair
    then fails, the unreadable file is moved back as it was, and no ".unreadable" copy is left (Codex on VF1 #324;
    the same here)."""
    import vf2_log_tools as lt
    target = aq.path(renamed, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"{not json")
    before = _files_outside_backups(renamed)
    _fail_the_answers_read_back(monkeypatch, renamed)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert target.read_bytes() == b"{not json"
    assert not list(target.parent.glob(target.name + ".unreadable*"))
    assert _files_outside_backups(renamed) == before


def test_a_refused_answers_file_link_is_never_replaced_by_the_rollback(renamed, tmp_path):
    """The answers file is a symbolic link: keep() refuses to write through it, the Repair fails and puts back what
    it changed, and the link is left a link, pointing where it did, its target byte for byte. Only a path keep()
    changed is rolled back; a refused link never is (Codex on VF1 #324; the same here)."""
    import os
    import vf2_log_tools as lt
    target = aq.path(renamed, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_bytes(b"[]")
    try:
        os.symlink(elsewhere, target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symbolic links cannot be made here: {exc}")
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert target.is_symlink(), "the link is still a link"
    assert os.path.realpath(target) == os.path.realpath(elsewhere)
    assert elsewhere.read_bytes() == b"[]"


def test_a_refused_answers_file_is_never_rolled_back(renamed, monkeypatch):
    """The same without symbolic links (Windows without Developer Mode): keep() refuses the answers file as a link
    in the way, and the failed Repair's rollback never writes it (nothing is written over a path keep() refused)."""
    import vf2_log_tools as lt
    target = aq.path(renamed, 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"[]")
    real_link, real_write, written = aq.lp.link_in_the_way, lt._write, []

    def link_in_the_way(folder, paths):
        return target if target in list(paths) else real_link(folder, paths)

    def write(path, data):
        written.append(path)
        return real_write(path, data)
    monkeypatch.setattr(aq.lp, "link_in_the_way", link_in_the_way)
    monkeypatch.setattr(lt, "_write", write)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(renamed, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert target not in written
    assert target.read_bytes() == b"[]"


def test_aliases_are_never_duplicated_and_a_rename_chain_reaches_the_name_now(folder):
    """Ann -> Beth in one Repair, Beth -> Clara in a later one: an answer kept under Ann is read under Clara. The same
    rename kept again adds nothing, so the file cannot grow without bound; a name given back to an earlier one
    (Clara -> Ann) leaves no alias that would carry Ann away from the name she has now."""
    qid = "sex|('Ann', 1, 1)"
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Ann", 1, 1, "Female"): "Beth"})
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Beth", 1, 1, "Female"): "Clara"})
    assert aq.canon_qid(qid, aq.aliases(folder, 1)) == "sex|('Clara', 1, 1)"
    size = len(decisions(folder))
    for _ in range(3):
        aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Ann", 1, 1, "Female"): "Beth",
                                                          ("Beth", 1, 1, "Female"): "Clara"})
    assert len(decisions(folder)) == size == 2
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Clara", 1, 1, "Female"): "Ann"})
    renames = aq.aliases(folder, 1)
    assert aq.canon_qid(qid, renames) == qid, "Ann is her name now"
    assert aq.canon_qid("sex|('Beth', 1, 1)", renames) == qid
    assert aq.canon_qid("sex|('Clara', 1, 1)", renames) == qid
    assert len(decisions(folder)) <= 3
    # One Repair renaming a chain at once (A -> B and B -> C): both kept, whatever order they come in.
    aq.keep(folder, 1, "F", [], {}, now=NOW, renamed={("Dan", 2, 2, "Male"): "Eli", ("Cy", 2, 2, "Male"): "Dan"})
    assert aq.canon_qid("sex|('Cy', 2, 2)", aq.aliases(folder, 1)) == "sex|('Eli', 2, 2)"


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


# ---------------------------------------------------------------------------
# The owner's answer to Q59 ("Match VV (Recommended)"): someone who is not a living family member at home also gets
# the name back as the parent's name in each living child's record at home, as VV's renames do
# (src/vv_last_names.py:1497-1506: every living villager's father's and mother's names that name the renamed villager
# by name AND looks, written with _put_name, :1364-1368); the backup first, every file put back on a failure, and the
# Family History and Run Log say it
# ---------------------------------------------------------------------------

import vf2_copy_slot as cs  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as ln  # noqa: E402
import vf2_names as names  # noqa: E402
import vf2_tree_last_names as tln  # noqa: E402
from test_log_tools import fixture, with_value  # noqa: E402

MOTHER = "rename|Elsie|26|35|Elsa"
MOTHER_GIVE_BACK = "Elsie is right (give the name back)"
MOTHER_RECORDS = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Elsie\r\n    Sex: Female\r\n    Head: 26\r\n"
                  "    Body: 35\r\n  Father: Paulolo\r\n    Sex: Male\r\n    Head: 24\r\n    Body: 1\r\n"
                  "  Generation: 1\r\n\r\n"
                  "[2026-10-26 09:00:00] Death 1\r\n  Name: Elsa\r\n  Sex: Female\r\n  Head: 26\r\n  Body: 35\r\n"
                  "  Generation: 1\r\n\r\n")
ELSA = ("Elsa", 26, 35, "Female")
AT_HOME = (2, 3, 6, 7)      # Merlino, Pierur, Lola, Snap: living at home; their mother's name is Elsa (head 26, body 35)
DEAD_CHILD = 4              # Stephor: dead below
AWAY_CHILD = 5              # Zigo: left home below


def mother_name(data: bytes, slot: int) -> str:
    at = r.gs_to_file(r.GS_VILLAGERS) + slot * r.VILLAGER_RECORD_SIZE + 0x08 + 0x4E    # bio +0x4E, char[25]
    return data[at:at + 25].split(b"\0", 1)[0].decode("utf-8")


@pytest.fixture
def orphans(folder):
    """Elsa (female, head 26, body 35), the mother of the fixture's children, has died: she is not a living family
    member at home. Stephor, one of her children, has died too, and Zigo has left home. The log calls her Elsie."""
    data = bytearray(with_value(with_value(fixture(), 0, 0xC, 0), DEAD_CHILD, 0xC, 0))           # health 0
    data[r.gs_to_file(r.GS_VILLAGERS) + AWAY_CHILD * r.VILLAGER_RECORD_SIZE + 1] = 1          # his left-home flag
    (folder / SAVE1).write_bytes(bytes(data))
    history_file(folder).write_bytes(history_text(MOTHER_RECORDS))
    return folder


def test_a_name_given_back_to_someone_not_at_home_renames_their_living_childrens_parent_name(orphans, monkeypatch):
    rec, asked = asked_of(orphans)
    assert next(q for q in asked if q.qid == MOTHER).rename == ("Elsa", 26, 35, 1, "Elsie")
    before = (orphans / SAVE1).read_bytes()
    kids_path = cs.sidecar_path(orphans, "Children", 1)
    kids_path.parent.mkdir(parents=True)
    kids_path.write_bytes(gen.make_children_sidecar(before, 1, 0, 1, []))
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
    done = aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert events[0] == "backup" and ("write", SAVE1) in events
    after = (orphans / SAVE1).read_bytes()
    assert [mother_name(after, s) for s in AT_HOME] == ["Elsie"] * 4
    # only those four fields: her own record and Family Tree entry, and everyone else's, are as they were
    expected = bytearray(before)
    for s in AT_HOME:
        at = r.gs_to_file(r.GS_VILLAGERS) + s * r.VILLAGER_RECORD_SIZE + 0x08 + 0x4E
        expected[at:at + 25] = b"Elsie".ljust(25, b"\0")
    assert after == bytes(expected)
    # the Up to 28 Children file follows the save's new bytes (b200kids reads it only for the save it names)
    assert cs.read_sidecar("Children", kids_path.read_bytes()).save_hash == gen.fnv1a64(after)
    assert done.renamed == {ELSA: "Elsie"} and done.logs_only == {ELSA: "Elsie"}
    assert done.result.parents == {ELSA: [("Merlino", "mother"), ("Pierur", "mother"), ("Lola", "mother"),
                                          ("Snap", "mother")]}
    assert kids_path in done.result.changed and orphans / SAVE1 in done.result.changed


def test_a_dead_or_away_child_keeps_the_parent_name(orphans):
    rec, asked = asked_of(orphans)
    before = (orphans / SAVE1).read_bytes()
    aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    after = (orphans / SAVE1).read_bytes()
    for s in (DEAD_CHILD, AWAY_CHILD):
        assert mother_name(before, s) == "Elsa" and mother_name(after, s) == "Elsa"
    assert r.parse_family_save(after).villagers[0].name == "Elsa", "her own record is not renamed (VV: dead=False)"


def test_the_backup_is_made_before_a_parent_name_changes(orphans, monkeypatch):
    rec, asked = asked_of(orphans)
    held = []
    real_backup = sb.copy_save_folder

    def backup(folder, *args, **kwargs):
        result = real_backup(folder, *args, **kwargs)
        held.append(mother_name((result.backup_folder / SAVE1).read_bytes(), AT_HOME[0]))
        return result

    monkeypatch.setattr(sb, "copy_save_folder", backup)
    done = aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert held == ["Elsa"], "the backup holds the save as it was"
    assert done.result.backup.backup_folder.name.endswith("(before last names)")


def test_a_failure_part_way_puts_every_file_back(orphans, monkeypatch):
    rec, asked = asked_of(orphans)
    before = {k: v for k, v in tree(orphans).items() if "/Reconciliation/" not in k}
    real_write = rename._write_atomically
    calls = []

    def write(path, data):
        calls.append(path.name)
        if len(calls) == 2:                 # the save is written, then the next file fails
            raise OSError("disk full")
        real_write(path, data)

    monkeypatch.setattr(rename, "_write_atomically", write)
    with pytest.raises(aq.GiveBackError, match="every file was put back"):
        aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert calls[0] == SAVE1 and len(calls) >= 3, "the save was written, then put back"
    assert {k: v for k, v in tree(orphans).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(orphans, 1).exists(), "no answer kept"


def test_the_family_history_says_which_parent_names_changed(orphans):
    rec, asked = asked_of(orphans)
    aq.answer(orphans, 1, rec.family, asked, {MOTHER: MOTHER_GIVE_BACK}, processes=Processes(), now=NOW)
    text = log_text(orphans)
    assert "  Mother: Elsie\r\n    Sex: Female\r\n    Head: 26\r\n    Body: 35\r\n" in text
    assert "] Death 1\r\n  Name: Elsa\r\n" in text, "a Death record is never renamed (VV)"
    record = text.split("] Renamed 1\r\n")[1].split("\r\n\r\n")[0]
    assert record.startswith("  Old name: Elsa\r\n  New name: Elsie\r\n")
    for child in ("Merlino", "Pierur", "Lola", "Snap"):
        assert f"  In the save: mother's name in {child}'s record\r\n" in record
    assert "Stephor" not in record and "Zigo" not in record
    assert f"  How: {aq.GIVE_BACK_PARENTS_HOW}\r\n" in record
    assert "logs only" not in record


def test_repair_lists_the_parent_names_in_the_run_log(app, orphans):
    dialog, checklist = checklist_of(app, orphans)
    checklist._vf2_answers[MOTHER] = MOTHER_GIVE_BACK
    checklist._vf2_start()
    log = app.log_text.get("1.0", "end")
    assert ("  Elsa -> Elsie (not a living family member at home: the logs, and in the save the mother's name in "
            "Merlino's, Pierur's, Lola's and Snap's records)\n") in log
    assert f"  Changed: {SAVE1}\n" in log
    assert "the save was not changed" not in log
    dialog.destroy()


@pytest.mark.parametrize("new", ["Elsie Abcdefghijkl", "Elsie Abcdefghijklm"])
def test_a_name_at_the_length_limit_fits_the_parent_field(orphans, new):
    """18 bytes, the room a family member's name keeps (MEMBER_ROOM), are stored whole; one more byte makes the short
    form, the whole name in the Names file (as every rename of a family member)."""
    assert len(new.encode("utf-8")) in (names.MEMBER_ROOM, names.MEMBER_ROOM + 1)
    result = tln.give_names_in_logs(orphans, 1, {ELSA: new}, aq.GIVE_BACK_LOGS_HOW, processes=Processes(), now=NOW,
                                    save_how=aq.GIVE_BACK_PARENTS_HOW)
    data = (orphans / SAVE1).read_bytes()
    stored = mother_name(data, AT_HOME[0])
    book = names.Book(orphans)
    if len(new.encode("utf-8")) <= names.MEMBER_ROOM:
        assert stored == new and not names.names_path(orphans, 1).exists()
    else:
        assert stored == names.short_form(new, names.MEMBER_ROOM, {}) and stored.endswith(names.MARK)
        assert book.full(1, stored) == new
    assert [book.full(1, mother_name(data, s)) for s in AT_HOME] == [new] * 4
    assert result.parents[ELSA][0] == ("Merlino", "mother")


# ---------------------------------------------------------------------------
# Codex on #764: two give-back answers for the same family member are refused before anything changes; and (the same
# case as Codex on VF1 #307) a name given back after the ticked repairs renamed that member follows them
# ---------------------------------------------------------------------------

SNUP = "rename|Snup|11|48|Snap"
SNUP_GIVE_BACK = "Snup is right (give the name back)"


@pytest.fixture
def two_names(folder):
    """Two Birth records call Snap (male, head 11, body 48) by two other names, Snip and Snup."""
    births = "".join(BIRTH.format(name=n).replace("Sex: Female", "Sex: Male", 1) for n in ("Snip", "Snup"))
    history_file(folder).write_bytes(history_text(births))
    return folder


def test_two_names_given_back_to_one_member_are_refused_and_change_nothing(two_names, monkeypatch):
    rec, asked = asked_of(two_names)
    assert {RENAME, SNUP} <= {q.qid for q in asked}
    before = {k: v for k, v in tree(two_names).items() if "/Reconciliation/" not in k}
    monkeypatch.setattr(sb, "copy_save_folder", lambda *_a, **_k: pytest.fail("nothing is backed up or changed"))
    with pytest.raises(aq.GiveBackError, match="two names") as caught:
        aq.answer(two_names, 1, rec.family, asked, {RENAME: GIVE_BACK, SNUP: SNUP_GIVE_BACK},
                  processes=Processes(), now=NOW)
    assert "Snip" in str(caught.value) and "Snup" in str(caught.value)
    assert {k: v for k, v in tree(two_names).items() if "/Reconciliation/" not in k} == before
    assert not aq.path(two_names, 1).exists(), "no answer kept: both questions are asked again"


def test_one_of_two_names_given_back_is_carried_out(two_names):
    rec, asked = asked_of(two_names)
    aq.answer(two_names, 1, rec.family, asked, {RENAME: GIVE_BACK, SNUP: rc.DONT_KNOW}, processes=Processes(),
              now=NOW)
    assert "Snip" in names_in_save(two_names / SAVE1)


def test_a_name_given_back_after_the_ticked_last_names_follows_the_member(app, renamed):
    dialog, checklist = checklist_of(app, renamed)
    ticks = dict(checklist._vf2_ticks)
    ticks["tree_last_names"].set(True)
    checklist._vf2_answers[RENAME] = GIVE_BACK
    checklist._vf2_start()
    save = names_in_save(renamed / SAVE1)
    assert "Snip" in save and not any(n.startswith("Snap") for n in save)
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    log = app.log_text.get("1.0", "end")
    assert "names given back, as you answered" in log and " -> Snip\n" in log
    assert "the names were not given back" not in log
    dialog.destroy()


# ---------------------------------------------------------------------------
# The Q59 follow-up (approved by the main PC): a living mother's "expecting father" name follows a name given back too,
# as VV's renames do (src/vv_last_names.py:1499-1506: the expecting field, f.expecting with its 0x18 cap and its own
# looks, in the same loop as the father's and mother's names)
# ---------------------------------------------------------------------------

FATHER = "rename|Paulo|24|1|Paulolo"
FATHER_GIVE_BACK = "Paulo is right (give the name back)"
FATHER_RECORDS = ("[2026-10-25 09:00:00] Conception 1\r\n  Mother: Elsa\r\n    Sex: Female\r\n    Head: 26\r\n"
                  "    Body: 35\r\n  Father: Paulo\r\n    Sex: Male\r\n    Head: 24\r\n    Body: 1\r\n"
                  "  Generation: 1\r\n\r\n"
                  "[2026-10-26 09:00:00] Death 1\r\n  Name: Paulolo\r\n  Sex: Male\r\n  Head: 24\r\n  Body: 1\r\n"
                  "  Generation: 1\r\n\r\n")
PAULOLO = ("Paulolo", 24, 1, "Male")
EXPECTING_AT_HOME = 0       # Elsa: living, at home
EXPECTING_AWAY = AWAY_CHILD     # a record away from home, and a dead one: never changed
EXPECTING_DEAD = DEAD_CHILD


def expecting_at(slot: int) -> int:
    return r.gs_to_file(r.GS_VILLAGERS) + slot * r.VILLAGER_RECORD_SIZE + 0x08 + 0x7C     # bio +0x7C, char[24]


def expecting_name(data: bytes, slot: int) -> str:
    return data[expecting_at(slot):expecting_at(slot) + 24].split(b"\0", 1)[0].decode("utf-8")


@pytest.fixture
def widow(folder):
    """Paulolo (male, head 24, body 1) has died: not a living family member at home. Elsa, at home, was expecting by
    him; the same name is set in a record away from home and in a dead one. The log calls him Paulo."""
    import struct
    data = bytearray(with_value(with_value(fixture(), 1, 0xC, 0), EXPECTING_DEAD, 0xC, 0))         # health 0
    data[r.gs_to_file(r.GS_VILLAGERS) + EXPECTING_AWAY * r.VILLAGER_RECORD_SIZE + 1] = 1         # left home
    for slot in (EXPECTING_AT_HOME, EXPECTING_AWAY, EXPECTING_DEAD):
        at = expecting_at(slot)
        data[at:at + 24] = b"Paulolo".ljust(24, b"\0")
        struct.pack_into("<ii", data, at - 0x7C + 0x98, 1, 24)      # bio +0x98 body, +0x9C head
    (folder / SAVE1).write_bytes(bytes(data))
    history_file(folder).write_bytes(history_text(FATHER_RECORDS))
    return folder


def test_a_living_mothers_expecting_father_follows_a_name_given_back(widow, monkeypatch):
    rec, asked = asked_of(widow)
    assert next(q for q in asked if q.qid == FATHER).rename == ("Paulolo", 24, 1, 0, "Paulo")
    before = (widow / SAVE1).read_bytes()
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
    done = aq.answer(widow, 1, rec.family, asked, {FATHER: FATHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert events[0] == "backup" and ("write", SAVE1) in events
    after = (widow / SAVE1).read_bytes()
    assert expecting_name(after, EXPECTING_AT_HOME) == "Paulo"
    assert expecting_name(after, EXPECTING_AWAY) == "Paulolo" and expecting_name(after, EXPECTING_DEAD) == "Paulolo"
    expected = bytearray(before)
    at = expecting_at(EXPECTING_AT_HOME)
    expected[at:at + 24] = b"Paulo".ljust(24, b"\0")
    assert after == bytes(expected), "only that field changes"
    assert done.result.parents == {PAULOLO: [("Elsa", "expecting father")]}
    record = log_text(widow).split("] Renamed 1\r\n")[1].split("\r\n\r\n")[0]
    assert "  In the save: expecting father's name in Elsa's record\r\n" in record
    assert f"  How: {aq.GIVE_BACK_PARENTS_HOW}\r\n" in record


def test_the_run_log_names_the_expecting_father_field():
    assert tln.parent_field_words([("Snap", "mother"), ("Elsa", "expecting father")]) == (
        "the mother's name in Snap's record and the expecting father's name in Elsa's record")


def test_a_failure_after_the_expecting_father_is_written_puts_every_file_back(widow, monkeypatch):
    rec, asked = asked_of(widow)
    before = {k: v for k, v in tree(widow).items() if "/Reconciliation/" not in k}
    real_write = rename._write_atomically
    calls = []

    def write(path, data):
        calls.append(path.name)
        if len(calls) == 2:
            raise OSError("disk full")
        real_write(path, data)

    monkeypatch.setattr(rename, "_write_atomically", write)
    with pytest.raises(aq.GiveBackError, match="every file was put back"):
        aq.answer(widow, 1, rec.family, asked, {FATHER: FATHER_GIVE_BACK}, processes=Processes(), now=NOW)
    assert calls[0] == SAVE1
    assert {k: v for k, v in tree(widow).items() if "/Reconciliation/" not in k} == before


# ---------------------------------------------------------------------------
# A name given back to a living family member at home: the father a living mother at home is expecting by follows it
# too (Codex on #764), as the parents' names do (_bio_renames; VV's plan_renames renames its living villagers' father,
# mother and expecting fields alike, src/vv_last_names.py:1499-1506)
# ---------------------------------------------------------------------------

@pytest.fixture
def living_father(folder):
    """Paulolo (male, head 24, body 1) is living at home; Elsa, at home, is expecting by him (her expecting father field
    names him by name and looks), as is a record away from home. The log calls him Paulo."""
    import struct
    data = bytearray(fixture())
    data[r.gs_to_file(r.GS_VILLAGERS) + EXPECTING_AWAY * r.VILLAGER_RECORD_SIZE + 1] = 1         # left home
    for slot in (EXPECTING_AT_HOME, EXPECTING_AWAY):
        at = expecting_at(slot)
        data[at:at + 24] = b"Paulolo".ljust(24, b"\0")
        struct.pack_into("<ii", data, at - 0x7C + 0x98, 1, 24)      # bio +0x98 body, +0x9C head
    (folder / SAVE1).write_bytes(bytes(data))
    history_file(folder).write_bytes(history_text(FATHER_RECORDS.split("[2026-10-26")[0]))
    return folder


def test_a_living_fathers_name_given_back_renames_the_expecting_father_too(living_father):
    rec, asked = asked_of(living_father)
    assert next(q for q in asked if q.qid == FATHER).rename == ("Paulolo", 24, 1, 0, "Paulo")
    aq.answer(living_father, 1, rec.family, asked, {FATHER: FATHER_GIVE_BACK}, processes=Processes(), now=NOW)
    after = (living_father / SAVE1).read_bytes()
    assert "Paulo" in names_in_save(living_father / SAVE1)
    # Every record that names him by name and looks follows him, as the father and mother fields do.
    assert expecting_name(after, EXPECTING_AT_HOME) == "Paulo"
    assert expecting_name(after, EXPECTING_AWAY) == "Paulo"
    assert aq.answered(living_father, 1) == {FATHER: FATHER_GIVE_BACK}


def test_the_expecting_father_follows_only_by_name_and_looks():
    """_bio_renames: a field with the name but other looks (another person) keeps the name."""
    import struct
    data = bytearray(fixture())
    at = expecting_at(EXPECTING_AT_HOME)
    data[at:at + 24] = b"Paulolo".ljust(24, b"\0")
    struct.pack_into("<ii", data, at - 0x7C + 0x98, 2, 24)          # body 2: not him
    stored = {PAULOLO: "Paulo"}
    assert expecting_name(tln.renamed_save(bytes(data), stored, lambda text: text), EXPECTING_AT_HOME) == "Paulolo"
    struct.pack_into("<ii", data, at - 0x7C + 0x98, 1, 24)
    assert expecting_name(tln.renamed_save(bytes(data), stored, lambda text: text), EXPECTING_AT_HOME) == "Paulo"


# ---------------------------------------------------------------------------
# An answer kept under a family member's older name (an alias: the name given back) and matched to the question now
# through it (listing: Row.ident the old id, Row.live.qid the new one) is changed and cleared under the question now,
# and replaces the old entry (Codex on #764)
# ---------------------------------------------------------------------------

SEX_OLD = "sex|('Snap', 11, 48)"
SEX_NOW = "sex|('Snip', 11, 48)"
SEX_KEEP = "Keep as is: Snip is right"
SEX_RECORD = "Snip was right"
LATER = datetime(2026, 12, 15, 10, 0, 0)


def aliased_sex_answer(folder):
    """A sex answer kept under Snap's id, the alias the give-back kept (Snap -> Snip), and a reconciliation holding the
    same question back now under Snip's id (its answer found through the alias)."""
    import types
    options = [SEX_KEEP, SEX_RECORD, rc.DONT_KNOW]
    aq.keep(folder, 1, "Lorsieab2", [aq.Question(SEX_OLD, "Which sex?", options, "Which sex?", options)],
            {SEX_OLD: SEX_KEEP}, now=NOW, renamed={("Snap", 11, 48, 0): "Snip"})
    note = rc.Finding("note", "sex", SEX_NOW, lambda tr: "Which sex? You answered.",
                      [lambda tr: SEX_KEEP, lambda tr: SEX_RECORD], SEX_KEEP, lambda tr: "Which sex?")
    return types.SimpleNamespace(answered=[note], family="Lorsieab2")


def edit_aliased_answer(app, folder, rec, clear: bool):
    import types
    asked, answers, state = [], {}, {"changed": {}, "cleared": set()}
    window = app._answered_questions_dialog(app.root, folder, types.SimpleNamespace(slot=1, name=b"Lorsieab2"), rec,
                                            asked, answers, state)
    [row] = window._vf2_rows
    assert (row.ident, row.live.qid, row.answer) == (SEX_OLD, SEX_NOW, SEX_KEEP)
    if clear:
        window._vf2_clears[row.ident].set(True)
    else:
        window._vf2_choices[row.ident].set(row.shown(SEX_RECORD))
    window._vf2_keep()
    return asked, answers, state


def test_an_answer_kept_under_an_older_name_is_changed_under_the_question_now(app, renamed):
    rec = aliased_sex_answer(renamed)
    asked, answers, state = edit_aliased_answer(app, renamed, rec, clear=False)
    # Asked again under the question's id now, with the new answer chosen, as a first answer is.
    assert [q.qid for q in asked] == [SEX_NOW] and answers == {SEX_NOW: SEX_RECORD}
    lines = aq.keep(renamed, 1, rec.family, asked, answers, state["changed"], state["cleared"], now=LATER)
    assert lines == [f"Answer changed: Which sex? -- {SEX_RECORD} (was: {SEX_KEEP})"]
    # The new answer replaces the one kept under the older name: one answer, used for the question now.
    assert aq.answered(renamed, 1) == {SEX_NOW: SEX_RECORD}
    assert [(r.ident, r.answer, r.matches) for r in aq.listing(renamed, 1, rec)] == [(SEX_NOW, SEX_RECORD, True)]
    assert aq.aliases(renamed, 1) == {("Snap", 11, 48): ("Snip", 11, 48)}


def test_an_answer_kept_under_an_older_name_is_cleared(app, renamed):
    rec = aliased_sex_answer(renamed)
    asked, answers, state = edit_aliased_answer(app, renamed, rec, clear=True)
    assert [q.qid for q in asked] == [SEX_NOW] and answers == {SEX_NOW: rc.DONT_KNOW}
    lines = aq.keep(renamed, 1, rec.family, asked, answers, state["changed"], state["cleared"], now=LATER)
    assert lines == [f"Answer cleared (asked again): Which sex? -- was: {SEX_KEEP}"]
    assert aq.answered(renamed, 1) == {} and aq.listing(renamed, 1, rec) == []
