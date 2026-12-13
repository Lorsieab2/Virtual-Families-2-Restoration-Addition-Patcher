"""runtime/tools/vf2_skin_masks_from_workbench.py: the shipped skin masks rebuilt from the owner's painting in the Skin
Tones workbench (the owner, 2026-11-30). The round trip needs the workbench (VF2_SKIN_WORKBENCH: its "VF2" folder,
read only) and is skipped without it."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(ROOT / "src"))

import vf2_skin_masks_from_workbench as C  # noqa: E402
import vf2_skin_art as art  # noqa: E402

WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")


def test_the_layer_folders():
    assert C.layer_name("male_heads00.png") == "male_heads00"
    assert C.layer_name("highrez_bodies_final2.png") == "highrez_bodies_final2"
    assert C.layer_name("Holiday/Female_Body_50.png") == "Holiday_female_body50"
    assert C.layer_name("Holiday/Male_Body_53_portrait.png") == "Holiday_male_body53_portrait"


def test_every_mask_is_8_bit_grey_its_skin_255_and_its_outline_254():
    """(2026-12-13) A painted pixel is 255 where the paint is at least the art's alpha (the same share of the tone),
    the paint where it is less (a part share; 254 would read as the outline, so it is 253), the outline MASK_OUTLINE."""
    np = pytest.importorskip("numpy")
    alpha = np.zeros((3, 10), np.uint8)
    art_alpha = np.full((3, 10), 255, np.uint8)
    alpha[1, 2:6] = 255
    alpha[0, 2], art_alpha[0, 2] = 77, 77                  # painted at the art's own (soft) alpha: wholly skin
    alpha[0, 3], art_alpha[0, 3] = 254, 254
    alpha[0, 4] = 254                                      # paint under the art's alpha: a part share
    alpha[0, 5] = 100
    outline = np.zeros((3, 10), bool)
    outline[2, 2:4] = True                                 # the outline (never painted)
    outline[1, 2] = True                                   # ... but a painted pixel stays painted
    art_alpha[2, 2:4] = 60
    values = C.mask_values(alpha, art_alpha, outline)
    assert values[1, 2:6].tolist() == [255] * 4 and values[0, 2:6].tolist() == [255, 255, 253, 100]
    assert values[2, 2:4].tolist() == [C.MASK_OUTLINE] * 2 and C.MASK_OUTLINE == art.MASK_OUTLINE == 254
    assert int((values > 0).sum()) == 10
    png, pixels, outlined = C.mask_bytes(values)
    assert png[24:26] == bytes([8, 0]) and pixels == 10 and outlined == 2
    w, h, read = art.read_mask(png)
    assert (w, h) == (10, 3) and bytes(read) == values.tobytes()
    for i in (2, 3):                                       # the outline is wholly toned
        assert art.share(read[20 + i], 60) == 255


def test_a_wrong_size_is_refused(tmp_path):
    pytest.importorskip("numpy")
    from PIL import Image
    path = tmp_path / "Skin mask.png"
    Image.new("RGBA", (5, 4), (255, 255, 255, 255)).save(path)
    with pytest.raises(SystemExit, match="must be 6 x 4"):
        C.read_alpha(path, 6, 4)
    with pytest.raises(SystemExit, match="missing"):
        C.read_alpha(tmp_path / "nothing.png", 5, 4)
    assert C.read_alpha(path, 5, 4).shape == (4, 5)


def fixed_workbench(workbench: Path, tmp_path: Path, images: Path | None = None) -> Path:
    """Step 2 of docs/skin-tones/fixing-masks-from-descriptions.md on a tmp copy: the workbench's masks fixed by the
    owner's descriptions (runtime/tools/skin_masks_from_descriptions.py), written under tmp_path; the workbench is only
    read. Without `images` the sheets are each layer's "Game art (locked).png" (the vanilla sheet, pixel for pixel)."""
    import shutil
    import skin_masks_from_descriptions as D
    if images is None:
        images = tmp_path / "images"
        images.mkdir()
        for layer in (workbench / "layers").iterdir():
            art = layer / "Game art (locked).png"
            if not layer.name.startswith("Holiday_") and art.is_file():
                shutil.copyfile(art, images / f"{layer.name}.png")
    fixed = tmp_path / "fixed"
    D.run("VF2", workbench, images, fixed)
    return fixed


def test_the_workbench_as_it_is_now_gives_the_shipped_masks(tmp_path):
    """The workbench now, fixed by the owner's descriptions (step 2) and built (step 3): every mask is byte for byte
    the shipped one, and masks.json the same JSON."""
    if not WORKBENCH or not (Path(WORKBENCH) / "layers").is_dir():
        pytest.skip("VF2_SKIN_WORKBENCH is not set to the Skin Tones workbench's VF2 folder")
    pytest.importorskip("scipy")
    files, _info, report = C.build(fixed_workbench(Path(WORKBENCH), tmp_path))
    assert len(files) == 14 + 16 + 1
    different = [name for name, data in files.items() if not C.same(C.OUT / name, data)]
    assert different == [], "\n".join(report)
