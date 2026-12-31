"""Give last names to everyone in the family tree: Repair Saves & Logs' retroactive addition of last names (the Virtual
Families 1 patcher's patcher/vf1_tree_last_names.py, on Virtual Families 2's files).

The owner (2026-12-04): "repair saves should retroactively give last names to everyone in the family tree". This is
the Virtual Villagers patcher's retroactive additions (its src/vv_log_additions.py; Check Saves & Logs lists what
older records lack, Repair Saves & Logs shows each kind ticked or unticked, then repairs), for the Last Names a family
member is given today (vf2_last_names, vf2lastnames_b200.dll), given now to everyone the family tree knows, alive or
dead, by the same rules:

    * a founder and a married-in spouse get a last name drawn from the list (POOL), as the game gives one when they
      arrive (Virtual Families 2 has no family name: the player name is the player's);
    * a child born into the family gets a parent's last name by the parents' own rules, else the family's rule (from
      the father by default), with each parent's new last name (birth_last_name);
    * an adopted child gets the family's last name (adopted_last_name: the couple's, else the founder's, else the
      head of the family's);
    * a name that already has a last name stays as it is (so does a short form whose whole name is not known);
    * a name longer than the 18 bytes a name keeps is kept as its short form in the save and whole in the Names file
      (vf2_names, as Rename Family keeps a long name); one that does not fit even so, someone whose looks are not
      known (only the log names them) or whose family the save does not record is left as they are and listed.

The draws are made with a generator seeded by the person, so Check Saves & Logs and Repair Saves & Logs offer the
same names every time. The renames go into the save (every villager record, the Family Tree, the parents' names),
the Children, Revive and Skin Tones files (re-keyed to the new save), the Family History log, the Family Tree Maker's
tree and edits files, the Names file and the Last Names file, so the logs keep matching the save. The game's previous
save (N+20) is left as it is, as the Last Names window leaves it (the game never loads it). Family Statistics is
written again by its DLL from the save and the log at the next save.

The Last Names window uses the same machinery for everyone the tree knows (the owner, 2026-12-07: "add a button to
automatically give a random last name to everyone in the house and previous generations (follows the set rules) and
retroactively give the entire family tree last names too", "use the VV chat's approach"): read_tree lists every
person, alive or dead, with their generation; autofill gives every box the player did not type the last name the
rules derive from the names in the boxes ("if i set one last name. everyone else's autofills"); random_last_names is
the Virtual Villagers patcher's Random last names (who: only those with none, or everyone; each person's own name or
one a family shares; a seed, the same names for the same seed); give_everyone writes the boxes' names through
plan_everyone, after a backup, with a "Renamed" record per person and one "Last names given" record whose How says
how they were chosen.

Repair Saves & Logs' answer "<the record's name> is right (give the name back)" (the owner's answer to Q59, 2026-12-14:
"carry out name answers like VV") uses the same machinery too: give_names gives living family members at home a whole
name through plan_everyone, after a backup, with a "Renamed" record per person (vf2_answered_questions.give_names_back);
give_names_in_logs gives anyone else (not a living family member at home) the name in the Family History log and, in
the save, as the parent's name in each living child's record at home and the father a mother at home is expecting by
(the owner's answer to Q59, "Match VV", and its follow-up).

Generations (generation_numbers): generation 1 is the family's founders (no recorded parents); a child is one more
than its parents -- when the two parents are of different generations, one more than the higher; someone who married
in takes their spouse's generation; an adopted child is one more than the couple that adopted them.
"""
from __future__ import annotations

import json
import random
import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import vf2_copy_slot as copy_slot
import vf2_family_history as family_history
import vf2_game_text as game_text
import vf2_genealogy as gen
import vf2_last_names as ln
import vf2_long_paths as lp
import vf2_names as names
import vf2_rename_family as rename
import vf2_revive as revive
import vf2_save_layout as layout
import vf2_save_reader as reader

KIND_ID = "tree_last_names"
LABEL = "Give last names to everyone in the family tree"
GENDER = {"Male": 0, "Female": 1}


class TreeNamesError(Exception):
    """Nothing can be planned; the message says why."""


@dataclass
class Suggestion:
    renamed: dict[tuple, str] = field(default_factory=dict)   # (whole name, head, body, sex word) -> new whole name
    lines: list[str] = field(default_factory=list)            # "Old -> New (why)", one per person renamed
    skipped: list[str] = field(default_factory=list)          # "Name: why", one per person left as they are
    kept: int = 0                                             # people who already have a last name


def _rng(*parts) -> random.Random:
    return random.Random(zlib.crc32(("tree|" + "|".join(repr(p) for p in parts)).encode("utf-8")))


def _key(p: gen.Person | None) -> tuple | None:
    if p is None or p.head is None or p.body is None or p.sex not in GENDER:
        return None
    return (p.name, p.head, p.body, p.sex)


def _fits_long(name: str) -> bool:
    return names.name_problem(name) is None


def suggest(folder: Path, slot: int, who: str = "missing", seed: int | None = None) -> Suggestion:
    """Who in the family tree has no last name, and the one each would get. Nothing is written. ``who``: "missing"
    (Repair Saves & Logs' default: a name that has a last name keeps it) or "everyone" (every name the rules can give
    one gets one again, replacing the one it has); ``seed`` salts every draw (None: the person alone, so Check and
    Repair offer the same names every time)."""
    if who not in RANDOM_WHO:
        raise ValueError(f"who must be one of {RANDOM_WHO}")
    folder = Path(folder)
    # with the relatives only the Family Tree Maker remembers (an earlier spouse the save no longer holds), read only
    village = gen.load_village(folder, slot=slot, remember=True, write_memory=False)
    record = ln.read_record(folder, slot)
    whole = record.whole
    people = {p.id: p for p in village.people.values() if not p.upcoming}
    used = set(record.used) | {ln.last_of(p.name, whole) for p in people.values()} - {""}
    out = Suggestion()
    new_name: dict[int, str] = {}
    why: dict[int, str] = {}
    busy: set[int] = set()
    founding = min(village.couples) if village.couples else None

    def resolve(pid: int | None) -> str | None:
        if pid is None or pid not in people:
            return None
        if pid not in new_name:
            if pid in busy:
                return people[pid].name
            busy.add(pid)
            try:
                new_name[pid], why[pid] = decide(people[pid])
            finally:
                busy.discard(pid)
        return new_name[pid]

    def last(pid: int | None) -> str:
        name = resolve(pid)
        return ln.last_of(name, whole) if name else ""

    def rule_for(p: gen.Person) -> str:
        fk, mk = _key(people.get(p.father)), _key(people.get(p.mother))
        fr = ln.own_rule(record, fk)
        mr = ln.own_rule(record, mk)
        return ln.decide(fr, mr, record.family_rule, _rng("coin", _key(p), *salt).random() < 0.5)

    salt = () if seed is None else (seed,)

    def decide(p: gen.Person) -> tuple[str, str]:
        key = _key(p)
        if p.name.endswith(names.MARK) or (who == "missing" and ln.last_of(p.name, whole)):
            return p.name, "kept"
        if key is None:
            return p.name, "their looks are not known (the save no longer holds them), so the logs cannot be matched"
        first = ln.split_name(p.name, whole)[0]
        rng = _rng("draw", key, *salt)
        if p.adopted:
            couple = p.father is not None or p.mother is not None
            heads = []
            for g in (founding, _seat_generation(p)):
                ids = village.couples.get(g) if g is not None else None
                if ids:
                    heads.append(last(ids[0]))
            got = ln.adopted_last_name(rule_for(p), last(p.father), last(p.mother), p.father is not None, couple,
                                       tuple(heads), first, used, rng)
            reason = "adopted: the family's last name"
        elif p.father is not None or p.mother is not None:
            rule = rule_for(p)
            got = ln.birth_last_name(rule, last(p.father), last(p.mother), p.father is not None, first, used, rng)
            reason = f"born into the family: {ln.OWN_RULES.get(rule, ln.RULES.get(rule, rule)).lower()}"
        elif p.how in ("Founder", "Married in") or p.arrived:
            got = ln.arrival_last_name(first, rng, used)
            reason = ("the founder" if p.how == "Founder" else "married in") + ": a last name from the list"
        else:
            return p.name, "the save does not record their family"
        if not got:
            return p.name, "no last name to give (the parent the rule names has none)"
        new = ln.with_last(p.name, got, whole)
        if new == p.name:                               # "everyone": the rules give the name they have
            return p.name, "kept"
        if not _fits_long(new):
            return p.name, f"{new} does not fit, even as a long name"
        return new, reason

    def _seat_generation(p: gen.Person) -> int | None:
        seat = re.fullmatch(r"g(\d+)\.c\d+", p.seat or "")
        return int(seat.group(1)) if seat else None

    order = sorted(people.values(), key=lambda q: q.order_key())
    for p in order:
        resolve(p.id)
    proposals: dict[tuple, set] = {}
    for p in order:
        if why.get(p.id) == "kept":
            out.kept += 1
        elif new_name.get(p.id, p.name) == p.name:
            out.skipped.append(f"{p.name}: {why.get(p.id, '')}")
        else:
            proposals.setdefault(_key(p), set()).add(new_name[p.id])
    clashes = {k for k, v in proposals.items() if len(v) > 1}
    for p in order:
        k = _key(p)
        if k not in proposals:
            continue
        if k in clashes:
            note = (f"{p.name}: two people of this name and look would get different last names, so they cannot be "
                    "told apart in the logs")
            if note not in out.skipped:
                out.skipped.append(note)
            continue
        if k not in out.renamed:
            out.renamed[k] = new_name[p.id]
            out.lines.append(f"{p.name} -> {new_name[p.id]} ({why[p.id]})")
    return out


# ---------------------------------------------------------------------------
# The files
# ---------------------------------------------------------------------------


def _i32(b, at: int) -> int:
    return struct.unpack_from("<i", b, at)[0]


def _text(b, at: int, width: int) -> str:
    return game_text.decode(bytes(b[at:at + width]).split(b"\0", 1)[0])


def _put(buf: bytearray, at: int, width: int, name: str) -> None:
    buf[at:at + width] = game_text.field_bytes(name, width)


def _bio_renames(buf: bytearray, data: bytes, bio: int, stored: dict, by_looks: dict, whole) -> None:
    """A villager bio (in the save or a Revive snapshot) with its own name, its parents' names and the father of the
    baby it expects renamed (PARENT_FIELDS, by name and looks: the Virtual Villagers patcher's plan_renames renames the
    father, mother and expecting fields alike, its src/vv_last_names.py:1499-1506; Codex on #764)."""
    key = (whole(_text(data, bio + 0x10, ln.FIELD)), _i32(data, bio + 0x2C), _i32(data, bio + 0x30),
           {0: "Male", 1: "Female"}.get(_i32(data, bio + 4)))
    if key in stored:
        _put(buf, bio + 0x10, ln.FIELD, stored[key])
    for at, width, head, body, _relation in PARENT_FIELDS:
        new = by_looks.get((whole(_text(data, bio + at, width)), _i32(data, bio + head), _i32(data, bio + body)))
        if new is not None:
            _put(buf, bio + at, width, new)


def renamed_save(data: bytes, stored: dict[tuple, str], whole) -> bytes:
    """The save with everyone of ``stored`` (key -> new stored name) renamed, matched against the save as it was read:
    every villager record of them (the dead's kept records too), their parents' names in every record, and every
    Family Tree record of them (name, sex, head and body all match)."""
    buf = bytearray(data)
    by_looks = {k[:3]: v for k, v in stored.items()}
    vbase = reader.gs_to_file(reader.GS_VILLAGERS)
    for s in range(reader.VILLAGER_SLOTS):
        _bio_renames(buf, data, vbase + s * reader.VILLAGER_RECORD_SIZE + 0x08, stored, by_looks, whole)
    for at in ln._peep_offsets():
        # a record the game marked absent (a spouse who died childless) keeps the name and looks, and the family is
        # read with it (vf2_genealogy's dead_spouse), so it is renamed too; only an empty record is skipped
        if not data[at]:
            continue
        key = (whole(_text(data, at, ln.FIELD)), _i32(data, at + 0x20), _i32(data, at + 0x24),
               {0: "Male", 1: "Female"}.get(_i32(data, at + 0x1C)))
        if key in stored:
            _put(buf, at, ln.FIELD, stored[key])
    return bytes(buf)


def renamed_children(data: bytes, stored: dict[tuple, str], whole) -> bytes:
    """A Children file with every renamed extra child (alive, dead or gone) renamed; its checksum made again."""
    side = gen.read_children_sidecar(data)
    if side is None:
        return data
    buf = bytearray(data)
    for i, c in enumerate(side.children):
        new = stored.get((whole(c.name), c.head, c.body, {0: "Male", 1: "Female"}.get(c.sex)))
        if new is not None:
            at = gen.KIDS_HEADER + i * gen.KIDS_ENTRY + 24
            buf[at:at + ln.KIDS_FIELD] = game_text.field_bytes(new, ln.KIDS_FIELD)
    if buf == bytearray(data):
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, gen.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


def renamed_revive(data: bytes, stored: dict[tuple, str], renamed: dict[tuple, str], whole) -> bytes:
    """A Revive file with each snapshot of a renamed person given the new name (stored, and whole), and the renamed
    parents' and heir's names in each snapshot and its villager record; its checksum made again."""
    if revive.read_file(data) is None:
        return data
    buf = bytearray(data)
    by_looks = {k[:3]: v for k, v in stored.items()}
    count = struct.unpack_from("<I", data, 48)[0]
    sexes = {0: "Male", 1: "Female"}
    for i in range(count):
        e = revive.HEADER + i * revive.ENTRY_SIZE
        key = (whole(_text(data, e + 84, 28)), _i32(data, e + 24), _i32(data, e + 28), sexes.get(_i32(data, e + 20)))
        if key in stored:
            _put(buf, e + 84, 28, stored[key])
            if bytes(data[e + 2300:e + 2301]) != b"\0" or renamed[key] != stored[key]:
                buf[e + 2300:e + 3500] = renamed[key].encode("utf-8")[:1199].ljust(1200, b"\0")
        heir = (whole(_text(data, e + 112, 28)), _i32(data, e + 76), _i32(data, e + 80), sexes.get(_i32(data, e + 72)))
        if heir in stored:
            _put(buf, e + 112, 28, stored[heir])
        for at, looks in ((140, 56), (168, 64)):
            new = by_looks.get((whole(_text(data, e + at, 28)), _i32(data, e + looks), _i32(data, e + looks + 4)))
            if new is not None:
                _put(buf, e + at, 28, new)
        if any(data[e + 320:e + 320 + reader.VILLAGER_RECORD_SIZE]):
            _bio_renames(buf, data, e + 320 + 0x08, stored, by_looks, whole)
    if buf == bytearray(data):
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, revive.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


def renamed_skin(data: bytes, stored: dict[tuple, str], whole) -> bytes:
    """A Skin Tones file with each renamed person's entry (gender, stored name, head and body) given the new stored
    name, so their tone stays theirs; its checksum made again."""
    import vf2_skin_tones as skin
    tones = skin.read_file(data)
    if tones is None:
        return data
    buf = bytearray(data)
    for k, e in enumerate(tones.entries):
        new = stored.get((whole(game_text.decode(bytes(e.name).split(b"\0", 1)[0])), e.head, e.body,
                          {0: "Male", 1: "Female"}.get(e.gender)))
        if new is not None:
            at = skin.HEADER + k * skin.ENTRY + 8
            buf[at:at + 26] = game_text.field_bytes(new, 26)
    if buf == bytearray(data):
        return data
    struct.pack_into("<Q", buf, len(buf) - 8, skin.fnv1a64(bytes(buf[:-8])))
    return bytes(buf)


def renamed_tree_members(text: str, renamed: dict[tuple, str], family: tuple[dict, dict] | None = None) -> str:
    """The tree file's memory (vf2_tree_memory: "members"."list") with each renamed member's name changed (name, sex,
    head and body all match). ``family`` (the save's vf2_tree_memory.family_id before and after the renames): a memory
    of that family is kept as the renamed family's, so the next opening does not start a fresh tree."""
    try:
        data = json.loads(text)
    except ValueError:
        return text
    members = data.get("members") if isinstance(data, dict) else None
    if not isinstance(members, dict) or not isinstance(members.get("list"), list):
        return text
    changed = False
    for m in members["list"]:
        if isinstance(m, dict):
            new = renamed.get((m.get("name"), m.get("head"), m.get("body"), m.get("sex")))
            if new is not None:
                m["name"] = new
                changed = True
    if family is not None and family[0] and members.get("family") == family[0] and family[1] != family[0]:
        members["family"] = family[1]
        changed = True
    return json.dumps(data, indent=1) if changed else text


def heir_records(data: bytes, whole) -> list[set[tuple]]:
    """Each heir's keys, one set per heir whose two Family Tree records differ: their entry among the children of the
    generation before and their parent-1 entry of the generation they head. The game writes the parent-1 entry with
    the look they have as a grown-up (a child's body is not an adult's: the owner's save, 2026-12-07, Katia's child
    entry has body 11, her parent-1 entry body 53), and vf2_genealogy reads the two as one person, named by the
    parent-1 entry. Renaming only the record whose look the key names left the other with the old name, so Repair
    Saves & Logs' check after the repair found the heir without a last name again and every file was put back."""
    try:
        records = reader.parse_family_save(data).family_tree.generations
    except (reader.SaveFormatError, ValueError, IndexError, struct.error):
        return []
    sexes = {0: "Male", 1: "Female"}
    out = []
    for before, rec in zip(records, records[1:]):
        p1, p2 = rec.parent1, rec.parent2
        shifted = p1.present and not p2.present and (p1.name, p1.gender, p1.head, p1.body, p1.slot) == (
            p2.name, p2.gender, p2.head, p2.body, p2.slot)
        idx = p1.heir_index
        if not p1.present or shifted or not 0 <= idx < len(before.children):
            continue
        child = before.children[idx]
        if not child.present or child.gender != p1.gender or p1.gender not in sexes:
            continue
        sex = sexes[p1.gender]
        a, b = whole(child.name), whole(p1.name)
        group = {(a, child.head, child.body, sex), (b, p1.head, p1.body, sex),
                 (b, child.head, child.body, sex), (a, p1.head, p1.body, sex)}
        if len(group) > 1:
            out.append(group)
    return out


@dataclass
class Plan:
    changes: list[rename.FileChange] = field(default_factory=list)
    entries: list[names.Entry] = field(default_factory=list)   # new Names file lines (a long name's whole name)
    record: ln.Record | None = None
    renamed: dict[tuple, str] = field(default_factory=dict)


def _tree_keys(folder: Path, slot: int) -> set[tuple]:
    """The key of everyone the slot's family tree knows (none when it cannot be read)."""
    try:
        return {row.key for row in read_tree(folder, slot).rows if row.key is not None}
    except (ln.LastNamesError, OSError, ValueError):
        return set()


def plan_everyone(folder: Path, slot: int, renamed: dict[tuple, str]) -> Plan:
    """Every file's new bytes for giving everyone of ``renamed`` (key -> new whole name) their last name. Nothing is
    written."""
    folder = Path(folder)
    renamed = dict(renamed)
    out = Plan(renamed=dict(renamed))
    if not renamed:
        return out
    book = names.Book(folder)
    save_file = rename.save_path(folder, slot)
    data = lp.long_path(save_file).read_bytes()
    # an heir's two Family Tree records are one person: renamed together, whichever look the key names
    groups = heir_records(data, lambda text: book.full(slot, text))
    canon: dict[tuple, tuple] = {}
    for group in groups:
        first = min(group, key=repr)
        for k in group:
            canon[k] = first
        hit = next((renamed[k] for k in sorted(group, key=repr) if k in renamed), None)
        if hit is not None:
            for k in group:
                renamed.setdefault(k, hit)
    out.renamed = dict(renamed)
    taken = book.taken()
    stored: dict[tuple, str] = {}
    for key, new in renamed.items():
        short = names.short_form(new, names.MEMBER_ROOM, taken)
        if short != new:
            taken[short] = new
            out.entries.append(names.Entry(short, names.MEMBER_ROOM, new))
        stored[key] = short

    def whole(text: str) -> str:
        return book.full(slot, text)
    updated = renamed_save(data, stored, whole)
    if updated != data:
        out.changes.append(rename.FileChange(save_file, data, updated))
    # Original Looks / Gender Presentation / Head Look files (vf2_looks_files) follow the renames: entries, founder key,
    # and the renamed dead's slot -1 entries (by their kept look); and the Sex Changes file's lines
    import vf2_looks_files
    departed = {key: vf2_looks_files.stored_bytes(short) for key, short in stored.items()}
    for path, before, after in vf2_looks_files.carry_renames(folder, slot, data, updated, departed, whole):
        out.changes.append(rename.FileChange(path, before, after))
    rekeyed = {path: (kind, before, after) for path, kind, before, after
               in copy_slot.sidecar_rekeys(folder, slot, [(data, updated)])}
    for kind in copy_slot.SIDECAR_FOLDERS:
        for number in (slot, slot + reader.PREVIOUS_SAVE_OFFSET):
            # where the router reads it (vf2_save_layout.place): a copy in the other place is left as it is, since
            # rewriting it too would write it last, and the router would then read that one
            for path in [layout.place(folder, kind, copy_slot.sidecar_name(number))]:
                if path in rekeyed:
                    _kind, before, after = rekeyed[path]
                elif number != slot:
                    # the previous save's own file: that save is left as it is, so its file is too (the game matches
                    # its entries by name)
                    continue
                else:
                    try:
                        before = after = lp.long_path(path).read_bytes()
                    except OSError:
                        continue
                if kind == "Children":
                    after = renamed_children(after, stored, whole)
                elif kind == "Revive":
                    after = renamed_revive(after, stored, renamed, whole)
                elif kind == "Skin Tones":
                    after = renamed_skin(after, stored, whole)
                if after != before:
                    out.changes.append(rename.FileChange(path, before, after))
    # the logs: by name and looks; by name alone only for a name nobody else the records know has
    known: dict[str, set] = {}
    for key in renamed:
        known.setdefault(key[0], set()).add(canon.get(key, key))
    try:
        for p in gen.load_village(folder, slot=slot).people.values():
            k = _key(p)
            known.setdefault(p.name, set()).add(canon.get(k, k) if k is not None else ("?", p.id))
    except gen.GenealogyError:
        pass
    plain = {key[0]: new for key, new in renamed.items() if len(known.get(key[0], set())) == 1}
    for path in family_history.files(folder, slot):
        raw = lp.long_path(path).read_bytes()
        text = family_history.log_text(raw)
        new_text = ln.renamed_log(text, renamed, plain)
        if new_text != text:
            out.changes.append(rename.FileChange(path, raw, family_history.log_bytes(new_text)))
    # the Family Tree Maker: its edits' keys and portrait words, and the tree file's memory of every member
    import vf2_family_tree as tree
    import vf2_tree_memory
    tree_renames = {key[:3]: new for key, new in renamed.items()}
    family = None
    if updated != data:
        try:
            family = (vf2_tree_memory.family_id(reader.parse_family_save(data)),
                      vf2_tree_memory.family_id(reader.parse_family_save(updated)))
        except (reader.SaveFormatError, ValueError, IndexError, struct.error):
            family = None
    for path in ln._tree_files(folder, slot):
        raw = lp.long_path(path).read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeError:
            continue
        new_text = renamed_tree_members(tree.renamed_keys(text, tree_renames), renamed, family)
        if new_text != text:
            out.changes.append(rename.FileChange(path, raw, new_text.encode("utf-8")))
    # the Last Names record: own rules follow the person; the new last names join the used ones
    record = ln.read_record(folder, slot)
    new_record = ln.Record(record.rule, dict(record.own), set(record.whole), set(record.used), list(record.other),
                           ln.carry_given(record.given, renamed, lambda: _tree_keys(folder, slot)))
    for key, new in renamed.items():
        if key in new_record.own:
            new_record.own[(new, *key[1:])] = new_record.own.pop(key)
    new_record.used |= {ln.last_of(new, record.whole) for new in renamed.values()} - {""}
    out.record = new_record
    return out


# ---------------------------------------------------------------------------
# The Last Names window: everyone the tree knows, by generation; autofill; Random last names; writing
# ---------------------------------------------------------------------------

MAX_GENERATION = 30                       # the window's By generation control: 1 to 30 (the owner, 2026-12-07)
RANDOM_WHO = ("missing", "everyone")
WINDOW_HOW = "Last Names window"
RANDOM_HOW = "Random last names"
GIVEN_KIND = "Last names given"
RULES_KIND = "Last name rules changed"


def random_seed() -> int:
    """A fresh seed for Random last names (Reroll)."""
    return random.SystemRandom().randrange(1, 1_000_000)


@dataclass
class Row:
    """One person the family tree knows, alive or dead, as the Last Names window lists them."""
    id: int
    key: tuple | None                 # (whole name, head, body, sex); None: their looks are not known
    name: str                         # the whole name
    sex: str
    alive: bool
    how: str                          # "founder", "married in", "born", "adopted", "unknown"
    father: int | None                # ids in Tree.by_id (None: none the tree knows)
    mother: int | None
    family: tuple = ()                # an adopted child: the founder's id, then the adopting generation's head's
    generation: int = 1
    age: str = ""                     # "34 years old", "died at 80 years old", "age unknown"
    years: int | None = None          # a living member's age, for the Renamed record
    last: str = ""                    # the last name they have now
    problem: str | None = None        # why they cannot be given a last name (listed, never skipped silently)
    member: ln.Member | None = None   # a living family member at home (their own rule; the 18 bytes a name keeps)

    @property
    def stored(self) -> str:
        return self.member.stored if self.member is not None else self.name

    @property
    def label(self) -> str:
        return f"{self.name} ({self.sex or 'sex unknown'}, {self.age}), generation {self.generation}, {self.how}"


@dataclass
class Tree:
    folder: Path
    slot: int
    rows: list[Row]                               # oldest generation first, in the family's order
    record: ln.Record
    family: ln.Family | None                      # the living members at home (vf2_last_names.read_family)
    earlier: dict[int, list[str]] = field(default_factory=dict)   # a living person -> an earlier record's last names

    @property
    def by_id(self) -> dict[int, Row]:
        return {r.id: r for r in self.rows}

    def generations(self) -> list[int]:
        return sorted({r.generation for r in self.rows if r.generation <= MAX_GENERATION})


def _seat_gen(p: gen.Person) -> int | None:
    seat = re.fullmatch(r"g(\d+)\.c\d+", p.seat or "")
    return int(seat.group(1)) if seat else None


def generation_numbers(people: dict[int, gen.Person], couples: dict) -> dict[int, int]:
    """Each person's generation: 1 for the founders (no recorded parents); a child one more than its parents (the
    higher parent's when the two differ); someone who married in their spouse's; an adopted child one more than the
    couple that adopted them. Anyone the records do not place keeps the Family Tree's own generation."""
    partners: dict[int, list[int]] = {}
    for ids in couples.values():
        for a in ids:
            partners.setdefault(a, []).extend(b for b in ids if b != a and b in people)
    for p in people.values():
        if p.partner is not None and p.partner in people:
            partners.setdefault(p.id, []).insert(0, p.partner)
        if p.father in people and p.mother in people:
            partners.setdefault(p.father, []).append(p.mother)
            partners.setdefault(p.mother, []).append(p.father)
    children: dict[int, list[int]] = {}
    for p in people.values():
        for parent in (p.father, p.mother):
            if parent in people:
                children.setdefault(parent, []).append(p.id)

    def parents_of(p: gen.Person) -> list[int]:
        ids = [x for x in (p.father, p.mother) if x in people]
        if not ids and p.adopted:
            ids = [x for x in (couples.get(_seat_gen(p)) or []) if x in people and x != p.id]
        return ids

    def married_in(p: gen.Person) -> bool:
        return p.how != "Founder" and (p.how == "Married in" or (p.arrived and not p.adopted))

    out: dict[int, int] = {}
    for _round in range(len(people) + 2):
        changed = False
        for p in people.values():
            got = None
            ups = parents_of(p)
            if ups:
                known = [out[x] for x in ups if x in out]
                got = max(known) + 1 if known else None
            elif married_in(p):
                known = [out[x] for x in partners.get(p.id, []) if x in out]
                if known:
                    got = known[0]
                else:
                    kids = [out[x] for x in children.get(p.id, []) if x in out]
                    got = min(kids) - 1 if kids else None
            elif p.how == "Founder" or not p.adopted:
                got = 1 if p.how == "Founder" else None
                if got is None:
                    kids = [out[x] for x in children.get(p.id, []) if x in out]
                    spouse = [out[x] for x in partners.get(p.id, []) if x in out]
                    got = spouse[0] if spouse else (min(kids) - 1 if kids else None)
            if got is not None and out.get(p.id) != max(1, got):
                out[p.id] = max(1, got)
                changed = True
        if not changed:
            break
    for p in people.values():
        out.setdefault(p.id, max(1, p.generation or 1))
    return out


def read_tree(folder: Path, slot: int) -> Tree:
    """Everyone the family tree knows (alive or dead, with the relatives only the Family Tree Maker remembers), with
    their generation, their last name now and why any of them cannot be given one. Only read."""
    folder = Path(folder)
    village = gen.load_village(folder, slot=slot, remember=True, write_memory=False)
    record = ln.read_record(folder, slot)
    whole = record.whole
    try:
        family = ln.read_family(folder, slot)
    except ln.LastNamesError:
        family = None
    at_home = {m.key: m for m in family.members} if family is not None else {}
    people = {p.id: p for p in village.people.values() if not p.upcoming}
    numbers = generation_numbers(people, village.couples)
    founding = min(village.couples) if village.couples else None
    rows = []
    for p in sorted(people.values(), key=lambda q: (numbers[q.id], q.order_key())):
        key = _key(p)
        if p.adopted:
            how = "adopted"
        elif p.father is not None or p.mother is not None:
            how = "born"
        elif p.how == "Founder":
            how = "founder"
        elif p.how == "Married in" or p.arrived:
            how = "married in"
        else:
            how = "unknown"
        member = at_home.get(key) if (key is not None and p.alive and not p.gone) else None
        problem = None
        if key is None:
            problem = "their looks are not known (the save no longer holds them), so the logs cannot be matched"
        elif p.name.endswith(names.MARK):
            problem = "only a short form of their name is known, so no last name can be added"
        elif member is not None and member.stored != member.name:
            problem = f"{member.name} is kept in the save as a short form, so no last name fits"
        family_ids: tuple = ()
        if how == "adopted":
            family_ids = tuple(ids[0] for g in (founding, _seat_gen(p))
                               for ids in [village.couples.get(g) if g is not None else None]
                               if ids and ids[0] in people and ids[0] != p.id)
        rows.append(Row(p.id, key, p.name, p.sex or "", bool(p.alive and not p.gone), how,
                        p.father if p.father in people else None, p.mother if p.mother in people else None,
                        family_ids, numbers[p.id], p.age_text(), member.age_years if member is not None else None,
                        "" if p.name.endswith(names.MARK) else ln.last_of(p.name, whole), problem, member))
    tree = Tree(folder, slot, rows, record, family)
    tree.earlier = earlier_record_names(tree)
    return tree


def earlier_record_names(tree: Tree) -> dict[int, list[str]]:
    """A living person with no last name -> the last names an earlier record (a dead person's of the same first name,
    head and body) gives them: the contradiction rule (the player is asked, never overridden)."""
    whole = tree.record.whole
    recorded: dict[tuple, set[str]] = {}
    for r in tree.rows:
        if not r.alive and r.last and r.key is not None:
            recorded.setdefault((ln.split_name(r.name, whole)[0], r.key[1], r.key[2]), set()).add(r.last)
    out = {}
    for r in tree.rows:
        if r.alive and not r.last and r.key is not None:
            found = sorted(recorded.get((ln.split_name(r.name, whole)[0], r.key[1], r.key[2]), ()))
            if found:
                out[r.id] = found
    return out


def last_problem(row: Row, last: str, whole: set[str] | frozenset) -> str | None:
    """Why ``row`` cannot be given ``last`` ("" removes it), or None. A living member at home keeps the 18 bytes a
    name keeps (the game's own boxes); anyone else may have a long name (kept whole in the Names file)."""
    if row.problem:
        return row.problem
    if not last:
        return None
    problem = ln.usable_last_name(last)
    if problem:
        return problem
    new = ln.with_last(row.name, last, whole)
    if row.member is not None:
        if not ln.fits(row.name, last, whole):
            return f"{new} is longer than the {ln.ROOM} bytes a name keeps."
    elif not _fits_long(new):
        return f"{new} does not fit, even as a long name."
    return None


def _rule_for(tree_by_id: dict[int, Row], row: Row, record: ln.Record) -> str:
    father, mother = tree_by_id.get(row.father), tree_by_id.get(row.mother)
    fr = ln.own_rule(record, father.key) if father is not None else None
    mr = ln.own_rule(record, mother.key) if mother is not None else None
    return ln.decide(fr, mr, record.family_rule, _rng("coin", row.key, row.id).random() < 0.5)


def _from_parents(rule: str, dad: str, mum: str, father_known: bool, keep: str, row: Row) -> str | None:
    """The last name ``rule`` gives from the parents' names (birth_last_name's own rules), or None when the rule does
    not take it from the parents (Random from the list, Random from the names the family has used)."""
    if rule == "father":
        return dad if father_known else mum
    if rule == "mother":
        return mum
    if rule == "random":
        if father_known and dad and mum:
            if keep and keep in (dad, mum):
                return keep
            return dad if _rng("50:50", row.key, row.id).random() < 0.5 else mum
        return (dad if father_known else "") or mum
    return None


def derived(tree_by_id: dict[int, Row], row: Row, values: dict[int, str], record: ln.Record) -> str | None:
    """The last name the rules give ``row`` from the names in ``values`` (their parents', or an adopted child's
    family's), or None when the rules do not take it from them (a founder, a spouse, a "random from the list" rule)."""
    if row.how not in ("born", "adopted"):
        return None
    keep = values.get(row.id, row.last)
    got = None
    if row.father is not None or row.mother is not None:
        got = _from_parents(_rule_for(tree_by_id, row, record), values.get(row.father, ""),
                            values.get(row.mother, ""), row.father is not None, keep, row)
    if row.how == "adopted" and not got:
        heads = [values.get(h, "") for h in row.family]
        got = next((n for n in heads if n), got)
    return got


def in_the_family(row: Row) -> bool:
    """A child whose parents are recorded: the rules give their last name. A founder, a married-in spouse and anyone
    whose family is not recorded bring their own."""
    return row.how in ("born", "adopted") and (row.father is not None or row.mother is not None)


def with_siblings(tree: Tree, values: dict[int, str], fixed) -> dict[int, str]:
    """id -> last name for the brothers and sisters (the same two parents) of the people ``fixed``, whose last name the
    player gave, except those in ``fixed`` themselves: a couple's children share the name the player gives one of them
    (the Virtual Villagers patcher's with_siblings; the first one's, where the player gave two)."""
    fixed = set(fixed)
    named: dict[tuple, str] = {}
    for row in tree.rows:
        if row.id in fixed and in_the_family(row) and values.get(row.id):
            named.setdefault((row.father, row.mother), values[row.id])
    return {row.id: named[row.father, row.mother] for row in tree.rows
            if row.id not in fixed and in_the_family(row) and (row.father, row.mother) in named
            and last_problem(row, named[row.father, row.mother], tree.record.whole) is None}


def autofill(tree: Tree, base: dict[int, str], typed: dict[int, str], record: ln.Record, given=frozenset(),
             held=frozenset()) -> dict[int, str]:
    """Every box's last name, living and dead, oldest generation first (the Virtual Villagers patcher's by_rule: a box
    set, or a rule changed, and everyone the player did not name follows). A box the player typed (``typed``) is as
    typed. Any other child's comes from their parents' NEW names by the rules, so every generation is connected to the
    one before; their name in ``base`` (the names before this) stays when the rules allow it or decide nothing,
    and is removed when the rules give none (or one too long for them). ``given``: names the player gave earlier, kept, except when an
    ancestor's box was typed and their parents' name changed. ``held``: rows left as they are until a parent's changes."""
    by_id = tree.by_id
    whole = record.whole
    start = {**{row.id: row.last for row in tree.rows}, **base}
    earlier = with_siblings(tree, start, given)
    kin = with_siblings(tree, {**start, **typed}, typed)
    follow: set[int] = set()                                        # a typed box's descendants
    values: dict[int, str] = {}
    for row in tree.rows:                               # oldest generation first: the parents before the children
        if row.id in typed:
            values[row.id] = typed[row.id]
            continue
        value = values[row.id] = start[row.id]
        if row.problem:
            continue
        sources = [x for x in (row.father, row.mother) if x in by_id]
        if row.how == "adopted":
            sources += [x for x in row.family if x in by_id]
        if any(x in follow or (x in typed and typed[x] != start[x]) for x in sources):
            follow.add(row.id)
        changed = any(values.get(x, start[x]) != start[x] for x in sources)
        if (row.id in given and not (changed and row.id in follow)) or (row.id in held and not changed):
            continue
        want = expected(by_id, row, values, record)
        got = None
        if want is not None and row.id in kin:
            got = kin[row.id]
        elif changed:
            got = derived(by_id, row, values, record)
            if got and want is not None and last_problem(row, got, whole) is not None:
                got = next((n for n in want.names if n), "")            # too long for them: what else the rules allow
        elif want is not None and value not in want.names and (not value or value != earlier.get(row.id)):
            names = [n for n in (earlier.get(row.id),) if n] or [n for n in want.names if n] or [""]
            got = names[0] if len(names) == 1 else _rng("coin", row.key, row.id).choice(names)
        if got is not None and last_problem(row, got, whole) is None:
            values[row.id] = got
    return values


def by_the_rules(tree: Tree, base: dict[int, str], typed: dict[int, str], record: ln.Record) -> dict[int, str]:
    """Suggest by the rules: every box's last name for the whole family tree, living and dead. A box typed in this visit
    is kept; a founder or spouse keeps the name they have, or gets one from the list; every child follows their
    parents, generation after generation, whatever name they were given earlier."""
    start = {**{row.id: row.last for row in tree.rows}, **base}
    living = ln.proposed(tree.family, record) if tree.family is not None else {}
    for row in tree.rows:
        if row.id in typed:
            start[row.id] = typed[row.id]
        elif not start[row.id] and row.member is not None and not row.problem and not in_the_family(row):
            start[row.id] = living.get(row.key) or ""
    drawn, _unfit = random_last_names(tree, 0, "missing", True, start, record, set(typed))
    return autofill(tree, {**start, **drawn}, typed, record)
    by_id = tree.by_id
    whole = record.whole
    values: dict[int, str] = {}
    for row in tree.rows:                               # oldest generation first: the parents before the children
        if row.id in typed:
            values[row.id] = typed[row.id]
            continue
        value = base.get(row.id, row.last)
        if not row.problem:
            sources = [x for x in (row.father, row.mother) if x in by_id]
            if row.how == "adopted":
                sources += [x for x in row.family if x in by_id]
            if any(values.get(x, base.get(x, by_id[x].last)) != base.get(x, by_id[x].last) for x in sources):
                got = derived(by_id, row, values, record)
                if got is not None and last_problem(row, got, whole) is None:
                    value = got
        values[row.id] = value
    return values


# The last names the rules give: the Virtual Villagers patcher's wrong last names (its expected_last_names,
# wrong_last_name, wrong_last_name_mark), read by the window's marks, its Fix wrong last names and Check Saves & Logs.

@dataclass(frozen=True)
class Expected:
    """The last names the rules allow a child: ``names`` ("" none; two under 50:50, or when the parents' own rules
    disagree), and the parent's own rule that decided it ("" the family's rule)."""
    names: tuple[str, ...]
    own_rule: str = ""

    def words(self) -> str:
        return " or ".join(n or "none" for n in self.names)

    def mark(self) -> str:
        """The window's mark beside a wrong last name."""
        if self.own_rule:
            return f"should be {self.words()}: a parent's own rule, {ln.OWN_RULES[self.own_rule]}, applies"
        return f"the rule gives {self.words()}"


def expected(tree_by_id: dict[int, Row], row: Row, values: dict[int, str], record: ln.Record) -> Expected | None:
    """What the rules give ``row`` from the last names of their parents in ``values``. None when they decide nothing: a
    founder, a spouse, an adopted child whose couple is not recorded, a rule that draws a name at random, or someone
    who cannot be renamed. A name that does not fit is never given: "" (none) then."""
    father, mother = tree_by_id.get(row.father), tree_by_id.get(row.mother)
    if row.problem or row.how not in ("born", "adopted") or (father is None and mother is None):
        return None
    dad = values.get(father.id, father.last) if father is not None else ""
    mum = values.get(mother.id, mother.last) if mother is not None else ""
    fr = ln.own_rule(record, father.key) if father is not None else None
    mr = ln.own_rule(record, mother.key) if mother is not None else None
    rules = (fr, mr) if fr and mr and fr != mr else (ln.decide(fr, mr, record.family_rule, True),)
    found: list[str] = []
    for rule in rules:
        if rule == "father":
            found.append(dad if father is not None else mum)
        elif rule == "mother":
            found.append(mum)                                  # never the father's, as at a birth (birth_last_name)
        elif rule == "random":
            found += [n for n in (dad, mum) if n] or [""]
        else:
            return None                                       # drawn at random: any last name can be right
    if row.how == "adopted":
        family = next((n for n in (values.get(h, "") for h in row.family) if n), "")
        found = [n or family for n in found]
    names = tuple(dict.fromkeys(n if not n or last_problem(row, n, record.whole) is None else "" for n in found))
    return Expected(names, next((r for r in (fr, mr) if r and r != record.family_rule), ""))


def wrong_last_names(tree: Tree, values: dict[int, str], record: ln.Record,
                     mine=frozenset()) -> dict[int, tuple[str, Expected]]:
    """id -> (the last name the rules give, what they allow) for everyone whose last name in ``values`` is another,
    oldest generation first: a child is measured against its parents' names once those are put right, so putting every
    one of these right leaves none. ``mine``: people whose last name the player gave, never wrong."""
    by_id = tree.by_id
    right = dict(values)
    kin = with_siblings(tree, right, mine)
    out: dict[int, tuple[str, Expected]] = {}
    for row in tree.rows:
        if row.id in mine:
            continue
        want = expected(by_id, row, right, record)
        also = kin.get(row.id)                      # a brother's or sister's the player gave is right as well
        have = right.get(row.id, row.last)
        if want is None or have in want.names or (also and have == also):
            continue
        if also:
            want = Expected((also,))
        pick = want.names[0] if len(want.names) == 1 else _rng("coin", row.key, row.id).choice(want.names)
        out[row.id] = (pick, want)
        right[row.id] = pick
    return out


def given_people(tree: Tree) -> set[int]:
    """The ids whose last name the player gave (the record's "given" lines)."""
    given = ln.given_of(tree.record, (row.key for row in tree.rows if row.key is not None))
    return {row.id for row in tree.rows if row.key in given}


def check_wrong(folder: Path, slot: int) -> list[tuple[str, Expected]]:
    """Check Saves & Logs: (whole name, what the rules allow) of everyone whose last name is not the one the rules give.
    Nothing without a Last Names file: that family does not use last names."""
    if not lp.long_path(ln.kept_path(Path(folder), slot)).is_file():
        return []
    tree = read_tree(folder, slot)
    skip = given_people(tree)
    if tree.record.rule is None:                    # no rule kept yet: only names that carry a last name are checked
        skip |= {row.id for row in tree.rows if not row.last}
    by_id = tree.by_id
    values = {row.id: row.last for row in tree.rows}
    return [(by_id[i].name, want) for i, (_right, want) in wrong_last_names(tree, values, tree.record, skip).items()]


def guessed_last_name(tree: Tree, row: Row, whole: set[str] | frozenset = frozenset()) -> str:
    """The second word of a name when it may be part of the first name ("Mary Ann"), "" when it is surely a last name
    (one of the list, or one somebody else carries): the window then asks with a tick."""
    if row.problem:
        return ""
    last = ln.last_of(row.name)
    if not last:
        return ""
    if last != ln.last_of(row.name, whole):
        return last                                           # one first name now: still offered, to tick it again
    if last in ln.pool() or any(q is not row and ln.last_of(q.name, whole) == last for q in tree.rows):
        return ""
    return last


def base_of(name: str) -> str:
    """The name's words without a numeral after them: how a "whole" line keeps a name that is one first name."""
    words = name.split(" ")
    while len(words) > 1 and ln.NUMERAL.match(words[-1]):
        words.pop()
    return " ".join(words)


# The Last Names window's Sort by (the Virtual Villagers patcher's): the rows move, nothing else changes.
SORTS = {
    "tree": "As in the family tree",
    "name": "Alphabetical (first name, then last name)",
    "arrived": "Arrived at top",
    "age": "Age (oldest to youngest)",
}
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _name_key(name: str) -> tuple:
    """First name, then the rest, then a Roman numeral by its value ("Ann II" before "Ann IX")."""
    words = base_of(name).split(" ")
    values = [_ROMAN[c] for word in name.split(" ")[len(words):] for c in word]
    number = sum(-v if v < max(values[n + 1:], default=0) else v for n, v in enumerate(values))
    folded = [word.casefold() for word in words]
    return folded[0], folded[1:], number, name


def sorted_rows(rows: list[Row], sort: str) -> list[Row]:
    """The rows in the order ``sort`` (a key of SORTS) shows them; ties keep the family tree's order. Arrived: founders,
    spouses and adopted children first. Age: the oldest first (the age they died at, for the dead), unknown last."""
    if sort == "name":
        return sorted(rows, key=lambda r: _name_key(r.name))
    if sort == "arrived":
        return sorted(rows, key=lambda r: r.how not in ("founder", "married in", "adopted"))
    if sort == "age":
        def years(r: Row) -> int | None:
            found = re.search(r"\d+", r.age or "")
            return r.years if r.years is not None else int(found.group()) if found else None
        return sorted(rows, key=lambda r: (years(r) is None, -(years(r) or 0), _name_key(r.name)))
    return list(rows)


def random_last_names(tree: Tree, seed: int, who: str = "missing", families: bool = True,
                      current: dict[int, str] | None = None, record: ln.Record | None = None,
                      keep: set[int] | frozenset = frozenset()) -> tuple[dict[int, str], list[int]]:
    """(the new last names, the people none fits): the Virtual Villagers patcher's Random last names for everyone the
    tree knows -- "missing": only those with no last name now (``current``: id -> the name in their box); "everyone":
    all of them. ``keep`` (the boxes the player typed) and anyone who cannot be renamed are left alone. ``families``:
    a family shares one random name -- a founder, a married-in spouse and anyone whose family is not recorded draws
    one, a child takes a parent's by the parents' own rules, else the family's (with the parents' NEW names), an
    adopted child the family's (adopted_last_name); otherwise everyone draws their own. Names come from the list
    (POOL), preferring one that fits the 18 bytes a name keeps and one nobody else has. The same seed gives the same
    names; people who share a name and looks get the same one."""
    if who not in RANDOM_WHO:
        raise ValueError(f"who must be one of {RANDOM_WHO}")
    record = record or tree.record
    whole = record.whole
    by_id = tree.by_id
    now = {r.id: (current[r.id] if current is not None and r.id in current else r.last) for r in tree.rows}
    eligible = {r.id for r in tree.rows if not r.problem and r.id not in keep and (who == "everyone" or not now[r.id])}
    used = {now[i] for i in now if i not in eligible} - {""}
    out: dict[int, str] = {}
    by_key: dict[tuple, str] = {}

    def draw(r: Row) -> str:
        fits = [n for n in ln.pool() if last_problem(r, n, whole) is None]
        options = [n for n in fits if ln.fits(r.name, n, whole)] or fits
        if not options:
            return ""
        options = [n for n in options if n != now[r.id]] or options
        return _rng("random", seed, r.key).choice([n for n in options if n not in used] or options)

    def resolve(rid: int | None, seen: frozenset = frozenset()) -> str:
        if rid is None or rid not in by_id:
            return ""
        r = by_id[rid]
        if rid not in eligible:
            return now[rid]
        if rid in out:
            return out[rid]
        if r.key in by_key:
            out[rid] = by_key[r.key]
            return out[rid]
        last = ""
        if families and rid not in seen and r.how in ("born", "adopted"):
            seen = seen | {rid}
            got = None
            if r.father is not None or r.mother is not None:
                rule = _rule_for(by_id, r, record)
                got = _from_parents(rule, resolve(r.father, seen), resolve(r.mother, seen), r.father is not None,
                                    "", r)
                if got is None and rule == ln.USED_NAMES:
                    pick = sorted(n for n in used if last_problem(r, n, whole) is None)
                    got = _rng("used", seed, r.key).choice(pick) if pick else None
            if r.how == "adopted" and not got:
                got = next((n for n in (resolve(h, seen) for h in r.family) if n), got)
            if got and last_problem(r, got, whole) is None:
                last = got
        last = last or draw(r)
        if last:
            used.add(last)
            by_key[r.key] = last
        out[rid] = last
        return last

    for r in tree.rows:
        if r.id in eligible:
            resolve(r.id)
    changed = {rid: out[rid] for rid in sorted(eligible, key=list(by_id).index) if out.get(rid) and out[rid] != now[rid]}
    unfit = [r.id for r in tree.rows if r.id in eligible and not out.get(r.id)]
    return changed, unfit


def given_record(renamed: list[tuple[str, str]], how: str) -> tuple[str, list[tuple[str, object]]]:
    """The "Last names given" Family History record: how many, each "Old -> New", and How they were chosen."""
    return (GIVEN_KIND, [("People", len(renamed))] + [("Renamed", f"{old} -> {new}") for old, new in renamed]
            + [("How", how)])


def give_everyone(folder: Path, slot: int, chosen: dict[tuple, str], record: ln.Record, how: str = WINDOW_HOW,
                  processes=None, now=None) -> ln.Result:
    """Keep ``record`` (the rules) for ``slot`` and give each person of ``chosen`` (key -> last name, "" none) in the
    family tree, alive or dead, that last name: in the save, every data file, the Family History log, the Family Tree
    Maker's files, the Names file and the Last Names file (plan_everyone). Refused (LastNamesError, nothing changed)
    while the game runs, or when any chosen name cannot be given (each one is listed); otherwise the save folder is
    backed up first when a name changes, every file is replaced atomically and read back, and any failure puts every
    changed file back. The Family History log gets a "Renamed" record per person and one "Last names given" record."""
    from datetime import datetime
    import vf2_save_backup as save_backup
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise ln.LastNamesError(str(exc).replace("the old name back", "the old names back")) from exc
    try:
        tree = read_tree(folder, slot)
    except gen.GenealogyError as exc:
        raise ln.LastNamesError(str(exc)) from exc
    whole = record.whole
    rows = {}
    for row in tree.rows:
        if row.key is not None:
            rows.setdefault(row.key, row)
    renamed: dict[tuple, str] = {}
    problems = []
    for key, last in chosen.items():
        row = rows.get(key)
        if row is None:
            problems.append(f"{key[0]}: not in the family tree")
            continue
        problem = last_problem(row, last, whole)
        if problem:
            problems.append(f"{row.name}: {problem}")
            continue
        new = ln.with_last(row.name, last, whole)
        if new != row.name:
            renamed[key] = new
    if problems:
        raise ln.LastNamesError("These people cannot be given the last name chosen, so nothing was changed:\n"
                                + "\n".join(problems))
    members = tree.family.members if tree.family is not None else []
    short = {m.key for m in members if m.stored != m.name}
    for key in record.own:
        if key in short:
            raise ln.LastNamesError(f"{key[0]} is kept in the save as a short form (a long name), so the game cannot "
                                    "tell them at a birth: they cannot have a rule of their own.")
        if key in ln.indistinguishable(members):
            raise ln.LastNamesError(f"Two family members are called {key[0]} and look the same, so neither can have "
                                    "a rule of their own.")
    work = plan_everyone(folder, slot, renamed)
    changes = list(work.changes)
    if work.entries:
        changes.append(_names_change(folder, slot, work.entries))
    # the record: the window's rules; own rules follow the renamed; every last name used joins the used ones
    new_record = ln.Record(record.rule, dict(record.own), set(record.whole), set(record.used), list(record.other),
                           ln.carry_given(record.given, renamed, lambda: set(rows)))
    for key, new in renamed.items():
        if key in new_record.own:
            new_record.own[(new, *key[1:])] = new_record.own.pop(key)
    new_record.used |= {ln.last_of(new, whole) for new in renamed.values()} - {""}
    new_record.used |= {ln.last_of(m.name, whole) for m in members} - {""}
    # the Family History log: a Renamed record per person, then the Last names given record
    order = [row for row in tree.rows if row.key in renamed]
    seen: set = set()
    fields = []
    for row in order:
        if row.key not in seen:
            seen.add(row.key)
            fields.append((row.name, renamed[row.key], row.years, row.sex, row.key[1], row.key[2]))
    if fields:
        records = ln.renamed_records(folder, slot, fields, how)
        records.append(given_record([(f[0], f[1]) for f in fields], how))
        planned = {c.path: c.updated for c in changes}
        add = family_history.appended_records(folder, slot, records, when, planned)
        if add is not None:
            path, before, after = add
            changes = [c for c in changes if c.path != path] + [rename.FileChange(path, before, after)]
    # the names now read as one first name, or no longer (the window's "is a last name" ticks), are logged too
    before = ln.read_record(folder, slot).whole
    ticks = ([("One first name", name) for name in sorted(whole - before)]
             + [("A first and a last name", name) for name in sorted(before - whole)])
    if ticks:
        planned = {c.path: c.updated for c in changes}
        add = family_history.appended_records(folder, slot, [(RULES_KIND, ticks + [("How", WINDOW_HOW)])], when, planned)
        if add is not None:
            path, earlier, after = add
            changes = [c for c in changes if c.path != path] + [rename.FileChange(path, earlier, after)]
    record_change = ln.write_record(folder, slot, new_record)
    if record_change.updated != record_change.original or record_change.created:
        changes.append(record_change)
    if not changes:
        raise ln.NothingToDo("Everyone already has the last name chosen, and the rules are already kept.")
    backup = _write_all(folder, slot, controller, when, renamed, changes, members)
    return ln.Result(folder, slot, renamed, backup, [c.path for c in changes], work_notes(tree, renamed))


def _names_change(folder: Path, slot: int, entries: list[names.Entry]) -> rename.FileChange:
    """The Names file's change for plan_everyone's new lines (a long name's whole name): its entries merged in, the
    file made when it is not there. Nothing is written here."""
    path = names.names_path(folder, slot)
    try:
        before = lp.long_path(path).read_bytes()
    except FileNotFoundError:
        before = None
    old = names.parse(before) if before is not None else []
    return rename.FileChange(path, before or b"", names.render(names.merged(old, entries)), created=before is None)


def _write_all(folder: Path, slot: int, controller, when, renamed: dict[tuple, str], changes: list[rename.FileChange],
               members: list, doing: str = "giving last names",
               during: str = "the last names were being given", backup=None):
    """Write ``changes`` (give_everyone, give_names): when anyone is renamed, the save folder backed up first
    (ln.BACKUP_LABEL) and the game checked again; every file compared with what was planned from, replaced atomically
    and read back; the save checked to hold each renamed member's new name; any failure puts every changed file back
    (LastNamesError). ``doing`` / ``during`` word the errors. ``backup``: the backup Repair Saves & Logs made first
    ("Before Repair", a vf2_save_backup.BackupResult), used as this one and no other made: one backup per Repair, as
    the Virtual Villagers patcher's. Returns the backup (None: nobody renamed)."""
    import vf2_save_backup as save_backup
    if not renamed:
        backup = None
    elif backup is None:
        try:
            backup = save_backup.copy_save_folder(folder, when, suffix=ln.BACKUP_LABEL)
        except save_backup.BackupError as exc:
            raise ln.LastNamesError(f"The backup before {doing} failed, so nothing was changed. {exc}") from exc
    if renamed:
        try:
            rename._refuse_if_running(folder, controller)
        except rename.RenameError as exc:
            raise ln.LastNamesError(str(exc)) from exc
    done: list[rename.FileChange] = []
    try:
        for change in changes:
            now_there = lp.long_path(change.path).read_bytes() if lp.long_path(change.path).exists() else None
            if (now_there is None) != change.created or (now_there is not None and now_there != change.original):
                raise ln.LastNamesError(f"{change.path.name} changed while {during}.")
            done.append(change)
            lp.long_path(change.path.parent).mkdir(parents=True, exist_ok=True)
            rename._write_atomically(change.path, change.updated)
        for change in changes:
            if lp.long_path(change.path).read_bytes() != change.updated:
                raise ln.LastNamesError(f"{change.path.name} did not read back as written.")
        if renamed and members:
            check = reader.parse_family_save(lp.long_path(rename.save_path(folder, slot)).read_bytes())
            for m in members:
                new = renamed.get(m.key)
                if new is not None and ln.size(new) <= ln.ROOM and check.villager(m.slot).name != new:
                    raise ln.LastNamesError(f"The save does not hold {new}.")
    except (OSError, ln.LastNamesError, rename.RenameError, reader.SaveFormatError) as exc:
        problems = rename._restore(done)
        where = f" A backup is in {backup.backup_folder}." if backup is not None else ""
        if problems:
            raise ln.LastNamesError(f"{doing.capitalize()} failed ({exc}) and these files could not be put back: "
                                    f"{'; '.join(problems)}.{where}") from exc
        raise ln.LastNamesError(f"{doing.capitalize()} failed ({exc}); every file was put back as it "
                                f"was.{where}") from exc
    return backup


# The records a rename of someone who is not a living family member at home never changes: the Virtual Villagers
# patcher's plan_renames with dead=False skips "Death", "Disappeared" and "Epitaph" (its src/vv_last_names.py
# _plan_logs); the Virtual Families 2 log's own are Death and Left Home.
LOGS_ONLY_SKIP = ("Death", "Left Home")


# The names of others in a villager bio (docs/vf2-save-format.md, CVillagerBio): (name, its bytes, head, body, what it
# is): a child's parents (char[25], head and body at +0x68 / +0x70), and the father of the baby a mother expects, as
# copied at conception (char[24] at +0x7C, body +0x98, head +0x9C; VV: its "expecting" field).
PARENT_FIELDS = ((0x34, ln.FIELD, 0x68, 0x6C, "father"), (0x4E, ln.FIELD, 0x70, 0x74, "mother"),
                 (0x7C, 24, 0x9C, 0x98, "expecting father"))


def parents_at_home(data: bytes, stored: dict[tuple, str], whole) -> tuple[bytes, dict[tuple, list[tuple[str, str]]]]:
    """``data`` (a slot save) with the father's and mother's names in each living child's record at home (active, not
    left home, health above 0: FamilySave.household), and a living mother's expecting father there, renamed where they
    name a person of ``stored`` (key -> new stored name) by name AND looks -- the Virtual Villagers patcher's
    plan_renames for its living villagers (its src/vv_last_names.py: "A parent is the renamed villager only by name AND
    looks", the father, mother and expecting fields alike). Nobody's own name, Family Tree record or any other field
    changes; anyone dead or away from home keeps the name. Returns the new bytes and, for each key, (the whole name of
    the one whose record it is, "father" / "mother" / "expecting father") for every field changed, in slot order."""
    save = reader.parse_family_save(data)
    by_looks = {key[:3]: key for key in stored}
    buf = bytearray(data)
    out: dict[tuple, list[tuple[str, str]]] = {}
    vbase = reader.gs_to_file(reader.GS_VILLAGERS)
    for v in save.household():
        bio = vbase + v.slot * reader.VILLAGER_RECORD_SIZE + 0x08
        for at, width, head, body, relation in PARENT_FIELDS:
            key = by_looks.get((whole(_text(data, bio + at, width)), _i32(data, bio + head), _i32(data, bio + body)))
            if key is not None:
                _put(buf, bio + at, width, stored[key])
                out.setdefault(key, []).append((whole(v.name), relation))
    return bytes(buf), out


def parent_field_line(child: str, relation: str) -> str:
    """A "Renamed" record's "In the save" value: "mother's name in Snap's record"."""
    return f"{relation}'s name in {child}'s record"


def parent_field_words(fields: list[tuple[str, str]]) -> str:
    """The Run Log's words for ``fields`` ((child, "father" / "mother"), parents_at_home): "the mother's name in
    Merlino's, Pierur's and Snap's records" (the fathers' first, the expecting fathers' last)."""
    def listed(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    groups = []
    for relation in ("father", "mother", "expecting father"):
        children = [f"{child}'s" for child, r in fields if r == relation]
        if children:
            groups.append(f"the {relation}'s name in {listed(children)} record" + ("s" if len(children) > 1 else ""))
    return " and ".join(groups)


def give_names_in_logs(folder: Path, slot: int, renamed: dict[tuple, str], how: str, processes=None,
                       now=None, save_how: str | None = None, backup=None) -> ln.Result:
    """Give each person of ``renamed`` (their vf2_last_names key -> a new whole name) who is not a living family member
    at home that name as the Virtual Villagers patcher's renames do for anyone but the living (src/vv_last_names.py
    plan_renames, dead=False; the owner's answer to Q59, "Match VV"): in the Family History log, every line naming them
    with their looks, and a line naming them by name alone when nobody else the records know has that name -- never a
    Death or Left Home record (LOGS_ONLY_SKIP); and in the save, the father's or mother's name in each living child's
    record at home, and the father a living mother at home is expecting by, that names them by name and looks
    (parents_at_home; a long name's short form, its whole name in the Names file), with the data files re-matched to the
    save's new bytes. Their own records and every other file are left as they are. One "Renamed" record per person: an
    "In the save" line per field changed, How ``save_how`` when the save changed for them, else ``how``. Refused
    (LastNamesError, nothing changed) while the game runs, for a name the game cannot hold or a save that cannot be
    read; otherwise the save folder is backed up first (``backup``: the one Repair Saves & Logs made first, used and no
    other made), every file replaced atomically and read back, and any failure puts every changed file back. A rename
    that changes no line and no field changes nothing (an empty Result)."""
    from datetime import datetime
    import vf2_save_backup as save_backup
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise ln.LastNamesError(str(exc).replace("the old name back", "the old names back")) from exc
    problems = [f"{new}: {names.name_problem(new)}" for new in renamed.values() if names.name_problem(new)]
    if problems:
        raise ln.LastNamesError("These names cannot be given, so nothing was changed:\n" + "\n".join(problems))
    renamed = {key: new for key, new in renamed.items() if new != key[0]}
    if not renamed:
        return ln.Result(folder, slot, {}, None)
    # the save: the parent's name in each living child's record at home, stored as every family member's name is
    # (vf2_names: a name longer than MEMBER_ROOM as its short form, the whole name in the Names file)
    book = names.Book(folder)

    def whole(text: str) -> str:
        return book.full(slot, text)
    taken = book.taken()
    stored: dict[tuple, str] = {}
    entries: dict[tuple, names.Entry] = {}
    for key, new in renamed.items():
        short = names.short_form(new, names.MEMBER_ROOM, taken)
        if short != new:
            taken[short] = new
            entries[key] = names.Entry(short, names.MEMBER_ROOM, new)
        stored[key] = short
    changes = []
    parents: dict[tuple, list[tuple[str, str]]] = {}
    save_file = rename.save_path(folder, slot)
    try:
        data = lp.long_path(save_file).read_bytes()
    except FileNotFoundError:
        data = None
    if data is not None:
        try:
            updated, parents = parents_at_home(data, stored, whole)
        except (reader.SaveFormatError, ValueError, IndexError, struct.error) as exc:
            raise ln.LastNamesError(f"{save_file.name} could not be read, so nothing was changed ({exc}).") from exc
        if updated != data:
            changes.append(rename.FileChange(save_file, data, updated))
            # the data files that name the save's hash and size (b200kids, b200outfits, ...) follow its new bytes
            for path, _kind, before, after in copy_slot.sidecar_rekeys(folder, slot, [(data, updated)]):
                changes.append(rename.FileChange(path, before, after))
            new_entries = [entries[key] for key in parents if key in entries]
            if new_entries:
                changes.append(_names_change(folder, slot, new_entries))
    # the logs: by name and looks; by name alone only for a name nobody else the records know has
    known: dict[str, set] = {}
    for key in renamed:
        known.setdefault(key[0], set()).add(key)
    try:
        for p in gen.load_village(folder, slot=slot).people.values():
            k = _key(p)
            known.setdefault(p.name, set()).add(k if k is not None else ("?", p.id))
    except gen.GenealogyError:
        pass
    plain = {key[0]: new for key, new in renamed.items() if len(known.get(key[0], set())) == 1}
    for path in family_history.files(folder, slot):
        raw = lp.long_path(path).read_bytes()
        text = family_history.log_text(raw)
        new_text = ln.renamed_log(text, renamed, plain, skip=LOGS_ONLY_SKIP)
        if new_text != text:
            changes.append(rename.FileChange(path, raw, family_history.log_bytes(new_text)))
    if not changes:
        return ln.Result(folder, slot, {}, None)
    records = []
    for key, new in renamed.items():
        fields = parents.get(key, [])
        [(kind, lines)] = ln.renamed_records(folder, slot, [(key[0], new, None, key[3], key[1], key[2])],
                                             save_how if fields and save_how else how)
        at = next(i for i, (label, _value) in enumerate(lines) if label == "How")
        lines[at:at] = [("In the save", parent_field_line(child, relation)) for child, relation in fields]
        records.append((kind, lines))
    add = family_history.appended_records(folder, slot, records, when, {c.path: c.updated for c in changes})
    if add is not None:
        path, before, after = add
        changes = [c for c in changes if c.path != path] + [rename.FileChange(path, before, after)]
    backup = _write_all(folder, slot, controller, when, renamed, changes, [],
                        doing="giving the names back", during="the names were being given back", backup=backup)
    return ln.Result(folder, slot, renamed, backup, [c.path for c in changes], parents=parents)


def give_names(folder: Path, slot: int, renamed: dict[tuple, str], how: str, processes=None, now=None,
               backup=None) -> ln.Result:
    """Give each living family member at home of ``renamed`` (their vf2_last_names key -> a new whole name) that name:
    Repair Saves & Logs' "<the record's name> is right (give the name back)" (vf2_answered_questions.give_names_back;
    the Virtual Villagers patcher's vv_reconcile.give_names_back, living only). The same files as give_everyone
    (plan_everyone: the save, every data file, the Family History log, the Family Tree Maker's files; the Names file for
    a long name; the Last Names file), with one "Renamed" record per person, How: ``how``, and no "Last names given"
    record (no last name is chosen). Refused (LastNamesError, nothing changed) while the game runs, or for anyone who is
    not a living family member at home or a name the game cannot hold; otherwise the save folder is backed up first
    (``backup``: the one Repair Saves & Logs made first, used and no other made), every file replaced atomically and
    read back, and any failure puts every changed file back."""
    from datetime import datetime
    import vf2_save_backup as save_backup
    folder = Path(folder)
    controller = processes if processes is not None else save_backup.WindowsProcesses()
    when = now or datetime.now()
    try:
        rename._refuse_if_running(folder, controller)
    except rename.RenameError as exc:
        raise ln.LastNamesError(str(exc).replace("the old name back", "the old names back")) from exc
    family = ln.read_family(folder, slot)
    living = {m.key for m in family.members}
    problems = []
    for key, new in renamed.items():
        if key not in living:
            problems.append(f"{key[0]}: not a living family member at home")
        elif names.name_problem(new):
            problems.append(f"{new}: {names.name_problem(new)}")
    if problems:
        raise ln.LastNamesError("These names cannot be given, so nothing was changed:\n" + "\n".join(problems))
    renamed = {key: new for key, new in renamed.items() if new != key[0]}
    if not renamed:
        raise ln.NothingToDo("Everyone already has the name chosen; nothing was changed.")
    work = plan_everyone(folder, slot, renamed)
    changes = list(work.changes)
    if work.entries:
        changes.append(_names_change(folder, slot, work.entries))
    records = ln.renamed_records(folder, slot, ln.renamed_fields(family, renamed), how)
    add = family_history.appended_records(folder, slot, records, when, {c.path: c.updated for c in changes})
    if add is not None:
        path, before, after = add
        changes = [c for c in changes if c.path != path] + [rename.FileChange(path, before, after)]
    record_change = ln.write_record(folder, slot, work.record)
    if record_change.updated != record_change.original or record_change.created:
        changes.append(record_change)
    backup = _write_all(folder, slot, controller, when, renamed, changes, family.members,
                        doing="giving the names back", during="the names were being given back", backup=backup)
    return ln.Result(folder, slot, renamed, backup, [c.path for c in changes])


def work_notes(tree: Tree, renamed: dict[tuple, str]) -> list[str]:
    rows = [r for r in tree.rows if r.key in renamed]
    keys = [r.key for r in rows]
    if len(keys) != len(set(keys)):
        return ["People who share a name and looks get the same last name."]
    return []