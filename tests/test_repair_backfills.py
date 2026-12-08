"""Repair Saves & Logs' backfills and its checklist (src/vf2_log_tools.py, vf2_tools_gui.py), ported from the
Virtual Villagers patcher's _repair_checklist, vv_missing_deaths and the revival backfill it runs inside Repair (and
kept as the Virtual Families 1 patcher's tests/test_repair_backfills.py):

* Missing Death records: a family member the save's Family Tree shows dead with no Death record in the Family History
  log gets one, marked as recorded afterwards (docs/FAMILY_HISTORY.md); never guessed.
* Revive records: Check says "N who died have no Revive record"; Repair runs Add Earlier Deaths to Revive's backfill
  (vf2_revive) for this family's saves only.
* The checklist always opens; every kind is a row (disabled, with a gray note, when it has nothing to do); a long
  preview shows 8 lines, "... and N more" and Show the list...; Backups... and Game speed... rows.

Every save, log and folder here is synthetic, built in tmp_path; no real save, game or process is touched.
"""
from __future__ import annotations

import struct
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_log_tools as lt  # noqa: E402
import vf2_names  # noqa: E402
import vf2_revive as rv  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_reader as r  # noqa: E402
from test_revive import FAY, FAY_SHORT, blank_save, family, peep, villager  # noqa: E402

NOW = datetime(2026, 12, 8, 12, 0, 0)
BIRTH = ("[2026-10-01 10:00:00] Birth 1\r\n  Child: Cal\r\n    Sex: Male\r\n    Head: 4\r\n    Body: 4\r\n"
         "  Mother: Ann\r\n    Head: 1\r\n    Body: 1\r\n  Father: Bob\r\n    Head: 2\r\n    Body: 2\r\n"
         "  Born as: Single birth\r\n  Generation: 1\r\n\r\n")


class Processes:
    def __init__(self, running=False):
        self.running = running

    def find_game(self, _name):
        return [(1234, "Virtual Families 2.exe")] if self.running else []


def death(n, name, sex, head, body, role="Child"):
    return (f"[2026-11-01 10:00:00] Death {n}\r\n  Name: {name}\r\n  Age at death: 3\r\n  Sex: {sex}\r\n"
            f"  Cause of death: Disease\r\n  Head: {head}\r\n  Body: {body}\r\n  Family role: {role}\r\n"
            f"  Generation: 1\r\n\r\n")


def log_path(folder: Path) -> Path:
    return folder / "Virtual Families 2 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"


def write_log(folder: Path, records: str) -> Path:
    path = log_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("Family: Testfamily (Save 1)\r\n\r\n" + records).encode("utf-8"))
    return path


def in_range(b: bytearray) -> None:
    """Slot 0's energy, happiness and hunger within the game's ranges (test_revive.villager leaves them 0)."""
    v = r.gs_to_file(r.GS_VILLAGERS)
    struct.pack_into("<ii", b, v + 0xA8 + 0x34, 50, 50)
    struct.pack_into("<i", b, v + 0xA8 + 0x40, 50)


def lone_family() -> bytes:
    """Ann Testfamily alone: nothing for any kind to do."""
    b = blank_save()
    villager(b, 0, "Ann Testfamily", sex=1)
    in_range(b)
    peep(b, 0, 0, "Ann Testfamily", sex=1, slot=0)
    return bytes(b)


def make_folder(root: Path, save: bytes | None = None) -> Path:
    """test_revive's family: Ann (alive), Bob (her spouse, dead: Family Tree place -1, his record still in the save),
    Cal and Dee alive, Fay (a child with a long name, dead: place -1)."""
    folder = root / "Documents" / "LDW" / "Virtual Families 2 - Modded"
    folder.mkdir(parents=True)
    (folder / "Virtual Families 21.ldw").write_bytes(save if save is not None else family())
    path = vf2_names.names_path(folder, 1)
    path.parent.mkdir(parents=True)
    vf2_names.write(path, [vf2_names.Entry(FAY_SHORT, 18, FAY)])
    return folder


@pytest.fixture
def folder(tmp_path):
    return make_folder(tmp_path)


def row(result, kind_id):
    return next(r for r in result.rows if r.id == kind_id)


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and sb.BACKUPS_FOLDER not in p.relative_to(folder).parts}


# ------------------------------------------------------------------ Missing Death records


def test_deaths_the_family_tree_shows_with_no_record_are_added_as_recorded_afterwards(folder):
    log = write_log(folder, BIRTH)
    result = lt.check(folder, 1)
    fix = next(r for r in result.repairs if r.id == lt.MISSING_DEATHS_ID)
    assert fix.addition and fix.default and fix.found == 2
    assert row(result, lt.MISSING_DEATHS_ID).text == ("Add death records of family members the Family Tree shows dead "
                                                      "with none written: 2 decided")
    before = log.read_bytes()
    lt.repair(folder, 1, {lt.MISSING_DEATHS_ID}, processes=Processes(), now=NOW)
    added = log.read_bytes()[len(before):].decode("utf-8")
    note = "  Note: Recorded afterwards (from the save's Family Tree: no date, age at death or cause of death)\r\n\r\n"
    assert added.startswith(
        "[backfilled, no date] Death 1\r\n  Name: Bob\r\n  Sex: Male\r\n  Head: 2\r\n  Body: 2\r\n"
        "  Family role: Parent (married in)\r\n  Generation: 1\r\n" + note
        + f"[backfilled, no date] Death 2\r\n  Name: {FAY}\r\n  Sex: Female\r\n  Head: 9\r\n  Body: 9\r\n"
        "  Family role: Child\r\n  Generation: 1\r\n" + note)
    assert "] Repaired 1\r\n" in added
    assert log.read_bytes().startswith(before), "nothing already written is changed"
    again = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in again.repairs]
    assert row(again, lt.MISSING_DEATHS_ID).note == "everyone the Family Tree shows dead has a Death record."


def test_a_death_record_already_written_counts_whatever_body_it_names(folder):
    write_log(folder, BIRTH + death(1, FAY, "Female", 9, 30) + death(2, "Bob", "Male", 2, 2, "Parent (married in)"))
    assert lt.MISSING_DEATHS_ID not in [r.id for r in lt.check(folder, 1).repairs]


def test_namesakes_that_cannot_be_told_apart_are_never_guessed(tmp_path):
    b = bytearray(family())
    peep(b, 0, 5, "Bob", head=2, body=7, slot=-1)                  # a son named after his father, also dead
    folder = make_folder(tmp_path, bytes(b))
    write_log(folder, BIRTH + death(1, FAY, "Female", 9, 9) + death(2, "Bob", "Male", 2, 2))
    result = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]
    assert "which one has none cannot be told, so nothing is added" in result.text


def test_only_with_a_log(folder):
    result = lt.check(folder, 1)
    assert lt.MISSING_DEATHS_ID not in [r.id for r in result.repairs]
    assert row(result, lt.MISSING_DEATHS_ID).note == "there is no Family History log to add them to."


# ------------------------------------------------------------------ Revive records


def test_check_says_who_died_with_no_revive_record_and_repair_adds_them_for_this_family_only(folder):
    (folder / "Virtual Families 22.ldw").write_bytes(family())          # another family, also with deaths
    write_log(folder, BIRTH + death(1, FAY, "Female", 9, 9) + death(2, "Bob", "Male", 2, 2, "Parent (married in)"))
    result = lt.check(folder, 1)
    assert "2 who died have no Revive record:" in result.text
    fix = next(r for r in result.repairs if r.id == lt.REVIVE_ID)
    assert fix.addition and fix.default and fix.found == 2
    assert row(result, lt.REVIVE_ID).text == "Add revive records of family members who died with none made: 2 decided"
    lt.repair(folder, 1, {lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert set(rv.read_file(rv.sidecar_path(folder, 1).read_bytes()).entries[i].name_text for i in range(2)) \
        == {"Bob", FAY}
    assert not rv.sidecar_path(folder, 2).exists(), "only the family repaired"
    backup = Path(sb.list_backups(folder)[0].path)
    assert not rv.sidecar_path(backup, 1).exists(), "a backup is never changed by Repair Saves & Logs"
    again = lt.check(folder, 1)
    assert lt.REVIVE_ID not in [r.id for r in again.repairs]
    assert "everyone who died has a Revive record." in again.text


def test_death_records_and_revive_records_in_one_repair(folder):
    log = write_log(folder, BIRTH)
    done = lt.repair(folder, 1, {lt.MISSING_DEATHS_ID, lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert [r.id for r in done.done] == [lt.MISSING_DEATHS_ID, lt.REVIVE_ID]
    assert log.read_bytes().decode("utf-8").count("[backfilled, no date] Death ") == 2
    assert rv.sidecar_path(folder, 1).exists()
    assert not [r for r in lt.check(folder, 1).repairs if r.id in (lt.MISSING_DEATHS_ID, lt.REVIVE_ID)]


def test_a_failed_revive_write_puts_the_death_records_back_too(folder, monkeypatch):
    write_log(folder, BIRTH)
    before = files(folder)
    real = lt._write

    def flaky(path, data):
        if "Revive" in path.parts:
            raise OSError("the disk said no")
        real(path, data)

    monkeypatch.setattr(lt, "_write", flaky)
    with pytest.raises(lt.LogToolError, match="every file was put back"):
        lt.repair(folder, 1, {lt.MISSING_DEATHS_ID, lt.REVIVE_ID}, processes=Processes(), now=NOW)
    assert files(folder) == before


# ------------------------------------------------------------------ every kind is a row


def test_every_kind_has_a_row_with_a_note_when_it_has_nothing_to_do(tmp_path):
    folder = make_folder(tmp_path, lone_family())
    result = lt.check(folder, 1)
    assert [r.id for r in result.rows] == [k.id for k in lt.KINDS]
    assert [r.id for r in result.rows if r.fix is not None] == [r.id for r in result.repairs]
    empty = row(result, "reset_values")
    assert empty.fix is None and empty.text == "Reset values the game cannot hold: 0 found"
    assert empty.note == "every family member's values are within the game's ranges."


# ------------------------------------------------------------------ the window


@pytest.fixture
def app(tmp_path, folder, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    import vf2_tools_gui as tools
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    shown = []
    monkeypatch.setattr(tools.messagebox, "showinfo", lambda *a, **k: shown.append(("showinfo", a)))
    monkeypatch.setattr(tools.messagebox, "showerror", lambda *a, **k: shown.append(("showerror", a)))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    window = gui.VF2PatcherGUI(root)
    window._run_with_wait = lambda message, work, keep_open=False: work()
    window.shown = shown
    yield window
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def open_checklist(app, folder):
    import vf2_rename_family
    dialog = app.repair_saves_and_logs()
    info = next(i for i in vf2_rename_family.read_slots(folder) if i.slot == 1)
    return app._repair_logs(dialog, folder, info)


def texts(widget):
    return [str(w.cget("text")) for w in walk(widget) if w.winfo_class() in ("TLabel", "TCheckbutton", "TButton")]


def test_the_checklist_always_opens_and_shows_every_kind(app, folder):
    (folder / "Virtual Families 21.ldw").write_bytes(lone_family())
    checklist = open_checklist(app, folder)
    assert checklist is not None and not app.shown, "no \"nothing to repair\" box"
    assert [kind_id for kind_id, _t in checklist._vf2_rows] == [k.id for k in lt.KINDS if not k.addition] + [
        k.id for k in lt.KINDS if k.addition]
    assert [kind_id for kind_id, tick in checklist._vf2_rows if not tick.instate(["disabled"])] == []
    assert checklist._vf2_ticks == []
    shown = texts(checklist)
    assert "Reset values the game cannot hold: 0 found" in shown
    assert "Reset values the game cannot hold: every family member's values are within the game's ranges." in shown
    assert "Backups…" in shown and "Game speed…" in shown
    checklist._vf2_start()
    assert app.shown[-1][0] == "showinfo" and "Tick at least one" in app.shown[-1][1][1]


def test_found_rows_are_ticked_and_repaired(app, folder):
    log = write_log(folder, BIRTH)
    checklist = open_checklist(app, folder)
    ticked = [kind_id for kind_id, var in checklist._vf2_ticks if var.get()]
    assert ticked[-2:] == [lt.MISSING_DEATHS_ID, lt.REVIVE_ID]      # (the synthetic family's values are reset too)
    checklist._vf2_start()
    assert b"[backfilled, no date] Death 1\r\n" in log.read_bytes() and rv.sidecar_path(folder, 1).exists()
    assert app.shown[-1][0] == "showinfo" and "(before repair)" in app.shown[-1][1][1]


def test_a_long_preview_shows_eight_lines_and_the_whole_list_on_request(app, folder, monkeypatch):
    long = lt.Kind("long_one", "A long one", lambda ctx: lt.Repair("long_one", "A long one",
                                                                   [f"line {n}" for n in range(1, 13)]))
    monkeypatch.setattr(lt, "KINDS", lt.KINDS + (long,))
    checklist = open_checklist(app, folder)
    shown = texts(checklist)
    preview = next(t for t in shown if t.startswith("line 1\n"))
    assert preview.splitlines() == [f"line {n}" for n in range(1, 9)] + ["... and 4 more"]
    assert "Show the list…" in shown
    listing = checklist._vf2_lists["long_one"]()
    assert listing._vf2_text.get("1.0", "end").split() == " ".join(f"line {n}" for n in range(1, 13)).split()
    listing._vf2_close()


def test_backups_and_game_speed_open_the_existing_windows(app, folder, monkeypatch):
    import vf2_backup_details_window as bdw
    opened = []
    monkeypatch.setattr(bdw, "show_backup_details", lambda *a, **k: opened.append(a))
    checklist = open_checklist(app, folder)
    checklist._vf2_backups()
    assert opened and opened[0][0] is checklist and opened[0][2] == folder
    speed = checklist._vf2_speed()
    assert speed.title() == "Game Speed"
    assert speed._vf2_slot_list.curselection() == (0,) and speed._vf2_slot_list.get(0).startswith("Save 1")
    speed.destroy()

def test_choose_on_the_give_last_names_row_opens_the_last_names_window_at_this_family(app, folder):
    """The Virtual Villagers patcher's "Give villagers last names" row has Choose..., which opens its last names
    window: here it opens the Last Names window, at this save folder and family."""
    checklist = open_checklist(app, folder)
    tick = dict(checklist._vf2_rows)["tree_last_names"]
    assert "Choose…" in texts(tick.master)
    names = checklist._vf2_choose_names()
    assert names.title() == "Last Names"
    assert names._vf2_folder_var.get() == folder.name
    lists = [w for w in walk(names) if w.winfo_class() == 'Listbox']
    assert lists[0].curselection() == (0,) and lists[0].get(0).startswith("Save 1")
    names.destroy()
