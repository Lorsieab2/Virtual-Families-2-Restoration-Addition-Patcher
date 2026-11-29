"""Keep the Game's Own Log (ldwLog.txt) for the B200 executable (companion DLL vf2gamelog_b200.dll).

A port of the Virtual Families 1 Fun Patcher's KeepGameLog (native/vf1gamelog/vf1gamelog.c), itself the Virtual
Villagers patcher's VVFP Game Log.dll. Layers (nothing here starts the game; there is no live test):

* always: the DLL source, the generator and the exporter agree on the names, the folder, the ini, the host table,
  the loader (first of all the companion DLLs) and the runtime byte (.vf2glog); the DLL source holds no game
  address; the setting is a normal Optional row, on by default, in the final playtest profile and in Owner's
  Defaults, its description naming its dependency in bold;
* with the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR): the vanilla ldwLog::WriteLine is
  exactly the 37 bytes the DLL checks, its relocations exactly the DLL's wildcards, the file opened "wt" unless the
  append byte the constructor clears is set; its seven calls are the only calls of any ldwLog writer;
* with the B210 matrix executables (VF2_B200_MATRIX_GLOB, every variant): the writer's run is in each exactly once,
  the seven calls reach it, and its relocated "at" field points at "at" with "wt" beside it;
* with Visual Studio (VF2_VCVARS32): the DLL builds with /W4 /WX, exports only B200GameLog_Startup, and the harness
  (runtime/native/b200gamelog/game_log_harness.cpp, the DLL's own source) runs every rule: the line format, lines
  kept across runs, repeats, the per-minute cap, the roll-over at 4 MiB, safety, the install over matching and
  differing bytes, and Startup's refusals (no ini, an unknown host table, an address outside the executable).
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runtime" / "native" / "b200gamelog"
sys.path.insert(0, str(ROOT / "work"))

VCVARS = os.environ.get("VF2_VCVARS32")
MATRIX_GLOB = os.environ.get("VF2_B200_MATRIX_GLOB")
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
SETTING = "keep_game_log"
WRITER = "?WriteLine@ldwLog@@QAAXPBDZZ"

# ldwLog::WriteLine's first 37 bytes; None = a relocated field (any value).
STOCK = bytes.fromhex("558BEC83EC30A10000000033C58945FC538B5D085657BF000000008B33833E00753A8B4608")
WILD = set(range(7, 11)) | set(range(23, 27))
# The seven calls of ldwLog::WriteLine in the game's objects (object, function).
CALLERS = {
    ("VillagerPlans.obj", "?AbortPlans@CVillagerPlans@@QAEXXZ"),
    ("ldwFontImpl.obj", "?Load@ldwFontImpl@@QAE_NPBDPAUFontTableEx@ldwFont@@H@Z"),
    ("ldwImageImpl.obj", "??0ldwImageImpl@@QAE@PBD@Z"),
    ("ldwSound.obj", "??0ldwSoundFx@@QAE@PBD@Z"),
    ("theMainScene.obj", "?UpdateScene@theMainScene@@MAEXXZ"),
    ("theStringManager.obj", "??0theStringManagerImpl@@QAE@XZ"),
}


def source() -> str:
    return (SRC / "b200gamelog.cpp").read_text(encoding="utf-8")


def gen_text() -> str:
    return (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")


def code_only(text: str) -> str:
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)


def pattern() -> re.Pattern:
    return re.compile(b"".join(b"." if i in WILD else re.escape(bytes([b])) for i, b in enumerate(STOCK)), re.DOTALL)


# ===================================================================== always
def test_the_dll_checks_the_writers_bytes_and_wildcards():
    text = source()
    stock = re.search(r"WRITER_STOCK\[STOCK_LENGTH\] = \{([^}]*)\}", text).group(1)
    assert bytes(int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", stock)) == STOCK
    wild = re.search(r"WRITER_WILD\[STOCK_LENGTH\] = \{([^}]*)\}", text).group(1)
    flags = [int(x) for x in re.findall(r"\b[01]\b", wild)]
    assert len(flags) == len(STOCK) and {i for i, f in enumerate(flags) if f} == WILD
    assert "#define STOCK_LENGTH 37" in text and "#define SITE_LENGTH 6" in text
    # whole instructions: push ebp (1), mov ebp, esp (2), sub esp, 30h (3)
    assert STOCK[:6] == bytes.fromhex("558BEC83EC30")


def test_the_dll_holds_no_game_address_and_writes_only_the_writers_entry():
    text = code_only(source())
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
    assert not found, found
    assert text.count("VirtualProtect(") == 2 and text.count("write_code(") == 2      # its definition and one call
    assert "write_code(va, bytes, SITE_LENGTH)" in text
    assert "VirtualAlloc" not in text and "HeapAlloc" not in text
    # every check before the one write
    start = source()[source().index("B200GameLog_Startup(const GameLogHost *host) {"):]
    order = [start.index(x) for x in ("setting_on()", "host->magic != HOST_MAGIC", "in_image(", "install(")]
    assert order == sorted(order)


def test_the_rules_are_the_owners():
    text = source()
    for needle in ("#define ROLL_BYTES (4u * 1024u * 1024u)", "#define REPEAT_SECONDS 60", "#define RATE_LINES 1000u",
                   '"---- Game started ----"', 'L"\\\\ldwLog *.txt"', 'L"\\\\ldwLog "', "FILE_APPEND_DATA",
                   "OPEN_ALWAYS", "MoveFileW(from, to)"):
        assert needle in text, needle
    assert "DeleteFile" not in code_only(text)                # nothing is ever deleted


def test_names_agree_everywhere():
    text = source()
    for needle in ('L"vf2gamelog.ini"', 'L"KeepGameLog"', "B200GameLog_Startup", 'L"vf2gamelog.log"',
                   "#define HOST_MAGIC 0x474C4656u", "#define HOST_VERSION 1u"):
        assert needle in text, needle
    gen = gen_text()
    for needle in ('GAME_LOG_FLAG_SECTION = ".vf2glog"', 'GAME_LOG_DLL_NAME = "vf2gamelog_b200.dll"',
                   'GAME_LOG_INI_NAME = "vf2gamelog.ini"', 'GetProcAddress(module, "B200GameLog_Startup")',
                   "if (gVF2GameLog == 1) VF2LoadGameLogDll();", '#pragma section(".vf2glog", read, write)',
                   "volatile unsigned char gVF2GameLog = 0;", '"__VF2_GAME_LOG_RELATIVE_PATH__"',
                   "patch_game_log_manifest(manifest)", f'GAME_LOG_SETTING = "{SETTING}"',
                   '#pragma comment(linker, "/alternatename:_VF2GameLogWriteLineSymbol=' + WRITER + '")',
                   "gVF2GameLogHost.magic = 0x474C4656u;", "gVF2GameLogHost.version = 1;",
                   "gVF2GameLogHost.writeLine = (void *)&VF2GameLogWriteLineSymbol;"):
        assert needle in gen, needle
    assert gen.count("gVF2GameLog ==") == 1 and gen.count("volatile unsigned char gVF2GameLog") == 1
    # the host table's layout is the DLL's
    host = gen[gen.index("struct VF2GameLogHost {"):]
    host = host[:host.index("};")]
    assert re.findall(r"(\w+);", host) == ["magic", "version", "size", "writeLine"]
    dll = text[text.index("struct GameLogHost {"):]
    dll = dll[:dll.index("};")]
    assert re.findall(r"(\w+);", dll) == ["magic", "version", "size", "writeLine"]


def test_the_loader_is_first_of_all_the_companion_dlls():
    gen = gen_text()
    wrapper = gen[gen.index("extern \"C\" void *__cdecl VF2GameStateGetAfterTimeControlsLoad() {"):]
    wrapper = wrapper[:wrapper.index("return theGameState::Get();")]
    loads = re.findall(r"if \((gVF2\w+) == 1\)", wrapper)
    assert loads[0] == "gVF2GameLog" and loads.count("gVF2GameLog") == 1
    assert "if (gVF2TimeControls == 1) VF2LoadTimeControlsDll();" in wrapper


def test_the_setting_row():
    import export_offline_patch_bundle as X
    row = next(r for r in X.SETTINGS if r["id"] == SETTING)
    assert row["label"] == "Keep the Game's Own Log (ldwLog.txt)"
    assert row["default"] is True and row["category"] == "optional"
    for needle in ("ldwLog.txt", "---- Game started ----", "once a minute", "1,000 lines", "4 MiB", "ldwLog 1.txt",
                   "nothing is ever deleted", "**Needs Patch game executable (always on).**", "On by default",
                   "companion DLL", "Virtual Families 2 Patcher Files"):
        assert needle in row["description"], needle
    assert SETTING in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS and SETTING in X.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert X.RUNTIME_FLAG_SECTION_BY_SETTING[SETTING] == ".vf2glog"
    sys.path.insert(0, str(ROOT / "src"))
    import offline_vf2_patcher_gui as gui
    assert SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS          # Owner's Defaults ticks it
    import vf2_how_to_use as guides
    assert SETTING in guides.setting_keys()
    text = guides.guide(SETTING).text
    for needle in ("ldwLog.txt", "---- Game started ----", "1,000 lines", "4 MiB", "Nothing is ever deleted",
                   "On by default"):
        assert needle in text, needle


def test_the_exporter_ships_the_dll_and_ini_behind_the_setting(tmp_path, monkeypatch):
    import export_offline_patch_bundle as X
    assert X.game_log_asset_patches(tmp_path, None, {}) == []          # a build without the loader: nothing
    contract = {"GameLog": {"companion_dll": X.GAME_LOG_DLL_NAME, "companion_ini": X.GAME_LOG_INI_NAME,
                            "runtime_flag": {"source_section": ".vf2glog"}}}
    with pytest.raises(ValueError, match="--game-log-dll"):
        X.game_log_asset_patches(tmp_path, None, contract)
    wrong = tmp_path / "other.dll"
    wrong.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.game_log_asset_patches(tmp_path, wrong, contract)
    dll = tmp_path / "in" / X.GAME_LOG_DLL_NAME
    dll.parent.mkdir()
    dll.write_bytes(b"MZ shipped B200GameLog_Startup")
    monkeypatch.setattr(X, "require_vf2_pe32_x86", lambda path, label: None)
    out = tmp_path / "bundle"
    records = X.game_log_asset_patches(out, dll, contract)
    assert [r["file_path"] for r in records] == ["Virtual Families 2 Patcher Files/vf2gamelog_b200.dll",
                                                 "Virtual Families 2 Patcher Files/vf2gamelog.ini"]
    for r in records:
        assert r["requires"] == ["core_executable", SETTING] and r["remove_when_disabled"] is True
    assert (out / "payload" / "GameLog" / X.GAME_LOG_INI_NAME).read_bytes() == b"[Patches]\r\nKeepGameLog=1\r\n"
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--game-log-dll", args.game_log_dll)' in rel and "vf2gamelog_b200.dll" in rel
    assert '"build_b200gamelog.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")


def test_the_generator_manifest():
    sys.path.insert(0, str(ROOT / "work"))
    import patch_mobile_furniture_pack as G
    manifest = {"TimeControls": {}}
    G.patch_game_log_manifest(manifest)
    entry = manifest["GameLog"]
    assert entry["runtime_flag"]["source_section"] == ".vf2glog" and entry["runtime_flag"]["default"] == "00"
    assert entry["companion_dll"] == "vf2gamelog_b200.dll" and entry["companion_ini"] == "vf2gamelog.ini"
    assert entry["offline_patcher_setting"] == SETTING and entry["default"] is True
    with pytest.raises(RuntimeError):
        G.patch_game_log_manifest({})


# ===================================================================== the vanilla objects
def _objects():
    if not (OBJ_DIR / "ldwLog.obj").is_file():
        pytest.skip("needs the B200 desktop objects (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR)")
    from coff_patch import CoffObject
    return CoffObject


def relocations(obj, section_index):
    """(offset in the section, symbol name) of each relocation of a section."""
    sec = obj.section(section_index)
    out = []
    for k in range(sec.nreloc):
        va, index, _kind = struct.unpack_from("<IIH", obj.buf, sec.reloc_ptr + 10 * k)
        out.append((va, obj.symbol_by_index[index].name if index in obj.symbol_by_index else "?"))
    return out


def test_the_vanilla_writer_is_what_the_dll_checks():
    CoffObject = _objects()
    obj = CoffObject(OBJ_DIR / "ldwLog.obj")
    sym = obj.symbol(WRITER)
    sec = obj.section(sym.section)
    start = sec.raw_ptr + sym.value
    code = bytes(obj.buf[start:start + len(STOCK)])
    inside = {va - sym.value: name for va, name in relocations(obj, sym.section)
              if sym.value <= va < sym.value + len(STOCK)}
    assert inside == {7: "___security_cookie", 23: "??_C@_02CPIDLAI@at?$AA@"}   # the cookie's address, "at"
    assert all(code[i] == b for i, b in enumerate(STOCK) if i not in WILD)
    assert all(code[i] == 0 for i in WILD)
    # the append byte (+0Ch of the impl) is cleared by both constructors and set by nothing
    for ctor in ("??0ldwLog@@AAE@XZ", "??0ldwLog@@AAE@PBD_N@Z"):
        c = obj.symbol(ctor)
        body = bytes(obj.buf[obj.section(c.section).raw_ptr + c.value:][:0x40])
        assert bytes.fromhex("C6400C00") in body, ctor             # mov byte ptr [eax+0Ch], 0


def test_the_seven_calls_are_the_only_calls_of_any_log_writer():
    CoffObject = _objects()
    calls = []
    for path in sorted(OBJ_DIR.glob("*.obj")):
        if path.name == "ldwLog.obj":
            continue
        try:
            obj = CoffObject(path)
        except Exception:
            continue
        text = obj.buf
        if b"@ldwLog@@" not in text:
            continue
        for sec in obj.sections:
            for _va, name in relocations(obj, sec.index):
                if "@ldwLog@@" in name and not name.startswith("?Get@") and not name.startswith("?Destroy@"):
                    calls.append((path.name, name))
    assert sorted(calls) == sorted([(o, WRITER) for o, _ in CALLERS] + [("theStringManager.obj", WRITER)])


# ===================================================================== the B210 matrix executables
def test_every_matrix_executable_has_the_writer_once_with_its_seven_calls():
    found = sorted(Path(p) for p in glob.glob(MATRIX_GLOB)) if MATRIX_GLOB else []
    if not found:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix executables")
    pefile = pytest.importorskip("pefile")
    rx = pattern()
    for exe in found:
        pe = pefile.PE(str(exe), fast_load=True)
        image = pe.get_memory_mapped_image()
        base = pe.OPTIONAL_HEADER.ImageBase
        hits = [m.start() for m in rx.finditer(image)]
        assert len(hits) == 1, (exe, len(hits))
        at = hits[0]
        target = base + at
        calls = [i for i in (m.start() for m in re.finditer(b"\xE8", image))
                 if i + 5 <= len(image) and (base + i + 5 + struct.unpack_from("<i", image, i + 1)[0]) & 0xFFFFFFFF
                 == target]
        assert len(calls) == 7, (exe, len(calls))
        at_string = struct.unpack_from("<I", image, at + 23)[0] - base
        assert image[at_string:at_string + 3] == b"at\0", exe
        assert b"wt\0" in image[at_string - 8:at_string + 8], exe


# ===================================================================== built
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("gamelog_build")
    run = subprocess.run(["cmd.exe", "/c", str(ROOT / "runtime" / "native" / "build_b200gamelog.bat"), "test"],
                         capture_output=True, text=True,
                         env={**os.environ, "VF2_VCVARS32": VCVARS, "VF2_GAMELOG_BUILD_DIR": str(out)})
    assert run.returncode == 0, run.stdout + run.stderr
    assert (out / "vf2gamelog_b200.dll").is_file() and (out / "vf2gamelog_harness.exe").is_file(), run.stdout
    return out


def test_the_dll_exports_only_its_startup(built):
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(built / "vf2gamelog_b200.dll"))
    assert {e.name for e in pe.DIRECTORY_ENTRY_EXPORT.symbols} == {b"B200GameLog_Startup"}
    assert pe.FILE_HEADER.Machine == 0x14C                     # 32-bit, as the game


def test_every_rule_runs_in_the_harness(built, tmp_path):
    harness = tmp_path / "vf2gamelog_harness.exe"
    shutil.copy2(built / "vf2gamelog_harness.exe", harness)
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=300, cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout
    count = int(re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", r.stdout).group(1))
    assert count >= 28
