"""Time Controls for the B200 executable (companion DLL vf2time_b200.dll).

Layers (nothing here starts the game; there is no live test):

* always: the committed site header is the sites module, every pin is whole
  bytes, the layout constants are the decided ones;
* with the B200 core executable (VF2_B200_CORE_EXE = `Virtual Families 2 - B200.exe`
  of the core variant): capstone + pefile prove every pin (gen_b200_time_sites),
  the header is a fresh render, and a damaged executable is refused;
* with the core executable AND Visual Studio (VF2_VCVARS32): the DLL builds with
  /W4 /WX, and the REAL compiled DLL runs inside unicorn together with the REAL
  B200 code (tests/b200_time_emu.py, tests/b200_time_scenarios.py), once at the
  link address and once relocated, and every mutation of the module source makes
  those scenarios fail.
"""
from __future__ import annotations

import concurrent.futures
import gc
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
NATIVE = RUNTIME / "native"
SRC = NATIVE / "b200time"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_time_sites as S  # noqa: E402
import gen_b200_time_sites as G  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


def need_vs():
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    core_exe_bytes()


# ===================================================================== always
def test_header_pins_are_the_sites_module():
    header = (SRC / "b200time_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char pin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        got = bytes(int(x, 16) for x in m.group(1).split(", "))
        assert got == pin.bytes, pin.name
        assert re.search(r"static const unsigned char pinmask_%s\[\] = " % re.escape(pin.name), header), pin.name
    for key in ("TIME_BUTTON_ID", "OPTIONS_TIME_X", "GAME_STATE_SPEED_FIELD", "VILLAGER_STRIDE"):
        assert "#define B200TC_%s 0x%Xu" % (key, getattr(S, key)) in header
    # the DLL is given no game address
    for key in S.ADDRESS_CONSTANTS:
        assert "B200TC_%s " % key not in header, key
    for key in S.TEST_ADDRESS_CONSTANTS:
        assert not re.search(r"B200_SITE_%s\b" % key, header), key


def test_layout_decision_constants():
    # docs/b200-time-controls-pins.md: button at (30, 434), id 9, Evict x = 0x1D2, ctor 0x4A5D00..0x4A6247
    assert S.OPTIONS_TIME_X == 30 and S.TIME_BUTTON_ID == 9
    assert S.OPTIONS_BUTTON_BOTTOM_MARGIN == 0x1E
    assert 0x1F2 - S.OPTIONS_BUTTON_BOTTOM_MARGIN - 34 == 434
    # the core variant's evidence (the DLL derives these in every variant)
    assert S.OPTIONS_DIALOG_VTABLE == 0x5006D8 and S.OPTIONS_HANDLE_MESSAGE == 0x4A6940
    assert S.OPTIONS_SLOT_HANDLE_MESSAGE == 0x5006E4
    assert S.CONTROL_SET_CHECKED == 0x47EA50 and S.OPTIONS_CTOR_LAST_CALL == 0x4A621B
    assert S.TIMEFLOW_INCREMENT_AGE_CALL == 0x4C4DEF and S.INCREMENT_AGE == 0x4C4080
    assert S.GAME_STATE_LOAD == 0x499DC0 and S.GAME_STATE_SAVE == 0x49AA00
    assert 0x4A5D00 <= S.OPTIONS_CTOR_LAST_CALL < 0x4A6247


def test_all_ids_the_dialog_uses_are_free():
    # the dialog's own controls are 2 (Done), 3, 4 (Evict) and the check boxes 5..8
    assert S.TIME_BUTTON_ID not in (2, 3, 4, 5, 6, 7, 8)


def test_the_source_has_no_hard_coded_game_address():
    # every game address must go through A() so the relocated image works
    text = (SRC / "b200time_time.inc").read_text() + (SRC / "b200time.cpp").read_text()
    text = re.sub(r"//[^\n]*", "", text)                    # comments may quote addresses
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)           # so may log formats
    found = re.findall(r"0x[0-9A-Fa-f]{5,6}\b", text)
    assert not found, f"literal addresses in the module source: {found}"


def test_the_time_warp_price_is_never_built_in():
    """The DLL reads the store's Time Warp price from the game (CalcPrice, the store's own price after the price
    cheats and 0.1-10x Prices); it holds no price of its own."""
    text = (SRC / "b200time_time.inc").read_text() + (SRC / "b200time.cpp").read_text()
    code = re.sub(r"//[^\n]*", "", text)
    code = re.sub(r'L?"(?:[^"\\]|\\.)*"', '""', code)
    assert not re.search(r"\b2000\b|\b0x7D0\b|2,000", code, re.I)
    header = (SRC / "b200time_sites.h").read_text()
    assert "#define B200TC_TIME_WARP_ITEM 0x112u" in header
    for key in ("STORE_TIME_WARP_PRICE", "ITEM_INFO_TABLE", "MONEY_ADJUST", "CALC_PRICE", "TIME_WARP_CASE"):
        assert "B200TC_%s " % key not in header, key
    for site in ("INVENTORY_MANAGER", "GET_PRICE", "MONEY", "MONEY_SPEND", "CALC_PRICE"):
        assert re.search(r"B200_SITE_%s\b" % site, header), site
    assert "return CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);" in text
    assert "static unsigned char NoStoreScene[B200TC_CALC_PRICE_SCENE_BYTES];" in text
    assert "GetPrice(Inventory" not in code
    assert "MoneySpend(Money, -(float)price, false)" in text


def test_the_free_cheats_contract_is_the_section_name():
    text = (SRC / "b200time_time.inc").read_text()
    assert "{ '.', 'v', 'f', '2', 'f', 'r', 'e', 'e' }" in text
    assert S.FREE_CHEATS_SECTION == ".vf2free" and len(S.FREE_CHEATS_SECTION) == 8


# ===================================================================== with the core exe
def test_every_site_is_proved_against_the_b200_executable():
    G.validate(core_exe_bytes())


def test_calc_price_reads_only_the_category_of_its_scene():
    """The DLL asks CalcPrice with an all-zero scene of CALC_PRICE_SCENE_BYTES: every read CalcPrice makes through
    its `this` (esi, from ecx) is the category at +CALC_PRICE_SCENE_FIELD, inside that scene."""
    import pefile
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from capstone.x86 import X86_OP_MEM, X86_REG_ECX, X86_REG_ESI
    data = core_exe_bytes()
    pe = pefile.PE(data=data)
    image = pe.get_memory_mapped_image()
    start = S.CALC_PRICE - pe.OPTIONAL_HEADER.ImageBase
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True
    scene_reads, ecx_is_scene = [], True
    for ins in md.disasm(image[start:start + 0x100], S.CALC_PRICE):
        for op in ins.operands:
            if op.type == X86_OP_MEM and (op.mem.base == X86_REG_ESI or (ecx_is_scene and op.mem.base == X86_REG_ECX)):
                scene_reads.append(op.mem.disp)
        if ins.mnemonic == "mov" and ins.op_str.startswith("ecx,"):
            ecx_is_scene = False
        if ins.mnemonic == "int3":                             # the padding after its last ret
            break
    assert scene_reads == [S.CALC_PRICE_SCENE_FIELD], scene_reads
    assert S.CALC_PRICE_SCENE_FIELD + 4 <= S.CALC_PRICE_SCENE_BYTES


def test_committed_header_is_a_fresh_render():
    assert (SRC / "b200time_sites.h").read_text() == G.render_header(G.validate(core_exe_bytes()))


def test_the_image_really_is_relocated():
    exe = G.Exe(core_exe_bytes())
    assert exe.pe.OPTIONAL_HEADER.DllCharacteristics & 0x40, "DYNAMICBASE"
    assert exe.relocs, "has a .reloc table"
    # the replaced vtable slots are relocated pointers, and the pins hold relocated fields
    assert S.OPTIONS_SLOT_HANDLE_MESSAGE in exe.relocs and S.GAME_STATE_SLOT_SAVE in exe.relocs
    model = G.build_model(exe)
    assert sum(sum(e["mask"]) for e in model.pins) > 100, "wildcards exist"


@pytest.mark.parametrize("pin", S.PINS, ids=[p.name for p in S.PINS])
def test_a_damaged_executable_is_refused(pin):
    exe = bytearray(core_exe_bytes())
    parsed = G.Exe(bytes(exe))
    off = parsed.pe.get_offset_from_rva(pin.va - parsed.base)
    exe[off] ^= 0x01
    with pytest.raises(G.SiteError):
        G.validate(bytes(exe))


def test_wrong_constants_are_refused(monkeypatch):
    exe = core_exe_bytes()
    for name, value in (("SET_SPEED", S.SET_SPEED + 0x10), ("GAME_TIME", S.GAME_TIME + 4),
                        ("VILLAGER_MANAGER", S.VILLAGER_MANAGER + 4), ("GAME_STATE_INSTANCE_PTR", 0x685A8C),
                        ("OPTIONS_TEXT_COLOUR", S.OPTIONS_TEXT_COLOUR + 4), ("VILLAGER_STRIDE", S.VILLAGER_STRIDE + 4),
                        ("GAME_STATE_SPEED_FIELD", 0x25B1C), ("BUTTON_CTOR", S.BUTTON_CTOR + 0x10),
                        ("OPTIONS_CTOR_LAST_CALL", S.OPTIONS_CTOR_LAST_CALL + 5),
                        ("TIME_WARP_ITEM", S.TIME_WARP_ITEM - 1), ("MONEY", S.MONEY + 8),
                        ("GET_PRICE", S.GET_PRICE + 0x10), ("INVENTORY_MANAGER", S.INVENTORY_MANAGER + 4),
                        ("MONEY_SPEND", S.MONEY_SPEND + 0x20), ("STORE_TIME_WARP_PRICE", 2500)):
        with monkeypatch.context() as mp:
            mp.setattr(S, name, value)
            with pytest.raises(G.SiteError):
                G.validate(exe)


def _matrix_exes():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    if not pattern:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set (a glob for every matrix variant's executable)")
    import glob
    found = sorted(glob.glob(pattern))
    if not found:
        pytest.skip("VF2_B200_MATRIX_GLOB matched nothing")
    return found


def test_every_matrix_variant_resolves_every_site():
    """The pins are found exactly once and every derivation agrees, in every variant of the matrix."""
    model = G.validate(core_exe_bytes())
    exes = _matrix_exes()
    bad = {}
    for path in exes:
        try:
            G.validate_variant(Path(path).read_bytes(), model)
        except G.SiteError as e:
            bad[path] = str(e)
    assert not bad, bad
    assert len(exes) == 32, f"expected the 32-variant matrix, found {len(exes)}"


# ===================================================================== build
def _cl(src_dir: Path, out_dir: Path, name: str, defs: str, warn: str = "/W4 /WX") -> subprocess.CompletedProcess:
    out_dir.mkdir(parents=True, exist_ok=True)
    bat = out_dir / f"{name}.bat"
    bat.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc {warn} {defs} /LD /GS "{src_dir / "b200time.cpp"}" '
        f'/Fo"{out_dir}\\{name}.obj" /Fe"{out_dir}\\{name}.dll" '
        "/link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO /MANIFEST:EMBED\r\n"
        "exit /b %ERRORLEVEL%\r\n")
    return subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, cwd=str(out_dir))


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """The shipped build script's two outputs (runtime/build is git-ignored)."""
    need_vs()
    env = dict(os.environ, VF2_VCVARS32=VCVARS)
    outs = {}
    for variant, dll in (("", "vf2time_b200.dll"), ("test", "vf2time_b200_test.dll")):
        target = RUNTIME / "build" / dll
        if target.exists():
            target.unlink()
        # No empty argument: cmd /c keeps a quoted script path only when the line holds exactly two quotes, so an
        # empty "" broke the build in a checkout whose path has a space.
        r = subprocess.run(["cmd", "/c", str(NATIVE / "build_b200time.bat")] + ([variant] if variant else []),
                           env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert target.is_file()
        outs[variant or "release"] = target
    return outs


def test_the_dll_builds_clean_with_w4_wx(built):
    import pefile
    pe = pefile.PE(str(built["release"]))
    exports = {e.name.decode() for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    # the Story / Cheat Upgrades page's Choose Time Skip Amount button (area 1 spec) calls the last two
    assert exports == {"B200Time_Startup", "B200Time_Status", "B200Time_TimeSkipPrice", "B200Time_ChooseTimeSkip"}, \
        "no test entry point may ship"
    imports = {d.dll.decode().lower() for d in pe.DIRECTORY_ENTRY_IMPORT}
    assert imports == {"kernel32.dll", "user32.dll"}
    assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x40, "ASLR"
    test_pe = pefile.PE(str(built["test"]))
    test_exports = {e.name.decode() for e in test_pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert {"B200Time_TestPlan", "B200Time_TestTime"} <= test_exports


# ===================================================================== under unicorn
def _scen():
    pytest.importorskip("unicorn")
    pytest.importorskip("pefile")
    import b200_time_scenarios as scen
    return scen


def _run(scen, dll, delta, fn, installed):
    import b200_time_emu as E
    before = set(E.LIVE)
    try:
        w = scen.World(CORE_EXE, str(dll), delta, install=installed)
        if not installed:
            w.test_plan(False)
        fn(w)
    finally:
        # free every emulator the scenario made (its World, and any second World it built) now, not at some
        # later garbage collection: see b200_time_emu.LIVE
        E.close_since(before)
        before.clear()


MEMORY_CAP = 4 << 30      # the mutation test fails, rather than starve the PC, past 4 GB of private memory


def _private_bytes() -> int:
    """This process's private (committed) bytes: GetProcessMemoryInfo's PrivateUsage (no psutil needed)."""
    if sys.platform != "win32":
        return 0
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):     # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + \
                   [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                   "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                   "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                                                   "PrivateUsage")]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return pmc.PrivateUsage


def _names(group):
    try:
        import b200_time_scenarios as scen
    except ImportError:          # unicorn / pefile missing: the tests below skip
        return []
    return [f.__name__ for f in getattr(scen, group)]


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
@pytest.mark.parametrize("name", [n for n in _names("ALL")])
def test_installed_scenarios(built, name, delta):
    scen = _scen()
    _run(scen, built["test"], delta, getattr(scen, name), True)


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
@pytest.mark.parametrize("name", [n for n in _names("STOCK") + _names("OFF")])
def test_setting_off_is_stock(built, name, delta):
    scen = _scen()
    _run(scen, built["test"], delta, getattr(scen, name), False)


def test_resolver_scans_under_the_emulator(built):
    """The real byte-by-byte ScanPattern (not the native stand-in the other scenarios use) finds every pin."""
    scen = _scen()
    w = scen.World(CORE_EXE, str(built["test"]), 0x1A0000, install=False, native_scan=False)
    status, writes = w.test_plan(True)
    assert status == 1 and len(writes) == 7
    assert w.test_plan(False) == (0, [])


@pytest.mark.parametrize("env", ["VF2_B200_OTHER_EXE", "VF2_B201_CORE_EXE"])
def test_installed_scenarios_on_another_variant(built, env):
    other = os.environ.get(env)
    if not other or not Path(other).is_file():
        pytest.skip(f"{env} is not set to another executable")
    scen = _scen()
    for fn in scen.ALL:
        w = scen.World(other, str(built["test"]), 0x1A0000, install=True)
        fn(w)
    for fn in scen.STOCK + scen.OFF:
        w = scen.World(other, str(built["test"]), 0x1A0000, install=False)
        w.test_plan(False)
        fn(w)


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_b201_loader_end_to_end(built, delta):
    """The B201 executable's own dormant loader wrapper, then the DLL it loads, then the installed patches."""
    b201 = os.environ.get("VF2_B201_CORE_EXE")
    if not b201 or not Path(b201).is_file():
        pytest.skip("VF2_B201_CORE_EXE is not set to the B201 core executable")
    scen = _scen()
    scen.scenario_loader_cases(b201, str(built["test"]), delta)


def test_exporter_records_drive_the_real_loader(built, tmp_path):
    """The exporter's .vf2time toggle and DLL / ini records, applied to the B201 executable, make the real loader
    load and install; the executable as built does not."""
    import json
    b201 = os.environ.get("VF2_B201_CORE_EXE")
    if not b201 or not Path(b201).is_file():
        pytest.skip("VF2_B201_CORE_EXE is not set to the B201 core executable")
    scen = _scen()
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    manifest = json.loads((Path(b201).parent / "patch-manifest.json").read_text())
    assert manifest["TimeControls"]["runtime_flag"]["source_section"] == ".vf2time"
    patches = X.time_controls_post_asset_patches([Path(b201)], output_exe_name="Out.exe", build_manifest_data=manifest)
    assert len(patches) == 1 and patches[0]["requires"] == ["core_executable", "time_controls"]
    variant = patches[0]["variants"][0]
    data = bytearray(Path(b201).read_bytes())
    offset = int(variant["offset"], 16)
    assert data[offset] == int(variant["expected_asset_bytes"], 16) == 0 and variant["replacement_bytes"] == "01"
    toggled = tmp_path / "Out.exe"
    data[offset] = 1
    toggled.write_bytes(bytes(data))
    for delta in DELTAS:
        _w, _r, log = scen.run_loader(b201, str(built["test"]), delta, None, 1)
        assert not any(x.startswith("exe:LoadLibraryW") for x in log), "as built, the loader never loads the DLL"
        w, _r, log = scen.run_loader(str(toggled), str(built["test"]), delta, None, 1)
        assert any(x.startswith("exe:LoadLibraryW") for x in log) and w.changed_code_bytes()
    # the asset records: the shipped DLL and a one-line ini, removed again when the setting is off
    records = X.time_controls_asset_patches(tmp_path / "bundle", built["release"], manifest)
    assert [r["file_path"] for r in records] == ["Virtual Families 2 Patcher Files/vf2time_b200.dll",
                                                 "Virtual Families 2 Patcher Files/vf2time.ini"]
    for r in records:
        assert r["requires"] == ["core_executable", "time_controls"] and r["remove_when_disabled"] is True
        staged = tmp_path / "bundle" / r["source_path"]
        assert hashlib.sha256(staged.read_bytes()).hexdigest() == r["source_sha256"]
    assert (tmp_path / "bundle" / records[1]["source_path"]).read_bytes() == b"[Patches]\r\nTimeControls=1\r\n"
    # refusals: the test DLL, a missing DLL, and an older build without the loader
    with pytest.raises(ValueError):
        X.time_controls_asset_patches(tmp_path / "b2", built["test"], manifest)
    with pytest.raises(ValueError):
        X.time_controls_asset_patches(tmp_path / "b3", None, manifest)
    assert X.time_controls_asset_patches(tmp_path / "b4", None, {}) == []
    assert X.time_controls_post_asset_patches([Path(b201)], output_exe_name="Out.exe", build_manifest_data={}) == []


def test_the_plan_is_seven_writes_and_off_is_none(built):
    scen = _scen()
    w = scen.World(CORE_EXE, str(built["test"]), 0, install=False)
    status, writes = w.test_plan(False)
    assert (status, writes) == (0, [])
    status, writes = w.test_plan(True)
    assert status == 1 and len(writes) == 7
    assert sorted(x["len"] for x in writes) == [4, 4, 4, 4, 4, 5, 5]


# ===================================================================== mutations
# Each entry: (name, file, old text, new text). The module source is copied, the one change is made
# (it must match exactly once), the harness DLL is rebuilt from the copy, and the scenarios must FAIL.
MUTATIONS = [
    ("button x", "b200time_time.inc", "{ (int)B200TC_OPTIONS_TIME_X,", "{ (int)B200TC_OPTIONS_TIME_X + 1,"),
    ("button y margin", "b200time_time.inc", "- (int)B200TC_OPTIONS_BUTTON_BOTTOM_MARGIN };",
     "- (int)B200TC_OPTIONS_BUTTON_BOTTOM_MARGIN - 1 };"),
    ("button id", "b200time_time.inc", "static const int kTimeButtonId = B200TC_TIME_BUTTON_ID;",
     "static const int kTimeButtonId = B200TC_TIME_BUTTON_ID + 1;"),
    ("button art", "b200time_time.inc", "GetImageGrid(GraphicsGet(), B200TC_OPTIONS_BUTTON_IMAGE)",
     "GetImageGrid(GraphicsGet(), B200TC_OPTIONS_BUTTON_IMAGE + 1)"),
    ("button text colour", "b200time_time.inc", "ButtonSetText(button, TRA(\"Time Controls\", 24), colour, colour, colour, font);",
     "ButtonSetText(button, TRA(\"Time Controls\", 24), colour, colour, 0, font);"),
    ("button font from the wrong field", "b200time_time.inc",
     "GetEvictFont(*(void **)(dialog + B200TC_OPTIONS_STRING_MANAGER_FIELD))",
     "GetEvictFont(*(void **)(dialog + B200TC_OPTIONS_STRING_MANAGER_FIELD + 4))"),
    ("button not added", "b200time_time.inc", "    AddControl(dialog, button);\n}", "}"),
    ("ctor stub forgets SetChecked", "b200time_time.inc", "        call dword ptr [NativeSetChecked]\n", ""),
    ("ctor stub wrong dialog register", "b200time_time.inc", "        push ebx\n        call AddTimeButton",
     "        push esi\n        call AddTimeButton"),
    ("ctor stub leaks stack", "b200time_time.inc", "        add esp, 4\n        ret 4", "        ret 4"),
    ("handler: wrong message", "b200time_time.inc", "message == B200TC_MESSAGE_BUTTON_CLICKED && param == kTimeButtonId",
     "message >= B200TC_MESSAGE_BUTTON_CLICKED && param == kTimeButtonId"),
    ("handler: any id opens it", "b200time_time.inc", "&& param == kTimeButtonId) {", "&& param >= 2) {"),
    ("handler: never forwards", "b200time_time.inc", "    return NativeOptionsHandleMessage(dialog, message, param);",
     "    return false;"),
    ("handler: opens without owner", "b200time_time.inc", "ShowTimeControls(GetActiveWindow());", "ShowTimeControls(0);"),
    ("plan: no constructor retarget", "b200time_time.inc",
     "    plan.Retarget(SITE(OPTIONS_CTOR_LAST_CALL), (const void *)&OptionsCtorLastCall);\n", ""),
    ("plan: no HandleMessage slot", "b200time_time.inc",
     "    plan.Slot(SITE(OPTIONS_SLOT_HANDLE_MESSAGE), (const void *)&OptionsHandleMessage);\n", ""),
    ("plan: no aging retarget", "b200time_time.inc",
     "    plan.Retarget(SITE(TIMEFLOW_INCREMENT_AGE_CALL), (const void *)&IncrementAgeWithWarp);\n", ""),
    ("plan: Save and Load swapped", "b200time_time.inc",
     "plan.Slot(SITE(GAME_STATE_SLOT_SAVE), (const void *)&GameStateSaveSlot);",
     "plan.Slot(SITE(GAME_STATE_SLOT_SAVE), (const void *)&GameStateLoadSlot);"),
    ("plan: Load slot missing", "b200time_time.inc",
     "    plan.Slot(SITE(GAME_STATE_SLOT_LOAD), (const void *)&GameStateLoadSlot);\n", ""),
    ("warp: ticks not added", "b200time_time.inc", "    return ticks + warp;", "    return ticks;"),
    ("warp: ticks added twice", "b200time_time.inc", "    return ticks + warp;", "    return ticks + 2 * warp;"),
    ("warp: villager never marked done", "b200time_time.inc", "    WarpPending &= ~bit;\n    int warp",
     "    int warp"),
    ("warp: wrong length", "b200time_time.inc", "3 * B200TC_TICKS_PER_YEAR", "2 * B200TC_TICKS_PER_YEAR"),
    ("warp: the bare GetPrice, before the cheats and sliders", "b200time_time.inc",
     "return CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);",
     "return ((int (__thiscall *)(void *, int))SITE(GET_PRICE))((void *)SITE(INVENTORY_MANAGER), B200TC_TIME_WARP_ITEM);"),
    ("warp: the sale category", "b200time_time.inc", "return CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);",
     "NoStoreScene[B200TC_CALC_PRICE_SCENE_FIELD] = 3; return CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);"),
    ("warp: left-home villagers eligible", "b200time_time.inc", "!v[B200TC_VILLAGER_LEFT_HOME_OFFSET] &&", ""),
    ("warp: dead villagers eligible", "b200time_time.inc",
     " &&\n           *(const int *)(v + B200TC_VILLAGER_HEALTH_OFFSET) > 0;", ";"),
    ("warp: wrong age offset", "b200time_time.inc", "B200TC_VILLAGER_ARRAY_OFFSET + B200TC_VILLAGER_AGE_OFFSET;",
     "B200TC_VILLAGER_ARRAY_OFFSET + B200TC_VILLAGER_AGE_OFFSET + 4;"),
    ("warp: aging wrapper ignores the warp", "b200time_time.inc", "NativeIncrementAge(age, WarpTicksFor(age, ticks));",
     "NativeIncrementAge(age, ticks);"),
    ("warp: load keeps the queue", "b200time_time.inc", "    WarpPending = 0;\n    WarpTicks = 0;\n    SkipLoaded(state, slot);",
     "    SkipLoaded(state, slot);"),
    ("pause: does not pause the clock", "b200time_time.inc", "    SetSpeed(GameTime, B200TC_PAUSED_OFFSET);\n    *field +=",
     "    *field +="),
    ("pause: wrong offset", "b200time_time.inc", "    *field += B200TC_PAUSED_OFFSET;", "    *field += B200TC_PAUSED_OFFSET - 1;"),
    ("resume: zero speed not normalised", "b200time_time.inc", "    if (speed <= 0) speed = B200TC_SPEED_NORMAL;\n    SetSpeed",
     "    SetSpeed"),
    ("resume: clock not restarted", "b200time_time.inc", "    SetSpeed(GameTime, speed);\n    *field = speed;\n}\n\nstatic void ChooseSpeed",
     "    *field = speed;\n}\n\nstatic void ChooseSpeed"),
    ("speed: paused choice runs the clock", "b200time_time.inc",
     "        *field = (int)B200TC_PAUSED_OFFSET + speed;  // stays paused; Resume restores this speed\n        return;",
     "        SetSpeed(GameTime, speed);\n        *field = speed;\n        return;"),
    ("speed: field not stored", "b200time_time.inc", "    SetSpeed(GameTime, speed);\n    *field = speed;\n}\n\n// -----",
     "    SetSpeed(GameTime, speed);\n}\n\n// -----"),
    ("speed: Fast is Slow", "b200time_time.inc", "case ID_TC_FAST: ChooseSpeed(B200TC_SPEED_FAST);",
     "case ID_TC_FAST: ChooseSpeed(B200TC_SPEED_SLOW);"),
    ("speed: 10x is 5x", "b200time_time.inc", "case ID_TC_X10: ChooseSpeed(B200TC_SPEED_10X);",
     "case ID_TC_X10: ChooseSpeed(B200TC_SPEED_5X);"),
    ("dialog: warp without asking", "b200time_time.inc", "MB_YESNO | MB_ICONQUESTION) != IDYES) {",
     "MB_YESNO | MB_ICONQUESTION) != IDYES && false) {"),
    # the price is the store's CalcPrice since #554 (GetPrice alone missed the cheats and the sliders)
    ("price: built in", "b200time_time.inc", "    return CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);",
     "    return 2 * 1000;"),
    ("price: another store item", "b200time_time.inc", "CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM, 0);",
     "CalcPrice(NoStoreScene, B200TC_TIME_WARP_ITEM + 1, 0);"),
    ("price: never paid", "b200time_time.inc", "    if (WarpPending && !free) MoneySpend(Money, -(float)price, false);\n", ""),
    ("price: paid twice", "b200time_time.inc", "MoneySpend(Money, -(float)price, false);",
     "MoneySpend(Money, -2 * (float)price, false);"),
    ("price: paid when free", "b200time_time.inc", "if (WarpPending && !free) MoneySpend", "if (WarpPending) MoneySpend"),
    ("price: paid with nobody queued", "b200time_time.inc", "if (WarpPending && !free) MoneySpend",
     "if (!free) MoneySpend"),
    ("price: paid before asking", "b200time_time.inc",
     "    if (MessageBoxW(dlg, text, title, MB_YESNO | MB_ICONQUESTION) != IDYES) {\n",
     "    MoneySpend(Money, -(float)price, false);\n"
     "    if (MessageBoxW(dlg, text, title, MB_YESNO | MB_ICONQUESTION) != IDYES) {\n"),
    ("short: not refused", "b200time_time.inc", "if (!free && *Money < (double)price) {", "if (false) {"),
    ("short: exactly enough refused", "b200time_time.inc", "if (!free && *Money < (double)price)",
     "if (!free && *Money <= (double)price)"),       # the Time Warp's (Choose Time Skip Amount has its own check)
    ("short: refused but still warps", "b200time_time.inc",
     "is not enough. Nothing was changed.\"), cost, have);\n        MessageBoxW(dlg, text, title, MB_OK | MB_ICONINFORMATION);"
     "\n        char how[80];",
     "is not enough. Nothing was changed.\"), cost, have);\n        MessageBoxW(dlg, text, title, MB_OK | MB_ICONINFORMATION);"
     "\n        StartTimeWarp(kWarpTicks);\n        char how[80];"),
    ("short: wrong balance shown", "b200time_time.inc",
     "*PutMoney(cost, (unsigned)price) = 0;\n        *PutMoney(have, Dollars()) = 0;",
     "*PutMoney(cost, (unsigned)price) = 0;\n        *PutMoney(have, Dollars() + 1) = 0;"),
    ("free: never", "b200time_time.inc", "return size >= 1 && exe[s[i].VirtualAddress] == 1;", "return false;"),
    ("free: any byte", "b200time_time.inc", "exe[s[i].VirtualAddress] == 1;", "exe[s[i].VirtualAddress] != 0;"),
    ("free: without the section", "b200time_time.inc", "    }\n    return false;\n}\n\n// CalcPrice reads",
     "    }\n    return true;\n}\n\n// CalcPrice reads"),
    ("free: name not compared", "b200time_time.inc", "        if (k != IMAGE_SIZEOF_SHORT_NAME) continue;\n", ""),
    ("free: label says so wrongly", "b200time_time.inc", 'shown = TRW(L"free");', 'shown = TRW(L"fee");'),
    ("money: thousands", "b200time_time.inc", "if (n && n % 3 == 0)", "if (n && n % 4 == 0)"),
    ("abi: money is another site", "b200time_time.inc", "Money = (double *)SITE(MONEY);",
     "Money = (double *)SITE(GAME_TIME);"),
    ("abi: CalcPrice is another site", "b200time_time.inc", "CalcPrice = (CalcPriceFn)SITE(CALC_PRICE);",
     "CalcPrice = (CalcPriceFn)SITE(GAME_STATE_LOAD);"),
    ("dialog: status shows the wrong speed", "b200time_time.inc", 'speed == (int)B200TC_SPEED_FAST ? TRW(L"fast")',
     'speed == (int)B200TC_SPEED_FAST ? TRW(L"slow")'),
    ("save: clock not rebased", "b200time_time.inc", "    if (running) SetSpeed(GameTime, B200TC_SPEED_NORMAL);\n", ""),
    ("save: speed not put back", "b200time_time.inc", "    *field = live;\n    if (ok) SkipSaved(state, slot);",
     "    if (ok) SkipSaved(state, slot);"),
    ("save: clock not put back", "b200time_time.inc", "    if (running) SetSpeed(GameTime, live);\n", ""),
    ("save: slot 0 touched", "b200time_time.inc", "int *field = state && slot ?", "int *field = state ?"),
    ("save: stock speed rewritten", "b200time_time.inc", "if (!field || StockSpeedValue(live)) {",
     "if (!field) {"),
    ("save: paused saved running", "b200time_time.inc",
     "*field = paused ? (int)(B200TC_PAUSED_OFFSET + B200TC_SPEED_NORMAL) : (int)B200TC_SPEED_NORMAL;",
     "*field = B200TC_SPEED_NORMAL;"),
    ("load: clock not rebased", "b200time_time.inc", "        *field = B200TC_SPEED_NORMAL;\n        SetSpeed(GameTime, B200TC_SPEED_NORMAL);",
     "        *field = B200TC_SPEED_NORMAL;"),
    ("load: paused loaded running", "b200time_time.inc",
     "        *field = (int)(B200TC_PAUSED_OFFSET + B200TC_SPEED_NORMAL);  // stays paused; Resume runs at normal",
     "        *field = B200TC_SPEED_NORMAL;"),
    ("load: failed load still changes", "b200time_time.inc", "    if (!ok || !slot || !state) return ok;",
     "    if (!slot || !state) return ok;"),
    ("load: stock value rewritten", "b200time_time.inc", "    if (StockSpeedValue(*field)) return ok;\n    if (*field >=",
     "    if (*field >="),
    ("resolver: wildcards match nothing special (mask ignored)", "b200time.cpp",
     "while (i < len && (mask[i] || base[pos + i] == pat[i])) ++i;", "while (i < len && base[pos + i] == pat[i]) ++i;"),
    ("resolver: everything matches", "b200time.cpp",
     "while (i < len && (mask[i] || base[pos + i] == pat[i])) ++i;", "while (i < len) ++i;"),
    ("resolver: anchored pins unchecked", "b200time.cpp",
     "            if (!pin.mask[k] && live[k] != pin.bytes[k]) {", "            if (false) {"),
    ("resolver: disagreeing derivations tolerated", "b200time.cpp",
     "        if (have[ev.site] && Sites[ev.site] != v) {", "        if (false) {"),
    ("resolver: a changed call site tolerated", "b200time.cpp",
     "if (site[0] != 0xE8 || target != Sites[B200_CALLS[c].function]) {", "if (false) {"),
    ("resolver: first derivation of a call site", "b200time.cpp",
     "        else v = at + 4 + *(const unsigned *)at;", "        else v = at;"),
    ("resolver: ambiguous slot accepted", "b200time.cpp", "    return found == 1;", "    return found >= 1;"),
    ("resolver: every pin found at the first range only", "b200time.cpp",
     "for (unsigned r = 0; r < codeCount && hits < 2; ++r) {", "for (unsigned r = 0; r < 0 && hits < 2; ++r) {"),
    ("resolver: Save need not follow Load", "b200time.cpp",
     "if (Sites[B200_SITE_GAME_STATE_SLOT_SAVE] != Sites[B200_SITE_GAME_STATE_SLOT_LOAD] + 4) {", "if (false) {"),
    ("setting off still plans", "b200time.cpp", "    if (!enabled) return 0;\n", ""),
    ("abi: SetSpeed is another site", "b200time_time.inc", "SetSpeed = (SetSpeedFn)SITE(SET_SPEED);",
     "SetSpeed = (SetSpeedFn)SITE(GAME_NEW);"),
    ("abi: wrong age field base", "b200time_time.inc", "GameStatePtr = (unsigned char **)SITE(GAME_STATE_INSTANCE_PTR);",
     "GameStatePtr = (unsigned char **)SITE(GAME_TIME);"),
    # Choose Time Skip Amount
    ("skip: not driven by the game's aging", "b200time_time.inc", "    TimeSkipStep();\n    NativeIncrementAge",
     "    NativeIncrementAge"),
    ("skip: steps bigger than a Time Warp", "b200time_time.inc", "kSkipStepYears = 3;", "kSkipStepYears = 6;"),
    ("skip: no wait between steps", "b200time_time.inc", "now - Skip.settledAt < kSkipSettleMs", "false"),
    ("skip: runs while paused", "b200time_time.inc", "static bool SkipHeld() { return GamePaused() || ",
     "static bool SkipHeld() { return "),
    ("skip: runs under a game dialog", "b200time_time.inc", "        if (node[B200TC_EVENT_NODE_MODAL]) return 1;\n", ""),
    ("skip: runs under the tutorial tip", "b200time_time.inc", "GamePaused() || SkipTipShowing() ||", "GamePaused() ||"),
    ("skip: runs on another screen", "b200time_time.inc", "return main ? 0 : 1;", "return 0;"),
    ("skip: no second of play after a hold", "b200time_time.inc", " || now - Skip.clearSince < kSkipSettleMs", ""),
    ("skip: the timer does not look", "b200time_time.inc", "    if (Skip.active) SkipObserve();\n}", "}"),
    ("skip: starts while paused", "b200time_time.inc",
     "if (GamePaused()) {\n        MessageBoxW(dlg, TRW(L\"Choose Time Skip Amount is unavailable",
     "if (false) {\n        MessageBoxW(dlg, TRW(L\"Choose Time Skip Amount is unavailable"),
    ("skip: money spent before the first step is not checked", "b200time_time.inc",
     "if (!Skip.charged && Skip.price && *Money < (double)Skip.price) {", "if (false) {"),
    ("skip: never paid", "b200time_time.inc", "        if (cost) MoneySpend(Money, -(float)cost, false);\n", ""),
    ("skip: paid twice", "b200time_time.inc", "MoneySpend(Money, -(float)cost, false);",
     "MoneySpend(Money, -2 * (float)cost, false);"),
    ("skip: a load keeps it", "b200time_time.inc", "    TimeSkipDrop();\n    WarpPending = 0;", "    WarpPending = 0;"),
    ("skip: another family goes on", "b200time_time.inc",
     "if (AnyoneCanAge()) TimeSkipStop(LOG_TEXT(\"stopped early. Another family is at home.\"), 0);",
     "if (AnyoneCanAge()) return;"),
    ("skip: no closing notice", "b200time_time.inc",
     "    MessageBoxW(GetActiveWindow(), text, title, MB_OK | MB_ICONINFORMATION);", ""),
    ("skip: 73 years accepted", "b200time_time.inc", "years > (UINT)kSkipMaxYears", "years > (UINT)kSkipMaxYears + 1"),
    ("skip: Time Warp not refused while it runs", "b200time_time.inc",
     "    if (TimeSkipBusy(dlg)) {\n"
     "        LogPurchase(kPurchaseRefused, item, 0, PurchasePriceNow(), LOG_TEXT(\"A time skip is under way.\"));\n"
     "        return;\n    }\n    if (WarpUnderWay()) {\n        MessageBoxW(dlg, TRW(L\"A time warp is already",
     "    if (WarpUnderWay()) {\n        MessageBoxW(dlg, TRW(L\"A time warp is already"),
    ("skip: steps not logged", "b200time_time.inc",
     "    LogTimeWarp(WarpPending, Skip.stepYears * kSkipTicksPerYear, cost, Skip.free, by);\n", ""),
]


def _mutant_dll(work: Path, name: str, rel: str, old: str, new: str) -> Path:
    src = work / "src"
    shutil.copytree(SRC, src)
    # b200time.cpp includes "../shared/scroll_both.h" (dialog scroll bars) and "../common/save_layout.h" (the one
    # native router), so the copy needs runtime\native\shared and runtime\native\common beside it, or every mutant
    # fails to compile for a reason that has nothing to do with the mutation.
    for beside in ("shared", "common"):
        shutil.copytree(NATIVE / beside, work / beside)
    path = src / rel
    text = path.read_text()
    assert text.count(old) == 1, f"mutation {name!r}: the original text matches {text.count(old)} times"
    path.write_text(text.replace(old, new))
    r = _cl(src, work / "out", "mutant", "/DB200TIME_TEST", warn="/W1")
    assert r.returncode == 0, f"mutation {name!r} does not compile:\n{r.stdout}\n{r.stderr}"
    return work / "out" / "mutant.dll"


def _scenarios_fail(dll: Path) -> str | None:
    """Run every scenario at both deltas; return the first failure's text, or None if all passed."""
    scen = _scen()
    for delta in DELTAS:
        for fn in scen.ALL:
            try:
                _run(scen, dll, delta, fn, True)
            except BaseException as e:  # noqa: BLE001  (an assertion or an emulator error both count)
                return f"{fn.__name__} @ {delta:#x}: {type(e).__name__}"
        for fn in scen.STOCK + scen.OFF:
            try:
                _run(scen, dll, delta, fn, False)
            except BaseException as e:  # noqa: BLE001
                return f"{fn.__name__} @ {delta:#x}: {type(e).__name__}"
    # The scenarios replace the DLL's byte-by-byte ScanPattern by a native one (too slow to emulate
    # for every scenario); the real one is judged here, once, so a mutation of it is caught too.
    import b200_time_emu as E
    before = set(E.LIVE)
    try:
        w = scen.World(CORE_EXE, str(dll), 0x1A0000, install=False, native_scan=False)
        status, writes = w.test_plan(True)
        assert status == 1 and len(writes) == 7
        out = w.e.alloc(4 * 64)
        w.e.call(w.e.dll_export("B200Time_TestSites"), (out,))
        for i, name in enumerate(w.model.sites[:w.model.dll_sites]):
            assert w.e.r32(out + 4 * i) == w.s(name), name
    except BaseException as e:  # noqa: BLE001
        return f"the real scan: {type(e).__name__}"
    finally:
        E.close_since(before)
        before.clear()
    return None


def test_the_unmutated_module_passes_the_same_check(built):
    # the mutation harness must be able to say "all passed"
    assert _scenarios_fail(built["test"]) is None


def test_every_mutation_is_caught(built, tmp_path):
    need_vs()
    _scen()
    # build all mutants in parallel, then judge each one
    def build(i_m):
        i, (name, rel, old, new) = i_m
        return name, _mutant_dll(tmp_path / f"m{i:02d}", name, rel, old, new)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        dlls = list(pool.map(build, enumerate(MUTATIONS)))
    survivors = []
    for name, dll in dlls:
        verdict = _scenarios_fail(dll)
        if verdict is None:
            survivors.append(name)
        gc.collect()
        used = _private_bytes()
        assert used <= MEMORY_CAP, (
            f"after mutation {name!r} this process holds {used / (1 << 30):.1f} GB of private memory (cap "
            f"{MEMORY_CAP >> 30} GB): the emulators are no longer freed per mutation (b200_time_emu.LIVE)")
    assert not survivors, "mutations the scenarios did not catch: " + ", ".join(survivors)
