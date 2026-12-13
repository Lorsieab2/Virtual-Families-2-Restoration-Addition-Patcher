#!/usr/bin/env python3
"""Skin Tones by generation (vf2_skin_tones.tree_tones, inherited_tone, set_tones(entries=..., created=...); the Skin
Tones window's By generation section) -- the Virtual Families 1 patcher's tests/test_skin_tones_by_generation.py on
Virtual Families 2's files.

The owner (2026-12-07): "and allow changing skin tones in the family tree. per generation like how last names will
work"; the VF chat for the owner (2026-12-08): a whole generation means EVERYONE in it, as last names do, so someone the
skin tones file keeps no tone for yet is given an entry made exactly the way the Skin Tones DLL finds people (the living
by villager slot, sex and stored name; anyone else by their Family Tree places, sex and stored name). Their born
children and grandchildren follow by the inheritance rule's middle; a tone set by hand is never changed; anyone who
cannot be matched safely is listed with the reason. Every save is a temp copy of the ten-generation fixture save
(tests/fixtures/vf2_saves/ten_generations_slot4) with a tones file built byte by byte; no real save, game or process is
touched. That the DLL itself finds the entries made here is tests/test_b200_skin_by_generation.py (emulated).
"""
from __future__ import annotations

import gzip
import sys
from dataclasses import replace
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import offline_vf2_patcher_gui as gui  # noqa: E402
from save_snapshots import without_reconciliation_reports  # noqa: E402
import test_vf2_skin_tones as tst  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_skin_tones as sk  # noqa: E402
import vf2_tools_gui  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
FOLDER = "Virtual Families 2 - Fixture Copy"
LOGS = "Virtual Families 2 Patcher/Save 1/Logs/Family History"

# The household's first four (Jessie, generation 10; her husband Marcino; their sons Doc and Marcetto) and, not in the
# house (slot -1), at their Family Tree places as the DLL keeps them: Jessie's parents Nero (9.1) and Geometry (8.6, the
# heir: 9.0), her sister Cocoa (9.3) and the founders Jessiana (1.0) and Crimson (1.1). Nobody else has a tone yet.
TONES = [tst.person(0, 1, "Jessie", 3, 3, 1, head=48, body=49),
         tst.person(1, 0, "Marcino", 4, 4, 2, head=38, body=28),
         tst.person(2, 0, "Doc", 3, 3, 3, head=6, body=29),
         tst.person(3, 0, "Marcetto", 15, 3, 4, head=25, body=18),
         tst.person(-1, 0, "Nero", 2, 2, 5, head=25, body=45, gen=(9, 0), place=(1, 0)),
         tst.person(-1, 1, "Geometry", 6, 6, 6, head=3, body=3, gen=(8, 9), place=(6, 0)),
         tst.person(-1, 1, "Cocoa", 5, 5, 7, head=47, body=33, gen=(9, 0), place=(3, 0)),
         tst.person(-1, 1, "Jessiana", 7, 7, 8, head=10, body=7, gen=(1, 0), place=(0, 0)),
         tst.person(-1, 0, "Crimson", 1, 1, 9, head=24, body=9, gen=(1, 0), place=(1, 0))]


class NoGame:
    def find_game(self, save_folder_name):
        return []

    def suspend(self, pid, exe_name):
        raise AssertionError("no game is running")

    def resume(self, handle):
        pass


def make_save(tmp_path, people=TONES):
    folder = tmp_path / "Documents" / "LDW" / FOLDER
    folder.mkdir(parents=True)
    (folder / r.save_file_name(0)).write_bytes(gzip.decompress((FIX / "settings_slot0.ldw.gz").read_bytes()))
    data = gzip.decompress((FIX / "ten_generations_slot4.ldw.gz").read_bytes())
    (folder / r.save_file_name(1)).write_bytes(data)
    tones = sk.sidecar_path(folder, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(tst.build(data, people, generations=10))
    logs = folder / LOGS
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(b"Family: Test (Save 1)\r\n")
    return folder


@pytest.fixture
def save(tmp_path):
    return make_save(tmp_path)


@pytest.fixture
def app(save):
    import tkinter as tk
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    with mock.patch.object(sb, "documents_folder", return_value=save.parents[1]), \
            mock.patch.object(sb, "WindowsProcesses", NoGame), \
            mock.patch.object(vf2_tools_gui.messagebox, "showinfo"), \
            mock.patch.object(vf2_tools_gui.messagebox, "showerror"):
        window = gui.VF2PatcherGUI(root)
        window._run_with_wait = lambda message, work, keep_open=False: work()
        yield window
    try:
        root.destroy()
    except Exception:
        pass


def snapshot(folder):
    """Every file but the read-only reconciliation's reports (save_snapshots)."""
    return without_reconciliation_reports({p.relative_to(folder): p.read_bytes() for p in folder.rglob("*")
                                           if p.is_file()})


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def by_name(rows):
    out = {}
    for row in rows:
        out.setdefault(row.person.name, row)
    return out


def dll_finds(folder, row) -> int | None:
    """The tone the Skin Tones DLL's own lookups (SlotPerson for the living at home, TreePerson for each Family Tree
    place) find for ``row``'s person in the files on disk now, or None. Every place must agree."""
    data = (folder / r.save_file_name(1)).read_bytes()
    save = r.parse_family_save(data)
    entries = sk.read_file(sk.sidecar_path(folder, 1).read_bytes()).entries
    family = sk.read_family(folder, 1)
    living = {m.slot: (m.gender, sk._stored_name(data, m.slot)) for m in family.members}
    if row.household:
        gender, stored = living[row.member.slot]
        k = sk.slot_entry(entries, row.member.slot, gender, stored)
        return None if k is None else entries[k].tone
    source = row.new if row.new is not None else entries[row.entry]
    wanted = {(g, p) for g, p in zip(source.gen, source.place) if g}
    places = [at for at in sk.tree_places(data, save) if (at.gen, at.place) in wanted]
    assert places, row.person.name
    found = {sk.tree_entry(entries, at, living) for at in places}
    assert len(found) == 1, (row.person.name, found)
    k = found.pop()
    return None if k is None else entries[k].tone


def test_inherited_tone_is_the_head_rules_middle():
    assert sk.inherited_tone(3, 0) == 3 and sk.inherited_tone(0, 3) == 3, "one known parent: theirs"
    assert sk.inherited_tone(0, 0) is None, "neither known: the game would draw any tone"
    assert sk.inherited_tone(1, 10) == sk.tone_at((sk.rank(1) + sk.rank(10)) // 2)
    assert sk.inherited_tone(15, 15) == 15 and sk.inherited_tone(9, 9) == 9
    for f in sk.scale():
        for m in sk.scale():
            assert sk.inherited_tone(f, m) == sk.inherit(f, m, 99, 1, 0)


def test_everyone_is_listed_with_their_entry_or_the_one_the_dll_would_find(save):
    family, tree, rows = sk.tree_tones(save, 1)
    named = by_name(rows)
    assert len(rows) == len(tree.rows) and max(r.person.generation for r in rows) >= 11
    assert named["Nero"].entry == 4 and named["Nero"].tone == 2 and not named["Nero"].household
    assert named["Geometry"].entry == 5, "the heir's two places (8.6 and 9.0) are one person"
    assert named["Nero"].person.generation == 9 and named["Jessiana"].person.generation == 1
    assert named["Jessie"].household and named["Jessie"].entry == 0 and named["Jessie"].problem is None
    assert all(row.problem is None for row in rows), [(r.person.name, r.problem) for r in rows if r.problem]
    prisma = named["Prisma"]                    # at home, no tone yet: her villager slot, sex and stored name
    assert prisma.household and prisma.creatable and prisma.member.tone == sk.NONE
    assert (prisma.new.slot, prisma.new.gender, prisma.new.stored_name, prisma.new.gen) == (4, 1, b"Prisma", (0, 0))
    trishella = named["Trishella"]              # dead, no tone yet: slot -1 and her Family Tree place
    assert trishella.creatable and not trishella.household
    assert (trishella.new.slot, trishella.new.gender, trishella.new.stored_name) == (-1, 1, b"Trishella")
    assert (trishella.new.gen, trishella.new.place) == ((8, 0), (7, 0))
    assert (trishella.new.head, trishella.new.body) == (36, 32)
    brenina = named["Brenina"]                  # an heir: both places
    assert (brenina.new.gen, brenina.new.place) == ((1, 2), (3, 0))


def test_someone_at_home_whose_looks_changed_is_found_by_their_slot(tmp_path):
    """Prisma's body changed after the tree noted her: the tree's looks no longer match the house's, but her Family Tree
    place names her villager slot, where the DLL finds her (TreePerson's first step); she is given a slot entry, never a
    second, slot -1 one."""
    folder = make_save(tmp_path)
    path = folder / r.save_file_name(1)
    data = bytearray(path.read_bytes())
    at = r.gs_to_file(r.GS_VILLAGERS) + 4 * r.VILLAGER_RECORD_SIZE + 0x08 + 0x30
    data[at:at + 4] = (77).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    sk.sidecar_path(folder, 1).write_bytes(tst.build(bytes(data), TONES, generations=10))
    prisma = by_name(sk.tree_tones(folder, 1)[2])["Prisma"]
    assert prisma.household and prisma.member.slot == 4 and prisma.problem is None
    assert (prisma.new.slot, prisma.new.stored_name, prisma.new.body) == (4, b"Prisma", 77)


def test_anyone_who_cannot_be_matched_safely_says_why(tmp_path, monkeypatch):
    # Geometry's two places held by two different people in the file: they cannot be told apart.
    split = [p for p in TONES if p["name"] != "Geometry"] + [
        tst.person(-1, 1, "Geometry", 6, 6, 20, head=3, body=3, gen=(8, 0), place=(6, 0)),
        tst.person(-1, 1, "Geometry", 9, 9, 21, head=3, body=3, gen=(9, 0), place=(0, 0))]
    folder = make_save(tmp_path, split)
    rows = by_name(sk.tree_tones(folder, 1)[2])
    assert rows["Geometry"].problem == sk.TWO_ENTRIES and not rows["Geometry"].creatable
    # Someone only the patcher's own records remember: the game never looks them up.
    real = sk.tree_places
    monkeypatch.setattr(sk, "tree_places", lambda data, save: [at for at in real(data, save) if at.name != b"Trishella"])
    rows = by_name(sk.tree_tones(folder, 1)[2])
    assert rows["Trishella"].problem == sk.NOT_IN_TREE and rows["Trishella"].new is None


def test_no_tones_file_grays_everyone_out(save):
    sk.sidecar_path(save, 1).unlink()
    _family, _tree, rows = sk.tree_tones(save, 1)
    assert rows and all(row.problem and row.member is None for row in rows)


def test_set_tones_sets_the_departed_by_entry_and_logs_it(save):
    _family, _tree, rows = sk.tree_tones(save, 1)
    nero = by_name(rows)["Nero"]
    result = sk.set_tones(save, 1, {}, processes=NoGame(), entries={nero.entry: (nero.member, 9)},
                          how=sk.BY_GENERATION_HOW)
    assert [c.new for c in result.changes] == [9]
    assert sk.read_file(sk.sidecar_path(save, 1).read_bytes()).entries[4].tone == 9
    text = (save / LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
    assert "  Name: Nero\r\n" in text and "  New skin tone: Dark\r\n" in text
    assert "  Age:" not in text, "the departed's age is not known: the line is left out"
    assert "  How: Skin Tones window, By generation\r\n" in text
    assert sb.list_backups(save)[0].before_skin_tones


def test_created_entries_are_found_by_the_dlls_own_lookups(save):
    _family, _tree, rows = sk.tree_tones(save, 1)
    named = by_name(rows)
    picks = [(named["Trishella"], 9), (named["Prisma"], 2), (named["Brenina"], 15)]
    before = sk.read_file(sk.sidecar_path(save, 1).read_bytes())
    result = sk.set_tones(save, 1, {}, processes=NoGame(), how=sk.BY_GENERATION_HOW,
                          created=[(row.new, row.member, tone) for row, tone in picks])
    assert [(c.member.name, c.old, c.new) for c in result.changes] == [
        ("Trishella", sk.NONE, 9), ("Prisma", sk.NONE, 2), ("Brenina", sk.NONE, 15)]
    after = sk.read_file(sk.sidecar_path(save, 1).read_bytes())
    assert after.entries[:len(before.entries)] == before.entries, "every entry there before is left as it was"
    added = after.entries[len(before.entries):]
    assert [(e.tone, e.birth) for e in added] == [(9, 9), (2, 2), (15, 15)], "first given: the birth tone too"
    assert len({e.person for e in after.entries}) == len(after.entries), "each new person has their own number"
    assert (after.save_hash, after.save_size) == (before.save_hash, before.save_size), "the save is not changed"
    for row, tone in picks:
        assert dll_finds(save, row) == tone, row.person.name
    text = (save / LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
    assert "  Name: Trishella\r\n" in text and "  Old skin tone: (none)\r\n" in text, "a first tone: as the DLL logs it"
    # the same people again: the file has an entry for them now, so nothing is added twice
    with pytest.raises(sk.SkinToneError, match="since the window was opened"):
        sk.set_tones(save, 1, {}, processes=NoGame(), created=[(picks[0][0].new, picks[0][0].member, 3)])
    assert sk.read_file(sk.sidecar_path(save, 1).read_bytes()) == after


def test_a_full_file_adds_nobody(save):
    family, _tree, rows = sk.tree_tones(save, 1)
    row = by_name(rows)["Trishella"]
    full = replace(family.tones, entries=family.tones.entries + tuple(
        replace(family.tones.entries[0], slot=-1, person=100 + k) for k in range(sk.MAX_ENTRIES - 9)))
    with pytest.raises(sk.SkinToneError, match="full"):
        sk.edited(full, family, {}, None, [(row.new, row.member, 4)])


def test_the_window_alone_still_logs_as_before(save):
    result = sk.set_tones(save, 1, {0: 8}, processes=NoGame())
    assert [c.new for c in result.changes] == [8]
    text = (save / LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
    assert "  Age: 18\r\n" in text and "  How: Skin Tones window\r\n" in text


def tone_texts(dialog):
    state = dialog._vf2_state
    return {r.person.name: state["vars"][r.person.id].get() for r in state["tree_rows"]
            if r.person.id in state["vars"]}


def is_red_bold(dialog, name):
    state = dialog._vf2_state
    row = next(r for r in state["tree_rows"] if r.person.name == name)
    labels = list(state["labels"].get(row.person.id, []))
    if row.household and ("slot", row.member.slot) in state["labels"]:
        labels.append(state["labels"][("slot", row.member.slot)])
    return bool(labels) and all(str(w.cget("font")) == str(dialog._vf2_bold_font)
                                and str(w.cget("foreground")) == "#c00000" for w in labels)


def test_a_generation_set_covers_everyone_flows_down_and_apply_writes_them_all(app, save, monkeypatch):
    dialog = app.skin_tones()
    try:
        boxes = [w for w in walk(dialog) if w.winfo_class() == "TCombobox"]
        assert any(list(w.cget("values")) == [str(n) for n in range(1, 31)] for w in boxes), "generations 1 to 30"
        dialog._vf2_generation_var.set("9")
        dialog._vf2_show_generation()
        nine = dialog._vf2_generation_rows()
        assert {"Nero", "Geometry", "Trishella", "Veronica", "Cyber"} <= {r.person.name for r in nine}
        assert tone_texts(dialog)["Trishella"] == sk.NOT_SET_LABEL, "no tone kept yet: shown as not set"
        dialog._vf2_whole_var.set("S9 Dark")
        dialog._vf2_set_generation()
        t = tone_texts(dialog)
        assert all(t[r.person.name] == "S9 Dark" for r in nine), "everyone in the generation, kept tone or not"
        state = dialog._vf2_state
        nero, geometry = by_name(nine)["Nero"].person.id, by_name(nine)["Geometry"].person.id
        kids = [row for row in state["tree_rows"] if {row.person.father, row.person.mother} == {nero, geometry}
                and row.person.how != "adopted"]
        assert {"Jessie", "Cocoa", "Droopy", "Franila"} <= {k.person.name for k in kids}
        assert all(t[k.person.name] == "S9 Dark" for k in kids), "their children follow, with a tone kept or not"
        jessie = by_name(state["tree_rows"])["Jessie"].person.id
        son = sk.tone_label(sk.inherited_tone(4, 9))
        grandkids = [row for row in state["tree_rows"] if row.person.mother == jessie and row.person.how != "adopted"]
        assert {"Doc", "Marcetto", "Prisma"} <= {g.person.name for g in grandkids}
        assert t["Star"] == sk.NOT_SET_LABEL, "an adopted child inherits nothing"
        assert [(g.person.name, t[g.person.name]) for g in grandkids if t[g.person.name] != son] == [], \
            "and Jessie's children, from Marcino's S4 and her S9"
        assert t["Marcino"] == "S4 Light olive", "a married-in spouse is not touched"
        assert t["Jessiana"] == "S7 Medium brown", "another generation is not touched"
        assert is_red_bold(dialog, "Nero") and is_red_bold(dialog, "Trishella") and is_red_bold(dialog, "Doc")
        rows = {m.name: box for m, box in state["rows"]}
        assert rows["Jessie"].get() == "S9 Dark", "the household list shows the same box"
        assert rows["Prisma"] is not None and rows["Prisma"].get() == son, "at home with no tone yet: a box too"
        assert str(dialog._vf2_apply_button.cget("state")) == "normal"
        asked = []
        monkeypatch.setattr(vf2_tools_gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
        shown = {row.person.id: tone_texts(dialog)[row.person.name] for row in state["tree_rows"]
                 if not row.problem}
        changed = [row for row in state["tree_rows"] if not row.problem
                   and sk.choice_value(shown[row.person.id], sk.NONE) not in (None, row.member.tone)]
        dialog._vf2_start()
        assert "Nero (not in the house): S2 Fair -> S9 Dark" in asked[0][1]
        assert "Jessie: S3 Light golden -> S9 Dark" in asked[0][1]
        assert "Trishella (not in the house, no tone kept yet): S9 Dark" in asked[0][1]
        assert f"Prisma (no tone kept yet): {son}" in asked[0][1]
        assert "Star" not in asked[0][1]
        for row in changed:
            assert dll_finds(save, row) == sk.choice_value(shown[row.person.id], sk.NONE), row.person.name
        text = (save / LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
        assert text.count("] Appearance changed") == len(changed) and "How: Skin Tones window, By generation" in text
        assert sb.list_backups(save)[0].before_skin_tones
    finally:
        dialog.destroy()


def test_a_tone_set_by_hand_is_never_overwritten_and_each_person_has_their_own(app, save):
    dialog = app.skin_tones()
    try:
        dialog._vf2_generation_var.set("10")
        dialog._vf2_show_generation()
        dialog._vf2_generation_pick("Cocoa", "S1 Porcelain")           # by hand
        dialog._vf2_generation_pick("Droopy", "S3 Light golden")       # by hand, no tone kept yet
        dialog._vf2_generation_var.set("9")
        dialog._vf2_show_generation()
        dialog._vf2_generation_pick("Nero", "S10 Ebony")               # one person of generation 9 on his own
        t = tone_texts(dialog)
        assert t["Nero"] == "S10 Ebony" and t["Geometry"] == "S6 Warm brown"
        assert t["Cocoa"] == "S1 Porcelain" and t["Droopy"] == "S3 Light golden", "set by hand: autofill leaves it"
        assert t["Jessie"] == sk.tone_label(sk.inherited_tone(10, 6)), "her sister follows"
        assert t["Franila"] == t["Jessie"], "and so does a sister the file keeps no tone for"
        dialog._vf2_whole_var.set("S2 Fair")
        dialog._vf2_set_generation()
        t = tone_texts(dialog)
        assert t["Nero"] == "S10 Ebony", "a whole-generation Set keeps a hand-set tone"
        assert t["Geometry"] == t["Veronica"] == "S2 Fair"
        assert t["Cocoa"] == "S1 Porcelain" and t["Droopy"] == "S3 Light golden"
        row = next(r for r in dialog._vf2_generation_rows() if r.person.name == "Geometry")
        dialog._vf2_random_one(row)
        assert tone_texts(dialog)["Geometry"] != "S2 Fair"
    finally:
        dialog.destroy()


def test_close_writes_nothing(app, save):
    before = snapshot(save)
    dialog = app.skin_tones()
    dialog._vf2_generation_var.set("1")
    dialog._vf2_show_generation()
    dialog._vf2_random_generation()
    dialog.destroy()
    assert snapshot(save) == before
