"""Rename Family: change the name a Virtual Families 2 family slot is shown under, in a closed game's saves.

Ported from the Virtual Families 1 patcher's Rename Family. Virtual Families 2 has NO family surname: a family
member has one name and the save holds no family-name field (docs/vf2-save-format.md section 4). The one name
the player types for a family slot, and the one the game shows for it, is the PLAYER NAME. Every address below is
in the stock "Virtual Families 2.exe" (docs/vf2-save-format.md section 11 gives the desktop-object names too).

Where the name lives and where the game shows it (VERIFIED)
    * Entered: the new-player box "Please enter your name..." (string 0xA32, 0x4FB84C). The first player's dialog
      stores it with GetText(gs+0x25ABC, 0x14) at 0x41F9D2..0x41F9DB, then copies it to the slot-menu list
      (0x41F9E0..0x41F9FA); Change Player's NEW PLAYER box does the same for slot N at 0x41F457..0x41F49C.
    * Saved: in the slot save "Virtual Families 2<N>.ldw" at gs+0x25ABC (20 bytes, NUL-terminated).
    * Slot menu: theGameState::Load 0x42A2E0 loads each slot 1..5 at every start and copies that save's
      gs+0x25ABC into the slot-menu list in the settings file "Virtual Families 20.ldw" (gs+0x25B30 + 0x15 x
      (N - 1), 0x15 bytes each; 0x42A3BD..0x42A4EE); a slot whose save does not load gets "NEW PLAYER" (0xA34).
      Change Player shows that list (0x41EDE6).
    * Main menu: "Player: " (0xA31) beside gs+0x25ABC (theMenuScene::UpdateShowPlayer 0x443B80, 0x443BAC).
    * The daily email greets the player with it (0x417B40).
    * The game has no rename of its own: clicking an existing player in Change Player only switches to it.

The rule (VERIFIED)
    The box takes at most 20 keys (SetCanEdit(1, 0x14) at 0x41F92A and 0x41EE0C; the length check is
    0x40E5D3), but GetText(buffer, 0x14) strncpy's 20 bytes and forces buffer[19] = 0 (0x40E22B), so at most 19
    characters are ever stored. The box accepts keys 0x20..0xFF (0x40E5DF..0x40E5EA). An empty box is refused
    (theChangePlayerDlg puts NEW PLAYER back), and a box whose text is exactly "NEW PLAYER" is treated as an
    empty slot (strcmp 0x41F315..0x41F359), so that name is refused here. A name that breaks the rule is
    refused, never cut short.
    The name is stored with the patcher's one text rule (vf2_game_text.encode): a name of ASCII and Latin-1
    letters (U+00A0..U+00FF, which the game's own fonts draw) is one byte per character, exactly as the game
    stores what is typed in its box; any other character makes the name UTF-8 (2 to 4 bytes a character), which
    the Unicode Text patch draws. Any character may be typed except control characters; the limit is the field's
    19 bytes, counted in that stored form, and is shown in characters.

What is written
    * The slot save: gs+0x25ABC (20 bytes): the new name, the rest zeroed.
    * The game's previous save of the slot, "Virtual Families 2<N+20>.ldw", only when it still holds the old
      name (the game never loads it, but it is the same family's earlier save; anything else is left alone).
    * The settings file's slot-menu entry for the slot (0x15 bytes), so the menu shows the new name before the
      game rebuilds it.
    Nothing else changes. There is no checksum; the loader checks the "ldwg" magic and the payload size.

Safety
    * The game must be closed: it saves by itself every 2 minutes and when it quits, which would put the old
      name straight back. Nothing here ever closes or pauses a game.
    * Before anything is written the whole save folder is backed up with Back Up Saves' own copier, labelled
      "Before Rename".
    * Every file is written beside itself and swapped in with os.replace, then read back. Any failure puts every
      file already changed back exactly as it was.
    * The Up to 28 Children and Outfits files ("Patcher\\Save <N>\\Children.dat" / "Outfits.dat", or longer) name
      the FNV-1a 64 hash and size of the save they were written with, and b200kids / b200outfits take one as their
      save's only when the loaded save still has them (AfterLoad; b200kids otherwise keeps only the extra children
      still at home, and drops those who left or died). The new name changes the saves' bytes, so each of the
      slot's Children and Outfits files (N and N+20) that described one of the renamed saves BEFORE the rename is
      re-keyed to it, exactly as Copy Player Slot re-keys a copy's (vf2_copy_slot.sidecar_rekeys: the hash, the
      size and the checksum, nothing else), written the same safe way and read back. One that described another
      save, or is damaged, is left as it is.
    * When the Family History log patch has already made a log for the slot (Patcher\\Save N\\Logs, or the
      longer Virtual Families 2 Patcher\\Save N\\Logs\\Family History), one "Family Renamed" record is added to its newest file after the rename
      succeeded ("[date] Family Renamed <n>", "  Old name: <old>", "  New name: <new>"). No log is ever started
      here.
    * The family's bought Custom Events e-mails still waiting on its computer (MAIL_FILE, which names each family by
      its slot and its name) follow it to the new name.

Nothing here touches Tk; the GUI runs it on a worker thread, and the tests drive it against a temporary copy of a
save folder with a fake process list.
"""
from __future__ import annotations

import os
import re
import struct
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_family_history as family_history
import vf2_game_text as game_text
import vf2_long_paths as lp
import vf2_names as names
import vf2_save_backup as save_backup
import vf2_save_layout as layout
import vf2_save_reader as reader

SLOTS = tuple(reader.FAMILY_SLOTS)
BACKUP_LABEL = save_backup.BEFORE_RENAME
MAX_LENGTH = 19                          # GetText(buffer, 0x14) keeps 19 bytes (0x40E22B): 19 one-byte characters
MAX_BYTES = MAX_LENGTH                   # the stored name's bytes (vf2_game_text.encode), before the field's 0
NAME_FIELD = 20                          # gs+0x25ABC, char[20]
MENU_FIELD = 0x15                        # one slot-menu entry in the settings file
MENU_FIRST = reader.HEADER_SIZE + 0x10   # file offset of slot 1's entry (gs+0x25B30)
EMPTY_SLOT_TEXT = "NEW PLAYER"           # string 0xA34: the game's text for an empty slot


class RenameError(Exception):
    """A rename that was refused or failed, with a reason a player can read."""


class GameRunning(RenameError):
    """The game that uses this save folder is running."""


def save_path(folder: Path, number: int) -> Path:
    return folder / reader.save_file_name(number)


def settings_path(folder: Path) -> Path:
    return save_path(folder, 0)


# ---------------------------------------------------------------------------
# The name rule
# ---------------------------------------------------------------------------


def _unusable(ch: str) -> bool:
    """A control character (tab, line break, 0, the C1 controls) or half of a surrogate pair: never in a name."""
    return unicodedata.category(ch) in ("Cc", "Cs")


def name_size(name: str) -> int:
    """How many bytes ``name`` takes in the save (vf2_game_text.encode)."""
    return len(game_text.encode(name))


def name_counter(name: str) -> tuple[str, bool]:
    """The counter the Rename Family and Copy Player Slot boxes show, and whether the name is too long. In bytes
    as stored, up to the one name limit (vf2_names: 1,200 bytes, no separate character cap), with the character
    count for information; a name longer than the save's field also says it is kept as a short form with the whole
    name beside the save."""
    count, size = game_text.length(name), name_size(name)
    too_long = size > names.NAME_BOX_BYTES
    text = f"{size} / {names.NAME_BOX_BYTES} bytes ({count} characters)"
    if size > MAX_BYTES and not too_long:
        text += " (longer than the save's 19 bytes: saved as a short form, the whole name in the Names file)"
    return text, too_long


# The note under the name box when the save will keep a short form (the Virtual Villagers patcher's LONG_NAME_NOTE).
LONG_NAME_NOTE = ("Allowed. This name is longer than the game keeps in its save, so the save keeps a short form of it. "
                  "The game shows the whole name only with \"Render Unicode with In-Game Fonts\" or \"Use Unicode Font\" "
                  "patched in; otherwise it shows the short form (for example \"Alexandria Montg...\").")


def long_name_note(name: str) -> str:
    """LONG_NAME_NOTE for a name the save keeps as a short form, else ""."""
    return LONG_NAME_NOTE if name_size(name) > MAX_BYTES else ""


def name_problem(name: str) -> str | None:
    """Why ``name`` cannot be a family's name, or None if it can."""
    if not name:
        return "Type a name."
    bad = sorted({ch for ch in name if _unusable(ch)})
    if bad:
        shown = " ".join(repr(ch) for ch in bad)
        return f"Virtual Families 2 cannot use these characters in a name: {shown}."
    problem = names.name_problem(name)          # the one name limit: 1,200 bytes as stored
    if problem is not None:
        return problem
    if not name.strip(" "):
        return "A name cannot be only spaces."
    if name == EMPTY_SLOT_TEXT:
        return f"\"{EMPTY_SLOT_TEXT}\" is what the game shows for an empty slot, so it cannot be a name."
    return None


# ---------------------------------------------------------------------------
# Reading the saves
# ---------------------------------------------------------------------------


def _field(data: bytes, offset: int, width: int) -> bytes | None:
    """The NUL-terminated bytes in the field, or None when the field has no NUL."""
    raw = data[offset:offset + width]
    end = raw.find(b"\0")
    return None if end < 0 else bytes(raw[:end])


def _name_offset(data: bytes) -> int | None:
    """File offset of gs+0x25ABC when ``data`` is a family save the game loads, else None."""
    try:
        header = reader.parse_header(data)
    except reader.SaveFormatError:
        return None
    if header.legacy or header.payload_size != reader.GAME_DATA_SIZE:
        return None
    return reader.gs_to_file(reader.GS_NICKNAME)


def _menu_offset(data: bytes, slot: int) -> int | None:
    try:
        header = reader.parse_header(data)
    except reader.SaveFormatError:
        return None
    if header.legacy or header.payload_size != reader.SETTINGS_DATA_SIZE:
        return None
    return MENU_FIRST + MENU_FIELD * (slot - 1)


def save_name(data: bytes) -> bytes | None:
    """The player name in a slot save's bytes, or None if they are not a family save."""
    offset = _name_offset(data)
    return None if offset is None else _field(data, offset, NAME_FIELD)


def menu_name(data: bytes, slot: int) -> bytes | None:
    """Slot ``slot``'s entry in the settings file's bytes, or None."""
    offset = _menu_offset(data, slot)
    return None if offset is None else _field(data, offset, MENU_FIELD)


def shown(raw: bytes | None) -> str:
    return "(no name)" if not raw else game_text.decode(raw)


@dataclass
class SlotInfo:
    slot: int
    name: bytes | None          # the name in the slot's save, or None
    problem: str | None = None  # why it cannot be renamed, if it cannot

    @property
    def label(self) -> str:
        if self.name is None:
            if self.problem == "This slot has no family.":
                return f"Save {self.slot}: (empty)"
            return f"Save {self.slot}: (a save the game cannot load)"
        return f"Save {self.slot}: {shown(self.name)}"


def read_slots(folder: Path, places: dict[Path, Path] | None = None) -> list[SlotInfo]:
    """Each slot's name, from its own save. ``places``: where a file is when it is not at its own place in
    ``folder`` (a backup's long file kept under a short name in its Long Paths folder,
    vf2_save_backup.long_places)."""
    places = places or {}
    try:
        settings = lp.long_path(places.get(settings_path(Path()), settings_path(folder))).read_bytes()
    except OSError:
        settings = b""
    settings_ok = bool(settings) and menu_name(settings, 1) is not None
    slots: list[SlotInfo] = []
    for slot in SLOTS:
        path = save_path(folder, slot)
        try:
            data = lp.long_path(places.get(save_path(Path(), slot), path)).read_bytes()
        except FileNotFoundError:
            slots.append(SlotInfo(slot, None, "This slot has no family."))
            continue
        except OSError as exc:
            slots.append(SlotInfo(slot, None, f"The save could not be read: {exc}"))
            continue
        name = save_name(data)
        info = SlotInfo(slot, name)
        if name is None:
            info.problem = f"{path.name} is not a Virtual Families 2 save the game can load."
        elif not settings_ok:
            info.problem = f"The settings file {settings_path(folder).name} could not be read."
        slots.append(info)
    return slots


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _with_name(data: bytes, offset: int, width: int, name: str) -> bytes:
    """``data`` with the field at ``offset`` holding ``name`` in its stored form (vf2_game_text), NUL-padded."""
    if name_size(name) + 1 > width:
        raise RenameError(f"{name!r} does not fit a {width}-byte name field.")
    return data[:offset] + game_text.field_bytes(name, width) + data[offset + width:]


def _write_atomically(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` through a temporary file, then verify."""
    temporary = path.with_name(f"{path.name}.rename-{uuid.uuid4().hex[:12]}.tmp")   # a leftover never blocks a rename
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
        raise RenameError(f"{path.name} did not read back as written.")
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf2_save_layout)


@dataclass
class FileChange:
    path: Path
    original: bytes
    updated: bytes
    created: bool = False       # the file was not there before (a Names file): undoing it removes it


# ---------------------------------------------------------------------------
# The bought Custom Events e-mails that wait on a family's computer (vf2customevents_b200.dll, b200customevents_mail.inc)
# ---------------------------------------------------------------------------
# One file for every family: "VF2WMAIL", version 1, the count, the records and the FNV-1a 64 of all before it. A record
# names its family by the slot and the first 31 bytes of its name as the save stores it. Only a letter on the computer
# (MAIL_WAITING) follows its family: one just bought and not delivered yet is also in the game folder's Pending
# Events.dat, which the game itself gives back or delivers, so it stays as it is.
MAIL_FILE = Path("Custom Events") / "mail.dat"
MAIL_MAGIC = b"VF2WMAIL"
MAIL_RECORD = 180                        # state, slot, family char[32], check, paid, their slot, their name wchar_t[64]
MAIL_ROOM = 256
MAIL_WAITING = 2


def mail_path(folder: Path) -> Path:
    return layout.place(folder, MAIL_FILE.parent.name, MAIL_FILE.name)


def _mail_records(data: bytes) -> list[bytes] | None:
    """The file's records; None when it is not a whole file of this version (it is then left as it is)."""
    if len(data) < 24 or data[:8] != MAIL_MAGIC or struct.unpack_from("<Q", data, len(data) - 8)[0] != _fnv(data[:-8]):
        return None
    version, count = struct.unpack_from("<II", data, 8)
    if version != 1 or count > MAIL_ROOM or len(data) != 24 + count * MAIL_RECORD:
        return None
    return [data[16 + k * MAIL_RECORD:16 + (k + 1) * MAIL_RECORD] for k in range(count)]


def _fnv(data: bytes) -> int:
    import vf2_copy_slot as copy_slot       # imported here: vf2_copy_slot imports this module

    return copy_slot.fnv1a64(data)


def _mail_family(name: bytes) -> bytes:
    return name[:31].ljust(32, b"\0")


def mail_change(folder: Path, emptied: int | None = None, source: int | None = None, name: bytes = b"",
                target: int | None = None, new_name: bytes = b"", keep: bool = False) -> FileChange | None:
    """The waiting e-mails after a tool's change, or None when they do not change (or there are none, or the file is
    not one this patcher reads). ``emptied``: a slot whose family goes, its e-mails with it. The e-mails waiting for
    the family ``name`` of ``source`` become the family ``new_name``'s of ``target``; with ``keep`` both have them (a
    copied family has the money it paid for them too)."""
    path = mail_path(folder)
    if lp.link_in_the_way(folder, [path]) is not None:
        return None
    try:
        data = lp.long_path(path).read_bytes()
    except OSError:
        return None
    records = _mail_records(data)
    if records is None:
        return None
    out = []
    for record in records:
        state, slot = struct.unpack_from("<ii", record)
        if slot == emptied:
            continue
        follows = state == MAIL_WAITING and slot == source and record[8:40] == _mail_family(name)
        if not follows or keep:
            out.append(record)
        if follows:
            out.append(record[:4] + struct.pack("<i", target) + _mail_family(new_name) + record[40:])
    updated = _mail_file(out)
    return FileChange(path, data, updated) if updated != data else None


def _mail_file(records: list[bytes]) -> bytes:
    """The whole file of ``records``. More than it holds is refused: a letter already paid for is never dropped."""
    if len(records) > MAIL_ROOM:
        raise RenameError(
            f"The file of waiting Custom Events e-mails has no room left (it holds {MAIL_ROOM}). Read some of the "
            "e-mails waiting on your families' computers first, then try again. Nothing was changed.")
    body = MAIL_MAGIC + struct.pack("<II", 1, len(records)) + b"".join(records)
    return body + struct.pack("<Q", _fnv(body))


def restored_mail(now: bytes | None, then: bytes | None, slot: int) -> bytes | None:
    """The file after ``slot`` alone is restored: the letters on that slot's computers are those of the backup's file
    (``then``; None: it had none), and every other record is as it is ``now``. None: nothing changes, or one of the
    two is not a file this patcher reads."""
    here = _mail_records(now) if now is not None else []
    there = _mail_records(then) if then is not None else []
    if here is None or there is None:
        return None

    def its(record: bytes) -> bool:
        return struct.unpack_from("<ii", record) == (MAIL_WAITING, slot)
    mine = [r for r in there if its(r)]
    if [r for r in here if its(r)] == mine:
        return None
    return _mail_file([r for r in here if not its(r)] + mine)


@dataclass
class RenameResult:
    folder: Path
    slot: int
    old_name: str
    new_name: str
    backup: save_backup.BackupResult
    changed: list[Path] = field(default_factory=list)
    notes: list[Path] = field(default_factory=list)     # the Family History files that noted the rename
    rematched: list[Path] = field(default_factory=list)  # Children / Outfits files re-keyed to the renamed saves


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    try:
        running = save_backup.running_games(folder, processes)
    except (OSError, save_backup.BackupError) as exc:
        raise RenameError(f"Could not check whether the game is running, so nothing was changed ({exc}).") from exc
    if running:
        names = ", ".join(sorted({name for _pid, name in running}))
        raise GameRunning(
            f"{names} is running. Close the game first (quit it normally from its menu): it saves by itself "
            "every 2 minutes and when it quits, which would put the old name back. Nothing was changed."
        )


def plan_changes(folder: Path, slot: int, new_name: str) -> tuple[bytes, list[FileChange]]:
    """The old name, and the new bytes of every file that holds it."""
    save = save_path(folder, slot)
    try:
        data = lp.long_path(save).read_bytes()
    except FileNotFoundError as exc:
        raise RenameError(f"Family slot {slot} has no family ({save.name} is missing).") from exc
    except OSError as exc:
        raise RenameError(f"Could not read {save.name}: {exc}") from exc
    old = save_name(data)
    offset = _name_offset(data)
    if old is None or offset is None:
        raise RenameError(f"{save.name} is not a Virtual Families 2 save the game can load.")
    book = names.Book(folder)
    stored, entry = book.store(slot, new_name, names.FAMILY_ROOM)   # a longer name: its short form in the save
    if old == game_text.encode(stored) and book.full(slot, game_text.decode(old)) == new_name:
        raise RenameError(f"Family slot {slot} is already called {new_name}.")
    settings = settings_path(folder)
    try:
        menu = lp.long_path(settings).read_bytes()
    except OSError as exc:
        raise RenameError(f"Could not read the settings file {settings.name}: {exc}") from exc
    menu_at = _menu_offset(menu, slot)
    if menu_at is None or menu_name(menu, slot) is None:
        raise RenameError(f"The settings file {settings.name} is not one the game can load.")
    changes = [FileChange(save, data, _with_name(data, offset, NAME_FIELD, stored))]
    previous = save_path(folder, slot + reader.PREVIOUS_SAVE_OFFSET)
    try:
        older = lp.long_path(previous).read_bytes()
    except FileNotFoundError:
        older = None
    except OSError as exc:
        raise RenameError(f"Could not read {previous.name}: {exc}") from exc
    if older is not None:
        older_at = _name_offset(older)
        if older_at is not None and save_name(older) == old:
            changes.append(FileChange(previous, older, _with_name(older, older_at, NAME_FIELD, stored)))
    if entry is not None:                         # the whole name beside the save (vf2_names)
        path = names.names_path(folder, slot)
        try:
            before = lp.long_path(path).read_bytes()
        except FileNotFoundError:
            before = None
        except OSError as exc:
            raise RenameError(f"Could not read {path.name}: {exc}") from exc
        book.add(slot, entry)
        changes.append(FileChange(path, before or b"", book.rendered(slot), created=before is None))
    changes.append(FileChange(settings, menu, _with_name(menu, menu_at, MENU_FIELD, stored)))
    return old, changes




def plan_sidecar_changes(folder: Path, slot: int, changes: list[FileChange]) -> list[FileChange]:
    """The slot's Children and Outfits files that described a save before ``changes``, re-keyed to it after."""
    import vf2_copy_slot as copy_slot       # imported here: vf2_copy_slot imports this module

    settings = settings_path(folder)
    saves = [(change.original, change.updated) for change in changes
             if change.path != settings and _kind(folder, change.path) != names.FOLDER]
    return [FileChange(path, old, new) for path, _kind, old, new in copy_slot.sidecar_rekeys(folder, slot, saves)]


def _kind(folder: Path, path: Path) -> str | None:
    """The kind of data file ``path`` of save folder ``folder`` is, in any of its places (vf2_save_layout.data_kind)."""
    return layout.data_kind(Path(path).relative_to(folder))


def sidecar_matches(folder: Path, path: Path, save: bytes) -> bool:
    """True when the Children or Outfits file at ``path`` validates and names ``save``'s hash and size."""
    import vf2_copy_slot as copy_slot

    try:
        data = lp.long_path(path).read_bytes()
    except OSError:
        return False
    return copy_slot.sidecar_describes(_kind(folder, path), data, save)


def history_folder(folder: Path, slot: int) -> Path:
    """Where the Family History log patch keeps a slot's log (vf2history_b200.dll)."""
    return family_history.history_folder(folder, slot)


_RENAMED = re.compile(r"^\[[^\]]*\] Family Renamed (\d+)\r?$", re.MULTILINE)


def history_record(old: str, new: str, when: datetime, number: int) -> str:
    """The record the Family History log's own layout gives a rename (vf2history_b200.dll writes the others), as
    Virtual Families 1's Rename Family writes it."""
    return (f"[{when:%Y-%m-%d %H:%M:%S}] Family Renamed {number}\r\n"
            f"  Old name: {old or '(no name)'}\r\n  New name: {new}\r\n\r\n")


def log_rename(folder: Path, slot: int, old: str, new: str, when: datetime) -> Path | None:
    """Add a "Family Renamed" record to the slot's newest Family History file, numbered after every earlier one
    in all of its files, if the log exists; returns the file written. Old files keep their header. A log with a link
    (a junction or a symbolic link) on its way gets none (vf2_family_history.appendable)."""
    files = family_history.appendable(folder, slot)
    if not files:
        return None
    number = 1
    for path in files:
        text = family_history.log_text(lp.long_path(path).read_bytes())
        number = max([number] + [int(n) + 1 for n in _RENAMED.findall(text)])
    newest = files[-1]
    data = lp.long_path(newest).read_bytes()
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    with open(lp.long_path(newest), "ab") as out:
        out.write(prefix + family_history.log_bytes(history_record(old, new, when, number)))
    return newest


def _restore(changes: list[FileChange]) -> list[str]:
    """Put every changed file back; the reasons any could not be."""
    problems: list[str] = []
    for change in reversed(changes):
        try:
            if change.created:
                lp.long_path(change.path).unlink(missing_ok=True)
                continue
            if lp.long_path(change.path).read_bytes() != change.original:
                _write_atomically(change.path, change.original)
        except (OSError, RenameError) as exc:
            problems.append(f"{change.path.name}: {exc}")
    return problems


def rename_family(
    folder: Path,
    slot: int,
    new_name: str,
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
) -> RenameResult:
    """Rename the family in ``slot`` of ``folder`` to ``new_name``.

    Refused (RenameError, nothing changed) when the name breaks the rule, the game is running, or the saves
    cannot be read. Otherwise the folder is backed up first, every file is replaced atomically and read back,
    and any failure restores every file already changed.
    """
    if slot not in SLOTS:
        raise RenameError(f"There is no family slot {slot}.")
    problem = name_problem(new_name)
    if problem is not None:
        raise RenameError(problem)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    old, changes = plan_changes(folder, slot, new_name)
    old_full = names.Book(folder).full(slot, shown(old))       # the old name as the player knows it
    sidecars = plan_sidecar_changes(folder, slot, changes)
    mail = mail_change(folder, source=slot, name=old, target=slot, new_name=save_name(changes[0].updated))
    mails = [mail] if mail is not None else []
    changes = changes[:-1] + sidecars + mails + changes[-1:]        # the settings file stays last
    link = lp.link_in_the_way(folder, [c.path for c in changes])    # the Names file among them
    if link is not None:
        raise RenameError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise RenameError(f"The backup before renaming failed, so nothing was changed. {exc}") from exc
    _refuse_if_running(folder, controller)        # the backup took a moment
    done: list[FileChange] = []
    target = save_name(changes[0].updated)              # the name as the save stores it (a short form when longer)
    try:
        for change in changes:
            now_there = lp.long_path(change.path).read_bytes() if lp.long_path(change.path).exists() else None
            if (now_there is None) != change.created or (now_there is not None and now_there != change.original):
                raise RenameError(f"{change.path.name} changed while it was being renamed.")
            done.append(change)
            if change.created:
                lp.long_path(change.path.parent).mkdir(parents=True, exist_ok=True)
            _write_atomically(change.path, change.updated)
        settings = settings_path(folder)
        for change in changes:
            data = lp.long_path(change.path).read_bytes()
            if _kind(folder, change.path) == names.FOLDER:
                if data != change.updated or names.full_name(game_text.decode(target),
                                                             names.parse(data)) != new_name:
                    raise RenameError(f"{change.path.name} does not hold the new name.")
                continue
            if change in mails:
                if data != change.updated:
                    raise RenameError(f"{change.path.name} does not hold the new name.")
                continue
            if change in sidecars:
                if data != change.updated or not any(
                        sidecar_matches(folder, change.path, other.updated) for other in changes if other not in sidecars):
                    raise RenameError(f"{change.path.name} does not match the renamed save.")
                continue
            holds = (menu_name(data, slot) if change.path == settings else save_name(data)) == target
            if not holds:
                raise RenameError(f"{change.path.name} does not hold the new name.")
    except (OSError, RenameError) as exc:
        problems = _restore(done)
        if problems:
            raise RenameError(
                f"The rename failed ({exc}) and these files could not be put back: {'; '.join(problems)}. "
                f"Your backup is in {backup.backup_folder}."
            ) from exc
        raise RenameError(
            f"The rename failed ({exc}); every file was put back as it was. A backup is in {backup.backup_folder}."
        ) from exc
    notes: list[Path] = []
    try:
        noted = log_rename(folder, slot, old_full, new_name, when)
        if noted is not None:
            notes.append(noted)
    except OSError:
        pass            # the rename itself is done; a log the patcher cannot write is left as it is
    return RenameResult(folder, slot, old_full, new_name, backup,
                        [change.path for change in changes if change not in sidecars + mails], notes,
                        [change.path for change in sidecars])
