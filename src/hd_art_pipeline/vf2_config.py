"""Virtual Families 2: which pictures the game loads and how each is cut, for the HD art pipeline (hd_art_build.py).

The sources of truth the patcher already has:

* src/vf2_game_pictures.json "table": theGraphicsManager's image table (ImageList, read from the B200 objects by
  scripts/build_vf2_image_table.py). rows > 0: an ldwImageGrid of columns x rows cells, one file or the files
  <file><x><y><file2> side by side, each holding (columns / across) x (rows / down) cells; rows 0 and columns > 0:
  a strip of `columns` cells; both 0: one whole picture. The cell is the width / columns by the height / rows,
  integer division (vf2_game_pictures.entry_cells, run against the game in tests/test_game_pictures.py), which is the
  pipeline's cut. Cells: heads 56 x 56, big heads 99 x 94 (10 bottom rows never drawn), bodies, actions and sitting
  91 x 91, pets 90 x 70.
* "named_in_code": files loaded by name, not through the table (the map tiles, SPLASH_BG.jpg, mainToolTray.png, the
  four fonts). The fonts' glyph boxes come from src/vf2_art_fonts.py (spacing 0).
* "unused": files no code names (main_BG.png, VD_BG_2.png, MenuBtnCurrency2.png, the DRM folder): left out.
* src/hd_art_pipeline/vf2_patcher_images.json: the image records the patcher adds (scripts/hd_art_patcher_image_
  table.py reads them from a built All Enabled executable), so its furniture strips, the VF3 TV grids and the rest
  are cut the way the game cuts them.

The patcher's pictures are read from the release's patcher folder, copied into `source` beside Images:
<source>/Virtual Families 2 Fun Patcher Files/payload. Its Images folder is installed into the game's Images; its
OptionalVisualMods and Original Virtual Families 2 Assets pictures replace game or patcher pictures of the same name
(same cut); its UnicodeText letters are fonts. The skin masks are not drawn (they tone the art) and are left out.
The family tree backgrounds come from src/family_tree_backgrounds.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from hd_art_pipeline.hd_art_build import Picture

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

PREFIX = "vf2fp"                                  # the patcher's own pictures
PATCHER_FOLDER = "Virtual Families 2 Fun Patcher Files"
STOCK_TABLE = ROOT / "src" / "vf2_game_pictures.json"
PATCHER_TABLE = Path(__file__).resolve().parent / "vf2_patcher_images.json"
TREE_PICTURES = ROOT / "src" / "family_tree_backgrounds"
PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".bmp")
NOT_DRAWN = ("SkinTones",)                        # masks: they tone the art, the game never draws them
REPLACEMENTS = ("OptionalVisualMods", "Original Virtual Families 2 Assets")


def _images(source: Path) -> Path:
    return source / "Images" if (source / "Images").is_dir() else source


def _files(folder: Path) -> dict:
    """lower-case path relative to `folder` -> the file (found as Windows finds it, ignoring case)."""
    return {p.relative_to(folder).as_posix().lower(): p for p in folder.rglob("*") if p.is_file()}


def _entry_layout(e: dict) -> list:
    """[(file name, kind, cols, rows)] for one image record."""
    if e["rows"] > 0:
        across, down = max(1, e["across"]), max(1, e["down"])
        cols, rows = e["cols"] // across, e["rows"] // down
        if across * down > 1:
            return [(f"{e['file']}{x}{y}{e['file2'] or ''}", "grid", cols, rows)
                    for y in range(down) for x in range(across)]
        return [(e["file"], "grid", e["cols"], e["rows"])]
    if e["cols"] > 0:
        return [(e["file"], "grid", e["cols"], 1)]
    return [(e["file"], "whole", 1, 1)]


def _layouts(records: list, what: str) -> dict:
    """{file (lower case, "/" separated): (file, kind, cols, rows, note)}; a file cut two ways is an error."""
    out = {}
    for e in records:
        if not e["file"] or e["file"] == "No Graphic":
            continue
        for name, kind, cols, rows in _entry_layout(e):
            low = name.replace("\\", "/").lower()
            entry = (name, kind, cols, rows, f"{what} image {e['id']}")
            old = out.get(low)
            if old is not None and old[1:4] != entry[1:4]:
                raise ValueError(f"{name} is cut two ways: {old} and {entry}")
            out.setdefault(low, entry)
    return out


def stock_data() -> dict:
    return json.loads(STOCK_TABLE.read_text(encoding="utf-8"))


def stock_layouts() -> dict:
    return _layouts(stock_data()["table"], "stock")


def patcher_layouts() -> dict:
    return _layouts(json.loads(PATCHER_TABLE.read_text(encoding="utf-8"))["records"], "patcher")


def _fonts() -> dict:
    """{font file (lower case): (glyph boxes (code, x0, y0, x1, y1), spacing)} for the four fonts the game loads."""
    import vf2_art_fonts as fonts
    out = {}
    for name in fonts.NAMES:
        _height, rows = fonts.table(name)
        out[f"{name}.png".lower()] = ([(code, l, t, r, b) for code, (l, t, r, b) in rows], fonts.SPACING)
    return out


def _glyph_file(png: Path) -> list:
    """The patcher-made letters' boxes from <font>.txt ("height <n>", then "<code points in hex, joined by +> x y w"
    lines): (code, x0, y0, x1, y1)."""
    height, boxes = None, []
    for line in png.with_suffix(".txt").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts[0] == "height":
            height = int(parts[1])
        elif len(parts) == 4 and all(c in "0123456789abcdefABCDEF+" for c in parts[0]):
            codes = parts[0].split("+")
            code = int(codes[0], 16) if len(codes) == 1 else "+".join(c.upper() for c in codes)
            x, y, w = int(parts[1]), int(parts[2]), int(parts[3])
            boxes.append((code, x, y, x + w, y + height))
    if height is None:
        raise ValueError(f"{png.with_suffix('.txt').name} has no height")
    return boxes


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pictures(source: Path) -> list:
    """Every picture Virtual Families 2 loads, from `source` (a copy of the game's folder with the release's patcher
    folder copied beside Images), and every picture the patcher adds."""
    images = _images(source)
    files = _files(images)
    data = stock_data()
    stock = stock_layouts()
    unused = {u.lower() for u in data["unused"]}
    fonts = _fonts()
    out = []
    done = set()
    for low, (name, kind, cols, rows, note) in sorted(stock.items()):
        path = files.get(low)
        if path is None:
            continue                        # named by the table, not in the game: the game cannot draw it
        out.append(Picture(key=f"Images/{path.relative_to(images).as_posix()}", path=path, kind=kind, cols=cols,
                           rows=rows, note=note))
        done.add(low)
    for name, code in sorted(data["named_in_code"].items()):
        low = name.lower()
        if low in done or low in unused:
            continue
        path = files.get(low)
        if path is None:
            raise FileNotFoundError(f"{name} is not in {images}")
        key = f"Images/{path.relative_to(images).as_posix()}"
        if low in fonts:
            boxes, spacing = fonts[low]
            out.append(Picture(key=key, path=path, kind="glyphs", glyphs=boxes, spacing=spacing, note="bitmap font"))
        else:
            out.append(Picture(key=key, path=path, kind="whole", note="loaded by name: " + ", ".join(code)))
        done.add(low)
    out += patcher_pictures(source, stock)
    return out


def patcher_pictures(source: Path, stock: dict | None = None) -> list:
    stock = stock if stock is not None else stock_layouts()
    payload = source / PATCHER_FOLDER / "payload"
    if not payload.is_dir():
        raise FileNotFoundError(f"{payload} is missing: copy the release's '{PATCHER_FOLDER}' folder into the source")
    added = patcher_layouts()
    by_name = {}
    for table in (stock, added):
        for low, entry in table.items():
            by_name.setdefault(low.rsplit("/", 1)[-1], entry)
    stock_shas = None
    out = []
    for path in sorted((p for p in payload.rglob("*") if p.is_file()), key=lambda p: p.as_posix().lower()):
        if path.suffix.lower() not in PICTURE_SUFFIXES:
            continue
        rel = path.relative_to(payload).as_posix()
        top = rel.split("/", 1)[0]
        if top in NOT_DRAWN:
            continue
        key = f"{PREFIX}/{rel}"
        if top == "UnicodeText":
            out.append(Picture(key=key, path=path, kind="glyphs", glyphs=_glyph_file(path), spacing=0,
                               note="patcher-made letters (Unicode text in the game's fonts)"))
            continue
        if top == "Original Virtual Families 2 Assets":
            if stock_shas is None:
                stock_shas = set()
                for low in stock:
                    p = _files_cache(source).get(low)
                    if p is not None:
                        stock_shas.add(_sha(p))
            if _sha(path) in stock_shas:
                continue                    # the game's own picture, already listed
        if top == "Images":
            inner = rel.split("/", 1)[1].lower()
            entry = added.get(inner) or stock.get(inner)
        else:
            entry = None
        if entry is None and top in REPLACEMENTS + ("Images",):
            entry = by_name.get(path.name.lower())
        if entry is not None:
            out.append(Picture(key=key, path=path, kind=entry[1], cols=entry[2], rows=entry[3],
                               note=f"patcher art, cut as {entry[0]} ({entry[4]})"))
        else:
            out.append(Picture(key=key, path=path, kind="whole", note="patcher art"))
    if TREE_PICTURES.is_dir():
        for path in sorted(TREE_PICTURES.iterdir(), key=lambda p: p.name.lower()):
            if path.suffix.lower() in (".png", ".jpg"):
                out.append(Picture(key=f"{PREFIX}/family_tree_backgrounds/{path.name}", path=path, kind="whole",
                                   note="the patcher's family tree background"))
    return out


_FILES: dict = {}


def _files_cache(source: Path) -> dict:
    key = str(source)
    if key not in _FILES:
        _FILES[key] = _files(_images(source))
    return _FILES[key]


def unused(source: Path) -> list:
    """Picture files in Images/ that are not listed (never loaded by the game)."""
    images = _images(source)
    used = {p.path.resolve() for p in pictures(source) if not p.key.startswith(PREFIX)}
    return sorted(str(p.relative_to(images)).replace("\\", "/") for p in images.rglob("*")
                  if p.is_file() and p.suffix.lower() in PICTURE_SUFFIXES and p.resolve() not in used)
