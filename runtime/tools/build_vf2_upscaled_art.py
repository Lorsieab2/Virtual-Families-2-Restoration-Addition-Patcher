#!/usr/bin/env python3
"""Make Virtual Families 2's Upscaled Art: every picture of the game 4x bigger by waifu2x (the picture kit's
waifu2x.upscale_many, transparency kept), written in the kit's layout (upscaled_art.json: {key: {"file", "sha256",
"size", "upscaled"}}) so that the kit's bundle and install take it as they are.

    build_vf2_upscaled_art.py --game "<vanilla VF2 folder>" --out "<folder>" [--limit N] [--budget-mpx 8]

Developer PC only (waifu2x-ncnn-vulkan: --waifu2x, $WAIFU2X_EXE or a Tools\\waifu2x folder; Pillow reads the JPEG,
BMP and GIF pictures). The game folder is only read. Point --game at the PATCHED game folder: the owner wants every
picture the game shows upscaled (2026-12-11: "UPSCALE EVERY SINGLE GRAPHIC USED EVERYWHERE IF IT APPEARS IN GAME NO
EXCEPTIONS"), the patcher's own pictures included; a picture that cannot be read or made stops the build. The kit's own build() sends 80 pictures to waifu2x at a time;
Virtual Families 2's sheets are far bigger than the Fish and Plant Tycoon pictures (a body sheet is 2912x4550, 848 MB
at 4x), so here the pictures go in groups of at most --budget-mpx million source pixels (a bigger one alone), so
the build fits a PC with little free memory. A picture already made from the same source bytes is kept, so a build
can be stopped and run again.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import vf2_picture_image as pi  # noqa: E402
from picture_kit import upscaled_art as kit  # noqa: E402
from picture_kit import waifu2x  # noqa: E402


def sources(game: Path) -> dict[str, bytes]:
    """{key: bytes} of every picture in the game folder (Images\\, Assets\\ and beside the exe), keyed as the game
    names it (lower case, "/" separators)."""
    out = {}
    for path in sorted(game.rglob("*")):
        if path.is_file() and path.suffix.lower() in kit.EXTENSIONS:
            out[kit.key(path.relative_to(game).as_posix())] = path.read_bytes()
    return out


def decode(name: str, data: bytes) -> pi.Image:
    if data[:8] == pi.PNG_MAGIC:
        try:
            return pi.decode_png(data)
        except Exception:
            pass
    from PIL import Image
    image = Image.open(io.BytesIO(data)).convert("RGBA")
    return pi.Image(image.width, image.height, bytearray(image.tobytes()))


def measure(data: bytes):
    """(width, height) from the picture's header, without decoding it."""
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        return image.size


def write_png(image: pi.Image, path: Path) -> None:
    """Pillow encodes in pieces: one 4x sheet is too big for a whole-file zlib buffer on a PC with little memory."""
    from PIL import Image
    Image.frombuffer("RGBA", (image.width, image.height), image.data, "raw", "RGBA", 0, 1).save(
        path, format="PNG", compress_level=9)


def groups(todo: dict, budget: int) -> list[list[str]]:
    out, cur, size = [], [], 0
    for name in sorted(todo, key=lambda n: todo[n].width * todo[n].height):
        px = todo[name].width * todo[name].height
        if cur and (size + px > budget or len(cur) >= kit.BATCH):
            out.append(cur)
            cur, size = [], 0
        cur.append(name)
        size += px
    if cur:
        out.append(cur)
    return out


def upscale(pictures: dict, exe: Path | None = None) -> dict:
    """THE upscaler, the one place to swap it: {name: pi.Image} -> {name: the image kit.FACTOR times bigger, its
    transparency kept}. Now the kit's waifu2x; when the kit's one-pass 4x model lands, this calls the kit's own
    function for it instead (never a copy of its own)."""
    return waifu2x.upscale_many(pictures, kit.FACTOR, exe)


class Unreadable(RuntimeError):
    """A picture of the game this builder cannot read. The owner (2026-12-11): every picture the game shows gets its
    art, no exceptions, so the build stops here for it to be fixed instead of leaving it out."""


def build(game: Path, out: Path, limit: int = 0, budget_mpx: float = 8.0, exe: Path | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    found = sources(game)
    listing = {k: v for k, v in kit.read_listing(out).items() if k in found}
    todo, digests = {}, {}
    for name, data in found.items():
        digest = hashlib.sha256(data).hexdigest()
        entry = listing.get(name)
        if entry and entry.get("sha256") == digest and (out / entry["file"]).is_file():
            continue
        todo[name] = data
        digests[name] = digest
    names = sorted(todo)[:limit] if limit else sorted(todo)
    pictures = {}                                # only sizes: each group is decoded when its turn comes
    for n in names:
        try:
            w, h = measure(todo[n])
            pictures[n] = type("Size", (), {"width": w, "height": h})
        except Exception as exc:
            raise Unreadable(f"{n}: {exc}") from exc
    started = time.time()
    done = 0
    for chunk in groups(pictures, int(budget_mpx * 1_000_000)):
        made = {}
        for n in chunk:
            try:
                made[n] = decode(n, todo[n])
            except Exception as exc:
                raise Unreadable(f"{n}: {exc}") from exc
        big = upscale(made, exe)
        missing = sorted(set(made) - set(big))
        if missing:
            raise Unreadable(f"the upscaler made no art for {', '.join(missing)}")
        del made
        for name, image in big.items():
            file = name + ".png"
            (out / file).parent.mkdir(parents=True, exist_ok=True)
            write_png(image, out / file)
            listing[name] = {"file": file, "sha256": digests[name], "size": [pictures[name].width,
                                                                              pictures[name].height],
                             "upscaled": [image.width, image.height]}
        del big
        for n in chunk:
            pictures.pop(n, None)
        done += len(chunk)
        (out / kit.LISTING).write_text(json.dumps(listing, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{done} of {len(names)} done, {time.time() - started:.0f} s", flush=True)
    (out / kit.LISTING).write_text(json.dumps(listing, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return listing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--budget-mpx", type=float, default=8.0)
    ap.add_argument("--waifu2x", type=Path)
    a = ap.parse_args(argv)
    listing = build(a.game, a.out, a.limit, a.budget_mpx, a.waifu2x)
    print(f"{len(listing)} pictures listed in {a.out / kit.LISTING}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
