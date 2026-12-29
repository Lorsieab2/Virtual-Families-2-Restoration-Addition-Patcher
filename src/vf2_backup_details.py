"""Backups... Details (the owner, 2026-12-03: the Virtual Villagers Fun Patcher's Backups window, in both Virtual
Families patchers): what each family save in one backup holds, read from the backup.  Read-only: nothing here writes,
moves or makes a file.

Ported from the Virtual Villagers Fun Patcher's src/vv_backup_details.py, with this game's facts, the same as the
Virtual Families 1 patcher's patcher/vf1_backup_details.py.  Every value comes from a reader the patcher already has
-- no offset of its own:

  player name         vf2_save_reader's nickname (the whole name from the backup's own Names file, vf2_names);
                      Virtual Families 2 has no family surname: a slot is shown under the player name
  slot menu name      vf2_rename_family.menu_name, from the backup's settings file (Virtual Families 20.ldw)
  family members      vf2_save_reader: living at home, away from home, and anyone who died whose body is still in
                      the house, as the Game Mechanics page's Family members group counts them; babies on the way
  generation          the Family Tree's records (vf2_save_reader.FamilyTree.num_generations)
  money, food         vf2_save_reader
  game speed          vf2_game_speed.read_state (Normal, Paused, ...), as Game Speed shows it
  game clock          vf2_save_reader.GameClock.game_seconds_at_save: the family's own game clock when it was saved
  family began        the save's statistics' start stamp (GetStatRealGameHoursThisGame counts from it; real time)
  last played         the save's own time: when the game wrote it (real time, the header's clock)
  saved               the save file's own modified time (a backup keeps each file's time)
  real hours played   the whole real hours from family began to last played (the save's statistics' start
                      stamp to the save's own time): the Virtual Villagers patcher's Real Hours Played (the
                      owner, 2026-09-29: real-world hours since the village was founded, time the game was closed
                      included) as it stood when the save was written. Family Statistics has no such row, so it
                      is read from the save. Shown only when both times are known.
  patcher logs        the files in the backup's "Patcher\\Save <N>\\Logs" folder (an older one's: "Virtual
                      Families 2 Patcher\\Save <N>\\Logs")
  the backup          vf2_save_backup.list_backups: its date and time, label, files and size

A value that cannot be read is None and is shown as "unknown", never guessed; a save that cannot be read at all
says why, and everything else in the backup is still shown.
"""
from __future__ import annotations

import struct
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_game_speed
import vf2_game_text
import vf2_genealogy
import vf2_long_paths as lp
import vf2_rename_family
import vf2_save_backup
import vf2_save_layout as layout
import vf2_save_reader

UNKNOWN = "unknown"
SLOTS = range(1, 6)
# A time before 2000 or more than ten years past now is no time the game wrote: shown as unknown.
_EARLIEST = 946_684_800
_TEN_YEARS = 10 * 365 * 86_400
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


@dataclass
class SlotDetails:
    slot: int
    save: Path
    family: str | None = None           # the player name the slot is shown under (whole)
    menu_name: str | None = None        # the name in the slot menu (the settings file)
    generation: int | None = None
    at_home: int | None = None          # living family members at home
    away: int | None = None             # living family members away from home
    died: int | None = None             # died, the body still in the house
    babies: int | None = None           # babies on the way
    money: int | None = None
    food: int | None = None
    speed: str | None = None            # "Normal", "Paused", ...
    game_seconds: int | None = None     # the family's game clock when it was saved
    began: float | None = None          # the family's start (real time)
    last_played: float | None = None    # when the game wrote the save (real time)
    saved: float | None = None          # the save file's own modified time
    hours_played: int | None = None     # real hours from family began to last played (None: not shown)
    logs: dict[str, int] | None = None  # each patcher log folder and its file count
    notes: list[str] = field(default_factory=list)

    @property
    def living(self) -> int | None:
        if self.at_home is None or self.away is None:
            return None
        return self.at_home + self.away


@dataclass
class BackupDetails:
    info: vf2_save_backup.BackupInfo
    slots: list[SlotDetails]
    engine_log: bool = False


def _plausible(moment: float | None, now: float) -> float | None:
    if moment is None or not _EARLIEST <= moment <= now + _TEN_YEARS:
        return None
    return float(moment)


def save_path(folder: Path, slot: int) -> Path:
    return vf2_rename_family.save_path(Path(folder), slot)


def _whole(folder: Path, slot: int, stored: str) -> str:
    """``stored`` as its whole name, from ``folder``'s own Names files (vf2_names); ``stored`` when there is none."""
    try:
        import vf2_names
        return vf2_names.Book(Path(folder)).full(slot, stored)
    except (OSError, ValueError):
        return stored


def logs_in(folder: Path, slot: int, places: dict[Path, Path] | None = None) -> dict[str, int]:
    """Each folder of the slot's patcher logs in ``folder`` and how many files it holds ("Family History": 2).
    ``places``: a backup's long files kept under short names in its Long Paths folder (vf2_save_backup.long_places),
    counted at their own places."""
    found: dict[str, int] = {}
    own = vf2_genealogy.slot_root(Path(), slot) / "Logs"
    for relative in places or {}:
        parts = layout.key(relative).parts
        if len(parts) > len(own.parts) and tuple(p.casefold() for p in parts[:len(own.parts)]) == \
                tuple(p.casefold() for p in own.parts):
            name = parts[len(own.parts)]
            found[name] = found.get(name, 0) + 1
    entries: list[Path] = []
    for root in layout.slot_roots(folder, slot):
        try:
            entries += lp.iterdir(root / "Logs")
        except OSError:
            continue
    for entry in entries:
        try:
            if lp.is_link(entry):
                continue                     # a junction or a symbolic link: never followed (vf2_long_paths.walk)
            if lp.long_path(entry).is_dir():
                count = sum(1 for p in lp.rglob(entry, "*") if lp.long_path(p).is_file())
                if count:
                    found[entry.name] = found.get(entry.name, 0) + count
            elif lp.long_path(entry).is_file():
                name = layout.key(entry.relative_to(folder)).parts[len(own.parts)]    # "History 2.txt": Family History
                found[name] = found.get(name, 0) + 1
        except OSError:
            continue
    return dict(sorted(found.items(), key=lambda item: item[0].casefold()))


def _menu_name(folder: Path, slot: int, places: dict[Path, Path] | None = None) -> str | None:
    settings_file = vf2_rename_family.settings_path(Path(folder))
    try:
        settings = lp.long_path((places or {}).get(vf2_rename_family.settings_path(Path()), settings_file)).read_bytes()
    except OSError:
        return None
    raw = vf2_rename_family.menu_name(settings, slot)
    if not raw:
        return None
    return _whole(folder, slot, vf2_game_text.decode(raw))


def read_slot(folder: Path, slot: int, now: float | None = None, places: dict[Path, Path] | None = None) -> SlotDetails:
    """One family save's details, read from ``folder`` (a backup, or any save folder).  Reads only.  ``places``:
    where a file is when it is not at its own place in ``folder`` (a backup's long file kept under a short name in
    its Long Paths folder, vf2_save_backup.long_places)."""
    now = time.time() if now is None else now
    path = (places or {}).get(save_path(Path(), slot), save_path(folder, slot))
    out = SlotDetails(slot, path)
    out.logs = logs_in(folder, slot, places)
    out.menu_name = _menu_name(folder, slot, places)
    try:
        out.saved = lp.long_path(path).stat().st_mtime
        data = lp.long_path(path).read_bytes()
    except OSError as exc:
        out.notes.append(f"The save could not be read ({exc.strerror or exc}).")
        return out
    state = vf2_game_speed.read_state(data)
    out.speed = state.label if state is not None else None
    try:
        save = vf2_save_reader.parse_family_save(data)
    except (ValueError, struct.error, IndexError) as exc:
        out.notes.append(f"{path.name} is not a Virtual Families 2 save this tool can read ({exc}).")
        return out
    out.family = _whole(folder, slot, save.nickname) if save.nickname else None
    out.generation = save.family_tree.num_generations
    people = [v for v in save.villagers if v.active]
    out.at_home = sum(1 for v in people if v.health > 0 and not v.left_home)
    out.away = sum(1 for v in people if v.health > 0 and v.left_home)
    out.died = sum(1 for v in people if v.health <= 0)
    out.babies = sum(1 for s in save.pending_baby_slots if 0 <= s < vf2_save_reader.VILLAGER_SLOTS)
    out.money = save.money.amount
    out.food = save.food.food
    out.game_seconds = save.clock.game_seconds_at_save
    start = save.header.start_time
    out.began = _plausible(start + save.stats.real_start_stamp, now) if save.stats.real_start_stamp else None
    out.last_played = _plausible(start + save.clock.real_seconds_at_save, now)
    if out.began is not None and out.last_played is not None and out.last_played >= out.began:
        out.hours_played = int(out.last_played - out.began) // 3600
    return out


def read_backup(info: vf2_save_backup.BackupInfo, now: float | None = None) -> BackupDetails:
    """Every family save in one backup (vf2_save_backup.list_backups' BackupInfo), each read where it is in the
    backup (a long one kept under a short name in its Long Paths folder, vf2_save_backup.long_places)."""
    folder = Path(info.path)
    try:
        places = vf2_save_backup.long_places(folder)
    except OSError:
        places = {}
    # its own save (not a sidecar alone)
    slots = [slot for slot in SLOTS if lp.long_path(places.get(save_path(Path(), slot), save_path(folder, slot))).is_file()]
    engine = lp.long_path(places.get(Path(vf2_save_backup.ENGINE_LOG), folder / vf2_save_backup.ENGINE_LOG)).is_file()
    return BackupDetails(info, [read_slot(folder, slot, now, places) for slot in slots], engine)


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------


def _n(value: int | None) -> str:
    return UNKNOWN if value is None else f"{value:,}"


def when(value: float | None) -> str:
    """'3 December 2026, 2:03:09 PM' (your PC's local time), or unknown."""
    if value is None:
        return UNKNOWN
    return _clock(datetime.fromtimestamp(value))


def _clock(stamp: datetime) -> str:
    hour = stamp.hour % 12 or 12
    return (f"{stamp.day} {MONTHS[stamp.month - 1]} {stamp.year}, {hour}:{stamp.minute:02d}:{stamp.second:02d} "
            f"{'AM' if stamp.hour < 12 else 'PM'}")


def duration(seconds: int | None) -> str:
    """'2 days 3 hours 10 minutes' of game time, or unknown."""
    if seconds is None:
        return UNKNOWN
    days, rest = divmod(int(seconds), 86_400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    parts = [f"{n:,} {unit}{'' if n == 1 else 's'}" for n, unit in ((days, "day"), (hours, "hour"),
                                                                     (minutes, "minute")) if n]
    return " ".join(parts) or "under a minute"


def backup_label(info: vf2_save_backup.BackupInfo) -> str:
    """The backup's date and time and its label: "3 December 2026, 2:03:09 PM (before restore)"."""
    suffix = info.label[len(info.when.strftime("%Y-%m-%d %H:%M:%S")):].strip()
    return f"{_clock(info.when)} {suffix}".strip()


def families(info: vf2_save_backup.BackupInfo) -> dict[int, str]:
    """Each slot the backup holds, with the player name in the backup's own save (whole, as Game Mechanics lists
    it)."""
    folder = Path(info.path)
    # a long one in its Long Paths folder (vf2_save_backup.long_places)
    names = {slot.slot: slot.name for slot in vf2_rename_family.read_slots(folder, vf2_save_backup.long_places(folder))}
    out: dict[int, str] = {}
    for slot in info.slots:
        raw = names.get(slot)
        out[slot] = _whole(folder, slot, vf2_game_text.decode(raw)) if raw else "(no name)"
    return out


def summary(info: vf2_save_backup.BackupInfo) -> str:
    """One line for the list of backups: when, which slots and families, files and size."""
    held = ", ".join(f"Save {slot}: {name}" for slot, name in families(info).items())
    return (f"{backup_label(info)}   {held or 'no family saves'}   "
            f"{info.file_count} files, {vf2_save_backup.describe_size(info.size)}")


def members_words(slot: SlotDetails) -> str:
    if slot.living is None:
        return UNKNOWN
    words = f"{slot.living:,} living ({slot.at_home:,} at home, {slot.away:,} away from home)"
    if slot.died:
        words += f"; {slot.died:,} died, the body still in the house"
    if slot.babies:
        words += f"; {slot.babies:,} bab{'ies' if slot.babies != 1 else 'y'} on the way"
    return words


def slot_lines(slot: SlotDetails) -> list[str]:
    """The lines shown for one family save."""
    lines = [f"Save {slot.slot}: {slot.family if slot.family else UNKNOWN}"]
    lines += [f"  {note}" for note in slot.notes]
    if slot.menu_name and slot.menu_name != slot.family:
        lines.append(f"  Name in the slot menu: {slot.menu_name}")
    lines.append(f"  Family members: {members_words(slot)}")
    lines.append(f"  Generation: {_n(slot.generation)}")
    lines.append(f"  Money: {UNKNOWN if slot.money is None else f'${slot.money:,}'}")
    lines.append(f"  Food: {_n(slot.food)}")
    lines.append(f"  Game speed: {slot.speed or UNKNOWN}")
    lines.append(f"  Game clock: {duration(slot.game_seconds)}"
                 + (" of game time" if slot.game_seconds is not None else ""))
    lines.append(f"  Family began: {when(slot.began)} (real time)")
    lines.append(f"  Last played: {when(slot.last_played)} (the save's own time, when the game wrote it)")
    lines.append(f"  Last saved: {when(slot.saved)} (the save file's own time)")
    if slot.hours_played is not None:
        lines.append(f"  Real hours played: {slot.hours_played:,} (real time since the family began, to when "
                     "the save was written)")
    logs = slot.logs or {}
    lines.append("  Patcher logs: " + (", ".join(f"{name} ({count:,} file{'s' if count != 1 else ''})"
                                                 for name, count in logs.items()) or "none"))
    return lines


def backup_lines(details: BackupDetails) -> list[str]:
    """The lines shown for one backup: its date, folder, size and slots, then each family save."""
    info = details.info
    held = ", ".join(str(slot.slot) for slot in details.slots) or "none"
    lines = [f"Backup: {backup_label(info)}",
             f"  Folder: {info.path}",
             f"  Size: {vf2_save_backup.describe_size(info.size)} in {info.file_count:,} files",
             f"  Save slots held: {held}",
             f"  Game's own log ({vf2_save_backup.ENGINE_LOG}): {'yes' if details.engine_log else 'no'}"]
    for slot in details.slots:
        lines.append("")
        lines += slot_lines(slot)
    if not details.slots:
        lines += ["", "This backup holds no family save."]
    return lines
