"""The picture options the Fish and Plant Tycoon Fix Patcher's picture kit brings (src/picture_kit, byte for byte;
tests/test_picture_kit.py): the Upscaling tab, and Picture Studio's waifu2x sizes and Upscaled Art 4x.

The owner, 2026-12-08: "I'd like options: Pixel-sharp / the 4k filter (rename to AI 4k filter) / the graphics
replacement"; "how about putting the upscale stuff in a new patcher tab? settings for each game!!"; "implement the
waifu2x upscaling on the picture studio too!!!!!!!!"; 2026-12-09: "make sure picture studio can have the upscaled art
too"; "all chats need to coordinate so they have the same upscaling implementation, code etc!!!".
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_game_pictures as gp  # noqa: E402
import vf2_picture_image as pi  # noqa: E402
import vf2_picture_maker as pm  # noqa: E402
import vf2_upscaled_art as upscaled  # noqa: E402
from picture_kit import PictureError, studio  # noqa: E402

SHIPPED = ("offline_vf2_patcher.py", "offline_vf2_patcher_gui.py", "vf2_how_to_use.json", "vf2_picture_image.py",
           "vf2_picture_maker.py", "vf2_game_pictures.py", "vf2_people_pictures.py", "vf2_upscaled_art.py")


def solid(w: int, h: int, rgba: tuple) -> pi.Image:
    image = pi.Image(w, h)
    image.data[:] = bytes(rgba) * (w * h)
    return image


def pixel(image: pi.Image, x: int, y: int) -> tuple:
    i = (y * image.width + x) * 4
    return tuple(image.data[i:i + 4])


class Files:
    """A stand-in for vf2_game_pictures.GameFiles: the game's pictures by name."""

    def __init__(self, pictures: dict) -> None:
        self.pictures = pictures

    def image(self, name: str) -> pi.Image:
        return self.pictures[name]

    def size(self, name: str) -> tuple:
        return self.pictures[name].width, self.pictures[name].height


def art_folder(tmp_path: Path, pictures: dict) -> Path:
    """A bundled-art folder in the kit's layout: <key>.png files and upscaled_art.json."""
    folder = tmp_path / "assets" / upscaled.ART_FOLDER
    folder.mkdir(parents=True)
    listing = {}
    for name, image in pictures.items():
        key = name.lower()
        (folder / (key + ".png")).parent.mkdir(parents=True, exist_ok=True)
        data = image.to_png()
        (folder / (key + ".png")).write_bytes(data)
        listing[key] = {"file": key + ".png", "sha256": "0" * 64, "size": [image.width // 4, image.height // 4],
                        "upscaled": [image.width, image.height], "png_sha256": hashlib.sha256(data).hexdigest(),
                        "png_size": len(data)}
    (folder / "upscaled_art.json").write_text(json.dumps(listing), encoding="utf-8")
    return folder


# ===================================================================== the picture class meets the kit's contract
def test_the_picture_class_is_the_kits_kind():
    assert pi.PictureError is PictureError
    image = solid(3, 2, (1, 2, 3, 255))
    for name in ("width", "height", "data"):
        assert hasattr(image, name)
    assert pi.Image.from_png(image.to_png()) == image
    assert pi.Image(2, 2, bytearray(16)).width == 2
    assert image.resized(6, 4).width == 6 and image.sub(1, 0, 2, 2).width == 2


def test_the_kit_ships_in_the_bundle_byte_for_byte():
    import importlib
    sys.path.insert(0, str(ROOT / "work"))
    ex = importlib.import_module("export_offline_patch_bundle")
    kit = sorted(p.relative_to(ROOT / "src").as_posix() for p in (ROOT / "src" / "picture_kit").iterdir()
                 if p.is_file() and p.suffix != ".pyc")
    assert set(kit) <= set(ex.GUI_TOOL_FILES) and "vf2_upscaled_art.py" in ex.GUI_TOOL_FILES
    for rel in kit:
        assert (ROOT / "src" / rel).read_bytes() == (ROOT / "work" / rel).read_bytes(), rel
    for name in SHIPPED:
        assert (ROOT / "src" / name).read_bytes().replace(b"\r\n", b"\n") == \
            (ROOT / "work" / name).read_bytes().replace(b"\r\n", b"\n"), name


# ===================================================================== Upscaled Art 4x: the drawing
def test_upscaled_art_4x_cuts_each_cell_from_the_4x_art_at_4x_its_place(tmp_path):
    sheet = solid(8, 4, (10, 20, 30, 255))
    big = solid(32, 16, (200, 100, 50, 255))
    for y in range(16):                                    # the 4x art's second cell a different colour
        for x in range(16, 32):
            big.data[(y * 32 + x) * 4:(y * 32 + x) * 4 + 4] = bytes((0, 255, 0, 255))
    folder = art_folder(tmp_path, {"Images/sheet.png": big})
    files = Files({"Images/sheet.png": sheet, "Images/other.png": solid(2, 2, (9, 9, 9, 255))})
    art = gp.Art("k", "c", "l", (gp.Draw("Images/sheet.png", (4, 0, 8, 4), 1, 2),
                                 gp.Draw("Images/other.png", (0, 0, 2, 2), 6, 0),
                                 gp.Fill(0, 0, 1, 1, (255, 0, 0, 255))), True, "")
    small = gp.render(files, art)
    with studio.upscaled_art(folder):
        assert studio.upscaling() == 4
        large = gp.render(files, art)
    assert studio.upscaling() == 1
    assert (large.width, large.height) == (small.width * 4, small.height * 4)
    assert pixel(large, 4 * 1 + 1, 4 * 2 + 1) == (0, 255, 0, 255)          # the second cell, from the 4x art
    assert pixel(large, 4 * 6 + 2, 2) == (9, 9, 9, 255)                    # no 4x art: enlarged smoothly
    assert pixel(large, 3, 3) == (255, 0, 0, 255) and pixel(large, 4, 4) == (0, 0, 0, 0)    # the fill, 4x


def test_made_pictures_are_drawn_at_the_games_size_then_enlarged(tmp_path):
    sizes = []

    def make(_files):
        sizes.append(studio.upscaling())
        return solid(3, 3, (5, 6, 7, 255))
    art = gp.Art("k", "c", "l", (gp.Draw("x", make=make),), True, "")
    with studio.upscaled_art(art_folder(tmp_path, {})):
        image = gp.render(Files({}), art)
    assert sizes == [1] and (image.width, image.height) == (12, 12)


def test_people_pictures_draw_4x_too():
    import vf2_people_pictures as pp
    text = (ROOT / "src" / "vf2_people_pictures.py").read_text(encoding="utf-8")
    assert "kit_studio.cut4(name, picture, rect)" in text
    assert "with kit_studio.suspended():" in text and "kit_studio.enlarged(made)" in text
    assert "(x * f, y * f, piece)" in text
    assert pp.kit_studio is studio


def test_the_adapter_finds_the_art_only_when_it_is_there(tmp_path, monkeypatch):
    monkeypatch.setattr(upscaled, "__file__", str(tmp_path / "patcher" / "vf2_upscaled_art.py"))
    assert upscaled.art_folder() is None and not upscaled.available()
    with upscaled.drawing(False) as factor:
        assert factor == 1
    with pytest.raises(PictureError):
        with upscaled.drawing(True):
            pass
    folder = art_folder(tmp_path / "patcher", {"Images/a.png": solid(4, 4, (1, 1, 1, 255))})
    assert upscaled.art_folder() == folder and upscaled.available()
    with upscaled.drawing(True) as factor:
        assert factor == 4 and studio.upscaling() == 4
    assert studio.upscaling() == 1


# ===================================================================== Picture Studio's sizes
def test_the_export_options_for_the_new_sizes():
    assert pm.export_options("w2x2") == {"margin": pi.MARGIN, "waifu2x": 2}
    assert pm.export_options("w2x4", margin=False) == {"margin": 0, "waifu2x": 4}
    assert pm.export_options(studio.SIZE_KEY) == {"margin": pi.MARGIN * 4, "upscaled_art": True}
    assert pm.export_options("2x") == {"margin": pi.MARGIN, "scale": 2}
    assert pm.UPSCALED_ART_SIZE == "art4" and upscaled.SIZE_LABEL == "Upscaled Art 4x"


def test_waifu2x_missing_is_said_plainly(tmp_path, monkeypatch):
    from picture_kit import waifu2x
    monkeypatch.setenv("WAIFU2X_EXE", str(tmp_path / "none.exe"))
    monkeypatch.setattr(waifu2x, "find_exe", lambda extra=None: (_ for _ in ()).throw(waifu2x.Waifu2xMissing(
        "waifu2x is not installed: put waifu2x-ncnn-vulkan in a Tools\\waifu2x folder beside the patcher.")))
    with pytest.raises(PictureError) as caught:
        pi.export(solid(4, 4, (1, 2, 3, 255)), waifu2x=2)
    assert "waifu2x" in str(caught.value)


def test_save_all_with_waifu2x_runs_it_once_for_the_lot(tmp_path, monkeypatch):
    from picture_kit import waifu2x
    calls = []

    def many(pictures, factor, exe=None):
        calls.append((sorted(pictures), factor))
        return {k: v.resized(v.width * factor, v.height * factor) for k, v in pictures.items()}
    monkeypatch.setattr(waifu2x, "upscale_many", many)
    saver = pm.Saver({"margin": 0, "waifu2x": 2})
    saver.add(solid(3, 3, (1, 2, 3, 255)), tmp_path / "a.png", "a")
    saver.add(solid(5, 5, (1, 2, 3, 255)), tmp_path / "a.png", "b")          # the same name: kept apart
    assert not list(tmp_path.iterdir())                                       # nothing written before the end
    assert saver.finish() == []
    assert calls == [(["0", "1"], 2)]
    assert pi.load_png(tmp_path / "a.png").width == 6 and pi.load_png(tmp_path / "a (2).png").width == 10


def test_save_all_with_waifu2x_missing_names_every_picture(tmp_path, monkeypatch):
    from picture_kit import waifu2x

    def missing(pictures, factor, exe=None):
        raise waifu2x.Waifu2xMissing("waifu2x is not there")
    monkeypatch.setattr(waifu2x, "upscale_many", missing)
    saver = pm.Saver({"margin": 0, "waifu2x": 4})
    saver.add(solid(3, 3, (1, 2, 3, 255)), tmp_path / "a.png", "first")
    assert saver.finish() == ["first: waifu2x is not there"]


def test_the_studio_window_offers_the_sizes(monkeypatch, tmp_path):
    """Held (the owner, 2026-12-09: "hold on the upscale work until I say so"): no waifu2x or Upscaled Art size is
    offered, even with the art there; with OFFER_UPSCALING they come back."""
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    try:
        assert pm.OFFER_UPSCALING is False
        monkeypatch.setattr(upscaled, "available", lambda: True)
        studio_window = pm.PictureMaker(root, [])
        assert list(studio_window.size_radios) == ["1x", "2x", "4x", "custom"]
        studio_window.window.destroy()
        monkeypatch.setattr(pm, "OFFER_UPSCALING", True)
        for present in (False, True):
            monkeypatch.setattr(upscaled, "available", lambda present=present: present)
            studio_window = pm.PictureMaker(root, [])
            sizes = list(studio_window.size_radios)
            assert sizes[:3] == ["1x", "2x", "4x"] and sizes[-3:] == ["w2x2", "w2x4", "custom"]
            assert ("art4" in sizes) is present
            assert studio_window.size_radios["w2x4"].cget("text") == "waifu2x 4x"
            studio_window.window.destroy()
    finally:
        root.destroy()


def test_the_guides_do_not_offer_the_held_sizes():
    data = json.loads((ROOT / "src" / "vf2_how_to_use.json").read_text(encoding="utf-8"))["controls"]
    lines = " ".join(data["picture_maker"]["guide"])
    assert "waifu2x" not in lines and "Upscaled Art" not in lines
    assert "Save PNG: game size, 2x, 4x or your own size." in lines
