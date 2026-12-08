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
# his silver hair (hair-gray, so untoned: the coordinator, 2026-12-08; both pinned below).
PINNED = (
    ("male_heads00", 32, tuple(range(12)), 5),     # the owner's screenshot (was 21, most of the band out of reach)
    ("male_heads10", 32, tuple(range(12)), 48),    # the same man old (was 26; grayed brows now in reach)
    ("bigheads00", 32, (0, 1, 2), 3),              # his big head (was 31)
    # row 1's woman, light under the bangs (was 13; then 6; 11 since the brows are never skin, 2026-12-08: the pale
    # rims of her orange brow arcs, 1 px off the arc, plus single eye- and mouth-corner pixels)
    ("bigheads00", 1, (3, 4, 5), 11),
    # Zodiac (was 39; then 12; 17 since the brows are never skin: her brows' pale rims, plus single eye- and
    # mouth-corner pixels; her eyelid crease stays toned, test_zodiacs_eyelid_crease_is_toned...)
    ("bigheads00", 30, (3, 4, 5), 17),
    ("bigheads00", 34, (3, 4, 5), 2),              # Bonzo: the forehead between the glasses and the bangs
    ("bigheads00", 49, (3, 4, 5), 4),              # Papiri (was 6; then 3; 4 since a jump never crosses hair: one pixel)
    ("female_heads00", 7, tuple(range(12)), 6),    # the owner's earlier eye-ring head (was 7)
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
        off = (dark | lips | iris | D.eye_whites(a, m | (D.dilate(m, 3) & (a[..., 3] >= 128)))
               | D.brows(a, p, m))
        hue0 = D.skin_stats(la, skin)[0]
        patch = ((a[..., 3] >= 128) & ~m & ~off & D.dilate(skin, 3) & (np.hypot(la[..., 1], la[..., 2]) >= 0.03)
                 & (np.hypot(lp[..., 1], lp[..., 2]) >= 0.035) & (np.abs(D.hue_off(la, hue0)) <= 40)
                 & (lt[..., 0] > np.median(lt[..., 0][skin]) + 0.3))
        if patch.any():
            found[c] = int(patch.sum())
    assert sum(found.values()) <= most, f"{sheet} row {row}: light patch pixels by column {found}"


LIP_SLACK = 0.005               # the lips' mean: lip_colour's tolerance (1e-3) and its steps of lightness and 8-bit sRGB
LIP_SHORT = 0.02                # a lip pixel sRGB cannot carry that far gets within this of it (the farthest it can)
# Heads whose "lips" are no lips and sRGB cannot carry: man 32's big head (col 0), one lone dark-red pixel under his red
# glasses' rim, low on the face, so LIP_REACH keeps it (flagged; a lone pixel can be real lips on the small side views)
NOT_LIPS = {("bigheads00", 32, 0)}


@pytest.mark.parametrize("sheet,row,cols,_most", PINNED)
@pytest.mark.parametrize("tone", range(1, 11))
def test_the_lips_stand_out_from_the_cheek_as_in_the_art(sheet, row, cols, _most, tone):
    """The owner, 2026-12-07: "Make sure the lips in porcelain are visible like the base skin tone!!! Across all skin
    tones!!!"  (the Virtual Villagers patcher's lip_colour).  The lips (vf2_skin_art.lip_pixels) stay out of the skin
    mask; on every tone each lip pixel keeps its hue and stands off the toned cheek round the lips (the median OKLab of
    the mask within 2 px) at least as far (OKLab distance) as on the art: every pixel within LIP_SHORT (where sRGB
    cannot carry the lip's colour that far, lip_colour takes the farthest step it has) and the lips' mean within
    LIP_SLACK."""
    np, Image = _need()
    import vf2_skin_art as A
    art, toned, mask, cw = _toned_row(np, A, _art(Image, np, sheet), sheet, row, tone)
    h, w = art.shape[:2]
    data = art.tobytes()
    marked = {int(i) for i in np.nonzero(mask.reshape(-1) & (art[..., 3].reshape(-1) > 0))[0]}
    checked = 0
    for c in cols:
        mouth = A.lip_pixels(data, w, h, c * cw, (c + 1) * cw, marked)
        if not mouth or (sheet, row, c) in NOT_LIPS:
            continue
        ring = sorted({y * w + x for i in mouth for dy in range(-2, 3) for dx in range(-2, 3)
                       for y, x in [(i // w + dy, i % w + dx)] if 0 <= y < h and c * cw <= x < (c + 1) * cw
                       and y * w + x in marked})
        flat_a, flat_t = art.reshape(-1, 4), toned.reshape(-1, 4)
        cheek = np.median([A.oklab(*map(int, flat_a[j, :3])) for j in ring], axis=0)
        cheek_t = np.median([A.oklab(*map(int, flat_t[j, :3])) for j in ring], axis=0)
        want = np.array([np.linalg.norm(np.array(A.oklab(*map(int, flat_a[i, :3]))) - cheek) for i in mouth])
        got = np.array([np.linalg.norm(np.array(A.oklab(*map(int, flat_t[i, :3]))) - cheek_t) for i in mouth])
        assert (got >= want - LIP_SHORT).all(), f"{sheet} row {row} col {c} tone {tone}: {(want - got).max():.3f} short"
        assert got.mean() >= want.mean() - LIP_SLACK, \
            f"{sheet} row {row} col {c} tone {tone}: mean {got.mean():.3f} under the art's {want.mean():.3f}"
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


# (sheet, row, columns, the fewest brow pixels the rule finds in the row, the most of them toned): the big heads' orange
# brow arcs (row 1's woman, Zodiac) and the old man's grayed brows (male head 32 old)
BROW_CELLS = (("bigheads00", 1, (3, 4, 5), 100, 2), ("bigheads00", 30, (3, 4, 5), 100, 6),
              ("male_heads10", 32, tuple(range(12)), 100, 3))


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
# his big head's red glasses frames are no lips (one lone dark-red pixel under the frame's rim, a piece of its own low on\n# the face, is left: flagged); woman 7's side-view lips and big row 18's pink lips are
LIP_CELLS = (("male_heads00", 32, (0, 1, 2, 3), 0, 0), ("bigheads00", 32, (0, 1, 2), 0, 1),
             ("female_heads00", 7, (1,), 3, 99), ("bigheads00", 18, (3,), 30, 99))


@pytest.mark.parametrize("sheet,row,cols,fewest,most", LIP_CELLS)
def test_hair_and_glasses_frames_are_never_lips(sheet, row, cols, fewest, most):
    """vf2_skin_art.LIP_REACH: red hair drawn down past the ear and red glasses frames pass the Virtual Villagers
    patcher's lip tests, and the lip colour made them light pink chunks on the dark tones; real lips stay found."""
    np, Image = _need()
    import vf2_skin_art as A
    art = _art(Image, np, sheet)
    m = _mask(np, A, sheet)
    rs, cs = _cell(np, A, art, sheet, row, 0)
    band, mk = art[rs], m[rs]
    w, cw = art.shape[1], cs.stop - cs.start
    flat = np.flatnonzero(mk.reshape(-1))
    found = 0
    for c in cols:
        marked = set(int(i) for i in flat[(flat % w >= c * cw) & (flat % w < (c + 1) * cw)])
        found += len(A.lip_pixels(band.tobytes(), w, band.shape[0], c * cw, (c + 1) * cw, marked))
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
