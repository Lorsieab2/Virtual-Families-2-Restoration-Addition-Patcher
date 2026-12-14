"""Skin Tones: the recolour, exactly as the Virtual Villagers Fun Patcher makes its tones, and the tone preview.

THE RECOLOUR (the owner, 2026-11-28 and 2026-11-30: the Virtual Families skin tones look exactly like the Virtual
Villagers patcher's final ones). This is that patcher's method (its src/vv_skin_tone_art.py shade(), recolour(),
tone_scales(), oklch_to_rgb() and the sheen, its src/vv_skin_tones.py TONE_TABLE), copied number for number;
vf2skin_b200.dll does the same in C (runtime/native/b200skin/b200skin.cpp MakeRow) and tests/test_b200_skin_tones.py
holds the DLL's pixels to this file's on the real sheets and masks:

  * A ROW is one row of cells of a sheet (one head's views, one outfit's frames; a big-head or portrait row holds
    two people), or one Holiday frame or portrait. The DLL makes a toned copy of a whole row, but shades each
    PERSON in it (a Holiday frame or portrait is one) once, on their own skin, with one mapping for all their
    frames (so nothing flickers as they walk or turn). A head's and a body's skin are
    spread differently, a view or frame can be lighter than the rest of its row, and a big-head row mixes two
    people, so a picture shaded from its row's skin came out lighter or darker than the same person's body (the
    owner, 2026-12-06: Rosella Fischer's face was patchy and lighter than her neck, arms and legs). Of a cell's skin pixels (the mask, and not fully transparent),
    the OKLab lightness of each, counted once per pixel, gives how far its skin reaches (the 2nd and 98th percentiles).
  * THE MIDDLE (middle()): the lightness of the person's skin that takes the tone's own lightness is set so that
    their frames' toned skin, on average, is MEAN_ABOVE the tone's own lightness -- the same for every person (each
    frame counting alike, a frame of fewer than FRAME_FULL counted pixels in proportion), so a head, a body
    and a portrait come out the same tone whatever the share of lit skin or sheen in its art. It is found by halving
    the reach ANCHOR_STEPS times; MEAN_ABOVE is where the portrait bodies' skin sat with the row's median as the
    middle (the Virtual Villagers patcher's way), so the portrait looks as it did and everything else matches it.
  * A skin pixel takes the tone's hue and chroma in OKLCh; its lightness is the tone's plus the pixel's own offset from
    the cell's middle, at SHADING strength, so the art's shading shows (tone_scales: less where the floor L_FLOOR or the
    ceiling L_CEIL is in the way, and GIVE more on the other side). Shadows get up to SHADOW_CHROMA more chroma.
  * THE SHEEN (the owner, 2026-11-29): the lit half of the person's skin (from its middle to its 98th percentile) is
    lifted by up to SHEEN_MAX in lightness (SHEEN_POWER sets how it rises), its chroma growing by up to SHEEN_CHROMA,
    on every tone. LIT_KEEP (the owner, 2026-12-01): a tone named there keeps only that share of how far its lit
    skin rises above the tone's own lightness (Ebony 85%), and LIT_CAP (the owner, 2026-12-04) softly caps that
    rise at CAP * tanh(rise / CAP) (Ebony 0.12); its shadows, chroma and hue are unchanged.
  * Outside sRGB the hue always stays; chroma gives way first, never below CHROMA_FLOOR of the tone's own, and then
    lightness moves toward the tone's.
  * SOFT MASKS (the Virtual Villagers patcher's rule of 2026-11-30): a mask pixel's value 0..255 is how much of the
    tone it gets, measured against the sprite's own alpha (share = min(255, ceil(mask * 255 / alpha))), so a mask
    that follows the sprite's faint outline still tones it wholly. A pixel with a share under 255 is the game's own
    colour blended toward the toned one by share / 255; only pixels with a share of 128 or more count in the person's
    percentiles and average (all of them when none has). The shipped masks are black and white (0 or 255), so every skin pixel
    is wholly toned, as before; a soft, hand-cut mask (8-bit grey) works the same way.
  * THE LIPS (the owner, 2026-12-07; LIP_HUES, lip_pixels and lip_piece): on a head sheet each head's lips, outside
    the mask, keep their own hue and chroma and are shaded onto the tone, one step for each piece of lips, so they stand
    off the toned cheek as far as on the art.
  * Alpha and every other pixel outside the mask are left exactly as they are.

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
# A soft cap on how far a tone's lit skin may rise above the tone's own lightness (the Virtual Villagers patcher's
# LIT_CAP, the owner, 2026-12-04: "Some of the ebony shading on certain sprites lightens the skin too much", then chose
# "B: medium cap" from the picture): the rise r becomes CAP * tanh(r / CAP), so small rises are almost unchanged, the
# order of light and dark is kept, and the lightest skin never reaches more than CAP above the tone.  Shadows and every
# other tone are untouched.
LIT_CAP = {"Ebony": 0.12}
# A tone whose SHADOWS take another colour's hue and chroma, more the deeper the shadow (the Virtual Villagers
# patcher's SHADOW_TINT, the owner, 2026-12-04, of Porcelain: "mske porcelain more like this but the shading can stay
# pink" -- its lit skin #fbe3d7, its shading the pink of the earlier Porcelain #f2cfcf).  Its lightness is shaded like
# every other tone's.
SHADOW_TINT = {"Porcelain": "#f2cfcf"}
# FACIAL FEATURES STAY CLEAR ON EVERY TONE (the Virtual Villagers patcher's rule, the owner, 2026-12-07: "For porcelain
# + all tones make sure the facial features are apparent. The mouths and eyes disappear"): the mouth line, lip corners,
# lash line, eye outline, nose shadow and jaw shading are skin-shade pixels darker than the middle skin.  At SHADING
# strength a light tone lifted them toward its own colour, and a dark tone squeezed them into the little room above
# L_FLOOR.  So below the middle skin every tone keeps the art's whole shading (SHADOW_SHADING: each pixel as far below
# the tone as it lay below the art's middle skin, in OKLab lightness), down to SHADOW_FLOOR; a tone with less room than
# that (Dark, Ebony) is squeezed into what it has, the order of light and dark kept.  The middle skin and the lit side
# are made exactly as before (SHADING, L_FLOOR), so every tone keeps its own lightness and its highlights.
SHADOW_SHADING, SHADOW_FLOOR = 1.0, 0.06
# A light tone whose lit skin the ceiling (L_CEIL) stops (Porcelain, a little Fair) cannot lift a cheek above its mouth
# as the art does, so its shadows go deeper by FEATURE_GIVE of what the lit side lost (the owner, 2026-12-07: a mouth as
# visible against the cheek as in the art).
FEATURE_GIVE = 0.6
# THE LIPS ON EVERY TONE (the owner, 2026-12-07: "Make sure the lips in porcelain are visible like the base skin tone!!!
# Across all skin tones!!! Collab with vv and vf!!!!"; the Virtual Villagers patcher's lip_pixels / lip_piece /
# _lip_steps, number for number, as of its 2026-12-08 update).  The lips stay out of the mask, but on a head sheet each
# head's lips (lip_pixels: unmasked, opaque, red to pink, LIP_HUES in OKLCh degrees, at least LIP_C colourful, over the
# chin, inside the face) keep their own hue and chroma and take the lightness a skin pixel that far below the person's
# middle skin takes on the tone, one step for each piece of lips (lip_piece: a mouth is one coherent red, never a
# speckle).  So on every tone the lips stand off the cheek round them (the mask within two pixels) at least as far as
# on the art (OKLab distance, and LIP_MARGIN more); on a light tone (the toned cheek at least LIP_LIGHT_FIRST) the lip
# goes darker first (LIP_STEPS down to SHADOW_FLOOR), then lighter; on a darker tone lighter first (at least the art's
# lip-to-cheek gap, and LIP_LIFT, over the toned cheek), then darker.  A head is one cell with at least HEAD_MIN solid
# skin pixels.
LIP_HUES, LIP_C, LIP_LOW, LIP_STEPS = (330.0, 49.0), 0.06, 0.55, 16
LIP_EDGE, LIP_HIGH, LIP_SHARE, LIP_EYE_L, LIP_EYE_C, LIP_EYE_ROWS = 2, 0.3, 0.15, 0.75, 0.05, 4
LIP_LIGHT_FIRST, LIP_LIFT = 0.6, 0.05
# A warm lip (hue past LIP_WARM, up to LIP_HUES[1]) counts only where it stands off the cheek next to it (the mask
# within two pixels): LIP_STAND_L darker or LIP_STAND_C more colourful, and at least LIP_WARM_C colourful -- a warm
# cheek, blush or lash pixel does not.  A small mouth drawn inside the mask (at most LIP_PULL pixels, red, both darker
# and more colourful than its cheek, in the lower face, between the eyes' outer whites, with skin below it) is pulled
# out of it: a mouth is never skin.
LIP_WARM, LIP_WARM_C, LIP_STAND_L, LIP_STAND_C, LIP_PULL, LIP_EYE_TALL = 45.0, 0.1, 0.05, 0.03, 3, 3
# Hair, glasses and the eyes' outline are never lips.  Where the head has an eye's white LIP_EYE_TALL rows tall: lips
# lie below its top, not within LIP_EYE_GAP rows under it (a glasses rim, a lower lid), not beside it without reaching
# below it (the eye's outline), and no farther out than LIP_REACH of the face's widest row past the eyes (red hair past
# the ear).  A piece over an eye's white (a brow) is not lips, nor one that runs on into red covering more than
# LIP_SHARE of the head (hair).
LIP_EYE_GAP, LIP_REACH = 1, 0.5
# Hair and glasses frames that pass all of that (Virtual Families 2's own guard, not in the Virtual Villagers patcher:
# VF2's red glasses frames hold blue lenses, not the white the eye rules look for, and its small heads look up and to
# the side with red hair at the brow): a piece of lips whose red (unmasked, opaque, LIP_HUES and LIP_C; touching,
# diagonals too, within the head's columns and LIP_EDGE) runs up above LIP_CROWN of the head's height is not lips.
LIP_CROWN = 0.3
# A mouth's step must take it LIP_MARGIN past the art's distance (8-bit rounding and the cheek's own pixels move it).
LIP_MARGIN = 0.03
# Lips in groups more than LIP_NEAR pixels apart are not one mouth: the biggest group is (one mouth per head).
LIP_NEAR = 3
HEAD_MIN = 15
HEAD_SHEETS = ("female_heads00.png", "female_heads10.png", "male_heads00.png", "male_heads10.png", "bigheads00.png",
               "bigheads10.png")
PERCENTILES = (2, 50, 98)
SOLID = 128                # a pixel with this share or more counts in its person's percentiles and average
# THE SKIN'S SEE-THROUGH OUTLINE (2026-12-13; the VF main PC: the outline must not change the colour of the rest of
# the skin): an 8-bit mask's value MASK_OUTLINE marks a faint edge pixel of the skin (the art draws it part
# see-through, so its share is 255).  It is toned like any skin pixel but never counted in its person's percentiles,
# average or a head's size (b200skin.cpp Counted, SkinOutline).  A 1-bit mask has no such pixel.
MASK_OUTLINE = 254
# THE MIDDLE (the owner, 2026-12-06: a face must come out the same tone as the body): how far above the tone's own
# lightness each person's toned skin sits on average.  Measured 2026-12-06 on both Virtual Families games' portrait
# bodies (highrez_bodies_final2), shaded the old way from their row's median: VF1 and VF2 agree within 0.006, and
# this is their mean, so the portrait body looks as it did and every head, body and pose now matches it.  The same
# numbers are in the Virtual Families 1 patcher (patcher/vf1_skin_art.py).
MEAN_ABOVE = {"Porcelain": -0.017, "Fair": 0.014, "Light golden": 0.018, "Light olive": 0.019, "Copper": 0.019,
              "Warm brown": 0.019, "Medium brown": 0.019, "Deep brown": 0.020, "Dark": 0.027, "Ebony": 0.019}
ANCHOR_STEPS = 24                   # middle(): the reach halved this many times (to about 1/16,000,000 of it)
# middle(): every frame of a person counts alike, but a frame with fewer than FRAME_FULL counted skin pixels counts
# in proportion (a hand at a frame's edge weighs less than a whole face).
FRAME_FULL = 10
# How many cells across each sheet of people (b200skin.cpp SkinColumns): a cell is one picture of one person.
COLUMNS = {"female_heads00.png": 12, "female_heads10.png": 12, "female_bodies00.png": 32, "female_actions00.png": 15,
           "female_sit00.png": 9, "male_heads00.png": 12, "male_heads10.png": 12, "male_bodies00.png": 32,
           "male_actions00.png": 15, "male_sit00.png": 9, "bigheads00.png": 6, "bigheads10.png": 6,
           "highrez_bodies_final2.png": 2, "carrying.png": 13}
# How many people's pictures sit side by side in a row of each sheet of people (b200skin.cpp SkinPeopleAcross): a
# head row is one head's views, a body, action or sitting row one outfit's frames; a big-head row holds two people
# (three views each) and a portrait row two bodies; carrying.png's cells are each their own.  Each person is shaded
# once for all their frames, so a frame never differs from the next in how a colour is toned.
PEOPLE_ACROSS = {"female_heads00.png": 1, "female_heads10.png": 1, "female_bodies00.png": 1, "female_actions00.png": 1,
                 "female_sit00.png": 1, "male_heads00.png": 1, "male_heads10.png": 1, "male_bodies00.png": 1,
                 "male_actions00.png": 1, "male_sit00.png": 1, "bigheads00.png": 2, "bigheads10.png": 2,
                 "highrez_bodies_final2.png": 2, "carrying.png": 13}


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


def oklab(r: int, g: int, b: int):
    """OKLab (L, a, b) of an 8-bit colour."""
    lr, lg, lb = _LINEAR[r], _LINEAR[g], _LINEAR[b]
    l_ = (0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb) ** (1 / 3)
    m_ = (0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb) ** (1 / 3)
    s_ = (0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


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


def tone_scales(L, down, up, floor=None, give=None):
    """How much of the art's shading below and above a row's middle skin a tone of lightness L keeps: 1, or less where
    the floor (L_FLOOR, or `floor`) or the ceiling is in the way -- and then a little more (GIVE, or `give`) on the
    other side."""
    floor = L_FLOOR if floor is None else floor
    give = GIVE if give is None else give
    s_down = max(min(1.0, (L - floor) / max(down, 1e-6)), 0.0)
    s_up = max(min(1.0, (L_CEIL - L) / max(up, 1e-6)), 0.0)
    more_up = min(1 + give * (1 - s_down), (L_CEIL - L) / max(up, 1e-6))
    more_down = min(1 + give * (1 - s_up), (L - floor) / max(down, 1e-6))
    return (more_down if s_up < 1 else s_down), (more_up if s_down < 1 else s_up)


def scales(L, down, up):
    """(s_down, s_up) of a tone of lightness L for skin reaching `down` below and `up` above the middle: the lit side
    at SHADING strength as before, the shadows at SHADOW_SHADING down to SHADOW_FLOOR, given FEATURE_GIVE of what the
    ceiling takes from the lit side (the Virtual Villagers patcher's shade(), number for number)."""
    _s, s_up = tone_scales(L, down * SHADING, up * SHADING)
    s_down, _s = tone_scales(L, down * SHADOW_SHADING, up * SHADING + sheen_gain(L), SHADOW_FLOOR, FEATURE_GIVE)
    return s_down, s_up


def toned_light(offset, tone, up, s_down, s_up):
    """(lightness, sheen share) shade() gives a pixel `offset` from the middle skin, the skin reaching `up` above it,
    with scales()' (s_down, s_up)."""
    _name, _hex, L = tone[:3]
    lit = min(max(offset / max(up, 1e-6), 0.0), 1.0) ** SHEEN_POWER
    offset = offset * (SHADOW_SHADING if offset < 0 else SHADING)
    out_L = min(max(L + (offset * s_down if offset < 0 else offset * s_up) + lit * sheen_gain(L), SHADOW_FLOOR),
                L_CEIL)
    if out_L > L:
        out_L = L + LIT_KEEP.get(_name, 1.0) * (out_L - L)
        if _name in LIT_CAP:
            out_L = L + LIT_CAP[_name] * math.tanh((out_L - L) / LIT_CAP[_name])
    return out_L, lit


def shade(offset, tone, down, up):
    """The 8-bit colour of tone `tone` (a TONE_TABLE row) at lightness `offset` from a person's middle skin, the person's
    skin reaching `down` below and `up` above it.  Below the middle the art's whole shading is kept down to
    SHADOW_FLOOR (the facial features); the middle and the lit side as before."""
    _name, _hex, L, c, hue = tone
    s_down, s_up = scales(L, down, up)
    out_L, lit = toned_light(offset, tone, up, s_down, s_up)
    depth = min(max(-offset / max(down, 1e-6), 0.0), 1.0)
    if _name in SHADOW_TINT and depth > 0:
        _tl, tint_c, tint_h = oklch(SHADOW_TINT[_name])
        c = c + (tint_c - c) * depth
        hue = hue + ((tint_h - hue + 180) % 360 - 180) * depth
    return oklch_to_rgb(out_L, c * (1 + SHADOW_CHROMA * depth) * (1 + SHEEN_CHROMA * lit), hue,
                        CHROMA_FLOOR * c * min(1.0, out_L / L), L)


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


def _median(values):
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2


def hue_and_chroma(r: int, g: int, b: int):
    """OKLCh (hue in degrees 0..360, chroma) of an 8-bit colour."""
    _L, a, bb = oklab(r, g, b)
    return math.degrees(math.atan2(bb, a)) % 360, math.hypot(a, bb)


def _lip_red(data: bytes, i: int) -> bool:
    hue, c = hue_and_chroma(*data[4 * i:4 * i + 3])
    return data[4 * i + 3] != 0 and c >= LIP_C and (hue >= LIP_HUES[0] or hue <= LIP_HUES[1])


def _lip_warm(data: bytes, i: int) -> bool:
    hue = hue_and_chroma(*data[4 * i:4 * i + 3])[0]
    return LIP_WARM < hue < LIP_HUES[0]


def _pieces(pixels, w: int) -> list[set]:
    """`pixels` (pixel numbers in a band `w` wide) split into 8-connected pieces, each piece found from the smallest
    pixel number left, its pixels in sheet order (b200skin.cpp Pieces, step for step)."""
    pool, out = set(pixels), []
    for start in sorted(pool):
        if start not in pool:
            continue
        pool.discard(start)
        piece, todo = set(), [start]
        while todo:
            i = todo.pop()
            piece.add(i)
            for d in (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1):
                if i + d in pool:
                    pool.discard(i + d)
                    todo.append(i + d)
        out.append(piece)
    return out


def lip_pixels(data: bytes, w: int, head, marked) -> list[int]:
    """The lips of one head (`head`: its masked pixel numbers in a band `w` wide of RGBA `data`; `marked`: the band's
    masked pixel numbers): unmasked, opaque, red to pink (LIP_HUES) and colourful (LIP_C), over the chin (the mask below
    them in their column), and inside the face (the mask left and right of them in their row) -- or, in a head with none
    of those (a profile, its mouth on the face's edge), the mask on one side within LIP_EDGE pixels.  A piece of them
    (8-connected) is the lips if it reaches below LIP_LOW of the head's height, or (the lowest piece) below LIP_HIGH.  A
    warm one (hue past LIP_WARM) must stand off its cheek; a piece over an eye's white (a brow), one running on into a
    wide red (hair, LIP_SHARE), one by a tall eye white (its outline, a glasses rim, or past LIP_REACH) and one whose
    red runs up to the crown (LIP_CROWN, VF2's own) is not; of what is left the biggest group (LIP_NEAR) is the mouth;
    and a small mouth drawn inside the mask is pulled out of it (LIP_PULL).  The Virtual Villagers patcher's lip_pixels, rule for rule, plus LIP_CROWN (b200skin.cpp LipPixels)."""
    n = len(data) // 4
    rows: dict[int, list[int]] = {}
    lowest: dict[int, int] = {}
    for i in head:
        y, x = divmod(i, w)
        rows.setdefault(y, []).append(x)
        lowest[x] = max(lowest.get(x, y), y)
    if not rows:
        return []
    top, bottom = min(rows), max(rows)
    span = {y: (min(xs), max(xs)) for y, xs in rows.items()}
    own = set(head)
    light = lambda i: lightness(*data[4 * i:4 * i + 3])
    chroma = lambda i: hue_and_chroma(*data[4 * i:4 * i + 3])[1]

    def stands_off(i, both=False):
        # against the cheek next to it (the head's mask within two pixels): darker or more colourful (both: and)
        ring = [j for dy in range(-2, 3) for dx in range(-2, 3) for j in [i + dy * w + dx]
                if j != i and j in own and abs(j % w - i % w) <= 2]
        if not ring:
            return False
        dark = light(i) <= _median([light(j) for j in ring]) - LIP_STAND_L
        red = chroma(i) >= _median([chroma(j) for j in ring]) + LIP_STAND_C
        return (dark and red) if both else (dark or red)

    inside, edge = set(), set()
    for y, (lo, hi) in span.items():
        for x in range(max(0, lo - LIP_EDGE), min(w, hi + LIP_EDGE + 1)):
            i = y * w + x
            if i in marked or data[4 * i + 3] == 0 or lowest.get(x, -1) <= y or not _lip_red(data, i):
                continue
            if _lip_warm(data, i) and (chroma(i) < LIP_WARM_C or not stands_off(i)):
                continue
            (inside if lo < x < hi else edge).add(i)

    def white(j):
        return light(j) >= LIP_EYE_L and chroma(j) < LIP_EYE_C

    def over_an_eye(piece):
        # a brow (or a pink brow mark) sits over an eye: an unmasked white just below it, inside the face
        for i in piece:
            for k in range(1, LIP_EYE_ROWS + 1):
                for d in (-1, 0, 1):
                    j = i + k * w + d
                    if j < n and j not in marked and data[4 * j + 3] and lowest.get(j % w, -1) > j // w and white(j):
                        return True
        return False

    def alone(piece):
        # a mouth is a small red piece; one that runs on into a wide red (hair) is not
        seen, todo = set(piece), sorted(piece)
        while todo:
            i = todo.pop()
            for d in (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1):
                j = i + d
                if 0 <= j < n and j not in seen and j not in marked and _lip_red(data, j):
                    seen.add(j)
                    todo.append(j)
                    if len(seen) > LIP_SHARE * len(head):
                        return False
        return True

    # the eyes: unmasked whites inside the face
    eyes = [i for y, (lo, hi) in sorted(span.items()) for i in range(y * w + lo + 1, y * w + hi)
            if i not in marked and data[4 * i + 3] and lowest.get(i % w, -1) > y and white(i)]
    # an eye's white is LIP_EYE_TALL rows tall or more (teeth are not)
    tall = []
    for piece in _pieces(eyes, w):
        ys = [i // w for i in piece]
        if max(ys) - min(ys) + 1 >= LIP_EYE_TALL:
            tall.append((min(ys), max(ys), min(i % w for i in piece), max(i % w for i in piece)))
    tall_white = {i for i in eyes if any(t0 <= i // w <= t1 and x0 <= i % w <= x1 for t0, t1, x0, x1 in tall)}
    reach = LIP_REACH * max(hi - lo + 1 for lo, hi in span.values())

    def by_an_eye(piece, low):
        if not tall:
            return False
        # an eye's outline: beside a tall white (LIP_EDGE columns), not reaching below it
        if any(low <= ey1 and any(x0 - LIP_EDGE <= i % w <= x1 + LIP_EDGE for i in piece) for _t, ey1, x0, x1 in tall):
            return True
        # a glasses rim (or a lower lid) right under an eye's white: one within LIP_EYE_GAP rows over it
        if any(i - k * w + d in tall_white for i in piece for k in range(1, LIP_EYE_GAP + 1) for d in (-1, 0, 1)):
            return True
        # LIP_REACH: lips lie under the eyes, no farther out than LIP_REACH of the face's width past them
        ex0, ex1 = min(t[2] for t in tall), max(t[3] for t in tall)
        return low <= min(t[0] for t in tall) or not any(ex0 - reach <= i % w <= ex1 + reach for i in piece)

    found = set()
    for pool in (inside, edge):
        out, high = set(), []
        pieces = _pieces(pool, w)
        lowest_piece = max((max(i // w for i in piece) for piece in pieces), default=None)
        for piece in pieces:
            low = max(i // w for i in piece)
            if over_an_eye(piece) or not alone(piece) or by_an_eye(piece, low):
                continue
            if pool is inside and low >= top + LIP_LOW * (bottom - top):
                out |= piece
            elif (pool is inside or low == lowest_piece) and low >= top + LIP_HIGH * (bottom - top):
                high.append(piece)
        for piece in high:                      # high in the face: a face looking up
            out |= piece
        if out:
            # and the mouth's corner where it runs on past the face's edge
            for piece in _pieces(inside | edge, w):
                if not piece.isdisjoint(out):
                    out |= piece & edge
            # LIP_CROWN (Virtual Families 2's own): a piece whose red runs up to the crown is hair or a glasses frame
            crown, hx0, hx1 = top + LIP_CROWN * (bottom - top), min(lowest) - LIP_EDGE, max(lowest) + LIP_EDGE
            for piece in _pieces(out, w):
                seen, todo, high = set(piece), sorted(piece), False
                while todo and not high:
                    i = todo.pop()
                    high = i // w < crown
                    for d in (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1):
                        j = i + d
                        if 0 <= j < n and hx0 <= j % w <= hx1 and j not in seen and j not in marked \
                                and _lip_red(data, j):
                            seen.add(j)
                            todo.append(j)
                if high:
                    out -= piece
            # one mouth (LIP_NEAR): where the lips found lie in groups more than LIP_NEAR apart (an eye's outline, a
            # collar), the group with the most pixels (then the lowest, then the first) is the mouth
            if out:
                found = max(_groups(out, w, LIP_NEAR), key=lambda g: (len(g), max(i // w for i in g), -min(g)))
            break
    # a small mouth drawn inside the mask: below the eyes, between their outer whites, in the lower face
    if eyes:
        ey1 = max(i // w for i in eyes)
        ex0, ex1 = min(i % w for i in eyes), max(i % w for i in eyes)
        pull = {i for i in own if ey1 < i // w and ex0 <= i % w <= ex1 and lowest[i % w] > i // w
                and i // w >= top + LIP_LOW * (bottom - top) and _lip_red(data, i) and not _lip_warm(data, i)
                and stands_off(i, both=True)}
        near = {i + d for i in found for d in (-w - 1, -w, -w + 1, -1, 1, w - 1, w, w + 1)}
        pieces = [p for p in _pieces(pull, w) if len(p) <= LIP_PULL]
        if found:
            found |= {i for p in pieces if not p.isdisjoint(near) for i in p}
        elif pieces:
            # the one nearest the eyes' middle, the lowest of those
            mid = (ex0 + ex1) / 2
            found = set(min(pieces, key=lambda p: (min(abs(i % w - mid) for i in p), -max(i // w for i in p))))
    return sorted(found)


def _groups(pixels: set, w: int, near: int) -> list[set]:
    """`pixels` split into groups: two pixels at most `near` apart across and down are in the same group."""
    pool, out = set(pixels), []
    while pool:
        group, todo = set(), [min(pool)]
        pool.discard(todo[0])
        while todo:
            i = todo.pop()
            group.add(i)
            y, x = divmod(i, w)
            for j in [j for j in pool if abs(j // w - y) <= near and abs(j % w - x) <= near]:
                pool.discard(j)
                todo.append(j)
        out.append(group)
    return out


def _lip_steps(shaded, top, cheek_L, gap=0.0):
    """The lightnesses a lip tries, in order.  On a light tone (the toned cheek at least LIP_LIGHT_FIRST): its shaded
    one, then darker in LIP_STEPS down to SHADOW_FLOOR, then lighter in 2 x LIP_STEPS up to `top`.  On a darker tone:
    lighter first -- from its shaded one, but at least the art's lip-to-cheek lightness gap (and LIP_LIFT) over the
    toned cheek, up to `top` in 2 x LIP_STEPS -- and only then darker."""
    darker = [shaded + (SHADOW_FLOOR - shaded) * k / LIP_STEPS for k in range(LIP_STEPS + 1)] \
        if shaded > SHADOW_FLOOR else [shaded]
    if cheek_L >= LIP_LIGHT_FIRST:
        out = darker
        if top > shaded:
            out += [shaded + (top - shaded) * k / (2 * LIP_STEPS) for k in range(1, 2 * LIP_STEPS + 1)]
        return out
    start = min(max(shaded, cheek_L + max(LIP_LIFT, gap)), top)
    lighter = [start + (top - start) * k / (2 * LIP_STEPS) for k in range(2 * LIP_STEPS + 1)]
    return lighter + darker


def lip_piece(rgbs, centre, cheek, toned, tone, down, up):
    """The colours of one piece of lips (8-connected, `rgbs` in sheet order), as one: a mouth is one coherent red with
    the art's shading in it, never a speckle of dark and light steps.  `centre` the person's middle skin lightness;
    `cheek` and `toned` the cheek round the piece (OKLab) on the art and on the tone; `down`, `up` as shade()'s.  Its
    middle pixel (the median lightness) walks the steps (_lip_steps from its own shaded lightness and gap, `top` raised
    by how far the piece's darkest pixel lies under the middle one); at each step every pixel keeps its own hue and
    chroma and its own lightness offset from the middle one on the art, and the first step at which the piece's mean
    OKLab distance from the toned cheek reaches the art's mean distance (and LIP_MARGIN more) wins (else the farthest)."""
    labs = [oklab(*rgb) for rgb in rgbs]
    lch = [hue_and_chroma(*rgb) for rgb in rgbs]
    ref_L = sorted(lab[0] for lab in labs)[len(labs) // 2]
    target = sum(math.dist(lab, cheek) for lab in labs) / len(labs)
    gap = abs(ref_L - cheek[0])
    shaded = lightness(*shade(ref_L - centre, tone, down, up))
    # room for the whole piece: its pixels darker than the middle one lie that much under it
    top = min(toned[0] + max(gap, target * (1 + LIP_MARGIN)) + ref_L - min(lab[0] for lab in labs), L_CEIL)
    best, best_d = None, -1.0
    for out_L in _lip_steps(shaded, top, toned[0], gap):
        made = []
        for lab, (hue, c) in zip(labs, lch):
            L = min(max(out_L + lab[0] - ref_L, 0.0), L_CEIL)
            made.append(oklch_to_rgb(L, c, hue, 0.0, L))
        d = sum(math.dist(oklab(*m), toned) for m in made) / len(made)
        if d >= target * (1 + LIP_MARGIN):
            return made
        if d > best_d:
            best, best_d = made, d
    return best


def middle(counted, lo: float, hi: float, tone, frames: int) -> float:
    """THE MIDDLE: the lightness, from `lo` to `hi`, at which a person's skin takes tone `tone`'s (a TONE_TABLE row)
    own lightness, so that their frames' toned skin averages MEAN_ABOVE above it, every frame counting alike.
    `counted`: (lightness, weight) of each of the person's colours, darkest first (equal ones in the order of
    r + 256 g + 65536 b), a colour's weight being the sum over its counted pixels of 1 / max(the counted pixels of
    the pixel's frame, FRAME_FULL); `frames`: the sum over the frames of min(counted pixels, FRAME_FULL).  The reach is halved ANCHOR_STEPS times: the toned
    skin is darker the higher the middle (b200skin.cpp Middle, step for step)."""
    L = tone[2]
    target = L + MEAN_ABOVE[tone[0]]
    pixels = frames / FRAME_FULL
    a, b = lo, hi
    for _ in range(ANCHOR_STEPS):
        mid = (a + b) / 2
        up = hi - mid
        s_down, s_up = scales(L, mid - lo, up)
        total = 0.0
        for light, n in counted:
            total += n * toned_light(light - mid, tone, up, s_down, s_up)[0]
        if total / pixels > target:
            a = mid
        else:
            b = mid
    return (a + b) / 2


class Band:
    """One picture's skin, or each person's of a row of cells (`width`: the row's width in pixels, `cell`: a cell's,
    `people`: people side by side): each skin pixel's colour and share, each colour's lightness, and each person's reach (the 2nd and 98th percentiles of the
    pixels with a share of SOLID or more) and the pixels of each colour that set its middle (middle())."""

    def __init__(self, data: bytes, members: dict, width: int = 0, cell: int = 0, people: int = 1,
                 lips: bool = False, outline=()) -> None:
        self.data, self.width, self.cell, self.lips = bytes(data), width, cell, lips and width > 0 and cell > 0
        self.colours = {i: bytes(data[4 * i:4 * i + 3]) for i in members}
        self.shares = dict(members)
        self.outline = frozenset(outline)      # the skin's outline (MASK_OUTLINE): toned, never counted
        self._mouths: dict[int, list[int]] = {}
        self.light = {rgb: lightness(*rgb) for rgb in set(self.colours.values())}
        part = width // max(people, 1) if width else 0
        groups: dict[int, list] = {}
        for i in sorted(self.colours):  # each person's pixels row by row, left to right, as MakeRow walks them
            groups.setdefault((i % width) // part if part else 0, []).append(i)
        self.cells = []                  # (pixels, lo, hi, counted, frames) of each person with skin
        for pixels in groups.values():
            solid = [i for i in pixels if self.counted(i)] or pixels
            ordered = sorted(self.light[self.colours[i]] for i in solid)
            per_frame: dict[int, int] = {}
            for i in solid:
                f = (i % width) // cell if width and cell else 0
                per_frame[f] = per_frame.get(f, 0) + 1
            weight: dict[bytes, float] = {}
            for i in solid:          # every frame counts alike: a pixel weighs 1 / its frame's counted pixels
                f = (i % width) // cell if width and cell else 0
                weight[self.colours[i]] = weight.get(self.colours[i], 0.0) + 1.0 / max(per_frame[f], FRAME_FULL)
            counted = [(self.light[rgb], w) for rgb, w in
                       sorted(weight.items(),
                              key=lambda kv: (self.light[kv[0]], kv[0][0] | kv[0][1] << 8 | kv[0][2] << 16))]
            self.cells.append((pixels, percentile(ordered, PERCENTILES[0]), percentile(ordered, PERCENTILES[2]),
                               counted, sum(min(n, FRAME_FULL) for n in per_frame.values())))

    def counted(self, i: int) -> bool:
        """Pixel i counts in its person's percentiles, average and head size (b200skin.cpp Counted): a share of SOLID
        or more, and not the skin's outline (MASK_OUTLINE)."""
        return self.shares[i] >= SOLID and i not in self.outline

    def toned(self, tone: int) -> dict:
        """{pixel number: (r, g, b)} of every skin pixel in tone `tone` (1..10), and on a head sheet (`lips`) of every
        head's lips (lip_pixels, lip_piece)."""
        row = TONE_TABLE[tone - 1]
        out = {}
        for pixels, lo, hi, counted, frames in self.cells:
            mid = middle(counted, lo, hi, row, frames)
            made = {}
            for i in pixels:
                rgb = self.colours[i]
                if rgb not in made:
                    made[rgb] = shade(self.light[rgb] - mid, row, mid - lo, hi - mid)
                out[i] = blend(made[rgb], rgb, self.shares[i])
            if self.lips:
                self._toned_lips(out, pixels, row, mid, mid - lo, hi - mid)
        return out

    def _toned_lips(self, out: dict, pixels, tone, centre: float, down: float, up: float) -> None:
        """Each head (cell) of one person: its lips in their own colour on the tone (b200skin.cpp ToneLips).  The skin's
        outline is not skin here: the lips are found, and their cheek taken, as on a mask without it."""
        w, cell = self.width, self.cell
        skin = {i: s for i, s in self.shares.items() if i not in self.outline}
        height = len(self.data) // 4 // w
        solid_any = any(self.counted(i) for i in pixels)
        by_cell: dict[int, list[int]] = {}
        for i in pixels:
            by_cell.setdefault((i % w) // cell, []).append(i)
        for k in sorted(by_cell):
            head = by_cell[k]
            if sum(1 for i in head if not solid_any or self.counted(i)) < HEAD_MIN:
                continue
            x0, x1 = k * cell, min((k + 1) * cell, w)
            if k not in self._mouths:               # the lips do not change with the tone
                self._mouths[k] = lip_pixels(self.data, w, [i for i in head if i in skin], skin)
            mouth = set(self._mouths[k])
            for piece in _pieces(mouth, w):
                # the cheek round each piece of the lips: the head's mask within two pixels of it (a mouth pulled out
                # of the mask is not its own cheek)
                ring = sorted({j for i in piece for dy in range(-2, 3) for dx in range(-2, 3)
                               for y, x in [(i // w + dy, i % w + dx)]
                               if 0 <= y < height and x0 <= x < x1 for j in [y * w + x]
                               if j in skin and j not in mouth})
                if not ring:
                    continue
                art = [oklab(*self.colours[j]) for j in ring]
                made = [oklab(*out[j]) for j in ring]
                cheek = tuple(_median([v[n] for v in art]) for n in range(3))
                toned = tuple(_median([v[n] for v in made]) for n in range(3))
                order = sorted(piece)
                for i, rgb in zip(order, lip_piece([tuple(self.data[4 * i:4 * i + 3]) for i in order], centre, cheek,
                                                   toned, tone, down, up)):
                    out[i] = rgb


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


def band_outline(weights, width: int, height: int, x0: int = 0, y0: int = 0, mask_width: int = 0) -> frozenset:
    """The pixel numbers in the band (as band_members) whose mask value is MASK_OUTLINE: the skin's outline, toned but
    never counted (Band's `outline`)."""
    mw = mask_width or width
    return frozenset(y * width + x for y in range(height) for x in range(width)
                     if weights[(y0 + y) * mw + x0 + x] == MASK_OUTLINE)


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
    its whole row of cells with the skin recoloured (Band: each person's own skin sets their shading, MakeRow); a Holiday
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
    def _copy(self, key: tuple, tone: int, band: pi.Image, members, cell: int = 0, people: int = 1,
              lips: bool = False, outline=None) -> pi.Image:
        if key not in self._bands:
            self._bands[key] = (band, Band(band.data, members(), band.width, cell, people, lips,
                                           outline() if outline else ()))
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
                                               entry["width"]), picture.width // COLUMNS[entry["sheet"].lower()],
                          PEOPLE_ACROSS[entry["sheet"].lower()], entry["sheet"].lower() in HEAD_SHEETS,
                          lambda: band_outline(weights, picture.width, cell_h, 0, row * cell_h, entry["width"]))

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
                          lambda: band_members(picture.data, weights, size, size, offset, 0, mask["width"]),
                          outline=lambda: band_outline(weights, size, size, offset, 0, mask["width"]))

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
