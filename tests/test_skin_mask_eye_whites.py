"""The owner's rule: eye whites are never toned (the 2026-12-04 head sweep found their slightly off-white corner and edge
pixels toned, which makes eyes look smaller in Ebony). No shipped head mask has a pixel that
runtime/tools/skin_masks_from_descriptions.py's eye_whites() finds: near-white and touching a pupil or an iris (or
such a pixel). The masks before the sweep had 2,335. Needs the game art, taken from the Skin Tones workbench
(VF2_SKIN_WORKBENCH: its "VF2" folder, read only); skipped without it."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "src"))

WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")
HEADS = ("female_heads00", "female_heads10", "male_heads00", "male_heads10", "bigheads00", "bigheads10")


def test_no_eye_white_is_toned():
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    np = pytest.importorskip("numpy")
    Image = pytest.importorskip("PIL.Image")
    import skin_masks_from_descriptions as D
    found = {}
    for sheet in HEADS:
        art = np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Game art (locked).png").convert("RGBA"))
        mask = np.array(Image.open(ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").convert("L"))
        mask = mask[:art.shape[0], :art.shape[1]] > 0
        cols, rows, _kind = D.LAYOUT[sheet]
        n = 0
        for r in range(rows):
            for c in range(cols):
                sl = D.cell(art, sheet, r, c)
                n += int((D.eye_whites(art[sl], mask[sl]) & mask[sl]).sum())
        if n:
            found[sheet] = n
    assert not found, f"toned eye-white pixels: {found}"


# THE CREAM RIMS ROUND THE EYE WHITES (the owner, 2026-12-13, asked "VF2 faces, for skin tones: the cream rims around the
# eye whites. Are they skin (toned) or eyelid (kept as drawn)?": "Eyelid, keep as drawn").  The early-December face
# spots pass proposed them (a light warm pixel, OKLab L 0.45 or more, chroma 0.035 or more, hue 50 to 115, untoned,
# with toned skin on 6 or more of its 8 sides, on the masks before the face spots) and its review rejected their cells;
# these are the proposed pixels of the rejected cells that touch an eye white (skin_face_spots_propose.guards' whites):
# (row, column, x, y) in the cell.  female_heads10 has none.
EYE_RIMS = {
    "female_heads00": [(22, 5, 26, 26), (27, 6, 28, 29), (37, 7, 19, 22), (39, 5, 35, 27), (45, 2, 24, 29)],
    "female_heads10": [],
    "male_heads00": [(0, 9, 30, 21), (1, 5, 30, 29), (2, 5, 35, 26), (35, 9, 30, 21), (36, 5, 30, 29),
        (41, 11, 34, 32), (44, 5, 19, 27), (46, 11, 23, 37)],
    "male_heads10": [(1, 5, 30, 29), (2, 5, 35, 26), (13, 9, 30, 21), (22, 11, 28, 35), (27, 5, 34, 28),
        (36, 5, 30, 29), (36, 7, 21, 21)],
    "bigheads00": [(8, 3, 62, 48), (16, 5, 41, 35), (17, 3, 40, 51), (19, 2, 31, 45), (19, 2, 60, 53),
        (19, 2, 60, 54), (19, 5, 41, 35), (26, 2, 41, 50), (27, 0, 69, 46), (27, 0, 43, 47), (27, 0, 41, 48),
        (27, 0, 60, 48), (27, 3, 62, 48), (36, 0, 68, 47), (36, 0, 69, 49), (39, 1, 53, 48), (41, 2, 60, 54),
        (42, 5, 41, 49), (43, 1, 53, 48), (44, 3, 52, 50), (45, 1, 53, 48), (46, 2, 41, 50), (46, 2, 45, 51),
        (49, 2, 46, 50)],
    "bigheads10": [(12, 0, 61, 43), (37, 3, 70, 47), (38, 0, 43, 47), (48, 2, 41, 49), (49, 2, 46, 50)],
}


def test_the_cream_rims_round_the_eye_whites_stay_as_drawn():
    np = pytest.importorskip("numpy")
    import vf2_skin_art as A
    assert sum(len(v) for v in EYE_RIMS.values()) == 49
    for sheet, rims in EYE_RIMS.items():
        w, h, values = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
        mask = np.frombuffer(values, np.uint8).reshape(h, w)
        cw, ch = (99, 94) if sheet.startswith("bigheads") else (56, 56)
        toned = [(r, c, x, y) for r, c, x, y in rims if mask[r * ch + y, c * cw + x]]
        assert not toned, f"{sheet}: a cream eye rim is toned: {toned}"


def test_the_cream_rims_are_light_warm_pixels_beside_an_eye_white():
    """The named rims are what the pass proposed: light, warm, opaque, and touching the eye's white."""
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    np = pytest.importorskip("numpy")
    Image = pytest.importorskip("PIL.Image")
    pytest.importorskip("scipy")
    import skin_masks_from_descriptions as D
    import skin_face_spots_propose as P
    import vf2_skin_art as A
    for sheet, rims in EYE_RIMS.items():
        if not rims:
            continue
        art = np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Game art (locked).png").convert("RGBA"))
        w, h, values = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
        mask = np.frombuffer(values, np.uint8).reshape(h, w)[:art.shape[0], :art.shape[1]] > 0
        for r, c, x, y in rims:
            sl = D.cell(art, sheet, r, c)
            a = art[sl]
            lab = D.oklab(a[..., :3])
            whites = P.guards(a, mask[sl], None)[1]
            chroma = float(np.hypot(lab[y, x, 1], lab[y, x, 2]))
            hue = float(np.degrees(np.arctan2(lab[y, x, 2], lab[y, x, 1])) % 360)
            assert a[y, x, 3] == 255 and lab[y, x, 0] >= P.LIGHT_L and chroma >= 0.035 and 50 <= hue <= 115, \
                (sheet, r, c, x, y)
            assert D.dilate(whites, 1)[y, x], (sheet, r, c, x, y)
