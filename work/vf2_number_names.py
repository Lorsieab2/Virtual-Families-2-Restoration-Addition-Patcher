"""Number Duplicate Names in the save and the logs: family members who share a name, numbered "Soda I", "Soda II"...
in the game's save and in every log, not only on the Family Tree Maker's picture.

A port of the Virtual Villagers Fun Patcher's src/vv_number_names.py (through the Virtual Families 1 patcher's
patcher/vf1_number_names.py; the owner, 2026-10-07: "How about a "Number duplicate names" button in the family tree
maker and repair logs? If there are duplicate "Soda"s, name the first one "Soda I", and the second one "Soda II" etc.
Also offer to edit the save files."). Two ways in, one planner (``pending``):

  * Repair Saves & Logs' row "Number duplicate names (Soda I, Soda II...), in the game and the logs" (ticked when
    found, as the Virtual Villagers patcher's row is ticked by its numbering setting, on by default), numbered oldest
    first (in order of appearance: the owner's default);
  * the Family Tree Maker's Number duplicate names (its Faces & Text tab and Tools menu): numbered on the tree, then,
    when the player says so, in the save and the logs too, in the order the tree's "Number duplicates in this order"
    shows (vf2_log_tools.repair(..., number_order=...)).

Everyone the family tree knows is numbered, the dead too, the way the tree numbers them (vf2_genealogy.duplicate_names:
a number already carried is kept; a new namesake gets the next number never used). The renames go into the save, the
Up to 28 Children, outfit pictures, Revive and Skin Tones files (re-matched to the new save), the Family History log,
the Family Tree Maker's files, the Names file (a numbered name longer than the 18 bytes a member's name keeps is stored
as its short form, the whole name in the Names file) and the Last Names file (vf2_tree_last_names.plan_everyone), with
Repair Saves & Logs' own safety: the game closed, the save folder backed up first ("<date> Before Repair"),
every file written through a temporary file and read back, every file put back if anything fails, and a "Renamed"
record per family member in the Family History log.

A family member is told apart by their name, head, body and sex. What cannot be told apart is left as it is and
listed, never guessed (the Virtual Villagers patcher's notes):
  * two of one name who also share their looks and sex: the records cannot say which is which, so they keep their name
    (the others of that name are numbered around them);
  * someone the records name without their looks or sex: never numbered and never counted among the namesakes;
  * an older record of a name a living family member has, of someone neither living, dead nor gone: it may be that
    member before Change Appearance, so it keeps the name.
Numbered automatically (the Virtual Villagers patcher's "Number villagers who share a name automatically"; off by
default here, ticked by Owner's Defaults and Select All, the owner, 2026-12-17): the number_names_automatically setting installs vf2numbers_b200.dll, which numbers a baby
named like a living family member at the conception, right after its last name (vf2lastnames_b200.dll asks it;
docs/NUMBER_NAMES.md). It keeps every number given in the save's Number Names file (``setting_path``), with the save's
own setting ("auto<TAB>on" / "auto<TAB>off", no file on) and the numbers this module gives: NUMBERS ARE NEVER GIVEN
TWICE (a new namesake gets the next free number after the highest ever used for that name), so ``pending`` never
gives a number the file keeps, and every numbering Repair Saves & Logs makes adds to the file every number the family
tree then shows (``used_after``). The file is word for word the Virtual Families 1 patcher's (its header says which
game).
Not ported: numbering namesakes of the same looks one by one by age, and taking off a number a looks or title change
gave (so no number is ever taken out of the file).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import vf2_genealogy as gen
import vf2_long_paths as lp
import vf2_names as names
import vf2_save_layout as layout

KIND_ID = "number_names"
LABEL = "Number duplicate names (Soda I, Soda II...), in the game and the logs"
SEXES = ("Male", "Female")


@dataclass
class Numbering:
    renamed: dict[tuple, str] = field(default_factory=dict)   # (whole name, head, body, sex word) -> numbered name
    used: dict[str, set[int]] = field(default_factory=dict)   # every number in use once renamed (the file's too)
    lines: list[str] = field(default_factory=list)            # "Soda -> Soda I (why)", one per person renamed
    notes: list[str] = field(default_factory=list)            # who is left as they are, and why


def _key(p: gen.Person) -> tuple | None:
    if p.head is None or p.body is None or p.sex not in SEXES:
        return None
    return (p.name, p.head, p.body, p.sex)


def _status(p: gen.Person) -> str:
    if p.alive:
        return "living"
    return {"died": "died", "left": "no longer in the house"}.get(p.gone, "status unknown")


def numbering(village: gen.Village, order: str = "appearance", taken: set[str] = frozenset()) -> Numbering:
    """The numbered name of each family member the save and the logs can tell apart (read only). ``taken``: numbered
    names never given again (the Number Names file's, ``taken_names``)."""
    out = Numbering()
    known = village.known()
    keys = {p.id: _key(p) for p in known}
    lookless = {p.id for p in known if keys[p.id] is None}
    living_names = {p.name for p in known if p.alive}
    unsure = {p.id for p in known if p.name in living_names and not p.alive and not p.gone and p.id not in lookless}
    held: dict[tuple, list[int]] = {}
    for p in sorted(known, key=lambda q: q.id):
        if p.id not in lookless | unsure:
            held.setdefault(keys[p.id], []).append(p.id)
    alike = {k: ids for k, ids in held.items() if len(ids) > 1}
    # Namesakes with the same looks and sex take their numbers as one block, on the first of them (the Virtual
    # Villagers patcher's weight): the others of the name are numbered around them, and they keep their name.
    weight = {ids[0]: len(ids) for ids in alike.values()}
    in_block = {q for ids in alike.values() for q in ids[1:]}
    numbered = gen.duplicate_names(village, order, reserved={village.people[q].name for q in lookless} | set(taken),
                                   leave=unsure | lookless | in_block, weight=weight)
    numbered_bases = {gen.unnumbered(village.people[q].name) for q in numbered}
    for (name, head, body, sex), ids in sorted(alike.items()):
        if gen.unnumbered(name) in numbered_bases:
            out.notes.append(f"{len(ids)} family members are called {name} and look the same ({sex}, head {head}, "
                             f"body {body}), so the records cannot tell which is which: they keep their name")
    for name in sorted({village.people[q].name for q in lookless} & numbered_bases):
        out.notes.append(f"a record names a {name} without saying how they look, so that record keeps the name {name}")
    for q in sorted(unsure, key=lambda q: keys[q]):
        name, head, body, _sex = keys[q]
        if name in numbered_bases:
            out.notes.append(f"an older record of {name} (head {head}, body {body}) has looks no living {name} has; it "
                             f"may be one of them before Change Appearance, so it keeps the name {name}")
    for pid, new in sorted(numbered.items(), key=lambda item: item[1]):
        p = village.people[pid]
        key = keys[pid]
        if key is None or key in alike:
            continue
        problem = names.name_problem(new)
        if problem:
            out.notes.append(f"{new}: {problem}, so {p.name} keeps their name")
            continue
        out.renamed[key] = new
        out.lines.append(f"{p.name.rstrip(' ')} -> {new} ({p.sex}, head {p.head}, body {p.body}, {_status(p)})")
    return out


def pending(folder: Path, slot: int, order: str = "appearance") -> Numbering:
    """What numbering would do now, in ``order`` (vf2_genealogy.NUMBER_ORDERS): the renames, and who would be left as
    they are and why. Reads only (the Family Tree Maker's memory is read, never updated)."""
    village = gen.load_village(Path(folder), slot=slot, remember=True, write_memory=False)
    used = read_used(folder, slot)
    out = numbering(village, order if order in gen.NUMBER_ORDERS else "appearance", taken_names(used))
    every = [p.name for p in village.known()] + list(out.renamed.values())
    out.used = used_after(used, every)
    return out


# THE SAVE'S NUMBER NAMES FILE (vf2numbers_b200.dll, runtime/native/b200numbers/number_names.h; the Virtual Villagers
# patcher's "Virtual Villagers <game> Number Names - Save <slot>.dat"), in the save's own folder, so Copy, Move and
# Delete Player Slot and Back Up Saves carry it with the slot's other files:
#     <save folder>\Patcher\Save <N>\Number Names.dat, or its longer place (vf2_save_layout)
#     <save folder>\Virtual Families 2 Patcher\Save <N>\Data\Number Names\
#         Virtual Families 2 Number Names - Save <N>.dat
# UTF-8: SETTING_HEADER, then "auto<TAB>on" or "auto<TAB>off" (no file, or no such line, is on), then
# "used<TAB><name without its number><TAB><n>" for every number ever used for the name.
SETTING_HEADER = "VF2 NUMBER NAMES v1"
AUTO_ON, AUTO_OFF = "on", "off"


def setting_path(folder: Path, slot: int) -> Path:
    """The slot's Number Names file, where the router says it is (vf2_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Data", "Number Names", f"Virtual Families 2 Number Names - Save {slot}.dat")


# When vf2lastnames_b200.dll cannot set an earlier family's Number Names file aside as a new family begins (the
# "(earlier family)" file read-only, open elsewhere, a link: b200lastnames.cpp SetAside, Waiting), that file stays where
# it is, unchanged, and the new family's numbers are kept in the waiting file beside it until it can be moved, as the
# Last Names record's (vf2_last_names.waiting_path).
WAITING_TAIL = " (waiting to be set aside)"
SHORT_WAITING_TAIL = " (waiting)"       # beside its short name ("Patcher\\Save <N>")


def waiting_path(folder: Path, slot: int) -> Path:
    """The family's Number Names file while the earlier family's waits to be set aside: its name and " (waiting
    to be set aside).dat"."""
    path = setting_path(folder, slot)
    tail = WAITING_TAIL if path.name.casefold().startswith("virtual families 2") else SHORT_WAITING_TAIL
    return path.with_name(f"{path.stem}{tail}{path.suffix}")


def kept_path(folder: Path, slot: int) -> Path:
    """The file that holds the family's numbers and setting now, as the DLL reads and writes it: the waiting file
    while it is there, else the save's Number Names file. The earlier family's file is never read or written for the
    family playing now."""
    waiting = waiting_path(folder, slot)
    return waiting if lp.long_path(waiting).is_file() else setting_path(folder, slot)


# The waiting numbers of a family that began while the earlier family's file still waited are kept in a numbered
# "(earlier family) <k>.dat" file (k = 2, 3, ...), as the Last Names record's (vf2_last_names.numbered_paths).
_NUMBERED = re.compile(r"^(?:Virtual Families 2 Number Names - Save (\d)|Number Names) \(earlier family\) ([1-9]\d*)\.dat$",
                       re.IGNORECASE)


def numbered_paths(folder: Path, slot: int) -> list[Path]:
    """The numbered "(earlier family) <k>.dat" files beside the save's Number Names file, by k."""
    where = setting_path(folder, slot).parent
    if lp.is_link(where) or not lp.long_path(where).is_dir():
        return []
    found = [(int(m.group(2)), p) for p in lp.iterdir(where)
             for m in [_NUMBERED.match(p.name)] if m and int(m.group(1) or slot) == slot and lp.long_path(p).is_file()]
    return [p for _k, p in sorted(found)]


@dataclass
class Waiting:
    """The slot's earlier family's Number Names file waits to be set aside (waiting_state)."""
    record: Path                    # the earlier family's file, kept unchanged
    path: Path                      # the waiting file: the family's numbers and setting until then
    lines: list[str]                # its lines, after the header
    numbered: list[Path]            # families that began while it waited: their numbers, kept


def waiting_state(folder: Path, slot: int) -> Waiting | None:
    """Whether the slot's earlier family's Number Names file waits to be set aside, and what waits with it (for
    Repair Saves & Logs' "Waiting to be set aside" box, as the Last Names window's); None: it does not."""
    path = waiting_path(folder, slot)
    if not lp.long_path(path).is_file():
        return None
    try:
        text = lp.long_path(path).read_bytes().decode("utf-8-sig", "replace")
    except OSError:
        text = ""
    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line]
    if lines and lines[0] == SETTING_HEADER:
        lines = lines[1:]
    return Waiting(setting_path(folder, slot), path, lines, numbered_paths(folder, slot))


def link_to(folder: Path, slot: int) -> Path | None:
    """The first link (a junction or a symbolic link) on the way from the save folder down to the file, the file
    included: the file is never written through one (it would land outside the save folder). None: no link."""
    return lp.link_on_the_way(Path(folder), kept_path(folder, slot).relative_to(Path(folder)))


def read_lines(folder: Path, slot: int) -> list[str] | None:
    try:
        text = lp.long_path(kept_path(folder, slot)).read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeError):
        return None
    lines = text.splitlines()
    return lines if lines and lines[0] == SETTING_HEADER else None


def read_auto(folder: Path, slot: int) -> bool:
    """The save's setting: True (on) unless its file says "auto<TAB>off"."""
    for line in (read_lines(folder, slot) or [])[1:]:
        parts = line.split("\t")
        if parts[0] == "auto" and len(parts) == 2 and parts[1] in (AUTO_ON, AUTO_OFF):
            return parts[1] == AUTO_ON
    return True


def read_used(folder: Path, slot: int) -> dict[str, set[int]]:
    """Every number the save's file keeps, by the name it numbers (without its number)."""
    out: dict[str, set[int]] = {}
    for line in (read_lines(folder, slot) or [])[1:]:
        parts = line.split("\t")
        if parts[0] == "used" and len(parts) == 3 and parts[1] and parts[2].isdigit() and 0 < int(parts[2]) < 4000:
            out.setdefault(parts[1], set()).add(int(parts[2]))
    return out


def taken_names(used: dict[str, set[int]]) -> set[str]:
    """The numbered names the file's numbers stand for ("Soda II"): never given again."""
    return {f"{base} {gen.roman(n)}" for base, numbers in used.items() for n in numbers}


def used_after(used: dict[str, set[int]], every) -> dict[str, set[int]]:
    """The file's numbers and every number the names ``every`` carry."""
    out = {base: set(numbers) for base, numbers in used.items()}
    for name in every:
        base, value = gen.unnumbered(name), gen.roman_value(name.rsplit(" ", 1)[-1])
        if base != name and value:
            out.setdefault(base, set()).add(value)
    return out


def render(on: bool, used: dict[str, set[int]]) -> bytes:
    """The file's bytes: the header, the setting and every number, sorted."""
    lines = [SETTING_HEADER, f"auto\t{AUTO_ON if on else AUTO_OFF}"]
    lines += [f"used\t{base}\t{n}" for base in sorted(used) for n in sorted(used[base])]
    return ("\n".join(lines) + "\n").encode("utf-8")


def file_after(folder: Path, slot: int, wanted: Numbering) -> tuple[Path, bytes | None, bytes | None]:
    """The file once a numbering is made: (its path, its bytes now (None: none), its bytes after (None: unchanged)).
    A file that is not this patcher's, or one behind a link (link_to), is never replaced. While the earlier family's
    file waits to be set aside, the waiting file (kept_path)."""
    path = kept_path(folder, slot)
    try:
        before = lp.long_path(path).read_bytes()
    except OSError:
        before = None
    if (before is not None and read_lines(folder, slot) is None) or link_to(folder, slot) is not None:
        return path, before, None
    after = render(read_auto(folder, slot), wanted.used)
    return path, before, (None if after == before else after)
