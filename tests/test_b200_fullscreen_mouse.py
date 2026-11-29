"""Fix Vanilla Game Bugs: in full screen, or in any window bigger than the game's 1024x768 picture, the mouse acts
where the pointer is (vf2fsmouse_b200.dll, runtime/native/b200fsmouse; a port of the Virtual Families 1 Fun
Patcher's vf1fsmouse.dll, #116, itself the Virtual Villagers Fun Patcher's "VVFP Fullscreen Mouse.dll").

Layers (nothing here starts the game; there is no live test):

* always: the sites module, the header, the DLL source, the Outfit Pictures DLL that starts it and the exporter agree;
  the source holds no game address and only writes the two import table entries;
* with the matrix's executables (VF2_B200_MATRIX_GLOB; the core variant, the folder ending "-core", is the one the
  pins are taken from, or VF2_FSMOUSE_CORE_EXE): capstone + pefile prove every pin and every caller, the header is a
  fresh render, a damaged executable and an executable with one more caller are refused, the image moved by a
  relocation delta resolves the same, and EVERY executable of the matrix resolves with exactly the ten
  SDL_GetMouseState calls and the one warp, all in stock engine functions;
* with the desktop object files (VF2_DESKTOP_OBJ_DIR, else work/desktop_obj_files): each pin is the named engine
  function of ldwGameWindow.obj / ldwEventManager.obj, byte for byte (no patcher code reads the mouse);
* with Visual Studio and the game's SDL2.dll as well (VF2_VCVARS32, VF2_VANILLA_GAME_DIR or
  work/vanilla_runtime_payload): the DLL builds with /W4 /WX, and fullscreen_mouse_harness.c maps the core
  executable and runs ITS OWN event pump and GetCursorPos against a real window on a private desktop: stock, the
  game reads window pixels in every window bigger than its picture and in full screen; with the companion it reads
  the picture's pixel every time; with an SDL2.dll that differs by one byte, or with one more caller of
  SDL_GetMouseState written into the game's code, the companion installs nothing.
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native" / "b200fsmouse"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))

import b200_fsmouse_sites as S  # noqa: E402

SOURCE = (NATIVE / "b200fsmouse.cpp").read_text(encoding="utf-8")
OUTFITS = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32")
SDL_SHA256 = "D197286029C12F95C519BB7F7E41D07C20CA134E66FD7E2B59015ED11551FABD"
CHANGED_BYTE_RVA = 0xBBF23            # cmp dword ptr [edx+0xC4], 0 -> 1: the same while a logical size is set
OBJS = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")


def G():
    pytest.importorskip("capstone")
    pytest.importorskip("pefile")
    import gen_b200_fsmouse_sites as gen
    return gen


def matrix() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name) if pattern else []
    return exes


def core_exe() -> str:
    path = os.environ.get("VF2_FSMOUSE_CORE_EXE") or next(
        (p for p in matrix() if Path(p).parent.name.endswith("-core")), None)
    if not path or not Path(path).is_file():
        pytest.skip("no core executable (VF2_FSMOUSE_CORE_EXE, or a -core folder in VF2_B200_MATRIX_GLOB)")
    return path


def sdl2_dll() -> Path:
    path = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload") / "SDL2.dll"
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest().upper() != SDL_SHA256:
        pytest.skip("the game's SDL2.dll (2.0.3) is not in VF2_VANILLA_GAME_DIR / work/vanilla_runtime_payload")
    return path


# ===================================================================== always
def test_the_sites_hold_ten_callers_and_one_warp():
    assert S.MOUSE_STATE_CALLS == 10 and S.WARP_CALLS == 1
    assert set(S.OBJ_SYMBOLS) == {p.name for p in S.PINS}
    assert {o for o in S.OBJ_SYMBOLS.values()} and all(f in ("ldwGameWindow.obj", "ldwEventManager.obj")
                                                         for f, _s in S.OBJ_SYMBOLS.values())


def test_header_is_the_sites_module():
    header = (NATIVE / "b200fsmouse_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char fpin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        assert bytes(int(x, 16) for x in m.group(1).split(", ")) == pin.bytes, pin.name
        m = re.search(r"static const unsigned short fpinmouse_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert tuple(int(x, 16) for x in m.group(1).split(", ")) == (pin.mouse or (0,)), pin.name
    assert f"#define FSM_MOUSE_STATE_CALLS {S.MOUSE_STATE_CALLS}u" in header
    assert f"#define FSM_WARP_CALLS {S.WARP_CALLS}u" in header


def test_the_source_has_no_game_address_and_writes_only_the_two_entries():
    text = re.sub(r"//[^\n]*", "", SOURCE)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
    assert not found, found
    assert SOURCE.count("fm_set(") == 3          # the definition and the two entries
    assert "fm_set(state_slot, (void *)fm_mouse_state);" in SOURCE and "fm_set(warp_slot, (void *)fm_warp);" in SOURCE
    for never in ("WriteProcessMemory", "CreateFile", "WriteFile", "OutputDebugString", "printf", "MessageBox",
                  "LoadLibrary"):
        assert never not in SOURCE, never
    # installs only after the proof, and only with the game's one window
    start = SOURCE[SOURCE.index("B200FullscreenMouse_Startup(void) {"):]
    assert start.index("fm_every_caller_known(module, state_slot, warp_slot)") < start.index("fm_set(state_slot")
    assert start.index("fm_game_renderer(sdl)") < start.index("fm_set(state_slot")


def test_the_outfit_pictures_dll_starts_it():
    startup = OUTFITS[OUTFITS.index('extern "C" __declspec(dllexport) void __cdecl B200Outfits_Startup() {'):]
    startup = startup[:startup.index("\n}\n")]
    call = 'StartFixCompanion(L"vf2fsmouse_b200.dll", "B200FullscreenMouse_Startup");'
    assert OUTFITS.count(call) == 1 and call in startup
    assert startup.index(call) < startup.index("bool on = SettingOn();")
    assert S.STARTUP_EXPORT in SOURCE and S.DLL_NAME == "vf2fsmouse_b200.dll"


def test_the_exporter_ships_it_behind_fix_vanilla_game_bugs():
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    assert X.FULLSCREEN_MOUSE_DLL_NAME == S.DLL_NAME
    row = next(s for s in X.SETTINGS if s["id"] == "fix_vanilla_game_bugs")
    assert S.DLL_NAME in row["description"] and "full screen" in row["description"]
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '"--fullscreen-mouse-dll"' in rel and 'build" / "vf2fsmouse_b200.dll"' in rel


# ===================================================================== the executables
def test_every_site_is_proved_against_the_core_executable():
    G().validate(Path(core_exe()).read_bytes())


def test_committed_header_is_a_fresh_render():
    gen = G()
    assert (NATIVE / "b200fsmouse_sites.h").read_text() == gen.render_header(gen.validate(Path(core_exe()).read_bytes()))


@pytest.mark.parametrize("pin", S.PINS, ids=[p.name for p in S.PINS])
def test_a_damaged_executable_is_refused(pin):
    gen = G()
    data = bytearray(Path(core_exe()).read_bytes())
    parsed = gen.Exe(bytes(data))
    off = parsed.pe.get_offset_from_rva(pin.va - parsed.base)
    mask = gen.pin_mask(pin, parsed)
    k = next(i for i in range(len(pin.bytes)) if not mask[i])
    data[off + k] ^= 0x01
    with pytest.raises(gen.SiteError):
        gen.validate(bytes(data))


def test_one_more_caller_anywhere_is_refused():
    """A new SDL_GetMouseState call (in int3 padding of the code) is a caller the DLL does not know."""
    gen = G()
    raw = Path(core_exe()).read_bytes()
    model = gen.validate(raw)
    exe = gen.Exe(raw)
    thunk = gen.resolve(exe, model)["mouse_thunk"]
    text = next(s for s in exe.pe.sections if s.Name.startswith(b".text"))
    body = text.get_data()
    j = body.index(b"\xCC" * 5)
    va = exe.base + text.VirtualAddress + j
    data = bytearray(raw)
    data[text.PointerToRawData + j:text.PointerToRawData + j + 5] = b"\xE8" + struct.pack("<i", thunk - (va + 5))
    with pytest.raises(gen.SiteError, match="not the pinned calls"):
        gen.validate_variant(bytes(data), model)
    # a jmp to the thunk (a tail call) is just as unknown
    data[text.PointerToRawData + j] = 0xE9
    with pytest.raises(gen.SiteError, match="not the pinned calls"):
        gen.validate_variant(bytes(data), model)


def test_the_game_cannot_convert_the_mouse_itself():
    gen = G()
    exe = gen.Exe(Path(core_exe()).read_bytes())
    for name in S.CONVERSION_IMPORTS:
        assert name not in exe.imports, name


def test_every_matrix_executable_resolves():
    exes = matrix()
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix's executables")
    gen = G()
    model = gen.validate(Path(core_exe()).read_bytes())
    for path in exes:
        got = gen.validate_variant(Path(path).read_bytes(), model)
        assert len(got["mouse_calls"]) == 10 and len(got["warp_calls"]) == 1, path
        assert set(got["pins"]) == {p.name for p in S.PINS}, path


def test_each_pin_is_the_engine_function_of_its_object_file():
    if not (OBJS / "ldwGameWindow.obj").is_file():
        pytest.skip("no desktop object files (VF2_DESKTOP_OBJ_DIR / work/desktop_obj_files)")

    def function(obj: Path, symbol: str):
        d = obj.read_bytes()
        _m, nsec, _ts, symptr, nsym, opt, _ch = struct.unpack_from("<HHIIIHH", d, 0)
        strtab = symptr + nsym * 18
        syms, i = [], 0
        while i < nsym:
            o = symptr + i * 18
            raw = d[o:o + 8]
            if raw[:4] == b"\0\0\0\0":
                off = struct.unpack_from("<I", raw, 4)[0]
                name = d[strtab + off:d.index(b"\0", strtab + off)].decode()
            else:
                name = raw.rstrip(b"\0").decode("latin1")
            value, sec, typ, cls, aux = struct.unpack_from("<IhHBB", d, o + 8)
            syms.append((name, value, sec, typ, cls))
            syms += [None] * aux
            i += 1 + aux
        for s in syms:
            if s and s[0] == symbol and s[4] == 2 and s[1] == 0 and s[2] > 0:
                o = 20 + opt + (s[2] - 1) * 40
                _vs, _va, size, rawptr, relptr, _ln, nrel, _nl, _c = struct.unpack_from("<IIIIIIHHI", d, o + 8)
                code, mask = d[rawptr:rawptr + size], bytearray(size)
                for r in range(nrel):
                    va = struct.unpack_from("<I", d, relptr + r * 10)[0]
                    mask[va:va + 4] = b"\1\1\1\1"
                return code, bytes(mask)
        raise AssertionError(f"{symbol} is not in {obj.name}")

    for pin in S.PINS:
        obj, symbol = S.OBJ_SYMBOLS[pin.name]
        code, mask = function(OBJS / obj, symbol)
        assert len(code) >= len(pin.bytes), pin.name
        for k, b in enumerate(pin.bytes):
            assert mask[k] or code[k] == b, (pin.name, hex(k))
        for o in pin.mouse + pin.warp:
            assert code[o] == 0xE8 and mask[o + 1], (pin.name, hex(o))


# ===================================================================== the game's own pump in a real window
@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    gen = G()
    pefile = pytest.importorskip("pefile")
    sdl = sdl2_dll()
    exe = core_exe()
    model = gen.validate(Path(exe).read_bytes())
    sites = gen.harness_sites(Path(exe).read_bytes(), model)
    out = tmp_path_factory.mktemp("fullscreen_mouse")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200fsmouse.bat"), "harness"],
                       capture_output=True, text=True, env={**os.environ, "VF2_FSMOUSE_BUILD_DIR": str(out)})
    assert r.returncode == 0, r.stdout + r.stderr          # /W4 /WX
    stock = out / "sdl"
    stock.mkdir()
    shutil.copy2(sdl, stock / "SDL2.dll")
    changed = out / "sdl_changed"
    changed.mkdir()
    data = bytearray(sdl.read_bytes())
    offset = pefile.PE(data=bytes(data), fast_load=True).get_offset_from_rva(CHANGED_BYTE_RVA)
    assert data[offset - 6:offset + 1] == b"\x83\xba\xc4\x00\x00\x00\x00"
    data[offset] = 1
    (changed / "SDL2.dll").write_bytes(bytes(data))
    return out, stock, changed, exe, sites


def run(harness, mode: str) -> str:
    out, stock, changed, exe, sites = harness
    args = [str(out / "fullscreen_mouse_harness.exe"), str(changed if mode == "refused" else stock), exe,
            "%X" % sites["pump"], "%X" % sites["event_manager_get"], "%X" % sites["handle_mouse"],
            "%X" % sites["get_cursor_pos"], mode]
    if mode != "stock":
        args.append(str(out / "vf2fsmouse_b200_test.dll"))
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\nFAIL " not in "\n" + r.stdout
    return r.stdout


def test_the_shipped_dll_exports_and_imports(harness):
    pefile = pytest.importorskip("pefile")
    out = harness[0]
    pe = pefile.PE(str(out / S.DLL_NAME))
    assert pe.FILE_HEADER.Machine == 0x14C
    assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name} == {S.STARTUP_EXPORT,
                                                                                       S.INSTALLED_EXPORT}
    assert {e.dll.decode().upper() for e in pe.DIRECTORY_ENTRY_IMPORT} == {"KERNEL32.DLL"}


def test_stock_reads_window_pixels(harness):
    text = run(harness, "stock")
    for line in ("ok A. a window of the picture's own size: stock, a window of the picture's own size is right",
                 "ok E. back to a window of the picture's own size: stock, a window of the picture's own size is right"):
        assert line in text
    for label in ("B. a window 1.25 times the picture", "C. a wide window (black bars at the sides)",
                  "D. full screen (the game's own full screen, 0x1001)"):
        assert re.search(r"ok %s: stock, the game reads window pixels, off by up to [1-9]\d* picture pixels"
                         % re.escape(label), text), label
    assert "== 11 check(s), 0 failure(s) ==" in text


def test_with_the_companion_the_game_reads_the_pointer(harness):
    text = run(harness, "fixed")
    assert "ok companion installed with the stock SDL 2.0.3 and game" in text
    assert "ok the game's two import table entries are the companion's" in text
    for label in ("A. a window of the picture's own size", "B. a window 1.25 times the picture",
                  "C. a wide window (black bars at the sides)", "D. full screen (the game's own full screen, 0x1001)",
                  "E. back to a window of the picture's own size"):
        assert f"ok {label}: the game reads the picture's pixel under the pointer, exactly" in text
        assert f"ok {label}: the game's GetCursorPos is the picture's pixel too (9 moves)" in text
        assert f"ok {label}: the pointer warp lands on the same picture pixel (game -> window -> game)" in text
    assert "== 22 check(s), 0 failure(s) ==" in text


def test_another_sdl2_dll_installs_nothing(harness):
    text = run(harness, "refused")
    assert "ok companion refuses a changed SDL2.dll" in text
    assert "ok the game's import table entries are still SDL2.dll's own" in text
    assert "stock, the game reads window pixels" in text


def test_a_caller_it_does_not_know_installs_nothing(harness):
    text = run(harness, "unknown")
    assert "one more SDL_GetMouseState call written at" in text
    assert "ok companion refuses a game with a caller it does not know" in text
    assert "ok the game's import table entries are still SDL2.dll's own" in text
    assert "stock, the game reads window pixels" in text
