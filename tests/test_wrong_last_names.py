"""The Last Names window's checks and helpers (src/vf2_tree_last_names.py ``expected``, ``wrong_last_names``,
``guessed_last_name``, ``sorted_rows``), the record's "given" lines, and Check Saves & Logs' wrong last names: the
Virtual Villagers patcher's last-names window. Families built in memory, or a temp copy of a real save.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_random_last_names import (L, NOW, Processes, T, a_log, app, folder, lt, named, rows_by_name,  # noqa: E402,F401
                                    snapshot)


def row(i, name, how="born", father=None, mother=None, sex="Male", generation=2, **kw):
    return T.Row(i, (name, i, i, sex), name, sex, True, how, father, mother, last=L.last_of(name), generation=generation,
                 **kw)


def family(kid="Cid Hopkins", grandkid="Gus Hopkins", dad="Bob Hopkins", mum="Ann Ali", rec=None) -> T.Tree:
    rows = [row(1, mum, "married in", sex="Female", generation=1), row(2, dad, "founder", generation=1),
            row(3, kid, "born", 2, 1), row(4, "Eve Qin", "married in", sex="Female"),
            row(5, grandkid, "born", 3, 4, generation=3)]
    return T.Tree(Path("."), 1, rows, rec or L.Record(), None)


def now(tree):
    return {r.id: r.last for r in tree.rows}


def wrong(tree, mine=frozenset()):
    return {tree.by_id[i].name: last for i, (last, _w) in T.wrong_last_names(tree, now(tree), tree.record, mine).items()}


def mark(tree, i):
    return T.expected(tree.by_id, tree.by_id[i], now(tree), tree.record).mark()


def test_a_right_family_has_nothing_wrong_and_a_wrong_one_is_put_right_from_the_top():
    assert wrong(family()) == {}
    tree = family("Cid Ali", "Gus Ali")
    assert wrong(tree) == {"Cid Ali": "Hopkins", "Gus Ali": "Hopkins"}, "Gus follows his father once he is right"
    right = {**now(tree), **{i: last for i, (last, _w) in T.wrong_last_names(tree, now(tree), tree.record).items()}}
    assert T.wrong_last_names(tree, right, tree.record) == {}
    assert wrong(tree, {3}) == {}, "a name the player gave is right, and his son has it from him"
    assert mark(tree, 3) == "the rule gives Hopkins"


def test_never_the_other_parents():
    tree = family(dad="Bob", kid="Cid Ali", grandkid="Gus")
    assert wrong(tree) == {"Cid Ali": ""} and mark(tree, 3) == "the rule gives none"


def test_fifty_fifty_own_rules_and_drawn_names():
    rec = L.Record(rule="random")
    assert wrong(family(rec=rec)) == {} and wrong(family("Cid Ali", "Gus Qin", rec=rec)) == {}
    tree = family("Cid Wan", "Gus Qin", rec=rec)
    assert wrong(tree)["Cid Wan"] in ("Hopkins", "Ali") and mark(tree, 3) == "the rule gives Hopkins or Ali"
    ann, bob = ("Ann Ali", 1, 1, "Female"), ("Bob Hopkins", 2, 2, "Male")
    tree = family(rec=L.Record(own={ann: "mother"}))
    assert wrong(tree) == {"Cid Hopkins": "Ali", "Gus Hopkins": "Ali"}
    assert mark(tree, 3) == "should be Ali: a parent's own rule, From the mother, applies"
    both = L.Record(own={ann: "mother", bob: "father"})
    assert wrong(family(rec=both)) == {} and wrong(family("Cid Ali", "Gus Ali", rec=both)) == {}
    for drawn in (L.Record(rule="village"), L.Record(own={bob: "list"})):
        assert "Cid Wan" not in wrong(family("Cid Wan", "Gus Wan", rec=drawn))


def test_who_is_never_judged(monkeypatch):
    tree = T.Tree(Path("."), 1, [row(1, "Ann Ali", "founder"), row(2, "Hal Wan", "adopted", family=(1,))], L.Record(),
                  None)
    assert wrong(tree) == {}, "an adopted child whose couple is not recorded"
    monkeypatch.setattr(T, "last_problem", lambda r, last, whole: "too long" if r.id == 3 else None)
    assert "Cid" not in wrong(family("Cid")), "a name that does not fit is never given"


def test_the_tick_and_the_orders():
    tree = T.Tree(Path("."), 1, [
        row(1, "Mary Ann", "founder", years=20), row(2, "ann IX", years=70), row(3, "Ann II"),
        row(4, "Ann Zork", "adopted", age="died at 70 years old"), row(5, "Eli Zork")], L.Record(), None)
    assert {r.name for r in tree.rows if T.guessed_last_name(tree, r)} == {"Mary Ann"}, "nobody else's, not listed"
    assert T.guessed_last_name(tree, tree.rows[0], {"Mary Ann"}) == "Ann", "still offered, to tick it again"
    order = {sort: [r.id for r in T.sorted_rows(tree.rows, sort)] for sort in T.SORTS}
    assert order["tree"] == [1, 2, 3, 4, 5]
    assert order["name"] == [3, 2, 4, 5, 1], "II before IX"
    assert order["arrived"] == [1, 4, 2, 3, 5]
    assert order["age"] == [2, 4, 1, 3, 5], "unknown ages last"


def test_the_record_keeps_given_lines():
    rec = L.Record("mother", used={"Ali"}, other=["staff\tmaid\tLee"], whole={"Mary Ann"},
                   given={("Cid Wan", 3, -4, "Male")})
    text = L.render_record(rec).decode()
    assert "given\tCid Wan\t3\t-4\tM\n" in text and L.parse_record(text) == rec


def give(folder, chosen, record):
    return T.give_everyone(folder, 1, chosen, record, processes=Processes(), now=NOW)


def test_check_saves_and_logs_and_the_given_lines_follow_a_rename(folder):
    assert T.check_wrong(folder, 1) == [], "no Last Names file: the family does not use last names"
    tree = T.read_tree(folder, 1)
    kid = next(r for r in tree.rows if r.how == "born" and not r.problem and r.father is not None
               and tree.by_id[r.father].key and not tree.by_id[r.father].problem)
    dad = tree.by_id[kid.father]
    give(folder, {dad.key: "Qin", kid.key: "Wan"}, L.Record(rule="father"))
    found = dict(T.check_wrong(folder, 1))
    assert found[f"{kid.name} Wan"].names == ("Qin",)
    assert f"{kid.name} Wan (the rule gives Qin)" in lt.check(folder, 1).text
    key = (f"{kid.name} Wan", *kid.key[1:])
    give(folder, {}, L.Record(rule="father", given={key}, used={"Qin", "Wan"}))
    assert f"{kid.name} Wan" not in dict(T.check_wrong(folder, 1)), "the player gave it"
    give(folder, {key: "Zork"}, L.read_record(folder, 1))
    assert (f"{kid.name} Zork", *kid.key[1:]) in L.read_record(folder, 1).given
    # the line kept with an older outfit (Codex): the rename finds it, and it takes the look they have now
    key = (f"{kid.name} Zork", *kid.key[1:])
    old = (key[0], key[1], key[2] + 1, key[3])
    give(folder, {}, L.Record(rule="father", given={old}, used={"Qin", "Zork"}))
    assert key[0] not in dict(T.check_wrong(folder, 1))
    give(folder, {key: "Wan"}, L.read_record(folder, 1))
    assert L.read_record(folder, 1).given == {(f"{kid.name} Wan", *key[1:])}
    assert f"{kid.name} Wan" not in dict(T.check_wrong(folder, 1))


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------

def test_the_window_highlights_marks_fixes_and_empties(app, folder):  # noqa: F811
    import vf2_tools_gui as tools
    dialog = app.last_names()
    state, before = dialog._vf2_state, snapshot(folder)
    ids = {r.id: r for r, _o, _v in state["rows"]}
    label = lambda i: state["widgets"][i][0]  # noqa: E731
    kid = next(r for r in ids.values() if r.how == "born" and not r.problem and r.father is not None
               and not ids[r.father].problem)
    assert str(label(kid.id).cget("background")) == tools.NO_LAST_NAME_BACKGROUND, "no last name yet"
    assert dialog._vf2_wrong_var.get() == "" and str(dialog._vf2_fix_button.cget("state")) == "disabled"
    # the state a save opened with a wrong name has: a last name nobody typed
    state["base"][kid.id] = "Wan"
    dialog._vf2_rule_var.set("father")
    assert dialog._vf2_values()[kid.id] == "", "picking a rule puts it right at once"
    state["base"][kid.id] = "Wan"
    state["held"].add(kid.id)
    other = next(v for r, _o, v in state["rows"] if r.how == "married in" and not r.problem and r.id != kid.mother)
    other.set(other.get())                                   # the boxes are filled in again
    assert "the rule gives" in state["marks"][kid.id].get() and "not what the rules give" in dialog._vf2_wrong_var.get()
    assert str(label(kid.id).cget("background")) != tools.NO_LAST_NAME_BACKGROUND
    dialog._vf2_fix_wrong()
    assert dialog._vf2_wrong_var.get() == "" and dialog._vf2_values()[kid.id] == ""
    rows_by_name(dialog)[kid.name][1].set("Zork")
    assert state["marks"][kid.id].get() == "", "typed: the player's own"
    dialog._vf2_none_for_all()
    assert not any(dialog._vf2_values().values()) and dialog._vf2_wrong_var.get() == ""
    assert snapshot(folder) == before, "nothing is written until Apply"


def test_sort_by_moves_the_rows_with_the_generation_shown(app, folder):  # noqa: F811
    dialog = app.last_names()
    state = dialog._vf2_state
    dialog._vf2_generation_var.set("Generation 2")
    shown = {r.id for r in dialog._vf2_rows_shown()}
    dialog._vf2_sort_var.set(T.SORTS["name"])
    assert {r.id for r in dialog._vf2_rows_shown()} == shown, "the others stay hidden"
    dialog._vf2_generation_var.set("All generations")
    at = {r.id: int(state["widgets"][r.id][0].grid_info()["row"]) for r, _o, _v in state["rows"]}
    assert sorted(at, key=at.get) == [r.id for r in T.sorted_rows(state["tree"].rows, "name")]
    dialog.destroy()
    assert app.last_names()._vf2_sort_var.get() == T.SORTS["name"], "remembered until the patcher closes"


def test_the_tick_and_a_dead_parents_rule_are_saved_and_logged(app, folder, monkeypatch):  # noqa: F811
    import vf2_tools_gui as tools
    monkeypatch.setattr(tools.messagebox, "askyesno", lambda *a, **k: True)
    a_log(folder)
    tree = T.read_tree(folder, 1)
    dead = next(r for r in tree.rows if not r.alive and r.key and not r.problem)
    who = next(r for r in tree.rows if r.member is not None and not r.problem)
    give(folder, {who.key: "Zork"}, L.Record(rule="father", own={dead.key: "mother"}))
    dialog = app.last_names()
    state = dialog._vf2_state
    person = named(state["tree"], f"{who.name} Zork")
    tick = state["ticks"][person.id]
    tick.set(False)
    dialog._vf2_one_name(person, tick)
    assert dialog._vf2_values()[person.id] == "" and dialog._vf2_problem_var.get() == ""
    dialog._vf2_start()
    rec = L.read_record(folder, 1)
    assert rec.whole == {f"{who.name} Zork"}
    assert rec.own == {dead.key: "mother"}, "it was the rule at their children's births"
    log = "".join(p.read_text("utf-8") for p in folder.rglob("Family History*.txt"))
    assert f"One first name: {who.name} Zork" in log
    assert "WRONG" not in lt.check(folder, 1).text


def test_a_last_name_the_player_gave_stays_theirs_when_their_look_changes():
    """Codex, on this change: a "given" line holds the look its person had; the game's own outfits tell nobody."""
    rec = L.Record("father", given={("Cid Wan", 3, 40, "Male")})                          # another outfit
    assert T.given_people(family("Cid Wan", rec=rec)) == {3}
    keys = [("Cid Wan", 3, 3, "Male"), ("Cid Wan", 9, 9, "Male"), ("Cid Wan", 9, 9, "Female"), ("Dee", 1, 1, "Female")]
    for line, whose in ((("Cid Wan", 3, 3, "Male"), keys[0]), (("Cid Wan", 3, 40, "Male"), keys[0]),
                        (("Cid Wan", 40, 9, "Male"), keys[1]), (("Cid Wan", 9, 40, "Female"), keys[2])):
        assert L.given_of(L.Record(given={line}), keys) == {whose}, line
    unknown = L.Record(given={("Cid Wan", 5, 5, "Male"), ("Eve", 1, 1, "Female")})
    assert L.given_of(unknown, keys) == set(), "which one is not known"
    both = L.Record(given={("Cid Wan", 9, 9, "Male"), ("Cid Wan", 5, 5, "Male")})
    assert L.given_of(both, keys[:2]) == set(keys[:2]), "one is his exact line, so the other's is his namesake's"


def test_names_the_player_gave_are_still_theirs_when_the_window_opens_again(app, folder):  # noqa: F811
    """Codex, on this change: setting the rule while the window filled dropped every one of them."""
    tree = T.read_tree(folder, 1)
    who = next(r for r in tree.rows if r.how == "born" and r.member is not None and not r.problem)
    key = (f"{who.name} Wan", *who.key[1:])
    give(folder, {who.key: "Wan"}, L.Record(rule="mother", given={key}))
    dialog = app.last_names()
    state = dialog._vf2_state
    person = named(state["tree"], f"{who.name} Wan")
    assert person.id in state["given"] and state["marks"][person.id].get() == ""


def test_the_tick_reads_a_namesake_with_a_numeral_the_same_way(app, folder):  # noqa: F811
    tree = T.read_tree(folder, 1)
    one, two = [r for r in tree.rows if r.member is not None and not r.problem][:2]
    dialog = app.last_names()
    state = dialog._vf2_state
    rows = {r.id: r for r, _o, _v in state["rows"]}
    for i, name in ((one.id, "Mary Zork"), (two.id, "Mary Zork II")):
        rows[i].name = name
        rows[i].last = state["start"][i] = state["base"][i] = "Zork"
    import tkinter as tk
    dialog._vf2_one_name(rows[one.id], tk.BooleanVar(dialog, value=False))
    assert rows[one.id].last == rows[two.id].last == ""


def test_a_given_line_kept_with_an_older_look_follows_a_rename():
    """Codex, on this change: a rename looked the line up by its old look, so the name given was "wrong" after it."""
    keys = {("Cid Wan", 3, 3, "Male"), ("Cid Wan", 9, 9, "Male"), ("Dee", 1, 1, "Female")}
    given = {("Cid Wan", 3, 40, "Male"), ("Dee", 1, 1, "Female"), ("Gone", 5, 5, "Male")}
    got = L.carry_given(given, {("Cid Wan", 3, 3, "Male"): "Cid Wan II"}, lambda: keys)
    assert got == {("Cid Wan II", 3, 3, "Male"), ("Dee", 1, 1, "Female"), ("Gone", 5, 5, "Male")}
    assert L.carry_given(given, {("Cid Wan", 9, 9, "Male"): "Cid Wan II"}, lambda: keys) == given, "his namesake's rename"
    assert L.carry_given(given, {}, lambda: 1 / 0) == given, "nobody renamed: the tree is not read"


def test_from_the_mother_with_no_mother_recorded_gives_none():
    """Codex, on this change: the father's was asked for, which no birth gives by that rule (birth_last_name)."""
    tree = family("Cid", "Gus", rec=L.Record("mother"))
    tree.by_id[3].mother = None
    assert "Cid" not in wrong(tree) and T.expected(tree.by_id, tree.by_id[3], now(tree), tree.record).names == ("",)


# ---- the owner, 2026-12-30: "there's a bug when setting last names retroactively to dead/past generations. the
# generations aren't considered "connected" so everyone not in the current gen disobeys the set rules".
def dead_line(rec=None, kid="Cid", grandkid="Gus") -> T.Tree:
    """Bob Hopkins + Ann Ali; Cid and Dee; Cid + Eve Qin; Gus; Gus + Kim Wan; Jon, the only one alive."""
    rows = [row(1, "Ann Ali", "married in", sex="Female", generation=1), row(2, "Bob Hopkins", "founder", generation=1),
            row(3, kid, "born", 2, 1), row(6, "Dee", "born", 2, 1, sex="Female"),
            row(4, "Eve Qin", "married in", sex="Female"), row(5, grandkid, "born", 3, 4, generation=3),
            row(7, "Kim Wan", "married in", sex="Female", generation=3), row(8, "Jon Hopkins", "born", 5, 7, generation=4)]
    for r in rows[:-1]:
        r.alive = False
    return T.Tree(Path("."), 1, rows, rec or L.Record(), None)


def filled(tree, typed=None, rec=None, **kw) -> dict[str, str]:
    values = T.autofill(tree, now(tree), typed or {}, rec or tree.record, **kw)
    return {tree.by_id[i].name.split()[0]: last for i, last in values.items()}


@pytest.mark.parametrize("rule, cid, gus, jon", [("father", "Hopkins", "Hopkins", "Hopkins"),
                                                 ("mother", "Ali", "Qin", "Wan")])
def test_a_rule_reaches_every_generation_the_dead_too(rule, cid, gus, jon):
    got = filled(dead_line(L.Record(rule=rule), kid="Cid Beck", grandkid="Gus Lyons"))
    assert (got["Cid"], got["Dee"], got["Gus"], got["Jon"]) == (cid, cid, gus, jon)
    assert (got["Ann"], got["Bob"], got["Eve"], got["Kim"]) == ("Ali", "Hopkins", "Qin", "Wan"), "they bring their own"


def test_a_name_typed_for_the_founder_reaches_the_living_through_the_dead():
    got = filled(dead_line(), {2: "Sterling"}, given=frozenset({5}))
    assert got["Cid"] == got["Dee"] == got["Gus"] == got["Jon"] == "Sterling"


def test_brothers_and_sisters_share_the_name_one_of_them_is_given():
    got = filled(dead_line(), {3: "Beck"})
    assert got["Dee"] == got["Gus"] == got["Jon"] == "Beck" and got["Bob"] == "Hopkins"
    # one given in an earlier visit: a sister's by the rules is right as well as his
    tree = dead_line(kid="Cid Beck")
    assert wrong(tree, {3})["Dee"] == "Beck"
    assert T.wrong_last_names(tree, {**now(tree), 6: "Hopkins", 5: "Beck", 8: "Beck"}, tree.record, {3}) == {}


def test_held_rows_stay_and_give_their_name_to_nobody():
    got = filled(dead_line(kid="Cid Beck"), held=frozenset({3}))
    assert got["Cid"] == "Beck" and got["Dee"] == "Hopkins" and got["Gus"] == "Beck"


def test_suggest_by_the_rules_puts_unrelated_random_names_right_in_every_generation():
    tree = dead_line(kid="Cid Beck", grandkid="Gus Lyons")
    got = T.by_the_rules(tree, now(tree), {}, tree.record)
    assert T.wrong_last_names(tree, got, tree.record) == {} and got[3] == got[6] == got[5] == got[8] == "Hopkins"
    bare = dead_line()
    got = T.by_the_rules(bare, {i: "" for i in now(bare)}, {}, bare.record)
    assert all(got.values()) and got[2] == got[3] == got[5] == got[8] != got[1], "one line from the founder down"


def test_random_last_names_keeps_the_family_connected_unless_asked_not_to(app, folder):  # noqa: F811
    dialog = app.last_names()
    sub = dialog._vf2_random_dialog()
    assert sub._vf2_families_var.get() == "family"
    sub._vf2_use()
    tree = dialog._vf2_state["tree"]
    assert T.wrong_last_names(tree, dialog._vf2_values(), tree.record) == {}, "not one name breaks the rules"
    children = {r.id for r in tree.rows if T.in_the_family(r)}
    assert dialog._vf2_state["given"] and not dialog._vf2_state["given"] & children, "a child's is not the player's own"
    dialog._vf2_rule_var.set("mother")
    rec = L.Record(rule="mother")
    assert T.wrong_last_names(tree, dialog._vf2_values(), rec) == {}, "another rule: every generation follows"
    dialog.destroy()


def test_a_rule_that_gives_no_last_name_removes_the_old_one():
    tree = family(mum="Ann", rec=L.Record(rule="mother"))
    got = T.autofill(tree, now(tree), {}, tree.record)
    assert got[3] == "" and got[5] == "Qin" and T.wrong_last_names(tree, got, tree.record) == {}


def test_random_for_everyone_frees_every_child_whose_name_stays_the_same_too(app, folder, monkeypatch):  # noqa: F811
    monkeypatch.setattr(T, "random_last_names", lambda *a, **k: ({}, []))      # nobody's name happens to change
    dialog = app.last_names()
    state = dialog._vf2_state
    children = {r.id for r in state["tree"].rows if T.in_the_family(r) and not r.problem}
    state["given"] |= children
    sub = dialog._vf2_random_dialog()
    sub._vf2_who_var.set("everyone")
    assert children and not children & (state["given"] | state["held"])
    sub._vf2_cancel()
    assert children <= state["given"]
    dialog.destroy()


def test_no_to_an_earlier_records_name_leaves_them_as_they_are(app, folder, monkeypatch):  # noqa: F811
    import vf2_tools_gui as tools
    dialog = app.last_names()
    tree = dialog._vf2_state["tree"]
    monkeypatch.setattr(tools.messagebox, "askyesnocancel", lambda *a, **k: False)
    sub = dialog._vf2_random_dialog()
    kid = next(r for r in tree.rows if T.in_the_family(r) and not r.problem and dialog._vf2_values()[r.id])
    tree.earlier[kid.id] = ["Wilde"]
    sub._vf2_use()
    assert dialog._vf2_values()[kid.id] == "" and kid.id not in dialog._vf2_state["given"]
    other = next(v for r, _o, v in dialog._vf2_state["rows"]
                 if r.how == "married in" and not r.problem and r.id not in (kid.father, kid.mother))
    other.set("Quinn")
    assert dialog._vf2_values()[kid.id] == "", "still, after another box is set"
    dialog.destroy()


@pytest.mark.parametrize("rule", ["father", "mother", "random"])
def test_random_names_of_any_length_then_another_rule_leaves_nothing_wrong(folder, rule):
    tree = T.read_tree(folder, 1)
    rec = L.Record(rule=rule)
    for seed in range(40):
        drawn, _unfit = T.random_last_names(tree, seed, "everyone", True, None, tree.record)
        got = T.autofill(tree, {**now(tree), **drawn}, {}, rec)
        assert T.wrong_last_names(tree, got, rec) == {}, seed


@pytest.mark.parametrize("families", ["family", "each"])
def test_random_starts_from_the_names_a_rule_just_filled_in(app, folder, families):  # noqa: F811
    dialog = app.last_names()
    dialog._vf2_suggest()                                    # everyone has a last name, from the fathers
    state = dialog._vf2_state
    for row, _o, _v in state["rows"]:
        state["start"][row.id] = state["base"][row.id]
    dialog._vf2_rule_var.set("mother")
    shown = dict(dialog._vf2_values())
    assert shown != state["base"], "the rule filled names in"
    sub = dialog._vf2_random_dialog()
    sub._vf2_families_var.set(families)
    missing = {i for i, last in shown.items() if not last}
    kept = {i: last for i, last in dialog._vf2_values().items() if i not in missing}
    assert kept == {i: last for i, last in shown.items() if i not in missing}, "nobody with a name is changed"
    sub._vf2_use()
    assert {i: last for i, last in dialog._vf2_values().items() if i not in missing} == kept
    dialog.destroy()
