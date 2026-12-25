"""More Events' {name}, {family} and {spouse} with Last Names on, for a name too long for the save (Codex on #768).

The save holds such a name as its short form, its first words and "..." (src/vf2_names.py short_form; b200names.inc),
which the Unicode DLL draws as the whole name (b200names.inc Expand needs the "..."). With Last Names on, {name} and
{spouse} are the part before the last name and {family} the last name: a short form's last word is not its last name
(the last name is hidden in the part the "..." stands for), so cutting at its last space lost given names and the
"..." with them ('Mary Elizabeth...' became 'Mary'). The whole name the Names file keeps (the Family History DLL's
B200History_LogName) is split instead; without it the short form stays whole.

The DLL's own source, built into a harness with a stand-in host and a stand-in Last Names DLL (VF2_VCVARS32)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vf2_names  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
DLL_SOURCE = ROOT / "runtime" / "native" / "b200customevents" / "b200customevents.cpp"
DLL = DLL_SOURCE.read_text(encoding="utf-8").replace("\r\n", "\n")

WHOLE = "Mary Elizabeth Alexandra Smith"
SHORT = "Mary Elizabeth..."


def test_the_short_form_is_the_names_files():
    room = getattr(vf2_names, "MEMBER_ROOM", None)
    if room is None:
        pytest.skip("src/vf2_names.py has no MEMBER_ROOM")
    assert vf2_names.short_form(WHOLE, room, {}) == SHORT


def test_a_short_form_is_never_cut_at_its_last_space():
    split = DLL[DLL.index("static bool MeSplitLastName(int slot, wchar_t *name, wchar_t *family, int cap) {"):]
    split = split[:split.index("\n}\n")]
    assert 'L"..."' in split and 'MeHistory("B200History_LogName")' in split
    names = DLL[DLL.index("static void MeNames("):]
    names = names[:names.index("\n}\n")]
    spouse = DLL[DLL.index("static void MeSpouseName("):]
    spouse = spouse[:spouse.index("\n}\n")]
    for body in (names, spouse):
        assert "MeSplitLastName(" in body and "wcsrchr(" not in body


HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    static char b[1 << 14]; int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
// slot 3 Ann Smith and slot 5, her husband, whose name is too long for the save: its short form is kept
static int gSlots[2] = { 3, 5 };
static const char *gNames[2] = { "Ann Smith", "@SHORT@" };
static int Index(int slot) { for (int i = 0; i < 2; ++i) if (gSlots[i] == slot) return i; return -1; }
static const char *__cdecl TestName(int slot) { return Index(slot) >= 0 ? gNames[Index(slot)] : 0; }
static int __cdecl TestPeople(int *slots, int) { slots[0] = 3; slots[1] = 5; return 2; }
static void __cdecl TestEffect(int, int, int) {}
static int __cdecl TestQuery(int what, int slot) {
    int i = Index(slot);
    if (what == ME_Q_AGE) return i >= 0 ? 30 * 20 : -1;
    if (what == ME_Q_GENDER) return i == 0 ? 1 : i == 1 ? 0 : -1;
    if (what == ME_Q_SPOUSE) return i == 0 ? 5 : i == 1 ? 3 : -1;
    if (what == ME_Q_MARRIED) return i >= 0;
    return 0;
}
static const char *__cdecl TestFamily() { return "Lorna"; }
static bool gWholeKnown = true;
static int __cdecl TestLogName(const char *stored, char *out, int cap) {   // the Names file (the Family History DLL)
    const char *w = gWholeKnown && strcmp(stored, "@SHORT@") == 0 ? "@WHOLE@" : stored;
    int n = (int)strlen(w);
    if (n >= cap) return 0;
    memcpy(out, w, (size_t)n + 1);
    return n;
}
static FARPROC TestHistory(const char *name) {
    return strcmp(name, "B200History_LogName") == 0 ? (FARPROC)&TestLogName : 0;
}
static void Fill(const wchar_t *text, int person) {
    wchar_t *f = MeFill(text, person);
    printf("F|"); Put(f ? f : L"(none)"); printf("\n");
    free(f);
}
int wmain(int argc, wchar_t **argv) {
    gModule = GetModuleHandleW(0);
    _setmode(_fileno(stdout), _O_BINARY);
    static VF2CustomEventsHost host = { 2, 0, 0, TestPeople, TestName, TestEffect, TestQuery, TestFamily };
    gHost = &host;
    gMoreOn = true;
    gMeFact = TestQuery;
    gMeHistory = TestHistory;
    if (argc > 1 && !LoadLibraryW(argv[1])) return 3;       // the stand-in Last Names DLL: Last Names on
    Fill(L"{spouse}|{name}|{family}", 3);                   // Ann's husband
    Fill(L"{spouse}|{name}|{family}", 5);                   // the husband himself
    gWholeKnown = false;                                    // no whole name to be had: the short form stays whole
    Fill(L"{spouse}|{name}|{family}", 3);
    Fill(L"{spouse}|{name}|{family}", 5);
    return 0;
}
'''

LAST_NAMES = r'''
extern "C" __declspec(dllexport) unsigned B200LastNames_Status[8] = { 0, 0, 0, 0, 1, 0, 0, 0 };   // installed
'''


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("short_forms")
    src = tmp / "harness.cpp"
    src.write_text(HARNESS.replace("@SOURCE@", DLL_SOURCE.as_posix()).replace("@SHORT@", SHORT)
                   .replace("@WHOLE@", WHOLE), encoding="utf-8")
    (tmp / "lastnames.cpp").write_text(LAST_NAMES, encoding="utf-8")
    exe, dll = tmp / "harness.exe", tmp / "vf2lastnames_b200.dll"
    bat = tmp / "build.bat"
    bat.write_text("@echo off\r\n"
                   f'call "{VCVARS}" >nul || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" /Fo"{tmp}\\\\" '
                   f'/Fe"{exe}" /link kernel32.lib user32.lib || exit /b 1\r\n'
                   f'cl /nologo /O2 /MT /LD "{tmp / "lastnames.cpp"}" /Fo"{tmp}\\\\" /Fe"{dll}" || exit /b 1\r\n',
                   encoding="ascii")
    build = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True)
    assert build.returncode == 0, build.stdout + build.stderr
    return exe, dll


def _run(harness, *args: str) -> list[str]:
    out = subprocess.run([str(harness[0]), *args], capture_output=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return out.stdout.decode("utf-8").splitlines()


def test_last_names_split_the_whole_name_not_the_short_form(harness):
    out = _run(harness, str(harness[1]))
    assert out[0] == "F|Mary Elizabeth Alexandra|Ann|Smith"        # {spouse}: every given name, never "Mary"
    assert out[1] == "F|Ann|Mary Elizabeth Alexandra|Smith"        # {name} and {family} of the long name
    assert out[2] == f"F|{SHORT}|Ann|Smith"                        # no whole name: the short form whole, "..." kept
    assert out[3] == f"F|Ann|{SHORT}|Lorna"                        # (its last name unknown: the family's name)


def test_without_last_names_the_short_form_is_kept_whole(harness):
    out = _run(harness)
    assert out[0] == f"F|{SHORT}|Ann Smith|Lorna"
    assert out[1] == f"F|Ann Smith|{SHORT}|Lorna"
