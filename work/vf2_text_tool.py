"""Picture Studio's "Text" tab (vf2_picture_maker adds it between Make your own and Everything; the Tools tab's
"Game Text..." opens Picture Studio on it, as the Virtual Villagers patcher's does; B207 called it Game Font Text,
then it was a window of its own, "Game Text"): type anything and see it drawn in Virtual Families 2's own fonts,
exactly as the game draws text, then save it as a PNG with a clear background. Laid out as the Virtual Villagers
patcher's Text tab (vv_pictures_text_tab.py): Font, Align, Color with Opacity, "Outline the letters that are not
the game's own (preview only)" with its legend, a sample with accents and Clear, the name-fit line ("As a family
member's name: ..."), the Background list.

* The text box takes any character Windows can type or paste: accents, other alphabets, symbols, emoji. A letter
  the game's font has is drawn from the game's own picture of it; one it lacks is a patcher-made letter in the
  font's style (src/vf2_glyph_maker.py), or drawn from a Windows font in the game font's style
  (src/vf2_glyph_render.py), or, failing both, the missing-letter box. The status line counts each kind.
* The text is turned into the form a save stores it in (vf2_game_text.encode) and drawn from that, with the
  game's own text functions (vf2_game_text.render: DrawString, and GetNextJustifiedLine when a wrap width is
  given), tinted the game's way (every sheet pixel AND the color), then faded by the opacity as the game fades a
  picture (vf2_picture_image.game_faded).
* Accents: buttons for the accented letters of the common Latin-script languages. Any character: find one by
  its Unicode name or code (U+2603, 2603, U+12000) and insert it.
* PNGs: at Picture Studio's PNG size and margin (vf2_picture_image.save_png): clear, cut to the drawn pixels with a
  small margin (or none), at the game's size, 2x or 4x (crisp) or any width and height (smooth).

The letters come from the pictures Picture Studio reads (its copy of the game folder's Images: Segoe24.png and the
others). Nothing is ever written but the PNGs the player saves.
"""
from __future__ import annotations

import contextlib
import unicodedata
from functools import lru_cache
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, ttk

import vf2_game_text as T
import vf2_names
import vf2_picture_image as pi
import scroll_both
from vf2_scrollbars import horizontal_bar

TAB_TITLE = "Text"
PREVIEW_W, PREVIEW_H = 560, 300          # the preview, as the Virtual Villagers patcher's
DEBOUNCE_MS = 250
SEARCH_LIMIT = 200
ZOOMS = (1, 2, 4)
CHECKER = 8                         # the checkerboard's square, in screen pixels

# The colors offered. White draws the font's own sheet; every other color is ANDed into each pixel as the game
# tints its text. Brown is the color the game's own code gives text on one of its canvases
# (theGraphicsManager::GetTextColorForCanvas: 0xFF804C05, alpha FF, red 80h, green 4Ch, blue 05h).
COLORS = (
    ("White", (255, 255, 255)),
    ("Black", (0, 0, 0)),
    ("Brown", (0x80, 0x4C, 0x05)),
)
CUSTOM = "Custom color..."
# The Virtual Villagers patcher's backgrounds (vv_pictures_text_tab.py BACKGROUNDS), then VF2's checkerboard.
BACKGROUNDS = (("Dark", "#2d3b4c"), ("Light", "#f4f1e8"), ("Grass green", "#4e7a3a"), ("Black", "#000000"),
               ("White", "#ffffff"), ("Clear (checkerboard)", None))
DEFAULT_BACKGROUND = "Dark"

# Align, as the Virtual Villagers patcher's (vv_pictures_text.py ALIGNMENTS and TextRenderer.render): Virtual
# Families 2 draws centered and right-aligned text too (ldwGameWindow DrawStringCentered and DrawStringRight, the
# same LDW engine). "Centered (the game's ...)" starts every line where the widest starts, as the game measures a
# text by its widest line (vf2_game_text.get_width) and DrawString starts each line at the same x.
ALIGN_LEFT, ALIGN_CENTER, ALIGN_CENTER_LINES, ALIGN_RIGHT = "left", "center", "center-lines", "right"
ALIGNMENTS = (
    (ALIGN_LEFT, "Left (the game's text draw)"),
    (ALIGN_CENTER, "Centered (the game's: every line starts where the widest starts)"),
    (ALIGN_CENTER_LINES, "Center each line"),
    (ALIGN_RIGHT, "Right"),
)

# "Outline the letters that are not the game's own (preview only)": the Virtual Villagers patcher's dotted boxes and
# legend (vv_pictures_text_tab.py MARK_COLOURS), for VF2's kinds of letter (vf2_game_text.Glyph.kind).
MARK_COLORS = {"patcher": "#2a6fdb", "made": "#e07800", "emoji": "#a040d0", "missing": "#d02020"}
MARK_OF = {"patcher": "patcher", "runtime": "made", "windows": "made", "run": "made", "color": "emoji",
           "box": "missing"}
LEGEND = (("patcher", "patcher-made"), ("made", "generated"), ("emoji", "emoji"))

SAMPLE = "Welcome home!\nCafé à la crème, Łódź, Ångström"
NOTE = ("Letters the game's font has are drawn from the game's own picture, exactly where the game puts them. "
        "Anything else is made in the font's style: a patcher-made letter, or a letter from a Windows font shaded "
        "to match, emoji in full color.")
NO_FONTS = "The game's fonts were not found: click \"Find game...\"."

# The name-fit line under the text box, the Virtual Villagers patcher's (vv_pictures_text_tab.py _show_name_fit):
# how many bytes the text takes as a family member's name, as a save stores it (vf2_game_text.encode), against the
# limit the game will have: the patcher's own "Render Unicode with In-Game Fonts" and "Use Unicode Font" rows, as
# ticked now. Either ticked: every name box's own limit, vf2_game_text.NAME_BOX_BYTES (a name longer than the save
# field is saved as its short form, the whole name beside the save: src/vf2_names.py). Neither: the stock game's
# box, vf2_names.MEMBER_ROOM (GetText(.., 13h): 18 bytes as typed; vf2_game_mechanics.py, "Typing a name").
# Without the patcher's rows (Picture Studio opened on its own) the line gives both, red past the stock game's.
STOCK_GAME = "the stock game"
UNICODE_SETTINGS = ("render_unicode_in_game_fonts", "use_unicode_font")
NAME_LIMITS = ((STOCK_GAME, vf2_names.MEMBER_ROOM),
               ("Render Unicode with In-Game Fonts or Use Unicode Font", T.NAME_BOX_BYTES))


# ====================================================================== accents


def _vietnamese() -> str:
    """Every Vietnamese letter with a mark: the vowels with each tone, and d with stroke; lower case, then
    capitals."""
    vowels = "aăâeêioôơuưy"
    tones = ("̀", "́", "̉", "̃", "̣")     # huyền, sắc, hỏi, ngã, nặng
    lower = "ăâêôơưđ" + "".join(unicodedata.normalize("NFC", v + t) for v in vowels for t in tones)
    return lower + lower.upper()


def _both(lower: str) -> str:
    return lower + lower.upper()


ACCENTS = {
    "French": _both("àâæçéèêëîïôœùûüÿ"),
    "German": "äöüßÄÖÜẞ",
    "Spanish": _both("áéíóúüñ") + "¿¡",
    "Portuguese": _both("áâãàçéêíóôõú"),
    "Italian": _both("àèéìíîòóùú"),
    "Turkish": "çÇğĞıIiİöÖşŞüÜ",
    "Polish": _both("ąćęłńóśźż"),
    "Czech": _both("áčďéěíňóřšťúůýž"),
    "Hungarian": _both("áéíóöőúüű"),
    "Romanian": "ăĂâÂîÎșȘțȚ",
    "Vietnamese": _vietnamese(),
    "Nordic (Danish, Norwegian, Swedish, Finnish, Icelandic)": _both("åæøäöáðéíóúýþ"),
}


# ====================================================================== the text


def clean_text(text: str) -> str:
    """The text as Python characters: a pair of UTF-16 halves Tk may hand back is joined, and a lone half (left by
    deleting half an emoji) is dropped."""
    if not any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")


def stored(text: str) -> bytes:
    """The bytes the game would store the text as (the one text rule): what is drawn and what is counted."""
    return T.encode(clean_text(text))


def render_text(font: T.GameFont, sheet, text: str, rgb=(255, 255, 255), wrap_width: int = 0) -> pi.Image:
    """The text as the game draws it, in `font`, tinted `rgb`, on a clear picture; wrapped at `wrap_width`
    pixels as the game's dialogs wrap (0: each line break starts a new line). Drawn from the stored form."""
    return T.render(font, sheet, stored(text), tuple(rgb), max_width=max(0, int(wrap_width or 0)))


def unit_label(font: T.GameFont, unit: T.Unit) -> str:
    return T.glyph_label(font.glyph(unit))


def char_label(font: T.GameFont, ch: str) -> str:
    """Where `ch` (one character) is drawn from in `font`: "(game font)", "(patcher-made)", ... ."""
    units = T.units(T.encode(ch))
    if not units:
        return ""
    return unit_label(font, units[0])


def counts(font: T.GameFont | None, text: str) -> dict:
    """The status line's numbers: characters (as the game's character limit counts them), the stored size, and
    how many characters are drawn from the game font, made by the patcher, or missing (a box)."""
    text = clean_text(text)
    raw = T.encode(text)
    out = {"characters": T.length(text), "bytes": len(raw), "game": 0, "patcher": 0, "missing": 0}
    if font is None:
        return out
    for u in (T.stock_units(raw) if font.stock else T.units(raw)):
        if u.text in ("\n", "\r", "\r\n"):
            continue
        kind = font.glyph(u).kind
        out["game" if kind == "game" else "missing" if kind == "box" else "patcher"] += 1
    return out


def status_text(c: dict, fonts_loaded: bool = True, override: tuple | None = None) -> str:
    words = (f"{c['characters']} character{'' if c['characters'] == 1 else 's'}; "
             f"stored size {c['bytes']} byte{'' if c['bytes'] == 1 else 's'}.")
    if fonts_loaded and override is not None:
        words += (f" As Use Unicode Font draws it: {override[0]} at {override[1]} px. Drawn by Windows: "
                  f"{c['patcher']}. Missing (drawn as a box): {c['missing']}.")
    elif fonts_loaded:
        words += (f" From the game font: {c['game']}. Patcher-made: {c['patcher']}. "
                  f"Missing (drawn as a box): {c['missing']}.")
    return words


# ====================================================================== any character


def parse_code(query: str) -> int | None:
    """A code point from "U+2603", "u+12000", "0x2603" or "2603" (hex with at least one digit, so a word such as
    "face" is a name, not a code); None when it is not one, or not a character (out of range, or half of a
    UTF-16 pair)."""
    q = query.strip().replace(" ", "")
    if not q:
        return None
    low = q.lower()
    if low.startswith(("u+", "0x")):
        digits = q[2:]
    elif any(c.isdigit() for c in q):
        digits = q
    else:
        return None
    if not digits or len(digits) > 6 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        return None
    cp = int(digits, 16)
    if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
        return None
    return cp


@lru_cache(maxsize=1)
def _names() -> tuple:
    """(code point, name) of every named character (built once, on the first search)."""
    out = []
    for cp in range(0x20, 0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        name = unicodedata.name(chr(cp), None)
        if name:
            out.append((cp, name))
    return tuple(out)


def char_name(cp: int) -> str:
    name = unicodedata.name(chr(cp), None)
    if name:
        return name.capitalize()
    cat = unicodedata.category(chr(cp))
    return {"Cc": "Control character", "Co": "Private use character", "Cn": "Not a character yet"}.get(
        cat, "Character without a name")


def search(query: str, limit: int = SEARCH_LIMIT) -> list[int]:
    """Code points for a search: the code first (when the query is one), then every character whose Unicode name
    holds all the words of the query (case does not matter), in code order; a single typed or pasted character
    finds itself."""
    query = clean_text(query).strip()
    if not query:
        return []
    found: list[int] = []
    cp = parse_code(query)
    if cp is not None:
        found.append(cp)
    single = len(query) == 1
    if single and ord(query) not in found:
        found.append(ord(query))
    words = query.upper().split()
    if words and not (single and ord(query) > 0x7F):        # a pasted symbol finds itself, not names
        for code, name in _names():
            if len(found) >= limit:
                break
            if code not in found and all(w in name for w in words):
                found.append(code)
    return found[:limit]


def insertable(cp: int) -> bool:
    """A character that can go into the text: not half of a UTF-16 pair, not a control character other than the
    tab, and given a meaning by Unicode (an unassigned code has none)."""
    if cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
        return False
    cat = unicodedata.category(chr(cp))
    return cat != "Cn" and (cat != "Cc" or cp == 0x09)


def code_text(cp: int) -> str:
    return f"U+{cp:04X}"


# ====================================================================== game folder and export


def images_folder(game_folder: str | Path | None) -> Path | None:
    """The game folder's Images when it holds the four font pictures, else None."""
    text = str(game_folder or "").strip()
    if not text:
        return None
    path = Path(text)
    if path.name.lower() != "images":
        path = path / "Images"
    try:
        if all((path / f"{name}.png").is_file() for name in T.FONT_NAMES):
            return path
    except OSError:
        return None
    return None


def export_options(size: str, width: str = "", height: str = "", margin: bool = True) -> dict:
    """Picture Studio's own export choices (vf2_picture_maker.export_options): the Text tab saves as it does."""
    import vf2_picture_maker
    return vf2_picture_maker.export_options(size, width, height, margin)


def file_name(text: str) -> str:
    """The suggested PNG name, as the Virtual Villagers patcher's Text tab names it: the first line of the text
    (40 characters at most), or "text"."""
    first = next((line.strip() for line in clean_text(text).splitlines() if line.strip()), "")
    first = "".join(T.clusters(first)[:40]).strip()
    return pi.safe_file_name(first or "text")


def name_limit(patcher) -> tuple[str, int] | None:
    """(what, bytes): the name limit the patcher window `patcher` will patch, from its "Render Unicode with
    In-Game Fonts" and "Use Unicode Font" rows as ticked now (its setting_vars; the row's own label names it); None
    when it has neither row."""
    rows = getattr(patcher, "setting_vars", None) or {}
    found = False
    for setting_id in UNICODE_SETTINGS:
        var = rows.get(setting_id)
        if var is None:
            continue
        found = True
        try:
            ticked = bool(var.get())
        except (tk.TclError, ValueError):
            ticked = False
        if ticked:
            setting = (getattr(patcher, "settings", None) or {}).get(setting_id)
            return getattr(setting, "label", None) or setting_id, T.NAME_BOX_BYTES
    return (STOCK_GAME, vf2_names.MEMBER_ROOM) if found else None


def name_fit(text: str, limit: tuple[str, int] | None = None) -> tuple[str, bool]:
    """(line, too long): the name-fit line, in the Virtual Villagers patcher's words, for `limit` (name_limit's
    (what, bytes)), and whether the text cannot be a family member's name there (or is more than one line).
    Without a limit: both NAME_LIMITS, too long past the stock game's."""
    text = clean_text(text)
    used = len(T.encode(text))
    lines = "\n" in text
    head = f"As a family member's name: {used:,} bytes as the game stores it"
    if limit is not None:
        what, most = limit
        fit = "a name is one line" if lines else "fits" if used <= most else "too long"
        return f"{head} ({what} holds {most:,}); {fit}.", used > most or lines
    over = [f"{label} ({most:,})" for label, most in NAME_LIMITS if used > most]
    fits = [f"{label} ({most:,})" for label, most in NAME_LIMITS if used <= most]
    if lines:
        fit = "a name is one line"
    elif not over:
        fit = "fits " + " and ".join(fits)
    else:
        fit = "too long for " + ", ".join(over) + ("; fits " + " and ".join(fits) if fits else "")
    return f"{head}; {fit}.", used > NAME_LIMITS[0][1] or lines


def render_placed(font: T.GameFont, sheet, text: str, rgb=(255, 255, 255), wrap_width: int = 0,
                  align: str = ALIGN_LEFT, opacity: int = 255) -> tuple[pi.Image, list]:
    """(picture, boxes): the text as render_text draws it, its lines placed by `align` (left: exactly
    render_text's picture), faded to `opacity` (1-255) as the game fades a picture; `boxes` is (x, y, width,
    height, kind) of every letter drawn, for the preview's outlines."""
    raw = stored(text).split(b"\0", 1)[0]
    width = max(0, int(wrap_width or 0))
    lines = T.wrap(font, raw, width) if width else raw.split(b"\n")
    if not lines:
        lines = [b""]
    widths = [T.get_width(font, ln) for ln in lines]
    widest = max(widths + [1])
    image = pi.Image(widest, font.line_height * len(lines))
    boxes = []
    for k, ln in enumerate(lines):
        if align == ALIGN_CENTER_LINES:
            x = widest // 2 - widths[k] // 2
        elif align == ALIGN_RIGHT:
            x = widest - widths[k]
        else:                                      # left, and the game's centered: every line at the same x
            x = 0
        for p in T.draw_string(font, ln, x, k * font.line_height):
            w, h, data = T.glyph_pixels(font, p.glyph, sheet, tuple(rgb))
            image.draw(pi.Image(w, h, data), p.x, p.y)
            boxes.append((p.x, p.y, p.glyph.width, font.line_height, p.glyph.kind))
    if opacity < 255:
        image = pi.game_faded(image, max(1, int(opacity)) / 255.0)
    return image, boxes


# ====================================================================== the Text tab


def add_tab(maker, notebook: ttk.Notebook) -> "TextTab":
    """Add the Text tab to Picture Studio's notebook (vf2_picture_maker builds it between Make your own and
    Everything)."""
    tab = TextTab(maker, notebook)
    maker.text_tab = tab
    return tab


class TextTab:
    """Picture Studio's "Text" tab, laid out as the Virtual Villagers patcher's (vv_pictures_text_tab.py), with
    VF2's own: the wrap width, the Use Unicode Font face box and the always-visible character pane."""

    def __init__(self, maker, notebook: ttk.Notebook) -> None:
        self.maker = maker
        self.window = v = maker.window
        self.frame = ttk.Frame(notebook, padding=6)
        notebook.add(self.frame, text=TAB_TITLE)
        self.font_var = tk.StringVar(master=v)
        self.align_var = tk.StringVar(master=v, value=ALIGNMENTS[0][1])
        self.color_var = tk.StringVar(master=v, value=COLORS[0][0])
        self.opacity_var = tk.StringVar(master=v, value="255")
        self.wrap_var = tk.StringVar(master=v, value="0")
        self.zoom_var = tk.IntVar(master=v, value=2)
        self.background_var = tk.StringVar(master=v, value=DEFAULT_BACKGROUND)
        self.search_var = tk.StringVar(master=v)
        self.language_var = tk.StringVar(master=v)
        self.status_var = tk.StringVar(master=v)
        self.hover_var = tk.StringVar(master=v)
        self.mark_var = tk.BooleanVar(master=v, value=True)
        self.unicode_var = tk.BooleanVar(master=v, value=False)
        self.stock_var = tk.BooleanVar(master=v, value=False)        # As the stock game shows it
        self.unicode_face_var = tk.StringVar(master=v, value=T.DEFAULT_UNICODE_FACE)
        self._overrides: dict = {}
        self.custom_rgb = (255, 255, 255)
        self.fonts: dict = {}
        self.fonts_from: Path | None | bool = False   # the Images folder the fonts were read from (False: not yet)
        self.font_stamps: list = []                   # and its font pictures' sizes and times then
        self.problem = ""
        self.image: pi.Image | None = None           # the picture shown, at the game's size, clear
        self.boxes: list = []                         # (x, y, width, height, kind) of every letter drawn
        self.found: list[int] = []
        self._pending = None
        self._photos: list = []
        self.patcher = None                           # the patcher window whose Unicode rows set the name limit
        self._traces: list = []                       # (variable, trace name) on those rows
        self._build()
        self.font_box.current(0)
        self.text.insert("1.0", SAMPLE)
        self.text.edit_modified(False)
        self.load_fonts()

    # ---- layout
    def _build(self) -> None:
        f = self.frame
        right = ttk.Frame(f, padding=(10, 0, 0, 0))
        right.pack(side="right", fill="y")             # first, so the left side gives way when the window is small
        left = ttk.Frame(f)
        left.pack(side="left", fill="both", expand=True)

        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Label(row, text="Font:").pack(side="left")
        self.font_box = ttk.Combobox(row, textvariable=self.font_var, state="readonly", width=34,
                                     values=[T.FONT_TITLES[n] for n in T.FONT_NAMES])
        self.font_box.pack(side="left", padx=(4, 10))
        self.font_box.bind("<<ComboboxSelected>>", lambda _e: self._font_changed())
        ttk.Label(row, text="Wrap at:").pack(side="left")
        wrap = ttk.Spinbox(row, textvariable=self.wrap_var, from_=0, to=4000, increment=10, width=6,
                           command=self.schedule)
        wrap.pack(side="left", padx=(4, 2))
        wrap.bind("<KeyRelease>", lambda _e: self.schedule())
        ttk.Label(row, text="pixels (0: no wrap)").pack(side="left")

        row = ttk.Frame(left)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="Align:").pack(side="left")
        self.align_box = ttk.Combobox(row, textvariable=self.align_var, state="readonly",
                                      values=[label for _k, label in ALIGNMENTS],
                                      width=max(len(label) for _k, label in ALIGNMENTS) + 2)
        self.align_box.pack(side="left", padx=(4, 0))
        self.align_box.bind("<<ComboboxSelected>>", lambda _e: self.schedule())

        row = ttk.Frame(left)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="Color:").pack(side="left")
        self.color_box = ttk.Combobox(row, textvariable=self.color_var, state="readonly", width=16,
                                      values=[name for name, _rgb in COLORS] + [CUSTOM])
        self.color_box.pack(side="left", padx=(4, 10))
        self.color_box.bind("<<ComboboxSelected>>", lambda _e: self._color_picked())
        self.swatch = tk.Label(row, width=3, relief="solid", borderwidth=1, background="#ffffff")
        self.swatch.pack(side="left", padx=(0, 10))
        ttk.Label(row, text="Opacity:").pack(side="left")
        spin = ttk.Spinbox(row, from_=1, to=255, width=4, textvariable=self.opacity_var, command=self.schedule)
        spin.pack(side="left", padx=(4, 0))
        spin.bind("<KeyRelease>", lambda _e: self.schedule())

        ttk.Checkbutton(left, text="Outline the letters that are not the game's own (preview only)",
                        variable=self.mark_var, command=self._show).pack(anchor="w", pady=(6, 0))
        ttk.Checkbutton(left, text="As the stock game shows it (every stored byte one character; no patcher-made "
                                   "letters)", variable=self.stock_var,
                        command=lambda: self._exclusive(self.stock_var, self.unicode_var)).pack(anchor="w")
        override = ttk.Frame(left)                 # as VF1's Game Text: the Use Unicode Font preview, with its face
        override.pack(fill="x")
        ttk.Checkbutton(override, text="As Use Unicode Font draws it, with:", variable=self.unicode_var,
                        command=lambda: self._exclusive(self.unicode_var, self.stock_var)).pack(side="left")
        faces = ttk.Combobox(override, textvariable=self.unicode_face_var, width=30, values=self._faces())
        faces.pack(side="left", padx=4)
        faces.bind("<<ComboboxSelected>>", lambda _e: self._font_changed())
        faces.bind("<Return>", lambda _e: self._font_changed())

        box = ttk.Frame(left)
        box.pack(fill="x", pady=(8, 0))
        self.text = tk.Text(box, height=5, width=60, wrap="none", undo=True, font=("Segoe UI", 11))
        bar = scroll_both.AlwaysScrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="x", expand=True)
        horizontal_bar(self.text)                  # its lines do not wrap
        self.text.bind("<<Modified>>", self._modified)
        buttons = ttk.Frame(left)
        buttons.pack(fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Clear", command=lambda: self.set_text("")).pack(side="left")
        self.name_label = ttk.Label(left, text="", wraplength=560, justify="left")
        self.name_label.pack(anchor="w", pady=(6, 0))
        self.status = ttk.Label(left, textvariable=self.status_var, wraplength=560, justify="left")
        self.status.pack(anchor="w", pady=(6, 0))
        ttk.Label(left, text=NOTE, wraplength=560, justify="left", foreground="#555555").pack(anchor="w",
                                                                                              pady=(4, 0))
        left.bind("<Configure>", self._wrap_lines)

        self.picker = ttk.Notebook(left)
        self.picker.pack(fill="both", expand=True, pady=(8, 0))
        self._build_accents()
        self._build_search()

        top = ttk.Frame(right)
        top.pack(fill="x")
        ttk.Label(top, text="Background:").pack(side="left")
        back = ttk.Combobox(top, textvariable=self.background_var, state="readonly",
                            width=max(len(name) for name, _c in BACKGROUNDS) + 2,
                            values=[name for name, _c in BACKGROUNDS])
        back.pack(side="left", padx=(4, 12))
        back.bind("<<ComboboxSelected>>", lambda _e: self._show())
        ttk.Label(top, text="Preview:").pack(side="left")
        for z in ZOOMS:
            ttk.Radiobutton(top, text=f"{z}x", value=z, variable=self.zoom_var,
                            command=self._show).pack(side="left", padx=(6, 0))
        holder = ttk.Frame(right)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        self.canvas = tk.Canvas(holder, width=PREVIEW_W, height=PREVIEW_H, highlightthickness=1,
                                highlightbackground="#c0c0c0", background=dict(BACKGROUNDS)[DEFAULT_BACKGROUND])
        ybar = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=self.canvas.yview)
        xbar = scroll_both.AlwaysScrollbar(holder, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        legend = ttk.Frame(right)
        legend.pack(anchor="w", pady=(6, 0))
        for kind, label in LEGEND:
            tk.Label(legend, text="  ", background=MARK_COLORS[kind]).pack(side="left")
            ttk.Label(legend, text=label).pack(side="left", padx=(3, 10))
        ttk.Button(right, text="Save PNG...", command=self.save).pack(anchor="w", pady=(8, 0))

    def _build_accents(self) -> None:
        tab = ttk.Frame(self.picker, padding=8)
        self.picker.add(tab, text="Accents")
        row = ttk.Frame(tab)
        row.pack(fill="x")
        ttk.Label(row, text="Language:").pack(side="left")
        languages = list(ACCENTS)
        self.language_box = ttk.Combobox(row, textvariable=self.language_var, state="readonly", width=48,
                                         values=languages)
        self.language_box.pack(side="left", padx=(4, 0))
        self.language_box.current(0)
        self.language_box.bind("<<ComboboxSelected>>", lambda _e: self._fill_accents())
        ttk.Label(tab, textvariable=self.hover_var, wraplength=500, justify="left", foreground="#555555").pack(
            anchor="w", side="bottom", pady=(6, 0))
        holder = ttk.Frame(tab)                          # the letters scroll (Vietnamese has 134)
        holder.pack(fill="both", expand=True, pady=(8, 0))
        canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0, height=90,
                           background=ttk.Style(self.window).lookup("TFrame", "background") or "#f0f0f0")
        scroll_both.bars(canvas, holder)                # both bars, always shown (the owner, 2026-12-12)
        self.accent_frame = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=self.accent_frame, anchor="nw")
        self.accent_frame.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.accent_canvas = canvas
        canvas.bind("<MouseWheel>", self._wheel_accents)
        self.accent_buttons: dict[str, ttk.Button] = {}

    def _wheel_accents(self, event) -> str:
        self.accent_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def _fill_accents(self) -> None:
        for child in self.accent_frame.winfo_children():
            child.destroy()
        self.accent_buttons = {}
        letters = ACCENTS.get(self.language_var.get(), "")
        per_row = 14
        for i, ch in enumerate(letters):
            button = ttk.Button(self.accent_frame, text=ch, width=3, command=lambda c=ch: self.insert(c))
            button.grid(row=i // per_row, column=i % per_row, padx=1, pady=1)
            button.bind("<Enter>", lambda _e, c=ch: self.hover_var.set(self.describe(c)))
            button.bind("<FocusIn>", lambda _e, c=ch: self.hover_var.set(self.describe(c)))
            button.bind("<MouseWheel>", self._wheel_accents)
            self.accent_buttons[ch] = button
        self.accent_canvas.yview_moveto(0)
        self.hover_var.set("Point at a letter to see its name and where its picture comes from.")

    def _build_search(self) -> None:
        tab = ttk.Frame(self.picker, padding=8)
        self.picker.add(tab, text="Any character")
        ttk.Label(tab, text="A name (snowman, heart, smiling face) or a code (U+2603):", wraplength=500,
                  justify="left").pack(anchor="w")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(4, 6))
        entry = ttk.Entry(row, textvariable=self.search_var, width=18)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self.run_search())
        ttk.Button(row, text="Find", command=self.run_search).pack(side="left", padx=(6, 0))
        under = ttk.Frame(tab)
        under.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(under, text="Insert", command=self.insert_found).pack(side="left", anchor="n")
        self.search_note = ttk.Label(under, text="", wraplength=420, justify="left", foreground="#555555")
        self.search_note.pack(side="left", padx=(8, 0), fill="x")
        holder = ttk.Frame(tab)
        holder.pack(fill="both", expand=True)
        self.style_name = "GameText.Treeview"
        self.results = ttk.Treeview(holder, columns=("code", "from", "name"), show="tree headings", height=4,
                                    selectmode="browse", style=self.style_name)
        self.results.heading("#0", text="Drawn")
        self.results.heading("code", text="Code")
        self.results.heading("name", text="Name")
        self.results.heading("from", text="Letter picture")
        self.results.column("#0", width=70, stretch=False)
        self.results.column("code", width=80, stretch=False)
        self.results.column("name", width=240)
        self.results.column("from", width=160, stretch=False)
        ybar = scroll_both.AlwaysScrollbar(holder, orient="vertical", command=self.results.yview)
        xbar = scroll_both.AlwaysScrollbar(holder, orient="horizontal", command=self.results.xview)
        self.results.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        ybar.pack(side="right", fill="y")
        xbar.pack(side="bottom", fill="x")
        self.results.pack(side="left", fill="both", expand=True)
        self.results.bind("<Double-1>", lambda _e: self.insert_found())
        self.results.bind("<Return>", lambda _e: self.insert_found())

    def follow_patcher(self, patcher) -> None:
        """Take the name limit from the patcher window's "Render Unicode with In-Game Fonts" and "Use Unicode Font"
        rows (name_limit), and say it again whenever either is ticked or unticked."""
        self.patcher = patcher
        self._show_name_fit()

    def _watch_rows(self) -> None:
        rows = getattr(self.patcher, "setting_vars", None) or {}
        watched = [var for var, _name in self._traces]
        for setting_id in UNICODE_SETTINGS:
            var = rows.get(setting_id)
            if var is not None and not any(var is w for w in watched):
                with contextlib.suppress(tk.TclError, AttributeError):
                    self._traces.append((var, var.trace_add("write", lambda *_a: self._show_name_fit())))

    def shown(self) -> None:
        """The tab was brought to the front: the patcher's rows may have changed."""
        self._show_name_fit()

    def close(self) -> None:
        for var, name in self._traces:
            with contextlib.suppress(tk.TclError):
                var.trace_remove("write", name)
        self._traces = []
        if self._pending is not None:
            with contextlib.suppress(tk.TclError):
                self.window.after_cancel(self._pending)
            self._pending = None

    # ---- the fonts: from the pictures Picture Studio reads (its copy of the game's, or the game folder)
    def load_fonts(self, again: bool = False) -> None:
        """The game's four fonts, from the folder Picture Studio's pictures come from (its copy in Picture Studio
        Pictures, which holds the font pictures too); `again` after the copy was made again."""
        images = images_folder(self.maker.art.folder)
        import vf2_glyph_maker
        # the copy keeps its folder when it is made again from another game folder or from changed pictures
        stamps = [vf2_glyph_maker.sheet_stamp(images / f"{name}.png") for name in T.FONT_NAMES] if images else []
        if images == self.fonts_from and stamps == self.font_stamps and not again:
            return
        self.fonts_from, self.font_stamps = images, stamps
        self.fonts = {}
        self._overrides = {}
        self.problem = ""
        if images is not None:
            try:
                self.fonts = vf2_glyph_maker.load_fonts(images)
            except (OSError, pi.PictureError, KeyError, ValueError, IndexError) as exc:
                self.fonts = {}
                self.problem = f"The fonts could not be read ({exc})."
        self._font_changed()

    def font_name(self) -> str:
        index = self.font_box.current()
        return T.FONT_NAMES[index] if 0 <= index < len(T.FONT_NAMES) else T.FONT_NAMES[0]

    def current_font(self):
        """(GameFont, sheet) of the chosen font, or (None, None) without the game's pictures; with "As Use Unicode
        Font draws it" ticked, that font as Use Unicode Font draws it in the chosen face
        (vf2_game_text.with_unicode_font)."""
        font, sheet = self.fonts.get(self.font_name(), (None, None))
        if font is not None and self.stock_var.get():
            return T.stock_font(font), sheet
        if font is not None and self.unicode_var.get():
            face = self.unicode_face_var.get().strip() or T.DEFAULT_UNICODE_FACE
            key = (font.name, face)
            if key not in self._overrides:
                self._overrides[key] = T.with_unicode_font(font, face)
            return self._overrides[key], sheet
        return font, sheet

    def _exclusive(self, ticked: tk.BooleanVar, other: tk.BooleanVar) -> None:
        """The two "as the game draws it" views exclude each other (as the Virtual Villagers patcher's)."""
        if ticked.get():
            other.set(False)
        self._font_changed()

    @staticmethod
    def _faces() -> list[str]:
        try:
            import vf2_unicode_font
            return vf2_unicode_font.installed_faces()
        except Exception:                    # no Tk font list: the default alone
            return [T.DEFAULT_UNICODE_FACE]

    def _font_changed(self) -> None:
        font, _sheet = self.current_font()
        height = (font.line_height if font is not None else 19) + 6
        with contextlib.suppress(tk.TclError):
            ttk.Style(self.window).configure(self.style_name, rowheight=max(22, height))
        self._fill_accents()
        if self.found:
            self._fill_results()
        self.refresh()

    # ---- color and opacity
    def color(self) -> tuple:
        name = self.color_var.get()
        for label, rgb in COLORS:
            if label == name:
                return rgb
        return self.custom_rgb

    def opacity(self) -> int:
        """1 (see-through) to 255 (solid), as the Virtual Villagers patcher's Opacity box."""
        try:
            return max(1, min(255, int(self.opacity_var.get())))
        except ValueError:
            return 255

    def _color_picked(self, chosen=None) -> None:
        if self.color_var.get() == CUSTOM:
            if chosen is None:
                with contextlib.suppress(tk.TclError):
                    picked = colorchooser.askcolor(color="#%02x%02x%02x" % self.custom_rgb, parent=self.window,
                                                   title="Text color")
                    chosen = picked[0] if picked else None
            if chosen:
                self.custom_rgb = tuple(int(round(c)) for c in chosen)[:3]
        self.swatch.configure(background="#%02x%02x%02x" % self.color())
        self.refresh()

    def align(self) -> str:
        label = self.align_var.get()
        return next((key for key, text in ALIGNMENTS if text == label), ALIGN_LEFT)

    # ---- the text
    def get_text(self) -> str:
        return clean_text(self.text.get("1.0", "end-1c"))

    def set_text(self, text: str) -> None:
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.refresh()

    def insert(self, ch: str) -> None:
        self.text.insert("insert", ch)
        with contextlib.suppress(tk.TclError):
            self.text.focus_set()
        self.schedule()

    def wrap_width(self) -> int | None:
        """The wrap width in pixels (0: none), or None when the box holds something else."""
        text = self.wrap_var.get().strip()
        if not text:
            return 0
        return int(text) if text.isdigit() else None

    def _modified(self, _event=None) -> None:
        with contextlib.suppress(tk.TclError):
            self.text.edit_modified(False)
        self.schedule()

    def schedule(self) -> None:
        """Redraw a moment after the last change (typing stays smooth)."""
        if self._pending is not None:
            with contextlib.suppress(tk.TclError):
                self.window.after_cancel(self._pending)
        with contextlib.suppress(tk.TclError):
            self._pending = self.window.after(DEBOUNCE_MS, self.refresh)

    def _wrap_lines(self, event) -> None:
        for label in (self.name_label, self.status):
            label.configure(wraplength=max(300, event.width - 10))

    def _show_name_fit(self) -> None:
        limit = None
        if self.patcher is not None:
            self._watch_rows()
            limit = name_limit(self.patcher)
        line, too_long = name_fit(self.get_text(), limit)
        self.name_label.configure(text=line, foreground="#a01010" if too_long else "")

    def refresh(self) -> None:
        """Draw the text again and say what it holds."""
        self._pending = None
        text = self.get_text()
        self._show_name_fit()
        font, sheet = self.current_font()
        c = counts(font, text)
        said = status_text(c, font is not None, font.override if font is not None else None)
        wrap = self.wrap_width()
        self.image, self.boxes = None, []
        if font is None:
            said += " " + (self.problem or NO_FONTS)
        elif wrap is None:
            said += " The wrap width is a whole number of pixels (0: no wrap)."
        elif text:
            try:
                self.image, self.boxes = render_placed(font, sheet, text, self.color(), wrap, self.align(),
                                                       self.opacity())
            except (OSError, pi.PictureError, ValueError) as exc:
                said += f" This cannot be drawn: {exc}"
        if self.image is None:
            self.maker.shown.pop("text", None)
        else:
            self.maker.shown["text"] = self.image
        self.status_var.set(said)
        self._show()

    def _show(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        self._photos = []
        background = dict(BACKGROUNDS).get(self.background_var.get())
        canvas.configure(background=background or "#808080")
        if self.image is None:
            canvas.configure(scrollregion=(0, 0, 1, 1))
            return
        zoom = int(self.zoom_var.get() or 1)
        w, h = self.image.width * zoom, self.image.height * zoom
        pad = 8
        if background is None:
            checker = self._checker(w + 2 * pad, h + 2 * pad)
            canvas.create_image(0, 0, image=checker, anchor="nw")
            self._photos.append(checker)
        photo = self.image.photo(tk, self.window)
        if zoom > 1:
            photo = photo.zoom(zoom)
        canvas.create_image(pad, pad, image=photo, anchor="nw")
        self._photos.append(photo)
        if self.mark_var.get():
            for x, y, bw, bh, kind in self.boxes:
                color = MARK_COLORS.get(MARK_OF.get(kind, ""))
                if color:
                    canvas.create_rectangle(pad + x * zoom, pad + y * zoom, pad + (x + bw) * zoom - 1,
                                            pad + (y + bh) * zoom - 1, outline=color, dash=(2, 2), tags="mark")
        canvas.configure(scrollregion=(0, 0, w + 2 * pad, h + 2 * pad))

    def _checker(self, width: int, height: int):
        """A gray checkerboard (the usual sign of a clear background) of width x height, mid grays so white, black
        and colored text all show on it."""
        tile = tk.PhotoImage(master=self.window, width=2 * CHECKER, height=2 * CHECKER)
        tile.put("#5c5c5c", to=(0, 0, 2 * CHECKER, 2 * CHECKER))
        tile.put("#7c7c7c", to=(0, 0, CHECKER, CHECKER))
        tile.put("#7c7c7c", to=(CHECKER, CHECKER, 2 * CHECKER, 2 * CHECKER))
        board = tk.PhotoImage(master=self.window, width=max(1, width), height=max(1, height))
        self.window.tk.call(board, "copy", tile, "-to", 0, 0, max(1, width), max(1, height))
        self._photos.append(tile)
        return board

    # ---- the character pane
    def describe(self, ch: str) -> str:
        cp = ord(ch[0]) if len(ch) == 1 else None
        name = char_name(cp) if cp is not None else " + ".join(char_name(ord(c)) for c in ch)
        font, _sheet = self.current_font()
        label = f" {char_label(font, ch)}" if font is not None else ""
        code = code_text(cp) if cp is not None else " ".join(code_text(ord(c)) for c in ch)
        return f"{ch}  {code}  {name}{label}"

    def run_search(self) -> list[int]:
        query = self.search_var.get()
        self.found = [cp for cp in search(query) if insertable(cp)]
        self._fill_results()
        if not query.strip():
            self.search_note.configure(text="Type a name or a code first.")
        elif not self.found:
            self.search_note.configure(text="Nothing found. Try one word of the name, or a code such as U+2603.")
        else:
            more = " (the first ones only: add a word to find fewer)" if len(self.found) >= SEARCH_LIMIT else ""
            self.search_note.configure(text=f"{len(self.found)} found{more}. Double-click one, or pick it and "
                                            "click Insert.")
        return self.found

    def _fill_results(self) -> None:
        tree = self.results
        tree.delete(*tree.get_children())
        self._result_photos = []
        font, sheet = self.current_font()
        for cp in self.found:
            ch = chr(cp)
            label = char_label(font, ch) if font is not None else ""
            photo = ""
            if font is not None:
                with contextlib.suppress(OSError, pi.PictureError, ValueError, tk.TclError):
                    picture = T.render(font, sheet, T.encode(ch), (0, 0, 0))
                    photo = picture.photo(tk, self.window, max_side=64)
                    self._result_photos.append(photo)
            tree.insert("", "end", iid=str(cp), text=f" {ch}" if not photo else "", image=photo,
                        values=(code_text(cp), label, char_name(cp)))
        children = tree.get_children()
        if children:
            tree.selection_set(children[0])
            tree.see(children[0])

    def insert_found(self) -> str | None:
        selection = self.results.selection()
        if not selection:
            self.maker._tell("info", "Find a character and pick it first.")
            return None
        ch = chr(int(selection[0]))
        self.insert(ch)
        return ch

    # ---- saving: Picture Studio's size and margin
    def picture_name(self) -> str:
        return file_name(self.get_text())

    def save(self, path: str | None = None) -> Path | None:
        """"Save PNG...": the text shown, at Picture Studio's PNG size with its small clear margin (as the Virtual
        Villagers patcher's Text tab saves)."""
        self.refresh()                                   # what is saved is always the text and choices shown now
        if self.image is None or not self.get_text().strip():
            self.maker._tell("info", "Type some text first (and choose the game folder, so it can be drawn).")
            return None
        try:
            options = self.maker.export_choice()
        except pi.PictureError as exc:
            self.maker._tell("warning", str(exc))
            return None
        options.pop("upscaled_art", None)                # text is never game art
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.window, title="Save PNG", defaultextension=".png",
                                                initialfile=self.picture_name() + ".png",
                                                filetypes=[("PNG picture", "*.png")])
        if not path:
            return None
        try:
            return pi.save_png(self.image, path, **options)
        except (OSError, pi.PictureError) as exc:
            self.maker._tell("warning", f"The picture could not be saved: {exc}")
            return None
