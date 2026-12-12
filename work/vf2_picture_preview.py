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


def details_scene(folder):
    """(frame, focus): the Details screen as a vf2_picture_image.Image (1024x768 RGBA) and the family member's box
    (x, y, w, h) in game pixels."""
    import vf2_art_fonts as af
    import vf2_art_meters as am
    import vf2_game_pictures as gp
    import vf2_people_pictures as pp
    import vf2_picture_image as pi

    folder = Path(folder)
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
    text(DONE_FONT, "Done", WHITE, x + (rect[2] - rect[0]) // 2, y + ((rect[3] - rect[1]) - DONE_TEXT_HEIGHT) // 2,
         CENTRE)
    for image_id, x, y in ARROWS:
        put_cell(image_id, x, y)
    words, x, y = NAME
    text(FONT, words, WHITE, x, y, CENTRE)
    for label, colour, x, y, value in ROWS:
        text(FONT, label, colour, x, y, RIGHT)
        text(FONT, value, WHITE, x + (LEFT_VALUE_GAP if x < METER_LABEL_X else RIGHT_VALUE_GAP), y, LEFT)
    for label, colour, y in METER_LABELS:
        text(FONT, label, colour, METER_LABEL_X, y, RIGHT)
    if box is None:
        return None
    x0, y0 = max(0, box[0]), max(0, box[1])
    x1, y1 = min(GAME_W, box[2]), min(GAME_H, box[3])
    return screen, (x0, y0, x1 - x0, y1 - y0)


def preview_scene(folder):
    """(frame, focus) for the Upscaling tab's preview, or None when there is no folder. An unreadable folder raises;
    the preview then shows the kit's test picture and its note."""
    if not folder or not Path(folder).is_dir():
        return None
    return details_scene(folder)
