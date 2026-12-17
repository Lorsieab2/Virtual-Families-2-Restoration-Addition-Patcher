"""Scenarios for the B200 Time Controls DLL, run under tests/b200_time_emu.py.

Every function takes a fresh World and raises AssertionError on a wrong result
(the mutation tests rely on that: a mutated DLL must make at least one scenario
raise). Addresses given as 0x4xxxxx..0x7xxxxx are B200 link-time VAs; World.a()
rebases them for the executable's load delta.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime" / "tools"))
import gen_b200_time_sites as G

from b200_time_emu import EmuError, Emu, SENTINEL, TEB_BASE, u32
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)

# ---- B200 link-time addresses the scenarios drive (all proved by runtime/b200_time_sites.py)
SPEED_FIELD = 0x25B18

# ---- dialog control ids of the DLL's own Windows dialog
ID_STATUS, ID_PAUSE, ID_RESUME, ID_SLOW, ID_NORMAL, ID_FAST, ID_X5, ID_X10, ID_WARP = range(560, 569)
WM_INITDIALOG, WM_COMMAND = 0x110, 0x111


_PROVED = {}


def proved(exe_path):
    """(model of the core variant, derived sites of this executable, pin locations), cached.
    The model always comes from the core variant (VF2_B200_CORE_EXE); `exe_path` may be any variant."""
    key = str(exe_path)
    if key not in _PROVED:
        import os
        core = os.environ.get("VF2_B200_CORE_EXE") or key
        model = G.validate(Path(core).read_bytes())
        exe = G.Exe(Path(key).read_bytes())
        _PROVED[key] = (model, G.resolve(exe, model), G.locate(exe, model))
    return _PROVED[key]


class World:
    """One emulated process: the B200 core exe + the test DLL, optionally with the plan applied."""

    def __init__(self, exe, dll, delta=0, install=True, native_scan=True):
        self.e = Emu(exe, dll, delta)
        self.delta = delta
        self.exe_path = str(exe)
        self.dll_path = str(dll)
        self.model, self.sites, self.pin_locs = proved(self.exe_path)
        if native_scan:
            self._native_scan()
        self.now = 1_000_000
        self.native_handle = []        # (message, param) the ORIGINAL HandleMessage was given
        self.native_handle_result = 0
        self.native_saves = []         # (slot, speed field, CGameTime speed) at each original Save
        self.native_loads = []
        self.load_sets_field = None    # the speed field a Load restores from the "file"
        self.load_result = 1
        self.button_ctors = []
        self.button_texts = []
        self.added = []
        self.plan = None
        self.orig_code = [(addr, self.e.read(addr, size)) for addr, size in self._code_ranges()]
        self.text_snapshot = self._snapshot()
        self._seams()
        # the game's state object and CGameTime
        self.state = self.e.alloc(0x26400)
        self.e.w32(self.s("GAME_STATE_INSTANCE_PTR"), self.state)
        self.set_gametime(10)
        self.e.w32(self.state + SPEED_FIELD, 10)
        if install:
            self.install()

    def a(self, va):
        return self.e.a(va)

    def s(self, name):
        """Live address of a derived site of THIS executable."""
        return self.sites[name] + self.delta

    def options_vtable(self):
        return self.s("OPTIONS_SLOT_HANDLE_MESSAGE") - 12

    def game_state_vtable(self):
        return self.s("GAME_STATE_SLOT_LOAD") - 13 * 4

    def _native_scan(self):
        """Replace the DLL's byte-by-byte ScanPattern (a million iterations per pin, far too slow to
        emulate for every scenario) with a native one; the rest of the resolver still runs under unicorn.
        test_resolver_scans_under_the_emulator runs the real scan once."""
        import re as _re
        e = self.e
        addr = e.call(e.dll_export("B200Time_TestScanAddress"))

        def scan(emu):
            base, size, pat, mask, length, hits = (emu.arg(i) for i in range(6))
            data = emu.read(base, size)
            p, m = emu.read(pat, length), emu.read(mask, length)
            rx = _re.compile(b"".join(b"." if w else _re.escape(bytes([b])) for b, w in zip(p, m)), _re.DOTALL)
            first = 0
            count = emu.r32(hits)
            for mt in rx.finditer(data):
                if not count:
                    first = base + mt.start()
                count += 1
                if count >= 2:
                    break
            emu.w32(hits, count)
            return first, 0
        e.seam_live(addr, scan)

    # ------------------------------------------------------------------ image snapshots
    def _code_ranges(self):
        pe = self.e.exe
        return [(self.e.base + s.VirtualAddress, min(s.Misc_VirtualSize, s.SizeOfRawData))
                for s in pe.sections if s.Name.rstrip(b"\0") in (b".text", b".rdata")]

    def _snapshot(self):
        h = hashlib.sha256()
        for addr, size in self._code_ranges():
            h.update(self.e.read(addr, size))
        return h.hexdigest()

    def code_unchanged(self):
        return self._snapshot() == self.text_snapshot

    def changed_code_bytes(self):
        out = set()
        for (addr, was) in self.orig_code:
            now = self.e.read(addr, len(was))
            if now != was:
                out.update(addr + i for i in range(len(was)) if now[i] != was[i])
        return out

    # ------------------------------------------------------------------ plan
    def test_plan(self, enabled=True):
        out = self.e.alloc(0x400)
        status = self.e.call(self.e.dll_export("B200Time_TestPlan"), (1 if enabled else 0, out))
        status = struct.unpack("<i", struct.pack("<I", status & 0xFFFFFFFF))[0]
        count = self.e.r32(out + 4)
        writes = []
        for i in range(count):
            va, ln, data, b0, b1 = [self.e.r32(out + 8 + i * 20 + 4 * k) for k in range(5)]
            writes.append({"va": va, "len": ln, "data": bool(data),
                           "bytes": (struct.pack("<II", b0, b1))[:ln]})
        return status, writes

    def install(self):
        status, writes = self.test_plan(True)
        assert status == 1, f"the plan was refused (status {status})"
        for w in writes:
            self.e.write(w["va"], w["bytes"])
        self.plan = writes
        return writes

    # ------------------------------------------------------------------ seams
    def _seams(self):
        e = self.e
        e.seam(self.sites["STATE_NOW"], lambda emu: (self.now, 0))                # state->Now() (real clock reader)
        e.seam(self.sites["GAME_TIME_SECONDS"], lambda emu: (self.now & 0xFFFFF, 0))  # CGameTime::Seconds()

        def native_handle(emu):
            self.native_handle.append((emu.arg(0), emu.arg(1)))
            return self.native_handle_result, 8
        e.seam(self.sites["OPTIONS_HANDLE_MESSAGE"], native_handle)

        def native_save(emu):
            st = emu.ecx
            self.native_saves.append((emu.arg(0), emu.rs32(st + SPEED_FIELD), emu.rs32(self.s("GAME_TIME") + 0x20)))
            return 1, 4
        e.seam(self.sites["GAME_STATE_SAVE"], native_save)

        def native_load(emu):
            st = emu.ecx
            self.native_loads.append(emu.arg(0))
            if self.load_sets_field is not None:
                emu.w32(st + SPEED_FIELD, self.load_sets_field)
            return self.load_result, 4
        e.seam(self.sites["GAME_STATE_LOAD"], native_load)

        e.seam(self.sites["GAME_NEW"], lambda emu: (emu.alloc(emu.arg(0)), 0))                  # operator new
        self.gfx = e.alloc(64)
        e.seam(self.sites["GRAPHICS_GET"], lambda emu: (self.gfx, 0))                               # GraphicsManager::Get

        def image_grid(emu):
            assert emu.ecx == self.gfx, "GetImageGrid was not called on the graphics manager"
            return 0x10000000 + emu.arg(0), 4
        e.seam(self.sites["GRAPHICS_GET_IMAGE_GRID"], image_grid)

        def button_ctor(emu):
            args = [emu.arg(i) for i in range(6)]
            self.button_ctors.append({"this": emu.ecx, "id": args[0], "grid": args[1],
                                      "x": struct.unpack("<i", struct.pack("<I", args[2]))[0],
                                      "y": struct.unpack("<i", struct.pack("<I", args[3]))[0],
                                      "scene": args[4], "flag": args[5]})
            return emu.ecx, 0x18
        e.seam(self.sites["BUTTON_CTOR"], button_ctor)

        def set_text(emu):
            self.button_texts.append({"button": emu.ecx, "text": emu.cstr(emu.arg(0)),
                                      "c": (emu.arg(1), emu.arg(2), emu.arg(3)), "font": emu.arg(4)})
            return 0, 0x14
        e.seam(self.sites["BUTTON_SET_TEXT"], set_text)

        def add_control(emu):
            self.added.append((emu.ecx, emu.arg(0)))
            return 0, 4
        e.seam(self.sites["SCENE_ADD_CONTROL"], add_control)

    # ------------------------------------------------------------------ small helpers
    def gametime(self):
        return self.e.rs32(self.s("GAME_TIME") + 0x20)

    def set_gametime(self, speed):
        self.e.w32(self.s("GAME_TIME") + 0x20, speed)
        self.e.w32(self.s("GAME_TIME") + 0x24, speed)

    def field(self):
        return self.e.rs32(self.state + SPEED_FIELD)

    def set_field(self, v):
        self.e.w32(self.state + SPEED_FIELD, v)

    def vtable_slot(self, vtable_live, slot):
        return self.e.r32(vtable_live + 4 * slot)

    def test_time(self, op, arg=0):
        r = self.e.call(self.e.dll_export("B200Time_TestTime"), (op, arg))
        return struct.unpack("<i", struct.pack("<I", r))[0]

    # ------------------------------------------------------------------ money and the store's Time Warp row
    def money(self) -> float:
        """CMoney's balance (the double at its first field), as the game keeps it."""
        return struct.unpack("<d", self.e.read(self.s("MONEY"), 8))[0]

    def set_money(self, v: float):
        self.e.write(self.s("MONEY"), struct.pack("<d", v))

    def time_warp_row_price(self) -> int:
        """Live address of the price field of the store's Time Warp itemInfo row (id 112h, owned flag -1,
        1 use, price), found in THIS executable's mapped image (each variant links it elsewhere)."""
        want = struct.pack("<IiI", 0x112, -1, 1)
        hits = []
        for sec in self.e.exe.sections:
            if sec.Characteristics & 0x20000000:
                continue
            base = self.e.base + sec.VirtualAddress
            data = self.e.read(base, min(sec.Misc_VirtualSize, sec.SizeOfRawData))
            j = data.find(want)
            while j >= 0:
                if j % 4 == 0:
                    hits.append(base + j + 12)
                j = data.find(want, j + 1)
        assert len(hits) == 1, f"the Time Warp's itemInfo row found {len(hits)} times"
        return hits[0]

    def template_texts(self, tmpl: int) -> str:
        """A dialog template read as UTF-16 (every string in it starts on a WORD boundary)."""
        return self.e.read(tmpl, 0x1000).decode("utf-16-le", "replace")

    def messages(self):
        return [c for c in self.e.calls if c[0] == "MessageBoxW"]

    def villager_bytes(self) -> bytes:
        """Every villager record of the manager, byte for byte."""
        return self.e.read(self.villager_base(0), 30 * 0x1CC0C)

    def with_free_section(self, byte):
        """A fresh World on a copy of this executable that carries a 1-byte .vf2free section holding `byte`
        (the Free and Guaranteed Cheats contract); None = the executable as built (no such section)."""
        exe = self.exe_path if byte is None else free_section_copy(self.exe_path, byte)
        return World(exe, self.dll_path, self.delta, install=True)

    # ------------------------------------------------------------------ villagers
    def villager_base(self, k):
        return self.s("VILLAGER_MANAGER") + 0x1CC70 + k * 0x1CC0C

    def set_villager(self, k, active=1, left=0, health=100, age=100, acc=0, behind=1300):
        b = self.villager_base(k)
        e = self.e
        e.write(b + 0x1BB84, bytes([active]))
        e.write(b + 0x1BB88, bytes([left]))
        e.w32(b + 0x6B00, health)
        e.w32(b + 0x6A54, age)
        e.w32(b + 0x6AF4, acc)
        e.w32(b + 0x6AF8, self.now - behind)

    def age(self, k):
        return self.e.rs32(self.villager_base(k) + 0x6A54)

    def acc(self, k):
        return self.e.rs32(self.villager_base(k) + 0x6AF4)

    def run_timeflow(self):
        self.e.call(self.s("TIMEFLOW"), (0,), ecx=self.s("VILLAGER_MANAGER"))

    # ------------------------------------------------------------------ the dialog procedure
    def open_time_dialog(self):
        before = len(self.e.dialogs)
        dialog = self.make_dialog()
        self.native_handle.clear()
        self.call_handle_message(dialog, 8, 9)
        assert len(self.e.dialogs) == before + 1, "clicking the Time Controls button did not open the dialog"
        tmpl, owner, proc = self.e.dialogs[-1]
        self.proc = proc
        assert self.dlg(WM_INITDIALOG, 0, 0) == 1
        return tmpl, owner

    def dlg(self, msg, wp, lp):
        return self.e.call(self.proc, (0x777, msg, wp, lp))

    def press(self, control_id):
        assert self.dlg(WM_COMMAND, control_id, 0) == 1
        return self.e.status_text

    # ------------------------------------------------------------------ the options dialog object
    def make_dialog(self):
        e = self.e
        d = e.alloc(0x400)
        e.w32(d, self.options_vtable())
        e.w32(d + 0x14, 0)
        e.w32(d + 0x18, 0)
        e.w32(d + 0x1C, 640)
        e.w32(d + 0x20, 498)
        e.w32(d + 0x80, self.state)
        # theStringManager: fonts at [mgr + 0x10 + 4 * i]
        mgr = e.alloc(64)
        for i in range(4):
            e.w32(mgr + 0x10 + 4 * i, 0xF0000000 + i)
        e.w32(d + 0xB4, mgr)
        # the Done button: a vtable whose slot 3 returns its width and slot 4 its height
        width = e.fake_code(b"\xB8" + struct.pack("<I", 144) + b"\xC3")
        height = e.fake_code(b"\xB8" + struct.pack("<I", 34) + b"\xC3")
        vt = e.alloc(64)
        e.w32(vt + 12, width)
        e.w32(vt + 16, height)
        done = e.alloc(64)
        e.w32(done, vt)
        e.w32(d + 0xD4, done)
        e.w32(self.s("OPTIONS_TEXT_COLOUR"), 0xAABBCCDD)
        self.mgr = mgr
        return d

    def call_handle_message(self, dialog, message, param):
        slot = self.vtable_slot(self.options_vtable(), 3)
        return self.e.call(slot, (message, param), ecx=dialog) & 0xFFFFFFFF

    def run_ctor_tail(self, dialog):
        """Run the REAL constructor tail (from `push esi; mov ecx,ebx; call AddControl` of the last
        check box to its `ret 8`) with a frame laid out as the constructor builds it."""
        e = self.e
        box = e.alloc(0x40)
        blob = e.alloc(0x40)
        e.w32(box + 0x10, blob)
        self.box, self.blob = box, blob
        frame = e.sp_top - 0x40
        stack = [(frame, 0xDEAD0000), (frame + 4, SENTINEL), (frame + 8, 0x11), (frame + 0xC, 0x22),
                 (frame - 4, 0xFFFFFFFF), (frame - 8, 0), (frame - 0xC, 0xFFFFFFFF),
                 (frame - 0x18, 0xB1B1B1B1), (frame - 0x1C, 0x51515151), (frame - 0x20, 0xD1D1D1D1),
                 (frame - 0x24, 0xC0C0C0C0)]
        e.write(self.state + 0x25B0A, b"\x01")
        e.run_frame(self.s("CTOR_TAIL"), {
            UC_X86_REG_EBX: dialog, UC_X86_REG_ESI: box, UC_X86_REG_EDI: 0xAAAA0001,
            UC_X86_REG_EBP: frame, UC_X86_REG_ESP: frame - 0x24,
        }, stack)
        return frame


# ====================================================================== the .vf2free contract, on a copy
_FREE_COPIES = {}


def add_section(data: bytes, name: bytes, payload: bytes, characteristics: int) -> bytes:
    """`data` (a PE file) with one more section at the end of the image. When the headers have no room for
    one more section header, every section's file data moves down by one file alignment (the image, its
    addresses and its relocations are unchanged: only file offsets move)."""
    import pefile
    pe = pefile.PE(data=data)
    fa, sa = pe.OPTIONAL_HEADER.FileAlignment, pe.OPTIONAL_HEADER.SectionAlignment
    align = lambda v, a: (v + a - 1) // a * a  # noqa: E731
    out = bytearray(data)
    last = pe.sections[-1]
    header_at = last.get_file_offset() + 40
    headers = pe.OPTIONAL_HEADER.SizeOfHeaders
    shift = 0
    if header_at + 40 > headers:
        shift = align(header_at + 40 - headers, fa)
        assert headers + shift <= min(s.VirtualAddress for s in pe.sections), "the headers cannot grow"
        assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size, "a signed file"
        out[headers:headers] = b"\0" * shift
        struct.pack_into("<I", out, pe.OPTIONAL_HEADER.get_file_offset() + 60, headers + shift)
        for s in pe.sections:
            if s.PointerToRawData:
                struct.pack_into("<I", out, s.get_file_offset() + 20, s.PointerToRawData + shift)
        for d in getattr(pe, "DIRECTORY_ENTRY_DEBUG", []):
            if d.struct.PointerToRawData:
                struct.pack_into("<I", out, d.struct.get_file_offset() + shift + 24, d.struct.PointerToRawData + shift)
    va = align(last.VirtualAddress + max(last.Misc_VirtualSize, last.SizeOfRawData), sa)
    raw_at = align(len(out), fa)
    raw = payload + b"\0" * (align(len(payload), fa) - len(payload))
    out += b"\0" * (raw_at - len(out)) + raw
    struct.pack_into("<8sIIIIIIHHI", out, header_at, name.ljust(8, b"\0"), len(payload), va, len(raw), raw_at,
                     0, 0, 0, 0, characteristics)
    struct.pack_into("<H", out, pe.FILE_HEADER.get_file_offset() + 2, pe.FILE_HEADER.NumberOfSections + 1)
    struct.pack_into("<I", out, pe.OPTIONAL_HEADER.get_file_offset() + 56, align(va + len(payload), sa))
    return bytes(out)


def free_section_copy(exe_path, byte: int) -> str:
    """A copy of the executable with the patcher's .vf2free section (initialised data, read/write, 1 byte)."""
    import tempfile
    key = (str(exe_path), byte)
    if key not in _FREE_COPIES:
        data = add_section(Path(exe_path).read_bytes(), b".vf2free", bytes([byte]), 0xC0000040)
        folder = Path(tempfile.mkdtemp(prefix="vf2free"))
        path = folder / Path(exe_path).name
        path.write_bytes(data)
        _FREE_COPIES[key] = str(path)
    return _FREE_COPIES[key]


# ====================================================================== scenarios
def scenario_plan_matches_the_sites(w: World):
    """The plan is exactly the seven writes, rebased, each with the right content."""
    writes = w.plan
    by_va = {x["va"]: x for x in writes}
    assert len(writes) == 7, writes
    call_site = w.s("OPTIONS_CTOR_LAST_CALL")
    aging_site = w.s("TIMEFLOW_INCREMENT_AGE_CALL")
    assert call_site in by_va and aging_site in by_va
    for site in (call_site, aging_site):
        x = by_va[site]
        assert x["len"] == 5 and not x["data"] and x["bytes"][0] == 0xE8
        target = (site + 5 + struct.unpack("<i", x["bytes"][1:5])[0]) & 0xFFFFFFFF
        # the target lies inside the DLL image
        assert 0x30000000 <= target < 0x30030000, hex(target)
    slots = [w.s(n) for n in ("OPTIONS_SLOT_HANDLE_MESSAGE", "OPTIONS_SLOT_DRAW", "OPTIONS_SLOT_MOUSE",
                              "GAME_STATE_SLOT_LOAD", "GAME_STATE_SLOT_SAVE")]
    for slot in slots:
        x = by_va[slot]
        assert x["len"] == 4 and x["data"]
        assert 0x30000000 <= u32(x["bytes"]) < 0x30030000
    targets = {u32(by_va[slot]["bytes"]) for slot in slots}
    assert len(targets) == 5, "the five vtable slots must get five different functions"


def scenario_button_placed(w: World):
    """The real constructor tail builds the Time Controls button at (30, 434), id 9."""
    d = w.make_dialog()
    frame = w.run_ctor_tail(d)
    e = w.e
    assert e.reg(UC_X86_REG_EIP) == SENTINEL
    assert e.reg(UC_X86_REG_ESP) == frame + 0x10, hex(e.reg(UC_X86_REG_ESP))
    assert e.reg(UC_X86_REG_EAX) == d, "the constructor must still return the dialog"
    assert e.reg(UC_X86_REG_EBX) == 0xB1B1B1B1 and e.reg(UC_X86_REG_ESI) == 0x51515151 \
        and e.reg(UC_X86_REG_EDI) == 0xD1D1D1D1, "callee-saved registers must come back"
    assert e.r32(TEB_BASE) == 0xFFFFFFFF, "fs:[0] (the SEH chain) is restored"
    # SetChecked (the call the stub keeps making) ran for real on the last check box
    assert e.read(w.blob + 0x31, 1) == b"\x01"
    assert w.added[0] == (d, w.box), "the last check box is still added first"
    assert len(w.added) == 2 and w.added[1][0] == d
    assert len(w.button_ctors) == 1
    b = w.button_ctors[0]
    assert (b["id"], b["x"], b["y"], b["scene"], b["flag"]) == (9, 30, 434, d, 0), b
    assert b["grid"] == 0x10000000 + 0x128, "the Done / Evict art"
    assert w.added[1][1] == b["this"], "the new button is the control that is added"
    assert len(w.button_texts) == 1
    t = w.button_texts[0]
    assert t["text"] == "Time Controls" and t["button"] == b["this"]
    assert t["c"] == (0xAABBCCDD,) * 3, "the dialog's own button colour"
    assert t["font"] == 0xF0000002, "Evict's font (font 2)"


def scenario_stock_constructor_without_the_plan(w: World):
    """With nothing installed the same constructor tail adds the check box and nothing else."""
    d = w.make_dialog()
    frame = w.run_ctor_tail(d)
    assert w.e.reg(UC_X86_REG_ESP) == frame + 0x10
    assert w.added == [(d, w.box)] and not w.button_ctors and not w.button_texts
    assert w.e.read(w.blob + 0x31, 1) == b"\x01"


def scenario_slot3_dispatch(w: World):
    """Slot 3 opens the dialog for (message 8, id 9) and forwards everything else untouched."""
    d = w.make_dialog()
    w.native_handle_result = 0
    r = w.call_handle_message(d, 8, 9)
    assert r & 0xFF == 1 and not w.native_handle and len(w.e.dialogs) == 1
    tmpl, owner, proc = w.e.dialogs[0]
    assert owner == 0x1234, "the dialog is owned by the active window"
    assert w.e.wstr(tmpl + 22) == "Time Controls"
    assert struct.unpack_from("<H", w.e.read(tmpl, 18), 8)[0] == 11, "eleven dialog items (Choose Time Skip Amount is the eleventh)"
    # every other click and message reaches the original handler, with its result
    for message, param, result in ((8, 2, 1), (8, 3, 0), (8, 4, 1), (8, 5, 0), (8, 8, 1), (8, 10, 0), (8, 0, 1),
                                   (7, 9, 0), (0, 9, 1), (9, 9, 0)):
        w.native_handle.clear()
        w.native_handle_result = result
        r = w.call_handle_message(d, message, param)
        assert w.native_handle == [(message, param)], (message, param, w.native_handle)
        assert r & 0xFF == result, (message, param, hex(r))
    assert len(w.e.dialogs) == 1, "only message 8 / id 9 opens the dialog"


def scenario_slot3_without_the_plan(w: World):
    """With nothing installed, (8, 9) is just another message for the original handler."""
    d = w.make_dialog()
    w.native_handle_result = 1
    r = w.call_handle_message(d, 8, 9)
    assert w.native_handle == [(8, 9)] and r & 0xFF == 1 and not w.e.dialogs


def scenario_sdl_missing_does_not_matter(w: World):
    d = w.make_dialog()
    assert w.e.sdl_module == 0
    w.call_handle_message(d, 8, 9)
    assert len(w.e.dialogs) == 1


def scenario_speed_controls(w: World):
    """Pause, Resume and each speed, through the dialog procedure and the REAL CGameTime::SetSpeed."""
    w.open_time_dialog()
    assert w.e.status_text == "Running. Speed: normal."
    cases = [
        (ID_SLOW, 20, 20, "Running. Speed: slow."),
        (ID_FAST, 5, 5, "Running. Speed: fast."),
        (ID_X5, 2, 2, "Running. Speed: 5x."),
        (ID_X10, 1, 1, "Running. Speed: 10x."),
        (ID_NORMAL, 10, 10, "Running. Speed: normal."),
    ]
    for cid, field, gt, text in cases:
        assert w.press(cid) == text
        assert (w.field(), w.gametime()) == (field, gt), (cid, w.field(), w.gametime())
    # pause: the game's own convention (field + 999, CGameTime speed 0)
    assert w.press(ID_PAUSE) == "Paused. Speed: normal."
    assert (w.field(), w.gametime()) == (1009, 0)
    assert w.press(ID_PAUSE) == "Paused. Speed: normal."          # pausing twice changes nothing
    assert (w.field(), w.gametime()) == (1009, 0)
    # a speed chosen while paused is remembered for Resume and the clock stays paused
    assert w.press(ID_X10) == "Paused. Speed: 10x."
    assert (w.field(), w.gametime()) == (999 + 1, 0)
    assert w.press(ID_RESUME) == "Running. Speed: 10x."
    assert (w.field(), w.gametime()) == (1, 1)
    assert w.press(ID_RESUME) == "Running. Speed: 10x."
    assert (w.field(), w.gametime()) == (1, 1)
    # the plain 999 the stock Space key can leave resumes at normal
    w.set_field(999)
    w.set_gametime(0)
    assert w.press(ID_RESUME) == "Running. Speed: normal."
    assert (w.field(), w.gametime()) == (10, 10)


# (speed field, CGameTime speed): running at each speed, and paused (SetSpeed(999) leaves CGameTime at 0)
# at normal / slow / fast / 5x / 10x.
# (999, 999) is left out: stock Space calls SetSpeed(0) there, the module resumes at normal (tested apart).
SPACE_STATES = [(10, 10), (20, 20), (5, 5), (2, 2), (1, 1), (1009, 0), (1019, 0), (1004, 0), (1001, 0),
                (1000, 0)]


def _space(w: World, field, gt):
    """Run the stock Space-key toggle for real; return (field, game-time speed)."""
    e = w.e
    w.set_field(field)
    w.set_gametime(gt)
    scene = e.alloc(0x40)
    e.w32(scene + 0x14, w.state)
    x = e.sp_top - 0x80
    e.run_frame(w.s("SPACE_TOGGLE"), {UC_X86_REG_EDI: scene, UC_X86_REG_EBP: x + 4, UC_X86_REG_ESP: x},
                [(x, 0xE1E1E1E1), (x + 4, 0xE2E2E2E2), (x + 8, SENTINEL), (x + 12, 0)])
    return w.field(), w.gametime()


def scenario_pause_resume_match_the_space_key(w: World):
    """Differential: Pause/Resume leave exactly the state the stock Space key leaves."""
    w.open_time_dialog()
    for field, gt in SPACE_STATES:
        expected = _space(w, field, gt)
        w.set_field(field)
        w.set_gametime(gt)
        w.press(ID_RESUME if field >= 999 else ID_PAUSE)
        assert (w.field(), w.gametime()) == expected, ((field, gt), expected, (w.field(), w.gametime()))


def scenario_time_warp(w: World):
    """+3 years through the REAL AllVillagersTimeflowUpkeep and IncrementAge."""
    e = w.e
    w.set_field(10)
    for k in range(30):
        w.set_villager(k, active=0)
    w.set_villager(0)                              # at home, alive
    w.set_villager(1, age=120)                     # at home, alive
    w.set_villager(2, active=0, age=100)           # not in the village
    w.set_villager(3, left=1, age=100)             # left home
    w.set_villager(4, health=0, age=100)           # dead
    w.set_villager(29, age=40)                     # the last slot
    # baseline: 1300 s at speed 10 = 2 native ticks, 100 s left in the accumulator
    w.run_timeflow()
    assert [w.age(k) for k in (0, 1, 2, 3, 4, 29)] == [102, 122, 100, 100, 100, 42], \
        [w.age(k) for k in (0, 1, 2, 3, 4, 29)]
    assert w.acc(0) == 100 and w.acc(29) == 100
    # queue the warp: 60 ticks for the three eligible villagers, then run another pass
    w.now += 1300
    for k in (0, 1, 29):
        w.set_villager(k, age=w.age(k))
    assert w.test_time(4, 60) == 0
    assert w.test_time(5) == 3
    before = {k: w.age(k) for k in (0, 1, 2, 3, 4, 29)}
    w.run_timeflow()
    after = {k: w.age(k) for k in (0, 1, 2, 3, 4, 29)}
    assert after[0] == before[0] + 2 + 60 and after[1] == before[1] + 2 + 60 and after[29] == before[29] + 2 + 60, after
    assert after[2] == before[2] and after[3] == before[3] and after[4] == before[4], "ineligible villagers get nothing"
    assert w.acc(0) == 100 and w.acc(1) == 100 and w.acc(29) == 100, \
        "the accumulator remainder must come from the NATIVE ticks"
    assert w.test_time(5) == 0, "every queued villager has been given the ticks"
    # a second pass: ordinary aging only
    w.now += 1300
    for k in (0, 1, 29):
        w.set_villager(k, age=w.age(k))
    before = dict(after)
    w.run_timeflow()
    assert [w.age(k) for k in (0, 1, 29)] == [before[0] + 2, before[1] + 2, before[29] + 2]


def scenario_time_warp_skips_the_unlucky(w: World):
    """A queued villager who died or left home before the pass is dropped, not given the ticks later."""
    e = w.e
    for k in range(30):
        w.set_villager(k, active=0)
    w.set_villager(0)
    w.set_villager(1)
    assert w.test_time(4, 60) == 0 and w.test_time(5) == 2
    e.write(w.villager_base(1) + 0x1BB88, b"\x01")      # villager 1 leaves home
    assert w.test_time(5) == 1
    w.run_timeflow()
    assert w.age(0) == 162 and w.age(1) == 100


def scenario_stock_aging_without_the_plan(w: World):
    for k in range(30):
        w.set_villager(k, active=0)
    w.set_villager(0)
    w.run_timeflow()
    assert w.age(0) == 102 and w.acc(0) == 100


def scenario_save_normalises_the_speed(w: World):
    """Save writes any non-stock speed as normal and puts the live speed back."""
    e = w.e
    slot_save = w.vtable_slot(w.game_state_vtable(), 14)
    rows = [
        # (live field, live CGameTime speed, slot, expected (field, gametime) seen by the original Save)
        (1, 1, 1, (10, 10)),          # 10x running -> normal
        (20, 20, 2, (10, 10)),        # slow -> normal
        (5, 5, 3, (10, 10)),
        (2, 2, 4, (10, 10)),
        (1000, 0, 1, (1009, 0)),  # paused at 10x -> paused at normal
        (1019, 0, 2, (1009, 0)),  # paused at slow -> paused at normal
        (10, 10, 1, (10, 10)),        # stock: untouched
        (10, 77, 1, (10, 77)),        # a stock field is left alone whatever the clock says (no SetSpeed)
        (1009, 0, 1, (1009, 0)),    # stock paused: untouched
        (1, 1, 0, (1, 1)),            # slot 0 is the header only: untouched
    ]
    for field, gt, slot, expected in rows:
        w.native_saves.clear()
        w.set_field(field)
        w.set_gametime(gt)
        r = e.call(slot_save, (slot,), ecx=w.state)
        assert r & 0xFF == 1
        assert w.native_saves == [(slot, expected[0], expected[1])], (field, gt, slot, w.native_saves)
        assert (w.field(), w.gametime()) == (field, gt), "the live speed is put back after the save"


def scenario_load_normalises_the_speed(w: World):
    """A loaded non-stock speed becomes normal (paused stays paused); stock values are untouched."""
    e = w.e
    slot_load = w.vtable_slot(w.game_state_vtable(), 13)
    rows = [
        # (speed the "file" holds, slot, expected field, expected CGameTime speed given gametime 77 before)
        (1, 1, 10, 10),
        (20, 2, 10, 10),
        (5, 3, 10, 10),
        (1000, 1, 1009, 77),     # paused at 10x -> paused at normal; the clock stays as loaded
        (1019, 1, 1009, 77),
        (10, 1, 10, 77),         # stock
        (1009, 1, 1009, 77),     # stock paused
        (1, 0, 1, 77),           # slot 0: header only
    ]
    for saved, slot, field, gt in rows:
        w.native_loads.clear()
        w.load_sets_field = saved
        w.load_result = 1
        w.set_field(10)
        w.set_gametime(77)
        w.set_villager(0)
        w.test_time(4, 60)
        r = e.call(slot_load, (slot,), ecx=w.state)
        assert r & 0xFF == 1
        assert w.native_loads == [slot]
        assert (w.field(), w.gametime()) == (field, gt), (saved, slot, w.field(), w.gametime())
        if slot:
            assert w.test_time(5) == 0, "a load clears any queued warp"
    # a failed load changes nothing
    w.load_sets_field = 1
    w.load_result = 0
    w.set_field(10)
    r = e.call(slot_load, (1,), ecx=w.state)
    assert r & 0xFF == 0 and w.field() == 1


def scenario_off_changes_nothing(w: World):
    """Setting off, or any pin different, plans nothing and the executable stays byte for byte."""
    assert w.code_unchanged()
    status, writes = w.test_plan(False)
    assert (status, writes) == (0, [])
    assert w.code_unchanged()


def scenario_install_diff_is_exactly_the_plan(w: World):
    """With the plan applied, .text/.rdata differ from the stock image only inside the planned writes,
    and every write changes something."""
    changed = w.changed_code_bytes()
    planned = set()
    for x in w.plan:
        planned.update(range(x["va"], x["va"] + x["len"]))
        assert any(a in changed for a in range(x["va"], x["va"] + x["len"])), x
    assert changed and changed <= planned, sorted(hex(a) for a in changed - planned)[:8]


def scenario_warp_button(w: World):
    """The Time Warp button asks first; Yes queues +3 years for everyone at home, No queues nothing."""
    for k in range(30):
        w.set_villager(k, active=0)
    for k in (0, 1, 2):
        w.set_villager(k)
    w.set_money(10_000.0)
    w.open_time_dialog()
    w.e.messagebox_answer = 7      # IDNO
    assert w.press(ID_WARP) == "Running. Speed: normal."
    assert w.test_time(5) == 0
    assert w.money() == 10_000.0, "No pays nothing"
    w.e.messagebox_answer = 6      # IDYES
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.test_time(5) == 3
    assert any("Everyone at home ages at once" in str(c) for c in w.messages())
    w.run_timeflow()
    assert [w.age(k) for k in (0, 1, 2)] == [162, 162, 162]       # 100 + 2 native ticks + 60 (3 years)
    assert w.press(ID_NORMAL) == "Running. Speed: normal."          # the note goes once nobody is pending
    # the dialog closes on Close / Escape / the X button
    for msg, wp in ((WM_COMMAND, 1), (WM_COMMAND, 2), (0x10, 0)):
        assert w.dlg(msg, wp, 0) == 1


def scenario_warp_pressed_twice_charges_once(w: World):
    """A second Time Warp press while the first is still on its way is refused and charges nothing (before the fix
    it charged the price again and the family still got only one warp); once the warp has been given, the next press
    is a new warp at its price."""
    for k in range(30):
        w.set_villager(k, active=0)
    for k in (0, 1, 2):
        w.set_villager(k)
    w.set_money(10_000.0)
    w.open_time_dialog()
    w.e.messagebox_answer = 6      # IDYES
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 8_000.0
    shown = len(w.messages())
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 8_000.0, "the second press charges nothing"
    new = w.messages()[shown:]
    assert len(new) == 1 and new[0][1].startswith("A time warp is already on its way."), new
    w.run_timeflow()
    assert [w.age(k) for k in (0, 1, 2)] == [162, 162, 162], "one warp: 100 + 2 native ticks + 60"
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 6_000.0, "after it was given, a new warp is sold again"


def _three_at_home(w: World):
    for k in range(30):
        w.set_villager(k, active=0)
    for k in (0, 1, 2):
        w.set_villager(k)


def scenario_warp_costs_the_store_price(w: World):
    """Yes pays exactly the store's Time Warp price, through the REAL CalcPrice, money call and CMoney::Adjust,
    and the warp happens; the price is read from the game at the click, not built in."""
    _three_at_home(w)
    assert w.test_time(7) == 0, "an executable without .vf2free is not free"
    assert w.test_time(8) == 2000, "the store's own Time Warp price"
    w.set_money(5_000.5)
    tmpl, _owner = w.open_time_dialog()
    assert "Time Warp: +3 years ($2,000)" in w.template_texts(tmpl)
    w.e.messagebox_answer = 6
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 3_000.5, w.money()
    asked = w.messages()[-1]
    assert "It costs $2,000, the store's Time Warp price. Continue?" in asked[1] and asked[2] == "Time Warp", asked
    assert w.test_time(5) == 3
    w.run_timeflow()
    assert [w.age(k) for k in (0, 1, 2)] == [162, 162, 162]
    assert w.money() == 3_000.5, "the warp's own ticks cost nothing more"
    # the store's price changes (as a patched store row could): the button follows it at once
    row = w.time_warp_row_price()
    w.e.w32(row, 2_500)
    assert w.test_time(8) == 2_500
    for k in (0, 1, 2):
        w.set_villager(k)
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 500.5 and "It costs $2,500," in w.messages()[-1][1]
    w.run_timeflow()                                           # that warp is given before the next is sold
    # exactly enough is enough, and leaves 0
    w.e.w32(row, 2_000)
    w.set_money(2_000.0)
    for k in (0, 1, 2):
        w.set_villager(k)
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 0.0
    # nobody at home who can age: nothing is queued and nothing is paid
    for k in range(30):
        w.set_villager(k, active=0)
    w.set_money(9_000.0)
    w.press(ID_WARP)
    assert w.test_time(5) == 0 and w.money() == 9_000.0


# CalcPrice's ordinary return (`mov eax, edi` and the epilogue, ret 8) as linked before the Difficulty Sliders, and a
# stand-in for VF2ApplyPriceMultiplier on it: the price doubled (`add eax, eax`), as 0.1-10x Prices at 2x would.
CALC_PRICE_ORDINARY_TAIL = 0x83
CALC_PRICE_STOCK_TAIL = bytes.fromhex("8BC75F5E5B5DC20800CCCC")
CALC_PRICE_DOUBLED_TAIL = bytes.fromhex("8BC701C05F5E5B5DC20800")


def scenario_warp_costs_what_the_store_charges(w: World):
    """The button charges CalcPrice's price, the number the store itself shows and charges (in a patched
    executable: after the price cheats and 0.1-10x Prices), asked for an ordinary store category; never GetPrice's
    bare price.  A store whose CalcPrice doubles the price makes the button show, ask and charge the doubled one."""
    _three_at_home(w)
    # The stand-in goes in before any of CalcPrice runs (the emulator keeps the code it has already translated).
    tail = w.s("CALC_PRICE") + CALC_PRICE_ORDINARY_TAIL
    doubled = w.e.read(tail, len(CALC_PRICE_STOCK_TAIL)) == CALC_PRICE_STOCK_TAIL
    if doubled:                                                # else a build whose CalcPrice already ends in the sliders
        w.e.write(tail, CALC_PRICE_DOUBLED_TAIL)
    scene = w.e.alloc(0x100)
    asked = w.e.call(w.s("CALC_PRICE"), (0x112, 0), ecx=scene)
    assert w.test_time(8) == asked, (w.test_time(8), asked)
    w.e.w32(scene + 0xD4, 3)                                   # the store's sale category halves every price
    assert w.e.call(w.s("CALC_PRICE"), (0x112, 0), ecx=scene) == asked // 2
    assert w.test_time(8) == asked, "the Settings window is never the store's sale category"
    if not doubled:
        return
    assert asked == 4_000 and w.test_time(8) == 4_000
    w.set_money(5_000.0)
    tmpl, _owner = w.open_time_dialog()
    assert "Time Warp: +3 years ($4,000)" in w.template_texts(tmpl)
    w.e.messagebox_answer = 6
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert w.money() == 1_000.0, w.money()
    assert "It costs $4,000, the store's Time Warp price. Continue?" in w.messages()[-1][1]
    w.run_timeflow()                                           # the warp is given; nothing is queued now
    assert w.test_time(5) == 0
    for k in (0, 1, 2):
        w.set_villager(k)
    w.set_money(3_999.0)                                       # enough for the bare price, not for the store's
    shown = len(w.messages())
    assert w.press(ID_WARP) == "Running. Speed: normal."
    assert w.money() == 3_999.0 and w.test_time(5) == 0
    assert w.messages()[shown][1].startswith("The Time Warp costs $4,000, the same as the store's Time Warp.")


def scenario_warp_refused_when_short(w: World):
    """Short of the price: told so, never asked, and nothing changes (money, queue, every villager byte)."""
    _three_at_home(w)
    w.open_time_dialog()
    for money in (1_999.75, 0.0, 1.0):
        w.set_money(money)
        before = w.villager_bytes()
        shown = len(w.messages())
        w.e.messagebox_answer = 6
        assert w.press(ID_WARP) == "Running. Speed: normal."
        assert w.money() == money, (money, w.money())
        assert w.test_time(5) == 0
        assert w.villager_bytes() == before
        new = w.messages()[shown:]
        assert len(new) == 1, new
        assert new[0][1] == ("The Time Warp costs $2,000, the same as the store's Time Warp. Your family has $%s, "
                             "which is not enough. Nothing was changed." % f"{int(money):,}"), new[0]
    w.run_timeflow()
    assert [w.age(k) for k in (0, 1, 2)] == [102, 102, 102], "only the ordinary ticks"
    assert w.money() == 1.0


def scenario_warp_free_with_the_cheat(w: World):
    """.vf2free = 1 (Free and Guaranteed Cheats): free, even with no money. Any other byte, or no section: charged."""
    free = w.with_free_section(1)
    _three_at_home(free)
    assert free.test_time(7) == 1
    free.set_money(10.0)
    tmpl, _owner = free.open_time_dialog()
    assert "Time Warp: +3 years (free)" in free.template_texts(tmpl)
    free.e.messagebox_answer = 6
    assert free.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert free.money() == 10.0
    assert "It is free: Free and Guaranteed Cheats is on. Continue?" in free.messages()[-1][1]
    assert free.test_time(5) == 3
    free.run_timeflow()
    assert [free.age(k) for k in (0, 1, 2)] == [162, 162, 162]
    for byte in (0, 2):
        paid = w.with_free_section(byte)
        _three_at_home(paid)
        assert paid.test_time(7) == 0, byte
        paid.set_money(2_100.0)
        paid.open_time_dialog()
        paid.e.messagebox_answer = 6
        assert paid.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
        assert paid.money() == 100.0, (byte, paid.money())
        paid.run_timeflow()
        assert paid.test_time(5) == 0
        assert paid.press(ID_WARP) == "Running. Speed: normal.", "$100 is not enough"
        assert paid.money() == 100.0 and paid.test_time(5) == 0, byte


def scenario_pins_are_enforced(w: World):
    """Any single wrong byte in a pinned run that is not a wildcard makes the resolver refuse, with nothing planned."""
    e = w.e
    assert w.test_plan(True)[0] == 1
    for pin, loc in zip(w.model.pins, w.pin_locs):
        fixed = [k for k, wild in enumerate(pin["mask"]) if not wild]
        for k in {fixed[0], fixed[-1], fixed[len(fixed) // 2]}:
            addr = loc + w.delta + k
            was = e.read(addr, 1)
            e.write(addr, bytes([was[0] ^ 0x01]))
            status, writes = w.test_plan(True)
            assert status == -1 and not writes, (pin["name"], k, status)
            e.write(addr, was)
    assert w.test_plan(True)[0] == 1


def scenario_disagreeing_evidence_is_refused(w: World):
    """Every derivation of an address must agree: damaging one wildcard field that carries evidence refuses."""
    e = w.e
    assert w.test_plan(True)[0] == 1
    checked = 0
    for si, kind, pi, off in w.model.evidence:
        if kind == "L" or si >= w.model.dll_sites:
            continue
        name = w.model.sites[si]
        n_evidence = sum(1 for x in w.model.evidence if x[0] == si)
        if n_evidence < 2:
            continue
        addr = w.pin_locs[pi] + w.delta + off + (0 if kind == "A" else 0)
        was = e.read(addr, 4)
        e.write(addr, bytes([was[0] ^ 0x04]) + was[1:])
        status, writes = w.test_plan(True)
        assert status == -1 and not writes, (name, kind, status)
        e.write(addr, was)
        checked += 1
    assert checked >= 10, checked
    assert w.test_plan(True)[0] == 1


def _free_rodata_dword(w: World) -> int:
    """A zero dword in a read-only data section of the mapped executable (to plant a stray pointer)."""
    pe = w.e.exe
    for sec in pe.sections:
        ch = sec.Characteristics
        if ch & 0x20000000 or ch & 0x80000000 or not ch & 0x40000000:
            continue
        base = w.e.base + sec.VirtualAddress
        size = min(sec.Misc_VirtualSize, sec.SizeOfRawData)
        data = w.e.read(base, size)
        for off in range((size - 8) & ~3, 0, -4):
            if data[off:off + 8] == b"\0" * 8:
                return base + off
    raise AssertionError("no free read-only dword")


def scenario_call_sites_must_be_the_expected_calls(w: World):
    """The two call sites the plan re-points must still be `call` to the function the core variant calls."""
    e = w.e
    assert w.test_plan(True)[0] == 1
    for site in ("OPTIONS_CTOR_LAST_CALL", "TIMEFLOW_INCREMENT_AGE_CALL"):
        addr = w.s(site)
        was = e.read(addr, 5)
        e.write(addr, b"\xE9" + was[1:])                   # a jmp, not a call
        assert w.test_plan(True)[0] == -1, site
        e.write(addr, was[:1] + bytes([was[1] ^ 0x10]) + was[2:])   # a call to somewhere else
        assert w.test_plan(True)[0] == -1, site
        e.write(addr, was)
    assert w.test_plan(True)[0] == 1


def scenario_slots_must_be_the_one_pointer(w: World):
    """A vtable slot is the ONLY pointer to its function in the read-only data, and Save follows Load."""
    e = w.e
    assert w.test_plan(True)[0] == 1
    spare = _free_rodata_dword(w)
    for func, slot in (("OPTIONS_HANDLE_MESSAGE", "OPTIONS_SLOT_HANDLE_MESSAGE"), ("GAME_STATE_LOAD", "GAME_STATE_SLOT_LOAD"),
                       ("GAME_STATE_SAVE", "GAME_STATE_SLOT_SAVE")):
        e.w32(spare, w.s(func))                            # a second pointer to the same function
        assert w.test_plan(True)[0] == -1, func
        e.w32(spare, 0)
    # Save no longer follows Load: its only pointer moves elsewhere
    slot_save = w.s("GAME_STATE_SLOT_SAVE")
    e.w32(spare, e.r32(slot_save))
    e.w32(slot_save, 0)
    assert w.test_plan(True)[0] == -1
    e.w32(slot_save, e.r32(spare))
    e.w32(spare, 0)
    assert w.test_plan(True)[0] == 1


def scenario_sites_match_the_generator(w: World):
    """The sites the DLL derived under the emulator are the ones the generator derives for this executable."""
    assert w.test_plan(True)[0] == 1
    out = w.e.alloc(4 * 64)
    w.e.call(w.e.dll_export("B200Time_TestSites"), (out,))
    for i, name in enumerate(w.model.sites[:w.model.dll_sites]):
        assert w.e.r32(out + 4 * i) == w.s(name), (name, hex(w.e.r32(out + 4 * i)), hex(w.s(name)))


def scenario_warp_is_logged(w: World):
    """A Time Warp the player said yes to is written in the Family History log (vf2history_b200.dll's
    B200History_TimeWarp, when that DLL is loaded): who was queued, the age units each gets and what was paid; a No,
    or a warp with nobody to age, writes nothing."""
    logged = []
    w.e.modules["vf2history_b200.dll"] = 0x7AB00000
    w.e.dyn_procs["B200History_Purchase"] = lambda emu: (0, 0)       # scenario_purchases_that_did_not_happen_...
    w.e.dyn_procs["B200History_TimeWarp"] = lambda emu: (logged.append(tuple(emu.arg(i) for i in range(4))), 0)[1:] \
        and (0, 0)
    _three_at_home(w)
    w.set_money(5_000.0)
    w.open_time_dialog()
    w.e.messagebox_answer = 7      # IDNO
    w.press(ID_WARP)
    assert logged == [], "No logs nothing"
    w.e.messagebox_answer = 6
    assert w.press(ID_WARP) == "Running. Speed: normal. A time warp is under way."
    assert logged == [(0b111, 60, 2000, 0)], logged
    for k in range(30):
        w.set_villager(k, active=0)
    w.press(ID_WARP)
    assert len(logged) == 1, "nobody queued: nothing logged"
    free = w.with_free_section(1)
    free.e.modules["vf2history_b200.dll"] = 0x7AB00000
    free.e.dyn_procs["B200History_TimeWarp"] = w.e.dyn_procs["B200History_TimeWarp"]
    free.e.dyn_procs["B200History_Purchase"] = w.e.dyn_procs["B200History_Purchase"]
    _three_at_home(free)
    free.set_money(10.0)
    free.open_time_dialog()
    free.e.messagebox_answer = 6
    free.press(ID_WARP)
    assert logged[-1] == (0b111, 60, 0, 1), logged


# ---- the Settings window's Pause Game row (owner, 2026-12-07: "why is the pause button blank when i change time
# controls")
def _pin_loc(w: World, name: str) -> int:
    i = next(k for k, p in enumerate(w.model.pins) if p["name"] == name)
    return w.pin_locs[i] + w.delta


def stock_pause_row(w: World, dialog: int, field: int) -> list:
    """Run the REAL stock Draw's Pause Game row (from `mov eax, [esi+80h]` to just past the row) with the speed
    field at `field`; returns the images it draws: (image, x, y)."""
    e = w.e
    drawn = []

    def image(emu):
        drawn.append((emu.arg(0), emu.arg(1), emu.arg(2)))
        return 0, 0xC
    w.set_field(field)
    start = _pin_loc(w, "options_draw_pause_boxes")
    pin = next(p["bytes"] for p in w.model.pins if p["name"] == "options_draw_pause_boxes")
    end = start + len(pin) + 0x52                   # the row's last `jne` (75 52) skips to just past the row
    if not getattr(w, "_image_seam", False):
        at = start + pin.index(b"\xE8")              # the row's image draw call (thiscall, 3 arguments)
        target = (at + 5 + struct.unpack("<i", e.read(at + 1, 4))[0]) & 0xFFFFFFFF
        e.seam_live(target, lambda emu: w._image_cb(emu))
        w._image_seam = True
    w._image_cb = image
    e.setreg(UC_X86_REG_ESI, dialog)
    e.setreg(UC_X86_REG_ESP, e.sp_top - 0x100)
    e.uc.emu_start(start, end)
    assert e.reg(UC_X86_REG_EIP) == end
    return drawn


def _pause_dialog(w: World) -> int:
    d = w.make_dialog()
    e = w.e
    e.write(d + 0x61, b"\x00")                      # not the first-run layout: the row is drawn
    e.w32(d + 0x84, 100)                            # left, top
    e.w32(d + 0x8C, 50)
    e.w32(d + 0x98, 0x0C0C0001)                     # the two box images: checked, unchecked
    e.w32(d + 0x9C, 0x0C0C0002)
    e.w32(d + 0xA8, e.alloc(16))
    return d


def scenario_stock_pause_row_is_blank_at_a_time_controls_speed(w: World):
    """The bug, in the game's own code: the row's two boxes are drawn for paused (>= 999) and normal (10) only."""
    d = _pause_dialog(w)
    paused = stock_pause_row(w, d, 999 + 10)
    running = stock_pause_row(w, d, 10)
    assert len(paused) == 2 and len(running) == 2
    assert [i for i, _x, _y in paused] == [0x0C0C0002, 0x0C0C0001]
    assert [i for i, _x, _y in running] == [0x0C0C0001, 0x0C0C0002]
    for speed in (20, 5, 2, 1):
        assert stock_pause_row(w, d, speed) == [], speed
    assert stock_pause_row(w, d, 999 + 5) == paused, "paused with a Time Controls speed riding along"


def scenario_pause_row_drawn_at_every_speed(w: World):
    """The DLL's Draw (vtable slot 13): at a Time Controls speed the game's Draw sees normal, so the row is drawn as
    running; the live speed is back right after, and the stock values reach the game's Draw as they are."""
    d = _pause_dialog(w)
    seen = []

    def stock_draw(emu):
        seen.append(emu.rs32(emu.r32(emu.ecx + 0x80) + SPEED_FIELD))
        return 0, 0
    w.e.seam(w.sites["OPTIONS_DRAW"], stock_draw)
    draw = w.vtable_slot(w.options_vtable(), 13)
    assert draw != w.s("OPTIONS_DRAW"), "slot 13 is the DLL's"
    for live, shown in ((20, 10), (5, 10), (2, 10), (1, 10), (10, 10), (999 + 10, 999 + 10), (999 + 5, 999 + 5)):
        seen.clear()
        w.set_field(live)
        w.e.call(draw, (), ecx=d)
        assert seen == [shown], (live, seen)
        assert w.field() == live, "the live speed is back after the draw"
        assert len(stock_pause_row(w, d, shown)) == 2, (live, "the row's two boxes")


def scenario_pause_no_resumes_the_time_controls_speed(w: World):
    """The DLL's mouse handler (vtable slot 1) around the stock No (SetSpeed(10), field = 10: the pinned run): No
    while paused resumes at the speed the game ran at; No while running keeps the speed; Yes is untouched."""
    d = _pause_dialog(w)
    clicks = []

    def stock_mouse(emu):
        clicks.append(emu.arg(0))
        if emu.arg(0) == 1:                          # "No": the stock code's two writes
            w.set_gametime(10)
            emu.w32(emu.r32(emu.ecx + 0x80) + SPEED_FIELD, 10)
        elif emu.arg(0) == 2:                        # "Yes": SetSpeed(999) and += 999
            w.set_gametime(0)
            f = emu.r32(emu.ecx + 0x80) + SPEED_FIELD
            if emu.rs32(f) < 999:
                emu.w32(f, emu.rs32(f) + 999)
        return 0, 0xC
    w.e.seam(w.sites["OPTIONS_MOUSE"], stock_mouse)
    mouse = w.vtable_slot(w.options_vtable(), 1)
    assert mouse != w.s("OPTIONS_MOUSE"), "slot 1 is the DLL's"
    for before, after in ((999 + 5, 5), (999 + 20, 20), (999 + 1, 1), (5, 5), (2, 2), (999 + 10, 10), (10, 10)):
        w.set_field(before)
        w.set_gametime(0 if before >= 999 else before)
        w.e.call(mouse, (1, 0, 0), ecx=d)
        assert w.field() == after, (before, w.field())
        assert w.gametime() == after, (before, w.gametime())
    w.set_field(5)
    w.set_gametime(5)
    w.e.call(mouse, (2, 0, 0), ecx=d)
    assert w.field() == 999 + 5, "Yes pauses with the speed riding along, as before"
    assert clicks[-1] == 2


# ---- Choose Time Skip Amount (the Virtual Villagers patcher's Story / Cheat Upgrades row; the owner, 2026-12-07:
# "from vv: pick time warp, time warp etc from tech screen upgrades")
ID_SKIP = 569


def _skip_logs(w: World):
    """Stand-in Family History DLL: every Time Warp record (who, ticks, cost, free, changed by), "Time Skip" record
    (years asked for, cost, years lived, ended: None at the start) and Cheat record (slot, what, detail) the DLL
    writes."""
    warps, skips, cheats = [], [], []
    w.e.modules["vf2history_b200.dll"] = 0x7AB00000

    def text(a):
        return w.e.cstr(a) if a else None
    w.e.dyn_procs["B200History_TimeWarp"] = lambda emu: (_ for _ in ()).throw(AssertionError("the old export"))
    w.e.dyn_procs["B200History_TimeWarpBy"] = lambda emu: (
        warps.append(tuple(emu.arg(i) for i in range(4)) + (text(emu.arg(4)),)), (0, 0))[1]
    w.e.dyn_procs["B200History_TimeSkip"] = lambda emu: (
        skips.append((emu.arg(0), emu.arg(1), emu.arg(2), text(emu.arg(3)))), (0, 0))[1]
    w.e.dyn_procs["B200History_Purchase"] = lambda emu: (0, 0)       # scenario_purchases_that_did_not_happen_...
    w.e.dyn_procs["B200History_Cheat"] = lambda emu: (
        cheats.append((struct.unpack("<i", struct.pack("<I", emu.arg(0)))[0], emu.wstr(emu.arg(1)), emu.wstr(emu.arg(2)))),
        (0, 0))[1]
    return warps, skips, cheats


def _call_at(w: World, addr: int) -> int:
    """The target of the `call rel32` at addr."""
    assert w.e.read(addr, 1) == b"\xE8", hex(addr)
    return (addr + 5 + struct.unpack("<i", w.e.read(addr + 1, 4))[0]) & 0xFFFFFFFF


def _game_screens(w: World):
    """ldwEventManager as the game has it while the island is played: the REAL ldwEventManager::Get creates it and
    the REAL Subscribe adds theMainScene (a stand-in object with the derived theMainScene vtable). Once per world."""
    if getattr(w, "main_scene", None):
        return
    e = w.e
    get, sub = _pin_loc(w, "event_manager_get"), _pin_loc(w, "event_manager_subscribe")
    w.unsubscribe = _call_at(w, sub + 0x12)                             # Subscribe first drops the handler's node
    code = e.read(w.unsubscribe, 0x60)
    free_at = code.index(b"\x83\xC4\x08") - 5                           # its operator delete: call; add esp, 8
    e.seam_live(_call_at(w, w.unsubscribe + free_at), lambda emu: (0, 0))   # kept, never freed
    w.mgr = e.call(get)
    assert w.mgr and e.r32(w.s("EVENT_MANAGER_PTR")) == w.mgr
    w.main_scene = e.alloc(0x40)
    e.w32(w.main_scene, w.s("MAIN_SCENE_VTABLE"))
    active = e.alloc(0x20)
    e.write(active, b"\x01")
    e.w32(w.main_scene + 4, active)                                     # ldwScene: [+4] -> its active byte
    e.call(sub, (w.main_scene, 0xF, 0), ecx=w.mgr)
    w.ret_stub, w.ret4_stub = e.fake_code(b"\xC3"), e.fake_code(b"\xC2\x04\x00")
    do_modal = _pin_loc(w, "do_modal_head")
    window = e.alloc(0x40)
    e.seam_live(_call_at(w, do_modal + 0x2C), lambda emu: (window, 0))   # the game window
    e.seam_live(_call_at(w, do_modal + 0x45), lambda emu: (0, 0))        # present a frame
    e.seam_live(_call_at(w, do_modal + 0x5A), lambda emu: (0, 0))        # the window is not closing
    w.dialog_frames = 0


def _look(w: World):
    """The skip's timer firing in the game's loop (the game dispatches its thread's messages every frame)."""
    for proc in list(w.e.timers.values()):
        w.e.call(proc, (0, 0x113, 0, w.e.tick & 0xFFFFFFFF))


def _run_game_dialog(w: World, flag: int, frames: int = 30, behind: bool = False) -> int:
    """One of the game's own dialogs up for `frames` frames of 100 ms, through the REAL ldwDialog::DoModal(theMainScene,
    flag) (its real SetActive, ldwEventManager::Get and SetModal; the window is seamed). The stand-in dialog's update is
    B200Time_TestFrame: the skip's look every frame, and with `behind` the REAL AllVillagersTimeflowUpkeep too (the game
    runs behind a dialog shown with the flag 1). Returns how many frames ran."""
    _game_screens(w)
    e = w.e
    dlg, vt, active = e.alloc(0x40), e.alloc(0x40), e.alloc(0x20)
    e.w32(dlg, vt)
    e.w32(dlg + 4, active)
    done = e.fake_code(b"\xC3")
    seen = {"n": 0}

    def done_fn(emu):
        seen["n"] += 1
        emu.tick += 100
        modal = _dialog_modal(w, dlg)
        w.dialog_modal_seen = getattr(w, "dialog_modal_seen", set()) | {modal}
        return (1 if seen["n"] >= frames else 0), 0
    e.seam_live(done, done_fn)
    for slot in (0x14, 0x2C, 0x30):
        e.w32(vt + slot, w.ret_stub)
    e.w32(vt + 0x24, w.ret4_stub)                                       # SetActive's callback (one argument)
    e.w32(vt + 0x10, e.dll_export("B200Time_TestFrame"))
    e.w32(vt + 0x28, done)
    e.call(e.dll_export("B200Time_TestSetFrame"),
           (w.s("TIMEFLOW") if behind else 0, w.s("VILLAGER_MANAGER")))
    e.call(_pin_loc(w, "do_modal_head"), (w.main_scene, flag), ecx=dlg)
    e.call(e.dll_export("B200Time_TestSetFrame"), (0, 0))
    assert _dialog_modal(w, dlg) is None, "the dialog's node is gone after it closed"
    return seen["n"]


def _dialog_modal(w: World, handler: int):
    """The modal byte of `handler`'s node in the REAL ldwEventManager list (None: not subscribed)."""
    e = w.e
    node = e.r32(e.r32(w.mgr))
    while node:
        if e.r32(node) == handler:
            return e.read(node + 8, 1)[0]
        node = e.r32(node + 0xC)
    return None


def _start_skip(w: World, years: int) -> str:
    """Press Choose Time Skip Amount, type `years` in its box (the box's answer), OK on the price question."""
    _game_screens(w)
    w.e.dialog_answers = [years]
    w.e.messagebox_answer = 1                                      # IDOK
    return w.press(ID_SKIP)


def _pass(w: World, ms: int = 0):
    """`ms` milliseconds of play (the skip's timer looks every 100 ms), then one of the game's 2-second steps: the REAL
    AllVillagersTimeflowUpkeep (no real seconds have passed, so the game's own ticks are 0: every age change is the
    skip's)."""
    for _ in range(ms // 100):
        w.e.tick += 100
        _look(w)
    w.e.tick += ms % 100
    w.run_timeflow()


def _first_step(w: World):
    """The game runs on for a second after the button: the first step is queued and given."""
    _pass(w)
    _pass(w, 1_000)






















def scenario_time_skip_no_step_while_paused(w: World):
    """No step lands while the game is paused, the first included: paused right after Yes, nothing is queued or paid
    however long it stays paused; 1 s of play after the pause ends, the first step comes."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 5)
    w.set_field(1009)
    for _ in range(10):
        _pass(w, 2_000)
        assert w.test_time(9) == 0 and w.test_time(12) == 0 and w.test_time(11) == 1
    ages = [w.age(k) for k in (0, 1, 2)]
    assert ages == [100, 100, 100] and w.money() == 10_000.0, (ages, w.money())    # paused: not even the game ages
    w.set_field(10)
    _pass(w, 900)
    assert w.test_time(9) == 0 and w.money() == 10_000.0
    _pass(w, 100)
    got = (w.test_time(9), w.money(), [w.age(k) for k in (0, 1, 2)])
    assert got == (3, 8_000.0, [160, 160, 160]), got                # 3 years, no native ticks (paused till now)


def scenario_time_skip_waits_for_game_dialogs(w: World):
    """No step lands while one of the game's own dialogs is up: the REAL ldwDialog::DoModal (flag 0, as every game
    dialog but the tutorial tip) marks it modal in the REAL ldwEventManager, and even with the game's upkeep running
    behind it (as the Settings window's own pause and speed clicks do) the skip waits; 1 s of play after it closes,
    the step comes. The skip's timer looks while the dialog is up."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 5)
    assert len(w.e.timers) == 1, "the skip looks on a timer while it is under way"
    assert _run_game_dialog(w, 0, frames=50, behind=True) == 50                       # 5 s
    assert w.dialog_modal_seen == {1}, "DoModal made the dialog modal in ldwEventManager"
    assert w.test_time(9) == 0 and w.money() == 10_000.0
    _pass(w, 800)                                                  # its last frame was 100 ms before it closed
    assert w.test_time(9) == 0, "not before 1 s of play after the dialog"
    _pass(w, 100)
    assert w.test_time(9) == 3 and w.money() == 8_000.0
    # between steps too
    _pass(w)
    _run_game_dialog(w, 0, frames=30, behind=True)
    assert w.test_time(9) == 3 and [w.age(k) for k in (0, 1, 2)] == [162, 162, 162]
    _pass(w, 1_000)
    assert w.test_time(9) == 5


def scenario_time_skip_without_the_dialog_check_would_step(w: World):
    """The control: the same dialog shown with the flag 1 (not made modal) does not hold the skip; the game's upkeep
    behind it gives the first step once 1 s has passed."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 5)
    _run_game_dialog(w, 1, frames=20, behind=True)
    assert w.dialog_modal_seen == {0}
    assert w.test_time(9) == 3 and w.money() == 8_000.0


def scenario_time_skip_waits_for_the_tutorial_tip(w: World):
    """The tutorial tip (the one game dialog the game runs behind, DoModal with the flag 1) holds the skip while its
    showing byte is set."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 5)
    tip = w.s("TUTORIAL_TIP") + 0x710
    w.e.write(tip, b"\x01")
    _run_game_dialog(w, 1, frames=30, behind=True)
    _pass(w, 3_000)
    assert w.test_time(9) == 0 and w.money() == 10_000.0
    w.e.write(tip, b"\x00")
    _pass(w, 900)
    assert w.test_time(9) == 0
    _pass(w, 100)
    assert w.test_time(9) == 3


def scenario_time_skip_waits_for_other_screens(w: World):
    """Another screen than the island (the store): theMainScene is not subscribed in ldwEventManager, and the skip
    waits until it is back and 1 s has passed."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 5)
    w.e.call(w.unsubscribe, (w.main_scene, 0xF), ecx=w.e.r32(w.mgr))
    assert _dialog_modal(w, w.main_scene) is None
    _pass(w, 3_000)
    assert w.test_time(9) == 0 and w.test_time(11) == 1
    w.e.call(_pin_loc(w, "event_manager_subscribe"), (w.main_scene, 0xF, 0), ecx=w.mgr)
    _pass(w, 900)
    assert w.test_time(9) == 0
    _pass(w, 100)
    assert w.test_time(9) == 3






def scenario_time_skip_runs_as_time_warps(w: World):
    """7 years: steps of 3, 3 and 1 year, each queued only after the last was given and the game ran on unpaused,
    through the REAL upkeep and IncrementAge; paid once; then the closing notice."""
    _three_at_home(w)
    w.set_money(10_000.0)
    tmpl, _owner = w.open_time_dialog()
    assert "Choose Time Skip Amount ($2,000)..." in w.template_texts(tmpl)
    shown = len(w.messages())
    assert _start_skip(w, 7) == "Running. Speed: normal. A time skip is under way."
    years_box = w.e.dialogs[-1][0]
    assert "How many years to skip? (1-72)" in w.template_texts(years_box)
    # VV's price question (OK / Cancel), then the started message (area 1 spec)
    assert w.messages()[shown:] == [
        ("MessageBoxW", "Do you want to buy Choose Time Skip Amount (7 years) for $2,000?\r\nThe family moves forward "
                        "7 years, one Time Warp at a time.\r\nPress OK to confirm, or Cancel.", "Choose Time Skip Amount"),
        ("MessageBoxW", "The time skip of 7 years is on its way: the first Time Warp comes once the game has run for a "
                        "moment. Keep the game running (not paused): a message will say when it is done.",
         "Choose Time Skip Amount")], w.messages()[shown:]
    # the button queues and charges nothing: the first step waits for the game to run, as every step
    assert w.money() == 10_000.0 and w.test_time(9) == 0 and w.test_time(10) == 7 and w.test_time(5) == 0
    _pass(w)                                                       # the game's first pass: +2 native ticks only
    _pass(w, 900)
    assert [w.age(k) for k in (0, 1, 2)] == [102, 102, 102] and w.money() == 10_000.0
    _pass(w, 100)                                                  # 1 s of play: step 1 queued, given, paid once
    assert [w.age(k) for k in (0, 1, 2)] == [162, 162, 162]
    assert w.money() == 8_000.0, "the Time Warp's price, once"
    assert w.test_time(9) == 3
    _pass(w)                                                       # the game runs on: nothing new yet
    _pass(w, 999)
    assert [w.age(k) for k in (0, 1, 2)] == [162, 162, 162] and w.test_time(9) == 3
    w.set_field(1009)                                              # paused: it waits
    _pass(w, 5_000)
    assert w.test_time(9) == 3 and [w.age(k) for k in (0, 1, 2)] == [162, 162, 162]
    w.set_field(10)
    _pass(w, 900)                                                  # 0.9 s since the pause ended: not yet
    assert w.test_time(9) == 3 and [w.age(k) for k in (0, 1, 2)] == [162, 162, 162]
    _pass(w, 100)                                                  # step 2 queued and given in the same pass
    assert w.test_time(9) == 6 and [w.age(k) for k in (0, 1, 2)] == [222, 222, 222]
    _pass(w)
    _pass(w, 1_000)                                                # step 3: the last year only
    assert w.test_time(9) == 7 and [w.age(k) for k in (0, 1, 2)] == [242, 242, 242]
    shown = len(w.messages())
    _pass(w)
    _pass(w, 1_000)                                                # done: the notice, nothing more aged
    assert w.test_time(9) == -1 and [w.age(k) for k in (0, 1, 2)] == [242, 242, 242]
    assert w.messages()[shown:] == [("MessageBoxW", "7 years have passed.", "Time Skip")], w.messages()[shown:]
    assert w.money() == 8_000.0, "nothing more is paid"
    _pass(w, 5_000)
    assert [w.age(k) for k in (0, 1, 2)] == [242, 242, 242]
    assert w.press(ID_NORMAL) == "Running. Speed: normal."


def scenario_time_skip_one_year(w: World):
    """1 year is one step of 20 age units, and its boxes and notice say "1 year"."""
    _three_at_home(w)
    w.set_money(2_000.0)
    w.open_time_dialog()
    _start_skip(w, 1)
    assert w.messages()[-2][1].startswith("Do you want to buy Choose Time Skip Amount (1 year) for $2,000?\r\nThe "
                                          "family moves forward 1 year, one Time Warp at a time."), w.messages()[-2]
    assert w.messages()[-1][1].startswith("The time skip of 1 year is on its way"), w.messages()[-1]
    assert w.money() == 2_000.0 and w.test_time(9) == 0
    _first_step(w)
    assert w.money() == 0.0 and w.test_time(9) == 1
    assert [w.age(k) for k in (0, 1, 2)] == [122, 122, 122]
    _pass(w)
    _pass(w, 1_000)
    assert w.test_time(9) == -1 and w.messages()[-1] == ("MessageBoxW", "1 year has passed.", "Time Skip")


def scenario_time_skip_72_years(w: World):
    """72 years, the most: 24 steps of 3 years, never more than 60 age units at once."""
    for k in range(30):
        w.set_villager(k, active=0)
    w.set_villager(0, age=0)
    w.set_money(2_000.0)
    w.open_time_dialog()
    _start_skip(w, 72)
    ages = [w.age(0)]
    for _ in range(80):
        _pass(w, 1_000)
        ages.append(w.age(0))
    assert w.test_time(9) == -1 and w.age(0) == 72 * 20 + 2, w.age(0)
    assert max(b - a for a, b in zip(ages, ages[1:])) == 62          # the first step and its 2 native ticks
    assert w.messages()[-1] == ("MessageBoxW", "72 years have passed.", "Time Skip")


def scenario_time_skip_is_logged(w: World):
    """Area 1 spec: a "Time Skip" record when it starts (years asked for, cost) and when it ends (years lived, "Ended:
    finished."), and a "Time Warp" record per step (the price on the first) saying "Changed by: Choose Time Skip Amount
    (years X to Y of N)". No "Cheat" record any more."""
    warps, skips, cheats = _skip_logs(w)
    _three_at_home(w)
    w.set_money(5_000.0)
    w.open_time_dialog()
    _start_skip(w, 4)
    assert skips == [] and warps == [], "nothing is logged before the first step"
    _first_step(w)
    assert skips == [(4, 2000, 0, None)], skips
    assert warps == [(0b111, 60, 2000, 0, "Choose Time Skip Amount (years 1 to 3 of 4)")], warps
    _pass(w)
    _pass(w, 1_000)
    assert warps[1:] == [(0b111, 20, 0, 0, "Choose Time Skip Amount (years 4 to 4 of 4)")], warps
    _pass(w)
    _pass(w, 1_000)
    assert skips[1:] == [(4, 0, 4, "finished.")], skips
    assert cheats == [], "no Cheat record"
    # free: nothing paid, and the log says so
    free = w.with_free_section(1)
    warps, skips, cheats = _skip_logs(free)
    _three_at_home(free)
    free.set_money(10.0)
    tmpl, _owner = free.open_time_dialog()
    assert "Choose Time Skip Amount (free)..." in free.template_texts(tmpl)
    _start_skip(free, 2)
    assert free.messages()[-2][1].startswith("Do you want to buy Choose Time Skip Amount (2 years) for $0?")
    _first_step(free)
    assert free.money() == 10.0 and warps == [(0b111, 40, 0, 1, "Choose Time Skip Amount (years 1 to 2 of 2)")], warps
    assert skips == [(2, 0, 0, None)], skips
    # an older Family History DLL (no B200History_TimeWarpBy): its Time Warp record, without the line
    old = World(w.exe_path, w.dll_path, w.delta, install=True)
    plain = []
    old.e.modules["vf2history_b200.dll"] = 0x7AB00000
    old.e.dyn_procs["B200History_TimeWarp"] = lambda emu: (plain.append(tuple(emu.arg(i) for i in range(4))), (0, 0))[1]
    old.e.dyn_procs["B200History_Purchase"] = lambda emu: (0, 0)
    _three_at_home(old)
    old.set_money(5_000.0)
    old.open_time_dialog()
    _start_skip(old, 2)
    _first_step(old)
    assert plain == [(0b111, 40, 2000, 0)], plain


def scenario_time_skip_refusals(w: World):
    """VV's order (area 1 spec): nobody at home before anything is asked; then the years box (Cancel), the price
    question (Cancel), then the money (after the question: "Not enough money"). Nothing is queued or paid."""
    _three_at_home(w)
    w.set_money(5_000.0)
    w.open_time_dialog()
    w.e.dialog_answers = [0]                                       # the years box: Cancel
    assert w.press(ID_SKIP) == "Running. Speed: normal."
    assert w.test_time(9) == -1 and w.test_time(5) == 0 and w.money() == 5_000.0
    w.e.dialog_answers = [5]
    w.e.messagebox_answer = 2                                      # Cancel on the price question
    assert w.press(ID_SKIP) == "Running. Speed: normal."
    assert w.test_time(9) == -1 and w.test_time(5) == 0 and w.money() == 5_000.0
    w.set_money(1_999.0)
    w.e.dialog_answers = [5]
    w.e.messagebox_answer = 1
    shown = len(w.messages())
    w.press(ID_SKIP)
    assert w.test_time(9) == -1 and w.money() == 1_999.0 and w.e.dialog_answers == [], "the years were asked first"
    assert [m[1:] for m in w.messages()[shown:]] == [
        ("Do you want to buy Choose Time Skip Amount (5 years) for $2,000?\r\nThe family moves forward 5 years, one "
         "Time Warp at a time.\r\nPress OK to confirm, or Cancel.", "Choose Time Skip Amount"),
        ("This costs $2,000, and your family has $1,999.", "Not enough money")], w.messages()[shown:]
    w.set_money(5_000.0)
    for k in range(30):
        w.set_villager(k, active=0)
    w.e.dialog_answers = [5]
    w.press(ID_SKIP)
    assert w.messages()[-1][1:] == ("Nobody at home can move forward in time. No money has been deducted.",
                                    "Choose Time Skip Amount") and w.money() == 5_000.0
    assert w.e.dialog_answers == [5], "the years are not asked when nobody can move forward"
    _three_at_home(w)
    w.e.messagebox_answer = 6
    w.press(ID_WARP)                                               # a Time Warp is queued
    paid = w.money()
    w.e.dialog_answers = [5]
    w.press(ID_SKIP)
    assert w.messages()[-1][1:] == ("A Time Warp is already on its way. Keep the game running until it is done, then "
                                    "choose the time skip.", "Not right now") and w.money() == paid
    assert w.test_time(9) == -1 and w.e.dialog_answers == [5]


def scenario_purchases_that_did_not_happen_are_logged(w: World):
    """The owner's rule (everything is logged) and the VV-to-VF porting audit (2026-12-10): every Time Warp or Choose
    Time Skip Amount that was called off or refused is a record of its own (B200History_Purchase: 0 cancelled, 1
    refused; nothing was charged, so the money given back is 0), as Virtual Families 1's; its reason a plain sentence
    (area 1 spec)."""
    bought = []
    w.e.modules["vf2history_b200.dll"] = 0x7AB00000

    def text(a):
        return w.e.cstr(a) if a else None

    def purchase(emu):
        bought.append((emu.arg(0), text(emu.arg(1)), text(emu.arg(2)), struct.unpack("<i", struct.pack("<I", emu.arg(3)))[0],
                       text(emu.arg(4)), emu.arg(5), emu.arg(6), text(emu.arg(7))))
        return (0, 0)
    w.e.dyn_procs["B200History_Purchase"] = purchase
    w.e.dyn_procs["B200History_TimeWarp"] = lambda emu: (0, 0)       # scenario_warp_is_logged checks these
    w.e.dyn_procs["B200History_TimeWarpBy"] = lambda emu: (0, 0)
    w.e.dyn_procs["B200History_TimeSkip"] = lambda emu: (0, 0)
    _three_at_home(w)
    w.set_money(5_000.0)
    w.open_time_dialog()
    warp, skip = "Time Warp", "Choose Time Skip Amount"
    w.e.messagebox_answer = 7                                      # No on the price question
    w.press(ID_WARP)
    assert bought[-1] == (0, warp, None, -1, None, 2000, 0, "No on the price question."), bought
    w.e.dialog_answers = [0]                                       # the years box: Cancel, Esc or its X
    w.press(ID_SKIP)
    assert bought[-1] == (0, skip, None, -1, None, 2000, 0, "Cancel, Esc or the window's X on the years box."), bought
    w.e.dialog_answers = [5]
    w.e.messagebox_answer = 2
    w.press(ID_SKIP)
    assert bought[-1] == (0, skip, None, -1, "Years: 5", 2000, 0, "Cancel on the price question."), bought
    w.set_money(1_999.0)
    w.press(ID_WARP)
    assert bought[-1] == (1, warp, None, -1, None, 2000, 0, "Not enough money: the family has $1999."), bought
    w.e.dialog_answers = [5]
    w.e.messagebox_answer = 1
    w.press(ID_SKIP)
    assert bought[-1] == (1, skip, None, -1, "Years: 5", 2000, 0, "Not enough money: the family has $1999."), bought
    w.set_money(5_000.0)
    w.e.messagebox_answer = 6
    w.press(ID_WARP)                                               # bought: its own Time Warp record, no purchase one
    assert len(bought) == 5, bought
    w.press(ID_WARP)
    assert bought[-1] == (1, warp, None, -1, None, 2000, 0, "A Time Warp is already on its way."), bought
    w.press(ID_SKIP)
    assert bought[-1] == (1, skip, None, -1, None, 2000, 0, "A Time Warp is under way."), bought
    assert len(bought) == 7, bought
    # paused, nobody at home, a skip under way (both buttons)
    for _ in range(5):
        _pass(w, 1_000)                                            # the Time Warp is given
    w.set_field(1009)
    w.press(ID_SKIP)
    assert bought[-1] == (1, skip, None, -1, None, 2000, 0, "The game is paused."), bought
    w.set_field(10)
    for k in range(30):
        w.set_villager(k, active=0)
    w.press(ID_SKIP)
    assert bought[-1] == (1, skip, None, -1, None, 2000, 0, "Nobody at home can move forward in time."), bought
    _three_at_home(w)
    _start_skip(w, 5)
    w.e.messagebox_answer = 6
    w.press(ID_WARP)
    assert bought[-1] == (1, warp, None, -1, None, 2000, 0, "A time skip is under way."), bought
    w.press(ID_SKIP)
    assert bought[-1] == (1, skip, None, -1, None, 2000, 0, "A time skip is already under way."), bought
    assert len(bought) == 11, bought


def scenario_time_skip_blocks_the_time_warp(w: World):
    """While a skip is under way, Time Warp and another skip are refused with VV's words, "Not right now" (they would
    replace its queued step); the years still to come are named."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _first_step(w)
    assert w.money() == 8_000.0
    w.e.messagebox_answer = 6
    w.press(ID_WARP)
    assert w.messages()[-1][1:] == ("A time skip is already under way (6 more years to go). Keep the game running "
                                    "until it is done.", "Not right now"), w.messages()[-1]
    shown = len(w.e.dialogs)
    _start_skip(w, 5)
    assert w.messages()[-1][1:] == ("A time skip is already under way (6 more years to go). Keep the game running "
                                    "until it is done.", "Not right now"), w.messages()[-1]
    assert len(w.e.dialogs) == shown, "the years are not asked"
    assert w.money() == 8_000.0 and w.test_time(10) == 9
    one = World(w.exe_path, w.dll_path, w.delta, install=True)
    _three_at_home(one)
    one.set_money(10_000.0)
    one.open_time_dialog()
    _start_skip(one, 4)
    _first_step(one)
    _start_skip(one, 5)
    assert one.messages()[-1][1] == ("A time skip is already under way (1 more year to go). Keep the game running "
                                     "until it is done."), one.messages()[-1]


def _skip_file_system(w: World, folder: str = "C:\\Saves"):
    """theGameState's MakeGameStatePath (vtable +0Ch) in the emulated state: "<folder>\\slot<N>.sav"; the folder is
    there. Returns the time skip's file of slot N."""
    e = w.e
    vt = e.alloc(0x40)
    fn = e.fake_code(b"\xC2\x04\x00")
    names = {}

    def make_path(emu):
        slot = emu.arg(0)
        if slot not in names:
            text = f"{folder}\\slot{slot}.sav".encode() + b"\0"
            names[slot] = emu.alloc(len(text))
            emu.write(names[slot], text)
        return names[slot], 4
    e.seam_live(fn, make_path)
    e.w32(vt + 0x0C, fn)
    e.w32(w.state, vt)
    e.folders.add(folder)
    return lambda slot: f"{folder}\\Virtual Families 2 Patcher Data\\Time Skip\\slot{slot}.sav.dat"


def _skip_file(data: bytes, step: bool = False):
    """(years, done, left, charged, free, ages) of a time skip file (version 2), and with `step` the step under way's
    (years, slots not yet given it)."""
    import struct as _s
    assert len(data) == 164 and data[:8] == b"VF2TSKIP"
    v = _s.unpack("<8sI5I30iiII", data)
    assert v[1] == 2
    out = v[2:7] + (list(v[7:37]),)
    return out + ((v[37], v[38]),) if step else out


def _skip_file_v1(data: bytes) -> bytes:
    """The same skip as a version 1 file (156 bytes, no step words: what an older DLL wrote)."""
    import struct as _s
    body = bytearray(data[:152])
    body[8:12] = _s.pack("<I", 1)
    h = 2166136261
    for b in body:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return bytes(body) + _s.pack("<I", h)


def _save(w: World, slot: int):
    assert w.e.call(w.vtable_slot(w.game_state_vtable(), 14), (slot,), ecx=w.state) & 0xFF == 1


def _load(w: World, slot: int):
    w.load_result = 1
    w.load_sets_field = 10
    assert w.e.call(w.vtable_slot(w.game_state_vtable(), 13), (slot,), ecx=w.state) & 0xFF == 1


def scenario_time_skip_drops_at_a_load(w: World):
    """Loading a save with no time skip file drops the rest of a skip: nothing more is queued, aged, logged or shown."""
    warps, skips, _cheats = _skip_logs(w)
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _first_step(w)
    _load(w, 1)
    assert w.test_time(9) == -1
    shown = len(w.messages())
    for _ in range(5):
        _pass(w, 1_000)
    assert [w.age(k) for k in (0, 1, 2)] == [162, 162, 162] and len(warps) == 1 and len(skips) == 1
    assert len(w.messages()) == shown


def scenario_time_skip_unpaid_dropped_at_a_load_is_logged(w: World):
    """The reviewer on #679: a skip bought but not yet started (nothing charged, never in a file) that a load drops gets
    a "Purchase refused" record, at the next aging call (Family History writes nothing during a load), once."""
    _skip_logs(w)
    bought = []
    w.e.dyn_procs["B200History_Purchase"] = lambda emu: (
        bought.append((emu.arg(0), w.e.cstr(emu.arg(1)), emu.arg(5), emu.arg(6), w.e.cstr(emu.arg(7)))), (0, 0))[1]
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _load(w, 1)
    assert bought == [], "nothing during the load"
    _pass(w)
    _pass(w, 1_000)
    assert bought == [(1, "Choose Time Skip Amount", 2000, 0,
                       "A save was loaded before the first Time Warp was due, so the time skip bought before it did "
                       "not start. Nothing was charged.")], bought
    assert w.money() == 10_000.0 and w.test_time(9) == -1


def scenario_time_skip_survives_a_quit(w: World):
    """VV's story_queue.inc (area 1 spec): every save writes the paid skip under way to the slot's own file in the
    Patcher Data folder (whole, then moved over the old file); loading the slot goes on with the rest for the same
    family, not charged again; done, the next save removes the file."""
    warps, skips, _cheats = _skip_logs(w)
    path = _skip_file_system(w)
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _save(w, 2)
    assert path(2) not in w.e.files, "nothing is paid before the first step: no file"
    _first_step(w)
    assert w.money() == 8_000.0 and w.test_time(9) == 3
    _save(w, 2)
    years, done, left, charged, free, ages, step = _skip_file(w.e.files[path(2)], step=True)
    assert (years, done, left, charged, free) == (9, 3, 6, 2000, 0)
    assert ages[:3] == [162, 162, 162] and ages[3:] == [-1] * 27
    assert step == (0, 0), "the step was given to everyone: none under way"
    moves = [c for c in w.e.calls if c[0] == "MoveFileExA"]
    assert moves[-1] == ("MoveFileExA", path(2) + ".new", path(2), 0x9), moves      # REPLACE_EXISTING | WRITE_THROUGH
    assert path(2) + ".new" not in w.e.files
    # quit; the game starts again and loads the slot: the same family goes on, not charged again
    again = World(w.exe_path, w.dll_path, w.delta, install=True)
    warps, skips, _cheats = _skip_logs(again)
    _skip_file_system(again)
    _game_screens(again)                                           # the island is played again
    again.e.files = dict(w.e.files)
    _three_at_home(again)
    for k in (0, 1, 2):
        again.set_villager(k, age=162)
    again.set_money(100.0)
    _load(again, 2)
    assert again.test_time(9) == -1, "compared with the family at its first aging"
    _pass(again)
    assert again.test_time(9) == 3 and again.test_time(10) == 9 and again.test_time(12) == 1
    for _ in range(8):
        _pass(again, 1_000)
    assert again.test_time(9) == -1 and again.money() == 100.0, ("not charged again", again.test_time(9), again.money())
    assert [a for (_w, a, c, _f, _b) in warps] == [60, 60] and all(c == 0 for (_w, _a, c, _f, _b) in warps), warps
    assert [b for *_x, b in warps] == ["Choose Time Skip Amount (years 4 to 6 of 9)",
                                       "Choose Time Skip Amount (years 7 to 9 of 9)"], warps
    assert skips == [(9, 0, 9, "finished.")], skips
    assert again.messages()[-1] == ("MessageBoxW", "9 years have passed.", "Time Skip")
    _save(again, 2)
    assert path(2) not in again.e.files, "done: the file goes"
    # a save that cannot be written leaves the old file whole
    w.e.fail_writes = True
    before = w.e.files[path(2)]
    _pass(w)
    _pass(w, 1_000)                                                # step 2: 6 of 9
    _save(w, 2)
    assert w.e.files[path(2)] == before and path(2) + ".new" not in w.e.files
    w.e.fail_writes = False
    _save(w, 2)
    assert _skip_file(w.e.files[path(2)])[:3] == (9, 6, 3)


def scenario_time_skip_in_a_deep_save_folder(w: World):
    """A save folder so deep that the game's save path stays under MAX_PATH but the slot's Time Skip file (and its
    ".new" file) is past it (260): written whole, moved over the old file with REPLACE_EXISTING | WRITE_THROUGH and
    read at the load by its long form (runtime/native/common/long_path.h), as in a short folder. Before it the ANSI
    calls failed past MAX_PATH: the skip was never kept, and a quit charged it again."""
    from b200_time_emu import deep_folder
    folder = deep_folder("C:\\Saves", 215)
    _warps, _skips, _cheats = _skip_logs(w)
    path = _skip_file_system(w, folder)
    assert len(folder + "\\slot2.sav") < 260 < len(path(2)), len(path(2))
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _first_step(w)
    _save(w, 2)
    assert _skip_file(w.e.files[path(2)])[:5] == (9, 3, 6, 2000, 0)
    assert ("MoveFileExW", path(2) + ".new", path(2)) in w.e.long_calls, w.e.long_calls
    assert [c for c in w.e.calls if c[0] == "MoveFileExA"][-1][3] == 0x9, "REPLACE_EXISTING | WRITE_THROUGH"
    assert path(2) + ".new" not in w.e.files and not w.e.too_long, w.e.too_long
    again = World(w.exe_path, w.dll_path, w.delta, install=True)
    _skip_logs(again)
    _skip_file_system(again, folder)
    _game_screens(again)
    again.e.files = dict(w.e.files)
    _three_at_home(again)
    for k in (0, 1, 2):
        again.set_villager(k, age=162)
    again.set_money(100.0)
    _load(again, 2)
    _pass(again)
    assert again.test_time(9) == 3 and again.test_time(10) == 9, "the same family goes on with the rest"
    assert ("CreateFileW", path(2)) in again.e.long_calls and not again.e.too_long, again.e.too_long


def scenario_time_skip_dropped_for_another_family(w: World):
    """The slot's file names a family that is not the one loaded (most of its members not at home at the age it holds):
    dropped, with its "Time Skip" end record, and the file goes. A damaged file is never used. A save of a slot with no
    paid skip removes its file."""
    warps, skips, _cheats = _skip_logs(w)
    path = _skip_file_system(w)
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _first_step(w)
    _save(w, 3)
    saved = w.e.files[path(3)]
    other = World(w.exe_path, w.dll_path, w.delta, install=True)
    warps, skips, _cheats = _skip_logs(other)
    _skip_file_system(other)
    other.e.files = {path(3): saved}
    _three_at_home(other)
    for k in (0, 1, 2):
        other.set_villager(k, age=30)                              # another, younger family
    _load(other, 3)
    _pass(other)
    for _ in range(4):
        _pass(other, 1_000)
    assert other.test_time(9) == -1 and warps == []
    assert skips == [(9, 0, 3, "stopped early. Another family was loaded.")], skips
    assert path(3) not in other.e.files
    # one of three at the age it holds is not most of them; two of three are
    # an older DLL's version 1 file (no step words) is still read: the same family goes on
    o = World(w.exe_path, w.dll_path, w.delta, install=True)
    _skip_logs(o)
    _skip_file_system(o)
    o.e.files = {path(3): _skip_file_v1(saved)}
    _three_at_home(o)
    for k in (0, 1, 2):
        o.set_villager(k, age=162)
    _load(o, 3)
    _pass(o)
    assert o.test_time(9) == 3, o.test_time(9)
    # the reviewer on #679: a save made while a step was half given (slot 1 not yet given it) gives the rest of the
    # step to slot 1 only at the load, never a second time to slots 0 and 2, and writes no second Time Warp record
    import struct as _s
    half = bytearray(saved[:152])
    half[8:12] = _s.pack("<I", 2)
    half[32 + 4:32 + 8] = _s.pack("<i", 102)                       # slot 1: 60 ticks (3 years) behind
    half += _s.pack("<iI", 3, 1 << 1)
    h = 2166136261
    for b in half:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    half += _s.pack("<I", h)
    o = World(w.exe_path, w.dll_path, w.delta, install=True)
    owarps, _oskips, _c = _skip_logs(o)
    _skip_file_system(o)
    o.e.files = {path(3): bytes(half)}
    _three_at_home(o)
    for k, age in ((0, 162), (1, 102), (2, 162)):
        o.set_villager(k, age=age)
    _load(o, 3)
    _pass(o)
    assert o.age(1) - o.age(0) == 0 and o.age(2) == o.age(0), [o.age(k) for k in (0, 1, 2)]
    assert owarps == [] and o.test_time(9) == 3, (owarps, o.test_time(9))
    for same, kept in ((1, False), (2, True)):
        o = World(w.exe_path, w.dll_path, w.delta, install=True)
        _skip_logs(o)
        _skip_file_system(o)
        o.e.files = {path(3): saved}
        _three_at_home(o)
        for k in (0, 1, 2):
            o.set_villager(k, age=162 if k < same else 30)
        _load(o, 3)
        _pass(o)
        assert (o.test_time(9) == 3) == kept, (same, o.test_time(9))
    # a damaged file is never used (and nothing is logged)
    damaged = bytearray(saved)
    damaged[20] ^= 1
    d = World(w.exe_path, w.dll_path, w.delta, install=True)
    warps, skips, _cheats = _skip_logs(d)
    _skip_file_system(d)
    d.e.files = {path(3): bytes(damaged)}
    _three_at_home(d)
    for k in (0, 1, 2):
        d.set_villager(k, age=162)
    _load(d, 3)
    _pass(d)
    assert d.test_time(9) == -1 and skips == []
    # a new family saved in the slot: no paid skip, the file goes
    _save(d, 3)
    assert path(3) not in d.e.files


def scenario_time_skip_stops_when_nobody_is_left(w: World):
    """Everyone the step was for died or left: the skip stops with its end record and no notice. Another family (none
    of the step's members still at home and older) stops it too, with its end record."""
    warps, skips, _cheats = _skip_logs(w)
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    _start_skip(w, 9)
    _first_step(w)
    for k in (0, 1, 2):
        w.e.w32(w.villager_base(k) + 0x6B00, 0)                    # all three die
    shown = len(w.messages())
    _pass(w, 1_000)                                                # the game calls nobody's aging now
    w.press(ID_NORMAL)
    w.e.messagebox_answer = 6
    w.press(ID_WARP)                                               # the window notices the skip cannot go on
    assert w.test_time(9) == -1
    assert skips[-1] == (9, 0, 3, "stopped early. Nobody at home can move forward in time."), skips
    assert not any(m[2] == "Time Skip" for m in w.messages()[shown:])
    # another family in the same slots
    other = World(w.exe_path, w.dll_path, w.delta, install=True)
    warps, skips, _cheats = _skip_logs(other)
    _three_at_home(other)
    other.set_money(10_000.0)
    other.open_time_dialog()
    _start_skip(other, 9)
    _first_step(other)
    _pass(other)
    for k in (0, 1, 2):
        other.set_villager(k, age=30)                              # a new, younger family
    _pass(other, 1_000)
    assert other.test_time(9) == -1 and [other.age(k) for k in (0, 1, 2)] == [32, 32, 32]
    assert len(warps) == 1 and skips[1:] == [(9, 0, 3, "stopped early. Another family is at home.")], skips


def scenario_time_skip_refused_while_paused(w: World):
    """As in VV: paused, the button is refused with VV's words (money for VV's tech points); nothing is asked, queued
    or paid; the refusal is logged."""
    warps, skips, _cheats = _skip_logs(w)
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    w.set_field(1009)
    shown = len(w.e.dialogs)
    _start_skip(w, 5)
    assert w.messages()[-1] == ("MessageBoxW", "Choose Time Skip Amount is unavailable while the game is paused. No "
                                "money has been deducted.", "Choose Time Skip Amount"), w.messages()[-1]
    assert len(w.e.dialogs) == shown and w.e.dialog_answers == [5], "the years are not asked"
    assert w.test_time(9) == -1 and w.test_time(5) == 0 and w.money() == 10_000.0
    assert warps == [] and skips == [] and not w.e.timers


def scenario_time_skip_money_spent_before_the_first_step(w: World):
    """The money was spent between OK and the first step: nothing is queued or charged, the log says so (a refused
    purchase: it never started), and a message tells the player."""
    warps, skips, _cheats = _skip_logs(w)
    _three_at_home(w)
    w.set_money(2_500.0)
    w.open_time_dialog()
    _start_skip(w, 5)
    w.set_money(1_000.0)
    shown = len(w.messages())
    _first_step(w)
    assert w.test_time(9) == -1 and w.money() == 1_000.0 and warps == [] and skips == [] and not w.e.timers
    assert w.messages()[shown:] == [("MessageBoxW", "Your family no longer has $2,000, the price of Choose Time Skip "
                                     "Amount (the same as the store's Time Warp), so the time skip did not start. "
                                     "No money has been deducted.", "Choose Time Skip Amount")], w.messages()[shown:]
    assert [w.age(k) for k in (0, 1, 2)] == [102, 102, 102]


EM_LIMITTEXT, EM_SETSEL = 0xC5, 0xB1


def scenario_time_skip_years_box(w: World):
    """Virtual Families 1's and VV's years box: "How many years to skip? (1-72)", a 2-character box holding 1, focused
    and selected, "years", the note, OK and Cancel. Anything but 1 to 72 is refused with "Enter a number of years from
    1 to 72." and the box is focused and selected again."""
    _three_at_home(w)
    w.set_money(10_000.0)
    w.open_time_dialog()
    w.e.dialog_answers = [0]
    w.press(ID_SKIP)
    tmpl, _owner, proc = w.e.dialogs[-1]
    texts = w.template_texts(tmpl)
    for want in ("Choose Time Skip Amount", "How many years to skip? (1-72)", "years", "OK", "Cancel"):
        assert want in texts, want
    w.e.dlg_messages.clear()
    w.e.focus.clear()
    assert w.e.call(proc, (0x778, WM_INITDIALOG, 0, 0)) == 0, "the focus is set: FALSE"
    assert (590, EM_LIMITTEXT, 2, 0) in w.e.dlg_messages and (590, EM_SETSEL, 0, 0xFFFFFFFF) in w.e.dlg_messages
    assert w.e.dlg_ints[-1] == (590, 1) and w.e.focus == [0x9000 + 590]
    assert w.e.status_text == ("The family moves forward one Time Warp at a time (up to 3 years each), and the game "
                               "runs normally after each: birthdays, babies, leaving home and old age all happen as "
                               "after a Time Warp. It costs $2,000 once, the Time Warp's price. Keep the game running "
                               "(not paused) until it is done.")
    for number, ok in ((0, True), (73, True), (5, False), (1000, True)):
        w.e.dlg_int = (number, ok)
        w.e.ended.clear()
        w.e.focus.clear()
        w.e.dlg_messages.clear()
        assert w.e.call(proc, (0x778, WM_COMMAND, 1, 0)) == 1
        assert w.e.ended == [] and w.messages()[-1][1:] == ("Enter a number of years from 1 to 72.",
                                                             "Choose Time Skip Amount"), number
        assert w.e.focus == [0x9000 + 590] and (590, EM_SETSEL, 0, 0xFFFFFFFF) in w.e.dlg_messages, number
    for number in (1, 72):
        w.e.dlg_int = (number, True)
        w.e.ended.clear()
        w.e.call(proc, (0x778, WM_COMMAND, 1, 0))
        assert w.e.ended == [number]
    w.e.ended.clear()
    w.e.call(proc, (0x778, WM_COMMAND, 2, 0))
    assert w.e.ended == [0], "Cancel"
    # free: the note says so
    free = w.with_free_section(1)
    _three_at_home(free)
    free.open_time_dialog()
    free.e.dialog_answers = [0]
    free.press(ID_SKIP)
    free.e.call(free.e.dialogs[-1][2], (0x778, WM_INITDIALOG, 0, 0))
    assert "It is free: Free and Guaranteed Cheats is on. Keep the game running" in free.e.status_text


def scenario_story_page_button(w: World):
    """The Story / Cheat Upgrades page's Choose Time Skip Amount button (vf2story_b200.dll) is this purchase:
    B200Time_TimeSkipPrice for its label (-2 not installed, 0 free, else the store's price) and B200Time_ChooseTimeSkip
    for the click (1 when the skip is on its way)."""
    price = w.e.dll_export("B200Time_TimeSkipPrice")
    choose = w.e.dll_export("B200Time_ChooseTimeSkip")
    assert w.e.call(price) == 2000
    _three_at_home(w)
    w.set_money(5_000.0)
    _game_screens(w)
    w.e.dialog_answers = [0]
    assert w.e.call(choose, (0x4444,)) == 0 and w.e.dialogs[-1][1] == 0x4444, "Cancel: 0, over the page"
    w.e.dialog_answers = [3]
    w.e.messagebox_answer = 1
    assert w.e.call(choose, (0x4444,)) == 1 and w.test_time(10) == 3 and w.test_time(9) == 0
    assert w.e.call(choose, (0x4444,)) == 0 and w.messages()[-1][2] == "Not right now"
    free = w.with_free_section(1)
    assert free.e.call(free.e.dll_export("B200Time_TimeSkipPrice")) == 0
    off = World(w.exe_path, w.dll_path, w.delta, install=False)
    assert struct.unpack("<i", struct.pack("<I", off.e.call(off.e.dll_export("B200Time_TimeSkipPrice"))))[0] == -2
    assert off.e.call(off.e.dll_export("B200Time_ChooseTimeSkip"), (0x4444,)) == 0 and not off.messages()


ALL = [scenario_time_skip_in_a_deep_save_folder, 
    scenario_time_skip_runs_as_time_warps,
    scenario_time_skip_one_year,
    scenario_time_skip_72_years,
    scenario_time_skip_is_logged,
    scenario_time_skip_refusals,
    scenario_purchases_that_did_not_happen_are_logged,
    scenario_time_skip_blocks_the_time_warp,
    scenario_time_skip_survives_a_quit,
    scenario_time_skip_unpaid_dropped_at_a_load_is_logged,
    scenario_time_skip_dropped_for_another_family,
    scenario_story_page_button,
    scenario_time_skip_stops_when_nobody_is_left,
    scenario_time_skip_years_box,
    scenario_time_skip_refused_while_paused,
    scenario_time_skip_no_step_while_paused,
    scenario_time_skip_waits_for_game_dialogs,
    scenario_time_skip_without_the_dialog_check_would_step,
    scenario_time_skip_waits_for_the_tutorial_tip,
    scenario_time_skip_waits_for_other_screens,
    scenario_time_skip_money_spent_before_the_first_step,
    scenario_warp_is_logged,
    scenario_plan_matches_the_sites,
    scenario_install_diff_is_exactly_the_plan,
    scenario_button_placed,
    scenario_slot3_dispatch,
    scenario_sdl_missing_does_not_matter,
    scenario_speed_controls,
    scenario_pause_resume_match_the_space_key,
    scenario_time_warp,
    scenario_time_warp_skips_the_unlucky,
    scenario_warp_button,
    scenario_warp_pressed_twice_charges_once,
    scenario_warp_costs_the_store_price,
    scenario_warp_costs_what_the_store_charges,
    scenario_warp_refused_when_short,
    scenario_warp_free_with_the_cheat,
    scenario_save_normalises_the_speed,
    scenario_load_normalises_the_speed,
    scenario_pause_row_drawn_at_every_speed,
    scenario_pause_no_resumes_the_time_controls_speed,
]
STOCK = [
    scenario_stock_pause_row_is_blank_at_a_time_controls_speed,
    scenario_stock_constructor_without_the_plan,
    scenario_slot3_without_the_plan,
    scenario_stock_aging_without_the_plan,
]
OFF = [scenario_off_changes_nothing, scenario_pins_are_enforced, scenario_disagreeing_evidence_is_refused,
       scenario_sites_match_the_generator, scenario_call_sites_must_be_the_expected_calls,
       scenario_slots_must_be_the_one_pointer]


def run_installed(exe, dll, delta):
    for fn in ALL:
        fn(World(exe, dll, delta, install=True))


def run_stock(exe, dll, delta):
    """The DLL is loaded and asked for its plan with the setting off; nothing is written."""
    for fn in STOCK:
        w = World(exe, dll, delta, install=False)
        w.test_plan(False)
        assert w.code_unchanged()
        fn(w)
    for fn in OFF:
        fn(World(exe, dll, delta, install=False))


# ====================================================================== the loader, end to end
def loader_sites(exe_path):
    """(.vf2time flag VA, VA of theGame::Init's first call opcode, that call's target) in a B201 executable."""
    import pefile
    pe = pefile.PE(str(exe_path))
    base = pe.OPTIONAL_HEADER.ImageBase
    data = pe.__data__

    def u32_at(va):
        return struct.unpack("<I", pe.get_data(va - base, 4))[0]
    flag = [base + s.VirtualAddress for s in pe.sections if s.Name.rstrip(b"\0") == b".vf2time"]
    assert len(flag) == 1, "the executable has no .vf2time section"
    i = bytes(data).find(b".?AVtheGame@@\0")
    td = base + pe.get_rva_from_offset(i) - 8
    rdata = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".rdata"][0]
    blob = rdata.get_data()
    col = None
    j = blob.find(struct.pack("<I", td))
    while j >= 0:
        if j >= 12 and struct.unpack_from("<II", blob, j - 12) == (0, 0):
            col = base + rdata.VirtualAddress + j - 12
            break
        j = blob.find(struct.pack("<I", td), j + 1)
    assert col, "theGame's RTTI not found"
    k = blob.find(struct.pack("<I", col))
    vtable = base + rdata.VirtualAddress + k + 4
    init = u32_at(vtable + 16)
    call = init + 0x26
    assert pe.get_data(call - base, 1) == b"\xE8"
    target = (call + 5 + struct.unpack("<i", pe.get_data(call + 1 - base, 4))[0]) & 0xFFFFFFFF
    return flag[0], call, target


EXE_PATH = "C:\\Game\\Virtual Families 2 - B201.exe"
DLL_PATH = "C:\\Game\\Virtual Families 2 Patcher Files\\vf2time_b200.dll"


def run_loader(exe, dll, delta, flag, ini, dll_present=True):
    """Run the executable's REAL loader wrapper (as theGame::Init's first call would) with the DLL it would
    load, against the emulated Win32 imports. Returns (world, wrapper result, calls log)."""
    w = World(exe, dll, delta, install=False)
    e = w.e
    flag_va, call_va, wrapper = loader_sites(exe)
    log = []
    if flag is not None:  # None: leave the byte the executable file has
        e.write(flag_va + delta, bytes([flag]))

    def wide(addr, text):
        raw = text.encode("utf-16-le") + b"\0\0"
        e.write(addr, raw)
        return len(text)

    def exe_get_module_file_name(emu):
        log.append("exe:GetModuleFileNameW")
        return wide(emu.arg(1), EXE_PATH), 12

    def exe_load_library(emu):
        log.append("exe:LoadLibraryW " + emu.wstr(emu.arg(0)))
        return (0x30000000 if dll_present else 0), 4

    def exe_get_proc(emu):
        name = emu.cstr(emu.arg(1))
        log.append("exe:GetProcAddress " + name)
        return (emu.dll_export("B200Time_Startup") if name == "B200Time_Startup" else 0), 8
    e.bind_exe_imports({"GetModuleFileNameW": exe_get_module_file_name, "LoadLibraryW": exe_load_library,
                        "GetProcAddress": exe_get_proc})

    def dll_get_module_file_name(emu):
        log.append("dll:GetModuleFileNameW")
        return wide(emu.arg(1), DLL_PATH), 12

    def dll_get_ini(emu):
        log.append("dll:GetPrivateProfileIntW " + emu.wstr(emu.arg(3)))
        return ini, 16

    def dll_virtual_protect(emu):
        emu.w32(emu.arg(3), 0x20)
        return 1, 16
    e.imports.update({
        "GetModuleFileNameW": dll_get_module_file_name, "GetPrivateProfileIntW": dll_get_ini,
        "VirtualProtect": dll_virtual_protect, "FlushInstructionCache": lambda emu: (1, 12),
        "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0), "GetLastError": lambda emu: (0, 0),
    })
    # binding the import slots is the test's own write: measure changes from here
    w.orig_code = [(addr, e.read(addr, size)) for addr, size in w._code_ranges()]
    e.call(e.dll_export("B200Time_TestSetModule"), (0x30000000,))
    result = e.call(wrapper + delta, ())
    return w, result, log


def scenario_loader_cases(exe, dll, delta):
    """The dormant loader: byte 0 never loads the DLL; byte 1 loads it; the DLL installs only when its ini says 1."""
    probe = World(exe, dll, delta, install=False)
    flag_va, call_va, wrapper = loader_sites(exe)
    for flag, ini, present, installs, loads in ((0, 1, True, False, False), (1, 0, True, False, True),
                                                 (1, 1, False, False, True), (1, 1, True, True, True)):
        w, result, log = run_loader(exe, dll, delta, flag, ini, present)
        assert result == w.state, "the wrapper must return theGameState::Get()'s result"
        loaded = any(x.startswith("exe:LoadLibraryW") for x in log)
        assert loaded == loads, (flag, ini, present, log)
        if loaded:
            assert [x for x in log if x.startswith("exe:LoadLibraryW")] == [
                "exe:LoadLibraryW C:\\Game\\Virtual Families 2 Patcher Files\\vf2time_b200.dll"], log
        changed = w.changed_code_bytes()
        if not installs:
            assert not changed, (flag, ini, present, len(changed))
            assert not any(x.startswith("dll:GetPrivateProfileIntW") for x in log) or ini == 0 or present
            continue
        assert changed
        # the three vtable slots and the two call sites now lead into the DLL
        for slot in ("OPTIONS_SLOT_HANDLE_MESSAGE", "GAME_STATE_SLOT_LOAD", "GAME_STATE_SLOT_SAVE"):
            assert 0x30000000 <= w.e.r32(w.s(slot)) < 0x30030000, slot
        for site in ("OPTIONS_CTOR_LAST_CALL", "TIMEFLOW_INCREMENT_AGE_CALL"):
            a = w.s(site)
            target = (a + 5 + struct.unpack("<i", w.e.read(a + 1, 4))[0]) & 0xFFFFFFFF
            assert 0x30000000 <= target < 0x30030000, site
        # and it works: the Time Controls button opens the dialog through the installed slot
        d = w.make_dialog()
        assert w.call_handle_message(d, 8, 9) & 0xFF == 1 and len(w.e.dialogs) == 1
    # the wrapper twice (theGame::Init is one call, but a second must be harmless): the DLL is loaded once
    w, result, log = run_loader(exe, dll, delta, 1, 1, True)
    again = w.e.call(loader_sites(exe)[2] + delta, ())
    assert again == w.state
    assert len([x for x in log if x.startswith("exe:LoadLibraryW")]) == 1
