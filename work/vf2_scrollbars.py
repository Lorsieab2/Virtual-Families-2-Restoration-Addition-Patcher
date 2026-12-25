"""Scroll bars for the patcher's lists and windows (the owner, 2026-11-11, for every Fun Patcher: "i wanted the
sideways scrolling and vertical scrolling everywhere in the patcher"; 2026-12-12: every window shows a horizontal and
a vertical scroll bar, always, grayed when nothing overflows).

Ported from the Virtual Villagers Fun Patcher's src/vv_scrollbars.py, and built, as that one now is, on the shared
scroll_both.py (copied byte for byte: data/scroll_both_source.json). Every bar here is a scroll_both.AlwaysScrollbar:
always on screen, grayed (disabled) while there is nothing to scroll its way, never taken away. scrolled_listbox()
makes a list (the family pickers, the backups list) with a vertical and a horizontal bar. horizontal_bar() gives a
placed Text, Canvas or Listbox a horizontal bar; fill_or_keep_width() lets a scrolling page fill its canvas, or keep
its own width in a narrower one and scroll sideways to the rest; scrolling_page() / window_page() give a page (a tab,
a whole window) both bars; Shift + the mouse wheel scrolls sideways (shifted, scroll_sideways).
"""
from __future__ import annotations

import contextlib
import tkinter as tk
from tkinter import ttk

from scroll_both import SHIFT, AlwaysScrollbar, always_resizable, shifted  # noqa: F401 (SHIFT: used by importers)


def idle_until_destroyed(widget: tk.Misc, func, ms: int | None = None) -> str | None:
    """``widget.after_idle(func)`` (``widget.after(ms, func)`` with `ms`), cancelled if `widget` is destroyed first.

    A call left queued on a destroyed widget runs a command Tk has already deleted: a Tcl background error ("invalid
    command name ...") for each, as the patcher's window left when it was closed right after its patch list was built
    (tests/test_idle_callbacks_on_close.py). Each widget keeps its queued calls and cancels them on its own <Destroy>,
    as _window_buttons does for a window's. Returns the call's id, or None when the widget is already gone."""
    jobs = widget.__dict__.get("_vf2_idle_jobs")
    if jobs is None:
        jobs = widget._vf2_idle_jobs = set()

        def destroyed(event) -> None:
            if event.widget is not widget:
                return                                          # one of its widgets, not this one
            while jobs:
                with contextlib.suppress(tk.TclError):
                    widget.after_cancel(jobs.pop())
        with contextlib.suppress(tk.TclError):
            widget.bind("<Destroy>", destroyed, add="+")
    job: list[str] = []

    def run() -> None:
        if job:
            jobs.discard(job[0])
        func()
    try:
        job.append(widget.after_idle(run) if ms is None else widget.after(ms, run))
    except tk.TclError:
        return None                                             # the window is closing
    jobs.add(job[0])
    return job[0]


class AutoScrollbar(AlwaysScrollbar):
    """A scroll bar (horizontal unless told otherwise) put on screen by `show` and kept there: grayed while there is
    nothing to scroll, never taken away (the owner, 2026-12-12). `hide` is kept for the callers' signatures and is
    not used."""

    def __init__(self, master, show, hide, orient: str = "horizontal", **options) -> None:
        super().__init__(master, orient=orient, **options)
        self._show, self._hide = show, hide
        self.shown = False

    def place_now(self) -> None:
        """Puts the bar on screen (once), grayed until there is something to scroll."""
        if self.shown:
            return
        try:
            self._show(self)
        except tk.TclError:
            return                                              # not yet placeable (or the window is closing)
        self.shown = True
        super().set(0.0, 1.0)

    def set(self, first, last) -> None:                          # noqa: A003 (Tk's name)
        if not self.shown:
            self.place_now()
        super().set(first, last)


def horizontal_bar(widget: tk.Widget) -> AutoScrollbar:
    """A horizontal scroll bar for an already placed Text, Canvas, Listbox or Treeview, put
    straight under it in the same container (pack or grid), always shown."""
    manager = widget.winfo_manager()
    if manager == "pack":
        info = widget.pack_info()
        container = info["in"]

        def show(bar) -> None:
            bar.pack(in_=container, side="bottom", fill="x", before=widget)
    elif manager == "grid":
        info = widget.grid_info()
        container = info["in"]
        row = int(info["row"]) + int(info.get("rowspan", 1))
        column, span = int(info["column"]), int(info.get("columnspan", 1))
        if container.grid_slaves(row=row, column=column):
            raise ValueError(f"grid row {row} under {widget} is taken")

        def show(bar) -> None:
            bar.grid(in_=container, row=row, column=column, columnspan=span, sticky="ew")
    else:
        raise ValueError(f"{widget} is not packed or gridded ({manager!r})")

    def hide(bar) -> None:
        bar.pack_forget() if manager == "pack" else bar.grid_remove()

    bar = AutoScrollbar(widget.master, show, hide, command=widget.xview)
    widget.configure(xscrollcommand=bar.set)
    bar.place_now()
    return bar


def scrolled_listbox(parent, **options) -> tuple[ttk.Frame, tk.Listbox]:
    """A Listbox in a frame of its own (placed by the caller), with a vertical and a horizontal
    scroll bar, both always shown (grayed while the list fits its box that way)."""
    holder = ttk.Frame(parent)
    listbox = tk.Listbox(holder, **options)
    listbox.pack(side="left", fill="both", expand=True)

    def show(bar) -> None:
        bar.pack(side="right", fill="y", before=listbox)

    bar = AutoScrollbar(holder, show, lambda bar: bar.pack_forget(), orient="vertical",
                        command=listbox.yview)
    listbox.configure(yscrollcommand=bar.set)
    bar.place_now()
    horizontal_bar(listbox)
    return holder, listbox


def page_width(width: int, wanted: int, least: int | None = None, hard: int = 0) -> int:
    """The width a scrolling page is laid out at in a canvas `width` wide: the canvas's own width,
    unless that is narrower than the page needs. The page needs its requested width (`wanted`), or,
    with `least` (the canvas's width at the window's usual size), no more than that: a label that
    wraps to its box asks for its whole unwrapped width, yet fits the usual size, so it still wraps
    there exactly as before. It never needs less than `hard`, the right edge of its widest control
    that does not wrap (hard_width). A canvas narrower than the page needs keeps the page at that
    width, and its horizontal bar reaches the rest."""
    need = wanted if least is None else min(wanted, least)
    return max(width, need, hard)


# Controls that wrap their words, or narrow to their box as a matter of course (a typing box, a list):
# never what makes a page wider.
SOFT = (tk.Label, ttk.Label, tk.Message, tk.Text, tk.Entry, ttk.Entry, ttk.Combobox, tk.Listbox,
        ttk.Treeview, tk.Canvas, ttk.Separator, ttk.Scrollbar)


def hard_width(inner: tk.Widget) -> int:
    """How wide `inner` must be so that no control in it that does not wrap is cut off where it is
    laid out now: the furthest right edge a squeezed control, or one past the page's edge, reaches
    at its requested width (0 when none is cut off)."""
    left, edge, furthest = inner.winfo_rootx(), inner.winfo_width(), 0
    stack = list(inner.winfo_children())
    while stack:
        widget = stack.pop()
        children = widget.winfo_children()
        if children:
            stack.extend(children)
            continue
        if isinstance(widget, SOFT):
            continue
        master = widget.master
        if not widget.winfo_ismapped():
            # Packed or gridded but not shown while its row is: dropped for lack of room.
            if widget.winfo_manager() in ("pack", "grid") and master.winfo_ismapped():
                furthest = max(furthest, master.winfo_rootx() - left + master.winfo_reqwidth())
            continue
        right = widget.winfo_rootx() - left + widget.winfo_reqwidth()
        if widget.winfo_width() < widget.winfo_reqwidth() - 1 or right > edge:
            # Cut off: its whole row needs its room, not just this control.
            furthest = max(furthest, right, master.winfo_rootx() - left + master.winfo_reqwidth())
    return furthest + 8 if furthest else 0                  # the page's own padding on the right


def fill_or_keep_width(canvas: tk.Canvas, item, inner: tk.Widget, least: int | None = None) -> None:
    """A canvas window item that fills its canvas; in a canvas narrower than the frame needs
    (page_width), the frame keeps that width and the canvas scrolls sideways to it, instead of
    the frame being squeezed and its right side cut off. With `least`, the page is also checked
    once laid out: a control that does not wrap and is cut off widens it (hard_width), so holding
    the page to `least` never leaves a control out of the horizontal bar's reach."""
    state = {"canvas": None, "hard": 0, "check": None}

    def fit(_event=None) -> None:
        try:
            width = canvas.winfo_width()
            if state["canvas"] != width:                # resized: measure afresh
                state["canvas"], state["hard"] = width, 0
            wanted = page_width(width, inner.winfo_reqwidth(), least, state["hard"])
            if str(canvas.itemcget(item, "width")) != str(wanted):
                canvas.itemconfigure(item, width=wanted)
            canvas.configure(scrollregion=canvas.bbox("all"))
            if least is not None and state["check"] is None:
                state["check"] = idle_until_destroyed(canvas, check)
        except tk.TclError:
            pass                                                # the window is closing

    def check() -> None:
        state["check"] = None
        try:
            if not inner.winfo_ismapped():
                return
            inner.update_idletasks()                    # the rows inside laid out at the page's width
            # Never past the page's whole requested width: there every control has its room.
            need = min(hard_width(inner), inner.winfo_reqwidth())
        except tk.TclError:
            return
        if need > state["hard"]:
            state["hard"] = need
            fit()

    inner.bind("<Configure>", fit, add="+")
    canvas.bind("<Configure>", fit, add="+")


def scrolling_page(holder: tk.Widget, **options):
    """A page (a ttk.Frame made with `options`) that fills `holder`, and is never laid out smaller than its controls
    need: while `holder` is narrower than the page's requested width, or shorter than its least height, the page
    keeps that size and scrolls (a bar on each side, always shown, grayed while the page fits that way), so no
    control is squeezed, dropped or cut off the window. The least height is the page's requested height until
    set_least(height) gives a smaller one (rows that scroll themselves may give up room first; a function giving it
    is asked again whenever the page is laid out, for words that wrap onto more lines). Returns the page, its canvas
    and set_least. The wheel scrolls it (scroll_page_wheel)."""
    canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0,
                       background=ttk.Style(holder).lookup("TFrame", "background"))
    canvas.pack(side="left", fill="both", expand=True)
    ybar = AutoScrollbar(holder, lambda bar: bar.pack(side="right", fill="y", before=canvas),
                         lambda bar: bar.pack_forget(), orient="vertical", command=canvas.yview)
    xbar = AutoScrollbar(holder, lambda bar: bar.pack(side="bottom", fill="x", before=canvas),
                         lambda bar: bar.pack_forget(), command=canvas.xview)
    canvas.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
    ybar.place_now()
    xbar.place_now()
    page = ttk.Frame(canvas, **options)
    item = canvas.create_window(0, 0, window=page, anchor="nw")
    tag = f"ScrollingPage{id(page)}"
    state = {"least": None, "size": None, "pending": None}

    def follow(widget) -> None:
        """Every control on the page tells it when it is laid out again (its words or rows changed)."""
        for child in widget.winfo_children():
            tags = child.bindtags()
            if tag not in tags:
                child.bindtags(tags + (tag,))
            follow(child)

    def fit(_event=None) -> None:
        state["pending"] = None
        try:
            follow(page)
            least = state["least"]() if callable(state["least"]) else state["least"]
            if least is None:
                least = page.winfo_reqheight()
            size = (max(canvas.winfo_width(), page.winfo_reqwidth()), max(canvas.winfo_height(), int(least)))
            if size != state["size"]:
                state["size"] = size
                canvas.itemconfigure(item, width=size[0], height=size[1])
                canvas.configure(scrollregion=(0, 0) + size)
        except tk.TclError:
            pass                                                # the window is closing

    def later(_event=None) -> None:
        if state["pending"] is None:
            state["pending"] = idle_until_destroyed(page, fit)

    def set_least(height) -> None:
        state["least"] = height if callable(height) else max(0, int(height))
        fit()

    canvas.bind("<Configure>", fit, add="+")
    page.bind("<Configure>", later, add="+")
    page.bind_class(tag, "<Configure>", later, add="+")
    return page, canvas, set_least


def window_page(window, **options) -> ttk.Frame:
    """The whole window's page (scrolling_page): its controls are laid out in it, at their own size at least; a window
    smaller than they need (a small screen, a larger Windows display scaling) scrolls to the rest instead of cutting a
    control off. The wheel scrolls it; fit_window(window, ..., page) opens the window at the size they need."""
    page, canvas, _set_least = scrolling_page(window, **options)
    page.page_canvas = canvas
    window.bind("<MouseWheel>", lambda event: scroll_page_wheel(canvas, event), add="+")
    return page


def scroll_page_wheel(canvas: tk.Canvas, event, own=(tk.Text, tk.Listbox, tk.Canvas)) -> None:
    """The wheel over a scrolling_page: it scrolls the page while the page is taller than its window, unless the
    pointer is over a control that scrolls itself (`own`)."""
    if isinstance(getattr(event, "widget", None), own) or not canvas.winfo_ismapped():
        return
    first, last = canvas.yview()
    if first > 0.0 or last < 1.0:
        canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


def fit_window(window, width: int, height: int, page=None, margin: tuple[int, int] = (80, 120)) -> tuple[int, int]:
    """Open `window` at width x height, or wider or taller where its controls ask for more room (at a larger Windows
    display scaling the words are bigger, and a fixed size cut the bottom rows off), never past the screen less
    `margin` (the taskbar and the title bar): there its window_page `page` scrolls. The size given is returned; the
    window keeps its place."""
    window.update_idletasks()
    if page is not None:                                        # the page's canvas asks for the page's whole size
        page.page_canvas.configure(width=page.winfo_reqwidth(), height=page.winfo_reqheight())
        window.update_idletasks()
    wanted_w, wanted_h = window.winfo_reqwidth(), window.winfo_reqheight()
    room_w = window.winfo_screenwidth() - margin[0]
    room_h = window.winfo_screenheight() - margin[1]
    size_w = width if wanted_w <= width else max(width, min(wanted_w, room_w))
    size_h = height if wanted_h <= height else max(height, min(wanted_h, room_h))
    window.geometry(f"{size_w}x{size_h}")
    return size_w, size_h


def open_page_window(window, page, width: int = 1, height: int = 1) -> tuple[int, int]:
    """Opens a window whose controls are in its window_page `page` at the size they need (at least width x height,
    never past the screen: fit_window), resizable both ways, with the smallest size a third of the opening size
    (scroll_both.always_resizable). The size given is returned."""
    size = fit_window(window, width, height, page)
    always_resizable(window)
    return size


def scroll_sideways(widget, event) -> None:
    """Shift + wheel over a canvas (or the window's page) moves it sideways."""
    widget.xview_scroll(-1 if event.delta > 0 else 1, "units")
