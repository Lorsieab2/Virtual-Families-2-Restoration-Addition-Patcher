"""Nothing the patcher's window queues for later outlives it. Closed at once after its patch list is built (before
Tk's first idle pass), the window left an idle layout or resize call queued for each patch row's description and the
patch page: Tk then ran a command it had already deleted, a Tcl background error ("invalid command name
...<lambda>") for each. Every such call is now cancelled when its widget or window is destroyed (as _window_buttons
does for a window's), so the background errors are none."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tests"))

tk = pytest.importorskip("tkinter")

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")


@pytest.fixture
def root():
    tk_root = None
    for _attempt in range(3):           # a new Tk now and then cannot find init.tcl on a busy machine: try again
        try:
            tk_root = tk.Tk()
            break
        except tk.TclError as exc:
            problem = exc
            time.sleep(0.2)
    if tk_root is None:
        pytest.skip(f"no Tk display: {problem}")
    tk_root.withdraw()
    yield tk_root
    tk_root.destroy()


def pump(root, seconds: float = 0.5) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def background_errors(root) -> list:
    errors: list = []
    root.tk.createcommand("bgerror", lambda *message: errors.append(message))
    return errors


def build(root, tmp_path, monkeypatch, load: bool = True):
    import offline_vf2_patcher_gui as gui
    import test_gui_window_layout as layout
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "local.json")
    top = tk.Toplevel(root)
    top.withdraw()
    app = gui.VF2PatcherGUI(top)
    app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
    if load:
        app.manifest_var.set(str(layout._manifest(tmp_path / "manifest.json")))
        assert app.load_manifest_settings()
    return app, top


def test_closed_at_once_after_the_manifest_loads_leaves_no_background_error(root, tmp_path, monkeypatch):
    errors = background_errors(root)
    _app, top = build(root, tmp_path, monkeypatch)
    top.destroy()                                   # before Tk's first idle pass
    pump(root)
    assert errors == []


def test_closed_at_once_after_it_is_built_leaves_no_background_error(root, tmp_path, monkeypatch):
    errors = background_errors(root)
    _app, top = build(root, tmp_path, monkeypatch, load=False)
    top.destroy()
    pump(root)
    assert errors == []


def test_closed_at_once_after_a_reload_leaves_no_background_error(root, tmp_path, monkeypatch):
    errors = background_errors(root)
    app, top = build(root, tmp_path, monkeypatch)
    pump(root, 0.3)
    assert app.load_manifest_settings()             # the rows built again, their idle work queued again
    top.destroy()
    pump(root)
    assert errors == []


def test_the_queued_work_still_runs_while_the_window_is_open(root, tmp_path, monkeypatch):
    errors = background_errors(root)
    app, top = build(root, tmp_path, monkeypatch)
    pump(root, 0.3)
    assert errors == []
    assert all(int(w.cget("height")) >= 1 for w in app.description_widgets)
    top.destroy()
    pump(root, 0.2)
    assert errors == []
