"""Free Placement for the B200 executable (companion DLL vf2freeplace_b200.dll).

The owner, 2026-12-07: "and free placement of everything!!! (both these patches default on in owners defaults and
defaults)".

The stock game and the fix are described in runtime/b200_freeplace_sites.py and
runtime/native/b200freeplace/b200freeplace.cpp. Layers (nothing here starts the game; there is no live test):

* always: the sites module, the DLL source, vf2outfits_b200.dll's StartFixCompanion line, the exporter, the release
  scripts and the docs agree on the names; the DLL source holds no game address;
* with the B200 core executable (VF2_B200_CORE_EXE): every pin is proved, the header is a fresh render, a damaged
  executable is refused, and every executable of VF2_B200_MATRIX_GLOB resolves;
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled DLL runs inside unicorn
  over the REAL executable: it plans its two call retargets (at the link address and relocated); with them written,
  the game's own CFurnitureManager::MoveFurniture and IsLegalSpot run over a content map of two rooms joined by a
  doorway, a small closed room, a wall, a fixed object of the house, a hotspot and another piece of furniture (the
  sell area, the block rule and the pictures are seams): a place the game refuses is allowed on open floor and over
  another piece of furniture, and still refused over a wall or off the map, over an object of the house, over a
  hotspot, above the game's own top line, for a pet, where it would close the doorway, shut a cell in, or stand where
  nobody can reach it. The shipped DLL installs itself (all or nothing).
"""
from __future__ import annotations

import glob
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200freeplace"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_freeplace_sites as S  # noqa: E402
import gen_b200_freeplace_sites as FG  # noqa: E402
import gen_b200_layers_sites as LG  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)
G = LG.G


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


def pin(name: str):
    return next(p for p in S.PINS if p.name == name)


# ===================================================================== always
def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200freeplace.cpp").read_text(encoding="utf-8")
    text = re.sub(r"//[^\n]*", "", text)
    assert not [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]


def test_the_names_agree_everywhere():
    assert S.DLL_NAME == "vf2freeplace_b200.dll" and S.STARTUP_EXPORT == "B200FreePlace_Startup"
    cpp = (SRC / "b200freeplace.cpp").read_text(encoding="utf-8")
    assert f'"C" __declspec(dllexport) int __cdecl {S.STARTUP_EXPORT}()' in cpp
    outfits = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
    assert f'StartFixCompanion(L"{S.DLL_NAME}", "{S.STARTUP_EXPORT}");' in outfits
    bat = (RUNTIME / "native" / "build_b200freeplace.bat").read_text()
    assert "/W4 /WX" in bat and "/DB200FREEPLACE_TEST" in bat and "VF2_FREEPLACE_BUILD_DIR" in bat
    assert '"build_b200freeplace.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    release = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '"--free-placement-dll"' in release and S.DLL_NAME in release
    assert (S.REGION_MIN, S.REACH_MIN, S.LOWEST_Y, S.NO_WALK_MATERIAL) == (16, 256, 0x74, 5)


def test_the_exporter_ships_the_dll(tmp_path):
    import export_offline_patch_bundle as X
    row = next(s for s in X.SETTINGS if s["id"] == S.SETTING)
    assert row["label"] == "Free Placement" and row["default"] is True and row["category"] == "optional"
    for needle in ("**Needs Fix Vanilla Game Bugs**", "**Not yet seen in a running game.**", "seal a doorway",
                   "unpatched game loads such a save", S.DLL_NAME, "Pets still follow the game's own rules"):
        assert needle in row["description"], needle
    assert S.SETTING not in X.RUNTIME_FLAG_SECTION_BY_SETTING, "no executable byte of its own"
    assert X.free_placement_asset_patches(tmp_path, None, {}) == []
    with pytest.raises(ValueError, match="--free-placement-dll"):
        X.free_placement_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert "asset_patches.extend(free_placement_asset_patches(" in source and '"--free-placement-dll"' in source


def test_defaults_owners_defaults_and_select_all_tick_it():
    import offline_vf2_patcher_gui as gui
    assert S.SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert S.SETTING not in gui.SELECT_ALL_OFF_SETTING_IDS


def test_docs_describe_it():
    for doc in ("README.md", "Transparency Log.txt", "docs/Transparency Log.txt", "How to Use.txt"):
        text = " ".join((ROOT / doc).read_text(encoding="utf-8").split())
        assert "Free Placement" in text, doc
    for doc in ("README.md", "Transparency Log.txt", "docs/Transparency Log.txt"):
        text = " ".join((ROOT / doc).read_text(encoding="utf-8").split())
        assert S.DLL_NAME in text and "and free placement of everything!!!" in text, doc


# ===================================================================== with the core exe
def test_every_site_is_proved_and_the_header_is_fresh():
    model = FG.validate(core_exe_bytes())
    assert (SRC / "b200freeplace_sites.h").read_text() == FG.render_header(model)
    got = FG.resolve(G.Exe(core_exe_bytes()), model)
    for name, va in S.CORE_VALUES.items():
        assert got[name] == va, name


@pytest.mark.parametrize("name", [p.name for p in S.PINS])
def test_a_damaged_executable_is_refused(name):
    data = bytearray(core_exe_bytes())
    exe = G.Exe(bytes(data))
    p = pin(name)
    mask = G.pin_mask(p, exe)
    k = next(i for i in range(len(p.bytes) - 1, -1, -1) if not mask[i])
    data[exe.pe.get_offset_from_rva(p.va - exe.base) + k] ^= 0xFF
    with pytest.raises(G.SiteError):
        FG.validate(bytes(data))


def test_every_matrix_executable_resolves():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    others = sorted(glob.glob(pattern)) if pattern else []
    if not others:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set")
    model = FG.validate(core_exe_bytes())
    for path in others:
        got = FG.validate_variant(Path(path).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), path


# ===================================================================== the DLL under emulation
def _build(kind: str, out_dir: Path) -> Path:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200freeplace.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=dict(os.environ, VF2_FREEPLACE_BUILD_DIR=str(out_dir)))
    assert r.returncode == 0, r.stdout + r.stderr
    target = out_dir / ("vf2freeplace_b200_test.dll" if kind == "test" else "vf2freeplace_b200.dll")
    assert target.is_file()
    return target


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    core_exe_bytes()
    out = tmp_path_factory.mktemp("freeplace")
    return {"test": _build("test", out), "release": _build("", out)}


def test_the_shipped_build_has_no_test_entry_points(built, tmp_path):
    data = built["release"].read_bytes()
    assert b"B200FreePlace_Startup" in data and b"B200FreePlace_TestPlan" not in data
    assert b"B200FreePlace_TestPlan" in built["test"].read_bytes()
    import export_offline_patch_bundle as X
    records = X.free_placement_asset_patches(tmp_path / "bundle", built["release"], {"OutfitPictures": {}})
    assert len(records) == 1
    assert records[0]["requires"] == ["core_executable", "fix_vanilla_game_bugs", S.SETTING]
    assert records[0]["remove_when_disabled"] is True and records[0]["file_path"].endswith("/" + S.DLL_NAME)
    with pytest.raises(ValueError):
        X.free_placement_asset_patches(tmp_path / "bundle2", built["test"], {"OutfitPictures": {}})


WALL = 0xA                                       # material 5: nobody walks there
BLOCKING = 1


def obj(n: int) -> int:
    return n << 11


def hotspot(n: int) -> int:
    return n << 18


SQUARE = [[BLOCKING | obj(1)] * 2, [BLOCKING | obj(1)] * 2]          # a 2 x 2 piece that blocks every cell
CORNER = [[0, BLOCKING | obj(1)], [BLOCKING | obj(1), BLOCKING | obj(1)]]
HELD, OTHER, PET, ELL = 0x1B0, 0x1B1, 0x1B2, 0x1B3


class World:
    """The REAL core executable and the REAL DLL: a CFurnitureManager with a piece in the hand and one in the world,
    and the house's content map:

        rows 20-39, columns 10-29   room A (another piece of furniture at rows 22-23, columns 12-13; a hotspot at
                                    row 35, column 20)
        rows 28-29, columns 30-31   the doorway
        rows 20-39, columns 32-51   room B (an object of the house at rows 22-23, columns 34-35)
        rows 50-59, columns 10-19   room C, closed: 100 cells
        everything else             wall (material 5)
    """

    def __init__(self, dll, delta=0, hooked=True, startup=False, fail_protect=(), damage=None, stock_yes=False):
        from b200_time_emu import Emu
        self.e = e = Emu(CORE_EXE, str(dll), delta)
        self.protects, self.fail_protect = [], set(fail_protect)
        e.imports.update({
            "VirtualProtect": self._protect,
            "FlushInstructionCache": lambda em: (1, 12),
            "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
            "GetModuleFileNameW": lambda em: (0, 12),                  # no folder: the log is not written
        })
        x = G.Exe(core_exe_bytes())
        model = FG.validate(core_exe_bytes())
        self.link = FG.resolve(x, model)
        self.hook_sites = [self.link[name] + delta for name in S.CALL_HOOKS]
        if damage:
            p = pin(damage)
            mask = G.pin_mask(p, x)
            off = next(i for i in range(len(p.bytes) - 1, 0, -1) if not mask[i])
            e.write(e.a(p.va) + off, bytes([p.bytes[off] ^ 0xFF]))
        self.stock_calls = [e.read(va, 5) for va in self.hook_sites]
        self.stock_yes = stock_yes
        self.block_checks = 0
        # the pieces' info and blocks
        self.infos = {}
        for item, cells in ((HELD, SQUARE), (OTHER, SQUARE), (PET, SQUARE), (ELL, CORNER)):
            block = e.alloc(0x10 + 4 * 4)
            e.write(block, struct.pack("<4i", 0, 0, 2, 2) + b"".join(struct.pack("<I", c) for row in cells for c in row))
            info = e.alloc(0x100)
            e.w32(info + S.INFO_IMAGE, item)
            e.w32(info + S.INFO_FMAP_COUNT, 1)
            for o in range(S.ORIENTATIONS):
                e.w32(info + S.INFO_BLOCKS + 4 * o, block)
            self.infos[item] = info
        self.manager = e.alloc(0x9100)
        self.hold(HELD)
        # the house
        cells = [WALL] * (S.MAP_SIDE * S.MAP_SIDE)

        def area(r0, r1, c0, c1, value=0):
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1):
                    cells[r * S.MAP_SIDE + c] = value
        area(20, 39, 10, 29)
        area(28, 29, 30, 31)
        area(20, 39, 32, 51)
        area(50, 59, 10, 19)
        area(22, 23, 12, 13, BLOCKING | obj(1))          # the other piece's block, written by the game
        area(22, 23, 34, 35, BLOCKING | obj(3))          # an object of the house (no piece wrote it)
        area(35, 35, 20, 20, hotspot(5))
        self.map = e.a(self.link["CONTENT_MAP"])
        e.write(self.map + S.MAP_CELLS, b"".join(struct.pack("<I", c) for c in cells))
        legal = pin("fm_is_legal").va
        seams = {
            S.CORE_VALUES["IS_PET"]: lambda em: (int(em.arg(0) == PET), 4),
            S.CORE_VALUES["LOOKUP_INFO"]: lambda em: (self.infos.get(em.arg(0), 0), 0),
            S.CORE_VALUES["GRAPHICS_GET"]: lambda em: (0x40000040, 0),
            S.CORE_VALUES["GET_IMAGE_GRID"]: lambda em: (0x40000080, 4),
            S.CORE_VALUES["GET_CELL_RECT"]: self._cell_rect,
            G.call_target(x, legal + 0x9D): lambda em: (0, 8),          # the sell area: not over it
            G.call_target(x, legal + 0x112): self._block_check,          # the game's own block rule
        }
        for link_va, fn in seams.items():
            e.seam(self._link_of(link_va), fn)
        if startup:
            self.started = e.call(e.dll_export(S.STARTUP_EXPORT))
        else:
            out, sites = e.alloc(4 * 16), e.alloc(4 * 32)
            self.planned = e.call(e.dll_export("B200FreePlace_TestPlan"), [out, sites])
            self.sites = {name: e.r32(sites + 4 * i) for i, name in enumerate(model.sites)}
            self.writes = [(e.r32(out + 8 + 8 * i), e.r32(out + 12 + 8 * i)) for i in range(e.r32(out + 4))]
            if hooked:
                for va, handler in self.writes:
                    e.write(va, b"\xE8" + struct.pack("<i", handler - (va + 5)))

    def _link_of(self, core_va: int) -> int:
        for k, v in S.CORE_VALUES.items():
            if v == core_va:
                return self.link[k]
        return core_va                                    # a call target read from this very executable

    def _protect(self, em):
        self.protects.append((em.arg(0), em.arg(2)))
        if len(self.protects) in self.fail_protect:
            return 0, 16
        if em.arg(3):
            em.w32(em.arg(3), 0x20)
        return 1, 16

    def _cell_rect(self, em):
        em.write(em.arg(1), struct.pack("<4i", 0, 0, 16, 16))
        return 0, 8

    def _block_check(self, em):
        self.block_checks += 1
        return int(self.stock_yes), 12

    def hold(self, item):
        e, m = self.e, self.manager
        e.w32(m + S.FM_COUNT, 2)
        for i, (it, flags, x, y) in enumerate(((item, 0, 0, 0), (OTHER, 1, 12 * 8, 22 * 8))):
            rec = m + S.FM_RECORDS + i * S.FM_RECORD_SIZE
            e.w32(rec + S.REC_ITEM, it)
            e.w32(rec + S.REC_FLAGS, flags)
            e.w32(rec + S.REC_ORIENTATION, 0)
            e.w32(rec + S.REC_X, x)
            e.w32(rec + S.REC_Y, y)
        e.write(m + 0x9014, b"\x01")                     # holding
        e.w32(m + S.FM_HELD, 0)

    def move(self, row: int, column: int, by=(0, 0)) -> int:
        """The piece in the hand moved by `by` pixels to (column * 8, row * 8): the game's own MoveFurniture; its
        answer (the byte it keeps at +9020h)."""
        e, m = self.e, self.manager
        rec = m + S.FM_RECORDS
        e.w32(rec + S.REC_X, column * 8 - by[0])
        e.w32(rec + S.REC_Y, row * 8 - by[1])
        e.call(e.a(pin("fm_move").va), list(by), ecx=m)
        assert e.rs32(rec + S.REC_X) == column * 8 and e.rs32(rec + S.REC_Y) == row * 8
        return e.read(m + 0x9020, 1)[0]

    def status(self) -> dict:
        at = self.e.dll_export(S.STATUS_EXPORT)
        keys = ("magic", "version", "resolved", "installed", "writeMask", "protectMask", "stockYes", "freeYes",
                "refused", "guarded")
        return {k: self.e.r32(at + 4 * i) for i, k in enumerate(keys)}


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_plan_is_the_two_calls(built, delta):
    w = World(built["test"], delta, hooked=False)
    assert w.planned == 1
    for name, va in w.link.items():
        assert w.sites[name] == va + delta, name
    assert [va for va, _h in w.writes] == w.hook_sites
    assert len({h for _va, h in w.writes}) == 1 and 0x30000000 <= w.writes[0][1] < 0x31000000   # both: FreeLegal
    assert w.e.r32(w.e.a(pin("fm_is_legal").va) + S.ITEM_SPAN_AT) == 0x184


def test_the_stock_game_refuses_what_its_block_rule_refuses(built):
    w = World(built["test"], hooked=False)
    assert w.move(30, 15) == 0 and w.block_checks == 1
    assert w.move(22, 12) == 0                                         # over the other piece


@pytest.fixture(params=DELTAS, ids=["at_link_address", "relocated"])
def world(built, request):
    return World(built["test"], request.param)


def test_open_floor_the_game_refuses_is_allowed(world):
    assert world.move(30, 15, by=(8, 0)) == 1
    st = world.status()
    assert (st["stockYes"], st["freeYes"], st["refused"]) == (0, 1, 0)


def test_the_games_own_yes_is_kept(built):
    w = World(built["test"], stock_yes=True)
    assert w.move(30, 15) == 1 and w.status()["stockYes"] == 1 and w.status()["freeYes"] == 0


def test_over_another_piece_of_furniture_is_allowed(world):
    assert world.move(22, 12) == 1 and world.move(23, 13) == 1


@pytest.mark.parametrize("row, column, why", [
    (22, 34, "an object of the house"),
    (34, 19, "over a hotspot"),
    (30, 9, "half in the wall"),
    (30, -2, "off the map"),
    (14, 15, "above the game's top line"),
])
def test_refused_places(world, row, column, why):
    assert world.move(row, column) == 0, why
    st = world.status()
    assert st["refused"] == 1 and st["guarded"] == 0 and st["freeYes"] == 0


def test_a_pet_follows_the_games_rules(world):
    world.hold(PET)
    assert world.move(30, 15) == 0 and world.status()["refused"] == 1


@pytest.mark.parametrize("item, row, column, why", [
    (HELD, 28, 30, "it would close the doorway between the two rooms"),
    (ELL, 20, 10, "it would shut the corner cell in"),
    (HELD, 54, 14, "nobody could reach it: the closed room is too small"),
])
def test_the_guard(world, item, row, column, why):
    world.hold(item)
    assert world.move(row, column) == 0, why
    st = world.status()
    assert st["refused"] == 1 and st["guarded"] == 1


def test_the_relaxed_rules_alone(world):
    w = world
    relaxed = w.e.dll_export("B200FreePlace_TestRelaxed")
    assert w.e.call(relaxed, [w.manager, 15 * 8, 30 * 8]) == 1
    assert w.e.call(relaxed, [w.manager, 30 * 8, 28 * 8]) == 2
    assert w.e.call(relaxed, [w.manager, 34 * 8, 22 * 8]) == 0


# ===================================================================== the shipped DLL's own install
@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_shipped_dll_installs_itself(built, delta):
    w = World(built["release"], delta, startup=True)
    assert w.started == 1
    st = w.status()
    assert (st["magic"], st["version"], st["resolved"], st["installed"]) == (S.STATUS_MAGIC, 1, 1, 1)
    assert st["writeMask"] == 0b11 and st["protectMask"] == 0
    assert [va for va, _new in w.protects] == [w.hook_sites[0]] * 2 + [w.hook_sites[1]] * 2
    assert [new for _va, new in w.protects] == [0x40, 0x20, 0x40, 0x20]
    for va, stock in zip(w.hook_sites, w.stock_calls):
        assert w.e.read(va, 5) != stock and w.e.read(va, 1) == b"\xE8"
    assert w.move(30, 15) == 1 and w.move(28, 30) == 0
    assert w.e.call(w.e.dll_export(S.STARTUP_EXPORT)) == 1 and len(w.protects) == 4


def test_a_failed_second_write_takes_the_first_back(built):
    w = World(built["release"], startup=True, fail_protect={3})
    assert w.started == 0
    st = w.status()
    assert st["resolved"] == 1 and st["installed"] == 0 and st["writeMask"] == 0
    assert [w.e.read(va, 5) for va in w.hook_sites] == w.stock_calls
    assert w.move(30, 15) == 0                                         # the stock game, as before


@pytest.mark.parametrize("damage", [p.name for p in S.PINS])
def test_a_pin_that_is_not_found_installs_nothing(built, damage):
    w = World(built["release"], startup=True, damage=damage)
    assert w.started == 0
    st = w.status()
    assert st["resolved"] == 0 and st["installed"] == 0 and st["writeMask"] == 0
    assert w.protects == [] and [w.e.read(va, 5) for va in w.hook_sites] == w.stock_calls
