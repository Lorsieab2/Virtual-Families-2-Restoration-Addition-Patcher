"""Both scroll bars on every Windows dialog the B200 companion DLLs make inside the game (the owner, 2026-12-12: "I
hope all windows that use the windows dialogs have scroll bars, horizontal and vertical too. regardless if they need
it").

* runtime/native/shared/scroll_both.h is the Virtual Villagers patcher's native/shared/scroll_both.h byte for byte,
  as data/scroll_both_native_source.json records it (never edited here);
* every dialog procedure a DLL under runtime/native hands DialogBoxIndirectParamW calls scroll_both_attach at
  WM_INITDIALOG, and every DLL that makes a dialog includes the header;
* the one dialog made outside the DLLs, Pick an Event's, is compiled into the executable itself (work/
  patch_mobile_furniture_pack.py: no <windows.h>, every user32 call looked up by name), so it attaches the
  generator's port of the header (VF2SbAttach; tests/test_b200_pick_event_scroll_bars.py pins it to the header).

Plain MessageBoxes and the game's own popups are not dialogs of ours. With Visual Studio the DLLs are built by
their own build scripts (tests/test_b200_*.py), so a header that no longer compiles fails there."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "runtime" / "native"
HEADER = NATIVE / "shared" / "scroll_both.h"
RECORD = json.loads((ROOT / "data" / "scroll_both_native_source.json").read_text(encoding="utf-8"))
INCLUDE = '#include "../shared/scroll_both.h"'


def _sources():
    return {p: p.read_text(encoding="utf-8", errors="replace") for p in sorted(NATIVE.rglob("*"))
            if p.suffix in (".cpp", ".c", ".inc", ".h") and p.parent.name != "shared"}


def _args(text, start):
    """The top-level arguments of the call whose '(' is at text[start]."""
    depth, args, cur = 0, [], ""
    for ch in text[start:]:
        if ch == "(":
            depth += 1
            if depth == 1:
                continue
        elif ch == ")":
            depth -= 1
            if depth == 0:
                args.append(cur.strip())
                return args
        elif ch == "," and depth == 1:
            args.append(cur.strip())
            cur = ""
            continue
        cur += ch
    return args


def _dialog_calls(sources):
    found = []
    for path, text in sources.items():
        for m in re.finditer(r"\bDialogBoxIndirectParamW\s*\(", text):
            args = _args(text, m.end() - 1)
            found.append((path, args[3]))
    return found


def _proc_body(text, name):
    m = re.search(r"CALLBACK\s+" + re.escape(name) + r"\s*\(\s*HWND\s+(\w+)[^)]*\)\s*\{", text)
    if not m:
        return None, None
    depth, i = 1, m.end()
    while depth and i < len(text):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return m.group(1), text[m.end():i]


def _dll_sources(sources, path):
    """Every source file of the DLL folder `path` lies in."""
    return {p: t for p, t in sources.items() if p.parent == path.parent}


def _attaches(sources, path, name):
    for text in _dll_sources(sources, path).values():
        hwnd, body = _proc_body(text, name)
        if body is None:
            continue
        init = re.search(r"(?:case WM_INITDIALOG\b|if \(msg == WM_INITDIALOG\) \{)(.*?)(?:\n    case |\n    \}|\Z)",
                         body, re.S)
        return bool(init) and f"scroll_both_attach({hwnd});" in init.group(1)
    raise AssertionError(f"{path.name}: {name} not found")


def test_the_header_is_vvs_byte_for_byte():
    data = HEADER.read_bytes()
    entry = RECORD["files"]["scroll_both.h"]
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["folder"] == "runtime/native/shared"
    assert hashlib.sha256(data).hexdigest() == entry["sha256"]
    assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == entry["git_blob"]
    assert b"\r\n" not in data
    assert "runtime/native/shared/scroll_both.h -text" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_every_dialog_attaches_both_scroll_bars():
    sources = _sources()
    calls = _dialog_calls(sources)
    # 15 calls today in four DLLs (Custom Events, Story / Cheat Upgrades, Time Controls, Details Screen Upgrades)
    assert len(calls) >= 15, calls
    missing = [f"{p.relative_to(NATIVE).as_posix()}: {name}" for p, name in calls if not _attaches(sources, p, name)]
    assert not missing, "dialogs without scroll_both_attach at WM_INITDIALOG:\n" + "\n".join(missing)


def test_every_dll_that_makes_a_dialog_includes_the_header_once():
    sources = _sources()
    folders = {p.parent for p, _ in _dialog_calls(sources)}
    assert {f.name for f in folders} >= {"b200customevents", "b200story", "b200time", "b200upgrades"}
    for folder in folders:
        main = folder / f"{folder.name}.cpp"
        text = sources[main]
        assert text.count(INCLUDE) == 1, main.name
        assert text.index(INCLUDE) > text.index("#include <windows.h>"), main.name


def test_no_dialog_is_made_another_way_in_the_dlls():
    for path, text in _sources().items():
        assert not re.search(r"\bCreateDialog\w*\s*\(", text), path.name
        assert not re.search(r"\bDialogBox(?:Param)?[AW]?\s*\(", text), path.name


def test_the_executables_own_dialog_attaches_the_port():
    # Pick an Event's dialog is the executable's own (no <windows.h>): it attaches the generator's port of the header
    # (tests/test_b200_pick_event_scroll_bars.py compares the two message by message)
    found = []
    for path in sorted((ROOT / "work").glob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        found += [path.name for _ in re.finditer(r"\.DialogBoxIndirectParamW\s*\(", text)]
    assert found == ["patch_mobile_furniture_pack.py"], found
    gen = (ROOT / "work" / "patch_mobile_furniture_pack.py").read_text(encoding="utf-8")
    proc = gen[gen.index("static int __stdcall VF2PickDialogProc("):]
    init = proc[proc.index("if (msg == 0x0110) {"):proc.index("if (msg == 0x0111) {")]
    assert "VF2SbAttach(dlg);" in init
