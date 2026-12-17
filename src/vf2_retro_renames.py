"""Repair Saves & Logs: "Renamed" records for family members renamed with none written, recovered from the save's
older copy and its backups (the Virtual Villagers patcher's src/vv_log_retro_records.py plan_renames).

The owner (2026-12-06): "everything is important and must be logged for everything in all vv and vf games" and
"retroactively fill old logs when you can too". A rename made before anything wrote a record of it (the Details box
before the Family History DLL wrote its "Renamed" record, or while the Family History Log patch was off; the Last
Names window and Repair Saves & Logs' last names before 2026-12-06) is in no log, but the game's own previous save
("Virtual Families 2<N+20>.ldw") and the patcher's Backups ("Backups\\Backup ...", each with its own two) still hold
the person under the name they had then.

What proves a rename (never a guess): a family member of an older copy of this family's save, and one of the save
now, with the same sex, head, body and parents' looks (who they are, as the Revive backfill reads it exactly:
vf2_revive), no younger now than then, under two different whole names (vf2_names), when
    * nobody else in that copy, and nobody else in the save now, has that identity (two who could be them: skipped);
    * the old name is nobody's in the save now and the new name nobody's in that copy;
    * the copy and the save share at least one family member under the same name (the same family: a copy of a family
      before Start Over, or of another family, shares nobody);
    * the copy was saved before the save now (a copy saved later is another branch: a backup put back);
    * neither name is a short form whose whole name is not known;
    * no dated record written after the newer copy names anyone by the old name (that is someone else's name then,
      and a Renamed record renames the earlier records: vf2_family_history._rename).
Each family member's names in every copy that proves who they are (the same name, or a rename as above), oldest copy
first, give each change of name once: one "Renamed" record per change, in the Details box record's layout (Old name,
New name, Age, Sex, Head, Body, Generation), headed "[backfilled, no date]", the age "(unknown)" and a Note saying it
was recorded afterwards and from which two copies. A change already in the log is never added again: a "Renamed"
record, or a "Repaired" record's "Done: <old> -> <new>" line naming the same old and new name.

NEVER: a save, copy or backup is only read; the record is appended to the end of the slot's newest Family History file
through Repair Saves & Logs' own writer (the folder backed up first; undone if anything fails); a log is never started;
running it again adds nothing (the records it added are the ones it looks for).
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import vf2_family_history as family_history
import vf2_long_paths as lp
import vf2_names as names
import vf2_save_backup as save_backup
import vf2_save_reader as reader

RENAMED_ID = "logged_renames"
RENAMED_LABEL = "Renamed records for family members renamed between two saves with none written"
RENAMED = "Renamed"
BACKFILLED = "backfilled, no date"
SAME = "the same sex, head, body and parents' looks"
PREVIOUS = reader.PREVIOUS_SAVE_OFFSET


@dataclass
class Copy:
    """One save of this family: the save now, its previous save, or one in a backup."""
    path: Path
    label: str                      # where it is, as the record names it
    when: datetime                  # when it was saved (the save's own clock, the computer's time)
    order: int                      # live folder first, then the backups by name (ties of `when`)
    save: object
    data: bytes
    root: Path | None = None        # the save folder or backup it is in (a backup's long save is in its Long Paths
                                    # folder); None: the folder `path` is in
    stored: dict[Path, Path] | None = None    # a backup's long files kept under a short name (long_places)


@dataclass(frozen=True)
class Seen:
    """One family member in one copy."""
    name: str                       # the whole name ("" when a short form's whole name is not known)
    sex: int
    head: int
    body: int
    identity: tuple
    age_units: int
    copy: int                       # index of the Copy

    @property
    def years(self) -> int:
        return self.age_units // reader.AGE_UNITS_PER_YEAR


@dataclass
class Change:
    """One change of name the copies prove: `before` in the newest copy that has the old name, `after` in the oldest
    copy that has the new one."""
    before: Seen
    after: Seen


def identity(v) -> tuple:
    """Who a family member is, whatever they are called: sex, head, body and their parents' looks."""
    return (v.gender, v.head, v.body, v.father_head, v.father_body, v.mother_head, v.mother_body)


def _saved_at(save) -> datetime:
    moment = datetime.fromtimestamp(save.header.start_time + save.clock.real_seconds_at_save, tz=timezone.utc)
    return moment.astimezone().replace(tzinfo=None)


def _read(path: Path, label: str, order: int) -> Copy | None:
    try:
        data = lp.long_path(path).read_bytes()
        save = reader.parse_family_save(data)
        return Copy(path, label, _saved_at(save), order, save, data)
    except (OSError, reader.SaveFormatError, struct.error, ValueError, IndexError, OverflowError):
        return None


def _backups(folder: Path) -> list[Path]:
    backups = Path(folder) / "Backups"
    try:
        # never a link (a junction or a symbolic link): nothing in the place it names is read
        return (sorted(b for b in lp.iterdir(backups) if lp.long_path(b).is_dir() and not lp.is_link(b))
                if lp.long_path(backups).is_dir() and not lp.is_link(backups) else [])
    except OSError:
        return []


def copies(folder: Path, slot: int, backups: bool = True) -> tuple[Copy | None, list[Copy]]:
    """The save now and every older copy of it (the live folder's previous save, then each backup's two), each file
    once (a copy with the same bytes as one before it is left out), only those saved before the save now.
    `backups`: False leaves the patcher's Backups out (the read-only reconciliation reads only the save and
    the logs, as the Virtual Villagers patcher's does)."""
    folder = Path(folder)
    now = _read(folder / reader.save_file_name(slot), reader.save_file_name(slot), 0)
    if now is None:
        return None, []
    found: list[Copy] = []
    seen = {now.data}
    order = 1
    places = [(folder, "", (slot + PREVIOUS,))]
    if backups:
        places += [(b, f"Backups\\{b.name}\\", (slot, slot + PREVIOUS)) for b in _backups(folder)]
    for where, label, numbers in places:
        # A backup's long save is kept under a short name in its Long Paths folder (vf2_save_backup.long_places).
        try:
            stored = save_backup.long_places(where) if label else {}
        except OSError:
            stored = {}
        for number in numbers:
            name = reader.save_file_name(number)
            c = _read(stored.get(Path(name), where / name), f"{label}{name}", order)
            order += 1
            if c is None or c.data in seen:
                continue
            c.root, c.stored = where, (stored if label else None)
            seen.add(c.data)
            if c.when < now.when:
                found.append(c)
    return now, found


def people(copy: Copy, index: int, book: names.Book, slot: int) -> list[Seen]:
    """The family members a copy holds (active: at home, left home, or dead and not yet taken away)."""
    out = []
    for v in copy.save.villagers:
        if not v.active or not v.name:
            continue
        whole = book.full(slot, v.name)
        if whole.endswith(names.MARK):
            whole = ""                          # a short form with no whole name: never compared
        out.append(Seen(whole, v.gender, v.head, v.body, identity(v), v.age_units, index))
    return out


def _unique(items: list[tuple[int, Seen]], key) -> dict:
    """key -> (position, person) for each key exactly one of `items` has."""
    groups: dict = {}
    for i, s in items:
        groups.setdefault(key(s), []).append((i, s))
    return {k: v[0] for k, v in groups.items() if len(v) == 1}


def match(old: list[Seen], new: list[Seen]) -> dict[int, Seen]:
    """For each family member of `new` (by position), who they are in `old`: under the same name (the same identity,
    else the only one of that name and sex, no younger now), or renamed as the module says. Nobody when the two share
    no one by name (not the same family)."""
    out: dict[int, Seen] = {}
    used: set[int] = set()
    for key in (lambda s: (s.name, s.identity), lambda s: (s.name, s.sex)):
        before = _unique([(i, s) for i, s in enumerate(old) if i not in used and s.name], key)
        after = _unique([(i, t) for i, t in enumerate(new) if i not in out and t.name], key)
        for k, (i, t) in after.items():
            if k in before and before[k][1].age_units <= t.age_units:
                out[i] = before[k][1]
                used.add(before[k][0])
    if not out:
        return {}
    names_old = {s.name for s in old}
    names_new = {t.name for t in new}
    for i, t in enumerate(new):
        if i in out:
            continue
        olds = [(j, s) for j, s in enumerate(old) if s.identity == t.identity]
        if len(olds) != 1 or sum(1 for u in new if u.identity == t.identity) != 1 or olds[0][0] in used:
            continue                            # two who could be them, or already someone else: never a guess
        s = olds[0][1]
        if (not s.name or not t.name or s.name == t.name or s.name in names_new or t.name in names_old
                or s.age_units > t.age_units):
            continue
        out[i] = s
    return out


_DONE = re.compile(r"^ +Done: (.+?) -> (.+?)(?: \([^()]*\))?\r?$", re.MULTILINE)


def logged(entries: list, texts: list[str]) -> set[tuple[str, str]]:
    """(old name, new name) of every rename the log already holds: its Renamed records (the Details box's, the Last
    Names window's, Repair Saves & Logs' and these), and each "Done: <old> -> <new>" line of a Repaired record
    (`texts`: the log's files)."""
    out = {(e.get("Old name", ""), e.get("New name", "")) for e in entries if e.kind == RENAMED}
    for text in texts:
        out |= {(m.group(1).strip(), m.group(2).strip()) for m in _DONE.finditer(text)}
    return out


def written(done: set[tuple[str, str]]):
    """written(old, new): a record already says `old` became `new`, or a name `new` later became (the Last Names
    window and Repair Saves & Logs rename the earlier records, a Renamed record among them, to the newest name)."""
    def written(old: str, new: str) -> bool:
        later, todo = {new}, [new]
        while todo:
            name = todo.pop()
            for a, b in done:
                if a == name and b not in later:
                    later.add(b)
                    todo.append(b)
        return any((old, name) in done for name in later)
    return written


def _named_after(entries: list):
    """named_after(name, moment): a dated record after `moment` names someone `name` (once the rename is proven, an
    old name in a later record is someone else's: the rename is left as it is)."""
    dated = []
    for e in entries:
        try:
            when = datetime.strptime(e.when, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        values = set()
        for _label, value, sub in e.fields:
            values.add(value)
            values.update(sub.values())
        dated.append((when, values))
    return lambda name, moment: any(when > moment and name in values for when, values in dated)


def find(folder: Path, slot: int, entries: list, backups: bool = True) -> tuple[list[Change], list[Copy]]:
    """Every change of name the copies prove that the log does not hold yet (reads only), oldest first, and the copies
    (the save now last). `backups`: False leaves the patcher's Backups out (see `copies`)."""
    now, older = copies(folder, slot, backups)
    if now is None or not older:
        return [], []
    all_copies = older + [now]
    index_now = len(all_copies) - 1
    books: dict[Path, names.Book] = {}
    seen_by_copy = []
    for k, c in enumerate(all_copies):
        where = c.root or c.path.parent         # a backup's Names file may be in its Long Paths folder too
        book = books.get(where) or books.setdefault(where, names.Book(where, c.stored))
        seen_by_copy.append(people(c, k, book, slot))
    current = seen_by_copy[index_now]
    timelines: dict[int, list[Seen]] = {i: [t] for i, t in enumerate(current)}
    for k in range(index_now):
        for i, s in match(seen_by_copy[k], current).items():
            timelines[i].append(s)
    texts = [family_history.log_text(lp.long_path(p).read_bytes()) for p in family_history.files(Path(folder), slot)]
    done = logged(entries, texts)
    is_written = written(done)
    named_after = _named_after(entries)
    out: list[Change] = []
    for i, line in timelines.items():
        line.sort(key=lambda s: (all_copies[s.copy].when, all_copies[s.copy].order))
        for a, b in zip(line, line[1:]):        # a: the newest copy with the old name; b: the oldest with the new
            if a.name == b.name:
                continue
            if is_written(a.name, b.name) or named_after(a.name, all_copies[b.copy].when):
                continue
            done.add((a.name, b.name))
            out.append(Change(a, b))
    out.sort(key=lambda c: (all_copies[c.after.copy].when, all_copies[c.after.copy].order, c.after.name))
    return out, all_copies


def _when(c: Copy) -> str:
    return f"{c.when:%Y-%m-%d %H:%M:%S}"


def fields(change: Change, all_copies: list[Copy]) -> list[tuple[str, object]]:
    """The record's fields, as the Details box's "Renamed" record, recorded afterwards."""
    s, t = change.before, change.after
    a, b = all_copies[s.copy], all_copies[t.copy]
    out = [("Old name", s.name), ("New name", t.name), ("Age", "(unknown)"), ("Sex", "Female" if t.sex == 1 else "Male"),
           ("Head", t.head), ("Body", t.body)]
    ga, gb = a.save.family_tree.num_generations, b.save.family_tree.num_generations
    if ga == gb and gb:
        out.append(("Generation", gb))
    out.append(("Note", f"Recorded afterwards ({s.name} in {a.label}, saved {_when(a)}, aged {s.years}; {t.name} in "
                        f"{b.label}, saved {_when(b)}, aged {t.years}: {SAME}; when the name changed is not known, so "
                        "the age is unknown)"))
    return out


def describe(change: Change, all_copies: list[Copy]) -> str:
    s, t = change.before, change.after
    return (f"{s.name} -> {t.name} ({'Female' if t.sex == 1 else 'Male'}, head {t.head}, body {t.body}): "
            f"{all_copies[s.copy].label} ({_when(all_copies[s.copy])}) and {all_copies[t.copy].label} "
            f"({_when(all_copies[t.copy])})")


def records(texts: list[str], found: list[Change], all_copies: list[Copy]) -> str:
    """The records added, numbered on from the log's highest Renamed record (``texts``: every file of the log)."""
    heading = re.compile(rf"^\[[^\]]*\] {RENAMED} (\d+)\r?$", re.MULTILINE)
    number = max([0] + [int(n) for t in texts for n in heading.findall(t)]) + 1
    out = []
    for k, change in enumerate(found):
        lines = [f"[{BACKFILLED}] {RENAMED} {number + k}"]
        lines += [f"  {label}: {value}" for label, value in fields(change, all_copies)]
        out.append("\r\n".join(lines) + "\r\n\r\n")
    return "".join(out)
