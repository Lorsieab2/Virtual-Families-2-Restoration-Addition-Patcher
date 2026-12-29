"""Custom Events: "My custom events also come by themselves" (the player's own events in More Events' natural draw).

* always: the patcher writes CustomNatural=1 into "More Events.ini" only when asked, keeps the folder's own choice when it
  is not told, and the window's checkbox is on at first, saved, handed on and grey without More Events;
* with Visual Studio (VF2_VCVARS32): the DLL's own source, built into a harness, draws the folder's events by their
  weights, of the right kind, for free, and never one with Natural: no or one written in the game.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runtime" / "native" / "b200customevents"
sys.path.insert(0, str(ROOT / "src"))

import offline_vf2_patcher as patcher  # noqa: E402
import vf2_custom_events as ce  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")


# ===================================================================== the patcher's file
def folder_with_dll(tmp_path) -> Path:
    folder = tmp_path / patcher.SKIN_TONES_FOLDER
    folder.mkdir(parents=True)
    (folder / patcher.CUSTOM_EVENTS_DLL).write_bytes(b"x")
    (tmp_path / "events").mkdir()
    return folder / patcher.MORE_EVENTS_FILE


def write(tmp_path, natural, kept=False, more=True):
    patcher.write_custom_events(
        argparse.Namespace(custom_events_dir=str(tmp_path / "events"), custom_events_natural=natural), tmp_path,
        {"custom_events", "more_events"} if more else {"custom_events"}, [], kept_natural=kept)


def test_the_choice_is_written_and_kept(tmp_path):
    ini = folder_with_dll(tmp_path)
    assert patcher.read_custom_events_natural(None) is False and patcher.read_custom_events_natural(tmp_path) is False
    write(tmp_path, None)
    assert b"CustomNatural" not in ini.read_bytes()                       # an apply that says nothing changes nothing
    assert ini.read_bytes() == patcher.more_events_ini(False)
    write(tmp_path, "on")
    assert ini.read_bytes() == patcher.more_events_ini(False) + b"CustomNatural=1\r\n"
    assert patcher.read_custom_events_natural(tmp_path) is True
    write(tmp_path, None, kept=patcher.read_custom_events_natural(tmp_path))
    assert patcher.read_custom_events_natural(tmp_path) is True
    write(tmp_path, "off", kept=True)
    assert patcher.read_custom_events_natural(tmp_path) is False
    write(tmp_path, "on", more=False)
    assert not ini.exists()                                               # only while More Events is on


# ===================================================================== the window
def test_the_checkbox(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "s.json"
    assert gui.load_saved_custom_events_natural(path) is True             # on at first
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Game"}), encoding="utf-8")
    gui.save_saved_custom_events_natural(False, path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"vanilla_game_dir": "C:/Game", "custom_events_natural": False}
    assert gui.load_saved_custom_events_natural(path) is False
    for given, handed in ((None, None), (True, "on"), (False, "off")):
        args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", custom_events_natural=given)
        assert args.custom_events_natural == handed
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: path)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    try:
        app = gui.VF2PatcherGUI(root)
        more = app.setting_vars[gui.MORE_EVENTS_SETTING_ID] = tk.BooleanVar(master=root, value=False)
        assert app.custom_natural_var.get() is False                      # as the settings file says
        words = lambda window: [w.cget("text") for w in descend(window) if "text" in w.keys()]
        window = app.open_custom_events_window()
        assert str(window._vf2_natural.cget("state")) == "disabled" and "Needs More Events." in words(window)
        window._vf2_close()
        more.set(True)
        window = app.open_custom_events_window()
        assert "My custom events also come by themselves" in words(window) and "Needs More Events." not in words(window)
        window._vf2_natural.invoke()
        assert gui.load_saved_custom_events_natural() is True             # saved at once
        window._vf2_close()
        del app.setting_vars[gui.MORE_EVENTS_SETTING_ID]                  # no game folder here: no settings to set
        for button in (app.select_owners_default_settings, app.select_default_settings):
            app.custom_natural_var.set(False)
            button()
            assert app.custom_natural_var.get() is True
    finally:
        root.destroy()


def descend(widget):
    for child in widget.winfo_children():
        yield child
        yield from descend(child)


# ===================================================================== the DLL's draw
HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static int __cdecl TestPeople(int *slots, int) { slots[0] = 3; return 1; }
static const char *__cdecl TestName(int slot) { return slot == 3 ? "Ann" : 0; }
static const char *__cdecl TestFamily() { return "Smith"; }
static int gCounted, gMoney;
static void __cdecl TestEffect(int code, int amount, int) { if (code == ME_EVENT_DONE) ++gCounted; if (code == CE_MONEY) gMoney += amount; }
static int __cdecl TestQuery(int, int) { return 0; }
static bool gRefuse;
static int __cdecl TestPopup(const VF2CustomEventsPopup *p) {
    if (gRefuse) return -1;
    if (p->text[0] == '#') printf("%s|%d\n", p->text, p->email);
    else printf("other|%d\n", p->email);
    return 0;
}
static VF2CustomEventsHost gTestHost = { 3, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily, TestPopup };
static void __cdecl History(int kind, const char *title, int, int, const char *) { if (kind == 2) printf("LOG %s\n", title); }
static int __cdecl Message(HWND, const wchar_t *, UINT) { printf("ASKED\n"); return IDCANCEL; }
int wmain(int argc, wchar_t **argv) {          // the folder of the written events, the kind, how many times
    gModule = GetModuleHandleW(0);
    gTestWrittenFolder = argv[1];
    gTestHistory = History;
    gTestMessage = Message;
    gRefuse = argc > 4;
    B200CustomEvents_Startup(&gTestHost);
    const int kind = _wtoi(argv[2]), times = _wtoi(argv[3]);
    int came = 0;
    for (int i = 0; i < times; ++i) came += B200CustomEvents_Natural(kind);
    printf("CAME %d COUNTED %d MONEY %d\n", came, gCounted, gMoney);
    return 0;
}
'''
EVENTS = """\
Event: Rare
Text: #rare
Money: +1

Event: Often
Version: 3
Draw weight: 400
Text: #often

Event: Never
Version: 3
Natural: no
Draw weight: 10000
Text: #never

Event: Letter
Version: 3
Kind: email
Draw weight: 400
Text: #letter
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("natural")
    src, exe, script = tmp / "natural.cpp", tmp / "natural.exe", tmp / "build.bat"
    src.write_text(HARNESS.replace("@SOURCE@", (SRC / "b200customevents.cpp").as_posix()), encoding="utf-8")
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" /Fe"{exe}" '
        "/link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n", encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    events = ce.parse(EVENTS, "t.txt")
    assert all(e.ok for e in events), [e.problems for e in events]
    (tmp / ce.COMPILED_NAME).write_bytes(ce.compile_events(events)[0])

    def run(kind, times, percent=100, natural=True, *more):
        (tmp / patcher.MORE_EVENTS_FILE).write_bytes(patcher.more_events_ini(False, replace_percent=percent,
                                                                             custom_natural=natural))
        done = subprocess.run([str(exe), str(tmp / "none"), str(kind), str(times), *more], capture_output=True, timeout=120)
        assert done.returncode == 0, (done.returncode, done.stdout[-500:], done.stderr)
        *lines, last = done.stdout.decode("cp1252").splitlines()
        assert "ASKED" not in lines                                       # free: nothing is asked
        return Counter(lines), dict(zip(last.split()[::2], map(int, last.split()[1::2])))
    return run


def test_they_come_by_their_weights(built):
    count, end = built(2, 4000)
    assert not [k for k in count if "never" in k or "letter" in k]
    # Often weighs 400, Rare 1, each added event 1 (at most 70 of them)
    often, rare = count["LOG Often"], count["LOG Rare"]
    assert often > 4000 * 400 / (400 + 1 + 80) * 0.95 and rare < 60
    assert end["CAME"] == end["COUNTED"] == 4000 and end["MONEY"] >= rare


def test_an_e_mail_comes_as_one(built):
    count, _ = built(1, 2000)
    assert count["LOG Letter"] > 1500 and not count["LOG Often"] and not count["LOG Rare"]
    assert not [k for k in count if k.endswith("|0")]                      # all in the e-mail look


def test_only_when_asked_and_only_on_a_pass(built):
    count, end = built(2, 1000, natural=False)
    assert not [k for k in count if k.startswith("LOG")] and end["CAME"] > 0
    count, end = built(2, 1000, percent=0)
    assert not count and end["CAME"] == 0
    _, end = built(2, 4000, percent=30)
    assert 1000 < end["CAME"] < 1400


def test_one_the_game_cannot_show_leaves_the_games_own_event(built):
    count, end = built(2, 200, 100, True, "refuse")
    assert not count and end == {"CAME": 0, "COUNTED": 0, "MONEY": 0}
