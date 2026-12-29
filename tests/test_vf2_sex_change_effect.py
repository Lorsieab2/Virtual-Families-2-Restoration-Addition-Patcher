"""Custom Events' "Sex change: yes" (owner item #26, the Virtual Families 1 patcher's): the Virtual Villagers patcher's
"sex_change" effect (code 22) for a player's own event.

* the parser reads it for the event's person only, asks for Version: 3, and tags it F27;
* the numbers are the DLL's (b200customevents.cpp CE_SEX_CHANGE); an event without it keeps its older version;
* no More Events event has it;
* the Custom Event Library offers it and writes it back as the patcher reads it;
* in a process built from b200customevents.cpp (VF2_VCVARS32): without vf2gender_b200.dll, or with one that has not
  started, the change is not made and the line says so; with a stand-in its Change sex is called exactly once, the line
  and the Family History say the new sex, and a file it cannot write is a refusal the Family History explains; the loader
  refuses a sex change in an older version's file or with a wrong field.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runtime" / "native" / "b200customevents"
sys.path.insert(0, str(ROOT / "src"))

import vf2_custom_event_library as lib  # noqa: E402
import vf2_custom_events as ce  # noqa: E402
import vf2_more_events as me  # noqa: E402

VCVARS = os.environ.get("VF2_VCVARS32")
EVENT = """\
Event: A New Chapter
Version: 3
Text: {name} has something to tell the family.
Choice: Listen
    Result: Everyone hugs.
    Sex change: yes
    Happiness: +10 everyone
"""


def one(text: str) -> ce.CustomEvent:
    events = ce.parse(text, "t.txt")
    assert len(events) == 1
    return events[0]


# ===================================================================== the format
def test_it_is_read_for_the_events_person():
    ev = one(EVENT)
    assert ev.ok, ev.problems
    assert [(x.kind, x.a, x.b, x.target) for x in ev.pages[0].choices[0].outcomes[0].effects] == \
        [("sex_change", 0, 0, 0), ("happiness", 10, 0, 1)]
    data, report = ce.compile_events([ev])
    assert report == ["t.txt: A New Chapter: ready (asks 'at your own risk' first)"]
    assert data.decode().startswith("VF2CE\t3\r\n") and "\r\nX\t22\t0\t0\t0\r\n" in data.decode()


@pytest.mark.parametrize("value", ["everyone", "no", "female", "yes everyone"])
def test_anything_but_yes_is_refused(value):
    assert one(f"Event: X\nVersion: 3\nText: y\nSex change: {value}\n").problems == \
        ["line 4: Sex change: write yes (it is for the event's person)"]


@pytest.mark.parametrize("version", ["", "Version: 1\n", "Version: 2\n"])
def test_an_event_with_it_says_version_3(version):
    problems = one(f"Event: X\n{version}Text: y\nSex change: yes\n").problems
    assert len(problems) == 1 and "Sex change:" in problems[0] and "Version: 3" in problems[0]


@pytest.mark.parametrize("version", ["", "Version: 2\n"])
def test_an_older_events_text_may_say_it(version):
    """An indented line of a text was always text: an event written before the effect existed keeps its meaning."""
    ev = one(f"Event: X\n{version}Text: A note:\n    Sex change: yes\nChoice: OK\n    Result: Then:\n    Sex change: no\n")
    assert ev.ok, ev.problems
    outcome = ev.pages[0].choices[0].outcomes[0]
    assert (ev.pages[0].text, outcome.result, outcome.effects) == ("A note: Sex change: yes", "Then: Sex change: no", [])
    assert "sex change" not in ce.keywords_for(2) and "sex change" in ce.keywords_for(3)


def test_other_events_keep_their_version():
    plain = one("Event: X\nText: y\nMoney: +5\n")
    dressed = one("Event: X\nVersion: 2\nText: y\nPresentation: other\n")
    assert [ce.needed_version(e) for e in (plain, dressed, one(EVENT))] == [1, 2, 3]
    assert ce.compile_events([plain])[0].startswith(b"VF2CE\t1\r\n")
    assert ce.compile_events([dressed, plain])[0].startswith(b"VF2CE\t2\r\n")


def test_f27_keeps_it_out():
    ev = one(EVENT)
    assert ce.outcome_tags(ev.pages[0].choices[0].outcomes[0]) == {"F27"}
    assert ce.compile_events([ev], {"F27"})[0] == b"VF2CE\t1\r\n"


def test_the_numbers_agree_with_the_dll_and_no_pack_event_has_it():
    source = (SRC / "b200customevents.cpp").read_text(encoding="utf-8")
    assert ce.EFFECT_CODES["sex_change"] == 22 and "enum { CE_SEX_CHANGE = 22 };" in source
    assert me.MORE_CODES["hair"] == 28 and "enum { CE_HAIR = 28 };" in source
    assert "{ 22, 0, 0, 0 }" not in (SRC / "b200moreevents_data.inc").read_text(encoding="utf-8")


# ===================================================================== the Custom Event Library
def test_the_library_offers_it_and_writes_it_back():
    assert lib.effect_line(lib.new_effect("sex_change")) == "Sex change: yes"
    assert lib.describe_effect(lib.new_effect("sex_change")) == \
        "The event's family member's sex changes (a pregnancy goes on)"
    text = lib.write_event(one(EVENT)).text
    assert text.startswith("Event: A New Chapter\nVersion: 3\n") and "    Sex change: yes\n" in text
    assert one(text).ok


# ===================================================================== in a process built from the DLL's source
STAND_IN = r'''
#include <windows.h>
static int gCalls, gSex;
static bool Has(const char *name) { return GetEnvironmentVariableA(name, 0, 0) != 0; }
// person 0 is at home; the real DLL answers 0 / -1 until its Startup succeeded, and 0 when its file cannot be written
extern "C" __declspec(dllexport) int __cdecl B200Gender_Now(int slot, int *sex, int *head, int *body) {
    if (slot != 0 || Has("STAND_IN_NOT_STARTED")) return 0;
    *sex = gSex; *head = 1; *body = 1;
    return 1;
}
extern "C" __declspec(dllexport) int __cdecl B200Gender_ChangeSex(int slot) {
    ++gCalls;
    if (slot != 0) return -1;
    if (Has("STAND_IN_CANNOT_WRITE")) return 0;
    gSex = 1 - gSex;
    return 1;
}
extern "C" __declspec(dllexport) int __cdecl T_State(int *sex) { *sex = gSex; return gCalls; }
'''

HARNESS = r'''
#include "@SOURCE@"
#include <io.h>
#include <fcntl.h>
static void Put(const wchar_t *s) {
    static char b[65536]; int n = WideCharToMultiByte(CP_UTF8, 0, s ? s : L"", -1, b, sizeof b, 0, 0);
    fwrite(b, 1, n > 0 ? n - 1 : 0, stdout);
}
typedef int (__cdecl *StateFn)(int *);
static HMODULE gStand;
static void State() {
    int sex = -1, n = gStand ? ((StateFn)GetProcAddress(gStand, "T_State"))(&sex) : 0;
    printf("|%d|%d\n", n, sex);
}
static void Show(int person) {                 // as a popup shows it, then the click
    CeEffect fx[1] = { { CE_SEX_CHANGE, 0, 0, 0 } };
    wchar_t *text = CeLinesFor(fx, 1, person);
    printf("shown|"); Put(text); State();
    free(text);
    CeLogReset();
    gCeLogging = true;
    CeApplyAll(fx, 1, person);
    gCeLogging = false;
    for (char *p = gCeLog; *p; ++p) if (*p == '\n') *p = ';';
    printf("made|%s", gCeLog); State();
}
int wmain(int argc, wchar_t **argv) {          // the folder of the written events, the stand-in or -, the effect tried
    _setmode(_fileno(stdout), _O_BINARY);
    gModule = GetModuleHandleW(0);
    gTestWrittenFolder = argv[1];
    if (argc > 2) gStand = LoadLibraryW(argv[2]);
    LoadCustomEvents();
    printf("events|%d\n", gCustomEventCount);
    if (gCustomEventCount) {
        printf("filters|%u\n", CeEventFilters(gCustomEvents[0]));
        WEvent w;
        memset(&w, 0, sizeof(w));
        w.answerCount = 1; w.answers[0].outcomeCount = 1;
        w.answers[0].outcomes[0].effectCount = 1;
        w.answers[0].outcomes[0].effects[0].code = CE_SEX_CHANGE;
        const WEvent *list[1] = { &w };
        printf("version|%d\n", CeNeededVersion(list, 1));
    }
    Show(0);
    Show(0);
    Show(-1);
    return 0;
}
'''


def build(tmp: Path, name: str, source: str, dll: bool) -> Path:
    src, out, script = tmp / f"{name}.cpp", tmp / f"{name}.{'dll' if dll else 'exe'}", tmp / f"{name}.bat"
    src.write_text(source, encoding="utf-8")
    script.write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo {"/LD " if dll else ""}/O2 /MT /EHsc /W4 /WX /DB200CUSTOMEVENTS_TEST /utf-8 "{src}" '
        f'/Fo"{tmp}\\\\" /Fe"{out}" /link kernel32.lib user32.lib gdi32.lib shell32.lib || exit /b 1\r\n', encoding="ascii")
    done = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return out


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("set VF2_VCVARS32 to Visual Studio's vcvars32.bat")
    tmp = tmp_path_factory.mktemp("sex_change")
    exe = build(tmp, "sexchange", HARNESS.replace("@SOURCE@", (SRC / "b200customevents.cpp").as_posix()), False)
    stand = tmp / "stand-in"
    stand.mkdir()
    return exe, build(stand, "vf2gender_b200", STAND_IN, True)


def run(built, *extra, data: bytes | None = None, **env) -> list[str]:
    exe = built[0]
    (exe.parent / ce.COMPILED_NAME).write_bytes(ce.compile_events([one(EVENT)])[0] if data is None else data)
    done = subprocess.run([str(exe), str(exe.parent / "none"), *map(str, extra)], capture_output=True, timeout=60,
                          env=dict(os.environ, **env))
    assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
    return done.stdout.decode("utf-8").splitlines()


REFUSED = "The change to {name}'s sex could not be made."
NOT_RUNNING = f"made|Effect: {REFUSED};Why: Change Sex and Gender Presentation is not running for them.;"


def test_with_the_gender_dll_the_sex_is_changed_once(built):
    assert run(built, built[1]) == [
        "events|1", f"filters|{1 << 26}", "version|3",
        "shown|{name} is now female.|0|0", "made|Effect: {name} is now female.;|1|1",
        "shown|{name} is now male.|1|1", "made|Effect: {name} is now male.;|2|0",
        f"shown|{REFUSED}|2|0", f"{NOT_RUNNING}|2|0"]


def test_without_it_or_not_started_nothing_is_changed_and_the_line_says_so(built):
    assert run(built)[3:] == [f"shown|{REFUSED}|0|-1", f"{NOT_RUNNING}|0|-1"] * 3
    assert run(built, built[1], STAND_IN_NOT_STARTED="1")[3:] == [f"shown|{REFUSED}|0|0", f"{NOT_RUNNING}|0|0"] * 3


def test_a_file_that_cannot_be_written_is_a_refusal_tried_once(built):
    out = run(built, built[1], STAND_IN_CANNOT_WRITE="1")
    assert out[3:5] == ["shown|{name} is now female.|0|0",
                        f"made|Effect: {REFUSED};Why: Its Gender Presentation file could not be written.;|1|0"]


@pytest.mark.parametrize("old, new", [("VF2CE\t3", "VF2CE\t2"), ("X\t22\t0\t0\t0", "X\t22\t1\t0\t0"),
                                      ("X\t22\t0\t0\t0", "X\t22\t0\t1\t0"), ("X\t22\t0\t0\t0", "X\t22\t0\t0\t1"),
                                      ("X\t22\t", "X\t26\t")],
                         ids=["older version", "a", "b", "everyone", "Virtual Families 1's rename"])
def test_the_loader_refuses_a_wrong_line(built, old, new):
    text = ce.compile_events([one(EVENT)])[0].decode()
    assert text.count(old) == 1
    assert run(built, data=text.replace(old, new).encode())[0] == "events|0"
