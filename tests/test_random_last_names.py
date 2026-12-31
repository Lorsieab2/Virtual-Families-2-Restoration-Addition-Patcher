"""Random last names, autofill and By generation in the Last Names window, for everyone the family tree knows
(src/vf2_tree_last_names.py's Last Names window machinery and src/vf2_tools_gui.py's window) -- the Virtual
Villagers patcher's Random last names (src/vv_last_names.py random_last_names, src/vv_fun_patcher_gui.py's
random_dialog, by_rule and fill) on Virtual Families 2's files.

The owner (2026-12-07): "add a button to automatically give a random last name to everyone in the house and previous
generations (follows the set rules) and retroactively give the entire family tree last names too", "if i set one last
name. everyone else's autofills", "i would also like to pick last names per generation, 1-30", "and for every
individual in that generation". Also the Repair Saves & Logs bug of 2026-12-07 ("After repairing, the check still
finds: Give last names to everyone in the family tree."): an heir's two Family Tree records.

Every test works on a temp copy of a real save (tests/fixtures/vf2_saves) with a fake process list; no real save,
game or process is touched.
"""
from __future__ import annotations

import gzip
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import vf2_family_history as FH  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as L  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_tree_last_names as T  # noqa: E402
from save_snapshots import without_reconciliation_reports  # noqa: E402
from test_log_tools import Processes  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
NOW = datetime(2026, 12, 7, 12, 0, 0)


def make_folder(tmp_path, fixture="ten_generations_slot4.ldw.gz"):
    where = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    where.mkdir(parents=True)
    (where / r.save_file_name(0)).write_bytes(gzip.decompress((FIX / "settings_slot0.ldw.gz").read_bytes()))
    (where / r.save_file_name(1)).write_bytes(gzip.decompress((FIX / fixture).read_bytes()))
    return where


@pytest.fixture
def folder(tmp_path):
    return make_folder(tmp_path)


def keep_rule(folder, rule):
    L.record_path(folder, 1).parent.mkdir(parents=True, exist_ok=True)
    L.record_path(folder, 1).write_bytes(L.render_record(L.Record(rule=rule)))


def snapshot(folder):
    """Every file but the read-only reconciliation's reports (save_snapshots)."""
    return without_reconciliation_reports({p: p.read_bytes() for p in folder.rglob("*") if p.is_file()})


def named(tree, name):
    return next(row for row in tree.rows if row.name == name)


def a_log(folder):
    path = gen.slot_root(folder, 1) / "Logs" / "Family History" / "Family History 1.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"Family: Test (Save 1)\r\n")
    return path


# ---------------------------------------------------------------------------
# Generations
# ---------------------------------------------------------------------------


def test_generation_numbers_on_a_real_ten_generation_save(folder):
    tree = T.read_tree(folder, 1)
    assert named(tree, "Jessiana").generation == 1 and named(tree, "Jessiana").how == "founder"
    assert named(tree, "Crimson").generation == 1 and named(tree, "Crimson").how == "married in"
    assert named(tree, "Brenina").generation == 2
    logino = [row for row in tree.rows if row.name == "Logino"]
    assert {(row.how, row.generation) for row in logino} == {("born", 2), ("married in", 2)}, \
        "a married-in spouse takes their spouse's generation"
    assert named(tree, "Pennette").generation == 3
    assert named(tree, "Jessie").generation == 10 and named(tree, "Doc").generation == 11
    assert tree.generations()[0] == 1 and max(tree.generations()) == 11


def person(pid, name, how="", father=None, mother=None, partner=None, sex="Male"):
    p = gen.Person(pid, name, 1, 1, sex=sex, father=father, mother=mother, how=how)
    p.partner = partner
    p.arrived = how == "Married in"
    return p


def test_generation_numbers_founders_spouses_and_parents_of_different_generations():
    people = {p.id: p for p in (
        person(0, "Ann", "Founder", sex="Female"),
        person(1, "Bob", "Married in", partner=0),
        person(2, "Cid", father=1, mother=0),                    # 2
        person(3, "Dee", "Married in", partner=2, sex="Female"),  # 2: her spouse's
        person(4, "Eve", father=2, mother=3, sex="Female"),      # 3
        person(5, "Fay", father=1, mother=4, sex="Female"),      # parents of generations 1 and 3: 3 + 1
    )}
    got = T.generation_numbers(people, {1: [0, 1], 2: [2, 3]})
    assert got == {0: 1, 1: 1, 2: 2, 3: 2, 4: 3, 5: 4}


# ---------------------------------------------------------------------------
# Random last names
# ---------------------------------------------------------------------------


def test_missing_gives_only_those_without_one_everyone_replaces(folder):
    tree = T.read_tree(folder, 1)
    have = {named(tree, "Jessiana").id: "Lee", named(tree, "Crimson").id: "Bo"}
    current = {row.id: have.get(row.id, "") for row in tree.rows}
    missing, unfit = T.random_last_names(tree, 7, "missing", False, current)
    assert not unfit
    assert not set(have) & set(missing), "a person who has a last name keeps it"
    assert set(missing) == {row.id for row in tree.rows if not row.problem} - set(have)
    everyone, _ = T.random_last_names(tree, 7, "everyone", False, current)
    assert set(have) <= set(everyone) and all(everyone[i] != have[i] for i in have), "replaced, by another name"
    assert all(n in L.POOL for n in everyone.values())


def test_the_dead_and_earlier_generations_are_included(folder):
    tree = T.read_tree(folder, 1)
    got, _ = T.random_last_names(tree, 3, "missing", False)
    dead = [row for row in tree.rows if not row.alive]
    assert dead and all(row.id in got for row in dead)
    assert named(tree, "Jessiana").id in got, "the dead founder of generation 1"


def test_the_same_seed_gives_the_same_names_another_seed_others(folder):
    tree = T.read_tree(folder, 1)
    first, _ = T.random_last_names(tree, 1234, "missing", False)
    assert T.random_last_names(T.read_tree(folder, 1), 1234, "missing", False)[0] == first
    assert T.random_last_names(tree, 1235, "missing", False)[0] != first


def test_each_family_shares_one_name_children_follow_their_parents_new_names(folder):
    tree = T.read_tree(folder, 1)
    by_id = tree.by_id
    got, unfit = T.random_last_names(tree, 99, "everyone", True)
    assert not unfit
    born = [row for row in tree.rows if row.how == "born" and row.father is not None]
    assert born
    for row in born:
        assert got[row.id] == got[row.father], f"{row.name}: the father's NEW name (From the father)"
    spouses = {got[row.id] for row in tree.rows if row.how in ("founder", "married in")}
    assert len(spouses) > 5, "founders and married-in spouses draw from the list"
    each, _ = T.random_last_names(tree, 99, "everyone", False)
    assert sum(each[row.id] == each[row.father] for row in born) < len(born) / 2, "fully random per person"
    assert by_id


def test_the_parents_own_rules_and_the_family_rule(folder):
    keep_rule(folder, "mother")
    tree = T.read_tree(folder, 1)
    got, _ = T.random_last_names(tree, 5, "everyone", True)
    for row in tree.rows:
        if row.how == "born" and row.mother is not None:
            assert got[row.id] == got[row.mother], row.name


def test_an_adopted_child_takes_the_familys_name(folder):
    tree = T.read_tree(folder, 1)
    star = named(tree, "Star")
    assert star.how == "adopted"
    got, _ = T.random_last_names(tree, 11, "everyone", True)
    assert got[star.id] == got[star.father], "adopted_last_name: the couple's rule (From the father)"
    # no couple recorded: the founder's last name
    star.father = star.mother = None
    got, _ = T.random_last_names(tree, 11, "everyone", True)
    assert got[star.id] == got[named(tree, "Jessiana").id]


def test_names_that_do_not_fit_are_listed(folder, monkeypatch):
    monkeypatch.setattr(L, "POOL", ("Abcdefghijklmno",))      # 15 bytes: too long after a first name at home
    tree = T.read_tree(folder, 1)
    got, unfit = T.random_last_names(tree, 1, "missing", False)
    at_home = {row.id for row in tree.rows if row.member is not None}
    assert set(unfit) == at_home and at_home, "the 18 bytes a name keeps at home"
    assert named(tree, "Jessiana").id in got, "the dead may have a long name (kept whole in the Names file)"


def test_a_typed_box_is_never_replaced(folder):
    tree = T.read_tree(folder, 1)
    jess = named(tree, "Jessiana").id
    got, _ = T.random_last_names(tree, 4, "everyone", True, keep={jess})
    assert jess not in got


def test_earlier_records_are_asked_about():
    rows = [T.Row(0, ("Ann Lee", 1, 2, "Female"), "Ann Lee", "Female", False, "founder", None, None, last="Lee"),
            T.Row(1, ("Ann", 1, 2, "Female"), "Ann", "Female", True, "born", None, None, last="")]
    tree = T.Tree(Path("."), 1, rows, L.Record(), None)
    assert T.earlier_record_names(tree) == {1: ["Lee"]}


# ---------------------------------------------------------------------------
# Autofill
# ---------------------------------------------------------------------------


def test_one_name_set_autofills_the_descendants_and_a_typed_box_stays(folder):
    tree = T.read_tree(folder, 1)
    base = {row.id: row.last for row in tree.rows}
    crimson = named(tree, "Crimson")
    kids = [row for row in tree.rows if row.father == crimson.id]
    seven = named(tree, "Seven")
    values = T.autofill(tree, base, {crimson.id: "Lee", seven.id: "Zed"}, tree.record)
    assert values[crimson.id] == "Lee"
    assert all(values[k.id] == "Zed" for k in kids), "Seven's brothers and sisters share Seven's (with_siblings)"
    values = T.autofill(tree, base, {crimson.id: "Lee"}, tree.record)
    assert all(values[k.id] == "Lee" for k in kids), "his children: From the father"
    values = T.autofill(tree, base, {crimson.id: "Lee", seven.id: "Zed"}, tree.record)
    assert values[seven.id] == "Zed", "a box the player typed is never filled over"
    assert values[named(tree, "Jessiana").id] == "", "a founder's spouse is not derived from the founder"
    grandchildren = [row for row in tree.rows if row.generation == 3 and row.how == "born"]
    assert all(values[g.id] == "" for g in grandchildren), "their father married in: not his wife's family's"


def test_autofill_flows_down_the_generations(folder):
    keep_rule(folder, "mother")
    tree = T.read_tree(folder, 1)
    base = {row.id: row.last for row in tree.rows}
    values = T.autofill(tree, base, {named(tree, "Jessiana").id: "Lee"}, L.read_record(folder, 1))
    line = ["Brenina", "Pennette", "Bengu"]
    assert [values[named(tree, n).id] for n in line[:2]] == ["Lee", "Lee"]
    assert values[named(tree, "Zest").id] == "", "Bengu's children's mother married in"


def siblings_tree():
    """Two founders; their two children (siblings, generation 2), each married; a child of each (generation 3)."""
    rows = [
        T.Row(0, ("Ann", 1, 1, "Female"), "Ann", "Female", False, "founder", None, None, generation=1),
        T.Row(1, ("Bob", 2, 2, "Male"), "Bob", "Male", False, "married in", None, None, generation=1),
        T.Row(2, ("Cid", 3, 3, "Male"), "Cid", "Male", False, "born", 1, 0, generation=2),
        T.Row(3, ("Dan", 4, 4, "Male"), "Dan", "Male", True, "born", 1, 0, generation=2),
        T.Row(4, ("Eve", 5, 5, "Female"), "Eve", "Female", False, "married in", None, None, generation=2),
        T.Row(5, ("Fay", 6, 6, "Female"), "Fay", "Female", True, "married in", None, None, generation=2),
        T.Row(6, ("Gus", 7, 7, "Male"), "Gus", "Male", False, "born", 2, 4, generation=3),
        T.Row(7, ("Hal", 8, 8, "Male"), "Hal", "Male", True, "born", 3, 5, generation=3),
        T.Row(8, ("Ivy", 9, 9, "Female"), "Ivy", "Female", True, "born", 7, None, generation=4),
    ]
    return T.Tree(Path("."), 1, rows, L.Record(), L.Family(Path("."), 1, [], {}, b""))


def test_two_siblings_set_apart_each_ones_children_follow_their_own_parent():
    tree = siblings_tree()
    base = {row.id: "" for row in tree.rows}
    values = T.autofill(tree, base, {2: "Lee", 3: "Bo"}, tree.record)
    assert values[6] == "Lee" and values[7] == "Bo" and values[8] == "Bo"


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def test_give_everyone_writes_the_dead_and_the_living_with_a_last_names_given_record(folder):
    log = a_log(folder)
    previous = (folder / r.save_file_name(1)).read_bytes()[:-1] + b"\x01"
    (folder / r.save_file_name(21)).write_bytes(previous)
    tree = T.read_tree(folder, 1)
    got, _ = T.random_last_names(tree, 21, "missing", True)
    chosen = {tree.by_id[i].key: last for i, last in got.items()}
    how = f"{T.WINDOW_HOW} ({T.RANDOM_HOW})"
    result = T.give_everyone(folder, 1, chosen, tree.record, how, processes=Processes(), now=NOW)
    assert result.backup is not None and sb.list_backups(folder)[0].before_last_names
    after = gen.load_village(folder, slot=1).people.values()
    names_now = {p.name for p in after}
    jess = named(tree, "Jessiana")
    assert f"Jessiana {got[jess.id]}" in names_now, "the dead founder"
    jessie = named(tree, "Jessie")
    save = r.parse_family_save((folder / r.save_file_name(1)).read_bytes())
    assert save.villager(jessie.member.slot).name == f"Jessie {got[jessie.id]}"
    text = log.read_bytes().decode("utf-8")
    assert "] Last names given 1\r\n" in text and f"  How: {how}\r\n" in text
    assert text.count("] Renamed ") == len(result.renames)
    assert (folder / r.save_file_name(21)).read_bytes() == previous, "the previous save is left as it is"
    assert not [f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names"]


def test_give_everyone_refuses_a_name_that_does_not_fit_and_lists_it(folder):
    tree = T.read_tree(folder, 1)
    jessie = named(tree, "Jessie")
    before = snapshot(folder)
    with pytest.raises(L.LastNamesError, match="Jessie: Jessie Abcdefghijklmno is longer"):
        T.give_everyone(folder, 1, {jessie.key: "Abcdefghijklmno"}, tree.record, processes=Processes(), now=NOW)
    assert snapshot(folder) == before


def test_give_everyone_refused_while_the_game_runs(folder):
    tree = T.read_tree(folder, 1)
    before = snapshot(folder)
    with pytest.raises(L.LastNamesError):
        T.give_everyone(folder, 1, {named(tree, "Jessie").key: "Lee"}, tree.record,
                        processes=Processes(running=True), now=NOW)
    assert snapshot(folder) == before


def test_repair_keeps_its_fill_only_default(folder):
    tree = T.read_tree(folder, 1)
    jess = named(tree, "Jessiana")
    T.give_everyone(folder, 1, {jess.key: "Lee"}, tree.record, processes=Processes(), now=NOW)
    found = T.suggest(folder, 1)
    assert not [k for k in found.renamed if k[0] == "Jessiana Lee"], "Repair fills in only missing last names"
    everyone = T.suggest(folder, 1, who="everyone", seed=5)
    assert any(k[0] == "Jessiana Lee" for k in everyone.renamed)


# ---------------------------------------------------------------------------
# The Repair Saves & Logs bug (2026-12-07): an heir's two Family Tree records
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rule", ["random", "father"])
def test_repair_then_the_check_finds_nothing_with_heirs_whose_records_differ(tmp_path, rule):
    """The owner's family (tests/fixtures/vf2_saves/pending_birth_slot1, 30 generations, married-in spouses, the
    dead): Katia's and Lola's parent-1 entries hold their grown-up body, their child entries their child body. Only
    the child entry was renamed, the genealogy named them by the parent-1 entry again, and the repair was undone."""
    folder = make_folder(tmp_path, "pending_birth_slot1.ldw.gz")
    keep_rule(folder, rule)
    data = (folder / r.save_file_name(1)).read_bytes()
    groups = T.heir_records(data, lambda n: n)
    assert any(k[0] == "Katia" for g in groups for k in g), "the shape of the owner's save"
    a_log(folder)
    lt.repair(folder, 1, {"tree_last_names"}, processes=Processes(), now=NOW)
    assert not [f for f in lt.check(folder, 1).repairs if f.id == "tree_last_names"], "the check finds nothing"
    village = gen.load_village(folder, slot=1)
    assert all(L.last_of(p.name) for p in village.people.values() if p.name in ("Katia", "Lola")) or \
        not [p for p in village.people.values() if p.name in ("Katia", "Lola")]


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------


@pytest.fixture
def app(folder, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    monkeypatch.setattr(tools.messagebox, "showinfo", lambda *a, **k: None)
    monkeypatch.setattr(tools.messagebox, "showerror", lambda *a, **k: pytest.fail(f"error: {a}"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    the_app = gui.VF2PatcherGUI(root)
    the_app._run_with_wait = lambda message, work, keep_open=False: work()
    yield the_app
    root.destroy()


def rows_by_name(dialog):
    return {row.name: (row, last) for row, _own, last in dialog._vf2_state["rows"]}


def test_the_window_lists_everyone_with_their_generation_and_the_dead(app, folder):
    dialog = app.last_names()
    rows = dialog._vf2_state["rows"]
    assert len(rows) == len(T.read_tree(folder, 1).rows)
    jess = rows_by_name(dialog)["Jessiana"][0]
    assert "generation 1" in jess.label and not jess.alive
    assert list(dialog._vf2_generation_box.cget("values")) == ["All generations"] + [
        f"Generation {g}" for g in range(1, 12)], "only the generations that exist"
    dialog._vf2_generation_var.set("Generation 2")
    shown = dialog._vf2_rows_shown()
    assert shown and all(row.generation == 2 for row in shown)
    dialog._vf2_generation_var.set("All generations")
    assert len(dialog._vf2_rows_shown()) == len(rows)


def test_set_one_name_and_the_rest_autofill_in_red_bold_typed_boxes_kept(app, folder):
    dialog = app.last_names()
    rows = rows_by_name(dialog)
    pennette = rows["Pennette"][1]
    pennette.set("Zed")                                     # typed first: a generation 3 child
    married = next(row for row, _o, _v in dialog._vf2_state["rows"] if row.name == "Logino" and row.how == "married in")
    next(v for row, _o, v in dialog._vf2_state["rows"] if row.id == married.id).set("Lee")
    values = dialog._vf2_values()
    tree = T.read_tree(folder, 1)
    kids = [row for row in tree.rows if row.father == married.id]
    assert all(values[k.id] == "Zed" for k in kids), "Pennette's brothers and sisters share the name typed for her"
    assert values[rows["Pennette"][0].id] == "Zed"
    import tkinter.font as tkfont
    label = dialog._vf2_state["widgets"][kids[0].id][0]
    assert tkfont.Font(font=label.cget("font")).actual("weight") == "bold"
    assert str(label.cget("foreground")) == "#c00000"
    unchanged = dialog._vf2_state["widgets"][rows["Jessiana"][0].id][0]
    assert tkfont.Font(font=unchanged.cget("font")).actual("weight") == "normal"
    before = snapshot(folder)
    dialog.destroy()
    assert snapshot(folder) == before, "nothing is written until Apply"


def test_by_generation_sets_generation_2_and_generation_3_follows(app, folder):
    dialog = app.last_names()
    rows = rows_by_name(dialog)
    rows["Balory"][1].set("Mine")                            # a generation 3 box typed by hand
    dialog._vf2_generation_var.set("Generation 2")
    dialog._vf2_generation_last_var.set("Lee")
    dialog._vf2_set_generation()
    values = dialog._vf2_values()
    state_rows = dialog._vf2_state["rows"]
    assert all(values[row.id] == "Lee" for row, _o, _v in state_rows if row.generation == 2)
    gen3 = [row for row, _o, _v in state_rows if row.generation == 3 and row.how == "born"]
    balory = rows["Balory"][0]
    kin = {row.id for row in gen3 if (row.father, row.mother) == (balory.father, balory.mother)}
    assert all(values[row.id] == ("Mine" if row.id in kin else "Lee") for row in gen3)
    assert all(values[row.id] == "" for row, _o, _v in state_rows if row.generation == 4 and row.how == "born")
    dialog._vf2_random_generation()
    drawn = dialog._vf2_generation_last_var.get()
    assert drawn in L.POOL and all(values_now == drawn for values_now in
                                   (dialog._vf2_values()[row.id] for row, _o, _v in state_rows if row.generation == 2))
    one = next(row for row, _o, _v in state_rows if row.generation == 2)
    dialog._vf2_random_row(one.id)
    assert dialog._vf2_values()[one.id] in L.POOL
    dialog.destroy()


def test_two_siblings_in_generation_2_each_ones_children_follow(app, folder, monkeypatch):
    monkeypatch.setattr(T, "read_tree", lambda where, slot: siblings_tree())
    dialog = app.last_names()
    rows = {row.name: last for row, _o, last in dialog._vf2_state["rows"]}
    dialog._vf2_generation_var.set("Generation 2")
    assert {row.name for row in dialog._vf2_rows_shown()} == {"Cid", "Dan", "Eve", "Fay"}
    rows["Cid"].set("Lee")
    rows["Dan"].set("Bo")
    values = {row.name: dialog._vf2_values()[row.id] for row, _o, _v in dialog._vf2_state["rows"]}
    assert (values["Gus"], values["Hal"], values["Ivy"]) == ("Lee", "Bo", "Bo")
    dialog.destroy()


def test_random_dialog_previews_rerolls_and_cancel_writes_nothing(app, folder):
    before = snapshot(folder)
    dialog = app.last_names()
    start = dict(dialog._vf2_values())
    sub = dialog._vf2_random_dialog()
    sub._vf2_seed_var.set("42")
    first = dict(dialog._vf2_values())
    assert first != start and "people get a new last name" in sub._vf2_summary.get()
    sub._vf2_reroll()
    assert dict(dialog._vf2_values()) != first, "Reroll draws others"
    sub._vf2_seed_var.set("42")
    assert dict(dialog._vf2_values()) == first, "the same seed, the same names"
    sub._vf2_cancel()
    assert dict(dialog._vf2_values()) == start
    dialog.destroy()
    assert snapshot(folder) == before


def test_random_then_apply_writes_through_the_tree_machinery(app, folder, monkeypatch):
    import vf2_tools_gui as tools
    log = a_log(folder)
    dialog = app.last_names()
    sub = dialog._vf2_random_dialog()
    sub._vf2_families_var.set("family")
    sub._vf2_seed_var.set("8")
    sub._vf2_use()
    jess_before = next(row for row, _o, _v in dialog._vf2_state["rows"] if row.name == "Jessiana")
    given = dialog._vf2_values()[jess_before.id]
    assert given in L.POOL
    monkeypatch.setattr(tools.messagebox, "askyesno", lambda *a, **k: True)
    dialog._vf2_start()
    text = log.read_bytes().decode("utf-8")
    assert f"  How: {T.WINDOW_HOW} ({T.RANDOM_HOW})\r\n" in text and "] Last names given 1\r\n" in text
    assert f"Jessiana {given}" in {p.name for p in gen.load_village(folder, slot=1).people.values()}, \
        "the dead founder renamed"
    assert app.status_var.get().startswith("Last Names: ") and "renamed" in app.status_var.get()
    dialog.destroy()


# ---- the owner, 2026-12-08: "make sure vf follows the last name rules i set!!! it still inherits from the father even
# when its set otherwise". An own rule was kept by name, head, body and sex; a new outfit or hairstyle changes the
# looks, and the Family Tree keeps the ones a person had when it recorded them, so the rule was lost and the family's
# default (From the father) named the child. The DLL's OwnRule and own_rule now follow the person.
def test_own_rule_follows_the_person_when_their_looks_change():
    own = {("Ann Lee", 3, 4, "Female"): "mother", ("Bob", 7, 8, "Male"): "random"}
    rec = L.Record("father", own)
    assert L.own_rule(rec, ("Ann Lee", 3, 4, "Female")) == "mother"
    assert L.own_rule(rec, ("Ann Lee", 3, 50, "Female")) == "mother", "a new outfit"
    assert L.own_rule(rec, ("Ann Lee", 20, 50, "Female")) == "mother", "and a new hairstyle"
    assert L.own_rule(rec, ("Ann Lee", 3, 4, "Male")) is None, "another sex is another person"
    assert L.own_rule(rec, ("Ann", 3, 4, "Female")) is None and L.own_rule(rec, None) is None
    two = L.Record("father", {("Ann Lee", 3, 4, "Female"): "mother", ("Ann Lee", 5, 6, "Female"): "list"})
    assert L.own_rule(two, ("Ann Lee", 3, 9, "Female")) == "mother", "the same head"
    assert L.own_rule(two, ("Ann Lee", 9, 6, "Female")) == "list", "the same body"
    assert L.own_rule(two, ("Ann Lee", 9, 9, "Female")) is None, "two people, nothing tells them apart"


def test_a_parents_own_rule_reaches_the_child_after_a_change_of_looks(folder):
    tree = T.read_tree(folder, 1)
    child = next(r for r in tree.rows if r.how == "born" and r.father in tree.by_id and r.mother in tree.by_id
                 and tree.by_id[r.father].key and tree.by_id[r.mother].key)
    dad = tree.by_id[child.father]
    name, head, body, sex = dad.key
    changed = L.Record(None, {(name, head + 1, body + 1, sex): "mother"})     # kept before a new outfit and hairstyle
    assert T._rule_for(tree.by_id, child, changed) == "mother"
    mum = tree.by_id[child.mother]
    values = {dad.id: "Lee", mum.id: "Bo"}
    assert T.derived(tree.by_id, child, values, changed) == "Bo"


def test_a_newcomer_brings_a_last_name_the_family_has_not_used():
    """As the Virtual Villagers patcher's unique last names (the DLL's DrawFresh): a spouse's or a founder's draw is
    from the names nobody in the family has had while any is left."""
    import random
    fitting = sorted(n for n in L.POOL if L.fits("Bob", n))
    left = fitting[3]
    for seed in range(20):
        assert L.arrival_last_name("Bob", random.Random(seed), set(L.POOL) - {left}) == left
        assert L.arrival_last_name("Bob", random.Random(seed), set(L.POOL)) in fitting
