"""The pull request check of the public translations/ folder (.github/workflows/translations.yml), as DATA only.

    WORK=<folder> python -I scripts/translation_pr_files.py fetch-pr|shape|validate|result

translations.yml runs on the plain pull_request event, with a read-only token and no secrets: GitHub refuses
pull_request_target on public repositories by default (enforced from 2026-12-02), and that trigger also ran with
secrets and write access on code anyone can send. GitHub runs a pull_request workflow as the pull request has it,
so the run checks out the DEFAULT branch and runs only its scripts; nothing fetched here is ever executed or
checked out. The run cannot comment: it keeps its result as the "translation-check-result" download
(result.json), and translations-comment.yml (workflow_run) comments it with scripts/translation_pr_comment.py,
which trusts nothing in it. There is no VirusTotal scan here (a pull request's checks get no secrets):
translation-record.yml scans every file after the merge and records only clean ones in translations/manifest.json,
which Download from GitHub... trusts. This is the Virtual Villagers Fun Patcher's translation check (its #1034).

The pull request's number, head commit and author association come from the event file (GITHUB_EVENT_PATH):

  fetch-pr  the pull request's changed files are listed through the GitHub REST API, every path is checked first,
            and each changed translation file is downloaded as a blob, by its SHA, from this repository's API, at
            most 2 MB, into $WORK/files/ under a numbered name. Anything that is not a UTF-8 "<code>.tsv" directly
            in translations/ is refused before it is downloaded (validate_translation.pre_check). The pull
            request's head is read before and after; it must be the event's head both times (HeadMoved: the newer
            commit's own run checks it). Writes $WORK/manifest.json (below).
  shape     every file's accepted shape (nothing refused, each fetched file pre-checked again): $WORK/shape-comment.md.
  validate  every fetched file with the default branch's validator (scripts/validate_translation.py run):
            $WORK/validate-comment.md.
  result    always last: the steps' outcomes (FETCH, SHAPE, VALIDATE: success, failure, cancelled or skipped) and
            the reports, as $WORK/result/result.json.

The file rules. The repository's owner and collaborators (the event's author_association, exactly "OWNER",
"MEMBER" or "COLLABORATOR": any other, missing or oddly written value, lowercase, padded or not a string, is not)
may also edit translations/README.md and remove or rename translation files, and commit translations/manifest.json
(the record of the files scanned clean, which scripts/translation_record.py writes and translation-record.yml
checks on main); anyone else's, and a rename onto it whoever makes it, is refused. The owner's record is downloaded
(as data, by blob SHA) and checked against translations/ as it is after the merge (the default branch's checkout
with the pull request's changes; record_problems): every entry names a translation file that is there, with that
file's SHA-256, the verdict "clean", a scan date and an engine count, and no entry is for a file this pull request
adds, changes or renames (it has no scan yet: translation-record.yml scans it on main after the merge). A pull
request has no VirusTotal key, so it cannot see whether VirusTotal really scanned a file already on main; that is
translation-record.yml's part: after the merge it looks every recorded hash up on VirusTotal again, and an entry
VirusTotal does not know or flags is left out (the run fails, and the export refuses to ship it).
A renamed file keeps its old path ("previous"); an old path that is not a translation file name is refused, and
never echoed. A pull request that also changes anything outside translations/ is refused: a translation pull
request may change only translation files (and translation_pr_comment.py shows no result at all for one that does
not). A file name reaches a report, the log or the step summary only through validate_translation.shown().

$WORK/manifest.json: {"mode": "pr", "head_sha", "files": [{path, local, sha256, size, previous?}],
"refused": [{path, reason}], "skipped": [{path, reason}], "removed": [path]} ("removed": the translation files the
owner removes). A maintainer can scan that folder with scripts/virustotal_scan.py and their own key.
The token comes from the GH_TOKEN environment variable and is only ever sent to api.github.com.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import validate_translation as vt  # noqa: E402
import vf2_translation_format as tfmt  # noqa: E402

API = "https://api.github.com"
ALLOWED_HOSTS = ("api.github.com",)
TRUSTED = ("OWNER", "MEMBER", "COLLABORATOR")
RECORD = vt.FOLDER + "/manifest.json"     # the record of the files scanned clean (scripts/translation_record.py)
SHA_RE = re.compile(r"[0-9a-f]{40}")
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
BLOB_LIMIT = 4 * vt.MAX_BYTES             # a blob's JSON reply: base64 (4/3 of the file) and a few fields
OUTSIDE = "(outside translations/)"
RESULT_NAME = "result.json"
REPORT_LIMIT = 20000                      # characters of report kept; translation_pr_comment.py caps it again


class Unusable(Exception):
    pass


class HeadMoved(Unusable):
    """The pull request's head is not the commit the event names: a newer run checks it."""


class _NoForeignRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlparse(newurl).hostname not in ALLOWED_HOSTS:
            raise Unusable("a GitHub API reply redirected outside api.github.com")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def api_get(url: str, token: str, accept: str = "application/vnd.github+json", limit: int | None = None) -> bytes:
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise Unusable("only api.github.com is ever asked")
    headers = {"Accept": accept, "User-Agent": "vf2-translation-check", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    opener = urllib.request.build_opener(_NoForeignRedirect())
    with opener.open(urllib.request.Request(url, headers=headers), timeout=60) as reply:
        return reply.read() if limit is None else reply.read(limit + 1)


def mask_emails(text: str) -> str:
    return tfmt.EMAIL_RE.sub("(an email address)", text)


def changed_pr_files(repo: str, number: int, token: str, get=api_get) -> list[dict]:
    files: list[dict] = []
    for page in range(1, 31):                    # the API lists at most 3000 files
        batch = json.loads(get(f"{API}/repos/{repo}/pulls/{number}/files?per_page=100&page={page}", token))
        if not isinstance(batch, list):
            raise Unusable("GitHub's list of changed files is not a list")
        files.extend(item if isinstance(item, dict) else {} for item in batch)
        if len(batch) < 100:
            break
    return files


def head_now(repo: str, number: int, token: str, get=api_get) -> str:
    """The pull request's head commit right now, asked again (never taken from the event)."""
    reply = json.loads(get(f"{API}/repos/{repo}/pulls/{number}", token))
    head = reply.get("head") if isinstance(reply, dict) else None
    sha = head.get("sha") if isinstance(head, dict) else None
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        raise Unusable("GitHub did not say which commit the pull request is at")
    return sha


def blob_at(repo: str, sha: object, token: str, get=api_get) -> tuple[bytes | None, str]:
    """A changed file's bytes, read by its blob SHA through this repository's API (data, at most 2 MB), or
    (None, why)."""
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        return None, "its contents could not be identified"
    raw = get(f"{API}/repos/{repo}/git/blobs/{sha}", token, limit=BLOB_LIMIT)
    if len(raw) > BLOB_LIMIT:
        return None, "the file is larger than 2 MB; a translation is much smaller"
    try:
        reply = json.loads(raw.decode("utf-8"))
        size, content = reply.get("size"), reply.get("content")
        if reply.get("encoding") != "base64" or type(size) is not int or not isinstance(content, str):
            raise ValueError
        if size > vt.MAX_BYTES:
            return None, "the file is larger than 2 MB; a translation is much smaller"
        data = base64.b64decode(content)
    except (UnicodeDecodeError, ValueError, AttributeError, binascii.Error):
        return None, "GitHub's answer for its contents could not be read"
    if len(data) != size:
        return None, "GitHub's answer for its contents could not be read"
    return data, ""


def _store(work: Path, path: str, data: bytes, manifest: dict) -> None:
    folder = work / "files"
    folder.mkdir(parents=True, exist_ok=True)
    local = f"files/{len(manifest['files']):03d}.tsv"          # never the submitted name
    (work / local).write_bytes(data)
    manifest["files"].append({"path": path, "local": local, "sha256": hashlib.sha256(data).hexdigest(),
                              "size": len(data)})


def _event_fields(event: dict) -> tuple[int, str, str, bool]:
    """(number, head commit, repository, trusted) from the event, every field checked: the number must be a JSON
    integer, the head a 40-hex-digit commit; author_association is trusted only when it is exactly one of
    TRUSTED."""
    pr = event.get("pull_request") if isinstance(event, dict) else None
    pr = pr if isinstance(pr, dict) else {}
    repository = event.get("repository") if isinstance(event, dict) else None
    repo = repository.get("full_name") if isinstance(repository, dict) else None
    head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    number, sha = pr.get("number"), head.get("sha")
    if type(number) is not int or not 0 < number < 2 ** 31 or not isinstance(sha, str) or \
            not SHA_RE.fullmatch(sha) or not isinstance(repo, str) or not REPO_RE.fullmatch(repo):
        raise Unusable("the event has no usable pull request")
    association = pr.get("author_association")
    return number, sha, repo, isinstance(association, str) and association in TRUSTED


def _default_branch_files(root: Path) -> dict[str, bytes]:
    """translations/*.tsv in the default branch's checkout, by name (a link is never read)."""
    folder = Path(root) / vt.FOLDER
    files: dict[str, bytes] = {}
    for file in sorted(folder.glob("*.tsv")) if folder.is_dir() else []:
        if not file.is_symlink() and file.is_file():
            with open(file, "rb") as handle:
                files[file.name] = handle.read(vt.MAX_BYTES + 1)
    return files


def record_problems(data: bytes, after: dict[str, bytes], touched: set[str]) -> list[str]:
    """Why the owner's changed translations/manifest.json cannot be merged, or []. `after`: translations/*.tsv by
    name as they are after the merge; `touched`: the names the pull request adds, changes, removes or renames.
    Every entry must name a translation file that is there, with its SHA-256, "clean", a scan date and an engine
    count; an entry for a file the pull request touches has no scan yet (translation-record.yml scans it on main
    after the merge, and looks every recorded hash up on VirusTotal again)."""
    try:
        record = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return ["it is not JSON"]
    files = record.get("files") if isinstance(record, dict) else None
    if not isinstance(files, dict):
        return ['it has no "files" object (the record scripts/translation_record.py writes)']
    problems: list[str] = []
    for name, entry in files.items():
        label = f"its entry {vt.shown(name)}"
        if vt.pre_check(f"{vt.FOLDER}/{name}"):
            problems.append(f"{label} is not a translations/<language code>.tsv file name")
            continue
        entry = entry if isinstance(entry, dict) else {}
        digest, engines = entry.get("sha256"), entry.get("engines")
        if entry.get("verdict") != "clean":
            problems.append(f'{label} is not recorded "clean" (the record lists clean files only)')
        elif not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            problems.append(f"{label} has no SHA-256")
        elif not isinstance(entry.get("scanned"), str) or not entry["scanned"].strip() or \
                type(engines) is not int or engines <= 0:
            problems.append(f"{label} has no scan date or engine count, as a VirusTotal scan writes them")
        elif name not in after:
            problems.append(f"{label} names a file that is not in translations/ after the merge")
        elif name in touched:
            problems.append(f"{label} is for a file this pull request adds, changes or renames: it has no scan yet "
                            "(translation-record.yml scans it on main after the merge)")
        elif hashlib.sha256(after[name]).hexdigest() != digest:
            problems.append(f"{label} does not have that file's SHA-256")
    return problems


def collect_pr(event: dict, work: Path, token: str, get=api_get, root: Path = ROOT) -> dict:
    """The work folder's manifest for a pull request (written by main): every changed file's path checked before
    anything is downloaded. HeadMoved when the pull request is not at the event's head before or after. `root`: the
    default branch's checkout, against which the owner's changed record is checked."""
    number, sha, repo, trusted = _event_fields(event)
    if head_now(repo, number, token, get) != sha:
        raise HeadMoved("the pull request is not at the commit this run's event names; the newer commit's own run "
                        "checks it")
    manifest: dict = {"mode": "pr", "head_sha": sha, "files": [], "refused": [], "skipped": [], "removed": []}
    after = _default_branch_files(root)           # translations/*.tsv after the merge, by name
    touched: set[str] = set()
    record_data: bytes | None = None
    for item in changed_pr_files(repo, number, token, get):
        path = item.get("filename")
        path = path if isinstance(path, str) else ""
        status = item.get("status")
        status = status if isinstance(status, str) else ""
        old = item.get("previous_filename")
        old = old if isinstance(old, str) else ""
        for changed in (path, old):
            if changed.startswith(vt.FOLDER + "/"):
                touched.add(changed[len(vt.FOLDER) + 1:])
                after.pop(changed[len(vt.FOLDER) + 1:], None)
        if not path.startswith(vt.FOLDER + "/"):
            # A translation pull request changes translations/ only: merging it must never bring code or workflow
            # changes along. The path is not echoed (translation_pr_comment.py shows no result for it at all).
            manifest["refused"].append({"path": OUTSIDE, "reason": "this pull request also changes files outside "
                                                                   "translations/; a translation pull request may "
                                                                   "change only translation files"})
            continue
        if status == "renamed" and not old.startswith(vt.FOLDER + "/"):
            # Brought in from outside the folder: the old path is pull request text, and it is not echoed.
            manifest["refused"].append({"path": path, "reason": f"{vt.shown(path)}: renamed from a file that is not a "
                                                                "translations/<language code>.tsv file"})
            continue
        if status == "removed":
            if trusted:
                manifest["skipped"].append({"path": path, "reason": "removed by the owner"})
                if vt.PATH_RE.fullmatch(path):
                    manifest["removed"].append(path)
            else:
                manifest["refused"].append({"path": path, "reason": "only the owner removes translation files"})
            continue
        if path == vt.README and trusted:
            manifest["skipped"].append({"path": path, "reason": "the folder's guide, edited by the owner"})
            continue
        if path == RECORD:
            # Only the event's own author_association, exactly one of TRUSTED, and never a rename onto it. The
            # owner's record is read as data and checked below, once every change is known (record_problems).
            if not old and trusted:
                try:
                    record_data, why = blob_at(repo, item.get("sha"), token, get)
                except (urllib.error.URLError, OSError, Unusable) as exc:
                    record_data, why = None, f"it could not be fetched ({type(exc).__name__})"
                if record_data is None:
                    manifest["refused"].append({"path": RECORD, "reason": f"{vt.shown(RECORD)}: {why}"})
            else:
                manifest["refused"].append({"path": RECORD, "reason": f"{vt.shown(RECORD)}: only the owner commits "
                                                                      "the record of the files scanned clean"})
            continue
        previous = ""
        if status == "renamed":
            # Codex (the Virtual Villagers Fun Patcher's #1029): a rename also takes the old path away. The old
            # path is pull-request text as well: it must be a translation file name, and it is not echoed when it
            # is not.
            previous = old
            if vt.pre_check(previous, size=None):
                manifest["refused"].append({"path": path, "reason": f"{vt.shown(path)}: renamed from a file that is "
                                                                    "not a translations/<language code>.tsv file"})
                continue
            if not trusted:
                manifest["refused"].append({"path": path, "reason": f"{vt.shown(path)}: renamed from another "
                                                                    "translation file; only the owner removes "
                                                                    "translation files"})
                continue
        why = vt.pre_check(path, size=None)
        if why:
            manifest["refused"].append({"path": path, "reason": why})
            continue
        try:
            data, why = blob_at(repo, item.get("sha"), token, get)
        except (urllib.error.URLError, OSError, Unusable) as exc:
            data, why = None, f"it could not be fetched ({type(exc).__name__})"
        if data is None:
            manifest["refused"].append({"path": path, "reason": f"{vt.shown(path)}: {why}"})
            continue
        why = vt.pre_check(path, data)
        if why:
            manifest["refused"].append({"path": path, "reason": why})
            continue
        _store(work, path, data, manifest)
        after[path[len(vt.FOLDER) + 1:]] = data
        if previous:
            manifest["files"][-1]["previous"] = previous
    if record_data is not None:
        problems = record_problems(record_data, after, touched)
        for problem in problems:
            manifest["refused"].append({"path": RECORD, "reason": f"{vt.shown(RECORD)}: {problem}"})
        if not problems:
            manifest["skipped"].append({"path": RECORD, "reason": "the record of the files scanned clean, committed "
                                                                  "by the owner: every entry is a file there, with "
                                                                  "its SHA-256"})
    if head_now(repo, number, token, get) != sha:
        raise HeadMoved("the pull request got a new commit while its files were being read; that commit's own run "
                        "checks it")
    return manifest


def shape(work: Path) -> tuple[bool, str]:
    """(every file's shape accepted, the report): nothing refused, and each fetched file pre-checked again."""
    manifest = json.loads((Path(work) / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("mode") != "pr":
        raise Unusable("the work folder does not hold a pull request's files")
    problems = [f"{vt.shown(item.get('path', '?'))}: " + " ".join(str(item.get("reason", "")).splitlines())
                for item in manifest.get("refused", [])]
    for item in manifest.get("files", []):
        local = str(item.get("local", ""))
        if not re.fullmatch(r"files/\d{3,}\.tsv", local):
            problems.append(f"{vt.shown(item.get('path', '?'))}: its contents were not fetched")
            continue
        why = vt.pre_check(str(item.get("path", "")), (Path(work) / local).read_bytes())
        if why:
            problems.append(why)
    text = ["### File check", ""]
    if problems:
        text += [f"- {p[:2000]}" for p in problems]
    elif manifest.get("files") or manifest.get("skipped"):
        text.append("Every changed file is a UTF-8 translations/<language code>.tsv file of at most 2 MB, or one the "
                    "owner may change.")
    else:
        text.append("No translation file changed.")
    return not problems, mask_emails("\n".join(text)) + "\n"


def _outcome(step: str) -> str:
    """A step's outcome (success, failure, cancelled, skipped) as the result's word."""
    return {"success": "passed", "failure": "refused"}.get(step, "not-run")


def write_result(work: Path, number: int, head: str, fetch: str, shape_: str, validate_: str) -> Path:
    """$WORK/result/result.json: the pull request's number, the commit the event names, each check's result and the
    reports (shape-comment.md, validate-comment.md, emails masked, cut at REPORT_LIMIT). Small, flat and plain
    data: the commenter checks every field and never trusts it further."""
    reports = []
    for name in ("shape-comment.md", "validate-comment.md"):
        path = Path(work) / name
        if path.is_file():
            reports.append(path.read_text(encoding="utf-8", errors="replace"))
    report = mask_emails("\n".join(reports))[:REPORT_LIMIT]
    result = {"version": 1, "pr": number, "head": head, "fetch": _outcome(fetch), "shape": _outcome(shape_),
              "validate": _outcome(validate_), "report": report}
    out = Path(work) / "result"
    out.mkdir(parents=True, exist_ok=True)
    (out / RESULT_NAME).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return out / RESULT_NAME


def _summary(text: str) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")


def main(argv: list[str] | None = None, get=api_get) -> int:
    argv = sys.argv[1:] if argv is None else argv
    command = argv[0] if len(argv) == 1 else ""
    if command not in ("fetch-pr", "shape", "validate", "result"):
        print(__doc__)
        return 2
    work = Path(os.environ.get("WORK", "") or ".")
    work.mkdir(parents=True, exist_ok=True)
    if command in ("fetch-pr", "result"):
        try:
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
            number, sha, _repo, _trusted = _event_fields(event)
        except (KeyError, OSError, ValueError, Unusable) as exc:
            print(f"the event file cannot be used: {type(exc).__name__}: {exc}")
            return 2
    if command == "fetch-pr":
        try:
            manifest = collect_pr(event, work, os.environ.get("GH_TOKEN", ""), get)
        except (Unusable, urllib.error.URLError, OSError, ValueError) as exc:
            print(f"cannot collect the files: {type(exc).__name__}: {exc}")
            _summary(f"Translation check: not checked ({type(exc).__name__}).")
            return 1
        (work / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        print(f"{len(manifest['files'])} file(s) to check, {len(manifest['refused'])} refused, "
              f"{len(manifest['skipped'])} skipped, at {sha}")
        return 0
    if command == "result":
        path = write_result(work, number, sha, os.environ.get("FETCH", ""), os.environ.get("SHAPE", ""),
                            os.environ.get("VALIDATE", ""))
        written = json.loads(path.read_text(encoding="utf-8"))
        print("result: " + ", ".join(f"{k}={written[k]}" for k in ("pr", "head", "fetch", "shape", "validate")))
        return 0
    if not (work / "manifest.json").is_file():
        print("no manifest.json in the work folder")
        return 2
    try:
        if command == "shape":
            ok, text = shape(work)
            (work / "shape-comment.md").write_text(text, encoding="utf-8")
        else:
            ok = vt.run(work, None)              # no VirusTotal here: translation-record.yml scans after the merge
            text = (work / "validate-comment.md").read_text(encoding="utf-8")
    except (OSError, ValueError, KeyError, Unusable) as exc:
        print(f"the work folder cannot be used: {type(exc).__name__}: {exc}")
        return 2
    print(text)
    _summary(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
