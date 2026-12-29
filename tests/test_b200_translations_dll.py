"""Translations for the B200 executable (companion DLL vf2tr_b200.dll).

Layers (nothing here starts the game; there is no live test):

* always: the sites module, the header, the DLL source and the limits agree; the DLL source holds no game address;
  every trampoline is made executable before an entry is written (a trampoline in a data section crashed B207 on the
  real game under DEP even though emulation passed); the Unicode contract is the one the spec names;
* with the B200 core executable (VF2_B200_CORE_EXE): capstone + pefile prove every pin, the header is a fresh render,
  a damaged executable is refused, and every other executable given resolves (VF2_UNICODE_EXE, VF2_B207_MATRIX_GLOB);
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled DLL runs inside
  unicorn with the REAL game code (the lookup, the template filler, strncpy, sprintf) at the link address and
  relocated: the overrides, the choices by person, the room of every kind of line, the guards on strncpy and sprintf,
  the order of the writes (every trampoline executable before any entry is written), Windows-1252 and UTF-8 text, the
  percent rule, and a file that is no use leaving the game exactly as it was.
"""
from __future__ import annotations

import glob
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200tr"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "work"))

import b200_translations_sites as S  # noqa: E402
import vf2_translation_format as tf  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
OTHER_EXE = os.environ.get("VF2_UNICODE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x01230000)
LIMITS = json.loads((ROOT / "src" / "vf2_translation_limits.json").read_text(encoding="utf-8"))
SETTING = "translations"
RETRY = "Réessayer"                      # French for Try Again (line 113)


def core_exe() -> str:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    pytest.importorskip("pefile")
    pytest.importorskip("capstone")
    return CORE_EXE


# ===================================================================== always
def test_header_is_the_sites_module():
    header = (SRC / "b200tr_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char tpin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        assert bytes(int(x, 16) for x in m.group(1).split(", ")) == pin.bytes, pin.name
    for key in ("RECORD_SIZE", "RECORD_OVERRIDE", "MAX_LINE", "STATUS_MAGIC"):
        assert "#define TR_%s 0x%Xu" % (key, getattr(S, key)) in header, key
    assert re.findall(r"(?m)^    TR_PIN_(\w+),$", header) == [p.name.upper() for p in S.PINS]
    assert '#define TR_GAME_TITLE_TEXT "Virtual Families 2"' in header
    steal = re.search(r"TR_STEAL\[TR_PIN_COUNT\] = \{ ([^}]*) \}", header).group(1)
    assert steal == ", ".join(f"{p.steal}u" for p in S.PINS)


def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200tr.c").read_text(encoding="utf-8-sig")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if 0x400000 <= int(x, 16) < 0x10000000]
    assert not found, f"literal addresses in the module source: {found}"


def test_every_trampoline_is_made_executable_before_an_entry_is_written():
    """A trampoline in a data section crashed B207 under DEP although the emulation passed: the test reads the
    source. Every `static unsigned char XTrampoline[..]` is passed to make_trampoline, which VirtualProtects it
    PAGE_EXECUTE_READWRITE before it copies a byte; and every trampoline is made before any entry is written."""
    text = (SRC / "b200tr.c").read_text(encoding="utf-8-sig")
    declared = set(re.findall(r"static\s+unsigned\s+char\s+(\w*Trampoline)\s*\[", text))
    assert declared == {"StrncpyTrampoline", "SprintfTrampoline"}, declared
    body = text[text.index("static int make_trampoline("):]
    body = body[:body.index("\n}\n")]
    assert "VirtualProtect(tramp, 16, PAGE_EXECUTE_READWRITE" in body
    assert body.index("VirtualProtect(tramp, 16, PAGE_EXECUTE_READWRITE") < body.index("tramp[k] = original[k]")
    install = text[text.index("static int install_guards(void)"):]
    install = install[:install.index("\n}\n")]
    for name in declared:
        assert name in install, name
    assert install.index("make_trampoline(") < install.index("write_code(hook_entry[k], jmp, 5)")
    # nothing else in the source copies code bytes into a Trampoline array or jumps into a static array
    code = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    assert len(re.findall(r"PAGE_EXECUTE_READWRITE", code)) == 2         # make_trampoline and write_code


def test_the_unicode_contract():
    text = (SRC / "b200tr.c").read_text(encoding="utf-8-sig")
    assert S.UNICODE_ACTIVE_EXPORT == "B200Unicode_UnicodeTextActive"
    assert '"B200Unicode_UnicodeTextActive"' in text and '"_B200Unicode_UnicodeTextActive@0"' in text
    assert 'L"vf2unicode_b200.dll"' in text and 'L"vf2unicodefont_b200.dll"' in text
    assert "text_mode = unicode_text_active();" in text
    # UTF-8 only when the DLL says its hooks are installed; the status block's installed flag is the fallback
    assert "st[4] != 0" in text and "UNI_STATUS_MAGIC" in text


def test_the_limits_are_a_table_of_the_games_copies():
    assert LIMITS["executables"] >= 1 and LIMITS["get_string_calls"] > 600
    assert LIMITS["never"] == {"36": "the decimal point (eString_Decimal): numbers are written with it"}
    # 0x1013 is the newest record (Set Age to 18's No button, B212), not a capacity: see
    # test_the_reader_finds_the_table_in_a_patched_game
    assert all(1 <= int(i) <= 0x1013 for i in LIMITS["strncpy_room"]) and all(v > 0 for v in LIMITS["strncpy_room"].values())
    # the B209 records the generated code copies into fixed fields: the caption strncpy(.., 0x27), the two counters'
    # labels (.., 55): the count less the NUL. (The Adoption Services choice's records 0xFF7..0xFF9 have no copy in
    # any build: patch_vf3_style_child_adoption_chooser is not called by the generator, so no executable holds it.)
    assert [LIMITS["strncpy_room"][str(i)] for i in (0xFF3, 0xFF5, 0xFF6)] == [38, 54, 54]
    assert all(str(i) not in LIMITS["strncpy_room"] for i in (0xFF7, 0xFF8, 0xFF9))
    assert all(i not in LIMITS["english_length"] for i in (0xFF3, 0xFF5, 0xFF6, 0xFF7, 0xFF8, 0xFF9, 0xFFA))
    # Revive's two buttons, strncpy(.., 63) into a 64-byte field: 62 bytes and the NUL. Its other lines are appended
    # with a bounded copy (VF2ReviveAppend) or shown whole in a message box, so they have no room of their own.
    assert [LIMITS["strncpy_room"][str(i)] for i in (0xFFF, 0x1000)] == [62, 62]
    assert all(str(i) not in LIMITS["strncpy_room"] and i not in LIMITS["english_length"]
               for i in (0xFFB, 0xFFC, 0xFFD, 0xFFE, 0x1001, 0x1002, 0x1003))
    # Pick an Event: its Pick This Event button (4103) was the same strncpy(.., 63) as Revive's until Pick an Event
    # became one Windows dialog (54334a36, B212's in-place update): the dialog takes the text whole (VF2PickWide), no
    # executable copies it into a fixed field, so it has no room of its own. Its "That event can't happen right now"
    # line (0x100B) is shown whole in the game's message box (VF2ReviveMessage), as Revive's lines are, so it is not cut
    # to the English length either. (The reader once took a copy after it for its own; since #667 logs the refund
    # first, the reader sees the message box call it really is.)
    assert "4103" not in LIMITS["strncpy_room"] and 0x100B not in LIMITS["english_length"]
    # Set Age to 18 (B212): its Yes and No buttons (0x1012, 0x1013) are the same strncpy(.., 63) (62 bytes); the
    # question (0x1011) has no room of its own and is not cut to the English length
    assert [LIMITS["strncpy_room"].get(str(i)) for i in (0x1011, 0x1012, 0x1013)] == [None, 62, 62]
    assert 0x1011 not in LIMITS["english_length"]
    header = (SRC / "b200tr_limits.h").read_text()
    for k, v in LIMITS["strncpy_room"].items():
        assert "{ %d, %d }," % (int(k), v) in header
    assert "B200TR_NEVER[] = { 36, 0 }" in header


def _gen_text():
    return (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")


def test_names_agree_everywhere():
    c = (SRC / "b200tr.c").read_text(encoding="utf-8-sig")
    for needle in ('L"vf2tr.ini"', 'L"Translations"', "B200Tr_Startup", 'L"Translations.log"', 'L"Translation.ini"',
                   'L"Translation.txt"', "TR_GAME_TITLE_TEXT"):
        assert needle in c, needle
    gen = _gen_text()
    for needle in ('TRANSLATIONS_FLAG_SECTION = ".vf2trns"', 'TRANSLATIONS_DLL_NAME = "vf2tr_b200.dll"',
                   'TRANSLATIONS_INI_NAME = "vf2tr.ini"', 'GetProcAddress(module, "B200Tr_Startup")',
                   "if (gVF2Translations == 1) VF2LoadTranslationsDll();", '#pragma section(".vf2trns", read, write)',
                   "volatile unsigned char gVF2Translations = 0;", '"__VF2_TRANSLATIONS_RELATIVE_PATH__"',
                   "patch_translations_manifest(manifest)", f'TRANSLATIONS_SETTING = "{SETTING}"'):
        assert needle in gen, needle
    # loaded LAST: after the Unicode text DLLs it asks whether they draw UTF-8
    at = gen.index("if (gVF2Translations == 1) VF2LoadTranslationsDll();")
    assert gen.index('else if (gVF2UnicodeFont == 1) VF2LoadUnicodeDll("__VF2_UNICODE_FONT_RELATIVE_PATH__");') < at
    assert gen.count("gVF2Translations") == 3 and gen.count("gVF2Translations ==") == 1
    assert S.DLL_NAME == "vf2tr_b200.dll" and S.INI_KEY == "Translations" and S.INI_NAME == "vf2tr.ini"
    assert S.PATCHER_FOLDER == "Virtual Families 2 Patcher Files" and S.FLAG_SECTION == ".vf2trns"
    assert S.CHOICE_NAME == "Translation.ini" and S.COPY_NAME == "Translation.txt" and S.LOG_NAME == "Translations.log"
    bat = (RUNTIME / "native" / "build_b200tr.bat").read_text()
    assert "/W4 /WX" in bat and "b200tr.c" in bat and "/DB200TR_TEST" in bat
    assert "build_b200tr.bat" in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--translations-dll", args.translations_dll)' in rel and "vf2tr_b200.dll" in rel


def test_the_setting_row_is_optional_and_on_by_default():
    import export_offline_patch_bundle as X
    rows = {r["id"]: r for r in X.SETTINGS}
    row = rows[SETTING]
    assert row["label"] == "Translations"
    assert row["default"] is True and row["category"] == "optional"
    for needle in ("Translations window", "next game start", "stays in English", "Render Unicode with In-Game Fonts",
                   "Use Unicode Font", "English (original)", "companion DLL", "Virtual Families 2 Patcher Files"):
        assert needle in row["description"], needle
    assert SETTING in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS and SETTING in X.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert X.RUNTIME_FLAG_SECTION_BY_SETTING[SETTING] == ".vf2trns"
    sys.path.insert(0, str(ROOT / "src"))
    import offline_vf2_patcher_gui as gui
    assert SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS          # Owner's Defaults ticks it


def test_the_exporter_ships_the_dll_and_ini_behind_the_setting(tmp_path):
    import export_offline_patch_bundle as X
    assert X.translations_asset_patches(tmp_path, None, {}) == []     # a build without the loader: nothing
    contract = {"Translations": {"companion_dll": X.TRANSLATIONS_DLL_NAME, "companion_ini": X.TRANSLATIONS_INI_NAME,
                                 "runtime_flag": {"source_section": ".vf2trns"}}}
    with pytest.raises(ValueError, match="--translations-dll"):
        X.translations_asset_patches(tmp_path, None, contract)
    wrong = tmp_path / "other.dll"
    wrong.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.translations_asset_patches(tmp_path, wrong, contract)


def test_the_exporter_records(tmp_path, monkeypatch):
    import export_offline_patch_bundle as X
    dll = tmp_path / "in" / X.TRANSLATIONS_DLL_NAME
    dll.parent.mkdir()
    dll.write_bytes(b"MZ shipped B200Tr_Startup")
    monkeypatch.setattr(X, "require_vf2_pe32_x86", lambda path, label: None)
    contract = {"Translations": {"companion_dll": X.TRANSLATIONS_DLL_NAME, "companion_ini": X.TRANSLATIONS_INI_NAME}}
    out = tmp_path / "bundle"
    records = X.translations_asset_patches(out, dll, contract)
    assert [r["file_path"] for r in records] == ["Virtual Families 2 Patcher Files/vf2tr_b200.dll",
                                                 "Virtual Families 2 Patcher Files/vf2tr.ini"]
    for r in records:
        assert r["requires"] == ["core_executable", SETTING] and r["remove_when_disabled"] is True
    assert (out / "payload" / "Translations" / X.TRANSLATIONS_INI_NAME).read_bytes() == b"[Patches]\r\nTranslations=1\r\n"
    test_build = tmp_path / "t" / X.TRANSLATIONS_DLL_NAME
    test_build.parent.mkdir()
    test_build.write_bytes(b"MZ B200Tr_Startup B200Tr_TestInstall")
    with pytest.raises(ValueError, match="shipped build"):
        X.translations_asset_patches(out, test_build, contract)


# ===================================================================== with the executable
def test_a_damaged_executable_is_refused():
    """A check that cannot fail is not a check: a pin that is not the executable's bytes is refused."""
    gen = pytest.importorskip("gen_b200_translations_sites")
    exe = core_exe()
    data = bytearray(Path(exe).read_bytes())
    at = data.find(S.PINS[1].bytes[:16])
    assert at >= 0
    data[at + 2] ^= 0xFF
    with pytest.raises(Exception, match="differ"):
        gen.validate(bytes(data))


def test_the_pins_are_proved_and_the_header_is_fresh():
    gen = pytest.importorskip("gen_b200_translations_sites")
    exe = core_exe()
    got = gen.validate(Path(exe).read_bytes())
    assert got["GET_STRING"] == S.GET_STRING and got["COUNT"] == S.STRING_COUNT
    assert gen.render_header(gen.Exe(Path(exe).read_bytes())) == (SRC / "b200tr_sites.h").read_text()


def test_the_pins_resolve_in_every_other_executable():
    gen = pytest.importorskip("gen_b200_translations_sites")
    core = core_exe()
    exes = [OTHER_EXE] if OTHER_EXE and Path(OTHER_EXE).is_file() else []
    pattern = os.environ.get("VF2_B207_MATRIX_GLOB")
    if pattern:
        exes += glob.glob(pattern)
    if not exes:
        pytest.skip("no other executable (VF2_UNICODE_EXE, VF2_B207_MATRIX_GLOB)")
    for other in exes:
        got = gen.validate_variant(Path(other).read_bytes(), Path(core).read_bytes())
        assert got["TABLE"] > 0x400000 and got["COUNT"] >= 0xDE8, other


def test_every_id_in_the_table_fits_the_games_own_index():
    """The string ids have no fixed cap (0xFF3 was only the B200 core's bound): the generator grows the game's index to
    the highest id + 1. Proved on the executables themselves: every id of the table is below the bound the constructor
    indexes to, GetString and the template filler refuse exactly the ids past it, and no other variable the code
    addresses lies inside the index (the only address into it is index[1], where sm.xml's loops start)."""
    gen = pytest.importorskip("gen_b200_translations_sites")
    import vf2_translation_strings as ts
    core = core_exe()
    exes = [OTHER_EXE] if OTHER_EXE and Path(OTHER_EXE).is_file() else []
    for name in ("VF2_B207_MATRIX_GLOB", "VF2_B200_MATRIX_GLOB"):
        if os.environ.get(name):
            exes += glob.glob(os.environ[name])
    if not exes:
        pytest.skip("no patched executable (VF2_UNICODE_EXE, VF2_B200_MATRIX_GLOB)")
    core_exe_ = gen.Exe(Path(core).read_bytes())
    for path in sorted(set(exes)):
        data = Path(path).read_bytes()
        ex = gen.Exe(data)
        got = gen.resolve(ex, core_exe_)
        index, bound = got["INDEX"], got["MAX_ID"]
        assert max(ts.read_table(data)) < bound, path
        assert ex.u32(got["GET_STRING"] + 23) == bound - 2 == ex.u32(got["FILL_TEMPLATE"] + 57), path
        inside = set()
        for r in ex.relocs:
            try:
                t = ex.u32(r)
            except gen.SiteError:
                continue
            if index < t < index + 4 * bound:
                inside.add(t)
        assert inside <= {index + 4}, (path, sorted(map(hex, inside)))


def test_the_id_push_is_read_from_whole_instructions_not_from_inside_the_managers_call():
    """The 40 bytes before a GetString call in the MSVC 14.52 B212 builds with Behavior Patches (0x4B2078 in the
    holiday_ornaments_behavior_patches variant): push 92h; call; cmp [esp+1Ch], 92h; jne; push esi; push 0F0h;
    call Get (E8 92 68 FF FF); mov ecx, eax. Decoded from 40 bytes back, x86 falls into step inside `call Get` and
    reads `push 0C88BFFFFh` out of its offset, which the room table once got as a line id."""
    gen = pytest.importorskip("gen_b200_translations_sites")
    capstone = pytest.importorskip("capstone")
    start = 0x4B2078
    code = bytes.fromhex("04ff306892000000e81b45fbff817c241c920000000f850203000056"
                         "68f0000000e89268ffff8bc8" "e82b6affff")
    at = start + 40
    get = start + 38 + struct.unpack_from("<i", code, 34)[0]      # the manager's Get: `call Get` is at +33
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    def read(va, n):
        return code[va - start:va - start + n]

    def last_push(decoded):
        return [i.op_str for i in decoded if i.mnemonic == "push"][-1]

    assert last_push(gen.decode_ending_at(md, read, at)) == "0xc88bffff"      # the old reading
    fixed = gen.decode_ending_at(md, read, at, {get})
    assert last_push(fixed) == "0xf0"
    assert [i.mnemonic for i in fixed[-3:]] == ["push", "call", "mov"] and fixed[-2].address == at - 7
    # and an id that is no string record is refused, never written into the DLL's unsigned short table
    scan = {"strncpy_room": {0xC88BFFFF: 38}, "english_length": set(), "format": set(), "sprintf_room": {},
            "sprintf_unproved": set(), "get_string_calls": 1, "copies": 1, "unresolved": 0}
    with pytest.raises(gen.SiteError):
        gen.merge_limits([scan])


def test_the_committed_limits_cover_the_executables_scan():
    gen = pytest.importorskip("gen_b200_translations_sites")
    core = core_exe()
    exe = OTHER_EXE if OTHER_EXE and Path(OTHER_EXE).is_file() else core
    scan = gen.scan_limits(Path(exe).read_bytes(), Path(core).read_bytes())
    for k, v in scan["strncpy_room"].items():
        assert LIMITS["strncpy_room"][str(k)] <= v, k
    assert set(scan["english_length"]) <= set(LIMITS["english_length"])
    assert set(scan["format"]) <= set(LIMITS["format"])


# ===================================================================== the DLL, built and run
@pytest.fixture(scope="module")
def test_dll(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    core_exe()
    pytest.importorskip("unicorn")
    out = tmp_path_factory.mktemp("b200tr")
    env = dict(os.environ, VF2_TR_BUILD_DIR=str(out))
    r = subprocess.run(["cmd.exe", "/d", "/c", str(RUNTIME / "native" / "build_b200tr.bat"), "test"], env=env,
                       capture_output=True, text=True)
    dll = out / "vf2tr_b200_test.dll"
    assert dll.is_file(), r.stdout + r.stderr
    assert "warning" not in r.stdout.lower(), r.stdout
    return dll


def test_the_shipped_dll_builds_clean(tmp_path):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    pefile = pytest.importorskip("pefile")
    env = dict(os.environ, VF2_TR_BUILD_DIR=str(tmp_path))
    r = subprocess.run(["cmd.exe", "/d", "/c", str(RUNTIME / "native" / "build_b200tr.bat")], env=env,
                       capture_output=True, text=True)
    dll = tmp_path / "vf2tr_b200.dll"
    assert dll.is_file(), r.stdout + r.stderr
    pe = pefile.PE(str(dll))
    exports = {e.name.decode() for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
    assert {"B200Tr_Startup", "B200Tr_TextW", "B200Tr_TextA", "B200Tr_English", "B200Tr_EnglishOf"} <= exports
    assert not any(n.startswith("B200Tr_Test") for n in exports), "the harness exports reached the shipped DLL"
    assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x40 and pe.OPTIONAL_HEADER.DllCharacteristics & 0x100   # ASLR, DEP


PER_MILLE_PROBE = r"""
#include "@SOURCE@"
#include <stdio.h>
int main(void) {
    static const char english[] = "Awarded %d coins!", translated[] = "50\xE2\x80\xB0" "d: 5% %d";
    static row r;
    int mode;
    for (r.is_format = 1; r.is_format >= 0; --r.is_format)
        for (mode = 0; mode <= 1; ++mode) {
            r.translation = (char *)translated;
            r.translation_n = sizeof(translated) - 1;
            text_mode = mode;
            if (!tt_translation_ok(english, sizeof(english) - 1, r.translation, r.translation_n, &tmpl_english,
                                   &tmpl_translation, r.is_format) || !escape_row(&r)) return 1;
            printf("%s\n", render_out(r.translation, r.translation_n, &tmpl_translation, out_mode(&r)));
        }
    return 0;
}
"""


def test_a_per_mille_sign_in_a_printf_format_line_is_no_conversion(tmp_path):
    """The game's own letters have no per mille sign: it is written "%", and in a line printf reads as a format "%%",
    so the letter after it never makes a conversion with no argument."""
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    (tmp_path / "probe.c").write_text(PER_MILLE_PROBE.replace("@SOURCE@", (SRC / "b200tr.c").as_posix()),
                                      encoding="utf-8")
    (tmp_path / "build.bat").write_text(
        f'@echo off\r\ncall "{VCVARS}" >nul || exit /b 1\r\ncl /nologo /O2 /MT /TC /W4 /WX /wd4505 /GS probe.c '
        "/link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    built = subprocess.run(["cmd.exe", "/d", "/c", str(tmp_path / "build.bat")], cwd=tmp_path, capture_output=True,
                           text=True)
    assert built.returncode == 0, built.stdout + built.stderr
    out = subprocess.run([str(tmp_path / "probe.exe")], capture_output=True, timeout=60)
    assert out.returncode == 0
    assert out.stdout.decode("utf-8").splitlines() == [
        "50%%d: 5%% %d", "50\u2030d: 5%% %d",           # a format: the game's letters, UTF-8
        "50%d: 5% %d", "50\u2030d: 5% %d"]              # no format: as written (handed to printf by its escaped copy)
    # both kinds of line, the game's and a patch's, are written that way
    assert (SRC / "b200tr.c").read_text(encoding="utf-8-sig").count("&tmpl_translation, out_mode(r));") == 2


@pytest.fixture(params=DELTAS, ids=["at_link_address", "relocated"])
def world(request, test_dll):
    import b200_translations_scenarios as T
    exe = OTHER_EXE if OTHER_EXE and Path(OTHER_EXE).is_file() else CORE_EXE
    return T.World(exe, test_dll, delta=request.param, core=CORE_EXE)


def _caption() -> int:
    """A villager's action caption: a line only strncpy(.., 0x27) copies (38 letters of room)."""
    return next(int(i) for i, v in LIMITS["strncpy_room"].items() if v == 38 and int(i) not in LIMITS["english_length"]
                and int(i) not in LIMITS["format"])


def _by_id(world):
    return {r[0]: r for r in world.records()}


def _install(world, translations, unicode=False, **kw):
    import b200_translations_scenarios as T
    return world.install(T.make_file(world, translations, **kw), unicode_active=unicode)


def test_a_translated_line_is_what_the_game_looks_up(world):
    english = _by_id(world)[112][2]
    assert _install(world, {113: RETRY, 5: "{name} voit son adorable animal."}) == 1
    st = world.status()
    assert st["installed"] == 1 and st["used"] == 2 and st["refused"] == 0 and st["guarded"] == 2 and st["resolved"] == 1
    assert world.manager_built == 1
    assert world.get_string(113) == RETRY.encode("cp1252")                  # Windows-1252: one byte for the e acute
    assert world.get_string(5) == b"{name} voit son adorable animal."
    assert world.fill(5, name=b"Zo\xeb") == b"Zo\xeb voit son adorable animal."
    assert world.get_string(112) == english                                  # a line not translated: the English
    assert sum(1 for v in world.table_overrides() if v) == 2


def test_the_games_person_choice_for_both_sexes(world):
    text = {i: r[2].decode("cp1252") for i, r in _by_id(world).items()}
    line = 861                                   # "{name} got that promotion {he/she} was hoping for! "
    assert text[line].startswith("{name} got that promotion {he/she}")
    french = "{name} : {il/elle} est promu !"
    assert len(french) <= len(text[line])
    assert _install(world, {line: french}) == 1
    female = world.fill(line, sex=0, size=1024)           # the game's sex flag: 0 takes the second word
    male = world.fill(line, sex=1, size=1024)
    assert male == b"Zo\xeb : il est promu !" and female == b"Zo\xeb : elle est promu !"


def test_a_translation_longer_than_its_room_shows_english(world):
    table = _by_id(world)
    caption = _caption()     # strncpy(.., 0x27): 38 letters
    exact = next(i for i in LIMITS["english_length"] if i != 36 and 3 <= len(table[i][2]) <= 30 and b"%" not in table[i][2]
                 and b"{" not in table[i][2])
    english = table[exact][2]
    assert _install(world, {caption: "x" * 38, exact: "Z" * (len(english) + 1)}) == 1
    assert world.get_string(caption) == b"x" * 38                              # exactly the room: used
    assert world.get_string(exact) == english                                  # one byte over its English: English
    st = world.status()
    assert st["used"] == 1 and st["refused"] == 1 and "too long for its space" in world.log()


def test_a_line_one_byte_over_the_field_shows_english(world):
    table = _by_id(world)
    caption = _caption()
    assert _install(world, {caption: "x" * 39, 113: RETRY}) == 1
    assert world.get_string(caption) == table[caption][2]
    assert world.status()["used"] == 1 and world.status()["refused"] == 1


@pytest.mark.parametrize("module, export, installed, want", [
    ("vf2unicode_b200.dll", 1, 1, 1),           # the Unicode DLL says its hooks are in: UTF-8
    ("vf2unicodefont_b200.dll", 1, 1, 1),
    ("vf2unicode_b200.dll", 0, 1, 0),           # it says they are not: Windows-1252 (its status block notwithstanding)
    ("vf2unicode_b200.dll", None, 1, 1),        # a DLL without the export: its status block's installed flag
    ("vf2unicode_b200.dll", None, 0, 0),
    (None, None, 0, 0),                         # no Unicode DLL loaded
])
def test_the_translations_dll_asks_unicode_text_active(world, module, export, installed, want):
    """B200Tr's unicode_text_active() in the DLL's own code: GetModuleHandleW of each Unicode DLL, then its
    B200Unicode_UnicodeTextActive() (stdcall, no arguments) or, without it, B200Unicode_Status."""
    import struct
    e = world.e
    handle, calls = 0x7300_0000, []
    fn = e.fake_code(b"\xC3")

    def active(em):
        calls.append(1)
        return export, 0
    e.seam_live(fn, active)
    status = e.alloc(0x40)
    e.write(status, struct.pack("<IIIII", 0x54584E55, 3, 1, 1, installed))      # 'UNXT', version, mode, resolved

    def get_module(em):
        if em.arg(0) == 0:
            return em.base, 4
        return (handle if em.wstr(em.arg(0)).lower() == module else 0), 4

    def get_proc(em):
        assert em.arg(0) == handle
        name = em.cstr(em.arg(1))
        if name in ("B200Unicode_UnicodeTextActive", "_B200Unicode_UnicodeTextActive@0"):
            return (fn if export is not None else 0), 8
        assert name == "B200Unicode_Status", name
        return status, 8
    e.imports.update({"GetModuleHandleW": get_module, "GetProcAddress": get_proc})
    assert e.call(e.dll_export("B200Tr_TestUnicodeActive")) == want
    assert len(calls) == (1 if export is not None else 0)


def test_the_room_of_an_accented_letter_counts_two_in_utf8(world):
    table = _by_id(world)
    caption = _caption()
    # the room counts UTF-8 bytes in either mode: 19 letters with accents are 38 bytes, 20 are 40 (past the field)
    assert _install(world, {caption: "é" * 20, 113: RETRY}, unicode=True) == 1
    assert world.get_string(caption) == table[caption][2]
    assert world.status()["textMode"] == 1 and world.status()["refused"] == 1
    assert world.get_string(113) == RETRY.encode("utf-8")


def test_nineteen_accented_letters_fit_in_either_mode(world):
    caption = _caption()
    assert _install(world, {caption: "é" * 19}, unicode=False) == 1
    assert world.get_string(caption) == b"\xe9" * 19                              # 19 bytes in the game, 38 as counted


def test_the_games_own_letters_when_the_unicode_hooks_are_not_installed(world):
    text = "R\u00e9essayer \u2014 \u20ac \u2713"
    assert _install(world, {113: text}, unicode=False) == 1
    assert world.get_string(113) == b"R\xe9essayer - EUR ?"                       # the sheets have no picture for the
    assert world.status()["textMode"] == 0                                         # dash or the euro; no mapping: "?"


def test_a_character_the_games_sheets_lack_is_never_written_as_a_byte_that_draws_an_exclamation_mark(world):
    """The game's letter sheets (Segoe 24 / 24 Bold / 32 Bold / 36 Bold) have no picture for the bytes 80h to A1h: the
    game draws entry 0, "!", for such a byte. Without the Unicode text DLL a French line is written with the plain
    characters those stand for; the guillemets (AB / BB), the accented letters and the middle dot are in the sheets."""
    text = "Oui\u00a0! C\u0153ur\u2026 \u00ab\u00a0bon\u00a0\u00bb l\u2019\u00e9t\u00e9 \u201cx\u201d 50\u202f% \u00bf\u00a1"
    assert _install(world, {113: text}, unicode=False) == 1
    got = world.get_string(113)
    assert got == b"Oui ! Coeur... \xab bon \xbb l'\xe9t\xe9 \"x\" 50 % \xbf!"
    assert not any(0x80 <= b <= 0xA1 for b in got)


def test_utf8_when_the_unicode_hooks_are_installed(world):
    text = "Réessayer — € ✓ ЖЯ"
    assert _install(world, {113: text}, unicode=True) == 1
    assert world.get_string(113) == text.encode("utf-8")
    assert world.status()["textMode"] == 1


def test_a_file_for_another_game_changes_nothing(world):
    before = world.entry_bytes("strncpy", 16), world.entry_bytes("sprintf", 16)
    assert _install(world, {113: RETRY}, game="Fish Tycoon") == 0
    assert world.status()["installed"] == 0 and world.status()["guarded"] == 0
    assert "another game" in world.log()
    assert (world.entry_bytes("strncpy", 16), world.entry_bytes("sprintf", 16)) == before
    assert not any(world.table_overrides())
    assert world.get_string(113) == b"Try Again"
    assert world.protect_calls == []                                           # no code page was touched


def test_a_file_with_nothing_usable_changes_nothing(world):
    assert _install(world, {113: RETRY + " {name}"}) == 0                      # a placeholder the English lacks
    assert "no translated line could be used" in world.log()
    assert not any(world.table_overrides()) and world.get_string(113) == b"Try Again"
    assert world.protect_calls == []


def test_a_bad_line_shows_english_and_the_others_work(world):
    table = _by_id(world)
    assert _install(world, {113: RETRY, 5: "pas de nom ici", 112: "Retour"}) == 1
    assert world.get_string(113) == RETRY.encode("cp1252")
    assert world.get_string(5) == table[5][2]
    st = world.status()
    assert st["used"] == 2 and st["refused"] == 1 and "placeholders" in world.log()


def test_the_games_decimal_point_is_never_translated(world):
    assert _install(world, {36: ",", 113: RETRY}) == 1
    assert world.get_string(36) == b"."
    assert "never translated" in world.log()


def test_a_changed_english_shows_english(world):
    import b200_translations_scenarios as T
    data = T.make_file(world, {113: RETRY}).replace(b"Try Again", b"Try Again!")
    assert world.install(data) == 0
    assert world.get_string(113) == b"Try Again"
    assert "does not match the key" in world.log()


def test_the_percent_rule_in_a_printf_format_line(world):
    table = _by_id(world)
    fmt = 20                                                                    # "You have been awarded %d coins!"
    assert table[fmt][2] == b"You have been awarded %d coins!" and fmt in LIMITS["format"]
    translation = "50 % : %d pièces"
    assert tf.check_translation(table[fmt][2].decode(), translation, "fr", is_format=True)[0] == []
    assert tf.runtime_text(translation, table[fmt][2].decode(), True) == "50 %% : %d pièces"
    assert _install(world, {fmt: translation}) == 1
    out = world.get_string_ptr(fmt)
    assert world.e.cstr(out).encode("latin-1") == "50 %% : %d pièces".encode("cp1252")
    assert world.sprintf(out, 7) == "50 % : 7 pièces".encode("cp1252")   # printf shows one percent sign


def test_the_percent_rule_in_a_line_that_is_no_format(world):
    table = _by_id(world)
    plain = 112
    assert plain not in LIMITS["format"] and b"%" not in table[plain][2]
    translation = "Retour 50 %"
    assert _install(world, {plain: translation}) == 1
    assert world.e.cstr(world.get_string_ptr(plain)) == translation               # handed on as written


def test_strncpy_ends_a_translated_line_with_its_nul_as_the_english_copy_does(world):
    table = _by_id(world)
    line = "Essayer à nouveau, encore"
    assert _install(world, {113: line}) == 1
    ptr = world.get_string_ptr(113)
    n = len(table[113][2]) + 2                          # the caller's count: more than the English (9), less than the line
    assert len(line) > n
    got = world.strncpy(ptr, n)
    assert got == line.encode("cp1252")[:n - 1] + b"\0"
    # a copy of the start of a line that is longer than the count, in English too (the template filler's), is as before
    got = world.strncpy(ptr, 4)
    assert got == line.encode("cp1252")[:4]
    # a line that fits is copied whole
    got = world.strncpy(ptr, 200, size=300)
    assert got.split(b"\0")[0] == line.encode("cp1252")


def test_a_pointer_that_is_not_a_translated_line_is_copied_as_it_is(world):
    assert _install(world, {113: RETRY}) == 1
    src = world.cstring(b"Not a translated line at all, however long it is")
    assert world.strncpy(src, 10) == b"Not a tran"
    assert world.strncpy(src, 200, size=300).split(b"\0")[0] == b"Not a translated line at all, however long it is"


def test_sprintf_with_a_translated_argument_is_cut_to_the_english_length(world):
    table = _by_id(world)
    assert len(table[6][2]) == 7                                                   # "Petting"
    assert _install(world, {6: "Cajoler"}) == 1                                    # seven letters: the same room
    fmt = world.cstring(b"[%s]")
    assert world.sprintf(fmt, world.get_string_ptr(6)) == b"[Cajoler]"
    assert world.sprintf(fmt, world.cstring(b"anything else")) == b"[anything else]"
    assert world.sprintf(world.cstring(b"%d items"), 5) == b"5 items"              # an ordinary call is untouched


def test_sprintf_with_a_translated_format_is_cut_to_the_english_result(world):
    table = _by_id(world)
    assert 113 not in LIMITS["english_length"] and str(113) not in LIMITS["strncpy_room"]
    line = "Essayer \u00e0 nouveau, encore"
    assert _install(world, {113: line}) == 1
    out = world.get_string_ptr(113)
    assert world.sprintf(out) == line.encode("cp1252")[:len(table[113][2])]        # the English gives 9 bytes
    assert world.sprintf(world.cstring(b"[%s]"), out) == b"[" + line.encode("cp1252")[:9] + b"]"


def test_the_order_of_the_writes_trampolines_first(world):
    assert _install(world, {113: RETRY}) == 1
    calls = world.protect_calls
    tramp = [c for c in calls if c[1] == 16]
    entries = [c for c in calls if c[1] == 5]
    assert len(tramp) == 2 and len(entries) == 4                               # (make writable, restore) x 2
    assert all(c[2] == 0x40 for c in tramp)
    assert max(c[3] for c in tramp) < min(c[3] for c in entries)               # every trampoline before any entry
    # the entries now start with a jmp to a guard in the DLL
    for name in ("strncpy", "sprintf"):
        b = world.entry_bytes(name, 5)
        assert b[0] == 0xE9, name
        target = (world.site(name) + 5 + int.from_bytes(b[1:5], "little", signed=True)) & 0xFFFFFFFF
        assert 0x30000000 <= target < 0x30200000, hex(target)


def test_the_patches_own_text_is_handed_to_the_companion_dlls(world):
    assert _install(world, {"patch/time.pause": "Mettre en pause", "patch/time.time_controls": "Gestion du temps",
                            113: RETRY}) == 1
    assert world.status()["patchLines"] == 2
    assert world.text_w("Pause") == "Mettre en pause"                       # a wide text, by its English
    assert world.text_w("Resume") == "Resume"                               # no translation: the English itself
    assert world.text_a("Time Controls", 24) == b"Gestion du temps"          # a narrow text, within its room
    assert world.text_a("Time Controls", 10) == b"Time Controls"             # too long for the room: English
    assert world.get_string(113) == RETRY.encode("cp1252")                   # the game's own lines are not disturbed


def test_a_patch_text_with_places_is_a_format_and_a_plain_percent_is_doubled(world):
    status = "%s. Speed: %s."
    assert _install(world, {"patch/time.s_speed_s": "%s. Vitesse : %s \u00e0 50 %."}) == 1
    got = world.text_w(status)
    assert got == "%s. Vitesse : %s \u00e0 50 %%."                           # FormatW writes "%%" as one percent sign
    assert tf.runtime_text("%s. Vitesse : %s \u00e0 50 %.", status, True) == got


def test_a_patch_text_that_changes_its_places_shows_english(world):
    assert _install(world, {"patch/time.s_speed_s": "%s. Vitesse."}) == 0           # one place short: refused
    assert "placeholders" in world.log()
    assert world.text_w("%s. Speed: %s.") == "%s. Speed: %s."


def test_a_patch_text_longer_than_its_room_shows_english(world):
    assert _install(world, {"patch/time.pause": "x" * 81, "patch/time.resume": "x" * 80}) == 1
    assert world.text_w("Pause") == "Pause"                                          # 81 bytes: refused, English
    assert world.status()["used"] == 2 and world.status()["refused"] == 0          # both read; the room is checked when handed out
    assert world.text_w("Resume") == "x" * 80


def test_the_patchers_own_window_lines_are_passed_over_by_the_game(world):
    """A translation holds the patcher's own windows' lines too (patch/window.*, src/vf2_window_text.py): the game never
    uses one, not even for a patch text with the same English, and never logs one as refused (one longer than the DLL
    takes and one with a {count: ...} choice the game knows nothing of). Ported from the Virtual Families 1 patcher's
    test of its vf1tr."""
    english = _by_id(world)[113][2].decode("cp1252")
    files = "{count} {count: one=file | other=files}"
    rows = [
        (tf.make_key("strings", "113", english), english, RETRY),
        (tf.make_key("patch", "window.test.same", "Pause"), "Pause", "Pas pour le jeu"),     # time.pause's English
        (tf.make_key("patch", "window.test.files", files), files, "{count} {count: one=fichier | other=fichiers}"),
        (tf.make_key("patch", "window.test.long", "Long"), "Long", "x" * 1500),
    ]
    f = tf.new_file("vf2", [tf.Entry(k, en) for k, en, _t in rows], "Français", "fr", "(TEST)")
    for row, (_k, _en, text) in zip(f.rows, rows):
        row.translation = text
    assert world.install(tf.to_bytes(f)) == 1
    st = world.status()
    assert st["used"] == 1 and st["refused"] == 0 and st["patchLines"] == 0, (st, world.log())
    assert world.get_string(113) == RETRY.encode("cp1252")
    assert world.text_w("Pause") == "Pause"                  # the patch text's English, not the window's line
    assert world.text_a("Pause", 80) == b"Pause"
    assert "show English" not in world.log(), world.log()


# ===================================================================== B209: every patch text is a record of its own
# The two records B209 added (src/vf2_patch_strings.json): the Behavior Patches caption the generated code used to
# copy itself, and Island Events' spoiled-food result that used to rewrite the stock line 2494.
import vf2_translation_strings as ts  # noqa: E402

CAPTION_KEY, SPOILED_KEY = "eString_VF2PrivateRomanticTime", "eEventThePowerFailureResultB2Patched"
CAPTION_ID, SPOILED_ID = (next((int(r["id"]) for r in ts.patch_data()["table"] if r["key"] == k), None)
                          for k in (CAPTION_KEY, SPOILED_KEY))
CAPTION_ENGLISH, SPOILED_ENGLISH = "Having private adult romantic time", "The food was not ok."
STOCK_2494 = b"Everyone gets an upset stomach. The food was not ok."
LABEL_OFFSET, LABEL_COUNT = 0x1BBA8, 0x27                  # CVillager's action caption; strncpy(label, .., 0x27)


def b209_exe() -> str:
    """An executable built from this branch or later with the B209 records: the biggest table among the matrix
    executables (VF2_B200_MATRIX_GLOB / VF2_B207_MATRIX_GLOB: the all-enabled variant has every line), else
    VF2_FINAL_EXE or VF2_UNICODE_EXE; skipped when none holds them (a B208 or earlier executable)."""
    if CAPTION_ID is None or SPOILED_ID is None:
        pytest.skip("src/vf2_patch_strings.json has no B209 records")
    paths = []
    for key in ("VF2_B200_MATRIX_GLOB", "VF2_B207_MATRIX_GLOB"):
        if os.environ.get(key):
            paths += sorted(glob.glob(os.environ[key]))
    for key in ("VF2_FINAL_EXE", "VF2_UNICODE_EXE"):
        if os.environ.get(key) and Path(os.environ[key]).is_file():
            paths.append(os.environ[key])
    best, best_n = None, -1
    for p in paths:
        try:
            table = ts.read_table(Path(p).read_bytes())
        except ts.StringsError:
            continue
        if CAPTION_ID in table and SPOILED_ID in table and len(table) > best_n:
            best, best_n = p, len(table)
    if best is None:
        pytest.skip("no executable with the B209 records (VF2_B200_MATRIX_GLOB / VF2_FINAL_EXE built from this branch)")
    return best


@pytest.fixture(scope="module")
def b209_world(test_dll):
    import b200_translations_scenarios as T
    core_exe()
    return lambda: T.World(b209_exe(), test_dll, core=CORE_EXE)


def _sentinel(english: str) -> str:
    """The English with every letter outside a {placeholder} or a %-conversion made z (Z): the same length and the
    same placeholders, so it fits every room and every check, and other words."""
    out, i, depth = [], 0, 0
    while i < len(english):
        c = english[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
        if depth == 0 and c == "%":
            # the length modifier too: "%ls" (Custom Events' wide-string places) is one conversion, not "%l" + "s"
            m = re.match(r"%[-+ 0#]*\d*(?:\.\d+)?(?:hh|ll|I64|I32|[hlLwI])?[A-Za-z%]", english[i:])
            if m:
                out.append(m.group(0))
                i += len(m.group(0))
                continue
        out.append(("Z" if c.isupper() else "z") if depth == 0 and c.isascii() and c.isalpha() else c)
        i += 1
    return "".join(out)


def test_the_sentinel_keeps_the_placeholders_and_changes_the_words():
    assert _sentinel("{name} sees their adorable pet.") == "{name} zzzz zzzzz zzzzzzzz zzz."
    assert _sentinel("%s. Speed: %s. 50%% off") == "%s. Zzzzz: %s. 50%% zzz"
    assert _sentinel("{name} got that promotion {he/she} was hoping for! ") == "{name} zzz zzzz zzzzzzzzz {he/she} zzz zzzzzz zzz! "
    assert len(_sentinel(CAPTION_ENGLISH)) == len(CAPTION_ENGLISH) and _sentinel(CAPTION_ENGLISH) != CAPTION_ENGLISH


def test_every_line_the_patches_add_translates_to_other_words_the_game_looks_up(b209_world):
    """Item 6 of the owner's B209 list: a patch's text is translated as itself, not copied from anywhere. Every line a
    patch adds or rewrites, and every text the companion DLLs show, is translated to a sentinel; the REAL DLL installs
    the file on the REAL all-enabled executable and the game's own GetString hands back the sentinel for every id (the
    DLLs' texts come back through B200Tr_TextW / TextA). Nothing is refused."""
    world = b209_world()
    exe_bytes = Path(b209_exe()).read_bytes()
    data = ts.patch_data()
    original_to = int(data["original_ids_to"])
    changed = {int(r["id"]) for r in data["changed"]}
    entries = ts.entries_for(exe_bytes)
    table = {int(tf.split_key(e.key)[1]): e for e in entries if e.key.startswith("strings/")}
    patch_ids = sorted(i for i in table if i > original_to or i in changed)
    # the patcher's own windows' lines (patch/window.*) are the patcher's, never the game's: left out here
    literals = [e for e in entries if e.key.startswith("patch/") and not ts.is_window_key(e.key)]
    assert CAPTION_ID in patch_ids and SPOILED_ID in patch_ids and len(patch_ids) >= 1400 and len(literals) >= 20
    chosen = [table[i] for i in patch_ids] + literals
    f = tf.new_file("vf2", chosen, "Français", "fr", "(TEST)")
    want = {}
    for row in f.rows:
        row.translation = want[row.key] = _sentinel(row.english)
    report = tf.validate(tf.parse_bytes(tf.to_bytes(f), "vf2"), chosen)
    assert not report.errors and report.translated == len(chosen)
    assert world.install(tf.to_bytes(f)) == 1
    st = world.status()
    assert st["refused"] == 0, world.log()
    assert st["used"] == len(chosen) and st["patchLines"] == len(literals), st
    same_words = 0
    for i in patch_ids:
        got = world.get_string(i)
        assert got == want[table[i].key].encode("cp1252"), (i, table[i].english, got)
        same_words += got == table[i].english.encode("cp1252")
    # only a line with no letter outside its placeholders reads the same
    assert same_words == sum(1 for i in patch_ids if _sentinel(table[i].english) == table[i].english) <= 5
    for e in literals:
        if e.wide:
            assert world.text_w(e.english) == want[e.key], e.key
        else:
            # a format's plain '%' is handed out as "%%" (the brokerage line of the game's own words ends with one)
            shown = tf.runtime_text(want[e.key], e.english, e.is_format)
            assert world.text_a(e.english, e.max_length) == shown.encode("cp1252"), e.key
    # the two B209 records, and the stock line Island Events used to rewrite keeps its stock words in this variant
    assert world.get_string(CAPTION_ID) == _sentinel(CAPTION_ENGLISH).encode()
    assert world.get_string(SPOILED_ID) == _sentinel(SPOILED_ENGLISH).encode()
    assert _by_id(world)[2494][2] == STOCK_2494


def _caption_site(world):
    """In the executable's code, the one place that hands GetString(CAPTION_ID) to strncpy(label, .., 0x27):
    VF2PrivateRomanticTimeLabel's tail. Returns (link VA of the `push 27h` before `push CAPTION_ID`, the register that
    holds the villager, the registers popped before `ret`)."""
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from capstone.x86 import X86_OP_IMM, X86_OP_MEM
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    md.detail = True
    name, t_va, code = next((s[0], s[1], s[2]) for s in world.exe.sections if s[0] == ".text")
    get_string, strncpy = world.sites["GET_STRING"], world.sites["STRNCPY"]
    found = []
    for m in re.finditer(re.escape(b"\x68" + struct.pack("<I", CAPTION_ID)), code):
        start = m.start() - 2                                  # the compiler pushes strncpy's count first: push 27h
        if code[start:m.start()] != b"\x6A" + bytes([LABEL_COUNT]):
            continue
        at = t_va + start
        ins = list(md.disasm(code[start:start + 96], at))
        calls = [i for i in ins if i.mnemonic == "call" and i.operands[0].type == X86_OP_IMM]
        targets = [i.operands[0].imm for i in calls]
        if get_string not in targets or strncpy not in targets:
            continue
        if not any(i.mnemonic == "push" and i.operands[0].type == X86_OP_IMM and i.operands[0].imm == LABEL_COUNT for i in ins):
            continue
        ret = next((k for k, i in enumerate(ins) if i.mnemonic == "ret"), None)
        if ret is None:
            continue
        tail = ins[:ret + 1]
        # the terminator: mov byte ptr [reg + 1BBCFh], 0 names the register that holds the villager
        term = [i for i in tail if i.mnemonic == "mov" and i.operands[0].type == X86_OP_MEM
                and i.operands[0].mem.disp == LABEL_OFFSET + LABEL_COUNT and i.operands[1].type == X86_OP_IMM
                and i.operands[1].imm == 0]
        if len(term) != 1:
            continue
        reg = term[0].reg_name(term[0].operands[0].mem.base)
        pops = [i.reg_name(i.operands[0].reg) for i in tail if i.mnemonic == "pop"]
        found.append((at, reg, pops))
    assert len(found) == 1, found
    return found[0]


def test_the_romantic_time_caption_is_a_table_line_the_label_code_reads(b209_world):
    """The REAL code of VF2PrivateRomanticTimeLabel (from `push CAPTION_ID` to its `ret`: GetString, strncpy into
    the villager's caption, the terminator) runs on a villager of the emulation with the REAL DLL's override in place:
    the caption holds the translation, NUL-terminated at 0x27; without a translation it holds the English. Before
    B209 that code copied the English itself and no translation could reach it."""
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESP
    from unicorn import x86_const
    from b200_time_emu import SENTINEL

    def run(world):
        e = world.e
        at, reg, pops = _caption_site(world)
        villager = e.alloc(0x1CC10, 0x7E)
        esp = e.sp_top
        esp -= 4
        e.w32(esp, villager)                               # the argument (cdecl: left for the caller)
        esp -= 4
        e.w32(esp, SENTINEL)                               # the return address: the harness's end marker
        for _ in pops:                                     # the registers the function saved on entry
            esp -= 4
            e.w32(esp, 0)
        regs = {UC_X86_REG_ESP: esp, UC_X86_REG_EAX: 0x1000, UC_X86_REG_ECX: 0x1000,
                getattr(x86_const, f"UC_X86_REG_{reg.upper()}"): villager}
        e.run_frame(world.live(at), regs, [])
        return e.read(villager + LABEL_OFFSET, LABEL_COUNT + 1)

    world = b209_world()
    assert gen_scan_room(world) == 38                      # the compiled code hands the line to strncpy(.., 0x27)
    label = run(world)                                     # no translation: the English, as the game always showed
    assert label == CAPTION_ENGLISH.encode().ljust(LABEL_COUNT + 1, b"\0")
    world = b209_world()
    french = "Moment intime entre adultes"
    assert _install(world, {CAPTION_ID: french}) == 1 and world.status()["refused"] == 0
    assert world.get_string(CAPTION_ID) == french.encode("cp1252")
    label = run(world)
    assert label == french.encode("cp1252").ljust(LABEL_COUNT + 1, b"\0")
    world = b209_world()
    assert _install(world, {CAPTION_ID: "é" * 19}) == 1          # 38 bytes as counted, 19 in the game: the whole room
    assert run(world) == (b"\xe9" * 19).ljust(LABEL_COUNT + 1, b"\0")
    world = b209_world()
    assert _install(world, {CAPTION_ID: "x" * 39, 113: RETRY}) == 1   # one byte over the field: refused, English
    assert world.status()["refused"] == 1 and run(world) == CAPTION_ENGLISH.encode().ljust(LABEL_COUNT + 1, b"\0")


def gen_scan_room(world) -> int:
    gen = pytest.importorskip("gen_b200_translations_sites")
    scan = gen.scan_limits(world.exe.data, Path(CORE_EXE).read_bytes())
    assert CAPTION_ID not in scan["english_length"] and CAPTION_ID not in scan["format"]
    return scan["strncpy_room"][CAPTION_ID]


def test_the_spoiled_food_result_is_the_patchers_own_record_and_the_stock_line_keeps_its_words(b209_world):
    """Island Events' Power Failure: VF2PowerFailureGetResultDescription answers the stock A (0x9BC) and B1 (0x9BD)
    ids and the patcher's own B2 record, never the stock 0x9BE, whose record keeps its stock words; a translation of
    either line installs on this executable."""
    world = b209_world()
    by_id = _by_id(world)
    assert by_id[SPOILED_ID][1] == SPOILED_KEY and by_id[SPOILED_ID][2] == SPOILED_ENGLISH.encode()
    assert by_id[2494][1] == "eEventThePowerFailureResultB2" and by_id[2494][2] == STOCK_2494
    if any(i > 2664 and k.startswith("eEvent") and k != SPOILED_KEY for i, k, _t, _va in world.records()):
        # an Island Events executable: the detour's code is there (the all-enabled variant the release run gives)
        code = next(s[2] for s in world.exe.sections if s[0] == ".text")
        # the id as an instruction's immediate (mov eax/edx, id; the compiler may pick cmov between two registers)
        sites = [m.start() for m in re.finditer(re.escape(struct.pack("<I", SPOILED_ID)), code)]
        near = [s for s in sites if struct.pack("<I", 0x9BC) in code[s - 128:s + 128]
                and struct.pack("<I", 0x9BD) in code[s - 128:s + 128]]
        assert len(near) == 1, sites
        assert struct.pack("<I", 0x9BE) not in code[near[0] - 128:near[0] + 128]
    assert _install(world, {2494: "Tout le monde a mal au ventre. La nourriture n'était pas bonne.",
                            SPOILED_ID: "La nourriture n'était pas bonne."}) == 1
    assert world.status()["refused"] == 0 and world.status()["used"] == 2
    assert world.get_string(SPOILED_ID) == "La nourriture n'était pas bonne.".encode("cp1252")
    assert world.get_string(2494).startswith(b"Tout le monde")


# ===================================================================== B209: the original game's own words
# Words the original game's code hands over itself (push / mov of the address of its English), not lines of the
# table: the title screen's Manage Games and the rest of GAME_WORDS (runtime/tools/gen_vf2_patch_strings.py). Each is
# a patch/game.* line; vf2tr_b200.dll points those instructions at the translation (install_game_words).
def _game_words() -> dict:
    gen = pytest.importorskip("gen_vf2_patch_strings")
    return gen.GAME_WORDS


def game_word_sites(exe) -> dict[str, list[int]]:
    """The DLL's search, in Python, on an executable file: {English: [link VA of each immediate]}. The English with
    its NUL outside the code (and outside uninitialised data), then every push imm32 / mov r32, imm32 of the code whose
    immediate is its address."""
    out = {}
    code = [s for s in exe.sections if s[3] & 0x20000000]
    data = [s for s in exe.sections if not s[3] & (0x20000000 | 0x80)]
    for english, _where, _room, _refs in _game_words().values():
        needle = english.encode("cp1252") + b"\0"
        found = []
        for _n, va, raw, _c, vsize in data:
            raw = raw[:vsize] if vsize else raw
            for m in re.finditer(re.escape(needle), raw):
                imm = struct.pack("<I", va + m.start())
                for _n2, cva, craw, _c2, cvs in code:
                    craw = craw[:cvs] if cvs else craw
                    for c in re.finditer(re.escape(imm), craw):
                        op = craw[c.start() - 1] if c.start() else -1
                        if op == 0x68 or 0xB8 <= op <= 0xBF:
                            found.append(cva + c.start())
        out[english] = found
    return out


def test_the_game_words_header_is_the_generators_table():
    gen = pytest.importorskip("gen_vf2_patch_strings")
    assert (SRC / "b200tr_game_words.h").read_text(encoding="utf-8") == gen.game_words_header()
    text = (SRC / "b200tr.c").read_text(encoding="utf-8-sig")
    assert '#include "b200tr_game_words.h"' in text
    install = text[text.index("static int install_from_text("):]
    install = install[:install.index("\n}\n")]
    # after the overrides, inside the install itself (the harness's TestInstall runs it too)
    assert install.index("->rec->override = by_id[k]->out;") < install.index("install_game_words();")
    names = {r["name"]: r for r in ts.patch_data()["literals"]}
    for name, (english, _where, room, refs) in gen.GAME_WORDS.items():
        assert names[name]["english"] == english and names[name]["max_length"] == room and 1 <= refs <= 8
        assert names[name]["is_format"] is (True if "%" in english else None)
    assert gen.GAME_WORDS["game.manage_games"][0] == "Manage Games"


def test_the_game_words_are_found_the_same_in_every_matrix_executable():
    """The DLL writes only when it finds a word's instructions exactly as many times as GAME_WORDS says: in every
    executable of the matrix (VF2_B200_MATRIX_GLOB) each is found that many times."""
    pytest.importorskip("pefile")
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    paths = sorted(glob.glob(pattern)) if pattern else []
    if not paths:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix executables")
    import gen_b200_translations_sites as G
    for p in paths:
        sites = game_word_sites(G.Exe(Path(p).read_bytes()))
        for english, _w, _room, refs in _game_words().values():
            assert len(sites[english]) == refs, (p, english, sites[english])


def _call_target(world, call_link):
    if world.exe.read(call_link, 1) != b"\xE8":
        return None
    return (call_link + 5 + struct.unpack("<i", world.exe.read(call_link + 1, 4))[0]) & 0xFFFFFFFF


def _run_to_consumer(world, imm_link):
    """The REAL game code from the instruction that hands a word over to the call that takes it (a button's SetText,
    a text box, Say, sprintf, a message box): the first call that finds the address among its stack arguments. A call
    on the way (operator new) returns a fresh block instead of running. Two register sets are tried (a level of 1 or
    more, and 0: the Adoption candidate's "Lvl 1" / "Lvl 2" pick). Returns (the address handed over, the call's link
    VA)."""
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from unicorn import UC_HOOK_CODE
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                                   UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    e = world.e
    imm = e.r32(world.live(imm_link))
    for zero in (False, True):
        frame = e.alloc(0x10000)
        e.setreg(UC_X86_REG_ESP, frame + 0x8000)
        e.setreg(UC_X86_REG_EBP, frame + 0xC000)
        for r in (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_ESI, UC_X86_REG_EDI):
            e.setreg(r, 0 if zero and r in (UC_X86_REG_ESI, UC_X86_REG_EBX) else e.alloc(0x8000) + 0x4000)
        got = {}

        def step(uc, address, size, user):
            ins = next(md.disasm(e.read(address, 16), address))
            if ins.mnemonic != "call":
                return
            esp = e.reg(UC_X86_REG_ESP)
            if imm in [e.r32(esp + 4 * k) for k in range(8)]:
                got["call"] = address - world.delta
                uc.emu_stop()
                return
            e.setreg(UC_X86_REG_EAX, e.alloc(0x400))
            e.setreg(UC_X86_REG_EIP, address + ins.size)
        h = e.uc.hook_add(UC_HOOK_CODE, step)
        try:
            e.uc.emu_start(world.live(imm_link - 1), 0, count=200)
        finally:
            e.uc.hook_del(h)
        if "call" in got:
            return imm, got["call"]
    raise AssertionError(f"no call took the word handed over at {imm_link:#x}")


def test_without_a_game_word_translated_the_code_hands_over_the_english(world):
    sites = game_word_sites(world.exe)
    for english, _w, _room, refs in _game_words().values():
        assert len(sites[english]) == refs, (english, sites[english])
    before = {a: world.e.read(world.live(a) - 1, 5) for v in sites.values() for a in v}
    assert _install(world, {113: RETRY}) == 1
    assert {a: world.e.read(world.live(a) - 1, 5) for a in before} == before          # not a byte changed
    for english, at in sites.items():
        for a in at:
            imm, _call = _run_to_consumer(world, a)
            assert world.e.read(imm, len(english) + 1) == english.encode("cp1252") + b"\0", english


def test_every_game_word_translated_reaches_the_code_that_shows_it(world):
    """The owner's B209 rule: with a translation chosen, every text a player sees shows it, each through a key of its
    own. Every one of the original game's own words (GAME_WORDS) translated to a sentinel: the REAL DLL installs it
    on the REAL executable; every instruction that handed the word over now hands the sentinel, the REAL game code
    from that instruction brings it to the call that shows it, and a format the game fills with sprintf fills."""
    words = _game_words()
    sites = game_word_sites(world.exe)
    want = {f"patch/{name}": _sentinel(english) for name, (english, _w, _r, _n) in words.items()}
    assert all(want[f"patch/{name}"] != words[name][0] for name in words)
    assert _install(world, {**want, 113: RETRY}) == 1
    st = world.status()
    assert st["refused"] == 0 and st["patchLines"] == len(words), world.log()
    filled = set()
    for name, (english, _where, _room, refs) in words.items():
        sentinel = want[f"patch/{name}"]
        assert len(sites[english]) == refs
        for a in sites[english]:
            op = world.e.read(world.live(a) - 1, 1)[0]
            assert op == 0x68 or 0xB8 <= op <= 0xBF                                  # the same instruction
            imm, call = _run_to_consumer(world, a)
            # a format's plain '%' is written "%%" (the brokerage line ends with one)
            shown = tf.runtime_text(sentinel, english, True if "%" in english else None)
            assert world.e.read(imm, len(shown) + 1) == shown.encode("cp1252") + b"\0", (english, hex(call))
            if _call_target(world, call) == world.sites["SPRINTF"]:
                # the game fills it (the career's name, a number) as it filled the English
                arg = world.cstring(b"Scientist") if "%s" in english else 7
                expect = sentinel.replace("%s", "Scientist").replace("%d", "7")
                assert world.sprintf(imm, arg) == expect.encode("cp1252"), english
                filled.add(english)
    # the title's version line, Adoption / Dating's two levels, Redeem Credit's coins and two brokerage lines
    assert filled == {e for (e, _w, _r, _n) in words.values() if "%" in e}, filled
    assert world.get_string(113) == RETRY.encode("cp1252")


def test_a_game_word_too_long_for_its_room_stays_english(world):
    sites = game_word_sites(world.exe)
    english = world.e.r32(world.live(sites["Manage Games"][0]))
    assert _install(world, {"patch/game.manage_games": "x" * 61, 113: RETRY}) == 1     # its room is 60 bytes
    st = world.status()
    assert st["refused"] == 1 and st["patchLines"] == 0 and "too long" in world.log(), world.log()
    assert world.e.r32(world.live(sites["Manage Games"][0])) == english
    assert world.get_string(113) == RETRY.encode("cp1252")


def test_the_title_screens_manage_games_shows_the_french(world):
    """The gap seen live on B209 with the (TEST) French file: the title screen's Manage Games stayed English."""
    sites = game_word_sites(world.exe)
    french = "Gérer les parties"
    assert _install(world, {"patch/game.manage_games": french, 113: RETRY}) == 1
    assert world.status()["refused"] == 0
    imm, call = _run_to_consumer(world, sites["Manage Games"][0])
    assert world.e.read(imm, len(french) + 1) == french.encode("cp1252") + b"\0"
    world2_text = world.text_a("Manage Games", 60)                       # the same line a DLL would be handed
    assert world2_text == french.encode("cp1252")


# ===================================================================== B209: sprintf into a frame buffer of known size
def test_the_sprintf_rooms_are_frame_buffers_of_the_scan():
    """gen_b200_translations_sites.scan_sprintf_rooms: each format of the table is pushed by the game's code and
    every one of its calls writes into a buffer of the caller's frame; the Details screen's level line has 256 bytes."""
    rooms = LIMITS["sprintf_room"]
    assert rooms["%s (%i)"] == 256 and all("%s" in k and v > 0 for k, v in rooms.items())
    assert '{ "%s (%i)", 256 },' in (SRC / "b200tr_limits.h").read_text()
    assert "%s" not in rooms                  # a call of the bare "%s" writes where the scan cannot tell


def _niveau_site(world):
    """The Details screen's level line (theVillagerScene::UpdateScene): `push eax` (the level's name), `lea eax,
    [ebp - 204h]`, `push "%s (%i)"`, `push eax`, `call sprintf`. Returns (link VA of the first push, of the call)."""
    found = []
    fmt = b"%s (%i)\0"
    for _n, va, raw, ch, _vs in world.exe.sections:
        if ch & 0x20000000:
            continue
        for m in re.finditer(re.escape(fmt), raw):
            imm = struct.pack("<I", va + m.start())
            for _n2, cva, craw, ch2, _v2 in world.exe.sections:
                if not ch2 & 0x20000000:
                    continue
                for c in re.finditer(re.escape(b"\x68" + imm), craw):
                    at = cva + c.start()
                    pre = world.exe.read(at - 7, 7)
                    if pre[0] == 0x50 and pre[1:3] == b"\x8D\x85" and world.exe.read(at + 5, 2) == b"\x50\xE8":
                        found.append((at - 7, at + 6))
    assert len(found) == 1, found
    return found[0]


def _run_niveau(world):
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_ESP
    start, call = _niveau_site(world)
    assert _call_target(world, call) == world.sites["SPRINTF"]
    e = world.e
    name = world.get_string_ptr(1896)
    frame = e.alloc(0x2000, 0x7E)
    ebp, esp = frame + 0x1800, frame + 0x200
    e.w32(esp, 1)                                             # the level, pushed before the name
    e.setreg(UC_X86_REG_ESP, esp)
    e.setreg(UC_X86_REG_EBP, ebp)
    e.setreg(UC_X86_REG_EAX, name)
    e.uc.emu_start(world.live(start), world.live(call + 5))
    return world._bytes(ebp - 0x204)


def test_the_details_screens_level_shows_the_whole_french_word(world):
    """Live on B209: the Details screen's Niveau row showed "Débutan (1)": the guard on sprintf cut the translated
    "Débutant " to the 7 bytes of "Novice ". The REAL code of the level line runs with the REAL DLL: its buffer
    holds 256 bytes (the scan proves it), so the whole word is written."""
    assert world.english(1896) == "Novice "
    assert _install(world, {1896: "Débutant ", 113: RETRY}) == 1 and world.status()["refused"] == 0
    assert _run_niveau(world) == "Débutant  (1)".encode("cp1252")     # the line ends with a space
    # a format the scan does not know still gives at most the English length
    out = world.get_string_ptr(1896)
    assert world.sprintf(world.cstring(b"[%s]"), out) == b"[" + "Débutant ".encode("cp1252")[:7] + b"]"


def test_the_details_screens_level_in_english_is_unchanged(world):
    assert _install(world, {113: RETRY}) == 1
    assert _run_niveau(world) == b"Novice  (1)"
