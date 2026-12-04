"""Add the Red Ball (vf2ball_b200.dll): Virtual Families 1's Ball as the Flea Market's first row.

* always: the names agree everywhere, the DLL holds no game address and writes only its two calls and the text
  override, the DLL's English is the sites' and the translation strings', the exporter's row and records, the
  Outfit Pictures DLL starts it, the release scripts build and pass it, the guide and the Game Mechanics facts;
* with the matrix's executables (VF2_B200_MATRIX_GLOB) or the core executable (VF2_B200_CORE_EXE):
  gen_b200_ball_sites.py proves every pin and cross-check on the core executable, the header is the one it writes,
  and the DLL's search finds both calls and the text record exactly once in every executable;
* with Visual Studio (VF2_VCVARS32): the test build of the real DLL runs in ball_harness.exe against stand-ins for
  the game's two list functions.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native" / "b200ball"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))

import b200_ball_sites as S  # noqa: E402
import offline_vf2_patcher as patcher  # noqa: E402

SOURCE = (NATIVE / "b200ball.cpp").read_text(encoding="utf-8")
OUTFITS = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
VCVARS = os.environ.get("VF2_VCVARS32")


def exporter():
    import export_offline_patch_bundle as ex
    return ex


def row() -> dict:
    return next(s for s in exporter().SETTINGS if s["id"] == S.SETTING)


def _c(text: str) -> str:
    """The C source without comments and string literals."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)


# ===================================================================== names and the DLL's source
def test_the_names_agree():
    ex = exporter()
    assert ex.RED_BALL_DLL_NAME == S.DLL_NAME and ex.RED_BALL_INI_NAME == S.INI_NAME
    assert ex.RED_BALL_INI_TEXT == f"[{S.INI_SECTION}]\r\n{S.INI_KEY}=1\r\n"
    assert f'"{S.STARTUP}"' in OUTFITS and f'L"{S.DLL_NAME}"' in OUTFITS
    assert f"{S.STARTUP}(" in SOURCE
    assert f'L"{S.INI_NAME}"' in SOURCE and f'L"{S.INI_KEY}"' in SOURCE and f'L"{S.INI_SECTION}"' in SOURCE
    header = (NATIVE / "b200ball_sites.h").read_text(encoding="utf-8")
    assert f"#define BALL_STATUS_MAGIC 0x{S.STATUS_MAGIC:X}u" in header
    assert f"#define BALL_ITEM 0x{S.BALL_ITEM:X}u" in header
    assert f'#define BALL_LONG_DESC_KEY "{S.BALL_LONG_DESC_KEY}"' in header


def test_the_source_has_no_game_address():
    for name in ("b200ball.cpp", "ball_harness.c", "b200ball_sites.h"):
        text = _c((NATIVE / name).read_text(encoding="utf-8"))
        found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000
                 and int(x, 16) != S.STATUS_MAGIC]
        assert not found, (name, found)


def test_the_dll_writes_only_the_two_calls_and_the_text():
    code = _c(SOURCE)
    assert code.count("VirtualProtect(") == 2            # one to open, one to close, around the two rel32 writes
    for never in ("WriteProcessMemory", "MessageBox", "LoadLibrary", "printf", "OutputDebugString"):
        assert never not in code, never
    assert code.count("CreateFileW(") == 1 and f'L"{S.LOG_NAME}"' in SOURCE   # its own log beside it, nothing else
    assert "BALL_RECORD_OVERRIDE" in SOURCE


def test_the_text_is_the_sites_and_the_translation_strings():
    literal = '"' + S.BALL_TEXT + '"'
    flat = re.sub(r'"\s*\n\s*"', "", SOURCE)               # adjacent literals joined
    assert flat.count(literal) >= 1
    assert re.search(r"TRA\(\s*\"" + re.escape(S.BALL_TEXT) + r"\",\s*" + str(S.BALL_TEXT_ROOM) + r"\)", flat)
    assert len(S.BALL_TEXT) <= S.BALL_TEXT_ROOM
    for where in ("src", "work"):
        strings = json.loads((ROOT / where / "vf2_patch_strings.json").read_text(encoding="utf-8"))
        hits = [e for e in strings["literals"] if e.get("english") == S.BALL_TEXT]
        assert len(hits) == 1, where
        assert hits[0]["max_length"] == S.BALL_TEXT_ROOM, where


# ===================================================================== the row, the exporter and the release
def test_the_row_is_on_by_default_and_names_its_need():
    r = row()
    assert r["label"] == "Add the Red Ball"
    assert r["default"] is True and r["category"] == "optional"
    assert "Fix Vanilla Game Bugs" in r["description"] and "Flea Market" in r["description"]


def test_owners_defaults_tick_it():
    import offline_vf2_patcher_gui as gui
    assert S.SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS and S.SETTING not in gui.SELECT_ALL_OFF_SETTING_IDS
    setting = patcher.PatchSetting(id=S.SETTING, label="x", description="d", default=True, category="optional")
    assert S.SETTING in gui.owners_default_selection({S.SETTING: setting})


def test_the_exporters_record_needs_both_settings(tmp_path):
    ex = exporter()
    assert ex.red_ball_asset_patches(tmp_path, None, {}) == []          # no Outfit Pictures loader: no record
    with pytest.raises(ValueError, match="--red-ball-dll"):
        ex.red_ball_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    bad = tmp_path / "other.dll"
    bad.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        ex.red_ball_asset_patches(tmp_path, bad, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def red_ball_asset_patches("):source.index("def same_sex_marriage_post_asset")]
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs", "red_ball"]' in body
    assert '"remove_when_disabled": True' in body
    assert 'b"B200Ball_TestSetGame" in data' in body                    # the test build is refused
    assert '"--red-ball-dll"' in source and source.count("red_ball_asset_patches(") == 2   # defined and called


def test_the_release_scripts_build_and_pass_it():
    ps1 = (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert '"build_b200ball.bat"' in ps1
    bundle = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--red-ball-dll", args.red_ball_dll)' in bundle
    assert 'ROOT / "runtime" / "build" / "vf2ball_b200.dll"' in bundle


def test_the_outfit_pictures_dll_starts_it():
    startup = OUTFITS[OUTFITS.index('extern "C" __declspec(dllexport) void __cdecl B200Outfits_Startup() {'):]
    startup = startup[:startup.index("\n}\n")]
    assert startup.count(f'StartFixCompanion(L"{S.DLL_NAME}", "{S.STARTUP}");') == 1


def test_the_guide_and_the_game_mechanics():
    data = json.loads((ROOT / "src" / "vf2_how_to_use.json").read_text(encoding="utf-8"))["controls"]
    guide = data[S.SETTING]
    assert guide["setting"] is True and guide["title"] == "Add the Red Ball"
    assert any("Fix Vanilla Game Bugs" in line for line in guide["guide"])
    for twin in ("vf2_how_to_use.json", "vf2_game_mechanics.py"):
        assert (ROOT / "work" / twin).read_bytes().replace(b"\r\n", b"\n") == \
            (ROOT / "src" / twin).read_bytes().replace(b"\r\n", b"\n"), twin
    import vf2_game_mechanics as gm
    assert gm.OPTION_RED_BALL == row()["label"] and gm.OPTION_RED_BALL in gm.STORE_OPTION_NAMES
    facts = gm.facts()
    texts = [f.text for f in facts]
    assert any(t.startswith(f'Patcher option "{gm.OPTION_RED_BALL}"') for t in texts)
    assert any(t.startswith("The Ball (with the patcher option") for t in texts)


# ===================================================================== the sites on real executables
def executables() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name) if pattern else []
    one = os.environ.get("VF2_B200_CORE_EXE")
    if one and Path(one).is_file() and one not in exes:
        exes.append(one)
    return exes


def core_exe() -> Path:
    for exe in executables():
        if hashlib.sha256(Path(exe).read_bytes()).hexdigest() == S.CORE_SOURCE_SHA256:
            return Path(exe)
    pytest.skip(f"no core executable ({S.CORE_SOURCE}, VF2_B200_CORE_EXE or VF2_B200_MATRIX_GLOB)")


def test_the_generator_proves_the_core_and_the_header_is_fresh():
    pytest.importorskip("pefile")
    pytest.importorskip("capstone")
    import gen_b200_ball_sites as gen
    masks = gen.validate(core_exe().read_bytes())
    header = (NATIVE / "b200ball_sites.h").read_bytes().replace(b"\r\n", b"\n")
    assert header == gen.render_header(masks).encode("ascii")


def test_the_dll_finds_its_sites_once_in_every_executable():
    pytest.importorskip("pefile")
    pytest.importorskip("capstone")
    import gen_b200_ball_sites as gen
    masks = gen.validate(core_exe().read_bytes())
    for exe in executables():
        sites = gen.resolve(Path(exe).read_bytes(), masks)
        assert set(sites) == {"COUNT_CALL", "ITEM_CALL", "BALL_LONG_DESC_RECORD"}, exe


# ===================================================================== the real DLL against stand-ins
def test_the_harness_runs_the_real_dll(tmp_path):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("needs VF2_VCVARS32 (Visual Studio's vcvars32.bat) on Windows")
    env = dict(os.environ, VF2_BALL_BUILD_DIR=str(tmp_path))
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200ball.bat"), "test"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([str(tmp_path / "ball_harness.exe"), str(tmp_path / "vf2ball_b200_test.dll")],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.startswith("OK "), r.stdout + r.stderr
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200ball.bat")],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    shipped = (tmp_path / S.DLL_NAME).read_bytes()
    assert S.STARTUP.encode() in shipped and b"B200Ball_TestSetGame" not in shipped
