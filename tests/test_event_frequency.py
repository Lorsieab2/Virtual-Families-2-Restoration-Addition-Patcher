"""Event and collectible frequency: the executable's hook for the difficulty sliders' multiplier.

The slider (its row, Settings window and Owner's Defaults) belongs to the difficulty-sliders framework; this is the
hook it writes to: <game>\\Virtual Families 2 Patcher Files\\vf2sliders.ini, [Sliders] EventFrequency = 0.1 .. 10.

Layers (nothing here starts the game):

* always: the generator's helper text (every marker filled, only missing declarations added) and a Python model of
  the helpers' arithmetic: the island-event wait is 3,600 / multiplier game seconds; the collectible roll is
  rand(range / multiplier) < 3, one call, so the chance scales by the multiplier and stacks on the Lucky Rock;
  at 1x (or any bad number) both are exactly stock;
* with the game's own objects (VF2_DESKTOP_OBJ_DIR, or work/desktop_obj_files): patch_event_frequency retargets
  exactly the three CGameTime::Seconds calls that schedule the next island-event check and the one spawn-roll
  GetRandom call, changes no byte of code, and refuses a drifted object;
* with Visual Studio (VF2_VCVARS32): the generated helper source is compiled and linked into a small harness with
  stand-ins for CGameTime::Seconds and ldwGameState::GetRandom, and run beside a real vf2sliders.ini.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work"))
import patch_mobile_furniture_pack as gen  # noqa: E402
from coff_patch import CoffObject  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or (ROOT / "work" / "desktop_obj_files"))

FAKE_HELPER = (
    "class ldwGameState {\npublic:\n    static int __cdecl GetRandom(int limit);\n};\n"
    'extern "C" __declspec(dllimport) unsigned long __stdcall GetModuleFileNameW(\n'
    "    void *module, unsigned short *name, unsigned long size);\n"
)


# ===================================================================== a model of the helpers
def parse_tenths(text: str) -> int:
    """The helper's VF2ParseFrequencyTenths, in Python."""
    s = text.strip(" \t")
    if not s or any(c in " \t" for c in s):
        return 10
    whole, _, frac = s.partition(".")
    if s.count(".") > 1 or len(frac) > 1 or len(whole) > 3 or not (whole or frac):
        return 10
    if not all(c.isdigit() and c.isascii() for c in whole + frac):
        return 10
    tenths = int(whole or "0") * 10 + int(frac or "0")
    return tenths if 1 <= tenths <= 100 else 10


def wait_seconds(tenths: int) -> int:
    if tenths == 10:
        return 3600
    return max(1, (36000 + tenths // 2) // tenths)


def roll_range(range_: int, tenths: int) -> int:
    if tenths == 10 or range_ <= 0:
        return range_
    return min(max(4, (range_ * 10 + tenths // 2) // tenths), 0x7FFFFFFF)


@pytest.mark.parametrize("text,tenths", [
    ("1", 10), ("2", 20), ("2.5", 25), ("0.1", 1), ("0.3", 3), (".5", 5), ("10", 100), (" 4 ", 40), ("4.", 40),
    ("", 10), ("0", 10), ("0.0", 10), ("10.1", 10), ("11", 10), ("-2", 10), ("2,5", 10), ("2.55", 10), ("1.2.3", 10),
    ("abc", 10), ("2 x", 10), ("0002", 10), ("٢", 10),
])
def test_the_number_is_read_in_tenths_and_anything_else_is_1x(text, tenths):
    assert parse_tenths(text) == tenths


def test_at_1x_both_hooks_are_exactly_stock():
    assert wait_seconds(10) == gen.EVENT_FREQUENCY_STOCK_WAIT == 3600
    assert roll_range(6600, 10) == 6600 and roll_range(3300, 10) == 3300


@pytest.mark.parametrize("tenths", [1, 2, 5, 15, 20, 25, 40, 100])
def test_the_island_event_wait_is_3600_over_the_multiplier(tenths):
    assert abs(wait_seconds(tenths) - 36000 / tenths) <= 0.5
    # the game adds 3,600 to what the helper returns; unsigned arithmetic gives back exactly now + wait
    for now in (0, 5, 3599, 123456, 0xFFFFFF00):
        returned = (now + wait_seconds(tenths) - 3600) & 0xFFFFFFFF
        assert (returned + 3600) & 0xFFFFFFFF == (now + wait_seconds(tenths)) & 0xFFFFFFFF


@pytest.mark.parametrize("tenths", [1, 3, 5, 15, 20, 40, 100])
@pytest.mark.parametrize("stock_range", [6600, 3300])   # no Lucky Rock / Lucky Rock
def test_the_collectible_chance_scales_by_the_multiplier_and_stacks_on_the_lucky_rock(tenths, stock_range):
    stock_chance = 3 / stock_range
    chance = 3 / roll_range(stock_range, tenths)
    assert chance / stock_chance == pytest.approx(tenths / 10, rel=0.01)


def test_the_helper_source_fills_every_marker_and_declares_only_what_is_missing():
    text = gen.event_frequency_helper_cpp(FAKE_HELPER)
    assert "__" not in text.replace("__fastcall", "").replace("__cdecl", "").replace("__stdcall", "") \
        .replace("__declspec", "")
    assert '"Virtual Families 2 Patcher Files\\\\vf2sliders.ini"' in text
    assert '"Sliders"' in text and '"EventFrequency"' in text
    assert text.count("class CGameTime") == 1
    assert "GetModuleFileNameW(\n    void" not in text            # already declared by the file
    already = gen.event_frequency_helper_cpp(FAKE_HELPER + "class CGameTime {\npublic:\n};\n")
    assert "class CGameTime" not in already
    with pytest.raises(RuntimeError):
        gen.event_frequency_helper_cpp("int x;\n")              # no ldwGameState::GetRandom to call


def test_the_symbols_are_the_helpers_names():
    text = gen.EVENT_FREQUENCY_HELPER_CPP
    assert 'extern "C" unsigned int __fastcall VF2IslandEventClock(CGameTime *time, int)' in text
    assert gen.EVENT_FREQUENCY_CLOCK_HELPER_SYMBOL == "@VF2IslandEventClock@8"
    assert 'extern "C" int __cdecl VF2CollectibleSpawnRoll(int range)' in text
    assert gen.EVENT_FREQUENCY_COLLECTIBLE_HELPER_SYMBOL == "_VF2CollectibleSpawnRoll"
    # the generator runs it, after the helper file exists
    source = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    assert source.index("    write_outfit_store_helpers(manifest)\n") < source.index("    patch_event_frequency(manifest)\n")


# ===================================================================== the game's own objects
def _objects_or_skip():
    if not (OBJ_DIR / "theMainScene.obj").is_file() or not (OBJ_DIR / "CollectableItem.obj").is_file():
        pytest.skip("set VF2_DESKTOP_OBJ_DIR to the game's object files (work/desktop_obj_files)")


@pytest.fixture
def patched(tmp_path, monkeypatch):
    _objects_or_skip()
    for name in ("theMainScene.obj", "CollectableItem.obj"):
        shutil.copyfile(OBJ_DIR / name, tmp_path / name)
    (tmp_path / "vf2_special_upgrade_effects.cpp").write_text(FAKE_HELPER, encoding="ascii")
    monkeypatch.setattr(gen, "PATCHED", tmp_path)
    return tmp_path


def _relocations(obj, function):
    sym = obj.symbol(function)
    sec = obj.section(sym.section)
    out = {}
    for i in range(sec.nreloc):
        vaddr, si, rtype = struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + i * 10)
        out[vaddr - sym.value] = obj.symbol_by_index[si].name
    data = bytes(obj.buf[sec.raw_ptr:sec.raw_ptr + sec.raw_size])
    return out, data


def test_only_the_four_calls_change_and_no_code_byte_does(patched):
    before_main, code_main = _relocations(CoffObject(OBJ_DIR / "theMainScene.obj"), "?UpdateScene@theMainScene@@MAEXXZ")
    before_col, code_col = _relocations(CoffObject(OBJ_DIR / "CollectableItem.obj"), "?Update@CCollectableItem@@QAEXXZ")
    manifest = {}
    gen.patch_event_frequency(manifest)
    after_main, new_main = _relocations(CoffObject(patched / "theMainScene.obj"), "?UpdateScene@theMainScene@@MAEXXZ")
    after_col, new_col = _relocations(CoffObject(patched / "CollectableItem.obj"), "?Update@CCollectableItem@@QAEXXZ")
    assert new_main == code_main and new_col == code_col
    changed_main = {k for k in before_main if before_main[k] != after_main[k]}
    assert changed_main == {0x5B9, 0x92B, 0x95F}
    assert all(before_main[k] == gen.EVENT_FREQUENCY_SECONDS_SYMBOL for k in changed_main)
    assert all(after_main[k] == gen.EVENT_FREQUENCY_CLOCK_HELPER_SYMBOL for k in changed_main)
    # every other Seconds call of UpdateScene (the service workers' timers) is untouched
    assert sum(1 for k, v in after_main.items() if v == gen.EVENT_FREQUENCY_SECONDS_SYMBOL) >= 4
    changed_col = {k for k in before_col if before_col[k] != after_col[k]}
    assert changed_col == {0x184}
    assert after_col[0x184] == gen.EVENT_FREQUENCY_COLLECTIBLE_HELPER_SYMBOL
    assert manifest["EventFrequency"]["save_format"] == "unchanged"
    helper = (patched / "vf2_special_upgrade_effects.cpp").read_text(encoding="ascii")
    assert helper.startswith(FAKE_HELPER.rstrip()) and helper.count(gen.EVENT_FREQUENCY_HELPER_MARKER) == 1


def test_every_retargeted_call_is_followed_by_the_stock_3600(patched):
    obj = CoffObject(OBJ_DIR / "theMainScene.obj")
    sym = obj.symbol("?UpdateScene@theMainScene@@MAEXXZ")
    sec = obj.section(sym.section)
    data = bytes(obj.buf[sec.raw_ptr + sym.value:sec.raw_ptr + sec.raw_size])
    for call, after in gen.EVENT_FREQUENCY_CLOCK_SITES:
        window = data[call:call + 40]
        assert struct.pack("<I", 0xE10) in window or call == 0x5B8
    # the e-mail-opened site adds its 3,600 with `add dword [eax+0x25ADC], 0xE10` a few instructions later
    assert bytes.fromhex("8180dc5a0200100e0000") in data[0x5B8:0x5E0]


def test_a_drifted_object_is_refused(patched):
    path = patched / "CollectableItem.obj"
    obj = CoffObject(path)
    sym = obj.symbol("?Update@CCollectableItem@@QAEXXZ")
    sec = obj.section(sym.section)
    raw = sec.raw_ptr + sym.value + gen.EVENT_FREQUENCY_COLLECTIBLE_CALL + 5 + 3 + 2   # the `3` of cmp eax, 3
    assert obj.buf[raw] == 3
    obj.buf[raw] = 4
    obj.write(path)
    with pytest.raises(RuntimeError, match="after the call drifted"):
        gen.patch_event_frequency({})


# ===================================================================== compiled and run
HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
class ldwGameState { public: static int __cdecl GetRandom(int limit); };
class CGameTime { public: unsigned int const Seconds(); };
static int gLastLimit = -1, gCalls = 0;
static unsigned gNow = 0;
int __cdecl ldwGameState::GetRandom(int limit) { gLastLimit = limit; ++gCalls; return 0; }
unsigned int const CGameTime::Seconds() { return gNow; }
extern "C" unsigned int __fastcall VF2IslandEventClock(CGameTime *time, int);
extern "C" int __cdecl VF2CollectibleSpawnRoll(int range);
int main(int argc, char **argv) {
    if (argc < 2) return 2;
    CGameTime t;
    gNow = (unsigned)strtoul(argv[1], 0, 10);
    unsigned next = VF2IslandEventClock(&t, 0) + 3600u;
    VF2CollectibleSpawnRoll(6600); int plain = gLastLimit;
    VF2CollectibleSpawnRoll(3300); int lucky = gLastLimit;
    printf("%u %d %d %d\n", next - gNow, plain, lucky, gCalls);
    return 0;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    folder = tmp_path_factory.mktemp("event_frequency")
    (folder / "helper.cpp").write_text(FAKE_HELPER + gen.event_frequency_helper_cpp(FAKE_HELPER), encoding="ascii")
    (folder / "harness.cpp").write_text(HARNESS, encoding="ascii")
    (folder / "build.bat").write_text(
        f'@call "{VCVARS}" >nul\r\n'
        "cl /nologo /W4 /WX /EHsc /O2 harness.cpp helper.cpp /Fe:harness.exe kernel32.lib\r\n",
        encoding="ascii", newline="")
    run = subprocess.run(["cmd.exe", "/d", "/c", str(folder / "build.bat")], cwd=folder, capture_output=True,
                         text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    return folder


def _run(folder: Path, number: str | None, now: int = 100000):
    ini_dir = folder / "Virtual Families 2 Patcher Files"
    if ini_dir.exists():
        shutil.rmtree(ini_dir)
    if number is not None:
        ini_dir.mkdir()
        (ini_dir / "vf2sliders.ini").write_text(f"[Sliders]\r\nEventFrequency={number}\r\n", encoding="ascii")
    out = subprocess.run([str(folder / "harness.exe"), str(now)], capture_output=True, text=True, check=True)
    wait, plain, lucky, calls = (int(x) for x in out.stdout.split())
    return wait, plain, lucky, calls


@pytest.mark.parametrize("number,tenths", [(None, 10), ("1", 10), ("2", 20), ("0.5", 5), ("10", 100), ("0.1", 1),
                                           ("junk", 10), ("12", 10)])
def test_the_compiled_helpers_read_the_number_file(harness, number, tenths):
    wait, plain, lucky, calls = _run(harness, number)
    assert wait == wait_seconds(tenths)
    assert plain == roll_range(6600, tenths) and lucky == roll_range(3300, tenths)
    assert calls == 2                                 # one GetRandom per roll, as stock


def test_the_compiled_clock_wraps_like_the_game(harness):
    wait, *_ = _run(harness, "4", now=10)             # early in a family: now + wait - 3600 underflows and comes back
    assert wait == 900
