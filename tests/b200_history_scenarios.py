"""Scenarios for the Family History DLL (vf2history_b200.dll), run under tests/b200_time_emu.py.

Each scenario takes a fresh HistoryWorld and raises AssertionError on a wrong result. A HistoryWorld is the
REAL B200 core executable and the REAL compiled test DLL in one unicorn address space (at the link address
and relocated, as Windows does with ASLR), with the DLL's hooks written exactly as its own plan says.

Every hook is reached from its live caller: the game's own instructions run up to and through the call the
DLL retargets (or, for CVillager::Impregnate, into the jmp written at its entry), so each scenario proves the
retargeted call lands in the DLL, the DLL chains to the function the game called, and the line is written.

Game code that runs for real: CVillager::Impregnate from its first instruction to its `ret 14h` (the twin /
triplet decision, the reserved baby slots, AddOffspring for each baby); theRealtimeManager::UpdateAll's call
of the physiology pass, then the pass's own delivery code (the first, second and third baby, the pregnancy
cleared); CVillagerManager::AllVillagersTimeflowUpkeep whole (all 30 slots: the dead villager deactivated and
reported, a child of 17Ch reaching college age leaving home), CFamilyTree::ReportDeath, CVillagerPlans::
StartNewBehavior's death tail; CDatingScene's accepted marriage through CFamilyTree::UpdateParents; the
patcher's generated Divorce Spouse block (VillagerExists, GetVillager, GetVillagerInFocus, DetachAll,
memset, UpdateCurrentFamilyRecord); CAdoptionScene::HandleMessage's new-family and Next Generation calls
(StartFamilyTree, B200's generation wrapper, StartNextGeneration); The Little Visitor 1 / 2 and The Talent
Scout's ImpactGame whole; the store's Adoption Services and Boarding School blocks (Boarding School through
the store's own jump table); CIslandEvents::FireEvent whole (the candidate scan, the random pick, the
mEventHasFired write) and CIslandEventDialog's constructor head (the title stored at +54h);
theOptionsDialog::EvictFamily's call of CFamilyTree::EvictFamily (Reset, the evicted flag); the title
menu's confirmed Start Over stub; theGameState's Load slot.

Seams (recorded, never real): theStringManager (the live table is built at run time: each id answers the
executable's own static text), MakeGameStatePath (a fixed folder), the clock (GetSecondsFromGameStart),
ldwGameState::GetRandom (scripted), the achievement counters, CMoney::Add, the life-event queue, the spawn
calls (they take the first free slot, as FindEmptySlot does), GetMatriarch / GetPatriarch, the family-tree
appearance observer B200 puts on UpdatePeepRecord, CVillager::Reset, SetCarrying, the physiology pass's
other upkeep (its entry runs only the delivery block), the bodies of theGameState::Load and ::Init, the
island event dialog's constructor body in FireEvent (it does what its proved head does: +50h the event,
+54h the title text, +4Ch ready), ldwDialog::DoModal's body and the dialog destructor, and the DLL's Win32
file imports (an in-memory file system).
"""
from __future__ import annotations

import os
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime" / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import b200_history_sites as S  # noqa: E402
import gen_b200_history_sites as G  # noqa: E402
import vf2_family_history as FH  # noqa: E402
import vf2_game_text as T  # noqa: E402
import vf2_names as N  # noqa: E402

from b200_time_emu import DLL_BASE, Emu, EmuError, find_first_file_seams  # noqa: E402
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,  # noqa: E402
                               UC_X86_REG_EDX, UC_X86_REG_EDI, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP)
from unicorn import UC_HOOK_CODE  # noqa: E402

STRIDE = S.VILLAGER_STRIDE
SAVE_DIR = "C:\\Users\\Tester\\Documents\\LDW\\VF2 History Test"
ROOT = SAVE_DIR + "\\Virtual Families 2 Patcher\\Save "
DLL_PATH = "C:\\Game\\Virtual Families 2 Patcher Files\\vf2history_b200.dll"
INVALID = 0xFFFFFFFF
NOW = 50_000_000                 # the game clock (seconds)
SPEED = 10                       # theGameState+25B18h
ERROR_FILE_NOT_FOUND, ERROR_PATH_NOT_FOUND, ERROR_ALREADY_EXISTS, ERROR_NO_MORE_FILES = 2, 3, 183, 18
STAMP = "[2026-10-25 21:07:05] "  # GetLocalTime below
GUARD = b"\xAB" * 32             # after every heap buffer the DLL allocates
NAMES_FILE = SAVE_DIR + "\\Virtual Families 2 Patcher Data\\Names\\Virtual Families 2{slot}.ldw.txt"

_PROVED = {}


def proved(exe_path):
    """(model of the core variant, derived sites of this executable, pin locations), cached."""
    key = str(exe_path)
    if key not in _PROVED:
        core = os.environ.get("VF2_B200_CORE_EXE") or key
        model = G.validate(Path(core).read_bytes())
        exe = G.Exe(Path(key).read_bytes())
        _PROVED[key] = (model, G.resolve(exe, model), G.locate(exe, model), G._string_table(exe))
    return _PROVED[key]


def s32(v):
    return struct.unpack("<i", struct.pack("<I", v & 0xFFFFFFFF))[0]


class _Files(dict):
    """The files, each with a last-write time: a clock tick at every change (GetFileAttributesExA)."""

    def __init__(self):
        super().__init__()
        self.times = {}
        self.clock = 0

    def __setitem__(self, k, v):
        self.clock += 1
        self.times[k] = self.clock
        super().__setitem__(k, v)

    def update(self, *args, **kw):
        for k, v in dict(*args, **kw).items():
            self[k] = v

    def __delitem__(self, k):
        self.times.pop(k, None)
        super().__delitem__(k)

    def pop(self, k, *default):
        self.times.pop(k, None)
        return super().pop(k, *default)


class FileSystem:
    """The DLL's Win32 file imports over a dict (case-insensitive paths)."""

    def __init__(self):
        self.files = _Files()
        self.locked = set()             # paths another program holds open (sharing violation)
        self.dirs = set()
        self.local = (2026, 10, 0, 25, 21, 7, 5, 0)   # what GetLocalTime answers (set_clock)
        self.stamps = {STAMP}                          # every record stamp the clock has given
        self.handles = {}
        self.finds = {}
        self.next = 0x100
        self.last_error = 0
        self.locked = set()             # files another program holds open: DeleteFileA fails on them
        self.log = []
        self.heap = []                  # (address, bytes) of every HeapAlloc
        self.emu = None

    @staticmethod
    def key(path):
        return path.replace("/", "\\").lower()

    def parent(self, path):
        return self.key(path).rsplit("\\", 1)[0]

    def mkdirs(self, path):
        parts = self.key(path).split("\\")
        for i in range(1, len(parts) + 1):
            self.dirs.add("\\".join(parts[:i]))

    def write(self, path, data):
        self.mkdirs(self.parent(path))
        self.files[self.key(path)] = bytes(data)

    def read(self, path):
        return self.files.get(self.key(path))

    def text(self, path):
        """A Family History file read strictly as UTF-8 (the log's encoding: an invalid byte fails the read)."""
        raw = self.read(path)
        return None if raw is None else raw.decode("utf-8")

    def exists(self, path):
        return self.key(path) in self.files

    def under(self, folder):
        k = self.key(folder) + "\\"
        return sorted(f for f in self.files if f.startswith(k))

    def touch(self, path):
        """Another program saved the file unchanged: only its last-write time moves."""
        k = self.key(path)
        self.files[k] = self.files[k]

    def bind(self, emu):
        fs = self

        def create(e):
            path = e.cstr(e.arg(0))
            access, disposition = e.arg(1), e.arg(4)
            k = fs.key(path)
            fs.log.append(("CreateFileA", path, access, disposition))
            if k in fs.locked:
                fs.last_error = 32                  # ERROR_SHARING_VIOLATION
                return INVALID, 28
            if disposition == 3:            # OPEN_EXISTING
                if k not in fs.files:
                    fs.last_error = ERROR_FILE_NOT_FOUND if fs.parent(path) in fs.dirs else ERROR_PATH_NOT_FOUND
                    return INVALID, 28
                data = bytearray(fs.files[k])
            elif disposition == 2:          # CREATE_ALWAYS (the Daily Changes file's temporary file, written whole)
                if fs.parent(path) not in fs.dirs:
                    fs.last_error = ERROR_PATH_NOT_FOUND
                    return INVALID, 28
                h = fs.next
                fs.next += 4
                fs.files[k] = b""
                fs.handles[h] = {"key": k, "data": bytearray(), "pos": 0, "append": False, "create": True}
                return h, 28
            elif disposition == 4:          # OPEN_ALWAYS (the appends)
                if fs.parent(path) not in fs.dirs:
                    fs.last_error = ERROR_PATH_NOT_FOUND
                    return INVALID, 28
                data = bytearray(fs.files.get(k, b""))
                fs.files[k] = bytes(data)
            else:
                raise EmuError(f"CreateFileA disposition {disposition}")
            h = fs.next
            fs.next += 4
            fs.handles[h] = {"key": k, "data": data, "pos": 0, "append": access == 4}
            return h, 28

        def read_file(e):
            h, buf, n, got = e.arg(0), e.arg(1), e.arg(2), e.arg(3)
            st = fs.handles[h]
            chunk = bytes(st["data"][st["pos"]:st["pos"] + n])
            st["pos"] += len(chunk)
            if chunk:
                e.write(buf, chunk)
            e.w32(got, len(chunk))
            return 1, 20

        def write_file(e):
            h, buf, n, got = e.arg(0), e.arg(1), e.arg(2), e.arg(3)
            st = fs.handles[h]
            assert st["append"] or st.get("create"), "the DLL writes only by appending (or a new file whole)"
            st["data"] += e.read(buf, n)
            e.w32(got, n)
            return 1, 20

        def close(e):
            st = fs.handles.pop(e.arg(0))
            if st["append"] or st.get("create"):
                fs.files[st["key"]] = bytes(st["data"])
            return 1, 4

        def attributes(e, path=None):
            k = fs.key(e.cstr(e.arg(0)) if path is None else path)
            if k in fs.files:
                return 0x80, 4
            if k in fs.dirs:
                return 0x10, 4
            fs.last_error = ERROR_FILE_NOT_FOUND
            return INVALID, 4

        def attributes_ex(e):                       # GetFileAttributesExA(path, GetFileExInfoStandard, data)
            k = fs.key(e.cstr(e.arg(0)))
            if k in fs.files:
                e.write(e.arg(2), struct.pack("<I8x8xQII", 0x80, fs.files.times[k], 0, len(fs.files[k])))
                return 1, 12
            if k in fs.dirs:
                e.write(e.arg(2), struct.pack("<I8x8x8xII", 0x10, 0, 0))
                return 1, 12
            fs.last_error = ERROR_FILE_NOT_FOUND
            return 0, 12

        def mkdir(e):
            path = e.cstr(e.arg(0))
            k = fs.key(path)
            if k in fs.dirs:
                fs.last_error = ERROR_ALREADY_EXISTS
                return 0, 8
            if fs.parent(path) not in fs.dirs:
                fs.last_error = ERROR_PATH_NOT_FOUND
                return 0, 8
            fs.dirs.add(k)
            return 1, 8

        def delete(e, name="DeleteFileA", path=None):
            path = e.cstr(e.arg(0)) if path is None else path
            fs.log.append((name, path))
            if fs.key(path) in fs.locked:
                fs.last_error = 32                  # ERROR_SHARING_VIOLATION
                return 0, 4
            if fs.files.pop(fs.key(path), None) is None:
                fs.last_error = ERROR_FILE_NOT_FOUND
                return 0, 4
            return 1, 4

        def move(e, name="MoveFileExA", src=None, dst=None):
            if src is None:
                src, dst = e.cstr(e.arg(0)), e.cstr(e.arg(1))
            flags = e.arg(2)
            fs.log.append((name, src, dst, flags))
            # MOVEFILE_REPLACE_EXISTING (1) and MOVEFILE_WRITE_THROUGH (8), alone or together (Start Over's set-aside
            # of the Last Names record passes 8 alone: it never replaces an earlier family's file); never
            # MOVEFILE_COPY_ALLOWED (2) or any other flag
            assert flags in (1, 8, 9), (
                "MOVEFILE_REPLACE_EXISTING and/or MOVEFILE_WRITE_THROUGH, and nothing else: got %#x" % flags)
            if not flags & 1 and (fs.key(dst) in fs.files or fs.key(dst) in fs.dirs):
                fs.last_error = 183                 # ERROR_ALREADY_EXISTS: a move without REPLACE_EXISTING
                return 0, 12
            data = fs.files.pop(fs.key(src), None)
            if data is None or fs.parent(dst) not in fs.dirs:
                fs.last_error = ERROR_FILE_NOT_FOUND
                return 0, 12
            fs.files[fs.key(dst)] = data
            return 1, 12

        def rmdir(e, name="RemoveDirectoryA", path=None):
            k = fs.key(e.cstr(e.arg(0)) if path is None else path)
            fs.log.append((name, k))
            if any(f.startswith(k + "\\") for f in fs.files) or any(d.startswith(k + "\\") for d in fs.dirs):
                return 0, 4
            fs.dirs.discard(k)
            return 1, 4

        def entry(e, out, name, is_dir):
            e.write(out, bytes(320))
            e.w32(out, 0x10 if is_dir else 0x80)
            e.write(out + 44, name.encode("latin-1") + b"\0")

        # the one native router's questions (runtime/native/common/save_layout.h): what is at an exact path
        exact = find_first_file_seams(
            lambda p: "file" if fs.key(p) in fs.files else "folder" if fs.key(p) in fs.dirs else None,
            lambda code: setattr(fs, "last_error", code))["FindFirstFileA"]

        def entry_w(e, out, name, is_dir):
            e.write(out, bytes(592))                       # WIN32_FIND_DATAW
            e.w32(out, 0x10 if is_dir else 0x80)
            e.write(out + 44, name.encode("utf-16-le") + b"\0\0")

        def long_form(path):
            """The wipe's wide "\\\\?\\" long-path form (DeleteTree) as the plain path the dict holds."""
            if path.startswith("\\\\?\\UNC\\"):
                return "\\" + path[7:]
            assert path.startswith("\\\\?\\"), f"the wipe walks by the long-path form: {path}"
            return path[4:]

        def find_first(e, wide=False):
            pattern, out = (long_form(e.wstr(e.arg(0))) if wide else e.cstr(e.arg(0))), e.arg(1)
            if "*" not in pattern:
                # the router's exact question: a path past MAX_PATH by its long form (runtime/native/common/long_path.h)
                return e._wide_to_ansi("FindFirstFileW") if wide else exact(e)
            assert pattern.endswith("\\*"), pattern
            folder = fs.key(pattern[:-2])
            if folder not in fs.dirs:
                fs.last_error = ERROR_PATH_NOT_FOUND
                return INVALID, 8
            names = [(".", True), ("..", True)]
            for d in sorted(fs.dirs):
                if d.startswith(folder + "\\") and "\\" not in d[len(folder) + 1:]:
                    names.append((d[len(folder) + 1:], True))
            for f in sorted(fs.files):
                if f.startswith(folder + "\\") and "\\" not in f[len(folder) + 1:]:
                    names.append((f[len(folder) + 1:], False))
            h = fs.next
            fs.next += 4
            fs.finds[h] = (wide, names[1:])
            (entry_w if wide else entry)(e, out, *names[0])
            return h, 8

        def find_next(e):
            h, out = e.arg(0), e.arg(1)
            wide, names = fs.finds[h]
            if not names:
                fs.last_error = ERROR_NO_MORE_FILES
                return 0, 8
            (entry_w if wide else entry)(e, out, *names.pop(0))
            return 1, 8

        def multi_byte_to_wide(e):
            """MultiByteToWideChar(CP_ACP, 0, text, n, out, room): the save folder's path (the stand-in's code page is
            Latin-1)."""
            code_page, text, n, out, room = e.arg(0), e.arg(2), s32(e.arg(3)), e.arg(4), e.arg(5)
            assert code_page == 0, "CP_ACP: the game's own paths"
            raw = e.read(text, n) if n >= 0 else e.cstr(text).encode("latin-1") + b"\0"
            wide = raw.decode("latin-1").encode("utf-16-le")
            if room == 0:
                return len(wide) // 2, 24
            if len(wide) // 2 > room:
                fs.last_error = 122                        # ERROR_INSUFFICIENT_BUFFER
                return 0, 24
            e.write(out, wide)
            return len(wide) // 2, 24

        def find_close(e):
            fs.finds.pop(e.arg(0), None)
            return 1, 4

        def local_time(e):
            e.write(e.arg(0), struct.pack("<8H", *fs.local))
            y, mo, _wd, d, h, mi, s, _ms = fs.local
            fs.stamps.add(f"[{y:04}-{mo:02}-{d:02} {h:02}:{mi:02}:{s:02}] ")
            return 0, 4

        def protect(e):
            e.w32(e.arg(3), 0x40)
            return 1, 16

        def file_size(e):
            return len(fs.handles[e.arg(0)]["data"]), 8

        # The process heap: each HeapAlloc gets its bytes and 32 guard bytes after them (guards_intact checks
        # every one: the DLL's record buffers and whole names are never written past their end).
        def heap_alloc(e):
            n = e.arg(2)
            p = e.alloc(n + 32)
            e.write(p + n, GUARD)
            fs.heap.append((p, n))
            return p, 12

        emu.imports.update({
            "CreateFileA": create, "ReadFile": read_file, "WriteFile": write_file, "CloseHandle": close,
            "GetFileAttributesA": attributes, "GetFileAttributesExA": attributes_ex, "CreateDirectoryA": mkdir,
            "DeleteFileA": delete, "MoveFileExA": move,
            "RemoveDirectoryA": rmdir, "SetFileAttributesA": lambda e: (1, 8), "FindFirstFileA": find_first,
            "FindNextFileA": find_next, "FindClose": find_close, "GetLastError": lambda e: (fs.last_error, 0),
            # the wipe (DeleteTree) walks by the wide long-path form, "\\?\C:\..."
            "FindFirstFileW": lambda e: find_first(e, wide=True), "FindNextFileW": find_next,
            "DeleteFileW": lambda e: delete(e, "DeleteFileW", long_form(e.wstr(e.arg(0)))),
            "RemoveDirectoryW": lambda e: rmdir(e, "RemoveDirectoryW", long_form(e.wstr(e.arg(0)))),
            "SetFileAttributesW": lambda e: (1, 8), "MultiByteToWideChar": multi_byte_to_wide,
            # Start Over's set-aside of the Last Names record reaches it by the same long-path form (SetAsideLastNames)
            "GetFileAttributesW": lambda e: attributes(e, long_form(e.wstr(e.arg(0)))),
            "MoveFileExW": lambda e: move(e, "MoveFileExW", long_form(e.wstr(e.arg(0))), long_form(e.wstr(e.arg(1)))),
            "GetLocalTime": local_time, "VirtualProtect": protect, "FlushInstructionCache": lambda e: (1, 12),
            "GetCurrentProcess": lambda e: (INVALID, 0), "GetFileSize": file_size,
            "GetProcessHeap": lambda e: (0x7A000000, 0), "HeapAlloc": heap_alloc, "HeapFree": lambda e: (1, 12),
        })
        self.emu = emu

    def guards_intact(self):
        """Every heap buffer the DLL made still has its guard bytes after it."""
        return all(self.emu.read(p + n, 32) == GUARD for p, n in self.heap)


class HistoryWorld:
    """One emulated process: the B200 core executable + the test DLL."""

    @classmethod
    def bare(cls, exe, dll, delta=0, native_scan=True):
        """Only the address space and the DLL (no game state, no proof of the executable): for an executable
        the resolver must refuse, and for the real byte-by-byte scan."""
        w = cls.__new__(cls)
        w.e = Emu(exe, dll, delta)
        w.delta = delta
        w.seam_fns = {}
        w.fs = FileSystem()
        w.fs.bind(w.e)
        if native_scan:
            w._native_scan()
        return w

    def __init__(self, exe, dll, delta=0, install=True):
        self.exe_path, self.dll_path = exe, dll
        self.e = Emu(exe, dll, delta)
        self.seam_fns = {}
        self.delta = delta
        self.model, self.sites, self.pin_locs, self.strings_table = proved(exe)
        self.pins = {p.name: self.pin_locs[i] for i, p in enumerate(S.PINS)}
        self._native_scan()
        self.fs = FileSystem()
        self.fs.bind(self.e)
        self.fs.mkdirs(SAVE_DIR)
        self.rolls = []
        self.spawned = []
        self.calls = []
        self.loads = []
        self.load_result = 1
        self.on_load = None
        self.saves = []                   # the slots theGameState's Save body was asked to write
        self.game_seconds = None          # CGameTime::Seconds (game_day: the Daily changes record's game day)
        self.code_before = self._code()
        self.strings = {}
        self._game_state()
        self._villagers()
        self._seams()
        self.writes = []
        if install:
            self.install()

    def seam(self, addr, fn):
        """A Python seam at a live address; a second seam at the same address replaces the first (one hook
        per address, so a function is never returned from twice)."""
        if addr not in self.seam_fns:
            self.e.seam_live(addr, lambda emu, addr=addr: self.seam_fns[addr](emu))
        self.seam_fns[addr] = fn

    # ------------------------------------------------------------------ addresses
    def s(self, name):
        return self.sites[name] + self.delta

    def p(self, pin):
        return self.pins[pin] + self.delta

    def call_target(self, at):
        assert self.e.read(at, 1) == b"\xE8", hex(at)
        return (at + 5 + self.e.r32(at + 1)) & 0xFFFFFFFF

    def target(self, pin, off):
        return self.call_target(self.p(pin) + off)

    def _native_scan(self):
        e = self.e
        addr = e.call(e.dll_export("B200History_TestScanAddress"))

        def scan(emu):
            base, size, pat, mask, length, hits = (emu.arg(i) for i in range(6))
            data = emu.read(base, size)
            p, m = emu.read(pat, length), emu.read(mask, length)
            rx = re.compile(b"".join(b"." if w else re.escape(bytes([b])) for b, w in zip(p, m)), re.DOTALL)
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
        self.seam(addr, scan)

    def _code(self):
        out = []
        for s in self.e.exe.sections:
            if s.Characteristics & 0x20000000:
                base = self.e.base + s.VirtualAddress
                out.append((base, self.e.read(base, min(s.Misc_VirtualSize, s.SizeOfRawData))))
        return out

    def changed_code(self):
        changed = set()
        for base, was in self.code_before:
            now = self.e.read(base, len(was))
            if now != was:
                changed.update(base + i for i in range(len(was)) if now[i] != was[i])
        return changed

    # ------------------------------------------------------------------ the plan
    def test_plan(self, enabled=True):
        out = self.e.alloc(0x400)
        status = s32(self.e.call(self.e.dll_export("B200History_TestPlan"), (1 if enabled else 0, out)))
        count = self.e.r32(out + 4)
        writes = []
        for i in range(count):
            va, ln, data, b0, b1 = (self.e.r32(out + 8 + i * 20 + 4 * k) for k in range(5))
            writes.append((va, (struct.pack("<I", b0) + bytes([b1 & 0xFF]))[:ln], bool(data)))
        return status, writes

    def install(self):
        status, writes = self.test_plan(True)
        assert status == 1, f"the plan was refused (status {status})"
        for va, raw, _data in writes:
            self.e.write(va, raw)
        self.writes = writes
        return writes

    # ------------------------------------------------------------------ the game's state
    def _game_state(self):
        e = self.e
        self.state = e.alloc(0x26400)
        e.w32(self.s("GAME_STATE_INSTANCE"), self.state)
        for k in range(3):
            e.w32(self.state + S.GAME_STATE_RESERVED_BABY + 4 * k, INVALID)
        e.w32(self.state + 0x25B18, SPEED)
        self.set_slot(1)
        self.set_player("Ana Player")
        vtable = e.alloc(0x40)
        stub = e.fake_code(b"\xC2\x04\x00")
        e.w32(vtable + S.LDW_PATH_VSLOT, stub)
        e.w32(self.state, vtable)
        self.path_buffer = e.alloc(0x200)

        def make_path(emu):
            emu.write(self.path_buffer, f"{SAVE_DIR}\\Virtual Families 2{emu.arg(0)}.ldw".encode("ascii") + b"\0")
            return self.path_buffer, 4
        self.seam(stub, make_path)

    def set_slot(self, slot):
        self.e.w32(self.state + S.GAME_STATE_SLOT, slot)

    def set_player(self, name):
        raw = name if isinstance(name, bytes) else name.encode("ascii")
        self.e.write(self.state + S.GAME_STATE_NICKNAME, raw[:19].ljust(20, b"\0"))

    def tree(self):
        return self.s("FAMILY_TREE")

    def manager(self):
        return self.s("VILLAGER_MANAGER")

    def villager(self, slot):
        return self.manager() + S.VILLAGER_ARRAY_OFFSET + slot * STRIDE

    def _villagers(self):
        for slot in range(30):
            v = self.villager(slot)
            self.e.w32(v + S.VILLAGER_SLOT, slot)
            self.e.write(v + S.VILLAGER_ACTIVE, b"\0")

    def set_villager(self, slot, name, gender, active=1, age=600, head=3, body=4, health=100):
        """name: str (ASCII), or the bytes the save holds (a short form in the stored form)."""
        e = self.e
        v = self.villager(slot)
        raw = name if isinstance(name, bytes) else name.encode("ascii")
        e.write(v + S.VILLAGER_NAME, raw[:24].ljust(25, b"\0"))
        e.w32(v + S.VILLAGER_GENDER, gender)
        e.w32(v + S.VILLAGER_HEAD, head)
        e.w32(v + S.VILLAGER_BODY, body)
        e.w32(v + S.VILLAGER_AGE, age)
        e.w32(v + S.VILLAGER_HEALTH, health)
        e.w32(v + S.VILLAGER_CAUSE, INVALID)
        e.write(v + S.VILLAGER_ACTIVE, bytes([active]))
        e.write(v + S.VILLAGER_LEFT_HOME, b"\0")
        e.w32(v + 0x6AF4, 0)                  # the time accumulator of the upkeep
        e.w32(v + 0x6AF8, NOW)                # the last upkeep time
        e.w32(v + 0x6AFC, NOW - 1000)         # the time Impregnate copies into the pregnancy field (+6B18h)
        e.w32(v + 0x6B40, 0)
        e.w32(v + 0x1BB4C, INVALID)           # the villager it carries: none
        e.w32(v + 0x6B8C, INVALID)            # the career: none (CVillagerSkills::CareerType answers 0)

    def active(self, slot):
        return self.e.read(self.villager(slot) + S.VILLAGER_ACTIVE, 1)[0]

    def set_active(self, slot, on):
        self.e.write(self.villager(slot) + S.VILLAGER_ACTIVE, bytes([1 if on else 0]))

    def generations(self):
        return s32(self.e.r32(self.tree() + 4))

    def record(self, gen=None):
        gen = self.generations() if gen is None else gen
        return self.tree() + gen * S.FAMILY_RECORD_SIZE - S.FAMILY_RECORD_BASE

    def peep(self, which, gen=None):
        rec = self.record(gen)
        return rec + (S.RECORD_PARENT1 if which == 0 else S.RECORD_PARENT2 if which == 1
                      else S.RECORD_CHILDREN + (which - 2) * S.PEEP_RECORD_SIZE)

    def write_peep(self, which, name, gender, slot, gen=None):
        e = self.e
        p = self.peep(which, gen)
        e.write(p, name.encode("ascii")[:24].ljust(25, b"\0"))
        e.write(p + S.PEEP_VALID, b"\x01")
        e.w32(p + S.PEEP_GENDER, gender)
        e.w32(p + S.PEEP_SLOT, slot)
        e.w32(p + S.PEEP_HEAD, 3)
        e.w32(p + S.PEEP_BODY, 4)

    # ------------------------------------------------------------------ the files
    def history_path(self, k=1, slot=1):
        return f"{ROOT}{slot}\\Logs\\Family History\\Family History {k}.txt"

    def history(self, k=1, slot=1):
        text = self.fs.text(self.history_path(k, slot))
        assert text is not None, "no Family History file"
        return text

    def lines(self, k=1, slot=1):
        """The history's lines (header first), without the line ends."""
        return self.history(k, slot).split("\r\n")[:-1]

    def records(self, slot=1, files=None):
        """Every record of every file, in order: (heading without the stamp, [its lines]). Checks the layout: a
        heading "[stamp] Kind n", "  Label: value" lines, then one blank line."""
        out = []
        k = 1
        while self.fs.exists(self.history_path(k, slot)) and (files is None or k <= files):
            lines = self.lines(k, slot)
            assert lines[0].startswith("Family: ") and lines[0].endswith(f" (Save {slot})"), lines[0]
            i = 1
            while i < len(lines):
                head = lines[i]
                assert any(head.startswith(s) for s in self.fs.stamps) \
                    or head.startswith("[backfilled, no date] "), head
                body = []
                i += 1
                while i < len(lines) and lines[i] != "":
                    assert lines[i].startswith("  "), lines[i]
                    body.append(lines[i])
                    i += 1
                assert i < len(lines) and lines[i] == "", "a record ends with a blank line"
                i += 1
                out.append((head.split("] ", 1)[1], body))
            k += 1
        return out

    def headings(self, slot=1):
        return [h for h, _ in self.records(slot)]

    def last(self, slot=1):
        return self.records(slot)[-1]

    # ------------------------------------------------------------------ seams
    def word(self, sid):
        if sid not in self.strings:
            texts = [t for (i, _n), t in self.strings_table.items() if i == sid]
            assert len(texts) == 1, f"string {sid:#x}"
            p = self.e.alloc(len(texts[0]) + 1)
            self.e.write(p, texts[0].encode("latin-1") + b"\0")
            self.strings[sid] = p
        return self.strings[sid]

    def text_at(self, ptr):
        return self.e.cstr(ptr)

    def _seams(self):
        e = self.e
        self.seam(self.s("SM_GET"), lambda emu: (0x5A5A0000, 0))
        self.seam(self.s("SM_GET_STRING"), lambda emu: (self.word(emu.arg(0)), 4))
        self.observer = self.target("ft_update_parents", 0xDC)          # B200's UpdatePeepRecord observer
        assert self.observer == self.target("ft_add_offspring", 0x7B)
        self.seam(self.observer, lambda emu: (self.calls.append(("observer", emu.arg(0))), 4)[1:] and (0, 4))
        # the clock and the random numbers
        self.clock = self.target("vm_timeflow", 0x50)
        self.seam(self.clock, lambda emu: (NOW, 0))
        self.get_random = self.target("ie_fire", 0x1)

        def get_random(emu):
            assert self.rolls, "an unscripted GetRandom"
            return self.rolls.pop(0), 0
        self.seam(self.get_random, get_random)
        # the achievement counters and CMoney::Add
        self.achievement = self.target("ds_marry", 0x17)
        self.seam(self.achievement, lambda emu: (self.calls.append(("achievement", emu.arg(0))), 8)[1:] and (0, 8))
        self.money_add = self.target("ds_marry", 0x31)
        self.seam(self.money_add, lambda emu: (self.calls.append(("money",)), 8)[1:] and (0, 8))
        # GameState::Load body, Init body
        self.seam(self.s("GS_LOAD"), self._load_body)
        self.seam(self.s("GS_INIT"), lambda emu: (self.calls.append(("Init", emu.ecx)), 0)[1:] and (0, 0))
        self.seam(self.s("GS_SAVE"), lambda emu: (self.saves.append(emu.arg(0)), 0)[1:] and (1, 4))

    def _load_body(self, emu):
        slot = emu.arg(0)
        self.loads.append(slot)
        if self.on_load:
            self.on_load(slot)
        return self.load_result, 4

    def run_range(self, start, until, regs=None, stack=()):
        """Run the game's own instructions from `start` up to `until` (the instruction after the call the DLL
        retargets), with the given registers and stack dwords."""
        e = self.e
        esp = e.sp_top - 0x400
        for i, v in enumerate(stack):
            e.w32(esp + 4 * i, v)
        e.setreg(UC_X86_REG_ESP, esp)
        frame = e.alloc(0x2000) + 0x1000
        e.setreg(UC_X86_REG_EBP, frame)
        for reg, v in (regs or {}).items():
            e.setreg(reg, v)
        try:
            e.uc.emu_start(start, until)
        except Exception as ex:  # noqa: BLE001
            raise EmuError(f"stopped at {e.reg(UC_X86_REG_EIP):#x}: {ex}") from ex
        assert e.reg(UC_X86_REG_EIP) == until, f"ended at {e.reg(UC_X86_REG_EIP):#x}, not {until:#x}"
        return frame

    # ------------------------------------------------------------------ the family, as the game makes it
    def adoption_scene(self, mode):
        scene = self.e.alloc(0x100)
        self.e.w32(scene + 0x1C, mode)
        return scene

    def new_family(self, founder):
        """CAdoptionScene::HandleMessage's Accept, new family: StartFamilyTree(founder) through its own call."""
        scene = self.adoption_scene(0)
        p = self.p("ad_handle_message")
        self.run_range(p + 0x13A, p + 0x14B, {UC_X86_REG_EDI: scene, UC_X86_REG_EBX: self.villager(founder)})

    def next_generation(self, heir, source=-1):
        """The same Accept in Next Generation mode (mode 1): B200's wrapper, then StartNextGeneration."""
        scene = self.adoption_scene(1)
        self.e.w32(scene + 0x54, 0)
        self.e.w32(scene + 0x38, source & 0xFFFFFFFF)
        p = self.p("ad_handle_message")
        self.run_range(p + 0x13A, p + 0x171, {UC_X86_REG_EDI: scene, UC_X86_REG_EBX: self.villager(heir)})

    def marry(self, a, b, dowry=500):
        """CDatingScene's accepted marriage: its own UpdateParents(a, b) call."""
        fake = self.e.alloc(0x40)
        self.e.w32(fake + 8, dowry)
        p = self.p("ds_marry")
        self.run_range(p, p + 0x42, {UC_X86_REG_ESI: self.villager(a), UC_X86_REG_EDI: self.villager(b),
                                     UC_X86_REG_EBX: fake})

    def divorce(self):
        """The patcher's Divorce Spouse, the generated block from its first instruction."""
        p = self.p("dv_divorce")
        start = p - 0x5E
        assert self.e.read(start, 6) == bytes.fromhex("8b9f04010000"), "the generated block's start moved"
        self.resets = []
        self.seam(self.call_target(p + 9), lambda emu: (self.resets.append(emu.ecx), 0)[1:] and (0, 0))
        self.run_range(start, p + 0x2E, {UC_X86_REG_EDI: self.record()})

    def report_death_timeflow(self):
        """CVillagerManager::AllVillagersTimeflowUpkeep(false), whole."""
        self.e.call(self.p("vm_timeflow"), (0,), ecx=self.manager())

    def kill(self, slot, cause):
        v = self.villager(slot)
        self.e.w32(v + S.VILLAGER_HEALTH, 0)
        self.e.w32(v + S.VILLAGER_CAUSE, cause & 0xFFFFFFFF)
        self.e.w32(v + 0x6AF8, NOW - 200_000)        # dead long enough for the upkeep to report it

    def death_behavior(self, slot):
        """CVillagerPlans::StartNewBehavior's death behaviour tail: the life event, ReportDeath, deactivate."""
        e = self.e
        p = self.p("vp_death")
        self.seam(self.call_target(p + 0x17), lambda emu: (self.calls.append(("life event",)), 12)[1:] and (0, 12))
        plans = e.alloc(0x100)
        self.run_range(p, p + 0x60, {UC_X86_REG_EBX: self.villager(slot), UC_X86_REG_EDI: plans,
                                     UC_X86_REG_ECX: 0x100, UC_X86_REG_ESI: 0x200})

    # ---- conception and birth
    def seam_impregnate(self, mother, father):
        e = self.e
        imp = self.p("v_impregnate")
        self.seam(self.call_target(imp + 0x24), lambda emu: (self.villager(mother), 0))   # GetMatriarch
        self.seam(self.call_target(imp + 0x31), lambda emu: (self.villager(father), 0))   # GetPatriarch
        raw = e.read(imp, 0x2D7)

        def call_at(off):
            assert raw[off] == 0xE8, hex(off)
            return self.call_target(imp + off)

        def spawn(pop):
            def fn(emu):
                reserved = {s32(e.r32(self.state + S.GAME_STATE_RESERVED_BABY + 4 * k)) for k in range(3)}
                for slot in range(30):
                    if not self.active(slot) and slot not in reserved and slot not in self.spawned:
                        # the copy (its one argument the first baby) is of the first one's sex, as InitTwin makes it
                        sex = e.r32(emu.arg(0) + S.VILLAGER_GENDER) if pop == 4 else slot % 2
                        self.set_villager(slot, f"Baby {slot}", sex, active=0, age=0)
                        self.spawned.append(slot)
                        return slot, pop
                return INVALID, pop
            return fn
        self.seam(call_at(0x14D), spawn(48))
        self.seam(call_at(0x219), spawn(4))
        self.seam(call_at(0x101), lambda emu: (INVALID, 0))
        assert call_at(0x1A9) == self.achievement and call_at(0x1B7) == self.achievement
        assert call_at(0xA3) == self.get_random

    def impregnate(self, mother, father, rolls):
        """B200's real CVillager::Impregnate, entered at its first instruction (the DLL's jmp)."""
        e = self.e
        self.seam_impregnate(mother, father)
        self.rolls = list(rolls)
        self.spawned = []
        name = e.alloc(32)
        e.write(name, b"Joey\0")
        fv = self.villager(father)
        r = e.call(self.s("V_IMPREGNATE"), (1, name, e.r32(fv + S.VILLAGER_HEAD), e.r32(fv + S.VILLAGER_BODY), 0),
                   ecx=self.villager(mother)) & 0xFF
        return r

    def deliver(self, mother):
        """theRealtimeManager::UpdateAll's call of the physiology pass; the pass runs its own delivery block
        for the mother (the first, second and third baby, then the pregnancy cleared)."""
        e = self.e
        phys, birth, birth_end = self.s("VM_PHYSIOLOGY"), self.s("VM_BIRTH"), self.s("VM_BIRTH_END")
        start, resume = birth - 0xC, birth_end + 0x1B
        assert e.read(start, 12) == bytes.fromhex("8b8d7cffffff8bb574ffffff")
        assert e.read(birth_end + 0x14, 7) == bytes.fromhex("c7432800000000")
        self.seam(self.call_target(birth + 0x6D), lambda emu: (NOW, 0))                  # GetSecondsFromGameStart
        self.seam(self.call_target(birth_end + 0xF), lambda emu: (0, 4))                 # SetCarrying
        assert self.call_target(birth + 0x2F) == self.get_random
        self.rolls = [0] * 6
        state = self.villager(mother) + 0x6AF4
        saved = {}

        def enter(uc, address, size, user):
            if address != phys:
                return
            saved.update({r: e.reg(r) for r in (UC_X86_REG_ESP, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ESI,
                                                 UC_X86_REG_EDI)})
            frame = e.alloc(0x400) + 0x200
            e.w32(frame - 0x84, self.state)
            e.w32(frame - 0x8C, self.manager())
            e.w32(frame - 0x88, state)
            e.w32(frame - 0x94, state - 0xA0)
            e.setreg(UC_X86_REG_EBP, frame)
            e.setreg(UC_X86_REG_ESP, saved[UC_X86_REG_ESP] - 0x100)
            e.setreg(UC_X86_REG_EBX, state)
            e.setreg(UC_X86_REG_EAX, 1)
            e.setreg(UC_X86_REG_EIP, start)

        def leave(uc, address, size, user):
            if address != resume:
                return
            for r, v in saved.items():
                e.setreg(r, v)
            ret = e.r32(saved[UC_X86_REG_ESP])
            e.setreg(UC_X86_REG_ESP, saved[UC_X86_REG_ESP] + 4)
            e.setreg(UC_X86_REG_EIP, ret)
        h1 = e.uc.hook_add(UC_HOOK_CODE, enter, begin=phys, end=phys)
        h2 = e.uc.hook_add(UC_HOOK_CODE, leave, begin=resume, end=resume)
        rt = e.alloc(0x40)
        p = self.p("rm_update_all")
        try:
            self.run_range(p + 0x10, p + 0x1A, {UC_X86_REG_EDI: rt})
        finally:
            e.uc.hook_del(h1)
            e.uc.hook_del(h2)

    # ---- children who join, leaving home
    def little_visitor(self, which=1):
        e = self.e
        p = self.p("ev_little_visitor1" if which == 1 else "ev_little_visitor2")
        self._seam_spawn_child(self.call_target(p + 0x14))
        event = e.alloc(0x20)
        e.call(p, (0,), ecx=event)

    def _seam_spawn_child(self, spawn_fn):
        def spawn(emu):
            gender = emu.arg(1)
            for slot in range(30):
                if not self.active(slot):
                    self.set_villager(slot, "Visitor" if gender != INVALID else "Adoptee", 0 if gender == 0 else 1,
                                      age=emu.arg(2))
                    self.joined = slot
                    return slot, 12
            return INVALID, 12
        self.seam(spawn_fn, spawn)

    def adoption_services(self):
        p = self.p("st_adoption")
        self._seam_spawn_child(self.call_target(p + 0xB))
        self.run_range(p, p + 0x26)

    def talent_scout(self, slot):
        e = self.e
        p = self.p("ev_talent_scout")
        self.seam(self.call_target(p + 0x12), lambda emu: (0, 8))
        event = e.alloc(0x20)
        e.w32(event + 4, self.villager(slot))
        e.w32(event + 0xC, 100)
        e.call(p, (0,), ecx=event)

    def boarding_school(self, slot):
        """The store's Boarding School: HandleUpgrade's block from the villager in focus, through the store's
        own jump table to the Boarding School case."""
        e = self.e
        p = self.p("st_boarding")
        table = e.r32(p + 0x34)
        cases = [e.r32(table + 4 * k) for k in range(6)]
        assert cases.count(p + 0x38) == 1, "no Boarding School case"
        item = 0x10B + cases.index(p + 0x38)
        store = e.alloc(0x200)
        e.w32(store + 0x160, item)
        e.w32(self.state + 0x25CC4, slot)
        self.run_range(p, p + 0x3F, {UC_X86_REG_EDI: self.state, UC_X86_REG_EBX: store})

    def college(self, slot):
        """AllVillagersTimeflowUpkeep: a child one unit short of 17Ch ages one unit and leaves for college."""
        e = self.e
        p = self.p("vm_timeflow")
        for off, pop in ((0x1ED, 8), (0x205, 12), (0x20C, 0)):
            self.seam(self.call_target(p + off), lambda emu, pop=pop: (0, pop))
        v = self.villager(slot)
        e.w32(v + S.VILLAGER_AGE, 0x17B)
        e.w32(v + 0x6AF8, NOW - 60 * SPEED)
        e.w32(v + 0x6AF4, 0)
        self.report_death_timeflow()

    # ---- Random Events
    def nested(self, fn):
        """Run more game code from inside a seam (what the game does while a dialog is open): below the
        current stack, with every register put back afterwards."""
        e = self.e
        regs = {r: e.reg(r) for r in (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
                                      UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
                                      UC_X86_REG_EIP)}
        top = e.sp_top
        e.sp_top = (regs[UC_X86_REG_ESP] - 0x1000) & ~0xF
        try:
            fn()
        finally:
            e.sp_top = top
            for r, v in regs.items():
                e.setreg(r, v)

    def random_event(self, title_id, email=False, other=None, choice=None, then=None):
        """A Random Event through the game's own public entry: CIslandEvents::FireEmailEvent(scene) for an
        e-mail, FireEvent(scene, false) (the hourly check) for a pop-up; each runs the private FireEvent whole:
        the candidates (CanFire, and IsEmailEvent equal to the e-mail argument), the pick, the dialog, DoModal,
        mEventHasFired. `other` is a second event of the other kind that can fire too and must not be picked.
        `choice` (0 A, 1 B) makes it an event with choices and is the button pressed; `then` is what the event
        does to the family while its dialog is open (ImpactGame runs from the dialog's OK)."""
        e = self.e
        p = self.p("ie_fire")
        entry = p - 0x93
        assert e.read(entry, 5) == bytes.fromhex("558bec6aff")
        email_entry, popup_entry = entry - 0x40, entry + 0x110
        assert e.read(email_entry, 10) == bytes.fromhex("558bec6a006a01ff7508")       # push 0; push 1 (e-mail)
        assert e.read(popup_entry, 11) == bytes.fromhex("558becff750c6a00ff7508")     # push b; push 0 (not e-mail)
        assert self.call_target(email_entry + 0xA) == entry and self.call_target(popup_entry + 0xB) == entry
        event_list = e.r32(p + 0x19)
        has_fired = e.r32(p + 0x47)
        for k in range(1, 0x61):
            e.w32(event_list + 4 * k, 0)
        vtable = e.alloc(0x40)
        e.w32(vtable + 4, e.fake_code(b"\xB0\x01\xC3"))                                  # CanFire: yes
        e.w32(vtable + 0x14, e.fake_code(b"\xB0\x01\xC3" if email else b"\x32\xC0\xC3"))   # IsEmailEvent
        e.w32(vtable + 8, e.fake_code(b"\xB8" + struct.pack("<I", title_id) + b"\xC3"))     # GetTitle
        e.w32(vtable + 0x10, e.fake_code(b"\xB0\x01\xC3" if choice is not None else b"\x32\xC0\xC3"))  # choices
        event = e.alloc(0x20)
        e.w32(event, vtable)
        e.w32(event_list + 4 * 7, event)
        e.write(has_fired + 7, b"\0")
        if other is not None:                          # an event of the other kind, also able to fire
            vt2 = e.alloc(0x40)
            e.w32(vt2 + 4, e.fake_code(b"\xB0\x01\xC3"))
            e.w32(vt2 + 0x14, e.fake_code(b"\x32\xC0\xC3" if email else b"\xB0\x01\xC3"))
            e.w32(vt2 + 8, e.fake_code(b"\xB8" + struct.pack("<I", other) + b"\xC3"))
            ev2 = e.alloc(0x20)
            e.w32(ev2, vt2)
            e.w32(event_list + 4 * 9, ev2)
        self.dialogs = []

        def ctor(emu):
            dialog, ev = emu.ecx, emu.arg(0)
            emu.w32(dialog + S.DIALOG_EVENT, ev)
            emu.w32(dialog + S.DIALOG_TITLE, self.word(title_id))
            emu.write(dialog + 0x4C, b"\x01")
            return dialog, 4
        self.seam(self.s("IE_DIALOG_CTOR"), ctor)
        def do_modal(emu):
            dialog = emu.ecx
            self.dialogs.append((dialog, e.r32(dialog + S.DIALOG_EVENT)))
            if choice is not None:
                e.w32(dialog + S.DIALOG_CHOICE, choice)
            if then is not None:
                self.nested(then)
            return 1, 8
        self.seam(self.s("DLG_DO_MODAL"), do_modal)
        self.seam(self.call_target(p + 0x58), lambda emu: (0, 0))                      # the dialog's destructor
        self.rolls = [0]
        scene = e.alloc(0x40)
        if email:
            r = e.call(email_entry, (scene,), ecx=0) & 0xFF
        else:
            r = e.call(popup_entry, (scene, 0), ecx=0) & 0xFF
        assert r == 1 and len(self.dialogs) == 1 and self.dialogs[0][1] == event
        assert e.read(has_fired + 7, 1) == b"\x01", "mEventHasFired"
        return event

    # ---- the rest
    def rename(self, slot, name, site="message"):
        """theVillagerScene's Details box: its own ChangeName(villager, text) call, then (as the game does
        right after) the text copied into the villager's name."""
        p = self.p("vs_rename_message" if site == "message" else "vs_rename_selection")
        reg = UC_X86_REG_EDI if site == "message" else UC_X86_REG_ESI
        e = self.e
        frame = e.alloc(0x2000) + 0x1000
        raw = name if isinstance(name, bytes) else name.encode("ascii")
        e.write(frame - 0x18, raw + b"\0")
        e.setreg(UC_X86_REG_ESP, e.sp_top - 0x400)
        e.setreg(UC_X86_REG_EBP, frame)
        e.setreg(reg, self.villager(slot))
        e.uc.emu_start(p, p + 0x15)
        assert e.reg(UC_X86_REG_EIP) == p + 0x15
        e.write(self.villager(slot) + S.VILLAGER_NAME, raw[:24].ljust(25, b"\0"))

    def evict(self):
        p = self.p("od_evict")
        self.run_range(p, p + 0xD, {UC_X86_REG_ECX: self.e.alloc(0x100)})

    def start_over(self):
        e = self.e
        p = self.p("mn_start_over")
        menu = e.alloc(0x100)
        e.w32(menu + 0xC, self.state)
        self.run_range(p, p + 0x68, {UC_X86_REG_EDI: menu})
        # Init's body is a seam; of what it resets, the family needs CFamilyTree::Reset (Init calls it), run
        # for real here, as EvictFamily calls it.
        e.call(self.target("ft_evict", 3), (), ecx=self.tree())

    def load(self, slot):
        """theGameState's Load, through the vtable slot the game calls."""
        vt = self.s("GS_VTABLE")
        return self.e.call(self.e.r32(vt + S.GS_LOAD_VSLOT), (slot,), ecx=self.state) & 0xFF

    def load_session_ends(self):
        """The game quit and loaded again: the same family, a new session (nothing the DLL kept in memory)."""
        on_load, self.on_load = self.on_load, None
        try:
            assert self.load(1) == 1
        finally:
            self.on_load = on_load

    # ---- the Daily changes record: the game's clock, the physiology pass, a save
    def game_day(self, seconds):
        """CGameTime::Seconds answers `seconds` from now on: the function CVillager::SetLeftHome calls (the DLL
        finds it there), a seam only in the scenarios that ask for it."""
        if self.game_seconds is None:
            at = self.p("v_set_left_home")
            assert self.e.read(at + 3, 1) == b"\xB9" and self.e.read(at + 0xF, 1) == b"\xE8"
            self.seam(self.call_target(at + 0xF), lambda emu: (self.game_seconds & 0xFFFFFFFF, 0))
        self.game_seconds = seconds

    def pass_(self):
        """theRealtimeManager::UpdateAll's call of the physiology pass (through the DLL's hook); the pass itself is a
        seam (nothing happens in it), so what the hook does after it is all that runs."""
        if not getattr(self, "_pass_seamed", False):
            self.seam(self.s("VM_PHYSIOLOGY"), lambda emu: (0, 0))
            self._pass_seamed = True
        p = self.p("rm_update_all")
        self.run_range(p + 0x10, p + 0x1A, {UC_X86_REG_EDI: self.e.alloc(0x40)})

    def save(self, slot=1):
        """theGameState's Save, through the vtable slot the game calls (the autosave, the quit)."""
        vt = self.s("GS_VTABLE")
        return self.e.call(self.e.r32(vt + S.GS_SAVE_VSLOT), (slot,), ecx=self.state) & 0xFF

    def set_clock(self, hour, minute=0, second=0, day=25):
        self.fs.local = (2026, 10, 0, day, hour, minute, second, 0)

    def set_health(self, slot, health):
        self.e.w32(self.villager(slot) + S.VILLAGER_HEALTH, health)

    def set_sick(self, slot, symptom=0, on=True, infection=None):
        """A symptom (CVillagerState +5Ch + n) or an infection (+80h mild, +81h serious); the state is the villager's
        +6AF4h (its health +0Ch)."""
        state = self.villager(slot) + S.VILLAGER_HEALTH - 0x0C
        at = state + (0x80 + infection if infection is not None else 0x5C + symptom)
        self.e.write(at, bytes([1 if on else 0]))

    def status(self):
        st = self.e.dll_export("B200History_Status")
        names = ("magic", "version", "requested", "resolved", "installed", "writeMask", "records", "lastLoad",
                 "wipes")
        return {n: self.e.r32(st + 4 * i) for i, n in enumerate(names)}

    def household(self, *people):
        """Villagers in slots 0.. : (name, gender[, age])."""
        for slot, person in enumerate(people):
            self.set_villager(slot, person[0], person[1], age=person[2] if len(person) > 2 else 600)


# ====================================================================== scenarios
MALE, FEMALE = 0, 1
SEX = {MALE: "Male", FEMALE: "Female"}


def member(label, name, sex, age=None, age_label="Age", head=3, body=4, indent="  "):
    """A family member inside a record, as vf1logs.dll writes one."""
    out = [f"{indent}{label}: {name}"]
    if age is not None:
        out.append(f"{indent}  {age_label}: {age}")
    return out + [f"{indent}  Sex: {SEX[sex]}", f"{indent}  Head: {head}", f"{indent}  Body: {body}"]


def self_lines(name, age, sex, age_label="Age", head=3, body=4):
    """A family member at the top of a record."""
    return [f"  Name: {name}", f"  {age_label}: {age}", f"  Sex: {SEX[sex]}", f"  Head: {head}", f"  Body: {body}"]


def founded(w: HistoryWorld):
    """Ana (founder) adopted, then married to Ben, in Save 1."""
    w.household(("Ana", FEMALE, 500), ("Ben", MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    w.set_active(1, 1)
    w.marry(0, 1)


ANA_BEN = member("Family member", "Ana", FEMALE, 25) + member("Married", "Ben", MALE, 26)


def scenario_new_family_and_marriage(w: HistoryWorld):
    founded(w)
    assert w.lines()[0] == "Family: Ana Player (Save 1)"
    assert w.records() == [
        ("Generation 1", self_lines("Ana", 25, FEMALE) + ["  How: Founder (adopted and started the family)",
                                                         "  Generation: 1"]),
        ("Marriage 1", ANA_BEN + ["  Current spouse of Ana: Ben", "  Generation: 1"]),
    ]
    assert w.generations() == 1 and w.e.read(w.peep(1), 3) == b"Ben", "UpdateParents recorded the spouse"
    assert not w.fs.exists(f"{ROOT}1\\Data"), "no data file"


def birth_lines(child, sex, mother="Ana", father="Ben", born_as="Single birth", father_known=True):
    out = [f"  Child: {child}", f"    Sex: {SEX[sex]}", "    Head: 3", "    Body: 4",
           f"  Mother: {mother}", "    Head: 3", "    Body: 4"]
    out += [f"  Father: {father}", "    Head: 3", "    Body: 4"] if father_known else ["  Father: (unknown)"]
    return out + [f"  Born as: {born_as}", "  Generation: 1"]


def conception_lines(babies, mother=("Ana", 25), father=("Ben", 26)):
    return (member("Mother", mother[0], FEMALE, mother[1], "Age at conception")
            + member("Father", father[0], MALE, father[1], "Age at conception")
            + [f"  Babies Nursing: {babies}", "  Generation: 1"])


def scenario_conception_and_birth_single(w: HistoryWorld):
    founded(w)
    assert w.impregnate(0, 1, (99,)) == 1
    baby = w.spawned[0]
    assert w.e.r32(w.villager(0) + S.VILLAGER_CARRIED) == 1
    w.deliver(0)
    assert w.active(baby) == 1 and w.e.r32(w.villager(0) + S.VILLAGER_PREGNANT) == 0
    rec = w.records()
    assert rec[-2] == ("Conception 1", conception_lines(1))
    assert rec[-1] == ("Birth 1", birth_lines(f"Baby {baby}", baby % 2))


def scenario_the_father_after_a_load(w: HistoryWorld):
    """A birth after the game was quit and loaded: the father is the record's other parent whose head and body
    Impregnate kept on the mother; another man with other looks is not."""
    founded(w)
    w.e.w32(w.villager(1) + S.VILLAGER_HEAD, 7)
    w.e.w32(w.peep(1) + S.PEEP_HEAD, 7)
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    assert w.e.r32(w.villager(0) + S.VILLAGER_FATHER_HEAD) == 7, "Impregnate kept the father's head"
    w.load_session_ends()
    w.deliver(0)
    expected = birth_lines(f"Baby {baby}", baby % 2)
    expected[expected.index("  Father: Ben") + 1] = "    Head: 7"
    assert w.last() == ("Birth 1", expected)
    w.impregnate(0, 1, (99,))
    baby2 = w.spawned[0]
    w.load_session_ends()
    w.e.w32(w.villager(0) + S.VILLAGER_FATHER_HEAD, 9)        # looks the record's spouse does not have
    w.deliver(0)
    assert w.last() == ("Birth 2", birth_lines(f"Baby {baby2}", baby2 % 2, father_known=False))


def scenario_twins(w: HistoryWorld):
    founded(w)
    assert w.impregnate(0, 1, (0, 99)) == 1
    assert w.e.r32(w.villager(0) + S.VILLAGER_CARRIED) == 2 and len(w.spawned) == 2
    w.deliver(0)
    rec = w.records()
    assert rec[-3] == ("Conception 1", conception_lines(2))
    assert [h for h, _ in rec[-2:]] == ["Birth 1", "Birth 2"]
    assert all("  Born as: Twin" in lines for _, lines in rec[-2:])


def scenario_triplets(w: HistoryWorld):
    founded(w)
    assert w.impregnate(0, 1, (0, 0)) == 1
    assert w.e.r32(w.villager(0) + S.VILLAGER_CARRIED) == 3 and len(w.spawned) == 3
    w.deliver(0)
    rec = w.records()
    assert rec[-4] == ("Conception 1", conception_lines(3))
    assert [h for h, _ in rec[-3:]] == ["Birth 1", "Birth 2", "Birth 3"]
    assert all("  Born as: Triplet" in lines for _, lines in rec[-3:])
    assert all(w.active(s) for s in w.spawned)
    assert not any(line.startswith("  Birth type:") for _, lines in rec for line in lines)     # all alike: no line


def scenario_a_mixed_birth_says_who_is_identical(w: HistoryWorld):
    """Fraternal Twins/Triplets: with babies that are not all alike, each record says who is identical to whom."""
    founded(w)

    def born(rolls, heads):
        assert w.impregnate(0, 1, rolls) == 1 and len(w.spawned) == len(heads)
        for slot, head in zip(w.spawned, heads):
            w.e.w32(w.villager(slot) + S.VILLAGER_HEAD, head)
        names = [w.e.cstr(w.villager(slot) + S.VILLAGER_NAME) for slot in w.spawned]
        w.deliver(0)
        got = []
        for _, lines in w.records()[-len(heads):]:
            at = next(i for i, line in enumerate(lines) if line.startswith("  Born as:"))
            assert lines[at + 1].startswith("  Birth type: ")
            got.append(lines[at + 1][14:])
        return names, got
    (a, b, c), got = born((0, 0), (3, 3, 9))
    assert got == [f"Identical to {b}; fraternal to {c}", f"Identical to {a}; fraternal to {c}",
                   f"Fraternal to {a} and {b}"]
    (a, b), got = born((0, 99), (3, 9))
    assert got == [f"Fraternal to {b}", f"Fraternal to {a}"]


def death_lines(name, age, sex, cause, role, widowed=None):
    out = [f"  Name: {name}", f"  Age at death: {age}", f"  Sex: {SEX[sex]}", f"  Cause of death: {cause}",
           "  Head: 3", "  Body: 4", f"  Family role: {role}", "  Generation: 1"]
    return out + ([f"  Current spouse of {widowed}: (none)"] if widowed else [])


def scenario_child_dies(w: HistoryWorld):
    founded(w)
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    w.deliver(0)
    w.e.w32(w.villager(baby) + S.VILLAGER_AGE, 100)
    w.kill(baby, 0)
    w.report_death_timeflow()
    assert w.active(baby) == 0, "the upkeep deactivated the dead child"
    assert w.last() == ("Death 1", death_lines(f"Baby {baby}", 5, baby % 2, "Disease", "Child"))
    assert s32(w.e.r32(w.peep(2) + S.PEEP_SLOT)) == -1, "ReportDeath ran for real"
    # the same death is not reported twice
    w.set_active(baby, 1)
    w.report_death_timeflow()
    assert [h for h in w.headings() if h.startswith("Death")] == ["Death 1"]


def scenario_a_mother_who_dies_expecting_loses_the_babies(w: HistoryWorld):
    """Babies lost with their mother (the Virtual Villagers patcher's cod_lost.inc): a mother who dies expecting
    twins keeps her pregnancy field (the physiology pass, the only delivery, runs for the living only), so her Death
    record says the two babies were never born, right after its cause of death. Nobody else's death says it."""
    founded(w)
    assert w.impregnate(0, 1, (0, 99)) == 1
    assert w.e.r32(w.villager(0) + S.VILLAGER_CARRIED) == 2 and w.e.r32(w.villager(0) + S.VILLAGER_PREGNANT) != 0
    w.kill(0, 2)
    w.report_death_timeflow()
    assert w.active(0) == 0, "the upkeep deactivated the dead mother"
    lines = death_lines("Ana", 25, FEMALE, "Old age", "Parent", widowed="Ben")
    lines.insert(4, "  Nursing: yes, 2 babies (never born: lost with their mother)")
    rec = w.records()
    assert rec[-2] == ("Death 1", lines)
    # ... and a "Lost before birth" record right after it (cod_lost.inc lost_record), the father the Birth would name
    assert rec[-1] == ("Lost before birth 1", [
        "  Mother: Ana", "    Head: 3", "    Body: 4", "  Father: Ben", "    Head: 3", "    Body: 4",
        "  Babies Nursing: 2", "  What happened: the mother died while nursing; never born", "  Generation: 1"])
    assert w.e.r32(w.villager(0) + S.VILLAGER_PREGNANT) != 0, "the game's own ReportDeath left the pregnancy as it was"
    w.kill(1, 2)
    w.report_death_timeflow()
    assert [h for h in w.headings() if h.startswith("Death")] == ["Death 1", "Death 2"]
    assert not any(line.startswith("  Nursing:") for line in w.last()[1]), "a death with no pregnancy has no line"
    assert [h for h in w.headings() if h.startswith("Lost")] == ["Lost before birth 1"], "nor a Lost before birth"


def scenario_a_revived_person_who_dies_again_is_logged_again(w: HistoryWorld):
    """Revive a Family Member (vf2revive_b200.dll) brings a dead child back in the same slot at the very age it died
    at; it tells this DLL (B200History_Revived), so the second death is logged when it happens, not at the next
    load. Without that call the same death is still never logged twice."""
    founded(w)
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    w.deliver(0)
    w.e.w32(w.villager(baby) + S.VILLAGER_AGE, 100)
    w.kill(baby, 0)
    w.report_death_timeflow()
    assert [h for h in w.headings() if h.startswith("Death")] == ["Death 1"]
    # revived in the same slot, the same age: alive again, then the game reports a death again
    w.e.call(w.e.dll_export("B200History_Revived"), (baby,))
    w.set_active(baby, 1)
    w.e.w32(w.villager(baby) + S.VILLAGER_HEALTH, 80)
    w.e.w32(w.peep(2) + S.PEEP_SLOT, baby)                 # the revival re-points the child's own entry
    w.kill(baby, 1)
    w.report_death_timeflow()
    assert [h for h in w.headings() if h.startswith("Death")] == ["Death 1", "Death 2"]
    assert w.last() == ("Death 2", death_lines(f"Baby {baby}", 5, baby % 2, "Starvation", "Child"))


def scenario_the_log_name_for_revive_is_the_whole_name(w: HistoryWorld):
    """B200History_LogName: the whole name of a short form from the slot's Names file, in UTF-8; any other name as it
    is (the Revive DLL's records use it)."""
    taken: dict = {}
    whole = "Bartholomew \u00c9lodie Whole-Name-Longer-Than-The-Field"
    stored = _short(whole, N.MEMBER_ROOM, taken)
    w.fs.write(NAMES_FILE.format(slot=1), N.render([N.Entry(s, N.MEMBER_ROOM, f) for s, f in taken.items()]))
    w.set_slot(1)
    e = w.e
    out = e.alloc(4096)
    for field, want in ((stored, whole), (b"Bob", "Bob")):
        raw = e.alloc(32)
        e.write(raw, field[:25] + b"\0")
        n = s32(e.call(e.dll_export("B200History_LogName"), (raw, out, 4096)))
        assert e.read(out, n).decode("utf-8") == want


def remarriage_lines(head, head_age, head_sex, spouse, spouse_age, spouse_sex, earlier, how):
    return (member("Family member", head, head_sex, head_age) + member("Married", spouse, spouse_sex, spouse_age)
            + ["  Remarried: yes", f"  Earlier spouse: {earlier} ({how})", f"  Current spouse of {head}: {spouse}",
               "  Generation: 1"])


def scenario_spouse_dies_and_remarriage(w: HistoryWorld):
    """A spouse who dies with no child recorded: CFamilyTree::ReportDeath erases the record (valid byte 0); the
    log's own Marriage and Death records say the next marriage is a remarriage."""
    founded(w)
    w.kill(1, 2)
    w.e.w32(w.villager(1) + S.VILLAGER_AGE, 1600)
    w.death_behavior(1)
    assert w.active(1) == 0
    assert w.last() == ("Death 1", death_lines("Ben", 80, MALE, "Old age", "Parent (married in)", widowed="Ana"))
    assert w.e.read(w.peep(1) + S.PEEP_VALID, 1) == b"\0", "the game erased the childless spouse's record"
    w.set_villager(1, "Cal", MALE, age=700)
    w.marry(0, 1)
    assert w.last() == ("Marriage 2", remarriage_lines("Ana", 25, FEMALE, "Cal", 35, MALE, "Ben", "died"))
    assert w.e.read(w.peep(1), 3) == b"Cal"


def scenario_spouse_with_a_child_dies_and_remarriage(w: HistoryWorld):
    """A spouse who dies with a child recorded keeps the record (slot -1); the remarriage overwrites it."""
    founded(w)
    w.impregnate(0, 1, (99,))
    w.deliver(0)
    w.kill(1, 0)
    w.report_death_timeflow()
    assert s32(w.e.r32(w.peep(1) + S.PEEP_SLOT)) == -1 and w.e.read(w.peep(1) + S.PEEP_VALID, 1) == b"\x01"
    assert w.last() == ("Death 1", death_lines("Ben", 26, MALE, "Disease", "Parent (married in)", widowed="Ana"))
    w.set_villager(1, "Cal", MALE, age=700)
    w.marry(0, 1)
    assert w.last() == ("Marriage 2", remarriage_lines("Ana", 25, FEMALE, "Cal", 35, MALE, "Ben", "died"))


def scenario_head_dies_and_the_widow_remarries(w: HistoryWorld):
    """The generation's head dies with no child recorded: the game moves the spouse into parent 1. The widow's
    next marriage is a remarriage."""
    founded(w)
    w.kill(0, 2)
    w.report_death_timeflow()
    assert w.last() == ("Death 1", death_lines("Ana", 25, FEMALE, "Old age", "Parent", widowed="Ben"))
    assert w.e.read(w.peep(0), 3) == b"Ben" and w.e.read(w.peep(1) + S.PEEP_VALID, 1) == b"\0", \
        "ReportDeath moved the spouse into parent 1"
    w.set_villager(2, "Dot", FEMALE, age=560)
    w.marry(1, 2)
    assert w.last() == ("Marriage 2", remarriage_lines("Ben", 26, MALE, "Dot", 28, FEMALE, "Ana", "died"))


def divorce_lines(head, head_sex, spouse, spouse_age, spouse_sex):
    return (member("Family member", head, head_sex) + member("Divorced", spouse, spouse_sex, spouse_age)
            + ["  How: Divorce Spouse", f"  Current spouse of {head}: (none)", "  Generation: 1"])


def scenario_divorce_and_remarriage(w: HistoryWorld):
    founded(w)
    w.divorce()
    assert w.resets == [w.villager(1)], "the generated block reset the spouse"
    assert w.e.read(w.peep(1), S.PEEP_RECORD_SIZE) == bytes(S.PEEP_RECORD_SIZE), "parent 2 cleared"
    assert w.last() == ("Divorce 1", divorce_lines("Ana", FEMALE, "Ben", 26, MALE))
    w.set_villager(2, "Dan", MALE, age=640)
    w.marry(0, 2)
    assert w.last() == ("Marriage 2", remarriage_lines("Ana", 25, FEMALE, "Dan", 32, MALE, "Ben", "divorced"))


def scenario_a_widowed_spouses_divorce_names_no_dead_family_member(w: HistoryWorld):
    """Ana (parent 1) dies with a child: the REAL ReportDeath keeps her in the record with slot -1, and Ben (parent
    2) still lives, so Divorce Spouse (it takes parent 2 whenever that villager lives) can divorce him. Nobody living
    is left behind: the record never names Ana as the one he divorced."""
    founded(w)
    w.impregnate(0, 1, (99,))
    w.deliver(0)
    w.kill(0, 0)
    w.report_death_timeflow()
    assert s32(w.e.r32(w.peep(0) + S.PEEP_SLOT)) == -1, "the game kept the dead head in the record"
    assert w.e.read(w.peep(1) + S.PEEP_VALID, 1) == b"\x01"
    w.divorce()
    assert w.last() == ("Divorce 1", ["  Family member: (none)"] + member("Divorced", "Ben", MALE, 26)
                        + ["  How: Divorce Spouse", "  Generation: 1"])


def extra_children(w: HistoryWorld, *slots):
    """An executable built with Up to 28 Children has a .vf2kidt section: vf2kids_b200.dll's table of the living
    children 7..28 (magic "V2KT", version 1, count, 22 slots). The core executable has none and its headers have no
    room for another section, so the emulated image's .reloc section (unused once the image is mapped) is named
    .vf2kidt and holds the table."""
    e, base = w.e, w.e.base
    nt = base + e.r32(base + 0x3C)
    count = struct.unpack("<H", e.read(nt + 6, 2))[0]
    first = nt + 0x18 + struct.unpack("<H", e.read(nt + 0x14, 2))[0]
    header = next(first + 40 * i for i in range(count) if e.read(first + 40 * i, 8) == b".reloc\0\0")
    assert e.r32(header + 8) >= 12 + 4 * 22
    e.write(header, b".vf2kidt")
    table = list(slots) + [-1] * (22 - len(slots))
    e.write(base + e.r32(header + 12), struct.pack("<IIi22i", 0x544B3256, 1, len(slots), *table))


def scenario_a_seventh_child_who_dies_is_a_child(w: HistoryWorld):
    """Children 7..28 (Up to 28 Children) are not in the record: Up to 28 Children's table names them. A child of
    the generation dies: "Family role: Child", not "(not in the Family Tree)"."""
    founded(w)
    w.set_villager(9, "Gus", MALE, age=200)
    extra_children(w, 9)
    w.kill(9, 0)
    w.report_death_timeflow()
    assert w.last() == ("Death 1", death_lines("Gus", 10, MALE, "Disease", "Child"))


def scenario_a_grandparent_who_dies_is_a_grandparent(w: HistoryWorld):
    """A parent of the generation before, still in the house after Next Generation, dies: "Family role:
    Grandparent", not "(not in the Family Tree)"."""
    founded(w)
    w.impregnate(0, 1, (99,))
    heir = w.spawned[0]
    w.deliver(0)
    w.e.w32(w.villager(heir) + S.VILLAGER_AGE, 500)
    w.next_generation(heir, 0)
    assert w.generations() == 2 and w.active(0)
    w.kill(0, 0)
    w.report_death_timeflow()
    lines = death_lines("Ana", 25, FEMALE, "Disease", "Grandparent")
    assert w.last() == ("Death 1", lines[:-1] + ["  Generation: 2"])


def scenario_same_sex_marriage(w: HistoryWorld):
    """Two women through the same accepted-marriage call, divorce and remarriage: both named, each with her
    own sex, the same records as any marriage."""
    w.household(("Ana", FEMALE, 500), ("Bea", FEMALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    w.set_active(1, 1)
    w.marry(0, 1)
    assert w.last() == ("Marriage 1", member("Family member", "Ana", FEMALE, 25) + member("Married", "Bea", FEMALE, 26)
                        + ["  Current spouse of Ana: Bea", "  Generation: 1"])
    w.divorce()
    assert w.last() == ("Divorce 1", divorce_lines("Ana", FEMALE, "Bea", 26, FEMALE))
    w.set_villager(2, "Cia", FEMALE, age=560)
    w.marry(2, 0)                                              # the other order: the head is still Ana
    assert w.last() == ("Marriage 2", remarriage_lines("Ana", 25, FEMALE, "Cia", 28, FEMALE, "Bea", "divorced"))


def scenario_remarriage_over_a_dead_spouse_the_log_never_saw(w: HistoryWorld):
    """The record already holds a spouse who died (slot -1) before the log began: the log has no Marriage record
    of them, so the next marriage is written as a marriage (nothing guessed)."""
    w.household(("Ana", FEMALE, 500))
    w.new_family(0)
    w.write_peep(1, "Old", MALE, -1)
    w.set_villager(1, "Cal", MALE, age=700)
    w.marry(0, 1)
    assert w.last() == ("Marriage 1", member("Family member", "Ana", FEMALE, 25) + member("Married", "Cal", MALE, 35)
                        + ["  Current spouse of Ana: Cal", "  Generation: 1"])


def scenario_random_events(w: HistoryWorld):
    """Random Events: a pop-up from the hourly FireEvent and an e-mail from FireEmailEvent, each with an event
    of the other kind able to fire too (FireEvent's own scan leaves it out); the record says which kind, and the
    choice on an event with choices."""
    founded(w)
    w.random_event(0x900, other=0x882, choice=0)
    w.random_event(0x882, email=True, other=0x900)
    w.random_event(0x97B, choice=1)
    rec = w.records()
    assert rec[-3:] == [
        ("Random Event 1", ["  Popup Event: The Little Visitor", "  Choice: A", "  Generation: 1"]),
        ("Random Event 2", ["  Email Event: Subject: A Secret Admirer", "  Generation: 1"]),
        ("Random Event 3", ["  Popup Event: The Talent Scout", "  Choice: B", "  Generation: 1"]),
    ]


def scenario_pick_an_event_names_the_event_it_fired(w: HistoryWorld):
    """Pick an Event (the executable's VF2PurchasePickEvent) fires the picked event through the game's own FireEvent /
    FireEmailEvent, then calls B200History_PickedEvent with what was paid: its record follows the event's own one and
    names the event as its dialog showed it, as Virtual Families 1's vf1logs.dll kind 9 does."""
    founded(w)
    w.random_event(0x900, choice=0)
    w.e.call(w.e.dll_export("B200History_PickedEvent"), (2000,))
    w.random_event(0x882, email=True)
    w.e.call(w.e.dll_export("B200History_PickedEvent"), (0,))
    rec = w.records()
    assert rec[-4:] == [
        ("Random Event 1", ["  Popup Event: The Little Visitor", "  Choice: A", "  Generation: 1"]),
        ("Pick an Event 1", ["  Cost: $2000", "  Popup Event: The Little Visitor", "  Changed by: Pick an Event",
                             "  Generation: 1"]),
        ("Random Event 2", ["  Email Event: Subject: A Secret Admirer", "  Generation: 1"]),
        ("Pick an Event 2", ["  Cost: $0", "  Email Event: Subject: A Secret Admirer", "  Changed by: Pick an Event",
                             "  Generation: 1"]),
    ]


def scenario_purchases_that_did_not_happen_are_logged(w: HistoryWorld):
    """The owner's rule (everything is logged) and the VV-to-VF porting audit (2026-12-10): a paid purchase that did
    not happen gets a record of its own (B200History_Purchase, as Virtual Families 1's), the cancelled, the refused and
    the refunded kinds, so the Pick an Event count of the family statistics is unchanged. The why is a plain sentence
    after "Reason:" (VV's pl_reason_line; the area 1 spec, 2026-12-11), and a pick that was bought gets a "Purchase
    made" record ("Override: on" when the override was used). Every Pick an Event record ends "Changed by: Pick an
    Event", as VV's Pick Island Event records (the reviewer on #680); the other rows' records do not."""
    founded(w)
    e = w.e
    item, event, detail, how = e.alloc(64), e.alloc(64), e.alloc(64), e.alloc(128)

    def purchase(what, item_text, event_text, kind, detail_text, price, given_back, how_text):
        e.write(item, item_text + b"\0")
        e.write(event, (event_text or b"") + b"\0")
        e.write(detail, (detail_text or b"") + b"\0")
        e.write(how, how_text + b"\0")
        e.call(e.dll_export("B200History_Purchase"),
               (what, item, event if event_text else 0, kind & 0xFFFFFFFF, detail if detail_text else 0, price,
                given_back, how))

    purchase(0, b"Pick an Event", None, -1, None, 2000, 2000, b"Cancel (or Esc)")
    purchase(2, b"Pick an Event", b"The Little Visitor", 0, None, 2000, 2000, b"it could not happen now")
    purchase(1, b"Choose Time Skip Amount", None, -1, b"Years: 6", 2000, 0, b"not enough money ($150)")
    purchase(0, b"Custom Events", None, -1, None, 0, 0, b"Cancel, Esc or the window's X")
    purchase(2, b"Pick an Event", b"Subject: A Secret Admirer", 1, None, 2000, 2000,
             b"It could not happen when its e-mail was read.")
    purchase(3, b"Pick an Event", b"The Little Visitor", 0, b"Override: on", 2000, 2000, b"")
    purchase(3, b"Pick an Event", b"Subject: A Secret Admirer", 1, None, 0, 0, b"")
    rec = w.records()
    assert rec[-7:] == [
        ("Purchase cancelled 1", ["  Item: Pick an Event", "  Price: $2000", "  Charged: $2000, given back",
                                  "  Reason: Cancel (or Esc).", "  Changed by: Pick an Event", "  Generation: 1"]),
        ("Purchase refunded 1", ["  Item: Pick an Event", "  Event: The Little Visitor (Popup Event)", "  Price: $2000",
                                 "  Charged: $2000, given back", "  Reason: It could not happen now.",
                                 "  Changed by: Pick an Event", "  Generation: 1"]),
        ("Purchase refused 1", ["  Item: Choose Time Skip Amount", "  Years: 6", "  Price: $2000",
                                "  Charged: nothing", "  Reason: Not enough money ($150).", "  Generation: 1"]),
        ("Purchase cancelled 2", ["  Item: Custom Events", "  Price: $0", "  Charged: nothing",
                                  "  Reason: Cancel, Esc or the window's X.", "  Generation: 1"]),
        ("Purchase refunded 2", ["  Item: Pick an Event", "  Event: Subject: A Secret Admirer (Email Event)",
                                 "  Price: $2000", "  Charged: $2000, given back",
                                 "  Reason: It could not happen when its e-mail was read.", "  Changed by: Pick an Event",
                                 "  Generation: 1"]),
        ("Purchase made 1", ["  Item: Pick an Event", "  Event: The Little Visitor (Popup Event)", "  Price: $2000",
                             "  Charged: $2000", "  Override: on", "  Changed by: Pick an Event", "  Generation: 1"]),
        ("Purchase made 2", ["  Item: Pick an Event", "  Event: Subject: A Secret Admirer (Email Event)",
                             "  Price: $0", "  Charged: $0", "  Changed by: Pick an Event", "  Generation: 1"]),
    ]


def scenario_staff_last_name_is_logged(w: HistoryWorld):
    """Last Names (vf2lastnames_b200.dll) calls B200History_StaffLastName the first time the visiting Maid or Gardener
    gets a last name: a "Staff last name" record names who and their whole name."""
    founded(w)
    e = w.e
    role, whole = e.alloc(16), e.alloc(32)
    e.write(role, b"Maid\0")
    e.write(whole, b"Mia Calloway\0")
    e.call(e.dll_export("B200History_StaffLastName"), (role, whole))
    e.write(role, b"Gardener\0")
    e.write(whole, b"Zoe Hu\0")
    e.call(e.dll_export("B200History_StaffLastName"), (role, whole))
    rec = w.records()
    assert rec[-2:] == [
        ("Staff last name 1", ["  Staff: Maid", "  Name: Mia Calloway", "  Last name from: The list of last names",
                               "  Generation: 1"]),
        ("Staff last name 2", ["  Staff: Gardener", "  Name: Zoe Hu", "  Last name from: The list of last names",
                               "  Generation: 1"]),
    ]
    # with Skin Tones: the tone this visit's worker was given (the Maid in villager slot 23h, the Gardener 24h)
    _skin_tones(w, {0x23: "Copper", 0x24: "Ivory"})
    e.write(role, b"Gardener\0")
    e.call(e.dll_export("B200History_StaffLastName"), (role, whole))
    e.write(role, b"Maid\0")
    e.write(whole, b"Mia Calloway\0")
    e.call(e.dll_export("B200History_StaffLastName"), (role, whole))
    assert [lines for _, lines in w.records()[-2:]] == [
        ["  Staff: Gardener", "  Name: Zoe Hu", "  Skin tone (this visit): Ivory",
         "  Last name from: The list of last names", "  Generation: 1"],
        ["  Staff: Maid", "  Name: Mia Calloway", "  Skin tone (this visit): Copper",
         "  Last name from: The list of last names", "  Generation: 1"],
    ]


def scenario_random_event_title_is_the_dialogs(w: HistoryWorld):
    """CIslandEventDialog's real constructor head stores the event and the title the dialog draws."""
    e = w.e
    ctor = w.s("IE_DIALOG_CTOR")
    title_id = 0x97B
    vtable = e.alloc(0x40)
    e.w32(vtable + 8, e.fake_code(b"\xB8" + struct.pack("<I", title_id) + b"\xC3"))
    event = e.alloc(0x20)
    e.w32(event, vtable)
    for off, pop, value in ((0x32, 4, None), (0xBC, 0, 0x1234), (0xCE, 0, 0x5678)):
        w.seam(w.call_target(ctor + off), lambda emu, pop=pop, value=value: (value if value is not None else emu.ecx, pop))
    dialog = e.alloc(0xA00)
    w.run_range(ctor, ctor + 0xEC, {UC_X86_REG_ECX: dialog}, stack=(0x70001000, event))
    assert e.r32(dialog + S.DIALOG_EVENT) == event
    assert e.cstr(e.r32(dialog + S.DIALOG_TITLE)) == "The Talent Scout"


def scenario_the_choice_is_the_dialogs(w: HistoryWorld):
    """CIslandEventDialog::HandleMessage for real: button 3 (choice B) stores 1 at +830h, the field the record
    reads; OK then runs the event's ImpactGame with it."""
    e = w.e
    handler = w.p("ied_handle_message")
    vtable = e.alloc(0x40)
    calls = []
    for slot in (0x10, 0x2C, 0x30, 0x34, 0x38):
        stub = e.fake_code(b"\xC3")
        e.w32(vtable + slot, stub)
        args = 1 if slot in (0x2C, 0x30, 0x38) else 0

        def method(emu, slot=slot, args=args):
            calls.append((slot, emu.arg(0) if args else None))
            return (1 if slot == 0x10 else 0x900 if slot == 0x2C else 0), 4 * args
        w.seam(stub, method)
    event = e.alloc(0x20)
    e.w32(event, vtable)
    dialog = e.alloc(0xA00)
    e.w32(dialog + S.DIALOG_EVENT, event)
    for off, pop in ((0x37, 0), (0x49, 0), (0x66, 4), (0x73, 4), (0xA0, 4), (0xAD, 4)):
        w.seam(w.call_target(handler + off), lambda emu, pop=pop: (0, pop))
    e.call(handler, (8, 3), ecx=dialog)
    assert e.r32(dialog + S.DIALOG_CHOICE) == 1
    e.call(handler, (8, 1), ecx=dialog)
    assert (0x30, 1) in calls, "OK ran ImpactGame with choice B"


def scenario_children_join_and_leave(w: HistoryWorld):
    founded(w)
    w.random_event(0x900, choice=0, then=lambda: w.little_visitor(1))
    lv = w.joined
    w.adoption_services()
    ad = w.joined
    rec = w.records()
    assert rec[-3:] == [
        ("Random Event 1", ["  Popup Event: The Little Visitor", "  Choice: A", "  Generation: 1"]),
        ("Arrived 1", self_lines("Visitor", 3, MALE, "Age at arrival")
         + ["  How: Adopted (Popup Event: The Little Visitor)", "  Family role: Child", "  Generation: 1"]),
        ("Arrived 2", self_lines("Adoptee", 3, FEMALE, "Age at arrival")
         + ["  How: Adopted (Adoption Services)", "  Family role: Child", "  Generation: 1"]),
    ]
    w.random_event(0x97B, choice=0, then=lambda: w.talent_scout(lv))
    rec = w.records()
    assert rec[-2:] == [
        ("Random Event 2", ["  Popup Event: The Talent Scout", "  Choice: A", "  Generation: 1"]),
        ("Left Home 1", self_lines("Visitor", 3, MALE)
         + ["  What happened: Left home with The Talent Scout (Popup Event)", "  Generation: 1"]),
    ]
    w.boarding_school(ad)
    assert w.last() == ("Left Home 2", self_lines("Adoptee", 3, FEMALE)
                        + ["  What happened: Sent to Boarding School", "  Generation: 1"])
    w.set_villager(5, "Eve", FEMALE, age=0x17B)
    w.college(5)
    assert w.e.read(w.villager(5) + S.VILLAGER_LEFT_HOME, 1) == b"\x01"
    assert w.last() == ("Left Home 3", self_lines("Eve", 19, FEMALE)
                        + ["  What happened: Eve is going to college!", "  Generation: 1"])


def scenario_next_generation(w: HistoryWorld):
    founded(w)
    w.impregnate(0, 1, (99,))
    heir = w.spawned[0]
    w.deliver(0)
    w.e.w32(w.villager(heir) + S.VILLAGER_AGE, 500)
    w.next_generation(heir, 0)
    assert w.generations() == 2
    assert w.last() == ("New Generation 1", self_lines(f"Baby {heir}", 25, heir % 2)
                        + ["  How: Heir (inherited the house)", "  Generation: 2"])


def scenario_evict_then_new_family_keeps_the_log(w: HistoryWorld):
    founded(w)
    w.evict()
    assert s32(w.e.r32(w.tree())) == 1, "EvictFamily set the evicted flag"
    assert w.last() == ("Evict Family 1", ["  Family members: Ana, Ben", "  Generation: 1"])
    for slot in range(30):
        w.set_active(slot, 0)
    w.set_villager(3, "Fay", FEMALE, age=500)
    w.new_family(3)
    rec = w.records()
    assert rec[0][0] == "Generation 1" and rec[-1] == ("Generation 2", self_lines("Fay", 25, FEMALE)
                                                       + ["  How: Founder (after the eviction)", "  Generation: 1"])


def wiped(removed: str, kept: str | None) -> list:
    """What a wipe's record says it removed and kept (b200history.cpp WipedLines): the Kept line names the Backups
    folder only when one was there and the pictures only when any were, and is left out when nothing was kept."""
    return ([f"  Removed: {removed} (the logs, the statistics, the data, and the Family Tree page and report)"]
            + ([f"  Kept: {kept}"] if kept else []))


def scenario_start_over_with_nothing_to_keep_says_no_kept_line(w: HistoryWorld):
    founded(w)
    w.start_over()
    assert w.records() == [("Start Over 1", ["  The earlier family's history was cleared."] + wiped("1 file", None))]


def scenario_start_over_names_a_deeper_backups_folder(w: HistoryWorld):
    """Only a deeper Backups folder (kept at any depth, as VV's): the Kept line names it as "a Backups folder"."""
    founded(w)
    deeper = f"{ROOT}1\\Data\\Backups\\keep.txt"
    w.fs.write(deeper, b"kept")
    w.start_over()
    assert w.fs.read(deeper) == b"kept"
    assert w.records() == [("Start Over 1", ["  The earlier family's history was cleared."]
                            + wiped("1 file", "a Backups folder"))]


def scenario_start_over_keeps_one_picture_and_no_backups(w: HistoryWorld):
    """No Backups folder in the slot's folder: the Kept line names only the picture ("1 picture", any kind)."""
    founded(w)
    picture = f"{ROOT}1\\Family Tree\\Virtual Families 2 Family Tree - Save 1.png"
    w.fs.write(picture, b"x")
    w.start_over()
    assert w.fs.read(picture) == b"x"
    assert w.records() == [("Start Over 1", ["  The earlier family's history was cleared."]
                            + wiped("1 file", "1 picture"))]
    # a new family over an earlier family's files, with a picture and no Backups: the same rule (as
    # scenario_a_start_over_stays_in_its_own_slot reaches Save 2's new family)
    w.fs.write(w.history_path(1, 2), b"Family: Old Player (Save 2)\r\n[2026-01-01 00:00:00] Generation 1\r\n"
                                     b"  Name: Old\r\n\r\n")
    pasted = f"{ROOT}2\\Data\\Family Tree\\Pictures\\Pasted 1.png"
    w.fs.write(pasted, b"x")
    _to_a_slot_the_game_cannot_load(w, 2, "Gus")
    assert w.fs.read(pasted) == b"x"
    assert w.last(2)[1][-4:] == (["  How: Founder (adopted and started the family)"]
                                 + wiped("1 file", "1 picture") + ["  Generation: 1"])


def scenario_start_over_keeps_backups_and_pictures_as_vv(w: HistoryWorld):
    """As the Virtual Villagers Fun Patcher's Start Over (native/shared/save_reset.c wipe_walk / wipe_file): Backups
    (never entered) and every picture (.png .jpg .jpeg .bmp .gif, in any folder: the tree pictures, the exported and
    the pasted ones) stay; the logs, statistics, data (the .tree file, its edits, Last Names) and the tree's page and
    report go; a file that cannot be deleted is said; another slot is never touched."""
    founded(w)
    root = f"{ROOT}1"
    stem = "Virtual Families 2 Family Tree - Save 1"
    kept = [root + "\\Backups\\b.txt",
            root + "\\Backups\\Replaced by copy 2026-12-01 - Save 1 - Old\\Logs\\x.txt",
            root + f"\\Family Tree\\{stem}.png", root + f"\\Family Tree\\{stem} - Page 2.PNG",
            root + "\\Data\\Family Tree\\My tree.jpg", root + "\\Data\\Family Tree\\Big tree.JPEG",
            root + "\\Data\\Family Tree\\Pictures\\Pasted 2026-12-13 10-00-00-000000.png",
            root + "\\Data\\Family Tree\\Pictures\\scan.bmp", root + "\\Data\\Family Tree\\Pictures\\a.gif"]
    gone = [root + f"\\Family Tree\\{stem}.html", root + f"\\Family Tree\\{stem}.txt",
            root + f"\\Data\\Family Tree\\{stem}.tree", root + "\\Data\\Family Tree\\Edits - Save 1.json",
            root + "\\Statistics\\Family Statistics.txt", root + "\\Statistics\\Family Statistics.dat",
            root + "\\Data\\Family Tree\\Pictures\\notes.png.txt"]
    # the family's Last Names record is set aside as the "(earlier family)" file before the wipe, which keeps it
    names = root + "\\Data\\Last Names\\Virtual Families 2 Last Names - Save 1.dat"
    earlier = root + "\\Data\\Last Names\\Virtual Families 2 Last Names - Save 1 (earlier family).dat"
    held = root + "\\Data\\Sex Changes\\Sex Changes - Save 1.txt"
    for path in kept + gone + [names, held]:
        w.fs.write(path, b"x")
    w.fs.write(f"{ROOT}2\\Data\\Family Tree\\other.tree", b"other slot")
    w.fs.locked.add(w.fs.key(held))
    w.start_over()
    log = w.history_path(1, 1)
    kept.append(earlier)
    assert w.fs.under(root) == sorted([w.fs.key(p) for p in kept + [held, log]]), w.fs.under(root)
    assert all(w.fs.read(p) == b"x" for p in kept)
    assert w.fs.read(f"{ROOT}2\\Data\\Family Tree\\other.tree") == b"other slot"
    assert w.fs.key(root + "\\Statistics") not in w.fs.dirs, "an emptied folder goes"
    assert w.fs.key(root + "\\Data\\Family Tree\\Pictures") in w.fs.dirs, "a folder with a kept picture stays"
    # the old log and the seven files above went; seven pictures and the earlier family's Last Names file
    # stayed; the held file is said, with the real Windows error
    said = (["  The earlier family's history was cleared."]
            + wiped("8 files", "the Backups folder, 7 pictures and the earlier family's Last Names file")
            + ["  Not removed: 1 file (in use by another program, Windows error 32)"])
    assert w.records() == [("Start Over 1", said)], w.records()
    # the next family: the pictures are still there, and its log opens with the Start Over record, its own
    # first record saying nothing more about the wipe (Start Over's already did)
    w.fs.locked.clear()
    w.household(("Gus", MALE, 500))
    w.new_family(0)
    assert all(w.fs.read(p) == b"x" for p in kept)
    assert w.records() == [
        ("Start Over 1", said),
        ("Generation 1", self_lines("Gus", 25, MALE) + ["  How: Founder (adopted and started the family)",
                                                       "  Generation: 1"]),
    ]


def scenario_start_over_wipes_the_slot(w: HistoryWorld):
    founded(w)
    w.fs.write(f"{ROOT}1\\Backups\\keep.txt", b"kept")
    w.start_over()
    assert ("Init", w.state) in w.calls
    log = w.history_path(1, 1)
    assert w.fs.under(f"{ROOT}1") == sorted([w.fs.key(f"{ROOT}1\\Backups\\keep.txt"), w.fs.key(log)]), \
        "only Backups is kept, and the log holds the Start Over"
    said = ["  The earlier family's history was cleared."] + wiped("1 file", "the Backups folder")
    assert w.records() == [("Start Over 1", said)]
    w.household(("Gus", MALE, 500))
    w.new_family(0)
    assert w.records() == [
        ("Start Over 1", said),
        ("Generation 1", self_lines("Gus", 25, MALE) + ["  How: Founder (adopted and started the family)",
                                                       "  Generation: 1"]),
    ]


def _to_a_slot_the_game_cannot_load(w: HistoryWorld, slot: int, founder: str):
    """The player switches to `slot`, whose save the game cannot load (its Load fails: the tree in memory is still
    the slot before's), and adopts a new family there."""
    w.load_result = 0
    w.set_slot(slot)
    assert w.load(slot) == 0
    for s in range(30):
        w.set_active(s, 0)
    w.set_player("Gus Player")
    w.set_villager(3, founder, MALE, age=500)
    w.new_family(3)


def scenario_a_start_over_stays_in_its_own_slot(w: HistoryWorld):
    """The end-to-end check (2026-11-26): Start Over in Save 1, then Save 2 (its load failed) and a family adopted
    there: Save 2's log opened with "Start Over 1" and Save 1 never got its record. The Start Over is Save 1's."""
    founded(w)
    w.fs.write(w.history_path(1, 2), b"Family: Old Player (Save 2)\r\n[2026-01-01 00:00:00] Generation 1\r\n"
                                     b"  Name: Old\r\n\r\n")
    w.start_over()
    _to_a_slot_the_game_cannot_load(w, 2, "Gus")
    assert w.headings(2) == ["Generation 1"], w.headings(2)
    # Save 2's earlier family's log went, and its new family's first record says so
    assert w.last(2)[1][-3:] == (["  How: Founder (adopted and started the family)"]
                                 + wiped("1 file", None) + ["  Generation: 1"])
    # back in Save 1, its new family: the Start Over is still Save 1's
    w.set_slot(1)
    for s in range(30):
        w.set_active(s, 0)
    w.set_villager(5, "Ida", FEMALE, age=500)
    w.new_family(5)
    assert w.headings(1) == ["Start Over 1", "Generation 1"], w.headings(1)


def scenario_an_eviction_stays_in_its_own_slot(w: HistoryWorld):
    """Evict Family in Save 1, then Save 2 (its load failed: the tree in memory, evicted flag and all, is still Save
    1's) and a family adopted there: Save 2's family is a new family, not "after the eviction" of Save 1's."""
    founded(w)
    w.fs.write(w.history_path(1, 2), b"Family: Old Player (Save 2)\r\n[2026-01-01 00:00:00] Generation 1\r\n"
                                     b"  Name: Old\r\n\r\n")
    w.evict()
    one = w.history(1, 1)
    _to_a_slot_the_game_cannot_load(w, 2, "Gus")
    assert w.headings(2) == ["Generation 1"], w.headings(2)
    # Save 2's earlier family's log went, and its new family's first record says so
    assert w.last(2)[1][-3:] == (["  How: Founder (adopted and started the family)"]
                                 + wiped("1 file", None) + ["  Generation: 1"])
    assert w.history(1, 1) == one, "Save 1's log is untouched"


def scenario_a_start_over_outlives_the_game_being_closed(w: HistoryWorld):
    """Start Over (the game saves the emptied family at once), then the game is closed before the next adoption: in
    a new process (nothing kept in memory) the slot's next family still opens its log with the Start Over, dated
    when it happened."""
    founded(w)
    w.start_over()
    first = w.history(1, 1)
    w2 = HistoryWorld(w.exe_path, w.dll_path, w.delta)
    w2.fs.files.update(w.fs.files)
    w2.fs.dirs |= w.fs.dirs
    w2.set_slot(1)
    w2.household(("Gus", MALE, 500))
    w2.new_family(0)
    assert w2.headings() == ["Start Over 1", "Generation 1"], w2.headings()
    assert w2.history(1, 1).split("\r\n", 1)[1].startswith(first.split("\r\n", 1)[1])


def scenario_rename_in_the_details_box(w: HistoryWorld):
    """theVillagerScene's two ChangeName calls: a record only when the name really changes."""
    founded(w)
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    w.deliver(0)
    n = len(w.records())
    w.rename(baby, f"Baby {baby}", site="selection")        # unchanged: no record
    assert len(w.records()) == n
    w.rename(baby, "Zed", site="message")
    assert w.last() == ("Renamed 1", [f"  Old name: Baby {baby}", "  New name: Zed", "  Age: 0",
                                      f"  Sex: {SEX[baby % 2]}", "  Head: 3", "  Body: 4", "  Generation: 1"])
    assert w.e.read(w.peep(2), 4) == b"Zed\0", "CFamilyTree::ChangeName ran for real"
    w.rename(0, "Anya", site="selection")
    assert w.last()[0] == "Renamed 2" and w.last()[1][:2] == ["  Old name: Ana", "  New name: Anya"]


def scenario_new_family_wipes_the_old_one(w: HistoryWorld):
    founded(w)
    w.fs.write(f"{ROOT}2\\Logs\\Family History\\Family History 1.txt", b"another slot\r\n")
    w.household(("Hal", MALE, 500))
    w.new_family(0)
    assert w.headings() == ["Generation 1"]
    # the earlier family's log it removed is said in the new family's first record
    # (the Generation line after them is the tree's count, which this world's tree still holds from founded())
    assert w.records()[0][1][-2:-1] == wiped("1 file", None)
    assert w.fs.read(f"{ROOT}2\\Logs\\Family History\\Family History 1.txt") == b"another slot\r\n"


def scenario_backfill_once(w: HistoryWorld):
    """An existing family loaded for the first time: its Family Tree, once, marked backfilled."""
    def loaded(slot):
        e = w.e
        e.w32(w.tree() + 4, 2)
        e.write(w.record(1), b"\x01")
        w.write_peep(0, "Ida", FEMALE, -1, gen=1)
        w.write_peep(1, "Jon", MALE, -1, gen=1)
        e.w32(w.record(1) + S.RECORD_CHILD_COUNT, 2)
        w.write_peep(2, "Kim", FEMALE, 4, gen=1)
        w.write_peep(3, "Lou", MALE, -1, gen=1)
        e.write(w.record(2), b"\x01")
        w.write_peep(0, "Kim", FEMALE, 4, gen=2)
        w.write_peep(1, "Max", MALE, 5, gen=2)
        w.set_slot(slot)
        w.set_player("Ida Player")
    w.on_load = loaded
    assert w.load(3) == 1 and w.loads == [3]
    assert w.lines(slot=3)[0] == "Family: Ida Player (Save 3)"
    note = "  Note: Recorded afterwards (from the save's Family Tree: no dates, ages, causes, twins or earlier spouses)"
    assert w.records(slot=3) == [
        ("Family Tree 1", member("Parent", "Ida", FEMALE) + ["    Died: yes"]
         + member("Parent (married in)", "Jon", MALE) + ["    Died: yes"]
         + member("Child", "Kim", FEMALE) + member("Child", "Lou", MALE) + ["    Died: yes"]
         + ["  Generation: 1", note]),
        ("Family Tree 2", member("Parent", "Kim", FEMALE) + member("Parent (married in)", "Max", MALE)
         + ["  Current spouse of Kim: Max", "  Generation: 2", note]),
    ]
    assert all(line.startswith("[backfilled, no date] ") for line in w.lines(slot=3)[1:] if line.startswith("["))
    assert w.status()["lastLoad"] == 2
    w.load(3)
    assert len(w.records(slot=3)) == 2, "never backfilled twice"
    assert w.status()["lastLoad"] == 1


def scenario_a_load_with_no_family_writes_nothing(w: HistoryWorld):
    w.load(2)
    assert not w.fs.exists(w.history_path(1, 2))


def scenario_the_log_rolls_after_2000_records(w: HistoryWorld):
    founded(w)
    filler = "".join(f"{STAMP}Filler {i}\r\n  Generation: 1\r\n\r\n" for i in range(1998))
    w.fs.write(w.history_path(1), w.fs.read(w.history_path(1)) + filler.encode("latin-1"))
    assert len(w.records(files=1)) == 2000
    w.random_event(0x900)
    assert len(w.records(files=1)) == 2000
    assert w.lines(2)[:2] == ["Family: Ana Player (Save 1)", STAMP + "Random Event 1"]
    w.random_event(0x97B)
    assert w.last()[0] == "Random Event 2" and w.lines(2)[-3] == "  Popup Event: The Talent Scout"


def scenario_numbers_continue_across_files(w: HistoryWorld):
    founded(w)
    w.fs.write(w.history_path(2), ("Family: Ana Player (Save 1)\r\n" + STAMP + "Death 41\r\n  Name: Old\r\n\r\n").encode())
    w.kill(1, 2)
    w.report_death_timeflow()
    assert w.last()[0] == "Death 42" and STAMP + "Death 42" in w.lines(2)


def _history_reads(w: HistoryWorld):
    """The DLL's opens of a Family History file for reading so far (the whole-log reads the kept counters replace)."""
    return sum(1 for entry in w.fs.log
               if entry[0] == "CreateFileA" and entry[3] == 3 and "family history" in entry[1].lower())


def scenario_the_counters_follow_changes_by_others(w: HistoryWorld):
    """The counters kept in memory are trusted only while every file is as the DLL last wrote it: anything else
    that changed a file, a new or removed file, a failed write, a revival and another slot read the files again."""
    founded(w)
    one, two = w.history_path(1), w.history_path(2)
    w.random_event(0x900)
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 2"
    # another program appends a record to the newest file
    w.fs.write(one, w.fs.read(one) + f"{STAMP}Random Event 50\r\n  Generation: 1\r\n\r\n".encode())
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 51"
    # a newer file appears: records go there
    w.fs.write(two, f"Family: Ana Player (Save 1)\r\n{STAMP}Random Event 60\r\n  Generation: 1\r\n\r\n".encode())
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 61" and "] Random Event 61\r\n" in w.history(2)
    # an older file changed to the same size: only its last-write time says so
    w.fs.write(one, w.fs.read(one).replace(b"Random Event 50\r\n", b"Random Event 90\r\n"))
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 91"
    # the newest file removed: records go back to the first
    w.fs.files.pop(w.fs.key(two))
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 91" and "] Random Event 91\r\n" in w.history(1)
    # a failed write: nothing written or counted; the next record reads the files again
    w.fs.locked.add(w.fs.key(one))
    w.random_event(0x900)
    w.fs.locked.clear()
    assert w.last()[0] == "Random Event 91"
    before = _history_reads(w)
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 92" and _history_reads(w) > before
    # a revival reads the files again
    w.e.call(w.e.dll_export("B200History_Revived"), (5,))
    before = _history_reads(w)
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 93" and _history_reads(w) > before
    # another slot has its own log; back in this slot the numbers go on
    w.set_slot(2)
    w.random_event(0x900)
    assert w.last(slot=2)[0] == "Random Event 1"
    w.set_slot(1)
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 94"
    # a record right after the kept ones reads nothing
    before = _history_reads(w)
    w.random_event(0x900)
    assert w.last()[0] == "Random Event 95" and _history_reads(w) == before


def scenario_family_story_end_to_end(w: HistoryWorld):
    """One family through every hook, one log."""
    founded(w)
    w.random_event(0x900, choice=0, then=lambda: w.little_visitor(1))
    w.impregnate(0, 1, (0, 99))
    twins = list(w.spawned)
    w.deliver(0)
    w.kill(twins[0], 1)
    w.report_death_timeflow()
    w.divorce()
    w.set_villager(9, "Ned", MALE, age=700)
    w.marry(0, 9)
    w.kill(9, 2)
    w.e.w32(w.villager(9) + S.VILLAGER_AGE, 1500)
    w.death_behavior(9)
    w.set_villager(10, "Oli", MALE, age=800)
    w.marry(0, 10)
    w.impregnate(0, 10, (0, 0))
    w.deliver(0)
    w.e.w32(w.villager(twins[1]) + S.VILLAGER_AGE, 500)
    w.next_generation(twins[1], 1)
    assert w.headings() == ["Generation 1", "Marriage 1", "Random Event 1", "Arrived 1", "Conception 1", "Birth 1",
                            "Birth 2", "Death 1", "Divorce 1", "Marriage 2", "Death 2", "Marriage 3", "Conception 2",
                            "Birth 3", "Birth 4", "Birth 5", "New Generation 1"]
    rec = dict(w.records())
    assert "  Earlier spouse: Ben (divorced)" in rec["Marriage 2"]
    assert "  Earlier spouse: Ned (died)" in rec["Marriage 3"]
    assert "  Current spouse of Ana: (none)" in rec["Death 2"]
    assert all("  Born as: Triplet" in rec[f"Birth {n}"] for n in (3, 4, 5))
    assert all("  Father: Oli" in rec[f"Birth {n}"] for n in (3, 4, 5))


def scenario_a_loss_the_log_never_saw_is_not_guessed(w: HistoryWorld):
    """Ana divorced Ben and married Cal; Cal then left the record while the log was not running. Her next
    marriage names Cal (the last spouse the log saw her marry), with no reason: the log never saw him go."""
    founded(w)
    w.divorce()
    w.set_villager(2, "Cal", MALE, age=700)
    w.marry(0, 2)
    assert "  Earlier spouse: Ben (divorced)" in w.last()[1]
    w.e.write(w.peep(1), bytes(S.PEEP_RECORD_SIZE))          # gone without any hook seeing it
    w.set_villager(3, "Dan", MALE, age=640)
    w.marry(0, 3)
    assert w.last()[1][10:12] == ["  Remarried: yes", "  Earlier spouse: Cal"]


def _append_records(w: HistoryWorld, *records):
    """Records added to Save 1's log as earlier events wrote them (CRLF lines, a blank line after each)."""
    path = w.history_path()
    w.fs.write(path, w.fs.read(path) + "".join("\r\n".join(r) + "\r\n\r\n" for r in records).encode("utf-8"))


def scenario_a_namesake_childs_death_is_not_the_divorced_spouses(w: HistoryWorld):
    """Ana and Ben's son, also Ben, dies; Ana divorces Ben; another son Ben dies; Ana remarries. The earlier spouse left
    by divorce: a son's Death (Family role: Child), before the divorce or after it, is never read as the earlier
    spouse's."""
    founded(w)
    _append_records(w, [STAMP + "Death 1", "  Name: Ben", "  Age at death: 6", "  Sex: Male",
                        "  Cause of death: Illness", "  Head: 3", "  Body: 4", "  Family role: Child",
                        "  Generation: 1"])
    w.divorce()
    _append_records(w, [STAMP + "Death 2", "  Name: Ben", "  Age at death: 4", "  Sex: Male",
                        "  Cause of death: Illness", "  Head: 3", "  Body: 4", "  Family role: Child",
                        "  Generation: 1"])
    w.set_villager(2, "Dan", MALE, age=640)
    w.marry(0, 2)
    assert w.last() == ("Marriage 2", remarriage_lines("Ana", 25, FEMALE, "Dan", 32, MALE, "Ben", "divorced"))


def scenario_a_marriage_before_the_generation_began_is_not_an_earlier_spouse(w: HistoryWorld):
    """From the 30th generation every generation says "Generation: 30" (the tree keeps 30 records), so the number
    alone cannot tell them apart: a marriage before the record that began this generation belongs to another
    generation, even with the same names, and the heir's first marriage is not a remarriage."""
    w.household(("Ana", FEMALE, 500), ("Ben", MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    _append_records(w,
                    [STAMP + "Marriage 1", "  Family member: Zed", "  Married: Ana",
                     "  Current spouse of Zed: Ana", "  Generation: 1"],
                    [STAMP + "New Generation 1", "  Name: Ana", "  Age: 19", "  Sex: Female",
                     "  Head: 3", "  Body: 4", "  How: Heir (inherited the house)", "  Generation: 1"])
    w.set_active(1, 1)
    w.marry(0, 1)
    heading, lines = w.last()
    assert heading == "Marriage 2", heading
    assert not any(line.startswith(("  Remarried", "  Earlier spouse")) for line in lines), lines


# ====================================================================== whole names (the slot's Names file)
def _short(whole: str, room: int, taken: dict) -> bytes:
    """The save's field for `whole`: its short form in the stored form, recorded in `taken` (short -> whole)."""
    short = N.short_form(whole, room, taken)
    taken.setdefault(short, whole)
    return T.encode(short)


def scenario_whole_names_in_the_log(w: HistoryWorld):
    """Names longer than their save field (the save holds the short form, the slot's Names file the whole name): the
    log writes the whole names, as the game shows them, a 1,200-character and a 1,200-byte name among them, through
    the game's own hooks, with nothing written past any heap buffer; a short form the file did not hold when the
    DLL first read it (the Unicode text DLL writes the file as a name is typed) is found when it is next needed;
    the remarriage is seen across the whole names; the patcher's reader reads the log back whole."""
    taken: dict = {}
    player = "Patricia Persephone Prudence Plantagenet-Pomerania"
    ana, ben = "Anastasia Alexandrovna Arkhangelskaya", "B" * 1200
    cal, dan = "\U00012000" * 300, "Daniel Dmitrievich Dolgorukov-Dashkov"           # 1,200 bytes; later
    assert len(T.encode(cal)) == T.NAME_BOX_BYTES and len(T.encode(ben)) == T.NAME_BOX_BYTES
    short_player = _short(player, N.FAMILY_ROOM, taken)
    short_ana, short_ben, short_cal = (_short(x, N.MEMBER_ROOM, taken) for x in (ana, ben, cal))
    short_dan = _short(dan, N.MEMBER_ROOM, taken)
    entries = [N.Entry(s, N.FAMILY_ROOM if f == player else N.MEMBER_ROOM, f) for s, f in taken.items()]
    w.fs.write(NAMES_FILE.format(slot=1), N.render(entries[:-1]))        # Dan's line is not written yet
    w.set_player(short_player)
    w.household((short_ana, FEMALE, 500), (short_ben, MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    w.set_active(1, 1)
    w.marry(0, 1)
    assert w.lines()[0] == f"Family: {player} (Save 1)"
    assert w.records() == [
        ("Generation 1", self_lines(ana, 25, FEMALE) + ["  How: Founder (adopted and started the family)",
                                                       "  Generation: 1"]),
        ("Marriage 1", member("Family member", ana, FEMALE, 25) + member("Married", ben, MALE, 26)
         + [f"  Current spouse of {ana}: {ben}", "  Generation: 1"]),
    ]
    w.kill(1, 0)
    w.report_death_timeflow()
    assert w.last() == ("Death 1", death_lines(ben, 26, MALE, "Disease", "Parent (married in)", ana))
    w.set_villager(2, short_cal, MALE, age=700)
    w.marry(0, 2)
    assert w.last() == ("Marriage 2", remarriage_lines(ana, 25, FEMALE, cal, 35, MALE, ben, "died"))
    # Dan's short form is not in the file the DLL read: the file, written since (as the Unicode text DLL writes it
    # when the name is typed), is read again when his name is next logged
    w.fs.write(NAMES_FILE.format(slot=1), N.render(entries))
    w.set_villager(3, short_dan, MALE, age=640)
    w.kill(3, 1)
    w.report_death_timeflow()
    assert w.last()[0] == "Death 2" and w.last()[1][0] == f"  Name: {dan}"
    w.evict()
    assert w.last() == ("Evict Family 1", [f"  Family members: {ana}, {cal}", "  Generation: 1"])
    assert w.fs.guards_intact(), "a heap buffer was written past its end"
    out = w.e.alloc(4 * 12)
    w.e.call(w.e.dll_export("B200History_TestBuffers"), (out,))
    line, body, size = (w.e.r32(out + 4 * i) for i in range(3))
    assert size == 0x20000 and {(line, size), (body, size)} <= set(w.fs.heap), "the record buffers are heap buffers"
    # the patcher's reader: the whole names, as they are (nothing left to expand); after Evict Family nothing is the
    # family's, so the records before it are read on their own
    h = FH.parse(FH.log_text(w.fs.read(w.history_path(1))))
    assert h.marriages == [] and h.evictions == 1 and h.entries == []
    raw = w.fs.read(w.history_path(1)).split((STAMP + "Evict Family").encode("ascii"))[0]
    h = FH.parse(FH.log_text(raw))
    assert [(m.head, m.spouse, m.earlier, m.earlier_how) for m in h.marriages] == [(ana, ben, None, None),
                                                                                  (ana, cal, ben, "died")]
    assert [d[0] for d in h.deaths] == [ben, dan]
    FH.whole_names(h, N.Book(Path("C:\\nowhere")), 1)
    assert [m.spouse for m in h.marriages] == [ben, cal], "a whole name is left as it is by the reader"


def scenario_names_are_logged_in_utf8(w: HistoryWorld):
    """Since B208 a name is stored per character: an accented Latin letter is ONE Windows-1252 byte, every other
    character UTF-8 (b"Zo\xeb \xf0\x9f\x98..."). The log is UTF-8: each name is read per sequence and written as UTF-8
    (the header's player name, members, the remarriage's earlier spouse, a rename's old and new names). A log an
    earlier build wrote with the raw byte is still read the same (a remarriage is found across both forms)."""
    player = "Zoë \U0001F600 مرحبا"
    zoe = "Zoë \U0001F600\U0001F44D\U0001F3FD"
    renamed = "Zoé ❤️ ش"
    stored_player, stored_zoe, stored_renamed = T.encode(player), T.encode(zoe), T.encode(renamed)
    assert stored_player.startswith(b"Zo\xeb \xf0\x9f\x98") and len(stored_player) <= 19
    assert stored_zoe.startswith(b"Zo\xeb ") and stored_renamed.startswith(b"Zo\xe9 ") and len(stored_zoe) <= 24
    w.set_player(stored_player)
    w.household((stored_zoe, FEMALE, 500), ("Ben", MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    w.set_active(1, 1)
    w.marry(0, 1)
    raw = w.fs.read(w.history_path(1))
    assert raw.startswith(f"Family: {player} (Save 1)\r\n".encode("utf-8")), raw[:40]
    assert raw.decode("utf-8").count(zoe) == 3, "every name is valid UTF-8 with the right text"
    w.kill(1, 0)
    w.report_death_timeflow()
    w.set_villager(2, "Cal", MALE, age=700)
    w.marry(0, 2)
    assert w.last() == ("Marriage 2", remarriage_lines(zoe, 25, FEMALE, "Cal", 35, MALE, "Ben", "died"))
    # a log an earlier build wrote: the names as their stored bytes (the raw Windows-1252 byte); a remarriage is
    # still found in it, and the patcher's reader reads it as the same text
    old = w.fs.read(w.history_path(1)).replace(zoe.encode("utf-8"), stored_zoe)
    assert b"Zo\xeb " in old
    w.fs.write(w.history_path(1), old)
    w.kill(2, 0)
    w.report_death_timeflow()
    w.set_villager(3, "Dan", MALE, age=640)
    w.marry(0, 3)
    tail = w.fs.read(w.history_path(1))[len(old):].decode("utf-8")
    assert f"  Earlier spouse: Cal (died)\r\n  Current spouse of {zoe}: Dan\r\n" in tail, tail
    w.rename(0, stored_renamed)
    tail = w.fs.read(w.history_path(1))[len(old):].decode("utf-8")
    assert f"  Old name: {zoe}\r\n  New name: {renamed}\r\n" in tail, tail
    text = FH.log_text(w.fs.read(w.history_path(1)))
    assert "�" not in text and text.splitlines()[0] == f"Family: {player} (Save 1)"
    h = FH.parse(text)
    assert [(m.head, m.spouse) for m in h.marriages] == [(renamed, "Ben"), (renamed, "Cal"), (renamed, "Dan")], \
        "the reader reads both forms as one name (and the rename names every record by the new name)"
    assert FH.log_bytes(f"  Old name: {zoe}\r\n") == f"  Old name: {zoe}\r\n".encode("utf-8"), \
        "the patcher adds its records in UTF-8, as the DLL writes them"


def scenario_a_missing_names_file_logs_the_stored_name(w: HistoryWorld):
    """No Names file, or one without the name: the log holds the name exactly as the save does (the readers expand
    it from the Names file when they have one)."""
    short = T.encode(N.short_form("Maximilianus Fitzgerald the Third", N.MEMBER_ROOM, {}))
    assert short == b"Maximilianus Fi..."
    w.household((short, FEMALE, 500), ("Ben", MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    assert w.last()[1][0] == "  Name: Maximilianus Fi..."
    assert not any(path.endswith(".ldw.txt") for path in w.fs.files), "no Names file was made"
    w.fs.write(NAMES_FILE.format(slot=1), N.render([N.Entry("Other...", N.MEMBER_ROOM, "Other Name Entirely")]))
    w.set_active(1, 1)
    w.marry(0, 1)
    assert w.last()[1][0] == "  Family member: Maximilianus Fi..."
    damaged = NAMES_FILE.format(slot=1)
    w.fs.write(damaged, b"VF2 Names 1\n\xff\xfe\tdamaged\nMaximilianus Fi...\t18\tMaximilianus Fitzgerald the Third\n")
    w.kill(1, 0)
    w.report_death_timeflow()
    assert "  Current spouse of Maximilianus Fitzgerald the Third: (none)" in w.last()[1], "a damaged line is skipped"
    assert w.fs.guards_intact()


def scenario_a_names_record_with_a_wrong_checksum_is_skipped(w: HistoryWorld):
    """"VF2 Names 2" records carry a CRC-32 (b200names_file.h): the log expands a short form from a record whose
    checksum matches and leaves one whose checksum does not match as the save holds it; a file is read again when a
    short form is not known, so the corrected file is found at the next record."""
    whole = "Maximilianus Fitzgerald the Third"
    short = T.encode(N.short_form(whole, N.MEMBER_ROOM, {}))
    good = N.render([N.Entry(T.decode(short), N.MEMBER_ROOM, whole)])
    head, record = good.split(b"\n")[:2]
    assert head == b"VF2 Names 2" and record.rsplit(b"\t", 1)[1] != b"00000000"
    w.fs.write(NAMES_FILE.format(slot=1), head + b"\n" + record.rsplit(b"\t", 1)[0] + b"\t00000000\n")
    w.household((short, FEMALE, 500), ("Ben", MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    assert w.last()[1][0] == "  Name: Maximilianus Fi...", "a record with a wrong checksum is skipped"
    w.fs.write(NAMES_FILE.format(slot=1), good)
    w.set_active(1, 1)
    w.marry(0, 1)
    assert w.last()[1][0] == f"  Family member: {whole}", "a record whose checksum matches is read"
    assert w.fs.guards_intact()


# ---------------------------------------------------------------------- the other companions' records
def _c(w: HistoryWorld, text: str) -> int:
    """A UTF-8 string in the emulated process."""
    data = text.encode("utf-8") + b"\0"
    p = w.e.alloc(len(data))
    w.e.write(p, data)
    return p


def _w(w: HistoryWorld, text: str) -> int:
    """A UTF-16 string in the emulated process."""
    data = text.encode("utf-16-le") + b"\0\0"
    p = w.e.alloc(len(data))
    w.e.write(p, data)
    return p


def _ints(w: HistoryWorld, values) -> int:
    p = w.e.alloc(4 * len(values))
    for i, v in enumerate(values):
        w.e.w32(p + 4 * i, v)
    return p


def scenario_cheats_and_exact_values_are_logged(w: HistoryWorld):
    """Story / Cheat Upgrades: a cheat is a "Cheat" record (on a family member, or on none: Owned Upgrades); Set exact
    values is a "Values changed" record with only the values that changed, and nothing when none did."""
    founded(w)
    cheat = w.e.dll_export("B200History_Cheat")
    # the executable's VF2StorySetOwned: one record per owned upgrade changed
    w.e.call(cheat, (0xFFFFFFFF, _w(w, "Owned Upgrades"), _w(w, "Deck Expansion: not owned -> owned\n\n")))
    w.e.call(cheat, (0, _w(w, "Make Happy"), 0))
    w.e.call(cheat, (0, 0, _w(w, "nothing")))                       # no cheat named: no record
    rec = w.records()
    assert rec[-2:] == [
        ("Cheat 1", ["  Cheat: Owned Upgrades", "  Detail: Deck Expansion: not owned -> owned", "  Generation: 1"]),
        ("Cheat 2", self_lines("Ana", 25, FEMALE) + ["  Cheat: Make Happy", "  Generation: 1"]),
    ]
    values = w.e.dll_export("B200History_Values")
    w.e.call(values, (1, _w(w, "Set exact values"), _ints(w, (26, 100, 50, 60, 70)), _ints(w, (30, 100, 50, 60, 80))))
    w.e.call(values, (1, _w(w, "Set exact values"), _ints(w, (30, 90, 5, 6, 7)), _ints(w, (30, 90, 5, 6, 7))))
    assert w.last() == ("Values changed 1", ["  Name: Ben", "  Sex: Male", "  Head: 3", "  Body: 4",
                                             "  Old age: 26", "  New age: 30", "  Old Fed: 70", "  New Fed: 80",
                                             "  How: Set exact values", "  Generation: 1"])
    assert [h for h in w.headings() if h.startswith("Values")] == ["Values changed 1"], "nothing changed: no record"


def scenario_add_children_writes_vf1s_arrived_record(w: HistoryWorld):
    """Story / Cheat Upgrades' Add children (the owner's item #12): the executable's VF2StorySpawnChild calls
    B200History_Arrived after the Family Tree took the child. Virtual Families 1's "Arrived" record: Spawn child in house
    is "How: Spawn Child" with "Parents:" (each by their own sex; one parent in the house is listed once), Spawn outside
    child in house is "How: Adopted (Adopt Outside Child)" with none. Nobody in the slot, or another kind: nothing."""
    founded(w)
    arrived = w.e.dll_export("B200History_Arrived")
    e = w.e
    assert not w.status()["installed"]
    e.call(arrived, (0, 1, 0, 1))                                  # the hooks are not in (the world writes them itself)
    e.w32(e.dll_export("B200History_Status") + 4 * 4, 1)

    def child(slot, name, sex, age, place):
        w.set_villager(slot, name, sex, age=age)
        w.write_peep(place, name, sex, slot)
        e.w32(w.record() + S.RECORD_CHILD_COUNT, place - 1)

    child(4, "Zoe", FEMALE, 100, 2)
    e.call(arrived, (4, 1, 0, 1))
    child(5, "Max", MALE, 60, 3)
    e.call(arrived, (5, 1, 1, 1))                                  # Ben alone stands for both parents
    child(6, "Kim", MALE, 260, 4)
    e.call(arrived, (6, 2, 0xFFFFFFFF, 0xFFFFFFFF))
    e.call(arrived, (7, 1, 0, 1))                                  # nobody in slot 7: no record
    e.call(arrived, (6, 3, 0, 1))                                  # no such kind: no record
    parent = lambda label, name: [f"    {label}: {name}", "      Head: 3", "      Body: 4"]
    assert w.records()[-3:] == [
        ("Arrived 1", self_lines("Zoe", 5, FEMALE, "Age at arrival") + ["  How: Spawn Child", "  Parents:"]
         + parent("Mother", "Ana") + parent("Father", "Ben") + ["  Family role: Child", "  Generation: 1"]),
        ("Arrived 2", self_lines("Max", 3, MALE, "Age at arrival") + ["  How: Spawn Child", "  Parents:"]
         + parent("Father", "Ben") + ["  Family role: Child", "  Generation: 1"]),
        ("Arrived 3", self_lines("Kim", 13, MALE, "Age at arrival") + ["  How: Adopted (Adopt Outside Child)",
                                                                       "  Family role: Child", "  Generation: 1"]),
    ]
    assert [h for h in w.headings() if h.startswith("Arrived")] == ["Arrived 1", "Arrived 2", "Arrived 3"]


def scenario_a_refused_spawn_is_a_purchase_refused_record(w: HistoryWorld):
    """Add children's refusals are logged (the main PC on item #12, 2026-12-13: everything is logged): the Story DLL's
    LogSpawnRefusal calls B200History_Purchase kind 1 with the button's English name, the age as typed, a price of 0
    (free) and the refusal in English. One "Purchase refused" record each, and no Arrived record."""
    founded(w)
    e = w.e
    item, detail, how = e.alloc(64), e.alloc(64), e.alloc(128)
    arrived = len([h for h in w.headings() if h.startswith("Arrived")])

    def refused(item_text, detail_text, how_text):
        e.write(item, item_text + b"\0")
        e.write(detail, detail_text + b"\0")
        e.write(how, how_text + b"\0")
        e.call(e.dll_export("B200History_Purchase"), (1, item, 0, 0xFFFFFFFF, detail, 0, 0, how))

    refused(b"Spawn child in house (male)", b"Age typed: 14", b"Enter an age from 2 to 13.")
    refused(b"Spawn outside child in house (female)", b"Age typed: (blank)", b"Enter an age from 2 to 13.")
    refused(b"Spawn child in house (female)", b"Age typed: 5", b"This family already has six children.")
    assert w.records()[-3:] == [
        ("Purchase refused 1", ["  Item: Spawn child in house (male)", "  Age typed: 14", "  Price: $0",
                                "  Charged: nothing", "  Reason: Enter an age from 2 to 13.", "  Generation: 1"]),
        ("Purchase refused 2", ["  Item: Spawn outside child in house (female)", "  Age typed: (blank)",
                                "  Price: $0", "  Charged: nothing", "  Reason: Enter an age from 2 to 13.",
                                "  Generation: 1"]),
        ("Purchase refused 3", ["  Item: Spawn child in house (female)", "  Age typed: 5", "  Price: $0",
                                "  Charged: nothing", "  Reason: This family already has six children.",
                                "  Generation: 1"]),
    ]
    assert len([h for h in w.headings() if h.startswith("Arrived")]) == arrived


def scenario_a_time_warp_is_logged(w: HistoryWorld):
    founded(w)
    warp = w.e.dll_export("B200History_TimeWarp")
    w.e.call(warp, (0b11, 60, 2000, 0))
    w.e.call(warp, (0b01, 60, 2000, 1))
    w.e.call(warp, (0, 60, 2000, 0))                                 # nobody queued: no record
    rec = w.records()
    assert rec[-2:] == [
        ("Time Warp 1", ["  Age added: 3 years (60 age units)", "  Cost: $2000", "  Family members: Ana, Ben",
                         "  Generation: 1"]),
        ("Time Warp 2", ["  Age added: 3 years (60 age units)", "  Cost: $0 (free: Free and Guaranteed Cheats)",
                         "  Family members: Ana", "  Generation: 1"]),
    ]


def scenario_time_warp_and_time_skip_say_what_changed_them(w: HistoryWorld):
    """Area 1 spec (2026-12-11): every Time Warp record says what made it ("Changed by: Time Warp", or "Changed by:
    Choose Time Skip Amount (years X to Y of N)"), and a time skip writes a "Time Skip" record when it starts and when it
    ends, in place of the "Cheat" records it wrote before."""
    founded(w)
    by = w.e.dll_export("B200History_TimeWarpBy")
    skip = w.e.dll_export("B200History_TimeSkip")
    w.e.call(by, (0b11, 60, 2000, 0, _c(w, "Time Warp")))
    w.e.call(skip, (5, 2000, 0, 0))
    w.e.call(by, (0b01, 60, 2000, 0, _c(w, "Choose Time Skip Amount (years 1 to 3 of 5)")))
    w.e.call(by, (0b01, 40, 0, 0, _c(w, "Choose Time Skip Amount (years 4 to 5 of 5)")))
    w.e.call(skip, (5, 0, 5, _c(w, "finished.")))
    w.e.call(skip, (9, 0, 3, _c(w, "stopped early. Another family was loaded.")))
    w.e.call(skip, (0, 0, 0, 0))                                      # no years: no record
    w.e.call(by, (0, 60, 2000, 0, _c(w, "Time Warp")))               # nobody queued: no record
    rec = w.records()
    assert rec[-6:] == [
        ("Time Warp 1", ["  Age added: 3 years (60 age units)", "  Cost: $2000", "  Family members: Ana, Ben",
                         "  Changed by: Time Warp", "  Generation: 1"]),
        ("Time Skip 1", ["  Years asked for: 5", "  Cost: $2000", "  Generation: 1"]),
        ("Time Warp 2", ["  Age added: 3 years (60 age units)", "  Cost: $2000", "  Family members: Ana",
                         "  Changed by: Choose Time Skip Amount (years 1 to 3 of 5)", "  Generation: 1"]),
        ("Time Warp 3", ["  Age added: 2 years (40 age units)", "  Cost: $0", "  Family members: Ana",
                         "  Changed by: Choose Time Skip Amount (years 4 to 5 of 5)", "  Generation: 1"]),
        ("Time Skip 2", ["  Years asked for: 5", "  Years lived: 5", "  Ended: finished.", "  Generation: 1"]),
        ("Time Skip 3", ["  Years asked for: 9", "  Years lived: 3", "  Ended: stopped early. Another family was loaded.",
                         "  Generation: 1"]),
    ], rec[-6:]
    assert [h for h in w.headings() if h.startswith("Time Skip")] == ["Time Skip 1", "Time Skip 2", "Time Skip 3"]


def scenario_all_children_collect_together_is_logged(w: HistoryWorld):
    """All Children Collect Together (the executable's VF2CollectTogetherHandOut): one "Collected Together" record per
    drop that handed out copies, with How: All Children Collect Together; nothing when nobody got one."""
    founded(w)
    collect = w.e.dll_export("B200History_CollectTogether")
    w.e.call(collect, (0, 0x50, 0, 0b10, 0b10, 0))
    w.e.call(collect, (1, 0x63, 2, 0b01, 0, 50))
    w.e.call(collect, (0, 0x50, 0, 0, 0, 0))                          # nobody got one: no record
    rec = w.records()
    assert rec[-2:] == [
        ("Collected Together 1", ["  Dropped on it: Ana", "  Item: collectible 80 (common)",
                                  "  Children who got one: Ben (new in the Collection)",
                                  "  How: All Children Collect Together", "  Generation: 1"]),
        ("Collected Together 2", ["  Dropped on it: Ben", "  Item: collectible 99 (rare)",
                                  "  Children who got one: Ana", "  Duplicates sold for: $50",
                                  "  How: All Children Collect Together", "  Generation: 1"]),
    ]
    assert [h for h in w.headings() if h.startswith("Collected")] == ["Collected Together 1", "Collected Together 2"]


def scenario_added_and_custom_events_name_the_person_and_the_effects(w: HistoryWorld):
    """More Events and Custom Events (B200History_AddedEventEx): the event, the person it happened to, the choice and
    every effect; a player's own Custom Event is a "Custom Event" record with each page's own choice. Pick an Event's
    record after a More Events event names it."""
    founded(w)
    ex = w.e.dll_export("B200History_AddedEventEx")
    w.e.call(ex, (0, _c(w, "A Day at the Beach"), 1, 0, _c(w, "Effect: {name} gains 5 happiness.\n")))
    w.e.call(w.e.dll_export("B200History_PickedEvent"), (500,))
    w.e.call(ex, (1, _c(w, "Subject: A Letter"), -1 & 0xFFFFFFFF, 0xFFFFFFFF, _c(w, "Effect: (no effect)")))
    w.e.call(ex, (2, _c(w, "Ana's Party"), -1 & 0xFFFFFFFF, 0,
                  _c(w, "Page: 1\nChoice: Dance\nEffect: {name} gains 10 happiness.\nPage: 2\nEffect: (no effect)\n")))
    rec = w.records()
    assert rec[-4:] == [
        ("Random Event 1", ["  Popup Event: A Day at the Beach", "  Person: Ana", "  Choice: B",
                            "  Effect: Ana gains 5 happiness.", "  Generation: 1"]),
        ("Pick an Event 1", ["  Cost: $500", "  Popup Event: A Day at the Beach", "  Changed by: Pick an Event",
                             "  Generation: 1"]),
        ("Random Event 2", ["  Email Event: Subject: A Letter", "  Effect: (no effect)", "  Generation: 1"]),
        ("Custom Event 1", ["  Custom Event: Ana's Party", "  Person: Ana", "  Page: 1", "  Choice: Dance",
                            "  Effect: Ana gains 10 happiness.", "  Page: 2", "  Effect: (no effect)",
                            "  Generation: 1"]),
    ]


def _skin_tones(w: HistoryWorld, tones: dict):
    """Skin Tones (vf2skin_b200.dll) stood in for: `tones` household slot -> tone name."""
    names = {}
    numbers = {}
    for k, (slot, name) in enumerate(sorted(tones.items())):
        numbers[slot] = k + 1
        names[k + 1] = _c(w, name)
    w.e.modules["vf2skin_b200.dll"] = 0x6E000000
    w.e.dyn_procs["B200Skin_ToneOf"] = lambda emu: (numbers.get(emu.arg(0), 0) | (9 << 8) if emu.arg(0) in numbers
                                                    else 0xFFFFFFFF, 0)
    w.e.dyn_procs["B200Skin_ToneName"] = lambda emu: (names.get(emu.arg(0), 0), 0)
    w.e.dyn_procs["B200Skin_EventTonesRefused"] = lambda emu: (0, 0)   # no event's conception refused


def scenario_skin_tones_twins_outcome_in_the_records(w: HistoryWorld):
    """Twins with Skin Tones: the Conception record names the Twins and triplets outcome Skin Tones rolled for it (asked
    for the mother while it is under way), and each twin's Birth record names the outcome that gave their tone, under
    their Skin tone line; a single birth names none."""
    founded(w)
    _skin_tones(w, {0: "Copper", 1: "Ivory"})
    asked = []

    def conception_twins(emu):
        asked.append(("conception", emu.arg(0)))
        return 3, 0

    def twins_outcome(emu):
        asked.append(("birth", emu.arg(0)))
        return 2, 0
    w.e.dyn_procs["B200Skin_ConceptionTwins"] = conception_twins
    w.e.dyn_procs["B200Skin_TwinsOutcome"] = twins_outcome
    assert w.impregnate(0, 1, (0, 99)) == 1
    w.deliver(0)
    rec = w.records()
    head, lines = rec[-3]
    assert head == "Conception 1"
    assert lines[lines.index("  Babies Nursing: 2") + 1] == "  Twins and triplets skin tone: Each random", lines
    for _, lines in rec[-2:]:
        assert lines.count("    Twins and triplets skin tone: Each inherits from the parents") == 1, lines
    assert ("conception", 0) in asked and sorted(s for k, s in asked if k == "birth") == sorted(w.spawned)
    asked.clear()
    w.impregnate(0, 1, (99,))
    w.deliver(0)
    assert asked == [] and not any("Twins and triplets" in x for _, ls in w.records()[-2:] for x in ls)


def scenario_skin_tones_event_babies_not_from_their_parents(w: HistoryWorld):
    """The owner: everything is logged. When Skin Tones will give an event's babies no tones from their parents
    (B200Skin_EventTonesRefused, asked for the mother while the game's Impregnate runs), the Conception record says
    why, in plain words, under its Babies line; with nothing refused, no such line."""
    founded(w)
    _skin_tones(w, {0: "Copper", 1: "Ivory"})
    why = {"code": 2}
    asked = []

    def refused(emu):
        asked.append(emu.arg(0))
        return why["code"], 0
    w.e.dyn_procs["B200Skin_EventTonesRefused"] = refused
    words = {1: "Their own, given when first shown, not from their parents (the mother was already expecting when "
                "the event began)",
             2: "Their own, given when first shown, not from their parents (someone else in the house is expecting "
                "too)",
             3: "Not from their parents (a baby already had a skin tone and keeps it; any other gets its own when "
                "first shown)"}
    for code in (2, 1, 3):
        why["code"] = code
        assert w.impregnate(0, 1, (99,)) == 1
        lines = w.records()[-1][1]
        assert lines[lines.index("  Babies Nursing: 1") + 1] == "  Babies' skin tones: " + words[code], lines
        w.deliver(0)
        assert not any("Babies' skin tones" in x for x in w.records()[-1][1]), "the Birth names none"
    assert asked == [0, 0, 0]
    why["code"] = 0
    assert w.impregnate(0, 1, (99,)) == 1
    assert not any("Babies' skin tones" in x for x in w.records()[-1][1])


def scenario_skin_tones_and_last_names_in_the_records(w: HistoryWorld):
    """With Skin Tones, a marriage and a new generation write each person's skin tone (as a birth does); a last name
    Last Names gave is written once, in that person's next record, with where it came from."""
    _skin_tones(w, {0: "Copper", 1: "Ivory"})
    given = w.e.dll_export("B200History_LastNameGiven")
    w.household(("Ana", FEMALE, 500), ("Ben", MALE, 520))
    w.set_active(1, 0)
    w.new_family(0)
    w.set_active(1, 1)
    w.e.call(given, (1, _c(w, "The list of last names")))
    w.marry(0, 1)
    rec = w.records()
    assert rec[-2][1][:6] == self_lines("Ana", 25, FEMALE) + ["  Skin tone: Copper"]
    assert rec[-1] == ("Marriage 1", member("Family member", "Ana", FEMALE, 25) + ["    Skin tone: Copper"]
                       + member("Married", "Ben", MALE, 26) + ["    Skin tone: Ivory",
                                                               "    Last name from: The list of last names",
                                                               "  Current spouse of Ana: Ben", "  Generation: 1"])
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    w.e.call(given, (baby, _c(w, "The father")))
    w.deliver(0)
    lines = w.last()[1]
    assert lines[lines.index("    Body: 4") + 1] == "    Last name from: The father"
    w.e.w32(w.villager(baby) + S.VILLAGER_AGE, 500)
    w.next_generation(baby, 0)
    assert "    Last name from: The father" not in "\n".join(w.last()[1]), "written once"


def scenario_the_father_from_the_log_after_his_looks_changed(w: HistoryWorld):
    """A birth after a load whose father's looks changed since the conception (Change Appearance): the Family Tree's
    record no longer has the head and body the game kept on the mother, but the mother's last Conception record in
    the log names him with them."""
    founded(w)
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    w.load_session_ends()
    w.e.w32(w.villager(1) + S.VILLAGER_HEAD, 8)
    w.e.w32(w.peep(1) + S.PEEP_HEAD, 8)
    w.deliver(0)
    assert w.last() == ("Birth 1", birth_lines(f"Baby {baby}", baby % 2))


def scenario_appearance_changed_is_written_at_the_next_save(w: HistoryWorld):
    """The owner (#13): an "Appearance changed" record is written when the game next saves, as the Virtual Villagers
    patcher's (its Parentage Export holds it until the save: the game keeps the new look in the save only then, so the
    log never runs ahead of the save). It is made at the change (the looks as they were then) and written, in order,
    by the slot's next save, dated then and numbered as written. A save of another slot leaves it waiting; every other
    record is written at once, as before; Start Over drops a waiting one with the rest of the slot's history."""
    founded(w)
    e = w.e
    looks = e.dll_export("B200History_AppearanceChanged")
    e.call(looks, (1, 3, 4, 9, 4, MALE, MALE, _c(w, "Change Appearance")))
    e.call(e.dll_export("B200History_PresentationChanged"), (0, 0, 1, _c(w, "Gender presentation on")))
    w.random_event(0x900, choice=0)                           # written at once
    assert not [h for h in w.headings() if h.startswith("Appearance changed")], "nothing before the save"
    assert w.headings()[-1] == "Random Event 1"
    w.set_clock(13)
    w.save(2)                                                 # another slot's save: still waiting
    assert not [h for h in w.headings() if h.startswith("Appearance changed")]
    w.set_clock(14)
    assert w.save() == 1
    rec = w.records()
    assert [h for h, _ in rec][-2:] == ["Appearance changed 1", "Appearance changed 2"]
    assert rec[-2][1] == ["  Name: Ben", "  Old head: 3", "  Old body: 4", "  New head: 9", "  New body: 4",
                          "  Old sex: Male", "  New sex: Male", "  How: Change Appearance", "  Generation: 1"]
    assert "  Old gender presentation: Own look" in rec[-1][1] and "  Name: Ana" in rec[-1][1]
    assert "[2026-10-25 14:00:00] Appearance changed 1" in w.lines()
    w.set_clock(15)
    w.save()
    assert len([h for h in w.headings() if h.startswith("Appearance changed")]) == 2, "never twice"
    e.call(looks, (1, 9, 4, 3, 4, MALE, MALE, _c(w, "Change Appearance")))
    w.start_over()                                            # the earlier family's history, and its waiting record
    w.set_active(0, 0)                                        # the game's Init emptied the house; its save
    w.set_active(1, 0)
    w.save()
    assert not [h for h in w.headings() if h.startswith("Appearance changed")]


def scenario_the_log_is_read_for_the_other_companions(w: HistoryWorld):
    """Last Names and More Events read the log: every name it holds, a child's parent, a person's spouse; and the father
    of a conception while it is under way (none outside one)."""
    founded(w)
    w.impregnate(0, 1, (99,))
    baby = w.spawned[0]
    w.deliver(0)
    out = w.e.alloc(4096)
    n = w.e.call(w.e.dll_export("B200History_LoggedNames"), (out, 4096))
    assert w.e.read(out, n).decode("utf-8").split("\n")[:-1] == ["Ana", "Ben", f"Baby {baby}"]
    parent = w.e.dll_export("B200History_LoggedParent")
    assert w.e.call(parent, (_c(w, f"Baby {baby}"), _c(w, "Ben"))) == 1
    assert w.e.call(parent, (_c(w, f"Baby {baby}"), _c(w, "Cal"))) == 0
    assert w.e.call(parent, (_c(w, "Ana"), _c(w, "Ben"))) == 0
    spouse = w.e.dll_export("B200History_LoggedSpouse")
    n = w.e.call(spouse, (_c(w, "Ana"), out, 64))
    assert w.e.read(out, n) == b"Ben"
    assert w.e.call(spouse, (_c(w, "Ben"), out, 64)) == 0
    assert s32(w.e.call(w.e.dll_export("B200History_ConceivingFather"), (0,))) == -1


# ====================================================================== Daily changes (the Virtual Villagers patcher's)
DAY = 86_400                       # CGameTime seconds in a game day


def daily_file(slot=1):
    return f"{ROOT}{slot}\\Daily Changes\\Daily Changes.dat"


def daily(w: HistoryWorld, slot=1):
    return [(h, b) for h, b in w.records(slot) if h.startswith("Daily changes ")]


def day_family(w: HistoryWorld):
    """Ana and Ben (health 100), their days begun at a save at 12:00 on game day 100."""
    founded(w)
    w.game_day(100 * DAY + 100)
    w.set_clock(12)
    w.pass_()
    assert w.save() == 1 and w.saves == [1]
    assert w.fs.read(daily_file()) is not None and not daily(w), "the days are kept before any record"


def scenario_daily_changes_one_record_a_game_day(w: HistoryWorld):
    """The first save of a new game day ends the day before: one record for each family member whose health changed
    (Ben's did not: no record); never twice; the next day begins at that save."""
    day_family(w)
    w.set_health(0, 84)
    w.set_clock(13)
    w.pass_()
    w.game_day(100 * DAY + 5000)                              # the same game day: nothing ends
    w.save()
    assert not daily(w)
    w.set_health(0, 80)
    w.pass_()
    w.game_day(101 * DAY + 10)
    w.set_clock(14)
    w.save()
    assert daily(w) == [("Daily changes 1", ["  Name: Ana", "  From: 2026-10-25 12:00:00", "  To: 2026-10-25 14:00:00",
                                             "  Age: 25", "  Sex: Female", "  Head: 3", "  Body: 4",
                                             "  Health: 100 -> 80", "  Changed by: Everyday life",
                                             "  Generation: 1"])]
    assert "[2026-10-25 14:00:00] Daily changes 1" in w.lines()
    w.set_clock(15)
    w.save()
    assert len(daily(w)) == 1, "never twice"
    w.set_health(0, 81)
    w.pass_()
    w.game_day(102 * DAY)
    w.set_clock(16)
    w.save()
    head, body = daily(w)[1]
    assert head == "Daily changes 2" and body[1:3] == ["  From: 2026-10-25 14:00:00", "  To: 2026-10-25 16:00:00"]
    assert "  Health: 80 -> 81" in body


def scenario_daily_changes_sickness_with_its_times(w: HistoryWorld):
    """Became sick and Recovered with the time the physiology pass found each; a symptom ending while an infection
    goes on is no change."""
    day_family(w)
    w.set_clock(12, 30)
    w.set_sick(1, symptom=3)
    w.pass_()
    w.set_clock(13, 15, 5)
    w.set_sick(1, symptom=3, on=False)
    w.set_sick(1, infection=0)                                # still sick: a mild infection
    w.pass_()
    w.set_clock(14)
    w.set_sick(1, infection=0, on=False)
    w.pass_()
    w.game_day(101 * DAY)
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and rec[0][1][0] == "  Name: Ben"
    assert rec[0][1][-4:] == ["  Became sick: 2026-10-25 12:30:00", "  Recovered: 2026-10-25 14:00:00",
                              "  Changed by: Everyday life", "  Generation: 1"]
    assert not [x for x in rec[0][1] if x.startswith("  Health:")]


def scenario_daily_changes_more_than_eight_sickness_changes(w: HistoryWorld):
    day_family(w)
    for k in range(10):
        w.set_clock(12, k + 1)
        w.set_sick(0, on=k % 2 == 0)
        w.pass_()
    w.game_day(101 * DAY)
    w.save()
    body = daily(w)[0][1]
    assert len([x for x in body if x.startswith("  Became sick: ")]) == 4
    assert len([x for x in body if x.startswith("  Recovered: ")]) == 4
    assert "  More sickness changes that day: 2" in body


def scenario_daily_changes_several_game_days_are_one_record(w: HistoryWorld):
    day_family(w)
    w.set_health(1, 70)
    w.pass_()
    w.game_day(104 * DAY + 7)                                 # time away, a Time Warp: four game days at once
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and rec[0][1][2:5] == ["  To: 2026-10-25 12:00:00", "  Game days: 4", "  Age: 26"]


def scenario_daily_changes_a_time_skip_is_one_record(w: HistoryWorld):
    """Choose Time Skip Amount: from its starting "Time Skip" record to its ending one no game day ends; the save
    after it ends them all in one record. A skip a load resumed (its next step's Time Warp record says "Choose Time
    Skip Amount") holds the days again."""
    day_family(w)
    skip = w.e.dll_export("B200History_TimeSkip")
    by = w.e.dll_export("B200History_TimeWarpBy")
    w.e.call(skip, (30, 2000, 0, 0))
    for step in range(1, 4):                                  # its steps cross game days; the saves end none
        w.set_health(0, 100 - step)
        w.pass_()
        w.game_day((100 + step) * DAY + 50)
        w.save()
    assert not daily(w)
    w.e.call(skip, (30, 0, 30, _c(w, "finished.")))
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Game days: 3" in rec[0][1] and "  Health: 100 -> 97" in rec[0][1]
    assert w.load(1) == 1
    w.e.call(by, (0b01, 60, 0, 0, _c(w, "Choose Time Skip Amount (years 4 to 6 of 9)")))
    w.set_health(0, 96)
    w.pass_()
    w.game_day(105 * DAY)
    w.save()
    assert len(daily(w)) == 1


def scenario_daily_changes_leave_out_what_a_features_own_record_says(w: HistoryWorld):
    """Set exact values' "Values changed", a Custom Event's effect lines and a cheat's details each tell their own
    change: the day has the rest (Ana's everyday changes before and after), and Ben none."""
    day_family(w)
    w.set_health(0, 85)                                       # everyday life
    w.pass_()
    w.set_health(0, 50)                                       # Set exact values, with its own record
    w.e.call(w.e.dll_export("B200History_Values"),
             (0, _w(w, "Set exact values"), _ints(w, (25, 85, 50, 60, 70)), _ints(w, (25, 50, 50, 60, 70))))
    w.set_health(0, 48)                                       # everyday life again
    w.pass_()
    w.set_sick(1, symptom=2)                                  # a Custom Event made Ben sick and says so
    w.set_health(1, 60)
    w.e.call(w.e.dll_export("B200History_AddedEventEx"),
             (2, _c(w, "Bad Clams"), 0xFFFFFFFF, 1,
              _c(w, "Effect: {name} gets sick.\nEffect: {name} loses 40 health.")))
    w.pass_()
    w.set_sick(1, symptom=2, on=False)                        # the executable's cheat cured everyone and says so
    w.set_health(1, 100)
    w.e.call(w.e.dll_export("B200History_Cheat"), (0xFFFFFFFF, _w(w, "Cure illnesses"), _w(w, "Ben: cured")))
    w.pass_()
    w.game_day(101 * DAY)
    w.save()
    rec = daily(w)
    assert [b[0] for _h, b in rec] == ["  Name: Ana"], "Ben's changes are all the event's and the cheat's"
    body = rec[0][1]
    assert body[-4:] == ["  Health: 100 -> 85", "  Health: 50 -> 48", "  Changed by: Everyday life",
                         "  Generation: 1"]
    assert not [x for x in body if "sick" in x]


def scenario_daily_changes_someone_gone_and_someone_who_came(w: HistoryWorld):
    """One gone (died and was taken away, left home) gets their record at the next save, as last seen; one who came
    starts their day then."""
    day_family(w)
    w.set_health(1, 70)
    w.pass_()
    w.set_clock(12, 40)
    w.set_active(1, 0)                                        # Ben is no longer in the house
    w.set_villager(2, "Cy", MALE, age=20, health=60)
    w.pass_()
    w.set_clock(13)
    w.save()                                                  # the same game day: only the one gone
    rec = daily(w)
    assert len(rec) == 1
    assert rec[0][1][:4] == ["  Name: Ben", "  From: 2026-10-25 12:00:00", "  To: 2026-10-25 12:40:00 (last seen)",
                             "  Age: 26"]
    assert "  Health: 100 -> 70" in rec[0][1] and not [x for x in rec[0][1] if "Game days" in x]
    w.set_health(2, 66)
    w.pass_()
    w.game_day(101 * DAY)
    w.set_clock(14)
    w.save()
    rec = daily(w)
    assert len(rec) == 2
    assert rec[1][1][:3] == ["  Name: Cy", "  From: 2026-10-25 12:40:00 (arrived)", "  To: 2026-10-25 14:00:00"]
    assert "  Health: 60 -> 66" in rec[1][1]


def scenario_daily_changes_a_load_starts_from_the_last_save(w: HistoryWorld):
    """What an unsaved session changed is not counted; a sickness the first pass after a load finds is "between"
    the last save and then; the file is kept before the records, so a load never writes a day twice."""
    day_family(w)
    w.set_health(0, 40)                                       # never saved: not counted
    w.pass_()
    w.set_health(0, 100)
    assert w.load(1) == 1
    w.set_clock(18)
    w.set_sick(0)                                             # the first pass after the load: the time away
    w.pass_()
    w.set_clock(19)
    w.set_sick(0, on=False)
    w.pass_()
    w.game_day(101 * DAY)
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and not [x for x in rec[0][1] if x.startswith("  Health:")]
    assert "  Became sick: between 2026-10-25 12:00:00 and 2026-10-25 18:00:00" in rec[0][1]
    assert "  Recovered: 2026-10-25 19:00:00" in rec[0][1]
    assert w.load(1) == 1
    w.game_day(101 * DAY + 5)
    w.save()
    assert len(daily(w)) == 1


def scenario_daily_changes_start_over_and_another_slot_begin_again(w: HistoryWorld):
    day_family(w)
    w.set_health(0, 10)
    w.set_slot(2)
    assert w.load(2) == 1                                     # another slot with no file: its days begin at its save
    w.pass_()
    w.game_day(101 * DAY)
    w.save(2)
    assert w.fs.read(daily_file(2)) is not None and not daily(w, 2)
    w.start_over()
    assert w.fs.read(daily_file(2)) is None, "it went with the slot's folder"
    assert w.fs.read(daily_file(1)) is not None
    w.set_active(0, 0)                                        # the game's Init emptied the house; its save
    w.set_active(1, 0)
    w.save(2)
    assert w.fs.read(daily_file(2)) is None, "nobody at home: nothing kept yet"
    assert not [f for f in w.fs.files if f.endswith(".tmp")], "no temporary file left"


def scenario_a_save_slot_of_other_executable_code_leaves_daily_changes_off(w: HistoryWorld):
    """theGameState's Save slot holding other code of the executable's: the log plans without it (no Daily changes
    record), and Family Statistics, which needs it, cannot be planned."""
    vt = w.s("GS_VTABLE")
    w.e.w32(vt + S.GS_SAVE_VSLOT, w.s("GS_LOAD"))
    status, writes = w.test_plan(True)
    assert status == 1 and [(va, len(raw)) for va, raw, d in writes if d] == [(vt + S.GS_LOAD_VSLOT, 4)]
    w.e.call(w.e.dll_export("B200History_TestStatistics"), (1,))
    status, _writes = w.test_plan(True)
    assert status == -1, "Family Statistics needs the Save slot"
    w.e.call(w.e.dll_export("B200History_TestStatistics"), (0,))


def daily_skip_flag(w: HistoryWorld, slot=1):
    """The Daily Changes file's time-skip flag (its header's sixth dword)."""
    return struct.unpack_from("<I", w.fs.read(daily_file(slot)), 20)[0]


def scenario_daily_changes_a_time_skip_survives_a_quit_and_a_load(w: HistoryWorld):
    """The skip is kept in the Daily Changes file the moment it begins: a load of the slot (after a quit, or a crash
    before any save) still ends no day before the skip's next step, nor until its end record."""
    day_family(w)
    w.e.call(w.e.dll_export("B200History_TimeSkip"), (30, 2000, 0, 0))
    assert daily_skip_flag(w) == 1, "written at once, before any save"
    w.set_health(0, 80)
    w.pass_()
    assert w.load(1) == 1                                     # the game quit mid-skip and loaded again
    w.set_health(0, 79)
    w.pass_()
    w.game_day(103 * DAY)                                     # an autosave before the skip's next step
    w.save()
    assert not daily(w) and daily_skip_flag(w) == 1
    w.e.call(w.e.dll_export("B200History_TimeSkip"), (30, 0, 30, _c(w, "finished.")))
    assert daily_skip_flag(w) == 0
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and "  Game days: 3" in rec[0][1] and "  Health: 100 -> 79" in rec[0][1]


def scenario_daily_changes_a_body_in_the_house_is_gone_not_health_0(w: HistoryWorld):
    """VV's daily_day_now leaves out a villager whose health is 0 or less (cod_daily.inc 501): a family member who
    died is gone from the day as last seen alive, even while the body is still in the house."""
    day_family(w)
    w.set_health(1, 30)
    w.pass_()
    w.set_clock(12, 50)
    w.set_health(1, 0)                                        # dead, the body not yet taken away
    w.pass_()
    w.set_clock(13)
    w.save()
    rec = daily(w)
    assert len(rec) == 1 and rec[0][1][0] == "  Name: Ben"
    assert rec[0][1][2] == "  To: 2026-10-25 12:50:00 (last seen)" and "  Health: 100 -> 30" in rec[0][1]
    assert not [x for x in rec[0][1] if x.endswith("-> 0")]
    w.game_day(101 * DAY)
    w.save()
    assert len(daily(w)) == 1, "never again while the body stays"


DAILY = [scenario_daily_changes_one_record_a_game_day, scenario_daily_changes_sickness_with_its_times,
         scenario_daily_changes_more_than_eight_sickness_changes,
         scenario_daily_changes_several_game_days_are_one_record, scenario_daily_changes_a_time_skip_is_one_record,
         scenario_daily_changes_leave_out_what_a_features_own_record_says,
         scenario_daily_changes_someone_gone_and_someone_who_came,
         scenario_daily_changes_a_load_starts_from_the_last_save,
         scenario_daily_changes_start_over_and_another_slot_begin_again,
         scenario_daily_changes_a_time_skip_survives_a_quit_and_a_load,
         scenario_daily_changes_a_body_in_the_house_is_gone_not_health_0]


ALL = [scenario_cheats_and_exact_values_are_logged, scenario_add_children_writes_vf1s_arrived_record,
       scenario_a_refused_spawn_is_a_purchase_refused_record,
       scenario_a_time_warp_is_logged,
       scenario_time_warp_and_time_skip_say_what_changed_them,
       scenario_all_children_collect_together_is_logged,
       scenario_added_and_custom_events_name_the_person_and_the_effects,
       scenario_skin_tones_and_last_names_in_the_records, scenario_the_father_from_the_log_after_his_looks_changed,
       scenario_appearance_changed_is_written_at_the_next_save,
       scenario_the_log_is_read_for_the_other_companions,
       scenario_pick_an_event_names_the_event_it_fired, scenario_purchases_that_did_not_happen_are_logged,
       scenario_staff_last_name_is_logged,
       scenario_whole_names_in_the_log, scenario_names_are_logged_in_utf8,
       scenario_a_missing_names_file_logs_the_stored_name,
       scenario_a_names_record_with_a_wrong_checksum_is_skipped,
       scenario_rename_in_the_details_box, scenario_same_sex_marriage, scenario_a_loss_the_log_never_saw_is_not_guessed,
       scenario_a_namesake_childs_death_is_not_the_divorced_spouses,
       scenario_a_marriage_before_the_generation_began_is_not_an_earlier_spouse,
       scenario_new_family_and_marriage, scenario_conception_and_birth_single, scenario_the_father_after_a_load,
       scenario_twins, scenario_triplets, scenario_a_mixed_birth_says_who_is_identical, scenario_skin_tones_twins_outcome_in_the_records,
       scenario_skin_tones_event_babies_not_from_their_parents, scenario_child_dies,
       scenario_a_mother_who_dies_expecting_loses_the_babies, scenario_spouse_dies_and_remarriage,
       scenario_spouse_with_a_child_dies_and_remarriage, scenario_head_dies_and_the_widow_remarries,
       scenario_a_widowed_spouses_divorce_names_no_dead_family_member, scenario_a_seventh_child_who_dies_is_a_child,
       scenario_a_grandparent_who_dies_is_a_grandparent,
       scenario_remarriage_over_a_dead_spouse_the_log_never_saw, scenario_divorce_and_remarriage,
       scenario_random_events, scenario_random_event_title_is_the_dialogs, scenario_the_choice_is_the_dialogs,
       scenario_children_join_and_leave, scenario_next_generation, scenario_evict_then_new_family_keeps_the_log,
       scenario_start_over_wipes_the_slot, scenario_start_over_keeps_backups_and_pictures_as_vv,
       scenario_start_over_with_nothing_to_keep_says_no_kept_line, scenario_start_over_keeps_one_picture_and_no_backups,
       scenario_start_over_names_a_deeper_backups_folder,
       scenario_new_family_wipes_the_old_one, scenario_backfill_once,
       scenario_a_start_over_stays_in_its_own_slot, scenario_an_eviction_stays_in_its_own_slot,
       scenario_a_start_over_outlives_the_game_being_closed,
       scenario_a_revived_person_who_dies_again_is_logged_again, scenario_the_log_name_for_revive_is_the_whole_name,
       scenario_a_load_with_no_family_writes_nothing, scenario_the_log_rolls_after_2000_records,
       scenario_numbers_continue_across_files, scenario_the_counters_follow_changes_by_others,
       scenario_family_story_end_to_end] + DAILY


# ====================================================================== the setting off
def scenario_setting_off_writes_nothing(w: HistoryWorld):
    """B200History_Startup with FamilyHistory not 1 (the ini off, or no ini: GetPrivateProfileIntW answers the
    default 0): nothing planned, no byte of the game changed, no file written."""
    e = w.e
    seen = []

    def module_name(emu):
        emu.write(emu.arg(1), DLL_PATH.encode("utf-16-le") + b"\0\0")
        return len(DLL_PATH), 12

    def profile(emu):
        seen.append((emu.wstr(emu.arg(0)), emu.wstr(emu.arg(1)), emu.arg(2), emu.wstr(emu.arg(3))))
        return emu.arg(2), 16
    e.imports.update({"GetModuleFileNameW": module_name, "GetPrivateProfileIntW": profile})
    e.call(e.dll_export("B200History_Startup"))
    assert seen == [("Patches", "FamilyHistory", 0, "C:\\Game\\Virtual Families 2 Patcher Files\\vf2history.ini")]
    st = w.status()
    assert st["requested"] == 0 and st["installed"] == 0 and st["writeMask"] == 0
    assert w.changed_code() == set()
    assert w.e.r32(w.s("GS_VTABLE") + S.GS_LOAD_VSLOT) == w.s("GS_LOAD")
    status, writes = w.test_plan(False)
    assert (status, writes) == (0, [])
    assert w.fs.files == {}


def scenario_setting_on_installs_everything(w: HistoryWorld):
    e = w.e

    def module_name(emu):
        emu.write(emu.arg(1), DLL_PATH.encode("utf-16-le") + b"\0\0")
        return len(DLL_PATH), 12
    # FamilyHistory=1; Family Statistics' own switch (vf2stats.ini) is off here: its DLL is not loaded; so is Check
    # logs automatically's (vf2checklogs.ini; scenario_check_logs_automatically_starts_the_close_check) and Random
    # Events Scale With Money's (vf2moneyevents.ini)
    off = ("FamilyStatistics", "Automatic", "EventsScaleWithMoney")
    e.imports.update({"GetModuleFileNameW": module_name,
                      "GetPrivateProfileIntW": lambda emu: (0 if emu.wstr(emu.arg(1)) in off else 1, 16)})
    e.call(e.dll_export("B200History_Startup"))
    st = w.status()
    assert st["requested"] == 1 and st["resolved"] == 1 and st["installed"] == 1
    n = len(S.CALL_HOOKS) + len(S.ENTRY_HOOKS) + 2          # and theGameState's Load and Save slots
    assert st["writeMask"] == (1 << n) - 1
    sites = [w.s(name) for name in S.CALL_HOOKS] + [w.s(name) for name in S.ENTRY_HOOKS]
    changed = w.changed_code()
    assert changed <= {a + k for a in sites for k in range(5)}, "nothing but the planned calls and the entry jmp"
    for name in S.CALL_HOOKS:          # each call now reaches the DLL
        at = w.s(name)
        assert w.e.read(at, 1) == b"\xE8" and DLL_BASE <= w.call_target(at) < DLL_BASE + 0x100000, name
    entry = w.s("V_IMPREGNATE")
    assert w.e.read(entry, 1) == b"\xE9"
    assert DLL_BASE <= (entry + 5 + w.e.r32(entry + 1)) & 0xFFFFFFFF < DLL_BASE + 0x100000
    assert DLL_BASE <= w.e.r32(w.s("GS_VTABLE") + S.GS_LOAD_VSLOT) < DLL_BASE + 0x100000
    assert DLL_BASE <= w.e.r32(w.s("GS_VTABLE") + S.GS_SAVE_VSLOT) < DLL_BASE + 0x100000, "Save: the Daily changes"


def scenario_statistics_on_without_its_dll_installs_the_log_alone(w: HistoryWorld):
    """vf2stats.ini says FamilyStatistics=1 but vf2stats_b200.dll cannot be loaded: the Family History installs as
    always (the Save slot chained for the Daily changes record, as without Family Statistics) and nothing of Family
    Statistics is installed: a save hands nothing over."""
    e = w.e
    asked = []

    def module_name(emu):
        emu.write(emu.arg(1), DLL_PATH.encode("utf-16-le") + b"\0\0")
        return len(DLL_PATH), 12

    def load_library(emu):
        asked.append(emu.wstr(emu.arg(0)))
        return 0, 4
    e.imports.update({"GetModuleFileNameW": module_name,
                      "GetPrivateProfileIntW": lambda emu: (0 if emu.wstr(emu.arg(1)) == "Automatic" else 1, 16),
                      "LoadLibraryW": load_library})
    e.call(e.dll_export("B200History_Startup"))
    st = w.status()
    assert st["installed"] == 1 and asked and asked[0].endswith("vf2stats_b200.dll")
    assert DLL_BASE <= w.e.r32(w.s("GS_VTABLE") + S.GS_SAVE_VSLOT) < DLL_BASE + 0x100000
    saves = w.e.r32(w.e.dll_export("B200History_StatisticsSaves"))
    w.game_day(100 * DAY)
    assert w.save() == 1 and w.e.r32(w.e.dll_export("B200History_StatisticsSaves")) == saves, "nothing handed over"


# ====================================================================== Check logs automatically
CLOSE_PYTHON = "C:\\Python\\pythonw.exe"
CLOSE_PATCHER = "C:\\Patcher\\Virtual Families 2 Fun Patcher"


def _close_check(w: HistoryWorld, automatic: int, files: tuple[str, ...], history: int = 1):
    """B200History_Startup with vf2checklogs.ini saying Automatic=`automatic`: what it starts, its handles let go,
    and B200History_CloseCheck."""
    e = w.e
    started, closed, asked = [], [], []

    def module_name(emu):
        emu.write(emu.arg(1), DLL_PATH.encode("utf-16-le") + b"\0\0")
        return len(DLL_PATH), 12

    def profile(emu):
        key = emu.wstr(emu.arg(1))
        asked.append((emu.wstr(emu.arg(0)), key, emu.wstr(emu.arg(3))))
        if key == "Automatic":
            return automatic, 16
        return (0 if key in ("FamilyStatistics", "EventsScaleWithMoney") else history), 16

    def text(emu):
        value = {"Python": CLOSE_PYTHON, "Patcher": CLOSE_PATCHER}.get(emu.wstr(emu.arg(1)), "")
        emu.write(emu.arg(3), (value + "\0").encode("utf-16-le"))
        return len(value), 24

    def create(emu):
        started.append((emu.wstr(emu.arg(0)), emu.wstr(emu.arg(1)), emu.arg(5), emu.wstr(emu.arg(7))))
        e.w32(emu.arg(9), 0x111)
        e.w32(emu.arg(9) + 4, 0x222)
        return 1, 40

    close = e.imports.get("CloseHandle")

    def close_handle(emu):
        if emu.arg(0) in (0x111, 0x222):
            closed.append(emu.arg(0))
            return 1, 4
        return close(emu) if close else (1, 4)
    e.imports.update({"GetModuleFileNameW": module_name, "GetPrivateProfileIntW": profile,
                      "GetPrivateProfileStringW": text, "CreateProcessW": create, "CloseHandle": close_handle,
                      "GetFileAttributesW": lambda emu: (0x20 if emu.wstr(emu.arg(0)) in files else 0xFFFFFFFF, 4),
                      "GetCurrentProcessId": lambda emu: (4321, 0)})
    e.call(e.dll_export("B200History_Startup"))
    return started, closed, asked, e.r32(e.dll_export("B200History_CloseCheck"))


def scenario_check_logs_automatically_starts_the_close_check(w: HistoryWorld):
    """vf2checklogs.ini says Automatic=1 and names a Python and a patcher folder that are there: the close-time check
    (vf2_close_check.py) is started once with the game's process id and executable, both handles let go."""
    started, closed, asked, state = _close_check(w, 1, (CLOSE_PYTHON, CLOSE_PATCHER + "\\vf2_close_check.py"))
    assert w.status()["installed"] == 1 and state == 1
    assert ("CheckLogs", "Automatic", "C:\\Game\\Virtual Families 2 Patcher Files\\vf2checklogs.ini") in asked
    assert started == [(CLOSE_PYTHON, f'"{CLOSE_PYTHON}" "{CLOSE_PATCHER}\\vf2_close_check.py" --pid 4321 --exe '
                                      f'"{DLL_PATH}"', 0x08000000 | 0x00000200, CLOSE_PATCHER)]
    assert sorted(closed) == [0x111, 0x222]


def scenario_check_logs_off_or_moved_starts_nothing(w: HistoryWorld):
    started, _closed, _asked, state = _close_check(w, 0, (CLOSE_PYTHON, CLOSE_PATCHER + "\\vf2_close_check.py"))
    assert w.status()["installed"] == 1 and not started and state == 0


def scenario_check_logs_with_the_patcher_moved_starts_nothing(w: HistoryWorld):
    started, _closed, _asked, state = _close_check(w, 1, (CLOSE_PYTHON,))
    assert w.status()["installed"] == 1 and not started and state == 2


def scenario_check_logs_needs_the_family_history_log(w: HistoryWorld):
    started, _closed, asked, state = _close_check(w, 1, (CLOSE_PYTHON, CLOSE_PATCHER + "\\vf2_close_check.py"),
                                                  history=0)
    assert w.status()["installed"] == 0 and not started and state == 0
    assert not [a for a in asked if a[0] == "CheckLogs"]


OFF = [scenario_setting_off_writes_nothing, scenario_setting_on_installs_everything,
       scenario_a_save_slot_of_other_executable_code_leaves_daily_changes_off,
       scenario_statistics_on_without_its_dll_installs_the_log_alone,
       scenario_check_logs_automatically_starts_the_close_check, scenario_check_logs_off_or_moved_starts_nothing,
       scenario_check_logs_with_the_patcher_moved_starts_nothing, scenario_check_logs_needs_the_family_history_log]


# ====================================================================== the executable's own loader
EXE_PATH = "C:\\Game\\Virtual Families 2 - B204.exe"
TIME_DLL_PATH = "C:\\Game\\Virtual Families 2 Patcher Files\\vf2time_b200.dll"
KIDS_DLL_PATH = "C:\\Game\\Virtual Families 2 Patcher Files\\vf2kids_b200.dll"


def section_va(exe_path, name):
    import pefile
    pe = pefile.PE(str(exe_path), fast_load=True)
    found = [pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress for s in pe.sections if s.Name.rstrip(b"\0") == name]
    assert len(found) == 1, f"the executable has no {name!r} section"
    return found[0]


def run_loader(exe, dll, delta, history_flag, ini, time_flag=0, kids_flag=0, dll_present=True):
    """Run the executable's REAL loader wrapper (theGame::Init's first call) with this DLL as the one it loads
    for the Family History log; the Time Controls and Up to 28 Children DLLs are absent. history_flag None
    leaves the .vf2hist byte the executable file has. Returns (world, wrapper result, calls log)."""
    import b200_time_scenarios as T
    w = HistoryWorld(exe, dll, delta, install=False)
    e = w.e
    _flag, _call, wrapper = T.loader_sites(exe)
    log = []
    if history_flag is not None:
        e.write(section_va(exe, b".vf2hist") + delta, bytes([history_flag]))
    e.write(section_va(exe, b".vf2time") + delta, bytes([time_flag]))
    e.write(section_va(exe, b".vf2kids") + delta, bytes([kids_flag]))

    def wide(addr, text):
        e.write(addr, text.encode("utf-16-le") + b"\0\0")
        return len(text)

    def exe_get_module_file_name(emu):
        log.append("exe:GetModuleFileNameW")
        return wide(emu.arg(1), EXE_PATH), 12

    def exe_load_library(emu):
        path = emu.wstr(emu.arg(0))
        log.append("exe:LoadLibraryW " + path)
        return (DLL_BASE if path == DLL_PATH and dll_present else 0), 4

    def exe_get_proc(emu):
        name = emu.cstr(emu.arg(1))
        log.append("exe:GetProcAddress " + name)
        return (emu.dll_export("B200History_Startup") if name == "B200History_Startup" else 0), 8
    e.bind_exe_imports({"GetModuleFileNameW": exe_get_module_file_name, "LoadLibraryW": exe_load_library,
                        "GetProcAddress": exe_get_proc})

    def dll_get_module_file_name(emu):
        log.append("dll:GetModuleFileNameW")
        return wide(emu.arg(1), DLL_PATH), 12

    def dll_get_ini(emu):
        log.append("dll:GetPrivateProfileIntW " + emu.wstr(emu.arg(0)) + " " + emu.wstr(emu.arg(1)) + " "
                   + emu.wstr(emu.arg(3)))
        # vf2stats.ini and vf2checklogs.ini (Check logs automatically, #590) are not placed here: their switches
        # answer 0, so the DLL never goes on to read the Python and patcher paths
        return (0 if emu.wstr(emu.arg(1)) in ("FamilyStatistics", "EventsScaleWithMoney", "Automatic") else ini), 16
    e.imports.update({"GetModuleFileNameW": dll_get_module_file_name, "GetPrivateProfileIntW": dll_get_ini})
    w.code_before = w._code()
    e.call(e.dll_export("B200History_TestSetModule"), (DLL_BASE,))
    result = e.call(wrapper + delta, ())
    return w, result, log


def scenario_loader_cases(exe, dll, delta):
    """The dormant loader: byte 0 never loads the DLL; byte 1 loads it (after the Time Controls and Up to 28
    Children DLLs); the DLL installs only when its ini says 1, and then exactly its planned writes are made."""
    for flag, ini, time_flag, kids_flag, present, installs in (
            (0, 1, 0, 0, True, False), (1, 0, 0, 0, True, False), (1, 1, 0, 0, False, False),
            (1, 1, 0, 0, True, True), (1, 1, 1, 1, True, True), (0, 1, 1, 1, True, False)):
        w, result, log = run_loader(exe, dll, delta, flag, ini, time_flag, kids_flag, present)
        assert result == w.state, "the wrapper must return theGameState::Get()'s result"
        loads = [x for x in log if x.startswith("exe:LoadLibraryW")]
        expect = ([f"exe:LoadLibraryW {TIME_DLL_PATH}"] if time_flag else []) + \
                 ([f"exe:LoadLibraryW {KIDS_DLL_PATH}"] if kids_flag else []) + \
                 ([f"exe:LoadLibraryW {DLL_PATH}"] if flag else [])
        assert loads == expect, (flag, ini, time_flag, kids_flag, log)
        changed = w.changed_code()
        st = w.status()
        if not installs:
            assert not changed, (flag, ini, present, len(changed))
            assert st["installed"] == 0
            if flag and present:
                assert st["requested"] == (1 if ini else 0)
                assert [x for x in log if x.startswith("dll:GetPrivateProfileIntW")] == [
                    "dll:GetPrivateProfileIntW Patches FamilyHistory "
                    "C:\\Game\\Virtual Families 2 Patcher Files\\vf2history.ini"] + ([
                    "dll:GetPrivateProfileIntW Patches FamilyStatistics "     # Family Statistics' own switch
                    "C:\\Game\\Virtual Families 2 Patcher Files\\vf2stats.ini"] if ini else [])
            continue
        assert st["requested"] == 1 and st["resolved"] == 1 and st["installed"] == 1
        sites = [w.s(name) for name in S.CALL_HOOKS] + [w.s(name) for name in S.ENTRY_HOOKS]
        assert changed <= {a + k for a in sites for k in range(5)}
        for name in S.CALL_HOOKS:
            assert DLL_BASE <= w.call_target(w.s(name)) < DLL_BASE + 0x100000, name
        # and it works: a new family is logged
        w.household(("Ana", FEMALE, 500))
        w.new_family(0)
        assert w.headings() == ["Generation 1"]
    # the wrapper twice: the DLL is loaded once
    import b200_time_scenarios as T
    w, result, log = run_loader(exe, dll, delta, 1, 1)
    again = w.e.call(T.loader_sites(exe)[2] + delta, ())
    assert again == w.state
    assert len([x for x in log if x.startswith("exe:LoadLibraryW")]) == 1
