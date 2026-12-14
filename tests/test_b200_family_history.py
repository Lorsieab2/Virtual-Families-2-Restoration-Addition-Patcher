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
    assert "ReleaseHeld(slot, false);" in _function(text, "static void WipeSlot(int slot)")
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
    assert ("if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.looks || Wiped.stats) {"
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
                                     "  Not removed: 1 file (in use or read-only)"], r.stdout
    for name in kept + [held]:
        assert (slot / name).read_bytes() == b"x", name
    for name in gone:
        assert not (slot / name).exists(), name
    assert (outside / "not mine.txt").read_bytes() == b"outside", "a junction is never followed"
    assert (slot / "Linked").exists(), "nor deleted"
    assert not (slot / "Logs").exists() and not (slot / "Statistics").exists() and not (slot / "Data/Last Names").exists()
    assert (slot / "Data/Family Tree/Pictures").is_dir()
    os.rmdir(slot / "Linked")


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
    """b200lastnames moves an earlier family's Last Names record aside, never deleted (SetAsideRecord: "... - Save <N>
    (earlier family).dat" beside the record): the wipe (Start Over, a new family) keeps it, matched by its folder and
    its whole name."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    names = (RUNTIME / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    assert 'at = Append(out, at, cap, "\\\\Data\\\\Last Names\\\\Virtual Families 2 Last Names - Save ");' in names
    assert 'Append(aside, k, sizeof(aside), " (earlier family).dat");' in names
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
            "Data/Last Names/Virtual Families 2 Last Names - Save 3 (earlier family) 2.dat",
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


def _junction(link: Path, target: Path) -> None:
    """A directory junction (mklink /J) at `link` naming `target`; skips the test where none can be made."""
    r = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("mklink /J is not available here: " + r.stdout + r.stderr)


def _tree(folder: Path) -> dict:
    """Every file under `folder` (never through a link) and its bytes, and every folder."""
    out = {}
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not os.path.isjunction(os.path.join(here, d))]
        out.update({os.path.relpath(os.path.join(here, d), folder): None for d in dirs})
        out.update({os.path.relpath(os.path.join(here, f), folder): Path(here, f).read_bytes() for f in files})
    return out


NOT_WIPED = ("  Not removed: everything (the slot's folder, or a folder above it, is a link to another place: a "
             "junction or a symbolic link is never wiped through)")


@pytest.mark.parametrize("link_at", ["Virtual Families 2 Patcher/Save 1", "Virtual Families 2 Patcher"],
                         ids=["the slot folder", "the folder above it"])
def test_the_wipe_never_goes_through_a_link_to_the_slot_folder(tmp_path, link_at):
    """DeleteTree skips every link inside, but WipeSlot gave it the slot folder as it was, so a slot folder that is a
    junction (or one above it) had the place it names wiped. Now WipeFolder refuses: nothing there is deleted, the
    record says so and vf2history.log names the folder."""
    harness = _wipe_harness(tmp_path / "build")
    save = tmp_path / "save"
    outside = tmp_path / "outside"
    target = outside / "Save 1" if link_at == "Virtual Families 2 Patcher" else outside
    for name in ["Logs/Family History/Family History 1.txt", "Statistics/Family Statistics.txt", "sentinel.txt"]:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(b"not mine " + name.encode())
    (save / link_at).parent.mkdir(parents=True, exist_ok=True)
    link = save / link_at
    _junction(link, outside)
    try:
        before = _tree(outside)
        slot = save / "Virtual Families 2 Patcher" / "Save 1"
        r = subprocess.run([str(harness), str(slot), str(save) + "\\"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        lines = _lines(r.stdout)
        assert lines[0] == f"refused {link}", r.stdout
        assert lines[1:] == ["0 0 0 0", REMOVED.format("0 files"), NOT_WIPED], r.stdout
        assert _tree(outside) == before
        assert (target / "sentinel.txt").read_bytes() == b"not mine sentinel.txt"
    finally:
        os.rmdir(link)                    # the junction only, never what it names
    assert (target / "sentinel.txt").is_file()


def test_a_save_folder_kept_elsewhere_through_a_link_is_still_wiped(tmp_path):
    """The save folder itself may be kept elsewhere through a link (the patchers' walks begin at it too): only the
    folders below it are asked about."""
    harness = _wipe_harness(tmp_path / "build")
    real = tmp_path / "real save"
    slot = real / "Virtual Families 2 Patcher" / "Save 1"
    for name in ["Logs/Family History/Family History 1.txt", EARLIER_LAST_NAMES.replace("Save 3", "Save 1")]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    save = tmp_path / "save"
    _junction(save, real)
    try:
        r = subprocess.run([str(harness), str(save / "Virtual Families 2 Patcher" / "Save 1"), str(save) + "\\"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert _lines(r.stdout)[:2] == ["wiped", "1 0 0 0"], r.stdout
        assert not (slot / "Logs").exists()
        assert (slot / EARLIER_LAST_NAMES.replace("Save 3", "Save 1")).read_bytes() == b"x"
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
    """WipeSlot wipes only through WipeFolder; a link is a reparse point with the name-surrogate bit (FP's rule: a
    OneDrive placeholder is not one), asked with the wide calls in the \\\\?\\ form; DeleteTree's own skip stays."""
    text = (SRC / "b200history.cpp").read_text(encoding="utf-8")
    wipe = text[text.index("static void WipeSlot("):]
    wipe = wipe[:wipe.index("\n}\n")]
    assert "WipeFolder(path, t.n, t.n - (unsigned)(sizeof(kSaves) - 1) - 1, sizeof(path));" in wipe
    assert "DeleteTree(" not in wipe
    check = text[text.index("static bool IsLinkFolder("):text.index("static unsigned LinkOnTheWay(")]
    assert "GetFileAttributesW(wide)" in check and "FindFirstFileW(wide, &found)" in check
    assert "(found.dwReserved0 & kNameSurrogate) != 0" in check and "kNameSurrogate = 0x20000000u" in text
    assert 'L"\\\\\\\\?\\\\"' in check and 'L"\\\\\\\\?\\\\UNC\\\\"' in check
    folder = text[text.index("static bool WipeFolder("):text.index("static void WipeSlot(")]
    assert folder.index("LinkOnTheWay(path, len, keep)") < folder.index("Log(") < folder.index("DeleteTree(")
    body = text[text.index("static void DeleteTree("):text.index("static void WipeSlot(")]
    assert "if (found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;" in body


def test_the_earlier_last_names_file_is_kept_whatever_its_case(tmp_path):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 3"
    kept = slot / "data" / "last names" / "VIRTUAL FAMILIES 2 LAST NAMES - SAVE 3 (EARLIER FAMILY).DAT"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"earlier")
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert kept.read_bytes() == b"earlier"


# The files the looks DLLs and the Statistics DLL set aside in the slot folder, never deleted by them
# (looks_common.h RenameAside, family_stats.h FsMoveAside): a wipe keeps them too, by their exact names in their
# exact folders only.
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
]
ASIDE_GONE = [
    "Data/Original Looks/Original Looks - Save 2.dat",                             # the live files
    "Data/Gender Presentation/Gender Presentation - Save 2.dat",
    "Data/Head Look/Head Look - Save 2.dat",
    "Statistics/Family Statistics.dat",
    "Statistics/Family Statistics.txt",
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
]


def test_the_wipe_keeps_the_set_aside_looks_and_statistics_files(tmp_path):
    """The looks files RenameAside set aside ("<Kind> - Save <N>.other-<k>.dat", k 1-999, in Data\\<Kind> for
    Original Looks, Gender Presentation and Head Look) and the statistics FsMoveAside set aside ("Family Statistics.
    previous-family-<stamp>-<k>.dat/.txt", "Family Statistics.unreadable-<stamp>-<k>.dat", k 0-999, in Statistics)
    stay, in any letter case; the live files and anything else go; the Kept line names what stayed."""
    harness = _wipe_harness(tmp_path / "build")
    save = tmp_path / "save"
    slot = save / "Virtual Families 2 Patcher" / "Save 2"
    for name in ASIDE_KEPT + ASIDE_GONE:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(name.encode())
    r = subprocess.run([str(harness), str(slot), str(save) + "\\"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout) == ["wiped", f"{len(ASIDE_GONE)} 0 0 0", REMOVED.format(f"{len(ASIDE_GONE)} files"),
                                "  Kept: 5 set-aside looks files and 4 set-aside statistics files"], r.stdout
    assert all((slot / name).read_bytes() == name.encode() for name in ASIDE_KEPT)
    assert not [name for name in ASIDE_GONE if (slot / name).exists()]


@pytest.mark.parametrize("there,kept", [
    (["Data/Head Look/Head Look - Save 1.other-1.dat"], "1 set-aside looks file"),
    (["Statistics/Family Statistics.unreadable-9-0.dat"], "1 set-aside statistics file"),
    (["Backups/b.txt", "Family Tree/t.png", "Data/Last Names/Virtual Families 2 Last Names - Save 1 (earlier family).dat",
      "Data/Gender Presentation/Gender Presentation - Save 1.other-2.dat",
      "Statistics/Family Statistics.previous-family-9-0.txt"],
     "the Backups folder, 1 picture, the earlier family's Last Names file, 1 set-aside looks file and 1 set-aside "
     "statistics file"),
], ids=["looks only", "statistics only", "everything"])
def test_the_kept_line_names_the_set_aside_files(tmp_path, there, kept):
    harness = _wipe_harness(tmp_path / "build")
    slot = tmp_path / "Virtual Families 2 Patcher" / "Save 1"
    for name in there + ["Logs/Family History/Family History 1.txt"]:
        (slot / name).parent.mkdir(parents=True, exist_ok=True)
        (slot / name).write_bytes(b"x")
    r = subprocess.run([str(harness), str(slot)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _lines(r.stdout)[1:] == [REMOVED.format("1 file"), "  Kept: " + kept], r.stdout
    assert all((slot / name).is_file() for name in there)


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
     '} else if (SameText(kind, "Death", 16) && earlier[0] && gn == married && !SameText(role, "Child", 32) &&',
     '} else if (SameText(kind, "Death", 16) && earlier[0] && gn == married && !SameText(role, "Child", 32) && !slot &&',
     "scenario_spouse_dies_and_remarriage"),
    ("a divorce not seen by the remarriage",
     '} else if (SameText(kind, "Divorce", 16) && earlier[0] && gn == married && SameText(b, earlier, kNameBytes)) {',
     '} else if (SameText(kind, "Divorce", 16) && earlier[0] && gn == married && SameText(b, earlier, kNameBytes) && !slot) {',
     "scenario_divorce_and_remarriage"),
    ("a namesake child's death taken for the earlier spouse's",
     '&& earlier[0] && gn == married && !SameText(role, "Child", 32) &&',
     '&& earlier[0] && gn == married &&',
     "scenario_a_namesake_childs_death_is_not_the_divorced_spouses"),
    ("an earlier generation's marriage taken for this one's",
     '                           SameText(kind, "New Generation", 16)) {',
     '                           SameText(kind, "New Generation", 16) && !slot) {',
     "scenario_a_marriage_before_the_generation_began_is_not_an_earlier_spouse"),
    ("no remarriage", '                if (SameText(kind, "Marriage", 16) && gn == gen && (SameText(a, head, kNameBytes) || '
     'SameText(b, head, kNameBytes))) {',
     '                if (SameText(kind, "Marriage", 16) && gn == gen && !slot) {', "scenario_divorce_and_remarriage"),
    ("the married-in spouse's remarriage missed", "(SameText(a, head, kNameBytes) || SameText(b, head, kNameBytes))",
     "(SameText(a, head, kNameBytes))", "scenario_head_dies_and_the_widow_remarries"),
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
    ("a loss the log never saw guessed", "                    how[0] = 0;\n",
     "                    Copy(how, \"died\", 5);\n", "scenario_a_loss_the_log_never_saw_is_not_guessed"),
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
    ("no wipe for a new family", "        bool over = PendingStartOver(slot);\n        WipeSlot(slot);\n",
     "        bool over = PendingStartOver(slot);\n",
     "scenario_new_family_wipes_the_old_one"),
    ("Start Over keeps the log", "        WipeSlot(slot);\n        Text t;\n        if (Begin(t)) {",
     "        if (!slot) WipeSlot(slot);\n        Text t;\n        if (Begin(t)) {",
     "scenario_start_over_wipes_the_slot"),
    ("no Start Over record", "        if (over && HistoryFile(slot, 1, path, sizeof(path)) && Append(path, Kept, KeptLength))",
     "        if (over && !slot && HistoryFile(slot, 1, path, sizeof(path)) && Append(path, Kept, KeptLength))",
     "scenario_start_over_wipes_the_slot"),
    ("a Start Over for every slot", "        bool over = PendingStartOver(slot);",
     "        bool over = PendingStartOver(1);", "scenario_a_start_over_stays_in_its_own_slot"),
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
     "    if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.looks || Wiped.stats) {",
     "    if (Wiped.backups || Wiped.deeper || Wiped.pictures || Wiped.earlier || Wiped.looks || Wiped.stats || "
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
     "            WipedLines(t);\n            Write(slot, \"Start Over\", Body);",
     "            Write(slot, \"Start Over\", Body);", "scenario_start_over_wipes_the_slot"),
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
    ("numbers restart in each file", "            if (v > highest && (j >= got",
     "            if (v > highest && slot < 0 && (j >= got", "scenario_numbers_continue_across_files"),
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
