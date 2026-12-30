"""The Upscaling tab's preview scene (the picture kit's filter_preview.py hook, preview_scene): Virtual Families 2's
Details screen at the game's own 1024x768 with one family member on it, drawn at run time from the player's own game
folder (read only; no game art ships with the patcher). The owner, 2026-12-09: "make the pic a screenshot of the
details screen with a villager on it! for each individual games" and "for vf: use the details screen for vf1 and vf2
depending on the game / separate pics for each game".

The places below are the game's own, found once (not at run time) from theVillagerScene::DrawScene's draws and its
constructor's controls: the background VD_BG_2.jpg and upgradeMeButton.png at (0, 0), the family member at
CVillager::DrawDetailVillager(168, 253) (Picture Studio's details_plan), the five meters, the bottom bar
(main_no-comm.png's top 46 rows at y 722), the Done button (picture 297 at (4, 733)), the arrows (353 and 354 at
(50, 138) and (239, 138)) and the text controls (places, alignment, the Segoe32Bold font and colours as the
constructor makes them). The words and numbers on it are a sample family member's, not the player's.

THE GAME'S WORDS.  The labels, the Done button and the words Female and Yes are the game's own lines; with a
translation chosen in the Translations window they are drawn in it, as the game will draw them (screen_words, by each
line's string id through vf2_translations.game_lines, never by its English; a line the game would keep in English
stays English). The sample values that are not one fixed game line (the name, the numbers, the career and the likes)
stay as they are. A word is drawn whole on one line at the game's place and alignment, as the game's text control
draws it: the room the game gives a line (vf2_translation_strings.room) is what bounds its length, and a longer
translation is English, as in the game. A translated word is drawn as the game draws it with Translations and Render Unicode with
In-Game Fonts (both on by default): vf2tr_b200.dll hands the game the translation as UTF-8, and each letter is the
game font's own glyph, or the patcher-made or Windows-font glyph for a letter the font lacks (a no-break space, a
Polish or Japanese letter: vf2_game_text.render). If the game's fonts cannot be read for that, the word is drawn in
Windows-1252 with any other letter as "?", as the game shows it without the Unicode settings. Nothing is cut.
"""
from __future__ import annotations

from pathlib import Path

GAME_W, GAME_H = 1024, 768
BACKGROUND = "VD_BG_2.jpg"
UPGRADE_ME = "upgradeMeButton.png"
BOTTOM_BAR = ("main_no-comm.png", 46, 722)          # its top 46 rows, drawn at y 722
PERSON = {"sex": 1, "head": 19, "body": 22, "age": 660}
PERSON_AT = (168, 253)                               # CVillager::DrawDetailVillager
PERSON_TURN = 1                                      # the middle of the three head turns
METERS = (("progress", 50), ("happiness", 90), ("fed", 75), ("energy", 75), ("health", 100))
DONE = (297, 4, 733)                                 # picture id, x, y
DONE_FONT, DONE_TEXT_HEIGHT = "Segoe36Bold", 29
ARROWS = ((353, 50, 138), (354, 239, 138))
FONT = "Segoe32Bold"
GREY, ORANGE, PINK, BLUE, WHITE = 0xFFC5CED8, 0xFFAED2F0, 0xFFBBB7E8, 0xFFC8BC98, 0xFFFFFFFF
LEFT, CENTRE, RIGHT = 0, 1, 2
NAME = ("Rosalie", 165, 310)
# (label, its colour, x of the label's right edge, y, value)
ROWS = (
    ("Age", GREY, 152, 425, "33"), ("Gender", GREY, 152, 493, "Female"), ("Married", GREY, 152, 566, "Yes"),
    ("Children", GREY, 152, 638, "2"),
    ("Likes", ORANGE, 598, 577, "gardening"), ("Dislikes", ORANGE, 598, 633, "spiders"),
    ("Profession", PINK, 598, 33, "Artist"), ("Level", PINK, 598, 83, "2"), ("Salary", PINK, 598, 136, "$150/day"),
    ("Wants kids?", ORANGE, 598, 677, "Yes"),
)
LEFT_VALUE_GAP, RIGHT_VALUE_GAP = 37, 28             # the value's left edge after the label's right edge
METER_LABELS = (("Progress", PINK, 187), ("Happiness", BLUE, 281), ("Health", BLUE, 326), ("Fed", BLUE, 375),
                ("Energy", BLUE, 430))
METER_LABEL_X = 598
# The game line each word above is (vanilla `Virtual Families 2.exe`: the Details screen's run of GetString calls,
# 0x448E90, that makes and fills its text controls; the address of each call, then its string id). The values Yes
# and Female are the screen's choices of Yes or No (1886 or 1887) and Male or Female (1976 or 1977) for this sample.
# tests/test_vf2_preview_game_words.py checks each call and each id's English against the game's own table.
WORD_IDS = {
    "Done": (0x444A0B, 1900), "Age": (0x444C29, 1924), "Gender": (0x444D41, 1970), "Married": (0x444E56, 102),
    "Children": (0x444F6B, 103), "Likes": (0x44508D, 1972), "Dislikes": (0x4451A5, 1973),
    "Profession": (0x4452BA, 114), "Level": (0x4453CF, 104), "Salary": (0x4454E4, 123),
    "Wants kids?": (0x4455F9, 116), "Progress": (0x44570E, 105), "Happiness": (0x4457A1, 106),
    "Health": (0x445837, 1925), "Fed": (0x4458CA, 108), "Energy": (0x44595D, 109),
    "Yes": (0x445C87, 1886), "Female": (0x445CDC, 1977),
}
VALUE_WORDS = ("Yes", "Female")          # the values of ROWS that are game lines


def screen_words(choices: dict[str, str] | None = None, folder: Path | None = None) -> dict:
    """{English word of the screen: vf2_translations.GameLine}: each game word of the picture in the translation
    chosen in the Translations window (choices / folder as vf2_translations.chosen_path), else in English, with why."""
    import vf2_translations
    lines = vf2_translations.game_lines([(sid, english) for english, (_at, sid) in WORD_IDS.items()], "vf2",
                                        choices, folder)
    return {line.english: line for line in lines}


def words_log(choices: dict[str, str] | None = None, folder: Path | None = None) -> str:
    """What the preview's picture shows, for the patcher's log: its language and each word left in English, with why."""
    import vf2_translations
    words = screen_words(choices, folder)
    language, name = vf2_translations.game_language("vf2", choices, folder)
    english = [w for w in words.values() if not w.translated]
    if not language:
        why = english[0].why if english else ""
        return f"Upscaling preview: the Details screen's game words are in English ({why})."
    text = (f"Upscaling preview: the Details screen's game words are in {language} ({name}): "
            f"{len(words) - len(english)} of {len(words)} translated.")
    if english:
        text += " In English: " + "; ".join(f"{w.english} (strings/{w.string_id}: {w.why})" for w in english) + "."
    return text


def _unicode_text(fonts: dict, folder: Path, font: str, words: str, colour: int):
    """A translated `words` as the game draws it with Translations and Render Unicode with In-Game Fonts: its UTF-8
    (as vf2tr_b200.dll hands it over) drawn by vf2_game_text.render, the game font's glyphs and the patcher-made
    ones, a vf2_picture_image.Image; None when the game's fonts cannot be read. `fonts` keeps the fonts loaded."""
    try:
        import vf2_game_text as gt
        if "loaded" not in fonts:
            import vf2_glyph_maker
            import vf2_text_tool
            images = vf2_text_tool.images_folder(folder)
            fonts["loaded"] = vf2_glyph_maker.load_fonts(images) if images is not None else None
        if fonts["loaded"] is None:
            return None
        game_font, sheet = fonts["loaded"][font]
        rgb = (colour & 0xFF, (colour >> 8) & 0xFF, (colour >> 16) & 0xFF)
        return gt.render(game_font, sheet, words.encode("utf-8"), rgb)
    except Exception:                   # the picture is still drawn, in Windows-1252
        fonts["loaded"] = None
        return None


def details_scene(folder, words: dict | None = None):
    """(frame, focus): the Details screen as a vf2_picture_image.Image (1024x768 RGBA) and the family member's box
    (x, y, w, h) in game pixels. `words`: {English word: the words drawn for it} (screen_words; None: English)."""
    import vf2_art_fonts as af
    import vf2_art_meters as am
    import vf2_game_pictures as gp
    import vf2_people_pictures as pp
    import vf2_picture_image as pi

    folder = Path(folder)
    shown = {} if words is None else {english: getattr(w, "shown", w) for english, w in words.items()}
    translated = {s for english, s in shown.items() if s != english}
    fonts: dict = {}

    def say(english: str) -> str:
        return shown.get(english, english)

    files = gp.GameFiles(folder)
    art = pp.GameArt(folder)
    screen = pi.Image(GAME_W, GAME_H)

    def put(layer) -> None:
        screen.draw(gp.layer_image(files, layer), layer.x, layer.y)

    def put_cell(image_id: int, x: int, y: int):
        name, rect = gp.cell_of(files, image_id, 0)
        put(gp.Draw(name, rect, x, y))
        return rect

    def text(font: str, words: str, colour: int, x: int, y: int, align: int) -> None:
        if words in translated:
            picture = _unicode_text(fonts, folder, font, words, colour)
            if picture is not None:
                dx = x if align == LEFT else (x - picture.width if align == RIGHT else x - picture.width // 2)
                screen.draw(picture, dx, y)
                return
            words = words.encode("cp1252", "replace").decode("cp1252")
        layers = af.text_layers(files, font, words, colour, 0, 0)
        width = max((layer.x + (layer.rect[2] - layer.rect[0]) for layer in layers), default=0)
        dx = x if align == LEFT else (x - width if align == RIGHT else x - width // 2)
        for layer in layers:
            put(gp.Draw(layer.file, layer.rect, layer.x + dx, layer.y + y, make=layer.make))

    screen.draw(files.image(BACKGROUND), 0, 0)
    screen.draw(files.image(UPGRADE_ME), 0, 0)
    box = None
    for layer in pp.details_plan(pp.Person(**PERSON), PERSON_TURN, at=PERSON_AT):
        x, y = pp.where(art, layer)
        piece = art.toned_piece(layer, 0, None)
        screen.draw(piece, x, y)
        part = (x, y, x + piece.width, y + piece.height)
        box = part if box is None else (min(box[0], part[0]), min(box[1], part[1]), max(box[2], part[2]),
                                        max(box[3], part[3]))
    arts = {a.key: a for a in am.arts(files)}
    for name, percent in METERS:
        for layer in gp.resolve(files, arts[f"meters/details/{name}/{percent}"]).layers[1:]:
            put(layer)
    bar, rows, at = BOTTOM_BAR
    screen.draw(files.image(bar).sub(0, 0, GAME_W, rows), 0, at)
    image_id, x, y = DONE
    rect = put_cell(image_id, x, y)
    text(DONE_FONT, say("Done"), WHITE, x + (rect[2] - rect[0]) // 2, y + ((rect[3] - rect[1]) - DONE_TEXT_HEIGHT) // 2,
         CENTRE)
    for image_id, x, y in ARROWS:
        put_cell(image_id, x, y)
    words, x, y = NAME
    text(FONT, words, WHITE, x, y, CENTRE)
    for label, colour, x, y, value in ROWS:
        text(FONT, say(label), colour, x, y, RIGHT)
        text(FONT, say(value) if value in VALUE_WORDS else value, WHITE, x + (LEFT_VALUE_GAP if x < METER_LABEL_X else RIGHT_VALUE_GAP), y, LEFT)
    for label, colour, y in METER_LABELS:
        text(FONT, say(label), colour, METER_LABEL_X, y, RIGHT)
    if box is None:
        return None
    x0, y0 = max(0, box[0]), max(0, box[1])
    x1, y1 = min(GAME_W, box[2]), min(GAME_H, box[3])
    return screen, (x0, y0, x1 - x0, y1 - y0)


def preview_scene(folder):
    """(frame, focus) for the Upscaling tab's preview, or None when there is no folder. An unreadable folder raises;
    the preview then shows the kit's test picture and its note. The game's words are in the translation chosen in the
    Translations window (screen_words; read here, in the pane's worker: a file, no Tk)."""
    if not folder or not Path(folder).is_dir():
        return None
    return details_scene(folder, screen_words())
