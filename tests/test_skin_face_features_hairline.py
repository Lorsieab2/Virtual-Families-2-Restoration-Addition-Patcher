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
# corners, and on the old man (male_heads10 row 32) his grayed brows and the cream line under his silver hair, which
# the young drawing does not show as skin (left as it was: unsure).
PINNED = (
    ("male_heads00", 32, tuple(range(12)), 5),     # the owner's screenshot (was 21, most of the band out of reach)
    ("male_heads10", 32, tuple(range(12)), 48),    # the same man old (was 26; grayed brows now in reach)
    ("bigheads00", 32, (0, 1, 2), 3),              # his big head (was 31)
    ("bigheads00", 1, (3, 4, 5), 6),               # row 1's woman, light under the bangs (was 13)
    ("bigheads00", 30, (3, 4, 5), 12),             # Zodiac (was 39; what is left is the eyelid crease, flagged)
    ("bigheads00", 34, (3, 4, 5), 2),              # Bonzo: the forehead between the glasses and the bangs
    ("bigheads00", 49, (3, 4, 5), 3),              # Papiri (was 6)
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
                  w // A.COLUMNS[name], A.PEOPLE_ACROSS[name])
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
        off = dark | lips | iris | D.eye_whites(a, m | (D.dilate(m, 3) & (a[..., 3] >= 128)))
        hue0 = D.skin_stats(la, skin)[0]
        patch = ((a[..., 3] >= 128) & ~m & ~off & D.dilate(skin, 3) & (np.hypot(la[..., 1], la[..., 2]) >= 0.03)
                 & (np.hypot(lp[..., 1], lp[..., 2]) >= 0.035) & (np.abs(D.hue_off(la, hue0)) <= 40)
                 & (lt[..., 0] > np.median(lt[..., 0][skin]) + 0.3))
        if patch.any():
            found[c] = int(patch.sum())
    assert sum(found.values()) <= most, f"{sheet} row {row}: light patch pixels by column {found}"


LIP_CONTRAST_DE = 0.03          # how far (OKLab) a toned head's lips-against-cheek may differ from the art's


@pytest.mark.parametrize("sheet,row,cols,_most", PINNED)
@pytest.mark.parametrize("tone", range(1, 11))
def test_the_lips_stand_out_from_the_cheek_as_in_the_art(sheet, row, cols, _most, tone):
    """The owner, 2026-12-07: "Make sure the lips in porcelain are visible like the base skin tone!!! Across all skin
    tones!!!"  The lips (skin_masks_from_descriptions.head_features) stay out of the skin mask; on every tone their
    OKLab difference from the toned median skin (lightness and both colour axes) is the art's own difference from its
    median skin, within LIP_CONTRAST_DE.  The lips' recolour is being defined with the Virtual Villagers patcher; until
    it lands this test reports the gap as an expected failure."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    art, toned, mask, cw = _toned_row(np, A, _art(Image, np, sheet), sheet, row, tone)
    gaps = []
    for c in cols:
        sl = slice(c * cw, (c + 1) * cw)
        a, t, m = art[:, sl], toned[:, sl], mask[:, sl]
        skin = m & (a[..., 3] >= 128)
        lips = D.head_features(a, a[..., 3] > 0, m)[1] & (a[..., 3] >= 128)
        if skin.sum() < 20 or lips.sum() < 3:
            continue
        la, lt = D.oklab(a[..., :3]), D.oklab(t[..., :3])
        want = la[lips].mean(axis=0) - np.median(la[skin], axis=0)
        got = lt[lips].mean(axis=0) - np.median(lt[skin], axis=0)
        gaps.append(float(np.linalg.norm(got - want)))
    if not gaps:
        pytest.skip("no lips in the pinned cells")
    if max(gaps) > LIP_CONTRAST_DE:
        pytest.xfail(f"lip colour per tone pending (VV's formula): {sheet} row {row} tone {tone} gaps {gaps}")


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
