"""Popup lag (the owner: "i find noticeable lag with popups and changing screens"): the text and layering code made
cheaper per frame, never different. Each harness (tests/native_harness/b200_text_lag_bench.cpp and
b200_layers_lag_bench.cpp) is compiled twice in one translation unit with the DLL's own source: as it was before the
fix (BEFORE, read from git) and as it is now. Both run the same inputs natively; every result's checksum must be the
same in both, and the time per call of each is printed (run with -s to see the numbers):

* wrap_*: a popup's text wrapped line by line three times a frame (WrapOnScreen's two passes and the game's own
  GetNextJustifiedLine), frame after frame: the line breaks of a text seen before are looked up, not computed again;
* icu_boundaries: ICU's line breaks of texts that are all different: one kept iterator given each text
  (ubrk_setText) in place of a new iterator per text;
* translation_chosen: whether a translation is chosen, asked at every stock English draw while vf2tr_b200.dll is not
  loaded: looked for again only after a DLL has loaded, not at every call;
* layers_*: Furniture Layering's FindStep for every piece in view, every frame: an index, not a search of the list.

Needs VF2_VCVARS32 and git. Release-only (scripts/release_only.py: several minutes): pytest --release or
VF2_RELEASE=1.
"""
from __future__ import annotations

import io
import os
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests" / "native_harness"
NATIVE = ROOT / "runtime" / "native"
VCVARS = os.environ.get("VF2_VCVARS32")
BEFORE = "ead47e56"          # perf/popup-lag before the text and layering changes


def _run(out: Path, name: str) -> dict[str, tuple[float, float, str]]:
    r = subprocess.run([str(out / f"{name}.exe")], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    rows = {}
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) == 4:
            rows[parts[0]] = (float(parts[1]), float(parts[2]), parts[3])
    return rows


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    out = tmp_path_factory.mktemp("popup_lag")
    r = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", BEFORE, "runtime/native/b200unicode",
                        "runtime/native/b200layers"], capture_output=True)
    if r.returncode:
        pytest.skip(f"git cannot archive {BEFORE}: {r.stderr.decode(errors='replace')}")
    before = out / "before"
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
        tar.extractall(before, filter="data")
    units = {
        "text_before": ("B200UNICODE_TEST", before / "runtime/native/b200unicode/b200unicode.cpp",
                        "b200_text_lag_bench.cpp"),
        "text_now": ("B200UNICODE_TEST", NATIVE / "b200unicode" / "b200unicode.cpp", "b200_text_lag_bench.cpp"),
        "layers_before": ("B200LAYERS_TEST", before / "runtime/native/b200layers/b200layers.cpp",
                          "b200_layers_lag_bench.cpp"),
        "layers_now": ("B200LAYERS_TEST", NATIVE / "b200layers" / "b200layers.cpp", "b200_layers_lag_bench.cpp"),
    }
    lines = ["@echo off", f'call "{VCVARS}" >nul || exit /b 1', f'cd /d "{out}"']
    for name, (define, source, harness) in units.items():
        (out / f"{name}_main.cpp").write_text(f'#define {define} 1\n#include "{source}"\n#include "{HARNESS / harness}"\n')
        lines.append(f'cl /nologo /O2 /MT /EHsc /W4 /GS {name}_main.cpp /Fo"{out}\\{name}.obj" /Fe"{out}\\{name}.exe" '
                     f'/link kernel32.lib user32.lib gdi32.lib || exit /b 1')
    bat = out / "build.bat"          # a batch file: cmd.exe /c with quoted arguments mangles the quotes
    bat.write_text("\n".join(lines) + "\n")
    r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return {name: _run(out, name) for name in units}


def _report(before, now):
    print()
    for name in before:
        b, n = before[name], now[name]
        print(f"{name:34s} before {b[1]:10.4f} us/call ({b[0]:10.2f} us/frame)   now {n[1]:10.4f} us/call "
              f"({n[0]:10.2f} us/frame)   x{b[1] / n[1] if n[1] else float('inf'):.1f}")


def test_the_text_code_gives_the_same_results_before_and_now(results):
    before, now = results["text_before"], results["text_now"]
    assert set(before) == set(now) and {"wrap_cjk", "wrap_thai", "translation_chosen"} <= set(before)
    for name in before:
        assert before[name][2] == now[name][2], name
    _report(before, now)


def test_the_layering_code_gives_the_same_steps_before_and_now(results):
    before, now = results["layers_before"], results["layers_now"]
    assert set(before) == set(now) and len(before) == 3
    for name in before:
        assert before[name][2] == now[name][2], name
    _report(before, now)
