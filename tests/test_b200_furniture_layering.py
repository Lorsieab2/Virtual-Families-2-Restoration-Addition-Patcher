"""Furniture Layering for the B200 executable (companion DLL vf2layers_b200.dll).

The owner, 2026-12-07: "and allow layering of furniture in vf2!!! (i want to be able to show things above/below other
furniture!!!)" and "both these patches default on in owners defaults and defaults".

The stock game and the fix are described in runtime/b200_layers_sites.py and runtime/native/b200layers/b200layers.cpp.
Layers (nothing here starts the game; there is no live test):

* always: the sites module, the DLL source, vf2outfits_b200.dll's StartFixCompanion line, the exporter, the release
  scripts, the save tools and the docs agree on the names and the sidecar; the DLL source holds no game address;
* with the B200 core executable (VF2_B200_CORE_EXE): every pin is proved, the header is a fresh render, a damaged
  executable is refused, and every executable of VF2_B200_MATRIX_GLOB resolves;
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled DLL runs inside unicorn
  over the REAL executable: it plans its three writes (at the link address and relocated); with its call written, the
  game's own CFurnitureManager::Draw(bool) gives the scene each piece's key (CSceneManager::AddElement is the seam that
  records them; the scene draws in the order of the key, a stable sort), and Page Up / Page Down / Home / End / Insert
  move the piece in the hand or the selected one past exactly the pieces its picture overlaps, with the game's own hint
  line saying what happened; the steps go to a sidecar beside the save (a fake file system) after the game's own Save
  and come back after its Load, the Python save tools read the DLL's own file, a damaged file is moved aside, and the
  game's backup slot gets the previous file. The shipped DLL installs itself (all or nothing).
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
SRC = RUNTIME / "native" / "b200layers"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_layers_sites as S  # noqa: E402
import gen_b200_layers_sites as LG  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


def pin(name: str):
    return next(p for p in S.PINS if p.name == name)


# ===================================================================== always
def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200layers.cpp").read_text(encoding="utf-8")
    text = re.sub(r"//[^\n]*", "", text)
    assert not [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]


def test_the_names_agree_everywhere():
    import vf2_copy_slot as cs
    import vf2_save_backup as sb
    import vf2_save_layout as layout
    import test_save_layout as layout_native
    assert S.DLL_NAME == "vf2layers_b200.dll" and S.STARTUP_EXPORT == "B200Layers_Startup"
    cpp = (SRC / "b200layers.cpp").read_text(encoding="utf-8")
    assert f'"C" __declspec(dllexport) int __cdecl {S.STARTUP_EXPORT}()' in cpp
    for needle in ("vf2_layout_place(save, VF2_KIND_FURNITURE_LAYERS,", '"VF2LAYER"',
                   "'V', 'F', '2', 'L', 'A', 'Y', 'E', 'R'", "GetAsyncKeyState", "GetForegroundWindow"):
        assert needle in cpp, needle
    outfits = (RUNTIME / "native" / "b200outfits" / "b200outfits.cpp").read_text(encoding="utf-8")
    assert f'StartFixCompanion(L"{S.DLL_NAME}", "{S.STARTUP_EXPORT}");' in outfits
    # it chains to the save and load handlers before it: Scrollable Item Slots' starts first
    assert outfits.index('StartFixCompanion(L"vf2slots_b200.dll"') < outfits.index(f'StartFixCompanion(L"{S.DLL_NAME}"')
    bat = (RUNTIME / "native" / "build_b200layers.bat").read_text()
    assert "/W4 /WX" in bat and "/DB200LAYERS_TEST" in bat and "user32.lib" in bat and "VF2_LAYERS_BUILD_DIR" in bat
    assert '"build_b200layers.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")
    release = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '"--furniture-layering-dll"' in release and S.DLL_NAME in release
    assert S.SIDECAR_FOLDER in cs.SIDECAR_FOLDERS and S.SIDECAR_FOLDER.lower() in sb.SIDECAR_FOLDERS
    assert cs.LAYERS_MAGIC == S.SIDECAR_MAGIC and cs.LAYERS_HEADER == S.SIDECAR_HEADER
    assert cs.LAYERS_RECORD == S.SIDECAR_RECORD and cs.LAYERS_LIST_PLACES == S.FM_MAX_RECORDS
    assert cs.LAYERS_STEP_LIMIT == S.STEP_LIMIT and cs.SIDECAR_TAG == S.SIDECAR_GAME_TAG
    assert (S.SIDECAR_FOLDER, ".dat") == layout_native.native_router_kinds()["VF2_KIND_FURNITURE_LAYERS"]
    assert S.SIDECAR_FOLDER in layout.KINDS
    for name in ("vf2_copy_slot.py", "vf2_save_backup.py", "vf2_how_to_use.json"):
        assert (ROOT / "work" / name).read_bytes() == (ROOT / "src" / name).read_bytes(), name


def test_the_keys_and_the_hint_are_the_ones_the_docs_name():
    assert (S.KEY_FORWARD, S.KEY_BACKWARD, S.KEY_FRONT, S.KEY_BACK, S.KEY_RESET) == (0x21, 0x22, 0x24, 0x23, 0x2D)
    cpp = (SRC / "b200layers.cpp").read_text(encoding="utf-8")
    # every hint is asked of the Translations DLL (TRA) and fits one line of the game's hint, in its own font
    hints = set(re.findall(r'TRA\("([^"]*)", (\d+)\)', cpp))
    assert len(hints) == 9
    for text, room in hints:
        assert room == "56" and len(text) <= 56 and text.isascii(), text
    assert 'GetModuleHandleW(L"vf2tr_b200.dll")' in cpp and '"B200Tr_TextA"' in cpp
    import gen_vf2_patch_strings as gen
    rows = {r["english"]: r for r in gen.marked_texts() if r["name"].startswith("layers.")}
    assert set(rows) == {text for text, _ in hints}
    assert all(r["max_length"] == 56 and not r["wide"] for r in rows.values())
    import vf2_translation_format as tf
    fr = (ROOT / "translations" / "fr.tsv").read_text(encoding="utf-8-sig")
    for english, r in rows.items():
        assert f"patch/{r['name']}~{tf.key_hash(english)}\t{english}\t" in fr, english
    from vf2_how_to_use import guide
    text = guide("furniture_layering").text
    for key in ("Page Up", "Page Down", "Home", "End", "Insert"):
        assert key in text


def test_the_exporter_ships_the_dll(tmp_path):
    import export_offline_patch_bundle as X
    row = next(s for s in X.SETTINGS if s["id"] == S.SETTING)
    assert row["label"] == "Furniture Layering" and row["default"] is True and row["category"] == "optional"
    for needle in ("**Needs Fix Vanilla Game Bugs**", "**Not yet seen in a running game.**", "Page Up", "Home",
                   "Insert", "Virtual Families 2 Patcher Data\\Furniture Layers", "save file itself is not changed",
                   S.DLL_NAME, "damaged file means the game's own order"):
        assert needle in row["description"], needle
    assert S.SETTING not in X.RUNTIME_FLAG_SECTION_BY_SETTING, "no executable byte of its own"
    assert X.furniture_layering_asset_patches(tmp_path, None, {}) == []
    with pytest.raises(ValueError, match="--furniture-layering-dll"):
        X.furniture_layering_asset_patches(tmp_path, None, {"OutfitPictures": {}})
    fake = tmp_path / "x" / S.DLL_NAME
    fake.parent.mkdir()
    fake.write_bytes(b"MZ")
    with pytest.raises(ValueError):
        X.furniture_layering_asset_patches(tmp_path, fake, {"OutfitPictures": {}})
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert "asset_patches.extend(furniture_layering_asset_patches(" in source
    assert '"--furniture-layering-dll"' in source


def test_defaults_owners_defaults_and_select_all_tick_it():
    import offline_vf2_patcher_gui as gui
    assert S.SETTING not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert S.SETTING not in gui.SELECT_ALL_OFF_SETTING_IDS


def test_docs_describe_it():
    for doc in ("README.md", "Transparency Log.txt", "docs/Transparency Log.txt", "How to Use.txt"):
        text = " ".join((ROOT / doc).read_text(encoding="utf-8").split())
        assert "Furniture Layering" in text, doc
    for doc in ("README.md", "Transparency Log.txt", "docs/Transparency Log.txt"):
        text = " ".join((ROOT / doc).read_text(encoding="utf-8").split())
        assert S.DLL_NAME in text and "i want to be able to show things above/below other furniture" in text, doc


# ===================================================================== with the core exe
def test_every_site_is_proved_and_the_header_is_fresh():
    model = LG.validate(core_exe_bytes())
    assert (SRC / "b200layers_sites.h").read_text() == LG.render_header(model)
    got = LG.resolve(LG.G.Exe(core_exe_bytes()), model)
    for name, va in S.CORE_VALUES.items():
        assert got[name] == va, name


@pytest.mark.parametrize("name", [p.name for p in S.PINS])
def test_a_damaged_executable_is_refused(name):
    data = bytearray(core_exe_bytes())
    exe = LG.G.Exe(bytes(data))
    p = pin(name)
    mask = LG.G.pin_mask(p, exe)
    k = next(i for i in range(len(p.bytes) - 1, -1, -1) if not mask[i])
    data[exe.pe.get_offset_from_rva(p.va - exe.base) + k] ^= 0xFF
    with pytest.raises(LG.SiteError):
        LG.validate(bytes(data))


def test_every_matrix_executable_resolves():
    pattern = os.environ.get("VF2_B200_MATRIX_GLOB")
    others = sorted(glob.glob(pattern)) if pattern else []
    if not others:
        pytest.skip("VF2_B200_MATRIX_GLOB is not set")
    model = LG.validate(core_exe_bytes())
    for path in others:
        got = LG.validate_variant(Path(path).read_bytes(), model)
        assert set(got) == set(S.ADDRESS_CONSTANTS), path


# ===================================================================== the DLL under emulation
def _build(kind: str, out_dir: Path) -> Path:
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200layers.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=dict(os.environ, VF2_LAYERS_BUILD_DIR=str(out_dir)))
    assert r.returncode == 0, r.stdout + r.stderr
    target = out_dir / ("vf2layers_b200_test.dll" if kind == "test" else "vf2layers_b200.dll")
    assert target.is_file()
    return target


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    core_exe_bytes()
    out = tmp_path_factory.mktemp("layers")
    return {"test": _build("test", out), "release": _build("", out)}


def test_the_shipped_build_has_no_test_entry_points(built, tmp_path):
    data = built["release"].read_bytes()
    assert b"B200Layers_Startup" in data and b"B200Layers_TestPlan" not in data
    assert "vf2layers.log".encode("utf-16-le") in data
    assert b"B200Layers_TestPlan" in built["test"].read_bytes()
    import export_offline_patch_bundle as X
    records = X.furniture_layering_asset_patches(tmp_path / "bundle", built["release"], {"OutfitPictures": {}})
    assert len(records) == 1
    assert records[0]["requires"] == ["core_executable", "fix_vanilla_game_bugs", S.SETTING]
    assert records[0]["remove_when_disabled"] is True and records[0]["file_path"].endswith("/" + S.DLL_NAME)
    with pytest.raises(ValueError):
        X.furniture_layering_asset_patches(tmp_path / "bundle2", built["test"], {"OutfitPictures": {}})


class FakeFiles:
    """The kernel32 file calls the DLL makes, over a dict of paths (case-insensitive, as Windows)."""

    def __init__(self, e):
        self.files: dict[str, bytes] = {}
        self.dirs: set[str] = set()
        self.handles: dict[int, list] = {}
        self.error = 0
        self.next = 0x100
        self.shut: set[str] = set()      # paths another program holds
        self.short_write = None          # a temporary file's write is cut short to this many bytes (no error set)
        e.imports.update({
            "CreateFileA": self.create, "ReadFile": self.read, "WriteFile": self.write, "CloseHandle": self.close,
            "FlushFileBuffers": lambda em: (1, 4), "MoveFileExA": self.move, "DeleteFileA": self.delete,
            "CreateDirectoryA": self.mkdir, "GetLastError": lambda em: (self.error, 0), "Sleep": lambda em: (0, 4),
        })
        # the one native router's questions (runtime/native/common/save_layout.h): what is at a path
        from b200_time_emu import find_first_file_seams
        e.imports.update(find_first_file_seams(
            lambda p: "file" if self.key(p) in self.files else "folder" if self.key(p) in self.dirs else None,
            lambda code: setattr(self, "error", code)))

    @staticmethod
    def key(path: str) -> str:
        return path.lower()

    def get(self, path: str) -> bytes | None:
        return self.files.get(self.key(path))

    def put(self, path: str, data: bytes):
        self.files[self.key(path)] = data

    def create(self, em):
        path, access, disposition = em.cstr(em.arg(0)), em.arg(1), em.arg(4)
        k = self.key(path)
        if k in self.shut:
            self.error = 32
            return 0xFFFFFFFF, 28
        if disposition == 3 and k not in self.files:          # OPEN_EXISTING
            self.error = 2
            return 0xFFFFFFFF, 28
        if disposition == 2:                                   # CREATE_ALWAYS
            self.files[k] = b""
        self.next += 4
        self.handles[self.next] = [k, 0, bytearray(self.files[k]), bool(access & 0x40000000)]
        return self.next, 28

    def read(self, em):
        h, buf, n, got = em.arg(0), em.arg(1), em.arg(2), em.arg(3)
        k, pos, data, _w = self.handles[h]
        chunk = bytes(data[pos:pos + n])
        em.write(buf, chunk)
        self.handles[h][1] = pos + len(chunk)
        em.w32(got, len(chunk))
        return 1, 20

    def write(self, em):
        h, buf, n, done = em.arg(0), em.arg(1), em.arg(2), em.arg(3)
        k, pos, data, _w = self.handles[h]
        if self.short_write is not None and k.endswith(".tmp"):
            n = min(n, self.short_write)                       # it says it wrote fewer: no Windows error is set
        data[pos:pos + n] = em.read(buf, n)
        self.handles[h][1] = pos + n
        em.w32(done, n)
        return 1, 20

    def close(self, em):
        k, _pos, data, writing = self.handles.pop(em.arg(0))
        if writing:
            self.files[k] = bytes(data)
        return 1, 4

    def move(self, em):
        src, dst, flags = self.key(em.cstr(em.arg(0))), self.key(em.cstr(em.arg(1))), em.arg(2)
        if src not in self.files:
            self.error = 2
            return 0, 12
        if dst in self.files and not flags & 1:
            self.error = 183
            return 0, 12
        self.files[dst] = self.files.pop(src)
        return 1, 12

    def delete(self, em):
        k = self.key(em.cstr(em.arg(0)))
        if k not in self.files:
            self.error = 2
            return 0, 4
        del self.files[k]
        return 1, 4

    def mkdir(self, em):
        self.dirs.add(self.key(em.cstr(em.arg(0))))
        return 1, 8


FOLDER = "C:\\Saves\\"
SIZE = 50                                        # every picture is 50 x 50 pixels
PRIORITY = 3                                     # every piece's own scene priority
#           item   x    y
PIECES = [(0x1B0, 100, 200),                     # 0  A
          (0x1B1, 120, 210),                     # 1  B  overlaps A and C
          (0x1B2, 140, 220),                     # 2  C  overlaps A and B
          (0x1B3, 600, 205)]                     # 3  D  overlaps nothing


class World:
    """The REAL core executable and the REAL DLL in one emulated process: a CFurnitureManager with four pieces, the
    game's own Draw(bool), the hint line and a save folder."""
    folder = FOLDER              # the game's save folder (a deep one: test_a_deep_save_folder_keeps_its_file)

    def __init__(self, dll, delta=0, hooked=True, startup=False, fail_protect=(), damage=None, plan=True):
        from b200_time_emu import Emu
        self.e = e = Emu(CORE_EXE, str(dll), delta)
        self.protects, self.fail_protect = [], set(fail_protect)
        e.imports.update({
            "VirtualProtect": self._protect,
            "FlushInstructionCache": lambda em: (1, 12),
            "GetCurrentProcess": lambda em: (0xFFFFFFFF, 0),
            "GetModuleFileNameW": lambda em: (0, 12),                  # no folder: the log is not written
            "GetForegroundWindow": lambda em: (0, 0),                  # the shipped DLL: the game is not in front,
        })                                                             # so it reads no key
        self.fs = FakeFiles(e)
        x = LG.G.Exe(core_exe_bytes())
        model = LG.validate(core_exe_bytes())
        self.link = LG.resolve(x, model)
        self.call_site = self.link["CALL_ADD_ELEMENT"] + delta
        self.vtable = self.link["GS_VTABLE"] + delta
        if damage:
            p = pin(damage)
            mask = LG.G.pin_mask(p, x)
            off = next(i for i in range(len(p.bytes) - 1, 0, -1) if not mask[i])
            e.write(e.a(p.va) + off, bytes([p.bytes[off] ^ 0xFF]))
        self.stock = (e.read(self.call_site, 5), e.r32(self.vtable + S.GS_LOAD_VSLOT),
                      e.r32(self.vtable + S.GS_SAVE_VSLOT))
        # the game's objects
        self.manager = e.alloc(0x9100)
        e.w32(self.manager + 0x9028, 0xFFFFFFFF)          # Draw(bool)'s other element (not a piece): none
        self.infos = {}
        for item, _x, _y in PIECES:
            info = e.alloc(0x100)
            e.w32(info + S.INFO_IMAGE, item)
            e.w32(info + S.INFO_PRIORITY, PRIORITY)
            self.infos[item] = info
        self.place(PIECES)
        self.gs = e.alloc(0x100)
        self.now = 100
        self.elements: list[tuple[int, int, int]] = []
        self.say = e.a(self.link["DEALER_SAY"])
        self.scene = None
        seams = {
            S.CORE_VALUES["IS_PET"]: lambda em: (0, 4),
            S.CORE_VALUES["LOOKUP_INFO"]: lambda em: (self.infos.get(em.arg(0), 0), 0),
            S.CORE_VALUES["GRAPHICS_GET"]: lambda em: (0x40000040, 0),
            S.CORE_VALUES["GET_IMAGE_GRID"]: lambda em: (0x40000080, 4),
            S.CORE_VALUES["GET_CELL_RECT"]: self._cell_rect,
            S.CORE_VALUES["GS_GET"]: lambda em: (self.gs, 0),
            S.CORE_VALUES["GET_SECONDS"]: lambda em: (self.now, 0),
            S.CORE_VALUES["ADD_ELEMENT"]: self._add_element,
        }
        for link_va, fn in seams.items():
            e.seam(self.link_of(link_va), fn)
        if startup:
            self.started = e.call(e.dll_export(S.STARTUP_EXPORT))
        elif plan:
            out, sites = e.alloc(4 * 16), e.alloc(4 * 32)
            self.planned = e.call(e.dll_export("B200Layers_TestPlan"), [out, sites])
            self.sites = {name: e.r32(sites + 4 * i) for i, name in enumerate(model.sites)}
            self.writes = [tuple(e.r32(out + 8 + 16 * i + 4 * k) for k in range(4)) for i in range(e.r32(out + 4))]
            if hooked:
                stub = e.call(e.dll_export("B200Layers_TestStub"))
                e.write(self.call_site, b"\xE8" + struct.pack("<i", stub - (self.call_site + 5)))
        # the game state's own path maker and load / save, for the sidecar
        self.saves: dict[int, bytes] = {}
        self.state = e.alloc(0x40)
        vt = e.alloc(0x80)
        e.w32(self.state, vt)
        path_fn, self.load_fn, self.save_fn = e.fake_code(b"\xC2\x04\x00"), e.fake_code(b"\xC2\x04\x00"), \
            e.fake_code(b"\xC2\x04\x00")
        e.w32(vt + S.LDW_PATH_VSLOT, path_fn)
        e.seam_live(path_fn, self._path)
        e.seam_live(self.load_fn, self._load)
        e.seam_live(self.save_fn, self._save)
        self.loaded_pieces = None

    def link_of(self, core_va: int) -> int:
        name = next(k for k, v in S.CORE_VALUES.items() if v == core_va)
        return self.link[name]

    # ---------------------------------------------------------------- seams
    def _protect(self, em):
        self.protects.append((em.arg(0), em.arg(2)))
        if len(self.protects) in self.fail_protect:
            return 0, 16
        if em.arg(3):
            em.w32(em.arg(3), 0x02)
        return 1, 16

    def _cell_rect(self, em):
        em.write(em.arg(1), struct.pack("<4i", 0, 0, SIZE, SIZE))
        return 0, 8

    def _add_element(self, em):
        self.scene = em.ecx
        kind, index, prio, y = (em.arg(i) for i in range(4))
        assert kind == S.FURNITURE_ELEMENT
        key = struct.unpack("<i", struct.pack("<I", ((prio << 16) + y) & 0xFFFFFFFF))[0]
        self.elements.append((index, key, prio))
        return 0, 16

    def _path(self, em):
        slot = em.arg(0)
        p = self.e.alloc(len(self.save_path(slot)) + 1)
        self.e.write(p, self.save_path(slot).encode() + b"\0")
        return p, 4

    def _load(self, em):
        slot = em.arg(0)
        if slot > 0 and self.fs.get(self.save_path(slot)) is None:
            return 0, 4
        if slot > 0 and self.loaded_pieces is not None:
            self.place(self.loaded_pieces)
        return 1, 4

    def _save(self, em):
        slot = em.arg(0)
        path, backup = self.save_path(slot), self.save_path(slot + S.SAVE_BACKUP_OFFSET)
        if self.fs.get(path) is not None:                 # ldwGameState::Save: the previous save becomes slot + 20
            self.fs.files.pop(self.fs.key(backup), None)
            self.fs.put(backup, self.fs.files.pop(self.fs.key(path)))
        self.saves[slot] = self.saves.get(slot, 0) + 1
        self.fs.put(path, b"SAVE %d #%d " % (slot, self.saves[slot]) + bytes(range(64)))
        return 1, 4

    # ---------------------------------------------------------------- the game
    def save_path(self, slot: int) -> str:
        return f"{self.folder}Virtual Families 2{slot}.ldw"

    def sidecar_path(self, slot: int) -> str:
        return f"{self.folder}Virtual Families 2 Patcher Data\\Furniture Layers\\Virtual Families 2{slot}.ldw.dat"

    def place(self, pieces):
        e, m = self.e, self.manager
        e.w32(m + S.FM_COUNT, len(pieces))
        for i, (item, x, y) in enumerate(pieces):
            rec = m + S.FM_RECORDS + i * S.FM_RECORD_SIZE
            e.w32(rec + S.REC_ITEM, item)
            e.w32(rec + S.REC_ID, i + 1)                  # LoadState: i + 1
            e.w32(rec + S.REC_FLAGS, 1)                   # in the world
            e.w32(rec + S.REC_ORIENTATION, 0)
            e.w32(rec + S.REC_X, x)
            e.w32(rec + S.REC_Y, y)
        e.w32(m + S.FM_NEXT_ID, len(pieces) + 1)
        self.hold(None)

    def hold(self, index):
        e, m = self.e, self.manager
        e.write(m + S.FM_HOLDING, b"\x01" if index is not None else b"\x00")
        e.write(m + S.FM_SELECT_MODE, b"\x00")
        e.w32(m + S.FM_HELD, -1 if index is None else index)
        e.w32(m + S.FM_SELECTED, -1)

    def select(self, index):
        e, m = self.e, self.manager
        e.write(m + S.FM_HOLDING, b"\x00")
        e.write(m + S.FM_SELECT_MODE, b"\x01")
        e.w32(m + S.FM_HELD, -1)
        e.w32(m + S.FM_SELECTED, index)

    def draw(self) -> list[int]:
        """One frame of the game's own Draw(bool): the pieces in the scene's drawing order (a stable sort by key)."""
        self.elements = []
        self.e.call(self.e.a(pin("fm_draw_list").va), [0], ecx=self.manager)
        assert self.scene is None or self.scene == self.e.r32(self.e.a(pin("fm_draw_list").va) + 0xBA)
        return [i for i, _k, _p in sorted(self.elements, key=lambda t: t[1])]

    def keys(self) -> dict[int, int]:
        return {i: k for i, k, _p in self.elements}

    def press(self, k: int) -> list[int]:
        """Key k (0 Page Up, 1 Page Down, 2 Home, 3 End, 4 Insert) down for a frame, then up for a frame."""
        self.e.call(self.e.dll_export("B200Layers_TestKey"), [k, 1])
        order = self.draw()
        self.e.call(self.e.dll_export("B200Layers_TestKey"), [k, 0])
        self.draw()
        return order

    def hint(self) -> bytes:
        return self.e.read(self.say, 0x100).split(b"\0")[0]

    def step(self, index: int) -> int:
        item = PIECES[index][0]
        return struct.unpack("<i", struct.pack("<I", self.e.call(self.e.dll_export("B200Layers_TestStep"),
                                                                 [index + 1, item])))[0]

    def status(self) -> dict:
        at = self.e.dll_export(S.STATUS_EXPORT)
        keys = ("magic", "version", "resolved", "installed", "writeMask", "protectMask", "steps", "keys", "lastLoad",
                "applied", "lastSave")
        return {k: self.e.r32(at + 4 * i) for i, k in enumerate(keys)}

    def chain(self):
        self.e.call(self.e.dll_export("B200Layers_TestChain"), [self.load_fn, self.save_fn])

    def save(self, slot=1) -> int:
        return self.e.call(self.e.dll_export("B200Layers_TestSave"), [self.state, slot]) & 0xFF

    def load(self, slot=1) -> int:
        return self.e.call(self.e.dll_export("B200Layers_TestLoad"), [self.state, slot]) & 0xFF


STOCK = [0, 3, 1, 2]                             # by y: A 200, D 205, B 210, C 220


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_plan_is_the_call_and_the_two_vtable_slots(built, delta):
    w = World(built["test"], delta, hooked=False)
    assert w.planned == 1
    for name, va in w.link.items():
        assert w.sites[name] == va + delta, name
    assert len(w.writes) == 3
    (call_va, call_len, call_data, call_bytes), load, save = w.writes
    assert (call_va, call_len, call_data, call_bytes & 0xFF) == (w.call_site, 5, 0, 0xE8)
    assert (load[0], load[1], load[2]) == (w.vtable + S.GS_LOAD_VSLOT, 4, 1)
    assert (save[0], save[1], save[2]) == (w.vtable + S.GS_SAVE_VSLOT, 4, 1)
    assert all(0x30000000 <= v < 0x31000000 for v in (load[3], save[3]))
    assert w.stock[1] == w.link["GS_LOAD"] + delta and w.stock[2] == w.link["GS_SAVE"] + delta


def test_the_stock_game_draws_the_lower_piece_in_front(built):
    w = World(built["test"], hooked=False)
    assert w.draw() == STOCK
    assert w.keys()[0] == (PRIORITY << 16) + 200


@pytest.fixture(params=DELTAS, ids=["at_link_address", "relocated"])
def world(built, request):
    return World(built["test"], request.param)


def test_without_a_step_every_key_is_the_games_own(world):
    w = world
    assert w.draw() == STOCK
    assert w.keys() == {i: (PRIORITY << 16) + y for i, (_it, _x, y) in enumerate(PIECES)}
    assert w.hint() == b""                                     # nothing held or selected: no hint
    assert w.scene == w.e.r32(w.e.a(pin("fm_draw_list").va) + 0xBA)   # the scene manager the game gave AddElement


def test_the_keys_move_the_piece_in_the_hand_past_the_pieces_it_overlaps(world):
    w = world
    w.hold(0)
    assert w.draw() == STOCK
    assert w.hint() == b"Page Up/Down: in front of or behind. Home/End: all."
    assert w.e.r32(w.say + S.SAY_TIMER) == w.now + S.SAY_SECONDS
    assert w.press(0) == [3, 1, 0, 2] and w.hint() == b"In front of the next piece."
    assert w.step(0) == 11                                     # B's key + 1: just in front of B, still behind C
    assert w.press(0) == [3, 1, 2, 0] and w.step(0) == 21
    assert w.press(0) == [3, 1, 2, 0] and w.hint() == b"Already in front."
    assert w.press(3) == [3, 0, 1, 2] and w.hint() == b"Behind everything it touches."
    assert w.step(0) == 9                                      # B's key - 1
    assert w.press(1) == [3, 0, 1, 2] and w.hint() == b"Already behind."
    assert w.press(4) == STOCK and w.hint() == b"Back to the game's own order." and w.step(0) == 0
    assert w.press(2) == [3, 1, 2, 0] and w.hint() == b"In front of everything it touches."
    assert w.press(1) == [3, 1, 0, 2] and w.hint() == b"Behind the next piece."
    assert w.status()["keys"] == 6 and w.status()["steps"] == 1


def test_a_key_held_down_acts_once(world):
    w = world
    w.hold(0)
    w.draw()
    w.e.call(w.e.dll_export("B200Layers_TestKey"), [0, 1])
    for _ in range(4):
        assert w.draw() == [3, 1, 0, 2]
    assert w.step(0) == 11


def test_a_piece_that_overlaps_nothing_says_so(world):
    w = world
    w.hold(3)
    w.draw()
    assert w.press(0) == STOCK and w.hint() == b"Nothing else touches it here." and w.step(3) == 0


def test_the_selected_piece_is_moved_and_shown_in_its_layer(world):
    w = world
    w.select(2)
    assert w.draw() == [0, 3, 1, 2]                            # the game raises the selected piece (priority 6)
    assert w.keys()[2] == (S.SELECTED_PRIORITY << 16) + 220
    assert w.press(3) == [2, 0, 3, 1]                          # End: behind A and B, shown at once
    assert w.step(2) == -21 and w.hint() == b"Behind everything it touches."


def test_the_hint_never_covers_the_games_own_line(world):
    w = world
    w.e.write(w.say, b"The game's own words\0")
    w.e.w32(w.say + S.SAY_TIMER, w.now + 3)
    w.hold(0)
    w.draw()
    assert w.hint() == b"The game's own words"


def test_a_new_family_forgets_every_step(world):
    w = world
    w.hold(0)
    w.draw()
    w.press(0)
    assert w.step(0) == 11
    w.place(PIECES)
    w.e.w32(w.manager + S.FM_NEXT_ID, 1)                       # a new family: the ids start again
    assert w.draw() == STOCK and w.step(0) == 0


def _parse(data: bytes):
    count = struct.unpack_from("<I", data, 36)[0]
    return [struct.unpack_from("<6i", data, S.SIDECAR_HEADER + k * S.SIDECAR_RECORD) for k in range(count)]


def test_the_layers_go_beside_the_save_and_come_back(world):
    import vf2_copy_slot as cs
    w = world
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)
    w.hold(None)
    w.draw()
    assert w.save() == 1 and w.status()["lastSave"] == 1
    side = w.fs.get(w.sidecar_path(1))
    save = w.fs.get(w.save_path(1))
    assert side is not None and save is not None
    assert cs.sidecar_describes("Furniture Layers", side, save)            # the save tools read the DLL's own file
    assert _parse(side) == [(0, 0x1B0, 100, 200, 0, 11)]
    assert w.fs.get(w.save_path(1)).startswith(b"SAVE 1")                  # the save is the game's own
    # every step forgotten (as in a fresh launch); the load gives them back at the next frame
    w.e.call(w.e.dll_export("B200Layers_TestSetStep"), [1, 0x1B0, 0])
    assert w.load() == 1 and w.status()["lastLoad"] == 1
    assert w.draw() == [3, 1, 0, 2] and w.step(0) == 11 and w.status()["applied"] == 1


def test_a_piece_that_moved_since_the_save_keeps_the_games_order(world):
    w = world
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)
    w.hold(None)
    w.draw()
    w.save()
    moved = [list(p) for p in PIECES]
    moved[0][1] = 104                                          # the save tools or another program moved it
    w.loaded_pieces = [tuple(p) for p in moved]
    assert w.load() == 1
    w.draw()
    assert w.step(0) == 0 and w.status()["applied"] == 0


def test_a_piece_high_on_the_wall_is_matched_where_the_game_puts_it_back(world):
    w = world
    pieces = [(0x1B0, 100, 0x60), (0x1B1, 110, 0x70)]
    w.place(pieces)
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)
    w.hold(None)
    w.draw()
    w.save()
    rec = _parse(w.fs.get(w.sidecar_path(1)))
    assert rec[0][3] == 0x74                                   # stored as LoadState gives it back
    w.loaded_pieces = [(0x1B0, 100, 0x74), (0x1B1, 110, 0x74)]
    w.e.call(w.e.dll_export("B200Layers_TestSetStep"), [1, 0x1B0, 0])
    w.load()
    w.draw()
    assert w.status()["applied"] == 1


def test_a_damaged_file_is_moved_aside_and_the_order_is_the_games(world):
    w = world
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)
    w.hold(None)
    w.draw()
    w.save()
    path = w.sidecar_path(1)
    good = w.fs.get(path)
    w.fs.put(path, good[:-1] + bytes([good[-1] ^ 1]))
    assert w.load() == 1 and w.status()["lastLoad"] == 5
    assert w.draw() == STOCK and w.step(0) == 0
    assert w.fs.get(path) is None
    assert w.fs.get(path[:-4] + ".unreadable-1.dat") is not None


def test_a_file_another_program_holds_is_never_replaced(world):
    w = world
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)
    w.hold(None)
    w.draw()
    w.save()
    before = w.fs.get(w.sidecar_path(1))
    w.fs.shut.add(w.fs.key(w.sidecar_path(1)))
    assert w.load() == 1 and w.status()["lastLoad"] == 6
    w.draw()
    assert w.save() == 1 and w.status()["lastSave"] == 4
    w.fs.shut.clear()
    assert w.fs.get(w.sidecar_path(1)) == before
    # read at last: the next save takes its layers over, and writes them again
    assert w.save() == 1 and w.status()["lastSave"] == 1
    assert w.load() == 1 and w.status()["lastLoad"] == 1
    w.draw()
    assert w.status()["applied"] == 1 and w.status()["steps"] == 1


def test_the_games_backup_gets_the_previous_file(world):
    w = world
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)                                                 # A: 11
    w.hold(None)
    w.draw()
    w.save()
    first = w.fs.get(w.sidecar_path(1))
    w.hold(0)
    w.draw()
    w.press(0)                                                 # A: 21
    w.hold(None)
    w.draw()
    w.save()
    backup = w.sidecar_path(1 + S.SAVE_BACKUP_OFFSET)
    assert w.fs.get(backup) == first and _parse(w.fs.get(w.sidecar_path(1)))[0][5] == 21
    # the player restores the game's backup: save 21 becomes save 1 again; its file is found beside the backup
    w.fs.put(w.save_path(1), w.fs.get(w.save_path(1 + S.SAVE_BACKUP_OFFSET)))
    assert w.load() == 1 and w.status()["lastLoad"] == 2
    w.draw()
    assert w.step(0) == 11


@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
@pytest.mark.parametrize("case", [test_a_damaged_file_is_moved_aside_and_the_order_is_the_games,
                                  test_the_games_backup_gets_the_previous_file],
                         ids=["damaged_set_aside", "backup"])
def test_a_deep_save_folder_keeps_its_file(built, delta, case):
    """A save folder so deep that the game's save path stays under MAX_PATH but the file, its temporary file, its
    backup's and its set-aside name are past it (260): each is written, read back, rotated with the save and set aside
    by its long form (runtime/native/common/long_path.h), exactly as in a short folder. Before it the ANSI calls failed
    there (ERROR_FILENAME_EXCED_RANGE): no file was written and every piece went back to the game's order."""
    from b200_time_emu import deep_folder
    w = World.__new__(World)
    w.folder = deep_folder(FOLDER) + "\\"
    World.__init__(w, built["test"], delta)
    assert len(w.save_path(21)) < 260 < len(w.sidecar_path(1)), (len(w.save_path(21)), len(w.sidecar_path(1)))
    case(w)
    assert not w.e.too_long, w.e.too_long                     # no ANSI call was ever given a path past its limit
    assert ("MoveFileExW", w.sidecar_path(1) + ".tmp", w.sidecar_path(1)) in w.e.long_calls


def test_a_short_write_says_so(world):
    """A write Windows cuts short (it says it wrote fewer bytes, and sets no error) is logged as one, never with a stale
    error left by an earlier call; the file before it is kept and its temporary file goes. Before it the line named
    whatever GetLastError held after CloseHandle (here an earlier call's ERROR_ACCESS_DENIED)."""
    from b200_time_emu import last_log
    w = world
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)
    w.hold(None)
    w.draw()
    assert w.save() == 1 and w.status()["lastSave"] == 1
    before = w.fs.get(w.sidecar_path(1))
    w.fs.short_write, w.fs.error = 40, 5                       # the error: an earlier call's, stale
    assert w.save() == 1 and w.status()["lastSave"] == 3
    assert w.fs.get(w.sidecar_path(1) + ".tmp") is None
    assert last_log(w.e, "B200Layers_TestLastLog") == \
        f"slot 1: the furniture layers file could not be written (a short write, 40 of {len(before)} bytes)"


def test_a_reset_save_never_brings_back_the_other_places_copy(world):
    """Codex, #775: the file is in both places (the save's own folder and the older one, an earlier copy). The player
    puts every piece back in the game's own order and saves: the router's copy rotates to the backup and none is
    written, so the earlier copy in the other place must go too, or the next load adopts it and the steps just
    cleared come back."""
    w = world
    own = FOLDER + "Virtual Families 2 Patcher\\Save 1\\Data\\Furniture Layers"
    for depth in range(1, 5):
        w.fs.dirs.add(w.fs.key("\\".join(own.split("\\")[:1 + depth + 1])))
    assert w.fs.key(own) in w.fs.dirs
    w.chain()
    w.hold(0)
    w.draw()
    w.press(0)                                                 # A: 11
    w.hold(None)
    w.draw()
    assert w.save() == 1 and w.status()["lastSave"] == 1
    mine = own + "\\Virtual Families 21.ldw.dat"
    side = w.fs.get(mine)
    assert side is not None and w.fs.get(w.sidecar_path(1)) is None      # written in the save's own folder
    w.fs.put(w.sidecar_path(1), side)                          # an earlier copy in the older place (a tie: own wins)
    w.hold(0)
    w.draw()
    w.press(4)                                                 # back to the game's own order
    w.hold(None)
    w.draw()
    assert w.step(0) == 0
    assert w.save() == 1 and w.status()["lastSave"] == 2       # no layers: no file written
    assert w.fs.get(mine) is None and w.fs.get(w.sidecar_path(1)) is None
    assert w.fs.get(own + "\\Virtual Families 221.ldw.dat") == side      # the backup's
    w.e.call(w.e.dll_export("B200Layers_TestSetStep"), [1, 0x1B0, 0])
    assert w.load() == 1 and w.status()["lastLoad"] == 4       # no file of this save
    assert w.draw() == STOCK and w.step(0) == 0


def test_a_save_with_no_layers_writes_no_file(world):
    w = world
    w.chain()
    w.draw()
    assert w.save() == 1 and w.status()["lastSave"] == 2
    assert w.fs.get(w.sidecar_path(1)) is None


def test_the_settings_file_is_left_to_the_game(world):
    w = world
    w.chain()
    w.draw()
    assert w.save(0) == 1 and w.load(0) == 1
    assert w.status()["lastSave"] == 0 and w.status()["lastLoad"] == 0


# ===================================================================== the shipped DLL's own install
@pytest.mark.parametrize("delta", DELTAS, ids=["at_link_address", "relocated"])
def test_the_shipped_dll_installs_itself(built, delta):
    w = World(built["release"], delta, startup=True)
    assert w.started == 1
    st = w.status()
    assert (st["magic"], st["version"], st["resolved"], st["installed"]) == (S.STATUS_MAGIC, 1, 1, 1)
    assert st["writeMask"] == 0b111 and st["protectMask"] == 0
    assert [va for va, _new in w.protects] == [w.call_site] * 2 + [w.vtable + S.GS_LOAD_VSLOT] * 2 + \
        [w.vtable + S.GS_SAVE_VSLOT] * 2
    assert [new for _va, new in w.protects] == [0x40, 0x02, 0x04, 0x02, 0x04, 0x02]
    assert w.e.read(w.call_site, 1) == b"\xE8" and w.e.read(w.call_site, 5) != w.stock[0]
    assert 0x30000000 <= w.e.r32(w.vtable + S.GS_LOAD_VSLOT) < 0x31000000
    assert 0x30000000 <= w.e.r32(w.vtable + S.GS_SAVE_VSLOT) < 0x31000000
    assert w.draw() == STOCK                                   # no step: the game's own order, through the stub
    assert w.keys() == {i: (PRIORITY << 16) + y for i, (_it, _x, y) in enumerate(PIECES)}
    assert w.e.call(w.e.dll_export(S.STARTUP_EXPORT)) == 1 and len(w.protects) == 6   # once only


def test_a_failed_write_takes_the_others_back(built):
    w = World(built["release"], startup=True, fail_protect={5})      # the save slot's page stays read-only
    assert w.started == 0
    st = w.status()
    assert st["resolved"] == 1 and st["installed"] == 0 and st["writeMask"] == 0
    assert (w.e.read(w.call_site, 5), w.e.r32(w.vtable + S.GS_LOAD_VSLOT),
            w.e.r32(w.vtable + S.GS_SAVE_VSLOT)) == w.stock


def test_another_dll_on_the_vtable_is_chained_to(built):
    """Scrollable Item Slots starts first and puts its own load and save handlers in the same two slots."""
    w = World(built["release"], plan=False)
    other = w.e.alloc(16)
    w.e.w32(w.vtable + S.GS_LOAD_VSLOT, other)                 # outside the executable: another DLL's handler
    w.e.w32(w.vtable + S.GS_SAVE_VSLOT, other + 4)
    assert w.e.call(w.e.dll_export(S.STARTUP_EXPORT)) == 1


@pytest.mark.parametrize("damage", [p.name for p in S.PINS])
def test_a_pin_that_is_not_found_installs_nothing(built, damage):
    w = World(built["release"], startup=True, damage=damage)
    assert w.started == 0
    st = w.status()
    assert st["resolved"] == 0 and st["installed"] == 0 and st["writeMask"] == 0
    assert w.protects == []
    assert (w.e.read(w.call_site, 5), w.e.r32(w.vtable + S.GS_LOAD_VSLOT),
            w.e.r32(w.vtable + S.GS_SAVE_VSLOT)) == w.stock


def test_the_step_index_gives_the_same_step_as_the_list_it_indexes(built):
    """FindStep asks an index of the steps by (id, item), made again only after a step changed: thousands of random
    sets, changes and removals (the list full at 512 too) and every step asked after each, against the list's own
    rule (the first entry with that id and item; a removed one takes the last one's place)."""
    import random
    w = World(built["test"], 0)
    e = w.e
    put, ask = e.dll_export("B200Layers_TestSetStep"), e.dll_export("B200Layers_TestStep")
    model: list[list[int]] = []                                # [id, item, step], as Steps holds them

    def set_step(i, item, step):
        e.call(put, [i & 0xFFFFFFFF, item & 0xFFFFFFFF, step & 0xFFFFFFFF])
        for k, (mi, mt, _s) in enumerate(model):
            if (mi, mt) == (i, item):
                if step:
                    model[k][2] = step
                else:
                    model[k] = model[-1]
                    model.pop()
                return
        if step and len(model) < S.FM_MAX_RECORDS:
            model.append([i, item, step])

    def step_of(i, item):
        got = e.call(ask, [i & 0xFFFFFFFF, item & 0xFFFFFFFF])
        return struct.unpack("<i", struct.pack("<I", got))[0]

    def want(i, item):
        return next((s for mi, mt, s in model if (mi, mt) == (i, item)), 0)

    rng = random.Random(1207)
    keys = [(rng.randrange(-3, 900), rng.choice([0x1B0, 0x1B1, 0x200, 7, -1, 0x7FFFFFFF])) for _ in range(700)]
    for i, item in keys[:600]:                                 # past the list's 512 places
        set_step(i, item, rng.randrange(-40, 40) or 1)
    assert len(model) == S.FM_MAX_RECORDS
    for i, item in keys:
        assert step_of(i, item) == want(i, item), (i, item)
    for round_ in range(1500):
        i, item = rng.choice(keys)
        set_step(i, item, rng.choice([0, 0, rng.randrange(-40, 40)]))
        for qi, qitem in [rng.choice(keys) for _ in range(3)] + [(i, item)]:
            assert step_of(qi, qitem) == want(qi, qitem), (round_, qi, qitem)
    for i, item in keys:
        assert step_of(i, item) == want(i, item), (i, item)
    assert w.status()["steps"] == len(model)
