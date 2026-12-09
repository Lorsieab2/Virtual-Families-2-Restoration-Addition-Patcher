"""Every place the game draws a person shows that person's set skin tone (vf2skin_b200.dll, emulated on the REAL B209
core executable and the REAL compiled DLL: tests/b200_skin_world.py).

The owner, 2026-12-09: "make sure these have skin tones on them: babies / villagers in events / marriage proposals",
"parents in details screen for children"; 2026-12-08: "babies born with the default tone should have the default tone
as babies. everyone gets whatever skin tone they're set to".

Each site is drawn twice through the game's own code: an Ebony person (tone 10) must be drawn from the DLL's toned
copy, recoloured exactly as vf2_skin_art does (check_recolour), and a Default/Base Game person (15) must be drawn from
the game's own sheet, untouched. Every person draw of the executable is one of these (every caller of the people
sheets traced in the game's own objects: DrawVillager and DrawCarriedItems, DrawDetailVillager -- the Details screen,
the Adoption certificate, the marriage proposal --, DrawEventVillager -- the event pop-up and the main screen's
portrait --, the Family Tree's DrawParent / DrawChild, and the Holiday outfits' helpers). The game's
CVillager::DrawDetailVillagerParents (the parents' small figures) is never called and is not linked into the
executable, so no Details screen draws a child's parents.

With VF2_TONE_SITES_RENDERS set to a folder, each site's blits are also written there as pictures (each blit's cell
over white, as the game composes it, and the head at 6x) for checking by eye.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from test_b200_skin_tones import (S, _held, built, check_recolour, core_exe, family, images, made_rgba,  # noqa: F401
                                  swapped, world)

EBONY, DEFAULT = 10, 15
RENDERS = os.environ.get("VF2_TONE_SITES_RENDERS")


def _render(w, name, blits):
    """Each blit's cell over white, side by side, and the first head-sized cell again at 6x."""
    if not RENDERS:
        return
    np = pytest.importorskip("numpy")
    from PIL import Image
    pieces = []
    for b in blits:
        left, top, right, bottom = b["rect"]
        if right <= left or bottom <= top:
            continue
        a = made_rgba(w, b["surface"])[top:bottom, left:right].astype(float)
        alpha = a[..., 3:4] / 255.0
        pieces.append((a[..., :3] * alpha + 255.0 * (1 - alpha)).round().astype(np.uint8))
    if not pieces:
        return
    height = max(p.shape[0] for p in pieces)
    strip = np.full((height, sum(p.shape[1] + 4 for p in pieces), 3), 255, np.uint8)
    x = 0
    for p in pieces:
        strip[:p.shape[0], x:x + p.shape[1]] = p
        x += p.shape[1] + 4
    out = Path(RENDERS)
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(strip).save(out / f"{name}.png")
    face = min(pieces, key=lambda p: p.shape[0] * p.shape[1])
    Image.fromarray(face).resize((face.shape[1] * 6, face.shape[0] * 6), Image.NEAREST).save(out / f"{name}-6x.png")


def _stock(w, blits):
    return [b for b in blits if b["surface"] not in w.made]


def _both(w, slot, draw, name):
    """`draw(slot)` with the person Ebony, then Default: (Ebony's toned blits, Default's blits)."""
    assert w.tone_give(slot, EBONY, EBONY) == 1
    toned = draw(slot)
    _render(w, f"{name}-ebony", toned)
    assert w.tone_give(slot, DEFAULT, DEFAULT) == 1
    plain = draw(slot)
    _render(w, f"{name}-default", plain)
    assert plain and not swapped(plain, w), f"{name}: a Default/Base Game person is drawn from the game's own sheet"
    return swapped(toned, w), plain


def _head(w, blits, size):
    return next(b for b in blits if w.made[b["surface"]] == size)


# ---------------------------------------------------------------------- the house
@pytest.mark.parametrize("age,label", [(600, "adult"), (1100, "older"), (40, "toddler"), (200, "child")])
def test_the_house_draws_everyone_in_their_tone(built, age, label):
    w = family(world(built))
    w.set_villager(3, "Kid", 1, head=12, body=14, age=age)
    toned, _plain = _both(w, 3, lambda s: w.house(s, body_grid=0x241, cell=3), f"house-{label}")
    check_recolour(w, _head(w, toned, (672, 56)), "female_heads10.png" if age >= 900 else "female_heads00.png", 12, 56,
                   EBONY)
    check_recolour(w, next(b for b in toned if w.made[b["surface"]][0] == 2912), "female_bodies00.png", 14, 91, EBONY)


# ---------------------------------------------------------------------- babies held, twins and triplets
@pytest.mark.parametrize("babies", [(EBONY,), (DEFAULT,), (EBONY, DEFAULT), (DEFAULT, EBONY, 3)],
                         ids=lambda b: "-".join(map(str, b)))
def test_held_babies_each_in_their_own_tone(built, babies):
    """Each bundle (carrying.png cell 3) is its own baby's tone; a Default/Base Game baby is the game's own, whatever
    the mother's (here Ebony) or a twin's tone."""
    w, bundles = _held(built, babies, mother=EBONY)
    assert len(bundles) == len(babies)
    _render(w, "held-babies-" + "-".join(map(str, babies)), [b for _m, b in bundles])
    for (made, b), tone in zip(bundles, babies):
        assert made == (tone != DEFAULT)
        if made:
            check_recolour(w, b, "carrying.png", 0, 56, tone)


# ---------------------------------------------------------------------- a child's Details screen and portraits
def test_a_childs_details_screen_and_its_parents(built):
    """A child's Details screen (big head, big body) in the child's tone; the parents are drawn in theirs wherever the
    game shows them (the Family Tree and their own Details screen): an Ebony father, a Default mother."""
    w = family(world(built))
    w.set_villager(3, "Kid", 0, head=12, body=14, age=200)
    w.set_peep(1, 2, "Kid", 0, 12, 14, slot=3)
    toned, _plain = _both(w, 3, w.detail, "details-child")
    check_recolour(w, _head(w, toned, (594, 94)), "bigheads00.png", 12, 94, EBONY)
    check_recolour(w, _head(w, toned, (328, 164)), "highrez_bodies_final2.png", 14, 164, EBONY)
    assert w.tone_give(0, EBONY, EBONY) == 1 and w.tone_give(1, DEFAULT, DEFAULT) == 1
    father, mother = w.detail(0), w.detail(1)
    _render(w, "details-parent-father-ebony", father)
    _render(w, "details-parent-mother-default", mother)
    assert len(swapped(father, w)) == 2 and not swapped(mother, w)
    father, mother, child = w.tree(1, 0), w.tree(1, 1), w.tree(1, 2)
    _render(w, "tree-father-ebony", father)
    _render(w, "tree-mother-default", mother)
    assert swapped(father, w) and not swapped(mother, w)
    assert not swapped(child, w), "the child is Default/Base Game now (the last tone _both gave)"


def test_the_family_tree_parent_and_child_places(built):
    w = family(world(built))
    w.set_villager(3, "Kid", 1, head=12, body=14, age=200)
    w.set_peep(1, 2, "Kid", 1, 12, 14, slot=3)
    _both(w, 3, lambda s: w.tree(1, 2), "tree-child")
    _both(w, 0, lambda s: w.tree(1, 0), "tree-parent")


# ---------------------------------------------------------------------- events
def test_the_event_pop_up_and_main_screen_portrait(built):
    w = family(world(built))
    toned, _plain = _both(w, 1, w.event, "event-portrait")
    assert len(toned) >= 2


def _spawned_with(w, via, slot, tone, sex):
    """The game's own caller makes a random new person until one rolls `tone` (every roll rolls again)."""
    for k in range(400):
        assert w.spawn(slot, f"New{k}", sex, head=9, body=11, via=via) == slot
        if w.tone_of(slot) & 0xFF == tone:
            return k
    pytest.fail(f"no {tone} in 400 rolls")


@pytest.mark.parametrize("route,label", [(0, "adoption-candidate"), (1, "proposal-suitor"), (2, "event-visitor-1"),
                                         (3, "event-visitor-2"), (4, "adoption-services")])
def test_random_people_are_drawn_in_the_tone_they_rolled(built, route, label):
    """The Adoption certificate's candidate, the marriage proposal's suitor and the event visitors (The Little Visitor)
    are random people: each roll rolls a tone, and the portrait the game shows of them (inactive, before they join)
    and the house after they join are that tone -- Default/Base Game too."""
    w = family(world(built))
    via = w.spawn_callers()[route]
    _spawned_with(w, via, 5, EBONY, 1)
    toned = w.detail(5)
    _render(w, f"{label}-ebony", toned)
    check_recolour(w, _head(w, swapped(toned, w), (594, 94)), "bigheads00.png", 9, 94, EBONY)
    w.activate(5)
    assert w.tone_of(5) & 0xFF == EBONY and swapped(w.house(5, body_grid=0x241), w)
    w.deactivate(5)
    _spawned_with(w, via, 6, DEFAULT, 0)
    plain = w.detail(6)
    _render(w, f"{label}-default", plain)
    assert plain and not swapped(plain, w)


# ---------------------------------------------------------------------- Change Appearance's preview
@pytest.mark.parametrize("sheet,width,height", [("bigheads00.png", 297, 94), ("highrez_bodies_final2.png", 164, 164)])
def test_change_appearance_preview_sheets(built, sheet, width, height):
    np = pytest.importorskip("numpy")
    from PIL import Image
    w = family(world(built))
    a = np.array(Image.open(images() / sheet).convert("RGBA"))[7 * height:8 * height, :width]
    px = a[..., [2, 1, 0, 3]].tobytes()
    ok, out = w.tone_picture(sheet, 0, 7 * height, width, height, px, EBONY)
    assert ok == 1 and out != px
    ok, out = w.tone_picture(sheet, 0, 7 * height, width, height, px, DEFAULT)
    assert ok == 0 and out == px


@pytest.mark.parametrize("female", [0, 1])
@pytest.mark.parametrize("body", [50, 53])
def test_change_appearance_preview_holiday_outfit_is_toned(built, female, body):
    """The Holiday outfit's Details picture in Change Appearance's preview is the person's tone (it was the game's own
    skin for everyone): the same mask the game's own Details screen uses for it; Default stays the picture as it is."""
    np = pytest.importorskip("numpy")
    from PIL import Image
    w = family(world(built))
    rel = f"VillagerDetailBodies\\{'Female' if female else 'Male'}\\Body_{body}\\Frame00.png"
    path = core_exe().parent / "Images" / rel.replace("\\", "/")
    if not path.is_file():
        pytest.skip("the B209 build has no Holiday pictures")
    a = np.array(Image.open(path).convert("RGBA"))
    px = a[..., [2, 1, 0, 3]].tobytes()
    ok, out = w.tone_picture(rel, 0, 0, a.shape[1], a.shape[0], px, EBONY)
    assert ok == 1
    got = np.frombuffer(out, np.uint8).reshape(a.shape)[..., [2, 1, 0, 3]]
    assert (got[..., 3] == a[..., 3]).all()
    mask = np.array(Image.open(Path(__file__).resolve().parents[1] / "patcher_assets" / "skin_masks" / "Holiday"
                               / f"{'Female' if female else 'Male'}_Body_{body}_portrait.png").convert("L")) > 0
    moved = np.abs(got[..., :3].astype(int) - a[..., :3]).sum(-1)
    assert not moved[~mask].any(), "only the skin changes"
    skin = mask & (a[..., 3] > 0)
    assert (moved[skin] > 20).mean() > 0.5, "the skin is visibly toned"
    if RENDERS:
        alpha = got[..., 3:4] / 255.0
        over = (got[..., :3] * alpha + 255 * (1 - alpha)).round().astype(np.uint8)
        Image.fromarray(over).save(Path(RENDERS) / f"change-appearance-holiday{body}-{'f' if female else 'm'}-ebony.png")
    ok, out = w.tone_picture(rel, 0, 0, a.shape[1], a.shape[0], px, DEFAULT)
    assert ok == 0 and out == px
    ok, _out = w.tone_picture(rel, 0, 0, a.shape[1] - 1, a.shape[0], px, EBONY)
    assert ok == 0, "only the whole picture"


def test_the_change_appearance_chooser_tones_the_holiday_body():
    """vf2upgrades_b200.dll asks Skin Tones for the Holiday outfit's Details picture too (Toned with its name)."""
    src = (Path(__file__).resolve().parents[1] / "runtime" / "native" / "b200upgrades" / "b200upgrades.cpp").read_text()
    draw = src[src.index("static void DrawChoice("):]
    draw = draw[:draw.index("\n}\n")]
    holiday = draw[draw.index("if (HolidayBody(body))"):draw.index("// highrez_bodies_final2.png")]
    assert "Toned(c.tonedBody, c.holiday, HolidayDetailName(sex, body)" in holiday
    for sex in ("Male", "Female"):
        for body in range(50, 54):
            assert f'L"VillagerDetailBodies\\\\{sex}\\\\Body_{body}\\\\Frame00.png"' in src
