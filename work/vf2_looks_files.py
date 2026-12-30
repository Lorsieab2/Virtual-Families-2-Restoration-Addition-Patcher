"""The Original Looks, Gender Presentation and Head Look files (vf2origlook_b200.dll, vf2gender_b200.dll,
vf2headlook_b200.dll; runtime/native/b200looks/looks_common.h) and the Sex Changes file (vf2gender_b200.dll;
vf2_sex_changes) when the patcher renames family members in a closed game's save.

The three looks files key each person by their villager slot and their stored name, and the whole file by the stored
name of generation 1's first parent (the founder):

    <save folder>\\Patcher\\Save <S>\\<Kind>.dat ("Gender Presentation": "Gender"), or the longer
    <save folder>\\Virtual Families 2 Patcher\\Save <S>\\Data\\<Kind>\\<Kind> - Save <S>.dat (vf2_save_layout)
    VFP ORIGINAL LOOKS 1 | VFP GENDER PRESENTATION 1 | VFP HEAD LOOK 1 | VFP CUSTOM LIKES 1
    Game: VF2
    Founder: <hex of the stored name bytes>
    P <slot -1..29> <hex of the stored name bytes> <value> ... [L <sex> <head> <body>]

Custom Likes (vf2likes; native custom_likes.h) also has " W <1 like | 2 dislike> <word number> <hex of the word>" for
each of the person's own words, before the look.

A rename that changes a save's stored names without changing these files would detach every renamed person's
entries (a presentation turned off, an original look taken again from their current look) and, for the founder, set
every whole file aside as another family's. The Sex Changes file names each person by stored name alone (no slot):
a renamed person's line would no longer tell that their sex changed. ``carry_renames`` gives every tool that renames
people in a save (the Last Names window's ``vf2_last_names.plan``, Repair's ``vf2_tree_last_names``) the changed files
to write with the save, listed with the rename's other files: each living person whose stored
name changed keeps their entries under the new name, and the founder key follows generation 1's first parent. Nothing
else in a file changes; a file that does not read is left as it is (the DLL sets such a file aside itself). In the
game, a rename on the Details screen is followed by the DLLs themselves (CFamilyTree::ChangeName).

A Sex Changes line takes a new name only when it is certain (``carry_sex_changes``): every rename of that stored name
gives the same new name, and nobody living, nor anyone else the save's Family Tree or its Up to 28 Children file names
(the dead of earlier generations), still has the old one.
"""
from __future__ import annotations

import struct
from pathlib import Path

import vf2_game_text as game_text
import vf2_long_paths as lp
import vf2_save_layout as layout
import vf2_save_reader as reader
import vf2_sex_changes as sex_changes

KINDS = (("Original Looks", "VFP ORIGINAL LOOKS 1"), ("Gender Presentation", "VFP GENDER PRESENTATION 1"),
         ("Head Look", "VFP HEAD LOOK 1"), ("Custom Likes", "VFP CUSTOM LIKES 1"))
_NAME_BYTES = 25                 # a villager's name (bio+0x10) and a Family Tree record's: char[25]
_PEEP_VALID = 0x1A


def path(folder: Path, slot: int, kind: str) -> Path:
    return layout.slot_place(folder, slot, "Data", kind, f"{kind} - Save {slot}.dat")


def _name(buf: bytes, at: int) -> bytes:
    if at + _NAME_BYTES > len(buf):
        raise ValueError("short save")
    return bytes(buf[at:at + _NAME_BYTES]).split(b"\0", 1)[0]


def _names(data: bytes) -> tuple[dict[int, bytes], bytes | None]:
    """Each villager slot's stored name, and generation 1's first parent's (None: no family)."""
    vbase = reader.gs_to_file(reader.GS_VILLAGERS)
    people = {k: _name(data, vbase + k * reader.VILLAGER_RECORD_SIZE + 0x08 + 0x10)
              for k in range(reader.VILLAGER_SLOTS)}
    record = reader.gs_to_file(reader.GS_FAMILY_TREE) + 4          # generation 1
    peep = record + 0x04
    founder = _name(data, peep) if data[record] and data[peep + _PEEP_VALID] else None
    return people, founder


def renamed(before: bytes, after: bytes) -> tuple[dict[tuple[int, bytes], bytes], tuple[bytes, bytes] | None]:
    """(slot, old stored name) -> new stored name for every villager slot whose name changed, and the founder's
    (old, new) when it changed. Saves that do not read give nothing."""
    try:
        old, old_founder = _names(before)
        new, new_founder = _names(after)
    except (IndexError, ValueError):
        return {}, None
    people = {(k, old[k]): new[k] for k in old if old[k] and new[k] and old[k] != new[k]}
    founder = (old_founder, new_founder) if old_founder and new_founder and old_founder != new_founder else None
    return people, founder


_SEXES = {0: "Male", 1: "Female"}


def _look(parts: list[bytes]) -> tuple[int, int, int] | None:
    """The " L <sex> <head> <body>" a line ends with (the person's look when last seen in the slot), or None."""
    if len(parts) >= 4 and parts[-4] == b"L":
        try:
            return int(parts[-3]), int(parts[-2]), int(parts[-1])
        except ValueError:
            return None
    return None


def _departed_new(name: bytes, look, departed: dict[tuple, bytes], whole, alone: bool) -> bytes | None:
    """The new stored name of the departed (slot -1) entry ``name`` / ``look``: the one rename of that whole name and
    look (with no look kept: the one new name every rename of that whole name agrees on, and only when ``alone``, the
    file's one slot -1 entry of that name). None: not renamed, or not told apart."""
    try:
        who = whole(game_text.decode(name))
    except (UnicodeDecodeError, ValueError):
        return None
    if look is not None:
        sex, head, body = look
        return departed.get((who, head, body, _SEXES.get(sex)))
    news = {new for (n, _h, _b, _s), new in departed.items() if n == who}
    return news.pop() if alone and len(news) == 1 else None


def rename_file(text: bytes, magic: str, people: dict[tuple[int, bytes], bytes],
                founder: tuple[bytes, bytes] | None, departed: dict[tuple, bytes] | None = None,
                whole=lambda name: name) -> bytes:
    """One file with the renamed people's entries and the founder key carried; the same bytes when nothing changes or
    the file is not one of these. ``departed`` ((whole name, head, body, "Male"/"Female") -> new stored name, the dead
    renamed in the family tree) renames the slot -1 entries: by their kept look, or, with none kept, the file's one
    slot -1 entry of that name; ``whole`` gives a stored name's whole name."""
    lines = text.split(b"\r\n")
    if not lines or lines[0] != magic.encode("utf-8"):
        return text
    gone: dict[bytes, int] = {}
    for line in lines:
        parts = line.split(b" ")
        if line.startswith(b"P -1 ") and len(parts) > 2:
            gone[parts[2]] = gone.get(parts[2], 0) + 1
    out = []
    for line in lines:
        if founder and line == b"Founder: " + founder[0].hex().upper().encode("utf-8"):
            line = b"Founder: " + founder[1].hex().upper().encode("utf-8")
        elif line.startswith(b"P "):
            parts = line.split(b" ")
            try:
                slot, name = int(parts[1]), bytes.fromhex(parts[2].decode("utf-8"))
            except (IndexError, ValueError):
                out.append(line)
                continue
            new = people.get((slot, name))
            if new is None and slot == -1 and departed:
                new = _departed_new(name, _look(parts), departed, whole, gone.get(parts[2]) == 1)
            if new is not None:
                parts[2] = new.hex().upper().encode("utf-8")
                line = b" ".join(parts)
        out.append(line)
    return b"\r\n".join(out)


def stored_bytes(name: str) -> bytes:
    """A stored name as the files key it (the save's bytes, up to the first 0)."""
    return game_text.field_bytes(name, _NAME_BYTES).split(b"\0", 1)[0]


def carry_sex_changes(raw: bytes, people: dict[tuple[int, bytes], bytes], still_named: set[bytes],
                      departed: dict[tuple, bytes] | None = None, whole=lambda name: name) -> bytes:
    """A Sex Changes file (vf2_sex_changes: "<old>\\t<new>\\t<stored name>" lines) with each line's name carried to
    its new stored name: the one new name that every living rename of it (``people``, as rename_file takes them) and
    every renamed dead person of that whole name (``departed``, ``whole``: see rename_file) agree on, and only when no
    one in ``still_named`` (everyone the save names after the rename) still has the old name. Any other line, and every other byte,
    stays as it is."""
    news: dict[bytes, bytes | None] = {}

    def new_name(name: bytes) -> bytes | None:
        if name not in news:
            found = {new for (_slot, old), new in people.items() if old == name}
            if departed:
                try:
                    who = whole(game_text.decode(name))
                except (UnicodeDecodeError, ValueError):
                    who = None
                found |= {new for (n, _h, _b, _s), new in departed.items() if n == who}
            news[name] = found.pop() if len(found) == 1 and name not in still_named else None
        return news[name]

    out = []
    for piece in raw.split(b"\n"):
        end = b"\r" if piece.endswith(b"\r") else b""
        parts = piece[:len(piece) - len(end)].split(b"\t", 2)
        if len(parts) == 3 and len(parts[0].strip()) == 1 and len(parts[1].strip()) == 1 and parts[2]:
            new = new_name(parts[2])
            if new is not None and new != parts[2]:
                piece = parts[0] + b"\t" + parts[1] + b"\t" + new + end
        out.append(piece)
    return b"\n".join(out)


def custom_likes(folder: Path, slot: int, save: bytes) -> dict[int, dict[tuple[int, int], str]]:
    """The player's own likes and dislikes (Custom Stuff) of save ``slot``, its file ``save``: villager slot ->
    {(1 a like or 2 a dislike, the word number in the save): the word shown}. Nobody's when there is no file, or it is
    another family's."""
    kind, magic = KINDS[-1]
    out: dict[int, dict[tuple[int, int], str]] = {}
    try:
        lines = lp.long_path(path(folder, slot, kind)).read_bytes().split(b"\r\n")
        names, founder = _names(save)
        if lines[0] != magic.encode() or founder is None or bytes.fromhex(lines[2].decode().split()[-1]) != founder:
            return {}
        for parts in (line.split(b" ") for line in lines if line.startswith(b"P ")):
            who = int(parts[1])
            if names.get(who) != bytes.fromhex(parts[2].decode()):
                continue
            for at in range(3, len(parts) - 3):
                if parts[at] == b"W":
                    key = int(parts[at + 1]), int(parts[at + 2])
                    out.setdefault(who, {})[key] = game_text.decode(bytes.fromhex(parts[at + 3].decode()))
    except (OSError, IndexError, ValueError):
        return {}
    return out


def _still_in_tree(folder: Path, slot: int, before: bytes, after: bytes, departed, whole) -> set[bytes]:
    """The stored names the Family Tree of ``after`` (the save ``before`` once renamed) still gives anyone, the dead of
    every generation too, and the names of the dead and gone in the Up to 28 Children file that ``departed`` does not
    rename. Not an entry of someone renamed that kept the look they had then: one whose villager record it is, an
    heir's among the children of the generation before, or what is left of a parent 2 who took parent 1's place."""
    import vf2_genealogy as gen
    old_save, new_save = reader.parse_family_save(before), reader.parse_family_save(after)
    old, new = old_save.family_tree.generations, new_save.family_tree.generations
    out: set[bytes] = set()
    for g, (was, now) in enumerate(zip(old, new)):
        heir = (old[g + 1].parent1, new[g + 1].parent1) if g + 1 < len(new) else None
        for k, peep in enumerate((now.parent1, now.parent2, *now.children)):
            twin = None
            if 0 <= peep.slot < reader.VILLAGER_SLOTS and old_save.villagers[peep.slot].head == peep.head:
                twin = old_save.villagers[peep.slot], new_save.villagers[peep.slot]
            if k == 1 and not now.parent2.present and gen._same_peep(was.parent1, was.parent2):
                twin = was.parent1, now.parent1
            elif k > 1 and heir is not None and heir[0].present and heir[0].heir_index == k - 2:
                twin = heir
            if peep.name and not (twin is not None and twin[0].name == peep.name != twin[1].name):
                out.add(stored_bytes(peep.name))
    try:
        side = gen.read_children_sidecar(lp.long_path(gen.children_sidecar_path(folder, slot)).read_bytes())
    except OSError:
        side = None
    renamed_dead = {key[0] for key in departed or {}}
    out |= {stored_bytes(c.name) for c in (side.children if side is not None else ())
            if c.name and c.state != "alive" and whole(c.name) not in renamed_dead}
    return out


def carry_renames(folder: Path, slot: int, before: bytes | None, after: bytes | None,
                  departed: dict[tuple, bytes] | None = None, whole=lambda name: name) -> list[tuple[Path, bytes, bytes]]:
    """(path, original, updated) for each of the slot's three looks files and its Sex Changes file that a rename from
    ``before`` to ``after`` (the slot's own save; None when it did not change) changes, and, with ``departed``
    (Repair's "give last names to everyone": (whole name, head, body, "Male"/"Female") -> new stored name), the
    renamed dead's slot -1 entries (see rename_file) and Sex Changes lines (carry_sex_changes). Nothing is written."""
    people, founder = renamed(before, after) if before is not None and after is not None else ({}, None)
    if not people and not founder and not departed:
        return []
    changes = []
    for kind, magic in KINDS:
        p = path(folder, slot, kind)
        try:
            data = lp.long_path(p).read_bytes()
        except OSError:
            continue
        updated = rename_file(data, magic, people, founder, departed, whole)
        if updated != data:
            changes.append((p, data, updated))
    p = sex_changes.path(folder, slot)
    try:
        data = lp.long_path(p).read_bytes()
    except OSError:
        return changes
    try:
        named = set(_names(after if after is not None else before)[0].values()) if (after or before) else set()
    except (IndexError, ValueError):
        named = set()
    try:
        if after or before:
            named |= _still_in_tree(folder, slot, before or after, after or before, departed, whole)
    except (reader.SaveFormatError, struct.error, IndexError, ValueError):
        return changes                          # who else has a name cannot be told: every line stays as it is
    updated = carry_sex_changes(data, people, named - {b""}, departed, whole)
    if updated != data:
        changes.append((p, data, updated))
    return changes
