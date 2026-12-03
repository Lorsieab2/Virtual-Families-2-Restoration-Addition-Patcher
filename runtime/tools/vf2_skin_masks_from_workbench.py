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

A mask whose alpha is only 0 and 255 is written as the patcher has always shipped it: a 1-bit black and white PNG (white
where alpha >= 128), byte for byte what runtime/tools/gen_b200_skin_masks.py writes. A mask with soft edges (any alpha
between) is written as an 8-bit grey PNG holding the alpha itself: vf2skin_b200.dll and src/vf2_skin_art.py give each
pixel that share of the tone (the Virtual Villagers patcher's soft cuts). A mask of the wrong size is refused, and so
is skin on carrying.png outside the held baby (cell 3 of the first row); nothing is written then.

Before a mask is written, the head sheets follow the automatic rules of skin_mask_rules.py (the Virtual Villagers
patcher's, the owner 2026-12-03), read against the workbench's "Game art (locked).png" of each head sheet: eye whites
are never skin, and an old head's mask follows its young head's. They only remove skin, and are deterministic, so a
re-run gives the same masks.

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
GUI_COPIES = (ROOT / "src" / "vf2_skin_masks.json", ROOT / "work" / "vf2_skin_masks.json")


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


def mask_bytes(alpha) -> tuple[bytes, int, bool]:
    """(the PNG, its skin pixels, soft?) for an alpha."""
    import numpy as np
    height, width = alpha.shape
    soft = bool(((alpha > 0) & (alpha < 255)).any())
    if soft:
        return grey_png(alpha.tobytes(), width, height), int((alpha > 0).sum()), True
    skin = alpha >= 128
    return G.mask_png([bytes(r) for r in np.packbits(skin, axis=1)], width), int(skin.sum()), False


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
        png, pixels, soft = mask_bytes(alpha)
        files[target] = png
        entry["mask_sha256"] = hashlib.sha256(png).hexdigest()
        entry["skin_pixels"] = pixels
        was = shipped_alpha((out / target).read_bytes())
        now = shipped_alpha(png)
        gained, lost = int(((now > 0) & (was == 0)).sum()), int(((now == 0) & (was > 0)).sum())
        changed = int((now != was).sum())
        report.append(f"{target}: {'soft (8-bit)' if soft else 'black and white (1-bit)'}, {pixels} skin pixels; "
                      + ("identical" if not changed and (out / target).read_bytes() == png
                         else f"{changed} pixels differ ({gained} became skin, {lost} stopped being skin, "
                              f"{int(((now > 0) & (now < 255)).sum())} soft)"))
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
