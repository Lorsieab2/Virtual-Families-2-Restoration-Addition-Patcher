"""Scrollable Item Slots (like the Decorate tab) for the B200 executable (companion DLL vf2slots_b200.dll).

The owner, 2026-12-04: "Add a scrollable items list (the item slots on the left) that acts like the vf2 decorate
tab!!! For both vf1 and 2"; "should have the same amount of slots as the decorate tab. Items are remembered in a
dll"; "use dlls and outside files unless necessary!!!".

Layers (nothing here starts the game; there is no live test):

* always: the sites module, the DLL source, the build script, the exporter, the slot tools and the docs agree on
  the names, the folder and the sidecar; the DLL source holds no game address; the list holds the Decorate tab's 512;
* with the B200 core executable (VF2_B200_CORE_EXE): every pin is proved, the header is a fresh render, a damaged
  executable is refused, and every other executable given resolves (VF2_B200_MATRIX_GLOB, VF2_B210_EXES);
* with Visual Studio as well (VF2_VCVARS32): both DLLs build with /W4 /WX, the shipped one has no test entry
  points, and the REAL compiled test DLL plans its writes inside unicorn against the REAL executable, at the link
  address and relocated.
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
SRC = RUNTIME / "native" / "b200slots"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_slots_sites as S  # noqa: E402
import gen_b200_slots_sites as G  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


# ===================================================================== always
def test_header_is_the_sites_module():
    header = (SRC / "b200slots_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char spin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        assert bytes(int(x, 16) for x in m.group(1).split(", ")) == pin.bytes, pin.name
    for key in ("LIST_PLACES", "WINDOW_PLACES", "TRAY_PLACES", "TRAY_FIRST_FREE", "TRAY_ITEM_LIMIT", "STATUS_MAGIC",
                "SIDECAR_VERSION", "SIDECAR_HEADER", "SIDECAR_RECORD", "SDL_MOUSEWHEEL", "WHEEL_Y"):
        assert "#define SLOT_%s 0x%Xu" % (key, getattr(S, key)) in header, key
    for key in S.CORE_ONLY_CONSTANTS:
        assert "SLOT_%s " % key not in header, key


def test_the_list_holds_the_decorate_tabs_512():
    assert S.LIST_PLACES == 512 and S.WINDOW_PLACES == 7 and S.TRAY_PLACES - S.TRAY_FIRST_FREE == S.WINDOW_PLACES
    # AddToStorage: push ebp; mov ebp,esp; push esi; mov esi,ecx; cmp dword [esi+1004h],200h; jge
    assert bytes.fromhex(S.STORAGE_ADD_HEAD).endswith(bytes.fromhex("81BE04100000000200000F8D"))


def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200slots.cpp").read_text()
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
    assert not found, f"literal addresses in the module source: {found}"


def test_names_agree_everywhere():
    import vf2_copy_slot as cs
    import vf2_save_backup as sb
    import vf2_save_layout as layout
    cpp = (SRC / "b200slots.cpp").read_text()
    for needle in ("B200Slots_Startup", "vf2_layout_place(save, VF2_KIND_ITEM_SLOTS,", '"VF2SLOTS"',
                   "'V', 'F', '2', 'S', 'L', 'O', 'T', 'S'", "SDL_AddEventWatch", "B200Outfits_PlacePicture",
                   "B200Outfits_SetPlacePicture"):
        assert needle in cpp, needle
    outfits = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text()
    assert 'StartFixCompanion(L"vf2slots_b200.dll", "B200Slots_Startup");' in outfits
    assert outfits.index('StartFixCompanion(L"vf2fsmouse_b200.dll"') < outfits.index('StartFixCompanion(L"vf2slots_b200.dll"')
    for export in ("int __cdecl B200Outfits_PlacePicture(int place)",
                   "void __cdecl B200Outfits_SetPlacePicture(int place, int item, int picture)"):
        assert export in outfits, export
    bat = (RUNTIME / "native" / "build_b200slots.bat").read_text()
    assert "/W4 /WX" in bat and "/DB200SLOTS_TEST" in bat and "vf2slots_b200" in bat and "user32.lib" in bat
    assert "build_b200slots.bat" in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    assert S.DLL_NAME == "vf2slots_b200.dll" and S.SIDECAR_FOLDER == "Item Slots"
    import test_save_layout as layout_native
    assert (S.SIDECAR_FOLDER, ".dat") == layout_native.native_router_kinds()["VF2_KIND_ITEM_SLOTS"]
    assert S.SIDECAR_FOLDER in layout.KINDS
    assert "Item Slots" in cs.SIDECAR_FOLDERS and "item slots" in sb.SIDECAR_FOLDERS
    assert cs.SLOTS_MAGIC == S.SIDECAR_MAGIC and cs.SLOTS_HEADER == S.SIDECAR_HEADER
    assert cs.SLOTS_RECORD == S.SIDECAR_RECORD and cs.SLOTS_LIST_PLACES == S.LIST_PLACES
    assert cs.SLOTS_WINDOW == S.WINDOW_PLACES and cs.SIDECAR_TAG == S.SIDECAR_GAME_TAG
    for sub in ("src", "work"):       # work/ is the mirror the release is built from
        for name in ("vf2_copy_slot.py", "vf2_save_backup.py", "vf2_how_to_use.json", "vf2_game_mechanics.py"):
            assert (ROOT / sub / name).read_bytes() == (ROOT / "src" / name).read_bytes(), (sub, name)


def test_outfit_pictures_proves_the_game_through_the_slots_dlls_changes():
    """Codex P1 (PR #594): the slots DLL starts first and retargets AddItem's GetAvailableSlot call (+6), the call
    Outfit Pictures follows to find GetAvailableSlot. Outfit Pictures follows a call that leaves the code to the stock
    target only when the slots DLL says it changed that very call, and asks AddItem's current target for the place."""
    import b200_outfits_sites as O
    assert ("tt_available", ("call", "tt_add_item", 6)) in [(p.name, p.how) for p in O.PINS]
    assert S.CALL_HOOKS["CALL_ADD_AVAILABLE"][:2] == ("tt_add_item", 0x06)
    cpp = (SRC / "b200slots.cpp").read_text()
    assert "B200Slots_StockTarget(unsigned site)" in cpp and "Applied = &plan;" in cpp
    outfits = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text()
    assert 'GetProcAddress(slots, "B200Slots_StockTarget")' in outfits
    assert "unsigned stock = SlotsStockTarget(at);" in outfits
    assert "int place = AvailableNow(tray);" in outfits and "SITE(TT_AVAILABLE))(tray)" not in outfits
    # the slots DLL's own pins hold bytes Outfit Pictures rewrites, so it must keep starting before those hooks
    start = outfits.index('StartFixCompanion(L"vf2slots_b200.dll"')
    assert start < outfits.index("bool on = SettingOn();", start)


def test_exporter_setting_and_records(tmp_path):
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    rows = [s for s in X.SETTINGS if s["id"] == "scrollable_item_slots"]
    assert len(rows) == 1
    row = rows[0]
    assert row["label"] == "Scrollable Item Slots (like the Decorate tab)"
    assert row["default"] is True and row["category"] == "optional"
    for needle in ("512", "Decorate tab", "**Needs Fix Vanilla Game Bugs**", "**Not yet seen in a running game.**",
                   "Virtual Families 2 Patcher Data\\Item Slots", "save file itself is not changed",
                   "vf2slots_b200.dll", "mouse wheel"):
        assert needle in row["description"], needle
    assert "scrollable_item_slots" not in X.RUNTIME_FLAG_SECTION_BY_SETTING, "no executable byte of its own"
    assert X.scrollable_slots_asset_patches(tmp_path / "a", None, {}) == []
    with pytest.raises(ValueError):
        X.scrollable_slots_asset_patches(tmp_path / "b", None, {"OutfitPictures": {}})
    wrong = tmp_path / "other.dll"
    wrong.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.scrollable_slots_asset_patches(tmp_path / "c", wrong, {"OutfitPictures": {}})


def test_docs_describe_it():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    log = (ROOT / "Transparency Log.txt").read_text(encoding="utf-8")
    dlog = (ROOT / "docs" / "Transparency Log.txt").read_text(encoding="utf-8")
    howto = (ROOT / "How to Use.txt").read_text(encoding="utf-8")
    for text in (readme, log, dlog):
        text = " ".join(text.split())
        assert "vf2slots_b200.dll" in text and "Item Slots" in text
        assert "should have the same amount of slots as the decorate tab" in text
    assert "Scrollable Item Slots (like the Decorate tab)" in howto


def test_fix_vanilla_game_bugs_transparency_text_names_every_companion():
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    line = next(l for l in source.splitlines() if "- Fix Vanilla Game Bugs is an exact-SHA post-asset toggle" in l)
    for dll in ("vf2outfits_b200.dll", "vf2winrestore_b200.dll", "vf2fsmouse_b200.dll", "vf2details_b200.dll",
                "vf2ball_b200.dll", "vf2slots_b200.dll", "vf2mailhint_b200.dll"):
        assert dll in line, dll


# ===================================================================== with the core exe
def test_every_site_is_proved_against_the_b200_executable():
    G.validate(core_exe_bytes())


def test_committed_header_is_a_fresh_render():
    assert (SRC / "b200slots_sites.h").read_text() == G.render_header(G.validate(core_exe_bytes()))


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


def _other_exes():
    out = []
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    if pattern:
        out += sorted(p for p in glob.glob(pattern) if "logs" not in Path(p).parent.name)
    for path in filter(None, os.environ.get("VF2_B210_EXES", "").split(os.pathsep)):
        if Path(path).is_file():
            out.append(path)
    return out


def test_every_other_executable_resolves():
    others = _other_exes()
    if not others:
        pytest.skip("no other executable given (VF2_B200_MATRIX_GLOB, VF2_B210_EXES)")
    model = G.validate(core_exe_bytes())
    for path in others:
        got = G.validate_variant(Path(path).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), path


# ===================================================================== the DLL
def _build(kind: str, out_dir: Path) -> Path:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    name = "vf2slots_b200_test.dll" if kind == "test" else "vf2slots_b200.dll"
    env = dict(os.environ, VF2_SLOTS_BUILD_DIR=str(out_dir))
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200slots.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (out_dir / name).is_file()
    return out_dir / name


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("slots")
    return {"test": _build("test", out), "release": _build("", out)}


def test_the_shipped_dll_has_no_test_entry_points(built, tmp_path):
    data = built["release"].read_bytes()
    assert b"B200Slots_Startup" in data and b"B200Slots_TestPlan" not in data
    assert b"B200Slots_TestPlan" in built["test"].read_bytes()
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as X
    records = X.scrollable_slots_asset_patches(tmp_path / "bundle", built["release"], {"OutfitPictures": {}})
    assert len(records) == 1
    assert records[0]["requires"] == ["core_executable", "fix_vanilla_game_bugs", "scrollable_item_slots"]
    assert records[0]["remove_when_disabled"] is True and records[0]["file_path"].endswith("/vf2slots_b200.dll")
    with pytest.raises(ValueError):
        X.scrollable_slots_asset_patches(tmp_path / "bundle2", built["test"], {"OutfitPictures": {}})


def _world(dll: Path, delta: int):
    """The core executable and the test DLL in unicorn, with the DLL's ScanPattern answered natively."""
    from b200_time_emu import Emu
    e = Emu(CORE_EXE, dll, delta)
    scan_at = e.call(e.dll_export("B200Slots_TestScanAddress"))

    def scan(emu):
        base, size, pat, mask, length, hits = (emu.arg(i) for i in range(6))
        data = emu.read(base, size)
        p, m = emu.read(pat, length), emu.read(mask, length)
        rx = re.compile(b"".join(b"." if w else re.escape(bytes([b])) for b, w in zip(p, m)), re.DOTALL)
        first, count = 0, emu.r32(hits)
        for mt in rx.finditer(data):
            if not count:
                first = base + mt.start()
            count += 1
            if count >= 2:
                break
        emu.w32(hits, count)
        return first, 0
    e.seam_live(scan_at, scan)
    return e


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_plan(built, delta):
    """The DLL proves the executable itself and plans exactly its ten call retargets and two vtable entries."""
    core_exe_bytes()
    model = G.validate(Path(CORE_EXE).read_bytes())
    sites = G.resolve(G.Exe(Path(CORE_EXE).read_bytes()), model)
    e = _world(built["test"], delta)
    out = e.alloc(0x400)
    status = struct.unpack("<i", struct.pack("<I", e.call(e.dll_export("B200Slots_TestPlan"), (out,))))[0]
    assert status == 1
    count = e.r32(out + 4)
    writes = [tuple(e.r32(out + 8 + i * 20 + 4 * k) for k in range(5)) for i in range(count)]
    assert count == len(S.CALL_HOOKS) + 2
    calls = {va for va, ln, data, b0, b1 in writes if not data}
    assert calls == {sites[name] + delta for name in S.CALL_HOOKS}
    assert all(ln == 5 and b0 & 0xFF == 0xE8 for va, ln, data, b0, b1 in writes if not data)
    vtable = sites["GS_VTABLE"] + delta
    assert sorted(va for va, ln, data, b0, b1 in writes if data) == sorted(
        [vtable + S.GS_LOAD_VSLOT, vtable + S.GS_SAVE_VSLOT])
    # each call retarget lands inside the DLL
    from b200_time_emu import DLL_BASE
    for va, ln, data, b0, b1 in writes:
        if not data:
            rel = ((b0 >> 8) | (b1 << 24)) & 0xFFFFFFFF
            target = (va + 5 + rel) & 0xFFFFFFFF
            assert DLL_BASE <= target < DLL_BASE + 0x100000, hex(va)


def test_an_executable_it_cannot_prove_is_left_alone(built, tmp_path):
    """One pinned byte changed: the DLL plans nothing, so it writes nothing."""
    exe = bytearray(core_exe_bytes())
    parsed = G.Exe(bytes(exe))
    pin = next(p for p in S.PINS if p.name == "tt_available")
    off = parsed.pe.get_offset_from_rva(pin.va - parsed.base)
    mask = G.pin_mask(pin, parsed)
    k = next(i for i in range(len(pin.bytes)) if not mask[i])
    exe[off + k] ^= 0x01
    damaged = tmp_path / "damaged.exe"
    damaged.write_bytes(bytes(exe))
    global CORE_EXE
    saved, CORE_EXE = CORE_EXE, str(damaged)
    try:
        e = _world(built["test"], 0)
    finally:
        CORE_EXE = saved
    out = e.alloc(0x400)
    status = struct.unpack("<i", struct.pack("<I", e.call(e.dll_export("B200Slots_TestPlan"), (out,))))[0]
    assert status <= 0 and e.r32(out + 4) == 0
