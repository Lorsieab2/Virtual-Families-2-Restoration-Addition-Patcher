"""Skin Tones for random new people and for twins and triplets (vf2skin_b200.dll; runtime/b200_skin_spawn_sites.py).

The owner, 2026-12-07/08: "when rolling random villagers, skin tones should be randomly picked too", "same for: random
adoptions (all ways, events, buying it in the cheat menu etc!!!!)", "and marriage propsals too!!!!!!!!!!", "twins and
triplets can get either the same skin tone, inherit from parents or random skin tone!!! (PUT A SETTING IN SKIN TONE
SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3 OUTCOMES", "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE
OF EACH OUTCOME!!!!! 0-100", "use the same defaults as vv!!!!!!!".

Static: the header is a fresh render; the pin is found exactly once in every executable (the B209 core and every one
of the 32 B212 matrix executables, VF2_B200_MATRIX_GLOB), its call reaches the twelve-argument function, and its
callers are the routes the module names. Emulated (tests/b200_skin_world.py, the REAL compiled test DLL on the B209
core): each caller's call instruction run for real gives the new person a tone (none with Skin Tones off); a re-roll
rolls again; Accept's typed name and a flipped sex keep it; a Preferred skin tone goes to about 4 in 5; the twins and
triplets file sets the outcome of each multiple birth by its weights (0 0 0: Same tone).
"""
from __future__ import annotations

import glob
import os
import struct
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_skin_spawn_sites as SP  # noqa: E402
from test_b200_skin_tones import built, core_exe, family, is_tone, swapped, world  # noqa: E402,F401

B209_ROUTES = ("CAdoptionScene::GeneratePeepCandidate", "CDatingScene::GeneratePeepCandidate", "The Little Visitor 1",
               "The Little Visitor 2", "CScrollingStoreScene::HandleUpgrade: Adoption Services")


# ===================================================================== always
def test_the_header_is_a_fresh_render():
    text = (RUNTIME / "native" / "b200skin" / SP.HEADER).read_text(encoding="ascii")   # either line ending
    assert text == SP.render_header()
    cpp = (RUNTIME / "native" / "b200skin" / "b200skin.cpp").read_text()
    assert '#include "b200skin_spawn.h"' in cpp and "FindSpawnCall" in cpp


def test_the_pin_wildcards_only_the_calls_displacement():
    assert len(SP.PIN) == 0x27 and SP.PIN[SP.CALL] == 0xE8
    assert [i for i, m in enumerate(SP.mask()) if m] == [SP.CALL + 1 + k for k in range(4)]
    assert SP.PIN.endswith(b"\x5D\xC2\x0C\x00")                     # pop ebp; ret 0Ch: three arguments
    assert SP.PIN.count(b"\x6A\x00") == 9                            # nine zeros pushed: no names, looks or place


def _pe_view(path):
    import pefile
    data = Path(path).read_bytes()
    pe = pefile.PE(data=data, fast_load=True)
    return data, pe, pe.OPTIONAL_HEADER.ImageBase


def _site_and_callers(path):
    data, pe, base = _pe_view(path)
    hits = SP.find_all(data)
    assert len(hits) == 1, (path, hits)
    wrapper = pe.get_rva_from_offset(hits[0]) + base
    site = hits[0] + SP.CALL
    rel = struct.unpack_from("<i", data, site + 1)[0]
    target = (wrapper + SP.CALL + 5 + rel) & 0xFFFFFFFF
    head = data[pe.get_offset_from_rva(target - base):][:len(SP.TARGET_HEAD)]
    callers = []
    for s in pe.sections:
        if not s.Characteristics & 0x20000000:
            continue
        raw = data[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData]
        va0 = base + s.VirtualAddress
        at = raw.find(b"\xE8")
        while at >= 0:
            if at + 5 <= len(raw) and (va0 + at + 5 + struct.unpack_from("<i", raw, at + 1)[0]) & 0xFFFFFFFF == wrapper:
                callers.append(va0 + at)
            at = raw.find(b"\xE8", at + 1)
    return wrapper, head, callers


def test_the_b209_core_has_the_site_and_its_five_callers():
    wrapper, head, callers = _site_and_callers(core_exe())
    assert head == SP.TARGET_HEAD
    assert len(callers) == len(B209_ROUTES)        # Revive's own caller is in the B212 builds' generated code


def test_every_b212_matrix_executable_has_the_site_once_and_the_six_callers():
    """VF2_B200_MATRIX_GLOB set to the 32 B212 matrix executables: each one has the wrapper exactly once, its call
    reaches the twelve-argument function, and the six callers (the core's at the module's addresses)."""
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = [e for e in sorted(glob.glob(pattern)) if "B212" in Path(e).name] if pattern else []
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB names no B212 executable")
    assert len(exes) == 32
    for exe in exes:
        wrapper, head, callers = _site_and_callers(exe)
        assert head == SP.TARGET_HEAD, exe
        assert len(callers) == len(SP.B212_CALLERS), (exe, [hex(c) for c in callers])
        if "matrix-core" in exe:
            assert wrapper == SP.B212_VA and set(callers) == set(SP.B212_CALLERS)


# ===================================================================== the DLL, emulated
def _tone(w, slot):
    v = w.tone_of(slot)
    return -1 if v < 0 else v & 0xFF


def test_the_hook_is_one_call_retarget_and_chains_to_the_stock_function(built):
    w = world(built)
    st = w.status()
    assert st["spawnHooked"] == 1 and st["randomPeople"] == 0
    site = w.spawn_wrapper() + SP.CALL
    assert w.e.read(site, 1) == b"\xE8"
    from b200_time_emu import DLL_BASE
    assert DLL_BASE <= (site + 5 + w.e.r32(site + 1)) & 0xFFFFFFFF < DLL_BASE + 0x100000
    assert w.spawn(6, "Kim", 1, args=(-1, None, 1)) == 6
    assert len(w.spawned_args) == 1 and w.spawned_args[0][1] == 1     # the stock function ran, with the game's args


@pytest.mark.parametrize("route", range(len(B209_ROUTES)), ids=list(B209_ROUTES))
def test_every_route_gives_the_new_person_a_tone_at_once(built, route):
    """Each of the game's callers, its call instruction run for real: the person is toned at once, while still
    inactive (the certificate's or proposal's portrait shows it), and when made a family member."""
    w = family(world(built))
    via = w.spawn_callers()[route]
    assert len(w.spawn_callers()) == len(B209_ROUTES)
    assert w.spawn(5, "Kim", 1, head=9, body=11, via=via) == 5
    assert w.status()["randomPeople"] == 1
    t = _tone(w, 5)
    assert is_tone(t) and w.tone_of(5) >> 8 == t                     # the birth tone is the tone given
    assert swapped(w.detail(5), w), "the inactive candidate's portrait is drawn in their tone"
    w.activate(5)
    assert _tone(w, 5) == t and swapped(w.house(5, body_grid=0x241), w)


def test_skin_tones_off_gives_no_tone_and_changes_nothing(built):
    w = world(built, setting=0, install=False)
    assert w.install() == 0 and w.changed_code() == set()
    assert w.spawn(5, "Kim", 1) == 5 and len(w.spawned_args) == 1
    assert w.status()["randomPeople"] == 0 and w.tone_of(5) & 0xFFFFFFFF == 0xFFFFFFFF


def test_try_again_and_reject_roll_again(built):
    """The certificate's Try Again and the proposal's Reject put the candidate away and make another: each one rolls
    its own tone, in the same slot or another."""
    w = family(world(built))
    tones = []
    for k in range(44):
        slot = 5 + k % 2
        assert w.spawn(slot, f"Kim{k}", k % 2, head=9 + k % 3, body=11) == slot
        tones.append(_tone(w, slot))
        w.deactivate(slot)
    assert all(is_tone(t) for t in tones) and len(set(tones)) >= 8
    assert w.status()["randomPeople"] == 44


def test_accept_typed_name_last_name_and_flipped_sex_keep_the_tone(built):
    """Accept copies a typed name in (Last Names may add a last name; Allow Same-Sex Marriage flips a suitor's sex):
    the person keeps the tone they were shown with, and the save's file keeps it under the new name."""
    w = family(world(built))
    assert w.spawn(7, "Kim", 1, head=9, body=11) == 7
    t = _tone(w, 7)
    w.activate(7, name="Taylor Smith", gender=0)
    assert _tone(w, 7) == t
    w.rename(7, "Tay Smith")
    assert _tone(w, 7) == t
    assert w.save() == 1
    import vf2_skin_tones as V
    data = w.fs.read(w.tones_path(1))
    assert V.read_file(data) is not None and b"Tay Smith" in data


def test_a_failed_spawn_gives_nobody_a_tone(built):
    w = family(world(built))
    assert w.spawn(-1, "", 0) == -1
    assert w.status()["randomPeople"] == 0


def test_a_preferred_tone_goes_to_about_4_in_5_new_people(built):
    w = family(world(built, preferred=b"3\n"))
    seen = []
    for k in range(400):
        w.spawn(5, f"Kim{k}", k % 2)
        seen.append(_tone(w, 5))
    n = seen.count(3)
    assert 288 <= n <= 352, n                                         # 80 in 100, within four deviations
    assert all(is_tone(t) for t in seen) and len(set(seen)) == 11


def test_with_no_preference_every_tone_turns_up(built):
    w = family(world(built))
    seen = Counter()
    for k in range(440):
        w.spawn(5, f"Kim{k}", k % 2)
        seen[_tone(w, 5)] += 1
    assert set(seen) == {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15}
    assert all(20 <= c <= 70 for c in seen.values()), seen           # 40 each expected


# ---------------------------------------------------------------------- twins and triplets
@pytest.mark.parametrize("text,weights", [
    (None, (100, 0, 0)), (b"100 0 0\n", (100, 0, 0)), (b"100 100 100\n", (100, 100, 100)),
    (b"0,50,100\r\n", (0, 50, 100)), (b"20\t30 50", (20, 30, 50)), (b"0 0 0\n", (0, 0, 0)),
    (b"250 0 0\n", (100, 0, 0)), (b"5 5\n", (100, 0, 0)), (b"1 2 3 4\n", (100, 0, 0)), (b"x\n", (100, 0, 0))])
def test_the_twins_file_is_read_at_start(built, text, weights):
    st = world(built, twins=text).status()
    assert (st["twinsSame"], st["twinsInherit"], st["twinsRandom"]) == weights and st["version"] == 4


def _births(w, n, babies=(10, 11)):
    out = []
    for _ in range(n):
        w.conceive(1, 0, list(babies))
        out.append((w.twins_outcome(babies[0]), [_tone(w, s) for s in babies]))
        assert len({w.twins_outcome(s) for s in babies}) == 1
    return out


def test_twins_follow_the_slider_weights_per_birth(built):
    w = family(world(built, twins=b"20 30 50\n"), tones={0: 2, 1: 6})
    births = _births(w, 300)
    count = Counter(o for o, _ in births)
    assert set(count) == {1, 2, 3}
    assert 35 <= count[1] <= 85 and 60 <= count[2] <= 120 and 115 <= count[3] <= 185, count   # 60 / 90 / 150
    assert w.status()["twinBirths"] == 300 and w.status()["babies"] == 600
    assert all(ts[1] == ts[0] for o, ts in births if o == 1), "Same tone: the first baby's"
    inherit = [ts[1] for o, ts in births if o == 2]
    assert sum(1 for t in inherit if t in (3, 4, 5)) >= 0.8 * len(inherit)       # the parents' (ranks 3 and 7)
    rand = [ts[1] for o, ts in births if o == 3]
    assert len(set(rand)) >= 9 and 15 in rand                         # any of the eleven
    assert all(is_tone(t) for _, ts in births for t in ts)


def test_owners_defaults_weights_give_each_outcome_about_a_third(built):
    w = family(world(built, twins=b"100 100 100\n"), tones={0: 2, 1: 6})
    count = Counter(o for o, _ in _births(w, 300))
    assert all(70 <= count[o] <= 130 for o in (1, 2, 3)), count


def test_all_three_at_zero_is_same_tone(built):
    w = family(world(built, twins=b"0 0 0\n"), tones={0: 2, 1: 6})
    births = _births(w, 40, babies=(10, 11, 12))
    assert all(o == 1 and len(set(ts)) == 1 for o, ts in births)


def test_triplets_each_random_and_a_single_birth_has_no_outcome(built):
    w = family(world(built, twins=b"0 0 100\n"), tones={0: 10, 1: 10})
    births = _births(w, 30, babies=(10, 11, 12))
    assert all(o == 3 for o, _ in births)
    extras = [t for _, ts in births for t in ts[1:]]
    assert len(set(extras)) >= 8                                      # not the parents' 9 or 10 alone
    w.conceive(1, 0, [10])
    assert w.twins_outcome(10) == 0 and w.twins_now(1) == 0          # no conception under way now


def test_the_first_baby_is_never_changed_by_the_outcome(built):
    """Each random at 100 changes only the second and third babies: the first one is still the parents' child."""
    w = family(world(built, twins=b"0 0 100\n"), tones={0: 2, 1: 6})
    firsts = [ts[0] for _, ts in _births(w, 60)]
    assert sum(1 for t in firsts if t in (3, 4, 5)) >= 48, firsts
