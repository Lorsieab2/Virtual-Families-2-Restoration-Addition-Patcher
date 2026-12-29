"""Names the original game's Details screen cut short, matched to the whole names the Family History log keeps
(Repair Saves & Logs' "Restore names the Details screen cut short").

A port of the Virtual Villagers Fun Patcher's src/vv_cut_names.py (through the Virtual Families 1 patcher's
patcher/vf1_cut_names.py). The stock game's Details screen cut a family member's name for good just by being opened
(runtime/b200_details_sites.py; tests/test_b200_details_names.py runs the game's own code): its name box is 147 pixels
wide (21 spaces of the window's Segoe32Bold), ldwTextControlImpl::Draw deletes bytes from the end of the box's own text
while it is wider than the box, and the screen copies the box back into the member with GetText(.., 13h), which keeps
18 bytes, then CFamilyTree::ChangeName. So "Bartholomew Christopher" (275 pixels) became "Bartholomew", and a 24-byte
name lost all but 18. Full Names on the Details Screen stops new cuts; this puts back the names cut before it was on.
The cut name went into the save, and so into every record written after it.

A living family member's name is the cut of a LONGER whole name the Family History log records, when everything that
can be compared agrees (the Virtual Villagers patcher's rules, for Virtual Families 2's records):

  * the save's name is exactly what the stock screen leaves of that whole name (``details_cut``: the start the stock
    Segoe32Bold draws within the 147-pixel box, vf2_game_text.get_width, at most 18 bytes), so a name the player
    shortened on purpose ("Chapa Wanjiko" -> "Chapa") is never "restored";
  * the same head and body, and the same sex where the log says one (either sex for a name an Appearance changed
    record says changed sex);
  * the whole name is not dead (a Death record with no later Revived record), and no other living family member has it;
  * the whole name is one the Names file can keep (vf2_names.name_problem).

The Family History log keeps no likes or dislikes in its person records, so they are not compared. Only the records of
the family in the save count (after the last Evict Family or Start Over). Exactly one whole name is the member's;
several, or two living family members it could be (the same cut name and looks), decide nothing and are listed, never guessed.

Check Saves & Logs lists what it finds; Repair Saves & Logs restores the whole names, ticked when found, in the save,
the Up to 28 Children, outfit pictures, Revive and Skin Tones files (re-matched to the new save), the Family History
log, the Family Tree Maker's files, the Names file and the Last Names file (vf2_tree_last_names.plan_everyone), with
Repair's own safety: the game closed, the save folder backed up first ("Backup <date> (before repair)"), every file
written through a temporary file and read back, every file put back if anything fails, and a "Renamed" record per
family member in the Family History log. Only reads here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import vf2_family_history as history
import vf2_game_text as game_text
import vf2_last_names as ln
import vf2_long_paths as lp
import vf2_names as names
import vf2_sex_changes

KIND_ID = "cut_names"
LABEL = "Restore names the Details screen cut short"

DETAILS_FONT = "Segoe32Bold"   # the window's font, which the stock name box uses
DETAILS_BOX = 147              # the stock name box: 21 spaces of Segoe32Bold ([scene+130h])
DETAILS_ROOM = 18              # GetText(.., 13h) keeps 18 bytes


@lru_cache(maxsize=1)
def _stock_font():
    return game_text.stock_font(game_text.load_font(DETAILS_FONT))


def details_cut(name: str) -> str | None:
    """What the stock Details screen leaves of ``name`` (the name itself when it is not cut), or None for a name the
    stock box could not hold (a character outside " " to "~": such a name came with a Unicode setting on, which keeps
    names whole)."""
    if not name or any(not 0x20 <= ord(ch) <= 0x7E for ch in name):
        return None
    raw = game_text.encode(name)                # the same bytes: every character is " " to "~"
    font = _stock_font()
    kept = len(raw)
    while kept and game_text.get_width(font, raw[:kept]) > DETAILS_BOX:
        kept -= 1
    return name[:min(kept, DETAILS_ROOM)]


def could_be_cut(full: str, cut: str) -> bool:
    """``cut`` is exactly what the stock Details screen leaves of the longer ``full``."""
    return len(full) > len(cut) and details_cut(full) == cut


@dataclass
class Cut:
    """A living family member whose name the Details screen cut, and the whole name the log keeps."""
    member: ln.Member
    full: str

    @property
    def key(self) -> tuple:
        return self.member.key

    def line(self) -> str:
        m = self.member
        age = "" if m.age_years is None else f", age {m.age_years}"
        return (f"{m.name} -> {self.full} ({m.sex}, head {m.head}, body {m.body}{age}: the Details screen cut it; the "
                "Family History log keeps the whole name)")


@dataclass
class Found:
    cuts: list[Cut] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)      # what is left as it is, and why

    @property
    def renamed(self) -> dict[tuple, str]:
        return {c.key: c.full for c in self.cuts}


def _people(e) -> list[tuple[str, int, int, str | None]]:
    """(name, head, body, sex or None) of each person a record names with their looks (a Renamed record's old and
    new names both)."""
    rows = []
    top = {k: e.get(k) for k in ("Head", "Body", "Sex") if e.get(k) is not None}
    for label in ("Name", "Old name", "New name"):
        if e.get(label) is not None:
            rows.append((e.get(label), top))
    rows += [(value, sub) for _label, value, sub in e.fields if "Head" in sub and "Body" in sub]
    out = []
    for name, looks in rows:
        head, body = (looks.get("Head") or "").strip(), (looks.get("Body") or "").strip()
        if name and head.lstrip("-").isdigit() and body.lstrip("-").isdigit():
            out.append((name, int(head), int(body), looks.get("Sex")))
    return out


def family_part(entries: list) -> list:
    """The records of the family in the save: those after the last Evict Family or Start Over."""
    start = 0
    for i, e in enumerate(entries):
        if e.kind in ("Evict Family", "Start Over"):
            start = i + 1
    return entries[start:]


def log_entries(folder: Path, slot: int) -> list:
    out = []
    for path in history.files(Path(folder), slot):
        out += history.entries(history.log_text(lp.long_path(path).read_bytes().rstrip(b"\0")))
    return out


def _revived(e) -> bool:
    """A Revived record, or before 2026-12-03 an Arrived record "How: Revived ..." (vf2_family_history._take)."""
    return e.kind == "Revived" or (e.kind == "Arrived" and (e.get("How") or "").startswith("Revived"))


def find(folder: Path, slot: int, entries: list | None = None) -> Found:
    """Every living family member whose name the stock Details screen cut, with the whole name the Family History log
    keeps, and what cannot be decided. Reads only."""
    folder = Path(folder)
    part = family_part(entries if entries is not None else log_entries(folder, slot))
    out = Found()
    if not part:
        return out
    members = ln.read_family(folder, slot).members
    living_names = {m.name for m in members}
    sexes: dict[tuple, set[str]] = {}
    died: dict[tuple, int] = {}
    revived: dict[tuple, int] = {}
    sex_changed: set[str] = set()
    for i, e in enumerate(part):
        people = _people(e)
        for name, head, body, sex in people:
            seen = sexes.setdefault((name, head, body), set())
            if sex in ("Male", "Female"):
                seen.add(sex)
        if e.kind == "Death" and people:
            died[people[0][:3]] = i
        elif _revived(e) and people:
            revived[people[0][:3]] = i
        elif e.kind == "Appearance changed":
            changed = vf2_sex_changes.record_name(e.get("Name"), e.get("Old sex"), e.get("New sex"))
            if changed:
                sex_changed.add(changed)

    def dead(full: tuple, cut: tuple) -> bool:
        """Dead, unless revived after their death (under the whole name, or the cut one)."""
        return full in died and max(revived.get(full, -1), revived.get(cut, -1)) < died[full]

    def wholes(m) -> list[str]:
        """The whole names the log keeps that could be this member's."""
        return sorted({name for (name, head, body), seen in sexes.items()
                       if (head, body) == (m.head, m.body) and could_be_cut(name, m.name)
                       and (not seen or seen == {m.sex} or bool({name, m.name} & sex_changed))
                       and not dead((name, head, body), (m.name, head, body)) and name not in living_names
                       and names.name_problem(name) is None})

    for m in members:
        if m.stored != m.name or m.name.endswith(names.MARK):
            continue                                    # a short form: its whole name is the Names file's
        found = wholes(m)
        if not found:
            continue
        # everyone living a whole name could be, by the same rule (either sex once a sex change is on record)
        rivals = [o for o in members if (o.name, o.head, o.body) == (m.name, m.head, m.body)
                  and set(found) & set(wholes(o))]
        if len(rivals) > 1:
            sex = f"{m.sex}, " if all(o.sex == m.sex for o in rivals) else ""
            note = (f"{len(rivals)} living family members are called {m.name} ({sex}head {m.head}, body "
                    f"{m.body}), so which of them is {' or '.join(found)} cannot be told; their names are left as "
                    "they are")
            if note not in out.notes:
                out.notes.append(note)
            continue
        if len(found) > 1:
            out.notes.append(f"{m.name} ({m.sex}, head {m.head}, body {m.body}) could be {' or '.join(found)}; the "
                             "name is left as it is")
            continue
        out.cuts.append(Cut(m, found[0]))
    return out
