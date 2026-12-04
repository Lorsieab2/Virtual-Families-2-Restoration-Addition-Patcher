"""Skin Tones: the recolour, exactly as the Virtual Villagers Fun Patcher makes its tones, and the tone preview.

THE RECOLOUR (the owner, 2026-11-28 and 2026-11-30: the Virtual Families skin tones look exactly like the Virtual
Villagers patcher's final ones). This is that patcher's method (its src/vv_skin_tone_art.py shade(), recolour(),
tone_scales(), oklch_to_rgb() and the sheen, its src/vv_skin_tones.py TONE_TABLE), copied number for number;
vf2skin_b200.dll does the same in C (runtime/native/b200skin/b200skin.cpp MakeRow) and tests/test_b200_skin_tones.py
holds the DLL's pixels to this file's on the real sheets and masks:

  * A ROW is one row of cells of a sheet (one head, one outfit in every pose), or one Holiday frame or portrait. Of a
    row's skin pixels (the mask, and not fully transparent), the OKLab lightness of each, counted once per pixel, gives
    the row's middle skin (the 50th percentile) and how far its skin reaches below and above it (the 2nd and 98th).
  * A skin pixel takes the tone's hue and chroma in OKLCh; its lightness is the tone's plus the pixel's own offset from
    the row's middle, at SHADING strength, so the art's shading shows (tone_scales: less where the floor L_FLOOR or the
    ceiling L_CEIL is in the way, and GIVE more on the other side). Shadows get up to SHADOW_CHROMA more chroma.
  * THE SHEEN (the owner, 2026-11-29): the lit half of the row's skin (from its middle to its 98th percentile) is
    lifted by up to SHEEN_MAX in lightness (SHEEN_POWER sets how it rises), its chroma growing by up to SHEEN_CHROMA,
    on every tone. LIT_KEEP (the owner, 2026-12-01): a tone named there keeps only that share of how far its lit
    skin rises above the tone's own lightness (Ebony 85%); its shadows, chroma and hue are unchanged.
  * PORCELAIN (the owner, 2026-12-04; the Virtual Villagers patcher's shade() at a72415433): SHADING_LIKE -- its light
    and shade follow Ebony's (each pixel's lightness moves from Porcelain's own as far as Ebony's moves from Ebony's,
    Ebony's LIT_KEEP included); SHADOW_TINT -- its shadows take the hue and chroma of #f2cfcf (the earlier Porcelain's
    pink), more the deeper the shadow.
  * Outside sRGB the hue always stays; chroma gives way first, never below CHROMA_FLOOR of the tone's own, and then
    lightness moves toward the tone's.
  * SOFT MASKS (the Virtual Villagers patcher's rule of 2026-11-30): a mask pixel's value 0..255 is how much of the
    tone it gets, measured against the sprite's own alpha (share = min(255, ceil(mask * 255 / alpha))), so a mask
    that follows the sprite's faint outline still tones it wholly. A pixel with a share under 255 is the game's own
    colour blended toward the toned one by share / 255; only pixels with a share of 128 or more count in the row's
    percentiles (all of them when none has). The shipped masks are black and white (0 or 255), so every skin pixel
    is wholly toned, as before; a soft, hand-cut mask (8-bit grey) works the same way.
  * Alpha and every pixel outside the mask are left exactly as they are.

THE PREVIEW (preview()): a woman and a man standing and facing you (the event pictures' pose), in each of the ten
tones, drawn from the player's own game pictures at run time with the masks the patcher ships. Nothing of the game's
art is in the patcher.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import zlib
from pathlib import Path

import vf2_picture_image as pi
import vf2_skin_tones as tones

HERE = Path(__file__).resolve().parent
# The mask pictures: in the bundle, the Skin Tones payload beside these scripts; in the repository, patcher_assets.
MASK_FOLDERS = (HERE / "payload" / "SkinTones" / "Skin Masks", HERE.parent / "patcher_assets" / "skin_masks")
# What each mask was made from (runtime/tools/gen_b200_skin_masks.py writes both copies, the same bytes).
MASKS_INFO = HERE / "vf2_skin_masks.json"

L_FLOOR, L_CEIL = 0.14, 0.985
GIVE, SHADING, CHROMA_FLOOR, SHADOW_CHROMA = 0.3, 0.65, 0.78, 0.22
SHEEN_MAX, SHEEN_POWER, SHEEN_CHROMA = 0.15, 0.9, 0.15
# Less light on Ebony (the Virtual Villagers patcher, the owner, 2026-12-01, chose 85%): a tone named here keeps only
# this share of how far its lit skin rises above the tone's own lightness.
LIT_KEEP = {"Ebony": 0.85}
# A tone whose SHADOWS take another color's hue and chroma, more the deeper the shadow (the owner, 2026-12-04, of
# Porcelain: "mske porcelain more like this but the shading can stay pink" -- its lit skin #fbe3d7, its shading the
# pink of the earlier Porcelain #f2cfcf).
SHADOW_TINT = {"Porcelain": "#f2cfcf"}
# A tone whose light and shade follow another tone's (the owner, 2026-12-04: "I think there should be more shading
# in porcelain", then "For porcelain use ebony shading but with light pink or tan color"): each pixel's lightness
# moves from the tone's own as far as that other tone's moves from its own; the color stays the tone's own (and
# SHADOW_TINT's in the shadows).
SHADING_LIKE = {"Porcelain": "Ebony"}
PERCENTILES = (2, 50, 98)
SOLID = 128                 # a pixel with this share or more counts in its row's percentiles


def sheen_gain(L):
    """How much a tone of lightness L lifts its brightest skin: the same for every tone."""
    return SHEEN_MAX


# ---- colour ---------------------------------------------------------------------------------------------------------

_LINEAR = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in range(256)]


def oklch(text: str):
    """(lightness, chroma, hue in degrees) of a "#rrggbb" colour in OKLCh."""
    lin = []
    for i in (1, 3, 5):
        c = int(text[i:i + 2], 16) / 255
        lin.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = lin
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A))


# (name, hex, OKLab lightness, chroma, hue in degrees) of each tone's lit mid-skin, light to dark.
TONE_TABLE = tuple((name, text) + oklch(text) for name, text in zip(tones.TONE_NAMES, tones.TONE_COLOURS))


def lightness(r: int, g: int, b: int) -> float:
    """OKLab lightness of an 8-bit colour."""
    lr, lg, lb = _LINEAR[r], _LINEAR[g], _LINEAR[b]
    l_ = (0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb) ** (1 / 3)
    m_ = (0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb) ** (1 / 3)
    s_ = (0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb) ** (1 / 3)
    return 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_


def _linear_rgb(L: float, c: float, cos_h: float, sin_h: float):
    a, b = c * cos_h, c * sin_h
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _fits(L: float, c: float, cos_h: float, sin_h: float) -> bool:
    return all(-1e-4 <= v <= 1 + 1e-4 for v in _linear_rgb(L, c, cos_h, sin_h))


def oklch_to_rgb(L: float, c: float, hue: float, floor: float, toward: float):
    """The 8-bit sRGB colour of an OKLCh colour.  Outside sRGB it keeps its hue always; it gives up chroma first, never
    below `floor`, and where even that does not fit its lightness moves toward `toward`."""
    cos_h, sin_h = math.cos(math.radians(hue)), math.sin(math.radians(hue))
    floor = min(floor, c)
    if not _fits(L, floor, cos_h, sin_h):
        lo, hi = L, toward
        for _ in range(14):
            mid = (lo + hi) / 2
            if _fits(mid, floor, cos_h, sin_h):
                hi = mid
            else:
                lo = mid
        L = hi
    if not _fits(L, c, cos_h, sin_h):
        lo, hi = floor, c
        for _ in range(14):
            mid = (lo + hi) / 2
            if _fits(L, mid, cos_h, sin_h):
                lo = mid
            else:
                hi = mid
        c = lo
    out = []
    for v in _linear_rgb(L, c, cos_h, sin_h):
        v = min(max(v, 0.0), 1.0)
        v = v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        out.append(int(round(v * 255)))
    return tuple(out)


# ---- replace --------------------------------------------------------------------------------------------------------

def percentile(ordered, q):
    """The q-th percentile of an ordered list, between neighbours in a straight line."""
    at = (len(ordered) - 1) * q / 100
    lo = int(math.floor(at))
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (at - lo)


def tone_scales(L, down, up):
    """How much of the art's shading below and above a row's middle skin a tone of lightness L keeps: 1, or less where
    the floor or the ceiling is in the way -- and then a little more on the other side."""
    s_down = max(min(1.0, (L - L_FLOOR) / max(down, 1e-6)), 0.0)
    s_up = max(min(1.0, (L_CEIL - L) / max(up, 1e-6)), 0.0)
    more_up = min(1 + GIVE * (1 - s_down), (L_CEIL - L) / max(up, 1e-6))
    more_down = min(1 + GIVE * (1 - s_up), (L - L_FLOOR) / max(down, 1e-6))
    return (more_down if s_up < 1 else s_down), (more_up if s_down < 1 else s_up)


def _lightness(offset, name, L, down, up, lit):
    """The lightness a tone named `name` of lightness L gives a pixel `offset` from a row's middle skin."""
    offset, down, up = offset * SHADING, down * SHADING, up * SHADING
    s_down, s_up = tone_scales(L, down, up)
    out_L = min(max(L + (offset * s_down if offset < 0 else offset * s_up) + lit * sheen_gain(L), L_FLOOR), L_CEIL)
    if out_L > L:
        out_L = L + LIT_KEEP.get(name, 1.0) * (out_L - L)
    return out_L


def shade(offset, tone, down, up):
    """The 8-bit colour of tone `tone` (a TONE_TABLE row) at lightness `offset` from a row's middle skin, the row's
    skin reaching `down` below and `up` above it."""
    _name, _hex, L, c, hue = tone
    lit = min(max(offset / max(up, 1e-6), 0.0), 1.0) ** SHEEN_POWER
    like = next((t for t in TONE_TABLE if t[0] == SHADING_LIKE.get(_name)), None)
    out_L = _lightness(offset, like[0] if like else _name, like[2] if like else L, down, up, lit)
    if like is not None:
        out_L = min(max(L + out_L - like[2], L_FLOOR), L_CEIL)
    offset, down, up = offset * SHADING, down * SHADING, up * SHADING
    depth = min(max(-offset / max(down, 1e-6), 0.0), 1.0)
    if _name in SHADOW_TINT and depth > 0:
        _tl, tint_c, tint_h = oklch(SHADOW_TINT[_name])
        c = c + (tint_c - c) * depth
        hue = hue + ((tint_h - hue + 180) % 360 - 180) * depth
    return oklch_to_rgb(out_L, c * (1 + SHADOW_CHROMA * depth) * (1 + SHEEN_CHROMA * lit), hue, CHROMA_FLOOR * c, L)


def share(mask: int, alpha: int) -> int:
    """How much of the tone a pixel gets, 0..255: its mask value against the sprite's own alpha (rounded up)."""
    if mask <= 0 or alpha <= 0:
        return 0
    return min(255, (mask * 255 + alpha - 1) // alpha)


def blend(toned, original, amount: int):
    """`amount` / 255 of the toned colour over the game's own (the Virtual Villagers patcher's rounding)."""
    if amount >= 255:
        return tuple(toned)
    return tuple(int(round((t * amount + o * (255 - amount)) / 255)) for t, o in zip(toned, original))


class Band:
    """One row of cells' skin: each skin pixel's colour and share, each colour's lightness, and the row's middle skin
    and reach (the 2nd, 50th and 98th percentiles of the pixels with a share of SOLID or more)."""

    def __init__(self, data: bytes, members: dict) -> None:
        self.colours = {i: bytes(data[4 * i:4 * i + 3]) for i in members}
        self.shares = dict(members)
        self.light = {rgb: lightness(*rgb) for rgb in set(self.colours.values())}
        if self.colours:
            solid = [i for i, s in members.items() if s >= SOLID] or list(members)
            ordered = sorted(self.light[self.colours[i]] for i in solid)
            self.lo, self.mid, self.hi = (percentile(ordered, q) for q in PERCENTILES)

    def toned(self, tone: int) -> dict:
        """{pixel number: (r, g, b)} of every skin pixel in tone `tone` (1..10)."""
        if not self.colours:
            return {}
        made = {rgb: shade(L - self.mid, TONE_TABLE[tone - 1], self.mid - self.lo, self.hi - self.mid)
                for rgb, L in self.light.items()}
        return {i: blend(made[rgb], rgb, self.shares[i]) for i, rgb in self.colours.items()}


def band_members(data: bytes, weights, width: int, height: int, x0: int = 0, y0: int = 0, mask_width: int = 0) -> dict:
    """{pixel number in the band: share} of a band of RGBA `data` (width x height) whose mask is `weights` (one byte a
    pixel, mask_width a row) from (x0, y0)."""
    mw = mask_width or width
    out = {}
    for y in range(height):
        row = (y0 + y) * mw + x0
        for x in range(width):
            w = weights[row + x]
            if w:
                s = share(w, data[4 * (y * width + x) + 3])
                if s:
                    out[y * width + x] = s
    return out


# ---- the masks the patcher ships -------------------------------------------------------------------------------------

def read_mask(data: bytes) -> tuple[int, int, bytes]:
    """(width, height, one byte a pixel 0..255) of a shipped mask picture: black and white (1-bit: 0 or 255) or a soft
    one (8-bit grey)."""
    if data[:8] != pi.PNG_MAGIC or data[12:16] != b"IHDR":
        raise pi.PictureError("a skin mask is not a PNG picture")
    w, h = struct.unpack(">II", data[16:24])
    depth, kind, interlace = data[24], data[25], data[28]
    if kind != 0 or depth not in (1, 8) or data[26:28] != b"\0\0" or interlace:
        raise pi.PictureError("a skin mask is not a grey picture")
    pos, idat = 8, b""
    while pos + 8 <= len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        if data[pos + 4:pos + 8] == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    row_bytes = (w + 7) // 8 if depth == 1 else w
    rows = pi._unfilter(raw, h, 1, row_bytes)
    if depth == 8:
        return w, h, bytes(rows)
    out = bytearray()
    for y in range(h):             # each byte of bits becomes 8 values at once (the big sheets are millions of pixels)
        line = rows[y * row_bytes:(y + 1) * row_bytes]
        out += b"".join(_EIGHT[b] for b in line)[:w]
    return w, h, bytes(out)


_EIGHT = [bytes(255 if b >> (7 - k) & 1 else 0 for k in range(8)) for b in range(256)]


def mask_info(path: Path | None = None) -> dict[str, dict]:
    """masks.json: each sheet's size, rows and the SHA-256 of the vanilla file its mask was made from."""
    data = json.loads(Path(path or MASKS_INFO).read_text(encoding="utf-8"))
    return {m["sheet"].lower(): m for m in data["masks"]}


def mask_file(name: str) -> Path | None:
    for folder in MASK_FOLDERS:
        path = folder / name
        if path.is_file():
            return path
    return None


# ---- the preview ----------------------------------------------------------------------------------------------------

PREVIEW_PEOPLE = ((1, 7, 12), (0, 7, 12))           # (sex: 1 female, 0 male; head; outfit): a woman, then a man
PREVIEW_AGE = 400                                   # 20 years: a grown-up, drawn at full size
PREVIEW_GAP = 6


class PreviewError(pi.PictureError):
    """The preview cannot be drawn, in words for the player."""


HOLIDAY_FRAME = 91                  # a Holiday outfit's frame (the DLL's SKIN_FRAME)
HOLIDAY_PORTRAIT = 164              # a Holiday outfit's Details body (SKIN_PORTRAIT)
HOLIDAY_ROLE_FIRST = {"bodies": 0, "actions": 32, "sit": 47}      # a frame's place in its outfit's mask strip
CARRYING_SHEET = "carrying.png"
BABY_CELL, CARRYING_COLUMNS = 3, 13  # carrying.png: only the held baby (cell 3) is toned (SwapBlit)


def _holiday_info() -> tuple[dict, dict]:
    """{file (lower case): its masks.json entry} of every Holiday frame and portrait body, and {mask: its entry}."""
    data = json.loads(MASKS_INFO.read_text(encoding="utf-8"))
    files = {e["file"].lower(): e for e in data.get("holiday_frames", []) + data.get("holiday_portraits", [])}
    return files, {m["mask"].lower(): m for m in data.get("holiday_masks", [])}


class Toner:
    """The pictures of a game folder (a vf2_people_pictures.GameArt) toned as vf2skin_b200.dll tones them while a
    toned person is drawn (b200skin.cpp SwapBlit and SwapHoliday): a cell of a sheet of people comes from a copy of
    its whole row of cells with the skin recoloured (Band: the row's own skin sets the shading, MakeRow); a Holiday
    outfit's frame or Details body from a copy of that one picture; of carrying.png only the held baby (cell 3). A
    picture that is not the very file its mask was made from, or has no mask, is drawn as it is (the DLL refuses
    it): piece() raises PreviewError saying so. Each copy is kept while the toner lives. Shared by the Skin Tones
    preview and the Picture Studio, so the two cannot differ."""

    def __init__(self, art) -> None:
        self.art = art
        self.info = mask_info()
        self.holiday_files, self.holiday_masks = _holiday_info()
        self._checked: dict[str, bool] = {}
        self._masks: dict[str, bytes] = {}
        self._bands: dict[tuple, tuple] = {}
        self._toned: dict[tuple, pi.Image] = {}

    # ---- which file, which mask
    def _same_file(self, relative: str, sha256: str) -> bool:
        key = relative.replace("\\", "/").lower()
        if key not in self._checked:
            source = self.art.source(relative)
            self._checked[key] = source is not None and source.is_file() and \
                hashlib.sha256(source.read_bytes()).hexdigest() == sha256
        return self._checked[key]

    def _mask(self, name: str, width: int, height: int) -> bytes:
        if name.lower() not in self._masks:
            path = mask_file(name)
            if path is None:
                raise PreviewError(f"The skin mask {name} is missing.")
            w, h, weights = read_mask(path.read_bytes())
            if (w, h) != (width, height):
                raise PreviewError(f"The skin mask {name} does not fit its picture.")
            self._masks[name.lower()] = weights
        return self._masks[name.lower()]

    def sheet_mask(self, relative: str):
        """(the masks.json entry, the mask) of a sheet of people (Images\\<sheet>)."""
        name = Path(relative).name
        entry = self.info.get(name.lower())
        if entry is None:
            raise PreviewError(f"Images\\{name} has no skin mask.")
        if not self._same_file(relative, entry["sheet_sha256"]):
            raise PreviewError(f"Images\\{name} is not the game's own picture, so Skin Tones draws it as it is.")
        return entry, self._mask(entry["sheet"], entry["width"], entry["height"])

    # ---- the toned copies
    def _copy(self, key: tuple, tone: int, band: pi.Image, members) -> pi.Image:
        if key not in self._bands:
            self._bands[key] = (band, Band(band.data, members()))
        band, skin = self._bands[key]
        if (key, tone) not in self._toned:
            out = band.copy()
            for i, rgb in skin.toned(tone).items():
                out.data[4 * i:4 * i + 3] = bytes(rgb)
            self._toned[(key, tone)] = out
        return self._toned[(key, tone)]

    def toned_row(self, relative: str, row: int, tone: int) -> pi.Image:
        """Row `row` of cells of a sheet of people in tone `tone`, as the DLL's MakeRow makes it."""
        picture = self.art.picture(relative)
        entry, weights = self.sheet_mask(relative)
        cell_h = entry["height"] // entry["rows"]
        band = picture.sub(0, row * cell_h, picture.width, cell_h)
        return self._copy((relative.replace("\\", "/").lower(), row), tone, band,
                          lambda: band_members(band.data, weights, picture.width, cell_h, 0, row * cell_h,
                                               entry["width"]))

    def toned_holiday(self, relative: str, tone: int) -> pi.Image:
        """A Holiday outfit's own frame or Details body in tone `tone` (SwapHoliday: the copy is of that picture,
        its mask the outfit's strip of 56 frames, or its portrait mask)."""
        rel = relative.replace("\\", "/")
        inner = rel.split("/", 1)[1] if rel.lower().startswith("images/") else rel
        entry = self.holiday_files.get(inner.lower())
        if entry is None:
            raise PreviewError(f"{relative} has no skin mask.")
        if not self._same_file(relative, entry["sha256"]):
            raise PreviewError(f"{relative} is not the patcher's own picture, so Skin Tones draws it as it is.")
        parts = inner.split("/")          # VillagerBodies/<Sex>/Body_NN/<role>/FrameNN.png, or
        picture = self.art.picture(relative)   # VillagerDetailBodies/<Sex>/Body_NN/Frame00.png
        if parts[0].lower() == "villagerdetailbodies":
            name, size, offset = f"Holiday/{parts[1]}_{parts[2]}_portrait.png", HOLIDAY_PORTRAIT, 0
        else:
            name, size = f"Holiday/{parts[1]}_{parts[2]}.png", HOLIDAY_FRAME
            offset = (HOLIDAY_ROLE_FIRST[parts[3].lower()] + int(parts[4][5:7])) * HOLIDAY_FRAME
        mask = self.holiday_masks.get(name.lower())
        if mask is None or (picture.width, picture.height) != (size, size):
            raise PreviewError(f"{relative} is not a picture Skin Tones tones.")
        weights = self._mask(name, mask["width"], mask["height"])
        return self._copy((rel.lower(), 0), tone, picture,
                          lambda: band_members(picture.data, weights, size, size, offset, 0, mask["width"]))

    def piece(self, layer, tone: int) -> pi.Image | None:
        """The layer's pixels in tone `tone` as the game puts them on the screen (before any surface alpha), or None
        for one the DLL never tones (a shadow, a carried item, an outfit in the tool tray, every carrying.png cell
        but the held baby)."""
        if not 1 <= tone <= tones.TONE_COUNT or layer.what not in ("body", "head", "baby"):
            return None
        if layer.file is not None:
            toned = self.toned_holiday(layer.file, tone)
            return pi.game_scaled_cell(toned, (0, 0, toned.width, toned.height), layer.percent)
        picture, rect = self.art.cell(layer.image, layer.col, layer.row)
        relative = self.art.relative_of(picture)
        name = Path(relative).name.lower()
        if name == CARRYING_SHEET and (layer.what != "baby" or layer.col + CARRYING_COLUMNS * layer.row != BABY_CELL):
            return None
        if name not in self.info:
            return None
        entry, _weights = self.sheet_mask(relative)
        cell_h = entry["height"] // entry["rows"]
        row = rect[1] // cell_h
        toned = self.toned_row(relative, row, tone)
        return pi.game_scaled_cell(toned, (rect[0], rect[1] - row * cell_h, rect[2], rect[3] - row * cell_h),
                                   layer.percent)


class _TonedArt:
    """The game folder's pictures, with each sheet's rows of cells toned as the DLL tones them (the preview)."""

    def __init__(self, folder: Path) -> None:
        import vf2_people_pictures as pp
        self.art = pp.GameArt(folder)
        self.toner = Toner(self.art)
        self.tone = 0

    def piece(self, layer) -> pi.Image:
        if layer.file is not None or not self.tone:
            return self.art.piece(layer)
        made = self.toner.piece(layer, self.tone)
        return self.art.piece(layer) if made is None else made


def preview(folder: Path) -> pi.Image:
    """A woman (top row) and a man (bottom row), standing and facing you as in an event's picture, in tones S1..S10
    from left to right, drawn from the game folder's own pictures with the shipped masks."""
    import vf2_people_pictures as pp
    toned = _TonedArt(Path(folder))
    if not toned.art.present():
        raise PreviewError("Choose the game folder first: its Images folder has the pictures the preview is drawn "
                           "from.")
    pictures: list[list[pi.Image]] = []
    for sex, head, body in PREVIEW_PEOPLE:
        person = pp.Person(sex=sex, head=head, body=body, age=PREVIEW_AGE)
        plan = [layer for layer in pp.event_plan(person, facing_you=True) if layer.what != "shadow"]
        row_pictures = []
        for tone in range(1, tones.TONE_COUNT + 1):
            toned.tone = tone
            placed = [(*pp.where(toned.art, layer), toned.piece(layer)) for layer in plan]
            left = min(x for x, _y, _p in placed)
            top = min(y for _x, y, _p in placed)
            right = max(x + p.width for x, _y, p in placed)
            bottom = max(y + p.height for _x, y, p in placed)
            canvas = pi.Image(right - left, bottom - top)
            for x, y, piece in placed:
                canvas.draw(piece, x - left, y - top)
            row_pictures.append(canvas.cropped(1))
        pictures.append(row_pictures)
    cell_w = max(p.width for row in pictures for p in row)
    cell_h = max(p.height for row in pictures for p in row)
    out = pi.Image(tones.TONE_COUNT * (cell_w + PREVIEW_GAP) - PREVIEW_GAP,
                   len(pictures) * (cell_h + PREVIEW_GAP) - PREVIEW_GAP)
    for r, row in enumerate(pictures):
        for k, p in enumerate(row):
            out.draw(p, k * (cell_w + PREVIEW_GAP) + (cell_w - p.width) // 2,
                     r * (cell_h + PREVIEW_GAP) + (cell_h - p.height))
    return out
