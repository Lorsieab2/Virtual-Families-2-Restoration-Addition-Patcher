"""Skin Tones (runtime/native/b200skin) made faster, never different: the same pixels as before, byte for byte.

The pre-warm (a worker thread makes the family's toned rows after a load, and reads every sheet's mask at start-up), the
per-thread recolour tables and the faster FNV of a sheet change WHEN and WHERE a row is made, never what it is:

* every person of every row of every sheet of people in every tone, made by today's b200skin.cpp, is byte for byte
  what the b200skin.cpp before these changes (BEFORE, read from git) makes (both through B200Skin_TonePicture, the
  export Change Appearance's preview uses, on the vanilla sheets and the shipped masks);
* rows made by the worker on its own tables and taken by the game's RowFor are byte for byte the rows MakeRow makes on
  the calling thread, also while the game's thread is making rows of its own at the same time; and a new load lets
  everything queued go.

Both run natively (tests/native_harness/b200_skin_rows_harness.cpp, compiled in one translation unit with the DLL's
source). Needs VF2_VCVARS32, VF2_VANILLA_GAME_DIR (the vanilla game, only read) and git.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "native_harness" / "b200_skin_rows_harness.cpp"
NATIVE = ROOT / "runtime" / "native"
SOURCE = NATIVE / "b200skin"
MASKS = ROOT / "patcher_assets" / "skin_masks"
VCVARS = os.environ.get("VF2_VCVARS32")
VANILLA = os.environ.get("VF2_VANILLA_GAME_DIR")
BEFORE = "49d75f2b"          # main before the pre-warm (PR #670's merge)
FILES = ("b200skin/b200skin.cpp", "b200skin/b200skin_sites.h", "b200skin/b200skin_spawn.h", "b200skin/skin_masks.h",
         "b200skin/skin_tables.h", "b200lastnames/b200lastnames_staff.h")


@pytest.fixture(scope="module")
def harnesses(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    if not VANILLA or not (Path(VANILLA) / "Images" / "male_bodies00.png").is_file():
        pytest.skip("VF2_VANILLA_GAME_DIR is not set to the vanilla game (its Images are read)")
    out = tmp_path_factory.mktemp("b200_skin_rows")
    before = out / "before"
    for name in FILES:
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE}:runtime/native/{name}"], capture_output=True)
        if r.returncode:
            pytest.skip(f"git cannot show {BEFORE}: {r.stderr.decode(errors='replace')}")
        (before / name).parent.mkdir(parents=True, exist_ok=True)
        (before / name).write_bytes(r.stdout)
    shutil.copytree(MASKS, out / "patcher" / "Skin Masks")
    (out / "before_main.cpp").write_text(f'#include "{before / "b200skin" / "b200skin.cpp"}"\n#include "{HARNESS}"\n')
    (out / "now_main.cpp").write_text(f'#define SKIN_WARM 1\n#include "{SOURCE / "b200skin.cpp"}"\n#include "{HARNESS}"\n')
    bat = out / "build.bat"          # a batch file: cmd.exe /c with quoted arguments mangles the quotes
    lines = ["@echo off", f'call "{VCVARS}" >nul || exit /b 1', f'cd /d "{out}"']
    for name in ("before", "now"):
        lines.append(f'cl /nologo /O2 /MT /EHsc /W4 /WX /GS {name}_main.cpp /Fo"{out}\\{name}.obj" '
                     f'/Fe"{out}\\{name}.exe" /link kernel32.lib || exit /b 1')
    bat.write_text("\n".join(lines) + "\n")
    r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and (out / "now.exe").is_file(), r.stdout + r.stderr
    return out, [VANILLA, str(out / "patcher")]


def _start(exe: Path, args: list[str]) -> subprocess.Popen:
    return subprocess.Popen([str(exe), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_every_row_in_every_tone_is_the_same_as_before(harnesses):
    out, folders = harnesses
    runs = [_start(out / f"{name}.exe", folders + ["tone"]) for name in ("before", "now")]
    (was, err0), (now, err1) = (p.communicate(timeout=1800) for p in runs)
    assert [p.returncode for p in runs] == [0, 0], err0 + err1
    was, now = was.splitlines(), now.splitlines()
    count = int(re.search(r"#define SKIN_TONE_COUNT (\d+)", (SOURCE / "skin_tables.h").read_text()).group(1))
    sheets = int(re.search(r"SKIN_SHEET_COUNT = (\d+)", (SOURCE / "skin_masks.h").read_text()).group(1))
    assert not [line for line in was if not line.startswith("row ")], "a sheet was not read"
    assert {int(line.split()[1]) for line in was} == set(range(sheets))
    assert len(was) >= 13 * 50 * count and all(line.split()[5] == "1" for line in was), "a row was not toned before"
    different = [(a, b) for a, b in zip(was, now) if a != b]
    assert len(now) == len(was) and not different, different[:5]


def test_rows_the_worker_made_are_the_rows_the_game_thread_makes(harnesses):
    out, folders = harnesses
    p = _start(out / "now.exe", folders + ["warm", "all", "3"])
    text, err = p.communicate(timeout=1800)
    assert p.returncode == 0, err
    lines = text.splitlines()
    assert "noworker" not in lines and not [line for line in lines if line.startswith(("nosheet", "nomask"))]
    done = [line.split() for line in lines if line.startswith("warmdone ")]
    assert done, text[-2000:]
    rows, different, taken = (int(v) for v in done[0][1:])
    assert rows > 2000 and different == 0, [line for line in lines if line.startswith("warm ") and line.split()[4] != "1"][:5]
    assert taken > rows // 2            # most were the worker's (the rest the game's thread made while it worked)
    assert "dropped 0" in lines         # a new load: nothing left queued or held
