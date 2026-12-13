"""The Difficulty Sliders page (the Virtual Villagers patcher's, src/vv_fun_patcher_gui.py _open_difficulty_sliders):
every Difficulty Slider on one page, each beside its patch's name, grayed out with a note while its patch is not
ticked, with the Easy / Normal / Hard line above them. The numbers are the rows' Settings... windows' own (the same
number, saved at once), and a change is written to the Run Log. The page has both scroll bars, fits the screen, and
leaves no Tcl background error behind when it closes."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tests"))

tk = pytest.importorskip("tkinter")

import vf2_difficulty_sliders as ds  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")


@pytest.fixture
def app(tmp_path, monkeypatch):
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(gui, "DIFFICULTY_SLIDER_LOG_DELAY_MS", 20)
    root = None
    for _attempt in range(3):           # a new Tk now and then cannot find init.tcl on a busy machine: try again
        try:
            root = tk.Tk()
            break
        except tk.TclError as exc:
            problem = exc
            time.sleep(0.2)
    if root is None:
        pytest.skip(f"no display available for Tk: {problem}")
    root.withdraw()
    errors: list = []
    root.tk.createcommand("bgerror", lambda *message: errors.append(message))
    root.report_callback_exception = lambda *exc: errors.append(exc)
    window = gui.VF2PatcherGUI(root)
    rows = [{"id": "revive", "label": "Revive", "description": "d", "default": True, "category": "optional"},
            {"id": ds.NEVER_FAILS_SETTING_ID, "label": ds.NEVER_FAILS_LABEL, "description": "d", "default": False,
             "category": "optional"}]
    rows += [{"id": s.setting_id, "label": s.label, "description": "d", "default": False, "category": "optional",
              "slider": {"key": s.key}} for s in ds.SLIDERS]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
    window.manifest_var.set(str(manifest))
    window._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
    assert window.load_manifest_settings()
    window.gui = gui
    window.errors = errors
    window.saved_path = tmp_path / "s.json"
    yield window
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    try:
        root.destroy()
    except tk.TclError:
        pass


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def pump(root, seconds: float = 0.2) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def log_text(app) -> str:
    return app.log_text.get("1.0", "end")


def saved(app) -> dict:
    return json.loads(app.saved_path.read_text(encoding="utf-8"))["difficulty_sliders"]


def type_in(page, index: int, text: str) -> None:
    """Type a number in a row's box and press Enter (its commit, as the box's Enter binding calls it)."""
    box = page._vf2_rows[index][2]
    box.delete(0, "end")
    box.insert(0, text)
    page._vf2_commits[index]()


def test_the_main_window_button_opens_the_page_once(app):
    buttons = [w for w in walk(app.root) if w.winfo_class() == "TButton"
               and str(w.cget("text")) == app.gui.DIFFICULTY_SLIDERS_BUTTON]
    assert len(buttons) == 1 and "difficulty_sliders" in app.help_keys
    buttons[0].invoke()
    page = app.difficulty_sliders_window
    assert page is not None and page.winfo_exists() and page.title() == "Difficulty Sliders"
    assert app.open_difficulty_sliders() is page                      # a second click brings it forward
    page._vf2_close()
    assert app.difficulty_sliders_window is None and app.difficulty_slider_rows == []
    assert app.errors == []


def test_the_page_lists_every_slider_with_its_patch_name(app):
    page = app.open_difficulty_sliders()
    app.root.update_idletasks()
    assert [row[0] for row in page._vf2_rows] == [s.setting_id for s in ds.SLIDERS]
    texts = [str(w.cget("text")) for w in walk(page) if w.winfo_class() == "TLabel"]
    assert app.gui.DIFFICULTY_SLIDERS_INTRO in texts and "Difficulty:" in texts
    for (setting_id, scale, box, _note), slider in zip(page._vf2_rows, ds.SLIDERS):
        line = scale.master
        names = [str(w.cget("text")) for w in line.winfo_children() if w.winfo_class() == "TLabel"]
        assert names[0] == f"{app.settings[setting_id].label}:" == f"{slider.label}:"
        assert box.get() == slider.label_for(slider.default_number)
        assert setting_id in app.help_keys                            # its "?"
    page._vf2_close()


def test_the_off_note_appears_exactly_when_the_patch_is_off(app):
    off = app.gui.DIFFICULTY_SLIDER_OFF_NOTE
    assert off == "(its patch is not ticked)"
    app.clear_all_settings()
    page = app.open_difficulty_sliders()
    for setting_id, scale, box, note in page._vf2_rows:
        assert str(note.cget("text")) == off
        assert str(scale.cget("state")) == "disabled" and box.instate(["disabled"])
    app.setting_vars["salary_slider"].set(True)                       # ticked on the Patches tab: the note goes
    for setting_id, scale, box, note in page._vf2_rows:
        on = setting_id == "salary_slider"
        assert str(note.cget("text")) == ("" if on else off), setting_id
        assert str(scale.cget("state")) == ("normal" if on else "disabled")
        assert box.instate(["!disabled"] if on else ["disabled"])
    app.select_owners_default_settings()                              # every slider row ticked
    assert all(str(note.cget("text")) == "" for *_rest, note in page._vf2_rows)
    assert app.load_manifest_settings()                               # the rows rebuilt: the notes still follow
    for setting_id, _scale, _box, note in page._vf2_rows:
        assert str(note.cget("text")) == ("" if app.setting_vars[setting_id].get() else off), setting_id
    app.setting_vars["prices_slider"].set(True)
    app.setting_vars["salary_slider"].set(False)
    notes = {row[0]: str(row[3].cget("text")) for row in page._vf2_rows}
    assert notes["prices_slider"] == "" and notes["salary_slider"] == off
    page._vf2_close()
    assert app.errors == []


def test_a_change_saves_the_same_number_as_the_rows_window_and_is_logged(app, monkeypatch):
    app.select_owners_default_settings()
    page = app.open_difficulty_sliders()
    window = app.open_slider_settings("prices_slider")
    _id, scale, box, _note = page._vf2_rows[0]
    before = log_text(app)
    type_in(page, 0, "-2")
    assert app.slider_values["prices"] == 0.5 and saved(app)["prices_multiplier"] == 0.5   # saved at once
    assert window._vf2_box.get() == "-2" and int(window._vf2_scale.get()) == int(scale.get())
    pump(app.root)
    added = log_text(app)[len(before) - 1:]
    assert added.count("Difficulty Sliders: 0.1-10x Prices set to 0.5x (was 2x).") == 1
    # The row's window changes it: the page follows, saved. A drag is one line, once it settles (here: as the page
    # closes, the wait made longer than the test).
    monkeypatch.setattr(app.gui, "DIFFICULTY_SLIDER_LOG_DELAY_MS", 600_000)
    for position in (900, 800, ds.track_position(3)):
        window._vf2_scale.set(position)
        app.root.update()
    assert app.slider_values["prices"] == 3 and box.get() == "3" and saved(app)["prices_multiplier"] == 3
    window._vf2_close()
    bank = page._vf2_rows[5]                                          # the bank's rate, in percent
    assert bank[0] == "bank_interest_rate"
    type_in(page, 5, "5")
    assert saved(app)["interest_rate_percent"] == 5
    pump(app.root)
    assert log_text(app)[len(before) - 1:].count("Difficulty Sliders:") == 1
    page._vf2_close()
    added = log_text(app)[len(before) - 1:]
    assert added.count("0.1-10x Prices set to") == 2 and "0.1-10x Prices set to 3x (was 0.5x)." in added
    assert "Difficulty Sliders: 1-11% Bank Interest Rate set to 5% (was 1%)." in added
    assert app.errors == []


def test_the_presets_on_the_page(app):
    page = app.open_difficulty_sliders()
    buttons = {str(w.cget("text")): w for w in walk(page) if w.winfo_class() == "TButton"}
    assert {"Easy", "Normal", "Hard", "?", "Close"} <= set(buttons)
    buttons["Hard"].invoke()
    numbers = ds.preset_numbers("Hard")
    assert {s for s in ds.SETTING_IDS if app.setting_vars[s].get()} == ds.preset_ticks("Hard")
    assert app.slider_values == {s.key: numbers[s.setting_id] for s in ds.SLIDERS}
    for (setting_id, _scale, box, note), slider in zip(page._vf2_rows, ds.SLIDERS):
        assert box.get() == slider.label_for(numbers[setting_id])
        off = setting_id not in ds.preset_ticks("Hard")
        assert str(note.cget("text")) == (app.gui.DIFFICULTY_SLIDER_OFF_NOTE if off else ""), setting_id
    pump(app.root)
    buttons["Normal"].invoke()
    assert all(str(note.cget("text")) == app.gui.DIFFICULTY_SLIDER_OFF_NOTE for *_rest, note in page._vf2_rows)
    pump(app.root)
    assert "Difficulty Sliders: 0.1-10x Prices set to 1x (was 2x)." in log_text(app)
    # The presets' line stays on the Patches tab too.
    texts = [str(w.cget("text")) for w in walk(app.settings_inner) if w.winfo_class() in ("TButton", "TLabel")]
    assert "Difficulty:" in texts and {"Easy", "Normal", "Hard"} <= set(texts)
    page._vf2_close()
    assert app.errors == []


def test_the_page_has_both_scroll_bars_and_fits_the_screen(app):
    from test_scroll_bars_both import scroll_problems
    app.root.geometry("+-20000+-20000")             # shown (a page of a hidden window is hidden too), off the screen
    app.root.deiconify()
    page = app.open_difficulty_sliders()
    page.attributes("-alpha", 0.0)
    page.update_idletasks()
    assert scroll_problems(page) == []
    page.update()
    assert page.winfo_width() <= page.winfo_screenwidth() and page.winfo_height() <= page.winfo_screenheight()
    page._vf2_close()


def test_no_tcl_error_is_left_after_closing(app):
    page = app.open_difficulty_sliders()
    app.setting_vars["prices_slider"].set(True)
    type_in(page, 0, "4")                                             # a Run Log line is waiting
    page.destroy()
    pump(app.root, 0.3)
    assert app.errors == []
    assert "0.1-10x Prices set to 4x" in log_text(app)
    assert app.difficulty_sliders_window is None
    app.set_slider_values({"prices": 2})                              # nothing follows the closed page
    pump(app.root, 0.2)
    assert app.errors == []
    # The patcher closed with the page open and a line waiting.
    page = app.open_difficulty_sliders()
    app.set_slider_values({"sickness": 3})
    errors = app.errors
    app.root.destroy()
    assert errors == []
