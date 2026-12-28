"""Custom Stuff: Your Own Likes and Dislikes (vf2_custom_stuff.py's likes, the window's tab, vf2likes_b200.dll).

* The rules: which words are kept, their effects, the game's copy, a newly unzipped patcher.
* The window's Likes and Dislikes tab, on Tk (skipped without a screen).
* The DLL (with Visual Studio): built with /W4 /WX, and custom_likes_harness.exe, a stand-in game over the same source:
  the odds, no word or stand-in twice, renames, Next Generation, Revive, unborn babies, twins, other saves, restarts.
* The executables themselves (VF2_B200_MATRIX_GLOB or VF2_B200_CORE_EXE): each place the DLL hooks is found exactly once,
  and the words that do something -- the likes and dislikes asked for by a fixed number and by the action table InitAI
  fills (run in an emulator).
* The file beside the save: carried by a rename, read by the Game Mechanics window's Family members.
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_custom_stuff as cs  # noqa: E402
import vf2_game_mechanics_family as fam  # noqa: E402
import vf2_looks_files as lf  # noqa: E402

DLL = "vf2likes_b200.dll"
STARTUP = "B200Likes_Startup"
SOURCE = ROOT / "runtime" / "native" / "b200likes" / "b200likes.cpp"
# Change both patchers' copies together, and this in both.
SHARED_SHA256 = {
    "custom_likes.h": "86df756942e7a695e00aa30b8f45086a55dde6ae1dd23d0f07342293d9d7b167",
    "custom_likes_harness.cpp": "e741d553c5bd4871e3b5260b59e6e77a83be9af0dff4c320879d272b3cd48e4d",
}


def test_the_shared_source_is_the_pinned_one():
    for name, sha in SHARED_SHA256.items():
        assert hashlib.sha256((ROOT / "runtime/native/shared" / name).read_bytes()).hexdigest() == sha, name


def carriers() -> list[int]:
    return [int(n) for n in re.search(r"#define CL_CARRIERS \{([^}]*)\}", SOURCE.read_text("utf-8"))[1].split(",")]


# ---- the rules

def test_the_words_with_an_effect_and_the_stand_ins_never_meet():
    assert len(set(carriers())) == len(carriers()) >= 7             # 3 likes, 3 dislikes and one to spare
    assert not set(carriers()) & set(cs.LIKE_EFFECTS)
    assert list(cs.LIKE_EFFECTS) == sorted(set(cs.LIKE_EFFECTS)) and cs.LIKE_EFFECTS[-1] < len(fam.LIKE_WORDS)
    words = int(re.search(r"#define CL_GAME_WORDS (\d+)", SOURCE.read_text("utf-8"))[1])
    assert words == len(fam.LIKE_WORDS) > max(carriers())
    assert cs.effect_words()["running"] == fam.LIKE_WORDS.index("running")


@pytest.mark.parametrize("line, problem", [
    ("board games", ""), ("José's café", ""), ("sixteen letters!", ""), ("racing = running", ""),
    ("racing = RUNNING", ""), ("racing=running", ""), ("XVI", ""),
    ("seventeen letters", "longer"), ("a,b", "comma"), ("50%", "%"), ("a\tb", "tab"), ("Аня", "fonts"),
    ("€uros", "fonts"), ("Ã©x", "fonts"), ("racing = green", "effect"), ("racing = flying", "effect"),
    ("a = b = c", "more than one"), ("= running", "empty"), ("Running", "already"),
])
def test_a_like_is_kept_or_refused_with_the_reason(line, problem):
    checked, = cs.check_entries("likes", line)
    assert (problem in checked.problem) if problem else checked.ok, checked


def test_the_players_list_and_the_games_copy(tmp_path):
    text = "# mine\nracing = running\nold maps\nRacing\n"
    assert [c.ok for c in cs.check_entries("likes", text)] == [True, True, False]
    assert cs.kept_entries("likes", text) == ["racing = running", "old maps"]
    assert cs.game_entries("likes", text) == ["racing = 29", "old maps"]
    root, game = tmp_path / "library", tmp_path / "game"
    files = game / cs.PATCHER_FILES
    files.mkdir(parents=True)
    cs.write_library("likes", text, root)
    cs.write_library("male", "Zorin\n", root)
    assert cs.apply_library(game, root) is None
    (files / DLL).write_bytes(b"")
    assert cs.patched_copies([game]) == [game.resolve()]
    cs.apply_library(game, root)
    copy = game / cs.game_file("likes")
    assert copy.read_text("utf-8").splitlines()[1:] == ["racing = 29", "old maps"]
    assert not (game / cs.game_file("male")).exists()               # that row is off: its list is not the game's
    cs.adopt_names([game], tmp_path / "new")                        # a newly unzipped patcher: with the effect's word
    assert cs.read_library("likes", tmp_path / "new") == "racing = running\nold maps\n"
    assert cs.setting_kinds({"custom_likes"}) == ("likes",) and cs.setting_kinds({"custom_names"}) == cs.NAME_KINDS
    assert cs.setting_kinds({"custom_likes", "custom_names"}) == cs.KINDS and not cs.setting_kinds(set())


# ---- the window

@pytest.fixture(scope="module")
def root():
    tk = pytest.importorskip("tkinter")
    for attempt in range(3):
        try:
            made = tk.Tk()
            break
        except tk.TclError as exc:              # several workers starting Tk at once can miss its own files
            if attempt == 2:
                pytest.skip(f"no screen: {exc}")
            time.sleep(0.5)
    made.withdraw()
    yield made
    made.destroy()


def test_the_window_gives_the_selected_lines_an_effect(tmp_path, root):
    import vf2_custom_stuff_window as win
    top = win.open_custom_stuff(root, [], tmp_path)
    window = top.custom_stuff
    text = window.editors["likes"]
    text.insert("1.0", "# mine\nracing\nold maps\n\nkites\n")

    def choose(effect):
        window.effect_box.set(effect)
        window.set_effect()
    text.mark_set("insert", "2.3")
    choose("running")
    assert window.text_of("likes") == "# mine\nracing = running\nold maps\n\nkites\n"
    window.show_effect()
    assert window.effect_box.get() == "running"
    text.tag_add("sel", "1.0", "4.0")                               # up to the start of line 4: lines 1 to 3
    choose("dancing")
    assert window.text_of("likes") == "# mine\nracing = dancing\nold maps = dancing\n\nkites\n"
    choose(window.no_effect)
    assert window.text_of("likes") == "# mine\nracing\nold maps\n\nkites\n"
    text.tag_remove("sel", "1.0", "end")
    text.mark_set("insert", "5.0")
    window.show_effect()
    assert window.effect_box.get() == window.no_effect
    choose("fish")
    assert window.save() and cs.kept_entries("likes", cs.read_library("likes", tmp_path)) == [
        "racing", "old maps", "kites = fish"]
    top.destroy()


# ---- the DLL

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    vcvars = Path(r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat")
    if os.name != "nt" or not vcvars.is_file():
        pytest.skip("needs the MSVC toolchain (vcvars32.bat) on Windows")
    out = tmp_path_factory.mktemp("custom_likes")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "runtime" / "native" / "build_b200likes.bat"), "harness"], capture_output=True,
                       text=True, env=dict(os.environ, VF2_CUSTOM_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def test_the_companion_against_a_stand_in_game(built, tmp_path):
    r = subprocess.run([str(built / "custom_likes_harness.exe"), str(tmp_path) + "\\"], capture_output=True, text=True,
                       errors="replace", timeout=120)
    assert r.returncode == 0 and "custom likes: ok" in r.stdout, r.stdout[-1500:]
    assert STARTUP.encode() in (built / DLL).read_bytes()


# ---- the executables

def executables() -> list[Path]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    core = os.environ.get("VF2_B200_CORE_EXE")
    found = [Path(p) for p in sorted(glob.glob(pattern))] if pattern else [Path(core)] if core else []
    return [p for p in found if p.is_file()]


def pattern_of(name: str) -> re.Pattern:
    text = SOURCE.read_text("utf-8").split(f"{name}[] =", 1)[1].split(";", 1)[0]
    parts = "".join(re.findall(r'"([^"]*)"', text)).split()
    return re.compile(b"".join(b"." if p == "??" else re.escape(bytes.fromhex(p)) for p in parts), re.DOTALL)


def test_the_places_the_dll_hooks_and_the_words_that_do_something():
    """Each pattern is in each executable exactly once, the call picks with the routine found, cs.LIKE_EFFECTS is every
    word number the game asks for, and no stand-in is among them, nor among the two likes the game itself can give
    someone later (jokes, 36, which nothing asks for, and 109)."""
    exes = executables()
    if not exes:
        pytest.skip("neither VF2_B200_MATRIX_GLOB nor VF2_B200_CORE_EXE is set")
    pefile = pytest.importorskip("pefile")
    unicorn = pytest.importorskip("unicorn")
    from unicorn import x86_const as x86
    for exe in exes:
        pe = pefile.PE(str(exe), fast_load=True)
        base, image = pe.OPTIONAL_HEADER.ImageBase, bytes(pe.get_memory_mapped_image())

        def target(call: int) -> int:
            assert image[call] == 0xE8, exe.name
            return call + 5 + struct.unpack_from("<i", image, call + 1)[0]
        at = {}
        for name in ("kLikesText", "kDislikesText", "kLikesPick", "kDislikesPick", "kInitCall", "kTwinCopy"):
            found = [m.start() for m in pattern_of(name).finditer(image)]
            assert len(found) == 1, (exe.name, name, found)
            at[name] = found[0]
        pick = at["kDislikesPick"]
        assert target(at["kInitCall"] + 0xC) == pick and target(at["kInitCall"]) < len(image)
        assert image[at["kLikesPick"] + 4:at["kLikesPick"] + 6] == image[pick + 0x31:pick + 0x33] == bytes(
            [0x6A, len(fam.LIKE_WORDS) + 1]), exe.name
        twin = at["kTwinCopy"] - 0x88
        assert image[twin:twin + 3] == b"\x55\x8B\xEC", exe.name
        calls = [m.start() for m in re.finditer(rb"\xE8", image[:-4]) if target(m.start()) == twin]
        assert len(calls) == 1 and image[calls[0] - 2:calls[0]] == b"\x03\xC8", (exe.name, calls)
        contains, random = target(pick + 0x41), target(pick + 0x18)
        asked = set()
        for m in re.finditer(rb"(?=\x6A(.).{0,8}?\xE8)", image, re.DOTALL):    # push n; ...; call Contains
            call = image.index(b"\xE8", m.start() + 2)
            if call + 5 <= len(image) and target(call) == contains:
                asked.add(m[1][0])
        assert {29, 38, 39, 40, 74} <= asked, (exe.name, sorted(asked))
        # CVillager::InitAI: its loop over the actions' records of D0h bytes at +6BB8h
        loop = [m.start() for m in re.finditer(re.escape(bytes.fromhex("69F3D00000008B4DFC899C06B86B0000")), image)]
        assert len(loop) == 1, exe.name
        init_ai = image.rindex(b"\x55\x8B\xEC", 0, loop[0])
        assert loop[0] - init_ai == 0x10, exe.name
        mu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_32)
        mu.mem_map(base, (len(image) + 0xFFFF) & ~0xFFFF)
        mu.mem_write(base, image)
        mu.mem_write(base + random, b"\x31\xC0\xC3")
        mu.mem_map(0x10000000, 0x100000)
        mu.mem_map(0x20000000, 0x100000)
        mu.mem_map(0x30000000, 0x1000)
        mu.mem_write(0x200F0000, struct.pack("<I", 0x30000000))
        mu.reg_write(x86.UC_X86_REG_ESP, 0x200F0000)
        mu.reg_write(x86.UC_X86_REG_ECX, 0x10000000)
        mu.emu_start(base + init_ai, 0x30000000, count=4000000)
        rows = [struct.unpack("<2i", mu.mem_read(0x10000000 + 0x6BB8 + 0xB0 + 0xD0 * n, 8)) for n in range(0x1E0)]
        rows = [pair for pair in rows if pair != (-1, -1) and pair != (0, 0)]
        assert len(rows) > 100, exe.name
        asked |= {n for pair in rows for n in pair}
        asked = {n for n in asked if 0 <= n < len(fam.LIKE_WORDS)}
        assert not (asked | {36, 109}) & set(carriers()), (exe.name, sorted(asked & set(carriers())))
        assert asked == set(cs.LIKE_EFFECTS), (exe.name, sorted(asked ^ set(cs.LIKE_EFFECTS)))


# ---- the file beside the save

def text_of(name: bytes, slot: int = 3) -> bytes:
    return (b"VFP CUSTOM LIKES 1\r\nGame: VF2\r\nFounder: 416E6E\r\nFounder look: 1 3 4\r\n"
            b"P %d %s 1 W 1 29 726163696E67 W 2 8 4A6F73E9 L 0 7 8\r\nP -1 426F62 1 W 1 11 6B69746573 L 0 7 8\r\n"
            % (slot, name.hex().upper().encode()))


def test_a_rename_in_the_save_carries_the_words():
    kind, magic = lf.KINDS[-1]
    assert (kind, magic) == ("Custom Likes", "VFP CUSTOM LIKES 1")
    new = lf.rename_file(text_of(b"Bob"), magic, {(3, b"Bob"): b"Bob Lee"}, (b"Ann", b"Ann Lee"))
    assert new == text_of(b"Bob Lee").replace(b"Founder: 416E6E\r", b"Founder: 416E6E204C6565\r")


def test_the_family_page_shows_the_players_words(tmp_path, monkeypatch):
    monkeypatch.setattr(lf, "_names", lambda _data: ({3: b"Bob", 4: b"Cy"}, b"Ann"))
    p = lf.path(tmp_path, 2, "Custom Likes")
    p.parent.mkdir(parents=True)
    p.write_bytes(text_of(b"Bob"))
    own = lf.custom_likes(tmp_path, 2, b"")
    assert own == {3: {(1, 29): "racing", (2, 8): "José"}}
    assert fam.like_text((29, 3, -1), {29: "racing"}) == "racing, laundry"
    p.write_bytes(text_of(b"Bob", slot=4))                          # someone else is in that slot now
    assert lf.custom_likes(tmp_path, 2, b"") == {}
    monkeypatch.setattr(lf, "_names", lambda _data: ({4: b"Bob"}, b"Dee"))
    assert lf.custom_likes(tmp_path, 2, b"") == {} == lf.custom_likes(tmp_path, 1, b"")    # another family; no file


def package():
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle
    return export_offline_patch_bundle


def test_the_row_the_loader_and_the_package(tmp_path):
    X = package()
    row = next(r for r in X.SETTINGS if r["id"] == "custom_likes")
    assert row["label"] == "Custom Stuff: Your Own Likes and Dislikes" and row["default"] is True
    assert X.custom_likes_asset_patches(tmp_path, None, {}) == []           # no Outfit Pictures loader: no records
    with pytest.raises(ValueError, match="--custom-likes-dll"):
        X.custom_likes_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    outfits = (ROOT / "runtime" / "native" / "b200outfits" / "b200outfits.cpp").read_text("utf-8")
    assert f'StartFixCompanion(L"{DLL}", "{STARTUP}")' in outfits
    assert '"build_b200likes.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text("utf-8")
    assert "args.custom_likes_dll" in (ROOT / "work" / "export_release_bundle.py").read_text("utf-8")


def test_the_built_dll_is_packaged_with_its_setting(built, tmp_path):
    record, = package().custom_likes_asset_patches(tmp_path, built / DLL, {"OutfitPictures": {}})
    assert record["file_path"] == f"{cs.PATCHER_FILES}/{DLL}"
    assert record["requires"] == ["core_executable", "fix_vanilla_game_bugs", "custom_likes"]
    assert record["remove_when_disabled"] and (tmp_path / record["source_path"]).is_file()
