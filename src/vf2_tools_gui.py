"""The Tools tab: Back Up Saves, Restore Saves, Copy Player Slot, Rename Family, Game Speed, Game Mechanics, the Family Tree Maker
(vf2_family_tree_window, its family read by vf2_genealogy), Picture Studio (vf2_picture_maker), Game Text (Picture
Studio's Text tab, vf2_text_tool), Unicode Font (vf2_unicode_font) and the guide.

A mixin for VF2PatcherGUI (offline_vf2_patcher_gui.py), kept in its own file so the window's patching code
stays as it was.  It needs from the window: ``root``, ``status_var``, ``notebook``, ``_run_with_wait`` and the
``Link.TLabel`` / ``LinkHover.TLabel`` styles.  The saves themselves are handled by vf2_save_backup,
vf2_rename_family and vf2_game_speed (no Tk there); Game Mechanics is a read-only window of text
(vf2_game_mechanics_window, its lines in vf2_game_mechanics); the guides live in vf2_how_to_use.json.

The tab and every tool window follow the Virtual Villagers Fun Patcher's (src/vv_fun_patcher_gui.py), as the
Virtual Families 1 patcher's do: the same layout, titles, headings, wording, buttons, waits and result windows, with
this game's own family wording.
"""
from __future__ import annotations

import contextlib
import json
import random
import struct
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import vf2_copy_slot
import vf2_delete_slot
import vf2_family_history
import vf2_game_mechanics_window
import vf2_game_speed
import vf2_how_to_use
import vf2_last_names
import vf2_log_tools
import vf2_long_paths as lp
import vf2_answered_questions as answered_questions
import vf2_reconcile
import vf2_reconcile_view as reconcile_view
import vf2_move_slot
import vf2_rename_family
import vf2_save_backup
import vf2_save_layout
import vf2_skin_tones
import scroll_both
from vf2_scrollbars import open_page_window, scrolled_listbox, window_page
from vf2_tree_editor_tools import scrollable_frame

TOOLS_TITLE = "Virtual Families 2 Restoration/Addition Patcher"
# The Tools tab's box: the game its tools work on (the Virtual Villagers patcher's box names its game).
TOOLS_GAME_TITLE = vf2_save_backup.GAME_TITLE
# The Tools tab tool that records family members who died before Revive was on (Revive Records in B210; the same
# name in the Virtual Families 1 patcher; the owner, 2026-12-02: "rename to make it clearer").
REVIVE_EARLIER_TITLE = "Add Earlier Deaths to Revive"
# Repair Saves & Logs' checklist (the Virtual Villagers patcher's): the gray of its notes, and the lines a row shows
# before "... and N more" and Show the list...
GRAY_NOTE = "#555555"
PREVIEW_LINES = 8
WRAP = 640
# vf2_short_names: the short file names in the save folder.
MOVE_FILES_TITLE = "Move Files to Save Folders"
# Game Speed's Normal: the paused time is never aged in, but the game makes up the real time from the change to the
# next time it runs (time away, up to 24 hours: vf2_game_mechanics), as for any family saved at Normal.
UNPAUSE_WARNING = ("Set to Normal, the next time you play this family the game will catch up the time from now until "
                   "then, as when you quit without pausing (up to 24 hours of it). Family members may age, have "
                   "babies or die in that time.\n\n")
BACKUP_SPEED_INTRO = ("Sets the game speed of the save you choose in the backup you choose, exactly as the game's own "
                      "Pause and Unpause set it. Only the backup's copies change; your own saves do not. A backup "
                      "set to Normal catches up on the time since you set it when you restore it and play (up to 24 "
                      "hours of it). Slow and Fast are not offered: the game never keeps them in a save.")
# Check logs automatically (the Virtual Villagers Fun Patcher's setting of that name, under Check Saves & Logs /
# Repair Saves & Logs; the Virtual Families 1 patcher's the same): the window's check_logs_var, kept in its local
# settings file and written beside the Family History log's DLL every time the game is patched (vf2checklogs.ini;
# vf2_close_check.py does the check when the game closes).
CHECK_LOGS_LABEL = "Check logs automatically (when the game closes; asks Repair / Not now only if something is wrong)"
CHECK_LOGS_ON_STATUS = ("Check logs automatically: on. From the next time you patch, the game checks the families you "
                        "play when it closes and, only if something is wrong, asks Repair or Not now.")
CHECK_LOGS_OFF_STATUS = ("Check logs automatically: off. From the next time you patch, nothing is checked or asked when "
                         "the game closes; use Check Saves & Logs and Repair Saves & Logs.")
# A guide's warning lines (Owner's Defaults): red and bold.
GUIDE_WARNING_COLOUR = "#c00000"
# Skin Tones' guides: the patch row's, its Preferred skin tone's and the Tools window's. The first two show the ten tones
# on a woman and a man, made from the player's own game pictures (vf2_skin_art.preview).
SKIN_TONE_GUIDES = ("skin_tones", "skin_tone_preference", "skin_tones_window")
SKIN_TONE_PREVIEW_GUIDES = ("skin_tones", "skin_tone_preference")
# The Family Tree Maker's remembered look and window, beside the patcher (its own file: the window's
# patcher_local_settings.json keeps only its folders and drops any other key when it saves them).
TREE_SETTINGS_FILE = "family_tree_settings.json"


def tree_settings_path() -> Path:
    return Path(__file__).resolve().parent / TREE_SETTINGS_FILE


def load_tree_settings(path: Path | None = None) -> dict:
    """{"style": ..., "window": ...}, or {} when there is none or it does not read."""
    try:
        data = json.loads((path or tree_settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_tree_settings(style: dict | None, window: dict | None, path: Path | None = None) -> None:
    (path or tree_settings_path()).write_text(
        json.dumps({"style": style or {}, "window": window or {}}, indent=2) + "\n", encoding="utf-8")


def modded_copy_exe(folder: Path | str | None) -> Path | None:
    """The patched game in ``folder`` (the Patch tab's Modded output folder), or None when the folder holds no
    patched copy (no patcher files folder, or no game). A "- Modded" exe comes first."""
    import vf2_save_folder
    if not folder:
        return None
    folder = Path(folder)
    try:
        if not (folder / vf2_save_folder.PATCHER_FILES_FOLDER).is_dir():
            return None
        exes = sorted((p for p in folder.glob("*.exe") if p.is_file() and p.name.casefold() != "uninst.exe"),
                      key=lambda p: p.name.casefold())
    except OSError:
        return None
    modded = [p for p in exes if vf2_save_backup.is_patcher_save_folder(vf2_save_folder.exe_stem(p.name))]
    return (modded or exes or [None])[0]


def auto_number_tick(auto: bool, found: bool, ticked: bool, forced: bool) -> tuple[bool, bool]:
    """Repair Saves & Logs' "Number duplicate names" row under "Number family members who share a name
    automatically" (the Virtual Villagers patcher's auto_number_tick): (ticked, forced) after the setting changes. With
    the setting on and names to number, the row is ticked, and remembered as ticked by the setting unless the player had
    ticked it already; with the setting off, a tick the setting made is taken back and a tick the player made stays."""
    if auto and found:
        return True, forced or not ticked
    if forced:
        return False, False
    return ticked, False


def _who(info) -> str:
    """A family's name for Check Saves & Logs / Repair Saves & Logs (a save the game cannot load has none)."""
    return vf2_rename_family.shown(info.name) if info.name is not None else f"Save {info.slot}"


def _has_save(folder: Path, info) -> bool:
    """Check Saves & Logs / Repair Saves & Logs: the slot has a save file (whatever is wrong with it)."""
    return lp.long_path(vf2_rename_family.save_path(folder, info.slot)).is_file()


ALL_GENERATIONS = "All generations"      # the Last Names window's By generation box: everyone


# The Last Names window's row of someone with no last name yet (the Virtual Villagers patcher's highlight).
NO_LAST_NAME_BACKGROUND = "#fff2a8"


class ToolsTabMixin:
    """Everything the Tools tab does.  ``self`` is the VF2PatcherGUI window."""

    def _log_links(self, tool: str, links) -> None:
        """A Run Log line for each link (a junction or a symbolic link) a tool met and left alone."""
        for path in links:
            self._append_log(f"{tool}: skipped {lp.shown_path(path)}: it is a link (a junction or a symbolic link) "
                             "to another place, which is never followed, copied, moved or deleted through.\n")

    def _log_history_links(self, tool: str, folder, slots) -> None:
        """A Run Log line for each link (a junction or a symbolic link) on the way to a slot's Family History log: a
        log edit never goes through one (vf2_family_history.links). A link that is one of the log's own numbered
        files is named as that file, skipped (the other files were handled, though no record is added); any other
        link (the log folder, or a folder on its way) means the whole log was not edited."""
        for slot in slots:
            base = vf2_family_history.history_folder(Path(folder), slot)
            for path in vf2_family_history.links(Path(folder), slot):
                if Path(path).parent == base and vf2_family_history.HISTORY_FILE.match(Path(path).name):
                    self._append_log(f"{tool}: {Path(path).name} of Save {slot} was skipped: {lp.shown_path(path)} "
                                     "is a link (a junction or a symbolic link) to another place, and a log is never "
                                     "edited through a link. The log's other files were handled; a new record is "
                                     "never added while one of its files is a link (it would be numbered without "
                                     "the records behind the link).\n")
                    continue
                self._append_log(f"{tool}: the Family History log of Save {slot} was not edited: "
                                 f"{lp.shown_path(path)} is a link (a junction or a symbolic link) to another place, "
                                 "and a log is never edited through a link.\n")

    def _init_tools(self) -> None:
        self.help_keys: set[str] = set()
        self._help_windows: dict[str, tk.Toplevel] = {}
        self.saves_found_var = tk.StringVar(value="")

    # -- widgets ------------------------------------------------------------

    def _link(self, parent: tk.Widget, text: str, command) -> ttk.Label:
        """A clickable, underlined link label in the window's link style."""
        link = ttk.Label(parent, text=text, style="Link.TLabel", cursor="hand2")
        link.bind("<Button-1>", lambda _event: command())
        link.bind("<Enter>", lambda _event: link.configure(style="LinkHover.TLabel"))
        link.bind("<Leave>", lambda _event: link.configure(style="Link.TLabel"))
        return link

    def _help_button(self, parent: tk.Widget, key: str) -> ttk.Button:
        """A small "?" button that opens the brief guide for one control.

        A key with no guide fails here, while the window is built, never later on a click.
        """
        vf2_how_to_use.guide(key)
        self.help_keys.add(key)
        return ttk.Button(parent, text="?", width=2, command=lambda: self._show_how_to_use(key))

    def _scrolling_dialog(self, title: str) -> tuple[tk.Toplevel, ttk.Frame]:
        """A dialog whose content scrolls both ways once it is larger than the window, both bars always shown
        (scrollable_frame: resizable, its smallest size a third of the opening size)."""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        return dialog, scrollable_frame(dialog, padding=16)

    def _center_dialog(self, window: tk.Toplevel) -> None:
        window.update_idletasks()
        try:
            viewable = bool(self.root.winfo_viewable())
        except tk.TclError:
            viewable = False
        width, height = window.winfo_reqwidth(), window.winfo_reqheight()
        if viewable:
            x = self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - height) // 2
        else:
            x = max(0, (window.winfo_screenwidth() - width) // 2)
            y = max(0, (window.winfo_screenheight() - height) // 2)
        window.geometry(f"+{x}+{y}")

    def _hold(self, dialog: tk.Toplevel, focus: tk.Widget | None = None) -> None:
        """Hold the patcher behind a dialog (the main window stays inert while it is open).  The dialog opens where
        Windows puts a new window, as the Virtual Villagers patcher's do: a wide one centred on the patcher would
        start off the left of the screen."""
        dialog.update_idletasks()
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()
        with contextlib.suppress(tk.TclError):
            (focus or dialog).focus_set()

    # -- the tab ------------------------------------------------------------

    def _build_tools_tab(self, tab: ttk.Frame) -> None:
        """Laid out as the Virtual Villagers Fun Patcher's Tools tab: one box for the game, the save folders found in
        blue, the save tools in one row of links and the family and game tools in the next, each link with its "?";
        then the guide."""
        box = ttk.LabelFrame(tab, text=TOOLS_GAME_TITLE, padding=10)
        box.pack(fill="x")
        ttk.Label(box, textvariable=self.saves_found_var, foreground="#245a9a", wraplength=760,
                  justify="left").grid(row=0, column=0, sticky="w")
        links = ttk.Frame(box)
        links.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self._link(links, "Back Up Saves...", self.back_up_saves).pack(side="left")
        self._help_button(links, "back_up_saves").pack(side="left", padx=(3, 0))
        self._link(links, "Restore Saves...", self.restore_saves).pack(side="left", padx=(18, 0))
        self._help_button(links, "restore_saves").pack(side="left", padx=(3, 0))
        self._link(links, "Copy Player Slot...", self.copy_player_slot).pack(side="left", padx=(18, 0))
        self._help_button(links, "copy_player_slot").pack(side="left", padx=(3, 0))
        self._link(links, "Rename Family...", self.rename_family).pack(side="left", padx=(18, 0))
        self._help_button(links, "rename_family").pack(side="left", padx=(3, 0))
        self._link(links, "Game Speed...", self.game_speed).pack(side="left", padx=(18, 0))
        self._help_button(links, "game_speed").pack(side="left", padx=(3, 0))
        self._link(links, REVIVE_EARLIER_TITLE + "...", self.revive_records).pack(side="left", padx=(18, 0))
        self._help_button(links, "revive_records").pack(side="left", padx=(3, 0))
        family = ttk.Frame(box)
        family.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self._link(family, "Family Tree Maker...", self.open_family_tree).pack(side="left")
        self._help_button(family, "family_tree").pack(side="left", padx=(3, 0))
        self._link(family, "Last Names...", self.last_names).pack(side="left", padx=(18, 0))
        self._help_button(family, "last_names_tool").pack(side="left", padx=(3, 0))
        self._link(family, "Game Mechanics...", self.game_mechanics).pack(side="left", padx=(18, 0))
        self._help_button(family, "game_mechanics").pack(side="left", padx=(3, 0))
        self._link(family, "Picture Studio...", self.picture_maker).pack(side="left", padx=(18, 0))
        self._help_button(family, "picture_maker").pack(side="left", padx=(3, 0))
        self._link(family, "Game Text...", self.game_text).pack(side="left", padx=(18, 0))
        self._help_button(family, "game_text").pack(side="left", padx=(3, 0))
        self._link(family, "Unicode Font...", self.unicode_font).pack(side="left", padx=(18, 0))
        self._help_button(family, "unicode_font").pack(side="left", padx=(3, 0))
        language = ttk.Frame(box)
        language.grid(row=3, column=0, sticky="w", pady=(6, 0))
        self._link(language, "Translations...", self.translations).pack(side="left")
        self._help_button(language, "translations_tool").pack(side="left", padx=(3, 0))
        # Skin Tones sits beside Translations: with Add Earlier Deaths to Revive's longer name the first row would
        # be wider than the window.
        if not vf2_skin_tones.HELD_FOR_NEXT_RELEASE:    # offered again (owner, 2026-11-30); held for B210
            self._link(language, "Skin Tones...", self.skin_tones).pack(side="left", padx=(18, 0))
            self._help_button(language, "skin_tones_window").pack(side="left", padx=(3, 0))
        # The Virtual Villagers patcher's Custom Island Event Library is a tool of its own on its Tools tab: here at
        # the end of this row, as in the Virtual Families 1 patcher.
        # The window opens it (offline_vf2_patcher_gui.VF2PatcherGUI.custom_event_library): looked up when clicked.
        self._link(language, "Custom Event Library...", lambda: self.custom_event_library()).pack(
            side="left", padx=(18, 0))
        self._help_button(language, "custom_event_library").pack(side="left", padx=(3, 0))
        # The Virtual Villagers patcher's Backups..., Check Saves & Logs... and Repair Saves & Logs..., in its order, on
        # a row of their own (as the Virtual Families 1 patcher's), and its "Check logs automatically" under them.
        checks = ttk.Frame(box)
        checks.grid(row=4, column=0, sticky="w", pady=(6, 0))
        self._link(checks, "Backups...", self.backups).pack(side="left")
        self._help_button(checks, "backups").pack(side="left", padx=(3, 0))
        self._link(checks, "Check Saves & Logs...", self.check_saves_and_logs).pack(side="left", padx=(18, 0))
        self._help_button(checks, "check_logs").pack(side="left", padx=(3, 0))
        self._link(checks, "Repair Saves & Logs...", self.repair_saves_and_logs).pack(side="left", padx=(18, 0))
        self._help_button(checks, "repair_logs").pack(side="left", padx=(3, 0))
        # The Virtual Villagers patcher's Save Folder... (Custom Save Folder, the owner 2026-12-11), on a row of its own
        # (as the Virtual Families 1 patcher's).
        save_folder_row = ttk.Frame(box)
        save_folder_row.grid(row=5, column=0, sticky="w", pady=(6, 0))
        self._link(save_folder_row, "Save Folder...", self.save_folder).pack(side="left")
        self._help_button(save_folder_row, "save_folder").pack(side="left", padx=(3, 0))
        # Write Family Roster... (the Virtual Villagers patcher's Village Population roster, the owner's #40) beside it,
        # as in the Virtual Families 1 patcher: the rows above are full.
        self._link(save_folder_row, "Write Family Roster...", self.write_family_roster).pack(side="left", padx=(18, 0))
        self._help_button(save_folder_row, "family_roster").pack(side="left", padx=(3, 0))
        # The Virtual Villagers patcher's Custom Stuff...: the player's own names.
        self._link(save_folder_row, "Custom Stuff...", self.custom_stuff).pack(side="left", padx=(18, 0))
        self._help_button(save_folder_row, "custom_stuff").pack(side="left", padx=(3, 0))
        # The patcher's files in the save folder under their short names.
        self._link(save_folder_row, f"{MOVE_FILES_TITLE}...", self.move_files).pack(side="left", padx=(18, 0))
        self._help_button(save_folder_row, "move_files").pack(side="left", padx=(3, 0))
        check_logs_row = ttk.Frame(box)
        check_logs_row.grid(row=6, column=0, sticky="w", pady=(4, 0))
        ttk.Checkbutton(check_logs_row, text=CHECK_LOGS_LABEL, variable=self.check_logs_var,
                        command=self._check_logs_changed).pack(side="left")
        self._help_button(check_logs_row, "check_logs_automatically").pack(side="left", padx=(3, 0))

        guide = ttk.LabelFrame(tab, text="How to Use", padding=10)
        guide.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(guide)
        row.pack(anchor="w")
        self._link(row, "How to Use...", self.show_how_to_use_guide).pack(side="left")
        self._help_button(row, "how_to_use").pack(side="left", padx=(3, 0))
        # The save folders found are read again whenever the tab is shown, as the Virtual Villagers patcher's
        # game line is always current.
        self.notebook.bind("<<NotebookTabChanged>>", lambda _event: self._refresh_saves_found(), add="+")
        self._refresh_saves_found()

    def _refresh_saves_found(self) -> None:
        documents = vf2_save_backup.documents_folder()
        folders = vf2_save_backup.find_save_folders(documents) if documents is not None else []
        if documents is None:
            text = "Windows did not report where your Documents folder is, so the save folders cannot be found."
        elif not folders:
            text = (f"No {TOOLS_GAME_TITLE} save folders were found in {documents / 'LDW'}. The game makes its save "
                    "folder the first time it is played.")
        else:
            import vf2_save_folder
            text = "Save folders found: " + ", ".join(vf2_save_folder.folder_label(f, folders) for f in folders)
        self.saves_found_var.set(text)

    # -- Save Folder ---------------------------------------------------------

    def save_folder(self) -> tk.Toplevel:
        """The Save Folder window (vf2_save_folder_window): where a patched copy saves. It opens on the modded copy
        in the Modded output folder, when there is one."""
        import vf2_save_folder_window
        return vf2_save_folder_window.open_save_folder(self.root, modded_copy_exe(self._modded_output_text()),
                                                       remember=self._remember_save_root)

    def _modded_output_text(self) -> str:
        var = getattr(self, "output_dir_var", None)
        with contextlib.suppress(Exception):
            return var.get().strip().strip('"') if var is not None else ""
        return ""

    def _remember_save_root(self, root: Path) -> None:
        """A save root the player picked, kept in the local settings so the save tools look there too."""
        import offline_vf2_patcher_gui
        import vf2_save_folder
        roots = vf2_save_folder.remember_roots([*vf2_save_folder.remembered_roots(), root])
        with contextlib.suppress(OSError, TypeError, ValueError):
            offline_vf2_patcher_gui.save_save_roots([str(r) for r in roots])
        self._refresh_saves_found()

    # -- Family Tree Maker ---------------------------------------------------

    def open_family_tree(self) -> tk.Toplevel | None:
        """The Family Tree Maker (vf2_family_tree_window): choose a save folder and a family, then the editor."""
        import vf2_family_tree_window as tree_window
        saved = load_tree_settings()
        if not hasattr(self, "tree_style"):
            self.tree_style = saved.get("style") or None
        if not hasattr(self, "tree_window"):
            self.tree_window = saved.get("window") or {}
        folders = vf2_save_backup.find_save_folders(vf2_save_backup.documents_folder())
        return tree_window.open_family_tree(self, folders=folders)

    def _save_settings(self) -> None:
        """The Family Tree Maker's look and window, remembered for the next tree (its own settings file)."""
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_tree_settings(getattr(self, "tree_style", None), getattr(self, "tree_window", None))

    # -- Game Mechanics -----------------------------------------------------

    def game_mechanics(self) -> tk.Toplevel:
        """The read-only Game Mechanics window (one at a time: a second click brings it to the front)."""
        existing = getattr(self, "_game_mechanics_window", None)
        if existing is not None:
            with contextlib.suppress(tk.TclError):
                if existing.winfo_exists():
                    existing.deiconify()
                    existing.lift()
                    return existing
        import offline_vf2_patcher_gui   # the window's own module keeps its local settings file
        import vf2_game_mechanics_family

        def find():
            """Refresh: the save folders and their families read again."""
            return vf2_game_mechanics_family.find_families(
                vf2_save_backup.find_save_folders(vf2_save_backup.documents_folder()))

        window = vf2_game_mechanics_window.open_game_mechanics(
            self.root, find(), find=find, exes=offline_vf2_patcher_gui.load_saved_game_mechanics_exes(),
            save_exes=offline_vf2_patcher_gui.save_saved_game_mechanics_exes)
        self._game_mechanics_window = window
        return window

    # -- Picture Studio -----------------------------------------------------

    def picture_maker(self):
        """Picture Studio (vf2_picture_maker): the family in a save, and family members made from parts, drawn as the
        game draws them and saved as clear PNGs. One at a time: a second click brings it to the front. It does not hold
        the patcher, as the Virtual Villagers patcher's Picture Studio does not."""
        import vf2_family_tree_window as tree_window
        import vf2_picture_maker
        folders = vf2_save_backup.find_save_folders(vf2_save_backup.documents_folder())
        return vf2_picture_maker.open_picture_maker(self, folders, tree_window._guess_game_folder(self))

    # -- Game Text ----------------------------------------------------------

    def game_text(self):
        """"Game Text...": Picture Studio, opened on its Text tab (vf2_text_tool: any text drawn in the game's own
        fonts and saved as a clear PNG), as the Virtual Villagers patcher's Game Text... (vv_fun_patcher_gui.py
        _game_text_tool). Returns Picture Studio."""
        maker = self.picture_maker()
        with contextlib.suppress(tk.TclError):
            maker.notebook.select(maker.text_tab.frame)
        return maker

    # -- Unicode Font -------------------------------------------------------

    def unicode_font(self):
        """The font Use Unicode Font draws the game's text with (vf2_unicode_font), written into the modded
        folder's "Virtual Families 2 Patcher Files\\Unicode Font\\Unicode Font.ini". One at a time."""
        import vf2_unicode_font
        folders = []
        for name in ("output_dir_var", "game_dir_var"):
            var = getattr(self, name, None)
            with contextlib.suppress(Exception):
                text = var.get().strip() if var is not None else ""
                if text and text not in folders:
                    folders.append(text)
        return vf2_unicode_font.open_window(self, game_folders=[Path(f) for f in folders], hold=self._hold,
                                            show_help=lambda: self._show_how_to_use("unicode_font"))

    # -- Translations -------------------------------------------------------

    def _known_game_folders(self) -> list[str]:
        """The original game folder and the modded output folder the window knows (the Unicode Font's way)."""
        folders: list[str] = []
        for name in ("output_dir_var", "game_dir_var"):
            var = getattr(self, name, None)
            with contextlib.suppress(Exception):
                text = var.get().strip() if var is not None else ""
                if text and text not in folders:
                    folders.append(text)
        return folders

    def translations(self):
        """The Translations window (vf2_translations_window): the language the game uses (applied at its next start,
        with no new patching), Make a translation, the list, Download from GitHub and Share on GitHub. One at a time."""
        import vf2_translations_window
        return vf2_translations_window.open_window(self, self._known_game_folders(), hold=self._hold)

    def _apply_translation_choice(self) -> None:
        """After a patch: the new modded copy uses the language chosen in the Translations window (the patch cleared
        the folder it keeps its choice in). A failure never stops the patch."""
        with contextlib.suppress(Exception):
            import vf2_translations
            for folder in self._known_game_folders():
                vf2_translations.write_choice_into(Path(folder), "vf2")

    # -- Custom Stuff -------------------------------------------------------

    def custom_stuff(self) -> tk.Toplevel:
        """The Custom Stuff window (vf2_custom_stuff_window): the player's own names. One at a time."""
        import vf2_custom_stuff_window
        existing = getattr(self, "_custom_stuff", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        self._custom_stuff = vf2_custom_stuff_window.open_custom_stuff(self.root, self._known_game_folders)
        return self._custom_stuff

    # -- How to Use ---------------------------------------------------------

    def _show_how_to_use(self, key: str) -> tk.Toplevel:
        """The small "How to use" window for one control."""
        window = self._help_windows.get(key)
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_set()
            return window
        guide = vf2_how_to_use.guide(key)
        window = tk.Toplevel(self.root)
        window.title(f"How to use: {guide.title}")
        window.transient(self.root)
        frame = scrollable_frame(window, padding=16)          # both bars, resizable (the owner, 2026-12-12)
        ttk.Label(frame, text=guide.title, font=("Segoe UI", 11, "bold"), wraplength=480, justify="left").pack(
            anchor="w", pady=(0, 8))
        for line in guide.warning:      # red and bold (the owner's warning on Owner's Defaults)
            tk.Label(frame, text=line, wraplength=480, justify="left", fg=GUIDE_WARNING_COLOUR,
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 6))
        for line in guide.lines:
            ttk.Label(frame, text=line, wraplength=480, justify="left").pack(anchor="w", pady=(0, 6))
        if key in SKIN_TONE_PREVIEW_GUIDES:
            self._skin_tone_preview(frame)
        close = ttk.Button(frame, text="Close", command=window.destroy)
        close.pack(anchor="e", pady=(8, 0))
        window.bind("<Escape>", lambda _event: window.destroy())
        self._center_dialog(window)
        with contextlib.suppress(tk.TclError):
            close.focus_set()
        self._help_windows[key] = window
        return window

    def _skin_tone_preview_folder(self) -> Path | None:
        """The game folder the Skin Tones preview is drawn from: the vanilla game folder chosen in the window."""
        var = getattr(self, "game_dir_var", None)
        text = var.get().strip() if var is not None else ""
        return Path(text) if text else None

    def _skin_tone_preview(self, frame: ttk.Frame) -> ttk.Label:
        """The ten tones on a woman and a man (vf2_skin_art.preview), drawn in the background from the player's own
        game pictures; until then, and when it cannot be drawn, a line says why."""
        shown = ttk.Label(frame, text="Drawing the ten skin tones from your game's pictures...", wraplength=480,
                          justify="left", foreground="#555555")
        shown.pack(anchor="w", pady=(0, 6))
        folder = self._skin_tone_preview_folder()
        if folder is None:
            shown.configure(text="Choose the game folder first: the picture of the ten tones is made from its "
                                 "pictures.")
            return shown
        outcome: dict = {}

        def work() -> None:
            try:
                import vf2_skin_art
                outcome["image"] = vf2_skin_art.preview(folder)
            except Exception as exc:          # shown to the player in words; the guide itself still opens
                outcome["error"] = lp.shown_path(exc) or exc.__class__.__name__

        jobs: list[str] = []                # the pending look, cancelled if the guide closes first

        def done() -> None:
            jobs.clear()
            if thread.is_alive():
                with contextlib.suppress(tk.TclError):
                    jobs.append(shown.after(100, done))
                return
            with contextlib.suppress(tk.TclError):
                if not shown.winfo_exists():
                    return
                if "image" in outcome:
                    photo = outcome["image"].photo(tk, shown, max_side=760)
                    shown.configure(image=photo, text="")
                    shown._vf2_photo = photo        # kept: Tk shows nothing once the picture is collected
                else:
                    shown.configure(text=f"The picture of the ten tones could not be made: {outcome.get('error')}")

        thread = threading.Thread(target=work, name="skin-tone-preview", daemon=True)
        thread.start()
        shown._vf2_thread = thread

        def closed(_event=None) -> None:    # an after() left on a closed window is a Tcl background error
            while jobs:
                with contextlib.suppress(tk.TclError):
                    shown.after_cancel(jobs.pop())
        jobs.append(shown.after(100, done))
        shown.bind("<Destroy>", closed, add="+")
        return shown

    def show_how_to_use_guide(self) -> tk.Toplevel:
        """The full guide: a list of every topic and the page of the one chosen."""
        existing = self._help_windows.get("*guide")
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            return existing
        window = tk.Toplevel(self.root)
        window.title("How to Use")
        window.transient(self.root)
        window.geometry("820x520")
        # The window's page, both bars always shown (the owner, 2026-12-12); the list and the page in it have theirs.
        body = window_page(window)
        scroll_both.always_resizable(window)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        keys = [key for key in vf2_how_to_use.keys()
                if not (key in SKIN_TONE_GUIDES and vf2_skin_tones.HELD_FOR_NEXT_RELEASE)]
        topics_box, topics = scrolled_listbox(body, width=30, exportselection=False)
        topics_box.grid(row=0, column=0, sticky="ns", padx=(12, 6), pady=12)
        last_section = None
        index_of: dict[int, str] = {}
        for key in keys:
            sect = vf2_how_to_use.section(key)
            if sect != last_section:
                last_section = sect
                topics.insert("end", f"-- {sect} --")
                topics.itemconfigure("end", foreground="#555555")
            topics.insert("end", "  " + vf2_how_to_use.control_title(key))
            index_of[topics.size() - 1] = key
        page_box, page = scroll_both.scrolled(body, tk.Text, wrap="word", state="disabled", padx=10, pady=8,
                                              font=("Segoe UI", 10), width=60, height=20)   # as VF1
        page_box.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        page.tag_configure("title", font=("Segoe UI", 12, "bold"), spacing3=8)
        page.tag_configure("line", spacing3=8)
        page.tag_configure("warning", spacing3=8, foreground=GUIDE_WARNING_COLOUR, font=("Segoe UI", 10, "bold"))

        def show(key: str) -> None:
            guide = vf2_how_to_use.guide(key)
            page.configure(state="normal")
            page.delete("1.0", "end")
            page.insert("end", guide.title + "\n", "title")
            for line in guide.warning:
                page.insert("end", line + "\n", "warning")
            for line in guide.lines:
                page.insert("end", line + "\n", "line")
            page.configure(state="disabled")

        def picked(_event=None) -> None:
            chosen = topics.curselection()
            if chosen and chosen[0] in index_of:
                show(index_of[chosen[0]])

        topics.bind("<<ListboxSelect>>", picked)
        first = min(index_of)
        topics.selection_set(first)
        show(index_of[first])
        ttk.Button(body, text="Close", command=window.destroy).grid(row=1, column=0, columnspan=2, sticky="e", padx=12, pady=(0, 12))
        window.bind("<Escape>", lambda _event: window.destroy())
        self._help_windows["*guide"] = window
        window._vf2_topics = topics
        window._vf2_page = page
        return window

    # -- Move Files to Save Folders -----------------------------------------

    def _installed_copies(self) -> list[Path]:
        """The patched games the patcher knows: the output and game folders, and those beside them."""
        import vf2_short_names
        return vf2_short_names.installed_copies(str(v.get()).strip().strip('"') for v in (
            self.output_dir_var, self.game_dir_var, self.output_parent_dir_var))

    def move_files(self) -> tk.Toplevel | None:
        """Move Files to Save Folders: pick save folders, then move the patcher's files in each to their short names
        (vf2_short_names.move)."""
        title = MOVE_FILES_TITLE
        folders = self._tool_save_folders(title)
        if folders is None:
            return None
        if not folders:
            messagebox.showinfo(
                title,
                f"No {TOOLS_GAME_TITLE} save folders were found in your Documents\\LDW folder.\n\n"
                "The game makes its save folder the first time it is played.",
            )
            return None
        dialog, frame = self._scrolling_dialog(title)
        ttk.Label(frame, text="Choose the save folders:",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                "Moves the patcher's own files in each save folder to short names (Patcher\\Save <N>), so their paths "
                "are never too long for Windows. The game's own files and your backups are not touched. Quit the game "
                "first. The save folder is backed up first, and every file is checked before the old one goes. "
                "Patching a game does this by itself."
            ),
            wraplength=WRAP, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            var = tk.BooleanVar(value=vf2_save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=folder.name, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo(title, "Tick at least one save folder.", parent=dialog)
                return
            dialog.destroy()
            self._run_move_files(chosen)

        ttk.Button(buttons, text="Move Files", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_choices = choices  # type: ignore[attr-defined]
        dialog._vf2_start = start  # type: ignore[attr-defined]
        self._hold(dialog)
        return dialog

    def _move_files_in(self, folder: Path, copies: list[Path], patching: bool = False) -> tuple[str, bool]:
        """(What happened in one save folder, as the windows say it; whether it went well); the Run Log lists it."""
        import vf2_short_names
        run = vf2_short_names.when_patching if patching else vf2_short_names.move
        try:
            result = self._run_with_wait("Moving the patcher's files to their short names…",
                                         lambda: run(folder, copies))
        except (vf2_short_names.MoveError, OSError, ValueError) as exc:
            text = f"Not moved: {lp.shown_path(exc)}"
            self._append_log(f"Move Files to Save Folders: {folder}: {text}\n")
            return text, False
        for line in result.log_lines():
            self._append_log(line + "\n")
        if result.moved:
            text = (f"{len(result.moved)} file(s) moved to short names. The backup from before: "
                    f"{result.backup.name}.")
        else:
            text = "Every file has its short name already."
        if result.links:
            text += (f" {len(result.links)} file(s) stay where they are: their short place is behind a link (the Run Log "
                     "lists them).")
        return text, True

    def _run_move_files(self, folders: list[Path]) -> list[tuple[Path, str, bool]]:
        """Move the chosen save folders' files, then say what happened in each."""
        copies = self._installed_copies()
        outcomes = [(folder, *self._move_files_in(folder, copies)) for folder in folders]
        done = sum(good for _folder, _text, good in outcomes)
        self.status_var.set(f"{MOVE_FILES_TITLE}: {done} save folder(s) done.")
        dialog, frame = self._scrolling_dialog(MOVE_FILES_TITLE)
        for folder, text, good in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            ttk.Label(frame, text=text, wraplength=WRAP, justify="left",
                      **({} if good else {"foreground": "#a01010"})).pack(anchor="w", padx=(14, 0))
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_outcomes = outcomes  # type: ignore[attr-defined]
        self._hold(dialog)
        return outcomes

    def _move_files_after_patch(self, summary: dict[str, object]) -> None:
        """The game just patched: its save folder's files get their short names, and the finished window says so."""
        folder = str(summary.get("modded_save_dir", ""))
        if folder and Path(folder).parent.parent.is_dir():
            text, _good = self._move_files_in(Path(folder), self._installed_copies(), patching=True)
            summary["save_files_note"] = text

    # -- Back Up Saves ------------------------------------------------------

    def _tool_save_folders(self, title: str) -> list[Path] | None:
        """Every Virtual Families 2 save folder, or None (after telling the player) if Documents is unknown."""
        documents = vf2_save_backup.documents_folder()
        if documents is None:
            messagebox.showerror(
                title,
                "Windows did not report where your Documents folder is, so the save folders cannot be found.",
            )
            return None
        return vf2_save_backup.find_save_folders(documents)

    def back_up_saves(self) -> tk.Toplevel | None:
        """Let the player pick save folders, then pause each game that is running and copy."""
        folders = self._tool_save_folders("Back Up Saves")
        if folders is None:
            return None
        if not folders:
            messagebox.showinfo(
                "Back Up Saves",
                f"No {TOOLS_GAME_TITLE} save folders were found in your Documents\\LDW folder.\n\n"
                "The game makes its save folder the first time it is played.",
            )
            return None
        return self._show_backup_chooser(folders)

    def _show_backup_chooser(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Back Up Saves")
        ttk.Label(frame, text="Choose the save folders to back up:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                "Each folder is copied into a new dated folder inside it: <save folder>\\Backups\\<date and "
                "time>, with the patcher's own files for each save "
                f"({vf2_save_layout.SHORT}). If the game is "
                "running it is paused for the copy and then resumes by itself. This game saves when you quit normally "
                "and by itself every 2 minutes while running, so a backup made while the game is running holds your "
                "families as of its last save; quit the game normally first to be sure the latest state is backed up. "
                "Game speed is set to Paused in the backup's family saves (your own saves are unchanged), so a restored "
                "backup opens paused and never catches up on the time since it was made."
            ),
            wraplength=WRAP, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        ttk.Label(frame, text=TOOLS_GAME_TITLE).pack(anchor="w", pady=(6, 0))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            label = folder.name
            if vf2_save_backup.running_game_count(folder):
                label += "   (running: will be paused for the copy)"
            var = tk.BooleanVar(value=vf2_save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo("Back Up Saves", "Tick at least one save folder.", parent=dialog)
                return
            dialog.destroy()
            self._run_backups(chosen)

        ttk.Button(buttons, text="Back Up Selected", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_choices = choices
        dialog._vf2_start = start
        self._hold(dialog)
        return dialog

    def _run_backups(self, folders: list[Path]) -> list:
        def work():
            outcomes = []
            for folder in folders:
                try:
                    outcomes.append((folder, vf2_save_backup.back_up_save_folder(folder), None))
                except (vf2_save_backup.BackupError, OSError) as exc:
                    outcomes.append((folder, None, lp.shown_path(exc)))
            return outcomes

        outcomes = self._run_with_wait("Backing up saves…\n\nA running game is paused for the copy.", work)
        made = sum(1 for _folder, result, _error in outcomes if result is not None)
        self.status_var.set(f"Back Up Saves: {made} of {len(outcomes)} save folder(s) backed up.")
        self._show_backup_results(outcomes)
        return outcomes

    def _show_backup_results(self, outcomes) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Back Up Saves")
        for folder, result, error in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            if result is None:
                ttk.Label(frame, text=f"NOT backed up: {error}", wraplength=WRAP, justify="left", foreground="#a01010").pack(
                    anchor="w", padx=(14, 0)
                )
                continue
            lines = [
                f"Backed up {result.file_count} file(s), {vf2_save_backup.describe_size(result.total_bytes)}; every copy "
                "was checked against the original (size and SHA-256).",
                f"Backup folder: {result.backup_folder}",
            ]
            if result.paused_slots:
                lines.append("Game speed set to Paused in the backup's " + ", ".join(result.paused_slots)
                             + " (your own saves are unchanged), so a restored backup opens paused and never "
                             "catches up on the time since it was made.")
            for name, why in result.not_paused:
                lines.append(f"Not set to Paused in the backup: {name} -- {why}. That copy is exactly as your "
                             "save is.")
            if result.paused:
                lines.append(
                    "The game was running: it was paused for the copy and has resumed. The backup holds your families "
                    "as of the game's last save (it saves by itself every 2 minutes, and when you quit normally)."
                )
            else:
                lines.append("The game was not running.")
            ttk.Label(frame, text="\n".join(lines), wraplength=WRAP, justify="left").pack(anchor="w", padx=(14, 0))
            if result.resume_problems:
                ttk.Label(
                    frame,
                    text=(
                        "The backup is complete, but the game could not be resumed: "
                        + "; ".join(result.resume_problems)
                        + ". If it stays frozen, close it from Task Manager; the backup above is safe."
                    ),
                    wraplength=WRAP, justify="left", foreground="#a01010",
                ).pack(anchor="w", padx=(14, 0))
            self._link(
                frame, "Open Backup Folder", lambda path=result.backup_folder: self._open_folder(path)
            ).pack(anchor="w", padx=(14, 0), pady=(2, 0))
            # Details...: what each family save in this backup holds (vf2_backup_details_window; read-only).
            self._link(
                frame, "Details...",
                lambda f=folder, path=result.backup_folder: self._backup_details(dialog, f, path),
            ).pack(anchor="w", padx=(14, 0), pady=(2, 0))
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _backup_details(self, parent: tk.Toplevel, folder: Path, backup: Path) -> tk.Toplevel | None:
        """The Backups window (Details...) at ``backup`` in ``folder``: what each family save in it holds."""
        import vf2_backup_details_window
        documents = vf2_save_backup.documents_folder()
        folders = vf2_save_backup.find_save_folders(documents) if documents is not None else []
        return vf2_backup_details_window.show_backup_details(parent, folders, folder, backup)

    def backups(self) -> tk.Toplevel | None:
        """Backups... (the Tools tab; the Virtual Villagers patcher's Backups... button,
        vv_backup_details_window.show_backup_details(app, None)): every backup of the save folders found, at the first
        folder and its newest backup.  Read-only."""
        import vf2_backup_details_window
        documents = vf2_save_backup.documents_folder()
        folders = vf2_save_backup.find_save_folders(documents) if documents is not None else []
        return vf2_backup_details_window.show_backup_details(self.root, folders)

    def _open_folder(self, path: Path) -> None:
        """Open a folder (a file's own folder) in Explorer, or say it is not there."""
        target = Path(path).expanduser()
        if lp.long_path(target).is_file():
            target = target.parent
        if not lp.long_path(target).is_dir():
            self.status_var.set(f"Folder not found: {target}")
            messagebox.showerror("Cannot open folder", self.status_var.get())
            return
        try:
            subprocess.Popen(["explorer", str(target)])
        except Exception as exc:
            messagebox.showerror(TOOLS_TITLE, f"Could not open:\n{target}\n\n{exc}")

    # -- Restore Saves ------------------------------------------------------

    def restore_saves(self) -> tk.Toplevel | None:
        """List the backups of every save folder so the player can restore or delete one."""
        folders = self._tool_save_folders("Restore Saves")
        if folders is None:
            return None
        if not any(vf2_save_backup.list_backups(folder) for folder in folders):
            messagebox.showinfo(
                "Restore Saves", f"There are no backups of {TOOLS_GAME_TITLE} yet.\n\nUse Back Up Saves to make one."
            )
            return None
        return self._show_restore_window(folders)

    @staticmethod
    def _backup_families(info) -> dict[int, str]:
        """Each slot the backup holds, with the family's name in the backup's own save (a long one in its Long Paths
        folder, vf2_save_backup.long_places)."""
        names = {slot.slot: slot.name for slot in vf2_rename_family.read_slots(
            Path(info.path), vf2_save_backup.long_places(Path(info.path)))}
        return {slot: vf2_rename_family.shown(names.get(slot)) for slot in info.slots}

    def _show_restore_window(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Restore Saves")
        ttk.Label(frame, text="Choose a backup to restore:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                "Newest first. The game must be closed: quit it from its own menu before restoring. Your saves as they "
                "are now are backed up first, as \"<date> Before Restore\", so a restore can be undone."
            ),
            wraplength=700, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        backups_box, listbox = scrolled_listbox(frame, width=110, height=12, exportselection=False)
        backups_box.pack(fill="both", expand=True)
        details = ttk.Label(frame, text="", wraplength=700, justify="left")
        details.pack(anchor="w", pady=(6, 0))
        scope = tk.StringVar(value="whole")
        slot_choice = tk.StringVar()
        options = ttk.Frame(frame)
        options.pack(anchor="w", pady=(8, 0))
        ttk.Radiobutton(options, text="The whole save folder", value="whole", variable=scope).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(options, text="One save slot only:", value="slot", variable=scope).grid(row=1, column=0, sticky="w")
        slots = ttk.Combobox(options, textvariable=slot_choice, state="readonly", width=50)
        slots.grid(row=1, column=1, sticky="w", padx=(8, 0))
        entries: list[tuple[Path, vf2_save_backup.BackupInfo, dict[int, str]]] = []

        def describe(folder: Path, info, families: dict[int, str]) -> str:
            held = ", ".join(f"Save {slot}: {name}" for slot, name in families.items()) or "no family saves"
            variant = folder.name.removeprefix(TOOLS_GAME_TITLE + " - ")
            return (
                f"{info.label}   [{variant}]   {held}   "
                f"{info.file_count} files, {vf2_save_backup.describe_size(info.size)}"
            )

        def refresh() -> None:
            entries.clear()
            listbox.delete(0, "end")
            listed = [(folder, info) for folder in folders for info in vf2_save_backup.list_backups(folder)]
            listed.sort(key=lambda item: item[1].when, reverse=True)
            for folder, info in listed:
                families = self._backup_families(info)
                entries.append((folder, info, families))
                listbox.insert("end", describe(folder, info, families))
            if entries:
                listbox.selection_set(0)
            selected()

        def current():
            chosen = listbox.curselection()
            return entries[chosen[0]] if chosen else None

        def selected(_event=None) -> None:
            item = current()
            if item is None:
                details.configure(text="")
                slots.configure(values=[])
                slot_choice.set("")
                return
            _folder, info, families = item
            details.configure(text=f"Backup folder: {info.path}")
            values = [f"Save {slot}: {name}" for slot, name in families.items()]
            slots.configure(values=values)
            slot_choice.set(values[0] if values else "")

        def chosen_slot():
            """None = the whole folder; False = a slot was asked for but the backup holds none."""
            if scope.get() != "slot":
                return None
            text = slot_choice.get()
            if not text.startswith("Save "):
                return False
            return int(text.split(":", 1)[0].removeprefix("Save "))

        def restore() -> None:
            item = current()
            if item is None:
                return
            slot = chosen_slot()
            if slot is False:
                messagebox.showinfo("Restore Saves", "This backup holds no family save to choose.", parent=dialog)
                return
            self._run_restore(dialog, item[0], item[1], slot)
            # The "Please wait" window held the patcher and let it go on closing; hold it again, so the main
            # window stays inert behind this one, as it was before the restore.
            if dialog.winfo_exists():
                with contextlib.suppress(tk.TclError):
                    dialog.grab_set()
                refresh()

        def delete() -> None:
            item = current()
            if item is None:
                return
            folder, info, families = item
            if not messagebox.askyesno(
                "Delete Backup",
                f"Delete this backup permanently?\n\n{describe(folder, info, families)}\n\n{info.path}\n\n"
                "Your current saves are not affected.",
                parent=dialog,
            ):
                return
            try:
                vf2_save_backup.delete_backup(folder, info.path)
            except (vf2_save_backup.BackupError, OSError) as exc:
                messagebox.showerror("Delete Backup", lp.shown_path(exc), parent=dialog)
            refresh()

        listbox.bind("<<ListboxSelect>>", selected)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Restore...", command=restore).pack(side="left")
        ttk.Button(buttons, text="Delete Backup...", command=delete).pack(side="left", padx=(8, 0))
        # Details...: what each family save in the chosen backup holds (vf2_backup_details_window; read-only).
        def show_details() -> None:
            item = current()
            if item is not None:
                import vf2_backup_details_window
                vf2_backup_details_window.show_backup_details(dialog, folders, item[0], item[1].path)

        ttk.Button(buttons, text="Details...", command=show_details).pack(side="left", padx=(8, 0))
        dialog._vf2_details = show_details
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        refresh()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_listbox = listbox
        dialog._vf2_entries = entries
        dialog._vf2_scope = scope
        dialog._vf2_slot_choice = slot_choice
        dialog._vf2_restore = restore
        self._hold(dialog)
        return dialog

    def _run_restore(self, parent, folder: Path, info, slot) -> bool:
        """Show exactly what will change, ask, then restore with the game closed.  True when it was restored."""
        if vf2_save_backup.running_game_count(folder):
            messagebox.showerror(
                "Restore Saves",
                f"{vf2_save_backup.running_game_names(folder, None)} is running.\n\nQuit the game from its own menu first, then "
                "restore: a running game writes its families over the restored save the next time it saves (by itself "
                "every 2 minutes, or when it quits). Nothing was changed.",
                parent=parent,
            )
            return False
        try:
            # Hashes both copies of every file, which can take a while: off the main thread, behind the wait.
            plan = self._run_with_wait(
                "Checking the backup…", lambda: vf2_save_backup.plan_restore(folder, info.path, slot)
            )
        except (vf2_save_backup.BackupError, OSError) as exc:
            messagebox.showerror("Restore Saves", lp.shown_path(exc), parent=parent)
            return False
        if plan.changes == 0:
            messagebox.showinfo(
                "Restore Saves", "Your saves already match this backup; there is nothing to restore.", parent=parent
            )
            return False
        what = "the whole save folder" if slot is None else f"Save {slot} only"
        lines = (
            [f"Replace: {path}" for path in plan.replace]
            + [f"Add: {path}" for path in plan.add]
            + [f"Remove: {path}" for path in plan.remove]
        )
        shown = "\n".join(lines[:20])
        if len(lines) > 20:
            shown += f"\n... and {len(lines) - 20} more"
        if not messagebox.askyesno(
            "Restore Saves",
            f"Restore {what} of {folder.name} from the backup of {info.label}?\n\n"
            f"{len(plan.replace)} file(s) will be replaced, {len(plan.add)} added and {len(plan.remove)} removed:\n\n"
            f"{shown}\n\nYour saves as they are now are backed up first, so this can be undone.",
            parent=parent,
        ):
            return False
        try:
            result = self._run_with_wait(
                "Restoring saves…", lambda: vf2_save_backup.restore_backup(folder, info.path, slot)
            )
        except (vf2_save_backup.BackupError, OSError) as exc:
            self.status_var.set("Restore Saves: the restore did not complete.")
            messagebox.showerror("Restore Saves", lp.shown_path(exc), parent=parent)
            return False
        undo = (
            f"\n\nYour saves from before the restore are in:\n{result.before_restore.backup_folder}"
            if result.before_restore
            else ""
        )
        self.status_var.set(f"Restore Saves: {folder.name} restored from {info.label}.")
        self._log_history_links("Restore Saves", folder, vf2_save_backup.restored_slots(result.plan))
        messagebox.showinfo(
            "Restore Saves",
            f"Restored {what} from the backup of {info.label}: every file was checked against the backup.{undo}",
            parent=parent,
        )
        return True

    # -- Copy Player Slot ---------------------------------------------------

    def copy_player_slot(self) -> tk.Toplevel | None:
        """Pick a save folder, a family and an empty slot, then type the copy's name (laid out as Rename Family).

        The lists are read from the saves and are only for choosing; every refusal comes from vf2_copy_slot. The
        copy asks first (Cancel is the default) and runs off the main thread."""
        folders = self._tool_save_folders("Copy Player Slot")
        if folders is None:
            return None
        folders = [folder for folder in folders
                   if any(s.problem is None for s in vf2_copy_slot.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Copy Player Slot",
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.",
            )
            return None
        return self._show_copy_dialog(folders)

    def _confirm_copy(self, parent: tk.Toplevel, text: str, title: str = "Copy Player Slot") -> bool:
        """The copy's Yes/No prompt (and Move's and Delete's, with their ``title``). True only on "Yes"; "No" is the
        default (focused; Return and Escape answer No), as the Virtual Villagers patcher's Move Files to Save Folders
        confirmation."""
        window = tk.Toplevel(parent)
        window.title(title)
        window.transient(parent)
        frame = scrollable_frame(window, padding=16)          # both bars, resizable (the owner, 2026-12-12)
        ttk.Label(frame, text=text, wraplength=560, justify="left").pack(anchor="w")
        outcome = {"yes": False}

        def yes() -> None:
            outcome["yes"] = True
            window.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(14, 0))
        ttk.Button(buttons, text="Yes", command=yes).pack(side="left")
        no = ttk.Button(buttons, text="No", command=window.destroy, default="active")
        no.pack(side="left", padx=(8, 0))
        window.bind("<Return>", lambda _event: window.destroy())
        window.bind("<Escape>", lambda _event: window.destroy())
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        parent._vf2_confirm = window                 # the tests answer it
        self._hold(window, focus=no)
        parent.wait_window(window)
        if parent.winfo_exists():                    # hold the copy dialog again, as it was before the prompt
            with contextlib.suppress(tk.TclError):
                parent.grab_set()
        return outcome["yes"]

    def _confirm_preview(self, parent: tk.Toplevel, title: str, message: str, lines: list[str],
                         question: str = "Move it?") -> bool:
        """Move's and Delete's Yes / No under a scrolled list of every change (the Virtual Villagers patcher's
        ask_preview). True only on "Yes"; "No" is the default (focused; Return, Escape and closing answer No)."""
        window = tk.Toplevel(parent)
        window.title(title)
        window.transient(parent)
        # The window's page, both bars always shown (the owner, 2026-12-12); the list in it has its own.
        frame = window_page(window, padding=16)
        ttk.Label(frame, text=message, wraplength=640, justify="left").pack(anchor="w")
        box, listing = scroll_both.scrolled(frame, tk.Text, width=96, height=16, wrap="none", font="TkDefaultFont")
        box.pack(fill="both", expand=True, pady=(8, 0))
        listing.insert("1.0", "\n".join(lines))
        listing.configure(state="disabled")
        ttk.Label(frame, text=question).pack(anchor="w", pady=(8, 0))
        outcome = {"yes": False}

        def yes() -> None:
            outcome["yes"] = True
            window.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(12, 0))
        ttk.Button(buttons, text="Yes", command=yes).pack(side="left")
        no = ttk.Button(buttons, text="No", command=window.destroy, default="active")
        no.pack(side="left", padx=(8, 0))
        for key in ("<Return>", "<KP_Enter>", "<Escape>"):
            window.bind(key, lambda _event: window.destroy())
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        window._vf2_listing = listing
        parent._vf2_confirm = window                 # the tests answer it
        open_page_window(window, frame)
        self._hold(window, focus=no)
        parent.wait_window(window)
        if parent.winfo_exists():
            with contextlib.suppress(tk.TclError):
                parent.grab_set()
        return outcome["yes"]

    def _show_copy_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Copy Player Slot")
        ttk.Label(
            frame,
            text=(
                "Copies a family into another save slot of the same save folder, under a new name, with everything the "
                "patcher keeps for it: the game's previous save, Up to 28 Children, the outfit pictures, the Revive snapshots, the skin tones, the Family "
                "History log and the Family Tree Maker's tree file. The game must be closed. The save folder is backed "
                "up first, into <save folder>\\Backups\\<date and time> Before Copy. A slot with no save is "
                "empty, whatever the game's player list says. A slot that holds a family is replaced only after you "
                "answer Yes to a warning that names it; its files are moved into <save folder>\\Backups\\<date "
                "and time> Replaced Save <N>, never deleted. A time skip under way is not copied: it "
                "goes on in its own slot, so it is never lived or paid for twice, and the message after the copy says "
                "so. Move and Delete take it with the slot.\n\n"
                "Move instead takes the family itself, keeping its name, to the other slot with everything tied to its "
                "slot -- its save and the game's previous save, Up to 28 Children, the outfit pictures, the Revive snapshots, the skin tones, the Names file, "
                "the Family History log and the Family Tree files -- and leaves its slot empty. You see every file "
                "before saying Yes; the folder is backed up first (Before Move), and the files the target slot held "
                "are kept in Backups\\<date and time> Replaced Save <N>.\n\n"
                "Delete sends every file of a slot -- its save, sidecars, Names file, Family History log, Family Tree "
                "files and its files inside every backup -- to the Recycle Bin, where it can be put back. Pictures "
                "stay. You see every file and are asked twice."
            ),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        target_var = tk.StringVar()
        name_var = tk.StringVar()
        counter_var = tk.StringVar()
        problem_var = tk.StringVar()
        mode_var = tk.StringVar(value="copy")
        state: dict = {"slots": [], "targets": [], "delete_slots": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Do:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        modes = ttk.Frame(frame)
        modes.grid(row=2, column=1, columnspan=2, sticky="w", pady=(4, 2))
        ttk.Radiobutton(modes, text="Copy (a second family, under a new name)", value="copy",
                        variable=mode_var).pack(anchor="w")
        ttk.Radiobutton(modes, text="Move (the same family and all its files; its slot is left empty)", value="move",
                        variable=mode_var).pack(anchor="w")
        ttk.Radiobutton(modes, text="Delete (every file of the slot to the Recycle Bin; pictures stay)",
                        value="delete", variable=mode_var).pack(anchor="w")
        from_label = ttk.Label(frame, text="Family to copy:")
        from_label.grid(row=3, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=3, column=1, columnspan=2, sticky="we", pady=(4, 2))
        to_label = ttk.Label(frame, text="Into slot:")
        to_label.grid(row=4, column=0, sticky="w", pady=(8, 0))
        target_box = ttk.Combobox(frame, textvariable=target_var, state="readonly", width=30)
        target_box.grid(row=4, column=1, sticky="w", pady=(8, 0))
        ttk.Label(frame, text="New name:").grid(row=5, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=5, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=5, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        note_var = tk.StringVar()           # a name the save keeps as a short form: allowed, and what the game shows
        ttk.Label(frame, textvariable=note_var, wraplength=560, justify="left").grid(
            row=7, column=0, columnspan=3, sticky="w")
        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, columnspan=3, sticky="w", pady=(12, 0))
        copy_button = ttk.Button(buttons, text="Copy")
        copy_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf2_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def mode() -> str:
            return mode_var.get()

        def chosen_slot():
            picked = slot_list.curselection()
            if mode() == "delete":       # Delete's own list: every slot with any file (vf2_delete_slot.deletable_slots)
                return state["delete_slots"][picked[0]][0] if picked else None
            return state["slots"][picked[0]] if picked else None

        def chosen_target() -> int | None:
            index = target_box.current()
            return state["targets"][index] if 0 <= index < len(state["targets"]) else None

        def check(*_args) -> None:
            verb = mode()
            name = name_var.get()
            shown, too_long = vf2_rename_family.name_counter(name)
            from_label.configure(text={"copy": "Family to copy:", "move": "Family to move:",
                                       "delete": "Slot to delete:"}[verb])
            to_label.configure(text="" if verb == "delete" else "Into slot:")
            target_box.configure(state="disabled" if verb == "delete" else "readonly")
            name_entry.configure(state="normal" if verb == "copy" else "disabled")
            counter_var.set(shown if verb == "copy" else "(the family keeps its name)" if verb == "move" else "")
            counter.configure(foreground="#a01010" if too_long and verb == "copy" else "")
            copy_button.configure(text="Copy" if verb == "copy" else verb.capitalize() + "...")
            info = chosen_slot()
            where = folder()
            reconcile_view.show(dialog, reconcile_var, where, reconcile_view.slot_of(where, info), export=False)
            problem = None
            if where is None:
                problem = "No save folder was found for this game."
            elif verb == "delete":
                if info is None:
                    problem = ("No slot of this save folder has any file to delete." if not state["delete_slots"]
                               else "Choose a slot.")
            elif info is None:
                problem = "Choose a family."
            elif info.problem:
                problem = info.problem
            elif chosen_target() is None:
                problem = f"Choose a slot to {verb} into."
            elif chosen_target() == info.slot:
                problem = "Choose a slot other than the family's own."
            elif name and verb == "copy":
                problem = vf2_rename_family.name_problem(name)
            problem_var.set(problem or "")
            note_var.set(vf2_rename_family.long_name_note(name) if problem is None and verb == "copy" else "")
            copy_button.configure(state="normal" if problem is None and (bool(name) or verb != "copy") else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"], state["targets"], state["delete_slots"] = [], [], []
            where = folder()
            if where is not None:
                state["slots"] = vf2_copy_slot.read_slots(where)
                if mode() == "delete":
                    state["delete_slots"] = vf2_delete_slot.deletable_slots(where)
                    for _slot, label in state["delete_slots"]:
                        slot_list.insert("end", label)
                    first = 0 if state["delete_slots"] else None
                else:
                    for info in state["slots"]:
                        slot_list.insert("end", info.label)
                    first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
                # Every slot: an empty one (no save, whatever the player list says) or, after a warning, a family's.
                state["targets"] = [info.slot for info in state["slots"]
                                    if vf2_copy_slot.target_problem(where, info.slot, replace=True) is None]
            labels = [f"Save {info.slot} (empty)" if not info.used else
                      f"Save {info.slot}: {info.label.split(': ', 1)[-1]} (replace)"
                      for slot in state["targets"] for info in state["slots"] if info.slot == slot]
            target_box.configure(values=labels)
            empty = [k for k, slot in enumerate(state["targets"])
                     if vf2_copy_slot.slot_is_empty(where, slot)] if where is not None else []
            if state["targets"]:
                target_box.current(empty[0] if empty else 0)
            else:
                target_var.set("")
            check()

        def ask(parent, title, text) -> bool:
            return self._confirm_copy(parent, text, title)

        def start_move(info, where: Path, target: int) -> None:
            title = vf2_move_slot.TITLE
            try:
                result = vf2_move_slot.confirm_and_move(
                    ask, self._confirm_preview,
                    lambda work: self._run_with_wait("Moving the family\u2026\n\nThe save folder is backed up first.",
                                                     work),
                    where, info.slot, target, parent=dialog)
            except (vf2_copy_slot.CopyError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Move Player Slot: nothing was moved.")
                messagebox.showerror(title, lp.shown_path(exc), parent=dialog)
                load_slots()
                return
            if result is None:
                self.status_var.set("Move Player Slot: nothing was moved.")
                return
            self.status_var.set(f"Move Player Slot: {result.name} moved from Save {result.source} to Save "
                                f"{result.target}.")
            self._log_links(title, result.links)
            if result.recycled:
                self._append_log(f"Move Player Slot: Save {result.source}'s old reconciliation report "
                                 f"({len(result.recycled)} file(s) in Logs\\Reconciliation) was sent to the Recycle "
                                 f"Bin, not moved; Save {result.target}'s is written again the next time a family "
                                 f"window shows it.\n")
            if result.not_recycled:
                self._append_log(f"Move Player Slot: Save {result.source}'s old reconciliation report could not "
                                 f"be sent to the Recycle Bin ({result.recycle_problem}); it is still here:\n"
                                 + "".join(f"  {lp.shown_path(p)}\n" for p in result.not_recycled))
            aside = (f"\n\nThe {len(result.removed)} file(s) Save {result.target} held before are kept in "
                     f"{result.set_aside}." if result.set_aside else "")
            messagebox.showinfo(
                title,
                f"\"{result.name}\" was moved from Save {result.source} to Save {result.target} ({where.name}), with "
                f"{len(result.moved)} file(s); {len(result.updated)} of them now name Save {result.target} inside. "
                f"Save {result.source} is empty. Every file was read back.{aside}\n\n"
                f"Backup: {result.backup.backup_folder}", parent=dialog)
            load_slots()

        def start_delete(slot: int, where: Path) -> None:
            title = vf2_delete_slot.TITLE
            try:
                result = vf2_delete_slot.confirm_and_delete(
                    ask, self._confirm_preview,
                    lambda work: self._run_with_wait("Sending the slot's files to the Recycle Bin\u2026", work),
                    where, slot, parent=dialog)
            except (vf2_copy_slot.CopyError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Delete Player Slot: nothing was deleted.")
                messagebox.showerror(title, lp.shown_path(exc), parent=dialog)
                load_slots()
                return
            if result is None:
                self.status_var.set("Delete Player Slot: nothing was deleted.")
                return
            self._log_links(title, result.links)
            notes = ("\n\n" + "\n".join(result.notes)) if result.notes else ""
            kept = f" {len(result.pictures)} picture(s) were kept." if result.pictures else ""
            if result.problem is None:
                self.status_var.set(f"Delete Player Slot: Save {result.slot} sent to the Recycle Bin.")
                messagebox.showinfo(
                    title,
                    f"Save {result.slot} ({result.name or 'a family the game cannot load'}) was deleted: "
                    f"{len(result.recycled)} file(s), from this save folder and {result.backups_touched} backup(s), "
                    f"are in the Recycle Bin, where they can be put back.{kept}{notes}", parent=dialog)
            else:
                self.status_var.set(f"Delete Player Slot: Save {result.slot} was only partly deleted.")
                # Every file still here in the Run Log too, by its full path (the message names the first 25).
                self._append_log(vf2_delete_slot.run_log_text(result))
                messagebox.showerror(
                    title,
                    f"{result.problem} {len(result.recycled)} file(s) are in the Recycle Bin; "
                    f"{len(result.not_recycled)} are still here:\n\n{vf2_delete_slot.left_text(result)}{notes}",
                    parent=dialog)
            load_slots()

        def start() -> None:
            info = chosen_slot()
            where = folder()
            target = chosen_target()
            check()
            if info is None or where is None or problem_var.get():
                return
            if mode() == "delete":
                start_delete(info, where)
                return
            if target is None:
                return
            if mode() == "move":
                start_move(info, where, target)
                return
            new_name = name_var.get()
            when = datetime.now()
            replace = not vf2_copy_slot.slot_is_empty(where, target)
            if not self._confirm_copy(dialog, vf2_copy_slot.confirmation_text(where, info.slot, info.name, target,
                                                                              new_name, when)):
                return
            try:
                result = self._run_with_wait(
                    "Copying the family…\n\nThe save folder is backed up first.",
                    lambda: vf2_copy_slot.copy_slot(where, info.slot, target, new_name, now=when, replace=replace),
                )
            except (vf2_copy_slot.CopyError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Copy Player Slot: nothing was copied.")
                messagebox.showerror("Copy Player Slot", lp.shown_path(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Copy Player Slot: {result.old_name} (Save {result.source}) copied to Save "
                                f"{result.target} as {result.new_name}.")
            self._log_links("Copy Player Slot", result.links)
            lines = [f"\"{result.old_name}\" (Save {result.source}) is copied to Save {result.target} as "
                     f"\"{result.new_name}\" ({where.name}).",
                     f"{len(result.files)} file(s) written and read back; the settings file lists the new family."]
            if result.aside_folder is not None:
                lines.append(f"The files that were in Save {result.target} are kept in {result.aside_folder}.")
            for path, why in result.skipped:
                if why != vf2_copy_slot.REGENERATED_WHY:         # the reconciliation report: the Run Log says so
                    lines.append(f"Not copied: {path.name} ({why}).")
                if vf2_save_layout.data_kind(path.relative_to(where)) == vf2_copy_slot.TIME_SKIP_FOLDER:
                    self._append_log(f"Copy Player Slot: {path.relative_to(where)} was not copied ({why}).\n")
            report_left = [p for p, why in result.skipped if why == vf2_copy_slot.REGENERATED_WHY]
            if report_left:
                self._append_log(f"Copy Player Slot: Save {result.source}'s Logs\\Reconciliation "
                                 f"({len(report_left)} file(s)) was left out of the copy; Save {result.target}'s is "
                                 f"written again the next time a family window shows it.\n")
            lines += result.notes
            lines.append(f"Backup: {result.backup.backup_folder}")
            messagebox.showinfo("Copy Player Slot", "\n\n".join(lines), parent=dialog)
            name_var.set("")
            load_slots()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            check()

        copy_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        target_box.bind("<<ComboboxSelected>>", check)
        slot_list.bind("<<ListboxSelect>>", check)
        name_var.trace_add("write", check)
        mode_var.trace_add("write", load_slots)      # Copy/Move list the families; Delete every slot with files
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_folder_box = folder_box
        dialog._vf2_folder_var = folder_var        # kept: a dropped StringVar empties its box
        dialog._vf2_target_var = target_var
        dialog._vf2_target_box = target_box
        dialog._vf2_slot_list = slot_list
        dialog._vf2_name_var = name_var
        dialog._vf2_note_var = note_var
        dialog._vf2_mode_var = mode_var
        dialog._vf2_counter_var = counter_var
        dialog._vf2_problem_var = problem_var
        dialog._vf2_copy_button = copy_button
        dialog._vf2_start = start
        dialog._vf2_choose = choose
        self._hold(dialog, focus=name_entry)
        return dialog

    # -- Rename Family ------------------------------------------------------

    def rename_family(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then type the new name (the Virtual Villagers patcher's Rename Tribe).

        The family list is read from the saves and is only for choosing; the counter and every refusal come from
        vf2_rename_family.  The rename itself runs off the main thread."""
        folders = self._tool_save_folders("Rename Family")
        if folders is None:
            return None
        folders = [folder for folder in folders
                   if any(s.problem is None for s in vf2_rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Rename Family",
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.",
            )
            return None
        return self._show_rename_dialog(folders)

    def _show_rename_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Rename Family")
        ttk.Label(
            frame,
            text=(
                "Virtual Families 2 has no family surname: a family is shown under the player name typed when it was "
                "started (on the main menu and in Change Player). This changes that name inside its save. The game "
                "must be closed: it saves by itself every 2 minutes and when you quit it, which would put the old name back. The save folder is "
                "backed up first, into <save folder>\\Backups\\<date and time> Before Rename, and the "
                "family's Family History log gets one line noting the new name."
            ),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        name_var = tk.StringVar()
        counter_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="New name:").grid(row=3, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=3, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=3, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        note_var = tk.StringVar()           # a name the save keeps as a short form: allowed, and what the game shows
        ttk.Label(frame, textvariable=note_var, wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w")
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(12, 0))
        rename_button = ttk.Button(buttons, text="Rename")
        rename_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf2_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def refresh_check(*_args) -> None:
            name = name_var.get()
            shown, too_long = vf2_rename_family.name_counter(name)
            counter_var.set(shown)
            counter.configure(foreground="#a01010" if too_long else "")
            info = chosen_slot()
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), info))
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif info is None:
                problem = "Choose a family."
            elif info.problem:
                problem = info.problem
            elif name:
                problem = vf2_rename_family.name_problem(name)
                if problem is None and name == vf2_rename_family.shown(info.name):
                    problem = "That is already this family's name."
            problem_var.set(problem or "")
            note_var.set(vf2_rename_family.long_name_note(name) if problem is None else "")
            ok = problem is None and bool(name)
            rename_button.configure(state="normal" if ok else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = vf2_rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            refresh_check()

        def start() -> None:
            info = chosen_slot()
            where = folder()
            if info is None or where is None:
                return
            new_name = name_var.get()
            problem = vf2_rename_family.name_problem(new_name)
            if problem is not None:
                messagebox.showerror("Rename Family", problem, parent=dialog)
                return
            if not messagebox.askyesno(
                "Rename Family",
                f"Rename \"{vf2_rename_family.shown(info.name)}\" (Save {info.slot}) in {where.name} to "
                f"\"{new_name}\"?\n\nThe save folder is backed up first.",
                parent=dialog,
            ):
                return
            try:
                result = self._run_with_wait(
                    "Renaming the family…\n\nThe save folder is backed up first.",
                    lambda: vf2_rename_family.rename_family(where, info.slot, new_name),
                )
            except (vf2_rename_family.RenameError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Rename Family: nothing was renamed.")
                messagebox.showerror("Rename Family", lp.shown_path(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Rename Family: {result.old_name} is now {result.new_name}.")
            self._log_history_links("Rename Family", where, [info.slot])
            messagebox.showinfo(
                "Rename Family",
                f"\"{result.old_name}\" is now \"{result.new_name}\" (Save {result.slot}, {where.name}).\n\n"
                f"{len(result.changed)} save file(s) changed and read back; {len(result.notes)} log(s) noted the "
                f"rename.\n\nBackup: {result.backup.backup_folder}",
                parent=dialog,
            )
            name_var.set("")
            load_slots()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            refresh_check()

        rename_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", refresh_check)
        name_var.trace_add("write", refresh_check)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_folder_box = folder_box
        dialog._vf2_folder_var = folder_var        # kept: a dropped StringVar empties its box
        dialog._vf2_slot_list = slot_list
        dialog._vf2_name_var = name_var
        dialog._vf2_note_var = note_var
        dialog._vf2_counter_var = counter_var
        dialog._vf2_problem_var = problem_var
        dialog._vf2_rename_button = rename_button
        dialog._vf2_start = start
        dialog._vf2_choose = choose
        self._hold(dialog, focus=name_entry)
        return dialog

    # -- Check Saves & Logs / Repair Saves & Logs ----------------------------
    #
    # The Virtual Villagers patcher's two log tools (its src/vv_fun_patcher_gui.py _log_tool): the same picker, the same
    # report with its four verdicts, and Repair's checklist; vf2_log_tools does the work (the Virtual Families 1
    # patcher's windows, the same).

    def check_saves_and_logs(self) -> tk.Toplevel | None:
        """Check Saves & Logs: pick a save folder and a family, then read every file kept for it (nothing is written)."""
        return self._log_tool(repair=False)

    def repair_saves_and_logs(self) -> tk.Toplevel | None:
        """Repair Saves & Logs: pick a save folder and a family; with the game closed, tick what to repair."""
        return self._log_tool(repair=True)

    def _log_tool(self, repair: bool) -> tk.Toplevel | None:
        title = "Repair Saves & Logs" if repair else "Check Saves & Logs"
        folders = self._tool_save_folders(title)
        if folders is None:
            return None
        # any family with a save file, even one the game cannot load or with no settings file: Check reports what is
        # wrong with it (Rename Family's own checks are not this tool's)
        folders = [folder for folder in folders
                   if any(_has_save(folder, s) for s in vf2_rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                title,
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.")
            return None
        return self._show_log_tool_dialog(folders, repair)

    def _show_log_tool_dialog(self, folders: list[Path], repair: bool) -> tk.Toplevel:
        title = "Repair Saves & Logs" if repair else "Check Saves & Logs"
        dialog, frame = self._scrolling_dialog(title)
        if repair:
            intro = ("Puts right what is confirmed wrong in a family's save and the patcher's files for it, where that "
                     "can be done safely: you tick what to repair. The game must be closed. The save folder is backed "
                     "up first, into <save folder>\\Backups\\<date and time> Before Repair.")
        else:
            intro = ("Checks every log and data file the patcher keeps for one family against its save, and shows what "
                     "agrees and what does not. It only reads: nothing is changed, so the game may be running.")
        ttk.Label(frame, text=intro, wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w",
                                                                         pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}
        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        go_button = ttk.Button(buttons, text="Repair Saves & Logs..." if repair else "Check")
        go_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf2_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen():
            picked = slot_list.curselection()
            info = state["slots"][picked[0]] if picked else None
            where = folder()
            return info if info is not None and where is not None and _has_save(where, info) else None

        def refresh(*_args) -> None:
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), chosen()))
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen() is None:
                problem = "Choose a family."
            problem_var.set(problem or "")
            go_button.configure(state="normal" if problem is None else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = vf2_rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if info.problem is None), None)
                if first is None:
                    first = next((n for n, info in enumerate(state["slots"]) if _has_save(where, info)), None)
                if first is not None:
                    slot_list.selection_set(first)
            refresh()

        def start() -> None:
            info, where = chosen(), folder()
            if info is None or where is None:
                return
            if repair:
                self._repair_logs(dialog, where, info)
            else:
                self._check_logs(dialog, where, info)

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            refresh()

        go_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", refresh)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf2_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf2_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf2_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf2_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf2_go_button = go_button  # type: ignore[attr-defined]
        dialog._vf2_start = start  # type: ignore[attr-defined]
        dialog._vf2_choose = choose  # type: ignore[attr-defined]
        dialog._vf2_refresh = refresh  # type: ignore[attr-defined]   # its line again, after answers are kept
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    # -- Write Family Roster ----------------------------------------------------
    #
    # The Virtual Villagers patcher's Village Population roster (vf2_family_roster), written when asked: the same picker
    # as Check Saves & Logs, then one file for the chosen family in Save <N>\Logs\Family Roster.

    def write_family_roster(self) -> tk.Toplevel | None:
        """Write Family Roster: pick a save folder and a family, then write its roster (the save is only read)."""
        title = "Write Family Roster"
        folders = self._tool_save_folders(title)
        if folders is None:
            return None
        folders = [folder for folder in folders
                   if any(_has_save(folder, s) for s in vf2_rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                title,
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.")
            return None
        return self._show_roster_dialog(folders)

    def _show_roster_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import vf2_family_roster
        title = "Write Family Roster"
        dialog, frame = self._scrolling_dialog(title)
        ttk.Label(frame, text="Writes one text file listing the family members living at home in the chosen save "
                              "(only the living, as the Virtual Villagers roster; the departed stay in the logs and on "
                              "the family tree): name, age, sex, head and body, parents, spouse, career, skin tone and "
                              "whether they were revived. It goes in <save folder>\\Patcher\\Save <N>\\Logs, as "
                              "Roster.txt, replacing the one written before. The save is only read, so "
                              "the game may be running.",
                  wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": []}
        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        go_button = ttk.Button(buttons, text="Write Family Roster")
        go_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen():
            picked = slot_list.curselection()
            info = state["slots"][picked[0]] if picked else None
            where = folder()
            return info if info is not None and where is not None and _has_save(where, info) else None

        def refresh(*_args) -> None:
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen() is None:
                problem = "Choose a family."
            problem_var.set(problem or "")
            go_button.configure(state="normal" if problem is None else "disabled")

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = vf2_rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                # the first family with a save the game can load, else the first with any save
                saved = [n for n, info in enumerate(state["slots"]) if _has_save(where, info)]
                first = next((n for n in saved if state["slots"][n].problem is None), None)
                if first is None and saved:
                    first = saved[0]
                if first is not None:
                    slot_list.selection_set(first)
            refresh()

        def start() -> None:
            info, where = chosen(), folder()
            if info is None or where is None:
                return
            try:
                written = self._run_with_wait("Writing the family roster…\n\nThe save is only read.",
                                              lambda: vf2_family_roster.write_roster(where, info.slot))
            except (vf2_family_roster.gen.GenealogyError, OSError) as exc:
                self._regrab(dialog)
                words = (f"Write Family Roster: {_who(info)} (Save {info.slot}): the roster was not written. "
                         f"{lp.shown_path(exc)}")
                self.status_var.set(words.splitlines()[0])
                self._append_log(f"ERROR: {words}\n")
                messagebox.showerror(title, words, parent=dialog)
                return
            self._regrab(dialog)
            members = "family member" if written.people == 1 else "family members"
            self.status_var.set(f"Write Family Roster: {_who(info)} (Save {info.slot}): {written.people} {members} "
                                "written.")
            self._append_log(vf2_family_roster.describe(written) + "\n")
            paths = "\n".join(lp.shown_path(p) for p in written.paths)
            messagebox.showinfo(title, f"The family roster of {_who(info)} (Save {info.slot}) lists {written.people} "
                                       f"{members}.\n\n{paths}", parent=dialog)

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            refresh()

        go_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", refresh)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog._vf2_folder_box = folder_box  # type: ignore[attr-defined]
        dialog._vf2_folder_var = folder_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
        dialog._vf2_slot_list = slot_list  # type: ignore[attr-defined]
        dialog._vf2_problem_var = problem_var  # type: ignore[attr-defined]
        dialog._vf2_go_button = go_button  # type: ignore[attr-defined]
        dialog._vf2_start = start  # type: ignore[attr-defined]
        dialog._vf2_choose = choose  # type: ignore[attr-defined]
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        self._hold(dialog)
        return dialog

    def _check_logs_changed(self) -> None:
        """The "Check logs automatically" box: remembered, and written into the game the next time it is patched."""
        on = bool(self.check_logs_var.get())
        self.status_var.set(CHECK_LOGS_ON_STATUS if on else CHECK_LOGS_OFF_STATUS)
        import offline_vf2_patcher_gui   # the window's own module keeps its local settings file
        with contextlib.suppress(OSError):
            offline_vf2_patcher_gui.save_saved_check_logs(on)

    def _regrab(self, window: tk.Misc) -> None:
        """Give the grab back to a dialog after a window it opened closes (the patcher stays inert behind it)."""
        with contextlib.suppress(tk.TclError):
            if window.winfo_exists():
                window.grab_set()

    def _check_logs(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel | None:
        """Run the read-only checker off the main thread and show its report."""
        try:
            result = self._run_with_wait("Checking the logs…\n\nNothing is changed.",
                                         lambda: vf2_log_tools.check(folder, info.slot))
        except (vf2_log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set("Check Saves & Logs: the logs could not be checked.")
            messagebox.showerror("Check Saves & Logs", lp.shown_path(exc), parent=parent)
            return None
        self._regrab(parent)
        self.status_var.set(f"Check Saves & Logs: {_who(info)}: {result.summary}")
        return self._show_log_report(parent, folder, info, result)

    def _show_log_report(self, parent: tk.Toplevel, folder: Path, info, result) -> tk.Toplevel:
        """The checker's report, in a scrollable read-only window."""
        window = tk.Toplevel(parent)
        window.title(f"Check Saves & Logs - {_who(info)} (Save {info.slot})")
        window.transient(parent)
        # The window's page, both bars always shown (the owner, 2026-12-12); the report in it has its own.
        frame = window_page(window, padding=12)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=760, justify="left").pack(anchor="w")
        ttk.Label(
            frame,
            text=("OK: agrees with the save.  WRONG: confirmed wrong (\"repairable\" says whether Repair Saves & Logs "
                  "can put it right).  NOTE: a difference that is not proof of an error, or something left as it is on "
                  "purpose.  UNCHECKED: nothing to check it against, or it could not be read."),
            wraplength=760, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        body, text = scroll_both.scrolled(frame, tk.Text, wrap="word", width=110, height=30)
        body.pack(fill="both", expand=True)
        text.tag_configure("WRONG", foreground="#a01010")
        text.tag_configure("file", font=("Segoe UI", 9, "bold"))
        for line in result.text.splitlines():
            verdict = line.split(None, 1)[0] if line.strip() else ""
            tag = "file" if line.startswith("== ") else ("WRONG" if verdict == "WRONG" else ())
            text.insert("end", line + "\n", tag)
        text.insert("end", f"\n{result.summary}\n", "file")
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        ttk.Button(frame, text="Close", command=close).pack(anchor="e", pady=(8, 0))
        window._vf2_text = text  # type: ignore[attr-defined]
        window._vf2_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        open_page_window(window, frame)
        self._hold(window)
        return window

    def _repair_logs(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel | None:
        """Repair one family's saves and logs, with the game closed: the checklist the player ticks."""
        if vf2_save_backup.running_game_count(folder):
            messagebox.showerror(
                "Repair Saves & Logs",
                f"{vf2_save_backup.running_game_names(folder, None)} is running.\n\nQuit the game first (from its own menu), then choose Repair Saves & Logs again. "
                "Repair Saves & Logs never pauses or closes a game. Nothing was changed.", parent=parent)
            return None
        def look():
            # The checker, then the read-only reconciliation whose questions the checklist asks (the Virtual
            # Villagers patcher's "reconcile" kind): one that cannot run is said in the checklist, never an error.
            checked = vf2_log_tools.check(folder, info.slot)
            try:
                return checked, vf2_reconcile.reconcile(folder, info.slot)
            except (vf2_reconcile.ReconcileError, OSError, ValueError, KeyError, IndexError, struct.error) as exc:
                return checked, exc

        try:
            result, rec = self._run_with_wait("Checking the logs…\n\nNothing is changed yet.", look)
        except (vf2_log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set("Repair Saves & Logs: the logs could not be checked; nothing was changed.")
            messagebox.showerror("Repair Saves & Logs", lp.shown_path(exc), parent=parent)
            return None
        self._regrab(parent)
        if not result.repairs:
            self.status_var.set(f"Repair Saves & Logs: {_who(info)}: nothing to repair.")
        # The checklist always opens, as the Virtual Villagers patcher's does: it also holds Backups... and Game
        # speed..., and every kind is a row (one with nothing to do is shown disabled, with a gray note).
        return self._show_repair_checklist(parent, folder, info, result, rec)

    def _repair_list_dialog(self, parent: tk.Toplevel, title: str, lines: list[str]) -> tk.Toplevel:
        """A checklist row's whole list (the Virtual Villagers patcher's "Show the list..." window,
        _history_list_dialog): every line, in a scrolled read-only text, with Close."""
        window = tk.Toplevel(parent)
        window.title(f"Repair Saves & Logs: {title}")
        window.transient(parent)
        # The window's page, both bars always shown (the owner, 2026-12-12); the list in it has its own.
        frame = window_page(window, padding=12)
        ttk.Label(frame, text=f"{title} ({len(lines)}):", wraplength=760, justify="left").pack(anchor="w", pady=(0, 8))
        body, text = scroll_both.scrolled(frame, tk.Text, wrap="word", width=110, height=30)
        body.pack(fill="both", expand=True)
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        ttk.Button(frame, text="Close", command=close).pack(anchor="w", pady=(8, 0))
        window._vf2_text = text  # type: ignore[attr-defined]
        window._vf2_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        open_page_window(window, frame)
        self._hold(window)
        return window

    def _repair_game_speed(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel:
        """Game speed... in Repair Saves & Logs: the Game Speed window, at this save folder and family."""
        dialog = self._show_speed_dialog([folder])
        index = next((n for n, s in enumerate(vf2_game_speed.read_slots(folder)) if s.slot == info.slot), None)
        if index is not None:
            dialog._vf2_choose(index)  # type: ignore[attr-defined]
        dialog.bind("<Destroy>", lambda event: self._regrab(parent) if event.widget is dialog else None, add="+")
        return dialog

    def _repair_last_names(self, parent: tk.Toplevel, folder: Path, info) -> tk.Toplevel:
        """Choose... on Repair Saves & Logs' "Give last names" row (the Virtual Villagers patcher's Choose... on its
        "Give villagers last names" row, which opens its last names window): the Last Names window, at this save
        folder and family."""
        dialog = self._show_last_names_dialog([folder])
        index = next((n for n, s in enumerate(vf2_rename_family.read_slots(folder)) if s.slot == info.slot), None)
        if index is not None:
            dialog._vf2_choose(index)  # type: ignore[attr-defined]
        dialog.bind("<Destroy>", lambda event: self._regrab(parent) if event.widget is dialog else None, add="+")
        return dialog

    def _show_repair_checklist(self, parent: tk.Toplevel, folder: Path, info, result, rec=None) -> tk.Toplevel:
        """`rec`: the read-only reconciliation (vf2_reconcile.Reconciliation) whose questions are asked here, the
        error it stopped on, or None (not run)."""
        window, frame = self._scrolling_dialog("Repair Saves & Logs")
        window.transient(parent)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=640, justify="left").pack(anchor="w")
        ttk.Label(frame, text=("Tick what to repair. The save folder is backed up first, into <save folder>\\Backups\\"
                               "<date and time> Before Repair; if anything fails, every file is put back."),
                  wraplength=640, justify="left").pack(anchor="w", pady=(4, 8))
        ticks: list[tuple[str, tk.BooleanVar]] = []
        shown_rows: list[tuple[str, ttk.Checkbutton]] = []
        lists: dict[str, object] = {}
        # Number family members who share a name automatically (the Virtual Villagers patcher's tick, on by default):
        # the save's own setting, the "auto" line of its Number Names file (vf2_number_names). On, vf2numbers_b200.dll
        # numbers a baby named like someone at home, and every Repair numbers the duplicates (the row below ticked and
        # held); off, nothing is numbered unless the row below is ticked. Kept when Repair is pressed.
        import vf2_number_names
        auto_on = vf2_number_names.read_auto(folder, info.slot)
        auto_var = tk.BooleanVar(master=window, value=auto_on)
        numbering: dict = {"var": None, "tick": None, "found": False, "forced": False}
        # vf2lastnames_b200.dll could not set the earlier family's Number Names file aside
        # (vf2_number_names.waiting_state): said plainly above the numbering rows, with the lines that wait, as the Last
        # Names window says it of its record, so the earlier family's numbers are never shown as this family's.
        numbers_waits = vf2_number_names.waiting_state(folder, info.slot)
        numbers_waiting_var = tk.StringVar(master=window)
        numbers_waiting_frame = ttk.LabelFrame(frame, text="Waiting to be set aside", padding=6)
        ttk.Label(numbers_waiting_frame, textvariable=numbers_waiting_var, wraplength=600, justify="left").grid(
            row=0, column=0, sticky="w")
        numbers_waiting_box, numbers_waiting_list = scrolled_listbox(numbers_waiting_frame, height=4, width=60,
                                                                     exportselection=False)
        numbers_waiting_box.grid(row=1, column=0, sticky="we", pady=(4, 0))
        numbers_waiting_frame.columnconfigure(0, weight=1)
        if numbers_waits is not None:
            numbers_text = (f"The earlier family's Number Names file, {numbers_waits.record.name}, is waiting to be set aside: "
                    "the Last Names patch could not move it to \"(earlier family)\" when this family began, so it is "
                    "kept unchanged and is not this family's. This family's numbers and its numbering setting are in "
                    f"the waiting file, {numbers_waits.path.name}, line by line below, and Repair writes there too. "
                    "The patch sets the file aside and makes the waiting file this family's Number Names file at the "
                    "next load or save once it can (vf2lastnames.log beside the patch says why it could not; close any "
                    "program that has the file open to let it).")
            if numbers_waits.numbered:
                numbers_text += (" The numbers of earlier families are kept, unchanged, in "
                         + ", ".join(p.name for p in numbers_waits.numbered) + ".")
            numbers_waiting_var.set(numbers_text)
            for waiting_line in numbers_waits.lines or ["(no lines yet)"]:
                numbers_waiting_list.insert("end", waiting_line.replace("\t", "   "))
        # The repairs of what is wrong; then what older records lack (the Virtual Villagers patcher's retroactive
        # additions) and the renames after them, in vf2_log_tools.KINDS order (the Virtual Villagers patcher's row
        # order), each kind ticked or not as its own default says. Every kind is a row: one with nothing to do is
        # disabled, with a gray note saying why (the Virtual Villagers patcher's checklist).
        heading = False
        for row in result.rows:
            if row.addition and not heading:
                heading = True
                ttk.Label(frame, text="Add what older records lack:", font=("Segoe UI", 9, "bold")).pack(
                    anchor="w", pady=(12, 0))
            fix = row.fix
            if row.id == vf2_number_names.KIND_ID:
                if numbers_waits is not None:
                    numbers_waiting_frame.pack(anchor="w", fill="x", pady=(8, 0))
                auto_tick = ttk.Checkbutton(frame, variable=auto_var, text="Number family members who share a name "
                                            "automatically (Soda I, Soda II...), in the game and the logs")
                auto_tick.pack(anchor="w", pady=(6, 0))
                shown_rows.append(("number_names_auto", auto_tick))
            var = tk.BooleanVar(master=window, value=(fix.default if fix is not None else row.questions > 0))
            line = ttk.Frame(frame)
            line.pack(anchor="w", pady=(6, 0))
            tick = ttk.Checkbutton(line, text=row.text, variable=var)
            tick.pack(side="left")
            shown_rows.append((row.id, tick))
            if row.id == vf2_number_names.KIND_ID:
                numbering.update(var=var, tick=tick, found=fix is not None)
            if row.id == "tree_last_names":
                # Choose... (the Virtual Villagers patcher's "Give villagers last names" row): the Last Names
                # window at this family, to choose each one's last name -- there even when nobody lacks one.
                choose_names = lambda: self._repair_last_names(window, folder, info)  # noqa: E731
                ttk.Button(line, text="Choose…", command=choose_names).pack(side="left", padx=(8, 0))
                window._vf2_choose_names = choose_names  # type: ignore[attr-defined]
            if fix is None and row.questions:
                # Nothing decided yet, a question for you (the Virtual Villagers patcher's row of a kind with only
                # questions): ticked, as its row is; the answers are given with Answer the questions... below.
                ticks.append((row.id, var))
                ttk.Label(frame, text=f"{row.label}: {row.note}", wraplength=620, justify="left",
                          foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))
                continue
            if fix is None:
                tick.state(["disabled"])
                ttk.Label(frame, text=f"{row.label}: {row.note}", wraplength=620, justify="left",
                          foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))
                continue
            ticks.append((fix.id, var))
            # At most PREVIEW_LINES lines, then "... and N more" and Show the list... (the Virtual Villagers
            # patcher's long previews).
            preview = list(fix.lines[:PREVIEW_LINES])
            if len(fix.lines) > PREVIEW_LINES:
                preview.append(f"... and {len(fix.lines) - PREVIEW_LINES} more")
                show = (lambda title=fix.title, all_lines=list(fix.lines):
                        self._repair_list_dialog(window, title, all_lines))
                lists[fix.id] = show
                ttk.Button(line, text="Show the list…", command=show).pack(side="left", padx=(8, 0))
            ttk.Label(frame, text="\n".join(preview), wraplength=620, justify="left",
                      foreground=GRAY_NOTE).pack(anchor="w", padx=(22, 0))

        def auto_changed(*_args) -> None:
            if numbering["var"] is None:
                return
            ticked, numbering["forced"] = auto_number_tick(auto_var.get(), numbering["found"],
                                                           numbering["var"].get(), numbering["forced"])
            if ticked != numbering["var"].get():
                numbering["var"].set(ticked)
            if numbering["found"]:
                numbering["tick"].state(["disabled"] if auto_var.get() else ["!disabled"])

        auto_var.trace_add("write", auto_changed)
        auto_changed()
        # This folder's backups and what each one holds (the Virtual Villagers patcher's Backups... row), read-only.
        backups_row = ttk.Frame(frame)
        backups_row.pack(anchor="w", pady=(12, 0))

        def backups() -> tk.Toplevel | None:
            import vf2_backup_details_window
            documents = vf2_save_backup.documents_folder()
            folders = vf2_save_backup.find_save_folders(documents) if documents is not None else []
            return vf2_backup_details_window.show_backup_details(window, folders, folder)

        ttk.Button(backups_row, text="Backups…", command=backups).pack(side="left")
        ttk.Label(backups_row, text="See every backup of this save folder: family members, generation, money, food, "
                                    "game speed, last saved and last played").pack(side="left", padx=(8, 0))
        # The family's game speed (the Game Speed window, at this family).
        speed_row = ttk.Frame(frame)
        speed_row.pack(anchor="w", pady=(4, 0))
        speed_now = next((s.state.label for s in vf2_game_speed.read_slots(folder)
                          if s.slot == info.slot and s.state is not None and not s.problem), None)
        speed = lambda: self._repair_game_speed(window, folder, info)  # noqa: E731
        ttk.Button(speed_row, text="Game speed…", command=speed).pack(side="left")
        ttk.Label(speed_row, text="Set this family's game speed in its save: Paused or Normal"
                                  + (f" (now {speed_now})" if speed_now else "")).pack(side="left", padx=(8, 0))
        # The read-only reconciliation's questions (the Virtual Villagers patcher's "reconcile" kind of this checklist,
        # its Answer the questions... and Answered questions...; vf2_answered_questions). Each answer is kept when
        # Repair is pressed; "Don't know" is not, and is asked again. One answer is carried out, as the Virtual
        # Villagers patcher's is: "give the name back" (the save folder backed up first; vf2_answered_questions.answer).
        # (Until 2026-12-14: "An answer never changes the save or a log.")
        reconciled = rec if isinstance(rec, vf2_reconcile.Reconciliation) else None
        # ...and the checklist rows' own questions (Babies lost with their mother: the Virtual Villagers patcher's
        # plan_lost question; the owner's answer to Q47, "Ask like VV"), asked with them, each with its row's label.
        lost_asked = answered_questions.log_questions(result)
        lost_ids = {q.qid for q in lost_asked}
        lost_row = next((r for r in result.rows if r.id == vf2_log_tools.LOST_ID), None)
        asked = (answered_questions.questions(reconciled) if reconciled is not None else []) + lost_asked
        held = answered_questions.held_back(reconciled) if reconciled is not None else {}
        answers: dict[str, str] = {q.qid: q.default for q in asked}
        answered_state: dict = {"changed": {}, "cleared": set(), "asked_again": set()}
        ttk.Label(frame, text="Contradictions the read-only reconciliation found (asked; your answers are kept and "
                              "written in the Family History log; only \"give the name back\" renames anyone, after a "
                              "backup)",
                  font=("Segoe UI", 9, "bold"), wraplength=640, justify="left").pack(anchor="w", pady=(12, 0))
        if isinstance(rec, Exception):
            questions_note = f"The reconciliation could not run: {lp.shown_path(rec)}"
        elif any(q.qid not in lost_ids for q in asked):
            questions_note = (f"{len([q for q in asked if q.qid not in lost_ids])} contradiction(s) between the save, "
                              "its previous save and the Family History log. Answer them with the button below; "
                              "\"Don't know (leave it)\" changes nothing and asks again next time.")
        elif lost_asked:
            questions_note = "No contradiction waits for your answer."
        else:
            questions_note = "No question waits for your answer."
        if lost_asked:
            questions_note += (f" The rows above ask {len(lost_asked)} question(s) too, with the same button: only "
                               "\"Yes\" adds anything, when you press Repair (the save folder is backed up first).")
        ttk.Label(frame, text=questions_note, wraplength=620, justify="left", foreground=GRAY_NOTE).pack(
            anchor="w", padx=(22, 0))
        questions_row = ttk.Frame(frame)
        questions_row.pack(anchor="w", pady=(4, 0))
        kept_count = answered_questions.count(folder, info.slot)

        def answer_questions() -> tk.Toplevel:
            return self._repair_questions(window, asked, answers)

        def answered_list() -> tk.Toplevel | None:
            return self._answered_questions_dialog(window, folder, info, reconciled, asked, answers, answered_state,
                                                   answered_changed)

        questions_button = ttk.Button(questions_row, text=f"Answer the {len(asked)} question(s)…",
                                      command=answer_questions)
        answered_button = ttk.Button(questions_row, text=f"Answered questions ({kept_count})…", command=answered_list)
        if asked:
            questions_button.pack(side="left")
        answered_button.pack(side="left", padx=(8, 0) if asked else (0, 0))
        if not kept_count:
            answered_button.state(["disabled"])

        def answered_changed() -> None:
            # A question answered before and changed or cleared in Answered questions is asked again here.
            questions_button.configure(text=f"Answer the {len(asked)} question(s)…")
            if asked and not questions_button.winfo_ismapped():
                questions_button.pack(side="left", before=answered_button)
                answered_button.pack_configure(padx=(8, 0))
            elif not asked:
                questions_button.pack_forget()
                answered_button.pack_configure(padx=(0, 0))

        ttk.Label(frame, text=("A question you leave at \"Don't know\" changes nothing and is asked again; any other "
                               f"answer is kept and not asked again ({len(held)} answered before, not asked now). "
                               "Answered questions lists them: change an answer or clear it there."),
                  foreground=GRAY_NOTE, wraplength=640, justify="left").pack(anchor="w")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(14, 0))

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        # The setting as the save keeps it, read again at each Repair: a change kept by an earlier Repair (or elsewhere)
        # is not reported again.
        numbering_now = {"on": auto_on}

        def keep_auto() -> str | None:
            """The numbering setting, when it was changed: its line for the report and the Run Log (also when it could
            not be kept: why), or None (unchanged)."""
            if auto_var.get() == numbering_now["on"]:
                return None
            try:
                changed = vf2_log_tools.save_number_auto(folder, info.slot, auto_var.get())
            except (vf2_log_tools.LogToolError, vf2_save_backup.BackupError, OSError) as exc:
                not_kept = f"The numbering setting was not kept. {lp.shown_path(exc)}"
                messagebox.showerror("Repair Saves & Logs", not_kept, parent=window)
                return not_kept
            numbering_now["on"] = auto_var.get()
            if not changed:
                return None
            return ("Number family members who share a name automatically: "
                    + ("on." if auto_var.get() else "off."))

        def answering() -> bool:
            """The reconciliation's questions answered, changed or cleared (the rows' questions: lost_given)."""
            return (any(not answered_questions.dont_know(answers.get(q.qid)) for q in asked if q.qid not in lost_ids)
                    or bool(answered_state["changed"]) or bool(answered_state["cleared"]))

        def lost_given(ids: list[str]) -> dict[str, str]:
            """The answers to the Babies lost with their mother row's questions, other than "Don't know": carried out
            by its Repair, and only when it is ticked (the Virtual Villagers patcher applies and keeps the answers of
            the ticked kinds only)."""
            if vf2_log_tools.LOST_ID not in ids:
                return {}
            return {q.qid: answers[q.qid] for q in lost_asked if not answered_questions.dont_know(answers.get(q.qid))}

        def start() -> None:
            # A Repair as the Virtual Villagers patcher's: it always runs, whatever is ticked or answered, and backs
            # the save folder up first (vv_log_tools.approve_repair); the setting and the answers are kept after it.
            ids = [fix_id for fix_id, var in ticks if var.get()]
            row_answers = lost_given(ids)
            if not row_answers and lost_row is not None and lost_row.fix is None and vf2_log_tools.LOST_ID in ids:
                ids.remove(vf2_log_tools.LOST_ID)   # only its questions, none answered: nothing to do
            # An answer kept before and changed or cleared in Answered questions is carried out as it is now, never as
            # it was kept (a cleared one as "Don't know"): the repair reads the kept answers, then these (Codex on
            # #773).
            pending = {**answered_state["changed"],
                       **{qid: vf2_reconcile.DONT_KNOW for qid in answered_state["cleared"]}}
            if pending and vf2_log_tools.LOST_ID in ids and not any(
                    r.id == vf2_log_tools.LOST_ID
                    for r in vf2_log_tools.check(folder, info.slot, answers={**pending, **row_answers}).repairs):
                ids.remove(vf2_log_tools.LOST_ID)   # its repair was only the answers now changed or cleared
            row_answers = {**pending, **row_answers}
            numbering_now["on"] = vf2_number_names.read_auto(folder, info.slot)
            try:
                done = None
                if ids:
                    try:
                        done = self._run_with_wait("Repairing…\n\nThe save folder is backed up first.",
                                                   lambda: vf2_log_tools.repair(folder, info.slot, ids,
                                                                                answers=row_answers))
                    except vf2_log_tools.NothingToRepair:
                        pass                    # what was ticked has nothing left to do: a Repair all the same
                if done is not None:
                    backup = done.backup
                else:
                    # The backup, the game checked again and every number in use kept (vv's record_used).
                    backup = self._run_with_wait("Repairing…\n\nThe save folder is backed up first.",
                                                 lambda: vf2_log_tools.back_up(folder, slot=info.slot))
            except (vf2_log_tools.LogToolError, vf2_save_backup.BackupError, OSError) as exc:
                self._regrab(window)
                self.status_var.set("Repair Saves & Logs: nothing was repaired.")
                messagebox.showerror("Repair Saves & Logs", lp.shown_path(exc), parent=window)
                return
            # Nothing ticked: the backup alone, and the setting if it changed.
            report = vf2_log_tools.describe(done) if done is not None else f"Backup: {backup.backup_folder}"
            kept = keep_auto()                  # after the repairs, as the Virtual Villagers patcher keeps it
            if kept:
                report = report + "\n" + kept if done is not None else kept + "\n" + report
            self.status_var.set(f"Repair Saves & Logs: {_who(info)}: {len(done.done) if done else 0} repair(s) done.")
            # Every change in the Run Log too (the Family History log has its records): each repair and what it
            # changed, and the backup made first.
            self._append_log(f"Repair Saves & Logs: {report}\n")
            self._log_links("Repair Saves & Logs", backup.links)
            if done is not None:
                self._log_history_links("Repair Saves & Logs", folder, [info.slot])
            message = [report]
            if done is not None and row_answers:
                # The answers carried out are kept once the repair is done (a repair that fails keeps none): in the
                # slot's Log Decisions file, not asked again, and in the Run Log.
                kept = [q for q in lost_asked if q.qid in row_answers]
                family = reconciled.family if reconciled else (result.family or None)
                # They are kept under the questions as asked, before the repairs just run renamed anyone (Give last
                # names to everyone in the family tree...): each of those renames is kept beside them as an alias
                # entry, as a name given back is, so an answer follows its mother to her new name (Codex on #773).
                moved = {(old, head, body, sex): new for old, new, _age, sex, head, body in done.people_renamed()
                         if new and new != old}
                try:
                    lines = answered_questions.keep(folder, info.slot, family, kept, answers, renamed=moved)
                except OSError as exc:
                    error = lp.shown_path(exc)
                    self._append_log(f"Repair Saves & Logs: {_who(info)}: your answers about babies lost with their "
                                     f"mother were not kept ({error}); what they added is in the repair above.\n")
                    message.append(f"Your answers about babies lost with their mother could not be kept ({error}); "
                                   "what they added stays added.")
                else:
                    if lines:
                        where = answered_questions.path(folder, info.slot).relative_to(folder)
                        self._append_log(f"Repair Saves & Logs: {_who(info)}: your answers about babies lost with "
                                         f"their mother, kept in {where} (what they added is in the repair above):\n"
                                         + "".join(f"  {line}\n" for line in lines))
                        message.append(f"Your answers about babies lost with their mother: {len(lines)} (kept, and "
                                       "not asked again; see Answered questions; listed in the Run Log).")
            failed = None
            if answering():
                # The answers, carried out as the Virtual Villagers patcher's are (its vv_log_tools.approve_repair):
                # "<the record's name> is right (give the name back)" first -- after the one backup this Repair made
                # first (no other is made: one backup per Repair, as the Virtual Villagers patcher's), the save and
                # the logs, or (someone who is not a living family member at home) the logs and the parent's name in
                # each living child's record at home (vf2_answered_questions.answer) -- then every answer kept in the
                # slot's answers file, then the Family History log's "Repaired" record of them, naming that backup.
                # Everything goes in the Run Log.
                family = reconciled.family if reconciled else None
                # The repairs just run may have renamed a family member a question names (Give last names to everyone
                # in the family tree...): the name is given back to them under their new name.
                # The rows' own questions are not among them: only their ticked row's repair, once done, keeps those
                # (above; Codex on #773).
                reconciled_asked = [q for q in asked if q.qid not in lost_ids]
                targets = (answered_questions.retarget(reconciled_asked, done.people_renamed()) if done is not None
                           else reconciled_asked)

                def work():
                    return answered_questions.answer(folder, info.slot, family, targets, answers,
                                                     answered_state["changed"], answered_state["cleared"],
                                                     backup=backup)    # this Repair's own, whatever was ticked
                given = None
                outcome = None
                try:
                    outcome = (self._run_with_wait("Giving the names back…\n\nThe save folder is backed up first.",
                                                   work)
                               if answered_questions.give_backs(targets, answers) else work())
                    lines, given = outcome.lines, outcome.result
                except answered_questions.GiveBackError as exc:
                    failed = lp.shown_path(exc)
                    given = getattr(exc, "given_back", None)    # the names given back before the rest failed
                    self._append_log(f"Repair Saves & Logs: {_who(info)}: the names were not given back ({failed}); "
                                     "your answers changed nothing and none was kept.\n")
                    message.append(f"{failed} Your answers changed nothing and none was kept; every question will be "
                                   "asked again.")
                except OSError as exc:
                    failed = lp.shown_path(exc)
                    given = getattr(exc, "given_back", None)    # the names given back before the answers failed
                    self._append_log(f"Repair Saves & Logs: {_who(info)}: your answers were not kept ({failed}).\n")
                    message.append(f"Your answers could not be kept ({failed}); they will be asked again.")
                if given is not None:
                    # Every name given back, the files changed and the backup made first, in the Run Log too (the
                    # Family History log has a "Renamed" record for each).
                    # someone not living at home: the logs, and the parent's name in each living child's record at
                    # home that names them (vf2_tree_last_names.give_names_in_logs)
                    import vf2_tree_last_names
                    pairs = [f"{key[0]} -> {new}" + (
                        " (not a living family member at home: the logs, and in the save "
                        f"{vf2_tree_last_names.parent_field_words(given.parents[key])})" if given.parents.get(key) else
                        " (the logs only: not a living family member at home; the save was not changed)"
                        if key in given.logs_only else "")
                        for key, new in given.renames.items()]
                    changed_files = [p.relative_to(folder) if p.is_relative_to(folder) else p for p in given.changed]
                    backups = "; ".join(str(b.backup_folder) for b in given.backups)
                    self._append_log(f"Repair Saves & Logs: {_who(info)}: names given back, as you answered, in the "
                                     f"save and the logs ({len(given.changed)} file(s) changed and read back; the save "
                                     f"folder was backed up first, into {backups}):\n"
                                     + "".join(f"  {pair}\n" for pair in pairs)
                                     + "".join(f"  Changed: {p}\n" for p in changed_files))
                    for made_backup in given.backups:
                        if made_backup != backup:       # the Repair's own backup's links are in the Run Log already
                            self._log_links("Repair Saves & Logs", made_backup.links)
                    message.insert(len(message) - (failed is not None),
                                   f"Names given back, as you answered: {'; '.join(pairs)}. The save and the logs were "
                                   f"changed; the save folder was backed up first, into {backups}.")
                if failed is None:
                    if lines:
                        where = answered_questions.path(folder, info.slot).relative_to(folder)
                        said = ("(nothing in the save was changed)" if given is None else
                                "(the names given back are listed above; nothing else in the save was changed)")
                        self._append_log(f"Repair Saves & Logs: {_who(info)}: the reconciliation's answers, kept in "
                                         f"{where} {said}:\n"
                                         + "".join(f"  {line}\n" for line in lines))
                        # The Repairs log of the Virtual Villagers patcher: the Family History log's "Repaired" record.
                        if outcome.record is not None:
                            shown = (outcome.record.relative_to(folder) if outcome.record.is_relative_to(folder)
                                     else outcome.record)
                            self._append_log(f"Repair Saves & Logs: {_who(info)}: the answers are written in the "
                                             f"Family History log's Repaired record ({shown}).\n")
                        elif outcome.record_error is not None:
                            self._append_log(f"Repair Saves & Logs: {_who(info)}: the Family History log's Repaired "
                                             f"record of the answers could not be written ({outcome.record_error}); "
                                             "the answers are kept.\n")
                        else:
                            self._append_log(f"Repair Saves & Logs: {_who(info)}: the slot has no Family History log, "
                                             "so no Repaired record of the answers was written (a log is never "
                                             "started).\n")
                    message.append(f"The reconciliation's questions you answered: {len(lines)} (kept, and not asked "
                                   "again; see Answered questions; listed in the Run Log and the Family History log's "
                                   "Repaired record). "
                                   + ("Your answers changed nothing in the save." if given is None else
                                      "Only the names given back changed anything else."))
                    if done is None and given is None:
                        self.status_var.set(f"Repair Saves & Logs: {_who(info)}: {len(lines)} answer(s) kept, changed "
                                            "or cleared; the save was not changed.")
                    elif done is None:
                        self.status_var.set(f"Repair Saves & Logs: {_who(info)}: {len(given.renames)} name(s) given "
                                            f"back; {len(lines)} answer(s) kept, changed or cleared.")
            if failed is not None and done is None:
                self._regrab(window)
                messagebox.showerror("Repair Saves & Logs", "\n\n".join(message), parent=window)
                return
            close()
            refresh = getattr(parent, "_vf2_refresh", None)
            if failed is None and (answering() or row_answers) and callable(refresh):
                refresh()                   # the picker's line, with the answers now kept
            messagebox.showinfo("Repair Saves & Logs", "\n\n".join(message), parent=parent)

        ttk.Button(buttons, text="Repair", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close).pack(side="left", padx=(8, 0))
        window._vf2_answers = answers  # type: ignore[attr-defined]
        window._vf2_asked = asked  # type: ignore[attr-defined]
        window._vf2_answered_state = answered_state  # type: ignore[attr-defined]
        window._vf2_answer_questions = answer_questions  # type: ignore[attr-defined]
        window._vf2_answered_list = answered_list  # type: ignore[attr-defined]
        window._vf2_questions_button = questions_button  # type: ignore[attr-defined]
        window._vf2_answered_button = answered_button  # type: ignore[attr-defined]
        window._vf2_rows = shown_rows  # type: ignore[attr-defined]
        window._vf2_lists = lists  # type: ignore[attr-defined]
        window._vf2_backups = backups  # type: ignore[attr-defined]
        window._vf2_speed = speed  # type: ignore[attr-defined]
        window._vf2_ticks = ticks  # type: ignore[attr-defined]
        window._vf2_number_auto = auto_var  # type: ignore[attr-defined]
        window._vf2_numbers_waiting_var = numbers_waiting_var  # type: ignore[attr-defined]
        window._vf2_numbers_waiting_list = numbers_waiting_list  # type: ignore[attr-defined]
        window._vf2_numbers_waiting_frame = numbers_waiting_frame  # type: ignore[attr-defined]
        window._vf2_start = start  # type: ignore[attr-defined]
        window._vf2_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    def _repair_questions(self, parent: tk.Toplevel, asked: list, answers: dict) -> tk.Toplevel:
        """Answer the questions... in Repair Saves & Logs (the Virtual Villagers patcher's _repair_questions): one
        answer per question, from its own choices, kept in `answers` until Repair is pressed."""
        window, frame = self._scrolling_dialog("Repair Saves & Logs: your answers")
        window.transient(parent)
        ttk.Label(frame, text="Choose an answer to each question. \"Don't know (leave it)\" changes nothing and asks "
                              "again next time; any other answer is kept when you press Repair, and not asked again. "
                              "\"Give the name back\" is carried out: the save folder is backed up first, then that "
                              "family member gets the name back in the save and the logs (someone who is not a living "
                              "family member at home: in the logs, and as the parent's name in each living child's "
                              "record at home, or the father a mother at home is expecting by). Every other answer "
                              "changes nothing in the save. Every answer kept is written in the Family History log's "
                              "Repaired record, with the game closed.",
                  wraplength=640, justify="left").pack(anchor="w")
        if any(question.label is not None for question in asked):
            ttk.Label(frame, text="A \"Yes\" to a row's question (Babies lost with their mother) is different: Repair "
                                  "adds what it says to the Family History log, the save folder backed up first, and "
                                  "then keeps your answer.", wraplength=640, justify="left").pack(anchor="w",
                                                                                                 pady=(4, 0))
        chosen: dict[str, tuple] = {}
        for question in asked:
            # The Virtual Villagers patcher's "<kind label>: <question>" for a row's question.
            label = "Reconciliation" if question.label is None else question.label
            ttk.Label(frame, text=f"{label}: {question.text}", wraplength=640, justify="left").pack(
                anchor="w", pady=(8, 0))
            var = tk.StringVar(master=window, value=question.shown_of(answers.get(question.qid, question.default)))
            ttk.Combobox(frame, textvariable=var, values=question.options, state="readonly", width=60).pack(anchor="w")
            chosen[question.qid] = (question, var)

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        def keep() -> None:
            for qid, (question, var) in chosen.items():
                answers[qid] = question.english_of(var.get())
            close()

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text="Keep these answers", command=keep).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close).pack(side="left", padx=(8, 0))
        window._vf2_choices = chosen  # type: ignore[attr-defined]
        window._vf2_keep = keep  # type: ignore[attr-defined]
        window._vf2_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    def _answered_questions_dialog(self, parent: tk.Toplevel, folder: Path, info, rec, asked: list, answers: dict,
                                   state: dict, on_change=None) -> tk.Toplevel | None:
        """Answered questions... in Repair Saves & Logs (the Virtual Villagers patcher's _answered_questions_dialog):
        every answer kept for this family, with its date and whether a question found now is that one. Change an
        answer, or clear it (asked again). Nothing is written here: Repair keeps the changes and lists them in the Run
        Log. A question answered before and still found is asked again in this Repair -- back among Answer the
        questions, with the new answer chosen (cleared: "Don't know") -- so a changed answer is kept as a first one
        is."""
        try:
            rows = answered_questions.listing(folder, info.slot, rec)
        except OSError as exc:
            messagebox.showerror("Answered questions", f"Your answers could not be read ({lp.shown_path(exc)}).",
                                 parent=parent)
            return None
        window, frame = self._scrolling_dialog("Repair Saves & Logs: answered questions")
        window.transient(parent)
        ttk.Label(frame, wraplength=700, justify="left", text=(
            f"{_who(info)} (Save {info.slot}): every question you answered, with your answer. An answer is never asked "
            "again; only \"Don't know\" is. Change an answer, or tick Clear to be asked again. Nothing changes until "
            "you press Repair: a question still found is asked again with your new answer chosen, and the Run Log "
            "and the Family History log's Repaired record list every change. Only \"give the name back\" renames "
            "anyone, after a backup.")).pack(anchor="w")
        if not rows:
            ttk.Label(frame, text="No answer is kept for this family yet.", foreground=GRAY_NOTE).pack(
                anchor="w", pady=(8, 0))
        nav = ttk.Frame(frame)
        nav.pack(anchor="w", pady=(8, 0))
        body = ttk.Frame(frame)
        body.pack(anchor="w", fill="x")
        asked_again = state.setdefault("asked_again", set())

        def pending(row) -> str:
            """The answer Repair would keep now: one changed here, or chosen since in Answer the questions."""
            if row.ident in asked_again:
                return answers.get(row.live.qid, row.answer)
            return state["changed"].get(row.ident, row.answer)

        def cleared_now(row) -> bool:
            return (answered_questions.dont_know(pending(row)) if row.ident in asked_again
                    else row.ident in state["cleared"])

        choices = {r.ident: tk.StringVar(master=window, value=r.shown(r.answer if cleared_now(r) else pending(r)))
                   for r in rows}
        clears = {r.ident: tk.BooleanVar(master=window, value=cleared_now(r)) for r in rows}
        page = {"n": 0}
        pages = max(1, (len(rows) + answered_questions.PAGE - 1) // answered_questions.PAGE)
        page_label = ttk.Label(nav)
        previous = ttk.Button(nav, text="Previous", command=lambda: turn(-1))
        following = ttk.Button(nav, text="Next", command=lambda: turn(1))
        if pages > 1:
            previous.pack(side="left")
            following.pack(side="left", padx=(6, 0))
            page_label.pack(side="left", padx=(8, 0))

        def show() -> None:
            for widget in body.winfo_children():
                widget.destroy()
            start = page["n"] * answered_questions.PAGE
            for row in rows[start:start + answered_questions.PAGE]:
                label = (vf2_log_tools.LOST_LABEL if row.ident.startswith(vf2_log_tools.LOST_QID + "|")
                         else "Reconciliation")
                ttk.Label(body, text=f"{label}: {row.text}", wraplength=700, justify="left").pack(
                    anchor="w", pady=(10, 0))
                status = ("Asked again in this Repair (Answer the questions)." if row.ident in asked_again
                          else row.status())
                ttk.Label(body, text=f"Your answer: {row.shown(row.answer)} (answered {row.date}). {status}",
                          wraplength=700, justify="left", foreground=GRAY_NOTE).pack(anchor="w")
                line = ttk.Frame(body)
                line.pack(anchor="w")
                if row.options:
                    ttk.Label(line, text="Change it to:").pack(side="left")
                    ttk.Combobox(line, textvariable=choices[row.ident], values=[row.shown(o) for o in row.options],
                                 state="readonly", width=56).pack(side="left", padx=(6, 0))
                ttk.Checkbutton(line, variable=clears[row.ident], text="Clear (ask again)").pack(side="left",
                                                                                                padx=(8, 0))
            page_label.configure(text=f"Page {page['n'] + 1} of {pages} ({len(rows)} answer(s))")
            previous.state(["disabled"] if page["n"] == 0 else ["!disabled"])
            following.state(["disabled"] if page["n"] >= pages - 1 else ["!disabled"])

        def turn(step: int) -> None:
            page["n"] = min(max(0, page["n"] + step), pages - 1)
            show()

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        def keep() -> None:
            for row in rows:
                cleared = clears[row.ident].get()
                shown = choices[row.ident].get()
                new = row.live.english_of(shown) if row.live is not None else shown
                state["changed"].pop(row.ident, None)
                state["cleared"].discard(row.ident)
                if row.live is not None and (cleared or new != row.answer):
                    # Asked again in this Repair, the new answer chosen: kept as a first answer is.
                    # Under the question's id now (an answer kept under a family member's older name matches it
                    # through an alias, and answered_questions.keep replaces that entry), as Answer the questions and
                    # Repair read it (Codex on #764).
                    if not any(q.qid == row.live.qid for q in asked):
                        asked.append(row.live)
                    answers[row.live.qid] = vf2_reconcile.DONT_KNOW if cleared else new
                    asked_again.add(row.ident)
                    if cleared:
                        state["cleared"].add(row.ident)
                elif row.ident in asked_again:
                    # Back to the answer kept: no longer asked again, and nothing is pending for it.
                    asked[:] = [q for q in asked if q.qid != row.live.qid]
                    answers.pop(row.live.qid, None)
                    asked_again.discard(row.ident)
                elif cleared:
                    state["cleared"].add(row.ident)
                elif row.options and new != row.answer:
                    state["changed"][row.ident] = new
            if on_change is not None:
                on_change()
            close()

        show()
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text="Keep these changes", command=keep).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close).pack(side="left", padx=(8, 0))
        window._vf2_rows = rows  # type: ignore[attr-defined]
        window._vf2_choices = choices  # type: ignore[attr-defined]
        window._vf2_clears = clears  # type: ignore[attr-defined]
        window._vf2_turn = turn  # type: ignore[attr-defined]
        window._vf2_keep = keep  # type: ignore[attr-defined]
        window._vf2_close = close  # type: ignore[attr-defined]
        window.protocol("WM_DELETE_WINDOW", close)
        self._hold(window)
        return window

    # -- Last Names ---------------------------------------------------------

    def last_names(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then set the family's last-name rules and give its living members their
        last names (the Virtual Villagers patcher's Last Names in Repair Saves & Logs). The rules and the names come
        from vf2_last_names; the change runs off the main thread."""
        folders = self._tool_save_folders("Last Names")
        if folders is None:
            return None
        folders = [folder for folder in folders
                   if any(s.problem is None for s in vf2_rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Last Names",
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.",
            )
            return None
        return self._show_last_names_dialog(folders)

    def _show_last_names_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import tkinter.font as tkfont
        import vf2_genealogy
        import vf2_tree_last_names
        L, T = vf2_last_names, vf2_tree_last_names
        dialog, frame = self._scrolling_dialog("Last Names")
        ttk.Label(
            frame,
            text=(
                "Virtual Families 2 has no last names of its own. With the Last Names patch on, every baby gets the "
                "family name by the rule below, an adopted child takes the family's last name, and a married-in "
                "spouse and a founder arrive with a random last name. Here you choose the rules and give everyone "
                "your family tree knows, in the house and in earlier generations, living or dead, their last names. "
                "Set one last name and every box the rules take from it fills in: the children, the grandchildren "
                "and on down (a box you typed yourself is never changed). Highlighted: no last name yet. A last name "
                "the rules do not give is marked with the one they do; Fix wrong last names puts them right, and a "
                "name you gave someone yourself is never marked. Changed names show in red bold; nothing is "
                "written until Apply. A living family member at home keeps the 18 bytes a name keeps; anyone else "
                "may get a longer name, kept whole in the Names file. The game must be closed. The save folder is "
                "backed up first, into <save folder>\\Backups\\<date and time> Before Names; the "
                "save, the data files, the Family Tree Maker's files and every Family History record of each renamed "
                "person get the new name."
            ),
            wraplength=640, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        rule_var = tk.StringVar(value=L.DEFAULT_RULE)
        problem_var = tk.StringVar()
        cannot_var = tk.StringVar()
        generation_var = tk.StringVar(value=ALL_GENERATIONS)
        generation_last_var = tk.StringVar()
        # rows: (row, own rule var or None, last name var); start: the names on disk; base: the names before the
        # player's own changes (Random last names and Suggest by the rules set it); typed: the boxes the player set
        state: dict = {"slots": [], "family": None, "tree": None, "rows": [], "error": None, "start": {}, "base": {},
                       "typed": {}, "filling": False, "random_used": False, "widgets": {},
                       "given": set(), "held": set(), "marks": {}, "ticks": {},
                       "random": {"who": "missing", "families": True, "seed": T.random_seed()}}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        # vf2lastnames_b200.dll could not set the earlier family's record aside (vf2_last_names.waiting_state): said
        # plainly, with the lines that wait, so the earlier record is never shown as this family's
        waiting_var = tk.StringVar()
        waiting_frame = ttk.LabelFrame(frame, text="Waiting to be set aside", padding=6)
        ttk.Label(waiting_frame, textvariable=waiting_var, wraplength=620, justify="left").grid(
            row=0, column=0, sticky="w")
        waiting_box, waiting_list = scrolled_listbox(waiting_frame, height=4, width=60, exportselection=False)
        waiting_box.grid(row=1, column=0, sticky="we", pady=(4, 0))
        waiting_frame.columnconfigure(0, weight=1)
        waiting_frame.grid(row=3, column=0, columnspan=3, sticky="we", pady=(8, 0))
        waiting_frame.grid_remove()
        rules = ttk.LabelFrame(frame, text="The family's last name: babies get it", padding=6)
        rules.grid(row=4, column=0, columnspan=3, sticky="we", pady=(8, 0))
        for n, (key, label) in enumerate(L.RULES.items()):
            ttk.Radiobutton(rules, text=label + (" (the default)" if key == L.DEFAULT_RULE else ""), value=key,
                            variable=rule_var).grid(row=n // 2, column=n % 2, sticky="w", padx=(0, 18))
        by_generation = ttk.LabelFrame(frame, text="By generation", padding=6)
        by_generation.grid(row=5, column=0, columnspan=3, sticky="we", pady=(8, 0))
        ttk.Label(by_generation, text="Show generation:").grid(row=0, column=0, sticky="w")
        generation_box = ttk.Combobox(by_generation, textvariable=generation_var, state="readonly", width=16,
                                      values=[ALL_GENERATIONS])
        generation_box.grid(row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(by_generation, text="Set for the whole generation:").grid(row=0, column=2, sticky="w", padx=(18, 0))
        generation_last_box = ttk.Combobox(by_generation, textvariable=generation_last_var, width=22,
                                           values=[L.NO_LAST_NAME, *L.pool()])
        generation_last_box.grid(row=0, column=3, sticky="w", padx=(6, 0))
        set_generation_button = ttk.Button(by_generation, text="Set")
        set_generation_button.grid(row=0, column=4, sticky="w", padx=(6, 0))
        random_generation_button = ttk.Button(by_generation, text="Random")
        random_generation_button.grid(row=0, column=5, sticky="w", padx=(6, 0))
        ttk.Label(by_generation, wraplength=640, justify="left", foreground="#555555",
                  text=(f"Generations 1 to {T.MAX_GENERATION}: generation 1 is the founders; a child is one more than "
                        "its parents (the higher parent's when they differ); someone who married in is their "
                        "spouse's generation. Pick one to list only its people; each has a box and a Random button "
                        "of their own. Set or Random above sets everyone of the generation shown, and their "
                        "descendants follow by the rules.")).grid(row=1, column=0, columnspan=6, sticky="w",
                                                                    pady=(4, 0))
        sort_row = ttk.Frame(frame)
        sort_row.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(sort_row, text="Sort by:").pack(side="left")
        sort_var = tk.StringVar(value=T.SORTS[getattr(self, "_last_names_sort", "tree")])
        ttk.Combobox(sort_row, textvariable=sort_var, values=list(T.SORTS.values()), state="readonly",
                     width=max(len(label) for label in T.SORTS.values()) + 2).pack(side="left", padx=(6, 0))
        people = ttk.LabelFrame(frame, text="Everyone in the family tree", padding=6)
        people.grid(row=7, column=0, columnspan=3, sticky="we", pady=(8, 0))
        wrong_var = tk.StringVar()
        ttk.Label(frame, textvariable=wrong_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(frame, textvariable=cannot_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=10, column=0, columnspan=3, sticky="w", pady=(4, 0))
        tools_row = ttk.Frame(frame)                # the buttons that fill boxes; Apply and Close below them
        tools_row.grid(row=11, column=0, columnspan=3, sticky="w", pady=(12, 0))
        suggest_button = ttk.Button(tools_row, text="Suggest by the rules")
        suggest_button.pack(side="left")
        fix_button = ttk.Button(tools_row, text="Fix wrong last names")
        fix_button.pack(side="left", padx=(8, 0))
        none_button = ttk.Button(tools_row, text="None for all")
        none_button.pack(side="left", padx=(8, 0))
        random_button = ttk.Button(tools_row, text="Random last names...")
        random_button.pack(side="left", padx=(8, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=12, column=0, columnspan=3, sticky="w", pady=(8, 0))
        apply_button = ttk.Button(buttons, text="Apply...")
        apply_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf2_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=640, justify="left").grid(
            row=13, column=0, columnspan=3, sticky="w", pady=(8, 0))
        own_labels = list(L.OWN_RULES.values())
        own_keys = list(L.OWN_RULES)
        normal_font = tkfont.nametofont("TkDefaultFont")
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def record() -> "vf2_last_names.Record":
            tree = state["tree"]
            base = tree.record if tree is not None else L.Record()
            # A rule kept for someone with no box here (dead, or gone) was the one at their children's births: it stays.
            boxed = {(row.key[0], row.key[3]) for row, own_var, _v in state["rows"]
                     if own_var is not None and row.key is not None}
            own = {key: r for key, r in base.own.items() if (key[0], key[3]) not in boxed}
            for row, own_var, _last_var in state["rows"]:
                if own_var is None:
                    continue
                label = own_var.get()
                key = own_keys[own_labels.index(label)] if label in own_labels else ""
                if key:
                    own[row.key] = key
            by_id = tree.by_id if tree is not None else {}
            given = {by_id[i].key for i in mine() if i in by_id} - {None}
            return L.Record(rule_var.get(), own, set(base.whole), base.used, base.other, given)

        def mine() -> set:
            """The people whose last name the player gave: typed, picked, random or set for a generation, here or in an
            earlier visit. Theirs is never wrong."""
            return set(state["typed"]) | state["given"]

        def wrong_now() -> dict:
            tree = state["tree"]
            return T.wrong_last_names(tree, values(), record(), mine()) if tree is not None else {}

        def fix_wrong() -> None:
            """Every last name the rules do not give, put right; a name the player gave is kept."""
            state["held"].clear()
            for row_id, (last, _want) in wrong_now().items():
                state["base"][row_id] = last
            refill()

        def none_for_all() -> None:
            """Nobody has a last name: every box empty, as the player's own choice."""
            state["held"].clear()
            for row, _own_var, _last_var in state["rows"]:
                if not row.problem:
                    set_typed(row.id, "")
            refill()

        def one_name(row, var) -> None:
            """Ticked: the second word is a last name; unticked: the words are one first name."""
            whole = state["tree"].record.whole
            (whole.discard if var.get() else whole.add)(T.base_of(row.name))
            for other, _own_var, _last_var in state["rows"]:      # a namesake's name, a numeral or not, is read the same way
                if T.base_of(other.name) != T.base_of(row.name):
                    continue
                if other.id in state["ticks"]:
                    state["ticks"][other.id].set(var.get())
                kept = state["base"][other.id] == state["start"][other.id]
                other.last = state["start"][other.id] = L.last_of(other.name, whole)
                if kept:
                    state["base"][other.id] = other.last
            refill()

        def resort(*_args) -> None:
            """Move the rows to the chosen order; their boxes, marks and ticks go with them. Nothing is written."""
            sort = next(key for key, label in T.SORTS.items() if label == sort_var.get())
            self._last_names_sort = sort
            if state["tree"] is None:
                return
            for n, row in enumerate(T.sorted_rows(state["tree"].rows, sort), start=1):
                for widget in state["widgets"][row.id]:
                    if widget is not None:
                        widget.grid_configure(row=n)
            filter_rows()

        def last_in(text: str) -> str:
            text = text.strip()
            return "" if text in (L.NO_LAST_NAME, L.CUSTOM) else text

        def values() -> dict:
            """id -> the last name in each box now."""
            return {row.id: last_in(last_var.get()) for row, _own_var, last_var in state["rows"]}

        def show(last: str) -> str:
            return last or L.NO_LAST_NAME

        def restyle() -> None:
            """Red bold for each person whose last name the boxes would change (the Virtual Villagers patcher's)."""
            now = values()
            wrong = wrong_now()
            for row, _own_var, _last_var in state["rows"]:
                label = state["widgets"][row.id][0]
                changing = now[row.id] != state["start"][row.id]
                missing = not now[row.id] and not row.problem
                label.configure(font=bold_font if changing else normal_font,
                                foreground="#c00000" if changing else "#000000" if missing else "",
                                background=NO_LAST_NAME_BACKGROUND if missing else "")
                state["marks"][row.id].set(wrong[row.id][1].mark() if row.id in wrong else "")
            wrong_var.set(f"{len(wrong)} last name(s) are not what the rules give." if wrong else "")
            fix_button.configure(state="normal" if wrong else "disabled")

        def refill() -> None:
            """Every box the player did not set, in every generation, living or dead: the rules' name from the names in
            the boxes (autofill)."""
            tree = state["tree"]
            if tree is None:
                return
            got = T.autofill(tree, state["base"], state["typed"], record(), frozenset(state["given"]),
                             frozenset(state["held"]))
            state["given"] -= {i for i, last in got.items() if i not in state["typed"] and last != state["base"].get(i)}
            state["filling"] = True
            try:
                for row, _own_var, last_var in state["rows"]:
                    if row.id not in state["typed"] and last_in(last_var.get()) != got[row.id]:
                        last_var.set(show(got[row.id]))
            finally:
                state["filling"] = False
            restyle()
            refresh_check()

        def rules_changed(*_args) -> None:
            """The family's rule, or someone's own, picked: every generation follows it at once."""
            state["held"].clear()
            refill()

        def set_typed(row_id: int, last: str) -> None:
            state["typed"][row_id] = last
            var = next(v for r, _o, v in state["rows"] if r.id == row_id)
            if last_in(var.get()) != last:
                state["filling"] = True
                try:
                    var.set(show(last))
                finally:
                    state["filling"] = False

        def on_box(row_id: int) -> None:
            if state["filling"]:
                return
            var = next(v for r, _o, v in state["rows"] if r.id == row_id)
            if var.get() == L.CUSTOM:
                return
            state["typed"][row_id] = last_in(var.get())          # the player's: never filled over
            refill()

        def problems_now() -> list[str]:
            tree = state["tree"]
            if tree is None:
                return []
            whole = record().whole
            now = values()
            out = []
            seen: dict = {}
            for row, _own_var, _last_var in state["rows"]:
                last = now[row.id]
                if last != state["start"][row.id]:
                    found = T.last_problem(row, last, whole)
                    if found:
                        out.append(f"{row.name}: {found}")
                if row.key is not None and not row.problem:
                    other = seen.setdefault(row.key, (row, last))
                    if other[1] != last:
                        out.append(f"{row.name}: two people of this name and look would get different last names "
                                   f"({other[1] or 'none'} and {last or 'none'}), so they cannot be told apart in "
                                   "the logs; give them the same one")
            return out

        def refresh_check(*_args) -> None:
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), chosen_slot()))
            problem = None
            tree = state["tree"]
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen_slot() is None:
                problem = "Choose a family."
            elif tree is None:
                problem = state.get("error") or "This family could not be read."
            else:
                found = problems_now()
                if found:
                    problem = found[0]
            problem_var.set(problem or "")
            apply_button.configure(state="normal" if problem is None else "disabled")
            if tree is None:
                wrong_var.set("")
                fix_button.configure(state="disabled")
            for button in (suggest_button, none_button, random_button, set_generation_button, random_generation_button):
                button.configure(state="normal" if tree is not None else "disabled")

        def shown_generation() -> int | None:
            text = generation_var.get()
            return int(text.split()[-1]) if text.startswith("Generation ") else None

        def filter_rows(*_args) -> None:
            """Only the generation picked (or everyone); the boxes keep what is in them."""
            picked = shown_generation()
            for row, _own_var, _last_var in state["rows"]:
                for widget in state["widgets"][row.id]:
                    if widget is None:
                        continue
                    if picked is None or row.generation == picked:
                        widget.grid()
                    else:
                        widget.grid_remove()

        def generation_rows() -> list:
            picked = shown_generation()
            return [row for row, _o, _v in state["rows"]
                    if not row.problem and (picked is None or row.generation == picked)]

        def set_generation(last: str | None = None) -> None:
            """Every person of the generation shown gets ``last`` (the box above when None): theirs, as typed."""
            text = generation_last_var.get() if last is None else last
            if text == L.CUSTOM:
                return
            last = last_in(text)
            for row in generation_rows():
                set_typed(row.id, last)
            refill()

        def draw_for(rows_now: list, avoid: set) -> str:
            whole = record().whole
            fitting = [n for n in L.pool() if all(T.last_problem(r, n, whole) is None for r in rows_now)]
            options = [n for n in fitting if n not in avoid] or fitting
            return random.SystemRandom().choice(options) if options else ""

        def random_generation() -> None:
            rows_now = generation_rows()
            last = draw_for(rows_now, set(values().values()))
            if not last:
                problem_var.set("No last name from the list fits everyone of this generation.")
                return
            generation_last_var.set(last)
            set_generation(last)

        def random_row(row_id: int) -> None:
            row = state["tree"].by_id[row_id]
            last = draw_for([row], {values()[row_id]} | set(values().values()))
            if last:
                set_typed(row_id, last)
                refill()

        def show_waiting(info, where) -> None:
            """The waiting state of the family's Last Names record, or nothing (vf2_last_names.waiting_state)."""
            waiting_list.delete(0, "end")
            waits = L.waiting_state(where, info.slot) if info is not None and where is not None else None
            state["waiting"] = waits
            if waits is None:
                waiting_var.set("")
                waiting_frame.grid_remove()
                return
            text = (f"The earlier family's Last Names record, {waits.record.name}, is waiting to be set aside: the "
                    "Last Names patch could not move it to \"(earlier family)\" when this family began, so it is kept "
                    "unchanged and is not this family's. This family's rules and last names are in the waiting file, "
                    f"{waits.path.name}, line by line below, and Apply writes there too. The patch sets the record "
                    "aside and makes the waiting file this family's record at the next load or save once it can "
                    "(vf2lastnames.log beside the patch says why it could not; close any program that has the record "
                    "open to let it).")
            if waits.numbered:
                text += (" The lines of earlier families are kept, unchanged, in "
                         + ", ".join(p.name for p in waits.numbered) + ".")
            waiting_var.set(text)
            for line in waits.lines or ["(no lines yet)"]:
                waiting_list.insert("end", line.replace("\t", "   "))
            waiting_frame.grid()

        def load_family(*_args) -> None:
            for child in people.winfo_children():
                child.destroy()
            state.update(family=None, tree=None, rows=[], error=None, start={}, base={}, typed={}, widgets={},
                         random_used=False, given=set(), held=set(), marks={}, ticks={})
            cannot_var.set("")
            info, where = chosen_slot(), folder()
            if info is not None and where is not None and not info.problem:
                try:
                    state["tree"] = T.read_tree(where, info.slot)
                    state["family"] = state["tree"].family
                    if state["family"] is None:
                        L.read_family(where, info.slot)          # the reason it cannot be read
                except (L.LastNamesError, vf2_genealogy.GenealogyError, OSError, ValueError) as exc:
                    state["tree"], state["error"] = None, lp.shown_path(exc)
            show_waiting(info, where)
            tree = state["tree"]
            generation_box.configure(values=[ALL_GENERATIONS])
            if tree is not None:
                rec = tree.record
                rule_var.set(rec.family_rule)               # its refill, with no rows yet, would drop the given names
                state["given"] = T.given_people(tree)
                clash = L.indistinguishable(state["family"].members)
                generation_box.configure(values=[ALL_GENERATIONS] + [f"Generation {g}" for g in tree.generations()])
                for column, title in enumerate(("Person", "Their children's last name", "Last name")):
                    ttk.Label(people, text=title, font=("Segoe UI", 9, "bold")).grid(
                        row=0, column=column, sticky="w", padx=(10 if column else 0, 0))
                for n, row in enumerate(tree.rows, start=1):
                    label = ttk.Label(people, text=row.label + ("" if row.alive else ", dead"), wraplength=300,
                                      justify="left")
                    label.grid(row=n, column=0, sticky="w", pady=1)
                    own_var = own_box = None
                    if row.member is not None:
                        # their rule though their looks changed since it was kept (an outfit, a hairstyle); Apply
                        # keeps it with the looks they have now
                        own_var = tk.StringVar(value=L.OWN_RULES[L.own_rule(rec, row.key) or ""])
                        own_box = ttk.Combobox(people, textvariable=own_var, values=own_labels, state="readonly",
                                               width=40)
                        if row.key in clash or row.member.stored != row.member.name:   # the game could not tell them
                            own_box.configure(state="disabled")
                        own_box.grid(row=n, column=1, sticky="w", padx=(10, 0), pady=1)
                        own_var.trace_add("write", rules_changed)
                    state["start"][row.id] = state["base"][row.id] = row.last
                    last_var = tk.StringVar(value=show(row.last))
                    last_box = ttk.Combobox(people, textvariable=last_var, width=22,
                                            values=[L.NO_LAST_NAME, L.CUSTOM, *L.pool()])
                    if row.problem:
                        last_box.configure(state="disabled")
                    last_box.grid(row=n, column=2, sticky="w", padx=(10, 0), pady=1)
                    random_one = ttk.Button(people, text="Random", command=lambda i=row.id: random_row(i))
                    if row.problem:
                        random_one.configure(state="disabled")
                    random_one.grid(row=n, column=3, sticky="w", padx=(6, 0), pady=1)

                    mark = tk.StringVar()
                    said = ttk.Frame(people)                  # why it is wrong, and the tick below it
                    said.grid(row=n, column=4, sticky="w", padx=(8, 0))
                    ttk.Label(said, textvariable=mark, foreground="#a01010", wraplength=240, justify="left").pack(
                        anchor="w")
                    guessed = T.guessed_last_name(tree, row, rec.whole)
                    if guessed:
                        tick = tk.BooleanVar(value=T.base_of(row.name) not in rec.whole)
                        ttk.Checkbutton(said, text=f"'{guessed}' is a last name", variable=tick,
                                        command=lambda r=row, v=tick: one_name(r, v)).pack(anchor="w")
                        state["ticks"][row.id] = tick
                    state["marks"][row.id] = mark

                    def custom(_event=None, var=last_var):
                        if var.get() == L.CUSTOM:
                            var.set("")
                    last_box.bind("<<ComboboxSelected>>", custom)
                    last_var.trace_add("write", lambda *_a, i=row.id: on_box(i))
                    state["rows"].append((row, own_var, last_var))
                    state["widgets"][row.id] = (label, own_box, last_box, random_one, said)
                if not tree.rows:
                    ttk.Label(people, text="The family tree knows no one yet.").grid(row=1, column=0, sticky="w")
                cannot = [f"{row.name} ({row.problem})" for row in tree.rows if row.problem]
                if cannot:
                    cannot_var.set(f"Cannot be given a last name ({len(cannot)}): " + "; ".join(cannot) + ".")
            if generation_var.get() not in generation_box.cget("values"):
                generation_var.set(ALL_GENERATIONS)
            resort()
            filter_rows()
            if tree is not None:
                restyle()
            refresh_check()

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = vf2_rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            load_family()

        def suggest() -> None:
            """Everyone's last name by the rules, every generation, living or dead (vf2_tree_last_names.by_the_rules);
            a box you typed is kept."""
            tree = state["tree"]
            if tree is None:
                return
            state["held"].clear()
            got = T.by_the_rules(tree, state["base"], state["typed"], record())
            for i, last in got.items():
                if i not in state["typed"]:
                    if last != state["base"].get(i):
                        state["given"].discard(i)
                    state["base"][i] = last
            # a child named by the rules is not one the player named: they follow the next change too
            state["given"] -= {row.id for row in tree.rows if T.in_the_family(row) and row.id not in state["typed"]}
            refill()

        def random_dialog() -> tk.Toplevel | None:
            """Random last names (the Virtual Villagers patcher's, for everyone the tree knows): from the list, for
            people with none or for everyone, each their own or one a family shares. The boxes show the names at
            once (red bold), Reroll draws others, any box can still be edited; nothing is written until Apply."""
            tree = state["tree"]
            if tree is None:
                return None
            snapshot = {"base": dict(state["base"]), "typed": dict(state["typed"]),
                        "given": set(state["given"]), "held": set(state["held"]), "random_used": state["random_used"]}
            shown_before = values()
            settings = state["random"]
            sub = tk.Toplevel(dialog)
            sub.title("Random last names")
            sub.transient(dialog)
            sub_frame = scrollable_frame(sub, padding=12)
            who_var = tk.StringVar(value=settings["who"])
            families_var = tk.StringVar(value="family" if settings["families"] else "each")
            seed_var = tk.StringVar(value=str(settings["seed"]))
            summary = tk.StringVar()
            ttk.Label(sub_frame, wraplength=520, justify="left",
                      text="Random last names for everyone your family tree knows, in the house and in earlier "
                           "generations, living or dead, drawn from the list. The names show in the Last Names "
                           "window in red bold; change any of them, or press Reroll for others. A box you typed "
                           "yourself is kept. Nothing is written until you press Apply in the Last Names window."
                      ).pack(anchor="w")
            who_box = ttk.LabelFrame(sub_frame, text="Who", padding=8)
            who_box.pack(fill="x", pady=(8, 0))
            ttk.Radiobutton(who_box, text="Only people who have no last name", variable=who_var,
                            value="missing").pack(anchor="w")
            ttk.Radiobutton(who_box, text="Everyone (replaces the last names they have now)", variable=who_var,
                            value="everyone").pack(anchor="w")
            family_box = ttk.LabelFrame(sub_frame, text="Families", padding=8)
            family_box.pack(fill="x", pady=(8, 0))
            ttk.Radiobutton(family_box, text="Fully random per person (the family rules are not followed)", variable=families_var,
                            value="each").pack(anchor="w")
            ttk.Radiobutton(family_box, text="Each family shares one random name (children follow their parents by "
                            "the parents' own rules, else the family's; adopted children take the family's)",
                            variable=families_var, value="family").pack(anchor="w")
            seed_row = ttk.Frame(sub_frame, padding=(0, 8, 0, 0))
            seed_row.pack(anchor="w")
            ttk.Label(seed_row, text="Seed:").pack(side="left")
            ttk.Entry(seed_row, textvariable=seed_var, width=10).pack(side="left", padx=(6, 0))
            ttk.Label(sub_frame, textvariable=summary, padding=(0, 8, 0, 0), wraplength=520, justify="left"
                      ).pack(anchor="w")

            def restore() -> None:
                state["base"] = dict(snapshot["base"])
                state["typed"] = dict(snapshot["typed"])
                state["given"] = set(snapshot["given"])
                state["held"] = set(snapshot["held"])
                state["random_used"] = snapshot["random_used"]
                refill()

            def seed() -> int | None:
                try:
                    return int(seed_var.get().strip())
                except ValueError:
                    return None

            def preview(*_args) -> None:
                restore()
                number = seed()
                if number is None:
                    summary.set("The seed is a whole number.")
                    return
                changed, unfit = T.random_last_names(tree, number, who_var.get(), families_var.get() == "family",
                                                     shown_before, record(), set(state["typed"]))
                by_id = tree.by_id
                # from the names the boxes show, those a rule filled in too, not the ones the save has
                state["base"].update({i: last for i, last in shown_before.items() if i not in state["typed"]})
                state["base"].update(changed)
                # one name a family shares: a child's is their parents' by the rules, not one the player gave them, so
                # it still follows when a parent's name or a rule changes
                # (theirs too when it is the name they had)
                follows = ({i for i in by_id if T.in_the_family(by_id[i]) and i not in state["typed"] and i not in unfit
                            and not by_id[i].problem and (who_var.get() == "everyone" or not shown_before[i])}
                           if families_var.get() == "family" else set())
                state["given"] -= follows
                state["given"] |= set(changed) - follows
                state["held"] = {i for i in by_id if i not in changed and i not in follows and i not in state["given"]}
                refill()
                text = f"{len(changed)} people get a new last name."
                if unfit:
                    text += (f" {len(unfit)} could not be given one that fits: "
                             + "; ".join(by_id[i].name for i in unfit) + ".")
                cannot = [row.name for row in tree.rows if row.problem]
                if cannot:
                    text += f" {len(cannot)} cannot be given a last name (listed in the Last Names window)."
                summary.set(text)

            def reroll() -> None:
                seed_var.set(str(T.random_seed()))

            def use_these() -> None:
                if seed() is None:
                    return
                now = values()
                by_id = tree.by_id
                changed_now = [i for i in now if now[i] != shown_before[i]]
                replaced = [i for i in changed_now if shown_before[i]]
                if who_var.get() == "everyone" and replaced and not messagebox.askokcancel(
                        "Random last names",
                        f"This changes the last name of {len(replaced)} people who have one now, in the save and in "
                        "every log. A backup of the save folder is made first, and nothing is written until you "
                        "press Apply in the Last Names window.\n\nReplace their last names?", icon="warning",
                        parent=sub):
                    return
                asked = [i for i in changed_now if i in tree.earlier and not shown_before[i]]
                if asked:
                    lines = "\n".join(f"{by_id[i].name}: an earlier record calls them "
                                      f"{' or '.join(tree.earlier[i])}" for i in asked[:12])
                    answer = messagebox.askyesnocancel(
                        "Random last names",
                        f"Earlier records give these people a last name:\n\n{lines}"
                        f"{chr(10) + 'and more' if len(asked) > 12 else ''}\n\n"
                        "Yes: give them the random names anyway.\nNo: leave them as they are (no change).\n"
                        "Cancel: go back.", icon="warning", parent=sub)
                    if answer is None:
                        return
                    if not answer:
                        for i in asked:
                            state["base"][i] = shown_before[i]
                        state["held"].update(asked)         # left as they are: the rules do not fill them in
                        state["given"] -= set(asked) - snapshot["given"]
                        refill()
                state["random_used"] = True
                settings.update(who=who_var.get(), families=families_var.get() == "family", seed=seed())
                close()

            def cancel() -> None:
                restore()
                close()

            def close() -> None:
                sub.destroy()
                if dialog.winfo_exists():
                    self._hold(dialog)

            for variable in (who_var, families_var, seed_var):
                variable.trace_add("write", preview)
            row_buttons = ttk.Frame(sub_frame, padding=(0, 12, 0, 0))
            row_buttons.pack(anchor="w")
            ttk.Button(row_buttons, text="Reroll", command=reroll).pack(side="left")
            ttk.Button(row_buttons, text="Use these", command=use_these).pack(side="left", padx=(16, 0))
            ttk.Button(row_buttons, text="Cancel", command=cancel).pack(side="left", padx=8)
            sub.protocol("WM_DELETE_WINDOW", cancel)
            preview()
            sub._vf2_who_var, sub._vf2_families_var, sub._vf2_seed_var = who_var, families_var, seed_var
            sub._vf2_summary, sub._vf2_reroll, sub._vf2_use, sub._vf2_cancel = summary, reroll, use_these, cancel
            self._hold(sub)
            return sub

        def start() -> None:
            tree, info, where = state["tree"], chosen_slot(), folder()
            if tree is None or info is None or where is None:
                return
            found = problems_now()
            if found:
                messagebox.showerror("Last Names", "These cannot be given the last name in their box:\n\n"
                                     + "\n".join(found[:20]) + ("\n..." if len(found) > 20 else ""), parent=dialog)
                return
            rules_now = record()
            now = values()
            picks: dict = {}
            lines = []
            for row, _own_var, _last_var in state["rows"]:
                if now[row.id] != state["start"][row.id] and row.key is not None and row.key not in picks:
                    picks[row.key] = now[row.id]
                    lines.append(f"{row.name} -> {L.with_last(row.name, now[row.id], rules_now.whole)}")
            text = (f"Keep the rules (babies' last names: {L.RULES[rules_now.family_rule]}) for Save {info.slot} in "
                    f"{where.name}")
            if lines:
                shown = lines[:30] + ([f"...and {len(lines) - 30} more"] if len(lines) > 30 else [])
                text += f", and rename {len(lines)} people:\n\n" + "\n".join(shown) + "\n\nThe save folder is backed up first."
            else:
                text += "?"
            if not messagebox.askyesno("Last Names", text, parent=dialog):
                return
            how = T.WINDOW_HOW + (f" ({T.RANDOM_HOW})" if state["random_used"] else "")
            try:
                result = self._run_with_wait(
                    "Giving last names…\n\nThe save folder is backed up first.",
                    lambda: T.give_everyone(where, info.slot, picks, rules_now, how),
                )
            except L.NothingToDo as exc:
                messagebox.showinfo("Last Names", lp.shown_path(exc), parent=dialog)
                return
            except (L.LastNamesError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Last Names: nothing was changed.")
                messagebox.showerror("Last Names", lp.shown_path(exc), parent=dialog)
                load_family()
                return
            self.status_var.set(f"Last Names: {len(result.renames)} family member(s) renamed.")
            self._log_history_links("Last Names", where, [info.slot])
            done = f"{len(result.renames)} family member(s) renamed; {len(result.changed)} file(s) changed and read back."
            if result.backup is not None:
                done += f"\n\nBackup: {result.backup.backup_folder}"
            if result.notes:
                done += "\n\n" + "\n".join(result.notes)
            messagebox.showinfo("Last Names", done, parent=dialog)
            load_family()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            load_family()

        suggest_button.configure(command=suggest)
        random_button.configure(command=random_dialog)
        apply_button.configure(command=start)
        fix_button.configure(command=fix_wrong)
        none_button.configure(command=none_for_all)
        sort_var.trace_add("write", resort)
        set_generation_button.configure(command=set_generation)
        random_generation_button.configure(command=random_generation)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", load_family)
        rule_var.trace_add("write", rules_changed)
        generation_var.trace_add("write", filter_rows)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_folder_box = folder_box
        dialog._vf2_folder_var = folder_var        # kept: a dropped StringVar empties its box
        dialog._vf2_rule_var = rule_var
        dialog._vf2_waiting_var = waiting_var
        dialog._vf2_waiting_list = waiting_list
        dialog._vf2_waiting_frame = waiting_frame
        dialog._vf2_state = state
        dialog._vf2_problem_var = problem_var
        dialog._vf2_cannot_var = cannot_var
        dialog._vf2_apply_button = apply_button
        dialog._vf2_suggest = suggest
        dialog._vf2_wrong_var = wrong_var
        dialog._vf2_sort_var = sort_var
        dialog._vf2_fix_button = fix_button
        dialog._vf2_fix_wrong = fix_wrong
        dialog._vf2_none_for_all = none_for_all
        dialog._vf2_one_name = one_name
        dialog._vf2_start = start
        dialog._vf2_choose = choose
        dialog._vf2_values = values
        dialog._vf2_random_dialog = random_dialog
        dialog._vf2_generation_var = generation_var
        dialog._vf2_generation_box = generation_box
        dialog._vf2_generation_last_var = generation_last_var
        dialog._vf2_set_generation = set_generation
        dialog._vf2_random_generation = random_generation
        dialog._vf2_random_row = random_row
        dialog._vf2_rows_shown = lambda: [row for row, _o, _v in state["rows"]
                                          if state["widgets"][row.id][0].winfo_manager()]
        self._hold(dialog)
        return dialog

    # -- Skin Tones ---------------------------------------------------------

    def skin_tones(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then a tone for each family member (laid out as Rename Family). The
        tones file is read and written by vf2_skin_tones; the change runs off the main thread."""
        folders = self._tool_save_folders("Skin Tones")
        if folders is None:
            return None
        folders = [folder for folder in folders
                   if any(s.problem is None for s in vf2_rename_family.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Skin Tones",
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.",
            )
            return None
        return self._show_skin_tones_dialog(folders)

    def _show_skin_tones_dialog(self, folders: list[Path]) -> tk.Toplevel:
        import struct
        import tkinter.font as tkfont
        import vf2_genealogy
        import vf2_last_names
        import vf2_tree_last_names as tree_names
        dialog, frame = self._scrolling_dialog("Skin Tones")
        ttk.Label(
            frame,
            text=(
                "Choose each family member's skin tone, the one the Skin Tones patch draws in the game: "
                "Default/Base Game (the game's own skin) or S1 Porcelain to S10 Ebony; always free. By generation "
                "below sets the tones of everyone in the family tree the skin tones file keeps, a generation at a "
                "time or one by one; their children and grandchildren then follow by the inheritance rule. Changed "
                "tones show in red bold; nothing is written until you press Apply. The game must be closed: it "
                "writes the tones itself when it saves. The save folder is backed up first, into "
                "<save folder>\\Backups\\<date and time> Before Tones, and the family's Family "
                "History log notes each change."
            ),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": [], "family": None, "rows": [], "tree": None, "tree_rows": [], "vars": {},
                       "labels": {}, "hand": set(), "pinned": set(), "unfit": {}, "generation": None}
        filling = [False]
        normal_font = tkfont.nametofont("TkDefaultFont")
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        dialog._vf2_bold_font = bold_font          # kept: a dropped font is deleted

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="Skin tones:").grid(row=3, column=0, sticky="nw", pady=(8, 0))
        people = ttk.Frame(frame)
        people.grid(row=3, column=1, columnspan=2, sticky="we", pady=(8, 0))
        by_generation = ttk.LabelFrame(frame, text="By generation (everyone in the family tree)", padding=8)
        by_generation.grid(row=4, column=0, columnspan=3, sticky="we", pady=(10, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(12, 0))
        apply_button = ttk.Button(buttons, text="Apply")
        apply_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf2_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def tone_of(pid: int) -> int:
            """The tone a tree row's box holds now (NONE: not set)."""
            row = next(r for r in state["tree_rows"] if r.person.id == pid)
            if row.member is None:
                return vf2_skin_tones.NONE
            value = vf2_skin_tones.choice_value(state["vars"][pid].get(), row.member.birth)
            return row.member.tone if value is None else value

        def wanted() -> dict[int, int]:
            out: dict[int, int] = {}
            for member, box in state["rows"]:
                if box is None or member.entry is None:      # no entry yet: wanted_created adds theirs
                    continue
                value = vf2_skin_tones.choice_value(box.get(), member.birth)
                if value is not None and value != member.tone:
                    out[member.slot] = value
            return out

        def wanted_entries() -> dict[int, tuple]:
            """The people By generation changed who are not in the house: entry -> (person, tone)."""
            out: dict[int, tuple] = {}
            for row in state["tree_rows"]:
                if row.household or row.problem or row.entry is None:
                    continue
                tone = tone_of(row.person.id)
                if tone != row.member.tone:
                    out[row.entry] = (row.member, tone)
            return out

        def wanted_created() -> list[tuple]:
            """The people the file keeps no tone for who were given one: (their new entry, the person, tone)."""
            return [(row.new, row.member, tone_of(row.person.id)) for row in state["tree_rows"]
                    if row.creatable and tone_of(row.person.id) != vf2_skin_tones.NONE]

        def restyle() -> None:
            """Red bold for each person whose tone the boxes would change (the Virtual Villagers patcher's look)."""
            for row in state["tree_rows"]:
                for label in state["labels"].get(row.person.id, []):
                    changed = row.member is not None and not row.problem and tone_of(row.person.id) != row.member.tone
                    with contextlib.suppress(tk.TclError):
                        label.configure(font=bold_font if changed else normal_font,
                                        foreground="#c00000" if changed else "")
            for member, box in state["rows"]:
                label = state["labels"].get(("slot", member.slot))
                if label is not None and box is not None:
                    value = vf2_skin_tones.choice_value(box.get(), member.birth)
                    changed = value is not None and value != member.tone
                    with contextlib.suppress(tk.TclError):
                        label.configure(font=bold_font if changed else normal_font,
                                        foreground="#c00000" if changed else "")

        def refresh_check(*_args) -> None:
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), chosen_slot()))
            family = state["family"]
            problem = None
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen_slot() is None:
                problem = "Choose a family."
            elif family is not None and family.problem:
                problem = family.problem
            elif family is not None and not family.members:
                problem = "Nobody lives in this family's house."
            problem_var.set(problem or "")
            apply_button.configure(state="normal" if problem is None
                                   and (wanted() or wanted_entries() or wanted_created()) else "disabled")
            restyle()

        def var_for(pid: int, label: str) -> tk.StringVar:
            if pid not in state["vars"]:
                var = tk.StringVar(value=label)
                var.trace_add("write", lambda *_a, pid=pid: None if filling[0] else hand_set(pid))
                state["vars"][pid] = var
            return state["vars"][pid]

        def hand_set(pid: int) -> None:
            state["hand"].add(pid)
            refresh_check()

        def set_tone(pid: int, tone: int) -> None:
            filling[0] = True
            try:
                state["vars"][pid].set(vf2_skin_tones.tone_label(tone))
            finally:
                filling[0] = False

        def autofill(sources) -> None:
            """The tones the inheritance rule gives the children (born, not adopted) of the people just set, and their
            children, oldest generation first (vf2_skin_tones.inherited_tone). A tone set by hand, or by Set or
            Random, is never changed."""
            if state["tree"] is None:
                return
            # It flows only through tones that change: a child whose tone the file does not keep (grayed out), or
            # whose tone stays the same, passes nothing on (their children keep theirs).
            by_pid = {r.person.id: r for r in state["tree_rows"]}
            changed = set(sources)
            for row in state["tree_rows"]:                       # oldest generation first
                q = row.person
                if q.id in changed or q.how == "adopted" or not ({q.father, q.mother} & changed):
                    continue
                if q.id in state["hand"] or q.id in state["pinned"] or row.problem or row.member is None:
                    continue
                father = tone_of(q.father) if q.father in by_pid else vf2_skin_tones.NONE
                mother = tone_of(q.mother) if q.mother in by_pid else vf2_skin_tones.NONE
                tone = vf2_skin_tones.inherited_tone(father, mother)
                if tone is None:
                    state["unfit"][q.id] = "neither parent's tone is known"
                    continue
                state["unfit"].pop(q.id, None)
                if tone != tone_of(q.id):
                    set_tone(q.id, tone)
                    changed.add(q.id)

        def set_people(pairs) -> None:
            done = []
            for row, tone in pairs:
                pid = row.person.id
                if row.problem or row.member is None or pid in state["hand"]:
                    continue
                set_tone(pid, tone)
                state["pinned"].add(pid)
                done.append(pid)
            autofill(done)
            refresh_check()

        def chose_one(row) -> None:
            """A tone picked in one person's box in By generation: theirs by hand; their descendants follow."""
            state["hand"].add(row.person.id)
            autofill([row.person.id])
            refresh_check()

        def random_one(row) -> None:
            tones = [t for t in vf2_skin_tones.scale() if t != tone_of(row.person.id)]
            state["hand"].discard(row.person.id)
            set_people([(row, random.SystemRandom().choice(tones))])

        generation_var = tk.StringVar()
        whole_var = tk.StringVar()

        def generation_rows():
            try:
                number = int(generation_var.get())
            except ValueError:
                return []
            return [r for r in state["tree_rows"] if r.person.generation == number]

        def set_generation(label: str | None = None) -> None:
            tone = vf2_skin_tones.choice_value(label if label is not None else whole_var.get(), vf2_skin_tones.NONE)
            if tone is None:
                return
            set_people([(row, tone) for row in generation_rows()])

        def random_generation() -> None:
            tone = random.SystemRandom().choice(vf2_skin_tones.scale())
            whole_var.set(vf2_skin_tones.tone_label(tone))
            set_generation()

        def show_generation(*_args) -> None:
            holder = state["generation"]
            if holder is not None:
                holder.destroy()
            holder = ttk.Frame(by_generation)
            holder.grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))
            state["generation"] = holder
            for pid in list(state["labels"]):
                if isinstance(pid, int):
                    state["labels"][pid] = [w for w in state["labels"][pid] if w.winfo_exists()
                                            and w.master is not holder]
            for n, row in enumerate(generation_rows()):
                label = ttk.Label(holder, text=row.person.label, wraplength=300, justify="left")
                label.grid(row=n, column=0, sticky="w", padx=(0, 10), pady=1)
                if row.problem:
                    ttk.Label(holder, text=row.problem, foreground="#808080", wraplength=320, justify="left").grid(
                        row=n, column=1, columnspan=2, sticky="w", pady=1)
                    continue
                state["labels"].setdefault(row.person.id, []).append(label)
                box = ttk.Combobox(holder, textvariable=state["vars"][row.person.id],
                                   values=vf2_skin_tones.choices(row.member), state="readonly", width=22)
                box.grid(row=n, column=1, sticky="w", padx=(0, 6), pady=1)
                box.bind("<<ComboboxSelected>>", lambda _e, row=row: chose_one(row))
                ttk.Button(holder, text="Random", command=lambda row=row: random_one(row)).grid(
                    row=n, column=2, sticky="w", pady=1)
            restyle()

        def load_generations() -> None:
            for child in by_generation.winfo_children():
                child.destroy()
            state["generation"] = None
            there = sorted({r.person.generation for r in state["tree_rows"]
                            if 1 <= r.person.generation <= tree_names.MAX_GENERATION})
            ttk.Label(by_generation, text="Generation:").grid(row=0, column=0, sticky="w")
            pick_box = ttk.Combobox(by_generation, textvariable=generation_var,
                                    values=[str(n) for n in range(1, tree_names.MAX_GENERATION + 1)],
                                    state="readonly", width=5)
            pick_box.grid(row=0, column=1, sticky="w", padx=(6, 12))
            ttk.Label(by_generation, text=(f"(generations 1 to {there[-1]} are in this family; 1 is the founders)"
                                           if there else "(nobody is known)")).grid(row=0, column=2, columnspan=3,
                                                                                    sticky="w")
            ttk.Label(by_generation, text="Set for the whole generation:").grid(row=1, column=0, columnspan=2,
                                                                               sticky="w", pady=(6, 0))
            ttk.Combobox(by_generation, textvariable=whole_var, values=list(vf2_skin_tones.PRESETS),
                         state="readonly", width=22).grid(row=1, column=2, sticky="w", padx=(0, 6), pady=(6, 0))
            ttk.Button(by_generation, text="Set", command=set_generation).grid(row=1, column=3, sticky="w",
                                                                               pady=(6, 0))
            ttk.Button(by_generation, text="Random", command=random_generation).grid(row=1, column=4, sticky="w",
                                                                                     padx=(6, 0), pady=(6, 0))
            pick_box.bind("<<ComboboxSelected>>", show_generation)
            generation_var.set(str(there[0]) if there else "")
            show_generation()

        def load_family(*_args) -> None:
            for child in people.winfo_children():
                child.destroy()
            state.update(rows=[], family=None, tree=None, tree_rows=[], vars={}, labels={}, hand=set(),
                         pinned=set(), unfit={})
            info, where = chosen_slot(), folder()
            if info is not None and where is not None and info.problem is None:
                family = vf2_skin_tones.read_family(where, info.slot)
                state["family"] = family
                try:
                    _family, state["tree"], state["tree_rows"] = vf2_skin_tones.tree_tones(where, info.slot, family)
                except (vf2_last_names.LastNamesError, vf2_genealogy.GenealogyError, OSError, ValueError,
                        IndexError, struct.error):
                    state["tree"], state["tree_rows"] = None, []
                by_slot = {r.member.slot: r for r in state["tree_rows"] if r.household and r.member is not None}
                if family.problem is None:
                    for row, member in enumerate(family.members):
                        sex = "female" if member.gender == 1 else "male"
                        label = ttk.Label(people, text=f"{member.name} ({sex}, {member.age_years})")
                        label.grid(row=row, column=0, sticky="w", pady=1)
                        state["labels"][("slot", member.slot)] = label
                        box = None
                        tree_row = by_slot.get(member.slot)
                        if member.editable or (tree_row is not None and tree_row.creatable):
                            if tree_row is not None:
                                var = var_for(tree_row.person.id, vf2_skin_tones.tone_label(member.tone))
                            else:
                                var = tk.StringVar(value=member.shown_tone)
                                state["vars"][("slot", member.slot)] = var
                            box = ttk.Combobox(people, textvariable=var, values=vf2_skin_tones.choices(member),
                                               state="readonly", width=22)
                            box.bind("<<ComboboxSelected>>", refresh_check)
                            box.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=1)
                        else:
                            ttk.Label(people, text=vf2_skin_tones.NO_TONE_YET).grid(
                                row=row, column=1, sticky="w", padx=(8, 0), pady=1)
                        state["rows"].append((member, box))
                for tree_row in state["tree_rows"]:
                    if tree_row.member is not None and not tree_row.problem:
                        var_for(tree_row.person.id, vf2_skin_tones.tone_label(tree_row.member.tone))
            elif info is not None and info.problem:
                state["family"] = vf2_skin_tones.Family(where, info.slot, info.problem)
            load_generations()
            refresh_check()

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = vf2_rename_family.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"]) if not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            load_family()

        def start() -> None:
            info, where, family = chosen_slot(), folder(), state["family"]
            changes, entries, created = wanted(), wanted_entries(), wanted_created()
            if info is None or where is None or family is None or family.problem \
                    or not (changes or entries or created):
                return
            by_slot = {member.slot: member for member, _box in state["rows"]}
            lines = [f"{by_slot[slot].name}: {vf2_skin_tones.tone_label(by_slot[slot].tone)} -> "
                     f"{vf2_skin_tones.tone_label(tone)}" for slot, tone in changes.items()]
            lines += [f"{member.name} (not in the house): {vf2_skin_tones.tone_label(member.tone)} -> "
                      f"{vf2_skin_tones.tone_label(tone)}" for member, tone in entries.values()]
            lines += [f"{member.name} ({'not in the house, ' if new.slot < 0 else ''}no tone kept yet): "
                      f"{vf2_skin_tones.tone_label(tone)}" for new, member, tone in created]
            left = [f"{row.person.name}: {state['unfit'][row.person.id]}"
                    for row in state["tree_rows"] if row.person.id in state["unfit"]]
            more = ("\n\nLeft as they are:\n" + "\n".join(left)) if left else ""
            if not messagebox.askyesno(
                "Skin Tones",
                f"Change these skin tones in Save {info.slot} ({where.name})?\n\n" + "\n".join(lines) + more
                + "\n\nThe save folder is backed up first.",
                parent=dialog,
            ):
                return
            how = vf2_skin_tones.BY_GENERATION_HOW if (entries or created or state["pinned"] or state["hand"]) \
                else vf2_skin_tones.WINDOW_HOW
            try:
                result = self._run_with_wait(
                    "Setting the skin tones…\n\nThe save folder is backed up first.",
                    lambda: vf2_skin_tones.set_tones(where, info.slot, changes, entries=entries, how=how,
                                                     created=created),
                )
            except (vf2_skin_tones.SkinToneError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Skin Tones: nothing was changed.")
                messagebox.showerror("Skin Tones", lp.shown_path(exc), parent=dialog)
                load_family()
                return
            self.status_var.set(f"Skin Tones: {len(result.changes)} skin tone(s) changed in Save {result.slot}.")
            self._log_history_links("Skin Tones", where, [result.slot])
            messagebox.showinfo(
                "Skin Tones",
                f"{len(result.changes)} skin tone(s) changed (Save {result.slot}, {where.name}) and read back; "
                f"{len(result.notes)} log(s) noted the change.\n\nBackup: {result.backup.backup_folder}",
                parent=dialog,
            )
            load_family()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            load_family()

        def pick(slot: int, label: str) -> None:     # a choice in a family member's box (the tests)
            for member, box in state["rows"]:
                if member.slot == slot and box is not None:
                    box.set(label)
            refresh_check()

        def generation_pick(name: str, label: str) -> None:   # a choice in a By generation box (the tests)
            row = next(r for r in generation_rows() if r.person.name == name)
            state["vars"][row.person.id].set(label)
            chose_one(row)

        apply_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", load_family)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_folder_box = folder_box
        dialog._vf2_folder_var = folder_var        # kept: a dropped StringVar empties its box
        dialog._vf2_slot_list = slot_list
        dialog._vf2_state = state
        dialog._vf2_problem_var = problem_var
        dialog._vf2_apply_button = apply_button
        dialog._vf2_start = start
        dialog._vf2_choose = choose
        dialog._vf2_pick = pick
        dialog._vf2_generation_var = generation_var
        dialog._vf2_whole_var = whole_var
        dialog._vf2_show_generation = show_generation
        dialog._vf2_set_generation = set_generation
        dialog._vf2_random_generation = random_generation
        dialog._vf2_generation_rows = generation_rows
        dialog._vf2_generation_pick = generation_pick
        dialog._vf2_random_one = random_one
        dialog._vf2_tone_of = tone_of
        self._hold(dialog)
        return dialog

    # -- Add Earlier Deaths to Revive (called Revive Records in B210) -------

    def revive_records(self) -> tk.Toplevel | None:
        """Pick save folders, then record every family member who died before the patch (vf2_revive.backfill)."""
        folders = self._tool_save_folders(REVIVE_EARLIER_TITLE)
        if folders is None:
            return None
        if not folders:
            messagebox.showinfo(
                REVIVE_EARLIER_TITLE,
                f"No {TOOLS_GAME_TITLE} save folders were found in your Documents\\LDW folder.\n\n"
                "The game makes its save folder the first time it is played.",
            )
            return None
        dialog, frame = self._scrolling_dialog(REVIVE_EARLIER_TITLE)
        ttk.Label(frame, text="Choose the save folders to record:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                "Records each family member of the current generation who died before Revive was on, so Revive can "
                "bring them back: who they were, their looks, likes, career and the age they would return at (20 "
                "if they died at 20 or older, else the age they died at). Your saves, backups, logs and names are only read. Your backups "
                "are recorded even while the game runs; a running game's own saves wait until you quit it."
            ),
            wraplength=WRAP, justify="left",
        ).pack(anchor="w", pady=(4, 10))
        choices: list[tuple[Path, tk.BooleanVar]] = []
        for folder in folders:
            label = folder.name
            if vf2_save_backup.running_game_count(folder):
                label += "   (running: only its backups are recorded now)"
            var = tk.BooleanVar(value=vf2_save_backup.is_patcher_save_folder(folder.name))
            ttk.Checkbutton(frame, text=label, variable=var).pack(anchor="w", padx=(14, 0))
            choices.append((folder, var))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))

        def start() -> None:
            chosen = [folder for folder, var in choices if var.get()]
            if not chosen:
                messagebox.showinfo(REVIVE_EARLIER_TITLE, "Tick at least one save folder.", parent=dialog)
                return
            dialog.destroy()
            self._run_revive_records(chosen)

        ttk.Button(buttons, text="Record Selected", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=(8, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_choices = choices
        dialog._vf2_start = start
        self._hold(dialog)
        return dialog

    def _run_revive_records(self, folders: list[Path]) -> list:
        import vf2_revive

        def work():
            outcomes = []
            for folder in folders:
                try:
                    outcomes.append((folder, vf2_revive.backfill(folder), None))
                except (OSError, ValueError) as exc:
                    outcomes.append((folder, None, lp.shown_path(exc)))
            return outcomes

        outcomes = self._run_with_wait("Recording the family members who died…", work)
        self.status_var.set(f"{REVIVE_EARLIER_TITLE}: {len(outcomes)} save folder(s) read.")
        dialog, frame = self._scrolling_dialog(REVIVE_EARLIER_TITLE)
        for folder, result, error in outcomes:
            ttk.Label(frame, text=folder.name, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))
            problem = error or (result.error and f"nothing was changed: {result.error}")
            lines = [f"NOT recorded: {problem}"] if problem else []
            for t in (result.targets if result is not None and not problem else []):
                where = (f"Backup {t.folder.name[len('Backup '):]}: " if t.in_backup else "") + t.path.name[:-len(".dat")]
                state = {"written": "recorded", "set aside and written": "recorded (an unreadable record file was "
                         "kept beside it)", "unchanged": "already recorded"}.get(t.status, t.status)
                lines.append(f"{where}: {state}")
                lines += ["    " + line for line in vf2_revive.summary(t)]
            if not lines:
                lines.append("No family member of the current generation has died.")
            ttk.Label(frame, text="\n".join(lines), wraplength=WRAP, justify="left",
                      **({"foreground": "#a01010"} if problem else {})).pack(anchor="w", padx=(14, 0))
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(16, 0))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_outcomes = outcomes
        self._hold(dialog)
        return outcomes

    # -- Game Speed ---------------------------------------------------------

    def game_speed(self) -> tk.Toplevel | None:
        """Pick a save folder and a family, then Paused or Normal, written into the closed game's save (laid out as
        Rename Family)."""
        folders = self._tool_save_folders("Game Speed")
        if folders is None:
            return None
        folders = [folder for folder in folders
                   if any(s.state is not None for s in vf2_game_speed.read_slots(folder))]
        if not folders:
            messagebox.showinfo(
                "Game Speed",
                f"No {TOOLS_GAME_TITLE} family saves were found in your Documents\\LDW folder.\n\n"
                "The game makes a family's save the first time it saves that family.",
            )
            return None
        return self._show_speed_dialog(folders)

    def _show_speed_dialog(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Game Speed")
        ttk.Label(
            frame,
            text=(
                "Sets a family's game speed inside its save. The game must be closed: it saves by itself every 2 minutes and when you quit it, which "
                "would put the old speed back. The save folder is backed up first, into <save folder>\\Backups\\"
                "<date and time> Before Speed. Paused works as if you paused just before the game last saved; "
                "Normal as if you unpaused it now, so the paused time is never aged in."
            ),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        target_var = tk.StringVar(value="")
        problem_var = tk.StringVar()
        state: dict = {"slots": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_box, slot_list = scrolled_listbox(frame, height=5, width=60, exportselection=False)
        slot_box.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="New speed:").grid(row=3, column=0, sticky="w", pady=(8, 0))
        targets = ttk.Frame(frame)
        targets.grid(row=3, column=1, columnspan=2, sticky="w", pady=(8, 0))
        for name in vf2_game_speed.TARGETS:
            ttk.Radiobutton(targets, text=name, value=name, variable=target_var).pack(side="left", padx=(0, 14))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        set_button = ttk.Button(buttons, text="Set Speed")
        set_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        # The game speed in backups (ported from the Virtual Villagers patcher's Repair Saves & Logs; the owner,
        # v1.35.92: "ALLOW THE ABILITY IN REPAIR SAVES TO SET THE GAME SPEED IN BACKUPS TOO", and 2026-10-08: a
        # restored backup must never catch up on the time since it was made). Only backups' copies change.
        ttk.Separator(frame).grid(row=6, column=0, columnspan=3, sticky="we", pady=(14, 8))
        backup_speed_button = ttk.Button(frame, text="Set the speed in a backup…",
                                         command=lambda: self._backup_speed_dialog(dialog, folder(),
                                                                                   on_close=load_backups))
        backup_speed_button.grid(row=7, column=0, columnspan=3, sticky="w")
        pause_backups_var = tk.BooleanVar(value=False)
        pause_backups_box = ttk.Checkbutton(frame, variable=pause_backups_var)
        pause_backups_box.grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        picked_saves: list[Path] = []
        pick_row = ttk.Frame(frame)
        pick_row.grid(row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))
        pick_label = ttk.Label(pick_row, text="Set other saves to Paused: none chosen")
        pause_button = ttk.Button(frame, text="Set the saves to Paused")
        pause_button.grid(row=10, column=0, columnspan=3, sticky="w", pady=(6, 0))
        reconcile_var = tk.StringVar()      # the read-only reconciliation's one line (vf2_reconcile_view)
        ttk.Label(frame, textvariable=reconcile_var, wraplength=560, justify="left").grid(
            row=11, column=0, columnspan=3, sticky="w", pady=(8, 0))
        unpaused: list[Path] = []

        def show_picked() -> None:
            pick_label.configure(text=f"Set other saves to Paused: {len(picked_saves)} chosen"
                                 if picked_saves else "Set other saves to Paused: none chosen")
            wanted = (pause_backups_var.get() and unpaused) or picked_saves
            pause_button.configure(state="normal" if wanted else "disabled")

        def pick_saves() -> None:
            where = folder()
            start_in = where / vf2_save_backup.BACKUPS_FOLDER if where is not None else None
            where_to = {"initialdir": str(start_in)} if start_in is not None and start_in.is_dir() else {}
            chosen = filedialog.askopenfilenames(
                parent=dialog, title="Saves to set to Paused game speed",
                filetypes=[("Virtual Families 2 saves", "*.ldw")], **where_to)
            picked_saves[:] = [Path(p) for p in chosen]
            show_picked()

        ttk.Button(pick_row, text="Choose saves…", command=pick_saves).pack(side="left")
        pick_label.pack(side="left", padx=(8, 0))

        def load_backups() -> None:
            where = folder()
            unpaused[:] = []
            if where is not None:
                with contextlib.suppress(OSError):
                    unpaused[:] = self._run_with_wait("Looking for backed-up saves that are not paused…\n\n"
                                                      "Nothing is changed.",
                                                      lambda: vf2_game_speed.unpaused_backup_saves(where))
            pause_backups_var.set(bool(unpaused))
            if unpaused:
                pause_backups_box.configure(
                    text=f"Set the game speed to Paused in {len(unpaused)} backed-up save(s) of this folder that "
                         "are not paused (so a restored backup never catches up)")
                pause_backups_box.grid()
            else:
                pause_backups_box.grid_remove()
            has_backups = where is not None and bool(vf2_save_backup.list_backups(where))
            backup_speed_button.configure(state="normal" if has_backups else "disabled")
            show_picked()

        def pause_now() -> None:
            to_pause = list(unpaused if pause_backups_var.get() else []) + list(picked_saves)
            if not to_pause:
                return
            if not messagebox.askyesno(
                    "Game Speed",
                    f"Set the game speed to Paused in {len(to_pause)} save(s)?\n\nOnly the backups' copies change; "
                    "your own saves do not.", parent=dialog):
                return
            paused = self._run_with_wait("Setting the saves to Paused…",
                                         lambda: vf2_game_speed.pause_saves(to_pause))
            text = f"Game speed set to Paused in {len(paused.paused)} save(s)"
            if paused.already:
                text += f"; {len(paused.already)} already paused"
            if paused.skipped:
                text += "; left as they were: " + "; ".join(f"{p.name} ({why})" for p, why in paused.skipped)
            text += (". Each save was paused exactly as the game's own pause key pauses it (its game clock stopped "
                     "and its timers kept), as if you had paused and quit.")
            self.status_var.set(f"Game Speed: {len(paused.paused)} backed-up save(s) set to Paused.")
            messagebox.showinfo("Game Speed", text, parent=dialog)
            picked_saves[:] = []
            load_backups()

        pause_backups_var.trace_add("write", lambda *_a: show_picked())
        pause_button.configure(command=pause_now)

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def check(*_args) -> None:
            info = chosen_slot()
            reconcile_view.show(dialog, reconcile_var, folder(), reconcile_view.slot_of(folder(), info))
            target = target_var.get()
            if folder() is None:
                problem = "No save folder was found for this game."
            elif info is None or info.state is None:
                problem = info.problem if info is not None and info.problem else "Choose a family."
            elif info.problem:
                problem = info.problem
            elif not target:
                problem = "Choose Paused or Normal."
            elif info.state.label == target:
                problem = f"This family is {target} already."
            else:
                problem = ""
            problem_var.set(problem)
            set_button.configure(state="disabled" if problem else "normal")

        def picked(*_args) -> None:
            info = chosen_slot()
            if info is not None and info.state is not None and info.problem is None:
                target_var.set(vf2_game_speed.NORMAL_NAME if info.state.kind == "paused" else vf2_game_speed.PAUSED)
            check()

        def load_slots(*_args) -> None:
            slot_list.delete(0, "end")
            state["slots"] = []
            where = folder()
            if where is not None:
                state["slots"] = vf2_game_speed.read_slots(where)
                for info in state["slots"]:
                    slot_list.insert("end", info.label)
                first = next((n for n, info in enumerate(state["slots"])
                              if info.state is not None and not info.problem), None)
                if first is not None:
                    slot_list.selection_set(first)
            picked()
            load_backups()

        def start() -> None:
            info = chosen_slot()
            where = folder()
            target = target_var.get()
            check()
            if info is None or where is None or problem_var.get():
                return
            name = vf2_rename_family.shown(info.name)
            if not messagebox.askyesno(
                "Game Speed",
                f"Set \"{name}\" (Save {info.slot}) in {where.name} from {info.state.label} to {target}?\n\n"
                f"{UNPAUSE_WARNING if target == vf2_game_speed.NORMAL_NAME else ''}"
                "The save folder is backed up first.",
                parent=dialog,
            ):
                return
            try:
                result = self._run_with_wait(
                    "Setting the game speed…\n\nThe save folder is backed up first.",
                    lambda: vf2_game_speed.set_speed(where, info.slot, target),
                )
            except (vf2_game_speed.SpeedError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Game Speed: nothing was changed.")
                messagebox.showerror("Game Speed", lp.shown_path(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Game Speed: Save {info.slot} is now {result.after}.")
            self._log_history_links("Game Speed", where, [info.slot])
            messagebox.showinfo(
                "Game Speed",
                f"\"{name}\" is now {result.after} (Save {info.slot}, {where.name}); it was {result.before}.\n\n"
                f"The save was changed and read back.\n\nBackup: {result.backup.backup_folder}",
                parent=dialog,
            )
            load_slots()

        def choose(index: int) -> None:          # a click on a family (the tests)
            slot_list.selection_clear(0, "end")
            slot_list.selection_set(index)
            picked()

        set_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", picked)
        target_var.trace_add("write", check)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_folder_box = folder_box
        dialog._vf2_folder_var = folder_var        # kept: a dropped StringVar empties its box
        dialog._vf2_slot_list = slot_list
        dialog._vf2_target_var = target_var
        dialog._vf2_problem_var = problem_var
        dialog._vf2_set_button = set_button
        dialog._vf2_start = start
        dialog._vf2_choose = choose
        dialog._vf2_backup_speed_button = backup_speed_button
        dialog._vf2_pause_backups_var = pause_backups_var
        dialog._vf2_pause_backups_box = pause_backups_box
        dialog._vf2_picked_saves = picked_saves
        dialog._vf2_pick_saves = pick_saves
        dialog._vf2_pick_label = pick_label
        dialog._vf2_pause_button = pause_button
        dialog._vf2_pause_now = pause_now
        self._hold(dialog)
        return dialog

    def _backup_speed_dialog(self, parent, folder: Path | None, on_close=None) -> tk.Toplevel | None:
        """One backup of this save folder, a save in it and a game speed; Set the speed changes that backup's copy
        only (vf2_game_speed.set_backup_speed), never the saves the game plays (ported from the Virtual Villagers
        patcher's _backup_speed_dialog)."""
        backups = vf2_save_backup.list_backups(folder) if folder is not None else []
        if not backups:
            return None
        window, inner = self._scrolling_dialog("Game Speed: game speed in a backup")
        window.transient(parent)
        ttk.Label(inner, wraplength=560, justify="left", text=BACKUP_SPEED_INTRO).pack(anchor="w")

        def label(info) -> str:
            slots = ", ".join(f"Save {n}" for n in info.slots)
            return f"{info.label}" + (f" ({slots})" if slots else "")

        labels = [f"{i}. {label(info)}" for i, info in enumerate(backups, 1)]   # unique, newest first
        backup_var = tk.StringVar(value=labels[0])
        ttk.Label(inner, text="Backup:").pack(anchor="w", pady=(8, 0))
        backup_box = ttk.Combobox(inner, textvariable=backup_var, values=labels, state="readonly", width=70)
        backup_box.pack(anchor="w")
        save_var = tk.StringVar()
        ttk.Label(inner, text="Save:").pack(anchor="w", pady=(8, 0))
        save_box = ttk.Combobox(inner, textvariable=save_var, state="readonly", width=70)
        save_box.pack(anchor="w")
        speed_var = tk.StringVar(value=vf2_game_speed.SPEED_CHOICES["paused"])
        ttk.Label(inner, text="Game speed:").pack(anchor="w", pady=(8, 0))
        ttk.Combobox(inner, textvariable=speed_var, values=list(vf2_game_speed.SPEED_CHOICES.values()),
                     state="readonly", width=20).pack(anchor="w")
        saves: list = []

        def load_saves(*_args) -> None:
            info = backups[labels.index(backup_var.get())]
            saves[:] = vf2_game_speed.read_backup_slots(info.path)
            names = [slot.label for slot in saves]
            save_box.configure(values=names)
            save_var.set(names[0] if names else "")

        def apply() -> None:
            info = backups[labels.index(backup_var.get())]
            names = [slot.label for slot in saves]
            if save_var.get() not in names:
                messagebox.showinfo("Game Speed", f"Backup {info.label}:\nIt holds no slot saves.", parent=window)
                return
            number = saves[names.index(save_var.get())].slot
            target = speed_var.get()
            if not messagebox.askyesno(
                    "Game Speed",
                    f"Set the game speed of Save {number} in backup {info.label} to {target}?\n\n"
                    + (UNPAUSE_WARNING if target == vf2_game_speed.NORMAL_NAME else "")
                    + "Only the backup's copy changes; your own saves do not.", parent=window):
                return
            try:
                done = self._run_with_wait(
                    "Setting the game speed in the backup…",
                    lambda: vf2_game_speed.set_backup_speed(folder, info.path, target, number))
            except (vf2_game_speed.SpeedError, vf2_save_backup.BackupError, OSError) as exc:
                messagebox.showerror("Game Speed", f"The game speed was not changed. {lp.shown_path(exc)}", parent=window)
                return
            lines = [f"Backup {info.label}:"]
            lines += [f"{name}: {new} (was {old})" for name, old, new in done.changed]
            lines += [f"{name}: already {target}" for name in done.already]
            lines += [f"{name}: left as it is ({why})" for name, why in done.skipped]
            if len(lines) == 1:
                lines.append("It holds no slot saves.")
            lines.append("Your own saves were not changed.")
            self.status_var.set(f"Game Speed: backup {info.label} changed." if done.changed
                                else "Game Speed: nothing was changed.")
            messagebox.showinfo("Game Speed", "\n".join(lines), parent=window)
            load_saves()

        backup_box.bind("<<ComboboxSelected>>", load_saves)
        load_saves()
        buttons = ttk.Frame(inner)
        buttons.pack(anchor="w", pady=(12, 0))
        ttk.Button(buttons, text="Set the speed", command=apply).pack(side="left")

        def close() -> None:
            window.destroy()
            with contextlib.suppress(tk.TclError):
                parent.grab_set()               # the Game Speed window holds the patcher again
            if on_close is not None:
                on_close()                      # a backup set to Normal here is listed to pause again

        ttk.Button(buttons, text="Close", command=close).pack(side="left", padx=(8, 0))
        window.protocol("WM_DELETE_WINDOW", close)
        window._vf2_close = close
        window._vf2_backup_var = backup_var
        window._vf2_backup_labels = labels
        window._vf2_load_saves = load_saves
        window._vf2_save_var = save_var
        window._vf2_save_box = save_box
        window._vf2_speed_var = speed_var
        window._vf2_apply = apply
        self._hold(window)
        return window
