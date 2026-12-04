"""The Tools tab: Back Up Saves, Restore Saves, Copy Player Slot, Rename Family, Game Speed, Game Mechanics, the Family Tree Maker
(vf2_family_tree_window, its family read by vf2_genealogy), the Picture Maker (vf2_picture_maker), Game Text
(vf2_text_tool), Unicode Font (vf2_unicode_font) and the guide.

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
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import vf2_copy_slot
import vf2_delete_slot
import vf2_game_mechanics_window
import vf2_game_speed
import vf2_how_to_use
import vf2_last_names
import vf2_log_tools
import vf2_move_slot
import vf2_rename_family
import vf2_save_backup
import vf2_skin_tones
from vf2_tree_editor_tools import scrollable_frame

TOOLS_TITLE = "Virtual Families 2 Restoration/Addition Patcher"
# The Tools tab's box: the game its tools work on (the Virtual Villagers patcher's box names its game).
TOOLS_GAME_TITLE = vf2_save_backup.GAME_TITLE
# The Tools tab tool that records family members who died before Revive was on (Revive Records in B210; the same
# name in the Virtual Families 1 patcher; the owner, 2026-12-02: "rename to make it clearer").
REVIVE_EARLIER_TITLE = "Add Earlier Deaths to Revive"
WRAP = 640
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


def _who(info) -> str:
    """A family's name for Check Saves & Logs / Repair Saves & Logs (a save the game cannot load has none)."""
    return vf2_rename_family.shown(info.name) if info.name is not None else f"Save {info.slot}"


def _has_save(folder: Path, info) -> bool:
    """Check Saves & Logs / Repair Saves & Logs: the slot has a save file (whatever is wrong with it)."""
    return vf2_rename_family.save_path(folder, info.slot).is_file()


class ToolsTabMixin:
    """Everything the Tools tab does.  ``self`` is the VF2PatcherGUI window."""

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
        """A dialog whose content scrolls once it is taller than the screen."""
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
        self._link(family, "Game Text...", self.game_font_text).pack(side="left", padx=(18, 0))
        self._help_button(family, "game_font_text").pack(side="left", padx=(3, 0))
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
        # The Virtual Villagers patcher's Check Saves & Logs... and Repair Saves & Logs... links, on a row of their
        # own (as the Virtual Families 1 patcher's), and its "Check logs automatically" under them.
        checks = ttk.Frame(box)
        checks.grid(row=4, column=0, sticky="w", pady=(6, 0))
        self._link(checks, "Check Saves & Logs...", self.check_saves_and_logs).pack(side="left")
        self._help_button(checks, "check_logs").pack(side="left", padx=(3, 0))
        self._link(checks, "Repair Saves & Logs...", self.repair_saves_and_logs).pack(side="left", padx=(18, 0))
        self._help_button(checks, "repair_logs").pack(side="left", padx=(3, 0))
        check_logs_row = ttk.Frame(box)
        check_logs_row.grid(row=5, column=0, sticky="w", pady=(4, 0))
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
            text = "Save folders found: " + ", ".join(folder.name for folder in folders)
        self.saves_found_var.set(text)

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
        import vf2_game_mechanics_family
        folders = vf2_save_backup.find_save_folders(vf2_save_backup.documents_folder())
        window = vf2_game_mechanics_window.open_game_mechanics(
            self.root, vf2_game_mechanics_family.find_families(folders))
        self._game_mechanics_window = window
        return window

    # -- Picture Maker ------------------------------------------------------

    def picture_maker(self):
        """The Picture Maker (vf2_picture_maker): the family in a save, and family members made from parts, drawn
        as the game draws them and saved as clear PNGs. One at a time: a second click brings it to the front."""
        import vf2_family_tree_window as tree_window
        import vf2_picture_maker
        folders = vf2_save_backup.find_save_folders(vf2_save_backup.documents_folder())
        return vf2_picture_maker.open_picture_maker(self, folders, tree_window._guess_game_folder(self))

    # -- Game Font Text -----------------------------------------------------

    def game_font_text(self):
        """Game Font Text (vf2_text_tool): any text drawn in the game's own fonts and saved as a clear PNG. One at a
        time: a second click brings it to the front."""
        import vf2_family_tree_window as tree_window
        import vf2_text_tool
        return vf2_text_tool.open_text_tool(self, tree_window._guess_game_folder(self))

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
        window.resizable(False, False)
        frame = scrollable_frame(window, padding=16)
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
                outcome["error"] = str(exc) or exc.__class__.__name__

        def done() -> None:
            if thread.is_alive():
                shown.after(100, done)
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
        shown.after(100, done)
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
        window.columnconfigure(1, weight=1)
        window.rowconfigure(0, weight=1)
        keys = [key for key in vf2_how_to_use.keys()
                if not (key in SKIN_TONE_GUIDES and vf2_skin_tones.HELD_FOR_NEXT_RELEASE)]
        topics = tk.Listbox(window, width=30, exportselection=False)
        topics.grid(row=0, column=0, sticky="ns", padx=(12, 6), pady=12)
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
        page = tk.Text(window, wrap="word", state="disabled", padx=10, pady=8, font=("Segoe UI", 10))   # as VF1
        page.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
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
        ttk.Button(window, text="Close", command=window.destroy).grid(row=1, column=0, columnspan=2, sticky="e", padx=12, pady=(0, 12))
        window.bind("<Escape>", lambda _event: window.destroy())
        self._help_windows["*guide"] = window
        window._vf2_topics = topics
        window._vf2_page = page
        return window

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
                "Each folder is copied into a new dated folder inside it: <save folder>\\Backups\\Backup <date and "
                f"time>, with the patcher's own files for each save ({vf2_save_backup.DATA_FOLDER}). If the game is "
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
                    outcomes.append((folder, None, str(exc)))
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

    def _open_folder(self, path: Path) -> None:
        """Open a folder (a file's own folder) in Explorer, or say it is not there."""
        target = Path(path).expanduser()
        if target.is_file():
            target = target.parent
        if not target.is_dir():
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
        """Each slot the backup holds, with the family's name in the backup's own save."""
        names = {slot.slot: slot.name for slot in vf2_rename_family.read_slots(Path(info.path))}
        return {slot: vf2_rename_family.shown(names.get(slot)) for slot in info.slots}

    def _show_restore_window(self, folders: list[Path]) -> tk.Toplevel:
        dialog, frame = self._scrolling_dialog("Restore Saves")
        ttk.Label(frame, text="Choose a backup to restore:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=(
                "Newest first. The game must be closed: quit it from its own menu before restoring. Your saves as they "
                "are now are backed up first, as \"Backup <date> (before restore)\", so a restore can be undone."
            ),
            wraplength=700, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        listbox = tk.Listbox(frame, width=110, height=12, exportselection=False)
        listbox.pack(fill="both", expand=True)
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
                messagebox.showerror("Delete Backup", str(exc), parent=dialog)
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
            messagebox.showerror("Restore Saves", str(exc), parent=parent)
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
            messagebox.showerror("Restore Saves", str(exc), parent=parent)
            return False
        undo = (
            f"\n\nYour saves from before the restore are in:\n{result.before_restore.backup_folder}"
            if result.before_restore
            else ""
        )
        self.status_var.set(f"Restore Saves: {folder.name} restored from {info.label}.")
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
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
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
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=message, wraplength=640, justify="left").pack(anchor="w")
        box = ttk.Frame(frame)
        box.pack(fill="both", expand=True, pady=(8, 0))
        listing = tk.Text(box, width=96, height=16, wrap="none", font="TkDefaultFont")
        down = ttk.Scrollbar(box, orient="vertical", command=listing.yview)
        across = ttk.Scrollbar(box, orient="horizontal", command=listing.xview)
        listing.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        listing.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="we")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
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
                "up first, into <save folder>\\Backups\\Backup <date and time> (before copy). A slot with no save is "
                "empty, whatever the game's player list says. A slot that holds a family is replaced only after you "
                "answer Yes to a warning that names it; its files are moved into <save folder>\\Backups\\Replaced by "
                "copy <date and time> - Save <N> - <name>, never deleted.\n\n"
                "Move instead takes the family itself, keeping its name, to the other slot with everything tied to its "
                "slot -- its save and the game's previous save, Up to 28 Children, the outfit pictures, the Revive snapshots, the skin tones, the Names file, "
                "the Family History log and the Family Tree files -- and leaves its slot empty. You see every file "
                "before saying Yes; the folder is backed up first (before move), and the files the target slot held "
                "are kept in Backups\\Replaced by move <date and time> - Save <N> - <name>.\n\n"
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
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=3, column=1, columnspan=2, sticky="we", pady=(4, 2))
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
        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, columnspan=3, sticky="w", pady=(12, 0))
        copy_button = ttk.Button(buttons, text="Copy")
        copy_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
                messagebox.showerror(title, str(exc), parent=dialog)
                load_slots()
                return
            if result is None:
                self.status_var.set("Move Player Slot: nothing was moved.")
                return
            self.status_var.set(f"Move Player Slot: {result.name} moved from Save {result.source} to Save "
                                f"{result.target}.")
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
                messagebox.showerror(title, str(exc), parent=dialog)
                load_slots()
                return
            if result is None:
                self.status_var.set("Delete Player Slot: nothing was deleted.")
                return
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
                left = "\n".join(f"  {p.relative_to(where)}" for p in result.not_recycled[:25])
                more = f"\n  ...and {len(result.not_recycled) - 25} more" if len(result.not_recycled) > 25 else ""
                messagebox.showerror(
                    title,
                    f"{result.problem} {len(result.recycled)} file(s) are in the Recycle Bin; "
                    f"{len(result.not_recycled)} are still here:\n\n{left}{more}{notes}", parent=dialog)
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
                messagebox.showerror("Copy Player Slot", str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Copy Player Slot: {result.old_name} (Save {result.source}) copied to Save "
                                f"{result.target} as {result.new_name}.")
            lines = [f"\"{result.old_name}\" (Save {result.source}) is copied to Save {result.target} as "
                     f"\"{result.new_name}\" ({where.name}).",
                     f"{len(result.files)} file(s) written and read back; the settings file lists the new family."]
            if result.aside_folder is not None:
                lines.append(f"The files that were in Save {result.target} are kept in {result.aside_folder}.")
            for path, why in result.skipped:
                lines.append(f"Not copied: {path.name} ({why}).")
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
                "backed up first, into <save folder>\\Backups\\Backup <date and time> (before rename), and the "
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
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="New name:").grid(row=3, column=0, sticky="w", pady=(8, 0))
        name_entry = ttk.Entry(frame, textvariable=name_var, width=36)
        name_entry.grid(row=3, column=1, sticky="w", pady=(8, 0))
        counter = ttk.Label(frame, textvariable=counter_var)
        counter.grid(row=3, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        rename_button = ttk.Button(buttons, text="Rename")
        rename_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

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
                messagebox.showerror("Rename Family", str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Rename Family: {result.old_name} is now {result.new_name}.")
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
                     "up first, into <save folder>\\Backups\\Backup <date and time> (before repair).")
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
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(12, 0))
        go_button = ttk.Button(buttons, text="Repair Saves & Logs..." if repair else "Check")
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
            messagebox.showerror("Check Saves & Logs", str(exc), parent=parent)
            return None
        self._regrab(parent)
        self.status_var.set(f"Check Saves & Logs: {_who(info)}: {result.summary}")
        return self._show_log_report(parent, folder, info, result)

    def _show_log_report(self, parent: tk.Toplevel, folder: Path, info, result) -> tk.Toplevel:
        """The checker's report, in a scrollable read-only window."""
        window = tk.Toplevel(parent)
        window.title(f"Check Saves & Logs - {_who(info)} (Save {info.slot})")
        window.transient(parent)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=760, justify="left").pack(anchor="w")
        ttk.Label(
            frame,
            text=("OK: agrees with the save.  WRONG: confirmed wrong (\"repairable\" says whether Repair Saves & Logs "
                  "can put it right).  NOTE: a difference that is not proof of an error, or something left as it is on "
                  "purpose.  UNCHECKED: nothing to check it against, or it could not be read."),
            wraplength=760, justify="left",
        ).pack(anchor="w", pady=(4, 8))
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        text = tk.Text(body, wrap="word", width=110, height=30)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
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
        try:
            result = self._run_with_wait("Checking the logs…\n\nNothing is changed yet.",
                                         lambda: vf2_log_tools.check(folder, info.slot))
        except (vf2_log_tools.LogToolError, OSError) as exc:
            self._regrab(parent)
            self.status_var.set("Repair Saves & Logs: the logs could not be checked; nothing was changed.")
            messagebox.showerror("Repair Saves & Logs", str(exc), parent=parent)
            return None
        self._regrab(parent)
        if not result.repairs:
            self.status_var.set(f"Repair Saves & Logs: {_who(info)}: nothing to repair.")
            messagebox.showinfo(
                "Repair Saves & Logs",
                f"{_who(info)} (Save {info.slot}, {folder.name}): {result.summary}\n\nThere is nothing Repair Saves & "
                "Logs can put right. Check Saves & Logs shows every line. Nothing was changed.", parent=parent)
            return None
        return self._show_repair_checklist(parent, folder, info, result)

    def _show_repair_checklist(self, parent: tk.Toplevel, folder: Path, info, result) -> tk.Toplevel:
        window, frame = self._scrolling_dialog("Repair Saves & Logs")
        window.transient(parent)
        ttk.Label(frame, text=f"{folder.name}\n{_who(info)}: {result.summary}", font=("Segoe UI", 10, "bold"),
                  wraplength=640, justify="left").pack(anchor="w")
        ttk.Label(frame, text=("Tick what to repair. The save folder is backed up first, into <save folder>\\Backups\\"
                               "Backup <date and time> (before repair); if anything fails, every file is put back."),
                  wraplength=640, justify="left").pack(anchor="w", pady=(4, 8))
        ticks: list[tuple[str, tk.BooleanVar]] = []
        # The repairs of what is wrong, ticked; then what older records lack (the Virtual Villagers patcher's
        # retroactive additions), each kind ticked or not as its own default says (vf2_log_tools.KINDS).
        heading = False
        for fix in sorted(result.repairs, key=lambda f: f.addition):
            if fix.addition and not heading:
                heading = True
                ttk.Label(frame, text="Add what older records lack:", font=("Segoe UI", 9, "bold")).pack(
                    anchor="w", pady=(12, 0))
            var = tk.BooleanVar(master=window, value=fix.default)
            found = sum(1 for line in fix.lines if " -> " in line)
            text = f"{fix.title}: {found} found" if fix.addition and found else fix.title
            ttk.Checkbutton(frame, text=text, variable=var).pack(anchor="w", pady=(6, 0))
            ttk.Label(frame, text="\n".join(fix.lines), wraplength=620, justify="left").pack(anchor="w", padx=(22, 0))
            ticks.append((fix.id, var))
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=(14, 0))

        def close() -> None:
            window.destroy()
            self._regrab(parent)

        def start() -> None:
            ids = [fix_id for fix_id, var in ticks if var.get()]
            if not ids:
                messagebox.showinfo("Repair Saves & Logs", "Tick at least one thing to repair.", parent=window)
                return
            try:
                done = self._run_with_wait("Repairing…\n\nThe save folder is backed up first.",
                                           lambda: vf2_log_tools.repair(folder, info.slot, ids))
            except (vf2_log_tools.LogToolError, vf2_save_backup.BackupError, OSError) as exc:
                self._regrab(window)
                self.status_var.set("Repair Saves & Logs: nothing was repaired.")
                messagebox.showerror("Repair Saves & Logs", str(exc), parent=window)
                return
            self.status_var.set(f"Repair Saves & Logs: {_who(info)}: {len(done.done)} repair(s) done.")
            close()
            messagebox.showinfo("Repair Saves & Logs", vf2_log_tools.describe(done), parent=parent)

        ttk.Button(buttons, text="Repair", command=start).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=close).pack(side="left", padx=(8, 0))
        window._vf2_ticks = ticks  # type: ignore[attr-defined]
        window._vf2_start = start  # type: ignore[attr-defined]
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
        L = vf2_last_names
        dialog, frame = self._scrolling_dialog("Last Names")
        ttk.Label(
            frame,
            text=(
                "Virtual Families 2 has no last names of its own. With the Last Names patch on, every baby gets the "
                "family name by the rule below, an adopted child takes the family's last name, and a married-in "
                "spouse and a founder arrive with a random last name. Here you choose the rules, and give the family members already in your save "
                "their last names. A last name is added only when the whole name fits the 18 bytes a name keeps. "
                "The game must be closed. The save folder is backed up first, into <save folder>\\Backups\\Backup "
                "<date and time> (before last names); the save and every Family History record of each renamed "
                "person get the new name. Only living family members at home are renamed."
            ),
            wraplength=640, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        rule_var = tk.StringVar(value=L.DEFAULT_RULE)
        problem_var = tk.StringVar()
        state: dict = {"slots": [], "family": None, "rows": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        rules = ttk.LabelFrame(frame, text="The family's last name: babies get it", padding=6)
        rules.grid(row=3, column=0, columnspan=3, sticky="we", pady=(8, 0))
        for n, (key, label) in enumerate(L.RULES.items()):
            ttk.Radiobutton(rules, text=label + (" (the default)" if key == L.DEFAULT_RULE else ""), value=key,
                            variable=rule_var).grid(row=n // 2, column=n % 2, sticky="w", padx=(0, 18))
        people = ttk.LabelFrame(frame, text="The living family members", padding=6)
        people.grid(row=4, column=0, columnspan=3, sticky="we", pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=640, justify="left").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=3, sticky="w", pady=(12, 0))
        suggest_button = ttk.Button(buttons, text="Suggest by the rules")
        suggest_button.pack(side="left")
        apply_button = ttk.Button(buttons, text="Apply...")
        apply_button.pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
        own_labels = list(L.OWN_RULES.values())
        own_keys = list(L.OWN_RULES)

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def record() -> "vf2_last_names.Record":
            family = state["family"]
            base = L.read_record(family.folder, family.slot) if family else L.Record()
            own = {}
            for member, own_var, _last_var in state["rows"]:
                label = own_var.get()
                key = own_keys[own_labels.index(label)] if label in own_labels else ""
                if key:
                    own[member.key] = key
            return L.Record(rule_var.get(), own, base.whole, base.used, base.other)

        def chosen() -> dict:
            out = {}
            whole = record().whole
            for member, _own_var, last_var in state["rows"]:
                last = last_var.get().strip()
                if last == L.NO_LAST_NAME:
                    last = ""
                if last == L.CUSTOM:
                    continue
                if L.with_last(member.name, last, whole) != member.name:
                    out[member.key] = last
            return out

        def refresh_check(*_args) -> None:
            problem = None
            family = state["family"]
            if folder() is None:
                problem = "No save folder was found for this game."
            elif chosen_slot() is None:
                problem = "Choose a family."
            elif family is None:
                problem = state.get("error") or "This family could not be read."
            else:
                whole = record().whole
                for member, _own_var, last_var in state["rows"]:
                    last = last_var.get().strip()
                    if last in (L.NO_LAST_NAME, L.CUSTOM, ""):
                        continue
                    found = L.name_problem(member, last, whole)
                    if found and L.with_last(member.name, last, whole) != member.name:
                        problem = f"{member.name}: {found}"
                        break
            problem_var.set(problem or "")
            apply_button.configure(state="normal" if problem is None else "disabled")
            suggest_button.configure(state="normal" if family is not None else "disabled")

        def load_family(*_args) -> None:
            for child in people.winfo_children():
                child.destroy()
            state["family"], state["rows"], state["error"] = None, [], None
            info, where = chosen_slot(), folder()
            if info is not None and where is not None and not info.problem:
                try:
                    state["family"] = L.read_family(where, info.slot)
                except L.LastNamesError as exc:
                    state["error"] = str(exc)
            family = state["family"]
            if family is not None:
                rec = L.read_record(where, info.slot)
                rule_var.set(rec.family_rule)
                clash = L.indistinguishable(family.members)
                ttk.Label(people, text="Family member", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w")
                ttk.Label(people, text="Their children's last name", font=("Segoe UI", 9, "bold")).grid(
                    row=0, column=1, sticky="w", padx=(10, 0))
                ttk.Label(people, text="Last name", font=("Segoe UI", 9, "bold")).grid(row=0, column=2, sticky="w",
                                                                                     padx=(10, 0))
                for n, member in enumerate(family.members, start=1):
                    ttk.Label(people, text=f"{member.label}, {member.how}", wraplength=260, justify="left").grid(
                        row=n, column=0, sticky="w", pady=1)
                    own_var = tk.StringVar(value=L.OWN_RULES[rec.own.get(member.key, "")])
                    own_box = ttk.Combobox(people, textvariable=own_var, values=own_labels, state="readonly", width=40)
                    if member.key in clash or member.stored != member.name:   # the game could not tell them
                        own_box.configure(state="disabled")
                    own_box.grid(row=n, column=1, sticky="w", padx=(10, 0), pady=1)
                    last_var = tk.StringVar(value=L.last_of(member.name, rec.whole) or L.NO_LAST_NAME)
                    last_box = ttk.Combobox(people, textvariable=last_var, width=22,
                                            values=[L.NO_LAST_NAME, L.CUSTOM, *L.POOL])
                    if member.stored != member.name:
                        last_box.configure(state="disabled")
                    last_box.grid(row=n, column=2, sticky="w", padx=(10, 0), pady=1)

                    def custom(_event=None, var=last_var):
                        if var.get() == L.CUSTOM:
                            var.set("")
                    last_box.bind("<<ComboboxSelected>>", custom)
                    last_var.trace_add("write", refresh_check)
                    own_var.trace_add("write", refresh_check)
                    state["rows"].append((member, own_var, last_var))
                if not family.members:
                    ttk.Label(people, text="No living family member is at home.").grid(row=1, column=0, sticky="w")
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
            family = state["family"]
            if family is None:
                return
            got = L.proposed(family, record())
            for member, _own_var, last_var in state["rows"]:
                if member.stored == member.name:
                    last_var.set(got.get(member.key) or L.NO_LAST_NAME)
            refresh_check()

        def start() -> None:
            family, info, where = state["family"], chosen_slot(), folder()
            if family is None or info is None or where is None:
                return
            picks, rules_now = chosen(), record()
            lines = [f"{m.name} -> {L.with_last(m.name, picks[m.key], rules_now.whole)}"
                     for m in family.members if m.key in picks]
            text = (f"Keep the rules (babies' last names: {L.RULES[rules_now.family_rule]}) for Save {info.slot} in "
                    f"{where.name}")
            text += ", and rename:\n\n" + "\n".join(lines) + "\n\nThe save folder is backed up first." if lines else "?"
            if not messagebox.askyesno("Last Names", text, parent=dialog):
                return
            try:
                result = self._run_with_wait(
                    "Giving last names…\n\nThe save folder is backed up first.",
                    lambda: L.give_last_names(where, info.slot, picks, rules_now),
                )
            except L.NothingToDo as exc:
                messagebox.showinfo("Last Names", str(exc), parent=dialog)
                return
            except (L.LastNamesError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Last Names: nothing was changed.")
                messagebox.showerror("Last Names", str(exc), parent=dialog)
                load_family()
                return
            self.status_var.set(f"Last Names: {len(result.renames)} family member(s) renamed.")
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
        apply_button.configure(command=start)
        folder_box.bind("<<ComboboxSelected>>", load_slots)
        slot_list.bind("<<ListboxSelect>>", load_family)
        rule_var.trace_add("write", refresh_check)
        frame.columnconfigure(1, weight=1)
        folder_box.current(0)
        load_slots()
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog._vf2_folder_box = folder_box
        dialog._vf2_folder_var = folder_var        # kept: a dropped StringVar empties its box
        dialog._vf2_rule_var = rule_var
        dialog._vf2_state = state
        dialog._vf2_problem_var = problem_var
        dialog._vf2_apply_button = apply_button
        dialog._vf2_suggest = suggest
        dialog._vf2_start = start
        dialog._vf2_choose = choose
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
        dialog, frame = self._scrolling_dialog("Skin Tones")
        ttk.Label(
            frame,
            text=(
                "Choose each family member's skin tone, the one the Skin Tones patch draws in the game: "
                "Default/Base Game (the game's own skin) or S1 Porcelain to S10 Ebony; always free. The game must be "
                "closed: it writes the tones itself when it saves. The save folder is backed up first, into "
                "<save folder>\\Backups\\Backup <date and time> (before skin tones), and the family's Family "
                "History log notes each change."
            ),
            wraplength=560, justify="left",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        folder_var = tk.StringVar()
        problem_var = tk.StringVar()
        state: dict = {"slots": [], "family": None, "rows": []}

        ttk.Label(frame, text="Save folder:").grid(row=1, column=0, sticky="w")
        folder_box = ttk.Combobox(frame, textvariable=folder_var, values=[folder.name for folder in folders],
                                  state="readonly", width=48)
        folder_box.grid(row=1, column=1, columnspan=2, sticky="we", pady=2)
        ttk.Label(frame, text="Family:").grid(row=2, column=0, sticky="nw", pady=(4, 0))
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
        ttk.Label(frame, text="Skin tones:").grid(row=3, column=0, sticky="nw", pady=(8, 0))
        people = ttk.Frame(frame)
        people.grid(row=3, column=1, columnspan=2, sticky="we", pady=(8, 0))
        ttk.Label(frame, textvariable=problem_var, foreground="#a01010", wraplength=560, justify="left").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(4, 0))
        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        apply_button = ttk.Button(buttons, text="Apply")
        apply_button.pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def wanted() -> dict[int, int]:
            out: dict[int, int] = {}
            for member, box in state["rows"]:
                if box is None:
                    continue
                value = vf2_skin_tones.choice_value(box.get(), member.birth)
                if value is not None and value != member.tone:
                    out[member.slot] = value
            return out

        def refresh_check(*_args) -> None:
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
            apply_button.configure(state="normal" if problem is None and wanted() else "disabled")

        def load_family(*_args) -> None:
            for child in people.winfo_children():
                child.destroy()
            state["rows"] = []
            state["family"] = None
            info, where = chosen_slot(), folder()
            if info is not None and where is not None and info.problem is None:
                family = vf2_skin_tones.read_family(where, info.slot)
                state["family"] = family
                if family.problem is None:
                    for row, member in enumerate(family.members):
                        sex = "female" if member.gender == 1 else "male"
                        ttk.Label(people, text=f"{member.name} ({sex}, {member.age_years})").grid(
                            row=row, column=0, sticky="w", pady=1)
                        box = None
                        if member.editable:
                            box = ttk.Combobox(people, values=vf2_skin_tones.choices(member), state="readonly",
                                               width=22)
                            box.set(member.shown_tone)
                            box.bind("<<ComboboxSelected>>", refresh_check)
                            box.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=1)
                        else:
                            ttk.Label(people, text=vf2_skin_tones.NO_TONE_YET).grid(
                                row=row, column=1, sticky="w", padx=(8, 0), pady=1)
                        state["rows"].append((member, box))
            elif info is not None and info.problem:
                state["family"] = vf2_skin_tones.Family(where, info.slot, info.problem)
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
            changes = wanted()
            if info is None or where is None or family is None or family.problem or not changes:
                return
            by_slot = {member.slot: member for member, _box in state["rows"]}
            lines = [f"{by_slot[slot].name}: {vf2_skin_tones.tone_label(by_slot[slot].tone)} -> "
                     f"{vf2_skin_tones.tone_label(tone)}" for slot, tone in changes.items()]
            if not messagebox.askyesno(
                "Skin Tones",
                f"Change these skin tones in Save {info.slot} ({where.name})?\n\n" + "\n".join(lines)
                + "\n\nThe save folder is backed up first.",
                parent=dialog,
            ):
                return
            try:
                result = self._run_with_wait(
                    "Setting the skin tones…\n\nThe save folder is backed up first.",
                    lambda: vf2_skin_tones.set_tones(where, info.slot, changes),
                )
            except (vf2_skin_tones.SkinToneError, vf2_save_backup.BackupError, OSError) as exc:
                self.status_var.set("Skin Tones: nothing was changed.")
                messagebox.showerror("Skin Tones", str(exc), parent=dialog)
                load_family()
                return
            self.status_var.set(f"Skin Tones: {len(result.changes)} skin tone(s) changed in Save {result.slot}.")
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
                    outcomes.append((folder, None, str(exc)))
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
                "would put the old speed back. The save folder is backed up first, into <save folder>\\Backups\\Backup "
                "<date and time> (before speed change). Paused works as if you paused just before the game last saved; "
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
        slot_list = tk.Listbox(frame, height=5, width=60, exportselection=False)
        slot_list.grid(row=2, column=1, columnspan=2, sticky="we", pady=(4, 2))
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

        def folder() -> Path | None:
            index = folder_box.current()
            return folders[index] if 0 <= index < len(folders) else None

        def chosen_slot():
            picked = slot_list.curselection()
            return state["slots"][picked[0]] if picked else None

        def check(*_args) -> None:
            info = chosen_slot()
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
                messagebox.showerror("Game Speed", str(exc), parent=dialog)
                load_slots()
                return
            self.status_var.set(f"Game Speed: Save {info.slot} is now {result.after}.")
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
        self._hold(dialog)
        return dialog
