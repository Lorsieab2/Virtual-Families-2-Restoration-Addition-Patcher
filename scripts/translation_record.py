"""The record of the scanned translations: translations/manifest.json, which Download from GitHub... trusts.

    python -I scripts/translation_record.py

Run by .github/workflows/translation-record.yml on the default branch's own checkout (every push to main that
changes translations/, and a manual run). The Virtual Villagers Fun Patcher's record
(scripts/translation_submissions.py record, .github/workflows/translation-record.yml), with the same format:

* Every translations/*.tsv is checked as data with scripts/validate_translation.py (pre_check and check_file: the
  shape, the format, keys, placeholders, choices, the name and credit, no email address). One that is a link is
  never read (it is left out).
* A file already recorded clean with the same SHA-256 keeps its entry, but its hash is looked up on VirusTotal
  again on every run (VirusTotal.lookup: GET /files/{sha256}, nothing uploaded), so an entry nobody scanned (a
  "clean" written into the manifest by hand) cannot pass; every other file is scanned with VirusTotal
  (scripts/virustotal_scan.py). Failing closed: flagged, unknown to VirusTotal, not scanned or a missing
  VT_API_KEY leaves it out.
* translations/manifest.json is rewritten: {"about": ..., "files": {"<name>.tsv": {"sha256", "scanned",
  "verdict": "clean", "engines", "game", "language", "code", "translator", "test", "changed"}}}. Only clean,
  valid files are in it; a file left out is named in the run's log and summary, and the run then fails.
* A file already recorded clean with the same SHA-256 keeps its recorded last change ("changed"), and a file not
  yet committed is dated by the scan, so a manifest regenerated before a merge (in a clone with the files in
  place; nothing is pushed) is still current after the merge.

There is no stage command any more: it put a pull request's checked files in place for translations.yml's accept
job, and that label path is gone (the pull request check runs read-only, without secrets, since the Virtual
Villagers Fun Patcher's #1034; the owner accepts by merging, and this record scans after the merge).

The patcher (src/vf2_translations_github.py) offers only files listed clean there and refuses any download whose
SHA-256 is not the recorded one. Nothing here ever runs a translation file: it is only read as bytes.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
from pathlib import Path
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

    def lookup(self, path: str, digest: str) -> vt.Result:
        return vt.Result(path, digest, "not scanned", detail=vt.MISSING_KEY)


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
        if file.is_symlink() or not file.is_file():
            problems.append(f"{relative}: refused: it is a link or not a regular file, so it is never read")
            continue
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
        scanner = scanner or _scanner()
        if kept:
            # The entry is kept, but only while VirusTotal itself still calls these bytes clean: a lookup by hash,
            # nothing uploaded (a "clean" entry nobody scanned is unknown to VirusTotal, so it is left out).
            result = scanner.lookup(relative, sha)
            if result.status != CLEAN:
                problems.append(f"{relative}: recorded clean, but VirusTotal's lookup of its SHA-256 says "
                                f"{result.status}: {result.detail} {'; '.join(result.engines)}".strip())
                continue
            entry = dict(previous)
        else:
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


def _output(name: str, value: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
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
