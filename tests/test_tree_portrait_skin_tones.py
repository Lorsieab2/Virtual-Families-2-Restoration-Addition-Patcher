"""Family Tree portraits show the person's skin tone (a port of the Virtual Villagers Fun Patcher's).

Each family member carries the tone the Skin Tones file keeps for them, found as vf2skin_b200.dll finds the person it
draws (vf2_genealogy.read_skin_tones, through vf2_picture_maker.kept_tones and tree_tones: someone in the house by
villager slot, sex and stored name; anyone else by their Family Tree place), and the tree draws their head from a
copy of the head sheet toned as the game tones that row (vf2_skin_art.Toner.toned_row, the recolor
tests/test_b200_skin_tones.py holds to the DLL).  A head with no tone, Default/Base Game, Skin Tones off, or a sheet
that is not the game's own is drawn exactly as before.

The families are the fixture saves (tests/fixtures/vf2_saves).  The pixel tests need the original game folder
(VF2_VANILLA_GAME_DIR, or work/vanilla_runtime_payload; only read: its two head sheets are copied).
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

import vf2_family_tree as ft
import vf2_genealogy as gen
import vf2_save_reader as reader
import vf2_skin_tones as skin

FIXTURES = ROOT / "tests" / "fixtures" / "vf2_saves"
GAME_DIR = Path(os.environ.get("VF2_VANILLA_GAME_DIR") or ROOT / "work" / "vanilla_runtime_payload")
HAVE_GAME = all((GAME_DIR / "Images" / n).is_file() for n in ("male_heads00.png", "female_heads00.png"))
needs_game = pytest.mark.skipif(not HAVE_GAME, reason="no original game folder (work/vanilla_runtime_payload)")

# One generation, everyone at home (slots 0..7): Elsa, Paulolo, Merlino, Pierur, Stephor, Zigo, Lola, Snap.
LIVING = {0: 1, 1: 10, 2: 5, 3: skin.GAME_OWN, 4: 8, 6: 3}       # Pierur Default/Base Game; Zigo, Snap: no entry
WANT = {"Elsa": 1, "Paulolo": 10, "Merlino": 5, "Pierur": 0, "Stephor": 8, "Zigo": 0, "Lola": 3, "Snap": 0}


def _folder(root: Path, fixture: str, slot: int) -> tuple[Path, bytes]:
    root.mkdir(parents=True, exist_ok=True)
    data = gzip.decompress((FIXTURES / fixture).read_bytes())
    (root / f"Virtual Families 2{slot}.ldw").write_bytes(data)
    return root, data


def _write(folder: Path, slot: int, data: bytes, entries, generations: int, save_hash: int | None = None) -> None:
    path = skin.sidecar_path(folder, slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(skin.make_file(skin.ToneFile(skin.fnv1a64(data) if save_hash is None else save_hash, len(data),
                                                  generations, 0, 1, tuple(entries))))


def _one_generation(root: Path, tones=LIVING) -> Path:
    folder, data = _folder(root, "one_generation_slot3.ldw.gz", 3)
    save = reader.parse_family_save(data)
    entries = []
    for slot, tone in tones.items():
        v = save.villagers[slot]
        entries.append(skin.Entry(slot, v.gender, skin._stored_name(data, slot).ljust(26, b"\0"), tone, tone, v.head,
                                  v.body, (0, 0), (0, 0), slot + 1))
    _write(folder, 3, data, entries, save.family_tree.num_generations)
    return folder


def _by_name(village):
    return {p.name: p for p in village.people.values()}


def test_the_living_carry_the_tone_the_dll_draws_them_in(tmp_path):
    people = _by_name(gen.load_village(_one_generation(tmp_path), slot=3))
    assert {name: people[name].skin_tone for name in WANT} == WANT
    assert "skin tone: Ebony" in gen.describe_person(None, people["Paulolo"])
    assert "skin tone" not in gen.describe_person(None, people["Pierur"])


def test_the_departed_by_their_family_tree_place(tmp_path):
    folder, data = _folder(tmp_path, "ten_generations_slot4.ldw.gz", 4)
    save = reader.parse_family_save(data)
    first = save.family_tree.generations[0]

    def entry(peep, tone, g, place, name=None):
        return skin.Entry(-1, peep.gender, (name or peep.name).encode("cp1252").ljust(26, b"\0"), tone, tone,
                          peep.head, peep.body, (g, 0), (place, 0), place + 1)

    _write(folder, 4, data, [entry(first.parent1, 10, 1, 0), entry(first.children[0], 1, 1, 2),
                             entry(first.children[1], 6, 1, 3, name="Someone")], 10)
    people = {p.seat: p for p in gen.load_village(folder, slot=4).people.values()}
    assert people["g1.p1"].skin_tone == 10 and people["g1.c0"].skin_tone == 1
    assert people["g1.c1"].skin_tone == 0                    # another name at that place: not them
    assert all(p.skin_tone == 0 for s, p in people.items() if s not in ("g1.p1", "g1.c0"))


def test_no_file_or_another_familys_file_gives_no_tone(tmp_path):
    folder, data = _folder(tmp_path / "none", "one_generation_slot3.ldw.gz", 3)
    assert all(p.skin_tone == 0 for p in gen.load_village(folder, slot=3).people.values())
    folder = _one_generation(tmp_path / "other")
    raw = skin.read_file(skin.sidecar_path(folder, 3).read_bytes())
    _write(folder, 3, data, raw.entries, 7, save_hash=12345)    # another save, another family's tree
    assert all(p.skin_tone == 0 for p in gen.load_village(folder, slot=3).people.values())


def test_the_sheet_is_the_games_own_unless_a_toned_one_is_there(tmp_path):
    people = _by_name(gen.load_village(_one_generation(tmp_path), slot=3))
    present = {"male_heads00.png": "m", "female_heads00.png": "f", ft.toned_name(10, "male_heads00.png"): "t"}
    assert ft.sheet_name(gen.GAME, people["Paulolo"], present) == ft.toned_name(10, "male_heads00.png")
    assert ft.sheet_name(gen.GAME, people["Paulolo"]) == "male_heads00.png"
    assert ft.sheet_name(gen.GAME, people["Elsa"], present) == "female_heads00.png"     # her toned sheet is not there
    assert ft.sheet_name(gen.GAME, people["Pierur"], present) == "male_heads00.png"     # Default/Base Game
    assert ft.sheet_name(gen.GAME, people["Snap"], present) == "male_heads00.png"       # no tone kept


def _game(root: Path, on: bool = True) -> Path:
    game = root / "game"
    (game / "Images").mkdir(parents=True)
    for name in ("male_heads00.png", "female_heads00.png"):
        shutil.copyfile(GAME_DIR / "Images" / name, game / "Images" / name)
    files = game / ft.SKIN_TONES_FILES
    files.mkdir()
    (files / "vf2skin_b200.dll").write_bytes(b"stand-in")
    (files / "vf2skin.ini").write_bytes(b"[Patches]\r\nSkinTones=%d\r\n" % (1 if on else 0))
    return game / "Images"


@needs_game
def test_the_tree_draws_each_head_toned_as_the_game_tones_its_row(tmp_path):
    import vf2_people_pictures as pp
    import vf2_picture_image as pi
    import vf2_skin_art
    village = gen.load_village(_one_generation(tmp_path), slot=3)
    images = _game(tmp_path)
    present = ft.sheets_present(gen.GAME, images, village)
    assert {n for n in present if n.startswith("vf2skin_")} == \
        {ft.toned_name(t, "female_heads00.png") for t in (1, 3)} | {ft.toned_name(t, "male_heads00.png") for t in (5, 8, 10)}
    toner = vf2_skin_art.Toner(pp.GameArt(images.parent))
    x0 = ft.HEAD_FRAME * ft.HEAD_W
    people = _by_name(village)
    for name in ("Elsa", "Paulolo", "Stephor"):
        p = people[name]
        own = ft.sheet_name(gen.GAME, p)
        sheet = ft.sheet_name(gen.GAME, p, present)
        assert sheet == ft.toned_name(p.skin_tone, own)
        made, source = pi.decode_png(present[sheet].read_bytes()), toner.art.picture(f"Images/{own}")
        face = made.sub(x0, p.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H)
        assert face == toner.toned_row(f"Images/{own}", p.head, p.skin_tone).sub(x0, 0, ft.HEAD_W, ft.HEAD_H)
        untoned = source.sub(x0, p.head * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H)
        assert face != untoned and face.data[3::4] == untoned.data[3::4]
        assert ft.head_boxes(present[sheet]) == ft.head_boxes(present[own])     # placed exactly as before
    made = pi.decode_png(present[ft.toned_name(10, "male_heads00.png")].read_bytes())
    source = toner.art.picture("Images/male_heads00.png")
    for row in range(source.height // ft.HEAD_H):
        if row != people["Paulolo"].head:
            assert made.sub(x0, row * ft.HEAD_H, ft.HEAD_W, ft.HEAD_H) == source.sub(x0, row * ft.HEAD_H, ft.HEAD_W,
                                                                                      ft.HEAD_H)


@needs_game
def test_skin_tones_off_or_a_changed_sheet_draws_every_head_as_before(tmp_path):
    village = gen.load_village(_one_generation(tmp_path / "family"), slot=3)
    images = _game(tmp_path / "off", on=False)
    assert set(ft.sheets_present(gen.GAME, images, village)) == {"male_heads00.png", "female_heads00.png"}
    images = _game(tmp_path / "changed")
    (images / "male_heads00.png").write_bytes((images / "male_heads00.png").read_bytes() + b"\0")
    names = set(ft.sheets_present(gen.GAME, images, village))
    assert not any(n.endswith("_male_heads00.png") for n in names)
    assert ft.toned_name(1, "female_heads00.png") in names


@needs_game
def test_a_family_with_no_tones_draws_the_same_tree_as_before(tmp_path):
    folder, _data = _folder(tmp_path / "family", "one_generation_slot3.ldw.gz", 3)
    images = _game(tmp_path)
    village, edits, lay = ft.build(folder, gen.GAME, 3)
    plain = ft.sheets_present(gen.GAME, images)
    assert ft.sheets_present(gen.GAME, images, village, edits) == plain
    assert ft.to_svg(ft.scene(lay, gen.GAME_TITLE, plain, images), plain).count("<image") == 2
