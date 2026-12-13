"""The shared both-scroll-bars helper (scroll_both.py): the Virtual Villagers Fun Patcher's, copied byte for byte (the
owner, 2026-12-12: every window shows a horizontal and a vertical scroll bar, always, grayed when nothing overflows).
Both copies (src/ and the shipped work/) match the record in data/scroll_both_source.json, keep their bytes (no line
ending conversion), and ship with the patcher."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads((ROOT / "data" / "scroll_both_source.json").read_text(encoding="utf-8"))


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_each_copy_is_the_virtual_villagers_copy_byte_for_byte():
    assert sorted(RECORD["files"]) == ["src/scroll_both.py", "work/scroll_both.py"]
    for path, pins in RECORD["files"].items():
        data = (ROOT / path).read_bytes()
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], path
        assert _git_blob(data) == pins["git_blob"], path
        assert b"\r\n" not in data, f"{path}: its line endings were converted"
    assert re.fullmatch(r"[0-9a-f]{40}", RECORD["source_commit"])
    assert RECORD["source_repository"] == "Lorsieab2/Virtual-Villagers-Fun-Patcher"
    assert RECORD["source_path"] == "src/scroll_both.py"


def test_git_keeps_the_copies_bytes():
    rules = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    for path in RECORD["files"]:
        assert f"{path} -text" in rules, path


def test_the_patcher_ships_it():
    sys.path.append(str(ROOT / "work"))             # after src/: the exporter and verifier live only in work/
    import export_offline_patch_bundle as exporter
    import verify_offline_bundle_zip as verifier
    assert "scroll_both.py" in exporter.GUI_TOOL_FILES
    assert "scroll_both.py" in verifier.REQUIRED_RUNNERS
