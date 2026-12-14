"""A release ships the accepted translations of the repository's public translations/ folder that the record lists as
scanned clean, never a "(TEST)" one.

The record, translations/manifest.json, is written by scripts/translation_record.py (.github/workflows/translation-record.yml
and translations.yml's accept job) for every translations/*.tsv that passed the VirusTotal scan and the validator, with
its exact SHA-256; a flagged or unscanned file is left out of it. The bundle exporter (work/export_offline_patch_bundle.py,
shipped_translation_files / write_bundle_runner_files) copies into "<Patcher Files>/translations/vf2/", where the
Translations window lists it as one that came with the patcher, only a usable .tsv directly in the folder that the record
lists clean with exactly its bytes. Everything else stays in the repository and is named in the export's output, and a
missing or unreadable record stops the export (the Virtual Villagers Fun Patcher shipped a merged file VirusTotal later
flagged). A test file (its language name or its credit starts with "(TEST)", or its file name says so) and a file the
format refuses (an email address anywhere, another game) never ship.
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


def test_only_accepted_translations_are_shipped(tmp_path):
    tsv(tmp_path, "fr.tsv")
    tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    tsv(tmp_path, "es.tsv", "(TEST) - Español", "es", "Someone")                    # the language says test
    tsv(tmp_path, "it.tsv", "Italiano", "it", "(TEST) AI translation")                   # the credit says test
    tsv(tmp_path, "pt-(TEST).tsv", "Português", "pt", "Cy")                          # the file name says test
    tsv(tmp_path, "nl.tsv", "Nederlands", "nl", "Dee", "Probeer opnieuw me@example.com")  # an email address anywhere
    (tmp_path / "broken.tsv").write_bytes(b"not a translation")
    (tmp_path / "notes.txt").write_text("not a .tsv", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Translations", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    tsv(tmp_path / "sub", "ja.tsv", "日本語", "ja", "Eve")                    # not directly in the folder
    record_all(tmp_path)
    assert [p.name for p in X.shipped_translation_files(tmp_path)] == ["de.tsv", "fr.tsv"]


def test_a_file_recorded_clean_with_its_exact_hash_ships(tmp_path, capsys):
    fr = tsv(tmp_path, "fr.tsv")
    record(tmp_path, {"fr.tsv": clean(fr)})
    assert X.shipped_translation_files(tmp_path) == [fr]
    assert "left out" not in capsys.readouterr().err


def test_a_flagged_file_is_left_out(tmp_path, capsys):
    """The record leaves a flagged file out; an entry that says anything but "clean" is no better."""
    fr = tsv(tmp_path, "fr.tsv")
    de = tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    it = tsv(tmp_path, "it.tsv", "Italiano", "it", "Cy", "Riprova")
    record(tmp_path, {"fr.tsv": clean(fr), "de.tsv": clean(de, verdict="malicious"),
                      "it.tsv": clean(it, verdict="suspicious")})
    assert X.shipped_translation_files(tmp_path) == [fr]
    err = capsys.readouterr().err
    assert "translations: left out de.tsv: recorded 'malicious', not 'clean'" in err
    assert "translations: left out it.tsv: recorded 'suspicious', not 'clean'" in err


def test_an_unscanned_file_is_left_out(tmp_path, capsys):
    """Merged but never recorded (the record step left it out, or never ran): not shipped."""
    fr = tsv(tmp_path, "fr.tsv")
    tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    record(tmp_path, {"fr.tsv": clean(fr)})
    assert X.shipped_translation_files(tmp_path) == [fr]
    assert ("translations: left out de.tsv: not in translations/manifest.json (never scanned, or flagged or refused by "
            "the record)") in capsys.readouterr().err


@pytest.mark.parametrize("change", [{"scanned": ""}, {"game": "vf1"}, {"test": True}, {"sha256": None}, {"entry": 1}])
def test_an_entry_without_the_records_fields_is_left_out(tmp_path, capsys, change):
    fr = tsv(tmp_path, "fr.tsv")
    entry = "not a dict" if "entry" in change else clean(fr, **change)
    if change == {"sha256": None}:
        del entry["sha256"]
    record(tmp_path, {"fr.tsv": entry})
    assert X.shipped_translation_files(tmp_path) == []
    assert "translations: left out fr.tsv: " in capsys.readouterr().err


def test_a_file_whose_hash_differs_from_the_recorded_one_is_left_out(tmp_path, capsys):
    """Listed clean, but the bytes are not the ones scanned (changed after the scan, or another line ending): never
    shipped, even when only the case of the recorded hash differs."""
    fr = tsv(tmp_path, "fr.tsv")
    de = tsv(tmp_path, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    record(tmp_path, {"fr.tsv": clean(fr), "de.tsv": clean(de)})
    de.write_bytes(de.read_bytes().replace(b"Nochmal", b"Nochmal!"))
    assert X.shipped_translation_files(tmp_path) == [fr]
    err = capsys.readouterr().err
    assert "translations: left out de.tsv: its SHA-256 " in err and "is not the one recorded clean" in err
    record(tmp_path, {"fr.tsv": clean(fr, sha256=clean(fr)["sha256"].upper())})
    assert X.shipped_translation_files(tmp_path) == []


@pytest.mark.parametrize("text", [None, "", "{not json", "[]", '{"files": []}', '{"about": "no files"}', b"\xff\xfe"])
def test_a_missing_or_unreadable_record_stops_the_export(tmp_path, text):
    tsv(tmp_path, "fr.tsv")
    if isinstance(text, bytes):
        (tmp_path / "manifest.json").write_bytes(text)
    elif text is not None:
        (tmp_path / "manifest.json").write_text(text, encoding="utf-8")
    with pytest.raises(X.TranslationRecordError, match="translations/manifest.json"):
        X.shipped_translation_files(tmp_path)


def test_a_missing_folder_stops_the_export(tmp_path):
    with pytest.raises(X.TranslationRecordError, match="translations/manifest.json"):
        X.shipped_translation_files(tmp_path / "nowhere")


def _repository_shipped() -> list[Path]:
    """What the repository's own folder ships; nothing when its record is missing (the export then stops)."""
    try:
        return X.shipped_translation_files()
    except X.TranslationRecordError:
        return []


def test_the_repositorys_own_translations_folder_ships_no_test_file():
    for path in _repository_shipped():
        parsed = tfmt.parse_bytes(path.read_bytes(), "vf2")
        assert not tfmt.is_test_file(parsed) and "(test)" not in path.name.casefold(), path


def test_the_repositorys_own_folder_ships_only_what_its_record_lists_clean():
    shipped = _repository_shipped()
    if not shipped:
        return
    files = json.loads((X.TRANSLATIONS_SOURCE_DIR / "manifest.json").read_text(encoding="utf-8"))["files"]
    for path in shipped:
        entry = files[path.name]
        assert entry["verdict"] == "clean" and entry["game"] == "vf2" and entry["scanned"] and not entry["test"]
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_bundle_gets_the_accepted_ones_and_never_a_test_one(tmp_path, monkeypatch):
    source = tmp_path / "translations"
    source.mkdir()
    tsv(source, "fr.tsv")
    tsv(source, "xx.tsv", "(TEST) - Test", "xx", "(TEST) AI translation")
    de = tsv(source, "de.tsv", "Deutsch", "de", "Bob", "Nochmal")
    record_all(source)
    de.write_bytes(de.read_bytes().replace(b"Nochmal", b"Nochmal!"))              # changed after the scan
    tsv(source, "it.tsv", "Italiano", "it", "Cy", "Riprova")                           # never scanned
    monkeypatch.setattr(X, "TRANSLATIONS_SOURCE_DIR", source)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    files = X.write_bundle_runner_files(bundle, "B208")
    assert f"{X.PATCHER_FILES_FOLDER}/translations/vf2/fr.tsv" in files
    assert not any(name in entry for entry in files for name in ("xx.tsv", "de.tsv", "it.tsv"))
    shipped = bundle / X.PATCHER_FILES_FOLDER / "translations" / "vf2"
    assert [p.name for p in shipped.iterdir()] == ["fr.tsv"]
    assert (shipped / "fr.tsv").read_bytes() == (source / "fr.tsv").read_bytes()
    # exporting again over the bundle clears them first (a withdrawn translation does not linger)
    X.clear_generated_runner_files(bundle)
    assert not shipped.exists() and not (bundle / X.PATCHER_FILES_FOLDER / "translations").exists()


def test_the_bundle_is_not_written_without_the_record(tmp_path, monkeypatch):
    source = tmp_path / "translations"
    source.mkdir()
    tsv(source, "fr.tsv")
    monkeypatch.setattr(X, "TRANSLATIONS_SOURCE_DIR", source)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    with pytest.raises(X.TranslationRecordError, match="translations/manifest.json"):
        X.write_bundle_runner_files(bundle, "B208")
    assert list(bundle.iterdir()) == []


def test_the_export_checks_the_record_before_it_writes_anything():
    """build_manifest reads the record before the bundle folder is made, so a release export without it stops at once
    instead of after the payload is written."""
    source = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")
    body = source[source.index("def build_manifest("):]
    assert body.index("translation_record(translations_dir)") < body.index("bundle_dir.mkdir(parents=True, exist_ok=True)")
