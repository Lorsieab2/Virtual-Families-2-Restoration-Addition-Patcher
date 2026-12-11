"""HD Upscaled Art (vf2hdart_b200.dll, runtime/native/b200hdart; the picture kit 8.0-pre's upscaled_art.h, the Fish
and Plant Tycoon Fix Patcher's, byte for byte; the owner, 2026-12-10: the LDW Ultimate HD Remaster).

Layers (nothing here starts the game):

* always: the DLL's source (no game address; the kit's files included from native/common, never copied; every check
  before the first write; four import slots and three entry jumps written, the blitter through Skin Tones' chain when
  Skin Tones holds its entry), Skin Tones' B200Skin_ChainBlit, the exporter's record and the release scripts;
* with the B200 desktop object files (work/desktop_obj_files): the header is what the generator writes;
* with built executables (VF2_B200_CORE_EXE, VF2_B201_CORE_EXE, VF2_B209_CORE_EXE, VF2_B200_MATRIX_GLOB): every pin is
  found exactly once in each, every site agrees, every hooked entry holds its proved bytes, and the blitter's and
  FillRect's SDL calls go through SDL2.dll's own import slots;
* with Visual Studio (VF2_VCVARS32): the DLL builds with /W4 /WX, with its exports and nothing for debugging.
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native" / "b200hdart"
OBJS = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "work"))

SOURCE = (NATIVE / "b200hdart.c").read_text(encoding="utf-8")
SKIN = (RUNTIME / "native" / "b200skin" / "b200skin.cpp").read_text(encoding="utf-8")


def _code(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)


# ===================================================================== the source
def test_the_source_has_no_game_address():
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", _code(SOURCE)) if int(x, 16) >= 0x400000]
    assert not found, found


def test_the_kits_files_are_included_not_copied():
    assert "#define UA_SDL2 1" in SOURCE and '#include "upscaled_art.h"' in SOURCE
    assert '#include "b200hdart_sites.h"' in SOURCE
    assert not (NATIVE / "upscaled_art.h").exists() and not (NATIVE / "upscaled_art.hlsl").exists()
    bat = (RUNTIME / "native" / "build_b200hdart.bat").read_text(encoding="utf-8")
    assert '/I "%COMMON%"' in bat and "/W4 /WX" in bat
    for entry in ("vs_quad", "fit_rows", "fit_columns", "vs_draw", "draw_blend", "draw_copy", "center", "decide",
                  "apply", "ed_step1", "ed_step2"):
        assert f'"{entry} ' in bat, entry


def test_everything_is_checked_before_the_first_write():
    body = SOURCE[SOURCE.index("static int hd_install(void) {"):]
    body = body[:body.index("\n}\n")]
    checks, writes = body.split("/* all checked: write */")
    assert "hd_jump(" not in checks and "hd_set_slot(" not in checks and "chain((void *)" not in checks
    for needed in ("v[0] != 2 || v[1] != 0 || v[2] != 3", "B200SharpPicture_Rect", "hd_resolve(exe)",
                   "hd_thunk_slot(", "hd_inside(sharp, *g_update_slot)", "hd_inside(sharp, *g_present_slot)",
                   "hd_trampoline(HDA_HOOK_FILL)", "hd_trampoline(HDA_HOOK_LOADER)", '"B200Skin_ChainBlit"'):
        assert needed in checks, needed
    # four import slots (SDL's blit and free; Sharp's update and present), and the entries
    assert re.findall(r"hd_set_slot\(g_(\w+)_slot", writes) == ["blit", "free", "update", "present"]
    assert "hd_jump(g_sites[HDA_SITE_LOADER]" in writes and "hd_jump(g_sites[HDA_SITE_FILL]" in writes
    assert "hd_jump(blit_entry" in writes and "chain((void *)hd_blit_ex)" in writes
    # GetImage only at the first frame (Unicode Text, started later, pins it whole)
    assert "HDA_HOOK_GET_IMAGE" not in body
    present = SOURCE[SOURCE.index("static void __cdecl hd_present("):]
    assert "if (!g_text_tried) hd_hook_text();" in present[:present.index("\n}\n")]


def test_the_startup_is_all_or_nothing_and_reads_the_choice():
    start = SOURCE[SOURCE.index("B200HdArt_Startup(void) {"):]
    start = start[:start.index("\n}\n")]
    assert "ua_size(HDA_SCREEN_W, HDA_SCREEN_H) && ua_chosen(g_self) && hd_install()" in start


def test_a_draw_is_noted_around_the_games_own():
    ex = SOURCE[SOURCE.index("static void __fastcall hd_blit_ex("):]
    ex = ex[:ex.index("\n}\n")]
    assert ex.index("ua_sync(") < ex.index("g_ex_next(") < ex.index("ua_drew(")
    fill = SOURCE[SOURCE.index("static void __fastcall hd_fill("):]
    fill = fill[:fill.index("\n}\n")]
    assert fill.index("if (mirror && blend) ua_sync(") < fill.index("g_fill_next(") < fill.index("ua_filled(")
    blit = SOURCE[SOURCE.index("static int __cdecl hd_upper_blit("):]
    blit = blit[:blit.index("\n}\n")]
    assert "dst == g_screen" in blit
    assert blit.index("ua_before(") < blit.index("g_blit_next(") < blit.index("ua_after_blit(")


def test_the_frame_falls_back_to_sharp():
    present = SOURCE[SOURCE.index("static void __cdecl hd_present("):]
    present = present[:present.index("\n}\n")]
    assert "ua_fail();" in present and present.rstrip().endswith("g_present_next(renderer);")
    show = SOURCE[SOURCE.index("static int hd_show(void) {"):]
    assert "g_sharp_rect(&x, &y, &w, &h)" in show[:show.index("\n}\n")]


# ===================================================================== Skin Tones' chain
def test_skin_tones_lets_it_in_between_its_hook_and_the_game():
    body = SKIN[SKIN.index('extern "C" __declspec(dllexport) void *__cdecl B200Skin_ChainBlit(void *handler) {'):]
    body = body[:body.index("\n}\n")]
    assert "if (!B200Skin_Status.installed || !handler) return 0;" in body
    assert "InterlockedExchangePointer(&EntryNext[E_BLIT], handler)" in body
    hook = SKIN[SKIN.index("jmp dword ptr [EntryNext + 4 * E_BLIT]") - 2000:]
    assert "jmp dword ptr [EntryNext + 4 * E_BLIT]" in hook


def test_skin_tones_names_each_toned_row_to_the_kit():
    # a made row: the sheet's art toned from (0, y0) on (the kit's ua_toned); a dropped row: forgotten before it is
    # freed (Skin Tones frees it past the exe's SDL_FreeSurface, which this DLL hooks)
    row_for = SKIN[SKIN.index("static SdlSurface *RowFor("):]
    row_for = row_for[:row_for.index("\n}\n")]
    assert row_for.index("MakeRow(") < row_for.index("HdToned(made, from, tone, 0, y0);") < row_for.index(
        "free_->surface = made;")
    drop = SKIN[SKIN.index("static void DropOldest("):]
    drop = drop[:drop.index("\n}\n")]
    assert drop.index("HdToned(oldest->surface, 0, 0, 0, 0);") < drop.index("FreeSurface(oldest->surface);")
    toned = SOURCE[SOURCE.index("B200HdArt_Toned(void *surface, void *base, int tone, int bx, int by) {"):]
    toned = toned[:toned.index("\n}\n")]
    assert "if (!g_installed || surface == NULL) return;" in toned
    assert "ua_forget(surface);" in toned and "ua_toned(surface, base, tone, bx, by);" in toned


# ===================================================================== the pins
def _exes() -> list[Path]:
    found = []
    for key in ("VF2_B200_CORE_EXE", "VF2_B201_CORE_EXE", "VF2_B209_CORE_EXE"):
        v = os.environ.get(key)
        if v and Path(v).is_file():
            found.append(Path(v))
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    if pattern:
        found += [Path(p) for p in sorted(glob.glob(pattern))]
    return found


def test_the_header_is_what_the_generator_writes():
    if not (OBJS / "ldwGameWindow.obj").is_file():
        pytest.skip("no B200 desktop object files")
    pytest.importorskip("pefile")
    import gen_b200_hdart_sites as G
    text = G.render_header(G.load_pins(OBJS))
    assert text == (NATIVE / "b200hdart_sites.h").read_text(encoding="utf-8").replace("\r\n", "\n")


def test_every_pin_is_found_once_in_every_executable():
    exes = _exes()
    if not exes or not (OBJS / "ldwGameWindow.obj").is_file():
        pytest.skip("no executable (VF2_B200_CORE_EXE / VF2_B200_MATRIX_GLOB) or no B200 desktop object files")
    pytest.importorskip("pefile")
    import gen_b200_hdart_sites as G
    pins = G.load_pins(OBJS)
    for exe in exes:
        r = G.resolve(G.Exe(exe), pins)          # raises unless each pin is found once and every site agrees
        assert set(r["sites"]) == {"BLIT", "FILL", "LOADER", "GET_IMAGE", "UPPER_BLIT_THUNK", "FILL_RECT_THUNK"}
        assert set(r["slots"]) == {"SDL_UpperBlit", "SDL_FillRect"}


# ===================================================================== the build
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    v = os.environ.get("VF2_VCVARS32")
    if not v or not Path(v).is_file():
        pytest.skip("VF2_VCVARS32 is not set")
    out = tmp_path_factory.mktemp("hdart_build")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200hdart.bat")], capture_output=True,
                       text=True, env=dict(os.environ, VF2_HDART_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return out / "vf2hdart_b200.dll"


def test_the_dll_builds_with_its_exports_and_nothing_for_debugging(built):
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(built))
    assert pe.FILE_HEADER.Machine == 0x14C
    exports = {e.name.decode() for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
    assert exports == {"B200HdArt_Startup", "B200HdArt_Rect", "B200HdArt_Status", "B200HdArt_Toned"}
    imports = {(d.dll.decode().lower(), (i.name or b"").decode()) for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports}
    # (the static C runtime's own IsDebuggerPresent is no debug output)
    assert not [n for _d, n in imports if n.startswith("OutputDebugString")], imports
    assert not any(d.startswith(("sdl2", "d3d9", "msvcr", "vcruntime", "ucrtbase")) for d, _n in imports)


# ===================================================================== the exporter and the release
def test_the_exporters_record(tmp_path):
    import export_offline_patch_bundle as ex
    assert ex.hd_art_asset_patches(tmp_path, None, {"OutfitPictures": {}}) == []     # optional while art is made
    bad = tmp_path / "other.dll"
    bad.write_bytes(b"MZ")
    assert ex.hd_art_asset_patches(tmp_path, bad, {}) == []                          # no Outfit Pictures loader
    with pytest.raises(ValueError):
        ex.hd_art_asset_patches(tmp_path, bad, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def hd_art_asset_patches("):source.index('RED_BALL_DLL_NAME = "vf2ball_b200.dll"')]
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs", "sharp_picture"]' in body
    assert 'b"B200HdArt_Test" in data' in body
    assert source.index("asset_patches.extend(sharp_picture_asset_patches(") < source.index(
        "asset_patches.extend(hd_art_asset_patches(")


def test_the_release_scripts_build_and_pass_it():
    ps1 = (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert '"build_b200sharp.bat", "build_b200hdart.bat"' in ps1
    bundle = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--hd-art-dll", args.hd_art_dll)' in bundle
    assert 'ROOT / "runtime" / "build" / "vf2hdart_b200.dll"' in bundle
