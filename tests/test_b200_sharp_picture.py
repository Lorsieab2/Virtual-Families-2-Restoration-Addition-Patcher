"""Sharp Full Screen Picture (AI 4K Filter) (vf2sharp_b200.dll, runtime/native/b200sharp; a port of the Virtual Villagers
Fun Patcher's "VVFP Sharp Picture.dll" by way of the Virtual Families 1 Fun Patcher's vf1sharp.dll; the owner,
2026-11-26/27: its own filter, up to 3840x2160, 4x above twice the picture's size and a step-down on slow GPUs, black
bars or stretch, the same window size for every game; 2026-12-08: off by default and in Owner's Defaults).

Layers (nothing here starts the game; there is no live test):

* always: the row (off by default and in Owner's Defaults; Select All ticks it), the exporter's record (it needs Fix
  Vanilla Game Bugs too) and release scripts, the file the patcher writes beside the DLL ("Sharp Picture.ini", the
  picture kit's styles.ini_text: Style and Stretch), the command line, the GUI's Settings... window, Upscaling tab and
  presets, the guides, vf2outfits_b200.dll starting it before the
  SDL fixes, vf2fsmouse_b200.dll asking it for the picture's rectangle; the DLL's source holds no game address and
  writes only four import table entries; the filter files are the Virtual Villagers patcher's, byte for byte, and
  the shader with Pixel-Sharp and sharp_picture.h are the picture kit's (native/common), byte for byte;
* with the matrix's executables (VF2_B200_MATRIX_GLOB) or one B200 executable (VF2_SHARP_EXE): the frame proof
  (capstone-free, the DLL's own rule written again in Python) finds exactly one frame in every executable;
* with Visual Studio (VF2_VCVARS32), the game's SDL2.dll and pictures (VF2_VANILLA_GAME_DIR or
  work/vanilla_runtime_payload) and a B200 executable as well: the DLL builds with /W4 /WX, and
  sharp_picture_harness.c maps the executable, runs the game's OWN frame code with the real SDL2.dll and Direct3D
  on a hidden window, and compares the picture the companion drew on the GPU with the CPU reference (vv4k_filters.c)
  in the game's 1024x768 window, a screen-size window and after the step-down; bar clicks, vf2fsmouse_b200.dll's
  mapping, and one more caller of the SDL_UpdateTexture thunk installing nothing.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native" / "b200sharp"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import offline_vf2_patcher as patcher  # noqa: E402

SOURCE = (NATIVE / "b200sharp.c").read_text(encoding="utf-8")
OUTFITS = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
MOUSE = (RUNTIME / "native" / "b200fsmouse" / "b200fsmouse.cpp").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
# The Virtual Villagers Fun Patcher's filter files (its native/vvfp_sharp_picture), LF line ends.
VV_FILES = {
    "vv4k_filters.c": "453FA2A4CF9CB35A2B2548CEBCC7433F5700841DF96EE2D516F6EA48FF7A9403",
    "vv4k_filters.h": "967B3515C2BF3E565D96EEB2CA7109D9D1DAD8CBBC7238D3C26CF0BF0BEC9735",
}
# The picture kit's native side (unchanged since v5 through kit v7, the Fish and Plant Tycoon Fix Patcher's
# feat/picture-options at b1f334e, in
# native/common at the repository's top; the owner, 2026-12-09: "all chats need to coordinate so they have the same
# upscaling implementation, code etc!!!"), CRLF read as LF. Its shader is the Virtual Villagers patcher's with the
# pixel_sharp entry and v5's Strength (fit_columns mixes Pixel-Sharp from the frame on s1) added.
# src/picture_kit/SHA256SUMS pins them too (tests/test_picture_kit.py).
COMMON = ROOT / "native" / "common"
FP_FILES = {
    "sharp_picture.hlsl": "ABF7192265DADE7783143013C1CD8442367466A1E46DF762CFFB5031F3371618",
    "sharp_picture.h": "171E5BA4122D9490B9B1DF12CB4F373840B5B1C201353533ADBAB6CA8967C24A",
    "upscaled_art.hlsl": "D91CA0E48A1102E579565F5C10B94F1758879CE6C707409403B52E4E661256F6",
    "upscaled_art.h": "E8C536B29154F7C709032A39CA7AA11A6F7AC480628818FE12DA5495BBFAA418",
}
ROW_ID = "sharp_picture"
FRAME_NAMES = ("SDL_UpdateTexture", "SDL_RenderClear", "SDL_RenderCopy", "SDL_RenderPresent")


def exporter():
    import export_offline_patch_bundle as ex
    return ex


def row() -> dict:
    return next(s for s in exporter().SETTINGS if s["id"] == ROW_ID)


# ===================================================================== the row and the exporter
def test_the_row_is_off_by_default_and_names_its_need():
    r = row()
    assert r["label"] == "Sharp Full Screen Picture (AI 4K Filter)"
    assert r["default"] is False and r["category"] == "optional"
    for bold in ("**Needs Fix Vanilla Game Bugs**", "**Not yet seen in a running game**",
                 "**If the graphics card cannot run it, the game draws its picture as before.**"):
        assert bold in r["description"]
    assert "3840x2160" in r["description"] and "1024x768" in r["description"]


def test_off_in_default_patches_on_in_owners_defaults_select_all_ticks_it():
    # the owner, 2026-12-08: "Turn the 4k filter off in defaults and in owners defaults for all games please. But
    # keep the big windows patch"; 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter."
    import offline_vf2_patcher_gui as gui
    assert ROW_ID not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS and ROW_ID not in gui.SELECT_ALL_OFF_SETTING_IDS
    setting = patcher.PatchSetting(id=ROW_ID, label="x", description="d", default=False, category="optional")
    fix = patcher.PatchSetting(id="fix_vanilla_game_bugs", label="x", description="d", default=True,
                               category="optional")
    assert gui.owners_default_selection({ROW_ID: setting, fix.id: fix}) == {ROW_ID, fix.id}
    assert row()["default"] is False
    assert "Off by default; Owner's Defaults and Select All tick it." in row()["description"]


def test_the_exporters_record_needs_both_settings(tmp_path):
    ex = exporter()
    assert ex.sharp_picture_asset_patches(tmp_path, None, {}) == []          # no Outfit Pictures loader: no record
    with pytest.raises(ValueError, match="--sharp-picture-dll"):
        ex.sharp_picture_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    bad = tmp_path / "other.dll"
    bad.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        ex.sharp_picture_asset_patches(tmp_path, bad, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def sharp_picture_asset_patches("):source.index("def same_sex_marriage_post_asset")]
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs", "sharp_picture"]' in body
    assert 'b"B200SharpPicture_TestPicture" in data' in body                  # the test build is refused
    run = source[source.index("asset_patches.extend(sdl_fixes_asset_patches("):]
    assert run.index("sharp_picture_asset_patches(") < 400
    assert '"--sharp-picture-dll"' in source


def test_the_release_scripts_build_and_pass_it():
    ps1 = (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert '"build_b200fsmouse.bat", "build_b200sharp.bat"' in ps1
    bundle = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--sharp-picture-dll", args.sharp_picture_dll)' in bundle
    assert 'ROOT / "runtime" / "build" / "vf2sharp_b200.dll"' in bundle


# ===================================================================== the patcher's fit file
def _output(tmp_path, dll=True):
    folder = tmp_path / "out" / patcher.SKIN_TONES_FOLDER
    folder.mkdir(parents=True)
    if dll:
        (folder / patcher.SHARP_PICTURE_DLL).write_bytes(b"MZ")
    return tmp_path / "out", folder / patcher.SHARP_PICTURE_INI


def test_the_patcher_writes_the_fit_beside_the_dll(tmp_path):
    out, target = _output(tmp_path)
    log: list = []
    assert patcher.SHARP_PICTURE_INI == "Sharp Picture.ini"
    patcher.write_sharp_picture_fit(Namespace(sharp_picture_fit="stretch"), out, {ROW_ID}, log)
    assert target.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=ai-4k\r\nStretch=1\r\nStrength=50\r\n"
    assert log[-1]["kind"] == "sharp_picture_fit" and log[-1]["fit"] == "stretch" and log[-1]["style"] == "ai-4k"
    assert patcher.read_sharp_picture_fit(out) == "stretch" and patcher.read_sharp_picture_style(out) == "ai-4k"
    # not given: the folder's own choices are kept; none at all: the AI 4K Filter with black bars
    patcher.write_sharp_picture_fit(Namespace(sharp_picture_style="pixel-sharp"), out, {ROW_ID}, log, kept="stretch")
    assert target.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=pixel-sharp\r\nStretch=1\r\nStrength=50\r\n"
    patcher.write_sharp_picture_fit(Namespace(), out, {ROW_ID}, log, kept="stretch", kept_style="pixel-sharp")
    assert target.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=pixel-sharp\r\nStretch=1\r\nStrength=50\r\n"
    target.unlink()
    patcher.write_sharp_picture_fit(Namespace(), out, {ROW_ID}, log)
    assert target.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=ai-4k\r\nStretch=0\r\nStrength=50\r\n"
    assert patcher.read_sharp_picture_fit(out) == "bars"
    # the bytes are the picture kit's, for every style, with the comment naming the Upscaling tab
    from picture_kit import styles
    assert patcher.SHARP_PICTURE_STYLES == ("ai-4k", "pixel-sharp")
    for style in patcher.SHARP_PICTURE_STYLES:
        patcher.write_sharp_picture_fit(Namespace(sharp_picture_style=style), out, {ROW_ID}, log)
        assert target.read_bytes() == styles.ini_text(style, False).replace(b"(the Picture tab)", b"(the Upscaling tab)")
        assert patcher.read_sharp_picture_style(out) == style
    # Upscaled Art is held (the owner, 2026-12-09: "hold on the upscale work until I say so"): a folder that has it gets the AI 4K Filter
    target.write_bytes(styles.ini_text("upscaled-art", True))
    assert patcher.read_sharp_picture_style(out) == "ai-4k"
    patcher.write_sharp_picture_fit(Namespace(), out, {ROW_ID}, log, kept=patcher.read_sharp_picture_fit(out),
                                    kept_style=patcher.read_sharp_picture_style(out))
    assert target.read_bytes() == patcher.sharp_picture_ini_text("stretch", "ai-4k")
    with pytest.raises(patcher.PatchError):
        patcher.sharp_picture_style_for(Namespace(sharp_picture_style="upscaled-art"))
    # the AI 4K Filter's Strength (picture kit v5; the owner, 2026-12-09: "50% strength 4k filter"): given, kept, 50
    assert patcher.read_sharp_picture_strength(out) == 50
    patcher.write_sharp_picture_fit(Namespace(sharp_picture_strength=75), out, {ROW_ID}, log)
    assert target.read_bytes() == patcher.sharp_picture_ini_text("bars", "ai-4k", 75) and b"\r\nStrength=75\r\n" in target.read_bytes()
    assert log[-1]["strength"] == 75 and patcher.read_sharp_picture_strength(out) == 75
    patcher.write_sharp_picture_fit(Namespace(), out, {ROW_ID}, log, kept_strength=patcher.read_sharp_picture_strength(out))
    assert b"\r\nStrength=75\r\n" in target.read_bytes()                              # kept
    patcher.write_sharp_picture_fit(Namespace(sharp_picture_strength=0), out, {ROW_ID}, log, kept_strength=75)
    assert b"\r\nStrength=0\r\n" in target.read_bytes() and patcher.read_sharp_picture_strength(out) == 0
    target.write_bytes(target.read_bytes().replace(b"Strength=0", b"Strength=33"))         # off the steps: 50
    assert patcher.read_sharp_picture_strength(out) == 50
    target.write_bytes(styles.ini_text("ai-4k", False).replace(b"Strength=50\r\n", b""))   # an older file: none
    assert patcher.read_sharp_picture_strength(out) is None
    for bad in (-5, 101, 33, True, "50"):
        with pytest.raises(patcher.PatchError):
            patcher.sharp_picture_strength_for(Namespace(sharp_picture_strength=bad))
    # the row off: the file is taken out with the DLL
    patcher.write_sharp_picture_fit(Namespace(sharp_picture_fit="stretch"), out, {"revive"}, log)
    assert not target.exists() and log[-1]["status"] == "removed"
    assert patcher.read_sharp_picture_fit(out) is None and patcher.read_sharp_picture_fit(None) is None


def test_an_older_fit_file_is_read_once_and_replaced(tmp_path):
    out, target = _output(tmp_path)
    old = target.parent / patcher.OLD_SHARP_PICTURE_INI
    old.write_bytes(b"[SharpPicture]\r\nFit=stretch\r\n")
    assert patcher.read_sharp_picture_fit(out) == "stretch"
    patcher.write_sharp_picture_fit(Namespace(), out, {ROW_ID}, [], kept=patcher.read_sharp_picture_fit(out))
    assert not old.exists() and target.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=ai-4k\r\nStretch=1\r\nStrength=50\r\n"


def test_without_the_dll_nothing_is_written_and_a_bad_fit_is_refused(tmp_path):
    out, target = _output(tmp_path, dll=False)
    patcher.write_sharp_picture_fit(Namespace(sharp_picture_fit="stretch"), out, {ROW_ID}, [])
    assert not target.exists()
    with pytest.raises(patcher.PatchError):
        patcher.sharp_picture_fit_for(Namespace(sharp_picture_fit="wide"))
    with pytest.raises(patcher.PatchError):
        patcher.sharp_picture_style_for(Namespace(sharp_picture_style="blurry"))
    parser = patcher.build_parser()
    base = ["apply", "--game-dir", "C:/Game", "--manifest", "m.json"]
    assert parser.parse_args(base + ["--sharp-picture-fit", "stretch"]).sharp_picture_fit == "stretch"
    assert parser.parse_args(base).sharp_picture_fit is None
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--sharp-picture-fit", "wide"])
    assert parser.parse_args(base + ["--sharp-picture-style", "pixel-sharp"]).sharp_picture_style == "pixel-sharp"
    assert parser.parse_args(base).sharp_picture_style is None
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--sharp-picture-style", "blurry"])
    assert parser.parse_args(base + ["--sharp-picture-strength", "25"]).sharp_picture_strength == 25
    assert parser.parse_args(base).sharp_picture_strength is None
    with pytest.raises(SystemExit):
        parser.parse_args(base + ["--sharp-picture-strength", "strong"])


def _bundle(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    original = b"\x00\x01\x03\x04"
    (game / "Virtual Families 2.exe").write_bytes(original)
    payload = tmp_path / "payload"
    payload.mkdir()
    dll = b"MZ stand-in Sharp Picture DLL"
    (payload / "vf2sharp_b200.dll").write_bytes(dll)
    manifest = {
        "manifest_version": 1,
        "name": "sharp picture test",
        "settings": [{"id": ROW_ID, "label": "Sharp", "default": False, "category": "optional"},
                     {"id": "fix_vanilla_game_bugs", "label": "Fix", "default": True, "category": "optional"}],
        "target_files": [{"path": "Virtual Families 2.exe", "sha256": hashlib.sha256(original).hexdigest(),
                          "size": len(original)}],
        "patches": [],
        "asset_patches": [{"file_path": "Virtual Families 2 Patcher Files/vf2sharp_b200.dll",
                           "source_path": "payload/vf2sharp_b200.dll",
                           "source_sha256": hashlib.sha256(dll).hexdigest(), "source_size": len(dll),
                           "overwrite_existing": True, "allow_missing_target": True, "remove_when_disabled": True,
                           "requires": ["fix_vanilla_game_bugs", ROW_ID]},
                          # always on, so an apply without Fix Vanilla Game Bugs still has a patch to make
                          {"file_path": "other.txt", "source_path": "payload/other.txt",
                           "source_sha256": hashlib.sha256(b"other").hexdigest(), "source_size": 5,
                           "overwrite_existing": True, "allow_missing_target": True}],
    }
    (payload / "other.txt").write_bytes(b"other")
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return game, path


def _apply(*argv):
    args = patcher.build_parser().parse_args(["apply", *argv])
    assert args.func(args) == 0
    return args


def test_an_apply_writes_keeps_and_removes_the_fit(tmp_path):
    game, manifest = _bundle(tmp_path)
    ini = game / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest), "--disable-all",
           "--enable", f"{ROW_ID},fix_vanilla_game_bugs", "--sharp-picture-fit", "stretch",
           "--sharp-picture-style", "pixel-sharp", "--sharp-picture-strength", "80")
    assert ini.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=pixel-sharp\r\nStretch=1\r\nStrength=80\r\n"
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest), "--disable-all",
           "--enable", f"{ROW_ID},fix_vanilla_game_bugs")
    assert ini.read_bytes() == b"; Written by the patcher for Sharp Full Screen Picture (the Upscaling tab).\r\n[Sharp Picture]\r\nStyle=pixel-sharp\r\nStretch=1\r\nStrength=80\r\n"          # kept
    with pytest.raises(patcher.PatchError):                       # off the steps: refused before anything is written
        _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest), "--disable-all",
               "--enable", f"{ROW_ID},fix_vanilla_game_bugs", "--sharp-picture-strength", "33")
    assert b"\r\nStrength=80\r\n" in ini.read_bytes()
    _apply("--output-dir", str(game), "--manifest", str(manifest), "--disable-all",
           "--enable", ROW_ID)                     # reconfiguring the patched folder without Fix Vanilla Game Bugs
    assert not ini.exists() and not (ini.parent / patcher.SHARP_PICTURE_DLL).exists()


# ===================================================================== the GUI
def test_the_gui_keeps_the_fit_and_passes_it(tmp_path):
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "patcher_local_settings.json"
    path.write_text(json.dumps({"vanilla_game_dir": "C:/Game"}), encoding="utf-8")
    assert gui.load_saved_upscaling_fit(path) == "off"
    gui.save_saved_upscaling_fit("stretch", path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["upscaling_fits"] == {"vf2": "stretch"} and saved["vanilla_game_dir"] == "C:/Game"
    assert gui.load_saved_upscaling_fit(path) == "stretch"
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", sharp_picture_fit="stretch")
    assert args.sharp_picture_fit == "stretch"
    assert gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json").sharp_picture_fit is None
    # the Upscaling tab's style, the same way
    assert gui.load_saved_sharp_picture_style(path) == "ai-4k"
    gui.save_saved_sharp_picture_style("pixel-sharp", path)
    assert gui.load_saved_sharp_picture_style(path) == "pixel-sharp"
    assert json.loads(path.read_text(encoding="utf-8"))["upscaling_fits"] == {"vf2": "stretch"}
    path.write_text(json.dumps({"sharp_picture_style": "blurry"}), encoding="utf-8")
    assert gui.load_saved_sharp_picture_style(path) == "ai-4k"
    path.write_text(json.dumps({"sharp_picture_style": "upscaled-art"}), encoding="utf-8")   # held: not offered
    assert gui.load_saved_sharp_picture_style(path) == "ai-4k"
    gui.save_saved_sharp_picture_style("upscaled-art", path)
    assert json.loads(path.read_text(encoding="utf-8"))["sharp_picture_style"] == "ai-4k"
    args = gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", sharp_picture_style="pixel-sharp")
    assert args.sharp_picture_style == "pixel-sharp"
    assert gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json").sharp_picture_style is None
    # and the AI 4K Filter's Strength: 50 when none is kept, to the nearest 5 within 0..100
    assert gui.load_saved_sharp_picture_strength(path) == 50
    gui.save_saved_sharp_picture_strength(35, path)
    assert gui.load_saved_sharp_picture_strength(path) == 35
    assert json.loads(path.read_text(encoding="utf-8"))["sharp_picture_style"] == "ai-4k"     # every other key kept
    for value, want in ((37, 35), (38, 40), (-10, 0), (250, 100), ("x", 50), (None, 50)):
        assert gui.picture_strength(value) == want, value
    path.write_text(json.dumps({"sharp_picture_strength": 33}), encoding="utf-8")
    assert gui.load_saved_sharp_picture_strength(path) == 50
    assert gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json", sharp_picture_strength=70
                                     ).sharp_picture_strength == 70
    assert gui.build_apply_namespace(game_dir="C:/Game", manifest="m.json").sharp_picture_strength is None


def test_the_picture_size_setting_and_the_old_keys(tmp_path):
    """Picture size is kept as "upscaling_fits" {"vf2": "off" | "stretch"} (the key every patcher shares); an older
    file's "sharp_picture_fit" is read: "stretch" is Stretch to Screen, "bars" (black bars) is Off."""
    import offline_vf2_patcher_gui as gui
    path = tmp_path / "s.json"
    assert gui.load_saved_upscaling_fit(path) == "off"                        # no file: Off
    for old, fit in (("stretch", "stretch"), ("bars", "off"), ("wide", "off"), (None, "off")):
        path.write_text(json.dumps({"sharp_picture_fit": old, "sharp_picture_style": "pixel-sharp"}), encoding="utf-8")
        assert gui.load_saved_upscaling_fit(path) == fit, old
    gui.save_saved_upscaling_fit("stretch", path)                             # the old key goes, the others stay
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "sharp_picture_fit" not in data and data["sharp_picture_style"] == "pixel-sharp"
    assert data["upscaling_fits"] == {"vf2": "stretch"}
    gui.save_saved_upscaling_fit("bars", path)
    assert json.loads(path.read_text(encoding="utf-8"))["upscaling_fits"] == {"vf2": "off"}
    for saved, fit in (({"vf2": "bars"}, "off"), ({"vf2": "nope"}, "off"), ({}, "off"), ("stretch", "stretch"),
                       ({"vf2": "stretch"}, "stretch"), ({"vf1": "stretch"}, "off")):
        path.write_text(json.dumps({"upscaling_fits": saved, "sharp_picture_fit": "stretch"}), encoding="utf-8")
        assert gui.load_saved_upscaling_fit(path) == fit, saved                # the new key wins over the old one


@pytest.mark.parametrize("filter_on, fit, ships, style, patcher_fit", [
    (False, "off", False, None, "bars"),                  # nothing installed
    (False, "stretch", True, "pixel-sharp", "stretch"),   # the plain game picture stretched (Style=pixel-sharp)
    (True, "off", True, "chosen", "bars"),                # the filter keeping the picture's shape (Stretch=0)
    (True, "stretch", True, "chosen", "stretch"),         # the filter, stretched (Stretch=1)
])
def test_the_four_builds(filter_on, fit, ships, style, patcher_fit):
    import offline_vf2_patcher_gui as gui
    assert gui.upscaling_companion_needed(filter_on, fit) is ships
    for chosen in ("ai-4k", "pixel-sharp"):
        assert gui.upscaling_style(filter_on, chosen) == (chosen if style == "chosen" else "pixel-sharp")
    assert gui.upscaling_patcher_fit(fit) == patcher_fit
    if ships:
        text = patcher.sharp_picture_ini_text(gui.upscaling_patcher_fit(fit), gui.upscaling_style(filter_on, "ai-4k"))
        stretch = b"1" if fit == "stretch" else b"0"
        style_bytes = b"ai-4k" if filter_on else b"pixel-sharp"
        assert b"\r\nStyle=" + style_bytes + b"\r\nStretch=" + stretch + b"\r\nStrength=50\r\n" in text


def _gui_app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    app = gui.VF2PatcherGUI(root)
    rows = [{"id": ROW_ID, "label": "Sharp Full Screen Picture (AI 4K Filter)", "description": "d",
             "default": False, "category": "optional"},
            {"id": "fix_vanilla_game_bugs", "label": "Fix Vanilla Game Bugs", "description": "d", "default": True,
             "category": "optional"}]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "manifest_version": 1, "settings": rows,
        # its DLL needs both; Fix Vanilla Game Bugs has records of its own (as in the real manifest)
        "asset_patches": [{"file_path": "x.dll", "source_path": "x.dll", "requires": ["fix_vanilla_game_bugs", ROW_ID]},
                          {"file_path": "y.dll", "source_path": "y.dll", "requires": ["fix_vanilla_game_bugs"]}],
    }), encoding="utf-8")
    app.manifest_var.set(str(manifest))
    app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
    assert app.load_manifest_settings()
    return gui, root, app


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def test_the_upscaling_tab_and_the_presets(tmp_path, monkeypatch):
    """The Upscaling tab, as the Virtual Villagers Fun Patcher's: its intro, Picture size (Off or Stretch to Screen,
    with its "?"), the AI 4K Filter's switch (the row's tick, with its "?") and note, the two styles and the Strength,
    an empty place for HD art, and the preview. The row is not on the Patches tab and has no Settings window. Default
    Patches: the filter off, Picture size Off; Owner's Defaults: the filter on at Strength 50, Picture size Off (the
    owner, 2026-12-12: "i want stretch to screen off in owners defaults"); Select All: the filter on, Picture size Off;
    Deselect All: both off."""
    gui, root, app = _gui_app(tmp_path, monkeypatch)
    try:
        saved = lambda: json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))  # noqa: E731
        tab = app.picture_holder
        assert app.notebook.tab(tab, "text") == "Upscaling"
        preview = set(_walk(app.picture_preview.frame))
        hd_row = set(_walk(app.upscaling_hd_frame))
        radios = [w for w in _walk(tab) if w.winfo_class() == "TRadiobutton" and w not in preview | hd_row]
        assert [r.cget("text") for r in radios] == [gui.UPSCALING_FIT_OFF, gui.UPSCALING_FIT_STRETCH] + \
            [label for _value, label, _about in gui.PICTURE_STYLES]
        assert list(app.picture_style_radios) == ["ai-4k", "pixel-sharp"]          # Upscaled Art is held
        texts = [w.cget("text") for w in _walk(tab) if w.winfo_class() == "TLabel"]
        for words in (gui.UPSCALING_TAB_INTRO, gui.UPSCALING_FIT_LABEL, gui.UPSCALING_FILTER_NOTE):
            assert words in texts, words
        checks = [w for w in _walk(tab) if w.winfo_class() == "TCheckbutton"]
        assert [c.cget("text") for c in checks] == [gui.UPSCALING_FILTER_LABEL]
        assert str(checks[0].cget("variable")) == str(app.setting_vars[ROW_ID])
        assert {"sharp_picture_fit", ROW_ID, "picture_tab"} <= app.help_keys
        # HD Graphics (Disabled / 2x / 4x) in HD art's place (tests/test_b200_hd_renderer.py has the rest)
        assert [w.cget("text") for w in _walk(app.upscaling_hd_frame) if w.winfo_class() == "TRadiobutton"] == \
            [label for _value, label in gui.PICTURE_HD_CHOICES]
        # not on the Patches tab, no Settings window
        assert not hasattr(app, "open_sharp_picture_settings")
        assert [row.setting_id for row in app.settings_rows.rows if row.kind == "setting"] == ["fix_vanilla_game_bugs"]
        assert ROW_ID not in gui.SETTINGS_IMPORTANT_ENDINGS
        # the switch: style and Strength grayed out while it is off; Picture size never
        app.select_default_settings()
        assert not app.setting_vars[ROW_ID].get() and app.upscaling_fit == "off"
        assert all(r.instate(["disabled"]) for r in radios[2:]) and str(app.picture_strength_scale.cget("state")) == "disabled"
        assert not any(r.instate(["disabled"]) for r in radios[:2])
        checks[0].invoke()
        assert app.setting_vars[ROW_ID].get() and app.setting_vars["fix_vanilla_game_bugs"].get()
        assert not any(r.instate(["disabled"]) for r in radios) and str(app.picture_strength_scale.cget("state")) == "normal"
        radios[1].invoke()                                                       # Stretch to Screen, saved at once
        assert app.upscaling_fit == "stretch" and saved()["upscaling_fits"] == {"vf2": "stretch"}
        checks[0].invoke()                                                       # the filter off: the fit stays
        assert not app.setting_vars[ROW_ID].get() and app.upscaling_fit == "stretch"
        radios[0].invoke()
        assert app.upscaling_fit == "off" and saved()["upscaling_fits"] == {"vf2": "off"}
        checks[0].invoke()
        # the Upscaling tab's Strength slider (the AI 4K Filter's), 0 to 100 in steps of 5, its number beside it
        app.set_sharp_picture_style("pixel-sharp")
        scale = app.picture_strength_scale
        assert (float(scale.cget("from")), float(scale.cget("to")), float(scale.cget("resolution"))) == (0, 100, 5)
        assert gui.PICTURE_STRENGTH_LABEL == "Strength: lower keeps the original pixel art; higher is smoother (more AI look)"
        assert app.picture_strength_var.get() == 50 and app.picture_strength_number.cget("text") == "50"
        assert str(scale.cget("state")) == "disabled"                  # the AI 4K Filter's: grayed with Pixel-Sharp
        app.set_sharp_picture_style("ai-4k")
        assert str(scale.cget("state")) == "normal"
        scale.set(85)
        root.update()
        assert app.sharp_picture_strength == 85 and app.picture_strength_number.cget("text") == "85"
        assert saved()["sharp_picture_strength"] == 85
        app.set_sharp_picture_style("upscaled-art")
        assert app.sharp_picture_style == "ai-4k"
        # the presets
        app.set_sharp_picture_style("pixel-sharp")
        app.set_upscaling_fit("stretch")
        app.select_owners_default_settings()                # ticks it: the AI 4K Filter at 50, Picture size Off
        assert app.setting_vars[ROW_ID].get() and app.upscaling_fit == "off"
        assert app.sharp_picture_style == "ai-4k" and app.sharp_picture_strength == 50
        assert app.picture_strength_var.get() == 50
        assert app.setting_vars["fix_vanilla_game_bugs"].get()                 # Big Game Window stays on
        assert app.upscaling_build({ROW_ID, "fix_vanilla_game_bugs"})[1:] == ("ai-4k", "bars")
        assert app.picture_hd() == 4                                           # HD Graphics 4x (Owner's Defaults)
        app.set_upscaling_fit("stretch")
        app.set_sharp_picture_style("pixel-sharp")
        app.set_sharp_picture_strength(10)
        app.select_default_settings()
        assert not app.setting_vars[ROW_ID].get() and app.upscaling_fit == "off"
        assert app.sharp_picture_style == "ai-4k" and app.sharp_picture_strength == 50
        assert app.picture_hd() == 0                                           # HD Graphics Disabled
        app.set_upscaling_fit("stretch")
        app.select_all_settings()
        assert app.setting_vars[ROW_ID].get() and app.upscaling_fit == "off"
        app.set_upscaling_fit("stretch")
        app.clear_all_settings()
        assert not app.setting_vars[ROW_ID].get() and app.upscaling_fit == "off"
        assert app.upscaling_fit_var.get() == "off"
    finally:
        root.destroy()


@pytest.mark.parametrize("filter_on, fit, installed, style, patcher_fit", [
    (False, "off", False, "pixel-sharp", "bars"),
    (False, "stretch", True, "pixel-sharp", "stretch"),
    (True, "off", True, "ai-4k", "bars"),
    (True, "stretch", True, "ai-4k", "stretch"),
])
def test_the_window_hands_the_four_builds_to_the_patcher(tmp_path, monkeypatch, filter_on, fit, installed, style,
                                                         patcher_fit):
    """What Enable/Disable Patches applies for each combination: Stretch to Screen without the filter adds Sharp Full
    Screen Picture to the patch only (its tick stays off) with Style=pixel-sharp."""
    gui, root, app = _gui_app(tmp_path, monkeypatch)
    try:
        app.select_default_settings()
        app.setting_vars[ROW_ID].set(filter_on)
        app.set_upscaling_fit(fit)
        ticked = {s for s, v in app.setting_vars.items() if v.get()}
        selected, got_style, got_fit = app.upscaling_build(ticked)
        assert (ROW_ID in selected, got_style, got_fit) == (installed, style, patcher_fit)
        assert app.setting_vars[ROW_ID].get() is filter_on                      # the saved tick is untouched
        monkeypatch.setattr(app, "_ensure_manifest_settings_loaded", lambda: True)
        captured = {}

        def capture(**kwargs):                     # what start_apply hands the patcher; nothing runs
            captured.update(kwargs)
            raise gui.patcher.PatchError("stop here")
        monkeypatch.setattr(gui, "build_apply_namespace", capture)
        app.start_apply(dry_run=True)
        assert (ROW_ID in captured["selected_settings"], captured["sharp_picture_style"],
                captured["sharp_picture_fit"]) == (installed, style, patcher_fit)
    finally:
        root.destroy()


NOTE = "Stretch to Screen needs Fix Vanilla Game Bugs (Patches tab)."
FALLBACK = ("Picture size: Off for this patch. Stretch to Screen needs Fix Vanilla Game Bugs, which is not ticked "
            "(the Patches tab).")


def test_stretch_is_grayed_out_while_fix_vanilla_game_bugs_is_off(tmp_path, monkeypatch):
    """Stretch to Screen without the filter installs vf2sharp_b200.dll, which needs Fix Vanilla Game Bugs (the owner,
    2026-12-12: an option that needs a patch that is off is grayed out with a short note, and the build treats Picture
    size as Off). The buttons show Off, the saved choice stays Stretch to Screen, and ticking the patch brings it back;
    it follows the Patches tab and the filter's switch live."""
    gui, root, app = _gui_app(tmp_path, monkeypatch)
    try:
        saved = lambda: json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))  # noqa: E731
        off, stretch = app.upscaling_fit_buttons
        note = app.upscaling_stretch_note
        app.select_default_settings()
        app.upscaling_fit_var.set("stretch")
        stretch.invoke()                                                         # Stretch to Screen chosen and saved
        assert app.upscaling_fit == "stretch" and saved()["upscaling_fits"] == {"vf2": "stretch"}
        assert not stretch.instate(["disabled"]) and note.winfo_manager() == ""
        assert app.upscaling_fallback_message() is None
        app.setting_vars["fix_vanilla_game_bugs"].set(False)                     # unticked on the Patches tab
        assert stretch.instate(["disabled"]) and not off.instate(["disabled"])
        assert note.cget("text") == NOTE and note.winfo_manager() == "pack"
        assert app.upscaling_fit_var.get() == "off"                              # Off is shown ...
        assert app.upscaling_fit == "stretch" and saved()["upscaling_fits"] == {"vf2": "stretch"}  # ... choice kept
        assert app.upscaling_effective_fit() == "off" and app.upscaling_preview_settings()[2] is False
        assert app.upscaling_fallback_message() == FALLBACK
        assert not app.setting_vars["fix_vanilla_game_bugs"].get()               # never ticked by itself
        app.setting_vars["fix_vanilla_game_bugs"].set(True)                      # ticked again: Stretch to Screen back
        assert not stretch.instate(["disabled"]) and note.winfo_manager() == ""
        assert app.upscaling_fit_var.get() == "stretch" and app.upscaling_effective_fit() == "stretch"
        # the filter's switch ticks what it needs, so Stretch to Screen is never grayed out with the filter on
        app.setting_vars["fix_vanilla_game_bugs"].set(False)
        assert stretch.instate(["disabled"])
        app.setting_vars[ROW_ID].set(True)
        assert app.setting_vars["fix_vanilla_game_bugs"].get() and not stretch.instate(["disabled"])
        # Off chosen: Stretch to Screen is still grayed out (with its note) while the patch is off
        app.setting_vars[ROW_ID].set(False)
        off.invoke()
        app.setting_vars["fix_vanilla_game_bugs"].set(False)
        assert stretch.instate(["disabled"]) and note.cget("text") == NOTE
        assert app.upscaling_fit == "off" and app.upscaling_fallback_message() is None
        assert gui.UPSCALING_STRETCH_NEEDS_NOTE in gui.UPSCALING_TEXTS           # with the tab's other window text
    finally:
        root.destroy()


def test_stretch_without_fix_vanilla_game_bugs_builds_with_off(tmp_path, monkeypatch):
    """The build never fails over it: with Fix Vanilla Game Bugs off it uses Picture size Off (nothing installed),
    says so in the log, and never ticks the other patch."""
    gui, root, app = _gui_app(tmp_path, monkeypatch)
    try:
        app.clear_all_settings()
        app.set_upscaling_fit("stretch")
        selected, _style, fit = app.upscaling_build(set())
        assert ROW_ID not in selected and "fix_vanilla_game_bugs" not in selected and fit == "bars"
        assert not hasattr(gui, "UPSCALING_STRETCH_NEEDS")                       # the old refusal is gone
        monkeypatch.setattr(app, "_ensure_manifest_settings_loaded", lambda: True)
        captured = {}
        monkeypatch.setattr(gui, "build_apply_namespace", lambda **kwargs: captured.update(kwargs) or
                            Namespace(**kwargs))
        monkeypatch.setattr(app, "_run_worker", lambda *a, **k: None)
        logged = []
        monkeypatch.setattr(app, "_append_log", logged.append)
        app.start_apply(dry_run=True)
        assert ROW_ID not in captured["selected_settings"] and captured["sharp_picture_fit"] == "bars"
        assert FALLBACK + "\n" in logged
        assert not app.setting_vars["fix_vanilla_game_bugs"].get() and app.upscaling_fit == "stretch"
        app.set_upscaling_fit("off")
        assert ROW_ID not in app.upscaling_build(set())[0] and app.upscaling_fallback_message() is None
    finally:
        root.destroy()


def test_the_command_line_says_off_when_the_filter_is_inactive(tmp_path, capsys):
    """The command line: --sharp-picture-fit stretch with Sharp Full Screen Picture enabled but Fix Vanilla Game Bugs
    off builds (the filter selected but inactive: nothing of it installed, so the picture keeps its shape), and the
    log says so in plain words."""
    game, manifest = _bundle(tmp_path)
    ini = game / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest), "--disable-all",
           "--enable", ROW_ID, "--sharp-picture-fit", "stretch")
    line = patcher.PICTURE_SIZE_OFF_NOTE.format(needs="Fix")             # the bundle's short label
    assert line in capsys.readouterr().out
    assert not ini.exists() and not (ini.parent / patcher.SHARP_PICTURE_DLL).exists()
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest), "--disable-all",
           "--enable", f"{ROW_ID},fix_vanilla_game_bugs", "--sharp-picture-fit", "stretch")
    assert line not in capsys.readouterr().out and b"\r\nStretch=1\r\n" in ini.read_bytes()


def test_the_guides():
    data = json.loads((ROOT / "src" / "vf2_how_to_use.json").read_text(encoding="utf-8"))["controls"]
    assert data[ROW_ID]["setting"] is True and data["sharp_picture_fit"]["title"] == "Picture size"
    assert any("Fix Vanilla Game Bugs" in line for line in data[ROW_ID]["guide"])
    assert any("Off by default; Owner's Defaults and Select All tick it." in line for line in data[ROW_ID]["guide"])
    assert any("Sharp Full Screen Picture is on (AI 4K Filter at 50, black bars)." in line
               for line in data["owners_defaults"]["guide"])
    text = json.dumps(data[ROW_ID]) + json.dumps(data["picture_tab"]) + json.dumps(data["picture_maker"])
    assert "Upscaled Art" not in text and "waifu2x" not in text                 # held: not offered
    assert "Settings..." not in json.dumps(data[ROW_ID]) + json.dumps(data["picture_tab"]) + \
        json.dumps(data["sharp_picture_fit"])                                    # no Settings window any more
    assert any("Pixel-Sharp" in line for line in data["picture_tab"]["guide"])
    assert any("lower keeps the original pixel art; higher is smoother (more AI look)" in line
               for line in data["picture_tab"]["guide"])
    assert any("Picture size: Off (the game keeps its own shape) or Stretch to Screen" in line
               for line in data["picture_tab"]["guide"])
    assert any(line.startswith("Its switch is on the Upscaling tab") for line in data[ROW_ID]["guide"])
    assert (ROOT / "work" / "vf2_how_to_use.json").read_bytes().replace(b"\r\n", b"\n") == \
        (ROOT / "src" / "vf2_how_to_use.json").read_bytes().replace(b"\r\n", b"\n")


# ===================================================================== the companions that start it and ask it
def test_the_outfit_pictures_dll_starts_it_first():
    startup = OUTFITS[OUTFITS.index('extern "C" __declspec(dllexport) void __cdecl B200Outfits_Startup() {'):]
    startup = startup[:startup.index("\n}\n")]
    sharp = 'StartFixCompanion(L"vf2sharp_b200.dll", "B200SharpPicture_Startup");'
    assert startup.count(sharp) == 1
    assert startup.index(sharp) < startup.index('StartFixCompanion(L"vf2winrestore_b200.dll"')
    assert startup.index(sharp) < startup.index('StartFixCompanion(L"vf2fsmouse_b200.dll"')


def test_the_mouse_fix_asks_it_where_the_picture_is():
    assert 'GetModuleHandleA("vf2sharp_b200.dll")' in MOUSE and '"B200SharpPicture_Rect"' in MOUSE
    for fn in ("static void fm_to_game(", "static void fm_to_window("):
        body = MOUSE[MOUSE.index(fn):]
        body = body[:body.index("\n}\n")]
        assert "fm_picture(&px, &py, &pw, &ph)" in body, fn


# ===================================================================== the DLL's source
@pytest.mark.parametrize("name", sorted(VV_FILES))
def test_the_filter_files_are_the_virtual_villagers_patchers(name):
    data = (NATIVE / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest().upper() == VV_FILES[name]


@pytest.mark.parametrize("name", sorted(FP_FILES))
def test_the_shared_files_are_the_picture_kits(name):
    data = (COMMON / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest().upper() == FP_FILES[name]


def test_pixel_sharp_is_built_and_chosen_from_the_ini():
    bat = (RUNTIME / "native" / "build_b200sharp.bat").read_text(encoding="utf-8")
    assert "for %%E in (ed_step1 ed_step2 fit_rows fit_columns pixel_sharp) do (" in bat
    assert "float4 pixel_sharp(" in (COMMON / "sharp_picture.hlsl").read_text(encoding="utf-8")
    assert '/I "%COMMON%"' in bat and '"%COMMON%\\sharp_picture.hlsl"' in bat
    assert not (NATIVE / "sharp_picture.h").exists() and not (NATIVE / "sharp_picture.hlsl").exists()   # no copy
    assert '#include "sharp_picture.h"' in SOURCE
    settings = SOURCE[SOURCE.index('L"Sharp Picture.ini"'):]
    assert "sp_style = sp_read_style(path);" in settings
    assert "sp_start_upscaled_art(" not in re.sub(r"/\*.*?\*/", "", SOURCE, flags=re.S)       # no art yet for this game


def test_the_source_has_no_game_address_and_writes_only_four_entries():
    text = re.sub(r"/\*.*?\*/", "", SOURCE, flags=re.S)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
    assert not found, found
    start = SOURCE[SOURCE.index("B200SharpPicture_Startup(void) {"):]
    assert re.findall(r"sp_set\(frame_slots\[(\d)\]", start) == ["0", "1", "2", "3"]
    assert SOURCE.count("sp_set(") == 5           # the definition and the four entries
    assert start.index("sp_find_frame(module, frame_slots)") < start.index("sp_set(frame_slots[0]")
    assert start.index("sp_game_window(sdl)") < start.index("sp_set(frame_slots[0]")
    for never in ("WriteProcessMemory", "CreateFile", "WriteFile", "OutputDebugString", "printf", "MessageBox",
                  "LoadLibrary", "SDL_SetWindowSize", "SetProcessDpiAware"):
        assert never not in SOURCE, never
    assert "version.major == 2 && version.minor == 0 && version.patch == 3 ? sdl : NULL" in SOURCE
    assert "#define SP_FRAME_W 1024" in SOURCE and "#define SP_FRAME_H 768" in SOURCE
    assert 'L"Sharp Picture.ini"' in SOURCE and 'L"Sharp Picture"' in SOURCE and 'L"Stretch"' in SOURCE
    assert 'L"vf2sharp.ini"' not in SOURCE


# ===================================================================== the frame proof on real executables
def frame_site(path: str) -> int | None:
    """The DLL's rule in Python: the one `jmp [slot]` of SDL_UpdateTexture, its one E8 caller (no E9), then the other
    three thunks called within 0x48 bytes, in order. The site's RVA, or None."""
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(path)
    img = pe.get_memory_mapped_image()
    iat = {i.name.decode(): i.address for e in pe.DIRECTORY_ENTRY_IMPORT if e.dll.decode().upper() == "SDL2.DLL"
           for i in e.imports if i.name}
    code = [(s.VirtualAddress, min(s.Misc_VirtualSize, s.SizeOfRawData)) for s in pe.sections
            if s.Characteristics & 0x20000000]

    def find_all(pattern: bytes) -> list[int]:
        out = []
        for start, size in code:
            at = img.find(pattern, start, start + size)
            while at >= 0:
                out.append(at)
                at = img.find(pattern, at + 1, start + size)
        return out
    thunks = find_all(b"\xff\x25" + struct.pack("<I", iat["SDL_UpdateTexture"]))
    if len(thunks) != 1:
        return None
    callers = []
    for start, size in code:
        for i in range(start, start + size - 5):
            if img[i] in (0xE8, 0xE9) and (i + 5 + struct.unpack_from("<i", img, i + 1)[0]) & 0xFFFFFFFF == thunks[0]:
                callers.append((i, img[i]))
    if len(callers) != 1 or callers[0][1] != 0xE8:
        return None
    site, found, i = callers[0][0], 0, 0
    while i < 0x48 and found < 4:
        if img[site + i] == 0xE8:
            target = (site + i + 5 + struct.unpack_from("<i", img, site + i + 1)[0]) & 0xFFFFFFFF
            if img[target:target + 2] == b"\xff\x25" and \
                    struct.unpack_from("<I", img, target + 2)[0] == iat[FRAME_NAMES[found]]:
                found += 1
                i += 5
                continue
        i += 1
    return site if found == 4 else None


def executables() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name) if pattern else []
    one = os.environ.get("VF2_SHARP_EXE")
    if one and Path(one).is_file():
        exes.append(one)
    return exes


def test_every_b200_executable_has_one_frame():
    exes = executables()
    if not exes:
        pytest.skip("no B200 executable (VF2_B200_MATRIX_GLOB or VF2_SHARP_EXE)")
    pytest.importorskip("pefile")
    for exe in exes:
        assert frame_site(exe) is not None, exe


# ===================================================================== the game's frame code, a real window
def game_dir() -> Path:
    path = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
    sdl = path / "SDL2.dll"
    if not sdl.is_file() or hashlib.sha256(sdl.read_bytes()).hexdigest().upper() != SDL_SHA256:
        pytest.skip("the game's SDL2.dll (2.0.3) is not in VF2_VANILLA_GAME_DIR / work/vanilla_runtime_payload")
    return path


def harness_exe() -> str:
    one = os.environ.get("VF2_SHARP_EXE")
    if one and Path(one).is_file():
        return one
    core = next((p for p in executables() if Path(p).parent.name.endswith("-core")), None)
    if core is None:
        pytest.skip("no B200 executable for the harness (VF2_SHARP_EXE, or a -core folder in VF2_B200_MATRIX_GLOB)")
    return core


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("needs VF2_VCVARS32 (Visual Studio's vcvars32.bat) on Windows")
    image = pytest.importorskip("PIL.Image")
    game = game_dir()
    exe = harness_exe()
    out = tmp_path_factory.mktemp("sharp_picture")
    installer = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
    for bat, var in (("build_b200sharp.bat", "VF2_SHARP_BUILD_DIR"), ("build_b200fsmouse.bat", "VF2_FSMOUSE_BUILD_DIR")):
        env = dict(os.environ, PATH=f"{installer};{os.environ.get('PATH', '')}", **{var: str(out)})
        r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / bat), "harness"], capture_output=True, text=True,
                           env=env)
        assert r.returncode == 0, bat + "\n" + r.stdout + r.stderr
    (out / "sdl").mkdir()
    shutil.copy2(game / "SDL2.dll", out / "sdl" / "SDL2.dll")
    shutil.copy2(exe, out / "game.exe")                    # a copy: the executable is only read
    co = out / "co"
    co.mkdir()
    shutil.copy2(out / "vf2sharp_b200_test.dll", co / "vf2sharp_b200.dll")    # the name vf2fsmouse_b200.dll asks for
    shutil.copy2(out / "vf2fsmouse_b200_test.dll", co / "vf2fsmouse_b200.dll")
    with image.open(game / "Images" / "House.jpg") as picture:            # one of the game's own 1024x768 pictures
        frame = picture.convert("RGBA")
    assert frame.size == (1024, 768)
    (out / "frame.argb").write_bytes(frame.tobytes("raw", "BGRA"))
    return out


def run(out: Path, mode: str, fit: str = "bars", mouse: bool = True) -> str:
    args = [str(out / "sharp_picture_harness.exe"), str(out / "sdl"), str(out / "game.exe"),
            str(out / "co" / "vf2sharp_b200.dll"), str(out / "frame.argb"), str(out / f"vf2.{mode}.{fit.replace(':', '-')}"), mode, fit]
    if mouse:
        args.append(str(out / "co" / "vf2fsmouse_b200.dll"))
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    shipped = {"B200SharpPicture_Startup", "B200SharpPicture_Installed", "B200SharpPicture_Rect",
               "B200SharpPicture_HdInstalled", "VvfpHdOffscreen"}   # HD Graphics' H11, VV's name
    for name, exports in (("vf2sharp_b200.dll", shipped),
                          ("vf2sharp_b200_test.dll", shipped | {"B200SharpPicture_TestPicture",
                                                                "B200SharpPicture_TestUseModule",
                                                                "B200SharpPicture_TestStepDown",
                                                                "B200SharpPicture_TestFrameSite"})):
        pe = pefile.PE(str(harness / name))
        assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == exports, name
        # Direct3D comes from the d3d9.dll SDL already loaded: nothing but KERNEL32 and USER32 is imported
        assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} <= {"KERNEL32.DLL", "USER32.DLL"}, name


def _common(text: str) -> None:
    assert "ok the companion's proof finds the game's frame" in text
    assert "ok installed with the stock SDL 2.0.3 and game" in text
    assert "ok vf2fsmouse_b200.dll installed beside it" in text
    assert "ok the window is the game's own 1024x768 (the Virtual Villagers games' size): 1024x768" in text
    for label in ("window", "screen", "screen-2x"):
        assert re.search(rf"ok {re.escape(label)}: the picture is the window's size .*, [24]x\n", text), label
        assert f"ok {label}: the picture is the filter's (largest difference" in text, label
    assert re.search(r"ok screen-2x: the picture is the window's size .*, 2x\n", text)     # the step-down
    assert "ok window: a click on the picture reaches the game" in text
    assert "ok screen-size window: a click on the picture reaches the game" in text
    for where in ("window", "screen-size window"):
        assert f"ok {where}: the mouse in the middle of the sharp picture is the game's middle" in text
        assert f"ok {where}: the picture's last pixel is the game's last (1023,767)" in text
        assert f"ok {where}: the picture's first pixel is the game's first (0,0)" in text
        assert f"ok {where}: the pointer warp lands on the same picture pixel (123,456 -> " in text
    assert "ok the game putting its window back to 1024x768 gets 1024x768, through SDL's own SDL_SetWindowSize" in text


def test_black_bars(harness):
    text = run(harness, "fixed", "bars")
    _common(text)
    assert "ok window: the picture's rectangle" in text
    assert "ok screen-size window: a click on a black bar does nothing" in text
    assert "ok screen-size window: the mouse over the left bar is the picture's left edge (0," in text
    assert re.search(r"== \d+ check\(s\), 0 failure\(s\) ==", text)


def test_stretch(harness):
    text = run(harness, "fixed", "stretch")
    _common(text)
    assert "ok window: the picture fills the window (stretch)" in text
    assert "black bar" not in text
    assert re.search(r"== \d+ check\(s\), 0 failure\(s\) ==", text)


def _pictures(out: Path, fit: str) -> dict:
    """The pictures one run wrote, by state: (width, height, RGB bytes)."""
    found = {}
    for path in out.glob(f"vf2.fixed.{fit.replace(':', '-')}.*.argb"):
        label, size = path.name.split(".")[-3:-1]
        w, h = (int(n) for n in size.split("x"))
        found[label] = (w, h, path.read_bytes())
    return found


def test_the_strength(harness):
    """Picture kit v5's Strength (the owner, 2026-12-09: "50% strength 4k filter"), drawn by the shipped code with the
    game's own frame: 100 is the AI 4K Filter exactly as before (the CPU reference's checks pass); 0 is Pixel-Sharp;
    50 is halfway between them; 0 and 100 differ."""
    np = pytest.importorskip("numpy")
    texts = {s: run(harness, "fixed", f"bars:{s}") for s in ("100", "0", "50", "pixel-sharp")}
    _common(texts["100"])
    for s in ("0", "50", "pixel-sharp"):
        assert "is the filter's (largest difference" not in texts[s], s         # no reference check, no FAIL
        assert "largest difference from the AI 4K Filter at Strength 100" in texts[s], s
    pictures = {s: _pictures(harness, f"bars:{s}") for s in texts}
    assert set(pictures["100"]) == {"window", "screen", "screen-2x"}
    for label in pictures["100"]:
        w, h, _ = pictures["100"][label]
        arrays = {}
        for s in texts:
            pw, ph, data = pictures[s][label]
            assert (pw, ph) == (w, h), (s, label)
            arrays[s] = np.frombuffer(data, dtype=np.uint8).reshape(h, w, 4)[:, :, :3].astype(np.int16)
        assert np.abs(arrays["0"] - arrays["pixel-sharp"]).max() <= 1, label          # 0 is Pixel-Sharp
        middle = np.abs(2 * arrays["50"] - arrays["0"] - arrays["100"])
        assert middle.max() <= 4 and middle.mean() < 1.0, label                      # 50 is halfway
        apart = (np.abs(arrays["0"] - arrays["100"]).max(axis=2) > 2).sum()
        assert apart * 1000 > w * h, label                                           # and they differ


def test_one_more_caller_installs_nothing(harness):
    text = run(harness, "refused", mouse=False)
    assert "ok nothing installed when the SDL_UpdateTexture thunk has one more caller" in text
    assert "ok refused: the game's window keeps its 1024x768" in text
    assert "== 3 check(s), 0 failure(s) ==" in text
