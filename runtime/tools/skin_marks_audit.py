"""Count what is still wrong in the skin marks of every head and body sheet.

Ported from the Virtual Villagers patcher's scripts/skin_marks_audit.py (VF1 and VF2, the same file in both
patchers): the rules and numbers are VV's, run on every Virtual Families sheet the patcher tones (skin_vf_marks).
VF2's Holiday outfits are counted too when their art is found (skin_vf_marks.holiday_available).

The owner, 2026-12-05: "Check all the heads and bodies for the release."  Per game and sheet, one frame at a time:

- part shares: marked pixels where a tone layer has less alpha than the sprite (the game's own light skin shows
  through in a dark tone);
- light left out: an unmarked pixel, not dark and not an odd hue (blue, green, purple), at least as light as the
  row's middle skin, with 6 or more of its 8 neighbors marked (a light speck inside the skin);
- eye whites toned (heads): a marked near-white pixel (L >= 0.80, chroma < 0.05) touching a pupil (a small dark
  patch) or an iris (a colored pixel of a blue, green or purple hue);
- dark toned: a marked pixel darker than the row's middle skin less 0.30 and under L 0.45 (brows, lashes, outlines,
  black markings);
- lips toned (heads): a marked red pixel (hue under 35 degrees, chroma 0.08 or more) darker than the frame's middle
  skin less 0.10 and pinker than it (a* 0.04 more and b* 0.03 less, or a* 0.08 more), as
  scripts/skin_head_features_out.py takes lips out;
- odd hue toned: a marked pixel of a blue, green or purple hue (cloth, eye color, paint);
- forehead light (owner) (heads): an eye white or inner odd hue as above that is a light toned pixel (L 0.6 or
  more) on the forehead, away from the eyes (skin_masks_from_descriptions.forehead_light_zone).  The owner,
  2026-12-10: "fix the light pixels on the foreheads. the eye whites are already correct so the rest of the light
  pixels are skin".  Recorded as an approved exception, and counted as neither.
- eyes alike (owner) (heads): a pixel of the reviewed eye list toned beside an eye, not already forehead light
  (skin_eyes_reviewed_2026_12_10.json; the owner, 2026-12-10: "fix this guy's eyes. the right one should be like
  the left. same for all heads"), recorded as an approved exception and counted as neither of the above.

Dark and odd-hue pixels on the edge of the mark (touching an unmarked pixel) are counted apart: those are the
sprite's dark outline and the blended pixels where skin meets cloth, and the toner keeps their shading.  Near-white
pixels left out (L >= 0.80, chroma < 0.05: eye whites, teeth, silver jewelry, white cloth) are counted apart from
light skin left out.

Hair and cloth of a skin-like color cannot be told from skin by numbers alone; those were checked by eye against
the owner's descriptions (docs/skin-tones/outfit-and-head-descriptions.md).

    python skin_marks_audit.py --images "<vanilla game>/Images" [--marks <masks folder>]

Writes one line per sheet with every count, and a total.  Read only.  See docs/skin-tones/vv-tools.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_body_sweep as B  # noqa: E402
import skin_masks_from_descriptions as D  # noqa: E402
import skin_vf_marks as M  # noqa: E402

S = M
N8 = np.ones((3, 3), bool)
COUNTS = ("part shares", "light left out", "eye whites toned", "dark toned", "lips toned", "odd hue toned",
          "dark toned on the edge", "odd hue toned on the edge", "white left out", "forehead light (owner)",
          "eyes alike (owner)")


def _hue(lc):
    return np.degrees(np.arctan2(lc[..., 2], lc[..., 1])), np.hypot(lc[..., 1], lc[..., 2])


def eye_whites(lc, op, big=False):
    """Near-white pixels touching a pupil or an iris, and near-white touching those (as the head sweeps)."""
    L = lc[..., 0]
    h, c = _hue(lc)
    white = op & (L >= 0.80) & (c < 0.05)
    lab_, n = ndimage.label(op & (L < 0.45), N8)
    small = np.zeros(op.shape, bool)
    if n:
        size = np.bincount(lab_.ravel(), minlength=n + 1)
        keep = size <= (64 if big else 16)
        keep[0] = False
        small = keep[lab_]
    iris = op & (c >= 0.05) & ((h <= -40) | (h >= 110))
    eye = white & ndimage.binary_dilation(small | iris, N8)
    return eye | (white & ndimage.binary_dilation(eye, N8))


def audit_sheet(game, spec, marks):
    stem = spec["stem"]
    a = S.stock(stem)
    A = a[..., 3]
    values = M.read_mask(stem, marks)
    mask = values > 0
    out = dict.fromkeys(COUNTS, 0)
    out["part shares"] = M.part_shares(values, A)
    lc = S.lab(a)
    cw, ch = spec["cell"]
    heads = spec["kind"] == "heads"
    for y0 in range(0, A.shape[0] - ch + 1, ch):
        for x0 in range(0, A.shape[1] - cw + 1, cw):
            ys, xs = slice(y0, y0 + ch), slice(x0, x0 + cw)
            op, m, l = A[ys, xs] > 0, mask[ys, xs] & (A[ys, xs] > 0), lc[ys, xs]
            if m.sum() < 4:
                continue
            L = l[..., 0]
            mid = float(np.median(L[m]))
            h, c = _hue(l)
            odd = op & ~B._hue_ok(l)
            dark = op & (L < min(mid - B.DARK, B.DARK_MAX))
            around = ndimage.convolve(m.astype(int), np.ones((3, 3), int), mode="constant") - m
            left = op & ~m & ~odd & ~dark & (around >= B.SPECK_AROUND) & (L >= mid)
            white = (L >= 0.80) & (c < 0.05)
            out["light left out"] += int((left & ~white).sum())
            out["white left out"] += int((left & white).sum())
            edge = m & ~ndimage.binary_erosion(m, N8)
            out["dark toned"] += int((m & ~edge & dark).sum())
            odd_in = m & ~edge & odd
            approved = np.zeros(m.shape, bool)
            eyes_ok = np.zeros(m.shape, bool)
            if heads:
                # the owner, 2026-12-10: "the eye whites are already correct so the rest of the light pixels are
                # skin": a light toned pixel on the forehead (D.forehead_light_zone) is recorded, never counted
                approved = m & (L >= D.LIGHT_L) & D.forehead_light_zone(a[ys, xs], m)
                reviewed = D.EYES_REVIEWED.get((stem, y0 // ch, x0 // cw))
                if reviewed is not None and reviewed[0].shape == m.shape:
                    # the owner, 2026-12-10, both eyes alike: the reviewed smear pixels toned beside an eye
                    eyes_ok = m & reviewed[0] & ~approved
            out["odd hue toned"] += int((odd_in & ~approved & ~eyes_ok).sum())
            out["dark toned on the edge"] += int((edge & dark).sum())
            out["odd hue toned on the edge"] += int((edge & odd).sum())
            if heads:
                ew = m & eye_whites(l, op, big=spec["big"])
                out["eye whites toned"] += int((ew & ~approved & ~eyes_ok).sum())
                out["forehead light (owner)"] += int((approved & (ew | odd_in)).sum())
                out["eyes alike (owner)"] += int((eyes_ok & (ew | odd_in)).sum())
                da = l[..., 1] - float(np.median(l[..., 1][m]))
                db = float(np.median(l[..., 2][m])) - l[..., 2]
                pinker = (da >= 0.04) & ((db >= 0.03) | (da >= 0.08))
                out["lips toned"] += int((m & pinker & (h < 35) & (h > -60) & (c >= 0.08) & (L < mid - 0.10)).sum())
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--marks", type=Path, default=M.SHIPPED)
    args = p.parse_args(argv)
    S.IMAGES, S.MARKS = args.images, args.marks
    print("game sheet: " + ", ".join(COUNTS))
    game = M.GAME
    total = dict.fromkeys(COUNTS, 0)
    for spec in M.sheets_of(args.marks) + M.holiday_sheets(args.marks):
        stem = spec["stem"]
        if not (args.marks / spec["name"]).exists():
            continue
        if spec.get("holiday") and not M.holiday_available(stem):
            print(f"{game} {stem}: no game art found (the Holiday art is the patcher's)")
            continue
        out = audit_sheet(game, spec, args.marks)
        for k in COUNTS:
            total[k] += out[k]
        print(f"{game} {stem}: " + ", ".join(str(out[k]) for k in COUNTS), flush=True)
    print(f"{game} TOTAL: " + ", ".join(f"{k} {total[k]}" for k in COUNTS), flush=True)


if __name__ == "__main__":
    main()
