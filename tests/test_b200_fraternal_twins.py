"""Fraternal Twins/Triplets (setting fraternal_twins, off by default, on in Owner's Defaults; vf2twins_b200.dll,
runtime/native/b200twins/b200twins.cpp and runtime/native/shared/fraternal_twins.h, the same header as the Virtual
Families 1 Fun Patcher's).

The owner (2026-12-30), word for word: "can you build an optional Fraternal Twins/Triplets patch that makes them
possible? 50% chance for twins/triplet births to be fraternal instead of identical. for all 5 games, default on in
owner's defaults only", and for triplets, "all babies can be all identical or all fraternal or a mix."

* always: the setting, the presets, the loader, the package and the shared headers;
* with executables (VF2_B200_MATRIX_GLOB or VF2_B200_CORE_EXE): each place the DLL looks for is there exactly once;
* with VF2_VCVARS32 and VF2_KIDS_EXE too: the REAL compiled DLL installs itself on the REAL executable in unicorn, and
  the game's own code makes the babies (CVillager::Impregnate, the spawns, CVillager::Init and CVillager::InitTwin),
  at the link address and relocated.
"""
from __future__ import annotations

import collections
import glob
import hashlib
import os
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

SHARED = ROOT / "runtime" / "native" / "shared"
SOURCE = ROOT / "runtime" / "native" / "b200twins" / "b200twins.cpp"
DLL, STARTUP = "vf2twins_b200.dll", "B200Twins_Startup"
# the same files in both Virtual Families patchers (tests/test_fraternal_twins.py there)
SHARED_SHA256 = {"fraternal_twins.h": "a45fdbe73fbe9744c7d3633a10a896e7128d4d1fa34031154187caa3cb9fc063", "baby_alike.h": "a82826926cbb09f63ff627cbf92a4d3d9667301eaeccce91695f3244f99eaf3e"}
SEX, HEAD, BODY, LIKES, AGE, NAME, FERTILITY, CARRIED = 0x6A58, 0x6A80, 0x6A84, 0x1BC34, 0x6A54, 0x6A64, 0x6B40, 0x6B1C
MALE, FEMALE = 0, 1
STRINGS = (rb"\x55\x8B\xEC\x81\xEC\xD0\0\0\0\xA1....\x33\xC5\x89\x45\xFC\x53\x8B\xD9\xBA\x01\0\0\0\x57\x89\x9D....\xC7\x03\0\0\0\0"
           rb"\xC7\x43\x04\0\0\0\0")


def test_the_shared_headers_are_the_same_files_as_the_other_patchers():
    for name, sha in SHARED_SHA256.items():
        assert hashlib.sha256((SHARED / name).read_bytes()).hexdigest() == sha, name
        assert f"runtime/native/shared/{name} -text" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


# ===================================================================== the setting and the package
def package():
    import export_offline_patch_bundle
    return export_offline_patch_bundle


def test_the_setting_is_off_by_default_and_ticked_by_owners_defaults_only():
    row = next(r for r in package().SETTINGS if r["id"] == "fraternal_twins")
    assert row["label"] == "Fraternal Twins/Triplets" and row["default"] is False and row["category"] == "main"
    for folder in ("src", "work"):
        gui = (ROOT / folder / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
        assert '"fraternal_twins", "skin_tones", "change_sex_and_gender", "content_notes", "content_filters"}' in gui


def test_the_loader_and_the_package(tmp_path):
    X = package()
    assert X.fraternal_twins_asset_patches(tmp_path, None, {}) == []        # no Outfit Pictures loader: no records
    with pytest.raises(ValueError, match="--fraternal-twins-dll"):
        X.fraternal_twins_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    outfits = (ROOT / "runtime" / "native" / "b200outfits" / "b200outfits.cpp").read_text("utf-8")
    assert f'StartFixCompanion(L"{DLL}", "{STARTUP}")' in outfits
    assert '"build_b200twins.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text("utf-8")
    assert "args.fraternal_twins_dll" in (ROOT / "work" / "export_release_bundle.py").read_text("utf-8")


# ===================================================================== the executables
def executables() -> list[Path]:
    pattern, core = os.environ.get("VF2_B200_MATRIX_GLOB"), os.environ.get("VF2_B200_CORE_EXE")
    found = [Path(p) for p in sorted(glob.glob(pattern))] if pattern else [Path(core)] if core else []
    return [p for p in found if p.is_file()]


def test_each_place_is_in_every_executable_once():
    exes = executables()
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB or VF2_B200_CORE_EXE is not set")
    pefile = pytest.importorskip("pefile")
    pats = {n: b"".join(b"." if x == "??" else re.escape(bytes([int(x, 16)])) for x in text.split())
            for n, text in re.findall(r'static const char (k\w+)\[\] =\s*"([^"]+)"', SOURCE.read_text("utf-8"))}
    assert set(pats) == {"kFirst", "kSecond", "kThird", "kRoll", "kCopy"}
    for exe in exes:
        pe = pefile.PE(str(exe), fast_load=True)
        code = b"".join(s.get_data() for s in pe.sections if s.Characteristics & 0x20000000)
        at = {n: [m.start() for m in re.finditer(p, code, re.DOTALL)] for n, p in pats.items()}
        copies = at.pop("kCopy")                            # looked at only where the two calls go
        assert all(len(v) == 1 for v in at.values()), (exe.name, at)
        (roll,), (first,), (second,), (third,) = (at[n] for n in ("kRoll", "kFirst", "kSecond", "kThird"))
        assert roll < first < second < third < roll + 0x400

        def to(call):
            return call + 5 + struct.unpack_from("<i", code, call + 1)[0]
        assert to(second + 1) == to(third + 6) and to(second + 1) in copies, exe.name


# ===================================================================== the real code
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    vcvars = os.environ.get("VF2_VCVARS32")
    if os.name != "nt" or not vcvars or not Path(vcvars).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("twins")
    r = subprocess.run(["cmd.exe", "/c", str(ROOT / "runtime" / "native" / "build_b200twins.bat")], capture_output=True,
                       text=True, env=dict(os.environ, VF2_TWINS_BUILD_DIR=str(out)))
    assert r.returncode == 0, r.stdout + r.stderr
    return out / DLL


def test_the_built_dll_is_packaged_with_its_setting(built, tmp_path):
    record, = package().fraternal_twins_asset_patches(tmp_path, built, {"OutfitPictures": {}})
    assert record["requires"] == ["core_executable", "fix_vanilla_game_bugs", "fraternal_twins"]
    assert record["remove_when_disabled"] and (tmp_path / record["source_path"]).is_file()


@pytest.fixture(scope="module")
def world_class(built):
    exe = os.environ.get("VF2_KIDS_EXE")
    if not exe or not Path(exe).is_file():
        pytest.skip("VF2_KIDS_EXE is not set to an executable built from this repository")
    pytest.importorskip("unicorn")
    import b200_kids_scenarios as K

    class TwinsWorld(K.KidsWorld):
        """The real executable with this DLL. Every roll is random but the ones the DLL makes itself, which come from
        `ft` when it holds any."""

        def __init__(self, on=1, seed=1, delta=0):
            self.rng, self.ft, self.asked = random.Random(seed), [], []
            super().__init__(exe, str(built), delta, install=False)
            self.started = self.e.call(self.e.dll_export(STARTUP), ()) if on else 0
            self.start_family()

        def _native_scan(self):
            """The first step of the base class: the DLL's imports and the ones the game's own code needs here."""
            e = self.e

            def query(emu):                                 # MEMORY_BASIC_INFORMATION of the page: committed, code
                page = emu.arg(0) & ~0xFFF
                emu.write(emu.arg(1), struct.pack("<7I", page, page, 0x80, 0x1000, 0x1000, 0x20, 0x1000000))
                return 28, 12
            e.imports.update({"VirtualQuery": query, "FlushInstructionCache": lambda emu: (1, 12),
                              "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
                              "VirtualProtect": lambda emu: (emu.w32(emu.arg(3), 0x20), (1, 16))[1]})
            e.bind_exe_imports({"HeapAlloc": lambda emu: (emu.alloc(emu.arg(2)), 12), "HeapFree": lambda emu: (1, 12)})

        def _seams(self):
            e, imp = self.e, self.p("v_impregnate")
            e.seam_live(self.call_target(imp + 0x24), lambda emu: (self.villager(0), 0))        # GetMatriarch
            e.seam_live(self.call_target(imp + 0x31), lambda emu: (self.villager(1), 0))        # GetPatriarch
            e.seam_live(self.call_target(imp + 0x1A9), lambda emu: (0, 8))                      # an achievement
            e.seam_live(self.call_target(imp + 0xA3), self.random)
            # theStringManager's constructor (it reads the language file from the disk): names are then empty
            code = b"".join(raw for _, raw in self.code_before)
            at, = [m.start() for m in re.finditer(STRINGS, code, re.DOTALL)]
            assert len(self.code_before) == 1
            e.seam_live(self.code_before[0][0] + at, lambda emu: (emu.ecx, 0))
            # The two resets Init and InitTwin begin with (the villager's plans, path and animation; they need the house)
            twin = self.call_target(self.call_target(imp + 0x219) + 0x23)
            e.seam_live(self.call_target(twin + 8), lambda emu: (emu.write(emu.ecx + 0x6A54, b"\0" * 0x138), (0, 0))[1])
            e.seam_live(self.call_target(twin + 0xF), lambda emu: (0, 0))
            e.seam_live(self.call_target(self.call_target(twin + 0xDE) + 0x6C), lambda emu: (1000, 0))      # the clock
            self.extra_seams()

        def call_target(self, at):
            assert self.e.read(at, 1) == b"\xE8", hex(at)
            return super().call_target(at)

        def extra_seams(self):
            pass

        def random(self, emu):
            n = emu.arg(0)
            caller = emu.r32(emu.reg(K.UC_X86_REG_ESP))
            if in_dll(caller):
                self.asked.append(n)
                if self.ft:
                    return self.ft.pop(0), 0
            elif self.first:
                return self.first.pop(0), 0
            return self.rng.randrange(max(n, 1)), 0

        def conceive(self, triplets=False, ft=()):
            e, mother = self.e, self.villager(0)
            self.ft, self.asked, self.first = list(ft), [], [0, 0 if triplets else 99]      # the twin / triplet rolls
            name = e.alloc(32)
            e.write(name, b"Father\0")
            for v in (0, 1):
                e.w32(self.villager(v) + FERTILITY, 0)
            assert e.call(self.p("v_impregnate"), (1, name, 2, 3, 0), ecx=mother) & 0xFF == 1
            slots = [K.s32(e.r32(self.state + K.S.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3)]
            assert e.r32(mother + CARRIED) == (3 if triplets else 2)
            return [s for s in slots if s != -1]

        def person(self, slot):
            v = self.villager(slot)
            return (self.e.r32(v + SEX), self.e.r32(v + HEAD), self.e.r32(v + BODY), self.e.read(v + LIKES, 24))
    return TwinsWorld


def in_dll(at):
    from b200_time_emu import DLL_BASE
    return DLL_BASE <= at < DLL_BASE + 0x100000


def groups(people):
    """Which babies are alike: "AAB" and so on."""
    seen = []
    return "".join("ABC"[seen.index(p) if p in seen else (seen.append(p), len(seen) - 1)[1]] for p in people)


def test_without_the_dll_the_copies_are_the_games_own(world_class):
    w = world_class(on=0)
    babies = w.conceive(triplets=True)
    assert len(babies) == 3 and groups([w.person(b) for b in babies]) == "AAA" and w.asked == []


@pytest.mark.parametrize("delta", [0, 0x1A0000])
@pytest.mark.parametrize("ft,want", [((1,), "AA"), ((0,), "AB"), ((1,), "AAA"), ((0, 1), "ABC"), ((0, 0, 0), "ABB"),
                                     ((0, 0, 1), "ABA"), ((0, 0, 2), "AAB")])
def test_twins_and_triplets(world_class, ft, want, delta):
    for seed in range(3):
        w = world_class(seed=seed, delta=delta)
        assert w.started == 1
        babies = w.conceive(triplets=len(want) == 3, ft=ft)
        assert len(babies) == len(want) and w.asked == [2, 2, 3][:len(ft)]
        assert groups([w.person(b) for b in babies]) == want


def test_a_fraternal_baby_is_a_baby_of_its_own(world_class):
    sexes = collections.Counter()
    for seed in range(24):
        w = world_class(seed=seed)
        a, b = w.conceive(ft=(0,))
        for s in (a, b):
            assert w.e.r32(w.villager(s) + AGE) == 0x28 and w.e.cstr(w.villager(s) + NAME)
        sexes[w.person(b)[0]] += 1
    assert set(sexes) == {MALE, FEMALE} and min(sexes.values()) >= 4, sexes


def test_another_executable_is_left_alone(world_class):
    """A byte of one place differs: nothing is installed, and the game's own copies stay."""
    class Other(world_class):
        def extra_seams(self):
            at = self.p("v_impregnate") + 0x289                 # the third baby's: mov edx, [ebp+14h]
            assert self.e.read(at, 1) == b"\x8B"
            self.e.write(at, b"\x90")
    w = Other()
    assert w.started == 0
    assert w.e.call(w.e.dll_export("B200Twins_Status"), ()) == 2
