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
import vf2_names as names
import vf2_rename_family as rename
import vf2_revive as revive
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


def suggest(folder: Path, slot: int) -> Suggestion:
    """Who in the family tree has no last name, and the one each would get. Nothing is written."""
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
        fr = record.own.get(fk) if fk else None
        mr = record.own.get(mk) if mk else None
        return ln.decide(fr, mr, record.family_rule, _rng("coin", _key(p)).random() < 0.5)

    def decide(p: gen.Person) -> tuple[str, str]:
        key = _key(p)
        if ln.last_of(p.name, whole) or p.name.endswith(names.MARK):
            return p.name, "kept"
        if key is None:
            return p.name, "their looks are not known (the save no longer holds them), so the logs cannot be matched"
        first = ln.split_name(p.name, whole)[0]
        rng = _rng("draw", key)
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
            got = ln.arrival_last_name(first, rng)
            reason = ("the founder" if p.how == "Founder" else "married in") + ": a last name from the list"
        else:
            return p.name, "the save does not record their family"
        if not got:
            return p.name, "no last name to give (the parent the rule names has none)"
        new = ln.with_last(p.name, got, whole)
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
    """A villager bio (in the save or a Revive snapshot) with its own name and its parents' names renamed."""
    key = (whole(_text(data, bio + 0x10, ln.FIELD)), _i32(data, bio + 0x2C), _i32(data, bio + 0x30),
           {0: "Male", 1: "Female"}.get(_i32(data, bio + 4)))
    if key in stored:
        _put(buf, bio + 0x10, ln.FIELD, stored[key])
    for at, looks in ((0x34, 0x68), (0x4E, 0x70)):
        new = by_looks.get((whole(_text(data, bio + at, ln.FIELD)), _i32(data, bio + looks), _i32(data, bio + looks + 4)))
        if new is not None:
            _put(buf, bio + at, ln.FIELD, new)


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


@dataclass
class Plan:
    changes: list[rename.FileChange] = field(default_factory=list)
    entries: list[names.Entry] = field(default_factory=list)   # new Names file lines (a long name's whole name)
    record: ln.Record | None = None
    renamed: dict[tuple, str] = field(default_factory=dict)


def plan_everyone(folder: Path, slot: int, renamed: dict[tuple, str]) -> Plan:
    """Every file's new bytes for giving everyone of ``renamed`` (key -> new whole name) their last name. Nothing is
    written."""
    folder = Path(folder)
    out = Plan(renamed=dict(renamed))
    if not renamed:
        return out
    book = names.Book(folder)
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
    save_file = rename.save_path(folder, slot)
    data = save_file.read_bytes()
    updated = renamed_save(data, stored, whole)
    if updated != data:
        out.changes.append(rename.FileChange(save_file, data, updated))
        # Original Looks / Gender presentation files (vf2_looks_files, PR #592) follow the renames; until that module
        # is on main there are no such files to carry
        try:
            import vf2_looks_files
        except ImportError:
            vf2_looks_files = None
        if vf2_looks_files is not None:
            for path, before, after in vf2_looks_files.carry_renames(folder, slot, data, updated):
                out.changes.append(rename.FileChange(path, before, after))
    rekeyed = {path: (kind, before, after) for path, kind, before, after
               in copy_slot.sidecar_rekeys(folder, slot, [(data, updated)])}
    for kind in copy_slot.SIDECAR_FOLDERS:
        for number in (slot, slot + reader.PREVIOUS_SAVE_OFFSET):
            path = copy_slot.sidecar_path(folder, kind, number)
            if path in rekeyed:
                _kind, before, after = rekeyed[path]
            elif number != slot:
                # the previous save's own file: that save is left as it is, so its file is too (the game matches
                # its entries by name)
                continue
            else:
                try:
                    before = after = path.read_bytes()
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
        known.setdefault(key[0], set()).add(key)
    try:
        for p in gen.load_village(folder, slot=slot).people.values():
            k = _key(p)
            known.setdefault(p.name, set()).add(k if k is not None else ("?", p.id))
    except gen.GenealogyError:
        pass
    plain = {key[0]: new for key, new in renamed.items() if len(known.get(key[0], set())) == 1}
    for path in family_history.files(folder, slot):
        raw = path.read_bytes()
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
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeError:
            continue
        new_text = renamed_tree_members(tree.renamed_keys(text, tree_renames), renamed, family)
        if new_text != text:
            out.changes.append(rename.FileChange(path, raw, new_text.encode("utf-8")))
    # the Last Names record: own rules follow the person; the new last names join the used ones
    record = ln.read_record(folder, slot)
    new_record = ln.Record(record.rule, dict(record.own), set(record.whole), set(record.used), list(record.other))
    for key, new in renamed.items():
        if key in new_record.own:
            new_record.own[(new, *key[1:])] = new_record.own.pop(key)
    new_record.used |= {ln.last_of(new, record.whole) for new in renamed.values()} - {""}
    out.record = new_record
    return out
