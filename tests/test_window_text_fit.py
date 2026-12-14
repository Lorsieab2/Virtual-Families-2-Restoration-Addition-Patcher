"""Every patcher window still fits, whole, in a translation about 1.6 times as long as the English. Ported from the
Virtual Families 1 Fun Patcher's tests/test_window_text_fit.py.

A test translation of every window line (vf2_translation_strings.window_entries) is made: each line is its English
followed by more of its English, so it is at least 1.6 times as long in UTF-8, between the marks « and ». It goes
through the real file format and the real lookup (vf2_window_text.read_file / use). Then every window the patcher opens
is opened as tests/test_gui_window_layout.py opens them, at 100%, 125% and 150%, and:

* no control is on another, cut off by the window's edge or smaller than its words need (layout_problems, the same
  check);
* every word on a label, button, check box, radio button, tab, menu button or window title came through the lookup (it
  shows the marks), but for the family's own names and values from the test family's save, which are data.

The windows come into the lookup a group at a time: FIT_PENDING names the windows whose words are not all through it
yet. Their layout is checked all the same; one with every word through the lookup fails here until it is taken off,
so the list only shrinks, and the last pull request leaves it empty.

Text must fit on screen and is never cut: a window that needs more room for a long translation wraps or scrolls.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tests"))

import test_gui_window_layout as layout  # noqa: E402
import vf2_translation_format as tfmt  # noqa: E402
import vf2_translation_strings as vts  # noqa: E402
import vf2_window_text as wt  # noqa: E402

tk = pytest.importorskip("tkinter")
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the patcher's windows are Windows windows")

OPEN, CLOSE = "«", "»"
RATIO = 1.6
SCALES = tuple(sorted(layout.SCALINGS))
LABELLED = {"TLabel", "TButton", "TCheckbutton", "TRadiobutton", "TMenubutton", "Label", "Button", "Checkbutton",
            "Radiobutton", "Menubutton", "TLabelframe", "Labelframe"}
# Words on screen that are data, not the patcher's: the test family's names and the values filled into sentences. A
# lone "?" (the help buttons) is a sign, the same in every language, not a word.
DATA = re.compile(r"^[\s\d.,:;%$()+\-/#x×?]*$")
# The windows (test_gui_window_layout.WINDOWS) not all of whose words come through the lookup yet. A pull request that
# brings a window's last words through it takes the window off; none is ever added.
FIT_PENDING = frozenset(layout.WINDOWS) - {
    # the main window, the Patches and Upscaling tabs and their windows (groups A and B)
    "main-patches", "main-picture", "apply-complete", "patch-selection-settings", "difficulty-sliders",
    "skin-tone-settings", "more-events-settings",
    # the Custom Events window's frame is group A's; its report (Custom Events' own words, group K) is empty for the
    # test's game, which has no custom events
    "custom-events",
    *(f"settings-{setting_id}" for setting_id in layout._sliders.SETTING_IDS)}


def longer(english: str) -> str:
    """The English, then as much of it again as makes the whole at least RATIO times as long (UTF-8), between marks.
    The added words carry no braces, so the line keeps exactly the English's placeholders and choices. Their runs of
    spaces are one space each (column-aligned help text has long runs), so cutting them never ends in spaces that the
    trim would take back below the ratio."""
    extra = " ".join(re.sub(r"\{[^{}]*\}", "", english).replace("{", "").replace("}", "").split())
    extra = extra or "words"
    need = math.ceil(RATIO * len(english.encode("utf-8"))) - len(english.encode("utf-8"))
    pad = ""
    while len(pad.encode("utf-8")) <= need:
        pad += (" " if pad else "") + extra
    return OPEN + english + " " + pad[:max(need, 1) + 1].rstrip() + CLOSE


@pytest.fixture(scope="module")
def long_words(tmp_path_factory):
    entries = vts.window_entries()
    tf = tfmt.new_file("vf2", entries, "Long test", "en")
    for row in tf.rows:
        row.translation = longer(row.english)
    path = tmp_path_factory.mktemp("translation") / "Virtual Families 2 - Long test (TEST).txt"
    path.write_bytes(tfmt.to_bytes(tf))
    words, _code = wt.read_file(path)
    return words, entries


@pytest.fixture
def long_translation(long_words, monkeypatch):
    """The long translation in the lookup, and the Upscaling preview pane's words (the template's `patch/preview.<key>`
    lines, read through vf2_translations.patcher_text) made as long the same way."""
    import vf2_translations
    words, _entries = long_words
    wt.use(words, "en")
    monkeypatch.setattr(vf2_translations, "patcher_text",
                        lambda *_args, **_kwargs: lambda _name, english: longer(english))
    yield words
    wt.use({})


def test_the_long_translation_is_whole_and_long_enough(long_words):
    """Every window line is in it, none refused by the format's checks, each at least 1.6 times its English."""
    words, entries = long_words
    missing = [e.key for e in entries if e.key not in words]
    assert not missing, f"{len(missing)} lines refused, e.g. {missing[:5]}"
    for entry in entries:
        assert len(words[entry.key].encode("utf-8")) >= RATIO * len(entry.english.encode("utf-8"))
        assert len(words[entry.key].encode("utf-8")) <= entry.max_length


def test_every_window_still_to_fit_is_a_window():
    assert not FIT_PENDING - set(layout.WINDOWS), sorted(FIT_PENDING - set(layout.WINDOWS))


def _shown(widget) -> bool:
    """On screen: the widget and every window it is in are mapped (a page inside a canvas, as the main window's tabs,
    stays "mapped" while its tab is not the one shown)."""
    try:
        return bool(widget.winfo_viewable())
    except tk.TclError:
        return False


def unmarked(top, data=frozenset()) -> list[str]:
    """Each word on screen in `top` that did not come through the lookup, but those holding one of `data` (the test
    family's names, the test's folders)."""
    found = []

    def visit(widget):
        for child in widget.winfo_children():
            if isinstance(child, (tk.Menu, tk.Toplevel)):
                continue
            if child.winfo_class() in LABELLED and _shown(child):
                text = str(child.cget("text"))
                if text and not DATA.match(text) and OPEN not in text and not any(d and d in text for d in data):
                    found.append(f"{layout._name(child)}: {text[:80]!r}")
            elif child.winfo_class() == "TNotebook":
                for tab in child.tabs():
                    text = child.tab(tab, "text")
                    if text and OPEN not in text:
                        found.append(f"tab {text!r}")
            visit(child)
    visit(top)
    title = top.title()
    if title and OPEN not in title:
        found.append(f"window title {title!r}")
    return found


def _family_words() -> set[str]:
    """The test family's own names, which may stand alone on a label (a family member's row), and the test save
    folder's name."""
    import test_vf2_skin_tones as tones
    return {str(p["name"]) for p in getattr(tones, "FAMILY", ())} | {layout.FOLDER}


@pytest.mark.parametrize("percent", SCALES, ids=lambda s: f"{s}pct")
@pytest.mark.parametrize("name", list(layout.WINDOWS))
def test_every_window_fits_a_long_translation(name, percent, long_translation, tmp_path):
    try:
        p = layout.Patcher(tmp_path, layout.SCALINGS[percent])
    except tk.TclError as error:
        pytest.skip(f"no display available for Tk ({error})")
    try:
        windows = layout.open_window(p, name)
        assert windows, f"{name} did not open"
        problems, words = [], []
        data = _family_words() | {str(tmp_path)}      # and the test's own folders, shown as paths
        for window in windows:
            problems += layout.layout_problems(window)
            words += unmarked(window, data)
        assert not problems, f"{name} at {percent}% with a long translation:\n" + "\n".join(problems)
        if name in FIT_PENDING:
            assert words, f"{name}: every word comes through the lookup now: take it off FIT_PENDING"
        else:
            assert not words, f"{name} at {percent}%: not translated:\n" + "\n".join(words)
    finally:
        p.close()
