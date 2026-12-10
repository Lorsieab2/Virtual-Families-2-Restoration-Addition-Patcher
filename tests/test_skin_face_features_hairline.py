"""The owner, 2026-12-07: "For porcelain + all tones make sure the facial features are apparent. The mouths and eyes
disappear." / "beware of light patches in the hairline" / "fix the light pixels in the hairlines".

On pinned head cells, drawn with the shipped masks and src/vf2_skin_art.py's recolour (the DLL's, held to it by
tests/test_b200_skin_tones.py):

* FEATURE CONTRAST: the toned skin's darker pixels (the mouth line, the lips' shading, the lash line, the eye's outline,
  the nose's shadow: more than 0.15 OKLab lightness under the cell's median skin in the art) lie, on average, at least
  MIN_RATIO of the art's own distance below the toned median skin, on Porcelain and on Ebony.  Before the fix the ratio
  was about 0.65 to 0.78 on Porcelain and 0.25 to 0.48 on Ebony (SHADING squeezed them); the Virtual Villagers
  patcher's shadow rule (SHADOW_SHADING, FEATURE_GIVE) keeps the art's whole shading below the middle skin.
* NO LIGHT PATCHES on Ebony: an opaque untoned pixel within 3 px of the toned skin that is no eye, brow or lip
  (skin_masks_from_descriptions.head_features and eye_whites), keeps its hue in the head's old drawing (so it is not
  hair, which grays), is on the skin's hue and stays more than 0.3 lighter than the toned median skin is a light patch.
  Male head 32 (the owner's screenshot: red hair, glasses, the whole forehead band pale), big head row 1's
  three-quarter woman (a light patch under her bangs) and the Family Tree's big heads (Bonzo, row 34; Zodiac, row 30;
  Papiri, row 49) are pinned.

Needs the game art, taken from the Skin Tones workbench (VF2_SKIN_WORKBENCH: its "VF2" folder, read only); skipped
without it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "src"))

WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")
PORCELAIN, EBONY = 1, 10
MIN_RATIO = {PORCELAIN: 0.75, EBONY: 0.5}
# (sheet, row, columns, the most light-patch pixels on Ebony in the row): measured on the fixed masks
# What is left is flagged for the owner, never a forehead band: single pixels at the glasses' frames and the eye and lip
# corners, the pale rims of brows, and on the old man (male_heads10 row 32) his grayed brows and the cream line under
# his silver hair (hair-gray, so untoned: the coordinator, 2026-12-08; both pinned below).  Since VV's brow band
# (VV #965 6d3180115) the counts also hold brow-colored pixels 2 to 7 rows over the eye whites that the band took out of
# the mask (a brow is never skin) and this test's own brow finders do not all see, and since VV's scalp pass
# (a9c6207c7) the hair's shadow over the eyes, untoned (Papiri, row 49: 17 to 38); every count below includes them.
PINNED = (
    ("male_heads00", 32, tuple(range(12)), 10),     # the owner's screenshot (was 21, most of the band out of reach)
    ("male_heads10", 32, tuple(range(12)), 50),    # the same man old (was 26; grayed brows now in reach)
    ("bigheads00", 32, (0, 1, 2), 4),              # his big head (was 31)
    # row 1's woman, light under the bangs (was 13; then 6; 11 since the brows are never skin, 2026-12-08: the pale
    # rims of her orange brow arcs, 1 px off the arc, plus single eye- and mouth-corner pixels)
    ("bigheads00", 1, (3, 4, 5), 26),
    # Zodiac (was 39; then 12; 17 since the brows are never skin: her brows' pale rims, plus single eye- and
    # mouth-corner pixels; her eyelid crease stays toned, test_zodiacs_eyelid_crease_is_toned...)
    ("bigheads00", 30, (3, 4, 5), 34),
    ("bigheads00", 34, (3, 4, 5), 2),              # Bonzo: the forehead between the glasses and the bangs
    ("bigheads00", 49, (3, 4, 5), 38),              # Papiri (was 6; then 3; 4 since a jump never crosses hair: one pixel)
    ("female_heads00", 7, tuple(range(12)), 11),    # the owner's earlier eye-ring head (was 7)
)


def _need():
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    return pytest.importorskip("numpy"), pytest.importorskip("PIL.Image")


def _art(Image, np, sheet):
    return np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Game art (locked).png").convert("RGBA"))


def _toned_row(np, A, art, sheet, row, tone):
    """(art band, toned band, mask band, cell width) of one row, toned as vf2_skin_art.Toner.toned_row tones it."""
    w, h, weights = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
    name = f"{sheet}.png"
    ch = h // A.mask_info()[name]["rows"]
    band = art[row * ch:(row + 1) * ch].copy()
    skin = A.Band(band.tobytes(), A.band_members(band.tobytes(), weights, w, ch, 0, row * ch, w), w,
                  w // A.COLUMNS[name], A.PEOPLE_ACROSS[name], name in A.HEAD_SHEETS)
    out = band.copy()
    flat = out.reshape(-1, 4)
    for i, rgb in skin.toned(tone).items():
        flat[i, :3] = rgb
    mask = np.frombuffer(weights, np.uint8).reshape(h, w)[row * ch:(row + 1) * ch] > 0
    return band, out, mask, w // A.COLUMNS[name]


@pytest.mark.parametrize("sheet,row,cols,_most", PINNED)
@pytest.mark.parametrize("tone", (PORCELAIN, EBONY))
def test_the_facial_features_keep_their_contrast(sheet, row, cols, _most, tone):
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    art, toned, mask, cw = _toned_row(np, A, _art(Image, np, sheet), sheet, row, tone)
    ratios = []
    for c in cols:
        sl = slice(c * cw, (c + 1) * cw)
        a, t, m = art[:, sl], toned[:, sl], mask[:, sl]
        skin = m & (a[..., 3] >= 128)
        if skin.sum() < 20:
            continue
        la, lt = D.oklab(a[..., :3])[..., 0], D.oklab(t[..., :3])[..., 0]
        l0a, l0t = np.median(la[skin]), np.median(lt[skin])
        feature = skin & (la < l0a - 0.15)
        if feature.sum():
            ratios.append(float(np.mean((l0t - lt[feature]) / (l0a - la[feature]))))
    assert ratios, "no feature pixels in the pinned cells"
    assert np.mean(ratios) >= MIN_RATIO[tone], f"{sheet} row {row} tone {tone}: contrast ratios {ratios}"


@pytest.mark.parametrize("sheet,row,cols,most", PINNED)
def test_no_light_patch_at_the_forehead_or_hairline_on_ebony(sheet, row, cols, most):
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    art_s = _art(Image, np, sheet)
    pair_s = _art(Image, np, sheet[:-2] + ("10" if sheet.endswith("00") else "00"))
    art, toned, mask, cw = _toned_row(np, A, art_s, sheet, row, EBONY)
    ch = art.shape[0]
    pair = pair_s[row * ch:(row + 1) * ch]
    found = {}
    for c in cols:
        sl = slice(c * cw, (c + 1) * cw)
        a, t, m, p = art[:, sl], toned[:, sl], mask[:, sl], pair[:, sl]
        skin = m & (a[..., 3] >= 128)
        if skin.sum() < 20:
            continue
        la, lt, lp = D.oklab(a[..., :3]), D.oklab(t[..., :3]), D.oklab(p[..., :3])
        dark, lips, iris = D.head_features(a, a[..., 3] > 0, m)
        near = m | (D.dilate(m, 3) & (a[..., 3] >= 128))
        # the brow band's brows (VV's rule) are judged on the mask with its untoned neighbours put back
        off = dark | lips | iris | D.eye_whites(a, near) | D.brows(a, p, m) | D.brow_band(a, near)
        hue0 = D.skin_stats(la, skin)[0]
        patch = ((a[..., 3] >= 128) & ~m & ~off & D.dilate(skin, 3) & (np.hypot(la[..., 1], la[..., 2]) >= 0.03)
                 & (np.hypot(lp[..., 1], lp[..., 2]) >= 0.035) & (np.abs(D.hue_off(la, hue0)) <= 40)
                 & (lt[..., 0] > np.median(lt[..., 0][skin]) + 0.3))
        if patch.any():
            found[c] = int(patch.sum())
    assert sum(found.values()) <= most, f"{sheet} row {row}: light patch pixels by column {found}"


# forehead pixels between the bangs left untoned in a pinned row: single pixels that become forehead only once the old
# heads' rule 2 (skin_mask_rules) has taken skin round them away, or that the workbench's hand-drawn mask and the
# descriptions' own mask judge apart (flagged)
FOREHEAD_LEFT = 5
LIP_SLACK = 0.005               # a piece's mean: 8-bit sRGB rounding of lip_piece's colours
# Heads whose "lips" are no lips and sRGB cannot carry: man 32's big head (col 0), a short dark-red run under his red
# glasses' rim, low on the face; his lenses are blue, not the white the Virtual Villagers patcher's eye rules look for,
# and it does not reach LIP_CROWN (flagged)
NOT_LIPS = {("bigheads00", 32, 0)}


def _heads(np, mask, art, w, cw, c):
    """The masked pixel numbers (in the band) of column c's head."""
    flat = np.flatnonzero(mask.reshape(-1) & (art[..., 3].reshape(-1) > 0))
    return [int(i) for i in flat[(flat % w >= c * cw) & (flat % w < (c + 1) * cw)]]


@pytest.mark.parametrize("sheet,row,cols,_most", PINNED)
@pytest.mark.parametrize("tone", range(1, 11))
def test_the_lips_stand_out_from_the_cheek_as_in_the_art(sheet, row, cols, _most, tone):
    """The owner, 2026-12-07: "Make sure the lips in porcelain are visible like the base skin tone!!! Across all skin
    tones!!!"  (the Virtual Villagers patcher's lip_piece).  The lips (vf2_skin_art.lip_pixels) stay out of the skin
    mask; on every tone each piece of them (8-connected) keeps its pixels' hue and stands off the toned cheek round it
    (the median OKLab of the head's mask within 2 px, the lips not counted) at least as far on average (OKLab distance)
    as on the art, within LIP_SLACK."""
    np, Image = _need()
    import vf2_skin_art as A
    art, toned, mask, cw = _toned_row(np, A, _art(Image, np, sheet), sheet, row, tone)
    h, w = art.shape[:2]
    data = art.tobytes()
    marked = {int(i) for i in np.nonzero(mask.reshape(-1) & (art[..., 3].reshape(-1) > 0))[0]}
    flat_a, flat_t = art.reshape(-1, 4), toned.reshape(-1, 4)
    checked = 0
    for c in cols:
        head = _heads(np, mask, art, w, cw, c)
        mouth = set(A.lip_pixels(data, w, head, marked)) if head else set()
        if not mouth or (sheet, row, c) in NOT_LIPS:
            continue
        for piece in A._pieces(mouth, w):
            ring = sorted({y * w + x for i in piece for dy in range(-2, 3) for dx in range(-2, 3)
                           for y, x in [(i // w + dy, i % w + dx)] if 0 <= y < h and c * cw <= x < (c + 1) * cw
                           and y * w + x in marked and y * w + x not in mouth})
            if not ring:
                continue
            cheek = np.median([A.oklab(*map(int, flat_a[j, :3])) for j in ring], axis=0)
            cheek_t = np.median([A.oklab(*map(int, flat_t[j, :3])) for j in ring], axis=0)
            want = np.mean([np.linalg.norm(np.array(A.oklab(*map(int, flat_a[i, :3]))) - cheek) for i in piece])
            got = np.mean([np.linalg.norm(np.array(A.oklab(*map(int, flat_t[i, :3]))) - cheek_t) for i in piece])
            assert got >= want - LIP_SLACK, \
                f"{sheet} row {row} col {c} tone {tone}: piece mean {got:.3f} under the art's {want:.3f}"
            checked += 1
    if not checked:
        pytest.skip("no lips in the pinned cells")


def test_forehead_and_hairline_tone_a_forehead_above_glasses_and_a_blended_hair_edge():
    """forehead_and_hairline on a drawn head: a cream forehead cut off from the face by a dark glasses frame (3 px)
    is skin when the old drawing keeps its hue; the same band is hair when the old drawing turns it gray; a pixel half
    skin and half dark hair at the hairline is toned, the hair's own darker core is not."""
    np = pytest.importorskip("numpy")
    import skin_masks_from_descriptions as D
    h, w = 40, 30
    face, cream, hair, frame, gray = (236, 190, 150), (250, 228, 190), (120, 20, 20), (60, 20, 20), (150, 150, 150)

    def head(band, hair_c):
        a = np.zeros((h, w, 4), np.uint8)
        a[..., 3] = 255
        a[:, :, :3] = hair_c
        a[14:38, 4:26, :3] = face
        a[11:14, 4:26, :3] = frame
        a[6:11, 4:26, :3] = band
        a[5, 4:26, :3] = [(c1 + c2) // 2 for c1, c2 in zip(band, hair_c)]     # a blended hairline
        return a

    young = head(cream, hair)
    old = head(cream, gray)                                                    # the same man grown old: gray hair
    skin = np.zeros((h, w), bool)
    skin[14:38, 4:26] = True
    f, b = D.forehead_and_hairline(young, old, skin, skin)
    assert f[6:11, 4:26].all(), "the forehead above the glasses is skin"
    assert not f[11:14].any() and not b[11:14].any(), "the glasses frame stays as it is"
    assert not f[5].any() and b[5, 5:25].sum() >= 15, "the blended hairline is toned as a blend"
    assert not (f | b)[:4].any(), "the hair's darker core is not"
    f, b = D.forehead_and_hairline(young, head(gray, gray), skin, skin)
    assert not f.any(), "a band that grays in the old drawing is hair"

    # an old head: white hair, a hairline half skin and half white hair, and a cream highlight speck on the forehead
    def plain(hair_c):
        a = np.zeros((h, w, 4), np.uint8)
        a[..., 3] = 255
        a[:, :, :3] = hair_c
        a[8:38, 4:26, :3] = face
        a[7, 4:26, :3] = [(c1 + c2) // 2 for c1, c2 in zip(face, hair_c)]
        a[12, 14, :3] = (252, 250, 235)
        return a
    skin = np.zeros((h, w), bool)
    skin[8:38, 4:26] = True
    skin[12, 14] = False
    f, b = D.forehead_and_hairline(plain((245, 245, 250)), plain(hair), skin, skin)
    assert b[7, 5:25].sum() >= 15, "a white hairline's mixed pixels are toned"
    assert f[12, 14], "a light speck in the forehead, the same in both drawings, is skin"
    assert not (f | b)[:6].any(), "the white hair is not"


ARC, CREASE = (245, 170, 95), (170, 120, 90)


def _eye_head(np, *above):
    """A drawn head: skin, one eye (white, blue iris, dark pupil) at rows 20-25, and above it bands of
    (first row, end row, colour) across columns 7-18."""
    a = np.zeros((40, 30, 4), np.uint8)
    a[..., 3] = 255
    a[:, :, :3] = (60, 40, 30)                       # dark hair around the face
    a[4:38, 3:27, :3] = (236, 190, 150)              # the face
    a[20:26, 8:18, :3] = (250, 250, 250)             # the eye white
    a[21:25, 11:15, :3] = (70, 130, 230)             # the iris
    a[22:24, 12:14, :3] = (20, 20, 30)               # the pupil
    for r0, r1, colour in above:
        a[r0:r1, 7:19, :3] = colour
    skin = np.zeros((40, 30), bool)
    skin[4:38, 3:27] = True
    skin[20:26, 8:18] = False
    return a, skin


def test_a_brow_arc_or_a_grayed_brow_is_never_skin_but_an_eyelid_crease_is():
    """The coordinator, 2026-12-08 (the owner's rule: inside a face only the eyes, brows, lips and hair stay untoned):
    the big heads' orange brow arcs and the old man's grayed brows are brows even where the two drawings agree; an
    eyelid crease (darker than the skin) and a thin light line along a brow are skin."""
    np = pytest.importorskip("numpy")
    import skin_masks_from_descriptions as D
    a, skin = _eye_head(np, (14, 19, ARC))
    b = D.brows(a, a, skin)
    assert b[14:19, 8:18].sum() >= 40, "the orange arc above the eye, the same in both drawings, is a brow"
    assert not b[:12].any() and not b[26:].any(), "nothing far above or below the eye"
    a, skin = _eye_head(np, (18, 19, ARC), (19, 20, CREASE))
    assert not D.brows(a, a, skin).any(), "a thin light line and a darker eyelid crease are skin"
    old, skin = _eye_head(np, (16, 18, (160, 160, 160)))
    young, _ = _eye_head(np, (16, 18, (90, 60, 40)))
    b = D.brows(old, young, skin)
    assert b[16:18, 7:19].sum() >= 20, "a brow gray in the old drawing and dark in the young one is a brow"
    assert not D.brows(old, old, skin).any(), "the same gray band in both drawings is no grayed brow"


def _mask(np, A, sheet):
    w, h, weights = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
    return np.frombuffer(weights, np.uint8).reshape(h, w) > 0


def _cell(np, A, a, sheet, row, col):
    name = f"{sheet}.png"
    ch, cw = a.shape[0] // A.mask_info()[name]["rows"], a.shape[1] // A.COLUMNS[name]
    return slice(row * ch, (row + 1) * ch), slice(col * cw, (col + 1) * cw)


# (sheet, row, columns, the fewest brow pixels the rule finds in the row, the most of them toned): the old man's grayed
# brows (male head 32 old).  The big heads' orange arcs over the eyes of row 1's woman and Zodiac (row 30) were held
# here as brows; under the coordinator's 2026-12-08 ruling (Jessiana: a light, warm arc under a brow is lit skin, only
# the dark stroke is the brow) they are lit lids and toned (test_the_lit_lids_under_the_brows_are_toned)
BROW_CELLS = (("male_heads10", 32, tuple(range(12)), 100, 3),)


@pytest.mark.parametrize("sheet,row,cols,fewest,most", BROW_CELLS)
def test_the_brows_are_never_toned(sheet, row, cols, fewest, most):
    """The coordinator, 2026-12-08 (the owner's rule: brows are never skin): the orange brow arcs of the big heads'
    row 1 woman and Zodiac, and the old man 32's grayed brows, are untoned, even where the two drawings agree."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, p_s = _art(Image, np, sheet), _art(Image, np, sheet[:-2] + ("10" if sheet.endswith("00") else "00"))
    m_s = _mask(np, A, sheet)
    found = toned = 0
    for c in cols:
        sl = _cell(np, A, a_s, sheet, row, c)
        b = D.brows(a_s[sl], p_s[sl], m_s[sl])
        found += int(b.sum())
        toned += int((b & m_s[sl]).sum())
    assert found >= fewest, f"{sheet} row {row}: only {found} brow pixels found"
    assert toned <= most, f"{sheet} row {row}: {toned} brow pixels toned"


def test_zodiacs_eyelid_crease_is_toned_and_the_cream_line_under_silver_hair_is_not():
    """The coordinator, 2026-12-08: Zodiac's eyelid crease is part of the face (toned); the cream line under the old
    man 32's silver hair is hair-gray (chroma under GROW_MIN_C), so it stays untoned."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a = _art(Image, np, "bigheads00")
    sl = _cell(np, A, a, "bigheads00", 30, 3)
    m = _mask(np, A, "bigheads00")[sl]
    assert all(m[36, x] for x in (46, 48, 49)), "Zodiac's eyelid crease is skin"
    a = _art(Image, np, "male_heads10")
    sl = _cell(np, A, a, "male_heads10", 32, 4)
    m, cell = _mask(np, A, "male_heads10")[sl], a[sl]
    lab = D.oklab(cell[18:19, 24:31, :3])[0]
    assert (np.hypot(lab[:, 1], lab[:, 2]) < D.GROW_MIN_C).all(), "the cream line is hair-gray"
    assert not m[18, 24:31].any(), "the cream line under the silver hair is not toned"


def test_a_flower_in_the_hair_is_never_forehead():
    """Big head row 18's woman wears a yellow flower in her red hair, the same in both drawings, above her forehead:
    FOREHEAD once jumped to it over the bangs and toned it.  A jump never crosses hair (FH_WALL_DE)."""
    np, Image = _need()
    import vf2_skin_art as A
    a = _art(Image, np, "bigheads00")
    m = _mask(np, A, "bigheads00")[_cell(np, A, a, "bigheads00", 18, 3)]
    assert m[8:23, 45:66].sum() == 0, "the flower is toned"


# (row, the most toned pixels of hair (richly coloured in both drawings, hue turning) in the row's six big heads)
BANG_ROWS = ((26, 0), (37, 0), (38, 0), (41, 0), (42, 0), (43, 0), (44, 0), (45, 0))


@pytest.mark.parametrize("row,most", BANG_ROWS)
def test_the_big_heads_bangs_are_never_toned(row, most):
    """The coordinator, 2026-12-08: the blond and orange bangs that showed as dark chunks on Ebony are hair.  A toned
    pixel richly coloured in both drawings (HAIR_LAST_C) whose hue turns between them (hair_pair's PAIR_HUE: blond or
    orange gone lavender) is hair and never toned."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    y_s, o_s = _art(Image, np, "bigheads00"), _art(Image, np, "bigheads10")
    toned = {}
    for sheet in ("bigheads00", "bigheads10"):
        m_s = _mask(np, A, sheet)
        for c in range(6):
            sl = _cell(np, A, y_s, sheet, row, c)
            y, o = y_s[sl], o_s[sl]
            ly, lo = D.oklab(y[..., :3]), D.oklab(o[..., :3])
            rich = (np.hypot(ly[..., 1], ly[..., 2]) >= D.HAIR_LAST_C) & (np.hypot(lo[..., 1], lo[..., 2]) >= D.HAIR_LAST_C)
            n = int((D.hair_pair(y, o, c < 3) & rich & m_s[sl]).sum())
            if n:
                toned[(sheet, c)] = n
    assert sum(toned.values()) <= most, f"row {row}: hair pixels toned {toned}"


# (sheet, row, columns, the fewest lip pixels found in them, the most): man 32's red hair past his ear (side views) and
# his big head's red glasses frames are no lips (a short run under one rim is left: flagged, NOT_LIPS); woman 7's side-view lips and big row 18's pink lips are
LIP_CELLS = (("male_heads00", 32, (0, 1, 2, 3), 0, 0), ("bigheads00", 32, (0, 1, 2), 0, 3),
             ("female_heads00", 7, (1,), 3, 99), ("bigheads00", 18, (3,), 30, 99))


@pytest.mark.parametrize("sheet,row,cols,fewest,most", LIP_CELLS)
def test_hair_and_glasses_frames_are_never_lips(sheet, row, cols, fewest, most):
    """vf2_skin_art.lip_pixels: red hair drawn down past the ear (LIP_SHARE, LIP_REACH) and red glasses frames (the
    eyes' rules) once came out light pink chunks on the dark tones; real lips stay found."""
    np, Image = _need()
    import vf2_skin_art as A
    art = _art(Image, np, sheet)
    m = _mask(np, A, sheet)
    rs, cs = _cell(np, A, art, sheet, row, 0)
    band, mk = art[rs], m[rs]
    w, cw = art.shape[1], cs.stop - cs.start
    marked = {int(i) for i in np.flatnonzero(mk.reshape(-1) & (band[..., 3].reshape(-1) > 0))}
    found = 0
    for c in cols:
        head = _heads(np, mk, band, w, cw, c)
        found += len(A.lip_pixels(band.tobytes(), w, head, marked)) if head else 0
    assert fewest <= found <= most, f"{sheet} row {row}: {found} lip pixels"


def test_hair_that_turns_lavender_in_the_old_drawing_is_hair():
    """The coordinator, 2026-12-08: blond and orange bangs toned dark on Ebony.  The big heads' old hair is lavender,
    not gray: a pixel whose hue turns between the young and old drawings is hair; the face, the same hue in both, is
    not."""
    np = pytest.importorskip("numpy")
    import skin_masks_from_descriptions as D

    def head(hair_c):
        a = np.zeros((40, 30, 4), np.uint8)
        a[..., 3] = 255
        a[:, :, :3] = hair_c
        a[12:38, 4:26, :3] = (236, 190, 150)
        return a
    h = D.hair_pair(head((240, 210, 80)), head((185, 175, 230)), man=False)    # blond grown old: lavender
    assert h[:12].all() and not h[12:38, 4:26].any()
    h = D.hair_pair(head((240, 210, 80)), head((240, 210, 80)), man=False)
    assert not h.any(), "a colour that keeps its hue is never taken by the pair"


# ===================================================================== the VF chat's four faces (2026-12-08)
# The VF chat accepts #634 only when these faces look right by eye (the fixture family ten_generations_slot4; big head
# row = the person's head, men columns 0-2, women 3-5): (sheet, row, columns)
# what hair_shadow and face_lines still find on the shipped masks, measured, the most allowed: one pass takes the hair's
# shadow, and with it gone the face's middle lightness and the hair's edge move, so the rule run again finds a few more
# pixels (most 1 to 10 a cell); the passes after it (the eye whites, the patcher's own rules) move the skin a little too
SHADOW_LEFT = {"female_heads00": 156, "female_heads10": 159, "male_heads00": 399, "male_heads10": 53, "bigheads00": 194,
               "bigheads10": 98}

LID_LEFT = 1           # lit lid pixels left untoned in a view (measured: one, Jessiana's young view)
SPECKS_MOST = {"Logino": 7, "Jessiana": 1}   # measured on the shipped masks (was 81 and 3 before NO LIGHT SPECKS)

FOUR_FACES = {
    "Crimson": ("bigheads00", 24, (0, 1, 2)),      # Porcelain: mouth, nose and brows vanished
    "Brenina": ("bigheads00", 31, (3, 4, 5)),      # Porcelain: mouth and nose almost vanished
    "Logino": ("bigheads00", 36, (0, 1, 2)),       # Ebony: eye whites darkened (in the mask), features lost
    "Jessiana": ("bigheads00", 10, (3, 4, 5)),     # Ebony: black streaks on the forehead under the bangs
}


def _put_back(np, D, a, m):
    """NO LIGHT SPECKS (the coordinator, 2026-12-08): a toned pixel the hair outline or hair shadow would take that sits
    in the skin (SPECK_BACK or more toned neighbours), or over the eyes' top row away from the eyes and brows (the
    hair's lit tips at the bangs, eye_guard; the coordinator's OK 2026-12-09), and is lighter than SPECK_L is toned on
    purpose."""
    light = m & (D.oklab(a[..., :3])[..., 0] > D.SPECK_L)
    f = D._face_frame(a, m)
    bangs = (f[7] < f[5]) & ~D.eye_guard(f[0]) if f is not None else np.zeros(m.shape, bool)
    return light & ((D._toned_round(m) >= D.SPECK_BACK) | bangs)


@pytest.mark.parametrize("who", sorted(FOUR_FACES))
def test_the_four_faces_have_no_eye_white_and_no_hair_outline_toned(who):
    """Logino's whites (eye_whites: a true white joined to the eye's white within EYE_NEAR px of the iris) and the dark
    outline of a strand over Jessiana's forehead (hair_outline) are never toned, on the young and old drawings."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    sheet0, row, cols = FOUR_FACES[who]
    for sheet in (sheet0, sheet0[:-2] + "10"):
        a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
        for c in cols:
            sl = _cell(np, A, a_s, sheet, row, c)
            a, m = a_s[sl], m_s[sl]
            white = int((D.eye_whites(a, m) & m).sum())
            outline = int((D.hair_outline(a, m) & ~_put_back(np, D, a, m)).sum())
            assert white == 0 and outline == 0, f"{who} {sheet} col {c}: {white} white and {outline} outline toned"


@pytest.mark.parametrize("sheet", ["female_heads00", "female_heads10", "male_heads00", "male_heads10", "bigheads00",
                                   "bigheads10"])
def test_no_hair_shadow_is_toned_and_every_face_line_is(sheet):
    """VV's scalp and crow's-feet passes (VV #965 a9c6207c7): no head cell keeps a toned pixel that hair_shadow finds
    (the hair's shadow over the eyes, which the dark tones took to black) or an untoned one that face_lines finds (a
    wrinkle line beside the eyes, a bright fleck on Ebony)."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
    name = f"{sheet}.png"
    found = {}
    for r in range(A.mask_info()[name]["rows"]):
        for c in range(A.COLUMNS[name]):
            sl = _cell(np, A, a_s, sheet, r, c)
            a, m = a_s[sl], m_s[sl]
            n = int((D.hair_shadow(a, m) & ~_put_back(np, D, a, m)).sum()) + int(D.face_lines(a, m).sum())
            if n:
                found[(r, c)] = n
    assert sum(found.values()) <= SHADOW_LEFT.get(sheet, 0), f"{sheet}: hair shadow or face lines by cell {found}"


def test_the_cream_forehead_inside_her_gray_hair_is_toned():
    """Big head 10 row 25 column 3 (CROWNS): the cream forehead inside her gray hair, over her glasses, kept its light
    art colour on Ebony.  Its pale pixels (scalp_crown's colours, SCALP_ROOM rows over the eyes) are toned as on her
    other two views (about 100 toned, a few rim pixels not; before the crown, 89 of them were untoned)."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    for sheet, row, c in sorted(D.CROWNS):
        a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
        sl = _cell(np, A, a_s, sheet, row, c)
        a, m = a_s[sl], m_s[sl]
        _eyes, L, C, H, _mid, top, _bottom, yy = D._face_frame(a, m)
        pale = ((a[..., 3] == 255) & (yy < top - D.SCALP_ROOM) & (L >= D.SCALP_L) & (C >= D.SCALP_C[0])
                & (C <= D.SCALP_C[1]) & (H >= D.SCALP_HUE[0]) & (H <= D.SCALP_HUE[1]))
        toned, left = int((pale & m).sum()), int((pale & ~m).sum())
        assert toned >= 80 and left <= 8, f"{sheet} row {row} col {c}: {toned} crown pixels toned, {left} not"


@pytest.mark.parametrize("row", [1, 10, 30])
def test_the_lit_lids_under_the_brows_are_toned(row):
    """The coordinator, 2026-12-08: Jessiana's pale yellow-orange arc under her brow (big head row 10) stayed untoned
    and showed as a big light patch on the dark tones.  The brow is the dark stroke; the arc under it is lit skin
    (lid_light), toned in all three views; so are the same warm arcs over the eyes of row 1's woman and Zodiac (30).
    An eye, lash or lip pixel among them (head_features) stays untoned."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, m_s, p_s = _art(Image, np, "bigheads00"), _mask(np, A, "bigheads00"), _art(Image, np, "bigheads10")
    ref_s = np.array(Image.open(Path(WORKBENCH) / "layers" / "bigheads00" / "Skin mask.png").convert("RGBA"))[..., 3] > 0
    found = 0
    for c in (3, 4, 5):
        sl = _cell(np, A, a_s, "bigheads00", row, c)
        a = a_s[sl]
        lid = D.brows(a, p_s[sl], ref_s[sl], lids=True) & (a[..., 3] >= 128)
        lid &= ~np.logical_or.reduce(D.head_features(a, a[..., 3] > 0, ref_s[sl]))
        left = int((lid & ~m_s[sl]).sum())
        found += int(lid.sum())
        assert left <= LID_LEFT, f"big head row {row} col {c}: {int(lid.sum())} lid pixels, {left} untoned"
    assert found >= 30, f"big head row {row}: only {found} lit lid pixels found"

@pytest.mark.parametrize("who", ["Logino", "Jessiana"])
def test_no_light_specks_at_the_bangs_and_brows(who):
    """The coordinator, 2026-12-08 (Logino on Ebony: tan specks along his bangs and round his brows): no untoned
    opaque pixel over the eyes' bottom row that sits in the skin (5 or more of its 8 neighbours toned) is lighter in the
    art than SPECK_L (so a light pixel on the dark tones), unless it is an eye white or a feature (head_features: a
    brow's or lash's lighter rim, untoned on main too)."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    sheet, row, cols = FOUR_FACES[who]
    a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
    ref_s = np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Skin mask.png").convert("RGBA"))[..., 3] > 0
    found = {}
    for c in cols:
        sl = _cell(np, A, a_s, sheet, row, c)
        a, m = a_s[sl], m_s[sl]
        f = D._face_frame(a, m)
        cnt = sum(np.pad(m, 1)[1 + dy:1 + dy + m.shape[0], 1 + dx:1 + dx + m.shape[1]].astype(int)
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
        L = D.oklab(a[..., :3])[..., 0]
        speck = ((a[..., 3] >= 128) & ~m & (f[7] <= f[6]) & (cnt >= 5) & (L > D.SPECK_L) & ~D.eye_whites(a, m)
                 & ~np.logical_or.reduce(D.head_features(a, a[..., 3] > 0, ref_s[sl])))
        if speck.any():
            found[c] = int(speck.sum())
    assert sum(found.values()) <= SPECKS_MOST[who], f"{who}: light specks by column {found}"


def test_logino_keeps_his_whole_eye_whites():
    """Logino (big head row 36): the lower half of his whites, past the iris's reach, was toned (his eyes went dark on
    Ebony).  Every near-white, hueless pixel of his front view's eyes is untoned."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, m_s = _art(Image, np, "bigheads00"), _mask(np, A, "bigheads00")
    sl = _cell(np, A, a_s, "bigheads00", 36, 0)
    a, m = a_s[sl], m_s[sl]
    lab = D.oklab(a[..., :3])
    white = (a[..., 3] >= 128) & (lab[..., 0] >= D.EYE_WHITE_MIN_L) & (np.hypot(lab[..., 1], lab[..., 2]) < 0.02)
    assert not (white[45:60, 38:70] & m[45:60, 38:70]).any(), "a white of Logino's eyes is toned"


@pytest.mark.parametrize("sheet", ["female_heads00", "female_heads10", "male_heads00", "male_heads10", "bigheads00",
                                   "bigheads10"])
def test_no_head_has_an_eye_white_toned(sheet):
    """The coordinator, 2026-12-08: sweep every VF2 head for eye-white pixels still in the mask (light, low-chroma
    pixels inside the eye outline): eye_whites finds none toned on any cell."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
    name = f"{sheet}.png"
    found = {}
    for r in range(A.mask_info()[name]["rows"]):
        for c in range(A.COLUMNS[name]):
            sl = _cell(np, A, a_s, sheet, r, c)
            n = int((D.eye_whites(a_s[sl], m_s[sl]) & m_s[sl]).sum())
            if n:
                found[(r, c)] = n
    assert not found, f"{sheet}: eye-white pixels toned {found}"


# (sheet, row, column, the most toned) of colourful things off the skin's hue that the two drawings share and BLEND or
# SPECKS once toned: a hair clip's leaf, green irises, an earring's eye ring.  What is left was toned on main already
# (flagged): two pinkish pixels by the leaf, and seven green pixels of the earring by the jaw.
OFF_HUE_CELLS = (("bigheads10", 16, 5, 2), ("female_heads10", 42, 11, 0), ("bigheads00", 37, 5, 7))


@pytest.mark.parametrize("sheet,row,col,most", OFF_HUE_CELLS)
def test_a_colourful_thing_off_the_skins_hue_is_never_a_blend(sheet, row, col, most):
    """The coordinator, 2026-12-08: a hair clip's green leaf, green irises and an earring were toned as hairline blends
    or forehead specks.  A colourful pixel off the skin's hue is a blend only with hair the other drawing changes."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
    sl = _cell(np, A, a_s, sheet, row, col)
    a, m = a_s[sl], m_s[sl]
    lab = D.oklab(a[..., :3])
    solid = m & (a[..., 3] >= 128)
    hue0 = D.skin_stats(lab, solid)[0]
    near = np.minimum(np.abs(D.hue_off(lab, hue0)), np.abs(D.hue_off(lab, D.lit_hue(lab, solid))))
    off = m & (np.hypot(lab[..., 1], lab[..., 2]) >= D.GROW_MIN_C) & (near > D.OFF_HUE)
    assert int(off.sum()) <= most, f"{sheet} row {row} col {col}: {int(off.sum())} off-hue pixels toned"


# Mouths whose lips once came out a speckle of dark and light steps (row 42's woman, Jessiana)
MOUTH_CELLS = (("bigheads00", 42, (3, 4, 5)), ("bigheads00", 10, (3, 4, 5)))


@pytest.mark.parametrize("sheet,row,cols", MOUTH_CELLS)
@pytest.mark.parametrize("tone", (1, 7, 9, 10))
def test_a_mouth_is_one_step_not_a_speckle(sheet, row, cols, tone):
    """The Virtual Villagers patcher's lip_piece (2026-12-08): each piece of lips takes one lightness step, every pixel
    keeping its own offset from the piece's middle on the art (up to 8-bit rounding and sRGB's room), never a speckle;
    and a head has one mouth (LIP_NEAR)."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    art, toned, mask, cw = _toned_row(np, A, _art(Image, np, sheet), sheet, row, tone)
    w = art.shape[1]
    marked = {int(i) for i in np.nonzero(mask.reshape(-1) & (art[..., 3].reshape(-1) > 0))[0]}
    la, lt = D.oklab(art[..., :3])[..., 0].reshape(-1), D.oklab(toned[..., :3])[..., 0].reshape(-1)
    checked = 0
    for c in cols:
        head = _heads(np, mask, art, w, cw, c)
        mouth = A.lip_pixels(art.tobytes(), w, head, marked) if head else []
        assert len(A._groups(set(mouth), w, A.LIP_NEAR)) <= 1, f"{sheet} row {row} col {c}: more than one mouth"
        for piece in A._pieces(set(mouth), w):
            if len(piece) < 3:
                continue
            shift = np.array([lt[i] - la[i] for i in sorted(piece)])
            assert np.ptp(shift) <= 0.06, f"{sheet} row {row} col {c} tone {tone}: steps spread {np.ptp(shift):.3f}"
            checked += 1
    assert checked, "no mouths found"

# (sheet, row, columns): the women with light hair whose forehead shows between their bang strands (the VF chat and
# the coordinator, 2026-12-09), the gray-haired man beside the first, and the old mohawk man's scalp
FOREHEAD_GAP_CELLS = (("bigheads10", 37, (0, 1, 2, 3, 4, 5)), ("bigheads10", 42, (3, 4, 5)),
                      ("bigheads10", 45, (3, 4, 5)), ("bigheads10", 47, (3, 4, 5)),
                      ("male_heads10", 48, tuple(range(12))))


@pytest.mark.parametrize("sheet,row,cols", FOREHEAD_GAP_CELLS)
def test_the_forehead_between_the_bangs_is_toned_and_the_brow_arcs_are_not(sheet, row, cols):
    """The coordinator and the VF chat, 2026-12-09: peach forehead between the bang strands and under the bang edge
    stayed untoned and showed as peach patches on Ebony.  Every pixel forehead_gaps finds (the forehead's own colour,
    lit highlights included, even where the other drawing differs) is toned in the shipped mask, and no brow arc pixel
    (brow_arcs: the thin drawn line over each eye, found against the workbench's hand-drawn mask) is."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, m_s = _art(Image, np, sheet), _mask(np, A, sheet)
    p_s = _art(Image, np, sheet[:-2] + ("10" if sheet.endswith("00") else "00"))
    ref_s = np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Skin mask.png").convert("RGBA"))[..., 3] > 0
    left, arcs = {}, {}
    for c in cols:
        sl = _cell(np, A, a_s, sheet, row, c)
        a, m = a_s[sl], m_s[sl] & (a_s[sl][..., 3] > 0)
        young, old = (a, p_s[sl]) if sheet.endswith("00") else (p_s[sl], a)
        man = sheet.startswith("male") or (sheet.startswith("bigheads") and c < 3)
        # hair that greys or turns between the drawings is never forehead (hair_pair; skin_mask_rules leaves it)
        gaps = D.forehead_gaps(a, p_s[sl], m, ref_s[sl]) & ~D.hair_pair(young, old, man)
        if gaps.any():
            left[c] = int(gaps.sum())
        f = D._face_frame(a, m)
        if f is not None:
            # the arcs as the workbench's hand-drawn mask leaves them (outside it), none toned since
            n = int((D.brow_arcs(a, f[0], ref_s[sl] & (a[..., 3] > 0)) & m).sum())
            if n:
                arcs[c] = n
    assert sum(left.values()) <= FOREHEAD_LEFT, f"{sheet} row {row}: forehead pixels left untoned {left}"
    assert not arcs, f"{sheet} row {row}: brow arc pixels toned {arcs}"

def test_zodiacs_headband_is_never_forehead():
    """Big head 0 row 30's Zodiac wears a silver headband over her bangs, the same in both drawings: a gray piece cut
    off from the skin is no forehead (forehead_gaps keeps only the skin's hue there), so nothing over her bangs is
    toned in any of her three views."""
    np, Image = _need()
    import vf2_skin_art as A
    a_s, m_s = _art(Image, np, "bigheads00"), _mask(np, A, "bigheads00")
    toned = {c: int(m_s[_cell(np, A, a_s, "bigheads00", 30, c)][:26].sum()) for c in (3, 4, 5)}
    assert not any(toned.values()), f"toned pixels at her headband by column {toned}"
