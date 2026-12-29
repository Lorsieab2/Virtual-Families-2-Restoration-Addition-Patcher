"""Last Names: family members' last names, in the game and in the patcher's files (the Virtual Villagers patcher's
Last Names, src/vv_last_names.py and native/vvfp_last_names/vvfp_last_names.c of v1.35.101, on Virtual Families 2).

Virtual Families 2 has no last names of its own: a family member has one name (bio+0x10, char[25]; docs/
vf2-save-format.md section 4), the game rolls a first name for every new person (CVillagerBio::SetRandomName), and the
player name (gs+0x25ABC) is the player's, not the family's. With Last Names:

* **The family name** is the last name of everyone born into the family: a baby gets the last name its parents'
  rule gives it -- by default its father's (From the father). A **married-in spouse** and a **founder** (the person
  the player adopts to start the family) arrive with a last name of their own, drawn at random from the pool (POOL).
  An **adopted child** (The Little Visitor, Adoption Services; the owner, 2026-12-03) takes the family's last name
  (adopted_last_name): the one a baby of the current generation's couple would get by the same rules; when that is
  none (the parent the rule names has none, or there is no couple), the family's name: the founder's last name,
  else the current head of the family's. A name that already has a last name (the player
  typed "Ann Lee" into the box) keeps it. A revived family member comes back with the name they died with.
* **The family rule** (RULES): From the father (the default), From the mother, 50:50 (the father's or the mother's,
  a fair coin for each child), or Random from the names the family has ever used. "From the father" and "From the
  mother" never give the other parent's last name: a child whose named parent has none gets none. A father the game
  does not know (a birth with no second parent in the Family Tree) leaves the mother's.
* **Each person's own rule** (OWN_RULES) for their children: the family's (none of their own), From the father,
  From the mother, 50:50, Random from the list (a fresh draw from the pool for each child) or Random from the names
  the family has ever used. A person's own rule ALWAYS beats the family's: one parent's own rule is used; both
  parents' when they agree; when they disagree, a fair coin for each child picks the father's or the mother's own
  rule (decide). Two living family members who share name, head, body and sex cannot have a rule of their own (a
  birth could not tell them apart).
* **Append only if the whole name fits**: a last name is given only when "<first name> <last name>" fits ROOM bytes
  as stored (18: what the game keeps of a name typed into the Details, Adoption or Dating box; the stock Details
  screen cuts a longer name just by showing it when no Unicode setting is on). A name the save keeps as a short form
  (a long name, vf2_names) never gets one.

The record (one per save slot, beside the save; the Virtual Villagers record's layout with family words):

    <save folder>\\Patcher\\Save <N>\\Last Names.dat, or the longer
    <save folder>\\Virtual Families 2 Patcher\\Save <N>\\Data\\Last Names\\Virtual Families 2 Last Names - Save <N>.dat

UTF-8 lines: RECORD_HEADER, then any of
    rule<TAB>father|mother|random|village                      the family rule (none: From the father)
    person<TAB><name><TAB><head><TAB><body><TAB>M|F<TAB><rule>   one person's own rule (father|mother|random|list|village)
    whole<TAB><name>                                           a name that is one first name (its words are no last name)
    given<TAB><name><TAB><head><TAB><body><TAB><M|F>           the player gave this person's last name (never "wrong")
    used<TAB><last name>                                       a last name the family has used: only ever added
A line that is not one of these is kept as it is (a later build's); two "person" lines for one person that disagree
give none. Being in "Virtual Families 2 Patcher\\Save <N>", the record goes wherever the slot's files go: Back Up and
Restore Saves, Copy Player Slot (the file name says the target's number), Move Player Slot and Delete; the Family
History DLL empties that folder for a new family (a new game, Start Over), and the record goes with it, as the Virtual
Villagers patcher's goes with Start Over. While the DLL could not set an earlier family's record aside, that record
stays unchanged and the family's record is the waiting file beside it, "... - Save <N> (waiting to be set aside).dat"
(kept_path: read_record and write_record use it, as the DLL does; waiting_state says so for the Last Names window), with
the lines of each family that began while it waited kept in "... - Save <N> (earlier family) <k>.dat"; they go wherever
the record goes, with the target's number in their names, and the Family History DLL's wipes keep them.

The game reads the same record: vf2lastnames_b200.dll (runtime/native/b200lastnames) gives each baby, spouse, founder
and adopted child their last name as the game makes them, by the rules above (birth_last_name and adopted_last_name
are the same rules in Python). The Last Names window (vf2_tools_gui) keeps the rules and gives everyone the family
tree knows, living or dead, their last names (vf2_tree_last_names: autofill, By generation, Random last names, and
give_everyone, which writes through Repair Saves & Logs' plan_everyone); give_last_names below renames only living
members at home, with the game closed, in the save and in every log, so the logs keep matching the save. Safety, as Rename Family: the game must
be closed; the whole save folder is backed up first ("Before Names"); every file is written through a
temporary file, swapped in and read back; any failure puts every changed file back.

What a rename changes (every place the patcher keeps a family member's name):
    the save        the member's name; every Family Tree record of them (name, sex, head and body all match); the
                    father's / mother's name fields of every villager record that name them by name and looks
    Up to 28 Children  an extra child's name in the Children file (and every sidecar re-keyed to the new save)
    the logs        every Family History record of them: a line naming them with their sex, head and body, and a
                    line that names them by name alone ("Current spouse of", "Earlier spouse", "Family members")
                    when no other person the family knows has that name
    the Family Tree Maker  the tree file and its edits (vf2_family_tree.renamed_keys)
    Original Looks, Gender Presentation, Head Look  each renamed person's entries and the founder key (vf2_looks_files)
    Sex Changes     each renamed person's lines, when their new name is certain (vf2_looks_files.carry_sex_changes)
    this record     each renamed person's own-rule line follows them; their new last name joins the "used" lines
The game's previous save (N+20) is left as it is (the game never loads it); a dead family member keeps their name.
"""
from __future__ import annotations

import random
import re
import struct
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import vf2_family_history as family_history
import vf2_game_text as game_text
import vf2_genealogy as gen
import vf2_long_paths as lp
import vf2_names as names
import vf2_rename_family as rename
import vf2_save_backup as save_backup
import vf2_save_layout as layout
import vf2_save_reader as reader

# ---------------------------------------------------------------------------
# The pool and the rules
# ---------------------------------------------------------------------------

# The owner's list (2026-11-28, "VF Default Last Names (owner list 2026-11-28).txt": 101 names, "Humphrey" honouring
# the creators; "Calpurnica" and "Campagnia" as typed), then the Virtual Villagers games' own 50 last names (the same
# list in all five games: scripts/vvfp_consistency_check.py LAST_NAMES of the Virtual Villagers patcher v1.35.101).
OWNER_NAMES = (
    "Humphrey", "Bayes", "Boole", "Cyphera", "Concat", "Dennis", "Linker", "Quanta", "Rossum", "Richards", "Ritchie",
    "Stroustrup", "Gosling", "Tukey", "Messina", "Lombardi", "Roma", "Albis", "Calpurnica", "Caesar", "Cornelius",
    "Verona", "Firenze", "Milano", "Torino", "Genovia", "Bergamo", "Campagnia", "Pelagia", "Tidewell", "Delmar",
    "Archer", "Auris", "Beck", "Fischer", "Marin", "Pinehurst", "Darkmoor", "Raymor", "Sterling", "Montague",
    "Beaumont", "Cavendish", "Whitmor", "Torres", "Bello", "Dubois", "Diallo", "Amari", "Halabi", "Tresoro", "Wilde",
    "Walker", "Abdul", "Thatcher", "Everett", "Hunter", "Harding", "Altomare", "Chang", "Amabile", "Zappone",
    "Valentia", "Vallero", "Vaccari", "Ali", "Kamau", "Amaya", "Maina", "Valiant", "Kaze", "Ianni", "Isbell",
    "Irvine", "Faron", "Fairchild", "Quinn", "Watchford", "Wegnar", "Wimberley", "Garfinkle", "Garlitz", "Golding",
    "Gaul", "Sarkisian", "Swarovski", "Sitara", "Izar", "Lyons", "Sussex", "Smith", "Argent", "Fendley", "Watters",
    "Isaac", "Augustine", "Qin", "Wan", "Long", "Hoshino", "Williams",
)
VV_NAMES = (
    "Akikai", "Alosaka", "Awanata", "Bahati", "Bandele", "Chinaka", "Chuchip", "Guedado", "Halima", "Helaku",
    "Jafari", "Jumapili", "Kaikala", "Kawanga", "Kalama", "Kenobi", "Kantigi", "Kekipi", "Kereteki", "Kimomi",
    "Kotori", "Mahuru", "Makawee", "Mashudu", "Matareka", "Murago", "Okelani", "Pamuya", "Pauwau", "Peponi",
    "Powaka", "Runako", "Sakura", "Salongo", "Shartati", "Shukura", "Sirikit", "Siutiti", "Tamikai", "Tangaroa",
    "Taranga", "Tasunke", "Tawonga", "Temitope", "Tokidoki", "Uzumati", "Wakanda", "Wambui", "Wanjiko", "Wikimak",
)
POOL = tuple(dict.fromkeys(OWNER_NAMES + VV_NAMES))      # every name once, the owner's first

def pool() -> tuple[str, ...]:
    """POOL and the player's own last names (Custom Stuff), as vf2lastnames_b200.dll draws from them."""
    import vf2_custom_stuff
    own = vf2_custom_stuff.last_names()
    return tuple(dict.fromkeys(POOL + own)) if own else POOL


ROOM = 18                 # bytes a name keeps as stored: the Details / Adoption / Dating boxes' GetText(.., 13h)
FIELD = 25                # bio+0x10 and a Family Tree record's name: char[25]
KIDS_FIELD = 28           # an extra child's name in the Children file

RULES = {
    "father": "From the father",
    "mother": "From the mother",
    "random": "50:50 (the father's or the mother's)",
    "village": "Random from the names the family has ever used",
}
DEFAULT_RULE = "father"
OWN_RULES = {
    "": "Use the family rule",
    "father": "From the father",
    "mother": "From the mother",
    "random": "50:50 (the father's or the mother's)",
    "list": "Random from the list",
    "village": "Random from the names the family has ever used",
}
OWN_LIST = "list"
USED_NAMES = "village"
NO_LAST_NAME = "(no last name)"
CUSTOM = "(custom last name - type here...)"
BACKUP_LABEL = save_backup.BEFORE_LAST_NAMES
RECORD_HEADER = "VF2 LAST NAMES v1"
FOLDER = "Last Names"
_SEX_LETTER = {"Male": "M", "Female": "F"}
_LETTER_SEX = {"M": "Male", "F": "Female"}
NUMERAL = re.compile(r"^[IVXLCDM]+$")


class LastNamesError(Exception):
    """Nothing was changed (or everything was put back); the message says why."""


class NothingToDo(LastNamesError):
    """Every chosen person already has the chosen name: not a fault."""


def size(text: str) -> int:
    return len(game_text.encode(text))


def usable_last_name(last: str) -> str | None:
    """Why ``last`` cannot be a last name (None when it can): one word of printable characters the save can keep,
    no "%" (an unpatched game reads it as a formatting instruction) and no "..." (the mark of a short form), short
    enough to follow a one-letter first name."""
    if not last:
        return "Type a last name."
    if any(ch in " \t" for ch in last):
        return "A last name is one word: no spaces."
    if any(ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0 or 0xD800 <= ord(ch) <= 0xDFFF for ch in last):
        return "A last name cannot hold control characters."
    if "%" in last or names.MARK in last or "…" in last:
        return 'A last name cannot hold "%" or an ellipsis.'
    if size(last) > ROOM - 2:
        return f"A last name can be at most {ROOM - 2} bytes as the save keeps it."
    return None


def split_name(name: str, whole: set[str] | frozenset = frozenset()) -> tuple[str, str, str]:
    """(first, last, suffix): a name's own part, its last name and what follows it (a Roman numeral: "Ann Lee II").
    The first word is never a last name; the last word after it that is no numeral is. A name the record says is one
    first name (``whole``, its words without a numeral) has no last name."""
    words = name.split(" ")
    k = len(words) - 1
    while k > 0 and NUMERAL.match(words[k]):
        k -= 1
    base, suffix = " ".join(words[:k + 1]), " ".join(words[k + 1:])
    if base in whole or k == 0:
        return base, "", suffix
    return " ".join(words[:k]), words[k], suffix


def last_of(name: str, whole: set[str] | frozenset = frozenset()) -> str:
    """The last name ``name`` carries ("" none)."""
    return split_name(name, whole)[1]


def with_last(name: str, last: str, whole: set[str] | frozenset = frozenset()) -> str:
    """``name`` with its last name replaced by ``last`` ("" removes it), any numeral kept after it."""
    first, _old, suffix = split_name(name, whole)
    return " ".join(word for word in (first, last, suffix) if word)


def fits(name: str, last: str, whole: set[str] | frozenset = frozenset()) -> bool:
    """Whether ``name`` with ``last`` fits ROOM bytes as stored."""
    return size(with_last(name, last, whole)) <= ROOM


def appended(name: str, last: str) -> str:
    """The game's naming (the DLL's AppendLastName): ``name`` + " " + ``last`` when the name is one word, the last
    name is usable and the whole name fits ROOM bytes; else ``name`` unchanged. A name with a space already (one the
    player typed with a last name) and a short form (vf2_names: it ends with the mark) keep theirs."""
    if not last or " " in name or name.endswith(names.MARK) or usable_last_name(last) is not None:
        return name
    whole = f"{name} {last}"
    return whole if size(whole) <= ROOM else name


def decide(father_rule: str | None, mother_rule: str | None, family_rule: str | None, coin: bool) -> str:
    """The rule a birth uses: one parent's own; both parents' when they are the same; when they disagree, the
    father's (``coin`` True) or the mother's (False) -- a fair coin for each child; the family's only when neither
    parent has one (the owner, for the Virtual Villagers patcher 2026-10-31: "a villager's own rule ALWAYS overrides
    the village-wide rule"). No rule at all: From the father."""
    if father_rule and mother_rule:
        return father_rule if father_rule == mother_rule or coin else mother_rule
    return father_rule or mother_rule or family_rule or DEFAULT_RULE


def own_rule(record: "Record", key: Key | None) -> str | None:
    """A person's own rule (None: none; the DLL's OwnRule): the line of their name, head, body and sex; else -- a
    person's looks change and they stay the same person (a new outfit changes the body, a new hairstyle the head, and
    the Family Tree keeps the look a person had when it recorded them) -- the lines of their name and sex: the rule
    they all give, else the one their lines with the same head give, else the one those with the same body give."""
    if key is None:
        return None
    exact = record.own.get(key)
    if exact:
        return exact
    name, head, body, sex = key
    same = [(k, r) for k, r in record.own.items() if r and k[0] == name and k[3] == sex]
    for pick in (lambda k: True, lambda k: k[1] == head, lambda k: k[2] == body):
        rules = {r for k, r in same if pick(k)}
        if len(rules) == 1:
            return rules.pop()
    return None


def given_who(given, keys) -> dict[tuple, tuple]:
    """Whose each "given" line is among ``keys`` (whole name, head, body, sex): the person of its exact look; else, as
    own_rule finds a person whose looks changed (the game's own outfits tell nobody), a line nobody's look matches is
    that of the only one with its name and sex, or the only one of them with its head, or its body. A line that could be
    more than one person's is left out."""
    keys = set(keys)
    out = {line: line for line in given if line in keys}
    for line in sorted(set(given) - keys):
        same = [k for k in keys - set(out.values()) if k[0] == line[0] and k[3] == line[3]]
        for some in (same, [k for k in same if k[1] == line[1]], [k for k in same if k[2] == line[2]]):
            if len(some) == 1:
                out[line] = some[0]
                break
    return out


def carry_given(given, renamed: dict[tuple, str], everyone) -> set[tuple]:
    """The "given" lines after ``renamed`` (key -> new whole name): each follows its person, with the look they have now
    when it was kept with an older one. ``everyone()``: the keys of everyone the family tree knows, as they are named
    before the renames; asked for only when a line's look is not a renamed person's."""
    older = any(line not in renamed and any(k[0] == line[0] and k[3] == line[3] for k in renamed) for line in given)
    who = given_who(given, everyone()) if older else {}
    out = set()
    for line in given:
        key = who.get(line, line)
        out.add((renamed[key], *key[1:]) if key in renamed else line)
    return out


def given_of(record: "Record", keys) -> set[Key]:
    """Those of ``keys`` whose last name the player gave (given_who)."""
    return set(given_who(record.given, keys).values())


def birth_last_name(rule: str, father_last: str, mother_last: str, father_known: bool, first_name: str,
                    used: set[str] | frozenset, rng: random.Random) -> str:
    """The last name a baby gets at its birth by ``rule`` (the DLL's BirthLastName, the same rule): the father's or the
    mother's ("" when the named parent has none: never the other's), a fair coin between the two (one parent's when
    only one has one), a draw from the pool, or a draw from the ``used`` names (none: from the pool). A father the game
    does not know leaves the mother's. Only last names that fit after ``first_name`` are drawn; "" when none does."""
    if rule == "father":
        return father_last if father_known else mother_last
    if rule == "mother":
        return mother_last
    if rule == "random":
        if father_known and father_last and mother_last:
            return father_last if rng.random() < 0.5 else mother_last
        return (father_last if father_known else "") or mother_last
    if rule == USED_NAMES:
        drawn = sorted(n for n in used if usable_last_name(n) is None and fits(first_name, n))
        if drawn:
            return rng.choice(drawn)
    drawn = [n for n in pool() if fits(first_name, n)]
    return rng.choice(drawn) if drawn else ""


def adopted_last_name(rule: str, father_last: str, mother_last: str, father_known: bool, couple: bool,
                      family_names: tuple[str, ...], first_name: str, used: set[str] | frozenset,
                      rng: random.Random) -> str:
    """An adopted child's last name (the DLL's OnAdopted; the owner, 2026-12-03): the family's. ``rule`` and the
    parents' last names are the current generation's couple's (``couple`` False: there is none), as for their baby
    (birth_last_name); when that gives none, the first of ``family_names`` (the founder's last name, then the current
    head of the family's) that is not empty."""
    last = birth_last_name(rule, father_last, mother_last, father_known, first_name, used, rng) if couple else ""
    return last or next((n for n in family_names if n), "")


def arrival_last_name(first_name: str, rng: random.Random, used: set[str] | frozenset = frozenset()) -> str:
    """A spouse's or a founder's last name (the DLL's DrawFresh): a draw from the pool, every name that fits equally
    likely, among those the family has not used (``used``) while any is left -- a newcomer brings a last name of their
    own, as the Virtual Villagers patcher's unique last names; "" when none fits."""
    drawn = [n for n in pool() if fits(first_name, n)]
    fresh = [n for n in drawn if n not in used]
    return rng.choice(fresh or drawn) if drawn else ""


# ---------------------------------------------------------------------------
# The record
# ---------------------------------------------------------------------------

Key = tuple            # (name, head, body, sex): a person, as a child's record names its parents


@dataclass
class Record:
    rule: str | None = None                                 # the family rule; None: none recorded (From the father)
    own: dict[Key, str] = field(default_factory=dict)       # each person's own rule
    whole: set[str] = field(default_factory=set)            # names that are one first name
    used: set[str] = field(default_factory=set)             # every last name the family has used
    other: list[str] = field(default_factory=list)          # lines this build does not know: kept as they are
    given: set[Key] = field(default_factory=set)            # people whose last name the player gave: never "wrong"

    @property
    def family_rule(self) -> str:
        return self.rule or DEFAULT_RULE


def record_path(folder: Path, slot: int) -> Path:
    """The slot's Last Names file, where the router says it is (vf2_save_layout.slot_place)."""
    return layout.slot_place(folder, slot, "Data", FOLDER, f"Virtual Families 2 Last Names - Save {slot}.dat")


# When vf2lastnames_b200.dll cannot set an earlier family's record aside as a new family begins (the "(earlier family)"
# file read-only, open elsewhere, a link: b200lastnames.cpp Waiting), that record stays where it is, unchanged, and the
# new family's record is the waiting file beside it until it can be; the waiting lines of a family that began while it
# still waited are kept in a numbered "(earlier family) <k>.dat" file (k = 2, 3, ...).
WAITING_TAIL = " (waiting to be set aside)"
SHORT_WAITING_TAIL = " (waiting)"       # beside its short name ("Patcher\\Save <N>")
EARLIER_TAIL = " (earlier family)"
_NUMBERED = re.compile(r"^(?:Virtual Families 2 Last Names - Save (\d)|Last Names) \(earlier family\) ([1-9]\d*)\.dat$",
                       re.IGNORECASE)


def waiting_path(folder: Path, slot: int) -> Path:
    """The family's record while the earlier family's waits to be set aside: its name and " (waiting to be
    set aside).dat"."""
    path = record_path(folder, slot)
    tail = WAITING_TAIL if path.name.casefold().startswith("virtual families 2") else SHORT_WAITING_TAIL
    return path.with_name(f"{path.stem}{tail}{path.suffix}")


def kept_path(folder: Path, slot: int) -> Path:
    """The file that holds the family's record now, as the DLL reads and writes it: the waiting file while it is
    there, else the record."""
    waiting = waiting_path(folder, slot)
    return waiting if lp.long_path(waiting).is_file() else record_path(folder, slot)


def numbered_paths(folder: Path, slot: int) -> list[Path]:
    """The numbered "(earlier family) <k>.dat" files beside the record, by k."""
    where = record_path(folder, slot).parent
    if lp.is_link(where) or not lp.long_path(where).is_dir():
        return []
    found = [(int(m.group(2)), p) for p in lp.iterdir(where)
             for m in [_NUMBERED.match(p.name)] if m and int(m.group(1) or slot) == slot and lp.long_path(p).is_file()]
    return [p for _k, p in sorted(found)]


@dataclass
class Waiting:
    """The slot's earlier family's record waits to be set aside (waiting_state)."""
    record: Path                    # the earlier family's record, kept unchanged
    path: Path                      # the waiting file: the family's record until then
    lines: list[str]                # its lines, after the header
    numbered: list[Path]            # families that began while it waited: their lines, kept


def waiting_state(folder: Path, slot: int) -> Waiting | None:
    """Whether the slot's earlier family's record waits to be set aside, and what waits with it; None: it does not."""
    path = waiting_path(folder, slot)
    if not lp.long_path(path).is_file():
        return None
    try:
        text = lp.long_path(path).read_bytes().decode("utf-8", "replace")
    except OSError:
        text = ""
    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line]
    if lines and lines[0] == RECORD_HEADER:
        lines = lines[1:]
    return Waiting(record_path(folder, slot), path, lines, numbered_paths(folder, slot))


def own_line(key: Key, rule: str) -> str:
    name, head, body, sex = key
    return f"person\t{name}\t{head}\t{body}\t{_SEX_LETTER[sex]}\t{rule}"


def parse_record(text: str) -> Record:
    """The record's lines; anything else is kept for writing back. A file whose first line is not RECORD_HEADER is
    no record (an empty one)."""
    lines = text.replace("\r\n", "\n").split("\n")
    out = Record()
    if not lines or lines[0] != RECORD_HEADER:
        return out
    clash: set[Key] = set()
    for line in lines[1:]:
        if not line:
            continue
        parts = line.split("\t")
        if parts[0] == "rule" and len(parts) == 2 and parts[1] in RULES:
            out.rule = parts[1]
        elif (parts[0] == "person" and len(parts) == 6 and parts[1] and re.fullmatch(r"-?\d+", parts[2])
              and re.fullmatch(r"-?\d+", parts[3]) and parts[4] in _LETTER_SEX and parts[5] in OWN_RULES and parts[5]):
            key = (parts[1], int(parts[2]), int(parts[3]), _LETTER_SEX[parts[4]])
            if out.own.get(key, parts[5]) != parts[5]:
                clash.add(key)
            out.own[key] = parts[5]
        elif parts[0] == "whole" and len(parts) == 2 and parts[1]:
            out.whole.add(parts[1])
        elif (parts[0] == "given" and len(parts) == 5 and parts[1] and re.fullmatch(r"-?\d+", parts[2])
              and re.fullmatch(r"-?\d+", parts[3]) and parts[4] in _LETTER_SEX):
            out.given.add((parts[1], int(parts[2]), int(parts[3]), _LETTER_SEX[parts[4]]))
        elif parts[0] == "used" and len(parts) == 2 and usable_last_name(parts[1]) is None:
            out.used.add(parts[1])
        elif parts[0] in ("rule", "person", "whole", "given", "used"):
            continue                                        # a damaged line of a kind this build knows: left out
        else:
            out.other.append(line)
    for key in clash:
        out.own.pop(key, None)
    return out


def render_record(record: Record) -> bytes:
    lines = [RECORD_HEADER] + ([f"rule\t{record.rule}"] if record.rule else [])
    lines += [own_line(key, r) for key, r in sorted(record.own.items(), key=lambda kv: repr(kv[0])) if r in OWN_RULES and r]
    lines += [f"whole\t{name}" for name in sorted(record.whole)]
    lines += ["\t".join(("given", name, str(head), str(body), _SEX_LETTER[sex]))
              for name, head, body, sex in sorted(record.given) if sex in _SEX_LETTER]
    lines += [f"used\t{name}" for name in sorted(record.used) if usable_last_name(name) is None]
    lines += record.other
    return ("\n".join(lines) + "\n").encode("utf-8")


def read_record(folder: Path, slot: int) -> Record:
    try:
        return parse_record(lp.long_path(kept_path(folder, slot)).read_bytes().decode("utf-8"))
    except (OSError, UnicodeError):
        return Record()


# ---------------------------------------------------------------------------
# The family
# ---------------------------------------------------------------------------

@dataclass
class Member:
    """A living family member at home."""
    key: Key                        # (name, head, body, sex) with the whole name
    name: str                       # the whole name (vf2_names)
    stored: str                     # the name as the save keeps it (a short form for a long name)
    slot: int                       # the villager record (household slot)
    sex: str
    head: int
    body: int
    age_years: int | None
    father: Key | None              # the parents the Family Tree records (None: none)
    mother: Key | None
    how: str                        # "born", "founder", "married in", "adopted"
    extra_child: bool = False       # child 7..28 (Up to 28 Children): its name is in the Children file too
    family: tuple = ()              # an adopted child: the founder, then the head of their generation (their keys)

    @property
    def label(self) -> str:
        age = "" if self.age_years is None else f", {self.age_years}"
        return f"{self.name} ({self.sex}{age})"


@dataclass
class Family:
    folder: Path
    slot: int
    members: list[Member]                         # living, at home, oldest first
    known_names: dict[str, set[Key]]              # every name the family's records hold -> the people with it
    data: bytes                                   # the save as read


def _key(p: gen.Person) -> Key | None:
    if p is None or p.head is None or p.body is None or p.sex not in _SEX_LETTER:
        return None
    return (p.name, p.head, p.body, p.sex)


def read_family(folder: Path, slot: int) -> Family:
    """The slot's living family members at home, with the parents the save's Family Tree (and the Family History log)
    gives them. Only read."""
    folder = Path(folder)
    path = rename.save_path(folder, slot)
    try:
        data = lp.long_path(path).read_bytes()
        save = reader.parse_family_save(data)
    except FileNotFoundError as exc:
        raise LastNamesError(f"Family slot {slot} has no family ({path.name} is missing).") from exc
    except (OSError, reader.SaveFormatError, ValueError, struct.error) as exc:
        raise LastNamesError(f"{path.name} could not be read as a Virtual Families 2 save: {exc}") from exc
    try:
        village = gen.load_village(folder, slot=slot)
    except gen.GenealogyError as exc:
        raise LastNamesError(str(exc)) from exc
    people = village.people
    home = {v.slot: v for v in save.household()}
    known: dict[str, set[Key]] = {}
    for p in people.values():
        key = _key(p)
        if key is not None:
            known.setdefault(p.name, set()).add(key)
    members = []
    for p in sorted(people.values(), key=lambda q: q.order_key()):
        key = _key(p)
        if key is None or not p.alive or p.gone or p.upcoming or p.slot not in home:
            continue
        v = home[p.slot]
        if (v.head, v.body, v.gender) != (p.head, p.body, 0 if p.sex == "Male" else 1):
            continue
        if p.adopted:
            how = "adopted"
        elif p.father is not None or p.mother is not None:
            how = "born"
        elif p.arrived or p.how == "Married in":
            how = "married in"
        else:
            how = "founder"
        heads = ()
        if how == "adopted":                    # the family's name, when the couple's rule gives none
            # village.couples is keyed by the save's record generation, the one in the child's seat ("g2.c3": the
            # record that adopted them); p.generation is the display generation, one more (vf2_genealogy).
            seat = re.fullmatch(r"g(\d+)\.c\d+", p.seat or "")
            adopting = int(seat.group(1)) if seat else p.generation - 1
            founding = min(village.couples) if village.couples else 1
            heads = tuple(k for k in (_key(people.get((village.couples.get(g) or [None])[0]))
                                      for g in (founding, adopting)) if k is not None)
        members.append(Member(key, p.name, v.name, p.slot, p.sex, p.head, p.body, v.age_years,
                              _key(people.get(p.father)) if p.father is not None else None,
                              _key(people.get(p.mother)) if p.mother is not None else None,
                              how, extra_child=p.seat.startswith("house."), family=heads))
    return Family(folder, slot, members, known, data)


def indistinguishable(members: list[Member]) -> set[Key]:
    """The keys two or more living members share: no rule of their own can be kept for them."""
    seen: dict[Key, int] = {}
    for m in members:
        seen[m.key] = seen.get(m.key, 0) + 1
    return {k for k, n in seen.items() if n > 1}


def _seeded(*parts) -> random.Random:
    return random.Random(zlib.crc32(("|".join(repr(p) for p in parts)).encode("utf-8")))


def proposed(family: Family, record: Record) -> dict[Key, str]:
    """Each living member's last name by the rules, for the window to offer ("" none): a founder and a married-in
    spouse keep the last name they carry, or get a draw from the pool (the same each time for the same person); a
    child born into the family gets the one its parents' rules give it -- their parents' as this gives them, parents
    first; an adopted child (the owner, 2026-12-03) the one its adoptive parents' (the Family Tree's couple) rules give,
    or when that is none the family's name: the founder's last name, else their generation's head's. A random pick (50:50, the lists, a disagreement's coin) keeps the last name a child already
    carries when that pick could have given it (the game's draw at the birth); else it is the same each time."""
    by_key = {m.key: m for m in family.members}
    whole = record.whole
    used = set(record.used) | {last_of(m.name, whole) for m in family.members} - {""}
    out: dict[Key, str] = {}

    def last(key: Key | None, seen: frozenset) -> str:
        if key is None:
            return ""
        if key in by_key:
            return give(by_key[key], seen)
        return last_of(key[0], whole)

    def by_rule(m: Member, rule: str, seen: frozenset) -> str:
        have = last_of(m.name, whole)
        dad, mum = last(m.father, seen), last(m.mother, seen)
        if rule == "father":
            return dad if m.father is not None else mum
        if rule == "mother":
            return mum if m.mother is not None else dad
        if rule == "random":
            if dad and mum:
                return have if have in (dad, mum) else (dad if _seeded("50:50", m.key).random() < 0.5 else mum)
            return dad or mum
        if rule == USED_NAMES:
            pick = sorted(n for n in used if fits(m.name, n, whole))
            if have and have in used:
                return have
            if pick:
                return _seeded("used", m.key).choice(pick)
        if have and have in pool():                       # Random from the list: the draw it carries stays
            return have
        pick = [n for n in pool() if fits(m.name, n, whole)]
        return _seeded("list", m.key).choice(pick) if pick else have

    def family_name(m: Member, seen: frozenset) -> str:
        """An adopted child's fallback: the founder's, then their generation's head's -- the last name each is given
        here, or the one they carry (the name the DLL reads in the Family Tree)."""
        return next((n for n in (last(k, seen) or last_of(k[0], whole) for k in m.family) if n), "")

    def give(m: Member, seen: frozenset = frozenset()) -> str:
        if m.key in out:
            return out[m.key]
        have = last_of(m.name, whole)
        if m.how not in ("born", "adopted") or m.key in seen:
            result = have or arrival_last_name(m.name, _seeded("arrival", m.key), used)
        elif m.how == "adopted" and m.father is None and m.mother is None:      # no couple: the family's name
            result = family_name(m, seen | {m.key})
        else:
            seen = seen | {m.key}
            fr = own_rule(record, m.father)
            mr = own_rule(record, m.mother)
            if fr and mr and fr != mr:
                a, b = by_rule(m, fr, seen), by_rule(m, mr, seen)
                result = have if have and have in (a, b) else (a if _seeded("coin", m.key).random() < 0.5 else b)
            else:
                result = by_rule(m, decide(fr, mr, record.family_rule, True), seen)
            if not result and m.how == "adopted":
                result = family_name(m, seen)
        if result and not fits(m.name, result, whole):
            result = have
        out[m.key] = result
        return result

    for m in family.members:
        give(m)
    return out


# ---------------------------------------------------------------------------
# The plan: every file's new bytes
# ---------------------------------------------------------------------------

@dataclass
class Plan:
    folder: Path
    slot: int
    renames: dict[Key, str]                              # each renamed member's key -> the new whole name
    changes: list[rename.FileChange] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    record: Record | None = None


def name_problem(m: Member, last: str, whole: set[str]) -> str | None:
    """Why ``m`` cannot be given ``last`` ("" removes their last name), or None."""
    if m.stored != m.name:
        return f"{m.name} is kept in the save as a short form, so no last name fits."
    if last:
        problem = usable_last_name(last)
        if problem:
            return problem
        if not fits(m.name, last, whole):
            return f"{with_last(m.name, last, whole)} is longer than the {ROOM} bytes a name keeps."
    return None


def _put(buf: bytearray, at: int, width: int, name: str) -> None:
    buf[at:at + width] = game_text.field_bytes(name, width)


def _peep_offsets() -> list[int]:
    base = reader.gs_to_file(reader.GS_FAMILY_TREE) + 4
    out = []
    for g in range(reader.FAMILY_RECORDS):
        r = base + g * reader.FAMILY_RECORD_SIZE
        out += [r + 0x04, r + 0xDC] + [r + 0x1B8 + k * reader.PEEP_RECORD_SIZE for k in range(reader.FAMILY_CHILD_SLOTS)]
    return out


def _i32(b, at: int) -> int:
    return struct.unpack_from("<i", b, at)[0]


def _cstr(b, at: int, width: int) -> bytes:
    raw = bytes(b[at:at + width])
    return raw.split(b"\0", 1)[0]


def renamed_save(data: bytes, members: list[Member], renames: dict[Key, str]) -> bytes:
    """The save with every renamed member's stored name changed: their villager record, every Family Tree record of
    them (name, sex, head and body all match) and the father's / mother's name of every villager record that names
    them by name and looks. Every match is made against the save as it was read (``data``), never against a field
    already renamed here, so two people of one first name and looks who swap last names each get their own."""
    buf = bytearray(data)
    gender = {"Male": 0, "Female": 1}
    vbase = reader.gs_to_file(reader.GS_VILLAGERS)
    peeps = _peep_offsets()
    for m in members:
        if m.key not in renames:
            continue
        old = game_text.encode(m.stored)
        new = renames[m.key]
        bio = vbase + m.slot * reader.VILLAGER_RECORD_SIZE + 0x08
        _put(buf, bio + 0x10, FIELD, new)
        for at in peeps:
            if (_cstr(data, at, FIELD) == old and data[at + 0x1A] and
                    (_i32(data, at + 0x1C), _i32(data, at + 0x20), _i32(data, at + 0x24)) == (gender[m.sex], m.head, m.body)):
                _put(buf, at, FIELD, new)
        for s in range(reader.VILLAGER_SLOTS):
            b = vbase + s * reader.VILLAGER_RECORD_SIZE + 0x08
            if _cstr(data, b + 0x34, FIELD) == old and (_i32(data, b + 0x68), _i32(data, b + 0x6C)) == (m.head, m.body):
                _put(buf, b + 0x34, FIELD, new)
            if _cstr(data, b + 0x4E, FIELD) == old and (_i32(data, b + 0x70), _i32(data, b + 0x74)) == (m.head, m.body):
                _put(buf, b + 0x4E, FIELD, new)
    return bytes(buf)


def renamed_children_file(data: bytes, members: list[Member], renames: dict[Key, str]) -> bytes:
    """A Children file (Up to 28 Children) with each renamed extra child's name changed (slot, sex, head, body and
    name all match) and its checksum made again; the same bytes when none is renamed."""
    sidecar = gen.read_children_sidecar(data)
    if sidecar is None:
        return data
    buf = bytearray(data)
    gender = {"Male": 0, "Female": 1}
    changed = False
    for i, c in enumerate(sidecar.children):
        for m in members:
            if (m.key in renames and c.slot == m.slot and c.sex == gender[m.sex] and (c.head, c.body) == (m.head, m.body)
                    and c.name == m.stored):
                at = gen.KIDS_HEADER + i * gen.KIDS_ENTRY + 24
                buf[at:at + KIDS_FIELD] = game_text.field_bytes(renames[m.key], KIDS_FIELD)
                changed = True
    if not changed:
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, gen.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


_HEADING = re.compile(r"^\[[^\]]*\] .+ \d+$")
_RECORD_KIND = re.compile(r"^\[[^\]]*\] (.+) \d+$")      # a record's heading: "[<date>] <kind> <n>"
_LINE = re.compile(r"^(?P<indent> +)(?P<label>[^:]+): ?(?P<value>.*)$")
PERSON_LABELS = ("Name", "Child", "Mother", "Father", "Family member", "Married", "Divorced", "Parent",
                 "Parent (married in)", "New name")
TOP_LOOKS = ("Name", "New name")          # a record whose person's Sex / Head / Body stand beside the name


def _plain_names(family: Family, renames: dict[Key, str]) -> dict[str, str]:
    """Old name -> new name for the lines that name a person by name alone: only when one renamed person has that
    name and nobody else the family's records know has it."""
    out: dict[str, str] = {}
    for key, new in renames.items():
        holders = family.known_names.get(key[0], set()) | {key}
        same = [k for k in holders if k != key]
        if not same and sum(1 for k in renames if k[0] == key[0]) == 1:
            out[key[0]] = new
    return out


def _by_looks(renames: dict[Key, str], name: str, looks: dict) -> str | None:
    """The new name of the renamed person a log line names with these looks: name, head and body must match, and the
    sex too when the line gives it in the game's English words (a translated game writes its own)."""
    try:
        head, body = int(looks["Head"]), int(looks["Body"])
    except (KeyError, ValueError):
        return None
    sex = looks.get("Sex")
    found = [new for (n, h, b, s), new in renames.items()
             if (n, h, b) == (name, head, body) and (sex not in _SEX_LETTER or s == sex)]
    return found[0] if len(set(found)) == 1 else None


def renamed_log(text: str, renames: dict[Key, str], plain: dict[str, str], skip: tuple[str, ...] = ()) -> str:
    """A Family History file's text with every renamed person put under their new name: a line naming them with
    their sex, head and body (one step in under the name, or beside it in a record about them alone), and a line
    that names them by name alone (``plain``): "Current spouse of <name>: <name>", "Earlier spouse", "Family
    members". A record of a kind in ``skip`` ("Death"...) is left as it is. Headings, the file's first line and every
    other line stay exactly as they are."""
    lines = text.split("\n")
    starts = [i for i, line in enumerate(lines) if _HEADING.match(line.rstrip("\r"))] + [len(lines)]
    out = list(lines)
    for a, b in zip(starts, starts[1:]):
        if skip and _RECORD_KIND.match(lines[a].rstrip("\r")).group(1) in skip:
            continue
        parsed = []
        for i in range(a + 1, b):
            raw = lines[i]
            cr = "\r" if raw.endswith("\r") else ""
            m = _LINE.match(raw[:-1] if cr else raw)
            parsed.append((i, cr, m))
        top = {m.group("label"): m.group("value") for _i, _cr, m in parsed if m and len(m.group("indent")) == 2}
        for k, (i, cr, m) in enumerate(parsed):
            if not m or len(m.group("indent")) != 2:
                continue
            label, value = m.group("label"), m.group("value")
            new = None
            if label in PERSON_LABELS:
                sub = {}
                for _j, _c, n in parsed[k + 1:]:
                    if not n or len(n.group("indent")) <= 2:
                        break
                    sub[n.group("label")] = n.group("value")
                looks = sub if "Head" in sub else (top if label in TOP_LOOKS else {})
                if "Head" in looks and "Body" in looks:
                    new = _by_looks(renames, value, looks)
                else:
                    new = plain.get(value)
                if new is not None:
                    out[i] = f"  {label}: {new}{cr}"
                continue
            if label.startswith("Current spouse of "):
                who = label[len("Current spouse of "):]
                out[i] = f"  Current spouse of {plain.get(who, who)}: {plain.get(value, value)}{cr}"
            elif label == "Earlier spouse":
                found = re.match(r"^(.+?)( \((?:died|divorced)\))?$", value)
                if found and found.group(1) in plain:
                    out[i] = f"  {label}: {plain[found.group(1)]}{found.group(2) or ''}{cr}"
            elif label == "Family members":
                out[i] = f"  {label}: {', '.join(plain.get(n, n) for n in value.split(', '))}{cr}"
    return "\n".join(out)


def _logs(folder: Path, slot: int) -> list[Path]:
    return family_history.files(folder, slot)


def _tree_files(folder: Path, slot: int) -> list[Path]:
    """The Family Tree Maker's files of the slot (its tree, edits and exports, and an earlier family's), in either of
    their places."""
    long, short = layout.slot_roots(folder, slot)
    found = []
    for where in (long / "Data" / "Family Tree", short, short / "Exports"):
        if lp.long_path(where).is_dir():
            found += sorted(p for p in lp.iterdir(where) if p.suffix.lower() in (".tree", ".json")
                            and lp.long_path(p).is_file()
                            and layout.key(p.relative_to(folder)).parent.name == "Family Tree")
    return found


def plan(family: Family, chosen: dict[Key, str], record: Record) -> Plan:
    """Every file's new bytes for giving ``chosen`` members ("" none) their last names, and the record with the new
    rules: nothing is written here. A member whose name would not change is left out."""
    folder, slot = family.folder, family.slot
    result = Plan(folder, slot, {})
    whole = record.whole
    by_key = {m.key: m for m in family.members}
    for key, last in chosen.items():
        m = by_key.get(key)
        if m is None:
            raise LastNamesError(f"{key[0]} is not a living family member at home.")
        problem = name_problem(m, last, whole)
        if problem:
            raise LastNamesError(problem)
        new = with_last(m.name, last, whole)
        if new != m.name:
            result.renames[key] = new
    clash = {k for k in result.renames if k in indistinguishable(family.members)}
    if clash:
        result.notes.append("Family members who share a name and looks get the same last name.")
    # the record: the rules, own-rule lines following the renamed, the new last names "used"
    new_record = Record(record.rule, dict(record.own), set(record.whole), set(record.used), list(record.other),
                        set(record.given))
    for key, new in result.renames.items():
        if key in new_record.own:
            new_record.own[(new, *key[1:])] = new_record.own.pop(key)
    new_record.used |= {last_of(new, whole) for new in result.renames.values()} - {""}
    new_record.used |= {last_of(m.name, whole) for m in family.members} - {""}
    result.record = new_record
    if not result.renames:
        return result
    save_file = rename.save_path(folder, slot)
    updated = renamed_save(family.data, family.members, result.renames)
    result.changes.append(rename.FileChange(save_file, family.data, updated))
    # every sidecar that described the save is re-keyed to it; the Children file's extra children renamed too
    import vf2_copy_slot as copy_slot
    for path, kind, before, after in copy_slot.sidecar_rekeys(folder, slot, [(family.data, updated)]):
        if kind == "Children":
            after = copy_slot.rekeyed(renamed_children_file(after, family.members, result.renames), updated)
        result.changes.append(rename.FileChange(path, before, after))
    plain = _plain_names(family, result.renames)
    for path in _logs(folder, slot):
        raw = lp.long_path(path).read_bytes()
        text = family_history.log_text(raw)
        new_text = renamed_log(text, result.renames, plain)
        if new_text != text:
            result.changes.append(rename.FileChange(path, raw, family_history.log_bytes(new_text)))
    tree_renames = {key[:3]: new for key, new in result.renames.items()}
    if tree_renames:
        import vf2_family_tree as tree          # imported here: the tree module is large
        for path in _tree_files(folder, slot):
            raw = lp.long_path(path).read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeError:
                continue
            new_text = tree.renamed_keys(text, tree_renames)
            if new_text != text:
                result.changes.append(rename.FileChange(path, raw, new_text.encode("utf-8")))
    # the Original Looks, Gender Presentation and Head Look files: the renamed keep their entries, the founder key
    # follows; and the Sex Changes file's lines
    import vf2_looks_files as looks_files
    for path, before, after in looks_files.carry_renames(folder, slot, family.data, updated):
        result.changes.append(rename.FileChange(path, before, after))
    return result


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

@dataclass
class Result:
    folder: Path
    slot: int
    renames: dict[Key, str]
    backup: object | None
    changed: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    parents: dict = field(default_factory=dict)     # key -> [(child, "father" / "mother")]: parent names in the save


def renamed_fields(family: Family, renames: dict[Key, str]) -> list[tuple[str, str, object, str, int, int]]:
    """(old name, new name, age in years or None, sex, head, body) of each renamed family member, oldest first."""
    return [(m.name, renames[m.key], m.age_years, m.sex, m.head, m.body) for m in family.members if m.key in renames]


def renamed_records(folder: Path, slot: int, renamed: list[tuple[str, str, object, str, int, int]], how: str,
                    generations: int | None = None) -> list[tuple[str, list[tuple[str, object]]]]:
    """The "Renamed" records (family_history.appended_records' (kind, fields)) for ``renamed``: Old name, New name,
    Age ("(unknown)" when the save keeps none), Sex, Head, Body, How, and the save's generation when it can be read."""
    if generations is None:
        try:
            generations = reader.parse_family_save(lp.long_path(rename.save_path(folder, slot)).read_bytes()).family_tree.num_generations
        except (OSError, reader.SaveFormatError, ValueError, struct.error):
            generations = None
    records = []
    for old, new, age, sex, head, body in renamed:
        fields = [("Old name", old), ("New name", new), ("Age", age if age is not None else "(unknown)"),
                  ("Sex", sex), ("Head", head), ("Body", body), ("How", how)]
        if generations is not None:
            fields.append(("Generation", generations))
        records.append(("Renamed", fields))
    return records


def with_renamed_records(changes: list[rename.FileChange], folder: Path, slot: int,
                         renamed: list[tuple[str, str, object, str, int, int]], how: str, when: datetime,
                         generations: int | None = None) -> list[rename.FileChange]:
    """``changes`` with one "Renamed" record per renamed person added to the slot's newest Family History file (the
    owner, 2026-12-06: "everything is important and must be logged for everything"), in the layout the Family History
    DLL gives a rename in the Details box (Old name, New name, Age, Sex, Head, Body, Generation), with How: ``how``.
    An age the save does not keep reads "(unknown)". Nothing when no one is renamed or the slot has no log."""
    if not renamed:
        return changes
    planned = {c.path: c.updated for c in changes}
    records = renamed_records(folder, slot, renamed, how, generations)
    add = family_history.appended_records(folder, slot, records, when, planned)
    if add is None:
        return changes
    path, before, after = add
    kept = [c for c in changes if c.path != path]
    return kept + [rename.FileChange(path, before, after)]


def write_record(folder: Path, slot: int, record: Record) -> rename.FileChange:
    """The record's change (nothing is written here; the waiting file's while it is there, kept_path): its "used" lines
    are only ever added to."""
    path = kept_path(folder, slot)
    try:
        before = lp.long_path(path).read_bytes()
    except FileNotFoundError:
        before = None
    on_disk = parse_record(before.decode("utf-8", "replace")) if before else Record()
    record = Record(record.rule, dict(record.own), set(record.whole), set(record.used) | on_disk.used,
                    record.other or on_disk.other, set(record.given))
    return rename.FileChange(path, before or b"", render_record(record), created=before is None)


def give_last_names(folder: Path, slot: int, chosen: dict[Key, str], record: Record,
                    processes: save_backup.ProcessController | None = None, now: datetime | None = None) -> Result:
    """Keep ``record`` (the rules) for ``slot`` and give each ``chosen`` living member their last name ("" none) in the
    save and in every log. Refused (LastNamesError, nothing changed) while the game runs or when the save cannot be
    read; otherwise the save folder is backed up first when a name changes, every file is replaced atomically and read
    back, and any failure puts every changed file back."""
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise LastNamesError(str(exc).replace("the old name back", "the old names back")) from exc
    family = read_family(folder, slot)
    short = {m.key for m in family.members if m.stored != m.name}
    for key in record.own:
        if key in short:
            raise LastNamesError(f"{key[0]} is kept in the save as a short form (a long name), so the game cannot "
                                 "tell them at a birth: they cannot have a rule of their own.")
        if key in indistinguishable(family.members):
            raise LastNamesError(f"Two family members are called {key[0]} and look the same, so neither can have a "
                                 "rule of their own.")
    work = plan(family, chosen, record)
    changes = with_renamed_records(list(work.changes), folder, slot, renamed_fields(family, work.renames),
                                   "Last Names window", when)
    record_change = write_record(folder, slot, work.record)
    if record_change.updated != record_change.original or record_change.created:
        changes.append(record_change)
    if not changes:
        raise NothingToDo("Every family member already has the last name chosen, and the rules are already kept.")
    link = lp.link_in_the_way(folder, [c.path for c in changes])    # the Names and Last Names files among them
    if link is not None:
        raise LastNamesError(save_backup.link_refusal(link))
    backup = None
    if work.renames:
        try:
            backup = save_backup.copy_save_folder(folder, when, suffix=BACKUP_LABEL)
        except save_backup.BackupError as exc:
            raise LastNamesError(f"The backup before giving last names failed, so nothing was changed. {exc}") from exc
        try:
            rename._refuse_if_running(folder, controller)
        except rename.RenameError as exc:
            raise LastNamesError(str(exc)) from exc
    done: list[rename.FileChange] = []
    try:
        for change in changes:
            now_there = lp.long_path(change.path).read_bytes() if lp.long_path(change.path).exists() else None
            if (now_there is None) != change.created or (now_there is not None and now_there != change.original):
                raise LastNamesError(f"{change.path.name} changed while the last names were being given.")
            done.append(change)
            lp.long_path(change.path.parent).mkdir(parents=True, exist_ok=True)
            rename._write_atomically(change.path, change.updated)
        for change in changes:
            if lp.long_path(change.path).read_bytes() != change.updated:
                raise LastNamesError(f"{change.path.name} did not read back as written.")
        if work.renames:
            check = reader.parse_family_save(lp.long_path(rename.save_path(folder, slot)).read_bytes())
            for m in family.members:
                if m.key in work.renames and check.villager(m.slot).name != work.renames[m.key]:
                    raise LastNamesError(f"The save does not hold {work.renames[m.key]}.")
    except (OSError, LastNamesError, rename.RenameError, reader.SaveFormatError) as exc:
        problems = rename._restore(done)
        where = f" A backup is in {backup.backup_folder}." if backup is not None else ""
        if problems:
            raise LastNamesError(f"Giving last names failed ({exc}) and these files could not be put back: "
                                 f"{'; '.join(problems)}.{where}") from exc
        raise LastNamesError(f"Giving last names failed ({exc}); every file was put back as it was.{where}") from exc
    return Result(folder, slot, work.renames, backup, [c.path for c in changes], work.notes)
