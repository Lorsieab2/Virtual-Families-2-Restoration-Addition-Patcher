"""The owner: "Make sure all games have the bugs i mentioned fixed" -- one of them, in the Virtual Villagers patcher,
was a game's heading showing another game's icon. Every icon this patcher shows is Virtual Families 2's own: the
icon in the game's exe, never Virtual Families 1's, a Virtual Villagers game's or Tk's feather.

The pictures are compared pixel for pixel (SHA-256 of each frame's RGBA bytes) with the icon group in the vanilla
exe (VF2_VANILLA_EXE; without it, with the hashes measured from that exe and kept below).
"""
from __future__ import annotations

import io
import os
import re
import struct
import sys
from hashlib import sha256
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import offline_vf2_patcher_gui as gui  # noqa: E402
import vf2_close_check  # noqa: E402

FOLDERS = (ROOT / "src" / "assets", ROOT / "work" / "assets")   # src/ and work/ hold identical copies
ASSETS = ROOT / "src" / "assets"

# Each frame of the icon group (RT_GROUP_ICON 101) in the vanilla Virtual Families 2.exe (SHA-256 67e8cf07...,
# and the installed copy, 1582d9e8..., which has the same icon), by its size: SHA-256 of the frame's RGBA pixels.
VF2_ICON = {
    16: "108cc968c408d031c388e3ea825e5ccae97e65e9e8e6883f26f7048cae03b19e",
    32: "ef0263498ff2baa8634ef05e6b31cd6b87c077491b50455378f4792708ca46d7",
    48: "81ad53c1062f29eead7fcd8094175fc6012c1d50ac78e6077330092c7ea81b31",
    64: "f2dd1e1d3e45d2cdaa008ec91f267acb3daae6a44b1f6e0f7bf785305f739fa8",
    256: "9cb88bc1bf1e474d2c1b66bf7d72704c518878dff83b852ceb9395086c027912",
}
# ... and in Virtual Families 1's exe: never shown here.
VF1_ICON = {
    16: "a795d2580dea8e5a44b7a96cfd92f077e93da324322f0ddf84cc015c9392e73f",
    32: "fd03a2f5477b9a6576d58d4a41629bd77033abfe36122d73020a7409edef1e1a",
    48: "0e9c68baeabe66440e78db5415012239e8c25bf4cfac9209b923fcb266ecddd3",
    64: "72f0bbbe5ef33897edaf05a9eec89499f5cce0d91de2737fbedfb50aedcf4d17",
    256: "7c04b2b8cf149ca70ad99aa4db6057b48b6322668d609027a7726a4b8eccd2e1",
}
# The picture beside the title is the icon's 8-bit 64x64 frame at its own size (the owner: "I would like the
# patcher icons to be big", "64 px"), Pillow's ico.getimage((64, 64), bpp=8). 64x64 has only that one frame.
VF2_ICON_64_8BIT = "f2dd1e1d3e45d2cdaa008ec91f267acb3daae6a44b1f6e0f7bf785305f739fa8"
VF1_ICON_64_8BIT = "72f0bbbe5ef33897edaf05a9eec89499f5cce0d91de2737fbedfb50aedcf4d17"


def pixels(image) -> str:
    return sha256(image.convert("RGBA").tobytes()).hexdigest()


def ico_frames(data: bytes) -> dict[int, str]:
    image = Image.open(io.BytesIO(data))
    out = {}
    for size in sorted(image.info["sizes"]):
        image.size = size
        assert size[0] == size[1]
        out[size[0]] = pixels(image)
    return out


def exe_icon_group(exe: Path, group: int = 101) -> bytes:
    """The exe's icon group ``group`` as .ico bytes (its RT_GROUP_ICON and the RT_ICONs it names)."""
    data = exe.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    sections, opt_size = struct.unpack_from("<H12xH", data, pe + 6)
    opt = pe + 24
    rsrc_rva = struct.unpack_from("<I", data, opt + (96 if struct.unpack_from("<H", data, opt)[0] == 0x10B else 112)
                                  + 2 * 8)[0]
    table = [struct.unpack_from("<8sIIII", data, opt + opt_size + 40 * i) for i in range(sections)]

    def offset(rva: int) -> int:
        for _n, vsize, va, rsize, raw in table:
            if va <= rva < va + max(vsize, rsize):
                return raw + rva - va
        raise ValueError(hex(rva))

    base = offset(rsrc_rva)

    def entries(at: int) -> dict[int, int]:
        named, ids = struct.unpack_from("<HH", data, base + at + 12)
        return {struct.unpack_from("<I", data, base + at + 16 + 8 * i)[0]:
                struct.unpack_from("<I", data, base + at + 20 + 8 * i)[0] for i in range(named + ids)}

    def leaf(kind: int, ident: int) -> bytes:
        lang = entries(entries(entries(0)[kind] & 0x7FFFFFFF)[ident] & 0x7FFFFFFF)
        rva, size = struct.unpack_from("<II", data, base + next(iter(lang.values())))
        return data[offset(rva):offset(rva) + size]

    grp = leaf(14, group)
    count = struct.unpack_from("<H", grp, 4)[0]
    head, body, at = struct.pack("<HHH", 0, 1, count), b"", 6 + 16 * count
    for i in range(count):
        w, h, colors, res, planes, bits, _size, ident = struct.unpack_from("<BBBBHHIH", grp, 6 + 14 * i)
        frame = leaf(3, ident)
        head += struct.pack("<BBBBHHII", w, h, colors, res, planes, bits, len(frame), at)
        body += frame
        at += len(frame)
    return head + body


def test_the_kept_hashes_are_the_vanilla_exes_icon():
    value = os.environ.get("VF2_VANILLA_EXE")
    if not value or not Path(value).is_file():
        pytest.skip("set VF2_VANILLA_EXE to check the kept hashes against the game's exe")
    assert ico_frames(exe_icon_group(Path(value))) == VF2_ICON


@pytest.mark.parametrize("folder", FOLDERS, ids=["src", "work"])
def test_the_icon_files_are_virtual_families_2s_own(folder):
    """patcher_icon.ico is the game's icon group, frame for frame; patcher_icon.png (beside the title) its 8-bit
    64x64 frame, pixel for pixel."""
    assert ico_frames((folder / gui.PATCHER_ICON_ICO).read_bytes()) == VF2_ICON
    ico = Image.open(folder / gui.PATCHER_ICON_ICO).ico
    assert [entry.bpp for entry in ico.entry if (entry.width, entry.height) == (64, 64)] == [8]
    frame = ico.getimage((64, 64), bpp=8)
    png = Image.open(folder / gui.PATCHER_ICON_PNG)
    assert png.size == (64, 64) and pixels(png) == pixels(frame) == VF2_ICON_64_8BIT == VF2_ICON[64]


def test_the_release_ships_the_same_icon(tmp_path):
    """The release bundle's copies (export_offline_patch_bundle.copy_patcher_icon_assets) are these, unchanged."""
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as exporter
    assert sorted(exporter.copy_patcher_icon_assets(tmp_path)) == sorted([gui.PATCHER_ICON_ICO, gui.PATCHER_ICON_PNG])
    for name in (gui.PATCHER_ICON_ICO, gui.PATCHER_ICON_PNG):
        assert (tmp_path / name).read_bytes() == (ASSETS / name).read_bytes()


def test_no_picture_the_patcher_shows_is_another_games_icon():
    """No picture in the patcher's folders (its icons, the Family Tree's pictures, src and work) is a frame of
    Virtual Families 1's icon."""
    other = set(VF1_ICON.values()) | {VF1_ICON_64_8BIT}
    for top in (ROOT / "src", ROOT / "work" / "assets", ROOT / "work" / "family_tree_backgrounds"):
        for path in top.rglob("*"):
            if path.suffix.lower() not in (".png", ".ico", ".bmp", ".gif", ".jpg"):
                continue
            image = Image.open(path)
            for size in image.info.get("sizes") or [image.size]:
                if path.suffix.lower() == ".ico":
                    image.size = size
                assert pixels(image) not in other, path


def test_only_the_patcher_window_and_the_close_check_set_an_icon():
    """Every other window is a Toplevel of the patcher's window, which sets the icon as the default of every window
    (iconphoto(True, ...)); the close check is its own program and sets it itself. No module sets another icon."""
    for folder in (ROOT / "src", ROOT / "work"):
        setters = {p.name for p in folder.glob("*.py") if not p.name.startswith("test_")
                   and re.search(r"\.(iconbitmap|iconphoto|wm_iconbitmap|wm_iconphoto)\(",
                                 p.read_text(encoding="utf-8", errors="replace"))}
        assert setters == {"offline_vf2_patcher_gui.py", "vf2_close_check.py"}, folder
    source = (ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
    assert "self.root.iconphoto(True, self.window_icon_image)" in source


@pytest.fixture(scope="module")
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available for Tk")
    root.withdraw()
    yield root
    root.destroy()


class Recorder:
    """A Tk root that notes the icons it is given."""

    def __init__(self, root):
        self.root, self.calls = root, []

    def iconbitmap(self, path):
        self.calls.append(("iconbitmap", Path(path)))
        self.root.iconbitmap(path)

    def iconphoto(self, default, image):
        self.calls.append(("iconphoto", default, Path(image.cget("file"))))
        self.root.iconphoto(default, image)


class Var:
    def set(self, _value):
        pass


def test_the_patcher_window_loads_the_games_icon(tk_root, monkeypatch):
    """The patcher's window and title, as VF2PatcherGUI.__init__ loads them (the PNG with the saved paths, then the
    .ico): both from src\\assets, the PNG the default of every window it opens, and the picture beside the title
    the 64x64 frame at its own size, never scaled. Under pytest only, Tk's first photo image in a fresh interpreter now and then
    fails with an empty TclError and the GUI goes on to the next place it looks (work\\assets, the same bytes:
    test_the_icon_files_are_virtual_families_2s_own), so either folder's PNG is this game's."""
    monkeypatch.setattr(gui, "load_saved_paths", lambda: {})
    probe = type("Probe", (), {})()
    probe.root = Recorder(tk_root)
    probe.game_dir_var = probe.output_dir_var = probe.output_parent_dir_var = Var()
    probe._asset_path_candidates = lambda name: gui.VF2PatcherGUI._asset_path_candidates(probe, name)
    gui.VF2PatcherGUI._load_saved_paths(probe)
    gui.VF2PatcherGUI._load_icons(probe)
    assert [c[:2] for c in probe.root.calls] == [("iconphoto", True), ("iconbitmap", ASSETS / gui.PATCHER_ICON_ICO)]
    assert probe.root.calls[0][2] in [folder / gui.PATCHER_ICON_PNG for folder in FOLDERS]
    assert probe.title_icon_image is probe.window_icon_image
    assert (probe.title_icon_image.width(), probe.title_icon_image.height()) == (64, 64)


def test_the_close_check_prompt_has_the_games_icon(tk_root, monkeypatch):
    """The Repair / Not now window, shown by its own program after the game closes, sets the same icon itself."""
    import tkinter as tk
    seen = []
    monkeypatch.setattr(tk.Wm, "iconbitmap", lambda self, path=None, default=None: seen.append(Path(path)))
    monkeypatch.setattr(tk.Wm, "iconphoto", lambda self, default, image: seen.append(Path(image.cget("file"))))
    window, *_ = vf2_close_check.build_prompt(tk_root, "A question.")
    try:
        assert seen == [ASSETS / gui.PATCHER_ICON_ICO, ASSETS / gui.PATCHER_ICON_PNG]
        assert window._vf2_icon.cget("file") == str(ASSETS / gui.PATCHER_ICON_PNG)
    finally:
        window.destroy()
