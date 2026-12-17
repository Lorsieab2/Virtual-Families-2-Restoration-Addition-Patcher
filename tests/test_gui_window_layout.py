#!/usr/bin/env python3
"""No jumbled buttons (the owner, 2026-12-08: "Make sure the buttons arent jumbled!!"): every window the patcher shows,
at Windows' 100%, 125% and 150% display scaling (Tk scaling 96, 120 and 144 dpi; the Tk fonts follow), laid out with
no control on top of another and none cut off.

For each window, after it is laid out, every shown control is checked against the others in its own container:
* no two shown siblings overlap (a row that sits on top of another row hides it);
* each lies inside its container and inside its window (a scrolled page in a canvas may run past the canvas's view:
  the scroll bars reach the rest, so only the canvas itself has to be in the window);
* a label, button or tick box is never given less room than its words need (its text would be cut off).

All saves here are temp copies: vf2_save_backup.documents_folder points at a temp Documents folder, and the patcher's
local settings file at a temp file.
"""
from __future__ import annotations

import gzip
import json
import sys
from contextlib import ExitStack, suppress
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tests"))
sys.path.append(str(ROOT / "work"))          # export_offline_patch_bundle only: the windows are src's

tk = pytest.importorskip("tkinter")
from tkinter import ttk  # noqa: E402

FOLDER = "Virtual Families 2 - Modded B209"
FIX = ROOT / "tests" / "fixtures" / "vf2_saves"
SCALINGS = {100: 96, 125: 120, 150: 144}               # Windows display scaling -> Tk dpi
SLACK = 1                                               # px: rounding in Tk's own geometry
HIDDEN = True                                           # windows off screen and see-through while checked


# ===================================================================== the check
TEXT_CLASSES = {"Label", "TLabel", "Button", "TButton", "Checkbutton", "TCheckbutton", "Radiobutton",
                "TRadiobutton", "Menubutton", "TMenubutton"}
SCROLLED = ("Canvas",)          # a canvas's windows are a scrolled page: they may run past its view


def _box(widget) -> tuple[int, int, int, int]:
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    return x, y, x + widget.winfo_width(), y + widget.winfo_height()


def _name(widget) -> str:
    text = ""
    with suppress(tk.TclError, AttributeError):
        text = str(widget.cget("text"))
    return f"{widget.winfo_class()} {str(widget)}" + (f" {text[:50]!r}" if text else "")


def _inside(inner, outer) -> bool:
    return (inner[0] >= outer[0] - SLACK and inner[1] >= outer[1] - SLACK
            and inner[2] <= outer[2] + SLACK and inner[3] <= outer[3] + SLACK)


def _overlap(a, b) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > SLACK and min(a[3], b[3]) - max(a[1], b[1]) > SLACK


def _children(widget) -> tuple[list, list]:
    """The children on screen, and those packed or gridded yet left off it (pack and grid unmap a control there is no
    room for: squeezed out of its window)."""
    shown, dropped = [], []
    for child in widget.winfo_children():
        if isinstance(child, (tk.Toplevel, tk.Menu)):
            continue
        with suppress(tk.TclError):
            if child.winfo_ismapped():
                shown.append(child)
            elif child.winfo_manager() in ("pack", "grid"):
                dropped.append(child)
    return shown, dropped


def layout_problems(window) -> list[str]:
    """Every overlap and cut-off in one window (a Tk or Toplevel), as readable lines."""
    window.update_idletasks()
    window.update()
    problems: list[str] = []
    top = _box(window)

    def visit(widget, scrolled: bool) -> None:
        children, dropped = _children(widget)
        for child in dropped:
            problems.append(f"{_name(child)} is left off the window: there is no room for it in {_name(widget)}")
        here = _box(widget)
        in_canvas = widget.winfo_class() in SCROLLED
        boxes = [(child, _box(child)) for child in children]
        for child, box in boxes:
            if not in_canvas:
                if not _inside(box, here):
                    problems.append(f"{_name(child)} {box} runs out of its container {_name(widget)} {here}")
                elif not scrolled and not _inside(box, top):
                    problems.append(f"{_name(child)} {box} is cut off by the window's edge {top}")
            if child.winfo_class() in TEXT_CLASSES:
                if (child.winfo_width() < child.winfo_reqwidth() - SLACK
                        or child.winfo_height() < child.winfo_reqheight() - SLACK):
                    problems.append(f"{_name(child)} is {child.winfo_width()}x{child.winfo_height()}, its words need "
                                    f"{child.winfo_reqwidth()}x{child.winfo_reqheight()}")
        for i, (a, box_a) in enumerate(boxes):
            for b, box_b in boxes[i + 1:]:
                if _overlap(box_a, box_b):
                    problems.append(f"{_name(a)} {box_a} overlaps {_name(b)} {box_b}")
        for child in children:
            visit(child, scrolled or in_canvas)

    visit(window, False)
    return problems


# ===================================================================== the patcher, at one scaling
def _manifest(path: Path) -> Path:
    """The real patch list (work/export_offline_patch_bundle.SETTINGS: every row's words and Settings... button)."""
    import vf2_difficulty_sliders  # noqa: F401  (src's, before the bundle can import work's copy)
    kept = list(sys.path)
    try:
        import export_offline_patch_bundle as bundle
    finally:
        sys.path[:] = kept          # it puts work/ first: every window module must still come from src/
    rows = []
    for setting in bundle.SETTINGS:
        row = {key: setting[key] for key in ("id", "label", "description", "category", "default", "slider", "excludes")
               if key in setting}
        row["default"] = bool(setting.get("default")) and str(setting.get("default")) != "False"
        rows.append(row)
    path.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
    return path


class Patcher:
    """The patcher's window at one Tk scaling, with a temp Documents folder holding one family's save."""

    def __init__(self, tmp: Path, dpi: int) -> None:
        import offline_vf2_patcher_gui as gui
        import vf2_save_backup as sb
        self.gui, self.sb, self.tmp = gui, sb, tmp
        self.root = tk.Tk()
        # Tk's own named fonts were sized when Tk started: their point sizes, read at 100% (Tk keeps one scaling per
        # display, so an earlier window's is still set), are given again at this scaling, so they grow with it as
        # Windows would start them.
        from tkinter import font as tkfont
        self.root.tk.call("tk", "scaling", 96 / 72.0)
        named = [tkfont.nametofont(name, root=self.root) for name in tkfont.names(self.root)]
        sizes = [font.actual("size") for font in named]
        self.root.tk.call("tk", "scaling", dpi / 72.0)
        for font, size in zip(named, sizes):
            font.configure(size=size)
        self.stack = ExitStack()
        if HIDDEN:
            # Far off every screen and see-through, the patcher's own tests' way: the test never takes the player's
            # screen. Its windows are laid out exactly as on screen.
            self.root.geometry("+-20000+-20000")
            self.root.attributes("-alpha", 0.0)
            opened = tk.Toplevel.__init__

            def see_through(window, *args, **kwargs):
                opened(window, *args, **kwargs)
                with suppress(tk.TclError):
                    window.attributes("-alpha", 0.0)

            self.stack.enter_context(mock.patch.object(tk.Toplevel, "__init__", see_through))
        else:
            self.root.geometry("+0+0")
        self.docs = tmp / "Documents"
        self.folder = self.docs / "LDW" / FOLDER
        self.folder.mkdir(parents=True)
        (self.folder / "Virtual Families 20.ldw").write_bytes(
            gzip.decompress((FIX / "settings_slot0.ldw.gz").read_bytes()))
        save = gzip.decompress((FIX / "one_generation_slot3.ldw.gz").read_bytes())
        (self.folder / "Virtual Families 21.ldw").write_bytes(save)
        (self.folder / "Virtual Families 22.ldw").write_bytes(
            gzip.decompress((FIX / "ten_generations_slot4.ldw.gz").read_bytes()))
        # The first family's skin tones file, so the Skin Tones window shows a tone box per person.
        import test_vf2_skin_tones as tones_file
        import vf2_skin_tones
        tones = vf2_skin_tones.sidecar_path(self.folder, 1)
        tones.parent.mkdir(parents=True, exist_ok=True)
        tones.write_bytes(tones_file.build(save, tones_file.FAMILY))

        class NoGame:
            def find_game(self, save_folder_name):
                return []

            def suspend(self, pid, exe_name):
                raise AssertionError("no game is running")

            def resume(self, handle):
                pass

        settings = tmp / "settings.json"
        for target, name, value in (
                (gui, "local_settings_path", lambda base_dir=None: settings),
                (sb, "documents_folder", lambda: self.docs),
                (sb, "WindowsProcesses", NoGame)):
            self.stack.enter_context(mock.patch.object(target, name, value))
        for name in ("showinfo", "showerror", "showwarning", "askyesno", "askokcancel", "askyesnocancel"):
            self.stack.enter_context(mock.patch.object(gui.messagebox, name, return_value=False))
        import vf2_tools_gui
        self.stack.enter_context(mock.patch.object(vf2_tools_gui, "load_tree_settings", lambda path=None: {}))
        self.stack.enter_context(mock.patch.object(vf2_tools_gui, "save_tree_settings", lambda *a, **k: None))
        self.app = gui.VF2PatcherGUI(self.root)
        self.app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
        self.app.manifest_var.set(str(_manifest(tmp / "manifest.json")))
        assert self.app.load_manifest_settings()
        self.root.update()

    def toplevels(self) -> list:
        found, stack = [], [self.root]
        while stack:
            widget = stack.pop()
            for child in widget.winfo_children():
                if isinstance(child, tk.Toplevel):
                    found.append(child)
                stack.append(child)
        return found

    def close(self) -> None:
        with suppress(Exception):
            # Back to 100% first: Tk keeps the scaling for the display, and the next Tk window sizes its fonts by it.
            self.root.tk.call("tk", "scaling", 96 / 72.0)
        with suppress(Exception):
            self.root.destroy()
        self.stack.close()


# Each window the patcher shows: how it is opened from the patcher (its own button or link).
def _tab(p: Patcher, text: str):
    """The main window with its tab `text` shown (found by its name: the tabs' order may change)."""
    notebook = p.app.notebook
    notebook.select(next(tab for tab in notebook.tabs() if notebook.tab(tab, "text") == text))
    return p.root


def _main_patches(p: Patcher):
    return _tab(p, "Patches")


def _main_picture(p: Patcher):
    return _tab(p, "Upscaling")


def _main_tools(p: Patcher):
    return _tab(p, "Tools")


def _apply_complete(p: Patcher):
    """The window after Enable/Disable Patches: long lists of patches and files."""
    rows = [{"id": f"p{n}", "label": f"A patch with a fairly long name number {n}", "enabled": n % 3 != 0}
            for n in range(30)]
    files = [{"output_file_path": f"Images/folder {n}/a picture with a long file name {n}.png"} for n in range(60)]
    p.app._show_apply_success({"settings": {"available": rows}, "patched_files": files, "asset_files": [],
                               "game_dir": str(p.tmp / "Virtual Families 2"),
                               "output_dir": str(p.tmp / "Virtual Families 2 - Modded"),
                               "modded_save_dir": str(p.folder), "log_path": str(p.tmp / "patch log.json")})


def _last_names_random(p: Patcher):
    dialog = p.app.last_names()
    return dialog._vf2_random_dialog()


def _last_names_waiting(p: Patcher):
    """The Last Names window while vf2lastnames_b200.dll's record waits to be set aside: its long explanation, the
    waiting file's lines (more than the list shows) and the numbered files of earlier families."""
    import vf2_last_names as L
    live = L.record_path(p.folder, 1)
    live.parent.mkdir(parents=True, exist_ok=True)
    live.write_bytes(b"VF2 LAST NAMES v1\nrule\tmother\n")
    lines = "".join(f"used\tName{n}\n" for n in range(12)) + "person\tA very long first name\t3\t4\tF\tlist\n"
    L.waiting_path(p.folder, 1).write_bytes(("VF2 LAST NAMES v1\nrule\trandom\n" + lines).encode("utf-8"))
    for k in range(2, 6):
        live.with_name(f"{live.stem} (earlier family) {k}.dat").write_bytes(b"VF2 LAST NAMES v1\n")
    return p.app.last_names()


def _repair_numbers_waiting(p: Patcher):
    """Repair Saves & Logs' checklist while vf2lastnames_b200.dll's Number Names file waits to be set aside: its long
    explanation, the waiting file's lines (more than the list shows) and the numbered files of earlier families."""
    import vf2_number_names as nn
    import vf2_rename_family as rename
    live = nn.setting_path(p.folder, 1)
    live.parent.mkdir(parents=True, exist_ok=True)
    live.write_bytes(b"VF2 NUMBER NAMES v1\nauto\ton\n")
    lines = "".join(f"used\tA rather long first name {n}\t{n + 1}\n" for n in range(12))
    nn.waiting_path(p.folder, 1).write_bytes(("VF2 NUMBER NAMES v1\nauto\toff\n" + lines).encode("utf-8"))
    for k in range(2, 6):
        live.with_name(f"{live.stem} (earlier family) {k}.dat").write_bytes(b"VF2 NUMBER NAMES v1\n")
    dialog = p.app.repair_saves_and_logs()
    info = next(i for i in rename.read_slots(p.folder) if i.slot == 1)
    return p.app._repair_logs(dialog, p.folder, info)


def _translation_editor(p: Patcher):
    """The editor on a copy of the French translation, at its first translated line: French text in its boxes."""
    import shutil
    import vf2_translations_window as tw
    path = p.tmp / "fr.tsv"
    shutil.copyfile(ROOT / "translations" / "fr.tsv", path)
    window = p.app.translations()
    editor = tw.TranslationEditor(window.window, tw.GAME, path, None, [])
    rows = editor.tree.get_children()
    if rows:
        editor.tree.selection_set(rows[min(5, len(rows) - 1)])
        editor.show_row()
    return editor


def _download_from_github(p: Patcher):
    """Download from GitHub... with no network: the list is empty and the line under it says why."""
    import vf2_translations_github as ghub
    import vf2_translations_window as tw

    def offline(*_args, **_kwargs):
        raise ghub.GitHubError("GitHub could not be reached (no network in this test).")

    window = p.app.translations()
    return tw.DownloadDialog(window.window, p.tmp, http=offline, background=False)


def _credit_name(p: Patcher):
    import vf2_translations_window as tw
    window = p.app.translations()
    with mock.patch.object(tw.CreditDialog, "test_answer", lambda dialog: None):
        return tw.CreditDialog(window.window)


import vf2_difficulty_sliders as _sliders  # noqa: E402

WINDOWS = {
    "main-patches": _main_patches,
    "main-picture": _main_picture,
    "main-tools": _main_tools,
    "apply-complete": _apply_complete,
    "patch-selection-settings": lambda p: p.app.open_patch_selection_settings(),
    **{f"settings-{setting_id}": (lambda p, setting_id=setting_id: p.app.open_slider_settings(setting_id))
       for setting_id in _sliders.SETTING_IDS},
    "difficulty-sliders": lambda p: p.app.open_difficulty_sliders(),
    "skin-tone-settings": lambda p: p.app.open_skin_tone_settings(),
    "more-events-settings": lambda p: p.app.open_more_events_settings(),
    "content-filter-settings": lambda p: p.app.open_content_filter_settings(),
    "custom-events": lambda p: p.app.open_custom_events_window(),
    "back-up-saves": lambda p: p.app.back_up_saves(),
    "backups": lambda p: p.app.backups(),
    "copy-player-slot": lambda p: p.app.copy_player_slot(),
    "rename-family": lambda p: p.app.rename_family(),
    "game-speed": lambda p: p.app.game_speed(),
    "revive-earlier-deaths": lambda p: p.app.revive_records(),
    "family-tree": lambda p: p.app.open_family_tree(),
    "last-names": lambda p: p.app.last_names(),
    "last-names-random": _last_names_random,
    "last-names-waiting": _last_names_waiting,
    "game-mechanics": lambda p: p.app.game_mechanics(),
    "picture-studio": lambda p: p.app.picture_maker(),
    "game-text": lambda p: p.app.game_text(),        # Picture Studio, on its Text tab
    "unicode-font": lambda p: p.app.unicode_font(),
    "translations": lambda p: p.app.translations(),
    "translation-editor-french": _translation_editor,
    "download-from-github": _download_from_github,
    "credit-name": _credit_name,
    "skin-tones": lambda p: p.app.skin_tones(),
    "check-saves-and-logs": lambda p: p.app.check_saves_and_logs(),
    "repair-saves-and-logs": lambda p: p.app.repair_saves_and_logs(),
    "repair-numbers-waiting": _repair_numbers_waiting,
    "write-family-roster": lambda p: p.app.write_family_roster(),
    "how-to-use": lambda p: p.app.show_how_to_use_guide(),
    "how-to-use-one": lambda p: p.app._show_how_to_use("skin_tones_window"),
}


def open_window(p: Patcher, name: str) -> list:
    """Open one window; every new window it shows (the first is the one asked for)."""
    before = set(map(str, p.toplevels()))
    result = WINDOWS[name](p)
    p.root.update()
    shown = [w for w in p.toplevels() if str(w) not in before and w.winfo_exists() and w.winfo_viewable()]
    if result is p.root:
        return [p.root]
    if isinstance(result, tk.Misc):
        shown.sort(key=lambda w: str(w) != str(result))
    elif result is not None and hasattr(result, "window"):
        shown.sort(key=lambda w: str(w) != str(result.window))
    return shown


@pytest.fixture(params=sorted(SCALINGS), ids=lambda s: f"{s}pct")
def patcher(request, tmp_path):
    try:
        p = Patcher(tmp_path, SCALINGS[request.param])
    except tk.TclError as error:
        pytest.skip(f"no display available for Tk ({error})")
    yield p
    p.close()


@pytest.mark.parametrize("name", list(WINDOWS))
def test_no_control_overlaps_or_is_cut_off(patcher, name):
    windows = open_window(patcher, name)
    assert windows, f"{name} did not open"
    problems = []
    for window in windows:
        problems += layout_problems(window)
    assert not problems, "\n".join(problems)
