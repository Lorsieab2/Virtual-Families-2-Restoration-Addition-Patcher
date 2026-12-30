"""Check Saves & Logs and Repair Saves & Logs: the Virtual Villagers Fun Patcher's two log tools (its
src/vv_log_tools.py and scripts/vvfp_consistency_check.py), for one family of Virtual Families 2. Ported from the
Virtual Families 1 patcher's patcher/vf1_log_tools.py, on Virtual Families 2's own formats.

Check Saves & Logs only reads. It looks at everything the game and the patcher keep for one save slot and says,
file by file, what agrees with the save and what does not:

    OK          the file agrees with the save (and with the other files where they overlap)
    WRONG       confirmed wrong; the line says whether Repair Saves & Logs can put it right
    NOTE        a difference that is not proof of an error (a log is a lower bound: it began later, or a patch
                was off for a while), or something left as it is on purpose
    UNCHECKED   nothing to check it against, or it could not be read

What is checked (the source of truth for each is the save, `Virtual Families 2<N>.ldw`):
    * the save and its one older copy, the previous save N+20 (docs/vf2-save-format.md section 1: the game renames
      N to N+20 before it writes N, and no code path makes an N+40): readable as the game loads it
      (vf2_save_reader.parse_family_save), not cut short;
    * the slot menu's name in the settings file (`Virtual Families 20.ldw`, vf2_rename_family.menu_name) against the
      save's player name (gs+0x25ABC; docs/vf2-save-format.md section 11);
    * the values the game's own setters keep within a range, for every family member the save holds (an active
      record), where Virtual Families 2's docs or code give the range (RANGES below);
    * the Family History log (docs/FAMILY_HISTORY.md, vf2_family_history): each file readable, not cut off in the
      middle of a record, at most 2000 records, its "Family:" line; the family members in the save against the
      records that name them, the Death records of people alive in the save, the log's generation against the save's;
    * the Names file (the whole names of long names, vf2_names): its header, damaged lines, and short forms in the
      save that have no line, with the whole name the logs prove;
    * the Up to 28 Children, outfit pictures, Revive and Skin Tones files (N and N+20): readable as their DLLs read
      them (vf2_copy_slot.read_sidecar), and describing the save beside them (the FNV-1a 64 hash and size they carry);
    * the Last Names file (vf2_last_names): readable, lines nothing reads, two lines for one person that disagree;
    * the Family Statistics state file (docs/FAMILY_STATISTICS.md): its version line, and temporary files left beside
      it;
    * the game's own log, `ldwLog.txt` (every family shares it; Keep the Game's Own Log): readable, no NUL bytes.

Repair Saves & Logs puts right only what can be put right safely, only what the player ticks, only while the game
is closed, and only after the whole save folder is backed up with Back Up Saves' own copier ("<date> Before
Repair", listed by Restore Saves):
    * End cut-off records: a Family History file that ends in the middle of a line (the game stopped while writing
      it) gets its line ended, so the next record starts on a line of its own; a run of NUL bytes at its end (left
      by a crash) is taken off first. Nothing already written is changed.
    * Set damaged data files aside: an Up to 28 Children, outfit pictures, Revive or Skin Tones file its DLL cannot
      read is moved beside itself as "<name less .dat>.unreadable-<k>.dat", exactly as the DLL does at the next load
      (b200kids.cpp, b200outfits.cpp, b200revive.cpp, b200skin.cpp MoveAside); never deleted.
    * Restore whole names from the logs: a long name the save keeps as its short form ("Alexandrina Mon...") whose
      line the Names file lost gets it back, when the Family History log names exactly one whole name with that
      short form. Lines are only added; nothing in the file is changed.
    * Reset values the game cannot hold: a value outside the range the game's own setter keeps it in is set to the
      nearest end of that range. Only the save the game loads, slot N, is written; its Children, outfit pictures,
      Revive and Skin Tones files that described it are re-matched to it (vf2_copy_slot.sidecar_rekeys).
What older records lack (the Virtual Villagers patcher's retroactive additions, src/vv_log_additions.py): Check Saves
& Logs lists it, and Repair Saves & Logs offers each kind under "Add what older records lack", ticked or not as the
kind's default says, after the repairs:
    * Babies lost with their mother (the Virtual Villagers patcher's src/vv_log_additions.py plan_lost): ticked when
      found. A mother who died expecting never gives birth (the physiology pass, the only delivery, runs for the
      living only), and since this patch's b200history.cpp her Death record says so ("  Nursing: yes, 2 babies (never
      born: lost with their mother)") and a "Lost before birth" record follows it. An older Death record gets what it
      lacks of the two (the line before its "  Head:" line, a "[backfilled, no date] Lost before birth <n>" record
      after it) only when the save's dead record of her name and looks still has its pregnancy field set (only the
      delivery clears it). When only the log hints at it (her Conception with no Birth after it, then her Death, and
      no record of her in the save), the player is ASKED, as the Virtual Villagers patcher asks (its plan_lost; the
      owner's answer to Q47, 2026-12-14: "Ask like VV"; until then this was a note and nothing was written): "<name>
      (head h, body b) was expecting N babies, and no Birth follows; <why>. Were the babies lost with her, never
      born?", with "Yes: her Death record, age A" and "Don't know (add nothing)". Yes adds the two as the save's proof
      does, its record's note saying it was the player's answer; the answer is kept in the slot's Log Decisions file
      (vf2_answered_questions), so the question is not asked again, and a kept answer is carried out again as given
      when the records are missing again. "Don't know" adds nothing, is not kept and is asked again. A save whose
      dead record of her says she was not expecting settles it: a note, nothing written. Namesakes are listed, never
      guessed.
    * Renamed records for family members renamed between two saves with none written (the Virtual Villagers
      patcher's src/vv_log_retro_records.py plan_renames; the owner, 2026-12-06: "retroactively fill old logs when you
      can too"): ticked when found. A family member the previous save (N+20) or a backup holds under another whole
      name, with the same sex, head, body and parents' looks and nobody else who could be them, was renamed with no
      record: a "[backfilled, no date] Renamed <n>" record is added, marked recorded afterwards and naming the two
      copies (vf2_retro_renames, docs/FAMILY_HISTORY.md). Never guessed; never twice.
    * Death records of family members the Family Tree shows dead with none written (the Virtual Villagers patcher's
      src/vv_missing_deaths.py; the owner, 2026-12-06: every death is logged): ticked when found. A Family Tree
      place the game set to -1 (CFamilyTree::ReportDeath, the only writer) is a death the save proves; with no Death
      record of that name and sex in the family's part of the log, a "[backfilled, no date] Death <n>" record is
      added, marked recorded afterwards (docs/FAMILY_HISTORY.md). Namesakes the log cannot tell apart are listed,
      never guessed.
    * Revive records of family members who died with none made (the Virtual Villagers patcher runs its revival
      backfill inside Repair): ticked when found; Add Earlier Deaths to Revive's planning (vf2_revive.plan and
      settle) for this family's two saves only, its changes written by repair() like every other kind's.
    * Restore names the Details screen cut short (the Virtual Villagers patcher's src/vv_cut_names.py; vf2_cut_names):
      a living family member's name the original game's Details screen cut ("Bartholomew Christopher" became
      "Bartholomew") gets back the whole name the Family History log keeps for the same head, body and sex, when the
      save's name is exactly what the stock screen leaves of it and nothing else could be them. Ticked when found.
    * Give last names to everyone in the family tree (the owner, 2026-12-04; vf2_tree_last_names): unticked by
      default. Never asked about by the close-time check (vf2_close_check), which asks only about what is wrong; nor
      are the two renames around it.
    * Number duplicate names (the Virtual Villagers patcher's src/vv_number_names.py; vf2_number_names): family
      members who share a name, the dead too, numbered "Soda I", "Soda II"... oldest first, as the Family Tree Maker
      numbers them on its picture. Ticked when found, as the Virtual Villagers patcher's row is.
      Both rename family members everywhere, as the last names above do (vf2_tree_last_names.plan_everyone): the
      save, the Children, outfit pictures, Revive and Skin Tones files (re-matched to the new save), the Family History
      log, the Family Tree Maker's files, the Names file and the Last Names file, with a "Renamed" record per person.
      Both sit, and run, where the Virtual Villagers patcher has its rows: after the records added above, the cut
      names before the last names and the numbering after them, each planned again on the files everything before it
      left (so the numbering never works from a cut name, and the Renamed records of older renames read the names as
      they were).
The kinds are a registry (KINDS: id, label, check, default tick, addition, the gray note when it finds nothing): a
new kind is one entry, its check adding its lines to the report and returning its row, whose changes repair() writes.
Every kind is a row of the checklist (CheckResult.rows), disabled when it has nothing to do. Each addition is planned
again on the files everything before it left, so a repair and an addition, or two additions, may change one file.
Every file is written through a temporary file and read back; if anything fails, every file already changed is put
back. A WRONG line that is not repairable (a save cut short, a Last Names file that is not one) says what to do.

Copied from the Virtual Villagers patcher, through Virtual Families 1's: the four verdicts and the report's layout,
the Check / Repair split, the game-closed rule, the backup first, a checklist of what to repair. Not copied (Virtual
Villagers only): its heathens, masks, skills, totems, graves, Esteemed Elders, grave jobs, the "?" names of an older
build, the first-load cross-check and its re-arm markers, and its other questions to the player (ASK). The one
question asked here is the babies lost with their mother (above); the read-only reconciliation's are vf2_reconcile's.

Not copied from Virtual Families 1, because Virtual Families 2 does not have it or its docs do not establish it:
    * the second older copy N+40: Virtual Families 2 keeps only N+20 (docs/vf2-save-format.md section 1, "N+40
      files: none");
    * the `Slot <N>.ini` check: Virtual Families 2 keeps no per-slot settings file (the Time Controls DLL's settings
      sit beside the game; its only per-slot file is a paid time skip under way, not a setting, docs/vf2-save-format.md
      section 1);
    * the ranges of dirtiness, the toilet need (poo) and fertility: no Virtual Families 2 doc or code states their
      setters' ranges, so they are not checked;
    * the upper end of happiness and hunger: runtime/native/b200story/b200story.cpp says SetHappiness and SetHunger
      keep them from 1 to 100, but docs/REQUEST_LEDGER.md (Max out Happiness / Energy / Fed) says those setters clamp
      only the low end, so only the low end (1, where both agree) is checked;
    * the upper end of "Wants kids?" (procreation desire): docs/vf2-save-format.md section 4 says 1..99, but a real
      save (the fixture tests/fixtures/vf2_saves/ten_generations_slot4.ldw.gz) holds 100 in two family members, and
      live data outranks the doc, so only the low end (1) is checked.
"""
from __future__ import annotations

import os
import re
import struct
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_copy_slot as copy_slot
import vf2_family_history as history
import vf2_game_text as game_text
import vf2_genealogy as gen
import vf2_last_names as last_names
import vf2_long_paths as lp
import vf2_names as names
import vf2_rename_family as rename
import vf2_save_backup as save_backup
import vf2_save_layout as layout
import vf2_save_reader as reader

VERDICTS = ("OK", "WRONG", "NOTE", "UNCHECKED")
SLOTS = tuple(reader.FAMILY_SLOTS)
BACKUP_LABEL = save_backup.BEFORE_REPAIR
PREVIOUS = reader.PREVIOUS_SAVE_OFFSET           # 20: ldwGameState::Save renames N to N+20 (docs section 1)
RECORDS_PER_FILE = 2000                          # b200history.cpp: "after 2000 records the next one opens file <k+1>"
STATISTICS_HEADER = "VF FAMILY STATISTICS v1 game=2"   # docs/FAMILY_STATISTICS.md, the state file's first line

# The ranges the game's own setters keep each value in: (offset in CVillagerState, what it is, lowest, highest or None
# when only the low end is established). CVillagerState is at villager record +0xA8 (vf2_save_reader._parse_villager,
# docs/vf2-save-format.md section 4).
STATE_AT = 0xA8
RANGES = (
    # docs/vf2-save-format.md section 4: SetHealth / AdjustHealth clamp to 0..100
    (0x0C, "health", 0, 100),
    # docs/discoveries.md (2026-07-23): the preserved CVillagerState::SetEnergy clamps the value to 1-100
    (0x34, "energy", 1, 100),
    # b200story.cpp kStoryRange and docs/REQUEST_LEDGER.md agree on the low end only (see the module docstring)
    (0x38, "happiness", 1, None),
    # docs/vf2-save-format.md section 4: happiness trend (-500..500)
    (0x3C, "happiness trend", -500, 500),
    # b200story.cpp: SetHunger's minimum is 1 (the upper end, as for happiness, is not established)
    (0x40, "hunger", 1, None),
    # docs/vf2-save-format.md section 4 says 1..99; a real save holds 100, so only the low end
    (0x50, "\"Wants kids?\"", 1, None),
)

# The sidecars beside each save (vf2_copy_slot.SIDECAR_FOLDERS: b200kids / b200outfits / b200skin SidecarPath,
# vf2_revive), each read as its DLL reads it.
SIDECARS = tuple((kind, copy_slot.SIDECAR_WHAT[kind] + " file") for kind in copy_slot.SIDECAR_FOLDERS)
# Why the Family History log is not checked when it, or a folder on its way, is a link (vf2_family_history.links).
HISTORY_BEHIND_A_LINK = ("not checked: the Family History log is reached through a link (a junction or a symbolic "
                         "link) to another place, and a log is never read or edited through a link.")
# The fields of a record that name a family member (docs/FAMILY_HISTORY.md).
NAME_LABELS = ("Name", "Child", "Mother", "Father", "Family member", "Married", "Divorced", "Parent",
               "Parent (married in)", "Old name", "New name")


class LogToolError(Exception):
    """Nothing was done; the message says why."""


class GameRunning(LogToolError):
    """The game that saves in this folder is running."""


class NothingToRepair(LogToolError):
    """What was ticked has nothing left to do: nothing was backed up or changed. Repair Saves & Logs then backs up and
    keeps the setting and the answers all the same (back_up), as the Virtual Villagers patcher's Repair, which has no
    such refusal."""


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------


@dataclass
class Report:
    lines: list[tuple[str, str, str]] = field(default_factory=list)   # (file, verdict, text)

    def add(self, file: str, verdict: str, text: str) -> None:
        self.lines.append((file, verdict, text))

    def counts(self) -> dict[str, int]:
        out = {verdict: 0 for verdict in VERDICTS}
        for _file, verdict, _text in self.lines:
            out[verdict] = out.get(verdict, 0) + 1
        return out

    def render(self) -> str:
        out, current = [], None
        for file, verdict, text in self.lines:
            if file != current:
                out.append("")
                out.append(f"== {file}")
                current = file
            out.append(f"  {verdict:<9} {text}")
        return "\n".join(out).lstrip("\n")


@dataclass(frozen=True)
class Change:
    """One file a repair writes: its bytes before (None: not there) and after, or the place it is moved to."""
    path: Path
    original: bytes | None
    updated: bytes | None = None
    moved_to: Path | None = None


@dataclass
class Repair:
    """One row of Repair Saves & Logs' checklist."""
    id: str
    title: str
    lines: list[str] = field(default_factory=list)       # what it does, one line per thing
    changes: list[Change] = field(default_factory=list)
    default: bool = True          # ticked when the checklist opens (the kind's default, KINDS)
    addition: bool = False        # adds what older records lack (not a repair of something wrong)
    renames: bool = False         # renames family members (the kind's, KINDS): planned again after the repairs
    # the people it renames, for their Renamed records: (old name, new name, age or None, sex, head, body)
    renamed: list[tuple] = field(default_factory=list)
    count: int | None = None      # how many things it puts right or adds (None: one per line)

    @property
    def found(self) -> int:
        return self.count if self.count is not None else len(self.lines)


@dataclass
class Row:
    """One kind as the Repair Saves & Logs checklist shows it (every kind has a row, as the Virtual Villagers
    patcher's checklist: one with nothing to do is shown disabled, with a gray note saying why)."""
    id: str
    label: str
    fix: Repair | None            # None: nothing to do (the row is shown disabled)
    note: str                     # the gray note under a row with nothing to do
    addition: bool = False
    noun: bool = False            # the label names what is added ("Add <label>: N decided")
    questions: int = 0            # the questions for the player it asks (Repair Saves & Logs: Answer the questions...)

    @property
    def text(self) -> str:
        """The row's words with its count, in the Virtual Villagers patcher's wording: "Add <what>: N decided" for an
        addition named by what it adds, "<label>: N found" for the rest; then ", N question(s) for you" when it asks
        (its gui.py _repair_checklist: `if kind.asked`)."""
        found = self.fix.found if self.fix is not None else 0
        text = (f"Add {self.label[0].lower() + self.label[1:]}: {found} decided" if self.noun
                else f"{self.label}: {found} found")
        return text + (f", {self.questions} question(s) for you" if self.questions else "")


@dataclass
class CheckResult:
    folder: Path
    slot: int
    family: str
    text: str
    counts: dict[str, int] = field(default_factory=dict)
    repairs: list[Repair] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)        # every kind, in KINDS order (the checklist's rows)
    questions: list = field(default_factory=list)   # the questions for the player (LostQuestion), not answered yet

    @property
    def wrong(self) -> int:
        return self.counts.get("WRONG", 0)

    @property
    def summary(self) -> str:
        parts = ", ".join(f"{self.counts.get(v, 0)} {v}" for v in VERDICTS)
        verdict = "nothing is confirmed wrong" if not self.wrong else f"{self.wrong} confirmed wrong"
        if self.repairs:
            verdict += f"; Repair Saves & Logs can do {len(self.repairs)} thing(s)"
        return f"Save {self.slot}: {verdict} ({parts})."


# ---------------------------------------------------------------------------
# Small readers
# ---------------------------------------------------------------------------


def save_path(folder: Path, number: int) -> Path:
    return Path(folder) / reader.save_file_name(number)


def _read(path: Path) -> bytes | None:
    try:
        return lp.long_path(path).read_bytes()
    except FileNotFoundError:
        return None


def _rel(folder: Path, path: Path) -> str:
    try:
        return str(path.relative_to(folder))
    except ValueError:
        return str(path)


def _history_label(folder: Path, slot: int) -> str:
    """The Family History log in the report: its folder, below the save folder."""
    return _rel(folder, history.history_folder(folder, slot))


def _names(values, limit: int = 12) -> str:
    values = list(values)
    more = f" and {len(values) - limit} more" if len(values) > limit else ""
    return ", ".join(values[:limit]) + more


def _aside(path: Path) -> Path:
    """Where a damaged file is set aside: "<name less .dat>.unreadable-<k>.dat", k the first free number (the DLLs'
    own MoveAside; vf2_revive._aside)."""
    stem = path.name[:-4] if path.name.lower().endswith(".dat") else path.name
    k = 1
    while lp.long_path(path.parent / f"{stem}.unreadable-{k}.dat").exists():
        k += 1
    return path.parent / f"{stem}.unreadable-{k}.dat"


# ---------------------------------------------------------------------------
# The checks, one per file
# ---------------------------------------------------------------------------


def _check_saves(report: Report, folder: Path, slot: int) -> dict[int, bytes]:
    """The save and its previous save; returns the bytes of each one there (by save number)."""
    found: dict[int, bytes] = {}
    for number in (slot, slot + PREVIOUS):
        path = save_path(folder, number)
        label = path.name
        try:
            data = _read(path)
        except OSError as exc:
            report.add(label, "UNCHECKED", f"could not be read ({exc})")
            continue
        if data is None:
            if number == slot:
                report.add(label, "WRONG", "is not there: this slot has no family. Not repairable here.")
            continue
        found[number] = data
        own = number == slot
        verdict = "WRONG" if own else "NOTE"
        what = ("the game cannot load it; Restore Saves can put back a backup of it (not repairable here)" if own
                else "the previous save, which the game never loads")
        # ldwGameState::Load: the 16-byte header, magic "ldwg" and the payload size at +12 (vf2_save_reader).
        if (len(data) >= reader.HEADER_SIZE and data[:4] == reader.MAGIC
                and struct.unpack_from("<I", data, 12)[0] == reader.GAME_DATA_SIZE
                and len(data) != reader.GAME_FILE_SIZE):
            if len(data) < reader.GAME_FILE_SIZE:
                report.add(label, verdict, f"is cut short: {len(data):,} of {reader.GAME_FILE_SIZE:,} bytes: {what}.")
            else:
                report.add(label, verdict, f"has {len(data) - reader.GAME_FILE_SIZE:,} byte(s) after the save, so its "
                                           f"size is not the one its header gives: {what}.")
            continue
        try:
            save = reader.parse_family_save(data)
        except (reader.SaveFormatError, struct.error, ValueError) as exc:
            report.add(label, verdict, f"is not a save the game loads ({exc}): {what}.")
            continue
        if own:
            home, away = save.household(), save.away()
            report.add(label, "OK", f"reads as a save: generation {save.family_tree.num_generations}, {len(home)} "
                                    f"family member(s) at home" + (f", {len(away)} away" if away else "") + ".")
        else:
            report.add(label, "OK", "reads as a save (the previous save, which the game never loads).")
    return found


def _check_menu(report: Report, folder: Path, slot: int, data: bytes) -> None:
    path = rename.settings_path(folder)
    try:
        settings = _read(path)
    except OSError as exc:
        report.add(path.name, "UNCHECKED", f"could not be read ({exc})")
        return
    if settings is None:
        report.add(path.name, "NOTE", "is not there; the game makes it again at its next start.")
        return
    menu, own = rename.menu_name(settings, slot), rename.save_name(data)
    if menu is None:
        report.add(path.name, "NOTE", "is not a settings file this tool can read; the game makes the slot menu "
                                      "again from the saves at its next start.")
    elif own is not None and menu != own:
        report.add(path.name, "NOTE", f"the slot menu says \"{rename.shown(menu)}\" for Save {slot}, the save "
                                      f"\"{rename.shown(own)}\"; the game puts the slot menu right from the saves at "
                                      "its next start.")
    else:
        report.add(path.name, "OK", f"the slot menu's name for Save {slot} is the save's.")


def record_offset(slot: int) -> int:
    """File offset of villager record ``slot`` (vf2_save_reader._parse_villager)."""
    return reader.gs_to_file(reader.GS_VILLAGERS) + slot * reader.VILLAGER_RECORD_SIZE


def out_of_range(data: bytes) -> list[tuple[int, int, int, str, str]]:
    """(file offset, value, the value the game would keep, whose, what) of every value of a family member in the save
    (an active record) outside its range."""
    save = reader.parse_family_save(data)
    out = []
    for v in save.villagers:
        if not v.active:
            continue
        base = record_offset(v.slot) + STATE_AT
        for off, what, low, high in RANGES:
            at = base + off
            value = struct.unpack_from("<i", data, at)[0]
            if value < low or (high is not None and value > high):
                fixed = max(low, value if high is None else min(high, value))
                out.append((at, value, fixed, v.name or f"(no name, slot {v.slot})", what))
    return out


def _check_ranges(report: Report, path: Path, data: bytes) -> Repair | None:
    label = f"{path.name} (values)"
    try:
        bad = out_of_range(data)
    except (reader.SaveFormatError, struct.error, ValueError) as exc:
        report.add(label, "UNCHECKED", f"could not be read ({exc})")
        return None
    if not bad:
        report.add(label, "OK", "every family member's health, energy, happiness, happiness trend, hunger and \"Wants "
                                "kids?\" are within the game's ranges.")
        return None
    updated = bytearray(data)
    lines = []
    for at, value, fixed, who, what in bad:
        struct.pack_into("<i", updated, at, fixed)
        line = f"{who}: {what} {value:,}, which the game keeps within its range; reset to {fixed:,}"
        lines.append(line)
        report.add(label, "WRONG", f"{line} by Repair Saves & Logs (repairable).")
    return Repair("reset_values", "Reset values the game cannot hold", lines, [Change(path, data, bytes(updated))])


@dataclass
class _Log:
    entries: list = field(default_factory=list)          # every record of every file, in order
    names: set = field(default_factory=set)              # every whole name the log writes
    files: int = 0


def _looks(e) -> list[tuple[str, str, str]]:
    """(name, head, body) of each person a record names with their looks (a Renamed record by the new name, which
    the save holds)."""
    out = []
    head, body = e.get("Head"), e.get("Body")
    if head is not None and body is not None:
        for label in ("Name", "New name"):
            if e.get(label) is not None:
                out.append((e.get(label), head, body))
    for _label, value, sub in e.fields:
        if "Head" in sub and "Body" in sub:
            out.append((value, sub["Head"], sub["Body"]))
    return out


def _check_history(report: Report, folder: Path, slot: int) -> tuple[_Log | None, Repair | None]:
    paths = history.files(folder, slot)
    label_root = _history_label(folder, slot)
    # A log, or a folder on its way, that is a link is never read (vf2_family_history.links): said as the reason,
    # not as a missing log.
    linked = history.links(folder, slot)
    for link in linked:
        report.add(_rel(folder, link), "UNCHECKED", HISTORY_BEHIND_A_LINK)
    if not paths and linked:
        return None, None
    if not paths:
        report.add(label_root, "UNCHECKED", "there is no Family History log (the Family History log patch was off, or "
                                            "the family has not been played with it).")
        return None, None
    log = _Log()
    repair = Repair("end_cut_records", "End cut-off records in the Family History log")
    for path in paths:
        label = _rel(folder, path)
        try:
            data = lp.long_path(path).read_bytes()
        except OSError as exc:
            report.add(label, "UNCHECKED", f"could not be read ({exc})")
            continue
        log.files += 1
        body = data.rstrip(b"\0")
        trailing = len(data) - len(body)
        inner = body.count(b"\0")
        text = history.log_text(body)
        records = history.entries(text)
        log.entries.extend(records)
        for e in records:
            for label_, value, _sub in e.fields:
                if label_ in NAME_LABELS and value and not value.endswith(names.MARK):
                    log.names.add(value)
        first = text.split("\n", 1)[0].rstrip("\r")
        if first.startswith("Family: "):
            m = re.match(r"^Family: (.*) \(Save \d+\)$", first)
            if m and m.group(1) != "(no name)":
                log.names.add(m.group(1))
        else:
            report.add(label, "NOTE", "does not open with its \"Family:\" line.")
        if len(records) > RECORDS_PER_FILE:
            report.add(label, "NOTE", f"holds {len(records):,} records; the game starts a new file after "
                                      f"{RECORDS_PER_FILE:,}.")
        if inner:
            report.add(label, "NOTE", f"holds {inner:,} NUL byte(s) inside it; the lines around them are read as they "
                                      "are.")
        ending = None
        if body and not body.endswith(b"\n"):
            ending = b"\r\n\r\n" if records else b"\r\n"         # b200history.cpp NL(): "\r\n"
            report.add(label, "WRONG", "ends in the middle of a line (the game stopped while writing it), so the next "
                                       "record would run into it: Repair Saves & Logs ends the line (repairable).")
        elif records and not body.endswith(b"\n\n") and not body.endswith(b"\r\n\r\n"):
            ending = b"\r\n"
            report.add(label, "NOTE", "its last record has no blank line after it (the game stopped while writing "
                                      "it): Repair Saves & Logs adds it.")
        if trailing:
            report.add(label, "WRONG", f"ends in {trailing:,} NUL byte(s) (left by a crash): Repair Saves & Logs takes "
                                       "them off (repairable).")
            ending = ending if ending is not None else b""
        if ending is not None:
            repair.lines.append(f"{label}: " + ("NUL bytes taken off; " if trailing else "")
                                + ("line ended" if ending else "nothing else changed"))
            repair.changes.append(Change(path, data, body + ending))
        elif not inner:
            report.add(label, "OK", f"{len(records):,} record(s), each whole.")
    return log, (repair if repair.changes else None)


def family_part(entries: list) -> list:
    """The records of the family in the save: those after the last Evict Family or Start Over."""
    start = 0
    for i, e in enumerate(entries):
        if e.kind in ("Evict Family", "Start Over"):
            start = i + 1
    return entries[start:]


def _key(e) -> tuple[str, str, str]:
    return e.get("Name", ""), (e.get("Head") or "").strip(), (e.get("Body") or "").strip()


def _revived(e) -> bool:
    """A Revived record, or before 2026-12-03 an Arrived record "How: Revived ..." (vf2_family_history._take)."""
    return e.kind == "Revived" or (e.kind == "Arrived" and (e.get("How") or "").startswith("Revived"))


def _check_history_against_save(report: Report, folder: Path, slot: int, log: _Log, save) -> None:
    label = f"{_history_label(folder, slot)} (against the save)"
    part = family_part(log.entries)
    numbers: dict[tuple[str, int], int] = {}
    for e in log.entries:
        numbers[(e.kind, e.number)] = numbers.get((e.kind, e.number), 0) + 1
    twice = sorted(f"{kind} {n}" for (kind, n), count in numbers.items() if count > 1)
    if twice:
        report.add(label, "NOTE", f"record numbers used more than once: {_names(twice)} (kept as they are; a repeat is "
                                  "not a lost record).")
    named = set()
    for e in part:
        for name, head, body in _looks(e):
            named.add((name, head.strip(), body.strip()))
    book = names.Book(folder)
    living = [(book.full(slot, v.name), str(v.head), str(v.body)) for v in save.villagers if v.active and v.health > 0]
    missing = [key[0] for key in living if key not in named]
    if missing:
        report.add(label, "NOTE", f"{len(missing)} family member(s) in the save have no record in the log (it began "
                                  f"after they joined, or the patch was off then): {_names(missing)}.")
    else:
        report.add(label, "OK", f"every family member in the save ({len(living)}) has a record in the log.")
    alive = set(living)
    for i, e in enumerate(part):
        if e.kind != "Death":
            continue
        key = _key(e)
        revived = any(_revived(later) and _key(later) == key for later in part[i + 1:])
        if key in alive and not revived:
            report.add(label, "NOTE", f"{key[0]} is recorded as dead (Death {e.number}) but is alive in the save (a "
                                      "namesake with the same looks, or a backup restored).")
    generations = [g for e in part if (g := e.generation()) is not None]
    current = save.family_tree.num_generations
    if generations and current:
        top = max(generations)
        if top > current:
            report.add(label, "NOTE", f"the log reaches generation {top}, the save {current} (the log is ahead of the "
                                      "save: the game was closed without saving, or a backup was restored).")
        elif top < current:
            report.add(label, "NOTE", f"the log reaches generation {top}, the save {current} (the log began later, or "
                                      "the patch was off for a generation).")
        else:
            report.add(label, "OK", f"the log and the save are both at generation {top}.")


def short_form_of(full: str, short: str, room: int) -> bool:
    """True when ``short`` is the short form the game makes of ``full`` for a field of ``room`` bytes (vf2_names.
    short_form: the longest start that fits, cut between whole characters, trailing spaces dropped, then "..." or
    "<n>...")."""
    mark = names.MARK
    if full == short or not short.endswith(mark) or names.size(full) <= room:
        return False
    number = re.search(r"(\d*)" + re.escape(mark) + r"$", short)
    tails = ([f"{number.group(1)}{mark}"] if number and number.group(1) else []) + [mark]
    for tail in tails:
        if len(tail) > room:
            continue
        if game_text.decode(game_text.fit(full, room - len(tail))).rstrip(" ") + tail == short:
            return True
    return False


def _short_forms(save) -> list[tuple[str, int]]:
    """Every name the save stores as a short form, with the room of its field (vf2_names.FAMILY_ROOM for the player
    name, MEMBER_ROOM for a family member's)."""
    out: dict[str, int] = {}
    if save.nickname.endswith(names.MARK):
        out[save.nickname] = names.FAMILY_ROOM
    member = [v.name for v in save.villagers if v.active]
    for record in save.family_tree.generations:
        member += [p.name for p in (record.parent1, record.parent2) if p.present]
        member += [p.name for p in record.children]
    for name in member:
        if name.endswith(names.MARK):
            out.setdefault(name, names.MEMBER_ROOM)
    return list(out.items())


def _record_line(entry: names.Entry, version_1: bool) -> str:
    """A line in the file's own version: "VF2 Names 1" has no CRC column (vf2_names.parse)."""
    return f"{entry.short}\t{entry.room}\t{entry.full}" if version_1 else names.record_line(entry)


def _check_names(report: Report, folder: Path, slot: int, save, log: _Log | None) -> Repair | None:
    path = names.names_path(folder, slot)
    label = _rel(folder, path)
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", f"could not be read ({exc})")
        return None
    version_1 = False
    if raw is not None:
        text = raw.decode("utf-8", errors="replace")
        lines = text.split("\n")
        header = lines[0].rstrip("\r") if lines else ""
        if header not in (names.HEADER, names.HEADER_V1):
            report.add(label, "WRONG", "is not a Names file (its first line is not the header), so no whole name in it "
                                       "is read; Restore Saves can put back a backup of it (not repairable here).")
            return None
        version_1 = header == names.HEADER_V1
        entries = names.parse(raw)
        records = [line for line in lines[1:] if line.rstrip("\r")]
        damaged = len(records) - len(entries)
        if damaged > 0:
            report.add(label, "NOTE", f"{damaged} line(s) are damaged (cut short, run into another, or their checksum "
                                      "does not match) or repeat a short form, and are skipped; they are left as they "
                                      "are.")
        else:
            report.add(label, "OK", f"{len(entries)} whole name(s), every line whole.")
    shorts = _short_forms(save)
    book = names.Book(folder)
    lost = [(short, room) for short, room in shorts if book.full(slot, short) == short]
    if not lost:
        if raw is None and shorts:
            report.add(label, "OK", "every short form in the save has its whole name.")
        return None
    repair = Repair("restore_whole_names", "Restore whole names from the logs")
    added: list[names.Entry] = []
    for short, room in lost:
        candidates = sorted(n for n in (log.names if log else ()) if short_form_of(n, short, room))
        if len(candidates) == 1:
            added.append(names.Entry(short, room, candidates[0]))
            repair.lines.append(f"\"{short}\" is \"{candidates[0]}\" (the Family History log)")
            report.add(label, "NOTE", f"\"{short}\" is a short form with no line here, so the game shows it short; the "
                                      f"Family History log names \"{candidates[0]}\": Repair Saves & Logs restores it.")
        elif candidates:
            report.add(label, "NOTE", f"\"{short}\" is a short form with no line here; the log names "
                                      f"{len(candidates)} whole names it could be ({_names(candidates, 4)}), so it is "
                                      "left as it is.")
        else:
            report.add(label, "NOTE", f"\"{short}\" is a short form with no line here, and no log holds its whole "
                                      "name; the game shows it short.")
    if not added:
        return None
    base = raw if raw is not None else (names.HEADER + "\n").encode("utf-8")
    if not base.endswith(b"\n"):
        base += b"\n"
    updated = base + "".join(_record_line(e, version_1) + "\n" for e in added).encode("utf-8")
    if names.parse(updated)[-len(added):] != added:
        return None                               # the file would not read them back (a short form there already)
    repair.changes.append(Change(path, raw, updated))
    return repair


def _check_sidecars(report: Report, folder: Path, slot: int, saves: dict[int, bytes]) -> Repair | None:
    repair = Repair("set_aside", "Set damaged data files aside")
    for kind, what in SIDECARS:
        for number in (slot, slot + PREVIOUS):
            # the file the router reads (vf2_save_layout), and a second copy in another place when there is one
            read_at = copy_slot.sidecar_path(Path(folder), kind, number)
            found = layout.places(Path(folder), kind, copy_slot.sidecar_name(number))
            for path in found or [read_at]:
                label = _rel(folder, path)
                if path != read_at and read_at in found:
                    report.add(label, "NOTE", f"a second {what}, in another place: the game reads "
                                              f"{_rel(folder, read_at)}, the one written last; it is left as it is.")
                    continue
                if path != read_at:
                    report.add(label, "NOTE", f"the {what} is in a place the game does not use (its path would be too "
                                              f"long for the game): the game reads {_rel(folder, read_at)}, which is "
                                              "not there, so the game never reads it; it is left as it is.")
                    continue
                try:
                    data = _read(path)
                except OSError as exc:
                    report.add(label, "UNCHECKED", f"could not be read ({exc})")
                    continue
                if data is None:
                    continue
                sidecar = copy_slot.read_sidecar(kind, data)
                if sidecar is None:
                    report.add(label, "WRONG", f"the {what} is damaged, so the game cannot read it: Repair Saves & Logs "
                                               "sets it aside, never deleted (repairable; the game does the same at its "
                                               "next load).")
                    aside = _aside(path)
                    repair.lines.append(f"{label} -> {aside.name}")
                    repair.changes.append(Change(path, data, None, aside))
                    continue
                save = saves.get(number)
                if save is None:
                    report.add(label, "NOTE", f"the {what} belongs to {save_path(folder, number).name}, which is not "
                                              "there; the game never reads it.")
                elif (sidecar.save_hash, sidecar.save_size) == (copy_slot.fnv1a64(save), len(save)):
                    report.add(label, "OK", f"the {what} describes the save beside it.")
                else:
                    report.add(label, "NOTE", f"the {what} describes another version of "
                                              f"{save_path(folder, number).name} (one written before it, or a backup), "
                                              "so the game does not use it for this save; it is left as it is.")
        for root in layout.kind_folders(Path(folder), kind, slot):         # in each of its places
            names = tuple(f"{reader.save_file_name(number)}.".casefold() for number in (slot, slot + PREVIOUS))
            aside = sorted(p.name for p in lp.glob(root, "*.unreadable-*.dat")
                           if (layout.long_name(folder, p, kind) or "").casefold().startswith(names))
            if aside:
                report.add(_rel(folder, root), "NOTE", f"{len(aside)} damaged file(s) set aside earlier are kept, "
                                                       f"never deleted: {_names(aside, 4)}.")
    return repair if repair.changes else None


def _check_last_names(report: Report, folder: Path, slot: int) -> None:
    path = last_names.kept_path(folder, slot)
    label = _rel(folder, path)
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", f"could not be read ({exc})")
        return
    if raw is None:
        return
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    lines = text.replace("\r\n", "\n").split("\n") if text is not None else []
    if not lines or lines[0] != last_names.RECORD_HEADER:          # vf2_last_names.parse_record: no record then
        report.add(label, "WRONG", "is not a Last Names file (its first line is not the header, or it is not UTF-8), so "
                                   "the game and the patcher read no rules from it; Restore Saves can put back a backup "
                                   "of it (not repairable here).")
        return
    record = last_names.parse_record(text)
    seen: dict[tuple, set] = {}
    for line in lines[1:]:
        parts = line.split("\t")
        if parts[0] == "person" and len(parts) == 6:
            seen.setdefault(tuple(parts[1:5]), set()).add(parts[5])
    clash = sorted(key[0] for key, rules in seen.items() if len(rules) > 1)
    if clash:
        report.add(label, "NOTE", f"two lines for one person that disagree, so neither own rule is used: "
                                  f"{_names(clash)}. Set it again in Last Names... to choose.")
    if record.other:
        report.add(label, "NOTE", f"{len(record.other)} line(s) nothing reads; they are kept as they are.")
    if not clash and not record.other:
        report.add(label, "OK", f"the family's rule ({last_names.RULES[record.family_rule]}), "
                                f"{len(record.own)} own rule(s) and {len(record.used)} last name(s) used.")
    # Wrong last names (the Virtual Villagers patcher's check): the ones the family's rules do not give.
    import vf2_tree_last_names as tree_names
    try:
        wrong = tree_names.check_wrong(folder, slot)
    except (last_names.LastNamesError, gen.GenealogyError, OSError, ValueError) as exc:
        report.add(label, "UNCHECKED", f"the last names could not be checked against the rules ({exc})")
        return
    if wrong:
        report.add(label, "NOTE", f"{len(wrong)} last name(s) are not what the rules give: "
                                  f"{_names([f'{name} ({want.mark()})' for name, want in wrong])}. The Tools tab's Last "
                                  "Names... window, Fix wrong last names, puts them right.")


def _check_statistics(report: Report, folder: Path, slot: int) -> None:
    state, table = (layout.slot_place(folder, slot, "Statistics", f"Family Statistics{end}")     # docs/FAMILY_STATISTICS.md
                    for end in (".dat", ".txt"))
    root = state.parent
    label = _rel(folder, state)
    try:
        raw = _read(state)
    except OSError as exc:
        report.add(label, "UNCHECKED", f"could not be read ({exc})")
        return
    if raw is None:
        if lp.long_path(table).is_file():
            report.add(label, "NOTE", f"is not there beside {table.name}; the game writes it again at its next save.")
        return
    first = raw.split(b"\n", 1)[0].rstrip(b"\r").decode("utf-8", errors="replace")
    if first != STATISTICS_HEADER:
        report.add(label, "NOTE", "is not a Family Statistics state file the game reads; at its next save the game sets "
                                  "it aside (never deleted) and starts the statistics again.")
    else:
        report.add(label, "OK", "the state file's version line is right.")
    left = sorted(p.name for p in lp.glob(root, f"{state.stem}*.tmp"))   # family_stats.h: written whole to "<path>.tmp" first
    if left:
        report.add(_rel(folder, root), "NOTE", f"{len(left)} temporary file(s) left by a save that was cut off: "
                                               f"{_names(left, 4)}; the game never reads them.")


def _check_game_log(report: Report, folder: Path) -> None:
    path = Path(folder) / save_backup.ENGINE_LOG
    label = f"{path.name} (the game's own log, every family)"
    try:
        raw = _read(path)
    except OSError as exc:
        report.add(label, "UNCHECKED", f"could not be read ({exc})")
        return
    rolled = sorted(lp.glob(Path(folder), "ldwLog *.txt"))          # b200gamelog.cpp: a full log becomes "ldwLog <n>.txt"
    if raw is None:
        report.add(label, "UNCHECKED", "is not there (the game has not written it yet).")
        return
    nul = raw.count(b"\0")
    if nul:
        report.add(label, "NOTE", f"holds {nul:,} NUL byte(s) (left by a crash); the lines around them are kept.")
    else:
        report.add(label, "OK", f"{save_backup.describe_size(len(raw))}"
                                + (f", and {len(rolled)} older file(s) kept beside it" if rolled else "") + ".")


# ---------------------------------------------------------------------------
# Check Saves & Logs
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# The kinds of check: a registry, so a new kind drops in (the owner picks more from the Virtual Villagers patcher's
# list later). Each kind checks (adding its lines to the report) and, when it can put something right or add what
# older records lack, returns the Repair Saves & Logs row for it; its changes are written by repair().
# ---------------------------------------------------------------------------


@dataclass
class Context:
    """What the checks share for one slot (filled in as they run)."""
    folder: Path
    slot: int
    report: Report
    saves: dict[int, bytes] = field(default_factory=dict)
    data: bytes | None = None          # the save the game loads
    save: object = None                # it, parsed (None when it cannot be read)
    log: object = None                 # the Family History log, when there is one
    notes: dict[str, str] = field(default_factory=dict)    # kind id -> why it has nothing to do (its gray note)
    number_order: str = "appearance"   # Number duplicate names' order (vf2_genealogy.NUMBER_ORDERS)
    answers: dict = field(default_factory=dict)            # question id -> the player's answer, this Repair
    questions: dict = field(default_factory=dict)          # kind id -> the questions it asks the player


@dataclass(frozen=True)
class Kind:
    id: str
    label: str                         # the checklist's words
    run: object                        # run(Context) -> Repair | None
    default: bool = True               # ticked when the checklist opens
    addition: bool = False             # adds what older records lack
    none: str = "nothing to do."       # the gray note when it finds nothing (a kind may say more: Context.notes)
    noun: bool = False                 # the label names what is added (its row says "Add <label>: N decided")
    renames: bool = False              # renames family members: planned again on the files everything before it
                                       # left, as an addition is; never asked about by the close-time check


def _kind_ranges(ctx: Context) -> Repair | None:
    if ctx.save is None:
        return None
    fix = _check_ranges(ctx.report, save_path(ctx.folder, ctx.slot), ctx.data)
    if fix is not None:
        fix.changes += [Change(path, now, rekeyed) for path, _kind, now, rekeyed
                        in copy_slot.sidecar_rekeys(ctx.folder, ctx.slot, [(ctx.data, fix.changes[0].updated)])]
    return fix


def _kind_history(ctx: Context) -> Repair | None:
    ctx.log, cut = _check_history(ctx.report, ctx.folder, ctx.slot)
    if ctx.log is not None and ctx.save is not None:
        _check_history_against_save(ctx.report, ctx.folder, ctx.slot, ctx.log, ctx.save)
    return cut


def _kind_names(ctx: Context) -> Repair | None:
    return _check_names(ctx.report, ctx.folder, ctx.slot, ctx.save, ctx.log) if ctx.save is not None else None


def _kind_sidecars(ctx: Context) -> Repair | None:
    return _check_sidecars(ctx.report, ctx.folder, ctx.slot, ctx.saves)


def _kind_tree_last_names(ctx: Context) -> Repair | None:
    """Give last names to everyone in the family tree (vf2_tree_last_names): who has none, and the name each gets."""
    import vf2_tree_last_names as tree_names
    if ctx.save is None:
        return None
    label = "Family tree (last names)"
    try:
        found = tree_names.suggest(ctx.folder, ctx.slot)
    except (gen.GenealogyError, OSError, ValueError) as exc:
        ctx.report.add(label, "UNCHECKED", f"the family tree could not be read ({exc}).")
        return None
    for skipped in found.skipped:
        ctx.report.add(label, "NOTE", f"left as they are: {skipped}.")
    if not found.renamed:
        ctx.report.add(label, "OK", f"everyone in the family tree has a last name ({found.kept}), or is listed above.")
        return None
    ctx.report.add(label, "NOTE", f"{len(found.renamed)} people in the family tree have no last name (records from "
                                  f"before Last Names); Repair Saves & Logs can give them one "
                                  f"(\"{tree_names.LABEL}\"): {_names(found.lines)}.")
    try:
        work = tree_names.plan_everyone(ctx.folder, ctx.slot, found.renamed)
    except (OSError, ValueError, reader.SaveFormatError) as exc:
        ctx.report.add(label, "NOTE", f"the last names cannot be given now ({exc}).")
        return None
    changes = _rename_changes(ctx, work)
    lines = list(found.lines) + [f"Left as they are: {s}." for s in found.skipped]
    lines.append("The new names go into the save, every data file, the Family History log, the Family Tree Maker's "
                 "files, the Names file and the Last Names file, so the logs keep matching the save.")
    renamed = _renamed(ctx, found.renamed)
    return Repair(tree_names.KIND_ID, tree_names.LABEL, lines, changes, renamed=renamed, count=len(renamed))


def _rename_changes(ctx: Context, work) -> list[Change]:
    """The files a rename planned by vf2_tree_last_names.plan_everyone writes, as Repair's changes: the save, every
    data file (re-matched to the new save), the Family History log, the Family Tree Maker's files, then the Names file
    (a long name's whole name) and the Last Names file."""
    changes = [Change(c.path, c.original, c.updated) for c in work.changes]
    if work.entries:
        path = names.names_path(ctx.folder, ctx.slot)
        before = _read(path)
        old = names.parse(before) if before is not None else []
        changes.append(Change(path, before, names.render(names.merged(old, work.entries))))
    if work.record is not None:
        path = last_names.kept_path(ctx.folder, ctx.slot)
        before = _read(path)
        after = last_names.render_record(work.record)
        if after != before:
            changes.append(Change(path, before, after))
    return changes


def _renamed(ctx: Context, renamed: dict[tuple, str]) -> list[tuple]:
    """Each renamed person's Renamed record fields (written by repair()): (old, new, age, sex, head, body), the age
    only of someone at home the save keeps one for."""
    book = names.Book(ctx.folder)
    ages = {}
    for v in ctx.save.household():
        sex = "Female" if v.gender == 1 else "Male"
        ages.setdefault((book.full(ctx.slot, v.name), v.head, v.body, sex), v.age_years)
    return [(key[0], new, ages.get(key[:4]), key[3], key[1], key[2]) for key, new in renamed.items()]


def _kind_cut_names(ctx: Context) -> Repair | None:
    """Restore names the Details screen cut short (vf2_cut_names): each living family member's cut name, and the
    whole name the Family History log keeps."""
    import vf2_cut_names as cut_names
    import vf2_tree_last_names as tree_names
    label = f"{_history_label(ctx.folder, ctx.slot)} (names the Details screen cut short)"
    if ctx.save is None:
        ctx.notes[cut_names.KIND_ID] = "not checked: the save could not be read."
        return None
    if ctx.log is None and history.links(ctx.folder, ctx.slot):
        ctx.notes[cut_names.KIND_ID] = HISTORY_BEHIND_A_LINK
        return None
    if ctx.log is None:
        ctx.notes[cut_names.KIND_ID] = "there is no Family History log to find the whole names in."
        return None
    try:
        found = cut_names.find(ctx.folder, ctx.slot, ctx.log.entries)
    except (last_names.LastNamesError, OSError, ValueError, struct.error, reader.SaveFormatError) as exc:
        ctx.report.add(label, "UNCHECKED", f"could not be read ({exc}).")
        ctx.notes[cut_names.KIND_ID] = f"not checked: a file could not be read ({exc})."
        return None
    for note in found.notes:
        ctx.report.add(label, "NOTE", f"left as it is: {note}.")
    if not found.cuts:
        if not found.notes:
            ctx.report.add(label, "OK", "no name in the save is one the Details screen cut short from a whole name in "
                                        "the log.")
        return None
    ctx.report.add(label, "NOTE", f"{len(found.cuts)} name(s) in the save are what the original game's Details screen "
                                  "left of a whole name the log keeps for the same looks and sex: "
                                  f"{_names(f'{c.member.name} -> {c.full}' for c in found.cuts)}. Repair Saves & "
                                  "Logs can restore them.")
    try:
        work = tree_names.plan_everyone(ctx.folder, ctx.slot, found.renamed)
    except (OSError, ValueError, reader.SaveFormatError) as exc:
        ctx.report.add(label, "NOTE", f"the whole names cannot be restored now ({exc}).")
        ctx.notes[cut_names.KIND_ID] = f"not offered: {exc}"
        return None
    lines = [c.line() for c in found.cuts] + [f"Left as it is: {note}." for note in found.notes]
    lines.append("The whole names go into the save, every data file, the Family History log, the Family Tree Maker's "
                 "files, the Names file and the Last Names file.")
    return Repair(cut_names.KIND_ID, cut_names.LABEL, lines, _rename_changes(ctx, work),
                  renamed=_renamed(ctx, found.renamed), count=len(found.cuts))


def _kind_number_names(ctx: Context) -> Repair | None:
    """Number duplicate names (vf2_number_names): everyone the family tree knows who shares a name, numbered."""
    import vf2_number_names as number_names
    import vf2_tree_last_names as tree_names
    label = "Family tree (duplicate names)"
    if ctx.save is None:
        ctx.notes[number_names.KIND_ID] = "not checked: the save could not be read."
        return None
    try:
        wanted = number_names.pending(ctx.folder, ctx.slot, ctx.number_order)
    except (gen.GenealogyError, OSError, ValueError, struct.error) as exc:
        ctx.report.add(label, "UNCHECKED", f"the family tree could not be read ({exc}).")
        ctx.notes[number_names.KIND_ID] = f"not checked: a file could not be read ({exc})."
        return None
    for note in wanted.notes:
        ctx.report.add(label, "NOTE", f"left as it is: {note}.")
    if not wanted.renamed:
        if not wanted.notes:
            ctx.report.add(label, "OK", "no two family members share a name (or every namesake is numbered).")
        return None
    ctx.report.add(label, "NOTE", f"{len(wanted.renamed)} family member(s) share a name with another; Repair Saves & "
                                  f"Logs can number them in the save and the logs: {_names(wanted.lines)}.")
    try:
        work = tree_names.plan_everyone(ctx.folder, ctx.slot, wanted.renamed)
    except (OSError, ValueError, reader.SaveFormatError) as exc:
        ctx.report.add(label, "NOTE", f"the names cannot be numbered now ({exc}).")
        ctx.notes[number_names.KIND_ID] = f"not offered: {exc}"
        return None
    lines = list(wanted.lines) + [f"Left as it is: {note}." for note in wanted.notes]
    lines.append("The numbered names go into the save, every data file, the Family History log, the Family Tree "
                 "Maker's files, the Names file and the Last Names file.")
    changes = _rename_changes(ctx, work)
    # The save's Number Names file keeps every number now in use, so none is ever given again (vf2numbers_b200.dll
    # reads it at each baby; the Virtual Villagers patcher's record_used).
    path, before, after = number_names.file_after(ctx.folder, ctx.slot, wanted)
    if after is not None:
        changes.append(Change(path, before, after))
    return Repair(number_names.KIND_ID, number_names.LABEL, lines, changes,
                  renamed=_renamed(ctx, wanted.renamed), count=len(wanted.renamed))


# ---------------------------------------------------------------------------
# Missing Death records (the Virtual Villagers patcher's src/vv_missing_deaths.py; the owner, 2026-12-06: every death
# is logged, so Revive and the family tree know of it)
# ---------------------------------------------------------------------------

MISSING_DEATHS_ID = "missing_deaths"
MISSING_DEATHS_LABEL = "Death records of family members the Family Tree shows dead with none written"
BACKFILLED = "backfilled, no date"
DEATH_NOTE = "Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)"
ROLES = {0: "Parent", 1: "Parent (married in)"}          # any other place in a generation's record: "Child"


@dataclass
class MissingDeath:
    name: str            # the whole name
    sex: int
    head: int
    body: int
    generation: int      # the Family Tree generation whose record holds them
    role: str            # their place in it: Parent, Parent (married in) or Child

    def fields(self) -> list[tuple[str, object]]:
        """The record's fields, as docs/FAMILY_HISTORY.md lays out a Death record recorded afterwards."""
        return [("Name", self.name), ("Sex", "Female" if self.sex == 1 else "Male"), ("Head", self.head),
                ("Body", self.body), ("Family role", self.role), ("Generation", self.generation),
                ("Note", DEATH_NOTE)]

    def describe(self) -> str:
        return f"{self.name} ({'Female' if self.sex == 1 else 'Male'}, head {self.head}, body {self.body}): " \
               f"{self.role.lower()} of generation {self.generation} in the Family Tree, which shows them dead"


def dead_in_tree(save) -> list[tuple[str, int, int, int, int, int]]:
    """(stored name, sex, head, body, generation, place) of every Family Tree entry the game marked dead
    (CFamilyTree::ReportDeath is the only writer of -1, vf2_revive.dead_of)."""
    out = []
    for g, rec in enumerate(save.family_tree.generations, start=1):
        places = [(0, rec.parent1), (1, rec.parent2)] + [(2 + k, c) for k, c in enumerate(rec.children)]
        for place, p in places:
            if p.present and p.slot == -1 and p.name:
                out.append((p.name, p.gender, p.head, p.body, g, place))
    return out


def plan_missing_deaths(save, entries: list, whole_of) -> tuple[list[MissingDeath], list[str]]:
    """The family members the save's Family Tree shows dead (the game set their place to -1 at their death) with no
    Death record in the family's part of the log, and what is left as it is. Never guessed: a person is matched to a
    Death record by their name and sex (a record's head and body may differ from the tree's, which keeps the look
    they had when entered); two of one name and sex with fewer records are told apart by their head, or are left as
    they are and listed."""
    part = family_part(entries)
    recorded: dict[tuple[str, str], list[str]] = {}
    for e in part:
        if e.kind == "Death":
            recorded.setdefault((e.get("Name", ""), e.get("Sex", "")), []).append((e.get("Head") or "").strip())
    groups: dict[tuple[str, str], list[MissingDeath]] = {}
    for name, sex, head, body, g, place in dead_in_tree(save):
        if any(v.active and v.health > 0 and v.name == name and v.gender == sex and v.head == head
               for v in save.villagers):
            continue                         # alive again (Revive), or a namesake with their looks: not proved dead
        person = MissingDeath(whole_of(name), sex, head, body, g, ROLES.get(place, "Child"))
        groups.setdefault((person.name, "Female" if sex == 1 else "Male"), []).append(person)
    missing, notes = [], []
    for key, people in groups.items():
        heads = recorded.get(key, [])
        if len(heads) >= len(people):
            continue
        if not heads:
            missing += people
            continue
        unmatched = [p for p in people if str(p.head) not in heads]
        if len(unmatched) == len(people) - len(heads):
            missing += unmatched
        else:
            notes.append(f"{key[0]}: the Family Tree shows {len(people)} of that name and sex dead and the log has "
                         f"{len(heads)} Death record(s); which one has none cannot be told, so nothing is added")
    return missing, notes


def death_records(texts: list[str], missing: list[MissingDeath]) -> str:
    """The records added, numbered on from the log's highest Death record (``texts``: every file of the log)."""
    heading = re.compile(r"^\[[^\]]*\] Death (\d+)\r?$", re.MULTILINE)
    number = max([0] + [int(n) for t in texts for n in heading.findall(t)]) + 1
    out = []
    for k, person in enumerate(missing):
        lines = [f"[{BACKFILLED}] Death {number + k}"] + [f"  {label}: {value}" for label, value in person.fields()]
        out.append("\r\n".join(lines) + "\r\n\r\n")
    return "".join(out)


def _log_behind_a_link(ctx: Context, kind_id: str) -> bool:
    """True (the kind's row says why) when the slot's Family History log has a link (a junction or a symbolic link) on
    its way (vf2_family_history.links): records are never added to a log through a link."""
    if not history.links(ctx.folder, ctx.slot):
        return False
    ctx.notes[kind_id] = ("not added: the Family History log is reached through a link (a junction or a symbolic "
                          "link) to another place, and a log is never edited through a link.")
    return True


def _kind_missing_deaths(ctx: Context) -> Repair | None:
    label = f"{_history_label(ctx.folder, ctx.slot)} (Death records)"
    if ctx.save is None:
        ctx.notes[MISSING_DEATHS_ID] = "not checked: the save could not be read."
        return None
    if _log_behind_a_link(ctx, MISSING_DEATHS_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[MISSING_DEATHS_ID] = "there is no Family History log to add them to."
        return None
    book = names.Book(ctx.folder)
    missing, notes = plan_missing_deaths(ctx.save, ctx.log.entries, lambda s: book.full(ctx.slot, s))
    for note in notes:
        ctx.report.add(label, "NOTE", note + ".")
    if not missing:
        if not notes:
            ctx.report.add(label, "OK", "everyone the Family Tree shows dead has a Death record.")
        return None
    ctx.report.add(label, "NOTE", f"{len(missing)} family member(s) the Family Tree shows dead have no Death record "
                                  f"(they died before the Family History log patch was on): {_names(p.name for p in missing)}"
                                  ". Repair Saves & Logs can add them, marked as recorded afterwards.")
    paths = history.files(ctx.folder, ctx.slot)
    try:
        texts = [history.log_text(lp.long_path(p).read_bytes()) for p in paths]
        data = lp.long_path(paths[-1]).read_bytes()
    except OSError as exc:
        ctx.notes[MISSING_DEATHS_ID] = f"not added: the log could not be read ({exc})."
        return None
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    updated = data + prefix + history.log_bytes(death_records(texts, missing))
    return Repair(MISSING_DEATHS_ID, MISSING_DEATHS_LABEL, [p.describe() for p in missing],
                  [Change(paths[-1], data, updated)], count=len(missing))


# ---------------------------------------------------------------------------
# Missing Birth, Arrived and Marriage records (vf2_missing_joins)
# ---------------------------------------------------------------------------

MISSING_JOINS_ID = "missing_joins"
MISSING_JOINS_LABEL = "Birth, arrival and marriage records of family members with none written"


def _kind_missing_joins(ctx: Context) -> Repair | None:
    import vf2_genealogy as gen
    import vf2_missing_joins as joins
    import vf2_sex_changes
    import vf2_tree_memory
    label = f"{_history_label(ctx.folder, ctx.slot)} (Birth, Arrived and Marriage records)"
    if ctx.save is None:
        ctx.notes[MISSING_JOINS_ID] = "not checked: the save could not be read."
        return None
    if _log_behind_a_link(ctx, MISSING_JOINS_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[MISSING_JOINS_ID] = "there is no Family History log to add them to."
        return None
    book = names.Book(ctx.folder)
    part, whole_of = family_part(ctx.log.entries), lambda s: book.full(ctx.slot, s)
    changed = joins.sex_changed(ctx.save, part, vf2_sex_changes.changed_names(ctx.folder, ctx.slot), whole_of)
    first = vf2_tree_memory.first_generation(ctx.folder, ctx.slot, ctx.save, changed)
    family = gen.build_family(ctx.save, ctx.slot, data=ctx.data, sidecar=gen._sidecar(ctx.folder, ctx.slot),
                              first_generation=first, sex_changed=changed)
    found, unsaid, untold = joins.plan(ctx.save, family, part, whole_of, changed, first)
    if unsaid:
        ctx.report.add(label, "NOTE", f"{len(unsaid)} family member(s) have no record of how they joined, and the save "
                                      "does not say whether they were born, adopted or married in, so nothing is added: "
                                      f"{_names(unsaid)}.")
    if untold:
        ctx.report.add(label, "NOTE", "which of these names has no record of how they joined cannot be told (a namesake, "
                                      f"or a name or look that changed), so nothing is added: {_names(untold)}.")
    if not found:
        if not unsaid and not untold:
            ctx.report.add(label, "OK", "every family member has a record of how they joined.")
        return None
    ctx.report.add(label, "NOTE", f"{len(found)} family member(s) have no record of how they joined (the Family History "
                                  f"log patch was off then): {_names(j.who.name for j in found)}. Repair Saves & Logs can "
                                  "add them, marked as recorded afterwards.")
    paths = history.files(ctx.folder, ctx.slot)
    try:
        texts = [history.log_text(lp.long_path(p).read_bytes()) for p in paths]
        data = lp.long_path(paths[-1]).read_bytes()
    except OSError as exc:
        ctx.notes[MISSING_JOINS_ID] = f"not added: the log could not be read ({exc})."
        return None
    numbers = {kind: max([0] + [int(n) for t in texts for n in re.findall(rf"(?m)^\[[^\]]*\] {kind} (\d+)\r?$", t)]) + 1
               for kind in joins.KINDS}
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    updated = data + prefix + history.log_bytes(joins.records(numbers, found))
    return Repair(MISSING_JOINS_ID, MISSING_JOINS_LABEL, [j.describe() for j in found],
                  [Change(paths[-1], data, updated)], count=len(found))


# ---------------------------------------------------------------------------
# Revive records (the Virtual Villagers patcher runs its src/vv_revive_backfill.py inside Repair Saves & Logs): the
# Add Earlier Deaths to Revive backfill (vf2_revive), for this slot's two saves only
# ---------------------------------------------------------------------------

REVIVE_ID = "revive_records"
REVIVE_LABEL = "Revive records of family members who died with none made"


def _kind_revive(ctx: Context) -> Repair | None:
    import vf2_revive as revive
    label = "Revive (family members who died)"
    if ctx.save is None:
        ctx.notes[REVIVE_ID] = "not checked: the save could not be read."
        return None
    targets = []
    try:
        for number in (ctx.slot, ctx.slot + PREVIOUS):
            t = revive.plan(ctx.folder, ctx.folder, number, ctx.slot, False)
            if t is not None:
                targets.append(t)
        for t in targets:                    # each save's file knows what the other's backfill found (vf2_revive)
            revive.settle(t, [other for other in targets if other is not t])
    except (OSError, ValueError, struct.error) as exc:
        ctx.report.add(label, "UNCHECKED", f"could not be read ({exc}).")
        ctx.notes[REVIVE_ID] = f"not checked: a file could not be read ({exc})."
        return None
    changes, lines, people = [], [], 0
    for t in targets:
        if t.status == "set aside":          # damaged: "Set damaged data files aside" moves it first
            ctx.report.add(_rel(ctx.folder, t.path), "NOTE", "is damaged, so no Revive record is added to it until it "
                                                             "is set aside.")
            continue
        if t.old == t.new or (not t.entries and t.old is None):
            continue
        before = {s.key for s in t.keep}
        added = [s for s in t.entries if s.key not in before]
        own = t.number == ctx.slot
        if own:
            people = len(added)
            lines += [line for s, line in zip(t.entries, revive.summary(t)) if s.key not in before]
        else:
            lines.append(f"{t.path.name[:-len('.dat')]} (the previous save): {len(added)} record(s) added"
                         + ("" if added else ", the others completed"))
        if own and not added:
            lines.append(f"{t.path.name[:-len('.dat')]}: the records it holds are completed")
        changes.append(Change(t.path, t.old, t.new))
    if not changes:
        ctx.report.add(label, "OK", "everyone who died has a Revive record.")
        return None
    if people:
        who = [line.split(":", 1)[0] for line in lines[:people]]
        ctx.report.add(label, "NOTE", f"{people} who died have no Revive record: {_names(who)}. Repair Saves & Logs "
                                      "can add them (Add Earlier Deaths to Revive, for this family only).")
    else:
        ctx.report.add(label, "NOTE", "the Revive records can be completed from the saves (Add Earlier Deaths to "
                                      "Revive, for this family only).")
    return Repair(REVIVE_ID, REVIVE_LABEL, lines, changes, count=people or len(changes))


# ---------------------------------------------------------------------------
# Renamed records (the Virtual Villagers patcher's src/vv_log_retro_records.py plan_renames): a rename the save's
# previous save and backups prove, with none written (vf2_retro_renames)
# ---------------------------------------------------------------------------

RENAMED_ID = "logged_renames"
RENAMED_LABEL = "Renamed records for family members renamed between two saves with none written"


def _kind_renamed(ctx: Context) -> Repair | None:
    import vf2_retro_renames as retro
    label = f"{_history_label(ctx.folder, ctx.slot)} (Renamed records)"
    if ctx.save is None:
        ctx.notes[RENAMED_ID] = "not checked: the save could not be read."
        return None
    if _log_behind_a_link(ctx, RENAMED_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[RENAMED_ID] = "there is no Family History log to add them to."
        return None
    try:
        found, all_copies = retro.find(ctx.folder, ctx.slot, ctx.log.entries)
    except (OSError, ValueError, struct.error) as exc:
        ctx.report.add(label, "UNCHECKED", f"the older copies of the save could not be read ({exc}).")
        ctx.notes[RENAMED_ID] = f"not checked: a file could not be read ({exc})."
        return None
    if not found:
        ctx.report.add(label, "OK", "every rename the save's previous save and backups prove has a record (or there is "
                                    "none).")
        return None
    ctx.report.add(label, "NOTE", f"{len(found)} rename(s) the save's previous save and backups prove have no record: "
                                  f"{_names(f'{c.before.name} -> {c.after.name}' for c in found)}. Repair Saves & Logs "
                                  "can add them, marked as recorded afterwards.")
    paths = history.files(ctx.folder, ctx.slot)
    try:
        texts = [history.log_text(lp.long_path(p).read_bytes()) for p in paths]
        data = lp.long_path(paths[-1]).read_bytes()
    except OSError as exc:
        ctx.notes[RENAMED_ID] = f"not added: the log could not be read ({exc})."
        return None
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    updated = data + prefix + history.log_bytes(retro.records(texts, found, all_copies))
    return Repair(RENAMED_ID, RENAMED_LABEL, [retro.describe(c, all_copies) for c in found],
                  [Change(paths[-1], data, updated)], count=len(found))


# ---------------------------------------------------------------------------
# Babies lost with their mother (the Virtual Villagers patcher's src/vv_log_additions.py plan_lost; b200history.cpp
# ReportDeath writes the line as the death happens)
# ---------------------------------------------------------------------------

LOST_ID = "lost_babies"
LOST_LABEL = "Babies lost with their mother (never born)"
LOST_KIND = "Lost before birth"
LOST_WHAT = "the mother died while nursing; never born"
LOST_NOTE = "Recorded afterwards (from the save: her record still holds the pregnancy)"
# The player's answer (the Virtual Villagers patcher's note, its src/vv_log_additions.py _lost_record, and whose word
# it is).
LOST_NOTE_ANSWERED = ("Recorded afterwards (her Conception had no Birth, and her Death record follows it; your answer "
                      "in Repair Saves & Logs)")
# The question's id: the kind, the mother (name, head, body) and the two records' dates (the Virtual Villagers
# patcher's key: the kind, the fact and the villager, never a line number).
LOST_QID = "lost_babies"
# The answer that adds nothing and asks again (the Virtual Villagers patcher's DONT_KNOW, src/vv_log_additions.py).
LOST_DONT_KNOW = "Don't know (add nothing)"
# A pregnancy lasts 21 age units, 20 to a year (docs/game-mechanics/spec.md section 6): a mother who died before the
# delivery died at most 2 whole years older than she was at the conception.
LOST_YEARS = 2
# The Virtual Villagers patcher's `why` when namesakes share her name and looks (its plan_lost; VF2 has no
# Disappeared records, so "says she died").
LOST_NAMESAKES = "more than one record with her name and looks says she died"


def _fmt(text: str, **values) -> str:
    return text.format(**values)


_LOST_HEADING = re.compile(r"^\[(?P<when>[^\]]*)\] (?P<kind>.+) (?P<n>\d+)$")


def lost_line(babies: int) -> str:
    """The Death record's line, as b200history.cpp writes it (the Virtual Villagers patcher's cod_lost.inc
    lost_line)."""
    return f"  Nursing: yes, {babies} {'baby' if babies == 1 else 'babies'} (never born: lost with their mother)"


def lost_record_lines(name: str, head, body, father, babies: int, generation: str | None,
                      note: str = LOST_NOTE) -> list[str]:
    """The "Lost before birth" record's lines, as b200history.cpp writes them (the Virtual Villagers patcher's
    cod_lost.inc lost_record): the mother, the father (None: unknown), the babies, what happened; then, added
    afterwards, its generation and the note (LOST_NOTE_ANSWERED when the player's answer added it)."""
    lines = [f"  Mother: {name}", f"    Head: {head}", f"    Body: {body}"]
    lines += ([f"  Father: {father[0]}", f"    Head: {father[1]}", f"    Body: {father[2]}"] if father
              else ["  Father: (unknown)"])
    lines += [f"  Babies Nursing: {babies}", f"  What happened: {LOST_WHAT}"]
    if generation:
        lines.append(f"  Generation: {generation}")
    return lines + [f"  Note: {note}"]


def _lost_count(value) -> int:
    """How many babies a babies-expected value means: 2 or 3, else one."""
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return 1
    return n if n in (2, 3) else 1


def _whole_years(value) -> int | None:
    text = (value or "").strip()
    return int(text) if text.isdigit() else None


@dataclass
class _Record:
    """One record of a Family History file, with where its lines are (indexes into the file's lines)."""
    file: int
    start: int                     # its heading line
    end: int                       # its last line with a field
    head: int | None               # its top-level "  Head:" line
    entry: object                  # vf2_family_history.Entry
    nursing: bool                  # it already has a top-level "Nursing:" line


@dataclass
class LostBabies:
    record: _Record                # her Death record
    name: str
    head: str
    body: str
    babies: int
    line: bool = True              # her Death record gets its Nursing line
    lost: bool = True              # a "Lost before birth" record goes after it
    father: tuple | None = None    # (name, head, body) from her open Conception, None: unknown
    answer: str | None = None      # the player's answer that added it (LostQuestion); None: the save proves it

    def describe(self) -> str:
        """As Repair Saves & Logs lists it, and its "Repaired" record writes it."""
        babies = (_fmt("1 baby") if self.babies == 1
                  else _fmt("{count} babies", count=self.babies))
        number = self.record.entry.number
        what = (_fmt("Death {number} gets its Nursing line and a Lost before birth record after "
                     "it", number=number) if self.line and self.lost
                else _fmt("Death {number} gets its Nursing line", number=number) if self.line
                else _fmt("a Lost before birth record goes after Death {number}",
                          number=number))
        if self.answer is not None:
            what += " (your answer)"
        return _fmt("{name} (head {head}, body {body}): died expecting {babies}; {what}",
                    name=self.name, head=self.head, body=self.body, babies=babies, what=what)


def _qid_number(value: str):
    """A head or body in a question's id as the reconciliation's ids have it: a number, or None."""
    return int(value) if value.lstrip("-").isdigit() else None


@dataclass
class LostQuestion:
    """The question the Virtual Villagers patcher asks when the records cannot settle it (its src/vv_log_additions.py
    plan_lost): "<name> (head h, body b) was expecting N babies, and no Birth follows; <why>. Were the babies lost
    with her, never born?", with one "Yes: her Death record[, age A]" per Death record that may be hers (more than one
    when namesakes share her name and looks; " (another)" tells the same words apart, as VV's do) and "Don't know (add
    nothing)". Asked in Repair Saves & Logs beside the reconciliation's questions
    (vf2_answered_questions.log_questions), its answer kept in the same Log Decisions file under `qid`. Its words are
    English (``tr``, as the reconciliation's, is accepted)."""
    qid: str
    records: list                  # the Death records that may be hers (_Record), in the log's order
    name: str
    head: str
    body: str
    babies: int
    father: tuple | None
    ages: list                     # her age at death as each of them says it (None: not said)
    why: str                       # why the records cannot settle it
    labels: list | None = None     # each record's "Yes" as the question about every record names it (None: its own)

    def question(self, tr=None) -> str:
        babies = "1 baby" if self.babies == 1 else f"{self.babies} babies"
        return (f"{self.name} (head {self.head}, body {self.body}) was expecting {babies}, and no Birth follows; "
                f"{self.why}. Were the babies lost with her, never born?")

    def text(self, tr=None) -> str:
        return self.question(tr)

    def yes_choices(self, tr=None) -> list[str]:
        """One "Yes" per record, in the records' order."""
        if self.labels is not None:
            return list(self.labels)
        out: list[str] = []
        for age in self.ages:
            words = "Yes: her Death record" if age is None else f"Yes: her Death record, age {age}"
            while words in out:
                words += " (another)"
            out.append(words)
        return out

    def yes(self, tr=None) -> str:
        return self.yes_choices(tr)[0]

    def choices(self, tr=None) -> list[str]:
        return [*self.yes_choices(tr), LOST_DONT_KNOW]

    def chosen(self, answer: str | None):
        """The Death record the player's answer names; None: none ("Don't know", or no answer)."""
        yes = self.yes_choices()
        return self.records[yes.index(answer)] if answer in yes else None


def _log_records(texts: list[str]) -> list[_Record]:
    """Every record of the log's files, in order, with its place."""
    out: list[_Record] = []
    for k, text in enumerate(texts):
        lines = text.split("\n")
        starts = [i for i, line in enumerate(lines) if _LOST_HEADING.match(line.rstrip("\r"))]
        for n, start in enumerate(starts):
            stop = starts[n + 1] if n + 1 < len(starts) else len(lines)
            block = [line.rstrip("\r") for line in lines[start:stop]]
            parsed = history.entries("\n".join(block))
            if not parsed:
                continue
            fields = [start + i for i, line in enumerate(block) if i and line.strip()]
            head = next((start + i for i, line in enumerate(block) if line.startswith("  Head:")), None)
            nursing = any(line.startswith("  Nursing:") for line in block)
            out.append(_Record(k, start, fields[-1] if fields else start, head, parsed[0], nursing))
    return out


def _looks_key(name, sub_or_entry) -> tuple[str, str, str]:
    return (name or "", (sub_or_entry.get("Head") or "").strip(), (sub_or_entry.get("Body") or "").strip())


def plan_lost_babies(texts: list[str], villagers, whole_of,
                     answers: dict | None = None) -> tuple[list[LostBabies], list[str], list[LostQuestion]]:
    """The Death records of mothers who died expecting that lack the babies lost with them (their Nursing line, or the
    "Lost before birth" record after them), oldest first; what is left as it is; and the questions for the player
    (``texts``: every file of the log, in order; ``villagers``: the save's villager records; ``whole_of``: a stored
    name's whole name; ``answers``: question id -> the player's answer, kept or given in this Repair).

    The save proves it: a dead family member's record keeps the pregnancy field it had (its only write of 0 is the
    delivery, in the physiology pass, which runs for the living only), so a dead record with it set died expecting,
    and its one Death record of that name and looks gets what it lacks. A dead record with it clear proves she was
    not: a note. When only the log hints at it (a Conception with no Birth after it, then the mother's Death, and no
    dead record of her in the save), the player is asked, as the Virtual Villagers patcher asks when its records
    cannot settle it (src/vv_log_additions.py plan_lost; the owner's answer to Q47: "Ask like VV"): her "Yes" adds
    the two, "Don't know" adds nothing and asks again. Never guessed: when namesakes share her name and looks, the
    player is asked which Death record is hers (also about the only one, when the save holds a namesake of hers who
    died not expecting and no Conception leads to that record), as VV asks ("more than one record with her name and looks says she
    died"), with one "Yes" per record; a namesake who died before her Conception is not her, and the one her "Lost
    before birth" record follows is hers."""
    answers = answers or {}
    records = _log_records(texts)
    start = 0
    for i, rec in enumerate(records):
        if rec.entry.kind in ("Evict Family", "Start Over"):
            start = i + 1
    part = records[start:]
    expecting: dict[tuple, int] = {}               # (whole name, head, body) -> babies, from a dead record
    not_expecting: set[tuple] = set()
    for v in villagers:
        if not v.name or v.health > 0:
            continue
        key = (whole_of(v.name), str(v.head), str(v.body))
        if v.pregnancy_mark:
            expecting[key] = _lost_count(v.babies_expected)
        else:
            not_expecting.add(key)
    # Walk the log: each Death of a mother-to-be, the open Conception it ends (its father and age), and whether a
    # "Lost before birth" record of hers follows it.
    deaths: dict[tuple, list[_Record]] = {}
    # id(Death record) -> (father or None, babies, age at conception, the Conception's date)
    conceived: dict[int, tuple] = {}
    recorded: set[int] = set()                     # id(Death record) followed by her "Lost before birth" record
    open_: dict[tuple, tuple] = {}                 # the mother's looks -> (father, babies, her age, its date)
    last_death: dict[tuple, _Record] = {}
    for rec in part:
        e = rec.entry
        if e.kind == "Conception":
            mother = e.sub("Mother")
            father = e.sub("Father")
            known = e.get("Father") not in (None, "", "(unknown)") and "Head" in father and "Body" in father
            open_[_looks_key(e.get("Mother"), mother)] = (
                (e.get("Father"), father["Head"].strip(), father["Body"].strip()) if known else None,
                _lost_count(e.get("Babies Nursing")), _whole_years(mother.get("Age at conception")), e.when)
        elif e.kind == "Birth" and not e.backfilled:   # one recorded afterwards does not say when it was
            # A man who carried a woman's baby is its Birth's Father (b200history's parents by their sex, in the log
            # only), while his Conception names him as its Mother; the Birth says so, in the Virtual Villagers
            # patcher's words. Only his Conception is closed: the woman named as the Mother did not give birth.
            father = e.get("Father") or ""
            carried = f"Carried by {father}, who is male (named as the Father;"
            if father and any(label == "Note" and value.startswith(carried) for label, value, _sub in e.fields):
                open_.pop(_looks_key(father, e.sub("Father")), None)
            else:
                open_.pop(_looks_key(e.get("Mother"), e.sub("Mother")), None)
        elif e.kind == "Divorce":
            for label in ("Family member", "Divorced"):
                open_.pop(_looks_key(e.get(label), e.sub(label)), None)
        elif e.kind == "Left Home":
            open_.pop(_looks_key(e.get("Name"), e), None)
        elif e.kind == "Appearance changed" and e.get("Old head") is not None and e.get("New head") is not None:
            old = (e.get("Name") or "", e.get("Old head", "").strip(), (e.get("Old body") or "").strip())
            if old in open_:
                open_[(old[0], e.get("New head", "").strip(), (e.get("New body") or "").strip())] = open_.pop(old)
        elif e.kind == "Renamed" and not e.backfilled:  # one recorded afterwards does not say when it was
            old, new = _looks_key(e.get("Old name"), e), _looks_key(e.get("New name"), e)
            if old in open_ and new[0] and new not in open_:
                open_[new] = open_.pop(old)
        elif e.kind == LOST_KIND:
            death = last_death.get(_looks_key(e.get("Mother"), e.sub("Mother")))
            if death is not None:
                recorded.add(id(death))
        elif e.kind == "Death":
            key = _looks_key(e.get("Name"), e)
            deaths.setdefault(key, []).append(rec)
            last_death[key] = rec
            if key in open_ and not e.backfilled:
                conceived[id(rec)] = open_.pop(key)
    found: list[LostBabies] = []
    notes: list[str] = []
    questions: list[LostQuestion] = []
    order = {id(rec): i for i, rec in enumerate(part)}

    def died_at(rec: _Record) -> int | None:
        return _whole_years(rec.entry.get("Age at death"))

    def hers(recs: list[_Record]) -> tuple[list[_Record], _Record | None, list[_Record]]:
        """The Death records that may be hers, the one that ended her last open Conception (None: none did), and the
        records that might have been hers before any "Lost before birth" record said which (the question's id). As
        VV's plan_lost: every record of her name and looks, but "a namesake with her looks who was gone before this
        conception is not her" (one that died before it, or younger than she was at it; one that ended a Conception
        of its own is that namesake's); the one her "Lost before birth" record follows is hers."""
        ended = [r for r in recs if id(r) in conceived]
        if ended:
            base = ended[-1]
            age = conceived[id(base)][2]
            recs = [base] + [r for r in recs if order[id(r)] > order[id(base)] and id(r) not in conceived
                             and (age is None or died_at(r) is None or died_at(r) >= age)]
        else:
            base = None
        done = [r for r in recs if id(r) in recorded]
        return (done or recs), base, recs

    def ask(key: tuple, recs: list[_Record], base: _Record | None, babies: int, why: str,
            every: list[_Record]) -> None:
        """Ask about ``recs`` (or carry out the answer already given). The question's id names ``every`` record that
        might have been hers, not only ``recs``: the Lost before birth record a Yes adds narrows ``recs`` to the one it
        named, and the kept Yes must still be found when her Nursing line alone goes missing (Codex on #773)."""
        father, when = (conceived[id(base)][0], conceived[id(base)][3]) if base is not None else (None, "(unknown)")
        who = (key[0], _qid_number(key[1]), _qid_number(key[2]))
        qid = f"{LOST_QID}|{who!r}|conceived {when}|died " + ", ".join(str(r.entry.when) for r in every)
        # Each record's "Yes" is named as the question about ``every`` record names it ("..., age 40 (another)"), even
        # when fewer are asked about: an answer kept here means the same record when the records narrow no more
        # (Codex on #773).
        full = LostQuestion(qid, every, *key, babies, father, [died_at(r) for r in every], why).yes_choices()
        labels = [next(words for r, words in zip(every, full) if r is rec) for rec in recs]
        question = LostQuestion(qid, recs, *key, babies, father, [died_at(r) for r in recs], why, labels)
        answer = answers.get(question.qid)
        rec = question.chosen(answer)
        if rec is not None:
            line, lost = not rec.nursing, id(rec) not in recorded
            if line or lost:
                found.append(LostBabies(rec, *key, babies, line, lost, father, answer))
        elif any(not r.nursing or id(r) not in recorded for r in recs):
            questions.append(question)

    for key, babies in expecting.items():
        recs, base, every = hers(deaths.get(key, []))
        if len(recs) > 1:
            ask(key, recs, base, babies, LOST_NAMESAKES, every)
            continue
        if not recs:
            continue
        rec = recs[0]
        if key in not_expecting and base is None and id(rec) not in recorded:
            # The save holds two dead of her name and looks and only one died expecting: which of them this one record
            # is, neither the save nor the log says.
            ask(key, recs, base, babies, LOST_NAMESAKES, every)
            continue
        line, lost = not rec.nursing, id(rec) not in recorded
        if line or lost:
            father = conceived[id(base)][0] if base is not None else None
            found.append(LostBabies(rec, *key, babies, line, lost, father))
    for rec in part:
        if id(rec) not in conceived:
            continue
        key = _looks_key(rec.entry.get("Name"), rec.entry)
        # Her Nursing line alone does not close it: only her Lost before birth record does, as a Birth or a Lost before
        # birth record closes the Virtual Villagers patcher's (plan_lost), so a kept Yes still adds a lost one (Codex
        # on #773).
        if key in expecting or (rec.nursing and id(rec) in recorded):
            continue
        _father, babies, age, _when = conceived[id(rec)]
        if key in not_expecting:
            notes.append(_fmt("{name} (head {head}, body {body}): a Conception has no "
                              "Birth after it, but the save says she was not expecting when she died, so nothing is "
                              "added", name=key[0], head=key[1], body=key[2]))
            continue
        recs, _base, every = hers([r for r in deaths.get(key, []) if r is rec or id(r) not in conceived])
        if len(recs) > 1:
            ask(key, recs, rec, babies, LOST_NAMESAKES, every)
            continue
        # The log alone: asked, with the Virtual Villagers patcher's reasons (plan_lost's `why`).
        died = died_at(recs[0])
        if died is None or age is None:
            why = "her records do not say how old she was"
        elif died > age + LOST_YEARS:
            why = f"she died {died - age} year(s) after it, after the baby was due (its Birth may be missing)"
        else:
            why = "she died before they were due, but the save no longer holds her record to prove it"
        ask(key, recs, rec, babies, why, every)
    found.sort(key=lambda p: (p.record.file, p.record.start))
    return found, notes, questions


def lost_babies_files(raws: list[bytes], planned: list[LostBabies], number: int) -> dict[int, bytes]:
    """Each file the lines go into (its index): its bytes with each Nursing line added before the record's "  Head:"
    line (where b200history.cpp writes it), or after its last line when it has none, and each "[backfilled, no date]
    Lost before birth <n>" record right after the Death record (``number``: the first one's; they go on from there,
    oldest first), with the file's own line ending. Nothing else changes."""
    numbers = {}
    for p in planned:
        if p.lost:
            numbers[id(p)] = number
            number += 1
    out: dict[int, bytes] = {}
    for k in sorted({p.record.file for p in planned}):
        lines = raws[k].split(b"\n")
        crlf = any(line.endswith(b"\r") for line in lines)
        end = b"\r" if crlf else b""
        for p in sorted((p for p in planned if p.record.file == k), key=lambda p: p.record.start, reverse=True):
            if p.lost:
                record = [f"[{BACKFILLED}] {LOST_KIND} {numbers[id(p)]}"]
                record += lost_record_lines(p.name, p.head, p.body, p.father, p.babies,
                                            p.record.entry.get("Generation"),
                                            LOST_NOTE if p.answer is None else LOST_NOTE_ANSWERED)
                block = [history.log_bytes(line) + end for line in record]
                after = p.record.end + 1
                if all(not line.strip() for line in lines[after:]):
                    # The file's last record: the new one after its blank line, then the file's own ending.
                    lines[after:] = [end] + block + [end, b""]
                elif not lines[after].strip():
                    lines[after + 1:after + 1] = block + [end]
                else:
                    lines[after:after] = [end] + block
            if p.line:
                at = p.record.head if p.record.head is not None else p.record.end + 1
                lines.insert(at, history.log_bytes(lost_line(p.babies)) + end)
        out[k] = b"\n".join(lines)
    return out


def _kind_lost_babies(ctx: Context) -> Repair | None:
    label = _fmt("{folder} (babies lost with their mother)",
                 folder=_history_label(ctx.folder, ctx.slot))
    if ctx.save is None:
        ctx.notes[LOST_ID] = _fmt("not checked: the save could not be read.")
        return None
    if _log_behind_a_link(ctx, LOST_ID):  # before "no log": a log behind a link is not read
        return None
    if ctx.log is None:
        ctx.notes[LOST_ID] = _fmt("there is no Family History log to add them to.")
        return None
    paths = history.files(ctx.folder, ctx.slot)
    try:
        raws = [p.read_bytes() for p in paths]
    except OSError as exc:
        ctx.notes[LOST_ID] = _fmt("not added: the log could not be read ({error}).",
                                  error=exc)
        return None
    texts = [history.log_text(raw) for raw in raws]
    heading = re.compile(rf"^\[[^\]]*\] {re.escape(LOST_KIND)} (\d+)\r?$", re.MULTILINE)
    number = max([0] + [int(n) for t in texts for n in heading.findall(t)]) + 1
    book = names.Book(ctx.folder)
    # The player's answers: the ones kept in the slot's Log Decisions file (vf2_answered_questions), then the ones given
    # in this Repair (the Virtual Villagers patcher's remembered_answers, then the answers given). One kept under a
    # mother's older name is found under the name "give the name back" gave her (its alias entries in the same file),
    # as the reconciliation finds its own (canon_qid); one kept under her name now wins (Codex on #773). The answers
    # given, changed or cleared in this Repair go through the same mapping (Answered questions passes a change or clear
    # under the id it was kept under) and win over every kept one; one given under her name now wins over one passed
    # under her older name (Codex on #773).
    import vf2_answered_questions
    kept = vf2_answered_questions.answered(ctx.folder, ctx.slot)
    renamed = vf2_answered_questions.aliases(ctx.folder, ctx.slot)

    def canon(given: dict[str, str]) -> dict[str, str]:
        return {**{vf2_answered_questions.canon_qid(qid, renamed): answer for qid, answer in given.items()}, **given}

    answers = {**canon(kept), **canon(ctx.answers)}
    planned, notes, questions = plan_lost_babies(texts, ctx.save.villagers, lambda s: book.full(ctx.slot, s), answers)
    for note in notes:
        ctx.report.add(label, "NOTE", note + ".")
    for question in questions:
        ctx.report.add(label, "NOTE", f"{question.question()} Repair Saves & Logs asks you; nothing is added until you "
                                      "answer.")
    ctx.questions[LOST_ID] = questions
    if not planned:
        if not notes and not questions:
            ctx.report.add(label, "OK", _fmt("every mother the save shows died expecting has the "
                                             "babies lost with her in the log (or there is none)."))
        if questions:
            ctx.notes[LOST_ID] = ("nothing is added unless you answer \"Yes\" (Answer the questions... below); "
                                  "\"Don't know\" adds nothing and asks again.")
        return None
    proved = [p for p in planned if p.answer is None]
    if proved:
        ctx.report.add(label, "NOTE", _fmt("{count} mother(s) the save shows died expecting lack "
                                           "the babies lost with them in the log (the Nursing line on the Death "
                                           "record, or the Lost before birth record after it): {names}. Repair Saves "
                                           "& Logs can add them.", count=len(proved),
                                           names=_names(p.name for p in proved)))
    if len(proved) < len(planned):
        ctx.report.add(label, "NOTE", _fmt("{count} mother(s) your answers say lost babies with them lack them in the "
                                           "log: {names}. Repair Saves & Logs can add them.",
                                           count=len(planned) - len(proved),
                                           names=_names(p.name for p in planned if p.answer is not None)))
    updated = lost_babies_files(raws, planned, number)
    return Repair(LOST_ID, LOST_LABEL, [p.describe() for p in planned],
                  [Change(paths[k], raws[k], data) for k, data in updated.items()], count=len(planned))


KINDS: tuple[Kind, ...] = (
    Kind("reset_values", "Reset values the game cannot hold", _kind_ranges,
         none="every family member's values are within the game's ranges."),
    Kind("end_cut_records", "End cut-off records in the Family History log", _kind_history,
         none="every Family History record is whole (or there is no log)."),
    Kind("restore_whole_names", "Restore whole names from the logs", _kind_names,
         none="no short name in the save lost a whole name the logs prove."),
    Kind("set_aside", "Set damaged data files aside", _kind_sidecars,
         none="every Up to 28 Children, outfit pictures, Revive and Skin Tones file can be read."),
    # Where the Virtual Villagers patcher runs its plan_lost: before the missing Death records and the renames. Ticked
    # when found, as its kinds are.
    Kind(LOST_ID, LOST_LABEL, _kind_lost_babies, addition=True, noun=True,
         none="no mother who died expecting is missing the babies lost with her."),
    # The owner (2026-12-06): "retroactively fill old logs when you can too". Ticked when found, as the Virtual
    # Villagers patcher's kinds; before the renames below, so it reads the names as they were before this repair.
    Kind(RENAMED_ID, RENAMED_LABEL, _kind_renamed, addition=True, noun=True,
         none="every rename the save's previous save and backups prove has a record."),
    # Beside the Death records: how each joined, when the save says it and the log does not.
    Kind(MISSING_JOINS_ID, MISSING_JOINS_LABEL, _kind_missing_joins, addition=True, noun=True,
         none="nobody whose way into the family the save says is missing a record."),
    # The owner (2026-12-06): every death is logged. Ticked when found, as the Virtual Villagers patcher's kinds.
    Kind(MISSING_DEATHS_ID, MISSING_DEATHS_LABEL, _kind_missing_deaths, addition=True, noun=True,
         none="everyone the Family Tree shows dead has a Death record."),
    # After the Death records, as the Virtual Villagers patcher runs its revival backfill after its records are in.
    Kind(REVIVE_ID, REVIVE_LABEL, _kind_revive, addition=True, noun=True,
         none="everyone who died has a Revive record."),
    # The renames, where the Virtual Villagers patcher has its rows and runs them: after every record its kinds add
    # (the Renamed records of older renames above read the names as they were), then the cut names restored, the
    # last names given and the duplicate names numbered, in that order, so the numbering never works from a cut name
    # or from a name about to get its last name. The records just added are renamed with the rest.
    Kind("cut_names", "Restore names the Details screen cut short", _kind_cut_names, renames=True,
         none="no name in the save was cut short by the Details screen (or none can be matched to a whole name in "
              "the log)."),
    # The owner (2026-12-04): "repair saves should retroactively give last names to everyone in the family tree".
    # Unticked when the checklist opens: it renames people, which the player chooses.
    Kind("tree_last_names", "Give last names to everyone in the family tree", _kind_tree_last_names,
         default=False, addition=True, none="everyone in the family tree has a last name."),
    # Ticked when found, as the Virtual Villagers patcher's row is.
    Kind("number_names", "Number duplicate names (Soda I, Soda II...), in the game and the logs", _kind_number_names,
         renames=True, none="no two family members share a name (or every namesake is numbered)."),
)


def check(folder: Path, slot: int, number_order: str = "appearance", answers: dict | None = None) -> CheckResult:
    """Check one slot. Nothing is written. ``number_order``: the order Number duplicate names numbers in
    (vf2_genealogy.NUMBER_ORDERS; the Family Tree Maker's own choice when it asks). ``answers``: question id -> the
    player's answer given in this Repair, over the ones kept (CheckResult.questions: the ones still asked)."""
    folder = Path(folder)
    if slot not in SLOTS:
        raise LogToolError(f"There is no save slot {slot}.")
    if not lp.long_path(save_path(folder, slot)).is_file():
        raise LogToolError(f"Save {slot} has no family in {folder.name} ({save_path(folder, slot).name} is not there).")
    report = Report()
    repairs: list[Repair] = []
    ctx = Context(folder, slot, report, number_order=number_order, answers=dict(answers or {}))
    try:
        ctx.saves = _check_saves(report, folder, slot)
        ctx.data = ctx.saves.get(slot)
        family = ""
        readable = ctx.data is not None and not any(v == "WRONG" for f, v, _t in report.lines
                                                     if f == save_path(folder, slot).name)
        if readable:
            ctx.save = reader.parse_family_save(ctx.data)
            family = names.Book(folder).full(slot, ctx.save.nickname)
            _check_menu(report, folder, slot, ctx.data)
        rows: list[Row] = []
        for kind in KINDS:
            fix = kind.run(ctx)
            if fix is not None:
                fix.default, fix.addition, fix.renames = kind.default, kind.addition, kind.renames
                repairs.append(fix)
            rows.append(Row(kind.id, kind.label, fix, ctx.notes.get(kind.id) or kind.none, kind.addition, kind.noun,
                            len(ctx.questions.get(kind.id, ()))))
        _check_last_names(report, folder, slot)
        _check_statistics(report, folder, slot)
        _check_game_log(report, folder)
    except OSError as exc:
        raise LogToolError(f"A file could not be read ({exc}). If the game is saving right now, try again in a moment. "
                           "Nothing was changed.") from exc
    return CheckResult(folder, slot, family, report.render(), report.counts(), repairs, rows,
                       [q for kind in KINDS for q in ctx.questions.get(kind.id, ())])


# ---------------------------------------------------------------------------
# Repair Saves & Logs
# ---------------------------------------------------------------------------


@dataclass
class RepairResult:
    folder: Path
    slot: int
    backup: save_backup.BackupResult
    done: list[Repair] = field(default_factory=list)
    changed: list[Path] = field(default_factory=list)

    def people_renamed(self) -> list[tuple]:
        """(old, new, age, sex, head, body) of each person the repairs done renamed, in the order they ran: Repair
        Saves & Logs' answers follow them (vf2_answered_questions.retarget)."""
        return [person for fix in self.done for person in fix.renamed]


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    try:
        running = save_backup.running_games(folder, processes)
    except (OSError, save_backup.BackupError) as exc:
        raise LogToolError(f"Could not check whether the game is running, so nothing was changed ({exc}).") from exc
    if running:
        exes = ", ".join(sorted({name for _pid, name in running}))
        raise GameRunning(f"{exes} is running.\n\nQuit the game first (from its own menu), then choose Repair Saves & "
                          "Logs again. Repair Saves & Logs never pauses or closes a game. Nothing was changed.")


def _write(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` through a temporary file beside it, then read it back."""
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.repair-{uuid.uuid4().hex[:12]}.tmp")
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    finally:
        if lp.long_path(temporary).exists():
            lp.long_path(temporary).unlink()
    if lp.long_path(path).read_bytes() != data:
        raise LogToolError(f"{path.name} did not read back as written.")
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf2_save_layout)


def save_number_auto(folder: Path, slot: int, on: bool,
                     processes: save_backup.ProcessController | None = None) -> bool:
    """Repair Saves & Logs' "Number family members who share a name automatically": the save's own setting, the
    "auto" line of its Number Names file (vf2_number_names; the Virtual Villagers patcher's save_auto). Refused while
    the game runs (vf2numbers_b200.dll reads it at each baby); the numbers the file keeps are kept with it, and a file
    that is not this patcher's is never replaced. True when it changed."""
    import vf2_number_names as number_names
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    _refuse_if_running(Path(folder), controller)
    if on == number_names.read_auto(folder, slot):
        return False
    path = number_names.kept_path(folder, slot)          # the waiting file while there is one
    link = number_names.link_to(folder, slot)
    if link is not None:
        raise LogToolError(f"{link} is a link (a junction or a symbolic link) to another place, and nothing is ever "
                           "written through a link, so the setting was not kept.")
    if lp.long_path(path).exists() and number_names.read_lines(folder, slot) is None:
        raise LogToolError(f"{path.name} is not this patcher's file, so it was not changed.")
    _write(path, number_names.render(on, number_names.read_used(folder, slot)))
    return True


def _used_change(folder: Path, slot: int) -> Change | None:
    """The save's Number Names file keeping every number a family member now carries (the Virtual Villagers patcher's
    record_used, which every Repair runs when the numbering does not), so the DLL never gives one again, even once that
    family member is gone. None: nothing to add, the save could not be read, or the file is not this patcher's or is
    behind a link (never replaced)."""
    import vf2_number_names as number_names
    path = number_names.kept_path(folder, slot)          # the waiting file while there is one (as save_number_auto)
    before = _read(path)
    if (before is not None and number_names.read_lines(folder, slot) is None) or \
            number_names.link_to(folder, slot) is not None:
        return None
    try:
        village = gen.load_village(folder, slot=slot, remember=True, write_memory=False)
    except (gen.GenealogyError, OSError, ValueError, struct.error):
        return None
    used = number_names.used_after(number_names.read_used(folder, slot), [p.name for p in village.known()])
    if before is None and not used:
        return None
    after = number_names.render(number_names.read_auto(folder, slot), used)
    return None if after == before else Change(path, before, after)


def back_up(folder: Path, processes: save_backup.ProcessController | None = None,
            now: datetime | None = None, slot: int | None = None) -> save_backup.BackupResult:
    """The backup every Repair Saves & Logs makes first, for a Repair with nothing ticked to repair (only "Number
    family members who share a name automatically" changed, only questions answered, or nothing at all). The Virtual
    Villagers patcher's Repair backs the save folder up first whatever is ticked (vv_log_tools.approve_repair), then
    keeps the setting (save_number_auto) and the answers (vf2_answered_questions.keep).
    Refused while the game runs."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    _refuse_if_running(folder, controller)
    try:
        backup = save_backup.copy_save_folder(folder, now or datetime.now(), suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise LogToolError(f"The backup before repairing failed, so nothing was changed. {exc}") from exc
    # The backup took a moment; the game may have been started meanwhile (vv_log_tools.approve_repair checks again).
    _refuse_if_running(folder, controller)
    change = _used_change(folder, slot) if slot is not None else None
    if change is not None:
        try:
            _write(change.path, change.updated)
        except (OSError, LogToolError) as exc:
            raise LogToolError(f"The numbers in use could not be kept ({exc}). The backup is kept: "
                               f"{backup.backup_folder}") from exc
    return backup


def _undo(done: list[Change]) -> list[str]:
    problems = []
    for change in reversed(done):
        try:
            if change.moved_to is not None:
                if lp.long_path(change.moved_to).exists() and not lp.long_path(change.path).exists():
                    os.replace(lp.long_path(change.moved_to), lp.long_path(change.path))
            elif change.original is None:
                lp.long_path(change.path).unlink(missing_ok=True)
            else:
                _write(change.path, change.original)
        except (OSError, LogToolError) as exc:
            problems.append(f"{change.path.name}: {exc}")
    return problems


def _link_in_the_way(folder: Path, changes: list[Change]) -> Path | None:
    """The first link on the way to a file the changes write or move to (vf2_long_paths.link_in_the_way): the save,
    its sidecars, the Names and Last Names files and the tree file belong together, so none is written through one."""
    return lp.link_in_the_way(folder, [p for c in changes for p in (c.path, c.moved_to) if p is not None])


def repair(folder: Path, slot: int, chosen_ids, processes: save_backup.ProcessController | None = None,
           now: datetime | None = None, number_order: str = "appearance", answers: dict | None = None) -> RepairResult:
    """Do the repairs ``chosen_ids`` (their ids) for one slot: the game closed, the folder backed up first, every file
    written through a temporary file and read back, everything put back if anything fails. ``number_order``: the
    order Number duplicate names numbers in (the Family Tree Maker passes its own). ``answers``: question id -> the
    player's answer to the questions a kind asks (CheckResult.questions), carried out as the kind plans it (the
    Virtual Villagers patcher's apply with its answers); the caller keeps them once the repair is done
    (vf2_answered_questions.keep), so a repair that fails keeps no answer."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    chosen = set(chosen_ids)
    _refuse_if_running(folder, controller)
    planned = [r for r in check(folder, slot, number_order, answers).repairs if r.id in chosen]
    if not planned:
        raise NothingToRepair("There is nothing to repair. Nothing was changed.")
    link = _link_in_the_way(folder, [change for fix in planned for change in fix.changes])
    if link is not None:
        raise LogToolError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise LogToolError(f"The backup before repairing failed, so nothing was changed. {exc}") from exc
    # The backup took a moment; the game may have been started meanwhile, or saved.
    _refuse_if_running(folder, controller)
    again = [r for r in check(folder, slot, number_order, answers).repairs if r.id in chosen]
    if [(r.id, r.changes) for r in again] != [(r.id, r.changes) for r in planned]:
        raise LogToolError("The files changed while the backup was made, so nothing was repaired. Choose Repair Saves "
                           f"& Logs again. The backup is kept: {backup.backup_folder}")
    done: list[Change] = []
    try:
        additions = {fix.id for fix in planned if fix.addition or fix.renames}
        applied: list[Repair] = []
        for fix in _ordered(planned, additions, folder, slot, number_order, answers):
            applied.append(fix)
            link = _link_in_the_way(folder, fix.changes)     # a repair planned again after the one before it
            if link is not None:
                raise LogToolError(save_backup.link_refusal(link))
            for change in fix.changes:
                now_bytes = _read(change.path)
                if now_bytes != change.original:
                    raise LogToolError(f"{change.path.name} changed while it was being repaired.")
                done.append(change)
                if change.moved_to is not None:
                    if lp.long_path(change.moved_to).exists():
                        raise LogToolError(f"{change.moved_to.name} is already there.")
                    os.replace(lp.long_path(change.path), lp.long_path(change.moved_to))
                    if lp.long_path(change.moved_to).read_bytes() != change.original:
                        raise LogToolError(f"{change.moved_to.name} did not read back as it was.")
                else:
                    _write(change.path, change.updated)
        # Every number in use kept, whatever was ticked (the Virtual Villagers patcher's record_used).
        used = _used_change(folder, slot)
        if used is not None:
            done.append(used)
            _write(used.path, used.updated)
        # The Family History log's record of what was done (the owner, 2026-12-06: "everything is important and must
        # be logged for everything"): one Repaired record per repair, one Renamed record per person given a last name.
        add = history.appended_records(folder, slot, history_records(folder, slot, applied), when)
        if add is not None:
            path, before, after = add
            done.append(Change(path, before, after))
            _write(path, after)
        # Read the result back through the checker: what was repaired is not offered again. The answers given in this
        # Repair are read with it, as the repairs were planned: a kept answer changed or cleared here is still in the
        # answers file until the caller keeps the change (Codex on VF1 #315; the same here).
        after = check(folder, slot, number_order, answers)
        left = {r.id for r in after.repairs}
        still = [fix.title for fix in planned if fix.id in left]
        if still:
            raise LogToolError("After repairing, the check still finds: " + "; ".join(still) + ".")
        # Every rename done kept as an alias entry beside the player's answers (vf2_answered_questions.keep), whether
        # or not any answer is kept with it, so an answer kept under a family member's older name follows them
        # (Codex on #773). Only a new rename writes the file; a failure puts every file back, as any other.
        written = len(done)             # the answers file's changes (added below) are counted once, in aliases_kept
        aliases_kept = _keep_renames(folder, slot, after.family or None,
                                     [person for fix in applied for person in fix.renamed], done)
    except (OSError, LogToolError) as exc:
        problems = _undo(done)
        if problems:
            raise LogToolError(f"The repair failed ({exc}), and some files could not be put back: "
                               + "; ".join(problems) + f". Restore Saves can put back the backup: "
                               f"{backup.backup_folder}") from exc
        raise LogToolError(f"The repair failed ({exc}); every file was put back as it was. The backup is kept: "
                           f"{backup.backup_folder}") from exc
    return RepairResult(folder, slot, backup, applied, [c.path for c in done[:written]] + aliases_kept)


def _keep_renames(folder: Path, slot: int, family: str | None, renamed: list[tuple],
                  done: list[Change]) -> list[Path]:
    """Keep each rename of ``renamed`` ((old, new, age, sex, head, body), RepairResult.people_renamed) as an alias entry
    in the slot's answers file (vf2_answered_questions.keep: one per name, never twice). Returns [the file] when it
    was written, else []. The answers file is part of the Repair: its changes are added to ``done``, so a Repair that
    fails after (or while) keeping them puts it back as it was, an unreadable file keep() moved aside moved back too
    (Codex on VF1 #324; the same here)."""
    import vf2_answered_questions
    moved = {(old, head, body, sex): new for old, new, _age, sex, head, body in renamed if new and new != old}
    if not moved:
        return []
    target = vf2_answered_questions.path(folder, slot)
    before = _read(target)
    pattern = target.name + ".unreadable*"
    aside_before = set(lp.glob(target.parent, pattern)) if lp.long_path(target.parent).is_dir() else set()
    # keep() refuses a link on the way to the file and writes nothing: a refused path is never rolled back, so the
    # rollback never writes a regular file over the link (Codex on VF1 #324; the same here).
    refused = lp.link_in_the_way(folder, [target]) is not None
    existed = lp.long_path(target).exists()
    try:
        vf2_answered_questions.keep(folder, slot, family, [], {}, renamed=moved)
    finally:
        # Only what keep() changed is rolled back. Undone in reverse: the file keep() wrote removed first, then the
        # unreadable one moved back into its place.
        if not refused:
            aside = (set(lp.glob(target.parent, pattern)) - aside_before if lp.long_path(target.parent).is_dir()
                     else set())
            set_aside = next((p for p in aside if _read(p) == before), None) if before is not None else None
            if set_aside is not None:
                done.append(Change(target, before, moved_to=set_aside))
                done.append(Change(target, None))
            else:
                try:
                    changed = lp.long_path(target).exists() != existed or _read(target) != before
                except OSError:
                    changed = True          # it cannot be read back: put back as it was all the same
                if changed:
                    done.append(Change(target, before))
    return [target] if _read(target) != before else []


REPAIR_HOW = "Repair Saves & Logs"


def history_records(folder: Path, slot: int, applied: list[Repair]) -> list[tuple[str, list[tuple[str, object]]]]:
    """The Family History records of the repairs done (family_history.appended_records' (kind, fields)): a "Repaired"
    record per repair (What, and each thing it did), and for the last names given, a "Renamed" record per person."""
    records: list[tuple[str, list[tuple[str, object]]]] = []
    for fix in applied:
        if fix.renamed:
            records += last_names.renamed_records(folder, slot, fix.renamed, f"{REPAIR_HOW} ({fix.title})")
        else:
            records.append(("Repaired", [("What", fix.title)] + [("Done", line) for line in fix.lines]
                            + [("How", REPAIR_HOW)]))
    return records


def _ordered(planned: list[Repair], additions: set[str], folder: Path, slot: int, number_order: str = "appearance",
             answers: dict | None = None):
    """The repairs first; then each rename and addition in KINDS order, each planned again on the files as everything
    before it left them (a repair and a rename, or two of them, may change one file: the cut names restored and the
    names numbered both go into the save, new last names and the Death records added both go into the Family History
    log, and the Revive records follow the save)."""
    yield from (fix for fix in planned if fix.id not in additions)
    for kind in KINDS:
        if kind.id in additions:
            fix = next((f for f in check(folder, slot, number_order, answers).repairs if f.id == kind.id), None)
            if fix is not None:
                yield fix


def describe(result: RepairResult) -> str:
    """What Repair Saves & Logs did, for its result window."""
    lines = [f"Save {result.slot} ({result.folder.name}): {len(result.done)} repair(s) done, "
             f"{len(result.changed)} file(s) written and read back."]
    for fix in result.done:
        lines.append("")
        lines.append(fix.title + ":")
        lines += [f"  {line}" for line in fix.lines]
    lines += ["", f"Backup: {result.backup.backup_folder}"]
    return "\n".join(lines)
