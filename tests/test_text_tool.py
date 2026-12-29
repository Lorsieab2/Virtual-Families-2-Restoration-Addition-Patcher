"""Picture Studio's Text tab, "Game Text..." on the Tools tab (src/vf2_text_tool.py): any text drawn in the game's
own fonts and saved as a PNG.

Always run: the accent groups, the character search by name and by code, the status counts, the text encoded
(vf2_game_text.encode) before it is drawn, the export choices (Picture Studio's own). With the original game's
Images (work/vanilla_runtime_payload or VF2_VANILLA_GAME_DIR), else skipped: the letters drawn, aligned and faded,
the PNG sizes, and the tab built off-screen (skipped without a display).
"""
from __future__ import annotations

import json
import os
import struct
import sys
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_game_text as T  # noqa: E402
import vf2_picture_image as pi  # noqa: E402
import vf2_picture_maker as pm  # noqa: E402
import vf2_text_tool as tt  # noqa: E402

GAME_DIR = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
HAVE_FONTS = all((GAME_DIR / "Images" / f"{n}.png").is_file() for n in T.FONT_NAMES)
needs_fonts = pytest.mark.skipif(not HAVE_FONTS, reason="no original game folder (work/vanilla_runtime_payload)")


@pytest.fixture(scope="module")
def fonts():
    if not HAVE_FONTS:
        pytest.skip("no original game folder (work/vanilla_runtime_payload)")
    import vf2_glyph_maker
    return vf2_glyph_maker.load_fonts(GAME_DIR / "Images")


def _png_size(path: Path) -> tuple:
    data = path.read_bytes()
    assert data[:8] == pi.PNG_MAGIC
    return struct.unpack(">II", data[16:24])


# ====================================================================== accents
def test_every_accent_is_one_named_character():
    assert len(tt.ACCENTS) == 12
    for language, letters in tt.ACCENTS.items():
        assert letters, language
        assert len(set(letters)) == len(letters), language            # no letter twice in a language
        for ch in letters:
            assert len(ch) == 1, (language, ch)
            assert unicodedata.normalize("NFC", ch) == ch, (language, ch)
            assert unicodedata.name(ch, None), (language, ch)
            assert tt.insertable(ord(ch))


def test_the_languages_asked_for_have_their_letters():
    for language, must in (("Turkish", "ıİğĞşŞ"), ("Romanian", "șțȘȚ"), ("German", "ßẞäÖ"), ("Polish", "łŁąŻ"),
                           ("Czech", "řůŘŮ"), ("Hungarian", "őűŐŰ"), ("French", "œŒçÿŸ"), ("Spanish", "ñÑ¿¡"),
                           ("Portuguese", "ãõÃ"), ("Italian", "ìò")):
        for ch in must:
            assert ch in tt.ACCENTS[language], (language, ch)
    nordic = next(v for k, v in tt.ACCENTS.items() if k.startswith("Nordic"))
    for ch in "åæøðþÅÆØÐÞ":
        assert ch in nordic
    vietnamese = tt.ACCENTS["Vietnamese"]
    assert len(vietnamese) == 2 * (7 + 12 * 5)                       # ă â ê ô ơ ư đ, 12 vowels x 5 tones, both cases
    for ch in "ăâđêôơưệỘửỹẠ":
        assert ch in vietnamese
    assert "ș" in tt.ACCENTS["Romanian"] and "ş" not in tt.ACCENTS["Romanian"]   # comma below, not cedilla


# ====================================================================== any character
def test_codes_are_read_in_every_usual_form():
    assert tt.parse_code("U+2603") == 0x2603
    assert tt.parse_code("u+2603") == 0x2603
    assert tt.parse_code("2603") == 0x2603
    assert tt.parse_code("0x2603") == 0x2603
    assert tt.parse_code("U+12000") == 0x12000
    assert tt.parse_code(" U+1F600 ") == 0x1F600
    assert tt.parse_code("face") is None               # all hex letters, but a word: a name
    assert tt.parse_code("snowman") is None
    assert tt.parse_code("U+110000") is None           # past the last code point
    assert tt.parse_code("D800") is None               # half of a UTF-16 pair: not a character
    assert tt.parse_code("") is None


def test_search_by_name_and_by_code():
    assert tt.search("snowman")[0] == 0x2603
    assert tt.search("U+2603")[0] == 0x2603
    assert tt.search("2603")[0] == 0x2603
    assert tt.search("U+12000")[0] == 0x12000
    assert unicodedata.name(chr(0x12000)) == "CUNEIFORM SIGN A"
    found = tt.search("smiling face")
    assert 0x263A in found and 0x1F642 in found               # white smiling face, slightly smiling face
    assert all("SMILING" in unicodedata.name(chr(c)) and "FACE" in unicodedata.name(chr(c)) for c in found)
    assert tt.search("☃") == [0x2603]                   # a pasted character finds itself
    assert tt.search("𒀀") == [0x12000]
    assert tt.search("a")[0] == ord("a")
    assert len(tt.search("latin")) == tt.SEARCH_LIMIT
    assert tt.search("") == [] and tt.search("   ") == []
    assert tt.search("no such character name at all") == []


def test_only_real_characters_are_inserted():
    assert tt.insertable(0x2603) and tt.insertable(0x12000) and tt.insertable(0x1F600) and tt.insertable(0x09)
    assert not tt.insertable(0xD800) and not tt.insertable(0x0378) and not tt.insertable(0x07)
    assert tt.char_name(0x2603) == "Snowman"
    assert tt.char_name(0x0378) == "Not a character yet"
    assert tt.code_text(0x41) == "U+0041" and tt.code_text(0x12000) == "U+12000"


def test_halves_of_utf16_pairs_are_joined_or_dropped():
    assert tt.clean_text("a😀b") == "a\U0001F600b"
    assert tt.clean_text("a\ud83db") == "ab"
    assert tt.clean_text("plain é") == "plain é"


# ====================================================================== the text: encoded, counted
def test_the_text_is_encoded_before_it_is_drawn(monkeypatch):
    seen = []

    def fake_render(font, sheet, raw, rgb=(255, 255, 255), *, max_width=0, background=None):
        seen.append((raw, rgb, max_width))
        return pi.Image(1, 1)

    monkeypatch.setattr(T, "render", fake_render)
    tt.render_text(None, None, "café", (1, 2, 3), 0)
    tt.render_text(None, None, "Łódź ☃", (255, 255, 255), 120)
    tt.render_text(None, None, "a😀", (0, 0, 0), -5)
    assert seen[0] == (b"caf\xe9", (1, 2, 3), 0)                       # Latin-1 stays one byte, as a save keeps it
    assert seen[1] == (b"\xc5\x81\xf3d\xc5\xba \xe2\x98\x83", (255, 255, 255), 120)   # per character: ó is one byte
    assert seen[2] == ("a\U0001F600".encode("utf-8"), (0, 0, 0), 0)
    assert seen[0][0] == T.encode("café") and seen[1][0] == T.encode("Łódź ☃")


def test_counts_without_a_game_folder():
    c = tt.counts(None, "Zoë 👩🏽‍💻\nhi")
    assert c["characters"] == T.length("Zoë 👩🏽‍💻\nhi") == 8
    assert c["bytes"] == len(T.encode("Zoë 👩🏽‍💻\nhi"))
    assert (c["game"], c["patcher"], c["missing"]) == (0, 0, 0)
    assert tt.status_text(c, False) == f"8 characters; stored size {c['bytes']} bytes."


@needs_fonts
def test_counts_say_where_each_letter_comes_from(fonts):
    font, _sheet = fonts["Segoe24"]
    text = "Ab é\nŁ☃𒀀͸"
    c = tt.counts(font, text)
    assert c["characters"] == T.length(text) == 9          # the line break is a character too
    assert c["bytes"] == len(T.encode(text))
    assert c["game"] == 4                                  # A b space é
    assert c["patcher"] == 3                               # Ł (patcher-made), ☃ (patcher-made), 𒀀 (Windows font)
    assert c["missing"] == 1                               # an unassigned code point: no face may draw it
    said = tt.status_text(c)
    assert "From the game font: 4. Patcher-made: 3. Missing (drawn as a box): 1." in said
    assert tt.char_label(font, "é") == "(game font)"
    assert tt.char_label(font, "Ł") == "(patcher-made)"
    assert tt.char_label(font, "͸") == "(missing: box)"
    # a private-use character is assigned: the bundled Last Resort draws its block symbol instead of a box
    assert tt.char_label(font, "\U0010FFFD") == "(patcher-made from Last Resort High-Efficiency)"


@needs_fonts
def test_drawn_text_is_the_games_render(fonts):
    font, sheet = fonts["Segoe32Bold"]
    image = tt.render_text(font, sheet, "Hello ☃\nwörld", (0x80, 0x4C, 0x05))
    assert image == T.render(font, sheet, T.encode("Hello ☃\nwörld"), (0x80, 0x4C, 0x05))
    assert image.height == 2 * font.line_height
    colours = {bytes(image.data[i:i + 3]) for i in range(0, len(image.data), 4) if image.data[i + 3]}
    assert colours and all(c[0] <= 0x80 and c[1] <= 0x4C and c[2] <= 0x05 for c in colours)   # tinted by AND
    wrapped = tt.render_text(font, sheet, "one two three four five six", wrap_width=60)
    assert wrapped.height > font.line_height and wrapped.width <= 60 + font.line_height


# ====================================================================== export
def test_export_choices_are_the_picture_makers():
    for args in (("1x",), ("2x",), ("4x",), ("custom", "300", ""), ("custom", "", "40", False)):
        assert tt.export_options(*args) == pm.export_options(*args)
    with pytest.raises(pi.PictureError):
        tt.export_options("custom", "abc", "")


def test_file_names():
    """As the Virtual Villagers patcher's Text tab names them: the first line, 40 characters at most, or "text"."""
    assert tt.file_name("Hello: world?\nsecond") == "Hello- world-"
    assert tt.file_name("\n\n") == "text"
    assert tt.file_name("x" * 100) == "x" * 40


@needs_fonts
def test_png_sizes(fonts, tmp_path):
    font, sheet = fonts["Segoe24"]
    image = tt.render_text(font, sheet, "Size ☃")
    base = image.cropped(pi.MARGIN)
    for size, factor in (("1x", 1), ("2x", 2), ("4x", 4)):
        path = pi.save_png(image, tmp_path / f"{size}.png", **tt.export_options(size))
        assert _png_size(path) == (base.width * factor, base.height * factor)
    path = pi.save_png(image, tmp_path / "custom.png", **tt.export_options("custom", "500", ""))
    assert _png_size(path)[0] == 500
    path = pi.save_png(image, tmp_path / "bare.png", **tt.export_options("1x", margin=False))
    assert _png_size(path) == (base.width - 2 * pi.MARGIN, base.height - 2 * pi.MARGIN)
    corner = pi.load_png(tmp_path / "1x.png", fast=False).pixel(0, 0)
    assert corner[3] == 0                                                  # a clear background


# ====================================================================== the window
@pytest.fixture
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception as exc:
        pytest.skip(f"no display available for Tk ({exc})")
    root.withdraw()
    yield root
    try:
        root.destroy()
    except Exception:
        pass


def test_tk_keeps_every_character(tk_root):
    """Tk 8.6 holds characters past U+FFFF (Python hands them over as UTF-16 pairs and gets them back whole)."""
    import tkinter as tk
    box = tk.Text(tk_root)
    text = "a\U0001F600b\U00012000 👩🏽‍💻 é́"
    box.insert("1.0", text)
    assert tt.clean_text(box.get("1.0", "end-1c")) == text


def test_game_text_opens_picture_studio_on_its_text_tab(tk_root, tmp_path, monkeypatch):
    """As the Virtual Villagers patcher's Game Text... (vv_fun_patcher_gui.py _game_text_tool): no window of its own."""
    import offline_vf2_patcher_gui as gui
    import vf2_save_backup as sb
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    app = gui.VF2PatcherGUI(tk_root)
    maker = app.game_text()
    assert maker.window.title() == "Picture Studio" and "game_text" in app.help_keys
    assert maker.notebook.select() == str(maker.text_tab.frame)
    assert [maker.notebook.tab(t, "text") for t in maker.notebook.tabs()] == [
        "From my save", "Make your own", "Text", "Everything", "My pictures"]
    maker.notebook.select(maker.notebook.tabs()[0])
    assert app.game_text() is maker and app.picture_maker() is maker               # one Picture Studio
    assert maker.notebook.select() == str(maker.text_tab.frame)
    tab = maker.text_tab
    assert [tab.picker.tab(t, "text") for t in tab.picker.tabs()] == ["Accents", "Any character"]
    assert list(tab.font_box.cget("values")) == [T.FONT_TITLES[n] for n in T.FONT_NAMES]
    assert not hasattr(tt, "TextTool") and not hasattr(tt, "open_text_tool")      # the window is gone
    maker.close()


def _labels(widget, kind):
    out = []
    for child in widget.winfo_children():
        if child.winfo_class() == kind:
            out.append(child.cget("text"))
        out += _labels(child, kind)
    return out


def test_the_name_fit_line_without_the_patcher_gives_both_limits():
    """VV's name-fit line (vv_pictures_text_tab.py _show_name_fit), for a family member's name, when Picture Studio
    has no patcher rows to read: the bytes as the game stores it, against the stock game's box (vf2_names.MEMBER_ROOM,
    18) and the Unicode settings' own limit (NAME_BOX_BYTES), red past the stock game's."""
    import vf2_names
    both = "the stock game (18) and Render Unicode with In-Game Fonts or Use Unicode Font (1,200)"
    assert vf2_names.MEMBER_ROOM == 18 and T.NAME_BOX_BYTES == 1200 and not hasattr(tt, "STOCK_NAME_BYTES")
    assert tt.NAME_LIMITS == (("the stock game", vf2_names.MEMBER_ROOM),
                              ("Render Unicode with In-Game Fonts or Use Unicode Font", T.NAME_BOX_BYTES))
    assert tt.name_fit("Anna") == (f"As a family member's name: 4 bytes as the game stores it; fits {both}.", False)
    assert tt.name_fit("x" * 18)[1] is False
    assert tt.name_fit("é" * 18)[1] is False            # é is one byte as stored (vf2_game_text.encode)
    line, too_long = tt.name_fit("x" * 19)
    assert too_long and line == ("As a family member's name: 19 bytes as the game stores it; too long for the stock "
                                 "game (18); fits Render Unicode with In-Game Fonts or Use Unicode Font (1,200).")
    line, too_long = tt.name_fit("☃" * 7)               # 3 bytes each as stored
    assert too_long and line.startswith("As a family member's name: 21 bytes")
    line, too_long = tt.name_fit("x" * 1201)
    assert too_long and line == ("As a family member's name: 1,201 bytes as the game stores it; too long for the "
                                 "stock game (18), Render Unicode with In-Game Fonts or Use Unicode Font (1,200).")
    assert tt.name_fit("a\nb") == ("As a family member's name: 3 bytes as the game stores it; a name is one line.",
                                   True)


class _Row:
    """A patcher row's tick (a BooleanVar's get and set, without Tk)."""

    def __init__(self, value: bool = False) -> None:
        self.value = value

    def get(self) -> bool:
        return self.value

    def set(self, value: bool) -> None:
        self.value = value


def test_the_name_limit_is_the_ticked_rows():
    """The patcher's own rows, as ticked now: either Unicode row ticked, 1,200 bytes named by that row's label;
    neither, the stock game's 18; red only past the limit that applies; no rows, no limit (both are given)."""
    from types import SimpleNamespace
    rows = {i: _Row() for i in tt.UNICODE_SETTINGS}
    labels = {"render_unicode_in_game_fonts": "Render Unicode with In-Game Fonts",
              "use_unicode_font": "Use Unicode Font (overrides in-game fonts)"}
    patcher = SimpleNamespace(setting_vars=rows, settings={i: SimpleNamespace(label=t) for i, t in labels.items()})
    assert tt.name_limit(patcher) == ("the stock game", 18)
    for setting_id, label in labels.items():
        rows[setting_id].set(True)
        assert tt.name_limit(patcher) == (label, 1200)
        rows[setting_id].set(False)
    assert tt.name_limit(SimpleNamespace()) is None and tt.name_limit(SimpleNamespace(setting_vars={})) is None
    stock, unicode = ("the stock game", 18), ("Render Unicode with In-Game Fonts", 1200)
    assert tt.name_fit("x" * 18, stock) == (
        "As a family member's name: 18 bytes as the game stores it (the stock game holds 18); fits.", False)
    assert tt.name_fit("x" * 19, stock) == (
        "As a family member's name: 19 bytes as the game stores it (the stock game holds 18); too long.", True)
    assert tt.name_fit("x" * 19, unicode) == ("As a family member's name: 19 bytes as the game stores it (Render "
                                              "Unicode with In-Game Fonts holds 1,200); fits.", False)
    assert tt.name_fit("x" * 1201, unicode)[1] is True
    assert tt.name_fit("a\nb", unicode)[0].endswith("; a name is one line.") and tt.name_fit("a\nb", unicode)[1]


def test_the_name_fit_line_follows_the_patchers_rows(tk_root, tmp_path, monkeypatch):
    """Picture Studio opened from the patcher reads its "Render Unicode with In-Game Fonts" and "Use Unicode Font"
    rows, and says the line again when either changes while it is open, and when the Text tab is shown."""
    import offline_vf2_patcher_gui as gui
    import vf2_save_backup as sb
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    app = gui.VF2PatcherGUI(tk_root)
    sys.path.insert(0, str(ROOT / "work"))                   # the exporter lives in work/ only
    import export_offline_patch_bundle as exporter
    wanted = {"core_executable", *tt.UNICODE_SETTINGS}
    settings = [dict(row) for row in exporter.SETTINGS if row["id"] in wanted]
    assets = [{"file_path": f"Images/{row['id']}.png", "source_path": "payload/x", "source_sha256": "0" * 64,
               "requires": [row["id"]]} for row in settings]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"manifest_version": 1, "settings": settings, "asset_patches": assets}),
                        encoding="utf-8")
    app.manifest_var.set(str(manifest))
    assert app.load_manifest_settings()
    rows = app.setting_vars
    rows["render_unicode_in_game_fonts"].set(True)
    rows["use_unicode_font"].set(False)
    maker = app.game_text()
    maker.quiet = True
    tab = maker.text_tab
    tab.set_text("x" * 25)

    def line():
        return tab.name_label.cget("text"), str(tab.name_label.cget("foreground"))
    assert app.settings["render_unicode_in_game_fonts"].label == "Render Unicode with In-Game Fonts"
    assert line() == ("As a family member's name: 25 bytes as the game stores it (Render Unicode with In-Game Fonts "
                      "holds 1,200); fits.", "")
    rows["render_unicode_in_game_fonts"].set(False)                     # unticked while open
    assert line() == ("As a family member's name: 25 bytes as the game stores it (the stock game holds 18); "
                      "too long.", "#a01010")
    rows["use_unicode_font"].set(True)
    assert line()[0].startswith(f"As a family member's name: 25 bytes as the game stores it "
                                f"({app.settings['use_unicode_font'].label} holds 1,200); fits.")
    tk_root.update()
    tab.close()                                                         # no longer told: shown again reads them
    monkeypatch.setattr(tab, "schedule", lambda: None)                  # and no redraw says it meanwhile
    rows["use_unicode_font"].set(False)
    assert "holds 1,200" in line()[0]
    maker.notebook.select(maker.notebook.tabs()[0])
    tk_root.update()
    maker.notebook.select(tab.frame)
    tk_root.update()
    assert "(the stock game holds 18); too long." in line()[0]
    maker.close()


def test_the_tab_as_the_virtual_villagers_patchers(tk_root, tmp_path):
    """VV's wording (vv_pictures_text_tab.py), with American spelling, and its sample with accents and Clear."""
    maker = pm.PictureMaker(tk_root, [], str(tmp_path))
    maker.quiet = True
    tab = maker.text_tab
    assert tab.get_text() == "Welcome home!\nCafé à la crème, Łódź, Ångström"
    labels = _labels(tab.frame, "TLabel")
    for word in ("Font:", "Align:", "Color:", "Opacity:", "Background:", "patcher-made", "generated", "emoji"):
        assert word in labels, word
    checks = _labels(tab.frame, "TCheckbutton")
    assert "Outline the letters that are not the game's own (preview only)" in checks and tab.mark_var.get()
    assert {"Clear", "Save PNG..."} <= set(_labels(tab.frame, "TButton"))
    assert list(tab.align_box.cget("values")) == [
        "Left (the game's text draw)", "Centered (the game's: every line starts where the widest starts)",
        "Center each line", "Right"]
    assert tab.background_var.get() == "Dark" and list(dict(tt.BACKGROUNDS)) == [
        "Dark", "Light", "Grass green", "Black", "White", "Clear (checkerboard)"]
    assert tt.CUSTOM == "Custom color..." and tab.opacity_var.get() == "255"
    assert str(tab.text.cget("wrap")) == "none" and str(tab.text.cget("xscrollcommand"))
    assert tab.image is None and "The game's fonts were not found: click \"Find game...\"." in tab.status_var.get()
    assert tab.save(str(tmp_path / "x.png")) is None and "Type some text first" in maker.last_message
    tab.set_text("Hi")
    assert tab.status_var.get().startswith("2 characters; stored size 2 bytes.")
    assert tab.name_label.cget("text").startswith("As a family member's name: 2 bytes as the game stores it; fits ")
    tab.set_text("x" * 19)
    assert "too long for the stock game (18)" in tab.name_label.cget("text")
    assert str(tab.name_label.cget("foreground")) == "#a01010"
    tab.set_text("")
    assert tab.get_text() == ""
    maker.close()


@needs_fonts
def test_aligned_and_faded(fonts):
    font, sheet = fonts["Segoe24"]
    text = "a\nwide line"
    plain, boxes = tt.render_placed(font, sheet, text)
    assert plain == tt.render_text(font, sheet, text)                  # left: the game's draw, exactly
    placed = T.draw_string(font, T.encode("a"), 0, 0) + T.draw_string(font, T.encode("wide line"), 0, 0)
    assert {k for *_xywh, k in boxes} == {"game"} and len(boxes) == len(placed)
    assert tt.render_placed(font, sheet, text, align=tt.ALIGN_CENTER)[0] == plain
    short = T.get_width(font, T.encode("a"))
    wide = T.get_width(font, T.encode("wide line"))
    _right, rboxes = tt.render_placed(font, sheet, text, align=tt.ALIGN_RIGHT)
    assert rboxes[0][0] == wide - short
    _mid, mboxes = tt.render_placed(font, sheet, text, align=tt.ALIGN_CENTER_LINES)
    assert mboxes[0][0] == wide // 2 - short // 2
    faded, _b = tt.render_placed(font, sheet, text, opacity=128)
    assert faded == pi.game_faded(plain, 128 / 255.0) and faded != plain
    _img, made = tt.render_placed(font, sheet, "a\u2603")
    assert [k for *_xywh, k in made][0] == "game" and made[1][4] != "game"            # the snowman is not the game's


@needs_fonts
def test_the_fonts_are_read_again_when_the_copy_changes(tk_root, tmp_path):
    """Picture Studio's copy keeps its folder when it is made from another game folder, or from changed pictures."""
    from types import SimpleNamespace
    images = tmp_path / "Images"
    images.mkdir()
    for name in T.FONT_NAMES:
        (images / f"{name}.png").write_bytes((GAME_DIR / "Images" / f"{name}.png").read_bytes())
    maker = pm.PictureMaker(tk_root, [], "")
    maker.quiet = True
    tool = maker.text_tab
    maker.art = SimpleNamespace(folder=tmp_path)
    tool.load_fonts()
    first = tool.fonts
    assert first
    tool.load_fonts()
    assert tool.fonts is first                                        # nothing changed: not read again
    sheet = first["Segoe24"][1]
    changed = pi.Image(sheet.width, sheet.height, bytearray(sheet.data))
    changed.data[:4] = b"\x01\x02\x03\xff"
    pi.save_png(changed, images / "Segoe24.png", crop=False)
    tool.load_fonts()
    assert tool.fonts["Segoe24"][1] == changed != sheet
    maker.close()


@needs_fonts
def test_the_tab_draws_picks_and_saves(tk_root, tmp_path):
    maker = pm.PictureMaker(tk_root, [], str(GAME_DIR))
    maker.quiet = True
    tool = maker.text_tab
    assert set(tool.fonts) == set(T.FONT_NAMES) and tool.fonts_from == pm.people_copy() / "Images"
    tool.set_text("Hello")
    assert tool.image == T.render(*tool.current_font(), T.encode("Hello"), (255, 255, 255))
    assert maker.shown["text"] is tool.image
    assert tool.status_var.get() == ("5 characters; stored size 5 bytes. From the game font: 5. Patcher-made: 0. "
                                     "Missing (drawn as a box): 0.")
    # accents: a button inserts its letter at the cursor
    tool.language_box.set("Turkish")
    tool._fill_accents()
    tool.text.mark_set("insert", "end")
    tool.accent_buttons["ş"].invoke()
    assert tool.get_text() == "Helloş"
    assert "(patcher-made)" in tool.describe("ş")
    # any character: by code, then inserted
    tool.search_var.set("U+12000")
    assert tool.run_search()[0] == 0x12000
    assert tool.results.set(tool.results.selection()[0], "from").startswith("(patcher-made")
    assert tool.insert_found() == "\U00012000"
    tool.refresh()
    assert tool.get_text() == "Helloş\U00012000"
    assert "Patcher-made: 2." in tool.status_var.get()
    # the letters that are not the game's own are outlined (preview only)
    tool._show()
    assert len(tool.canvas.find_withtag("mark")) == 2
    tool.mark_var.set(False)
    tool._show()
    assert not tool.canvas.find_withtag("mark")
    # font, color, opacity, zoom, background
    tool.font_box.current(3)
    tool._font_changed()
    assert tool.image.height == T.load_font("Segoe36Bold").line_height
    tool.color_var.set(tt.CUSTOM)
    tool._color_picked(chosen=(255, 0, 0))
    reds = {bytes(tool.image.data[i:i + 3]) for i in range(0, len(tool.image.data), 4) if tool.image.data[i + 3]}
    assert reds and all(c[1] == 0 and c[2] == 0 for c in reds)
    solid = tool.image
    tool.opacity_var.set("100")
    tool.refresh()
    assert tool.image == pi.game_faded(solid, 100 / 255.0)
    tool.opacity_var.set("255")
    for zoom in tt.ZOOMS:
        tool.zoom_var.set(zoom)
        for name, _color in tt.BACKGROUNDS:
            tool.background_var.set(name)
            tool._show()
    assert tool.canvas.bbox("all") is not None
    # wrap
    tool.wrap_var.set("abc")
    tool.refresh()
    assert tool.image is None and "whole number of pixels" in tool.status_var.get()
    tool.wrap_var.set("0")
    # saving: Picture Studio's own size and margin
    maker.size_var.set("2x")
    saved = tool.save(str(tmp_path / "text.png"))
    assert saved is not None
    base = tool.image.cropped(pi.MARGIN)
    assert _png_size(saved) == (2 * base.width, 2 * base.height)
    maker.margin_var.set(False)
    bare = tool.save(str(tmp_path / "bare.png"))
    assert _png_size(bare) == (2 * (base.width - 2 * pi.MARGIN), 2 * (base.height - 2 * pi.MARGIN))
    maker.size_var.set("custom")
    maker.width_var.set("x")
    assert tool.save(str(tmp_path / "bad.png")) is None and "whole number" in maker.last_message
    maker.close()
