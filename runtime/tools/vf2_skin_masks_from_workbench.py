#!/usr/bin/env python3
"""Skin Tones for Virtual Families 2: the shipped skin masks, rebuilt from the owner's painting in the Skin Tones
workbench (the owner, 2026-11-30: "I'm planning to paint every head, body etc").

    vf2_skin_masks_from_workbench.py --workbench "<...>\\VVFP Skin Tones Workbench\\VF2" [--write]

The workbench's import writes the owner's paint to layers\\<sheet>\\Skin mask.png: white, and its ALPHA is the skin.
This reads, never writes, those 30 pictures:

* the 14 stock sheets: layers\\<sheet stem>\\Skin mask.png -> patcher_assets\\skin_masks\\<sheet>.png;
* the Holiday outfits: layers\\Holiday_<sex>_body5N\\Skin mask.png (5096 x 91: the outfit's 56 frames side by side, in
  masks.json "holiday_frames" order) -> Holiday\\<Sex>_Body_5N.png, and layers\\Holiday_<sex>_body5N_portrait\\Skin
  mask.png (164 x 164) -> Holiday\\<Sex>_Body_5N_portrait.png.

Every mask is written as an 8-bit grey PNG (since 2026-12-13; mask_bytes): 0 is not skin, 255 is skin, and
MASK_OUTLINE (254) is the skin's see-through outline (below), toned wholly but never counted in a person's colour
(vf2skin_b200.dll's Counted, src/vf2_skin_art.py's Band.counted), so adding it never changes the colour of the rest of
the skin. A painted pixel is 255 wherever the paint is at least the art's own alpha (every one the workbench holds
now: its mask carries the art's alpha, and a share of the tone is the mask against that alpha, so 255 tones it just
as the alpha did); paint under the art's alpha stays as it is, a part share of the tone (the Virtual Villagers
patcher's soft cuts; 254 becomes 253). The DLL and vf2_skin_art still read the 1-bit masks shipped before (by the
PNG's bit depth). A mask of the wrong size is refused, and so is skin on carrying.png outside the held baby (cell 3
of the first row); nothing is written then.

Before a mask is written, the head sheets follow the automatic rules of skin_mask_rules.py (the Virtual Villagers
patcher's, the owner 2026-12-03), read against the workbench's "Game art (locked).png" of each head sheet: eye whites
are never skin, and an old head's mask follows its young head's. They only remove skin, and are deterministic, so a
re-run gives the same masks.

Last of all, on every mask (the Holiday outfits' too), the skin's see-through outline is skin (outline_skin, Virtual
Families 1's rule; the owner, 2026-12-13: every light skin pixel gets toned, except eyes, brows, lips and hair). The
paint stops short of many faint (alpha 1..254) skin-coloured edge pixels round the arms, legs, hands and faces: light
dots on a dark tone. An edge pixel that touches the skin, is on the skin's hue, no darker than its darkest shading,
and nearer to the skin's colours round it than to the cloth's, hair's, eyes' or lips' is added as MASK_OUTLINE, read
against each layer's "Game art (locked).png". It only adds skin, and is deterministic too.

masks.json keeps every field about the game's own pictures (their sizes and hashes: the DLL's header,
runtime/native/b200skin/skin_masks.h, is unchanged) and gets each mask's new SHA-256 and skin pixel count; its copies
for the GUI (src/ and work/vf2_skin_masks.json) are written with it.

Without --write it only reports, mask by mask, how the workbench differs from the shipped masks (pixels that became
skin, pixels that stopped being skin, soft pixels), and exits 1 when any differs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_b200_skin_masks as G  # noqa: E402

OUT = ROOT / "patcher_assets" / "skin_masks"
MASK_OUTLINE = 254            # the skin's see-through outline: toned, never counted (src/vf2_skin_art.py MASK_OUTLINE)
GUI_COPIES = (ROOT / "src" / "vf2_skin_masks.json", ROOT / "work" / "vf2_skin_masks.json")
# THE SKIN'S SEE-THROUGH OUTLINE (outline_skin, as Virtual Families 1's tools/vf1_skin_masks.py; the owner,
# 2026-12-13: every light skin pixel gets toned, except eyes, brows, lips and hair)
OUTLINE_REACH = 3             # the colours an outline pixel is weighed against: opaque pixels this near, in its cell
OUTLINE_OPAQUE = 128          # ... an art alpha of this or more (an outline pixel's own colour is too faint to count)
OUTLINE_HUE = 40.0            # it is on the skin's hue: this near (OKLab degrees) the cell's opaque skin's median hue
OUTLINE_MIN_C = 0.02          # ... with at least this chroma (a hueless grey outline has no hue to match)
OUTLINE_DARKER = 0.05         # ... and no darker than the cell's opaque skin's 2nd percentile less this (the recolour's
OUTLINE_LOW_PCT = 2           # reach, so the dark drawn outline stays as it is and the reach barely moves)
OUTLINE_MIN_SKIN = 10         # a cell with fewer opaque skin pixels than this has no skin to weigh an outline by
OUTLINE_WHITE_L, OUTLINE_WHITE_C = 0.80, 0.05     # heads: a near-white pixel (an eye's white or its rim) never
OUTLINE_LIP_HUES, OUTLINE_LIP_C = (330.0, 49.0), 0.06   # heads: a red to pink one (the lips) never
OUTLINE_BROW_DARK = 0.25      # heads: one this much darker than the cell's skin middle (a brow or lash) never


def grey_png(values: bytes, width: int, height: int) -> bytes:
    """An 8-bit greyscale PNG (the alpha: how much of the tone), no interlace, filter 0 on every row."""
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + values[y * width:(y + 1) * width] for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def layer_name(target: str) -> str:
    """The workbench layer folder of a shipped mask: "male_heads00.png" -> "male_heads00",
    "Holiday/Female_Body_50_portrait.png" -> "Holiday_female_body50_portrait"."""
    if not target.startswith("Holiday/"):
        return target[:-4]
    stem = target[len("Holiday/"):-4]
    sex, _body, number, *rest = stem.split("_")
    return f"Holiday_{sex.lower()}_body{number}" + ("_portrait" if rest == ["portrait"] else "")


def read_alpha(path: Path, width: int, height: int):
    """The Skin mask's alpha (numpy uint8, height x width); SystemExit when it is missing or not that size."""
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if not path.is_file():
        raise SystemExit(f"missing: {path}")
    with Image.open(path) as opened:
        picture = np.array(opened.convert("RGBA"))
    if picture.shape[:2] != (height, width):
        raise SystemExit(f"{path}: {picture.shape[1]} x {picture.shape[0]}, the mask must be {width} x {height}")
    return picture[..., 3].copy()


def read_art(path: Path, shape):
    """A layer's "Game art (locked).png" (the game's own picture, pixel for pixel; numpy RGBA); SystemExit when it is
    missing or not the size of its Skin mask."""
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if not path.is_file():
        raise SystemExit(f"missing: {path}")
    with Image.open(path) as opened:
        art = np.array(opened.convert("RGBA"))
    if art.shape[:2] != tuple(shape):
        raise SystemExit(f"{path}: not the size of its Skin mask")
    return art


def game_art(layers: Path, alphas: dict) -> dict:
    """The game's own head sheets as the workbench holds them (layers\\<sheet>\\Game art (locked).png, the vanilla
    sheet's pixels), for the rules of skin_mask_rules.py; numpy RGBA by layer name."""
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    import skin_mask_rules as R
    arts = {}
    for stem in R.HEAD_SHEETS:
        if stem in alphas:
            path = layers / stem / "Game art (locked).png"
            if not path.is_file():
                raise SystemExit(f"missing: {path}")
            with Image.open(path) as opened:
                arts[stem] = np.array(opened.convert("RGBA"))
            if arts[stem].shape[:2] != alphas[stem].shape:
                raise SystemExit(f"{path}: not the size of its Skin mask")
    return arts


def outline_candidates(art, skin, cell_w: int, cell_h: int, head: bool, allowed=None):
    """The see-through outline pixels of the skin that are skin-coloured but not yet skin (bool, the sheet's shape):
    `art` the sheet (RGBA uint8), `skin` its mask (bool), cells cell_w x cell_h, `head` a head sheet, `allowed`
    (bool or None) where a pixel may be one at all.

    Such a pixel is part see-through on the art (alpha 1..254: the anti-aliased edge of a limb, a face or a hand),
    not skin, and touches the skin (8-connected) in its cell.  Its colour is the skin's: on the hue of the cell's
    opaque skin (within OUTLINE_HUE, at least OUTLINE_MIN_C chroma), no darker than that skin's own darkest shading
    (its OUTLINE_LOW_PCT percentile) less OUTLINE_DARKER, and nearer (OKLab) to the colour of an opaque skin pixel
    within OUTLINE_REACH than to that of any other opaque pixel there (cloth, hair, an eye, the lips: the edge where
    the skin meets them is theirs).  On a head sheet an eye's near-white, the lips' red and a brow's dark are never
    one.  The tests count these on the shipped masks (none may be left)."""
    import numpy as np
    import skin_mask_rules as R
    alpha = art[..., 3]
    h, w = skin.shape
    see = (alpha > 0) & (alpha < 255) & ~skin
    if allowed is not None:
        see &= allowed
    cy, cx = np.arange(h) // cell_h, np.arange(w) // cell_w
    near = np.zeros_like(skin)                                   # touches the skin in its own cell
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy or dx:
                near |= _shifted(skin, dy, dx) & _same_cell(cy, cx, dy, dx)
    cand = see & near
    if not cand.any():
        return cand
    lab = R.to_oklab(art[..., :3])
    L = lab[..., 0]
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    solid = skin & (alpha >= OUTLINE_OPAQUE)
    other = ~skin & (alpha >= OUTLINE_OPAQUE)
    ok = np.zeros_like(cand)
    for r, c in sorted({(int(y) // cell_h, int(x) // cell_w) for y, x in zip(*np.nonzero(cand))}):
        ys, xs = slice(r * cell_h, (r + 1) * cell_h), slice(c * cell_w, (c + 1) * cell_w)
        s = solid[ys, xs]
        if s.sum() < OUTLINE_MIN_SKIN:
            continue
        hmed = float(np.median(hue[ys, xs][s]))
        low = float(np.percentile(L[ys, xs][s], OUTLINE_LOW_PCT))
        off = np.abs(hue[ys, xs] - hmed)
        gate = (np.minimum(off, 360 - off) <= OUTLINE_HUE) & (chroma[ys, xs] >= OUTLINE_MIN_C)
        gate &= L[ys, xs] >= low - OUTLINE_DARKER
        if head:
            hc, Lc = hue[ys, xs], L[ys, xs]
            gate &= ~((Lc >= OUTLINE_WHITE_L) & (chroma[ys, xs] < OUTLINE_WHITE_C))
            gate &= ~(((hc >= OUTLINE_LIP_HUES[0]) | (hc <= OUTLINE_LIP_HUES[1])) & (chroma[ys, xs] >= OUTLINE_LIP_C))
            gate &= Lc >= float(np.median(L[ys, xs][s])) - OUTLINE_BROW_DARK
        ok[ys, xs] = gate
    cand &= ok
    ys, xs = np.nonzero(cand)
    to_skin = np.full(len(ys), np.inf)
    to_other = np.full(len(ys), np.inf)
    for dy in range(-OUTLINE_REACH, OUTLINE_REACH + 1):
        for dx in range(-OUTLINE_REACH, OUTLINE_REACH + 1):
            if not (dy or dx):
                continue                                         # (its own colour is the one weighed)
            yy, xx = ys + dy, xs + dx
            inside = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
            yy, xx = np.where(inside, yy, 0), np.where(inside, xx, 0)
            inside &= (cy[yy] == cy[ys]) & (cx[xx] == cx[xs])
            d = np.linalg.norm(lab[yy, xx] - lab[ys, xs], axis=-1)
            to_skin = np.where(inside & solid[yy, xx], np.minimum(to_skin, d), to_skin)
            to_other = np.where(inside & other[yy, xx], np.minimum(to_other, d), to_other)
    out = np.zeros_like(cand)
    out[ys, xs] = to_skin < to_other
    return out


def _shifted(m, dy: int, dx: int):
    """out[y, x] = m[y + dy, x + dx], one step at most each way (False from outside the picture)."""
    import numpy as np
    h, w = m.shape
    return np.pad(m, 1)[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]


def _same_cell(cy, cx, dy: int, dx: int):
    """[y, x]: (y + dy, x + dx), one step at most each way, is in the picture and in the same cell as (y, x)."""
    import numpy as np
    row = np.pad(cy, 1, constant_values=-1)[1 + dy:1 + dy + len(cy)] == cy
    col = np.pad(cx, 1, constant_values=-1)[1 + dx:1 + dx + len(cx)] == cx
    return row[:, None] & col[None, :]



def outline_layout(target: str, width: int, height: int, rows: int):
    """(cell width, cell height, a head sheet?, where an outline pixel may be: None for anywhere) of shipped mask
    `target` (masks.json's "sheet" or "mask") for outline_skin(): a stock sheet's cells, a Holiday outfit's frames
    (G.FRAME square, side by side) or its one portrait; carrying.png's only skin is the held baby (cell 3)."""
    import numpy as np
    import skin_mask_rules as R
    import skin_masks_from_descriptions as D
    stem = layer_name(target)
    allowed = None
    if target.startswith("Holiday/"):
        cell_w, cell_h = (width, height) if stem.endswith("_portrait") else (G.FRAME, height)
    else:
        cell_w, cell_h = width // D.LAYOUT[stem][0], height // rows
    if target == G.CARRYING:
        allowed = np.zeros((height, width), bool)
        allowed[0:cell_h, 3 * cell_w:4 * cell_w] = True
    return cell_w, cell_h, stem in R.HEAD_SHEETS, allowed


def untoned_eyes(stem: str, shape):
    """The stock eye-white pixels BOTH EYES ALIKE put back (skin_masks_from_descriptions.EYES_REVIEWED's "untone"),
    over the whole sheet (bool): the outline never takes them."""
    import numpy as np
    import skin_masks_from_descriptions as D
    out = np.zeros(shape, bool)
    for (sheet, r, c), (_tone, untone) in D.EYES_REVIEWED.items():
        if sheet == stem:
            h, w = untone.shape
            if (r + 1) * h <= shape[0] and (c + 1) * w <= shape[1]:
                out[r * h:(r + 1) * h, c * w:(c + 1) * w] |= untone
    return out


def outline_skin(art, skin, cell_w: int, cell_h: int, head: bool, allowed=None):
    """THE SKIN'S SEE-THROUGH OUTLINE (the owner, 2026-12-13: every light skin pixel gets toned, except eyes, brows,
    lips and hair): the skin (bool) with every outline_candidates() pixel added, again and again until none is left,
    so the outline is skin as far as it keeps the skin's colour.  The owner's paint stops short of many faint
    skin-coloured edge pixels of the limbs and faces, which were left untoned: light dots round the skin on a dark
    tone."""
    skin = skin.copy()
    while True:
        more = outline_candidates(art, skin, cell_w, cell_h, head, allowed)
        if not more.any():
            return skin
        skin |= more



def mask_values(alpha, art_alpha, outline):
    """A shipped mask's values (numpy uint8) from the painted alpha, the art's own alpha and the outline (bool, never
    painted): 255 where the paint is at least the art's alpha, the paint where it is less (a part share; 254 becomes
    253), MASK_OUTLINE on the outline, 0 elsewhere."""
    import numpy as np
    values = np.where(alpha >= art_alpha, 255, alpha).astype(np.uint8)
    values[alpha == 0] = 0
    values[values == MASK_OUTLINE] = MASK_OUTLINE - 1
    values[outline & (alpha == 0)] = MASK_OUTLINE
    return values


def mask_bytes(values) -> tuple[bytes, int, int]:
    """(the 8-bit PNG, its skin pixels, its outline pixels) of a mask's values (mask_values)."""
    height, width = values.shape
    return (grey_png(values.tobytes(), width, height), int((values > 0).sum()),
            int((values == MASK_OUTLINE).sum()))


def shipped_alpha(data: bytes):
    """A shipped mask as 0..255 (1-bit: 0 or 255)."""
    import numpy as np
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art
    width, height, values = vf2_skin_art.read_mask(data)
    return np.frombuffer(values, np.uint8).reshape(height, width)


def build(workbench: Path, out: Path = OUT) -> tuple[dict[str, bytes], dict, list[str]]:
    """({file under skin_masks: bytes} incl. masks.json, the new masks.json, a line per mask on how it changed)."""
    import numpy as np
    info = json.loads((out / "masks.json").read_text(encoding="utf-8"))
    layers = Path(workbench) / "layers"
    files: dict[str, bytes] = {}
    report: list[str] = []
    entries = [(m, m["sheet"]) for m in info["masks"]] + [(m, m["mask"]) for m in info["holiday_masks"]]
    alphas = {layer_name(target): read_alpha(layers / layer_name(target) / "Skin mask.png", entry["width"],
                                             entry["height"]) for entry, target in entries}
    import skin_mask_rules as R
    alphas = R.apply_rules(game_art(layers, alphas), alphas)    # eye whites and old heads: only removes
    for entry, target in entries:
        alpha = alphas[layer_name(target)]
        if target == G.CARRYING:
            cell = entry["width"] // G.CARRYING_COLUMNS
            keep = np.zeros(alpha.shape, bool)
            keep[0:entry["height"] // entry["rows"], 3 * cell:4 * cell] = True
            if ((alpha > 0) & ~keep).any():
                raise SystemExit("carrying.png: the workbench mask has skin outside the held baby (cell 3)")
        # last of all, the skin's see-through outline (outline_skin): its skin-coloured faint edge pixels are skin,
        # never a stock eye-white pixel BOTH EYES ALIKE put back
        cell_w, cell_h, head, allowed = outline_layout(target, entry["width"], entry["height"], entry.get("rows", 1))
        if head:
            allowed = ~untoned_eyes(layer_name(target), alpha.shape)
        art = read_art(layers / layer_name(target) / "Game art (locked).png", alpha.shape)
        values = mask_values(alpha, art[..., 3], outline_skin(art, alpha > 0, cell_w, cell_h, head, allowed))
        del art
        png, pixels, outline = mask_bytes(values)
        files[target] = png
        entry["mask_sha256"] = hashlib.sha256(png).hexdigest()
        entry["skin_pixels"] = pixels
        was = shipped_alpha((out / target).read_bytes())
        now = shipped_alpha(png)
        gained, lost = int(((now > 0) & (was == 0)).sum()), int(((now == 0) & (was > 0)).sum())
        changed = int((now != was).sum())
        report.append(f"{target}: {pixels} skin pixels, {outline} of them the outline; "
                      + ("identical" if not changed and (out / target).read_bytes() == png
                         else f"{changed} pixels differ ({gained} became skin, {lost} stopped being skin, "
                              f"{int(((now > 0) & (now < 255)).sum())} part or outline)"))
    files["masks.json"] = (json.dumps(info, indent=1) + "\n").encode()
    return files, info, report


def same(path: Path, data: bytes) -> bool:
    """The file holds `data` (masks.json: the same JSON, whatever its line endings in the checkout)."""
    if not path.is_file():
        return False
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8")) == json.loads(data)
    return path.read_bytes() == data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--workbench", required=True, type=Path, help='the workbench\'s "VF2" folder')
    ap.add_argument("--write", action="store_true", help="write the masks and masks.json (else only compare)")
    args = ap.parse_args(argv)
    files, _info, report = build(args.workbench)
    print("\n".join(report))
    stale = [name for name, data in files.items() if not same(OUT / name, data)]
    if args.write:
        for name, data in files.items():
            (OUT / name).parent.mkdir(parents=True, exist_ok=True)
            (OUT / name).write_bytes(data)
        for copy in GUI_COPIES:
            copy.write_bytes(files["masks.json"])
        print(f"wrote {len(files)} files ({len(stale)} changed)")
        return 0
    if stale:
        print("differs from the shipped masks: " + ", ".join(stale))
        return 1
    print("the shipped masks are exactly the workbench's")
    return 0


if __name__ == "__main__":
    sys.exit(main())
