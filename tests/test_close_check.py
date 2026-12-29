"""Check logs automatically (src/vf2_close_check.py; offline_vf2_patcher.write_check_logs; the Tools tab's box and its
Check Saves & Logs / Repair Saves & Logs links). The Virtual Families 1 patcher's tests/test_close_check.py, on Virtual
Families 2's files.

The close-time check is the Virtual Villagers patcher's "Check logs automatically" for a family: when the game closes,
each family played is checked with Check Saves & Logs' own checks, and only if Repair Saves & Logs can put something
right the player is asked Repair or Not now. Everything here runs on a save folder in tmp_path built from a fixture,
with a fake process list and a stand-in for the question; no game, real save or process is touched.
(vf2history_b200.dll starting it is tested under emulation in tests/test_b200_family_history.py, -k test_startup.)
"""
from __future__ import annotations

import argparse
import functools
import os
import re
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import offline_vf2_patcher as vp  # noqa: E402
import vf2_close_check as cc  # noqa: E402
import vf2_log_tools as lt  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
from test_log_tools import BIRTH, SAVE1, Processes, folder, history_file, history_text, tree  # noqa: E402,F401
from save_snapshots import without_reconciliation_reports  # noqa: E402

STARTED = time.time()


def cut_log(folder):
    log = history_file(folder)
    log.write_bytes(history_text(BIRTH.format(name="Snap"))[:-30])
    return log


def asked_and(answer):
    questions = []

    def ask(text):
        questions.append(text)
        return answer
    return questions, ask


def told():
    messages = []
    return messages, lambda text, error=False: messages.append((error, text))


# ------------------------------------------------------------------ the program the game starts


def test_the_save_folder_is_named_after_the_executable(tmp_path):
    assert cc.save_folder_for(Path(r"C:\Games\Virtual Families 2 - Modded.exe"), tmp_path) == \
        tmp_path / "LDW" / "Virtual Families 2 - Modded"
    assert cc.save_folder_for(Path(r"C:\Games\My.Game.exe"), tmp_path) == tmp_path / "LDW" / "My"


def test_only_the_families_saved_while_the_game_ran_are_checked(folder):
    save = folder / SAVE1
    old = STARTED - 3600
    os.utime(save, (old, old))
    assert cc.played_slots(folder, STARTED) == []
    os.utime(save, (STARTED + 1, STARTED + 1))
    assert cc.played_slots(folder, STARTED) == [1]


def test_a_clean_family_asks_nothing(folder):
    questions, ask = asked_and(True)
    assert cc.check_after_close(folder, STARTED - 60, ask=ask, tell=told()[1], processes=Processes()) == [(1, "ok")]
    assert questions == []


def test_not_now_changes_nothing_and_the_question_says_how_to_stop(folder):
    cut_log(folder)
    before = tree(folder)
    questions, ask = asked_and(False)
    assert cc.check_after_close(folder, STARTED - 60, ask=ask, tell=told()[1], processes=Processes()) == \
        [(1, "not now")]
    assert tree(folder) == before and not (folder / sb.BACKUPS_FOLDER).exists()
    text = questions[0]
    assert "(Save 1)" in text and "End cut-off records in the Family History log" in text
    assert "\"Not now\" changes nothing" in text and text.endswith(cc.HOW_TO_STOP)
    assert "untick \"Check logs automatically\"" in cc.HOW_TO_STOP and "patch the game again" in cc.HOW_TO_STOP


def test_repair_backs_up_first_and_says_what_it_did(folder):
    log = cut_log(folder)
    cut = log.read_bytes()
    messages, tell = told()
    assert cc.check_after_close(folder, STARTED - 60, ask=asked_and(True)[1], tell=tell, processes=Processes()) == \
        [(1, "repaired")]
    assert log.read_bytes().startswith(cut) and log.read_bytes() != cut
    assert not [fix for fix in lt.check(folder, 1).repairs if fix.id == "end_cut_records"]
    backups = sb.list_backups(folder)
    assert len(backups) == 1 and backups[0].before_repair
    assert messages and messages[0][0] is False and "(before repair)" in messages[0][1]


def test_a_game_started_again_meanwhile_is_never_repaired(folder):
    cut_log(folder)
    before = tree(folder)
    messages, tell = told()
    assert cc.check_after_close(folder, STARTED - 60, ask=asked_and(True)[1], tell=tell,
                                processes=Processes(running=True)) == [(1, "failed")]
    assert tree(folder) == before
    assert messages[0][0] is True and "Quit the game first" in messages[0][1]


def test_main_waits_for_the_game_then_checks(folder, monkeypatch):
    order = []
    monkeypatch.setattr(cc, "save_folder_for", lambda exe, documents=None: folder)
    monkeypatch.setattr(cc, "wait_for_exit", lambda pid: order.append(("wait", pid)))
    monkeypatch.setattr(cc, "check_after_close", lambda where, since: order.append(("check", where)))
    assert cc.main(["--pid", "4321", "--exe", r"C:\Games\Virtual Families 2 - Modded.exe"]) == 0
    assert order == [("wait", 4321), ("check", folder)]


def test_a_session_saved_in_documents_instead_is_checked_too(tmp_path, monkeypatch):
    """The save root picked could not be used, so the companion let the game save in Documents: both are looked at,
    and only a family saved while the game ran is checked."""
    import vf2_save_folder as sf
    exe = tmp_path / "game" / "My.Game.exe"
    exe.parent.mkdir()
    documents, root = tmp_path / "Documents", tmp_path / "Root"
    monkeypatch.setattr(sb, "documents_folder", lambda: documents)
    assert cc.session_folders(exe) == [documents / "LDW" / "My"]                          # no choice: Documents only
    sf.write_choice(sf.patcher_files_folder(exe), root)
    places = [root / "LDW" / "My", documents / "LDW" / "My"]
    assert cc.session_folders(exe) == places
    for place in places:
        place.mkdir(parents=True)
    checked = []
    monkeypatch.setattr(cc, "wait_for_exit", lambda pid: None)
    monkeypatch.setattr(cc, "check_after_close", lambda where, since: checked.append(where))
    assert cc.main(["--pid", "1", "--exe", str(exe)]) == 0
    assert checked == places


def test_main_with_no_save_folder_does_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(cc, "save_folder_for", lambda exe, documents=None: tmp_path / "none")
    monkeypatch.setattr(cc, "wait_for_exit", lambda pid: None)
    monkeypatch.setattr(cc, "check_after_close", lambda *a: pytest.fail("checked a folder that is not there"))
    assert cc.main(["--pid", "1", "--exe", "x.exe"]) == 0


@pytest.fixture
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    yield root
    root.destroy()


def test_the_question_window_answers_repair_or_not_now(tk_root):
    for press, expected in (("repair", "repair"), ("later", "not now"), ("close", "not now")):
        window, answer, repair, later = cc.build_prompt(tk_root, "Line one\nLine two")
        window.withdraw()
        assert window.title() == cc.TITLE
        assert str(repair.cget("text")) == "Repair" and str(later.cget("text")) == "Not now"
        assert "Line two" in window._vf2_text.get("1.0", "end")
        if press == "repair":
            repair.invoke()
        elif press == "later":
            later.invoke()
        else:
            window.tk.call(window.protocol("WM_DELETE_WINDOW"))     # the window's X
        assert answer.get() == expected


# ------------------------------------------------------------------ written into the game when it is patched


def _game(tmp_path, dll=True):
    out = tmp_path / "game"
    (out / vp.SKIN_TONES_FOLDER).mkdir(parents=True)
    if dll:
        (out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_DLL).write_bytes(b"MZ")
    return out


def test_the_setting_is_written_beside_the_family_history_dll(tmp_path):
    out = _game(tmp_path)
    log = []
    with mock.patch.object(vp, "close_check_python", return_value=r"C:\Python\pythonw.exe"):
        vp.write_check_logs(argparse.Namespace(check_logs_automatically=None), out, {"family_history"}, log)
    ini = (out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI).read_text(encoding="latin-1")
    assert "[CheckLogs]" in ini and "Automatic=1" in ini and "Python=C:\\Python\\pythonw.exe" in ini
    assert f"Patcher={Path(vp.__file__).resolve().parent}" in ini
    assert vp.read_check_logs(out) == "on" and log[-1]["automatic"] == "on"
    vp.write_check_logs(argparse.Namespace(check_logs_automatically="off"), out, {"family_history"}, log)
    ini = (out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI).read_text(encoding="latin-1")
    assert "Automatic=0" in ini and "Python=" not in ini and vp.read_check_logs(out) == "off"
    # an apply that does not say keeps what the folder had
    vp.write_check_logs(argparse.Namespace(check_logs_automatically=None), out, {"family_history"}, log, kept="off")
    assert vp.read_check_logs(out) == "off"


def test_without_the_family_history_log_the_setting_is_taken_out(tmp_path):
    out = _game(tmp_path)
    vp.write_check_logs(argparse.Namespace(check_logs_automatically="on"), out, {"family_history"}, [])
    log = []
    vp.write_check_logs(argparse.Namespace(check_logs_automatically="on"), out, set(), log)
    assert not (out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI).exists() and log[-1]["status"] == "removed"
    assert vp.read_check_logs(out) is None
    bare = _game(tmp_path / "bare", dll=False)
    vp.write_check_logs(argparse.Namespace(check_logs_automatically="on"), bare, {"family_history"}, [])
    assert not (bare / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI).exists()


def test_an_unknown_choice_is_refused():
    with pytest.raises(vp.PatchError):
        vp.check_logs_choice(argparse.Namespace(check_logs_automatically="maybe"), None)
    assert vp.check_logs_choice(argparse.Namespace(check_logs_automatically=None), None) == "on"


CHECK_LOGS_COMMENT = ("; Written by the Virtual Families 2 patcher: Check logs automatically (Automatic=1 on, 0 off), and "
                      "the Python and patcher folder that check the families played when the game closes.")
HANZI_PYTHON, HANZI_PATCHER = r"C:\Users\花子\Python\pythonw.exe", r"C:\Users\花子\Patcher Files"


def written(out: Path, python: str, patcher: str, choice: str = "on") -> bytes:
    """vf2checklogs.ini as write_check_logs writes it, naming this Python and patcher folder."""
    text = functools.partial(vp.check_logs_text, python=python, patcher=patcher)
    with mock.patch.object(vp, "check_logs_text", text):
        vp.write_check_logs(argparse.Namespace(check_logs_automatically=choice), out, {"family_history"}, [])
    return (out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI).read_bytes()


def test_ascii_paths_give_the_same_bytes_as_before(tmp_path):
    data = written(_game(tmp_path), r"C:\Python\pythonw.exe", r"C:\Patcher Files")
    assert data == (f"[CheckLogs]\r\n{CHECK_LOGS_COMMENT}\r\nAutomatic=1\r\nPython=C:\\Python\\pythonw.exe\r\n"
                    "Patcher=C:\\Patcher Files\r\n").encode("ascii")


@pytest.mark.parametrize("python,patcher", [(r"C:\Users\Zoë\pythonw.exe", r"C:\Users\Zoë\Files"),
                                            (HANZI_PYTHON, HANZI_PATCHER)])
def test_a_path_with_any_other_letter_makes_the_file_unicode(tmp_path, python, patcher):
    """Never left out: with a letter beyond ASCII the file is Windows' Unicode ini form (UTF-16 LE with a BOM), which
    the DLL's GetPrivateProfileStringW reads whole on any Windows."""
    out = _game(tmp_path)
    data = written(out, python, patcher)
    assert data == b"\xff\xfe" + (f"[CheckLogs]\r\n{CHECK_LOGS_COMMENT}\r\nAutomatic=1\r\nPython={python}\r\n"
                                   f"Patcher={patcher}\r\n").encode("utf-16-le")
    assert f"Python={python}\r\nPatcher={patcher}\r\n" in vp.check_logs_ini_text(data)
    assert vp.read_check_logs(out) == "on"
    assert written(out, python, patcher, "off").startswith(b"[CheckLogs]") and vp.read_check_logs(out) == "off"


def test_an_older_ansi_file_still_reads(tmp_path):
    out = _game(tmp_path)
    (out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI).write_bytes(b"[CheckLogs]\r\nAutomatic=0\r\nPython=C:\\Zo\xeb\r\n")
    assert vp.read_check_logs(out) == "off"


@pytest.mark.skipif(os.name != "nt", reason="Windows' own profile calls")
def test_windows_reads_the_unicode_file_as_the_dll_does(tmp_path):
    """The calls vf2history_b200.dll's StartCloseCheck makes (b200history.cpp), on the file the patcher writes."""
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    out = _game(tmp_path)
    written(out, HANZI_PYTHON, HANZI_PATCHER)
    ini = str(out / vp.SKIN_TONES_FOLDER / vp.CHECK_LOGS_INI)

    def read(key: str) -> str:
        buffer = ctypes.create_unicode_buffer(260)
        kernel32.GetPrivateProfileStringW("CheckLogs", key, "", buffer, 260, ini)
        return buffer.value

    assert kernel32.GetPrivateProfileIntW("CheckLogs", "Automatic", 0, ini) == 1
    assert (read("Python"), read("Patcher")) == (HANZI_PYTHON, HANZI_PATCHER)


def test_only_wide_profile_calls_read_vf2checklogs_ini():
    """The file can be Unicode because its one reader is b200history.cpp's wide calls; no other native source names it,
    and none calls an ANSI profile function (the Sharp Picture test harness's own test file aside)."""
    native = ROOT / "runtime" / "native"
    sources = [path for path in sorted(native.rglob("*")) if path.suffix in (".c", ".cpp", ".h", ".inc")]
    naming = [path.relative_to(native).as_posix() for path in sources
              if vp.CHECK_LOGS_INI in path.read_text(encoding="utf-8", errors="replace")]
    assert naming == ["b200history/b200history.cpp"]
    narrow = re.compile(r"\b(?:Get|Write)PrivateProfile(?:String|Int|Section|SectionNames|Struct)A?\s*\(")
    found = [f"{path.relative_to(native)}:{n}" for path in sources if path.name != "sharp_picture_harness.c"
             for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
             if narrow.search(line)]
    assert found == []


def test_the_close_check_script_is_the_one_the_dll_starts():
    source = (ROOT / "runtime" / "native" / "b200history" / "b200history.cpp").read_text("utf-8")
    assert f'L"{vp.CHECK_LOGS_SCRIPT}"' in source and 'L"CheckLogs"' in source and f'L"{vp.CHECK_LOGS_INI}"' in source
    assert (ROOT / "src" / vp.CHECK_LOGS_SCRIPT).is_file() and (ROOT / "work" / vp.CHECK_LOGS_SCRIPT).is_file()
    assert vp.CHECK_LOGS_SCRIPT == Path(cc.__file__).name
    assert "--check-logs-automatically" in (ROOT / "src" / "offline_vf2_patcher.py").read_text("utf-8")


# ------------------------------------------------------------------ the Tools tab


@pytest.fixture
def app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    window = gui.VF2PatcherGUI(root)
    window._run_with_wait = lambda message, work, keep_open=False: work()
    yield window
    root.destroy()


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def test_the_box_is_under_check_and_repair_on_by_default_and_remembered(app, tmp_path):
    import offline_vf2_patcher_gui as gui
    import vf2_tools_gui as tools
    links = [str(w.cget("text")) for w in walk(app.tools_tab)
             if w.winfo_class() == "TLabel" and str(w.cget("style")) == "Link.TLabel"]
    assert links.index("Repair Saves & Logs...") == links.index("Check Saves & Logs...") + 1
    boxes = [w for w in walk(app.tools_tab) if w.winfo_class() == "TCheckbutton" and w.cget("text") == tools.CHECK_LOGS_LABEL]
    assert len(boxes) == 1 and app.check_logs_var.get() is True
    assert {"check_logs", "repair_logs", "check_logs_automatically"} <= app.help_keys
    boxes[0].invoke()
    assert app.check_logs_var.get() is False and app.status_var.get() == tools.CHECK_LOGS_OFF_STATUS
    assert gui.load_saved_check_logs(tmp_path / "s.json") is False
    boxes[0].invoke()
    assert gui.load_saved_check_logs(tmp_path / "s.json") is True
    assert app.status_var.get() == tools.CHECK_LOGS_ON_STATUS


def test_the_patch_run_carries_the_box(tmp_path):
    import offline_vf2_patcher_gui as gui
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    for value, expected in ((True, "on"), (False, "off"), (None, None)):
        args = gui.build_apply_namespace(game_dir=str(tmp_path), manifest=str(manifest),
                                         check_logs_automatically=value)
        assert args.check_logs_automatically == expected


def test_check_and_repair_from_the_tools_tab(app, folder, monkeypatch):
    import vf2_tools_gui as tools
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    infos = []
    monkeypatch.setattr(tools.messagebox, "showinfo", lambda *a, **k: infos.append(a))
    monkeypatch.setattr(tools.messagebox, "showerror", lambda *a, **k: pytest.fail(f"error: {a}"))
    cut_log(folder)
    dialog = app.check_saves_and_logs()
    assert dialog is not None and dialog._vf2_folder_box.get() == folder.name
    assert str(dialog._vf2_go_button.cget("state")) == "normal"
    # Check only reads, apart from the reconciliation's own report (Logs\\Reconciliation, written by the picker's
    # worker when the family is chosen; the owner: Check also writes it), which may come before or after this.
    before = without_reconciliation_reports(tree(folder))
    report = app._check_logs(dialog, folder, dialog_info(dialog))
    assert "WRONG" in report._vf2_text.get("1.0", "end")
    assert without_reconciliation_reports(tree(folder)) == before
    report._vf2_close()
    dialog.destroy()
    dialog = app.repair_saves_and_logs()
    checklist = app._repair_logs(dialog, folder, dialog_info(dialog))
    # Give last names to everyone in the family tree is an addition, unticked (tests/test_tree_last_names.py)
    assert [(fix_id, var.get()) for fix_id, var in checklist._vf2_ticks] == [("end_cut_records", True),
                                                                            ("missing_joins", True),
                                                                            ("tree_last_names", False)]
    checklist._vf2_start()
    assert sb.list_backups(folder)[0].before_repair and "(before repair)" in infos[-1][1]
    assert [fix.id for fix in lt.check(folder, 1).repairs] == ["tree_last_names"]
    dialog.destroy()


def test_a_damaged_save_with_no_settings_file_can_still_be_checked(app, folder, monkeypatch):
    """Check Saves & Logs offers any family with a save file: one cut short, in a folder whose settings file is gone,
    is chosen and reported, not hidden (Rename Family's checks are not this tool's)."""
    import vf2_rename_family as rename
    import vf2_tools_gui as tools
    monkeypatch.setattr(sb, "documents_folder", lambda: folder.parents[1])
    monkeypatch.setattr(sb, "WindowsProcesses", Processes)
    monkeypatch.setattr(tools.messagebox, "showerror", lambda *a, **k: pytest.fail(f"error: {a}"))
    rename.settings_path(folder).unlink()
    save = folder / SAVE1
    save.write_bytes(save.read_bytes()[:100])
    assert all(info.problem for info in rename.read_slots(folder))
    dialog = app.check_saves_and_logs()
    assert dialog is not None and dialog._vf2_folder_box.get() == folder.name
    assert str(dialog._vf2_go_button.cget("state")) == "normal"
    info = dialog_info(dialog)
    assert info.slot == 1
    report = app._check_logs(dialog, folder, info)
    assert "WRONG" in report._vf2_text.get("1.0", "end")
    report._vf2_close()
    dialog.destroy()


def dialog_info(dialog):
    import vf2_rename_family as rename
    folder_name = dialog._vf2_folder_box.get()
    picked = dialog._vf2_slot_list.curselection()[0]
    documents = sb.documents_folder()
    return [info for info in rename.read_slots(documents / "LDW" / folder_name)][picked]


def test_the_rows_say_they_are_the_virtual_villagers_patchers_names():
    """Names match the Virtual Villagers patcher's (and the Virtual Families 1 patcher's)."""
    import vf2_tools_gui as tools
    assert tools.CHECK_LOGS_LABEL.startswith("Check logs automatically")
    source = (ROOT / "src" / "vf2_tools_gui.py").read_text("utf-8")
    assert '"Check Saves & Logs..."' in source and '"Repair Saves & Logs..."' in source
