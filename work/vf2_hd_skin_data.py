"""HD Upscaled Art's skin data: what the picture kit's skin shader needs to tone the 4x art of a toned person exactly as
vf2skin_b200.dll tones the game's own picture (the picture kit 8.0-pre's ua_toned; the owner, 2026-12-10).

For each sheet Skin Tones tones (vf2_skin_masks.json; the art file "<sheet>.png" in the "Upscaled Art" folder), beside
its art file:
  * hd_mask_<sheet>.png: the sheet's size (1x), 8 bits a channel, r = g = b = a = the share of the tone each pixel
    takes (255 on every pixel the DLL recolors, the lips included; 0 elsewhere);
  * hd_lut_NN_<sheet>.png, one for each tone NN (01..10): 256 wide, one row per cell (row = cell_y * columns + cell_x,
    columns = the sheet's width // the cell's width: a partial last column of cells stays untoned). Column L holds the
    toned RGB (alpha 255) of the untoned colour whose Rec. 601 luma is L ((77 R + 150 G + 29 B) >> 8). Each colour
    the DLL recolors sits at its own luma; the lumas between two of them are interpolated linearly, and the ends
    held flat;
  * hd_cells_<sheet>.txt: "cw ch", the cell's size.
The colours come from vf2_skin_art.Band, which the tests hold to the DLL's own pixels. Where two untoned colours of a
cell share a luma but tone differently (a "collision"), the one more pixels have wins; SheetData.collisions counts them (a 1D table cannot hold both: the DLL shades by OKLab lightness, and the lips keep their own hue).
Nothing of the game's art is shipped: this is written at patch time from the player's own game pictures.
"""
from __future__ import annotations

from pathlib import Path

import vf2_picture_image as pi
import vf2_skin_art as art
import vf2_skin_tones as tones


def luma(r: int, g: int, b: int) -> int:
    return (77 * r + 150 * g + 29 * b) >> 8


def _fill(known: dict[int, tuple]) -> list[tuple]:
    """256 RGB entries: each known luma's colour, linear between them, the ends held flat."""
    if not known:
        return [(0, 0, 0)] * 256
    keys = sorted(known)
    out = []
    k = 0
    for L in range(256):
        while k + 1 < len(keys) and keys[k + 1] <= L:
            k += 1
        a = keys[k]
        if L <= keys[0]:
            out.append(known[keys[0]])
        elif L >= keys[-1]:
            out.append(known[keys[-1]])
        elif L == a:
            out.append(known[a])
        else:
            b = keys[k + 1]
            t = (L - a) / (b - a)
            out.append(tuple(int(round(known[a][n] + (known[b][n] - known[a][n]) * t)) for n in range(3)))
    return out


class SheetData:
    """One sheet's mask, LUTs and cell size, made from its picture and mask with vf2_skin_art's Band, row by row."""

    def __init__(self, picture: pi.Image, entry: dict, weights: bytes, tone_count: int = tones.TONE_COUNT) -> None:
        sheet = entry["sheet"].lower()
        self.cw = picture.width // art.COLUMNS[sheet]
        self.ch = entry["height"] // entry["rows"]
        self.columns = picture.width // self.cw
        self.rows = picture.height // self.ch
        self.width, self.height = picture.width, picture.height
        self.mask = bytearray(picture.width * picture.height)
        self.luts = {t: [None] * (self.columns * self.rows) for t in range(1, tone_count + 1)}
        self.collisions = 0                     # over every tone: colours that lost their luma to another
        people, lips = art.PEOPLE_ACROSS[sheet], sheet in art.HEAD_SHEETS
        for row in range(self.rows):
            band = picture.sub(0, row * self.ch, picture.width, self.ch)
            members = art.band_members(band.data, weights, picture.width, self.ch, 0, row * self.ch, entry["width"])
            skin = art.Band(band.data, members, picture.width, self.cw, people, lips)
            for tone in self.luts:
                toned = skin.toned(tone)
                found: dict[int, dict[int, dict[tuple, int]]] = {}
                for i, rgb in toned.items():
                    x, y = i % picture.width, i // picture.width
                    cx = x // self.cw
                    if cx >= self.columns:
                        continue                       # a partial last column stays untoned
                    self.mask[(row * self.ch + y) * picture.width + x] = 255
                    src = tuple(band.data[4 * i:4 * i + 3])
                    cell = row * self.columns + cx
                    L = luma(*src)
                    counts = found.setdefault(cell, {}).setdefault(L, {})
                    counts[tuple(rgb)] = counts.get(tuple(rgb), 0) + 1
                for cell, by_luma in found.items():
                    known = {}
                    for L, counts in by_luma.items():
                        if len(counts) > 1:
                            self.collisions += len(counts) - 1
                        known[L] = max(counts.items(), key=lambda kv: kv[1])[0]
                    self.luts[tone][cell] = _fill(known)

    def mask_png(self) -> bytes:
        data = bytearray(4 * len(self.mask))
        for n in range(4):
            data[n::4] = self.mask
        return pi.encode_png(pi.Image(self.width, self.height, data))

    def lut_png(self, tone: int) -> bytes:
        rows = self.luts[tone]
        data = bytearray()
        for lut in rows:
            for rgb in (lut or [(0, 0, 0)] * 256):
                data += bytes((rgb[0], rgb[1], rgb[2], 255))
        return pi.encode_png(pi.Image(256, len(rows), data))

    def cells_text(self) -> str:
        return f"{self.cw} {self.ch}"


def sheet_data(game_art, sheet: str, tone_count: int = tones.TONE_COUNT) -> SheetData:
    """The data of Images\\<sheet> of a vf2_people_pictures.GameArt (refused, as the DLL refuses it, unless it is the
    very file its mask was made from)."""
    toner = art.Toner(game_art)
    relative = f"Images\\{sheet}"
    entry, weights = toner.sheet_mask(relative)
    return SheetData(game_art.picture(relative), entry, weights, tone_count)


def art_name(sheet: str) -> str:
    """<sheet> in the files' names: the art file's name without its last ".png". The kit names a picture's art after
    the picture ("images/female_heads00.png" -> "images/female_heads00.png.png"), so this is the picture's own name."""
    return sheet


def _one(job):
    folder, game, sheet = job
    import vf2_people_pictures as pp
    try:
        data = sheet_data(pp.GameArt(Path(game)), sheet)
    except art.PreviewError:        # not the very picture its mask was made from: the DLL draws it as it is
        return sheet, None
    name = art_name(sheet)
    folder = Path(folder)
    (folder / f"hd_mask_{name}.png").write_bytes(data.mask_png())
    for tone in data.luts:
        (folder / f"hd_lut_{tone:02d}_{name}.png").write_bytes(data.lut_png(tone))
    (folder / f"hd_cells_{name}.txt").write_text(data.cells_text(), encoding="utf-8")
    return sheet, data.collisions


def write(game_art, folder: Path, sheets=None, workers: int = 1) -> dict[str, int]:
    """Every sheet's files into `folder`, the folder its art is in ("<folder>\\<sheet>.png"); {sheet: collisions,
    or None for a sheet the DLL does not tone (not the game's own picture)}.
    `workers` > 1 makes the sheets side by side (one process each)."""
    folder.mkdir(parents=True, exist_ok=True)
    jobs = [(str(folder), str(game_art.folder), sheet) for sheet in (sheets or sorted(art.mask_info()))]
    if workers > 1 and len(jobs) > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
            return dict(pool.map(_one, jobs))
    return dict(_one(job) for job in jobs)
