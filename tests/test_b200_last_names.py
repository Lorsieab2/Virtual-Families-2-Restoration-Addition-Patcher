"""Last Names for the B200 executable (companion DLL vf2lastnames_b200.dll; the rules in src/vf2_last_names.py).

Layers (nothing here starts the game; there is no live test):

* always: the sites module, the DLL source, the headers, the executable generator and the exporter agree on the
  names, the folder, the ini, the loader and its place (right after the Family History DLL); the DLL source holds no
  game address; the pool header is a fresh render of vf2_last_names.POOL;
* with the B200 core executable (VF2_B200_CORE_EXE): capstone + pefile prove every pin, the sites header is a fresh
  render, a damaged executable is refused, and every executable of VF2_B200_MATRIX_GLOB resolves;
* with Visual Studio as well (VF2_VCVARS32): the DLL builds with /W4 /WX, and the REAL compiled test DLL runs inside
  unicorn over the REAL executable: its rules give what src/vf2_last_names.py gives, case by case; its resolver plans
  exactly the eight call retargets at the derived sites (at the link address and relocated), chains to another
  companion's handler and refuses a call into another function of the executable; and with the hooks installed the
  game's own CFamilyTree::AddOffspring and UpdateParents run through the handlers: a baby takes the parents' rule's
  last name, a married-in spouse a name from the pool, and the Family Tree records the whole name.
"""
from __future__ import annotations

import glob
import os
import random
import re
import shutil
import stat
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200lastnames"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_lastnames_sites as S  # noqa: E402
import gen_b200_lastnames_sites as LG  # noqa: E402
import vf2_game_text as T  # noqa: E402
import vf2_last_names as L  # noqa: E402

CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
VCVARS = os.environ.get("VF2_VCVARS32")
DELTAS = (0, 0x1A0000)


def core_exe_bytes() -> bytes:
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    return Path(CORE_EXE).read_bytes()


# ===================================================================== always
def test_the_pool_header_is_a_fresh_render():
    assert (SRC / "b200lastnames_pool.h").read_text() == LG.render_pool()
    text = (SRC / "b200lastnames_pool.h").read_text()
    assert f"kPoolCount = {len(L.POOL)}u" in text and f"kNameRoom = {L.ROOM}u" in text
    assert S.NAME_ROOM == L.ROOM


def test_the_sites_header_holds_the_pins():
    header = (SRC / "b200lastnames_sites.h").read_text()
    for pin in S.PINS:
        m = re.search(r"static const unsigned char lpin_%s\[\] = \{ ([^}]*) \};" % re.escape(pin.name), header)
        assert m, pin.name
        assert bytes(int(x, 16) for x in m.group(1).split(", ")) == pin.bytes, pin.name
    for name in S.CALL_HOOKS:
        assert f"LN_SITE_{name}" in header
    assert all(p.how == S.SEARCH for p in S.PINS)              # nothing found through a call another DLL retargets


def test_the_source_has_no_hard_coded_game_address():
    text = (SRC / "b200lastnames.cpp").read_text()
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
    found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
    assert not found, f"literal addresses in the module source: {found}"


def test_the_names_agree_everywhere():
    src = (SRC / "b200lastnames.cpp").read_text()
    assert S.STARTUP_EXPORT in src and S.STATUS_EXPORT in src and "vf2lastnames.ini" in src
    assert 'L"Patches", L"LastNames"' in src
    # <save folder>\Virtual Families 2 Patcher\Save <N>\Data\Last Names\Virtual Families 2 Last Names - Save <N>.dat
    # (DataPath, shared with the Number Names file: docs/NUMBER_NAMES.md)
    assert "Virtual Families 2 Patcher\\\\Save " in src and '"\\\\Data\\\\"' in src
    assert '"\\\\Virtual Families 2 "' in src and '" - Save "' in src
    assert 'KeptPath(slot, "Last Names", path, sizeof(path), 0)' in src      # LoadRecord: the record (or waiting file)
    assert "DataPath(slot, what, path, pcap)" in src                         # SidePaths
    assert "VF2 LAST NAMES v1" in src and L.RECORD_HEADER == "VF2 LAST NAMES v1"
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    assert 'LAST_NAMES_DLL_NAME = "vf2lastnames_b200.dll"' in gen and 'LAST_NAMES_INI_NAME = "vf2lastnames.ini"' in gen
    assert 'LAST_NAMES_FLAG_SECTION = ".vf2lnam"' in gen and 'GetProcAddress(module, "B200LastNames_Startup")' in gen
    # the loader: right after the Family History DLL (which requires the stock call targets)
    order = re.search(r"if \(gVF2FamilyHistory == 1\) VF2LoadFamilyHistoryDll\(\);\s*\r?\n\s*"
                      r"if \(gVF2LastNames == 1\) VF2LoadLastNamesDll\(\);", gen)
    assert order
    # the symbol's name, its declaration and the loader wrapper's test: no other generated code reads the byte
    assert gen.count("gVF2LastNames") == 3 and gen.count("gVF2LastNames ==") == 1
    assert gen.count("VF2LoadLastNamesDll") == 2 and '"__VF2_LAST_NAMES_RELATIVE_PATH__"' in gen
    assert gen.index("    patch_family_history_manifest(manifest)\n") < gen.index("    patch_last_names_manifest(manifest)\n")
    exp = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    assert '"last_names": ".vf2lnam"' in exp and 'LAST_NAMES_INI_TEXT = "[Patches]\\r\\nLastNames=1\\r\\n"' in exp
    assert '"id": "last_names"' in exp and "**Needs no other patch.**" in exp


def test_the_exporter_ships_the_dll_only_with_the_loader(tmp_path):
    import export_offline_patch_bundle as X
    assert X.last_names_asset_patches(tmp_path, None, {}) == []          # B210 and earlier: no loader, no records
    contract = {"LastNames": {"companion_dll": X.LAST_NAMES_DLL_NAME, "companion_ini": X.LAST_NAMES_INI_NAME}}
    with pytest.raises(ValueError, match="--last-names-dll"):
        X.last_names_asset_patches(tmp_path, None, contract)
    with pytest.raises(ValueError, match="another companion file"):
        X.last_names_asset_patches(tmp_path, None, {"LastNames": {"companion_dll": "x.dll",
                                                                  "companion_ini": X.LAST_NAMES_INI_NAME}})
    row = next(s for s in X.SETTINGS if s["id"] == "last_names") if hasattr(X, "SETTINGS") else None
    if row is not None:
        assert row["default"] is True and row["category"] == "optional"


def test_docs_describe_the_patch_and_the_window():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    log = (ROOT / "Transparency Log.txt").read_text(encoding="utf-8")
    howto = (ROOT / "How to Use.txt").read_text(encoding="utf-8")
    for text in (readme, log, howto):
        assert "Last Names" in text
    for text in (readme, log):
        assert "vf2lastnames_b200.dll" in text and ".vf2lnam" in text
    assert (ROOT / "docs" / "LAST_NAMES.md").is_file()


# ===================================================================== with the core exe
def test_every_site_is_proved_against_the_b200_executable():
    model = LG.validate(core_exe_bytes())
    assert (SRC / "b200lastnames_sites.h").read_text() == LG.render_header(model)


def test_a_damaged_executable_is_refused():
    data = bytearray(core_exe_bytes())
    exe = LG.G.Exe(bytes(data))
    pin = S.PINS[0]
    # the byte after the call in the first birth site (not a wildcard)
    off = next(i for i, (b, m) in enumerate(zip(pin.bytes, LG.G.pin_mask(pin, exe))) if not m and i > 0x14)
    for _name, va, raw, _ch, _vs in exe.sections:
        if va <= pin.va < va + len(raw):
            sect = next(s for s in exe.pe.sections if s.VirtualAddress + exe.base == va)
            data[sect.PointerToRawData + pin.va - va + off] ^= 0xFF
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
    target = RUNTIME / "build" / ("vf2lastnames_b200_test.dll" if kind == "test" else "vf2lastnames_b200.dll")
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200lastnames.bat")] + ([kind] if kind else []),
                       capture_output=True, text=True, env=dict(os.environ))
    assert r.returncode == 0, r.stdout + r.stderr
    assert target.is_file()
    copy = out_dir / target.name
    shutil.copyfile(target, copy)
    return copy


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    core_exe_bytes()
    out = tmp_path_factory.mktemp("lastnames")
    return {"test": _build("test", out), "release": _build("", out)}


def test_the_shipped_build_has_no_test_entry_points(built):
    data = built["release"].read_bytes()
    assert b"B200LastNames_Startup" in data and b"B200LastNames_TestPlan" not in data
    assert b"B200LastNames_TestPlan" in built["test"].read_bytes()


class World:
    """The REAL core executable and the REAL test DLL in one emulated process."""

    def __init__(self, dll, delta=0, numbers=None):
        from b200_time_emu import Emu
        self.e = Emu(CORE_EXE, str(dll), delta)
        self.delta = delta
        self.files: dict[str, bytes] = {}
        self.ini = 1
        # Number Duplicate Names Automatically (tests/test_b200_number_names.py): a stand-in for vf2numbers_b200.dll
        # turns vf2numbers.ini on; without one it is off and the DLL loads nothing.
        self.numbers = numbers
        self.loaded: list[str] = []
        e = self.e
        handles = {}

        def module_name(emu):
            out = emu.arg(1)
            path = "C:\\Game\\Virtual Families 2 Patcher Files\\vf2lastnames_b200.dll"
            emu.write(out, (path + "\0").encode("utf-16-le"))
            return len(path), 12

        def create(emu):
            path = emu.cstr(emu.arg(0)).lower()
            disposition = emu.arg(4)
            if disposition == 3 and path not in self.files:
                return 0xFFFFFFFF, 28
            h = 0x100 + 4 * len(handles)
            handles[h] = {"path": path, "data": bytearray(self.files.get(path, b"")) if disposition == 3 else bytearray(),
                          "pos": 0}
            return h, 28

        def read_file(emu):
            st = handles[emu.arg(0)]
            n = emu.arg(2)
            chunk = bytes(st["data"][st["pos"]:st["pos"] + n])
            st["pos"] += len(chunk)
            if chunk:
                emu.write(emu.arg(1), chunk)
            emu.w32(emu.arg(3), len(chunk))
            return 1, 20

        def write_file(emu):
            st = handles[emu.arg(0)]
            st["data"] += emu.read(emu.arg(1), emu.arg(2))
            emu.w32(emu.arg(3), emu.arg(2))
            self.files[st["path"]] = bytes(st["data"])
            return 1, 20

        def move(emu):
            src, dst = emu.cstr(emu.arg(0)).lower(), emu.cstr(emu.arg(1)).lower()
            self.files[dst] = self.files.pop(src)
            return 1, 12

        def protect(emu):
            emu.w32(emu.arg(3), 0x20)
            return 1, 16

        def profile_int(emu):
            if emu.wstr(emu.arg(1)) == "NumberNamesAutomatically":
                return (1 if self.numbers is not None else 0), 16
            return self.ini, 16

        def load_library(emu):
            path = emu.wstr(emu.arg(0))
            self.loaded.append(path)
            ok = self.numbers is not None and self.numbers.loads and path.lower().endswith("\\vf2numbers_b200.dll")
            return (0x6E000000 if ok else 0), 4

        e.imports.update({
            "GetModuleFileNameW": module_name,
            "GetPrivateProfileIntW": profile_int,
            "LoadLibraryW": load_library,
            "QueryPerformanceCounter": lambda emu: (emu.write(emu.arg(0), struct.pack("<Q", 12345)), (1, 4))[1],
            "GetTickCount": lambda emu: (777, 0),
            "VirtualProtect": protect,
            "FlushInstructionCache": lambda emu: (1, 12),
            "GetCurrentProcess": lambda emu: (0xFFFFFFFF, 0),
            "CreateFileA": create, "ReadFile": read_file, "WriteFile": write_file,
            "CloseHandle": lambda emu: (1, 4), "CreateDirectoryA": lambda emu: (1, 8),
            "GetFileAttributesA": lambda emu: (0x80 if emu.cstr(emu.arg(0)).lower() in self.files else 0xFFFFFFFF, 4),
            "MoveFileExA": move, "DeleteFileA": lambda emu: (self.files.pop(emu.cstr(emu.arg(0)).lower(), None), (1, 4))[1],
        })
        if numbers is not None:
            e.dyn_procs.update({"B200Numbers_Next": numbers.next, "B200Numbers_Numeral": numbers.numeral,
                                "B200Numbers_Given": numbers.given})

    def x(self, name):
        return self.e.dll_export(name)

    def cbuf(self, data: bytes, extra=64):
        p = self.e.alloc(len(data) + extra)
        self.e.write(p, data + b"\0")
        return p

    def text(self, p, n=64) -> bytes:
        return self.e.read(p, n).split(b"\0", 1)[0]


def _stored(s: str) -> bytes:
    return T.encode(s)


@pytest.fixture(scope="module")
def world(built):
    return World(built["test"])


def test_the_dlls_rules_are_the_patchers(world):
    w, e = world, world.e
    birth = w.x("B200LastNames_TestBirth")
    out = e.alloc(64)

    def dll_birth(rule, dad, mum, known, first, used=(), seed=1):
        e.call(w.x("B200LastNames_TestSeed"), [seed])
        blob = b"".join(_stored(u) + b"\0" for u in used) + b"\0"
        n = e.call(birth, [ord(rule), w.cbuf(_stored(dad)), w.cbuf(_stored(mum)), known, w.cbuf(_stored(first)),
                           w.cbuf(blob), out])
        return T.decode(e.read(out, n)) if n else ""

    py = lambda rule, dad, mum, known, first, used=(): L.birth_last_name(  # noqa: E731
        {"f": "father", "m": "mother", "r": "random", "l": "list", "v": "village"}[rule], dad, mum, bool(known),
        first, set(used), random.Random(0))
    for rule, dad, mum, known in (("f", "Lee", "Bo", 1), ("f", "", "Bo", 1), ("f", "Lee", "Bo", 0), ("m", "Lee", "Bo", 1),
                                  ("m", "Lee", "", 1), ("r", "Lee", "", 1), ("r", "", "Bo", 1), ("r", "", "", 1),
                                  ("r", "Lee", "Bo", 0)):
        assert dll_birth(rule, dad, mum, known, "Cid") == py(rule, dad, mum, known, "Cid"), (rule, dad, mum, known)
    # 50:50: both, over many seeds; the lists: only names that fit, every one of them reachable
    assert {dll_birth("r", "Lee", "Bo", 1, "Cid", seed=s) for s in range(1, 60)} == {"Lee", "Bo"}
    drawn = {dll_birth("l", "", "", 1, "A" * 10, seed=s) for s in range(1, 4000)}
    assert drawn == {n for n in L.POOL if L.fits("A" * 10, n)}
    assert dll_birth("l", "", "", 1, "A" * 17) == ""
    used = ("Lee", "Bo", "Cavendish")
    assert {dll_birth("v", "", "", 1, "Cid", used, seed=s) for s in range(1, 300)} == set(used)
    assert {dll_birth("v", "", "", 1, "A" * 12, used, seed=s) for s in range(1, 300)} == {"Lee", "Bo"}
    assert dll_birth("v", "", "", 1, "Cid", ()) in L.POOL
    # where each came from, for the Family History's "Last name from:" line
    from_ = lambda: e.cstr(e.call(w.x("B200LastNames_TestFrom"), []))  # noqa: E731
    for args, said in ((("f", "Lee", "Bo", 1), "The father"), (("f", "Lee", "Bo", 0), "The mother (the father is unknown)"),
                       (("m", "Lee", "Bo", 1), "The mother"), (("r", "Lee", "", 1), "The father"),
                       (("r", "", "Bo", 1), "The mother"), (("r", "Lee", "Bo", 0), "The mother (the father is unknown)"),
                       (("l", "", "", 1), "The list of last names"), (("v", "", "", 1), "The list of last names")):
        dll_birth(*args, "Cid")
        assert from_() == said, args
    for s in range(1, 30):
        got = dll_birth("r", "Lee", "Bo", 1, "Cid", seed=s)
        assert from_() == ("The father (50:50)" if got == "Lee" else "The mother (50:50)")
    dll_birth("v", "", "", 1, "Cid", ("Cavendish",))
    assert from_() == "The names the family has ever used"
    # decide: an own rule wins, agreement, a coin for disagreement, the family's, the default
    decide = w.x("B200LastNames_TestDecide")
    assert e.call(decide, [ord("m"), 0, ord("f")]) == ord("m")
    assert e.call(decide, [0, ord("l"), ord("f")]) == ord("l")
    assert e.call(decide, [0, 0, ord("v")]) == ord("v")
    assert e.call(decide, [0, 0, 0]) == ord("f")
    picks = set()
    for s in range(1, 40):
        e.call(w.x("B200LastNames_TestSeed"), [s])
        picks.add(e.call(decide, [ord("f"), ord("m"), ord("v")]))
    assert picks == {ord("f"), ord("m")}


@pytest.mark.parametrize("name, last, want", [
    ("Ann", "Lee", "Ann Lee"), ("A" * 14, "Lee", "A" * 14 + " Lee"), ("A" * 15, "Lee", "A" * 15),
    ("Ann Smith", "Lee", "Ann Smith"), ("Maximilianus F...", "Lee", "Maximilianus F..."),
    ("Élodie", "Ñúñez", "Élodie Ñúñez"), ("日本日本", "日本", "日本日本"), ("日本日本", "Lee", "日本日本 Lee"),
    ("Ann", "100%", "Ann"),
])
def test_the_dll_appends_exactly_as_the_patcher(world, name, last, want):
    w, e = world, world.e
    field = e.alloc(32)
    e.write(field, T.field_bytes(name, 25))
    e.call(w.x("B200LastNames_TestAppend"), [field, w.cbuf(_stored(last))])
    assert T.decode(w.text(field, 25)) == want == L.appended(name, last)


def test_the_dll_reads_the_record_as_the_patcher(world):
    w, e = world, world.e
    rec = L.Record("mother", {("Ann Lee", 3, 4, "Female"): "list", ("Élodie", 1, 2, "Female"): "village"},
                   {"Mary Ann"}, {"Lee", "Bo", "Ñúñez"}, ["later\tline"])
    data = L.render_record(rec)
    info, last = e.alloc(32), e.alloc(64)

    def read(name, head=3, body=4, gender=1, text=data):
        e.call(w.x("B200LastNames_TestRecord"), [w.cbuf(text), len(text), w.cbuf(_stored(name)), head, body, gender,
                                                  info, last])
        return [e.r32(info + 4 * i) for i in range(6)], T.decode(w.text(last))

    got, carried = read("Ann Lee")
    assert got[:5] == [1, ord("m"), 2, 1, 3] and got[5] == ord("l") and carried == "Lee"
    assert read("Élodie", 1, 2)[0][5] == ord("v")
    assert read("Ann Lee", 3, 4, 0)[0][5] == 0                  # another sex: no own rule
    assert read("Mary Ann")[1] == "" and read("Mary Ann Lee II")[1] == "Lee" and read("Ann Lee II")[1] == "Lee"
    assert read("Ann")[1] == ""
    clash = b"VF2 LAST NAMES v1\nperson\tAnn\t3\t4\tF\tlist\nperson\tAnn\t3\t4\tF\tmother\n"
    assert read("Ann", text=clash)[0][2] == 0 and L.parse_record(clash.decode()).own == {}
    assert read("Ann", text=b"VVFP LAST NAMES v1 game=1\nrule\tmother\n")[0][:2] == [0, 0]


def test_an_own_rule_follows_a_sex_change(world):
    """Change Sex and Gender Presentation tells the DLL (VvfpFamilyMemberSexChanged, game 2): the person's own-rule
    line (name, head, body and the old sex) takes the new sex; nobody else's line, and nothing else, changes."""
    w, e = world, world.e
    rec = L.Record("father", {("Élodie Lee", 3, 4, "Female"): "mother", ("Élodie Lee", 3, 5, "Female"): "list",
                              ("Bob", 7, 8, "Male"): "random"}, set(), {"Lee"}, [],
                   {("Élodie Lee", 3, 4, "Female"), ("Élodie Lee", 3, 5, "Female")})
    data = L.render_record(rec)
    buf = w.cbuf(data)

    def change(name, head, body, old, new):
        return e.call(w.x("B200LastNames_TestSexChanged"), [buf, w.cbuf(_stored(name)), head, body, old, new])

    assert change("Élodie Lee", 3, 4, 1, 0) == 2                    # her own rule, and the last name given to her
    after = L.parse_record(w.text(buf, len(data) + 1).decode("utf-8"))
    assert after.own == {("Élodie Lee", 3, 4, "Male"): "mother", ("Élodie Lee", 3, 5, "Female"): "list",
                         ("Bob", 7, 8, "Male"): "random"}
    assert after.given == {("Élodie Lee", 3, 4, "Male"), ("Élodie Lee", 3, 5, "Female")}
    assert change("Élodie Lee", 3, 4, 1, 0) == 0                    # she is not female now: nothing
    assert change("Élodie Lee", 3, 4, 0, 1) == 2 and w.text(buf, len(data) + 1) == data
    src = (ROOT / "runtime" / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    assert "VvfpFamilyMemberSexChanged(int game, int slot, int oldSex, int newSex)" in src
    assert '"B200Gender_Villager"' in src
    gender = (ROOT / "runtime" / "native" / "b200gender" / "b200gender.cpp").read_text(encoding="utf-8")
    assert "B200Gender_Villager(int slot)" in gender


def test_an_own_rule_follows_a_reset_to_original(world):
    """Reset to original tells the DLL (B200LastNames_LookChanged): the person's own-rule line (name, the old head and
    body, their sex) takes the new head and body; nobody else's line, and nothing else, changes."""
    w, e = world, world.e
    rec = L.Record("father", {("Élodie Lee", 3, 4, "Female"): "mother", ("Élodie Lee", 3, 5, "Female"): "list",
                              ("Élodie Lee", 3, 4, "Male"): "father", ("Bob", 7, 8, "Male"): "random"},
                   set(), {"Lee"}, [], {("Élodie Lee", 3, 4, "Female"), ("Élodie Lee", 3, 4, "Male")})
    data = L.render_record(rec)
    src_buf = w.cbuf(data)
    room = len(data) + 64
    out = w.cbuf(b"\0" * room)

    def change(name, sex, old_head, old_body, head, body):
        return e.call(w.x("B200LastNames_TestLookChanged"),
                      [src_buf, out, room, w.cbuf(_stored(name)), sex, old_head, old_body, head, body])

    assert change("Élodie Lee", 1, 3, 4, 12, 40) == 2
    after = L.parse_record(w.text(out, room).decode("utf-8"))
    assert after.own == {("Élodie Lee", 12, 40, "Female"): "mother", ("Élodie Lee", 3, 5, "Female"): "list",
                         ("Élodie Lee", 3, 4, "Male"): "father", ("Bob", 7, 8, "Male"): "random"}
    assert after.given == {("Élodie Lee", 12, 40, "Female"), ("Élodie Lee", 3, 4, "Male")}
    assert after.rule == rec.rule and after.used == rec.used
    assert change("Élodie Lee", 1, 9, 9, 12, 40) == 0                # no line of that look: nothing
    src = (ROOT / "runtime" / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    assert "B200LastNames_LookChanged(const unsigned char *villager, int oldHead," in src
    orig = (ROOT / "runtime" / "native" / "b200origlook" / "b200origlook.cpp").read_text(encoding="utf-8")
    assert '"B200LastNames_LookChanged"' in orig


@pytest.mark.parametrize("delta", DELTAS)
def test_the_plan_is_the_eight_calls(built, delta):
    w = World(built["test"], delta)
    e = w.e
    out, sites = e.alloc(4 * 40), e.alloc(4 * 32)
    assert e.call(w.x("B200LastNames_TestPlan"), [1, out, sites]) == 1
    model = LG.validate(core_exe_bytes())
    want = LG.resolve(LG.G.Exe(core_exe_bytes()), model)
    got = {name: e.r32(sites + 4 * i) for i, name in enumerate(model.sites)}
    for name, va in want.items():
        assert got[name] == va + delta, name              # every site and global, relocated with the image
    assert e.r32(out + 4) == len(S.CALL_HOOKS)
    hooked = [e.r32(out + 8 + 8 * i) for i in range(len(S.CALL_HOOKS))]
    assert hooked == [got[name] for name in S.CALL_HOOKS]
    handlers = [e.r32(out + 12 + 8 * i) for i in range(len(S.CALL_HOOKS))]
    assert all(0x30000000 <= h < 0x31000000 for h in handlers) and len(set(handlers)) == len(handlers)
    assert e.call(w.x("B200LastNames_TestPlan"), [0, out, sites]) == 0                 # the setting off


def test_a_call_another_companion_retargeted_is_chained_and_one_into_the_game_is_refused(built):
    w = World(built["test"])
    e = w.e
    out, sites = e.alloc(4 * 40), e.alloc(4 * 32)
    e.call(w.x("B200LastNames_TestPlan"), [1, out, sites])
    model = LG.validate(core_exe_bytes())
    marriage = e.r32(sites + 4 * model.sites.index("CALL_MARRIAGE"))
    original = e.read(marriage, 5)
    outside = e.fake_code(b"\xC2\x08\x00")                        # another companion's handler (outside the image)
    e.write(marriage, b"\xE8" + struct.pack("<i", outside - (marriage + 5)))
    assert e.call(w.x("B200LastNames_TestPlan"), [1, out, sites]) == 1
    inside = e.a(0x401000)
    e.write(marriage, b"\xE8" + struct.pack("<i", inside - (marriage + 5)))
    assert e.call(w.x("B200LastNames_TestPlan"), [1, out, sites]) == -1 & 0xFFFFFFFF
    e.write(marriage, original)


# ---- the handlers, with the game's own Family Tree code
NAME, GENDER, HEAD, BODY, SLOT = S.VILLAGER_NAME, S.VILLAGER_GENDER, S.VILLAGER_HEAD, S.VILLAGER_BODY, S.VILLAGER_SLOT
SAVE_FOLDER = "C:\\Users\\Tester\\Documents\\LDW\\VF2 Test"


class Family:
    """A family in the emulated game: the Family Tree global's generation 1 (a mother and a father), the game state
    (slot 2, its save path through the vtable's MakeGameStatePath), and the villagers."""

    def __init__(self, w: World, sites: dict):
        self.w, e = w, w.e
        self.tree = sites["FAMILY_TREE"]
        e.write(self.tree, bytes(4 + 30 * S.FAMILY_RECORD_SIZE + 8))
        e.w32(self.tree + S.TREE_GENERATIONS_FIELD, 1)
        self.rec = self.tree + 1 * S.FAMILY_RECORD_SIZE - S.FAMILY_RECORD_BASE
        e.write(self.rec, b"\x01")
        gs = e.alloc(0x26000)
        vt = e.alloc(0x100)
        path = w.cbuf((SAVE_FOLDER + "\\Virtual Families 22.ldw").encode("latin-1"))
        make_path = e.fake_code(b"\xC2\x04\x00")
        e.seam_live(make_path, lambda emu: (path, 4))
        e.w32(vt + S.LDW_PATH_VSLOT, make_path)
        e.w32(gs, vt)
        e.w32(gs + S.GAME_STATE_SLOT, 2)
        e.w32(sites["GAME_STATE_INSTANCE"], gs)
        self.villagers = []

    def villager(self, name, gender, head, body, slot):
        e = self.w.e
        v = e.alloc(0x1CC10)
        e.write(v + NAME, T.field_bytes(name, 25))
        e.w32(v + GENDER, gender)
        e.w32(v + HEAD, head)
        e.w32(v + BODY, body)
        e.w32(v + SLOT, slot)
        return v

    def peep(self, k, name, gender, head, body, slot):
        e = self.w.e
        p = self.rec + (S.RECORD_PARENT1 if k == 0 else S.RECORD_PARENT2)
        e.write(p, T.field_bytes(name, 25))
        e.write(p + S.PEEP_VALID, b"\x01")
        e.w32(p + S.PEEP_GENDER, gender)
        e.w32(p + S.PEEP_HEAD, head)
        e.w32(p + S.PEEP_BODY, body)
        e.w32(p + S.PEEP_SLOT, slot)

    def name(self, v):
        return T.decode(self.w.text(v + NAME, 25))

    def child_record(self, k):
        return T.decode(self.w.text(self.rec + S.RECORD_CHILDREN + k * S.PEEP_RECORD_SIZE, 25))


def _installed(built, numbers=None):
    w = World(built["test"], numbers=numbers)
    e = w.e
    out, sites_buf = e.alloc(4 * 40), e.alloc(4 * 32)
    e.call(w.x("B200LastNames_TestPlan"), [1, out, sites_buf])
    # the sites in the model's order (LG.Model.sites); the DLL found them itself, so this runs on any executable
    # the DLL resolves (the B200 core, or a newer build's)
    sites = {name: e.r32(sites_buf + 4 * i) for i, name in enumerate(S.ADDRESS_CONSTANTS)}
    e.call(w.x("B200LastNames_Startup"))
    assert e.r32(w.x("B200LastNames_Status") + 16) == 1          # installed
    return w, sites


def _record_path():
    return (SAVE_FOLDER + "\\Virtual Families 2 Patcher\\Save 2\\Data\\Last Names\\"
            "Virtual Families 2 Last Names - Save 2.dat").lower()


def _handler(w, site):
    e = w.e
    assert e.read(site, 1) == b"\xE8"
    return site + 5 + struct.unpack("<i", e.read(site + 1, 4))[0]


def test_a_baby_takes_the_family_name_and_the_tree_records_it(built):
    w, sites = _installed(built)
    e = w.e
    fam = Family(w, sites)
    mum = fam.villager("Ann Bo", 1, 3, 4, 0)
    e.w32(mum + S.VILLAGER_FATHER_HEAD, 7)
    e.w32(mum + S.VILLAGER_FATHER_BODY, 8)
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    fam.peep(1, "Bob Lee", 0, 7, 8, 1)
    baby = fam.villager("Cid", 0, 5, 6, 2)
    # no record: From the father
    assert e.call(_handler(w, sites["CALL_BIRTH1"]), [baby], ecx=fam.tree, edi=mum) & 0xFF == 1
    assert fam.name(baby) == "Cid Lee" and fam.child_record(0) == "Cid Lee"
    assert "lee" in w.files[_record_path()].decode().lower()       # the name the family used is kept
    # From the mother (the record), the second baby
    w.files[_record_path()] = L.render_record(L.Record("mother"))
    twin = fam.villager("Dee", 1, 5, 6, 3)
    e.call(_handler(w, sites["CALL_BIRTH2"]), [twin], ecx=fam.tree, edi=mum)
    assert fam.name(twin) == "Dee Bo" and fam.child_record(1) == "Dee Bo"
    # the father's own rule beats the family's
    w.files[_record_path()] = L.render_record(L.Record("mother", {("Bob Lee", 7, 8, "Male"): "father"}))
    third = fam.villager("Eve", 1, 5, 6, 4)
    e.call(_handler(w, sites["CALL_BIRTH3"]), [third], ecx=fam.tree, edi=mum)
    assert fam.name(third) == "Eve Lee"
    # a father the mother's stored looks do not name: unknown, so the mother's
    e.w32(mum + S.VILLAGER_FATHER_HEAD, 99)
    w.files[_record_path()] = L.render_record(L.Record("father"))
    fourth = fam.villager("Fay", 1, 5, 6, 5)
    e.call(_handler(w, sites["CALL_BIRTH1"]), [fourth], ecx=fam.tree, edi=mum)
    assert fam.name(fourth) == "Fay Bo"
    # a name too long for any last name stays as it is
    e.w32(mum + S.VILLAGER_FATHER_HEAD, 7)
    long = fam.villager("Maximilianusss", 0, 5, 6, 6)                # 14 + " Lee" = 18: fits
    e.call(_handler(w, sites["CALL_BIRTH1"]), [long], ecx=fam.tree, edi=mum)
    assert fam.name(long) == "Maximilianusss Lee"


def test_a_spouse_arrives_with_a_name_from_the_pool_and_an_adopted_child_takes_the_familys(built):
    w, sites = _installed(built)
    e = w.e
    fam = Family(w, sites)
    head = fam.villager("Ann Bo", 1, 3, 4, 0)
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    spouse = fam.villager("Bob", 0, 7, 8, 1)
    e.call(_handler(w, sites["CALL_MARRIAGE"]), [spouse, head], ecx=fam.tree)
    first, _, last = fam.name(spouse).partition(" ")
    assert first == "Bob" and last in L.POOL
    assert fam.name(head) == "Ann Bo"                               # the family member keeps her name
    p2 = fam.rec + S.RECORD_PARENT2
    assert T.decode(w.text(p2, 25)) == fam.name(spouse)              # the game's UpdateParents copied the whole name
    # the owner, 2026-12-03: an adopted child takes the family's last name, as the couple's baby would
    child = fam.villager("Gus", 0, 9, 9, 2)
    e.call(_handler(w, sites["CALL_ADOPTION"]), [child], ecx=fam.tree)
    assert fam.name(child) == f"Gus {last}" and fam.child_record(0) == fam.name(child)     # From the father
    w.files[_record_path()] = L.render_record(L.Record("mother"))
    girl = fam.villager("Ida", 1, 9, 9, 4)
    e.call(_handler(w, sites["CALL_LITTLE_VISITOR2"]), [girl], ecx=fam.tree)
    assert fam.name(girl) == "Ida Bo"
    typed = fam.villager("Hal Smith", 0, 9, 8, 3)                    # typed with a last name: kept
    e.call(_handler(w, sites["CALL_LITTLE_VISITOR1"]), [typed], ecx=fam.tree)
    assert fam.name(typed) == "Hal Smith"


def test_story_add_children_gives_the_born_or_the_adopted_last_name(built):
    """Story / Cheat Upgrades' Add children (the owner's item #12): the executable asks B200LastNames_Spawned before
    AddOffspring copies the name into the tree (its own call, which no hook here sees). Spawn child in house (adopted
    0): the parents' rule, as a baby of theirs, from the parents in the house only (one alone stands for both), and no
    family name when the rule gives none; Spawn outside child in house (adopted 1): the family's last name, as an
    adopted child's. A typed name with a space keeps it as it is."""
    w, sites = _installed(built)
    e = w.e
    spawned = w.x("B200LastNames_Spawned")
    fam = Family(w, sites)
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    fam.peep(1, "Bob Lee", 0, 7, 8, 1)
    kid = fam.villager("Cid", 0, 5, 6, 2)
    assert e.call(spawned, [kid, 0, 0, 1]) == 1 and fam.name(kid) == "Cid Lee"        # From the father
    solo = fam.villager("Dee", 1, 5, 6, 3)
    assert e.call(spawned, [solo, 0, 0, 0]) == 1 and fam.name(solo) == "Dee Bo"       # Ann alone: hers
    his = fam.villager("Eli", 0, 5, 6, 4)
    assert e.call(spawned, [his, 0, 1, 1]) == 1 and fam.name(his) == "Eli Lee"        # Bob alone: his
    adoptee = fam.villager("Gus", 0, 9, 9, 5)
    assert e.call(spawned, [adoptee, 1, 0xFFFFFFFF, 0xFFFFFFFF]) == 1 and fam.name(adoptee) == "Gus Lee"
    typed = fam.villager("Hal Smith", 0, 9, 8, 6)
    assert e.call(spawned, [typed, 1, 0xFFFFFFFF, 0xFFFFFFFF]) == 0 and fam.name(typed) == "Hal Smith"
    # From the father, and he has none: an adopted child takes the founder's, a child of theirs none (as a birth)
    none = Family(w, sites)
    none.peep(0, "Ann Bo", 1, 3, 4, 0)
    none.peep(1, "Bob", 0, 7, 8, 1)
    born = none.villager("Ivy", 1, 9, 9, 7)
    assert e.call(spawned, [born, 0, 0, 1]) == 0 and none.name(born) == "Ivy"
    taken = none.villager("Jo", 1, 9, 9, 8)
    assert e.call(spawned, [taken, 1, 0xFFFFFFFF, 0xFFFFFFFF]) == 1 and none.name(taken) == "Jo Bo"
    src = (ROOT / "runtime" / "native" / "b200lastnames" / "b200lastnames.cpp").read_text(encoding="utf-8")
    assert "if (!B200LastNames_Status.installed || !villager) return 0;" in src


def test_an_adopted_child_whose_rule_gives_none_takes_the_founders_last_name(built):
    w, sites = _installed(built)
    e = w.e
    fam = Family(w, sites)
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    fam.peep(1, "Bob", 0, 7, 8, 1)                                   # From the father, and he has none
    child = fam.villager("Gus", 0, 9, 9, 2)
    e.call(_handler(w, sites["CALL_ADOPTION"]), [child], ecx=fam.tree)
    assert fam.name(child) == "Gus Bo"
    alone = Family(w, sites)                                          # a founder with no spouse: his, by the rule
    alone.peep(0, "Cy Ray", 0, 3, 4, 0)
    kid = alone.villager("Jo", 1, 9, 9, 5)
    e.call(_handler(w, sites["CALL_LITTLE_VISITOR1"]), [kid], ecx=alone.tree)
    assert alone.name(kid) == "Jo Ray"


def test_an_adopted_child_of_a_same_sex_couple_uses_both_parents(built):
    """Codex review of #573: with Allow Same-Sex Marriage, both parents count, in the tree's order (as the window's
    vf2_genealogy._parents_by_sex): two women, the second stands as the father; each parent's own rule is found by
    their own sex."""
    w, sites = _installed(built)
    e = w.e
    fam = Family(w, sites)
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    fam.peep(1, "Cy Ray", 1, 5, 6, 1)
    child = fam.villager("Gus", 0, 9, 9, 2)
    e.call(_handler(w, sites["CALL_ADOPTION"]), [child], ecx=fam.tree)
    assert fam.name(child) == "Gus Ray", "From the father: the second woman stands as the father"
    w.files[_record_path()] = L.render_record(L.Record("father", {("Cy Ray", 5, 6, "Female"): "mother"}))
    girl = fam.villager("Ida", 1, 9, 9, 3)
    e.call(_handler(w, sites["CALL_LITTLE_VISITOR1"]), [girl], ecx=fam.tree)
    assert fam.name(girl) == "Ida Bo", "her own rule, found by her own sex, reaches the decision"


def test_a_new_family_sets_the_earlier_familys_record_aside(built):
    """With or without the Family History DLL, a new family (StartFamilyTree) starts with the default rules: the
    earlier family's record is moved aside, never deleted, and the founder's name starts the new one (Codex review
    of #553)."""
    w = World(built["test"])
    e = w.e
    out, sites_buf = e.alloc(4 * 40), e.alloc(4 * 32)
    e.call(w.x("B200LastNames_TestPlan"), [1, out, sites_buf])
    sites = {name: e.r32(sites_buf + 4 * i) for i, name in enumerate(S.ADDRESS_CONSTANTS)}
    stub = e.fake_code(b"\xB0\x01\xC2\x04\x00")             # another companion's handler: mov al, 1; ret 4
    site = sites["CALL_NEW_FAMILY"]
    e.write(site, b"\xE8" + struct.pack("<i", stub - (site + 5)))
    e.call(w.x("B200LastNames_Startup"))
    assert e.r32(w.x("B200LastNames_Status") + 16) == 1
    fam = Family(w, sites)
    earlier = L.render_record(L.Record("mother", {("Ann Bo", 3, 4, "Female"): "list"}, used={"Bo"}))
    w.files[_record_path()] = earlier
    founder = fam.villager("Zoe", 1, 2, 2, 0)
    assert e.call(_handler(w, site), [founder], ecx=fam.tree) & 0xFF == 1
    aside = _record_path()[:-4] + " (earlier family).dat"
    assert w.files[aside] == earlier
    first, _, last = fam.name(founder).partition(" ")
    assert first == "Zoe" and last in L.POOL
    now = L.parse_record(w.files[_record_path()].decode("utf-8"))
    assert now.rule is None and now.own == {} and now.used == {last}


# ---- the owner, 2026-12-08: "make sure vf follows the last name rules i set!!! it still inherits from the father even
# when its set otherwise". Every route a person gets a last name in play, by every rule, through the installed hooks and
# the game's own CFamilyTree::AddOffspring / UpdateParents: the name written into the villager and the Family Tree.
BIRTHS = ("CALL_BIRTH1", "CALL_BIRTH2", "CALL_BIRTH3")             # a single baby, a twin, a triplet
ADOPTIONS = ("CALL_LITTLE_VISITOR1", "CALL_LITTLE_VISITOR2", "CALL_ADOPTION")


def _couple(w, sites, dad_look=(7, 8)):
    """Ann Bo (at home, the mother) and Bob Lee, generation 1's couple; Impregnate kept Bob's look on her."""
    fam = Family(w, sites)
    mum = fam.villager("Ann Bo", 1, 3, 4, 0)
    w.e.w32(mum + S.VILLAGER_FATHER_HEAD, dad_look[0])
    w.e.w32(mum + S.VILLAGER_FATHER_BODY, dad_look[1])
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    fam.peep(1, "Bob Lee", 0, 7, 8, 1)
    return fam, mum


@pytest.mark.parametrize("rule, want", [("father", {"Lee"}), ("mother", {"Bo"}), ("random", {"Lee", "Bo"}),
                                        ("village", {"Lee", "Bo", "Ray"})])
def test_every_birth_follows_the_family_rule(built, rule, want):
    w, sites = _installed(built)
    e = w.e
    got = set()
    fam, mum = _couple(w, sites)
    baby = fam.villager("Cid", 0, 5, 6, 2)
    for n, site in enumerate(BIRTHS * (4 if rule in ("father", "mother") else 60)):
        # the same couple's next baby: the record's children emptied, the baby's name a first name again
        e.write(fam.rec + S.RECORD_CHILD_COUNT, bytes(4))
        e.write(fam.rec + S.RECORD_CHILDREN, bytes(S.TREE_CHILDREN * S.PEEP_RECORD_SIZE))
        e.write(baby + NAME, T.field_bytes("Cid", 25))
        w.files[_record_path()] = L.render_record(L.Record(rule, used={"Ray"}))
        e.call(w.x("B200LastNames_TestSeed"), [n + 1])
        e.call(_handler(w, sites[site]), [baby], ecx=fam.tree, edi=mum)
        first, _, last = fam.name(baby).partition(" ")
        assert first == "Cid" and last in want, (rule, site, fam.name(baby))
        assert fam.child_record(0) == fam.name(baby), "the Family Tree records the whole name"
        got.add(last)
    if rule in ("father", "mother"):
        assert got == want
    else:
        assert len(got) > 1, f"{rule}: a draw each time"


@pytest.mark.parametrize("who", ["father", "mother"])
@pytest.mark.parametrize("own", ["father", "mother", "random", "list", "village"])
def test_every_birth_follows_a_parents_own_rule(built, who, own):
    """A parent's own rule beats the family's (From the father here)."""
    w, sites = _installed(built)
    e = w.e
    key = ("Bob Lee", 7, 8, "Male") if who == "father" else ("Ann Bo", 3, 4, "Female")
    want = {"father": {"Lee"}, "mother": {"Bo"}, "random": {"Lee", "Bo"}, "village": {"Lee", "Bo", "Ray"},
            "list": set(L.POOL)}[own]
    for n, site in enumerate(BIRTHS):
        fam, mum = _couple(w, sites)
        w.files[_record_path()] = L.render_record(L.Record("father", {key: own}, used={"Ray"}))
        e.call(w.x("B200LastNames_TestSeed"), [n + 7])
        baby = fam.villager("Cid", 0, 5, 6, 2)
        e.call(_handler(w, sites[site]), [baby], ecx=fam.tree, edi=mum)
        assert fam.name(baby).partition(" ")[2] in want, (who, own, site, fam.name(baby))


@pytest.mark.parametrize("rule, want", [("father", "Lee"), ("mother", "Bo")])
def test_every_adoption_follows_the_family_rule(built, rule, want):
    w, sites = _installed(built)
    e = w.e
    for site in ADOPTIONS:
        fam, _mum = _couple(w, sites)
        w.files[_record_path()] = L.render_record(L.Record(rule))
        child = fam.villager("Gus", 0, 9, 9, 2)
        e.call(_handler(w, sites[site]), [child], ecx=fam.tree)
        assert fam.name(child) == f"Gus {want}" and fam.child_record(0) == fam.name(child), (rule, site)


def test_an_own_rule_holds_when_the_looks_change(built):
    """The cause of the owner's report: an own rule was kept by name, head, body and sex, and a person's looks change
    -- a new outfit changes the body, a new hairstyle the head -- while the Family Tree keeps the look they had when it
    recorded them. A father whose rule the window kept with the looks he has now (his tree record still holds the ones
    he married with) or a mother who changed her outfit since lost their rule, and the family's default, From the
    father, named the baby. Now the rule follows the person."""
    w, sites = _installed(built)
    e = w.e
    # the father changed his outfit and hair since his Family Tree record: the window keeps his rule with his looks now
    fam, mum = _couple(w, sites)
    w.files[_record_path()] = L.render_record(L.Record(None, {("Bob Lee", 17, 51, "Male"): "mother"}))
    baby = fam.villager("Cid", 0, 5, 6, 2)
    e.call(_handler(w, sites["CALL_BIRTH1"]), [baby], ecx=fam.tree, edi=mum)
    assert fam.name(baby) == "Cid Bo"
    # the mother changed her outfit since her rule was kept
    fam, mum = _couple(w, sites)
    w.files[_record_path()] = L.render_record(L.Record("father", {("Ann Bo", 3, 50, "Female"): "mother"}))
    twin = fam.villager("Dee", 1, 5, 6, 3)
    e.call(_handler(w, sites["CALL_BIRTH2"]), [twin], ecx=fam.tree, edi=mum)
    assert fam.name(twin) == "Dee Bo"
    # an adopted child of the couple: the same
    fam, _mum = _couple(w, sites)
    w.files[_record_path()] = L.render_record(L.Record("father", {("Ann Bo", 30, 50, "Female"): "mother"}))
    child = fam.villager("Gus", 0, 9, 9, 2)
    e.call(_handler(w, sites["CALL_ADOPTION"]), [child], ecx=fam.tree)
    assert fam.name(child) == "Gus Bo"


def test_own_rule_lines_of_one_name_are_read_as_the_patcher(world):
    """Several lines for a name and sex (people who share a name, or one person's older looks): the exact look first,
    then the rule all the lines give, then the lines with the same head, then the same body; none when they still
    disagree. The DLL and src/vf2_last_names.own_rule agree on each."""
    w, e = world, world.e
    own = {("Ann Lee", 3, 4, "Female"): "list", ("Ann Lee", 3, 9, "Female"): "village",
           ("Ann Lee", 5, 9, "Female"): "mother", ("Bob", 1, 1, "Male"): "random", ("Bob", 2, 2, "Male"): "random"}
    data = L.render_record(L.Record("father", own))
    info, last = e.alloc(32), e.alloc(64)
    for key, want in [(("Ann Lee", 3, 4, "Female"), "list"), (("Ann Lee", 3, 7, "Female"), None),
                      (("Ann Lee", 5, 4, "Female"), "mother"), (("Ann Lee", 5, 2, "Female"), "mother"),
                      (("Ann Lee", 8, 4, "Female"), "list"), (("Ann Lee", 8, 9, "Female"), None),
                      (("Ann Lee", 8, 8, "Female"), None), (("Bob", 9, 9, "Male"), "random"),
                      (("Bob", 9, 9, "Female"), None), (("Cy", 1, 1, "Male"), None)]:
        name, head, body, sex = key
        e.call(w.x("B200LastNames_TestRecord"), [w.cbuf(data), len(data), w.cbuf(_stored(name)), head, body,
                                                  1 if sex == "Female" else 0, info, last])
        rule = e.r32(info + 20)
        assert rule == (ord({"list": "l", "village": "v", "mother": "m", "random": "r"}[want]) if want else 0), key
        assert L.own_rule(L.Record("father", own), key) == want, key


def test_a_spouse_and_a_founder_bring_a_last_name_the_family_has_not_used(built):
    """As the Virtual Villagers patcher's unique last names: a newcomer draws from the names that fit and nobody in the
    family has had (the record's, the Family Tree's), while any is left; then from them all."""
    w, sites = _installed(built)
    e = w.e
    fitting = sorted(n for n in L.POOL if L.fits("Bob", n))
    left = fitting[len(fitting) // 2]
    for seed in range(1, 6):
        fam = Family(w, sites)
        head = fam.villager("Ann Bo", 1, 3, 4, 0)
        fam.peep(0, "Ann Bo", 1, 3, 4, 0)
        w.files[_record_path()] = L.render_record(L.Record(None, used=set(L.POOL) - {left}))
        e.call(w.x("B200LastNames_TestSeed"), [seed])
        spouse = fam.villager("Bob", 0, 7, 8, 1)
        e.call(_handler(w, sites["CALL_MARRIAGE"]), [spouse, head], ecx=fam.tree)
        assert fam.name(spouse) == f"Bob {left}"
    fam = Family(w, sites)
    head = fam.villager("Ann Bo", 1, 3, 4, 0)
    fam.peep(0, "Ann Bo", 1, 3, 4, 0)
    w.files[_record_path()] = L.render_record(L.Record(None, used=set(L.POOL)))
    spouse = fam.villager("Bob", 0, 7, 8, 1)
    e.call(_handler(w, sites["CALL_MARRIAGE"]), [spouse, head], ecx=fam.tree)
    assert fam.name(spouse).partition(" ")[2] in fitting                # every name used: any that fits
    assert L.arrival_last_name("Bob", random.Random(3), set(L.POOL) - {left}) == left


# ===================================================================== a record that could not be set aside
# With Visual Studio alone (no executable): b200lastnames.cpp compiled into a small harness over a stand-in for the
# game's state (its save path, through the vtable's MakeGameStatePath, save slot 2, an empty Family Tree), on a real
# folder. The harness reads one step a line and answers with the villager's name after it:
#   "founder <name>"  CAdoptionScene's StartFamilyTree call (NewFamily: the set-aside, then the founder's last name);
#   "arrival <name>"  a newcomer's last name (OnArrival, as a married-in spouse's);
#   "retry"           what the Family History DLL calls after each load and save (B200LastNames_Retry);
#   "number <n>"      a baby numbered <n> (Number Duplicate Names Automatically): the number is kept, as
#                     vf2numbers_b200.dll's B200Numbers_Given keeps it, in the file NumberBorn gives that DLL
#                     (NumbersFile), and the answer is that file's path. With a third argument "numbers" numbering is
#                     on (NumbersNext set), so a new family sets the Number Names file aside too.
WAIT_FOLDER = "Virtual Families 2 Patcher/Save 2/Data/Last Names"
LIVE = "Virtual Families 2 Last Names - Save 2.dat"
ASIDE = "Virtual Families 2 Last Names - Save 2 (earlier family).dat"
WAITING = "Virtual Families 2 Last Names - Save 2 (waiting to be set aside).dat"
SIDE = "Virtual Families 2 Last Names - Save 2 (earlier family) {k}.dat"
EARLIER = b"VF2 LAST NAMES v1\nrule\tmother\nperson\tAnn Bo\t3\t4\tF\tlist\nused\tBaker\nstaff\tmaid\tCole\n"
OLDER = b"VF2 LAST NAMES v1\nrule\tfather\nused\tAbbott\n"


def _harness_source(retry: bool) -> str:
    return (
        '#include "b200lastnames.cpp"\n'
        "#include <stdio.h>\n"
        "#include <string.h>\n"
        "static unsigned char FakeState[0x40000], FakeTree[0x1000], Villager[0x8000];\n"
        'static_assert(LN_GAME_STATE_SLOT + 4 <= sizeof(FakeState), "the save slot is in the stand-in");\n'
        'static_assert(LN_TREE_GENERATIONS_FIELD + 4 <= sizeof(FakeTree), "the generations are in the stand-in");\n'
        'static_assert(LN_VILLAGER_NAME + LN_VILLAGER_NAME_LEN <= sizeof(Villager), "the name is in the stand-in");\n'
        "static void *FakeVtable[64];\n"
        "static unsigned char *FakeInstance;\n"
        "static char SavePath[MAX_PATH + 64];\n"
        "static const char *__fastcall FakeMakePath(void *, void *, int) { return SavePath; }\n"
        "static bool __fastcall FakeNewFamily(void *, void *, void *) { return true; }\n"
        "static int __cdecl FakeNumbersNext(const char *, const char *, const char *const *, int) { return 0; }\n"
        "static bool KeepNumber(const char *file, const char *n) {\n"
        "    char make[MAX_PATH + 160];\n"
        "    lstrcpynA(make, file, (int)sizeof(make));\n"
        "    MakeFolders(make);\n"
        "    bool fresh = !Exists(file);\n"
        "    HANDLE h = vf2_long_CreateFile(file, FILE_APPEND_DATA, 0, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);\n"
        "    if (h == INVALID_HANDLE_VALUE) return false;\n"
        "    DWORD w = 0;\n"
        "    if (fresh) WriteFile(h, kNumbersHeader, lstrlenA(kNumbersHeader), &w, 0);\n"
        "    WriteFile(h, \"used\\tCid\\t\", 9, &w, 0);\n"
        "    WriteFile(h, n, lstrlenA(n), &w, 0);\n"
        "    WriteFile(h, \"\\n\", 1, &w, 0);\n"
        "    CloseHandle(h);\n"
        "    return true;\n"
        "}\n"
        "int main(int argc, char **argv) {\n"
        "    if (argc != 3 && argc != 4) return 2;\n"
        "    if (argc == 4) NumbersNext = &FakeNumbersNext;\n"
        "    lstrcpynA(SavePath, argv[1], MAX_PATH);\n"
        '    lstrcatA(SavePath, "\\\\Virtual Families 22.ldw");\n'
        "    int k = MultiByteToWideChar(CP_ACP, 0, argv[2], -1, Folder, MAX_PATH - 2);\n"
        "    if (k < 2) return 2;\n"
        "    Folder[k - 1] = L'\\\\';\n"
        "    Folder[k] = 0;\n"
        "    *(void ***)FakeState = FakeVtable;\n"
        "    FakeVtable[LN_LDW_PATH_VSLOT / 4] = (void *)&FakeMakePath;\n"
        "    *(int *)(FakeState + LN_GAME_STATE_SLOT) = 2;\n"
        "    FakeInstance = FakeState;\n"
        "    Sites[LN_SITE_GAME_STATE_INSTANCE] = (unsigned)&FakeInstance;\n"
        "    Sites[LN_SITE_FAMILY_TREE] = (unsigned)FakeTree;\n"
        "    NextNewFamily = (TreeVillagerFn)(void *)&FakeNewFamily;\n"
        "    B200LastNames_Status.installed = 1;\n"
        "    Rng = 12345;\n"
        "    char line[256];\n"
        "    while (fgets(line, sizeof(line), stdin)) {\n"
        "        size_t n = strlen(line);\n"
        "        while (n && (line[n - 1] == '\\n' || line[n - 1] == '\\r')) line[--n] = 0;\n"
        "        char *name = (char *)Villager + LN_VILLAGER_NAME;\n"
        "        if (!strncmp(line, \"founder \", 8) || !strncmp(line, \"arrival \", 8)) {\n"
        "            memset(name, 0, LN_VILLAGER_NAME_LEN);\n"
        "            lstrcpynA(name, line + 8, LN_VILLAGER_NAME_LEN);\n"
        "            if (line[0] == 'f') NewFamily(FakeTree, 0, Villager); else OnArrival(Villager);\n"
        + ("        } else if (!strcmp(line, \"retry\")) {\n"
           "            B200LastNames_Retry();\n" if retry else "")
        + "        } else if (!strncmp(line, \"number \", 7)) {\n"
        "            static char file[MAX_PATH + 160];\n"
        "            if (!NumbersFile(CurrentSlot(), file, sizeof(file)) || !KeepNumber(file, line + 7)) return 4;\n"
        '            printf("%s\\n", file);\n'
        "            fflush(stdout);\n"
        "            continue;\n"
        "        } else {\n"
        "            return 3;\n"
        "        }\n"
        '        printf("%s\\n", name);\n'
        "        fflush(stdout);\n"
        "    }\n"
        "    return 0;\n"
        "}\n")


def _build_set_aside_harness(build: Path, retry: bool) -> Path:
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    kind = "retry" if retry else "steps"
    include = RUNTIME / "native" / "b200unicode"
    (build / f"{kind}.cpp").write_text(_harness_source(retry), encoding="ascii")
    (build / f"{kind}.bat").write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200LASTNAMES_TEST /I "{SRC}" /I "{include}" {kind}.cpp '
        f"/Fe{kind}.exe /link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / f"{kind}.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return build / f"{kind}.exe"


@pytest.fixture(scope="module")
def set_aside_harness(tmp_path_factory):
    """The harness of NewFamily and OnArrival."""
    return {"steps": _build_set_aside_harness(tmp_path_factory.mktemp("set_aside"), False)}


@pytest.fixture(scope="module")
def retry_harness(tmp_path_factory):
    """The harness with B200LastNames_Retry as well."""
    return {"retry": _build_set_aside_harness(tmp_path_factory.mktemp("set_aside_retry"), True)}


class _Session:
    """One run of the harness (one game session): each step's answer is the villager's name after it."""

    def __init__(self, exe: Path, save: Path, dll: Path, numbers: bool = False):
        args = [str(exe), str(save), str(dll)] + (["numbers"] if numbers else [])
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def step(self, line: str) -> str:
        self.p.stdin.write(line.encode("ascii") + b"\n")
        self.p.stdin.flush()
        got = self.p.stdout.readline()
        assert got, f"the harness stopped at {line!r} (exit {self.p.poll()})"
        return T.decode(got.rstrip(b"\r\n"))

    def close(self):
        self.p.stdin.close()
        assert self.p.wait(timeout=60) == 0


# Another program holding a file open (Python's open: no FILE_SHARE_DELETE), so it cannot be moved (Windows error 32)
# but can still be read. Since 2026-12-17 an older "(earlier family)" file never blocks a set-aside (the file goes to
# the first free numbered "(earlier family) <k>.dat", never over it), so a held record is what keeps one waiting.
_HELD: dict = {}


def _hold(path: Path):
    _HELD[path] = open(path, "rb")


def _release(path: Path):
    held = _HELD.pop(path, None)
    if held:
        held.close()


def _set_aside_folder(tmp_path: Path, blocked: bool, older: bool = True):
    save, dll = tmp_path / "save", tmp_path / "dll"
    folder = save / WAIT_FOLDER
    folder.mkdir(parents=True)
    dll.mkdir()
    (folder / LIVE).write_bytes(EARLIER)
    if older:
        (folder / ASIDE).write_bytes(OLDER)
    if blocked:
        _hold(folder / LIVE)
    return save, dll, folder


def _unblock(folder: Path):
    _release(folder / LIVE)


def _log(dll: Path) -> str:
    path = dll / "vf2lastnames.log"
    # the paths as the game gives them (ASCII here), the record's lines in UTF-8
    return path.read_bytes().decode("utf-8", "replace") if path.exists() else ""


def test_a_new_family_whose_earlier_record_cannot_be_set_aside_never_writes_to_it(set_aside_harness, tmp_path):
    """Another program holds the earlier family's record open, so the founder's StartFamilyTree call cannot move it:
    it stays byte for byte, nothing is added to it, and the log says which file, where it was to go (the first free
    numbered "(earlier family) 2.dat": an older "(earlier family)" file is there), the Windows error, and that it was
    kept unchanged. The new family's lines are written to "... (waiting to be set aside).dat" beside it (a record of
    its own: its rules the defaults, never the earlier family's), each one logged. Once it is let go, the next family
    member's set-aside retry moves the record to "(earlier family) 2.dat" (the older file stays as it is) and the
    waiting file becomes the new family's record."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=True)
    s = _Session(set_aside_harness["steps"], save, dll)
    try:
        founder = s.step("founder Zoe")
        spouse = s.step("arrival Bob")
        first, _, zoe = founder.partition(" ")
        assert first == "Zoe" and zoe in L.POOL                 # the founder still gets a last name
        bob = spouse.partition(" ")[2]
        assert bob in L.POOL and bob != zoe                      # drawn by the new family's names alone
        assert (folder / LIVE).read_bytes() == EARLIER           # byte for byte: nothing added, nothing started over
        assert (folder / ASIDE).read_bytes() == OLDER
        assert sorted(p.name for p in folder.iterdir()) == sorted([LIVE, ASIDE, WAITING])
        assert (folder / WAITING).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\n".encode("utf-8")
        log = _log(dll)
        second = folder / SIDE.format(k=2)
        assert f'Not set aside: the earlier family\'s Last Names record "{folder / LIVE}" could not be moved to ' \
               f'"{second}" (Windows error 32' in log
        assert "The earlier family's record was kept unchanged." in log
        assert f'"{folder / WAITING}"' in log
        for name in (zoe, bob):
            assert f'Written to "{folder / WAITING}" while the earlier family\'s record waits: "used {name}"' in log
        _unblock(folder)
        third = s.step("arrival Cy")
    finally:
        _unblock(folder)
        s.close()
    cy = third.partition(" ")[2]
    assert second.read_bytes() == EARLIER                        # set aside now, byte for byte
    assert (folder / ASIDE).read_bytes() == OLDER                # the older one never replaced
    assert not (folder / WAITING).exists()
    assert (folder / LIVE).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\nused\t{cy}\n".encode("utf-8")
    log = _log(dll)
    assert f'Set aside now: the earlier family\'s Last Names record "{folder / LIVE}" was moved to "{second}"' in log
    assert f'The lines that waited in "{folder / WAITING}" are now the record "{folder / LIVE}"' in log


def _long(path) -> Path:
    """`path` by its long form, so the test reaches it past MAX_PATH whatever the machine's long-path setting."""
    return Path("\\\\?\\" + str(path))


def test_a_deep_save_folder_keeps_the_record(set_aside_harness, tmp_path):
    """A save folder so deep that the game's save path stays under MAX_PATH but the Last Names record, its temporary
    file and its "(earlier family)" name are past it (260): the founder's StartFamilyTree call sets the earlier
    family's record aside and the new family's record is written and added to, each by its long form
    (runtime/native/common/long_path.h), exactly as in a short folder. Before it the ANSI calls failed there
    (ERROR_FILENAME_EXCED_RANGE): the earlier family's record was never set aside and the new family's last names
    were never written, so every load started the family over."""
    from b200_time_emu import deep_folder
    save = Path(deep_folder(str(tmp_path / "save")))
    dll = tmp_path / "dll"
    dll.mkdir()
    folder = save / WAIT_FOLDER
    assert len(str(save / "Virtual Families 22.ldw")) < 260 < len(str(folder / LIVE)), len(str(folder / LIVE))
    _long(folder).mkdir(parents=True)
    _long(folder / LIVE).write_bytes(EARLIER)
    _long(folder / ASIDE).write_bytes(OLDER)
    s = _Session(set_aside_harness["steps"], save, dll)
    try:
        zoe = s.step("founder Zoe").partition(" ")[2]
        bob = s.step("arrival Bob").partition(" ")[2]
        assert zoe in L.POOL and bob in L.POOL and bob != zoe
    finally:
        s.close()
    second = SIDE.format(k=2)                                                 # the older one is never replaced
    assert _long(folder / second).read_bytes() == EARLIER                     # set aside, byte for byte
    assert _long(folder / ASIDE).read_bytes() == OLDER
    assert _long(folder / LIVE).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\n".encode("utf-8")
    assert sorted(p.name for p in _long(folder).iterdir()) == sorted([LIVE, ASIDE, second])   # no temporary file
    assert "Not set aside" not in _log(dll) and "could not" not in _log(dll)


def test_the_set_aside_is_tried_again_after_a_load_or_save(retry_harness, tmp_path):
    """The Family History DLL's call after each load and save (B200LastNames_Retry): once the record is let go, it is
    moved and the waiting file becomes the record, with no new family member needed."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=True)
    s = _Session(retry_harness["retry"], save, dll)
    try:
        zoe = s.step("founder Zoe").partition(" ")[2]
        s.step("retry")
        assert (folder / LIVE).read_bytes() == EARLIER and (folder / WAITING).exists()   # still blocked: as it was
        _unblock(folder)
        s.step("retry")
    finally:
        _unblock(folder)
        s.close()
    assert (folder / SIDE.format(k=2)).read_bytes() == EARLIER and not (folder / WAITING).exists()
    assert (folder / ASIDE).read_bytes() == OLDER
    assert (folder / LIVE).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\n".encode("utf-8")
    log = _log(dll)
    assert log.count("Not set aside:") == 1 and "Still not set aside:" not in log    # logged once while it waits
    assert "Set aside now:" in log


def test_a_record_waiting_to_be_set_aside_outlives_the_game_being_closed(set_aside_harness, tmp_path):
    """The waiting file outlives the session with every line in it: in the next one the record is still never written
    to, the new lines are added to the waiting file, and all of them become the record once it can be set aside."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=True)
    try:
        s = _Session(set_aside_harness["steps"], save, dll)
        zoe = s.step("founder Zoe").partition(" ")[2]
        s.close()
        s = _Session(set_aside_harness["steps"], save, dll)
        bob = s.step("arrival Bob").partition(" ")[2]
        assert bob != zoe                                        # the waiting file's names, read again
        assert (folder / LIVE).read_bytes() == EARLIER
        assert (folder / WAITING).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\n".encode("utf-8")
        _unblock(folder)
        cy = s.step("arrival Cy").partition(" ")[2]
        s.close()
    finally:
        _unblock(folder)
    assert (folder / SIDE.format(k=2)).read_bytes() == EARLIER and not (folder / WAITING).exists()
    assert (folder / ASIDE).read_bytes() == OLDER
    assert (folder / LIVE).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\nused\t{cy}\n".encode("utf-8")
    assert "lost" not in _log(dll) and "memory" not in _log(dll)


def test_a_second_new_family_while_the_record_still_waits(set_aside_harness, tmp_path):
    """Another new family before the record could be moved: the earlier family's record stays unchanged, the waiting
    lines of the family before are kept in "... (earlier family) 2.dat" (the first number free: 3 for the next), as
    the log says, and the new family's own start a fresh waiting file. None is ever dropped; once the record can be
    moved, the newest family's waiting lines become the record and every numbered file stays."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=True)
    s = _Session(set_aside_harness["steps"], save, dll)
    try:
        zoe = s.step("founder Zoe").partition(" ")[2]
        bob = s.step("arrival Bob").partition(" ")[2]
        amy = s.step("founder Amy").partition(" ")[2]
        assert (folder / LIVE).read_bytes() == EARLIER and (folder / ASIDE).read_bytes() == OLDER
        second = folder / SIDE.format(k=2)
        assert second.read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\n".encode("utf-8")
        assert (folder / WAITING).read_bytes() == f"VF2 LAST NAMES v1\nused\t{amy}\n".encode("utf-8")
        assert f'are kept in "{second}"' in _log(dll)
        kim = s.step("founder Kim").partition(" ")[2]
        third = folder / SIDE.format(k=3)
        assert third.read_bytes() == f"VF2 LAST NAMES v1\nused\t{amy}\n".encode("utf-8")
        assert (folder / WAITING).read_bytes() == f"VF2 LAST NAMES v1\nused\t{kim}\n".encode("utf-8")
        _unblock(folder)
        cy = s.step("arrival Cy").partition(" ")[2]
    finally:
        _unblock(folder)
        s.close()
    assert (folder / SIDE.format(k=4)).read_bytes() == EARLIER          # the first numbered name free then
    assert (folder / ASIDE).read_bytes() == OLDER
    assert (folder / LIVE).read_bytes() == f"VF2 LAST NAMES v1\nused\t{kim}\nused\t{cy}\n".encode("utf-8")
    assert second.exists() and third.exists() and not (folder / WAITING).exists()
    assert "dropped" not in _log(dll)


def test_a_new_family_whose_earlier_record_can_be_set_aside_is_as_before(set_aside_harness, tmp_path):
    """The usual path: the earlier family's record is moved to "(earlier family).dat" byte for byte, the founder's
    last name starts the new record, no note is written and nothing is logged."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=False, older=False)
    s = _Session(set_aside_harness["steps"], save, dll)
    try:
        zoe = s.step("founder Zoe").partition(" ")[2]
        bob = s.step("arrival Bob").partition(" ")[2]
    finally:
        s.close()
    assert (folder / ASIDE).read_bytes() == EARLIER
    assert (folder / LIVE).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\nused\t{bob}\n".encode("utf-8")
    assert sorted(p.name for p in folder.iterdir()) == sorted([LIVE, ASIDE])
    assert not (dll / "vf2lastnames.log").exists()


@pytest.mark.parametrize("plain", ["a file", "a read-only file", "a junction"])
def test_an_older_earlier_family_file_is_never_replaced(set_aside_harness, tmp_path, plain):
    """The owner (2026-12-17): the plain "(earlier family).dat" is never overwritten by a newer one. With something
    already there (an older earlier family's record, read-only or not, or a junction), the new family's set-aside moves
    the record to the first free numbered "(earlier family) <k>.dat" (3 here: 2 is taken) and leaves the plain one,
    and what is behind a junction, exactly as it was. Nothing waits and nothing is logged; a third family goes on to
    the next number."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=False, older=plain != "a junction")
    outside = tmp_path / "outside"
    if plain == "a junction":
        outside.mkdir()
        (outside / "sentinel.txt").write_bytes(b"not mine")
        link = subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(folder / ASIDE), str(outside)],
                              capture_output=True, text=True)
        assert link.returncode == 0, link.stdout + link.stderr
    elif plain == "a read-only file":
        os.chmod(folder / ASIDE, stat.S_IREAD)
    taken = b"VF2 LAST NAMES v1\nused\tTaken\n"
    (folder / SIDE.format(k=2)).write_bytes(taken)
    try:
        s = _Session(set_aside_harness["steps"], save, dll)
        try:
            zoe = s.step("founder Zoe").partition(" ")[2]
            s.step("founder Amy")
        finally:
            s.close()
        if plain == "a junction":
            assert sorted(p.name for p in outside.iterdir()) == ["sentinel.txt"]
            assert (outside / "sentinel.txt").read_bytes() == b"not mine"
        else:
            assert (folder / ASIDE).read_bytes() == OLDER
        assert (folder / SIDE.format(k=2)).read_bytes() == taken
        assert (folder / SIDE.format(k=3)).read_bytes() == EARLIER
        assert (folder / SIDE.format(k=4)).read_bytes() == f"VF2 LAST NAMES v1\nused\t{zoe}\n".encode("utf-8")
        assert not (folder / WAITING).exists()
        assert not (dll / "vf2lastnames.log").exists()
    finally:
        if plain == "a junction":
            os.rmdir(folder / ASIDE)
        elif (folder / ASIDE).exists():
            os.chmod(folder / ASIDE, stat.S_IREAD | stat.S_IWRITE)


# ----------------------------------------------------------------- the Number Names file (Number Duplicate Names
# Automatically, docs/NUMBER_NAMES.md): set aside by the same SetAside, so a failed set-aside keeps it unchanged too.
NN_FOLDER = "Virtual Families 2 Patcher/Save 2/Data/Number Names"
NN_LIVE = "Virtual Families 2 Number Names - Save 2.dat"
NN_ASIDE = "Virtual Families 2 Number Names - Save 2 (earlier family).dat"
NN_WAITING = "Virtual Families 2 Number Names - Save 2 (waiting to be set aside).dat"
NN_SIDE = "Virtual Families 2 Number Names - Save 2 (earlier family) {k}.dat"
NN_HEADER = b"VF2 NUMBER NAMES v1\n"
NN_EARLIER = NN_HEADER + b"auto\ton\nused\tCid\t2\nused\tCid\t3\n"
NN_OLDER = NN_HEADER + b"used\tAbe\t2\n"


def _numbers_folder(save: Path, blocked: bool) -> Path:
    folder = save / NN_FOLDER
    folder.mkdir(parents=True)
    (folder / NN_LIVE).write_bytes(NN_EARLIER)
    (folder / NN_ASIDE).write_bytes(NN_OLDER)
    if blocked:
        _hold(folder / NN_LIVE)
    return folder


def _unblock_numbers(folder: Path):
    _release(folder / NN_LIVE)


def test_a_new_familys_numbers_never_go_to_the_earlier_familys_number_names_file(retry_harness, tmp_path):
    """Numbering on, the earlier family's Number Names file held open by another program: the founder's
    StartFamilyTree call cannot move it, so it stays byte for byte and no number of the new family is ever added to
    it (it would keep the new family from numbers the earlier one gave). The new family's numbers go to "... (waiting
    to be set aside).dat" beside it, started with its header, and the log says so. When the waiting file is removed
    (by hand; the Family History DLL's wipes keep it) it is written again, never the earlier family's file.
    A second new family keeps the waiting numbers in "(earlier family) 2.dat". Once the file is let go, the next load
    or save moves it aside (to "(earlier family) 3.dat": the older "(earlier family)" file is never replaced) and the
    waiting file becomes the family's Number Names file."""
    save, dll, folder = _set_aside_folder(tmp_path, blocked=False, older=False)
    numbers = _numbers_folder(save, blocked=True)
    s = _Session(retry_harness["retry"], save, dll, numbers=True)
    try:
        s.step("founder Zoe")
        assert (folder / ASIDE).read_bytes() == EARLIER                    # the Last Names record: as before
        assert (numbers / NN_LIVE).read_bytes() == NN_EARLIER and (numbers / NN_ASIDE).read_bytes() == NN_OLDER
        assert (numbers / NN_WAITING).read_bytes() == NN_HEADER
        log = _log(dll)
        assert f'Not set aside: the earlier family\'s Number Names file "{numbers / NN_LIVE}" could not be moved to ' \
               f'"{numbers / NN_SIDE.format(k=2)}" (Windows error 32' in log
        assert "The earlier family's file was kept unchanged. The numbers of the family playing now are written to " \
               f'"{numbers / NN_WAITING}"' in log
        assert s.step("number 2") == str(numbers / NN_WAITING)
        assert (numbers / NN_LIVE).read_bytes() == NN_EARLIER
        assert (numbers / NN_WAITING).read_bytes() == NN_HEADER + b"used\tCid\t2\n"
        (numbers / NN_WAITING).unlink()                                    # removed by hand
        s.step("retry")
        assert (numbers / NN_WAITING).read_bytes() == NN_HEADER            # written again at the next load or save
        assert s.step("number 3") == str(numbers / NN_WAITING)
        assert (numbers / NN_LIVE).read_bytes() == NN_EARLIER
        assert (numbers / NN_WAITING).read_bytes() == NN_HEADER + b"used\tCid\t3\n"
        s.step("founder Amy")                                              # a second new family while it waits
        second = numbers / NN_SIDE.format(k=2)
        assert second.read_bytes() == NN_HEADER + b"used\tCid\t3\n"
        assert (numbers / NN_WAITING).read_bytes() == NN_HEADER
        assert (numbers / NN_LIVE).read_bytes() == NN_EARLIER
        assert s.step("number 2") == str(numbers / NN_WAITING)
        _unblock_numbers(numbers)
        s.step("retry")
        assert (numbers / NN_SIDE.format(k=3)).read_bytes() == NN_EARLIER and not (numbers / NN_WAITING).exists()
        assert (numbers / NN_ASIDE).read_bytes() == NN_OLDER
        assert (numbers / NN_LIVE).read_bytes() == NN_HEADER + b"used\tCid\t2\n"
        assert s.step("number 3") == str(numbers / NN_LIVE)
    finally:
        _unblock_numbers(numbers)
        s.close()
    assert (numbers / NN_LIVE).read_bytes() == NN_HEADER + b"used\tCid\t2\nused\tCid\t3\n"
    assert second.exists()
    log = _log(dll)
    assert f'Set aside now: the earlier family\'s Number Names file "{numbers / NN_LIVE}" was moved to ' \
           f'"{numbers / NN_SIDE.format(k=3)}"' in log
    assert f'The lines that waited in "{numbers / NN_WAITING}" are now the file "{numbers / NN_LIVE}"' in log
    assert "Last Names record" not in log                                  # the record was set aside at once


def test_a_new_family_whose_number_names_file_can_be_set_aside_is_as_before(retry_harness, tmp_path):
    """Numbering on, the usual path: the earlier family's Number Names file is set aside byte for byte, to the first
    free numbered "(earlier family) 2.dat" since an older "(earlier family)" file is there (never replaced), the new
    family's numbers start the file afresh, nothing waits and nothing is logged."""
    save, dll, _folder = _set_aside_folder(tmp_path, blocked=False, older=False)
    numbers = _numbers_folder(save, blocked=False)
    s = _Session(retry_harness["retry"], save, dll, numbers=True)
    try:
        s.step("founder Zoe")
        assert s.step("number 2") == str(numbers / NN_LIVE)
    finally:
        s.close()
    assert (numbers / NN_SIDE.format(k=2)).read_bytes() == NN_EARLIER
    assert (numbers / NN_ASIDE).read_bytes() == NN_OLDER
    assert (numbers / NN_LIVE).read_bytes() == NN_HEADER + b"used\tCid\t2\n"
    assert sorted(p.name for p in numbers.iterdir()) == sorted([NN_LIVE, NN_ASIDE, NN_SIDE.format(k=2)])
    assert not (dll / "vf2lastnames.log").exists()
