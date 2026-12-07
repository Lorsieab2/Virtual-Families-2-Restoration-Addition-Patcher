"""All Children Collect Together (the owner, 2026-12-07): dropping a child on a yard collectible gives every other
child the player could drag one copy of it at once, counted as the game counts a pickup, and sends each of them over
to bend down for it (cosmetic); the dropped child's own pickup is the game's own.

* the hook, on the game's own object (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR) under unicorn:
  CCollectable::ProcessNearbyCollectables, stock and patched, for a yard collectible, a fossil with and without the
  Rock Hound Certificate, a mess and a carried thing: only the PickCollectable call (behavior 0x174) reaches the
  helper, with the same arguments, and the function's answer and stack are the game's;
* with Visual Studio (VF2_VCVARS32): the helper's own C++ (cut from the generator) is compiled against stand-ins of
  the game and run: each eligible child gets exactly one copy through CCollectable::Drop, nobody gets two, a second
  drop on the same item hands out none, the game's own call is made first and unchanged, and the Family History gets
  one record per drop.
"""
from __future__ import annotations

import faulthandler
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

faulthandler.disable()

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
sys.path.insert(0, str(WORK))
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or WORK / "desktop_obj_files")
VCVARS = os.environ.get("VF2_VCVARS32")
SETTING = "all_children_collect_together"
PROCESS = "?ProcessNearbyCollectables@CCollectable@@QBE?B_NAAVCVillager@@@Z"
NEW_BEHAVIOR = "?NewBehavior@CVillager@@QAEXW4EBehavior@@ABUSBehaviorData@@@Z"
HELPER = "@VF2CollectTogetherNewBehavior@16"


def gen_text() -> str:
    return (WORK / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")


def block() -> str:
    gen = gen_text()
    start = gen.index("// All Children Collect Together (see COLLECT_TOGETHER_* in the generator;")
    end = gen.index("\n}\n", gen.index('extern "C" void __fastcall VF2CollectTogetherNewBehavior(', start)) + 3
    return gen[start:end]


# ===================================================================== always
def test_the_constants_and_the_manifest_entry():
    import patch_mobile_furniture_pack as G
    assert G.COLLECT_TOGETHER_SETTING == SETTING
    assert G.COLLECT_TOGETHER_FLAG_SECTION == ".vf2coll" and G.COLLECT_TOGETHER_FLAG_SYMBOL == "_gVF2CollectTogether"
    assert G.COLLECT_TOGETHER_HELPER == HELPER and G.COLLECT_TOGETHER_CALL == 0x171
    text = block()
    assert '#pragma section(".vf2coll", read, write)' in text
    assert "volatile unsigned char gVF2CollectTogether = 0;" in text
    assert 'extern "C" void __fastcall VF2CollectTogetherNewBehavior(void *villager, void *, int behavior, ' in text
    assert "patch_collect_together(manifest)" in gen_text()


def test_the_copies_are_the_games_own_drop_and_nothing_is_carried():
    text = block()
    assert "/alternatename:_VF2CollectTogetherDropSymbol=?Drop@CCollectable@@QBEXAAVCVillager@@W4ECarrying@@@Z" in text
    # never the CCollectableItem one directly, never a carry (a carry removes a yard item)
    assert "?Drop@CCollectableItem" not in text and "PlanToCarry" not in text.replace("no PlanToCarry", "")
    assert "?Carry@" not in text


def test_the_setting_row():
    import export_offline_patch_bundle as X
    row = next(r for r in X.SETTINGS if r["id"] == SETTING)
    assert row["label"] == "All Children Collect Together"
    assert row["default"] is False and row["category"] == "optional"
    assert "**Needs Patch game executable (always on).**" in row["description"]
    assert "Owner's Defaults ticks it" in row["description"]
    assert "(TEST)" not in row["description"]
    assert X.RUNTIME_FLAG_SECTION_BY_SETTING[SETTING] == ".vf2coll"
    assert SETTING in X.SOURCE_BACKED_OPTIONAL_SETTINGS
    assert SETTING not in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert X.collect_together_post_asset_patches([], output_exe_name="x.exe", build_manifest_data={}) == []
    with pytest.raises(ValueError):
        X.collect_together_post_asset_patches([], output_exe_name="x.exe",
                                              build_manifest_data={"AllChildrenCollectTogether": {}})


def test_owners_defaults_tick_it():
    sys.path.insert(0, str(ROOT / "src"))
    import offline_vf2_patcher_gui as gui
    assert SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS


def test_the_game_mechanics_page_shows_it_both_ways():
    sys.path.insert(0, str(ROOT / "src"))
    import vf2_game_mechanics as gm
    texts = [f.text for f in gm.facts()]
    assert gm.OPTION_COLLECT_TOGETHER in gm.OPTION_NAMES
    assert any(f'"{gm.OPTION_COLLECT_TOGETHER}", off' in t for t in texts)
    assert any(f'"{gm.OPTION_COLLECT_TOGETHER}", on' in t for t in texts)


# ===================================================================== the hook in the game's object
@pytest.fixture(scope="module")
def patched_obj(tmp_path_factory):
    if not (OBJ_DIR / "Collectable.obj").is_file():
        pytest.skip("the desktop object files (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR) are not present")
    pytest.importorskip("unicorn")
    import patch_mobile_furniture_pack as patcher
    out = tmp_path_factory.mktemp("collect_together")
    old = patcher.PATCHED, patcher.SRC_OBJS
    try:
        patcher.PATCHED, patcher.SRC_OBJS = out, OBJ_DIR
        shutil.copy2(OBJ_DIR / "Collectable.obj", out / "Collectable.obj")
        manifest = {}
        patcher.patch_collect_together(manifest)
    finally:
        patcher.PATCHED, patcher.SRC_OBJS = old
    return out, manifest


def _process(obj_dir, kind, upgrade=False):
    """ProcessNearbyCollectables(villager) with one observer that answers `kind`. Returns (al, every call)."""
    sys.path.insert(0, str(ROOT / "tests"))
    import vf2_people_emu as em
    e = em.Emu(obj_dir, ["Collectable"])
    this, villager, observer, vtable = e.alloc(0xFE * 0x10 + 0x10), e.alloc(0x100), e.alloc(0x10), e.alloc(0x10)
    calls = []

    def nearby(emu):
        calls.append(("nearby", emu.ecx, emu.arg(0)))
        return kind, 12
    e.seam("fake_nearby", nearby)
    e.w32(vtable + 8, e.thunk_of["fake_nearby"])
    e.w32(observer, vtable)
    slot = 0x55                                   # any table entry: the observer is asked for every kind it holds
    e.w32(this + slot * 0x10, observer)
    e.w32(this + slot * 0x10 + 0xC, 1)

    def record(name, pop, value=0, data=False):
        def fn(emu):
            entry = (name, emu.ecx, emu.arg(0))
            if data:
                entry += (emu.r32(emu.arg(1)),)    # the SBehaviorData's first dword: the kind
            calls.append(entry)
            return value, pop
        return fn

    def feet(emu):
        emu.write(emu.arg(0), struct.pack("<ii", 300, 400))
        return emu.arg(0), 4
    e.seam("?FeetPos@CVillager@@QBE?BUldwPoint@@XZ", feet)
    e.seam("?ForgetPlans@CVillagerPlans@@QAEXAAVCVillager@@_N@Z", record("forget", 8))
    e.seam(NEW_BEHAVIOR, record("new", 8, data=True))
    e.seam(HELPER, record("helper", 8, data=True))
    e.seam("?HaveUpgrade@CInventoryManager@@QAE_NW4EInventoryItem@@@Z", record("upgrade", 4, int(upgrade)))
    e.seam("?PlanToCarry@CVillagerPlans@@QAEXW4ECarrying@@@Z", record("carry", 4))
    e.seam("?StartNewBehavior@CVillagerPlans@@QAEXAAVCVillager@@@Z", record("start", 4))
    e.seam("?Say@CDealerSay@@QAEXPBD@Z", record("say", 4))
    al = e.call(PROCESS, (villager,), ecx=this) & 0xFF
    return al, [c for c in calls if c[0] != "nearby"], villager


@pytest.mark.parametrize("kind, upgrade, stock_call", [
    (0x55, False, ("new", 0x174, 0x55)),       # an insect
    (0x5E, False, ("new", 0x174, 0x5E)),       # nuts and twigs
    (0x92, False, ("new", 0x174, 0x92)),       # a bottle cap
    (0x68, True, ("new", 0x174, 0x68)),        # a Raptor fossil with the Rock Hound Certificate
    (0x9F, False, ("new", 0x174, 0x9F)),       # a Holiday Ornament
])
def test_only_the_pickup_call_reaches_the_helper(patched_obj, kind, upgrade, stock_call):
    obj_dir, _manifest = patched_obj
    al, calls, villager = _process(OBJ_DIR, kind, upgrade)
    assert al == 1 and [(c[0], c[2], c[3]) for c in calls if c[0] == "new"] == [stock_call]
    al2, calls2, villager2 = _process(obj_dir, kind, upgrade)
    assert al2 == 1
    assert [c for c in calls2 if c[0] == "new"] == []
    helper = [c for c in calls2 if c[0] == "helper"]
    assert [(c[1] - villager2, c[2], c[3]) for c in helper] == [(0, 0x174, kind)]
    # the rest is the game's: the same calls in the same order
    assert [c[0] for c in calls2] == [("helper" if c[0] == "new" else c[0]) for c in calls]


@pytest.mark.parametrize("kind, upgrade", [
    (0x68, False),   # a fossil without the Rock Hound Certificate: "Special training is needed" (behavior 0x171)
    (0x87, False),
    (0x75, False),   # a sock (a mess): behavior 0x2D
    (0x7E, False),   # a weed: 0x2F
    (0x10, False),   # a thing carried (below 0x4F): PlanToCarry
])
def test_messes_carried_things_and_untrained_fossils_never_reach_it(patched_obj, kind, upgrade):
    obj_dir, _manifest = patched_obj
    stock = _process(OBJ_DIR, kind, upgrade)
    fixed = _process(obj_dir, kind, upgrade)
    assert stock[0] == fixed[0] == 1
    assert [c[0] for c in fixed[1]] == [c[0] for c in stock[1]]
    assert "helper" not in [c[0] for c in fixed[1]]


def test_the_manifest(patched_obj):
    _obj_dir, manifest = patched_obj
    entry = manifest["AllChildrenCollectTogether"]
    assert entry["offline_patcher_setting"] == SETTING and entry["default"] is False
    assert entry["runtime_flag"]["source_section"] == ".vf2coll"
    assert entry["runtime_flag"]["symbol"] == "_gVF2CollectTogether"
    assert entry["call"] == "0x171"


# ===================================================================== the helper, compiled and run
HARNESS = r'''
#include <stdio.h>
#include <string.h>
enum ECarrying { eCarryingDummy = 0 };
enum StringId { eStringDummy = 0 };
struct ldwPoint { int x; int y; };
class CVillager { public: unsigned char raw[0x1CC0C]; };
class CVillagerState {
public:
    bool IsSick() { return reinterpret_cast<unsigned char *>(this)[0x5C] != 0; }
};
static const int kVF2ResidentSlotCount = 30;
static CVillagerState *VF2ResidentState(CVillager &resident) {
    return reinterpret_cast<CVillagerState *>(reinterpret_cast<unsigned char *>(&resident) + 0x6AF4);
}
static CVillager gPeople[30];
class CVillagerManager {
public:
    bool VillagerExists(int id, bool) {
        return id >= 0 && id < 30 && gPeople[id].raw[0x1BB84] && !gPeople[id].raw[0x1BB88];
    }
    CVillager &GetVillager(int id) { return gPeople[id]; }
};
static CVillagerManager VillagerManager;
class CCollectableItem {
public:
    unsigned char raw[0x8B0];
    int const Count(ECarrying item) const { return *(const int *)(raw + 0x4A4 + (int)item * 4); }
    bool const IsUncommonCollectable(ECarrying item) const { int k = ((int)item - 0x4F) % 12; return k >= 4 && k < 8; }
    bool const IsRareCollectable(ECarrying item) const { int k = ((int)item - 0x4F) % 12; return k >= 8; }
};
static CCollectableItem CollectableItem;
struct CMoney { double balance; };
static CMoney Money;
static const char *gStrings[0x800];
class theStringManager {
public:
    static theStringManager *__cdecl Get() { static theStringManager m; return &m; }
    char *GetString(StringId id) { return (char *)gStrings[(int)id]; }
};
// what the game's calls did, in order
static char gLog[8192];
static void Note(const char *what, int who, int a, int b) {
    char t[64];
    sprintf(t, "%s:%d:%d:%d;", what, who, a, b);
    strcat(gLog, t);
}
static int Who(void *villager) {
    for (int i = 0; i < 30; ++i) if ((void *)&gPeople[i] == villager) return i;
    return -1;
}
extern "C" unsigned char VF2CollectTogetherCollectable[16];
unsigned char VF2CollectTogetherCollectable[16];
static int gDrops[30];
static void __fastcall NewBehaviorImpl(void *v, void *, int behavior, const int *data) { Note("new", Who(v), behavior, data[0]); }
static void __fastcall ForgetImpl(void *plans, void *, void *v, bool keep) {
    Note("forget", Who(v), plans == v, keep);
    memset((char *)v + 0x1BBA8, 0, 0x27);           // ForgetPlans blanks the words above the person
}
static void __fastcall GoImpl(void *plans, void *, ldwPoint p, int speed, int priority) {
    Note("go", Who(plans), p.x * 10000 + p.y, speed * 10 + priority);
}
static void __fastcall BendImpl(void *plans, void *, int count, int priority) { Note("bend", Who(plans), count, priority); }
static void __fastcall SoundImpl(void *plans, void *, int sound, float volume, int type) {
    Note("sound", Who(plans), sound, (int)(volume * 10) * 10 + type);
}
// CCollectable::Drop for a yard collectible: CCollectableItem::Drop's Collection branch
static void __fastcall DropImpl(void *collectable, void *, void *v, int kind) {
    if (collectable != VF2CollectTogetherCollectable) { Note("BADTHIS", Who(v), 0, 0); return; }
    int *count = (int *)(CollectableItem.raw + 0x4A4 + kind * 4);
    if (*count > 0) {
        Money.balance += CollectableItem.IsRareCollectable((ECarrying)kind) ? 50
                       : CollectableItem.IsUncommonCollectable((ECarrying)kind) ? 15 : 5;
        ++*count;
    } else {
        *count = 1;
    }
    ++gDrops[Who(v)];
    Note("drop", Who(v), kind, *count);
}
#define VF2CollectTogetherNewBehaviorSymbol NewBehaviorImpl
#define VF2CollectTogetherForgetPlansSymbol ForgetImpl
#define VF2CollectTogetherPlanToGoSymbol GoImpl
#define VF2CollectTogetherPlanToBendSymbol BendImpl
#define VF2CollectTogetherPlanToPlaySoundSymbol SoundImpl
#define VF2CollectTogetherDropSymbol DropImpl
static int gRecords, gRecSlot, gRecKind, gRecRarity, gRecMoney;
static unsigned gRecWho, gRecFirsts;
static void __cdecl Collected(int slot, int kind, int rarity, unsigned who, unsigned firsts, int money) {
    ++gRecords; gRecSlot = slot; gRecKind = kind; gRecRarity = rarity; gRecWho = who; gRecFirsts = firsts;
    gRecMoney = money;
}
static void *VF2HistoryExport(const char *name) {
    return strcmp(name, "B200History_CollectTogether") == 0 ? (void *)Collected : 0;
}
'''

MAIN = r'''
static void person(int slot, int age, int health) {
    unsigned char *v = gPeople[slot].raw;
    memset(v, 0, sizeof gPeople[slot].raw);
    v[0x1BB84] = 1;
    *(int *)(v + 0x6A54) = age;
    *(int *)(v + 0x6B00) = health;
    *(int *)(v + 0x1BB48) = 100 + slot;            // the person's id
}
static void item(int yard, int kind, int x, int y, int expiry, int claimer) {
    unsigned char *r = CollectableItem.raw + 0x34C + yard * 0x1C;
    r[0] = 1;
    *(int *)(r + 4) = kind; *(int *)(r + 8) = expiry; *(int *)(r + 0xC) = x; *(int *)(r + 0x10) = y;
    *(int *)(r + 0x14) = claimer;
}
static void drop(int slot, int kind) {
    int data[4] = { kind, 0, 0, 0 };
    VF2CollectTogetherNewBehavior(&gPeople[slot], 0, 0x174, data);
}
static void fresh() {
    gLog[0] = 0; gRecords = 0; gRecWho = gRecFirsts = 0; gRecSlot = gRecKind = gRecRarity = gRecMoney = -1;
    memset(gDrops, 0, sizeof gDrops);
}
static int drops() { int n = 0; for (int i = 0; i < 30; ++i) n += gDrops[i]; return n; }
static const char *label(int slot) { return (const char *)gPeople[slot].raw + 0x1BBA8; }
int main() {
    int failures = 0;
#define CHECK(x) do { if (!(x)) { printf("FAIL %s\n", #x); ++failures; } else printf("ok %s\n", #x); } while (0)
    gStrings[0x798] = "Found something!"; gStrings[0x799] = "Found something uncommon!";
    gStrings[0x79A] = "Found something rare!"; gStrings[0x79B] = "Another one to sell!";
    memset(gPeople, 0, sizeof gPeople);
    person(0, 100, 80);                          // the child the player drops
    person(1, 200, 80);                          // a child: gets one
    person(2, 400, 80);                          // an adult: never
    person(3, 150, 80); gPeople[3].raw[0x1BB88] = 1;    // a child away from home
    person(4, 150, 0);                           // a child with no health left
    person(5, 150, 80); gPeople[5].raw[0x1BB86] = 1;    // a child already in the hand
    person(6, 150, 80); *(int *)(gPeople[6].raw + 0x1BB50) = 1;   // a child the game holds (not clickable)
    person(7, 0x117, 80);                        // the oldest child: gets one
    person(8, 10, 80);                           // a baby: gets one (no age test to drag or pick up)
    person(9, 0x118, 80);                        // 14: an adult
    person(10, 150, 20);                         // a weak child: gets one, walks slowly
    gPeople[11].raw[0x1BB84] = 0;                // an empty slot
    // the byte 0: only the game's own call
    fresh();
    item(0, 0x50, 300, 400, 1000, 100);
    drop(0, 0x50);
    CHECK(strcmp(gLog, "new:0:372:80;") == 0 && drops() == 0 && gRecords == 0);
    // the byte 1: the game's own call first, then one copy for each eligible child, nobody twice
    gVF2CollectTogether = 1;
    fresh();
    drop(0, 0x50);
    CHECK(strncmp(gLog, "new:0:372:80;", 13) == 0);
    CHECK(gDrops[1] == 1 && gDrops[7] == 1 && gDrops[8] == 1 && gDrops[10] == 1 && drops() == 4);
    CHECK(gDrops[0] == 0 && gDrops[2] == 0 && gDrops[3] == 0 && gDrops[4] == 0 && gDrops[5] == 0 && gDrops[6] == 0
          && gDrops[9] == 0);
    CHECK(CollectableItem.Count((ECarrying)0x50) == 4 && Money.balance == 15.0);   // 1 new + 3 sold at $5
    CHECK(strstr(gLog, "drop:1:80:1;forget:1:1:0;go:1:3000400:2400;bend:1:1:0;sound:1:22:102;") != 0);
    CHECK(strstr(gLog, "go:10:3000400:1400;") != 0);                  // health 25 or less: the slow speed
    CHECK(strcmp(label(1), "Found something!") == 0 && strcmp(label(7), "Another one to sell!") == 0);
    CHECK(strstr(gLog, "forget:0") == 0 && strstr(gLog, "go:0") == 0);   // the dropped child is the game's
    CHECK(gRecords == 1 && gRecSlot == 0 && gRecKind == 0x50 && gRecRarity == 0 && gRecMoney == 15);
    CHECK(gRecWho == ((1u << 1) | (1u << 7) | (1u << 8) | (1u << 10)) && gRecFirsts == (1u << 1));
    // a second drop on the same item (another child now claims it): no copy more for anyone
    fresh();
    item(0, 0x50, 300, 400, 1000, 101);
    drop(1, 0x50);
    CHECK(strcmp(gLog, "new:1:372:80;") == 0 && drops() == 0 && gRecords == 0);
    CHECK(CollectableItem.Count((ECarrying)0x50) == 4);
    // a new item of the same kind in the same yard slot (a new expiry): handed out again, the dropped child excluded
    fresh();
    item(0, 0x50, 300, 400, 2000, 101);
    drop(1, 0x50);
    CHECK(gDrops[0] == 1 && gDrops[1] == 0 && gDrops[7] == 1 && gDrops[8] == 1 && gDrops[10] == 1 && drops() == 4);
    CHECK(gRecords == 1 && gRecFirsts == 0 && gRecMoney == 20);
    // the other yard slot, a rare item: its own words, its rarity in the record
    fresh();
    item(1, 0x5B + 8, 50, 60, 3000, 100);
    drop(0, 0x5B + 8);
    CHECK(drops() == 4 && strcmp(label(1), "Found something rare!") == 0 && gRecRarity == 2 && gRecFirsts == 2u);
    // an adult dropped: nobody else gets one
    fresh();
    item(0, 0x57, 300, 400, 4000, 102);
    drop(2, 0x57);
    CHECK(strcmp(gLog, "new:2:372:87;") == 0 && drops() == 0 && gRecords == 0);
    // no claim for this person (the item is someone else's, or gone): nothing handed out
    fresh();
    item(0, 0x58, 300, 400, 5000, 107);
    drop(0, 0x58);
    CHECK(strcmp(gLog, "new:0:372:88;") == 0 && drops() == 0);
    // another kind than the one claimed: nothing
    fresh();
    item(0, 0x59, 300, 400, 6000, 100);
    drop(0, 0x5A);
    CHECK(drops() == 0);
    // nobody else eligible: no record
    fresh();
    for (int i = 1; i < 30; ++i) gPeople[i].raw[0x1BB84] = 0;
    item(0, 0x60, 300, 400, 7000, 100);
    drop(0, 0x60);
    CHECK(drops() == 0 && gRecords == 0);
    printf("== %d failure(s) ==\n", failures);
    return failures;
}
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("collect_together_cpp")
    text = block()
    text = text.replace('#pragma comment(linker, "/alternatename:', "// (alternatename) ")
    for name in ("NewBehavior", "ForgetPlans", "PlanToGo", "PlanToBend", "PlanToPlaySound", "Drop"):
        decl = f'extern "C" void __cdecl VF2CollectTogether{name}Symbol();'
        assert decl in text
        text = text.replace(decl, "")
    decl = 'extern "C" unsigned char VF2CollectTogetherCollectable[];'
    assert decl in text
    text = text.replace(decl, "")
    assert not re.findall(r"__VF2_[A-Z0-9_]+__", text)
    (out / "collect.cpp").write_text(HARNESS + text + MAIN, encoding="utf-8")
    run = subprocess.run(f'"{VCVARS}" >nul && cl /nologo /EHsc /W4 /WX /wd4100 /wd4505 /D_CRT_SECURE_NO_WARNINGS '
                         'collect.cpp /Fe:collect.exe', shell=True, cwd=out, capture_output=True, text=True)
    assert run.returncode == 0 and (out / "collect.exe").is_file(), run.stdout + run.stderr
    return out / "collect.exe"


def test_each_eligible_child_gets_exactly_one_copy(harness):
    r = subprocess.run([str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "FAIL" not in r.stdout and "== 0 failure(s) ==" in r.stdout
