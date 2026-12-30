"""Skin Tones: see and change each family member's skin tone in a closed game's saves.

The Skin Tones DLL (vf2skin_b200.dll, runtime/native/b200skin/b200skin.cpp) draws every family member in their skin
tone and keeps the tones beside each save FILE, never in the save:

    <save folder>\\Patcher\\Save <N>\\Skin Tones.dat   (and "Skin Tones <N+20>.dat"), or the longer (vf2_save_layout)
    <save folder>\\Virtual Families 2 Patcher Data\\Skin Tones\\Virtual Families 2<N>.ldw.dat

The file (little-endian; the DLL reads and writes exactly this)
    header, 52 bytes: +0 "VF2SKIN\\0"; +8 u32 version 1; +12 "VF2B200\\0"; +20 u32 the file's size; +24 u64 FNV-1a 64
    of the save file it describes; +32 u32 that save's size; +36 i32 generations; +40 i32 parent 1's slot; +44 i32
    parent 1's gender (both from the current Family Tree record, -1 when there is none); +48 u32 entry count (<= 400).
    entries, 64 bytes each: +0 i32 slot (-1 when not in the house, else 0..29); +4 i32 gender (0 male, 1 female);
    +8 char name[26] (the save's stored 25-byte name and a NUL); +34 u8 tone (0 none yet, 1..10, 15 Default/Base
    Game); +35 u8 birth tone (0 none, 1..10, 15); +36 i32 head; +40 i32 body; +44 i32 gen[2]; +52 i32 place[2] (Family Tree
    places: generation 0..30, 0 none; place 0..7); +60 u32 person (copies of one person share it).
    then the FNV-1a 64 of every byte before it.

Which file the game uses for save N (AfterLoad), and so the one file changed here
    1. the N file, when it names the hash and size of save N as it is on disk;
    2. else the N+20 file, when it names save N;
    3. else the N file, when it is valid and its generations, parent 1's slot and parent 1's gender are the save's
       current Family Tree's.
    None: the family has no skin tones yet (it is played once with Skin Tones on). A damaged N file: nothing is
    changed (the DLL sets it aside itself).

A household member's entry: slot, gender and stored name all match. Changing a person changes the tone of every
entry with their person number (copies of one person); the save hash and size stay (the save is not changed), and
only the checksum is made again.

Safety, as Rename Family (vf2_rename_family): refused while the game runs; the save folder is backed up first
("Before Tones"); the file is written beside itself and swapped in, read back and checked, and put back on
any failure. One "Appearance changed" record per changed person is added to the slot's Family History log when one
exists. Nothing here touches Tk.
"""
from __future__ import annotations

import os
import re
import struct
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

import vf2_family_history as family_history
import vf2_long_paths as lp
import vf2_names as names
import vf2_rename_family as rename
import vf2_save_backup as save_backup
import vf2_save_layout as layout
import vf2_save_reader as reader

# HELD FOR THE NEXT RELEASE (the owner's decision, 2026-11-28): B210 did not ship Skin Tones while the owner looked at
# the skin mask pictures. The owner offers it again from the release after B210 (2026-11-30, a "(PREVIEW)" release so
# the tones can be checked in the game), with the masks as they are. While this switch is True the exporter
# (work/export_offline_patch_bundle.py) leaves out the Skin Tones setting row, its DLL, its ini and its mask pictures,
# and the Tools tab shows no Skin Tones... link and no Skin Tones guide.
HELD_FOR_NEXT_RELEASE = False

FOLDER = "Skin Tones"                   # b200skin.cpp SidecarPath: a kind of vf2_save_layout
SLOTS = tuple(reader.FAMILY_SLOTS)
BACKUP_LABEL = save_backup.BEFORE_SKIN_TONES
MAGIC = b"VF2SKIN\0"
TAG = b"VF2B200\0"
VERSION = 1
HEADER = 52
ENTRY = 64
MAX_ENTRIES = 400
HOUSEHOLD = reader.VILLAGER_SLOTS        # 30
TREE_GENERATIONS = reader.FAMILY_RECORDS  # 30
PLACES = 8                               # parent 1, parent 2, six children
NONE = 0
GAME_OWN = 15
TONE_COUNT = 10
_HEAD = struct.Struct("<8sI8sIQIiiiI")
_ENTRY = struct.Struct("<ii26sBBiiiiiiI")
FNV_BASIS = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
_MASK = (1 << 64) - 1

TONE_NAMES = ("Porcelain", "Fair", "Light golden", "Light olive", "Copper", "Warm brown", "Medium brown",
              "Deep brown", "Dark", "Ebony")
# Each tone's lit mid-skin, light to dark: the Virtual Villagers patcher's final colours (its src/vv_skin_tones.py
# TONE_COLOURS). Porcelain is #fbe3d7 (the owner, 2026-12-04: lighter, "but the shading can stay pink": its shadows take
# the earlier Porcelain's #f2cfcf, src/vf2_skin_art.py SHADOW_TINT). src/vf2_skin_art.py and the DLL's tables
# (runtime/tools/gen_b200_skin_tables.py) are made from these.
TONE_COLOURS = ("#fbe3d7", "#e1bd9c", "#d4aa7f", "#c19b6b", "#bf7e4e", "#a46d43", "#885834", "#69442a", "#4a2d1c",
                "#2b1b12")
# The game's own skin, tone 15, is a tone like the others (the owner, 2026-12-04: "Game default's skin tone is
# considered a tone ... it can be inherited by villagers too."), named "Default/Base Game" wherever a player sees it
# ("Default/Base Game is my suggestion"). The stored numbers do not change: 0 none yet, 1..10, 15.
GAME_OWN_NAME = "Default/Base Game"

# THE SCALE (the owner, 2026-12-04: "i think default should be skin tone 1, then porcelain etc."; the Virtual
# Villagers patcher's vv_skin_tones.py scale()): Default/Base Game is FIRST, then Porcelain, Fair and the rest light to
# dark. A RANK is a place on it, 1..SCALE; inheritance and the random rolls work on ranks. The DLL has the same rules
# (runtime/native/b200skin/b200skin.cpp Rank, ToneAt, RandomTone, Inherit, Newborn).
SCALE = TONE_COUNT + 1
BASE_RANK = 1


def is_tone(tone) -> bool:
    """1..TONE_COUNT or GAME_OWN (15)."""
    return not isinstance(tone, bool) and isinstance(tone, int) and (1 <= tone <= TONE_COUNT or tone == GAME_OWN)


def rank(tone: int) -> int:
    """`tone`'s place on the scale (Default/Base Game 1, Porcelain 2 ... Ebony 11), or 0 when it is not a tone."""
    if tone == GAME_OWN:
        return BASE_RANK
    if not is_tone(tone):
        return 0
    return tone if tone < BASE_RANK else tone + 1


def tone_at(place: int) -> int:
    """The tone at rank `place` (held to 1..SCALE)."""
    place = min(max(place, 1), SCALE)
    return GAME_OWN if place == BASE_RANK else place if place < BASE_RANK else place - 1


def scale() -> list[int]:
    """The eleven tones, light to dark: [15, 1, 2, ..., 10]."""
    return [tone_at(k) for k in range(1, SCALE + 1)]


def inherit(father: int, mother: int, r100: int, r3: int, rn: int) -> int:
    """A baby's tone by the games' head rule on ranks (the Virtual Villagers patcher's inherit; the DLL's Inherit):
    `father`, `mother` tones (anything else: not known, counted as the other parent); r100, r3, rn the rolls rand(100),
    rand(3) and rand(SCALE). 95 in 100 the parents' average rank give or take one, 5 in 100 any of the eleven."""
    father, mother = rank(father), rank(mother)
    if r100 % 100 < 5 or (father == 0 and mother == 0):
        return tone_at(rn % SCALE + 1)
    father, mother = father or mother, mother or father
    return tone_at((father + mother) // 2 + r3 % 3 - 1)


# RANDOM INHERITANCE (the owner, 2026-12-04: "random inheritance = instead of following the head rules inheritance,
# villagers get randomly assigned a random skin tone when born, including games own", with "a slider attached to it:
# chance of random skin tone"; Owner's Defaults on at 50, "maybe for owners defaults there should be a 50:50 random:head inheritance chance."; first at 100, "for every single game even vv and vf"). The patcher writes
# the chance beside the DLL as RANDOM_FILE ("0".."100"; 0 or missing: off). A baby rolled at the conception gets any of
# the eleven with that chance, else the head rule; twins and triplets copy the first unless the Twins and triplets
# sliders say otherwise (TWINS AND TRIPLETS below).
RANDOM_FILE = "vf2skin_random_inheritance.txt"
RANDOM_DEFAULT = 0              # players' default: off
RANDOM_OWNERS_DEFAULT = 50      # Owner's Defaults: on, at 50 (half random, half from the parents)
RANDOM_SLIDER_DEFAULT = 20      # the slider's place when the tick is first turned on (the Virtual Villagers patcher's)


def newborn(father: int, mother: int, random_percent: int, rr: int, r100: int, r3: int, rn: int) -> int:
    """A baby's tone with Random Inheritance's chance (the DLL's Newborn): rr is one more roll, rand(100)."""
    if rr % 100 < random_percent:
        return tone_at(rn % SCALE + 1)
    return inherit(father, mother, r100, r3, rn)


def random_text(percent: int) -> str:
    """RANDOM_FILE's text: the chance, "0" when off."""
    if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100:
        raise ValueError(f"the chance of a random skin tone is 0 to 100, not {percent!r}")
    return f"{percent}\n"


def random_percent_from(value) -> int:
    """A chance 0..100 from a number or its text; 0 (off) for anything else."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if 0 <= value <= 100 else 0
    text = str(value or "").strip()
    return int(text) if text.isdigit() and 0 <= int(text) <= 100 else 0


# TWINS AND TRIPLETS (the owner, 2026-12-08: "twins and triplets can get either the same skin tone, inherit from
# parents or random skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3
# OUTCOMES", then "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100", "use the same defaults as
# vv"; the Virtual Villagers patcher's skin_tone_twins.h and twins_outcome). Three sliders in the Settings window, 0..100
# in steps of TWINS_STEP. Each multiple birth rolls ONE outcome at the conception for all its extra babies, each
# outcome's chance its slider over the sum of the three; all three 0: Same tone. Each random makes EVERY baby random,
# the first one too (first_baby); otherwise the first baby rolls by the baby rule. The DLL keeps the outcome in the file
# with each baby from the conception (the second tree place's place number while its generation is 0: twins_mark
# below), so the birth is logged with it after a load. The patcher writes the three beside the DLL as TWINS_FILE ("<same> <inherit> <random>"; missing: 100 0 0).
TWINS_FILE = "vf2skin_twins.txt"
TWINS_SAME, TWINS_INHERIT, TWINS_RANDOM = 1, 2, 3
TWINS_NAMES = ("Same tone", "Each inherits from the parents", "Each random")
TWINS_LOG_LABEL = "Twins and triplets skin tone"    # the Family History log's Conception and Birth line
TWINS_MAX = 100
TWINS_STEP = 5
TWINS_DEFAULT = (100, 0, 0)             # players' default: twins and triplets match, as before
TWINS_OWNERS_DEFAULT = (100, 100, 100)  # Owner's Defaults: each outcome equally likely


def twins_weights_ok(weights) -> bool:
    """Three whole numbers 0..100 in steps of TWINS_STEP."""
    return (isinstance(weights, (tuple, list)) and len(weights) == 3
            and all(not isinstance(w, bool) and isinstance(w, int) and 0 <= w <= TWINS_MAX and w % TWINS_STEP == 0
                    for w in weights))


def twins_outcome(same: int, inherit_weight: int, random_weight: int, roll: int) -> int:
    """The birth's one outcome (the DLL's TwinsOutcome): the weights (each held to 0..100) and the roll, any whole
    number (the DLL's roll is Random(sum)). TWINS_SAME, TWINS_INHERIT or TWINS_RANDOM."""
    same, inherit_weight, random_weight = (min(max(w, 0), TWINS_MAX) for w in (same, inherit_weight, random_weight))
    total = same + inherit_weight + random_weight
    if total == 0:
        return TWINS_SAME
    roll %= total
    if roll < same:
        return TWINS_SAME
    return TWINS_INHERIT if roll < same + inherit_weight else TWINS_RANDOM


def twins_percentages(same: int, inherit_weight: int, random_weight: int) -> tuple[int, int, int]:
    """Each outcome's chance in whole percent, as the Settings window shows it: slider / sum of the three, rounded;
    all three 0: Same tone always (100, 0, 0)."""
    total = same + inherit_weight + random_weight
    if total <= 0:
        return 100, 0, 0
    return tuple(int(100 * w / total + 0.5) for w in (same, inherit_weight, random_weight))


def extra_baby(outcome: int, first: int, father: int, mother: int, random_percent: int, rr: int, r100: int, r3: int,
               rn: int) -> int:
    """A second or third baby's tone by the birth's outcome (the DLL's ExtraBaby)."""
    if outcome == TWINS_INHERIT:
        return newborn(father, mother, random_percent, rr, r100, r3, rn)
    if outcome == TWINS_RANDOM:
        return tone_at(rn % SCALE + 1)
    return first


def first_baby(outcome: int, babies: int, father: int, mother: int, random_percent: int, rr: int, r100: int, r3: int,
               rn: int) -> int:
    """The first baby's tone (the DLL's BabiesMade): the baby rule, except Each random at a multiple birth, where every
    baby is random, the first one too (the owner's rule, as Virtual Families 1)."""
    if babies > 1 and outcome == TWINS_RANDOM:
        return tone_at(rn % SCALE + 1)
    return newborn(father, mother, random_percent, rr, r100, r3, rn)


def twins_mark(entry) -> int:
    """A file entry's kept Twins and triplets outcome (the DLL's TwinsMark): its second tree place's place number while
    that place's generation is 0 (no place), 1..3; else 0."""
    return entry.place[1] if entry.gen[1] == 0 and TWINS_SAME <= entry.place[1] <= TWINS_RANDOM else 0


def twins_text(weights) -> str:
    """TWINS_FILE's text: "<same> <inherit> <random>\\n"."""
    if not twins_weights_ok(weights):
        raise ValueError(f"the twins and triplets sliders are three numbers 0 to 100 in steps of {TWINS_STEP}, "
                         f"not {weights!r}")
    return " ".join(str(w) for w in weights) + "\n"


def twins_from(value) -> tuple[int, int, int] | None:
    """Three weights from a list or tuple, or from TWINS_FILE's text; None when it is not three numbers 0..100 in steps
    of TWINS_STEP."""
    if isinstance(value, (tuple, list)):
        return tuple(value) if twins_weights_ok(value) else None
    parts = str(value or "").replace(",", " ").split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    weights = tuple(int(p) for p in parts)
    return weights if twins_weights_ok(weights) else None


# THE PREFERRED SKIN TONE (the owner, 2026-11-28, the same as the Virtual Villagers patcher): the Skin Tones row's
# Settings... window holds "No preference", Default/Base Game or one of the ten tones. The patcher writes it beside the
# DLL as CHOICE_FILE ("0" none, else "1".."10" or "15"); with a tone chosen, PREFERRED_PERCENT of the people given a
# random tone (founders, arrivals, spouses, Adoption and proposal candidates, everybody already in a family the first
# time) get it and the rest one of the other ten. With none, each of the eleven is as likely. Babies inherit.
CHOICE_FILE = "vf2skin_preferred.txt"
PREFERRED_PERCENT = 80          # 4 in 5
NO_PREFERENCE = 0
NO_PREFERENCE_LABEL = "No preference"
GAME_OWN_LABEL = GAME_OWN_NAME
# The Preferred skin tone box: No preference, then the eleven tones in scale order (Default/Base Game first).
PREFERENCE_VALUES = (NO_PREFERENCE,) + tuple(scale())
PREFERENCE_CHOICES = (NO_PREFERENCE_LABEL, GAME_OWN_LABEL) + tuple(
    f"S{k} {name}" for k, name in enumerate(TONE_NAMES, start=1))
RESET_LABEL = "Reset to birth tone"
NOT_SET_LABEL = "(not set yet)"
NO_TONE_YET = "(no tone yet: play this family once)"
# The Skin Tones window's box: the eleven tones in scale order, Default/Base Game first.
PRESETS = (GAME_OWN_LABEL,) + tuple(f"S{k} {name}" for k, name in enumerate(TONE_NAMES, start=1))


def random_tone(preferred: int, r100: int, rn: int, rn_other: int | None = None) -> int:
    """A randomly made person's tone (the Virtual Villagers patcher's random_tone on ranks; the DLL's RandomTone).
    `preferred`: 0 none, else a tone (1..TONE_COUNT or 15). r100: a roll 0..99; rn: a roll 0..SCALE-1 (no preference:
    any of the eleven); rn_other (default rn): a roll 0..SCALE-2 (one of the other ten)."""
    want = rank(preferred)
    if want == 0:
        return tone_at(rn % SCALE + 1)
    if r100 % 100 < PREFERRED_PERCENT:
        return preferred
    other = (rn if rn_other is None else rn_other) % (SCALE - 1) + 1          # one of the other ten
    return tone_at(other + 1 if other >= want else other)


def choice_text(preferred: int) -> str:
    """CHOICE_FILE's text: "0\n" for no preference, else the tone's number (1..10 or 15)."""
    if preferred != NO_PREFERENCE and not is_tone(preferred):
        raise ValueError(f"a preferred skin tone is 0 (none), 1 to {TONE_COUNT} or {GAME_OWN}, not {preferred!r}")
    return f"{preferred}\n"


def preference_label(preferred: int) -> str:
    """The Settings window's words for a preference: "No preference", "Default/Base Game" or "S3 Light golden"."""
    if preferred in PREFERENCE_VALUES and not isinstance(preferred, bool):
        return PREFERENCE_CHOICES[PREFERENCE_VALUES.index(preferred)]
    return NO_PREFERENCE_LABEL


def preference_from(value) -> int:
    """A preference from a label ("S3 Light golden", "Default/Base Game", "No preference") or a number (0..10, 15);
    0 for anything else."""
    if isinstance(value, bool):
        return NO_PREFERENCE
    if isinstance(value, int):
        return value if value in PREFERENCE_VALUES else NO_PREFERENCE
    text = str(value or "").strip()
    if text in PREFERENCE_CHOICES:
        return PREFERENCE_VALUES[PREFERENCE_CHOICES.index(text)]
    if text.isdigit() and int(text) in PREFERENCE_VALUES:
        return int(text)
    return NO_PREFERENCE


class SkinToneError(Exception):
    """A change that was refused or failed, with a reason a player can read."""


class GameRunning(SkinToneError):
    """The game that uses this save folder is running."""


def fnv1a64(data: bytes) -> int:
    value = FNV_BASIS
    for byte in data:
        value = ((value ^ byte) * FNV_PRIME) & _MASK
    return value


def sidecar_path(folder: Path, number: int) -> Path:
    """Where save ``number``'s Skin Tones file is read and written: the older layout's Skin Tones folder or the
    save's own (vf2_save_layout.place)."""
    return layout.place(folder, FOLDER, reader.save_file_name(number) + ".dat")


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    slot: int
    gender: int
    name: bytes             # all 26 bytes, kept exactly
    tone: int
    birth: int
    head: int
    body: int
    gen: tuple
    place: tuple
    person: int

    @property
    def stored_name(self) -> bytes:
        return _upto_nul(self.name[:25])


@dataclass(frozen=True)
class ToneFile:
    save_hash: int
    save_size: int
    generations: int
    parent_slot: int
    parent_gender: int
    entries: tuple


def _upto_nul(raw: bytes) -> bytes:
    end = raw.find(b"\0")
    return bytes(raw if end < 0 else raw[:end])


def _entry_valid(e: Entry) -> bool:
    if not -1 <= e.slot < HOUSEHOLD or e.gender not in (0, 1) or e.name[25] != 0:
        return False
    # The birth tone may be Default/Base Game (15) since 2026-12-04; a file from before holds only 0..10, which reads
    # exactly as it did (tests/test_vf2_skin_tones.py, the old-file migration test).
    if not (1 <= e.tone <= TONE_COUNT or e.tone in (NONE, GAME_OWN)) or not (e.birth == NONE or is_tone(e.birth)):
        return False
    return all(0 <= g <= TREE_GENERATIONS and 0 <= p < PLACES for g, p in zip(e.gen, e.place))


def read_file(data: bytes) -> ToneFile | None:
    """The file as the DLL reads it (ReadSidecar), or None when the DLL would find it damaged."""
    data = bytes(data)
    if len(data) < HEADER + 8:
        return None
    magic, version, tag, size, save_hash, save_size, gens, pslot, pgender, count = _HEAD.unpack_from(data, 0)
    if magic != MAGIC or tag != TAG or version != VERSION or size != len(data):
        return None
    if count > MAX_ENTRIES or len(data) != HEADER + count * ENTRY + 8:
        return None
    if struct.unpack_from("<Q", data, len(data) - 8)[0] != fnv1a64(data[:-8]):
        return None
    entries = []
    for k in range(count):
        slot, gender, name, tone, birth, head, body, g0, g1, p0, p1, person = _ENTRY.unpack_from(data, HEADER + k * ENTRY)
        entry = Entry(slot, gender, name, tone, birth, head, body, (g0, g1), (p0, p1), person)
        if not _entry_valid(entry):
            return None
        entries.append(entry)
    return ToneFile(save_hash, save_size, gens, pslot, pgender, tuple(entries))


def make_file(tones: ToneFile) -> bytes:
    """The file's bytes, exactly as the DLL writes them (WriteSidecar)."""
    count = len(tones.entries)
    size = HEADER + count * ENTRY + 8
    out = bytearray(_HEAD.pack(MAGIC, VERSION, TAG, size, tones.save_hash, tones.save_size, tones.generations,
                               tones.parent_slot, tones.parent_gender, count))
    for e in tones.entries:
        out += _ENTRY.pack(e.slot, e.gender, bytes(e.name).ljust(26, b"\0")[:26], e.tone, e.birth, e.head, e.body,
                           e.gen[0], e.gen[1], e.place[0], e.place[1], e.person)
    out += struct.pack("<Q", fnv1a64(bytes(out)))
    return bytes(out)


def describes(tones: ToneFile, save: bytes) -> bool:
    return tones.save_size == len(save) and tones.save_hash == fnv1a64(save)


def tone_name(tone: int) -> str:
    """The tone's name as the log writes it."""
    return TONE_NAMES[tone - 1] if 1 <= tone <= TONE_COUNT else GAME_OWN_LABEL


def tone_label(tone: int) -> str:
    """The tone as the window's box shows it."""
    if tone == NONE:
        return NOT_SET_LABEL
    return f"S{tone} {TONE_NAMES[tone - 1]}" if 1 <= tone <= TONE_COUNT else GAME_OWN_LABEL


def choice_value(label: str, birth: int) -> int | None:
    """The tone a box's choice stores, or None for a choice that changes nothing ("(not set yet)")."""
    if label == GAME_OWN_LABEL:
        return GAME_OWN
    if label == RESET_LABEL:
        return birth if is_tone(birth) else None
    if label in PRESETS:
        return PRESETS.index(label)
    return None


def choices(member: "Member") -> list[str]:
    """The box's values for one family member: the presets, and Reset to birth tone when they have one."""
    out = list(PRESETS)
    if is_tone(member.birth):
        out.append(RESET_LABEL)
    return out


# ---------------------------------------------------------------------------
# The family
# ---------------------------------------------------------------------------


@dataclass
class Member:
    slot: int                 # the villager slot
    gender: int
    name: str                 # the whole name
    age_years: int
    head: int
    body: int
    entry: int | None         # index into the file's entries, or None (no tone yet)
    tone: int = NONE
    birth: int = NONE

    @property
    def editable(self) -> bool:
        return self.entry is not None

    @property
    def shown_tone(self) -> str:
        return tone_label(self.tone) if self.editable else NO_TONE_YET


@dataclass
class Family:
    folder: Path
    slot: int
    problem: str | None = None            # why nothing can be changed (no tones yet, a damaged file, ...)
    path: Path | None = None              # the file the game uses for this save
    data: bytes = b""                     # its bytes as read
    tones: ToneFile | None = None
    members: list[Member] = field(default_factory=list)
    generations: int = 0


def _family_tree_key(save: reader.FamilySave) -> tuple[int, int, int] | None:
    cur = save.family_tree.current
    if cur is None:
        return None
    return save.family_tree.num_generations, cur.parent1.slot, cur.parent1.gender


def _stored_name(data: bytes, slot: int) -> bytes:
    at = reader.gs_to_file(reader.GS_VILLAGERS) + slot * reader.VILLAGER_RECORD_SIZE + 0x08 + 0x10
    return _upto_nul(data[at:at + 25])


def _read(path: Path) -> bytes | None:
    try:
        return lp.long_path(path).read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SkinToneError(f"Could not read {path.name}: {exc}") from exc


def choose_file(folder: Path, slot: int, save_bytes: bytes,
                save: reader.FamilySave) -> tuple[Path | None, bytes, ToneFile | None, str | None]:
    """The file the game uses for save ``slot`` (path, bytes, parsed), or (None, b"", None, why)."""
    own = sidecar_path(folder, slot)
    own_bytes = _read(own)
    own_file = read_file(own_bytes) if own_bytes is not None else None
    if own_bytes is not None and own_file is None:
        return None, b"", None, (f"The skin tones file {own.name} is damaged, so nothing can be changed. The game "
                                 "sets it aside by itself the next time it loads this family.")
    if own_file is not None and describes(own_file, save_bytes):
        return own, own_bytes, own_file, None
    previous = sidecar_path(folder, slot + reader.PREVIOUS_SAVE_OFFSET)
    previous_bytes = _read(previous)
    previous_file = read_file(previous_bytes) if previous_bytes is not None else None
    if previous_file is not None and describes(previous_file, save_bytes):
        return previous, previous_bytes, previous_file, None
    key = _family_tree_key(save)
    if own_file is not None and key is not None and \
            (own_file.generations, own_file.parent_slot, own_file.parent_gender) == key:
        return own, own_bytes, own_file, None
    return None, b"", None, ("This family has no skin tones yet. Play it once with the Skin Tones patch on: the "
                             "game gives everybody a tone then.")


def read_family(folder: Path, slot: int) -> Family:
    """The family in ``slot`` and the tones the game uses for it. Only read."""
    folder = Path(folder)
    family = Family(folder, slot)
    save_file = rename.save_path(folder, slot)
    try:
        data = lp.long_path(save_file).read_bytes()
    except FileNotFoundError:
        family.problem = "This slot has no family."
        return family
    except OSError as exc:
        family.problem = f"The save could not be read: {exc}"
        return family
    try:
        save = reader.parse_family_save(data)
    except (reader.SaveFormatError, ValueError, struct.error):
        family.problem = f"{save_file.name} is not a Virtual Families 2 save the game can load."
        return family
    family.generations = save.family_tree.num_generations
    try:
        path, raw, tones, problem = choose_file(folder, slot, data, save)
    except SkinToneError as exc:
        family.problem = str(exc)
        return family
    family.path, family.data, family.tones, family.problem = path, raw, tones, problem
    book = names.Book(folder)
    for v in save.household():
        entry = None
        if tones is not None:
            stored = _stored_name(data, v.slot)
            entry = next((k for k, e in enumerate(tones.entries)
                          if e.slot == v.slot and e.gender == v.gender and e.stored_name == stored), None)
        member = Member(v.slot, v.gender, book.full(slot, v.name), v.age_years, v.head, v.body, entry)
        if entry is not None:
            member.tone, member.birth = tones.entries[entry].tone, tones.entries[entry].birth
        family.members.append(member)
    return family


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


@dataclass
class Change:
    member: Member
    old: int
    new: int
    first: bool = False              # a first tone, given to someone the file kept none for ("(none)" before)


@dataclass
class ToneResult:
    folder: Path
    slot: int
    path: Path
    backup: save_backup.BackupResult
    changes: list[Change] = field(default_factory=list)
    notes: list[Path] = field(default_factory=list)      # the Family History files that noted the changes


def edited(tones: ToneFile, family: Family, wanted: dict[int, int],
           entries_wanted: dict[int, tuple[Member, int]] | None = None,
           created: list[tuple[Entry, Member, int]] | None = None) -> tuple[ToneFile, list[Change]]:
    """The file with each wanted tone (villager slot -> stored tone) set on every entry of that person.
    ``entries_wanted`` (entry index -> (the person, stored tone)) sets people who are not in the house (the dead and
    gone the file keeps, slot -1) the same way: By generation. ``created`` ((the new entry, the person, stored tone))
    adds an entry for someone the file keeps no tone for yet (tree_tones made the entry the way the DLL finds people;
    it is refused when the file has meanwhile got one for them, or is full)."""
    entries = list(tones.entries)
    changes: list[Change] = []
    person = max([e.person for e in entries] + [0])
    for new_entry, member, tone in created or []:
        if isinstance(tone, bool) or not isinstance(tone, int) or not (1 <= tone <= TONE_COUNT or tone == GAME_OWN):
            raise SkinToneError(f"{tone} is not a skin tone.")
        if _already_kept(entries, new_entry):
            raise SkinToneError(f"{member.name} has been given a skin tone since the window was opened, so nothing "
                                "was changed. Open the Skin Tones window again.")
        if len(entries) >= MAX_ENTRIES:
            raise SkinToneError(f"The skin tones file is full ({MAX_ENTRIES} people), so nothing was changed.")
        person += 1
        entries.append(replace(new_entry, tone=tone, birth=tone, person=person))
        member.entry = len(entries) - 1
        member.tone = member.birth = tone
        changes.append(Change(member, NONE, tone, first=True))
    by_slot = {m.slot: m for m in family.members}
    todo: list[tuple[Member | None, int]] = [(by_slot.get(slot), new) for slot, new in wanted.items()]
    for k, (member, new) in (entries_wanted or {}).items():
        if not 0 <= k < len(entries):
            raise SkinToneError("That person has no skin tone in the file any more.")
        member.entry = k
        todo.append((member, new))
    for member, new in todo:
        if member is None or member.entry is None:
            raise SkinToneError("That family member has no skin tone yet: play this family once with Skin Tones on.")
        if isinstance(new, bool) or not isinstance(new, int) or not (1 <= new <= TONE_COUNT or new == GAME_OWN):
            raise SkinToneError(f"{new} is not a skin tone.")
        old = entries[member.entry].tone
        if new == old:
            continue
        person = entries[member.entry].person
        for k, e in enumerate(entries):
            if k == member.entry or (person and e.person == person):
                entries[k] = replace(e, tone=new)
        changes.append(Change(member, old, new))
    return replace(tones, entries=tuple(entries)), changes


def _refuse_if_running(folder: Path, processes: save_backup.ProcessController) -> None:
    try:
        running = save_backup.running_games(folder, processes)
    except (OSError, save_backup.BackupError) as exc:
        raise SkinToneError(f"Could not check whether the game is running, so nothing was changed ({exc}).") from exc
    if running:
        shown = ", ".join(sorted({name for _pid, name in running}))
        raise GameRunning(
            f"{shown} is running. Close the game first (quit it normally from its menu): it writes the skin tones "
            "itself when it saves, which would put the old ones back. Nothing was changed."
        )


def _write_atomically(path: Path, data: bytes) -> None:
    temporary = path.with_name(f"{path.name}.skin-{uuid.uuid4().hex[:12]}.tmp")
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
        raise SkinToneError(f"{path.name} did not read back as written.")
    layout.log_written(path)              # a link on the way to the save's own place: logged (vf2_save_layout)


_CHANGED = re.compile(r"^\[[^\]]*\] Appearance changed (\d+)\r?$", re.MULTILINE)


WINDOW_HOW = "Skin Tones window"
BY_GENERATION_HOW = "Skin Tones window, By generation"


def history_record(change: Change, generations: int, when: datetime, number: int, how: str = WINDOW_HOW) -> str:
    """One "Appearance changed" record, in the Family History log's own layout (b200history.cpp Self, Field)."""
    m = change.member
    return (f"[{when:%Y-%m-%d %H:%M:%S}] Appearance changed {number}\r\n"
            f"  Name: {m.name}\r\n"
            + (f"  Age: {m.age_years}\r\n" if m.age_years >= 0 else "")     # -1: not known (the departed)
            + f"  Sex: {'Female' if m.gender == 1 else 'Male'}\r\n"
            f"  Head: {m.head}\r\n"
            f"  Body: {m.body}\r\n"
            f"  Old skin tone: {'(none)' if change.first else tone_name(change.old)}\r\n"
            f"  New skin tone: {tone_name(change.new)}\r\n"
            f"  How: {how}\r\n"
            f"  Generation: {generations}\r\n\r\n")


def log_changes(folder: Path, slot: int, changes: list[Change], generations: int, when: datetime,
                how: str = WINDOW_HOW) -> Path | None:
    """One "Appearance changed" record per change, added to the slot's newest Family History file and numbered after
    every earlier one in all of its files, if the log exists; returns the file written. A log with a link (a junction
    or a symbolic link) on its way gets none (vf2_family_history.appendable)."""
    files = family_history.appendable(folder, slot)
    if not files or not changes:
        return None
    number = 1
    for path in files:
        text = family_history.log_text(lp.long_path(path).read_bytes())
        number = max([number] + [int(n) + 1 for n in _CHANGED.findall(text)])
    newest = files[-1]
    data = lp.long_path(newest).read_bytes()
    prefix = b"" if not data or data.endswith(b"\n") else b"\r\n"
    text = "".join(history_record(c, generations, when, number + k, how) for k, c in enumerate(changes))
    with open(lp.long_path(newest), "ab") as out:
        out.write(prefix + family_history.log_bytes(text))
    return newest


def set_tones(
    folder: Path,
    slot: int,
    wanted: dict[int, int],
    processes: save_backup.ProcessController | None = None,
    now: datetime | None = None,
    entries: dict[int, tuple[Member, int]] | None = None,
    how: str = WINDOW_HOW,
    created: list[tuple[Entry, Member, int]] | None = None,
) -> ToneResult:
    """Set the tones ``wanted`` (villager slot -> stored tone: 1..10, 15 Default/Base Game) for the family in ``slot``,
    and ``entries`` (entry index -> (the person, stored tone): the dead and gone the file keeps, By generation), and
    adds ``created`` ((TreeTone.new, the person, stored tone): By generation's people the file keeps no tone for yet).

    Refused (SkinToneError, nothing changed) while the game runs, when the family has no tones file or a damaged one,
    or when nothing would change. Otherwise the folder is backed up first, the file is replaced atomically and read
    back, and any failure puts it back as it was."""
    folder = Path(folder)
    if slot not in SLOTS:
        raise SkinToneError(f"There is no family slot {slot}.")
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    _refuse_if_running(folder, controller)
    family = read_family(folder, slot)
    if family.problem is not None or family.tones is None or family.path is None:
        raise SkinToneError(family.problem or "This family has no skin tones yet.")
    updated, changes = edited(family.tones, family, wanted, entries, created)
    if not changes:
        raise SkinToneError("Nothing to change: every family member already has the tone chosen.")
    new_bytes = make_file(updated)
    link = lp.link_in_the_way(folder, [family.path])
    if link is not None:
        raise SkinToneError(save_backup.link_refusal(link))
    try:
        backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
    except save_backup.BackupError as exc:
        raise SkinToneError(f"The backup before changing the skin tones failed, so nothing was changed. {exc}") from exc
    _refuse_if_running(folder, controller)        # the backup took a moment
    path, original = family.path, family.data
    try:
        changed_meanwhile = lp.long_path(path).read_bytes() != original
    except OSError as exc:
        raise SkinToneError(f"{path.name} could not be read again, so nothing was changed ({exc}).") from exc
    if changed_meanwhile:
        # Someone else changed it during the backup: leave their file as it is (never put ours back over it).
        raise SkinToneError(f"{path.name} changed while the skin tones were being set, so nothing was changed. "
                            f"A backup is in {backup.backup_folder}.")
    try:
        _write_atomically(path, new_bytes)
        if read_file(lp.long_path(path).read_bytes()) != updated:
            raise SkinToneError(f"{path.name} does not hold the new skin tones.")
    except (OSError, SkinToneError) as exc:
        problem = None
        try:
            if lp.long_path(path).read_bytes() != original:
                _write_atomically(path, original)
        except (OSError, SkinToneError) as undo:
            problem = undo
        if problem is not None:
            raise SkinToneError(
                f"Setting the skin tones failed ({exc}) and {path.name} could not be put back ({problem}). "
                f"Your backup is in {backup.backup_folder}.") from exc
        raise SkinToneError(
            f"Setting the skin tones failed ({exc}); the file was put back as it was. A backup is in "
            f"{backup.backup_folder}.") from exc
    notes: list[Path] = []
    try:
        noted = log_changes(folder, slot, changes, family.generations, when, how)
        if noted is not None:
            notes.append(noted)
    except OSError:
        pass            # the tones are set; a log the patcher cannot write is left as it is
    return ToneResult(folder, slot, path, backup, changes, notes)


# ---------------------------------------------------------------------------
# By generation (the owner, 2026-12-07, for the Virtual Families 1 patcher and then this one: "and allow changing skin
# tones in the family tree. per generation like how last names will work"): everyone the family tree knows
# (vf2_tree_last_names.read_tree: generation 1 the founders, a child one below the later of their parents, a married-in
# spouse beside their spouse), each with the tone the file keeps for them, or the entry the DLL would find them by
# when it keeps none (the VF chat for the owner, 2026-12-08: a whole generation means everyone in it, as last names do).
# ---------------------------------------------------------------------------

NOT_IN_TREE = ("they are not in the save's Family Tree (only the patcher's own records remember them), so the game "
               "would never look up a tone for them")
TWO_ENTRIES = "two people in the skin tones file match their Family Tree place, so they cannot be told apart"
SAME_LOOKS = ("someone else in the family tree has the same name, sex and looks, so the game could not tell them "
              "apart")
LOOKS_UNKNOWN = "their looks are not known (the save no longer holds them)"
TOO_MANY_PLACES = "they hold more than two Family Tree places, more than the skin tones file can keep for one person"
NO_STORED_NAME = "their name is not kept in the save, so the game could not find a tone for them"
_GENDER = {"Male": 0, "Female": 1}
_SEX_WORD = {0: "Male", 1: "Female"}


@dataclass(frozen=True)
class TreePlace:
    """One Family Tree entry of the save, as the DLL reads it (Record(gen), Peep(rec, place))."""
    gen: int                 # 1-based
    place: int               # 0 parent 1, 1 parent 2, 2..7 the children
    name: bytes              # the stored name (up to its NUL)
    gender: int
    head: int
    body: int
    slot: int                # the villager slot it names (-1: none)


def tree_places(data: bytes, save: reader.FamilySave) -> list[TreePlace]:
    """Every valid Family Tree entry of the save, generation 1 first (TreePass's order)."""
    out = []
    base = reader.gs_to_file(reader.GS_FAMILY_TREE) + 4
    for rec in save.family_tree.generations:
        at = base + rec.index * reader.FAMILY_RECORD_SIZE
        offsets = [at + 0x04, at + 0xDC] + [at + 0x1B8 + k * reader.PEEP_RECORD_SIZE for k in range(len(rec.children))]
        for place, p in enumerate(offsets):
            if not data[p + 0x1A]:                       # SKIN_PEEP_VALID
                continue
            gender, head, body, slot = struct.unpack_from("<iiii", data, p + 0x1C)
            out.append(TreePlace(rec.index + 1, place, _upto_nul(data[p:p + 25]), gender, head, body, slot))
    return out


def _is_villager(e: Entry, gender: int, stored: bytes) -> bool:
    """b200skin.cpp IsVillager / IsPeep: the sex and the stored name (NameEquals, up to the NUL)."""
    return e.gender == gender and e.stored_name == stored[:25]


def _has_place(e: Entry, gen: int, place: int) -> bool:
    return any(g == gen and p == place for g, p in zip(e.gen, e.place))


def slot_entry(entries, slot: int, gender: int, stored: bytes) -> int | None:
    """b200skin.cpp SlotPerson: the entry of the person in villager slot ``slot`` (the first with that slot, sex and
    stored name), or None (the game would give them a random tone when it loads)."""
    return next((k for k, e in enumerate(entries) if e.slot == slot and _is_villager(e, gender, stored)), None)


def tree_entry(entries, at: TreePlace, household: dict[int, tuple[int, bytes]]) -> int | None:
    """b200skin.cpp TreePerson: the entry the DLL draws a Family Tree place with: the person in the house it names
    (``household``: villager slot -> (sex, stored name) of who lives there now), else the entry that has this place,
    else the same person one generation over (Next Generation's heir). None: nobody is held for it."""
    if at.slot in household:
        gender, stored = household[at.slot]
        k = slot_entry(entries, at.slot, gender, stored)
        if k is not None and _is_villager(entries[k], at.gender, at.name):
            return k
    for k, e in enumerate(entries):
        if _has_place(e, at.gen, at.place) and _is_villager(e, at.gender, at.name):
            return k
    for k, e in enumerate(entries):
        if not _is_villager(e, at.gender, at.name) or e.head != at.head or e.body != at.body:
            continue
        for g, p in zip(e.gen, e.place):
            if g and g in (at.gen + 1, at.gen - 1) and (p < 2) != (at.place < 2):
                return k
    return None


def new_slot_entry(slot: int, gender: int, stored: bytes, head: int, body: int) -> Entry:
    """The entry for someone living in villager slot ``slot`` whom the file keeps no tone for: what Bind writes (slot,
    sex, stored name, head, body); the DLL's SlotPerson finds it by slot, sex and stored name, and its TreePass adds
    their Family Tree places. Tone, birth tone and person number are given when it is added (edited)."""
    return Entry(slot, gender, bytes(stored[:25]).ljust(26, b"\0"), NONE, NONE, head, body, (0, 0), (0, 0), 0)


def new_tree_entry(places: list[TreePlace]) -> Entry:
    """The entry for someone not in the house whom the file keeps no tone for: what TreePass writes for a Family Tree
    entry nobody holds (slot -1, the sex, stored name, head and body of the entry, and its places, at most two); the
    DLL's TreePerson finds it by place, sex and stored name. Tone, birth tone and person number come later."""
    first = places[0]
    gens = tuple(at.gen for at in places) + (0,) * (2 - len(places))
    spots = tuple(at.place for at in places) + (0,) * (2 - len(places))
    return Entry(-1, first.gender, bytes(first.name[:25]).ljust(26, b"\0"), NONE, NONE, first.head, first.body,
                 gens, spots, 0)


def _already_kept(entries, new: Entry) -> bool:
    """Whether the DLL would now find someone for the person ``new`` was made for (edited's re-check)."""
    if new.slot >= 0:
        return slot_entry(entries, new.slot, new.gender, new.stored_name) is not None
    for g, p in zip(new.gen, new.place):
        if g and any(_has_place(e, g, p) and _is_villager(e, new.gender, new.stored_name) for e in entries):
            return True
    return False


@dataclass
class TreeTone:
    """One person of the family tree as By generation shows them."""
    person: object                      # vf2_tree_last_names.Row
    member: Member | None               # the household member (a villager slot), or one made for a file entry
    entry: int | None                   # the file entry the tone is set on (copies share its person number)
    household: bool = False
    problem: str | None = None          # why the tone cannot be changed (shown on the grayed-out row)
    new: Entry | None = None            # no entry yet: the one Apply adds (tone, birth and person filled in then)

    @property
    def tone(self) -> int:
        return self.member.tone if self.member is not None else NONE

    @property
    def creatable(self) -> bool:
        return self.entry is None and self.new is not None and self.problem is None


def inherited_tone(father: int, mother: int) -> int | None:
    """The tone By generation's autofill gives a child born to parents of these tones (0, or any non-tone: not known):
    the head rule of ``inherit`` (b200skin.cpp Inherit) at its middle: the average of the parents' places on the scale,
    or the one known parent's; the game's own +-1 and 5 in 100 random rolls are not made. None when neither parent's
    tone is known (the game would draw any of the eleven)."""
    if rank(father) == 0 and rank(mother) == 0:
        return None
    return inherit(father, mother, 99, 1, 0)


def _at_home(row: TreeTone, m: Member, living: dict[int, tuple[int, bytes]]) -> None:
    """``row`` is household member ``m``: their entry, or the one the DLL's SlotPerson would find (``new``)."""
    row.member, row.household, row.entry = m, True, m.entry
    if m.entry is None:
        stored = living[m.slot][1]
        if not stored:
            row.problem = NO_STORED_NAME
        else:
            row.new = new_slot_entry(m.slot, m.gender, stored, m.head, m.body)


def tree_tones(folder: Path, slot: int, family: Family | None = None) -> tuple[Family, object, list[TreeTone]]:
    """(the household's tones, the family tree, a TreeTone for everyone the tree knows, oldest generation first).

    Each person is found exactly as the Skin Tones DLL finds them: someone living at home by their villager slot, sex
    and stored name (SlotPerson); anyone else by their Family Tree places in the save (TreePerson: the entry with that
    place, sex and stored name, or the heir's entry one generation over). Someone the file keeps no tone for gets the
    entry the DLL would find (``new``): a living person's slot, sex, stored name, head and body; anyone else slot -1 with
    the sex, stored name, head and body of their Family Tree places and those places. Anyone who cannot be matched
    safely gets the reason instead. Only read."""
    import vf2_game_text as game_text
    import vf2_tree_last_names as tree_names
    folder = Path(folder)
    family = family if family is not None else read_family(folder, slot)
    tree = tree_names.read_tree(folder, slot)
    book = names.Book(folder)
    out: list[TreeTone] = []
    data = save = None
    if family.problem is None and family.tones is not None:
        data = lp.long_path(rename.save_path(folder, slot)).read_bytes()
        save = reader.parse_family_save(data)
    entries = family.tones.entries if family.tones is not None else ()
    household: dict[tuple, list[Member]] = {}
    living: dict[int, tuple[int, bytes]] = {}
    for m in family.members:
        household.setdefault((m.name, m.head, m.body, m.gender), []).append(m)
        if data is not None:
            living[m.slot] = (m.gender, _stored_name(data, m.slot))
    places: dict[tuple, list[TreePlace]] = {}
    if data is not None:
        for at in tree_places(data, save):
            key = (book.full(slot, game_text.decode(at.name)), at.head, at.body, at.gender)
            places.setdefault(key, []).append(at)
    keys = [r.key for r in tree.rows if r.key is not None]
    by_slot = {m.slot: m for m in family.members}
    for p in tree.rows:
        row = TreeTone(p, None, None)
        out.append(row)
        if family.problem is not None or family.tones is None:
            row.problem = family.problem or NO_TONE_YET
            continue
        if p.key is None or p.key[3] not in _GENDER:
            row.problem = LOOKS_UNKNOWN
            continue
        name, head, body, sex_word = p.key
        sex = _GENDER[sex_word]
        hits = household.get((name, head, body, sex), []) if p.alive else []
        if len(hits) == 1:
            _at_home(row, hits[0], living)
            continue
        if keys.count(p.key) > 1:
            row.problem = SAME_LOOKS
            continue
        mine = places.get((name, head, body, sex), [])
        if not mine:
            row.problem = NOT_IN_TREE
            continue
        # A place naming a villager slot whose person has this sex and stored name: the DLL finds them there (TreePerson's
        # first step), even when their looks have changed since the tree noted them.
        owners = {at.slot for at in mine if living.get(at.slot) == (at.gender, at.name)}
        if len(owners) > 1:
            row.problem = TWO_ENTRIES
            continue
        if owners:
            _at_home(row, by_slot[owners.pop()], living)
            continue
        found = [k for k in (tree_entry(entries, at, living) for at in mine) if k is not None]
        people = {entries[k].person or -1 - k for k in found}
        if len(people) > 1:
            row.problem = TWO_ENTRIES
            continue
        years = p.years if p.years is not None else -1
        if found:
            k = found[0]
            e = entries[k]
            row.entry = k
            row.member = Member(-1, sex, name, years, head, body, k, e.tone, e.birth)
            continue
        if len(mine) > 2:
            row.problem = TOO_MANY_PLACES
            continue
        if not mine[0].name:
            row.problem = NO_STORED_NAME
            continue
        row.member = Member(-1, sex, name, years, head, body, None)
        row.new = new_tree_entry(mine)
    return family, tree, out
