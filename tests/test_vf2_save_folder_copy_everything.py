"""Custom Save Folder: a switch copies EVERY file the game and the patcher keep for a copy, and the Save Folder window's
Copy Everything Here Now copies again (the owner, 2026-12-12: "how about existing files and backups and everythng? i
want that too!"). The Virtual Villagers patcher's tests/test_save_folder.py InventoryTests, PreviousRootTests and
CopyNowTests (its commit f076ac283), with this game's names. Every folder is a temp folder: nothing reads or writes the
player's Documents.
"""
from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "work"))
import vf2_save_backup as sb  # noqa: E402
import vf2_save_layout as layout  # noqa: E402
import vf2_save_folder as sf  # noqa: E402
import vf2_save_folder_window as window  # noqa: E402

GAME = "Virtual Families 2 - Modded"
SAVE = "Virtual Families 2"                 # the game's save files: "Virtual Families 2<N>.ldw"
DATA = layout.DATA                       # "Virtual Families 2 Patcher Data"
PATCHER = "Virtual Families 2 Patcher"      # vf2_genealogy.PATCHER_FOLDER: each save's Logs and Data


@pytest.fixture(autouse=True)
def _no_remembered_roots():
    sf.remember_roots([])
    yield
    sf.remember_roots([])


def _tree(base: Path, files: dict[str, bytes]) -> None:
    for relative, data in files.items():
        path = base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _snapshot(base: Path) -> dict[str, bytes]:
    return {str(p.relative_to(base)): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}


# ===================================================================== the inventory, one test per location
class Inventory:
    def __init__(self, tmp_path: Path) -> None:
        self.base = tmp_path
        self.documents = tmp_path / "Documents"
        self.ldw = self.documents / "LDW"
        self.new_root = tmp_path / "D" / "My Saves"
        self.source = self.ldw / GAME
        self.destination = self.new_root / "LDW" / GAME

    def plan(self, **kwargs) -> sf.SwitchPlan:
        return sf.plan_switch(self.source, self.destination, **kwargs)

    def assert_copied(self, files: dict[str, bytes]) -> None:
        """Planned, copied in the same layout under the new LDW, verified, and the originals untouched."""
        _tree(self.ldw, files)
        before = _snapshot(self.documents)
        plan = self.plan()
        wanted = {k.replace("/", "\\").casefold() for k in files}
        assert wanted <= {str(p).casefold() for p in plan.files}, (wanted, plan.files)
        sf.apply_switch(plan)
        for relative, data in files.items():
            assert (self.new_root / "LDW" / relative).read_bytes() == data, relative
        assert _snapshot(self.documents) == before                      # nothing moved or deleted


@pytest.fixture
def inv(tmp_path) -> Inventory:
    return Inventory(tmp_path)


def test_the_saves_their_previous_saves_and_the_games_own_files(inv):
    inv.assert_copied({f"{GAME}/{SAVE}1.ldw": b"slot 1",
                       f"{GAME}/{SAVE}21.ldw": b"slot 1's previous save (slot + 20)",
                       f"{GAME}/{SAVE}0.ldw": b"the game's settings (slot 0)",
                       f"{GAME}/ldwLog.txt": b"the game's log",
                       f"{GAME}/ldwLog 1.txt": b"Keep the Game's Own Log: an older one",
                       f"{GAME}/wc.dat": b"shared by every family"})


def test_the_patchers_sidecars_for_each_save(inv):
    inv.assert_copied({f"{GAME}/{DATA}/Children/{SAVE}1.ldw.dat": b"Up to 28 Children",
                       f"{GAME}/{DATA}/Children/{SAVE}21.ldw.dat": b"its previous save's",
                       f"{GAME}/{DATA}/Outfits/{SAVE}1.ldw.dat": b"outfits",
                       f"{GAME}/{DATA}/Revive/{SAVE}1.ldw.dat": b"revive",
                       f"{GAME}/{DATA}/Skin Tones/{SAVE}1.ldw.dat": b"skin tones",
                       f"{GAME}/{DATA}/Names/{SAVE}1.ldw.txt": b"a long name"})


def test_the_custom_events_written_in_the_game(inv):
    inv.assert_copied({f"{GAME}/{DATA}/Custom Events/Written Events.dat": b"events written in the store"})


def test_each_saves_logs_and_data(inv):
    save = f"{GAME}/{PATCHER}/Save 1"
    inv.assert_copied({f"{save}/Logs/Family History/Family History 1.txt": b"history",
                       f"{save}/Logs/Statistics - Save 1.txt": b"statistics",
                       f"{save}/Data/Family Tree/Virtual Families 2 Family Tree Edits - Save 1.json": b"{}",
                       f"{save}/Data/Family Tree/Family 1.tree": b"tree"})


def test_the_older_layouts(inv):
    inv.assert_copied({f"{GAME}/Virtual Families 2 Fun Patcher Data/Family Tree Edits/Save 1.json": b"older"})


def test_back_up_saves_backups(inv):
    inv.assert_copied({f"{GAME}/Backups/Backup 2026-12-01 12-00-00/{SAVE}1.ldw": b"a backup",
                       f"{GAME}/Backups/Backup 2026-12-01 12-00-00/{DATA}/Children/{SAVE}1.ldw.dat": b"its sidecar",
                       f"{GAME}/Backups/Backup 2026-12-02 08-00-00 (before restore)/{SAVE}1.ldw": b"before restore"})


def test_earlier_save_folder_backups_here_and_in_every_known_root(inv):
    elsewhere = inv.base / "E" / "Older Root"
    _tree(elsewhere / "LDW" / sf.BACKUPS, {f"{GAME} 2026-11-01 08-00 (2)/{GAME}/{SAVE}1.ldw": b"older"})
    inv.assert_copied({f"{sf.BACKUPS}/{GAME} 2026-12-01 10-00/{GAME}/{SAVE}1.ldw": b"earlier"})
    sf.apply_switch(inv.plan(other_roots=[inv.documents, elsewhere]))
    assert (inv.new_root / "LDW" / sf.BACKUPS / f"{GAME} 2026-11-01 08-00 (2)" / GAME / f"{SAVE}1.ldw").read_bytes() \
        == b"older"
    assert (elsewhere / "LDW" / sf.BACKUPS / f"{GAME} 2026-11-01 08-00 (2)" / GAME / f"{SAVE}1.ldw").read_bytes() \
        == b"older"                                                         # copied, never moved


def test_no_last_dot_folder_this_patcher_never_had_one(inv):
    """The Virtual Villagers patcher also copies LDW\\<the exe's name up to its LAST dot> (its older companions wrote
    there). Nothing of this patcher ever did: every native writer cuts at the first dot, as the game."""
    header = (ROOT / "runtime" / "native" / "common" / "save_folder.h").read_text(encoding="utf-8")
    assert "name[i] != L'.'" in header
    assert "exe" not in sf.inventory.__code__.co_varnames
    _tree(inv.ldw, {f"{GAME}/{SAVE}1.ldw": b"ours", f"{GAME} B2.1/x.dat": b"a folder of the same prefix"})
    assert [str(p) for p in inv.plan().files] == [f"{GAME}\\{SAVE}1.ldw"]


def test_nothing_of_another_game_and_nothing_outside_ldw(inv):
    _tree(inv.ldw, {f"{GAME}/{SAVE}1.ldw": b"ours",
                    f"{GAME} B3/{SAVE}1.ldw": b"another copy",
                    "Virtual Families/Virtual Families1.ldw": b"the first game",
                    f"{sf.BACKUPS}/{GAME} B3 2026-12-01 10-00/x.ldw": b"another copy's",
                    f"{sf.BACKUPS}/{GAME} notes/x.txt": b"not a backup name"})
    game = inv.base / "Game"
    files = game / sf.PATCHER_FILES_FOLDER
    _tree(files, {sf.CHOICE_FILE: b"stays", sf.SWITCH_LOG: b"stays", sf.LOG_FILE: b"stays",
                  "Pending Events.dat": b"stays beside the exe", "Custom Events.dat": b"stays"})
    patcher = inv.base / "Patcher"
    _tree(patcher, {"My Pictures/Slot 1.png": b"stays", "Picture Studio Pictures/Everything/a.png": b"stays",
                    "Custom Events/Mine.txt": b"stays beside the patcher"})
    _tree(inv.documents, {"My Picture.png": b"a picture saved where the player picked"})
    assert [str(p) for p in inv.plan(other_roots=[game, patcher]).files] == [f"{GAME}\\{SAVE}1.ldw"]


def test_a_file_found_twice_is_copied_once_from_the_ldw_in_use(inv):
    name = f"{sf.BACKUPS}/{GAME} 2026-12-01 10-00/{GAME}/{SAVE}1.ldw"
    elsewhere = inv.base / "E"
    _tree(inv.ldw, {name: b"from the folder in use"})
    _tree(elsewhere / "LDW", {name: b"from elsewhere"})
    plan = inv.plan(other_roots=[elsewhere])
    assert len(plan.files) == 1
    sf.apply_switch(plan)
    assert (inv.new_root / "LDW" / name).read_bytes() == b"from the folder in use"


def test_identical_files_already_there_are_neither_asked_about_nor_copied(inv):
    files = {f"{GAME}/{SAVE}1.ldw": b"slot 1", f"{GAME}/ldwLog.txt": b"log"}
    inv.assert_copied(files)
    again = inv.plan()
    assert (again.files, again.clashes) == ([], [])
    assert len(again.same) == 2
    result = sf.apply_switch(again)
    assert (result.copied, len(result.same)) == ([], 2)
    assert not (inv.new_root / "LDW" / sf.BACKUPS).exists()


def test_a_different_file_is_backed_up_first_in_the_ldw_layout(inv):
    _tree(inv.ldw, {f"{GAME}/{SAVE}1.ldw": b"in use", f"{GAME}/{DATA}/Children/{SAVE}1.ldw.dat": b"ours"})
    _tree(inv.new_root / "LDW", {f"{GAME}/{SAVE}1.ldw": b"already there",
                                 f"{GAME}/{DATA}/Children/{SAVE}1.ldw.dat": b"theirs"})
    plan = inv.plan()
    assert sorted(map(str, plan.clashes)) == sorted([f"{GAME}\\{SAVE}1.ldw", f"{GAME}\\{DATA}\\Children\\{SAVE}1.ldw.dat"])
    result = sf.apply_switch(plan, sf.KEEP_COPIED)
    assert (plan.backup / GAME / f"{SAVE}1.ldw").read_bytes() == b"already there"
    assert (plan.backup / GAME / DATA / "Children" / f"{SAVE}1.ldw.dat").read_bytes() == b"theirs"
    assert (inv.destination / f"{SAVE}1.ldw").read_bytes() == b"in use"
    assert sorted(map(str, result.backed_up)) == sorted(map(str, plan.clashes))


def test_the_new_backup_never_takes_the_name_of_one_being_copied(inv):
    now = datetime.datetime(2026, 12, 11, 9, 5)
    _tree(inv.ldw, {f"{sf.BACKUPS}/{GAME} 2026-12-11 09-05/{GAME}/{SAVE}1.ldw": b"earlier",
                    f"{GAME}/{SAVE}1.ldw": b"in use"})
    _tree(inv.destination, {f"{SAVE}1.ldw": b"already there"})
    plan = inv.plan(now=now)
    assert plan.backup.name == f"{GAME} 2026-12-11 09-05 (2)"
    sf.apply_switch(plan)
    assert (plan.backup / GAME / f"{SAVE}1.ldw").read_bytes() == b"already there"
    assert (inv.new_root / "LDW" / sf.BACKUPS / f"{GAME} 2026-12-11 09-05" / GAME / f"{SAVE}1.ldw").read_bytes() \
        == b"earlier"


def test_a_clash_in_any_location_is_in_the_one_question(inv):
    backup = f"{sf.BACKUPS}/{GAME} 2026-12-01 10-00/{GAME}/{SAVE}1.ldw"
    _tree(inv.ldw, {f"{GAME}/Backups/Backup 2026-12-01 12-00-00/{SAVE}1.ldw": b"ours", backup: b"ours",
                    f"{GAME}/ldwLog.txt": b"ours"})
    _tree(inv.new_root / "LDW", {f"{GAME}/Backups/Backup 2026-12-01 12-00-00/{SAVE}1.ldw": b"x", backup: b"x",
                                 f"{GAME}/ldwLog.txt": b"x"})
    lines = sf.clash_lines(inv.plan())
    assert len(lines) == 3
    assert "Backups\\ (1 file)" in lines and f"{sf.BACKUPS}\\ (1 file)" in lines
    assert any(line.startswith("ldwLog.txt: being copied ") for line in lines)


# ===================================================================== previous=
def test_previous_round_trips(tmp_path):
    folder = tmp_path / sf.PATCHER_FILES_FOLDER
    folder.mkdir()
    exe = tmp_path / f"{GAME}.exe"
    sf.write_choice(folder, tmp_path / "New", previous=str(tmp_path / "Old"))
    assert sf.read_choice(exe).previous == str(tmp_path / "Old")
    assert sf.read_choice(exe).root == tmp_path / "New"
    sf.write_choice(folder, None, previous="")
    assert sf.read_choice(exe).previous == ""
    sf.write_choice(folder, None)
    assert sf.read_choice(exe).previous is None
    assert sf.read_choice(exe) == sf.Choice(None)


def test_a_previous_line_that_is_not_a_folder_is_not_known():
    choice = sf.parse_choice(b"version=1\nfolder=\nprevious=relative\\path\n")
    assert choice.previous is None and choice.usable and choice.root is None


def test_the_companion_ignores_the_previous_line():
    """The companion (the Virtual Villagers patcher's save_root.h, byte for byte) takes only version= and folder=;
    "Any other key is for a later version of this file and is ignored"."""
    header = (ROOT / "runtime" / "native" / "vvfp_save_folder" / "save_root.h").read_text(encoding="utf-8")
    import re
    assert set(re.findall(r'save_root_key\([^;]*?"(\w+)"', header)) == {"version", "folder"}
    assert "Any other key is for a later version of this file and is ignored." in header
    assert "previous" not in header
    text = sf.choice_text(r"D:\New", previous=r"D:\Old")
    assert text.index("folder=") < text.index("previous=")
    assert len(text.encode("utf-8")) < 4096


# ===================================================================== the window: a switch
class Copy:
    """A patched copy, Documents and a picked root in a temp folder; the window's questions mocked."""

    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.exe = tmp_path / "Game" / f"{GAME}.exe"
        (self.exe.parent / sf.PATCHER_FILES_FOLDER).mkdir(parents=True)
        self.exe.write_bytes(b"MZ")
        (self.exe.parent / sf.PATCHER_FILES_FOLDER / sf.COMPANION).write_bytes(b"MZ")
        self.documents = tmp_path / "Documents"
        self.old = self.documents / "LDW" / GAME
        _tree(self.old, {f"{SAVE}1.ldw": b"in use"})
        self.root = tmp_path / "Picked"
        self.new = self.root / "LDW" / GAME
        self.choice = self.exe.parent / sf.PATCHER_FILES_FOLDER / sf.CHOICE_FILE
        self.log = self.exe.parent / sf.PATCHER_FILES_FOLDER / sf.SWITCH_LOG
        self.info: list[str] = []
        self.errors: list[str] = []
        self.monkeypatch = monkeypatch
        monkeypatch.setattr(window, "game_running", lambda exe: False)
        monkeypatch.setattr(window.vf2_save_backup, "running_game_count", lambda folder: 0)
        monkeypatch.setattr(sf, "documents_folder", lambda: self.documents)
        monkeypatch.setattr(window.messagebox, "showinfo", lambda title, text, **kw: self.info.append(text))
        monkeypatch.setattr(window.messagebox, "showerror", lambda title, text, **kw: self.errors.append(text))
        monkeypatch.setattr(window.messagebox, "askokcancel", lambda *a, **kw: True)
        self.answer(AssertionError("an unexpected question"))

    def answer(self, value) -> list[str]:
        """What the one question answers (True / False / None; an exception: no question may be asked)."""
        asked: list[str] = []

        def ask(title, text, **kw):
            asked.append(text)
            if isinstance(value, Exception):
                raise value
            return value
        self.monkeypatch.setattr(window.messagebox, "askyesnocancel", ask)
        return asked


@pytest.fixture
def copy(tmp_path, monkeypatch) -> Copy:
    return Copy(tmp_path, monkeypatch)


def test_a_switch_writes_previous_and_copies_everything(copy):
    _tree(copy.old, {f"Backups/Backup 2026-12-01 12-00-00/{SAVE}1.ldw": b"a backup",
                     f"{PATCHER}/Save 1/Logs/Family History/Family History 1.txt": b"history"})
    before = _snapshot(copy.documents)
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert sf.read_choice(copy.exe).root == copy.root
    assert sf.read_choice(copy.exe).previous == ""                          # it was Documents
    assert "previous=\n" in copy.choice.read_text(encoding="utf-8")
    assert _snapshot(copy.new) == _snapshot(copy.old)
    assert _snapshot(copy.documents) == before                              # nothing moved or deleted
    assert "Copied and checked 3 file(s)" in copy.info[-1]
    # And back to Documents: previous= is the picked root.
    _tree(copy.new, {f"{SAVE}2.ldw": b"made in the picked folder"})
    assert window.change(None, copy.exe, None, lambda root: None)
    assert sf.read_choice(copy.exe).root is None
    assert sf.read_choice(copy.exe).previous == str(copy.root)
    assert (copy.old / f"{SAVE}2.ldw").read_bytes() == b"made in the picked folder"
    assert "3 file(s) were already there, identical." in copy.info[-1]


def test_the_choice_file_is_written_last(copy, monkeypatch):
    """Only after every file was copied and verified; a failed copy writes no choice."""
    _tree(copy.old, {f"{SAVE}2.ldw": b"two", f"{DATA}/Children/{SAVE}1.ldw.dat": b"kids"})
    order: list[str] = []
    real_write, real_apply = sf.write_choice, sf.apply_switch

    def write(*args, **kwargs):
        order.append("choice")
        assert _snapshot(copy.new) == _snapshot(copy.old)                   # everything is there already
        return real_write(*args, **kwargs)

    def apply(*args, **kwargs):
        order.append("copy")
        return real_apply(*args, **kwargs)
    monkeypatch.setattr(sf, "write_choice", write)
    monkeypatch.setattr(sf, "apply_switch", apply)
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert order == ["copy", "choice"]
    log = copy.log.read_text(encoding="utf-8")
    assert log.index("Copied and verified 3 file(s)") < log.index("Save root set to")


def test_a_failed_copy_writes_no_choice(copy, monkeypatch):
    def fail(_source, _destination):
        raise OSError("disk full")
    monkeypatch.setattr(sf, "_copy_verified", fail)
    assert not window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert not copy.choice.exists() and copy.errors
    assert "Switch stopped" in copy.log.read_text(encoding="utf-8")


def test_files_already_there_and_identical_ask_nothing(copy):
    _tree(copy.new, {f"{SAVE}1.ldw": b"in use"})
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)       # the question would raise
    assert not (copy.root / "LDW" / sf.BACKUPS).exists()
    assert "1 file(s) were already there, identical." in copy.info[-1]


def test_different_files_are_one_question_and_cancel_switches_nothing(copy):
    _tree(copy.old, {f"{SAVE}2.ldw": b"two", f"{DATA}/Children/{SAVE}1.ldw.dat": b"kids"})
    _tree(copy.new, {f"{SAVE}1.ldw": b"already there", f"{DATA}/Children/{SAVE}1.ldw.dat": b"theirs"})
    asked = copy.answer(None)
    assert not window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert len(asked) == 1 and "2 file(s)" in asked[0] and asked[0].endswith("Cancel: switch nothing.")
    assert not copy.choice.exists() and not (copy.new / f"{SAVE}2.ldw").exists()
    assert not (copy.root / "LDW" / sf.BACKUPS).exists()
    assert "cancelled" in copy.log.read_text(encoding="utf-8")
    asked = copy.answer(True)
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    assert len(asked) == 1
    backup = next((copy.root / "LDW" / sf.BACKUPS).iterdir())
    assert (backup / GAME / f"{SAVE}1.ldw").read_bytes() == b"already there"
    assert (backup / GAME / DATA / "Children" / f"{SAVE}1.ldw.dat").read_bytes() == b"theirs"
    assert (copy.new / f"{SAVE}1.ldw").read_bytes() == b"in use"


# ===================================================================== the window: Copy Everything Here Now
@pytest.fixture
def switched(copy) -> Copy:
    assert window.change(None, copy.exe, str(copy.root), lambda root: None)
    copy.saved_choice = copy.choice.read_bytes()
    return copy


def test_copy_now_copies_files_made_in_the_old_folder_later_and_switches_nothing(switched):
    c = switched
    _tree(c.old, {f"{SAVE}2.ldw": b"made later", f"{PATCHER}/Save 2/Logs/Statistics - Save 2.txt": b"later"})
    before = _snapshot(c.documents)
    assert window.copy_now(None, c.exe)
    assert (c.new / f"{SAVE}2.ldw").read_bytes() == b"made later"
    assert (c.new / PATCHER / "Save 2" / "Logs" / "Statistics - Save 2.txt").read_bytes() == b"later"
    assert c.choice.read_bytes() == c.saved_choice                           # not touched
    assert _snapshot(c.documents) == before                                 # nothing moved or deleted
    assert "Copied and checked 2 file(s)" in c.info[-1] and "1 file(s) were already here, identical." in c.info[-1]
    assert "Copy Everything Here Now: Copied and verified 2 file(s)" in c.log.read_text(encoding="utf-8")


def test_copy_now_a_second_time_finds_everything_already_here(switched):
    assert not window.copy_now(None, switched.exe)
    assert "already here" in switched.info[-1]
    assert "nothing new" in switched.log.read_text(encoding="utf-8")


def test_copy_now_a_file_here_that_differs_is_the_one_question_and_cancel_copies_nothing(switched):
    c = switched
    (c.old / f"{SAVE}1.ldw").write_bytes(b"played on in the old folder")
    _tree(c.old, {f"{SAVE}3.ldw": b"new"})
    asked = c.answer(None)
    assert not window.copy_now(None, c.exe)
    assert len(asked) == 1 and asked[0].endswith("Cancel: copy nothing.")
    assert not (c.new / f"{SAVE}3.ldw").exists()
    assert "Copy Everything Here Now from" in c.log.read_text(encoding="utf-8")
    asked = c.answer(False)                                                   # keep the ones already here
    assert window.copy_now(None, c.exe)
    assert len(asked) == 1
    assert (c.new / f"{SAVE}1.ldw").read_bytes() == b"in use"
    assert (c.new / f"{SAVE}3.ldw").read_bytes() == b"new"
    backup = next((c.root / "LDW" / sf.BACKUPS).iterdir())
    assert (backup / GAME / f"{SAVE}1.ldw").read_bytes() == b"in use"
    assert (c.old / f"{SAVE}1.ldw").read_bytes() == b"played on in the old folder"   # never moved
    assert c.choice.read_bytes() == c.saved_choice


def test_copy_now_brings_earlier_save_folder_backups_too(switched):
    c = switched
    elsewhere = c.documents.parent / "E"
    sf.remember_roots([elsewhere])
    _tree(elsewhere / "LDW" / sf.BACKUPS, {f"{GAME} 2026-11-01 08-00/{GAME}/{SAVE}1.ldw": b"older"})
    assert window.copy_now(None, c.exe)
    assert (c.root / "LDW" / sf.BACKUPS / f"{GAME} 2026-11-01 08-00" / GAME / f"{SAVE}1.ldw").read_bytes() == b"older"


def test_copy_now_with_a_choice_made_before_previous_was_recorded_copies_from_documents(switched):
    c = switched
    sf.write_choice(c.exe.parent / sf.PATCHER_FILES_FOLDER, c.root)
    _tree(c.old, {f"{SAVE}3.ldw": b"later"})
    assert window.copy_now(None, c.exe)
    assert (c.new / f"{SAVE}3.ldw").read_bytes() == b"later"


def test_copy_now_with_no_earlier_folder_has_nothing_to_copy(switched):
    sf.write_choice(switched.exe.parent / sf.PATCHER_FILES_FOLDER, None)
    assert not window.copy_now(None, switched.exe)
    assert "No earlier save folder" in switched.info[-1]


def test_copy_now_while_the_game_runs_copies_nothing(switched, monkeypatch):
    _tree(switched.old, {f"{SAVE}2.ldw": b"made later"})
    monkeypatch.setattr(window, "game_running", lambda exe: True)
    assert not window.copy_now(None, switched.exe)
    assert not (switched.new / f"{SAVE}2.ldw").exists() and "Close the game first" in switched.errors[-1]


def test_copy_now_with_an_unreadable_choice_copies_nothing(switched):
    switched.choice.write_bytes(b"version=9\nfolder=\n")
    assert not window.copy_now(None, switched.exe)
    assert "cannot be read" in switched.errors[-1]


# ===================================================================== the button and its words
def test_the_button_is_a_template_line_kept_in_step():
    sys.path.insert(0, str(ROOT / "runtime" / "tools"))
    import gen_vf2_patch_strings as gen
    import vf2_translation_format as tf
    import vf2_translation_strings as ts
    data = json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(encoding="utf-8"))
    rows = [r for r in data["literals"] if r["name"] == window.COPY_NOW_NAME]
    assert rows == gen.save_folder_word_rows() and rows[0]["english"] == window.COPY_NOW == "Copy Everything Here Now"
    assert data["literals"] == gen.literal_rows()                       # the file is the generator's, up to date
    assert (ROOT / "work" / "vf2_patch_strings.json").read_bytes() == (ROOT / "src" / "vf2_patch_strings.json").read_bytes()
    assert tf.make_key("patch", window.COPY_NOW_NAME, window.COPY_NOW) in {e.key for e in ts.patch_entries()}


def test_the_chosen_translation_gives_the_buttons_words(tmp_path, monkeypatch):
    import vf2_translation_format as tf
    import vf2_translation_strings as ts
    import vf2_translations as trs
    key = tf.make_key("patch", window.COPY_NOW_NAME, window.COPY_NOW)
    tfile = tf.new_file(tf.GAME, ts.patch_entries(), "Français", "fr", "test")
    for row in tfile.rows:
        row.translation = "Tout copier ici maintenant" if row.key == key else ""
    path = tmp_path / "vf2" / "fr-test.tsv"
    path.parent.mkdir(parents=True)
    path.write_bytes(tf.to_bytes(tfile))
    text = trs.patcher_text("vf2", {"vf2": "vf2/fr-test.tsv"}, tmp_path)
    assert text(window.COPY_NOW_NAME, window.COPY_NOW) == "Tout copier ici maintenant"
    monkeypatch.setattr(trs, "patcher_text", lambda game: text)
    assert window.label(window.COPY_NOW_NAME, window.COPY_NOW) == "Tout copier ici maintenant"
    monkeypatch.setattr(trs, "patcher_text", lambda game: lambda name, english: english)
    assert window.label(window.COPY_NOW_NAME, window.COPY_NOW) == window.COPY_NOW


def _tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception as exc:
        pytest.skip(f"no display available for Tk ({exc})")
    root.withdraw()
    return root


@pytest.mark.parametrize("words", [window.COPY_NOW, "W" * 80])     # the English, and the longest translation allowed
def test_the_button_is_in_the_window_its_words_fit_and_it_copies(copy, monkeypatch, words):
    root = _tk_root()
    try:
        monkeypatch.setattr(window, "label", lambda name, english: words)
        assert window.change(None, copy.exe, str(copy.root), lambda r: None)
        _tree(copy.old, {f"{SAVE}2.ldw": b"made later"})
        dialog = window.open_save_folder(root, copy.exe)
        button = dialog._vf2_copy_now
        assert button.cget("text") == words
        dialog.update_idletasks()
        row = button.master
        assert button.winfo_reqwidth() <= row.winfo_reqwidth() <= row.master.winfo_reqwidth()
        assert row.master.winfo_reqwidth() <= dialog.winfo_reqwidth()
        button.invoke()
        assert (copy.new / f"{SAVE}2.ldw").read_bytes() == b"made later"
        assert "Copied and checked 1 file(s)" in copy.info[-1]
        dialog.destroy()
    finally:
        root.destroy()


def test_the_window_and_the_module_are_the_same_in_work():
    for name in ("vf2_save_folder.py", "vf2_save_folder_window.py", "vf2_long_paths.py", "vf2_patch_strings.json"):
        assert (ROOT / "work" / name).read_text(encoding="utf-8") == (ROOT / "src" / name).read_text(encoding="utf-8")


# ===================================================================== a re-patch keeps the choice and both logs
def test_a_repatch_keeps_the_choice_and_both_logs_byte_for_byte(tmp_path):
    """Patching a copy again refreshes its folder from the original game, but the copy's save folder choice, the
    patcher's switch log and the companion's log beside it are kept as they were (the owner's rule: everything is
    logged)."""
    import hashlib
    import offline_vf2_patcher as patcher
    game = tmp_path / "game"
    game.mkdir()
    original = b"\x00\x01\x03\x04"
    (game / "Virtual Families 2.exe").write_bytes(original)
    (tmp_path / "payload").mkdir()
    (tmp_path / "payload" / "other.txt").write_bytes(b"other")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "manifest_version": 1, "name": "save folder logs test",
        "settings": [{"id": "fix_vanilla_game_bugs", "label": "Fix", "default": True, "category": "optional"}],
        "target_files": [{"path": "Virtual Families 2.exe", "sha256": hashlib.sha256(original).hexdigest(),
                          "size": len(original)}],
        "patches": [],
        "asset_patches": [{"file_path": "other.txt", "source_path": "payload/other.txt",
                           "source_sha256": hashlib.sha256(b"other").hexdigest(), "source_size": 5,
                           "overwrite_existing": True, "allow_missing_target": True}],
    }), encoding="utf-8")
    out = tmp_path / "out"

    def apply():
        args = patcher.build_parser().parse_args(["apply", "--game-dir", str(game), "--output-dir", str(out),
                                                  "--manifest", str(manifest)])
        assert args.func(args) == 0

    apply()
    files = out / sf.PATCHER_FILES_FOLDER
    kept = {sf.CHOICE_FILE: b"; the player's own note\r\nversion=1\r\nfolder=D:\\My Saves\r\nprevious=\r\n",
            sf.SWITCH_LOG: "2026-12-12 10:00:00  Copy: a -> b: 3 file(s) to copy\r\n".encode("utf-8"),
            sf.LOG_FILE: "2026-12-12 10:05:00  D:\\My Saves could not be used\r\n".encode("utf-8")}
    _tree(files, kept)
    (files / "stale.txt").write_bytes(b"not the patcher's: removed by a refresh")
    apply()
    assert {name: (files / name).read_bytes() for name in kept} == kept
    assert not (files / "stale.txt").exists()                 # the folder really was refreshed
    assert set(patcher.save_folder_kept_paths()) == {f"{sf.PATCHER_FILES_FOLDER}/{name}" for name in kept}


# ===================================================================== every name cut: the FIRST dot
DOTTED = "VF2 v1.2 Test.exe"            # the game saves in LDW\VF2 v1 (ldwGameState::MakePath), never "VF2 v1.2 Test"


def test_every_python_cut_of_an_exe_name_is_at_the_first_dot():
    import export_offline_patch_bundle as X
    import offline_vf2_patcher as patcher
    import vf2_save_reader as reader
    assert sf.exe_stem(DOTTED) == "VF2 v1"
    assert sf.exe_stem(Path("C:/Games/x.y") / DOTTED) == "VF2 v1"
    assert sb.exe_save_folder_name(DOTTED) == "VF2 v1"
    assert reader.save_folder_name(DOTTED) == "VF2 v1"
    assert patcher.manifest_output_save_folder_name({}, DOTTED) == "VF2 v1"
    assert X.modded_save_folder_name("B2.1") == sf.exe_stem(X.modded_exe_output_name("B2.1"))
    assert "." not in X.modded_save_folder_name("B2.1")


def test_the_playtest_build_script_names_the_save_folder_at_the_first_dot():
    """work/build_playtest.ps1 prints where a playtest build saves: its Get-VF2SaveFolderName, run in PowerShell."""
    import re
    import shutil
    import subprocess
    script = (ROOT / "work" / "build_playtest.ps1").read_text(encoding="utf-8")
    assert "GetFileNameWithoutExtension" not in script                      # the last-dot cut is gone
    assert "$saveFolder = Join-Path $saveRoot (Get-VF2SaveFolderName $ExeName)" in script
    function = re.search(r"function Get-VF2SaveFolderName\(.*?\n\}\n", script.replace("\r\n", "\n"), re.S).group(0)
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if shell is None:
        pytest.skip("no PowerShell to run the script's function")
    for name in (DOTTED, f"C:\\Builds\\x.y\\{DOTTED}", "Virtual Families 2 Modded Playtest 2.exe"):
        out = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command",
                              function + f"\nGet-VF2SaveFolderName '{name}'"],
                             capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stderr
        assert out.stdout.strip() == sf.exe_stem(Path(name).name), (name, out.stdout)


def test_the_readme_says_the_first_dot():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "`VF2 v1.2 Test.exe` saves in `Documents\\LDW\\VF2 v1\\`" in readme
