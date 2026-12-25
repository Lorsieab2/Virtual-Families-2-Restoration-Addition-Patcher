"""Family Statistics (vf2stats_b200.dll, runtime/native/b200stats/family_stats.h; docs/FAMILY_STATISTICS.md).

* always: the setting row and its records (the DLL and vf2stats.ini, which require the Family History log, so the
  patcher ticks the log with it), the bridge in vf2history_b200.dll (loaded only with vf2stats.ini's
  [Patches] FamilyStatistics=1, the Save slot chained (also for the Daily changes record), slots 1..5 only), the new
  gs_save pin, no game address in the new DLL, no executable byte for it;
* with the B200 core executable (VF2_B200_CORE_EXE): the gs_save pin and theGameState's Save slot are proved;
* with VF2_VCVARS32: the shipped DLL builds with /W4 /WX and exports its one entry point, and the harness
  (runtime/native/b200stats/family_stats_harness.cpp, which includes the very family_stats.h the DLL ships) runs every
  row's counting, the same-family rules and the file safety on a test's own files;
* the Family History DLL's side, run in the emulator over the real core executable (the Save slot planned with or
  without Family Statistics, the family at home handed over), is in tests/test_b200_family_history.py, which builds
  that DLL.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
SRC = RUNTIME / "native" / "b200stats"
VCVARS = os.environ.get("VF2_VCVARS32")
CORE_EXE = os.environ.get("VF2_B200_CORE_EXE")
STAMP = "[2026-10-24 12:34:56] "
sys.path.insert(0, str(RUNTIME))
sys.path.insert(0, str(RUNTIME / "tools"))
sys.path.insert(0, str(ROOT / "work"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import b200_history_sites as S  # noqa: E402


# ===================================================================== always
def test_the_setting_row():
    import export_offline_patch_bundle as X
    ids = [s["id"] for s in X.SETTINGS]
    row = next(s for s in X.SETTINGS if s["id"] == "family_statistics")
    assert row["label"] == "Family Statistics" and row["category"] == "optional" and row["default"] is True
    assert ids.index("family_statistics") == ids.index("family_history") + 1
    assert "Virtual Families 2 Patcher\\Save N\\Statistics\\Family Statistics.txt" in row["description"]
    assert "family_statistics" in X.FINAL_PLAYTEST_DEFAULT_ON_SETTINGS
    assert X.FAMILY_STATISTICS_INI_TEXT == "[Patches]\r\nFamilyStatistics=1\r\n"
    assert "family_statistics" not in X.RUNTIME_FLAG_SECTION_BY_SETTING, "no executable byte of its own"


def test_no_family_history_loader_no_records(tmp_path):
    import export_offline_patch_bundle as X
    assert X.family_statistics_asset_patches(tmp_path, None, {}) == [], "no Family History loader: no records"
    with pytest.raises(ValueError):
        X.family_statistics_asset_patches(tmp_path, None, {"FamilyHistory": {}})


def test_the_release_script_ships_the_dll():
    text = (ROOT / "work" / "export_release_bundle.py").read_text(encoding="utf-8")
    assert '("--family-statistics-dll", args.family_statistics_dll)' in text
    assert 'ROOT / "runtime" / "build" / "vf2stats_b200.dll"' in text


def test_the_new_dll_holds_no_game_address():
    for name in ("b200stats.cpp", "family_stats.h", "family_stats_live.h"):
        text = (SRC / name).read_text(encoding="utf-8")
        assert not re.search(r"0x4[0-9A-Fa-f]{5}\b|0x5[0-9A-Fa-f]{5}\b|0x6[0-9A-Fa-f]{5}\b", text), name
    assert "patch_mobile_furniture_pack" not in (SRC / "b200stats.cpp").read_text(encoding="utf-8")


def test_the_history_dll_bridges_only_while_the_setting_is_on():
    cpp = (RUNTIME / "native" / "b200history" / "b200history.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert 'Beside(L"vf2stats.ini", path);' in cpp
    assert 'GetPrivateProfileIntW(L"Patches", L"FamilyStatistics", 0, path) != 1) return;' in cpp
    assert 'Beside(L"vf2stats_b200.dll", path);' in cpp
    assert 'GetProcAddress(stats, "B200Stats_AfterSave")' in cpp
    assert cpp.index("if (on) LoadStatistics();") < cpp.index("int built = BuildPlan(on, plan);")
    assert "bool chainSave = SlotChain(vt + HIST_GS_SAVE_VSLOT, SITE(GS_SAVE), &save);" in cpp
    assert "if (StatsAfterSave && !chainSave) return false;" in cpp
    # (the held "Appearance changed" records first, #13: written at the save, before the Daily changes record)
    assert "if (ok && slot >= 1 && slot <= 5) {\n        ReleaseHeld(slot, true);" in cpp
    assert cpp.index("        ReleaseHeld(slot, true);") < cpp.index("        DailySaved(slot);")
    assert "        StatisticsAfterSave(slot);\n    }" in cpp
    assert "if (!Active(v) || v[HIST_VILLAGER_LEFT_HOME] || I32(v, HIST_VILLAGER_HEALTH) <= 0) continue;" in cpp


def test_the_save_pin_and_slot():
    assert S.GS_SAVE_VSLOT == 0x38 and S.FUNCTIONS["GS_SAVE"] == "gs_save"
    pin = next(p for p in S.PINS if p.name == "gs_save")
    assert pin.skip == S.KIDS_HOOKED, "Up to 28 Children hooks theGameState::Save's entry"
    tool = (RUNTIME / "tools" / "gen_b200_history_sites.py").read_text(encoding="utf-8")
    assert "theGameState's vtable does not hold Save at slot 14" in tool
    header = (RUNTIME / "native" / "b200history" / "b200history_sites.h").read_text(encoding="utf-8")
    assert "#define HIST_GS_SAVE_VSLOT 0x38u" in header and "HIST_SITE_GS_SAVE," in header


def test_the_pins_are_proved_on_the_core_executable():
    if not CORE_EXE or not Path(CORE_EXE).is_file():
        pytest.skip("VF2_B200_CORE_EXE is not set to the B200 core executable")
    import gen_b200_history_sites as G
    model = G.validate(Path(CORE_EXE).read_bytes())
    assert G.render_header(model) == (RUNTIME / "native" / "b200history" / "b200history_sites.h").read_text()


def test_docs_and_guides_describe_it():
    doc = (ROOT / "docs" / "FAMILY_STATISTICS.md").read_text(encoding="utf-8")
    for row in ROWS:
        assert row in doc, row
    for rel in ("src/vf2_how_to_use.json", "work/vf2_how_to_use.json"):
        guide = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        assert "family_statistics" in json.dumps(guide), rel
    assert "Family Statistics" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "vf2stats_b200.dll" in (ROOT / "Transparency Log.txt").read_text(encoding="utf-8")


ROWS = ["Family members at home", "Oldest family member at home", "Current generation", "Generations begun",
        "Babies conceived", "Babies born", "Single births", "Babies born as twins", "Babies born as triplets",
        "Marriages", "Remarriages", "Same-sex marriages", "Divorces", "Family members who joined",
        "Family members who left home", "Deaths", "Oldest age at death", "Family members revived",
        "Family members renamed", "Random Events", "Email Events", "Popup Events"]


# ===================================================================== built
@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to vcvars32.bat")
    out = tmp_path_factory.mktemp("vf2stats-build")
    env = dict(os.environ, VF2_STATS_BUILD_DIR=str(out))
    r = subprocess.run(["cmd.exe", "/c", str(RUNTIME / "native" / "build_b200stats.bat"), "harness"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return {"dll": out / "vf2stats_b200.dll", "harness": out / "family_stats_harness.exe"}


def test_the_shipped_dll_exports_its_entry_point(tools):
    data = tools["dll"].read_bytes()
    assert b"B200Stats_AfterSave" in data and b"B200Stats_Status" in data


def test_the_records_need_the_family_history_log(tools, tmp_path):
    import export_offline_patch_bundle as X
    records = X.family_statistics_asset_patches(tmp_path / "bundle", tools["dll"], {"FamilyHistory": {}})
    assert [r["file_path"].rsplit("/", 1)[1] for r in records] == ["vf2stats_b200.dll", "vf2stats.ini"]
    for r in records:
        assert r["requires"] == ["core_executable", "family_history", "family_statistics"]
        assert r["remove_when_disabled"] is True
    ini = tmp_path / "bundle" / "payload" / "FamilyStatistics" / "vf2stats.ini"
    assert ini.read_bytes() == b"[Patches]\r\nFamilyStatistics=1\r\n"


def test_the_shared_code_is_word_for_word_the_vf1_patchers():
    vf1 = os.environ.get("VF1_REPO")
    if not vf1 or not (Path(vf1) / "native" / "vf1stats").is_dir():
        pytest.skip("set VF1_REPO to a Virtual Families 1 patcher checkout to compare the shared files")
    for name in ("family_stats.h", "family_stats_live.h", "family_stats_harness.cpp"):
        assert (SRC / name).read_bytes() == (Path(vf1) / "native" / "vf1stats" / name).read_bytes(), name


def fp(tools, sex, head, body) -> str:
    r = subprocess.run([str(tools["harness"]), "fp", str(sex), str(head), str(body)], capture_output=True, text=True)
    assert r.returncode == 0
    return r.stdout.strip()


def people_file(path: Path, people) -> Path:
    path.write_text("".join(f"{s}\t{f}\t{a}\t{n}\n" for s, f, a, n in people), encoding="utf-8")
    return path


class Slot:
    """A save slot folder of a test: its Family History files and the harness's save step."""

    def __init__(self, tools, root: Path, deep: bool = False):
        """`deep`: the slot folder below a save folder so deep that the game's save path stays under MAX_PATH but the
        slot's log, statistics and set-aside files are past it (260). `files` is the folder as the test reads and
        writes it: by its long form when deep, whatever the machine's long-path setting."""
        if deep:
            from b200_time_emu import deep_folder
            root = Path(deep_folder(str(root.parent / "saves"))) / "Virtual Families 2 Patcher" / root.name
        self.tools, self.root = tools, root
        self.files = Path("\\\\?\\" + str(root)) if deep else root
        (self.files / "Logs" / "Family History").mkdir(parents=True, exist_ok=True)

    def log(self, k: int, *records: str, header="Family: Smith (Save 1)"):
        path = self.files / "Logs" / "Family History" / f"Family History {k}.txt"
        text = path.read_text(encoding="utf-8") if path.exists() else header + "\r\n"
        text += "".join(r.replace("\n", "\r\n") + "\r\n" for r in records)
        path.write_text(text, encoding="utf-8", newline="")

    def save(self, people, generation=1, family="Smith", game=2) -> int:
        people_file(self.files.parent / f"{self.root.name}-people.txt", people)
        pf = self.root.parent / f"{self.root.name}-people.txt"
        r = subprocess.run([str(self.tools["harness"]), "save", str(self.root), str(pf), str(game), "1",
                            str(generation), family, "2026-11-29 10:00:00"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        return int(r.stdout.strip())

    @property
    def stats(self) -> Path:
        return self.files / "Statistics" / "Family Statistics.txt"

    @property
    def dat(self) -> Path:
        return self.files / "Statistics" / "Family Statistics.dat"

    def rows(self) -> dict[str, str]:
        out = {}
        for line in self.stats.read_text(encoding="utf-8").splitlines():
            if ": " in line:
                key, value = line.rsplit(": ", 1)
                out[key] = value
        return out


def rec(kind: str, n: int, *lines: str, when=STAMP) -> str:
    return f"{when}{kind} {n}\n" + "".join(f"{l}\n" for l in lines)


ANN = (0, None, 26, "Ann")


def family(tools, *people):
    return [(s, fp(tools, *look) if look else "00000000", age, name) for s, look, age, name in people]


def test_every_row_counts_exactly_its_records(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1,
             rec("Family Tree", 1, "  Parent: Ann", "  Child: Old", "  Generation: 1", when="[backfilled, no date] "),
             rec("Generation", 1, "  Name: Ann", "  How: Founder (adopted and started the family)", "  Generation: 1"),
             rec("Marriage", 1, "  Family member: Ann", "    Age: 26", "    Sex: Female", "  Married: Bob", "    Age: 27",
                 "    Sex: Male", "  Current spouse of Ann: Bob"),
             rec("Conception", 1, "  Mother: Ann", "    Sex: Female", "  Father: Bob", "    Sex: Male"),
             rec("Conception", 2, "  Mother: Ann", "  Father: (unknown)"),
             rec("Birth", 1, "  Child: Cid", "    Sex: Male", "  Born as: Single birth"),
             rec("Birth", 2, "  Child: Dee", "  Born as: Twin"),
             rec("Birth", 3, "  Child: Eve", "  Born as: Twin"),
             rec("Birth", 4, "  Child: F1", "  Born as: Triplet"),
             rec("Birth", 5, "  Child: F2", "  Born as: Triplet"),
             rec("Birth", 6, "  Child: F3", "  Born as: Triplet"),
             rec("Death", 1, "  Name: Bob", "  Age at death: 71", "  Sex: Male", "  Cause of death: Old age"),
             rec("Death", 2, "  Name: F3", "  Age at death: 2", "  Cause of death: Disease"),
             rec("Death", 3, "  Name: Gus", "  Age at death: 82", "  Cause of death: Old age"),
             rec("Divorce", 1, "  Family member: Ann", "  Divorced: Hal", "  How: Divorce Spouse"),
             rec("Marriage", 2, "  Family member: Ann", "    Sex: Female", "  Married: Ida", "    Sex: Female",
                 "  Remarried: yes", "  Earlier spouse: Bob (died)"),
             rec("Arrived", 1, "  Name: Wren", "  Age at arrival: 3", "  How: Adopted (Adopt Outside Child)"),
             rec("Arrived", 2, "  Name: Zed", "  How: Adopted (Popup Event: The Little Visitor)"),
             rec("Arrived", 3, "  Name: Yan", "  How: Adopted (Adopt Outside Child)"),
             rec("Left Home", 1, "  Name: Cid", "  What happened: Cid is going to college!"),
             rec("Left Home", 2, "  Name: Dee", "  What happened: Dee is going to college!"),
             rec("Left Home", 3, "  Name: Eve", "  What happened: Sent to Boarding School"),
             rec("Random Event", 1, "  Popup Event: The Little Visitor", "  Choice: A"),
             rec("Random Event", 2, "  Email Event: Subject: Tax Audit"),
             rec("Random Event", 3, "  Email Event: A marriage proposal (the dating e-mail)"),
             rec("Renamed", 1, "  Old name: Cid", "  New name: Zed"),
             rec("Arrived", 4, "  Name: Bob", "  How: Revived (Revive a Family Member)"),     # the old form
             rec("Revived", 1, "  Name: Gus", "  Age: 20", "  Age at death: 82", "  How: Revive a Family Member",
                 "  Returned as: Parent", "  Family role: Parent"),
             rec("New Generation", 1, "  Name: Wren", "  How: Heir (inherited the house)"),
             rec("Family Renamed", 1, "  Old name: Smith", "  New name: Smith"))
    people = family(tools, (0, (1, 3, 4), 61, "Ann"), (2, (0, 5, 6), 20, "Bob"), (3, (1, 7, 7), 61, "Wren"))
    assert slot.save(people, generation=2) == 1
    r = slot.rows()
    assert r["Family members at home"] == "3"
    assert r["Oldest family member at home"] == "Ann, Wren (61)"
    assert r["Current generation"] == "2"
    assert r["Generations begun"] == "2"
    assert r["Babies conceived"] == "2"
    assert (r["Babies born"], r["  Single births"], r["  Babies born as twins"], r["  Babies born as triplets"]) == \
        ("6", "1", "2", "3")
    assert (r["Marriages"], r["  Remarriages"], r["  Same-sex marriages"]) == ("2", "1", "1")
    assert r["Divorces"] == "1"
    # an old "Arrived" record whose How is "Revived ..." is a revival, not one who joined (2026-12-03)
    assert r["Family members who joined"] == "3" and "  Revived (Revive a Family Member)" not in r
    assert r["Family members revived"] == "2"
    assert r["  Adopted (Adopt Outside Child)"] == "2" and r["  Adopted (Popup Event: The Little Visitor)"] == "1"
    assert r["Family members who left home"] == "3"
    assert r["  Went to college"] == "2" and r["  Sent to Boarding School"] == "1"
    assert r["Deaths"] == "3" and r["  Old age"] == "2" and r["  Disease"] == "1"
    assert r["Oldest age at death"] == "82 (Gus)"
    assert r["Family members renamed"] == "1"
    assert (r["Random Events"], r["  Email Events"], r["  Popup Events"]) == ("3", "2", "1")
    for vf1_only in ("Roll the Dice used", "Pick an Event used"):
        assert vf1_only not in r, vf1_only          # Virtual Families 1 rows
    # the backfilled Family Tree record counts for nothing; every other record is one of the counted ones
    assert "29 records from 2026-10-24 12:34:56 on" in slot.stats.read_text(encoding="utf-8")
    for row in ROWS:
        assert row in r or "  " + row in r, row


def test_an_empty_log_counts_zero_and_says_so(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1)
    assert slot.save([]) == 1
    r = slot.rows()
    assert r["Family members at home"] == "0" and r["Oldest family member at home"] == "(nobody at home)"
    assert r["Babies born"] == "0" and r["Deaths"] == "0" and r["Oldest age at death"] == "(no deaths)"
    assert "0 records." in slot.stats.read_text(encoding="utf-8")


def test_records_in_every_file_count(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Death", 1, "  Name: A", "  Age at death: 50", "  Cause of death: Old age"))
    slot.log(2, rec("Death", 2, "  Name: B", "  Age at death: 90", "  Cause of death: Old age"))
    assert slot.save(family(tools, (0, (1, 1, 1), 30, "Ann"))) == 1
    assert slot.rows()["Deaths"] == "2" and slot.rows()["Oldest age at death"] == "90 (B)"


def test_only_the_family_after_an_eviction_or_start_over_counts(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Old", "  Born as: Single birth"),
             rec("Evict Family", 1, "  Family members: Ann, Bob"),
             rec("Generation", 2, "  Name: New", "  How: Founder (after the eviction)"),
             rec("Birth", 2, "  Child: Kid", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 2, 3), 20, "New"))) == 1
    assert slot.rows()["Babies born"] == "1" and slot.rows()["Generations begun"] == "1"
    slot2 = Slot(tools, tmp_path / "Save 2")
    slot2.log(1, rec("Start Over", 1, "  The earlier family's history was cleared."),
              rec("Generation", 1, "  Name: Ann"))
    assert slot2.save(family(tools, (0, (1, 2, 3), 20, "Ann"))) == 1
    assert slot2.rows()["Generations begun"] == "1"
    assert "1 record from" in slot2.stats.read_text(encoding="utf-8")


# ---- the same family
def same(tools, tmp_path, was, now) -> int:
    a = people_file(tmp_path / "was.txt", was)
    b = people_file(tmp_path / "now.txt", now)
    r = subprocess.run([str(tools["harness"]), "same", str(a), str(b)], capture_output=True, text=True)
    assert r.returncode == 0
    return int(r.stdout)


def test_the_same_family_rules(tools, tmp_path):
    ann, bob, cid = (1, 3, 4), (0, 5, 6), (0, 7, 8)
    was = family(tools, (0, ann, 30, "Ann"), (1, bob, 31, "Bob"), (2, cid, 3, "Cid"))
    # any shared person: the same family, also after births, deaths and a rename
    assert same(tools, tmp_path, was, family(tools, (0, ann, 31, "Annabel"), (5, (1, 1, 1), 0, "Baby"))) == 1
    # nobody shared: a new family in the same slot
    assert same(tools, tmp_path, was, family(tools, (0, (1, 9, 9), 18, "Zoe"), (1, (0, 9, 8), 19, "Yan"))) == 0
    # the same look in another household slot is not the same person
    assert same(tools, tmp_path, was, family(tools, (4, ann, 30, "Ann"))) == 0
    # names alone (looks changed): the same family only as a strict majority of the smaller family
    assert same(tools, tmp_path, was, family(tools, (0, (1, 1, 2), 30, "Ann"), (1, (0, 1, 3), 31, "Bob"))) == 1
    assert same(tools, tmp_path, was, family(tools, (0, (1, 1, 2), 30, "Ann"), (1, (0, 1, 3), 31, "Max"))) == 0
    # nobody recorded, or nobody at home: nothing to compare
    assert same(tools, tmp_path, [], was) == 1 and same(tools, tmp_path, was, []) == 1


@pytest.mark.parametrize("deep", [False, True], ids=["short_folder", "deep_folder"])
def test_a_new_family_in_the_same_slot_starts_again(tools, tmp_path, deep):
    """Deep: the slot folder below a 200-character save folder (its files past 260), each read, written and set aside
    by its long form (runtime/native/common/long_path.h). Before it the DLL refused any statistics file past
    MAX_PATH outright (FS_FAILED) and its ANSI calls failed there: no statistics were ever written."""
    slot = Slot(tools, tmp_path / "Save 1", deep)
    if deep:
        dat = str(slot.root / "Statistics" / "Family Statistics.dat")
        assert len(str(slot.root.parent.parent / "Virtual Families 221.ldw")) < 260 < len(dat)
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    old = family(tools, (0, (1, 3, 4), 30, "Ann"))
    assert slot.save(old) == 1
    assert slot.rows()["Babies born"] == "1"
    # the log never saw the change (no Evict Family, Start Over or new log): only what comes after it counts
    new = family(tools, (0, (1, 9, 9), 18, "Zoe"))
    assert slot.save(new) == 2
    assert slot.rows()["Babies born"] == "0"
    kept = sorted(p.name for p in (slot.files / "Statistics").iterdir())
    assert any(re.fullmatch(r"Family Statistics\.previous-family-\d+-0\.txt", n) for n in kept), kept
    assert any(re.fullmatch(r"Family Statistics\.previous-family-\d+-0\.dat", n) for n in kept), kept
    aside = next(p for p in (slot.files / "Statistics").iterdir() if p.name.endswith("-0.txt"))
    assert "Babies born: 1" in aside.read_text(encoding="utf-8")
    slot.log(1, rec("Birth", 2, "  Child: Kid", "  Born as: Single birth"))
    assert slot.save(new) == 1
    assert slot.rows()["Babies born"] == "1"
    assert not list(slot.files.rglob("*.tmp"))


def test_a_new_family_after_an_eviction_counts_from_the_eviction(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 3, 4), 30, "Ann"))) == 1
    slot.log(1, rec("Evict Family", 1, "  Family members: Ann"))
    assert slot.save([]) == 1                         # nobody at home: the recorded family is kept
    assert "people=1" in slot.dat.read_text(encoding="utf-8")
    slot.log(1, rec("Generation", 2, "  Name: Zoe", "  How: Founder (after the eviction)"))
    assert slot.save(family(tools, (0, (1, 9, 9), 18, "Zoe"))) == 2
    assert slot.rows()["Generations begun"] == "1" and slot.rows()["Babies born"] == "0"


def test_a_log_begun_again_counts_from_its_start(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"),
             rec("Birth", 2, "  Child: Dee", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 3, 4), 30, "Ann"))) == 1
    (slot.root / "Logs" / "Family History" / "Family History 1.txt").unlink()
    slot.log(1, rec("Generation", 1, "  Name: Zoe", when="[2026-11-01 08:00:00] "))
    assert slot.save(family(tools, (0, (1, 9, 9), 18, "Zoe"))) == 2
    assert slot.rows()["Generations begun"] == "1"


def test_the_same_family_keeps_counting_new_records(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    ann = family(tools, (0, (1, 3, 4), 30, "Ann"))
    assert slot.save(ann) == 1
    slot.log(1, rec("Death", 1, "  Name: Old", "  Age at death: 70", "  Cause of death: Old age"))
    assert slot.save(family(tools, (0, (1, 3, 4), 31, "Ann Smith"), (1, (0, 1, 1), 0, "Baby"))) == 1
    assert slot.rows()["Babies born"] == "1" and slot.rows()["Deaths"] == "1"
    dat = slot.dat.read_text(encoding="utf-8").splitlines()
    assert dat[0] == "VF FAMILY STATISTICS v1 game=2" and dat[2] == "start=0" and dat[3] == "seen=2" and dat[4] == "people=2"


# ---- the files
def test_an_unreadable_state_is_never_the_same_family_and_never_overwritten(tools, tmp_path):
    for bad in ("garbage\r\n", "VF FAMILY STATISTICS v2 game=1\r\nlog=-\r\nstart=0\r\npeople=0\r\n",
                "VF FAMILY STATISTICS v1 game=1\r\nlog=-\r\nstart=0\r\npeople=0\r\n",
                "VF FAMILY STATISTICS v1 game=2\r\nlog=-\r\nstart=0\r\npeople=1\r\nbroken\r\n"):
        root = tmp_path / f"case{len(list(tmp_path.iterdir()))}" / "Save 1"
        slot = Slot(tools, root)
        slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
        slot.dat.parent.mkdir(parents=True)
        slot.dat.write_text(bad, encoding="utf-8", newline="")
        assert slot.save(family(tools, (0, (1, 3, 4), 30, "Ann"))) == 2
        aside = [p for p in slot.dat.parent.iterdir() if ".unreadable-" in p.name]
        assert len(aside) == 1 and aside[0].read_bytes() == bad.encode("utf-8")
        assert slot.rows()["Babies born"] == "0"      # nothing of an unknown family is credited
        assert slot.dat.read_text(encoding="utf-8").startswith("VF FAMILY STATISTICS v1 game=2")


def test_next_generation_carries_the_family_on(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 3, 4), 60, "Ann"), (1, (0, 5, 6), 61, "Bob"))) == 1
    # the parents died, the heir came back from college: nobody at home is shared, but the log names the heir
    slot.log(1, rec("Death", 1, "  Name: Ann", "  Age at death: 70", "  Cause of death: Old age"),
             rec("New Generation", 1, "  Name: Cid", "  Age: 20", "  How: Heir (inherited the house)"))
    assert slot.save(family(tools, (4, (0, 7, 8), 20, "Cid"))) == 1
    r = slot.rows()
    assert r["Babies born"] == "1" and r["Deaths"] == "1" and r["Generations begun"] == "1"
    assert not [p for p in slot.dat.parent.iterdir() if "previous-family" in p.name]
    # Adopt New Person, too
    slot.log(1, rec("Generation", 2, "  Name: Dot", "  How: Adopt New Person"))
    assert slot.save(family(tools, (5, (1, 9, 9), 30, "Dot"))) == 1
    assert slot.rows()["Generations begun"] == "2"


def test_a_long_heir_name_is_matched_whole(tools, tmp_path):
    long = "A" * 198 + "é" + "B" * 60          # longer than the old 199-byte room, an accent across it
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Kid", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 3, 4), 60, "Ann"))) == 1
    slot.log(1, rec("New Generation", 1, f"  Name: {long}", "  How: Heir (inherited the house)"))
    assert slot.save(family(tools, (4, (0, 7, 8), 20, long))) == 1
    assert slot.rows()["Babies born"] == "1"
    assert slot.rows()["Oldest family member at home"] == f"{long} (20)"


def test_an_heir_named_before_the_last_save_is_no_proof(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("New Generation", 1, "  Name: Cid", "  How: Heir (inherited the house)"))
    assert slot.save(family(tools, (0, (0, 7, 8), 20, "Cid"))) == 1
    # a different family later, whose member happens to be called Cid: the old record proves nothing
    assert slot.save(family(tools, (3, (0, 1, 1), 18, "Cid"))) == 2
    # and a founder is never an heir
    slot.log(1, rec("Generation", 2, "  Name: Eve", "  How: Founder (adopted and started the family)"))
    assert slot.save(family(tools, (6, (1, 2, 2), 18, "Eve"))) == 2


def test_every_log_file_is_read(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    for k in range(1, 71):
        slot.log(k, rec("Birth", k, f"  Child: C{k}", "  Born as: Single birth"))
    slot.log(70, rec("Evict Family", 1, "  Family members: (none)"), rec("Birth", 71, "  Child: Last", "  Born as: Twin"))
    assert slot.save(family(tools, (0, (1, 3, 4), 30, "Ann"))) == 1
    assert slot.rows()["Babies born"] == "1" and slot.rows()["  Babies born as twins"] == "1"


GENERIC_READ, GENERIC_WRITE, OPEN_EXISTING = 0x80000000, 0x40000000, 3


def lock(path: Path):
    """Opens a file with no sharing at all, as another program holding it would."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE]
    h = k.CreateFileW(str(path), GENERIC_READ | GENERIC_WRITE, 0, None, OPEN_EXISTING, 0, None)
    assert h and h != wintypes.HANDLE(-1).value
    return lambda: k.CloseHandle(h)


def test_a_locked_state_writes_nothing(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    ann = family(tools, (0, (1, 3, 4), 30, "Ann"))
    assert slot.save(ann) == 1
    before = (slot.dat.read_bytes(), slot.stats.read_bytes())
    slot.log(1, rec("Birth", 2, "  Child: Dee", "  Born as: Single birth"))
    release = lock(slot.dat)
    try:
        assert slot.save(ann) == 3
    finally:
        release()
    assert (slot.dat.read_bytes(), slot.stats.read_bytes()) == before
    assert slot.save(ann) == 1 and slot.rows()["Babies born"] == "2"


def test_a_locked_statistics_file_is_never_replaced(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    ann = family(tools, (0, (1, 3, 4), 30, "Ann"))
    assert slot.save(ann) == 1
    before = slot.stats.read_bytes()
    slot.log(1, rec("Birth", 2, "  Child: Dee", "  Born as: Single birth"))
    release = lock(slot.stats)
    try:
        assert slot.save(ann) == 5
        assert not list(slot.root.rglob("*.tmp"))
    finally:
        release()
    assert slot.stats.read_bytes() == before
    assert slot.save(ann) == 1 and slot.rows()["Babies born"] == "2"


def test_a_new_family_whose_old_file_is_locked_changes_nothing(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Cid", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 3, 4), 30, "Ann"))) == 1
    before = (slot.dat.read_bytes(), slot.stats.read_bytes())
    zoe = family(tools, (0, (1, 9, 9), 18, "Zoe"))
    release = lock(slot.stats)
    try:
        assert slot.save(zoe) == 4
    finally:
        release()
    assert (slot.dat.read_bytes(), slot.stats.read_bytes()) == before
    assert sorted(p.name for p in slot.dat.parent.iterdir()) == ["Family Statistics.dat", "Family Statistics.txt"]
    assert slot.save(zoe) == 2                       # the next save finds the change again


def test_the_files_are_plain_text_in_the_slot_folder(tools, tmp_path):
    slot = Slot(tools, tmp_path / "Save 1")
    slot.log(1, rec("Birth", 1, "  Child: Zoë", "  Born as: Single birth"))
    assert slot.save(family(tools, (0, (1, 3, 4), 30, "Zoë"))) == 1
    text = slot.stats.read_bytes()
    assert text.startswith(b"Family Statistics\r\nFamily: Smith (Save 1)\r\n")
    assert "Oldest family member at home: Zoë (30)".encode("utf-8") in text
    assert slot.dat.read_bytes().splitlines()[5].endswith("\tZoë".encode("utf-8"))


# ===================================================================== the walk kept between saves
def _many(kind, first, n, *lines):
    return [rec(kind, first + i, *lines) for i in range(n)]


def _text(*records, header="Family: Smith (Save 1)"):
    return (header + "\r\n" + "".join(r.replace("\n", "\r\n") + "\r\n" for r in records)).encode("utf-8")


def _script(tools, path: Path, lines) -> list[str]:
    path.write_text("".join("\t".join(map(str, l)) + "\n" for l in lines), encoding="utf-8")
    r = subprocess.run([str(tools["harness"]), "script", str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.split()


def test_saves_in_one_process_write_what_a_fresh_walk_writes(tools, tmp_path):
    """The game saves many times in one session: the walk kept between saves (FsMark) must write, byte for byte, the
    files a walk of every file writes (here: each save in a process of its own). Steps: records appended to the newest
    file; an eviction and a new family; a new file (rollover); an older file rewritten by another program; the newest
    file deleted; an heir carrying the family on."""
    src = tmp_path / "src"
    src.mkdir()
    death = ("  Name: Gus", "  Age at death: 82", "  Cause of death: Old age")
    files = {
        "f1": _text(*_many("Birth", 1, 300, "  Child: Kid", "  Born as: Twin"),
                    *_many("Death", 1, 200, *death), rec("Marriage", 1, "  Family member: Ann", "    Sex: Female",
                                                         "  Married: Ida", "    Sex: Female")),
        "f2": _text(*_many("Random Event", 1, 400, "  Email Event: Subject: Tax Audit"),
                    *_many("Arrived", 1, 50, "  Name: Wren", "  How: Adopted (Adopt Outside Child)")),
        "f2b": _text(*_many("Random Event", 1, 10, "  Popup Event: The Little Visitor")),
        "f3": _text(*_many("Conception", 1, 20, "  Mother: Ann")),
        "more": "".join(r.replace("\n", "\r\n") + "\r\n" for r in _many("Left Home", 1, 5, "  Name: Cid",
                        "  What happened: Cid is going to college!")).encode("utf-8"),
        "evict": "".join(r.replace("\n", "\r\n") + "\r\n" for r in (
            rec("Evict Family", 1, "  Family members: Ann"),
            rec("Generation", 2, "  Name: Zoe", "  How: Founder (after the eviction)"),
            rec("Birth", 999, "  Child: Kim", "  Born as: Single birth"))).encode("utf-8"),
        "f4": _text(*_many("Divorce", 1, 7, "  Family member: Zoe")),
        "heir": "".join(r.replace("\n", "\r\n") + "\r\n" for r in (
            rec("New Generation", 1, "  Name: Kim", "  How: Heir (inherited the house)"),)).encode("utf-8"),
    }
    for name, data in files.items():
        (src / name).write_bytes(data)
    ann = people_file(tmp_path / "ann.txt", family(tools, (0, (1, 3, 4), 40, "Ann")))
    zoe = people_file(tmp_path / "zoe.txt", family(tools, (0, (1, 5, 6), 30, "Zoe")))
    kim = people_file(tmp_path / "kim.txt", family(tools, (4, (0, 7, 8), 20, "Kim")))

    def steps(root: Path, out: Path):
        log = root / "Logs" / "Family History"
        log.mkdir(parents=True)
        for k, name in ((1, "f1"), (2, "f2"), (3, "f3")):
            (log / f"Family History {k}.txt").write_bytes(files[name])
        L = lambda k: log / f"Family History {k}.txt"
        save = lambda people, n: ["save", root, people, 2, 1, 1, "Smith", "2026-12-11 10:00:00", out / f"s{n}"]
        return [save(ann, 1),
                ["append", src / "more", L(3)], save(ann, 2),
                ["append", src / "evict", L(3)], save(zoe, 3),
                ["put", src / "f4", L(4)], save(zoe, 4),
                ["append", src / "more", L(4)], save(zoe, 5),
                ["put", src / "f2b", L(2)], save(zoe, 6),
                ["delete", L(4)], save(zoe, 7),
                ["append", src / "heir", L(3)], save(kim, 8)]

    warm, cold = tmp_path / "warm", tmp_path / "cold"
    (warm / "out").mkdir(parents=True)
    (cold / "out").mkdir(parents=True)
    got_warm = _script(tools, tmp_path / "warm.txt", steps(warm / "Save 1", warm / "out"))
    got_cold = []
    for i, line in enumerate(steps(cold / "Save 1", cold / "out")):
        got_cold += _script(tools, tmp_path / f"cold{i}.txt", [line])
    assert got_warm == got_cold == ["1", "1", "2", "1", "1", "1", "1", "1"]
    for n in range(1, 9):
        for ext in (".dat", ".txt"):
            assert (warm / "out" / f"s{n}{ext}").read_bytes() == (cold / "out" / f"s{n}{ext}").read_bytes(), (n, ext)
    text = (warm / "out" / "s5.txt").read_text(encoding="utf-8")
    assert "Divorces: 7" in text and "Babies born: 1" in text


@pytest.mark.parametrize("deep", [False, True], ids=["short_folder", "deep_folder"])
def test_a_kept_walk_is_used_while_the_older_files_are_unchanged(tools, tmp_path, deep):
    """Proof that the second save does not read the older files again: file 1 is overwritten with other records of the
    same length while its size and last-write time are kept, so only a walk that reads it again would see them. In a folder past MAX_PATH
    too: a stamp that could not be read there would read every file again."""
    slot = Slot(tools, tmp_path / "Save 1", deep)
    root, log = slot.root, slot.files / "Logs" / "Family History"
    deaths = _text(*_many("Death", 1, 9, "  Name: Gus", "  Age at death: 82", "  Cause of death: Old age"))
    births = _text(*_many("Birth", 1, 9, "  Child: Ann", "  Born as: Twin"))
    births += b" " * (len(deaths) - len(births))        # the same length: blanks at the end of the last record
    assert len(deaths) == len(births)
    (log / "Family History 1.txt").write_bytes(deaths)
    (log / "Family History 2.txt").write_bytes(_text(rec("Divorce", 1, "  Family member: Ann")))
    (tmp_path / "births").write_bytes(births)
    ann = people_file(tmp_path / "ann.txt", family(tools, (0, (1, 3, 4), 40, "Ann")))
    out = tmp_path / "out"
    out.mkdir()
    save = lambda n: ["save", root, ann, 2, 1, 1, "Smith", "2026-12-11 10:00:00", out / f"s{n}"]
    assert _script(tools, tmp_path / "s.txt", [save(1), ["forge", tmp_path / "births", log / "Family History 1.txt"],
                                                save(2)]) == ["1", "1"]
    kept = slot.stats.read_text(encoding="utf-8")
    assert "Deaths: 9" in kept and "Babies born: 0" in kept
    assert _script(tools, tmp_path / "t.txt", [save(3)]) == ["1"]      # a new process reads every file
    fresh = slot.stats.read_text(encoding="utf-8")
    assert "Deaths: 0" in fresh and "Babies born: 9" in fresh
