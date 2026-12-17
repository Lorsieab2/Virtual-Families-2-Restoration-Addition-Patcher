"""Number Duplicate Names Automatically for the B200 executable (companion DLL vf2numbers_b200.dll, asked by
vf2lastnames_b200.dll; docs/NUMBER_NAMES.md). A port of the Virtual Villagers Fun Patcher's "Number villagers who share
a name automatically" (native/vvfp_number_names, tests/test_auto_number_names.py), as the Virtual Families 1 patcher's
NumberNamesAutomatically.

Layers (nothing here starts the game; there is no live test):

* always: the setting row, its records and the release plumbing; the new DLL's source holds no game address; the Last
  Names DLL loads it from its own folder behind its own ini and asks it right after a baby's last name, before the
  Family Tree records the baby; the names (file, header, exports) agree everywhere;
* with Visual Studio (VF2_VCVARS32): the DLL and its harness build with /W4 /WX, the harness (which includes the very
  number_names.h the DLL ships) passes every check, and the exporter stages the built DLL and its ini;
* with the B200 core executable (VF2_B200_CORE_EXE) as well: the REAL Last Names test DLL runs inside unicorn over the
  REAL executable with vf2numbers_b200.dll stood in for (NumbersStandIn, the same rules in Python): a baby named like
  someone at home is numbered before the game's own AddOffspring records it, the file's numbers are never given again,
  and nothing happens with the setting off, the DLL missing, no room or a baby outside the household array.
"""
from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
NATIVE = RUNTIME / "native"
SRC = NATIVE / "b200numbers"
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b200_history_sites as H  # noqa: E402
import b200_lastnames_sites as S  # noqa: E402
import vf2_game_text as T  # noqa: E402
import vf2_genealogy as gen  # noqa: E402
import vf2_number_names as number_names  # noqa: E402
from test_b200_last_names import (NAME, SAVE_FOLDER, Family, _handler, _installed, built,  # noqa: E402,F401
                                  core_exe_bytes)

VCVARS = os.environ.get("VF2_VCVARS32")
HARNESS_CHECKS = 45
LASTNAMES = (NATIVE / "b200lastnames" / "b200lastnames.cpp")


def _s32(v: int) -> int:
    return v - (1 << 32) if v & 0x80000000 else v


# ===================================================================== always
def test_the_setting_row():
    import export_offline_patch_bundle as X
    ids = [row["id"] for row in X.SETTINGS]
    row = next(r for r in X.SETTINGS if r["id"] == "number_names_automatically")
    assert ids.index("number_names_automatically") == ids.index("last_names") + 1
    assert row["label"] == "Number Duplicate Names Automatically"
    # Off by default (the owner, 2026-12-17: "Off by default"); Owner's Defaults and Select All tick it.
    assert row["default"] is False and row["category"] == "optional"
    assert "Off by default; Owner's Defaults and Select All tick it." in row["description"]
    assert "On by default" not in row["description"]
    assert "**Needs Last Names" in row["description"]
    assert "Virtual Families 2 Patcher\\Save N\\Data\\Number Names" in row["description"]
    assert "number_names_automatically" not in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert "number_names_automatically" in X.SOURCE_BACKED_OPTIONAL_SETTINGS


def test_off_by_default_ticked_by_owners_defaults_and_select_all():
    """The owner, 2026-12-17 ("Off by default"): Default Patches leaves it off, Owner's Defaults and Select All
    Patches tick it (an Optional patch, not Experimental), and a manifest row without "default" reads as off."""
    import export_offline_patch_bundle as X
    import offline_vf2_patcher_gui as gui
    row = next(r for r in X.SETTINGS if r["id"] == "number_names_automatically")
    assert row["default"] is False and row["category"] != "experimental"
    assert "number_names_automatically" not in gui.OWNERS_DEFAULT_OFF_SETTING_IDS
    assert "number_names_automatically" not in gui.SELECT_ALL_OFF_SETTING_IDS


def test_the_exporter_ships_the_dll_only_with_the_last_names_loader(tmp_path):
    import export_offline_patch_bundle as X
    assert X.number_names_asset_patches(tmp_path, None, {}) == []           # no Last Names loader: no records
    contract = {"LastNames": {"companion_dll": X.LAST_NAMES_DLL_NAME, "companion_ini": X.LAST_NAMES_INI_NAME}}
    with pytest.raises(ValueError, match="--number-names-dll"):
        X.number_names_asset_patches(tmp_path, None, contract)
    with pytest.raises(ValueError, match="must be an existing vf2numbers_b200.dll"):
        X.number_names_asset_patches(tmp_path, tmp_path / "other.dll", contract)
    assert X.NUMBER_NAMES_INI_TEXT == "[Patches]\r\nNumberNamesAutomatically=1\r\n"
    release = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--number-names-dll", args.number_names_dll)' in release and '"vf2numbers_b200.dll"' in release
    assert '"build_b200numbers.bat"' in (ROOT / "work" / "release_parallel.ps1").read_text(encoding="utf-8")


def test_the_new_dll_holds_no_game_address():
    for path in (SRC / "b200numbers.cpp", SRC / "number_names.h"):
        text = re.sub(r"//[^\n]*", "", path.read_text(encoding="utf-8"))
        text = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)
        found = [x for x in re.findall(r"0x[0-9A-Fa-f]{5,8}\b", text) if int(x, 16) >= 0x400000]
        assert not found, f"{path.name}: {found}"
    assert "VirtualProtect" not in (SRC / "b200numbers.cpp").read_text(encoding="utf-8")   # no hook


def test_the_names_agree_everywhere():
    dll = (SRC / "b200numbers.cpp").read_text(encoding="utf-8")
    assert '#define NN_HEADER "VF2 NUMBER NAMES v1"' in dll and number_names.SETTING_HEADER == "VF2 NUMBER NAMES v1"
    for export in ("B200Numbers_Next", "B200Numbers_Numeral", "B200Numbers_Given"):
        assert export in dll
    src = LASTNAMES.read_text(encoding="utf-8")
    assert 'L"vf2numbers.ini"' in src and 'L"vf2numbers_b200.dll"' in src
    assert 'L"Patches", L"NumberNamesAutomatically"' in src
    for export in ("B200Numbers_Next", "B200Numbers_Numeral", "B200Numbers_Given"):
        assert f'GetProcAddress(numbers, "{export}")' in src
    # the file: <save folder>\Virtual Families 2 Patcher\Save <N>\Data\Number Names\Virtual Families 2 Number Names...
    # (or, while the earlier family's waits to be set aside, the waiting file beside it: KeptPath)
    assert 'return slot && KeptPath(slot, "Number Names", file, cap, 0);' in src
    assert "bool known = NumbersFile(slot, file, sizeof(file));" in src
    assert 'SidePaths(slot, what, path, sizeof(path), aside, sizeof(aside), held, sizeof(held))' in src
    assert "DataPath(slot, what, path, pcap)" in src
    assert number_names.setting_path(Path("F"), 3) == (Path("F") / "Virtual Families 2 Patcher" / "Save 3" / "Data"
                                                       / "Number Names" / "Virtual Families 2 Number Names - Save 3.dat")
    bat = (NATIVE / "build_b200numbers.bat").read_text(encoding="utf-8")
    assert "/W4 /WX" in bat and "vf2numbers_b200.dll" in bat and "numbers_harness.exe" in bat


def test_the_number_comes_right_after_the_last_name_and_before_the_tree():
    src = LASTNAMES.read_text(encoding="utf-8")
    born = re.search(r"static void Born\(void \*baby\) \{\n    unsigned char \*b = \(unsigned char \*\)baby;\n"
                     r"    const char \*from = OnBirth\(gMother, b\);\n    NumberBorn\(b\);\n", src)
    assert born
    assert "    SiblingCount = 0;\n    Born(baby);\n    return NextBirth[0](tree, baby);\n" in src
    for k in (1, 2):
        assert f"{{ Born(baby); return NextBirth[{k}](tree, baby); }}" in src
    # loaded once the hooks are in, never before
    start = src.index("extern \"C\" __declspec(dllexport) void __cdecl B200LastNames_Startup")
    body = src[start:start + 4000]
    assert body.index("B200LastNames_Status.installed = 1;") < body.index("LoadNumbers();")
    # a new family sets the earlier family's numbers aside too
    # (or, numbering off, while an earlier family's file still waits to be set aside)
    assert 'if (NumbersNext || Waiting(CurrentSlot(), "Number Names")) SetAside(CurrentSlot(), "Number Names");' in src


def test_family_history_hears_where_the_last_name_came_from_once_the_baby_is_numbered():
    """Family History keeps the name a last name was given under (b200history.cpp B200History_LastNameGiven) and writes
    "Last name from:" only on a record with that very name (LastNameLine). A baby's last name is told to it after its
    number, so a numbered baby's Birth record keeps the line."""
    src = LASTNAMES.read_text(encoding="utf-8")
    born = src[src.index("static void Born(void *baby)"):]
    born = born[:born.index("\n}\n")]
    assert born.index("OnBirth(gMother, b)") < born.index("NumberBorn(b)") < born.index("Tell(b, from)")
    on_birth = src[src.index("static const char *OnBirth("):src.index("Number Duplicate Names Automatically\n")]
    assert "Give(baby, last, slot, 0)" in on_birth and "Tell(" not in on_birth
    give = src[src.index("static bool Give("):src.index("static bool UsedNowHas(")]
    assert "Tell(villager, from);" in give and "B200History_LastNameGiven" not in give


def test_an_earlier_baby_of_the_same_conception_is_a_namesake():
    """Impregnate names every baby at the conception and each stays inactive until the delivery (Impregnate writes the
    baby's active byte 0 right after its AddOffspring; b200_history_sites.py vm_birth makes it active), so counting
    only the active left an earlier twin out, and twins named alike both kept the name. The babies of this conception
    so far count, inactive or not (the first baby's call starts the list); any other inactive slot still does not."""
    src = LASTNAMES.read_text(encoding="utf-8")
    number_born = src[src.index("static void NumberBorn("):src.index("static void LoadNumbers(")]
    assert "!IsSibling(v) && (!v[LN_VILLAGER_ACTIVE]" in number_born
    birth1 = src[src.index("static bool __fastcall Birth1("):src.index("static bool __fastcall Birth2(")]
    assert birth1.index("SiblingCount = 0;") < birth1.index("Born(baby);")
    born = src[src.index("static void Born(void *baby)"):]
    born = born[:born.index("\n}\n")]
    assert born.index("NumberBorn(b)") < born.index("Siblings[SiblingCount++] = b")


def test_the_household_layout_comes_from_the_proved_sites():
    header = (NATIVE / "b200lastnames" / "b200lastnames_sites.h").read_text()
    for name, value in (("VILLAGER_STRIDE", H.VILLAGER_STRIDE), ("HOUSEHOLD_SLOTS", H.HOUSEHOLD_SLOTS),
                        ("VILLAGER_ACTIVE", H.VILLAGER_ACTIVE), ("VILLAGER_LEFT_HOME", H.VILLAGER_LEFT_HOME),
                        ("VILLAGER_HEALTH", H.VILLAGER_HEALTH)):
        assert getattr(S, name) == value
        assert f"#define LN_{name} 0x{value:X}u" in header


def test_docs_describe_the_patch():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    log = (ROOT / "Transparency Log.txt").read_text(encoding="utf-8")
    howto = (ROOT / "How to Use.txt").read_text(encoding="utf-8")
    for text in (readme, log, howto):
        assert "Number Duplicate Names Automatically" in text
    for text in (readme, log):
        assert "vf2numbers_b200.dll" in text and "vf2numbers.ini" in text
    assert (ROOT / "docs" / "NUMBER_NAMES.md").is_file()


# ===================================================================== with Visual Studio
@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    if not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    out = tmp_path_factory.mktemp("numbers")
    env = dict(os.environ, VF2_NUMBERS_BUILD_DIR=str(out))
    r = subprocess.run(["cmd.exe", "/c", str(NATIVE / "build_b200numbers.bat"), "harness"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return {"dll": out / "vf2numbers_b200.dll", "harness": out / "numbers_harness.exe"}


def test_the_harness_passes_every_check(tools, tmp_path):
    folder = tmp_path / "files"
    folder.mkdir()
    r = subprocess.run([str(tools["harness"]), str(folder)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.strip().splitlines()[-1] == f"{HARNESS_CHECKS} checks, 0 failed"
    assert r.stdout.count("  ok   ") == HARNESS_CHECKS


def test_the_exporter_stages_the_built_dll_and_its_ini(tools, tmp_path):
    import export_offline_patch_bundle as X
    contract = {"LastNames": {"companion_dll": X.LAST_NAMES_DLL_NAME, "companion_ini": X.LAST_NAMES_INI_NAME}}
    records = X.number_names_asset_patches(tmp_path, tools["dll"], contract)
    assert [Path(r["file_path"]).name for r in records] == ["vf2numbers_b200.dll", "vf2numbers.ini"]
    for r in records:
        assert r["requires"] == ["core_executable", "last_names", "number_names_automatically"]
        assert r["remove_when_disabled"] is True
    assert (tmp_path / records[1]["source_path"]).read_bytes() == X.NUMBER_NAMES_INI_TEXT.encode("ascii")


# ===================================================================== under emulation
class NumbersStandIn:
    """vf2numbers_b200.dll's B200Numbers_Next / _Numeral / _Given (runtime/native/b200numbers/number_names.h), in
    Python: the number after the highest a living namesake or the file's `used` numbers hold. Every call is kept."""

    def __init__(self, used=None, loads=True):
        self.used = {k: set(v) for k, v in (used or {}).items()}   # name -> numbers the save's file keeps
        self.loads = loads                                          # False: LoadLibraryW finds no DLL
        self.calls = []

    @staticmethod
    def _utf8(emu, p):
        raw = b""
        while True:
            c = emu.read(p + len(raw), 1)
            if c == b"\0":
                return raw.decode("utf-8")
            raw += c

    def next(self, emu):
        file_p, name_p, living_p, count = emu.arg(0), emu.arg(1), emu.arg(2), _s32(emu.arg(3))
        file = self._utf8(emu, file_p) if file_p else None
        name = self._utf8(emu, name_p)
        living = [self._utf8(emu, emu.r32(living_p + 4 * i)) for i in range(count)]
        self.calls.append(("next", file, name, living))
        if gen.unnumbered(name) != name:
            return 0, 0
        highest = 0
        for other in living:
            if gen.unnumbered(other) == name:
                value = gen.roman_value(other.rsplit(" ", 1)[-1]) if other != name else 1
                highest = max(highest, value or 1)
        if file is not None:
            highest = max([highest] + list(self.used.get(name, ())))
        return (highest + 1 if 0 < highest < 3999 else 0), 0

    def numeral(self, emu):
        n, out = _s32(emu.arg(0)), emu.arg(1)
        text = gen.roman(n).encode("ascii")
        emu.write(out, text + b"\0")
        return len(text), 0

    def given(self, emu):
        file_p, name_p, n = emu.arg(0), emu.arg(1), _s32(emu.arg(2))
        file = self._utf8(emu, file_p) if file_p else None
        name = self._utf8(emu, name_p)
        self.calls.append(("given", file, name, n))
        if file is not None:
            self.used.setdefault(name, set()).add(n)
        return (1 if file is not None else 0), 0


NUMBERS_FILE = (SAVE_FOLDER + "\\Virtual Families 2 Patcher\\Save 2\\Data\\Number Names\\"
                "Virtual Families 2 Number Names - Save 2.dat")
STATUS_NUMBERED = 36                     # LnStatus.numbered


class Home:
    """The family at home: villagers in the household array of the game's villager manager (core variant), where the
    game spawns them; the mother Ann Bo (slot 0) and her husband Bob Lee (on the record)."""

    def __init__(self, built, numbers):
        self.numbers = numbers
        self.w, self.sites = _installed(built, numbers=numbers)
        self.e = self.w.e
        self.fam = Family(self.w, self.sites)
        self.array = H.CORE_VALUES["VILLAGER_MANAGER"] + H.VILLAGER_ARRAY_OFFSET
        self.mum = self.put(0, "Ann Bo", 1, 3, 4)
        self.e.w32(self.mum + S.VILLAGER_FATHER_HEAD, 7)
        self.e.w32(self.mum + S.VILLAGER_FATHER_BODY, 8)
        self.fam.peep(0, "Ann Bo", 1, 3, 4, 0)
        self.fam.peep(1, "Bob Lee", 0, 7, 8, 1)
        self.births = 0
        # B200's family-tree appearance observer: AddOffspring's last call (ft_add_offspring + 0x7B, inside the proved
        # pin) hands it the new record. For a villager the manager holds (these babies are in the household array)
        # it goes on into the game's own text manager and CRT heap, whose imports this emulator never binds, so it is
        # a seam here as in b200_kids_scenarios.py and b200_history_scenarios.py. It keeps the name each record had.
        at = self.sites["FT_ADD_OFFSPRING"] + 0x7B
        assert self.e.read(at, 1) == b"\xE8"
        self.observed: list[str] = []
        self.e.seam_live(_handler(self.w, at),
                         lambda emu: (self.observed.append(T.decode(self.w.text(emu.arg(0), 25))), (0, 4))[1])

    def put(self, slot, name, gender, head, body, active=1, left=0, health=100):
        e, v = self.e, self.array + slot * H.VILLAGER_STRIDE
        e.write(v + NAME, T.field_bytes(name, 25))
        e.w32(v + S.VILLAGER_GENDER, gender)
        e.w32(v + S.VILLAGER_HEAD, head)
        e.w32(v + S.VILLAGER_BODY, body)
        e.w32(v + S.VILLAGER_SLOT, slot)
        e.write(v + H.VILLAGER_ACTIVE, bytes([active]))
        e.write(v + H.VILLAGER_LEFT_HOME, bytes([left]))
        e.w32(v + H.VILLAGER_HEALTH, health)
        return v

    def born(self, slot, first, gender=0):
        baby = self.put(slot, first, gender, 5, 6)
        site = self.sites[("CALL_BIRTH1", "CALL_BIRTH2", "CALL_BIRTH3")[self.births % 3]]
        assert self.e.call(_handler(self.w, site), [baby], ecx=self.fam.tree, edi=self.mum) & 0xFF == 1
        self.births += 1
        return baby

    def numbered(self):
        return self.e.r32(self.w.x("B200LastNames_Status") + STATUS_NUMBERED)


def test_a_baby_named_like_someone_at_home_is_numbered_before_the_tree_records_it(built):
    numbers = NumbersStandIn()
    h = Home(built, numbers)
    h.put(1, "Cid Lee", 0, 9, 9)                      # a living Cid Lee at home
    baby = h.born(2, "Cid")
    assert h.fam.name(baby) == "Cid Lee II" and h.fam.child_record(0) == "Cid Lee II"
    assert h.observed == ["Cid Lee II"]                       # the game's observer saw the numbered record
    asked = [c for c in numbers.calls if c[0] == "next"][0]
    assert asked[1].lower() == NUMBERS_FILE.lower() and asked[2] == "Cid Lee"
    assert sorted(asked[3]) == ["Ann Bo", "Cid Lee"]          # everyone else at home, never the baby
    assert ("given", asked[1], "Cid Lee", 2) in numbers.calls
    assert h.numbered() == 1
    assert any(p.lower().endswith("\\vf2numbers_b200.dll") for p in h.w.loaded)
    # a second namesake: the highest at home is II, so III
    third = h.born(3, "Cid")
    assert h.fam.name(third) == "Cid Lee III" and h.numbered() == 2


def test_a_number_the_file_keeps_is_never_given_again(built):
    h = Home(built, NumbersStandIn(used={"Cid Lee": {2, 3}}))
    h.put(1, "Cid Lee", 0, 9, 9)
    assert h.fam.name(h.born(2, "Cid")) == "Cid Lee IV"


def test_a_namesake_who_left_or_died_counts_only_through_the_file(built):
    h = Home(built, NumbersStandIn())
    h.put(1, "Cid Lee", 0, 9, 9, left=1)
    h.put(3, "Cid Lee", 0, 9, 8, health=0)
    h.put(4, "Cid Lee", 0, 9, 7, active=0)
    baby = h.born(2, "Cid")
    assert h.fam.name(baby) == "Cid Lee" and h.numbered() == 0
    h2 = Home(built, NumbersStandIn(used={"Cid Lee": {2}}))
    assert h2.fam.name(h2.born(2, "Cid")) == "Cid Lee III"


def test_a_baby_with_no_namesake_keeps_its_name(built):
    h = Home(built, NumbersStandIn())
    h.put(1, "Dee Lee", 1, 9, 9)
    assert h.fam.name(h.born(2, "Cid")) == "Cid Lee" and h.numbered() == 0


def test_twins_named_alike_are_numbered_though_neither_is_delivered_yet(built):
    """The second baby of a conception named like the first (inactive until the delivery, as Impregnate leaves it) is
    numbered; an inactive slot that is no baby of this conception is still no namesake."""
    h = Home(built, NumbersStandIn())
    h.put(4, "Cid Lee", 0, 9, 7, active=0)            # an unused slot
    first = h.born(2, "Cid")
    h.e.write(first + H.VILLAGER_ACTIVE, b"\0")       # Impregnate: inactive until the delivery
    second = h.born(3, "Cid")
    assert h.fam.name(first) == "Cid Lee" and h.fam.name(second) == "Cid Lee II" and h.numbered() == 1


def test_a_numbered_name_with_no_room_is_left_for_repair(built):
    numbers = NumbersStandIn()
    h = Home(built, numbers)
    h.put(1, "Maximilianus Lee", 0, 9, 9)             # 16 bytes; "Maximilianus Lee II" would be 19
    baby = h.born(2, "Maximilianus")
    assert h.fam.name(baby) == "Maximilianus Lee" and h.numbered() == 0
    assert not [c for c in numbers.calls if c[0] == "given"]


def test_nothing_is_numbered_with_the_setting_off_or_the_dll_missing(built):
    off = Home(built, None)
    off.put(1, "Cid Lee", 0, 9, 9)
    assert off.fam.name(off.born(2, "Cid")) == "Cid Lee" and off.w.loaded == []
    missing = Home(built, NumbersStandIn(loads=False))
    missing.put(1, "Cid Lee", 0, 9, 9)
    assert missing.fam.name(missing.born(2, "Cid")) == "Cid Lee" and len(missing.w.loaded) == 1


def test_a_baby_outside_the_household_array_is_not_numbered(built):
    numbers = NumbersStandIn()
    h = Home(built, numbers)
    h.put(1, "Cid Lee", 0, 9, 9)
    baby = h.fam.villager("Cid", 0, 5, 6, 2)          # a villager on the heap: never the game's
    h.e.call(_handler(h.w, h.sites["CALL_BIRTH1"]), [baby], ecx=h.fam.tree, edi=h.mum)
    assert h.fam.name(baby) == "Cid Lee" and numbers.calls == []


def test_a_new_family_sets_the_earlier_familys_numbers_aside(built):
    """As the Last Names record (test_b200_last_names.test_a_new_family_sets_the_earlier_familys_record_aside): the
    earlier family's Number Names file is moved aside, never deleted."""
    from test_b200_last_names import World, S as LS
    w = World(built["test"], numbers=NumbersStandIn())
    e = w.e
    out, sites_buf = e.alloc(4 * 40), e.alloc(4 * 32)
    e.call(w.x("B200LastNames_TestPlan"), [1, out, sites_buf])
    sites = {name: e.r32(sites_buf + 4 * i) for i, name in enumerate(LS.ADDRESS_CONSTANTS)}
    stub = e.fake_code(b"\xB0\x01\xC2\x04\x00")             # another companion's handler: mov al, 1; ret 4
    site = sites["CALL_NEW_FAMILY"]
    e.write(site, b"\xE8" + struct.pack("<i", stub - (site + 5)))
    e.call(w.x("B200LastNames_Startup"))
    fam = Family(w, sites)
    earlier = number_names.render(True, {"Cid Lee": {2}})
    w.files[NUMBERS_FILE.lower()] = earlier
    founder = fam.villager("Zoe", 1, 2, 2, 0)
    assert e.call(_handler(w, site), [founder], ecx=fam.tree) & 0xFF == 1
    assert NUMBERS_FILE.lower() not in w.files
    assert w.files[NUMBERS_FILE.lower()[:-4] + " (earlier family).dat"] == earlier
