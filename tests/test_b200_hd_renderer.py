"""HD Graphics in Virtual Families 2: the Virtual Villagers Fun Patcher's HD shadow renderer (the owner, 2026-12-11: VF
has "the same implementation"; VV owns it) inside vf2sharp_b200.dll (runtime/native/b200sharp/hd), as the Virtual
Families 1 Fun Patcher has it (its #230), and the Upscaling tab's HD Graphics row (Disabled / 2x / 4x; Disabled by
default, 4x in Owner's Defaults).

* The copies: VV's files byte for byte (data/hd_renderer_source.json: the commit, each file's SHA-256 and git blob),
  and hd_render_vf2.h made from VV's hd_render.h with only Virtual Families 2's parts changed.
* VV's unit harness (hd_unit_harness.c: the registry, the texels, the blends, the span table, the clips, the line,
  the tiles), built and run as VV's tests/test_hd_renderer.py runs it (with VF2_VCVARS32).
* The hooked routines: no game address in the DLL. Each is a whole stock function (runtime/b200_hd_sites.py; the
  header runtime/native/b200sharp/b200hd_sites.h is a fresh render with the desktop object files), found exactly
  once in the B200 core executable (VF2_B200_CORE_EXE) and in every executable of VF2_B200_MATRIX_GLOB.
* The wiring: the filter's frame hooks hand HD the frame; HD starts at the end of the filter's start; Skin Tones lets
  HD follow its blit hook; the colored text hook is written at the first frame (Unicode Text pins it whole).
* No debug code ships: the built DLL has none of VV's debug strings, and has the HD Graphics Log.
* The patcher: HDScale= in "Sharp Picture.ini", the art installed for the build's own files, the command line, the
  Upscaling tab's row and its presets, and the release ships the art installer and the art.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import offline_vf2_patcher as patcher  # noqa: E402
import b200_hd_sites as S  # noqa: E402

SHARP_SRC = RUNTIME / "native" / "b200sharp"
HD = SHARP_SRC / "hd"
RENDER = (HD / "hd_render_vf2.h").read_text(encoding="utf-8")
SHADERS = HD / "hd_vf2_shaders.hlsl"
BUILD_BAT = ROOT / "runtime" / "native" / "build_b200sharp.bat"
SHARP = (SHARP_SRC / "b200sharp.c").read_text(encoding="utf-8").replace("\r\n", "\n")
SKIN = (RUNTIME / "native" / "b200skin" / "b200skin.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
SITES_H = (SHARP_SRC / "b200hd_sites.h").read_text(encoding="utf-8")
RECORD = json.loads((ROOT / "data" / "hd_renderer_source.json").read_text(encoding="utf-8"))
VCVARS = os.environ.get("VF2_VCVARS32")
CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
OBJS = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
# VV's tests/test_hd_renderer.py's list: none of these is in a shipped DLL.
DEBUG_STRINGS = ("HD Debug.txt", "VVFP_HD_SHOTS", "VVFP_TEST_DOCUMENTS", "HDDiffEvery", "HD renderer started",
                 "HD Trace.txt", "VVFP_HD_TRACE", "VVFP_HD_TILE")
PINS = ("load", "blit", "tint", "fill", "line", "font", "gline", "amask")


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _needs_vcvars() -> str:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    return VCVARS


def _core_exe() -> Path:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE)


# ---- the copies ------------------------------------------------------------------------------------------------------

def test_the_copies_are_the_virtual_villagers_files_byte_for_byte():
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert sorted(RECORD["files"]) == sorted(
        [f"runtime/native/b200sharp/hd/{n}" for n in ("hd_art.h", "hd_index.h", "hd_math.h", "hd_registry.h",
                                                      "hd_shaders.hlsl", "hd_unit_harness.c", "install_sites.h")]
        + ["src/package_hd_art.py", "work/package_hd_art.py", "tests/test_package_hd_art.py"])
    for name, pins in RECORD["files"].items():
        data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], name
        assert _git_blob(data) == pins["git_blob"], name


def test_the_offscreen_export_is_vvs_and_unicode_names_says_what_it_frees():
    """VV's VvfpHdOffscreen (op 1 fill, op 2 scaled blit, op 3 free), exported under VV's undecorated name; Unicode
    Names, the one companion that frees a surface the game made with SDL directly (a font's tinted copy, remade when
    the font's sheet grows), tells HD before the free, so a new surface at the same address is never the old one."""
    body = RENDER[RENDER.index("void __stdcall VvfpHdOffscreen("):]
    body = body[:body.index("\n}\n") + 3]
    for op in ("op == 1 && args != NULL", "op == 2 && target != NULL", "op == 3", "hd_reg_free(&hd_reg, surface)"):
        assert op in body, op
    assert '#pragma comment(linker, "/EXPORT:VvfpHdOffscreen=_VvfpHdOffscreen@16")' in SHARP
    uni = (RUNTIME / "native" / "b200unicode" / "b200unicode.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert 'GetModuleHandleW(L"vf2sharp_b200.dll")' in uni and 'GetProcAddress(sharp, "VvfpHdOffscreen")' in uni
    rebuild = uni[uni.index("static void RebuildTints("):]
    rebuild = rebuild[:rebuild.index("\n}\n")]
    assert rebuild.index("hd(3, (void *)node[1], 0, 0)") < rebuild.index("SdlFree((SDL_Surface *)node[1])")


def test_git_keeps_the_copies_byte_for_byte():
    attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    for line in ("runtime/native/b200sharp/hd/** -text", "src/package_hd_art.py -text", "work/package_hd_art.py -text",
                 "tests/test_package_hd_art.py -text", "assets/hd_art/** -text"):
        assert line in attributes


def test_the_adapter_changes_only_virtual_families_2s_parts():
    derived = RECORD["derived"]["runtime/native/b200sharp/hd/hd_render_vf2.h"]
    assert derived["source"] == "native/vvfp_sharp_picture/hd_render.h"
    assert re.fullmatch(r"[0-9a-f]{40}", derived["source_git_blob"])
    assert RECORD["source_commit"][:9] in RENDER          # the header names the commit it was made from
    assert "HD_VV1" not in RENDER and "g_frame_w" not in RENDER and "HD_VF1" not in RENDER
    assert "vf1skin" not in RENDER and "vf1text" not in RENDER and "VF1Skin" not in RENDER
    # no debug or test code of VV's: never compiled in, never included
    assert "#define HD_DEBUG 0" in RENDER
    assert '#include "hd_debug.h"' not in RENDER and '#include "hd_test.h"' not in RENDER
    assert "VVFP_TEST" not in RENDER
    # VV's game-only routines (The Secret City's fading line and raw copy, the Focus Window, the filled triangle)
    for name in ('#include "hd_focus.h"', '#include "hd_tri.h"', "hd_focus_draw", "hd_tri_draw", "HD_OP_RAMP", "hd_raw("):
        assert name not in RENDER, name
    for header in ("hd_math.h", "hd_registry.h", "hd_art.h", "install_sites.h", "b200hd_sites.h"):
        assert f'#include "{header}"' in RENDER, header
    # the executable is relocated and each variant links elsewhere: no game address in the DLL's source
    for text in (RENDER, SHARP):
        assert not re.findall(r"0x0*4[0-9A-Fa-f]{5}\b", text)


# ---- the hooked routines ------------------------------------------------------------------------------------------

def _header_pins() -> dict[str, tuple[bytes, bytes, int]]:
    """{pin: (bytes, mask, stolen length)} as the DLL holds them (b200hd_sites.h)."""
    arrays = {name: bytes(int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", body))
              for name, body in re.findall(r"static const unsigned char (hd_\w+)\[\] = \{(.*?)\};", SITES_H, re.S)}
    table = SITES_H[SITES_H.index("HD_PINS[HD_SITES] = {"):]
    found = {}
    for name, length, steal in re.findall(r'\{"(\w+)", (\d+)u, hd_pin_\w+, hd_mask_\w+, (\d+)u\}', table):
        data, mask = arrays[f"hd_pin_{name}"], arrays[f"hd_mask_{name}"]
        assert len(data) == len(mask) == int(length), name
        found[name] = (data, mask, int(steal))
    return found


def test_eight_routines_in_the_header_with_their_stock_entries():
    pins = _header_pins()
    assert list(pins) == list(PINS) == [f[0] for f in S.FUNCTIONS]
    enum = SITES_H[SITES_H.index("enum {"):SITES_H.index("HD_SITES")]
    assert re.findall(r"(HD_\w+),", enum) == [f"HD_{n.upper()}" for n in PINS]
    for name, (data, mask, steal) in pins.items():
        assert data[:steal] == bytes.fromhex(S.STEAL[name]), name
        skip = S.BLIT_SKIP if name == S.GATE_PIN else 0
        assert not any(mask[skip:steal]), name          # the stolen bytes are always compared
    assert f"#define HD_BLIT_SKIP {S.BLIT_SKIP}u" in SITES_H and S.FONT_AT_FIRST_FRAME == 1


def test_the_header_is_a_fresh_render():
    if not OBJS.is_dir():
        pytest.skip("the B200 desktop object files are not here (VF2_DESKTOP_OBJ_DIR)")
    import gen_b200_hd_sites as G
    pins = G.load_pins(OBJS)
    for p in pins:
        G.check_pin(p)
    assert SITES_H == G.render_header(pins)


def _resolve(path: Path) -> dict[str, int]:
    """The DLL's search (hd_find_pin) on an executable: each pin found exactly once, starting with its stock bytes."""
    import gen_b200_unicode_sites as U
    exe = U.Exe(path)
    found = {}
    for name, (data, mask, steal) in _header_pins().items():
        hits = U.find(exe.code(), data, mask)
        assert len(hits) == 1, f"{path.name}: {name} found {len(hits)} times"
        assert exe.read(hits[0], steal) == data[:steal], f"{path.name}: {name}"
        found[name] = hits[0]
    return found


def test_every_routine_is_found_once_in_the_b200_core():
    pytest.importorskip("pefile")
    found = _resolve(_core_exe())
    assert len(set(found.values())) == len(PINS)


def test_every_matrix_executable_resolves():
    pytest.importorskip("pefile")
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    others = sorted(glob.glob(pattern)) if pattern else []
    if not others:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set")
    for path in others:
        assert len(set(_resolve(Path(path)).values())) == len(PINS), path


# ---- VV's unit harness ---------------------------------------------------------------------------------------------

def test_the_harness(tmp_path):
    vcvars = _needs_vcvars()
    exe = tmp_path / "hd_unit_harness.exe"
    build = subprocess.run(
        f'call "{vcvars}" >nul && cl /nologo /Fo"{tmp_path}\\\\" /O2 /W4 /WX "{HD / "hd_unit_harness.c"}" /Fe"{exe}"',
        shell=True, capture_output=True, text=True, cwd=tmp_path, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout
    assert "ALL PASSED" in run.stdout and "FAIL" not in run.stdout
    worst = dict(re.findall(r"^MAX (\w+) (\d+)$", run.stdout, re.M))
    # "within rounding" (VV's bounds): the GPU's blends at most 2 levels from the game's; the colored font exactly
    assert int(worst["ex"]) <= 2 and int(worst["rect"]) <= 2 and int(worst["tint"]) <= 2
    assert int(worst["font_tint"]) == 0


# ---- the memory budget ----------------------------------------------------------------------------------------------

BUDGET_HARNESS = r"""
#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hd_registry.h"
static int released;
static void let_go(hd_surf *s) { ++released; s->tex = NULL; }
%s
int main(void) {
    static char at[12];
    hd_registry r;
    hd_surf *s[12];
    int i, frame, loads = 0;
    hd_reg_init(&r, let_go);
    for (i = 0; i < 12; ++i) s[i] = hd_reg_add(&r, &at[i], i == 11 ? HD_KIND_SCREEN : HD_KIND_STATIC, 10, 10);
    for (frame = 0; frame < 100; ++frame) {      /* ten pictures and the screen, 100 bytes each, on a budget of 300 */
        for (i = 0; i < 12; ++i) {
            if (i == 10 && frame > 0) continue;  /* drawn in the first frame only */
            hd_reg_touch(&r, s[i]);
            if (s[i]->tex == NULL) {
                s[i]->tex = (void *)1;
                hd_reg_has_tex(&r, s[i], 100);
                ++loads;
            }
        }
        hd_reg_end_frame(&r);
        hd_evict_idle(&r, 300, HD_KEEP_FRAMES);
    }
    printf("loads %%d released %%d idle %%d", loads, released, s[10]->tex != NULL);
    hd_evict_idle(&r, 0, 0);
    printf(" critical %%d screen %%d\n", r.with_tex, s[11]->tex != NULL);
    return 0;
}
"""


def test_a_screen_over_the_budget_is_not_loaded_again_every_frame(tmp_path):
    """The pictures on the screen stay loaded even over the budget (they were released after each frame and loaded
    again in the next, 8-10 FPS at 4x); one not drawn lately goes; all but the screen go when the address space is
    nearly used up."""
    vcvars = _needs_vcvars()
    text = RENDER.replace("\r\n", "\n")
    code = text[text.index("#define HD_KEEP_FRAMES"):]
    code = code[:code.index("\n}\n") + 3]
    source, exe = tmp_path / "budget.c", tmp_path / "budget.exe"
    source.write_text(BUDGET_HARNESS % code, encoding="utf-8")
    build = subprocess.run(f'call "{vcvars}" >nul && cl /nologo /O2 /W3 /I "{HD}" /Fo"{tmp_path}\\\\" "{source}" /Fe"{exe}"',
                           shell=True, capture_output=True, text=True, cwd=tmp_path, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    assert run.stdout.strip() == "loads 12 released 1 idle 0 critical 1 screen 1"


def test_the_frames_end_uses_the_budget_that_keeps_the_screen():
    end = RENDER.replace("\r\n", "\n").split("static void hd_frame_end(void) {", 1)[1].split("\n}\n", 1)[0]
    assert end.index("hd_reg_end_frame(&hd_reg);") < end.index("hd_evict_idle(&hd_reg,")
    assert "critical ? 0 : HD_KEEP_FRAMES" in end and "hd_reg_evict(" not in end


# ---- the wiring -----------------------------------------------------------------------------------------------------

def test_the_filter_hands_hd_the_frame_and_hd_presents_it():
    assert SHARP.index('#include "hd_render_vf2.h"') < SHARP.index("static int __cdecl sp_update_texture(")
    update = SHARP.split("static int __cdecl sp_update_texture(", 1)[1].split("\n}\n", 1)[0]
    assert update.index("hd_take_frame(pixels, pitch)") < update.index("sp_upload(")
    present = SHARP.split("static void __cdecl sp_render_present(", 1)[1].split("\n}\n", 1)[0]
    assert present.index("if (hd_present())") < present.index("ok = sp_draw();")
    assert "hd_read_settings(path);" in SHARP
    startup = SHARP.split("int __cdecl B200SharpPicture_Startup(", 1)[1].split("\n}\n", 1)[0]
    assert startup.index("g_installed = 1;") < startup.index("hd_start(module, sdl);")


def test_hd_follows_skin_tones_blit_hook():
    chain = SKIN.split("void *__cdecl B200Skin_ChainBlit(", 1)[1].split("\n}\n", 1)[0]
    assert "B200Skin_Status.installed" in chain
    assert "InterlockedExchangePointer(&EntryNext[E_BLIT], handler)" in chain
    # a kept row comes with its sheet, height and index: HD makes its HD art from the sheet's (hd_derive_row)
    assert "if (HdRowKept) HdRowKept(made, from, height, y0 / height);" in SKIN
    assert "if (HdRowFreed) HdRowFreed(oldest->surface);" in SKIN
    start = RENDER.split("static void hd_start(HMODULE module, HMODULE sdl) {", 1)[1]
    assert 'GetModuleHandleW(L"vf2skin_b200.dll")' in RENDER and '"B200Skin_ChainBlit"' in RENDER
    assert "chain((void *)hd_ex, hd_row_kept, hd_row_freed)" in start
    assert "chain((void *)hd_ex_orig, NULL, NULL);" in start         # undone when the other sites cannot be written


def test_the_colored_text_hook_waits_for_the_first_frame():
    """Unicode Text (loaded last) pins the game's GetImage whole when it starts: HD writes its jump there only at the
    first frame, when every companion has started, and only if the entry is still the game's own."""
    start = RENDER.split("static void hd_start(HMODULE module, HMODULE sdl) {", 1)[1]
    assert "(HD_FONT_AT_FIRST_FRAME && i == HD_FONT)) continue;" in start
    take = RENDER.split("static int hd_take_frame(const void *pixels, int pitch) {", 1)[1].split("\n}\n", 1)[0]
    assert "if (hd_font_pending) hd_hook_font();" in take
    hook = RENDER.split("static void hd_hook_font(void) {", 1)[1].split("\n}\n", 1)[0]
    assert hook.index("vvfp_site_holds(hd_sites[HD_FONT].va") < hook.index("vvfp_install_sites(&site, 1)")


def test_the_budget_holds_the_whole_set_when_the_card_has_room():
    """VF1's #230 fix (a picture released and loaded again in play froze it 557 ms): with no HDBudgetMB, the budget is
    the installed set plus 512 MB when that fits in three quarters of the card's texture memory."""
    fit = RENDER.split("static void hd_fit_budget(void) {", 1)[1].split("\n}\n", 1)[0]
    assert "need = hd_set_mb + 512;" in fit and "need <= avail / 4 * 3" in fit and "!hd_budget_auto" in fit
    settings = RENDER.split("static void hd_read_settings(const wchar_t *ini) {", 1)[1].split("\n}\n", 1)[0]
    assert 'L"HDBudgetMB", -1, ini' in settings and "hd_budget_auto = budget < 0;" in settings
    device = RENDER.split("static int hd_device(void) {", 1)[1].split("\n}\n", 1)[0]
    assert "hd_fit_budget();" in device


def test_every_graphic_is_drawn_in_hd():
    """The owner, 2026-12-11: "upscale every graphic ... no skips".  Beyond the game's own pictures: the light spots
    (a copy of the screen, then the alpha copy), and Skin Tones' toned rows (their HD art made once from the
    sheet's)."""
    drawn_from = RENDER.split("static hd_surf *hd_drawn_from(", 1)[1].split("\n}\n", 1)[0]
    assert "(src->kind == HD_KIND_SCREEN && target->kind == HD_KIND_SCREEN)" in drawn_from
    amask = RENDER.split("static void __fastcall hd_amask(", 1)[1].split("\n}\n", 1)[0]
    assert "c->blend = HD_BLEND_ALPHA;" in amask
    derive = RENDER.split("static IDirect3DTexture9 *hd_derive_row(", 1)[1].split("\n}\n", 1)[0]
    assert "hd_art_draw(&c, sheet, k, hd_ps_derive);" in derive
    assert "ps_derive" in (HD / "hd_vf2_shaders.hlsl").read_text(encoding="utf-8")
    bat = (RUNTIME / "native" / "build_b200sharp.bat").read_text(encoding="utf-8")
    assert "/E ps_derive" in bat and "hd_vf2_shaders.hlsl" in bat and '/I "%SRC%\\hd"' in bat


# ---- what ships -------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def built_dll(tmp_path_factory) -> Path:
    _needs_vcvars()
    out = tmp_path_factory.mktemp("vf2sharp_hd")
    run = subprocess.run(["cmd", "/c", str(RUNTIME / "native" / "build_b200sharp.bat")], capture_output=True,
                         text=True, env={**os.environ, "VF2_SHARP_BUILD_DIR": str(out)}, timeout=900)
    assert run.returncode == 0, run.stdout + run.stderr
    return out / "vf2sharp_b200.dll"


def test_no_debug_code_ships_and_the_log_does(built_dll):
    shipped = built_dll.read_bytes()
    for text in DEBUG_STRINGS:
        assert text.encode("ascii") not in shipped and text.encode("utf-16-le") not in shipped, text
    assert b"HD Graphics Log.txt" in shipped
    assert b"cannot be cut into tiles" in shipped and b"is drawn from %d x %d tiles" in shipped


def test_the_exports(built_dll):
    pefile = pytest.importorskip("pefile")
    names = {s.name.decode() for s in pefile.PE(str(built_dll)).DIRECTORY_ENTRY_EXPORT.symbols if s.name}
    assert names == {"B200SharpPicture_Startup", "B200SharpPicture_Installed", "B200SharpPicture_Rect",
                     "B200SharpPicture_HdInstalled", "VvfpHdOffscreen"}   # VV's, undecorated (H11)


# ---- the patcher --------------------------------------------------------------------------------------------------------

def test_hdscale_is_written_only_when_on():
    off = patcher.sharp_picture_ini_text("bars", "ai-4k", 50)
    assert patcher.sharp_picture_ini_text("bars", "ai-4k", 50, 0) == off and b"HDScale" not in off
    for hd in (2, 4):
        assert patcher.sharp_picture_ini_text("bars", "ai-4k", 50, hd) == off + f"HDScale={hd}\r\n".encode("ascii")
    assert patcher.sharp_picture_hd_or_default("4") == 4 and patcher.sharp_picture_hd_or_default("3") == 0
    assert patcher.sharp_picture_hd_or_default(True) == 0
    assert patcher.SHARP_PICTURE_HD_DEFAULT == 0 and patcher.SHARP_PICTURE_HD_OWNERS_DEFAULT == 4


def test_the_choice_or_the_folders_own(tmp_path):
    folder = tmp_path / patcher.SKIN_TONES_FOLDER
    folder.mkdir()
    assert patcher.read_sharp_picture_hd(tmp_path) is None
    (folder / patcher.SHARP_PICTURE_INI).write_bytes(patcher.sharp_picture_ini_text("bars", "ai-4k", 50, 2))
    assert patcher.read_sharp_picture_hd(tmp_path) == 2
    (folder / patcher.SHARP_PICTURE_INI).write_bytes(patcher.sharp_picture_ini_text("bars", "ai-4k", 50))
    assert patcher.read_sharp_picture_hd(tmp_path) == 0
    assert patcher.sharp_picture_hd_for(Namespace(sharp_picture_hd=None)) is None
    assert patcher.sharp_picture_hd_for(Namespace(sharp_picture_hd=4)) == 4
    with pytest.raises(patcher.PatchError):
        patcher.sharp_picture_hd_for(Namespace(sharp_picture_hd=3))
    args = patcher.build_parser().parse_args(["apply", "--manifest", "m.json", "--sharp-picture-hd", "4"])
    assert args.sharp_picture_hd == 4
    assert patcher.build_parser().parse_args(["apply", "--manifest", "m.json"]).sharp_picture_hd is None


def _art(folder: Path, pictures: list[tuple[str, bytes, bytes]]) -> None:
    """A tiny 2x art folder: (listing key, the file the art was made from, the art PNG's bytes)."""
    folder.mkdir(parents=True)
    listing = []
    for i, (key, original, png) in enumerate(pictures):
        (folder / f"p{i}.png").write_bytes(png)
        listing.append({"source": key, "file": f"p{i}.png", "kind": "whole", "scale": 2, "logical_w": 1,
                        "logical_h": 1, "texture_w": 2, "texture_h": 2,
                        "source_sha256": hashlib.sha256(original).hexdigest(),
                        "png_sha256": hashlib.sha256(png).hexdigest()})
    (folder / "listing.json").write_text(json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf2",
                                                     "scale": 2, "pictures": listing}), encoding="utf-8")


def test_the_art_is_installed_for_the_files_the_build_has(tmp_path, monkeypatch):
    stock = b"stock map"
    _art(tmp_path / "art" / "2x", [("Images/map.png", stock, b"art of the stock map"),
                                   ("Images/gone.png", b"not in the build", b"art of a picture the build lacks")])
    monkeypatch.setattr(patcher, "HD_ART_FOLDERS", (tmp_path / "art",))
    out = tmp_path / "out"
    (out / "Images").mkdir(parents=True)
    (out / patcher.SKIN_TONES_FOLDER).mkdir()
    (out / "Images" / "map.png").write_bytes(stock)
    result = patcher.install_hd_art(out, 2)
    assert (result["scale"], result["pictures"], result["damaged"], result["no_art"]) == (2, 1, [], False)
    assert result["left_out"] == ["Images/gone.png"]
    index = (out / patcher.HD_ART_REL / "2x" / "index.txt").read_text(encoding="ascii").splitlines()
    files = {line.split("\t")[1]: line.split("\t")[2] for line in index if line.startswith("P\t")}
    assert list(files) == ["map.png"]
    assert (out / patcher.HD_ART_REL / "2x" / files["map.png"]).read_bytes() == b"art of the stock map"
    # beside the DLL, where vf2sharp_b200.dll looks ("HD Art\<k>x" in its own folder)
    assert patcher.HD_ART_REL == f"{patcher.SKIN_TONES_FOLDER}/HD Art"
    assert (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_DLL).parent == (out / patcher.HD_ART_REL).parent
    # Disabled: the folders go; HD on without art for its scale: none installed, said so
    assert patcher.install_hd_art(out, 0) == {"scale": 0, "pictures": 0, "left_out": [], "damaged": [],
                                              "no_art": False}
    assert not (out / patcher.HD_ART_REL).exists()
    patcher.install_hd_art(out, 2)
    assert patcher.install_hd_art(out, 4)["no_art"] is True and not (out / patcher.HD_ART_REL).exists()


def test_the_patchers_own_pictures_get_their_art_from_the_patched_folder(tmp_path, monkeypatch):
    # The art pipeline keys this patcher's pictures "vf2fp/<the file's place in the patched folder>".
    body, swapped = b"patcher body frame", b"patcher's foosball table"
    _art(tmp_path / "art" / "2x", [
        ("Images/Furniture/Foosball.png", b"stock foosball table", b"art of the stock table"),
        ("vf2fp/Images/Furniture/Foosball.png", swapped, b"art of the patcher's table"),
        ("vf2fp/Images/VillagerBodies/Female/Body_50/Frame00.png", body, b"art of the body frame"),
        ("vf2fp/OptionalVisualMods/bird.png", b"an option not applied", b"art of the option")])
    monkeypatch.setattr(patcher, "HD_ART_FOLDERS", (tmp_path / "art",))
    out = tmp_path / "out"
    (out / patcher.SKIN_TONES_FOLDER).mkdir(parents=True)
    for rel, data in (("Images/Furniture/Foosball.png", swapped),
                      ("Images/VillagerBodies/Female/Body_50/Frame00.png", body)):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
    (tmp_path / "outside.png").write_bytes(b"outside")
    result = patcher.install_hd_art(out, 2)
    assert result["pictures"] == 2 and result["damaged"] == []
    assert sorted(result["left_out"]) == ["Images/Furniture/Foosball.png", "vf2fp/OptionalVisualMods/bird.png"]
    index = (out / patcher.HD_ART_REL / "2x" / "index.txt").read_text(encoding="ascii").splitlines()
    files = {line.split("\t")[1]: line.split("\t")[2] for line in index if line.startswith("P\t")}
    assert sorted(files) == ["foosball.png", "frame00.png"]
    assert (out / patcher.HD_ART_REL / "2x" / files["foosball.png"]).read_bytes() == b"art of the patcher's table"
    # a key outside the game folder: package_hd_art refuses the whole listing before anything is written (a name in
    # the listing that is not a relative path of plain names), so the art already installed stays as it was
    _art(tmp_path / "forged" / "2x", [
        ("vf2fp/Images/Furniture/Foosball.png", swapped, b"other art of the patcher's table"),
        ("vf2fp/../outside.png", b"outside", b"art of a file outside the game")])
    monkeypatch.setattr(patcher, "HD_ART_FOLDERS", (tmp_path / "forged",))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="listing refused"):
        patcher.install_hd_art(out, 2)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_the_settings_file_is_written_with_hdscale_and_the_art(tmp_path, monkeypatch):
    _art(tmp_path / "art" / "4x", [("Images/map.png", b"stock map", b"art")])
    listing = json.loads((tmp_path / "art" / "4x" / "listing.json").read_text(encoding="utf-8"))
    listing["scale"] = 4
    (tmp_path / "art" / "4x" / "listing.json").write_text(json.dumps(listing), encoding="utf-8")
    monkeypatch.setattr(patcher, "HD_ART_FOLDERS", (tmp_path / "art",))
    out = tmp_path / "out"
    (out / "Images").mkdir(parents=True)
    (out / "Images" / "map.png").write_bytes(b"stock map")
    (out / patcher.SKIN_TONES_FOLDER).mkdir()
    (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_DLL).write_bytes(b"MZ")
    lines, log = [], []
    args = Namespace(sharp_picture_fit=None, sharp_picture_style=None, sharp_picture_strength=None, sharp_picture_hd=4)
    patcher.write_sharp_picture_fit(args, out, {patcher.SHARP_PICTURE_SETTING}, log, emit=lines.append)
    ini = (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI).read_bytes()
    assert ini.endswith(b"HDScale=4\r\n")
    assert (out / patcher.HD_ART_REL / "4x" / "index.txt").is_file()
    assert lines == ["HD Graphics: 1 HD picture(s) installed for 4x (0 left as the game's own)."]
    # the folder's own scale is kept when the run names none; the filter's DLL off: no file, no art
    args.sharp_picture_hd = None
    patcher.write_sharp_picture_fit(args, out, {patcher.SHARP_PICTURE_SETTING}, log,
                                    kept_hd=patcher.read_sharp_picture_hd(out))
    assert (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI).read_bytes().endswith(b"HDScale=4\r\n")
    patcher.write_sharp_picture_fit(args, out, set(), log, kept_hd=4)
    assert not (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI).exists()
    assert not (out / patcher.HD_ART_REL).exists()


def test_the_upscaling_tab_row_and_presets(tmp_path):
    import offline_vf2_patcher_gui as gui
    settings = tmp_path / "settings.json"
    assert gui.load_picture_hd(settings) == 0                             # Disabled by default
    gui.save_picture_hd(4, settings)
    assert gui.load_picture_hd(settings) == 4
    assert json.loads(settings.read_text(encoding="utf-8"))[gui.PICTURE_HD_SETTING_KEY] == {"vf2": 4}
    gui.save_picture_hd(3, settings)
    assert gui.load_picture_hd(settings) == 0
    assert gui.PICTURE_HD_CHOICES == ((0, "Disabled"), (2, "2x HD Graphics"), (4, "4x HD Graphics"))
    assert "**Needs Fix Vanilla Game Bugs**" in gui.PICTURE_HD_HELP
    # HD on ships the filter's DLL even with the filter's switch off (as Stretch to Screen does)
    assert gui.upscaling_companion_needed(False, "off", 2) and gui.upscaling_companion_needed(False, "off", 4)
    assert not gui.upscaling_companion_needed(False, "off", 0)
    source = (ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
    defaults = source.split("    def select_default_settings(self) -> None:", 1)[1].split("\n    def ", 1)[0]
    owners = source.split("    def select_owners_default_settings(self) -> None:", 1)[1].split("\n    def ", 1)[0]
    assert "self._set_picture_hd(patcher.SHARP_PICTURE_HD_DEFAULT)" in defaults
    assert "self._set_picture_hd(patcher.SHARP_PICTURE_HD_OWNERS_DEFAULT)" in owners
    assert "sharp_picture_hd=self.picture_hd()," in source
    tab = source.split("    def _build_picture_tab(self, tab: ttk.Frame) -> None:", 1)[1].split("\n    def ", 1)[0]
    assert "self._build_picture_hd(self.upscaling_hd_frame)" in tab
    build = source.split("    def upscaling_build(self", 1)[1].split("\n    def ", 1)[0]
    assert "UPSCALING_HD_NEEDS" in build and "upscaling_companion_needed(filter_on, fit, hd)" in build
    # the bundle ships work/'s copies: they are the same files
    for name in ("offline_vf2_patcher.py", "offline_vf2_patcher_gui.py", "package_hd_art.py"):
        assert (ROOT / "work" / name).read_bytes() == (ROOT / "src" / name).read_bytes(), name


def test_the_release_ships_the_install_step_and_the_art():
    import export_offline_patch_bundle as X
    assert "package_hd_art.py" in X.GUI_TOOL_FILES
    assert X.HD_ART_SOURCE == ROOT / "assets" / "hd_art" / "vf2"
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert 'rel = "hd_art/" + rel.split("/", 1)[1]' in source
    # where the patcher looks for it in the download: hd_art/<k>x beside its modules
    assert patcher.HD_ART_FOLDERS[0] == Path(patcher.__file__).resolve().parent / "hd_art"
    assert patcher.HD_ART_FOLDERS[1] == ROOT / "assets" / "hd_art" / "vf2"


# ---- the owner's pictures of 2026-12-28 --------------------------------------------------------------------------

def test_a_toned_row_is_never_made_from_a_sheet_that_was_released():
    """Black boxes, or no body, where the people are: a sheet released for the memory budget keeps its scale (tex_k),
    so only its texture says it is loaded; a toned row made without it was empty, and kept."""
    body = RENDER[RENDER.index("static IDirect3DTexture9 *hd_derive_row("):]
    body = body[:body.index("\n}\n")]
    wait = body.index("if ((sheet->tex == NULL || !HD_ART_LOADED(sheet)) && !hd_source_ready(sheet)) return NULL;")
    still = body.index("if (sheet->tex == NULL || !HD_ART_LOADED(sheet) || sheet->tex_k != k) return NULL;")
    assert wait < still < body.index("hd_upload_rows(") < body.index("hd_art_draw(")


def test_an_enlarged_picture_is_filtered_inside_its_own_box_and_by_its_alpha():
    """Thin lines through panels and gray outlines around icons: the card's own LINEAR filter also took the texels
    beside the drawn part, and the (often black or white) color under clear pixels."""
    draw = RENDER[RENDER.index("static void hd_draw_cmd("):]
    draw = draw[:draw.index("\n}\n")]
    soft = draw[draw.index("if (filter == D3DTEXF_LINEAR) {"):]
    assert "s->tex_w, s->tex_h, D3DTEXF_POINT);" in soft[:soft.index("break;")]
    source = SHADERS.read_text(encoding="utf-8")
    fn = source[source.index("hd_soft"):]
    assert "clamp(" in fn and ".a" in fn
    names = ("ps_soft_tex", "ps_soft_sdl", "ps_soft_ex", "ps_soft_tint")
    bat = BUILD_BAT.read_text(encoding="utf-8")
    for name in names:
        assert re.search(r"float4 %s\(" % name, source), name
        assert name in bat and f"g_hd_{name}, &hd_{name})" in RENDER and f"SP_RELEASE(hd_{name});" in RENDER, name


def test_a_big_picture_needs_no_single_large_piece_of_memory():
    """People who were only a head: the sheet of bodies is 50 MB, and the game (2 GB of addresses, HD art and toned
    people in it) had no free piece that long, so the dynamic texture could not be written and nothing was drawn."""
    body = RENDER[RENDER.index("static IDirect3DTexture9 *hd_upload_bands("):]
    body = body[:body.index("\n}\n")]
    assert "hd_art_create(w, h, made)" in body and "hd_art_fill(t, w, made, pixels, pitch, y, n)" in body
    assert "D3DUSAGE_DYNAMIC" not in body and "hd_upload_pixels" not in body
    assert body.index("IDirect3DTexture9_Release(t);") < body.rindex("return t;")
    pick = RENDER[RENDER.index("static IDirect3DTexture9 *hd_upload_picture("):]
    pick = pick[:pick.index("\n}\n")]
    assert "big ? hd_upload_bands(s->surface) : hd_upload_pixels(s->surface)" in pick
    assert "if (t == NULL) t = big ?" in pick and "hd_log(" in pick, "the other way next, and never silent"
    ready = RENDER[RENDER.index("static int hd_source_ready(hd_surf *s) {"):]
    ready = ready[:ready.index("\n}\n")]
    assert "hd_upload_picture(s)" in ready and "hd_upload_pixels(" not in ready


def test_the_question_before_a_patch_says_how_much_memory_the_game_needs():
    import offline_vf2_patcher_gui as gui
    plenty = gui.memory_text(4, (31.4, 9.0))
    assert "with 4x HD Graphics: about %s GB, and up to about %s GB" % (gui.MEMORY_USE_GB[4], gui.MEMORY_MOST_GB[4]) in plenty
    assert "This PC has 31.4 GB, and 9.0 GB is free now." in plenty and "Closing the game frees it all." in plenty
    assert "may not be enough" not in plenty
    assert "set HD Graphics to Disabled" in gui.memory_text(2, (8.0, 1.2))
    off = gui.memory_text(0, (4.0, 0.7))
    assert "with HD Graphics off: about %s GB" % gui.MEMORY_USE_GB[0] in off
    assert "Close other programs" in off and "Upscaling" not in off
    assert "This PC has" not in gui.memory_text(0, None)                   # Windows did not say
    total, free = gui.pc_memory_gb()
    assert 0 < free < total
    source = Path(gui.__file__).read_text(encoding="utf-8")
    assert "memory_text(self.picture_hd(), pc_memory_gb())" in source.split("def start_apply", 1)[1].split("\n    def ", 1)[0]
