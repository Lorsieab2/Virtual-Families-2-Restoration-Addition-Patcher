"""The Picture Maker (src/vf2_picture_maker.py, src/vf2_people_pictures.py, src/vf2_picture_image.py).

Always run: the parts offered, life stages by age, the order things are drawn in, the PNG sizes, transparency,
the patched and the original look, an empty save, the tool tray's outfits and their Outfit Pictures file, and
"Save the whole family..." (its button, its messages and Cancel; with the original game, every picture it saves).

Run with the B200 desktop object files (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR) and the original game
(work/vanilla_runtime_payload or VF2_VANILLA_GAME_DIR), else skipped: the game's own code run under emulation
(tests/vf2_people_emu.py) -- CAnimManager::LoadAssets (src/vf2_people_links.json must be what it builds),
GetScaledLinkTo{Next,Prev}Pt, DrawDetailVillager, DrawEventVillager, DrawVillager with DrawCarriedItems,
CFamilyTreeScene::DrawPeep and CInventoryManager::DrawItem (every draw the Picture Maker plans must be the one the
game makes) and BlitRectWithAlpha (every scaled pixel must be the game's) -- and a pixel-exact comparison of
whole pictures with a reference composited independently (Pillow) from the game's sheets.

With a patched game (the folder of VF2_B200_CORE_EXE), the patcher's expansion outfits are checked pixel for
pixel against the patcher's own frames.

Carried items: every cell of carrying.png and collectables_small.png is offered and named, with whether the game
carries it (src/vf2_carried_items.json must be what tests/vf2_carry_scan.py reads from every PlanToCarry call in
the objects, and the patcher's own carries what its generator plans); DrawVillager with DrawCarriedItems is run
for every carried value, several frames, body positions, ages and sexes, and must draw exactly what the Picture
Maker plans; whole pictures with carried items are compared pixel for pixel with an independent composite.
"""
from __future__ import annotations

import gzip
import os
import struct
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("UC_IGNORE_REG_BREAK", "1")

import vf2_people_pictures as pp  # noqa: E402
import vf2_picture_image as pi  # noqa: E402
import vf2_picture_maker as pm  # noqa: E402

OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or ROOT / "work" / "desktop_obj_files")
GAME_DIR = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
FIXTURES = ROOT / "tests" / "fixtures" / "vf2_saves"
HAVE_GAME = (GAME_DIR / "Images" / "female_bodies00.png").is_file() and (GAME_DIR / "Assets" / "animpts.dat").is_file()
HAVE_OBJECTS = (OBJ_DIR / "AnimManager.obj").is_file() and (OBJ_DIR / "Villager.obj").is_file()

needs_game = pytest.mark.skipif(not HAVE_GAME, reason="no original game folder (work/vanilla_runtime_payload)")
needs_code = pytest.mark.skipif(not (HAVE_GAME and HAVE_OBJECTS),
                                reason="no B200 desktop object files or no original game folder")


def _patched_game() -> Path | None:
    candidates = [Path(os.environ[name]).parent for name in ("VF2_B200_CORE_EXE", "VF2_KIDS_EXE")
                  if os.environ.get(name)]
    for folder in candidates:
        if pp.GameArt(folder).patched and pp.GameArt(folder).present():
            return folder
    return None


@pytest.fixture(scope="module")
def rig():
    if not (HAVE_GAME and HAVE_OBJECTS):
        pytest.skip("no B200 desktop object files or no original game folder")
    pytest.importorskip("unicorn")
    import vf2_people_emu as pe
    r = pe.PeopleRig(OBJ_DIR, GAME_DIR)
    r.load_assets()
    return r


@pytest.fixture(scope="module")
def art():
    if not HAVE_GAME:
        pytest.skip("no original game folder (work/vanilla_runtime_payload)")
    return pp.GameArt(GAME_DIR)


def _save_folder(tmp_path: Path, fixture: str, slot: int) -> Path:
    (tmp_path / f"Virtual Families 2{slot}.ldw").write_bytes(gzip.decompress((FIXTURES / fixture).read_bytes()))
    return tmp_path


# ====================================================================== the parts (always)
def test_make_your_own_offers_every_head_outfit_and_view():
    fields = {f.key: f for f in pm.custom_fields(patched=False)}
    assert [c.key for c in fields["head"].options] == list(range(50))
    assert [c.key for c in fields["body"].options] == list(range(50))
    assert not any(c.patcher for c in fields["body"].options)
    assert [c.key for c in fields["sex"].options] == [pp.FEMALE, pp.MALE]
    assert [c.key for c in fields["view"].options] == [pm.HOUSE, pm.DETAILS, pm.EVENT, pm.MAIN, pm.TREE,
                                                       pm.TREE_CHILD, pm.TRAY]
    ages = [c.key // pp.YEAR for c in fields["age"].options]
    assert ages[:14] == list(range(14))                         # every year the game draws a little bigger
    assert [c.key for c in fields["frame"].options] == list(range(56))
    assert [c.key for c in fields["turn"].options] == list(range(12))
    assert [c.key for c in fields["big_turn"].options] == [0, 1, 2]
    assert [c.key for c in fields["babies"].options] == [0, 1, 2, 3]
    patched = {f.key: f for f in pm.custom_fields(patched=True)}
    extra = [c for c in patched["body"].options if c.patcher]
    assert [c.key for c in extra] == [50, 51, 52, 53]          # the patcher's Holiday outfits, marked
    assert [c.key for c in patched["body"].options if not c.patcher] == list(range(50))


def test_a_picked_part_is_the_one_drawn():
    spec = {"sex": pp.MALE, "age": 30 * pp.YEAR, "head": 17, "body": 44, "view": pm.HOUSE, "frame": 12,
            "turn": 3, "babies": 0, "shadow": False}
    person = pm.person_from_spec(spec)
    assert person == pp.Person(sex=pp.MALE, head=17, body=44, age=600, babies=0)
    plan = pm.plan_for(person, pm.HOUSE, frame=12, turn=3, shadow=False)
    body = next(layer for layer in plan if layer.what == "body")
    head = next(layer for layer in plan if layer.what == "head")
    assert (body.image, body.col, body.row) == (581, 12, 44)    # male bodies sheet, frame 12, outfit 44
    assert (head.image, head.col, head.row) == (580, 3, 17)     # male heads, turn 3, head 17
    assert [layer.what for layer in plan] == ["body", "head"]   # no shadow asked for


def test_store_tiers_and_names_are_the_games_generators():
    assert [pp.tier(b) for b in (0, 31, 32, 43, 44, 49, 50, 53)] == [
        "Discount", "Discount", "Department", "Department", "Designer", "Designer",
        "the patcher's Holiday outfits", "the patcher's Holiday outfits"]
    assert pp.outfit_name(pp.FEMALE, 7) == "Female Outfit Body 07"
    assert pp.outfit_name(pp.MALE, 51) == "Male Holiday Outfit Body 51"
    assert pp.hairstyle_name(pp.FEMALE, 7) == "Female Hairstyle 07"


# ====================================================================== life stages (always)
def test_life_stage_by_age_scales_like_the_game():
    assert pp.body_scale(0) == pi.f32(0.5) and pp.head_scale(0) == pi.f32(0.8)
    assert pp.body_scale(279) < 1.0 and pp.head_scale(279) < 1.0
    assert pp.body_scale(280) == 1.0 and pp.head_scale(280) == 1.0
    assert [pp.percent(pp.body_scale(a)) for a in (0, 100, 279, 280)] == [50, 64, 89, 100]
    assert [pp.percent(pp.head_scale(a)) for a in (0, 100, 279, 280)] == [80, 87, 99, 100]
    assert [pp.stage(y * 20) for y in (0, 1, 2, 3, 12, 13, 19, 20, 44, 45)] == [
        "baby", "toddler", "toddler", "child", "child", "teen", "teen", "adult", "adult", "elder"]


def test_the_old_head_from_age_900():
    young, old = pp.Person(pp.FEMALE, 3, 10, 899), pp.Person(pp.FEMALE, 3, 10, 900)
    assert pp.details_plan(young, 1)[1].col == 4 and pp.details_plan(old, 1)[1].col == 10      # bigheads +6
    assert pp.house_plan(young, 9, 5)[-1].col == 5 and pp.house_plan(old, 9, 5)[-1].col == 17  # heads +12
    assert pp.event_plan(old, facing_you=False)[-1].col == 14
    assert pp.tree_plan(old)[1].col == 4                     # the Family Tree always draws the young head


def test_a_child_is_drawn_smaller():
    child = pp.house_plan(pp.Person(pp.MALE, 3, 10, 100), 46, 5)
    adult = pp.house_plan(pp.Person(pp.MALE, 3, 10, 400), 46, 5)
    assert [layer.percent for layer in child] == [64, 64, 87]
    assert [layer.percent for layer in adult] == [100, 100, 100]


# ====================================================================== layer order (always)
def test_layer_order():
    mum = pp.Person(pp.FEMALE, 3, 10, 400, babies=3)
    assert [layer.what for layer in pp.house_plan(mum, 9, 5)] == ["shadow", "body", "head", "baby", "baby", "baby"]
    # facing NE, NW or N (GetDirection 0, 3, 4) the babies are drawn first, behind her
    assert [layer.what for layer in pp.house_plan(mum, 1, 5)] == ["shadow", "baby", "baby", "baby", "body", "head"]
    for frame, behind in ((26, True), (36, True), (40, True), (43, True), (12, False), (18, False), (44, False),
                          (41, False)):
        order = [layer.what for layer in pp.house_plan(mum, frame, 5)]
        assert (order.index("baby") < order.index("body")) is behind, frame
    assert [layer.what for layer in pp.details_plan(mum, 0)] == ["body", "head"]
    assert [layer.what for layer in pp.event_plan(mum)] == ["shadow", "body", "head"]
    assert [layer.what for layer in pp.tree_plan(mum)] == ["body", "head"]
    assert [layer.what for layer in pp.house_plan(pp.Person(pp.FEMALE, 3, 10, 400, babies=1), 9, 5)][-1:] == ["baby"]


# ====================================================================== carried items (always)
def test_every_carried_picture_is_offered_and_named():
    items = pp.carried_items()
    assert len(items) == 13 * 7 + 6 * 16 == 187
    assert len({it.key for it in items}) == 187 and all(it.name and it.reason for it in items)
    assert [it.cell for it in items if it.sheet == pp.CARRYING] == list(range(91))
    assert [it.cell for it in items if it.sheet == pp.COLLECTABLES] == list(range(96))
    by = {it.key: it for it in items}
    used = [it for it in items if it.status == pp.USED]
    assert len(used) == 74 + 77                   # 74 household items, 60 collectibles and 17 pieces of mess
    # unused in the game: no action carries them (the soda bottle only the patcher's patio drinks)
    assert [it.key for it in items if it.status == pp.UNUSED] == [
        "carrying:0", "carrying:33", "carrying:45", "carrying:50", "collectable:91"]
    assert "patcher's added actions carry it" in by["carrying:33"].reason
    assert "no action in the game's code carries value 45" in by["carrying:45"].reason
    # never shown: the baby as a carried value, the empty cells, the cobwebs, the ornaments in the original game
    never = [it.key for it in items if it.status == pp.NEVER]
    assert never == (["carrying:3"] + [f"carrying:{c}" for c in range(79, 91)] + ["collectable:50", "collectable:51"]
                     + [f"collectable:{c}" for c in range(79, 91)] + [f"collectable:{c}" for c in range(92, 96)])
    assert "skips value 3" in by["carrying:3"].reason
    assert "Position not from the game" in by["carrying:80"].reason and not by["carrying:80"].from_game
    assert [it.key for it in items if not it.from_game] == [f"carrying:{c}" for c in range(79, 91)]
    assert "nothing in the game's code makes a cobweb" in by["collectable:50"].reason
    assert pm.NOT_CHECKED in by["collectable:85"].reason                 # the patcher's ornament spawning
    assert by["collectable:0"].name == "Insect 1 (common)" and by["collectable:35"].name == "Raptor fossil 12 (rare)"
    assert by["collectable:36"].name == "Sock 1" and "picking up a sock" in by["collectable:36"].reason
    assert by["carrying:11"].name == "Wrench" and "fixing the kitchen sink" in by["carrying:11"].reason
    assert all(it.label.endswith(f"({it.status})") for it in items if it.status != pp.USED)
    assert all(name in pp.ACTION_WORDS for v in pp.carried_data()["values"].values() for name in v)
    fields = {f.key: f for f in pm.custom_fields(patched=False)}
    assert [c.key for c in fields["carrying"].options] == [None] + [it.key for it in items]
    assert any("unused in the game" in c.label for c in fields["carrying"].options)
    assert [c.key for c in fields["position"].options] == [None] + list(range(pp.POSITIONS))


def test_carried_items_are_drawn_where_the_game_puts_them():
    fish, cap = pp.carried_item("carrying:8"), pp.carried_item("collectable:67")
    adult = pp.Person(pp.FEMALE, 3, 10, 400)
    plan = pp.house_plan(adult, 46, 5, carried=fish, at=(500, 300))
    held = plan[-1]
    assert (held.what, held.image, held.col, held.row, held.percent) == ("carried", 478, 8, 0, 100)
    assert (held.x, held.y) == (500 + 7 - 10, 300 + 33 - 10)       # the carry place, 10 left and 10 up
    cap_layer = pp.house_plan(adult, 46, 5, carried=cap, at=(500, 300))[-1]
    assert (cap_layer.image, cap_layer.col, cap_layer.row, cap_layer.x, cap_layer.y) == (493, 1, 11, 507, 333)
    for position, drop in ((2, 10), (9, 10), (17, 10), (18, 10), (23, 20), (7, 0), (0, 0), (16, 0)):
        assert pp.house_plan(adult, 46, 5, carried=fish, position=position, at=(500, 300))[-1].y == 323 + drop
    child = pp.house_plan(pp.Person(pp.MALE, 3, 10, 100), 46, 5, carried=fish, at=(500, 300))[-1]
    assert child.percent == 100 and (child.x, child.y) == (500 + 4 - 10, 300 + 21 - 10)   # place scaled, item not
    mum = pp.Person(pp.FEMALE, 3, 10, 400, babies=2)
    assert [layer.what for layer in pp.house_plan(mum, 9, 5, carried=fish)] == [
        "shadow", "body", "head", "baby", "baby", "carried"]
    assert [layer.what for layer in pp.house_plan(mum, 1, 5, carried=fish)] == [
        "shadow", "baby", "baby", "carried", "body", "head"]                    # facing NE: behind her
    assert pp.positions_for_frame(48) == [2, 7] and pp.positions_for_frame(55) == [23]
    assert pp.default_position(47) == 17 and pp.default_position(33) == 0 and pp.positions_for_frame(10) == [0]
    plan = pm.plan_for(adult, pm.HOUSE, frame=55, carrying="carrying:8")
    assert plan[-1].y == pp.house_plan(adult, 55, pm.DEFAULT_TURN, carried=fish, position=23)[-1].y
    assert pm.plan_for(adult, pm.DETAILS, carrying="carrying:8") == pm.plan_for(adult, pm.DETAILS)
    assert any("only in the house" in n for n in pm.notes(pm.EVENT, adult, False, carrying="carrying:8"))
    assert any("Wrench" in n for n in pm.notes(pm.HOUSE, adult, False, carrying="carrying:11"))
    assert "carrying Fish" in pm.custom_name({"view": pm.HOUSE, "carrying": "carrying:8"})


def test_the_patchers_own_carries_are_its_generators():
    """PATCHER_CARRIES is every PlanToCarry the patcher's generated furniture code makes."""
    source = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    import re
    enum = {m.group(1): int(m.group(2), 16) for m in re.finditer(r"(eCarrying\w+) = 0x([0-9A-Fa-f]+)", source)}
    found = set()
    for m in re.finditer(r"PlanToCarry\(\s*([^;]*?)\);", source):
        arg = m.group(1).strip()
        if arg in enum:
            found.add(enum[arg])
        elif (r := re.fullmatch(r"static_cast<ECarrying>\(0x([0-9A-Fa-f]+)\)", arg)):
            found.add(int(r.group(1), 16))
        elif (r := re.fullmatch(r"static_cast<ECarrying>\(\s*ldwGameState::GetRandom\((\d+)\) \+ 0x([0-9A-Fa-f]+)\)",
                                arg)):
            found |= set(range(int(r.group(2), 16), int(r.group(2), 16) + int(r.group(1))))
        else:
            assert arg in ("carrying", "ECarrying"), arg                      # the chaise helper's argument
    for m in re.finditer(r"VF2PlanLinkedChaiseAction\([^;]*?,\s*(eCarrying\w+|static_cast<ECarrying>\(0\))", source):
        if m.group(1) in enum:
            found.add(enum[m.group(1)])
    found |= {enum[name] for name in ("eCarryingBook", "eCarryingStudyBook")}   # the lounger's own roll
    assert found == set(pp.PATCHER_CARRIES)


# ====================================================================== the look: patched and original (always)
def test_patched_look_uses_the_patchers_frames_only_for_expansion_outfits():
    holiday = pp.Person(pp.FEMALE, 3, 51, 400)
    body = pp.details_plan(holiday, 1, patched=True)[0]
    assert body.file == "Images/VillagerDetailBodies/Female/Body_51/Frame00.png" and body.image is None
    stock = pp.details_plan(holiday, 1, patched=False)[0]
    assert (stock.file, stock.image, stock.row) == (None, 22, 51)      # the original game: GetCellRect's row 49
    assert (stock.x, stock.y) == (body.x, body.y)                      # the frame goes where the cell would
    house = [layer for layer in pp.house_plan(holiday, 46, 5, patched=True) if layer.what == "body"][0]
    assert house.file == "Images/VillagerBodies/Female/Body_51/actions/Frame14.png"
    walk = [layer for layer in pp.house_plan(pp.Person(pp.MALE, 3, 50, 400), 20, 5, patched=True)
            if layer.what == "body"][0]
    assert walk.file == "Images/VillagerBodies/Male/Body_50/bodies/Frame20.png"
    sit = [layer for layer in pp.house_plan(pp.Person(pp.MALE, 3, 53, 400), 50, 5, patched=True)
           if layer.what == "body"][0]
    assert sit.file == "Images/VillagerBodies/Male/Body_53/sit/Frame03.png"
    assert pp.tree_plan(holiday)[0].file is None                       # the Family Tree is never redirected
    ordinary = pp.Person(pp.FEMALE, 3, 12, 400)
    assert pp.house_plan(ordinary, 46, 5, patched=True) == pp.house_plan(ordinary, 46, 5, patched=False)


@needs_game
def test_the_original_game_draws_row_49_for_an_expansion_outfit(art):
    sheet, rect = art.cell(22, 1, 51)
    assert rect == art.cell(22, 1, 49)[1]
    holiday = pp.render(art, pp.details_plan(pp.Person(pp.FEMALE, 3, 51, 400), 1, patched=False))
    designer = pp.render(art, pp.details_plan(pp.Person(pp.FEMALE, 3, 49, 400), 1, patched=False))
    assert holiday == designer


def test_patched_vs_stock_look_with_a_patched_game():
    folder = _patched_game()
    if folder is None:
        pytest.skip("no patched B200 game folder (VF2_B200_CORE_EXE)")
    patched = pp.GameArt(folder)
    for person, plan_of, frame_file in (
            (pp.Person(pp.MALE, 3, 52, 400), lambda p, look: pp.details_plan(p, 1, patched=look),
             "Images/VillagerDetailBodies/Male/Body_52/Frame00.png"),
            (pp.Person(pp.FEMALE, 3, 50, 400), lambda p, look: pp.house_plan(p, 10, 5, shadow=False, patched=look),
             "Images/VillagerBodies/Female/Body_50/bodies/Frame10.png")):
        body = plan_of(person, True)[0]
        assert body.file == frame_file
        assert pp.render(patched, [body]) == pi.load_png(folder / frame_file)   # the patcher's frame, as it is
        stock_body = plan_of(person, False)[0]
        assert (stock_body.x, stock_body.y) == (body.x, body.y)
        assert pp.render(patched, plan_of(person, True)) != pp.render(patched, plan_of(person, False))


# ====================================================================== sizes and transparency (always)
def _sample() -> pi.Image:
    img = pi.Image(5, 3)
    img.data[(1 * 5 + 2) * 4:(1 * 5 + 2) * 4 + 4] = bytes((200, 10, 20, 255))
    img.data[(1 * 5 + 3) * 4:(1 * 5 + 3) * 4 + 4] = bytes((20, 100, 220, 128))
    return img


def test_the_png_sizes():
    img = _sample()                                        # drawn pixels: 2 x 1
    assert (pi.export(img, scale=1, margin=0).width, pi.export(img, scale=1, margin=0).height) == (2, 1)
    assert (pi.export(img, scale=1).width, pi.export(img, scale=1).height) == (2 + 8, 1 + 8)
    two, four = pi.export(img, scale=2, margin=0), pi.export(img, scale=4, margin=0)
    assert (two.width, two.height, four.width, four.height) == (4, 2, 8, 4)
    assert four.pixel(0, 0) == four.pixel(3, 3) == (200, 10, 20, 255)          # crisp: each pixel a square
    assert four.pixel(4, 0) == (20, 100, 220, 128)
    custom = pi.export(img, size=(20, 0), margin=0)
    assert (custom.width, custom.height) == (20, 10)                            # the shape kept
    assert (pi.export(img, size=(7, 9), margin=0).width, pi.export(img, size=(7, 9), margin=0).height) == (7, 9)
    with pytest.raises(pi.PictureError):
        pi.export(img, size=(0, 0))
    with pytest.raises(pi.PictureError):
        pi.export(img, scale=4, size=None, margin=pi.MAX_SIDE)
    assert pm.export_options("2x") == {"margin": pi.MARGIN, "scale": 2}
    assert pm.export_options("custom", "300", "", margin=False) == {"margin": 0, "size": (300, 0)}
    with pytest.raises(pi.PictureError):
        pm.export_options("custom", "big", "")


def test_transparency(tmp_path):
    img = _sample()
    path = pi.save_png(img, tmp_path / "x.png", scale=2)
    raw = path.read_bytes()
    assert raw[:8] == pi.PNG_MAGIC and raw[24] == 8 and raw[25] == 6           # 8-bit RGBA
    back = pi.decode_png(raw)
    assert back.pixel(0, 0)[3] == 0 and back.pixel(back.width - 1, back.height - 1)[3] == 0
    assert back == pi.export(img, scale=2)
    assert not list(tmp_path.glob(".*.tmp"))                                   # written through a temporary file


@needs_game
def test_a_rendered_picture_is_clear_round_the_person(art):
    img = pi.export(pp.render(art, pp.house_plan(pp.Person(pp.FEMALE, 3, 10, 400), 46, 5)), scale=1)
    corners = [img.pixel(0, 0), img.pixel(img.width - 1, 0), img.pixel(0, img.height - 1),
               img.pixel(img.width - 1, img.height - 1)]
    assert all(c[3] == 0 for c in corners)
    assert any(img.data[3::4])


# ====================================================================== the save (always)
def test_an_empty_save(tmp_path):
    folder = _save_folder(tmp_path, "one_generation_slot3.ldw.gz", 3)
    path = folder / "Virtual Families 23.ldw"
    data = bytearray(path.read_bytes())
    import vf2_save_reader as reader
    for slot in range(reader.VILLAGER_SLOTS):                  # nobody in the house
        data[reader.gs_to_file(reader.GS_VILLAGERS) + slot * reader.VILLAGER_RECORD_SIZE] = 0
    tree = reader.gs_to_file(reader.GS_FAMILY_TREE)
    for record in range(reader.FAMILY_RECORDS):                # nobody in the Family Tree
        data[tree + 4 + record * reader.FAMILY_RECORD_SIZE] = 0
    tray = 8 + pp.GS_TOOL_TRAY
    data[tray:tray + 8 * pp.TRAY_PLACES] = bytes(8 * pp.TRAY_PLACES)    # nothing in the tool tray
    path.write_bytes(bytes(data))
    assert pm.saved_items(folder, 3) == []


def test_the_family_in_a_save(tmp_path):
    folder = _save_folder(tmp_path, "one_generation_slot3.ldw.gz", 3)
    items = pm.saved_items(folder, 3)
    home = [it for it in items if it.group == "At home"]
    assert [it.label for it in home] == ["Elsa", "Paulolo", "Merlino", "Pierur", "Stephor", "Zigo", "Lola", "Snap"]
    assert all(it.views == pm.ALL_VIEWS for it in home)                     # every way, always
    assert all(it.drawn_in[:4] == (pm.HOUSE, pm.DETAILS, pm.EVENT, pm.MAIN) and it.drawn_in[4] in pm.TREE_VIEWS
               for it in home)
    elsa = home[0].person
    assert (elsa.sex, elsa.head, elsa.body, elsa.age // 20) == (pp.FEMALE, 26, 35, 41)
    big = _save_folder(Path(tempfile.mkdtemp(dir=tmp_path)), "ten_generations_slot4.ldw.gz", 4)
    groups = [it.group for it in pm.saved_items(big, 4)]
    assert groups == sorted(groups, key=pm.GROUPS.index)              # at home first, then the rest
    assert "In the Family Tree" in groups and "At home" in groups
    away = [it for it in pm.saved_items(big, 4) if it.group != "At home"]
    assert away and all(it.views == pm.ALL_VIEWS and len(it.drawn_in) == 1 and it.drawn_in[0] in pm.TREE_VIEWS
                        for it in away)                         # every way offered; the game's own first
    assert {it.drawn_in[0] for it in away} == {pm.TREE, pm.TREE_CHILD}     # parents and children both
    assert not any(pm.why_not(it, view) for it in away for view in pm.ALL_VIEWS)


def _tray_save(base: bytes, places: dict, male: int, female: int) -> bytes:
    data = bytearray(base)
    tray = 8 + pp.GS_TOOL_TRAY
    for place in range(pp.TRAY_PLACES):
        item = places.get(place, 0)
        data[tray + 8 * place:tray + 8 * place + 8] = struct.pack("<ii", item, 1 if item else 0)
    inv = 8 + pp.GS_INVENTORY
    data[inv + pp.INV_MALE_PICTURE:inv + pp.INV_MALE_PICTURE + 4] = struct.pack("<i", male)
    data[inv + pp.INV_FEMALE_PICTURE:inv + pp.INV_FEMALE_PICTURE + 4] = struct.pack("<i", female)
    return bytes(data)


def _sidecar(save: bytes, pictures: list) -> bytes:
    raw = bytearray(pp.SIDECAR_SIZE)
    raw[0:8] = b"VF2OUTFT"
    raw[8:12] = struct.pack("<I", 1)
    raw[12:20] = b"VF2B200\0"
    raw[20:24] = struct.pack("<I", pp.SIDECAR_SIZE)
    raw[24:32] = struct.pack("<Q", pp._fnv(save))
    raw[32:36] = struct.pack("<I", len(save))
    tray = 8 + pp.GS_TOOL_TRAY
    raw[36:36 + 72] = save[tray:tray + 72]
    raw[36 + 72 + 36:36 + 72 + 36 + 36] = struct.pack("<9i", *pictures)
    raw[pp.SIDECAR_SIZE - 8:] = struct.pack("<Q", pp._fnv(bytes(raw[:pp.SIDECAR_SIZE - 8])))
    return bytes(raw)


def test_tool_tray_outfits_keep_their_own_pictures():
    base = gzip.decompress((FIXTURES / "one_generation_slot3.ldw.gz").read_bytes())
    save = _tray_save(base, {2: pp.MALE_OUTFIT, 3: pp.FEMALE_OUTFIT, 4: pp.MALE_OUTFIT, 5: 7}, male=33, female=48)
    stock = pp.tray_outfits(save, None)              # the original game: every outfit of a sex is the last bought
    assert [(o.place, o.sex, o.picture, o.own) for o in stock] == [
        (2, pp.MALE, 33, False), (3, pp.FEMALE, 48, False), (4, pp.MALE, 33, False)]
    sidecar = _sidecar(save, [-1, -1, 12, -1, 44, -1, -1, -1, -1])
    own = pp.tray_outfits(save, sidecar)
    assert [(o.place, o.picture, o.own) for o in own] == [(2, 12, True), (3, 48, False), (4, 44, True)]
    assert pp.tray_outfits(save + b"x", sidecar)[0].picture == 33          # a file for another save is not used
    damaged = bytearray(sidecar)
    damaged[150] ^= 1
    assert pp.tray_outfits(save, bytes(damaged))[0].picture == 33           # nor a damaged one
    assert pp.tray_outfit_plan(pp.MALE, 12)[0].image == 582 and pp.tray_outfit_plan(pp.FEMALE, 12)[0].image == 578


# ====================================================================== the game's own code (inputs)
def _canon_layer(layer) -> tuple:
    if layer.file is not None:
        return ("file", layer.file, layer.x, layer.y, layer.percent)
    out = ("cell", layer.image, layer.x, layer.y, layer.col, layer.row, layer.percent)
    return out + (round(layer.alpha, 6),) if layer.alpha != 1.0 else out


def _canon_draw(draw) -> tuple:
    kind = draw[0]
    if kind == "window":
        _k, image, x, y, row, col, pct, _flag = draw
        return ("cell", image, x, y, col, row, pct)
    if kind == "window_alpha":
        _k, image, x, y, row, col, alpha, pct, _flag = draw
        assert alpha == 1.0
        return ("cell", image, x, y, col, row, pct)
    if kind == "scene":
        _k, image, x, y, row, col, scale, alpha = draw
        out = ("cell", image, x, y, col, row, int(pi.f32(100.0 * pi.f32(scale))))
        return out + (alpha,) if alpha != 1.0 else out
    if kind == "scene_cell":
        _k, image, x, y, cell, alpha = draw
        cols = pp.IMAGES[image][1]
        return ("cell", image, x, y, cell % cols, cell // cols, 100)
    if kind == "scene_image":
        _k, name, x, y, scale, alpha, _flag = draw
        return ("file", name, x, y, int(pi.f32(100.0 * pi.f32(scale))))
    if kind == "window_image":
        _k, name, x, y, pct, _c, _f = draw
        return ("file", name, x, y, pct)
    if kind == "window_cell":
        _k, image, x, y, cell, pct, _centre = draw
        cols = pp.IMAGES[image][1]
        return ("cell", image, x, y, cell % cols, cell // cols, pct)
    raise AssertionError(draw)


AGES = (0, 1, 57, 100, 199, 279, 280, 500, 899, 900, 1300)
PEOPLE = [(sex, head, body, age) for sex in (0, 1) for (head, body) in ((0, 0), (17, 31), (49, 49), (3, 52))
          for age in AGES]


@needs_code
def test_the_link_file_is_what_the_game_builds():
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_vf2_people_links as builder
    assert builder.render(builder.build(OBJ_DIR, GAME_DIR)) == pp.LINKS_FILE.read_text(encoding="utf-8")
    assert (ROOT / "work" / "vf2_people_links.json").read_text(encoding="utf-8") == \
        pp.LINKS_FILE.read_text(encoding="utf-8")


@needs_code
def test_scaled_links_are_the_games(rig):
    checked = 0
    for age in AGES:
        for scale in {pp.body_scale(age), pp.head_scale(age)}:
            for frame in (0, 9, 33, 46, 50, 56):
                for sex in (0, 1):
                    for which in ("next", "prev"):
                        assert pp.link("body", which, frame, sex, 52, scale) == \
                            rig.scaled_link(f"body_{which}", frame, sex, 52, scale)
                        checked += 1
            for turn in (0, 5, 11, 12, 13, 14):
                for sex in (0, 1):
                    for row in (0, 3, 49, 51):
                        assert pp.link("head", "next", turn, sex, row, scale) == \
                            rig.scaled_link("head_next", turn, sex, row, scale)
                        checked += 1
    assert checked > 1000


@needs_code
def test_details_screen_draws_are_the_games(rig):
    for sex, head, body, age in PEOPLE:
        for turn in (0, 1, 2):
            at = (300 + age % 7, 400 - turn)
            game = [_canon_draw(d) for d in rig.detail(sex, head, body, age, turn, at)]
            mine = [_canon_layer(layer) for layer in pp.details_plan(pp.Person(sex, head, body, age), turn, at=at)]
            assert mine == game, (sex, head, body, age, turn)


@needs_code
def test_house_draws_are_the_games(rig):
    for sex, head, body, age in PEOPLE[::3]:
        for frame in range(56):
            turn = frame % 12
            babies = frame % 4 if sex == 1 else 0
            direction = pp.facing(frame)
            at = (500 + frame, 300 + age % 11)
            game = [_canon_draw(d) for d in rig.house(sex, head, body, age, frame, turn, direction & 0xFFFFFFFF,
                                                       babies, at)]
            person = pp.Person(sex, head, body, age, babies)
            mine = [_canon_layer(layer) for layer in pp.house_plan(person, frame, turn, at=at)]
            assert mine == game, (sex, head, body, age, frame, turn, babies)


@needs_code
def test_event_screen_draws_are_the_games(rig):
    for sex, head, body, age in PEOPLE:
        for facing_you in (False, True):
            at = (250, 330)
            game = [_canon_draw(d) for d in rig.event(sex, head, body, age, facing_you, 1.0, at)]
            mine = [_canon_layer(layer) for layer in
                    pp.event_plan(pp.Person(sex, head, body, age), facing_you=facing_you, at=at)]
            assert mine == game, (sex, head, body, age, facing_you)


@needs_code
def test_family_tree_draws_are_the_games(rig):
    for sex, head, body, _age in PEOPLE[::len(AGES)]:
        game = [_canon_draw(d) for d in rig.peep(sex, head, body, (120, 90))]
        mine = [_canon_layer(layer) for layer in pp.tree_plan(pp.Person(sex, head, body), at=(120, 90))]
        assert mine == game


@needs_code
def test_tool_tray_outfit_draws_are_the_games(rig, art):
    for sex in (0, 1):
        for picture in (0, 12, 49):
            game = rig.tray_item(sex, picture, (640, 45))
            assert len(game) == 1 and game[0][-1] == 1                     # the centring flag
            layer = pp.tray_outfit_plan(sex, picture, at=(640, 45))[0]
            assert _canon_layer(layer) == _canon_draw(game[0]) and layer.centre


@needs_code
def test_the_carried_items_file_is_the_games_code():
    pytest.importorskip("capstone")
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_vf2_carried_items as builder
    import vf2_carry_scan as scan
    assert builder.render(builder.build(OBJ_DIR)) == pp.CARRIED_FILE.read_text(encoding="utf-8")
    found = scan.scan(OBJ_DIR)
    assert found["unresolved"] == []
    carried = {v for v in found["values"] if v >= 0}
    assert sorted(set(range(79)) - carried) == [0, 3, 33, 45, 50]          # never in anyone's hands
    assert {"PickCollectable", "PickupSock", "PullingWeeds", "ThrowAwayWrapper", "CleanDirtSmudge"} <= \
        set(found["pickup"])


@needs_code
def test_body_positions_are_the_games(rig):
    assert rig.body_positions() == pp.body_positions()
    assert len(pp.body_positions()) == pp.POSITIONS


@needs_code
def test_carried_item_draws_are_the_games(rig):
    """DrawVillager with DrawCarriedItems for every value a carried item can have (0-174): what the game draws must
    be what the Picture Maker plans, for several frames (both sides), body positions, ages and both sexes. Value 3
    draws nothing as a carried item (the game's baby comes only from Babies on the way)."""
    cases = ((46, 16, 400, 0), (1, 0, 100, 1), (48, 2, 900, 2), (48, 7, 600, 0), (55, 23, 30, 3), (20, 0, 279, 1),
             (47, 17, 1300, 0), (49, 18, 0, 2), (54, 9, 500, 0), (36, 3, 57, 1))
    checked = 0
    for item in pp.carried_items():
        if item.value is None:
            continue
        for k, (frame, position, age, babies) in enumerate(cases):
            sex = (item.cell + k) % 2
            babies = babies if sex == pp.FEMALE else 0
            at = (480 + k, 300 + item.cell % 7)
            game = [_canon_draw(d) for d in rig.house(sex, 7, 20, age, frame, 5, pp.facing(frame) & 0xFFFFFFFF,
                                                       babies, at, carrying=item.value, position=position)]
            plan = pp.house_plan(pp.Person(sex, 7, 20, age, babies), frame, 5, at=at,
                                 carried=None if item.value == 3 else item, position=position)
            assert [_canon_layer(layer) for layer in plan] == game, (item.key, frame, position, age)
            checked += 1
    assert checked == (91 - 12 + 96) * len(cases)
    # carrying.png cells 79-90 are out of the carry draw's reach: values 79-90 draw the collectibles sheet
    for value in range(79, 91):
        draws = rig.house(0, 7, 20, 400, 46, 5, pp.facing(46), 0, (500, 300), carrying=value)
        assert draws[-1][:2] == ("scene_cell", 493) and draws[-1][4] == value - 79


@needs_code
def test_carried_items_pixel_exact_against_an_independent_composite(rig, art):
    """Whole house pictures with carried items (both sheets, babies too, every body-position height) against
    Pillow compositing the game's own sheets where the game's own code draws them."""
    Image = pytest.importorskip("PIL.Image")

    def cell(image, col, row):
        name, cols, rows, across, _down = pp.IMAGES[image]
        if across > 1:
            name = f"{name}{col // (cols // across)}0.png"
            col %= cols // across
            cols //= across
        sheet = Image.open(GAME_DIR / "Images" / name).convert("RGBA")
        cw, ch = sheet.width // cols, sheet.height // rows
        return sheet.crop((col * cw, row * ch, col * cw + cw, row * ch + ch))

    compared = 0
    for sex, age, frame, position, babies, key in ((1, 400, 46, 16, 2, "carrying:8"), (0, 400, 55, 23, 0, "collectable:67"),
                                                   (1, 500, 47, 17, 1, "carrying:64"), (0, 400, 1, 0, 0, "collectable:40"),
                                                   (1, 300, 48, 2, 3, "carrying:33"), (0, 400, 50, 21, 0, "collectable:91")):
        item = pp.carried_item(key)
        draws = rig.house(sex, 7, 20, age, frame, 5, pp.facing(frame), babies, (0, 0), carrying=item.value,
                          position=position)
        draws = [d for d in draws if d[0] != "scene_image"]                       # the shadow: scaled below
        pieces = []
        for d in draws:
            c = _canon_draw(d)
            assert c[-1] == 100
            pieces.append((cell(c[1], c[4], c[5]), c[2], c[3]))
        left = min(x for _p, x, _y in pieces)
        top = min(y for _p, _x, y in pieces)
        right = max(x + p.width for p, x, _y in pieces)
        bottom = max(y + p.height for p, _x, y in pieces)
        want = Image.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        for piece, x, y in pieces:
            layer = Image.new("RGBA", want.size, (0, 0, 0, 0))
            layer.paste(piece, (x - left, y - top))
            want = Image.alpha_composite(want, layer)
        got = pp.render(art, pp.house_plan(pp.Person(sex, 7, 20, age, babies), frame, 5, shadow=False,
                                           carried=item, position=position))
        assert (got.width, got.height) == want.size and bytes(got.data) == want.tobytes(), key
        compared += 1
    assert compared == 6


@needs_code
def test_every_scaled_pixel_is_the_games(rig, art):
    """game_scaled_cell against BlitRectWithAlpha itself, blended onto an opaque screen as the game blends."""
    cases = [((577, 9, 10), (50, 57, 64, 70, 76, 83, 89, 99, 120)), ((580, 5, 3), (80, 84, 87, 93, 99, 120, 133)),
             ((22, 1, 30), (50, 64, 89, 120)), ((21, 4, 7), (80, 90, 99, 120)), ((582, 14, 44), (70, 120, 150)),
             ((578, 14, 2), (120,))]                 # above 100: the main screen's portrait (1.2), drawn unclipped
    for (image, col, row), percents in cases:
        sheet, rect = art.cell(image, col, row)
        cell = sheet.sub(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
        for pct in percents:
            bg = (pct % 200 + 40, 90, 160)
            sw, sh = cell.width * max(100, pct) // 100 + 12, cell.height * max(100, pct) // 100 + 12
            out = rig.blit(bytes(cell.data), cell.width, cell.height, (0, 0, cell.width, cell.height), 5, 7, pct,
                           (sw, sh), bg)
            layer = pi.game_scaled_cell(cell, (0, 0, cell.width, cell.height), pct)
            for y in range(sh):
                for x in range(sw):
                    got = tuple(out[(y * sw + x) * 4:(y * sw + x) * 4 + 3])
                    lx, ly = x - 5, y - 7
                    inside = 0 <= lx < layer.width and 0 <= ly < layer.height
                    want = pi.game_blend(bg, layer.pixel(lx, ly)) if inside else bg
                    assert got == want, (image, col, row, pct, x, y)
    shadow = art.picture("Images/peep_shadow1.png")
    out = rig.blit(bytes(shadow.data), shadow.width, shadow.height, (0, 0, shadow.width, shadow.height), 0, 0, 64,
                   (shadow.width, shadow.height), (0, 0, 0))
    layer = pi.game_scaled_cell(shadow, (0, 0, shadow.width, shadow.height), 64)
    for y in range(layer.height):
        for x in range(layer.width):
            assert tuple(out[(y * shadow.width + x) * 4:(y * shadow.width + x) * 4 + 3]) == \
                pi.game_blend((0, 0, 0), layer.pixel(x, y))


@needs_code
def test_pixel_exact_against_an_independent_composite(rig, art):
    """Whole pictures at full size against Pillow compositing the game's own sheets at the places the game's
    own code draws them."""
    Image = pytest.importorskip("PIL.Image")
    sheets: dict = {}

    def cell(image, col, row):
        name, cols, rows, across, down = pp.IMAGES[image]
        if across == 1:
            key = name
        else:
            key = f"{name}{col // (cols // across)}0.png"
            col %= cols // across
        if key not in sheets:
            sheets[key] = Image.open(GAME_DIR / "Images" / key).convert("RGBA")
        sheet = sheets[key]
        cw, ch = sheet.width // (cols // across), sheet.height // rows
        return sheet.crop((col * cw, row * ch, col * cw + cw, row * ch + ch))

    def reference(draws):
        pieces = []
        for d in draws:
            c = _canon_draw(d)
            assert c[-1] == 100
            if c[0] == "file":
                pieces.append((Image.open(GAME_DIR / c[1]).convert("RGBA"), c[2], c[3]))
            else:
                pieces.append((cell(c[1], c[4], c[5]), c[2], c[3]))
        left = min(x for _p, x, _y in pieces)
        top = min(y for _p, _x, y in pieces)
        right = max(x + p.width for p, x, _y in pieces)
        bottom = max(y + p.height for p, _x, y in pieces)
        canvas = Image.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
        for piece, x, y in pieces:
            layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            layer.paste(piece, (x - left, y - top))
            canvas = Image.alpha_composite(canvas, layer)
        return canvas

    compared = 0
    for sex, head, body, age in [(0, 7, 20, 400), (1, 3, 10, 1000), (1, 26, 35, 820), (0, 49, 49, 300)]:
        cases = [(rig.detail(sex, head, body, age, 1), pp.details_plan(pp.Person(sex, head, body, age), 1)),
                 (rig.house(sex, head, body, age, 46, 5, 6, 2 if sex else 0),
                  pp.house_plan(pp.Person(sex, head, body, age, 2 if sex else 0), 46, 5)),
                 (rig.house(sex, head, body, age, 50, 3, 0, 0), pp.house_plan(pp.Person(sex, head, body, age), 50, 3)),
                 (rig.peep(sex, head, body), pp.tree_plan(pp.Person(sex, head, body)))]
        for draws, plan in cases:
            want = reference(draws)
            got = pp.render(art, plan)
            assert (got.width, got.height) == want.size
            assert bytes(got.data) == want.tobytes(), (sex, head, body, age)
            compared += 1
    assert compared == 16


@needs_game
def test_gdiplus_reads_the_same_bytes_as_the_pure_reader(art):
    if sys.platform != "win32":
        pytest.skip("GDI+ is Windows only")
    for name in ("peep_shadow1.png", "carrying.png", "bigheads00.png"):
        path = GAME_DIR / "Images" / name
        fast = pi._gdiplus_decode(path)
        assert fast is not None
        assert fast == pi.decode_png(path.read_bytes()), name


@needs_game
def test_saved_items_render_in_every_view(tmp_path, art):
    folder = _save_folder(tmp_path, "one_generation_slot3.ldw.gz", 3)
    big = _save_folder(Path(tempfile.mkdtemp(dir=tmp_path)), "ten_generations_slot4.ldw.gz", 4)
    items = pm.saved_items(folder, 3) + pm.saved_items(big, 4)
    assert {it.group for it in items} >= {"At home", "In the Family Tree"}
    drawn = 0
    for item in items:
        assert item.views == pm.ALL_VIEWS
        for view in item.views:
            if pm.why_not(item, view):
                continue
            img = pm.render_item(art, item, view)
            assert img.width > 10 and img.height > 10 and any(img.data[3::4]), (item.label, view)
            want = pp.render(art, pm.plan_for(item.person, view, patched=False,
                                              tray=item.tray or (pm.tray_of(item.person) if view == pm.TRAY
                                                                 else None)),
                             tone=item.tone if view != pm.TRAY else 0)
            assert img == want, (item.label, view)                  # the very draw of that view, no other
            drawn += 1
    assert drawn == sum(len(pm.ALL_VIEWS) for it in items if it.person is not None)


@needs_game
def test_every_pose_renders_for_every_age_and_sex(art):
    """Every way the game draws a person, at every age Make your own offers, both sexes: a picture with pixels, of
    the size the game's own scales give it (smaller below 14 in the house and on the screens, never in the Family
    Tree; a Family Tree child 60% of a parent; the main screen 1.2 times the event portrait)."""
    for sex in (pp.FEMALE, pp.MALE):
        sizes: dict = {}
        for age in (y * pp.YEAR for y in pm.AGES):
            for view in pm.ALL_VIEWS:
                spec = {"sex": sex, "age": age, "head": 17, "body": 31, "view": view}
                img = pm.render_custom(art, spec, patched=False)
                box = img.bbox()
                assert box is not None and img.width > 10 and img.height > 10, (sex, age, view)
                sizes[age, view] = (img.width, img.height)
        ages = [y * pp.YEAR for y in pm.AGES]
        for view in (pm.TREE, pm.TREE_CHILD, pm.TRAY):                 # no age is used there
            assert len({sizes[a, view] for a in ages}) == 1, view
        tw, th = sizes[ages[0], pm.TREE]
        cw, ch = sizes[ages[0], pm.TREE_CHILD]
        assert abs(cw - 0.6 * tw) <= 3 and abs(ch - 0.6 * th) <= 3
        for age in ages:
            ew, eh = sizes[age, pm.EVENT]
            mw, mh = sizes[age, pm.MAIN]
            assert abs(mw - 1.2 * ew) <= 4 and abs(mh - 1.2 * eh) <= 4, age
        for view in (pm.HOUSE, pm.DETAILS, pm.EVENT, pm.MAIN):          # growing every year below 14
            heights = [sizes[y * pp.YEAR, view][1] for y in range(14)]
            assert heights == sorted(heights) and heights[0] < heights[-1] < sizes[30 * pp.YEAR, view][1] + 1, view


def test_a_view_that_cannot_be_drawn_is_greyed_with_its_reason():
    """Every view stays in the list; one that cannot be drawn for the entry (a person's way, for an outfit in the
    tool tray) says why and is refused, never drawn some other way."""
    outfit = pm.SavedItem("tray2", "Male Outfit, tray place 3", "Tool tray", pm.ALL_VIEWS,
                          tray=pp.TrayOutfit(2, pp.MALE, 12, False), drawn_in=(pm.TRAY,))
    for view in pm.PERSON_VIEWS:
        reason = pm.why_not(outfit, view)
        assert reason and "not a family member" in reason
        assert pm.view_label(outfit, view) == f"{pm.VIEW_NAMES[view]} (not available)"
        with pytest.raises(pi.PictureError, match="not available"):
            pm.render_item(pp.GameArt(None), outfit, view)
    assert pm.why_not(outfit, pm.TRAY) == "" and pm.view_label(outfit, pm.TRAY) == "Tool tray"
    person = pm.SavedItem("tree1", "Jessiana", "In the Family Tree", pm.ALL_VIEWS,
                          pp.Person(pp.FEMALE, 3, 12, 400), drawn_in=(pm.TREE,))
    assert not any(pm.why_not(person, view) for view in pm.ALL_VIEWS)       # a person: every way
    assert pm.away_note(person, pm.HOUSE) and not pm.away_note(person, pm.TREE)
    assert "as a child" in pm.away_note(person, pm.TREE_CHILD)[0]               # marked, still drawn
    assert pm.view_label(person, pm.TREE_CHILD).endswith(" - not drawn so for them in this save")
    assert pm.view_label(person, pm.TREE) == "Family Tree, as a parent"
    assert set(pm.gray_reasons(pm.HOUSE, {})) == {"big_turn", "facing"} and pm.grayed_text({}, {}) == ""
    assert set(pm.gray_reasons(pm.HOUSE, {}, unavailable=True)) >= set(pm.HOUSE_ONLY)


@needs_code
def test_main_screen_portrait_and_family_tree_child_draws_are_the_games(rig):
    """theMainScene::DrawUI's portrait (DrawEventVillager at 1.2, facing you) and CFamilyTreeScene::DrawFamily's
    children (DrawPeep at 0.6) are the Picture Studio's MAIN and TREE_CHILD plans, draw for draw."""
    for sex, head, body, age in PEOPLE[::3]:
        at = (250, 330)
        game = [_canon_draw(d) for d in rig.event(sex, head, body, age, True, pp.MAIN_SCREEN_SCALE, at)]
        mine = [_canon_layer(layer) for layer in
                pp.event_plan(pp.Person(sex, head, body, age), facing_you=True, scale=pp.MAIN_SCREEN_SCALE, at=at)]
        assert mine == game, (sex, head, body, age)
        person = pp.Person(sex, head, body, age)
        assert pm.plan_for(person, pm.MAIN) == pp.event_plan(person, facing_you=True, scale=pp.MAIN_SCREEN_SCALE)
        assert pm.plan_for(person, pm.TREE_CHILD) == pp.tree_plan(person, scale=pp.TREE_CHILD_SCALE)
    for sex, head, body, _age in PEOPLE[::len(AGES)]:
        game = [_canon_draw(d) for d in rig.peep(sex, head, body, at=(120, 90), scale=pp.TREE_CHILD_SCALE)]
        mine = [_canon_layer(layer) for layer in
                pp.tree_plan(pp.Person(sex, head, body), at=(120, 90), scale=pp.TREE_CHILD_SCALE)]
        assert mine == game and all(d[-1] == 60 for d in mine), (sex, head, body)


# ====================================================================== the window
@pytest.fixture
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    yield root
    try:
        root.destroy()
    except Exception:
        pass


def test_the_tools_tab_opens_one_picture_maker(tk_root, tmp_path, monkeypatch):
    import offline_vf2_patcher_gui as gui
    import vf2_save_backup as sb
    folder = tmp_path / "Documents" / "LDW" / "Virtual Families 2 - Modded B204"
    folder.mkdir(parents=True)
    monkeypatch.setattr(sb, "documents_folder", lambda: tmp_path / "Documents")
    app = gui.VF2PatcherGUI(tk_root)
    held = []
    monkeypatch.setattr(app, "_hold", lambda *args, **kwargs: held.append(args))
    maker = app.picture_maker()
    assert maker.window.title() == "Picture Studio" and "picture_maker" in app.help_keys
    maker.window.update()
    assert held == [] and tk_root.grab_current() is None    # not held: the patcher stays usable (VV's way)
    assert app.picture_maker() is maker                                     # one at a time
    assert [maker.notebook.tab(t, "text") for t in maker.notebook.tabs()] == ["From my save", "Make your own",
                                                                             "Text", "Everything", "My pictures"]
    assert maker.window.resizable() == (True, True)
    maker.close()


@needs_game
def test_the_window_draws_and_saves(tk_root, tmp_path):
    (tmp_path / "saves").mkdir()
    saves = _save_folder(tmp_path / "saves", "one_generation_slot3.ldw.gz", 3)
    maker = pm.PictureMaker(tk_root, [saves], str(GAME_DIR))
    maker.quiet = True
    assert maker.current_slot() == 3 and maker.art.present() and not maker.art.patched
    node = next(n for n, it in maker.item_nodes.items() if it.label == "Elsa")
    maker.save_tree.selection_set(node)
    maker._picked_saved()
    values = list(maker.save_controls["view"].cget("values"))
    elsa = next(it for it in maker.items if it.label == "Elsa")
    assert values[:4] == ["In the house", "Details screen", "Event screen", "Main screen portrait"]
    assert values[6] == "Tool tray - not drawn so for them in this save"
    assert values[4:6] == [pm.VIEW_NAMES[v] + ("" if v in elsa.drawn_in else " - not drawn so for them in this save")
                           for v in pm.TREE_VIEWS]
    assert sum(" - not drawn so" in v for v in values[4:6]) == 1           # her own Family Tree place unmarked
    shown = maker.shown["save"]
    assert shown == pm.render_item(maker.art, elsa, pm.HOUSE)
    maker.save_controls["view"].current(1)
    maker._show_saved()
    assert maker.shown["save"] == pm.render_item(maker.art, elsa, pm.DETAILS, big_turn=1)
    maker.save_controls["view"].current(0)
    carrying = maker.save_controls["carrying"]
    assert len(carrying.cget("values")) == 188 and carrying.get() == "Nothing"
    carrying.current(1 + 8)                                            # the fish
    maker._show_saved()
    assert maker.shown["save"] == pm.render_item(maker.art, elsa, pm.HOUSE, carrying="carrying:8")
    assert maker.shown["save"] != pm.render_item(maker.art, elsa, pm.HOUSE)
    assert "Carrying: Fish" in maker.save_preview["info"].cget("text")
    assert "carrying Fish" in maker.picture_name("save")
    maker.save_controls["position"].current(1 + 23)
    maker._show_saved()
    assert maker.shown["save"] == pm.render_item(maker.art, elsa, pm.HOUSE, carrying="carrying:8", position=23)
    carrying.current(0)
    maker.save_controls["position"].current(0)
    maker.save_controls["view"].current(1)
    maker._show_saved()
    maker.size_var.set("2x")
    out = maker.save_png("save", str(tmp_path / "elsa.png"))
    picture = pi.decode_png(out.read_bytes())
    assert (picture.width, picture.height) == ((maker.shown["save"].bbox()[2] - maker.shown["save"].bbox()[0] + 8) * 2,
                                               (maker.shown["save"].bbox()[3] - maker.shown["save"].bbox()[1] + 8) * 2)
    folder = maker.save_all(str(tmp_path / "all"))
    assert len(list(folder.glob("*.png"))) == 8 and "8 picture(s) saved" in maker.last_message
    assert maker.custom_spec()["view"] == pm.HOUSE and maker.shown["custom"] is not None
    maker.custom_boxes["body"]["box"].current(12)
    maker._show_custom()
    assert maker.shown["custom"] == pm.render_custom(maker.art, maker.custom_spec())
    assert len(maker.custom_boxes["body"]["box"].cget("values")) == 50          # no patcher outfits in this game
    unused = [c.key for c in pm.carrying_choices()].index("carrying:45")
    maker.custom_boxes["carrying"]["box"].current(unused)                       # an unused one: offered and drawn
    maker._show_custom()
    assert maker.custom_spec()["carrying"] == "carrying:45"
    assert maker.shown["custom"] == pm.render_custom(maker.art, maker.custom_spec())
    assert "Unused in the game" in maker.custom_preview["info"].cget("text")
    maker.close()


@needs_game
def test_the_window_offers_every_pose_and_greys_what_cannot_be_drawn(tk_root, tmp_path):
    base = gzip.decompress((FIXTURES / "one_generation_slot3.ldw.gz").read_bytes())
    (tmp_path / "Virtual Families 23.ldw").write_bytes(_tray_save(base, {2: pp.MALE_OUTFIT}, male=33, female=-1))
    maker = pm.PictureMaker(tk_root, [tmp_path], str(GAME_DIR))
    maker.quiet = True
    elsa = next(it for it in maker.items if it.label == "Elsa")
    node = next(n for n, it in maker.item_nodes.items() if it is elsa)
    maker.save_tree.selection_set(node)
    maker._picked_saved()
    for index, view in enumerate(pm.ALL_VIEWS):                          # every pose, picked in the window
        maker.save_controls["view"].current(index)
        maker._show_saved()
        assert maker.shown["save"] == pm.render_item(maker.art, elsa, view), view
    assert "Their outfit 35" in maker.save_preview["info"].cget("text")      # the tool tray: her outfit
    grayed = maker.save_grayed.cget("text")                                  # each grayed choice, named with why
    assert grayed.startswith("Grayed out: ") and "Body frame (only the house draws it)" in grayed
    assert "Head turn (the outfit picture is the outfit alone)" in grayed
    assert all(maker.save_names[k].rstrip(":") in grayed for k, box in maker.save_controls.items()
               if k != "view" and str(box.cget("state")) == "disabled")
    maker.save_controls["view"].current(0)
    maker._show_saved()
    assert maker.save_grayed.cget("text") == "Grayed out: Big head turn (only the Details screen has it); " \
                                             "Event head (only the event screen has it)."
    maker.save_controls["view"].current(pm.ALL_VIEWS.index(pm.MAIN))
    maker._show_saved()
    assert "Event head (the main screen's portrait always faces you)" in maker.save_grayed.cget("text")
    maker.custom_boxes["view"]["box"].current(pm.ALL_VIEWS.index(pm.TREE_CHILD))
    maker._show_custom()
    custom = maker.custom_grayed.cget("text")
    assert "Age (the Family Tree draws no age (always the young head))" in custom
    assert "Body frame (in the house) (only the house draws it)" in custom
    outfit = next(it for it in maker.items if it.group == "Tool tray")
    node = next(n for n, it in maker.item_nodes.items() if it is outfit)
    maker.save_tree.selection_set(node)
    maker._picked_saved()
    values = list(maker.save_controls["view"].cget("values"))
    assert values == [f"{pm.VIEW_NAMES[v]} (not available)" for v in pm.PERSON_VIEWS] + ["Tool tray"]
    assert maker.save_controls["view"].current() == len(pm.PERSON_VIEWS) and maker.shown["save"] is not None
    maker.save_controls["view"].current(0)                                  # a greyed one: the reason, no picture
    maker._show_saved()
    assert "save" not in maker.shown
    text = maker.save_preview["info"].cget("text")
    assert "In the house is not available" in text and "not a family member" in text
    assert str(maker.save_controls["frame"].cget("state")) == "disabled"
    assert str(maker.save_controls["view"].cget("state")) == "readonly"
    away = pm.PictureMaker(tk_root, [_save_folder(Path(tempfile.mkdtemp(dir=tmp_path)),
                                                  "ten_generations_slot4.ldw.gz", 4)], str(GAME_DIR))
    away.quiet = True
    gone = next(it for it in away.items if it.group == "In the Family Tree")
    node = next(n for n, it in away.item_nodes.items() if it is gone)
    away.save_tree.selection_set(node)
    away._picked_saved()
    assert away.saved_view(gone) == gone.drawn_in[0]                        # the game's own way first
    away.save_controls["view"].current(0)
    away._show_saved()
    assert away.shown["save"] == pm.render_item(away.art, gone, pm.HOUSE)
    assert "only in the Family Tree" in away.save_preview["info"].cget("text")
    away.close()
    maker.close()


# ---------------------------------------------------------------------- "Save the whole family..."
# The Virtual Villagers patcher's "Save the whole village..." (its tests/test_picture_studio.py,
# test_save_png_and_groups: the groups' folders, every picture in them, a picture that cannot be drawn named in the
# message, and a bad Custom size's warning), step for step.
def _widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _widgets(child)


def _family_window(tk_root, monkeypatch, folders, game_folder="", chosen=""):
    """The window with its message boxes and folder dialog kept: (kind, title, text) for each message, the title of
    each folder dialog asked; the dialog answers `chosen` ("": Cancel)."""
    said, asked = [], []
    monkeypatch.setattr(pm.messagebox, "showinfo", lambda title, text, **_k: said.append(("info", title, text)))
    monkeypatch.setattr(pm.messagebox, "showwarning", lambda title, text, **_k: said.append(("warning", title, text)))
    monkeypatch.setattr(pm.filedialog, "askdirectory", lambda **k: asked.append(k.get("title")) or chosen)
    return pm.PictureMaker(tk_root, folders, game_folder), said, asked


def _family_save(folder: Path) -> Path:
    """The one-generation family, with two outfits in the tool tray: two groups."""
    folder.mkdir(parents=True)
    base = gzip.decompress((FIXTURES / "one_generation_slot3.ldw.gz").read_bytes())
    (folder / "Virtual Families 23.ldw").write_bytes(_tray_save(base, {2: pp.MALE_OUTFIT, 3: pp.FEMALE_OUTFIT},
                                                                male=33, female=48))
    return folder


def test_the_whole_family_button_and_nobody_listed(tk_root, monkeypatch):
    maker, said, asked = _family_window(tk_root, monkeypatch, [])
    save_all = next(w for w in _widgets(maker.window)
                    if w.winfo_class() == "TButton" and w.cget("text") == "Save all in this group...")
    row = save_all.master.pack_slaves()
    assert [b.cget("text") for b in row] == ["Save PNG...", "Save all in this group...", "Save the whole family..."]
    maker.size_var.set("custom")
    maker.width_var.set("x")                       # a bad size too: nobody listed is said first, as VV does
    row[2].invoke()
    assert said == [("info", "Picture Studio", "Pick a save with family members in it first.")] and asked == []
    maker.close()


def test_the_whole_family_with_a_bad_size_and_cancel(tk_root, tmp_path, monkeypatch):
    maker, said, asked = _family_window(tk_root, monkeypatch, [_family_save(tmp_path / "saves")])
    assert maker.items
    before = sorted(tmp_path.rglob("*"))
    maker.size_var.set("custom")
    maker.width_var.set("x")
    assert maker.save_family() is None
    assert said == [("warning", "Picture Studio", "A width or height is a whole number of pixels, 1 or more.")]
    assert asked == []                                       # no folder asked for
    said.clear()
    maker.size_var.set("1x")
    assert maker.save_family() is None                      # Cancel: nothing said, nothing written
    assert asked == ["Save the pictures in..."] and said == []
    assert sorted(tmp_path.rglob("*")) == before
    maker.close()


@needs_game
def test_the_whole_family_saves_every_picture(tk_root, tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    maker, said, asked = _family_window(tk_root, monkeypatch, [_family_save(tmp_path / "saves")], str(GAME_DIR),
                                        chosen=str(out))
    family = maker.slot_var.get().split(": ", 1)[1]
    groups = {it.group for it in maker.items}
    assert groups == {"At home", "Tool tray"}
    target = maker.save_family()
    assert asked == ["Save the pictures in..."]
    assert target == out / pi.safe_file_name(f"{family} - Virtual Families 2")
    assert sorted(p.name for p in target.iterdir()) == sorted(groups)          # a folder for each group
    for group in groups:                                                      # every picture, "<name>.png"
        assert sorted(p.name for p in (target / group).iterdir()) == sorted(
            pi.safe_file_name(it.label) + ".png" for it in maker.items if it.group == group)
    assert said == [("info", "Picture Studio", f"{len(maker.items)} picture(s) saved in {target}.")]
    elsa = next(it for it in maker.items if it.label == "Elsa")              # the first way the game draws her
    assert pi.decode_png((target / "At home" / "Elsa.png").read_bytes()) == pi.export(
        pm.render_item(maker.art, elsa, elsa.drawn_in[0]), **maker.export_choice())
    outfit = next(it for it in maker.items if it.group == "Tool tray")
    assert pi.decode_png((target / "Tool tray" / f"{pi.safe_file_name(outfit.label)}.png").read_bytes()) == \
        pi.export(pm.render_item(maker.art, outfit, pm.TRAY), **maker.export_choice())

    said.clear()                                                              # the folder is taken: " (2)"
    node = next(n for n, it in maker.item_nodes.items() if it is elsa)
    maker.save_tree.selection_set(node)
    maker._picked_saved()
    maker.save_controls["view"].current(pm.ALL_VIEWS.index(pm.DETAILS))       # the picked one: the way shown
    again = maker.save_family()
    assert again == out / pi.safe_file_name(f"{family} - Virtual Families 2 (2)")
    assert len(list(again.rglob("*.png"))) == len(maker.items)
    assert pi.decode_png((again / "At home" / "Elsa.png").read_bytes()) == pi.export(
        pm.render_item(maker.art, elsa, pm.DETAILS), **maker.export_choice())

    said.clear()                                                              # a picture that fails: named, the rest saved
    drawn = maker.render_saved

    def render(item, *args, **kwargs):
        if item.label == "Paulolo":
            raise pi.PictureError("it cannot be drawn")
        return drawn(item, *args, **kwargs)
    maker.render_saved = render
    third = maker.save_family()
    assert third.name == pi.safe_file_name(f"{family} - Virtual Families 2 (3)")
    assert said == [("info", "Picture Studio", f"{len(maker.items) - 1} picture(s) saved in {third}.\n"
                                               "Not saved:\nPaulolo: it cannot be drawn")]
    assert not (third / "At home" / "Paulolo.png").exists()

    said.clear()                                                              # a folder that cannot be made
    blocker = tmp_path / "a file"
    blocker.write_bytes(b"")
    assert maker.save_family(str(blocker)) is None
    assert len(said) == 1 and said[0][:2] == ("warning", "Picture Studio")
    assert said[0][2].startswith("The folder could not be made: ")
    maker.close()


def test_the_three_save_buttons_are_one_row(tk_root, monkeypatch):
    """As the Virtual Villagers patcher's (vv_picture_studio.py:510-513): side by side, in this order."""
    maker, _said, _asked = _family_window(tk_root, monkeypatch, [])
    whole = next(w for w in _widgets(maker.window)
                 if w.winfo_class() == "TButton" and w.cget("text") == "Save the whole family...")
    row = whole.master.pack_slaves()
    assert [b.cget("text") for b in row] == ["Save PNG...", "Save all in this group...", "Save the whole family..."]
    assert [b.pack_info()["side"] for b in row] == ["left", "left", "left"]
    maker.close()


def test_save_all_in_this_group_nothing_picked(tk_root, tmp_path, monkeypatch):
    maker, said, asked = _family_window(tk_root, monkeypatch, [_family_save(tmp_path / "saves")])
    assert maker.items and maker.save_all() is None
    assert said == [("info", "Picture Studio", "Pick a group in the list (or anyone in it) first.")] and asked == []
    maker.close()


@needs_game
def test_save_all_in_this_group_uses_the_virtual_villagers_names(tk_root, tmp_path, monkeypatch):
    """The folder "<family> - <group>" (" (2)" when taken) and each picture "<name>.png", as VV's save_group."""
    out = tmp_path / "out"
    out.mkdir()
    maker, said, asked = _family_window(tk_root, monkeypatch, [_family_save(tmp_path / "saves")], str(GAME_DIR),
                                        chosen=str(out))
    family = maker.slot_var.get().split(": ", 1)[1]
    group = maker.save_tree.get_children()[0]                     # a group's own row: everyone in it
    maker.save_tree.selection_set(group)
    home = [it for it in maker.items if it.group == "At home"]
    target = maker.save_all()
    assert asked == ["Save the pictures in..."] and target == out / pi.safe_file_name(f"{family} - At home")
    assert sorted(p.name for p in target.iterdir()) == sorted(pi.safe_file_name(it.label) + ".png" for it in home)
    assert said == [("info", "Picture Studio", f"{len(home)} picture(s) saved in {target}.")]
    elsa = next(it for it in home if it.label == "Elsa")
    assert pi.decode_png((target / "Elsa.png").read_bytes()) == pi.export(
        pm.render_item(maker.art, elsa, elsa.drawn_in[0]), **maker.export_choice())
    said.clear()
    node = next(n for n, it in maker.item_nodes.items() if it is elsa)      # anyone in it: the same group
    maker.save_tree.selection_set(node)
    maker._picked_saved()
    again = maker.save_all()
    assert again == out / pi.safe_file_name(f"{family} - At home (2)")
    assert len(list(again.glob("*.png"))) == len(home)
    maker.close()


@needs_game
def test_a_group_folder_that_cannot_be_made_is_not_saved_and_the_rest_carry_on(tk_root, tmp_path, monkeypatch):
    """VF2's own choice (kept by the owner, 2026-12-11): a "Not saved" line for each of its pictures, never a stop."""
    out = tmp_path / "out"
    out.mkdir()
    maker, said, _asked = _family_window(tk_root, monkeypatch, [_family_save(tmp_path / "saves")], str(GAME_DIR),
                                         chosen=str(out))
    made = maker._new_folder

    def new_folder(folder, name):
        if name == "Tool tray":
            raise OSError("no room")
        return made(folder, name)
    maker._new_folder = new_folder
    target = maker.save_family()
    tray = [it for it in maker.items if it.group == "Tool tray"]
    assert tray and sorted(p.name for p in target.iterdir()) == ["At home"]
    assert said == [("info", "Picture Studio", f"{len(maker.items) - len(tray)} picture(s) saved in {target}.\n"
                                               "Not saved:\n" + "\n".join(f"{it.label}: no room" for it in tray))]
    maker.close()


@needs_game
def test_no_saved_picture_is_left_when_the_games_pictures_are_gone(tk_root, tmp_path, monkeypatch):
    maker, _said, _asked = _family_window(tk_root, monkeypatch, [_family_save(tmp_path / "saves")], str(GAME_DIR))
    nodes = list(maker.item_nodes)
    maker.save_tree.selection_set(nodes[0])
    maker._show_saved()
    assert maker.shown["save"] is not None
    maker.art = pp.GameArt(None)
    maker.save_tree.selection_set(nodes[1])
    maker._show_saved()
    assert "save" not in maker.shown and maker.save_png("save", str(tmp_path / "x.png")) is None
    assert not (tmp_path / "x.png").exists()
    maker.close()


def test_a_long_folder_name_that_is_taken_keeps_its_number(tmp_path):
    names = [pm.PictureMaker._new_folder(None, tmp_path, "n" * 100).name for _ in range(3)]
    assert names == ["n" * 80, "n" * 76 + " (2)", "n" * 76 + " (3)"]


# ---------------------------------------------------------------------- "Picture Studio Pictures"
# The Virtual Villagers patcher's copy of the game's pictures (vv_picture_image.py picture_source, build_cache;
# vv_picture_studio.py find_game): copied once from the game folder, checked against its manifest, read from there.
def _tree(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in folder.rglob("*") if p.is_file()}


@needs_game
def test_the_pictures_are_copied_once_and_read_from_the_copy(tmp_path):
    before = _tree(GAME_DIR / "Images")
    source = pm.picture_source(GAME_DIR)
    copy = pm.people_copy()
    assert source == pm.Source(copy, str(GAME_DIR)) and copy.parent == pi.cache_root()
    assert pi.cache_root().name == "Picture Studio Pictures"
    manifest = (copy / pi.MANIFEST).read_text(encoding="utf-8")
    assert pi.CACHE_FORMAT in manifest and str(GAME_DIR).replace("\\", "\\\\") in manifest
    for name in pm.people_required() + [f"Images/{n}.png" for n in ("Segoe24", "Segoe36Bold")]:
        assert (copy / name).read_bytes() == (GAME_DIR / name).read_bytes(), name
    assert _tree(GAME_DIR / "Images") == before                                 # the game folder is only read
    stamp = (copy / pi.MANIFEST).stat().st_mtime_ns
    assert pm.picture_source(GAME_DIR) == source and (copy / pi.MANIFEST).stat().st_mtime_ns == stamp  # once
    assert pm.picture_source(None) == source                                   # no game folder: the copy
    assert pm.picture_source(tmp_path) == source                               # not a game folder: the copy
    art = pp.GameArt(source.folder)
    person = pp.Person(pp.FEMALE, 3, 12, 25 * pp.YEAR)
    assert pp.render(art, pm.plan_for(person, pm.HOUSE)) == pp.render(pp.GameArt(GAME_DIR), pm.plan_for(person,
                                                                                                         pm.HOUSE))
    data = bytearray((copy / pm.people_required()[0]).read_bytes())          # a changed file: not used, copied again
    data[-20] ^= 0xFF
    (copy / pm.people_required()[0]).write_bytes(bytes(data))
    assert "does not match its manifest" in pi.PictureCopy(copy, pm.people_required()).problem
    assert pm.picture_source(GAME_DIR) == source
    assert (copy / pm.people_required()[0]).read_bytes() == (GAME_DIR / pm.people_required()[0]).read_bytes()


def test_no_game_folder_and_no_copy(tk_root, tmp_path):
    assert pm.picture_source(None) == pm.Source(None) and pm.picture_source(tmp_path) == pm.Source(tmp_path)
    maker = pm.PictureMaker(tk_root, [], "")
    assert maker.art.folder is None
    assert ("The pictures come from your own copy of Virtual Families 2, and none was found yet: click \"Find "
            "game...\" and pick its game folder (the one with the Images folder).") in maker.status_var.get()
    assert maker.find_button.cget("text") == "Find game..."
    maker.close()


def test_find_game_refuses_a_folder_that_is_not_the_games(tk_root, tmp_path, monkeypatch):
    maker, said, _asked = _family_window(tk_root, monkeypatch, [])
    asked = []
    monkeypatch.setattr(pm.filedialog, "askdirectory", lambda **k: asked.append(k.get("title")) or "")
    assert maker.find_game() == "" and said == [] and asked == ["Choose your Virtual Families 2 game folder"]
    (tmp_path / "Images").mkdir()
    result = maker.find_game(str(tmp_path))
    want = (f"{tmp_path} is not a Virtual Families 2 game folder: its Images folder does not have every picture "
            "the game draws family members with.")
    assert result == want and said == [("warning", "Picture Studio", want)]
    assert maker.game_var.get() == "" and not pm.people_copy().exists()
    maker.close()


@needs_game
def test_find_game_copies_the_pictures(tk_root, monkeypatch):
    maker, said, _asked = _family_window(tk_root, monkeypatch, [])
    assert maker.find_game(str(GAME_DIR / "Images")) == "" and said == []
    assert maker.game_var.get() == str(GAME_DIR) and maker.game_folder == GAME_DIR
    assert maker.art.folder == pm.people_copy() and maker.art.present()
    assert f"Drawn from {GAME_DIR} (copied into Picture Studio Pictures)" in maker.status_var.get()
    assert maker.my_pictures.game_folder() == GAME_DIR                        # My pictures: the game folder itself
    stamp = (pm.people_copy() / pi.MANIFEST).stat().st_mtime_ns
    maker.find_game(str(GAME_DIR))                                             # Find game... copies again
    assert (pm.people_copy() / pi.MANIFEST).stat().st_mtime_ns != stamp
    stamp = (pm.people_copy() / pi.MANIFEST).stat().st_mtime_ns
    maker.copy_again()                                                         # after My pictures wrote in it
    assert (pm.people_copy() / pi.MANIFEST).stat().st_mtime_ns != stamp and maker.everything_rebuild
    maker.close()


@needs_game
def test_a_copy_that_cannot_be_made_is_said_and_the_game_folder_is_read(tk_root, monkeypatch):
    monkeypatch.setattr(pi, "build_copy", lambda *a, **k: (False, "The disk is full."))
    maker, said, _asked = _family_window(tk_root, monkeypatch, [])
    assert maker.find_game(str(GAME_DIR)).startswith("The pictures could not be copied")
    want = ("The pictures could not be copied: The disk is full. They are read from the game folder while this "
            "window is open.")
    assert said == [("warning", "Picture Studio", want)]
    assert maker.art.folder == GAME_DIR and maker.art.present() and want in maker.status_var.get()
    maker.close()


@needs_game
def test_the_everything_tab_reads_its_own_copy(tk_root):
    maker = pm.PictureMaker(tk_root, [], str(GAME_DIR))
    maker.quiet = True
    maker.ensure_catalogue()
    assert maker.everything == pm.Source(pm.everything_copy(), str(GAME_DIR))
    assert maker.catalogue_files.folder == pm.everything_copy()
    assert pm.everything_copy().parent.parent == pi.cache_root() and pm.everything_copy().parent.name == "Everything"
    assert _tree(pm.everything_copy() / "Images").keys() == _tree(GAME_DIR / "Images").keys()
    maker.close()


# ---------------------------------------------------------------------- the window, as VV's Picture Studio
def test_the_window_is_shaped_as_the_virtual_villagers_picture_studio(tk_root):
    """VV's size (1220 x 820, at least 780 x 520 when the screen allows), one top row with the save and then
    "Game folder:" with "Find game...", the "PNG pictures" box, and VV's help window (vv_picture_studio.py)."""
    assert (pm.WIDTH, pm.HEIGHT, pm.MIN_WIDTH, pm.MIN_HEIGHT) == (1220, 820, 780, 520)
    maker = pm.PictureMaker(tk_root, [], "")
    w = maker.window
    sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
    assert tuple(w.minsize()) == (min(780, min(1220, sw - 60)), min(520, min(820, sh - 110)))
    row = maker.find_button.master
    texts = [c.cget("text") for c in row.pack_slaves() if c.winfo_class() in ("TLabel", "TButton")]
    assert [t for t in texts if t != "?"] == ["Save folder:", "Other...", "Family:", "Game folder:", "Find game..."]
    assert "?" in texts
    boxes = [c for c in _widgets(w) if c.winfo_class() == "TLabelframe" and c.cget("text") == "PNG pictures"]
    assert len(boxes) == 1
    inside = [c.cget("text") for c in boxes[0].pack_slaves() if c.winfo_class() in ("TLabel", "TCheckbutton")]
    assert inside[0] == "Size:" and "Small clear margin" in inside
    help_window = maker.show_help()
    text = help_window.help_text
    assert text.winfo_class() == "Text" and str(text.cget("state")) == "disabled"
    assert str(text.cget("yscrollcommand"))
    import vf2_how_to_use
    assert text.get("1.0", "end-1c") == "\n\n".join(vf2_how_to_use.guide("picture_maker").lines)
    assert {b.cget("text") for b in _widgets(help_window) if b.winfo_class() == "TButton"} == {"Close"}
    assert help_window.bind("<Escape>")                                       # Esc closes it
    help_window.destroy()
    maker.close()


def test_what_is_not_checked_is_said():
    holiday = pp.Person(pp.FEMALE, 3, 51, 400)
    assert any(pm.NOT_CHECKED in n for n in pm.notes(pm.HOUSE, holiday, patched=True))
    assert not any(pm.NOT_CHECKED in n for n in pm.notes(pm.HOUSE, holiday, patched=False))
    assert not any(pm.NOT_CHECKED in n for n in pm.notes(pm.DETAILS, pp.Person(pp.FEMALE, 3, 12, 400), True))
    assert any("frame" in n for n in pm.notes(pm.TREE, holiday, patched=True))
    tray = pp.TrayOutfit(2, pp.MALE, 52, True)
    assert any(pm.NOT_CHECKED in n for n in pm.notes(pm.TRAY, None, True, tray))


# ====================================================================== direction, ghost, pictures, skin tone
TONE_LABELS = ["Default/Base Game", "Porcelain", "Fair", "Light golden", "Light olive", "Copper", "Warm brown", "Medium brown",
               "Deep brown", "Dark", "Ebony"]


def test_the_virtual_families_1_choices_are_offered_on_both_people_tabs():
    fields = {f.key: f for f in pm.custom_fields(patched=False)}
    assert [c.key for c in fields["direction"].options] == [None] + list(range(8))
    assert [c.label for c in fields["direction"].options][:5] == [
        "As the body frame faces", "Direction 1: NE", "Direction 2: SE", "Direction 3: SW", "Direction 4: NW"]
    assert [c.key for c in fields["ghost"].options] == [False, True] and fields["ghost"].default is False
    assert [c.label for c in fields["skin"].options] == TONE_LABELS
    assert [c.key for c in fields["skin"].options] == list(range(11)) and fields["skin"].default == 0
    assert [c.patcher for c in fields["skin"].options] == [False] + [True] * 10
    assert [c.key for c in fields["baby_skin"].options] == [pm.SAME_TONE] + list(range(11))
    assert [c.key for c in pm.tone_choices(saved=True)] == [pm.SAVED_TONE] + list(range(11))
    assert [c.label for c in pm.baby_tone_choices(saved=True)][:2] == ["As the game draws them", "Default/Base Game"]
    assert [k for k, _label in pp.LOOKS] == ["game", "stock"]


def test_direction_turns_a_walking_frame_and_sets_where_the_babies_go():
    mum = pp.Person(pp.FEMALE, 3, 10, 400, babies=1)
    for direction in range(4):                       # a walking step in each direction: step + 8 * direction
        body = next(layer for layer in pp.house_plan(mum, 3, 5, direction=direction) if layer.what == "body")
        assert body.col == 3 + 8 * direction
    for direction, behind in ((0, True), (3, True), (4, True), (1, False), (2, False), (5, False), (6, False),
                              (7, False)):
        order = [layer.what for layer in pp.house_plan(mum, 46, 5, direction=direction)]
        assert (order.index("baby") < order.index("body")) is behind, direction
    assert pp.house_plan(mum, 46, 5) == pp.house_plan(mum, 46, 5, direction=pp.facing(46))
    assert pp.facing(32) == -1 and pp.house_plan(mum, 32, 5) == pp.house_plan(mum, 32, 5, direction=2)
    with pytest.raises(pi.PictureError):
        pp.house_plan(mum, 3, 5, direction=4)        # a walking frame has four directions


def test_a_body_position_sets_the_frame_and_direction_as_the_game_waits():
    adult = pp.Person(pp.MALE, 7, 20, 400)
    for position, (anim, table) in enumerate(pp.body_positions()):
        frame, direction, own = pp.waiting_frame(position, 9, 1)
        assert own is (anim >= 0)
        assert frame == (anim if anim >= 0 else 9)
        assert direction == (1 if table == -2 else (table if 0 <= table < 8 else 2))
        plan = pm.plan_for(adult, pm.HOUSE, frame=9, direction=1, position=position)
        assert plan == pp.house_plan(adult, frame, pm.DEFAULT_TURN, position=position, direction=direction)
    walking = pm.plan_for(adult, pm.HOUSE, frame=46, direction=3, position=0)      # (2, -2): step 3, any direction
    assert next(layer for layer in walking if layer.what == "body").col == 2 + 8 * 3
    assert "shadow" not in [layer.what for layer in pm.plan_for(adult, pm.HOUSE, position=pp.NO_SHADOW_POSITION)]
    assert "shadow" in [layer.what for layer in pm.plan_for(adult, pm.HOUSE, position=3)]
    assert any("no frame of its own" in n for n in pm.notes(pm.HOUSE, adult, False, options={"position": 4}))


def test_a_ghost_is_drawn_faded_without_a_shadow(art):
    mum = pp.Person(pp.FEMALE, 3, 10, 400, babies=1)
    plan = pp.house_plan(mum, 46, 5, ghost=True)
    assert [layer.what for layer in plan] == ["body", "head", "baby"]
    assert [layer.alpha for layer in plan] == [pp.GHOST_ALPHA, pp.GHOST_ALPHA, 1.0]   # what is held is drawn as it is
    alive = pp.render(art, pp.house_plan(mum, 46, 5, shadow=False))
    ghost = pp.render(art, plan)
    assert (alive.width, alive.height) == (ghost.width, ghost.height)
    weight = pi.surface_alpha_weight(pp.GHOST_ALPHA)
    assert weight == 191
    body = art.piece(pp.house_plan(mum, 46, 5, shadow=False)[0])
    faded = pi.game_faded(body, pp.GHOST_ALPHA)
    for a, b in zip(body.data[3::4], faded.data[3::4]):
        assert b == ((a * weight + 0x7F) >> 8)
    assert any(pm.NOT_CHECKED not in n and "ghost" in n for n in pm.notes(pm.HOUSE, mum, False,
                                                                          options={"ghost": True}))


@needs_code
def test_direction_ghost_and_body_position_draws_are_the_games(rig):
    """DrawVillager with the villager's direction (CVillager+1BB90), body position (+1BB98) and ghost flag (+1BB50):
    the walking steps in each of their four directions, the other frames in all eight, babies and a carried fish on
    both sides, no shadow in position 6 or for a ghost, a ghost's body and head at 0.75."""
    fish = pp.carried_item("carrying:8")
    checked = 0
    for k, (sex, head, body, age) in enumerate(PEOPLE[::5]):
        babies = (k % 3) + 1 if sex == pp.FEMALE else 0
        cases = [(step, d) for step in (0, 5) for d in range(4)] + [(frame, d) for frame in (33, 46, 48, 55)
                                                                   for d in range(8)]
        for n, (frame, direction) in enumerate(cases):
            ghost = n % 3 == 0
            position = (6, 16, 2, 23, 0)[n % 5]
            at = (500 + n, 300 + k)
            game = [_canon_draw(d) for d in rig.house(sex, head, body, age, frame, 5, direction, babies, at,
                                                       carrying=fish.value, position=position, ghost=ghost)]
            mine = [_canon_layer(layer) for layer in
                    pp.house_plan(pp.Person(sex, head, body, age, babies), frame, 5, at=at, carried=fish,
                                  position=position, direction=direction, ghost=ghost)]
            assert mine == game, (sex, head, body, age, frame, direction, ghost, position)
            checked += 1
    assert checked == len(PEOPLE[::5]) * 40
    # a ghost 15 seconds into its rise is half as solid again: 0.75 * (1 - 15 / 30)
    draws = rig.house(0, 7, 20, 400, 46, 5, 6, 0, (500, 300), ghost=True, ghost_time=15.0)
    assert {d[-1] for d in draws if d[0] == "scene"} == {0.375}


@needs_code
def test_a_ghosts_pixels_are_the_games(rig, art):
    """game_faded against BlitRectWithAlpha with a surface alpha below 1, at full size and scaled."""
    for (image, col, row), pct in (((577, 9, 10), 100), ((577, 9, 10), 76), ((580, 5, 3), 100), ((580, 5, 3), 84)):
        sheet, rect = art.cell(image, col, row)
        cell = sheet.sub(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
        for alpha in (pp.GHOST_ALPHA, 0.375):
            bg = (200, 90, 30)
            sw, sh = cell.width + 12, cell.height + 12
            out = rig.blit(bytes(cell.data), cell.width, cell.height, (0, 0, cell.width, cell.height), 5, 7, pct,
                           (sw, sh), bg, alpha)
            layer = pi.game_faded(pi.game_scaled_cell(cell, (0, 0, cell.width, cell.height), pct), alpha)
            for y in range(sh):
                for x in range(sw):
                    got = tuple(out[(y * sw + x) * 4:(y * sw + x) * 4 + 3])
                    lx, ly = x - 5, y - 7
                    inside = 0 <= lx < layer.width and 0 <= ly < layer.height
                    px = layer.pixel(lx, ly) if inside else (0, 0, 0, 0)
                    if px[3]:
                        assert got == pi.game_blend(bg, px), (image, pct, alpha, x, y)
                    else:            # a pixel the blitter writes at alpha 0 rounds the screen by at most one step
                        assert got in (bg, tuple((0x7F + u * 255) >> 8 for u in bg)), (image, pct, alpha, x, y)


def test_the_stock_look_reads_the_original_my_pictures_kept(tmp_path):
    import json
    import vf2_my_pictures as mine
    game = tmp_path / "game"
    (game / "Images").mkdir(parents=True)
    (game / "Images" / "carrying.png").write_bytes(b"mine")
    originals = game.joinpath(*mine.ORIGINALS.split("/"), "Images")
    originals.mkdir(parents=True)
    (originals / "carrying.png").write_bytes(b"stock")
    record = game.joinpath(*mine.RECORD.split("/"))
    record.write_text(json.dumps({"installed": [{"slot": "Images/carrying.png", "sha256": "", "original_sha256": ""}]}),
                      encoding="utf-8")
    assert pp.GameArt(game).source("Images/carrying.png").read_bytes() == b"mine"
    assert pp.GameArt(game, "stock").source("Images/carrying.png").read_bytes() == b"stock"
    assert pp.GameArt(game, "stock").source("Images/peep_shadow1.png") == game / "Images" / "peep_shadow1.png"
    assert pp.GameArt(game).replaced() == ["Images/carrying.png"]
    record.write_text(json.dumps({"installed": [{"slot": "Images/carrying.png", "held": True}]}), encoding="utf-8")
    assert pp.GameArt(game, "stock").source("Images/carrying.png").read_bytes() == b"mine"   # held: the slot is stock


def _independent_row(sheet: str, row: int, tone: int) -> bytes:
    """A row of cells recoloured as the Skin Tones DLL does, cut with Pillow straight from the game's sheet and its
    shipped mask (the same Band the DLL is held to in tests/test_b200_skin_tones.py)."""
    image_mod = pytest.importorskip("PIL.Image")
    import vf2_skin_art as skin_art
    image_mod.MAX_IMAGE_PIXELS = None
    entry = skin_art.mask_info()[sheet.lower()]
    cell_h = entry["height"] // entry["rows"]
    picture = image_mod.open(GAME_DIR / "Images" / sheet).convert("RGBA")
    band = picture.crop((0, row * cell_h, picture.width, (row + 1) * cell_h)).tobytes()
    _w, _h, weights = skin_art.read_mask(skin_art.mask_file(entry["sheet"]).read_bytes())
    members, outline = {}, set()
    for y in range(cell_h):
        for x in range(picture.width):
            value = weights[(row * cell_h + y) * entry["width"] + x]
            share = skin_art.share(value, band[4 * (y * picture.width + x) + 3])
            if share:
                members[y * picture.width + x] = share
                if value == skin_art.MASK_OUTLINE:
                    outline.add(y * picture.width + x)
    out = bytearray(band)
    cell = picture.width // skin_art.COLUMNS[sheet.lower()]          # each person shaded on their own skin
    for i, rgb in skin_art.Band(band, members, picture.width, cell, skin_art.PEOPLE_ACROSS[sheet.lower()],
                                sheet.lower() in skin_art.HEAD_SHEETS, outline).toned(tone).items():
        out[4 * i:4 * i + 3] = bytes(rgb)
    return bytes(out)


@needs_game
def test_a_skin_tone_is_the_skin_tones_dlls_recolour_pixel_for_pixel(art):
    import vf2_skin_art as skin_art
    toner = skin_art.Toner(art)
    for sheet, row, tone in (("female_bodies00.png", 12, 10), ("male_heads10.png", 46, 5), ("bigheads00.png", 7, 1),
                             ("highrez_bodies_final2.png", 3, 8), ("carrying.png", 0, 6)):
        made = toner.toned_row(f"Images/{sheet}", row, tone)
        assert bytes(made.data) == _independent_row(sheet, row, tone), (sheet, row, tone)
    mum = pp.Person(pp.FEMALE, 7, 12, 400, babies=2)
    plan = pp.house_plan(mum, 46, 5, carried=pp.carried_item("carrying:8"))
    toned = {layer.what: art.toned_piece(layer, 4) for layer in plan}
    plain = {layer.what: art.piece(layer) for layer in plan}
    assert toned["shadow"] == plain["shadow"] and toned["carried"] == plain["carried"]     # never toned
    assert toned["body"] != plain["body"] and toned["head"] != plain["head"] and toned["baby"] != plain["baby"]
    body = plan[1]
    sheet, rect = art.cell(body.image, body.col, body.row)
    assert art.relative_of(sheet) == "images/female_actions00.png"             # standing: the actions sheet
    row = toner.toned_row("Images/female_actions00.png", body.row, 4)
    assert toned["body"] == row.sub(rect[0], 0, rect[2] - rect[0], rect[3] - rect[1])
    assert pp.render(art, plan) == pp.render(art, plan, 0, 0)
    assert pp.render(art, plan, 4, 4) != pp.render(art, plan, 4, 0)                   # the babies have their own
    preview = skin_art._TonedArt(GAME_DIR)
    preview.tone = 4
    assert preview.piece(body) == toned["body"]                                        # one toner for both
    for view in (pm.DETAILS, pm.EVENT, pm.TREE):
        layers = pm.plan_for(mum, view)
        assert all(art.toned_piece(layer, 9) != art.piece(layer) for layer in layers if layer.what != "shadow")
    assert art.toned_piece(pp.tray_outfit_plan(pp.FEMALE, 12)[0], 9) == art.piece(pp.tray_outfit_plan(pp.FEMALE, 12)[0])


@needs_game
def test_a_sheet_that_is_not_the_games_own_is_drawn_in_the_games_own_skin(tmp_path):
    changed = tmp_path / "female_heads00.png"
    changed.write_bytes((GAME_DIR / "Images" / "female_heads00.png").read_bytes() + b"\0")
    art = pp.GameArt(GAME_DIR)
    real = art.source
    art.source = lambda rel: changed if rel.replace("\\", "/").lower().endswith("female_heads00.png") else real(rel)
    problems: list = []
    plan = pp.house_plan(pp.Person(pp.FEMALE, 7, 12, 400), 46, 5)
    picture = pp.render(art, plan, 3, 0, problems)
    assert problems == ["Images\\female_heads00.png is not the game's own picture, so Skin Tones draws it as it is."]
    assert art.toned_piece(plan[2], 3) == art.piece(plan[2]) and art.toned_piece(plan[1], 3) != art.piece(plan[1])
    assert picture != pp.render(art, plan)
    assert any("game's own skin" in n for n in pm.notes(pm.HOUSE, pp.Person(1, 7, 12), False, problems=problems))


def test_the_skin_tones_file_gives_a_saved_family_member_their_tone(tmp_path):
    import vf2_skin_tones as skin
    import vf2_save_reader as reader
    folder = _save_folder(tmp_path, "pending_birth_slot1.ldw.gz", 1)
    data = gen_save(folder, 1)
    save = reader.parse_family_save(data)
    entries = []
    for slot, tone in ((0, 6), (9, skin.GAME_OWN), (1, 9)):            # Wizzy, Oslo (Default/Base Game), her baby
        record = save.villagers[slot]
        entries.append(skin.Entry(slot, record.gender, skin._stored_name(data, slot).ljust(26, b"\0"), tone,
                                  tone if tone <= skin.TONE_COUNT else 0,
                                  record.head, record.body, (0, 0), (0, 0), slot))
    sidecar = skin.sidecar_path(folder, 1)
    sidecar.parent.mkdir(parents=True)
    sidecar.write_bytes(skin.make_file(skin.ToneFile(skin.fnv1a64(data), len(data), 1, 0, 1, tuple(entries))))
    assert pm.kept_tones(folder, 1, data, save) == ({0: 6}, (9,))
    items = {it.label: it for it in pm.saved_items(folder, 1) if it.group == "At home"}
    wizzy, oslo = items["Wizzy"], items["Oslo"]
    assert (wizzy.tone, wizzy.baby_tone, oslo.tone) == (6, (9,), 0)
    assert "Skin tone: Warm brown" in wizzy.detail
    # twins and triplets: one tone each, in the order the game reserved their slots (the order it draws the bundles);
    # a Default/Base Game baby is the game's own art (0)
    import dataclasses
    triplets = dataclasses.replace(save, pending_baby_slots=(1, 9, 0))
    assert pm.kept_tones(folder, 1, data, triplets) == ({0: 6}, (9, 0, 6))
    assert pm.kept_tones(folder, 1, data, dataclasses.replace(save, pending_baby_slots=(9, 1, -1)))[1] == (0, 9)
    assert pm.kept_tones(folder, 3, data, save) == ({}, ())               # no file for that save
    sidecar.write_bytes(b"damaged")
    assert pm.kept_tones(folder, 1, data, save) == ({}, ())


@pytest.mark.parametrize("held,want", [((9, 2, 10), (9, 2, 10)), ((0, 10, 1), (0, 10, 1)), ((4, 4, 0), (4, 4, 0)),
                                       (7, (7, 7, 7)), ((5,), (5, 0, 0))])
def test_each_held_baby_is_drawn_in_its_own_tone(monkeypatch, held, want):
    """The owner, 2026-12-08: "everyone gets whatever skin tone they're set to". Picture Studio draws bundle k in
    the k-th baby's tone, as the DLL does; one tone (Make your own, Same as the skin tone or a pick) is used for all."""
    assert pp.baby_tones(held, 3) == want
    asked = []

    class Art:
        def toned_piece(self, layer, tone, problems=None):
            asked.append((layer.what, tone))
            return pi.Image(1, 1)

    monkeypatch.setattr(pp, "where", lambda art, layer: (0, 0))
    plan = pp.house_plan(pp.Person(pp.FEMALE, 7, 12, 400, babies=3), 46, 5)
    pp.render(Art(), plan, 3, held)
    assert tuple(t for what, t in asked if what == "baby") == want
    assert all(t == 3 for what, t in asked if what != "baby")
    said = pm.notes(pm.HOUSE, pp.Person(pp.FEMALE, 7, 12, 400, babies=3), False, tones=(3, held))
    assert any(n.startswith("The babies she is expecting:") for n in said)


def gen_save(folder: Path, slot: int) -> bytes:
    import vf2_genealogy as gen
    return gen.save_path(folder, slot).read_bytes()


@needs_game
def test_the_window_offers_the_new_choices(tk_root, tmp_path):
    (tmp_path / "saves").mkdir()
    saves = _save_folder(tmp_path / "saves", "pending_birth_slot1.ldw.gz", 1)
    maker = pm.PictureMaker(tk_root, [saves], str(GAME_DIR))
    maker.quiet = True
    node = next(n for n, it in maker.item_nodes.items() if it.label == "Wizzy")
    maker.save_tree.selection_set(node)
    maker._picked_saved()
    wizzy = maker.selected_item()
    controls = maker.save_controls
    assert list(controls["skin"].cget("values")) == ["As the Skin Tones file has it"] + TONE_LABELS
    assert list(controls["baby_skin"].cget("values"))[0] == "As the game draws them"
    assert list(controls["ghost"].cget("values")) == ["Alive", "Ghost (as the game draws one when they die)"]
    assert len(controls["direction"].cget("values")) == 9
    controls["ghost"].current(1)
    controls["skin"].current(1 + 5)                                     # Copper
    controls["direction"].current(1 + 1)                                # SE
    maker._show_saved()
    assert maker.shown["save"] == pm.render_item(maker.art, wizzy, pm.HOUSE, ghost=True, skin_tone=5, direction=1)
    assert "ghost" in maker.save_preview["info"].cget("text") and "Copper" in maker.save_preview["info"].cget("text")
    controls["position"].current(1 + 2)                                 # sitting: the frame and direction are its own
    maker._show_saved()
    assert str(controls["frame"].cget("state")) == "disabled" and str(controls["direction"].cget("state")) == "disabled"
    maker.custom_boxes["skin"]["box"].current(10)
    maker.custom_boxes["ghost"]["box"].current(1)
    maker._show_custom()
    assert maker.custom_spec()["skin"] == 10 and maker.custom_spec()["ghost"] is True
    assert maker.shown["custom"] == pm.render_custom(maker.art, maker.custom_spec())
    assert "Ebony" in maker.picture_name("custom") and "ghost" in maker.picture_name("custom")
    maker.custom_boxes["view"]["box"].current(pm.ALL_VIEWS.index(pm.TRAY))   # the tool tray
    maker._show_custom()
    assert maker.shown["custom"] == pp.render(maker.art, pp.tray_outfit_plan(maker.custom_spec()["sex"],
                                                                             maker.custom_spec()["body"]))
    assert str(maker.custom_boxes["skin"]["box"].cget("state")) == "disabled"
    maker.look_box.current(1)
    maker._game_changed()
    assert maker.art.look == "stock" and "stock game" in maker.status_var.get()
    maker.close()


def test_a_family_tree_member_keeps_their_tone_from_the_skin_tones_file(tmp_path):
    """Someone only in the Family Tree is found as the DLL's TreePerson finds them: by their generation and place, or
    one generation over (an heir), with the same name and sex."""
    import vf2_skin_tones as skin
    import vf2_save_reader as reader
    folder = _save_folder(tmp_path, "ten_generations_slot4.ldw.gz", 4)
    data = gen_save(folder, 4)
    save = reader.parse_family_save(data)
    first = save.family_tree.generations[0]
    jessiana, brunory = first.parent1, first.children[0]

    def entry(peep, tone, gen, place):
        return skin.Entry(-1, peep.gender, peep.name.encode("cp1252").ljust(26, b"\0"), tone, tone, peep.head,
                          peep.body, (gen, 0), (place, 0), place)

    sidecar = skin.sidecar_path(folder, 4)
    sidecar.parent.mkdir(parents=True)

    def write(*entries):
        sidecar.write_bytes(skin.make_file(skin.ToneFile(skin.fnv1a64(data), len(data), 10, 0, 1, entries)))

    write(entry(jessiana, 8, 1, 0), entry(brunory, 3, 1, 2))
    assert {k: v for k, v in pm.tree_tones(folder, 4, data, save).items() if k.startswith("g1.")} == \
        {"g1.p1": 8, "g1.c0": 3}
    items = {it.label: it for it in pm.saved_items(folder, 4) if it.group == "In the Family Tree"}
    assert items["Jessiana"].tone == 8 and "Skin tone: Deep brown" in items["Jessiana"].detail
    if HAVE_GAME:                                       # As the Skin Tones file has it: drawn in her tone
        art = pp.GameArt(GAME_DIR)
        assert pm.render_item(art, items["Jessiana"], pm.TREE) ==             pm.render_item(art, items["Jessiana"], pm.TREE, skin_tone=8) !=             pm.render_item(art, items["Jessiana"], pm.TREE, skin_tone=0)
    # the wrong name at that place: not her
    write(skin.Entry(-1, jessiana.gender, b"Someone".ljust(26, b"\0"), 8, 8, jessiana.head, jessiana.body, (1, 0),
                     (0, 0), 0))
    assert "g1.p1" not in pm.tree_tones(folder, 4, data, save)
    # held at the place of the generation over on the other side (an heir): found by name, sex, head and body
    write(entry(jessiana, 6, 2, 3))
    assert pm.tree_tones(folder, 4, data, save).get("g1.p1") == 6
    write(entry(jessiana, 6, 2, 0))                     # a parent's place both times: not the heir rule
    assert "g1.p1" not in pm.tree_tones(folder, 4, data, save)
