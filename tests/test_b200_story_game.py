"""Story / Cheat Upgrades' features that vf2story_b200.dll does in the game itself (runtime/native/b200story/
story_game.inc): Marriage Candidates (the owner's item #11) and Add children (item #12). Nothing here starts the game;
there is no live test.

* always: the header is a fresh render, the source holds no game address, the words;
* with the published executables (VF2_B200_MATRIX_GLOB): each Cheat Upgrades executable resolves Marriage Candidates and
  every executable the game's own calls of Add children;
* with Visual Studio too (VF2_VCVARS32): the REAL compiled test DLL inside unicorn over the REAL executable: the store's
  own code asks the DLL, the row steps, saves, logs and says its choice; the game's own candidate code gives the sex;
  one byte of any pinned run changed, and nothing in the game is; a child put in the house through the game's own Family
  Tree code, the spawn itself, the achievements and the companions stood in.
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200story"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_story_sites as S  # noqa: E402
import gen_b200_story_sites as G  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
EXES = sorted(glob.glob(os.environ.get("VF2_B200_MATRIX_GLOB") or "", recursive=True))
CHEATS = [e for e in EXES if "cheat_upgrades" in Path(e).name or Path(e).name == "final_all_enabled.exe"]
needs_exes = pytest.mark.skipif(not CHEATS, reason="VF2_B200_MATRIX_GLOB is not set")
CHOICES = ("Opposite sex", "Same sex", "Either")
MESSAGES = ["Marriage candidates: Opposite sex", "Marriage candidates: Same sex",
            "Marriage candidates: Either (the same or the opposite sex, 50% each)"]


# ===================================================================== always
def test_the_header_is_a_fresh_render_and_the_source_holds_no_game_address():
    assert G.HEADER.read_bytes().replace(b"\r\n", b"\n").decode("ascii") == G.render_header()
    text = (SRC / "story_game.inc").read_text(encoding="utf-8")
    assert not re.findall(r"0x0*[4-7][0-9A-Fa-f]{5}\b", text)


def test_the_words_are_virtual_families_1s_and_can_be_translated():
    import json
    text = (SRC / "story_game.inc").read_text(encoding="utf-8")
    for words in MESSAGES:
        assert f'TRW(L"{words}")' in text
    names = {row["english"] for row in json.loads((ROOT / "src" / "vf2_patch_strings.json").read_text(
        encoding="utf-8"))["literals"]}
    assert {*MESSAGES, "Marriage Candidates"} <= names
    assert any(n.startswith("Opposite sex, Same sex or Either (50% each).") for n in names)


# ===================================================================== the executables
@needs_exes
@pytest.mark.parametrize("exe", EXES, ids=lambda e: Path(e).stem)
def test_every_published_executable_resolves(exe):
    sites = G.resolve(Path(exe))
    assert sites["children"]
    assert (sites["marriage"] is not None) == (exe in CHEATS)


# ===================================================================== the real DLL over the real executable
@pytest.fixture(scope="module")
def dll():
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    proc = subprocess.run(["cmd", "/d", "/c", str(RUNTIME / "native" / "build_b200story.bat"), "test"],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return RUNTIME / "build" / "vf2story_b200_test.dll"


class World:
    def __init__(self, exe, dll, damage=None):
        import unicorn.x86_const as x86
        from b200_time_emu import Emu
        self.x86 = x86
        self.sites = G.resolve(Path(exe))["marriage"]
        self.e = e = Emu(exe, str(dll), 0x1A0000)
        data = Path(exe).read_bytes()
        self.pins = {p.name: G.U._find(data, G.U._code_ranges(data), p)[0] for p in S.PINS}
        self.boxes, self.saves, self.records, self.rolls = [], [], [], []
        e.modules["vf2history_b200.dll"] = 0x55550000
        e.dyn_procs["B200History_Cheat"] = lambda em: (
            self.records.append((em.arg(0) - (1 << 32), em.wstr(em.arg(1)), em.wstr(em.arg(2)))) or 0, 0)
        e.imports.update({
            "MessageBoxW": lambda em: (self.boxes.append((em.wstr(em.arg(2)), em.wstr(em.arg(1)))) or 1, 16),
            "VirtualProtect": lambda em: (em.w32(em.arg(3), 0x20) or 1, 16),
            "FlushInstructionCache": lambda em: (1, 12), "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
            "lstrlenA": lambda em: (len(em.cstr(em.arg(0))), 4)})
        e.seam(self.sites["strings_get"], lambda em: (1, 0))
        e.seam(self.sites["state_get"], lambda em: (0x1234, 0))
        e.seam(self.sites["save"], lambda em: (self.saves.append((em.ecx, self.flag())) or 0, 0))
        if damage:
            va = e.a(self.pins[damage]) + next(i for i, m in enumerate(next(
                p for p in S.PINS if p.name == damage).mask()) if not m)
            e.write(va, bytes([e.read(va, 1)[0] ^ 0xFF]))
        self.jump, self.call = (e.read(e.a(self.sites[k]), 5) for k in ("gender_jump", "remove_call"))
        self.installed = e.call(e.dll_export("B200Story_TestMarriage"), [])

    def flag(self):
        return self.e.read(self.e.a(self.sites["flag"]), 1)[0]

    def candidate(self, head, roll=0):
        """The patcher's own candidate code, from its first byte to GeneratePeepCandidate: (EAX, ECX, EDX, ESP moved)."""
        e, x86 = self.e, self.x86
        e.seam(self.sites["random"], lambda em: (self.rolls.append(em.arg(0)) or roll, 0))
        sp = e.sp_top - 0x200
        for reg, v in (("ESP", sp), ("EDI", head), ("EAX", 0), ("ECX", 0x11112222), ("EDX", 0x33334444)):
            e.setreg(getattr(x86, "UC_X86_REG_" + reg), v)
        e.uc.emu_start(e.a(self.pins["marriage_gender"]), e.a(self.sites["gender_back"]))
        assert (e.reg(x86.UC_X86_REG_ECX), e.reg(x86.UC_X86_REG_EDX), e.reg(x86.UC_X86_REG_ESP)) == \
            (0x11112222, 0x33334444, sp)
        return e.reg(x86.UC_X86_REG_EAX)

    def buy(self, item):
        """The store's own purchase code from its first question: True when the purchase ends there."""
        e, x86 = self.e, self.x86
        scene = e.alloc(0x200)
        e.w32(scene + 0x160, item)
        start = e.a(self.pins["store_remove"])
        e.setreg(x86.UC_X86_REG_ESP, e.sp_top - 0x200)
        e.setreg(x86.UC_X86_REG_ESI, scene)
        e.uc.emu_start(start, start + 0x11)
        return bool(e.reg(x86.UC_X86_REG_EAX) & 0xFF)


@needs_exes
def test_marriage_candidates_steps_saves_says_and_logs(dll):
    w = World(CHEATS[-1], dll)
    assert w.installed == 1 and w.flag() == 0
    for step, (was, now) in enumerate([(0, 1), (1, 2), (2, 0)]):
        assert w.buy(S.MARRIAGE_ITEM) and w.flag() == now
        assert w.boxes[step] == ("Virtual Families 2 Fun Patcher", MESSAGES[now])
        assert w.saves[step] == (0x1234, now)                            # saved with the new choice in it
        assert w.records[step] == (-1, "Marriage Candidates", f"Marriage candidates: {CHOICES[was]} -> {CHOICES[now]}")
    # every other row is the game's own question, as before (0x14E: a row nothing here knows)
    asked = []
    w.e.seam(w.sites["remove"], lambda em: (asked.append(em.arg(0)) or 0, 0))
    assert not w.buy(0x14E) and asked == [0x14E] and len(w.boxes) == 3


@needs_exes
@pytest.mark.parametrize("exe", CHEATS[:1] + CHEATS[-1:], ids=lambda e: Path(e).stem)
def test_the_candidates_sex_follows_the_choice(dll, exe):
    w = World(exe, dll)
    assert w.installed == 1
    flag = w.e.a(w.sites["flag"])
    assert [w.candidate(h) for h in (0, 1)] == [1, 0] and not w.rolls     # Opposite sex: the game's own, no roll
    w.e.write(flag, b"\x01")
    assert [w.candidate(h) for h in (0, 1)] == [0, 1] and not w.rolls     # Same sex
    w.e.write(flag, b"\x02")
    assert [w.candidate(h, r) for h in (0, 1) for r in (0, 1)] == [0, 1, 1, 0]
    assert w.rolls == [2] * 4                                             # Either: one roll of two for each candidate


@needs_exes
def test_the_store_row_reads_marriage_candidates(dll):
    w = World(CHEATS[0], dll)
    shown = {}
    raw = Path(CHEATS[0]).read_bytes()
    for key in (S.ROW_NAME_KEY, S.ROW_TEXT_KEY):
        assert raw.count(key.encode() + b"\0") == 1
    image = w.e.read(w.e.base, w.e.exe.OPTIONAL_HEADER.SizeOfImage)
    for key in (S.ROW_NAME_KEY, S.ROW_TEXT_KEY):
        at = w.e.base + image.index(key.encode() + b"\0")
        rec = w.e.base + image.index(at.to_bytes(4, "little")) - S.RECORD_KEY
        shown[key] = w.e.cstr(w.e.r32(rec + S.RECORD_OVERRIDE))
    assert shown[S.ROW_NAME_KEY] == "Marriage Candidates"
    assert shown[S.ROW_TEXT_KEY].startswith("Opposite sex, Same sex or Either (50% each).")


@needs_exes
@pytest.mark.parametrize("damage", [p.name for p in S.MARRIAGE_PINS])
def test_a_run_that_is_not_the_games_own_changes_nothing(dll, damage):
    w = World(CHEATS[0], dll, damage)
    assert w.installed == 0
    assert w.jump == w.e.read(w.e.a(w.sites["gender_jump"]), 5)
    assert w.call == w.e.read(w.e.a(w.sites["remove_call"]), 5)


@needs_exes
def test_an_executable_without_cheat_upgrades_is_left_alone(dll):
    from b200_time_emu import Emu
    e = Emu(next(x for x in EXES if x not in CHEATS), str(dll), 0)
    e.imports["lstrlenA"] = lambda em: (len(em.cstr(em.arg(0))), 4)
    assert e.call(e.dll_export("B200Story_TestMarriage"), []) == 0


# ===================================================================== Add children
DONE, NO_FAMILY, FULL_SIX, FULL_28, BAD_AGE, NO_PARENT, HOUSE_FULL = range(7)
RECORD_COUNT = 0x1B4                                                     # the current record: its children so far
RECORD_CHILDREN = 0x1B8                                                  # ... and their places, D8h each


class House:
    """A father (slot 0) and a mother (slot 3) at home, over the real executable's own Family Tree code."""

    def __init__(self, exe, dll, damage=None, hooked=False):
        from b200_time_emu import Emu
        self.sites = s = G.resolve(Path(exe))["children"]
        self.e = e = Emu(exe, str(dll), 0x1A0000)
        data = Path(exe).read_bytes()
        pins = {p.name: G.U._find(data, G.U._code_ranges(data), p)[0] for p in S.PINS if p in S.CHILDREN_PINS}
        if damage:
            pin = next(p for p in S.PINS if p.name == damage)
            va = e.a(pins[damage]) + next(i for i, m in enumerate(pin.mask()) if not m)
            e.write(va, bytes([e.read(va, 1)[0] ^ 0xFF]))
        if hooked:                                                       # as the other companions leave them
            for name in ("impregnate", "add_offspring"):
                e.write(e.a(pins[name]), b"\xE9\x01\x02\x03\x04")
        self.home, self.new, self.short, self.full, self.asked, self.progress = {0, 3}, 1, [], [], [], []
        self.answer = None

        def people(em):
            for i, slot in enumerate(sorted(self.home)):
                em.w32(em.arg(0) + 4 * i, slot)
            return len(self.home), 0
        host, code = e.alloc(64), e.alloc(16)
        e.w32(host, 2)
        e.w32(host + 4, code)
        e.seam_live(code, people)
        self.installed = e.call(e.dll_export("B200Story_TestChildren"), [host])
        self.tree = e.a(s["tree"])
        self.record = self.tree + 0x6C8 - 0x6C0

        def spawn(calls, count):
            def seam(em):
                args = [em.arg(i) for i in range(count)]
                calls.append((em.ecx, args))
                if self.new < 0:
                    return 0xFFFFFFFF, 4 * count
                self.person(self.new, args[1], b"Random", 0, 0, 0)
                em.w32(self.villager(self.new) + S.VILLAGER_ACTIVE, 1)
                return self.new, 4 * count
            return seam
        e.seam(s["spawn_child"], spawn(self.short, 3))
        e.seam(s["spawn_baby"], spawn(self.full, 12))
        e.seam(s["progress"], lambda em: (self.progress.append((em.ecx, em.arg(0), em.arg(1))) or 0, 8))
        for module, base, name, count in (("vf2lastnames_b200.dll", 0x55510000, "B200LastNames_Spawned", 4),
                                          ("vf2skin_b200.dll", 0x55520000, "B200Skin_ToneInherit", 3),
                                          ("vf2history_b200.dll", 0x55550000, "B200History_Arrived", 4)):
            e.modules[module] = base
            e.dyn_procs[name] = lambda em, name=name, count=count: (
                self.asked.append((name, [em.arg(i) for i in range(count)], self.children())) or 1, 0)
        if not self.installed:
            return
        self.person(0, 0, b"Bob", 0x11, 3, 4)
        self.person(3, 1, b"Ann", 0x1234, 7, 8)

    def villager(self, slot):
        return self.e.a(self.sites["manager"]) + S.FIRST_VILLAGER + slot * S.VILLAGER_SIZE

    def bio(self, slot):
        return self.villager(slot) + S.VILLAGER_BIO

    def person(self, slot, gender, name, seed, head, body):
        bio = self.bio(slot)
        self.e.write(bio + S.BIO_NAME, name + bytes(25 - len(name)))
        for off, value in ((S.BIO_GENDER, gender), (S.BIO_NAME_SEED, seed), (S.BIO_HEAD, head), (S.BIO_BODY, body)):
            self.e.w32(bio + off, value)

    def name(self, slot):
        return self.e.cstr(self.bio(slot) + S.BIO_NAME)

    def family(self, children=0, parents=(0, 3)):
        self.e.w32(self.tree + 4, 1)
        self.e.write(self.record, b"\x01")
        self.e.w32(self.record + RECORD_COUNT, children)
        for place, slot in zip((S.RECORD_PARENT_A, S.RECORD_PARENT_B), parents):
            self.e.write(self.record + place + S.PEEP_VALID, bytes([slot is not None]))
            self.e.w32(self.record + place + S.PEEP_SLOT, 0xFFFFFFFF if slot is None else slot)

    def children(self):
        return self.e.r32(self.record + RECORD_COUNT)

    def spawn(self, outside, gender, age, name=b""):
        text = self.e.alloc(32)
        self.e.write(text, name + b"\0")
        return self.e.call(self.e.dll_export("B200Story_TestSpawn"), [outside, gender, age, text])


@needs_exes
@pytest.mark.parametrize("exe", CHEATS[:1] + CHEATS[-1:], ids=lambda e: Path(e).stem)
def test_the_couples_own_child_is_made_as_a_birth_makes_one(dll, exe):
    h = House(exe, dll)
    assert h.installed == 1
    h.family()
    assert h.spawn(0, 1, 100, b"Zoe") == DONE
    this, args = h.full[0]
    assert this == h.e.a(h.sites["manager"]) and not h.short
    # the mother's seed, gender, age, both names, his body and head, hers, no place, not adopted
    assert args == [0x1234, 1, 100, h.bio(0) + S.BIO_NAME, h.bio(3) + S.BIO_NAME, 4, 3, 8, 7, 0, 0, 0]
    # the game's own AddOffspring wrote the child into the Family Tree, the typed name in it
    assert h.children() == 1 and h.name(1) == "Zoe"
    assert b"Zoe\0" in h.e.read(h.record + RECORD_CHILDREN, 0xD8)
    assert [(n, a) for n, a, _c in h.asked] == [("B200LastNames_Spawned", [h.villager(1), 0, 0, 3]),
                                                ("B200Skin_ToneInherit", [1, 0, 3]),
                                                ("B200History_Arrived", [1, 1, 0, 3])]
    assert [c for _n, _a, c in h.asked] == [0, 1, 1]                      # the last name before the Family Tree copies it
    assert not h.progress
    # the record's first place hers: he is still the father; no name typed: the game's own
    h.family(parents=(3, 0))
    assert h.spawn(0, 0, 260) == DONE and h.full[1][1][3:9] == args[3:9] and h.name(1) == "Random"
    # one parent at home stands for both
    h.home = {3}
    assert h.spawn(0, 0, 40) == DONE
    assert h.full[2][1][3:9] == [h.bio(3) + S.BIO_NAME] * 2 + [8, 7, 8, 7] and h.asked[-1][1] == [1, 1, 3, 3]


@needs_exes
def test_an_outside_child_is_adopted_with_the_achievements_progress(dll):
    h = House(CHEATS[-1], dll)
    h.family(parents=(None, None))                                       # needs no parent at home
    assert h.spawn(1, 0, 260, b"A twenty-four byte name!!") == DONE
    assert h.short == [(h.e.a(h.sites["manager"]), [1, 0, 260])] and not h.full
    assert h.name(1) == "A twenty-four byte name!" and h.children() == 1
    gone = 0xFFFFFFFF
    assert [(n, a) for n, a, _c in h.asked] == [("B200LastNames_Spawned", [h.villager(1), 1, gone, gone]),
                                                ("B200History_Arrived", [1, 2, gone, gone])]
    trophies = h.e.a(h.sites["achievement"])
    assert h.progress == [(trophies, 0x0C, 1), (trophies, 0x0D, 1)]


@needs_exes
def test_every_refusal_in_virtual_families_1s_order_changes_nothing(dll):
    h = House(CHEATS[-1], dll)
    assert h.spawn(0, 0, 0) == NO_FAMILY
    h.family(children=6)
    assert h.spawn(0, 0, 0) == h.spawn(1, 0, 100) == FULL_SIX            # asked before the age
    h.family(children=5)
    h.home = set()
    assert [h.spawn(0, 0, age) for age in (0, 39, 261)] == [BAD_AGE] * 3
    assert h.spawn(0, 0, 40) == NO_PARENT
    h.home, h.new = {0, 3}, -1
    assert h.spawn(0, 0, 40) == h.spawn(1, 0, 260) == HOUSE_FULL
    assert h.children() == 5 and not h.asked and not h.progress and len(h.full) == len(h.short) == 1


@needs_exes
def test_a_family_tree_that_refuses_undoes_the_child(dll):
    h = House(CHEATS[-1], dll)
    h.family()
    h.e.seam(h.sites["add_offspring"], lambda em: (0, 4))
    assert h.spawn(1, 1, 100) == FULL_SIX
    assert h.e.r32(h.villager(1) + S.VILLAGER_ACTIVE) & 0xFF == 0
    assert [n for n, _a, _c in h.asked] == ["B200LastNames_Spawned"] and not h.progress


@needs_exes
def test_with_up_to_28_children_the_refusal_says_28(dll):
    h = House(CHEATS[-1], dll)
    h.family()
    at = h.e.a(h.sites["empty_slots"])
    h.e.write(at, b"\xE9\0\0\0\0")                                       # its jump at EmptyOffspringSlots
    h.e.seam_live(at, lambda em: (0, 0))
    assert h.spawn(0, 0, 100) == h.spawn(1, 0, 100) == FULL_28


@needs_exes
@pytest.mark.parametrize("damage", [p.name for p in S.CHILDREN_PINS])
def test_add_children_is_off_when_a_run_is_not_the_games_own(dll, damage):
    assert House(CHEATS[0], dll, damage).installed == 0


@needs_exes
def test_add_children_is_found_with_the_other_companions_jumps_in_place(dll):
    """Family History writes its jump at CVillager::Impregnate and Up to 28 Children at AddOffspring."""
    assert House(CHEATS[0], dll, hooked=True).installed == 1
