"""The record of the scanned translations: translations/manifest.json, which Download from GitHub... trusts.

    python -I scripts/translation_record.py
    python -I scripts/translation_record.py stage <work folder>

Run by .github/workflows/translation-record.yml on the default branch's own checkout (every push to main that
changes translations/, and a manual run), and by translations.yml's accept job. The Virtual Villagers Fun Patcher's
record (scripts/translation_submissions.py record and stage, .github/workflows/translation-record.yml), with the
same format:

* Every translations/*.tsv is checked as data with scripts/validate_translation.py (pre_check and check_file: the
  shape, the format, keys, placeholders, choices, the name and credit, no email address).
* A file already recorded clean with the same SHA-256 keeps its entry; every other file is scanned with
  VirusTotal (scripts/virustotal_scan.py, failing closed: flagged, not scanned or a missing VT_API_KEY leaves it
  out).
* translations/manifest.json is rewritten: {"about": ..., "files": {"<name>.tsv": {"sha256", "scanned",
  "verdict": "clean", "engines", "game", "language", "code", "translator", "test", "changed"}}}. Only clean,
  valid files are in it; a file left out is named in the run's log and summary, and the run then fails.
* A file already recorded clean with the same SHA-256 keeps its recorded last change ("changed"), and a file not
  yet committed is dated by the scan, so a manifest regenerated before a merge (the accept job keeps it as a
  download; nothing is pushed) is still current after the merge.

stage (translations.yml's accept job, after both checks passed): the files scripts/translation_pr_files.py fetched
into <work folder> are written into the default branch's checkout at their own translations/<code>.tsv paths
(checked against the validator's PATH_RE again; a removed file, and a renamed file's old path, deleted), as data,
so the record can regenerate the manifest as it will be after the merge. Only a file whose SHA-256 VirusTotal
scanned (the SCANNED environment variable) is ever written; anything else refuses the whole stage before a file is
touched. Nothing is committed.

The patcher (src/vf2_translations_github.py) offers only files listed clean there and refuses any download whose
SHA-256 is not the recorded one. Nothing here ever runs a translation file: it is only read as bytes.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import validate_translation as validator  # noqa: E402
import virustotal_scan as vt  # noqa: E402
import vf2_translation_format as tfmt  # noqa: E402

FOLDER = "translations"
MANIFEST = f"{FOLDER}/manifest.json"
CLEAN = "clean"
GAME = "vf2"
NAME_RE = validator.PATH_RE                 # translations/<language code>.tsv, as the pull request check allows
ABOUT = ("Written by .github/workflows/translation-record.yml (scripts/translation_record.py): every translation file "
         "here that passed the VirusTotal scan and the validator. The patcher's Download from GitHub... refuses "
         "any file whose SHA-256 is not listed clean.")


def _last_change(relative: str, root: Path) -> str:
    """The date of the last commit that changed `relative`; "" when the file in the checkout is not committed
    as it is (an accept run's checked file, written but never committed: record dates it by the scan)."""
    try:
        pending = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", relative],
                                 cwd=root, capture_output=True, text=True, check=True, timeout=60).stdout.strip()
        if pending:
            return ""
        out = subprocess.run(["git", "log", "-1", "--format=%cI", "--", relative], cwd=root, capture_output=True,
                             text=True, check=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    return out


class _NoKey:
    """No VT_API_KEY: every file it is asked about is not scanned (never a pass by default)."""

    def scan(self, path: str, data: bytes) -> vt.Result:
        return vt.Result(path, hashlib.sha256(data).hexdigest(), "not scanned", detail=vt.MISSING_KEY)


def _scanner():
    key = os.environ.get("VT_API_KEY", "").strip()
    return vt.VirusTotal(key) if key else _NoKey()


def record(root: Path = ROOT, scanner=None, now=None, last_change=_last_change) -> tuple[dict, list[str]]:
    """translations/manifest.json brought up to date: (the manifest, problems). A file already recorded clean
    with the same SHA-256 keeps its entry; every other file is scanned and validated, and recorded only when
    both pass."""
    root = Path(root)
    path = root / MANIFEST
    try:
        old = json.loads(path.read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError, AttributeError):
        old = {}
    if not isinstance(old, dict):
        old = {}
    stamp = (now or _dt.datetime.now(_dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    files, problems = {}, []
    for file in sorted((root / FOLDER).glob("*.tsv")):
        relative = file.relative_to(root).as_posix()
        with open(file, "rb") as handle:
            data = handle.read(validator.MAX_BYTES + 1)
        sha = hashlib.sha256(data).hexdigest()
        shape = validator.pre_check(relative, data)
        if shape:
            problems.append(f"{relative}: refused: {shape}")
            continue
        passed, report = validator.check_file(relative, data)
        if not passed:
            problems.append(f"{relative}: refused by the validator:\n{report}")
            continue
        key = file.name
        previous = old.get(key, {})
        previous = previous if isinstance(previous, dict) else {}
        kept = previous.get("sha256") == sha and previous.get("verdict") == CLEAN
        if kept:
            entry = dict(previous)
        else:
            scanner = scanner or _scanner()
            result = scanner.scan(relative, data)
            if result.status != CLEAN:
                problems.append(f"{relative}: {result.status}: {result.detail} {'; '.join(result.engines)}".strip())
                continue
            entry = {"sha256": sha, "scanned": stamp, "verdict": CLEAN, "engines": result.engine_count}
        parsed = tfmt.parse_bytes(data, tfmt.GAME)
        entry.update({"game": GAME, "language": parsed.language.strip(), "code": parsed.code.strip(),
                      "translator": parsed.translator.strip(), "test": tfmt.is_test_file(parsed)})
        # The same bytes keep the date they were first recorded with: a manifest regenerated by an accept run
        # (the file not yet committed, dated by the scan) then still matches once the file is merged.
        entry["changed"] = (entry.get("changed") if kept else "") or last_change(relative, root) or stamp
        files[key] = entry
    manifest = {"about": ABOUT, "files": files}
    text = json.dumps(manifest, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if not path.is_file() or path.read_text(encoding="utf-8") != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return manifest, problems


def _data(entry: dict) -> bytes | None:
    return Path(entry["local"]).read_bytes() if entry.get("local") else None


def stage(entries: list[dict], root: Path = ROOT) -> list[str]:
    """The fetched files written into the checkout at `root`, each at its own translations/<code>.tsv path
    (a removed one deleted), so `record` sees the folder as it will be after the merge.  Only paths matching
    NAME_RE are ever written; anything else (or an entry with an error) refuses the whole stage (ValueError)
    before a file is touched.  The files stay data: they are copied as bytes, never run."""
    plan = []
    for entry in entries:
        relative = str(entry.get("path", ""))
        if entry.get("error") or not NAME_RE.match(relative):
            raise ValueError(f"{relative or '(no path)'}: not a checked translation file; nothing was staged")
        data = None if entry.get("status") == "removed" else _data(entry)
        if data is None and entry.get("status") != "removed":
            raise ValueError(f"{relative}: its contents were not fetched; nothing was staged")
        previous = entry.get("previous")
        if previous is not None:
            # A renamed file: its old path is deleted, as the merge will (Codex, the Virtual Villagers Fun
            # Patcher's #1029).
            if not NAME_RE.match(str(previous)):
                raise ValueError(f"{relative}: renamed from {previous}, not a translation file; nothing was staged")
            plan.append((str(previous), None))
        plan.append((relative, data))
    for relative, data in plan:
        target = Path(root) / relative
        if data is None:
            if target.is_file():
                target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return [relative for relative, _data_ in plan]


def staged_entries(work: Path, scanned: set[str]) -> list[dict]:
    """The work folder scripts/translation_pr_files.py wrote (its manifest.json) as the entries `stage` takes:
    every fetched file (an error unless VirusTotal scanned exactly its bytes), every refusal (an error), and
    every translation file the owner removed."""
    work = Path(work)
    listed = json.loads((work / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(listed, dict) or listed.get("mode") != "pr":
        raise ValueError("the work folder does not hold a pull request's files; nothing was staged")
    entries: list[dict] = []
    for item in listed.get("refused", []):
        entries.append({"path": str(item.get("path", "")), "status": "refused", "local": "",
                        "error": str(item.get("reason", "")) or "refused"})
    for item in listed.get("files", []):
        local = str(item.get("local", ""))
        entry = {"path": str(item.get("path", "")), "status": "modified", "local": ""}
        if not re.fullmatch(r"files/\d{3,}\.tsv", local):
            entry["error"] = "its contents were not fetched"
        else:
            entry["local"] = str(work / local)
            if hashlib.sha256(_data(entry) or b"").hexdigest() not in scanned:
                entry["error"] = "this is not the file VirusTotal scanned"
        if item.get("previous"):
            entry["status"], entry["previous"] = "renamed", str(item["previous"])
        entries.append(entry)
    for path in listed.get("removed", []):
        entries.append({"path": str(path), "status": "removed", "local": ""})
    return entries


def _output(name: str, value: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["stage"] and len(argv) == 2:
        scanned = {h for h in re.split(r"[,\s]+", os.environ.get("SCANNED", "")) if re.fullmatch(r"[0-9a-f]{64}", h)}
        try:
            staged = stage(staged_entries(Path(argv[1]), scanned), ROOT)
        except (OSError, ValueError) as refused:
            print(f"refused: {refused}")
            return 1
        print(f"{len(staged)} checked file(s) put in place for the manifest:")
        for relative in staged:
            print(f"  {relative}")
        return 0
    if argv:
        print(__doc__)
        return 2
    if not os.environ.get("VT_API_KEY", "").strip():
        print("::error::" + vt.MISSING_KEY)
    manifest, problems = record(ROOT)
    report = [f"{len(manifest['files'])} file(s) recorded clean."] + [f"- {p}" for p in problems]
    text = "\n".join(report) + "\n"
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(text)
    _output("left_out", str(len(problems)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
