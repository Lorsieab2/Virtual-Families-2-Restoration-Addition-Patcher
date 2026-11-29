"""A new family is saved right after the Adopt button (part of Fix Vanilla Game Bugs; Virtual Families 1's
patcher has fixed the same bug since 2026-10-10, proved live there).

The stock bug: the game saves when the intro story starts (CStoryScene::Activate, SaveCurrentGame), which is BEFORE
anyone is adopted, and then only every 10 minutes (theGame::GameUpdate's AutoSaveGame) or when the player quits
through the menu (theGameMenuDialog). CAdoptionScene, theGame, ldwGame and main hold no other save call, so a family
closed with the window's X, Alt+F4 or a crash within 10 minutes of its adoption reloads as the story's save, with
nobody in it; Next Generation (the same button, mode 1) the same way. The fix (patch_adoption_save, behind the
.vf2bugs byte): the Adopt path's last call, the cookie check at +0x1F0, goes to a stub that, with the byte 1, calls
theGameState::Get()->SaveCurrentGame() first; with the byte 0 it goes straight to the stock cookie check.

Run here under unicorn on the desktop object (work/desktop_obj_files or VF2_DESKTOP_OBJ_DIR), stock and patched:
every call CAdoptionScene::HandleMessage makes, in order, and its answer, for Adopt (a new family and Next
Generation), Next and another message. With VF2_CORE_EXE (a shipped core executable, path or glob) the stock or
the patched function is found in it.
"""
from __future__ import annotations

import faulthandler
import glob
import os
import re
import shutil
import struct
import sys
from pathlib import Path

import pytest

faulthandler.disable()

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"
OBJ_DIR = Path(os.environ.get("VF2_DESKTOP_OBJ_DIR") or WORK / "desktop_obj_files")
CORE_EXE = os.environ.get("VF2_CORE_EXE")
FN = "?HandleMessage@CAdoptionScene@@UAE_NHJ@Z"
FLAG = "_gVF2FixVanillaGameBugs"
SAVE = "?SaveCurrentGame@theGameState@@QAE_NXZ"
COOKIE = "@__security_check_cookie@4"

# (name, bytes the callee pops) of every function the handler can call
SEAMS = {
    "?Play@CSound@@QAEXW4ESound@@@Z": 4,
    "?GetVillager@CVillagerManager@@QAEAAVCVillager@@H@Z": 4,
    "?ForgetPlans@CVillagerPlans@@QAEXAAVCVillager@@_N@Z": 8,
    "?NewBehavior@CVillager@@QAEXW4EBehavior@@ABUSBehaviorData@@@Z": 8,
    "?GetText@ldwTextControl@@QAEXPADH@Z": 8,
    "_strncpy": 0,
    "?CareerType@CVillagerSkills@@QAE?BW4ECareerType@@XZ": 0,
    "?ConfigureTip@CTutorialTip@@QAEXW4StringId@@IW4ArrowDirection@@HH_NHH@Z": 0x20,
    "?StartFamilyTree@CFamilyTree@@QAE_NAAVCVillager@@@Z": 4,
    "?Set@CMoney@@QAEXN@Z": 8,
    "?StartNextGeneration@CFamilyTree@@QAE_NAAVCVillager@@H@Z": 8,
    "?ResetForNextGeneration@theGameState@@QAEXXZ": 0,
    "?ResetSpecificAchievement@CAchievement@@QAEXW4EAchievement@@@Z": 4,
    "?Seconds@CGameTime@@QAE?BIXZ": 0,
    "?GeneratePeepCandidate@CAdoptionScene@@AAEXXZ": 0,
    SAVE: 0,
    COOKIE: 0,
}


def _require():
    if not (OBJ_DIR / "AdoptionScene.obj").is_file():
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
    out = tmp_path_factory.mktemp("adoption_save")
    old = patcher.PATCHED, patcher.SRC_OBJS
    try:
        patcher.PATCHED, patcher.SRC_OBJS = out, OBJ_DIR
        shutil.copy2(OBJ_DIR / "AdoptionScene.obj", out / "AdoptionScene.obj")
        manifest = {}
        patcher.patch_adoption_save(manifest)
    finally:
        patcher.PATCHED, patcher.SRC_OBJS = old
    return out, manifest


def _run(obj_dir, flag, message, button, mode=0, candidate=3):
    """HandleMessage(message, button) on a scene showing `candidate` (mode 1: Next Generation). Returns the
    handler's al and every call it made: (name, ecx, first argument)."""
    em = _require()
    e = em.Emu(obj_dir, ["AdoptionScene"])
    state, villager, scene = e.alloc(0x30000), e.alloc(0x20000), e.alloc(0x200)
    calls = []

    def seam(name, pop):
        def fn(emu):
            calls.append((name, emu.ecx, emu.arg(0)))
            if name == "?Get@theGameState@@SAPAV1@XZ":
                return state, 0
            if name == "?GetVillager@CVillagerManager@@QAEAAVCVillager@@H@Z":
                return villager, pop
            if name == "?GetText@ldwTextControl@@QAEXPADH@Z":
                emu.write(emu.arg(0), b"Ann\0")
            if name == "_strncpy":
                emu.write(emu.arg(0), emu.read(emu.arg(1), emu.arg(2)))
            if name == SAVE:
                return 1, 0
            return 0, pop
        return fn
    e.seam("?Get@theGameState@@SAPAV1@XZ", seam("?Get@theGameState@@SAPAV1@XZ", 0))
    for name, pop in SEAMS.items():
        e.seam(name, seam(name, pop))
    if FLAG in e.data_stubs or FLAG in e.globals:
        e.write(e.addr(FLAG), bytes([flag]))
    e.w32(scene + 0x10, candidate & 0xFFFFFFFF)
    e.w32(scene + 0x1C, mode)
    e.write(scene + 0x14, struct.pack("<d", 5000.0))
    e.w32(scene + 0x54, 0)
    e.w32(scene + 0x38, 2)
    e.w32(scene + 0x60, e.alloc(0x40))
    al = e.call(FN, (message, button), ecx=scene) & 0xFF
    return al, calls, state


def _names(calls):
    return [c[0] for c in calls]


@pytest.mark.parametrize("mode", [0, 1])
def test_the_stock_adopt_button_never_saves(mode):
    al, calls, _state = _run(OBJ_DIR, 0, 8, 1, mode)
    names = _names(calls)
    assert SAVE not in names and al == 0
    assert ("?StartFamilyTree@CFamilyTree@@QAE_NAAVCVillager@@@Z" in names) == (mode == 0)
    assert ("?StartNextGeneration@CFamilyTree@@QAE_NAAVCVillager@@H@Z" in names) == (mode == 1)
    assert names[-1] == COOKIE


@pytest.mark.parametrize("mode", [0, 1])
def test_the_fix_saves_once_after_everything_the_button_does(patched, mode):
    out, manifest = patched
    assert manifest["AdoptionSave"]["call"] == "0x1f0"
    stock_al, stock_calls, _ = _run(OBJ_DIR, 0, 8, 1, mode)
    al, calls, state = _run(out, 1, 8, 1, mode)
    names = _names(calls)
    assert names.count(SAVE) == 1 and al == stock_al == 0
    # everything the stock handler does, in its order, then theGameState::Get, the save on that state, the cookie
    assert names[:-3] == _names(stock_calls)[:-1]
    assert names[-3:] == ["?Get@theGameState@@SAPAV1@XZ", SAVE, COOKIE]
    assert calls[-2][1] == state
    assert calls[-1][1] == stock_calls[-1][1]               # the cookie check gets the stock ecx


@pytest.mark.parametrize("mode", [0, 1])
def test_with_the_byte_0_it_is_the_stock_handler(patched, mode):
    out, _manifest = patched
    stock = _run(OBJ_DIR, 0, 8, 1, mode)
    off = _run(out, 0, 8, 1, mode)
    assert _names(off[1]) == _names(stock[1]) and off[0] == stock[0]
    # the same values handed on (pointers into the two links' own memory differ: compared as small numbers only)
    small = lambda calls: [[v for v in c[1:] if v < 0x10000] for c in calls]
    assert small(off[1]) == small(stock[1])


@pytest.mark.parametrize("message, button", [(8, 2), (8, 0), (5, 1)])
def test_no_other_message_saves(patched, message, button):
    out, _manifest = patched
    stock = _run(OBJ_DIR, 0, message, button)
    on = _run(out, 1, message, button)
    assert SAVE not in _names(on[1])
    assert _names(on[1]) == _names(stock[1]) and on[0] == stock[0]


def test_the_patched_bytes(patched):
    out, _manifest = patched
    from capstone import Cs, CS_ARCH_X86, CS_MODE_32
    em = _require()
    obj = em.CoffObject(out / "AdoptionScene.obj")
    (value, sect), = [(v, s) for n, v, s, c in obj.symbols.values() if n == FN and s > 0]
    sec = obj.sections[sect - 1]
    code = obj.data[sec["ptr"]:sec["ptr"] + sec["size"]]
    assert value == 0 and sec["size"] == 0x218 + 0x22
    relocs = {va: obj.symbols[si][0] for va, si, _t in sec["relocs"]}
    assert relocs[0x1F1] == FN and struct.unpack_from("<i", code, 0x1F1)[0] == 0x218
    assert relocs[0x20E] == COOKIE                          # the other return keeps the stock check
    assert relocs[0x218 + 2] == FLAG and relocs[0x218 + 9] == COOKIE
    assert relocs[0x218 + 0x10] == "?Get@theGameState@@SAPAV1@XZ" and relocs[0x218 + 0x17] == SAVE
    assert relocs[0x218 + 0x1E] == COOKIE
    stub = [(x.address - 0x218, x.mnemonic) for x in Cs(CS_ARCH_X86, CS_MODE_32).disasm(code[0x218:], 0x218)]
    assert stub == [(0, "cmp"), (7, "je"), (0xD, "push"), (0xE, "push"), (0xF, "call"), (0x14, "mov"),
                    (0x16, "call"), (0x1B, "pop"), (0x1C, "pop"), (0x1D, "jmp")]
    stock = em.CoffObject(OBJ_DIR / "AdoptionScene.obj")
    ssec = stock.sections[sect - 1]
    assert code[:0x1F1] == stock.data[ssec["ptr"]:ssec["ptr"] + 0x1F1]
    assert code[0x1F5:0x218] == stock.data[ssec["ptr"] + 0x1F5:ssec["ptr"] + 0x218]


def test_the_fix_is_part_of_fix_vanilla_game_bugs():
    source = (WORK / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    body = source.split("\ndef patch_fix_vanilla_game_bugs(manifest):\n", 1)[1].split("\ndef ", 1)[0]
    assert "\n    patch_adoption_save(manifest)\n" in body
    assert '"AdoptionSave",' in body
    # before B200's generation counter retargets the Next Generation call of the same function
    main = source.index("\n    patch_fix_vanilla_game_bugs(manifest)\n")
    assert main < source.index("\n    patch_lifetime_generation_counter(manifest)\n")


def test_the_documents_describe_it():
    for name in ("README.md", "Transparency Log.txt", "docs/Transparency Log.txt"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "Adopt button" in text, name


def _pattern(obj_path):
    em = _require()
    obj = em.CoffObject(obj_path)
    (sect,), = [(s,) for n, v, s, c in obj.symbols.values() if n == FN and s > 0]
    sec = obj.sections[sect - 1]
    code = obj.data[sec["ptr"]:sec["ptr"] + sec["size"]]
    masked = {va + k for va, _si, _t in sec["relocs"] for k in range(4)}
    return re.compile(b"".join(b"." if k in masked else re.escape(bytes([b])) for k, b in enumerate(code)), re.S)


def test_a_shipped_executable_reaches_the_save(patched):
    """With VF2_CORE_EXE (path or glob; an executable built with this fix): the handler is in it exactly once,
    its Adopt path's cookie call at +0x1F0 lands on the stub right after the handler, and the stub is there --
    its flag test, its Get and SaveCurrentGame calls and its jump to the same cookie check the handler's other
    return calls. A build without the fix fails (Codex, #559)."""
    if not CORE_EXE:
        pytest.skip("VF2_CORE_EXE is not set to a shipped core executable")
    pefile = pytest.importorskip("pefile")
    out, _manifest = patched
    fixed = _pattern(out / "AdoptionScene.obj")
    for path in sorted(glob.glob(CORE_EXE)) or [CORE_EXE]:
        pe = pefile.PE(path, fast_load=True)
        sec = next(s for s in pe.sections if s.Name.rstrip(b"\0") == b".text")
        text = sec.get_data()
        hits = [m.start() for m in fixed.finditer(text)]
        assert len(hits) == 1, (path, len(hits))
        at = hits[0]

        def target(call):
            assert text[at + call] in (0xE8, 0xE9, 0x0F), (path, hex(call))
            off = call + (2 if text[at + call] == 0x0F else 1)
            return off + 4 + struct.unpack_from("<i", text, at + off)[0]
        assert target(0x1F0) == 0x218, path                     # the Adopt path goes to the stub
        cookie = target(0x20D)                                   # the stock cookie check, the other return's
        assert text[at + 0x218:at + 0x21A] == bytes.fromhex("803D") and text[at + 0x21E] == 0x00
        assert target(0x218 + 7) == cookie and target(0x218 + 0x1D) == cookie, path
        assert target(0x218 + 0xF) != target(0x218 + 0x16), path   # Get, then SaveCurrentGame
