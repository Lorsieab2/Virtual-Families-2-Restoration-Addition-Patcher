"""Owner items #8 and #9, step 0: a pregnancy for any couple, and a man who carries the baby
(docs/PREGNANCY_ANY_CARRIER.md).

Research and tests only: nothing here changes the game or the patcher. An executable is mapped into unicorn ALONE,
with no patcher DLL, and only read:

* the B200 core executable (VF2_B200_CORE_EXE), through tests/b200_history_scenarios.py's HistoryWorld with every
  address from runtime/tools/gen_b200_history_sites.py: CVillager::Impregnate (whole, entered at its first
  instruction) and the physiology pass's delivery block (theRealtimeManager::UpdateAll's call, then the pass's own
  delivery code), with that harness's stand-ins. GetMatriarch / GetPatriarch inside Impregnate are stand-ins here that
  answer as the stock scan does (the first villager at home of that sex, else null); B200's own accessors are run
  alone in test_b200_accessors_for_a_same_sex_couple;
* the retail executable (VF2_VANILLA_EXE), with the retail addresses of the step-0 research: the conception step's
  own Impregnate call (0x49F607..0x49F625: ebx the carrier, edi the partner, the exe's own "Joey"), Impregnate
  0x495360 whole, the delivery block 0x49BC47..0x49BED1 in the physiology pass's own frame, the REAL GetMatriarch
  0x498D40 / GetPatriarch 0x498DB0, AddOffspring 0x490360, FindEmptySlot 0x499550, and the copy of the parents into
  the baby that CVillager::Init does (0x495F3A..0x495F94), run on the arguments Impregnate gave SpawnPeepFull.

Every retail finding must be proved again on B200 (the main PC): the B200 tests skip without VF2_B200_CORE_EXE.

One pregnancy per house (the last tests): with Revive, a revived wife could become pregnant while another woman in the
house was already expecting, and the first baby never arrived. The fix is generated code of the executable build; its
source is checked here, and the tests that run it need an executable built from this branch (VF2_REVIVE_EXE).
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

import pytest

pytest.importorskip("pefile")
pytest.importorskip("unicorn")

import pefile  # noqa: E402
from unicorn import (UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_FETCH_UNMAPPED, UC_HOOK_MEM_READ,  # noqa: E402
                     UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED, UC_MODE_32, Uc)
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,  # noqa: E402
                               UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "runtime" / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import b200_history_sites as S  # noqa: E402
import b200_time_emu as T  # noqa: E402

MALE, FEMALE = 0, 1
INVALID = 0xFFFFFFFF
STRIDE = S.VILLAGER_STRIDE
CAREER = 0x6B8C                      # CVillagerSkills: the career (-1 none)
FERTILITY = 0x6B40                   # Impregnate's twin bonus reads it
AGE_DONE = 0x6AFC                    # the age the upkeep has processed: Impregnate copies it into +6B18h
# the baby's parent fields (docs/vf2-save-format.md, CVillagerBio +34h.. at villager +6A54h; Init's arguments 4..9)
FATHER_NAME, MOTHER_NAME = 0x6A88, 0x6AA2
FATHER_HEAD, FATHER_BODY, MOTHER_HEAD, MOTHER_BODY = 0x6ABC, 0x6AC0, 0x6AC4, 0x6AC8


def s32(v):
    return struct.unpack("<i", struct.pack("<I", v & 0xFFFFFFFF))[0]


def inside(eip, span):
    return span[0] <= eip < span[1]


class ExeOnlyEmu(T.Emu):
    """tests/b200_time_emu.py's Emu with the executable alone: no DLL is mapped and no byte of the game changes."""

    def __init__(self, exe_path):
        self.delta, self.base = 0, T.LINK_BASE
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.heap_next = T.HEAP_BASE
        self.calls, self.seams, self.thunks, self.imports, self.dyn_procs, self.modules = [], {}, {}, {}, {}, {}
        self.exe, self.dll = pefile.PE(str(exe_path)), None
        self._map_image(self.exe, self.base, 0)
        self.uc.mem_map(T.HEAP_BASE, T.HEAP_SIZE)
        self.uc.mem_map(T.STACK_BASE, T.STACK_SIZE)
        self.uc.mem_map(T.TEB_BASE, T.PAGE)
        self.uc.mem_map(T.THUNK_BASE, 0x2000)
        self.uc.mem_write(T.THUNK_BASE, b"\xC3" * 0x2000)
        self._set_fs(T.TEB_BASE)
        self.uc.mem_write(T.TEB_BASE, struct.pack("<I", 0xFFFFFFFF))
        self.uc.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED | UC_HOOK_MEM_FETCH_UNMAPPED,
                         self._unmapped)
        self.uc.hook_add(UC_HOOK_CODE, self._thunk_hook, begin=T.THUNK_BASE, end=T.THUNK_BASE + 0x1FFF)
        self.sp_top = T.STACK_BASE + T.STACK_SIZE - 0x1000


def watch_sex(world):
    """Every read of a villager's sex (+6A58h): (eip, slot) in world.sex_reads."""
    first = world.villager(0)
    world.sex_reads = []

    def on_read(uc, access, address, size, value, user):
        off = (address - first) % STRIDE
        if off <= S.VILLAGER_GENDER + 3 and off + size > S.VILLAGER_GENDER:
            world.sex_reads.append((uc.reg_read(UC_X86_REG_EIP), (address - first) // STRIDE))
    world.e.uc.hook_add(UC_HOOK_MEM_READ, on_read, begin=first, end=first + 30 * STRIDE - 1)


# ===================================================================== retail (VF2_VANILLA_EXE)
class Retail:
    GAME_STATE, GAME_STATE_SIZE = 0x558FC0, 0x261FC
    TREE, MANAGER = 0x5ACFC8, 0x5B9F58
    IMPREGNATE = (0x495360, 0x495634)
    DELIVERY = (0x49BC47, 0x49BED1)
    GET_MATRIARCH, GET_PATRIARCH = (0x498D40, 0x498DA1), (0x498DB0, 0x498E11)
    ADD_OFFSPRING_SEX_READ = 0x4903BA          # AddOffspring: the new child's sex into its tree entry
    CONCEPTION_CALL = (0x49F607, 0x49F625)     # ProcessCurrentPlan: Impregnate(ebx = mother, 1, "Joey", edi's looks)
    STEP, STEP_GIVES_UP = 0x49F5A1, 0x49F946   # the same step from its GetMatriarch / GetPatriarch calls
    INIT_PARENTS = (0x495F3A, 0x495F94)        # CVillager::Init: the parents' names and looks into the new villager
    FIND_EMPTY_SLOT = 0x499550
    SEAMS = {                                  # address: (what it is, bytes popped)
        0x42AC20: "theGameState::Get (ret)",
        0x403F70: "ldwGameState::GetRandom (cdecl)",
        0x403FF0: "GetSecondsFromGameStart (ret)",
        0x49B7A0: "the gender chooser (ret)",
        0x49ACC0: "SpawnPeepFull (ret 30h)",
        0x49AD30: "the twin spawn (ret 4)",
        0x4B5300: "the achievement counter (ret 8)",
        0x490140: "UpdatePeepRecord (ret 4)",
        0x4958A0: "the baby behavior after a delivery (ret 4)",
        0x4A0810: "CVillagerState::ChanceOfPregnancy (ret 0Ch): yes",
    }


class RetailWorld:
    """The retail executable alone, with the game state, the villagers and the stand-ins listed in Retail.SEAMS."""

    find_empty_slot_proved = True

    def __init__(self, exe):
        self.e = e = ExeOnlyEmu(exe)
        self.code_before = [(e.base + sec.VirtualAddress, e.read(e.base + sec.VirtualAddress, sec.SizeOfRawData))
                            for sec in e.exe.sections if sec.Characteristics & 0x20000000]
        self.state = e.alloc(Retail.GAME_STATE_SIZE)
        e.w32(Retail.GAME_STATE, self.state)
        for k in range(3):
            e.w32(self.state + S.GAME_STATE_RESERVED_BABY + 4 * k, INVALID)
        e.w32(self.state + 0x25B18, 10)                     # normal speed (the delivery reads it)
        for slot in range(30):
            e.w32(self.villager(slot) + S.VILLAGER_SLOT, slot)
        self.rolls, self.spawned, self.spawn_args = [], [], {}
        self._seams()
        watch_sex(self)

        def gives_up(uc, address, size, user):
            uc.emu_stop()
        e.uc.hook_add(UC_HOOK_CODE, gives_up, begin=Retail.STEP_GIVES_UP, end=Retail.STEP_GIVES_UP)

    def _seams(self):
        e = self.e
        e.seam_live(0x42AC20, lambda emu: (self.state, 0))
        e.seam_live(0x403F70, lambda emu: (self.rolls.pop(0) if self.rolls else 0, 0))
        e.seam_live(0x403FF0, lambda emu: (50_000_000, 0))
        e.seam_live(0x49B7A0, lambda emu: (INVALID, 0))
        e.seam_live(0x49ACC0, self._spawn(0x30))
        e.seam_live(0x49AD30, self._spawn(4))
        e.seam_live(0x4B5300, lambda emu: (0, 8))
        e.seam_live(0x490140, lambda emu: (0, 4))
        e.seam_live(0x4958A0, lambda emu: (0, 4))
        e.seam_live(0x4A0810, lambda emu: (1, 0xC))

    def _spawn(self, pop):
        def fn(emu):
            reserved = set(self.reserved())
            for slot in range(30):
                if not self.active(slot) and slot not in reserved and slot not in self.spawned:
                    self.set_person(slot, f"Baby{slot}", slot % 2, years=0, career=-1)
                    self.spawned.append(slot)
                    if pop == 0x30:
                        self.spawn_args[slot] = [emu.arg(k) for k in range(12)]
                    return slot, pop
            return INVALID, pop
        return fn

    # ------------------------------------------------------------------ the house
    def villager(self, slot):
        return Retail.MANAGER + S.VILLAGER_ARRAY_OFFSET + slot * STRIDE

    def set_person(self, slot, name, sex, years=26, head=3, body=4, career=3):
        e, v = self.e, self.villager(slot)
        e.write(v + S.VILLAGER_NAME, name.encode("ascii")[:24].ljust(25, b"\0"))
        e.w32(v + S.VILLAGER_GENDER, sex)
        e.w32(v + S.VILLAGER_HEAD, head)
        e.w32(v + S.VILLAGER_BODY, body)
        e.w32(v + S.VILLAGER_AGE, years * 20)
        e.w32(v + AGE_DONE, years * 20)
        e.w32(v + S.VILLAGER_HEALTH, 90)
        e.w32(v + S.VILLAGER_CAUSE, INVALID)
        e.w32(v + CAREER, career)
        e.w32(v + FERTILITY, 0)
        e.write(v + S.VILLAGER_ACTIVE, b"\1")
        e.write(v + S.VILLAGER_LEFT_HOME, b"\0")

    def couple(self, a, sex_a, b, sex_b):
        """Two grown-ups at home with careers, the first generation of the Family Tree begun (no child yet)."""
        self.set_person(0, a, sex_a, 26, head=3, body=4)
        self.set_person(1, b, sex_b, 27, head=7, body=8)
        self.e.w32(Retail.TREE + 4, 1)

    def record(self):
        return Retail.TREE + S.FAMILY_RECORD_SIZE - S.FAMILY_RECORD_BASE

    def children(self):
        n = s32(self.e.r32(self.record() + S.RECORD_CHILD_COUNT))
        return [s32(self.e.r32(self.record() + S.RECORD_CHILDREN + k * S.PEEP_RECORD_SIZE + S.PEEP_SLOT))
                for k in range(n)]

    def reserved(self):
        return tuple(s32(self.e.r32(self.state + S.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3))

    def conceived_at(self, slot):
        return s32(self.e.r32(self.villager(slot) + S.VILLAGER_PREGNANT))

    def carried(self, slot):
        return s32(self.e.r32(self.villager(slot) + S.VILLAGER_CARRIED))

    def active(self, slot):
        return self.e.read(self.villager(slot) + S.VILLAGER_ACTIVE, 1)[0]

    def living(self, slot):
        v = self.villager(slot)
        return (self.active(slot) and not self.e.read(v + S.VILLAGER_LEFT_HOME, 1)[0]
                and s32(self.e.r32(v + S.VILLAGER_HEALTH)) > 0)

    # ------------------------------------------------------------------ the game's own code
    def run(self, start, until, **regs):
        e = self.e
        e.setreg(UC_X86_REG_ESP, e.sp_top)
        names = {"eax": UC_X86_REG_EAX, "ebx": UC_X86_REG_EBX, "ecx": UC_X86_REG_ECX, "esi": UC_X86_REG_ESI,
                 "edi": UC_X86_REG_EDI, "ebp": UC_X86_REG_EBP}
        for k, v in regs.items():
            e.setreg(names[k], v)
        e.uc.emu_start(start, until)
        return e.reg(UC_X86_REG_EIP)

    def carry(self, carrier, partner, rolls=(99, 99)):
        """The conception step's own Impregnate call: ecx = ebx = the carrier, the partner's head and body from edi,
        the executable's own "Joey". Returns Impregnate's answer (al)."""
        self.rolls, self.spawned = list(rolls), []
        assert self.run(*Retail.CONCEPTION_CALL, ebx=self.villager(carrier), edi=self.villager(partner)) \
            == Retail.CONCEPTION_CALL[1]
        return self.e.reg(UC_X86_REG_EAX) & 0xFF

    def deliver_all(self, age_on=21):
        """The physiology pass's delivery block for every living villager expecting, in slot order, in the pass's own
        frame ([esp+10h] theGameState, [esp+18h] the manager, esi = villager + 1BB88h). `age_on`: the processed age
        moves past conception + 20, so the delivery is due."""
        e = self.e
        queue = [s for s in range(30) if self.conceived_at(s) and self.living(s)]
        for slot in queue:
            v = self.villager(slot)
            e.w32(v + AGE_DONE, self.conceived_at(slot) + age_on)
            frame = e.sp_top - 0x800
            e.w32(frame + 0x10, self.state)
            e.w32(frame + 0x18, Retail.MANAGER)
            e.setreg(UC_X86_REG_ESP, frame)
            e.setreg(UC_X86_REG_ESI, v + S.VILLAGER_LEFT_HOME)
            e.uc.emu_start(Retail.DELIVERY[0], Retail.DELIVERY[1])
            assert e.reg(UC_X86_REG_EIP) == Retail.DELIVERY[1] and e.reg(UC_X86_REG_ESP) == frame

    def parent_fields(self, baby):
        """CVillager::Init's own copy of the parents (0x495F3A..0x495F94), run with the arguments Impregnate passed
        SpawnPeepFull for this baby (SpawnPeepFull passes its twelve arguments on to Init unchanged)."""
        e = self.e
        frame = e.sp_top - 0x800
        for k, a in enumerate(self.spawn_args[baby]):
            e.w32(frame + 0x24 + 4 * k, a)
        e.setreg(UC_X86_REG_ESP, frame)
        e.setreg(UC_X86_REG_EBX, 0)
        e.setreg(UC_X86_REG_ESI, self.villager(baby))
        e.uc.emu_start(*Retail.INIT_PARENTS)
        assert e.reg(UC_X86_REG_EIP) == Retail.INIT_PARENTS[1]
        return read_parent_fields(self, baby)

    def find_empty_slot(self):
        return s32(self.e.call(Retail.FIND_EMPTY_SLOT, (), ecx=Retail.MANAGER))

    def impregnate_span(self):
        return Retail.IMPREGNATE

    def delivery_span(self):
        return Retail.DELIVERY

    def accessor_reads(self, eip):
        return inside(eip, Retail.GET_MATRIARCH) or inside(eip, Retail.GET_PATRIARCH)

    def changed_code(self):
        return any(self.e.read(base, len(was)) != was for base, was in self.code_before)


def read_parent_fields(world, baby):
    e, v = world.e, world.villager(baby)
    return {"father": e.read(v + FATHER_NAME, 25).split(b"\0")[0].decode("latin-1"),
            "father head": s32(e.r32(v + FATHER_HEAD)), "father body": s32(e.r32(v + FATHER_BODY)),
            "mother": e.read(v + MOTHER_NAME, 25).split(b"\0")[0].decode("latin-1"),
            "mother head": s32(e.r32(v + MOTHER_HEAD)), "mother body": s32(e.r32(v + MOTHER_BODY))}


# ===================================================================== B200 (VF2_B200_CORE_EXE)
def b200_world_class():
    import b200_history_scenarios as H

    class B200World(H.HistoryWorld):
        """B200's HistoryWorld (tests/b200_history_scenarios.py) with the executable alone: its game state, villagers
        and stand-ins, no DLL and no install."""

        find_empty_slot_proved = False

        def __init__(self, exe):             # not HistoryWorld's: that one maps and installs a DLL
            self.exe_path, self.dll_path = exe, None
            self.e = ExeOnlyEmu(exe)
            self.seam_fns, self.delta = {}, 0
            self.model, self.sites, self.pin_locs, self.strings_table = H.proved(exe)
            self.pins = {p.name: self.pin_locs[i] for i, p in enumerate(S.PINS)}
            self.rolls, self.spawned, self.calls, self.loads, self.saves = [], [], [], [], []
            self.load_result, self.on_load, self.game_seconds = 1, None, None
            self.code_before = self._code()
            self.strings, self.writes, self.spawn_args = {}, [], {}
            self._game_state()
            self._villagers()
            self._seams()
            watch_sex(self)

        def couple(self, a, sex_a, b, sex_b):
            """The founder adopted (StartFamilyTree), then the dating scene's accepted marriage (UpdateParents)."""
            self.household((a, sex_a, 520), (b, sex_b, 540))
            self.e.w32(self.villager(1) + S.VILLAGER_HEAD, 7)
            self.e.w32(self.villager(1) + S.VILLAGER_BODY, 8)
            self.set_active(1, 0)
            self.new_family(0)
            self.set_active(1, 1)
            self.marry(0, 1)

        def _stock_scan(self, sex):
            for slot in range(30):
                v = self.villager(slot)
                if (self.active(slot) and not self.e.read(v + S.VILLAGER_LEFT_HOME, 1)[0]
                        and s32(self.e.r32(v + S.VILLAGER_HEALTH)) > 0
                        and self.e.r32(v + S.VILLAGER_GENDER) == sex and self.e.r32(v + S.VILLAGER_AGE) >= 360):
                    return v
            return 0

        def carry(self, carrier, partner, rolls=(99,)):
            """B200's real CVillager::Impregnate, entered at its first instruction: ecx = the carrier, the partner's
            head and body, "Joey" (what both of the game's callers pass)."""
            return self.call_impregnate(self.s("V_IMPREGNATE"), carrier, partner, rolls)

        def call_impregnate(self, function, carrier, partner, rolls=(99,)):
            """`function` (Impregnate, or a wrapper with its arguments: fastcall, edx unused) with Impregnate's
            stand-ins ready; returns its answer (al)."""
            e = self.e
            self.seam_impregnate(carrier, partner)
            imp = self.p("v_impregnate")
            self.seam(self.call_target(imp + 0x24), lambda emu: (self._stock_scan(FEMALE), 0))   # GetMatriarch
            self.seam(self.call_target(imp + 0x31), lambda emu: (self._stock_scan(MALE), 0))     # GetPatriarch
            self.seam(self.call_target(imp + 0x14D), self._spawn(48))
            self.seam(self.call_target(imp + 0x219), self._spawn(4))
            self.rolls, self.spawned = list(rolls), []
            name = e.alloc(32)
            e.write(name, b"Joey\0")
            pv = self.villager(partner)
            return e.call(function, (1, name, e.r32(pv + S.VILLAGER_HEAD), e.r32(pv + S.VILLAGER_BODY), 0),
                          ecx=self.villager(carrier), edx=0) & 0xFF

        def _spawn(self, pop):
            def fn(emu):
                reserved = set(self.reserved())
                for slot in range(30):
                    if not self.active(slot) and slot not in reserved and slot not in self.spawned:
                        self.set_villager(slot, f"Baby {slot}", slot % 2, active=0, age=0)
                        self.spawned.append(slot)
                        if pop == 48:
                            self.spawn_args[slot] = [emu.arg(k) for k in range(12)]
                        return slot, pop
                return INVALID, pop
            return fn

        def deliver_all(self, age_on=21):
            """HistoryWorld.deliver for every villager expecting, in slot order (its own hooks are added and removed
            each time: the code they watch is translated again so they fire)."""
            phys = self.s("VM_PHYSIOLOGY")
            for slot in [s for s in range(30) if self.conceived_at(s) and self.active(s)]:
                self.e.uc.ctl_remove_cache(phys, phys + S.PHYSIOLOGY_SPAN)
                self.deliver(slot)

        def parent_fields(self, baby):
            """What Impregnate passed SpawnPeepFull for the baby, by the meaning of Init's arguments (Init's copy is
            not pinned on B200): parent 1 name and looks (the father fields), parent 2 (the mother fields)."""
            a = self.spawn_args[baby]
            return {"father": self.e.cstr(a[3]), "father head": s32(a[6]), "father body": s32(a[5]),
                    "mother": self.e.cstr(a[4]), "mother head": s32(a[8]), "mother body": s32(a[7])}

        def children(self):
            n = s32(self.e.r32(self.record() + S.RECORD_CHILD_COUNT))
            return [s32(self.e.r32(self.record() + S.RECORD_CHILDREN + k * S.PEEP_RECORD_SIZE + S.PEEP_SLOT))
                    for k in range(n)]

        def reserved(self):
            return tuple(s32(self.e.r32(self.state + S.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3))

        def conceived_at(self, slot):
            return s32(self.e.r32(self.villager(slot) + S.VILLAGER_PREGNANT))

        def carried(self, slot):
            return s32(self.e.r32(self.villager(slot) + S.VILLAGER_CARRIED))

        def impregnate_span(self):
            return self.p("v_impregnate"), self.p("v_impregnate_tail") + 0x17

        def delivery_span(self):
            return self.s("VM_BIRTH") - 0xC, self.s("VM_BIRTH_END") + 0x1B

        def accessor_reads(self, eip):
            return False                                 # stand-ins here: they read nothing

    return B200World


# ===================================================================== the worlds
def retail_exe():
    path = os.environ.get("VF2_VANILLA_EXE")
    if not path or not Path(path).is_file():
        pytest.skip("set VF2_VANILLA_EXE to the retail Virtual Families 2.exe")
    return path


def b200_exe():
    path = os.environ.get("VF2_B200_CORE_EXE")
    if not path or not Path(path).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return path


def make(kind):
    if kind == "retail":
        return RetailWorld(retail_exe())
    return b200_world_class()(b200_exe())


KINDS = ["retail", "b200"]
COUPLES = {
    # name: (slot 0, slot 1, the carrier's slot)
    "a man carries a woman's baby": (("Ben", MALE), ("Ana", FEMALE), 0),
    "two men": (("Ben", MALE), ("Dan", MALE), 1),
    "two women": (("Ana", FEMALE), ("Eve", FEMALE), 1),
}


@pytest.mark.parametrize("case", list(COUPLES))
@pytest.mark.parametrize("kind", KINDS)
def test_any_carrier_conceives_and_delivers(kind, case):
    """Impregnate answers 1 for any carrier: their pregnancy field is set, one baby carried, the baby's place reserved
    (slot, -1, -1) and the baby hidden in it (inactive) and in the Family Tree. The delivery then shows the baby and
    clears the pregnancy and the reserved places."""
    (a, sa), (b, sb), carrier = COUPLES[case]
    w = make(kind)
    w.couple(a, sa, b, sb)
    partner = 1 - carrier
    assert w.carry(carrier, partner) == 1
    assert w.conceived_at(carrier) != 0 and w.carried(carrier) == 1 and w.conceived_at(partner) == 0
    baby = w.reserved()[0]
    assert baby not in (0, 1, -1) and w.reserved() == (baby, -1, -1)
    assert w.active(baby) == 0, "the baby waits hidden in its reserved place"
    assert w.children() == [baby]
    assert s32(w.e.r32(w.villager(carrier) + S.VILLAGER_FATHER_HEAD)) == (7 if partner == 1 else 3), "partner's head"
    w.deliver_all()
    assert w.active(baby) == 1, "the delivery shows the baby"
    assert w.conceived_at(carrier) == 0 and w.carried(carrier) == 0 and w.reserved() == (-1, -1, -1)
    assert w.children() == [baby] and not w.changed_code()


def test_retail_nothing_is_delivered_before_term():
    w = make("retail")
    w.couple("Ben", MALE, "Ana", FEMALE)
    assert w.carry(0, 1) == 1
    baby = w.reserved()[0]
    w.deliver_all(age_on=5)
    assert w.active(baby) == 0 and w.conceived_at(0) != 0 and w.reserved() == (baby, -1, -1)


@pytest.mark.parametrize("case", list(COUPLES))
@pytest.mark.parametrize("kind", KINDS)
def test_impregnate_and_the_delivery_never_read_a_sex(kind, case):
    """No instruction of Impregnate or of the delivery block reads any villager's sex (+6A58h). The other sex reads
    while they run are inside GetMatriarch / GetPatriarch (retail: the real ones; they choose a woman / a man and
    answer null when there is none, and both callers null-check the answer) and AddOffspring's copy of the BABY's own
    sex into its Family Tree entry; never the carrier's or the partner's outside the two accessors."""
    (a, sa), (b, sb), carrier = COUPLES[case]
    w = make(kind)
    w.couple(a, sa, b, sb)
    w.sex_reads.clear()
    assert w.carry(carrier, 1 - carrier) == 1
    w.deliver_all()
    baby = w.children()[0]
    assert w.active(baby) == 1
    spans = (w.impregnate_span(), w.delivery_span())
    assert [(hex(eip), slot) for eip, slot in w.sex_reads if any(inside(eip, sp) for sp in spans)] == []
    others = [(hex(eip), slot) for eip, slot in w.sex_reads if not w.accessor_reads(eip)]
    assert all(slot == baby for _eip, slot in others), others
    if kind == "retail":
        assert others == [(hex(Retail.ADD_OFFSPRING_SEX_READ), baby)], others
        assert any(w.accessor_reads(eip) for eip, _slot in w.sex_reads), "the watch sees the accessors' reads"


def test_retail_accessors_answer_null_for_a_missing_sex():
    w = make("retail")
    w.couple("Ben", MALE, "Dan", MALE)
    assert w.e.call(Retail.GET_MATRIARCH[0], (), ecx=Retail.MANAGER) == 0
    assert w.e.call(Retail.GET_PATRIARCH[0], (), ecx=Retail.MANAGER) == w.villager(0)
    w = make("retail")
    w.couple("Ana", FEMALE, "Eve", FEMALE)
    assert w.e.call(Retail.GET_PATRIARCH[0], (), ecx=Retail.MANAGER) == 0
    assert w.e.call(Retail.GET_MATRIARCH[0], (), ecx=Retail.MANAGER) == w.villager(0)


@pytest.mark.parametrize("sexes", [(MALE, MALE), (FEMALE, FEMALE)])
def test_b200_accessors_for_a_same_sex_couple(sexes):
    """B200's own GetMatriarch / GetPatriarch (the calls at Impregnate +24h / +31h), for a married same-sex couple with
    careers. Retail answers null for the missing sex; B200 links VF2ResolveMissingMatriarch / ...Patriarch into
    their null path (the other spouse of a married pair). Whatever B200 answers must be null or one of the couple,
    never anybody else: Impregnate and the delivery read the answer only for the twin bonus and the next baby's wait."""
    w = make("b200")
    w.couple("Ben" if sexes[0] == MALE else "Ana", sexes[0], "Dan" if sexes[1] == MALE else "Eve", sexes[1])
    for slot in (0, 1):
        w.e.w32(w.villager(slot) + CAREER, 3)
    imp = w.p("v_impregnate")
    for off in (0x24, 0x31):
        got = w.e.call(w.call_target(imp + off), (), ecx=w.manager())
        assert got in (0, w.villager(0), w.villager(1)), hex(got)


PARENT_CASES = {
    # the carrier's own fields go to the mother fields, the partner's looks to the father fields under "Joey"
    "a man carries a woman's baby": (("Ben", MALE), ("Ana", FEMALE), 0),
    "two women, one carries": (("Ana", FEMALE), ("Eve", FEMALE), 1),
}


@pytest.mark.parametrize("case", list(PARENT_CASES))
@pytest.mark.parametrize("kind", KINDS)
def test_the_babys_mother_fields_are_the_carriers(kind, case):
    """DOCUMENTS TODAY'S BEHAVIOR (the bug a later father/mother swap must fix): Impregnate gives SpawnPeepFull
    parent 1 = the name it is given ("Joey") with the partner's head and body, and parent 2 = the CARRIER's own name,
    head and body; Init stores them as the baby's father and mother fields, which DrawDetailVillagerParents shows.
    A man who carries is therefore the baby's MOTHER in its Details. A woman who carries in a same-sex couple is
    already right (mother = her; father fields = her partner's looks under "Joey"): no swap there."""
    (a, sa), (b, sb), carrier = PARENT_CASES[case]
    w = make(kind)
    w.couple(a, sa, b, sb)
    partner = 1 - carrier
    assert w.carry(carrier, partner) == 1
    baby = w.reserved()[0]
    names = {0: a, 1: b}
    looks = {0: (3, 4), 1: (7, 8)}
    assert w.parent_fields(baby) == {
        "father": "Joey", "father head": looks[partner][0], "father body": looks[partner][1],
        "mother": names[carrier], "mother head": looks[carrier][0], "mother body": looks[carrier][1]}


@pytest.mark.parametrize("kind", KINDS)
def test_a_second_pregnancy_in_the_house_hides_the_first_baby_for_good(kind):
    """TODAY'S GAME BEHAVIOR (the corruption a later guard must prevent): theGameState keeps ONE list of reserved baby
    places (+25AB0h/B4h/B8h), and Impregnate overwrites it without looking (retail 0x4954C3..0x4954CF). Ana conceives,
    then Ben conceives while she is still expecting: the list holds only Ben's baby. Ana's delivery, first, shows BEN's
    baby; Ben's finds the list empty; Ana's own baby stays hidden for good, still a child in the Family Tree, and
    (retail) FindEmptySlot hands its place to the next newcomer."""
    w = make(kind)
    w.couple("Ana", FEMALE, "Ben", MALE)
    assert w.carry(0, 1) == 1
    anas = w.reserved()[0]
    assert w.reserved() == (anas, -1, -1) and w.active(anas) == 0
    assert w.carry(1, 0) == 1                                 # a second pregnancy while Ana is expecting
    bens = w.reserved()[0]
    assert bens != anas and w.reserved() == (bens, -1, -1), "the second Impregnate overwrote the list"
    assert w.children() == [anas, bens]
    w.deliver_all()                                           # slot 0 (Ana), then slot 1 (Ben)
    assert w.conceived_at(0) == 0 and w.conceived_at(1) == 0 and w.reserved() == (-1, -1, -1)
    assert w.active(bens) == 1
    assert w.active(anas) == 0, "Ana's baby is never shown"
    assert anas in w.children(), "... yet it is still a child of the family"
    if w.find_empty_slot_proved:
        assert w.find_empty_slot() == anas, "... and its place is handed out again"


# ===================================================================== one pregnancy per house
# With Revive, a revived wife could become pregnant while another woman in the house was already expecting, and the
# first baby never arrived. Fixed in the executable build (work/patch_mobile_furniture_pack.py): VF2SomeoneExpecting,
# asked by the two calls that start a pregnancy, ProcessCurrentPlan's Impregnate (VF2ImpregnateAndClearForce) and
# theMainScene::TryToMakeBaby's entry trampoline (VF2SkipTryToMakeBaby).
GEN = ROOT / "work" / "patch_mobile_furniture_pack.py"


def generated_function(name):
    """The body of one generated C++ function, from its signature to the first line that is a lone `}`."""
    source = GEN.read_text(encoding="utf-8")
    start = source.index(name)
    end = source.index("\n}\n", start)
    return source[start:end + 2]


def test_the_guard_reads_the_proved_villager_fields():
    """VF2SomeoneExpecting: every household villager (the manager's array: offset, stride and count as proved for the
    Family History DLL) that is active, alive and has the pregnancy field set. Not inlined, so the Impregnate wrapper
    keeps its call of Impregnate near its start."""
    body = generated_function("static __declspec(noinline) bool VF2SomeoneExpecting()")
    by_index = generated_function("static CVillager *VF2VillagerByIndex(int index)")
    assert f"{S.VILLAGER_ARRAY_OFFSET:#X}".replace("0X", "0x") in by_index
    assert f"index * {S.VILLAGER_STRIDE:#X}".replace("0X", "0x") in by_index
    assert "index < 30" in body and "VF2VillagerByIndex(index)" in body
    for field, test in ((S.VILLAGER_ACTIVE, "raw[0x1BB84] != 0"), (S.VILLAGER_HEALTH, "(raw + 0x6B00) > 0"),
                        (S.VILLAGER_PREGNANT, "(raw + 0x6B18) != 0")):
        assert f"{field:#X}".replace("0X", "0x") in test and test in body, test
    assert "0x1BB88" not in body, "left home or not, an expecting villager counts"


def test_both_calls_that_start_a_pregnancy_ask_the_guard():
    """ProcessCurrentPlan's Impregnate call goes to VF2ImpregnateAndClearForce, which calls Impregnate only when nobody
    is expecting (else false: the step's own failed-Impregnate exit, the no-mother one). TryToMakeBaby's entry
    trampoline calls VF2SkipTryToMakeBaby, which also leaves while anybody is expecting. The private-time label keeps
    reading the same-sex rule alone."""
    wrapper = generated_function('extern "C" bool __fastcall VF2ImpregnateAndClearForce(')
    assert "bool succeeded = !VF2SomeoneExpecting() && villager->Impregnate(" in wrapper
    skip = generated_function('extern "C" bool __cdecl VF2SkipTryToMakeBaby()')
    assert "return VF2SomeoneExpecting() || VF2SkipSameSexTryToMakeBaby();" in skip
    same_sex = generated_function('extern "C" bool __cdecl VF2SkipSameSexTryToMakeBaby()')
    assert "VF2SomeoneExpecting" not in same_sex
    source = GEN.read_text(encoding="utf-8")
    assert 'TRY_TO_MAKE_BABY_SKIP_HELPER_SYMBOL = "_VF2SkipTryToMakeBaby"' in source
    assert "try_helper = obj.append_undefined_symbol(TRY_TO_MAKE_BABY_SKIP_HELPER_SYMBOL)" in source
    assert "if (!VF2SkipSameSexTryToMakeBaby()) return;" in source          # the label


def second_wife_house():
    """The house Revive a Family Member (B200) makes when a spouse who died childless comes back after the partner
    remarried: Ben (slot 0) married to Ana (slot 4), who is expecting; Cat, revived WITH HER CAREER (docs/revive.md),
    lives in the house in a place before Ana's (slot 2). Retail: the game's own step and accessors run on that
    state."""
    w = make("retail")
    w.set_person(0, "Ben", MALE, 27, head=7, body=8)
    w.set_person(4, "Ana", FEMALE, 25)
    w.e.w32(Retail.TREE + 4, 1)
    assert w.carry(4, 0) == 1
    anas = w.reserved()[0]
    assert anas == 1, anas
    w.set_person(2, "Cat", FEMALE, 26, head=5, body=6)
    return w, 2, anas


def test_retail_the_step_chooses_a_second_woman_while_another_expects():
    """Why the guard is needed, in the unpatched game's own code: the conception step (ProcessCurrentPlan, 0x49F5A1)
    takes the mother from GetMatriarch: the first woman at home with a career, so Cat, although Ana is expecting; the
    step goes on to its Impregnate call (0x49F620) with no check of the house. The checks before the step (the drop
    pairing, StartEmbrace's refusals, TryToMakeBaby's same-sex skip) look at the couple only. Impregnate has this one
    caller in retail; the patched build answers false there (VF2ImpregnateAndClearForce): the step's exit for a failed
    Impregnate is its no-mother exit (0x49F627 -> 0x49F946, as 0x49F5C3 / 0x49F5CB)."""
    w, cat, _anas = second_wife_house()
    plan = w.e.alloc(0x80)
    stop = w.run(Retail.STEP, Retail.CONCEPTION_CALL[0] + 0x19, ebx=plan, ebp=w.villager(cat))
    assert stop == Retail.CONCEPTION_CALL[0] + 0x19, hex(stop)      # at `call Impregnate`, not given up
    assert w.e.reg(UC_X86_REG_ECX) == w.villager(cat), "the step's mother is Cat"
    assert w.conceived_at(4) != 0, "while Ana is expecting"
    assert w.e.read(Retail.CONCEPTION_CALL[0] + 0x1E, 4) == bytes.fromhex("84C00F84"), "test al, al; je"
    assert Retail.CONCEPTION_CALL[0] + 0x20 + 6 + s32(w.e.r32(Retail.CONCEPTION_CALL[0] + 0x22)) \
        == Retail.STEP_GIVES_UP


# ---------------------------------------------------------------- the build from this branch (the main PC)
PLAN_CONCEIVE = bytes.fromhex("0F84CC0000006A00FFB3846A00008BCFFFB3806A0000680C1650006A01E842D9FEFF84C00F8495000000")
PLAN_CONCEIVE_WILD = {2, 3, 4, 5, 23, 24, 25, 26, 30, 31, 32, 33, 38, 39, 40, 41}   # jcc, "Joey", call, jcc
PLAN_CONCEIVE_CALL = 0x1D                    # runtime/b200_skin_sites.py vp_conceive
TRY_TRAMPOLINE = bytes.fromhex("558BEC83EC08535689 4DFC E800000000 84C07402C9C3E9".replace(" ", ""))
TRY_TRAMPOLINE_WILD = {12, 13, 14, 15}


def guard_exe():
    path = os.environ.get("VF2_REVIVE_EXE")
    if not path or not Path(path).is_file():
        pytest.skip("VF2_REVIVE_EXE is not set to an executable built from this branch")
    return path


def find_once(exe, pattern, wild):
    import gen_b200_history_sites as G
    hits = G.find_all(exe.executable(), pattern, bytes(1 if k in wild else 0 for k in range(len(pattern))))
    assert len(hits) == 1, [hex(h) for h in hits]
    return hits[0]


class GuardHouse:
    """The built executable alone (B200World), with the two generated entry points of the guard found in it: the
    Impregnate wrapper ProcessCurrentPlan calls (vp_conceive +1Dh, the call b200skin also follows) and the helper of
    TryToMakeBaby's entry trampoline (the generator's 27-byte cave)."""

    def __init__(self):
        import gen_b200_history_sites as G
        path = guard_exe()
        self.w = w = b200_world_class()(path)
        self.exe = exe = G.Exe(Path(path).read_bytes())
        self.impregnate = w.s("V_IMPREGNATE")
        self.plan_impregnate = G.call_target(exe, find_once(exe, PLAN_CONCEIVE, PLAN_CONCEIVE_WILD)
                                             + PLAN_CONCEIVE_CALL)
        self.skip_try = G.call_target(exe, find_once(exe, TRY_TRAMPOLINE, TRY_TRAMPOLINE_WILD) + 11)

    def house(self, expecting=True):
        """Ben (slot 0) married to Ana (slot 1); Ana conceives (B200's real Impregnate) unless `expecting` is False;
        then Cat, revived with her career, lives in slot 3. Returns Ana's baby's place or -1."""
        w = self.w
        w.couple("Ben", MALE, "Ana", FEMALE)
        anas = -1
        if expecting:
            assert w.carry(1, 0) == 1
            anas = w.reserved()[0]
            assert anas >= 0 and w.reserved() == (anas, -1, -1) and w.active(anas) == 0
        w.set_villager(3, "Cat", FEMALE, age=520, head=5, body=6)
        w.e.w32(w.villager(3) + CAREER, 3)
        return anas

    def try_plan(self, mother=3, father=0):
        """ProcessCurrentPlan's Impregnate call as the step makes it, with the mother GetMatriarch gave it."""
        return self.w.call_impregnate(self.plan_impregnate, mother, father)

    def skip_try_to_make_baby(self):
        return self.w.e.call(self.skip_try, ()) & 0xFF


def test_b200_the_plan_wrapper_still_reaches_impregnate_for_b200skin():
    """b200skin follows ProcessCurrentPlan's Impregnate call into a wrapper only when the wrapper calls Impregnate
    within its first 40h bytes, before any ret (runtime/tools/gen_b200_skin_sites.py reaches)."""
    import gen_b200_skin_sites as K
    g = GuardHouse()
    assert g.plan_impregnate != g.impregnate, "ProcessCurrentPlan's call goes to the generated wrapper"
    assert K.reaches(g.exe, g.plan_impregnate, g.impregnate)


def test_no_second_pregnancy_while_someone_in_the_house_is_expecting():
    """The revived late wife is not made pregnant while the current wife is expecting: the wrapper answers false
    without calling Impregnate (the step then takes its no-mother exit), Cat's pregnancy field stays 0 and the reserved
    list still holds Ana's baby. TryToMakeBaby leaves at its entry."""
    g = GuardHouse()
    anas = g.house()
    w = g.w
    assert g.try_plan() == 0
    assert w.conceived_at(3) == 0, "a second woman conceived while Ana expects"
    assert w.reserved() == (anas, -1, -1), "Ana's baby lost its reserved place"
    assert g.skip_try_to_make_baby() == 1


def test_the_expecting_wife_is_left_untouched():
    """Ana's pregnancy, her baby's place and her delivery are as before the try: the delivery shows HER baby and clears
    the list."""
    g = GuardHouse()
    anas = g.house()
    w = g.w
    before = (w.conceived_at(1), w.carried(1))
    assert g.try_plan() == 0 and g.skip_try_to_make_baby() == 1
    assert (w.conceived_at(1), w.carried(1)) == before and before[0] != 0 and before[1] == 1
    assert w.reserved() == (anas, -1, -1) and w.active(anas) == 0
    assert w.children() == [anas]
    w.deliver_all()
    assert w.active(anas) == 1, "Ana's baby is born"
    assert w.conceived_at(1) == 0 and w.reserved() == (-1, -1, -1) and w.conceived_at(3) == 0


def test_with_nobody_expecting_the_revived_wife_can_still_conceive():
    """Revive's revived wife can have a baby when nobody is expecting (docs/revive.md): the wrapper calls Impregnate
    as before, and TryToMakeBaby is not skipped for an opposite-sex couple."""
    g = GuardHouse()
    g.house(expecting=False)
    w = g.w
    assert g.skip_try_to_make_baby() == 0
    assert g.try_plan() == 1
    baby = w.reserved()[0]
    assert w.conceived_at(3) != 0 and baby >= 0 and w.reserved() == (baby, -1, -1)


def test_after_the_delivery_the_house_can_have_a_baby_again():
    g = GuardHouse()
    anas = g.house()
    w = g.w
    assert g.try_plan() == 0
    w.deliver_all()
    assert w.active(anas) == 1
    assert g.skip_try_to_make_baby() == 0 and g.try_plan() == 1 and w.conceived_at(3) != 0


def test_a_mother_who_died_expecting_does_not_stop_the_house_for_good():
    """A mother who dies expecting keeps her pregnancy field and the reserved list (only the delivery, which runs for
    the living, clears them): her babies are lost, in the game as before. Only the living count, so the house can have
    a baby again; a guard on the list alone would stop every later baby in the house."""
    g = GuardHouse()
    anas = g.house()
    w = g.w
    w.e.w32(w.villager(1) + S.VILLAGER_HEALTH, 0)
    w.set_active(1, 0)
    assert w.conceived_at(1) != 0 and w.reserved() == (anas, -1, -1)
    assert g.skip_try_to_make_baby() == 0 and g.try_plan() == 1 and w.conceived_at(3) != 0
