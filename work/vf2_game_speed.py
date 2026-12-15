"""Game Speed: set a Virtual Families 2 family's saved game speed to Paused or Normal, in a closed game's saves.

Ported from the Virtual Families 1 patcher's Game Speed. Every address below is in the stock "Virtual Families 2.exe"
(SHA-256 1582d9e8...73c3), traced with capstone; the patched game is relinked from the desktop objects
(work/desktop_obj_files), and the functions named here are found in it by their object code (B202: SetSpeed 0x468BD0,
Seconds 0x468B50, LoadState 0x468A70, SaveState 0x468B10, AllVillagersTimeflowUpkeep 0x4CBD50).

Where the speed lives (VERIFIED)
    * gs+0x25B18, int, the speed option: InitOptions 10 (0x429733); the game counts >= 999 as paused (0x499843,
      0x440173, 0x440D1D, 0x49643D). It is the last field of the family save (file offset 0x25B20).
    * CGameTime (global 0x568088), saved at gs+0x163FC by SaveState 0x4278C0 and copied back word for word by
      LoadState 0x4279F0 (theGameState::Load 0x42A673; nothing after it re-derives the speed): +0 speed, +4 previous
      speed, +8 GetSecondsFromGameStart at the last speed change, +0xC game seconds banked then, +0x10
      GetSecondsFromGameStart when saved. GetSecondsFromGameStart 0x403FF0 = difftime(now, the header's start time).
    * Seconds() 0x427920: multiplier = speed / 10.0 as a float (0x427900); 0 returns +0xC unchanged, otherwise
      +0xC + trunc((now - +8) / multiplier), now < +8 clamped.

What the game's own Pause and Unpause do (VERIFIED)
    * Options "Pause Game: Yes": UpdateAll (0x42ACB0); CGameTime::SetSpeed(999) 0x42269B; gs+0x25B18 += 999
      (0x4226A6); UpdateAll. The Space bar 0x43BC71..0x43BC83 does the same without UpdateAll.
    * Options "No": UpdateAll; SetSpeed(10) 0x4226EA; gs+0x25B18 = 10 (0x4226F5); UpdateAll. The Space bar unpause
      (0x43BC3D..0x43BC5A) passes option - 999 and stores it (10 when that is 0).
    * SetSpeed 0x427A50: nothing when the new speed equals +0x20; otherwise +0xC = Seconds(), +8 = now, +4 = old
      +0x20, +0x20 = new, except 999 stores 0 (`xor ebp, ebp` 0x427A6F, stored at 0x427B74). Real saves: every
      paused family holds 1009 / clock speed 0 / previous 10.
    * Seconds() at speed 10 in the stock exe divides by exactly 1.0 (x87 at the CRT's 53-bit default,
      _controlfp_s(0, _PC_53, _MCW_PC) at 0x4C8CB5 from 0x4C3737; SDL2 2.0.3 creates its Direct3D 9 device with
      D3DCREATE_FPU_PRESERVE). The patched game's Seconds() is the SSE build of the object code: the elapsed seconds
      are rounded to a float first, which is exact only below 2^24 s (194 days). A Pause whose last speed change
      is longer ago than that, and not a whole float, would be worked out differently by the two games, so it is
      refused (no real save comes near it).
    * While paused the two-second update keeps running UpdateAll -> AllVillagersTimeflowUpkeep 0x499700: each
      active, at-home, living villager with a stamp gets now - stamp added (0x4997E9), zeroed because paused
      (0x49984F) and stamp = now (0x499872); a dead body is removed once (now - stamp) / 60 / option reaches 240
      (0x49973A..0x49978F). UpdateAll also writes gs+0x25AF4 (0x42ACF7), which nothing reads. The other pause
      checks only skip work (0x415511, 0x440BFC, 0x440D1D, 0x440DDF, 0x4412E4, 0x49643D); the stamp the paused
      main scene refreshes, gs+0x25CD4 (0x440186), is outside the save.

What this tool writes, in the slot save "Virtual Families 2<N>.ldw" only (the game never loads N+20)
    * Paused, from Normal (option 10, clock speed 10), as if paused just before the game saved (now = clock +0x10):
      clock +0xC = Seconds(), +8 = +0x10, +4 = 10, +0 = 0; option 1009.
    * Normal, from Paused (option >= 999, clock speed 0), as if the paused family were loaded now, unpaused and saved
      at once (now = this PC's clock minus the header's start time): clock +0xC unchanged, +8 = now, +4 = 0, +0 = 10,
      +0x10 = now; option 10 (Options "No"); each villager the paused update would touch gets banked seconds 0 and
      stamp = now, so the paused time is never aged in. Refused when a dead body would have been removed meanwhile,
      or this PC's clock is earlier than the save.
    Nothing else changes. Any other combination is shown with its raw values and refused.

Safety: the game must be closed; the save folder is backed up first ("(before speed change)"); the save is written
atomically, read back, checked field by field (every other byte unchanged) and put back on any failure. No log is
written. Nothing here touches Tk.

The Children and Outfits files: each names the FNV-1a 64 hash and size of the save it was written with, and b200kids /
b200outfits take it as their save's only when the loaded save still has them (AfterLoad; b200kids otherwise keeps only
the extra children still at home). Each of the slot's Children and Outfits files (N and N+20) that described the save
BEFORE the change is re-keyed to it, exactly as Copy Player Slot re-keys a copy's (vf2_copy_slot.sidecar_rekeys),
written the same way and read back, and put back with the save on any failure; one that described another save, or
is damaged, is left as it is.
"""
from __future__ import annotations

import os
import re
import struct
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_long_paths as lp
import vf2_rename_family as rename_family
import vf2_save_backup as save_backup
import vf2_save_reader as reader

SLOTS = tuple(reader.FAMILY_SLOTS)
BACKUP_LABEL = save_backup.BEFORE_SPEED_CHANGE
SPEED_CHANGED = "Game speed changed"     # its Family History record (vf2_family_history.append_record)
NORMAL = 10
PAUSE_ADD = 999
CLOCK_PAUSED = 0
BODY_REMOVED_AT = 240       # 0x49975F cmp eax, 0xF0
FLOAT_EXACT = 1 << 24       # the patched game's float elapsed seconds are exact below this
PAUSED = "Paused"
NORMAL_NAME = "Normal"
TARGETS = (PAUSED, NORMAL_NAME)
CLOCK_SIZE = 0x14
_U32 = 0xFFFFFFFF
REC_ACTIVE = 0x0            # villager+0x1BB84
REC_LEFT_HOME = 0x1         # villager+0x1BB88
REC_BANKED = 0xA8           # CVillagerState+0 (villager+0x6AF4)
REC_STAMP = 0xAC            # CVillagerState+4 (villager+0x6AF8)
REC_HEALTH = 0xB4           # CVillagerState+0xC (villager+0x6B00)


class SpeedError(Exception):
    """A speed change that was refused or failed, with a reason a player can read."""


class GameRunning(SpeedError):
    """The game that uses this save folder is running."""


@dataclass(frozen=True)
class SpeedState:
    option: int
    clock_speed: int
    clock_previous: int
    changed_at: int
    banked: int
    saved_at: int

    @property
    def kind(self) -> str:
        if self.option >= PAUSE_ADD and self.clock_speed == CLOCK_PAUSED:
            return "paused"
        if self.option == NORMAL and self.clock_speed == NORMAL:
            return "normal"
        return "other"

    @property
    def label(self) -> str:
        if self.kind == "paused":
            return PAUSED
        if self.kind == "normal":
            return NORMAL_NAME
        return f"other (speed value {self.option}, clock speed {self.clock_speed})"


def _start_time(data: bytes) -> int | None:
    """The header's start time when ``data`` is a family save the game loads, else None."""
    try:
        header = reader.parse_header(data)
    except reader.SaveFormatError:
        return None
    if header.legacy or header.payload_size != reader.GAME_DATA_SIZE:
        return None
    return header.start_time


CLOCK_AT = reader.gs_to_file(reader.GS_GAME_TIME)
OPTION_AT = reader.gs_to_file(reader.GS_SPEED_OPTION)
VILLAGERS_AT = reader.gs_to_file(reader.GS_VILLAGERS)


def read_state(data: bytes) -> SpeedState | None:
    if _start_time(data) is None:
        return None
    speed, previous, changed, banked, saved = struct.unpack_from("<iiIII", data, CLOCK_AT)
    return SpeedState(struct.unpack_from("<i", data, OPTION_AT)[0], speed, previous, changed, banked, saved)


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def seconds_at(state: SpeedState, now: int) -> int:
    """CGameTime::Seconds() at ``now`` for a stopped clock or one at speed 10, the same in both games or refused."""
    if state.clock_speed == CLOCK_PAUSED:
        return state.banked
    if state.clock_speed != NORMAL:
        raise SpeedError(f"The clock runs at speed {state.clock_speed}, which this tool does not change.")
    elapsed = (now - state.changed_at) & _U32 if now > state.changed_at else 0
    if elapsed >= FLOAT_EXACT and _f32(float(elapsed)) != elapsed:
        raise SpeedError("This family has run without a pause for more than 194 days, and the original and the "
                         "patched game would work its clock out a few seconds apart. Pause it in the game instead.")
    return (state.banked + elapsed) & _U32


def _villagers_paused_until(data: bytearray, option: int, now: int) -> None:
    for k in range(reader.VILLAGER_SLOTS):
        rec = VILLAGERS_AT + k * reader.VILLAGER_RECORD_SIZE
        if not data[rec + REC_ACTIVE] or data[rec + REC_LEFT_HOME]:
            continue
        stamp, = struct.unpack_from("<I", data, rec + REC_STAMP)
        health, = struct.unpack_from("<i", data, rec + REC_HEALTH)
        if health <= 0:
            if ((now - stamp) & _U32) // 60 // option >= BODY_REMOVED_AT:
                raise SpeedError(
                    f"A dead family member (villager slot {k}) would have been taken away during the pause. "
                    "Unpause this family in the game instead (Options, Pause Game: No).")
            continue
        if stamp == 0:
            continue
        struct.pack_into("<II", data, rec + REC_BANKED, 0, now)


def changed_bytes(data: bytes, target: str, unix_now: int | None = None) -> bytes:
    """``data`` with the speed set to ``target`` the way the game's own Pause / Unpause sets it."""
    start = _start_time(data)
    state = read_state(data)
    if start is None or state is None:
        raise SpeedError("This is not a Virtual Families 2 save the game can load.")
    out = bytearray(data)
    if target == PAUSED:
        if state.kind == "paused":
            raise SpeedError("This family is already paused.")
        if state.kind != "normal":
            raise SpeedError(f"This family's speed is {state.label}; only a family at Normal can be paused here.")
        now = state.saved_at
        struct.pack_into("<iiIII", out, CLOCK_AT, CLOCK_PAUSED, state.clock_speed, now, seconds_at(state, now),
                         state.saved_at)
        struct.pack_into("<i", out, OPTION_AT, state.option + PAUSE_ADD)
    elif target == NORMAL_NAME:
        if state.kind == "normal":
            raise SpeedError("This family is already at Normal speed.")
        if state.kind != "paused":
            raise SpeedError(f"This family's speed is {state.label}; only a paused family can be set to Normal here.")
        now = (int(time.time()) if unix_now is None else unix_now) - start
        if now < state.saved_at or now > _U32:
            raise SpeedError("This PC's clock is earlier than the family's last save, so its time cannot be "
                             "worked out. Check the date and time in Windows.")
        _villagers_paused_until(out, state.option, now)
        struct.pack_into("<iiIII", out, CLOCK_AT, NORMAL, state.clock_speed, now, seconds_at(state, now), now)
        struct.pack_into("<i", out, OPTION_AT, NORMAL)
    else:
        raise SpeedError(f"{target!r} is not a speed this tool sets.")
    return bytes(out)


def only_speed_fields_differ(before: bytes, after: bytes) -> bool:
    """True when ``after`` equals ``before`` outside the fields a speed change may write."""
    if len(before) != len(after) or _start_time(before) is None:
        return False
    allowed = bytearray(len(before))
    ranges = [(CLOCK_AT, CLOCK_AT + CLOCK_SIZE), (OPTION_AT, OPTION_AT + 4)]
    for k in range(reader.VILLAGER_SLOTS):
        rec = VILLAGERS_AT + k * reader.VILLAGER_RECORD_SIZE
        ranges.append((rec + REC_BANKED, rec + REC_STAMP + 4))
    for a, b in ranges:
        allowed[a:b] = b"\1" * (b - a)
    return all(x == y or allowed[i] for i, (x, y) in enumerate(zip(before, after)))


@dataclass
class SlotSpeed:
    slot: int
    name: bytes | None
    state: SpeedState | None
    problem: str | None = None

    @property
    def label(self) -> str:
        if self.state is None:
            if self.problem == "This slot has no family.":
                return f"Save {self.slot}: (empty)"
            return f"Save {self.slot}: (a save the game cannot load)"
        return f"Save {self.slot}: {rename_family.shown(self.name)} - {self.state.label}"


def read_slots(folder: Path) -> list[SlotSpeed]:
    slots: list[SlotSpeed] = []
    for slot in SLOTS:
        path = rename_family.save_path(folder, slot)
        try:
            data = lp.long_path(path).read_bytes()
        except FileNotFoundError:
            slots.append(SlotSpeed(slot, None, None, "This slot has no family."))
            continue
        except OSError as exc:
            slots.append(SlotSpeed(slot, None, None, f"The save could not be read: {exc}"))
            continue
        state = read_state(data)
        if state is None:
            slots.append(SlotSpeed(slot, None, None, f"{path.name} is not a Virtual Families 2 save the game can load."))
            continue
        info = SlotSpeed(slot, rename_family.save_name(data), state)
        if state.kind == "other":
            info.problem = (f"Its speed is {state.label}, which this tool does not change. Change it in the game "
                            "(Options, Pause Game).")
        slots.append(info)
    return slots


def _write_atomically(path: Path, data: bytes) -> None:
    temporary = path.with_name(f"{path.name}.speed-{uuid.uuid4().hex[:12]}.tmp")   # a leftover never blocks the next one
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    except BaseException:
        try:
            lp.long_path(temporary).unlink()
        except OSError:
            pass
        raise
    if lp.long_path(path).read_bytes() != data:
        raise SpeedError(f"{path.name} did not read back as written.")


@dataclass
class SpeedResult:
    folder: Path
    slot: int
    before: str
    after: str
    backup: save_backup.BackupResult
    changed: Path
    rematched: list[Path] = field(default_factory=list)     # Children / Outfits files re-keyed to the changed save


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    try:
        running = save_backup.running_games(folder, processes)
    except (OSError, save_backup.BackupError) as exc:
        raise SpeedError(f"Could not check whether the game is running, so nothing was changed ({exc}).") from exc
    if running:
        names = ", ".join(sorted({name for _pid, name in running}))
        raise GameRunning(
            f"{names} is running. Close the game first (quit it normally from its menu): it saves by itself "
            "every 2 minutes and when it quits, which would put the old speed back. Nothing was changed."
        )


def set_speed(
    folder: Path,
    slot: int,
    target: str,
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
    unix_now: int | None = None,
) -> SpeedResult:
    """Set the saved speed of the family in ``slot`` to ``target`` (Paused or Normal); see the module notes."""
    if slot not in SLOTS:
        raise SpeedError(f"There is no family slot {slot}.")
    if target not in TARGETS:
        raise SpeedError(f"{target!r} is not a speed this tool sets.")
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    path = rename_family.save_path(folder, slot)
    try:
        original = lp.long_path(path).read_bytes()
    except FileNotFoundError as exc:
        raise SpeedError(f"Family slot {slot} has no family ({path.name} is missing).") from exc
    except OSError as exc:
        raise SpeedError(f"Could not read {path.name}: {exc}") from exc
    updated = changed_bytes(original, target, unix_now)
    before = read_state(original)
    import vf2_copy_slot as copy_slot       # imported here: vf2_copy_slot imports vf2_rename_family
    sidecars = [(path, old, new) for path, _kind, old, new in copy_slot.sidecar_rekeys(folder, slot, [(original, updated)])]
    link = lp.link_in_the_way(folder, [path] + [sidecar for sidecar, _old, _new in sidecars])
    if link is not None:
        raise SpeedError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise SpeedError(f"The backup before the speed change failed, so nothing was changed. {exc}") from exc
    _refuse_if_running(folder, controller)
    written: list[tuple[Path, bytes]] = []
    try:
        if lp.long_path(path).read_bytes() != original:
            raise SpeedError(f"{path.name} changed while its speed was being set.")
        for sidecar, old, _new in sidecars:
            if lp.long_path(sidecar).read_bytes() != old:
                raise SpeedError(f"{sidecar.name} changed while the speed was being set.")
        written.append((path, original))
        _write_atomically(path, updated)
        data = lp.long_path(path).read_bytes()
        state = read_state(data)
        if data != updated or state is None or state.label != target or not only_speed_fields_differ(original, data):
            raise SpeedError(f"{path.name} does not hold the new speed.")
        for sidecar, old, new in sidecars:
            written.append((sidecar, old))
            _write_atomically(sidecar, new)
            if not rename_family.sidecar_matches(sidecar, data):
                raise SpeedError(f"{sidecar.name} does not match the changed save.")
    except (OSError, SpeedError) as exc:
        problems = []
        for where, before_bytes in reversed(written):
            try:
                if lp.long_path(where).read_bytes() != before_bytes:
                    _write_atomically(where, before_bytes)
            except (OSError, SpeedError) as undo:
                problems.append(f"{where.name}: {undo}")
        if problems:
            raise SpeedError(
                f"The speed change failed ({exc}) and these files could not be put back: {'; '.join(problems)}. "
                f"Your backup is in {backup.backup_folder}."
            ) from exc
        raise SpeedError(
            f"The speed change failed ({exc}); the save was put back as it was. A backup is in {backup.backup_folder}."
        ) from exc
    import vf2_family_history as family_history
    try:
        # The owner (2026-12-06): "everything is important and must be logged".
        family_history.append_record(folder, slot, SPEED_CHANGED, [
            ("Old speed", before.label if before else "(not known)"), ("New speed", target),
            ("How", "Game Speed window"), ("Backup", backup.backup_folder.name)], when)
    except OSError:
        pass            # the speed is set; a log the patcher cannot write is left as it is
    return SpeedResult(folder, slot, before.label if before else "?", target, backup, path,
                       [sidecar for sidecar, _old, _new in sidecars])


# ---------------------------------------------------------------------------
# The game speed in backups
# ---------------------------------------------------------------------------
#
# Ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py set_backup_speed, unpaused_backup_saves and
# pause_saves; the owner, v1.35.92: "ALLOW THE ABILITY IN REPAIR SAVES TO SET THE GAME SPEED IN BACKUPS TOO", and
# 2026-10-08: "retroactively pause backed-up saves or any saves the player clicks on"), as the Virtual Families 1
# patcher does it. Only a backup's own copies of the family saves ever change here, never the saves the game plays:
# the game never reads a backup. Each copy is changed with the bytes changed_bytes writes (the game's own Pause and
# Unpause), through a temporary file and a read-back (vf2_save_backup._write_save), its file time kept; the backup's
# sidecars that described it are re-keyed to the new bytes (vf2_copy_slot.sidecar_rekeys), as the backup's own pause
# does. Any failure puts the copy, its file times and those files back exactly as they were.

# VV's speed choices, as far as a Virtual Families 2 save keeps them: the game saves only Normal and Paused.
SPEED_CHOICES = {"paused": PAUSED, "normal": NORMAL_NAME}


def _save_number(name: str) -> int | None:
    match = re.fullmatch(r"Virtual Families 2(\d+)\.ldw", name, re.IGNORECASE)
    return int(match.group(1)) if match else None


def backup_slot_saves(backup: Path) -> list[tuple[int, Path]]:
    """(slot, file) for each family save "Virtual Families 2<1-5>.ldw" of a backup folder, by slot: directly in it,
    or kept under a short name in its Long Paths folder (a long one, vf2_save_backup.long_places)."""
    found: list[tuple[int, Path]] = []
    try:
        entries = list(lp.iterdir(backup))
        long = save_backup.long_places(backup)
    except OSError:
        return found
    for entry in entries:
        if save_backup.is_slot_save(Path(entry.name)) and lp.long_path(entry).is_file():
            found.append((_save_number(entry.name), entry))
    for relative, stored in long.items():
        if save_backup.is_slot_save(relative):
            found.append((_save_number(relative.name), stored))
    return sorted(found)


def _own_name(path: Path) -> str:
    """A backup's file's own name: a long one kept under a short name in the backup's Long Paths folder is named by
    its index (vf2_save_backup.long_places); any other file by its name."""
    if path.parent.name == save_backup.LONG_PATHS:
        try:
            for relative, stored in save_backup.long_places(path.parent.parent).items():
                if os.path.normcase(str(stored)) == os.path.normcase(str(lp.plain_path(path))):
                    return relative.name
        except OSError:
            pass
    return path.name


def read_backup_slots(backup: Path) -> list[SlotSpeed]:
    """Each family save in a backup: its family name and saved speed, as read_slots reads the live ones."""
    slots: list[SlotSpeed] = []
    for number, path in backup_slot_saves(backup):
        try:
            data = lp.long_path(path).read_bytes()
        except OSError as exc:
            slots.append(SlotSpeed(number, None, None, f"The save could not be read: {exc}"))
            continue
        state = read_state(data)
        if state is None:
            slots.append(SlotSpeed(number, None, None,
                                   f"{_own_name(path)} is not a Virtual Families 2 save the game can load."))
            continue
        slots.append(SlotSpeed(number, rename_family.save_name(data), state))
    return slots


def _backup_holding(path: Path) -> tuple[Path, Path] | None:
    """(save folder, backup folder) of a save directly in one of a save folder's backups, or in its Long Paths
    folder (vf2_save_backup.long_places); None for any other."""
    backup = path.parent.parent if path.parent.name == save_backup.LONG_PATHS else path.parent
    backups = backup.parent
    if backups.name.casefold() != save_backup.BACKUPS_FOLDER.casefold() \
            or save_backup._parse_backup_name(backup.name) is None:
        return None
    return backups.parent, backup


def _rewrite_backup_save(backup: Path, path: Path, data: bytes, changed: bytes) -> None:
    """Swap ``changed`` in for a backup's family save ``data``, as one step: its file time kept and each of the
    backup's sidecars bound to the save re-keyed to the new bytes. If anything fails, all of them are put back as they
    were and BackupError says so: a file reported as left as it is always is."""
    import vf2_copy_slot as copy_slot       # imported here: vf2_copy_slot imports vf2_rename_family
    name = _own_name(path)                  # a long one in the Long Paths folder: its own name (long_places)
    found = lp.long_path(path).stat()
    times = (found.st_atime_ns, found.st_mtime_ns)
    try:
        sidecars = copy_slot.sidecar_rekeys(backup, _save_number(name), [(data, changed)],
                                            save_backup.long_places(backup))
    except OSError as exc:
        raise save_backup.BackupError(f"{name}: its sidecar files could not be read ({exc}); it was left as it "
                                      "is.") from exc
    written: list[tuple[Path, bytes, tuple[int, int]]] = []
    try:
        written.append((path, data, times))
        save_backup._write_save(path, changed, data)
        save_backup._keep_times(path, times)
        for sidecar, kind, old, new in sidecars:
            kept = lp.long_path(sidecar).stat()
            written.append((sidecar, old, (kept.st_atime_ns, kept.st_mtime_ns)))
            save_backup._write_save(sidecar, new, old)
            if not copy_slot.sidecar_describes(kind, lp.long_path(sidecar).read_bytes(), changed):
                raise save_backup.BackupError(f"{sidecar.name} did not match the changed save.")
            save_backup._keep_times(sidecar, written[-1][2])
    except (OSError, save_backup.BackupError) as exc:
        problems = []
        for where, before, when in reversed(written):
            try:
                if lp.long_path(where).read_bytes() != before:
                    save_backup._swap_in(where, before)
                if lp.long_path(where).read_bytes() != before:
                    problems.append(where.name)
                os.utime(lp.long_path(where), ns=when)
            except OSError:
                problems.append(where.name)
        if problems:
            raise save_backup.BackupError(f"{name}: {exc}; {', '.join(problems)} could not be put back as they "
                                          "were: restore it from another backup.") from exc
        raise save_backup.BackupError(f"{name}: {exc}; it was put back exactly as it was.") from exc


@dataclass
class BackupSpeedOutcome:
    changed: list[tuple[str, str, str]] = field(default_factory=list)   # (file, old speed, new speed)
    already: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)


def set_backup_speed(save_folder: Path, backup: Path, target: str, slot: int | None = None,
                     unix_now: int | None = None) -> BackupSpeedOutcome:
    """The family save of ``slot`` (every family save when None) in one of this folder's backups set to ``target``
    (Paused or Normal) exactly as set_speed sets a save. Only that backup's files change (each through a temporary
    file and a read-back, its file times kept); the live saves never do. The game never reads a backup, so whether
    it is running does not matter. A backup that is not one of this folder's is refused; a file in it that is not a
    save whose speed can be changed is listed and left as it is."""
    if target not in TARGETS:
        raise SpeedError(f"{target!r} is not a speed this tool sets.")
    try:
        ours = {lp.resolve_path(info.path) for info in save_backup.list_backups(save_folder)}
        chosen = lp.resolve_path(backup)
    except OSError as exc:
        raise save_backup.BackupError(f"The backups of {save_folder.name} could not be read ({exc}).") from exc
    if chosen not in ours:
        raise save_backup.BackupError(f"{backup.name} is not one of the backups in "
                                      f"{save_folder / save_backup.BACKUPS_FOLDER}; nothing was changed.")
    saves = [(number, path) for number, path in backup_slot_saves(chosen) if slot is None or number == slot]
    if slot is not None and not saves:
        raise save_backup.BackupError(f"{backup.name} holds no save for Save {slot}; nothing was changed.")
    outcome = BackupSpeedOutcome()
    for _number, path in saves:
        name = _own_name(path)              # each slot save where it is: a long one in the Long Paths folder
        try:
            data = lp.long_path(path).read_bytes()
            state = read_state(data)
            if state is None:
                outcome.skipped.append((name, "not a save whose speed can be read"))
                continue
            if state.label == target:
                outcome.already.append(name)
                continue
            try:
                changed = changed_bytes(data, target, unix_now)
            except SpeedError as exc:
                outcome.skipped.append((name, str(exc)))
                continue
            after = read_state(changed)
            if after is None or after.label != target or not only_speed_fields_differ(data, changed):
                outcome.skipped.append((name, "the new speed did not read back"))
                continue
            _rewrite_backup_save(chosen, path, data, changed)
            outcome.changed.append((name, state.label, target))
        except (OSError, save_backup.BackupError) as exc:
            outcome.skipped.append((name, str(exc)))
    return outcome


def unpaused_backup_saves(save_folder: Path) -> list[Path]:
    """Every family save in the folder's backups that is at Normal, so not paused as the game pauses (backups made
    before the patcher paused its backups, and copies the player made of a backup)."""
    found: list[Path] = []
    for info in save_backup.list_backups(save_folder):
        for _number, path in backup_slot_saves(info.path):
            try:
                if save_backup.pause_save_bytes(lp.long_path(path).read_bytes()) is not None:
                    found.append(path)
            except (OSError, save_backup.BackupError):
                continue
    return found


@dataclass
class PauseOutcome:
    paused: list[Path] = field(default_factory=list)
    already: list[Path] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)


def pause_saves(paths: list[Path], processes: save_backup.ProcessController | None = None) -> PauseOutcome:
    """Set each backed-up save to Paused game speed, exactly as the game's own Pause sets it. Only a family save in
    one of a save folder's backups is changed: any other file (a family's own save included: Set Speed changes
    that, after a backup) is listed and left as it is, as is a save whose game is running (as VV does) or that is
    not at Normal."""
    outcome = PauseOutcome()
    for path in paths:
        path = Path(path)
        held = _backup_holding(path)
        if held is None or not save_backup.is_slot_save(Path(_own_name(path))):
            outcome.skipped.append((path, "not a family's save in a backup (a family's own save is set with "
                                          "Set Speed)"))
            continue
        save_folder, backup = held
        # Not knowing is not "closed": if the running programs cannot be listed, the save is left alone.
        try:
            controller = processes if processes is not None else save_backup.WindowsProcesses()
            running = save_backup.running_games(save_folder, controller)
        except Exception as exc:  # noqa: BLE001 -- any failure to look is a refusal
            outcome.skipped.append((path, f"could not check whether the game is running ({exc})"))
            continue
        if running:
            outcome.skipped.append((path, f"{', '.join(sorted({n for _pid, n in running}))} is running"))
            continue
        try:
            before = lp.long_path(path).read_bytes()
            paused = save_backup.pause_save_bytes(before)
            if paused is None:
                outcome.already.append(path)
                continue
            _rewrite_backup_save(backup, path, before, paused)
            outcome.paused.append(path)
        except (OSError, save_backup.BackupError) as exc:
            outcome.skipped.append((path, str(exc)))
    return outcome
