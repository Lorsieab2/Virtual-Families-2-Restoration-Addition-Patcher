#!/usr/bin/env python3
"""Both scroll bars on every window (the owner, 2026-12-12): every window and tool window the patcher makes (the main
window's tabs too) shows a vertical and a horizontal scroll bar, always (grayed, never hidden, when nothing overflows),
its content scrolls both ways, and it can be resized. Every list, text box, table and scrolling canvas in it has both
bars too. Only the plain Windows message boxes (Yes / No / OK) and the hover tips are left as they are.

Each window is opened the way the patcher opens it (tests/test_gui_window_layout.py's windows, at 100% display
scaling, plus the windows those do not reach) and checked:
* it is resizable both ways;
* it shows a vertical and a horizontal scroll_both.AlwaysScrollbar;
* every scroll bar in it is an AlwaysScrollbar, placed (never taken off the window);
* every Text (but a read-only one used as a label), Listbox and Treeview in it, and every Canvas that scrolls, moves a vertical and a
  horizontal AlwaysScrollbar (its scroll commands are followed to the bars they set).
All saves are temp copies (tests/test_gui_window_layout.py's Patcher).
"""
from __future__ import annotations

import sys
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tests"))

tk = pytest.importorskip("tkinter")
from tkinter import ttk  # noqa: E402

import scroll_both  # noqa: E402
import test_gui_window_layout as layout  # noqa: E402

SCROLLING = (tk.Text, tk.Listbox, ttk.Treeview)        # always scroll; a Canvas only when it has a scroll command


def _walk(widget):
    """Every widget in the window, without the windows it opened."""
    for child in widget.winfo_children():
        if isinstance(child, (tk.Toplevel, tk.Menu)):
            continue
        yield child
        yield from _walk(child)


def _orient(bar) -> str:
    return str(bar.cget("orient"))


def _reached(widget, option: str, bars: list) -> list:
    """The AlwaysScrollbars `widget`'s scroll command (`option`) sets: it is called with a view no bar has, and the
    bars showing that view are the ones it reached. The widget's own view is given back to them after."""
    command = str(widget.cget(option))
    if not command:
        return []
    probe = ("0.123", "0.456")
    widget.tk.call(command, *probe)
    hit = [bar for bar in bars if tuple(f"{float(v):.3f}" for v in bar.get()) == probe]
    view = widget.yview() if option == "yscrollcommand" else widget.xview()
    widget.tk.call(command, *view)
    return hit


def _text_label(text) -> bool:
    """A Text that is a label: read-only, no frame and no scroll command (sized to its words, it never scrolls)."""
    return (str(text.cget("state")) == "disabled" and int(text.cget("borderwidth")) == 0
            and int(text.cget("highlightthickness")) == 0
            and not str(text.cget("yscrollcommand")) and not str(text.cget("xscrollcommand")))


def scroll_problems(window) -> list[str]:
    """What breaks the rule in one window (a Tk or a Toplevel), as readable lines."""
    window.update_idletasks()
    window.update()
    problems: list[str] = []
    name = window.title() or str(window)
    if tuple(bool(v) for v in window.resizable()) != (True, True):
        problems.append(f"{name}: not resizable both ways ({window.resizable()})")
    widgets = list(_walk(window))
    bars = [w for w in widgets if isinstance(w, (ttk.Scrollbar, tk.Scrollbar))]
    always = [w for w in bars if isinstance(w, scroll_both.AlwaysScrollbar)]
    for bar in bars:
        if not isinstance(bar, scroll_both.AlwaysScrollbar):
            problems.append(f"{name}: {bar} is a {type(bar).__name__}, not an AlwaysScrollbar")
        elif not bar.winfo_manager():
            problems.append(f"{name}: {bar} ({_orient(bar)}) is not on the window")
    for orient in ("vertical", "horizontal"):
        if not any(_orient(bar) == orient and bar.winfo_ismapped() for bar in always):
            problems.append(f"{name}: no {orient} scroll bar is shown")
    for widget in widgets:
        if isinstance(widget, tk.Canvas):
            if not (str(widget.cget("yscrollcommand")) or str(widget.cget("xscrollcommand"))):
                continue                    # a picture, not a scrolling area
        elif not isinstance(widget, SCROLLING):
            continue
        elif isinstance(widget, tk.Text) and _text_label(widget):
            continue                        # a label written with a Text (the patch rows' descriptions)
        for option, orient in (("yscrollcommand", "vertical"), ("xscrollcommand", "horizontal")):
            if not any(_orient(bar) == orient for bar in _reached(widget, option, always)):
                problems.append(f"{name}: {widget.winfo_class()} {widget} has no {orient} AlwaysScrollbar")
    return problems


# ===================================================================== the windows layout's test does not open
def _wait_window(p):
    import offline_vf2_patcher_gui as gui
    return gui.WaitWindow(p.root, "Please wait", "Please wait...", modal=False)


def _parent(p):
    """A window for a dialog to belong to (it is not one of the windows checked)."""
    parent = tk.Toplevel(p.root)
    parent.not_checked = True
    return parent


def _no_wait():
    """A dialog that waits for its answer (wait_window) is checked while open: the wait returns at once."""
    return mock.patch.object(tk.Misc, "wait_window", lambda self, window=None: None)


def _confirm_copy(p):
    parent = _parent(p)
    with _no_wait():
        p.app._confirm_copy(parent, "Copy the family in Save 1 over Save 2?")
    return parent._vf2_confirm


def _confirm_preview(p):
    parent = _parent(p)
    lines = [f"Save {n}: a family with a fairly long name moves to another slot number {n}" for n in range(40)]
    with _no_wait():
        p.app._confirm_preview(parent, "Move Player Slot", "These changes will be made:", lines)
    return parent._vf2_confirm


def _log_report(p):
    parent = _parent(p)
    info = SimpleNamespace(name=None, slot=1)
    result = SimpleNamespace(summary="2 WRONG, 1 NOTE", text="== a file\nOK    one line\nWRONG another line\n" * 40)
    return p.app._show_log_report(parent, p.folder, info, result)


def _repair_list(p):
    parent = _parent(p)
    return p.app._repair_list_dialog(parent, "Renamed records", [f"A record number {n}" for n in range(80)])


def _close_check(p):
    import vf2_close_check
    window, *_rest = vf2_close_check.build_prompt(p.root, "The logs of the family have problems.\n" * 12)
    return window


def _event_library(p):
    import vf2_custom_event_library as lib
    folder = p.tmp / "Custom Events"
    folder.mkdir(exist_ok=True)
    return lib.open_library(p.root, folder)


def _event_library_help(p):
    return _event_library(p).library.show_help()


def _picture_studio_help(p):
    return p.app.picture_maker().show_help()


def _translations_guide(p):
    return p.app.translations().show_guide()


def _choose_font(p):
    import vf2_tree_editor_tools as tools
    before = set(map(str, p.toplevels()))
    with _no_wait():
        tools.choose_font(p.root, ["Arial", "Segoe UI", "Times New Roman"] * 10, "Arial")
    return next(w for w in p.toplevels() if str(w) not in before)


def _ask_string(p):
    before = set(map(str, p.toplevels()))
    with _no_wait():
        scroll_both.ask_string("Rename mark", "The mark's new name:", initialvalue="Favorite", parent=p.root)
    return next(w for w in p.toplevels() if str(w) not in before)


def _tree_editor(p):
    import test_family_tree as tree_tests
    import vf2_family_tree_window as w
    tree_tests.write_save(p.tmp, tree_tests.two_generations())
    images = tree_tests.fake_images(p.tmp / "game" / "Images")
    village = tree_tests.gen.load_village(p.tmp, tree_tests.gen.GAME, 1)
    return w.TreeEditor(tree_tests.FakeApp(p.root), p.tmp, tree_tests.gen.GAME, 1, tree_tests.gen.GAME_TITLE, images,
                        village, tree_tests.ft.Edits())


def _save_folder(p):
    import vf2_save_folder_window
    return vf2_save_folder_window.open_save_folder(p.root)


def _tree_controls(p):
    editor = _tree_editor(p)
    before = set(map(str, p.toplevels()))
    editor._help()
    return next(w for w in p.toplevels() if str(w) not in before)


EXTRA = {
    "wait": _wait_window,
    "confirm-copy": _confirm_copy,
    "confirm-preview": _confirm_preview,
    "log-report": _log_report,
    "repair-list": _repair_list,
    "close-check": _close_check,
    "custom-event-library": _event_library,
    "custom-event-library-help": _event_library_help,
    "picture-studio-help": _picture_studio_help,
    "translations-guide": _translations_guide,
    "choose-font": _choose_font,
    "ask-string": _ask_string,
    "family-tree-editor": _tree_editor,
    "family-tree-controls": _tree_controls,
    "save-folder": _save_folder,
}
WINDOWS = {**layout.WINDOWS, **EXTRA}


def open_window(p, name: str) -> list:
    """Open one window: the window asked for first, then any other it opened."""
    if name in layout.WINDOWS:
        return layout.open_window(p, name)
    before = set(map(str, p.toplevels()))
    result = WINDOWS[name](p)
    p.root.update()
    window = result if isinstance(result, tk.Misc) else result.window
    others = [w for w in p.toplevels() if str(w) not in before and w.winfo_exists() and str(w) != str(window)
              and w.winfo_viewable() and not getattr(w, "not_checked", False)]
    return [window] + others


@pytest.fixture
def patcher(tmp_path):
    try:
        p = layout.Patcher(tmp_path, layout.SCALINGS[100])
    except tk.TclError as error:
        pytest.skip(f"no display available for Tk ({error})")
    yield p
    p.close()


@pytest.mark.parametrize("name", list(WINDOWS))
def test_every_window_has_both_scroll_bars_always_and_is_resizable(patcher, name):
    windows = open_window(patcher, name)
    assert windows, f"{name} did not open"
    problems = []
    for window in windows:
        with suppress(tk.TclError):
            problems += scroll_problems(window)
    assert not problems, "\n".join(problems)


# ===================================================================== the helpers
@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no display available for Tk ({error})")
    window.geometry("+-20000+-20000")
    yield window
    window.destroy()


def test_the_check_finds_a_plain_bar_a_missing_bar_and_a_fixed_window(root):
    """The check itself fails a window that breaks the rule (a check that cannot fail is not a check)."""
    window = tk.Toplevel(root)
    window.resizable(False, False)
    text = tk.Text(window, height=5)
    bar = ttk.Scrollbar(window, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    text.pack()
    found = "\n".join(scroll_problems(window))
    assert "not resizable" in found
    assert "not an AlwaysScrollbar" in found
    assert "no horizontal scroll bar is shown" in found
    assert "has no vertical AlwaysScrollbar" in found and "has no horizontal AlwaysScrollbar" in found


def test_a_window_built_with_the_helpers_passes(root):
    window = tk.Toplevel(root)
    frame = scroll_both.scroll_window(window, padding=8)
    holder, _text = scroll_both.scrolled(frame, tk.Text, width=30, height=5)
    holder.pack(fill="both", expand=True)
    assert scroll_problems(window) == []
