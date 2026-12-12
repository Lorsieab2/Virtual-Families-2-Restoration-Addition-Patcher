"""Custom Save Folder (the owner, 2026-12-11: "Custom Save Folder Location for each of the games or all of them. The
default location = Documents\\LDW\\(Game Name) but I would like players to have the ability to select their own
locations.").

The Python resolver (src/vf2_save_folder.py) and every tool that finds saves through it; the apply writing or keeping
each copy's choice file; the native side: one resolver header (runtime/native/common/save_folder.h), the hook DLL
(runtime/native/b200savefolder) started first of all the companion DLLs, its exporter record and the generator's
loader. Every folder here is a temp folder: nothing reads or writes the player's Documents.

The built tests need Visual Studio (VF2_VCVARS32); the executable checks need VF2_B200_MATRIX_GLOB.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from argparse import Namespace
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "work"))
import offline_vf2_patcher as patcher  # noqa: E402
import vf2_close_check as close_check  # noqa: E402
import vf2_save_backup as sb  # noqa: E402
import vf2_save_folder as sf  # noqa: E402

NATIVE = ROOT / "runtime" / "native"
VCVARS = os.environ.get("VF2_VCVARS32")
MATRIX_GLOB = os.environ.get("VF2_B200_MATRIX_GLOB")
EXE = "Virtual Families 2 - Modded B212.exe"
STEM = "Virtual Families 2 - Modded B212"
NOW = datetime(2026, 12, 11, 9, 30, 0)


@pytest.fixture(autouse=True)
def _own_registry(tmp_path, monkeypatch):
    """The patcher's settings file is a temp one: no test reads or writes the real one."""
    monkeypatch.setattr(sf, "REGISTRY_PATH", tmp_path / "patcher_local_settings.json")


def _copy(tmp_path, name="copy", exe=EXE) -> Path:
    game = tmp_path / name
    (game / sf.PATCHER_FOLDER).mkdir(parents=True)
    (game / exe).write_bytes(b"MZ")
    return game


# ===================================================================== the resolver
def test_the_games_name_is_cut_at_the_first_dot():
    assert sf.exe_stem("Virtual Families 2.exe") == "Virtual Families 2"
    assert sf.exe_stem(EXE) == STEM
    assert sf.exe_stem("Virtual Families 2 - Modded B2.1.2.exe") == "Virtual Families 2 - Modded B2"
    assert sf.exe_stem("C:/Games/VF2/my.game.exe") == "my"
    assert sb.exe_save_folder_name("a.b.exe") == "a"
    assert patcher.manifest_output_save_folder_name({}, "Virtual Families 2 - v1.2.exe") == "Virtual Families 2 - v1"
    import export_offline_patch_bundle as X
    assert X.modded_save_folder_name("B2.1") == X.modded_exe_output_name("B2.1").split(".", 1)[0]


def test_a_choice_file_round_trips(tmp_path):
    game = _copy(tmp_path)
    docs = tmp_path / "Documents"
    picked = tmp_path / "My Saves"
    assert sf.read_choice(game) is None and sf.picked_folder(game) is None
    assert sf.save_folder_for(game / EXE, docs) == docs / "LDW" / STEM
    target = sf.write_choice(game, EXE, picked, now=NOW, documents=docs)
    assert target == game / sf.PATCHER_FOLDER / "Save Folder.txt"
    data = target.read_bytes()
    assert data == (f"{sf.CHOICE_COMMENT}\r\nversion=1\r\nfolder={picked / 'LDW' / STEM}\r\n").encode("utf-8")
    assert sf.read_choice(game) == picked / "LDW" / STEM and sf.picked_folder(game) == picked
    assert sf.save_root(game, docs) == picked
    assert sf.save_folder_for(game / EXE, docs) == picked / "LDW" / STEM
    assert sf.default_save_folder(EXE, docs) == docs / "LDW" / STEM
    log = (picked / "LDW" / STEM / sf.PATCHER_DATA / sf.LOG_FILE).read_text(encoding="utf-8")
    assert log.startswith("[2026-12-11 09:30:00] Save folder of ") and f"set to {picked} (was Documents" in log
    assert sf.known_copies() == [game]
    # back to the default: the file says so, the log in Documents' save folder says so
    sf.write_choice(game, EXE, None, now=NOW, documents=docs)
    assert sf.read_choice(game) is None
    assert target.read_bytes().endswith(b"version=1\r\nfolder=\r\n")
    log = (docs / "LDW" / STEM / sf.PATCHER_DATA / sf.LOG_FILE).read_text(encoding="utf-8")
    assert f"set to Documents (the default) (was {picked})" in log
    assert [p.name for p in target.parent.iterdir()] == ["Save Folder.txt"]       # nothing else, no temp file left


@pytest.mark.parametrize("text", [
    "", "; nothing\n", "version=2\nfolder=D:\\S\\LDW\\G\n", "folder=D:\\S\\LDW\\G\n", "version=1\nfolder=\n",
    "version=1\nfolder=S\\LDW\\G\n", "version=1\nfolder=D:\\S\\G\n", "version=1\nfolder=D:\\S\\LDWX\\G\n",
])
def test_anything_not_understood_is_the_default(text):
    assert sf.parse_choice(text.encode("utf-8")) is None


def test_the_reader_takes_what_the_native_reader_takes():
    assert sf.parse_choice(b"\xef\xbb\xbf VERSION = 1 \r\n FOLDER = E:\\A\\ldw\\G \r\n") == Path("E:\\A\\ldw\\G")
    assert sf.parse_choice("version=1\nfolder=C:\\存档\\LDW\\G\n".encode("utf-8")) == Path("C:\\存档\\LDW\\G")
    with pytest.raises(UnicodeDecodeError):
        sf.parse_choice(b"version=1\nfolder=D:\\\xff\\LDW\\G\n")


def test_save_roots_are_documents_then_each_copys_picked_folder(tmp_path):
    docs = tmp_path / "Documents"
    one, two, three = _copy(tmp_path, "one"), _copy(tmp_path, "two"), _copy(tmp_path, "three")
    sf.write_choice(one, EXE, tmp_path / "A", documents=docs)
    sf.write_choice(two, EXE, tmp_path / "B", documents=docs)
    sf.REGISTRY_PATH.write_text(json.dumps({"vanilla_game_dir": "C:/Game", sf.REGISTRY_KEY: [str(one), str(two)]}),
                                encoding="utf-8")
    sf.remember_copy(one)                                     # never twice
    saved = json.loads(sf.REGISTRY_PATH.read_text(encoding="utf-8"))
    assert saved["vanilla_game_dir"] == "C:/Game" and saved[sf.REGISTRY_KEY] == [str(one), str(two)]
    assert sf.save_roots(docs, [three, two]) == [docs, tmp_path / "B", tmp_path / "A"]
    assert sf.save_roots(None, [Path("")]) == [tmp_path / "A", tmp_path / "B"]
    # the tools list the saves of every root, the patcher's own first
    for root, name in ((docs, STEM), (tmp_path / "A", STEM), (tmp_path / "B", "Virtual Families 2"),
                       (tmp_path / "B", "Virtual Families")):
        (root / "LDW" / name).mkdir(parents=True, exist_ok=True)   # (write_choice made the picked ones: its log)
    found = sb.find_save_folders(docs, [three])
    a, b = tmp_path / "A" / "LDW" / STEM, tmp_path / "B" / "LDW" / STEM          # (the log of write_choice made B's)
    assert found == [a, b, docs / "LDW" / STEM, tmp_path / "B" / "LDW" / "Virtual Families 2"]
    assert [sf.folder_label(f, found) for f in found] == [f"{STEM} ({tmp_path / 'A'})", f"{STEM} ({tmp_path / 'B'})",
                                                          f"{STEM} ({docs})", "Virtual Families 2"]


def test_the_close_check_finds_the_picked_folder(tmp_path):
    game = _copy(tmp_path)
    docs = tmp_path / "Documents"
    assert close_check.save_folder_for(game / EXE, docs) == docs / "LDW" / STEM
    sf.write_choice(game, EXE, tmp_path / "Saves", documents=docs)
    assert close_check.save_folder_for(game / EXE, docs) == tmp_path / "Saves" / "LDW" / STEM


def test_check_folder_refuses_what_the_game_cannot_use(tmp_path):
    game = _copy(tmp_path)
    assert sf.check_folder(Path("My Saves"), EXE).problems
    assert "inside the game's own folder" in sf.check_folder(game / "saves", EXE, [game]).problems[0]
    assert "not a folder inside LDW" in sf.check_folder(tmp_path / "x" / "LDW", EXE).problems[0]
    assert "not a folder inside LDW" in sf.check_folder(tmp_path / "LDW" / STEM, EXE).problems[0]
    missing = tmp_path / "not yet"
    assert sf.check_folder(missing, EXE, make=False).problems == [f"{missing} does not exist."]
    deep = tmp_path / ("x" * 120) / ("y" * 100)
    assert "too long for the game" in sf.check_folder(deep, EXE).problems[0]
    a_file = tmp_path / "a file"
    a_file.write_bytes(b"")
    assert "can't be created" in sf.check_folder(a_file / "under", EXE).problems[0]
    ok = sf.check_folder(tmp_path / "new" / "Saves", EXE)
    assert ok.problems == [] and ok.notes == [] and (tmp_path / "new" / "Saves").is_dir()
    assert list((tmp_path / "new" / "Saves").iterdir()) == []                # the probe is gone
    cloud = sf.check_folder(tmp_path / "OneDrive" / "Saves", EXE)
    assert cloud.problems == [] and cloud.notes == [sf.ONEDRIVE_NOTE]
    assert sf.ONEDRIVE_NOTE == "Cloud folders such as OneDrive are fine; syncing can briefly lock a save file."


def _tree(folder: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)


def test_copy_saves_copies_checks_never_overwrites_and_logs(tmp_path):
    source, target = tmp_path / "old" / "LDW" / STEM, tmp_path / "new" / "LDW" / STEM
    _tree(source, {"Virtual Families 21.ldw": b"one", "Virtual Families 22.ldw": b"two",
                   "Backups/Backup 1/Virtual Families 21.ldw": b"old one",
                   f"{sf.PATCHER_DATA}/{sf.LOG_FILE}": b"the old folder's own log"})
    _tree(target, {"Virtual Families 22.ldw": b"already here"})
    before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    assert sf.has_saves(source) and not sf.has_saves(tmp_path / "nothing")
    report = sf.copy_saves(source, target, now=NOW)
    assert report.copied == [Path("Backups/Backup 1/Virtual Families 21.ldw"), Path("Virtual Families 21.ldw")]
    assert report.skipped == [Path("Virtual Families 22.ldw")] and report.failed == []
    assert (target / "Virtual Families 22.ldw").read_bytes() == b"already here"          # never written over
    assert (target / "Virtual Families 21.ldw").read_bytes() == b"one"
    assert {p: p.read_bytes() for p in source.rglob("*") if p.is_file()} == before     # the originals: unchanged
    log = (target / sf.PATCHER_DATA / sf.LOG_FILE).read_text(encoding="utf-8")
    assert "Copied 2 file(s) from" in log and "size and SHA-256" in log
    assert "already here, not copied: Virtual Families 22.ldw" in log and "the old folder's own log" not in log
    assert sf.copy_saves(source, source).copied == []                                 # one folder: nothing


def test_a_copy_that_does_not_match_is_taken_out_again(tmp_path, monkeypatch):
    source, target = tmp_path / "old", tmp_path / "new"
    _tree(source, {"Virtual Families 21.ldw": b"one"})
    real = sf._sha256
    monkeypatch.setattr(sf, "_sha256", lambda path: "bad" if Path(path).parent == target else real(path))
    report = sf.copy_saves(source, target, now=NOW)
    assert report.copied == [] and report.failed == [(Path("Virtual Families 21.ldw"),
                                                      "the copy did not match the original")]
    assert not (target / "Virtual Families 21.ldw").exists() and (source / "Virtual Families 21.ldw").exists()


# ===================================================================== the apply
def _bundle(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    original = b"\x00\x01\x03\x04"
    (game / "Virtual Families 2.exe").write_bytes(original)
    (tmp_path / "payload").mkdir()
    (tmp_path / "payload" / "other.txt").write_bytes(b"other")
    manifest = {
        "manifest_version": 1, "name": "save folder test",
        "settings": [{"id": "fix_vanilla_game_bugs", "label": "Fix", "default": True, "category": "optional"}],
        "target_files": [{"path": "Virtual Families 2.exe", "sha256": hashlib.sha256(original).hexdigest(),
                          "size": len(original)}],
        "patches": [],
        "asset_patches": [{"file_path": "other.txt", "source_path": "payload/other.txt",
                           "source_sha256": hashlib.sha256(b"other").hexdigest(), "source_size": 5,
                           "overwrite_existing": True, "allow_missing_target": True}],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return game, path


def _apply(*argv):
    args = patcher.build_parser().parse_args(["apply", *argv])
    assert args.func(args) == 0


def test_an_apply_writes_the_default_and_keeps_a_picked_folder(tmp_path):
    game, manifest = _bundle(tmp_path)
    choice = game / sf.PATCHER_FOLDER / "Save Folder.txt"
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest))
    assert choice.read_bytes() == f"{sf.CHOICE_COMMENT}\r\nversion=1\r\nfolder=\r\n".encode("utf-8")
    picked = tmp_path / "My Saves"
    exe = next(p.name for p in game.glob("*.exe"))
    sf.write_choice(game, exe, picked, documents=tmp_path / "Documents")
    kept = choice.read_bytes()
    _apply("--game-dir", str(game), "--output-dir", str(game), "--manifest", str(manifest))
    assert choice.read_bytes() == kept and sf.picked_folder(game) == picked
    _apply("--output-dir", str(game), "--manifest", str(manifest))                    # reconfiguring
    assert choice.read_bytes() == kept


def test_the_choice_helpers(tmp_path):
    out = tmp_path / "copy"
    assert patcher.read_save_folder_choice(None) == (False, None)
    assert patcher.read_save_folder_choice(out) == (False, None)
    log: list = []
    patcher.write_save_folder_choice(out, "Game.v2.exe", (True, tmp_path / "S"), log)
    assert sf.read_choice(out) == tmp_path / "S" / "LDW" / "Game"                       # the first dot
    assert patcher.read_save_folder_choice(out) == (True, tmp_path / "S")
    assert log[-1]["kind"] == "save_folder_choice" and log[-1]["status"] == "kept"
    assert patcher.save_folder_choice_path() == "Virtual Families 2 Patcher Files/Save Folder.txt"


# ===================================================================== the native side
def _code_only(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return re.sub(r'L?"(?:[^"\\\n]|\\.)*"', '""', text)


DOCUMENTS_APIS = re.compile(r"\b(SHGetSpecialFolderPath[AW]?|SHGetFolderPath[AW]?|SHGetKnownFolderPath)\s*\(")


def test_no_native_source_but_the_resolver_asks_windows_for_documents():
    callers = set()
    for path in NATIVE.rglob("*"):
        if path.suffix.lower() in (".c", ".cpp", ".h", ".inc") and path.is_file():
            if DOCUMENTS_APIS.search(_code_only(path.read_text(encoding="utf-8", errors="replace"))):
                callers.add(path.relative_to(NATIVE).as_posix())
    # the harness calls the game's import on purpose: it is what the hook answers
    assert callers == {"common/save_folder.h", "b200savefolder/save_folder_harness.cpp"}, callers
    for rel in ("b200gamelog/b200gamelog.cpp", "b200customevents/b200customevents_writer.inc"):
        text = (NATIVE / rel).read_text(encoding="utf-8")
        assert '#include "../common/save_folder.h"' in text and "vf_save_folder_w(" in _code_only(text), rel


def test_the_loader_is_first_and_unconditional():
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    wrapper = gen[gen.index('extern "C" void *__cdecl VF2GameStateGetAfterTimeControlsLoad() {'):]
    wrapper = wrapper[:wrapper.index("return theGameState::Get();")]
    body = wrapper[wrapper.index("tried = true;") + len("tried = true;"):]
    first = re.search(r"\b(VF2Load\w+)\(\);", body)
    assert first.group(1) == "VF2LoadSaveFolderDll" and body.count("VF2LoadSaveFolderDll();") == 1
    assert body.index("VF2LoadSaveFolderDll();") < body.index("if (gVF2GameLog == 1)")
    assert not re.search(r"if \([^)]*\)\s*VF2LoadSaveFolderDll", body)                  # no byte, no condition
    for needle in ('SAVE_FOLDER_DLL_NAME = "vf2savefolder_b200.dll"', '"__VF2_SAVE_FOLDER_RELATIVE_PATH__"',
                   'GetProcAddress(module, "B200SaveFolder_Startup")', "patch_save_folder_manifest(manifest)"):
        assert needle in gen, needle
    assert gen.index("patch_save_folder_manifest(manifest)\n") < gen.index("patch_game_log_manifest(manifest)\n")
    dll = (NATIVE / "b200savefolder" / "b200savefolder.cpp").read_text(encoding="utf-8")
    header = (NATIVE / "common" / "save_folder.h").read_text(encoding="utf-8")
    assert 'L"vf2savefolder_b200.dll"' in header and '"B200SaveFolder_SaveRoot"' in header
    assert 'L"Save Folder.txt"' in header
    for needle in ("B200SaveFolder_Startup()", "B200SaveFolder_SaveRoot(wchar_t *out, int cap)",
                   '"SHELL32.dll", "SHGetSpecialFolderPathA"', "(csidl & 0xFF) == CSIDL_PERSONAL",
                   "GetShortPathNameW", "WC_NO_BEST_FIT_CHARS"):
        assert needle in dll, needle
    # the executable file is never written: only its import table in memory
    code = _code_only(dll)
    assert "WriteProcessMemory" not in code and code.count("VirtualProtect(") == 2
    assert not re.search(r"0x4[0-9A-Fa-f]{5}\b", code)                                 # no game address


def test_the_generator_manifest():
    import patch_mobile_furniture_pack as G
    manifest = {"TimeControls": {}}
    G.patch_save_folder_manifest(manifest)
    entry = manifest["SaveFolder"]
    assert entry["companion_dll"] == "vf2savefolder_b200.dll" and entry["choice_file"] == "Save Folder.txt"
    assert "runtime_flag" not in entry and "offline_patcher_setting" not in entry
    with pytest.raises(RuntimeError):
        G.patch_save_folder_manifest({})


def test_the_exporter_ships_the_dll_with_every_patched_executable(tmp_path, monkeypatch):
    import export_offline_patch_bundle as X
    assert X.save_folder_asset_patches(tmp_path, None, {}) == []         # a build without the loader: nothing
    contract = {"SaveFolder": {"companion_dll": X.SAVE_FOLDER_DLL_NAME}}
    with pytest.raises(ValueError, match="--save-folder-dll"):
        X.save_folder_asset_patches(tmp_path, None, contract)
    wrong = tmp_path / "other.dll"
    wrong.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.save_folder_asset_patches(tmp_path, wrong, contract)
    dll = tmp_path / "in" / X.SAVE_FOLDER_DLL_NAME
    dll.parent.mkdir()
    dll.write_bytes(b"MZ B200SaveFolder_Startup B200SaveFolder_SaveRoot")
    monkeypatch.setattr(X, "require_vf2_pe32_x86", lambda path, label: None)
    records = X.save_folder_asset_patches(tmp_path / "bundle", dll, contract)
    assert [r["file_path"] for r in records] == ["Virtual Families 2 Patcher Files/vf2savefolder_b200.dll"]
    assert records[0]["requires"] == ["core_executable"] and records[0]["remove_when_disabled"] is True
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--save-folder-dll", args.save_folder_dll)' in rel and "vf2savefolder_b200.dll" in rel
    assert '"build_b200savefolder.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert "vf2_save_folder.py" in X.GUI_TOOL_FILES
    import verify_offline_bundle_zip as V
    assert "vf2_save_folder.py" in V.REQUIRED_RUNNERS


def test_every_matrix_executable_asks_windows_for_documents_in_one_place():
    found = sorted(Path(p) for p in glob.glob(MATRIX_GLOB)) if MATRIX_GLOB else []
    if not found:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set to the matrix executables")
    pefile = pytest.importorskip("pefile")
    for exe in found:
        pe = pefile.PE(str(exe))
        slots = [imp.address for entry in pe.DIRECTORY_ENTRY_IMPORT if entry.dll.decode().casefold() == "shell32.dll"
                 for imp in entry.imports if imp.name == b"SHGetSpecialFolderPathA"]
        assert len(slots) == 1, exe
        image = pe.get_memory_mapped_image()
        calls = [m.start() for m in re.finditer(re.escape(b"\xff\x15" + slots[0].to_bytes(4, "little")), image)]
        assert len(calls) == 1, (exe, len(calls))                    # MakePath, its only caller
        before = image[calls[0] - 12:calls[0]]
        assert before.endswith(b"\x6a\x00") and b"\x6a\x01\x6a\x05" in before, exe   # (0, buf, CSIDL_PERSONAL, 1)


# ===================================================================== built
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("savefolder_build")
    run = subprocess.run(["cmd.exe", "/c", str(NATIVE / "build_b200savefolder.bat"), "test"],
                         capture_output=True, text=True,
                         env={**os.environ, "VF2_VCVARS32": VCVARS, "VF2_SAVEFOLDER_BUILD_DIR": str(out)})
    assert run.returncode == 0, run.stdout + run.stderr
    return out


def test_the_dll_exports_its_two_functions(built):
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(built / "vf2savefolder_b200.dll"))
    assert {e.name for e in pe.DIRECTORY_ENTRY_EXPORT.symbols} == {b"B200SaveFolder_Startup",
                                                                     b"B200SaveFolder_SaveRoot"}
    assert pe.FILE_HEADER.Machine == 0x14C


def _harness(built, folder: Path, name="save_folder_harness.exe", *args):
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / name
    shutil.copy2(built / "save_folder_harness.exe", exe)
    r = subprocess.run([str(exe), *args], capture_output=True, timeout=120, cwd=folder)
    out = r.stdout.decode("utf-8", errors="replace")
    assert r.returncode == 0 and "FAIL" not in out, out
    return out


def test_the_native_reader(built, tmp_path):
    out = _harness(built, tmp_path, "save_folder_harness.exe", "parse", str(tmp_path))
    assert re.search(r"== (\d+) check\(s\), 0 failure\(s\) ==", out) and int(re.search(r"== (\d+)", out).group(1)) >= 20
    assert "STEM Fam\r\n" in _harness(built, tmp_path / "stem", "Fam.Ily.Game.exe", "stem")


def test_the_hook_answers_documents_with_the_picked_folder(built, tmp_path):
    picked = tmp_path / "picked here" / "deep"
    (tmp_path / "Save Folder.txt").write_text(f"; x\nversion=1\nfolder={picked}\\LDW\\save_folder_harness\n",
                                              encoding="utf-8")
    out = _harness(built, tmp_path, "save_folder_harness.exe", "hook")
    assert "STARTUP 1" in out and f"PERSONAL 1 {picked}\r\n" in out and f"SAVEROOT {len(str(picked))} {picked}" in out
    assert f"SAVEFOLDER {picked}\\LDW\\save_folder_harness" in out and picked.is_dir()
    assert "a missing folder is made again" in out
    assert re.search(r"APPDATA 1 (?!" + re.escape(str(picked)) + ")", out)              # other questions: Windows
    log = (tmp_path / "vf2savefolder.log").read_bytes().decode("utf-8")
    assert log == f"Save folder (picked in the patcher): {picked}\r\n"


def test_a_name_outside_the_code_page_is_given_by_its_short_name(built, tmp_path):
    picked = tmp_path / "存档"
    (tmp_path / "Save Folder.txt").write_text(f"version=1\nfolder={picked}\\LDW\\save_folder_harness\n",
                                              encoding="utf-8")
    out = _harness(built, tmp_path, "save_folder_harness.exe", "hook")
    if "STARTUP 0" in out:
        pytest.skip("this volume makes no short names")
    personal = re.search(r"PERSONAL 1 (.*)\r\n", out).group(1)
    assert personal != str(picked) and "~" in personal and f"SAVEROOT {len(str(picked))} {picked}" in out


def test_without_a_choice_the_game_is_the_stock_game(built, tmp_path):
    out = _harness(built, tmp_path, "save_folder_harness.exe", "hook")
    assert "STARTUP 0" in out and "SAVEROOT 0 " in out
    assert (tmp_path / "vf2savefolder.log").read_bytes() == b"Save folder: Documents (the default)\r\n"


def test_a_folder_that_cannot_be_made_is_documents(built, tmp_path):
    blocker = tmp_path / "a file"
    blocker.write_bytes(b"")
    (tmp_path / "Save Folder.txt").write_text(f"version=1\nfolder={blocker}\\x\\LDW\\save_folder_harness\n",
                                              encoding="utf-8")
    out = _harness(built, tmp_path, "save_folder_harness.exe", "hook")
    assert "STARTUP 0" in out and "SAVEROOT 0 " in out
    assert "cannot be made now" in (tmp_path / "vf2savefolder.log").read_text(encoding="utf-8")


# ===================================================================== the Save Folder window
class _NoGame:
    def __init__(self, running=()):
        self.running = list(running)

    def find_game(self, name):
        return self.running


@pytest.fixture
def app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception as exc:
        pytest.skip(f"no display available for Tk ({exc})")
    root.withdraw()
    import offline_vf2_patcher_gui as gui
    the_app = gui.VF2PatcherGUI(root)
    docs = tmp_path / "Documents"
    monkeypatch.setattr(sb, "documents_folder", lambda: docs)
    monkeypatch.setattr(sb, "WindowsProcesses", lambda: _NoGame())
    told = {"info": [], "error": [], "ask": []}
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *a, **k: told["info"].append(a))
    monkeypatch.setattr(gui.messagebox, "showerror", lambda *a, **k: told["error"].append(a))
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: told["ask"].append(a) or True)
    the_app._run_with_wait = lambda message, work, keep_open=False: work()
    the_app._told = told
    the_app._docs = docs
    yield the_app
    root.destroy()


def test_the_save_folder_window(app, tmp_path, monkeypatch):
    """One test (one Tk window per test file run: a second Tk in one process can fail to start)."""
    import vf2_tools_gui as tools
    game = _copy(tmp_path)
    old = app._docs / "LDW" / STEM
    _tree(old, {"Virtual Families 21.ldw": b"one"})
    app.output_dir_var.set("")
    assert app.save_folder() is None and app._told["info"][-1][1] == tools.SAVE_FOLDER_NO_COPY
    app.output_dir_var.set(str(game))
    # refused while the game runs, and for a folder the game cannot use: nothing changes
    monkeypatch.setattr(sb, "WindowsProcesses", lambda: _NoGame([(1, EXE)]))
    dialog = app.save_folder()
    dialog._vf2_choice.set("picked")
    dialog._vf2_folder.set(str(tmp_path / "Saves"))
    dialog._vf2_save()
    assert f"{EXE} is running" in app._told["error"][-1][1] and sf.read_choice(game) is None
    monkeypatch.setattr(sb, "WindowsProcesses", lambda: _NoGame())
    dialog._vf2_folder.set(str(game / "inside"))
    dialog._vf2_save()
    assert "inside the game's own folder" in app._told["error"][-1][1] and sf.read_choice(game) is None
    assert not app._told["ask"] and not (game / sf.PATCHER_FOLDER / sf.CHOICE_FILE).exists()
    dialog.destroy()
    # saved, then the saves copied (Yes)
    dialog = app.save_folder()
    assert dialog.title() == "Save Folder" and dialog._vf2_choice.get() == "default"
    assert dialog._vf2_line.get() == f"The game will keep its saves in {old}."
    picked = tmp_path / "My Saves"
    dialog._vf2_choice.set("picked")
    dialog._vf2_folder.set(str(picked))
    assert dialog._vf2_line.get() == f"The game will keep its saves in {picked / 'LDW' / STEM}."
    dialog._vf2_save()
    assert sf.picked_folder(game) == picked
    question = app._told["ask"][-1][1]
    assert question.startswith(tools.SAVE_FOLDER_COPY_QUESTION) and f"From: {old}" in question
    assert (picked / "LDW" / STEM / "Virtual Families 21.ldw").read_bytes() == b"one"
    assert (old / "Virtual Families 21.ldw").read_bytes() == b"one"                    # the original stays
    assert "copied 1 file(s)" in app.status_var.get()