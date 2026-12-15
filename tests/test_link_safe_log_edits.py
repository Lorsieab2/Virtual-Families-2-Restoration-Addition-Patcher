"""Links on the way to a slot's logs, which the patcher's tools edit in place (the Virtual Villagers patcher's #1039,
"Never edit a log through a junction"): Rename Family's and every tool's record (vf2_family_history.appended_records,
append_record, Skin Tones), the Last Names renames in every Family History file (the Last Names window, Repair Saves &
Logs' last names, cut names and numbered names), Repair Saves & Logs' log additions, and the reconciliation report.

Path.iterdir, is_file and open go through a Windows junction, so a log reached through one is outside the save
folder: no log edit ever writes through a link, the file or any folder from the save folder down. A log edit there
is skipped (vf2_family_history.links, one Run Log line each), and the reconciliation report is refused. The logs that
are really in the save folder are edited exactly as before.

The junctions are real (mklink /J, which needs no administrator rights), made only inside the test's own tmp_path,
and point at a folder outside the save folder whose files must stay byte for byte as they were. Each is removed by
itself (os.rmdir on the link, never recursively) in a finally before tmp_path is cleaned. The tests skip when
mklink /J cannot make one. A Family History file that is itself a symbolic link needs a privilege these machines
lack, so that case is shown with vf2_long_paths.is_link answering for one file.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_family_history as fh  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_log_tools as log_tools  # noqa: E402
import vf2_long_paths as lp  # noqa: E402
import vf2_reconcile as rc  # noqa: E402
import vf2_rename_family as rf  # noqa: E402
import vf2_save_reader as r  # noqa: E402
import vf2_skin_tones as st  # noqa: E402
from test_last_names import ELSA, LOG, NoGame, fixture, give  # noqa: E402
from test_reconcile import family  # noqa: E402,F401

pytestmark = pytest.mark.skipif(os.name != "nt", reason="directory junctions are Windows'")

WHEN = datetime(2026, 12, 14, 9, 0, 0)
OUTSIDE_LOG = b"Family: Outsider (Save 1)\r\n[2026-01-01 00:00:00] Event 1\r\n  Name: Elsa\r\n    Head: 26\r\n"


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
    """A save folder with the family in slot 1 (a copy of a real save fixture) and no logs yet."""
    where = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded B202"
    where.mkdir(parents=True)
    (where / r.save_file_name(0)).write_bytes(fixture("settings_slot0.ldw.gz"))
    (where / r.save_file_name(1)).write_bytes(fixture("one_generation_slot3.ldw.gz"))
    return where


@pytest.fixture
def outside(tmp_path):
    """A folder outside every save folder, like a Family History folder: two logs and a sentinel."""
    place = tmp_path / "Outside"
    place.mkdir()
    (place / "Family History 1.txt").write_bytes(OUTSIDE_LOG)
    (place / "Family History 2.txt").write_bytes(OUTSIDE_LOG + b"    Body: 35")      # ends in the middle of a line
    (place / "sentinel.txt").write_bytes(b"not a log")
    return place


def snapshot(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder`` (never through a link) and its bytes."""
    return {(here / name).relative_to(folder).as_posix(): (here / name).read_bytes()
            for here, _dirs, files in lp.walk(folder) for name in files}


def add_history(folder: Path, *numbers: int, text: bytes = b"Family: Lorsieab2 (Save 1)\r\n") -> list[Path]:
    base = fh.history_folder(folder, 1)
    base.mkdir(parents=True, exist_ok=True)
    paths = []
    for number in numbers:
        path = base / f"Family History {number}.txt"
        path.write_bytes(text)
        paths.append(path)
    return paths


# ------------------------------------------------------------------ the rule


def test_no_log_is_listed_through_a_junction(save, outside, junction):
    link = junction(fh.history_folder(save, 1), outside)
    assert fh.files(save, 1) == [] and fh.every_file(save, 1) == [] and fh.appendable(save, 1) == []
    assert fh.links(save, 1) == [link] and fh.read(save, 1) is None


def test_a_junction_higher_up_is_found_from_the_save_folder_down(save, outside, junction, tmp_path):
    slot = tmp_path / "Elsewhere"
    (slot / "Logs").mkdir(parents=True)
    os.replace(outside, slot / "Logs" / "Family History")
    link = junction(gen.slot_root(save, 1), slot)
    assert fh.links(save, 1) == [link] and fh.files(save, 1) == []
    assert fh.links(save, 2) == []                     # another slot's log is not behind it


def test_a_junction_loop_in_the_log_folder_ends(save, junction):
    (path,) = add_history(save, 1)
    base = fh.history_folder(save, 1)
    junction(base / "Loop", base)
    junction(base / "Family History 2.txt", base)      # a folder link with a log's name
    assert fh.files(save, 1) == [path] == fh.every_file(save, 1)
    assert fh.links(save, 1) == [base / "Family History 2.txt"] and fh.appendable(save, 1) == []


def test_a_log_that_is_itself_a_link_is_left_out_and_gets_no_record(save, monkeypatch):
    first, second, third = add_history(save, 1, 2, 3)
    before = {p: p.read_bytes() for p in (first, second, third)}
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == third or real(path))
    assert fh.files(save, 1) == [first, second] == fh.every_file(save, 1)
    assert fh.links(save, 1) == [third] and fh.appendable(save, 1) == []
    assert fh.appended_records(save, 1, [("Repaired", [("How", "test")])], WHEN) is None
    assert fh.append_record(save, 1, "Repaired", [("How", "test")], WHEN) is None
    assert rf.log_rename(save, 1, "Lorsieab2", "New", WHEN) is None
    assert {p: p.read_bytes() for p in before} == before


def test_the_logs_really_in_the_save_folder_are_edited_as_before(save):
    (path,) = add_history(save, 1)
    assert fh.links(save, 1) == [] and fh.appendable(save, 1) == [path]
    assert fh.append_record(save, 1, "Repaired", [("How", "test")], WHEN) == path
    assert b"[2026-12-14 09:00:00] Repaired 1\r\n  How: test\r\n" in path.read_bytes()


# ------------------------------------------------------------------ the tools


def test_rename_family_adds_no_record_through_a_junction(save, outside, junction):
    before = snapshot(outside)
    junction(fh.history_folder(save, 1), outside)
    result = rf.rename_family(save, 1, "The Smiths", processes=NoGame(), now=WHEN)
    assert result.notes == []
    assert rf.save_name((save / r.save_file_name(1)).read_bytes()) == b"The Smiths", "the rename itself is done"
    assert snapshot(outside) == before


def test_last_names_never_rename_in_a_log_through_a_junction(save, outside, junction):
    (outside / "Family History 1.txt").write_bytes(fh.log_bytes(LOG))
    (outside / "Family History 2.txt").unlink()
    before = snapshot(outside)
    junction(fh.history_folder(save, 1), outside)
    result = give(save, {ELSA: "Lee"})
    assert result.renames
    assert not [p for p in result.changed if p.is_relative_to(fh.history_folder(save, 1))]
    assert snapshot(outside) == before, "neither renamed nor given a Renamed record"


def test_the_tools_records_are_never_added_through_a_junction(save, outside, junction):
    before = snapshot(outside)
    junction(fh.history_folder(save, 1), outside)
    assert fh.append_record(save, 1, "Game speed changed", [("How", "Game Speed window")], WHEN) is None
    assert rf.log_rename(save, 1, "Lorsieab2", "New", WHEN) is None
    assert st.log_changes(save, 1, [st.Change(member=None, old=1, new=2)], 1, WHEN) is None   # never written
    assert snapshot(outside) == before


def test_repair_plans_no_change_to_a_log_through_a_junction(save, outside, junction):
    before = snapshot(outside)
    junction(fh.history_folder(save, 1), outside)
    planned = [c.path for fix in log_tools.check(save, 1).repairs for c in fix.changes]
    assert not [p for p in planned if p.is_relative_to(fh.history_folder(save, 1))], planned
    assert snapshot(outside) == before


def _report_lines(checked) -> list[tuple[str, str, str]]:
    """(file, verdict, text) of each line of the rendered report."""
    out, current = [], None
    for line in checked.text.split("\n"):
        if line.startswith("== "):
            current = line[3:]
        elif line.strip():
            verdict, _, text = line.strip().partition(" ")
            out.append((current, verdict, text.strip()))
    return out


def test_check_says_a_log_folder_that_is_a_link_is_unchecked_not_missing(save, outside, junction):
    """A Family History folder that is itself a junction is still refused (never followed, as a link below it would
    be), and Check Saves & Logs gives the player that reason, not "there is no Family History log"."""
    before = snapshot(outside)
    link = junction(fh.history_folder(save, 1), outside)
    checked = log_tools.check(save, 1)
    assert "there is no Family History log" not in checked.text
    lines = [(f, v) for f, v, t in _report_lines(checked) if "reached through a link" in t]
    assert lines == [(log_tools._rel(save, link), "UNCHECKED")], checked.text
    notes = {row.id: row.note for row in checked.rows}
    import vf2_cut_names
    for kind in (log_tools.MISSING_DEATHS_ID, log_tools.RENAMED_ID, log_tools.LOST_ID, vf2_cut_names.KIND_ID):
        assert "reached through a link" in notes[kind], (kind, notes[kind])
        assert "there is no Family History log" not in notes[kind]
    assert snapshot(outside) == before


def test_check_names_a_log_file_that_is_a_link_and_checks_the_rest(save, monkeypatch):
    first, second = add_history(save, 1, 2)
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == second or real(path))
    checked = log_tools.check(save, 1)
    assert (log_tools._rel(save, second), "UNCHECKED") in [(f, v) for f, v, t in _report_lines(checked)
                                                          if "reached through a link" in t], checked.text
    assert "there is no Family History log" not in checked.text


def test_repair_adds_no_record_to_a_log_with_a_link_on_its_way(save, monkeypatch):
    first, second = add_history(save, 1, 2)
    ctx = type("Context", (), {"folder": save, "slot": 1, "notes": {}})()
    assert log_tools._log_behind_a_link(ctx, log_tools.MISSING_DEATHS_ID) is False and ctx.notes == {}
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == second or real(path))
    assert log_tools._log_behind_a_link(ctx, log_tools.MISSING_DEATHS_ID) is True
    assert "never edited through a link" in ctx.notes[log_tools.MISSING_DEATHS_ID]


def test_the_reconciliation_report_is_never_written_through_a_junction(family, outside, junction):
    before = snapshot(outside)
    link = junction(gen.slot_root(family, 1) / "Logs" / rc.REPORT_FOLDER, outside)
    with pytest.raises(OSError, match="is a link"):
        rc.export(rc.reconcile(family, 1))
    assert snapshot(outside) == before
    os.rmdir(link)
    assert rc.export(rc.reconcile(family, 1)).is_file(), "with no link it is written as before"


def test_a_single_linked_log_file_is_named_as_skipped_not_the_whole_log(save, monkeypatch):
    import vf2_tools_gui as tools_gui
    first, second, third = add_history(save, 1, 2, 3)
    real = lp.is_link
    monkeypatch.setattr(lp, "is_link", lambda path: Path(path) == second or real(path))
    lines: list[str] = []

    class Window(tools_gui.ToolsTabMixin):
        def _append_log(self, text):
            lines.append(text)

    Window()._log_history_links("Last Names", save, [1])
    assert lines == [f"Last Names: Family History 2.txt of Save 1 was skipped: {lp.shown_path(second)} is a link (a "
                     "junction or a symbolic link) to another place, and a log is never edited through a link. The "
                     "log's other files were handled; a new record is never added while one of its files is a link "
                     "(it would be numbered without the records behind the link).\n"]


def test_a_log_after_linked_logs_is_read_and_not_called_lost(family, outside, junction):
    """Family History 1 and 2 are links (left out), 3 is a real file: 3 is read, so it is no file after a gap."""
    base = fh.history_folder(family, 1)
    third = base / "Family History 3.txt"
    os.replace(base / "Family History 1.txt", third)
    junction(base / "Family History 1.txt", outside)
    junction(base / "Family History 2.txt", outside)
    assert fh.files(family, 1) == [third]
    assert not [q.qid for q in rc.reconcile(family, 1).questions if q.qid.startswith("missing|")]


def test_a_gap_after_linked_logs_names_the_number_really_missing(family, outside, junction):
    """Links 1 and 2, real files 3 and 5: Family History 4 is the one missing, and only 5 is never read."""
    base = fh.history_folder(family, 1)
    os.replace(base / "Family History 1.txt", base / "Family History 3.txt")
    (base / "Family History 5.txt").write_bytes(b"Family: Testfamily (Save 1)\r\n\r\n")
    junction(base / "Family History 1.txt", outside)
    junction(base / "Family History 2.txt", outside)
    [q] = [q for q in rc.reconcile(family, 1).questions if q.qid.startswith("missing|")]
    assert q.qid == "missing|Family History 5.txt"
    assert "Family History 4.txt is not" in q.text(rc.E)


def test_each_skipped_log_gets_a_run_log_line(save, outside, junction):
    import vf2_tools_gui as tools_gui
    link = junction(fh.history_folder(save, 1), outside)
    lines: list[str] = []

    class Window(tools_gui.ToolsTabMixin):
        def _append_log(self, text):
            lines.append(text)

    Window()._log_history_links("Rename Family", save, [1, 2])
    assert lines == [f"Rename Family: the Family History log of Save 1 was not edited: {lp.shown_path(link)} is a "
                     "link (a junction or a symbolic link) to another place, and a log is never edited through a "
                     "link.\n"]
