"""A pickup takes only the item under the drop (part of Fix Vanilla Game Bugs; the owner, 2026-12-07, the Virtual
Villagers 5 patcher's "mushroom pixel fix" for every game).

The stock defect: dropping a family member on a yard collectible claims the first unclaimed one within 30 pixels
(CCollectableItem::GetNearbyCollectable, distance squared below 0x384), and only after the person has bent down does
the pickup's CCollectableItem::Carry remove an item: the nearest yard slot of the same kind to the same feet point,
searched up to 0xF4240 (1,000 pixels). When the item under the drop is gone by then, another one of the same kind up
to 1,000 pixels away is removed instead. The fix (patch_exact_pickups, behind the .vf2bugs byte): Carry's bound is
0x384 while the byte is 1.

Run here under unicorn on the real Carry in the desktop object (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR), stock
and patched, with the byte 0 and 1: which slot it removes (CCollectableItem::Remove) for a pickup whose item is gone
with a twin within 1,000 pixels, and for normal pickups.
"""
from __future__ import annotations

import faulthandler
import os
import shutil
import struct
import sys
from pathlib import Path

import pytest

faulthandler.disable()

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or WORK / "desktop_obj_files")
CARRY = "?Carry@CCollectableItem@@UAE?B_NAAVCVillager@@W4ECarrying@@@Z"
FEET = "?FeetPos@CVillager@@QBE?BUldwPoint@@XZ"
REMOVE = "?Remove@CCollectableItem@@QAEXH@Z"
FLAG = "_gVF2FixVanillaGameBugs"
KIND = 0x55                    # a common collectible (the insects' 0x4F..0x5A)
OTHER_KIND = 0x60


def _require():
    if not (OBJ_DIR / "CollectableItem.obj").is_file():
        pytest.skip("the desktop object files (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR) are not present")
    pytest.importorskip("unicorn")
    sys.path.insert(0, str(ROOT / "tests"))
    import vf2_people_emu
    return vf2_people_emu


@pytest.fixture(scope="module")
def patched(tmp_path_factory):
    _require()
    sys.path.insert(0, str(WORK))
    import patch_mobile_furniture_pack as patcher
    out = tmp_path_factory.mktemp("exact_pickups")
    old = patcher.PATCHED, patcher.SRC_OBJS
    try:
        patcher.PATCHED, patcher.SRC_OBJS = out, OBJ_DIR
        shutil.copy2(OBJ_DIR / "CollectableItem.obj", out / "CollectableItem.obj")
        manifest = {}
        patcher.patch_exact_pickups(manifest)
    finally:
        patcher.PATCHED, patcher.SRC_OBJS = old
    return out, manifest


def _slot(e, items, index, kind, x, y, active=True):
    """Yard slots 0 and 1 at +0x34C, every other (mess) slot at +4 + (index - 2) * 0x1C."""
    at = items + (0x34C + index * 0x1C if index < 2 else 4 + (index - 2) * 0x1C)
    e.write(at, bytes([1 if active else 0]))
    e.w32(at + 4, kind)
    e.w32(at + 0xC, x)
    e.w32(at + 0x10, y)
    e.w32(at + 0x14, 0xFFFFFFFF)


def _carry(obj_dir, flag, feet, slots, kind=KIND):
    """Carry(villager, kind) on CollectableItem with the given slots [(index, kind, x, y, active)] and the villager's
    feet at `feet`. Returns (al, the slots Remove was asked for)."""
    em = _require()
    e = em.Emu(obj_dir, ["CollectableItem"])
    items, villager = e.alloc(0x900), e.alloc(0x100)
    for index, k, x, y, active in slots:
        _slot(e, items, index, k, x, y, active)
    removed = []

    def feet_pos(emu):
        out = emu.arg(0)
        emu.write(out, struct.pack("<ii", *feet))
        return out, 4

    def remove(emu):
        removed.append(emu.arg(0))
        return 0, 4
    e.seam(FEET, feet_pos)
    e.seam(REMOVE, remove)
    if FLAG in e.data_stubs or FLAG in e.globals:
        e.write(e.addr(FLAG), bytes([flag]))
    al = e.call(CARRY, (villager, kind), ecx=items) & 0xFF
    return al, removed


# the item under the drop (slot 0, at the feet) is gone; its twin waits 500 pixels away (500^2 < 0xF4240)
GONE_WITH_TWIN = [(0, KIND, 100, 100, False), (1, KIND, 600, 100, True)]


def test_stock_takes_the_far_twin_when_the_item_under_the_drop_is_gone():
    al, removed = _carry(OBJ_DIR, 0, (100, 100), GONE_WITH_TWIN)
    assert (al, removed) == (1, [1])


def test_fixed_leaves_the_twin_when_the_item_under_the_drop_is_gone(patched):
    obj_dir, _manifest = patched
    al, removed = _carry(obj_dir, 1, (100, 100), GONE_WITH_TWIN)
    assert (al, removed) == (1, [])


def test_byte_zero_is_the_stock_bound(patched):
    obj_dir, _manifest = patched
    assert _carry(obj_dir, 0, (100, 100), GONE_WITH_TWIN) == (1, [1])


@pytest.mark.parametrize("twin_at", [(600, 100), (100, 1099), (129, 100)])
def test_a_twin_within_1000_pixels_survives_a_pick_whose_item_is_gone(patched, twin_at):
    obj_dir, _manifest = patched
    slots = [(0, KIND, 100, 100, False), (1, KIND, *twin_at, True)]
    stock = _carry(OBJ_DIR, 0, (100, 100), slots)
    fixed = _carry(obj_dir, 1, (100, 100), slots)
    far = (twin_at[0] - 100) ** 2 + (twin_at[1] - 100) ** 2 >= 0x384
    assert stock == (1, [1])
    assert fixed == (1, [] if far else [1])


@pytest.mark.parametrize("item_at, twin_at, expected", [
    ((100, 100), (600, 100), 0),      # the item under the feet, a twin far away
    ((110, 115), (600, 100), 0),      # within the 30-pixel claim reach
    ((600, 100), (100, 120), 1),      # the item under the feet is in slot 1
    ((100, 100), (104, 100), 0),      # both near: the nearer, as stock
])
def test_a_normal_pickup_removes_the_same_slot_both_ways(patched, item_at, twin_at, expected):
    obj_dir, _manifest = patched
    slots = [(0, KIND, *item_at, True), (1, KIND, *twin_at, True)]
    assert _carry(OBJ_DIR, 0, (100, 100), slots) == (1, [expected])
    assert _carry(obj_dir, 1, (100, 100), slots) == (1, [expected])


def test_another_kind_and_the_messes_are_never_removed(patched):
    obj_dir, _manifest = patched
    slots = [(0, OTHER_KIND, 100, 100, True), (2, KIND, 100, 100, True), (5, KIND, 101, 100, True)]
    for d, flag in ((OBJ_DIR, 0), (obj_dir, 1)):
        assert _carry(d, flag, (100, 100), slots) == (1, [])


def test_the_manifest_and_the_stub(patched):
    obj_dir, manifest = patched
    sys.path.insert(0, str(WORK))
    import patch_mobile_furniture_pack as patcher
    entry = manifest["ExactPickups"]
    assert entry["offline_patcher_setting"] == "fix_vanilla_game_bugs"
    assert entry["branch"] == "0x8"
    stub = patcher.exact_pickups_stub(0x94)
    assert stub[:5] == b"\xB8" + struct.pack("<I", 0xF4240)
    assert stub[0x0E:0x13] == b"\xB8" + struct.pack("<I", 0x384)
    # the jump back lands on +0x0D, the instruction after the displaced mov
    assert 0x94 + 0x18 + struct.unpack("<i", stub[0x14:0x18])[0] == 0x0D


def test_it_is_one_of_fix_vanilla_game_bugs():
    sys.path.insert(0, str(WORK))
    import patch_mobile_furniture_pack as patcher
    import inspect
    source = inspect.getsource(patcher.patch_fix_vanilla_game_bugs)
    assert "patch_exact_pickups(manifest)" in source and '"ExactPickups"' in source
