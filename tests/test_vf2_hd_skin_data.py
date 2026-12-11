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
    # named after the art file without its last ".png": the art of images/carrying.png is carrying.png.png
    mask = (tmp_path / "hd_mask_carrying.png.png").read_bytes()
    assert struct.unpack(">II", mask[16:24]) == (pic.width, pic.height)
    for tone in range(1, 11):
        lut = (tmp_path / f"hd_lut_{tone:02d}_carrying.png.png").read_bytes()
        assert struct.unpack(">II", lut[16:24]) == (256, 13 * 7)
    assert (tmp_path / "hd_cells_carrying.png.txt").read_text(encoding="ascii") == f"{data.cw} {data.ch}"


# ===================================================================== the patcher installs the art and the data
def test_the_patcher_installs_the_art_and_writes_the_skin_data_once(tmp_path, monkeypatch):
    import hashlib
    import json
    from argparse import Namespace

    import offline_vf2_patcher as patcher
    import vf2_upscaled_art
    bundled = tmp_path / "bundled"
    (bundled / "images").mkdir(parents=True)
    png = b"\x89PNG stand-in"
    (bundled / "images" / "carrying.png.png").write_bytes(png)
    (bundled / "upscaled_art.json").write_text(json.dumps({"images/carrying.png": {
        "file": "images/carrying.png.png", "sha256": "x", "size": [728, 392], "upscaled": [2912, 1568],
        "png_sha256": hashlib.sha256(png).hexdigest(), "png_size": len(png)}}), encoding="utf-8")
    monkeypatch.setattr(vf2_upscaled_art, "art_folder", lambda: bundled)
    calls = []

    def fake_write(game_art, folder, sheets=None, workers=1):
        calls.append((Path(game_art.folder), Path(folder), workers))
        return {"carrying.png": 3}
    monkeypatch.setattr(hd, "write", fake_write)
    out = tmp_path / "game"
    folder = out / patcher.SKIN_TONES_FOLDER
    folder.mkdir(parents=True)
    (folder / patcher.HD_ART_DLL).write_bytes(b"MZ")
    target = folder / "Upscaled Art"
    on = {patcher.SHARP_PICTURE_SETTING, "skin_tones"}
    log: list = []
    patcher.write_upscaled_art(Namespace(sharp_picture_style="upscaled-art"), out, on, log)
    assert (target / "images" / "carrying.png.png").read_bytes() == png
    assert calls == [(out, target / "images", calls[0][2])] and calls[0][2] >= 1
    assert (target / "images" / patcher.HD_SKIN_STAMP).is_file()
    assert [e["kind"] for e in log] == ["upscaled_art", "upscaled_art_skin"] and log[-1]["collisions"] == 3
    patcher.write_upscaled_art(Namespace(), out, on, log, kept_style="upscaled-art")      # nothing changed: kept
    assert len(calls) == 1 and len(log) == 2
    patcher.write_upscaled_art(Namespace(), out, {patcher.SHARP_PICTURE_SETTING}, log, kept_style="upscaled-art")
    assert len(calls) == 1                                                        # Skin Tones off: no skin data
    # another style, or no bundled art: the folder is taken out
    patcher.write_upscaled_art(Namespace(sharp_picture_style="ai-4k"), out, on, log)
    assert not target.exists() and log[-1]["status"] == "removed"
    monkeypatch.setattr(vf2_upscaled_art, "art_folder", lambda: None)
    patcher.write_upscaled_art(Namespace(sharp_picture_style="upscaled-art"), out, on, log)
    assert not target.exists()
