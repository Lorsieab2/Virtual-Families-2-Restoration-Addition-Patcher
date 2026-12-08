"""Last Names for the Maid and the Gardener (vf2lastnames_b200.dll; the site in runtime/b200_staff_sites.py).

The owner (2026-12-07): "and the maid and gardener should have last names too (random)".

Layers (nothing here starts the game):

* always: the DLL's staff header is a fresh render of the sites module; the DLL source keeps no game address for it;
* with a core executable (VF2_B200_CORE_EXE, any build the DLL resolves; VF2_B200_MATRIX_GLOB adds the matrix):
  SpawnTempWorkersDoing is found exactly once and its Init call calls a function that starts as CVillager::Init;
* with Visual Studio as well (VF2_VCVARS32): the REAL test DLL is installed in unicorn over the REAL executable and the
  game's own CVillagerManager::SpawnTempWorkersDoing runs (its GetRandom, Init and plan calls are seams; Init rolls a
  first name as SetRandomName does): the Maid and the Gardener get a last name from the pool that the family has
  not used, the same one on every visit, kept in the slot's Last Names record; the other temporary workers get none.
"""
from __future__ import annotations

import glob
import os
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "runtime"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_staff_sites as ST  # noqa: E402
import vf2_game_text as T  # noqa: E402
import vf2_last_names as L  # noqa: E402
from test_b200_last_names import (CORE_EXE, NAME, Family, _installed, _record_path, built,  # noqa: E402,F401
                                  core_exe_bytes)

NATIVE = ROOT / "runtime" / "native" / "b200lastnames"


# ===================================================================== always
def test_the_staff_header_is_a_fresh_render():
    assert (NATIVE / ST.HEADER).read_text() == ST.render_header()
    cpp = (NATIVE / "b200lastnames.cpp").read_text(encoding="utf-8")
    assert f'#include "{ST.HEADER}"' in cpp and f'"{ST.HISTORY_EXPORT}"' in cpp
    assert not re.findall(r"0x0*4[0-9A-Fa-f]{5}\b", cpp)
    history = (ROOT / "runtime" / "native" / "b200history" / "b200history.cpp").read_text(encoding="utf-8")
    assert f"{ST.HISTORY_EXPORT}(const char *role, const char *whole)" in history
    assert f'"{ST.HISTORY_RECORD}"' in history


def test_the_pin_wildcards_only_the_calls():
    assert len(ST.PIN) == 0xF8 and ST.PIN.endswith(b"\xC2\x04\x00")
    for off in ST.CALLS:
        assert ST.PIN[off] == 0xE8
    assert sum(ST.mask()) == 4 * len(ST.CALLS)
    # the slots and behaviors the function compares with, as the module says
    assert struct.pack("<I", ST.MAID_BEHAVIOR) in ST.PIN and struct.pack("<I", ST.GARDENER_BEHAVIOR) in ST.PIN
    assert bytes([0x83, 0xFE, ST.MAID_SLOT]) in ST.PIN and bytes([0x83, 0xFE, ST.GARDENER_SLOT]) in ST.PIN


# ===================================================================== with the executables
def _exe_va(data: bytes, offset: int) -> int:
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(data=data, fast_load=True)
    return pe.OPTIONAL_HEADER.ImageBase + pe.get_rva_from_offset(offset)


def _calls(data: bytes) -> dict[int, int]:
    """The pin's place (file offset) -> {call offset: the target's file offset}."""
    pefile = pytest.importorskip("pefile")
    pe = pefile.PE(data=data, fast_load=True)
    hits = ST.find_all(data)
    assert len(hits) == 1, f"SpawnTempWorkersDoing found {len(hits)} times"
    at = hits[0]
    out = {}
    for off in ST.CALLS:
        rel = struct.unpack("<i", data[at + off + 1:at + off + 5])[0]
        va = _exe_va(data, at + off) + 5 + rel
        out[off] = pe.get_offset_from_rva(va - pe.OPTIONAL_HEADER.ImageBase)
    return at, out


def test_every_executable_has_the_site_once():
    paths = [CORE_EXE] if CORE_EXE and Path(CORE_EXE).is_file() else []
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    paths += sorted(glob.glob(pattern)) if pattern else []
    if not paths:
        pytest.skip("no executable (VF2_B200_CORE_EXE, VF2_B200_MATRIX_GLOB)")
    for path in paths:
        data = Path(path).read_bytes()
        _at, calls = _calls(data)
        init = calls[ST.CALL_INIT]
        assert data[init:init + len(ST.INIT_HEAD)] == ST.INIT_HEAD, path
        assert len({calls[o] for o in (0x50, 0x60, 0x7F)}) == 1, "the three GetRandom calls"


# ===================================================================== the real function, emulated
FIRST_NAMES = ["Mia", "Zoe", "Ida", "Bea", "Kim", "Ava"]


class Visits:
    """The installed DLL, a family (slot 2), and the game's own SpawnTempWorkersDoing with its calls as seams. The
    Family History DLL is stood in for: the staff records it is asked to write are kept in `logged`."""

    def __init__(self, built, first_names=FIRST_NAMES):
        self.w, self.sites = _installed(built)
        e = self.e = self.w.e
        self.logged = []

        def staff_logged(emu):
            self.logged.append((emu.cstr(emu.arg(0)), T.decode(self.w.text(emu.arg(1), 25))))
            return 0, 0

        e.modules["vf2history_b200.dll"] = 0x6F000000
        e.dyn_procs["B200History_StaffLastName"] = staff_logged
        e.dyn_procs["B200History_LoggedNames"] = lambda emu: (0, 0)
        self.fam = Family(self.w, self.sites)
        self.fam.peep(0, "Ann Bo", 1, 3, 4, 0)
        self.fam.peep(1, "Bob Lee", 0, 7, 8, 1)
        data = core_exe_bytes()
        at, calls = _calls(data)
        va = lambda off: _exe_va(data, off)                 # noqa: E731  (the emulator loads at the link base)
        self.spawn = va(at)
        self.inits = []
        names = iter(list(first_names) * 20)

        def init(emu):                                      # CVillager::Init: a rolled first name (SetRandomName)
            v = emu.ecx
            emu.write(v + NAME, T.field_bytes(next(names), 25))
            self.inits.append(v)
            return None, 0x30

        e.seam_live(va(calls[0x50]), lambda emu: (0, 0))      # ldwGameState::GetRandom (cdecl)
        e.seam_live(va(calls[ST.CALL_INIT]), init)
        for off in (0xC7, 0xD5):                              # ForgetPlans(v, bool), NewBehavior(b, data)
            e.seam_live(va(calls[off]), lambda emu: (None, 8))
        e.seam_live(va(calls[0xDD]), lambda emu: (None, 4))   # StartNewBehavior(v)
        self.manager = e.alloc(0x25 * 0x1CC0C + 0x40000)

    def villager(self, slot):
        return self.manager + slot * 0x1CC0C + 0x1CC70

    def visit(self, behavior):
        self.e.call(self.spawn, [behavior], ecx=self.manager)

    def name(self, slot):
        return T.decode(self.w.text(self.villager(slot) + NAME, 25))

    def record(self):
        return self.w.files[_record_path()].decode("utf-8")


def test_the_maid_and_the_gardener_get_a_last_name_and_keep_it(built):
    v = Visits(built)
    e = v.e
    assert e.r32(v.w.x("B200LastNames_StaffInstalled")) == 1
    v.w.files[_record_path()] = L.render_record(L.Record("father", used={"Lee", "Bo"}))
    v.visit(ST.MAID_BEHAVIOR)
    assert v.inits == [v.villager(ST.MAID_SLOT)], "the Maid's visit makes the Maid alone"
    first, _, maid = v.name(ST.MAID_SLOT).partition(" ")
    assert first == "Mia" and maid in L.POOL and maid not in {"Lee", "Bo"}
    assert f"staff\tmaid\t{maid}\n" in v.record()
    v.visit(ST.GARDENER_BEHAVIOR)
    first, _, gardener = v.name(ST.GARDENER_SLOT).partition(" ")
    assert first == "Zoe" and gardener in L.POOL and gardener not in {"Lee", "Bo"}
    assert f"staff\tgardener\t{gardener}\n" in v.record()
    assert gardener != maid, "the Gardener does not share the Maid's"
    assert v.logged == [("Maid", f"Mia {maid}"), ("Gardener", f"Zoe {gardener}")]
    # the next visits: new first names (the game rolls one each time), the same last names, nothing more kept or logged
    kept = v.record()
    v.visit(ST.MAID_BEHAVIOR)
    v.visit(ST.GARDENER_BEHAVIOR)
    assert v.name(ST.MAID_SLOT) == f"Ida {maid}" and v.name(ST.GARDENER_SLOT) == f"Bea {gardener}"
    assert v.record() == kept and len(v.logged) == 2
    # the patcher reads the record with its staff lines and writes them back as they are
    rec = L.parse_record(kept)
    again = L.render_record(rec).decode("utf-8")
    assert f"staff\tmaid\t{maid}\n" in again and f"staff\tgardener\t{gardener}\n" in again


def test_a_worker_brings_a_name_the_family_has_not_used(built):
    v = Visits(built)
    fitting = sorted(n for n in L.POOL if L.fits("Mia", n))
    left = fitting[len(fitting) // 3]
    v.w.files[_record_path()] = L.render_record(L.Record(None, used=set(L.POOL) - {left}))
    v.visit(ST.MAID_BEHAVIOR)
    assert v.name(ST.MAID_SLOT) == f"Mia {left}"
    # every name used: any that fits
    v.visit(ST.GARDENER_BEHAVIOR)
    assert v.name(ST.GARDENER_SLOT).partition(" ")[2] in L.POOL


def test_a_kept_name_is_used_and_a_first_name_too_long_for_it_stays_alone(built):
    long = "Bartholomewina"
    assert not L.fits(long, "Calpurnica") and L.fits(long, "Hu")
    v = Visits(built, ["Mia", "Zoe", long])
    v.w.files[_record_path()] = (L.render_record(L.Record("father")).decode("utf-8")
                                 + "staff\tgardener\tCalpurnica\nstaff\tmaid\tHu\n").encode("utf-8")
    v.visit(ST.MAID_BEHAVIOR)
    assert v.name(ST.MAID_SLOT) == "Mia Hu"
    v.visit(ST.GARDENER_BEHAVIOR)
    assert v.name(ST.GARDENER_SLOT) == "Zoe Calpurnica"
    v.visit(ST.GARDENER_BEHAVIOR)
    assert v.name(ST.GARDENER_SLOT) == long
    assert v.logged == [], "a kept name is not logged again"


def test_the_other_temporary_workers_get_none(built):
    v = Visits(built)
    v.w.files[_record_path()] = L.render_record(L.Record("father"))
    v.visit(0x190)                                            # any other behavior: five workers, slots 1Eh..22h
    assert v.inits == [v.villager(s) for s in range(0x1E, 0x23)]
    assert all(" " not in v.name(s) for s in range(0x1E, 0x23))
    assert "staff\t" not in v.record() and v.logged == []
