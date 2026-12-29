"""The Family History log, when the Family History patch wrote one: every family event, which the save forgets and the
Family Tree Maker needs.  The format is the Virtual Families 1 Family History log's (VF1 docs/FAMILY_HISTORY.md, its
reader patcher/vf1_family_history.py at a5f7ed9, ported here), which the Virtual Families 2 DLL writes too
(runtime/native/b200history).  Optional: the tree works from the save alone when there is no log, and then says what is
not known.  Only read.

    <save folder>\\Virtual Families 2 Patcher\\Save <N>\\Logs\\Family History\\Family History <k>.txt

Each record is the Virtual Villagers patcher's layout: a heading "[YYYY-MM-DD HH:MM:SS] <Kind> <n>" (or
"[backfilled, no date] Family Tree <g>" for what the save's Family Tree held when the log began), then
"  Label: value" lines, a family member's own lines one step further in ("    Sex: Female"), then a blank line.
The kinds: Conception, Birth, Death, Marriage, Divorce, Arrived, Revived, Left Home, Generation, New Generation, Random
Event (an "Email Event" or a "Popup Event"), Roll the Dice, Pick an Event, Collected Together, Evict Family, Start Over, Family Renamed, Appearance
changed, Family Tree, Daily changes (the Virtual Villagers patcher's: once a game day, a family member's own health
and sickness changes; kept for the record, it changes nobody's place in the tree).
Only the records after the last Evict Family belong to the family in the save.

Virtual Families 2's own (VF2 origin/feat/family-history 9bfd948, docs/FAMILY_HISTORY.md): an e-mail is "Email
Event: Subject: <subject>" (shown "Email Event: <subject>"); "Renamed <n>" records a family member renamed in the
Details box (Old name, New name, Age, Sex, Head, Body, Generation): the same person, under the new name in every
record before it; a child who arrives or leaves with a Random Event is recorded right after the event's record;
"Earlier spouse: X" carries "(died)" or "(divorced)" only when the log proves it; Start Over precedes the new
family's Generation 1. "Appearance changed <n>" (the patcher's Skin Tones window, src/vf2_skin_tones.py, as Virtual
Families 1's) records a family member's new skin tone (Name, Age, Sex, Head, Body, Old skin tone, New skin tone, How,
Generation): kept for the record; it changes nobody's place in the tree.  Change sex and Reset to original
(runtime/native/b200gender, b200origlook) write one with Old head, Old body, New head, New body, "Old sex" / "New
sex" and How: a member whose sex changed is one person whichever sex a record shows (vf2_sex_changes, as Virtual
Villagers'); Gender presentation turned on or off adds the Virtual Villagers patcher's "Old gender presentation" /
"New gender presentation" lines ("Own look", "Other sex's look").
The patcher's own tools add records too (appended_records): a "Renamed <n>" with "How:" for last names given by the
Last Names window or Repair Saves & Logs, "Repaired <n>" (What, Done, How) for each repair Repair Saves & Logs did,
"Game speed changed <n>" (Old speed, New speed, How, Backup, Generation) from the Game Speed window and "Backup
restored <n>" (Restored from, Restored, The saves before the restore, How, Generation) from Restore Saves (append_record).
"""
from __future__ import annotations

import dataclasses

import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import vf2_game_text as game_text
import vf2_genealogy as gen
import vf2_long_paths as lp
import vf2_save_layout as layout
import vf2_sex_changes

_HEADING = re.compile(r"^\[(?P<when>[^\]]*)\] (?P<kind>.+) (?P<n>\d+)$")
_FIELD = re.compile(r"^(?P<indent> +)(?P<label>[^:]+): ?(?P<value>.*)$")
_EARLIER = re.compile(r"^(.+?)(?: \((died|divorced)\))?$")
SOURCE = "The Family History log (the Family History patch)."
EVENT_KINDS = ("Email Event", "Popup Event")


@dataclass
class Entry:
    """One record: its kind, number, time ("backfilled, no date" for the backfill) and its lines."""
    kind: str
    number: int
    when: str
    fields: list[tuple[str, str, dict]] = field(default_factory=list)   # (label, value, the lines under it)

    def get(self, label: str, default: str | None = None) -> str | None:
        return next((v for lab, v, _sub in self.fields if lab == label), default)

    def sub(self, label: str) -> dict:
        return next((s for lab, _v, s in self.fields if lab == label), {})

    @property
    def backfilled(self) -> bool:
        return self.when.startswith("backfilled")

    def generation(self) -> int | None:
        g = self.get("Generation")
        return int(g) if g and g.isdigit() else None


@dataclass
class Marriage:
    again: bool
    head: str
    head_sex: str
    spouse: str
    spouse_sex: str
    spouse_years: int | None
    generation: int
    earlier: str | None
    earlier_how: str | None              # "died", "divorced" or None
    backfilled: bool
    spouse_head: str = ""               # the look they married in with


@dataclass
class Birth:
    mother: str
    father: str | None                  # None: "(unknown)"
    generation: int
    babies: list[tuple[str, str]]       # (name, sex), born together
    size: int = 1                       # 1, 2 twins, 3 triplets ("Born as")
    backfilled: bool = False            # recorded afterwards (Repair Saves & Logs): the father is never known


@dataclass
class Event:
    kind: str                           # "Email Event" or "Popup Event"
    title: str                          # as the player saw it
    choice: str | None
    when: str


@dataclass
class History:
    entries: list[Entry] = field(default_factory=list)
    marriages: list[Marriage] = field(default_factory=list)
    divorces: list[tuple] = field(default_factory=list)    # (spouse, sex, years, from, generation)
    deaths: list[tuple] = field(default_factory=list)      # (name, sex, years, role, generation, cause)
    births: list[Birth] = field(default_factory=list)
    joined: list[tuple] = field(default_factory=list)      # (name, sex, years, how, parents, generation)
    left: list[tuple] = field(default_factory=list)        # (name, sex, years, what happened, generation)
    heirs: list[tuple] = field(default_factory=list)       # (name, sex, years, how, generation)
    events: list[Event] = field(default_factory=list)
    renames: list[tuple[str, str]] = field(default_factory=list)          # Family Renamed (the player name)
    renamed: list[tuple[str, str, str]] = field(default_factory=list)     # Renamed: (old, new, sex)
    # Appearance changed: (name, sex, old skin tone, new skin tone, generation)
    appearances: list[tuple[str, str, str, str, int]] = field(default_factory=list)
    # Appearance changed with an Old sex / New sex pair that differ: the names whose sex changed (vf2_sex_changes)
    sex_changed: set[str] = field(default_factory=set)
    # Appearance changed with "Old gender presentation" / "New gender presentation": (name, old, new, how, generation)
    presentations: list[tuple[str, str, str, str, int | None]] = field(default_factory=list)
    last_event: Event | None = None                                       # the record before: a Random Event
    backfilled: bool = False                               # the log began after the family did
    evictions: int = 0
    files: list[Path] = field(default_factory=list)


HISTORY_FILE = re.compile(r"^(?:Family )?History (\d+)\.txt$", re.IGNORECASE)     # the long name, or the short one


def history_path(folder: Path, slot: int, number: int) -> Path:
    """The slot's Family History file ``number``, where the router says it is (vf2_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Logs", "Family History", f"Family History {number}.txt")


def history_folder(folder: Path, slot: int) -> Path:
    """The folder of the slot's first Family History file (vf2_save_layout: "Patcher\\Save <N>\\Logs", or the longer
    "Virtual Families 2 Patcher\\Save <N>\\Logs\\Family History")."""
    return history_path(folder, slot, 1).parent


def history_folders(folder: Path, slot: int) -> list[Path]:
    """Every folder the slot's Family History files may be in, the longer one first (one, until the save folder uses
    the short names)."""
    names = (("Logs", "Family History"), ("Logs",))
    return [root.joinpath(*parts) for root, parts in zip(layout.slot_roots(folder, slot), names)
            if not layout.is_short(root.relative_to(folder)) or layout.in_use(folder)]


def link_to(folder: Path, path: Path) -> Path | None:
    """The first link (a junction or a symbolic link: vf2_long_paths.is_link) on the way from the save folder
    ``folder`` down to ``path``, ``path`` itself included; None when there is none, or ``path`` is not in ``folder``.
    A log reached through one is outside the save folder, or another file than it looks."""
    try:
        relative = Path(path).relative_to(Path(folder))
    except ValueError:
        return None
    return lp.link_on_the_way(Path(folder), relative)


def links(folder: Path, slot: int) -> list[Path]:
    """The links no log edit of the slot ever goes through (the Virtual Villagers patcher's rule, its #1039): a link
    on the way from the save folder down to the Family History folder (that folder itself included), else each Family
    History file that is itself one. Nothing in the place a link names is read, and no record is written or added
    through one; the Run Log names each (vf2_tools_gui._log_history_links)."""
    found: list[Path] = []
    for base in history_folders(folder, slot):
        link = link_to(folder, base)
        if link is not None:
            return [link]
        try:
            found += sorted(p for p in lp.iterdir(base) if HISTORY_FILE.match(p.name) and lp.is_link(p))
        except OSError:
            continue
    return found


def files(folder: Path, slot: int) -> list[Path]:
    """The slot's Family History files, oldest first (Family History 1.txt, 2.txt ... up to the first number missing),
    never one reached through a link (links): a link on the way to the folder leaves every file out, and a file that
    is one is left out, so no tool reads it or edits it."""
    bases = history_folders(folder, slot)
    if any(link_to(folder, base) is not None for base in bases):
        return []
    out, k = [], 1
    while True:
        path = history_path(folder, slot, k)
        if not is_link_number(folder, slot, k):
            if not lp.long_path(path).is_file():
                return out
            out.append(path)
        k += 1


def is_link_number(folder: Path, slot: int, number: int) -> bool:
    """Whether the slot's Family History file ``number`` is itself a link, in any of its places."""
    long, *shorter = history_folders(folder, slot)
    return lp.is_link(long / f"Family History {number}.txt") or any(
        lp.is_link(base / f"History {number}.txt") for base in shorter)


def every_file(folder: Path, slot: int) -> list[Path]:
    """Every Family History file of the slot, numbers missing or not, by name; never one reached through a link
    (links), as files."""
    out: dict[int, Path] = {}
    for base in history_folders(folder, slot):
        if link_to(folder, base) is not None:
            return []
        try:
            entries = list(lp.iterdir(base))
        except OSError:
            continue
        for p in entries:
            match = HISTORY_FILE.match(p.name)
            if match and not lp.is_link(p) and lp.long_path(p).is_file():
                number = int(match.group(1))
                routed = history_path(folder, slot, number)     # one number in both folders: the one that is read
                out[number] = routed if number in out else p
    return sorted(out.values())


def appendable(folder: Path, slot: int) -> list[Path]:
    """files, for a tool that adds a record at the end of the newest file, numbered after every earlier one: none (no
    record is added) when the log has a link on its way (links), so a record is never written through one, never goes
    into an older file in place of the newest, and is never numbered without the records behind the link."""
    return [] if links(folder, slot) else files(folder, slot)


def _years(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() else None


def entries(text: str) -> list[Entry]:
    """Every record of a file, in order."""
    out: list[Entry] = []
    top: dict | None = None
    for line in text.replace("\r\n", "\n").split("\n"):
        h = _HEADING.match(line)
        if h:
            out.append(Entry(h.group("kind"), int(h.group("n")), h.group("when")))
            top = None
            continue
        f = _FIELD.match(line)
        if not f or not out:
            continue
        if len(f.group("indent")) == 2:
            top = {}
            out[-1].fields.append((f.group("label"), f.group("value"), top))
        elif top is not None and f.group("label") not in top:
            top[f.group("label")] = f.group("value")
    return out


def parse(text: str, history: History | None = None) -> History:
    h = history or History()
    for e in entries(text):
        _take(h, e)
    return h


REVIVED_HOW = "Revived (Revive a Family Member)"      # how a revived family member is read, from either record


def _take(h: History, e: Entry) -> None:
    if e.kind == "Evict Family":
        # Another family follows: what came before is not this family's.
        files_read, evictions = h.files, h.evictions + 1
        h.__init__()
        h.files, h.evictions = files_read, evictions
        return
    h.entries.append(e)
    g = e.generation() or 0
    event, h.last_event = h.last_event, None              # a Random Event's own Arrived / Left Home follow it
    if e.backfilled:
        h.backfilled = True
        event = None                                       # recorded afterwards: no event before it brought them
    if e.kind == "Marriage":
        earlier = _EARLIER.match(e.get("Earlier spouse") or "")
        h.marriages.append(Marriage(e.get("Remarried") == "yes", e.get("Family member", ""),
                                    e.sub("Family member").get("Sex", ""), e.get("Married", ""),
                                    e.sub("Married").get("Sex", ""), _years(e.sub("Married").get("Age")), g,
                                    earlier.group(1) if earlier and earlier.group(1) else None,
                                    earlier.group(2) if earlier else None, e.backfilled,
                                    e.sub("Married").get("Head", "")))
    elif e.kind == "Family Tree":                           # the backfill: the couple the save's tree held
        if e.get("Parent") and e.get("Parent (married in)"):
            h.marriages.append(Marriage(False, e.get("Parent"), e.sub("Parent").get("Sex", ""),
                                        e.get("Parent (married in)"), e.sub("Parent (married in)").get("Sex", ""),
                                        None, g, None, None, True,
                                        e.sub("Parent (married in)").get("Head", "")))
    elif e.kind == "Divorce":
        d = e.sub("Divorced")
        h.divorces.append((e.get("Divorced", ""), d.get("Sex", ""), _years(d.get("Age")), e.get("Family member", ""), g))
    elif e.kind == "Death":
        h.deaths.append((e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age at death")), e.get("Family role", ""), g,
                         e.get("Cause of death", "")))
    elif e.kind == "Birth":
        father = e.get("Father")
        father = None if father in (None, "(unknown)") else father
        baby = (e.get("Child", ""), e.sub("Child").get("Sex", ""))
        size = {"Twin": 2, "Triplet": 3}.get(e.get("Born as", ""), 1)
        last = h.births[-1] if h.births else None
        if size > 1 and last and last.size == size and last.mother == e.get("Mother") and last.father == father \
                and len(last.babies) < size:
            last.babies.append(baby)
        else:
            h.births.append(Birth(e.get("Mother", ""), father, g, [baby], size, e.backfilled))
    elif e.kind == "Revived" or (e.kind == "Arrived" and (e.get("How") or "").startswith("Revived")):
        # Revive a Family Member: a "Revived" record (Virtual Families 1's layout), or before 2026-12-03 an "Arrived"
        # record with "How: Revived (Revive a Family Member)". Both read the same; never a Random Event's doing.
        years = _years(e.get("Age") if e.kind == "Revived" else e.get("Age at arrival"))
        h.joined.append((e.get("Name", ""), e.get("Sex", ""), years, REVIVED_HOW, [], g, None))
    elif e.kind == "Arrived":
        parents = [v for k, v in e.sub("Parents").items() if k in ("Mother", "Father")]
        # one recorded afterwards has no date: it goes first, so what the log dated (a Revived since) stands
        h.joined.insert(0 if e.backfilled else len(h.joined),
                        (e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age at arrival")),
                         e.get("How", ""), parents, g, event))
    elif e.kind == "Left Home":
        h.left.append((e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age")), e.get("What happened", ""), g,
                       event))
    elif e.kind in ("Generation", "New Generation"):
        h.heirs.append((e.get("Name", ""), e.get("Sex", ""), _years(e.get("Age")), e.get("How", ""), g))
    elif e.kind == "Random Event":
        for label, value, _sub in e.fields:
            if label in EVENT_KINDS:
                title = value[len("Subject: "):] if value.startswith("Subject: ") else value   # an e-mail's subject
                h.events.append(Event(label, title, e.get("Choice"), e.when))
                h.last_event = h.events[-1]
    elif e.kind == "Renamed":
        _rename(h, e.get("Old name", ""), e.get("New name", ""), e.get("Sex", ""))
    elif e.kind == "Family Renamed":
        h.renames.append((e.get("Old name", ""), e.get("New name", "")))
    elif e.kind == "Appearance changed":
        h.appearances.append((e.get("Name", ""), e.get("Sex", ""), e.get("Old skin tone", ""),
                              e.get("New skin tone", ""), g))
        changed = vf2_sex_changes.record_name(e.get("Name"), e.get("Old sex"), e.get("New sex"))
        if changed:
            h.sex_changed.add(changed)
        old, new = e.get("Old gender presentation"), e.get("New gender presentation")
        if old is not None and new is not None:
            h.presentations.append((e.get("Name", ""), old, new, e.get("How", ""), g))


def _rename(h: History, old: str, new: str, sex: str) -> None:
    """A family member renamed in the Details box: every record before this one names them by the new name (the
    save holds the new one), and the rename is kept so the tree can say who they were."""
    if not old or not new or old == new:
        return
    h.renamed.append((old, new, sex))
    if old in h.sex_changed:
        h.sex_changed.add(new)             # the same person: their sex change goes with the new name
    swap = lambda name, s="": new if name == old and (  # noqa: E731
        not s or not sex or s == sex or old in h.sex_changed) else name
    h.marriages = [Marriage(m.again, swap(m.head, m.head_sex), m.head_sex, swap(m.spouse, m.spouse_sex), m.spouse_sex,
                            m.spouse_years, m.generation, swap(m.earlier) if m.earlier else m.earlier, m.earlier_how,
                            m.backfilled, m.spouse_head) for m in h.marriages]
    h.divorces = [(swap(d[0], d[1]), d[1], d[2], swap(d[3]), d[4]) for d in h.divorces]
    h.deaths = [(swap(d[0], d[1]),) + d[1:] for d in h.deaths]
    for b in h.births:
        b.mother, b.father = swap(b.mother), swap(b.father) if b.father else b.father
        b.babies = [(swap(n, s), s) for n, s in b.babies]
    h.joined = [(swap(j[0], j[1]),) + j[1:] for j in h.joined]
    h.left = [(swap(x[0], x[1]),) + x[1:] for x in h.left]
    h.heirs = [(swap(x[0], x[1]),) + x[1:] for x in h.heirs]


def log_text(raw: bytes) -> str:
    """A Family History file's text. vf2history_b200.dll writes UTF-8 (each name read from its stored form per
    sequence: the whole name from the slot's Names file, or the save's own bytes when the file does not hold it; logs
    written before whole names hold the short forms). A log an earlier build wrote holds the stored form itself (an
    accented Latin letter as one Windows-1252 byte), so every line is read with the patcher's one text rule
    (vf2_game_text.decode), per sequence: UTF-8 stays, any other byte is its Windows-1252 character. A 0 byte
    (never written) is kept as a character."""
    return "\n".join("\0".join(game_text.decode(part) for part in line.split(b"\0"))
                     for line in bytes(raw).split(b"\n"))


def log_bytes(text: str) -> bytes:
    """The bytes of a record the patcher adds to a Family History file: UTF-8, as the DLL writes it, so log_text
    reads it back exactly."""
    return text.encode("utf-8", "surrogatepass")


def record_text(kind: str, number: int, when, fields: list[tuple[str, object]]) -> str:
    """One record in the log's own layout: the heading, a "  Label: value" line per field, then a blank line."""
    lines = [f"[{when:%Y-%m-%d %H:%M:%S}] {kind} {number}"]
    lines += [f"  {label}: " + " ".join(str(value).split("\n")).replace("\r", "") for label, value in fields]
    return "\r\n".join(lines) + "\r\n\r\n"


def appended_records(folder: Path, slot: int, records: list[tuple[str, list[tuple[str, object]]]], when,
                     planned: dict[Path, bytes] | None = None) -> tuple[Path, bytes, bytes] | None:
    """The patcher's own records (the owner, 2026-12-06: "everything is important and must be logged for
    everything"), each (kind, fields), added to the end of the slot's newest Family History file, each numbered after
    every earlier record of its kind in all of the log's files: (that file, its bytes now, its bytes with the records).
    ``planned`` holds a file's new bytes when the caller is already changing it. None when the slot has no log (the
    Family History patch never wrote one), the log has a link on its way (appendable: nothing is ever written through
    a link) or there is nothing to add. Nothing is written here."""
    if not records:
        return None
    logs = appendable(folder, slot)
    if not logs:
        return None
    planned = planned or {}
    texts = [log_text(planned[p] if p in planned else lp.long_path(p).read_bytes()) for p in logs]
    numbers: dict[str, int] = {}
    out = []
    for kind, fields in records:
        if kind not in numbers:
            heading = re.compile(rf"^\[[^\]]*\] {re.escape(kind)} (\d+)\r?$", re.MULTILINE)
            numbers[kind] = max([0] + [int(n) for t in texts for n in heading.findall(t)])
        numbers[kind] += 1
        out.append(record_text(kind, numbers[kind], when, fields))
    newest = logs[-1]
    before = lp.long_path(newest).read_bytes()
    current = planned.get(newest, before)
    prefix = b"" if not current or current.endswith(b"\n") else b"\r\n"
    return newest, before, current + prefix + log_bytes("".join(out))


def save_generation(folder: Path, slot: int) -> int | None:
    """The generation the slot's save is at (its Family Tree's), or None when the save cannot be read."""
    import struct
    try:
        save = gen.reader.parse_family_save(lp.long_path(folder / gen.reader.save_file_name(slot)).read_bytes())
        return save.family_tree.num_generations
    except (OSError, gen.reader.SaveFormatError, ValueError, struct.error, AttributeError):
        return None


def append_record(folder: Path, slot: int, kind: str, fields: list[tuple[str, object]], when) -> Path | None:
    """Add one of the patcher's own records (the owner, 2026-12-06: "everything is important and must be logged") to
    the end of the slot's newest Family History file, with the save's Generation when it can be read: the file
    written, or None when the slot has no log (no log is ever started here). An OSError is the caller's to handle."""
    generation = save_generation(folder, slot)
    if generation is not None:
        fields = list(fields) + [("Generation", generation)]
    change = appended_records(folder, slot, [(kind, fields)], when)
    if change is None:
        return None
    path, before, after = change
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex[:12]}.tmp")
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(after)
        if lp.long_path(path).read_bytes() != before:
            raise OSError(f"{path.name} changed while a record was added to it.")
        os.replace(lp.long_path(temporary), lp.long_path(path))
    finally:
        if lp.long_path(temporary).exists():
            lp.long_path(temporary).unlink()
    return path


def whole_names(h: History, book, slot: int) -> None:
    """Every name the log gives as a short form (a name longer than its save field, in a log vf2history_b200.dll
    wrote before it logged whole names, or one the Names file did not hold when it was written) made the whole name
    from the slot's Names file (vf2_names.Book), in place. A whole name is left as it is."""
    def whole(value):
        if isinstance(value, str):
            return book.full(slot, value)
        if isinstance(value, tuple):
            return tuple(whole(v) for v in value)
        if isinstance(value, list):
            return [whole(v) for v in value]
        if isinstance(value, set):
            return {whole(v) for v in value}
        if isinstance(value, dict):
            return {k: whole(v) for k, v in value.items()}
        if dataclasses.is_dataclass(value) and not isinstance(value, type):    # Marriage, Birth, Event, Entry
            inside(value)
        return value

    def inside(record):
        for f in dataclasses.fields(record):
            setattr(record, f.name, whole(getattr(record, f.name)))
    inside(h)


def read(folder: Path, slot: int) -> History | None:
    paths = files(folder, slot)
    if not paths:
        return None
    h = History()
    for path in paths:
        try:
            parse(log_text(lp.long_path(path).read_bytes()), h)
        except OSError:
            continue
        h.files.append(path)
    return h


def _row(p: gen.Person) -> int | None:
    m = re.match(r"g(\d+)\.", p.seat or "")
    return int(m.group(1)) if m else None


def _one(people: dict, name: str, sex: str | None = None, pred=lambda p: True,
        generation: int | None = None, sex_changed=frozenset()) -> gen.Person | None:
    """The one family member with this name (and sex: either sex for a name whose sex changed, vf2_sex_changes) the
    predicate allows; narrowed to a generation's seats when more than one has the name.  None when it is nobody, or
    still more than one (never a guess)."""
    hits = [p for p in people.values()
            if p.name == name and (not sex or p.sex == sex or name in sex_changed) and pred(p)]
    if len(hits) > 1 and generation is not None:
        hits = [p for p in hits if _row(p) == generation]
    return hits[0] if len(hits) == 1 else None


def _drop(p: gen.Person, *starts: str) -> None:
    p.unknowns = [u for u in p.unknowns if not u.startswith(starts)]


def event_of(text: str) -> str:
    """"Popup Event: The Little Visitor" out of "Adopted (Popup Event: The Little Visitor)" or "Left home with The
    Talent Scout (Popup Event)"; "" when the text names no Random Event."""
    m = re.search(r"\((Email Event|Popup Event): (.+)\)$", text)
    if m:
        return f"{m.group(1)}: {m.group(2)}"
    m = re.match(r"^Left home with (.+) \((Email Event|Popup Event)\)$", text)
    return f"{m.group(2)}: {m.group(1)}" if m else ""


def _set_event(p: gen.Person, words: str) -> None:
    """event_of's words as the tree keeps them: the title and its kind ("Popup", "Email")."""
    kind, _sep, title = words.partition(" Event: ")
    p.event_title, p.event_kind = title, kind


def apply(village: gen.Village, h: History) -> None:
    """Fill in from the log what the save cannot show: spouses who left or died before any child, the order of
    each head's marriages (Husband 1, Wife 2...), divorces, causes and ages at death, the parents named at each
    birth, twins and triplets, how each member joined or left (the Random Event that brought them in or took them
    away).  A name the log gives that matches nobody, or more than one member, is left alone (never a guess)."""
    people = village.people
    lost = 0
    # a member whose sex changed is one person whichever sex a record shows (vf2_sex_changes)
    village.sex_changed = set(village.sex_changed) | h.sex_changed

    def one(*args, **kwargs) -> gen.Person | None:
        return _one(*args, sex_changed=village.sex_changed, **kwargs)

    def add_spouse(name: str, sex: str, g: int, partner: str) -> gen.Person:
        nonlocal lost
        lost += 1
        pid = max(people, default=-1) + 1
        q = gen.Person(pid, name, None, None, sex=sex or None)
        q.arrived, q.how, q.event = True, "Married in", "Married in"
        q.alive, q.gone = False, "left"
        q.seat = f"g{g}.p2#log{lost}"
        q.birth_record = max((p.birth_record or 0 for p in people.values()), default=0) + 1
        q.unknowns.append(f"Married {partner} (generation {g}); the save no longer holds them (it keeps no earlier "
                          "spouse), so their looks are not known.")
        q.sources.append(SOURCE)
        people[pid] = q
        return q

    def spouse_of(name: str, sex: str | None, g: int, partner: str, look: str = "") -> gen.Person:
        p = one(people, name, sex, lambda q: not q.upcoming, generation=g)
        if p is None and look:                  # a child of theirs has the same name: the one who married in, when the
            p = one(people, name, sex, lambda q: not q.upcoming and q.seat == f"g{g}.p2" and str(q.head) == look.strip(),
                    generation=g)               # record has their look (else it can be an earlier spouse's)
        return p if p is not None else add_spouse(name, sex or "", g, partner)

    # Marriages: who married in, the earlier spouses the save no longer holds, and each head's order of marriages
    # (whatever the spouses' sexes: each is worded by their own).
    order: dict[tuple[int, str], list] = {}
    for w in h.marriages:
        spouse = spouse_of(w.spouse, w.spouse_sex, w.generation, w.head, w.spouse_head)
        head = one(people, w.head, w.head_sex or None, lambda q: not q.upcoming, generation=w.generation)
        if head is not None and head.id != spouse.id:
            spouse.partner = head.id
        spouse.sources.append(f"Married {w.head} (generation {w.generation})"
                              + ("" if w.backfilled else ", Family History log") + ".")
        if w.again:
            if head is not None:
                head.remarried = True
            if w.earlier:
                spouse.sources.append(f"Remarried: {w.head} was married to {w.earlier} before"
                                      + (f" ({w.earlier_how})." if w.earlier_how else "."))
        order.setdefault((w.generation, w.head), []).append((spouse, w.backfilled))
    for spouses in order.values():
        # The order is proved only when the log saw the head's first marriage itself (not a backfill).
        if spouses and not spouses[0][1]:
            for k, (s, _b) in enumerate(spouses, 1):
                s.spouse_number = k

    # Divorces (the patcher's Divorce Spouse).
    for name, sex, years, partner, g in h.divorces:
        p = spouse_of(name, sex, g, partner)
        p.alive, p.gone, p.event, p.divorced = False, "left", "Divorce Spouse", True
        if years is not None:
            p.age = years * gen.UNITS_PER_YEAR
        _drop(p, "Not in the house now", "No longer in the save")
        p.unknowns = [u for u in p.unknowns if "Divorce" not in u]
        # "(none)": the other parent had died (a widowed spouse divorced); "(unknown)": no record of them.
        whom = f"Divorced from {partner}" if partner not in ("", "(none)", "(unknown)") else "Divorced"
        p.unknowns.append(f"{whom} (the patcher's Divorce Spouse): left the family at {years}"
                          if years is not None else f"{whom} (the patcher's Divorce Spouse).")
        p.sources.append(SOURCE)

    # Deaths, with the game's own cause.
    for name, sex, years, _role, g, cause in h.deaths:
        p = one(people, name, sex, lambda q: not q.alive and not q.upcoming, generation=g)
        if p is None:
            continue
        p.alive, p.gone = False, "died"
        if cause:
            p.cause = cause
        if years is not None:
            p.age = years * gen.UNITS_PER_YEAR
        _drop(p, "Not in the house now", "No longer in")
        p.sources.append(SOURCE)

    # Births: the parents named at each one (an earlier spouse's children too), and twins and triplets.
    litter = max((p.litter or 0 for p in people.values()), default=0)
    for b in h.births:
        in_gen = lambda q, g=b.generation: (_row(q) == g and ".c" not in q.seat) or not q.seat  # noqa: E731
        mother = one(people, b.mother, None, in_gen) or one(people, b.mother)
        father = None
        if b.father is not None:
            father = one(people, b.father, None, in_gen) or one(people, b.father)
        kids = []
        for name, sex in b.babies:
            c = one(people, name, sex, lambda q: not q.upcoming and ".c" in (q.seat or "c"), generation=b.generation)
            if c is None:
                continue
            kids.append(c)
            for parent, label in ((mother, "mother"), (father, "father")):
                if parent is not None and parent.id != c.id:
                    setattr(c, label, parent.id)
            if b.father is None and not b.backfilled:
                c.unknowns.append("Father: the Family History log has the birth, but the game kept no father it "
                                  "could name.")
            c.sources.append(SOURCE)
        if len(b.babies) > 1 and kids:
            litter += 1
            for c in kids:
                c.litter = litter

    # Who joined: Adoption Services and the Random Events' children ("Adopted (Popup Event: The Little Visitor)").
    for name, sex, _years, how, _parents, _g, event in h.joined:
        p = one(people, name, sex, lambda q: not q.upcoming)
        if p is None:
            continue
        # The event before it brought them, unless the record names its own way in (Adoption Services).
        own = how.startswith("Adopted (") and not event_of(how)
        title = event_of(how) or (f"{event.kind}: {event.title}" if event and not own else "")
        if how.startswith("Adopted"):
            p.adopted, p.arrived, p.how = True, True, "Adopted"
            p.event = title or (how[len("Adopted ("):-1] if how.startswith("Adopted (") else "Adopted")
        else:
            p.how = p.event = how
        if title:
            _set_event(p, title)
        if how != "Adopted" or title:           # recorded afterwards: which event it was is still not known
            _drop(p, "Adopted:")
        p.sources.append(SOURCE)

    # Who left home, and how ("Eve is going to college!", "Left home with The Talent Scout (Popup Event)",
    # "Sent to Boarding School", "Left the house (Popup Event: <title>)").
    for name, sex, _years, what, _g, event in h.left:
        p = one(people, name, sex, lambda q: not q.upcoming)
        if p is None:
            continue
        p.left_how = what
        own = what.endswith("is going to college!") or "Boarding School" in what
        title = event_of(what) or (f"{event.kind}: {event.title}" if event and not own else "")
        if title:
            _set_event(p, title)
        elif what.endswith("is going to college!"):
            p.left_why = "College"
        elif "Boarding School" in what:
            p.left_why = "Boarding School"
        p.sources.append(f"{what} (Family History log).")

    # Renamed in the Details box: one person, now under the new name (the tree file links the two by their seat).
    for old, new, sex in h.renamed:
        p = one(people, new, sex or None)
        if p is not None and old not in p.former:
            p.former.append(old)
            p.sources.append(f"Renamed from {old} in the Details box (Family History log).")

    village.history_events = [f"{e.when}: {e.kind}: {e.title}" for e in h.events]
    village.notes = [n for n in village.notes if not n.startswith("The save keeps no history")]
    village.notes.append("Filled in from the Family History log: marriages and divorces, deaths with their causes, "
                         "births (twins and triplets), who joined and left and the Random Events since the log began.")
    if h.backfilled:
        village.notes.append("The log began after the family did: what happened before it (the records marked "
                             "\"backfilled, no date\") is only what the save's Family Tree held then, so earlier "
                             "spouses, twins and causes of death from that time are not known.")
    village.sources.extend(str(p) for p in h.files)
