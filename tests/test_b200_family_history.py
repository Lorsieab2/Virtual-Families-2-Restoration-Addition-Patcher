"""Family History log for the B200 executable (companion DLL vf2history_b200.dll).

Layers (nothing here starts the game; there is no live test):

* always: the sites module, the DLL source, the generator and the exporter agree on the names, the folder,
  the ini and the loader; the DLL source holds no game address; the exporter's setting is Experimental;
* with the B200 core executable (VF2_B200_CORE_EXE): capstone + pefile prove every pin, the header is a
  fresh render, a damaged executable and wrong constants are refused, and every other executable given
  resolves (VF2_B200_MATRIX_GLOB, VF2_B201_CORE_EXE, VF2_KIDS_EXE, VF2_HISTORY_EXE);
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled DLL runs
  inside unicorn with the REAL game code reaching every hook from its live caller
  (tests/b200_history_scenarios.py), at the link address and relocated, with source mutations that each
  scenario must catch;
* with an executable built from this branch (VF2_HISTORY_EXE: it has the .vf2hist byte and the loader):
  the executable's own loader end to end, and the exporter's records driving it.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200history"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_history_sites as S  # noqa: E402
import gen_b200_history_sites as G  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
HISTORY_EXE = os.environ.get("VF2_HISTORY_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


def history_exe() -> str:
    if not HISTORY_EXE or not Path(HISTORY_EXE).is_file():
        pytest.skip("VF2_HISTORY_EXE is not set to an executable built from this branch (it has the .vf2hist loader)")
    return HISTORY_EXE


# ===================================================================== always
def test_header_is_the_sites_module():
    header = (SRC / "b200history_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char hpin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        assert bytes(int(x, 16) for x in m.group(1).split(", ")) == pin.bytes, pin.name
    for key in ("VILLAGER_STRIDE", "DIALOG_TITLE", "DIALOG_EVENT", "HISTORY_RECORDS_PER_FILE", "STATUS_MAGIC"):
        assert "#define HIST_%s 0x%Xu" % (key, getattr(S, key)) in header
    for key in S.CORE_ONLY_CONSTANTS:
        assert "HIST_%s " % key not in header, key


def _function(text: str, start: str) -> str:
    body = text[text.index(start):]
    return body[:body.index("\n}\n")]


def test_appearance_changed_waits_for_the_next_save():
    """The owner (#13): "Appearance changed" is written at the family's next save, as the Virtual Villagers patcher's
    (its Parentage Export holds the record until the save). Write holds it; the save writes the slot's held records
    before its Daily changes record; Start Over and a new family drop them with the slot's history. With the core
    executable, scenario_appearance_changed_is_written_at_the_next_save runs it in the real DLL."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    assert 'static const char kLooksKind[] = "Appearance changed";' in text
    write = _function(text, "static void Write(int slot, const char *kind")
    assert "SameText(kind, kLooksKind, sizeof(kLooksKind))" in write and "HoldUntilSave(slot, lines)" in write
    assert write.index("HoldUntilSave") < write.index("WriteNow(")
    save = _function(text, "static bool __fastcall SaveHook")
    assert save.index("ReleaseHeld(slot, true);") < save.index("DailySaved(slot);")
    assert "ReleaseHeld(slot, false);" in _function(text, "static void WipeSlot(int slot, bool readable = true)")
    release = _function(text, "static void ReleaseHeld(int slot, bool write)")
    assert "WriteNow(slot, kLooksKind, lines, false);" in release, "written at the save, never held again"
    scen = (Path(__file__).resolve().parent / "b200_history_scenarios.py").read_text(encoding="utf-8")
    assert "scenario_appearance_changed_is_written_at_the_next_save," in scen


def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200history.cpp").read_text()
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
    assert not found, f"literal addresses in the module source: {found}"


def test_the_daily_changes_left_out_is_said_in_the_install_log():
    """The Save slot holding other code, or no game clock found: no Daily changes record, the log installs without
    it, and vf2history.log beside the DLL says so (as every other install fallback; a no-op in the test build)."""
    cpp = (SRC / "b200history.cpp").read_text().replace("\r\n", "\n")
    assert ('    if (!chainSave && !StatsAfterSave)\n'
            '        Log("theGameState\'s Save slot holds other code of the executable\'s: no Daily changes record') in cpp
    assert ('    else if (chainSave && !DailyClockFind())\n'
            '        Log("CVillager::SetLeftHome\'s call of CGameTime::Seconds is not there: no Daily changes') in cpp
    assert 'const wchar_t *file = L"vf2history.log";' in cpp


def test_names_agree_everywhere():
    cpp = (SRC / "b200history.cpp").read_text()
    for needle in ('L"vf2history.ini"', 'L"FamilyHistory"', "B200History_Startup", 'L"vf2history.log"',
                   '"Virtual Families 2 Patcher\\\\Save "', '"\\\\Logs\\\\Family History\\\\Family History "',
                   '"[backfilled, no date] "', '"Family: "', '"Random Event"', '"Family Tree"'):
        assert needle in cpp, needle
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    for needle in ('FAMILY_HISTORY_FLAG_SECTION = ".vf2hist"', 'FAMILY_HISTORY_DLL_NAME = "vf2history_b200.dll"',
                   'FAMILY_HISTORY_INI_NAME = "vf2history.ini"', 'GetProcAddress(module, "B200History_Startup")',
                   "if (gVF2FamilyHistory == 1) VF2LoadFamilyHistoryDll();",
                   '#pragma section(".vf2hist", read, write)', "volatile unsigned char gVF2FamilyHistory = 0;",
                   '"__VF2_FAMILY_HISTORY_RELATIVE_PATH__"', "patch_family_history_manifest(manifest)"):
        assert needle in gen, needle
    # loaded after the Time Controls and Up to 28 Children DLLs, in the same wrapper
    assert gen.index("if (gVF2UpTo28Children == 1) VF2LoadUpTo28ChildrenDll();") < \
        gen.index("if (gVF2FamilyHistory == 1) VF2LoadFamilyHistoryDll();")
    assert gen.index("if (gVF2TimeControls == 1) VF2LoadTimeControlsDll();") < \
        gen.index("if (gVF2FamilyHistory == 1) VF2LoadFamilyHistoryDll();")
    assert gen.index("    patch_up_to_28_children_manifest(manifest)\n") < gen.index("    patch_family_history_manifest(manifest)\n")
    # the symbol's name, its declaration and the loader wrapper's test: no other generated code reads the byte
    assert gen.count("gVF2FamilyHistory") == 3 and gen.count("gVF2FamilyHistory ==") == 1
    assert S.DLL_NAME == "vf2history_b200.dll" and S.INI_KEY == "FamilyHistory" and S.INI_NAME == "vf2history.ini"
    assert S.PATCHER_FOLDER == "Virtual Families 2 Patcher Files" and S.LOGS_FOLDER == "Virtual Families 2 Patcher"


def test_the_generator_manifest_contract():
    sys.path.insert(0, str(ROOT / "work"))
    import patch_mobile_furniture_pack as P
    manifest = {"TimeControls": {}}
    P.patch_family_history_manifest(manifest)
    c = manifest["FamilyHistory"]
    assert c["runtime_flag"]["source_section"] == ".vf2hist" and c["runtime_flag"]["default"] == "00"
    assert c["runtime_flag"]["enabled"] == "01" and c["runtime_flag"]["size"] == 1
    assert c["companion_dll"] == S.DLL_NAME and c["companion_ini"] == S.INI_NAME
    assert c["category"] == "experimental" and c["default"] is False
    with pytest.raises(RuntimeError):
        P.patch_family_history_manifest({})


def test_exporter_setting():
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    rows = [s for s in X.SETTINGS if s["id"] == "family_history"]
    assert len(rows) == 1
    s = rows[0]
    # On by default and a normal Optional row (owner, 2026-10-26); Enable All and the final playtest profile tick it
    assert s["default"] is True and s["category"] == "optional" and s["label"] == "Family History log"
    assert "experimental" not in s["description"].lower()
    for needle in ("Virtual Families 1", "Virtual Villagers", "name, age, sex, head and body", "remarriage",
                   "same-sex", "divorce", "twins and triplets", "cause", "Random Event", "Email Event",
                   "Popup Event", "renames", "Start Over", "Evict Family",
                   "backfilled, no date", "Virtual Families 2 Patcher\\Save N\\Logs\\Family History",
                   "Virtual Families 2 Patcher Files"):
        assert needle.lower() in s["description"].lower(), needle
    assert X.RUNTIME_FLAG_SECTION_BY_SETTING["family_history"] == ".vf2hist"
    assert "family_history" in X.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert "family_history" in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert X.FAMILY_HISTORY_INI_TEXT == "[Patches]\r\nFamilyHistory=1\r\n"
    assert X.FAMILY_HISTORY_DLL_NAME == S.DLL_NAME and X.FAMILY_HISTORY_INI_NAME == S.INI_NAME


def test_a_build_without_the_loader_gets_no_records(tmp_path):
    """B203 and earlier have no FamilyHistory contract: the exporter emits nothing for the setting there."""
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    assert X.family_history_asset_patches(tmp_path / "b", None, {}) == []
    assert X.family_history_post_asset_patches([], output_exe_name="Out.exe", build_manifest_data={}) == []
    with pytest.raises(ValueError):
        X.family_history_asset_patches(tmp_path / "c", None, {"FamilyHistory": {
            "companion_dll": S.DLL_NAME, "companion_ini": S.INI_NAME}})
    with pytest.raises(ValueError):
        X.family_history_asset_patches(tmp_path / "d", None, {"FamilyHistory": {
            "companion_dll": "other.dll", "companion_ini": S.INI_NAME}})


def test_docs_describe_the_log():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    doc = (ROOT / "docs" / "FAMILY_HISTORY.md").read_text(encoding="utf-8")
    for text in (readme, doc):
        assert "Family History" in text and "vf2history_b200.dll" in text
        assert "Experimental" in text
    for needle in ("UNCONFIRMED", "remarri", "divorce", "Twin", "Triplet", "Email Event", "Popup Event",
                   "Random Event 1", "Family Renamed 1", "Choice: A", "Earlier spouse: Bob (died|divorced)",
                   ".vf2hist", "same-sex"):
        assert needle in doc, needle


def test_the_wipe_keeps_what_vvs_start_over_keeps_by_its_source():
    """Start Over and a new family's wipe (DeleteTree / WipeSlot) keep what the Virtual Villagers Fun Patcher's Start
    Over keeps (its native/shared/save_reset.c wipe_walk / wipe_file): a Backups folder at any depth, never entered,
    and every picture by VV's list (the Family Tree Maker's PICTURE_TYPES); a link is never followed; the Start Over
    record and a new family's first record say what went and stayed."""
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_family_tree as ft
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    body = text[text.index("static void DeleteTree("):text.index("static void WipeSlot(")]
    # kept at any depth, as VV's; the record names the slot folder's own as "the Backups folder", a deeper one as
    # "a Backups folder"
    assert ('        if (dir && SameNameIgnoringCase(name, "Backups")) {\n'
            "            if (len == Wiped.root) Wiped.backups = 1;   // the slot folder's own\n"
            "            else Wiped.deeper = 1;\n"
            "            continue;\n") in body
    assert "if (found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;" in body
    assert "if (!dir && IsPicture(name)) { ++Wiped.pictures; continue; }" in body
    picture = text[text.index("static bool IsPicture("):text.index("static void DeleteTree(")]
    assert tuple(re.findall(r'EndsWithNameIgnoringCase\(name, "([^"]+)"\)', picture)) == ft.PICTURE_TYPES
    start_over = text[text.index("static void __fastcall StartOverHook("):]
    start_over = start_over[:start_over.index("\n}\n")]
    assert start_over.index("WipeSlot(slot);") < start_over.index("WipedLines(t);") < start_over.index(
        'Write(slot, "Start Over", Body);')
    assert "cleared = !over && (Wiped.removed || Wiped.failed || Wiped.refused);" in text
    assert "if (cleared) WipedLines(t);" in text
    lines = text[text.index("static void WipedLines("):]
    lines = lines[:lines.index("\n}\n")]
    # the Kept line names the Backups folder only when one was there, the pictures (every kind: "picture(s)", not
    # "tree pictures") only when any were, and is left out when nothing was kept
    assert ("if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.numbers || Wiped.aside) {"
            in lines)
    assert "tree picture" not in lines
    assert lines.index('if (Wiped.backups) t.S("the Backups folder");') < lines.index(
        'else if (Wiped.deeper) t.S("a Backups folder");')
    assert 'if (Wiped.pictures) t.U(Wiped.pictures).S(Wiped.pictures == 1 ? " picture" : " pictures");' in lines


def _wipe_harness(build: Path) -> Path:
    """The real DeleteTree and WipedLines, compiled from b200history.cpp into a small harness (VF2_VCVARS32):
    `wipe_harness.exe <folder>` prints "<removed> <pictures> <failed> <backups>" and then the record's lines;
    `wipe_harness.exe <slot folder> <save folder>` runs WipeSlot's WipeFolder instead (the link check first) and
    prints "wiped" or "refused <the link>" before them."""
    vcvars = os.environ.get("VF2_VCVARS32")
    if os.name != "nt" or not vcvars or not Path(vcvars).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    build.mkdir(parents=True, exist_ok=True)
    (build / "wipe_harness.cpp").write_text(
        '#include "b200history.cpp"\n'
        "#include <stdio.h>\n"
        "int main(int argc, char **argv) {\n"
        "    if (argc != 2 && argc != 3) return 2;\n"
        "    char path[MAX_PATH + 64], lines[1024];\n"
        "    lstrcpynA(path, argv[1], MAX_PATH);\n"
        "    Zero(&Wiped, sizeof(Wiped));\n"
        "    if (argc == 3) {\n"
        "        bool wiped = WipeFolder(path, Length(path), Length(argv[2]), sizeof(path));\n"
        '        printf("%s%s%s\\n", wiped ? "wiped" : "refused", wiped ? "" : " ", wiped ? "" : WipeRefusedAt);\n'
        "    } else {\n"
        "        DeleteTree(path, Length(path), sizeof(path));\n"
        "    }\n"
        "    Text t;\n"
        "    t.Init(lines, sizeof(lines));\n"
        "    WipedLines(t);\n"
        '    printf("%u %u %u %u\\n%s", Wiped.removed, Wiped.pictures, Wiped.failed, Wiped.backups, lines);\n'
        "    return 0;\n"
        "}\n", encoding="ascii")
    include = RUNTIME / "native" / "b200unicode"
    (build / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{vcvars}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200HISTORY_TEST /I "{SRC}" /I "{include}" wipe_harness.cpp '
        "/Fewipe_harness.exe /link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / "build.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return build / "wipe_harness.exe"


REMOVED = "  Removed: {} (the logs, the statistics, the data, and the Family Tree page and report)"


def _lines(out: str) -> list:
    """The harness's lines (the record's CRLF lines through text-mode stdout read back as blank lines too)."""
    return [line for line in out.splitlines() if line]


def test_the_wipe_on_a_real_folder(tmp_path):
    """The real DeleteTree on a real folder: Backups and every picture stay, everything else goes, a file held open is
    counted as not removed, a junction is never followed, an emptied folder goes and one holding a picture stays; the
    record's lines say so."""
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 1"
    outside = tmp_path / "outside"
    stem = "Virtual Families 2 Family Tree - Save 1"
    kept = ["Backups/b.txt", "Backups/Replaced by copy 2026-12-01 - Save 1 - Old/Logs/x.txt",
            f"Family Tree/{stem}.png", f"Family Tree/{stem} - Page 2.PNG", "Data/Family Tree/My tree.jpg",
            "Data/Family Tree/Big tree.JPEG", "Data/Family Tree/Pictures/Pasted 2026-12-13 10-00-00-000000.png",
            "Data/Family Tree/Pictures/scan.bmp", "Data/Family Tree/Pictures/a.gif",
            "Data/Family Tree/Backups/deeper.txt"]
    gone = ["Logs/Family History/Family History 1.txt", f"Family Tree/{stem}.html", f"Family Tree/{stem}.txt",
            f"Data/Family Tree/{stem}.tree", "Data/Family Tree/Edits - Save 1.json",
            "Data/Last Names/Virtual Families 2 Last Names - Save 1.dat", "Statistics/Family Statistics.txt",
            "Data/Family Tree/Pictures/notes.png.txt"]
    held = "Data/Sex Changes/Sex Changes - Save 1.txt"
    for name in kept + gone + [held]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    outside.mkdir()
    (outside / "not mine.txt").write_bytes(b"outside")
    link = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(slot / "Linked"), str(outside)],
                          capture_output=True, text=True)
    assert link.returncode == 0, link.stdout + link.stderr
    with open(slot / held, "rb"):                          # held open: DeleteFile is refused (no FILE_SHARE_DELETE)
        r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["8 7 1 1",                 # removed, pictures kept, not removed, Backups there
                                     REMOVED.format("8 files"), "  Kept: the Backups folder and 7 pictures",
                                     "  Not removed: 1 file (in use by another program, Windows error 32)"], r.stdout
    for name in kept + [held]:
        assert (slot / name).read_bytes() == b"x", name
    for name in gone:
        assert not (slot / name).exists(), name
    assert (outside / "not mine.txt").read_bytes() == b"outside", "a junction is never followed"
    assert (slot / "Linked").exists(), "nor deleted"
    assert not (slot / "Logs").exists() and not (slot / "Statistics").exists() and not (slot / "Data/Last Names").exists()
    assert (slot / "Data/Family Tree/Pictures").is_dir()
    os.rmdir(slot / "Linked")


def _long(path: Path) -> str:
    """`path` in the long-path form, so the test reaches it past MAX_PATH whatever the machine's long-path setting."""
    return "\\\\?\\" + str(path)


def test_the_wipe_deletes_files_past_max_path(tmp_path):
    """A deep save folder: the slot folder's path is 203 characters (the longest SlotRoot takes), so most of the
    family's files are past MAX_PATH (260), and one is past the DLL's old path buffer (MAX_PATH + 64). Every one of them
    goes (the wipe walks by the "\\\\?\\" long-path form), none is left behind and called "in use"; the Backups folder,
    the pictures and the earlier family's Last Names file stay there too; a junction there is never followed; a file
    held open is said with the Windows error it was refused with."""
    harness = _wipe_harness(tmp_path / "build")         # skips first where Windows or the toolchain is missing
    import _winapi                                      # Windows only: after the skip
    short = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    pad = 203 - len(str(short)) - 1
    assert pad > 0, "the base folder is too deep for the test (use a short --basetemp)"
    slot = tmp_path / ("d" * pad) / "Virtual Families 2 Patcher" / "Save 3"
    assert len(str(slot)) == 203
    kept = ["Backups/b.txt", "Backups/" + "k" * 80 + ".txt",
            "Family Tree/Virtual Families 2 Family Tree - Save 3 - Page 2.png",
            "Data/Family Tree/Pictures/" + "p" * 120 + ".png", "Data/Backups/deeper.txt"]
    gone = ["Logs/Family History/Family History 1.txt",
            "Data/Last Names/Virtual Families 2 Last Names - Save 3.dat",
            "Data/Family Tree/Virtual Families 2 Family Tree - Save 3.tree",
            "Data/Family Tree/Edits - Save 3.json" + "e" * 40 + ".json",
            "Statistics/Family Statistics " + "s" * 60 + ".txt",
            "Data/Family Tree/Pictures/" + "n" * 150 + ".txt",            # past MAX_PATH + 64 as well
            "Data/Read only " + "r" * 60 + ".txt"]                        # read-only: deleted all the same
    held = "Data/Sex Changes/Sex Changes - Save 3 " + "h" * 60 + ".txt"
    for name in kept + gone + [held]:
        os.makedirs(_long((slot / name).parent), exist_ok=True)
        with open(_long(slot / name), "wb") as f:
            f.write(b"x")
    with open(_long(slot / EARLIER_LAST_NAMES), "wb") as f:
        f.write(b"earlier")
    assert sum(len(str(slot / name)) > 260 for name in gone) >= 5
    assert len(str(slot / gone[5])) > 260 + 64
    os.chmod(_long(slot / gone[6]), stat.S_IREAD)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "not mine.txt").write_bytes(b"outside")
    linked = slot / "Data" / ("Linked " + "j" * 60)
    _winapi.CreateJunction(str(outside), _long(linked))
    try:
        with open(_long(slot / held), "rb"):                # held open: DeleteFile is refused (no FILE_SHARE_DELETE)
            r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert _lines(r.stdout) == [
            f"{len(gone)} 2 1 1", REMOVED.format(f"{len(gone)} files"),
            "  Kept: the Backups folder, 2 pictures and the earlier family's Last Names file",
            "  Not removed: 1 file (in use by another program, Windows error 32)"], r.stdout
        for name in gone:
            assert not os.path.exists(_long(slot / name)), name
        for name in kept + [held]:
            with open(_long(slot / name), "rb") as f:
                assert f.read() == b"x", name
        with open(_long(slot / EARLIER_LAST_NAMES), "rb") as f:
            assert f.read() == b"earlier"
        assert not os.path.exists(_long(slot / "Logs")) and not os.path.exists(_long(slot / "Statistics"))
        assert sorted(os.listdir(_long(slot / "Data" / "Last Names"))) == [Path(EARLIER_LAST_NAMES).name]
        assert (outside / "not mine.txt").read_bytes() == b"outside", "a junction is never followed"
        assert os.path.isdir(_long(linked)), "nor deleted"
    finally:
        os.rmdir(_long(linked))
        if os.path.exists(_long(slot / gone[6])):
            os.chmod(_long(slot / gone[6]), stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.parametrize("there,kept", [
    ([], None),                                                             # nothing kept: no Kept line (as VV)
    (["Family Tree/Virtual Families 2 Family Tree - Save 1.png"], "1 picture"),     # no Backups folder
    (["Data/Family Tree/a.jpg", "Data/Family Tree/Pictures/b.GIF"], "2 pictures"),
    (["Backups/b.txt"], "the Backups folder"),
    (["Backups/b.txt", "Family Tree/one.bmp"], "the Backups folder and 1 picture"),
    (["Data/Backups/b.txt"], "a Backups folder"),                 # kept at any depth, as VV; not the slot folder's own
    (["Data/Backups/b.txt", "Family Tree/one.png"], "a Backups folder and 1 picture"),
    (["Backups/b.txt", "Data/Backups/b.txt"], "the Backups folder"),      # the slot folder's own wins
], ids=["nothing", "one picture", "two pictures", "Backups only", "Backups and a picture", "a deeper Backups",
        "a deeper Backups and a picture", "both Backups"])
def test_the_kept_line_names_only_what_was_there(tmp_path, there, kept):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 1"
    for name in ["Logs/Family History/Family History 1.txt"] + there:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout)[1:] == [REMOVED.format("1 file")] + ([f"  Kept: {kept}"] if kept else []), r.stdout
    assert all((slot / name).read_bytes() == b"x" for name in there)
    assert not (slot / "Logs").exists()


EARLIER_LAST_NAMES = "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family).dat"


def test_the_wipe_never_deletes_the_earlier_familys_last_names_by_its_source():
    """b200lastnames moves an earlier family's Last Names record aside, never deleted (SetAside: "... - Save <N>
    (earlier family).dat" beside the record): the wipe (Start Over, a new family) keeps it, matched by its folder and
    its whole name."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    names = (RUNTIME / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    # The record's path is DataPath(slot, "Last Names"), shared with the Number Names file since Number Duplicate
    # Names Automatically: "...\Data\Last Names\Virtual Families 2 Last Names - Save <N>.dat"
    assert "DataPath(slot, what, path, pcap)" in names                    # SidePaths: the record, its waiting file
    assert 'KeptPath(slot, "Last Names", path, sizeof(path), 0)' in names
    data_path = names[names.index("static bool DataPath("):names.index("static char LogLine[")]
    for piece in ('"\\\\Data\\\\"', "what", '"\\\\Virtual Families 2 "', '" - Save "', '".dat"'):
        assert f"at = Append(out, at, cap, {piece});" in data_path, piece
    assert 'SetAside(CurrentSlot(), "Last Names");' in names
    assert 'kAsideTail[] = " (earlier family).dat"' in names
    assert "Beside(path, kAsideTail, aside, acap)" in names
    body = text[text.index("static void DeleteTree("):text.index("static void WipeSlot(")]
    assert "if (!dir && EarlierLastNames(path, len, name)) { ++Wiped.earlier; continue; }" in body
    match = text[text.index("static bool EarlierLastNames("):text.index("static void DeleteTree(")]
    assert '"\\\\Data\\\\Last Names"' in match and '"Virtual Families 2 Last Names - Save "' in match
    assert '" (earlier family).dat"' in match


@pytest.mark.parametrize("there,kept", [
    ([], "the earlier family's Last Names file"),
    (["Backups/b.txt"], "the Backups folder and the earlier family's Last Names file"),
    (["Backups/b.txt", "Family Tree/one.png"], "the Backups folder, 1 picture and the earlier family's Last Names file"),
    (["Data/Family Tree/a.jpg", "Data/Family Tree/b.gif"], "2 pictures and the earlier family's Last Names file"),
], ids=["alone", "with Backups", "with Backups and a picture", "with two pictures"])
def test_start_over_keeps_the_earlier_familys_last_names_byte_for_byte(tmp_path, there, kept):
    """The real DeleteTree (Start Over's and a new family's WipeSlot) on a real slot folder: the family's logs, data
    and statistics go, b200lastnames' "(earlier family)" Last Names file stays byte for byte, and only it: the live
    record, a temporary or other name, and the same name in another folder all go. The record says it was kept."""
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    data = bytes(range(256)) + b"\r\nused Smith\r\nrule father\r\n"
    gone = ["Logs/Family History/Family History 1.txt", "Logs/Family History/Family History 2.txt",
            "Data/Last Names/Virtual Families 2 Last Names - Save 3.dat",
            "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family).dat.tmp",
            "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family) 02.dat",
            "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family) 2.dat.tmp",
            "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family) 1.dat",
            "Data/Last Names/Virtual Families 2 Last Names - Save 33 (earlier family).dat",
            "Data/Virtual Families 2 Last Names - Save 3 (earlier family).dat",
            "Data/Sex Changes/Virtual Families 2 Last Names - Save 3 (earlier family).dat",
            "Data/Last Names/Deeper/Virtual Families 2 Last Names - Save 3 (earlier family).dat",
            "Statistics/Family Statistics.txt"]
    for name in gone + there:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    (slot / EARLIER_LAST_NAMES).write_bytes(data)
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout)[1:] == [REMOVED.format(f"{len(gone)} files"), f"  Kept: {kept}"], r.stdout
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == data
    for name in gone:
        assert not (slot / name).exists(), name
    assert all((slot / name).read_bytes() == b"x" for name in there)
    assert not (slot / "Logs").exists() and not (slot / "Statistics").exists()
    assert sorted(p.name for p in (slot / "Data" / "Last Names").iterdir()) == [Path(EARLIER_LAST_NAMES).name]


def test_the_earlier_last_names_file_is_kept_whatever_its_case(tmp_path):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    kept = slot / "data" / "last names" / "VIRTUAL FAMILIES 2 LAST NAMES - SAVE 3 (EARLIER FAMILY).DAT"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"earlier")
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert kept.read_bytes() == b"earlier"


# The files the other DLLs set aside in the slot folder and never delete (looks_common.h RenameAside, family_stats.h
# FsMoveAside, the per-save DLLs' MoveAside / SetAside): a wipe keeps them too, by their exact names in their exact
# folders only. (The looks and statistics lists are the offline laptop's, laptop2/wipeslot-keeps-aside-files 374f6376.)
ASIDE_KEPT = [
    "Data/Original Looks/Original Looks - Save 2.other-1.dat",
    "Data/Original Looks/Original Looks - Save 2.other-999.dat",
    "Data/Gender Presentation/Gender Presentation - Save 2.other-3.dat",
    "Data/Head Look/Head Look - Save 2.other-12.dat",
    "data/original looks/ORIGINAL LOOKS - SAVE 2.OTHER-7.DAT",                     # any letter case
    "Statistics/Family Statistics.previous-family-123456789-0.dat",
    "Statistics/Family Statistics.previous-family-18446744073709551615-999.txt",
    "Statistics/Family Statistics.unreadable-42-1.dat",
    "STATISTICS/family statistics.PREVIOUS-FAMILY-5-2.TXT",
    "Data/Children/Virtual Families 22.ldw.unreadable-1.dat",                      # the per-save DLLs'
    "Data/Outfits/Virtual Families 22.ldw.unreadable-2.dat",
    "Data/Skin Tones/Virtual Families 222.ldw.unreadable-999.dat",
    "Data/Item Slots/Virtual Families 22.ldw.unreadable-10.dat",
    "Data/Furniture Layers/Virtual Families 22.ldw.unreadable-1.dat",
    "Data/Revive/Virtual Families 22.ldw.unreadable-1.dat",
    "DATA/REVIVE/virtual families 22.LDW.UNREADABLE-3.DAT",
]
ASIDE_GONE = [
    "Data/Original Looks/Original Looks - Save 2.dat",                             # the live files
    "Data/Gender Presentation/Gender Presentation - Save 2.dat",
    "Data/Head Look/Head Look - Save 2.dat",
    "Statistics/Family Statistics.dat",
    "Statistics/Family Statistics.txt",
    "Data/Children/Virtual Families 22.ldw.dat",
    "Data/Revive/Virtual Families 22.ldw.dat",
    "Data/Original Looks/Original Looks - Save 2.other-0.dat",                     # not a name RenameAside makes
    "Data/Original Looks/Original Looks - Save 2.other-1000.dat",
    "Data/Original Looks/Original Looks - Save 2.other-01.dat",
    "Data/Original Looks/Original Looks - Save 2.other-.dat",
    "Data/Original Looks/Original Looks - Save 6.other-1.dat",
    "Data/Original Looks/Original Looks - Save 2.other-1.txt",
    "Data/Original Looks/Gender Presentation - Save 2.other-1.dat",                # another kind's name
    "Data/Original Looks/x Original Looks - Save 2.other-1.dat",
    "Original Looks/Original Looks - Save 2.other-1.dat",                          # not its folder
    "Data/Original Looks/Deeper/Original Looks - Save 2.other-1.dat",
    "Data/Statistics/Family Statistics.previous-family-1-0.dat",
    "Statistics/Old/Family Statistics.previous-family-1-0.dat",
    "Statistics/Family Statistics.unreadable-1-0.txt",                             # only the .dat is unreadable
    "Statistics/Family Statistics.previous-family--0.dat",
    "Statistics/Family Statistics.previous-family-1-.dat",
    "Statistics/Family Statistics.previous-family-1-1000.dat",
    "Statistics/Family Statistics.previous-family-1-0.dat.bak",
    "Statistics/Family Statistics.previous-family-1x-0.dat",
    "Statistics/Other.previous-family-1-0.dat",
    "Statistics/Family Statistics.other-1.dat",
    "Data/Children/Virtual Families 22.ldw.unreadable-0.dat",                      # not a name MoveAside makes
    "Data/Children/Virtual Families 22.ldw.unreadable-01.dat",
    "Data/Children/Virtual Families 22.ldw.unreadable-1000.dat",
    "Data/Children/Virtual Families 22.ldw.unreadable-.dat",
    "Data/Children/Virtual Families 22.ldw.unreadable-1.dat.tmp",
    "Data/Children/Virtual Families 22.ldw.unreadable-1.txt",
    "Data/Children/Virtual Families 2.ldw.unreadable-1.dat",
    "Data/Children/Virtual Families 2x.ldw.unreadable-1.dat",
    "Data/Children/Other 22.ldw.unreadable-1.dat",
    "Data/Time Skip/Virtual Families 22.ldw.unreadable-1.dat",                     # no DLL sets one aside there
    "Data/Children/Deeper/Virtual Families 22.ldw.unreadable-1.dat",               # not its folder
    "Children/Virtual Families 22.ldw.unreadable-1.dat",
]


def test_the_wipe_keeps_the_files_other_patches_set_aside(tmp_path):
    """The looks files RenameAside set aside ("<Kind> - Save <N>.other-<k>.dat", k 1-999, in Data\\<Kind> for
    Original Looks, Gender Presentation and Head Look), the statistics FsMoveAside set aside ("Family Statistics.
    previous-family-<stamp>-<k>.dat/.txt", "Family Statistics.unreadable-<stamp>-<k>.dat", k 0-999, in Statistics)
    and a save's file a per-save DLL set aside ("Virtual Families 2<number>.ldw.unreadable-<k>.dat", k 1-999, in
    Data\\<Kind> for Children, Outfits, Skin Tones, Item Slots, Furniture Layers and Revive) stay, in any letter
    case; the live files and anything else go; the Kept line counts what stayed."""
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 2"
    for name in ASIDE_KEPT + ASIDE_GONE:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(name.encode())
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == [f"{len(ASIDE_GONE)} 0 0 0", REMOVED.format(f"{len(ASIDE_GONE)} files"),
                                f"  Kept: {len(ASIDE_KEPT)} set-aside files of other patches"], r.stdout
    assert all((slot / name).read_bytes() == name.encode() for name in ASIDE_KEPT)
    assert not [name for name in ASIDE_GONE if (slot / name).exists()]


@pytest.mark.parametrize("there,kept", [
    (["Data/Head Look/Head Look - Save 1.other-1.dat"], "1 set-aside file of another patch"),
    (["Data/Children/Virtual Families 21.ldw.unreadable-1.dat"], "1 set-aside file of another patch"),
    (["Backups/b.txt", "Family Tree/t.png", "Data/Last Names/Virtual Families 2 Last Names - Save 1 (earlier family).dat",
      "Data/Number Names/Virtual Families 2 Number Names - Save 1 (earlier family).dat",
      "Data/Gender Presentation/Gender Presentation - Save 1.other-2.dat",
      "Statistics/Family Statistics.previous-family-9-0.txt"],
     "the Backups folder, 1 picture, the earlier family's Last Names file, the set-aside Number Names file and "
     "2 set-aside files of other patches"),
    (["Backups/b.txt", "Data/Revive/Virtual Families 21.ldw.unreadable-1.dat"],
     "the Backups folder and 1 set-aside file of another patch"),
], ids=["looks only", "unreadable only", "everything", "backups and one"])
def test_the_kept_line_counts_the_set_aside_files(tmp_path, there, kept):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 1"
    for name in there + ["Logs/Family History/Family History 1.txt"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout)[1:] == [REMOVED.format("1 file"), "  Kept: " + kept], r.stdout
    assert all((slot / name).is_file() for name in there)


LIVE_LAST_NAMES ="Data/Last Names/Virtual Families 2 Last Names - Save 3.dat"


def _start_over_harness(build: Path) -> Path:
    """Start Over's file work, compiled from b200history.cpp into a small harness (VF2_VCVARS32), in StartOverHook's
    order: `start_over_harness.exe <slot folder> <slot>` sets the slot's Last Names record aside (SetAsideLastNames)
    and then wipes the folder (the real DeleteTree), and prints the record's lines (WipedLines, then SetAsideLines:
    what the set-aside could not do)."""
    vcvars = os.environ.get("VF2_VCVARS32")
    if os.name != "nt" or not vcvars or not Path(vcvars).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    build.mkdir(parents=True, exist_ok=True)
    (build / "start_over_harness.cpp").write_text(
        '#include "b200history.cpp"\n'
        "#include <stdio.h>\n"
        "int main(int argc, char **argv) {\n"
        "    if (argc != 3) return 2;\n"
        "    char path[MAX_PATH + 64], lines[1024];\n"
        "    lstrcpynA(path, argv[1], MAX_PATH);\n"
        "    SetAsideLastNames(path, argv[2][0] - '0', false);\n"
        "    Zero(&Wiped, sizeof(Wiped));\n"
        "    DeleteTree(path, Length(path), sizeof(path));\n"
        "    Text t;\n"
        "    t.Init(lines, sizeof(lines));\n"
        "    WipedLines(t);\n"
        "    SetAsideLines(t);\n"
        '    printf("%s", lines);\n'
        "    return 0;\n"
        "}\n", encoding="ascii")
    include = RUNTIME / "native" / "b200unicode"
    (build / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{vcvars}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200HISTORY_TEST /I "{SRC}" /I "{include}" start_over_harness.cpp '
        "/Festart_over_harness.exe /link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / "build.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return build / "start_over_harness.exe"


def test_start_over_sets_the_last_names_record_aside_before_the_wipe_by_its_source():
    """Start Over moves the family's Last Names record aside before the wipe, by b200lastnames' new-family rule
    (SetAside(slot, "Last Names"): the record moved to "... (earlier family).dat", or to the first free numbered
    "... (earlier family) <k>.dat" when one is there, never replacing anything (no MOVEFILE_REPLACE_EXISTING: the
    owner, 2026-12-17); no record, nothing moved), so the family that was started over is kept as an earlier family,
    as after a new family in a used slot."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    names = (RUNTIME / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    rule = names[names.index("static void SetAside(int slot, const char *what) {"):]
    rule = rule[:rule.index("\n}\n") if "\n}\n" in rule else rule.index("\r\n}\r\n")]
    assert "if (vf2_long_GetFileAttributes(path) == INVALID_FILE_ATTRIBUTES) return;" in rule
    assert ("if (AsideTarget(path, aside, to, sizeof(to)) && vf2_long_MoveFileEx(path, to, MOVEFILE_WRITE_THROUGH)) "
            "return;") in rule
    target = names[names.index("static bool AsideTarget("):names.index("static void MakeFolders(")]
    assert "if (Exists(aside) ? NumberedAside(path, out, cap) : Append(out, 0, cap, aside) + 1 < cap) return true;" \
        in target
    assert "REPLACE_EXISTING" not in rule and "REPLACE_EXISTING" not in target
    hook = text[text.index("static void __fastcall StartOverHook("):text.index("static bool __fastcall LoadHook(")]
    assert hook.index("SetAsideLastNamesOf(slot);") < hook.index("WipeSlot(slot);")
    mine = text[text.index("static void KeepLastNames("):text.index("static void __fastcall StartOverHook(")]
    # reached by the wipe's own long-path form (LongPath), so a record past MAX_PATH is never left for it to delete
    assert "unsigned n = LongPath(root, Length(root), path, room), error = 0;" in mine
    assert "GetFileAttributesA" not in mine and "MoveFileExA" not in mine
    assert "if (at == INVALID_FILE_ATTRIBUTES || (at & FILE_ATTRIBUTE_REPARSE_POINT)) return;" in mine
    # a record not set aside is kept by the wipe (LiveLastNamesKept), whatever stopped it but "not there", and said;
    # never through a link (as DeleteTree): Data and Data\Last Names are each looked at
    assert "if (!MoveFileExW(path, aside, MOVEFILE_WRITE_THROUGH)) {" in mine and "REPLACE_EXISTING" not in mine
    assert "for (unsigned k = 2; old != INVALID_FILE_ATTRIBUTES; ++k) {" in mine   # never over an earlier one
    assert "if (e != ERROR_FILE_NOT_FOUND) KeepLastNames(slot, e);" in mine
    assert "if (error) { KeepLastNames(slot, error); return; }" in mine
    assert "LiveLastNamesKept = slot;" in mine and "LastNamesNotSetAside = error" in mine
    assert 'if (!shorter && !WideAscii(path, room, n, "\\\\Data\\\\Last Names"))' in mine
    assert 'const unsigned folders[] = { r + 5, r + 16 };' in mine
    assert "if (at & FILE_ATTRIBUTE_REPARSE_POINT) return;" in mine
    assert 'shorter ? "\\\\Last Names" : "\\\\Virtual Families 2 Last Names - Save "' in mine
    assert '" (earlier family).dat"' in mine
    assert hook.index("WipedLines(t);") < hook.index("SetAsideLines(t);") < hook.index('Write(slot, "Start Over"')


def test_start_over_keeps_the_family_it_started_over_as_the_earlier_family(tmp_path):
    """Start Over in Save 3: the family's Last Names record is set aside byte for byte, to "(earlier family) 2.dat"
    since an older "(earlier family)" file is there (never replaced: the owner, 2026-12-17), its logs go, and the
    record's Kept: line names them. A second Start Over sets the next family's record aside as "(earlier family)
    3.dat"; every earlier family's file stays."""
    harness = _start_over_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    older = b"rule\tfather\r\nused\tAbbott\r\n"
    started_over = bytes(range(256)) + b"\r\nrule\tmother\r\nused\tBaker\r\n"
    logs = ["Logs/Family History/Family History 1.txt", "Logs/Family History/Family History 2.txt",
            "Statistics/Family Statistics.txt"]
    for name in logs:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    (slot / LIVE_LAST_NAMES).parent.mkdir(parents=True, exist_ok=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(older)
    (slot / LIVE_LAST_NAMES).write_bytes(started_over)
    r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    kept = "  Kept: the earlier families' Last Names files"
    second, third = (slot / EARLIER_LAST_NAMES.replace(").dat", f") {k}.dat") for k in (2, 3))
    assert _lines(r.stdout) == [REMOVED.format("3 files"), kept], r.stdout
    assert second.read_bytes() == started_over and (slot / EARLIER_LAST_NAMES).read_bytes() == older
    assert not (slot / LIVE_LAST_NAMES).exists()
    assert all(not (slot / name).exists() for name in logs)
    # the next family plays, and is started over too: its record goes to the next number
    next_family = b"rule\trandom\r\nused\tCarter\r\n"
    (slot / LIVE_LAST_NAMES).write_bytes(next_family)
    (slot / logs[0]).parent.mkdir(parents=True, exist_ok=True)
    (slot / logs[0]).write_bytes(b"x")
    r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == [REMOVED.format("1 file"), kept], r.stdout
    assert third.read_bytes() == next_family
    assert second.read_bytes() == started_over and (slot / EARLIER_LAST_NAMES).read_bytes() == older
    assert sorted(p.name for p in (slot / "Data" / "Last Names").iterdir()) == sorted(
        [Path(EARLIER_LAST_NAMES).name, second.name, third.name])


def test_start_over_with_no_earlier_file_sets_the_record_aside_as_the_earlier_one(tmp_path):
    """No "(earlier family)" file yet: the record becomes it, byte for byte."""
    harness = _start_over_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    (slot / LIVE_LAST_NAMES).parent.mkdir(parents=True)
    (slot / LIVE_LAST_NAMES).write_bytes(b"rule\tmother\r\n")
    r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == [REMOVED.format("0 files"), "  Kept: the earlier family's Last Names file"], r.stdout
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == b"rule\tmother\r\n"
    assert sorted(p.name for p in (slot / "Data" / "Last Names").iterdir()) == [Path(EARLIER_LAST_NAMES).name]


def test_start_over_with_no_last_names_record_keeps_the_earlier_one_as_it_is(tmp_path):
    """No record (Last Names off, or nothing written yet): nothing is moved, as a new family moves nothing; an older
    "(earlier family)" file stays byte for byte, and another slot's record is never touched."""
    harness = _start_over_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    (slot / EARLIER_LAST_NAMES).parent.mkdir(parents=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(b"older")
    other = tmp_path / "Virtual Families 2 Patcher" / "Save 4" / "Data" / "Last Names"
    other.mkdir(parents=True)
    (other / "Virtual Families 2 Last Names - Save 4.dat").write_bytes(b"save 4")
    r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == b"older"
    assert (other / "Virtual Families 2 Last Names - Save 4.dat").read_bytes() == b"save 4"
    assert not (other / "Virtual Families 2 Last Names - Save 4 (earlier family).dat").exists()
    assert _lines(r.stdout) == [REMOVED.format("0 files"), "  Kept: the earlier family's Last Names file"], r.stdout


def test_start_over_keeps_the_record_it_could_not_set_aside(tmp_path):
    """The record is held open by another program, so it cannot be moved: it is not set aside, so the wipe keeps it
    where it is, byte for byte, as it keeps the older "(earlier family)" one; the family's logs still go, and the
    Kept: line names both files."""
    harness = _start_over_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    older, started_over = b"rule\tfather\r\nused\tAbbott\r\n", b"rule\tmother\r\nused\tBaker\r\n"
    log = slot / "Logs/Family History/Family History 1.txt"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"x")
    (slot / EARLIER_LAST_NAMES).parent.mkdir(parents=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(older)
    (slot / LIVE_LAST_NAMES).write_bytes(started_over)
    with open(slot / LIVE_LAST_NAMES, "rb"):          # no FILE_SHARE_DELETE: it cannot be moved
        r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (slot / LIVE_LAST_NAMES).read_bytes() == started_over
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == older
    assert sorted(p.name for p in (slot / "Data" / "Last Names").iterdir()) == sorted(
        [Path(EARLIER_LAST_NAMES).name, Path(LIVE_LAST_NAMES).name])
    assert not log.exists()
    assert _lines(r.stdout) == [REMOVED.format("1 file"), "  Kept: the earlier families' Last Names files",
                                NOT_SET_ASIDE.format("in use by another program, Windows error 32")], r.stdout


NOT_SET_ASIDE = "  Last Names: the family's record could not be set aside ({}); it was kept where it is"


@pytest.mark.parametrize("how", ["moved", "beside a read-only earlier file", "record held open"])
def test_start_over_never_deletes_a_last_names_record_past_max_path(tmp_path, how):
    """A deep save folder: the slot folder's path is 203 characters (the longest SlotRoot takes), so the Last Names
    record's path is past MAX_PATH (260). Start Over's set-aside reaches it by the same "\\\\?\\" long-path form as the
    wipe: the record becomes the "(earlier family)" file byte for byte (or, with an older one there, read-only here,
    "(earlier family) 2.dat", the older one never replaced); or, when it cannot be moved (the record held open), it is
    kept where it is, byte for byte, and the record says why. Never deleted."""
    harness = _start_over_harness(tmp_path / "build")   # skips first where Windows or the toolchain is missing
    short = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    pad = 203 - len(str(short)) - 1
    assert pad > 0, "the base folder is too deep for the test (use a short --basetemp)"
    slot = tmp_path / ("d" * pad) / "Virtual Families 2 Patcher" / "Save 3"
    assert len(str(slot)) == 203
    live, earlier = _long(slot / LIVE_LAST_NAMES), _long(slot / EARLIER_LAST_NAMES)
    assert len(str(slot / LIVE_LAST_NAMES)) > 260 and len(str(slot / EARLIER_LAST_NAMES)) > 260
    older, started_over = b"rule\tfather\r\nused\tAbbott\r\n", bytes(range(256)) + b"\r\nused\tBaker\r\n"
    log = slot / "Logs/Family History/Family History 1.txt"
    os.makedirs(_long(log.parent))
    with open(_long(log), "wb") as f:
        f.write(b"x")
    os.makedirs(_long((slot / LIVE_LAST_NAMES).parent))
    for path, data in ((earlier, older), (live, started_over)):
        if how == "moved" and path == earlier:
            continue                                     # no earlier file yet: the record becomes it
        with open(path, "wb") as f:
            f.write(data)
    if how == "beside a read-only earlier file":
        os.chmod(earlier, stat.S_IREAD)
    held = open(live, "rb") if how == "record held open" else None   # no FILE_SHARE_DELETE: it cannot be moved
    try:
        r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
    finally:
        if held:
            held.close()
        if os.path.exists(earlier):
            os.chmod(earlier, stat.S_IREAD | stat.S_IWRITE)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not os.path.exists(_long(log))
    with open(earlier, "rb") as f:
        kept_earlier = f.read()
    if how == "moved":
        assert kept_earlier == started_over, "set aside byte for byte"
        assert not os.path.exists(live)
        assert _lines(r.stdout) == [REMOVED.format("1 file"), "  Kept: the earlier family's Last Names file"], r.stdout
        return
    if how == "beside a read-only earlier file":
        assert kept_earlier == older, "never replaced"
        with open(_long(slot / EARLIER_LAST_NAMES.replace(").dat", ") 2.dat")), "rb") as f:
            assert f.read() == started_over, "set aside byte for byte"
        assert not os.path.exists(live)
        assert _lines(r.stdout) == [REMOVED.format("1 file"), "  Kept: the earlier families' Last Names files"], r.stdout
        return
    with open(live, "rb") as f:
        assert f.read() == started_over, "kept where it is, never deleted"
    assert kept_earlier == older
    why = "in use by another program, Windows error 32"
    assert _lines(r.stdout) == [REMOVED.format("1 file"), "  Kept: the earlier families' Last Names files",
                                NOT_SET_ASIDE.format(why)], r.stdout


@pytest.mark.parametrize("linked", ["Data", "Data/Last Names"])
def test_start_over_never_sets_a_record_aside_through_a_junction(tmp_path, linked):
    """The wipe never follows a link or junction (DeleteTree), and neither does Start Over's set-aside: with Data or
    Data\\Last Names a junction, the records behind it are left as they are, and the wipe leaves them too."""
    harness = _start_over_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    outside = tmp_path / "outside"
    behind = outside / Path(LIVE_LAST_NAMES).relative_to(linked).parent
    behind.mkdir(parents=True)
    live, earlier = behind / Path(LIVE_LAST_NAMES).name, behind / Path(EARLIER_LAST_NAMES).name
    live.write_bytes(b"not mine")
    earlier.write_bytes(b"not mine either")
    (slot / linked).parent.mkdir(parents=True, exist_ok=True)
    link = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(slot / linked), str(outside)],
                          capture_output=True, text=True)
    assert link.returncode == 0, link.stdout + link.stderr
    try:
        r = subprocess.run([str(harness), str(slot), "3"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert live.read_bytes() == b"not mine" and earlier.read_bytes() == b"not mine either"
        assert (slot / linked).exists()
    finally:
        os.rmdir(slot / linked)


# ---- never wipe a slot through a link (the offline laptop's laptop2/wipeslot-refuses-junctions, 2f7fec0f)

def _junction(link: Path, target: Path) -> None:
    """A directory junction (mklink /J) at `link` naming `target`; skips the test where none can be made."""
    r = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("mklink /J is not available here: " + r.stdout + r.stderr)


def _tree(folder: Path) -> dict:
    """Every file under `folder` (never through a link) and its bytes, and every folder."""
    out = {}
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not (os.path.isjunction(os.path.join(here, d))
                                           or os.path.islink(os.path.join(here, d)))]
        out.update({os.path.relpath(os.path.join(here, d), folder): None for d in dirs})
        out.update({os.path.relpath(os.path.join(here, f), folder): Path(here, f).read_bytes() for f in files})
    return out


NOT_WIPED = ("  Not removed: everything (the slot's folder, or a folder above it, is a link to another place, a "
             "junction or a symbolic link, and nothing is ever deleted through a link)")
LINKED_AT = ["Virtual Families 2 Patcher/Save 3", "Virtual Families 2 Patcher"]
LINKED_IDS = ["the slot folder", "the folder above it"]


def _linked_slot(tmp_path: Path, link_at: str) -> tuple:
    """A save folder whose slot 3 folder (or the patcher folder above it) is a junction to `outside`, where another
    place's files are (a log, statistics, a Last Names record, a sentinel): (save folder, link, the slot's files)."""
    save, outside = tmp_path / "save", tmp_path / "outside"
    target = outside / "Save 3" if link_at == "Virtual Families 2 Patcher" else outside
    for name in ["Logs/Family History/Family History 1.txt", "Statistics/Family Statistics.txt", LIVE_LAST_NAMES,
                 "sentinel.txt"]:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(b"not mine " + name.encode())
    (save / link_at).parent.mkdir(parents=True, exist_ok=True)
    _junction(save / link_at, outside)
    return save, save / link_at, target


@pytest.mark.parametrize("link_at", LINKED_AT, ids=LINKED_IDS)
def test_the_wipe_never_goes_through_a_link_to_the_slot_folder(tmp_path, link_at):
    """DeleteTree skips every link inside, but WipeSlot gave it the slot folder as it was, so a slot folder that is a
    junction (or one above it) had the place it names wiped. Now WipeFolder refuses before anything is changed:
    nothing there is deleted, and the record says so."""
    harness = _wipe_harness(tmp_path / "build")
    save, link, target = _linked_slot(tmp_path, link_at)
    try:
        before = _tree(tmp_path / "outside")
        r = subprocess.run([str(harness), str(save / "Virtual Families 2 Patcher" / "Save 3"), str(save) + "\\"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        lines = _lines(r.stdout)
        assert lines[0] == f"refused {link}", r.stdout
        assert lines[1:] == ["0 0 0 0", REMOVED.format("0 files"), NOT_WIPED], r.stdout
        assert _tree(tmp_path / "outside") == before
    finally:
        os.rmdir(link)                    # the junction only, never what it names
    assert (target / "sentinel.txt").read_bytes() == b"not mine sentinel.txt"


@pytest.mark.parametrize("link_at", LINKED_AT, ids=LINKED_IDS)
@pytest.mark.parametrize("step", ["start-over", "new-family"])
def test_start_over_and_a_new_family_never_wipe_a_linked_slot(tmp_path, link_at, step):
    """The real StartOverHook and WipeForNewFamily over a slot folder that is a link (or under one): nothing is
    deleted or set aside there (the family's Last Names record stays where it is, no "(earlier family)" file is made),
    and Start Over's record, added to the log already there, says the history was not cleared and why."""
    harness = _new_family_harness(tmp_path / "build")
    save, link, target = _linked_slot(tmp_path, link_at)
    log = "Logs/Family History/Family History 1.txt"
    try:
        before = _tree(tmp_path / "outside")
        r = subprocess.run([str(harness), str(save), "3", step], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        after = _tree(tmp_path / "outside")
        logged = os.path.relpath(target / log, tmp_path / "outside")
        assert {k: v for k, v in after.items() if k != logged} == {k: v for k, v in before.items() if k != logged}
        assert not (target / EARLIER_LAST_NAMES).exists()
        text = (target / log).read_bytes()
        assert text.startswith(before[logged])
        if step == "new-family":
            assert _lines(r.stdout) == ["new"], r.stdout
            assert text == before[logged]
        else:
            said = text[len(before[logged]):].decode("utf-8")
            assert "] Start Over 1" in said
            assert "  The earlier family's history was not cleared." in said and NOT_WIPED in said, said
            assert "history was cleared." not in said
    finally:
        os.rmdir(link)
    assert (target / "sentinel.txt").read_bytes() == b"not mine sentinel.txt"


def test_a_save_folder_kept_elsewhere_through_a_link_is_still_wiped(tmp_path):
    """The save folder itself may be kept elsewhere through a link (the patchers' walks begin at it too): only the
    folders below it are asked about."""
    harness = _wipe_harness(tmp_path / "build")
    real = tmp_path / "real save"
    slot = real / "Virtual Families 2 Patcher" / "Save 3"
    for name in ["Logs/Family History/Family History 1.txt", EARLIER_LAST_NAMES]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    save = tmp_path / "save"
    _junction(save, real)
    try:
        r = subprocess.run([str(harness), str(save / "Virtual Families 2 Patcher" / "Save 3"), str(save) + "\\"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert _lines(r.stdout)[:2] == ["wiped", "1 0 0 0"], r.stdout
        assert not (slot / "Logs").exists()
        assert (slot / EARLIER_LAST_NAMES).read_bytes() == b"x"
    finally:
        os.rmdir(save)


def test_a_normal_slot_folder_is_still_wiped(tmp_path):
    harness = _wipe_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 2 Patcher" / "Save 3"
    for name in ["Logs/Family History/Family History 1.txt", "Backups/b.txt", "Family Tree/t.png"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    (slot / EARLIER_LAST_NAMES).parent.mkdir(parents=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(b"earlier")
    r = subprocess.run([str(harness), str(slot), str(save) + "\\"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["wiped", "1 1 0 1", REMOVED.format("1 file"),
                                "  Kept: the Backups folder, 1 picture and the earlier family's Last Names file"]
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == b"earlier"
    assert not (slot / "Logs").exists()


def test_the_wipe_asks_about_links_by_fps_rule_by_its_source():
    """WipeSlot wipes only through WipeFolder, and Start Over's set-aside asks first too; a link is a reparse point
    with the name-surrogate bit (FP's rule: a OneDrive placeholder is not one), asked by the wipe's own long-path form;
    DeleteTree's own skip stays."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    wipe = text[text.index("static void WipeSlot("):]
    wipe = wipe[:wipe.index("\n}\n")]
    assert "DeleteTree(" not in wipe
    # both slot folders are asked before either is wiped (the short layout's too): refused, nothing goes
    assert "if (!WipeRefused(shorter, shortLen, keep) && WipeFolder(path, len, keep, sizeof(path))) {" in wipe
    assert "WipeFolder(shorter, shortLen, keep, sizeof(shorter));" in wipe
    assert "keep = t.n - (unsigned)(sizeof(kSaves) - 1) - 1;" in text
    check = text[text.index("static bool IsLinkFolder("):text.index("static unsigned LinkOnTheWay(")]
    assert "if (!LongPath(path, n, WipePath, room)) return true;" in check
    assert "GetFileAttributesW(WipePath)" in check and "FindFirstFileW(WipePath, &found)" in check
    assert "(found.dwReserved0 & kNameSurrogate) != 0" in check and "kNameSurrogate = 0x20000000u" in text
    folder = text[text.index("static bool WipeRefused("):text.index("static void WipeSlot(")]
    assert folder.index("LinkOnTheWay(path, len, keep)") < folder.index("Log(") < folder.index(
        "if (WipeRefused(path, len, keep)) return false;") < folder.index("DeleteTree(")
    aside = text[text.index("static void SetAsideLastNamesOf("):]
    aside = aside[:aside.index("\n}\n")]
    assert aside.index("LinkOnTheWay(root, len, keep)") < aside.index("SetAsideLastNames(root, slot, false);")
    body = text[text.index("static void DeleteTree("):text.index("static void WipeSlot(")]
    assert "if (found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;" in body


def _new_family_harness(build: Path) -> Path:
    """Start Over and the next family's wipe, compiled from b200history.cpp into a small harness (VF2_VCVARS32), over
    a stand-in for the game's state (its save path, through the vtable's MakeGameStatePath, and its save slot):
    `new_family_harness.exe <save folder> <slot> start-over|new-family|both` runs the real StartOverHook (the set-aside,
    the wipe and the Start Over record in the slot's log), the new family's wipe (WipeForNewFamily, as OnGeneration
    calls it for a founder, printing "after Start Over" or "new"), or both in one session."""
    vcvars = os.environ.get("VF2_VCVARS32")
    if os.name != "nt" or not vcvars or not Path(vcvars).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    build.mkdir(parents=True, exist_ok=True)
    (build / "new_family_harness.cpp").write_text(
        '#include "b200history.cpp"\n'
        "#include <stdio.h>\n"
        "static unsigned char FakeState[0x100000];\n"
        'static_assert(HIST_GAME_STATE_SLOT + 4 <= sizeof(FakeState), "the save slot is in the stand-in");\n'
        'static_assert(HIST_GAME_STATE_NICKNAME + 64 <= sizeof(FakeState), "the nickname is in the stand-in");\n'
        "static void *FakeVtable[64];\n"
        "static unsigned char *FakeInstance;\n"
        "static char SavePath[MAX_PATH + 64];\n"
        "static const char *__fastcall FakeMakePath(void *, void *, int) { return SavePath; }\n"
        "static void __fastcall FakeStartOver(void *, void *) {}\n"
        "int main(int argc, char **argv) {\n"
        "    if (argc != 4) return 2;\n"
        "    int slot = argv[2][0] - '0';\n"
        "    lstrcpynA(SavePath, argv[1], MAX_PATH);\n"
        '    lstrcatA(SavePath, "\\\\save.dat");\n'
        "    *(void ***)FakeState = FakeVtable;\n"
        "    FakeVtable[HIST_LDW_PATH_VSLOT / 4] = (void *)&FakeMakePath;\n"
        "    *(int *)(FakeState + HIST_GAME_STATE_SLOT) = slot;\n"
        "    FakeInstance = FakeState;\n"
        "    Sites[HIST_SITE_GAME_STATE_INSTANCE] = (unsigned)&FakeInstance;\n"
        "    NextStartOver = (ThisVoidFn)(void *)&FakeStartOver;\n"
        "    bool start = lstrcmpA(argv[3], \"new-family\") != 0, adopt = lstrcmpA(argv[3], \"start-over\") != 0;\n"
        "    if (start) StartOverHook(FakeState, 0);\n"
        '    if (adopt) printf("%s\\n", WipeForNewFamily(slot) ? "after Start Over" : "new");\n'
        "    return 0;\n"
        "}\n", encoding="ascii")
    include = RUNTIME / "native" / "b200unicode"
    (build / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{vcvars}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200HISTORY_TEST /I "{SRC}" /I "{include}" new_family_harness.cpp '
        "/Fenew_family_harness.exe /link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / "build.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return build / "new_family_harness.exe"


@pytest.mark.parametrize("session,founder", [("both", b""), ("closed between", b""),
                                             ("closed between", b"used\tCarter\r\n")],
                         ids=["one session", "game closed in between", "Last Names on"])
def test_a_record_start_over_could_not_set_aside_outlives_the_new_familys_wipe(tmp_path, session, founder):
    """Start Over could not set the family's Last Names record aside (another program holds it open), so it kept it
    where it is; the next family's founder wipes the slot again (OnGeneration, WipeForNewFamily), and that
    wipe keeps the record too, byte for byte, whether the game stayed open (one session) or was closed in between
    (the Start Over is read from the slot's log), and with the Last Names DLL on (its own set-aside at the founder's
    StartFamilyTree call failed the same way and its founder's "used" line was added). The older file stays too."""
    harness = _new_family_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 2 Patcher" / "Save 3"
    older, started_over = b"rule\tfather\r\nused\tAbbott\r\n", b"rule\tmother\r\nused\tBaker\r\n"
    (slot / EARLIER_LAST_NAMES).parent.mkdir(parents=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(older)
    (slot / LIVE_LAST_NAMES).write_bytes(started_over)
    log = slot / "Logs/Family History/Family History 1.txt"
    held = open(slot / LIVE_LAST_NAMES, "rb")              # no FILE_SHARE_DELETE: it cannot be moved
    try:
        if session == "both":
            r = subprocess.run([str(harness), str(save), "3", "both"], capture_output=True, text=True)
        else:
            r = subprocess.run([str(harness), str(save), "3", "start-over"], capture_output=True, text=True)
            assert r.returncode == 0, r.stdout + r.stderr
            assert "] Start Over 1" in log.read_text(encoding="utf-8")
            assert (slot / LIVE_LAST_NAMES).read_bytes() == started_over
            with open(slot / LIVE_LAST_NAMES, "ab") as f:
                f.write(founder)
            r = subprocess.run([str(harness), str(save), "3", "new-family"], capture_output=True, text=True)
    finally:
        held.close()
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["after Start Over"], r.stdout
    assert (slot / LIVE_LAST_NAMES).read_bytes() == started_over + founder
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == older
    assert not log.exists()


WAITING = "Data/Last Names/Virtual Families 2 Last Names - Save 3 (waiting to be set aside).dat"
EARLIER_2 = "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family) 2.dat"
EARLIER_12 = "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family) 12.dat"


@pytest.mark.parametrize("step", ["start-over", "new-family"])
def test_a_record_the_last_names_dll_could_not_set_aside_outlives_every_wipe(tmp_path, step):
    """The Last Names DLL could not set the earlier family's record aside (b200lastnames.cpp Waiting): the new
    family's lines wait in "... (waiting to be set aside).dat" beside it, and the lines of a family that began while
    it waited are in a numbered "(earlier family) <k>.dat" file. Start Over's wipe and a new family's (here a new game
    in a used slot, no Start Over before it) keep the record, the waiting file and every numbered file byte for byte,
    so the record is set aside once it can be and nothing is ever lost. Other files of the folder still go."""
    harness = _new_family_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 2 Patcher" / "Save 3"
    earlier, waiting = b"VF2 LAST NAMES v1\nrule\tmother\nused\tBaker\n", b"VF2 LAST NAMES v1\nused\tCole\n"
    between = b"VF2 LAST NAMES v1\nused\tDunn\n"
    (slot / LIVE_LAST_NAMES).parent.mkdir(parents=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(b"older")
    (slot / LIVE_LAST_NAMES).write_bytes(earlier)
    (slot / WAITING).write_bytes(waiting)
    (slot / EARLIER_2).write_bytes(between)
    (slot / EARLIER_12).write_bytes(b"twelfth")
    other = ("Virtual Families 2 Last Names - Save 3 (waiting to be set aside).dat.tmp",
             "Virtual Families 2 Last Names - Save 3 (earlier family) x.dat",
             "Virtual Families 2 Last Names - Save 3 (earlier family) .dat",
             "Virtual Families 2 Last Names - Save 3 (waiting to be set aside).txt")
    for name in other:
        (slot / "Data/Last Names" / name).write_bytes(b"not kept")
    held = open(slot / LIVE_LAST_NAMES, "rb")              # no FILE_SHARE_DELETE: Start Over cannot move it either
    log = slot / "Logs/Family History/Family History 1.txt"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"Family: (no name) (Save 3)\r\n[2026-12-01 10:00:00] Generation 1\r\n  Name: Ann\r\n")
    try:
        r = subprocess.run([str(harness), str(save), "3", step], capture_output=True, text=True)
    finally:
        held.close()
    assert r.returncode == 0, r.stdout + r.stderr
    assert (slot / LIVE_LAST_NAMES).read_bytes() == earlier
    assert (slot / WAITING).read_bytes() == waiting
    assert (slot / EARLIER_2).read_bytes() == between and (slot / EARLIER_12).read_bytes() == b"twelfth"
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == b"older"
    assert not [name for name in other if (slot / "Data/Last Names" / name).exists()]
    if step == "new-family":
        assert _lines(r.stdout) == ["new"], r.stdout
        assert not log.exists()
    else:
        assert "] Start Over 1" in log.read_text(encoding="utf-8")


NUMBERS = "Data/Number Names/Virtual Families 2 Number Names - Save 3"
NUMBERS_WAITING = NUMBERS + " (waiting to be set aside).dat"
NUMBERS_EARLIER = NUMBERS + " (earlier family).dat"
NUMBERS_EARLIER_2 = NUMBERS + " (earlier family) 2.dat"
NUMBERS_EARLIER_12 = NUMBERS + " (earlier family) 12.dat"


@pytest.mark.parametrize("step", ["start-over", "new-family", "both"])
def test_the_set_aside_number_names_files_outlive_every_wipe(tmp_path, step):
    """Codex on #777: with Last Names and Family History both on, a new family while the earlier family's Number Names
    file is blocked (its "(earlier family)" file read-only) has the Last Names DLL move the waiting numbers of the
    family before into a numbered "(earlier family) <k>.dat" file and start a fresh waiting file (b200lastnames.cpp
    SetAside, "Number Names"); the new family's wipe that follows (OnGeneration, WipeForNewFamily, DeleteTree) must
    keep them, byte for byte, and the plain "(earlier family).dat" (the earlier family's numbers, set aside first), as
    it keeps the Last Names ones (KeptNumberNames), whatever their case. Only those
    names in that folder: a temporary or other name, another save's number and the same name in another folder go."""
    harness = _new_family_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 2 Patcher" / "Save 3"
    kept = {NUMBERS_EARLIER: b"VF2 NUMBER NAMES v1\ngiven\tCid\t2\n",
            NUMBERS_WAITING: b"VF2 NUMBER NAMES v1\n",
            NUMBERS_EARLIER_2: b"VF2 NUMBER NAMES v1\ngiven\tAnn\t2\n",
            NUMBERS_EARLIER_12: b"VF2 NUMBER NAMES v1\ngiven\tBob\t3\n",
            "data/number names/VIRTUAL FAMILIES 2 NUMBER NAMES - SAVE 3 (EARLIER FAMILY) 3.DAT": b"case"}
    other = [NUMBERS + " (waiting to be set aside).dat.tmp", NUMBERS + " (earlier family) 02.dat",
             NUMBERS + " (earlier family) 1.dat", NUMBERS + " (earlier family) x.dat",
             NUMBERS + " (earlier family) 2.dat.tmp", NUMBERS + " (earlier family).dat.tmp",
             "Data/Last Names/Virtual Families 2 Number Names - Save 3 (earlier family).dat",
             "Data/Number Names/Virtual Families 2 Number Names - Save 33 (waiting to be set aside).dat",
             "Data/Number Names/Virtual Families 2 Last Names - Save 3 (waiting to be set aside).dat",
             "Data/Virtual Families 2 Number Names - Save 3 (waiting to be set aside).dat",
             "Data/Last Names/Virtual Families 2 Number Names - Save 3 (earlier family) 2.dat",
             "Data/Number Names/Deeper/Virtual Families 2 Number Names - Save 3 (earlier family) 2.dat",
             "Statistics/Family Statistics.txt"]
    for name in list(kept) + other:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
    for name, data in kept.items():
        (slot / name).write_bytes(data)
    for name in other:
        (slot / name).write_bytes(b"not kept")
    log = slot / "Logs/Family History/Family History 1.txt"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"Family: (no name) (Save 3)\r\n[2026-12-01 10:00:00] Generation 1\r\n  Name: Ann\r\n")
    r = subprocess.run([str(harness), str(save), "3", step], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    for name, data in kept.items():
        assert (slot / name).read_bytes() == data, name
    assert [name for name in other if (slot / name).exists()] == []


def test_the_kept_line_names_the_set_aside_number_names_files(tmp_path):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    for name, kept in ((["Backups/b.txt", NUMBERS_WAITING], "the Backups folder and the set-aside Number Names file"),
                       ([NUMBERS_WAITING, NUMBERS_EARLIER_2, EARLIER_LAST_NAMES],
                        "the earlier family's Last Names file and the set-aside Number Names files"),
                       (["Backups/b.txt", "one.png", EARLIER_LAST_NAMES, NUMBERS_EARLIER_12],
                        "the Backups folder, 1 picture, the earlier family's Last Names file and the set-aside Number "
                        "Names file"),
                       ([NUMBERS_EARLIER], "the set-aside Number Names file"),
                       ([NUMBERS_EARLIER, NUMBERS_EARLIER_2, NUMBERS_WAITING], "the set-aside Number Names files")):
        if slot.exists():
            shutil.rmtree(slot)
        for each in ["Logs/Family History/Family History 1.txt"] + name:
            (slot / each).parent.mkdir(parents=True, exist_ok=True)
            (slot / each).write_bytes(b"x")
        r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert _lines(r.stdout)[1:] == [REMOVED.format("1 file"), f"  Kept: {kept}"], r.stdout
        assert all((slot / each).read_bytes() == b"x" for each in name)


def test_the_wipe_keeps_the_set_aside_number_names_files_by_its_source():
    """The Number Names files the wipe keeps are where the Last Names DLL sets them aside: DataPath(slot, "Number
    Names") is "<slot folder>\\Data\\Number Names\\Virtual Families 2 Number Names - Save <N>.dat", its waiting file
    the earlier family's "(earlier family).dat" and the numbered "(earlier family) <k>.dat" files beside it."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    names = (RUNTIME / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    assert 'SetAside(CurrentSlot(), "Number Names");' in names
    assert 'kWaitingTail[] = " (waiting to be set aside).dat"' in names
    assert 'unsigned t = Append(tail, 0, sizeof(tail), " (earlier family) ");' in names
    body = text[text.index("static void DeleteTree("):text.index("static void WipeSlot(")]
    assert "if (!dir && KeptNumberNames(path, len, name)) { ++Wiped.numbers; continue; }" in body
    match = text[text.index("static bool KeptNumberNames("):text.index("static void DeleteTree(")]
    assert '"\\\\Data\\\\Number Names"' in match and '"Virtual Families 2 Number Names - Save "' in match
    assert '" (earlier family).dat"' in match


def test_a_waiting_file_past_max_path_still_keeps_the_record_at_a_new_familys_wipe(tmp_path):
    """A deep save folder: the slot folder's path is 203 characters (the longest SlotRoot takes), so the waiting file's
    path is past MAX_PATH (260). The new family's wipe looks for it by the wipe's own long-path form (LastNamesWaiting,
    LongPath), finds it, and keeps the earlier family's record, the waiting file and the numbered file byte for byte."""
    harness = _new_family_harness(tmp_path / "build")   # skips first where Windows or the toolchain is missing
    short = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    pad = 203 - len(str(short)) - 1
    assert pad > 0, "the base folder is too deep for the test (use a short --basetemp)"
    save = tmp_path / ("d" * pad)
    slot = save / "Virtual Families 2 Patcher" / "Save 3"
    assert len(str(slot)) == 203 and len(str(slot / WAITING)) > 260
    earlier, waiting = b"VF2 LAST NAMES v1\nrule\tmother\nused\tBaker\n", b"VF2 LAST NAMES v1\nused\tCole\n"
    files = {LIVE_LAST_NAMES: earlier, WAITING: waiting, EARLIER_2: b"between", EARLIER_LAST_NAMES: b"older"}
    os.makedirs(_long((slot / LIVE_LAST_NAMES).parent))
    for name, data in files.items():
        with open(_long(slot / name), "wb") as f:
            f.write(data)
    gone = slot / "Statistics" / "Family Statistics.txt"
    os.makedirs(_long(gone.parent))
    with open(_long(gone), "wb") as f:
        f.write(b"x")
    r = subprocess.run([str(harness), str(save), "3", "new-family"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["new"], r.stdout
    for name, data in files.items():
        with open(_long(slot / name), "rb") as f:
            assert f.read() == data, name
    assert not os.path.exists(_long(gone)), "the wipe still ran"


def test_the_waiting_file_is_looked_for_by_the_long_path_form_by_its_source():
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    waits = text[text.index("static bool LastNamesWaiting("):text.index("static bool WipeForNewFamily(")]
    assert "unsigned n = LongPath(root, len, path, room);" in waits
    assert "DWORD at = AttributesW(path, error);" in waits and "Exists(" not in waits
    assert "if (error != 0 || at != INVALID_FILE_ATTRIBUTES) return true;" in waits


SHORT_KEPT = ["Children.dat", "Children 23.dat", "Outfits.unreadable-1.dat", "Names.txt", "Time Skip.dat",
              "Last Names (earlier family).dat", "Last Names (earlier family) 2.dat",
              "Last Names (waiting).dat", "Number Names (earlier family).dat",
              "NUMBER NAMES (EARLIER FAMILY) 3.DAT", "Original Looks.other-1.dat", "Gender.other-12.dat",
              "Statistics.previous-123-0.dat", "Statistics.previous-123-0.txt", "Statistics.unreadable-42-1.dat",
              "Backups/b.txt", "Family Tree/Tree.png", "Pictures/a.gif"]
SHORT_GONE = ["Logs/Roster.txt", "Logs/Reconciliation.txt", "Statistics.dat", "Statistics.txt", "Daily Changes.dat",
              "Original Looks.dat", "Gender.dat", "Head Look.dat", "Custom Likes.dat", "Sex Changes.txt",
              "Number Names.dat", "Log Decisions.json", "Family Tree.tree", "Tree Edits.json", "Family Tree/Tree.html",
              "Last Names (earlier family) 02.dat", "Last Names (earlier family).dat.tmp", "Original Looks.other-0.dat",
              "Statistics.previous-1x-0.dat", "Logs/Children.dat", "Exports/Last Names (earlier family).dat"]


@pytest.mark.parametrize("waiting", [False, True], ids=["record set aside before", "record still waiting"])
def test_a_new_familys_wipe_with_the_short_names(tmp_path, waiting):
    """The slot's folder under the short names ("Patcher\\Save 3", docs/per-save-folders.md) is wiped with the older one
    and keeps the same files by their short names; what the older layout keeps outside the slot's folder (Children and
    the other kinds) stays, and so does every other save's folder."""
    harness = _new_family_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot, older = save / "Patcher" / "Save 3", save / "Virtual Families 2 Patcher" / "Save 3"
    kept = [k for k in SHORT_KEPT if waiting or "waiting" not in k]
    for name in kept + SHORT_GONE + ["Last Names.dat"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(name.encode())
    elsewhere = [save / "Patcher" / "Save 2" / "Statistics.dat", save / "Patcher" / "Events" / "Written.dat"]
    for path in elsewhere + [older / "Statistics" / "Family Statistics.txt"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    r = subprocess.run([str(harness), str(save), "3", "new-family"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["new"], r.stdout
    left = {p.relative_to(slot).as_posix(): p.read_bytes() for p in slot.rglob("*") if p.is_file()}
    assert left == {k: k.encode() for k in kept + (["Last Names.dat"] if waiting else [])}
    assert not [p for p in older.rglob("*") if p.is_file()] and all(p.read_bytes() == b"x" for p in elsewhere)


def test_start_over_with_the_short_names_sets_the_last_names_aside_and_writes_its_record_there(tmp_path):
    harness = _new_family_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Patcher" / "Save 3"
    (slot / "Logs").mkdir(parents=True)
    (slot / "Last Names.dat").write_bytes(b"used\tBaker\r\n")
    (slot / "Logs" / "History 1.txt").write_bytes(b"Family: Baker (Save 3)\r\n")
    (slot / "Children.dat").write_bytes(b"kids")
    r = subprocess.run([str(harness), str(save), "3", "start-over"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (slot / "Last Names (earlier family).dat").read_bytes() == b"used\tBaker\r\n"
    assert not (slot / "Last Names.dat").exists() and (slot / "Children.dat").read_bytes() == b"kids"
    log = (slot / "Logs" / "History 1.txt").read_text(encoding="utf-8")
    assert "] Start Over 1" in log and "Baker" not in log.splitlines()[0]
    assert not (save / "Virtual Families 2 Patcher").exists()


@pytest.mark.parametrize("linked", ["Patcher", "Patcher/Save 3", "Virtual Families 2 Patcher/Save 3"])
def test_a_link_at_either_slot_folder_refuses_the_whole_wipe(tmp_path, linked):
    harness = _new_family_harness(tmp_path / "build")
    save, outside = tmp_path / "save", tmp_path / "outside"
    files = [save / "Patcher/Save 3/Statistics.txt", save / "Virtual Families 2 Patcher/Save 3/Statistics/x.txt"]
    link = save / linked
    outside.mkdir()
    link.parent.mkdir(parents=True, exist_ok=True)
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, text=True)
    if made.returncode:
        pytest.skip("mklink /J is not available here")
    try:
        for path in files:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
        r = subprocess.run([str(harness), str(save), "3", "new-family"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert all(p.read_bytes() == b"x" for p in files)
    finally:
        os.rmdir(link)


def test_each_load_and_save_tries_the_last_names_set_aside_again_by_its_source():
    """After each load and save of a family slot the Family History DLL calls the Last Names DLL's
    B200LastNames_Retry when that DLL is loaded (it holds the hooks on theGameState's Load and Save slots)."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    names = (RUNTIME / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    retry = text[text.index("static void LastNamesRetry("):text.index("static bool __fastcall LoadHook(")]
    assert 'GetModuleHandleW(L"vf2lastnames_b200.dll")' in retry and '"B200LastNames_Retry"' in retry
    load = text[text.index("static bool __fastcall LoadHook("):text.index("// ---- Family Statistics")]
    assert "        OnLoaded(slot);\n        LastNamesRetry();\n" in load
    save = text[text.index("static bool __fastcall SaveHook("):text.index("// ====", text.index("static bool __fastcall SaveHook("))]
    assert "        LastNamesRetry();\n" in save
    assert 'extern "C" __declspec(dllexport) void __cdecl B200LastNames_Retry()' in names


def test_a_new_family_not_after_start_over_still_wipes_the_record(tmp_path):
    """A new family in a used slot with no Start Over before it (the slot's log ends with a family's generation):
    its wipe removes the slot's own Last Names record as before (the Last Names DLL set the earlier family's aside at
    the founder's StartFamilyTree call); only the "(earlier family)" file stays."""
    harness = _new_family_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 2 Patcher" / "Save 3"
    (slot / EARLIER_LAST_NAMES).parent.mkdir(parents=True)
    (slot / EARLIER_LAST_NAMES).write_bytes(b"older")
    (slot / LIVE_LAST_NAMES).write_bytes(b"used\tCarter\r\n")
    log = slot / "Logs/Family History/Family History 1.txt"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"Family: (no name) (Save 3)\r\n[2026-12-01 10:00:00] Generation 1\r\n  Name: Ann\r\n")
    r = subprocess.run([str(harness), str(save), "3", "new-family"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["new"], r.stdout
    assert not (slot / LIVE_LAST_NAMES).exists()
    assert (slot / EARLIER_LAST_NAMES).read_bytes() == b"older"
    assert not log.exists()


# ===================================================================== with the core exe
def test_every_site_is_proved_against_the_b200_executable():
    G.validate(core_exe_bytes())


def test_committed_header_is_a_fresh_render():
    assert (SRC / "b200history_sites.h").read_text() == G.render_header(G.validate(core_exe_bytes()))


@pytest.mark.parametrize("pin", S.PINS, ids=[p.name for p in S.PINS])
def test_a_damaged_executable_is_refused(pin):
    exe = bytearray(core_exe_bytes())
    parsed = G.Exe(bytes(exe))
    off = parsed.pe.get_offset_from_rva(pin.va - parsed.base)
    mask = G.pin_mask(pin, parsed)
    k = next(i for i in range(len(pin.bytes)) if not mask[i])
    exe[off + k] ^= 0x01
    with pytest.raises(G.SiteError):
        G.validate(bytes(exe))


def test_wrong_constants_are_refused(monkeypatch):
    exe = core_exe_bytes()
    for name, value in (("VILLAGER_STRIDE", 0x1CC08), ("FAMILY_RECORD_SIZE", 0x6CC), ("DIALOG_TITLE", 0x5C),
                        ("DIALOG_EVENT", 0x5C), ("RECORD_PARENT2", 0xE0), ("GAME_STATE_RESERVED_BABY", 0x25AA0),
                        ("VILLAGER_CARRIED", 0x6B20), ("EVENT_IS_EMAIL_VSLOT", 0x18), ("VILLAGER_NAME", 0x6A68)):
        with monkeypatch.context() as mp:
            mp.setattr(S, name, value)
            with pytest.raises(G.SiteError):
                G.validate(exe)


def _other_exes():
    out = []
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    if pattern:
        out += sorted(glob.glob(pattern))
    for env in ("VF2_B201_CORE_EXE", "VF2_KIDS_EXE", "VF2_HISTORY_EXE"):
        if os.environ.get(env) and Path(os.environ[env]).is_file():
            out.append(os.environ[env])
    return out


def test_every_other_executable_resolves():
    others = _other_exes()
    if not others:
        pytest.skip("no other executable given (VF2_B200_MATRIX_GLOB, VF2_B201_CORE_EXE, VF2_KIDS_EXE, VF2_HISTORY_EXE)")
    model = G.validate(core_exe_bytes())
    for path in others:
        got = G.validate_variant(Path(path).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), path


# ===================================================================== the DLL under emulation
def _build(kind: str, out_dir: Path) -> Path:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    target = RUNTIME / "build" / ("vf2history_b200_test.dll" if kind == "test" else "vf2history_b200.dll")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200history.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=dict(os.environ))
    assert r.returncode == 0, r.stdout + r.stderr
    assert target.is_file()
    copy = out_dir / target.name
    shutil.copyfile(target, copy)
    return copy


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    core_exe_bytes()
    out = tmp_path_factory.mktemp("history")
    return {"test": _build("test", out), "release": _build("", out)}


def _scen():
    import b200_history_scenarios as scen
    return scen


def test_the_shipped_dll_has_no_test_entry_points(built):
    data = built["release"].read_bytes()
    assert b"B200History_Startup" in data and b"B200History_TestPlan" not in data
    assert b"B200History_TestPlan" in built["test"].read_bytes()


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_plan(built, delta):
    scen = _scen()
    w = scen.HistoryWorld(CORE_EXE, built["test"], delta, install=False)
    status, writes = w.test_plan(True)
    # + the Load slot and the Save slot (the Daily changes record chains Save, with or without Family Statistics)
    assert status == 1 and len(writes) == len(S.CALL_HOOKS) + len(S.ENTRY_HOOKS) + 2
    calls = {w.s(name) for name in S.CALL_HOOKS}
    assert {va for va, raw, data in writes if not data and raw[0] == 0xE8} == calls
    assert [(va, raw[0]) for va, raw, data in writes if not data and raw[0] == 0xE9] == [(w.s("V_IMPREGNATE"), 0xE9)]
    assert [(va, len(raw)) for va, raw, data in writes if data] == [(w.s("GS_VTABLE") + S.GS_LOAD_VSLOT, 4),
                                                                    (w.s("GS_VTABLE") + S.GS_SAVE_VSLOT, 4)]
    status, writes = w.test_plan(False)
    assert (status, writes) == (0, [])


SCENARIOS = [f.__name__ for f in __import__("b200_history_scenarios").ALL]
OFF = [f.__name__ for f in __import__("b200_history_scenarios").OFF]


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
@pytest.mark.parametrize("name", SCENARIOS)
def test_installed_scenarios(built, name, delta):
    scen = _scen()
    getattr(scen, name)(scen.HistoryWorld(CORE_EXE, built["test"], delta))


DEEP = ["scenario_conception_and_birth_single", "scenario_backfill_once",
        "scenario_daily_changes_a_load_starts_from_the_last_save", "scenario_start_over_keeps_backups_and_pictures_as_vv"]


@pytest.mark.parametrize("name", DEEP)
def test_a_deep_save_folder_keeps_the_log(built, name, monkeypatch):
    """A save folder so deep that the game's save path stays under MAX_PATH but the slot's Family History log, its
    Daily Changes file (and its temporary file) and every file of the slot are past it (260): each is read, written,
    appended to and wiped by its long form (runtime/native/common/long_path.h), exactly as in a short folder. Before
    it the slot folder did not fit the DLL's MAX_PATH + 64 buffers and the ANSI calls failed past MAX_PATH
    (ERROR_FILENAME_EXCED_RANGE): no record was ever written, and nothing said why."""
    scen = _scen()
    from b200_time_emu import deep_folder
    deep = deep_folder(scen.SAVE_DIR)
    monkeypatch.setattr(scen, "SAVE_DIR", deep)
    monkeypatch.setattr(scen, "ROOT", deep + "\\Virtual Families 2 Patcher\\Save ")
    monkeypatch.setattr(scen, "NAMES_FILE",
                        deep + "\\Virtual Families 2 Patcher Data\\Names\\Virtual Families 2{slot}.ldw.txt")
    w = scen.HistoryWorld(CORE_EXE, built["test"], 0)
    assert len(deep + "\\Virtual Families 221.ldw") < 260 < len(w.history_path()), len(w.history_path())
    getattr(scen, name)(w)
    assert not w.e.too_long, w.e.too_long                     # no ANSI call was ever given a path past its limit
    assert [c for c in w.e.long_calls if c[0] == "CreateFileW" and "\\Logs\\Family History\\Family History " in c[1]]


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
@pytest.mark.parametrize("name", OFF)
def test_startup(built, name, delta):
    scen = _scen()
    getattr(scen, name)(scen.HistoryWorld(CORE_EXE, built["test"], delta, install=False))


def test_resolver_scans_under_the_emulator(built):
    """The real byte-by-byte ScanPattern (not the native stand-in) finds every pin."""
    scen = _scen()
    w = scen.HistoryWorld.bare(CORE_EXE, built["test"], 0x1A0000, native_scan=False)
    status, writes = w.test_plan(True)
    assert status == 1 and len(writes) == len(S.CALL_HOOKS) + len(S.ENTRY_HOOKS) + 2   # the Load and Save slots


@pytest.mark.parametrize("pin", ["ie_fire", "dv_divorce", "ds_marry", "v_impregnate"])
def test_an_executable_it_cannot_prove_is_left_alone(built, tmp_path, pin):
    """One pinned byte changed: the DLL plans nothing, so it writes nothing."""
    scen = _scen()
    exe = bytearray(core_exe_bytes())
    parsed = G.Exe(bytes(exe))
    p = next(x for x in S.PINS if x.name == pin)
    mask = G.pin_mask(p, parsed)
    k = next(i for i in range(len(p.bytes)) if not mask[i])
    exe[parsed.pe.get_offset_from_rva(p.va - parsed.base) + k] ^= 0x01
    damaged = tmp_path / "damaged.exe"
    damaged.write_bytes(bytes(exe))
    w = scen.HistoryWorld.bare(damaged, built["test"], 0)
    status, writes = w.test_plan(True)
    assert status == -1 and writes == []


# ===================================================================== the executable's loader
def test_the_branch_executable_has_the_byte():
    import pefile
    pe = pefile.PE(history_exe())
    sections = {s.Name.rstrip(b"\0"): s for s in pe.sections}
    flag = sections[b".vf2hist"]
    assert flag.Misc_VirtualSize == 1 and flag.get_data()[0] == 0 and flag.Characteristics & 0x80000000
    manifest = json.loads((Path(history_exe()).parent / "patch-manifest.json").read_text())
    contract = manifest["FamilyHistory"]
    assert contract["runtime_flag"]["source_section"] == ".vf2hist" and contract["companion_dll"] == S.DLL_NAME


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_loader_end_to_end(built, delta):
    """The branch executable's own dormant loader wrapper, then the DLL it loads, then the installed hooks."""
    scen = _scen()
    scen.scenario_loader_cases(history_exe(), str(built["test"]), delta)


def test_exporter_records_drive_the_real_loader(built, tmp_path):
    scen = _scen()
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    exe = history_exe()
    manifest = json.loads((Path(exe).parent / "patch-manifest.json").read_text())
    patches = X.family_history_post_asset_patches([Path(exe)], output_exe_name="Out.exe", build_manifest_data=manifest)
    assert len(patches) == 1 and patches[0]["requires"] == ["core_executable", "family_history"]
    variant = patches[0]["variants"][0]
    data = bytearray(Path(exe).read_bytes())
    offset = int(variant["offset"], 16)
    assert data[offset] == int(variant["expected_asset_bytes"], 16) == 0 and variant["replacement_bytes"] == "01"
    import pefile
    pe = pefile.PE(data=bytes(data))
    flag = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".vf2hist"][0]
    assert flag.PointerToRawData == offset
    records = X.family_history_asset_patches(tmp_path / "bundle", built["release"], manifest)
    assert [r["file_path"] for r in records] == ["Virtual Families 2 Patcher Files/vf2history_b200.dll",
                                                 "Virtual Families 2 Patcher Files/vf2history.ini"]
    for r in records:
        assert r["requires"] == ["core_executable", "family_history"] and r["remove_when_disabled"] is True
        staged = tmp_path / "bundle" / r["source_path"]
        assert hashlib.sha256(staged.read_bytes()).hexdigest() == r["source_sha256"]
    assert (tmp_path / "bundle" / records[1]["source_path"]).read_bytes() == b"[Patches]\r\nFamilyHistory=1\r\n"
    with pytest.raises(ValueError):
        X.family_history_asset_patches(tmp_path / "b2", built["test"], manifest)
    data[offset] = 1
    patched = tmp_path / "Out.exe"
    patched.write_bytes(bytes(data))
    w, _result, log = scen.run_loader(str(patched), str(built["test"]), 0, None, 1)
    assert [x for x in log if x.startswith("exe:LoadLibraryW")] == [f"exe:LoadLibraryW {scen.DLL_PATH}"]
    assert w.status()["installed"] == 1


# Each mutation of the DLL source must make the named scenario fail (the scenarios are not vacuous).
MUTATIONS = [
    ("no lost babies line", "    if (lost)\n", "    if (lost && !slot)\n",
     "scenario_a_mother_who_dies_expecting_loses_the_babies"),
    ("no lost before birth record", '    Write(slot, "Lost before birth", Body);', "    (void)Body;",
     "scenario_a_mother_who_dies_expecting_loses_the_babies"),
    ("no birth record", '        Write(slot, "Birth", Body);', "        (void)Body;", "scenario_twins"),
    ("multiples not marked", 'n == 1 ? "Single birth" : n == 2 ? "Twin" : "Triplet"', '"Single birth"',
     "scenario_triplets"),
    ("a mixed birth without its Birth type line", "        if (n > 1) AlikeLine", "        if (n > 9) AlikeLine",
     "scenario_a_mixed_birth_says_who_is_identical"),
    ("no conception record", '    Write(slot, "Conception", Body);', "    (void)Body;",
     "scenario_conception_and_birth_single"),
    ("the father lost at birth", "    int known = Father(m, f);", "    int known = Father(m, f) && !slot;",
     "scenario_conception_and_birth_single"),
    ("the father's looks not checked after a load",
     "        if (I32(other, HIST_PEEP_HEAD) != I32(m, HIST_VILLAGER_FATHER_HEAD) ||",
     "        if (I32(other, HIST_PEEP_HEAD) != I32(m, HIST_VILLAGER_FATHER_HEAD) &&",
     "scenario_the_father_after_a_load"),
    ("deaths twice", "    return l.valid && l.sex == p.sex && l.age == p.age && SameText(l.name, p.name, 25);",
     "    return l.valid && !l.valid && l.sex == p.sex && l.age == p.age && SameText(l.name, p.name, 25);",
     "scenario_child_dies"),
    ("no cause", '    Field(t, "  ", "Cause of death", CauseWord(cause));',
     '    Field(t, "  ", "Cause of death", CauseWord(cause - cause - 1));', "scenario_child_dies"),
    ("the wrong family role", '    Field(t, "  ", "Family role", RoleText(role));',
     '    Field(t, "  ", "Family role", RoleText(role == 1 ? 0 : role));', "scenario_spouse_dies_and_remarriage"),
    ("children 7..28 not children", "            if (extra->slots[i] == p.slot) return 2 + (int)HIST_TREE_CHILDREN + i;",
     "            if (extra->slots[i] == p.slot && !extra) return 2 + (int)HIST_TREE_CHILDREN + i;",
     "scenario_a_seventh_child_who_dies_is_a_child"),
    ("grandparents not grandparents", "                return ROLE_GRANDPARENT;", "                return -1;",
     "scenario_a_grandparent_who_dies_is_a_grandparent"),
    ("a dead head named in a divorce", "    bool living = Active(hv) && I32(hv, HIST_VILLAGER_HEALTH) > 0 &&",
     "    bool living = known || Active(hv) && I32(hv, HIST_VILLAGER_HEALTH) > 0 &&",
     "scenario_a_widowed_spouses_divorce_names_no_dead_family_member"),
    ("no widowed spouse", '    if (widowed[0]) t.S("  Current spouse of ").Whole(widowed, 25).S(": (none)").NL();',
     "    (void)widowed;", "scenario_spouse_dies_and_remarriage"),
    ("a death not seen by the remarriage",
     '} else if (SameText(kind, "Death", 16) && gn == gen && !SameText(role, "Child", 32)) {',
     '} else if (SameText(kind, "Death", 16) && gn == gen && !SameText(role, "Child", 32) && !slot) {',
     "scenario_spouse_dies_and_remarriage"),
    ("a divorce not seen by the remarriage",
     '} else if (SameText(kind, "Divorce", 16) && gn == gen) {',
     '} else if (SameText(kind, "Divorce", 16) && gn == gen && !slot) {',
     "scenario_divorce_and_remarriage"),
    ("a namesake child's death taken for the earlier spouse's",
     'SameText(kind, "Death", 16) && gn == gen && !SameText(role, "Child", 32)) {',
     'SameText(kind, "Death", 16) && gn == gen) {',
     "scenario_a_namesake_childs_death_is_not_the_divorced_spouses"),
    ("an earlier generation's marriage taken for this one's",
     '                           SameText(kind, "New Generation", 16)) {',
     '                           SameText(kind, "New Generation", 16) && !slot) {',
     "scenario_a_marriage_before_the_generation_began_is_not_an_earlier_spouse"),
    ("no remarriage", '                if (SameText(kind, "Marriage", 16) && gn == gen) {',
     '                if (SameText(kind, "Marriage", 16) && gn == gen && !slot) {', "scenario_divorce_and_remarriage"),
    ("the married-in spouse's remarriage missed",
     "(SameText(m.side[0].name, head, kNameBytes) || SameText(m.side[1].name, head, kNameBytes))",
     "(SameText(m.side[0].name, head, kNameBytes))", "scenario_head_dies_and_the_widow_remarries"),
    ("short forms logged", "        return w ? Utf8(w, kNameBoxBytes) : Utf8(s, max);",
     "        (void)w; return Utf8(s, max);",
     "scenario_whole_names_in_the_log"),
    ("the stored bytes logged, not UTF-8", "        return w ? Utf8(w, kNameBoxBytes) : Utf8(s, max);",
     "        return w ? Name(w, kNameBoxBytes) : Name(s, max);", "scenario_names_are_logged_in_utf8"),
    ("an earlier build's log not read per sequence", "    t.Utf8(ValueRaw, k);", "    t.S(ValueRaw);",
     "scenario_names_are_logged_in_utf8"),
    ("a short form not yet known never read again",
     "        if (slot) { ForgetWhole(slot); LoadWhole(slot); e = FindWhole(stored, n); }", "        (void)slot;",
     "scenario_whole_names_in_the_log"),
    ("the remarriage misses a long-named spouse", "    h.Whole(stored, 25);", "    h.Utf8(stored, 25);",
     "scenario_whole_names_in_the_log"),
    ("a loss the log never saw guessed", "                        c.side[i].how[0] = 0;\n",
     "                        Copy(c.side[i].how, \"died\", 5);\n", "scenario_a_loss_the_log_never_saw_is_not_guessed"),
    ("no current spouse", '    t.S("  Current spouse of ").Whole(head.name, 25).S(": ").Whole(spouse.name, 25).NL();',
     "    (void)0;", "scenario_new_family_and_marriage"),
    ("the married-in side guessed by order",
     "        if (bIn) OnMarriage(pa, pb, Generations()); else OnMarriage(pb, pa, Generations());",
     "        (void)bIn;\n        OnMarriage(pa, pb, Generations());", "scenario_same_sex_marriage"),
    ("no divorce record", '    Write(slot, "Divorce", Body);', "    (void)Body;", "scenario_divorce_and_remarriage"),
    # RandomEventHook's own line (B200History_AddedEvent, More Events' bridge, has the same line after another one).
    ("e-mail and pop-up swapped", '(event);\n    gEventKind = email ? "Email Event" : "Popup Event";',
     '(event);\n    gEventKind = email ? "Popup Event" : "Email Event";', "scenario_random_events"),
    ("choices swapped", "        char letter[2] = { (char)('A' + choice), 0 };",
     "        char letter[2] = { (char)('A' + (choice ^ 1)), 0 };", "scenario_random_events"),
    ("no event title", "SITE(STRING_MISSING)) t.Name(title, sizeof(gEventTitle) - 1);",
     'SITE(STRING_MISSING)) t.S("(no title)");', "scenario_random_events"),
    ("the event's records not after it", "    if (gInEvent && !backfilled && WaitingCount",
     "    if (gInEvent && !backfilled && !slot && WaitingCount", "scenario_children_join_and_leave"),
    ("no arrival record", '    Write(slot, "Arrived", Body);', "    (void)Body;", "scenario_children_join_and_leave"),
    ("no left-home record", "    if (!was && !gInLoad) OnLeftHome((const unsigned char *)villager, why);",
     "    if (!was && !gInLoad && !villager) OnLeftHome((const unsigned char *)villager, why);",
     "scenario_children_join_and_leave"),
    ("no new generation", 'Write(slot, newFamily ? "Generation" : Word(HIST_STR_NEW_GENERATION), Body);',
     'Write(slot, "Generation", Body);', "scenario_next_generation"),
    ("no eviction record", '    Write(slot, "Evict Family", Body);', "    (void)Body;",
     "scenario_evict_then_new_family_keeps_the_log"),
    ("eviction wipes", "    bool afterEviction = Evicted();", "    bool afterEviction = Evicted() && !tree;",
     "scenario_evict_then_new_family_keeps_the_log"),
    ("no wipe for a new family", "    WipeSlot(slot, whole);\n    return over;\n", "    return over;\n",
     "scenario_new_family_wipes_the_old_one"),
    ("Start Over keeps the log", "        WipeSlot(slot);\n        Text t;\n        if (Begin(t)) {",
     "        if (!slot) WipeSlot(slot);\n        Text t;\n        if (Begin(t)) {",
     "scenario_start_over_wipes_the_slot"),
    ("no Start Over record", "        if (over && gone && Append(path, Kept, KeptLength))",
     "        if (over && !slot && gone && Append(path, Kept, KeptLength))",
     "scenario_start_over_wipes_the_slot"),
    ("a Start Over for every slot", "    bool over = PendingStartOver(slot, whole);",
     "    bool over = PendingStartOver(1, whole);", "scenario_a_start_over_stays_in_its_own_slot"),
    ("a Start Over only in memory", "            over = start;", "            over = start && !kind;",
     "scenario_a_start_over_outlives_the_game_being_closed"),
    ("an eviction for every slot", "    if (newFamily && afterEviction && (gTreeSlot == slot || gTreeSlot == 0)) {",
     "    if (newFamily && afterEviction) {", "scenario_an_eviction_stays_in_its_own_slot"),
    ("a revival forgets no death", "    if (slot >= 0 && slot < (int)HIST_HOUSEHOLD_SLOTS) DeathLogged[slot].valid = 0;",
     "    (void)slot;", "scenario_a_revived_person_who_dies_again_is_logged_again"),
    ("Backups wiped", '        if (dir && SameNameIgnoringCase(name, "Backups")) {',
     '        if (dir && SameNameIgnoringCase(name, "Backups") && !dir) {',
     "scenario_start_over_wipes_the_slot"),
    ("a Kept line though nothing was kept",
     "    if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.numbers || Wiped.aside) {",
     "    if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.numbers || Wiped.aside || "
     "Wiped.removed) {",
     "scenario_start_over_with_nothing_to_keep_says_no_kept_line"),
    ("the Backups folder named though not there", '        if (Wiped.backups) t.S("the Backups folder");',
     '        if (Wiped.backups || Wiped.removed) t.S("the Backups folder");',
     "scenario_start_over_keeps_one_picture_and_no_backups"),
    ("a deeper Backups folder kept but not named", '        else if (Wiped.deeper) t.S("a Backups folder");',
     '        else if (Wiped.deeper && Wiped.pictures) t.S("a Backups folder");',
     "scenario_start_over_names_a_deeper_backups_folder"),
    ("pictures wiped", "        if (!dir && IsPicture(name)) { ++Wiped.pictures; continue; }",
     "        if (!dir && IsPicture(name) && !name) { ++Wiped.pictures; continue; }",
     "scenario_start_over_keeps_backups_and_pictures_as_vv"),
    ("a JPG picture wiped", '    return EndsWithNameIgnoringCase(name, ".png") || EndsWithNameIgnoringCase(name, ".jpg")',
     '    return EndsWithNameIgnoringCase(name, ".png") || EndsWithNameIgnoringCase(name, ".jpgx")',
     "scenario_start_over_keeps_backups_and_pictures_as_vv"),
    ("the Start Over record does not say what went",
     "            WipedLines(t);\n            SetAsideLines(t);\n            Write(slot, \"Start Over\", Body);",
     "            SetAsideLines(t);\n            Write(slot, \"Start Over\", Body);", "scenario_start_over_wipes_the_slot"),
    ("a new family's record does not say what went", "    if (cleared) WipedLines(t);",
     "    if (cleared && !slot) WipedLines(t);",
     "scenario_new_family_wipes_the_old_one"),
    ("a rename that changes nothing logged",
     "    if (!gInLoad && name && name[0] && !SameText(p.name, name, 25)) OnRename(p, name);",
     "    if (!gInLoad && name && name[0]) OnRename(p, name);", "scenario_rename_in_the_details_box"),
    ("no rename record", '    Write(slot, "Renamed", Body);', "    (void)Body;", "scenario_rename_in_the_details_box"),
    ("no VV person form", '    t.S(deeper).S("Head: ").I(p.head).NL();', '    t.S(deeper).S("Head ").I(p.head).NL();',
     "scenario_new_family_and_marriage"),
    ("backfilled twice", "CountRecords(ReadBuffer, got)) return;", "CountRecords(ReadBuffer, got) && !slot) return;",
     "scenario_backfill_once"),
    ("no roll", "records >= HIST_HISTORY_RECORDS_PER_FILE ? newest + 1 : newest;",
     "records >= HIST_HISTORY_RECORDS_PER_FILE + 1 ? newest + 1 : newest;",
     "scenario_the_log_rolls_after_2000_records"),
    ("numbers restart in each file", "        if (d == e && v) NoteKind(b + j, s - 1 - j, v);",
     "        if (d == e && v && i > got) NoteKind(b + j, s - 1 - j, v);", "scenario_numbers_continue_across_files"),
    ("a file another program changed is trusted", "!Stamp(path, &now) || !SameStamp(now, Known.stamps[k]))",
     "!Stamp(path, &now))", "scenario_the_counters_follow_changes_by_others"),
    ("installs with the setting off", '    return GetPrivateProfileIntW(L"Patches", L"FamilyHistory", 0, path) == 1;',
     '    return GetPrivateProfileIntW(L"Patches", L"FamilyHistory", 0, path) == 0;',
     "scenario_setting_off_writes_nothing"),
]


def _build_variant(source: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "b200history.cpp").write_text(source, encoding="utf-8", newline="\n")
    shutil.copyfile(SRC / "b200history_sites.h", out_dir / "b200history_sites.h")
    include = RUNTIME / "native" / "b200unicode"               # b200unicode_text.h, b200name_limit.h
    (out_dir / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200HISTORY_TEST /LD /GS /I "{include}" '
        "b200history.cpp /Fevf2history_b200_test.dll "
        "/link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(out_dir / "build.bat")], cwd=out_dir, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return out_dir / "vf2history_b200_test.dll"


def test_every_mutation_still_matches_the_source():
    """Without the executable or Visual Studio as well: each mutation's text is in the source once and its scenario
    exists, so a source change that leaves a mutation behind is seen on any machine (test_every_mutation_is_caught)."""
    source = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    scenarios = Path(__file__).with_name("b200_history_scenarios.py").read_text(encoding="utf-8")
    stale = [label for label, old, new, _ in MUTATIONS if source.count(old) != 1 or old == new]
    assert stale == []
    assert [s for *_, s in MUTATIONS if f"def {s}(" not in scenarios] == []


@pytest.mark.parametrize("label,old,new,scenario", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_every_mutation_is_caught(built, tmp_path, label, old, new, scenario):
    source = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    assert source.count(old) == 1, ("the mutation no longer matches the source", label)
    mutated = source.replace(old, new)
    assert mutated != source
    dll = _build_variant(mutated, tmp_path / "m")
    scen = _scen()
    fn = getattr(scen, scenario)
    with pytest.raises(AssertionError):
        fn(scen.HistoryWorld(CORE_EXE, dll, 0, install=fn not in scen.OFF))


# ---- Family Statistics (tests/test_b200_family_statistics.py has the rest): the bridge in this DLL
def test_the_save_slot_is_planned_with_or_without_family_statistics(built):
    """The Daily changes record (area 7) chains theGameState's Save slot as Family Statistics does: planned either
    way, the stock Save what it chains."""
    scen = _scen()
    w = scen.HistoryWorld(CORE_EXE, built["test"], 0, install=False)
    status, writes = w.test_plan(True)
    data = [(va, len(raw)) for va, raw, d in writes if d]
    assert status == 1 and data == [(w.s("GS_VTABLE") + S.GS_LOAD_VSLOT, 4), (w.s("GS_VTABLE") + S.GS_SAVE_VSLOT, 4)]
    w.e.call(w.e.dll_export("B200History_TestStatistics"), (1,))
    status, writes = w.test_plan(True)
    data = [(va, len(raw)) for va, raw, d in writes if d]
    assert status == 1 and data == [(w.s("GS_VTABLE") + S.GS_LOAD_VSLOT, 4), (w.s("GS_VTABLE") + S.GS_SAVE_VSLOT, 4)]
    assert w.s("GS_SAVE") == w.e.r32(w.s("GS_VTABLE") + S.GS_SAVE_VSLOT), "the stock Save is what it chains"
    w.e.call(w.e.dll_export("B200History_TestStatistics"), (0,))


def test_a_save_hands_over_the_family_at_home(built):
    scen = _scen()
    w = scen.HistoryWorld(CORE_EXE, built["test"], 0)
    scen.founded(w)                                   # Ana (25) and Ben (26) at home, Save 1
    w.set_villager(2, "Kid", scen.MALE, age=100)
    w.set_villager(3, "Gone", scen.FEMALE, age=400, health=0)        # dead: not at home
    w.e.call(w.e.dll_export("B200History_TestStatistics"), (1,))
    out = w.e.alloc(64)
    w.e.call(w.e.dll_export("B200History_TestStatisticsSave"), (1, out))
    calls, game, slot, generation, count, root, family, people, size = (w.e.r32(out + 4 * k) for k in range(9))
    assert (calls, game, slot, generation, count) == (1, 2, 1, 1, 3)
    text = lambda va, n=260: w.e.read(va, n).split(b"\0", 1)[0].decode("utf-8")  # noqa: E731
    assert text(root).endswith("Virtual Families 2 Patcher\\Save 1")
    assert text(family) == "Ana Player"
    got = []
    for i in range(count):
        p = people + i * size
        got.append((w.e.r32(p), w.e.r32(p + 4), w.e.r32(p + 8), text(p + 12, 200)))
    fps = {name: fp for _s, fp, _a, name in got}
    assert [(s, a, n) for s, _f, a, n in got] == [(0, 25, "Ana"), (1, 26, "Ben"), (2, 5, "Kid")]
    assert len(set(fps.values())) >= 2 and all(fps.values())
    w.e.call(w.e.dll_export("B200History_TestStatistics"), (0,))


# ---- the counters kept in memory: a record costs its append, not a read of every file of the log (the changes by
# others that make the DLL read the files again: b200_history_scenarios.scenario_the_counters_follow_changes_by_others)
def _purchase(w, what, item_text=b"Pick an Event", price=2000):
    e = w.e
    item, how = e.alloc(64), e.alloc(64)
    e.write(item, item_text + b"\0")
    e.write(how, b"Cancel (or Esc)\0")
    e.call(e.dll_export("B200History_Purchase"), (what, item, 0, 0xFFFFFFFF, 0, price, price, how))


def _old_log(scen, w, records):
    """Records an earlier session wrote, after the founding ones: numbers out of order, headings NextNumber does not
    count, a kind longer than any the DLL keeps in memory."""
    kinds = ("Random Event", "Purchase cancelled", "Purchase made",
             "A record kind far longer than any the log keeps in its memory")
    out = []
    for i in range(records - 4):
        out.append(f"{scen.STAMP}{kinds[i % len(kinds)]} {(i * 7919) % 900 + 1}\r\n  Generation: 1\r\n\r\n")
    out.append(f"{scen.STAMP}Random Event 950 and more\r\n  Generation: 1\r\n\r\n")       # not counted
    out.append(f"{scen.STAMP}Random Event 0960\r\n  Generation: 1\r\n\r\n")              # counted as 960
    out.append(f"[backfilled, no date] Purchase cancelled 970\r\n  Generation: 1\r\n\r\n")
    out.append(f"{scen.STAMP}Random Events 990\r\n  Generation: 1\r\n\r\n")              # another kind
    path = w.history_path(1)
    w.fs.write(path, w.fs.read(path) + "".join(out).encode("latin-1"))


def _some_records(w, start, count, before_each=None):
    for i in range(start, start + count):
        if before_each:
            before_each(w)
        k = i % 4
        if k == 0:
            w.random_event(0x900)
        elif k == 1:
            _purchase(w, 0)
        elif k == 2:
            _purchase(w, 1, b"Choose Time Skip Amount")
        else:
            _purchase(w, 2)


def test_the_counters_kept_in_memory_write_the_same_log_as_reading_every_file(built):
    """A log near the 2000-record rollover: 24 records (pop-up events among them) with the counters kept in memory,
    and the same 24 with every file read again before each one (another program touches the files), are the same
    bytes: the same numbers, the same rollover into "Family History 2.txt", the same text. Kept in memory, no record
    after the first reads the files again."""
    scen = _scen()
    logs = {}
    for fresh in (False, True):
        w = scen.HistoryWorld(CORE_EXE, built["test"], 0)
        scen.founded(w)
        _old_log(scen, w, 1988 - len(w.records(files=1)))

        def touch_all(w):
            for f in w.fs.under(scen.ROOT + "1\\Logs\\Family History"):
                w.fs.touch(f)
        _some_records(w, 0, 1, touch_all if fresh else None)
        first = scen._history_reads(w)
        _some_records(w, 1, 23, touch_all if fresh else None)
        if fresh:
            assert scen._history_reads(w) - first >= 23             # every record read the files again
        else:
            assert first >= 1 and scen._history_reads(w) == first   # none since the first
        logs[fresh] = {f: w.fs.files[f] for f in w.fs.under(scen.ROOT + "1\\Logs\\Family History")}
        assert len(w.records(files=1)) == 2000 and len(w.records()) == 2012
        heads = [h for h, _b in w.records()[-24:]]
        assert heads[:4] == ["Random Event 961", "Purchase cancelled 971", "Purchase refused 1", "Purchase refunded 1"]
        assert heads[-4:] == ["Random Event 966", "Purchase cancelled 976", "Purchase refused 6", "Purchase refunded 6"]
        assert w.lines(2)[0] == "Family: Ana Player (Save 1)" and w.fs.guards_intact()
    assert logs[False] == logs[True]


# ===================================================================== an event's couple pregnancy, LOGS ONLY (#8, #9)
# Plan step 2: b200history's B200History_ConceptionNote(how, partner, partnerCarries), which the coming Custom Events
# effect calls just before its Impregnate call, the Conception's notes in the Virtual Villagers patcher's words, and
# the Birth's parents by their sex -- in the log only. The game keeps the carrier as the baby's Mother; the save is not
# changed. Nothing here can make a man pregnant: the exe's Custom Events host is still version 3 (no pregnancy effect;
# effect 21 is host v4, the main PC's, and refuses a man carrying until the father/mother swap is proven live). These
# scenarios call the game's Impregnate as the effect will (a man in ecx only to test the log), never through a patch.
def test_step_2_cannot_make_anybody_pregnant():
    """Without the game. The exe's Custom Events host (version 3) has no pregnancy effect: an effect code it does not
    know, 21 among them, does nothing. Custom Events (the DLL) has no effect kind that reaches a pregnancy. And
    b200history's new export only stores what it is told: the game's Impregnate is called only from its hook, with the
    arguments the game's own caller gave it."""
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    assert re.search(r"^CUSTOM_EVENTS_HOST_VERSION = 3$", gen, re.M)
    effect = gen[gen.index("static void __cdecl VF2CustomEventsEffect(int code, int amount, int slot) {"):]
    effect = effect[:effect.index("static VF2CustomEventsHost gVF2CustomEventsHost")]
    codes = {int(c) for c in re.findall(r"case (\d+):", effect)}
    assert codes == set(range(1, 21)), sorted(codes)               # 21 falls through both switches: nothing
    assert "Impregnate" not in effect and "regnan" not in effect
    ce = (ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp").read_text(encoding="utf-8")
    assert "CE_HOUSE_MESS, CE_WEEDS, CE_CLEAN_HOUSE, CE_CLEAN_YARD };" in ce and "Impregnate" not in ce
    hist = (ROOT / "runtime" / "native" / "b200history" / "b200history.cpp").read_text(encoding="utf-8")
    export = hist[hist.index("B200History_ConceptionNote(const char *how, int partner, int partnerCarries) {"):]
    export = export[:export.index("\n}\n")]
    assert "Impregnate" not in export and "Villager(" not in export and "W32(" not in export
    assert hist.count("OrigImpregnate(") == 1
    hook = hist[hist.index("static bool __fastcall ImpregnateHook("):]
    hook = hook[:hook.index("\n}\n")]
    assert "OrigImpregnate(mother, one, father, head, body, flag)" in hook


def _note(w, partner, carries=0, how=None):
    e = w.e
    text = 0
    if how:
        text = e.alloc(len(how.encode("utf-8")) + 1)
        e.write(text, how.encode("utf-8") + b"\0")
    e.call(e.dll_export("B200History_ConceptionNote"), (text, partner & 0xFFFFFFFF, carries))


def _ben_looks(w):
    for off, v in ((S.VILLAGER_HEAD, 7), (S.VILLAGER_BODY, 8)):
        w.e.w32(w.villager(1) + off, v)
    w.e.w32(w.peep(1) + S.PEEP_HEAD, 7)
    w.e.w32(w.peep(1) + S.PEEP_BODY, 8)


def _babies(scen, baby, mother, mother_looks, father, father_looks, note=None):
    out = [f"  Child: Baby {baby}", f"    Sex: {scen.SEX[baby % 2]}", "    Head: 3", "    Body: 4",
           f"  Mother: {mother}", f"    Head: {mother_looks[0]}", f"    Body: {mother_looks[1]}",
           f"  Father: {father}", f"    Head: {father_looks[0]}", f"    Body: {father_looks[1]}",
           "  Born as: Single birth", "  Generation: 1"]
    return out + ([note] if note else [])


def _conceived(scen, mother, mother_sex, mother_years, mother_looks, father, father_sex, father_years, father_looks):
    return (scen.member("Mother", mother, mother_sex, mother_years, "Age at conception", *mother_looks)
            + scen.member("Father", father, father_sex, father_years, "Age at conception", *father_looks)
            + ["  Babies Nursing: 1"])


def event_a_man_carries(w):
    """Ben carries Ana's baby: his Conception names him as its Mother and Ana as its Father, with VV's note; the
    Birth names Ana the Mother and Ben the Father, each with their own looks, and says who carried."""
    scen = _scen()
    scen.founded(w)
    _ben_looks(w)
    _note(w, partner=0)
    assert w.impregnate(1, 0, (99,)) == 1
    baby = w.spawned[0]
    assert w.records()[-1] == ("Conception 1", _conceived(scen, "Ben", scen.MALE, 26, (7, 8), "Ana", scen.FEMALE, 25,
                                                          (3, 4)) + ["  Generation: 1",
        "  Note: Carried by Ben, who is male (named as the Mother; Ana is named as the Father)"])
    w.deliver(1)
    assert w.records()[-1] == ("Birth 1", _babies(scen, baby, "Ana", (3, 4), "Ben", (7, 8),
        "  Note: Carried by Ben, who is male (named as the Father; Ana is named as the Mother)"))


def event_the_partner_carries(w):
    """The carry roll gave the babies to the partner of the villager the event named, both ways."""
    scen = _scen()
    scen.founded(w)
    _ben_looks(w)
    _note(w, partner=1, carries=1, how="The Stork")             # the event named Ben; Ana carries
    assert w.impregnate(0, 1, (99,)) == 1
    baby = w.spawned[0]
    assert w.records()[-1] == ("Conception 1", _conceived(scen, "Ana", scen.FEMALE, 25, (3, 4), "Ben", scen.MALE, 26,
                                                          (7, 8)) + ["  How: The Stork", "  Generation: 1",
        "  Note: The partner carries (Ana carries the babies instead of Ben; Ana is named as the Mother)"])
    w.deliver(0)
    assert w.records()[-1] == ("Birth 1", _babies(scen, baby, "Ana", (3, 4), "Ben", (7, 8)))
    _note(w, partner=0, carries=1)                             # the event named Ana; Ben carries
    assert w.impregnate(1, 0, (99,)) == 1
    assert w.records()[-1][1][-2:] == [
        "  Note: The partner carries (Ben carries the babies instead of Ana; Ben is named as the Mother)",
        "  Note: Ben, who carries, is male"]


def event_two_of_one_sex_keep_the_carrier_as_the_mother(w):
    scen = _scen()
    scen.founded(w)
    _ben_looks(w)
    w.set_villager(2, "Dan", scen.MALE, age=540, head=9, body=10)
    _note(w, partner=2)
    assert w.impregnate(1, 2, (99,)) == 1
    baby = w.spawned[0]
    assert w.records()[-1][1][-1] == "  Note: Carried by Ben, who is male (named as the Mother; Dan is named as the " \
                                     "Father)"
    w.deliver(1)
    assert w.records()[-1] == ("Birth 1", _babies(scen, baby, "Ben", (7, 8), "Dan", (9, 10)))


def event_a_partner_the_call_does_not_pass_is_not_used(w):
    """Not the call the note was told for: the father is found as for any conception."""
    scen = _scen()
    scen.founded(w)
    _ben_looks(w)
    w.set_villager(2, "Dan", scen.MALE, age=540, head=9, body=10)
    _note(w, partner=2)                                        # Dan told, but the call passes Ana's looks
    assert w.impregnate(1, 0, (99,)) == 1
    lines = w.records()[-1][1]
    assert "  Father: Ana" in lines and "  Father: Dan" not in lines
    assert lines[-1] == "  Note: Carried by Ben, who is male (named as the Mother; Ana is named as the Father)"


def _last_names_on(w):
    """Last Names (vf2lastnames_b200.dll) stood in for: as the game's Impregnate makes each baby, it asks this DLL for
    the conception's father (B200History_ConceivingFather), whose last name it gives the baby in the save. Returns
    the household slots it was told, one for each baby made."""
    told = []
    s32 = _scen().s32
    seam_impregnate = w.seam_impregnate

    def with_last_names(mother, father):
        seam_impregnate(mother, father)
        imp = w.p("v_impregnate")
        for off in (0x14D, 0x219):
            at = w.call_target(imp + off)
            spawn = w.seam_fns[at]

            def asked(emu, spawn=spawn):
                out = spawn(emu)
                w.nested(lambda: told.append(s32(w.e.call(w.e.dll_export("B200History_ConceivingFather"), (mother,)))))
                return out
            w.seam_fns[at] = asked
    w.seam_impregnate = with_last_names
    return told


def event_a_told_partner_whose_call_never_came_is_forgotten(w):
    """A partner told (Dan, slot 2) for an event's Impregnate that never came: the game's own conception that follows
    (Ana and Ben, other looks) is not the one told for. Its record and Last Names get Ben as the father, as before
    (Last Names gives the babies his last name in the save), and none of the note's lines."""
    scen = _scen()
    scen.founded(w)
    w.set_villager(2, "Dan", scen.MALE, age=540, head=9, body=10)
    told = _last_names_on(w)
    _note(w, partner=2, carries=1, how="The Stork")
    assert w.impregnate(0, 1, (99,)) == 1
    assert w.records()[-1] == ("Conception 1", scen.conception_lines(1))
    assert told and all(father == 1 for father in told), told


def event_a_long_how_is_cut_at_a_character(w):
    """The "How" text is kept to 127 bytes, cut before a character that does not fit whole (never inside one)."""
    scen = _scen()
    scen.founded(w)
    _note(w, partner=1, how="a" * 126 + "\u00e9z")             # the e-acute's two bytes are bytes 127 and 128
    assert w.impregnate(0, 1, (99,)) == 1
    assert "  How: " + "a" * 126 in w.records()[-1][1]


def event_the_note_is_for_one_conception_only(w):
    scen = _scen()
    scen.founded(w)
    _note(w, partner=1, carries=1, how="The Stork")
    assert w.impregnate(0, 1, (99,)) == 1
    w.deliver(0)
    assert w.impregnate(0, 1, (99,)) == 1                      # the game's own conception, as before
    assert w.records()[-1] == ("Conception 2", scen.conception_lines(1))


EVENT_SCENARIOS = [event_a_man_carries, event_the_partner_carries, event_two_of_one_sex_keep_the_carrier_as_the_mother,
                   event_a_partner_the_call_does_not_pass_is_not_used, event_the_note_is_for_one_conception_only,
                   event_a_told_partner_whose_call_never_came_is_forgotten, event_a_long_how_is_cut_at_a_character]


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
@pytest.mark.parametrize("scenario", EVENT_SCENARIOS, ids=[f.__name__ for f in EVENT_SCENARIOS])
def test_an_events_couple_pregnancy_in_the_log(built, scenario, delta):
    scen = _scen()
    scenario(scen.HistoryWorld(CORE_EXE, built["test"], delta))


def test_the_note_changes_nothing_in_the_save(built):
    """LOGS ONLY: Ben carrying Ana's baby with the note told and without it leaves every byte of the 30 villagers and
    the reserved babies the same, before and after the delivery (the game keeps Ben as the baby's Mother)."""
    scen = _scen()

    def run(told):
        w = scen.HistoryWorld(CORE_EXE, built["test"], 0)
        scen.founded(w)
        _ben_looks(w)
        if told:
            _note(w, partner=0, carries=1, how="The Stork")
        assert w.impregnate(1, 0, (99,)) == 1
        seen = [w.e.read(w.villager(0), 30 * S.VILLAGER_STRIDE), w.e.read(w.state + S.GAME_STATE_RESERVED_BABY, 12)]
        w.deliver(1)
        return seen + [w.e.read(w.villager(0), 30 * S.VILLAGER_STRIDE)]

    assert run(True) == run(False)
