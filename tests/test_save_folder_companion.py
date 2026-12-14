"""Custom Save Folder: the Virtual Villagers patcher's companion, copied byte for byte (the owner, 2026-12-11: "all
patchers MUST use the SAME APPROACH!"), as the Virtual Families 1 patcher's, and every executable's loader starting it
first, only when a folder is picked. Nothing here builds or loads a DLL."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "work"))
import vf2_save_folder as sf  # noqa: E402

RECORD = json.loads((ROOT / "data" / "save_folder_source.json").read_text(encoding="utf-8"))
NATIVE = ROOT / "runtime" / "native"
GENERATOR = ROOT / "work" / "patch_mobile_furniture_pack.py"


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_the_companion_is_the_virtual_villagers_copy_byte_for_byte():
    folder = ROOT / RECORD["folder"]
    assert sorted(p.name for p in folder.iterdir()) == sorted(RECORD["files"])
    for name, pins in RECORD["files"].items():
        data = (folder / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], name
        assert _git_blob(data) == pins["git_blob"], name
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["dll"] == sf.COMPANION == "VF2 Save Folder.dll"
    assert "runtime/native/vvfp_save_folder/** -text" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_the_copy_reads_the_choice_file_this_patcher_writes():
    """save_root.h names its files after the DLL and reads version=1 / folder=<root>: the patcher's names match."""
    header = (ROOT / RECORD["folder"] / "save_root.h").read_text(encoding="utf-8")
    assert "version" in header and "folder" in header
    assert sf.CHOICE_FILE == Path(sf.COMPANION).stem + ".txt"
    assert sf.LOG_FILE == Path(sf.COMPANION).stem + " Log.txt"
    definition = (ROOT / RECORD["folder"] / "vvfp_save_folder.def").read_text(encoding="utf-8")
    assert "VvfpStartup" in definition


def _function(gen: str, head: str) -> str:
    body = gen[gen.index(head):]
    return body[:body.index("\n}\n")]


def test_every_executable_starts_it_before_winmain_and_only_with_a_choice_file():
    """As the Virtual Villagers patcher's startup stub: the C runtime enters the helper's WinMain, which starts the
    companion and then calls the game's own WinMain (main.obj's, renamed), so it runs before any game code asks for
    Documents. The theGame::Init wrapper no longer loads it."""
    gen = GENERATOR.read_text(encoding="utf-8").replace("\r\n", "\n")
    winmain = _function(gen, 'extern "C" int __stdcall WinMain(void *instance, void *previous, char *commandLine, int show) {')
    calls = re.findall(r"\b(\w+)\(", winmain.split("{", 1)[1])
    assert calls == ["VF2LoadSaveFolderDll", "VF2StockWinMain"], calls
    assert "return VF2StockWinMain(instance, previous, commandLine, show);" in winmain
    assert 'SAVE_FOLDER_WINMAIN = "_WinMain@16"' in gen and 'SAVE_FOLDER_STOCK_WINMAIN = "_VF2StockWinMain@16"' in gen
    assert "    patch_save_folder_winmain(manifest)\n    patch_save_folder_manifest(manifest)\n" in gen
    wrapper = _function(gen, 'extern "C" void *__cdecl VF2GameStateGetAfterTimeControlsLoad() {')
    assert "VF2LoadSaveFolderDll" not in wrapper
    assert gen.count("VF2LoadSaveFolderDll();") == 1
    loader = _function(gen, "static void VF2LoadSaveFolderDll() {")
    assert (loader.index('"__VF2_SAVE_FOLDER_CHOICE_PATH__"') < loader.index("GetFileAttributesW(path)")
            < loader.index('"__VF2_SAVE_FOLDER_DLL_PATH__"') < loader.index("LoadLibraryW(path)"))
    assert '"VvfpStartup"' in loader and "__stdcall" in loader and "startup(0, 0)" in loader
    for needle in ('SAVE_FOLDER_DLL_NAME = "VF2 Save Folder.dll"', 'SAVE_FOLDER_CHOICE_NAME = "VF2 Save Folder.txt"',
                   'SAVE_FOLDER_STARTUP = "VvfpStartup"'):
        assert needle in gen, needle
    assert gen.count('"__VF2_SAVE_FOLDER_CHOICE_PATH__"') == 2 and gen.count('"__VF2_SAVE_FOLDER_DLL_PATH__"') == 2


def test_the_winmain_rename(tmp_path, monkeypatch):
    """main.obj's WinMain becomes VF2StockWinMain (still defined, same section); no _WinMain@16 is left in it."""
    import pytest
    import shutil
    import patch_mobile_furniture_pack as G
    from coff_patch import CoffObject
    stock = ROOT / "work" / "desktop_obj_files" / "main.obj"
    if not stock.exists():
        pytest.skip("the game's desktop objects are not in this checkout")
    shutil.copy(stock, tmp_path / "main.obj")
    monkeypatch.setattr(G, "PATCHED", tmp_path)
    before = CoffObject(tmp_path / "main.obj").symbol("_WinMain@16")
    G.patch_save_folder_winmain({})
    after = CoffObject(tmp_path / "main.obj")
    assert "_WinMain@16" not in after.symbol_by_name
    renamed = after.symbol("_VF2StockWinMain@16")
    assert (renamed.section, renamed.value) == (before.section, before.value)
    with pytest.raises(RuntimeError):
        G.patch_save_folder_winmain({})


def test_the_generator_manifest():
    import patch_mobile_furniture_pack as G
    manifest = {"TimeControls": {}}
    G.patch_save_folder_manifest(manifest)
    entry = manifest["SaveFolder"]
    assert entry["companion_dll"] == sf.COMPANION and entry["choice_file"] == sf.CHOICE_FILE
    assert entry["startup_export"] == "VvfpStartup"
    assert "runtime_flag" not in entry and "offline_patcher_setting" not in entry


def test_the_exporter_ships_it_with_every_patch(tmp_path, monkeypatch):
    import pytest
    import export_offline_patch_bundle as X
    assert X.save_folder_asset_patches(tmp_path, None, {}) == []         # a build without the loader: nothing
    contract = {"SaveFolder": {"companion_dll": X.SAVE_FOLDER_DLL_NAME}}
    with pytest.raises(ValueError, match="--save-folder-companion"):
        X.save_folder_asset_patches(tmp_path, None, contract)
    dll = tmp_path / "in" / X.SAVE_FOLDER_DLL_NAME
    dll.parent.mkdir()
    dll.write_bytes(b"MZ VvfpStartup")
    monkeypatch.setattr(X, "require_vf2_pe32_x86", lambda path, label: None)
    records = X.save_folder_asset_patches(tmp_path / "bundle", dll, contract)
    assert [r["file_path"] for r in records] == ["Virtual Families 2 Patcher Files/VF2 Save Folder.dll"]
    assert records[0]["requires"] == []                                  # no setting needs it: every patch
    import verify_offline_bundle_zip as V
    assert V._requires(records[0], "save folder record") == []           # the release gate accepts it
    import offline_vf2_patcher as P
    assert P.record_requires(records[0], "save folder record") == ()     # the patcher applies it with every patch
    assert P.record_is_active(P.record_requires(records[0], "r"), set())
    rel = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--save-folder-companion", args.save_folder_companion)' in rel and "VF2 Save Folder.dll" in rel
    assert '"build_save_folder.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    for name in ("vf2_save_folder.py", "vf2_save_folder_window.py", "vf2_long_paths.py"):
        assert name in X.GUI_TOOL_FILES
        import verify_offline_bundle_zip as V
        assert name in V.REQUIRED_RUNNERS


def test_no_old_design_is_left():
    assert not (NATIVE / "b200savefolder").exists() and not (NATIVE / "build_b200savefolder.bat").exists()
    for path in list(NATIVE.rglob("*")) + [GENERATOR, ROOT / "work" / "export_offline_patch_bundle.py"]:
        if path.suffix in (".c", ".cpp", ".h", ".inc", ".py", ".bat") and "vvfp_save_folder" not in path.parts:
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "B200SaveFolder" not in text and "vf2savefolder_b200" not in text, path


def test_the_build_script_builds_the_copy_under_this_patchers_name():
    script = (NATIVE / "build_save_folder.bat").read_text(encoding="utf-8")
    assert r"vvfp_save_folder\vvfp_save_folder.c" in script
    assert r"vvfp_save_folder\vvfp_save_folder.def" in script
    assert "VF2 Save Folder.dll" in script and "/OUT:" in script


def test_the_native_save_folder_cuts_the_name_at_the_first_dot():
    header = (NATIVE / "common" / "save_folder.h").read_text(encoding="utf-8")
    assert "name[i] != L'.'" in header and "CSIDL_PERSONAL" in header
    assert "SaveRoot" not in header and "Save Folder.txt" not in header           # no choice is read here
    for rel in ("b200gamelog/b200gamelog.cpp", "b200customevents/b200customevents_writer.inc"):
        text = (NATIVE / rel).read_text(encoding="utf-8")
        assert '#include "../common/save_folder.h"' in text and "vf_save_folder_w(" in text, rel

def test_every_dll_the_release_ships_is_built_with_warnings_as_errors():
    """Every DLL a build script makes (cl ... /LD) is compiled at /W4 /WX, as the patcher's other DLLs are; a harness
    .exe is a test tool and not held to it. The Custom Save Folder's script was the one without them."""
    scripts = sorted(NATIVE.glob("build_*.bat"))
    assert any(p.name == "build_save_folder.bat" for p in scripts)
    for script in scripts:
        for line in script.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if words[:1] == ["cl"] and "/LD" in words:
                assert "/W4" in words and "/WX" in words, script.name + ": " + line
