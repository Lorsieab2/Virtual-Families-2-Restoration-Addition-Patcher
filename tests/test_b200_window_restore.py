"""Fix Vanilla Game Bugs: the picture no longer freezes when a maximized or full screen game window comes back from
being minimized (vf2winrestore_b200.dll, runtime/native/b200winrestore; a port of the Virtual Families 1 Fun
Patcher's vf1winrestore.dll, #116, itself the Virtual Villagers Fun Patcher's "VVFP Window Restore.dll").

Layers (nothing here starts the game; there is no live test):

* always: the DLL's source holds no game address, writes no code, only hooks the game thread's messages; the
  Outfit Pictures DLL starts it; the exporter ships it behind Fix Vanilla Game Bugs; the docs say so;
* with the game's SDL2.dll (VF2_VANILLA_GAME_DIR, else work/vanilla_runtime_payload; SHA-256 pinned): the
  companion's three stock byte checks are SDL's bytes;
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and window_restore_harness.c drives a real
  SDL window through the real window manager on a private desktop: stock, a maximized window and a full screen
  window made from one come back with the renderer hidden (the frozen picture); with the companion's test build,
  started once the window exists, every case draws again; started by the REAL shipped vf2outfits_b200.dll's
  B200Outfits_Startup the same; with an SDL2.dll that differs by one byte the companion installs nothing;
* with an executable of the matrix (VF2_B200_MATRIX_GLOB): its window is made resizable and its full screen is
  "full screen desktop" (the stock facts the fix relies on).
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native" / "b200winrestore"
SOURCE = (NATIVE / "b200winrestore.c").read_text(encoding="utf-8")
OUTFITS = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
CHECKS = {0xECBF9: 93, 0xEB3B0: 44, 0xBBEC1: 69}   # RVA -> length (WR_CHECKS)
CHANGED_BYTE_RVA = 0xECC19          # the MAXIMIZED event's data1 push (6A 00 -> 6A 01): harmless, but not stock
DLL_NAME = "vf2winrestore_b200.dll"


def sdl2_dll() -> Path:
    path = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload") / "SDL2.dll"
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest().upper() != SDL_SHA256:
        pytest.skip("the game's SDL2.dll (2.0.3) is not in VF2_VANILLA_GAME_DIR / work/vanilla_runtime_payload")
    return path


def c_bytes(name: str) -> bytes:
    body = SOURCE[SOURCE.index(f"static const unsigned char {name}[] = {{"):]
    body = body[body.index("{") + 1:body.index("};")]
    return bytes(int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", body))


# ===================================================================== always
def test_it_writes_no_code_and_only_hooks_messages():
    for never in ("WriteProcessMemory", "VirtualProtect", "VirtualAlloc", "CreateFile", "WriteFile",
                  "OutputDebugString", "printf", "MessageBox", "LoadLibrary"):
        assert never not in SOURCE, never
    assert SOURCE.count("SetWindowsHookExW(WH_CALLWNDPROC, wr_hook, NULL, GetCurrentThreadId())") == 1
    assert "version.major != 2 || version.minor != 0 || version.patch != 3" in SOURCE
    assert 'GetPropW(window, L"SDL_WindowData") == NULL' in SOURCE
    # the one message it sends: SIZE_RESTORED, only after a SIZE_MINIMIZED, before SIZE_MAXIMIZED goes on
    assert SOURCE.count("SendMessageW(") == 1
    assert "SendMessageW(window, WM_SIZE, SIZE_RESTORED, size);" in SOURCE
    assert "kind == SIZE_MAXIMIZED && g_minimized == window && !g_inside" in SOURCE
    code = re.sub(r"/\*.*?\*/", "", SOURCE, flags=re.S)
    assert not [x for x in re.findall(r"0x[0-9A-Fa-f]{6,8}\b", code) if int(x, 16) >= 0x400000], \
        "a game address in the source"


def test_the_checks_cover_the_three_places():
    assert len(c_bytes("WR_WM_SIZE")) == CHECKS[0xECBF9]
    assert len(c_bytes("WR_MAXIMIZED")) == CHECKS[0xEB3B0]
    assert len(c_bytes("WR_RENDER_WATCH")) == CHECKS[0xBBEC1]
    table = re.findall(r"\{0x([0-9A-F]+)u, \(unsigned int\)sizeof (\w+), \2\}", SOURCE)
    assert [int(a, 16) for a, _n in table] == list(CHECKS)


def test_the_outfit_pictures_dll_starts_it():
    """The executable's loader starts vf2outfits_b200.dll while .vf2bugs is 1, on the game's thread after ldwGame's
    constructor made the window; that DLL starts this one first thing, whatever its own switch says."""
    startup = OUTFITS[OUTFITS.index("extern \"C\" __declspec(dllexport) void __cdecl B200Outfits_Startup() {"):]
    startup = startup[:startup.index("\n}\n")]
    call = 'StartFixCompanion(L"vf2winrestore_b200.dll", "B200WindowRestore_Startup");'
    assert OUTFITS.count(call) == 1 and call in startup
    assert startup.index(call) < startup.index("bool on = SettingOn();")
    assert "LoadLibraryW(path);" in OUTFITS and "GetProcAddress(module, startup);" in OUTFITS
    assert "B200WindowRestore_Startup" in SOURCE


def test_the_exporter_ships_it_behind_fix_vanilla_game_bugs():
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    assert X.WINDOW_RESTORE_DLL_NAME == DLL_NAME
    row = next(s for s in X.SETTINGS if s["id"] == "fix_vanilla_game_bugs")
    assert DLL_NAME in row["description"] and "frozen picture" in row["description"]
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '"--window-restore-dll"' in rel and 'build" / "vf2winrestore_b200.dll"' in rel


def test_docs_describe_the_fix():
    for path in (ROOT / "README.md", ROOT / "Transparency Log.txt", ROOT / "docs" / "Transparency Log.txt",
                 ROOT / "How to Use.txt"):
        text = path.read_text(encoding="utf-8")
        assert "frozen picture" in text, path


# ===================================================================== the game's SDL2.dll
@pytest.mark.parametrize("rva", sorted(CHECKS))
def test_the_companions_checks_are_sdl_203s_bytes(rva):
    pefile = pytest.importorskip("pefile")
    img = pefile.PE(str(sdl2_dll())).get_memory_mapped_image()
    name = {0xECBF9: "WR_WM_SIZE", 0xEB3B0: "WR_MAXIMIZED", 0xBBEC1: "WR_RENDER_WATCH"}[rva]
    assert img[rva:rva + CHECKS[rva]] == c_bytes(name)


# ===================================================================== the matrix: the stock facts
def _matrix():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name) if pattern else []
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix's executables")
    return exes


def test_every_matrix_window_is_resizable_and_its_full_screen_is_full_screen_desktop():
    sys.path.insert(0, str(RUNTIME))
    sys.path.insert(0, str(RUNTIME / "tools"))
    import gen_b200_fsmouse_sites as G
    exes = _matrix()
    # the pins are the core the Fullscreen Mouse sites were taken from (VF2_FSMOUSE_CORE_EXE), as in
    # tests/test_b200_fullscreen_mouse.py; a newer matrix's own core links elsewhere and only resolves against them
    core = os.environ.get("VF2_FSMOUSE_CORE_EXE") or next((p for p in exes if Path(p).parent.name.endswith("-core")), None)
    if core is None:
        pytest.skip("no core variant in VF2_B200_MATRIX_GLOB")
    model = G.validate(Path(core).read_bytes())
    for path in exes:
        exe = G.Exe(Path(path).read_bytes())
        ctor = G.resolve(exe, model)["pins"]["gw_impl_ctor"]
        body = exe.read(ctor, 0x2E0)
        # SDL_CreateWindow(title, centered, centered, w, h, 0x20): push 20h right before the size pushes
        assert body[0x116:0x118] == b"\x6A\x20", path
        # starting in full screen: SDL_SetWindowFullscreen(window, 1001h)
        assert body[0x287:0x28C] == b"\x68\x01\x10\x00\x00", path
        mfs = exe.read(G.resolve(exe, model)["pins"]["gw_make_full_screen"], 0x78)
        assert mfs[0x5D:0x62] == b"\x68\x01\x10\x00\x00", path


# ===================================================================== a real window, the game's SDL2.dll
@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    pefile = pytest.importorskip("pefile")
    sdl = sdl2_dll()
    out = tmp_path_factory.mktemp("window_restore")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200winrestore.bat"), "harness"],
                       capture_output=True, text=True, env={**os.environ, "VF2_WINRESTORE_BUILD_DIR": str(out)})
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    stock = out / "sdl"
    stock.mkdir()
    shutil.copy2(sdl, stock / "SDL2.dll")
    changed = out / "sdl_changed"
    changed.mkdir()
    data = bytearray(sdl.read_bytes())
    offset = pefile.PE(data=bytes(data), fast_load=True).get_offset_from_rva(CHANGED_BYTE_RVA)
    assert data[offset] == 0
    data[offset] = 1
    (changed / "SDL2.dll").write_bytes(bytes(data))
    return out, stock, changed


def run(harness, mode: str, companion: Path | None = None) -> str:
    out, stock, changed = harness
    args = [str(out / "window_restore_harness.exe"), str(changed if mode == "refused" else stock), mode]
    if mode != "stock":
        args.append(str(companion or out / "vf2winrestore_b200_test.dll"))
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    out, _stock, _changed = harness
    for name, exports in ((DLL_NAME, {"B200WindowRestore_Startup", "B200WindowRestore_Installed"}),
                          ("vf2winrestore_b200_test.dll", {"B200WindowRestore_Startup", "B200WindowRestore_Installed",
                                                           "B200WindowRestore_Resyncs"})):
        pe = pefile.PE(str(out / name))
        assert pe.FILE_HEADER.Machine == 0x14C, name
        assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == exports, name
        assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} <= {"USER32.DLL", "KERNEL32.DLL"}, name


def test_stock_freezes_a_maximized_window_and_full_screen_made_from_one(harness):
    text = run(harness, "stock")
    for line in ("ok B. stock: the maximized window comes back frozen",
                 "ok B. stock: still frozen after a click away and back",
                 "ok D. stock: back in full screen, frozen",
                 "ok D. stock: still frozen in full screen",
                 "ok C. back in full screen, drawing (stock SDL, both runs)"):
        assert line in text
    assert "== 18 check(s), 0 failure(s) ==" in text


def test_with_the_companion_nothing_freezes(harness):
    text = run(harness, "fixed")
    for line in ("ok companion installed with the stock SDL 2.0.3",
                 "ok B. the maximized window draws again when it comes back",
                 "ok B. SDL counts it maximized, not minimized",
                 "ok D. back in full screen, drawing",
                 "ok D. back over the whole screen (SDL put full screen back)",
                 "ok D. back again, drawing over the whole screen",
                 "ok E. back in full screen, drawing (stock SDL, both runs)",
                 "ok only B and D's two returns needed the companion"):
        assert line in text
    assert "== 22 check(s), 0 failure(s) ==" in text


def test_the_shipped_outfit_pictures_dll_starts_it(harness, tmp_path):
    """The REAL vf2outfits_b200.dll (built here) loads the companion from its own folder in B200Outfits_Startup:
    with no vf2outfits.ini its own fix stays off, and the companion is installed all the same."""
    out, _stock, _changed = harness
    folder = tmp_path / "Virtual Families 2 Patcher Files"
    folder.mkdir()
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200outfits.bat")],
                       capture_output=True, text=True, env={**os.environ, "VF2_OUTFITS_BUILD_DIR": str(folder)})
    assert r.returncode == 0, r.stdout + r.stderr
    for leftover in ("vf2outfits_b200.obj", "vf2outfits_b200.lib", "vf2outfits_b200.exp"):
        (folder / leftover).unlink(missing_ok=True)
    shutil.copy2(out / "vf2winrestore_b200_test.dll", folder / DLL_NAME)   # the test build: it counts its restores
    text = run(harness, "bridged", folder / "vf2outfits_b200.dll")
    for line in ("ok vf2outfits_b200.dll loaded vf2winrestore_b200.dll from its own folder",
                 "ok companion installed by vf2outfits_b200.dll's startup",
                 "ok B. the maximized window draws again when it comes back",
                 "ok D. back again, drawing over the whole screen",
                 "ok only B and D's two returns needed the companion"):
        assert line in text
    assert "== 23 check(s), 0 failure(s) ==" in text
    log = (folder / "vf2outfits.log").read_text(encoding="ascii")
    assert "B200WindowRestore_Startup: installed" in log
    assert "Outfit Pictures is off: the game is stock" in log


def test_another_sdl2_dll_installs_nothing(harness):
    text = run(harness, "refused")
    assert "ok companion refuses a changed SDL2.dll" in text
    assert "ok D. stock: back in full screen, frozen" in text
    assert "ok the refused companion never acted" in text


def test_the_exporter_records_both_sdl_fix_dlls(harness, tmp_path):
    """Records only for a build with the Outfit Pictures loader; both DLLs required, the shipped builds only."""
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    out = harness[0]
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200fsmouse.bat")], capture_output=True,
                       text=True, env={**os.environ, "VF2_FSMOUSE_BUILD_DIR": str(out)})
    assert r.returncode == 0, r.stdout + r.stderr
    wr, fm = out / DLL_NAME, out / "vf2fsmouse_b200.dll"
    manifest = {"OutfitPictures": {"companion_dll": "vf2outfits_b200.dll"}}
    assert X.sdl_fixes_asset_patches(tmp_path / "a", wr, fm, {}) == []
    records = X.sdl_fixes_asset_patches(tmp_path / "b", wr, fm, manifest)
    assert [x["file_path"] for x in records] == ["Virtual Families 2 Patcher Files/vf2winrestore_b200.dll",
                                                 "Virtual Families 2 Patcher Files/vf2fsmouse_b200.dll"]
    for rec in records:
        assert rec["requires"] == ["core_executable", "fix_vanilla_game_bugs"] and rec["remove_when_disabled"] is True
        staged = tmp_path / "b" / rec["source_path"]
        assert hashlib.sha256(staged.read_bytes()).hexdigest() == rec["source_sha256"]
    for bad in ((None, fm), (wr, None), (out / "vf2winrestore_b200_test.dll", fm), (fm, wr)):
        with pytest.raises(ValueError):
            X.sdl_fixes_asset_patches(tmp_path / "c", bad[0], bad[1], manifest)
