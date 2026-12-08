#!/usr/bin/env python3
"""Skin Tones by generation (vf2_skin_tones.tree_tones, inherited_tone, set_tones(entries=...); the Skin Tones window's
By generation section) -- the Virtual Families 1 patcher's tests/test_skin_tones_by_generation.py on Virtual Families
2's files.

The owner (2026-12-07): "and allow changing skin tones in the family tree. per generation like how last names will
work". Everyone the family tree knows is listed by generation (1 to 30); a whole generation, or each person in it, is set
(or Random); their born children and grandchildren follow by the inheritance rule's middle; a tone set by hand is never
changed; the dead and gone are set where the skin tones file keeps them (slot -1 entries), and anyone it keeps no tone
for is grayed out with the reason. Every save is a temp copy of the ten-generation fixture save
(tests/fixtures/vf2_saves/ten_generations_slot4) with a tones file built byte by byte; no real save, game or process is
touched.
"""
from __future__ import annotations

import gzip
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import offline_vf2_patcher_gui as gui  # noqa: E402
import test_vf2_skin_tones as tst  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_skin_tones as sk  # noqa: E402
import vf2_tools_gui  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
FOLDER = "Virtual Families 2 - Modded B209"
LOGS = "Virtual Families 2 Patcher/Save 1/Logs/Family History"

# The household (Jessie, generation 10; her husband Marcino; their sons Doc and Marcetto, generation 11) and, not in the
# house (slot -1), Jessie's parents Nero and Geometry (generation 9), her sister Cocoa (generation 10) and the founders
# Jessiana and Crimson (generation 1): as the game keeps the departed it has seen. Nobody else has a tone in the file.
TONES = [tst.person(0, 1, "Jessie", 3, 3, 1, head=48, body=49),
         tst.person(1, 0, "Marcino", 4, 4, 2, head=38, body=28),
         tst.person(2, 0, "Doc", 3, 3, 3, head=6, body=29),
         tst.person(3, 0, "Marcetto", 15, 3, 4, head=25, body=18),
         tst.person(-1, 0, "Nero", 2, 2, 5, head=25, body=45, gen=(0, 0)),
         tst.person(-1, 1, "Geometry", 6, 6, 6, head=3, body=3, gen=(0, 0)),
         tst.person(-1, 1, "Cocoa", 5, 5, 7, head=47, body=33, gen=(0, 0)),
         tst.person(-1, 1, "Jessiana", 7, 7, 8, head=10, body=7, gen=(0, 0)),
         tst.person(-1, 0, "Crimson", 1, 1, 9, head=24, body=9, gen=(0, 0))]


class NoGame:
    def find_game(self, save_folder_name):
        return []

    def suspend(self, pid, exe_name):
        raise AssertionError("no game is running")

    def resume(self, handle):
        pass


@pytest.fixture
def save(tmp_path):
    folder = tmp_path / "Documents" / "LDW" / FOLDER
    folder.mkdir(parents=True)
    (folder / r.save_file_name(0)).write_bytes(gzip.decompress((FIX / "settings_slot0.ldw.gz").read_bytes()))
    data = gzip.decompress((FIX / "ten_generations_slot4.ldw.gz").read_bytes())
    (folder / r.save_file_name(1)).write_bytes(data)
    tones = sk.sidecar_path(folder, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(tst.build(data, TONES, generations=10))
    logs = folder / LOGS
    logs.mkdir(parents=True)
    (logs / "Family History 1.txt").write_bytes(b"Family: Test (Save 1)\r\n")
    return folder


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
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def by_name(rows):
    out = {}
    for row in rows:
        out.setdefault(row.person.name, row)
    return out


def test_inherited_tone_is_the_head_rules_middle():
    assert sk.inherited_tone(3, 0) == 3 and sk.inherited_tone(0, 3) == 3, "one known parent: theirs"
    assert sk.inherited_tone(0, 0) is None, "neither known: the game would draw any tone"
    assert sk.inherited_tone(1, 10) == sk.tone_at((sk.rank(1) + sk.rank(10)) // 2)
    assert sk.inherited_tone(15, 15) == 15 and sk.inherited_tone(9, 9) == 9
    for f in sk.scale():
        for m in sk.scale():
            assert sk.inherited_tone(f, m) == sk.inherit(f, m, 99, 1, 0)


def test_everyone_in_the_tree_is_listed_and_the_ones_with_no_tone_say_why(save):
    family, tree, rows = sk.tree_tones(save, 1)
    named = by_name(rows)
    assert len(rows) == len(tree.rows) and max(r.person.generation for r in rows) >= 11
    assert named["Nero"].entry == 4 and named["Nero"].tone == 2 and not named["Nero"].household
    assert named["Nero"].person.generation == 9 and named["Jessiana"].person.generation == 1
    assert named["Jessie"].household and named["Jessie"].entry == 0 and named["Jessie"].problem is None
    assert named["Prisma"].problem == sk.NO_TONE_YET, "a household member the file has no tone for yet"
    assert named["Trishella"].problem == sk.NO_ENTRY, "the dead the file never saw: grayed, with why"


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


def test_a_generation_set_flows_down_and_apply_writes_the_dead_too(app, save, monkeypatch):
    dialog = app.skin_tones()
    try:
        boxes = [w for w in walk(dialog) if w.winfo_class() == "TCombobox"]
        assert any(list(w.cget("values")) == [str(n) for n in range(1, 31)] for w in boxes), "generations 1 to 30"
        dialog._vf2_generation_var.set("9")
        dialog._vf2_show_generation()
        assert {"Nero", "Geometry", "Trishella"} <= {r.person.name for r in dialog._vf2_generation_rows()}
        texts = [str(w.cget("text")) for w in walk(dialog) if w.winfo_class() == "TLabel"]
        assert sk.NO_ENTRY in texts, "a grayed-out row says why (Trishella: the file keeps no tone for her)"
        dialog._vf2_whole_var.set("S9 Dark")
        dialog._vf2_set_generation()
        t = tone_texts(dialog)
        assert t["Nero"] == t["Geometry"] == "S9 Dark"
        assert t["Jessie"] == t["Cocoa"] == "S9 Dark", "their daughters follow by the inheritance rule"
        son = sk.tone_label(sk.inherited_tone(4, 9))
        assert t["Doc"] == t["Marcetto"] == son, "and Jessie's sons, from Marcino's S4 and her S9"
        assert t["Marcino"] == "S4 Light olive", "a married-in spouse is not touched"
        assert t["Jessiana"] == "S7 Medium brown", "another generation is not touched"
        assert is_red_bold(dialog, "Nero") and is_red_bold(dialog, "Doc")
        rows = {m.name: box for m, box in dialog._vf2_state["rows"]}
        assert rows["Jessie"].get() == "S9 Dark", "the household list shows the same box"
        assert str(dialog._vf2_apply_button.cget("state")) == "normal"
        asked = []
        monkeypatch.setattr(vf2_tools_gui.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
        dialog._vf2_start()
        assert "Nero (not in the house): S2 Fair -> S9 Dark" in asked[0][1]
        assert "Jessie: S3 Light golden -> S9 Dark" in asked[0][1]
        tones = sk.read_file(sk.sidecar_path(save, 1).read_bytes())
        s = sk.inherited_tone(4, 9)
        assert [e.tone for e in tones.entries] == [9, 4, s, s, 9, 9, 9, 7, 1]
        text = (save / LOGS / "Family History 1.txt").read_bytes().decode("utf-8")
        assert text.count("] Appearance changed") == 6 and "How: Skin Tones window, By generation" in text
        assert sb.list_backups(save)[0].before_skin_tones
    finally:
        dialog.destroy()


def test_a_tone_set_by_hand_is_never_overwritten_and_each_person_has_their_own(app, save):
    dialog = app.skin_tones()
    try:
        dialog._vf2_generation_var.set("10")
        dialog._vf2_show_generation()
        dialog._vf2_generation_pick("Cocoa", "S1 Porcelain")           # by hand
        dialog._vf2_generation_var.set("9")
        dialog._vf2_show_generation()
        dialog._vf2_generation_pick("Nero", "S10 Ebony")               # one person of generation 9 on his own
        t = tone_texts(dialog)
        assert t["Nero"] == "S10 Ebony" and t["Geometry"] == "S6 Warm brown"
        assert t["Cocoa"] == "S1 Porcelain", "set by hand: autofill leaves it"
        assert t["Jessie"] == sk.tone_label(sk.inherited_tone(10, 6)), "her sister follows"
        dialog._vf2_whole_var.set("S2 Fair")
        dialog._vf2_set_generation()
        assert tone_texts(dialog)["Nero"] == "S10 Ebony", "a whole-generation Set keeps a hand-set tone"
        assert tone_texts(dialog)["Geometry"] == "S2 Fair"
        assert tone_texts(dialog)["Cocoa"] == "S1 Porcelain"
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
