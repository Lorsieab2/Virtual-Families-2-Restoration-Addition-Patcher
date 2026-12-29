"""Answered questions: the read-only reconciliation's questions the player answered, kept per save slot and never asked
again (the Virtual Villagers patcher's src/vv_answered_questions.py, and its Log Decisions file,
src/vv_log_decisions.py, for Virtual Families 2; the Virtual Families 1 patcher's patcher/vf1_answered_questions.py,
on Virtual Families 2's own files).

The Virtual Villagers patcher's owner (v1.35.80): "once I answer a question it shouldn't be asked again (goes to an
answered questions section where I can change the answer)".

ASKED. Repair Saves & Logs asks every question the reconciliation (vf2_reconcile) finds, with its choices and "Don't
know (leave it)", which stays chosen until the player picks another; and, beside them, the question its checklist's
"Babies lost with their mother" row asks (vf2_log_tools LostQuestion, `log_questions`; the Virtual Villagers patcher's
plan_lost question, with its "Don't know (add nothing)"), kept here the same way. "Don't know" -- any answer that
begins "Don't know" -- is never kept: it is the only answer that is asked again. Any other answer is kept when Repair
is pressed, and the question is not asked again: the reconciliation shows it as a note, "You answered: ...".

THE FILE. One per save slot, the patcher's own (the game never reads it):

    <save folder>\\Patcher\\Save <N>\\Log Decisions.json, or the longer
    <save folder>\\Virtual Families 2 Patcher\\Save <N>\\Data\\Log Checks\\
        Virtual Families 2 Log Decisions - Save <N>.json

UTF-8 JSON, as the Virtual Villagers patcher's Log Decisions file:

    {"version": 1,
     "decisions": [
       {"kind": "reconcile", "family": "<the family's name>", "field": "<the question's id>",
        "question": "<its words>", "options": ["<its choices>"], "verdict": "<the answer>",
        "edited": false, "date": "2026-12-13 10:20:30"},
       {"kind": "answered_alias", "family": "<the family's name>", "name": "<old name>", "head": 26, "body": 8,
        "field": "<the name given back>", "verdict": "renamed", "edited": false, "date": "2026-12-14 10:00:00"}]}

(the words in English, as the logs are). A later answer to the same question replaces the earlier one. Written
through a temporary file moved into place; a file that cannot be read is taken as holding no answer, is never
rewritten by a change or a clear, and is moved aside (".unreadable") before a new answer is written, so what it held
may still be recovered by hand.

ANSWERED QUESTIONS (Repair Saves & Logs) lists every answer kept, newest first, with its date and whether it matches a
question now (`listing`). The player may change an answer or clear it (asked again). Nothing is written until Repair
is pressed (`keep`); the Run Log lists every answer kept, changed or cleared.

CARRIED OUT (the owner's answer to Q59, 2026-12-14: "carry out name answers like VV. Back up first, then apply the
answer to the save and the logs, matching VV's code"). One answer changes more than this file, as in the Virtual
Villagers patcher (src/vv_log_tools.py approve_repair, src/vv_reconcile.py remember and give_names_back):
"<the record's name> is right (give the name back)", to a "rename" question, gives that family member the name back
(`answer`, `give_names_back`), in the Virtual Villagers patcher's order:
  0. nothing is done while the game runs (GameRunningError: no answer kept);
  1. the save folder is backed up first: in Repair Saves & Logs, the one backup that Repair made first, "(before
     repair)", and no other (one backup per Repair, as the Virtual Villagers patcher's: the VF chat's parity call,
     2026-12-17); only when no Repair backup is handed in, its own "Before Names" (VV: vv_last_names.apply with
     its BACKUP_LABEL); the rename refused while the game runs;
  2. a living family member at home gets the name back through the Last Names machinery
     (vf2_tree_last_names.give_names; VV: vv_last_names.plan_renames and apply): the save, the data files matched to it
     again, every Family History line naming them with their looks, the Family Tree Maker's files, the Names file (a
     long name) and the Last Names file, every file read back and all put back on a failure; one "Renamed" record per
     person, How GIVE_BACK_HOW. Anyone else gets it in the Family History log, never a Death or Left Home record, and
     in the save only as the father's or mother's name in each living child's record at home, and as the father a
     living mother at home is expecting by, that names them by name and looks; their own records are untouched
     (vf2_tree_last_names.give_names_in_logs; VV: plan_renames with dead=False renames only the living in the save,
     but every living villager's parent and expecting-father names that name the renamed person, and skips Death,
     Disappeared and Epitaph records; the owner's answer to Q59, "Match VV", and its follow-up), How
     GIVE_BACK_PARENTS_HOW with an "In the save" line per field changed, or GIVE_BACK_LOGS_HOW when no field named
     them;
  3. only then is every answer kept (`keep`), each name given back with it as an alias entry (ALIAS_KIND, VV's
     _plan_answers), so an answer follows the family member it renamed (canon_qid). A rename that fails keeps no
     answer, so every question is asked again (VV: "a failed rename keeps no answer");
  4. every answer kept, changed or cleared is written in the Family History log's "Repaired" record (repaired_record:
     the Virtual Villagers patcher's Repairs log record of its answers).
Every other answer changes nothing in the save. The Babies lost with their mother row's answers change only the
Family History log: the babies are added by the Repair the answer was given in (vf2_log_tools.repair with the
answers), before the answer is kept. (Until 2026-12-14 this said: "Answering never changes the save, its copies or a
log: this file is the only one written. An answer such as "give the name back" is kept, not carried out (the Virtual
Villagers patcher renames; this reconciliation only reads)." The owner's answer to Q59 changed that.)
"""
from __future__ import annotations

import ast
import itertools
import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_long_paths as lp
import vf2_save_layout as layout
from vf2_reconcile import E, T   # the words, built as the reconciliation builds its own (English)

KIND = "reconcile"                  # vf2_reconcile.DECISION_KIND: the Virtual Villagers patcher's kind
VERSION = 1
FOLDER = "Log Checks"
NAME = "Virtual Families 2 Log Decisions - Save {slot}.json"
PAGE = 40                           # rows per page of Answered questions (the Virtual Villagers patcher's)
SHORT = 160                         # a question's words in a Run Log line, at most


def path(folder: Path, slot: int) -> Path:
    """<save folder>\\Patcher\\Save <N>\\Log Decisions.json, or its longer place "Virtual Families 2 Patcher\\
    Save <N>\\Data\\Log Checks\\<NAME>" (vf2_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Data", FOLDER, NAME.format(slot=slot))


def dont_know(answer: str | None) -> bool:
    """No answer, or a "Don't know" (the only answer asked again)."""
    return not answer or answer.strip().lower().startswith("don't know")


def _read(target: Path) -> list[dict] | None:
    """The file's answers: [] when it is not there, None when it is there and cannot be read."""
    file = lp.long_path(target)
    if not file.is_file():
        return []
    try:
        data = json.loads(file.read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("decisions"), list):
        return None
    return [d for d in data["decisions"] if isinstance(d, dict)]


def load(folder: Path, slot: int) -> list[dict]:
    """Every answer kept for the slot (an unreadable file holds none). Reads only."""
    return [d for d in _read(path(folder, slot)) or [] if d.get("kind") == KIND and isinstance(d.get("field"), str)]


def answered(folder: Path, slot: int) -> dict[str, str]:
    """{question id: the answer kept (its English)}, the latest of each; never a "Don't know". Reads only."""
    out: dict[str, str] = {}
    for d in sorted(load(folder, slot), key=lambda d: str(d.get("date", ""))):
        verdict = d.get("verdict")
        if isinstance(verdict, str) and not dont_know(verdict):
            out[d["field"]] = verdict
    return out


def count(folder: Path, slot: int) -> int:
    """How many answers the slot's file keeps. Reads only."""
    return len(answered(folder, slot))


# The renames the answers made ("give the name back"), kept in the same file so that every answer follows its family
# member, as the Virtual Villagers patcher keeps its own renames in its Log Decisions file (src/vv_log_decisions.py
# ALIAS_KIND, written by src/vv_last_names.py _plan_answers): {"kind": "answered_alias", "family": <the family>,
# "name": <old name>, "head": h, "body": b, "field": <new name>, "verdict": "renamed", "edited": false, "date": ...}.
# Only ever added. A reader that knows only the kind "reconcile" (load) passes over them, so every file stays readable.
ALIAS_KIND = "answered_alias"
_KEY_IN_ID = re.compile(r"\((?:'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"), (?:-?\d+|None), (?:-?\d+|None)\)")


def _aliases_of(decisions: list[dict]) -> dict[tuple, tuple]:
    out = {}
    for d in decisions:
        if d.get("kind") == ALIAS_KIND and isinstance(d.get("name"), str) and isinstance(d.get("field"), str):
            out[(d["name"], d.get("head"), d.get("body"))] = (d["field"], d.get("head"), d.get("body"))
    return out


def aliases(folder: Path, slot: int) -> dict[tuple, tuple]:
    """(old name, head, body) -> (new name, head, body), from the renames the slot's file keeps (VV's
    vv_log_decisions.aliases). Reads only; an unreadable file keeps none."""
    return _aliases_of(_read(path(folder, slot)) or [])


def forward(who: tuple, renamed: dict[tuple, tuple]) -> tuple:
    """``who`` (name, head, body) under the latest name the renames gave them, a chain followed (a loop stops where it
    began): VV's vv_log_decisions.forward."""
    seen = {who}
    while who in renamed:
        who = renamed[who]
        if who in seen:
            break
        seen.add(who)
    return who


def canon_qid(qid: str, renamed: dict[tuple, tuple]) -> str:
    """A question id with every family member it names ((name, head, body)) under the latest name the renames gave
    them, so an answer follows its family member (VV's vv_reconcile._canon_qid)."""
    if not renamed:
        return qid

    def one(m: re.Match) -> str:
        try:
            who = ast.literal_eval(m.group(0))
        except (ValueError, SyntaxError):
            return m.group(0)
        return repr(forward(tuple(who), renamed))
    return _KEY_IN_ID.sub(one, qid)


# ---------------------------------------------------------------------------
# The questions, as Repair Saves & Logs asks them
# ---------------------------------------------------------------------------

@dataclass
class Question:
    """One question to ask: its words and choices in the window's language, and their English (kept in the file)."""
    qid: str
    text: str
    options: list[str]
    english: str
    options_en: list[str]
    rename: tuple | None = None     # a "rename" question's vf2_reconcile.Finding.rename: whom give_names_back renames
    label: str | None = None        # the checklist row that asks it (None: the reconciliation)

    @property
    def default(self) -> str:
        """The answer chosen until the player picks another: its "Don't know"."""
        return next((o for o in self.options_en if dont_know(o)), "Don't know (leave it)")

    def english_of(self, shown: str) -> str:
        """The English of the choice shown (a choice that is not one: as it is)."""
        return self.options_en[self.options.index(shown)] if shown in self.options else shown

    def shown_of(self, english: str) -> str:
        return self.options[self.options_en.index(english)] if english in self.options_en else english


def _question(f, text, tr=T) -> Question:
    return Question(f.qid, text, f.choices(tr), f.question(E), f.choices(E),
                    rename=getattr(f, "rename", None))


def questions(rec, tr=T) -> list[Question]:
    """The reconciliation's questions not answered yet, numbered as its report numbers them."""
    return [_question(f, f"{n}. {f.text(tr)}", tr) for n, f in enumerate(rec.questions, 1)]


def log_questions(result, tr=T) -> list[Question]:
    """The questions Repair Saves & Logs' checklist rows ask (vf2_log_tools.CheckResult.questions, not answered yet),
    each with its row's label, as the Virtual Villagers patcher asks its kinds' questions ("<kind label>:
    <question>")."""
    import vf2_log_tools
    return [Question(q.qid, q.question(tr), q.choices(tr), q.question(E), q.choices(E),
                     label=vf2_log_tools.LOST_LABEL)
            for q in getattr(result, "questions", None) or []]


def held_back(rec, tr=T) -> dict[str, tuple[Question, str]]:
    """The questions answered before (not asked): qid -> (the question, the answer kept: its English)."""
    return {f.qid: (_question(f, f.question(tr), tr), f.answer) for f in rec.answered}


# ---------------------------------------------------------------------------
# Answered questions: every answer kept, to change or clear
# ---------------------------------------------------------------------------

@dataclass
class Row:
    ident: str                      # the question's id
    text: str                       # the question (the window's language when it matches one now)
    answer: str                     # the answer kept (its English)
    date: str
    matches: bool                   # a question found now is this one (its answer is used, and it is not asked)
    options: list[str] = field(default_factory=list)       # its choices' English (empty: it can only be cleared)
    live: Question | None = None    # the question held back now

    def shown(self, english: str) -> str:
        """A choice's English in the window's language (as kept, when the question is not found now)."""
        return self.live.shown_of(english) if self.live is not None else english

    def status(self, tr=T) -> str:
        if self.matches:
            return tr("answers.status_matches", "Matches a question now: your answer is used, and the question is "
                      "not asked.")
        return tr("answers.status_gone", "No longer matches any question now (what it was about changed); kept, "
                  "and used again if it ever comes back.")


def listing(folder: Path, slot: int, rec=None, tr=T) -> list[Row]:
    """Every answer kept for the slot, newest first; `rec` (the reconciliation now) says which match a question."""
    held = held_back(rec, tr) if rec is not None else {}
    renamed = aliases(folder, slot)
    if renamed:         # an answer kept under an older name matches its question under the new one (canon_qid)
        held = {**{canon_qid(qid, renamed): q for qid, q in held.items()}, **held}
    latest: dict[str, dict] = {}
    for d in sorted(load(folder, slot), key=lambda d: str(d.get("date", ""))):
        if isinstance(d.get("verdict"), str) and not dont_know(d["verdict"]):
            latest[d["field"]] = d
    rows = []
    for qid, d in latest.items():
        live = (held.get(qid) or held.get(canon_qid(qid, renamed)) or (None, None))[0]
        options = [o for o in d.get("options") or [] if isinstance(o, str) and not dont_know(o)]
        if live is not None:
            options = [o for o in live.options_en if not dont_know(o)]
        text = live.text if live is not None else str(d.get("question") or tr(
            "answers.question_id", "Reconciliation question {id}", id=qid))
        rows.append(Row(qid, text, d["verdict"], str(d.get("date", "")), live is not None, options, live))
    return sorted(rows, key=lambda r: r.date, reverse=True)


# ---------------------------------------------------------------------------
# Writing: only when Repair is pressed
# ---------------------------------------------------------------------------

def _set_aside(target: Path) -> None:
    """An unreadable file moved beside itself (".unreadable", numbered when taken), never written over."""
    k = 0
    while True:
        aside = target.with_name(target.name + (".unreadable" if k == 0 else f".unreadable{k}"))
        if not lp.long_path(aside).exists():
            break
        k += 1
    os.replace(lp.long_path(target), lp.long_path(aside))


# Every answers file is read, changed and written under this gate: two keeps of one save's answers (Repair Saves &
# Logs and Answered questions) never lose each other's answers or meet at a temporary file.
_GATE = threading.RLock()
_TEMPORARY = itertools.count(1)             # the temporary files' numbers, never one twice in a run (under the gate)


def _write(target: Path, decisions: list[dict]) -> None:
    """Write the answers through a temporary file of this write's own, moved into place (under _GATE, from keep). A
    write that fails removes its own temporary file, and only that one."""
    lp.long_path(target.parent).mkdir(parents=True, exist_ok=True)
    # In the file's own folder (one volume for os.replace), named for this process, thread and write.
    temporary = target.with_name(f"{target.name}.{os.getpid()}-{threading.get_ident()}-{next(_TEMPORARY)}.tmp")
    data = json.dumps({"version": VERSION, "decisions": decisions}, ensure_ascii=False, indent=1) + "\n"
    try:
        lp.long_path(temporary).write_bytes(data.replace("\n", "\r\n").encode("utf-8"))
        os.replace(lp.long_path(temporary), lp.long_path(target))
    except BaseException:
        try:
            lp.long_path(temporary).unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _short(text: str) -> str:
    return text[:SHORT]


def keep(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
         changed: dict[str, str] | None = None, cleared: set[str] | None = None,
         now: datetime | None = None, renamed: dict[tuple, str] | None = None) -> list[str]:
    """Keep the player's answers (_keep, below), the file read, changed and written under _GATE."""
    with _GATE:
        return _keep(folder, slot, family, asked, answers, changed, cleared, now, renamed)


def _keep(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
          changed: dict[str, str] | None, cleared: set[str] | None, now: datetime | None,
          renamed: dict[tuple, str] | None = None) -> list[str]:
    """Keep the player's answers: each question of `asked` answered (answers: qid -> the English of the choice) other
    than "Don't know"; `changed` (qid -> a new answer's English) and `cleared` (qids: asked again) from Answered
    questions; and `renamed` ((old name, head, body, ...) -> the new name: the names the answers gave back) as alias
    entries (ALIAS_KIND), each added once. Only this slot's answers file is written, and only when something changes.
    Returns the Run Log's lines (English). Raises OSError when nothing could be written (no answer is then kept)."""
    changed, cleared = dict(changed or {}), set(cleared or ())
    target = path(folder, slot)
    link = lp.link_in_the_way(folder, [target])
    if link is not None:
        raise OSError(f"{lp.shown_path(link)} is a link (a junction or a symbolic link) to another place, and nothing "
                      "is ever written through a link, so no answer was kept.")
    found = _read(target)
    if found is None:
        if changed or cleared:
            raise OSError(T("answers.unreadable", "{file} could not be read, so no answer was changed or cleared.",
                            file=target.name))
        _set_aside(target)
        found = []
    when = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    before = {d.get("field"): d for d in found if d.get("kind") == KIND}
    lines: list[str] = []
    out = list(found)
    for qid in sorted(cleared):
        old = before.get(qid)
        if old is None:
            continue
        out = [d for d in out if not (d.get("kind") == KIND and d.get("field") == qid)]
        lines.append(E("answers.log_cleared", "Answer cleared (asked again): {question} -- was: {answer}",
                       question=_short(str(old.get("question") or qid)), answer=old.get("verdict")))
    for qid, verdict in changed.items():
        old = before.get(qid)
        if old is None or qid in cleared or dont_know(verdict) or verdict == old.get("verdict"):
            continue
        out = [{**d, "verdict": verdict, "date": when} if d.get("kind") == KIND and d.get("field") == qid else d
               for d in out]
        lines.append(E("answers.log_changed", "Answer changed: {question} -- {answer} (was: {old})",
                       question=_short(str(old.get("question") or qid)), answer=verdict, old=old.get("verdict")))
    # An answer kept under a family member's older name is the same question as one asked under the name the renames
    # gave them (canon_qid; listing matches it through the alias): an answer to it replaces that entry (Codex on #764).
    renames = _aliases_of(found)
    for q in asked:
        verdict = answers.get(q.qid)
        if dont_know(verdict) or verdict not in q.options_en:
            continue                    # "Don't know": nothing kept, asked again
        same = canon_qid(q.qid, renames)
        older = {d.get("field") for d in out if d.get("kind") == KIND and d.get("field") != q.qid
                 and isinstance(d.get("field"), str) and d["field"] not in cleared
                 and canon_qid(d["field"], renames) == same}
        old = before.get(q.qid)
        if old is None and older:
            old = max((before[f] for f in older if f in before), key=lambda d: str(d.get("date", "")), default=None)
        if old is not None and old.get("verdict") == verdict and q.qid not in cleared:
            continue
        entry = {"kind": KIND, "family": family, "field": q.qid, "question": q.english,
                 "options": [o for o in q.options_en if not dont_know(o)], "verdict": verdict, "edited": False,
                 "date": when}
        out = [d for d in out if not (d.get("kind") == KIND and (d.get("field") == q.qid or d.get("field") in older))
               ] + [entry]
        if old is not None and q.qid not in cleared:
            lines.append(E("answers.log_changed", "Answer changed: {question} -- {answer} (was: {old})",
                           question=_short(q.english), answer=verdict, old=old.get("verdict")))
        else:
            lines.append(E("answers.log_answered", "Answered: {question} -- {answer}", question=_short(q.english),
                           answer=verdict))
    # The renames, as alias entries: one per (name, head, body), so the file never grows by a rename kept again. A new
    # one for a name replaces the older one; and a family member renamed to a name an alias of the file carries away
    # (Ann -> Beth kept, then Beth -> Ann) has that name now, so that alias goes (Codex on #773). A chain across
    # Repairs (Ann -> Beth, then Beth -> Clara) stays as its links, which forward follows to the name now.
    known = _aliases_of(out)
    fresh = {tuple(key[:3]): {"kind": ALIAS_KIND, "family": family, "name": key[0], "head": key[1], "body": key[2],
                              "field": new, "verdict": "renamed", "edited": False, "date": when}
             for key, new in sorted((renamed or {}).items(), key=lambda kv: (str(kv[0]), kv[1]))
             if new and new != key[0] and known.get(tuple(key[:3])) != (new, key[1], key[2])}
    added = list(fresh.values())
    gone = set(fresh) | {(d["field"], d["head"], d["body"]) for d in added}
    out = [d for d in out
           if not (d.get("kind") == ALIAS_KIND and (d.get("name"), d.get("head"), d.get("body")) in gone)]
    out += added
    if lines or added:
        _write(target, out)
    return lines

# ---------------------------------------------------------------------------
# Carried out: "give the name back" (the Virtual Villagers patcher's src/vv_reconcile.py remember and give_names_back)
# ---------------------------------------------------------------------------

GIVE_BACK = "(give the name back)"  # the end of the one answer carried out (vf2_reconcile's "reconcile.give_back")
# The Family History record's How (the logs are in English).
GIVE_BACK_HOW = "Repair Saves & Logs (your answer: the name given back)"
_SEX_WORD = {0: "Male", 1: "Female"}


class GiveBackError(Exception):
    """The names could not be given back: nothing was changed (or every file was put back) and no answer was kept."""


def give_backs(asked: list[Question], answers: dict[str, str]) -> dict[tuple, str]:
    """The answers carried out: each asked "rename" question answered "<the record's name> is right (give the name
    back)" -> {(the save's whole name, head, body, sex): the record's name} (the Virtual Villagers patcher's
    vv_reconcile.remember: `rename and answer.endswith("(give the name back)")`). Reads only.

    Two such answers that give one family member two different names are refused (GiveBackError) before anything
    changes, so the player chooses one: the Virtual Villagers patcher keeps the later one by question order
    (src/vv_reconcile.py remember, `renames[tuple(rename[0])] = rename[1]`), which wrote one name and kept both
    answers (Codex on #764)."""
    out: dict[tuple, str] = {}
    for q in asked:
        verdict = answers.get(q.qid)
        if q.rename is None or dont_know(verdict) or verdict not in q.options_en or not verdict.endswith(GIVE_BACK):
            continue
        name, head, body, sex, old = q.rename
        key = (name, head, body, sex)
        if out.get(key, old) != old:
            raise GiveBackError(f"The name(s) could not be given back: your answers give {name} (head {head}, body "
                                f"{body}) two names, {out[key]} and {old}. Choose one of them and answer the other "
                                "\"Don't know (leave it)\". Nothing was changed.")
        out[key] = old
    return out


def retarget(asked: list[Question], renamed: list[tuple]) -> list[Question]:
    """``asked`` with each "rename" question's family member under the name the repairs just run gave them
    (``renamed``: (old, new, age, sex, head, body) of each person renamed, vf2_log_tools.people_renamed), so "give the
    name back" still finds them after Give last names to everyone in the family tree, Restore cut names or Number
    duplicate names renamed them (the case Codex found on VF1 #307). A member is followed by name, head, body and sex,
    through every rename in turn; a member whose new name is already the record's name needs no rename: the question
    is kept as an answer only. Reads only."""
    if not renamed:
        return list(asked)
    import dataclasses
    step = {(old, head, body, sex): new for old, new, _age, sex, head, body in renamed if new != old}
    out = []
    for q in asked:
        if q.rename is None:
            out.append(q)
            continue
        name, head, body, sex, old = q.rename
        now, seen = name, set()
        while (now, head, body, _SEX_WORD.get(sex, sex)) in step and now not in seen:
            seen.add(now)
            now = step[(now, head, body, _SEX_WORD.get(sex, sex))]
        if now != name:
            q = dataclasses.replace(q, rename=None if now == old else (now, head, body, sex, old))
        out.append(q)
    return out


GIVE_BACK_LOGS_HOW = ("Repair Saves & Logs (your answer: the name given back, in the logs only: not a living family "
                      "member at home)")
GIVE_BACK_PARENTS_HOW = ("Repair Saves & Logs (your answer: the name given back, in the logs and as a parent's name in "
                         "the save: not a living family member at home)")
# The "Repaired" record of the answers (the Virtual Villagers patcher's Repairs log record: "Checked: ..." then one line
# per answer, src/vv_log_tools.py note_word_repair; its words, src/vv_log_additions.py CHECKED["reconcile"]).
ANSWERS_CHECKED = ("the read-only reconciliation's contradictions between the save, its previous save, the Family "
                   "History log and the patcher's files, and the player's answers")
ANSWERS_HOW = "Repair Saves & Logs"


class GameRunningError(OSError):
    """The game is running: no answer is kept and nothing is written (the answers go in its Family History log)."""


@dataclass
class GivenBack:
    """The names given back: the living at home in the save and the logs, the others in the logs (and as the parent's
    name in each living child's record at home, or the father a mother at home is expecting by)."""
    renames: dict                                   # vf2_last_names keys -> the name given back
    logs_only: dict = field(default_factory=dict)   # the ones not a living family member at home: not their own records
    parents: dict = field(default_factory=dict)     # of `logs_only`: key -> [(child, "father" / "mother")] in the save
    changed: list = field(default_factory=list)     # every file changed
    backups: list = field(default_factory=list)     # each backup made first (vf2_save_backup.BackupResult)

    @property
    def backup(self):
        return self.backups[0] if self.backups else None


def give_names_back(folder: Path, slot: int, wanted: dict[tuple, str], processes=None, now: datetime | None = None,
                    backup=None):
    """Each family member of `wanted` ((the save's whole name, head, body, sex) -> the record's name) gets that name
    back, as the Virtual Villagers patcher's give_names_back does (vv_last_names.plan_renames with dead=False, and apply): a
    living family member at home in the save and the logs (vf2_tree_last_names.give_names); anyone else in the logs
    and as the parent's name in each living child's record at home (or the father a mother at home is expecting by),
    never their own records (vf2_tree_last_names.give_names_in_logs). Each refused while the game runs, the save folder
    backed up first, every file put back on a failure. ONE backup for all of it: `backup`, the one Repair Saves & Logs
    made first ("Before Repair", a vf2_save_backup.BackupResult), when it is handed in (one backup per Repair, as the
    Virtual Villagers patcher's); otherwise the first give-back's own "Before Names", used by the other too.
    Returns a GivenBack (None: nothing was changed); GiveBackError otherwise (its `given_back`: what was given back
    before it failed, or None)."""
    import vf2_last_names as last_names
    import vf2_tree_last_names as tree_last_names
    folder = Path(folder)
    given = GivenBack({})
    try:
        members = last_names.read_family(folder, slot).members
        chosen: dict[tuple, str] = {}
        others: dict[tuple, str] = {}
        for (name, head, body, sex), old in wanted.items():
            found = [m.key for m in members if (m.name, m.head, m.body) == (name, head, body)
                     and (sex is None or m.sex == _SEX_WORD.get(sex))]
            if len(found) > 1:
                raise last_names.LastNamesError(f"{name}, head {head}, body {body}, is not one living family member "
                                                f"at home in Save {slot}, so nothing was changed")
            if found:
                chosen[found[0]] = old
            else:
                others[(name, head, body, _SEX_WORD.get(sex, sex))] = old
        for part, give in ((chosen, lambda: tree_last_names.give_names(folder, slot, chosen, GIVE_BACK_HOW,
                                                                       processes=processes, now=now,
                                                                       backup=backup)),
                           (others, lambda: tree_last_names.give_names_in_logs(folder, slot, others,
                                                                               GIVE_BACK_LOGS_HOW,
                                                                               processes=processes, now=now,
                                                                               save_how=GIVE_BACK_PARENTS_HOW,
                                                                               backup=backup))):
            if not part:
                continue
            result = give()
            given.renames.update(result.renames)
            if part is others:
                given.logs_only.update(result.renames)
                given.parents.update(result.parents)
            given.changed += [p for p in result.changed if p not in given.changed]
            if result.backup is not None and result.backup not in given.backups:
                given.backups.append(result.backup)
            backup = backup if backup is not None else result.backup     # one backup: the next give-back uses it
    except last_names.LastNamesError as exc:
        error = GiveBackError(T("answers.give_back_failed", "The name(s) could not be given back ({error}).",
                                error=exc))
        error.given_back = given if given.renames else None
        raise error from exc
    return given if given.renames else None


def _refuse_if_running(folder: Path, processes) -> None:
    """GameRunningError while the game runs (its Family History log is written with the answers)."""
    import vf2_save_backup as save_backup
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    try:
        running = save_backup.running_games(folder, controller)
    except (OSError, save_backup.BackupError) as exc:
        raise GameRunningError(f"Could not check whether the game is running, so no answer was kept ({exc}).") from exc
    if running:
        names = ", ".join(sorted({name for _pid, name in running}))
        raise GameRunningError(f"{names} is running. Close the game first (quit it normally from its menu): your "
                               "answers are written in its Family History log. No answer was kept.")


def repaired_record(folder: Path, slot: int, lines: list[str], backup: str | None, now: datetime | None = None):
    """The answers' "Repaired" record at the end of the slot's Family History log (the Virtual Villagers patcher's
    Repairs log record, src/vv_log_tools.py:638-641 and :660-662, note_word_repair): "Checked: ...", one line per answer
    kept, changed or cleared, "How: Repair Saves & Logs", "Backup: <folder>" when one was made, and the save's
    Generation. Returns the file written (None: the slot has no log; none is started). OSError when the log cannot be
    written."""
    import vf2_family_history as family_history
    fields = [("Checked", ANSWERS_CHECKED)] + [tuple(line.split(": ", 1)) for line in lines] + [("How", ANSWERS_HOW)]
    if backup:
        fields.append(("Backup", backup))
    return family_history.append_record(Path(folder), slot, "Repaired", fields, now or datetime.now())


@dataclass
class Answered:
    """What Repair Saves & Logs' answers did."""
    lines: list[str]                # the Run Log's lines (English): every answer kept, changed or cleared
    renamed: dict                   # the given-back members' vf2_last_names keys -> the name given back
    result: GivenBack | None = None     # the names given back (the backups, the files changed); None: none
    logs_only: dict = field(default_factory=dict)   # of `renamed`, the ones given back in the logs only
    record: Path | None = None      # the Family History file the "Repaired" record went in (None: none written)
    record_error: str | None = None     # why the "Repaired" record could not be written


def answer(folder: Path, slot: int, family: str | None, asked: list[Question], answers: dict[str, str],
           changed: dict[str, str] | None = None, cleared: set[str] | None = None, processes=None,
           now: datetime | None = None, backup=None) -> Answered:
    """Repair Saves & Logs' answers, carried out in the Virtual Villagers patcher's order (vv_log_tools.approve_repair,
    vv_reconcile.remember: "THE RENAMES COME FIRST"): refused while the game runs (GameRunningError, nothing kept);
    the names given back first (give_names_back: the backup, then the save and the logs, or the logs only); then every
    answer kept (keep), with each name given back as an alias entry; then, when any answer was kept, changed or cleared,
    the "Repaired" record in the Family History log (repaired_record). `backup` (a vf2_save_backup.BackupResult): the
    backup Repair made first, "Before Repair": a name given back uses it and makes no backup of its own (one backup
    per Repair, as the Virtual Villagers patcher's), and the Repaired record names it. A give-back that fails raises
    GiveBackError and keeps no answer, so every question is asked again. An OSError from keeping the answers after
    the names were given back carries the give-back as its `given_back`."""
    _refuse_if_running(folder, processes)
    wanted = give_backs(asked, answers)
    result = give_names_back(folder, slot, wanted, processes, now, backup) if wanted else None
    try:
        lines = keep(folder, slot, family, asked, answers, changed, cleared, now,
                     result.renames if result is not None else None)
    except OSError as exc:
        if result is not None:
            exc.given_back = result         # the names were given back; the caller lists them in the Run Log
        raise
    record = error = None
    if lines:
        made = result.backup if result is not None and result.backup is not None else backup
        try:
            record = repaired_record(folder, slot, lines, made.backup_folder.name if made is not None else None, now)
        except OSError as exc:
            error = str(exc)                # the answers are kept; the caller says the record was not written
    return Answered(lines, dict(result.renames) if result is not None else {}, result,
                    dict(result.logs_only) if result is not None else {}, record, error)
