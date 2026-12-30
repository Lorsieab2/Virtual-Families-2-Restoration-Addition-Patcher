"""Back Up Saves / Restore Saves for Virtual Families 2.

Where the saves are
    Virtual Families 2 saves into Documents\\LDW\\<its exe's name cut at the FIRST dot>, or, for a patched
    copy with its own save folder picked (Custom Save Folder, vf2_save_folder), <that folder>\\LDW\\<the same name>.
    The stock game is "Virtual Families 2"; a patched game is named after the
    modded exe the patcher built ("Virtual Families 2 - Modded B202", ...). An exe
    named "Foo.B202.exe" saves into "Foo", so the exe's name can never be read back
    from the folder: a running game is recognised by cutting each running exe's name
    the same way and comparing it with the folder, never the reverse. Inside
    that folder are the game's per-family save files ("Virtual Families 2<N>.ldw",
    with a "- Copy" beside each), its ldwLog.txt, and the patcher's own
    "Virtual Families 2 Patcher Data" folder (the Children sidecar and any other
    file a patch keeps beside a save). Documents is resolved through the Windows
    Known Folder API, because it may be redirected (to OneDrive, say).

What is copied
    Everything in the save folder except its "Backups" folder, into a new
    "Backups\\YYYY-MM-DD HH-MM-SS" folder inside it (the ones named "Backup
    YYYY-MM-DD HH-MM-SS" by older patchers are listed and restored the same
    way). An existing backup is never written into or replaced, and every copied file is read back and
    checked against the original's size and SHA-256.

Long Paths
    A file whose place in the backup would run past 259 characters (Explorer
    copies nothing that long, and Windows refuses it without long paths
    turned on: a deep save folder's saves or logs) is kept under a short
    name, "<n> <its name, at most 30 letters>", in the backup's "Patcher Long"
    folder, and that folder's "Index.txt" names its place in the save folder (backup_contents, long_places). Listing,
    restoring, a failed restore's roll-back, the backup's game speed and
    details, Delete Player Slot, Revive's backfill and Repair's renames read
    it there, and a restore puts it back at its own place. Ported from the
    Virtual Villagers Fun Patcher (src/vv_save_backup.py LONG_PATHS,
    backup_contents, long_places and copy_save_folder).

Pausing
    If the game that uses the folder is running, every process of it is
    suspended for the copy and always resumed afterwards. If one cannot be
    suspended the backup is refused. The game is never closed.

Game speed Paused in the backup
    Once every file is copied and verified, the backup's copy of each family
    save "Virtual Families 2<1-5>.ldw" at Normal is set to Paused, exactly as
    the game's own Pause sets it (vf2_game_speed), so a restored backup never
    catches up on the real time since it was made. The live saves are never
    changed. A copy already Paused, at another speed or unreadable is kept
    byte for byte; the previous saves <N+20> are not touched. The pause
    changes the copy's bytes, and each Children and Outfits file names the
    hash and size of the save it was written with (b200kids / b200outfits
    take it as their save's only when the loaded save still has them), so
    each of the slot's Children and Outfits files in the backup (N, N+20)
    that described the save before the pause is re-keyed to the paused copy,
    exactly as Copy Player Slot re-keys a copy's; one that described another
    save, or is damaged, is kept byte for byte.

Restore
    A backup is restored (the whole save folder, or one family's save slot) only
    while the game is closed, only after the exact changes were shown and
    confirmed by the player, and only after the current saves were backed up as
    "<date> Before Restore". A backup is never modified by a restore.
    Afterwards each restored slot's Family History log, when it has one, gets a
    "Backup restored" record (note_restore).

Nothing here touches Tk, so the GUI runs it on a worker thread and the tests
drive it with a temp Documents folder and a fake process controller.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import re
import stat
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Iterator, Protocol

import vf2_long_paths as lp
import vf2_save_folder as save_folder_resolver
import vf2_save_layout as layout

GAME_TITLE = "Virtual Families 2"
BACKUPS_FOLDER = "Backups"
ENGINE_LOG = "ldwLog.txt"
HASH_CHUNK = 1024 * 1024
# The reason in a backup's name: one or two words, and nothing that says it is a backup (it is in the Backups folder).
# Short, because every file of the save folder is one folder deeper in it.
BEFORE_RESTORE = "Before Restore"
BEFORE_RENAME = "Before Rename"         # Rename Family makes this backup before it writes the new name
BEFORE_SPEED_CHANGE = "Before Speed"    # Game Speed makes this backup before it writes the new speed
BEFORE_COPY = "Before Copy"             # Copy Player Slot makes this backup before it copies a family
BEFORE_MOVE = "Before Move"             # Move Player Slot (the Copy Player Slot window) backs up before it moves
BEFORE_SKIN_TONES = "Before Tones"      # the Skin Tones window backs up before it writes the new tones
BEFORE_LAST_NAMES = "Before Names"      # the Last Names window backs up before it renames family members
BEFORE_REPAIR = "Before Repair"         # Repair Saves & Logs makes this backup before it repairs anything
BEFORE_SHORT_NAMES = "Before Tidy"      # the move to the short file names (vf2_short_names) makes this one first
INCOMPLETE = " Part"
IN_PROGRESS = " tmp"
DELETING = " Delete"
DELETE_ATTEMPTS = 5
DELETE_RETRY_SECONDS = 0.5

REASONS = (BEFORE_RESTORE, BEFORE_RENAME, BEFORE_SPEED_CHANGE, BEFORE_COPY, BEFORE_MOVE, BEFORE_SKIN_TONES,
           BEFORE_LAST_NAMES, BEFORE_REPAIR, BEFORE_SHORT_NAMES)
_BACKUP_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2})(?: (\d+))?(?: (" + "|".join(REASONS) + r"))?$")
# The names of the backups made before the short names, and the reason each says; they stay as they are.
_OLD_REASONS = {"(before restore)": BEFORE_RESTORE, "(before rename)": BEFORE_RENAME,
                "(before speed change)": BEFORE_SPEED_CHANGE, "(before copy)": BEFORE_COPY, "(before move)": BEFORE_MOVE,
                "(before skin tones)": BEFORE_SKIN_TONES, "(before last names)": BEFORE_LAST_NAMES,
                "(before repair)": BEFORE_REPAIR}
_OLD_BACKUP_NAME = re.compile(r"^Backup (\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2})(?: \((\d+)\))?(?: ("
                              + "|".join(re.escape(old) for old in _OLD_REASONS) + r"))?$")
# The game's save files are exactly "Virtual Families 2" + N + ".ldw" (one space, N without leading zeros):
# 0 is the shared settings, 1-5 are families, N + 20 is the previous save of slot N (made for 1-5 only).
# The patcher's sidecar is that file's name + ".dat" under "<Patcher Data>\\Children".  Any other name
# (a player's own "Virtual Families221.ldw", "... - Copy.ldw", ...) is unknown and only a whole-folder
# restore touches it.
_SAVE_NAME = re.compile(r"^Virtual Families 2(0|[1-9]\d*)\.ldw$", re.I)
_SIDECAR_NAME = re.compile(r"^Virtual Families 2(0|[1-9]\d*)\.ldw\.dat$", re.I)
_NAMES_NAME = re.compile(r"^Virtual Families 2([1-5])\.ldw\.txt$", re.I)    # vf2_names.names_path
# b200kids / b200outfits / b200skin / b200slots / b200layers SidecarPath, vf2_revive, b200upgrades DoublersPath, and b200time's Time Skip file
# (b200time_time.inc SkipFilePath: the same name in its own folder)
SIDECAR_FOLDERS = ("children", "outfits", "revive", "skin tones", "item slots", "furniture layers", "time skip",
                   "doublers")
PATCHER_FOLDER = "Virtual Families 2 Patcher"   # its "Save <N>" folders: each slot's logs and Family Tree files
SHARED_FILES = ("wc.dat",)      # beside ldwLog.txt, shared by every family


class BackupError(Exception):
    """A backup or restore that could not be done, with a reason a player can read."""


class PauseRefused(BackupError):
    """The game is running and could not be paused, so nothing was copied."""


class RestoreRefused(BackupError):
    """A restore that was not started, with the reason; nothing was changed."""


# ---------------------------------------------------------------------------
# Documents and the save folders
# ---------------------------------------------------------------------------


def documents_folder() -> Path | None:
    """The Documents folder as Windows resolves it (follows redirection), or None: the Custom Save Folder resolver's
    (vf2_save_folder.documents_folder), the one place every tool asks."""
    return save_folder_resolver.documents_folder()


def is_patcher_save_folder(name: str) -> bool:
    """Whether ``name`` is the save folder of a game the patcher built ("Virtual Families 2 - Modded...")."""
    return name.casefold().startswith(f"{GAME_TITLE} - Modded".casefold())


def find_save_folders(documents: Path | None) -> list[Path]:
    """Every <Documents or a picked save root>\\LDW\\Virtual Families 2... folder, the patcher's own ("- Modded") first.

    The game names its save folder after its exe, so the stock "Virtual Families 2", every
    "Virtual Families 2 - Modded ..." build and any copy the player made are listed.  "Virtual Families"
    (the first game) is never listed.  Documents' LDW is scanned, then the LDW of every save root the player picked
    for a copy (Custom Save Folder, vf2_save_folder.ldw_folders); LDW\\Save Folder Backups (the older copies a switch
    of folders kept) is never a save folder.
    """
    title = GAME_TITLE.casefold()
    found: list[Path] = []
    for ldw in save_folder_resolver.ldw_folders(documents):
        try:
            entries = list(lp.iterdir(ldw)) if lp.long_path(ldw).is_dir() else []
        except OSError:          # a picked folder on a drive that is not there now
            entries = []
        found.extend(
            entry for entry in entries
            if lp.long_path(entry).is_dir() and not save_folder_resolver.is_backup_folder(entry)
            and (entry.name.casefold() == title or entry.name.casefold().startswith(title + " "))
        )

    def order(path: Path) -> tuple[int, str, str]:
        return (0 if is_patcher_save_folder(path.name) else 1, path.name.casefold(), str(path).casefold())

    return sorted(found, key=order)

def exe_save_folder_name(exe_name: str) -> str:
    """The LDW folder an exe saves into: its name cut at the first dot (vf2_save_folder.exe_stem)."""
    return save_folder_resolver.exe_stem(exe_name)


def running_games(save_folder: Path, processes: "ProcessController") -> list[tuple[int, str]]:
    """(pid, exe name) of every running process that saves into ``save_folder`` (no exe name is guessed)."""
    return list(processes.find_game(save_folder.name))


# ---------------------------------------------------------------------------
# What is copied
# ---------------------------------------------------------------------------

def files_to_back_up(save_folder: Path, links: list[Path] | None = None) -> list[Path]:
    """Every file under ``save_folder`` except those in its Backups folder, relative and sorted. A link inside the
    save folder (a junction or a symbolic link, to a folder or a file: vf2_long_paths.is_link) is not entered and not
    listed, so a link can never pull an unrelated tree -- or the save folder itself -- into the copy; each one is
    added to ``links`` (when given) for the caller's log."""
    files: list[Path] = []

    def walk(folder: Path, relative: Path) -> None:
        for entry in sorted(lp.iterdir(folder), key=lambda item: item.name.casefold()):
            if relative == Path() and entry.name.casefold() == BACKUPS_FOLDER.casefold():
                continue
            if lp.is_link(entry):
                if links is not None:
                    links.append(entry)
            elif lp.long_path(entry).is_dir():
                walk(entry, relative / entry.name)
            elif lp.long_path(entry).is_file():
                files.append(relative / entry.name)

    walk(save_folder, Path())
    return files


# ---------------------------------------------------------------------------
# The copy
# ---------------------------------------------------------------------------


@dataclass
class CopiedFile:
    relative: Path
    size: int
    sha256: str
    times: tuple[int, int] | None = None


@dataclass
class BackupResult:
    save_folder: Path
    backup_folder: Path
    files: list[CopiedFile] = field(default_factory=list)
    paused: int = 0
    resume_problems: list[str] = field(default_factory=list)
    paused_slots: list[str] = field(default_factory=list)   # slot saves whose copy was set to Paused
    # ... and each one's bytes as they were (the original's), so a failed restore puts them back
    # exactly: pausing changes the game clock too, which no speed write could undo. The Children and
    # Outfits files re-keyed to a paused copy are in it too, as they were.
    unpaused_bytes: dict[Path, bytes] = field(default_factory=dict)
    rematched_sidecars: list[Path] = field(default_factory=list)   # re-keyed to a paused copy
    # Slot saves whose copy was not set to Paused (another speed, or not a save Game Speed can read): kept as they were.
    not_paused: list[tuple[str, str]] = field(default_factory=list)
    links: list[Path] = field(default_factory=list)   # links in the save folder: skipped, never followed or copied

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def total_bytes(self) -> int:
        return sum(item.size for item in self.files)


def backup_folder_name(now: datetime) -> str:
    return now.strftime("%Y-%m-%d %H-%M-%S")


def _backup_names(now: datetime, suffix: str) -> Iterator[str]:
    base = backup_folder_name(now)
    for attempt in range(1, 1000):
        name = base if attempt == 1 else f"{base} {attempt}"
        yield f"{name} {suffix}" if suffix else name


def _new_backup_folder(save_folder: Path, now: datetime, suffix: str = "") -> Path:
    """Create a new, empty "... tmp" folder; it is renamed only once every file is verified."""
    backups = save_folder / BACKUPS_FOLDER
    lp.long_path(backups).mkdir(exist_ok=True)
    for name in _backup_names(now, suffix):
        if lp.long_path(backups / name).exists():
            continue
        candidate = backups / (name + IN_PROGRESS)
        try:
            lp.long_path(candidate).mkdir()
        except FileExistsError:
            continue
        return candidate
    raise BackupError(f"Too many backups named {backup_folder_name(now)} in {backups}.")


def _finish_backup(staging: Path, now: datetime, suffix: str) -> Path:
    for name in _backup_names(now, suffix):
        final = staging.with_name(name)
        if lp.long_path(final).exists():
            continue
        for attempt in range(DELETE_ATTEMPTS):
            try:
                lp.long_path(staging).rename(lp.long_path(final))
                return final
            except FileExistsError:
                break
            except PermissionError:
                if attempt == DELETE_ATTEMPTS - 1:
                    raise
                time.sleep(DELETE_RETRY_SECONDS)
    raise BackupError(f"No free name for the backup in {staging.parent}.")


def _set_aside(staging: Path, label: str) -> Path:
    base = staging.name.removesuffix(IN_PROGRESS) + label
    for attempt in range(1, 100):
        target = staging.with_name(base if attempt == 1 else f"{base} {attempt}")
        if lp.long_path(target).exists():
            continue
        try:
            lp.long_path(staging).rename(lp.long_path(target))
        except OSError:
            continue
        return target
    return staging


def _hash_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with lp.long_path(path).open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _keep_times(path: Path, times: tuple[int, int]) -> None:
    """Give a copy the access and modification time of its original (a failure fails the copy)."""
    try:
        os.utime(lp.long_path(path), ns=times)
        kept = os.stat(lp.long_path(path)).st_mtime_ns
    except OSError as exc:
        raise BackupError(f"The time of {path.name} could not be kept ({exc}).") from exc
    if abs(kept - times[1]) > 2_000_000_000:
        raise BackupError(f"The time of {path.name} could not be kept (it reads back as another time).")


def _copy_one(source: Path, destination: Path) -> CopiedFile:
    """Copy one file, never over an existing one, and verify it by size and hash."""
    lp.long_path(destination.parent).mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    original = lp.long_path(source).stat()
    with lp.long_path(source).open("rb") as reader, lp.long_path(destination).open("xb") as writer:
        while True:
            chunk = reader.read(HASH_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
            writer.write(chunk)
    expected = digest.hexdigest()
    copied_size, copied_hash = _hash_file(destination)
    if copied_size != size or copied_hash != expected:
        raise BackupError(f"The copy of {source.name} does not match the original ({copied_size} of {size} bytes).")
    source_size, source_hash = _hash_file(source)
    if source_size != size or source_hash != expected:
        raise BackupError(f"{source.name} changed while it was being copied.")
    times = (original.st_atime_ns, original.st_mtime_ns)
    _keep_times(destination, times)
    return CopiedFile(Path(), size, expected, times)


# A backup's long files: ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py LONG_PATHS,
# LONG_PATHS_INDEX, _long_path_name, backup_contents and long_places). A backup made before the short names has the
# second folder and index names; both are read.
LONG_PATHS = "Patcher Long"
LONG_PATHS_INDEX = "Index.txt"
OLD_LONG_PATHS, OLD_LONG_PATHS_INDEX = "Long Paths (Fun Patcher)", "Long Paths Index.txt"
_LONG_FOLDERS = ((OLD_LONG_PATHS, OLD_LONG_PATHS_INDEX), (LONG_PATHS, LONG_PATHS_INDEX))


def in_long_paths(path: Path) -> bool:
    """Whether ``path`` is a file in a backup's Long Paths folder."""
    return path.parent.name in (LONG_PATHS, OLD_LONG_PATHS)


def _long_path_name(number: int, name: str) -> str:
    """A long file's short name in a backup's Long Paths folder: "<n> <its name, at most 30 letters>"."""
    short = re.sub(r"^Virtual Families(?: 2| -) ", "", name)
    return f"{number} {short[:30].rstrip(' .')}"


def backup_contents(backup: Path, links: list[Path] | None = None) -> dict[Path, Path]:
    """Every file a backup holds: its place in the save folder -> where it is in the backup (a file kept
    under a short name in the backup's Long Paths folder, at its own place). Nothing behind a link (a junction or
    a symbolic link) is listed; each link met is added to ``links`` when given."""
    root = Path(backup)
    out = {p: root / p for p in files_to_back_up(root, links) if not (p.parts and p.parts[0] in (LONG_PATHS, OLD_LONG_PATHS))}
    out.update(long_places(root, links))
    return out


def long_places(backup: Path, links: list[Path] | None = None) -> dict[Path, Path]:
    """Only the files a backup keeps under a short name in its Long Paths folder (its index read, the backup
    never listed): their place in the save folder -> where they are.  Every other file is at its own place.

    A line is used only when both its halves are ones copy_save_folder writes: the stored name one plain name
    in the Long Paths folder (_stored_name), and the place one inside the save folder and outside the
    patcher's own folders (_own_place).  Any other line -- a damaged or hand-edited index -- is passed by like
    a line with no tab, so a restore never writes anywhere it names.

    A Long Paths folder, or a file in it, that is a link (a junction or a symbolic link) is never read: nothing
    of the place it names is restored or deleted (each link met is added to ``links`` when given)."""
    out: dict[Path, Path] = {}
    for folder, index in _LONG_FOLDERS:
        out.update(_long_places_in(Path(backup) / folder, index, links))
    return out


def _long_places_in(folder: Path, index: str, links: list[Path] | None) -> dict[Path, Path]:
    out: dict[Path, Path] = {}
    if lp.is_link(folder):
        if links is not None and folder not in links:
            links.append(folder)
        return out
    try:
        text = lp.long_path(folder / index).read_bytes().decode("utf-8", "replace")
    except FileNotFoundError:
        return out
    for line in text.splitlines():
        stored, tab, relative = line.partition("\t")
        place = _own_place(relative)
        if not tab or place is None or not _stored_name(stored):
            continue
        at = folder / stored
        if lp.long_path(at).is_file():
            if lp.is_link(at):
                if links is not None and at not in links:
                    links.append(at)
                continue
            out[place] = at
    return out


# The patcher's own folders at the top of a save folder.  No long file's place is ever in one: files_to_back_up
# never lists the Backups folder, and only a backup has a Long Paths folder.
_OWN_FOLDERS = frozenset(name.casefold() for name in (BACKUPS_FOLDER, LONG_PATHS, OLD_LONG_PATHS))


def _own_place(place: str) -> Path | None:
    """A long file's place in the save folder as a Long Paths index line names it, or None when it is not one
    a restore may write: empty; absolute, rooted, on a drive or a network share ("C:\\...", "\\...",
    "\\\\server\\share\\..."); with a ":" (a drive, or another stream of a file) or a NUL; with an empty, "."
    or ".." part, or a part ending in a dot or a space (Windows drops those, so "Backups." is Backups); or
    in the Backups or Long Paths folder, compared without case as Windows compares names."""
    if not place or "\0" in place or ":" in place or place[0] in "\\/":
        return None
    windows = PureWindowsPath(place)
    if windows.drive or windows.root or windows.anchor:
        return None
    parts = re.split(r"[\\/]", place)
    if any(part in ("", ".", "..") or part != part.rstrip(" .") for part in parts):
        return None
    if parts[0].casefold() in _OWN_FOLDERS:
        return None
    return Path(*parts)


def _stored_name(stored: str) -> bool:
    """Is ``stored`` a name copy_save_folder gives a file in the Long Paths folder: one name in that folder,
    never a path, a drive ("D:name") or another stream of a file ("name:stream")?"""
    return bool(stored) and stored not in (".", "..") and not any(c in stored for c in "\\/:\0")


def _inside(save_folder: Path, target: Path) -> bool:
    """Does ``target`` -- its ".." parts taken out and any link or junction on its way followed -- stay inside
    ``save_folder``, and outside its Backups folder?  Compared as Windows compares paths (without case)."""
    def resolved(path: Path) -> Path:
        return Path(os.path.normcase(lp.plain_path(os.path.realpath(lp.long_path(path)))))    # any length
    try:
        folder = resolved(save_folder)
        place = resolved(target)
    except (OSError, ValueError):
        return False
    backups = folder / os.path.normcase(BACKUPS_FOLDER)
    return place != folder and place.is_relative_to(folder) and not place.is_relative_to(backups)


def copy_save_folder(save_folder: Path, now: datetime | None = None, suffix: str = "") -> BackupResult:
    """Copy the save folder into a new Backups\\<date> folder inside it.

    On any failure the partial backup is renamed "... Part" (never deleted and never left looking
    like a good backup) and BackupError is raised.
    """
    if not lp.long_path(save_folder).is_dir():
        raise BackupError(f"The save folder does not exist: {save_folder}")
    links: list[Path] = []
    relatives = files_to_back_up(save_folder, links)
    if not relatives:
        raise BackupError(f"There is nothing to back up in {save_folder}.")
    when = now or datetime.now()
    staging = _new_backup_folder(save_folder, when, suffix)
    result = BackupResult(save_folder, staging, links=links)
    try:
        long_names: list[tuple[str, Path]] = []
        stored_at: dict[Path, Path] = {}     # each file's place in the backup (backup_contents)
        for relative in relatives:
            target = staging / relative
            if lp.too_long(target):
                # A file whose place in the backup would run past 259 characters (a deep save folder): kept under a
                # short name in the backup's Long Paths folder, its place named in that folder's index, and
                # restored to its own place.
                stored = _long_path_name(len(long_names) + 1, relative.name)
                long_names.append((stored, relative))
                target = staging / LONG_PATHS / stored
            copied = _copy_one(save_folder / relative, target)
            copied.relative = relative
            stored_at[relative] = target
            result.files.append(copied)
        if long_names:
            lp.long_path(staging / LONG_PATHS / LONG_PATHS_INDEX).write_bytes(
                "".join(f"{stored}\t{relative}\r\n" for stored, relative in long_names).encode("utf-8"))
        # Every file is copied and verified; now the copy of each family save is set to Paused (the live
        # save folder is never written), where it is: a slot save of a save folder deep enough is in the Long
        # Paths folder too.
        paused_saves: list[tuple[Path, bytes, bytes]] = []
        for copied in result.files:
            if not is_slot_save(copied.relative):
                continue
            place = stored_at[copied.relative]
            original = lp.long_path(place).read_bytes()
            try:
                paused = pause_save_bytes(original)
            except NotPaused as exc:
                result.not_paused.append((copied.relative.name, str(exc)))
                continue
            if paused is None:
                continue                 # already paused
            _write_save(place, paused, original)
            copied.size, copied.sha256 = _hash_file(place)
            result.paused_slots.append(copied.relative.name)
            result.unpaused_bytes[copied.relative] = original
            if copied.times is not None:
                _keep_times(place, copied.times)   # the pause rewrote it
            paused_saves.append((copied.relative, original, paused))
        _rekey_sidecars(staging, result, paused_saves, stored_at)
        result.backup_folder = _finish_backup(staging, when, suffix)
    except (OSError, BackupError) as exc:
        where = _set_aside(staging, INCOMPLETE)
        reason = exc if isinstance(exc, BackupError) else f"{type(exc).__name__}: {exc}"
        raise BackupError(
            f"The backup could not be completed ({reason}). The partial copy was kept as {where} "
            "and is NOT a usable backup."
        ) from exc
    return result


# ---------------------------------------------------------------------------
# The backup's family saves are set to Paused
# ---------------------------------------------------------------------------
#
# Ported from the Virtual Villagers Fun Patcher (src/vv_save_backup.py, copy_save_folder and
# pause_save_copy): a paused family does not age or catch up while the game is closed, so the backup's
# copy of each slot save is set to Paused. Restoring an old backup then never fast-forwards the family
# through the real time since it was saved. Only the copy changes, never the live save. The pause is
# Game Speed's own (vf2_game_speed.changed_bytes), which writes exactly what the game's Pause writes.
# Only a family at Normal is paused; a save already Paused, at any other speed, or not a save Game Speed
# can read is left byte for byte as it is. The previous saves "Virtual Families 2<N+20>.ldw" are left
# as they are too: VV pauses only a slot's own save, never the game's older copies, and the game never
# loads an N+20 file (vf2_game_speed).


def _rekey_sidecars(staging: Path, result: BackupResult, paused_saves: list[tuple[Path, bytes, bytes]],
                    stored_at: dict[Path, Path] | None = None) -> None:
    """Each Children and Outfits file in the backup that described a save before its pause, re-keyed to the
    paused copy (vf2_copy_slot.sidecar_rekeys), read back and checked (where it is: a long one in the backup's
    Long Paths folder, ``stored_at``)."""
    import vf2_copy_slot as copy_slot       # imported here: vf2_copy_slot imports this module

    by_path = {copied.relative: copied for copied in result.files}
    places = dict(stored_at or {})
    own = {stored: relative for relative, stored in places.items()}
    for relative, original, paused in paused_saves:
        match = _SAVE_NAME.match(relative.name)
        if match is None:
            continue
        for path, kind, old, new in copy_slot.sidecar_rekeys(staging, int(match.group(1)), [(original, paused)],
                                                             places):
            sidecar = own.get(path) or path.relative_to(staging)
            _write_save(path, new, old)
            if not copy_slot.sidecar_describes(kind, lp.long_path(path).read_bytes(), paused):
                raise BackupError(f"The backup's {path.name} did not match the paused copy of {relative.name}.")
            result.unpaused_bytes[sidecar] = old
            result.rematched_sidecars.append(sidecar)
            copied = by_path.get(sidecar)
            if copied is not None:
                copied.size, copied.sha256 = _hash_file(path)
                if copied.times is not None:
                    _keep_times(path, copied.times)


class NotPaused(BackupError):
    """A slot save whose backup copy is left as it is, with the reason a player can read."""


def is_slot_save(relative: Path) -> bool:
    """A family's own save, "Virtual Families 2<1-5>.ldw", at the top of the save folder (the previous
    saves <N+20> and the settings file <0> are not)."""
    match = _SAVE_NAME.match(relative.name)
    return len(relative.parts) == 1 and match is not None and 1 <= int(match.group(1)) <= 5


def pause_save_bytes(data: bytes) -> bytes | None:
    """The save set to Paused exactly as the game's own Pause leaves it, or None when it already is.
    NotPaused when it is not a save Game Speed can read, or is at a speed other than Normal."""
    import vf2_game_speed as game_speed     # imported here: vf2_game_speed imports this module

    state = game_speed.read_state(data)
    if state is None:
        raise NotPaused("not a Virtual Families 2 save whose speed can be read")
    if state.kind == "paused":
        return None
    if state.kind != "normal":
        raise NotPaused(f"its speed is {state.label}; only a family at Normal is paused")
    try:
        paused = game_speed.changed_bytes(data, game_speed.PAUSED)
    except game_speed.SpeedError as exc:
        raise NotPaused(str(exc)) from exc
    after = game_speed.read_state(paused)
    if after is None or after.kind != "paused" or not game_speed.only_speed_fields_differ(data, paused):
        raise BackupError("The paused copy of a family save did not read back as Paused.")
    return paused


def _swap_in(path: Path, data: bytes) -> None:
    """``data`` swapped in through a temporary file of its own, a new name created exclusively."""
    temporary = lp.temporary_beside(path)
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lp.long_path(temporary), lp.long_path(path))
    finally:
        if lp.long_path(temporary).exists():
            lp.long_path(temporary).unlink()


def _write_save(path: Path, data: bytes, original: bytes) -> None:
    """Swap ``data`` in and read it back. If it does not read back as written, the original is put back
    the same way before the error is raised: a save is never left changed and reported unchanged."""
    _swap_in(path, data)
    try:
        ok = lp.long_path(path).read_bytes() == data
    except OSError:
        ok = False
    if ok:
        return
    try:
        _swap_in(path, original)
        back = lp.long_path(path).read_bytes() == original
    except OSError:
        back = False
    if not back:
        raise BackupError(f"{path.name} did not read back as written, and could not be put back as it "
                          "was: restore it from a backup.")
    raise BackupError(f"{path.name} did not read back as written; it was put back as it was.")


# ---------------------------------------------------------------------------
# Pausing the game
# ---------------------------------------------------------------------------


class ProcessController(Protocol):
    def find_game(self, save_folder_name: str) -> list[tuple[int, str]]: ...
    def suspend(self, pid: int, exe_name: str) -> object: ...
    def resume(self, handle: object) -> None: ...


class WindowsProcesses:
    """Find, suspend and resume game processes with the Windows API."""

    PROCESS_SUSPEND_RESUME = 0x0800
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TH32CS_SNAPPROCESS = 0x00000002
    ERROR_NO_MORE_FILES = 18

    def __init__(self) -> None:
        from ctypes import wintypes

        self._wintypes = wintypes
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._ntdll = ctypes.WinDLL("ntdll")
        k = self._kernel32
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
        ]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        for name in ("NtSuspendProcess", "NtResumeProcess"):
            function = getattr(self._ntdll, name)
            function.argtypes = [wintypes.HANDLE]
            function.restype = ctypes.c_long

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        self._entry_type = PROCESSENTRY32W
        k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32FirstW.restype = wintypes.BOOL
        k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32NextW.restype = wintypes.BOOL

    def find_game(self, save_folder_name: str) -> list[tuple[int, str]]:
        """(pid, exe name) of every running exe whose name cut at its first dot is ``save_folder_name``."""
        k = self._kernel32
        snapshot = k.CreateToolhelp32Snapshot(self.TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == self._wintypes.HANDLE(-1).value:
            raise BackupError(
                "Could not list the running programs to check whether the game is running "
                f"(error {ctypes.get_last_error()})."
            )
        pids: list[tuple[int, str]] = []
        try:
            entry = self._entry_type()
            entry.dwSize = ctypes.sizeof(entry)
            more = k.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                name = entry.szExeFile
                if name.casefold().endswith(".exe") and exe_save_folder_name(name).casefold() == save_folder_name.casefold():
                    pids.append((int(entry.th32ProcessID), name))
                more = k.Process32NextW(snapshot, ctypes.byref(entry))
            error = ctypes.get_last_error()
            if error != self.ERROR_NO_MORE_FILES:
                raise BackupError(
                    "Could not read the whole list of running programs to check whether the game "
                    f"is running (error {error})."
                )
        finally:
            k.CloseHandle(snapshot)
        return pids

    def suspend(self, pid: int, exe_name: str) -> object:
        k = self._kernel32
        handle = k.OpenProcess(self.PROCESS_SUSPEND_RESUME | self.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            error = ctypes.get_last_error()
            reason = "access was denied" if error == 5 else f"Windows error {error}"
            raise PauseRefused(f"{exe_name} (process {pid}) is running but could not be paused: {reason}.")
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            length = self._wintypes.DWORD(len(buffer))
            if not k.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
                raise PauseRefused(
                    f"{exe_name} (process {pid}) could not be checked before pausing "
                    f"(Windows error {ctypes.get_last_error()})."
                )
            if Path(buffer.value).name.casefold() != exe_name.casefold():
                raise PauseRefused(f"Process {pid} is no longer {exe_name}; try the backup again.")
            status = self._ntdll.NtSuspendProcess(handle)
            if status != 0:
                raise PauseRefused(
                    f"{exe_name} (process {pid}) is running but could not be paused "
                    f"(status 0x{status & 0xFFFFFFFF:08X})."
                )
        except BaseException:
            k.CloseHandle(handle)
            raise
        return handle

    def resume(self, handle: object) -> None:
        try:
            status = self._ntdll.NtResumeProcess(handle)
            if status != 0:
                raise BackupError(
                    f"The game could not be resumed (status 0x{status & 0xFFFFFFFF:08X}). "
                    "Close it from Task Manager if it stays frozen."
                )
        finally:
            self._kernel32.CloseHandle(handle)


@dataclass
class Pause:
    count: int = 0
    problems: list[str] = field(default_factory=list)


@contextmanager
def paused_game(save_folder: Path, processes: ProcessController) -> Iterator[Pause]:
    """Suspend every running process that saves into ``save_folder``; always resume them."""
    pause = Pause()
    paused: list[object] = []
    failure: BaseException | None = None
    try:
        for pid, exe_name in running_games(save_folder, processes):
            paused.append(processes.suspend(pid, exe_name))
        pause.count = len(paused)
        yield pause
    except BaseException as exc:
        failure = exc
        raise
    finally:
        errors: list[str] = []
        for handle in reversed(paused):
            try:
                processes.resume(handle)
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            if failure is not None:
                failure.add_note("The game could not be resumed: " + "; ".join(errors))
            else:
                pause.problems.extend(errors)


def back_up_save_folder(
    save_folder: Path, processes: ProcessController | None = None, now: datetime | None = None
) -> BackupResult:
    """Pause the game that uses ``save_folder`` (if running), copy, resume."""
    controller = processes if processes is not None else WindowsProcesses()
    with paused_game(save_folder, controller) as pause:
        result = copy_save_folder(save_folder, now)
    result.paused = pause.count
    result.resume_problems = list(pause.problems)
    return result


def running_game_count(save_folder: Path, processes: ProcessController | None = None) -> int:
    """How many processes of the game that saves here are running (0 if none or unknown)."""
    try:
        controller = processes if processes is not None else WindowsProcesses()
        return len(running_games(save_folder, controller))
    except (OSError, BackupError, AttributeError):
        return 0


def describe_size(size: int) -> str:
    if size < 1024:
        return f"{size} bytes"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


# ---------------------------------------------------------------------------
# Listing backups
# ---------------------------------------------------------------------------


@dataclass
class BackupInfo:
    path: Path
    when: datetime
    before_restore: bool
    file_count: int
    size: int
    slots: list[int]
    before_rename: bool = False
    before_speed_change: bool = False
    before_copy: bool = False
    before_move: bool = False
    before_skin_tones: bool = False
    before_last_names: bool = False
    before_repair: bool = False
    before_short_names: bool = False

    @property
    def label(self) -> str:
        """The date and time, and why it was made: "2026-12-03 14:03:09 (before restore)"."""
        text = self.when.strftime("%Y-%m-%d %H:%M:%S")
        if self.before_restore:
            text += " (before restore)"
        elif self.before_rename:
            text += " (before rename)"
        elif self.before_speed_change:
            text += " (before speed change)"
        elif self.before_copy:
            text += " (before copy)"
        elif self.before_move:
            text += " (before move)"
        elif self.before_skin_tones:
            text += " (before skin tones)"
        elif self.before_last_names:
            text += " (before last names)"
        elif self.before_repair:
            text += " (before repair)"
        elif self.before_short_names:
            text += " (before moving files)"
        return text


def _parse_backup_name(name: str) -> tuple[datetime, int, str] | None:
    match = _BACKUP_NAME.match(name) or _OLD_BACKUP_NAME.match(name)
    if not match:
        return None
    try:
        when = datetime.strptime(match.group(1), "%Y-%m-%d %H-%M-%S")
    except ValueError:
        return None
    label = match.group(3) or ""
    return when, int(match.group(2) or 1), _OLD_REASONS.get(label, label)


def is_backup_folder(path: Path) -> bool:
    """Whether ``path`` is named as a backup in a save folder's Backups folder (names only, nothing is read)."""
    path = Path(path)
    return path.parent.name.casefold() == BACKUPS_FOLDER.casefold() and _parse_backup_name(path.name) is not None


def file_slot(relative: Path) -> int | str | None:
    """The family slot (1-5) a file belongs to; "engine log", "settings" or "shared" for shared files; else None.

    A slot file is exactly "Virtual Families 2<N>.ldw" at the top of the save folder (N + 20 is the
    previous save of slot N, for slots 1-5 only); the patcher's sidecars are that name + ".dat" in
    "<Patcher Data>\\Children" and "<Patcher Data>\\Outfits" (N + 20's are slot N's too); the whole names of
    long names are that name + ".txt" in "<Patcher Data>\\Names" (src/vf2_names.py); and everything in
    "Virtual Families 2 Patcher\\Save <N>" (the Family History log, the Family Tree files, and the files of those
    kinds a player moved into its "Data" folder, src/vf2_save_layout.py) is slot N's.  Slot 0
    ("settings"), ldwLog.txt ("engine log") and wc.dat ("shared") belong to no family, and every other name is
    unknown (None): only a whole-folder restore touches those.
    """
    relative = layout.key(relative)                 # by its long name, whatever layout it is in
    parts = relative.parts
    if len(parts) == 1 and relative.name.casefold() == ENGINE_LOG.casefold():
        return "engine log"
    if len(parts) == 1 and relative.name.casefold() in SHARED_FILES:
        return "shared"
    match = None
    if len(parts) == 1:
        match = _SAVE_NAME.match(relative.name)
    elif len(parts) == 3 and layout.is_older_layout(relative) and (layout.data_kind(relative) or "").casefold() \
            in SIDECAR_FOLDERS:
        match = _SIDECAR_NAME.match(relative.name)
    elif len(parts) == 3 and layout.is_older_layout(relative) and (layout.data_kind(relative) or "") == "Names":
        match = _NAMES_NAME.match(relative.name)
    elif len(parts) >= 3 and parts[0].casefold() == PATCHER_FOLDER.casefold():
        folder = re.fullmatch(r"Save ([1-5])", parts[1], re.I)
        return int(folder.group(1)) if folder else None
    if match:
        number = int(match.group(1))
        if 21 <= number <= 25:      # the game keeps the previous save of slot N (and its sidecars) at N + 20
            number -= 20
        if 1 <= number <= 5:
            return number
        if number == 0:
            return "settings"       # slot 0: the game's shared settings file, no family's
    return None


def slots_in(files: list[Path]) -> list[int]:
    return sorted({slot for slot in (file_slot(f) for f in files) if isinstance(slot, int)})


def list_backups(save_folder: Path) -> list[BackupInfo]:
    """The usable backups in ``save_folder``\\Backups, newest first (a copy that stopped part-way, "... Part", is never offered)."""
    backups = save_folder / BACKUPS_FOLDER
    if not lp.long_path(backups).is_dir():
        return []
    found: list[tuple[datetime, int, BackupInfo]] = []
    for entry in lp.iterdir(backups):
        parsed = _parse_backup_name(entry.name)
        if parsed is None or not lp.long_path(entry).is_dir() or lp.is_link(entry):
            continue
        when, sequence, label = parsed
        contents = backup_contents(entry)       # a long file kept under a short name: at its own place
        files = list(contents)
        size = sum(lp.long_path(path).stat().st_size for path in contents.values())
        found.append((when, sequence, BackupInfo(entry, when, label == BEFORE_RESTORE, len(files), size, slots_in(files),
                                                     label == BEFORE_RENAME, label == BEFORE_SPEED_CHANGE,
                                                     label == BEFORE_COPY, label == BEFORE_MOVE,
                                                     label == BEFORE_SKIN_TONES,
                                                     before_last_names=label == BEFORE_LAST_NAMES,
                                                     before_repair=label == BEFORE_REPAIR,
                                                     before_short_names=label == BEFORE_SHORT_NAMES)))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [info for _when, _sequence, info in found]


# ---------------------------------------------------------------------------
# Restore
# ---------------------------------------------------------------------------


@dataclass
class RestorePlan:
    save_folder: Path
    backup: Path
    slot: int | None
    replace: list[Path] = field(default_factory=list)
    add: list[Path] = field(default_factory=list)
    remove: list[Path] = field(default_factory=list)
    unchanged: list[Path] = field(default_factory=list)
    sources: dict[Path, Path] = field(default_factory=dict)   # each file's place in the backup (backup_contents)
    # Links in the backup or the save folder (never followed), and a link in the save folder in the way of a file of
    # the backup (the restore is refused: the file would be written into the place the link names).
    links: list[Path] = field(default_factory=list)
    # What a file of ``replace`` or ``add`` gets when that is neither the backup's bytes nor the file's own: one family's
    # part of a file that every family shares (_plan_mail).
    made: dict[Path, bytes] = field(default_factory=dict)

    @property
    def changes(self) -> int:
        return len(self.replace) + len(self.add) + len(self.remove)


def _same_file(a: Path, b: Path) -> bool:
    try:
        return _hash_file(a) == _hash_file(b)
    except OSError:
        return False


RESTORED = "Backup restored"     # the Family History record a restore adds (note_restore)
_RESTORED_RECORDS = re.compile(rb"(?:\[[^\]\r\n]*\] Backup restored \d+\r\n(?:  [^\r\n]*\r\n)*\r\n)+")


def _is_family_history(relative: Path) -> bool:
    parts = [p.casefold() for p in layout.key(relative).parts]              # by its long name, whatever layout it is in
    return (len(parts) == 5 and parts[0] == PATCHER_FOLDER.casefold() and re.fullmatch(r"save [1-5]", parts[1])
            is not None and parts[2:4] == ["logs", "family history"]
            and re.fullmatch(r"family history \d+\.txt", parts[4]) is not None)


def _only_restores_added(current: Path, backup: Path) -> bool:
    """A Family History file that is the backup's own followed only by "Backup restored" records: a restore of this
    backup (or another) added them after the backup's last record, so it still matches the backup."""
    try:
        now, then = lp.long_path(current).read_bytes(), lp.long_path(backup).read_bytes()
    except OSError:
        return False
    if len(now) <= len(then) or not now.startswith(then):
        return False
    rest = now[len(then):]
    if then and not then.endswith(b"\n"):
        if not rest.startswith(b"\r\n"):
            return False
        rest = rest[2:]
    return _RESTORED_RECORDS.fullmatch(rest) is not None


def _require_backup_of(save_folder: Path, backup: Path) -> None:
    backups = lp.resolve_path(save_folder / BACKUPS_FOLDER)
    if (
        lp.resolve_path(backup).parent != backups
        or _parse_backup_name(backup.name) is None
        or not lp.long_path(backup).is_dir()
        or lp.is_link(backup)
    ):
        raise RestoreRefused(f"{backup} is not one of this save folder's backups.")


def plan_restore(save_folder: Path, backup: Path, slot: int | None = None) -> RestorePlan:
    """Work out exactly which files a restore replaces, adds and removes.

    Whole folder: the save folder becomes the backup; every file in it is restored and every other file
    (outside Backups, and except the engine's ldwLog.txt, which is no part of a save) is removed.
    One slot: only that family's files (its save and previous save, their Children and Outfits files, and its
    "Virtual Families 2 Patcher\\Save <N>" folder) are touched, and its own e-mails in the file of every family's
    waiting Custom Events e-mails (_plan_mail); files that belong to another slot, or to none, are left exactly as
    they are.
    A Family History file that is the backup's own followed only by "Backup restored" records (note_restore) still
    matches the backup, so a backup just restored reads as already matching.
    """
    _require_backup_of(save_folder, backup)
    plan = RestorePlan(save_folder, backup, slot)
    # a long file kept under a short name: at its own place; every file where this save folder keeps it now
    contents = in_layout_of(save_folder, backup_contents(backup, plan.links))
    in_backup = set(contents)
    in_folder = set(files_to_back_up(save_folder, plan.links))
    plan.sources = contents
    for relative in sorted(in_backup | in_folder, key=lambda p: str(p).casefold()):
        owner = file_slot(relative)
        if owner == "engine log":
            continue
        if slot is not None and owner != slot:
            continue
        here, there = relative in in_folder, relative in in_backup
        if here and there:
            if _same_file(save_folder / relative, contents[relative]) or (
                    _is_family_history(relative) and _only_restores_added(save_folder / relative, contents[relative])):
                plan.unchanged.append(relative)
            else:
                plan.replace.append(relative)
        elif there:
            plan.add.append(relative)
        else:
            plan.remove.append(relative)
    _replace_for_the_router(plan)
    if slot is not None and not any(file_slot(p) == slot for p in in_backup):
        raise RestoreRefused(f"This backup holds nothing for save slot {slot}.")
    if slot is not None:
        _plan_mail(plan, slot)
    # No file is written through a link (a junction or a symbolic link) in the save folder: it would land in the
    # place the link names.
    for relative in plan.replace + plan.add:
        link = lp.link_on_the_way(save_folder, relative)
        if link is not None:
            if link not in plan.links:
                plan.links.append(link)
            raise RestoreRefused(
                f"This backup cannot be restored: {relative} would be written through {link}, a link (a junction or "
                "a symbolic link) to another place. Nothing was changed."
            )
    # Every file the restore writes or removes stays inside the save folder and out of its Backups, wherever
    # its place came from (the Long Paths index's places are checked in long_places): checked before any write.
    for relative in plan.replace + plan.add + plan.remove:
        if not _inside(save_folder, save_folder / relative):
            raise RestoreRefused(
                f"This backup cannot be restored: {relative} is not a place inside {save_folder.name}. "
                "Nothing was changed."
            )
    return plan


def _plan_mail(plan: RestorePlan, slot: int) -> None:
    """One slot's restore: the Custom Events e-mails waiting on that family's computer go back with it. Every family's
    are in one file (vf2_rename_family.MAIL_FILE), so the slot's come from the backup and the others stay as they are
    now. A file this patcher cannot read, or one that already matches, is left alone."""
    import vf2_rename_family as rename              # imported here: vf2_rename_family imports this module

    path = rename.mail_path(plan.save_folder)
    relative = path.relative_to(plan.save_folder)
    # by its long name: the backup's copy counts at any of the places the file can have, as the live one may still be at
    # a longer place than the backup's is planned for (a move to the short names that stopped part-way)
    stored = max((p for r, p in plan.sources.items()
                  if str(layout.key(r)).casefold() == str(layout.key(relative)).casefold()),
                 key=lambda p: os.stat(lp.long_path(p)).st_mtime_ns, default=None)     # the one the game read: last written

    def read(file: Path | None) -> bytes | None:
        try:
            return lp.long_path(file).read_bytes() if file is not None and lp.long_path(file).exists() else None
        except OSError as exc:
            raise RestoreRefused(f"{file.name} could not be read ({exc}). Nothing was changed.") from exc

    now, then = read(path), read(stored)
    try:
        updated = rename.restored_mail(now, then, slot)
    except rename.RenameError as exc:
        raise RestoreRefused(str(exc)) from exc
    if updated is None:
        return
    (plan.replace if now is not None else plan.add).append(relative)
    plan.made[relative] = updated


def in_layout_of(save_folder: Path, contents: dict[Path, Path]) -> dict[Path, Path]:
    """A backup's ``contents`` with every file of the patcher's at the place ``save_folder`` uses now
    (vf2_save_layout.layout_place): a backup made before the short names is restored into them, and one made with them
    into the longer places while an older DLL still shares the save folder. Once the short names are used, a file the
    backup holds in several places goes back from the one the game read then (the one written last; a tie: the later
    layout's; never one the length rule left unread); the others stay in the backup. Before that, both longer places are
    kept as the backup has them."""
    used = layout.in_use(save_folder)
    same: dict[str, list[tuple[Path, Path, Path]]] = {}
    for relative, stored in contents.items():
        place = layout.layout_place(save_folder, relative) if used or layout.is_short(relative) else relative
        same.setdefault(str(place).casefold(), []).append((place, relative, stored))
    out: dict[Path, Path] = {}
    for copies in same.values():
        place, _relative, stored = copies[0] if len(copies) == 1 else max(
            copies, key=lambda c: layout.copy_rank(save_folder, c[1], c[2]))
        out[place] = stored
    return out


def _replace_for_the_router(plan: RestorePlan) -> None:
    """A file of a kind that moves (vf2_save_layout) that the backup holds in both of its places: the router reads the
    one written last (route; a tie: the save's own). The restore gives each copy it writes the backup's time (_place),
    but a copy it would leave unchanged keeps its live time, which may be newer than the backup's (written again with
    the same bytes), and the router would then read a different copy from the one it read when the backup was made.
    Such a copy (one whose time is not the backup's) is replaced from the backup (the same bytes, the backup's time),
    so the router chooses as it did then, also when no file's bytes changed (the plan counts it: a restore is never
    "nothing to restore" while the router would read another copy)."""
    unchanged = {relative: relative for relative in plan.unchanged}     # its name as the save folder spells it
    restored = set(unchanged) | set(plan.replace) | set(plan.add)

    def written(relative: Path, live: bool) -> int:
        source = plan.save_folder / relative if live else plan.sources.get(relative, plan.backup / relative)
        return os.stat(lp.long_path(source)).st_mtime_ns

    for relative in list(plan.sources):
        kind = layout.data_kind(relative)
        if kind is None or not layout.is_older_layout(relative) or not re.fullmatch(
                r"Virtual Families 2\d+\.ldw" + re.escape(layout.KINDS[kind]), relative.name, re.IGNORECASE):
            continue                       # each save file's pair once, from its older place (a helper file follows)
        pair = layout.relative_places(kind, relative.name)[:2]       # with the short names, a file has one place
        if len(pair) < 2 or not all(p in restored for p in pair) or not any(p in unchanged for p in pair):
            continue
        older, own = pair
        then = written(older, False) > written(own, False)
        if (written(older, older in unchanged) > written(own, own in unchanged)) == then:
            continue
        for copy in pair:
            if copy in unchanged and written(copy, True) != written(copy, False):
                plan.unchanged.remove(unchanged[copy])
                plan.replace.append(unchanged[copy])
    plan.replace.sort(key=lambda p: str(p).casefold())


def _place(source: Path, target: Path) -> None:
    """Replace ``target`` with a verified copy of ``source``, atomically."""
    lp.long_path(target.parent).mkdir(parents=True, exist_ok=True)
    expected = _hash_file(source)
    while True:
        temp = lp.temporary_beside(target)
        try:
            writer = lp.long_path(temp).open("xb")
        except FileExistsError:
            continue
        break
    try:
        with lp.long_path(source).open("rb") as reader, writer:
            while True:
                chunk = reader.read(HASH_CHUNK)
                if not chunk:
                    break
                writer.write(chunk)
        if _hash_file(temp) != expected:
            raise BackupError(f"The restored copy of {target.name} did not match the backup.")
        kept = lp.long_path(source).stat()
        _keep_times(temp, (kept.st_atime_ns, kept.st_mtime_ns))
        os.replace(lp.long_path(temp), lp.long_path(target))
    finally:
        if lp.long_path(temp).exists():
            lp.long_path(temp).unlink()
    if _hash_file(target) != expected:
        raise BackupError(f"{target.name} did not match the backup after it was restored.")


def _place_made(data: bytes, target: Path) -> None:
    """Replace ``target`` with ``data`` (RestorePlan.made), atomically and read back."""
    import vf2_rename_family as rename

    lp.long_path(target.parent).mkdir(parents=True, exist_ok=True)
    try:
        rename._write_atomically(target, data)
    except rename.RenameError as exc:
        raise BackupError(str(exc)) from exc


@dataclass
class RestoreResult:
    plan: RestorePlan
    before_restore: BackupResult | None


def running_game_names(save_folder: Path, processes: ProcessController | None = None) -> str:
    """The running exe name(s) that save into ``save_folder``, for messages (a plain description if none)."""
    try:
        controller = processes if processes is not None else WindowsProcesses()
        names = sorted({name for _pid, name in running_games(save_folder, controller)}, key=str.casefold)
    except (OSError, BackupError, AttributeError):
        names = []
    return " and ".join(names) if names else f"The game that saves into {save_folder.name}"


def _game_running(save_folder: Path, processes: ProcessController) -> int:
    return len(running_games(save_folder, processes))


def _roll_back(save_folder: Path, before: BackupResult | None, done: list[Path]) -> list[str]:
    problems: list[str] = []
    try:
        stored = backup_contents(before.backup_folder) if before else {}
    except OSError:
        stored = {}
    for relative in reversed(done):
        target = save_folder / relative
        original = stored.get(relative, before.backup_folder / relative) if before else None
        try:
            if original is not None and lp.long_path(original).is_file():
                # The before-restore backup's family saves are Paused; such a save goes back byte for byte
                # as it was, from the bytes kept when it was copied.
                if relative in before.unpaused_bytes:
                    _write_save(target, before.unpaused_bytes[relative],
                                lp.long_path(target).read_bytes() if lp.long_path(target).exists() else b"")
                    kept = lp.long_path(original).stat()
                    _keep_times(target, (kept.st_atime_ns, kept.st_mtime_ns))
                else:
                    _place(original, target)
            elif lp.long_path(target).exists():
                lp.long_path(target).unlink()
        except (OSError, BackupError):
            problems.append(str(relative))
    return problems


def restore_backup(
    save_folder: Path,
    backup: Path,
    slot: int | None = None,
    processes: ProcessController | None = None,
    now: datetime | None = None,
) -> RestoreResult:
    """Restore ``backup`` (all of it, or one slot) into ``save_folder``.

    Refused while the game is running.  First backs the current state up as "<date> Before
    Restore", then applies the plan file by file; on any failure every file already changed is put
    back from that backup.  The caller shows the plan (plan_restore) and gets the player's yes first.
    """
    controller = processes if processes is not None else WindowsProcesses()
    if _game_running(save_folder, controller):
        raise RestoreRefused(
            f"{running_game_names(save_folder, controller)} is running. Quit the game from its own menu first: a running "
            "game writes its families over the restored save the next time it saves (by itself every 2 minutes, or when "
            "it quits). Nothing was changed."
        )
    plan = plan_restore(save_folder, backup, slot)
    if plan.changes == 0:
        return RestoreResult(plan, None)
    before = None
    if files_to_back_up(save_folder):
        before = copy_save_folder(save_folder, now, suffix=BEFORE_RESTORE)
    if _game_running(save_folder, controller):
        raise RestoreRefused(
            f"{running_game_names(save_folder, controller)} was started during the restore, so it was stopped before "
            f"anything was changed. Your current saves are also in "
            f"{before.backup_folder if before else 'the save folder'}."
        )
    done: list[Path] = []
    started = f"{running_game_names(save_folder, controller)} was started during the restore. Quit it from its own menu and restore again."
    try:
        for relative in plan.replace + plan.add:
            if _game_running(save_folder, controller):
                raise BackupError(started)
            done.append(relative)
            if relative in plan.made:
                _place_made(plan.made[relative], save_folder / relative)
            else:
                _place(plan.sources.get(relative, backup / relative), save_folder / relative)
        for relative in plan.remove:
            if _game_running(save_folder, controller):
                raise BackupError(started)
            done.append(relative)
            lp.long_path(save_folder / relative).unlink()
    except (OSError, BackupError) as exc:
        problems = _roll_back(save_folder, before, done)
        if problems:
            raise BackupError(
                f"The restore failed ({exc}) and some files could not be put back: {', '.join(problems)}. "
                f"Your saves as they were before the restore are in "
                f"{before.backup_folder if before else '(no files)'}."
            ) from exc
        raise BackupError(f"The restore failed ({exc}). Every file was put back as it was; nothing changed.") from exc
    note_restore(plan, before, now or datetime.now())
    return RestoreResult(plan, before)


def link_refusal(link: Path) -> str:
    """A tool's words for refusing to write through ``link`` (vf2_long_paths.link_in_the_way). The save's files belong
    together (a sidecar names the save's hash and size, the Names file its short forms), so a tool that would write
    one of them through a link changes none of them: one skipped would leave the others disagreeing with it."""
    return (f"{lp.shown_path(link)} is a link (a junction or a symbolic link) to another place. Nothing is ever "
            "written through a link, so nothing was changed.")


def restored_slots(plan: RestorePlan) -> list[int]:
    """The slots a restore changed: the one restored, or each slot (1 to 5) a file of a whole-folder restore names."""
    changed = plan.replace + plan.add + plan.remove
    return [plan.slot] if plan.slot is not None else sorted(
        {owner for owner in (file_slot(p) for p in changed) if isinstance(owner, int) and 1 <= owner <= 5})


def note_restore(plan: RestorePlan, before: BackupResult | None, when: datetime) -> list[Path]:
    """One "Backup restored" record in the Family History log of each slot the restore changed (the owner, 2026-12-06:
    "everything is important and must be logged"), at the end of the log as it is after the restore (the backup's own,
    when the backup holds one), so the log says the family went back. A slot with no log gets none (no log is ever
    started); a log that cannot be written is left as it is. Returns the files written."""
    import vf2_family_history as family_history     # only a finished restore needs it
    written: list[Path] = []
    for slot in restored_slots(plan):
        fields: list[tuple[str, object]] = [
            ("Restored from", plan.backup.name),
            ("Restored", f"Save {slot}" if plan.slot is not None else "the whole save folder")]
        if before is not None:
            fields.append(("The saves before the restore", before.backup_folder.name))
        fields.append(("How", "Restore Saves"))
        try:
            path = family_history.append_record(plan.save_folder, slot, RESTORED, fields, when)
        except OSError:
            continue
        if path is not None:
            written.append(path)
    return written


# ---------------------------------------------------------------------------
# Deleting a backup
# ---------------------------------------------------------------------------


def _clear_read_only(path: str) -> None:
    try:
        os.chmod(lp.long_path(path), stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


def delete_backup(save_folder: Path, backup: Path) -> None:
    """Delete one backup folder (renamed "... Delete" first, so a half-done delete is never offered)."""
    _require_backup_of(save_folder, backup)
    doomed = backup.with_name(backup.name + DELETING)
    try:
        lp.long_path(backup).rename(lp.long_path(doomed))
    except OSError as exc:
        raise BackupError(
            f"The backup could not be deleted ({exc}); nothing was deleted. "
            "If another program has it open, close that and try again."
        ) from exc

    def retry_writable(function, path, _error):
        _clear_read_only(path)
        parent = os.path.dirname(path)
        if parent:
            _clear_read_only(parent)
        function(path)

    last: OSError | None = None
    for _attempt in range(DELETE_ATTEMPTS):
        try:
            # A link inside goes as a link (never anything in the place it names: vf2_long_paths.remove_tree).
            lp.remove_tree(doomed, onexc=retry_writable)
            return
        except FileNotFoundError:
            return
        except OSError as exc:
            last = exc
            time.sleep(DELETE_RETRY_SECONDS)
    raise BackupError(
        f"The backup was taken off the list but its folder could not be removed completely ({last}). "
        f"You can delete {doomed} yourself; it is no longer a usable backup."
    )
