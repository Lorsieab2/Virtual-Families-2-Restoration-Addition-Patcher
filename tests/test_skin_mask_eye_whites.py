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
