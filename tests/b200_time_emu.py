"""A small x86-32 emulation harness (unicorn) for the B200 Time Controls DLL.

It maps the REAL B200 core executable (relocated by an arbitrary delta, as
Windows would with ASLR) and the REAL compiled test DLL into one address space,
points the DLL's imports at Python seams, and runs genuine game and DLL code:

  * game code that runs for real: CGameTime::SetSpeed, CVillagerBio::IncrementAge,
    AllVillagersTimeflowUpkeep (all 30 villagers), the Space-key pause toggle,
    theOptionsDialog constructor tail (up to its `ret 8`), theGameState::Get,
    the Evict font getter, SetChecked;
  * the DLL's own compiled code (B200Time_TestPlan, the constructor stub, the
    HandleMessage detour, the aging wrapper, the Save and Load wrappers, the
    dialog procedure);
  * seams (recorded, never real): the game's allocator, graphics manager,
    ldwButton constructor and SetText, AddControl, the real-time clock readers,
    theGameState::Save/Load bodies, the original HandleMessage body, and the
    Win32 imports of the DLL.

Nothing here starts the game, and nothing writes the executable on disk.
"""
from __future__ import annotations

import faulthandler
import struct
import weakref
from pathlib import Path

import pefile
from unicorn import (UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED,
                     UC_HOOK_MEM_FETCH_UNMAPPED, UC_MODE_32, Uc, UcError)
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
                               UC_X86_REG_EDX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
                               UC_X86_REG_FS, UC_X86_REG_GDTR, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_ES, UC_X86_REG_SS, UC_X86_REG_GS)

# unicorn commits guest memory lazily through first-chance access violations that it handles itself;
# faulthandler would print a stack for each one.
faulthandler.disable()

LINK_BASE = 0x400000
DLL_BASE = 0x30000000
HEAP_BASE = 0x40000000
HEAP_SIZE = 0x1000000
STACK_BASE = 0x50000000
STACK_SIZE = 0x100000
TEB_BASE = 0x60000000
THUNK_BASE = 0x70000000
GDT_BASE = 0x71000000
SENTINEL = 0x70001000
PAGE = 0x1000


class EmuError(RuntimeError):
    pass


def u32(data: bytes, off: int = 0) -> int:
    return struct.unpack_from("<I", data, off)[0]


# Every Emu not yet closed (weakly held). The unicorn engine is freed only when its Uc is garbage collected, and
# the Uc and this object hold each other through the hook callbacks (Uc._callbacks -> the ctypes thunk -> a closure
# over the Uc, and the bound methods/closures over this Emu): a reference cycle that only the cyclic collector
# breaks. The collector counts Python objects, not the engine's native memory (the mapped executable, the 16 MB
# heap, the translated code), so a loop that makes thousands of worlds (the mutation test: every scenario, twice,
# for every mutant) kept tens of gigabytes alive. close() / close_since() free them at once.
LIVE: "weakref.WeakSet[Emu]" = weakref.WeakSet()


def close_since(before) -> int:
    """Close every Emu made since `before` (a set of the Emus that were live then); return how many."""
    made = [e for e in list(LIVE) if e not in before]
    for e in made:
        e.close()
    return len(made)


ERROR_FILE_NOT_FOUND = 2


def find_first_file_seams(lookup, set_error, written=None) -> dict:
    """FindFirstFileA / FindClose over an in-memory file system, for the exact-path questions of the one native
    router (runtime/native/common/save_layout.h): what is at a path, when it was written, whether it is a link.
    lookup(path) -> "file", "folder", "link" (a junction: a folder whose reparse tag is a name surrogate) or None;
    set_error(code) sets GetLastError's next answer; written(path) -> the FILETIME (100 ns ticks) it was last written
    (0 when not given). A pattern ("*", "?") is never asked by the router: it raises."""
    def find_first(e):
        path, out = e.cstr(e.arg(0)), e.arg(1)
        if "*" in path or "?" in path:
            raise EmuError(f"FindFirstFileA was asked a pattern: {path}")
        what = lookup(path)
        if what is None:
            set_error(ERROR_FILE_NOT_FOUND)
            return 0xFFFFFFFF, 8
        data = bytearray(318)                                         # WIN32_FIND_DATAA
        struct.pack_into("<I", data, 0, {"file": 0x80, "folder": 0x10, "link": 0x410}[what])
        struct.pack_into("<Q", data, 20, written(path) if written else 0)        # ftLastWriteTime
        if what == "link":
            struct.pack_into("<I", data, 36, 0xA0000003)                       # IO_REPARSE_TAG_MOUNT_POINT
        name = path.replace("/", "\\").rsplit("\\", 1)[-1].encode("latin-1", "replace")[:259]
        data[44:44 + len(name)] = name
        e.write(out, bytes(data))
        return 0x7F00, 8

    return {"FindFirstFileA": find_first, "FindClose": lambda e: (1, 4)}


# ---- long paths (runtime/native/common/long_path.h): how every world answers a path past MAX_PATH
ERROR_FILENAME_EXCED_RANGE = 206
MAX_PATH = 260
# An ANSI file call fails on a path this long or longer (MAX_PATH with its nul; CreateDirectoryA: MAX_PATH - 12), as
# Windows' own does without long-path awareness: ERROR_FILENAME_EXCED_RANGE, nothing written.
ANSI_PATH_LIMITS = {"CreateFileA": MAX_PATH, "MoveFileExA": MAX_PATH, "DeleteFileA": MAX_PATH,
                    "GetFileAttributesA": MAX_PATH, "GetFileAttributesExA": MAX_PATH,
                    "CreateDirectoryA": MAX_PATH - 12, "FindFirstFileA": MAX_PATH}
ANSI_PATH_ARGS = {"CreateFileA": (0,), "MoveFileExA": (0, 1), "DeleteFileA": (0,), "GetFileAttributesA": (0,),
                  "GetFileAttributesExA": (0,),
                  "CreateDirectoryA": (0,), "FindFirstFileA": (0,)}
ANSI_FAILURE = {"CreateFileA": (0xFFFFFFFF, 28), "MoveFileExA": (0, 12), "DeleteFileA": (0, 4),
                "GetFileAttributesA": (0xFFFFFFFF, 4), "GetFileAttributesExA": (0, 12),
                "CreateDirectoryA": (0, 8), "FindFirstFileA": (0xFFFFFFFF, 8)}
# The wide twin of each: the ANSI seam it is answered by, and its path arguments.
WIDE_FILE_SEAMS = {"CreateFileW": ("CreateFileA", (0,)), "MoveFileExW": ("MoveFileExA", (0, 1)),
                   "DeleteFileW": ("DeleteFileA", (0,)), "GetFileAttributesW": ("GetFileAttributesA", (0,)),
                   "GetFileAttributesExW": ("GetFileAttributesExA", (0,)),
                   "CreateDirectoryW": ("CreateDirectoryA", (0,)), "FindFirstFileW": ("FindFirstFileA", (0,))}


def deep_folder(base: str, length: int = 200) -> str:
    """`base` made `length` characters long by folders of at most 50 characters: a deep save folder, where the game's
    own save path ("<folder>\\Virtual Families 2<n>.ldw") stays under MAX_PATH but the patcher's files beside it (its
    "Virtual Families 2 Patcher Data" and "Virtual Families 2 Patcher\\Save <S>" files) are past it."""
    out = base.rstrip("\\")
    k = 0
    while len(out) < length:
        k += 1
        room = min(50, length - len(out) - 1)
        out += "\\" + (f"Deep {k} " + "d" * 50)[:max(room, 1)]
    return out


def long_form_plain(path: str) -> str:
    """A wide "\\\\?\\" long form (long_path.h vf2_long_form) as the plain path a world's file system holds."""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\" + path[7:]
    if not path.startswith("\\\\?\\"):
        raise EmuError(f"a path past MAX_PATH not in its long form: {path}")
    return path[4:]


def _multi_byte_to_wide(e):
    """MultiByteToWideChar(CP_ACP, 0, text, n, out, room): a save folder's path (the stand-in's code page is Latin-1,
    as the game's ANSI paths are cp1252 here)."""
    code_page, text, n, out, room = e.arg(0), e.arg(2), struct.unpack("<i", struct.pack("<I", e.arg(3)))[0], e.arg(4), \
        e.arg(5)
    if code_page != 0:
        raise EmuError(f"MultiByteToWideChar of code page {code_page}: only CP_ACP is stood in for here")
    raw = e.read(text, n) if n >= 0 else e.cstr(text).encode("latin-1") + b"\0"
    wide = raw.decode("latin-1").encode("utf-16-le")
    if room == 0:
        return len(wide) // 2, 24
    if len(wide) // 2 > room:
        e.pending_error = 122                          # ERROR_INSUFFICIENT_BUFFER
        return 0, 24
    e.write(out, wide)
    return len(wide) // 2, 24


def last_log(e, export: str):
    """The last log line an emulator test build asked for (its B200<X>_TestLastLog: the format, its two numbers and its
    text), as the DLL's Log() writes it; None when none was."""
    out = e.alloc(16)
    e.call(e.dll_export(export), (out,))
    fmt, a, b, text = (e.r32(out + 4 * i) for i in range(4))
    if not fmt:
        return None
    s, numbers, line, i = e.cstr(fmt), [a, b], "", 0
    while i < len(s):
        if s.startswith("%u", i):
            line += str(numbers.pop(0))
            i += 2
        elif s.startswith("%s", i):
            line += e.cstr(text) if text else ""
            i += 2
        else:
            line += s[i]
            i += 1
    return line


def _get_full_path_name(e):
    """GetFullPathNameW(path, room, out, part): Windows' own answer (a string operation: "." and ".." taken out, a
    name's trailing dots and spaces dropped), as long_path.h's long form asks it of a whole path."""
    import ctypes
    path, room, out, part = e.wstr(e.arg(0)), e.arg(1), e.arg(2), e.arg(3)
    if part:
        raise EmuError("GetFullPathNameW asked for the file part: long_path.h never does")
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetFullPathNameW(path, 32768, buf, None)
    if n == 0:
        e.pending_error = ctypes.windll.kernel32.GetLastError()
        return 0, 16
    if n + 1 > room:
        return n + 1, 16                               # the room it needs, the nul included
    e.write(out, buf.value.encode("utf-16-le") + b"\0\0")
    return n, 16


class Emu:
    # (a subclass with its own __init__ answers long paths too: long_path.h's defaults)
    pending_error = None
    long_scratch = None

    def __init__(self, exe_path, dll_path, delta: int = 0):
        LIVE.add(self)
        self.delta = delta
        self.base = LINK_BASE + delta
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.heap_next = HEAP_BASE
        self.calls = []            # (name, args...) log of every seam hit
        self.seams = {}            # live address -> python callable(emu) -> (eax, pop_bytes) | None
        self.thunks = {}           # thunk address -> import name
        self.imports = {}          # import name -> python callable(emu) -> (eax, pop_bytes)
        self.pending_error = None  # what the next GetLastError answers (a refused long ANSI path, SetLastError)
        self.long_calls = []       # (wide name, the plain path(s)) of every long-form file call (long_path.h)
        self.too_long = []         # (ANSI name, path) of every ANSI file call refused for a path past its limit
        self.long_scratch = None
        self.exe = pefile.PE(str(exe_path))
        self.dll = pefile.PE(str(dll_path))
        self._map_all()
        self.uc.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED | UC_HOOK_MEM_FETCH_UNMAPPED,
                         self._unmapped)
        self.uc.hook_add(UC_HOOK_CODE, self._thunk_hook, begin=THUNK_BASE, end=THUNK_BASE + 0x1FFF)
        self.sp_top = STACK_BASE + STACK_SIZE - 0x1000
        self.sdl_module = 0           # what GetModuleHandleW(L"SDL2.dll") answers
        self.active_window = 0x1234
        self.messagebox_answer = 6    # IDYES
        self.status_text = None       # the last SetDlgItemTextW string
        self.dialogs = []             # (template address, owner, dialog proc) of every DialogBoxIndirectParamW
        self.dialog_answers = []      # what the next DialogBoxIndirectParamW calls return (then 0)
        self.ended = []               # the result of every EndDialog
        self.tick = 0                 # what GetTickCount answers (milliseconds)
        self.dlg_int = (0, False)     # what GetDlgItemInt answers: (number, translated)
        self.imports.update({
            "GetModuleHandleW": self._imp_get_module_handle,
            "LoadLibraryExW": lambda emu: (0, 12),          # icu.dll (UAX #14 line breaking): not found, the built-in table
            "GetActiveWindow": lambda emu: (emu.active_window, 0),
            "DialogBoxIndirectParamW": self._imp_dialog,
            "SetDlgItemTextW": self._imp_set_text,
            "MessageBoxW": self._imp_message_box,
            "EndDialog": self._imp_end_dialog,
            "GetTickCount": lambda emu: (emu.tick & 0xFFFFFFFF, 0),
            "GetDlgItemInt": self._imp_get_dlg_item_int,
            "GetProcAddress": self._imp_get_proc_address,
            "SetTimer": self._imp_set_timer,
            "KillTimer": self._imp_kill_timer,
            # the years box (VF1's and VV's: a 2-character box holding 1, focused and selected)
            "SendDlgItemMessageW": self._imp_send_dlg_item_message,
            "SetDlgItemInt": self._imp_set_dlg_item_int,
            "GetDlgItem": lambda emu: (0x9000 + (emu.arg(1) & 0xFFFF), 8),
            "SetFocus": self._imp_set_focus,
            # both scroll bars (runtime/native/shared/scroll_both.h): the emulated dialog is no real window, so its
            # GetPropW says the bars are already attached and scroll_both_attach returns at once (the bars on real
            # windows are the header's own tests and the live check)
            "GetPropW": lambda emu: (1, 8),
            # the time skip's file: an in-memory file system (self.files), never the disk
            "CreateFileA": self._imp_create_file,
            "ReadFile": self._imp_read_file,
            "WriteFile": self._imp_write_file,
            "CloseHandle": self._imp_close_handle,
            "MoveFileExA": self._imp_move_file,
            "DeleteFileA": self._imp_delete_file,
            "CreateDirectoryA": self._imp_create_directory,
            # the one native router's questions (common/save_layout.h) over the same in-memory folder
            **find_first_file_seams(self._find_lookup, self._set_last_error),
            "GetLastError": lambda emu: (self.last_error, 0),
        })
        self.last_error = 0
        self.files = {}               # path -> bytes: the files the DLL wrote (and the tests put there)
        self.folders = set()          # the folders it made
        self.handles = {}             # handle -> [path, mode "r"/"w", read position, bytes written]
        self.fail_writes = False      # WriteFile writes nothing (a full disk)
        self.dlg_messages = []        # (control id, message, wparam, lparam) of every SendDlgItemMessageW
        self.dlg_ints = []            # (control id, value) of every SetDlgItemInt
        self.focus = []               # every SetFocus window
        self.timers = {}              # id -> TIMERPROC of every live SetTimer (the tests call them as the game's loop would)
        # ISOLATION_AWARE_ENABLED makes the DLL wrap each user32 call in its own activation context
        # (CreateActCtxW / ActivateActCtx / DeactivateActCtx / ReleaseActCtx, found through GetProcAddress).
        self.dyn_procs = {
            "CreateActCtxW": lambda emu: (0x55, 4),
            "ActivateActCtx": self._imp_activate,
            "DeactivateActCtx": lambda emu: (1, 8),
            "ReleaseActCtx": lambda emu: (0, 4),
        }
        self.activations = 0
        self.modules = {}             # lower-case module name -> what GetModuleHandleW answers (a stood-in companion)
        # exports a stood-in companion may lack (an older Family History DLL): GetProcAddress answers NULL unless a
        # test puts them in dyn_procs
        self.absent_procs = {"B200History_TimeWarpBy", "B200History_TimeSkip"}

    def close(self):
        """Free the unicorn engine and the parsed images now (see LIVE). The Emu is unusable afterwards: self.uc is
        None, so a late use raises AttributeError instead of touching a closed engine."""
        LIVE.discard(self)
        uc, self.uc = self.__dict__.get("uc"), None
        if uc is not None:
            finalizer = getattr(uc, "_Uc__finalizer", None)    # unicorn 2: weakref.finalize(uc, uc_close, handle)
            if finalizer is not None:
                finalizer()                                    # uc_close, once; the later collection does nothing
            for name in ("_callbacks", "_mmio_callbacks"):
                getattr(uc, name, {}).clear()                   # the thunks and the closures over the Uc
        for name in ("exe", "dll"):
            pe = self.__dict__.pop(name, None)
            if pe is not None:
                pe.close()
        for name in ("seams", "imports", "dyn_procs", "thunks", "files", "handles", "timers"):
            v = self.__dict__.get(name)
            if isinstance(v, dict):
                v.clear()
        self.calls = []

    # ------------------------------------------------------------------ mapping
    def _map_image(self, pe, base, delta):
        size = (pe.OPTIONAL_HEADER.SizeOfImage + PAGE - 1) & ~(PAGE - 1)
        self.uc.mem_map(base, size)
        raw = pe.__data__
        self.uc.mem_write(base, bytes(raw[:pe.OPTIONAL_HEADER.SizeOfHeaders]))
        for s in pe.sections:
            data = bytes(raw[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData])
            self.uc.mem_write(base + s.VirtualAddress, data)
        if delta:
            for block in pe.DIRECTORY_ENTRY_BASERELOC:
                for e in block.entries:
                    if e.type == pefile.RELOCATION_TYPE["IMAGE_REL_BASED_HIGHLOW"]:
                        a = base + e.rva
                        v = u32(self.uc.mem_read(a, 4))
                        self.uc.mem_write(a, struct.pack("<I", (v + delta) & 0xFFFFFFFF))

    def _map_all(self):
        self._map_image(self.exe, self.base, self.delta)
        self._map_image(self.dll, DLL_BASE, DLL_BASE - self.dll.OPTIONAL_HEADER.ImageBase)
        self.uc.mem_map(HEAP_BASE, HEAP_SIZE)
        self.uc.mem_map(STACK_BASE, STACK_SIZE)
        self.uc.mem_map(TEB_BASE, PAGE)
        self.uc.mem_map(THUNK_BASE, 0x2000)
        self.uc.mem_write(THUNK_BASE, b"\xC3" * 0x2000)
        self._set_fs(TEB_BASE)
        self.uc.mem_write(TEB_BASE, struct.pack("<I", 0xFFFFFFFF))   # fs:[0] = end of the SEH chain
        # The DLL's imports: one thunk each.
        idx = 0
        for d in self.dll.DIRECTORY_ENTRY_IMPORT:
            for imp in d.imports:
                name = imp.name.decode()
                addr = THUNK_BASE + 0x10 * idx
                idx += 1
                self.thunks[addr] = name
                slot = DLL_BASE + (imp.address - self.dll.OPTIONAL_HEADER.ImageBase)
                self.uc.mem_write(slot, struct.pack("<I", addr))
        assert idx * 0x10 < 0x1000

    def _set_fs(self, base):
        """Flat segments plus FS -> the fake TEB through a small GDT (unicorn has no FS_BASE in 32-bit mode)."""
        gdt = GDT_BASE
        self.uc.mem_map(gdt, PAGE)

        def entry(b, limit, access, flags):
            return (limit & 0xFFFF) | ((b & 0xFFFFFF) << 16) | (access << 40) | (((limit >> 16) & 0xF) << 48) |                 (flags << 52) | (((b >> 24) & 0xFF) << 56)
        self.uc.mem_write(gdt + 8, struct.pack("<Q", entry(0, 0xFFFFF, 0x9B, 0xC)))       # 08: flat code
        self.uc.mem_write(gdt + 16, struct.pack("<Q", entry(0, 0xFFFFF, 0x93, 0xC)))      # 10: flat data
        self.uc.mem_write(gdt + 24, struct.pack("<Q", entry(base, 0xFFF, 0x93, 0x4)))     # 18: the TEB
        self.uc.reg_write(UC_X86_REG_GDTR, (0, gdt, 0xFF, 0))
        self.uc.reg_write(UC_X86_REG_CS, 0x08)
        for r in (UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS, UC_X86_REG_GS):
            self.uc.reg_write(r, 0x10)
        self.uc.reg_write(UC_X86_REG_FS, 0x18)

    # ------------------------------------------------------------------ default imports
    def _imp_get_module_handle(self, emu):
        name = emu.arg(0)
        if name == 0:
            return emu.base, 4
        if emu.wstr(name).lower() == "sdl2.dll":
            return emu.sdl_module, 4
        if emu.wstr(name).lower() == "kernel32.dll":
            return 0x7FFF0000, 4
        if emu.wstr(name).lower() == "vf2tr_b200.dll":
            return 0, 4                     # the Translations DLL is not loaded here: the English comes back
        if emu.wstr(name).lower() == "ntdll.dll":
            return 0, 4                     # no loader notifications here: the Unicode DLL looks for vf2tr at each draw
        if emu.wstr(name).lower() in emu.modules:
            return emu.modules[emu.wstr(name).lower()], 4   # a companion a test stands in for (its exports: dyn_procs)
        if emu.wstr(name).lower() == "vf2skin_b200.dll":
            return 0, 4                     # Skin Tones is not loaded here: the history writes no "Skin tone:" line
        if emu.wstr(name).lower() == "vf2history_b200.dll":
            return 0, 4                     # the Family History DLL is not loaded here: nothing is logged
        if emu.wstr(name).lower() == "vf2lastnames_b200.dll":
            return 0, 4                     # Last Names is not loaded here: no set-aside to try again at load or save
        if emu.wstr(name).lower() == "vf2custom_b200.dll":
            return 0, 4                     # Custom Stuff is not loaded here: only the patcher's own names are picked
        raise EmuError("GetModuleHandleW of an unexpected module")

    def _imp_get_proc_address(self, emu):
        name = emu.cstr(emu.arg(1))
        fn = self.dyn_procs.get(name)
        if fn is None and name in self.absent_procs:
            return 0, 8                      # an export an older companion does not have: NULL, as Windows answers
        if fn is None:
            raise EmuError(f"the DLL asked GetProcAddress for the unexpected {name}")
        for addr, n in self.thunks.items():
            if n == "dyn:" + name:
                return addr, 8
        addr = THUNK_BASE + 0x10 * (len(self.thunks) + 1)
        self.thunks[addr] = "dyn:" + name
        self.imports["dyn:" + name] = fn
        return addr, 8

    def _imp_activate(self, emu):
        self.activations += 1
        emu.w32(emu.arg(1), 0x99)
        return 1, 8

    def _imp_dialog(self, emu):
        # DialogBoxIndirectParamW(hInstance, template, owner, proc, param): record, close at once.
        self.dialogs.append((emu.arg(1), emu.arg(2), emu.arg(3)))
        return (self.dialog_answers.pop(0) if self.dialog_answers else 0), 20

    def _imp_end_dialog(self, emu):
        self.ended.append(emu.arg(1))
        return 1, 8

    def _imp_get_dlg_item_int(self, emu):
        # GetDlgItemInt(dialog, id, &translated, signed)
        number, ok = self.dlg_int
        if emu.arg(2):
            emu.w32(emu.arg(2), 1 if ok else 0)
        return number & 0xFFFFFFFF, 16

    def _imp_set_text(self, emu):
        self.status_text = emu.wstr(emu.arg(2))
        return 1, 12

    def _imp_set_timer(self, emu):                 # SetTimer(hwnd, id, ms, proc): a thread timer gets a new id
        timer = 0x700 + len(self.timers) + 1
        self.timers[timer] = emu.arg(3)
        return timer, 16

    def _imp_kill_timer(self, emu):                # KillTimer(hwnd, id)
        return (1 if self.timers.pop(emu.arg(1), None) is not None else 0), 8

    def _imp_send_dlg_item_message(self, emu):     # SendDlgItemMessageW(dialog, id, msg, wparam, lparam)
        self.dlg_messages.append((emu.arg(1), emu.arg(2), emu.arg(3), emu.arg(4)))
        return 0, 20

    def _imp_set_dlg_item_int(self, emu):          # SetDlgItemInt(dialog, id, value, signed)
        self.dlg_ints.append((emu.arg(1), emu.arg(2)))
        return 1, 16

    def _imp_set_focus(self, emu):
        self.focus.append(emu.arg(0))
        return 0, 4

    _GENERIC_READ, _GENERIC_WRITE = 0x80000000, 0x40000000

    def _imp_create_file(self, emu):               # CreateFileA(path, access, share, sa, disposition, flags, template)
        path, access, disposition = emu.cstr(emu.arg(0)), emu.arg(1), emu.arg(4)
        if access & self._GENERIC_WRITE:
            folder = path.rsplit("\\", 1)[0]
            if folder not in self.folders:
                return 0xFFFFFFFF, 28                # the folder is not there: INVALID_HANDLE_VALUE
            self.files[path] = b""                   # CREATE_ALWAYS
            mode = "w"
        else:
            if path not in self.files or disposition != 3:
                return 0xFFFFFFFF, 28
            mode = "r"
        handle = 0x4000 + 4 * (len(self.handles) + 1)
        self.handles[handle] = [path, mode, 0]
        return handle, 28

    def _imp_read_file(self, emu):                 # ReadFile(h, buffer, n, &got, overlapped)
        h = self.handles.get(emu.arg(0))
        if not h or h[1] != "r":
            return 0, 20
        data = self.files.get(h[0], b"")[h[2]:h[2] + emu.arg(2)]
        emu.write(emu.arg(1), data)
        h[2] += len(data)
        emu.w32(emu.arg(3), len(data))
        return 1, 20

    def _imp_write_file(self, emu):                # WriteFile(h, buffer, n, &put, overlapped)
        h = self.handles.get(emu.arg(0))
        if not h or h[1] != "w":
            return 0, 20
        if self.fail_writes:
            emu.w32(emu.arg(3), 0)
            return 0, 20
        data = emu.read(emu.arg(1), emu.arg(2))
        self.files[h[0]] = self.files[h[0]] + data
        emu.w32(emu.arg(3), len(data))
        return 1, 20

    def _imp_close_handle(self, emu):
        return (1 if self.handles.pop(emu.arg(0), None) is not None else 0), 4

    def _imp_move_file(self, emu):                 # MoveFileExA(from, to, flags)
        src, dst = emu.cstr(emu.arg(0)), emu.cstr(emu.arg(1))
        self.calls.append(("MoveFileExA", src, dst, emu.arg(2)))
        if src not in self.files or (dst in self.files and not emu.arg(2) & 1):
            return 0, 12
        self.files[dst] = self.files.pop(src)
        return 1, 12

    def _imp_delete_file(self, emu):
        path = emu.cstr(emu.arg(0))
        return (1 if self.files.pop(path, None) is not None else 0), 4

    def _find_lookup(self, path):
        if path in self.files:
            return "file"
        if path in self.folders:
            return "folder"
        return None

    def _set_last_error(self, code):
        self.last_error = code

    def _imp_create_directory(self, emu):
        path = emu.cstr(emu.arg(0))
        if path in self.folders:
            return 0, 8                              # already there (ERROR_ALREADY_EXISTS): fine for the DLL
        self.folders.add(path)
        return 1, 8

    def _imp_message_box(self, emu):
        self.calls.append(("MessageBoxW", emu.wstr(emu.arg(1)), emu.wstr(emu.arg(2))))
        return self.messagebox_answer, 16

    def bind_exe_imports(self, handlers: dict):
        """Point the EXECUTABLE's import-table slots for the named functions at Python handlers.
        handlers: name -> fn(emu) -> (eax, bytes popped)."""
        bound = set()
        for d in self.exe.DIRECTORY_ENTRY_IMPORT:
            for imp in d.imports:
                name = imp.name.decode() if imp.name else None
                if name in handlers:
                    addr = THUNK_BASE + 0x10 * len(self.thunks)
                    self.thunks[addr] = "exe:" + name
                    self.imports["exe:" + name] = handlers[name]
                    self.uc.mem_write(imp.address + self.delta, struct.pack("<I", addr))
                    bound.add(name)
        missing = set(handlers) - bound
        if missing:
            raise EmuError(f"the executable does not import {sorted(missing)}")

    # ------------------------------------------------------------------ memory helpers
    def a(self, link_va: int) -> int:
        """Live address of a link-time game VA."""
        return link_va + self.delta

    def read(self, addr: int, n: int) -> bytes:
        return bytes(self.uc.mem_read(addr, n))

    def write(self, addr: int, data: bytes):
        self.uc.mem_write(addr, data)

    def r32(self, addr: int) -> int:
        return u32(self.read(addr, 4))

    def w32(self, addr: int, v: int):
        self.write(addr, struct.pack("<I", v & 0xFFFFFFFF))

    def rs32(self, addr: int) -> int:
        return struct.unpack("<i", self.read(addr, 4))[0]

    def alloc(self, n: int, fill: int = 0) -> int:
        p = self.heap_next
        self.heap_next += (n + 15) & ~15
        if self.heap_next > HEAP_BASE + HEAP_SIZE:
            raise EmuError("emulator heap exhausted")
        if fill:
            self.write(p, bytes([fill]) * n)
        return p

    def cstr(self, addr: int) -> str:
        out = b""
        while True:
            c = self.read(addr, 1)
            if c == b"\0":
                return out.decode("latin-1")
            out += c
            addr += 1

    def wstr(self, addr: int) -> str:
        out = b""
        while True:
            c = self.read(addr, 2)
            if c == b"\0\0":
                return out.decode("utf-16-le")
            out += c
            addr += 2

    def dll_export(self, name: str) -> int:
        for e in self.dll.DIRECTORY_ENTRY_EXPORT.symbols:
            if e.name and e.name.decode() == name:
                return DLL_BASE + e.address
        raise EmuError(f"DLL has no export {name}")

    def fake_code(self, code: bytes) -> int:
        p = self.alloc(len(code) + 16)
        self.write(p, code)
        return p

    # ------------------------------------------------------------------ registers / args
    def reg(self, which):
        return self.uc.reg_read(which)

    def setreg(self, which, v):
        self.uc.reg_write(which, v & 0xFFFFFFFF)

    def arg(self, i: int) -> int:
        """i-th stack argument of the function being entered (after the return address)."""
        return self.r32(self.reg(UC_X86_REG_ESP) + 4 + 4 * i)

    @property
    def ecx(self):
        return self.reg(UC_X86_REG_ECX)

    # ------------------------------------------------------------------ hooks
    def _unmapped(self, uc, access, address, size, value, user):
        raise EmuError(f"unmapped access {access} at {address:#x} (eip {self.reg(UC_X86_REG_EIP):#x})")

    def _return_from_seam(self, eax, pop):
        esp = self.reg(UC_X86_REG_ESP)
        ret = self.r32(esp)
        self.setreg(UC_X86_REG_ESP, esp + 4 + pop)
        if eax is not None:
            self.setreg(UC_X86_REG_EAX, eax)
        self.setreg(UC_X86_REG_EIP, ret)

    def _thunk_hook(self, uc, address, size, user):
        name = self.thunks.get(address)
        if name is None:
            return
        fn = self.imports.get(name)
        if fn is None:
            fn = self._long_path_seam(name)
        if fn is None:
            raise EmuError(f"the DLL called the unexpected import {name}")
        eax, pop = self._long_path_call(name, fn)
        self._return_from_seam(eax, pop)

    # ------------------------------------------------------------------ long paths (runtime/native/common/long_path.h)
    def _long_path_seam(self, name):
        """A file import every world answers the same way when it does not stand in for it itself: the wide twin of a
        world's ANSI file seam, for the "\\\\?\\" long form of a path past MAX_PATH; SetLastError; and
        MultiByteToWideChar of the game's ANSI paths (CP_ACP: the stand-in's code page is Latin-1, as
        tests/b200_history_scenarios.py's)."""
        if name in WIDE_FILE_SEAMS:
            ansi, _paths = WIDE_FILE_SEAMS[name]
            if ansi in self.imports:
                return lambda emu: emu._wide_to_ansi(name)
        if name == "SetLastError":
            return lambda emu: (setattr(emu, "pending_error", emu.arg(0)), (None, 4))[1]
        if name == "MultiByteToWideChar":
            return _multi_byte_to_wide
        if name == "GetFullPathNameW":
            return _get_full_path_name
        return None

    def _long_path_call(self, name, fn):
        """Runs a seam as Windows would without long-path awareness: an ANSI file call on a path past its limit
        (MAX_PATH, or MAX_PATH - 12 for CreateDirectoryA) fails with ERROR_FILENAME_EXCED_RANGE and never reaches the
        world's file system, as the real call never reaches the disk. A failure's error (or SetLastError's) is what
        the next GetLastError answers, unless another import came first."""
        if "long_calls" not in self.__dict__:
            self.long_calls, self.too_long = [], []
        if name == "GetLastError" and self.pending_error is not None:
            error, self.pending_error = self.pending_error, None
            return error, 0
        if name != "SetLastError":
            self.pending_error = None
        limit = ANSI_PATH_LIMITS.get(name)
        if limit is not None:
            for i in ANSI_PATH_ARGS[name]:
                if len(self.cstr(self.arg(i))) >= limit:
                    self.too_long.append((name, self.cstr(self.arg(i))))
                    self.pending_error = ERROR_FILENAME_EXCED_RANGE
                    return ANSI_FAILURE[name]
        return fn(self)

    def _wide_to_ansi(self, name):
        """The wide twin (CreateFileW, MoveFileExW, DeleteFileW, GetFileAttributesW, GetFileAttributesExW, CreateDirectoryW,
        FindFirstFileW) of the world's ANSI seam: each path is the "\\\\?\\" long form (long_path.h never sends a shorter path to it),
        given to the ANSI seam as the plain path the world's file system holds. Recorded in long_calls."""
        ansi, paths = WIDE_FILE_SEAMS[name]
        esp = self.reg(UC_X86_REG_ESP)
        if self.long_scratch is None:
            self.long_scratch = self.alloc(3 * 2048)
        plain = [long_form_plain(self.wstr(self.arg(i))) for i in paths]
        self.long_calls.append((name, *plain))
        saved = {i: self.arg(i) for i in range(len(paths) + 1)}
        for k, i in enumerate(paths):
            at = self.long_scratch + 2048 * k
            self.write(at, plain[k].encode("latin-1") + b"\0")
            self.w32(esp + 4 + 4 * i, at)
        found = None
        if name == "FindFirstFileW":
            found = saved[1]
            self.w32(esp + 8, self.long_scratch + 4096)
        try:
            eax, pop = self.imports[ansi](self)
        finally:
            for i, v in saved.items():
                self.w32(esp + 4 + 4 * i, v)
        if found is not None and eax != 0xFFFFFFFF:
            narrow = self.read(self.long_scratch + 4096, 320)                    # WIN32_FIND_DATAA
            wide = bytearray(592)                                                # WIN32_FIND_DATAW
            wide[:44] = narrow[:44]
            name_a = narrow[44:44 + 260].split(b"\0", 1)[0].decode("latin-1")
            wide[44:44 + 2 * len(name_a)] = name_a.encode("utf-16-le")
            self.write(found, bytes(wide))
        return eax, pop

    def seam(self, link_va: int, fn):
        """Replace the game function at link-time VA link_va by a Python seam: fn(emu) -> (eax, bytes popped)."""
        self.seam_live(self.a(link_va), fn)

    def seam_live(self, addr: int, fn):
        """The same, at a live address (the DLL's own code, or a rebased game address). A second seam there takes the
        first one's place (two hooks would both return)."""
        seams = self.__dict__.setdefault("live_seams", {})
        seams[addr], known = fn, addr in seams
        if known:
            return

        def cb(uc, address, size, user):
            eax, pop = seams[addr](self)
            self._return_from_seam(eax, pop)
        self.uc.hook_add(UC_HOOK_CODE, cb, begin=addr, end=addr)

    # ------------------------------------------------------------------ running
    def call(self, addr: int, args=(), ecx=None, edx=None, ebx=None, esi=None, edi=None, limit=0):
        """Call a function (any convention: args are pushed right to left, esp is reset after)."""
        esp = self.sp_top
        for v in reversed(args):
            esp -= 4
            self.w32(esp, v)
        esp -= 4
        self.w32(esp, SENTINEL)
        self.setreg(UC_X86_REG_ESP, esp)
        for reg, v in ((UC_X86_REG_ECX, ecx), (UC_X86_REG_EDX, edx), (UC_X86_REG_EBX, ebx),
                       (UC_X86_REG_ESI, esi), (UC_X86_REG_EDI, edi)):
            if v is not None:
                self.setreg(reg, v)
        self._run(addr, limit)
        return self.reg(UC_X86_REG_EAX)

    def _run(self, start, limit=0):
        try:
            self.uc.emu_start(start, SENTINEL, count=limit)
        except UcError as e:
            raise EmuError(f"emulation stopped at eip {self.reg(UC_X86_REG_EIP):#x}: {e}") from e
        if self.reg(UC_X86_REG_EIP) != SENTINEL:
            raise EmuError(f"emulation ended at {self.reg(UC_X86_REG_EIP):#x}, not at the return sentinel")

    def run_frame(self, start, regs: dict, stack: list[tuple[int, int]]):
        """Start in the middle of a function: set registers and the given stack dwords
        {address: value}; the caller arranges that the function ends in a `ret` to SENTINEL."""
        for addr, v in stack:
            self.w32(addr, v)
        for reg, v in regs.items():
            self.setreg(reg, v)
        self._run(start)
