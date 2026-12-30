"""A family member's sex can change during play: Change sex (Change Sex and Gender Presentation,
runtime/native/b200gender, from the Story / Cheat Upgrades page or Change Appearance) and Original Looks' Reset to
original.  Nothing else on the record changes -- the name, head and body stay, earlier generations' Family Tree
entries and the parents recorded on any record stay as recorded.  The Virtual Villagers patcher's vv_sex_changes.py,
ported.

Each change is written, one line, to the save's own Sex Changes file:

    <save folder>\\Patcher\\Save <N>\\Sex Changes.txt, or the longer (vf2_save_layout)
    <save folder>\\Virtual Families 2 Patcher\\Save <N>\\Data\\Sex Changes\\Sex Changes - Save <N>.txt

    <old>\\t<new>\\t<name>\\r\\n        old / new: M or F; the name as the save holds it (vf2_game_text's stored form)

and the Family History log gets an "Appearance changed" record with "  Old sex: Male" / "  New sex: Female" lines.

THE ONE RULE (same_sex): two looks at a family member agree on the sex when they say the same sex, or when either
does not say, or when the member's name is one the Sex Changes file (or an Appearance changed record's Old sex /
New sex lines) names.  A member named there is the same person whichever sex a record shows -- never a death and a
new arrival, never a sex to "fix".  Two candidates stay a question, as before: this rule only lets a candidate
through, it never picks one.  Nothing here writes."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import vf2_game_text as game_text
import vf2_long_paths as lp
import vf2_save_layout as layout

KIND = "Sex Changes"
SEX_LINE = re.compile(r"^\s*(Old|New) sex:\s*(\S.*?)\s*$", re.I)


@dataclass(frozen=True)
class SexChange:
    old: str        # "M" or "F"
    new: str
    name: str       # the stored name (the save's own form)


def path(folder: Path, slot: int) -> Path:
    """The slot's Sex Changes file (b200gender.cpp, looks_common.h DataPath)."""
    return layout.slot_place(folder, int(slot), "Data", KIND, f"{KIND} - Save {int(slot)}.txt")


def letter(sex) -> str | None:
    """"M" / "F" for any way a tool writes a sex ("Male", "female", "M", ...), else None.  A number is not read
    here: the save's 0 / 1 are vf2_genealogy.SEX_WORDS."""
    if sex is None:
        return None
    text = str(sex).strip().upper()
    return text[:1] if text[:1] in ("M", "F") else None


def parse(raw: bytes) -> list[SexChange]:
    out = []
    for line in raw.split(b"\n"):
        parts = line.rstrip(b"\r").split(b"\t", 2)
        if len(parts) != 3 or len(parts[0].strip()) != 1 or len(parts[1].strip()) != 1:
            continue
        old, new = letter(parts[0].decode("utf-8", "replace")), letter(parts[1].decode("utf-8", "replace"))
        name = game_text.decode(parts[2])
        if old and new and old != new and name:
            out.append(SexChange(old, new, name))
    return out


def read(folder: Path, slot: int) -> list[SexChange]:
    """Every change the slot's file holds, in order; an unreadable or missing file is no changes."""
    try:
        return parse(lp.long_path(path(folder, slot)).read_bytes())
    except OSError:
        return []


def changed_names(folder: Path | None, slot: int | None, extra=()) -> set[str]:
    """The names whose sex changed: the slot's file, plus `extra` (names a tool found in the Family History log's
    records, record_name)."""
    out = {n for n in extra if n}
    if folder is not None and slot is not None:
        out |= {c.name for c in read(folder, slot)}
    return out


def record_name(name: str | None, old_sex: str | None, new_sex: str | None) -> str | None:
    """The family member an "Appearance changed" record (its Name, Old sex and New sex lines) says changed sex --
    the two sexes differ -- else None."""
    old, new = letter(old_sex), letter(new_sex)
    return name if name and old and new and old != new else None


def is_sex_line(line: str) -> bool:
    """An Appearance changed record's "Old sex:" / "New sex:" line: kept as written, never a contradiction."""
    return bool(SEX_LINE.match(line))


def same_sex(name, sex_a, sex_b, changed=frozenset()) -> bool:
    """THE rule: True when the two sexes agree (a side that does not say agrees), or when `name` (a name or several)
    is one whose sex changed."""
    if sex_a is None or sex_b is None or sex_a == "" or sex_b == "":
        return True
    a, b = letter(sex_a), letter(sex_b)
    if a is not None and b is not None:
        if a == b:
            return True
    elif str(sex_a).strip().lower() == str(sex_b).strip().lower():
        return True
    names = (name,) if isinstance(name, str) or name is None else tuple(name)
    return any(n in changed for n in names if n)
