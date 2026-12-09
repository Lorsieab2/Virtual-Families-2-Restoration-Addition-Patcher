"""The rows and buttons the patcher adds to Virtual Families 2's own screens never sit on each other or on the game's
own controls (the owner, 2026-12-08: "Make sure the buttons arent jumbled!!").

What the patcher adds to a game screen (everything else it shows is a Windows dialog of its own, checked by
tests/test_b200_dialog_layout.py):

* the Special Upgrades page of the store (gServicesList, category 14h): rows appended after the game's six. The
  store places a row by its index in the list (CScrollingStoreScene), so each added row needs its own index, its
  own item record (itemInfo, 36 bytes per item id) and its own title and description strings; the page's row count
  (GetCategoryItemCount) and the bound GetCategoryItem checks (`cmp esi, imm8; ja`) must both be the list's length,
  never past it (the arrays that follow gServicesList are the Details screen's lists);
* the Details screen's Upgrade Me! store (gAdultPeepUpgradeList, gKidPeepUpgradeList): the details_only rows, under
  the same rules;
* the Options (Settings) dialog: the Time Controls button (vf2time_b200.dll, AddTimeButton), built the way the
  constructor builds Evict, at x = B200TC_OPTIONS_TIME_X on the Done / Evict row.

The Options dialog's frame, from the game's own code (B200 core, theOptionsDialog constructor 0x4A5D00 and
DrawNoFadeScene 0x4A6290):
* SetTiling(grid, 640, 498): ldwTiledBackground's 64-pixel tiles and theGame::Init's shadows (right 12, bottom 18;
  src/vf2_art_ui.tile_grid) make the scene 11 x 64 - 12 = 692 wide and 9 x 64 - 18 = 558 high;
* the drawn content's origin is [this+84h] = (sceneW - 640) / 2, [this+8Ch] = (sceneH - 498) / 2 (0x4A5E6A..0x4A5EB7);
  every label, choice and slider is drawn at most 1A9h = 425 below it (0x4A65A3);
* Done: ((sceneW / 2) - (w / 2), sceneH - h - 1Eh) (0x4A5F75..0x4A5FA1); Evict: (1D2h, the same y) (0x4A6000);
  the four check boxes: (10Bh / 163h / 1BBh / 213h, [this+8Ch] + 4Bh) (0x4A607D..0x4A61EC);
* Done, Evict and Time Controls share the art 128h (btn_green.png, 436 x 34 in three cells: 145 x 34).

Layers:
* always: the generator's rows and the layout above (as the DLL's constants give it);
* with VF2_B200_CORE_EXE and / or VF2_B200_MATRIX_GLOB: the built executables' own lists and bounds, the Options
  constructor's constants and the button art beside the executable. Read only; nothing here starts the game.
"""
from __future__ import annotations

import glob
import os
import struct
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "runtime"))

import b200_time_sites as S  # noqa: E402
import patch_mobile_furniture_pack as G  # noqa: E402
import vf2_art_ui as U  # noqa: E402

STOCK_SERVICES = (0x111, 0x112, 0x113, 0x115, 0x116, 0x114)
STOCK_ADULT_PEEP = (0x10C, 0x10D, 0x10E, 0x10F, 0x110)
STOCK_KID_PEEP = (0x10B, 0x10C, 0x10D, 0x10E)


# ===================================================================== helpers
def intersects(a, b) -> bool:
    """Two (left, top, right, bottom) rectangles, right and bottom exclusive, share a pixel."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def added_rows(cheats: bool) -> list:
    saved = G.ENABLE_CHEAT_UPGRADES
    try:
        G.ENABLE_CHEAT_UPGRADES = cheats
        return list(G.special_upgrades_added_ids())
    finally:
        G.ENABLE_CHEAT_UPGRADES = saved


def row_strings() -> dict:
    """item id -> (title string, description string) as patch_visible_special_upgrades writes the records."""
    strings = {i: (0x2C + i - 0x117, G.visible_special_upgrade_desc_id_for(i - 0x117))
               for i in G.MOBILE_SPECIAL_UPGRADE_ITEM_IDS}
    for item, key in ((G.REVIVE_ITEM_ID, "Revive"), (G.PICK_EVENT_ITEM_ID, "PickEvent"),
                      (G.CUSTOM_EVENTS_ITEM_ID, "CustomEvents"), (G.STORY_ITEM_ID, "Story")):
        strings[item] = (G.patch_text_string_id(f"eString_{key}Title"),
                         G.patch_text_string_id(f"eString_{key}Description"))
    for index, item in enumerate(G.CHEAT_UPGRADE_ITEMS):
        strings[item["item_id"]] = G.cheat_upgrade_string_ids_for_entry(index)
    return strings


def other_item_ids() -> dict:
    """Every other item id the generator gives an item record: id -> what it is."""
    other: dict = {}

    def add(name, ids):
        for item in ids:
            other.setdefault(item, name)

    add("furniture", [G.item_id_for(i) for i in range(len(G.ITEMS))])
    add("added furniture", [i["item_id"] for i in G.NEW_FURNITURE_ITEMS])
    add("invisible outdoor item", [i["item_id"] for i in G.INVISIBLE_OUTDOOR_ITEMS])
    add("outfit", [G.outfit_item_id_for_body(g, b) for g in G.OUTFIT_STORE_GENDER_ITEM_BASES
                   for b in G.OUTFIT_STORE_BODY_VALUES])
    add("hairstyle", [G.head_item_id_for_head(g, h) for g in G.HEAD_STORE_GENDER_ITEM_BASES
                      for h in G.HEAD_STORE_HEAD_VALUES])
    add("house renovation", list(G.MOBILE_RENOVATION_PC_ITEM_IDS) + list(G.AI_BATHROOM2_PC_ITEM_IDS))
    add("stock Special Upgrade", STOCK_SERVICES)
    return other


# ---------------------------------------------------------------- the Options dialog
BUTTON_W, BUTTON_H = 436 // 3, 34           # btn_green.png (art 128h): three 145 x 34 cells
EVICT_X = 0x1D2
DIALOG_W, DIALOG_H = 0x280, 0x1F2           # SetTiling(grid, 640, 498)
CHECKBOX_XS = (0x10B, 0x163, 0x1BB, 0x213)  # ids 5..8
CHECKBOX_DY = 0x4B
CHECKBOX_SIZE = 35                          # CheckboxStrip.png: 70 x 35 in two cells
LABELS_DY_MAX = 0x18B                       # the lowest row drawn across the dialog (the Pause Game label), from [this+8Ch]
CHOICE_DX, CHOICE_DY = 0xF0, 0x186          # the Pause Game row's two pictures (dialog x + 240 and + 328) ...
CHOICE_TEXT_DY = 0x1A9                      # ... and their Yes / No under them (DrawString at the same x)
FONT_H_MAX = 60                             # more than any of the game's fonts is tall


def options_scene() -> tuple:
    """The Options scene's size: SetTiling's 640 x 498 in 64-pixel tiles, less the shadows (12 right, 18 bottom)."""
    cols, rows = U.tile_grid(DIALOG_W, DIALOG_H)
    return cols * U.TILE - U.SHADOW_RIGHT, rows * U.TILE - U.SHADOW_BOTTOM


def options_layout(scene_w: int, scene_h: int, w: int = BUTTON_W, h: int = BUTTON_H) -> dict:
    y = scene_h - h - S.OPTIONS_BUTTON_BOTTOM_MARGIN            # Done's, Evict's and AddTimeButton's y
    done_x = (scene_w // 2) - (w // 2)                          # (sceneW >> 1) - (w >> 1), as 0x4A5F84..0x4A5F91
    top = (scene_h - DIALOG_H) // 2                             # [this+8Ch]
    rects = {
        "Done": (done_x, y, done_x + w, y + h),
        "Evict": (EVICT_X, y, EVICT_X + w, y + h),
        "Time Controls": (S.OPTIONS_TIME_X, y, S.OPTIONS_TIME_X + w, y + h),
    }
    for k, x in enumerate(CHECKBOX_XS):
        cy = top + CHECKBOX_DY
        rects[f"check box {k + 5}"] = (x, cy, x + CHECKBOX_SIZE, cy + CHECKBOX_SIZE)
    # what DrawNoFadeScene draws: every row down to the Pause Game label, across the whole dialog; under it only
    # that row's two pictures and their Yes / No, from dialog x + 240 rightwards
    left = (scene_w - DIALOG_W) // 2                            # [this+84h]
    rects["drawn rows"] = (0, 0, scene_w, top + LABELS_DY_MAX + FONT_H_MAX)
    rects["drawn Pause Game choices"] = (left + CHOICE_DX, top + CHOICE_DY, scene_w,
                                         top + CHOICE_TEXT_DY + FONT_H_MAX)
    return rects


# ===================================================================== always: the store rows
@pytest.mark.parametrize("cheats", (False, True), ids=("without Cheat Upgrades", "with Cheat Upgrades"))
def test_every_special_upgrades_row_has_its_own_index(cheats):
    rows = added_rows(cheats)
    listed = list(STOCK_SERVICES) + rows
    dups = [hex(i) for i, n in Counter(listed).items() if n > 1]
    assert not dups, f"two Special Upgrades rows would show the same item: {dups}"
    saved = G.ENABLE_CHEAT_UPGRADES
    try:
        G.ENABLE_CHEAT_UPGRADES = cheats
        assert G.special_upgrades_list_count() == len(listed)
    finally:
        G.ENABLE_CHEAT_UPGRADES = saved
    # GetCategoryItem's bound is `cmp esi, imm8` (sign-extended, then `ja`): past 127 it would read every index
    assert len(listed) - 1 <= 0x7F
    # the Details-only rows are on the Details screen's lists, never on this page
    assert not set(rows) & set(G.DETAILS_VILLAGER_CHEAT_ITEM_IDS)


def test_every_added_row_has_its_own_item_record():
    rows = added_rows(True) + list(G.DETAILS_VILLAGER_CHEAT_ITEM_IDS)
    assert len(set(rows)) == len(rows)
    other = other_item_ids()
    clash = {hex(i): other[i] for i in rows if i in other}
    assert not clash, f"an added row shares its item record with: {clash}"
    assert all(0 < i <= G.INVENTORY_ITEMINFO_LAST_ITEM_ID for i in rows)


def test_every_added_row_has_its_own_title_and_description():
    strings = row_strings()
    rows = added_rows(True) + list(G.DETAILS_VILLAGER_CHEAT_ITEM_IDS)
    assert set(rows) <= set(strings)
    used = [s for item in rows for s in strings[item]]
    dups = [hex(s) for s, n in Counter(used).items() if n > 1]
    assert not dups, f"two rows would show the same words: {dups}"
    names = [item["name"] for item in G.CHEAT_UPGRADE_ITEMS]
    assert len(set(names)) == len(names)


def test_the_details_rows_fit_the_details_lists():
    added = list(G.DETAILS_VILLAGER_CHEAT_ITEM_IDS)
    assert len(set(added)) == len(added)
    for stock in (STOCK_ADULT_PEEP, STOCK_KID_PEEP):
        assert not set(added) & set(stock)
        assert len(stock) + len(added) - 1 <= 0x7F
    assert [n for _s, n in G.PEEP_UPGRADE_LIST_SYMBOLS] == [len(STOCK_ADULT_PEEP), len(STOCK_KID_PEEP)]


# ===================================================================== always: the Options dialog
def test_the_options_scene_is_the_tiled_frame():
    assert options_scene() == (692, 558)
    assert S.OPTIONS_TIME_X == 30 and S.OPTIONS_BUTTON_BOTTOM_MARGIN == 0x1E
    assert S.OPTIONS_BUTTON_IMAGE == 0x128


@pytest.mark.parametrize("scene", ("tiled", "emulator"))
def test_the_time_controls_button_overlaps_nothing(scene):
    """At the game's frame (692 x 558) and at the emulator's stand-in (640 x 498, tests/b200_time_scenarios.py)."""
    size = options_scene() if scene == "tiled" else (DIALOG_W, DIALOG_H)
    rects = options_layout(*size)
    if scene == "emulator":
        assert rects["Time Controls"][:2] == (30, 434) and rects["Done"][0] == 248
        # the stand-in has no frame or drawn content to check against
        rects = {k: v for k, v in rects.items() if k in ("Done", "Evict", "Time Controls")}
    time = rects["Time Controls"]
    for name, rect in rects.items():
        if name != "Time Controls":
            assert not intersects(time, rect), (name, time, rect)
    # Done, Evict and Time Controls on one row, in order, apart
    assert rects["Time Controls"][2] < rects["Done"][0] < rects["Done"][2] < rects["Evict"][0]
    # inside the visible box (the shadows are outside it)
    w, h = size
    visible_w = w - (U.SHADOW_RIGHT if scene == "tiled" else 0)
    visible_h = h - (U.SHADOW_BOTTOM if scene == "tiled" else 0)
    for name in ("Done", "Evict", "Time Controls"):
        left, top, right, bottom = rects[name]
        assert 0 <= left and right <= visible_w and 0 <= top and bottom <= visible_h, (name, rects[name])


def test_the_stock_options_controls_do_not_overlap_each_other():
    rects = options_layout(*options_scene())
    names = [n for n in rects if not n.startswith("drawn")]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert not intersects(rects[a], rects[b]), (a, b)


def test_a_wider_button_art_still_keeps_time_controls_clear():
    """The art is 145 x 34; a replacement up to 180 x 40 (the room Evict has before the dialog's edge is 214) still
    leaves the Time Controls button clear of Done and of everything the dialog draws. Done is centred on the scene
    (346), so the gap Done - Time Controls is always wider than Done - Evict."""
    scene_w, scene_h = options_scene()
    for w in range(BUTTON_W, 181):
        for h in range(BUTTON_H, 41):
            rects = options_layout(scene_w, scene_h, w=w, h=h)
            for name, rect in rects.items():
                if name != "Time Controls":
                    assert not intersects(rects["Time Controls"], rect), (w, h, name)
            gap_time = rects["Done"][0] - rects["Time Controls"][2]
            gap_evict = rects["Evict"][0] - rects["Done"][2]
            assert gap_time > gap_evict, (w, gap_time, gap_evict)


def test_the_time_button_is_placed_from_the_constants_checked_here():
    text = (ROOT / "runtime/native/b200time/b200time_time.inc").read_text(encoding="utf-8")
    add = text[text.index("static void __cdecl AddTimeButton("):]
    add = add[:add.index("\n}\n")]
    assert "ldwPoint pos = { (int)B200TC_OPTIONS_TIME_X," in add
    assert "(bottom - top) - height - (int)B200TC_OPTIONS_BUTTON_BOTTOM_MARGIN };" in add
    assert "GetImageGrid(GraphicsGet(), B200TC_OPTIONS_BUTTON_IMAGE)" in add
    assert add.count("ButtonCtor(") == 1 and add.count("AddControl(") == 1
    # no other companion DLL adds a control to a game scene
    native = ROOT / "runtime" / "native"
    for path in sorted(native.rglob("*")):
        if path.suffix not in (".cpp", ".inc", ".c") or "b200time" in path.parts:
            continue
        code = path.read_text(encoding="utf-8", errors="replace")
        assert "AddControl(" not in code and "ButtonCtor(" not in code, path


# ===================================================================== with the executables
def executables() -> list:
    found = []
    core = os.environ.get("VF2_B200_CORE_EXE")
    if core and Path(core).is_file():
        found.append(Path(core))
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    if pattern:
        found += [Path(p) for p in sorted(glob.glob(pattern))]
    return found


EXES = executables()


def need_exes():
    if not EXES:
        pytest.skip("VF2_B200_CORE_EXE / VF2_B200_MATRIX_GLOB name no executable")


def image(path: Path):
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(str(path), fast_load=True)
    return pe.OPTIONAL_HEADER.ImageBase, pe.get_memory_mapped_image()


def bounded_lists(base: int, img: bytes, stock: tuple) -> list:
    """Each array that starts with `stock` and is read as `cmp esi, n; ja ...; mov eax, [esi*4 + array]`:
    (address, the n + 1 entries the code can read)."""
    pattern = struct.pack(f"<{len(stock)}I", *stock)
    out = []
    at = img.find(pattern)
    while at >= 0:
        ref = b"\x8B\x04\xB5" + struct.pack("<I", base + at)
        r = img.find(ref)
        while r >= 0:
            cmp = img[r - 9:r - 6]
            if cmp[:2] == b"\x83\xFE" and img[r - 6:r - 4] == b"\x0F\x87":
                n = cmp[2]
                assert n < 0x80, "the bound is sign-extended"
                out.append((base + at, list(struct.unpack_from(f"<{n + 1}I", img, at))))
            r = img.find(ref, r + 1)
        at = img.find(pattern, at + 1)
    return out


@pytest.mark.parametrize("exe", EXES or [None], ids=[p.parent.name for p in EXES] or ["none"])
def test_the_built_special_upgrades_page_has_one_index_per_row(exe):
    need_exes()
    base, img = image(exe)
    lists = bounded_lists(base, img, STOCK_SERVICES)
    assert len(lists) == 1, "gServicesList and its one bounded reader"
    _at, rows = lists[0]
    assert tuple(rows[:6]) == STOCK_SERVICES
    dups = [hex(i) for i, n in Counter(rows).items() if n > 1]
    assert not dups, f"{exe.parent.name}: rows share an index's item: {dups}"
    if "B200" not in exe.name:                       # the core B200 predates Revive and the rows after it
        assert rows[6:] in (added_rows(False), added_rows(True)), [hex(i) for i in rows[6:]]


@pytest.mark.parametrize("exe", EXES or [None], ids=[p.parent.name for p in EXES] or ["none"])
def test_the_built_details_lists_have_one_index_per_row(exe):
    need_exes()
    base, img = image(exe)
    for stock in (STOCK_ADULT_PEEP, STOCK_KID_PEEP):
        lists = bounded_lists(base, img, stock)
        assert len(lists) == 1, stock
        _at, rows = lists[0]
        assert tuple(rows[:len(stock)]) == stock
        assert len(set(rows)) == len(rows), [hex(i) for i in rows]
        assert set(rows[len(stock):]) <= set(G.DETAILS_VILLAGER_CHEAT_ITEM_IDS)


@pytest.mark.parametrize("exe", EXES or [None], ids=[p.parent.name for p in EXES] or ["none"])
def test_the_built_options_dialog_has_the_layout_checked_here(exe):
    need_exes()
    _base, img = image(exe)
    # SetTiling(grid, 640, 498): push 1F2h; push 280h
    size = b"\x68" + struct.pack("<I", DIALOG_H) + b"\x68" + struct.pack("<I", DIALOG_W)
    # Evict: push 1D2h; push 128h (its x and its art)
    evict = b"\x68" + struct.pack("<I", EVICT_X) + b"\x68" + struct.pack("<I", S.OPTIONS_BUTTON_IMAGE)
    assert img.count(evict) == 1
    e = img.index(evict)
    s = img.rfind(size, 0, e)
    assert 0 < e - s < 0x300, "the dialog's size is set in the same constructor"
    ctor = img[s:e + 0x200]
    # Done's and Evict's y: sceneH - h - 1Eh (sub eax / sub ecx, 1Eh), the centring maths of the drawn content
    assert b"\x83\xE8\x1E" in ctor and b"\x83\xE9\x1E" in ctor
    assert b"\x2D" + struct.pack("<I", DIALOG_W) in img[s - 0x100:e] and b"\x2D" + struct.pack("<I", DIALOG_H) in img[s - 0x100:e]
    # the check boxes' x and their row (dialog top + 4Bh)
    for x in CHECKBOX_XS:
        assert b"\x68" + struct.pack("<I", x) in ctor, hex(x)
    assert ctor.count(b"\x83\xC1" + bytes([CHECKBOX_DY])) == len(CHECKBOX_XS)


@pytest.mark.parametrize("exe", EXES or [None], ids=[p.parent.name for p in EXES] or ["none"])
def test_the_button_art_beside_the_executable_is_the_size_checked_here(exe):
    need_exes()
    art = exe.parent / "Images" / "btn_green.png"
    if not art.is_file():
        pytest.skip(f"no Images folder beside {exe.parent.name}")
    head = art.read_bytes()[:24]
    width, height = struct.unpack(">II", head[16:24])
    assert (width // 3, height) == (BUTTON_W, BUTTON_H)
    box = exe.parent / "Images" / "CheckboxStrip.png"
    if box.is_file():
        bw, bh = struct.unpack(">II", box.read_bytes()[16:24])
        assert (bw // 2, bh) == (CHECKBOX_SIZE, CHECKBOX_SIZE)
