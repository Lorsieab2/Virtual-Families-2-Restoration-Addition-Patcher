"""The owner, 2026-12-10: "fix the light pixels on the foreheads. the eye whites are already correct so the rest of the
light pixels are skin".

skin_masks_from_descriptions.forehead_light finds them (from the anatomy: over the eyes, away from each eye's whole
area, a small light piece touching the face's own skin that is not hair, a brow, a headband or an eye white), and
skin_mask_rules.apply_rules tones them last of all.  So on the shipped masks it finds nothing left, on any head cell
but the ones looked at by eye and listed (LIGHT_NOT_SKIN: a glasses frame).  The rule runs on the mask the description
rules make, before the faint outline (254 in the shipped mask, vf2_skin_masks_from_workbench.outline_skin) is added, so
it is checked on that mask: every pixel but 0 and the outline.

Needs the game art, taken from the Skin Tones workbench (VF2_SKIN_WORKBENCH: its "VF2" folder, read only); skipped
without it.  The drawn-head tests need no art.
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
HEADS = ("female_heads00", "female_heads10", "male_heads00", "male_heads10", "bigheads00", "bigheads10")
# (sheet, row, column, the light dots the rule toned: (row, column) in the cell): looked at by eye on Ebony, before
# and after: the white rim along the purple bangs' edge (bigheads00 row 5), the cream tips between the blue bangs
# (row 7), single dots at the hairline (rows 0 and 19, the small heads) and the mohawk man's scalp beside his crest
# (bigheads10 row 48)
PINNED = (("bigheads00", 5, 5, ((30, 50), (31, 50), (31, 51), (32, 50), (33, 50), (34, 49), (35, 49), (37, 48))),
          ("bigheads00", 7, 3, ((37, 58), (38, 59), (40, 54))),
          ("bigheads00", 0, 2, ((37, 45), (37, 46))),
          ("bigheads00", 19, 3, ((22, 54),)),
          ("bigheads10", 48, 1, ((33, 49), (33, 51))),
          ("female_heads00", 5, 6, ((17, 28), (18, 27), (19, 27))),
          ("male_heads00", 44, 5, ((18, 27), (18, 28), (19, 29), (20, 30))))


def _need():
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    return pytest.importorskip("numpy"), pytest.importorskip("PIL.Image")


def _art(Image, np, sheet):
    return np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Game art (locked).png").convert("RGBA"))


def _mask(np, A, sheet, outline=False):
    """The shipped mask as booleans: the description rules' skin, or with `outline` every toned pixel."""
    w, h, weights = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
    v = np.frombuffer(weights, np.uint8).reshape(h, w)
    return (v > 0) if outline else (v > 0) & (v != A.MASK_OUTLINE)


def _cell(A, a, sheet, row, col):
    name = f"{sheet}.png"
    ch, cw = a.shape[0] // A.mask_info()[name]["rows"], a.shape[1] // A.COLUMNS[name]
    return slice(row * ch, (row + 1) * ch), slice(col * cw, (col + 1) * cw)


def _pair(sheet):
    return sheet[:-2] + ("10" if sheet.endswith("00") else "00")


def _man(sheet, col):
    return sheet.startswith("male") or (sheet.startswith("bigheads") and col < 3)


@pytest.mark.parametrize("sheet", HEADS)
def test_no_light_forehead_pixel_is_left_untoned(sheet):
    """Every head cell: forehead_light finds no light, untoned forehead pixel left outside the eye whites (sure or
    listed as unsure, it is reported here only when sure), except the cells looked at by eye (LIGHT_NOT_SKIN); and no
    eye white is toned (eye_whites on the final mask)."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, p_s, m_s = _art(Image, np, sheet), _art(Image, np, _pair(sheet)), _mask(np, A, sheet)
    t_s = _mask(np, A, sheet, outline=True)
    name = f"{sheet}.png"
    left, whites = {}, {}
    for r in range(A.mask_info()[name]["rows"]):
        for c in range(A.COLUMNS[name]):
            sl = _cell(A, a_s, sheet, r, c)
            a, m = a_s[sl], m_s[sl] & (a_s[sl][..., 3] > 0)
            if (sheet, r, c) not in D.LIGHT_NOT_SKIN:
                sure, _unsure = D.forehead_light(a, p_s[sl], m, _man(sheet, c), sheet.endswith("00"))
                if sure.any():
                    left[(r, c)] = int(sure.sum())
            t = t_s[sl] & (a_s[sl][..., 3] > 0)
            w = int((D.eye_whites(a, t) & t).sum())
            if w:
                whites[(r, c)] = w
    assert not left, f"{sheet}: light forehead pixels left untoned by cell {left}"
    assert not whites, f"{sheet}: eye-white pixels toned by cell {whites}"


@pytest.mark.parametrize("sheet,row,col,pixels", PINNED)
def test_the_pinned_light_dots_are_toned(sheet, row, col, pixels):
    """The pinned cells, looked at by eye on Ebony: each light dot (cell row, cell column) the rule toned is toned,
    light (LIGHT_L) and over the eyes; and the rule finds each one again once it is untoned."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    a_s, p_s, m_s = _art(Image, np, sheet), _art(Image, np, _pair(sheet)), _mask(np, A, sheet)
    sl = _cell(A, a_s, sheet, row, col)
    a, m = a_s[sl], m_s[sl] & (a_s[sl][..., 3] > 0)
    f = D._face_frame(a, m)
    assert f is not None
    _eyes, L, _C, _H, _mid, top, _bottom, _yy = f
    off = np.zeros(m.shape, bool)
    for y, x in pixels:
        assert m[y, x], f"{sheet} row {row} col {col}: ({y}, {x}) is not toned"
        assert L[y, x] >= D.LIGHT_L and y < top - D.LIGHT_EYE_ROWS
        off[y, x] = True
    sure, _unsure = D.forehead_light(a, p_s[sl], m & ~off, _man(sheet, col), sheet.endswith("00"))
    assert (sure & off).sum() == off.sum(), f"{sheet} row {row} col {col}: not every pinned dot is found again"


def test_the_glasses_frames_looked_at_by_eye_stay_untoned():
    """LIGHT_NOT_SKIN: the two cells whose only light pixel is a glasses frame keep it untoned."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    import vf2_skin_art as A
    for (sheet, r, c), _what in D.LIGHT_NOT_SKIN.items():
        a_s, p_s, m_s = _art(Image, np, sheet), _art(Image, np, _pair(sheet)), _mask(np, A, sheet)
        sl = _cell(A, a_s, sheet, r, c)
        a, m = a_s[sl], m_s[sl] & (a_s[sl][..., 3] > 0)
        sure, _unsure = D.forehead_light(a, p_s[sl], m, _man(sheet, c), sheet.endswith("00"))
        assert sure.any(), f"{sheet} row {r} col {c}: the listed pixel is no longer found (update LIGHT_NOT_SKIN)"


def _head(np, dot=None, hair=(60, 40, 30), old_hair=None):
    """A drawn head (40 x 30): dark hair, a face from row 6 down, one eye (white, blue iris, dark pupil) at rows 20-25;
    `dot` (row, column, colour): one pixel of the forehead left as drawn.  (young, old, skin)."""
    def draw(hair_c):
        a = np.zeros((40, 30, 4), np.uint8)
        a[..., 3] = 255
        a[..., :3] = hair_c
        a[6:38, 3:27, :3] = (236, 190, 150)
        a[20:26, 8:18, :3] = (250, 250, 250)
        a[21:25, 11:15, :3] = (70, 130, 230)
        a[22:24, 12:14, :3] = (20, 20, 30)
        if dot:
            a[dot[0], dot[1], :3] = dot[2]
        return a
    skin = np.zeros((40, 30), bool)
    skin[6:38, 3:27] = True
    skin[20:26, 8:18] = False
    if dot:
        skin[dot[0], dot[1]] = False
    return draw(hair), draw(old_hair or hair), skin


def test_a_cream_dot_on_the_forehead_is_skin_and_the_eye_white_is_not():
    np = pytest.importorskip("numpy")
    import skin_masks_from_descriptions as D
    young, old, skin = _head(np, (10, 14, (252, 248, 236)))
    sure, unsure = D.forehead_light(young, old, skin, True, True)
    assert sure[10, 14] and not unsure.any(), "a cream dot in the forehead is skin"
    assert not sure[20:26, 8:18].any(), "the eye white stays as it is"
    assert int(sure.sum()) == 1


def test_the_audits_record_a_light_forehead_pixel_as_the_owners_never_as_an_odd_hue():
    """skin_gate_audit: a pale lilac pixel toned on the forehead is the owner's forehead light (fh_light), not c_odd;
    a blue bead toned on the cheek still is c_odd."""
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    import skin_gate_audit as GA
    young, _old, skin = _head(np, (10, 14, (226, 214, 252)))
    young[30, 20, :3] = (40, 90, 230)
    skin[10, 14] = True
    cell = np.zeros((56, 56, 4), np.uint8)
    cell[8:48, 13:43] = young
    values = np.zeros((56, 56), np.uint8)
    values[8:48, 13:43] = np.where(skin, 255, 0)
    spec = {"stem": "drawn", "kind": "heads", "cell": (56, 56), "big": False}
    (c,), _d_part, _flag = GA.audit_sheet(spec, cell, values)
    assert c["fh_light"] == 1 and c["c_odd"] >= 1 and c["b_eye"] == 0


def test_a_white_dot_on_the_hairline_edge_is_skin_but_gray_hair_and_a_dark_dot_are_not():
    np = pytest.importorskip("numpy")
    import skin_masks_from_descriptions as D
    young, old, skin = _head(np, (6, 14, (245, 243, 238)))
    sure, _ = D.forehead_light(young, old, skin, True, True)
    assert sure[6, 14], "a white dot at the hairline, the same in both drawings, is skin"
    young, old, skin = _head(np, (10, 14, (90, 60, 40)))
    assert not D.forehead_light(young, old, skin, True, True)[0].any(), "a dark dot (a mole, a brow) is not light"
    # gray hair over the forehead in the old drawing that is dark in the young one: hair, never skin
    young, old, skin = _head(np, hair=(60, 40, 30), old_hair=(200, 200, 200))
    skin[6:8] = False
    old[6:8, 3:27, :3] = (200, 200, 200)
    young[6:8, 3:27, :3] = (60, 40, 30)
    sure, _ = D.forehead_light(old, young, skin, True, False)
    assert not sure.any(), "gray hair over the forehead stays hair"
