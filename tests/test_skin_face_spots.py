"""Skin Tones: every light spot on a face is skin (the owner, 2026-12-11: "Make sure all light spots are covered on
the face!!!", "Look at the hair color first and note its shape." and "use learning to paint the right pixels!!!").

runtime/tools/skin_face_spots.py: the reviewed list FACE_SPOTS (runtime/tools/skin_face_spots_list.py) of the light
face pixels the by-eye review kept as skin; skin_mask_rules.apply_rules tones them after the forehead light pass.
The list tests need nothing; the shipped-mask tests need the game art from the Skin Tones workbench
(VF2_SKIN_WORKBENCH: its "VF2" folder, read only) and skip without it."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import skin_face_spots as FS  # noqa: E402

WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")
HEADS = ("male_heads00", "male_heads10", "female_heads00", "female_heads10", "bigheads00", "bigheads10")
# the reviewed list, per sheet: (cells, pixels)
LISTED = {"male_heads00": (50, 52), "male_heads10": (43, 43), "female_heads00": (8, 8),
          "female_heads10": (9, 11), "bigheads00": (3, 3), "bigheads10": (10, 12)}


def _size(sheet):
    return (94, 99) if sheet.startswith("bigheads") else (56, 56)


def test_the_list_is_the_reviewed_one():
    table = FS.FACE_SPOTS["VF2"]
    for sheet, (cells, pixels) in LISTED.items():
        mine = {k: v for k, v in table.items() if k[0] == sheet}
        assert len(mine) == cells, sheet
        assert sum(len(FS.pixels(v)) for v in mine.values()) == pixels, sheet
    assert {k[0] for k in table} == set(HEADS)
    assert "VF1" not in FS.FACE_SPOTS          # VF1's heads are its own; nothing is listed for them here


# The owner, 2026-12-13 (VF2's bald old man, male_heads00 and male_heads10 row 48): the light scalp pixels by the crest
# and on the shaved sides are skin, the brows never.  (sheet, column): (x, y) in the cell (56 x 56), toned; then the
# brow pixels by them, left as drawn.  The crest edge of male_heads10 column 3 (23, 16) is FACE_SPOTS' own.
SCALP = {("male_heads10", 0): ((27, 16), (28, 16), (22, 22)), ("male_heads10", 1): ((26, 16), (27, 16), (22, 22)),
         ("male_heads10", 2): ((25, 16), (26, 16), (33, 22)),
         ("male_heads10", 3): ((23, 16), (24, 16), (25, 16), (32, 22)),
         ("male_heads10", 8): ((23, 15), (24, 15)), ("male_heads10", 9): ((31, 15), (32, 15)),
         ("male_heads10", 10): ((31, 15), (32, 15)), ("male_heads10", 11): ((25, 21), (29, 21)),
         ("male_heads00", 0): ((25, 16), (22, 21)), ("male_heads00", 1): ((22, 21),),
         ("male_heads00", 2): ((25, 16), (26, 16), (32, 21)), ("male_heads00", 3): ((32, 21),),
         ("male_heads00", 11): ((25, 21), (29, 21))}
BROWS = {("male_heads10", 0): tuple((x, 21) for x in range(35, 39)), ("male_heads10", 8): ((23, 17), (24, 17)),
         ("male_heads10", 9): tuple((x, 17) for x in range(30, 33)), ("male_heads10", 10): ((31, 17), (32, 17))}


def test_the_old_mans_scalp_highlights_are_toned_and_his_brows_are_not():
    """Row 48 of both small male head sheets: every SCALP pixel is in the shipped mask (as skin, not the outline), no
    BROWS pixel is."""
    import vf2_skin_art as A
    masks = {}
    for sheet in ("male_heads00", "male_heads10"):
        w, h, weights = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
        masks[sheet] = np.frombuffer(weights, np.uint8).reshape(h, w)
    for table, want in ((SCALP, True), (BROWS, False)):
        for (sheet, col), pixels in table.items():
            for x, y in pixels:
                v = int(masks[sheet][48 * 56 + y, col * 56 + x])
                assert (v == 255) if want else (v == 0), f"{sheet} row 48 col {col} ({x}, {y}): {v}"


def test_listed_pixels_are_in_their_cells_once():
    import skin_masks_from_descriptions as D
    for (sheet, r, c), text in FS.FACE_SPOTS["VF2"].items():
        cols, rows, kind = D.LAYOUT[sheet]
        assert kind == "head" and 0 <= r < rows and 0 <= c < cols
        pts = FS.pixels(text)
        assert len(set(pts)) == len(pts), (sheet, r, c)
        h, w = _size(sheet)
        assert all(0 <= x < w and 0 <= y < h for x, y in pts), (sheet, r, c)
        assert FS.text_of(pts) == text


def test_every_listed_pixel_is_toned_and_none_is_an_eye_white():
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    Image = pytest.importorskip("PIL.Image")
    pytest.importorskip("scipy")
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    for sheet in HEADS:
        art = np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Game art (locked).png").convert("RGBA"))
        w, h, weights = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
        mask = (np.frombuffer(weights, np.uint8).reshape(h, w) > 0)[:art.shape[0], :art.shape[1]]
        mask &= art[..., 3] > 0
        for (s, r, c) in FS.FACE_SPOTS["VF2"]:
            if s != sheet:
                continue
            sl = D.cell(art, sheet, r, c)
            listed = FS.listed("VF2", sheet, r, c, mask[sl].shape)
            assert mask[sl][listed].all(), (sheet, r, c)
            assert not (listed & D.eye_whites(art[sl], mask[sl])).any(), (sheet, r, c)
