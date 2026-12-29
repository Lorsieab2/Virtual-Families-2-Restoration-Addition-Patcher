"""The Family History DLL's own source on real files, with no game and no emulator (needs only VF2_VCVARS32): what it
reads back from its log and its Daily Changes file, and what it writes for it. The harness
(tests/native_harness/b200_history_harness.cpp) includes b200history.cpp and calls what the hooks call; the hooks
themselves run in tests/b200_history_scenarios.py, which needs the B200 core executable."""
from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_game_text as T  # noqa: E402
import vf2_names as N  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
HARNESS = ROOT / "tests" / "native_harness" / "b200_history_harness.cpp"
MALE, FEMALE = "0", "1"
MIB = 1 << 20


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("hist")
    exe = out / "history.exe"
    bat = out / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX /wd4505 /GS /I "{ROOT / "runtime/native/b200unicode"}" "{HARNESS}" '
                   f'/Fo"{out}\\\\" /Fe"{exe}" /link kernel32.lib || exit /b 1\r\n', encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return exe


class World:
    def __init__(self, exe: Path, folder: Path):
        self.exe, self.folder = exe, folder / "s"
        self.folder.mkdir()
        self.slot = self.folder / "Virtual Families 2 Patcher" / "Save 1"
        self.daily = self.slot / "Daily Changes" / "Daily Changes.dat"

    def log(self, k: int = 1) -> Path:
        return self.slot / "Logs" / "Family History" / f"Family History {k}.txt"

    def run(self, *steps) -> list[str]:
        r = subprocess.run([str(self.exe), str(self.folder) + "\\", *[str(s) for s in steps]],
                           capture_output=True, timeout=120)
        assert r.returncode == 0, (r.returncode, r.stdout)
        return r.stdout.decode("utf-8").splitlines()

    def write_log(self, text: str, k: int = 1):
        self.log(k).parent.mkdir(parents=True, exist_ok=True)
        self.log(k).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))

    def records(self, k: int = 1) -> list[tuple[str, list[str]]]:
        """(kind with its number, lines) of each record, in order."""
        text = self.log(k).read_bytes().decode("utf-8").replace("\r\n", "\n")
        out = []
        for part in re.split(r"(?m)^(?=\[)", text)[1:]:
            lines = part.rstrip("\n").split("\n")
            out.append((lines[0].split("] ", 1)[1], lines[1:]))
        return out

    def names(self, *wholes: str) -> list[str]:
        """The slot's Names file with a short form for each whole name: the short forms."""
        entries, taken = [], {}
        for whole in wholes:
            short = N.short_form(whole, N.MEMBER_ROOM, taken)
            taken[short] = whole
            entries.append(N.Entry(short, N.MEMBER_ROOM, whole))
        path = self.folder / "Virtual Families 2 Patcher Data" / "Names" / "Virtual Families 21.ldw.txt"
        path.parent.mkdir(parents=True)
        path.write_bytes(N.render(entries))
        return [e.short for e in entries]


@pytest.fixture
def w(harness, tmp_path):
    return World(harness, tmp_path)


ANA = ("person", 0, "Ana", FEMALE, 25)
BEN = ("person", 1, "Ben", MALE, 26)
CAL = ("person", 2, "Cal", MALE, 30)


def death(name: str, role: str = "Parent (married in)") -> tuple:
    return ("record", "Death", f"  Name: {name}|  Age at death: 40|  Family role: {role}|  Generation: 1|")


def earlier(w: World) -> list[str]:
    kind, lines = w.records()[-1]
    assert kind.startswith("Marriage ")
    return [line.strip() for line in lines if line.startswith(("  Remarried", "  Earlier"))]


# ---------------------------------------------------------------- the earlier spouse, through renames (VF2-71, VF2-73)
def test_a_renamed_family_member_who_marries_again_has_an_earlier_spouse(w):
    w.run(*ANA, *BEN, *CAL, "marry", 0, 1, "rename", 0, "Anna", *death("Ben"), "marry", 0, 2)
    assert earlier(w) == ["Remarried: yes", "Earlier spouse: Ben (died)"]


def test_a_renamed_spouse_is_named_as_when_they_left(w):
    w.run(*ANA, *BEN, *CAL, "marry", 0, 1, "rename", 1, "Benny", *death("Benny"), "marry", 0, 2)
    assert earlier(w) == ["Remarried: yes", "Earlier spouse: Benny (died)"]


def test_a_renamed_spouse_who_was_divorced(w):
    w.run(*ANA, *BEN, *CAL, "marry", 0, 1, "rename", 1, "Benny", "rename", 0, "Anna", "divorce", 1, "marry", 0, 2)
    assert earlier(w) == ["Remarried: yes", "Earlier spouse: Benny (divorced)"]


def test_a_namesake_childs_rename_is_not_the_spouses(w):
    w.run(*ANA, *BEN, *CAL, "person", 3, "Ben", MALE, 4, "marry", 0, 1, "rename", 3, "Bo", *death("Ben"), "marry", 0, 2)
    assert earlier(w) == ["Remarried: yes", "Earlier spouse: Ben (died)"]
    w.run(*ANA, "person", 3, "Ana", FEMALE, 4, "person", 1, "Dov", MALE, 31, "rename", 3, "Bea", "marry", 0, 1)
    assert earlier(w) == ["Remarried: yes", "Earlier spouse: Cal"]


def test_an_earlier_generation_is_no_earlier_spouse(w):
    w.run(*ANA, *BEN, *CAL, "marry", 0, 1, "record", "New Generation", "  Generation: 1|", "marry", 0, 2)
    assert earlier(w) == []


def test_a_short_form_in_an_old_log_is_the_whole_name(w):
    ana, ben = w.names("Anastasia Wilhelmina Montgomery", "Benjamin Bartholomew Montgomery")
    assert ana.endswith("...") and ben.endswith("...")
    w.write_log(f"Family: Fam (Save 1)\n[2025-01-01 10:00:00] Marriage 1\n  Family member: {ana}\n    Age: 25\n"
                f"    Sex: Female\n  Married: {ben}\n    Age: 26\n    Sex: Male\n  Generation: 1\n\n"
                f"[2025-01-02 10:00:00] Death 1\n  Name: {ben}\n  Family role: Parent (married in)\n"
                "  Generation: 1\n\n")
    w.run("person", 0, ana, FEMALE, 27, *CAL, "marry", 0, 2)
    assert earlier(w) == ["Remarried: yes", "Earlier spouse: Benjamin Bartholomew Montgomery (died)"]


# ---------------------------------------------------------------- a log past 1 MiB, a record past 64 KiB (VF2-74, 75)
def long_log(records: int) -> str:
    """Over 1 MiB before its last records: a marriage and a death of Ana's husband."""
    filler = "".join(f"[2025-01-01 10:00:00] Renamed {i}\n  Old name: {'x' * 1200}\n  New name: {'y' * 1200}\n"
                     f"  Generation: 1\n\n" for i in range(1, records - 1))
    return ("Family: Fam (Save 1)\n" + filler
            + "[2025-01-02 10:00:00] Marriage 7\n  Family member: Ana\n    Age: 25\n    Sex: Female\n  Married: Ben\n"
              "    Age: 26\n    Sex: Male\n  Generation: 1\n\n"
              "[2025-01-02 11:00:00] Death 3\n  Name: Ben\n  Family role: Parent (married in)\n  Generation: 1\n\n")


def test_a_log_past_1_mib_is_read_whole(w):
    w.write_log(long_log(600))
    assert w.log().stat().st_size > MIB
    w.run(*ANA, *CAL, "marry", 0, 2, "record", "Renamed", "  Generation: 1|")
    kinds = [kind for kind, _ in w.records()[-2:]]
    assert kinds == ["Marriage 8", "Renamed 599"], "numbered after the records past 1 MiB"
    lines = w.records()[-2][1]
    assert "  Earlier spouse: Ben (died)" in lines


def test_a_log_past_1_mib_still_ends_at_2000_records(w):
    w.write_log(long_log(2000))
    size = w.log().stat().st_size
    assert size > 4 * MIB
    w.run("record", "Arrived", "  Generation: 1|")
    assert w.log().stat().st_size == size
    assert [kind for kind, _ in w.records(2)] == ["Arrived 1"]


def test_an_eviction_names_a_full_house_of_the_longest_names(w):
    wholes = [f"{k:02d}" + "\u20ac" * 1198 for k in range(30)]        # one stored byte each, three in the log
    assert all(len(T.encode(name)) == T.NAME_BOX_BYTES for name in wholes)
    shorts = w.names(*wholes)
    steps = [x for s, short in enumerate(shorts) for x in ("person", s, short, MALE, 20)]
    w.run(*steps, "evict")
    kind, lines = w.records()[-1]
    assert kind == "Evict Family 1"
    assert lines == ["  Family members: " + ", ".join(wholes), "  Generation: 1"]


def test_a_look_change_waiting_for_a_save_is_written_before_the_eviction(w):
    w.run(*ANA, "record", "Appearance changed", "  Name: Ana|", "evict")
    assert [kind for kind, _ in w.records()] == ["Appearance changed 1", "Evict Family 1"]


# ---------------------------------------------------------------- the name for the other DLLs (VF2-77)
def test_no_name_is_given_with_the_log_off(w):
    assert w.run("logname", "Ana") == ["logname 3 Ana"]
    assert w.run("off", "logname", "Ana") == ["logname 0 "]


# ---------------------------------------------------------------- Daily changes (VF2-78)
def health_lines(w: World) -> list[str]:
    kind, lines = w.records()[-1]
    assert kind.startswith("Daily changes ")
    return [line.strip() for line in lines if line.startswith("  Health")]


def test_two_features_in_one_day_leave_only_real_health(w):
    w.run(*ANA, "save", 1, "health", 0, 90, "set", 0, 50, "health", 0, 40, "set", 0, 100, "save", 2)
    assert health_lines(w) == ["Health: 100 -> 90", "Health: 50 -> 40"]


def test_the_days_parts_are_kept_by_a_save_and_a_load(w):
    w.run(*ANA, "save", 1, "health", 0, 90, "set", 0, 50, "health", 0, 40, "set", 0, 100, "health", 0, 99, "save", 1)
    w.run(*ANA, "health", 0, 99, "load", "save", 2)
    assert health_lines(w) == ["Health: 100 -> 90", "Health: 50 -> 40", "Health: 100 -> 99"]


def test_features_alone_make_no_record(w):
    w.run(*ANA, "save", 1, "set", 0, 50, "set", 0, 100, "save", 2)
    assert not w.log().exists()


def test_a_version_1_daily_file_goes_on(w):
    head, entry, count = map(int, w.run("sizes")[0].split()[1:])
    w.run(*ANA, *BEN, "save", 1, "health", 0, 90, "health", 1, 80, "save", 1)
    new = w.daily.read_bytes()
    assert len(new) == head + entry * count and struct.unpack_from("<I", new, 4) == (2,)
    old = entry - 4 - 7 * 8                                            # without the part count and the seven parts
    w.daily.write_bytes(new[:4] + struct.pack("<I", 1) + new[8:head]
                        + b"".join(new[head + k * entry:][:old] for k in range(count)))
    assert w.run(*ANA, *BEN, "health", 0, 90, "health", 1, 80, "load", "known", 1, "save", 2) == ["known 1 health 100"]
    assert [lines[0] for _, lines in w.records()] == ["  Name: Ana", "  Name: Ben"]
    assert health_lines(w) == ["Health: 100 -> 80"]
    assert w.daily.read_bytes()[4:8] == struct.pack("<I", 2) and w.daily.stat().st_size == len(new)


# ---------------------------------------------------------------- a new family's wipe
UNREAD = "  Not removed: everything (the slot's Family History could not be read whole)"


def old_family(w: World) -> Path:
    """An earlier family started over in this slot, and a file of theirs the wipe would take."""
    w.run(*ANA, "startover")
    stays = w.slot / "Statistics" / "Family Statistics.txt"
    stays.parent.mkdir(parents=True, exist_ok=True)
    stays.write_bytes(b"theirs")
    return stays


def test_a_new_family_opens_its_log_with_the_start_over(w):
    stays = old_family(w)
    w.run(*ANA, "found", 0)
    assert [k for k, _ in w.records()] == ["Start Over 1", "Generation 1"] and not stays.exists()
    assert not any(line.startswith("  Not removed") for line in w.records()[1][1])


def test_a_history_that_cannot_be_read_is_never_wiped(w):
    stays = old_family(w)
    before = w.log().read_bytes()
    w.run(*ANA, "lock", w.log(), "found", 0)
    assert stays.read_bytes() == b"theirs" and w.log().read_bytes().startswith(before)
    assert [k for k, _ in w.records()] == ["Start Over 1", "Generation 1"]
    assert UNREAD in w.records()[1][1] and "  Removed: 0 files" in "\n".join(w.records()[1][1])


def test_a_history_too_long_to_read_whole_is_never_wiped(w):
    stays = old_family(w)
    with open(w.log(), "r+b") as f:
        f.truncate(257 * MIB)                                    # past what is read at once
    w.run(*ANA, "found", 0)
    assert stays.read_bytes() == b"theirs" and w.log().stat().st_size > 257 * MIB
    with open(w.log(), "rb") as f:
        f.seek(257 * MIB)
        assert UNREAD in f.read().decode("utf-8").replace("\r\n", "\n").split("\n")
    w.log().unlink()


def test_a_slot_folder_that_cannot_be_asked_about_is_never_wiped(w):
    """Whether it is a link cannot be known: refused as a link is, and the Start Over already in the log is not written
    a second time."""
    stays = old_family(w)
    w.run(*ANA, "denied", "Save 1", "found", 0)
    assert stays.read_bytes() == b"theirs"
    assert [k for k, _ in w.records()] == ["Start Over 1", "Generation 1"]
