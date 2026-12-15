#!/usr/bin/env python3
"""The public translations/ folder: its guide (translations/README.md), the format validator
(scripts/validate_translation.py, src/vf2_translation_format.py), the VirusTotal scan
(scripts/virustotal_scan.py, with VirusTotal mocked), the pull request check
(scripts/translation_pr_files.py, with the GitHub API mocked), the record (scripts/translation_record.py)
and the workflows that run them (.github/workflows/translations.yml, translation-record.yml; the comment
workflow is in tests/test_translation_pr_comment.py)."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import datetime as dt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import vf2_translation_format as tf  # noqa: E402
import validate_translation as vt  # noqa: E402
import virustotal_scan as vs  # noqa: E402
import translation_pr_files as tp  # noqa: E402
import translation_pr_comment as tpc  # noqa: E402
import translation_record as rec  # noqa: E402

try:
    import yaml
except ImportError:            # CI installs only pytest; the text checks below still run
    yaml = None

WORKFLOW = ROOT / ".github" / "workflows" / "translations.yml"
README = ROOT / "translations" / "README.md"
# Any use of the secrets context: secrets.X, secrets['X'], secrets["X"], toJSON(secrets)...
ANY_SECRET = r"\bsecrets\b"
# A use that is not the plain secrets.NAME form the tests count.
UNCOUNTED_SECRET = r"\bsecrets\b(?!\.[A-Za-z_])"
# A file name that would break a report's line or formatting if it were echoed as it is.
BAD_NAME = "translations/x\n## Injected `code`\r" + "y" * 300 + ".exe"

ENTRIES = [
    tf.Entry(tf.make_key("ui", "menu.play", "Play"), "Play"),
    tf.Entry(tf.make_key("exe", "0x1000", "%s has %d children."), "%s has %d children.",
             "%1 = person's name (person), %2 = number"),
    tf.Entry(tf.make_key("ui", "house.welcome", "Welcome to {house}"), "Welcome to {house}"),
]
GOOD = ("Jouer", "%s a %d {%2: one=enfant | other=enfants}. {%1: m=Il | f=Elle | o=Iel} est content.",
        "Bienvenue à {house}")


def make(translations=GOOD, code="fr", language="Français", translator="Marie") -> bytes:
    f = tf.new_file(tf.GAME, ENTRIES, language, code, translator)
    for row, text in zip(f.rows, translations):
        row.translation = text
    return tf.to_bytes(f)


def line_of(data: bytes, needle: str) -> int:
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    return next(n for n, line in enumerate(text.split("\n"), 1) if needle in line)


# ------------------------------------------------------------------------------------------ the format
class FormatTests(unittest.TestCase):
    def test_good_file_round_trips_with_bom(self):
        data = make()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        parsed = tf.parse_bytes(data, tf.GAME)
        self.assertEqual(parsed.errors, [])
        self.assertEqual(parsed.game, "Virtual Families 2")
        self.assertEqual(tf.to_bytes(parsed), data)
        self.assertEqual(tf.file_name("pt-BR"), "pt-BR.tsv")
        with self.assertRaises(ValueError):
            tf.file_name("../x")

    def test_selects_choose_by_person_and_number(self):
        text = GOOD[1]
        self.assertEqual(tf.evaluate(text, "fr", {"%2": 1}, {"%1": "f"}), "%s a %d enfant. Elle est content.")
        self.assertEqual(tf.evaluate(text, "fr", {"%2": 3}, {"%1": "m"}), "%s a %d enfants. Il est content.")


# ------------------------------------------------------------------------------------------ the validator
class ValidatorTests(unittest.TestCase):
    def check(self, data: bytes, path="translations/fr.tsv"):
        return vt.check_file(path, data)

    def test_good_file_passes(self):
        ok, report = self.check(make())
        self.assertTrue(ok, report)
        self.assertIn("passed", report)

    def test_placeholder_mismatch_is_refused_with_its_line(self):
        data = make(("Jouer", "%d enfants de %s", ""))
        ok, report = self.check(data)
        self.assertFalse(ok)
        self.assertIn(f"Line {line_of(data, '%d enfants de %s')}: error: the placeholders must be the same", report)

    def test_missing_variable_is_refused(self):
        ok, report = self.check(make(("Jouer", "", "Bienvenue")))
        self.assertFalse(ok)
        self.assertIn("missing {house}", report)

    def test_bad_select_is_refused(self):
        for bad, why in (("{%1: m=Il | x=Elle} %s %d", "unknown key"),
                         ("%s %d {%2: m=Il | f=Elle}", "is a number"),
                         ("%s %d {%1: one=a | other=b}", "is a person"),
                         ("%s %d {%2: one=a | other=b", "no closing")):
            with self.subTest(bad=bad):
                ok, report = self.check(make(("Jouer", bad, "")))
                self.assertFalse(ok)
                self.assertIn(why, report)

    def test_edited_english_or_bad_key_is_refused(self):
        data = make().replace(b"\tPlay\t", b"\tPlay!\t")
        ok, report = self.check(data)
        self.assertFalse(ok)
        self.assertIn("does not match the key", report)
        data = make().replace(b"ui/menu.play~", b"UI/menu.play~")
        ok, report = self.check(data)
        self.assertFalse(ok)
        self.assertIn("is not a valid key", report)

    def test_email_anywhere_is_refused_naming_the_line(self):
        for email in ("someone@example.com", "someone＠example.com", "someone [at] example [dot] com",
                      "someone at example dot com"):
            with self.subTest(email=email):
                data = make(("Jouer", "", "Bienvenue à {house} " + email))
                ok, report = self.check(data)
                self.assertFalse(ok)
                self.assertIn(f"Line {line_of(data, 'Bienvenue')}: error: this line has an email address", report)
                self.assertIn(tf.EMAIL_MESSAGE, report)

    def test_email_in_the_credit_is_refused(self):
        data = make(translator="marie@example.com")
        ok, report = self.check(data)
        self.assertFalse(ok)
        self.assertIn(f"Line {line_of(data, '@translator')}: error: this line has an email address", report)
        ok, report = self.check(make(translator="marie@home"))
        self.assertFalse(ok)
        self.assertIn("looks like an email address", report)
        self.assertTrue(self.check(make(translator=""))[0])
        self.assertFalse(self.check(make(translator="x" * 61))[0])

    def test_code_must_match_the_file_name(self):
        ok, report = self.check(make(code="de"))
        self.assertFalse(ok)
        self.assertIn("named fr.tsv", report)
        self.assertTrue(self.check(make(code="pt-BR"), "translations/pt-BR.tsv")[0])

    def test_wrong_game_or_nothing_translated_is_refused(self):
        data = make().replace(b"\tVirtual Families 2\t", b"\tVirtual Villagers\t")
        self.assertFalse(self.check(data)[0])
        ok, report = self.check(make(("", "", "")))
        self.assertFalse(ok)
        self.assertIn("no line is translated", report)

    def test_pre_check_allows_only_small_utf8_tsv_in_the_folder(self):
        for path in ("translations/fr.txt", "translations/fr.tsv.exe", "translations/sub/fr.tsv", "fr.tsv",
                     "translations/../fr.tsv", "translations/run.py", "translations/fr.zip", "translations/x1.tsv"):
            with self.subTest(path=path):
                self.assertTrue(vt.pre_check(path, b"Key\tEnglish\tTranslation\n"))
        self.assertEqual(vt.pre_check("translations/fr.tsv", make()), "")
        for path in ("translations/fr.tsv\n", "translations/fr.tsv\r\n", "translations/con.tsv",
                     "translations/CON.tsv", "translations/nul.tsv", "translations/Aux.tsv", "translations/prn.tsv",
                     "translations/com1.tsv", "translations/LPT9.tsv"):
            with self.subTest(path=path):
                self.assertTrue(vt.pre_check(path, make()))
                self.assertFalse(vt.check_file(path, make())[0])
        self.assertEqual(vt.pre_check("translations/aux-x.tsv", make()), "")     # not a device name
        self.assertIn("2 MB", vt.pre_check("translations/fr.tsv", b"a" * (vt.MAX_BYTES + 1)))
        self.assertIn("not UTF-8", vt.pre_check("translations/fr.tsv", b"Key\tCaf\xe9\n"))
        self.assertIn("not text", vt.pre_check("translations/fr.tsv", "Key".encode("utf-16-le")))
        self.assertIn("not text", vt.pre_check("translations/fr.tsv", b"MZ\x90\x00\x03"))

    def test_device_names_follow_windows_own_rule(self):
        """os.path.isreserved's rule (Python 3.13+ on Windows), written out so Linux CI applies it too: the part
        before the first dot, without trailing spaces, is a device name; "aux-x.tsv" or "com0.tsv" is not one."""
        import ntpath
        names = ["con.tsv", "CON", "con .tsv", "nul", "aux.x.tsv", "prn.tsv", "com1.tsv", "LPT9.tsv", "com\u00b9.tsv",
                 "conin$.tsv", "CONOUT$", "x.", "x ", "a*b.tsv", "a\x01.tsv", "aux-x.tsv", "com0.tsv", "lpt10.tsv",
                 "fr.tsv", "console.tsv", "nuller.tsv", "pt-BR-ann-2.tsv", ".", ".."]
        if hasattr(ntpath, "isreserved"):
            for name in names:
                self.assertEqual(vt.reserved_name(name), ntpath.isreserved(name), name)
        self.assertEqual([n for n in names if vt.reserved_name(n)], names[:15])

    def test_run_checks_only_the_scanned_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "files").mkdir()
            data = make()
            (work / "files" / "000.tsv").write_bytes(data)
            (work / "manifest.json").write_text(json.dumps({"files": [
                {"path": "translations/fr.tsv", "local": "files/000.tsv"}], "refused": []}), encoding="utf-8")
            self.assertFalse(vt.run(work, set()))
            self.assertIn("not the file VirusTotal scanned", (work / "validate-comment.md").read_text(encoding="utf-8"))
            self.assertTrue(vt.run(work, {hashlib.sha256(data).hexdigest()}))
            self.assertEqual((work / "validate-result.txt").read_text(encoding="utf-8"), "passed")
            # The pull request check has no VirusTotal key: it passes None, and the scan happens after the merge.
            self.assertTrue(vt.run(work, None))
            self.assertIn("translation-record", (work / "validate-comment.md").read_text(encoding="utf-8"))
            self.assertNotIn("accept-translation", (work / "validate-comment.md").read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------ names, overwrites
class NamingTests(unittest.TestCase):
    def test_credit_slug(self):
        self.assertEqual(tf.credit_slug("Marie (Lyon)"), "marie-lyon")
        self.assertEqual(tf.credit_slug("Zoë  Ångström"), "zoe-angstrom")
        self.assertEqual(tf.credit_slug("日本語"), "anonymous")
        self.assertEqual(tf.credit_slug(""), "anonymous")
        long = tf.credit_slug("A very long credit name that goes on and on and on")
        self.assertLessEqual(len(long), 40)
        self.assertRegex(long, r"^[a-z0-9-]+$")
        self.assertFalse(long.endswith("-"))

    def test_shared_file_name_never_takes_an_existing_name(self):
        self.assertEqual(tf.shared_file_name("fr", "Marie", set()), "fr.tsv")
        self.assertEqual(tf.shared_file_name("fr", "Marie", {"fr.tsv"}), "fr-marie.tsv")
        self.assertEqual(tf.shared_file_name("fr", "Marie", {"fr.tsv", "fr-marie.tsv"}), "fr-marie-2.tsv")
        self.assertEqual(tf.shared_file_name("fr", "Marie", {"FR.tsv", "fr-marie.tsv", "fr-marie-2.tsv"}),
                         "fr-marie-3.tsv")
        name = tf.shared_file_name("fr", "x" * 60, {"fr.tsv", "fr-" + "x" * 40 + ".tsv"})
        self.assertEqual(name, "fr-" + "x" * 38 + "-2.tsv")
        self.assertLessEqual(len(name[3:-4]), 40)

    def test_slug_names_pass_and_wrong_names_are_refused(self):
        self.assertTrue(vt.check_file("translations/fr-marie.tsv", make())[0])
        self.assertTrue(vt.check_file("translations/fr-marie-2.tsv", make())[0])
        self.assertTrue(vt.check_file("translations/fr-marie-lyon.tsv", make(translator="Marie (Lyon)"))[0])
        ok, report = vt.check_file("translations/fr-paul.tsv", make())
        self.assertFalse(ok)
        self.assertIn("fr-marie.tsv", report)
        self.assertFalse(vt.check_file("translations/de-marie.tsv", make())[0])

    def test_overwriting_someone_elses_file_is_refused(self):
        theirs = make(translator="Paul")
        mine = make(translator="Marie")
        ok, report = vt.check_file("translations/fr.tsv", mine, existing=theirs, names={"fr.tsv"})
        self.assertFalse(ok)
        self.assertIn("credited to someone else", report)
        self.assertIn("translations/fr-marie.tsv", report)
        # the same translator improving their own file, or a file with no credit, is fine
        self.assertTrue(vt.check_file("translations/fr.tsv", mine, existing=make(translator="marie"),
                                      names={"fr.tsv"})[0])
        self.assertTrue(vt.check_file("translations/fr.tsv", mine, existing=make(translator=""), names={"fr.tsv"})[0])

    def test_run_compares_with_the_base_branch_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base"
            (base / "translations").mkdir(parents=True)
            (base / "translations" / "fr.tsv").write_bytes(make(translator="Paul"))
            work = Path(tmp) / "work"
            (work / "files").mkdir(parents=True)
            data = make(translator="Marie")
            (work / "files" / "000.tsv").write_bytes(data)
            scanned = {hashlib.sha256(data).hexdigest()}
            for mode, expected in (("pr", False), ("branch", True)):
                (work / "manifest.json").write_text(json.dumps({"mode": mode, "files": [
                    {"path": "translations/fr.tsv", "local": "files/000.tsv"}], "refused": []}), encoding="utf-8")
                with self.subTest(mode=mode):
                    self.assertIs(vt.run(work, scanned, base), expected)
            (work / "manifest.json").write_text(json.dumps({"mode": "pr", "files": [
                {"path": "translations/fr.tsv", "local": "files/000.tsv"}], "refused": []}), encoding="utf-8")
            self.assertFalse(vt.run(work, scanned, base))
            self.assertIn("translations/fr-marie.tsv", (work / "validate-comment.md").read_text(encoding="utf-8"))

    def test_test_files_are_marked(self):
        self.assertTrue(tf.is_test_file(tf.parse_bytes(make(translator="(TEST) Marie"))))
        self.assertTrue(tf.is_test_file(tf.parse_bytes(make(language="(test) Français"))))
        self.assertFalse(tf.is_test_file(tf.parse_bytes(make())))

    def test_no_test_translation_is_packaged_into_a_release(self):
        try:
            sys.path.insert(0, str(ROOT / "work"))
            import export_offline_patch_bundle as exporter
        except Exception as exc:    # the exporter's own imports are the release tests' business
            self.skipTest(f"release exporter not importable here: {exc}")
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "VF2-B999-Release"
            bundle.mkdir()
            # no HD art (hundreds of MB): tests/test_release_files_folder.py's HdArtTests cover it
            with mock.patch.object(exporter, "HD_ART_SOURCE", Path(tmp) / "no HD art"):
                written = exporter.write_bundle_runner_files(bundle, "B999")
            for rel in written:
                if rel.lower().endswith(".tsv"):
                    with self.subTest(rel=rel):
                        self.assertFalse(tf.is_test_file(tf.parse_bytes((bundle / rel).read_bytes())))
            self.assertFalse([p for p in bundle.rglob("*") if "(TEST)" in p.name.upper()])


# ------------------------------------------------------------------------------------------ VirusTotal
class FakeTime:
    def __init__(self):
        self.now = 1000.0
        self.slept: list[float] = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


class FakeVT:
    """Answers in order; records every request."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[tuple[str, str, dict, bytes | None]] = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, dict(headers), body))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        status, payload = answer
        return status, json.dumps(payload).encode("utf-8")


def file_report(results=None, stats=None):
    return 200, {"data": {"attributes": {"last_analysis_results": results or {"EngineA": {"category": "undetected"}},
                                          "last_analysis_stats": stats or {"malicious": 0, "suspicious": 0}}}}


def analysis(status, results=None):
    return 200, {"data": {"attributes": {"status": status, "results": results or {},
                                          "stats": {"malicious": 0, "suspicious": 0}}}}


KEY = "test-key-not-real-123"


class VirusTotalTests(unittest.TestCase):
    def client(self, fake, **kw):
        self.time = FakeTime()
        return vs.VirusTotal(KEY, transport=fake, sleep=self.time.sleep, clock=self.time.clock, **kw)

    def test_clean_known_file(self):
        fake = FakeVT(file_report())
        result = self.client(fake).scan("translations/fr.tsv", b"data")
        self.assertEqual(result.status, "clean")
        method, url, headers, _ = fake.calls[0]
        self.assertEqual((method, url), ("GET", "https://www.virustotal.com/api/v3/files/"
                                         + hashlib.sha256(b"data").hexdigest()))
        self.assertEqual(headers["x-apikey"], KEY)

    def test_flagged_file_fails_and_names_the_engines(self):
        fake = FakeVT(file_report({"EngineA": {"category": "undetected"},
                                   "EngineB": {"category": "malicious", "result": "Trojan.X"},
                                   "EngineC": {"category": "suspicious", "result": None}},
                                  {"malicious": 1, "suspicious": 1}))
        result = self.client(fake).scan("translations/fr.tsv", b"data")
        self.assertEqual(result.status, "flagged")
        self.assertEqual(result.engines, ["EngineB (Trojan.X)", "EngineC (suspicious)"])
        text = vs.comment([result], [], False)
        self.assertIn("FAILED", text)
        self.assertIn("EngineB (Trojan.X)", text)
        self.assertIn("EngineC", text)

    def test_unknown_file_is_uploaded_and_polled(self):
        fake = FakeVT((404, {"error": {"code": "NotFoundError"}}), (200, {"data": {"id": "abc123=="}}),
                      analysis("queued"), analysis("in-progress"),
                      analysis("completed", {"EngineA": {"category": "undetected"}}))
        result = self.client(fake).scan("translations/fr.tsv", b"hello\tworld")
        self.assertEqual(result.status, "clean")
        self.assertEqual([c[0] for c in fake.calls], ["GET", "POST", "GET", "GET", "GET"])
        self.assertEqual(fake.calls[1][1], "https://www.virustotal.com/api/v3/files")
        self.assertIn(b"hello\tworld", fake.calls[1][3])
        self.assertTrue(fake.calls[1][2]["content-type"].startswith("multipart/form-data; boundary="))
        self.assertTrue(fake.calls[2][1].endswith("/analyses/abc123%3D%3D"))
        for call in fake.calls:
            self.assertTrue(call[1].startswith("https://www.virustotal.com/api/v3/"))

    def test_uploaded_file_flagged_after_analysis(self):
        fake = FakeVT((404, {}), (200, {"data": {"id": "a1"}}),
                      analysis("completed", {"Bad": {"category": "malicious", "result": "Eicar"}}))
        result = self.client(fake).scan("translations/fr.tsv", b"x")
        self.assertEqual((result.status, result.engines), ("flagged", ["Bad (Eicar)"]))

    def test_analysis_that_never_finishes_times_out_as_not_scanned(self):
        fake = FakeVT((404, {}), (200, {"data": {"id": "a1"}}), *[analysis("queued")] * 50)
        result = self.client(fake, poll_limit=120).scan("translations/fr.tsv", b"x")
        self.assertEqual(result.status, "not scanned")
        self.assertIn("in time", result.detail)

    def test_unreachable_or_refused_key_is_not_scanned(self):
        result = self.client(FakeVT(OSError("down"))).scan("translations/fr.tsv", b"x")
        self.assertEqual(result.status, "not scanned")
        result = self.client(FakeVT((401, {}))).scan("translations/fr.tsv", b"x")
        self.assertEqual(result.status, "not scanned")
        result = self.client(FakeVT((500, {}))).scan("translations/fr.tsv", b"x")
        self.assertEqual(result.status, "not scanned")

    def test_rate_limit_spacing_and_429_waiting(self):
        fake = FakeVT((429, {}), (429, {}), (404, {}), (200, {"data": {"id": "a1"}}), analysis("completed"))
        result = self.client(fake).scan("translations/fr.tsv", b"x")
        self.assertEqual(result.status, "clean")
        self.assertEqual(self.time.slept.count(vs.QUOTA_WAIT), 2)
        # never more than 4 requests a minute
        stamps = []
        fake2 = FakeVT(file_report(), file_report(), file_report(), file_report(), file_report())
        client = self.client(fake2)
        original = fake2.__call__

        def stamped(*a):
            stamps.append(self.time.now)
            return original(*a)
        client._transport = stamped
        for n in range(5):
            client.scan(f"translations/f{n}.tsv", bytes([n]))
        self.assertTrue(all(b - a >= vs.MIN_INTERVAL for a, b in zip(stamps, stamps[1:])), stamps)

    def test_quota_never_lifting_is_not_scanned(self):
        fake = FakeVT(*[(429, {})] * (vs.MAX_QUOTA_RETRIES + 1))
        self.assertEqual(self.client(fake).scan("translations/fr.tsv", b"x").status, "not scanned")

    def test_missing_key_fails_and_says_so(self):
        with self.assertRaises(vs.NotScanned):
            vs.VirusTotal("")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "files").mkdir()
            (work / "files" / "000.tsv").write_bytes(b"x")
            (work / "manifest.json").write_text(json.dumps({"files": [
                {"path": "translations/fr.tsv", "local": "files/000.tsv"}], "refused": []}), encoding="utf-8")
            clean, results = vs.run(work, "")
            self.assertFalse(clean)
            self.assertEqual(results[0].status, "not scanned")
            self.assertIn("VT_API_KEY is not set", (work / "scan-comment.md").read_text(encoding="utf-8"))
            self.assertEqual((work / "scan-result.txt").read_text(encoding="utf-8"), "not scanned")

    def test_refused_files_fail_the_scan_and_the_key_never_appears(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "manifest.json").write_text(json.dumps({"files": [], "refused": [
                {"path": "translations/x.exe", "reason": "only .tsv"}]}), encoding="utf-8")
            clean, _ = vs.run(work, KEY)
            self.assertFalse(clean)
            for name in ("scan-comment.md", "scan.json", "scan-result.txt"):
                self.assertNotIn(KEY, (work / name).read_text(encoding="utf-8"))
        result = self.client(FakeVT(OSError("boom " + KEY))).scan("translations/fr.tsv", b"x")
        self.assertNotIn(KEY, result.detail)

    def test_a_lookup_asks_only_for_the_hash_and_never_uploads(self):
        """The record's check of a file it already lists clean: GET /files/{sha256}, nothing sent. A file VirusTotal
        does not know, or flags, or any error, is not a pass."""
        digest = hashlib.sha256(b"data").hexdigest()
        fake = FakeVT(file_report())
        result = self.client(fake).lookup("translations/fr.tsv", digest)
        self.assertEqual((result.status, result.sha256), ("clean", digest))
        self.assertEqual([(c[0], c[1], c[3]) for c in fake.calls],
                         [("GET", "https://www.virustotal.com/api/v3/files/" + digest, None)])
        fake = FakeVT(file_report({"Bad": {"category": "malicious", "result": "Trojan.X"}}, {"malicious": 1}))
        self.assertEqual(self.client(fake).lookup("translations/fr.tsv", digest).status, "flagged")
        for answer in ((404, {"error": {"code": "NotFoundError"}}), (401, {}), (500, {}), (200, {}), OSError("down")):
            with self.subTest(answer=answer):
                fake = FakeVT(answer)
                self.assertEqual(self.client(fake).lookup("translations/fr.tsv", digest).status, "not scanned")
                self.assertEqual([c[0] for c in fake.calls], ["GET"])
        fake = FakeVT()
        self.assertEqual(self.client(fake).lookup("translations/fr.tsv", "../x").status, "not scanned")
        self.assertEqual(fake.calls, [])

    def test_a_file_name_is_shown_on_one_line_without_backticks(self):
        text = vs.comment([vs.Result(BAD_NAME, "0" * 64, "clean")], [{"path": BAD_NAME, "reason": "x"}], False)
        self.assertNotIn("\n## Injected", text)
        self.assertNotIn("`code`", text)
        self.assertNotIn("y" * 200, text)

    def test_redirects_are_never_followed(self):
        with self.assertRaises(vs.NotScanned):
            vs._HostOnly().redirect_request(None, None, 302, "", {}, "https://elsewhere.example/")

    def test_no_key_in_the_source(self):
        source = (ROOT / "scripts" / "virustotal_scan.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("VT_API_KEY"', source)
        self.assertNotRegex(source, r"x-apikey\"?\s*:\s*\"[0-9a-f]{20,}")
        self.assertEqual(set(re.findall(r"https://([A-Za-z0-9.-]+)", source)), {"www.virustotal.com"} | set())


# ------------------------------------------------------------------------------------------ the collector
class CollectorTests(unittest.TestCase):
    """scripts/translation_pr_files.py fetch-pr: the pull request's files read by blob SHA, as data, at the event's
    head only (GitHub mocked)."""
    REPO = "Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher"
    HEAD = "a" * 40

    def event(self, association="NONE"):
        return {"pull_request": {"number": 7, "author_association": association,
                                 "head": {"sha": self.HEAD, "repo": {"full_name": "someone/fork"}}},
                "repository": {"full_name": self.REPO}}

    @staticmethod
    def blob_sha(data: bytes) -> str:
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def listing(self, contents, status="added"):
        return [{"filename": path, "status": status, "sha": self.blob_sha(data)} for path, data in contents.items()]

    def fake_get(self, files, contents, heads=()):
        """GitHub's API, read-only: the head (asked before and after), the changed files and their blobs."""
        asked, heads = [], list(heads)
        blobs = {self.blob_sha(data): data for data in contents.values()}

        def get(url, token, accept="application/vnd.github+json", limit=None):
            asked.append(url)
            self.assertTrue(url.startswith(f"{tp.API}/repos/{self.REPO}/"), url)     # never the fork's own API
            if url == f"{tp.API}/repos/{self.REPO}/pulls/7":
                return json.dumps({"head": {"sha": heads.pop(0) if heads else self.HEAD}}).encode("utf-8")
            if "/pulls/7/files" in url:
                return json.dumps(files if "page=1" in url else []).encode("utf-8")
            sha = url.rsplit("/git/blobs/", 1)[-1]
            if sha in blobs:
                data = blobs[sha]
                reply = json.dumps({"sha": sha, "size": len(data), "encoding": "base64",
                                    "content": base64.encodebytes(data).decode()}).encode("utf-8")
                return reply[:limit + 1] if limit else reply
            raise AssertionError(url)
        return get, asked

    @staticmethod
    def blobs_read(asked):
        return [url for url in asked if "/git/blobs/" in url]

    def collect(self, files, contents=None, association="NONE", heads=()):
        get, asked = self.fake_get(files, contents or {}, heads)
        with tempfile.TemporaryDirectory() as tmp:
            manifest = tp.collect_pr(self.event(association), Path(tmp), "token", get)
            stored = {f["path"]: (Path(tmp) / f["local"]).read_bytes() for f in manifest["files"]}
        return manifest, asked, stored

    def test_pr_files_are_fetched_as_data_and_others_refused(self):
        good = make()
        contents = {"translations/fr.tsv": good, "translations/evil.exe": b"MZ",
                    "translations/big.tsv": b"a" * (vt.MAX_BYTES + 10)}
        files = self.listing(contents) + [{"filename": "translations/README.md", "status": "modified", "sha": "c" * 40},
                                          {"filename": "translations/de.tsv", "status": "removed", "sha": "d" * 40}]
        manifest, asked, stored = self.collect(files, contents)
        self.assertEqual([f["path"] for f in manifest["files"]], ["translations/fr.tsv"])
        self.assertEqual(manifest["files"][0]["local"], "files/000.tsv")
        self.assertEqual(manifest["files"][0]["sha256"], hashlib.sha256(good).hexdigest())
        self.assertEqual(stored, {"translations/fr.tsv": good})
        refused = {r["path"] for r in manifest["refused"]}
        self.assertEqual(refused, {"translations/evil.exe", "translations/README.md", "translations/de.tsv",
                                   "translations/big.tsv"})
        self.assertEqual(len(self.blobs_read(asked)), 2)               # fr.tsv and big.tsv: evil.exe never
        self.assertIn("larger than 2 MB", " ".join(r["reason"] for r in manifest["refused"]))
        manifest, asked, _stored = self.collect(files, contents, "OWNER")
        self.assertEqual({s["path"] for s in manifest["skipped"]}, {"translations/README.md", "translations/de.tsv"})
        self.assertEqual(manifest["removed"], ["translations/de.tsv"])

    def test_a_pull_request_that_changes_anything_else_is_refused_without_echoing_it(self):
        contents = {"translations/fr.tsv": make()}
        files = self.listing(contents) + [{"filename": "src/vf2_patcher.py", "status": "modified", "sha": "c" * 40}]
        for association in ("NONE", "OWNER"):
            with self.subTest(association=association):
                manifest, asked, _stored = self.collect(files, contents, association)
                self.assertEqual([r["path"] for r in manifest["refused"]], [tp.OUTSIDE])
                self.assertNotIn("vf2_patcher", json.dumps(manifest))
                self.assertEqual(len(self.blobs_read(asked)), 1)

    def test_the_head_must_be_the_events_before_and_after_reading(self):
        contents = {"translations/fr.tsv": make()}
        for heads in (["b" * 40], [self.HEAD, "b" * 40]):
            with self.subTest(heads=heads):
                with self.assertRaises(tp.HeadMoved):
                    self.collect(self.listing(contents), contents, heads=heads)

    def test_the_event_must_be_usable(self):
        good = self.event()
        bad = []
        for change in ({"number": "7"}, {"number": True}, {"number": 7.0}, {"number": 0},
                       {"head": {"sha": "x"}}, {"head": {"sha": self.HEAD + "\n"}}, {"head": self.HEAD}):
            event = json.loads(json.dumps(good))
            event["pull_request"].update(change)
            bad.append(event)
        event = json.loads(json.dumps(good))
        event["repository"]["full_name"] = "a/b; rm"
        bad += [event, {}, {"pull_request": None}, []]
        for event in bad:
            with self.subTest(event=event):
                with self.assertRaises(tp.Unusable):
                    tp.collect_pr(event, Path("."), "token", lambda *a, **k: self.fail("GitHub was asked"))

    # translations/manifest.json, the record of the files scanned clean (scripts/translation_record.py), is not a
    # translation. Only the event's own author_association, exactly OWNER, MEMBER or COLLABORATOR, lets a pull
    # request commit it (the record is checked again on main by translation-record.yml); it is never downloaded.
    RECORD_ADDED = [{"filename": "translations/manifest.json", "status": "added", "sha": "e" * 40}]

    def collect_record(self, files, association):
        manifest, asked, _stored = self.collect(files, {}, association)
        self.assertEqual(manifest["files"], [])
        self.assertEqual(self.blobs_read(asked), [])                     # never downloaded
        return manifest

    def test_the_owner_member_or_collaborator_may_commit_the_scan_record(self):
        for association in ("OWNER", "MEMBER", "COLLABORATOR"):
            with self.subTest(association=association):
                manifest = self.collect_record(self.RECORD_ADDED, association)
                self.assertEqual(manifest["refused"], [])
                self.assertEqual([s["path"] for s in manifest["skipped"]], ["translations/manifest.json"])

    def test_anyone_elses_scan_record_is_refused(self):
        for association in ("CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER", "MANNEQUIN", "NONE", "owner",
                            " OWNER", "OWNER ", "", None, ["OWNER"], "missing"):
            with self.subTest(association=repr(association)):
                get, asked = self.fake_get(self.RECORD_ADDED, {})
                event = self.event(association)
                if association == "missing":
                    del event["pull_request"]["author_association"]
                with tempfile.TemporaryDirectory() as tmp:
                    manifest = tp.collect_pr(event, Path(tmp), "token", get)
                self.assertEqual([r["path"] for r in manifest["refused"]], ["translations/manifest.json"])
                self.assertEqual(manifest["skipped"], [])
                self.assertEqual(self.blobs_read(asked), [])

    def test_a_rename_onto_the_scan_record_is_refused_whoever_does_it(self):
        renamed = [{"filename": "translations/manifest.json", "status": "renamed", "sha": "e" * 40,
                    "previous_filename": "translations/fr.tsv"}]
        for association in ("OWNER", "MEMBER", "COLLABORATOR", "NONE"):
            with self.subTest(association=association):
                manifest = self.collect_record(renamed, association)
                self.assertEqual([r["path"] for r in manifest["refused"]], ["translations/manifest.json"])
                self.assertEqual(manifest["skipped"], [])

    def test_the_owners_readme_and_removals_follow_the_same_exact_rule(self):
        files = [{"filename": "translations/README.md", "status": "modified", "sha": "c" * 40},
                 {"filename": "translations/de.tsv", "status": "removed", "sha": "d" * 40}]
        for association in ("owner", " OWNER", None, ["OWNER"]):
            with self.subTest(association=repr(association)):
                manifest, asked, _stored = self.collect(files, {}, association)
                self.assertEqual({r["path"] for r in manifest["refused"]},
                                 {"translations/README.md", "translations/de.tsv"})
                self.assertEqual(manifest["skipped"], [])

    def test_the_collector_keeps_a_renamed_files_old_path_and_refuses_a_bad_one(self):
        """Codex (the Virtual Villagers Fun Patcher's #1029): a rename also takes the old path away, so the old path
        must be a translation file too; it is pull request text, so a bad one is never echoed."""
        data = make()
        files = [{"filename": "translations/fr-ana.tsv", "status": "renamed", "sha": self.blob_sha(data),
                  "previous_filename": "translations/fr.tsv"},
                 {"filename": "translations/de.tsv", "status": "renamed", "sha": self.blob_sha(data),
                  "previous_filename": "src/vf2_patcher.py"},
                 {"filename": "translations/it.tsv", "status": "renamed", "sha": self.blob_sha(data),
                  "previous_filename": "translations/README.md"}]
        listed, asked, _stored = self.collect(files, {"translations/fr-ana.tsv": data}, "OWNER")
        self.assertEqual([(f["path"], f["previous"]) for f in listed["files"]],
                         [("translations/fr-ana.tsv", "translations/fr.tsv")])
        self.assertEqual([r["path"] for r in listed["refused"]], ["translations/de.tsv", "translations/it.tsv"])
        for refused in listed["refused"]:
            self.assertIn("renamed from a file that is not", refused["reason"])
        self.assertNotIn("vf2_patcher", json.dumps(listed))                 # the bad old path is never echoed
        self.assertEqual(len(self.blobs_read(asked)), 1)
        # Only the owner removes translation files, and a rename removes the old one.
        listed, _asked, _stored = self.collect(files[:1], {"translations/fr-ana.tsv": data}, "NONE")
        self.assertEqual(listed["files"], [])
        self.assertIn("only the owner removes translation files", listed["refused"][0]["reason"])

    # translations/manifest.json, the record of the files scanned clean (scripts/translation_record.py), is not a
    # translation. Only the event's own author_association, exactly OWNER, MEMBER or COLLABORATOR, lets a pull
    # request commit it (the record is checked again on main by translation-record.yml); it is never downloaded.
    RECORD_ADDED = [{"filename": "translations/manifest.json", "status": "added"}]

    def collect_record(self, files, event):
        get, asked = self.fake_get(files, {})
        with tempfile.TemporaryDirectory() as tmp:
            manifest = tp.collect_pr(event, Path(tmp), "token", get)
        self.assertEqual(manifest["files"], [])
        self.assertFalse(any("manifest.json" in url for url in asked))      # never downloaded
        return manifest

    def test_the_owner_member_or_collaborator_may_commit_the_scan_record(self):
        for association in ("OWNER", "MEMBER", "COLLABORATOR"):
            with self.subTest(association=association):
                self.assertEqual(self.record_case({"about": "x", "files": {"fr.tsv": self.entry(make())}},
                                                  association=association), ([], ["translations/manifest.json"]))

    def test_anyone_elses_scan_record_is_refused(self):
        events = [(repr(value), self.event(value)) for value in
                  ("CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER", "MANNEQUIN", "NONE", "owner", " OWNER",
                   "OWNER ", "", None, ["OWNER"])]
        missing = self.event()
        del missing["pull_request"]["author_association"]
        events.append(("missing", missing))
        for label, event in events:
            with self.subTest(association=label):
                manifest = self.collect_record(self.RECORD_ADDED, event)
                self.assertEqual([r["path"] for r in manifest["refused"]], ["translations/manifest.json"])
                self.assertEqual(manifest["skipped"], [])

    def test_a_rename_onto_the_scan_record_is_refused_whoever_does_it(self):
        renamed = [{"filename": "translations/manifest.json", "status": "renamed",
                    "previous_filename": "translations/fr.tsv"}]
        for association in ("OWNER", "MEMBER", "COLLABORATOR", "NONE"):
            with self.subTest(association=association):
                manifest = self.collect_record(renamed, self.event(association))
                self.assertEqual([r["path"] for r in manifest["refused"]], ["translations/manifest.json"])
                self.assertEqual(manifest["skipped"], [])

    # The owner's changed record is downloaded and checked against the folder as it is after the merge (the default
    # branch's files with the pull request's changes): every entry names a translation file that is there, with
    # its SHA-256 and "clean"; an entry that is new or changed must be for a file already on the default branch,
    # untouched by the pull request (translation-record.yml scanned it there). translation-record.yml then looks
    # every kept hash up on VirusTotal again after the merge.
    @staticmethod
    def entry(data: bytes, **over) -> dict:
        entry = {"sha256": hashlib.sha256(data).hexdigest(), "scanned": "2026-11-02T12:00:00Z", "verdict": "clean",
                 "engines": 70, "game": "vf2", "language": "Français", "code": "fr", "translator": "Marie",
                 "test": False, "changed": "2026-11-02T12:00:00Z"}
        entry.update(over)
        return entry

    def record_case(self, record, extra=(), extra_contents=None, association="OWNER"):
        """(refused reasons, skipped paths) for a pull request that changes translations/manifest.json to `record`
        (a dict, or bytes as they are) and `extra` listing items, against a default branch with fr.tsv and de.tsv
        where only fr.tsv is recorded."""
        root = Path(tempfile.mkdtemp(prefix="vf2-base-", dir=os.environ.get("TEMP") or None))
        self.addCleanup(shutil.rmtree, root, True)
        folder = root / "translations"
        folder.mkdir()
        (folder / "fr.tsv").write_bytes(make())
        (folder / "de.tsv").write_bytes(make(code="de", language="Deutsch"))
        (folder / "manifest.json").write_text(json.dumps({"about": "x", "files": {"fr.tsv": self.entry(make())}}),
                                              encoding="utf-8")
        data = record if isinstance(record, bytes) else json.dumps(record).encode("utf-8")
        contents = {"translations/manifest.json": data, **(extra_contents or {})}
        files = self.listing({"translations/manifest.json": data}, "modified") + list(extra)
        get, asked = self.fake_get(files, contents)
        with tempfile.TemporaryDirectory() as tmp:
            manifest = tp.collect_pr(self.event(association), Path(tmp), "token", get, root=root)
        return [r["reason"] for r in manifest["refused"]], [s["path"] for s in manifest["skipped"]]

    def test_the_owners_record_is_checked_against_the_files(self):
        fr, de = make(), make(code="de", language="Deutsch")
        it = make(code="it", language="Italiano")
        ok = {"about": "x", "files": {"fr.tsv": self.entry(fr), "de.tsv": self.entry(de, code="de")}}
        for association in ("OWNER", "MEMBER", "COLLABORATOR"):
            self.assertEqual(self.record_case(ok, association=association), ([], ["translations/manifest.json"]))
        self.assertEqual(self.record_case({"about": "x", "files": {}})[0], [])          # recording nothing is fine
        added_it = self.listing({"translations/it.tsv": it})
        changed_fr = self.listing({"translations/fr.tsv": make(translator="Ann")}, "modified")
        removed_de = [{"filename": "translations/de.tsv", "status": "removed", "sha": "d" * 40}]
        bad = {
            "a file that is not there": ({"files": {"es.tsv": self.entry(fr)}}, (), None),
            "another SHA-256": ({"files": {"fr.tsv": self.entry(de)}}, (), None),
            "not clean": ({"files": {"fr.tsv": self.entry(fr, verdict="flagged")}}, (), None),
            "a device name": ({"files": {"con.tsv": self.entry(fr)}}, (), None),
            "a path": ({"files": {"../fr.tsv": self.entry(fr)}}, (), None),
            "no scan date": ({"files": {"fr.tsv": self.entry(fr, scanned="")}}, (), None),
            "no engines": ({"files": {"fr.tsv": self.entry(fr, engines=0)}}, (), None),
            "a file added by the pull request": ({"files": {"it.tsv": self.entry(it)}}, added_it,
                                                 {"translations/it.tsv": it}),
            "the old SHA-256 of a changed file": ({"files": {"fr.tsv": self.entry(fr)}}, changed_fr,
                                                  {"translations/fr.tsv": make(translator="Ann")}),
            "the new SHA-256 of a changed file": ({"files": {"fr.tsv": self.entry(make(translator="Ann"))}},
                                                  changed_fr, {"translations/fr.tsv": make(translator="Ann")}),
            "a removed file": ({"files": {"de.tsv": self.entry(de)}}, removed_de, None),
            "not JSON": (b"{not json", (), None),
            "not a record": ({"files": []}, (), None),
        }
        for label, (record, extra, contents) in bad.items():
            with self.subTest(label):
                refused, skipped = self.record_case(record, extra, contents)
                self.assertTrue(any(r.startswith("`translations/manifest.json`") for r in refused), refused)
                self.assertNotIn("translations/manifest.json", skipped)

    def test_only_api_github_com_is_asked(self):
        with self.assertRaises(tp.Unusable):
            tp.api_get("https://example.com/x", "t")
        with self.assertRaises(tp.Unusable):
            tp.api_get("http://api.github.com/x", "t")


class CheckCommandTests(unittest.TestCase):
    """The four commands as translations.yml runs them, GitHub mocked (no secrets, nothing written to GitHub)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vf2-check-", dir=os.environ.get("TEMP") or None))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.work = self.tmp / "work"
        self.collector = CollectorTests()
        self.event = self.collector.event()
        (self.tmp / "event.json").write_text(json.dumps(self.event), encoding="utf-8")
        self.saved = dict(os.environ)
        self.addCleanup(self.restore)
        os.environ.update(WORK=str(self.work), GITHUB_EVENT_PATH=str(self.tmp / "event.json"), GH_TOKEN="token")
        for name in ("GITHUB_STEP_SUMMARY", "VT_API_KEY", "SCANNED"):
            os.environ.pop(name, None)

    def restore(self):
        os.environ.clear()
        os.environ.update(self.saved)

    def run_all(self, contents, files=None, heads=()):
        get, _asked = self.collector.fake_get(files or self.collector.listing(contents), contents, heads)
        codes = [tp.main(["fetch-pr"], get=get)]
        if codes[0] == 0:
            codes.append(tp.main(["shape"]))
            if codes[1] == 0:
                codes.append(tp.main(["validate"]))
        outcomes = [{0: "success", 1: "failure"}.get(code, "failure") for code in codes] + ["skipped"] * (3 - len(codes))
        os.environ.update(FETCH=outcomes[0], SHAPE=outcomes[1], VALIDATE=outcomes[2])
        self.assertEqual(tp.main(["result"]), 0)
        return codes, tpc.read_result(self.work / "result" / "result.json", CollectorTests.HEAD)

    # translations/de.tsv: the default branch has no German file, so nobody's file is replaced (fr.tsv is there).
    def test_a_good_file_passes_without_a_virustotal_key(self):
        codes, result = self.run_all({"translations/de.tsv": make(code="de", language="Deutsch")})
        self.assertEqual(codes, [0, 0, 0])
        self.assertEqual((result["pr"], tpc.template_for(result)), (7, "passed"))
        self.assertIn("### File check", result["report"])
        self.assertIn("### Translation check: passed", result["report"])
        self.assertIn("translation-record", result["report"])

    def test_a_bad_shape_stops_before_the_validator(self):
        codes, result = self.run_all({"translations/fr.exe": b"MZ"})
        self.assertEqual(codes, [0, 1])
        self.assertEqual(tpc.template_for(result), "shape")
        self.assertFalse((self.work / "validate-comment.md").exists())

    def test_an_email_is_refused_and_never_repeated(self):
        data = make(translations=("Jouer avec a.b@example.com", GOOD[1], GOOD[2]), code="de", language="Deutsch")
        codes, result = self.run_all({"translations/de.tsv": data})
        self.assertEqual(codes, [0, 0, 1])
        self.assertEqual(tpc.template_for(result), "validate")
        self.assertNotIn("a.b@example.com", result["report"])

    def test_a_file_name_is_shown_on_one_line_without_backticks(self):
        """A refused file's name reaches the log and the step summary printable, on one line, without backticks and
        at most 120 letters (as the Virtual Villagers Fun Patcher's show())."""
        summary = self.tmp / "summary.md"
        os.environ["GITHUB_STEP_SUMMARY"] = str(summary)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            codes, result = self.run_all({BAD_NAME: b"MZ"})
        self.assertEqual(codes, [0, 1])
        for text in (out.getvalue(), summary.read_text(encoding="utf-8"), result["report"]):
            self.assertNotIn("\n## Injected", text)
            self.assertNotIn("`code`", text)
            self.assertNotIn("y" * 200, text)
        work = self.tmp / "validate"
        work.mkdir()
        (work / "manifest.json").write_text(json.dumps({"mode": "pr", "files": [], "refused": [
            {"path": BAD_NAME, "reason": BAD_NAME + ": ```\n## Also injected"}]}), encoding="utf-8")
        self.assertFalse(vt.run(work, None))
        text = (work / "validate-comment.md").read_text(encoding="utf-8")
        self.assertIn(f"**{vt.shown(BAD_NAME)}**: refused", text)
        self.assertNotIn("\n## Injected", text)                    # the reason stays one line inside its code block
        self.assertNotIn("\n## Also injected", text)

    def test_a_submitted_file_is_never_run_or_imported(self):
        """Files that would leave a marker if anything ran or imported them go through the pull request check, the
        validator's own command line (`python -I`) and the record; no marker."""
        marker = self.tmp / "ran.txt"
        code = f"import pathlib; pathlib.Path({str(marker)!r}).write_text('ran')"
        python = (code + "\n").encode("utf-8")
        inside = make(translations=(code, GOOD[1], GOOD[2]), code="de", language="Deutsch")
        self.run_all({"translations/de.tsv": inside, "translations/it.tsv": python})
        for name in ("vf2_translation_format.py", "sitecustomize.py", "json.py"):
            (self.work / name).write_bytes(python)              # beside the files, under names Python imports
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        done = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "validate_translation.py"), str(self.work)],
                              cwd=self.work, env=env, capture_output=True, text=True, timeout=300)
        self.assertIn(done.returncode, (0, 1), done.stdout + done.stderr)
        root = self.tmp / "repo"
        (root / "translations").mkdir(parents=True)
        (root / "translations" / "de.tsv").write_bytes(inside)
        (root / "translations" / "it.tsv").write_bytes(python)
        (root / "translations" / "de.py").write_bytes(python)
        rec.record(root, scanner=RecordScanner(), last_change=lambda r, root: "")
        self.assertFalse(marker.exists())

    def test_a_moved_head_is_a_failed_fetch(self):
        codes, result = self.run_all({"translations/fr.tsv": make()}, heads=["b" * 40])
        self.assertEqual(codes, [1])
        self.assertEqual(tpc.template_for(result), "fetch")
        self.assertFalse((self.work / "manifest.json").exists())

    def test_unusable_input_is_exit_2(self):
        self.assertEqual(tp.main(["shape"]), 2)                     # nothing fetched
        self.assertEqual(tp.main(["nothing"]), 2)
        (self.tmp / "event.json").write_text("{}", encoding="utf-8")
        self.assertEqual(tp.main(["result"]), 2)
        self.assertFalse((self.work / "result" / "result.json").exists())


# ------------------------------------------------------------------------------------------ the guide
WARNING = (
    "This button allows you to share your game translation to the patcher's Public Github. IF ACCEPTED, everyone "
    "who uses this patcher will be able to see your translation in the game and your username will be included in "
    "the credits. Please DO NOT put ANY PRIVATE DETAILS YOU DO NOT WANT TO MAKE PUBLIC!",
    "Email addresses are never saved and are rejected from translation files.",
    "This feature is meant to be a community collaboration tool for game modding only.",
    "You will need a Github account to proceed. Continue?",
)


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.text = README.read_text(encoding="utf-8")

    def test_the_share_warning_is_there_word_for_word(self):
        for sentence in WARNING:
            with self.subTest(sentence=sentence[:40]):
                self.assertIn("> " + sentence, self.text)
        self.assertIn("Please DO NOT put ANY PRIVATE DETAILS YOU DO NOT WANT TO MAKE PUBLIC!", self.text)
        self.assertEqual(vs.MISSING_KEY.count("@"), 0)
        self.assertEqual(tf.EMAIL_MESSAGE, WARNING[1])

    def test_the_easy_way_and_the_credit(self):
        for words in ("Add file → Upload files", "pull request automatically", "any text editor", "Make a translation",
                      "@translator", "Never put an email address in it", "accept-translation", "<language code>.tsv"):
            self.assertIn(words, self.text)

    def test_the_owner_accepts_by_merging(self):
        flat = " ".join(self.text.split())
        self.assertIn("The **accept-translation** label does nothing on a pull request", flat)
        self.assertIn("the owner accepts a translation by merging it", flat)
        self.assertIn("translations-comment.yml", flat)
        self.assertIn("accepts `manifest.json` only from the owner and collaborators", flat)

    def test_virustotal_is_disclosed(self):
        self.assertRegex(self.text, r"sent to VirusTotal")
        self.assertIn("VirusTotal's\npartners", self.text)
        self.assertIn("never to put\nprivate details", self.text)

    def test_no_email_address_in_the_guide(self):
        self.assertFalse(tf.contains_email(self.text))
        self.assertNotIn("@example", self.text)

    def test_the_folder_holds_only_the_guide_and_language_files(self):
        for path in (ROOT / "translations").iterdir():
            if path.name not in ("README.md", "manifest.json"):     # the guide; the record the workflow writes
                self.assertEqual(vt.pre_check("translations/" + path.name, path.read_bytes()), "", path.name)
                self.assertTrue(vt.check_file("translations/" + path.name, path.read_bytes())[0], path.name)


# ------------------------------------------------------------------------------------------ the workflow
class WorkflowTests(unittest.TestCase):
    """translations.yml: the plain pull_request event, read-only, no secrets (the Virtual Villagers Fun Patcher's
    #1034). tests/test_translation_pr_comment.py checks translations-comment.yml, which comments the result."""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")
        self.body = self._without_comments(WORKFLOW)

    @staticmethod
    def _without_comments(path: Path) -> str:
        text = path.read_text(encoding="utf-8")
        return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))

    def test_triggers(self):
        self.assertRegex(self.body, r"(?m)^on:\n  pull_request:\n    types: \[opened, synchronize, reopened\]"
                                    r"\n    paths: \[\"translations/\*\*\"\]\n\n")
        self.assertNotIn("pull_request_target", self.body)
        self.assertNotRegex(self.body, r"(?m)^  (push|workflow_dispatch|issues|workflow_run):")
        self.assertNotIn("labeled", self.body)                        # no label path: merging accepts

    def test_read_only_permissions_and_no_secrets(self):
        top = re.search(r"(?m)^permissions:\n((?:  .*\n)+)", self.body + "\n").group(1)
        self.assertEqual(top.split(), ["contents:", "read", "pull-requests:", "read"])
        self.assertEqual(len(re.findall(r"(?m)^\s*permissions:", self.body)), 1)   # no job widens them
        self.assertNotRegex(self.body, r":\s*write\b")
        self.assertNotRegex(self.body, ANY_SECRET)
        self.assertNotIn("VT_API_KEY", self.body)

    def test_the_secrets_checks_see_every_form(self):
        for text in ("${{ secrets.VT_API_KEY }}", "${{ secrets['VT_API_KEY'] }}", '${{ secrets["VT_API_KEY"] }}',
                     "${{ secrets [ 'X' ] }}", "${{ toJSON(secrets) }}"):
            self.assertRegex(text, ANY_SECRET)
        for text in ("${{ secrets['VT_API_KEY'] }}", '${{ secrets["VT_API_KEY"] }}', "${{ toJSON(secrets) }}"):
            self.assertRegex(text, UNCOUNTED_SECRET)
            self.assertNotIn("secrets.VT_API_KEY", text)
        self.assertNotRegex("${{ secrets.VT_API_KEY }}", UNCOUNTED_SECRET)
        for forbidden in ("gh pr", "gh api", "gh issue", "git push", "git commit", "git config", "gh workflow run",
                          "accept-translation"):
            self.assertNotIn(forbidden, self.body)

    def test_a_run_waits_for_the_older_run_of_the_same_pull_request(self):
        # Each run's result names the commit it read (the event's head; the script fails when the pull request
        # moved), and the comment workflow comments it only while it is the pull request's head.
        self.assertRegex(self.body, r"(?m)^concurrency:\n  group: translations-\$\{\{ github\.event\.pull_request\.number "
                                    r"\}\}\n  cancel-in-progress: false\n")
        self.assertNotIn("gh pr merge", self.body)

    def test_never_checks_out_or_runs_the_pull_request(self):
        self.assertEqual(re.findall(r"\bref: (.+)", self.body), ["${{ github.event.repository.default_branch }}"])
        self.assertNotRegex(self.body, r"head\.ref|head_ref|head\.sha|refs/pull|merge_commit_sha|base\.sha")
        self.assertEqual(len(re.findall(r"actions/checkout@[0-9a-f]{40} # v4\.", self.body)), 1)
        self.assertEqual(self.body.count("persist-credentials: false"), 1)
        self.assertNotRegex(self.body, r"\b(pip install|npm|make)\b")
        runs = re.findall(r"(?m)^\s+run: (.*)$", self.body)
        self.assertEqual(runs, [f"python -I scripts/translation_pr_files.py {command}"
                                for command in ("fetch-pr", "shape", "validate", "result")])

    def test_no_pr_text_in_a_shell(self):
        # Expressions in run: blocks are pasted into the script before the shell sees it; only
        # env: may carry them. Find every ${{ }} and check it is not inside a run block.
        in_run = False
        run_indent = 0
        for line in self.body.splitlines():
            stripped = line.lstrip()
            indent = len(line) - len(stripped)
            if in_run and stripped and indent <= run_indent:
                in_run = False
            if re.match(r"-?\s*run:", stripped):
                in_run, run_indent = True, indent
                self.assertNotIn("${{", line)
                continue
            if in_run:
                self.assertNotIn("${{", line, line)
        for field in ("title", "body", "head", "user.login", "label", "author_association"):
            self.assertNotIn("pull_request." + field, self.body)

    def test_the_shape_runs_first_and_the_result_is_always_kept(self):
        steps = self.body.split("\n      - ")
        names = [s.split("\n", 1)[0] for s in steps]
        index = {key: next(i for i, n in enumerate(names) if key in n) for key in
                 ("Fetch the changed", "Check each file's shape", "Validate with", "Write the result",
                  "Keep the result")}
        self.assertEqual(list(index.values()), sorted(index.values()))
        for key in ("Fetch the changed", "Check each file's shape", "Validate with"):
            self.assertNotIn("if:", steps[index[key]])              # each runs only when the one before passed
        result = steps[index["Write the result"]]
        self.assertIn("if: always()", result)
        for line in ("FETCH: ${{ steps.fetch.outcome }}", "SHAPE: ${{ steps.shape.outcome }}",
                     "VALIDATE: ${{ steps.validate.outcome }}"):
            self.assertIn(line, result)
        keep = steps[index["Keep the result"]]
        self.assertRegex(keep, r"uses: actions/upload-artifact@[0-9a-f]{40} # v4\.")
        for line in ("if: always()", "name: translation-check-result",
                     "path: ${{ runner.temp }}/translations/result/result.json", "if-no-files-found: error"):
            self.assertIn(line, keep)
        fetch = steps[index["Fetch the changed"]]
        self.assertIn("GH_TOKEN: ${{ github.token }}", fetch)
        self.assertEqual(self.body.count("GH_TOKEN"), 1)

    def test_no_email_in_the_workflow(self):
        self.assertNotRegex(self.text, r"user\.email|@users\.noreply|@[a-z0-9-]+\.(com|org|net)")

    def test_actions_match_the_record_workflow(self):
        record_yml = (ROOT / ".github" / "workflows" / "translation-record.yml").read_text(encoding="utf-8")
        for action in ("actions/checkout", "actions/setup-python", "actions/upload-artifact"):
            self.assertEqual(re.search(re.escape(action) + r"@(\S+)", self.body).group(1),
                             re.search(re.escape(action) + r"@(\S+)", record_yml).group(1))

    def test_yaml_structure(self):
        if yaml is None:
            self.skipTest("PyYAML is not installed; the text checks above cover the workflow")
        doc = yaml.safe_load(self.text)
        self.assertEqual(doc["name"], "Translations")
        self.assertEqual(doc.get("on", doc.get(True)), {"pull_request": {"types": ["opened", "synchronize", "reopened"],
                                                                         "paths": ["translations/**"]}})
        self.assertEqual(doc["permissions"], {"contents": "read", "pull-requests": "read"})
        self.assertEqual(list(doc["jobs"]), ["check"])
        job = doc["jobs"]["check"]
        self.assertNotIn("permissions", job)
        self.assertEqual([s.get("id") for s in job["steps"] if s.get("id")], ["fetch", "shape", "validate"])
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout"):
                self.assertEqual(step["with"], {"ref": "${{ github.event.repository.default_branch }}",
                                                "persist-credentials": False})
            self.assertNotIn("${{", step.get("run", ""))
            for value in list((step.get("env") or {}).values()) + list((step.get("with") or {}).values()):
                self.assertNotRegex(str(value), ANY_SECRET)


# ------------------------------------------------------------------------------------------ the record
class RecordScanner:
    """VirusTotal stand-in for the record: `flagged` hashes are flagged, every other file is clean; a hash lookup
    (`looked`) answers `lookups` (a hash: a status) or clean."""

    def __init__(self, flagged=(), lookups=None):
        self.flagged, self.paths, self.looked, self.lookups = set(flagged), [], [], dict(lookups or {})

    def scan(self, path, data):
        self.paths.append(path)
        sha = hashlib.sha256(data).hexdigest()
        if sha in self.flagged:
            return vs.Result(path, sha, "flagged", ["EngineB (Trojan.X)"], engine_count=70)
        return vs.Result(path, sha, "clean", engine_count=70)

    def lookup(self, path, sha):
        self.looked.append(path)
        status = self.lookups.get(sha, "clean")
        return vs.Result(path, sha, status, ["EngineB (Trojan.X)"] if status == "flagged" else [],
                         detail="" if status == "clean" else "VirusTotal does not know this file",
                         engine_count=70 if status == "clean" else 0)


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="vf2-record-", dir=os.environ.get("TEMP") or None))
        self.folder = self.root / "translations"
        self.folder.mkdir()
        self.now = dt.datetime(2026, 11, 2, 12, 0, tzinfo=dt.timezone.utc)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def test_the_manifest_lists_only_clean_valid_files_and_rescans_only_new_hashes(self):
        (self.folder / "fr.tsv").write_bytes(make())
        (self.folder / "fr-zoe-ukasz.tsv").write_bytes(make(translator="Zoë Łukasz"))     # the credit's slug
        bad = make(code="de", language="Deutsch", translator="Kai")
        (self.folder / "de.tsv").write_bytes(bad)
        (self.folder / "es.tsv").write_bytes(make(code="es", language="Español", translator="ann@example.com"))
        (self.folder / "it.tsv").write_bytes(make(code="it", language="Italiano", translator="(TEST) Ann"))
        (self.folder / "README.md").write_text("# hi", encoding="utf-8")
        scanner = RecordScanner({hashlib.sha256(bad).hexdigest()})
        manifest, problems = rec.record(self.root, scanner=scanner, now=self.now, last_change=lambda r, root: "")
        self.assertEqual(sorted(manifest["files"]), ["fr-zoe-ukasz.tsv", "fr.tsv", "it.tsv"])
        self.assertEqual(manifest["files"]["fr-zoe-ukasz.tsv"]["translator"], "Zoë Łukasz")
        self.assertEqual(manifest["files"]["fr.tsv"], {
            "sha256": hashlib.sha256(make()).hexdigest(), "scanned": "2026-11-02T12:00:00Z", "verdict": "clean",
            "engines": 70, "game": "vf2", "language": "Français", "code": "fr", "translator": "Marie",
            "test": False, "changed": "2026-11-02T12:00:00Z"})
        self.assertTrue(manifest["files"]["it.tsv"]["test"])
        self.assertTrue(any(p.startswith("translations/de.tsv: flagged") for p in problems))
        self.assertTrue(any(p.startswith("translations/es.tsv: refused by the validator") for p in problems))
        self.assertNotIn("translations/es.tsv", scanner.paths)            # the validator first: never sent
        text = (self.folder / "manifest.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(text)["files"], manifest["files"])
        self.assertIn("Zoë Łukasz", text)                                  # UTF-8, not escaped
        # A file already recorded clean with the same SHA-256 is not scanned again; a changed one is.
        (self.folder / "fr.tsv").write_bytes(make(translator="Marie B"))
        again = RecordScanner({hashlib.sha256(bad).hexdigest()})
        manifest, _p = rec.record(self.root, scanner=again, now=self.now,
                                  last_change=lambda r, root: "2026-11-03T08:00:00Z")
        self.assertEqual(sorted(again.paths), ["translations/de.tsv", "translations/fr.tsv"])
        self.assertEqual(sorted(again.looked), ["translations/fr-zoe-ukasz.tsv", "translations/it.tsv"])  # kept
        self.assertEqual(manifest["files"]["fr.tsv"]["translator"], "Marie B")
        self.assertEqual(manifest["files"]["fr.tsv"]["changed"], "2026-11-03T08:00:00Z")

    def test_a_manifest_regenerated_before_the_merge_is_current_after_it(self):
        """A manifest regenerated before the merge (in a clone with the checked file in place, not yet committed:
        dated by the scan) is what the maintainer commits after merging.  translation-record then
        regenerates it on main, where the file has a commit date; the same bytes keep the date they were recorded
        with, so the committed manifest is current and the check passes (the Virtual Villagers Fun Patcher's
        #1029)."""
        (self.folder / "fr.tsv").write_bytes(make())
        before = dt.datetime(2026, 12, 1, 9, 0, tzinfo=dt.timezone.utc)
        first, _problems = rec.record(self.root, scanner=RecordScanner(), now=before, last_change=lambda r, root: "")
        text = (self.folder / "manifest.json").read_text(encoding="utf-8")
        self.assertEqual(first["files"]["fr.tsv"]["changed"], "2026-12-01T09:00:00Z")
        after = dt.datetime(2026, 12, 5, 9, 0, tzinfo=dt.timezone.utc)
        again = RecordScanner()
        rec.record(self.root, scanner=again, now=after, last_change=lambda r, root: "2026-12-04T10:00:00+00:00")
        self.assertEqual((again.paths, again.looked), ([], ["translations/fr.tsv"]))    # looked up, not uploaded
        self.assertEqual((self.folder / "manifest.json").read_text(encoding="utf-8"), text)
        # Changed bytes are a new entry, dated by their commit.
        (self.folder / "fr.tsv").write_bytes(make(translator="Zoé"))
        changed, _problems = rec.record(self.root, scanner=RecordScanner(), now=after,
                                        last_change=lambda r, root: "2026-12-04T10:00:00+00:00")
        self.assertEqual(changed["files"]["fr.tsv"]["changed"], "2026-12-04T10:00:00+00:00")

    def test_a_file_not_committed_as_it_is_has_no_commit_date(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
               "-c", "core.autocrlf=false"]
        subprocess.run(git + ["init", "-q"], cwd=self.root, check=True)
        path = self.folder / "fr.tsv"
        path.write_bytes(make())
        self.assertEqual(rec._last_change("translations/fr.tsv", self.root), "")          # untracked
        subprocess.run(git + ["add", "-A"], cwd=self.root, check=True)
        subprocess.run(git + ["commit", "-q", "-m", "x"], cwd=self.root, check=True)
        self.assertRegex(rec._last_change("translations/fr.tsv", self.root), r"^\d{4}-\d\d-\d\dT")
        path.write_bytes(path.read_bytes() + b"\r\n")
        self.assertEqual(rec._last_change("translations/fr.tsv", self.root), "")          # changed, not committed

    def test_without_a_virustotal_key_nothing_new_is_recorded(self):
        (self.folder / "fr.tsv").write_bytes(make())
        manifest, problems = rec.record(self.root, scanner=rec._NoKey(), last_change=lambda r, root: "")
        self.assertEqual(manifest["files"], {})
        self.assertIn("not scanned", problems[0])
        self.assertIn(vs.MISSING_KEY, problems[0])

    def test_the_record_leaves_the_guide_and_itself_alone(self):
        # translation-record.yml on main: README.md and manifest.json are not translations (the record a pull
        # request from the owner may commit, scripts/translation_pr_files.py); every .tsv beside them is recorded.
        (self.folder / "fr.tsv").write_bytes(make())
        (self.folder / "manifest.json").write_text('{"files": {}}\n', encoding="utf-8")
        (self.folder / "README.md").write_text("# Translations\n", encoding="utf-8")
        scanner = RecordScanner()
        manifest, problems = rec.record(self.root, scanner=scanner, now=self.now, last_change=lambda r, root: "")
        self.assertEqual((sorted(manifest["files"]), problems), (["fr.tsv"], []))
        self.assertEqual(scanner.paths, ["translations/fr.tsv"])

    def test_a_kept_entry_is_looked_up_again_and_a_forged_one_is_left_out(self):
        """A manifest entry with the file's own SHA-256 and "clean" is kept, but every run looks its hash up on
        VirusTotal again (GET /files/{sha256}, nothing uploaded): an entry VirusTotal does not know (a forged
        "clean") or flags is left out, as a failed scan is; without a key nothing is kept."""
        fr, de = make(), make(code="de", language="Deutsch")
        forged = {"sha256": hashlib.sha256(fr).hexdigest(), "scanned": "2026-11-02T12:00:00Z", "verdict": "clean",
                  "engines": 70, "changed": "2026-11-02T12:00:00Z"}
        kept = dict(forged, sha256=hashlib.sha256(de).hexdigest())
        for status in ("not scanned", "flagged"):
            with self.subTest(status=status):
                (self.folder / "fr.tsv").write_bytes(fr)
                (self.folder / "de.tsv").write_bytes(de)
                (self.folder / "manifest.json").write_text(json.dumps({"files": {"fr.tsv": forged, "de.tsv": kept}}),
                                                           encoding="utf-8")
                scanner = RecordScanner(lookups={forged["sha256"]: status})
                manifest, problems = rec.record(self.root, scanner=scanner, last_change=lambda r, root: "")
                self.assertEqual((sorted(manifest["files"]), scanner.paths), (["de.tsv"], []))
                self.assertEqual(sorted(scanner.looked), ["translations/de.tsv", "translations/fr.tsv"])
                self.assertTrue([p for p in problems if p.startswith("translations/fr.tsv:") and status in p], problems)
                self.assertEqual(manifest["files"]["de.tsv"]["scanned"], kept["scanned"])   # the same entry
        (self.folder / "manifest.json").write_text(json.dumps({"files": {"fr.tsv": forged, "de.tsv": kept}}),
                                                   encoding="utf-8")
        manifest, problems = rec.record(self.root, scanner=rec._NoKey(), last_change=lambda r, root: "")
        self.assertEqual(manifest["files"], {})
        self.assertTrue(all(vs.MISSING_KEY in p for p in problems), problems)

    def test_the_record_never_follows_a_link(self):
        """A translations/*.tsv that is a link (to anything) is never read: it is left out and named."""
        outside = self.root / "outside.tsv"
        outside.write_bytes(make())
        link = self.folder / "fr.tsv"
        patch = contextlib.nullcontext()
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):                 # Windows without the privilege: a stand-in link
            link.write_bytes(make())
            real = Path.is_symlink
            from unittest import mock
            patch = mock.patch.object(Path, "is_symlink", lambda self: self == link or real(self))
        scanner = RecordScanner()
        with patch:
            manifest, problems = rec.record(self.root, scanner=scanner, last_change=lambda r, root: "")
        self.assertEqual((manifest["files"], scanner.paths, scanner.looked), ({}, [], []))
        self.assertTrue(any(p.startswith("translations/fr.tsv:") and "link" in p for p in problems), problems)

    def test_there_is_no_stage_command_any_more(self):
        # It put a pull request's files in place for the label's accept job, which is gone: the pull request
        # check is read-only (the Virtual Villagers Fun Patcher's #1034) and the owner accepts by merging.
        self.assertFalse(hasattr(rec, "stage"))
        self.assertEqual(rec.main(["stage", "x"]), 2)

    def test_the_record_never_runs_a_file(self):
        text = (ROOT / "scripts" / "translation_record.py").read_text(encoding="utf-8")
        for call in ("exec(", "eval(", "os.system", "shell=True", "importlib", "pickle", "__import__"):
            self.assertNotIn(call, text)


class RecordWorkflowTests(unittest.TestCase):
    """.github/workflows/translation-record.yml: the Virtual Villagers Fun Patcher's translation-record.yml."""

    def setUp(self):
        self.path = ROOT / ".github" / "workflows" / "translation-record.yml"
        self.text = self.path.read_text(encoding="utf-8")

    def test_the_record_workflow_pushes_nothing_and_fails_when_the_manifest_is_stale(self):
        # The Virtual Villagers Fun Patcher's translation-record.yml (its #1025): the branch ruleset refuses the
        # workflow's own pushes, so it only checks: it regenerates the manifest and fails when the committed one
        # differs.
        body = "\n".join(line for line in self.text.splitlines() if not line.lstrip().startswith("#"))
        self.assertEqual(re.findall(r"^\s+([\w-]+): (?:read|write)$", body, re.M), ["contents"])
        self.assertIn("contents: read", body)
        self.assertNotRegex(body, r": write\b")
        for forbidden in ("git push", "git commit", "gh pr", "gh api"):
            self.assertNotIn(forbidden, body)
        self.assertIn("run: python -I scripts/translation_record.py", body)
        self.assertIn('git status --porcelain -- "$manifest"', body)
        self.assertIn("translation record out of date", body)
        self.assertIn("exit 1", body)

    def test_triggers_and_concurrency(self):
        self.assertRegex(self.text, r"(?m)^  push:\n    branches: \[main\]\n    paths:\n      - 'translations/\*\*'\n"
                                    r"  workflow_dispatch:\n")
        self.assertRegex(self.text, r"(?m)^concurrency:\n  group: translation-record\n  cancel-in-progress: false\n")
        self.assertNotRegex(self.text, r"(?m)^\s+pull_request")

    def test_secret_and_no_email(self):
        self.assertEqual(self.text.count("secrets.VT_API_KEY"), 1)
        body = "\n".join(line for line in self.text.splitlines() if not line.lstrip().startswith("#"))
        self.assertNotRegex(body, UNCOUNTED_SECRET)                  # no secrets['X'] form the count would miss
        step = self.text[self.text.index("- name: Scan and validate every translation"):]
        step = step[:step.index("\n      - ")]
        self.assertIn("VT_API_KEY: ${{ secrets.VT_API_KEY }}", step)
        self.assertNotRegex(self.text, r"echo .*VT_API_KEY|VT_API_KEY.*>>")
        self.assertNotRegex(self.text, r"user\.email|@users\.noreply|@[a-z0-9-]+\.(com|org|net)")

    def test_the_pull_request_check_starts_no_record_and_merges_nothing(self):
        # translations.yml has no accept job and no push trigger any more (the Virtual Villagers Fun Patcher's
        # #1034): the maintainer's merge is an ordinary push to main, which starts this workflow, the only one that
        # scans with VirusTotal.
        text = "\n".join(line for line in WORKFLOW.read_text(encoding="utf-8").splitlines()
                         if not line.lstrip().startswith("#"))
        self.assertNotIn("\n  accept:\n", text)
        self.assertNotIn("gh workflow run", text)
        self.assertNotIn("actions: write", text)
        self.assertNotIn("VT_API_KEY", text)
        self.assertRegex(self.text, r"(?m)^  push:\n    branches: \[main\]\n    paths:\n      - 'translations/\*\*'\n")

    def test_yaml_structure(self):
        if yaml is None:
            self.skipTest("PyYAML is not installed; the text checks above cover the workflow")
        doc = yaml.safe_load(self.text)
        self.assertEqual(doc["name"], "Translation record")
        self.assertEqual(doc.get("on", doc.get(True)), {"push": {"branches": ["main"], "paths": ["translations/**"]},
                                                         "workflow_dispatch": None})
        self.assertEqual(doc["permissions"], {"contents": "read"})
        job = doc["jobs"]["record"]
        self.assertNotIn("permissions", job)
        steps = job["steps"]
        self.assertEqual(steps[0]["with"], {"fetch-depth": 0, "persist-credentials": False})
        names = [s.get("name") for s in steps]
        record, check, keep = (names.index("Scan and validate every translation; write the manifest"),
                               names.index("Check that the committed manifest is current"),
                               names.index("Keep the regenerated manifest"))
        self.assertTrue(record < check < keep)
        self.assertEqual((steps[record]["id"], steps[check]["id"]), ("record", "check"))
        self.assertEqual(steps[record]["run"], "python -I scripts/translation_record.py")
        self.assertEqual(steps[keep]["if"], "failure() && steps.check.outcome == 'failure'")
        self.assertEqual(steps[keep]["with"]["name"], "translation-manifest")
        left_out = steps[names.index("Fail when a file was left out of the record")]
        self.assertEqual(left_out["if"], "!cancelled() && steps.record.outputs.left_out != '0'")
        self.assertIn("exit 1", left_out["run"])
        for step in steps:
            self.assertNotIn("${{", step.get("run", ""))


if __name__ == "__main__":
    unittest.main()
