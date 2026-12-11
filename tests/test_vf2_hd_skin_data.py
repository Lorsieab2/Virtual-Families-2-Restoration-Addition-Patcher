"""HD Upscaled Art's skin data (src/vf2_hd_skin_data.py): the mask, the per-cell tone tables and the cell size the
picture kit's ua_toned reads beside each toned sheet's art.

* always: a table's fill (each known luma's colour, linear between, the ends flat), luma is Rec. 601's integer form;
* with the vanilla game's pictures (VF2_VANILLA_GAME_DIR or work/vanilla_runtime_payload): carrying.png's data is the
  sheet's size, one table row per whole cell, and every recolored pixel whose luma no other colour of its cell
  shares is looked up to exactly the DLL's colour (vf2_skin_art.Toner, which tests/test_b200_skin_tones.py holds to
  the DLL); the colours that share a luma (collisions) are counted, never silently dropped.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_hd_skin_data as hd  # noqa: E402


def test_luma_is_rec601_in_integers():
    assert hd.luma(255, 255, 255) == 255 and hd.luma(0, 0, 0) == 0
    assert hd.luma(255, 0, 0) == 76 and hd.luma(0, 255, 0) == 149 and hd.luma(0, 0, 255) == 28


def test_a_table_is_filled_linearly_with_flat_ends():
    lut = hd._fill({10: (100, 0, 0), 20: (200, 50, 10)})
    assert len(lut) == 256
    assert lut[0] == lut[9] == lut[10] == (100, 0, 0)                     # flat below the first
    assert lut[15] == (150, 25, 5)                                        # halfway
    assert lut[20] == lut[255] == (200, 50, 10)                           # flat above the last
    assert hd._fill({}) == [(0, 0, 0)] * 256


def _game() -> Path | None:
    for p in (os.environ.get("VF2_VANILLA_GAME_DIR"), ROOT / "work" / "vanilla_runtime_payload"):
        if p and (Path(p) / "Images" / "carrying.png").is_file():
            return Path(p)
    return None


def test_carrying_png_data_matches_the_dll_where_lumas_are_its_own(tmp_path):
    game = _game()
    if game is None:
        pytest.skip("no vanilla game pictures (VF2_VANILLA_GAME_DIR)")
    import vf2_people_pictures as pp
    import vf2_skin_art as art
    ga = pp.GameArt(game)
    data = hd.sheet_data(ga, "carrying.png")
    pic = ga.picture("Images\\carrying.png")
    assert (data.cw, data.ch) == (pic.width // 13, 392 // 7) and data.columns == 13 and data.rows == 7
    toner = art.Toner(ga)
    shared = 0
    for tone in data.luts:
        for row in range(data.rows):
            band = pic.sub(0, row * data.ch, pic.width, data.ch)
            toned = toner.toned_row("Images\\carrying.png", row, tone)
            by_key: dict = {}
            for i in range(pic.width * data.ch):
                x, y = i % pic.width, i // pic.width
                if x // data.cw >= data.columns or not data.mask[(row * data.ch + y) * pic.width + x]:
                    continue
                src = tuple(band.data[4 * i:4 * i + 3])
                key = (row * data.columns + x // data.cw, hd.luma(*src))
                by_key.setdefault(key, set()).add(tuple(toned.data[4 * i:4 * i + 3]))
            for (cell, L), outs in by_key.items():
                if len(outs) == 1:
                    assert data.luts[tone][cell][L] == next(iter(outs)), (tone, cell, L)
                else:
                    assert data.luts[tone][cell][L] in outs
                    shared += len(outs) - 1
    assert shared == data.collisions
    # the files: the mask at 1x (r = g = b = a), a table row per cell, "cw ch"
    written = hd.write(ga, tmp_path, ["carrying.png"])
    assert written == {"carrying.png": data.collisions}
    mask = (tmp_path / "hd_mask_carrying.png").read_bytes()
    assert struct.unpack(">II", mask[16:24]) == (pic.width, pic.height)
    for tone in range(1, 11):
        lut = (tmp_path / f"hd_lut_{tone:02d}_carrying.png").read_bytes()
        assert struct.unpack(">II", lut[16:24]) == (256, 13 * 7)
    assert (tmp_path / "hd_cells_carrying.txt").read_text(encoding="ascii") == f"{data.cw} {data.ch}"
