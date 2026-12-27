"""The Save Folder window (Tools tab): where a patched copy of Virtual Families 2 saves.

The owner, 2026-12-11: "Custom Save Folder Location for each of the games or all of them.  The default location =
Documents\\LDW\\(Game Name) but I would like players to have the ability to select their own locations."  The Virtual
Villagers Fun Patcher's src/vv_save_folder_window.py (laptop/custom-save-folder, 5f102974e), through the Virtual
Families 1 patcher's patcher/vf1_save_folder_window.py, with this game's names ("all patchers MUST use the SAME
APPROACH!").  Per patched copy, the player picks a folder that stands in for
Documents; the game then saves in <folder>\\LDW\\<game name>.  The choice is "VF2 Save Folder.txt" in the copy's
patcher files folder (src/vf2_save_folder.py), read by "VF2 Save Folder.dll" when the game starts: changing it
needs no re-patch.

A switch (to a folder, back to Documents, or to another folder) copies EVERYTHING the copy keeps (the save folder
with everything in it, and its earlier Save Folder Backups: vf2_save_folder.inventory) to the new root and checks
every file (size and SHA-256) before the choice file is written, with previous=<the root used before> (the owner,
2026-12-11, and 2026-12-12: "how about existing files and backups and everythng? i want that too!").  Files already
there and identical are left as they are; different ones of the same name: ONE question per switch ("Ask each
time"); either way they are first backed up to <new root>\\LDW\\Save Folder Backups\\<game> <date time>.  Nothing is
ever moved or deleted: the folder in use stays as it was, as a backup.  Copy Everything Here Now runs the same copy
again, from the previous= root to the one in use, without switching.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import scroll_both
import vf2_save_backup
import vf2_save_folder as sf

TITLE = "Save Folder"
# The button that copies everything from the copy's earlier save root again, without switching (the owner,
# 2026-12-12); a line of the Translations template, `patch/save_folder.copy_now`
# (runtime/tools/gen_vf2_patch_strings.py, save_folder_word_rows).
COPY_NOW = "Copy Everything Here Now"
COPY_NOW_NAME = "save_folder.copy_now"
NEWER_SHOWN = 10        # newer files in Documents named in the question


def label(name: str, english: str) -> str:
    """A line of this window in the translation chosen in the Translations window, else the English."""
    import vf2_translations
    return vf2_translations.patcher_text("vf2")(name, english)


def known_roots(documents: Path | None) -> list[Path]:
    """Documents and every save root the player picked: where earlier Save Folder Backups of a copy may be."""
    return ([documents] if documents is not None else []) + sf.remembered_roots()


def describe(exe: Path, documents: Path | None) -> str:
    choice = sf.read_choice(exe)
    folder = sf.save_folder_for(exe, documents)
    where = str(folder) if folder is not None else "(Windows did not report your Documents folder)"
    if not choice.usable:
        return (f"{where}\n(The copy's choice file cannot be read, so the game saves in Documents. Choose a folder "
                "or Use Default to write it again.)")
    if choice.root is None:
        return f"{where}\n(the default: Documents)"
    problem = sf.last_problem(exe)
    return f"{where}\nLast problem: {problem}" if problem else where


def game_running(exe: Path) -> bool:
    """Whether this copy's executable is running (a switch is made only while the game is closed)."""
    try:
        found = vf2_save_backup.WindowsProcesses().find_game(sf.exe_stem(exe))
    except (OSError, AttributeError, vf2_save_backup.BackupError):
        return False
    return any(str(name).casefold() == exe.name.casefold() for _pid, name in found)


def ask_about_clashes(app, plan: sf.SwitchPlan, cancel: str = "Cancel: switch nothing.") -> str | None:
    """The one question of a switch (or of Copy Everything Here Now) whose target already holds different files of
    the same name (the owner's "Ask each time"): KEEP_COPIED, KEEP_EXISTING, or None to do nothing."""
    answer = messagebox.askyesnocancel(
        TITLE,
        f"The new folder already holds {len(plan.clashes)} file(s) with the same names as this copy's files:\n\n"
        + "\n".join(sf.clash_lines(plan)) + "\n\n"
        f"Either way, the files already there are first backed up to:\n{plan.backup}\n\n"
        "Yes: use the saves being copied from the folder in use (they replace those files).\n"
        "No: keep the ones already in the new folder (the game will use those).\n"
        + cancel,
        icon="warning", default="cancel", parent=app)
    if answer is None:
        return None
    return sf.KEEP_COPIED if answer else sf.KEEP_EXISTING


def change(app, exe: Path, root: str | None, remember: Callable[[Path], None]) -> bool:
    """Switch the copy's save root (None: the default).  Everything in the folder in use is copied to the new one
    and verified first (the owner, 2026-12-11); only then is the choice file written.  True when it was."""
    documents = sf.documents_folder()
    old_folder = sf.save_folder_for(exe, documents)
    old_choice = sf.read_choice(exe)
    files = sf.patcher_files_folder(exe)
    if not sf.ships_companion(exe):
        messagebox.showerror(TITLE, "This copy was patched by an older patcher. Patch it again with this "
                                    "version first, then choose its save folder.", parent=app)
        return False
    if game_running(exe) or (old_folder is not None and vf2_save_backup.running_game_count(old_folder) > 0):
        messagebox.showerror(TITLE, "Close the game first: the save folder can only be switched while it is "
                                    "closed.", parent=app)
        return False
    new_root: Path | None = None
    if root is not None:
        try:
            new_root, warnings = sf.check_root(root, game_folders=[exe.parent])
        except sf.SaveRootError as exc:
            messagebox.showerror(TITLE, str(exc), parent=app)
            return False
        if warnings and not messagebox.askokcancel(TITLE, "\n\n".join(warnings), parent=app):
            return False
    new_base = new_root if new_root is not None else documents
    if new_base is None:
        messagebox.showerror(TITLE, "Windows did not report where your Documents folder is.", parent=app)
        return False
    new_folder = new_base / sf.LDW / sf.exe_stem(exe)
    if old_folder is None or os.path.normcase(str(new_folder)) == os.path.normcase(str(old_folder)):
        sf.write_choice(files, new_root, old_choice.previous, sf.notice_for(exe.parent))
        sf.switch_log(exe, [f"Save root set to {new_root or 'Documents'} (nothing to copy)."])
        if new_root is not None:
            remember(new_root)
        return True
    try:
        # Saves the game made in Documents while the folder in use could not be used are never left behind.
        documents_copy = documents / sf.LDW / sf.exe_stem(exe) if documents is not None else None
        newer = (sf.newer_fallback_saves(old_folder, documents_copy) if documents_copy is not None
                 and os.path.normcase(str(new_folder)) != os.path.normcase(str(documents_copy)) else None)
        if newer is not None and newer.mixed:
            names = [str(relative) for relative in newer.files[:NEWER_SHOWN]]
            if len(newer.files) > NEWER_SHOWN:
                names.append(f"... (+{len(newer.files) - NEWER_SHOWN})")
            go = messagebox.askyesno(
                    TITLE, f"While {old_folder.parent.parent} could not be used, the game saved this copy in Documents "
                    f"instead. {len(newer.files)} file(s) in {documents_copy} are newer than in {old_folder}, but other "
                    f"files are newer in {old_folder}, so neither folder has the newest of everything:\n\n"
                    + "\n".join(names) + "\n\n"
                    f"Switch anyway? Only the files in {old_folder} are copied. The newer ones above stay in Documents, "
                    f"untouched. To keep one of them, answer No and copy it into {old_folder} yourself first.",
                    icon="warning", default="no", parent=app)
            sf.switch_log(exe, [f"Switch to {new_folder} {'goes on' if go else 'cancelled'}: these files in "
                                f"{documents_copy} are newer than in {old_folder} and stay there: "
                                + "; ".join(map(str, newer.files))])
            if not go:
                return False
        elif newer is not None:
            sf.switch_log(exe, [f"Switch to {new_folder} refused: {documents_copy} holds files newer than "
                                f"{old_folder} (newest {newer.newest}), saved while the chosen folder could not be used."])
            messagebox.showerror(
                TITLE, f"While {old_folder.parent.parent} could not be used, the game saved this copy in Documents instead. "
                f"Those saves ({documents_copy}, newest {newer.newest}) are newer than the ones in {old_folder}, so switching "
                "now would leave them behind.\n\nFirst choose Use Default (Documents) and answer No to keep the newer "
                "files already in Documents; then choose the new folder.", parent=app)
            return False
        plan = sf.plan_switch(old_folder, new_folder, other_roots=known_roots(documents))
    except sf.SwitchError as exc:
        sf.switch_log(exe, [f"Switch to {new_folder} stopped: {exc}"])
        messagebox.showerror(TITLE, str(exc), parent=app)
        return False
    keep = sf.KEEP_COPIED
    if plan.clashes:
        keep = ask_about_clashes(app, plan)
        if keep is None:
            sf.switch_log(exe, [f"Switch to {new_folder} cancelled: {len(plan.clashes)} file(s) already there."])
            return False
    try:
        result = sf.apply_switch(plan, keep, log=lambda lines: sf.switch_log(exe, lines))
    except (sf.SwitchError, OSError) as exc:
        messagebox.showerror(TITLE, str(exc), parent=app)
        return False
    # Written LAST, only after every copy verified; previous= is the root that was in use ("" = Documents).
    previous = str(old_choice.root) if old_choice.usable and old_choice.root is not None else ""
    sf.write_choice(files, new_root, previous, sf.notice_for(exe.parent))
    sf.switch_log(exe, [f"Save root set to {new_root or 'Documents'}; the game now saves in {new_folder}."])
    if new_root is not None:
        remember(new_root)
    messagebox.showinfo(TITLE, "\n\n".join(result_lines(result, old_folder, new_folder)), parent=app)
    return True


def result_lines(result: sf.SwitchResult, old_folder: Path, new_folder: Path) -> list[str]:
    """What the player is told after a switch, in plain words."""
    lines = [f"The game now saves in {new_folder}.",
             f"Copied and checked {len(result.copied)} file(s) from {old_folder.parent}: the saves and their "
             "backups, the patcher's files for this copy, and the earlier Save Folder Backups. The originals are "
             "still there, untouched."]
    if result.same:
        lines.append(f"{len(result.same)} file(s) were already there, identical.")
    if result.kept:
        lines.append(f"Kept {len(result.kept)} file(s) that were already in the new folder: the game will use "
                     "those, not the ones from the folder it used before.")
    if result.backup is not None:
        lines.append(f"The older copies of the files that were already there are in {result.backup}.")
    return lines


def copy_now(app, exe: Path) -> bool:
    """Copy Everything Here Now: the same copy as a switch, from the copy's earlier save root to the one in use,
    without switching (for files made in the old folder later).  The same rules: the game closed, ONE question for
    files already here that differ, those backed up first, every copy verified, nothing deleted, all logged.  The
    choice file is not touched.  True when something was copied."""
    documents = sf.documents_folder()
    choice = sf.read_choice(exe)
    if not choice.usable:
        messagebox.showerror(TITLE, "This copy's save folder setting cannot be read. Choose its folder again "
                                    "first.", parent=app)
        return False
    previous = choice.previous
    if previous is None and choice.root is not None:
        previous = ""                       # chosen before the patcher recorded it: the copy used Documents
    current_base = choice.root if choice.root is not None else documents
    previous_base = (Path(previous) if previous else documents) if previous is not None else None
    if current_base is None or previous_base is None or \
            os.path.normcase(str(previous_base)) == os.path.normcase(str(current_base)):
        messagebox.showinfo(TITLE, "No earlier save folder is known for this copy, so there is nothing to copy "
                                   "here.", parent=app)
        return False
    source = previous_base / sf.LDW / sf.exe_stem(exe)
    destination = current_base / sf.LDW / sf.exe_stem(exe)
    if game_running(exe) or vf2_save_backup.running_game_count(destination) > 0:
        messagebox.showerror(TITLE, "Close the game first: files can only be copied while it is closed.",
                             parent=app)
        return False
    try:
        plan = sf.plan_switch(source, destination, other_roots=known_roots(documents))
    except sf.SwitchError as exc:
        sf.switch_log(exe, [f"Copy Everything Here Now stopped: {exc}"])
        messagebox.showerror(TITLE, str(exc), parent=app)
        return False
    if not plan.files:
        sf.switch_log(exe, [f"Copy Everything Here Now from {previous_base}: nothing new "
                            f"({len(plan.same)} file(s) already here, identical)."])
        messagebox.showinfo(TITLE, f"Everything from {source.parent} is already here.", parent=app)
        return False
    keep = sf.KEEP_COPIED
    if plan.clashes:
        keep = ask_about_clashes(app, plan, "Cancel: copy nothing.")
        if keep is None:
            sf.switch_log(exe, [f"Copy Everything Here Now from {previous_base} cancelled: "
                                f"{len(plan.clashes)} file(s) already here."])
            return False
    try:
        result = sf.apply_switch(plan, keep, log=lambda lines: sf.switch_log(
            exe, [f"Copy Everything Here Now: {line}" for line in lines]))
    except (sf.SwitchError, OSError) as exc:
        messagebox.showerror(TITLE, str(exc).replace("The switch stopped", "The copy stopped").replace(
            "so the save folder was NOT changed: the game keeps using", "so it is not complete; the game still uses"),
            parent=app)
        return False
    lines = [f"Copied and checked {len(result.copied)} file(s) from {source.parent} into {destination.parent}. "
             "The originals are still there, untouched."]
    if result.same:
        lines.append(f"{len(result.same)} file(s) were already here, identical.")
    if result.kept:
        lines.append(f"Kept {len(result.kept)} file(s) that were already here.")
    if result.backup is not None:
        lines.append(f"The older copies of the files that were already here are in {result.backup}.")
    messagebox.showinfo(TITLE, "\n\n".join(lines), parent=app)
    return True


def open_save_folder(app, exe: Path | None = None, remember: Callable[[Path], None] | None = None) -> tk.Toplevel:
    """The window, for the patched copy `exe` (None: the player browses to one)."""
    remember = remember or (lambda root: None)
    dialog = tk.Toplevel(app)
    dialog.title(TITLE)
    dialog.transient(app)
    frame = scroll_both.scroll_window(dialog, padding=16)   # both bars, resizable (the owner, 2026-12-12)
    ttk.Label(
        frame,
        text=("Where this patched copy of the game saves. The folder you choose stands in for Documents: the game "
              "makes LDW\\<game name> inside it, as it does in Documents. Each patched copy has its own choice; "
              "nothing chosen means Documents, as the unpatched game. Switching copies everything this copy "
              "keeps -- its saves and their backups, the patcher's files for it, earlier Save Folder Backups -- "
              "to the new folder, checking every file; the originals stay where they are. Copy Everything Here "
              "Now copies again from the earlier folder, for files made there since. If the folder cannot "
              "be used when the game starts (a drive that is not plugged in), the game saves in Documents for that "
              "session and says so once.\n\n"
              "A OneDrive folder works too, but cloud syncing can lock a save file for a moment while it uploads."),
        wraplength=560, justify="left",
    ).pack(anchor="w")
    exe_var = tk.StringVar(master=dialog, value=str(exe) if exe else "")
    row = ttk.Frame(frame)
    row.pack(fill="x", pady=(12, 0))
    ttk.Label(row, text="Patched game:").pack(side="left")
    ttk.Entry(row, textvariable=exe_var, width=60).pack(side="left", padx=(6, 0), fill="x", expand=True)
    where = ttk.Label(frame, text="", wraplength=560, justify="left")

    def current() -> Path | None:
        text = exe_var.get().strip()
        path = Path(text) if text else None
        return path if path is not None and path.is_file() and path.suffix.lower() == ".exe" else None

    def refresh(*_args) -> None:
        path = current()
        where.configure(text="Saves are in: " + (describe(path, sf.documents_folder()) if path
                                                 else "(choose a patched game's .exe)"))

    def browse() -> None:
        chosen = filedialog.askopenfilename(parent=dialog, title="The patched game",
                                            filetypes=(("Games", "*.exe"),))
        if chosen:
            exe_var.set(chosen)

    def pick() -> None:
        path = current()
        if path is None:
            return
        chosen = filedialog.askdirectory(parent=dialog, title="The folder that stands in for Documents",
                                         mustexist=False)
        if chosen and change(dialog, path, chosen, remember):
            refresh()

    def default() -> None:
        path = current()
        if path is not None and change(dialog, path, None, remember):
            refresh()

    def copy_here() -> None:
        path = current()
        if path is not None and copy_now(dialog, path):
            refresh()

    def open_folder() -> None:
        path = current()
        folder = sf.save_folder_for(path) if path else None
        if folder is None:
            return
        if not folder.is_dir():
            messagebox.showinfo(TITLE, f"{folder} does not exist yet: the game makes it the first time it saves.",
                                parent=dialog)
            return
        os.startfile(folder)  # noqa: S606 -- the player's own folder, in Explorer

    ttk.Button(row, text="Browse...", command=browse).pack(side="left", padx=(6, 0))
    where.pack(anchor="w", pady=(12, 0))
    buttons = ttk.Frame(frame)
    buttons.pack(anchor="w", pady=(12, 0))
    ttk.Button(buttons, text="Change...", command=pick).pack(side="left")
    ttk.Button(buttons, text="Use Default (Documents)", command=default).pack(side="left", padx=(8, 0))
    ttk.Button(buttons, text="Open Save Folder", command=open_folder).pack(side="left", padx=(8, 0))
    ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="left", padx=(8, 0))
    # Copy Everything Here Now, on a row of its own: its words (translated, they may be longer) always fit.
    copy_row = ttk.Frame(frame)
    copy_row.pack(anchor="w", pady=(8, 0))
    copy_button = ttk.Button(copy_row, text=label(COPY_NOW_NAME, COPY_NOW), command=copy_here)
    copy_button.pack(side="left")
    dialog._vf2_copy_now = copy_button  # type: ignore[attr-defined]
    exe_var.trace_add("write", refresh)
    refresh()
    dialog._vf2_exe_var = exe_var  # type: ignore[attr-defined]   # kept: a dropped StringVar empties its box
    return dialog
