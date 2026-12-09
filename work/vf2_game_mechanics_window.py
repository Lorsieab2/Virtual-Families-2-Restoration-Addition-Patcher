"""The Game Mechanics window (the Tools tab's "Game Mechanics..." link): Virtual Families 2's hidden rules.

Laid out as the Virtual Villagers patcher's Game Mechanics window: an intro, the line that explains the labels, a
button for each group at the top, then the page in a read-only Text box with its own scroll bar that takes the rest
of the resizable window, each group under its heading and every line a bullet.  Each line carries its label right
after the bullet -- VERIFIED-E, VERIFIED-C or UNCONFIRMED (src/vf2_game_mechanics.py) -- in capitals and in its
own colour, so it is always visible.  Times are real times at the game's normal speed.

It only reads the save of the family chosen at the top (for the Family members group,
src/vf2_game_mechanics_family.py) and writes no save, install, log or data file, so it may be open while the game
runs.  Browse... keeps the game's exe it picks in the patcher's own settings file (`save_exes`), never in the save.

LIVE (the Virtual Villagers Fun Patcher's, src/vv_game_mechanics_window.py; docs/game-mechanics/spec.md section 26):
  * A Family members line naming a real moment still to come (Fact.due) shows a countdown right after its date.
    ONE timer (TICK_MS) ticks every countdown and drives Auto-refresh; it reads no file.
  * Refresh reads the families (`find`) and the chosen save again, keeping the family and the scroll position.
  * Auto-refresh (off by default) refreshes every AUTO_REFRESH_SECONDS.
  * The line under the family says when the save was last written; when the game for it is running (found
    read-only in the list of running programs) it says the values are from that last save -- the game saves on a
    clean quit and by its 2-minute autosave.
  * Browse... beside the family picks the game's exe, kept per save folder (SETTINGS_KEY).
  * Closing cancels the timer and every callback the window scheduled before it is destroyed.
`clock`, `PROCESSES` and `ask_exe` are module names so the tests can give a fake clock, a fake process list and a
fake file dialog.
"""
from __future__ import annotations

import contextlib
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import vf2_game_mechanics as gm
from vf2_tree_editor_tools import TOOL_HEADING_SPACING, tool_fonts, tool_text
from vf2_scrollbars import window_page

TITLE = gm.TITLE
WIDTH, HEIGHT = 900, 720
MIN_WIDTH, MIN_HEIGHT = 600, 600
# 3, not 4: in 4 columns the group links (15 before the store groups, 25 now) need 690 pixels or more, more than the window has at its smallest (600 less the
# 12-pixel padding each side); in 3 they need 511 (tests/test_game_mechanics.py).
LINKS_PER_ROW = 3
PADDING = 12
LABEL_COLOURS = {gm.VERIFIED_E: "#1b6e20", gm.VERIFIED_C: "#245a9a", gm.UNCONFIRMED: "#b00020"}   # as VF1's page
NOTE_RED = LABEL_COLOURS[gm.UNCONFIRMED]
TICK_MS = 1000                  # the one timer: every countdown, and Auto-refresh
AUTO_REFRESH_SECONDS = 30
AUTO_REFRESH = "Auto-refresh every 30 seconds"
RUNNING_RED = NOTE_RED
# How often the game writes its save on its own (the Chance and timer index's autosave row, VERIFIED-E).
AUTOSAVE_EVERY = "every 2 real-life minutes"
SETTINGS_KEY = "game_mechanics_exes"

clock = time.time               # real now (Unix seconds); the tests replace it
PROCESSES = None                # a vf2_save_backup.ProcessController; None: Windows' own list


NO_FAMILY = "No family save was found in the save folders, so there is nobody to list."


def family_page(family) -> list[gm.Fact]:
    """The Family members group for `family` (a vf2_game_mechanics_family.Family, or None for none found)."""
    import vf2_game_mechanics_family as people
    if family is None:
        return [gm.Fact(gm.FAMILY, NO_FAMILY, gm.VERIFIED_C, "src/vf2_game_mechanics_window.py")]
    return people.facts(family.path)


def chosen_exe(store, folder: Path) -> Path | None:
    """The game exe chosen with Browse... for `folder`, from `store` (the settings' {save folder: exe})."""
    value = store.get(str(folder)) if isinstance(store, dict) else None
    return Path(value) if isinstance(value, str) and value else None


def _ask_exe(parent, folder: Path, current: Path | None) -> str:
    start = current.parent if current is not None and current.parent.is_dir() else Path.home()
    return filedialog.askopenfilename(
        parent=parent, title=f"The game that saves into {folder.name}",
        initialdir=str(start), initialfile=f"{folder.name}.exe",
        filetypes=[("Programs", "*.exe"), ("All files", "*.*")])


ask_exe = _ask_exe


def game_running(save_folder: Path, exe: Path | None = None, processes=None) -> bool:
    """Whether the game that saves into `save_folder` is running: a program whose name, cut at its first dot, is the
    save folder's (the game names its save folder so), or the exe chosen with Browse..., in the list of running
    programs.  Only looks: nothing is opened, paused or closed."""
    import vf2_save_backup as sb
    try:
        controller = processes if processes is not None else (PROCESSES or sb.WindowsProcesses())
        if controller.find_game(Path(save_folder).name):
            return True
        if exe is not None:
            name = Path(exe).name
            found = controller.find_game(sb.exe_save_folder_name(name))
            return any(str(found_name).casefold() == name.casefold() for _pid, found_name in found)
        return False
    except (OSError, sb.BackupError, AttributeError, ValueError, TypeError):
        return False


def save_status(save: Path | None, running: bool) -> str:
    """The line at the top of the page: when the save was last written, and whether the values may be behind."""
    if save is None:
        return ""
    try:
        written = gm.moment(Path(save).stat().st_mtime)
    except OSError:
        return f"The save {Path(save).name} could not be read."
    if running:
        return (f"The game is running: values are from the last save at {written}. The game saves when it is "
                f"closed normally and {AUTOSAVE_EVERY} by its autosave (real time, the same at every speed; see "
                f"{gm.INDEX}).")
    return f"The save was last written {written}."


def open_game_mechanics(parent: tk.Misc, families=(), find=None, exes=None, save_exes=None) -> tk.Toplevel:
    """Open the window over `parent` and return it.  `families` (vf2_game_mechanics_family.find_families) are the
    families the chooser at the top offers; the Family members group lists the chosen one's people.  `find` (a
    callable giving the families again) is what Refresh reads; `exes` ({save folder: exe}) are Browse...'s choices,
    written to the patcher's settings file by `save_exes(exes)`."""
    families = list(families)
    exes = exes if isinstance(exes, dict) else {}
    window = tk.Toplevel(parent)
    window.title(TITLE)
    with contextlib.suppress(tk.TclError):
        window.transient(parent)
    width = min(WIDTH, max(MIN_WIDTH, window.winfo_screenwidth() - 80))
    height = min(HEIGHT, max(MIN_HEIGHT, window.winfo_screenheight() - 120))
    window.geometry(f"{width}x{height}")
    window.minsize(MIN_WIDTH, MIN_HEIGHT)
    window.resizable(True, True)

    # A page at least as big as its controls need: a window smaller than that (a small screen, a larger Windows
    # display scaling) scrolls to the rest instead of cutting a control off.
    outer = window_page(window, padding=PADDING)
    top = ttk.Frame(outer)
    top.pack(fill="x")
    intro = ttk.Label(top, text=gm.INTRO, wraplength=width - 60, justify="left")
    intro.pack(anchor="w")
    note = ttk.Label(top, text=gm.LABEL_NOTE, wraplength=width - 60, justify="left", foreground=NOTE_RED)
    note.pack(anchor="w", pady=(4, 8))
    top.bind("<Configure>", lambda event: (intro.configure(wraplength=max(200, event.width - 8)),
                                           note.configure(wraplength=max(200, event.width - 8))))
    chooser = ttk.Frame(outer)
    chooser.pack(fill="x", pady=(0, 6))
    ttk.Label(chooser, text="Family:").pack(side="left")
    family_box = ttk.Combobox(chooser, state="readonly", values=[f.label for f in families] or [NO_FAMILY])
    browse = ttk.Button(chooser, text="Browse...")
    browse.pack(side="right", padx=(6, 0))
    family_box.pack(side="left", fill="x", expand=True, padx=(6, 0))
    family_box.current(0)
    status = ttk.Label(outer, text="", justify="left", wraplength=width - 60)
    status.pack(fill="x", anchor="w", pady=(0, 6))
    outer.bind("<Configure>", lambda event: status.configure(wraplength=max(200, event.width - 8)), add="+")
    links = ttk.Frame(outer)
    links.pack(fill="x", pady=(0, 6))
    buttons = ttk.Frame(outer)
    buttons.pack(side="bottom", fill="x", pady=(8, 0))
    body = ttk.Frame(outer)
    body.pack(fill="both", expand=True)

    # The tool windows' fonts (the VF1 patcher's, as the Virtual Villagers patcher's): Segoe UI 10, headings 12 bold,
    # labels 9 bold.
    fonts = tool_fonts(window)
    page = tool_text(body, wrap="word", padx=8, pady=8, cursor="arrow", borderwidth=1, relief="solid")
    scroll = ttk.Scrollbar(body, orient="vertical", command=page.yview)
    page.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    page.pack(side="left", fill="both", expand=True)

    page.tag_configure("heading", font=fonts["heading"], **TOOL_HEADING_SPACING)
    page.tag_configure("line", lmargin1=8, lmargin2=28, spacing3=2)
    page.tag_configure("sub", lmargin1=28, lmargin2=48, spacing3=1)
    for label, colour in LABEL_COLOURS.items():
        page.tag_configure(label, foreground=colour, font=fonts["label"])

    marks: dict[str, str] = {}
    rules = gm.facts()
    jobs: dict[str, str] = {}                   # every callback the window has scheduled, by name
    live = {"last_refresh": clock(), "closed": False, "countdowns": [], "running": False}
    auto_var = tk.BooleanVar(master=window, value=False)       # Auto-refresh: off by default

    def chosen():
        index = family_box.current()
        return families[index] if 0 <= index < len(families) else None

    def fill() -> None:
        """Write the page: the rules, and the chosen family's members in their group, each countdown as it reads
        now; and the line saying when the save was last written."""
        family = chosen()
        now = clock()
        items = gm.in_order(rules + family_page(family))
        if family is not None:
            folder = Path(family.path).parent
            running = game_running(folder, chosen_exe(exes, folder))
            status.configure(text=save_status(Path(family.path), running), foreground=RUNNING_RED if running else "")
        else:
            running = False
            status.configure(text="", foreground="")
        live["running"] = running
        browse.configure(state="normal" if family is not None else "disabled")
        top_line = page.index("@0,0")
        page.configure(state="normal")
        for tag, _due in live["countdowns"]:
            page.tag_delete(tag)
        countdowns = []
        page.delete("1.0", "end")
        marks.clear()
        group = None
        for fact in items:
            if fact.group != group:
                group = fact.group
                marks[group] = page.index("end-1c")
                page.insert("end", group + "\n", "heading")
            mark = gm.SUB_BULLET if fact.sub else gm.BULLET
            style = "sub" if fact.sub else "line"
            page.insert("end", mark, style)
            page.insert("end", fact.label, (style, fact.label))
            words, spans = gm.live_text(fact, now) if fact.due else (fact.text, [])
            start = page.index("end-1c")
            page.insert("end", "  " + words + "\n", style)
            for span in spans:
                tag = f"due{len(countdowns)}"
                page.tag_add(tag, f"{start} + {2 + span.column} chars", f"{start} + {2 + span.column + span.length} chars")
                countdowns.append((tag, span.due))
        live["countdowns"] = countdowns
        page.configure(state="disabled")
        page.yview(top_line)
        window.family_page = items             # for the tests

    def tick_page(now: float) -> None:
        """Each countdown's words at `now`, in place; nothing is read."""
        if not live["countdowns"]:
            return
        page.configure(state="normal")
        try:
            for tag, due in live["countdowns"]:
                ranges = page.tag_ranges(tag)
                if not ranges:
                    continue
                start, end = str(ranges[0]), str(ranges[-1])
                words = gm.countdown_span(due, now)
                if page.get(start, end) == words:
                    continue
                tags = tuple(name for name in page.tag_names(start) if name != "sel")
                page.insert(start, words, tags)
                page.delete(f"{start} + {len(words)} chars", f"{end} + {len(words)} chars")
        finally:
            page.configure(state="disabled")

    fill()
    family_box.bind("<<ComboboxSelected>>", lambda _event: fill())

    def refresh() -> None:
        """Read the families and the chosen save again; the family and the scroll position are kept."""
        if live["closed"]:
            return
        live["last_refresh"] = clock()
        keep = chosen()
        if callable(find):
            families[:] = list(find())
            family_box.configure(values=[f.label for f in families] or [NO_FAMILY])
            index = next((n for n, f in enumerate(families) if keep is not None and f.path == keep.path), 0)
            family_box.current(index if families else 0)
        fill()

    def tick() -> None:
        """The one timer: every countdown, then Auto-refresh when it is due."""
        job = jobs.pop("tick", None)
        if job is not None:                     # a tick called early (tests) never leaves the timer's own behind
            with contextlib.suppress(tk.TclError):
                window.after_cancel(job)
        if live["closed"]:
            return
        now = clock()
        tick_page(now)
        if auto_var.get() and now - live["last_refresh"] >= AUTO_REFRESH_SECONDS:
            refresh()
        schedule()

    def schedule() -> None:
        if not live["closed"] and "tick" not in jobs:
            jobs["tick"] = window.after(TICK_MS, tick)

    def auto_changed() -> None:
        live["last_refresh"] = clock()          # the first automatic refresh is a full 30 seconds after ticking it

    def cancel_all() -> None:
        """Cancel every callback the window scheduled, and any Tk left for its widgets, before it goes."""
        live["closed"] = True
        for name in list(jobs):
            with contextlib.suppress(tk.TclError):
                window.after_cancel(jobs.pop(name))
        path = str(window)
        try:
            pending = window.tk.splitlist(window.tk.call("after", "info"))
        except tk.TclError:
            pending = ()
        for job in pending:
            try:
                script = window.tk.call("after", "info", job)
                words = " ".join(str(part) for part in window.tk.splitlist(script))
            except tk.TclError:
                continue
            if path + "." in words or words.endswith(path) or f"{path} " in words:
                with contextlib.suppress(tk.TclError):
                    window.tk.call("after", "cancel", job)

    def close() -> None:
        cancel_all()
        window.destroy()

    def destroyed(event) -> None:
        if event.widget is window:
            cancel_all()

    def browse_exe() -> None:
        family = chosen()
        if family is None:
            return
        folder = Path(family.path).parent
        picked = ask_exe(window, folder, chosen_exe(exes, folder))
        if not picked:
            return
        exe = Path(picked)
        if not exe.is_file() or exe.suffix.lower() != ".exe":
            messagebox.showerror(TITLE, f"{exe} is not a program (.exe). Nothing was changed.", parent=window)
            return
        exes[str(folder)] = str(exe)
        if callable(save_exes):
            with contextlib.suppress(OSError):  # the choice still holds while the window is open
                save_exes(exes)
        refresh()

    browse.configure(command=browse_exe, state="normal" if chosen() is not None else "disabled")

    def jump(group: str) -> None:
        page.see("end")
        page.see(marks[group])
        page.yview(marks[group])

    # A button for each group, as the Virtual Villagers patcher's window.
    for index, group in enumerate(gm.GROUPS):
        ttk.Button(links, text=group, command=lambda g=group: jump(g)).grid(
            row=index // LINKS_PER_ROW, column=index % LINKS_PER_ROW, sticky="we", padx=(0, 4), pady=(0, 2))
    for column in range(LINKS_PER_ROW):
        links.columnconfigure(column, weight=1)

    window.bind("<Destroy>", destroyed, add="+")
    window.protocol("WM_DELETE_WINDOW", close)
    ttk.Button(buttons, text="Refresh", command=refresh).pack(side="left")
    auto_button = ttk.Checkbutton(buttons, text=AUTO_REFRESH, variable=auto_var, command=auto_changed)
    auto_button.pack(side="left", padx=(8, 0))
    close_button = ttk.Button(buttons, text="Close", command=close)
    close_button.pack(side="right")
    window.bind("<Escape>", lambda _event: close())
    with contextlib.suppress(tk.TclError):
        close_button.focus_set()

    window.mechanics_page = page                       # for the tests
    window.mechanics_marks = marks
    window.mechanics_links = links
    window.mechanics_jump = jump
    window.family_box = family_box
    window.mechanics_status = status
    window.mechanics_browse = browse
    window.mechanics_browse_exe = browse_exe
    window.mechanics_auto = auto_var
    window.mechanics_auto_button = auto_button
    window.mechanics_jobs = jobs
    window.mechanics_live = live
    window.mechanics_refresh = refresh
    window.mechanics_tick = tick
    window.mechanics_close = close
    schedule()
    return window
