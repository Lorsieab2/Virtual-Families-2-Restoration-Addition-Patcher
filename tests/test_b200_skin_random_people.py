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

import b200_skin_sites as S  # noqa: E402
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
    reaches the twelve-argument function, and the six callers (the core's at the module's addresses: B212's first
    build, MSVC 14.51, or its in-place update, MSVC 14.52)."""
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
            assert (wrapper, set(callers)) in ((SP.B212_VA, set(SP.B212_CALLERS)),
                                               (SP.B212_UPDATE_VA, set(SP.B212_UPDATE_CALLERS)),
                                               (SP.B212_UPDATE2_VA, set(SP.B212_UPDATE2_CALLERS)),
                                               (SP.B212_UPDATE3_VA, set(SP.B212_UPDATE3_CALLERS))), \
                (exe, hex(wrapper), [hex(c) for c in sorted(callers)])


def _staff_site(path):
    """The visiting workers' site (runtime/b200_staff_sites.py) in an executable: found exactly once, its Init call a
    call to a function that starts as Init does. Returns the function's address."""
    import b200_staff_sites as ST
    data, pe, base = _pe_view(path)
    hits = ST.find_all(data)
    assert len(hits) == 1, (path, hits)
    site = hits[0] + ST.CALL_INIT
    assert data[site] == 0xE8
    function = pe.get_rva_from_offset(hits[0]) + base
    target = (function + ST.CALL_INIT + 5 + struct.unpack_from("<i", data, site + 1)[0]) & 0xFFFFFFFF
    assert data[pe.get_offset_from_rva(target - base):][:len(ST.INIT_HEAD)] == ST.INIT_HEAD, path
    return function


def test_the_visiting_workers_site_is_in_every_executable():
    """The Maid, the Gardener and the other visiting workers (SpawnTempWorkersDoing's Init call, the Last Names DLL's
    pin): once in the B209 core, the B200 core (VF2_B200_CORE_EXE) and every one of the 32 B212 matrix executables."""
    import b200_staff_sites as ST
    _staff_site(core_exe())
    b200 = os.environ.get("VF2_B200_CORE_EXE")
    if b200 and Path(b200).is_file():
        _staff_site(b200)
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    exes = [e for e in sorted(glob.glob(pattern)) if "B212" in Path(e).name] if pattern else []
    if not exes:
        pytest.skip("VF2_B200_MATRIX_GLOB names no B212 executable")
    assert len(exes) == 32
    for exe in exes:
        function = _staff_site(exe)
        if "matrix-core" in exe:
            assert function in (ST.B212_VA, ST.B212_UPDATE_VA), (exe, hex(function))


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


@pytest.mark.parametrize("route", [0, 1], ids=list(B209_ROUTES[:2]))
def test_the_candidates_first_portrait_is_already_toned_and_only_copies(built, route):
    """The owner (2026-12-11): "loading skin tones on villagers should be instant in all cases: ... Marriage proposals,
    Adoption screens for adults". The Adoption Certificate's candidate and the proposal's suitor, made through the
    scene's own call: the portrait's big head and big body rows are made the moment the tone is rolled, so the scene's
    FIRST draw of them is already in their tone and makes nothing (only kept rows are copied); and those rows are the
    very pixels the draw itself makes for the same person and tone."""
    w = family(world(built, preferred=4))
    w.grid(0x16)                                   # the portrait pictures, loaded by an earlier portrait this session
    w.grid(0x15)
    via = w.spawn_callers()[route]
    for _ in range(8):                             # Try Again / Reject until a tone other than Default/Base Game
        before = w.status()["made"]
        assert w.spawn(5, "Kim", 1, head=9, body=11, via=via) == 5
        t = _tone(w, 5)
        if t != 15:
            break
        assert w.status()["made"] == before        # Default/Base Game: the game's own picture, nothing made
        w.deactivate(5)
    assert 1 <= t <= 10, t
    made = w.status()["made"]
    assert made == before + 2                      # the big head's and the big body's rows, at the roll
    first = w.detail(5)                            # the scene's first frame
    assert w.status()["made"] == made, "the first frame made a row: the tone was not ready"
    toned = swapped(first, w)
    assert len(toned) == 2
    # the same person and tone drawn by a DLL that makes the rows in the draw: the very same pixels
    other = family(world(built))
    other.set_villager(5, "Kim", 1, head=9, body=11, age=0)
    assert other.tone_give(5, t, t) == 1
    again = swapped(other.detail(5), other)
    assert [w.pixels(b["surface"]) for b in toned] == [other.pixels(b["surface"]) for b in again]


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


def test_each_random_makes_every_baby_random_the_first_too(built):
    """The owner's rule (as Virtual Families 1 #196): Each random gives EVERY baby of twins or triplets a random tone,
    the first one included; Same tone and Each inherits leave the first baby to the baby rule."""
    w = family(world(built, twins=b"0 0 100\n"), tones={0: 2, 1: 6})
    firsts = [ts[0] for _, ts in _births(w, 66)]
    assert len(set(firsts)) >= 9 and 15 in firsts, firsts               # any of the eleven
    assert sum(1 for t in firsts if t in (3, 4, 5)) < 40, firsts        # not the parents' (3 in 11 by chance)
    for weights in (b"100 0 0\n", b"0 100 0\n"):
        w = family(world(built, twins=weights), tones={0: 2, 1: 6})
        firsts = [ts[0] for _, ts in _births(w, 60)]
        assert sum(1 for t in firsts if t in (3, 4, 5)) >= 48, (weights, firsts)
    w = family(world(built, twins=b"0 0 100\n"), tones={0: 2, 1: 6})
    singles = []
    for _ in range(60):                                                 # a single birth: the baby rule always
        w.conceive(1, 0, [10])
        singles.append(_tone(w, 10))
    assert sum(1 for t in singles if t in (3, 4, 5)) >= 48, singles


def _reload(w, built, babies, **kw):
    """The family saved and loaded in a new session (a new process: the DLL's memory is gone), the unborn babies
    still hidden in their reserved slots."""
    import b200_skin_world as Wd
    assert w.save() == 1
    w2 = world(built, **kw)
    w2.fs.files, w2.fs.dirs = dict(w.fs.files), set(w.fs.dirs)
    w2.set_generations(1)
    for slot, (name, sex, head, body) in enumerate((("Adam", 0, 5, 6), ("Eve", 1, 7, 8))):
        w2.set_villager(slot, name, sex, head=head, body=body)
        w2.set_peep(1, slot, name, sex, head, body, slot=slot)
    for k, slot in enumerate(babies):
        w2.set_villager(slot, f"Baby{k}", k % 2, active=0, age=0, head=1, body=2)
    w2.reserve_babies(*babies)
    w2.save_bytes = w.save_bytes
    assert w2.load(1) == 1 and w2.status()["lastLoad"] == 1
    del Wd
    return w2


@pytest.mark.parametrize("weights,outcome", [(b"100 0 0\n", 1), (b"0 100 0\n", 2), (b"0 0 100\n", 3)])
def test_the_twins_outcome_is_kept_in_the_file_for_a_birth_after_a_load(built, weights, outcome):
    """Conceived in one session, born in the next: the outcome is kept in the tones file with each baby from the
    conception, so the Birth record names it (B200Skin_TwinsOutcome) and the babies keep their tones."""
    w = family(world(built, twins=weights), tones={0: 2, 1: 6})
    w.conceive(1, 0, [10, 11, 12])
    tones = [w.tone_of(s) for s in (10, 11, 12)]
    assert all(w.twins_outcome(s) == outcome for s in (10, 11, 12))
    import vf2_skin_tones as V
    w.save()
    kept = V.read_file(w.fs.read(w.tones_path(1)))
    assert kept is not None
    marks = sorted(V.twins_mark(e) for e in kept.entries if e.slot in (10, 11, 12))
    assert marks == [outcome] * 3
    w2 = _reload(w, built, (10, 11, 12), twins=weights)
    assert [w2.twins_outcome(s) for s in (10, 11, 12)] == [outcome] * 3
    assert [w2.tone_of(s) for s in (10, 11, 12)] == tones
    for s in (10, 11, 12):                                              # born: still named in the Birth record
        w2.e.write(w2.villager(s) + S.VILLAGER_ACTIVE, b"\x01")
    w2.reserve_babies()
    assert [w2.twins_outcome(s) for s in (10, 11, 12)] == [outcome] * 3
    assert w2.save() == 1                                               # and the file stays readable
    assert V.read_file(w2.fs.read(w2.tones_path(1))) is not None


def test_a_single_birth_keeps_no_outcome(built):
    w = family(world(built, twins=b"0 0 100\n"), tones={0: 2, 1: 6})
    w.conceive(1, 0, [10])
    w2 = _reload(w, built, (10,), twins=b"0 0 100\n")
    assert w2.twins_outcome(10) == 0


# ---------------------------------------------------------------------- the visiting workers
@pytest.mark.parametrize("slot", [0x23, 0x24, 0x1E])
def test_a_visiting_worker_gets_a_random_tone_every_visit(built, slot):
    """The Maid (23h), the Gardener (24h) and the other visiting workers (1Eh..22h): SpawnTempWorkersDoing's Init
    call run for real gives each one a random tone, drawn in the house, and every visit rolls again."""
    w = family(world(built))
    assert w.status()["staffHooked"] == 1
    tones = []
    for k in range(30):
        assert w.worker(slot, f"Pat{k}", 1 if slot == 0x23 else 0) == [slot]     # Init ran, esi the slot
        t = w.tone_of(slot)
        assert is_tone(t), t
        tones.append(t)
    assert w.status()["staffPeople"] == 30 and len(set(tones)) >= 7
    k = 0
    while not 1 <= w.tone_of(slot) <= 10:                                # a tone drawn over the game's skin
        k += 1
        w.worker(slot, f"Lee{k}", 0)
    body_grid = 0x241 if w.e.r32(w.villager(slot) + S.VILLAGER_GENDER) == 1 else 0x245
    assert swapped(w.house(slot, body_grid=body_grid), w), "the worker is drawn in their tone"
    assert swapped(w.detail(slot), w), "and in the selected-person portrait"
    assert w.status()["entries"] == 2, "never in the family's entries (or the file)"


def test_a_worker_follows_the_preferred_tone(built):
    w = family(world(built, preferred=b"7\n"))
    seen = []
    for k in range(200):
        w.worker(0x23, f"Pat{k}", 1)
        seen.append(w.tone_of(0x23))
    assert 140 <= seen.count(7) <= 180, seen.count(7)


def test_the_workers_call_chains_to_the_last_names_handler_with_the_slot_in_esi(built):
    """The Last Names DLL loads first and has already retargeted the same Init call (its handler reads the slot from
    esi): Skin Tones chains to it, every register as the game set it."""
    w = world(built, install=False)
    handler = w.e.fake_code(b"\xC2\x30\x00")                            # another companion's handler, outside the image
    site = w.staff_site()
    w.e.write(site + 1, struct.pack("<i", handler - (site + 5)))
    w.code_before = w._code()
    assert w.install() == 1 and w.status()["staffHooked"] == 1
    family(w)
    assert w.worker(0x24, "Sam", 0, init_at=handler) == [0x24]          # it ran, and saw esi = the slot
    assert is_tone(w.tone_of(0x24))


def test_a_worker_there_after_a_load_gets_a_tone_when_drawn(built):
    w = family(world(built))
    w.set_villager(0x23, "Pat", 1)                                      # made before this session
    assert is_tone(w.tone_of(0x23)) and w.status()["staffPeople"] == 0


@pytest.mark.parametrize("preferred", [None, b"7\n"], ids=["no_preference", "preferred_7"])
def test_a_worker_mid_visit_keeps_the_tone_across_a_save_and_load(built, preferred):
    """A worker in the middle of a visit when the family is saved and loaded (a new session: the DLL's memory is
    gone, the save gives the villager record back) is drawn in the same tone as before: no visible change of skin.
    Each visit still rolls fresh, the same one the same way every time it is drawn."""
    kw = {} if preferred is None else {"preferred": preferred}
    for slot in (0x23, 0x24, 0x1E):
        for k in range(4):
            w = family(world(built, **kw))
            w.worker(slot, f"Robin{k} Vale", 1 if slot == 0x23 else 0, head=k % 5, body=k % 7)
            before = w.tone_of(slot)
            assert is_tone(before) and w.tone_of(slot) == before
            record = w.e.read(w.villager(slot), S.VILLAGER_STRIDE)
            for other in range(3):                                      # the DLL's own random numbers move on
                w.spawn(6 + other, f"Rnd{other}", other % 2, args=(-1, None, 1))
            assert w.tone_of(slot) == before
            w2 = family(world(built, **kw))                             # the next session
            for other in range(k + 1):                                  # its random numbers elsewhere by now
                w2.spawn(6 + other, f"New{other}", other % 2, args=(-1, None, 1))
            w2.e.write(w2.villager(slot), record)
            assert w2.tone_of(slot) == before, (slot, k)


def test_skin_tones_off_leaves_the_workers_alone(built):
    w = world(built, setting=0, install=False)
    assert w.install() == 0 and w.changed_code() == set()
    assert w.worker(0x23, "Pat", 1) == [0x23]
    assert w.status()["staffPeople"] == 0


# ---------------------------------------------------------------------- Revive
def test_a_revived_person_keeps_their_own_tone(built):
    """Revive (VF2ReviveBringBack, B210 on): the game's SpawnSpecificPeep(1, sex, age) makes a new person (the spawn
    hook rolls a random tone), Revive writes the snapshot over them (name, head, body) and gives back the tone they
    died with (B200Revive_Done -> B200Skin_ToneGive). They keep THEIR tone, never the random one, after a save and
    load too."""
    for kept in (3, 9, 15):
        w = family(world(built, preferred=b"5\n"))
        assert w.spawn(8, "Rnd", 1, head=9, body=11, args=(1, None, 300)) == 8
        assert w.status()["randomPeople"] == 1
        w.activate(8, name="Ada")                                       # the snapshot over the new person
        w.e.w32(w.villager(8) + S.VILLAGER_HEAD, 4)
        w.e.w32(w.villager(8) + S.VILLAGER_BODY, 12)
        assert w.tone_give(8, kept, kept) == 1
        assert w.tone_of(8) == kept | (kept << 8)
        for _ in range(3):
            w.house(8, body_grid=0x241)
            assert w.tone_of(8) == kept | (kept << 8)
        assert w.save() == 1
        import vf2_skin_tones as V
        kept_file = V.read_file(w.fs.read(w.tones_path(1)))
        ada = [e for e in kept_file.entries if e.slot == 8]
        assert len(ada) == 1 and (ada[0].tone, ada[0].birth) == (kept, kept)
