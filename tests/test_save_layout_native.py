"""One folder per save, the native half (owner #38): runtime/native/common/save_layout.h is the one router every DLL
asks before it reads or writes a save's data file, and it must pick the very file src/vf2_save_layout.py's route()
picks (docs/per-save-folders.md section 5).

* always: the header's tables are the Python router's (the kinds and their extensions, the folder names, MAX_PATH
  and the helper names' room); every approved caller (b200kids, b200outfits, b200skin, b200slots, b200layers,
  b200revive, b200time's Time Skip, b200unicode's Names writer and b200history's Names reader) asks it; no native
  source but the router builds a path in "Virtual Families 2 Patcher Data" or a save's own Data\\<Kind> itself (Custom
  Events never moves); every writer logs the link note; the Time Skip's removal takes both places;
  every set-aside of an unreadable file (".unreadable-<k>.dat": unrouted, never over another file) that fails is
  logged (vf2_layout_aside_note: the file, Windows' error, and that it was kept where it is);
* with Visual Studio (VF2_VCVARS32): the header is compiled (/W4 /WX, as the DLLs are) into a small harness and asked
  the same questions as vf2_save_layout on real folders in tmp_path, one test per rule. The answers are the same.
  A set-aside rename that REALLY fails (the file held open by another program; a folder, a read-only file or a
  junction at the name) gives its line, keeps the file byte for byte and writes nothing through the link, and the
  error words are Windows' own.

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
    "b200upgrades/b200upgrades.cpp": ("VF2_KIND_DOUBLERS", True),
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
    # nothing is made, moved or written by the router itself (a removal is the caller's own, asked by name; a writer's
    # temporary file kept out of a link has the older layout's two folders made for it, asked by vf2_layout_temp)
    code = "\n".join(line for _n, line in code_lines(text))
    helper = re.search(r"static __inline int vf2_layout_helper_at\(.*?\n}\n", code, re.S)
    assert helper and helper.group(0).count("vf2_long_CreateDirectory(") == 1 and "if (make)" in helper.group(0)
    parents = re.search(r"static __inline void vf2_layout_make_parents\(.*?\n}\n", code, re.S)    # a writer's, asked by name
    assert parents and parents.group(0).count("vf2_long_CreateDirectory(") == 1
    rest = code.replace(helper.group(0), "").replace(parents.group(0), "")
    for word in ("CreateDirectory", "MoveFile", "CreateFile", "WriteFile", "RemoveDirectory"):
        assert word not in rest, word
    for name, make in (("vf2_layout_temp", "1"), ("vf2_layout_helper", "0")):
        body = re.search(rf"static __inline int {name}\(const char \*path.*?\n}}(?:\n|$)", code, re.S)
        assert body and re.search(rf"vf2_layout_helper_at\([^;]*, {make}\);", body.group(0)), name
    # removals: vf2_layout_remove's two, the short place's one it asks for (vf2_layout_remove_short, never through a
    # link), and vf2_layout_moved's one (the other place's earlier copy, once its writer rotated the routed file away)
    for name, deletes in (("vf2_layout_remove", 2), ("vf2_layout_remove_short", 1)):
        body = re.search(rf"static __inline void {name}\(const char \*older\).*?\n}}\n", code, re.S)
        assert body and body.group(0).count("vf2_long_DeleteFile(") == deletes and "isLink" in body.group(0), name
    assert code.count("vf2_long_DeleteFile(") == 4 and "vf2_layout_remove(const char *older)" in code
    moved = re.search(r"static __inline void vf2_layout_moved\(const char \*routed\).*?\n}\n", code, re.S)
    assert moved and moved.group(0).count("vf2_long_DeleteFile(") == 1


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


# Every routed writer (CALLERS that write) and the name of the temporary file it writes before moving it over its file.
WRITER_TEMPS = {
    "b200kids/b200kids.cpp": ".tmp",
    "b200outfits/b200outfits.cpp": ".tmp",
    "b200skin/b200skin.cpp": ".tmp",
    "b200slots/b200slots.cpp": ".tmp",
    "b200layers/b200layers.cpp": ".tmp",
    "b200revive/b200revive.cpp": ".revive-tmp",
    "b200time/b200time_time.inc": ".new",
    "b200unicode/b200names.inc": ".tmp",
    "b200upgrades/b200upgrades.cpp": ".tmp",
}


def temp_offenders(sources) -> list[str]:
    """Every writer (relative, text, its temporary file's suffix) that builds "<file><suffix>" itself instead of asking
    vf2_layout_temp (with the file's own link), or that does not log the helper's line after it: a temporary file
    whose own place in the save's own folder is a link would be written through it."""
    out = []
    for relative, text, suffix in sources:
        lines = list(code_lines(text))
        asks = 0
        for number, code in lines:
            if f'"{suffix}"' in code or re.search(r"\b(?:temp|tmp)\[[^\]]*\]\s*=\s*'\.'", code):
                if re.search(rf'vf2_layout_temp\(\w+, \w+, "{re.escape(suffix)}", \w+, ', code):
                    asks += 1
                else:
                    out.append(f"{relative}:{number}: {code.strip()}")
        logged = sum(len(re.findall(r"(?:LogLink|vf2_layout_link_note)\(helperLink, \w+", code)) for _n, code in lines)
        if not asks:
            out.append(f"{relative}: never asks vf2_layout_temp")
        elif logged != asks:
            out.append(f"{relative}: {asks} temporary files, {logged} helper lines logged")
    return out


def test_every_writer_asks_the_router_for_its_temporary_file():
    """A writer's temporary file is never built beside its file by hand: it asks vf2_layout_temp (beside the file, or
    the older place when the temporary file's own place in the save's own folder is itself a link: Python's _link_at),
    and logs the helper's line (vf2_save_layout.log_written of that helper) after the move."""
    assert set(WRITER_TEMPS) == {relative for relative, (_kind, writes) in CALLERS.items() if writes}
    sources = [(relative, (NATIVE / relative).read_text(encoding="utf-8"), suffix)
               for relative, suffix in WRITER_TEMPS.items()]
    offenders = temp_offenders(sources)
    assert offenders == [], "ask vf2_layout_temp for these temporary files:\n" + "\n".join(offenders)


def test_the_temporary_file_scan_finds_a_writer_that_builds_it_itself():
    bad = [
        ("a.cpp", 'Copy(temp + n, ".tmp", 5);\n', ".tmp"),
        ("b.inc", "temp[n++] = '.'; temp[n++] = 'n'; temp[n++] = 'e'; temp[n++] = 'w'; temp[n] = 0;\n", ".new"),
        ("c.cpp", 'if (!vf2_layout_temp(path, link, ".tmp", temp, sizeof(temp), helperLink, 9)) return;\n', ".tmp"),
        ("d.cpp", 'if (!vf2_layout_temp(path, link, ".tmp", temp, sizeof(temp), helperLink, 9)) return;\n'
                  "if (helperLink[0]) LogLink(helperLink, temp);\n", ".tmp"),
    ]
    assert temp_offenders(bad) == ["a.cpp:1: Copy(temp + n, \".tmp\", 5);", "a.cpp: never asks vf2_layout_temp",
                                   "b.inc:1: temp[n++] = '.'; temp[n++] = 'n'; temp[n++] = 'e'; temp[n++] = 'w'; "
                                   "temp[n] = 0;", "b.inc: never asks vf2_layout_temp",
                                   "c.cpp: 1 temporary files, 0 helper lines logged"]


def test_the_writers_log_lines_hold_the_whole_note():
    """The note names two paths: every writer's log line has room for it (nothing is cut off)."""
    for relative in ("b200kids/b200kids.cpp", "b200outfits/b200outfits.cpp", "b200slots/b200slots.cpp",
                     "b200skin/b200skin.cpp", "b200layers/b200layers.cpp"):
        text = (NATIVE / relative).read_text(encoding="utf-8")
        assert "char line[800];" in text, relative
        assert re.search(r"else if \(f\[0\] == '%' && f\[1\] == 's'\)|if \(f\[0\] == '%' && f\[1\] == 's'\)", text)


# Every set-aside of an unreadable file ("<name>.unreadable-<k>.dat", the main PC's ruling): source -> its function.
SET_ASIDES = {
    "b200kids/b200kids.cpp": "MoveAside",
    "b200outfits/b200outfits.cpp": "MoveAside",
    "b200skin/b200skin.cpp": "MoveAside",
    "b200slots/b200slots.cpp": "MoveAside",
    "b200layers/b200layers.cpp": "MoveAside",
    "b200revive/b200revive.cpp": "SetAside",
}
ASIDE_LOGGED = re.compile(r"LogAside\(path, [\w]+\);|AppendLog\(vf2_layout_aside_note\(path, [\w()]+, note, sizeof\(note\)\)\);")


def function_body(text: str, name: str) -> str:
    found = re.search(rf"^static [^\n;]*\b{name}\([^)]*\) \{{\n(.*?)^\}}\n", text.replace("\r\n", "\n"), re.S | re.M)
    assert found, name
    return found.group(1)


def silent_set_aside_failures(code: str) -> list[str]:
    """Every way out of a set-aside function `code` (its body) that leaves the file where it was without logging it:
    each `return false` must come right after the line logging vf2_layout_aside_note."""
    lines = [line.strip() for _n, line in code_lines(code) if line.strip()]
    return [line for i, line in enumerate(lines)
            if re.search(r"\breturn( false)?;", line) and not (i > 0 and ASIDE_LOGGED.fullmatch(lines[i - 1]))]


def test_a_set_aside_that_fails_is_never_silent():
    """The main PC's ruling: the set-aside stays unrouted (beside the file, where it was read) and never replaces
    anything (no MOVEFILE_REPLACE_EXISTING), but a rename that fails is logged in the DLL's own log:
    vf2_layout_aside_note names the file, Windows' error (its number and words) and says it was kept where it is."""
    for relative, name in SET_ASIDES.items():
        text = (NATIVE / relative).read_text(encoding="utf-8")
        code = function_body(text, name)
        assert re.findall(r"vf2_long_MoveFileEx\(([^()]*)\)", code) == ["path, aside, 0"], relative
        assert "MoveFileExA" not in code, relative   # a save folder past MAX_PATH too (long_path.h)
        assert ".unreadable-" in code and "vf2_layout_" not in code.replace("vf2_layout_aside_note(", ""), relative
        assert silent_set_aside_failures(code) == [], relative
        if "LogAside(" in code:
            log = function_body(text, "LogAside")
            assert "vf2_layout_aside_note(path, error, note, sizeof(note))" in log, relative
            assert "char note[VF2_LAYOUT_ASIDE_NOTE];" in log, relative


def test_an_unreadable_revive_file_that_could_not_be_set_aside_is_never_replaced():
    """b200revive's save: an unreadable file at N+20 that could not be set aside is not replaced by the rotation,
    nor an unreadable file at N by the new one, so the log's "kept where it is" stays true."""
    save = function_body((NATIVE / "b200revive" / "b200revive.cpp").read_text(encoding="utf-8"), "__fastcall SaveHook")
    assert re.search(r"if \(ReadSidecar\(prevSide, [^;]*\) >= 0 \|\| SetAside\(prevSide\)\)\s*vf2_long_MoveFileEx\(side, prevSide,",
                     save)
    assert "kept = !SetAside(side);" in save and "if (kept) { B200Revive_Status.lastSave = 3; return ok; }" in save
    assert save.index("if (kept)") < save.index("WriteReplace(side")


def test_the_silent_set_aside_scan_finds_a_silent_one():
    assert silent_set_aside_failures(
        "    if (n < 4) return false;\n"
        "        if (!Exists(aside)) { vf2_long_MoveFileEx(path, aside, 0); return; }\n"
        "    LogAside(path, error);\n"
        "    return false;\n") == ["if (n < 4) return false;",
                                   "if (!Exists(aside)) { vf2_long_MoveFileEx(path, aside, 0); return; }"]


# ===================================================================== with Visual Studio: the compiled router

HARNESS = r'''// The test harness of runtime/native/common/save_layout.h (tests/test_save_layout_native.py).
// One question a line on stdin, its fields separated by tabs; one answer a line on stdout. Never shipped.
//   route <older>             OLDER|OWN|FAILED <tab> the path <tab> the link ("" none)
//   older <save> <kind>       the older path ("" when it fails)
//   remove <older>            removed
//   moved <routed>            moved (vf2_layout_moved: the copy the router passed over, once <routed> is gone)
//   olderof <path>            the older path of a place the router gave ("" when it does not fit)
//   note <link> <written>     the writer's log line
//   kinds                     <id> <tab> <folder> <tab> <extension>, one line each
//   aside <file> <name>       the DLLs' set-aside rename, vf2_long_MoveFileEx(file, name, 0): "moved", or "kept" <tab>
//                             Windows' error <tab> the line the DLL then logs (vf2_layout_aside_note)
//   asidenote <file> <error>  that line for this error number
//   file <path>               a file with one long place (vf2_layout_file): where it is; "" when the wide form disagrees
//   keeps <name>              1 when a slot's wipe leaves this short name alone (vf2_layout_wipe_keeps), else 0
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
        } else if (!lstrcmpA(field[0], "moved") && count == 2) {
            vf2_layout_moved(field[1]);
            printf("moved\n");
        } else if (!lstrcmpA(field[0], "olderof") && count == 2) {
            int ok = vf2_layout_older_of(field[1], out, sizeof(out));
            printf("%s\n", ok ? out : "");
        } else if (!lstrcmpA(field[0], "note") && count == 3) {
            char note[2 * VF2_LAYOUT_CAP + 64];
            printf("%s\n", vf2_layout_link_note(field[1], field[2], note, sizeof(note)));
        } else if (!lstrcmpA(field[0], "aside") && count == 3) {
            char note[VF2_LAYOUT_ASIDE_NOTE];
            if (vf2_long_MoveFileEx(field[1], field[2], 0)) {
                printf("moved\n");
            } else {
                DWORD error = GetLastError();
                printf("kept\t%lu\t%s\n", error, vf2_layout_aside_note(field[1], error, note, sizeof(note)));
            }
        } else if (!lstrcmpA(field[0], "asidenote") && count == 3) {
            char note[VF2_LAYOUT_ASIDE_NOTE];
            printf("%s\n", vf2_layout_aside_note(field[1], (DWORD)strtoul(field[2], 0, 10), note, sizeof(note)));
        } else if (!lstrcmpA(field[0], "file") && count == 2) {
            wchar_t wide[VF2_LAYOUT_CAP];
            char narrow[VF2_LAYOUT_CAP];
            lstrcpynA(out, field[1], sizeof(out));
            vf2_layout_file(out, sizeof(out));
            MultiByteToWideChar(CP_ACP, 0, field[1], -1, wide, VF2_LAYOUT_CAP);
            vf2_layout_file_w(wide, VF2_LAYOUT_CAP);
            WideCharToMultiByte(CP_ACP, 0, wide, -1, narrow, sizeof(narrow), 0, 0);
            printf("%s\n", lstrcmpA(out, narrow) ? "" : out);
        } else if (!lstrcmpA(field[0], "wide") && count == 2) {
            wchar_t wide[VF2_LAYOUT_CAP];                   // a path given as its UTF-16 letters' hex digits
            char narrow[VF2_LAYOUT_CAP];
            int n = 0;
            BOOL lost = FALSE;
            for (; n + 1 < VF2_LAYOUT_CAP && field[1][4 * n]; ++n) {
                char digits[5] = { field[1][4 * n], field[1][4 * n + 1], field[1][4 * n + 2], field[1][4 * n + 3], 0 };
                wide[n] = (wchar_t)strtoul(digits, 0, 16);
            }
            wide[n] = 0;
            vf2_layout_file_w(wide, VF2_LAYOUT_CAP);
            WideCharToMultiByte(CP_ACP, WC_NO_BEST_FIT_CHARS, wide, -1, narrow, sizeof(narrow), 0, &lost);
            printf("%s\n", lost ? "LOST" : narrow);
        } else if (!lstrcmpA(field[0], "keeps") && count == 2) {
            printf("%d\n", vf2_layout_wipe_keeps(field[1]));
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


HELPER_HARNESS = r'''// The test harness of save_layout.h's helper files (tests/test_save_layout_native.py). Never shipped.
// One question a line on stdin, its fields separated by tabs; one answer a line on stdout.
//   helper <path> <file's link> <suffix>   vf2_layout_helper: the helper's place <tab> the link ("" none)
//   temp <path> <file's link> <suffix>     vf2_layout_temp (a writer's: the older folders made when it is there)
//   note <link> <written>                  the writer's log line
#include "save_layout.h"
#include <stdio.h>

static char Line[4096];

int main() {
    while (fgets(Line, sizeof(Line), stdin)) {
        char *field[4] = {Line, 0, 0, 0};
        int count = 1;
        for (char *p = Line; *p; ++p) {
            if (*p == '\r' || *p == '\n') { *p = 0; break; }
            if (*p == '\t' && count < 4) { *p = 0; field[count++] = p + 1; }
        }
        char out[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM], link[VF2_LAYOUT_CAP + VF2_LAYOUT_HELPER_ROOM];
        if ((!lstrcmpA(field[0], "helper") || !lstrcmpA(field[0], "temp")) && count == 4) {
            int ok = !lstrcmpA(field[0], "temp")
                ? vf2_layout_temp(field[1], field[2], field[3], out, sizeof(out), link, sizeof(link))
                : vf2_layout_helper(field[1], field[2], field[3], out, sizeof(out), link, sizeof(link));
            printf("%s\t%s\n", ok ? out : "FAILED", ok ? link : "");
        } else if (!lstrcmpA(field[0], "note") && count == 3) {
            char note[2 * VF2_LAYOUT_CAP + 128];
            printf("%s\n", vf2_layout_link_note(field[1], field[2], note, sizeof(note)));
        } else {
            printf("?\n");
        }
        fflush(stdout);
    }
    return 0;
}
'''


LONG_HARNESS = r'''// The test harness of runtime/native/common/long_path.h (tests/test_save_layout_native.py). Never shipped.
// One question a line on stdin, its fields separated by tabs; one answer a line on stdout: "ok ..." or "error <n>".
//   form <path>                the long form (in the ANSI code page)
//   mkdir <path>               vf2_long_CreateDirectory
//   write <path> <text>        vf2_long_CreateFile (CREATE_ALWAYS), the text written
//   read <path>                vf2_long_CreateFile (OPEN_EXISTING): the text
//   append <path> <text>       vf2_long_CreateFile (FILE_APPEND_DATA, OPEN_ALWAYS)
//   move <from> <to> <flags>   vf2_long_MoveFileEx
//   attributes <path>          vf2_long_GetFileAttributes
//   find <path>                vf2_long_find: the attributes
//   delete <path>              vf2_long_DeleteFile
//   pathw <path>               vf2_long_path_w (the path made wide, as a wide caller built it)
//   why <error> <written> <size>   vf2_long_write_why
#include "long_path.h"
#include <stdio.h>
#include <stdlib.h>

static char Line[8192];

static void Answer(BOOL ok) {
    if (ok) printf("ok\n");
    else printf("error %lu\n", GetLastError());
}

int main() {
    while (fgets(Line, sizeof(Line), stdin)) {
        char *field[4] = {Line, 0, 0, 0};
        int count = 1;
        for (char *p = Line; *p; ++p) {
            if (*p == '\r' || *p == '\n') { *p = 0; break; }
            if (*p == '\t' && count < 4) { *p = 0; field[count++] = p + 1; }
        }
        if (!lstrcmpA(field[0], "form") && count == 2) {
            wchar_t wide[VF2_LONG_ROOM];
            char narrow[4 * VF2_LONG_ROOM];
            unsigned n = vf2_long_form(field[1], vf2_long_len(field[1]), wide, VF2_LONG_ROOM);
            if (!n) { printf("error 0\n"); }
            else {
                WideCharToMultiByte(CP_ACP, 0, wide, -1, narrow, sizeof(narrow), 0, 0);
                printf("ok %s\n", narrow);
            }
        } else if (!lstrcmpA(field[0], "mkdir") && count == 2) {
            Answer(vf2_long_CreateDirectory(field[1], 0));
        } else if ((!lstrcmpA(field[0], "write") || !lstrcmpA(field[0], "append")) && count == 3) {
            int append = !lstrcmpA(field[0], "append");
            HANDLE h = vf2_long_CreateFile(field[1], append ? FILE_APPEND_DATA : GENERIC_WRITE, 0, 0,
                                           append ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
            DWORD put = 0;
            if (h == INVALID_HANDLE_VALUE) { Answer(FALSE); continue; }
            BOOL ok = WriteFile(h, field[2], vf2_long_len(field[2]), &put, 0);
            CloseHandle(h);
            Answer(ok);
        } else if (!lstrcmpA(field[0], "read") && count == 2) {
            char data[256];
            DWORD got = 0;
            HANDLE h = vf2_long_CreateFile(field[1], GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING,
                                           FILE_ATTRIBUTE_NORMAL, 0);
            if (h == INVALID_HANDLE_VALUE) { Answer(FALSE); continue; }
            ReadFile(h, data, sizeof(data) - 1, &got, 0);
            CloseHandle(h);
            data[got] = 0;
            printf("ok %s\n", data);
        } else if (!lstrcmpA(field[0], "move") && count == 4) {
            Answer(vf2_long_MoveFileEx(field[1], field[2], (DWORD)atoi(field[3])));
        } else if (!lstrcmpA(field[0], "attributes") && count == 2) {
            DWORD a = vf2_long_GetFileAttributes(field[1]);
            if (a == INVALID_FILE_ATTRIBUTES) Answer(FALSE);
            else printf("ok %lu\n", a);
        } else if (!lstrcmpA(field[0], "find") && count == 2) {
            DWORD a = 0, tag = 0;
            FILETIME t;
            if (!vf2_long_find(field[1], &a, &t, &tag)) Answer(FALSE);
            else printf("ok %lu\n", a);
        } else if (!lstrcmpA(field[0], "delete") && count == 2) {
            Answer(vf2_long_DeleteFile(field[1]));
        } else if (!lstrcmpA(field[0], "pathw") && count == 2) {
            wchar_t wide[VF2_LONG_ROOM], out[VF2_LONG_ROOM];
            char narrow[4 * VF2_LONG_ROOM];
            MultiByteToWideChar(CP_ACP, 0, field[1], -1, wide, VF2_LONG_ROOM);
            if (!vf2_long_path_w(wide, out, VF2_LONG_ROOM)) { Answer(FALSE); continue; }
            WideCharToMultiByte(CP_ACP, 0, out, -1, narrow, sizeof(narrow), 0, 0);
            printf("ok %s\n", narrow);
        } else if (!lstrcmpA(field[0], "why") && count == 4) {
            char words[64];
            printf("ok %s\n", vf2_long_write_why(words, sizeof(words), (DWORD)atoi(field[1]), (DWORD)atoi(field[2]),
                                                  (DWORD)atoi(field[3])));
        } else {
            printf("?\n");
        }
        fflush(stdout);
    }
    return 0;
}
'''


def build_harness(tmp_path_factory, name: str, source: str):
    """`source` compiled with the header (/W4 /WX, the DLLs' warnings) into `name`.exe, answering on stdin."""
    if os.name != "nt" or not VCVARS or not Path(VCVARS).is_file():
        pytest.skip("VF2_VCVARS32 is not set to Visual Studio's vcvars32.bat")
    build = tmp_path_factory.mktemp(name)
    (build / f"{name}.cpp").write_text(source, encoding="ascii")
    (build / "build.bat").write_text(
        "@echo off\r\n"
        f'call "{VCVARS}" >nul || exit /b 1\r\n'
        f'cl /nologo /O2 /MT /EHsc /W4 /WX /I "{ROUTER.parent}" {name}.cpp '
        f"/Fe{name}.exe /link kernel32.lib || exit /b 1\r\n", encoding="ascii")
    r = subprocess.run(["cmd.exe", "/c", str(build / "build.bat")], cwd=build, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    exe = build / f"{name}.exe"

    def ask(*questions: str) -> list[str]:
        text = "".join(q + "\n" for q in questions).encode("mbcs")
        out = subprocess.run([str(exe)], input=text, capture_output=True, timeout=60)
        assert out.returncode == 0, out.stderr
        return out.stdout.decode("mbcs").splitlines()
    return ask


@pytest.fixture(scope="module")
def router(tmp_path_factory):
    """The header compiled into the harness, answering on stdin."""
    return build_harness(tmp_path_factory, "save_layout_harness", HARNESS)


@pytest.fixture(scope="module")
def helpers(tmp_path_factory):
    """The header compiled into the helper files' harness (vf2_layout_helper, vf2_layout_temp), answering on stdin."""
    return build_harness(tmp_path_factory, "save_layout_helpers", HELPER_HARNESS)


@pytest.fixture(scope="module")
def long_calls(tmp_path_factory):
    """runtime/native/common/long_path.h compiled into its harness, answering on stdin."""
    return build_harness(tmp_path_factory, "long_path_harness", LONG_HARNESS)


# ---- long_path.h: every DLL's file call on a save's path, past MAX_PATH too

def test_the_long_form_is_made_as_the_wipe_made_it(long_calls):
    """#781's LongPath, now shared: a drive path and a server's get the "\\\\?\\" prefix, "/" becomes "\\", no trailing
    "\\"; a path already in that form, or not a whole one, is kept as it is."""
    asked = ["C:\\Users\\A\\Documents\\LDW\\VF2\\", "C:/Users/A/x.dat", "\\\\server\\share\\LDW\\x.dat",
             "\\\\?\\C:\\already\\x.dat", "relative\\x.dat"]
    assert long_calls(*[f"form\t{p}" for p in asked]) == [
        "ok \\\\?\\C:\\Users\\A\\Documents\\LDW\\VF2", "ok \\\\?\\C:\\Users\\A\\x.dat",
        "ok \\\\?\\UNC\\server\\share\\LDW\\x.dat", "ok \\\\?\\C:\\already\\x.dat", "ok relative\\x.dat"]


def test_every_call_works_past_max_path(long_calls, tmp_path):
    """A folder past MAX_PATH (and a file in it past it): made, written, read, appended, replaced by a move with the
    writers' flags, looked at and removed, exactly as a short path is."""
    deep = tmp_path
    while len(str(deep)) < 300:
        deep = deep / ("f" * 40)
    folders = []
    at = deep
    while at != tmp_path:
        folders.insert(0, at)
        at = at.parent
    assert long_calls(*[f"mkdir\t{f}" for f in folders]) == ["ok"] * len(folders)
    assert lp.long_path(deep).is_dir()
    file, temp = deep / "Virtual Families 21.ldw.dat", deep / "Virtual Families 21.ldw.dat.tmp"
    assert long_calls(f"write\t{temp}\tnew", f"write\t{file}\told", f"move\t{temp}\t{file}\t9",
                      f"read\t{file}", f"append\t{file}\t+", f"read\t{file}") == ["ok", "ok", "ok", "ok new", "ok",
                                                                                   "ok new+"]
    assert not lp.long_path(temp).exists() and lp.long_path(file).read_bytes() == b"new+"
    said = long_calls(f"attributes\t{deep}", f"find\t{file}")[0].split()
    assert said[0] == "ok" and int(said[1]) & 16               # a folder; some disks add the archive bit
    assert long_calls(f"move\t{file}\t{deep / 'aside.dat'}\t0", f"delete\t{deep / 'aside.dat'}",
                      f"read\t{file}") == ["ok", "ok", "error 2"]
    assert long_calls(f"mkdir\t{deep}") == ["error 183"]                  # ERROR_ALREADY_EXISTS, as it is


def _near(tmp_path, length, tail):
    """A folder below tmp_path whose path plus `tail` is `length` characters."""
    room = length - len(str(tmp_path)) - 1 - len(tail)
    assert room > 10, room
    return tmp_path / ("p" * room)


@pytest.mark.parametrize("length", [250, 255, 259, 300])
def test_dot_dot_and_a_trailing_dot_are_resolved_as_the_ansi_call_resolves_them(long_calls, tmp_path, length):
    """The long form is taken literally, so it is made from the path's full form (GetFullPathNameW): a path of 248 to
    259 bytes (where the ANSI call took it) or longer, with "sub\\.." and a folder named with a trailing dot ("kept."),
    reaches the very file the ANSI call reaches ("kept\\Written.dat"). Before it the literal long form failed there
    (ERROR_INVALID_NAME 123, ERROR_PATH_NOT_FOUND 3)."""
    tail = "\\sub\\..\\kept.\\Written.dat"
    base = _near(tmp_path, length, tail)
    lp.long_path(base / "kept").mkdir(parents=True)
    asked = f"{base}{tail}"
    assert len(asked) == length and len(asked) >= 248
    assert long_calls(f"write\t{asked}\tdotted", f"read\t{asked}", f"attributes\t{asked}",
                      f"find\t{asked}") == ["ok", "ok dotted", "ok 32", "ok 32"]
    assert lp.long_path(base / "kept" / "Written.dat").read_bytes() == b"dotted"
    assert long_calls(f"move\t{asked}\t{base}\\sub\\..\\kept.\\Moved.dat\t9", f"delete\t{base}\\kept\\Moved.dat") == \
        ["ok", "ok"]
    assert not lp.long_path(base / "kept" / "Written.dat").exists()


def test_a_long_server_path_keeps_its_unc_form(long_calls):
    """A server's path is "\\\\?\\UNC\\server\\share\\...", its ".." resolved as well, at any length."""
    deep = "\\\\server\\share\\" + "\\".join(["q" * 40] * 6)
    assert long_calls(f"form\t{deep}\\sub\\..\\x.dat") == [f"ok \\\\?\\UNC{deep[1:]}\\x.dat"]


def test_a_wide_callers_path_is_unchanged_short_and_long_past_it(long_calls, tmp_path):
    """vf2_long_path_w (a wide caller, Custom Events' written file): shorter than 248 as it is; longer by its long form,
    from its full form."""
    short = f"{tmp_path}\\a\\..\\b.dat"
    assert long_calls(f"pathw\t{short}") == [f"ok {short}"]
    tail = "\\sub\\..\\kept.\\Written.dat"
    base = _near(tmp_path, 252, tail)
    assert long_calls(f"pathw\t{base}{tail}") == [f"ok \\\\?\\{base}\\kept\\Written.dat"]


def test_a_failed_write_says_its_error_or_its_short_write():
    """vf2_long_write_why: a Windows error as "Windows error <n>"; none (a short write) as "a short write, <n> of <m>
    bytes", never a stale error left from an earlier call."""
    text = (NATIVE / "common" / "long_path.h").read_text(encoding="utf-8")
    body = re.search(r"static __inline BOOL vf2_long_write_all\(.*?\n}\n", text, re.S).group(0)
    assert body.index("*error = GetLastError(); return FALSE; }") < body.index("if (*written != size) return FALSE;")


def test_the_write_failure_words(long_calls):
    assert long_calls("why\t112\t0\t100", "why\t0\t37\t100") == ["ok Windows error 112",
                                                                     "ok a short write, 37 of 100 bytes"]


ANSI_FILE_CALL = re.compile(r"\b(CreateFileA|MoveFileExA|MoveFileA|GetFileAttributesA|GetFileAttributesExA|DeleteFileA|"
                            r"CreateDirectoryA|RemoveDirectoryA|FindFirstFileA|SetFileAttributesA|CopyFileA|ReplaceFileA)\s*\(")


def test_no_dll_makes_an_ansi_file_call_but_the_one_helper():
    """Every DLL's file call on a save's path goes by runtime/native/common/long_path.h (vf2_long_*): past MAX_PATH
    (a deep save folder) by its long form, as the Start Over wipe has since #781. Only the helper itself (its short
    path is the ANSI call unchanged) and the test harnesses (test programs, never shipped) call an ANSI file function;
    a DLL that called one again would silently lose its file past 260 characters."""
    sources = [p for p in NATIVE.rglob("*") if p.suffix in (".c", ".cpp", ".h", ".inc") and p.is_file()]
    assert len(sources) > 50
    found = []
    for p in sources:
        rel = p.relative_to(NATIVE).as_posix()
        if rel == "common/long_path.h" or "harness" in p.name:
            continue
        for k, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            code = line.split("//", 1)[0]
            if ANSI_FILE_CALL.search(code):
                found.append(f"{rel}:{k}: {line.strip()}")
    assert not found, "\n".join(found)


def test_a_short_path_is_the_ansi_call_unchanged(long_calls, tmp_path):
    """Below VF2_LONG_FROM the same ANSI call as before, with the same answers (an error stays that error)."""
    file = tmp_path / "x.dat"
    assert long_calls(f"write\t{file}\tshort", f"read\t{file}", f"delete\t{file}", f"delete\t{file}",
                      f"read\t{tmp_path / 'none' / 'x.dat'}") == ["ok", "ok short", "ok", "error 2", "error 3"]
    text = (NATIVE / "common" / "long_path.h").read_text(encoding="utf-8")
    short = "if (vf2_long_short(path)) return "
    for call, line in (("vf2_long_CreateFile", short + "CreateFileA(path, access, share, sa, disposition, flags, model);"),
                       ("vf2_long_MoveFileEx",
                        "if (vf2_long_short(from) && vf2_long_short(to)) return MoveFileExA(from, to, flags);"),
                       ("vf2_long_DeleteFile", short + "DeleteFileA(path);"),
                       ("vf2_long_GetFileAttributes", short + "GetFileAttributesA(path);"),
                       ("vf2_long_CreateDirectory", short + "CreateDirectoryA(path, sa);")):
        body = re.search(rf"static __inline \w+ {call}\(.*?\n}}\n", text, re.S)
        assert body and line in body.group(0), call
    assert "#define VF2_LONG_FROM 248 " in text


def test_a_non_ascii_save_folder_past_max_path(long_calls, tmp_path):
    """The game's paths are in the ANSI code page (cp1252 here): a save folder named with é is converted as the ANSI
    call converts it (CP_ACP), so the file lands in that very folder."""
    name = "Zoë Ångström"
    try:
        name.encode("mbcs", "strict")
    except UnicodeEncodeError:
        pytest.skip("this code page has no é")
    deep = tmp_path / name / ("d" * (280 - len(str(tmp_path / name))))
    lp.long_path(deep).mkdir(parents=True)
    file = deep / "Virtual Families 21.ldw.dat"
    assert long_calls(f"write\t{file}\tzoë", f"read\t{file}") == ["ok", "ok zoë"]
    assert lp.long_path(file).read_bytes() == "zoë".encode("mbcs")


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
    """The native answer for `old`, checked against vf2_save_layout.route (and, for the link, the one log_written
    names: the first on the way to the file's own place, else a helper file's own place that is itself a link, at
    any length): (OLDER or OWN, the link)."""
    where, path, link = (router(f"route\t{old}")[0].split("\t") + ["", ""])[:3]
    python = layout.route(old)
    assert Path(path) == python, (where, path, python)
    assert where == ("OLDER" if python == old else "OWN")
    own = layout.per_save_place(old)
    unit = own.with_name(layout._unit_name(old.name, layout.KINDS[own.parent.name])) if own is not None else None
    expected = layout._link_at(own, unit) if own is not None else None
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


def test_the_older_path_of_a_routed_place(router, tmp_path):
    old, new = old_children(tmp_path, 23), new_children(tmp_path, 3, 23)
    assert router(f"olderof\t{new}", f"olderof\t{old}") == [str(old), str(old)]
    other = tmp_path / OWN / "Save 3" / "Notes" / "Children" / old.name        # not a save's own Data folder
    assert router(f"olderof\t{other}") == [str(other)]


def test_a_rotated_file_leaves_no_earlier_copy_behind(router, tmp_path, junction):
    """Codex, #775: both places have the file and the writer rotates the one the router chose (to the backup, or sets
    it aside) and writes none in its place: the other place's earlier copy is removed (vf2_layout_moved), so the next
    load never reads it back as this save's. Nothing while the file is still there, and never through a link."""
    elsewhere = tmp_path / "rotated"
    elsewhere.mkdir()
    old = put(old_children(tmp_path), b"older", written_ns=T1)
    new = put(new_children(tmp_path), b"own", written_ns=T2)
    assert agree(router, old)[0] == "OWN"
    assert router(f"moved\t{new}") == ["moved"]                      # still there: nothing is removed
    assert lp.long_path(old).read_bytes() == b"older" and lp.long_path(new).read_bytes() == b"own"
    os.replace(lp.long_path(new), elsewhere / "a")
    assert agree(router, old)[0] == "OLDER"                          # what the next load would read: the earlier copy
    assert router(f"moved\t{new}") == ["moved"]
    assert not lp.long_path(old).exists() and (elsewhere / "a").read_bytes() == b"own"
    # the other way round: the older place was written last
    put(old, b"older", written_ns=T3)
    put(new, b"own", written_ns=T1)
    assert agree(router, old)[0] == "OLDER"
    os.replace(lp.long_path(old), elsewhere / "b")
    assert router(f"moved\t{old}") == ["moved"]
    assert not lp.long_path(new).exists()
    # a tie: the save's own wins, and the older copy goes once it is rotated
    put(old, b"older", written_ns=T2)
    put(new, b"own", written_ns=T2)
    os.replace(lp.long_path(new), elsewhere / "c")
    assert router(f"moved\t{new}") == ["moved"] and not lp.long_path(old).exists()
    # nothing else there: nothing happens
    assert router(f"moved\t{new}", f"moved\t{old}") == ["moved", "moved"]
    # a link on the way to the save's own place: the file behind it is never touched
    behind = put(tmp_path / "Outside" / new.name, b"behind")
    lp.long_path(new.parent).rmdir()
    junction(new.parent, behind.parent)
    assert router(f"moved\t{old}") == ["moved"]
    assert lp.long_path(behind).read_bytes() == b"behind"


def test_a_folder_in_the_other_place_is_never_removed(router, tmp_path):
    old = put(old_children(tmp_path), b"older", written_ns=T3)
    new = new_children(tmp_path)
    lp.long_path(new).mkdir(parents=True)                             # a folder with the file's name
    assert router(f"moved\t{old}") == ["moved"]                     # the older place is still there: nothing
    os.remove(lp.long_path(old))
    assert router(f"moved\t{old}") == ["moved"]
    assert lp.long_path(new).is_dir()


# The writers that rotate their file with the game's save (or set it aside) and may then write none: each tells the
# router it moved them (vf2_layout_moved), the file and its backup's.
ROTATORS = {
    "b200kids/b200kids.cpp": ("path", "backup"),
    "b200outfits/b200outfits.cpp": ("path", "backup"),
    "b200skin/b200skin.cpp": ("path", "backup"),
    "b200slots/b200slots.cpp": ("path", "backup"),
    "b200layers/b200layers.cpp": ("path", "backup"),
    "b200revive/b200revive.cpp": ("side", "prevSide"),
}


def test_every_rotating_writer_leaves_no_earlier_copy_behind():
    for relative, names in ROTATORS.items():
        code = "\n".join(line for _n, line in code_lines((NATIVE / relative).read_text(encoding="utf-8")))
        for name in names:
            assert f"vf2_layout_moved({name});" in code, (relative, name)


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


# ---- a helper file whose own place in the save's own folder is itself a link (vf2_save_layout._link_at)
SUFFIXES = (".tmp", ".new", ".revive-tmp")


def plus(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def make_link(how: str, link: Path, tmp_path: Path, junction) -> Path:
    """`link` made a REAL junction (to a folder outside) or a symbolic link (to a file outside; skipped without the
    privilege)."""
    if how == "junction":
        return junction(link, tmp_path / "Outside")
    outside = put(tmp_path / "Outside.dat")
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(outside, link)
    except OSError as exc:
        pytest.skip(f"a symbolic link cannot be made here: {exc}")
    assert lp.is_link(link)
    return link


def helper_place(helpers, command: str, path: Path, suffix: str, file_link: str = "") -> tuple[str, str]:
    """vf2_layout_helper or vf2_layout_temp: (the helper's place, the link for its line, "" none)."""
    (line,) = helpers(f"{command}\t{path}\t{file_link}\t{suffix}")
    place, link = line.split("\t")
    assert place != "FAILED"
    return place, link


@pytest.mark.parametrize("suffix", SUFFIXES)
@pytest.mark.parametrize("how", ["junction", "symbolic-link"])
def test_a_helper_file_that_is_a_link_is_never_used(router, helpers, tmp_path, junction, how, suffix):
    """The file is ordinary and routed to the save's own place, but its helper there (".tmp", ".new", ".revive-tmp")
    is a REAL link: the native router gives the helper's older place (Python's route of the helper), never anything
    through the link, and names the link, and the writer's line is log_written's of the helper, word for word. The
    file itself still routes to the save's own place, as Python's does."""
    save = tmp_path / "save"
    put(new_children(save), written_ns=T3)
    old = put(old_children(save), written_ns=T1)
    link = make_link(how, plus(new_children(save), suffix), tmp_path, junction)
    assert agree(router, old) == ("OWN", "")                                    # the file: the save's own place
    assert agree(router, plus(old, suffix)) == ("OLDER", str(link))             # its helper: the older place
    (line,) = router(f"note\t{link}\t{plus(old, suffix)}")
    assert line == layout.log_written(plus(old, suffix))
    assert line == (f"A link (a junction or a symbolic link) was found at {link.relative_to(save)}, so Virtual "
                    f"Families 21.ldw.dat{suffix} was written in the older place, {DATA}\\Children, instead.")
    assert layout.log_written(old) is None                                      # the file's own way has no link
    for command in ("helper", "temp"):                                          # from the path the writer writes
        assert helper_place(helpers, command, new_children(save), suffix) == (str(plus(old, suffix)), str(link))
    (note,) = helpers(f"note\t{link}\t{plus(old, suffix)}")
    assert note == line


def test_a_helper_file_that_is_a_link_beside_a_file_only_in_the_older_place(router, helpers, tmp_path, junction):
    """Only the older place has the file (the save's own kind folder is there): the helper is beside it in the older
    place either way, but a link at its own place is still named and logged, as log_written does."""
    save = tmp_path / "save"
    old = put(old_children(save))
    link = junction(plus(new_children(save), ".tmp"), tmp_path / "Outside")
    assert agree(router, old) == ("OLDER", "")
    assert agree(router, plus(old, ".tmp")) == ("OLDER", str(link))
    assert helper_place(helpers, "temp", old, ".tmp") == (str(plus(old, ".tmp")), str(link))
    (line,) = router(f"note\t{link}\t{plus(old, '.tmp')}")
    assert line == layout.log_written(plus(old, ".tmp"))


def test_a_writers_temporary_file_is_never_written_through_a_link(helpers, tmp_path, junction):
    """vf2_layout_temp works from the path the writer writes (no new answer of the router): the file is in the save's
    own place (the older layout never made), its ".tmp" there is a junction: the temporary file's place is the older
    one, whose two folders are made for it, nothing is made behind the link, and the link is named."""
    save = tmp_path / "save"
    new = put(new_children(save))
    link = junction(plus(new, ".tmp"), tmp_path / "Outside")
    assert not (save / DATA).exists()
    assert helper_place(helpers, "helper", new, ".tmp") == (str(plus(old_children(save), ".tmp")), str(link))
    assert not (save / DATA).exists()                                           # vf2_layout_helper makes nothing
    assert helper_place(helpers, "temp", new, ".tmp") == (str(plus(old_children(save), ".tmp")), str(link))
    assert (save / DATA / "Children").is_dir() and not any((save / DATA / "Children").iterdir())
    assert not any((tmp_path / "Outside").iterdir())
    assert layout.route(plus(old_children(save), ".tmp")) == plus(old_children(save), ".tmp")


@pytest.mark.parametrize("older_ns, own_ns", [(T2, T1), (T1, T2), (None, T1), (T1, None)],
                         ids=["older-written-last", "own-written-last", "only-own", "only-older"])
def test_a_helper_file_goes_where_its_file_goes(router, helpers, tmp_path, older_ns, own_ns):
    """No link: the helper is beside the file, wherever the router puts it, as the Python router says, and no line."""
    if older_ns is not None:
        put(old_children(tmp_path), written_ns=older_ns)
    if own_ns is not None:
        put(new_children(tmp_path), written_ns=own_ns)
    old = old_children(tmp_path)
    agree(router, old)
    routed = layout.route(old)
    for suffix in SUFFIXES:
        assert agree(router, plus(old, suffix)) == ("OLDER" if routed == old else "OWN", "")
        for command in ("helper", "temp"):
            assert helper_place(helpers, command, routed, suffix) == (str(plus(routed, suffix)), "")
            assert Path(helper_place(helpers, command, routed, suffix)[0]) == layout.route(plus(old, suffix))


def test_a_link_on_the_files_way_is_the_helpers_too(router, helpers, tmp_path, junction):
    """A link on the way to the file's own place (its kind folder): the file and its helper are in the older place, the
    helper's line names the file's link (Python's _link_at: the file's first); a writer that logs the file's line
    (vf2_layout_temp with the file's link) puts the helper beside it and logs no second line."""
    save = tmp_path / "save"
    link = junction(new_children(save).parent, tmp_path / "Outside")
    old = old_children(save)
    assert agree(router, old) == ("OLDER", str(link))
    assert agree(router, plus(old, ".tmp")) == ("OLDER", str(link))
    assert helper_place(helpers, "helper", old, ".tmp", str(link)) == (str(plus(old, ".tmp")), str(link))
    (line,) = router(f"note\t{link}\t{plus(old, '.tmp')}")
    assert line == layout.log_written(plus(old, ".tmp"))
    assert helper_place(helpers, "temp", old, ".tmp", str(link)) == (str(plus(old, ".tmp")), "")


@pytest.mark.parametrize("where", ["at-save-1", "at-the-helper"])
def test_a_link_past_max_path_is_still_found(router, helpers, tmp_path, junction, where):
    """A save folder so deep that the save's own place, and the link on the way to it, are past MAX_PATH: the router
    still looks at it (FindFirstFile by its long form, runtime/native/common/long_path.h), as Python's _link_at does,
    and names the same link; the older place it answers is past MAX_PATH too, and is the one Python's route gives."""
    save = tmp_path / ("d" * (230 - len(str(tmp_path))))
    assert len(str(save / OWN / "Save 1")) > 260
    old = put(old_children(save))
    assert len(str(old)) > 260
    if where == "at-save-1":
        link = junction(save / OWN / "Save 1", tmp_path / "Outside")
        (link / "Data" / "Children").mkdir(parents=True)
        file_link = str(link)
    else:
        put(new_children(save), written_ns=T3)
        link = junction(plus(new_children(save), ".tmp"), tmp_path / "Outside")
        file_link = ""
    assert agree(router, old) == ("OLDER", file_link)
    assert agree(router, plus(old, ".tmp")) == ("OLDER", str(link))
    assert helper_place(helpers, "helper", old, ".tmp", file_link) == (str(plus(old, ".tmp")), str(link))


def test_a_deep_save_folders_file_is_removed_and_its_earlier_copy_too(router, tmp_path):
    """The older place past MAX_PATH: vf2_layout_remove takes the file away (before long_path.h, DeleteFileA failed
    there and the Time Skip that was over stayed, to be read back at the next load), and vf2_layout_moved finds a
    rotated file gone."""
    save = tmp_path / ("d" * (240 - len(str(tmp_path))))
    old = put(old_children(save, 3), b"older")
    assert len(str(old)) > 260
    assert router(f"remove\t{old}") == ["removed"]
    assert not lp.long_path(old).exists()
    put(old, b"older")
    assert agree(router, old)[0] == "OLDER"
    assert router(f"moved\t{old}") == ["moved"]                         # still there: kept
    assert lp.long_path(old).read_bytes() == b"older"


def test_a_writers_temporary_file_past_max_path_gets_its_folders(helpers, tmp_path, junction):
    """vf2_layout_temp in a deep save folder: the temporary file's own place in the save's own folder is a link, so the
    older layout's two folders are made for it, past MAX_PATH (CreateDirectory by the long form)."""
    save = tmp_path / ("d" * (215 - len(str(tmp_path))))
    new = put(new_children(save))
    link = junction(plus(new, ".tmp"), tmp_path / "Outside")
    assert len(str(save / DATA / "Children")) > 248
    assert helper_place(helpers, "temp", new, ".tmp") == (str(plus(old_children(save), ".tmp")), str(link))
    assert lp.long_path(save / DATA / "Children").is_dir()
    assert not any((tmp_path / "Outside").iterdir())


@pytest.mark.parametrize("where", ["at-save-1", "at-the-helper"])
def test_a_link_on_the_way_to_a_place_too_long_is_still_logged(router, helpers, tmp_path, junction, where):
    """The save's own place is too long by one (never used: the older place), but a link is on the way to it, at
    Save 1 or at the helper file's own place: Python's log_written looks at links only, whatever the length, so the
    native router still names the link and its writer logs the very same line, for the file and for its helper."""
    room = layout.MAX_PATH - layout.HELPER_ROOM - len(str(new_children(tmp_path))) - 1
    save = tmp_path / ("d" * room)
    new = new_children(save)
    assert not layout._fits(new) and layout._fits(new.with_name(new.name[:-1]))
    old = put(old_children(save))
    if where == "at-save-1":
        link = junction(save / OWN / "Save 1", tmp_path / "Outside")
        (link / "Data" / "Children").mkdir(parents=True)
        file_link = str(link)
    else:
        put(new, written_ns=T3)
        link = junction(plus(new, ".tmp"), tmp_path / "Outside")
        file_link = ""
    assert agree(router, old) == ("OLDER", file_link)
    assert agree(router, plus(old, ".tmp")) == ("OLDER", str(link))
    for written in (old, plus(old, ".tmp")):
        expected = layout.log_written(written)
        if expected is not None:
            (line,) = router(f"note\t{link}\t{written}")
            assert line == expected
    assert (layout.log_written(old) is None) == (where == "at-the-helper")
    assert helper_place(helpers, "helper", old, ".tmp", file_link) == (str(plus(old, ".tmp")), str(link))


# ---------------------------------------------------------------- a set-aside that fails (the main PC's ruling)
# Windows' own English words for the errors a rename beside the file gives (save_layout.h vf2_layout_error_words).
WORDS = {
    2: "The system cannot find the file specified",
    3: "The system cannot find the path specified",
    5: "Access is denied",
    19: "The media is write protected",
    21: "The device is not ready",
    32: "The process cannot access the file because it is being used by another process",
    33: "The process cannot access the file because another process has locked a portion of the file",
    80: "The file exists",
    123: "The filename, directory name, or volume label syntax is incorrect",
    161: "The specified path is invalid",
    183: "Cannot create a file when that file already exists",
    206: "The filename or extension is too long",
}


def aside_note(path: Path, error: int, words: str | None = None) -> str:
    return (f"The unreadable file {path} could not be set aside (Windows error {error}: "
            f"{WORDS[error] if words is None else words}), so it was kept where it is.")


def damaged_file(tmp_path: Path) -> tuple[Path, bytes]:
    data = b"VF2KIDS damaged \x00\xff" * 7
    return put(old_children(tmp_path / "save"), data), data


def aside_name(file: Path, k: int = 1) -> Path:
    return file.with_name(file.name[:-len(".dat")] + f".unreadable-{k}.dat")


def test_a_set_aside_of_a_file_another_program_holds_is_logged_and_kept(router, tmp_path):
    """A REAL failing rename: another program holds the unreadable file open (no FILE_SHARE_DELETE), so the DLLs'
    vf2_long_MoveFileEx(file, "<name>.unreadable-1.dat", 0) fails. The line names the file, Windows' error 32 and its words,
    and says it was kept where it is; the file is still there, byte for byte, and nothing was made beside it."""
    file, data = damaged_file(tmp_path)
    with open(file, "rb"):
        (answer,) = router(f"aside\t{file}\t{aside_name(file)}")
    assert answer.split("\t") == ["kept", "32", aside_note(file, 32)]
    assert file.read_bytes() == data and not aside_name(file).exists()


@pytest.mark.parametrize("what", ["folder", "read-only file", "junction"])
def test_a_set_aside_name_that_is_taken_is_never_written_over_or_through(router, tmp_path, junction, what):
    """A folder, a read-only file or a junction (to a folder outside) already at "<name>.unreadable-1.dat": the
    rename refuses (Windows error 183: the DLLs then try the next number), its line names it, the file stays where it
    was, byte for byte, and nothing was written over the name or through the link."""
    file, data = damaged_file(tmp_path)
    name = aside_name(file)
    outside = tmp_path / "Outside"
    if what == "folder":
        name.mkdir()
    elif what == "read-only file":
        name.write_bytes(b"kept")
        os.chmod(name, 0o444)
    else:
        junction(name, outside)
    try:
        (answer,) = router(f"aside\t{file}\t{name}")
        assert answer.split("\t") == ["kept", "183", aside_note(file, 183)]
        assert file.read_bytes() == data
        if what == "folder":
            assert name.is_dir() and not any(name.iterdir())
        elif what == "read-only file":
            assert name.read_bytes() == b"kept"
        else:
            assert lp.is_link(name) and not any(outside.iterdir())
    finally:
        if what == "read-only file":
            os.chmod(name, 0o666)


def test_a_set_aside_that_works_says_nothing(router, tmp_path):
    file, data = damaged_file(tmp_path)
    assert router(f"aside\t{file}\t{aside_name(file)}") == ["moved"]
    assert aside_name(file).read_bytes() == data and not file.exists()


def test_a_set_aside_in_a_save_folder_past_max_path(router, tmp_path):
    """The set-aside goes by long_path.h (vf2_long_MoveFileEx) as every other call on a save's file: in a save folder
    past MAX_PATH it moves the file beside itself; held open there, it logs the whole path and keeps the file."""
    deep = tmp_path
    while len(str(deep)) < 300:
        deep = deep / ("f" * 40)
    lp.long_path(deep).mkdir(parents=True)
    file, data = deep / "Virtual Families 21.ldw.dat", b"VF2KIDS damaged \x00\xff" * 7
    lp.long_path(file).write_bytes(data)
    with open(lp.long_path(file), "rb"):
        (answer,) = router(f"aside\t{file}\t{aside_name(file)}")
    assert answer.split("\t") == ["kept", "32", aside_note(file, 32)]
    assert lp.long_path(file).read_bytes() == data and not lp.long_path(aside_name(file)).exists()
    assert router(f"aside\t{file}\t{aside_name(file)}") == ["moved"]
    assert lp.long_path(aside_name(file)).read_bytes() == data and not lp.long_path(file).exists()


def test_the_error_words_are_windows_own(router, tmp_path):
    """The router's table is Windows' own English words (FormatMessage), without the final period; an error not in
    it gets FormatMessage's words."""
    import ctypes
    if ctypes.FormatError(5) != "Access is denied.":
        pytest.skip("Windows here does not give its error words in English")
    file = tmp_path / "Virtual Families 21.ldw.dat"
    for error, words in WORDS.items():
        assert words == ctypes.FormatError(error).rstrip(". ")
        assert router(f"asidenote\t{file}\t{error}") == [aside_note(file, error)]
    other = 1224                    # not in the table: a user-mapped section
    assert router(f"asidenote\t{file}\t{other}") == [aside_note(file, other, ctypes.FormatError(other).rstrip(". "))]


@pytest.mark.parametrize("name", ["mail.dat", "Written Events.dat"])
def test_a_save_folder_with_letters_the_ansi_code_page_lacks_uses_its_short_names_too(router, tmp_path, name):
    """Codex on #820: the wide path has no ANSI spelling then, so it is routed by the save folder's 8.3 name."""
    import ctypes
    save = tmp_path / "Family \u0416\u5bb6\u65cf" / "LDW" / "Virtual Families 2"
    save.mkdir(parents=True)
    room = ctypes.create_unicode_buffer(400)
    ctypes.windll.kernel32.GetShortPathNameW(str(save), room, 400)
    if not room.value.isascii():
        pytest.skip("this drive keeps no 8.3 names")
    long = save / "Virtual Families 2 Patcher Data" / "Custom Events" / name
    short = save / "Patcher" / "Events" / {"mail.dat": "mail.dat", "Written Events.dat": "Written.dat"}[name]
    question = "wide\t" + "".join(f"{ord(c):04x}" for c in str(long))
    long.parent.mkdir(parents=True)
    long.write_bytes(b"long")
    assert Path(router(question)[0]).read_bytes() == b"long"           # still at its longer place
    short.parent.mkdir(parents=True)
    long.rename(short)
    short.write_bytes(b"short")
    assert Path(router(question)[0]).read_bytes() == b"short"          # moved: found there
