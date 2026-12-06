"""The e-mail hint names the person (part of Fix Vanilla Game Bugs; companion DLL vf2mailhint_b200.dll).

The stock bug and the fix are described in runtime/b200_mailhint_sites.py. Layers (nothing here starts the game; there
is no live test):

* always: the sites module, the DLL source, vf2outfits_b200.dll's StartFixCompanion line, the exporter, the release
  scripts and the docs agree on the DLL's name; the DLL source holds no game address;
* with the B200 core executable (VF2_B200_CORE_EXE): capstone + pefile prove every pin, the sites header is a fresh
  render, a damaged executable is refused, and every executable of VF2_B200_MATRIX_GLOB resolves;
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled test DLL runs inside
  unicorn over the REAL executable: it plans exactly the two call retargets at the derived sites (at the link address
  and relocated); and with them written, the game's own theMainScene::HandleMouseDown runs from the selection's load
  to the hint (a click in the world on the envelope), with the game's own CVillagerManager::CheckForVillagerClick,
  SetNoFocus, both CDealerSay::Say overloads, theStringManager::GetString and GetStringFromNameGenderTemplate (the
  view, the ball, the envelope's own test, the villagers' sizes and the clock are seams). Without the DLL the stock
  code shows "{him/her}"; with it the hint names the selected woman or man, else the one member at home, never one
  who left home, says "him/her" with several at home and nobody selected, fills a translation's own words and keeps
  any other brace.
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
SRC = RUNTIME / "native" / "b200mailhint"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_mailhint_sites as S  # noqa: E402
import gen_b200_mailhint_sites as MG  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)
STOCK = S.HINT_ENGLISH.encode()


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


def pin(name: str):
    return next(p for p in S.PINS if p.name == name)


# ===================================================================== always
def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200mailhint.cpp").read_text(encoding="utf-8")
    assert not re.findall(r"0x0*4[0-9A-Fa-f]{5}\b", text)


def test_the_names_agree_everywhere():
    assert S.DLL_NAME == "vf2mailhint_b200.dll" and S.STARTUP_EXPORT == "B200MailHint_Startup"
    cpp = (SRC / "b200mailhint.cpp").read_text(encoding="utf-8")
    assert f'"C" __declspec(dllexport) int __cdecl {S.STARTUP_EXPORT}()' in cpp
    outfits = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
    assert f'StartFixCompanion(L"{S.DLL_NAME}", "{S.STARTUP_EXPORT}");' in outfits
    exporter = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert f'MAIL_HINT_DLL_NAME = "{S.DLL_NAME}"' in exporter and '"--mail-hint-dll"' in exporter
    release = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '"--mail-hint-dll"' in release and S.DLL_NAME in release
    assert '"build_b200mailhint.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    for doc in ("README.md", "Transparency Log.txt", "How to Use.txt", "docs/Transparency Log.txt"):
        text = (ROOT / doc).read_text(encoding="utf-8")
        assert S.DLL_NAME in text and "{him/her}" in text, doc


def test_the_exporter_ships_the_dll_with_fix_vanilla_game_bugs(tmp_path):
    import export_offline_patch_bundle as X
    assert X.mail_hint_asset_patches(tmp_path, None, {}) == []        # no Outfit Pictures loader: no records
    with pytest.raises(ValueError, match="--mail-hint-dll"):
        X.mail_hint_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    fake = tmp_path / "x" / S.DLL_NAME
    fake.parent.mkdir()
    fake.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.mail_hint_asset_patches(tmp_path, fake, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def mail_hint_asset_patches("):]
    body = body[:body.index("\ndef ")]
    assert '"requires": ["core_executable", "fix_vanilla_game_bugs"]' in body
    assert '"remove_when_disabled": True' in body
    assert 'b"B200MailHint_TestPlan" in data' in body                           # the test build is refused
    assert "asset_patches.extend(mail_hint_asset_patches(" in source
    row = next(s for s in X.SETTINGS if s["id"] == "fix_vanilla_game_bugs")
    assert S.DLL_NAME in row["description"] and '\\"{him/her}\\"' not in row["description"]
    assert '"{him/her}"' in row["description"]
    from vf2_how_to_use import guide
    assert "{him/her}" in guide("fix_vanilla_game_bugs").text


# ===================================================================== with the core exe
def test_every_site_is_proved_against_the_b200_executable():
    model = MG.validate(core_exe_bytes())
    assert (SRC / "b200mailhint_sites.h").read_text() == MG.render_header(model)


def _damaged(off_in_pin: int, pin_name: str = "ms_mail_click") -> bytes:
    data = bytearray(core_exe_bytes())
    exe = MG.G.Exe(bytes(data))
    p = pin(pin_name)
    for _name, va, raw, _ch, _vs in exe.sections:
        if va <= p.va < va + len(raw):
            sect = next(s for s in exe.pe.sections if s.VirtualAddress + exe.base == va)
            data[sect.PointerToRawData + p.va - va + off_in_pin] ^= 0xFF
    return bytes(data)


def test_a_damaged_executable_is_refused():
    exe = MG.G.Exe(core_exe_bytes())
    p = pin("ms_mail_click")
    mask = MG.G.pin_mask(p, exe)
    off = next(i for i in range(0x1B5, len(p.bytes)) if not mask[i])        # a pinned byte of the hint's push
    with pytest.raises(MG.SiteError):
        MG.validate(_damaged(off))


def test_every_matrix_executable_resolves():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    others = sorted(glob.glob(pattern)) if pattern else []
    if not others:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set")
    model = MG.validate(core_exe_bytes())
    for path in others:
        got = MG.validate_variant(Path(path).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), path


# ===================================================================== the DLL under emulation
def _build(kind: str, out_dir: Path) -> Path:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200mailhint.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=dict(os.environ, VF2_MAILHINT_BUILD_DIR=str(out_dir)))
    assert r.returncode == 0, r.stdout + r.stderr
    target = out_dir / ("vf2mailhint_b200_test.dll" if kind == "test" else "vf2mailhint_b200.dll")
    assert target.is_file()
    return target


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    core_exe_bytes()
    out = tmp_path_factory.mktemp("mailhint")
    return {"test": _build("test", out), "release": _build("", out)}


def test_the_shipped_build_has_no_test_entry_points(built):
    data = built["release"].read_bytes()
    assert b"B200MailHint_Startup" in data and b"B200MailHint_TestPlan" not in data
    assert b"B200MailHint_TestPlan" in built["test"].read_bytes()


def _record_va(exe) -> int:
    """The link VA of the string table's {71Fh, "eString_DropPeepForEmail", text, 0} record."""
    for name, va0, raw, _ch, _vs in exe.sections:
        if name not in (".data", ".rdata"):
            continue
        for k in range(0, len(raw) - 16, 4):
            i, n, t, z = struct.unpack_from("<IIII", raw, k)
            if i == S.HINT_ID and not z and exe.base < n < exe.base + 0x1000000 and exe.cstr(n) == S.HINT_KEY.encode():
                return va0 + k
    raise AssertionError("no string record for the hint")


CLICK = (500, 400)                     # a point in the world: nobody is under it (every villager's size is 0 x 0)


class World:
    """The REAL core executable and the REAL DLL in one emulated process: the main scene and the household.

    plan (the test DLL): B200MailHint_TestPlan plans, and the test writes the two calls itself when `hooked`;
    startup (the SHIPPED DLL): nothing is written by the test, B200MailHint_Startup resolves, plans and applies (its
    VirtualProtect calls, counted from 1, fail when listed in `fail_protect`); `damage` (a pin name) changes one
    pinned byte of that run in the live image first."""

    def __init__(self, dll, delta=0, hooked=True, startup=False, fail_protect=(), damage=None):
        from b200_time_emu import Emu
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EBP, \
            UC_X86_REG_ESI, UC_X86_REG_ESP
        self.regs = (UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX, UC_X86_REG_EBP, UC_X86_REG_ESI, UC_X86_REG_ESP)
        self.e = e = Emu(CORE_EXE, str(dll), delta)
        self.protects, self.fail_protect = [], set(fail_protect)
        e.imports.update({
            "VirtualProtect": self._protect,
            "FlushInstructionCache": lambda em: (1, 12),
            "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
        })
        x = MG.G.Exe(core_exe_bytes())
        model = MG.validate(core_exe_bytes())
        self.hook_sites = [MG.resolve(x, model)[name] + delta for name in S.CALL_HOOKS]
        if damage:
            p = pin(damage)
            mask = MG.G.pin_mask(p, x)
            off = next(i for i in range(len(p.bytes) - 1, 0, -1) if not mask[i])
            e.write(e.a(p.va) + off, bytes([p.bytes[off] ^ 0xFF]))
        self.stock_calls = [e.read(va, 5) for va in self.hook_sites]           # (after any damage)
        if startup:
            self.started = e.call(e.dll_export(S.STARTUP_EXPORT))
        else:
            out, sites = e.alloc(4 * 16), e.alloc(4 * 16)
            self.planned = e.call(e.dll_export("B200MailHint_TestPlan"), [out, sites])
            self.sites = {name: e.r32(sites + 4 * i) for i, name in enumerate(model.sites)}
            self.writes = [(e.r32(out + 8 + 8 * i), e.r32(out + 12 + 8 * i)) for i in range(e.r32(out + 4))]
            if hooked:
                for va, handler in self.writes:
                    e.write(va, b"\xE8" + struct.pack("<i", handler - (va + 5)))
        click = pin("ms_mail_click").va
        self.start = e.a(click)
        self.say = e.r32(e.a(click + 0x1BC))                                   # mov ecx, CDealerSay (relocated)
        self.manager = e.r32(e.a(click + 0x39))                                # mov ecx, CVillagerManager
        self.gs = e.alloc(0x26000)
        self.scene = e.alloc(0x200)
        e.w32(self.scene + 0x14, self.gs)                                      # theMainScene's game state
        get_gs = MG.G.call_target(x, pin("ds_say_line").va + 0x42)            # theGameState::Get
        get_sm = MG.G.call_target(x, pin("ds_say_line").va + 0x06)            # theStringManager::Get
        get_line = MG.G.call_target(x, pin("ds_say_line").va + 0x10)          # theStringManager::GetString
        assert x.read(get_gs + 0x23, 1) == b"\xA1" and x.read(get_sm + 0x23, 1) == b"\xA1"
        gs_global = x.u32(get_gs + 0x24)                                       # mov eax, [theGameState instance]
        sm_global = x.u32(get_sm + 0x24)                                       # mov eax, [theStringManager instance]
        index = x.u32(get_line + 0x20)                                         # mov eax, [ecx*4 + the index]
        e.w32(e.a(gs_global), self.gs)
        e.w32(e.a(sm_global), e.alloc(0x40))
        self.record = e.a(_record_va(x))
        e.w32(e.a(index) + 4 * S.HINT_ID, self.record)
        self.sizes = e.alloc(16)                                               # every villager is 0 x 0 pixels
        self.envelope = True
        seams = {
            MG.G.call_target(x, click + 0xD5): lambda em: (0, 4),              # CWorldView: the view's position
            MG.G.call_target(x, click + 0xE7): lambda em: (0, 8),              # GetBallNearPoint: no ball
            MG.G.call_target(x, click + 0x12C): lambda em: (int(self.envelope), 16),   # PointOnAnimation(1Eh)
            MG.G.call_target(x, click + 0x171): lambda em: (0, 12),            # CWorldView: to the computer
            MG.G.call_target(x, click + 0x197): lambda em: (0, 0),
            MG.G.call_target(x, click + 0x1A1): lambda em: (0, 0),
            MG.G.call_target(x, click + 0x1AF): lambda em: (0, 8),
            MG.G.call_target(x, pin("vm_check_click").va + 0x89): lambda em: (self.sizes, 4),   # Dimensions
            MG.G.call_target(x, pin("vm_check_click").va + 0xD3): lambda em: (self.sizes, 4),   # FeetPos
            MG.G.call_target(x, pin("ds_say_line").va + 0x49): lambda em: (100, 0),  # GetSecondsFromGameStart
        }
        for target, fn in seams.items():
            e.seam(target, fn)

    def _protect(self, em):
        """VirtualProtect(address, size, new, &old): 1 (done) unless this call's number is in fail_protect."""
        self.protects.append((em.arg(0), em.arg(2)))
        if len(self.protects) in self.fail_protect:
            return 0, 16
        if em.arg(3):
            em.w32(em.arg(3), 0x20)                                            # PAGE_EXECUTE_READ before
        return 1, 16

    def calls_now(self) -> list:
        return [self.e.read(va, 5) for va in self.hook_sites]

    def member(self, slot: int, name: bytes, gender: int, home: bool = True, alive: bool = True,
               no_click: bool = False):
        v = self.manager + S.VILLAGER_ARRAY_OFFSET + slot * S.VILLAGER_STRIDE
        self.e.write(v + S.VILLAGER_NAME, name + b"\0")
        self.e.w32(v + S.VILLAGER_GENDER, gender)
        self.e.write(v + S.VILLAGER_ACTIVE, b"\x01")
        self.e.write(v + S.VILLAGER_LEFT_HOME, b"\x00" if home else b"\x01")
        self.e.write(v + S.VILLAGER_NO_CLICK, b"\x01" if no_click else b"\x00")
        self.e.w32(v + S.VILLAGER_HEALTH, 100 if alive else 0)

    def translate(self, text: bytes):
        """The record's override, as vf2tr_b200.dll sets it."""
        self.e.w32(self.record + 12, self.e.fake_code(text + b"\0"))

    def click(self, selected: int = -1) -> bytes:
        """A click in the world on the envelope with `selected` selected; the hint it shows."""
        e = self.e
        eax, ecx, edx, ebp, esi, esp = self.regs
        from b200_time_emu import SENTINEL
        e.w32(self.gs + S.GS_FOCUS, selected)
        e.write(self.say, b"\0" * S.HINT_BYTES)
        # HandleMouseDown's frame as its prologue left it: the caller's ebp and return address (the sentinel), its two
        # arguments, the SEH link it puts back into fs:[0], the scene it reloads into esi after the hint ([ebp-28h])
        # and the three registers its epilogue pops. The run goes on after the hint through the game's own code to
        # the function's `ret 8`.
        frame, caller_ebp = e.sp_top - 0x100, 0x13579BDF
        stack = [(frame, caller_ebp), (frame + 4, SENTINEL), (frame + 8, CLICK[0]), (frame + 12, CLICK[1]),
                 (frame - 0x0C, 0xFFFFFFFF), (frame - 0x28, self.scene)]
        e.run_frame(self.start, {ecx: CLICK[0], eax: CLICK[1], edx: 0, esi: self.scene, ebp: frame, esp: frame - 0x60},
                    stack)
        assert e.reg(ebp) == caller_ebp and e.reg(esp) == frame + 16        # returned through its own `ret 8`
        assert e.reg(eax) & 0xFF == 0                                         # HandleMouseDown's answer: not handled
        assert e.rs32(self.gs + S.GS_FOCUS) == -1                             # the click cleared the selection
        assert e.r32(self.say + S.SAY_TIMER) == 105                           # the game's own Say set its timer
        return e.read(self.say, S.HINT_BYTES).split(b"\0")[0]

    def status(self) -> dict:
        at = self.e.dll_export("B200MailHint_Status")
        keys = ("magic", "version", "resolved", "installed", "writeMask", "named", "open", "protectMask")
        return {k: self.e.r32(at + 4 * i) for i, k in enumerate(keys)}

    def kept(self) -> int:
        return struct.unpack("<i", struct.pack("<I", self.e.call(self.e.dll_export("B200MailHint_TestKept"))))[0]


@pytest.mark.parametrize("delta", DELTAS)
def test_the_plan_is_the_two_calls(built, delta):
    w = World(built["test"], delta, hooked=False)
    assert w.planned == 1
    want = MG.resolve(MG.G.Exe(core_exe_bytes()), MG.validate(core_exe_bytes()))
    for name, va in want.items():
        assert w.sites[name] == va + delta, name              # every site, relocated with the image
    assert [va for va, _h in w.writes] == [w.sites[name] for name in S.CALL_HOOKS]
    handlers = [h for _va, h in w.writes]
    assert all(0x30000000 <= h < 0x31000000 for h in handlers) and len(set(handlers)) == 2   # KeepFocus and SayHint


@pytest.fixture(params=DELTAS)
def fixed(built, request):
    return World(built["test"], request.param)


def test_the_stock_code_shows_the_braces(built):
    """Without the DLL: the bug, whoever is selected or at home."""
    w = World(built["test"], hooked=False)
    w.member(0, b"Anna", 1)
    assert w.click(selected=0) == STOCK
    w.member(1, b"Ben", 0)
    assert w.click() == STOCK


def test_the_selected_member_is_named(fixed):
    w = fixed
    w.member(0, b"Anna", 1)
    w.member(1, b"Ben", 0)
    w.member(2, b"Cleo", 1)
    assert w.click(selected=0) == b"Drag her to the computer to read message!" and w.kept() == 0
    assert w.click(selected=1) == b"Drag him to the computer to read message!" and w.kept() == 1
    assert w.status()["named"] == 2 and w.status()["installed"] == 0       # the test build plans, never installs


def test_with_nobody_selected_the_one_at_home_is_named(fixed):
    w = fixed
    w.member(0, b"Anna", 1, home=False)                                    # at college
    w.member(4, b"Dora", 1, alive=False)
    w.member(7, b"Ben", 0)
    assert w.click() == b"Drag him to the computer to read message!" and w.kept() == -1
    assert w.click(selected=0) == b"Drag him to the computer to read message!"   # one who left home is not used


def test_several_at_home_and_nobody_selected_say_him_her(fixed):
    w = fixed
    w.member(0, b"Anna", 1)
    w.member(1, b"Ben", 0)
    assert w.click() == b"Drag him/her to the computer to read message!"
    assert w.click(selected=29) == b"Drag him/her to the computer to read message!"   # an empty slot
    assert w.status()["open"] == 2 and w.status()["named"] == 0


def test_a_member_the_click_skips_is_not_at_home(fixed):
    """The byte +1BB50h: CheckForVillagerClick skips such a member, and so does the hint."""
    w = fixed
    w.member(0, b"Anna", 1, no_click=True)
    w.member(1, b"Ben", 0)
    assert w.click() == b"Drag him to the computer to read message!"      # Anna does not count: Ben is the one
    assert w.click(selected=0) == b"Drag him to the computer to read message!"   # nor when she was selected
    w.member(1, b"Ben", 0, no_click=True)
    assert w.click() == b"Drag him/her to the computer to read message!"  # nobody the player could click


@pytest.mark.parametrize("visitor", [30, 33, 36])
def test_a_selected_visitor_is_never_named(fixed, visitor):
    w = fixed
    w.member(visitor, b"Vera", 1)                                           # a visitor's slot, set up as at home
    assert w.click(selected=visitor) == b"Drag him/her to the computer to read message!"
    assert w.kept() == visitor                                             # kept, but not a family member
    w.member(2, b"Ben", 0)
    assert w.click(selected=visitor) == b"Drag him to the computer to read message!"   # the one family member


def test_a_translation_is_filled_the_same_way(fixed):
    w = fixed
    w.translate(b"Glissez-{le/la} vers l'ordinateur pour lire le message !")
    w.member(0, b"Anna", 1)
    w.member(1, b"Ben", 0)
    assert w.click(selected=0) == b"Glissez-la vers l'ordinateur pour lire le message !"
    assert w.click(selected=1) == b"Glissez-le vers l'ordinateur pour lire le message !"
    assert w.click() == b"Glissez-le/la vers l'ordinateur pour lire le message !"
    w.translate(b"Bring {him/her} to {name}'s computer {")
    assert w.click() == b"Bring him/her to {name}'s computer {"           # any other brace is kept


def test_any_other_click_is_unchanged(fixed):
    w = fixed
    w.member(0, b"Anna", 1)
    w.envelope = False                                                     # not on the envelope: no hint
    e = w.e
    eax, ecx, edx, ebp, esi, esp = w.regs
    e.w32(w.gs + S.GS_FOCUS, 0)
    frame = e.sp_top - 0x100
    # the run leaves the pinned code at the envelope test's jump; stop there
    from b200_time_emu import SENTINEL
    miss = e.a(pin("ms_mail_click").va + 0x1CD)
    e.write(miss, b"\x68" + struct.pack("<I", SENTINEL) + b"\xC3")
    e.run_frame(w.start, {ecx: CLICK[0], eax: CLICK[1], edx: 0, esi: w.scene, ebp: frame, esp: frame - 0x60},
                [(frame + 8, CLICK[0]), (frame + 12, CLICK[1])])
    assert e.read(w.say, 1) == b"\0" and w.status()["named"] == 0 and w.status()["open"] == 0
    assert w.kept() == 0                                                   # the thunk only kept the selection


# ===================================================================== the shipped DLL's own install
@pytest.mark.parametrize("delta", DELTAS)
def test_the_shipped_dll_installs_itself_and_names_the_person(built, delta):
    w = World(built["release"], delta, startup=True)
    assert w.started == 1
    st = w.status()
    assert (st["magic"], st["version"], st["resolved"], st["installed"]) == (S.STATUS_MAGIC, 2, 1, 1)
    assert st["writeMask"] == 0b11 and st["protectMask"] == 0
    assert [va for va, _new in w.protects] == [w.hook_sites[0]] * 2 + [w.hook_sites[1]] * 2   # write, put back
    assert [new for _va, new in w.protects] == [0x40, 0x20, 0x40, 0x20]
    for now, stock in zip(w.calls_now(), w.stock_calls):
        assert now != stock and now[0] == 0xE8                             # each call now goes into the DLL
    w.member(0, b"Anna", 1)
    w.member(1, b"Ben", 0)
    assert w.click(selected=0) == b"Drag her to the computer to read message!"
    assert w.click() == b"Drag him/her to the computer to read message!"
    assert w.e.call(w.e.dll_export(S.STARTUP_EXPORT)) == 1 and len(w.protects) == 4   # once only


def test_a_failed_second_write_takes_the_first_back(built):
    w = World(built["release"], startup=True, fail_protect={3})            # the second hook's page stays read-only
    assert w.started == 0
    st = w.status()
    assert st["resolved"] == 1 and st["installed"] == 0 and st["writeMask"] == 0 and st["protectMask"] == 0
    assert w.calls_now() == w.stock_calls                                  # the first hook was taken back
    assert len(w.protects) == 5 and w.protects[3][0] == w.hook_sites[0]    # by a write of its own
    w.member(0, b"Anna", 1)
    assert w.click(selected=0) == STOCK                                    # the stock game, as before


def test_a_failed_restore_still_counts_the_hook(built):
    """The bytes were written; only the page's protection could not be put back: the hook is installed and said so."""
    w = World(built["release"], startup=True, fail_protect={2})
    assert w.started == 1
    st = w.status()
    assert st["installed"] == 1 and st["writeMask"] == 0b11 and st["protectMask"] == 0b01
    w.member(0, b"Anna", 1)
    assert w.click(selected=0) == b"Drag her to the computer to read message!"


def test_a_roll_back_whose_restore_fails_is_still_taken_back(built):
    w = World(built["release"], startup=True, fail_protect={3, 5})
    assert w.started == 0
    st = w.status()
    assert st["installed"] == 0 and st["writeMask"] == 0 and st["protectMask"] == 0b01
    assert w.calls_now() == w.stock_calls


def test_a_roll_back_that_cannot_write_is_reported(built):
    """The second hook fails and the first cannot be taken back: the status says the first is still there."""
    w = World(built["release"], startup=True, fail_protect={3, 4})
    assert w.started == 0
    st = w.status()
    assert st["installed"] == 0 and st["writeMask"] == 0b01
    assert w.calls_now()[0] != w.stock_calls[0] and w.calls_now()[1] == w.stock_calls[1]


@pytest.mark.parametrize("damage", [p.name for p in S.PINS])
def test_a_pin_that_is_not_found_installs_nothing(built, damage):
    w = World(built["release"], startup=True, damage=damage)
    assert w.started == 0
    st = w.status()
    assert st["resolved"] == 0 and st["installed"] == 0 and st["writeMask"] == 0
    assert w.protects == [] and w.calls_now() == w.stock_calls             # not one byte of the game was touched


@pytest.mark.parametrize("text, want", [
    (b"Drag {him/her} here", b"Drag him/her here"),
    (b"{il/2/elle} et {le/la}", b"il/elle et le/la"),
    (b"{name} {a/b/c} {x/y", b"{name} {a/b/c} {x/y"),
    (b"{a{b/c}/d}", b"{ab/c/d}"),
    (b"{}", b"{}"),
])
def test_open_choices(built, text, want):
    from b200_time_emu import Emu
    e = Emu(CORE_EXE, str(built["test"]))
    buf = e.alloc(0x100)
    e.write(buf, text + b"\0")
    e.call(e.dll_export("B200MailHint_TestOpen"), [buf, 0x100])
    assert e.read(buf, 0x100).split(b"\0")[0] == want
