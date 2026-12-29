"""A companion DLL installs its hooks all or nothing. A write whose page protection could not be put back says it
failed with its bytes already in place, so the DLL must put that write back too, not only the ones before it. Each DLL's
own Apply() runs here on a few bytes in memory (needs only VF2_VCVARS32)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "runtime" / "native"
VCVARS = os.environ.get("VF2_VCVARS32")

PROBE = r"""
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
static int gCall, gFail;
static BOOL TestProtect(void *, SIZE_T, DWORD protect, DWORD *old) {
    *old = PAGE_EXECUTE_READ;
    return ++gCall != gFail || protect == PAGE_EXECUTE_READWRITE;
}
#define VirtualProtect TestProtect
#include "@SOURCE@"
#include <stdio.h>
int main() {
    static unsigned char code[3][5];
    static Plan plan;
    for (gFail = 0; gFail <= 7; ++gFail) {             // 1 the trampolines, then two calls for each write
        gCall = 0;
        plan.count = 3;
        for (unsigned i = 0; i < 3; ++i) {
            plan.writes[i].va = (unsigned)code[i];
            @LEN@
            for (unsigned k = 0; k < 5; ++k) { code[i][k] = 1; plan.writes[i].bytes[k] = 2; }
        }
        bool applied = Apply(plan);
        printf("%d:", applied ? 1 : 0);
        for (unsigned i = 0; i < 3; ++i) printf(" %d", code[i][0]);
        printf("\n");
    }
    return 0;
}
"""


# every DLL whose Apply() leaves the failed write to its rollback loop; False: its writes are always 5 bytes
DLLS = {"b200kids": False, "b200details": False, "b200lastnames": False,
        "b200history": True, "b200outfits": True, "b200skin": True, "b200slots": True}


@pytest.mark.parametrize("dll", DLLS)
def test_a_write_that_failed_after_its_bytes_went_in_is_put_back(dll, tmp_path):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    source = (NATIVE / dll / f"{dll}.cpp").as_posix()
    text = PROBE.replace("@SOURCE@", source)
    text = text.replace("@LEN@", "plan.writes[i].len = 5;" if DLLS[dll] else "")
    (tmp_path / "probe.cpp").write_text(text, encoding="utf-8")
    (tmp_path / "build.bat").write_text(
        f'@echo off\r\ncall "{VCVARS}" >nul || exit /b 1\r\ncl /nologo /O2 /MT /EHsc /W4 /WX /wd4505 /GS '
        f'/D{dll.upper()}_TEST /I "{NATIVE / "b200unicode"}" probe.cpp /link kernel32.lib user32.lib || exit /b 1\r\n',
        encoding="ascii")
    built = subprocess.run(["cmd.exe", "/d", "/c", str(tmp_path / "build.bat")], cwd=tmp_path, capture_output=True,
                           text=True)
    assert built.returncode == 0, built.stdout + built.stderr
    out = subprocess.run([str(tmp_path / "probe.exe")], capture_output=True, text=True, timeout=60)
    lines = out.stdout.splitlines()
    assert out.returncode == 0 and len(lines) == 8
    assert lines[0] == "1: 2 2 2"
    failed = [line for line in lines if line.startswith("0")]
    assert len(failed) == 3 and set(failed) == {"0: 1 1 1"}, lines
