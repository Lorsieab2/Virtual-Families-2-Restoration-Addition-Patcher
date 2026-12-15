"""Write Family Roster (src/vf2_family_roster.py, the owner's #40): the Virtual Villagers patcher's Village Population
roster for one Virtual Families 2 save, written on demand from the Tools tab and the Family Tree Maker.

The roster of the ten-generation fixture save (tests/fixtures/vf2_saves) is pinned word for word by
tests/fixtures/family_roster/vf2_ten_generations.txt. Every save and file here is in tmp_path."""
from __future__ import annotations

import gzip
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tests"))

import vf2_family_roster as roster  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_save_reader as reader  # noqa: E402
import vf2_skin_tones as skin  # noqa: E402
import vf2_tree_memory as tree_memory  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "vf2_saves"
GOLDEN = ROOT / "tests" / "fixtures" / "family_roster" / "vf2_ten_generations.txt"
WHEN = datetime(2026, 12, 14, 9, 30, 0)
FOLDER = "Virtual Families 2 - Modded B209"
SLOT = 4


def make_save_folder(base: Path) -> Path:
    """The ten-generation family in Save 4, with a Skin Tones file (the first couple's father and first child) and a
    Family History log that records one revival (Marcino)."""
    folder = base / FOLDER
    lp.long_path(folder).mkdir(parents=True, exist_ok=True)
    data = gzip.decompress((FIXTURES / "ten_generations_slot4.ldw.gz").read_bytes())
    lp.long_path(folder / "Virtual Families 24.ldw").write_bytes(data)
    first = reader.parse_family_save(data).family_tree.generations[0]

    def entry(peep, tone, place):
        return skin.Entry(-1, peep.gender, peep.name.encode("cp1252").ljust(26, b"\0"), tone, tone, peep.head,
                          peep.body, (1, 0), (place, 0), place + 1)
    tones = skin.sidecar_path(folder, 4)
    lp.long_path(tones.parent).mkdir(parents=True, exist_ok=True)
    lp.long_path(tones).write_bytes(skin.make_file(skin.ToneFile(skin.fnv1a64(data), len(data), 10, 0, 1, (
        entry(first.parent1, 10, 0), entry(first.children[0], 1, 2)))))
    logs = gen.slot_root(folder, 4) / "Logs" / "Family History"
    lp.long_path(logs).mkdir(parents=True, exist_ok=True)
    lp.long_path(logs / "Family History 1.txt").write_bytes(
        b"Family: Lorsieab2 (Save 4)\r\n\r\n[2026-11-01 09:30:00] Revived 1\r\n  Name: Marcino\r\n  Age: 18\r\n"
        b"  Sex: Male\r\n  Head: 38\r\n  Body: 28\r\n  Age at death: 17\r\n  How: Revive a Family Member\r\n\r\n")
    return folder


def text_of(path: Path) -> str:
    raw = lp.long_path(path).read_bytes()
    assert b"\n" not in raw.replace(b"\r\n", b""), "Windows line ends only"
    return raw.decode("utf-8").replace("\r\n", "\n")


def blocks(text: str) -> list[str]:
    return [b for b in text.split("\n\n") if b.startswith("Family member ")]


def synthetic(count: int, tribe: str = "Bigfamily") -> gen.Village:
    """A family of ``count`` living people, none related (the roster only lists them)."""
    people = {k: gen.Person(k, f"Member {k + 1}", k % 50, k % 40, sex=("Male", "Female")[k % 2], alive=True,
                            birth_record=k)
              for k in range(count)}
    village = gen.Village(gen.GAME, 1, tribe, people)
    gen.finish(village)
    return village


# ------------------------------------------------------------------ the file
def test_the_roster_of_the_ten_generation_save_is_the_golden_file(tmp_path):
    folder = make_save_folder(tmp_path)
    written = roster.write_roster(folder, 4, when=WHEN)
    path = folder / "Virtual Families 2 Patcher" / "Save 4" / "Logs" / "Family Roster" / "Family Roster.txt"
    assert written.paths == [path] and written.people == 30 and not written.removed
    assert text_of(path) == GOLDEN.read_text(encoding="utf-8")
    assert sorted(p.name for p in path.parent.iterdir()) == ["Family Roster.txt"]


def test_each_field_is_read_from_the_save_and_the_patchers_files(tmp_path):
    text = text_of(roster.write_roster(make_save_folder(tmp_path), 4, when=WHEN).paths[0])
    by_name = {b.split("\n")[1][len("  Name: "):]: b for b in blocks(text)}
    marcino = by_name["Marcino"]
    for line in ("  Generation: X", "  Sex: Male", "  Spouse: Jessie", "  Career: Master Food Photographer",
                 "  Revived: yes"):
        assert line + "\n" in marcino + "\n", (line, marcino)
    doc = by_name["Doc"]
    assert "  Parents:\n    Father: Marcino\n      Head: 38\n      Body: 28\n    Mother: Jessie\n" in doc
    assert "  Revived: no" in doc and "Parents:" not in marcino
    assert "  Likes: pinball\n" in by_name["Jessie"] and "  Dislikes: ants" in by_name["Star"]
    assert "Alive:" not in text and "Left home" not in text


def test_the_real_save_lists_its_thirty_family_members_at_home_and_no_one_else(tmp_path):
    """93 family members in the records: 63 died or no longer in the house (Jessiana, whose Skin Tones entry the
    save folder keeps, among them), and 30 at home -- the 30 listed."""
    folder = make_save_folder(tmp_path)
    village = gen.load_village(folder, gen.GAME, 4)
    at_home = sorted(p.name for p in village.known() if p.alive and not p.left_home)
    assert len(village.known()) == 93 and len(at_home) == 30
    text = text_of(roster.write_roster(folder, 4, when=WHEN).paths[0])
    assert sorted(b.split("\n")[1][len("  Name: "):] for b in blocks(text)) == at_home
    assert "\nFamily members at home: 30\n" in text
    for gone in ("Jessiana", "Crimson", "Lucky", "Cocoa", "Nero"):
        assert f"  Name: {gone}\n" not in text, gone


def test_the_save_and_the_other_files_are_only_read(tmp_path):
    folder = make_save_folder(tmp_path)
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    roster.write_roster(folder, 4, when=WHEN)
    after = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    assert {p: b for p, b in after.items() if p in before} == before
    assert sorted(set(after) - set(before)) == [roster.roster_path(folder, 4)]


def test_writing_again_replaces_the_roster(tmp_path):
    folder = make_save_folder(tmp_path)
    path = roster.write_roster(folder, 4, when=WHEN).paths[0]
    roster.write_roster(folder, 4, when=datetime(2026, 12, 15, 8, 0, 0))
    assert "Written: 2026-12-15 08:00:00" in text_of(path)


def test_an_empty_family_writes_the_heading_and_no_one(tmp_path):
    written = roster.write_roster(tmp_path, 2, when=WHEN, village=synthetic(0, tribe=""))
    assert text_of(written.paths[0]) == ("Virtual Families 2 Family Roster\nFamily: (no name) (Save 1)\n"
                                         "Written: 2026-12-14 09:30:00\nFamily members at home: 0\n\n")


# ------------------------------------------------------------------ only the living, like Virtual Villagers
def every_kind_of_member() -> gen.Village:
    """One family member of each kind the records hold: at home (one expecting twins, one adopted, one revived), and
    gone -- died, left home for college or Boarding School (alive, the save's left-home flag), taken by The Talent
    Scout, divorced away, no longer in the house -- and two babies on the way."""
    P = gen.Person
    people = {
        0: P(0, "Athome", 10, 11, sex="Male", age=800, alive=True, birth_record=0, partner=1, skin_tone=10),
        1: P(1, "Widow", 12, 13, sex="Female", age=700, gone="died", cause="Old age", birth_record=1),
        2: P(2, "College", 14, 15, sex="Female", age=360, alive=True, left_home=True, father=0, mother=1,
             left_how="College is going to college!", birth_record=2),
        3: P(3, "Boarding", 16, 17, sex="Male", age=240, alive=True, left_home=True, father=0, mother=1,
             left_how="Boarding School", birth_record=3),
        4: P(4, "Scouted", 18, 19, sex="Female", age=300, gone="left", left_home=True, father=0, mother=1,
             event="The Talent Scout", birth_record=4),
        5: P(5, "Divorced", 20, 21, sex="Female", age=600, gone="left", divorced=True, partner=0,
             event="Divorce Spouse", birth_record=5),
        6: P(6, "Gone", 22, 23, sex="Male", age=500, gone="left", birth_record=6),
        7: P(7, "Mother", 24, 25, sex="Female", age=520, alive=True, expecting=True, partner=0, birth_record=7),
        8: P(8, "Unborn", 26, 27, sex="Male", upcoming=True, father=0, mother=7, birth_record=8),
        9: P(9, "Unborn twin", 28, 29, sex="Female", upcoming=True, father=0, mother=7, birth_record=9),
        10: P(10, "Adoptee", 30, 31, sex="Male", age=100, alive=True, adopted=True, event="The Little Visitor",
              birth_record=10),
        11: P(11, "Revived", 32, 33, sex="Female", age=420, alive=True, father=0, mother=1, birth_record=11),
    }
    village = gen.Village(gen.GAME, 1, "Everykind", people)
    gen.finish(village)
    return village


def test_only_the_living_at_home_are_listed_like_the_virtual_villagers_roster(tmp_path):
    """The owner (#40): "Only the living, like VV". The Virtual Villagers roster writes a villager only when
    living_villager passes (native/population_export/population_export.c:983-988, used at 1731): a live record of the
    village, not a look-alike, health above 0. So the roster lists the family members living at home; the dead, those
    who left home or the house, and the babies not yet born stay in the logs and the family tree."""
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=every_kind_of_member())
    text = text_of(written.paths[0])
    names = [b.split("\n")[1][len("  Name: "):] for b in blocks(text)]
    assert sorted(names) == ["Adoptee", "Athome", "Mother", "Revived"]
    assert written.people == 4 and "\nFamily members at home: 4\n" in text
    for gone in ("Widow", "College", "Boarding", "Scouted", "Divorced", "Gone", "Unborn", "Unborn twin"):
        assert f"  Name: {gone}\n" not in text, gone
    for word in ("Alive:", "Cause of death", "Left home", "(at death)"):
        assert word not in text, word
    by_name = {b.split("\n")[1][len("  Name: "):]: b for b in blocks(text)}
    # The departed are still named where a living member's own block names them, as Virtual Villagers' Parents.
    assert "  Spouse: Widow\n" in by_name["Athome"] and "    Mother: Widow\n" in by_name["Revived"]
    assert "  Expecting: yes\n  Babies on the way: 2\n" in by_name["Mother"]
    assert "  Skin tone: Ebony\n" in by_name["Athome"]
    assert roster.describe(written).startswith("Write Family Roster: Everykind (Save 1): 4 family members at home ")


# ------------------------------------------------------------------ 256 a file
def test_a_family_over_256_people_goes_on_in_a_second_file(tmp_path):
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    first, second = written.paths
    assert first.name == "Family Roster.txt" and second.name == "Family Roster 2.txt"
    one, two = text_of(first), text_of(second)
    assert len(blocks(one)) == 256 and len(blocks(two)) == 44
    assert "File 1 of 2: family members 1 to 256\n" in one and "File 2 of 2: family members 257 to 300\n" in two
    assert blocks(two)[0].startswith("Family member 257\n  Name: Member 257\n")
    assert "Family members at home: 300\n" in one and "Family members at home: 300\n" in two


def test_a_smaller_family_deletes_the_files_a_larger_one_left(tmp_path):
    roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    folder = roster.roster_folder(tmp_path, 1)
    (folder / "Family Roster 3.txt").write_text("stale", encoding="utf-8")
    (folder / "Notes.txt").write_text("the player's own", encoding="utf-8")
    written = roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(10))
    assert sorted(p.name for p in written.removed) == ["Family Roster 2.txt", "Family Roster 3.txt"]
    assert sorted(p.name for p in folder.iterdir()) == ["Family Roster.txt", "Notes.txt"]
    assert "File 1 of" not in text_of(written.paths[0]) and len(blocks(text_of(written.paths[0]))) == 10


# ------------------------------------------------------------------ .tmp, then replace
def test_a_failed_replace_leaves_the_old_roster_and_no_temporary_file(tmp_path, monkeypatch):
    folder = make_save_folder(tmp_path)
    path = roster.write_roster(folder, 4, when=WHEN).paths[0]
    old = lp.long_path(path).read_bytes()

    def refuse(*_args):
        raise PermissionError("the file is open in another program")
    monkeypatch.setattr(roster.os, "replace", refuse)
    with pytest.raises(PermissionError):
        roster.write_roster(folder, 4, when=datetime(2026, 12, 15, 8, 0, 0))
    assert lp.long_path(path).read_bytes() == old
    assert sorted(p.name for p in path.parent.iterdir()) == ["Family Roster.txt"]


def test_a_write_that_fails_part_way_publishes_nothing(tmp_path, monkeypatch):
    roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    folder = roster.roster_folder(tmp_path, 1)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    real = roster._write_file
    calls = []

    def second_fails(path, text):
        calls.append(path.name)
        if len(calls) == 2:
            real(path, text[:100])                  # half a file on the disk, then the disk is full
            raise OSError(28, "There is not enough space on the disk")
        real(path, text)
    monkeypatch.setattr(roster, "_write_file", second_fails)
    with pytest.raises(OSError):
        roster.write_roster(tmp_path, 1, when=datetime(2026, 12, 15, 8, 0, 0), village=synthetic(400))
    assert [re.sub(r"\.[0-9]+-[0-9]+-[0-9]+\.tmp$", ".tmp", name) for name in calls] == \
        ["Family Roster.txt.tmp", "Family Roster 2.txt.tmp"]
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_a_replace_that_fails_part_way_puts_the_earlier_files_back(tmp_path, monkeypatch):
    """File 2 open in another program: file 1, already replaced, gets its old text back."""
    roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    folder = roster.roster_folder(tmp_path, 1)
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    real = os.replace
    replaced = []

    def second_locked(source, destination):
        replaced.append(os.path.basename(destination))
        if len(replaced) == 2:
            raise PermissionError(13, "The file is open in another program")
        return real(source, destination)
    monkeypatch.setattr(roster.os, "replace", second_locked)
    with pytest.raises(PermissionError):
        roster.write_roster(tmp_path, 1, when=datetime(2026, 12, 15, 8, 0, 0), village=synthetic(400))
    monkeypatch.undo()
    assert replaced[:2] == ["Family Roster.txt", "Family Roster 2.txt"]
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_a_first_roster_that_fails_part_way_leaves_no_file(tmp_path, monkeypatch):
    real = os.replace
    replaced = []

    def second_locked(source, destination):
        replaced.append(os.path.basename(destination))
        if len(replaced) == 2:
            raise PermissionError(13, "The file is open in another program")
        return real(source, destination)
    monkeypatch.setattr(roster.os, "replace", second_locked)
    with pytest.raises(PermissionError):
        roster.write_roster(tmp_path, 1, when=WHEN, village=synthetic(300))
    monkeypatch.undo()
    assert list(roster.roster_folder(tmp_path, 1).iterdir()) == []


def test_generations_the_save_dropped_are_counted_as_the_family_tree_counts_them(tmp_path):
    """Past 30 generations the game drops the oldest record (MakeRoomInTree); the Family Tree Maker's tree file
    remembers them, so its generations go on counting. The roster counts as the tree does (here two generations the
    save no longer holds: Marcino's X is XII), and the tree file is only read."""
    folder = make_save_folder(tmp_path)
    gen.load_village(folder, gen.GAME, SLOT, remember=True)                # the tree opened once: its file
    path = tree_memory.tree_file(folder, SLOT)
    data = tree_memory.read_tree_file(path)
    for m in data["members"]["list"]:
        m["seat"] = re.sub(r"^g(\d+)\.", lambda g: f"g{int(g[1]) + 2}.", m["seat"])
    tree_memory.write_tree_file(path, data)
    kept = lp.long_path(path).read_bytes()
    text = text_of(roster.write_roster(folder, SLOT, when=WHEN).paths[0])
    by_name = {b.split("\n")[1][len("  Name: "):]: b for b in blocks(text)}
    assert "  Generation: XII\n" in by_name["Marcino"] + "\n", by_name["Marcino"]
    assert len(by_name) == 30
    assert lp.long_path(path).read_bytes() == kept


def test_an_unreadable_save_writes_nothing(tmp_path):
    (tmp_path / "Virtual Families 21.ldw").write_bytes(b"broken")
    with pytest.raises(gen.GenealogyError):
        roster.write_roster(tmp_path, 1)
    assert not lp.long_path(roster.roster_folder(tmp_path, 1)).exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows' path length limit")
def test_a_save_folder_past_the_path_limit(tmp_path):
    deep = tmp_path / ("a long folder name " * 6).strip() / ("another long folder " * 6).strip()
    folder = make_save_folder(deep)
    written = roster.write_roster(folder, 4, when=WHEN)
    assert lp.too_long(written.paths[0])
    assert text_of(written.paths[0]) == GOLDEN.read_text(encoding="utf-8")
    assert "\\\\?\\" not in roster.describe(written) and str(written.paths[0]) in roster.describe(written)


def test_the_run_log_line_names_the_family_the_count_and_the_file(tmp_path):
    written = roster.write_roster(make_save_folder(tmp_path), 4, when=WHEN)
    assert roster.describe(written) == (f"Write Family Roster: Lorsieab2 (Save 4): 30 family members at home "
                                        f"written to {written.paths[0]}.")
    two = roster.write_roster(tmp_path, 2, when=WHEN, village=synthetic(300))
    assert "(and 1 more files beside it)" in roster.describe(two)


def test_the_module_ships_in_the_bundle():
    sys.path.append(str(ROOT / "work"))
    import export_offline_patch_bundle as exporter
    import verify_offline_bundle_zip as verifier
    assert "vf2_family_roster.py" in exporter.GUI_TOOL_FILES and "vf2_family_roster.py" in verifier.REQUIRED_RUNNERS
    assert (ROOT / "src" / "vf2_family_roster.py").read_bytes() == (ROOT / "work" / "vf2_family_roster.py").read_bytes()


# ------------------------------------------------------------------ the windows
@pytest.fixture(scope="module")
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


class NoGame:
    def find_game(self, save_folder_name):
        return []

    def suspend(self, pid, exe_name):
        raise AssertionError("no game is running")

    def resume(self, handle):
        pass


@pytest.fixture
def app(tk_root, tmp_path):
    import tkinter as tk
    import offline_vf2_patcher_gui as gui
    import vf2_save_backup as sb
    import vf2_tools_gui
    documents = tmp_path / "Documents"
    make_save_folder(documents / "LDW")
    shown = []
    with mock.patch.object(gui, "local_settings_path", lambda base_dir=None: tmp_path / "settings.json"), \
            mock.patch.object(sb, "documents_folder", lambda: documents), \
            mock.patch.object(sb, "WindowsProcesses", NoGame), \
            mock.patch.object(vf2_tools_gui, "load_tree_settings", lambda path=None: {}), \
            mock.patch.object(vf2_tools_gui, "save_tree_settings", lambda *a, **k: None), \
            mock.patch.object(gui.messagebox, "showinfo", lambda *a, **k: shown.append(("showinfo", a))), \
            mock.patch.object(gui.messagebox, "showerror", lambda *a, **k: shown.append(("showerror", a))):
        top = tk.Toplevel(tk_root)
        top.withdraw()
        window = gui.VF2PatcherGUI(top)
        window._run_with_wait = lambda message, work, keep_open=False: work()
        window.shown = shown
        window.save = documents / "LDW" / FOLDER
        yield window
        for pending in tk_root.tk.splitlist(tk_root.tk.call("after", "info")):
            tk_root.tk.call("after", "cancel", pending)
        top.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def test_write_family_roster_is_on_the_tools_tab_with_a_question_mark(app):
    links = [str(w.cget("text")) for w in walk(app.tools_tab) if w.winfo_class() == "TLabel"]
    assert "Write Family Roster..." in links and "family_roster" in app.help_keys


def test_the_dialog_writes_the_chosen_familys_roster_and_logs_it(app):
    dialog = app.write_family_roster()
    try:
        texts = [str(w.cget("text")) for w in walk(dialog) if w.winfo_class() in ("TButton", "TLabel")]
        assert "Write Family Roster" in texts and "Close" in texts
        picked = dialog._vf2_slot_list.curselection()
        assert len(picked) == 1 and dialog._vf2_slot_list.get(picked[0]).startswith("Save 4: Lorsieab2")
        assert str(dialog._vf2_go_button.cget("state")) == "normal"
        dialog._vf2_start()
        path = roster.roster_path(app.save, 4)
        assert lp.long_path(path).is_file() and len(blocks(text_of(path))) == 30
        log = app.log_text.get("1.0", "end")
        assert f"Write Family Roster: Lorsieab2 (Save 4): 30 family members at home written to {path}." in log
        assert app.shown[-1][0] == "showinfo" and str(path) in app.shown[-1][1][1]
        assert "Write Family Roster" in app.status_var.get()
    finally:
        dialog.destroy()


def test_a_failed_write_is_shown_and_logged_and_leaves_nothing(app, monkeypatch):
    def refuse(*_args):
        raise PermissionError("the file is open in another program")
    monkeypatch.setattr(roster.os, "replace", refuse)
    dialog = app.write_family_roster()
    try:
        dialog._vf2_start()
        assert app.shown[-1][0] == "showerror" and "another program" in app.shown[-1][1][1]
        assert "ERROR: Write Family Roster" in app.log_text.get("1.0", "end")
        assert not any(lp.long_path(roster.roster_folder(app.save, 4)).iterdir())
    finally:
        dialog.destroy()


def test_no_family_saves_are_reported(app):
    import shutil
    shutil.rmtree(lp.long_path(app.save))
    assert app.write_family_roster() is None
    assert app.shown[-1][0] == "showinfo" and "family saves were found" in app.shown[-1][1][1]


def test_the_family_tree_makers_tools_menu_writes_the_roster(tk_root, tmp_path, monkeypatch):
    import vf2_family_tree as ft
    import vf2_family_tree_window as w
    from test_family_tree import FakeApp
    shown = []
    monkeypatch.setattr(w.messagebox, "showinfo", lambda *a, **k: shown.append(a))
    folder = make_save_folder(tmp_path)
    village = gen.load_village(folder, gen.GAME, 4)
    fake = FakeApp(tk_root)
    logged = []
    fake._append_log = logged.append
    ed = w.TreeEditor(fake, folder, gen.GAME, 4, gen.GAME_TITLE, None, village, ft.Edits())
    try:
        ed.withdraw()
        menu = ed.nametowidget(ed.cget("menu"))
        names = [menu.entrycget(k, "label") for k in range(menu.index("end") + 1)]
        tools = ed.nametowidget(menu.entrycget(names.index("Tools"), "menu"))
        labels = {tools.entrycget(k, "label"): k for k in range(tools.index("end") + 1) if tools.type(k) == "command"}
        assert "Write Family Roster" in labels
        tools.invoke(labels["Write Family Roster"])
        path = roster.roster_path(folder, 4)
        assert len(blocks(text_of(path))) == 30
        assert logged and logged[0].startswith("Write Family Roster: Lorsieab2 (Save 4): 30 family members at home")
        assert "Family Roster" in ed.status.get() and str(path) in shown[-1][1]
    finally:
        ed.destroy()


def test_rosters_written_at_once_are_whole_and_leave_no_temporary_file(tmp_path):
    """Four writes of one save's roster (two files each) released together by a barrier, many rounds: no error, both
    files whole, and no temporary file left."""
    import threading
    village = synthetic(300)
    for round_ in range(15):
        folder = tmp_path / f"Round {round_}"
        barrier, errors = threading.Barrier(4), []

        def write() -> None:
            try:
                barrier.wait()
                roster.write_roster(folder, 1, when=WHEN, village=village)
            except BaseException as exc:            # noqa: BLE001 (any error fails the test, below)
                errors.append(exc)

        threads = [threading.Thread(target=write) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert errors == []
        target = roster.roster_folder(folder, 1)
        assert sorted(p.name for p in target.iterdir()) == ["Family Roster 2.txt", "Family Roster.txt"]
        assert len(blocks(text_of(target / "Family Roster.txt"))) == 256
        assert len(blocks(text_of(target / "Family Roster 2.txt"))) == 44
