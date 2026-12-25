"""Last Names (src/vf2_last_names.py): the rules, the pool, the record, and giving a family's living members their last
names in a closed game's saves and logs -- the Virtual Villagers patcher's Last Names (v1.35.101: tests/
test_last_names*.py, test_random_last_names.py) on Virtual Families 2.

Every save here is a temp copy of a real save fixture (tests/fixtures/vf2_saves). No owner save is ever opened.
"""
from __future__ import annotations

import gzip
import random
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_copy_slot as cs  # noqa: E402
import vf2_family_history as FH  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as L  # noqa: E402
import vf2_move_slot as ms  # noqa: E402
import vf2_rename_family as rf  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
WHEN = datetime(2026, 11, 29, 12, 0, 0)

ELSA = ("Elsa", 26, 35, "Female")
PAULOLO = ("Paulolo", 24, 1, "Male")
MERLINO = ("Merlino", 29, 1, "Male")
LOLA = ("Lola", 48, 9, "Female")
SNAP = ("Snap", 11, 48, "Male")


class NoGame:
    def find_game(self, save_folder_name):
        return []

    def suspend(self, pid, exe_name):
        raise AssertionError("no game is running")

    def resume(self, handle):
        pass


class Running(NoGame):
    def find_game(self, save_folder_name):
        return [(4242, save_folder_name + ".exe")]


def fixture(name: str) -> bytes:
    return gzip.decompress((FIX / name).read_bytes())


@pytest.fixture
def folder(tmp_path):
    where = tmp_path / "Virtual Families 2"
    where.mkdir()
    (where / r.save_file_name(0)).write_bytes(fixture("settings_slot0.ldw.gz"))
    (where / r.save_file_name(1)).write_bytes(fixture("one_generation_slot3.ldw.gz"))
    return where


def snapshot(folder: Path) -> dict:
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()
            and "Backups" not in p.relative_to(folder).parts}


def give(folder, chosen, record=None, processes=None, slot=1):
    return L.give_last_names(folder, slot, chosen, record or L.Record(), processes=processes or NoGame(), now=WHEN)


# ===================================================================== the pool
def test_the_pool_is_the_owners_list_then_the_villagers_games_names():
    assert len(L.OWNER_NAMES) == 101 and len(set(L.OWNER_NAMES)) == 101
    assert L.OWNER_NAMES[0] == "Humphrey"                                  # honouring the creators
    assert "Calpurnica" in L.OWNER_NAMES and "Campagnia" in L.OWNER_NAMES   # kept as the owner typed them
    assert len(L.VV_NAMES) == 50 and {"Akikai", "Wikimak", "Tokidoki", "Kenobi"} <= set(L.VV_NAMES)
    assert L.POOL == tuple(dict.fromkeys(L.OWNER_NAMES + L.VV_NAMES))
    assert L.POOL[:101] == L.OWNER_NAMES and len(L.POOL) == len(set(L.POOL))
    assert all(L.usable_last_name(n) is None for n in L.POOL)


# ===================================================================== names
@pytest.mark.parametrize("name, parts", [
    ("Ann", ("Ann", "", "")),
    ("Ann Lee", ("Ann", "Lee", "")),
    ("Mary Ann Lee", ("Mary Ann", "Lee", "")),
    ("Ann Lee II", ("Ann", "Lee", "II")),
    ("Ann II", ("Ann", "", "II")),
    ("Ann Lee III IV", ("Ann", "Lee", "III IV")),
])
def test_split_name(name, parts):
    assert L.split_name(name) == parts


def test_a_whole_name_has_no_last_name():
    assert L.split_name("Mary Ann", {"Mary Ann"}) == ("Mary Ann", "", "")
    assert L.with_last("Mary Ann", "Lee", {"Mary Ann"}) == "Mary Ann Lee"
    assert L.with_last("Mary Ann II", "Lee", {"Mary Ann"}) == "Mary Ann Lee II"


def test_with_last_replaces_and_keeps_the_numeral():
    assert L.with_last("Ann", "Lee") == "Ann Lee"
    assert L.with_last("Ann Lee", "Bo") == "Ann Bo"
    assert L.with_last("Ann Lee II", "Bo") == "Ann Bo II"
    assert L.with_last("Ann Lee", "") == "Ann"


@pytest.mark.parametrize("last, ok", [
    ("Lee", True), ("Élodie", True), ("日本", True), ("", False), ("Two words", False), ("Tab\there", False),
    ("100%", False), ("Lee...", False), ("Lee…", False), ("C1\x85x", False), ("A" * 16, True), ("A" * 17, False),
])
def test_usable_last_names(last, ok):
    assert (L.usable_last_name(last) is None) == ok


def test_append_only_if_the_whole_name_fits():
    """ROOM is 18 bytes as stored (the Details box's GetText(.., 13h)): exactly 18 fits, 19 does not; a Latin-1 letter
    is one byte, any other character its UTF-8 bytes."""
    assert L.ROOM == 18
    assert L.appended("Ann", "Lee") == "Ann Lee"
    assert L.appended("A" * 13, "Lee") == "A" * 13 + " Lee"             # 17 bytes
    assert L.appended("A" * 14, "Lee") == "A" * 14 + " Lee"             # 18 bytes
    assert L.appended("A" * 15, "Lee") == "A" * 15                      # 19 bytes: kept as it is
    assert L.appended("Élodie", "Ñúñez") == "Élodie Ñúñez"              # 12 bytes (Windows-1252)
    assert L.appended("日本日本", "日本") == "日本日本"                   # 12 + 1 + 6 = 19 bytes: kept
    assert L.appended("日本日本", "Lee") == "日本日本 Lee"                # 16 bytes


def test_a_name_that_has_a_last_name_or_is_a_short_form_keeps_it():
    assert L.appended("Ann Smith", "Lee") == "Ann Smith"                # the player typed a last name
    assert L.appended("Maximilianus F...", "Lee") == "Maximilianus F..."  # a long name's short form
    assert L.appended("Ann", "") == "Ann"
    assert L.appended("Ann", "Not one") == "Ann"


# ===================================================================== the rules
def test_decide_an_own_rule_always_wins():
    assert L.decide("mother", None, "father", True) == "mother"
    assert L.decide(None, "list", "father", False) == "list"
    assert L.decide("random", "random", "mother", False) == "random"      # both agree
    assert L.decide("father", "mother", "village", True) == "father"      # disagree: the coin
    assert L.decide("father", "mother", "village", False) == "mother"
    assert L.decide(None, None, "village", True) == "village"             # neither: the family's
    assert L.decide(None, None, None, True) == "father"                   # nothing recorded: From the father


def test_the_coin_is_fair_over_many_births():
    rng = random.Random(7)
    picks = Counter(L.decide("father", "mother", None, rng.random() < 0.5) for _ in range(4000))
    assert 1800 < picks["father"] < 2200


def test_father_and_mother_never_fall_back_to_the_other_parent():
    rng = random.Random(1)
    assert L.birth_last_name("father", "Lee", "Bo", True, "Cid", set(), rng) == "Lee"
    assert L.birth_last_name("father", "", "Bo", True, "Cid", set(), rng) == ""      # the father has none: none
    assert L.birth_last_name("mother", "Lee", "Bo", True, "Cid", set(), rng) == "Bo"
    assert L.birth_last_name("mother", "Lee", "", True, "Cid", set(), rng) == ""      # the mother has none: none


def test_an_unknown_father_leaves_the_mothers():
    rng = random.Random(1)
    assert L.birth_last_name("father", "", "Bo", False, "Cid", set(), rng) == "Bo"
    assert L.birth_last_name("random", "", "Bo", False, "Cid", set(), rng) == "Bo"


def test_fifty_fifty_is_a_coin_for_each_child_and_one_parents_when_only_one_has_one():
    rng = random.Random(3)
    picks = Counter(L.birth_last_name("random", "Lee", "Bo", True, "Cid", set(), rng) for _ in range(4000))
    assert set(picks) == {"Lee", "Bo"} and 1800 < picks["Lee"] < 2200
    assert L.birth_last_name("random", "Lee", "", True, "Cid", set(), rng) == "Lee"
    assert L.birth_last_name("random", "", "Bo", True, "Cid", set(), rng) == "Bo"
    assert L.birth_last_name("random", "", "", True, "Cid", set(), rng) == ""


def test_random_from_the_list_draws_every_name_that_fits_equally():
    rng = random.Random(5)
    picks = Counter(L.birth_last_name("list", "Lee", "Bo", True, "Cid", set(), rng) for _ in range(len(L.POOL) * 200))
    assert set(picks) == set(L.POOL)
    assert max(picks.values()) < 2.0 * min(picks.values())
    # a long first name: only the names that fit are drawn
    long_first = "A" * 10                                              # 11 bytes with the space: 7 left
    drawn = {L.birth_last_name("list", "", "", True, long_first, set(), rng) for _ in range(3000)}
    assert drawn == {n for n in L.POOL if L.size(n) <= 7}
    assert L.birth_last_name("list", "", "", True, "A" * 17, set(), rng) == ""        # nothing fits


def test_random_from_the_used_names():
    rng = random.Random(9)
    used = {"Lee", "Bo", "Cavendish"}
    picks = Counter(L.birth_last_name("village", "", "", True, "Cid", used, rng) for _ in range(3000))
    assert set(picks) == used
    # only names that fit; none fits: the pool (as Random from the list)
    assert {L.birth_last_name("village", "", "", True, "A" * 12, used, rng) for _ in range(200)} == {"Lee", "Bo"}
    assert L.birth_last_name("village", "", "", True, "Cid", set(), rng) in L.POOL
    assert L.birth_last_name("village", "", "", True, "Cid", {"Two words"}, rng) in L.POOL


def test_an_arrival_draws_from_the_pool():
    rng = random.Random(11)
    picks = {L.arrival_last_name("Cid", rng) for _ in range(6000)}
    assert picks == set(L.POOL)
    assert L.arrival_last_name("A" * 17, rng) == ""


# ===================================================================== the record
def test_the_record_round_trips_and_keeps_lines_it_does_not_know():
    rec = L.Record("mother", {("Ann Lee", 3, 4, "Female"): "list", ("Bob", 7, 8, "Male"): "village"},
                   {"Mary Ann"}, {"Lee", "Bo"}, ["later\tline"])
    data = L.render_record(rec)
    text = data.decode("utf-8")
    assert text.startswith("VF2 LAST NAMES v1\nrule\tmother\n")
    assert "person\tAnn Lee\t3\t4\tF\tlist\n" in text and "person\tBob\t7\t8\tM\tvillage\n" in text
    assert "whole\tMary Ann\n" in text and "used\tBo\n" in text and "later\tline\n" in text
    back = L.parse_record(text)
    assert back == rec


def test_a_record_without_a_rule_is_from_the_father():
    assert L.parse_record("VF2 LAST NAMES v1\n").family_rule == "father"
    assert L.Record().family_rule == "father"


def test_a_damaged_or_foreign_record_is_empty_and_bad_lines_are_left_out():
    assert L.parse_record("VVFP LAST NAMES v1 game=1\nrule\tmother\n") == L.Record()
    assert L.parse_record("") == L.Record()
    rec = L.parse_record("VF2 LAST NAMES v1\nrule\tsideways\nperson\tAnn\tx\t4\tF\tlist\nperson\tBo\t1\t2\tF\tnone\n"
                         "used\tTwo words\nwhole\t\n")
    assert rec == L.Record()


def test_two_lines_for_one_person_that_disagree_give_none():
    rec = L.parse_record("VF2 LAST NAMES v1\nperson\tAnn\t3\t4\tF\tlist\nperson\tAnn\t3\t4\tF\tmother\n"
                         "person\tBob\t1\t2\tM\tlist\nperson\tBob\t1\t2\tM\tlist\n")
    assert rec.own == {("Bob", 1, 2, "Male"): "list"}


def test_the_record_lives_in_the_slots_own_folder(folder):
    assert L.record_path(folder, 3) == (folder / "Virtual Families 2 Patcher" / "Save 3" / "Data" / "Last Names"
                                        / "Virtual Families 2 Last Names - Save 3.dat")
    assert sb.file_slot(L.record_path(folder, 3).relative_to(folder)) == 3


def test_used_names_are_only_ever_added(folder):
    path = L.record_path(folder, 1)
    path.parent.mkdir(parents=True)
    path.write_bytes(L.render_record(L.Record(used={"Lee", "Bo"})))
    change = L.write_record(folder, 1, L.Record(used={"Cid"}))
    assert L.parse_record(change.updated.decode("utf-8")).used == {"Lee", "Bo", "Cid"}


# ===================================================================== the family
def test_the_family_and_who_arrived(folder):
    fam = L.read_family(folder, 1)
    hows = {m.key: m.how for m in fam.members}
    assert hows[ELSA] == "founder" and hows[PAULOLO] == "married in" and hows[MERLINO] == "born"
    m = next(m for m in fam.members if m.key == LOLA)
    assert (m.father, m.mother) == (PAULOLO, ELSA)


def test_the_proposal_by_the_family_rule(folder):
    fam = L.read_family(folder, 1)
    by_father = L.proposed(fam, L.Record())
    founders = by_father[ELSA], by_father[PAULOLO]
    assert all(n in L.POOL for n in founders)
    assert {by_father[k] for k in (MERLINO, LOLA, SNAP)} == {by_father[PAULOLO]}
    by_mother = L.proposed(fam, L.Record("mother"))
    assert {by_mother[k] for k in (MERLINO, LOLA, SNAP)} == {by_mother[ELSA]}
    assert L.proposed(fam, L.Record()) == by_father                       # the same each time


def test_an_own_rule_beats_the_family_rule_and_a_last_name_carried_stays(folder):
    fam = L.read_family(folder, 1)
    rec = L.Record("father", {ELSA: "mother", PAULOLO: "mother"})        # both parents agree: From the mother
    got = L.proposed(fam, rec)
    assert got[LOLA] == got[ELSA]
    rec = L.Record("father", {PAULOLO: "list"})                            # the father's own: from the list
    got = L.proposed(fam, rec)
    assert all(got[k] in L.POOL for k in (MERLINO, LOLA, SNAP))


def test_disagreeing_parents_give_either_ones_rule(folder):
    fam = L.read_family(folder, 1)
    got = L.proposed(fam, L.Record("random", {ELSA: "mother", PAULOLO: "father"}))
    for k in (MERLINO, LOLA, SNAP):
        assert got[k] in (got[ELSA], got[PAULOLO])


def test_from_the_father_gives_nothing_when_the_father_has_no_last_name(folder):
    fam = L.read_family(folder, 1)
    # the father's own name is too long for any last name: he has none, so his children have none
    for m in fam.members:
        if m.key == PAULOLO:
            m.name = "Paulolopaulolopa"                                    # 16 bytes: nothing fits after it
    got = L.proposed(fam, L.Record("father"))
    assert all(got[k] == "" for k in (MERLINO, LOLA, SNAP))


def test_an_adopted_child_takes_the_familys_last_name():
    # the owner, 2026-12-03: the name the couple's baby would get, else the founder's, else the head's
    rng = random.Random(3)
    assert L.adopted_last_name("father", "Lee", "Bo", True, True, ("Bo",), "Gus", set(), rng) == "Lee"
    assert L.adopted_last_name("mother", "Lee", "Bo", True, True, ("Lee",), "Gus", set(), rng) == "Bo"
    assert L.adopted_last_name("father", "", "Bo", True, True, ("Ray", "Bo"), "Gus", set(), rng) == "Ray"
    assert L.adopted_last_name("father", "", "", False, False, ("", "Bo"), "Gus", set(), rng) == "Bo"
    assert L.adopted_last_name("list", "", "", False, False, (), "Gus", set(), rng) == "", "no couple: no draw"
    ann, bob, gus, ida = ("Ann Bo", 3, 4, "Female"), ("Bob Lee", 7, 8, "Male"), ("Gus", 9, 9, "Male"),         ("Ida Kay", 9, 8, "Female")
    member = lambda key, how, father=None, mother=None, family=(): L.Member(
        key, key[0], key[0], 0, key[3], key[1], key[2], 5, father, mother, how, family=family)
    fam = L.Family(Path("."), 1, [member(ann, "founder"), member(bob, "married in"),
                                  member(gus, "adopted", bob, ann, (ann,)),
                                  member(ida, "adopted", None, None, (ann,))], {}, b"")
    got = L.proposed(fam, L.Record())
    assert got[gus] == "Lee" and got[ida] == "Bo", "the father's; with no couple, the founder's"
    assert L.proposed(fam, L.Record("mother"))[gus] == "Bo"
    fam.members[1].name = "Bobbobbobbobbobbo"                              # the father has none (nothing fits)
    assert L.proposed(fam, L.Record("father"))[gus] == "Bo", "none by the rule: the founder's"


def test_an_adopted_childs_fallback_is_the_adopting_generations_head(monkeypatch, tmp_path):
    """Codex review of #573: village.couples is keyed by the save's record generation (the child's seat "g2.c0"), not
    by the display generation (one more). A generation-2 head Ann Bo, a husband and a founder with no last name: the
    adopted child's suggestion is "Bo", never empty."""
    from types import SimpleNamespace as NS
    people = {
        0: gen.Person(0, "Zed", 1, 1, "Male", alive=False, gone="died", generation=1, seat="g1.p1"),
        1: gen.Person(1, "Ann Bo", 3, 4, "Female", alive=True, generation=2, seat="g1.c0", father=0),
        2: gen.Person(2, "Bob", 7, 8, "Male", alive=True, generation=2, seat="g2.p2", arrived=True, how="Married in"),
        3: gen.Person(3, "Gus", 9, 9, "Male", alive=True, generation=3, seat="g2.c0", father=2, mother=1),
    }
    for pid, p in people.items():
        p.slot = pid
    people[3].adopted = True
    village = NS(people=people, couples={1: [0], 2: [1, 2]})
    home = [NS(slot=p.slot, head=p.head, body=p.body, gender=0 if p.sex == "Male" else 1, name=p.name, age_years=30)
            for p in people.values() if p.alive]
    save_file = tmp_path / "save.ldw"
    save_file.write_bytes(b"x")
    monkeypatch.setattr(L.rename, "save_path", lambda folder, slot: save_file)
    monkeypatch.setattr(L.reader, "parse_family_save", lambda data: NS(household=lambda: home))
    monkeypatch.setattr(L.gen, "load_village", lambda folder, slot: village)
    fam = L.read_family(tmp_path, 1)
    gus = next(m for m in fam.members if m.how == "adopted")
    assert gus.family == (("Zed", 1, 1, "Male"), ("Ann Bo", 3, 4, "Female"))
    fam.members[[m.name for m in fam.members].index("Bob")].name = "Bobbobbobbobbobbo"     # no last name fits him
    assert L.proposed(fam, L.Record("father"))[gus.key] == "Bo"


# ===================================================================== giving last names
def test_giving_last_names_renames_the_save_the_tree_and_the_parents_fields(folder):
    chosen = {ELSA: "Lee", PAULOLO: "Bo", MERLINO: "Bo", LOLA: "Bo"}
    result = give(folder, chosen)
    assert result.backup is not None and result.backup.backup_folder.name.endswith("(before last names)")
    save = r.read_family_save(folder / r.save_file_name(1))
    names_now = {v.slot: v.name for v in save.household()}
    assert names_now[0] == "Elsa Lee" and names_now[1] == "Paulolo Bo" and names_now[2] == "Merlino Bo"
    assert names_now[3] == "Pierur"                                       # not chosen: unchanged
    g = save.family_tree.generations[0]
    assert (g.parent1.name, g.parent2.name) == ("Elsa Lee", "Paulolo Bo")
    assert [c.name for c in g.children][:1] == ["Merlino Bo"] and g.children[4].name == "Lola Bo"
    assert all(v.mother_name == "Elsa Lee" for v in save.household() if v.slot >= 2)
    assert all(v.father_name == "Joey" for v in save.household() if v.slot >= 2)   # the game's own stand-in
    rec = L.read_record(folder, 1)
    assert {"Lee", "Bo"} <= rec.used


def test_restore_saves_lists_the_backup_with_its_label(folder):
    result = give(folder, {ELSA: "Lee"})
    found = sb.list_backups(folder)
    assert [b.path for b in found] == [result.backup.backup_folder]
    assert found[0].before_last_names and found[0].label.endswith("(before last names)")
    assert sb.file_slot(Path("Virtual Families 21.ldw")) == 1


def test_nothing_else_in_the_save_changes(folder):
    before = (folder / r.save_file_name(1)).read_bytes()
    give(folder, {SNAP: "Bo"})
    after = (folder / r.save_file_name(1)).read_bytes()
    diff = [i for i in range(len(before)) if before[i] != after[i]]
    vbase = r.gs_to_file(r.GS_VILLAGERS) + 7 * r.VILLAGER_RECORD_SIZE + 0x08 + 0x10
    tree = r.gs_to_file(r.GS_FAMILY_TREE) + 4 + 0x1B8 + 5 * r.PEEP_RECORD_SIZE
    allowed = set(range(vbase, vbase + 25)) | set(range(tree, tree + 25))
    assert diff and set(diff) <= allowed


def test_refused_while_the_game_runs(folder):
    before = snapshot(folder)
    with pytest.raises(L.LastNamesError, match="running"):
        give(folder, {ELSA: "Lee"}, processes=Running())
    assert snapshot(folder) == before


def test_a_second_run_has_nothing_to_do(folder):
    give(folder, {ELSA: "Lee"})
    with pytest.raises(L.NothingToDo):
        give(folder, {("Elsa Lee", 26, 35, "Female"): "Lee"}, L.read_record(folder, 1))


def test_a_name_that_would_not_fit_is_refused_and_nothing_changes(folder):
    before = snapshot(folder)
    assert L.size("Merlino Stroustrup") == 18                             # exactly the room: fits
    with pytest.raises(L.LastNamesError, match="longer than the 18 bytes"):
        give(folder, {ELSA: "Lee", MERLINO: "Stroustrupp"})               # 19 bytes: refused, nothing changes
    assert snapshot(folder) == before


def test_a_failure_part_way_puts_every_file_back(folder, monkeypatch):
    logs = gen.slot_root(folder, 1) / "Logs" / "Family History"
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(FH.log_bytes(LOG))
    before = snapshot(folder)
    real = rf._write_atomically
    calls = []

    def failing(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disk full")
        real(path, data)
    monkeypatch.setattr(rf, "_write_atomically", failing)
    with pytest.raises(L.LastNamesError, match="every file was put back"):
        give(folder, {ELSA: "Lee", LOLA: "Lee"})
    monkeypatch.undo()
    assert snapshot(folder) == before


def test_only_the_rules_need_no_backup(folder):
    result = give(folder, {}, L.Record("mother", {ELSA: "list"}))
    assert result.backup is None and not result.renames
    rec = L.read_record(folder, 1)
    assert rec.rule == "mother" and rec.own == {ELSA: "list"}


def test_an_own_rule_follows_its_person_when_they_are_renamed(folder):
    give(folder, {ELSA: "Lee"}, L.Record(own={ELSA: "mother"}))
    assert L.read_record(folder, 1).own == {("Elsa Lee", 26, 35, "Female"): "mother"}


def test_a_rename_carries_the_original_looks_and_gender_presentation_files(folder):
    import vf2_looks_files as LF
    elsa, paulolo = b"Elsa".hex().upper(), b"Paulolo".hex().upper()
    files = {}
    for kind, magic in LF.KINDS:
        p = LF.path(folder, 1, kind)
        p.parent.mkdir(parents=True, exist_ok=True)
        files[kind] = p
        p.write_bytes(f"{magic}\r\nGame: VF2\r\nFounder: {elsa}\r\nP 0 {elsa} 1 0\r\nP 1 {paulolo} 0 1\r\n"
                      f"P -1 {elsa} 0 0\r\n".encode("ascii"))
    give(folder, {ELSA: "Lee"})
    lee = b"Elsa Lee".hex().upper()
    for kind, magic in LF.KINDS:
        assert files[kind].read_bytes() == (f"{magic}\r\nGame: VF2\r\nFounder: {lee}\r\nP 0 {lee} 1 0\r\n"
                                            f"P 1 {paulolo} 0 1\r\nP -1 {elsa} 0 0\r\n").encode("ascii")


def test_a_rename_carries_the_head_look_and_sex_changes_files(folder):
    """Head Look (vf2headlook_b200.dll) keys each person by slot and stored name as Original Looks does, and the Sex
    Changes file (vf2gender_b200.dll) names each person by stored name: a rename carries both, written and listed
    with the rename's other files."""
    import vf2_looks_files as LF
    import vf2_sex_changes as SC
    elsa, paulolo, lee = b"Elsa".hex().upper(), b"Paulolo".hex().upper(), b"Elsa Lee".hex().upper()
    head = LF.path(folder, 1, "Head Look")
    head.parent.mkdir(parents=True, exist_ok=True)
    head.write_bytes(f"VFP HEAD LOOK 1\r\nGame: VF2\r\nFounder: {elsa}\r\nP 0 {elsa} 2\r\nP 1 {paulolo} 0\r\n"
                     f"P -1 {elsa} 1\r\n".encode("ascii"))
    sex = SC.path(folder, 1)
    sex.parent.mkdir(parents=True, exist_ok=True)
    sex.write_bytes(b"M\tF\tElsa\r\nF\tM\tPaulolo\r\n")
    result = give(folder, {ELSA: "Lee"})
    assert head.read_bytes() == (f"VFP HEAD LOOK 1\r\nGame: VF2\r\nFounder: {lee}\r\nP 0 {lee} 2\r\nP 1 {paulolo} 0\r\n"
                                 f"P -1 {elsa} 1\r\n").encode("ascii")
    assert sex.read_bytes() == b"M\tF\tElsa Lee\r\nF\tM\tPaulolo\r\n"
    assert SC.changed_names(folder, 1) == {"Elsa Lee", "Paulolo"}
    assert {head, sex} <= set(result.changed)


def test_a_sex_changes_line_follows_only_a_certain_new_name():
    """A Sex Changes line names a stored name, no slot: it takes the new name only when every rename of that name
    agrees and nobody living still has the old one; any other line, and every other byte, stays."""
    import vf2_looks_files as LF
    people = {(0, b"Ann"): b"Ann Lee", (1, b"Ann"): b"Ann Bo", (2, b"Bob"): b"Bob Lee", (3, b"Cy"): b"Cy Lee"}
    raw = b"M\tF\tAnn\r\nF\tM\tBob\r\nM\tF\tCy\r\nM\tF\tDee\r\nnot a line\r\nF\tM\tBob"
    assert LF.carry_sex_changes(raw, people, still_named={b"Cy"}) == \
        b"M\tF\tAnn\r\nF\tM\tBob Lee\r\nM\tF\tCy\r\nM\tF\tDee\r\nnot a line\r\nF\tM\tBob Lee"
    departed = {("Dee Ray", 1, 2, "Female"): b"Dee Ray"}
    assert LF.carry_sex_changes(b"M\tF\tDee\r\n", {}, set(), departed, whole=lambda s: s + " Ray") == \
        b"M\tF\tDee Ray\r\n"
    assert LF.carry_sex_changes(raw, {}, set()) == raw


def test_two_members_who_look_the_same_cannot_have_their_own_rule(folder):
    fam = L.read_family(folder, 1)
    twin = next(m for m in fam.members if m.key[0] == "Pierur")
    other = next(m for m in fam.members if m.key[0] == "Stephor")
    assert twin.key[1:] == other.key[1:]                                   # triplets with the same looks ...
    assert not L.indistinguishable(fam.members)                            # ... but their own names: no clash


def test_a_short_form_member_gets_no_last_name(folder):
    fam = L.read_family(folder, 1)
    m = fam.members[0]
    m.stored = "Elsa Maximilia..."
    assert "short form" in L.name_problem(m, "Lee", set())


# ===================================================================== the logs
LOG = (
    "Family: Lori (Save 1)\n"
    "[2026-10-24 12:34:56] Marriage 1\n"
    "  Family member: Elsa\n    Age: 26\n    Sex: Female\n    Head: 26\n    Body: 35\n"
    "  Married: Paulolo\n    Age: 27\n    Sex: Male\n    Head: 24\n    Body: 1\n"
    "  Current spouse of Elsa: Paulolo\n  Generation: 1\n\n"
    "[2026-10-24 12:40:00] Birth 1\n"
    "  Child: Lola\n    Sex: Female\n    Head: 48\n    Body: 9\n"
    "  Mother: Elsa\n    Head: 26\n    Body: 35\n"
    "  Father: Paulolo\n    Head: 24\n    Body: 1\n"
    "  Born as: Single birth\n  Generation: 1\n\n"
    "[2026-10-24 13:00:00] Death 1\n"
    "  Name: Lola\n  Age at death: 3\n  Sex: Female\n  Cause of death: Disease\n  Head: 1\n  Body: 2\n"
    "  Family role: Child\n  Generation: 1\n  Current spouse of Elsa: Paulolo\n\n"
    "[2026-10-24 13:10:00] Evict Family 1\n  Family members: Elsa, Paulolo, Merlino\n  Generation: 1\n\n"
    "[2026-10-24 13:20:00] Renamed 1\n  Old name: Snappy\n  New name: Snap\n  Age: 4\n  Sex: Male\n  Head: 11\n"
    "  Body: 48\n  Generation: 1\n\n"
).replace("\n", "\r\n")


def test_every_log_record_of_a_renamed_member_follows_them(folder):
    logs = gen.slot_root(folder, 1) / "Logs" / "Family History"
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(FH.log_bytes(LOG))
    give(folder, {ELSA: "Lee", PAULOLO: "Bo", LOLA: "Bo", SNAP: "Bo"})
    text = FH.log_text((logs / "Family History 1.txt").read_bytes())
    assert text.startswith("Family: Lori (Save 1)\r\n")                     # the player's name: not a member's
    assert "  Family member: Elsa Lee\r\n" in text and "  Married: Paulolo Bo\r\n" in text
    assert text.count("  Current spouse of Elsa Lee: Paulolo Bo\r\n") == 2
    assert "  Child: Lola Bo\r\n" in text and "  Mother: Elsa Lee\r\n" in text and "  Father: Paulolo Bo\r\n" in text
    # another Lola, with other looks, died: a dead family member keeps her name
    assert "  Name: Lola\r\n  Age at death: 3\r\n" in text
    assert "  Family members: Elsa Lee, Paulolo Bo, Merlino\r\n" in text
    assert "  Old name: Snappy\r\n  New name: Snap Bo\r\n" in text            # the earlier name stays history
    # no line of the earlier records added or removed; then (the owner, 2026-12-06: "everything is important and must
    # be logged for everything") one Renamed record per person renamed, numbered after the log's own Renamed 1
    earlier, added = text[:text.index("] Renamed 2\r\n")], text[text.index("] Renamed 2\r\n"):]
    assert earlier.count("\r\n") == LOG.count("\r\n")
    assert [int(n) for n in re.findall(r"\] Renamed (\d+)\r\n", added)] == [2, 3, 4, 5]
    assert added.count("  How: Last Names window\r\n") == 4
    assert re.search(r"  Old name: Elsa\r\n  New name: Elsa Lee\r\n  Age: \d+\r\n  Sex: Female\r\n  Head: 26\r\n"
                     r"  Body: 35\r\n", added)
    assert "  Old name: Snap\r\n  New name: Snap Bo\r\n" in added and added.endswith("  Generation: 1\r\n\r\n")


def test_no_log_no_record_and_nothing_renamed_no_record(folder):
    """Without a Family History log nothing is made up; a rule kept with no rename writes no record."""
    give(folder, {ELSA: "Lee"})
    assert not (gen.slot_root(folder, 1) / "Logs").exists()
    fam = L.read_family(folder, 1)
    changes = L.with_renamed_records([], folder, 1, L.renamed_fields(fam, {}), "Last Names window", datetime.now())
    assert changes == []


def test_a_name_two_people_share_is_renamed_only_where_the_looks_tell(folder):
    """The log knows a second Lola (the one who died, other looks): a line that names "Lola" by name alone is left
    as it is; the lines that give her looks follow her."""
    fam = L.read_family(folder, 1)
    fam.known_names.setdefault("Lola", set()).add(("Lola", 1, 2, "Female"))
    assert "Lola" not in L._plain_names(fam, {LOLA: "Lola Bo"})
    assert L._plain_names(fam, {ELSA: "Elsa Lee"}) == {"Elsa": "Elsa Lee"}
    log = LOG.replace("Merlino", "Lola")                     # "Family members" now names a Lola by name alone
    text = L.renamed_log(log, {LOLA: "Lola Bo"}, L._plain_names(fam, {LOLA: "Lola Bo"}))
    assert "  Child: Lola Bo\r\n" in text and "  Family members: Elsa, Paulolo, Lola\r\n" in text


def test_a_translated_sex_word_still_matches_by_name_and_looks():
    log = LOG.replace("Sex: Female", "Sex: Femme")
    text = L.renamed_log(log, {LOLA: "Lola Bo"}, {})
    assert "  Child: Lola Bo\r\n" in text


# ===================================================================== the slot's other files
def _children_file(folder, data, kids):
    path = gen.children_sidecar_path(folder, 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gen.make_children_sidecar(data, 1, 0, 1, kids))
    return path


def test_every_sidecar_is_rekeyed_and_an_extra_childs_name_follows(folder):
    data = (folder / r.save_file_name(1)).read_bytes()
    snap = r.parse_family_save(data).villager(7)
    path = _children_file(folder, data, [gen.ExtraChild(7, 0, "alive", snap.head, snap.body, snap.age_units, "Snap")])
    give(folder, {SNAP: "Bo"})
    after = gen.read_children_sidecar(path.read_bytes())
    new_save = (folder / r.save_file_name(1)).read_bytes()
    assert after is not None and after.save_hash == gen.fnv1a64(new_save) and after.save_size == len(new_save)
    assert after.children[0].name == "Snap Bo"


def test_the_family_tree_makers_edits_follow(folder):
    where = gen.slot_root(folder, 1) / "Data" / "Family Tree"
    where.mkdir(parents=True)
    edits = where / "Virtual Families 2 Family Tree Edits - Save 1.json"
    edits.write_text('{"entries": {"Lola|48|9": {"lines": ["Lola loves cats"]}}}', encoding="utf-8")
    give(folder, {LOLA: "Bo"})
    text = edits.read_text(encoding="utf-8")
    assert '"Lola Bo|48|9"' in text and "Lola Bo loves cats" in text


def test_copy_player_slot_carries_the_record(folder):
    give(folder, {}, L.Record("mother", {ELSA: "list"}))
    plan = cs.plan_copy(folder, 1, 2, "Copy", WHEN)
    copied = [f for f in plan.files if f.source == L.record_path(folder, 1)]
    assert len(copied) == 1 and copied[0].path == L.record_path(folder, 2)
    assert L.parse_record(copied[0].data.decode("utf-8")).own == {ELSA: "list"}


def test_move_player_slot_carries_the_record(folder):
    give(folder, {}, L.Record("random"))
    plan = ms.plan_move(folder, 1, 3)
    moved = [m for m in plan.moves if m.source == L.record_path(folder, 1)]
    assert len(moved) == 1 and moved[0].target == L.record_path(folder, 3)


# ===================================================================== a record waiting to be set aside
EARLIER_RECORD = b"VF2 LAST NAMES v1\nrule\tmother\nused\tBaker\n"
WAITING_RECORD = b"VF2 LAST NAMES v1\nrule\trandom\nused\tCole\n"


def _waiting(folder: Path, slot: int = 1, numbered: tuple[int, ...] = ()) -> Path:
    """The slot as vf2lastnames_b200.dll leaves it when it could not set the earlier family's record aside."""
    live = L.record_path(folder, slot)
    live.parent.mkdir(parents=True, exist_ok=True)
    live.write_bytes(EARLIER_RECORD)
    L.waiting_path(folder, slot).write_bytes(WAITING_RECORD)
    for k in numbered:
        live.with_name(f"{live.stem} (earlier family) {k}.dat").write_bytes(f"VF2 LAST NAMES v1\nused\tN{k}\n".encode())
    return live


def test_the_waiting_file_is_the_familys_record_while_it_is_there(folder):
    """The DLL's waiting file (b200lastnames.cpp Waiting) is read and written instead of the earlier family's record
    beside it, which is never shown or written as this family's."""
    assert L.kept_path(folder, 1) == L.record_path(folder, 1) and L.waiting_state(folder, 1) is None
    live = _waiting(folder, numbered=(3, 2, 12))
    assert L.waiting_path(folder, 1) == live.with_name("Virtual Families 2 Last Names - Save 1 (waiting to be set "
                                                       "aside).dat")
    assert L.kept_path(folder, 1) == L.waiting_path(folder, 1)
    record = L.read_record(folder, 1)
    assert record.rule == "random" and record.used == {"Cole"}                  # never "mother" and "Baker"
    change = L.write_record(folder, 1, L.Record("father", used={"Dunn"}))
    assert change.path == L.waiting_path(folder, 1) and not change.created
    assert L.parse_record(change.updated.decode("utf-8")).used == {"Cole", "Dunn"}
    waits = L.waiting_state(folder, 1)
    assert waits.record == live and waits.path == L.waiting_path(folder, 1)
    assert waits.lines == ["rule\trandom", "used\tCole"]
    assert [p.name for p in waits.numbered] == [f"Virtual Families 2 Last Names - Save 1 (earlier family) {k}.dat"
                                                for k in (2, 3, 12)]


def test_giving_last_names_while_the_record_waits_writes_the_waiting_file(folder):
    """The Last Names window's Apply keeps the rules in the waiting file; the earlier family's record stays byte for
    byte."""
    live = _waiting(folder)
    give(folder, {}, L.Record("mother", {ELSA: "list"}))
    assert live.read_bytes() == EARLIER_RECORD
    kept = L.parse_record(L.waiting_path(folder, 1).read_text(encoding="utf-8"))
    assert kept.rule == "mother" and kept.own == {ELSA: "list"} and kept.used == {"Cole"}


@pytest.mark.parametrize("tool", ["copy", "move"])
def test_copy_and_move_player_slot_carry_the_waiting_files_with_the_targets_number(folder, tool):
    """The waiting file and the numbered "(earlier family)" files go with the slot like the record, each name saying
    the target's number, so the DLL finds them there."""
    _waiting(folder, numbered=(2,))
    names = ["Virtual Families 2 Last Names - Save {n}.dat",
             "Virtual Families 2 Last Names - Save {n} (waiting to be set aside).dat",
             "Virtual Families 2 Last Names - Save {n} (earlier family) 2.dat"]
    where = L.record_path(folder, 1).parent
    if tool == "copy":
        plan = cs.plan_copy(folder, 1, 2, "Copy", WHEN)
        pairs = {f.source: f.path for f in plan.files}
        target = 2
    else:
        plan = ms.plan_move(folder, 1, 3)
        pairs = {m.source: m.target for m in plan.moves}
        target = 3
    there = L.record_path(folder, target).parent
    for name in names:
        assert pairs[where / name.format(n=1)] == there / name.format(n=target)
    assert L.kept_path(folder, 1) == L.waiting_path(folder, 1)


def test_two_people_who_swap_last_names_each_keep_their_own(folder):
    """Two family members of one first name, sex and looks whose last names are swapped: every reference is renamed
    from the save as it was read, never twice (Codex review of #553)."""
    data = bytearray((folder / r.save_file_name(1)).read_bytes())
    vbase = r.gs_to_file(r.GS_VILLAGERS)
    tree = r.gs_to_file(r.GS_FAMILY_TREE) + 4
    for slot, name in ((3, "Ann Lee"), (4, "Ann Bo")):          # Pierur and Stephor: the same looks (26, 38)
        at = vbase + slot * r.VILLAGER_RECORD_SIZE + 0x18
        data[at:at + 25] = L.game_text.field_bytes(name, 25)
        peep = tree + 0x1B8 + (slot - 2) * r.PEEP_RECORD_SIZE
        data[peep:peep + 25] = L.game_text.field_bytes(name, 25)
    members = [L.Member((n, 26, 38, "Male"), n, n, s, "Male", 26, 38, 10, PAULOLO, ELSA, "born")
               for s, n in ((3, "Ann Lee"), (4, "Ann Bo"))]
    out = r.parse_family_save(L.renamed_save(bytes(data), members, {("Ann Lee", 26, 38, "Male"): "Ann Bo",
                                                                    ("Ann Bo", 26, 38, "Male"): "Ann Lee"}))
    assert (out.villager(3).name, out.villager(4).name) == ("Ann Bo", "Ann Lee")
    kids = out.family_tree.generations[0].children
    assert (kids[1].name, kids[2].name) == ("Ann Bo", "Ann Lee")


def test_a_short_form_member_cannot_have_a_rule_of_their_own(folder, monkeypatch):
    """The game matches a parent's own rule by the name the save stores; a long name's short form is not the whole
    name the window shows, so such a rule could never apply: refused, and nothing changes (Codex review of #553)."""
    real = L.read_family

    def with_short_form(where, slot):
        fam = real(where, slot)
        fam.members[0].stored = "Elsa Maximilia..."
        return fam
    monkeypatch.setattr(L, "read_family", with_short_form)
    before = snapshot(folder)
    with pytest.raises(L.LastNamesError, match="short form"):
        give(folder, {}, L.Record(own={ELSA: "list"}))
    assert snapshot(folder) == before
