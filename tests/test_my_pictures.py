"""The Picture Maker's My pictures tab (src/vf2_my_pictures.py, src/vf2_my_pictures_tab.py): the player's own
picture in place of one of the game's, kept in the patcher's own folder, put into a modded copy with the
original kept, put back exactly, and kept across a re-patch by the offline patcher (whose SHA-256 checks must
still pass). Every game folder here is made in tmp."""
from __future__ import annotations

import hashlib
import json
import random
import sys
import tkinter as tk
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import offline_vf2_patcher as patcher  # noqa: E402
import vf2_jpeg  # noqa: E402
import vf2_my_pictures as mp  # noqa: E402
import vf2_picture_image as pi  # noqa: E402


def solid(w, h, rgba):
    return pi.Image(w, h, bytes(rgba) * (w * h))


def noisy(w, h, seed=1):
    rng = random.Random(seed)
    img = pi.Image(w, h)
    for i in range(w * h):
        img.data[i * 4:i * 4 + 4] = bytes((rng.randrange(256), rng.randrange(256), rng.randrange(256), 255))
    return img


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def modded(tmp_path) -> Path:
    """A stand-in modded game folder: a poster sheet of 2 cells (Furniture\\Poster1Std.png in the game's image
    table), a .jpg, a picture in Upgrades and one in Images\\DRM (never offered)."""
    game = tmp_path / "VF2-BUnit-Modded"
    images = game / "Images"
    for sub in ("DRM", "Furniture", "Upgrades"):
        (images / sub).mkdir(parents=True)
    (game / mp.PATCHER_FOLDER).mkdir()
    (images / "Furniture" / "Poster1Std.png").write_bytes(solid(20, 8, (1, 2, 3, 255)).to_png())
    (images / "backdrop.jpg").write_bytes(mp.encode_jpeg(solid(16, 16, (200, 100, 50, 255))))
    (images / "Upgrades" / "toolwall.png").write_bytes(solid(5, 5, (9, 9, 9, 255)).to_png())
    (images / "DRM" / "page.png").write_bytes(solid(5, 5, (0, 0, 0, 255)).to_png())
    return game


def test_the_jpeg_writer_round_trips_through_the_games_decoder():
    for w, h in ((1, 1), (13, 7), (64, 40)):
        picture = noisy(w, h, seed=w)
        data = mp.encode_jpeg(picture, 100)
        assert mp.picture_size(data) == (w, h)
        back = vf2_jpeg.decode(data)
        assert (back.width, back.height) == (w, h)
        assert max(abs(a - b) for a, b in zip(picture.data, back.data)) <= 6


def test_the_slots_and_cells(modded):
    slots = {s.rel: s for s in mp.slots(modded)}
    assert sorted(slots) == ["Images/Furniture/Poster1Std.png", "Images/Upgrades/toolwall.png", "Images/backdrop.jpg"]
    poster = slots["Images/Furniture/Poster1Std.png"]
    assert (poster.columns, poster.group) == (2, "Furniture") and poster.cells() == [(0, 0, 10, 8), (10, 0, 10, 8)]
    made = mp.make_picture(poster, mp.current_picture(modded, poster), solid(3, 3, (255, 0, 0, 255)), cell=1,
                           fit="stretch")
    assert made.pixel(15, 4) == (255, 0, 0, 255) and made.pixel(2, 2) == (1, 2, 3, 255)
    tile = slots["Images/backdrop.jpg"]
    over = mp.make_picture(tile, mp.current_picture(modded, tile), solid(2, 2, (0, 0, 255, 255)), fit="center")
    assert over.pixel(0, 0)[3] == 255                            # a .jpg is always drawn over the game's picture


def test_install_put_back_and_never_delete(modded, tmp_path):
    library = tmp_path / "My Pictures"
    before = files(modded)
    first, mine = solid(20, 8, (5, 5, 5, 255)).to_png(), solid(20, 8, (9, 8, 7, 255)).to_png()
    mp.keep(library, "Images/Furniture/Poster1Std.png", first)
    mp.keep(library, "Images/Furniture/Poster1Std.png", mine)
    assert [p.read_bytes() for p in (library / mp.EARLIER).rglob("*.png")] == [first]
    mp.keep(library, "Images/Upgrades/toolwall.png", solid(6, 6, (1, 1, 1, 255)).to_png())     # the wrong size
    result = mp.install(modded, library)
    assert result.done == ["Images/Furniture/Poster1Std.png"]
    assert [rel for rel, _ in result.skipped] == ["Images/Upgrades/toolwall.png"]
    assert (modded / "Images" / "Furniture" / "Poster1Std.png").read_bytes() == mine
    assert mp.put_back(modded).done == ["Images/Furniture/Poster1Std.png"]
    assert {k: v for k, v in files(modded).items() if not k.startswith(mp.RECORD_DIR)} == before
    assert mp.forget(library, "Images/Furniture/Poster1Std.png").read_bytes() == mine       # moved, not deleted


def test_only_a_modded_copy_is_changed(tmp_path):
    vanilla = tmp_path / "Virtual Families 2"
    (vanilla / "Images").mkdir(parents=True)
    (vanilla / "Virtual Families 2.exe").write_bytes(b"MZ")
    (vanilla / "Images" / "a.png").write_bytes(solid(2, 2, (1, 1, 1, 255)).to_png())
    library = tmp_path / "My Pictures"
    mp.keep(library, "Images/a.png", solid(2, 2, (3, 3, 3, 255)).to_png())
    before = files(vanilla)
    with pytest.raises(mp.MyPicturesError, match="modded"):
        mp.install(vanilla, library)
    assert files(vanilla) == before


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_the_offline_patcher_holds_and_returns_them(tmp_path):
    """A reconfigure of a modded folder whose asset patch writes the very file a player's picture covers: the
    SHA-256 checks pass (the patcher sees its own file), and the player's picture is back afterwards."""
    modded = tmp_path / "VF2-BUnit-Modded"
    (modded / ".vf2_patch_backups").mkdir(parents=True)
    (modded / "Images" / "Upgrades").mkdir(parents=True)
    (modded / "Virtual Families 2 - Modded BUnit.exe").write_bytes(b"modded exe")
    upgrade = modded / "Images" / "Upgrades" / "toolwall.png"
    stock = solid(6, 4, (10, 10, 10, 255)).to_png()
    invisible = solid(6, 4, (0, 0, 0, 0)).to_png()
    upgrade.write_bytes(stock)
    payload = tmp_path / "payload"
    (payload / "inv").mkdir(parents=True)
    (payload / "orig").mkdir(parents=True)
    (payload / "inv" / "toolwall.png").write_bytes(invisible)
    (payload / "orig" / "toolwall.png").write_bytes(stock)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "manifest_version": 1,
        "name": "my pictures unit test",
        "output": {"default_folder_name": modded.name, "default_exe_name": "Virtual Families 2 - Modded BUnit.exe"},
        "settings": [{"id": "invisible_upgrades_graphics", "label": "Invisible Upgrades Graphics", "default": False,
                      "category": "optional"}],
        "asset_patches": [{
            "file_path": "Images/Upgrades/toolwall.png",
            "source_path": "payload/inv/toolwall.png", "source_sha256": _sha(invisible), "source_size": len(invisible),
            "restore_source_path": "payload/orig/toolwall.png", "restore_source_sha256": _sha(stock),
            "restore_source_size": len(stock), "overwrite_existing": True,
            "requires": ["invisible_upgrades_graphics"]}],
    }), encoding="utf-8")
    library = tmp_path / "My Pictures"

    def apply(*extra):
        args = patcher.build_parser().parse_args(["apply", "--output-dir", str(modded), "--manifest", str(manifest),
                                                  *extra])
        args.my_pictures_dir = str(library)
        assert patcher.apply_manifest(args) == 0

    apply("--enable", "invisible_upgrades_graphics")
    assert upgrade.read_bytes() == invisible
    mine = solid(6, 4, (0, 200, 0, 255)).to_png()
    mp.keep(library, "Images/Upgrades/toolwall.png", mine)
    assert mp.install(modded, library).done == ["Images/Upgrades/toolwall.png"]
    apply("--enable", "invisible_upgrades_graphics")                    # nothing to change but the hold
    assert upgrade.read_bytes() == mine
    assert (modded / mp.ORIGINALS / "Images" / "Upgrades" / "toolwall.png").read_bytes() == invisible
    apply()                                                             # the setting off: its restore runs
    assert upgrade.read_bytes() == mine
    assert (modded / mp.ORIGINALS / "Images" / "Upgrades" / "toolwall.png").read_bytes() == stock
    # Restore Backup of that run: it comes back held and complete (the record and the copy were backed up).
    backup = sorted((modded / ".vf2_patch_backups").glob("*/vf2_patch_backup_manifest.json"))[-1].parent
    restore = patcher.build_parser().parse_args(["restore", "--backup-dir", str(backup)])
    assert patcher.restore_backup(restore) == 0
    row = mp.read_record(modded)[mp.key("Images/Upgrades/toolwall.png")]
    assert row["held"] is True and upgrade.read_bytes() == invisible
    assert (modded / mp.ORIGINALS / "Images" / "Upgrades" / "toolwall.png").read_bytes() == mine
    apply()                                                             # the next run finishes it
    assert upgrade.read_bytes() == mine
    mp.put_back(modded)
    assert upgrade.read_bytes() == stock


SLOT, SIZE = "Images/Furniture/Poster1Std.png", (20, 8)


def test_the_installed_bytes_are_held_not_the_librarys(modded, tmp_path):
    """Keeping a new picture without installing it never changes what a patch puts back in."""
    library = tmp_path / "My Pictures"
    a, b = solid(*SIZE, (9, 8, 7, 255)).to_png(), solid(*SIZE, (1, 1, 1, 255)).to_png()
    mp.keep(library, SLOT, a)
    mp.install(modded, library)
    mp.keep(library, SLOT, b)                                      # kept, not installed
    held = mp.hold_for_patching(modded)
    assert mp.read_record(modded)[mp.key(SLOT)]["held"] is True
    assert (modded / mp.ORIGINALS / SLOT).read_bytes() == a       # the installed bytes, held
    mp.after_patching(modded, held, library)
    assert (modded / SLOT).read_bytes() == a
    mp.hold_for_patching(modded)
    mp.forget(library, SLOT)                                       # removed from the library while held
    assert mp.after_patching(modded, [SLOT]).done == [SLOT] and (modded / SLOT).read_bytes() == a


def test_a_locked_slot_loses_nothing(modded, tmp_path, monkeypatch):
    """The swap writes the new copy beside the old one first: if the slot cannot be written, both files are as
    they were; a swap stopped half way is finished from the files alone."""
    library = tmp_path / "My Pictures"
    a = solid(*SIZE, (9, 8, 7, 255)).to_png()
    mp.keep(library, SLOT, a)
    mp.install(modded, library)
    original = (modded / mp.ORIGINALS / SLOT).read_bytes()
    real = mp._atomic_write

    def locked(path, data):
        if Path(path) == modded / Path(SLOT):
            raise PermissionError("the game has it open")
        real(path, data)
    monkeypatch.setattr(mp, "_atomic_write", locked)
    assert mp.hold_for_patching(modded) == {}
    assert (modded / SLOT).read_bytes() == a and (modded / mp.ORIGINALS / SLOT).read_bytes() == original
    assert not list((modded / mp.ORIGINALS).rglob("*" + mp.SWAPPING))
    monkeypatch.setattr(mp, "_atomic_write", real)
    # Stopped after the slot was written, before the copy took its place (and before the record said held):
    store = modded / mp.ORIGINALS / SLOT
    real(store.with_name(store.name + mp.SWAPPING), a)
    real(modded / SLOT, original)
    held = mp.hold_for_patching(modded)
    assert held == {SLOT: a} and (modded / SLOT).read_bytes() == original and store.read_bytes() == a
    # Stopped after the picture went back in, before the record said so:
    real(modded / SLOT, a)
    store.write_bytes(original)
    assert mp.put_back(modded).done == [SLOT] and (modded / SLOT).read_bytes() == original


def test_a_retry_after_a_lost_record_keeps_the_original(modded, tmp_path, monkeypatch):
    library = tmp_path / "My Pictures"
    a = solid(*SIZE, (9, 8, 7, 255)).to_png()
    original = (modded / SLOT).read_bytes()
    mp.keep(library, SLOT, a)

    def locked(*_a, **_k):
        raise PermissionError("installed.json is open")
    monkeypatch.setattr(mp, "_write_record", locked)
    with pytest.raises(PermissionError):
        mp.install(modded, library)
    monkeypatch.undo()
    assert (modded / SLOT).read_bytes() == a and mp.installed_slots(modded) == []
    assert mp.install(modded, library).done == [SLOT]                         # the retry
    assert (modded / mp.ORIGINALS / SLOT).read_bytes() == original
    assert mp.put_back(modded).done == [SLOT] and (modded / SLOT).read_bytes() == original


def test_a_held_folder_is_complete_and_finishes(modded, tmp_path):
    """A folder left held (a patch that stopped, or a backup restored from the moment of holding) says so in its
    record, and the next install or put back finishes it."""
    library = tmp_path / "My Pictures"
    a = solid(*SIZE, (9, 8, 7, 255)).to_png()
    mp.keep(library, SLOT, a)
    mp.install(modded, library)
    original = (modded / mp.ORIGINALS / SLOT).read_bytes()
    mp.hold_for_patching(modded)
    assert (modded / SLOT).read_bytes() == original
    assert list(mp.hold_for_patching(modded)) == [SLOT]                  # holding again changes nothing
    assert (modded / SLOT).read_bytes() == original and (modded / mp.ORIGINALS / SLOT).read_bytes() == a
    assert mp.install(modded, library).done == [SLOT] and (modded / SLOT).read_bytes() == a
    mp.hold_for_patching(modded)
    back = mp.put_back(modded)
    assert back.done == [SLOT] and (modded / SLOT).read_bytes() == original and mp.installed_slots(modded) == []
    taken = list((modded / mp.RECORD_DIR / "Taken out").rglob("*.*"))
    assert [p.read_bytes() for p in taken] == [a]                  # your copy moved aside, not deleted


def test_a_dry_run_checks_the_original_under_a_picture(tmp_path):
    """A picture over a file the patch adds, with the setting turned off in a Dry Run: the removal check must
    see the patch's own file (as the real run will, once the picture is held), and nothing may change."""
    modded = tmp_path / "VF2-BUnit-Modded"
    (modded / ".vf2_patch_backups").mkdir(parents=True)
    (modded / "Images").mkdir(parents=True)
    (modded / "Virtual Families 2 - Modded BUnit.exe").write_bytes(b"modded exe")
    added_bytes = solid(4, 4, (50, 60, 70, 255)).to_png()
    (tmp_path / "payload").mkdir()
    (tmp_path / "payload" / "added.png").write_bytes(added_bytes)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "manifest_version": 1, "name": "my pictures dry run",
        "output": {"default_folder_name": modded.name, "default_exe_name": "Virtual Families 2 - Modded BUnit.exe"},
        "settings": [{"id": "extra_art", "label": "Extra Art", "default": False, "category": "optional"}],
        "asset_patches": [{"file_path": "Images/added.png", "source_path": "payload/added.png",
                           "source_sha256": _sha(added_bytes), "source_size": len(added_bytes),
                           "remove_when_disabled": True, "requires": ["extra_art"]}],
    }), encoding="utf-8")
    library = tmp_path / "My Pictures"

    def apply(*extra):
        args = patcher.build_parser().parse_args(["apply", "--output-dir", str(modded), "--manifest", str(manifest),
                                                  *extra])
        args.my_pictures_dir = str(library)
        return patcher.apply_manifest(args)

    assert apply("--enable", "extra_art") == 0
    added = modded / "Images" / "added.png"
    assert added.read_bytes() == added_bytes
    mine = solid(4, 4, (0, 200, 0, 255)).to_png()
    mp.keep(library, "Images/added.png", mine)
    assert mp.install(modded, library).done == ["Images/added.png"]
    before = {k: v for k, v in files(modded).items() if not k.startswith(".vf2_patch_backups")}
    assert apply("--dry-run") == 0                                      # the setting off, checked only
    assert {k: v for k, v in files(modded).items() if not k.startswith(".vf2_patch_backups")} == before
    assert patcher._DRY_RUN_VIEW == {}


def test_a_dry_run_changes_nothing(modded, tmp_path):
    library = tmp_path / "My Pictures"
    mp.keep(library, "Images/Upgrades/toolwall.png", solid(5, 5, (1, 2, 3, 255)).to_png())
    mp.install(modded, library)
    before = files(modded)
    assert mp.hold_for_patching(modded, dry_run=True) == {} and files(modded) == before


# ------------------------------------------------------------------ the tab

@pytest.fixture(scope="module")
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


def test_the_tab(tk_root, modded, tmp_path):
    import vf2_picture_maker as pm
    picture = tmp_path / "mine.png"
    picture.write_bytes(solid(4, 4, (0, 255, 0, 255)).to_png())
    maker = pm.PictureMaker(tk_root, [], str(modded))
    try:
        maker.quiet = True
        assert [maker.notebook.tab(t, "text") for t in maker.notebook.tabs()][-1] == "My pictures"
        tab = maker.my_pictures
        tab.library = tmp_path / "My Pictures"
        tab.fill()
        assert len(tab.slot_nodes) == 3 and "modded copy" in tab.info_var.get()
        tab.select_slot("Images/Furniture/Poster1Std.png")
        assert len(tab.cell_box.cget("values")) == 3
        tab.choose_file(str(picture))
        tab.cell_var.set(tab.cell_box.cget("values")[1])
        tab.fit_var.set(dict(mp.FITS)["stretch"])
        tab.refresh()
        assert tab.made.pixel(3, 3) == (0, 255, 0, 255) and tab.made.pixel(15, 3) == (1, 2, 3, 255)
        kept = tab.keep()
        assert pi.decode_png(kept.read_bytes()) == tab.made
        copied = []
        maker.copy_again = lambda: copied.append(True)     # Picture Studio's copy of the pictures is made again
        before = files(modded)
        maker.answer = False                               # No: nothing is written, nothing is said
        assert tab.install() is None and files(modded) == before and copied == []
        assert maker.asked == [f"Put your kept pictures into the game folder {modded}?\n\nThe game's own pictures "
                               "they replace are kept, and \"Put the game's pictures back\" returns them."]
        maker.answer = True
        assert tab.install().done == ["Images/Furniture/Poster1Std.png"] and copied == [True]
        assert len(maker.asked) == 2
        assert tab.put_back().done == ["Images/Furniture/Poster1Std.png"] and copied == [True, True]
        assert pi.decode_png((modded / "Images" / "Furniture" / "Poster1Std.png").read_bytes()) == \
            solid(20, 8, (1, 2, 3, 255))
        # A picture made on another tab since is the one shown when My pictures is shown again.
        tab.select_slot("Images/Furniture/Poster1Std.png")
        tab.source_var.set("tab")
        tab.tab_var.set("Make your own")
        tab.cell_var.set(tab.cell_box.cget("values")[0])
        tab.fit_var.set(dict(mp.FITS)["stretch"])
        maker.shown["custom"] = solid(2, 2, (7, 77, 177, 255))
        maker.notebook.select(maker.notebook.tabs()[0])
        maker.notebook.select(str(tab.frame))
        maker.window.update()
        assert tab.made is not None and tab.made.pixel(15, 4) == (7, 77, 177, 255)
    finally:
        maker.close()


def test_text_in_the_games_fonts(tk_root, tmp_path):
    """Text is drawn by vf2_text_tool.render_text from the game's own font pictures (needs the original game:
    VF2_VANILLA_GAME_DIR or work/vanilla_runtime_payload)."""
    import os
    import shutil
    import vf2_game_text as T
    import vf2_glyph_maker
    import vf2_picture_maker as pm
    import vf2_text_tool
    source = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
    if vf2_text_tool.images_folder(source) is None:
        pytest.skip("needs the original game's font pictures (VF2_VANILLA_GAME_DIR)")
    game = tmp_path / "VF2-BUnit-Modded"
    (game / "Images").mkdir(parents=True)
    (game / mp.PATCHER_FOLDER).mkdir()
    for name in T.FONT_NAMES:
        shutil.copy2(vf2_text_tool.images_folder(source) / f"{name}.png", game / "Images" / f"{name}.png")
    (game / "Images" / "sign.png").write_bytes(solid(120, 40, (0, 0, 0, 0)).to_png())
    maker = pm.PictureMaker(tk_root, [], str(game))
    try:
        maker.quiet = True
        tab = maker.my_pictures
        tab.library = tmp_path / "My Pictures"
        tab.select_slot("Images/sign.png")
        tab.fit_var.set(dict(mp.FITS)["center"])
        tab.set_text("Hi")
        font, sheet = vf2_glyph_maker.load_fonts(game / "Images")[tab.font_var.get()]
        expected = vf2_text_tool.render_text(font, sheet, "Hi")
        assert tab.made is not None

        def visible(img):
            out = img.copy()
            for i in range(0, len(out.data), 4):
                if out.data[i + 3] == 0:
                    out.data[i:i + 4] = bytes(4)
            return out
        assert visible(tab.made.cropped(0)) == visible(expected.cropped(0))
    finally:
        maker.close()
