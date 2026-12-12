"""The owner, 2026-12-10: "fix this guy's eyes. the right one should be like the left. same for all heads", then "i
mean the right eye is not a neat circle like the left one. and the smeared eye too."  (VF too: "Yes, VF too".)

runtime/tools/skin_eyes_reviewed_2026_12_10.json lists, per head cell looked at by eye, the stock eye-white pixels
put back (untoned: inside the shape of the other eye, mirrored) and the light smear pixels beside an eye toned as
skin.  skin_mask_rules.apply_rules applies it last, so a regeneration keeps it; the audits record the toned ones as
the owner's.  The art tests need the Skin Tones workbench (VF2_SKIN_WORKBENCH, read only) and skip without it.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "src"))

WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")
LIST = ROOT / "runtime" / "tools" / "skin_eyes_reviewed_2026_12_10.json"
# per sheet: (cells, toned, untoned), as reviewed
COUNTS = {"female_heads00": (12, 0, 77), "female_heads10": (6, 0, 45), "male_heads00": (34, 0, 257),
          "male_heads10": (33, 0, 221), "bigheads00": (23, 7, 586), "bigheads10": (20, 5, 514)}
# cells whose two eyes now match (the right eye's toned whites put back, a man looking ahead; a big head's rings)
PINNED = (("male_heads00", 7, 5), ("male_heads00", 13, 5), ("bigheads00", 13, 1), ("bigheads10", 43, 1))


def _list():
    return json.loads(LIST.read_text(encoding="utf-8"))


def test_the_list_quotes_the_owner_and_holds_the_reviewed_counts():
    d = _list()
    assert "fix this guy's eyes" in d["owner"] and "neat circle" in d["owner"]
    seen = {}
    for key, v in d["cells"].items():
        sheet, _r, _c = key.split()
        tone, untone = set(v["tone"].split()), set(v["untone"].split())
        assert not tone & untone, key
        n = seen.setdefault(sheet, [0, 0, 0])
        n[0] += 1
        n[1] += len(tone)
        n[2] += len(untone)
    assert {k: tuple(v) for k, v in seen.items()} == COUNTS


def test_the_generator_loads_every_cell_at_the_cells_size():
    pytest.importorskip("numpy")
    import skin_masks_from_descriptions as D
    assert len(D.EYES_REVIEWED) == sum(v[0] for v in COUNTS.values())
    for (sheet, _r, _c), (tone, untone) in D.EYES_REVIEWED.items():
        assert tone.shape == untone.shape == D.HEAD_CELLS[sheet]


def _need():
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    return pytest.importorskip("numpy"), pytest.importorskip("PIL.Image")


def _sheet(np, Image, sheet):
    import vf2_skin_art as A
    art = np.array(Image.open(Path(WORKBENCH) / "layers" / sheet / "Game art (locked).png").convert("RGBA"))
    w, h, weights = A.read_mask((ROOT / "patcher_assets" / "skin_masks" / f"{sheet}.png").read_bytes())
    return art, np.frombuffer(weights, np.uint8).reshape(h, w) > 0


@pytest.mark.parametrize("sheet", sorted(COUNTS))
def test_the_shipped_masks_follow_the_list_and_never_untone_skin(sheet):
    """Each listed eye-white pixel is untoned and is the stock gray-white (light, nearly hueless); each listed smear
    pixel is toned, light and neither dark nor an iris color."""
    np, Image = _need()
    import skin_masks_from_descriptions as D
    art, mask = _sheet(np, Image, sheet)
    lab = D.oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    h, w = D.HEAD_CELLS[sheet]
    for (s, r, c), (tone, untone) in D.EYES_REVIEWED.items():
        if s != sheet:
            continue
        sl = slice(r * h, (r + 1) * h), slice(c * w, (c + 1) * w)
        assert not mask[sl][untone].any(), f"{sheet} r{r} c{c}: a put-back eye white is toned"
        assert mask[sl][tone].all(), f"{sheet} r{r} c{c}: a smear pixel is untoned"
        assert (L[sl][untone] >= 0.72).all() and (C[sl][untone] < 0.045).all()
        assert (L[sl][tone] >= 0.6).all()


def _mirror(np, D, art, skin):
    """How alike the two eyes' untoned stock whites are: the best overlap (intersection over union) of the whites
    with themselves mirrored about a vertical line, over every line through the cell."""
    lab = D.oklab(art[..., :3])
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    e = (art[..., 3] >= 128) & (L >= 0.72) & (C < 0.045) & ~skin
    w = e.shape[1]
    best = 0.0
    for twice in range(w // 2, 3 * w // 2):          # the line at twice / 2
        xs = twice - np.arange(w)
        ok = (xs >= 0) & (xs < w)
        m = np.zeros_like(e)
        m[:, ok] = e[:, xs[ok]]
        union = (e | m).sum()
        if union:
            best = max(best, float((e & m).sum()) / union)
    return best


@pytest.mark.parametrize("sheet,row,col", PINNED)
def test_the_pinned_faces_eyes_match_better_than_before(sheet, row, col):
    np, Image = _need()
    import skin_masks_from_descriptions as D
    art, mask = _sheet(np, Image, sheet)
    h, w = D.HEAD_CELLS[sheet]
    sl = slice(row * h, (row + 1) * h), slice(col * w, (col + 1) * w)
    tone, untone = D.EYES_REVIEWED[(sheet, row, col)]
    after = mask[sl] & (art[sl][..., 3] > 0)
    before = (after | untone) & ~tone
    now, was = _mirror(np, D, art[sl], after), _mirror(np, D, art[sl], before)
    assert now > was + 0.025, f"{sheet} r{row} c{col}: the eyes match {was:.2f} before, {now:.2f} now"


def test_the_gate_audit_records_a_listed_smear_as_the_owners(monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    import skin_gate_audit as GA
    import skin_masks_from_descriptions as D
    cell = np.zeros((56, 56, 4), np.uint8)
    yy, xx = np.mgrid[0:56, 0:56]
    face = ((yy - 28) / 22.0) ** 2 + ((xx - 28) / 18.0) ** 2 <= 1
    cell[face] = (236, 190, 150, 255)
    for x0 in (17, 32):
        cell[24:28, x0:x0 + 6, :3] = (250, 250, 250)
        cell[25:27, x0 + 2:x0 + 4, :3] = (20, 20, 30)
    values = np.where(face, 255, 0).astype(np.uint8)
    values[24:28, 17:39] = 0
    values[25, 32] = 255                         # a white beside the right pupil, toned
    spec = {"stem": "drawn", "kind": "heads", "cell": (56, 56), "big": False}
    (c,), _d, _f = GA.audit_sheet(spec, cell, values)
    flagged = c["b_eye"] + c["c_odd"]
    tone = np.zeros((56, 56), bool)
    tone[25, 32] = True
    monkeypatch.setitem(D.EYES_REVIEWED, ("drawn", 0, 0), (tone, np.zeros((56, 56), bool)))
    (c2,), _d, _f = GA.audit_sheet(spec, cell, values)
    assert c2["eyes_owner"] == flagged - (c2["b_eye"] + c2["c_odd"])
    if flagged:
        assert c2["eyes_owner"] >= 1
