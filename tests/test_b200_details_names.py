"""Full Names on the Details Screen (its own setting, needing Fix Vanilla Game Bugs; companion DLL
vf2details_b200.dll).

The stock bug and the fix are described in runtime/b200_details_sites.py. Layers (nothing here starts the game; there
is no live test):

* always: the sites module, the DLL source, vf2outfits_b200.dll's StartFixCompanion line, the exporter, the release
  scripts and the docs agree on the DLL's name; the DLL source holds no game address;
* with the B200 core executable (VF2_B200_CORE_EXE): capstone + pefile prove every pin, the sites header is a fresh
  render, a damaged executable is refused, and every executable of VF2_B200_MATRIX_GLOB resolves;
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled test DLL runs inside
  unicorn over the REAL executable: it plans exactly the eleven call retargets at the derived sites (at the link
  address and relocated); and with them written, the game's own theVillagerScene::Activate, ::HandleMessage (Done),
  ::UpdateSelection, ldwTextControl::SetText / GetText, ldwTextControlImpl::SetText and ldwTextControlImpl::Draw run
  for real (the scene's other calls are seams; text widths are the game's own Segoe32Bold through
  tests/vf2_font_emu.py when the desktop objects are there). Without the DLL the stock code cuts a wide name and a
  24-byte name just by showing them; with it the box is the name plate's width, a name is drawn whole (centered when
  it fits, else from the box's left edge past its right edge, never with "..."; owner, 2026-12-07), showing a member
  never changes their name, typing shows the whole text and stops at 18 bytes, a changed name is stored; and when the
  box Draw is not the stock one at the first fill (the Unicode long names), only the box is made wider.
* the Family Tree screen (owner, 2026-12-08: the last name on a new line below the first name): the three name calls
  of CFamilyTreeScene::DrawFamily go to the DLL, which draws the first word and the rest of the name on two lines with
  the game's own DrawString / DrawStringCentered and ldwFont::GetHeight (both run for real); a name without a last
  name is drawn as before. A child's two lines are below the portrait, on a plate drawn 7 pixels taller (owner,
  2026-12-28: the portraits hid the children's first names).
* the household bar's "name, age" is drawn over the frame beside it, whole, and a Bank window label stays inside the
  window (owner, 2026-12-28).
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
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200details"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_details_sites as S  # noqa: E402
import gen_b200_details_sites as DG  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
OBJS = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
IMAGES = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload") / "Images"
DELTAS = (0, 0x1A0000)


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


# ===================================================================== always
def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200details.cpp").read_text(encoding="utf-8")
    assert not re.findall(r"0x0*4[0-9A-Fa-f]{5}\b", text)


def test_the_names_agree_everywhere():
    assert S.DLL_NAME == "vf2details_b200.dll" and S.STARTUP_EXPORT == "B200Details_Startup"
    cpp = (SRC / "b200details.cpp").read_text(encoding="utf-8")
    assert f'"C" __declspec(dllexport) int __cdecl {S.STARTUP_EXPORT}()' in cpp
    outfits = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
    assert f'StartFixCompanion(L"{S.DLL_NAME}", "{S.STARTUP_EXPORT}");' in outfits
    exporter = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert f'DETAILS_NAMES_DLL_NAME = "{S.DLL_NAME}"' in exporter and '"--details-names-dll"' in exporter
    release = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '"--details-names-dll"' in release and S.DLL_NAME in release
    assert '"build_b200details.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    for doc in ("README.md", "Transparency Log.txt", "How to Use.txt"):
        assert "Details screen" in (ROOT / doc).read_text(encoding="utf-8"), doc
    for doc in ("README.md", "Transparency Log.txt"):
        assert S.DLL_NAME in (ROOT / doc).read_text(encoding="utf-8"), doc


def test_the_exporter_ships_the_dll_with_fix_vanilla_game_bugs(tmp_path):
    import export_offline_patch_bundle as X
    assert X.details_names_asset_patches(tmp_path, None, {}) == []      # no Outfit Pictures loader: no records
    with pytest.raises(ValueError, match="--details-names-dll"):
        X.details_names_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    fake = tmp_path / "x" / S.DLL_NAME
    fake.parent.mkdir()
    fake.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.details_names_asset_patches(tmp_path, fake, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def details_names_asset_patches("):source.index("def same_sex_marriage_post_asset")]
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs", "full_names_on_details_screen"]' in body
    assert '"remove_when_disabled": True' in body
    assert 'b"B200Details_TestPlan" in data' in body                            # the test build is refused
    assert "asset_patches.extend(details_names_asset_patches(" in source
    assert S.DLL_NAME not in next(s for s in X.SETTINGS if s["id"] == "fix_vanilla_game_bugs")["description"]
    row = next(s for s in X.SETTINGS if s["id"] == "full_names_on_details_screen")
    assert row["label"] == "Full Names on the Details Screen" and row["default"] is True and row["category"] == "main"
    assert S.DLL_NAME in row["description"] and "**Needs Fix Vanilla Game Bugs**" in row["description"]
    from vf2_how_to_use import guide
    assert "Needs Fix Vanilla Game Bugs" in guide("full_names_on_details_screen").text


# ===================================================================== with the core exe
def test_every_site_is_proved_against_the_b200_executable():
    model = DG.validate(core_exe_bytes())
    assert (SRC / "b200details_sites.h").read_text() == DG.render_header(model)


def test_a_damaged_executable_is_refused():
    data = bytearray(core_exe_bytes())
    exe = DG.G.Exe(bytes(data))
    pin = next(p for p in S.PINS if p.name == "vs_done_keep")
    off = next(i for i, (b, m) in enumerate(zip(pin.bytes, DG.G.pin_mask(pin, exe))) if not m and i > 0x24)
    for _name, va, raw, _ch, _vs in exe.sections:
        if va <= pin.va < va + len(raw):
            sect = next(s for s in exe.pe.sections if s.VirtualAddress + exe.base == va)
            data[sect.PointerToRawData + pin.va - va + off] ^= 0xFF
    with pytest.raises(DG.SiteError):
        DG.validate(bytes(data))


def test_every_matrix_executable_resolves():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    others = sorted(glob.glob(pattern)) if pattern else []
    if not others:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set")
    model = DG.validate(core_exe_bytes())
    for path in others:
        got = DG.validate_variant(Path(path).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), path


# ===================================================================== the DLL under emulation
def _build(kind: str, out_dir: Path) -> Path:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200details.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=dict(os.environ, VF2_DETAILS_BUILD_DIR=str(out_dir)))
    assert r.returncode == 0, r.stdout + r.stderr
    target = out_dir / ("vf2details_b200_test.dll" if kind == "test" else "vf2details_b200.dll")
    assert target.is_file()
    return target


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    core_exe_bytes()
    out = tmp_path_factory.mktemp("details")
    return {"test": _build("test", out), "release": _build("", out)}


def test_the_shipped_build_has_no_test_entry_points(built):
    data = built["release"].read_bytes()
    assert b"B200Details_Startup" in data and b"B200Details_TestPlan" not in data
    assert b"B200Details_TestPlan" in built["test"].read_bytes()


NAME, NAME_SIZE, ID = S.VILLAGER_NAME, 0x19, 0x1BB48
DONE_ID = 0x4242
GS_SHOWN = 0x25CC4                   # theGameState: the member the Details screen shows
STOCK_BOX = (92, 239)                 # 21 spaces of Segoe32Bold (147 pixels) centred on x = 165
WIDE_BOX = (51, 279)                  # DETAILS_BOX_WIDTH (228) centred where it was


class Widths:
    """The game's own Segoe32Bold widths (its font code over the desktop objects), else 16 pixels a byte.

    The stand-in must let 18 bytes (the typing limit) run wider than the 228-pixel box, as the real font's capitals
    do; at 12 pixels a byte 18 bytes are only 216 and the box never has to show a typed name's end."""

    def __init__(self):
        self.rig = None
        if (OBJS / "ldwFont.obj").is_file() and (IMAGES / "Segoe32Bold.png").is_file():
            from vf2_font_emu import FontRig
            self.rig = FontRig(OBJS, IMAGES)
        self.cache = {}

    def __call__(self, raw: bytes) -> int:
        if raw not in self.cache:
            self.cache[raw] = self.rig.width("Segoe32Bold", raw) if self.rig else 16 * len(raw)
        return self.cache[raw]


@pytest.fixture(scope="module")
def widths():
    return Widths()


class World:
    """The REAL core executable and the REAL test DLL in one emulated process: the Details scene and its name box."""

    def __init__(self, dll, widths, delta=0, hooked=True, foreign_draw=False, real_height=False):
        from b200_time_emu import Emu
        self.e = e = Emu(CORE_EXE, str(dll), delta)
        self.widths = widths
        self.real_height = real_height                       # ldwFont::GetHeight runs (the tree's tests)
        e.imports.update({
            "VirtualAlloc": lambda em: (em.alloc(em.arg(1)), 16),
            "VirtualProtect": self._protect,
            "FlushInstructionCache": lambda em: (1, 12),
            "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
        })
        module = e.imports["GetModuleHandleW"]

        def no_unicode_dll(em):                               # the Unicode text DLLs are not loaded here
            name = em.arg(0)
            if name and em.wstr(name).lower() in ("vf2unicode_b200.dll", "vf2unicodefont_b200.dll"):
                return 0, 4
            return module(em)
        e.imports["GetModuleHandleW"] = no_unicode_dll
        out, sites = e.alloc(4 * 64), e.alloc(4 * 64)
        self.planned = e.call(e.dll_export("B200Details_TestPlan"), [out, sites])
        model = DG.validate(core_exe_bytes())
        self.sites = {name: e.r32(sites + 4 * i) for i, name in enumerate(model.sites)}
        self.writes = [(e.r32(out + 8 + 8 * i), e.r32(out + 12 + 8 * i)) for i in range(e.r32(out + 4))]
        if hooked:
            for va, handler in self.writes:
                e.write(va, b"\xE8" + struct.pack("<i", handler - (va + 5)))
        self.draw = self.sites["BOX_DRAW"]
        if foreign_draw:                                     # the Unicode long names' jmp over the first 7 bytes
            self.foreign = e.fake_code(b"\xC3")
            e.write(self.draw, b"\xE9" + struct.pack("<i", self.foreign - (self.draw + 5)) + b"\x90\x90")
        self.villagers, self.changed, self.drawn, self.lines = {}, [], [], []
        self.gs = e.alloc(0x26000)
        self._seams(delta)
        # the scene: +8.. its member list, +8Ch the member shown, +E4h the Done button, +130h the name box
        self.scene = e.alloc(0x200)
        e.w32(self.scene + 0xE4, DONE_ID)
        self.impl = impl = e.alloc(0x80)
        e.w32(impl + S.TEXT_LEFT, STOCK_BOX[0])
        e.w32(impl + 0x0C, 310)
        e.w32(impl + S.TEXT_RIGHT, STOCK_BOX[1])
        e.write(impl + S.TEXT_EDITABLE, b"\x01\x01")     # editable, has the caret (StartEdit)
        e.w32(impl + S.TEXT_LIMIT, 0x12)                    # SetCanEdit(1, 12h)
        e.write(impl + S.TEXT_VISIBLE, b"\x01")
        e.w32(impl + S.TEXT_JUSTIFY, 1)
        e.w32(impl + S.TEXT_SCALE, struct.unpack("<I", struct.pack("<f", 1.0))[0])
        ctl = e.alloc(0x20)
        e.w32(ctl + S.CONTROL_IMPL, impl)
        e.w32(self.scene + S.SCENE_NAME_BOX, ctl)

    def _protect(self, em):
        if em.arg(3):
            em.w32(em.arg(3), 0x20)
        return 1, 16

    def _seams(self, delta):
        e = self.e
        x = DG.G.Exe(core_exe_bytes())
        handle = next(p for p in S.PINS if p.name == "vs_done_keep").va - 0x4E
        real = {S.CORE_VALUES["SET_TEXT"], S.CORE_VALUES["GET_TEXT"], 0x480310,       # the box's own code
                next(p for p in S.PINS if p.name == "vs_update_selection").va,
                DG.G.call_target(x, handle + 0x94),                                      # strncpy
                DG.G.call_target(x, handle + 0xC0)}                                      # __security_check_cookie
        named = {
            DG.G.call_target(x, 0x480310 + 0x11): lambda em: (0, 0),                    # delete (cdecl)
            DG.G.call_target(x, 0x480310 + 0x50): lambda em: (em.alloc(em.arg(0) + 8), 0),   # new[] (cdecl)
            DG.G.call_target(x, handle + 0x33): lambda em: (0, 4),                      # CSound::Play
            DG.G.call_target(x, handle + 0x45): lambda em: (1 if em.arg(0) in self.villagers else 0, 8),
            DG.G.call_target(x, handle + 0x5A): lambda em: (self.villagers[em.arg(0)], 4),
            DG.G.call_target(x, handle + 0x82): self._change_name,
            DG.G.call_target(x, handle + 0x9D): lambda em: (self.gs, 0),                 # theGameState::Get
            S.CORE_VALUES["WINDOW_GET"]: lambda em: (0x5000, 0),
            S.CORE_VALUES["WINDOW_FONT"]: lambda em: (0x6000, 0),
            S.CORE_VALUES["FONT_GET_WIDTH"]: lambda em: (self.widths(em.read(em.arg(0), 0x100).split(b"\0")[0]), 8),
            DG.G.call_target(x, S.CORE_VALUES["DRAW_STRING"] + 0x14): self._impl_draw_string,   # Impl DrawString
        }
        draw_calls = {0x30: (0, 4), 0x64: (0, 8), 0x9B: (0, 4), 0xBE: (26, 4), 0x184: None, 0x1AD: None,
                      0x1C2: (0, 20), 0x1C7: (0, 0), 0x1D6: (0, 0), 0x1F5: (0, 4)}
        for off, result in draw_calls.items():
            target = DG.G.call_target(x, S.CORE_VALUES["BOX_DRAW"] + off)
            named.setdefault(target, self._draw_string if result is None else (lambda r: lambda em: r)(result))
        for pin in ("vs_activate", "vs_update_selection"):
            p = next(q for q in S.PINS if q.name == pin)
            for i in DG.G._md().disasm(p.bytes, p.va):
                if i.mnemonic == "call":
                    t = DG.G.call_target(x, i.address)
                    if t not in real and t not in named:
                        named[t] = lambda em: (0, 0)                 # PopulateVillagerList, SortVillagers, SetNoFocus
        if self.real_height:
            real.add(S.CORE_VALUES["FONT_GET_HEIGHT"])
        for target, fn in named.items():
            if target not in real:
                e.seam(target, fn)

    def _change_name(self, em):
        self.changed.append(em.read(em.arg(1), 32).split(b"\0")[0])
        return 0, 8

    def _draw_string(self, em):
        text = em.read(em.arg(0), 0x100).split(b"\0")[0]
        self.drawn.append((text, em.arg(1)))
        self.lines.append((text, em.arg(1), em.arg(2)))
        return 0, 20

    def _impl_draw_string(self, em):
        self.lines.append((em.read(em.arg(0), 0x100).split(b"\0")[0], em.arg(1), em.arg(2)))
        return 0, 20

    # ---- the game's actions
    def villager(self, vid: int, name: bytes) -> int:
        v = self.e.alloc(0x1BC00)
        self.e.write(v + NAME, name.ljust(NAME_SIZE, b"\0"))
        self.e.w32(v + ID, vid)
        self.villagers[vid] = v
        return v

    def name(self, vid: int) -> bytes:
        return self.e.read(self.villagers[vid] + NAME, NAME_SIZE).split(b"\0")[0]

    def show(self, vid: int):
        self.e.w32(self.gs + GS_SHOWN, vid)
        self.e.call(self.e.a(next(p for p in S.PINS if p.name == "vs_activate").va), (1,), ecx=self.scene)

    def done(self):
        handle = next(p for p in S.PINS if p.name == "vs_done_keep").va - 0x4E
        self.e.call(self.e.a(handle), (8, DONE_ID), ecx=self.scene)

    def pick(self, vid: int):
        self.e.w32(self.scene + 8 + 4 * 3, vid)              # the list's entry 3
        self.e.call(self.e.a(next(p for p in S.PINS if p.name == "vs_update_selection").va), (3,), ecx=self.scene)

    def paint(self) -> bytes:
        """One Draw of the box: the text it drew."""
        self.drawn.clear()
        self.e.write(self.impl + 0x26, b"\x00")               # the caret's blink: not drawn
        self.e.call(self.draw, (), ecx=self.impl)
        assert len(self.drawn) == 1
        return self.drawn[0][0]

    def box(self) -> tuple:
        return self.e.rs32(self.impl + S.TEXT_LEFT), self.e.rs32(self.impl + S.TEXT_RIGHT)

    def text(self) -> bytes:
        return self.e.read(self.e.r32(self.impl + S.TEXT_TEXT), 0x40).split(b"\0")[0]

    def type_text(self, raw: bytes):
        """What typing left in the box (written into its own buffer)."""
        self.e.write(self.e.r32(self.impl + S.TEXT_TEXT), raw + b"\0")

    def status(self) -> dict:
        e = self.e
        at = e.dll_export("B200Details_Status")
        keys = ("magic", "version", "resolved", "installed", "writeMask", "mode", "fills", "kept", "treeNames")
        return {k: e.r32(at + 4 * i) for i, k in enumerate(keys)}


@pytest.mark.parametrize("delta", DELTAS)
def test_the_plan_is_the_eleven_calls(built, widths, delta):
    w = World(built["test"], widths, delta, hooked=False)
    assert w.planned == 1
    want = DG.resolve(DG.G.Exe(core_exe_bytes()), DG.validate(core_exe_bytes()))
    for name, va in want.items():
        assert w.sites[name] == va + delta, name              # every site, relocated with the image
    assert [va for va, _h in w.writes] == [w.sites[name] for name in S.CALL_HOOKS]
    handlers = [h for _va, h in w.writes]
    assert len(handlers) == 11
    # Fill, Keep, the tree's parent, child, frame and shade, the bar's name, the Bank's label
    assert all(0x30000000 <= h < 0x31000000 for h in handlers) and len(set(handlers)) == 8


LONG = b"Maximilianus Fitzgerald1"                            # 24 bytes: the field's full size
WIDE = b"Bartholomew Christopher"                             # 23 bytes, wider than the name plate


@pytest.fixture()
def stock(built, widths):
    return World(built["test"], widths, hooked=False)


@pytest.fixture()
def fixed(built, widths):
    return World(built["test"], widths)


def test_the_stock_code_cuts_a_name_just_by_showing_it(stock, widths):
    """Without the DLL: the bug (the box's Draw cuts its own text, the copy back keeps 18 bytes)."""
    for vid, name in ((1, WIDE), (2, b"Mary Ann Smithson-Jo")):
        stock.villager(vid, name)
        stock.show(vid)
        assert stock.box() == STOCK_BOX
        drawn = stock.paint()
        assert widths(drawn) <= STOCK_BOX[1] - STOCK_BOX[0] < widths(name) and name.startswith(drawn)
        stock.done()
        assert stock.name(vid) == drawn[:18]                 # cut for good
    stock.villager(3, LONG)
    stock.show(3)
    stock.done()                                            # closed before a frame was drawn: 18 bytes kept
    assert stock.name(3) == LONG[:18]


@pytest.mark.parametrize("name", [LONG, WIDE, b"Eighteen bytes ok!", b"Mary Smith"])
def test_showing_a_member_never_changes_the_name(fixed, name):
    w = fixed
    w.villager(1, name)
    w.villager(2, b"Other")
    w.show(1)
    w.paint()
    w.done()
    assert w.name(1) == name
    w.show(1)
    w.paint()
    w.pick(2)                                               # choose another member: the box goes back first
    assert w.name(1) == name and w.name(2) == b"Other"
    w.paint()
    w.pick(1)
    w.paint()
    w.done()
    assert w.name(1) == name and w.changed == []
    assert w.status()["mode"] == 2 and w.status()["kept"] >= 4


def test_the_box_is_the_name_plate_and_a_name_is_drawn_whole(fixed, widths):
    """Owner, 2026-12-07: "put the whole name in the details screen. i dont care if it overflows visually"."""
    w = fixed
    room = WIDE_BOX[1] - WIDE_BOX[0]
    w.villager(1, b"Olivia Johnson")
    w.show(1)
    assert w.box() == WIDE_BOX
    assert w.e.read(w.draw, 1) == b"\xE9"                   # the Draw's first bytes now jump to the DLL
    assert w.paint() == b"Olivia Johnson"
    assert w.drawn[0][1] == (room - widths(b"Olivia Johnson")) // 2 + WIDE_BOX[0]   # centered as before
    for vid, name in ((2, WIDE), (3, LONG)):
        w.villager(vid, name)
        w.show(vid)
        drawn = w.paint()
        assert widths(name) > room
        assert drawn == name and b"..." not in drawn, "the whole name, never shortened"
        assert w.drawn[0][1] == WIDE_BOX[0], "from the box's left edge, past its right edge"
        assert w.text() == name                              # the box's own text is never cut


def test_typing_shows_the_whole_text_stops_at_18_bytes_and_is_stored(fixed, widths):
    w = fixed
    w.villager(1, LONG)
    w.show(1)
    assert w.e.r32(w.impl + S.TEXT_LIMIT) == 0x12           # the stock SetText raised it to 24
    w.type_text(b"WWWWWWWWWWWWWWWWW")                        # typed into: wider than the box
    assert w.paint() == b"WWWWWWWWWWWWWWWWW" and w.drawn[0][1] == WIDE_BOX[0]
    assert widths(b"WWWWWWWWWWWWWWWWW") > WIDE_BOX[1] - WIDE_BOX[0]
    w.type_text(b"Max Fitzgerald")
    w.done()
    assert w.name(1) == b"Max Fitzgerald" and w.changed == [b"Max Fitzgerald"]


def test_the_bottom_panel_s_long_name_and_age_are_drawn_whole(stock, widths):
    """The house screen's bottom panel shows "<name>, <age>" (sprintf at the panel's update, then SetText on its label
    [panel+0ECh]); that label is made by ldwTextControl's constructor and never given SetCanEdit, so it is not
    editable and the game's own Draw (run here) draws its whole text from its left edge, past its right edge, with no
    cut and no "...". Owner, 2026-12-07: "make sure the text runs over the button for the person's name age career
    etc"."""
    w = stock
    text = b"Sophella Valiant-Fitzgerald, 34"
    buf = w.e.alloc(0x80)
    w.e.write(buf, text + b"\0")
    w.e.w32(w.impl + S.TEXT_TEXT, buf)
    w.e.write(w.impl + S.TEXT_EDITABLE, b"\x00\x00")         # a label: not editable, no caret
    w.e.w32(w.impl + S.TEXT_JUSTIFY, 0)
    w.e.w32(w.impl + S.TEXT_LEFT, 748)
    w.e.w32(w.impl + S.TEXT_RIGHT, 748 + 120)               # far narrower than the text
    assert widths(text) > 120
    assert w.paint() == text and w.drawn[0][1] == 748
    assert w.text() == text

def test_with_the_unicode_long_names_only_the_box_is_wider(built, widths):
    w = World(built["test"], widths, foreign_draw=True)
    w.villager(1, b"Mary Smith")
    w.show(1)
    assert w.box() == WIDE_BOX and w.status()["mode"] == 1
    assert w.e.read(w.draw + 5, 2) == b"\x90\x90"             # the other jmp is left as it is
    target = w.draw + 5 + struct.unpack("<i", w.e.read(w.draw + 1, 4))[0]
    assert target == w.foreign
    w.done()                                                # GetText goes to the game (the Unicode DLL's own)
    assert w.status()["kept"] == 0 and w.changed == [b"Mary Smith"]


# ===================================================================== the Family Tree screen
TREE_HEIGHT = 19                                            # Segoe24Bold's line height (the font's +4)


class Tree:
    """The tree's three retargeted calls, made as DrawFamily makes them (thiscall on the game window: text, x, y,
    colour, font); the game's own DrawString, DrawStringCentered and ldwFont::GetHeight run for real."""

    def __init__(self, world):
        self.w = w = world
        e = w.e
        handlers = dict(zip(S.CALL_HOOKS, (h for _va, h in w.writes)))
        self.parent, self.child = handlers["CALL_TREE_PARENT1"], handlers["CALL_TREE_CHILD"]
        assert handlers["CALL_TREE_PARENT2"] == self.parent
        valid = e.fake_code(b"\xB0\x01\xC3")                  # the font impl's IsValid: mov al, 1; ret
        vtable = e.alloc(8)
        e.w32(vtable, valid)
        impl = e.alloc(0x40)
        e.w32(impl, vtable)
        e.w32(impl + 4, TREE_HEIGHT)
        self.font = e.alloc(0x10)
        e.w32(self.font + 4, impl)
        window_impl = e.alloc(0x80)
        e.w32(window_impl + S.WINDOW_FONT_FIELD, self.font)
        self.window = e.alloc(8)
        e.w32(self.window, window_impl)

    def draw(self, handler, name: bytes, x: int, y: int) -> list:
        w = self.w
        w.lines.clear()
        text = w.e.alloc(len(name) + 8)
        w.e.write(text, name + b"\0")
        w.e.call(handler, (text, x, y, 0xFFFFFFFF, self.font), ecx=self.window)
        return list(w.lines)


@pytest.fixture()
def tree(built, widths):
    return Tree(World(built["test"], widths, real_height=True))


@pytest.mark.parametrize("name,first,last", [
    (b"Papiri Smith", b"Papiri", b"Smith"),
    (b"Zest Carrera-Valiant", b"Zest", b"Carrera-Valiant"),        # hyphenated: stays together
    (b"Ann van der Berg", b"Ann", b"van der Berg"),                # several words: together on line 2
    (b"Bartholomew  Christopherson", b"Bartholomew", b"Christopherson"),
])
def test_the_last_name_is_drawn_on_the_line_below(tree, widths, name, first, last):
    # a parent: DrawString, left-aligned, both lines at the same x, 15 pixels apart around the one line's place
    assert tree.draw(tree.parent, name, 206, 226) == [(first, 206, 219), (last, 206, 234)]
    # a child: DrawStringCentered, each line centered on the same x
    got = tree.draw(tree.child, name, 585, 242)
    assert got == [(first, 585 - widths(first) // 2, 238), (last, 585 - widths(last) // 2, 251)]
    assert all(b"..." not in t for t, _x, _y in got)
    assert tree.w.status()["treeNames"] == 2


@pytest.mark.parametrize("name", [b"Zest", b"Carrera", b"Atara ", b"Maximilianus"])
def test_a_name_without_a_last_name_is_one_line_as_before(tree, widths, name):
    assert tree.draw(tree.parent, name, 206, 226) == [(name, 206, 226)]
    assert tree.draw(tree.child, name, 585, 242) == [(name, 585 - widths(name) // 2, 242)]
    assert tree.w.status()["treeNames"] == 0


# ---- the child's plate: the frame picture is 94 x 74, the next row's frame starts 80 lower
FRAME_ROWS, ROW_PITCH, PORTRAIT_LAST_ROW = 74, 80, 46
VIEW = (110, 215, 914, 760)                                 # the scene's clip rectangle


@pytest.fixture()
def plate(tree):
    """The two frame draws of DrawFamily for one child, with the clip rectangle they were made under."""
    from unicorn.x86_const import UC_X86_REG_EBP, UC_X86_REG_ESP
    w, e = tree.w, tree.w.e
    clip, made = [None], []

    def set_clip(em):
        clip[0] = tuple(em.rs32(em.reg(UC_X86_REG_ESP) + 4 + 4 * i) for i in range(4))
        return 0, 16
    e.seam(S.CORE_VALUES["SET_CLIP"], set_clip)

    def seam(site, kind, count):
        def drawn(em):
            made.append((kind, em.ecx, tuple(em.arg(i) for i in range(count)), clip[0]))
            return 0, 4 * count
        e.seam(S.CORE_VALUES[site], drawn)
    seam("DRAW_IMAGE", "frame", 5)
    seam("DRAW_SHADE", "shade", 7)
    handlers = dict(zip(S.CALL_HOOKS, (h for _va, h in w.writes)))
    scene, record, frame = e.alloc(0x40), e.alloc(0x800), e.alloc(0x40)
    for i, v in enumerate(VIEW):
        e.w32(scene + S.SCENE_VIEW + 4 * i, v)
    e.w32(frame + 0x10, record)

    def draw(child: int, name: bytes, y: int):
        made.clear()
        clip[0] = VIEW                                      # DrawFamily sets it just before each of the two draws
        e.write(record + S.CHILD_NAME + child * S.CHILD_SIZE, name.ljust(25, b"\0"))
        e.setreg(UC_X86_REG_EBP, frame)
        e.call(handlers["CALL_TREE_OUTLINE"], (0x269, 540, y, 0x3F800000, 100), ecx=0x7777, esi=scene, edi=child)
        e.call(handlers["CALL_TREE_SHADE"], (0x8888, 540, y, 0x80808080, 0x3E99999A, 0x3F800000, 0), ecx=0x5000)
        assert clip[0] == VIEW, "the screen's own clip rectangle is back"
        return list(made)
    return draw


def _rows(made, kind, y):
    """(screen row -> the picture's row shown there) of one kind of draw."""
    shown = {}
    for what, _this, args, clip in made:
        if what != kind:
            continue
        assert args[1] == 540 and clip[0] == VIEW[0] and clip[2] == VIEW[2]
        for row in range(FRAME_ROWS):
            at = args[2] + row
            if clip[1] <= at < clip[3]:
                assert at not in shown, "no row is drawn twice (the plate is half clear)"
                shown[at] = row
    return {at - y: row for at, row in shown.items()}


@pytest.mark.parametrize("child", [0, 5])
def test_a_child_with_a_last_name_has_a_taller_plate(plate, child):
    made = plate(child, b"Margania Jegging", 300)
    for kind in ("frame", "shade"):
        rows = _rows(made, kind, 300)
        assert sorted(rows) == list(range(FRAME_ROWS + 7)), "no gap"
        assert [rows[i] for i in range(69)] == list(range(69))
        assert all(66 <= rows[i] <= 69 for i in range(69, 76)), "the plate's plain inside, again"
        assert [rows[i] for i in range(76, 81)] == list(range(69, 74)), "then its lower edge"
    assert {m[1] for m in made if m[0] == "frame"} == {0x7777} and {m[1] for m in made if m[0] == "shade"} == {0x5000}
    assert {m[2][0] for m in made if m[0] == "frame"} == {0x269} and all(m[2][3:] == (0x3F800000, 100)
                                                                       for m in made if m[0] == "frame")
    assert all(m[2][0] == 0x8888 and m[2][3:] == (0x80808080, 0x3E99999A, 0x3F800000, 0)
               for m in made if m[0] == "shade")


def test_a_child_without_a_last_name_has_the_stock_plate(plate):
    assert plate(2, b"Popy", 300) == [("frame", 0x7777, (0x269, 540, 300, 0x3F800000, 100), VIEW),
                                      ("shade", 0x5000, (0x8888, 540, 300, 0x80808080, 0x3E99999A, 0x3F800000, 0), VIEW)]


def test_the_taller_plate_stays_inside_the_screen_s_view(plate):
    """Scrolled half out of the view at the top and at the bottom."""
    for y in (VIEW[1] - 72, VIEW[3] - 72):
        rows = _rows(plate(1, b"Franco Richards", y), "frame", y)
        assert sorted(rows) == [r for r in range(81) if VIEW[1] <= y + r < VIEW[3]]
    assert plate(1, b"Franco Richards", VIEW[3] + 5) == []


def test_a_child_s_two_lines_are_between_the_portrait_and_the_next_row(tree):
    """The name is drawn at the frame's top + 53. Segoe24Bold's letters start 1 row down and the lowest (g, y) end by
    row 18 of 19; the portrait's own last row is 46 and the taller plate's lower edge is at row 78."""
    got = tree.draw(tree.child, b"Margania Jegging", 585, 53)
    first, second = got[0][2], got[1][2]
    assert first > PORTRAIT_LAST_ROW and second - first == 13
    assert second + 18 <= ROW_PITCH


# ===================================================================== the household bar and the Bank window
class Labels:
    made = None

    def __init__(self, world):
        self.w, self.e = world, world.e
        self.handlers = dict(zip(S.CALL_HOOKS, (h for _va, h in world.writes)))
        e = self.e
        self.label = e.r32(world.scene + S.SCENE_NAME_BOX)  # a label made as the box, but not editable
        e.write(world.impl + S.TEXT_EDITABLE, b"\x00\x00")
        # a screen whose list holds four controls; the label is the second
        self.screen, scene_impl = e.alloc(0x200), e.alloc(0x40)
        e.w32(self.screen + S.SCENE_IMPL, scene_impl)
        self.nodes = [e.alloc(0x10) for _ in range(4)]
        e.w32(scene_impl + S.SCENE_CONTROL_LIST, self.nodes[0])
        for i, control in enumerate((0x1111, self.label, 0x2222, 0x3333)):
            e.w32(self.nodes[i], control)
            e.w32(self.nodes[i] + S.NODE_NEXT, self.nodes[i + 1] if i < 3 else 0)

    def raw(self, text: bytes) -> int:
        at = self.e.alloc(len(text) + 8)
        self.e.write(at, text + b"\0")
        return at

    def status(self, text: bytes) -> bytes:
        self.e.call(self.handlers["CALL_STATUS_NAME"], (self.raw(text),), ecx=self.label, ebx=self.screen)
        return self.w.text()

    def order(self) -> list:
        return [self.e.r32(n) for n in self.nodes]

    def bank(self, text: bytes) -> tuple:
        if self.made is None:                                   # one stand-in for the game's function, however many calls
            self.made = []

            def make(em):
                self.made.append((em.ecx, em.arg(0), em.arg(1), em.arg(2),
                                  em.cstr(em.arg(3)).encode("latin-1"), em.arg(4), em.arg(5), em.arg(6)))
                return em.ecx, 28
            self.e.seam(S.CORE_VALUES["MAKE_TEXT"], make)
        made = self.made
        made.clear()
        got = self.e.call(self.handlers["CALL_BANK_ROW"],
                          (0x1234, 585, 329, self.raw(text), 2, 0x6000, 0x3F800000), ecx=0x4321)
        assert got == 0x4321 and len(made) == 1
        assert made[0][:4] == (0x4321, 0x1234, 585, 329) and made[0][5:] == (2, 0x6000, 0x3F800000)
        return made[0][4]


@pytest.fixture()
def labels(fixed):
    return Labels(fixed)


def test_the_bar_s_name_is_drawn_last_so_its_age_is_over_the_frame(labels):
    assert labels.status(b"Al Bo, 35") == b"Al Bo, 35"
    assert labels.order() == [0x1111, 0x2222, 0x3333, labels.label]
    assert labels.status(b"Al Bo, 36") == b"Al Bo, 36"
    assert labels.order() == [0x1111, 0x2222, 0x3333, labels.label], "and stays there"


def test_a_label_that_is_not_in_the_list_changes_nothing(labels):
    labels.e.w32(labels.nodes[1], 0x5555)
    assert labels.status(b"Al, 3") == b"Al, 3"
    assert labels.order() == [0x1111, 0x5555, 0x2222, 0x3333]


def _longest(widths, name, tail, room):
    """The longest cut of the name, with "..." and the tail, that fits (never ending in a space)."""
    return next(c for c in (name[:k] + b"..." + tail for k in range(len(name) - 1, 0, -1) if name[k - 1:k] != b" ")
                if widths(c) <= room)


@pytest.mark.parametrize("name", [b"Maximilianus Fitzgerald1", b"Sophella Valiant-Fitzge"])
def test_a_very_long_name_loses_its_end_never_the_age(labels, widths, name):
    got = labels.status(name + b", 34")
    assert widths(name + b", 34") > S.STATUS_NAME_ROOM >= widths(got)
    assert got == _longest(widths, name, b", 34", S.STATUS_NAME_ROOM) and got.endswith(b"..., 34")


def test_a_bank_label_stays_inside_the_window(labels, widths):
    for text in (b"Current Balance:  ", b"Projections are based on zero spending during the week.", b"No mark " * 9):
        assert labels.bank(text) == text                     # it fits, or has no name before a ":"
    name = b"Approx. daily income from Maximilianus Fitzgerald1"
    got = labels.bank(name + b":  ")
    assert widths(name + b":  ") > S.BANK_LABEL_ROOM >= widths(got)
    assert got == _longest(widths, name, b":  ", S.BANK_LABEL_ROOM) and got.endswith(b"...:  ")
