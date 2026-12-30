"""Asking the player about the read-only reconciliation's contradictions, and Answered questions
(src/vf2_answered_questions.py, Repair Saves & Logs in vf2_tools_gui.py; the Virtual Families 1 patcher's
tests/test_answered_questions.py; the Virtual Villagers patcher's
src/vv_answered_questions.py, its Repair Saves & Logs questions and its Answered questions section).

An answer other than "Don't know" is kept in the slot's own Log Decisions file and never asked again; it may be changed
or cleared (asked again) in Answered questions. Keeping an answer never changes the save, its copies or a log: only that
file is written, and the Run Log lists every answer kept, changed or cleared. (Repair Saves & Logs carries out one
answer before keeping it, "give the name back": tests/test_name_answers.py.)

Every save, log and folder here is synthetic, built in tmp_path; no real save, game or process is touched.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_answered_questions as aq  # noqa: E402
import vf2_reconcile as rc  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_close_check import dialog_info  # noqa: E402
from test_log_tools import BIRTH, Processes, folder, history_file, history_text, tree  # noqa: E402,F401
from test_reconcile import before, family, make_folder, person, save, state, write_log  # noqa: E402,F401

E = rc.E

NOW = datetime(2026, 12, 13, 10, 20, 30)
LATER = datetime(2026, 12, 14, 9, 0, 0)
RENAME = "rename|Cid|13|14|Zed"
KEEP_ZED = "Keep as is: Zed is right (I renamed them)"
GIVE_BACK = "Cid is right (give the name back)"


@pytest.fixture
def renamed(family):
    """The family with one contradiction: the log says Cid, the save says Zed (the same looks, no rename record)."""
    (family / r.save_file_name(1)).write_bytes(save({"Zed": dict(sex=1, head=13, body=14)}))
    return family


def ask(folder):
    rec = rc.reconcile(folder, 1)
    return rec, aq.questions(rec)


# ------------------------------------------------------------------ asking and keeping

def test_each_question_is_asked_with_its_choices_and_dont_know(renamed):
    rec, asked = ask(renamed)
    assert [q.qid for q in asked] == [RENAME]
    assert asked[0].options_en == [KEEP_ZED, GIVE_BACK, rc.DONT_KNOW]
    assert asked[0].text.startswith("1. The Family History log says Cid; the save says Zed")
    assert aq.held_back(rec) == {} and aq.count(renamed, 1) == 0


def test_an_answer_is_kept_and_never_asked_again(renamed):
    rec, asked = ask(renamed)
    lines = aq.keep(renamed, 1, rec.family, asked, {RENAME: KEEP_ZED}, now=NOW)
    assert lines == [f"Answered: {asked[0].english} -- {KEEP_ZED}"]
    path = aq.path(renamed, 1)
    assert path == (renamed / "Virtual Families 2 Patcher" / "Save 1" / "Data" / "Log Checks"
                    / "Virtual Families 2 Log Decisions - Save 1.json")
    kept = json.loads(path.read_bytes().decode("utf-8"))
    assert kept == {"version": 1, "decisions": [{
        "kind": "reconcile", "family": "Testfamily", "field": RENAME, "question": asked[0].english,
        "options": [KEEP_ZED, GIVE_BACK], "verdict": KEEP_ZED, "edited": False, "date": "2026-12-13 10:20:30"}]}
    assert not list(path.parent.glob("*.tmp")), "written through a temporary file moved into place"
    again = rc.reconcile(renamed, 1)
    assert again.questions == [] and [f.qid for f in again.answered] == [RENAME]
    assert again.answered[0].text(E).endswith(f'You answered: "{KEEP_ZED}".')
    assert again.summary(E).startswith("Reconciliation (read-only): nothing lost, no contradiction")
    assert aq.answered(renamed, 1) == {RENAME: KEEP_ZED} and aq.count(renamed, 1) == 1


def test_dont_know_is_never_kept_and_is_asked_again(renamed):
    rec, asked = ask(renamed)
    assert aq.keep(renamed, 1, rec.family, asked, {RENAME: rc.DONT_KNOW}, now=NOW) == []
    assert not aq.path(renamed, 1).exists(), "nothing to keep: nothing written"
    assert [q.qid for q in rc.reconcile(renamed, 1).questions] == [RENAME]


def test_an_answer_that_is_not_one_of_the_choices_is_not_kept(renamed):
    rec, asked = ask(renamed)
    assert aq.keep(renamed, 1, rec.family, asked, {RENAME: "Something else"}, now=NOW) == []
    assert not aq.path(renamed, 1).exists()


def test_answering_never_changes_the_save_or_a_log(renamed):
    """Read-only toward the save, its copies and every log: the answers file is the only file written."""
    (renamed / r.save_file_name(21)).write_bytes(save({"Cid": dict(sex=1, head=13, body=14)}, earlier=3600))
    before = state(renamed)
    rec, asked = ask(renamed)
    aq.keep(renamed, 1, rec.family, asked, {RENAME: GIVE_BACK}, now=NOW)
    after = state(renamed)
    assert after.pop(aq.path(renamed, 1)) and after == before
    # keep() only keeps "give the name back": the save still says Zed (Repair Saves & Logs carries it out first,
    # vf2_answered_questions.answer: tests/test_name_answers.py)
    assert rc.reconcile(renamed, 1).answered[0].answer == GIVE_BACK
    assert b"Zed" in (renamed / r.save_file_name(1)).read_bytes()


# ------------------------------------------------------------------ Answered questions

def test_answered_questions_lists_each_answer_and_whether_it_matches_now(renamed):
    rec, asked = ask(renamed)
    aq.keep(renamed, 1, rec.family, asked, {RENAME: KEEP_ZED}, now=NOW)
    rows = aq.listing(renamed, 1, rc.reconcile(renamed, 1))
    assert [(r.ident, r.answer, r.date, r.matches) for r in rows] == [(RENAME, KEEP_ZED, "2026-12-13 10:20:30", True)]
    assert rows[0].options == [KEEP_ZED, GIVE_BACK] and rows[0].live is not None
    assert rows[0].status(E) == "Matches a question now: your answer is used, and the question is not asked."
    # The question gone (the save now agrees): kept, shown with its own words, and said to match none.
    (renamed / r.save_file_name(1)).write_bytes(save({"Cid": dict(sex=1, head=13, body=14)}))
    gone = aq.listing(renamed, 1, rc.reconcile(renamed, 1))
    assert [(r.text, r.matches, r.live) for r in gone] == [(asked[0].english, False, None)]
    assert gone[0].status(E).startswith("No longer matches any question now")


def test_an_answer_is_changed_and_the_change_is_logged(renamed):
    rec, asked = ask(renamed)
    aq.keep(renamed, 1, rec.family, asked, {RENAME: KEEP_ZED}, now=NOW)
    lines = aq.keep(renamed, 1, rec.family, [], {}, changed={RENAME: GIVE_BACK}, now=LATER)
    assert lines == [f"Answer changed: {asked[0].english} -- {GIVE_BACK} (was: {KEEP_ZED})"]
    assert aq.answered(renamed, 1) == {RENAME: GIVE_BACK}
    assert aq.listing(renamed, 1)[0].date == "2026-12-14 09:00:00"


def test_a_question_asked_again_with_a_new_answer_replaces_the_old_one(renamed):
    """A held-back question changed in Answered questions is asked again in Repair with the new answer chosen (the
    Virtual Villagers patcher's way): kept as a first answer is, one answer per question."""
    rec, asked = ask(renamed)
    aq.keep(renamed, 1, rec.family, asked, {RENAME: KEEP_ZED}, now=NOW)
    live = aq.held_back(rc.reconcile(renamed, 1))[RENAME][0]
    lines = aq.keep(renamed, 1, rec.family, [live], {RENAME: GIVE_BACK}, now=LATER)
    assert lines == [f"Answer changed: {asked[0].english} -- {GIVE_BACK} (was: {KEEP_ZED})"]
    assert len(aq.load(renamed, 1)) == 1 and aq.answered(renamed, 1) == {RENAME: GIVE_BACK}


def test_a_cleared_answer_is_asked_again(renamed):
    rec, asked = ask(renamed)
    aq.keep(renamed, 1, rec.family, asked, {RENAME: KEEP_ZED}, now=NOW)
    lines = aq.keep(renamed, 1, rec.family, [], {}, cleared={RENAME}, now=LATER)
    assert lines == [f"Answer cleared (asked again): {asked[0].english} -- was: {KEEP_ZED}"]
    assert aq.load(renamed, 1) == [] and aq.count(renamed, 1) == 0
    assert [q.qid for q in rc.reconcile(renamed, 1).questions] == [RENAME]


def test_an_unreadable_file_is_set_aside_never_written_over(renamed):
    rec, asked = ask(renamed)
    path = aq.path(renamed, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{not json")
    assert aq.answered(renamed, 1) == {} and [q.qid for q in rec.questions] == [RENAME]
    with pytest.raises(OSError, match="could not be read"):
        aq.keep(renamed, 1, rec.family, [], {}, cleared={RENAME}, now=NOW)
    assert path.read_bytes() == b"{not json", "a change or a clear never rewrites it"
    aq.keep(renamed, 1, rec.family, asked, {RENAME: KEEP_ZED}, now=NOW)
    assert (path.parent / (path.name + ".unreadable")).read_bytes() == b"{not json"
    assert aq.answered(renamed, 1) == {RENAME: KEEP_ZED}


# ------------------------------------------------------------------ Repair Saves & Logs

def stranger(folder) -> None:
    """A Birth record of someone nowhere in the save (possibly lost), dated after the save (the save behind the log):
    two questions, nothing to repair."""
    history_file(folder).write_bytes(history_text(BIRTH.replace("Head: 11\r\n    Body: 48", "Head: 99\r\n    Body: 98")
                                                  .format(name="Zelda")))


@pytest.fixture
def app(tmp_path, folder, monkeypatch):
    """The patcher's window, its Tools tab's Repair Saves & Logs at `folder` (tests/test_close_check.py's)."""
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no display available for Tk ({error})")
    root.withdraw()
    window = gui.VF2PatcherGUI(root)
    window._run_with_wait = lambda message, work, keep_open=False: work()
    shown = []
    for name in ("showinfo", "showerror"):
        monkeypatch.setattr(tools.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a)))
    window.shown = shown
    yield window
    root.destroy()


def checklist_of(app, folder):
    dialog = app.repair_saves_and_logs()
    checklist = app._repair_logs(dialog, folder, dialog_info(dialog))
    for _fix_id, var in checklist._vf2_ticks:
        var.set(False)                  # only the answers
    return dialog, checklist


def test_repair_asks_the_questions_and_keeps_only_the_answers(app, folder):
    stranger(folder)
    dialog, checklist = checklist_of(app, folder)
    assert [q.qid for q in checklist._vf2_asked] == ["lost|('Zelda', 99, 98)|log",
                                                     "save-behind-logs|2026-10-24 12:34:56"]
    assert str(checklist._vf2_questions_button.cget("text")) == "Answer the 2 question(s)…"
    assert str(checklist._vf2_answered_button.cget("text")) == "Answered questions (0)…"
    assert "disabled" in checklist._vf2_answered_button.state()
    before = tree(folder)
    # Answer the questions...: "Don't know" chosen until another answer is picked; Cancel keeps nothing.
    answers = checklist._vf2_answer_questions()
    (question, var), _second = answers._vf2_choices.values()
    assert var.get() == "Don't know (leave it)" and question.options[-1] == "Don't know (leave it)"
    var.set(question.options[0])
    answers._vf2_close()
    assert set(checklist._vf2_answers.values()) == {rc.DONT_KNOW}
    answers = checklist._vf2_answer_questions()
    next(iter(answers._vf2_choices.values()))[1].set(question.options[0])
    answers._vf2_keep()
    checklist._vf2_start()
    # The answers file, and the Family History log's "Repaired" record of the answers (the Virtual Villagers
    # patcher's Repairs log record), after the backup the Virtual Villagers patcher's Repair always makes first
    # (vv_log_tools.approve_repair): the save and every other file as they were.
    after = tree(folder)
    assert set(after) - set(before) == {"Virtual Families 2 Patcher/Save 1/Data/Log Checks/"
                                        "Virtual Families 2 Log Decisions - Save 1.json"}
    assert all(after[name] == data for name, data in before.items()
               if "/Logs/Reconciliation/" not in name and "/Family History/" not in name), \
        "only the picker's own report and the Repaired record may be written"
    history = "Virtual Families 2 Patcher/Save 1/Logs/Family History/Family History 1.txt"
    assert after[history].startswith(before[history])
    assert b"] Repaired 1\r\n  Checked: " in after[history][len(before[history]):]
    assert (folder / sb.BACKUPS_FOLDER).is_dir(), "backed up first, as the Virtual Villagers patcher's Repair"
    assert not list((folder / sb.BACKUPS_FOLDER).rglob("Virtual Families 2 Log Decisions - Save 1.json"))
    assert aq.answered(folder, 1) == {"lost|('Zelda', 99, 98)|log": question.options_en[0]}
    assert app.shown[-1][0] == "showinfo" and app.shown[-1][1][1].startswith("Backup: ")
    assert "questions you answered: 1" in app.shown[-1][1][1]
    assert app.status_var.get() == ("Repair Saves & Logs: Lorsieab2: 1 answer(s) kept, changed or cleared; the save "
                                    "was not changed.")
    log = app.log_text.get("1.0", "end")
    assert "the reconciliation's answers, kept in Virtual Families 2 Patcher" in log
    assert f"  Answered: {question.english[:160]} -- {question.options_en[0]}" in log
    dialog.destroy()


def test_repair_with_nothing_ticked_and_nothing_answered_only_backs_up(app, folder):
    # The Virtual Villagers patcher's Repair always runs, whatever is ticked (vv_log_tools.approve_repair backs the
    # save folder up first): the backup, and nothing else written.
    stranger(folder)
    dialog, checklist = checklist_of(app, folder)
    before = tree(folder)
    checklist._vf2_start()
    assert app.shown[-1][0] == "showinfo" and app.shown[-1][1][1].startswith("Backup: ")
    assert not aq.path(folder, 1).exists() and (folder / sb.BACKUPS_FOLDER).is_dir()
    assert {k: v for k, v in tree(folder).items() if "/Logs/Reconciliation/" not in k} == \
        {k: v for k, v in before.items() if "/Logs/Reconciliation/" not in k}
    dialog.destroy()


def answer_first(checklist):
    answers = checklist._vf2_answer_questions()
    question, var = next(iter(answers._vf2_choices.values()))
    var.set(question.options[0])
    answers._vf2_keep()
    return question


def test_a_ticked_repair_that_turns_out_empty_still_backs_up_and_keeps_the_answers(app, folder):
    """The Virtual Villagers patcher's Repair has no "nothing to repair" refusal: a ticked repair with nothing left to
    do is a Repair all the same, backed up first, and the answers are kept."""
    stranger(folder)
    dialog, checklist = checklist_of(app, folder)
    question = answer_first(checklist)
    var = checklist._vf2_ticks[0][1].__class__(master=checklist, value=True)
    checklist._vf2_ticks.append(("cut_names", var))                     # nothing to restore
    checklist._vf2_start()
    assert app.shown[-1][0] == "showinfo", app.shown[-1]
    assert (folder / sb.BACKUPS_FOLDER).is_dir() and len(sb.list_backups(folder)) == 1
    assert aq.answered(folder, 1) == {"lost|('Zelda', 99, 98)|log": question.options_en[0]}
    dialog.destroy()


def test_a_failed_backup_keeps_neither_the_answers_nor_the_setting(app, folder, monkeypatch):
    import vf2_number_names as nn
    stranger(folder)
    dialog, checklist = checklist_of(app, folder)
    answer_first(checklist)
    checklist._vf2_number_auto.set(False)

    def broken(*args, **kwargs):
        raise sb.BackupError("the disk is full")

    monkeypatch.setattr(sb, "copy_save_folder", broken)
    before = tree(folder)
    checklist._vf2_start()
    assert app.shown[-1][0] == "showerror" and "the disk is full" in app.shown[-1][1][1]
    assert not aq.path(folder, 1).exists() and aq.answered(folder, 1) == {}
    assert nn.read_auto(folder, 1) is True and not nn.setting_path(folder, 1).exists()
    assert {k: v for k, v in tree(folder).items() if "/Logs/Reconciliation/" not in k} == \
        {k: v for k, v in before.items() if "/Logs/Reconciliation/" not in k}
    dialog.destroy()


def test_answered_questions_changes_and_clears_answers_in_repair(app, folder):
    stranger(folder)
    rec = rc.reconcile(folder, 1)
    asked = aq.questions(rec)
    aq.keep(folder, 1, rec.family, asked, {q.qid: q.options_en[0] for q in asked}, now=NOW)
    dialog, checklist = checklist_of(app, folder)
    assert checklist._vf2_asked == [] and checklist._vf2_questions_button.winfo_manager() == ""
    assert str(checklist._vf2_answered_button.cget("text")) == "Answered questions (2)…"
    window = checklist._vf2_answered_list()
    assert sorted(r.ident for r in window._vf2_rows) == sorted(q.qid for q in asked)
    assert all(r.matches for r in window._vf2_rows)
    lost, behind = (next(r for r in window._vf2_rows if r.ident == q.qid) for q in asked)
    window._vf2_clears[lost.ident].set(True)            # cleared: asked again
    window._vf2_keep()
    # The cleared question is back among Answer the questions, at "Don't know".
    assert [q.qid for q in checklist._vf2_asked] == [lost.ident]
    assert checklist._vf2_answers[lost.ident] == rc.DONT_KNOW
    assert str(checklist._vf2_questions_button.cget("text")) == "Answer the 1 question(s)…"
    assert checklist._vf2_questions_button.winfo_manager() == "pack"
    before = {k: v for k, v in tree(folder).items() if "Log Decisions" not in k and "/Reconciliation/" not in k
              and "/Family History/" not in k}
    checklist._vf2_start()
    assert aq.answered(folder, 1) == {behind.ident: behind.answer}
    assert "Answer cleared (asked again): " in app.log_text.get("1.0", "end")
    assert {k: v for k, v in tree(folder).items() if "Log Decisions" not in k and "/Reconciliation/" not in k
            and "/Family History/" not in k} == before
    # The clear is in the Family History log's "Repaired" record too (VV: src/vv_log_tools.py:660-662).
    history = folder / "Virtual Families 2 Patcher/Save 1/Logs/Family History/Family History 1.txt"
    assert "\r\n  Answer cleared (asked again): " in history.read_bytes().decode("utf-8").split("] Repaired 1")[1]
    assert [q.qid for q in rc.reconcile(folder, 1).questions] == [lost.ident]
    dialog.destroy()


def test_answered_questions_reopened_shows_the_pending_answer_and_can_put_it_back(app, tmp_path):
    """An answer changed in Answered questions shows changed when the window is opened again before Repair, and choosing
    the answer that was kept puts everything back: nothing is asked again and nothing is pending."""
    import tkinter as tk
    from types import SimpleNamespace
    (tmp_path / "other").mkdir()                       # the log says Cid, the save says Zed (as `renamed`)
    renamed = make_folder(tmp_path / "other", save({"Zed": dict(sex=1, head=13, body=14)}))
    when = before(renamed)
    write_log(renamed, person("Marriage", 1, when, "Married", "Bob", "Male", 2, 2)
              + person("Birth", 1, when, "Child", "Cid", "Female", 13, 14))
    rec, questions = ask(renamed)
    aq.keep(renamed, 1, rec.family, questions, {RENAME: KEEP_ZED}, now=NOW)
    rec = rc.reconcile(renamed, 1)
    parent = tk.Toplevel(app.root)
    parent.withdraw()
    asked, answers, pending = [], {}, {"changed": {}, "cleared": set(), "asked_again": set()}

    def reopen():
        return app._answered_questions_dialog(parent, renamed, SimpleNamespace(slot=1, name=b"Smith"), rec, asked,
                                              answers, pending)
    window = reopen()
    window._vf2_choices[RENAME].set(GIVE_BACK)
    window._vf2_keep()
    assert answers == {RENAME: GIVE_BACK} and [q.qid for q in asked] == [RENAME]
    window = reopen()
    assert window._vf2_choices[RENAME].get() == GIVE_BACK
    window._vf2_keep()                                                     # kept again as it is: still pending
    assert answers == {RENAME: GIVE_BACK} and [q.qid for q in asked] == [RENAME]
    window = reopen()
    window._vf2_choices[RENAME].set(KEEP_ZED)
    window._vf2_keep()
    assert (asked, answers, pending) == ([], {}, {"changed": {}, "cleared": set(), "asked_again": set()})
    parent.destroy()


def test_a_clear_taken_back_before_repair_asks_nothing(app, folder):
    stranger(folder)
    rec = rc.reconcile(folder, 1)
    asked = aq.questions(rec)
    aq.keep(folder, 1, rec.family, asked, {q.qid: q.options_en[0] for q in asked}, now=NOW)
    dialog, checklist = checklist_of(app, folder)
    window = checklist._vf2_answered_list()
    row = window._vf2_rows[0]
    window._vf2_clears[row.ident].set(True)
    window._vf2_keep()
    assert checklist._vf2_questions_button.winfo_manager() == "pack"
    window = checklist._vf2_answered_list()
    assert window._vf2_clears[row.ident].get() and window._vf2_choices[row.ident].get() == row.shown(row.answer)
    window._vf2_clears[row.ident].set(False)
    window._vf2_keep()
    assert checklist._vf2_asked == [] and row.live.qid not in checklist._vf2_answers
    assert checklist._vf2_answered_state == {"changed": {}, "cleared": set(), "asked_again": set()}
    assert checklist._vf2_questions_button.winfo_manager() == ""
    dialog.destroy()


def test_answered_questions_cancel_changes_nothing(app, folder):
    stranger(folder)
    rec = rc.reconcile(folder, 1)
    asked = aq.questions(rec)
    aq.keep(folder, 1, rec.family, asked, {asked[0].qid: asked[0].options_en[0]}, now=NOW)
    dialog, checklist = checklist_of(app, folder)
    window = checklist._vf2_answered_list()
    window._vf2_clears[asked[0].qid].set(True)
    window._vf2_close()
    assert checklist._vf2_answered_state == {"changed": {}, "cleared": set(), "asked_again": set()}
    assert [q.qid for q in checklist._vf2_asked] == [asked[1].qid]
    dialog.destroy()


@pytest.mark.parametrize("percent", [100, 125, 150])
def test_the_answer_windows_fit(tmp_path, percent):
    """The checklist, Answer the questions... and Answered questions... at 100%, 125% and 150%: nothing overlaps or is
    cut off (tests/test_gui_window_layout.py's patcher and check)."""
    import tkinter as tk
    import test_gui_window_layout as layout
    try:
        p = layout.Patcher(tmp_path, layout.SCALINGS[percent])
    except tk.TclError as error:
        pytest.skip(f"no display available for Tk ({error})")
    try:
        stranger(p.folder)
        rec = rc.reconcile(p.folder, 1)
        asked = aq.questions(rec)
        aq.keep(p.folder, 1, rec.family, asked[:1], {asked[0].qid: asked[0].options_en[0]}, now=NOW)
        dialog = p.app.repair_saves_and_logs()
        checklist = p.app._repair_logs(dialog, p.folder, dialog_info(dialog))
        for window in (checklist, checklist._vf2_answer_questions(), checklist._vf2_answered_list()):
            p.root.update()
            assert not layout.layout_problems(window), window.title()
            if window is not checklist:
                window._vf2_close()
    finally:
        p.close()


def test_answers_kept_at_once_are_all_kept_and_no_temporary_file_is_left(tmp_path):
    """Four keeps of one save's answers released together by a barrier, many rounds: no error, every answer kept
    (none lost to another keep's write) and no temporary file left."""
    import threading
    for round_ in range(25):
        folder = tmp_path / f"Round {round_}"
        barrier, errors = threading.Barrier(4), []

        def answer(k: int) -> None:
            q = aq.Question(f"q{k}", f"Question {k}?", ["Yes", "No"], f"Question {k}?", ["Yes", "No"])
            try:
                barrier.wait()
                aq.keep(folder, 1, "Zed", [q], {q.qid: "Yes"}, now=NOW)
            except BaseException as exc:            # noqa: BLE001 (any error fails the test, below)
                errors.append(exc)

        threads = [threading.Thread(target=answer, args=(k,)) for k in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert errors == []
        assert aq.answered(folder, 1) == {f"q{k}": "Yes" for k in range(4)}
        assert [p.name for p in folder.rglob("*.tmp")] == []


def test_a_failed_write_removes_only_its_own_temporary_file(tmp_path, monkeypatch):
    """A write that fails leaves the answers file as it was and removes its own temporary file, never another one."""
    q = aq.Question("q", "Question?", ["Yes", "No"], "Question?", ["Yes", "No"])
    aq.keep(tmp_path, 1, "Zed", [q], {"q": "Yes"}, now=NOW)
    target = aq.path(tmp_path, 1)
    before = target.read_bytes()
    other = target.with_name(target.name + ".tmp")
    other.write_bytes(b"another write's")

    def refuse(*_args):
        raise PermissionError("refused")

    monkeypatch.setattr(aq.os, "replace", refuse)
    with pytest.raises(PermissionError):
        aq.keep(tmp_path, 1, "Zed", [q], {"q": "No"}, now=NOW)
    monkeypatch.undo()
    assert target.read_bytes() == before
    assert sorted(p.name for p in target.parent.iterdir()) == sorted([target.name, other.name])
    assert other.read_bytes() == b"another write's"
