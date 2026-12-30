"""Copy Player Slot: copy one Virtual Families 2 family, with every file kept for it, into an empty save slot of the
same save folder (or, after a warning, over another family's slot) under a new name, in a closed game's saves.

Modelled on the Fish and Plant Tycoon patcher's Copy Slot (src/save_tools.py copy_slot), on Virtual Families 2's own
layout. Every file below was found by reading the code that writes it.

What belongs to save slot N (1-5)
    * "Virtual Families 2<N>.ldw": the family's save (ldwGameState::MakeGameStatePath; docs/vf2-save-format.md
      section 1).
    * "Virtual Families 2<N+20>.ldw": the game's previous save of the slot, when it keeps one (ldwGameState::Save
      renames N to N+20 before it writes N; the game never loads it).
    * "Virtual Families 2 Patcher Data\\Children\\Virtual Families 2<N>.ldw.dat" and "...<N+20>.ldw.dat": Up to 28
      Children (runtime/native/b200kids/b200kids.cpp, SidecarPath: the save file's name plus ".dat").
    * "Virtual Families 2 Patcher Data\\Outfits\\Virtual Families 2<N>.ldw.dat" and "...<N+20>.ldw.dat": the
      outfit pictures (runtime/native/b200outfits/b200outfits.cpp, SidecarPath).
    * "Virtual Families 2 Patcher Data\\Revive\\Virtual Families 2<N>.ldw.dat" and "...<N+20>.ldw.dat": the Revive
      snapshots of the family members who died (src/vf2_revive.py), keyed like the Children file.
    * "Virtual Families 2 Patcher Data\\Skin Tones\\Virtual Families 2<N>.ldw.dat" and "...<N+20>.ldw.dat": the
      family members' skin tones (runtime/native/b200skin/b200skin.cpp, src/vf2_skin_tones.py), keyed the same way.
    * "Virtual Families 2 Patcher Data\\Time Skip\\Virtual Families 2<N>.ldw.dat": Choose Time Skip Amount's paid
      time skip under way (runtime/native/b200time/b200time_time.inc SkipFilePath, written at every save of the
      slot while one is under way and removed when none is; a load of the slot goes on with it, not charged again,
      when most of the family members it names are at home at its ages). Moved and deleted with the slot (and an
      "...<N+20>.ldw.dat" one too, as the sidecars), but never copied: the copy would be a second time skip of the
      same purchase, lived again and never paid for. Each one left out is listed (CopyResult.skipped, with why), so
      the copy's message and the Run Log say so; a damaged one, which b200time never reads, is listed the same way.
    * Each "Virtual Families 2 Patcher Data\\<kind>" file above may instead be in the save's own folder, "Virtual
      Families 2 Patcher\\Save <N>\\Data\\<kind>", or have its short name, "Patcher\\Save <N>\\<kind>.dat"
      (src/vf2_save_layout.py, docs/per-save-folders.md): each is read
      where the router reads it, its copy written in the same place for the target (Save <target>\\Data\\<kind>
      for one in Save <N>\\Data), and a stale copy in another place is listed and left out. So are the files of the
      next folder, whose short names are in "Patcher\\Save <N>".
    * "Virtual Families 2 Patcher\\Save <N>\\": the Family History log (Logs\\Family History\\Family History
      <k>.txt, runtime/native/b200history/b200history.cpp HistoryFile) and the Family Tree Maker's tree file and
      edits (Data\\Family Tree, vf2_tree_memory.tree_file and vf2_family_tree.data_folder), and anything else kept
      there. Its "Family Tree" folder (the tree's picture, page and report, vf2_family_tree.reports_folder) is not
      copied: those are made again from the save every time the tree is made, and a copy would show the old name
      and save number.
    * In the shared settings file "Virtual Families 20.ldw": the slot's slot-menu entry (0x15 bytes at +0x10) and its
      in-use flag (+0x79 + N - 1) (docs/vf2-save-format.md section 7).
    Not per slot, so never copied: ldwLog.txt and wc.dat (shared), the set-aside ".unreadable-K.dat" sidecars (a
    DLL set them aside because they did not describe their save), and the Time Controls and Store Refresh settings
    (vf2time.ini and the like: they sit beside the game, not the saves; Choose Time Skip Amount's time skip under way
    is kept with the slot, above).

The copy, and how each file stays valid for the copied, renamed save
    * The save is copied byte for byte, then the new name is written where Rename Family writes it (gs+0x25ABC,
      vf2_rename_family). The previous save N+20 is copied too, renamed only when it still holds the old name (as
      Rename Family does). The copies are read back with vf2_save_reader and must parse exactly as the originals,
      but for the name.
    * The settings file gets the target's slot-menu entry (the new name) and its in-use flag, as the game's own
      new-player box writes them; nothing else in it changes. These are its only per-slot fields (docs/vf2-save-
      format.md section 7 lists every field), and they are what the game itself rebuilds at every start:
      theGameState::Load() loads each slot's save and gives one that loads its player name and a set flag.
    * Nothing of a slot lives outside the save folder: the game keeps nothing per slot in the registry (its only
      registry calls are ATL's COM registrar) or elsewhere, and the patcher's DLLs keep nothing per slot beside the
      game (their .ini and .log files there are shared).
    * Children and Outfits sidecars hold the FNV-1a 64 hash and the size of the save file they were written with
      (+24 and +32) and an FNV-1a 64 of every byte before the last 8. Each one is checked as its DLL reads it; one
      that describes the source's save N (or N+20) is re-keyed to the hash and size of that save's copy, with its
      checksum made again, and then checked again against the copy. A sidecar the DLL would take for another save
      (a valid one that describes neither) is copied unchanged: the DLL treats it for the copy exactly as for the
      original. A damaged one is not copied: the DLL would only set it aside.
    * The Family History log: every file's first line, "Family: <name> (Save <N>)", says Save <target>; when the
      name changes, a "Family Renamed" record (Rename Family's) is added to the newest file. The Family Tree
      Maker's tree files (".tree") get the new slot and family name; file names that say "Save <N>" say the
      target's number.
    * The family's Custom Events e-mails waiting on its computer (vf2_rename_family.MAIL_FILE) wait for the copy too,
      as it has the money that was paid for them; a replaced family's go with it.
    * Not copied: "Save <N>\\Family Tree" (made again each time) and "Save <N>\\Logs\\Reconciliation" (the read-only
      reconciliation's report, vf2_reconcile: written again the next time a family window shows the slot; a copy
      would name the source's slot). Each report file left out is listed (CopyResult.skipped).

Safety
    * Refused while the game that uses the save folder is running. The target is any slot but the source.
    * Empty slots (the owner, 2026-11-01: "the game sees (game name)1-5.ldw as player slots"): a slot is empty when
      it has no "Virtual Families 2<N>.ldw", whatever the settings file says, and a slot with a save is a player
      even if the settings call it NEW PLAYER. This is the game's own rule: at every start theGameState::Load()
      loads each slot's save and sets the slot's in-use flag and entry only when it loads (NEW PLAYER and a clear
      flag otherwise); the Change Player list and New Player then go by that flag.
    * Replacing a family (the owner, 2026-11-01: "able to overwrite existing slots (with a confirmation prompt)"):
      a slot that holds a family is written only when the caller passes replace=True, after a Yes to a prompt that
      names the family replaced (confirmation_text, in the words all the patchers share).
    * Before anything is written the whole save folder is backed up with Back Up Saves' own copier, as
      "Backups\\<YYYY-MM-DD HH-MM-SS> Before Copy".
    * The target's own files are never overwritten or deleted, and none stays attached to the copy: the replaced
      family's save, or a deleted family's leftovers in an empty slot, and in both cases the previous save, the
      sidecars (and those a DLL set aside), the Time Skip file and the patcher's Save <N> folders are moved, keeping
      their paths, into "Backups\\<YYYY-MM-DD HH-MM-SS> Replaced Save <N>". Nothing reads that folder
       (see aside_folder) and Restore Saves never offers it; a failure moves everything back.
    * Every file is written to a temporary file first, then moved into place; a new file never replaces one that
      is there, and the settings file is replaced as Rename Family replaces it. Every file is read back. Any
      failure removes every file the copy made, puts the settings file and every set-aside file back, and so
      leaves the folder as it was. No other slot's file is ever opened for writing.

Nothing here touches Tk; the GUI runs it on a worker thread, and the tests drive it against a temporary save folder
with a fake process list.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
import struct
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_family_history as family_history
import vf2_long_paths as lp
import vf2_names as names
import vf2_rename_family as rename
import vf2_save_backup as save_backup
import vf2_save_layout as layout
import vf2_save_reader as reader

SLOTS = tuple(reader.FAMILY_SLOTS)
BACKUP_LABEL = save_backup.BEFORE_COPY
MAX_LENGTH = rename.MAX_LENGTH
PATCHER_FOLDER = "Virtual Families 2 Patcher"           # vf2_genealogy.PATCHER_FOLDER (b200history.cpp kSaves)
# b200kids / b200outfits / b200skin / b200slots / b200layers SidecarPath; vf2_revive; b200upgrades DoublersPath
SIDECAR_FOLDERS = ("Children", "Outfits", "Revive", "Skin Tones", "Item Slots", "Furniture Layers", "Doublers")
SIDECAR_WHAT = {"Children": "Up to 28 Children", "Outfits": "outfit pictures", "Revive": "Revive snapshots",
                "Skin Tones": "skin tones", "Item Slots": "item slots out of sight",
                "Furniture Layers": "furniture layers", "Doublers": "Money and Food Doublers"}
# b200time_time.inc SkipFilePath: Choose Time Skip Amount's paid time skip under way, the slot's, but never copied
TIME_SKIP_FOLDER = "Time Skip"
SLOT_DATA_FOLDERS = SIDECAR_FOLDERS + (TIME_SKIP_FOLDER,)  # every kind of per-save files: moved, deleted
TIME_SKIP_WHY = ("the time skip under way, years lived {done} of {years}: it goes on in Save {source} and Save {target} "
                 "starts with none, so it is never lived or paid for twice")
TIME_SKIP_DAMAGED = "its Time Skip file is damaged; its DLL never reads it"
# A file in both places (the older layout's folder and the save's own, src/vf2_save_layout.py): only the one the
# router reads is copied
OTHER_PLACE_WHY = "a second copy of the file, in another place: its DLL reads the one written last"
EXPORTS_FOLDER = "Family Tree"                          # Save <N>\Family Tree: made again each time; not copied
# Save <N>\Logs\Reconciliation: the read-only reconciliation's report (vf2_reconcile, "Logs\\" + REPORT_FOLDER),
# written again whenever a family window shows the slot. Neither copied nor moved.
REGENERATED = ("Logs", "Reconciliation")
REGENERATED_WHY = "the read-only reconciliation's report, written again the next time a family window shows the slot"
TREE_FORMAT = "Virtual Families 2 Patcher family tree"   # vf2_tree_memory.FORMAT
FLAG_FIRST = reader.HEADER_SIZE + 0x79                   # the settings file's in-use flag of slot 1 (gs+0x25B99)
REPLACED = "Replaced Save"                 # Backups\<date> Replaced Save <N>: what was in the slot (a move's too)

# The two sidecar formats (runtime/native/b200kids/b200kids.cpp and b200outfits.cpp, "the sidecar"): magic, version 1
# at +8, "VF2B200\0" at +12, the file's size at +20, the save file's FNV-1a 64 at +24 and its size at +32, and the
# FNV-1a 64 of every byte before the last 8 at the end.
KIDS_MAGIC = b"VF2KIDS\0"
OUTFITS_MAGIC = b"VF2OUTFT"
SIDECAR_TAG = b"VF2B200\0"
SIDECAR_VERSION = 1
KIDS_HEADER = 52
KIDS_ENTRY = 64
KIDS_MAX_ENTRIES = 22                                    # KIDS_MAX_EXTRA_CHILDREN: children 7 to 28
KIDS_HOUSEHOLD = 30
OUTFITS_SIZE = 188
# Scrollable Item Slots (runtime/native/b200slots/b200slots.cpp, "the sidecar"; the owner, 2026-12-04: "should have
# the same amount of slots as the decorate tab. Items are remembered in a dll"): the same header, then the 9 tray
# places it describes (72 bytes) at +36, the window's list place at +108, the count of records at +112, the records
# (16 bytes: list place, item, uses, picture) from +116, and the checksum at the end.
SLOTS_MAGIC = b"VF2SLOTS"
SLOTS_HEADER = 116
SLOTS_RECORD = 16
SLOTS_LIST_PLACES = 512                                  # the Decorate tab's storage (CFurnitureManager: 200h)
SLOTS_WINDOW = 7                                         # the tray's places 2 to 8
# Furniture Layering (runtime/native/b200layers/b200layers.cpp, "the sidecar"; the owner, 2026-12-07: "i want to be
# able to show things above/below other furniture!!!"): the same header, the count of records at +36, the records (24
# bytes: list place, item, x, y, orientation, step) from +40, and the checksum at the end.
LAYERS_MAGIC = b"VF2LAYER"
LAYERS_HEADER = 40
LAYERS_RECORD = 24
LAYERS_LIST_PLACES = 512                                 # CFurnitureManager: 200h pieces
LAYERS_STEP_LIMIT = 0x40000
# The Money Doubler and the Food Doubler (runtime/native/b200upgrades/b200upgrades.cpp, "the Doublers file"; the owner,
# 2026-12-13): the same header, the owned bits at +36 (bit 0 the Money Doubler, bit 1 the Food Doubler, at least one),
# and the checksum: 48 bytes. No file: the save owns neither.
DOUBLERS_MAGIC = b"VF2DBLRS"
DOUBLERS_SIZE = 48
DOUBLERS_BITS = 0x3
FNV_BASIS = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
_MASK = (1 << 64) - 1


class CopyError(Exception):
    """A copy that was refused or failed, with a reason a player can read."""


class GameRunning(CopyError):
    """The game that uses this save folder is running."""


def fnv1a64(data: bytes) -> int:
    value = FNV_BASIS
    for byte in data:
        value = ((value ^ byte) * FNV_PRIME) & _MASK
    return value


def save_path(folder: Path, number: int) -> Path:
    return folder / reader.save_file_name(number)


def slot_root(folder: Path, slot: int) -> Path:
    """<save folder>\\Virtual Families 2 Patcher\\Save <N> (vf2_genealogy.slot_root)."""
    return folder / PATCHER_FOLDER / f"Save {slot}"


def sidecar_name(number: int) -> str:
    """The name of save ``number``'s file of each kind: the save file's, ".dat" added."""
    return reader.save_file_name(number) + ".dat"


def sidecar_path(folder: Path, kind: str, number: int) -> Path:
    """Where save ``number``'s file of ``kind`` is read and written: the older layout's folder or the save's own
    (vf2_save_layout.place)."""
    return layout.place(folder, kind, sidecar_name(number))


def _older_only(folder: Path, paths: list[Path]) -> list[Path]:
    """Those of ``paths`` in the older layout's folder: the ones in a save's own folder go with its Save <N>."""
    return [p for p in paths if layout.is_older_layout(Path(p).relative_to(folder))]


# ---------------------------------------------------------------------------
# The sidecars
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Sidecar:
    save_hash: int
    save_size: int


def read_sidecar(kind: str, data: bytes) -> Sidecar | None:
    """The save a Children or Outfits sidecar describes, or None when its DLL would find it damaged (the checks of
    ReadSidecar in b200kids.cpp / b200outfits.cpp, as far as the file itself goes). A Revive file is read by
    vf2_revive.read_file and a Skin Tones file by vf2_skin_tones.read_file (the same header, hash and checksum
    places)."""
    if kind == "Revive":
        import vf2_revive
        snapshots = vf2_revive.read_file(data)
        return None if snapshots is None else Sidecar(snapshots.save_hash, snapshots.save_size)
    if kind == "Skin Tones":
        import vf2_skin_tones       # imported here: vf2_skin_tones imports vf2_rename_family, which this imports
        tones = vf2_skin_tones.read_file(data)
        return None if tones is None else Sidecar(tones.save_hash, tones.save_size)
    if kind == "Item Slots":
        return _read_slots_sidecar(data)
    if kind == "Furniture Layers":
        return _read_layers_sidecar(data)
    if kind == "Doublers":
        return _read_doublers_sidecar(data)
    magic = KIDS_MAGIC if kind == "Children" else OUTFITS_MAGIC
    if len(data) < 44 or data[:8] != magic or data[12:20] != SIDECAR_TAG:
        return None
    version, size = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 20)[0]
    if version != SIDECAR_VERSION or size != len(data):
        return None
    if kind == "Children":
        if len(data) < KIDS_HEADER + 8:
            return None
        count = struct.unpack_from("<I", data, 48)[0]
        if count > KIDS_MAX_ENTRIES or len(data) != KIDS_HEADER + count * KIDS_ENTRY + 8:
            return None
        for k in range(count):
            slot, _gender, state = struct.unpack_from("<iii", data, KIDS_HEADER + k * KIDS_ENTRY)
            if not 0 <= slot < KIDS_HOUSEHOLD or not 1 <= state <= 3:
                return None
    elif len(data) != OUTFITS_SIZE:
        return None
    if struct.unpack_from("<Q", data, len(data) - 8)[0] != fnv1a64(data[:-8]):
        return None
    save_hash, save_size = struct.unpack_from("<QI", data, 24)
    return Sidecar(save_hash, save_size)


def _read_slots_sidecar(data: bytes) -> Sidecar | None:
    """An Item Slots file's save, or None when b200slots.cpp's ReadSidecar would find the file itself damaged: its
    header, size, checksum, window and record places (each out of the window, once). Whether each item is one the game
    keeps is the DLL's own check when it loads the file."""
    if len(data) < SLOTS_HEADER + 8 or data[:8] != SLOTS_MAGIC or data[12:20] != SIDECAR_TAG:
        return None
    version, size = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 20)[0]
    offset, count = struct.unpack_from("<iI", data, 108)
    max_offset = SLOTS_LIST_PLACES - SLOTS_WINDOW
    if (version != SIDECAR_VERSION or size != len(data) or count > max_offset
            or len(data) != SLOTS_HEADER + count * SLOTS_RECORD + 8 or not 0 <= offset <= max_offset):
        return None
    if struct.unpack_from("<Q", data, len(data) - 8)[0] != fnv1a64(data[:-8]):
        return None
    seen = set()
    for k in range(count):
        place = struct.unpack_from("<i", data, SLOTS_HEADER + k * SLOTS_RECORD)[0]
        if not 0 <= place < SLOTS_LIST_PLACES or offset <= place < offset + SLOTS_WINDOW or place in seen:
            return None
        seen.add(place)
    save_hash, save_size = struct.unpack_from("<QI", data, 24)
    return Sidecar(save_hash, save_size)


def _read_layers_sidecar(data: bytes) -> Sidecar | None:
    """A Furniture Layers file's save, or None when b200layers.cpp's ReadSidecar would find it damaged: its header,
    size, checksum, and each record's list place (once) and step (not 0, within the limit)."""
    if len(data) < LAYERS_HEADER + 8 or data[:8] != LAYERS_MAGIC or data[12:20] != SIDECAR_TAG:
        return None
    version, size = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 20)[0]
    count = struct.unpack_from("<I", data, 36)[0]
    if (version != SIDECAR_VERSION or size != len(data) or count > LAYERS_LIST_PLACES
            or len(data) != LAYERS_HEADER + count * LAYERS_RECORD + 8):
        return None
    if struct.unpack_from("<Q", data, len(data) - 8)[0] != fnv1a64(data[:-8]):
        return None
    seen = set()
    for k in range(count):
        place = struct.unpack_from("<i", data, LAYERS_HEADER + k * LAYERS_RECORD)[0]
        step = struct.unpack_from("<i", data, LAYERS_HEADER + k * LAYERS_RECORD + 20)[0]
        if not 0 <= place < LAYERS_LIST_PLACES or place in seen or step == 0 or abs(step) > LAYERS_STEP_LIMIT:
            return None
        seen.add(place)
    save_hash, save_size = struct.unpack_from("<QI", data, 24)
    return Sidecar(save_hash, save_size)


def _read_doublers_sidecar(data: bytes) -> Sidecar | None:
    """A Doublers file's save, or None when b200upgrades.cpp's ReadDoublers would find it damaged: its header, size,
    checksum and bits (only the Money and Food Doublers' two)."""
    if len(data) != DOUBLERS_SIZE or data[:8] != DOUBLERS_MAGIC or data[12:20] != SIDECAR_TAG:
        return None
    version, size = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 20)[0]
    bits = struct.unpack_from("<I", data, 36)[0]
    if version != SIDECAR_VERSION or size != len(data) or bits & ~DOUBLERS_BITS:
        return None
    if struct.unpack_from("<Q", data, len(data) - 8)[0] != fnv1a64(data[:-8]):
        return None
    save_hash, save_size = struct.unpack_from("<QI", data, 24)
    return Sidecar(save_hash, save_size)


# b200time_time.inc "the skip's file": "VF2TSKIP", the version (2: 164 bytes; 1: 156, no step words), years asked for,
# years lived, years left, money charged, free (1 / 0), the 30 household slots' ages, the step under way's years and the
# slots not yet given it, then an FNV-1a 32 of all of that.
TIME_SKIP_MAGIC = b"VF2TSKIP"
TIME_SKIP_SIZES = {164: 2, 156: 1}
TIME_SKIP_YEARS = range(1, 73)                            # kSkipMinYears .. kSkipMaxYears
TIME_SKIP_STEP_YEARS = range(1, 4)                        # kSkipStepYears


def read_time_skip(data: bytes) -> tuple[int, int] | None:
    """(years asked for, years lived) of the time skip a Time Skip file holds, or None when b200time would not read it
    (SkipFileRead: its size, magic, version, hash and words). A file b200time reads always holds a paid time skip under
    way: SkipSaved removes it when none is."""
    version = TIME_SKIP_SIZES.get(len(data))
    if version is None or data[:8] != TIME_SKIP_MAGIC:
        return None
    value = 2166136261
    for byte in data[:-4]:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    if struct.unpack_from("<I", data, 8)[0] != version or struct.unpack_from("<I", data, len(data) - 4)[0] != value:
        return None
    years, done, left, charged, free = struct.unpack_from("<5i", data, 12)
    step, pending = struct.unpack_from("<iI", data, 152) if version >= 2 else (0, 0)
    under_way = step != 0 or pending != 0          # a step given to part of the family when the save was made
    if under_way and (step not in TIME_SKIP_STEP_YEARS or step > done or pending == 0 or pending >> 30):
        return None
    if years not in TIME_SKIP_YEARS or done < 0 or left < (0 if under_way else 1) or done + left != years \
            or charged < 0 or free not in (0, 1):
        return None
    return years, done


def rekeyed(data: bytes, save: bytes) -> bytes:
    """The sidecar describing ``save``: its hash and size, and the checksum made again. Nothing else changes."""
    body = data[:24] + struct.pack("<QI", fnv1a64(save), len(save)) + data[36:-8]
    return body + struct.pack("<Q", fnv1a64(body))


def sidecar_describes(kind: str, data: bytes, save: bytes) -> bool:
    """True when the sidecar's bytes validate as its DLL reads them and name ``save``'s hash and size."""
    sidecar = read_sidecar(kind, data)
    return sidecar is not None and sidecar.save_size == len(save) and sidecar.save_hash == fnv1a64(save)


def sidecar_rekeys(folder: Path, slot: int, saves,
                   places: dict[Path, Path] | None = None) -> list[tuple[Path, str, bytes, bytes]]:
    """The sidecars of ``slot`` to re-key after a tool rewrote some of its saves: (path, kind, bytes now, re-keyed).

    ``saves`` is (bytes before, bytes after) for each save the tool rewrote. b200kids and b200outfits take a sidecar
    as their save's only when it names the hash and size of the save as it is on disk (AfterLoad; b200kids otherwise
    keeps only the extra children still at home), so each Children and Outfits file of the slot (N and N+20: both
    DLLs also read the N+20 file for save N) that described one of those saves BEFORE the change is re-keyed to it,
    exactly as a copy's sidecar is (rekeyed: the hash, the size and the checksum, nothing else), and checked again.
    One that is damaged, describes none of them, or whose save did not change is left out. Nothing is written here.
    ``places``: where a file is when it is not at its own place in ``folder`` (a backup's long file kept under a
    short name in its Long Paths folder, vf2_save_backup.backup_contents). A file in both places (the older layout's
    folder and the save's own, vf2_save_layout) is re-keyed only where the router reads it (vf2_save_layout.place):
    re-keying the other copy too would write it last, and the router would then read that one.
    """
    saves = list(saves)
    out: list[tuple[Path, str, bytes, bytes]] = []
    for kind in SIDECAR_FOLDERS:
        for number in (slot, slot + reader.PREVIOUS_SAVE_OFFSET):
            for path in [layout.place(folder, kind, sidecar_name(number), places)]:
                try:
                    data = lp.long_path(path).read_bytes()
                except OSError:
                    continue
                for before, after in saves:
                    if sidecar_describes(kind, data, before):
                        if after != before:
                            updated = rekeyed(data, after)
                            if sidecar_describes(kind, updated, after):
                                out.append((path, kind, data, updated))
                        break
    return out


# ---------------------------------------------------------------------------
# The slots
# ---------------------------------------------------------------------------


@dataclass
class SlotInfo:
    slot: int
    name: bytes | None              # the family's name in its save, or None
    used: bool                      # a save file is there, or the settings file marks the slot in use
    problem: str | None = None      # why it cannot be copied from

    @property
    def label(self) -> str:
        if self.name is not None:
            return f"Save {self.slot}: {rename.shown(self.name)}"
        if not self.used:
            return f"Save {self.slot}: (empty)"
        return f"Save {self.slot}: (a save the game cannot load)"


def _settings_bytes(folder: Path) -> bytes | None:
    try:
        data = lp.long_path(rename.settings_path(folder)).read_bytes()
    except OSError:
        return None
    try:
        reader.parse_settings(data)
    except reader.SaveFormatError:
        return None
    return data


def in_use_flag(settings: bytes, slot: int) -> bool:
    return settings[FLAG_FIRST + slot - 1] != 0


def read_slots(folder: Path) -> list[SlotInfo]:
    """Each slot: its family's name, whether it is in use, and why it cannot be copied (None if it can)."""
    settings = _settings_bytes(folder)
    infos: list[SlotInfo] = []
    for slot in SLOTS:
        path = save_path(folder, slot)
        if not lp.long_path(path).exists():
            # No save: an empty New Player slot, whatever the settings' stale entry says (target_problem).
            infos.append(SlotInfo(slot, None, False, "This slot has no family."))
            continue
        try:
            name = rename.save_name(lp.long_path(path).read_bytes())
        except OSError as exc:
            infos.append(SlotInfo(slot, None, True, f"The save could not be read: {exc}"))
            continue
        info = SlotInfo(slot, name, True)
        if name is None:
            info.problem = f"{path.name} is not a Virtual Families 2 save the game can load."
        elif settings is None:
            info.problem = f"The settings file {rename.settings_path(folder).name} could not be read."
        infos.append(info)
    return infos


def slot_is_empty(folder: Path, slot: int) -> bool:
    """No "Virtual Families 2<N>.ldw": an empty New Player slot, whatever the settings' entry and flag say. The game
    rebuilds both from the saves at every start (theGameState::Load(): the flag is set only for a save that loads)."""
    return not lp.long_path(save_path(folder, slot)).exists()


def target_problem(folder: Path, slot: int, replace: bool = False) -> str | None:
    """Why ``slot`` cannot receive a copy, or None. A slot with a save is refused unless ``replace`` (the player said
    Yes to replacing that family); an empty slot (slot_is_empty) is always offered."""
    if slot not in SLOTS:
        return f"There is no save slot {slot}."
    if not slot_is_empty(folder, slot) and not replace:
        return (f"Save {slot} is in use ({reader.save_file_name(slot)} is there). It is replaced only after you agree "
                "to replace that family.")
    if _settings_bytes(folder) is None:
        return f"The settings file {rename.settings_path(folder).name} could not be read."
    return None


def confirmation_text(folder: Path, source: int, name: bytes | None, target: int, new_name: str,
                      when: datetime | None = None) -> str:
    """The question asked before a copy, in the words all the patchers share (the owner, 2026-10-31: every Copy Player
    Slot has a confirmation prompt; 2026-11-01: replacing a family says which family is replaced). ``when`` is the
    time the copy will be given (copy_slot's ``now``), so the folder named here is the one made."""
    when = when or datetime.now()
    old = target_family_name(folder, target)
    aside = f"{save_backup.BACKUPS_FOLDER}\\{when:%Y-%m-%d %H-%M-%S} {REPLACED} {target}"
    tail = f"The whole save folder ({folder}) is backed up first"
    if not slot_is_empty(folder, target):
        return (f"Save {target} holds the {old} family. It will be replaced by a copy of {rename.shown(name)} "
                f"(Save {source}), named {new_name}. {tail}, and {old}'s files are kept in {aside}. Replace it?")
    return (f"Save {target} is empty. It will get a copy of {rename.shown(name)} (Save {source}), named {new_name}. "
            f"{tail}. Copy it?")


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


@dataclass
class NewFile:
    path: Path              # where the copy goes (never a file that is there)
    data: bytes
    source: Path
    what: str               # for the result: "the save", "Up to 28 Children (re-keyed to the copy)", ...
    describes: int | None = None    # a sidecar: the number of the copied save it must describe (N or N+20)


@dataclass
class CopyPlan:
    folder: Path
    source: int
    target: int
    old_name: bytes
    new_name: str
    original: bytes = b""   # the family's save as it was read
    files: list[NewFile] = field(default_factory=list)
    settings: rename.FileChange | None = None
    set_aside: list[tuple[Path, Path]] = field(default_factory=list)     # (leftover, where it goes)
    notes: list[str] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    replaced: bytes | None = None   # the target's own save as it was read, when a family is replaced
    stored_name: str = ""           # the name as the copy's save stores it: new_name, or its short form (vf2_names)
    aside_folder: Path | None = None    # Backups\<date> Replaced Save <N>, where the target's files go
    links: list[Path] = field(default_factory=list)     # links met: never entered, copied or moved through
    mail: rename.FileChange | None = None   # the waiting Custom Events e-mails: the copy has the family's too


# aside_folder's names, "<YYYY-MM-DD HH-MM-SS> Replaced Save <N>", and the ones made before the short names, "Replaced by
# copy|move <YYYY-MM-DD HH-MM-SS> - Save <N> - <old name>".
_STAMP = r"\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}"
_ASIDE_SLOT = re.compile(rf"^(?:Replaced by (?:copy|move) {_STAMP} - Save (?P<old>[1-5]) - |"
                         rf"{_STAMP}(?: \d+)? {REPLACED} (?P<new>[1-5])$)", re.I)


def aside_slot(name: str) -> int | None:
    """The slot whose files a set-aside folder holds, or None for any other folder (of an older name, only the FIRST
    "- Save <N> -" is the slot: a family may be named "A - Save 1 - B")."""
    match = _ASIDE_SLOT.match(name or "")
    return int(match["old"] or match["new"]) if match else None


def target_family_name(folder: Path, target: int) -> str:
    """The name of the family whose files are in the target slot: its save's, else its previous save's (a deleted
    family's leftovers), else "(no name)"."""
    for number in (target, target + reader.PREVIOUS_SAVE_OFFSET):
        try:
            name = rename.save_name(lp.long_path(save_path(folder, number)).read_bytes())
        except OSError:
            continue
        if name is not None:
            return rename.shown(name)
    return "(no name)"


def aside_folder(folder: Path, when: datetime, target: int) -> Path:
    """<save folder>\\Backups\\<date> Replaced Save <N> ("<date> 2 ..." when taken): where a replaced family's files and an empty
    slot's leftovers go, keeping their paths. Nothing reads it: the game opens only exact save names in the save
    folder, the DLLs only their own sidecar paths, Back Up Saves copies everything but Backups and offers only
    the backups for a restore, and the patcher's readers look only at the slot's own paths."""
    backups, stamp = folder / save_backup.BACKUPS_FOLDER, f"{when:%Y-%m-%d %H-%M-%S}"
    candidate, k = backups / f"{stamp} {REPLACED} {target}", 2
    while lp.long_path(candidate).exists():
        candidate = backups / f"{stamp} {k} {REPLACED} {target}"
        k += 1
    return candidate


def _linked(folder: Path, path: Path, links: list[Path] | None) -> bool:
    """Whether a link (a junction or a symbolic link: vf2_long_paths.is_link) is on the way from ``folder`` to
    ``path`` (that path included); the link is added to ``links`` (once) when given."""
    link = lp.link_on_the_way(folder, Path(path).relative_to(folder))
    if link is not None and links is not None and link not in links:
        links.append(link)
    return link is not None


def refuse_links_in_the_way(folder: Path, paths, set_aside=(), error: type[Exception] | None = None) -> None:
    """Refuse (``error``, CopyError by default; nothing changed) when a file a tool would write, move or set aside
    (``paths``, each under ``folder``) lies behind a link (a junction or a symbolic link): it would land in, or be
    taken from, the place the link names. A link that is one of ``set_aside``, or inside one (moved aside with it,
    as the link), is not in the way of what is written after it."""
    aside = [[part.casefold() for part in Path(p).parts] for p in set_aside]
    for path in paths:
        link = lp.link_on_the_way(folder, Path(path).parent.relative_to(folder))
        parts = [part.casefold() for part in link.parts] if link is not None else []
        if link is not None and not any(parts[:len(place)] == place for place in aside):
            raise (error or CopyError)(
                f"{link} is a link (a junction or a symbolic link) to another place. Nothing is ever written, moved "
                "or deleted through a link, so nothing was changed.")


def merged_links(*lists: list[Path]) -> list[Path]:
    """Every link once (by its path, without case), in the order met."""
    seen: set[str] = set()
    out: list[Path] = []
    for path in (p for links in lists for p in links):
        if str(path).casefold() not in seen:
            seen.add(str(path).casefold())
            out.append(Path(path))
    return out


def leftovers(folder: Path, target: int, replace: bool = False, links: list[Path] | None = None) -> list[Path]:
    """The target slot's own files, which the copy would otherwise write over or leave attached to it: the save
    (only when a family is replaced), the previous save, the sidecars (and the ones a DLL set aside), the Time Skip
    file and the patcher's folders for the slot. In an empty slot they are what a deleted family left (the game's
    delete removes only the save itself). A linked folder is never listed (each link met is added to ``links``
    when given); a link among them is set aside as the link, never the place it names."""
    previous = target + reader.PREVIOUS_SAVE_OFFSET
    found = [save_path(folder, target)] if replace else []
    found.append(save_path(folder, previous))
    # the older layout's files; those in the save's own folders (vf2_save_layout) go with its Save <N>, below
    for kind in SLOT_DATA_FOLDERS:
        for number in (target, previous):
            found += _older_only(folder, layout.places(folder, kind, sidecar_name(number)))
            where = layout.kind_folders(folder, kind, target)[0]
            if not _linked(folder, where, links) and lp.long_path(where).is_dir():
                prefix = (reader.save_file_name(number) + ".unreadable-").casefold()
                found += sorted(p for p in lp.iterdir(where)
                                if lp.long_path(p).is_file() and p.name.casefold().startswith(prefix) and p.suffix.casefold() == ".dat")
    # the whole names of the family that was there
    found += _older_only(folder, layout.places(folder, names.FOLDER, names.file_name(target)))
    found += layout.slot_roots(folder, target)
    return [path for path in found if os.path.lexists(lp.long_path(path))]


_SAVE_WORD = r"(?<![0-9])Save {n}(?![0-9])"
_HEADER = re.compile(rb"\AFamily: (?P<name>[^\r\n]*) \(Save (?P<slot>[0-9]+)\)")


def _retarget_name(name: str, source: int, target: int) -> str:
    return re.sub(_SAVE_WORD.format(n=source), f"Save {target}", name)


def regenerated(inner: Path) -> bool:
    """A file inside "Save <N>" (``inner``: relative to it) that a family window writes again: the reconciliation
    report (REGENERATED)."""
    parts = tuple(p.casefold() for p in Path(inner).parts)
    return len(parts) > len(REGENERATED) and parts[:len(REGENERATED)] == tuple(p.casefold() for p in REGENERATED)


def _patcher_files(root: Path, links: list[Path] | None = None) -> list[Path]:
    """Every file under the slot's patcher folder, relative, except the Family Tree Maker's pictures (Family Tree).
    A link (a junction or a symbolic link), ``root`` itself or its parent folder too, is never entered or listed;
    each one met is added to ``links`` when given."""
    found: list[Path] = []

    def walk(folder: Path, relative: Path) -> None:
        for entry in sorted(lp.iterdir(folder), key=lambda item: item.name.casefold()):
            if lp.is_link(entry):
                if links is not None:
                    links.append(entry)
                continue
            if relative == Path() and lp.long_path(entry).is_dir() and entry.name.casefold() == EXPORTS_FOLDER.casefold():
                continue
            if lp.long_path(entry).is_dir():
                walk(entry, relative / entry.name)
            elif lp.long_path(entry).is_file():
                found.append(relative / entry.name)

    if not _linked(root.parent.parent, root, links) and lp.long_path(root).is_dir():
        walk(root, Path())
    return found


def _history_file(relative: Path) -> bool:
    parts = [part.casefold() for part in relative.parts]
    return parts[:2] == ["logs", "family history"] and relative.suffix.casefold() == ".txt"


def _history_number(relative: Path) -> int:
    match = re.search(r"(\d+)$", relative.stem)
    return int(match.group(1)) if match else 0


def history_record(old: str, new: str, source: int, when: datetime, number: int) -> bytes:
    """Rename Family's "Family Renamed" record, with the slot the family was copied from."""
    text = (f"[{when:%Y-%m-%d %H:%M:%S}] Family Renamed {number}\r\n"
            f"  Old name: {old or '(no name)'}\r\n  New name: {new}\r\n  Copied from: Save {source}\r\n\r\n")
    return family_history.log_bytes(text)


def tree_edits_file(relative: Path) -> bool:
    """Whether ``relative`` (in the slot's patcher folder) holds the Family Tree Maker's edits: its edits file or a
    tree file, in Data\\Family Tree."""
    parts = [part.casefold() for part in relative.parts]
    return parts[:2] == ["data", "family tree"] and len(parts) == 3 and relative.suffix.casefold() in (".json", ".tree")


def with_picture_places(data: bytes, places: dict[str, Path]) -> bytes:
    """A tree edits file's bytes with each picture it names by its place (a pasted picture, in the slot's own
    Data\\Family Tree\\Pictures) named where that file goes (``places``: picture_place(the file) -> its new place). Any
    other picture, and a file that names none of them, stays as it is."""
    try:
        text = data.decode("utf-8")
        value = json.loads(text)
    except (UnicodeDecodeError, ValueError):
        return data
    changed = False

    def moved(item):
        nonlocal changed
        if isinstance(item, dict):
            return {k: moved(v) for k, v in item.items()}
        if isinstance(item, list):
            return [moved(v) for v in item]
        if isinstance(item, str) and Path(item).is_absolute():
            new = places.get(picture_place(item))
            if new is not None:
                changed = True
                return str(new)
        return item
    value = moved(value)
    if not changed:
        return data
    if text.startswith('{\n "'):                                       # a tree file (vf2_tree_memory.write_tree_file)
        return json.dumps(value, indent=1).encode("utf-8")
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")       # Edits.save


def picture_place(path) -> str:
    """A file's place as with_picture_places compares it: Windows' own rule (either slash, any case)."""
    return os.path.normcase(os.path.normpath(str(path)))


def _slot_files(plan: CopyPlan) -> list[tuple[Path, Path]]:
    """Every file of the source's folders but its data files (copied under the target's numbers, _plan_sidecars):
    (where it is, its long name inside "Save <N>"). One in two places: only the one the router reads
    (vf2_save_layout.route); the other is listed as left out."""
    folder, long_root = plan.folder, slot_root(Path(), plan.source)
    found: dict[str, list[tuple[Path, Path]]] = {}
    for root in layout.slot_roots(folder, plan.source):
        for relative in _patcher_files(root, plan.links):
            place = root.relative_to(folder) / relative
            if layout.data_kind(place) is None:
                inner = layout.key(place).relative_to(long_root)
                found.setdefault(str(inner).casefold(), []).append((root / relative, inner))
    out = []
    for places in found.values():
        read = places[0]
        if len(places) > 1:
            routed = picture_place(layout.route(folder / long_root / read[1]))
            read = next((p for p in places if picture_place(p[0]) == routed), read)
            plan.skipped += [(path, OTHER_PLACE_WHY) for path, _inner in places if path != read[0]]
        out.append(read)
    return out


def _plan_patcher_folder(plan: CopyPlan, when: datetime) -> None:
    folder, source, target = plan.folder, plan.source, plan.target
    history: list[NewFile] = []
    edits: list[NewFile] = []
    places: dict[str, Path] = {}
    for path, relative in _slot_files(plan):
        if regenerated(relative):
            plan.skipped.append((path, REGENERATED_WHY))
            continue
        data = lp.long_path(path).read_bytes()
        moved = slot_root(Path(), target).joinpath(*[_retarget_name(part, source, target) for part in relative.parts])
        if layout.is_short(path.relative_to(folder)):                   # where the source's is: by its short name
            moved = layout.short(moved) or moved
        what = "patcher file"
        if _history_file(relative):
            what = "Family History log"
            header = _HEADER.match(data)
            if header and header.group("slot") == str(source).encode():
                data = data[:header.start("slot")] + str(target).encode() + data[header.end("slot"):]
        elif relative.suffix.casefold() == ".tree":
            what = "Family Tree Maker tree file"
            try:
                tree = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                tree = None
            if isinstance(tree, dict) and tree.get("format") == TREE_FORMAT:
                if "slot" in tree:
                    tree["slot"] = target
                if "family" in tree:
                    tree["family"] = plan.new_name
                data = json.dumps(tree, indent=1).encode("utf-8")       # as vf2_tree_memory.write_tree_file
            else:
                plan.notes.append(f"{relative} is not a tree file the Family Tree Maker reads; copied as it is.")
        entry = NewFile(folder / moved, data, path, what)
        plan.files.append(entry)
        # by its long place too: the tree names a pasted picture as it was when it was pasted
        for place in (path, folder / slot_root(Path(), source) / relative):
            places[picture_place(place)] = folder / moved
        if tree_edits_file(relative):
            edits.append(entry)
        if what == "Family History log":
            history.append(entry)
    for entry in edits:
        entry.data = with_picture_places(entry.data, places)            # the copy's own pictures, never the source's
    old = rename.shown(plan.old_name)
    if history and old != plan.new_name:
        number = 1
        for entry in history:
            text = family_history.log_text(entry.data)
            number = max([number] + [int(n) + 1 for n in rename._RENAMED.findall(text)])
        newest = max(history, key=lambda item: _history_number(item.path))
        prefix = b"" if not newest.data or newest.data.endswith(b"\n") else b"\r\n"
        newest.data = newest.data + prefix + history_record(old, plan.new_name, source, when, number)


def _plan_sidecars(plan: CopyPlan, saves: dict[int, tuple[bytes, bytes]]) -> None:
    """``saves``: each save number of the source (N, N+20) -> (its bytes, its copy's bytes)."""
    folder, source, target = plan.folder, plan.source, plan.target
    offset = reader.PREVIOUS_SAVE_OFFSET
    for kind in SIDECAR_FOLDERS:
        what = SIDECAR_WHAT[kind]
        for number, copy_number in ((source, target), (source + offset, target + offset)):
            path = sidecar_path(folder, kind, number)
            plan.skipped += [(other, OTHER_PLACE_WHY) for other in layout.places(folder, kind, sidecar_name(number))
                             if other != path]
            if _linked(folder, path, plan.links) or not lp.long_path(path).is_file():
                continue
            out = layout.place_like(path, folder, kind, sidecar_name(copy_number))
            data = lp.long_path(path).read_bytes()
            sidecar = read_sidecar(kind, data)
            if sidecar is None:
                plan.skipped.append((path, f"its {what} file is damaged; its DLL would only set it aside"))
                continue
            describes = next((n for n, (original, _copy) in saves.items()
                              if sidecar.save_hash == fnv1a64(original) and sidecar.save_size == len(original)), None)
            if describes is None:
                plan.files.append(NewFile(out, data, path, what))
                plan.notes.append(f"{path.name} ({what}) describes no save of Save {source}; copied unchanged, so "
                                  "its DLL treats it for the copy as it does for the original.")
                continue
            copied = saves[describes][1]
            updated = rekeyed(data, copied)
            label = what if updated == data else f"{what} (re-keyed to the copy)"
            plan.files.append(NewFile(out, updated, path, label,
                                      describes=describes - source + target))


def _plan_time_skip(plan: CopyPlan) -> None:
    """Choose Time Skip Amount's time skip under way (N, and N+20 as the sidecars): never copied, each listed with why
    (b200time reads it at a load of the copy as its own, a second time skip of one purchase)."""
    for number in (plan.source, plan.source + reader.PREVIOUS_SAVE_OFFSET):
        for path in layout.places(plan.folder, TIME_SKIP_FOLDER, sidecar_name(number)):    # either place
            if not lp.long_path(path).is_file():
                continue
            skip = read_time_skip(lp.long_path(path).read_bytes())
            plan.skipped.append((path, TIME_SKIP_DAMAGED if skip is None else TIME_SKIP_WHY.format(
                done=skip[1], years=skip[0], source=plan.source, target=plan.target)))


def plan_copy(folder: Path, source: int, target: int, new_name: str, when: datetime | None = None,
              replace: bool = False) -> CopyPlan:
    """Every file the copy writes, with its bytes, without writing anything. CopyError when it cannot be done.
    ``replace``: the player agreed to replace the family in ``target`` (refused otherwise)."""
    when = when or datetime.now()
    if source not in SLOTS:
        raise CopyError(f"There is no save slot {source}.")
    if target == source:
        raise CopyError("Choose a slot other than the family's own.")
    problem = target_problem(folder, target, replace)
    if problem:
        raise CopyError(problem)
    problem = rename.name_problem(new_name)
    if problem:
        raise CopyError(problem)
    save = save_path(folder, source)
    try:
        data = lp.long_path(save).read_bytes()
    except FileNotFoundError as exc:
        raise CopyError(f"Save {source} has no family ({save.name} is missing).") from exc
    except OSError as exc:
        raise CopyError(f"Could not read {save.name}: {exc}") from exc
    old = rename.save_name(data)
    at = rename._name_offset(data)
    if old is None or at is None:
        raise CopyError(f"{save.name} is not a Virtual Families 2 save the game can load.")
    settings_file = rename.settings_path(folder)
    settings = _settings_bytes(folder)
    menu_at = None if settings is None else rename._menu_offset(settings, target)
    if settings is None or menu_at is None:
        raise CopyError(f"The settings file {settings_file.name} is not one the game can load.")
    plan = CopyPlan(folder, source, target, old, new_name, original=data)
    # a name longer than the save's field: its short form in the copy, the whole name in the copy's Names file,
    # which also takes the source's lines (its family members' whole names follow them)
    book = names.Book(folder)
    stored, entry = book.store(target, new_name, names.FAMILY_ROOM)
    plan.stored_name = stored
    copy = rename._with_name(data, at, rename.NAME_FIELD, stored)
    saves = {source: (data, copy)}
    previous = save_path(folder, source + reader.PREVIOUS_SAVE_OFFSET)
    if not _linked(folder, previous, plan.links) and lp.long_path(previous).is_file():
        older = lp.long_path(previous).read_bytes()
        older_at = rename._name_offset(older)
        older_copy = older
        if older_at is not None and rename.save_name(older) == old:
            older_copy = rename._with_name(older, older_at, rename.NAME_FIELD, stored)
        saves[source + reader.PREVIOUS_SAVE_OFFSET] = (older, older_copy)
        plan.files.append(NewFile(save_path(folder, target + reader.PREVIOUS_SAVE_OFFSET), older_copy, previous,
                                  "the game's previous save" + (" (renamed)" if older_copy != older else "")))
    _plan_sidecars(plan, saves)
    _plan_time_skip(plan)
    if entry is None and stored != new_name:
        # the short form the target's own Names file already holds: that file is set aside, so the copy's holds it too
        entry = names.Entry(stored, names.FAMILY_ROOM, new_name)
    lines = [e for e in book.slots[source] if entry is None or e.short != entry.short]
    lines += [entry] if entry is not None else []
    if lines:
        # where the source's Names file is (vf2_save_layout): the older layout's folder or Save <target>\Data
        own_names = names.names_path(folder, source)
        plan.skipped += [(other, OTHER_PLACE_WHY) for other in layout.places(folder, names.FOLDER,
                                                                              names.file_name(source))
                         if other != own_names]
        plan.files.append(NewFile(layout.place_like(own_names, folder, names.FOLDER, names.file_name(target)),
                                  names.render(lines), own_names, "the Names file (whole names)"))
    _plan_patcher_folder(plan, when)
    # The save itself last of the slot's files, then the settings file: until both are written the game sees no
    # family in the target slot.
    plan.files.append(NewFile(save_path(folder, target), copy, save, "the save (renamed)"))
    updated = rename._with_name(settings, menu_at, rename.MENU_FIELD, stored)
    flag = FLAG_FIRST + target - 1
    updated = updated[:flag] + b"\x01" + updated[flag + 1:]
    plan.settings = rename.FileChange(settings_file, settings, updated)
    try:
        plan.mail = rename.mail_change(folder, emptied=target, source=source, name=old, target=target,
                                       new_name=rename.save_name(copy), keep=True)
    except rename.RenameError as exc:          # no room for a second set of them
        raise CopyError(str(exc)) from exc
    replacing = not slot_is_empty(folder, target)
    if replacing:
        plan.replaced = lp.long_path(save_path(folder, target)).read_bytes()
    found = leftovers(folder, target, replace=replacing, links=plan.links)
    if found:
        plan.aside_folder = aside_folder(folder, when, target)
        plan.set_aside = [(path, plan.aside_folder / path.relative_to(folder)) for path in found]
    # Nothing set aside, nor written, through a link (a "Save <N>" that is a link is set aside whole, as the link).
    refuse_links_in_the_way(folder, found)
    refuse_links_in_the_way(folder, [entry.path for entry in plan.files], found)
    written = [entry.path for entry in plan.files]
    if len({str(path).casefold() for path in written}) != len(written):
        raise CopyError("Two of the files to copy would have the same name; nothing was changed.")
    return plan


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _write_new(path: Path, data: bytes) -> None:
    """``data`` into a temporary file beside ``path``, then moved to ``path``, which must not be there (on Windows the
    move itself refuses an existing file). Read back: a file that does not read back as written is taken away again."""
    if lp.long_path(path).exists():
        raise CopyError(f"{path.name} appeared while copying; it was not written over.")
    temporary = lp.temporary_beside(path)
    try:
        with lp.long_path(temporary).open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name == "nt":
            os.rename(lp.long_path(temporary), lp.long_path(path))
        else:
            if lp.long_path(path).exists():
                raise CopyError(f"{path.name} appeared while copying; it was not written over.")
            os.replace(lp.long_path(temporary), lp.long_path(path))
    except BaseException:
        try:
            lp.long_path(temporary).unlink()
        except OSError:
            pass
        raise
    try:
        if lp.long_path(path).read_bytes() != data:
            raise CopyError(f"{path.name} did not read back as written.")
    except BaseException as exc:
        try:                                     # it is this copy's own file, which no list names yet
            lp.long_path(path).unlink()
        except OSError as left:
            raise CopyError(f"{exc} {path.name} could not be taken away again: {left}") from exc
        raise


def _make_folders(folder: Path, path: Path, made: list[Path]) -> None:
    missing: list[Path] = []
    parent = path.parent
    while parent != folder and not lp.long_path(parent).exists():
        missing.append(parent)
        parent = parent.parent
    for directory in reversed(missing):
        lp.long_path(directory).mkdir()
        made.append(directory)


@dataclass
class CopyResult:
    folder: Path
    source: int
    target: int
    old_name: str
    new_name: str
    backup: save_backup.BackupResult
    files: list[NewFile] = field(default_factory=list)
    set_aside: list[tuple[Path, Path]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    aside_folder: Path | None = None     # Backups\<date> Replaced Save <N>, when made
    replaced: bool = False               # a family was replaced
    links: list[Path] = field(default_factory=list)     # links met (the backup's too): skipped, never followed


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    try:
        running = save_backup.running_games(folder, processes)
    except (OSError, save_backup.BackupError) as exc:
        raise CopyError(f"Could not check whether the game is running, so nothing was changed ({exc}).") from exc
    if running:
        names = ", ".join(sorted({name for _pid, name in running}))
        raise GameRunning(
            f"{names} is running. Close the game first (quit it normally from its menu): it saves by itself every "
            "2 minutes and when it quits, and it would not know about the copied family. Nothing was changed."
        )


def same_but_name(original: bytes, copy: bytes, new_name: str) -> bool:
    """The copy parses exactly as the original but for the family's name (vf2_save_reader), and no byte differs
    outside the name field."""
    at = rename._name_offset(original)
    if at is None or len(original) != len(copy):
        return False
    if any(a != b for i, (a, b) in enumerate(zip(original, copy)) if not at <= i < at + rename.NAME_FIELD):
        return False
    expected = dataclasses.replace(reader.parse_family_save(original), nickname=new_name)
    return reader.parse_family_save(copy) == expected


def verify(plan: CopyPlan) -> None:
    """Read every written file back and check it is valid for the copy; CopyError otherwise."""
    for entry in plan.files:
        if lp.long_path(entry.path).read_bytes() != entry.data:
            raise CopyError(f"{entry.path.name} does not hold what was written.")
    target = save_path(plan.folder, plan.target)
    copy = lp.long_path(target).read_bytes()
    source = lp.long_path(save_path(plan.folder, plan.source)).read_bytes()
    if not same_but_name(source, copy, plan.stored_name or plan.new_name):
        raise CopyError(f"{target.name} does not read back as Save {plan.source} with the new name.")
    previous = save_path(plan.folder, plan.target + reader.PREVIOUS_SAVE_OFFSET)
    copies = {plan.target: copy}
    if any(entry.path == previous for entry in plan.files):
        copies[plan.target + reader.PREVIOUS_SAVE_OFFSET] = lp.long_path(previous).read_bytes()
    for entry in plan.files:
        if entry.describes is None:
            continue                # not a sidecar, or one that describes no save of the slot (copied unchanged)
        save = copies.get(entry.describes)
        kind = layout.data_kind(entry.path.relative_to(plan.folder)) or ""
        sidecar = read_sidecar(kind, lp.long_path(entry.path).read_bytes())
        if save is None or sidecar is None or sidecar.save_hash != fnv1a64(save) or sidecar.save_size != len(save):
            raise CopyError(f"{entry.path.name} ({kind}) does not describe the copied save.")
    if plan.mail is not None and lp.long_path(plan.mail.path).read_bytes() != plan.mail.updated:
        raise CopyError(f"{plan.mail.path.name} does not hold what was written.")
    settings = reader.parse_settings(lp.long_path(rename.settings_path(plan.folder)).read_bytes())
    if (settings.player_names[plan.target - 1] != (plan.stored_name or plan.new_name)
            or not settings.slot_in_use[plan.target - 1]):
        raise CopyError("The settings file does not list the copied family.")


def _roll_back(plan: CopyPlan, created: list[Path], folders: list[Path], moved: list[tuple[Path, Path]],
               settings_written: bool, aside_folders: list[Path] | None = None) -> list[str]:
    problems: list[str] = []
    if settings_written and plan.settings is not None:
        problems += rename._restore([plan.settings] + ([plan.mail] if plan.mail is not None else []))
    for path in reversed(created):
        try:
            lp.long_path(path).unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            problems.append(f"{path}: {exc}")
    for directory in reversed(folders):
        try:
            lp.long_path(directory).rmdir()
        except OSError:
            pass
    for original, aside in reversed(moved):
        try:
            os.rename(lp.long_path(aside), lp.long_path(original))
        except OSError as exc:
            problems.append(f"{aside.name}: {exc}")
    for directory in reversed(aside_folders or []):
        try:
            lp.long_path(directory).rmdir()
        except OSError:
            pass
    return problems


def copy_slot(
    folder: Path,
    source: int,
    target: int,
    new_name: str,
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
    replace: bool = False,
) -> CopyResult:
    """Copy the family in ``source`` into slot ``target`` of ``folder`` as ``new_name``.

    An empty target (no save) always; one that holds a family only with ``replace`` (the player said Yes to
    confirmation_text's "Replace it?"). Refused (CopyError, nothing changed) when the game is running, the target holds
    a family and ``replace`` is not given, the name breaks the game's rule, or the saves cannot be read. Otherwise the
    folder is backed up first ("Before Copy"), the target's own files are moved into Backups\\<date>
    Replaced Save <N>, every file is written through a temporary file and read back, and any failure
    puts the folder back as it was.
    """
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    plan = plan_copy(folder, source, target, new_name, when, replace)
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise CopyError(f"The backup before copying failed, so nothing was changed. {exc}") from exc
    _refuse_if_running(folder, controller)        # the backup took a moment
    created: list[Path] = []
    folders: list[Path] = []
    moved: list[tuple[Path, Path]] = []
    aside_folders: list[Path] = []
    settings_written = False
    try:
        problem = target_problem(folder, target, plan.replaced is not None)
        if problem:
            raise CopyError(problem)
        now_there = lp.long_path(save_path(folder, target)).read_bytes() if lp.long_path(save_path(folder, target)).exists() else None
        if now_there != plan.replaced:
            raise CopyError(f"Save {target} changed while the family was being copied.")
        if lp.long_path(save_path(folder, source)).read_bytes() != plan.original:
            raise CopyError("The family's save changed while it was being copied.")
        if lp.long_path(plan.settings.path).read_bytes() != plan.settings.original:
            raise CopyError(f"{plan.settings.path.name} changed while the family was being copied.")
        if plan.mail is not None and lp.long_path(plan.mail.path).read_bytes() != plan.mail.original:
            raise CopyError(f"{plan.mail.path.name} changed while the family was being copied.")
        for original, aside in plan.set_aside:
            if lp.long_path(aside).exists():
                raise CopyError(f"{aside} is already there; nothing was moved over it.")
            _make_folders(folder, aside, aside_folders)
            os.rename(lp.long_path(original), lp.long_path(aside))
            moved.append((original, aside))
        for entry in plan.files:
            _make_folders(folder, entry.path, folders)
            _write_new(entry.path, entry.data)
            created.append(entry.path)
        settings_written = True
        if plan.mail is not None:
            rename._write_atomically(plan.mail.path, plan.mail.updated)
        rename._write_atomically(plan.settings.path, plan.settings.updated)
        verify(plan)
    except (OSError, CopyError, rename.RenameError, reader.SaveFormatError) as exc:
        problems = _roll_back(plan, created, folders, moved, settings_written, aside_folders)
        if problems:
            raise CopyError(
                f"The copy failed ({exc}) and these could not be put back: {'; '.join(problems)}. "
                f"Your backup is in {backup.backup_folder}."
            ) from exc
        raise CopyError(
            f"The copy failed ({exc}); everything was put back as it was. A backup is in {backup.backup_folder}."
        ) from exc
    return CopyResult(folder, source, target, rename.shown(plan.old_name), new_name, backup, plan.files,
                      plan.set_aside, plan.notes, plan.skipped, plan.aside_folder, plan.replaced is not None,
                      merged_links(plan.links, backup.links))
