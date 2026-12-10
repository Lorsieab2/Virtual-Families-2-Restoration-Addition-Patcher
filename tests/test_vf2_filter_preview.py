"""The Picture tab's live preview (picture kit v7, src/picture_kit/filter_preview.py, the Fish and Plant Tycoon Fix
Patcher's, byte for byte) with Virtual Families 2's own scene (src/vf2_picture_preview.py). The owner, 2026-12-09:
"make the pic a screenshot of the details screen with a villager on it! for each individual games" and "for vf: use
the details screen for vf1 and vf2 depending on the game / separate pics for each game".

* The scene: the Details screen at 1024x768 with one family member, drawn from the original game's files (skipped
  without them); the focus box is the family member, inside the picture; the same every time; no folder -> None.
* numpy is optional: without it (the module loaded with numpy blocked) the plain-Python path draws the same picture,
  smaller; with numpy, the two agree.
* The Picture tab: the pane is under the box's settings; with no game folder it shows the kit's test picture and its
  note; the Strength slider is greyed out with Pixel-Sharp; the scene and the kit's preview ship in the bundle.
"""
from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_picture_preview as scene  # noqa: E402
from picture_kit import filter_preview as fp  # noqa: E402

GAME_DIR = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
HAVE_GAME = (GAME_DIR / "Images").is_dir()
needs_game = pytest.mark.skipif(not HAVE_GAME, reason="no original game folder (work/vanilla_runtime_payload)")


def kit_without_numpy():
    """filter_preview.py loaded again with numpy blocked, as on a player's Python without it."""
    spec = importlib.util.spec_from_file_location("filter_preview_no_numpy",
                                                  ROOT / "src" / "picture_kit" / "filter_preview.py")
    module = importlib.util.module_from_spec(spec)
    saved = sys.modules.get("numpy", "missing")
    sys.modules["numpy"] = None                          # "import numpy" raises ImportError
    try:
        spec.loader.exec_module(module)
    finally:
        if saved == "missing":
            del sys.modules["numpy"]
        else:
            sys.modules["numpy"] = saved
    return module


def test_no_folder_is_no_scene(tmp_path):
    assert scene.preview_scene("") is None and scene.preview_scene(None) is None
    assert scene.preview_scene(tmp_path / "missing") is None
    with pytest.raises(Exception):
        scene.preview_scene(tmp_path)                    # a folder without the game: the pane shows the test picture


@pytest.fixture(scope="module")
def details():
    if not HAVE_GAME:
        pytest.skip("no original game folder (work/vanilla_runtime_payload)")
    return scene.preview_scene(GAME_DIR)


@needs_game
def test_the_details_screen_with_a_family_member(details):
    frame, focus = details
    assert (frame.width, frame.height) == (1024, 768) and len(frame.data) == 1024 * 768 * 4
    x, y, w, h = focus
    assert 0 <= x and 0 <= y and x + w <= 1024 and y + h <= 768 and w > 50 and h > 80
    # the family member is drawn at the game's DrawDetailVillager place, (168, 253): its feet inside the box
    assert x <= scene.PERSON_AT[0] <= x + w and y < scene.PERSON_AT[1] <= y + h
    # the box has the family member's pixels, not the background alone
    again, focus_again = scene.preview_scene(GAME_DIR)
    assert again.data == frame.data and focus_again == focus          # the same every time
    # the game's background under everything: the Details screen's own top-right corner pixel
    import vf2_game_pictures as gp
    bg = gp.GameFiles(GAME_DIR).image(scene.BACKGROUND)
    assert frame.data[4 * 1023:4 * 1024] == bg.data[4 * 1023:4 * 1024]


@needs_game
def test_the_preview_draws_the_scene_at_every_strength(details):
    frame, focus = details
    pictures = {}
    for style, strength in (("ai-4k", 100), ("ai-4k", 50), ("ai-4k", 0), ("pixel-sharp", 50)):
        w, h, rgb = fp.preview(frame, focus, style, strength, screen=(2560, 1440), view=(120, 90),
                               use_numpy=fp.np is not None)
        assert (w, h) == (120, 90) and len(rgb) == 120 * 90 * 3
        pictures[(style, strength)] = rgb
    assert pictures[("ai-4k", 0)] == pictures[("pixel-sharp", 50)]          # Strength 0 is Pixel-Sharp
    assert pictures[("ai-4k", 100)] != pictures[("ai-4k", 0)]


def test_without_numpy_the_plain_path_draws():
    kit = kit_without_numpy()
    assert kit.np is None
    frame, focus = kit.test_pattern(200, 150)
    w, h, rgb = kit.preview(frame, focus, "ai-4k", 50, screen=(800, 600))
    assert (w, h) == kit.SLOW_VIEW or (w, h) == (2 * (kit.SLOW_VIEW[0] // 2), 2 * (kit.SLOW_VIEW[1] // 2))
    assert len(rgb) == w * h * 3
    if fp.np is not None:                                # the two paths agree (float64 against float32)
        box = (40, 30, 80, 60)
        a = kit.render(frame, "ai-4k", 50, (800, 600), False, box, use_numpy=False)
        b = fp.render(frame, "ai-4k", 50, (800, 600), False, box, use_numpy=True)
        assert a[:2] == b[:2] and max(abs(p - q) for p, q in zip(a[2], b[2])) <= 2


@needs_game
def test_without_numpy_the_scene_draws_too(details):
    kit = kit_without_numpy()
    frame, focus = details
    w, h, rgb = kit.preview(frame, focus, "ai-4k", 50, screen=(1920, 1080), view=(64, 48))
    assert (w, h) == (64, 48) and len(rgb) == 64 * 48 * 3


def test_the_scene_and_the_kits_preview_ship():
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as ex
    for name in ("vf2_picture_preview.py", "picture_kit/filter_preview.py"):
        assert name in ex.GUI_TOOL_FILES, name
    for name in ("vf2_picture_preview.py",):
        assert (ROOT / "src" / name).read_bytes() == (ROOT / "work" / name).read_bytes()
    source = (ROOT / "src" / "vf2_picture_preview.py").read_text(encoding="utf-8")
    assert "unicorn" not in source.lower() and ".png\"" not in source.replace('"upgradeMeButton.png"', "").replace(
        '"main_no-comm.png"', "")                         # no art of its own; the places are constants


def test_the_picture_tab_has_the_preview(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    (tmp_path / "s.json").write_text(json.dumps({}), encoding="utf-8")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    try:
        app = gui.VF2PatcherGUI(root)
        pane = app.picture_preview
        assert isinstance(pane, fp.PreviewPane)
        # in the game's box, below the Strength slider
        assert pane.frame.master is app.picture_strength_scale.master.master
        assert int(pane.frame.grid_info()["row"]) > int(app.picture_strength_scale.master.grid_info()["row"])
        app.game_dir_var.set("")
        assert pane._job is None and pane.photo is None          # nothing is drawn before the tab is shown
        app.notebook.select(app.picture_holder)                   # the Picture tab chosen
        root.update()
        assert app.picture_preview_live
        deadline = time.time() + 60
        while pane.photo is None and time.time() < deadline:
            root.update()
            time.sleep(0.05)
        assert pane.photo is not None
        assert fp.FALLBACK_NOTE in pane.note.cget("text")            # no folder: the kit's test picture
        # the Strength slider is the AI 4K Filter's
        app.set_sharp_picture_style("pixel-sharp")
        assert str(app.picture_strength_scale.cget("state")) == "disabled"
        app.set_sharp_picture_style("ai-4k")
        assert str(app.picture_strength_scale.cget("state")) == "normal"
        # the scene the worker runs is a plain module function holding no Tk object (picture kit v7)
        assert pane.scene is scene.preview_scene and pane.scene.__closure__ is None
        assert not hasattr(app, "_picture_preview_closing")              # v7 stops the pane itself on close
        # closing while a preview is being drawn: the pane stops itself and the worker just finishes
        app.set_sharp_picture_strength(30)
        deadline = time.time() + 5
        while pane._worker is None and time.time() < deadline:
            root.update()
            time.sleep(0.02)
        worker = pane._worker
        root.destroy()
        assert pane._closed
        if worker is not None:
            worker.join(120)
            assert not worker.is_alive()
    finally:
        with contextlib.suppress(tk.TclError):
            root.destroy()


# Closing the patcher while the preview is drawing, without numpy (as on CI), in a separate Python: with picture kit
# v6 the worker thread could hold the last reference to the pane's Tk objects, and Tcl aborts the whole process when
# one is freed off the main thread.
_CLOSE_MID_DRAW = r"""
import gc, json, pathlib, sys, threading, tkinter as tk
sys.modules["numpy"] = None                          # numpy blocked: the plain-Python preview
sys.path.insert(0, sys.argv[1])
import offline_vf2_patcher_gui as gui
import vf2_picture_preview
from picture_kit import filter_preview
assert filter_preview.np is None
started, release = threading.Event(), threading.Event()

def slow(folder):                                    # a Tk-free scene that is still drawing when the window closes
    started.set()
    release.wait(60)
    return None                                      # then the test picture, drawn in plain Python

vf2_picture_preview.preview_scene = slow
settings = pathlib.Path(sys.argv[2])
settings.write_text(json.dumps({}), encoding="utf-8")
gui.local_settings_path = lambda base_dir=None: settings
root = tk.Tk()
root.withdraw()
app = gui.VF2PatcherGUI(root)
pane = app.picture_preview
app.game_dir_var.set("X:/slow")
app.notebook.select(app.picture_holder)              # the Picture tab chosen: drawing starts
root.update()
if pane._job is not None:
    pane.frame.after_cancel(pane._job)
    pane._job = None
pane.draw()
assert started.wait(60)
worker = pane._worker
held = [c.cell_contents for c in worker._target.__closure__ or ()]
assert all(h is not pane and not hasattr(h, "tk") for h in held), held   # the worker holds no pane, no Tk object
del held
root.destroy()                                       # closed mid-draw
assert pane._closed
del pane, app, root
gc.collect()
release.set()                                        # the worker finishes after the window is gone
worker.join(120)
assert not worker.is_alive()
gc.collect()
print("survived")
"""


def test_closing_mid_draw_without_numpy_survives(tmp_path):
    pytest.importorskip("tkinter")
    import subprocess
    run = subprocess.run([sys.executable, "-c", _CLOSE_MID_DRAW, str(ROOT / "src"), str(tmp_path / "s.json")],
                         capture_output=True, text=True, timeout=300, cwd=str(tmp_path))
    if "display" in run.stderr.lower() and "survived" not in run.stdout:
        pytest.skip("no display available for Tk")
    assert run.returncode == 0 and run.stdout.strip().endswith("survived"), (run.returncode, run.stdout, run.stderr)
