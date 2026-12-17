"""Links on the way to the files other than logs that the save tools rewrite in place: the saves' sidecars (Children,
Outfits, Revive, Skin Tones ...), the Names file, the Last Names file, the Family Tree Maker's tree file and the
reconciliation's answers file (tests/test_link_safe_log_edits.py has the logs).

Each of these files belongs with the save and with the others: a sidecar names the save's hash and size, the Names file
the save's short forms, the tree file the family. A tool that wrote some and skipped one behind a link would leave
them disagreeing, so a tool that would write one through a link (a junction or a symbolic link, the file or any folder
from the save folder down: vf2_long_paths.link_in_the_way) refuses with nothing changed, before its backup: Rename
Family, Last Names, Repair Saves & Logs, Skin Tones, Game Speed, the answers file. The Family Tree Maker's memory
(vf2_tree_memory.remember) only adds to what the save shows, so a tree file behind a link is left alone with a note.
The reconciliation report refused for a link gets a Run Log line as well as the window's line.

The junctions are real (mklink /J), made only inside the test's own tmp_path, and point at a folder outside the save
folder whose files must stay byte for byte as they were. Each is removed by itself (os.rmdir on the link, never
recursively) in a finally. The tests skip when mklink /J cannot make one.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
import types
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_answered_questions as aq  # noqa: E402
import vf2_game_speed as gs  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_last_names as L  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_reconcile as rc  # noqa: E402
import vf2_reconcile_view as view  # noqa: E402
import vf2_rename_family as rf  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_skin_tones as sk  # noqa: E402
import vf2_tree_memory as tm  # noqa: E402
from test_game_speed import unix_after  # noqa: E402
from test_last_names import ELSA, NoGame, fixture, give  # noqa: E402
from test_reconcile import family, watched  # noqa: E402,F401
from test_tree_last_names import folder, with_log_and_files  # noqa: E402,F401
from test_vf2_skin_tones import FAMILY, build  # noqa: E402

pytestmark = pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")

WHEN = datetime(2026, 12, 14, 9, 0, 0)
LINKED = "is a link (a junction or a symbolic link)"
REFUSED = re.escape(LINKED)


@pytest.fixture
def junction(tmp_path):
    """make(link, target): a directory junction at ``link`` (inside tmp_path) pointing at ``target``; skips the test
    when mklink /J cannot make one. Each is removed by itself (os.rmdir on the link, never recursively) afterwards."""
    made: list[Path] = []

    def make(link: Path, target: Path) -> Path:
        assert link.is_relative_to(tmp_path) and target.is_relative_to(tmp_path)
        link.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if result.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        made.append(link)
        return link

    try:
        yield make
    finally:
        for link in reversed(made):
            if lp.is_link(link):
                os.rmdir(link)


@pytest.fixture
def save(tmp_path):
    """A save folder with the family in slot 1 (a copy of a real save fixture) and its Skin Tones file."""
    where = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded B202"
    where.mkdir(parents=True)
    (where / r.save_file_name(0)).write_bytes(fixture("settings_slot0.ldw.gz"))
    data = fixture("one_generation_slot3.ldw.gz")
    (where / r.save_file_name(1)).write_bytes(data)
    tones = sk.sidecar_path(where, 1)
    tones.parent.mkdir(parents=True)
    tones.write_bytes(build(data, FAMILY))
    return where


def snapshot(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder`` (never through a link, never the Backups) and its bytes."""
    return {(here / name).relative_to(folder).as_posix(): (here / name).read_bytes()
            for here, dirs, files in lp.walk(folder) for name in files
            if sb.BACKUPS_FOLDER not in (here / name).relative_to(folder).parts}


def move_out(place: Path, outside: Path, junction) -> Path:
    """``place`` (a folder in the save folder) moved to ``outside`` with a sentinel, and a junction left in its stead."""
    outside.parent.mkdir(parents=True, exist_ok=True)
    if place.exists():
        shutil.move(str(place), str(outside))
    else:
        outside.mkdir(parents=True)
    (outside / "sentinel.txt").write_bytes(b"outside the save folder")
    return junction(place, outside)


def refused(tmp_path, folder, call, error) -> None:
    """``call`` raises ``error`` for the link, and neither the save folder nor the place outside changes."""
    before, outside = snapshot(folder), snapshot(tmp_path / "Outside")
    with pytest.raises(error, match=REFUSED):
        call()
    assert snapshot(folder) == before and snapshot(tmp_path / "Outside") == outside
    assert sb.list_backups(folder) == [], "refused before the backup"


# ------------------------------------------------------------------ the rule


def test_link_in_the_way_finds_a_link_from_the_root_down(tmp_path, junction):
    (tmp_path / "Outside").mkdir()
    link = junction(tmp_path / "Save" / "Data", tmp_path / "Outside")
    assert lp.link_in_the_way(tmp_path / "Save", [tmp_path / "Save" / "a.ldw", link / "b.dat"]) == link
    assert lp.link_in_the_way(tmp_path / "Save", [tmp_path / "Save" / "a.ldw", tmp_path / "Elsewhere" / "c"]) is None
    assert lp.link_in_the_way(link, [link / "b.dat"]) is None, "the root itself is the caller's"


# ------------------------------------------------------------------ the tools refuse


def test_rename_family_never_rekeys_a_sidecar_through_a_link(save, tmp_path, junction):
    move_out(sk.sidecar_path(save, 1).parent, tmp_path / "Outside", junction)
    refused(tmp_path, save, lambda: rf.rename_family(save, 1, "The Smiths", processes=NoGame(), now=WHEN),
            rf.RenameError)


def test_rename_family_never_writes_the_names_file_through_a_link(save, tmp_path, junction):
    import vf2_names as names
    move_out(names.names_path(save, 1).parent, tmp_path / "Outside", junction)
    whole = "The Magnificent Fitzgerald-Montgomery Family of Wielkopolska"
    refused(tmp_path, save, lambda: rf.rename_family(save, 1, whole, processes=NoGame(), now=WHEN), rf.RenameError)


def test_last_names_never_write_the_last_names_file_through_a_link(save, tmp_path, junction):
    move_out(L.record_path(save, 1).parent, tmp_path / "Outside", junction)
    refused(tmp_path, save, lambda: give(save, {ELSA: "Lee"}), L.LastNamesError)


def test_repair_never_rewrites_the_tree_file_through_a_link(folder, tmp_path, junction):  # noqa: F811
    with_log_and_files(folder)
    move_out(tm.tree_file(folder, 1).parent, tmp_path / "Outside", junction)
    refused(tmp_path, folder, lambda: lt.repair(folder, 1, {"tree_last_names"}, processes=NoGame(), now=WHEN),
            lt.LogToolError)


def test_skin_tones_never_write_their_file_through_a_link(save, tmp_path, junction):
    move_out(sk.sidecar_path(save, 1).parent, tmp_path / "Outside", junction)
    refused(tmp_path, save, lambda: sk.set_tones(save, 1, {0: 5}, processes=NoGame(), now=WHEN), sk.SkinToneError)


def test_game_speed_never_rematches_a_sidecar_through_a_link(save, tmp_path, junction):
    move_out(sk.sidecar_path(save, 1).parent, tmp_path / "Outside", junction)
    data = (save / r.save_file_name(1)).read_bytes()
    refused(tmp_path, save, lambda: gs.set_speed(save, 1, gs.NORMAL_NAME, NoGame(), WHEN, unix_after(data, 60)),
            gs.SpeedError)


def test_the_answers_are_never_written_through_a_link(tmp_path, junction):
    where = tmp_path / "Save"
    where.mkdir()
    move_out(aq.path(where, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    asked = [aq.Question("q1", "Which?", ["A", "B"], "Which?", ["A", "B"])]
    with pytest.raises(OSError, match=REFUSED):
        aq.keep(where, 1, "Smith", asked, {"q1": "A"}, now=WHEN)
    assert snapshot(tmp_path / "Outside") == outside


def test_the_tools_still_write_with_no_link(tmp_path):
    where = tmp_path / "Save"
    where.mkdir()
    asked = [aq.Question("q1", "Which?", ["A", "B"], "Which?", ["A", "B"])]
    assert aq.keep(where, 1, "Smith", asked, {"q1": "A"}, now=WHEN) and aq.path(where, 1).is_file()


def test_the_tree_maker_never_saves_or_deletes_the_tree_through_a_link(folder, tmp_path, junction,  # noqa: F811
                                                                         monkeypatch):
    import vf2_family_tree_window as ftw
    move_out(tm.tree_file(folder, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    shown: list[str] = []
    monkeypatch.setattr(ftw.messagebox, "showerror", lambda title, text, **kw: shown.append(text))
    me = types.SimpleNamespace(folder=folder, slot=1, game=2, _sure=lambda question: True,
                               _tree_file=lambda: tm.tree_file(folder, 1))
    me._link_refused = lambda paths: ftw.TreeEditor._link_refused(me, paths)
    assert ftw.TreeEditor._save_tree(me) is False
    ftw.TreeEditor._delete_tree(me)
    assert len(shown) == 2 and all(LINKED in text for text in shown), shown
    assert snapshot(tmp_path / "Outside") == outside


def test_the_tree_maker_makes_no_folder_through_a_link_higher_up(folder, tmp_path, junction,  # noqa: F811
                                                                 monkeypatch):
    """A link above the tree's folder (the patcher's own folder for the save), the tree's folders not made yet: Save
    and Delete refuse before any folder is made, so nothing appears in the place the link names."""
    import vf2_family_tree_window as ftw
    patcher = gen.slot_root(folder, 1).parent
    assert not patcher.exists()
    move_out(patcher, tmp_path / "Outside", junction)
    before = sorted(p.relative_to(tmp_path / "Outside").as_posix() for p in (tmp_path / "Outside").rglob("*"))
    assert before == ["sentinel.txt"]
    shown: list[str] = []
    monkeypatch.setattr(ftw.messagebox, "showerror", lambda title, text, **kw: shown.append(text))
    me = types.SimpleNamespace(folder=folder, slot=1, game=2, _sure=lambda question: True)
    me._trees_folder = lambda: ftw.TreeEditor._trees_folder(me)
    me._tree_file = lambda: ftw.TreeEditor._tree_file(me)
    me._link_refused = lambda paths: ftw.TreeEditor._link_refused(me, paths)
    assert ftw.TreeEditor._save_tree(me) is False
    ftw.TreeEditor._delete_tree(me)
    assert len(shown) == 2 and all(LINKED in text for text in shown), shown
    after = sorted(p.relative_to(tmp_path / "Outside").as_posix() for p in (tmp_path / "Outside").rglob("*"))
    assert after == before, "no folder made through the link"


# ------------------------------------------------------------------ skipped with a word


def test_the_tree_memory_behind_a_link_is_neither_read_nor_written(folder, tmp_path, junction):  # noqa: F811
    with_log_and_files(folder)
    move_out(tm.tree_file(folder, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    village = gen.load_village(folder, slot=1, remember=True)
    assert any(LINKED in note for note in village.notes), village.notes
    assert snapshot(tmp_path / "Outside") == outside


@pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")
def test_a_report_refused_for_a_link_gets_a_run_log_line(watched, family, tmp_path, junction):  # noqa: F811
    from test_workers_never_touch_tk import _wait
    link = move_out(rc.report_path(family, 1).parent, tmp_path / "Outside", junction)
    outside = snapshot(tmp_path / "Outside")
    logged: list[str] = []
    watched._vf2_run_log = logged.append
    window = tk.Toplevel(watched)
    var = tk.StringVar(window)
    view.show(window, var, family, 1)
    _wait(watched, lambda: var.get().startswith("Reconciliation (read-only)"))
    assert "The report could not be written" in var.get()
    assert logged == [f"Reconciliation: the report of family slot 1 was not written: {lp.shown_path(link)} is a link "
                      "(a junction or a symbolic link) to another place, and nothing is ever written through a link.\n"]
    assert snapshot(tmp_path / "Outside") == outside
    window.destroy()


def test_the_patcher_window_hands_the_view_its_run_log():
    source = (ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
    assert "self.root._vf2_run_log = self._append_log" in source
