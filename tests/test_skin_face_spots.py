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
LISTED = {"male_heads00": (50, 52), "male_heads10": (42, 42), "female_heads00": (8, 8),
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
