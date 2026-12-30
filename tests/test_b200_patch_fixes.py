"""Five fixes in the patcher's own code of the Virtual Families 2 executable that vf2outfits_b200.dll and vf2kids_b200.dll
make in memory (runtime/b200_patchfix_sites.py says what each is). Nothing here starts the game; there is no live test.

* always: the header is a fresh render, the sources hold no game address, the added tray rows are the generator's;
* with the published executables (VF2_B200_MATRIX_GLOB): every one resolves (the drops only with the furniture behaviors);
* with Visual Studio too (VF2_VCVARS32): the REAL compiled test DLLs inside unicorn over the REAL executable's own runs.
  Each case runs without the fix first and shows the fault; one byte of a pinned run changed, and its group is left alone.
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
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_patchfix_sites as S  # noqa: E402
import gen_b200_patchfix_sites as G  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
CORE = os.environ.get("VF2_B200_CORE_EXE")
EXES = sorted(glob.glob(os.environ.get("VF2_B200_MATRIX_GLOB") or "", recursive=True))
FULL = next((e for e in EXES if Path(e).name == "final_all_enabled.exe"), None)
PLAIN = next((e for e in EXES if "behavior" not in Path(e).name and "final" not in Path(e).name), None)
needs_exes = pytest.mark.skipif(not FULL or not PLAIN, reason="VF2_B200_MATRIX_GLOB is not set")
BY = {p.name: p for p in S.PINS}
TRAY, DROPS, PREPARERS, WORDS = 1, 2, 4, 16                        # B200Outfits_TestPatchFixes
SOURCES = (RUNTIME / "native" / "b200outfits" / "patch_fixes.inc", RUNTIME / "native" / "b200kids" / "revive_child.inc",
           RUNTIME / "native" / "common" / "game_pins.h")


# ===================================================================== always
def test_the_header_is_a_fresh_render_and_the_sources_hold_no_game_address():
    assert G.HEADER.read_bytes().replace(b"\r\n", b"\n").decode("ascii") == G.render_header()
    for source in SOURCES:
        assert not re.findall(r"0x0*[4-7][0-9A-Fa-f]{5}\b", source.read_text(encoding="utf-8")), source.name


def test_the_added_tray_rows_are_the_generators():
    text = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")

    def bases(name):
        block = re.search(name + r" = \{\s*\"female\": (0x\w+),\s*\"male\": (0x\w+),", text)
        return int(block[1], 16), int(block[2], 16)
    assert bases("OUTFIT_STORE_GENDER_ITEM_BASES") == (S.OUTFIT_FEMALE_ITEM, S.OUTFIT_MALE_ITEM)
    assert bases("HEAD_STORE_GENDER_ITEM_BASES") == (S.HEAD_FEMALE_ITEM, S.HEAD_MALE_ITEM)
    ids = re.search(r"\nHOLIDAY_BODY_SET_IDS = \((.*?)\)", text, re.S)[1]
    assert S.OUTFIT_ITEMS == 50 + len([w for w in re.sub(r"#.*", "", ids).split(",") if w.strip()])
    assert int(re.search(r"\nHEAD_STORE_VALUE_COUNT = (\d+)", text)[1]) == S.HEAD_ITEMS


# ===================================================================== the executables
@needs_exes
@pytest.mark.parametrize("exe", EXES, ids=lambda e: Path(e).stem)
def test_every_published_executable_resolves(exe):
    sites = G.resolve(Path(exe))
    assert sites["full_tray"] and sites["preparers"] and sites["revive_child"] and sites["collect_text"]
    assert (sites["drops"] is not None) == ("behavior" in Path(exe).name or "final" in Path(exe).name)


# ===================================================================== the real DLLs over the real executable
def _build(name):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    proc = subprocess.run(["cmd", "/d", "/c", str(RUNTIME / "native" / f"build_b200{name}.bat"), "test"],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return RUNTIME / "build" / f"vf2{name}_b200_test.dll"


@pytest.fixture(scope="module")
def outfits():
    return _build("outfits")


@pytest.fixture(scope="module")
def kids():
    return _build("kids")


def write_seams():
    return {"VirtualProtect": lambda em: (em.w32(em.arg(3), 0x20) or 1, 16),
            "FlushInstructionCache": lambda em: (1, 12), "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0)}


def spoil(e, pin, at):
    """Change the pin's last own byte (a call's own E8 and everything before it stay as they are)."""
    off = max(i for i, m in enumerate(BY[pin].mask()) if not m)
    va = e.a(at) + off
    e.write(va, bytes([e.read(va, 1)[0] ^ 0xFF]))


class World:
    def __init__(self, exe, dll, install=True, damage=None):
        import unicorn.x86_const as x86
        from b200_time_emu import Emu
        self.x86 = x86
        self.sites = G.resolve(Path(exe))
        self.e = e = Emu(exe, str(dll), 0x1A0000)
        e.imports.update(write_seams())
        if damage:
            spoil(e, damage, next(s[damage] for s in self.sites.values() if s and damage in s))
        if install:                                     # no string manager here: the words are left (Lines has it)
            e.seam(self.sites["collect_text"]["string_get"], lambda em: (0, 0))
        self.installed = e.call(e.dll_export("B200Outfits_TestPatchFixes"), []) if install else 0
        self.villager = e.alloc(0x1C000)

    def run(self, start, stop, **regs):
        """The executable's own code between two link addresses."""
        e, x86 = self.e, self.x86
        self.sp = e.sp_top - 0x400
        for name, v in dict({"esp": self.sp, "ebp": e.sp_top - 0x100}, **regs).items():
            e.setreg(getattr(x86, "UC_X86_REG_" + name.upper()), v)
        e.uc.emu_start(e.a(start), e.a(stop))
        assert e.reg(x86.UC_X86_REG_EIP) == e.a(stop)
        return e.reg(x86.UC_X86_REG_EAX)

    # -------------------------------------------------------------- the store
    def click(self, item, tray_full, left=5):
        """The refusal's line for a click on Buy of this row, None when the purchase goes on."""
        e, f, lines = self.e, self.sites["full_tray"], []
        store, strings = e.alloc(0x400), e.alloc(16)
        e.w32(store + S.STORE_ITEM, item)

        def free(em):
            assert em.ecx == em.a(f["tray"])
            return 0 if tray_full else 1, 0
        e.seam(f["slot_free"], free)
        e.seam(f["count"], lambda em: (left, 4))

        def line(em):
            assert em.ecx == strings
            lines.append(em.arg(0))
            return 0x1234, 4
        e.seam(f["line"], line)
        run = f["store_refusal"]
        start = run + 0x5E                              # push [edi+160h]: every row that has no question of its own
        after = run + S.REFUSAL_LINE_CALL + 5
        for reg, v in (("ESP", e.sp_top - 0x400), ("EBP", e.sp_top - 0x100), ("EDI", store), ("EBX", strings)):
            e.setreg(getattr(self.x86, "UC_X86_REG_" + reg), v)
        stops = {e.a(after), e.a(after + 10)}
        hook = e.uc.hook_add(4, lambda uc, address, size, user: uc.emu_stop() if address in stops else None)
        e.uc.emu_start(e.a(start), 0)
        e.uc.hook_del(hook)
        assert e.reg(self.x86.UC_X86_REG_EIP) in stops and e.reg(self.x86.UC_X86_REG_EDI) == store
        assert e.reg(self.x86.UC_X86_REG_ESP) == e.sp_top - 0x400
        return lines[0] if lines else None

    # -------------------------------------------------------------- a drop
    def drop(self, item, run_roll=0):
        """What a drop on this furniture starts: ("behavior", id) or ("handler", its name)."""
        e, f, did = self.e, self.sites["drops"], []
        e.seam(self.sites["preparers"]["random"], lambda em: (run_roll, 0))

        def behavior(em):
            assert em.ecx == self.villager and em.r32(em.arg(1)) & 0xFF == 0
            did.append(("behavior", em.arg(0)))
            return 0, 8
        e.seam(f["new_behavior"], behavior)
        for name in ("bike_run", "bike_walk", "gym", "ping", "yoga"):
            e.seam(f["handler_" + name], lambda em, name=name: (
                did.append(("handler", name if em.arg(0) == self.villager else "someone else")) or 0, 0))
        self.run(f["drop_added"], f["drop_tail"] + 0x1C, esi=item, edi=self.villager)
        assert e.reg(self.x86.UC_X86_REG_ESP) == self.sp
        assert len(did) == 1
        return did[0]

    # -------------------------------------------------------------- the draw
    def lounger_counts(self, records, occupied=(), claims=()):
        """Whether the draw gives the spa lounger a share: records are (item, handle, flags)."""
        e, f = self.e, self.sites["preparers"]
        e.w32(e.a(f["count"]), len(records))
        for i, (item, handle, flags) in enumerate(records):
            at = e.a(f["records"]) + i * S.RECORD_SIZE
            for k, v in enumerate((item, handle, 0, flags)):
                e.w32(at + 4 * k, v)
        for i in range(S.SPA_CLAIMS):
            walker, handle = claims[i] if i < len(claims) else (0, 0)
            e.w32(e.a(f["claims"]) + i * 8, walker)
            e.w32(e.a(f["claims"]) + i * 8 + 4, handle)
        e.seam(f["occupant"], lambda em: (1 if em.arg(1) in occupied else 0, 0))
        e.seam(f["walker"], lambda em: (0, 0))
        self.run(f["auto_spa"], f["auto_spa"] + len(BY["auto_spa"].bytes) - 3, esi=self.villager)
        assert self.e.reg(self.x86.UC_X86_REG_ESP) == self.sp
        return bool(e.read(self.sp + 0x10, 1)[0])

    def prepare(self, *lists):
        for name in ("picnic", "patio"):
            at = self.e.a(self.sites["preparers"][name])
            self.e.write(at, bytes(S.PREPARER_COUNT * S.PREPARER_SIZE))
            if name in lists:
                self.e.w32(at + 3 * S.PREPARER_SIZE, self.villager)
                self.e.w32(at + 4 * S.PREPARER_SIZE, self.villager + 4)      # someone else

    def preparing(self):
        """The lists the villager is on; the other person is never touched."""
        on = []
        for name in ("picnic", "patio"):
            at = self.e.a(self.sites["preparers"][name])
            if self.e.r32(at + 3 * S.PREPARER_SIZE) == self.villager:
                on.append(name)
        return on

    def roll(self, stock_weight, roll):
        e, f = self.e, self.sites["preparers"]
        e.seam(f["random"], lambda em: (roll, 0) if em.arg(0) == 100 else (0xBAD, 0))
        at = f["auto_roll"] + S.ROLL_CALL
        eax = self.run(at - 1, at + 8, eax=100, edi=stock_weight, esi=self.villager)
        assert e.reg(self.x86.UC_X86_REG_ESP) == self.sp and e.reg(self.x86.UC_X86_REG_EDI) == stock_weight
        return eax

    def dropped(self):
        e, f, seen = self.e, self.sites["preparers"], []
        e.seam(f["feet"], lambda em: (seen.append((em.ecx, em.arg(0))) or em.arg(0), 4))
        at = f["drop_head"] + S.HEAD_FEET_CALL
        self.run(at - 3, at + 5, eax=0x77770000, edi=self.villager)
        assert seen == [(self.villager, 0x77770000)] and e.reg(self.x86.UC_X86_REG_ESP) == self.sp


ROWS = [S.OUTFIT_FEMALE_ITEM, S.OUTFIT_FEMALE_ITEM + S.OUTFIT_ITEMS - 1, S.OUTFIT_MALE_ITEM,
        S.OUTFIT_MALE_ITEM + S.OUTFIT_ITEMS - 1, S.HEAD_FEMALE_ITEM, S.HEAD_FEMALE_ITEM + S.HEAD_ITEMS - 1,
        S.HEAD_MALE_ITEM, S.HEAD_MALE_ITEM + S.HEAD_ITEMS - 1]
OTHERS = [S.OUTFIT_FEMALE_ITEM - 1, S.OUTFIT_FEMALE_ITEM + S.OUTFIT_ITEMS, S.HEAD_MALE_ITEM + S.HEAD_ITEMS, 0x90]


@needs_exes
def test_a_full_tray_refuses_an_added_outfit_or_hairstyle(outfits):
    stock = World(FULL, outfits, install=False)
    assert stock.click(ROWS[0], True) is None           # the fault: paid for, and nothing in the tray
    w = World(FULL, outfits)
    assert w.installed == TRAY | DROPS | PREPARERS
    for item in ROWS:
        assert w.click(item, True) == S.LINE_TRAY_FULL, hex(item)
        assert w.click(item, False) is None, hex(item)
        assert w.click(item, False, left=0) == S.LINE_NOT_AVAILABLE, hex(item)      # none left, as before
    for item in OTHERS:                                 # every other row: the tray is not asked about
        assert w.click(item, True) is None, hex(item)
        assert w.click(item, True, left=0) == stock.click(item, True, left=0), hex(item)


@needs_exes
def test_a_drop_on_added_furniture_starts_its_behavior(outfits):
    cases = [(0x32C, 1, "bike_run", S.BEHAVIOR_BIKE_RUN), (0x32C, 0, "bike_walk", S.BEHAVIOR_BIKE_WALK),
             (0x32D, 0, "gym", S.BEHAVIOR_GYM), (0x220, 0, "yoga", S.BEHAVIOR_YOGA), (0x32A, 0, "yoga", S.BEHAVIOR_YOGA),
             (0x32E, 0, "ping", S.BEHAVIOR_PING), (0x331, 0, "ping", S.BEHAVIOR_PING)]
    stock, w = World(FULL, outfits, install=False), World(FULL, outfits)
    for item, roll, handler, behavior in cases:
        assert stock.drop(item, roll) == ("handler", handler)       # the fault: no behavior is recorded
        assert w.drop(item, roll) == ("behavior", behavior)


@needs_exes
def test_an_executable_without_the_furniture_behaviors_gets_the_other_two(outfits):
    assert World(PLAIN, outfits).installed == TRAY | PREPARERS


@needs_exes
def test_only_a_free_spa_lounger_counts_in_the_draw(outfits):
    w = World(FULL, outfits)
    one, two, other = (S.SPA_ITEM, 71, 1), (S.SPA_INVISIBLE_ITEM, 72, 1), (0x90, 73, 1)
    assert not w.lounger_counts([]) and not w.lounger_counts([other])
    assert w.lounger_counts([other, one]) and w.lounger_counts([two])
    assert not w.lounger_counts([(S.SPA_ITEM, 71, 0)])                              # put away
    assert not w.lounger_counts([other, one], occupied={1})
    assert w.lounger_counts([one, two], occupied={0})
    assert not w.lounger_counts([one], claims=[(w.villager + 4, 71)])               # someone is on the way to it
    assert w.lounger_counts([one], claims=[(w.villager, 71)]) and w.lounger_counts([one], claims=[(w.villager + 4, 99)])
    assert not w.lounger_counts([one, two], occupied={0}, claims=[(0, 0), (w.villager + 4, 72)])


@needs_exes
def test_someone_interrupted_is_no_longer_preparing(outfits):
    stock, w = World(FULL, outfits, install=False), World(FULL, outfits)
    for both in (("picnic",), ("patio",), ("picnic", "patio")):
        stock.prepare(*both)
        assert stock.roll(40, 40) == 40
        stock.dropped()
        assert stock.preparing() == list(both)          # the fault: nobody else can start one
        w.prepare(*both)
        assert w.roll(40, 39) == 39 and w.preparing() == list(both)     # the game's own choice goes on: nothing changes
        assert w.roll(40, 40) == 40 and w.preparing() == []             # they start another of these actions
        w.prepare(*both)
        w.dropped()
        assert w.preparing() == []
        for name in both:                               # the other person's place stays
            assert w.e.r32(w.e.a(w.sites["preparers"][name]) + 4 * S.PREPARER_SIZE) == w.villager + 4


@needs_exes
@pytest.mark.parametrize("pin", [p.name for p in S.FULL_TRAY + S.DROPS + S.PREPARERS])
def test_a_changed_run_leaves_its_fix_out_and_the_others_in(outfits, pin):
    w = World(FULL, outfits, damage=pin)
    bit = {"full_tray": TRAY, "drops": DROPS, "preparers": PREPARERS}[
        next(g for g, pins in S.GROUPS.items() if BY[pin] in pins)]
    left = (TRAY | DROPS | PREPARERS) & ~bit
    assert w.installed in (left, left | 8)              # 8: the drops are there and not as they are known
    group = next(s for s in w.sites.values() if s and pin in s)
    names = [n for n in group if n in BY]
    clean = World(FULL, outfits, install=False)
    for name in names:
        n = len(BY[name].bytes)
        now, was = w.e.read(w.e.a(group[name]), n), clean.e.read(clean.e.a(group[name]), n)
        assert sum(a != b for a, b in zip(now, was)) == (1 if name == pin else 0)


# ===================================================================== Revive of a child 7 to 28
class Kids:
    def __init__(self, dll, damage=None, install=True):
        from b200_kids_scenarios import KidsWorld
        self.w = w = KidsWorld(FULL, str(dll), 0x1A0000)
        w.e.imports.update(write_seams())
        self.sites = G.resolve(Path(FULL))["revive_child"]
        if damage:
            spoil(w.e, damage, self.sites[damage])
        self.installed = w.e.call(w.e.dll_export("B200Kids_TestReviveChild"), []) if install else 0
        w.start_family()
        for k in range(8):                              # six in the game's own tree, two in the list
            w.set_villager(2 + k, f"Child{k + 1}", k % 2, age=100 + k, head=10 + k, body=20 + k)
            assert w.add_offspring(2 + k) == 1
        assert [e[0] for e in w.extras()] == [8, 9]

    def die(self, slot):
        self.w.report_death(slot)
        self.w.set_active(slot, False)

    def person(self, name, sex, head, body):
        p = self.w.e.alloc(0x40)
        for off, v in ((4, 2), (8, 100), (S.CANDIDATE_SEX, sex), (S.CANDIDATE_HEAD, head), (S.CANDIDATE_BODY, body)):
            self.w.e.w32(p + off, v)
        self.w.e.write(p + S.CANDIDATE_NAME, name.encode() + b"\0")
        return p

    def step(self, pin, call, before, person, **regs):
        """The executable's own call in VF2ReviveBringBack, with ebp the person as there: EAX."""
        import unicorn.x86_const as x86
        e, at = self.w.e, self.w.e.a(self.sites[pin]) + call
        sp = e.sp_top - 0x400
        for name, v in dict({"esp": sp, "ebp": person}, **regs).items():
            e.setreg(getattr(x86, "UC_X86_REG_" + name.upper()), v)
        e.uc.emu_start(at - before, at + 5)
        assert e.reg(x86.UC_X86_REG_ESP) == sp and e.reg(x86.UC_X86_REG_EBP) == person
        return e.reg(x86.UC_X86_REG_EAX)

    def room(self, person):
        v = self.step("revive_room", S.REVIVE_ROOM_CALL, 5, person)
        return v - (1 << 32) if v >> 31 else v

    def add(self, person, slot):
        return self.step("revive_add", S.REVIVE_ADD_CALL, 6, person, edi=self.w.villager(slot)) & 0xFF


@needs_exes
@pytest.mark.skipif(not CORE, reason="VF2_B200_CORE_EXE is not set")
def test_a_revived_child_7_to_28_gets_their_own_entry_back(kids):
    for fixed in (False, True):
        k = Kids(kids, install=fixed)
        w = k.w
        assert k.installed == (1 if fixed else 0)
        k.die(9)
        dead = w.extras()[1]
        w.set_villager(12, "Child8", 1, age=107, head=17, body=27)      # the revived one, in another place
        p = k.person("Child8", 1, 17, 27)
        assert k.room(p) == (1 if fixed else w.empty_slots())
        assert k.add(p, 12) == 1
        if not fixed:
            assert len(w.extras()) == 3 and w.extras()[1] == dead       # the fault: they count twice
            continue
        assert len(w.extras()) == 2 and w.extras()[1][:2] == (12, 1) and w.extras()[1][2] == w.extras()[0][2]
        assert w.stock_children() == 6 and 12 in w.table()[2]


@needs_exes
@pytest.mark.skipif(not CORE, reason="VF2_B200_CORE_EXE is not set")
def test_with_no_place_left_they_still_come_back_and_nobody_else_does(kids):
    k = Kids(kids)
    w = k.w
    while w.empty_slots() > 0:                          # all 28 places, over the same few household slots
        n = len(w.extras())
        w.set_villager(11, f"More{n}", 0, age=50, head=1, body=1)
        assert w.add_offspring(11) == 1
        k.die(11)
    count = len(w.extras())
    k.die(9)
    p, stranger = k.person("Child8", 1, 17, 27), k.person("Child8", 0, 17, 27)      # not the same sex: not them
    assert k.room(p) == 1 and k.room(stranger) == w.empty_slots() <= 0
    w.set_villager(13, "Child8", 1, age=107, head=17, body=27)
    assert k.add(stranger, 13) == 0 and len(w.extras()) == count
    assert k.add(p, 13) == 1 and len(w.extras()) == count
    # alive again: the same person is not revived twice
    assert k.room(p) <= 0


@needs_exes
@pytest.mark.skipif(not CORE, reason="VF2_B200_CORE_EXE is not set")
@pytest.mark.parametrize("pin", [p.name for p in S.REVIVE_CHILD])
def test_a_changed_run_leaves_revive_as_it_was(kids, pin):
    k = Kids(kids, damage=pin)
    assert k.installed == 0
    k.die(9)
    w = k.w
    w.set_villager(12, "Child8", 1, age=107, head=17, body=27)
    other = next(p.name for p in S.REVIVE_CHILD if p.name != pin)
    n = len(BY[other].bytes)
    from b200_time_emu import Emu
    clean = Emu(FULL, str(kids), 0x1A0000)
    assert w.e.read(w.e.a(k.sites[other]), n) == clean.read(clean.a(k.sites[other]), n)


# ===================================================================== "Collecting an item for the scientists"
NEW_WORDS = b"Collecting another item"


class Lines(World):
    """The game's own string table, indexed as theStringManager's constructor does it when Get() is first called."""

    def __init__(self, exe, dll, case="stock", damage=None):
        super().__init__(exe, dll, install=False, damage=damage)
        import b200_translations_sites as T
        e, f = self.e, self.sites["collect_text"]
        scan = e.a(f["string_scan"])
        table, count = e.r32(scan + 1), e.r32(scan + 17)
        self.index = e.r32(scan + S.SCAN_INDEX) if damage != "string_scan" else e.a(f["index"])
        self.table, self.size, self.built = table, count * T.RECORD_SIZE, []
        self.line = next(r for r in range(table, table + self.size, T.RECORD_SIZE) if e.r32(r) == S.COLLECT_AGAIN_LINE)
        assert e.read(e.r32(self.line + T.RECORD_TEXT), 38) == b"Collecting an item for the scientists\0"
        theirs = e.alloc(64)
        e.write(theirs, b"Un autre objet\0")

        def get(em):
            self.built.append(1)
            em.w32(self.index + 4 * S.COLLECT_AGAIN_LINE, self.line)
            em.w32(self.line + T.RECORD_OVERRIDE, theirs if case == "translated" else 0)
            return 0x7100, 0
        if damage != "string_get":
            e.seam(f["string_get"], get)
        if case == "other words":
            image = next(r for r in range(table, table + self.size, T.RECORD_SIZE) if e.r32(r) == 1)
            e.w32(self.line + T.RECORD_TEXT, e.r32(image + T.RECORD_TEXT))
        self.before = e.read(table, self.size)
        self.installed = e.call(e.dll_export("B200Outfits_TestPatchFixes"), [])
        self.after = e.read(table, self.size)


@needs_exes
@pytest.mark.parametrize("exe", (FULL, PLAIN), ids=("full", "plain"))
@pytest.mark.parametrize("case", ("stock", "translated", "other words"))
def test_an_owned_collectible_is_another_item(outfits, exe, case):
    w = Lines(exe, outfits, case)
    e, at = w.e, w.line - w.table
    assert w.built and bool(w.installed & WORDS) == (case != "other words")
    assert w.before[:at + 12] + w.before[at + 16:] == w.after[:at + 12] + w.after[at + 16:]
    shown = e.r32(w.line + 12)
    if case == "other words":
        assert shown == 0
    else:
        want = NEW_WORDS if case == "stock" else b"Un autre objet"
        assert e.read(shown, len(want) + 1) == want + b"\0" and len(want) < 0x27


@needs_exes
@pytest.mark.parametrize("pin", [p.name for p in S.COLLECT_TEXT])
def test_a_changed_run_leaves_the_words(outfits, pin):
    w = Lines(FULL, outfits, damage=pin)
    assert not w.installed & WORDS and not w.built and w.before == w.after
