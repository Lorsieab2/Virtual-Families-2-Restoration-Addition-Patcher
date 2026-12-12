"""Every patcher picture of a person shows that person's set skin tone (the owner, 2026-12-08: "everyone gets whatever
skin tone they're set to"; "babies born with the default tone should have the default tone as babies").

A tone 1-10 is drawn with vf2_skin_art.Toner (the recolor vf2skin_b200.dll draws); Default/Base Game (15) and no
tone (0) are the game's own art, pixel for pixel.  Each site that draws a person is checked: Picture Studio's every
view (the house, a ghost, the Details screen, an event, the main screen, the Family Tree, young and old heads), the
babies a mother holds (each in their own tone), the Holiday outfits, Picture Studio's Save all in this group (each
person in their own tone, whatever tone is picked for the one shown), and the Family Tree Maker's heads (the tree,
Family Member Info, the PNG and SVG exports).

The pixel tests need the original game folder (VF2_VANILLA_GAME_DIR, or work/vanilla_runtime_payload; only read);
the Holiday outfits a patched game (the folder of VF2_B200_CORE_EXE or VF2_B209_CORE_EXE); the windows a display.
"""
from __future__ import annotations

import gzip
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import vf2_people_pictures as pp  # noqa: E402
import vf2_picture_image as pi  # noqa: E402
import vf2_picture_maker as pm  # noqa: E402
import vf2_skin_tones as skin  # noqa: E402

GAME_DIR = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
FIXTURES = ROOT / "tests" / "fixtures" / "vf2_saves"
HAVE_GAME = (GAME_DIR / "Images" / "female_bodies00.png").is_file() and (GAME_DIR / "Assets" / "animpts.dat").is_file()
needs_game = pytest.mark.skipif(not HAVE_GAME, reason="no original game folder (work/vanilla_runtime_payload)")

EBONY = skin.TONE_NAMES.index("Ebony") + 1
DEFAULTS = (skin.GAME_OWN, 0)                   # Default/Base Game, and no tone: the game's own art


def _patched_game() -> Path | None:
    for name in ("VF2_B200_CORE_EXE", "VF2_B209_CORE_EXE"):
        if os.environ.get(name):
            folder = Path(os.environ[name]).parent
            if pp.GameArt(folder).patched and pp.GameArt(folder).present():
                return folder
    return None


def _stock(art: pp.GameArt, plan) -> pi.Image:
    """The plan composited from the game's own pictures with no toner at all (GameArt.piece)."""
    placed = [(*pp.where(art, layer), art.piece(layer)) for layer in plan]
    left = min(x for x, _y, _p in placed)
    top = min(y for _x, y, _p in placed)
    canvas = pi.Image(max(x + p.width for x, _y, p in placed) - left, max(y + p.height for _x, y, p in placed) - top)
    for x, y, p in placed:
        canvas.draw(p, x - left, y - top)
    return canvas


def _check(art: pp.GameArt, plan, name: str) -> None:
    """Default/Base Game and no tone draw exactly the stock picture; Ebony recolors every body, head and held baby."""
    plain = _stock(art, plan)
    for tone in DEFAULTS:
        problems: list = []
        assert pp.render(art, plan, tone, tone, problems) == plain and not problems, (name, tone)
    problems = []
    assert pp.render(art, plan, EBONY, EBONY, problems) != plain and not problems, name
    for layer in plan:
        if layer.what in ("body", "head", "baby"):
            assert art.toned_piece(layer, EBONY) != art.piece(layer), (name, layer)
            if layer.percent == 100:            # unscaled: the recolor keeps every pixel's alpha
                assert art.toned_piece(layer, EBONY).data[3::4] == art.piece(layer).data[3::4], (name, layer)
            for tone in DEFAULTS:
                assert art.toned_piece(layer, tone) == art.piece(layer), (name, layer, tone)


@pytest.fixture(scope="module")
def art():
    if not HAVE_GAME:
        pytest.skip("no original game folder (work/vanilla_runtime_payload)")
    return pp.GameArt(GAME_DIR)


@needs_game
@pytest.mark.parametrize("age", [150, 400, 1000])          # a child, a grown-up, an old head (heads10, bigheads10)
def test_picture_studio_every_view_is_the_set_tone_and_default_is_stock(art, age):
    for sex, head, body in ((pp.FEMALE, 7, 12), (pp.MALE, 3, 5)):
        person = pp.Person(sex, head, body, age)
        for view in (pm.HOUSE, pm.DETAILS, pm.EVENT, pm.MAIN, pm.TREE, pm.TREE_CHILD):
            _check(art, pm.plan_for(person, view), (sex, age, view))
        _check(art, pm.plan_for(person, pm.HOUSE, ghost=True), (sex, age, "ghost"))
    old = pm.plan_for(pp.Person(pp.FEMALE, 7, 12, 1000), pm.DETAILS)
    if age == 1000:                                          # the old heads really are the ones toned
        assert art.relative_of(art.cell(old[1].image, old[1].col, old[1].row)[0]) == "images/bigheads10.png"


@needs_game
def test_each_held_baby_is_its_own_tone_and_a_default_baby_is_stock(art):
    plan = pm.plan_for(pp.Person(pp.FEMALE, 7, 12, 400, babies=3), pm.HOUSE, frame=46)
    babies = [layer for layer in plan if layer.what == "baby"]
    assert len(babies) == 3
    held = (skin.GAME_OWN, EBONY, 0)                         # a Default baby, an Ebony one, one with no tone
    picture = pp.render(art, plan, EBONY, held)
    for layer, tone in zip(babies, held):
        assert (art.toned_piece(layer, tone) == art.piece(layer)) == (tone != EBONY)
    # the babies never take their mother's tone: an Ebony mother of Default babies draws stock babies
    assert picture != pp.render(art, plan, EBONY, EBONY)
    mother_only = pp.render(art, plan, EBONY, skin.GAME_OWN)
    stock_mother = pp.render(art, plan, skin.GAME_OWN, EBONY)
    assert mother_only != stock_mother and stock_mother != _stock(art, plan)
    # From my save: the tone the Skin Tones file keeps for each baby, and nothing for a Default one
    item = pm.SavedItem("slot0", "Mum", "At home", pm.ALL_VIEWS, pp.Person(pp.FEMALE, 7, 12, 400, babies=3),
                        tone=EBONY, baby_tone=(0, EBONY, 0))
    assert pm.render_item(art, item, pm.HOUSE, frame=46) == pp.render(art, plan, EBONY, (0, EBONY, 0))


def test_holiday_outfits_are_toned_and_default_is_stock():
    folder = _patched_game()
    if folder is None:
        pytest.skip("no patched game with the Holiday outfits (VF2_B200_CORE_EXE or VF2_B209_CORE_EXE)")
    art = pp.GameArt(folder)
    for body in pp.EXPANSION_BODIES:
        person = pp.Person(pp.FEMALE, 7, body, 400)
        for plan in (pp.event_plan(person, facing_you=True, patched=True), pp.details_plan(person, 0, patched=True),
                     pp.house_plan(person, 46, 5, patched=True)):
            assert any(layer.file for layer in plan if layer.what == "body")
            _check(art, plan, body)


def _tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    return root


def _tone_file(folder: Path, slot: int, tones: dict) -> None:
    import vf2_save_reader as reader
    data = (folder / f"Virtual Families 2{slot}.ldw").read_bytes()
    save = reader.parse_family_save(data)
    entries = []
    for villager, tone in tones.items():
        v = save.villagers[villager]
        entries.append(skin.Entry(villager, v.gender, skin._stored_name(data, villager).ljust(26, b"\0"), tone,
                                  tone if tone <= skin.TONE_COUNT else 0, v.head, v.body, (0, 0), (0, 0),
                                  villager + 1))
    path = skin.sidecar_path(folder, slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(skin.make_file(skin.ToneFile(skin.fnv1a64(data), len(data),
                                                  save.family_tree.num_generations, 0, 1, tuple(entries))))


@needs_game
def test_save_all_draws_everyone_else_in_their_own_tone(tmp_path, monkeypatch):
    """A tone picked for the one shown is theirs only: Save all in this group draws everyone else as the Skin Tones
    file has them (a Default/Base Game member stays the game's own art, never the tone picked)."""
    root = _tk_root()
    try:
        saves = tmp_path / "saves"
        saves.mkdir()
        (saves / "Virtual Families 23.ldw").write_bytes(
            gzip.decompress((FIXTURES / "one_generation_slot3.ldw.gz").read_bytes()))
        _tone_file(saves, 3, {0: 1, 1: EBONY, 3: skin.GAME_OWN})         # Elsa Porcelain, Paulolo Ebony, Pierur Default
        maker = pm.PictureMaker(root, [saves], str(GAME_DIR))
        maker.quiet = True
        items = {it.label: it for it in maker.items if it.group == "At home"}
        assert (items["Elsa"].tone, items["Paulolo"].tone, items["Pierur"].tone) == (1, EBONY, 0)
        node = next(n for n, it in maker.item_nodes.items() if it.label == "Paulolo")
        maker.save_tree.selection_set(node)
        maker._picked_saved()
        maker.save_controls["skin"].current(1 + 5)                     # Copper, for Paulolo only
        maker._show_saved()
        saved: dict = {}
        real = pi.save_png

        def keep(image, path, **options):
            saved[Path(path).stem] = image                       # "<name>.png", as VV names them
            return real(image, path, **options)

        monkeypatch.setattr(pi, "save_png", keep)
        maker.save_all(str(tmp_path / "all"))
        for name, item in items.items():
            view = item.drawn_in[0]
            want = pm.render_item(maker.art, item, view, skin_tone=5 if name == "Paulolo" else pm.SAVED_TONE,
                                  baby_skin=pm.SAVED_TONE, patched=maker.look_patched())
            assert saved[name] == want, name
        stock = pm.render_item(maker.art, items["Pierur"], items["Pierur"].drawn_in[0], skin_tone=0)
        assert saved["Pierur"] == stock                                  # Default: never the Copper picked
        assert saved["Elsa"] != pm.render_item(maker.art, items["Elsa"], items["Elsa"].drawn_in[0], skin_tone=5)
        maker.close()
    finally:
        root.destroy()


def _tree(tmp_path: Path):
    import vf2_family_tree as ft
    import vf2_genealogy as gen
    fam = tmp_path / "family"
    fam.mkdir()
    (fam / "Virtual Families 23.ldw").write_bytes(gzip.decompress((FIXTURES / "one_generation_slot3.ldw.gz").read_bytes()))
    _tone_file(fam, 3, {1: EBONY, 3: skin.GAME_OWN})                     # Paulolo Ebony, Pierur Default
    game = tmp_path / "game"
    (game / "Images").mkdir(parents=True)
    for name in ("male_heads00.png", "female_heads00.png"):
        shutil.copyfile(GAME_DIR / "Images" / name, game / "Images" / name)
    (game / ft.SKIN_TONES_FILES).mkdir()
    (game / ft.SKIN_TONES_FILES / "vf2skin_b200.dll").write_bytes(b"stand-in")
    (game / ft.SKIN_TONES_FILES / "vf2skin.ini").write_bytes(b"[Patches]\r\nSkinTones=1\r\n")
    village, edits, lay = ft.build(fam, gen.GAME, 3)
    present = ft.sheets_present(gen.GAME, game / "Images", village, edits)
    return ft, gen, village, edits, lay, present, game / "Images"


@needs_game
def test_family_tree_heads_and_exports_are_the_set_tone(tmp_path):
    ft, gen, village, edits, lay, present, images = _tree(tmp_path)
    people = {p.name: p for p in village.people.values()}
    ebony, default = people["Paulolo"], people["Pierur"]
    assert (ebony.skin_tone, default.skin_tone) == (EBONY, 0)
    toned = ft.toned_name(EBONY, "male_heads00.png")
    assert ft.sheet_name(gen.GAME, ebony, present) == toned
    assert ft.sheet_name(gen.GAME, default, present) == "male_heads00.png"
    x0 = ft.HEAD_FRAME * ft.HEAD_W
    own = pi.decode_png((images / "male_heads00.png").read_bytes())
    made = pi.decode_png(present[toned].read_bytes())
    cell = (x0, ebony.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H)
    assert made.sub(*cell) != own.sub(*cell) and made.sub(*cell).data[3::4] == own.sub(*cell).data[3::4]
    sc = ft.scene(lay, gen.GAME_TITLE, present, images)
    heads = {h.pid: h for h in sc.items if isinstance(h, ft.Head)}
    assert heads[ebony.id].sheet == toned and heads[default.id].sheet == "male_heads00.png"
    svg = ft.to_svg(sc, present)
    assert svg.count("<image") >= 3                                     # the toned sheet is in the SVG export


@needs_game
def test_family_member_info_face_is_the_set_tone(tmp_path):
    import types
    import vf2_member_info as mi
    ft, gen, village, edits, lay, present, _images = _tree(tmp_path)
    people = {p.name: p for p in village.people.values()}
    root = _tk_root()
    try:
        import tkinter as tk
        holder = types.SimpleNamespace(editor=types.SimpleNamespace(present=present, game=gen.GAME, edits=edits,
                                                                    village=village),
                                       sheets={}, text=tk.Text(root))
        for name, sheet in (("Paulolo", ft.toned_name(EBONY, "male_heads00.png")), ("Pierur", "male_heads00.png")):
            p = people[name]
            face = mi.VillagerInfoTab._face(holder, p)
            assert face is not None and str(present[sheet]) in holder.sheets, name
            source = pi.decode_png(present[sheet].read_bytes())
            bx0, by0, _bx1, _by1 = ft.head_boxes(present[sheet]).get(ft.look_of(edits, village, p)[0], ft.DEFAULT_BOX)
            for fx, fy in ((10, 10), (15, 20)):
                want = source.pixel(ft.HEAD_FRAME * ft.HEAD_W + bx0 + fx, p.head * ft.HEAD_H + by0 + fy)
                if want[3] == 255:
                    got = face.get(fx * mi.ICON_ZOOM, fy * mi.ICON_ZOOM)
                    got = tuple(int(v) for v in (got.split() if isinstance(got, str) else got))[:3]
                    assert got == tuple(want[:3]), (name, fx, fy)
    finally:
        root.destroy()


def test_src_and_work_are_the_same():
    for name in ("vf2_picture_maker.py", "vf2_people_pictures.py", "vf2_skin_art.py", "vf2_family_tree.py",
                 "vf2_member_info.py"):
        assert (ROOT / "src" / name).read_bytes() == (ROOT / "work" / name).read_bytes(), name
