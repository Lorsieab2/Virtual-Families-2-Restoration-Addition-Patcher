"""Game Mechanics' Family members group (src/vf2_game_mechanics_family.py; the owner approved the port of the Virtual
Villagers patcher's per-villager group, 2026-11-26).

Every case starts from a committed real save (tests/fixtures/vf2_saves) written into a temporary save folder.  The
values each line shows are checked against the save's own bytes, read here at their file offsets without the
patcher's reader; the cases that need a sickness, food groups or a long name write those fields into the copy.  The
game's own words (the likes list, "Wants kids?") are checked against the English the translation files were made
from, and the code they come from in the desktop objects when they are present (VF2_DESKTOP_OBJ_DIR or
work/desktop_obj_files).
"""
from __future__ import annotations

import dataclasses
import gzip
import os
import re
import struct
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_game_mechanics as gm  # noqa: E402
import vf2_game_mechanics_family as fam  # noqa: E402
import vf2_names  # noqa: E402
import vf2_save_reader as sr  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "vf2_saves"
NAMES = ("one_generation_slot3", "pending_birth_slot1", "ten_generations_slot4")
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
DURATION = re.compile(r"\b(\d[\d,.]*|one|every|each|per)\s+((game|real)\s+)?(seconds?|minutes?|hours?|days?)\b")


def fixture(name: str) -> bytes:
    return gzip.decompress((FIXTURES / f"{name}.ldw.gz").read_bytes())


def put(folder: Path, data: bytes, slot: int = 1) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / sr.save_file_name(slot)
    path.write_bytes(data)
    return path


def record_at(slot: int) -> int:
    """The file offset of villager record `slot` (gs+0x172A8; the payload starts at theGameState+8)."""
    return sr.gs_to_file(sr.GS_VILLAGERS) + slot * sr.VILLAGER_RECORD_SIZE


def i32(data: bytes, at: int) -> int:
    return struct.unpack_from("<i", data, at)[0]


def cstr(data: bytes, at: int, n: int) -> str:
    return data[at:at + n].split(b"\0")[0].decode("utf-8", "replace")


def lines_of(facts, name: str) -> list[str]:
    out, inside = [], False
    for f in facts:
        if not f.sub:
            inside = f.text.startswith(f"{name}: ")
            if inside:
                out.append(f.text)
        elif inside:
            out.append(f.text)
    return out


@pytest.mark.parametrize("name", NAMES)
def test_every_member_is_listed_with_the_saves_own_values(tmp_path, name):
    data = fixture(name)
    facts = fam.facts(put(tmp_path / "save", data))
    assert facts and all(f.group == gm.FAMILY and f.label in gm.LABELS for f in facts)
    slots = [k for k in range(sr.VILLAGER_SLOTS) if data[record_at(k)]]
    assert slots
    for slot in slots:
        r = record_at(slot)
        who = cstr(data, r + 0x18, 25)
        mine = lines_of(facts, who)
        assert mine, who
        units, sex, health = i32(data, r + 8), i32(data, r + 0xC), i32(data, r + 0xB4)
        head = mine[0]
        assert f"{who}: {('Male', 'Female')[sex]}, {units // 20:,} year" in head
        assert f"({units:,} age units; {20 - units % 20} more" in head
        if health <= 0:
            continue
        assert f"health {health} of 100" in head
        body = "\n".join(mine[1:])
        hunger = i32(data, r + 0xE8)
        assert (f"Happiness {i32(data, r + 0xE0)}, Health {health}, Fed {100 - hunger} (100 less the hunger, "
                f"{hunger}), Energy {i32(data, r + 0xDC)}.") in body
        assert (f"happiness trend {i32(data, r + 0xE4):+,} " in body and f"dirtiness {i32(data, r + 0xEC)}," in body
                and f"toilet need {i32(data, r + 0xF0)} " in body)
        wants, fertility = i32(data, r + 0xF8), i32(data, r + 0xF4)
        assert f"Wants kids?: {wants} (\"{fam.WANTS_KIDS[wants // 10]}\"" in body
        assert f"fertility {fertility} of 100" in body
        assert ("Away from home" in body) == bool(data[r + 1])
        career, level, progress, salary = (i32(data, r + o) for o in (0x140, 0x144, 0x148, 0x14C))
        if career == -1:
            assert "Career: none; no salary." in body
        else:
            _cid, place, job, _pay = fam.CAREER_BY_ID[career]
            assert f"Career: {job} (works in the {gm.WORKPLACES[place]}), {gm.LEVELS[level]} (level {level + 1} of 8)" \
                in body
            assert f"Career progress: {progress:,} of 3,000" in body
            assert f"salary ${salary:,}: ${salary / 2:,.2f} per hour" in body
            assert ("(top level, no further promotion)" in body) == (level == 7)
        likes = [fam.LIKE_WORDS[i] for i in struct.unpack_from("<3i", data, r + 0x150) if i != -1]
        dislikes = [fam.LIKE_WORDS[i] for i in struct.unpack_from("<3i", data, r + 0x15C) if i != -1]
        assert f"Likes: {', '.join(likes) or 'none'}. Dislikes: {', '.join(dislikes) or 'none'}." in body
        symptoms = data[r + 0x104:r + 0x10B]
        assert ("Sick with" in body) == any(symptoms) and (", sick" in head) == any(symptoms)
        conceived = i32(data, r + 0xCC)
        if conceived:
            babies = {1: "1 baby", 2: "twins", 3: "triplets"}[i32(data, r + 0xD0)]
            assert (f"Pregnant with {babies}, conceived at the mother's age unit {conceived:,}: born at her age "
                    f"unit {conceived + 21:,}") \
                in body


def test_the_family_trees_likes_are_the_same_words():
    # CLikeList::GetListAsString wrote the Family Tree's words from the same places: LIKE_WORDS is read in order.
    checked = 0
    for name in NAMES:
        data = fixture(name)
        save = sr.parse_family_save(data)
        tree = fam.Tree(save)
        rec = save.family_tree.current
        for peep in (rec.parent1, rec.parent2) + rec.children:
            v = tree.villager(peep)
            if v is None:
                continue
            raw = data[record_at(v.slot):record_at(v.slot + 1)]
            assert fam.like_text(fam.places(raw, fam.LIKES)).replace("none", "") == peep.likes.strip(), peep.name
            assert fam.like_text(fam.places(raw, fam.DISLIKES)).replace("none", "") == peep.dislikes.strip()
            checked += 1
    assert checked >= 10


def test_the_games_own_words():
    # The English the translation files were made from (strings 0x7AF / 0x7B0 = 1967 / 1968, 0x723..0x727).
    english = {}
    for line in (ROOT / "translations" / "fr.tsv").read_text(encoding="utf-8").splitlines():
        m = re.match(r"strings/(\d+)~[0-9a-f]+\t([^\t]*)\t", line)
        if m:
            english[int(m.group(1))] = m.group(2)
    for sid in (1967, 1968):
        assert tuple(w.strip() for w in english[sid].split(",")) == fam.LIKE_WORDS
    assert "water exercising" in fam.LIKE_WORDS and len(fam.LIKE_WORDS) == 120
    assert [english[sid] for sid in range(1827, 1832)] == list(dict.fromkeys(fam.WANTS_KIDS))


def test_the_code_the_words_come_from():
    state, plans = OBJ_DIR / "VillagerState.obj", OBJ_DIR / "VillagerPlans.obj"
    if not state.is_file() or not plans.is_file():
        pytest.skip("needs the desktop objects (VF2_DESKTOP_OBJ_DIR or work/desktop_obj_files)")
    code = state.read_bytes()
    # WantChildrenString: the ten string ids 0x723 0x723 0x724 0x724 0x725 0x725 0x726 0x726 (two xmm constants),
    # then 0x727 three times, picked by value / 10.
    assert b"__xmm@00000724000007240000072300000723" in code and b"__xmm@00000726000007260000072500000725" in code
    # IsSick: the seven symptom bytes state +0x5C..+0x62; FoodGroupsActive: flags +0x84, ends +0x88.
    assert all(bytes.fromhex(f"8079{0x5C + k:02x}00") in code for k in range(7))
    assert bytes.fromhex("8db184000000") in code and bytes.fromhex("8d9988000000") in code
    # The try's Impregnate call passes the literal "Joey" as the father's name.
    assert b"??_C@_04PIDKGECL@Joey?$AA@" in plans.read_bytes() and fam.FATHER_STAND_IN == "Joey"


def test_sickness_infection_food_groups_and_a_whole_name(tmp_path):
    data = bytearray(fixture("pending_birth_slot1"))
    save = sr.parse_family_save(bytes(data))
    wizzy, oslo = (next(v for v in save.villagers if v.active and v.name == n) for n in ("Wizzy", "Oslo"))
    w, o = record_at(wizzy.slot), record_at(oslo.slot)
    saved = save.clock.real_seconds_at_save
    data[w + 0x104 + 4] = 1                                          # a cough
    struct.pack_into("<I", data, w + 0x10C + 16, saved + 7200)
    data[w + 0x128] = 1                                              # a mild infection
    data[o + 0x129] = 1                                              # a serious infection, no symptom
    for k in range(4):
        data[o + 0x12C + k] = int(k in (1, 3))                       # Dairy running, Fruits and Veggies over
    struct.pack_into("<4I", data, o + 0x130, 0, saved + 600, 0, saved - 1)
    short = "Oslo Whole" + vf2_names.MARK
    tree = sr.gs_to_file(sr.GS_FAMILY_TREE) + 4 + (len(save.family_tree.generations) - 1) * sr.FAMILY_RECORD_SIZE
    seat = next(tree + off for off in (0x04, 0xDC) if cstr(bytes(data), tree + off, 25) == "Oslo")
    for at, room in ((o + 0x18, 25), (seat, 25)):                    # his own record and the current Family Tree's
        assert cstr(bytes(data), at, room) == "Oslo"
        data[at:at + room] = short.encode().ljust(room, b"\0")
    folder = tmp_path / "save"
    path = put(folder, bytes(data))
    vf2_names.write(vf2_names.names_path(folder, 1), [vf2_names.Entry(short, 18, "Oslo Wholename-Smith")])
    facts = fam.facts(path)
    wiz = "\n".join(lines_of(facts, "Wizzy"))
    assert ", sick." in wiz.splitlines()[0]
    assert f"Sick with a cough (its time ends {fam.when(save, saved + 7200)}, real time)" in wiz
    assert "; also a mild infection (Penicillin or Vancomycin ends it). See Health and sickness" in wiz
    assert "Spouse: Oslo Wholename-Smith" in wiz and "the father's looks are " in wiz
    osl = lines_of(facts, "Oslo Wholename-Smith")
    assert osl and ", sick" not in osl[0]
    body = "\n".join(osl)
    assert "Not sick by the game's test (no symptom), but carries a serious infection (Vancomycin ends it)" in body
    assert f"Whole name: Oslo Wholename-Smith; the save keeps the short form \"{short}\"" in body
    assert (f"Dairy until {fam.when(save, saved + 600)}, Fruits and Veggies until {fam.when(save, saved - 1)} "
            "(already over). The game's count is 1.") in body


def test_pregnancy_and_the_unborn_child(tmp_path):
    facts = fam.facts(put(tmp_path / "save", fixture("pending_birth_slot1")))
    wiz = "\n".join(lines_of(facts, "Wizzy"))
    assert ("Pregnant with 1 baby, conceived at the mother's age unit 560: born at her age unit 581, 19 age units "
            "to go (3 hours 10 "
            "minutes of game time, 3 hours 10 minutes of real time at Normal speed); the father's looks are Oslo's "
            "(the save keeps the father's name as \"Joey\"") in wiz
    assert "Children in the save's Family Tree: Trishania (on the way, not born yet)." in wiz
    assert facts[-1].text.startswith("Babies on the way: 1,")


def food_lines(facts) -> list[str]:
    start = next(i for i, f in enumerate(facts) if f.text.startswith("Food estimates"))
    out = [facts[start].text]
    for f in facts[start + 1:]:
        if not f.sub:
            break
        out.append(f.text)
    return out


@pytest.mark.parametrize("name", NAMES)
def test_food_needed_counts_everyone_at_home_and_every_baby_on_the_way(tmp_path, name):
    """The owner, 2026-12-04: the food needed is worked out as if the whole family ate, babies on the way included.
    Checked from the save's own bytes and the eating rules (hunger +5 every 4 units, 3 food a meal over 50 hunger,
    more than 50 food for no missed meal; an age unit is 60 s x the speed value: Normal 10, Slow 20, Fast 5, 5x 2,
    10x 1)."""
    data = fixture(name)
    facts = fam.facts(put(tmp_path / "save", data))
    lines = food_lines(facts)
    assert facts[1].text == lines[0] and all(f.label == fam.C for f in facts[1:1 + len(lines)])
    home = [k for k in range(sr.VILLAGER_SLOTS) if data[record_at(k)] and not data[record_at(k) + 1]
            and i32(data, record_at(k) + 0xB4) > 0]
    unborn = [s for s in struct.unpack_from("<3i", data, sr.gs_to_file(sr.GS_PENDING_BABIES))
              if 0 <= s < sr.VILLAGER_SLOTS]
    food = i32(data, sr.gs_to_file(sr.GS_FOOD_STORE))
    eaters = len(home) + len(unborn)
    text = "\n".join(lines)
    assert f"Family for food: {eaters:,}, everyone at home ({len(home):,})" in text
    assert (f" and the babies on the way ({len(unborn)})" in text) == bool(unborn)
    assert "counted as if all of them eat" in text
    owed = 0
    for k in home:
        h = i32(data, record_at(k) + 0xE8)
        while h > 50:
            h, owed = h - 3, owed + 3
    assert ("Hunger now:" in text) == bool(owed)
    for hours in (8, 24):
        for speed, value in (("Normal speed", 10), ("Slow", 20), ("Fast", 5), ("5x", 2), ("10x", 1)):
            need = eaters * 1.25 * 3600 / (60 * value) * hours + owed + 51
            shown = f"{need:,.1f}".removesuffix(".0")
            if value == 10:
                assert (f"Food needed over {hours} hours of real time at Normal speed, so that no meal is missed: "
                        f"about {shown}; the house holds {food:,} ("
                        + ("enough" if food >= need else "short by")) in text
            else:
                assert f"{shown} at {speed}" in text


def test_food_needed_when_short_and_with_a_baby_on_the_way(tmp_path):
    data = bytearray(fixture("pending_birth_slot1"))
    struct.pack_into("<i", data, sr.gs_to_file(sr.GS_FOOD_STORE), 100)
    for k in range(sr.VILLAGER_SLOTS):
        if data[record_at(k)]:
            struct.pack_into("<i", data, record_at(k) + 0xE8, 50)                 # nobody hungry now
    facts = fam.facts(put(tmp_path / "save", bytes(data)))
    lines = food_lines(facts)
    home = int(re.search(r": (\d+) at home", facts[0].text).group(1))
    eaters = home + 1
    assert lines[1].startswith(f"Family for food: {eaters}, everyone at home ({home}) and the babies on the way (1), "
                               "counted as if all of them eat.")
    assert lines[1].endswith("; a baby on the way eats once it is born.")
    assert not any(line.startswith("Hunger now") for line in lines)
    need = f"{eaters * 7.5 * 8 + 51:,.1f}".removesuffix(".0")
    assert lines[3].startswith("Food needed over 8 hours of real time at Normal speed, so that no meal is missed: "
                               f"about {need}; the house holds 100 (short by ")
    assert "Waste, not counted above:" in lines[-2] and lines[-1].startswith("Also not counted:")


def test_spouse_parents_and_children(tmp_path):
    facts = fam.facts(put(tmp_path / "save", fixture("one_generation_slot3")))
    elsa = "\n".join(lines_of(facts, "Elsa"))
    assert "the head of the family, generation 1 (the founder)" in elsa and "Spouse: Paulolo" in elsa
    assert "Children in the save's Family Tree: Merlino (at home), Pierur (at home)" in elsa
    merlino = "\n".join(lines_of(facts, "Merlino"))
    assert "Parents: Elsa and Paulolo (the save's Family Tree)." in merlino
    assert "\"Joey\" is the name the game writes for the father when a try for a baby works" in merlino
    assert "a teen (14 to 17)" not in merlino and "a child (under 14)" in merlino


def test_a_childs_recorded_death_is_said(tmp_path):
    """ReportDeath sets a dead child's Family Tree slot to -1: "died", though no villager record is theirs any more;
    one simply not found stays "not in the house"."""
    data = bytearray(fixture("one_generation_slot3"))
    rec = sr.parse_family_save(bytes(data)).family_tree.current
    at = sr.gs_to_file(sr.GS_FAMILY_TREE) + 4 + rec.index * sr.FAMILY_RECORD_SIZE
    for name, offset, value in ((b"Merlino\0", 0x28, -1), (b"Pierur\0", 0x20, 99)):         # 99: another head
        child = data.index(name, at, at + sr.FAMILY_RECORD_SIZE)
        struct.pack_into("<i", data, child + offset, value)
    elsa = "\n".join(lines_of(fam.facts(put(tmp_path / "save", bytes(data))), "Elsa"))
    assert "Children in the save's Family Tree: Merlino (died), Pierur (not in the house)" in elsa


def test_generations_the_save_dropped_are_counted(tmp_path):
    """The game keeps the latest 30 generations; the Family Tree Maker's own file remembers the earlier ones."""
    import vf2_genealogy as gen
    import vf2_tree_memory
    path = put(tmp_path, fixture("ten_generations_slot4"), 4)
    assert ", generation 10, saved " in fam.facts(path)[0].text
    gen.load_village(tmp_path, gen.GAME, 4, remember=True)
    file = vf2_tree_memory.tree_file(tmp_path, 4)
    kept = vf2_tree_memory.read_tree_file(file)
    for m in kept["members"]["list"]:
        m["seat"] = re.sub(r"^g(\d+)\.", lambda g: f"g{int(g[1]) + 25}.", m["seat"])
    vf2_tree_memory.write_tree_file(file, kept)
    text = "\n".join(f.text for f in fam.facts(path))
    assert ", generation 35, saved " in text and "the head of the family, generation 35 (the heir)" in text
    assert "generation 10" not in text
    # 30 kept and nothing remembered: the save alone cannot say how many came before
    save = sr.parse_family_save(fixture("ten_generations_slot4"))
    tree = save.family_tree
    full = dataclasses.replace(save, family_tree=dataclasses.replace(tree, generations=tree.generations * 3))
    assert fam.Tree(full).generation == "30 or later" and fam.Tree(full, 5).generation == "34"
    assert fam.Tree(save).generation == "10"


def test_the_end_to_end_checks_wording(tmp_path):
    """The end-to-end check (2026-11-27): the dead have no next birthday and an UNCONFIRMED cause, a widowed spouse
    names the one who died, a spouse who married in has no founder guess list, pay has two decimals, and the
    UNCONFIRMED progress field is labelled so (a Master's is the top level)."""
    data = bytearray(fixture("one_generation_slot3"))
    save = sr.parse_family_save(bytes(data))
    rec = save.family_tree.current
    paulolo = rec.parent2
    struct.pack_into("<ii", data, record_at(paulolo.slot) + 0xB4, 0, 2)          # Paulolo dies, his body at home
    at = sr.gs_to_file(sr.GS_FAMILY_TREE) + 4 + rec.index * sr.FAMILY_RECORD_SIZE + 0xDC
    assert data[at:at + 8].startswith(b"Paulolo")
    struct.pack_into("<i", data, at + 0x28, -1)                                   # ReportDeath
    elsa_rec = record_at(rec.parent1.slot)
    struct.pack_into("<ii", data, elsa_rec + 0x140 + 4, 7, 3000)                  # Elsa is a Master
    facts = fam.facts(put(tmp_path / "save", bytes(data)))
    dead = lines_of(facts, "Paulolo")
    assert dead[0].startswith("Paulolo: Male, died at ") and "more to the next birthday" not in dead[0]
    cause = next(f for f in facts if f.text.startswith("The cause the save keeps: 2"))
    assert cause.label == fam.U and "probably Old age" in cause.text
    elsa = "\n".join(lines_of(facts, "Elsa"))
    assert "Spouse: Paulolo (died; the save's Family Tree, generation 1)." in elsa
    progress = next(f for f in facts if f.text.startswith("Career progress: 3,000"))
    assert progress.text == "Career progress: 3,000 of 3,000 (top level, no further promotion)."
    assert progress.label == fam.U
    assert not any("toward the next promotion" in f.text and f.label != fam.U for f in facts)
    assert not re.search(r"\$\d+\.\d per hour|\$\d+ per hour", "\n".join(f.text for f in facts))
    # A spouse who married in and whose record keeps no parents.
    other = bytearray(fixture("one_generation_slot3"))
    r = record_at(rec.parent2.slot)
    other[r + 8 + 0x34:r + 8 + 0x34 + 0x34] = bytes(0x34)
    facts = fam.facts(put(tmp_path / "save2", bytes(other)))
    paul = "\n".join(lines_of(facts, "Paulolo"))
    assert "Parents: none: married into the family; the save keeps no parents for them." in paul


def test_every_time_names_its_clock_and_nothing_names_a_sex_rule(tmp_path):
    for name in NAMES:
        for f in fam.facts(put(tmp_path / name, fixture(name))):
            if DURATION.search(f.text):
                assert "real time" in f.text or "game time" in f.text, f.text
            assert "Matriarch" not in f.text and "Patriarch" not in f.text and not re.search(r"(?i)villag", f.text)


def test_an_unreadable_save_says_so(tmp_path):
    path = put(tmp_path / "save", b"ldwg not a save")
    facts = fam.facts(path)
    assert len(facts) == 1 and facts[0].text.startswith("This save could not be read:")
    assert fam.find_families([tmp_path / "save"]) == []


def test_the_family_module_only_reads():
    source = (ROOT / "src" / "vf2_game_mechanics_family.py").read_text(encoding="utf-8")
    for call in (r"\bopen\(", r"write_bytes", r"write_text", r"\.unlink\(", r"shutil", r"subprocess", r"os\.remove"):
        assert re.search(call, source) is None, call


def test_the_window_lists_each_family_switches_and_writes_nothing(tmp_path):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    import vf2_game_mechanics_window as gmw
    folder = tmp_path / "Virtual Families 2 - Modded"
    put(folder, fixture("one_generation_slot3"), 1)
    put(folder, fixture("pending_birth_slot1"), 2)
    families = fam.find_families([folder])
    assert [f.label for f in families] == [f"Save 1: Lorsieab2 ({folder.name})", f"Save 2: Lorsieab2 ({folder.name})"]
    refused = AssertionError("the Game Mechanics window must not write")
    try:
        with mock.patch("pathlib.Path.write_bytes", side_effect=refused), \
                mock.patch("pathlib.Path.write_text", side_effect=refused):
            window = gmw.open_game_mechanics(root, families)
            page = window.mechanics_page
            shown = page.get("1.0", "end-1c")
            assert "Elsa: Female, 41 years" in shown and "Wizzy:" not in shown
            assert gm.FAMILY in window.mechanics_marks
            window.family_box.current(1)
            window.family_box.event_generate("<<ComboboxSelected>>")
            window.update()
            shown = page.get("1.0", "end-1c")
            assert "Wizzy: Female, 28 years" in shown and "Elsa:" not in shown
            assert str(page.cget("state")) == "disabled"
            for group in gm.GROUPS:
                assert group in window.mechanics_marks
            window.destroy()
            empty = gmw.open_game_mechanics(root)
            assert gmw.NO_FAMILY in empty.mechanics_page.get("1.0", "end-1c")
            assert empty.family_box.get() == gmw.NO_FAMILY
            empty.destroy()
    finally:
        root.destroy()
