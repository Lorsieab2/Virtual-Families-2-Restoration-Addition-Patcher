"""Names longer than their save field: the short form in the save, the whole name in the slot's Names file.

With Render Unicode with In-Game Fonts or Use Unicode Font on, every name box takes up to
``vf2_game_text.NAME_BOX_BYTES`` bytes as stored (1,200, the engine's own cap, no separate character cap: SetCanEdit
clamps every box to 4B0h), but the save keeps each name in a fixed field: a family name 19 bytes (GetText(.., 14h)
into gs+0x25ABC and the slot menu's gs+0x25B30 + 0x15 x (N-1)), a family member's name 18 bytes as typed
(GetText(.., 13h), then strncpy(.., 19h) into the member's 25-byte field). The save format is never changed, so (the
same rule as Virtual Families 1, docs/UNICODE_TEXT.md):

* a name that fits its field is stored as it is, exactly as before;
* a longer name is stored as its SHORT FORM: the longest start of it that fits, cut between whole characters, then
  ``NAME_MARK`` ("...") -- or, when that short form already stands for another name, "2...", "3..." and so on. A
  short form names one name only: it follows the family member wherever the game copies their name (the parents'
  names of their children, the Family Tree, a death), and the stock game (or both Unicode settings off) loads,
  plays and shows it as it is;
* the whole name is kept in the slot's Names file, "Patcher\\Save <N>\\Names.txt" (N = 1..5; its longer place: "Virtual
  Families 2 Patcher Data\\Names\\Virtual Families 2<N>.ldw.txt", vf2_save_layout): UTF-8 lines, "VF2 Names 2", then
  ``short<TAB>room<TAB>name<TAB>CRC`` (room: the field's bytes it was made for; CRC: the CRC-32, 8 upper-case hex
  digits, of every byte of the line before its last tab; a line whose CRC does not match, or that is cut short or
  merged with another, is skipped; "VF2 Names 1", with no CRC column, is still read). The game itself (vf2unicode_b200.dll /
  vf2unicodefont_b200.dll, runtime/native/b200unicode/b200names.inc) writes it when a name is typed, and draws the
  whole name wherever its short form is drawn; the patcher's readers and tools use this module, by the same rule.

A line is never removed: a short form no longer in the save is harmless (a new short form is never made equal to
it), so the game's previous save "<N+20>" stays readable too. A file that cannot be read is read as empty: the save
still shows its short forms.
"""
from __future__ import annotations

import os
import re
import uuid
import zlib
from dataclasses import dataclass
from pathlib import Path

import vf2_game_text as game_text
import vf2_long_paths as lp
import vf2_save_layout as layout

NAME_BOX_BYTES = game_text.NAME_BOX_BYTES
MARK = game_text.NAME_MARK
FOLDER = "Names"                # b200names.inc NamesPath: a kind of vf2_save_layout
HEADER = "VF2 Names 2"          # written; the B207 header below is still read (no CRC column)
HEADER_V1 = "VF2 Names 1"
SLOTS = (1, 2, 3, 4, 5)

FAMILY_ROOM = 19          # GetText(.., 0x14): a family name keeps 19 bytes (gs+0x25ABC, the slot menu's names)
MEMBER_ROOM = 18          # GetText(.., 0x13): a family member's name keeps 18 bytes as typed


@dataclass(frozen=True)
class Entry:
    short: str
    room: int
    full: str


def file_name(slot: int) -> str:
    """The Names file's name: its save file's, ".txt" added."""
    return f"Virtual Families 2{slot}.ldw.txt"


def names_path(folder: Path, slot: int, stored: dict[Path, Path] | None = None) -> Path:
    """Where the slot's Names file is read and written: the older layout's Names folder or the save's own
    (vf2_save_layout.place). `stored`: for a backup, where it keeps a long file under a short name
    (vf2_save_backup.long_places)."""
    return layout.place(folder, FOLDER, file_name(slot), stored)


def size(text: str) -> int:
    """Bytes of ``text`` in the save's stored form (vf2_game_text.encode)."""
    return len(game_text.encode(text))


def name_problem(full: str) -> str | None:
    """Why ``full`` cannot be a name (None when it can): 1..NAME_BOX_BYTES bytes as stored (no separate
    character cap), no control characters."""
    if not full:
        return "A name needs at least one character."
    for ch in full:
        cp = ord(ch)
        if cp < 0x20 or 0x7F <= cp < 0xA0:
            return "A name cannot hold control characters (tabs, line breaks)."
        if 0xD800 <= cp <= 0xDFFF:
            return "A name cannot hold a lone surrogate."
    if size(full) > NAME_BOX_BYTES:
        return (f"A name can be at most {NAME_BOX_BYTES:,} bytes (this one is {size(full):,}); some characters, "
                "such as joined emoji, take many bytes.")
    return None


_CRC = re.compile(r"[0-9A-Fa-f]{8}")


def crc_of(body: str) -> str:
    """The checksum column of a record: CRC-32 (zlib) of the UTF-8 bytes of ``short<TAB>room<TAB>whole``, as 8
    upper-case hex digits."""
    return "%08X" % zlib.crc32(body.encode("utf-8", "surrogatepass"))


def record_line(entry: Entry) -> str:
    """One record of a "VF2 Names 2" file, without its line feed."""
    body = f"{entry.short}\t{entry.room}\t{entry.full}"
    return f"{body}\t{crc_of(body)}"


def parse(data: bytes) -> list[Entry]:
    """A Names file's entries (in file order); anything not valid is left out (as the DLL's LoadSlot): a version 2 line
    whose CRC-32 does not match, or that is cut short or merged with another, is skipped."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return []
    lines = text.split("\n")
    header = lines[0].rstrip("\r") if lines else ""
    if header not in (HEADER, HEADER_V1):
        return []
    version = 2 if header == HEADER else 1
    out: list[Entry] = []
    seen: set[str] = set()
    for line in lines[1:]:
        line = line.rstrip("\r")
        if version == 2:
            body, tab, crc = line.rpartition("\t")
            if not tab or not _CRC.fullmatch(crc) or crc_of(body).lower() != crc.lower():
                continue
            line = body
        parts = line.split("\t")
        if len(parts) != 3 or not parts[1].isdigit() or not parts[1].isascii():
            continue
        short, room, full = parts[0], int(parts[1]), parts[2]
        if (short in seen or not short.endswith(MARK) or name_problem(full) is not None
                or not 1 <= room < NAME_BOX_BYTES or size(short) > room or size(short) > 24):
            continue
        seen.add(short)
        out.append(Entry(short, room, full))
    return out


def render(entries: list[Entry]) -> bytes:
    return ("\n".join([HEADER] + [record_line(e) for e in entries]) + "\n").encode("utf-8")


def read(path: Path) -> list[Entry]:
    try:
        return parse(lp.long_path(Path(path)).read_bytes())
    except OSError:
        return []


def read_slot(folder: Path, slot: int, stored: dict[Path, Path] | None = None) -> list[Entry]:
    return read(names_path(folder, slot, stored))


def merged(old: list[Entry], new: list[Entry]) -> list[Entry]:
    """The records a Names file keeps when ``new`` ones are added to the ``old`` ones it holds: every old record, in
    its order, then each new one whose short form is not there yet. A record is never removed or changed: the first
    record of a short form wins (as parse and the DLL's LoadSlot read it), so a short form already in a save never
    starts to stand for another name (the Virtual Villagers patcher's src/vv_long_names.write, the same rule)."""
    have = {e.short for e in old}
    out = list(old)
    for e in new:
        if e.short not in have:
            have.add(e.short)
            out.append(e)
    return out


def write(path: Path, entries: list[Entry]) -> None:
    """Keep ``entries`` in a Names file, append-only (``merged``: the file's own records stay first, unchanged, and a
    new record whose short form the file already holds is left out). The whole file is made in a temporary file
    beside it, flushed to the disk, and moved over the old one; when the move is refused the file is written in place
    (never emptied first). Then it must read back as written. A file that is there but cannot be read raises OSError
    and is left exactly as it is: it is never replaced by fewer records."""
    path = Path(path)
    try:
        old = parse(lp.long_path(path).read_bytes())
    except FileNotFoundError:
        old = []
    data = render(merged(old, list(entries)))
    lp.long_path(path.parent).mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:12]}.tmp")
    try:
        with open(lp.long_path(tmp), "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.replace(lp.long_path(tmp), lp.long_path(path))
        except OSError:
            with open(lp.long_path(path), "r+b" if lp.long_path(path).exists() else "wb") as handle:    # refused: in place, never emptied first
                handle.write(data)
                handle.truncate()
                handle.flush()
                os.fsync(handle.fileno())
    finally:
        if lp.long_path(tmp).exists():
            lp.long_path(tmp).unlink()
    if lp.long_path(path).read_bytes() != data:
        raise OSError(f"{path} did not read back as written")
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf2_save_layout)


def short_form(full: str, room: int, taken: dict[str, str]) -> str:
    """What the save field of ``room`` bytes stores for ``full``, given the short forms already ``taken`` (short ->
    name, in file order). The same rule as the DLL's ShortFor (b200names.inc):

    * a short form already standing for this very name, that fits, is used again;
    * a name that fits and is no short form of another name is stored as it is;
    * else the longest start that fits with the mark (trailing spaces dropped) + "...", then + "2...", "3...", ...
      until one is not taken."""
    for short, name in taken.items():
        if name == full and size(short) <= room:
            return short
    if size(full) <= room and full not in taken:
        return full
    n = 1
    while True:
        tail = MARK if n == 1 else f"{n}{MARK}"
        if len(tail) > room:
            raise ValueError("no room for a short form")
        head = game_text.decode(game_text.fit(full, room - len(tail))).rstrip(" ")
        short = head + tail
        if short not in taken:
            return short
        n += 1


def full_name(stored: str, entries) -> str:
    """The whole name for a name as the save stores it (itself when it is no short form)."""
    for e in entries:
        if e.short == stored:
            return e.full
    return stored


class Book:
    """Every slot's Names file in one save folder: what the readers show, and what the tools write."""

    def __init__(self, folder: Path, stored: dict[Path, Path] | None = None):
        """`stored`: for a backup's Book, where the backup keeps a long file under a short name
        (vf2_save_backup.long_places)."""
        self.folder = Path(folder)
        self.slots: dict[int, list[Entry]] = {s: read_slot(self.folder, s, stored) for s in SLOTS}

    def taken(self) -> dict[str, str]:
        """Every short form of every slot (a family name's short form shows in the slot menu beside the others')."""
        out: dict[str, str] = {}
        for slot in SLOTS:
            for e in self.slots[slot]:
                out.setdefault(e.short, e.full)
        return out

    def full(self, slot: int, stored: str) -> str:
        """``stored`` as a family member of ``slot`` (or any slot's family name) is called."""
        for e in self.slots.get(slot, []):
            if e.short == stored:
                return e.full
        for s in SLOTS:
            for e in self.slots[s]:
                if e.short == stored:
                    return e.full
        return stored

    def store(self, slot: int, full: str, room: int) -> tuple[str, Entry | None]:
        """The short form to store for ``full`` in ``slot``'s field of ``room`` bytes, and the new line for the slot's
        Names file (None when none is needed). Nothing is written here."""
        short = short_form(full, room, self.taken())
        if short == full:
            return short, None
        for e in self.slots[slot]:
            if e.short == short:
                return short, None
        return short, Entry(short, room, full)

    def add(self, slot: int, entry: Entry) -> None:
        self.slots[slot] = [e for e in self.slots[slot] if e.short != entry.short] + [entry]

    def rendered(self, slot: int) -> bytes:
        return render(self.slots[slot])

    def write_slot(self, slot: int) -> None:
        write(names_path(self.folder, slot), self.slots[slot])
