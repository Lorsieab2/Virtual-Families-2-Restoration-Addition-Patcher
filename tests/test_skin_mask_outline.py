"""Skin Tones: the skin's see-through outline is skin (the owner, 2026-12-13: every light skin pixel gets toned, except
eyes, brows, lips and hair; found on Virtual Families 1, the same here).

The owner's paint stops short of many faint (alpha 1..254) skin-coloured edge pixels round the arms, legs, hands and
faces, so they were left untoned: light dots round the skin on a dark tone.  runtime/tools/vf2_skin_masks_from_workbench.py's
outline_skin() (Virtual Families 1's rule, number for number) adds them, last of all, on every mask, the Holiday
outfits' too, as MASK_OUTLINE (254) in the 8-bit masks: toned wholly, but never counted in a person's colour (the VF
main PC, 2026-12-13: the outline must not change the colour of the rest of the skin), by src/vf2_skin_art.py's
Band.counted and vf2skin_b200.dll's Counted alike.  The unit tests need nothing; the tests on the game art need the
Skin Tones workbench (VF2_SKIN_WORKBENCH: its "VF2" folder, read only) and skip without it."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import vf2_skin_masks_from_workbench as C  # noqa: E402
import gen_b200_skin_masks as G  # noqa: E402
import vf2_skin_art as A  # noqa: E402

WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")

SKIN, SHADE, LIGHT = (236, 190, 150), (196, 146, 104), (255, 229, 152)
GREEN, BROWN_HAIR, WHITE, LIP = (60, 120, 40), (70, 45, 25), (250, 248, 240), (200, 60, 70)


def _cell(size=24):
    """A cell with an opaque skin square in its middle (rows and columns 6..17) and nothing else."""
    art = np.zeros((size, size, 4), np.uint8)
    art[6:18, 6:18] = SKIN + (255,)
    art[6:18, 6] = SHADE + (255,)                      # some shading, so the skin has a darker side
    skin = np.zeros((size, size), bool)
    skin[6:18, 6:18] = True
    return art, skin


def test_a_faint_skin_coloured_outline_is_added_two_pixels_deep():
    art, skin = _cell()
    art[6:18, 18] = LIGHT + (49,)                      # a light, faint edge (the reported (103,66) is this colour)
    art[6:18, 19] = SHADE + (20,)                      # and a fainter outline past it
    out = C.outline_skin(art, skin, 24, 24, head=False)
    assert out[6:18, 18].all() and out[6:18, 19].all()
    assert (out & ~skin).sum() == 24 and (out | ~skin).all()        # only adds, and only those


def test_an_edge_by_the_cloth_or_of_another_hue_or_too_dark_stays_out():
    art, skin = _cell()
    art[6:18, 18:21] = GREEN + (255,)                  # a green sleeve right of the arm
    art[4, 6:18] = GREEN + (60,)                       # a faint green edge above it
    art[18, 6:18] = (40, 30, 20, 40)                   # the dark drawn outline below it
    art[6:18, 5] = (30, 30, 30, 60)                    # a hueless grey one left of it
    out = C.outline_skin(art, skin, 24, 24, head=False)
    assert (out == skin).all()


def test_the_edge_where_the_skin_meets_the_cloth_is_the_cloths():
    art, skin = _cell()
    art[6:18, 19:22] = (170, 120, 80, 255)             # tan cloth beside the arm, one faint pixel between
    art[6:18, 18] = (172, 122, 82, 90)                 # the blend, of the cloth's colour
    out = C.outline_skin(art, skin, 24, 24, head=False)
    assert not out[6:18, 18].any()


def test_on_a_head_an_eyes_white_the_lips_and_a_brow_never_join_and_hair_stays_out():
    art, skin = _cell()
    art[8, 18] = WHITE + (90,)                         # an eye's white at a profile's edge
    art[14, 18] = LIP + (90,)                          # the lips
    art[10, 18] = (120, 85, 55, 90)                    # a brow's end: far darker than the face
    art[2:6, 6:18] = BROWN_HAIR + (255,)               # hair over the head, its faint edge on the face
    art[5, 6:18] = (150, 110, 80, 70)
    for head in (True, False):
        out = C.outline_skin(art, skin, 24, 24, head=head)
        assert not out[5, 6:18].any()                  # the hair's edge, nearer the hair than the skin
    out = C.outline_skin(art, skin, 24, 24, head=True)
    assert not out[8, 18] and not out[14, 18] and not out[10, 18]
    assert (out == skin).all()


def test_it_stays_in_its_cell_and_where_it_may_be():
    art, skin = _cell()
    wide_art = np.zeros((24, 40, 4), np.uint8)         # two cells 20 wide: the skin's right edge at column 17
    wide_art[:, :24] = art
    wide_art[6:18, 18:21] = LIGHT + (49,)              # a faint run to the cell's edge and one column past it
    wide = np.zeros((24, 40), bool)
    wide[:, :24] = skin
    out = C.outline_skin(wide_art, wide, 20, 24, head=False)
    assert out[6:18, 18:20].all() and not out[:, 20:].any()
    out = C.outline_skin(wide_art, wide, 20, 24, head=False, allowed=np.zeros((24, 40), bool))
    assert (out == wide).all()


def test_the_outline_reaches_no_further_than_the_skins_colours_round_it():
    art, skin = _cell()
    art[6:18, 18:24] = LIGHT + (49,)                   # a faint run six pixels out
    out = C.outline_skin(art, skin, 24, 24, head=False)
    assert out[6:18, 18:21].all() and not out[:, 21:].any()   # OUTLINE_REACH (3) past the opaque skin


def test_the_outline_is_deterministic():
    art, skin = _cell()
    art[6:18, 18] = LIGHT + (49,)
    art[18, 6:18] = SKIN + (30,)
    a = C.outline_skin(art, skin, 24, 24, head=False)
    b = C.outline_skin(art.copy(), skin.copy(), 24, 24, head=False)
    assert (a == b).all()


# ---- the shipped masks -------------------------------------------------------------------------------------------

ENTRIES = json.loads((C.OUT / "masks.json").read_text(encoding="utf-8"))
TARGETS = [(m["sheet"], m) for m in ENTRIES["masks"]] + [(m["mask"], m) for m in ENTRIES["holiday_masks"]]


@pytest.mark.parametrize("target,entry", TARGETS, ids=[t for t, _e in TARGETS])
def test_no_skin_coloured_outline_pixel_is_left_untoned(target, entry):
    """No part see-through pixel that touches the toned skin and has the skin's colour (outline_candidates: the
    skin's hue, no darker than its darkest shading, nearer the skin's colours round it than any other's) is left out
    of a shipped mask.  The masks before 2026-12-13 left 84,308 in all after the outline's every pass (VF2 female
    bodies alone 23,872)."""
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    layer = C.layer_name(target)
    alpha = C.shipped_alpha((C.OUT / target).read_bytes())
    art = C.read_art(Path(WORKBENCH) / "layers" / layer / "Game art (locked).png", alpha.shape)
    cell_w, cell_h, head, allowed = C.outline_layout(target, entry["width"], entry["height"], entry.get("rows", 1))
    if head:
        allowed = ~C.untoned_eyes(layer, alpha.shape)
    left = C.outline_candidates(art, alpha > 0, cell_w, cell_h, head, allowed)
    ys, xs = np.nonzero(left)
    assert not left.any(), f"{target}: {len(ys)} untoned, e.g. {list(zip(xs.tolist(), ys.tolist()))[:10]} (x, y)"


# ---- the recolour: the outline is toned, never counted -------------------------------------------------------------

def _band(faint: bool):
    """A body of 30 x 12: opaque skin shaded from light to dark across, and (faint) a dark see-through edge column."""
    width, height = 30, 12
    data = bytearray(4 * width * height)
    members, edge = {}, []
    for y in range(height):
        for x in range(2, 24):
            v = 250 - 6 * x
            data[4 * (y * width + x):4 * (y * width + x) + 4] = bytes((v, int(v * 0.78), int(v * 0.62), 255))
            members[y * width + x] = 255
        if faint:
            i = y * width + 24
            data[4 * i:4 * i + 4] = bytes((110, 80, 60, 70))
            members[i] = A.share(A.MASK_OUTLINE, 70)
            edge.append(i)
    return bytes(data), members, edge, width


@pytest.mark.parametrize("tone", [1, 5, 10])
def test_the_outline_is_toned_but_never_moves_the_rest_of_the_skin(tone):
    data, members, edge, width = _band(faint=True)
    _plain, before, _none, _w = _band(faint=False)
    old = A.Band(data, before, width, 30).toned(tone)
    new = A.Band(data, members, width, 30, outline=edge).toned(tone)
    assert all(members[i] == 255 for i in edge)                       # wholly toned
    assert {i: new[i] for i in before} == old                         # the rest exactly as it was
    assert all(new[i] != tuple(data[4 * i:4 * i + 3]) for i in edge)  # and the edge is toned
    counted = A.Band(data, members, width, 30).toned(tone)            # counted, the edge would move the rest
    assert any(counted[i] != old[i] for i in before)


def test_an_old_1_bit_mask_reads_and_tones_as_before():
    """A 1-bit mask (every mask before 2026-12-13 that had no soft edge) still reads as 0 and 255, holds no outline,
    and tones exactly as the same skin in an 8-bit mask; the format is the PNG's bit depth, never a guess."""
    bits = np.zeros((12, 30), bool)
    bits[:, 2:24] = True
    old_png = G.mask_png([bytes(r) for r in np.packbits(bits, axis=1)], 30)
    new_png = C.grey_png(np.where(bits, 255, 0).astype(np.uint8).tobytes(), 30, 12)
    assert old_png[24] == 1 and new_png[24] == 8
    data, _members, _edge, width = _band(faint=True)
    toned = []
    for png in (old_png, new_png):
        w, h, values = A.read_mask(png)
        assert (w, h) == (30, 12) and set(values) == {0, 255}
        assert A.band_outline(values, w, h) == frozenset()
        members = A.band_members(data, values, w, h)
        toned.append(A.Band(data, members, w, 30, outline=A.band_outline(values, w, h)).toned(7))
    assert toned[0] == toned[1]


def test_b200skin_counts_as_the_recolour_does():
    """vf2skin_b200.dll is built on the main PC, so its rule is checked in its source: Counted leaves the outline out
    of every count (frame sizes, colour counts, middle weights) as Band.counted does, a 1-bit mask holds no outline,
    and the header's SkinOutline is MASK_OUTLINE."""
    src = (ROOT / "runtime" / "native" / "b200skin" / "b200skin.cpp").read_text(encoding="utf-8")
    assert re.search(r"static bool Counted\(unsigned mask, unsigned share\) \{\s*"
                     r"return share >= SkinSolid && mask != SkinOutline;\s*\}", src)
    make = src[src.index("static SdlSurface *MakeRow("):]
    make = make[:make.index("\n}\n")]
    assert make.count("Counted(m, share)") == 2 and "share >= SkinSolid" not in make
    assert "if (Counted(m, share)) { ++frameSolid[" in make and "if (counted) { ++c->count; ++solid; }" in make
    assert "if (!anySolid || counted) {" in make
    assert "return (row[x >> 3] >> (7 - (x & 7))) & 1 ? 255u : 0u;" in src         # a 1-bit mask: 0 or 255
    assert "(body[8] == 1 || body[8] == 8)" in src and "*soft = depth == 8;" in src  # the format: the bit depth
    tables = (ROOT / "runtime" / "native" / "b200skin" / "skin_tables.h").read_text(encoding="utf-8")
    assert f"SkinOutline = {A.MASK_OUTLINE};" in tables and A.MASK_OUTLINE == C.MASK_OUTLINE == 254
    lips = src[src.index("static void ToneLips("):]
    lips = lips[:lips.index("\n}\n")]
    assert "return m != SkinOutline && Share(m, alpha(i)) != 0;" in lips       # the outline is not skin to the lips
    assert lips.count("Share(") == 1


# ---- the lips: found, and their cheek taken, as on a mask without the outline ----------------------------------------

# (sheet, row): a head row whose outline touches its lips' search (female_heads10 row 26 lost 4 lip pixels to it, and
# moved others, before the lips left the outline out).
LIP_ROWS = (("female_heads10.png", 26),)


@pytest.mark.parametrize("tone", [1, 5, 10])
@pytest.mark.parametrize("sheet,row", LIP_ROWS)
def test_the_outline_never_moves_the_lips_or_the_skin_of_a_head(sheet, row, tone):
    """Every pixel the recolour tones on the mask without its outline (the skin and the lips) is toned exactly the
    same with it."""
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    entry = next(m for m in ENTRIES["masks"] if m["sheet"] == sheet)
    w, h, values = A.read_mask((C.OUT / sheet).read_bytes())
    art = C.read_art(Path(WORKBENCH) / "layers" / sheet[:-4] / "Game art (locked).png", (h, w))
    ch = h // entry["rows"]
    data = np.ascontiguousarray(art[row * ch:(row + 1) * ch]).tobytes()
    members = A.band_members(data, values, w, ch, 0, row * ch, w)
    outline = A.band_outline(values, w, ch, 0, row * ch, w)
    assert outline and sheet.lower() in A.HEAD_SHEETS
    cell, people = w // A.COLUMNS[sheet], A.PEOPLE_ACROSS[sheet]
    old = A.Band(data, {i: s for i, s in members.items() if i not in outline}, w, cell, people, True).toned(tone)
    new = A.Band(data, members, w, cell, people, True, outline).toned(tone)
    assert {i: new.get(i) for i in old} == old


# ---- the portrait bodies (highrez_bodies_final2) -------------------------------------------------------------------

HIGHREZ = "highrez_bodies_final2.png"
# Row 8, column 1: an arm's faint skin-coloured edge (cell x, y; alpha 36 to 97), left out before 2026-12-13.
ARM_OUTLINE = [(65, y) for y in (87, 88, 89)] + [(65, y) for y in range(124, 131)] + [(94, y) for y in range(131, 135)]
# Each body's average toned colour over its skin, (man, woman), per (row, tone), from origin/main 5bc19583's masks and
# recolour (2026-12-13).
OLD_AVERAGE = {
    (3, 1): ((239.62, 216.56, 207.78), (239.3, 216.4, 207.64)),
    (3, 5): ((199.25, 131.89, 79.85), (197.68, 131.62, 80.42)),
    (3, 10): ((49.31, 32.65, 23.89), (49.37, 32.74, 24.03)),
    (8, 1): ((240.4, 216.37, 207.86), (238.63, 216.19, 207.49)),
    (8, 5): ((199.1, 130.98, 77.72), (196.9, 132.0, 82.03)),
    (8, 10): ((49.32, 32.8, 24.22), (49.39, 32.86, 24.2)),
    (20, 1): ((240.34, 216.09, 207.73), (240.15, 216.49, 207.79)),
    (20, 5): ((200.45, 130.84, 76.16), (199.5, 131.11, 78.12)),
    (20, 10): ((49.47, 32.76, 24.16), (49.32, 32.65, 23.95)),
}


def _highrez():
    entry = next(m for m in ENTRIES["masks"] if m["sheet"] == HIGHREZ)
    w, h, values = A.read_mask((C.OUT / HIGHREZ).read_bytes())
    return entry, w, h, values


def _highrez_band(row: int):
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    entry, w, h, values = _highrez()
    art = C.read_art(Path(WORKBENCH) / "layers" / "highrez_bodies_final2" / "Game art (locked).png", (h, w))
    ch = h // entry["rows"]
    data = np.ascontiguousarray(art[row * ch:(row + 1) * ch]).tobytes()
    members = A.band_members(data, values, w, ch, 0, row * ch, w)
    outline = A.band_outline(values, w, ch, 0, row * ch, w)
    skin = A.Band(data, members, w, w // A.COLUMNS[HIGHREZ], A.PEOPLE_ACROSS[HIGHREZ], False, outline)
    return data, w, members, outline, skin


def test_the_arms_faint_outline_is_in_the_mask_as_the_outline():
    entry, w, h, values = _highrez()
    ch, cw = h // entry["rows"], w // A.COLUMNS[HIGHREZ]
    marked = [values[(8 * ch + y) * w + cw + x] for x, y in ARM_OUTLINE]
    assert marked == [A.MASK_OUTLINE] * len(ARM_OUTLINE)
    assert all(values[(8 * ch + y) * w + cw + x - 2] == 0 for x, y in ARM_OUTLINE)    # the empty pixels past it


@pytest.mark.parametrize("tone", [1, 5, 10])
def test_the_arms_faint_outline_is_toned(tone):
    data, w, members, outline, skin = _highrez_band(8)
    toned = skin.toned(tone)
    cw = w // A.COLUMNS[HIGHREZ]
    for x, y in ARM_OUTLINE:
        i = y * w + cw + x
        assert i in outline and members[i] == 255 and toned[i] != tuple(data[4 * i:4 * i + 3]), (x, y)


@pytest.mark.parametrize("row,tone", sorted(OLD_AVERAGE))
def test_the_portrait_bodies_keep_their_old_average_colour(row, tone):
    """(The VF main PC, 2026-12-13: adding the faint edge pixels must not change the colour of the rest of the skin.)
    Each body's skin but the outline averages within one level of what it did before the outline was added."""
    _data, w, members, outline, skin = _highrez_band(row)
    toned = skin.toned(tone)
    for person, old in enumerate(OLD_AVERAGE[(row, tone)]):
        pixels = [i for i in members if i not in outline and (i % w) // (w // 2) == person]
        now = np.mean([toned[i] for i in pixels], 0)
        assert float(np.abs(now - np.array(old)).max()) <= 1.0, (person, now.round(2).tolist(), old)
