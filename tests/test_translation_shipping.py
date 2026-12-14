"""A release ships the accepted translations of the repository's public translations/ folder, each listed as scanned
clean in the record, and never a "(TEST)" one.

The record, translations/manifest.json, is written by scripts/translation_record.py (.github/workflows/translation-record.yml
and translations.yml's accept job) for every translations/*.tsv that passed the VirusTotal scan and the validator, with
its exact SHA-256; a flagged or unscanned file is left out of it. The bundle exporter (work/export_offline_patch_bundle.py,
shipped_translation_files / write_bundle_runner_files) copies every .tsv directly in the folder into
"<Patcher Files>/translations/vf2/", where the Translations window lists it as one that came with the patcher, except a
test file (its language name or its credit starts with "(TEST)", or its file name says so: never shipped, never an
error). As the Virtual Villagers Fun Patcher's release (its #1040), any other file that the format refuses or that the
record does not list clean with exactly its bytes refuses the WHOLE export before anything is written, naming every
such file. Stricter than the Virtual Villagers patcher: a missing or unreadable record refuses it even with nothing to
ship, and a recorded SHA-256 in another case is a mismatch.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))

import export_offline_patch_bundle as X  # noqa: E402
import vf2_translation_format as tfmt  # noqa: E402

ENTRIES = [tfmt.Entry(tfmt.make_key("strings", "113", "Try Again"), "Try Again")]
REFUSED = "only translations that translations/manifest.json lists as clean, with a matching SHA-256, can ship"


def tsv(folder: Path, name: str, language="Français", code="fr", translator="Ann Lee", text="Réessayer") -> Path:
    f = tfmt.new_file("vf2", ENTRIES, language, code, translator)
    f.rows[0].translation = text
    path = folder / name
    path.write_bytes(tfmt.to_bytes(f))
    return path


def clean(path: Path, **change) -> dict:
    """The record's entry for a file scanned clean (scripts/translation_record.py's fields)."""
    entry = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "scanned": "2026-12-13T14:33:36Z",
             "verdict": "clean", "engines": 75, "game": "vf2", "language": "Français", "code": "fr",
             "translator": "Ann Lee", "test": False, "changed": "2026-12-13T14:33:36Z"}
    entry.update(change)
    return entry


def record(folder: Path, files: dict) -> None:
    (folder / "manifest.json").write_text(json.dumps({"about": "test", "files": files}, indent=1), encoding="utf-8")


def record_all(folder: Path) -> None:
    """Every .tsv in the folder recorded clean with its own bytes (only the exporter's own checks then decide)."""
    record(folder, {p.name: clean(p) for p in folder.glob("*.tsv")})


def refusal(folder: Path) -> str:
    with pytest.raises(X.TranslationRecordError) as refused:
        X.shipped_translation_files(folder)
    return str(refused.value)


def test_the_helpers_are_the_virtual_villagers_patchers_with_the_stricter_hash():
    data = b"bytes"
    sha = hashlib.sha256(data).hexdigest()
    assert X.manifest_files({"files": {"fr.tsv": {}}}) == {"fr.tsv": {}}
    assert X.listed_clean({"verdict": "clean", "sha256": sha})
    assert not X.listed_clean({"verdict": "clean", "sha256": ""})
    assert not X.listed_clean({"verdict": "malicious", "sha256": sha})
    assert not X.listed_clean("clean")
    assert X.sha256_matches(data, sha)
    assert not X.sha256_matches(data, sha.upper())          # the record writes lower case only
    assert not X.sha256_matches(data + b"!", sha)


def test_only_accepted_translations_are_shipped(tmp_path):
    tsv(tmp_path, "fr.tsv")
    tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    tsv(tmp_path, "es.tsv", "(TEST) - Español", "es", "Someone")                    # the language says test
    tsv(tmp_path, "it.tsv", "Italiano", "it", "(TEST) AI translation")                   # the credit says test
    tsv(tmp_path, "pt-(TEST).tsv", "Português", "pt", "Cy")                          # the file name says test
    (tmp_path / "notes.txt").write_text("not a .tsv", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Translations", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    tsv(tmp_path / "sub", "ja.tsv", "日本語", "ja", "Eve")                    # not directly in the folder
    record(tmp_path, {"fr.tsv": clean(tmp_path / "fr.tsv"), "de.tsv": clean(tmp_path / "de.tsv")})
    assert [p.name for p in X.shipped_translation_files(tmp_path)] == ["de.tsv", "fr.tsv"]


def test_a_file_the_format_refuses_refuses_the_export(tmp_path):
    tsv(tmp_path, "nl.tsv", "Nederlands", "nl", "Dee", "Probeer opnieuw me@example.com")  # an email address anywhere
    (tmp_path / "broken.tsv").write_bytes(b"not a translation")
    record_all(tmp_path)
    assert refusal(tmp_path).endswith(": translations/broken.tsv (the translation format refuses it); "
                                      "translations/nl.tsv (the translation format refuses it)")


def test_a_flagged_file_refuses_the_export(tmp_path):
    """translation-record.yml leaves a flagged file out of the record; an entry that says anything but "clean" is
    refused the same way."""
    fr = tsv(tmp_path, "fr.tsv")
    de = tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    record(tmp_path, {"fr.tsv": clean(fr), "de.tsv": clean(de, verdict="malicious")})
    text = refusal(tmp_path)
    assert REFUSED in text and text.endswith(": translations/de.tsv (listed as 'malicious', not clean)")


def test_an_unscanned_file_refuses_the_export(tmp_path):
    """Merged but never recorded (the record step left it out, or never ran)."""
    fr = tsv(tmp_path, "fr.tsv")
    tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    record(tmp_path, {"fr.tsv": clean(fr)})
    assert refusal(tmp_path).endswith(": translations/de.tsv (not listed)")


def test_a_file_whose_hash_differs_from_the_listed_one_refuses_the_export(tmp_path):
    """Listed clean, but the bytes are not the ones scanned (changed after the scan), or the listed hash is spelled in
    upper case."""
    fr = tsv(tmp_path, "fr.tsv")
    record(tmp_path, {"fr.tsv": clean(fr)})
    fr.write_bytes(fr.read_bytes().replace("Réessayer".encode(), "Réessayer !".encode()))
    assert refusal(tmp_path).endswith(": translations/fr.tsv (its SHA-256 is not the one listed)")
    record(tmp_path, {"fr.tsv": clean(fr, sha256=clean(fr)["sha256"].upper())})
    assert refusal(tmp_path).endswith(": translations/fr.tsv (its SHA-256 is not the one listed)")


@pytest.mark.parametrize("change, why", [
    ({"sha256": ""}, "listed clean with no SHA-256"),
    ({"verdict": None}, "listed as None, not clean"),
    ({"game": "vf1"}, "listed for the game 'vf1', not 'vf2'"),
    ({"test": True}, "listed as a TEST file"),
    ({"scanned": ""}, "listed clean with no scan date"),
    ({"entry": 1}, "listed as None, not clean"),
])
def test_an_entry_without_the_records_fields_refuses_the_export(tmp_path, change, why):
    fr = tsv(tmp_path, "fr.tsv")
    record(tmp_path, {"fr.tsv": "not a dict" if "entry" in change else clean(fr, **change)})
    assert refusal(tmp_path).endswith(f": translations/fr.tsv ({why})")


def test_every_bad_file_is_named_in_one_refusal(tmp_path):
    fr = tsv(tmp_path, "fr.tsv")
    de = tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    it = tsv(tmp_path, "it.tsv", "Italiano", "it", "Cy", "Riprova")
    tsv(tmp_path, "nl.tsv", "Nederlands", "nl", "Dee", "Probeer opnieuw")
    record(tmp_path, {"fr.tsv": clean(fr), "de.tsv": clean(de, sha256="0" * 64), "it.tsv": clean(it, verdict="suspicious")})
    assert refusal(tmp_path).endswith(": translations/de.tsv (its SHA-256 is not the one listed); translations/it.tsv "
                                      "(listed as 'suspicious', not clean); translations/nl.tsv (not listed)")


@pytest.mark.parametrize("text", [None, "", "{not json", "[]", '{"files": []}', '{"about": "no files"}', b"\xff\xfe"])
def test_a_missing_or_unreadable_record_refuses_the_export_even_with_nothing_to_ship(tmp_path, text):
    if isinstance(text, bytes):
        (tmp_path / "manifest.json").write_bytes(text)
    elif text is not None:
        (tmp_path / "manifest.json").write_text(text, encoding="utf-8")
    assert "translations/manifest.json" in refusal(tmp_path)


def test_a_missing_folder_refuses_the_export(tmp_path):
    assert "translations/manifest.json" in refusal(tmp_path / "nowhere")


def test_the_repositorys_own_folder_has_a_readable_record():
    """translations/manifest.json is committed (scripts/translation_record.py's own output): without it a release
    export is refused."""
    assert isinstance(X.translation_record(), dict)


def test_the_repositorys_own_translations_folder_ships_no_test_file():
    for path in X.shipped_translation_files():
        parsed = tfmt.parse_bytes(path.read_bytes(), "vf2")
        assert not tfmt.is_test_file(parsed) and "(test)" not in path.name.casefold(), path


def test_the_repositorys_own_folder_ships_only_what_its_record_lists_clean():
    files = json.loads((X.TRANSLATIONS_SOURCE_DIR / "manifest.json").read_text(encoding="utf-8"))["files"]
    for path in X.shipped_translation_files():
        entry = files[path.name]
        assert entry["verdict"] == "clean" and entry["game"] == "vf2" and entry["scanned"] and not entry["test"]
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_bundle_gets_the_listed_ones_and_never_a_test_one(tmp_path, monkeypatch):
    source = tmp_path / "translations"
    source.mkdir()
    tsv(source, "fr.tsv")
    tsv(source, "xx.tsv", "(TEST) - Test", "xx", "(TEST) AI translation")
    record(source, {"fr.tsv": clean(source / "fr.tsv")})
    monkeypatch.setattr(X, "TRANSLATIONS_SOURCE_DIR", source)
    # no HD art (hundreds of MB): tests/test_release_files_folder.py's HdArtTests cover it
    monkeypatch.setattr(X, "HD_ART_SOURCE", tmp_path / "no HD art")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    files = X.write_bundle_runner_files(bundle, "B208")
    assert f"{X.PATCHER_FILES_FOLDER}/translations/vf2/fr.tsv" in files
    assert not any("xx.tsv" in entry for entry in files)
    shipped = bundle / X.PATCHER_FILES_FOLDER / "translations" / "vf2"
    assert [p.name for p in shipped.iterdir()] == ["fr.tsv"]
    assert (shipped / "fr.tsv").read_bytes() == (source / "fr.tsv").read_bytes()
    # exporting again over the bundle clears them first (a withdrawn translation does not linger)
    X.clear_generated_runner_files(bundle)
    assert not shipped.exists() and not (bundle / X.PATCHER_FILES_FOLDER / "translations").exists()


@pytest.mark.parametrize("bad", ["unlisted", "changed", "no record"])
def test_a_refused_export_writes_nothing(tmp_path, monkeypatch, bad):
    source = tmp_path / "translations"
    source.mkdir()
    fr = tsv(source, "fr.tsv")
    if bad != "no record":
        record(source, {} if bad == "unlisted" else {"fr.tsv": clean(fr, sha256="0" * 64)})
    monkeypatch.setattr(X, "TRANSLATIONS_SOURCE_DIR", source)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    with pytest.raises(X.TranslationRecordError, match="translations/manifest.json"):
        X.write_bundle_runner_files(bundle, "B208")
    assert list(bundle.iterdir()) == []


def test_the_export_checks_the_translations_before_it_writes_anything():
    """build_manifest checks the translations before the bundle folder is made, so a release export that would ship
    a file not listed clean is refused at once instead of after the payload is written."""
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def build_manifest("):]
    assert (body.index("shipped_translation_files(translations_dir)")
            < body.index("bundle_dir.mkdir(parents=True, exist_ok=True)"))
