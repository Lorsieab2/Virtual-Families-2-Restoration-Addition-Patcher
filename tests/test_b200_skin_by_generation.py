"""The entries the Skin Tones window's By generation adds (vf2_skin_tones.new_slot_entry, new_tree_entry, edited's
``created``) are found by the REAL Skin Tones DLL (vf2skin_b200.dll, emulated on the B209 core executable: see
tests/b200_skin_world.py), exactly as the people the DLL makes itself:

* someone living at home whom the file keeps no tone for: SlotPerson finds the new entry by villager slot, sex and
  stored name, so the load gives them the chosen tone (and birth tone) instead of a random one (Newcomer);
* someone dead or gone with no tone kept: TreePerson finds the new entry by Family Tree place, sex and stored name, so
  their Family Tree portrait is drawn in the chosen tone (with no entry it is drawn untoned);
* both are kept as they are through the DLL's own save (Tidy), and nobody gets a second entry.

Needs what tests/test_b200_skin_tones.py needs (VF2_B209_CORE_EXE, VF2_VANILLA_GAME_DIR, VF2_VCVARS32); skipped
without them. Everything runs in memory: no real save, game or file is touched.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_b200_skin_tones as T  # noqa: E402
import vf2_skin_tones as sk  # noqa: E402
from test_b200_skin_tones import built, check_recolour, swapped, world  # noqa: E402,F401

ADAM = sk.Entry(0, 0, b"Adam".ljust(26, b"\0"), 3, 3, 5, 6, (1, 0), (0, 0), 1)
EVE = sk.Entry(1, 1, b"Eve".ljust(26, b"\0"), 4, 4, 7, 8, (1, 0), (1, 0), 2)


def family_world(built, *, add: bool, lee_tone=7, kim_tone=9):
    """Adam (slot 0) and Eve (slot 1), generation 1, with a tones file the game wrote for them; their son Lee lives
    at home (slot 3, tree place 1.3) and their daughter Kim died (tree place 1.2, slot -1): the file keeps no tone for
    either. With ``add`` the file is the one By generation writes for Lee and Kim. Loaded."""
    import b200_skin_world as W
    w = world(built)
    w.set_generations(1)
    w.set_villager(0, "Adam", 0, head=5, body=6)
    w.set_villager(1, "Eve", 1, head=7, body=8)
    w.set_villager(3, "Lee", 0, head=13, body=14)
    w.set_peep(1, 0, "Adam", 0, 5, 6, slot=0)
    w.set_peep(1, 1, "Eve", 1, 7, 8, slot=1)
    w.set_peep(1, 2, "Kim", 1, 9, 10, slot=-1)
    w.set_peep(1, 3, "Lee", 0, 13, 14, slot=3)
    w.fs.write(W.SAVE_DIR + "\\Virtual Families 21.ldw", w.save_bytes)
    tones = sk.ToneFile(sk.fnv1a64(w.save_bytes), len(w.save_bytes), 1, 0, 0, (ADAM, EVE))
    if add:
        family = sk.Family(Path("."), 1)
        lee = sk.Member(3, 0, "Lee", 30, 13, 14, None)
        kim = sk.Member(-1, 1, "Kim", -1, 9, 10, None)
        kim_entry = sk.new_tree_entry([sk.TreePlace(1, 2, b"Kim", 1, 9, 10, -1)])
        tones, changes = sk.edited(tones, family, {}, None, [
            (sk.new_slot_entry(3, 0, b"Lee", 13, 14), lee, lee_tone), (kim_entry, kim, kim_tone)])
        assert len(changes) == 2
    w.fs.mkdirs(W.TONES_DIR)
    w.fs.write(w.tones_path(1), sk.make_file(tones))
    assert w.load(1) == 1 and w.status()["lastLoad"] == 1, "the file describes this save: the DLL uses it"
    return w


def test_a_living_person_given_a_tone_keeps_it_instead_of_a_random_one(built):
    for tone in (7, 15, 2):
        w = family_world(built, add=True, lee_tone=tone)
        assert w.tone_of(3) == tone | (tone << 8), "SlotPerson found the new entry: the tone and the birth tone"
        assert w.tone_of(0) == 3 | (3 << 8) and w.tone_of(1) == 4 | (4 << 8)


def test_a_dead_person_given_a_tone_is_drawn_in_it_in_the_family_tree(built):
    plain = family_world(built, add=False)
    assert not swapped(plain.tree(1, 2), plain), "no entry: Kim's portrait is the game's own"
    for tone in (9, 1):
        w = family_world(built, add=True, kim_tone=tone)
        blits = swapped(w.tree(1, 2), w)
        assert len(blits) >= 2, "TreePerson found the new entry: Kim's head and body are toned"
        head = next(b for b in blits if w.made[b["surface"]][1] == 56)
        # the row of the heads sheet the game's own DrawChild asked for: the one whose every alpha the kept row has
        made = T.made_rgba(w, head["surface"])
        rows = [row for row in range(64) if T.sheet_row("female_heads00.png", row, 56)[0].shape == made.shape
                and (T.sheet_row("female_heads00.png", row, 56)[0][..., 3] == made[..., 3]).all()]
        assert rows, "the head is a row of the young women's heads"
        check_recolour(w, head, "female_heads00.png", rows[0], 56, tone)     # every skin pixel in exactly that tone


def test_the_dlls_own_save_keeps_the_new_entries_and_adds_none(built):
    import vf2_skin_tones as V
    w = family_world(built, add=True)
    assert w.save() == 1
    kept = V.read_file(w.fs.read(w.tones_path(1)))
    assert kept is not None
    by_name = {e.stored_name: e for e in kept.entries}
    assert sorted(by_name) == [b"Adam", b"Eve", b"Kim", b"Lee"] and len(kept.entries) == 4, "nobody twice"
    assert (by_name[b"Lee"].slot, by_name[b"Lee"].tone, by_name[b"Lee"].birth) == (3, 7, 7)
    assert (by_name[b"Kim"].slot, by_name[b"Kim"].tone) == (-1, 9)
    assert (by_name[b"Kim"].gen[0], by_name[b"Kim"].place[0]) == (1, 2)
    assert (by_name[b"Lee"].gen[0], by_name[b"Lee"].place[0]) == (1, 3), "the DLL added Lee's tree place itself"
