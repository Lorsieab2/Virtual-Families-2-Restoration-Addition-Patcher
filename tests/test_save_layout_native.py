"""One folder per save, the native half (owner #38): runtime/native/common/save_layout.h is the one router every DLL
asks before it reads or writes a save's data file, and it must pick the very file src/vf2_save_layout.py's route()
picks (docs/per-save-folders.md section 5).

* always: the header's tables are the Python router's (the kinds and their extensions, the folder names, MAX_PATH
  and the helper names' room); every approved caller (b200kids, b200outfits, b200skin, b200slots, b200layers,
  b200revive, b200time's Time Skip, b200unicode's Names writer and b200history's Names reader) asks it; no native
  source but the router builds a path in "Virtual Families 2 Patcher Data" or a save's own Data\\<Kind> itself (Custom
  Events never moves); every writer logs the link note; the Time Skip's removal takes both places;
* with Visual Studio (VF2_VCVARS32): the header is compiled (/W4 /WX, as the DLLs are) into a small harness and asked
  the same questions as vf2_save_layout on real folders in tmp_path, one test per rule. The answers are the same.

The DLLs' own runs (a file in the save's own folder read and written there, a link logged) are in
tests/test_b200_revive.py (its real-DLL harness) and the emulator worlds, whose file systems answer the router's
FindFirstFileA (tests/b200_time_emu.py find_first_file_seams).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf2_long_paths as lp  # noqa: E402
import vf2_save_layout as layout  # noqa: E402
from test_save_layout import native_router_kinds  # noqa: E402

NATIVE = ROOT / "runtime" / "native"
ROUTER = NATIVE / "common" / "save_layout.h"
VCVARS = os.environ.get("VF2_VCVARS32")
DATA = layout.DATA
OWN = layout.SAVES

# Every caller the main PC approved (area 7), the kind it asks for, and whether it writes (and so logs the link note).
CALLERS = {
    "b200kids/b200kids.cpp": ("VF2_KIND_CHILDREN", True),
    "b200outfits/b200outfits.cpp": ("VF2_KIND_OUTFITS", True),
    "b200skin/b200skin.cpp": ("VF2_KIND_SKIN_TONES", True),
    "b200slots/b200slots.cpp": ("VF2_KIND_ITEM_SLOTS", True),
    "b200layers/b200layers.cpp": ("VF2_KIND_FURNITURE_LAYERS", True),
    "b200revive/b200revive.cpp": ("VF2_KIND_REVIVE", True),
    "b200time/b200time_time.inc": ("VF2_KIND_TIME_SKIP", True),
    "b200unicode/b200names.inc": ("VF2_KIND_NAMES", True),
    "b200history/b200history.cpp": ("VF2_KIND_NAMES", False),
}
# The .cpp each caller is compiled in (an .inc is included by its DLL's .cpp): it includes the router.
UNITS = {"b200time/b200time_time.inc": "b200time/b200time.cpp",
         "b200unicode/b200names.inc": "b200unicode/b200unicode.cpp"}
# Native sources that may name the older layout's folder themselves, each with the reason (keep this short):
NAMES_THE_FOLDER = {
    "b200customevents/b200customevents_writer.inc": "every save's written Custom Events: never moved",
}
LITERAL = re.compile(r'L?"((?:[^"\\\n]|\\.)*)"')


def code_lines(text: str):
    """(line number, the line's code) for each line, comments left out (// to the end of a line, /* ... */)."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    for number, line in enumerate(text.splitlines(), 1):
        yield number, re.sub(r"//.*", "", line)


def native_sources():
    for path in sorted(NATIVE.rglob("*")):
        if path.suffix.lower() in (".c", ".cpp", ".h", ".inc") and path != ROUTER:
            yield path.relative_to(NATIVE).as_posix(), path.read_text(encoding="utf-8", errors="replace")


def path_offenders(sources) -> list[str]:
    """Every string literal outside the router that is (part of) a path of a kind that moves: one naming the older
    layout's folder, or "\\\\<Kind>" / "<Kind>\\\\" of a kind the router routes. A test harness is not a DLL."""
    kinds = "|".join(re.escape(k) for k in layout.KINDS)
    piece = re.compile(rf"(^|\\\\)({kinds})(\\\\|$)", re.IGNORECASE)
    out = []
    for relative, text in sources:
        if "harness" in relative or relative in NAMES_THE_FOLDER:
            continue
        for number, code in code_lines(text):
            for literal in LITERAL.finditer(code):
                s = literal.group(1)
                if "Patcher Data" in s or ("\\\\" in s and piece.search(s)):
                    out.append(f"{relative}:{number}: {s}")
    return out


# ===================================================================== always: the sources

def test_the_header_tables_are_the_python_routers():
    text = ROUTER.read_text(encoding="utf-8")
    kinds = native_router_kinds()
    assert {name: ext for name, ext in kinds.values()} == layout.KINDS
    assert len(kinds) == len(layout.KINDS)
    for macro, value in (("VF2_LAYOUT_DATA", f'"{layout.DATA}"'), ("VF2_LAYOUT_SAVES", f'"{layout.SAVES}"'),
                         ("VF2_LAYOUT_SAVE_DATA", f'"{layout.SAVE_DATA}"'),
                         ("VF2_LAYOUT_MAX_PATH", str(layout.MAX_PATH)),
                         ("VF2_LAYOUT_HELPER_ROOM", str(layout.HELPER_ROOM))):
        assert re.search(rf"^#define {macro} {re.escape(value)}(?=\s)", text, re.M), macro
    # nothing is made, moved or written by the router itself (a removal is the caller's own, asked by name)
    code = "\n".join(line for _n, line in code_lines(text))
    for word in ("CreateDirectory", "MoveFile", "CreateFile", "WriteFile", "RemoveDirectory"):
        assert word not in code, word
    assert code.count("DeleteFileA(") == 2 and "vf2_layout_remove(const char *older)" in code


def test_every_approved_caller_asks_the_router():
    for relative, (kind, _writes) in CALLERS.items():
        text = (NATIVE / relative).read_text(encoding="utf-8")
        code = "\n".join(line for _n, line in code_lines(text))
        assert kind in code, relative
        assert "vf2_layout_place(" in code or ("vf2_layout_older(" in code and "vf2_layout_route(" in code), relative
        unit = (NATIVE / UNITS.get(relative, relative)).read_text(encoding="utf-8")
        assert '#include "../common/save_layout.h"' in unit, relative


def test_no_caller_builds_the_shared_path_itself():
    offenders = path_offenders(native_sources())
    assert offenders == [], "build these paths with runtime/native/common/save_layout.h:\n" + "\n".join(offenders)


def test_every_allowlisted_source_still_needs_it():
    for relative in NAMES_THE_FOLDER:
        assert "Patcher Data" in (NATIVE / relative).read_text(encoding="utf-8"), relative


def test_the_source_scan_finds_a_caller_that_builds_the_path_itself():
    bad = [
        ("b200x/x.cpp", 'static const char middle[] = "Virtual Families 2 Patcher Data\\\\Children\\\\";\n'
                        'static const char sub[] = "\\\\Time Skip\\\\";\n'
                        '// "Virtual Families 2 Patcher Data\\\\Outfits" in a comment is fine\n'
                        'static const char own[] = "Data\\\\Skin Tones\\\\";\n'
                        'Log("the Children folder");\n'),
    ]
    found = path_offenders(bad)
    assert [f.split(":")[1] for f in found] == ["1", "2", "4"], found


def test_every_writer_logs_the_link_note():
    for relative, (_kind, writes) in CALLERS.items():
        text = (NATIVE / relative).read_text(encoding="utf-8")
        assert ("vf2_layout_link_note(" in text) == writes, relative


def test_the_time_skip_is_removed_from_both_places():
    """A Time Skip that is over is removed from both places (vf2_layout_remove): an earlier copy left in the other
    place would otherwise be read back at the next load."""
    code = "\n".join(line for _n, line in code_lines((NATIVE / "b200time" / "b200time_time.inc").read_text()))
    assert "DeleteFileA(path)" not in code and "DeleteFileA(Restore.path)" not in code
    assert code.count("vf2_layout_remove(") == 2


def test_the_writers_log_lines_hold_the_whole_note():
    """The note names two paths: every writer's log line has room for it (nothing is cut off)."""
    for relative in ("b200kids/b200kids.cpp", "b200outfits/b200outfits.cpp", "b200slots/b200slots.cpp",
                     "b200skin/b200skin.cpp", "b200layers/b200layers.cpp"):
        text = (NATIVE / relative).read_text(encoding="utf-8")
        assert "char line[800];" in text, relative
        assert re.search(r"else if \(f\[0\] == '%' && f\[1\] == 's'\)|if \(f\[0\] == '%' && f\[1\] == 's'\)", text)


# ===================================================================== with Visual Studio: the compiled router

HARNESS = r'''// The test harness of runtime/native/common/save_layout.h (tests/test_save_layout_native.py).
// One question a line on stdin, its fields separated by tabs; one answer a line on stdout. Never shipped.
//   route <older>             OLDER|OWN|FAILED <tab> the path <tab> the link ("" none)
//   older <save> <kind>       the older path ("" when it fails)
//   remove <older>            removed
//   note <link> <written>     the writer's log line
//   kinds                     <id> <tab> <folder> <tab> <extension>, one line each
#include "save_layout.h"
#include <stdio.h>
#include <stdlib.h>

static char Line[4096];

int main() {
    while (fgets(Line, sizeof(Line), stdin)) {
        char *field[4] = {Line, 0, 0, 0};
        int count = 1;
        for (char *p = Line; *p; ++p) {
            if (*p == '\r' || *p == '\n') { *p = 0; break; }
            if (*p == '\t' && count < 4) { *p = 0; field[count++] = p + 1; }
        }
        char out[VF2_LAYOUT_CAP], link[VF2_LAYOUT_CAP];
        if (!lstrcmpA(field[0], "route") && count == 2) {
            int where = vf2_layout_route(field[1], out, sizeof(out), link, sizeof(link));
            printf("%s\t%s\t%s\n", where == VF2_LAYOUT_OWN ? "OWN" : where == VF2_LAYOUT_OLDER ? "OLDER" : "FAILED",
                   where ? out : "", link);
        } else if (!lstrcmpA(field[0], "older") && count == 3) {
            int ok = vf2_layout_older(field[1], atoi(field[2]), out, sizeof(out));
            printf("%s\n", ok ? out : "");
        } else if (!lstrcmpA(field[0], "remove") && count == 2) {
            vf2_layout_remove(field[1]);
            printf("removed\n");
        } else if (!lstrcmpA(field[0], "note") && count == 3) {
            char note[2 * VF2_LAYOUT_CAP + 64];
            printf("%s\n", vf2_layout_link_note(field[1], field[2], note, sizeof(note)));
        } else if (!lstrcmpA(field[0], "kinds")) {
            for (int k = 0; k < VF2_KIND_COUNT; ++k)
                printf("%d\t%s\t%s\n", k, vf2_layout_kind_name(k), vf2_layout_kind_ext(k));
        } else {
            printf("?\n");
        }
        fflush(stdout);
    }
    return 0;
}
'''


@pytest.fixture(scope="module")
def router(tmp_path_factory):
    """The header compiled into the harness (/W4 /WX, the DLLs' warnings), answering on stdin."""
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    build = tmp_path_factory.mktemp("save_layout_harness")
    (build / "save_layout_harness.cpp").write_text(HARNESS, encoding="ascii")
    (build / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /I "{ROUTER.parent}" save_layout_harness.cpp '
        "/Fesave_layout_harness.exe /link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / "build.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    exe = build / "save_layout_harness.exe"

    def ask(*questions: str) -> list[str]:
        text = "".join(q + "\n" for q in questions).encode("mbcs")
        out = subprocess.run([str(exe)], input=text, capture_output=True, timeout=60)
        assert out.returncode == 0, out.stderr
        return out.stdout.decode("mbcs").splitlines()
    return ask


def put(path: Path, data: bytes = b"x", written_ns: int | None = None) -> Path:
    target = lp.long_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if written_ns is not None:
        os.utime(target, ns=(written_ns, written_ns))
    return path


def old_children(save: Path, number: int = 1) -> Path:
    return save / DATA / "Children" / f"Virtual Families 2{number}.ldw.dat"


def new_children(save: Path, slot: int = 1, number: int = 1) -> Path:
    return save / OWN / f"Save {slot}" / "Data" / "Children" / f"Virtual Families 2{number}.ldw.dat"


def agree(router, old: Path) -> tuple[str, str]:
    """The native answer for `old`, checked against vf2_save_layout.route (and link_in_the_way for the link):
    (OLDER or OWN, the link)."""
    where, path, link = (router(f"route\t{old}")[0].split("\t") + ["", ""])[:3]
    python = layout.route(old)
    assert Path(path) == python, (where, path, python)
    assert where == ("OLDER" if python == old else "OWN")
    own = layout.per_save_place(old)
    unit = own.with_name(layout._unit_name(old.name, layout.KINDS[own.parent.name])) if own is not None else None
    expected = layout.link_in_the_way(unit) if unit is not None and layout._fits(unit) else None
    assert (Path(link) if link else None) == expected, (link, expected)
    return where, link


T1, T2, T3 = 1_000_000_000_000_000_000, 2_000_000_000_000_000_000, 3_000_000_000_000_000_000   # 100 ns multiples


def test_the_compiled_kinds_are_the_python_routers(router):
    lines = router("kinds")
    assert {line.split("\t")[1]: line.split("\t")[2] for line in lines} == layout.KINDS


def test_only_the_older_place_has_it(router, tmp_path):
    old = put(old_children(tmp_path))
    assert agree(router, old) == ("OLDER", "")


def test_only_the_new_place_has_it(router, tmp_path):
    put(new_children(tmp_path))
    assert agree(router, old_children(tmp_path)) == ("OWN", "")


def test_both_have_it_the_one_written_last_wins_a_tie_the_new(router, tmp_path):
    old = put(old_children(tmp_path), written_ns=T2)
    new = put(new_children(tmp_path), written_ns=T1)
    assert agree(router, old)[0] == "OLDER"
    os.utime(lp.long_path(new), ns=(T3, T3))
    assert agree(router, old)[0] == "OWN"
    os.utime(lp.long_path(old), ns=(T3, T3))
    assert agree(router, old)[0] == "OWN"


def test_neither_has_it_and_the_kind_was_never_moved_stays_old(router, tmp_path):
    (tmp_path / OWN / "Save 1" / "Data" / "Family Tree").mkdir(parents=True)
    assert agree(router, old_children(tmp_path))[0] == "OLDER"


def test_the_saves_own_kind_folder_exists_but_is_empty(router, tmp_path):
    new_children(tmp_path).parent.mkdir(parents=True)
    assert agree(router, old_children(tmp_path))[0] == "OWN"
    old = put(old_children(tmp_path))
    assert agree(router, old)[0] == "OLDER"


def test_a_folder_where_the_file_should_be_is_counted_as_there(router, tmp_path):
    (new_children(tmp_path)).mkdir(parents=True)               # a folder with the file's name: there, not a file
    old = put(old_children(tmp_path), written_ns=T3)
    assert agree(router, old)[0] == "OWN"


def test_a_helper_file_follows_its_file(router, tmp_path):
    put(new_children(tmp_path, 2, 22))
    for name in ("Virtual Families 222.ldw.dat.tmp", "Virtual Families 222.ldw.unreadable-1.dat",
                 "Virtual Families 222.ldw.dat.revive-tmp", "Virtual Families 222.ldw.dat.new"):
        assert agree(router, tmp_path / DATA / "Children" / name)[0] == "OWN", name


def test_a_new_place_too_long_for_max_path_is_never_used(router, tmp_path):
    room = layout.MAX_PATH - len(str(new_children(tmp_path))) - 32
    save = tmp_path / ("d" * room)
    old = put(old_children(save))
    put(new_children(save), written_ns=4_000_000_000_000_000_000)
    assert agree(router, old)[0] == "OLDER"
    lp.long_path(old).unlink()
    assert agree(router, old)[0] == "OLDER"


def test_a_helper_file_follows_its_file_at_the_length_limit(router, tmp_path):
    room = layout.MAX_PATH - len(str(new_children(tmp_path))) - 32 - 2
    save = tmp_path / ("d" * room)
    put(new_children(save))
    old = old_children(save)
    assert agree(router, old)[0] == "OWN"
    assert agree(router, old.with_name(old.name + ".tmp"))[0] == "OWN"
    assert agree(router, old.with_name("Virtual Families 21.ldw.unreadable-12.dat"))[0] == "OWN"


@pytest.fixture
def junction(tmp_path):
    """make(link, target): a directory junction (mklink /J, inside tmp_path); skips when one cannot be made. Each
    is removed by itself (never recursively) afterwards."""
    made: list[Path] = []

    def make(link: Path, target: Path) -> Path:
        link.parent.mkdir(parents=True, exist_ok=True)
        target.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if result.returncode != 0 or not lp.is_link(link):
            pytest.skip(f"mklink /J is not available here: {result.stdout}{result.stderr}".strip())
        made.append(link)
        return link

    try:
        yield make
    finally:
        for link in reversed(made):
            if lp.is_link(link):
                os.rmdir(link)


@pytest.mark.parametrize("linked", [("Data", "Children"), ("Data",), (), None])
def test_a_link_on_the_way_to_the_new_place_makes_it_unusable(router, tmp_path, junction, linked):
    """A junction at Virtual Families 2 Patcher, Save 1, Save 1\\Data or Save 1\\Data\\Children: the new place is never
    used through it (the file behind it, even written last, is not read), and the link is named."""
    save = tmp_path / "save"
    link = save / OWN if linked is None else save / OWN / "Save 1"
    for part in linked or ():
        link = link / part
    junction(link, tmp_path / "Outside")
    put(new_children(save), written_ns=4_000_000_000_000_000_000)
    old = old_children(save)
    assert agree(router, old) == ("OLDER", str(link))
    put(old, written_ns=T1)
    assert agree(router, old) == ("OLDER", str(link))
    assert agree(router, old.with_name(old.name + ".tmp")) == ("OLDER", str(link))


def test_unicode_names_in_the_ansi_code_page(router, tmp_path):
    name = "Zoë Ångström"
    try:
        name.encode("mbcs", "strict")
    except UnicodeEncodeError:
        pytest.skip("this code page has no é")
    save = tmp_path / name / "LDW"
    old = put(old_children(save, 21))
    assert agree(router, old)[0] == "OLDER"
    put(new_children(save, 1, 21), written_ns=5_000_000_000_000_000_000)
    os.utime(lp.long_path(old), ns=(T1, T1))
    assert agree(router, old)[0] == "OWN"


@pytest.mark.parametrize("relative", [
    f"{DATA}/Custom Events/Written Events.dat",
    f"{DATA}/Revive/Before backfill/2026-12-01 10-00-00/Virtual Families 21.ldw.dat",
    f"{DATA}/Children/Virtual Families 20.ldw.dat",
    f"{DATA}/Children/Virtual Families 26.ldw.dat",
    f"{DATA}/Children/Virtual Families 241.ldw.dat",
    f"{DATA}/Children/Virtual Families1.ldw.dat",
    f"{DATA}/Names/Virtual Families 21.ldw.dat",
    f"{DATA}/Children/Virtual Families 21.ldw.txt",
    f"{DATA}/Children/Virtual Families 21.ldw.datx",
    f"{DATA}/Children/Virtual Families 21.ldw.unreadable-.dat",
    f"{DATA}/Children/notes.txt",
    f"{DATA}/Last Names/Virtual Families 2 Last Names - Save 1.dat",
    "Virtual Families 21.ldw",
    f"{OWN}/Save 1/Data/Children/Virtual Families 21.ldw.dat",
    "slot1.sav",
])
def test_what_never_moves_is_used_where_it_is(router, tmp_path, relative):
    """Even with every save's own kind folder there, a file that does not move is used at its own path."""
    for slot in range(1, 6):
        for kind in layout.KINDS:
            (tmp_path / OWN / f"Save {slot}" / "Data" / kind).mkdir(parents=True, exist_ok=True)
    old = tmp_path / relative
    assert agree(router, old)[0] == "OLDER"


@pytest.mark.parametrize("kind, name, slot", [
    ("Children", "Virtual Families 21.ldw.dat", 1),
    ("Children", "Virtual Families 223.ldw.dat", 3),
    ("Revive", "Virtual Families 225.ldw.dat", 5),
    ("Revive", "Virtual Families 25.ldw.dat.revive-tmp", 5),
    ("Skin Tones", "Virtual Families 22.ldw.unreadable-4.dat", 2),
    ("Outfits", "Virtual Families 24.ldw.dat.tmp", 4),
    ("Item Slots", "Virtual Families 21.ldw.dat", 1),
    ("Furniture Layers", "Virtual Families 222.ldw.dat", 2),
    ("Time Skip", "Virtual Families 23.ldw.dat.new", 3),
    ("Names", "Virtual Families 21.ldw.txt", 1),
    ("names", "virtual families 221.LDW.TXT", 1),
])
def test_each_kind_starts_in_its_moved_folder(router, tmp_path, kind, name, slot):
    """Neither place has the file and the save's own kind folder is there: the save's own place, keeping the name."""
    canonical = next(k for k in layout.KINDS if k.casefold() == kind.casefold())
    (tmp_path / OWN / f"Save {slot}" / "Data" / canonical).mkdir(parents=True)
    old = tmp_path / DATA.lower() / kind / name
    assert agree(router, old)[0] == "OWN"


def test_the_older_path_is_built_as_the_python_router_names_it(router, tmp_path):
    save = tmp_path / "Virtual Families 2" / "Virtual Families 23.ldw"
    kinds = {line.split("\t")[1]: int(line.split("\t")[0]) for line in router("kinds")}
    for kind, ext in layout.KINDS.items():
        (built,) = router(f"older\t{save}\t{kinds[kind]}")
        assert Path(built) == layout.older_place(save.parent, kind, save.name + ext), kind
    assert router(f"older\t{save.name}\t0", f"older\t{tmp_path}\\\t0", f"older\t{save}\t99") == ["", "", ""]


def test_a_removal_takes_the_file_from_both_places(router, tmp_path, junction):
    old = put(old_children(tmp_path, 3))
    new = put(new_children(tmp_path, 3, 3))
    assert router(f"remove\t{old}") == ["removed"]
    assert not lp.long_path(old).exists() and not lp.long_path(new).exists()
    put(new)
    assert router(f"remove\t{old}") == ["removed"]                  # only the save's own place had it
    assert not lp.long_path(new).exists()
    behind = put(tmp_path / "Outside" / "Virtual Families 23.ldw.dat")
    lp.long_path(new.parent).rmdir()
    junction(new.parent, behind.parent)
    assert router(f"remove\t{old}") == ["removed"]                  # never through a link
    assert lp.long_path(behind).read_bytes() == b"x"


@pytest.mark.parametrize("linked", [("Data", "Children"), ("Data",), (), None])
def test_the_link_note_is_the_python_routers_line(router, tmp_path, junction, linked):
    """The writer's log line (a link kept the file out of the save's own folder) is vf2_save_layout.log_written's,
    word for word: the paths relative to the save folder, for the file and for a helper file beside it."""
    save = tmp_path / "save"
    link = save / OWN if linked is None else save / OWN / "Save 3"
    for part in linked or ():
        link = link / part
    junction(link, tmp_path / "Outside")
    for name in ("Virtual Families 23.ldw.dat", "Virtual Families 223.ldw.dat.tmp"):
        old = save / DATA / "Children" / name
        where, found = agree(router, old)
        assert where == "OLDER" and Path(found) == link
        (line,) = router(f"note\t{found}\t{old}")
        assert line == layout.log_written(old), name
    assert router(f"note\t{link}\t{save / DATA / 'Children' / 'Virtual Families 23.ldw.dat'}")[0] == (
        f"A link (a junction or a symbolic link) was found at {link.relative_to(save)}, so Virtual Families 23.ldw.dat "
        f"was written in the older place, {DATA}\\Children, instead.")
