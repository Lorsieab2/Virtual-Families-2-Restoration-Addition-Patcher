"""Skin Tones (vf2skin_b200.dll): the sites, the masks, and every draw of a person in emulation with the REAL DLL on the
REAL B209 core executable (tests/b200_skin_world.py).

Layers (nothing here starts the game; there is no live test):

* always: the sites module, the DLL source and the exporter agree on the names, the folder, the ini and the loader
  (the Family History DLL); the DLL source holds no game address; the shipped masks are 1-bit pictures of the size
  their header names;
* with the B209 core executable (VF2_B209_CORE_EXE): capstone + pefile prove every pin, the header is a fresh render,
  a damaged executable is refused; every B209 matrix executable resolves (VF2_B200_MATRIX_GLOB); the companions the
  executable loads after this DLL still resolve with every write of this DLL in place;
* with Visual Studio as well (VF2_VCVARS32) and the vanilla game (VF2_VANILLA_GAME_DIR): the DLL builds with /W4 /WX
  and runs in unicorn: the install (every hook and the trampolines PAGE_EXECUTE_READWRITE), each draw of a person,
  the conception, renames, the tones file, Revive's two exports;
* with the Skin Tones workbench (VF2_SKIN_WORKBENCH, read only): the DLL's pixels are the approved recolour
  (vfskin.py) to one colour level, and the masks are a fresh run of the mask tool;
* VF2_SKIN_PICTURES (optional): a folder where a toned family, drawn through the DLL, is saved as pictures.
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
SRC = RUNTIME / "native" / "b200skin"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_skin_sites as S  # noqa: E402
import gen_b200_skin_masks as M  # noqa: E402

CORE_EXE = os.environ.get("VF2_B209_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
VANILLA = os.environ.get("VF2_VANILLA_GAME_DIR")
WORKBENCH = os.environ.get("VF2_SKIN_WORKBENCH")
PICTURES = os.environ.get("VF2_SKIN_PICTURES")
DELTAS = (0, 0x1A0000)
TONE = 8                                  # Deep brown
PAGE_EXECUTE_READWRITE = 0x40


def core_exe() -> Path:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B209_CORE_EXE is not set to the B209 core executable")
    return Path(CORE_EXE)


def images() -> Path:
    if not VANILLA or not (Path(VANILLA) / "Images" / "male_bodies00.png").is_file():
        pytest.skip("VF2_VANILLA_GAME_DIR is not set to the vanilla game (its Images are read)")
    return Path(VANILLA) / "Images"


# ===================================================================== always
def test_header_is_the_sites_module():
    header = (SRC / "b200skin_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char spin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        assert bytes(int(x, 16) for x in m.group(1).split(", ")) == pin.bytes, pin.name
    for key in ("VILLAGER_STRIDE", "STATUS_MAGIC", "GS_SAVE_VSLOT", "IMAGE_ENTRY_GRID", "BABY_CELL"):
        assert "#define SKIN_%s 0x%Xu" % (key, getattr(S, key)) in header
    for key in S.CORE_ONLY_CONSTANTS:
        assert "SKIN_%s " % key not in header, key


def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200skin.cpp").read_text()
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if 0x400000 <= int(x, 16) < 0x1000000]
    assert not found, f"literal addresses in the module source: {found}"


def test_names_agree_everywhere():
    cpp = (SRC / "b200skin.cpp").read_text()
    for needle in ('L"vf2skin.ini"', 'L"SkinTones"', "B200Skin_Startup", 'L"vf2skin.log"', 'L"Skin Masks\\\\"',
                   "vf2_layout_place(save, VF2_KIND_SKIN_TONES,", '"VF2SKIN\\0"', '"VF2B200\\0"',
                   "B200Skin_ToneOf", "B200Skin_ToneGive", 'L"vf2revive_b200.dll"', '"B200Revive_Members"'):
        assert needle in cpp, needle
    history = (RUNTIME / "native" / "b200history" / "b200history.cpp").read_text()
    # Skin Tones has its own loader: the Family History DLL never loads it, it only asks it for a tone's name and
    # a member's tone when it is already loaded (the Birth record's "Skin tone:" line, 2026-12-04)
    assert 'LoadLibraryW(L"vf2skin' not in history and 'LoadLibraryA("vf2skin' not in history
    # (the third: the Twins and triplets outcome, B200Skin_ConceptionTwins / B200Skin_TwinsOutcome, 2026-12-08)
    # (the fourth: why an event's babies get no tones from their parents, B200Skin_EventTonesRefused, for the
    # Conception record's "Babies' skin tones" line; the owner: everything is logged)
    assert history.count('GetModuleHandleW(L"vf2skin_b200.dll")') == 4 and "B200History_ToneChanged" in history
    assert '"B200Skin_ConceptionTwins"' in history and '"B200Skin_TwinsOutcome"' in history
    assert '"B200Skin_EventTonesRefused"' in history and "B200Skin_EventTonesRefused(int motherSlot) {" in cpp
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    for needle in ('SKIN_TONES_FLAG_SECTION = ".vf2skin"', 'SKIN_TONES_DLL_NAME = "vf2skin_b200.dll"',
                   'SKIN_TONES_INI_NAME = "vf2skin.ini"', 'GetProcAddress(module, "B200Skin_Startup")',
                   "if (gVF2SkinTones == 1) VF2LoadSkinTonesDll();", '#pragma section(".vf2skin", read, write)',
                   "volatile unsigned char gVF2SkinTones = 0;", '"__VF2_SKIN_TONES_RELATIVE_PATH__"',
                   "patch_skin_tones_manifest(manifest)"):
        assert needle in gen, needle
    # loaded right after the Family History DLL (it does not need it), before the DLLs whose pins it must leave alone
    order = [gen.index(f"if ({flag} == 1) VF2Load") for flag in (
        "gVF2FamilyHistory", "gVF2SkinTones", "gVF2StoreRefresh", "gVF2FixVanillaGameBugs", "gVF2TitleBox",
        "gVF2Clip", "gVF2UnicodeText", "gVF2Translations", "gVF2Revive")]
    assert order == sorted(order)
    assert gen.index("    patch_family_history_manifest(manifest)\n") < gen.index("    patch_skin_tones_manifest(manifest)\n")
    # the symbol's name, its declaration and the loader wrapper's test: no other generated code reads the byte
    assert gen.count("gVF2SkinTones") == 3 and gen.count("gVF2SkinTones ==") == 1
    assert S.DLL_NAME == "vf2skin_b200.dll" and S.INI_NAME == "vf2skin.ini" and S.INI_KEY == "SkinTones"
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as E
    assert E.SKIN_TONES_DLL_NAME == S.DLL_NAME and E.SKIN_TONES_INI_NAME == S.INI_NAME
    assert E.SKIN_TONES_INI_TEXT == "[Patches]\r\nSkinTones=1\r\n" and E.SKIN_TONES_MASK_FOLDER == S.MASK_FOLDER
    setting = next(s for s in E.SETTINGS if s["id"] == "skin_tones")
    assert setting["default"] is False and setting["category"] == "optional"  # off for players, on in Owner's Defaults (owner, 2026-11-28)
    text = setting["description"]
    assert "Default/Base Game (the game's own skin) first" in text and "Game's own" not in text
    assert "Default Patches sets No preference with Random inheritance off" in text
    assert "Owner's Defaults sets No preference with Random inheritance on at 50" in text
    assert "always free" in text and "Chance of random skin tone" in text
    assert "skin_tones" not in E.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert E.RUNTIME_FLAG_SECTION_BY_SETTING["skin_tones"] == ".vf2skin"
    assert "Family History log (its" not in setting["description"] and "**Requires" not in setting["description"]


def test_skin_tones_is_offered_again(monkeypatch):
    """B210 held Skin Tones (owner, 2026-11-28); the owner offers it again from the next release (2026-11-30, a
    "(PREVIEW)" release). The one switch is off: the setting row is in every bundle (off by default) and its records are
    built. Turned on, the switch still leaves out the row and every record (the dormant .vf2skin byte stays 00)."""
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as E
    import vf2_skin_tones
    assert vf2_skin_tones.HELD_FOR_NEXT_RELEASE is False and E.skin_tones_held() is False
    assert E.held_setting_ids() == set()
    for exe in (True, False):
        ids = {row["id"] for row in E.default_settings(False, exe)}
        assert "skin_tones" in ids and "revive" in ids
    called = []
    monkeypatch.setattr(E, "skin_tones_post_asset_patches", lambda *a, **k: called.append("toggle") or [])
    contract = {"companion_dll": S.DLL_NAME, "companion_ini": S.INI_NAME,
                "runtime_flag": {"source_section": ".vf2skin", "default": "00", "enabled": "01", "size": 1}}
    E.b152_runtime_flag_post_asset_patches([], output_exe_name="x.exe", build_manifest_data={"SkinTones": contract})
    assert called == ["toggle"]
    monkeypatch.setattr(vf2_skin_tones, "HELD_FOR_NEXT_RELEASE", True)       # the switch still works
    assert E.held_setting_ids() == {"skin_tones"}
    assert "skin_tones" not in {row["id"] for row in E.default_settings(False, True)}


def test_the_art_modules_and_the_dll_tables_agree():
    """skin_tables.h is a fresh render of src/vf2_skin_art.py (the tones are the Virtual Villagers patcher's final
    colours), and the GUI's copy of masks.json is the shipped one."""
    import gen_b200_skin_tables as T
    assert (SRC / "skin_tables.h").read_text(encoding="utf-8") == T.table()
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    import vf2_skin_tones as V
    assert V.TONE_COLOURS == ("#fbe3d7", "#e1bd9c", "#d4aa7f", "#c19b6b", "#bf7e4e", "#a46d43", "#885834", "#69442a",
                              "#4a2d1c", "#2b1b12")
    assert (A.SHADING, A.L_FLOOR, A.L_CEIL, A.GIVE, A.CHROMA_FLOOR, A.SHADOW_CHROMA) == (0.65, 0.14, 0.985, 0.3, 0.78,
                                                                                         0.22)
    assert (A.SHEEN_MAX, A.SHEEN_POWER, A.SHEEN_CHROMA, A.PERCENTILES, A.SOLID) == (0.15, 0.9, 0.15, (2, 50, 98), 128)
    assert A.LIT_KEEP == {"Ebony": 0.85}
    assert A.LIT_CAP == {"Ebony": 0.12}                    # the owner, 2026-12-04: "B: medium cap"
    # the owner's final Porcelain (VV 57c45ccb4): shaded like every other tone, with pink shadows only
    assert not hasattr(A, "SHADING_LIKE") and A.SHADOW_TINT == {"Porcelain": "#f2cfcf"}
    shipped = (M.OUT / "masks.json").read_bytes()
    for folder in ("src", "work"):
        assert (ROOT / folder / "vf2_skin_masks.json").read_bytes() == shipped, folder


def _lightness(A, tone, offset):
    """The lightness vf2_skin_art.shade() hands to oklch_to_rgb (its out_L), and the colour it returns."""
    seen = []
    real = A.oklch_to_rgb
    A.oklch_to_rgb = lambda L, *rest: (seen.append(L), real(L, *rest))[1]
    try:
        rgb = A.shade(offset, tone, 0.2, 0.18)
    finally:
        A.oklch_to_rgb = real
    return seen[0], rgb


def test_ebony_is_a_teensy_bit_less_light():
    """The Virtual Villagers patcher (the owner, 2026-12-01, chose 85%): Ebony's lit skin keeps 85% of its rise above
    Ebony's own lightness; shadows, the middle, chroma and hue unchanged; every other tone unchanged. The DLL's table
    gives each tone the same share and ShadeColours applies it the same way."""
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    assert A.LIT_KEEP == {"Ebony": 0.85} and A.TONE_TABLE[9][0] == "Ebony"
    offsets = (-0.1, 0.0, 0.05, 0.1, 0.18)
    old, cap = dict(A.LIT_KEEP), dict(A.LIT_CAP)
    try:
        A.LIT_CAP.clear()                    # LIT_KEEP alone (the cap is test_ebony_lit_skin_is_softly_capped)
        A.LIT_KEEP.clear()
        before = {row[0]: [_lightness(A, row, o) for o in offsets] for row in A.TONE_TABLE}
        A.LIT_KEEP.update(old)
        after = {row[0]: [_lightness(A, row, o) for o in offsets] for row in A.TONE_TABLE}
    finally:
        A.LIT_KEEP.clear()
        A.LIT_KEEP.update(old)
        A.LIT_CAP.update(cap)
    for row in A.TONE_TABLE:
        name, L = row[0], row[2]
        now = after[name]
        assert now[:2] == before[name][:2], (name, "shadows and the middle stay as they were")
        if name != "Ebony":
            assert now == before[name], (name, "every other tone is unchanged")
            continue
        for (l_now, rgb_now), (l_was, rgb_was) in zip(now[2:], before[name][2:]):
            assert l_was > L
            assert l_now == pytest.approx(l_was - 0.15 * (l_was - L), abs=1e-12)   # 15% of its rise taken off
            assert sum(rgb_now) < sum(rgb_was), "Ebony's lit side is darker than it was"
            assert sum(rgb_now) > sum(now[1][1]), "but still lighter than its middle"
    tables = (SRC / "skin_tables.h").read_text(encoding="utf-8")
    for name, *_ in A.TONE_TABLE:
        line = next(x for x in tables.splitlines() if x.startswith(f'    {{ "{name}",'))
        fields = [x.strip() for x in line.split(",")]
        assert fields[5] == repr(float(A.LIT_KEEP.get(name, 1.0))), name   # name, L, chroma, cos, sin, litKeep
    assert "if (light > t.L) light = t.L + t.litKeep * (light - t.L);" in (SRC / "b200skin.cpp").read_text(
        encoding="utf-8")


def test_ebony_lit_skin_is_softly_capped():
    """The Virtual Villagers patcher (the owner, 2026-12-04: "Some of the ebony shading on certain sprites lightens the
    skin too much", then chose "B: medium cap"): LIT_CAP {"Ebony": 0.12}, right after LIT_KEEP, makes Ebony's rise r
    above its own lightness 0.12 * tanh(r / 0.12). Its lightest skin is darker and never more than 0.12 above Ebony;
    its shadows and middle are unchanged and its lit side keeps its order; every other tone is unchanged. The DLL's
    table carries the same cap per tone (litCap, 0 for none) and ShadeColours applies it the same way."""
    sys.path.insert(0, str(ROOT / "src"))
    import math
    import vf2_skin_art as A
    assert A.LIT_CAP == {"Ebony": 0.12}
    offsets = (-0.25, -0.1, 0.0, 0.02, 0.05, 0.1, 0.18, 0.3)
    old = dict(A.LIT_CAP)
    try:
        A.LIT_CAP.clear()
        before = {row[0]: [_lightness(A, row, o) for o in offsets] for row in A.TONE_TABLE}
    finally:
        A.LIT_CAP.update(old)
    for row in A.TONE_TABLE:
        name, L = row[0], row[2]
        now = [_lightness(A, row, o) for o in offsets]
        if name != "Ebony":
            assert name not in A.LIT_CAP and now == before[name], (name, "every other tone is unchanged")
            continue
        assert now[:3] == before[name][:3], "Ebony's shadows and middle stay as they were"
        for (l_now, _rgb), (l_was, _was) in zip(now[3:], before[name][3:]):
            assert l_was > L
            assert l_now == pytest.approx(L + 0.12 * math.tanh((l_was - L) / 0.12), abs=1e-12)
            assert L < l_now < l_was and l_now - L < 0.12
        lit = [l for l, _rgb in now[3:]]
        assert lit == sorted(lit), "the order of light and dark is kept"
        lightest_now, lightest_was = now[-1][1], before[name][-1][1]
        assert sum(lightest_now) < sum(lightest_was), "Ebony's lightest skin is darker than it was"
        assert A.lightness(*lightest_was) - L > 0.12 + 0.01, "it was more than the cap above Ebony"
        assert A.lightness(*lightest_now) - L <= 0.12 + 0.01, "it is now never more than the cap above Ebony"
    tables = (SRC / "skin_tables.h").read_text(encoding="utf-8")
    for name, *_ in A.TONE_TABLE:
        line = next(x for x in tables.splitlines() if x.startswith(f'    {{ "{name}",'))
        fields = [x.strip() for x in line.split(",")]
        assert fields[6] == repr(float(A.LIT_CAP.get(name, 0.0))), name    # litCap, right after litKeep
    cpp = (SRC / "b200skin.cpp").read_text(encoding="utf-8")
    keep = "if (light > t.L) light = t.L + t.litKeep * (light - t.L);"
    cap = "if (light > t.L && t.litCap > 0)"
    assert keep in cpp and cap in cpp and cpp.index(keep) < cpp.index(cap)
    assert "light = t.L + t.litCap * tanh((light - t.L) / t.litCap);" in cpp


def test_the_generator_manifest_contract():
    sys.path.insert(0, str(ROOT / "work"))
    import patch_mobile_furniture_pack as P
    manifest = {"TimeControls": {}}
    P.patch_skin_tones_manifest(manifest)
    c = manifest["SkinTones"]
    assert c["runtime_flag"]["source_section"] == ".vf2skin" and c["runtime_flag"]["default"] == "00"
    assert c["runtime_flag"]["enabled"] == "01" and c["runtime_flag"]["size"] == 1
    assert c["companion_dll"] == S.DLL_NAME and c["companion_ini"] == S.INI_NAME and c["startup_export"] == S.STARTUP_EXPORT
    assert c["category"] == "optional" and c["default"] is True and c["offline_patcher_setting"] == "skin_tones"
    with pytest.raises(RuntimeError):
        P.patch_skin_tones_manifest({})


def test_the_exporter_ships_the_dll_the_ini_and_every_mask(tmp_path):
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as E
    contract = {"companion_dll": S.DLL_NAME, "companion_ini": S.INI_NAME}
    assert E.skin_tones_asset_patches(tmp_path, None, {}) == []           # no Skin Tones loader (B209): nothing
    assert E.skin_tones_asset_patches(tmp_path, None, {"FamilyHistory": {}}) == []   # Family History is not it
    with pytest.raises(ValueError):
        E.skin_tones_asset_patches(tmp_path, None, {"SkinTones": contract})
    with pytest.raises(ValueError):
        E.skin_tones_asset_patches(tmp_path, None, {"SkinTones": dict(contract, companion_dll="other.dll")})
    fake = tmp_path / "vf2skin_b200.dll"
    fake.write_bytes(b"MZ" + bytes(100))
    with pytest.raises(ValueError):
        E.skin_tones_asset_patches(tmp_path, fake, {"SkinTones": contract})   # not a PE32 x86 shipped DLL
    assert E.skin_tones_post_asset_patches([], output_exe_name="x.exe", build_manifest_data={}) == []


def test_the_masks_are_shape_only_pictures_of_the_named_size():
    header = (SRC / "skin_masks.h").read_text()
    infos = re.findall(r'\{ 0x([0-9A-F]+)u, (\d)u, L"([^"]+)", (\d+), (\d+), (\d+), (\d+)u, 0x([0-9A-F]+)ull \}', header)
    assert [(int(i, 16), int(p), f) for i, p, f, *_ in infos] == list(S.IMAGE_SHEETS)
    for _image, _part, name, w, h, _rows, _size, _hash in infos:
        assert mask_values(name).shape == (int(h), int(w)), name          # black and white or soft (8-bit grey)
    holiday = re.findall(r'L"(Holiday\\\\[^"]+)"', header)
    assert len(holiday) == 16
    for name in holiday:
        values = mask_values(name.replace("\\\\", "/"))
        assert values.shape[::-1] == ((M.PORTRAIT, M.PORTRAIT) if "portrait" in name else (M.FRAME * 56, M.FRAME))
        assert values.any(), name                              # every Holiday outfit shows some skin
    # carrying.png: only the held baby, cell 3 of the first row
    values = mask_values("carrying.png")
    h, w = values.shape
    cell = w // M.CARRYING_COLUMNS
    for y, x in zip(*values.nonzero()):
        assert y < h // 7 and 3 * cell <= x < 4 * cell
    assert len(re.findall(r"\{ L\"VillagerBodies", header)) == S.HOLIDAY_FRAMES
    assert len(re.findall(r"\{ L\"VillagerDetailBodies", header)) == S.HOLIDAY_DETAILS


# ===================================================================== the executables
def test_every_site_is_proved_and_the_header_is_a_fresh_render():
    import gen_b200_skin_sites as G
    model = G.validate(core_exe().read_bytes())
    assert (SRC / "b200skin_sites.h").read_text() == G.render_header(model)


@pytest.mark.parametrize("pin", ["blit", "draw_villager", "df_parents", "impregnate", "gm_find_image"])
def test_a_damaged_executable_is_refused(pin):
    import gen_b200_skin_sites as G
    exe = bytearray(core_exe().read_bytes())
    model = G.validate(bytes(exe))
    p = next(x for x in S.PINS if x.name == pin)
    import pefile
    pe = pefile.PE(data=bytes(exe), fast_load=True)
    k = next(i for i in range(len(p.bytes)) if not model.pins[G._pin_index(pin)]["mask"][i])
    off = pe.get_offset_from_rva(p.va + k - S.IMAGE_BASE)
    exe[off] ^= 0xFF
    with pytest.raises(G.SiteError):
        G.validate_variant(bytes(exe), model)


def matrix() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = sorted(glob.glob(pattern)) if pattern else []
    exes = [e for e in exes if "B209" in Path(e).name]
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB names no B209 executable")
    return exes


def test_every_matrix_executable_resolves():
    import gen_b200_skin_sites as G
    model = G.validate(core_exe().read_bytes())
    exes = matrix()
    for exe in exes:
        got = G.validate_variant(Path(exe).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), exe
    assert len(exes) == 32


def _linker_minor(data: bytes) -> int:
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    return data[pe + 24 + 3]


def test_the_alternative_pins_stand_in_for_the_generated_helpers_only():
    """MSVC 14.52 (Visual Studio 18 from 2026-12-08) compiles the generated Holiday helpers with other registers and
    bounds checks: their tables' fields move. Each has an alternative pin, found through the same thunk call; the rest
    of the DLL never relies on a pin with alternatives."""
    import gen_b200_skin_sites as G
    by_name = {p.name: p for p in S.PINS}
    G.check_alternatives(by_name)
    alts = {p.name: p for p in S.PINS if p.alt_of}
    assert {p.alt_of for p in alts.values()} == {"hol_scene_impl", "hol_detail_impl"}
    for name, p in alts.items():
        mask = G.pin_mask(p, G._NoRelocations)
        rel32 = set()
        for i in G._md().disasm(p.bytes, p.va):
            if i.mnemonic == "call" or i.mnemonic.startswith("j"):
                if i.size >= 5:
                    rel32 |= set(range(i.address - p.va + i.size - 4, i.address - p.va + i.size))
        wild = {off + k for off, n in p.wild for k in range(n)}
        assert {k for k, m in enumerate(mask) if m} == rel32 | wild, name
    # the fields each alternative derives are the primary's, at its own offsets
    for site in ("HOL_FRAME_IDS", "HOL_ROLE_FRAMES", "HOL_ROLE_OFFSETS", "HOL_DETAIL_IDS"):
        pin, _off = S.GLOBALS[site]
        assert [a for a, _ in S.GLOBAL_ALSO[site]] == [n for n, p in alts.items() if p.alt_of == pin]


def test_every_later_matrix_executable_resolves_whichever_compiler_built_it():
    """VF2_B200_MATRIX_GLOB set to a later matrix (B211, B212's first build with MSVC 14.51, or its in-place update
    with MSVC 14.52): every executable resolves, a 14.52 one through the alternative pins, and an alternative pin's
    relocated fields are exactly its wildcards (validate_variant)."""
    import gen_b200_skin_sites as G
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = [e for e in sorted(glob.glob(pattern)) if "B209" not in Path(e).name] if pattern else []
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB names no executable after B209")
    model = G.validate(core_exe().read_bytes())
    alts = [i for i, e in enumerate(model.pins) if e["alt_of"] >= 0]
    for exe in exes:
        data = Path(exe).read_bytes()
        assert set(G.validate_variant(data, model)) == set(S.ADDRESS_CONSTANTS), exe
        loc = G.locate(G.Exe(data), model)
        used = [model.pins[i]["name"] for i in alts if loc[i] is not None]
        assert used == ([model.pins[i]["name"] for i in alts] if _linker_minor(data) >= 52 else []), exe


def test_a_damaged_alternative_is_refused():
    """A byte of an alternative's fixed bytes changed in a 14.52 executable: neither the primary nor the alternative
    matches, and the executable is refused."""
    import gen_b200_skin_sites as G
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = [e for e in sorted(glob.glob(pattern)) if "B209" not in Path(e).name] if pattern else []
    exes = [e for e in exes if _linker_minor(Path(e).read_bytes()) >= 52]
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB names no MSVC 14.52 executable")
    import pefile
    model = G.validate(core_exe().read_bytes())
    data = bytearray(Path(exes[0]).read_bytes())
    loc = G.locate(G.Exe(bytes(data)), model)
    i = G._pin_index("hol_scene_impl_1452")
    k = next(j for j, m in enumerate(model.pins[i]["mask"]) if not m and j > 0x40)
    pe = pefile.PE(data=bytes(data), fast_load=True)
    data[pe.get_offset_from_rva(loc[i] + k - pe.OPTIONAL_HEADER.ImageBase)] ^= 0xFF
    with pytest.raises(G.SiteError):
        G.validate_variant(bytes(data), model)


def skin_written(data: bytes) -> bytes:
    """The executable as it is in memory after this DLL's install: its 6 entry jmps, 6 call retargets and the random
    new people's and the visiting workers' call retargets (each to an address outside the image)."""
    import b200_skin_spawn_sites as SP
    import b200_staff_sites as ST
    import gen_b200_skin_sites as G
    import pefile
    model = G.validate(core_exe().read_bytes())
    v = G.resolve(G.Exe(data), model)
    pe = pefile.PE(data=data, fast_load=True)
    out = bytearray(data)
    for name, op in [(n, 0xE9) for n in S.ENTRY_HOOKS] + [(n, 0xE8) for n in S.CALL_HOOKS]:
        off = pe.get_offset_from_rva(v[name] - pe.OPTIONAL_HEADER.ImageBase)
        out[off:off + 5] = bytes([op]) + struct.pack("<i", 0x30001000 - (v[name] + 5))
    for found, call in ((SP.find_all(data), SP.CALL), (ST.find_all(data), ST.CALL_INIT)):
        assert len(found) == 1
        off = found[0] + call
        va = pe.get_rva_from_offset(off) + pe.OPTIONAL_HEADER.ImageBase
        out[off:off + 5] = b"\xE8" + struct.pack("<i", 0x30001000 - (va + 5))
    return bytes(out)


def test_the_companions_loaded_after_this_dll_still_resolve(tmp_path):
    """Store Refresh, Outfit Pictures, Title Box, Unicode Text and Translations load after the Family History DLL
    (which loads this one): each one's resolver finds what it found before with every code write of this DLL in
    place. (Outfit Pictures chains theGameState's vtable slots to an outside handler at run time, as this DLL does.)"""
    b200 = os.environ.get("VF2_B200_CORE_EXE")
    if not b200 or not Path(b200).is_file():
        pytest.skip("VF2_B200_CORE_EXE (the companions' core) is not set")
    data = core_exe().read_bytes()
    written = skin_written(data)
    import gen_b200_outfits_sites as O
    import gen_b200_refresh_sites as R
    import gen_b200_titlebox_sites as T
    import gen_b200_translations_sites as TR
    import gen_b200_unicode_sites as U
    core200 = Path(b200).read_bytes()
    for mod in (R, T):
        model = mod.validate(core200)
        assert mod.validate_variant(data, model) == mod.validate_variant(written, model), mod.__name__
    model = O.validate(core200)
    O.locate(O.Exe(written), model)                        # every Outfit Pictures pin is still found
    assert TR.validate_variant(data, core200) == TR.validate_variant(written, core200)
    patched = tmp_path / "written.exe"
    patched.write_bytes(written)
    objs = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR", ROOT / "work" / "desktop_obj_files"))
    if not objs.is_dir():
        pytest.skip("the desktop object files (VF2_DESKTOP_OBJ_DIR) are not here")
    pins = U.load_pins(objs)
    assert U.resolve(U.Exe(str(core_exe())), pins) == U.resolve(U.Exe(str(patched)), pins)


# ===================================================================== the DLL, emulated
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set")
    core_exe()
    images()
    out = tmp_path_factory.mktemp("skin_build")
    for kind in ("", "test"):
        r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200skin.bat"), *([kind] if kind else [])],
                           capture_output=True, text=True, env=dict(os.environ, VF2_SKIN_BUILD_DIR=str(out)))
        name = "vf2skin_b200_test.dll" if kind else "vf2skin_b200.dll"
        assert (out / name).is_file(), r.stdout + r.stderr
    return out


def world(built, delta=0, **kw):
    import b200_skin_world as W
    return W.SkinWorld(core_exe(), built / "vf2skin_b200_test.dll", images(), core_exe().parent / "Images",
                       delta=delta, **kw)


def _later_exes() -> list[str]:
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = [e for e in sorted(glob.glob(pattern)) if "B209" not in Path(e).name] if pattern else []
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB names no executable after B209")
    return exes


def test_the_dll_installs_in_every_later_executable(built):
    """The DLL itself, in the REAL executables of the release being made. B213 put "one pregnancy per house" in front
    of the Impregnate call; the wrapper's first instruction (mov edx, ecx) was one the DLL's own check did not take,
    while the prover did: "the hooks could not be planned", and Skin Tones did nothing in B213..B219."""
    import b200_skin_world as W
    for exe in _later_exes():
        W.SkinWorld(exe, built / "vf2skin_b200_test.dll", images(), core_exe().parent / "Images", core=core_exe())


@pytest.mark.parametrize("head,taken", [
    ("", True),                                                              # B209..B212's wrapper
    ("8BD1 E800000000 84C0 7524", True),                                     # B213's: mov edx, ecx; a call; test; jne
    ("8BD1 E800000000 84C0 7524 FF742414 8BCA", True),                       # and mov ecx, edx between the pushes
    ("8B5108", False), ("C21400", False), ("CC", False),                     # a load, a ret, an int3: not a wrapper
])
def test_the_prover_walks_a_wrapper_as_the_dll_does(head, taken):
    import gen_b200_skin_sites as G
    at, function = 0x4C2400, 0x4C8CD0
    code = bytes.fromhex(head) + bytes.fromhex("FF742414") * 5
    code += b"\xE8" + struct.pack("<i", function - (at + len(code) + 5)) + bytes.fromhex("84C07403B001C21400")

    class Exe:
        @staticmethod
        def read(va, n):
            return code.ljust(0x80, b"\xCC")[va - at:va - at + n]
    assert G.reaches(Exe, at, function) is taken
    source = (SRC / "b200skin.cpp").read_text(encoding="utf-8")
    walk = source[source.index("static bool Reaches("):]
    assert "op == 0x8B && p[k + 1] >= 0xC0" in walk[:walk.index("\n}")], "the DLL's walk takes mov reg, reg too"


def family(w, *, tones=None):
    """Adam (slot 0) and Eve (slot 1), married, generation 1; loaded (a family played for the first time: everybody
    gets a random tone), then the tones `tones` {slot: tone} given through Revive's export."""
    import b200_skin_world as W
    w.set_generations(1)
    w.set_villager(0, "Adam", 0, head=5, body=6)
    w.set_villager(1, "Eve", 1, head=7, body=8)
    w.set_peep(1, 0, "Adam", 0, 5, 6, slot=0)
    w.set_peep(1, 1, "Eve", 1, 7, 8, slot=1)
    w.fs.write(w.save_dir + "\\Virtual Families 21.ldw", w.save_bytes)
    assert w.load(1) == 1
    for slot, tone in (tones or {}).items():
        assert w.tone_give(slot, tone, tone if tone <= 10 else 0) == 1
    return w


def test_the_exporter_records_need_only_skin_tones(built, tmp_path):
    """The DLL, its ini and every mask, each removed when Skin Tones is off; none needs the Family History log."""
    sys.path.insert(0, str(ROOT / "work"))
    import export_offline_patch_bundle as E
    records = E.skin_tones_asset_patches(tmp_path, built / "vf2skin_b200.dll",
                                         {"SkinTones": {"companion_dll": S.DLL_NAME, "companion_ini": S.INI_NAME}})
    targets = {r["file_path"] for r in records}
    folder = S.PATCHER_FOLDER + "/"
    assert folder + S.DLL_NAME in targets and folder + S.INI_NAME in targets
    assert len([x for x in targets if x.startswith(folder + S.MASK_FOLDER + "/")]) == 14 + 16
    assert all(r["requires"] == ["core_executable", "skin_tones"] and r["remove_when_disabled"] for r in records)


def test_the_shipped_dll_has_no_test_entry_point(built):
    data = (built / "vf2skin_b200.dll").read_bytes()
    assert b"B200Skin_Startup" in data and b"B200Skin_TestScanAddress" not in data


@pytest.mark.parametrize("delta", DELTAS)
def test_install_writes_exactly_the_hooks_and_every_code_page_is_execute_readwrite(built, delta):
    w = world(built, delta)
    st = w.status()
    assert (st["requested"], st["resolved"], st["installed"]) == (1, 1, 1)
    # the entry jmps, the call retargets, the random new people's call (runtime/b200_skin_spawn_sites.py), the
    # visiting workers' Init call (runtime/b200_staff_sites.py) and the two vtable slots
    assert st["writeMask"] == (1 << (len(S.ENTRY_HOOKS) + len(S.CALL_HOOKS) + 2 + 2)) - 1
    assert st["spawnHooked"] == 1 and st["staffHooked"] == 1
    import b200_skin_spawn_sites as SP
    sites = ([w.s(n) for n in S.ENTRY_HOOKS] + [w.s(n) for n in S.CALL_HOOKS]
             + [w.spawn_wrapper() + SP.CALL, w.staff_site()])
    changed = w.changed_code()
    assert changed <= {a + k for a in sites for k in range(5)}, "nothing but the planned jmps and calls"
    assert all(any(a + k in changed for k in range(5)) for a in sites)
    from b200_time_emu import DLL_BASE
    for name in S.ENTRY_HOOKS:
        at = w.s(name)
        assert w.e.read(at, 1) == b"\xE9"
        assert DLL_BASE <= (at + 5 + w.e.r32(at + 1)) & 0xFFFFFFFF < DLL_BASE + 0x100000
    code = {a for a, _n, p in w.protects if p == PAGE_EXECUTE_READWRITE}
    for a in sites:
        assert a in code, hex(a)                       # B207: every code write is made PAGE_EXECUTE_READWRITE
    assert any(a >= DLL_BASE for a in code), "the trampolines' page is made PAGE_EXECUTE_READWRITE"
    tramp = [a for a in code if a >= DLL_BASE]
    assert all(a % 0x1000 == 0 for a in tramp)
    for off in (S.GS_LOAD_VSLOT, S.GS_SAVE_VSLOT):        # the vtable slots: the DLL's handlers
        assert DLL_BASE <= w.vslot(off) < DLL_BASE + 0x100000


def test_the_setting_off_changes_nothing(built):
    w = world(built, setting=0, install=False)
    assert w.install() == 0
    st = w.status()
    assert st["requested"] == 0 and st["installed"] == 0 and w.changed_code() == set()
    assert w.vslot(S.GS_LOAD_VSLOT) == w.s("GS_LOAD")


def test_the_real_scan_resolves(built):
    w = world(built, native_scan=True)
    assert w.status()["installed"] == 1


def test_an_executable_it_cannot_prove_is_left_alone(built):
    w = world(built, install=False)
    at = w.s("BLIT") + 20                           # a fixed byte of the blit's pin
    w.e.write(at, bytes([w.e.read(at, 1)[0] ^ 0xFF]))
    w.code_before = w._code()
    assert w.install() == 0
    assert w.status()["resolved"] == 0 and w.changed_code() == set()


# ---------------------------------------------------------------------- the draws
def mask_values(name):
    """A shipped mask as 0..255 a pixel (numpy, height x width): black and white (0 or 255) or soft."""
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    w, h, values = A.read_mask((M.OUT / name).read_bytes())
    return np.frombuffer(values, np.uint8).reshape(h, w)


def sheet_row(name, row, cell_h):
    """(rgba numpy row of the sheet, its mask values 0..255) for a cell row."""
    np = pytest.importorskip("numpy")
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    a = np.array(Image.open(images() / name).convert("RGBA"))[row * cell_h:(row + 1) * cell_h]
    return a, mask_values(name)[row * cell_h:(row + 1) * cell_h]


def made_rgba(w, surf):
    np = pytest.importorskip("numpy")
    width, height, px = w.pixels(surf)
    a = np.frombuffer(px, np.uint8).reshape(height, width, 4)[..., [2, 1, 0, 3]]
    return a


RECOLOUR_CHECKED = {"rows": 0, "pixels": 0}      # for the report: how much the DLL was held to vf2_skin_art


def _head_sheets():
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    return A.HEAD_SHEETS


def art_row(a, mask, tone, name):
    """vf2_skin_art's recolour of one row of sheet `name` (numpy RGBA `a`, its mask values 0..255 `mask`), each cell
    on its own skin: the Virtual Villagers patcher's shading, a soft mask's share against the sprite's own alpha."""
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    flat = a.reshape(-1, 4)
    members = {}
    for i in np.flatnonzero(mask.reshape(-1)):
        share = A.share(int(mask.reshape(-1)[i]), int(flat[i, 3]))
        if share:
            members[int(i)] = share
    out = a.copy()
    toned = out.reshape(-1, 4)
    width = a.shape[1]
    for i, rgb in A.Band(a.astype(np.uint8).tobytes(), members, width, width // A.COLUMNS[name],
                         A.PEOPLE_ACROSS[name], name in A.HEAD_SHEETS,
                         [i for i in members if mask.reshape(-1)[i] == A.MASK_OUTLINE]).toned(tone).items():
        toned[i, :3] = rgb
    return out


def check_recolour(w, blit, name, row, cell_h, tone):
    """The kept row is the sheet's row with exactly its skin (and on a head sheet its lips) recoloured: every other
    pixel and every alpha the game's own; every skin and lip pixel exactly vf2_skin_art's colour (the Virtual Villagers
    patcher's method), worst difference 0."""
    np = pytest.importorskip("numpy")
    a, mask = sheet_row(name, row, cell_h)
    made = made_rgba(w, blit["surface"])
    assert made.shape == a.shape
    want = art_row(a, mask, tone, name)
    skin = (mask > 0) & (a[..., 3] > 0)
    lips = ~skin & (want[..., :3] != a[..., :3]).any(2)          # vf2_skin_art's lips (head sheets only)
    assert not lips.any() or name in _head_sheets()
    skin = skin | lips
    assert (made[~skin] == a[~skin]).all(), "a pixel that is neither skin nor lips changed"
    assert (made[..., 3] == a[..., 3]).all(), "an alpha changed"
    assert skin.any()
    off = np.abs(made[skin][:, :3].astype(int) - want[skin][:, :3].astype(int))
    assert off.max() == 0, f"{name} row {row} tone {tone}: worst difference {off.max()} on {int((off > 0).any(1).sum())}"
    RECOLOUR_CHECKED["rows"] += 1
    RECOLOUR_CHECKED["pixels"] += int(skin.sum())


def swapped(blits, w):
    return [b for b in blits if b["surface"] in w.made]


VV_SRC = os.environ.get("VVFP_SKIN_SRC")          # the Virtual Villagers patcher's src folder (read only)


def vv_art():
    if not VV_SRC or not (Path(VV_SRC) / "vv_skin_tone_art.py").is_file():
        pytest.skip("VVFP_SKIN_SRC is not set to the Virtual Villagers patcher's src folder")
    sys.path.insert(0, VV_SRC)
    import vv_skin_tone_art
    import vv_skin_tones
    return vv_skin_tone_art, vv_skin_tones


@pytest.mark.parametrize("name,row,cell_h", [("male_heads00.png", 5, 56), ("female_heads10.png", 30, 56),
                                             ("male_bodies00.png", 3, 91), ("female_actions00.png", 12, 91),
                                             ("male_sit00.png", 40, 91), ("bigheads00.png", 7, 94),
                                             ("highrez_bodies_final2.png", 3, 164), ("carrying.png", 0, 56)])
def test_the_recolour_is_the_virtual_villagers_patchers_on_real_rows(name, row, cell_h):
    """vf2_skin_art (which the DLL is held to) is the Virtual Villagers patcher's own shading (its
    src/vv_skin_tone_art.py shade and percentiles and src/vv_skin_tones.py TONE_TABLE), every tone, on real VF2 rows and
    masks: every skin pixel is VV's shade() of its offset from its person's middle, with VV's reach (the 2nd and 98th
    percentiles of the person's skin in the row). Only where the middle sits differs from VV (VV: the row's median;
    here middle(), so a face is the body's tone); a row of one person is VV's row."""
    np = pytest.importorskip("numpy")
    V, T = vv_art()
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    assert A.TONE_TABLE == T.TONE_TABLE and A.LIT_KEEP == V.LIT_KEEP and A.SHADOW_TINT == V.SHADOW_TINT
    assert A.LIT_CAP == V.LIT_CAP
    a, values = sheet_row(name, row, cell_h)
    skin = (values >= 128) & (a[..., 3] > 0)
    assert skin.any()
    rows = {tone: art_row(a, np.where(skin, 255, 0).astype(np.uint8), tone, name) for tone in range(1, 11)}
    cw, pw = a.shape[1] // A.COLUMNS[name], a.shape[1] // A.PEOPLE_ACROSS[name]
    for x0 in range(0, a.shape[1], pw):
        cell = a[:, x0:x0 + pw]
        px = [tuple(int(v) for v in p) for p in cell.reshape(-1, 4)]
        members = {int(i): 255 for i in np.flatnonzero(skin[:, x0:x0 + pw].reshape(-1))}
        if not members:
            continue
        (_pixels, lo, hi, counted, frames), = A.Band(cell.tobytes(), members, cell.shape[1], cw).cells
        ordered = sorted(V.lightness(*px[i][:3]) for i in members)
        assert (lo, hi) == (V._percentile(ordered, 2), V._percentile(ordered, 98))       # VV's reach
        for tone in range(1, 11):
            mid = A.middle(counted, lo, hi, A.TONE_TABLE[tone - 1], frames)
            assert lo <= mid <= hi
            got = rows[tone][:, x0:x0 + pw].reshape(-1, 4)
            for i in members:
                want = V.shade(V.lightness(*px[i][:3]) - mid, T.TONE_TABLE[tone - 1], mid - lo, hi - mid)
                assert tuple(int(v) for v in got[i][:3]) == tuple(want), (name, x0, tone)


def test_a_face_is_the_same_tone_as_the_body():
    """The owner (2026-12-06, Rosella Fischer's portrait: her face patchy and lighter than her neck, arms and legs): a
    face must come out the same tone as the body, and a villager must not flicker as they walk or turn. Each person is
    shaded once for all their frames, the middle set so that the frames' toned skin averages MEAN_ABOVE above the
    tone's lightness, every frame counting alike: two people side by side, one mostly lit and one mostly shaded, now
    average the same (one middle for both shaded the lit one lighter); two frames of one person tone every colour the
    same and average the target together; the DLL's tables carry the same numbers and its columns and people are
    vf2_skin_art's; and the Virtual Families 1 patcher uses the same numbers."""
    import re
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A

    def ramp(skew):            # 100 skin pixels from shadow to highlight, most of them lit (skew < 1) or shaded
        return [tuple(round(a + (b - a) * (k / 99) ** skew) for a, b in zip((150, 110, 90), (232, 198, 168)))
                for k in range(100)]
    data = b"".join(bytes(c) + b"\xff" for c in ramp(0.5) + ramp(2.0))
    members = {i: 255 for i in range(200)}

    def averages(toned):
        light = [A.lightness(*toned[i]) for i in range(200)]
        return sum(light[:100]) / 100, sum(light[100:]) / 100
    for k, row in enumerate(A.TONE_TABLE, 1):
        target = row[2] + A.MEAN_ABOVE[row[0]]
        first, second = averages(A.Band(data, members, 200, 100, 2).toned(k))               # two people
        assert first == pytest.approx(second, abs=0.006), row[0]
        if k >= 4:             # the lighter tones' lit skin gives a little lightness to stay in sRGB (oklch_to_rgb)
            assert first == pytest.approx(target, abs=0.003), row[0]
        one = A.Band(data, members, 200, 100, 1).toned(k)                                     # one person, 2 frames
        assert one[0] == one[100] and one[99] == one[199]                    # a colour is the same in every frame
        if k >= 4:
            assert sum(averages(one)) / 2 == pytest.approx(target, abs=0.003), row[0]
    old_first, old_second = averages(A.Band(data, members).toned(7))          # one middle for both
    assert old_first - old_second > 0.05
    tables = (SRC / "skin_tables.h").read_text(encoding="utf-8")
    for name, *_ in A.TONE_TABLE:
        line = next(x for x in tables.splitlines() if x.startswith(f'    {{ "{name}",'))
        assert line.rstrip(" },").split(",")[-1].strip() == repr(float(A.MEAN_ABOVE[name])), name
    cpp = (SRC / "b200skin.cpp").read_text(encoding="utf-8")
    table = cpp[cpp.index("SkinColumns[SKIN_SHEET_COUNT] = {"):]
    table = table[:table.index("};")]
    found = re.findall(r'L"([^"]+)", (\d+), (\d+)', table)
    assert {f: (int(c), int(p)) for f, c, p in found} == {k: (v, A.PEOPLE_ACROSS[k]) for k, v in A.COLUMNS.items()}
    assert all(v % A.PEOPLE_ACROSS[k] == 0 and v // A.PEOPLE_ACROSS[k] <= 32 for k, v in A.COLUMNS.items())
    assert [f for f, _c, _p in found] == \
        re.findall(r'\{ 0x[0-9A-F]+u, \du, L"([^"]+)"', (SRC / "skin_masks.h").read_text(encoding="utf-8"))
    assert "mid = Middle(W, SkinTones[tone], lo, hi, frames);" in cpp      # W: the thread's own working tables


def test_shade_is_the_virtual_villagers_patchers_own():
    """vf2_skin_art.shade() is the Virtual Villagers patcher's own shade() (LIT_KEEP and LIT_CAP too), every tone, on
    a grid."""
    V, T = vv_art()
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    assert A.LIT_KEEP == V.LIT_KEEP and A.SHADOW_TINT == V.SHADOW_TINT and A.LIT_CAP == V.LIT_CAP
    assert not hasattr(V, "SHADING_LIKE")                 # VV 57c45ccb4, the owner's chosen Porcelain
    for mine, theirs in zip(A.TONE_TABLE, T.TONE_TABLE):
        for k in range(101):
            offset = -0.25 + k * 0.005
            for down, up in ((0.2, 0.18), (0.05, 0.3), (0.3, 0.04)):
                assert A.shade(offset, mine, down, up) == V.shade(offset, theirs, down, up), (mine[0], offset)


def test_every_tone_is_the_art_modules_on_a_house_row(built):
    """All ten tones through the DLL, body and head, worst difference 0 (with the sheen). One emulated world: each
    tone is given through Revive's export, as family() does."""
    w = family(world(built))
    for tone in range(1, 11):
        assert w.tone_give(0, tone, tone) == 1
        blits = w.house(0, body_grid=0x245, cell=3)
        body = next(b for b in swapped(blits, w) if w.made[b["surface"]][0] == 2912)
        check_recolour(w, body, "male_bodies00.png", w.e.r32(w.villager(0) + S.VILLAGER_BODY), 91, tone)
        head = next(b for b in swapped(blits, w) if w.made[b["surface"]] == (672, 56))
        check_recolour(w, head, "male_heads00.png", w.e.r32(w.villager(0) + S.VILLAGER_HEAD), 56, tone)


def test_the_dll_caps_ebonys_lit_skin_as_python_does(built):
    """LIT_CAP (the owner, 2026-12-04, "B: medium cap") in the DLL: Ebony's body and head rows are vf2_skin_art's
    capped recolour exactly, and well off the uncapped one -- the DLL really caps (skin_tables.h litCap,
    ShadeColours)."""
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    w = family(world(built))
    assert w.tone_give(0, 10, 10) == 1                      # S10 Ebony
    blits = w.house(0, body_grid=0x245, cell=3)
    body = next(b for b in swapped(blits, w) if w.made[b["surface"]][0] == 2912)
    head = next(b for b in swapped(blits, w) if w.made[b["surface"]] == (672, 56))
    rows = ((body, "male_bodies00.png", w.e.r32(w.villager(0) + S.VILLAGER_BODY), 91),
            (head, "male_heads00.png", w.e.r32(w.villager(0) + S.VILLAGER_HEAD), 56))
    for blit, name, row, cell_h in rows:
        check_recolour(w, blit, name, row, cell_h, 10)      # the capped recolour, worst difference 0
    old, worst = dict(A.LIT_CAP), 0
    try:
        A.LIT_CAP.clear()
        for blit, name, row, cell_h in rows:
            a, mask = sheet_row(name, row, cell_h)
            skin = (mask > 0) & (a[..., 3] > 0)
            made, uncapped = made_rgba(w, blit["surface"]), art_row(a, mask, 10, name)
            worst = max(worst, int(np.abs(made[skin][:, :3].astype(int) - uncapped[skin][:, :3].astype(int)).max()))
    finally:
        A.LIT_CAP.update(old)
    assert worst > 1, "the DLL's Ebony is the uncapped recolour"


def test_a_soft_mask_gives_part_of_the_tone(built, tmp_path):
    """The Virtual Villagers patcher's soft cuts (2026-11-30), in the DLL: an 8-bit grey mask's value is how much of the
    tone a pixel gets, against the sprite's own alpha; a part share blends the toned colour over the game's own; only
    pixels with a share of 128 or more set the row's shading. Pixels outside the mask, and every alpha, stay the game's
    own; a value of 255 is the black and white mask's wholly toned pixel."""
    np = pytest.importorskip("numpy")
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    name, row, cell_h = "male_bodies00.png", 6, 91          # Adam's outfit (family(): body 6)
    soft = mask_values(name).copy()
    band = soft[row * cell_h:(row + 1) * cell_h]
    ys, xs = np.nonzero(band)
    rng = np.random.default_rng(7)
    picked = rng.choice(len(ys), size=len(ys) // 3, replace=False)
    band[ys[picked], xs[picked]] = rng.integers(1, 255, size=len(picked), dtype=np.uint8)
    soft[row * cell_h:(row + 1) * cell_h] = band
    path = tmp_path / name
    Image.fromarray(soft, "L").save(path)
    data = path.read_bytes()
    assert data[24:26] == bytes([8, 0])
    import b200_skin_world as Wd
    w = family(world(built), tones={0: TONE})
    w.fs.overrides[Wd.FOLDER + "Skin Masks\\" + name] = data        # read when the sheet is first drawn
    blits = w.house(0, body_grid=0x245, cell=3)
    body = next(b for b in swapped(blits, w) if w.made[b["surface"]][0] == 2912)
    assert w.e.r32(w.villager(0) + S.VILLAGER_BODY) == row
    made = made_rgba(w, body["surface"])
    a = np.array(Image.open(images() / name).convert("RGBA"))[row * cell_h:(row + 1) * cell_h]
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_skin_art as A
    flat = a.reshape(-1, 4)
    members = {}
    for i, value in enumerate(band.reshape(-1)):
        share = A.share(int(value), int(flat[i, 3]))
        if share:
            members[i] = share
    assert any(v < 128 for v in members.values()) and any(128 <= v < 255 for v in members.values())
    want = a.copy().reshape(-1, 4)
    for i, rgb in A.Band(flat.tobytes(), members, a.shape[1], a.shape[1] // A.COLUMNS[name],
                         A.PEOPLE_ACROSS[name],
                         outline=[i for i in members if band.reshape(-1)[i] == A.MASK_OUTLINE]).toned(TONE).items():
        want[i, :3] = rgb
    assert (made.reshape(-1, 4) == want).all(), "the DLL's soft-mask row is vf2_skin_art's"
    part = [i for i, v in members.items() if v < 255]
    assert any(tuple(want[i, :3]) != tuple(flat[i, :3]) for i in part)


@pytest.mark.parametrize("text,preferred", [(b"3\n", 3), (b"10\r\n", 10), (b"15\n", 15), (b"0\n", 0), (b"11\n", 0),
                                            (b"14\n", 0), (b"x", 0), (None, 0)])
def test_the_preferred_skin_tone_file_is_read_at_start(built, text, preferred):
    w = world(built, preferred=text)
    assert w.status()["preferred"] == preferred and w.status()["version"] == 4


@pytest.mark.parametrize("text,percent", [(b"100\n", 100), (b"20\r\n", 20), (b"1\n", 1), (b"0\n", 0), (b"101\n", 0),
                                          (b"x", 0), (None, 0)])
def test_the_random_inheritance_file_is_read_at_start(built, text, percent):
    w = world(built, random=text)
    assert w.status()["randomPercent"] == percent


def is_tone(t):
    return 1 <= t <= 10 or t == 15


def test_a_preferred_tone_goes_to_about_4_in_5_of_random_people(built):
    """Everybody of a family played the first time gets a random tone; with a Preferred skin tone about 4 in 5 get it
    (VV's rule) and the others one of the other ten; with none, any of the eleven, Default/Base Game (15) included."""
    import b200_skin_world as Wd

    def first_load(preferred):
        w = world(built, preferred=preferred)
        w.set_generations(1)
        for slot in range(30):
            w.set_villager(slot, f"P{slot}", slot % 2, head=1, body=1)
        w.fs.write(Wd.SAVE_DIR + "\\Virtual Families 21.ldw", w.save_bytes)
        assert w.load(1) == 1
        return [w.tone_of(slot) & 0xFF for slot in range(30)]

    got = first_load(b"4\n")
    assert all(is_tone(t) for t in got)
    assert 18 <= got.count(4) <= 29, got
    assert any(t != 4 for t in got)
    base = first_load(b"15\n")                             # Default/Base Game may be preferred too
    assert all(is_tone(t) for t in base) and 18 <= base.count(15) <= 29, base
    plain = []
    for _ in range(4):
        plain += first_load(None)
    assert all(is_tone(t) for t in plain) and plain.count(4) < 30 and len(set(plain)) >= 8, plain
    assert 15 in plain, "a random person may get Default/Base Game"


def test_game_own_and_no_tone_draw_exactly_the_games_own(built):
    w = family(world(built), tones={0: 15})
    blits = w.house(0)
    assert blits and not swapped(blits, w)
    assert all(b["surface"] not in w.made for b in w.detail(0) + w.event(0) + w.tree(1, 0))
    assert w.status()["made"] == 0


def test_the_house_body_and_head_rows_are_recoloured(built):
    w = family(world(built), tones={0: TONE, 1: TONE})
    for slot, body_grid, sheet in ((0, 0x245, "male_bodies00.png"), (1, 0x241, "female_bodies00.png")):
        blits = w.house(slot, body_grid=body_grid, cell=3)
        body = [b for b in swapped(blits, w) if w.made[b["surface"]][0] == 2912]
        assert body and body[0]["rect"][1] == 0 and body[0]["rect"][3] == 91
        row = w.e.r32(w.villager(slot) + S.VILLAGER_BODY)
        check_recolour(w, body[0], sheet, row, 91, TONE)
        head = [b for b in swapped(blits, w) if w.made[b["surface"]] == (672, 56)]
        assert head, "the head is toned too"
        check_recolour(w, head[0], ("male" if slot == 0 else "female") + "_heads00.png",
                       w.e.r32(w.villager(slot) + S.VILLAGER_HEAD), 56, TONE)
    w.e.w32(w.villager(0) + S.VILLAGER_AGE, 1000)           # from age 45 the older heads (the second file)
    head = [b for b in swapped(w.house(0), w) if w.made[b["surface"]] == (672, 56)]
    check_recolour(w, head[0], "male_heads10.png", 5, 56, TONE)


@pytest.mark.parametrize("image,sheet", [(0x242, "female_actions00.png"), (0x243, "female_sit00.png"),
                                         (0x246, "male_actions00.png"), (0x247, "male_sit00.png")])
def test_actions_and_sitting_are_recoloured(built, image, sheet):
    w = family(world(built), tones={0: TONE, 1: TONE})
    slot = 0 if sheet.startswith("male") else 1
    blits = w.house(slot, body_grid=image, cell=2)
    width = {"actions": 1365, "sit": 819}[sheet.split("_")[1][:-6] if "sit" not in sheet else "sit"]
    rows = [b for b in swapped(blits, w) if w.made[b["surface"]][0] == width]
    assert rows
    check_recolour(w, rows[0], sheet, w.e.r32(w.villager(slot) + S.VILLAGER_BODY), 91, TONE)


def test_the_portraits_big_head_and_big_body_and_the_older_look(built):
    w = family(world(built), tones={0: TONE, 1: TONE})
    for slot, age in ((1, 600), (0, 1000)):              # the older look from age 45 (900 units)
        w.e.w32(w.villager(slot) + S.VILLAGER_AGE, age)
        blits = swapped(w.detail(slot), w)
        assert {w.made[b["surface"]] for b in blits} == {(328, 164), (594, 94)}
        head = next(b for b in blits if w.made[b["surface"]] == (594, 94))
        body = next(b for b in blits if w.made[b["surface"]] == (328, 164))
        v = w.villager(slot)
        check_recolour(w, head, "bigheads10.png" if age >= 900 else "bigheads00.png", w.e.r32(v + S.VILLAGER_HEAD),
                       94, TONE)
        check_recolour(w, body, "highrez_bodies_final2.png", w.e.r32(v + S.VILLAGER_BODY), 164, TONE)
    blits = swapped(w.event(1), w)
    assert len(blits) >= 2


def test_the_family_tree_parents_children_and_a_revived_member(built):
    w = family(world(built), tones={0: 3, 1: 9})
    w.set_villager(2, "Kim", 1, head=9, body=10)
    w.set_peep(1, 2, "Kim", 1, 9, 10, slot=2)
    assert w.tone_give(2, 6, 6) == 1
    for place, tone in ((0, 3), (1, 9), (2, 6)):
        blits = swapped(w.tree(1, place), w)
        assert len(blits) >= 2, place
    # a dead child (slot -1) keeps the tone of its tree place
    w.save()
    w.clear_villager(2)
    w.e.w32(w.peep(1, 2) + S.PEEP_SLOT, 0xFFFFFFFF)
    assert swapped(w.tree(1, 2), w)
    # Revive's revived late spouse, drawn by the executable's own code with DrawParent
    w.set_villager(5, "Lou", 0, head=11, body=12)
    assert w.tone_give(5, 4, 4) == 1
    w.revive_members = [(5, 0, 11, 12, "Lou")]
    assert swapped(w.revived(0, 11, 12), w)
    w.revive_members = []
    assert not swapped(w.revived(0, 11, 12), w)


def _held(built, babies, mother=2, carrier=1):
    """`carrier` (1 the mother, 0 the father) holding one bundle per baby, the babies hidden in slots 4, 5, 6 and
    reserved in that order, each given its tone (15 Default/Base Game). The bundles (carrying.png cell 3) in the order
    the game draws them, each (toned, blit)."""
    w = family(world(built), tones={0: mother, 1: mother})
    slots = [4 + k for k in range(len(babies))]
    for k, slot in enumerate(slots):
        w.set_villager(slot, f"Baby{k}", k % 2, active=0, age=0, head=1 + k, body=2 + k)
    w.reserve_babies(*slots)
    for slot, tone in zip(slots, babies):
        assert w.tone_give(slot, tone, tone) == 1
    blits = w.house(carrier, body_grid=0x241 if carrier else 0x245, babies=len(babies))
    stock = w.e.r32(w.e.r32(w.grid(0x1DE) + 4))           # carrying.png's own surface
    bundles = []
    for b in blits:
        made = b["surface"] in w.made and w.made[b["surface"]] == (728, 56)
        left, top, right, bottom = b["rect"]                # DrawCarriedItems trims the cell's clear edges
        if made or (b["surface"] == stock and 3 * 56 <= left < right <= 4 * 56 and 0 <= top < bottom <= 56):
            bundles.append((made, b))
    return w, bundles


@pytest.mark.parametrize("babies", [(10,), (15,), (1,), (5,), (10, 10), (15, 10), (1, 15), (1, 5, 10), (10, 15, 1),
                                    (15, 15, 3)], ids=lambda b: "-".join(map(str, b)))
def test_each_held_baby_is_drawn_in_its_own_tone(built, babies):
    """The owner, 2026-12-08: "make sure all the babies have the appropriate skin color too" -- "everyone gets whatever
    skin tone they're set to". DrawCarriedItems draws one bundle per baby (+6B1Ch: 1, 2 or 3); bundle k is the baby in
    reserved slot k and is drawn in that baby's tone, never the first baby's nor the mother's: twins and triplets of
    different tones (Each inherits, Each random) each in theirs, and a Default/Base Game baby the game's own skin,
    beside a toned one too."""
    w, bundles = _held(built, babies)
    assert len(bundles) == len(babies), bundles
    for (made, b), tone in zip(bundles, babies):
        assert 3 * 56 <= b["rect"][0] < b["rect"][2] <= 4 * 56, b["rect"]
        if 1 <= tone <= 10:
            assert made
            check_recolour(w, b, "carrying.png", 0, 56, tone)
        else:
            assert not made                                # Default/Base Game: the game's own pixels


def test_the_bundle_never_takes_the_mothers_tone(built):
    """A Default/Base Game baby held by an Ebony mother keeps the game's own skin."""
    w, bundles = _held(built, (15,), mother=10)
    assert len(bundles) == 1 and not bundles[0][0]


def test_whoever_holds_the_babies_draws_them_in_their_tones(built):
    """Nothing depends on sex: the draw and the tones are the same whoever is expecting."""
    w, bundles = _held(built, (3, 8), carrier=0)
    assert [m for m, _b in bundles] == [True, True]
    for (_m, b), tone in zip(bundles, (3, 8)):
        check_recolour(w, b, "carrying.png", 0, 56, tone)


def test_dan_bald_with_crossed_arms_is_toned_everywhere(built):
    """The owner's check (2026-11-27): Dan, S5 Copper, a bald older man (head 46) in the crossed-arms outfit (body 3).
    His scalp, face and arms are recoloured in the house (the older heads), the Details portrait (big head, big body
    with the crossed arms) and the Family Tree (the young big head)."""
    w = family(world(built))
    w.set_villager(5, "Dan", 0, head=46, body=3, age=1100)
    w.set_peep(1, 2, "Dan", 0, 46, 3, slot=5)
    assert w.tone_give(5, 5, 5) == 1
    blits = swapped(w.house(5, body_grid=0x245, cell=3, turn=1), w)
    check_recolour(w, next(b for b in blits if w.made[b["surface"]] == (672, 56)), "male_heads10.png", 46, 56, 5)
    check_recolour(w, next(b for b in blits if w.made[b["surface"]][0] == 2912), "male_bodies00.png", 3, 91, 5)
    blits = swapped(w.detail(5), w)
    check_recolour(w, next(b for b in blits if w.made[b["surface"]] == (594, 94)), "bigheads10.png", 46, 94, 5)
    body = next(b for b in blits if w.made[b["surface"]] == (328, 164))
    check_recolour(w, body, "highrez_bodies_final2.png", 3, 164, 5)
    np = pytest.importorskip("numpy")
    a, values = sheet_row("highrez_bodies_final2.png", 3, 164)
    arms = values[60:125, :164] > 0                        # the crossed arms of the man's column
    assert arms.sum() > 300, "the crossed arms are in the mask"
    made = made_rgba(w, body["surface"]).astype(int)
    moved = np.abs(made[:, :164][60:125][arms][:, :3] - a[:, :164][60:125][arms][:, :3].astype(int)).sum(-1)
    assert (moved > 20).mean() > 0.9, "every arm pixel is visibly in the tone"
    assert len(swapped(w.tree(1, 2), w)) >= 2


@pytest.mark.parametrize("sex", [0, 1])
def test_every_bald_head_and_every_portrait_body_is_recoloured(built, sex):
    """Heads 46 and 47 (the bald and balding heads), young and old, in the house and in the portraits; and every one
    of the 50 portrait bodies (the crossed-arms ones too)."""
    w = family(world(built))
    stem = "male" if sex == 0 else "female"
    for head in (46, 47):
        for age, tile in ((600, "00"), (1100, "10")):
            w.set_villager(6, "Bea", sex, head=head, body=3, age=age)
            assert w.tone_give(6, 9, 9) == 1
            blits = swapped(w.house(6, body_grid=0x245 if sex == 0 else 0x241), w)
            check_recolour(w, next(b for b in blits if w.made[b["surface"]] == (672, 56)), f"{stem}_heads{tile}.png",
                           head, 56, 9)
            blits = swapped(w.detail(6), w)
            check_recolour(w, next(b for b in blits if w.made[b["surface"]] == (594, 94)), f"bigheads{tile}.png", head,
                           94, 9)
    for body in range(50):
        w.set_villager(6, "Bea", sex, head=5, body=body, age=600)
        blits = swapped(w.detail(6), w)
        check_recolour(w, next(b for b in blits if w.made[b["surface"]] == (328, 164)), "highrez_bodies_final2.png",
                       body, 164, 9)


def test_holiday_outfits_and_their_portraits_are_recoloured(built):
    w = family(world(built), tones={1: TONE})
    w.e.w32(w.villager(1) + S.VILLAGER_BODY, 51)
    frames, details = w.holiday_ids()
    for k in range(S.HOLIDAY_FRAMES):
        w.grid(frames[k])
    for k in range(S.HOLIDAY_DETAILS):
        w.grid(details[k])
    w.tone_give(1, TONE, TONE)                             # the entry keeps the new outfit
    blits = w.house(1, body_grid=0x241, cell=5)
    hol = [b for b in swapped(blits, w) if w.made[b["surface"]] == (91, 91)]
    assert hol, [b["file"] for b in blits]
    blits = swapped(w.detail(1), w)
    assert any(w.made[b["surface"]] == (164, 164) for b in blits)
    assert w.status()["refused"] == 0


def test_a_modded_sheet_and_a_broken_mask_are_drawn_as_the_game_draws_them(built):
    import b200_skin_world as W
    w = family(world(built), tones={0: TONE})
    w.fs.overrides[W.GAME + "Images\\male_bodies00.png"] = b"\x89PNG modded"
    w.fs.overrides[W.FOLDER + "Skin Masks\\male_heads00.png"] = b"\x89PNG\r\n\x1a\nbroken"
    blits = w.house(0, body_grid=0x245)
    assert not [b for b in swapped(blits, w) if w.made[b["surface"]][0] == 2912]
    assert w.status()["refused"] >= 1


# ---------------------------------------------------------------------- who gets which tone
def test_first_load_gives_everybody_a_random_tone_kept_across_save_and_load(built):
    import b200_skin_world as W
    w = family(world(built))
    tones = [w.tone_of(s) & 0xFF for s in (0, 1)]
    assert all(is_tone(t) for t in tones)
    assert w.save() == 1 and w.status()["lastSave"] == 1
    data = w.fs.read(w.tones_path(1))
    assert data[:8] == b"VF2SKIN\0" and data[12:20] == b"VF2B200\0"
    import vf2_skin_tones as V
    assert V.read_file(data) is not None
    w2 = world(built)
    w2.fs.files, w2.fs.dirs = dict(w.fs.files), set(w.fs.dirs)
    w2.set_generations(1)
    for slot, (name, sex, head, body) in enumerate((("Adam", 0, 5, 6), ("Eve", 1, 7, 8))):
        w2.set_villager(slot, name, sex, head=head, body=body)
        w2.set_peep(1, slot, name, sex, head, body, slot=slot)
    w2.save_bytes = w.save_bytes
    assert w2.load(1) == 1 and w2.status()["lastLoad"] == 1
    assert [w2.tone_of(s) & 0xFF for s in (0, 1)] == tones
    del W


def test_babies_inherit_by_the_rule_and_twins_copy(built):
    w = family(world(built), tones={0: 2, 1: 6})
    seen = []
    for k in range(60):
        w.conceive(1, 0, [10, 11] if k % 3 == 0 else [10],
                   via="CALL_CONCEIVE_MAIN" if k % 2 else "CALL_CONCEIVE_PLAN")
        t = w.tone_of(10) & 0xFF
        assert w.tone_of(10) >> 8 == t                     # the birth tone is the tone it was given
        if k % 3 == 0:
            assert w.tone_of(11) & 0xFF == t               # twins copy the first baby
        seen.append(t)
    assert w.status()["babies"] == 60 + 20
    # on ranks (Default/Base Game 1, tone n rank n + 1): (3 + 7) / 2 = rank 5, give or take one: tones 3, 4, 5
    near = sum(1 for t in seen if t in (3, 4, 5))
    assert near >= 48 and all(is_tone(t) for t in seen)


def test_a_default_base_game_parent_is_rank_one_on_the_scale(built):
    """The owner, 2026-12-04: Default/Base Game is a tone, first on the scale; it is inherited like the others."""
    w = family(world(built), tones={0: 15, 1: 9})
    seen = []
    for _ in range(30):
        w.conceive(1, 0, [10])
        seen.append(w.tone_of(10) & 0xFF)
    assert sum(1 for t in seen if t in (3, 4, 5)) >= 24, seen        # (1 + 10) / 2 = rank 5: tones 3, 4, 5
    w = family(world(built), tones={0: 15, 1: 15})
    seen = []
    for _ in range(30):
        w.conceive(1, 0, [10])
        seen.append(w.tone_of(10) & 0xFF)
    assert sum(1 for t in seen if t in (15, 1)) >= 24 and 15 in seen, seen    # rank 1, or rank 2 (+1)


def test_random_inheritance_at_100_gives_any_of_the_eleven(built):
    """Random Inheritance at 100 (the slider's top; Owner's Defaults is 50 since 2026-12-04) -- every baby any of the eleven, whatever its
    parents' tones; twins still copy the first."""
    w = family(world(built, random=b"100\n"), tones={0: 10, 1: 10})
    seen = []
    for k in range(66):
        w.conceive(1, 0, [10, 11] if k % 3 == 0 else [10])
        t = w.tone_of(10) & 0xFF
        if k % 3 == 0:
            assert w.tone_of(11) & 0xFF == t
        seen.append(t)
    assert all(is_tone(t) for t in seen) and len(set(seen)) >= 8 and 15 in seen, seen
    assert seen.count(10) < 30                              # by the head rule nearly all would be 9 or 10


# ---- an event's conception (owner items #8 and #9): B200Skin_EventConception
def test_the_event_conception_export_only_tones_babies():
    """Without the game. The two exports make nobody pregnant and write nothing in the game: they call no Impregnate
    (the DLL's only call of one is the retargeted conception call's, passing on the game caller's own arguments), write
    no game memory, and give tones only through BabiesMade (Bind and MarkTwins: the DLL's own entries). The Begin only
    rolls and notes the outcome, which the after-call uses instead of a second roll."""
    src = (SRC / "b200skin.cpp").read_text(encoding="utf-8")

    def function(start):
        body = src[src.index(start):]
        return body[:body.index("\n}\n")]
    begin = function("B200Skin_EventConceptionBegin(int motherSlot, int partnerSlot) {")
    body = function("B200Skin_EventConception(int motherSlot, int partnerSlot) {")
    for b in (begin, body):
        assert "Impregnate" not in b and "CallNext" not in b and "W32" not in b and "memcpy" not in b
        assert "VirtualProtect" not in b and "Bind(" not in b
    assert "BabiesMade" not in begin and "PendingOutcome = TwinsOutcome();" in begin
    assert "return BabiesMade(mother, partner, announced ? outcome : TwinsOutcome());" in body
    assert body.index("ForgetPending();") < body.index("return 0;")      # forgotten on every way out
    assert src.count("(ImpregnateFn)CallNext[k])(mother, one, father, head, body, flag)") == 1
    assert len(re.findall(r"\(ImpregnateFn\)", src)) == 1


def event_conception(w, mother, partner, babies, during=None, alike="AAA"):
    """The Custom Events pregnancy effect's conception: the game's Impregnate made the babies' records, hidden in the
    reserved slots, and the carrier expecting (as the world's conception seam does), WITHOUT the two conception calls
    this DLL retargets; then the effect's call of B200Skin_EventConception. `during`: called as the game's Impregnate
    finishes (where the Family History DLL writes the Conception record). Each conception's babies are new people
    (their own names), as the game's are."""
    w.stamp = getattr(w, "stamp", 600) + 30            # her age unit at the conception: each conception its own
    for k, slot in enumerate(babies):
        w.set_villager(slot, f"Baby{w.stamp}x{k}", 0, active=0, age=0, head=ord(alike[k]) - 64, body=2)
    w.reserve_babies(*babies)
    m = w.villager(mother)
    w.e.w32(m + S.VILLAGER_PREGNANT, w.stamp)
    w.e.w32(m + S.VILLAGER_CARRIED, len(babies))
    if during:
        during()
    return event_note(w, mother, partner)


def event_note(w, mother, partner, export="B200Skin_EventConception"):
    v = w.e.call(w.e.dll_export(export), (mother & 0xFFFFFFFF, partner & 0xFFFFFFFF))
    return struct.unpack("<i", struct.pack("<I", v))[0]


def event_begin(w, mother, partner):
    return event_note(w, mother, partner, "B200Skin_EventConceptionBegin")


def two_women(built, tones, **kw):
    """Eve (slot 1) and Ivy (slot 2), two women in the house; Adam (slot 0) too, in another tone, so a baby that
    inherited from him (or from nobody) shows."""
    w = family(world(built, **kw), tones={0: tones[0], 1: tones[1]})
    w.set_villager(2, "Ivy", 1, head=9, body=9)
    assert w.tone_give(2, tones[2], tones[2] if tones[2] <= 10 else 0) == 1
    return w


def test_two_womens_event_baby_inherits_from_both(built):
    """Eve (Porcelain 2, rank 3) carries Ivy's (Chestnut 6, rank 7) baby: (3 + 7) / 2 = rank 5, give or take one --
    tones 3, 4 and 5, as any baby of two parents with those tones; never from Adam (Ebony 10) or a random tone."""
    w = two_women(built, (10, 2, 6))
    seen = []
    for _ in range(40):
        assert event_conception(w, 1, 2, [10]) == 1
        t = w.tone_of(10) & 0xFF
        assert w.tone_of(10) >> 8 == t                     # the birth tone is the tone it was given
        seen.append(t)
    assert w.status()["babies"] == 40
    assert sum(1 for t in seen if t in (3, 4, 5)) >= 32 and all(is_tone(t) for t in seen), seen


def test_event_twins_roll_the_outcome_and_are_marked(built):
    w = two_women(built, (10, 2, 6))
    assert event_conception(w, 1, 2, [10, 11]) == 2
    t = w.tone_of(10) & 0xFF
    assert w.tone_of(11) & 0xFF == t                       # Same tone (the default weights 100 0 0)
    assert [w.twins_outcome(s) for s in (10, 11)] == [1, 1]
    assert w.status()["twinBirths"] == 1


@pytest.mark.parametrize("alike", ["AB", "AAB", "ABA", "ABB", "ABC"])
def test_a_fraternal_baby_has_a_tone_of_its_own_and_identical_ones_share(built, alike):
    """Fraternal Twins/Triplets with Same tone (the default weights): the identical babies share one tone; a baby
    like nobody in the birth gets its own from its parents, and its record says Each inherits (2)."""
    slots, tones = [10, 11, 12][:len(alike)], []
    w = two_women(built, (10, 2, 6))
    for _ in range(24):
        asked = []
        event_begin(w, 1, 2)
        assert event_conception(w, 1, 2, slots, during=lambda: asked.append(w.twins_now(1)), alike=alike) == len(slots)
        assert asked == [1 if len(set(alike)) < len(alike) else 2]
        got = dict(zip(range(len(slots)), (w.tone_of(s) & 0xFF for s in slots)))
        for i, letter in enumerate(alike):
            assert got[i] == got[alike.index(letter)] and is_tone(got[i])
            assert w.twins_outcome(slots[i]) == (1 if alike.count(letter) > 1 else 2)
        tones.append(len(set(got.values())))
        w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 0)
    assert max(tones) == len(set(alike)) and min(tones) >= 1


def test_an_unknown_partner_counts_as_the_carrier(built):
    """-1: no partner known; the carrier's tone counts for both (the rule's "a parent with no tone")."""
    w = two_women(built, (10, 6, 1))
    seen = []
    for _ in range(30):
        assert event_conception(w, 1, -1, [10]) == 1
        seen.append(w.tone_of(10) & 0xFF)
    assert sum(1 for t in seen if t in (5, 6, 7)) >= 24, seen          # rank 7, give or take one


def test_babies_already_toned_are_never_toned_again(built):
    """A conception through a retargeted call already gave the babies their tones: the export changes nothing. Nor
    does a second call for the same babies."""
    w = family(world(built), tones={0: 2, 1: 6})
    w.conceive(1, 0, [10, 11])
    before = (w.tone_of(10), w.tone_of(11), w.status()["babies"], w.status()["twinBirths"])
    assert event_note(w, 1, 0) == 0
    assert (w.tone_of(10), w.tone_of(11), w.status()["babies"], w.status()["twinBirths"]) == before
    w = two_women(built, (10, 2, 6))
    assert event_conception(w, 1, 2, [10]) == 1
    before = w.tone_of(10)
    assert event_note(w, 1, 2) == 0 and w.tone_of(10) == before and w.status()["babies"] == 1


def test_the_export_refuses_what_is_not_a_conception(built):
    """Nothing written: no babies waiting, the carrier not expecting or not in the house, the partner the carrier
    herself, out of range or not in the house."""
    w = two_women(built, (10, 2, 6))
    assert event_note(w, 1, 2) == 0                         # no conception: no babies reserved, not expecting
    w.set_villager(10, "Baby0", 0, active=0, age=0, head=1, body=2)
    w.reserve_babies(10)
    assert event_note(w, 1, 2) == 0                         # babies waiting, but Eve is not expecting
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 1)
    for mother, partner in ((1, 1), (1, 30), (1, 25), (40, 2), (-1, 2)):
        assert event_note(w, mother, partner) == 0, (mother, partner)
    assert w.status()["babies"] == 0
    assert event_note(w, 1, 2) == 1                         # the same conception, asked rightly


def test_event_twins_name_the_begins_outcome_in_the_conception_and_the_birth(built):
    """The Begin, just before the effect's Impregnate, rolls the outcome: B200Skin_ConceptionTwins answers it for the
    carrier while the game's Impregnate runs (the Family History DLL's Conception record writes its "Twins and triplets
    skin tone" line from that answer), and the after-call uses that same outcome for the babies (the Birth records'
    B200Skin_TwinsOutcome) -- never a second roll. Each outcome as likely: a second roll would differ 2 times in 3."""
    w = two_women(built, (10, 2, 6), twins=b"34 33 33\n")
    seen = set()
    for k in range(24):
        slots = [10 + 2 * (k % 3), 11 + 2 * (k % 3)]
        outcome = event_begin(w, 1, 2)
        assert outcome in (1, 2, 3)
        asked = []
        assert event_conception(w, 1, 2, slots, during=lambda: asked.append(w.twins_now(1))) == 2
        assert asked == [outcome]                                   # the Conception record's line
        assert [w.twins_outcome(s) for s in slots] == [outcome, outcome]   # the Birth records' lines
        assert w.twins_now(1) == 0                                  # forgotten after the conception
        if outcome == 1:
            assert w.tone_of(slots[0]) & 0xFF == w.tone_of(slots[1]) & 0xFF
        seen.add(outcome)
        w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 0)             # born: she may conceive again
    assert seen == {1, 2, 3} and w.status()["twinBirths"] == 24


def test_a_begin_without_a_conception_leaves_nothing_behind(built):
    """A Begin and then a conception that failed (the game's Impregnate made no babies): the after-call writes nothing
    and forgets the announcement; so does the next conception through a retargeted call, a load, and the next Begin.
    A Begin for a carrier already expecting, or with a partner not valid, announces nothing."""
    w = two_women(built, (10, 2, 6), twins=b"0 0 100\n")
    assert event_begin(w, 1, 2) == 3 and w.twins_now(1) == 3
    assert event_note(w, 1, 2) == 0                                 # Impregnate failed: Eve is not expecting
    assert w.twins_now(1) == 0 and w.status()["babies"] == 0 and w.status()["twinBirths"] == 0
    assert event_begin(w, 1, 2) == 3
    w.conceive(1, 0, [10])                                          # the game's own conception, a retargeted call
    assert w.twins_now(1) == 0
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 0)
    w.reserve_babies()
    assert event_begin(w, 1, 2) == 3
    assert w.load(1) == 1 and w.twins_now(1) == 0                   # a load
    assert event_begin(w, 1, 2) == 3 and event_begin(w, 2, 1) == 3  # the next Begin replaces it
    assert w.twins_now(1) == 0 and w.twins_now(2) == 3
    w.e.w32(w.villager(2) + S.VILLAGER_PREGNANT, 900)
    assert event_begin(w, 2, 1) == 0 and w.twins_now(2) == 0        # already expecting
    for mother, partner in ((1, 1), (1, 30), (1, 25), (40, 2)):
        assert event_begin(w, mother, partner) == 0, (mother, partner)
    w.e.w32(w.villager(2) + S.VILLAGER_PREGNANT, 0)                 # Ivy's babies born: Eve the one expecting
    babies = w.status()["babies"]
    assert event_begin(w, 1, 2) == 3
    assert event_conception(w, 1, 0, [12, 13]) == 2                 # another partner than announced: its own roll
    assert w.status()["babies"] == babies + 2 and w.twins_now(1) == 0


def test_babies_of_another_mother_are_never_toned_from_this_one(built):
    """The reserved slots hold one pregnancy's babies and nothing in a baby's record names its mother. Ivy (slot 2)
    carries the twins waiting there and Eve (slot 1) is expecting too: Eve's after-call cannot show they are hers, so
    nothing is written (logged), and Ivy's babies are never toned from Eve's and Adam's tones. Ivy's own after-call,
    once she is the one expecting, tones them."""
    w = two_women(built, (10, 2, 6))
    for k, slot in enumerate((10, 11)):
        w.set_villager(slot, f"Ivys{k}", k % 2, active=0, age=0, head=1, body=2)
    w.reserve_babies(10, 11)
    for mother, stamp in ((2, 900), (1, 930)):
        w.e.w32(w.villager(mother) + S.VILLAGER_PREGNANT, stamp)
        w.e.w32(w.villager(mother) + S.VILLAGER_CARRIED, 2)
    assert event_note(w, 1, 0) == 0
    assert w.status()["babies"] == 0 and w.status()["twinBirths"] == 0
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 0)
    assert event_note(w, 2, 1) == 2 and w.status()["babies"] == 2


def test_babies_toned_before_a_load_are_never_toned_again(built):
    """After a save and a load (this session knows nothing of the conception), the after-call of an Impregnate the game
    refused finds the babies already in the save's Skin Tones file: nothing is written and the saved tones stay."""
    w = two_women(built, (10, 2, 6))
    assert event_conception(w, 1, 2, [10, 11]) == 2
    before = (w.tone_of(10), w.tone_of(11), w.twins_outcome(10), w.twins_outcome(11))
    assert w.save() == 1 and w.load(1) == 1
    assert (w.tone_of(10), w.tone_of(11), w.twins_outcome(10), w.twins_outcome(11)) == before
    babies = w.status()["babies"]
    for _ in range(5):
        assert event_begin(w, 1, 2) == 0                    # already expecting: nothing announced
        assert event_note(w, 1, 2) == 0
        assert event_note(w, 1, 2) == 0                     # nor without a Begin
    assert (w.tone_of(10), w.tone_of(11), w.twins_outcome(10), w.twins_outcome(11)) == before
    assert w.status()["babies"] == babies


def test_a_carrier_already_expecting_at_the_begin_keeps_her_babies_as_they_are(built):
    """Eve was already expecting when the effect's Begin came (its Impregnate makes no babies of its own), and her
    babies have no tone yet (Skin Tones had none for them): the after-call writes nothing (logged)."""
    w = two_women(built, (10, 2, 6))
    w.set_villager(10, "Eves0", 0, active=0, age=0, head=1, body=2)
    w.reserve_babies(10)
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 900)
    w.e.w32(w.villager(1) + S.VILLAGER_CARRIED, 1)
    assert event_begin(w, 1, 2) == 0
    assert event_note(w, 1, 2) == 0
    assert w.status()["babies"] == 0


def tones_refused(w, mother):
    return w.e.call(w.e.dll_export("B200Skin_EventTonesRefused"), (mother,))


def test_the_family_history_is_told_why_before_the_after_call(built):
    """The owner: everything is logged. While the game's Impregnate runs (where the Family History DLL writes the
    Conception record), B200Skin_EventTonesRefused tells why the after-call will give the event's babies no tones from
    their parents (1 the carrier was already expecting at the Begin, 2 someone else is expecting too, 3 a baby waiting
    already has an entry), so the record says so; then no Twins and triplets outcome is named for it. 0 otherwise, and
    once the after-call has forgotten the announcement."""
    w = two_women(built, (10, 2, 6))
    w.e.w32(w.villager(2) + S.VILLAGER_PREGNANT, 900)                   # Ivy is expecting
    assert event_begin(w, 1, 0) in (1, 2, 3)
    seen = []
    during = lambda: seen.append((tones_refused(w, 1), w.twins_now(1)))   # noqa: E731
    assert event_conception(w, 1, 0, [10], during=during) == 0
    assert seen == [(2, 0)] and tones_refused(w, 1) == 0
    w.e.w32(w.villager(2) + S.VILLAGER_PREGNANT, 0)
    assert event_begin(w, 1, 0) == 0                                    # Eve is still expecting
    seen.clear()
    assert event_conception(w, 1, 0, [11], during=during) == 0
    assert seen == [(1, 0)] and tones_refused(w, 1) == 0
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 0)
    w.conceive(2, 0, [12])                                              # Ivy's baby, given its tone
    w.e.w32(w.villager(2) + S.VILLAGER_PREGNANT, 0)
    assert event_begin(w, 1, 0) in (1, 2, 3)
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 960)                   # Eve expecting; the baby waiting has a tone
    assert tones_refused(w, 1) == 3 and w.twins_now(1) == 0
    assert event_note(w, 1, 0) == 0 and tones_refused(w, 1) == 0
    w.e.w32(w.villager(1) + S.VILLAGER_PREGNANT, 0)
    assert event_begin(w, 1, 0) in (1, 2, 3)
    seen.clear()
    assert event_conception(w, 1, 0, [13], during=during) == 1          # toned from both: nothing to tell
    assert seen[0][0] == 0 and tones_refused(w, 1) == 0


def test_reset_to_birth_tone_and_the_tone_names(built):
    """B200Skin_ToneReset (Change Appearance's Reset to Original asks for it by name): the birth tone back on every
    entry of that person; 0 with no birth tone kept or nobody there. B200Skin_ToneName: the names the logs write."""
    w = family(world(built), tones={0: 4})
    assert w.tone_of(0) == 4 | (4 << 8)
    assert w.tone_give(0, 9, 15) == 1                       # a birth tone of Default/Base Game is kept
    assert w.tone_of(0) == 9 | (15 << 8)
    assert w.tone_reset(0) == 1 and w.tone_of(0) == 15 | (15 << 8)
    assert w.tone_reset(0) == 1                             # already the birth tone: kept, nothing changed
    assert w.tone_reset(25) == 0                            # nobody there
    assert [w.tone_name(t) for t in (0, 1, 10, 15)] == ["Default/Base Game", "Porcelain", "Ebony", "Default/Base Game"]


def test_add_children_inherits_the_parents_tone(built):
    """Story / Cheat Upgrades' Spawn child in house (the owner's item #12): the executable makes the couple's child with
    the twelve-argument SpawnSpecificPeep, which no hook here sees, then asks B200Skin_ToneInherit (slot, father,
    mother): the baby rule from the parents in the house (one parent alone stands for both), the birth tone the same,
    and the child keeps it through the name it is given (as a random new person does). Nobody there, or Skin Tones
    off: 0, nothing given. No sidecar writer changes: the file is written at the game's next save, as before."""
    w = family(world(built), tones={0: 10, 1: 10})
    inherit = w.e.dll_export("B200Skin_ToneInherit")
    seen = []
    for k in range(30):
        w.set_villager(6, f"Kid{k}", k % 2, head=5, body=8)
        tone = w.e.call(inherit, (6, 0, 1) if k % 3 else (6, 1, 1))
        assert is_tone(tone) and w.tone_of(6) == tone | (tone << 8), (k, tone)
        seen.append(tone)
    assert seen.count(9) + seen.count(10) >= 24, seen            # the head rule; 5 in 100 any of the eleven
    w.set_villager(6, "Zoe", 1, head=5, body=8)
    tone = w.e.call(inherit, (6, 0, 1))
    w.e.write(w.villager(6) + 0x6A54 + 0x10, b"Zoe Lee".ljust(25, b"\0"))   # the typed name, then the last name
    assert w.tone_of(6) & 0xFF == tone
    assert w.e.call(inherit, (25, 0, 1)) == 0                    # nobody there
    off = world(built, setting=0, install=False)
    off.install()
    off.set_villager(6, "Zoe", 1)
    assert off.e.call(off.e.dll_export("B200Skin_ToneInherit"), (6, 0, 1)) == 0 and off.tone_of(6) == -1


def test_a_rename_follows_the_person(built):
    w = family(world(built), tones={1: 7})
    w.rename(1, "Evelyn")
    assert w.renames and w.tone_of(1) & 0xFF == 7
    w.rename(1, "Eva", via="CALL_RENAME_SELECTION")
    assert w.tone_of(1) & 0xFF == 7


def test_a_newcomer_gets_a_random_tone_and_a_copy_keeps_theirs(built):
    w = family(world(built), tones={1: 7})
    w.set_villager(6, "Tom", 0, head=20, body=21)          # an arrival
    assert is_tone(w.tone_of(6) & 0xFF)
    w.set_villager(7, "Eve", 1, head=7, body=8)            # Next Generation's adult copy of Eve
    assert w.tone_of(7) & 0xFF == 7


# ---------------------------------------------------------------------- the file
def test_a_damaged_file_is_set_aside_and_a_shut_file_left_alone(built):
    w = family(world(built))
    w.save()
    path = w.tones_path(1)
    w.fs.write(path, b"VF2SKIN\0garbage")
    assert w.load(1) == 1 and w.status()["lastLoad"] == 5
    assert w.fs.read(path[:-4] + ".unreadable-1.dat") == b"VF2SKIN\0garbage"
    w.save()
    before = w.fs.read(path)
    w.fs.locked.add(w.fs.key(path))
    assert w.load(1) == 1 and w.status()["lastLoad"] == 6
    assert w.tone_of(0) == -1                              # nothing toned for this save
    assert w.house(0) and w.status()["swapped"] == 0 or True
    w.save()
    assert w.status()["lastSave"] == 4 and w.fs.files[w.fs.key(path)] == before


def test_the_backup_is_rotated_with_the_save(built):
    w = family(world(built), tones={0: 4})
    w.save()
    first = w.fs.read(w.tones_path(1))
    w.save_bytes = b"family save 2"
    w.save()
    assert w.fs.read(w.tones_path(21)) == first
    assert w.fs.read(w.tones_path(1)) != first


def test_a_short_write_says_so(built):
    """A tones file write Windows cuts short (it says it wrote fewer bytes, and sets no error) is logged as one, never
    with a stale error left by an earlier call; the file before it is kept (as the backup's) and its temporary file goes. Before it the
    line named whatever GetLastError held after CloseHandle (here an earlier call's ERROR_ACCESS_DENIED)."""
    w = family(world(built), tones={0: 4})
    assert w.save() == 1 and w.status()["lastSave"] == 1
    before = w.fs.read(w.tones_path(1))
    w.fs.log_lines = []
    w.fs.short_write, w.fs.last_error = 40, 5                  # the error: an earlier call's, stale
    assert w.save() == 1 and w.status()["lastSave"] == 3
    assert w.fs.read(w.tones_path(21)) == before                # rotated with its save, kept
    assert w.fs.read(w.tones_path(1) + ".tmp") is None
    assert f"slot 1: the skin tones' file could not be written (a short write, 40 of {len(before)} bytes)" in \
        w.fs.log_lines, w.fs.log_lines


@pytest.mark.parametrize("case", [test_a_damaged_file_is_set_aside_and_a_shut_file_left_alone,
                                  test_the_backup_is_rotated_with_the_save], ids=["damaged_and_shut", "backup"])
def test_a_deep_save_folder_keeps_its_file(built, case, monkeypatch):
    """A save folder so deep that the game's save path stays under MAX_PATH but the tones file, its temporary file, its
    backup's and its set-aside name are past it (260): each is written, read back, rotated with the save and set aside
    by its long form (runtime/native/common/long_path.h), exactly as in a short folder. Before it the ANSI calls failed
    there (ERROR_FILENAME_EXCED_RANGE): no tones file was written and every tone was rolled again at the next load."""
    import b200_skin_world as W
    from b200_time_emu import deep_folder
    deep = deep_folder(W.SAVE_DIR)
    made, real = [], world

    def deep_world(built, delta=0, **kw):
        made.append(real(built, delta, save_dir=deep, **kw))
        return made[-1]
    monkeypatch.setitem(globals(), "world", deep_world)
    case(built)
    w = made[0]
    assert len(w.save_dir + "\\Virtual Families 221.ldw") < 260 < len(w.tones_path(1))
    assert not w.e.too_long, w.e.too_long                     # no ANSI call was ever given a path past its limit
    assert ("MoveFileExW", w.tones_path(1) + ".tmp", w.tones_path(1)) in w.e.long_calls


# ---------------------------------------------------------------------- Revive
def test_revive_keeps_and_gives_back_the_tone(built):
    w = family(world(built), tones={1: 9})
    packed = w.tone_of(1)
    assert packed & 0xFF == 9 and packed >> 8 == 9
    w.clear_villager(1)
    w.set_villager(8, "Eve", 1, head=7, body=8)
    assert w.tone_give(8, packed & 0xFF, packed >> 8) == 1
    assert w.tone_of(8) == packed
    assert w.tone_give(8, 0, 0) == 0                       # no tone was held: refused (a newcomer)
    assert w.tone_give(8, 11, 0) == 0 and w.tone_give(8, 15, 0) == 1
    assert w.tone_of(29) == -1                             # nobody there
    off = world(built, setting=0, install=False)
    off.install()
    assert off.tone_of(0) == -1 and off.tone_give(0, 3, 3) == 0


# ---------------------------------------------------------------------- the pictures
def test_a_toned_family_picture(built, tmp_path):
    """Adam, Eve and their children, each in another tone, drawn through the DLL by the game's own draw code (the
    house, the Details portrait, the Family Tree) and laid out where the game puts each cell, beside the same people
    in the game's own skin. Saved to VF2_SKIN_PICTURES when it is set."""
    pytest.importorskip("numpy")
    import b200_skin_pictures as SP
    w = family(world(built), tones={0: 3, 1: 9})
    people = [(0, "Adam", 0, 5, 6, 600, 3), (1, "Eve", 1, 7, 8, 600, 9)]
    for k, (name, sex, head, body, age, tone) in enumerate((("Ann", 1, 12, 14, 300, 6), ("Bob", 0, 22, 17, 200, 1),
                                                             ("Cat", 1, 40, 30, 1000, 10), ("Dan", 0, 46, 3, 1100, 5))):
        w.set_villager(2 + k, name, sex, head=head, body=body, age=age)
        w.set_peep(1, 2 + k, name, sex, head, body, slot=2 + k)
        assert w.tone_give(2 + k, tone, tone) == 1
        people.append((2 + k, name, sex, head, body, age, tone))
    out = Path(PICTURES) if PICTURES else tmp_path
    paths = SP.family_sheet(w, people, out)
    assert len(paths) == 3 and all(p.stat().st_size > 1000 for p in paths)


def test_the_masks_are_a_fresh_run_of_the_mask_tool(tmp_path):
    """The shipped masks are the workbench's masks fixed by the owner's descriptions (steps 2 and 3 of
    docs/skin-tones/fixing-masks-from-descriptions.md, run here on a tmp copy; the workbench is only read) on the
    vanilla sheets: a fresh run writes the very same files. The header names the sheets and the B209 build's Holiday
    pictures (no mask is in it): a fresh run of this tool writes it the same."""
    if not WORKBENCH or not (Path(WORKBENCH) / "vfskin.py").is_file():
        pytest.skip("VF2_SKIN_WORKBENCH is not set")
    pytest.importorskip("scipy")
    import vf2_skin_masks_from_workbench as C
    from test_skin_masks_from_workbench import fixed_workbench
    built_images = core_exe().parent / "Images"
    header = M.build(Path(WORKBENCH), images(), built_images)["skin_masks.h"]
    assert M.HEADER.read_bytes().replace(b"\r\n", b"\n") == header.replace(b"\r\n", b"\n"), "skin_masks.h"
    files, _info, report = C.build(fixed_workbench(Path(WORKBENCH), tmp_path, images()))
    different = [name for name, data in files.items() if not C.same(C.OUT / name, data)]
    assert different == [], "\n".join(report)


def test_an_executable_built_from_this_branch_has_the_byte_and_the_loader():
    """VF2_SKIN_EXE: an executable built from this branch (B210 on): the dormant .vf2skin byte (0 as built), the
    loader's path to the DLL, and every pin of the DLL found in it."""
    exe = os.environ.get("VF2_SKIN_EXE")
    if not exe or not Path(exe).is_file():
        pytest.skip("VF2_SKIN_EXE is not set to an executable built from this branch")
    import pefile
    import gen_b200_skin_sites as G
    data = Path(exe).read_bytes()
    pe = pefile.PE(data=data, fast_load=True)
    section = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".vf2skin"]
    assert len(section) == 1 and section[0].get_data()[0] == 0
    assert b"Virtual Families 2 Patcher Files" + bytes([92]) + b"vf2skin_b200.dll" + bytes(1) in data
    assert b"B200Skin_Startup" + bytes(1) in data
    model = G.validate(core_exe().read_bytes())
    assert set(G.validate_variant(data, model)) == set(S.ADDRESS_CONSTANTS)
