"""Louder Pet Sounds (setting louder_pet_sounds, on by default): Virtual Families 2's 17 pet sounds made louder by
work/louder_pet_sounds.py, swapped into Sounds while it is on, and the originals put back when it is off.

The owner (2026-12-31): "for virtual families 2 can you also make the pet sounds louder like you did for 1?"
"""
import hashlib
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work"))
import export_offline_patch_bundle as X  # noqa: E402

SOURCES = X.LOUDER_PET_SOUNDS_SOURCE_DIR
ORIGINALS = Path(os.environ.get("VF2_VANILLA_GAME_DIR", "")) / "Sounds"


def test_the_setting_is_on_by_default_and_the_files_are_the_pinned_ones():
    row = next(r for r in X.SETTINGS if r["id"] == "louder_pet_sounds")
    assert (row["label"], row["default"], row["category"]) == ("Louder Pet Sounds", True, "optional")
    assert len(X.LOUDER_PET_SOUNDS) == 17
    assert {p.name for p in SOURCES.iterdir()} == set(X.LOUDER_PET_SOUNDS)
    for name, (original, louder) in X.LOUDER_PET_SOUNDS.items():
        data = (SOURCES / name).read_bytes()
        assert data.startswith(b"OggS") and hashlib.sha256(data).hexdigest() == louder != original, name


def test_each_sound_goes_in_and_its_original_comes_along(tmp_path, monkeypatch):
    base, bundle = tmp_path / "base", tmp_path / "bundle"
    (base / "Sounds").mkdir(parents=True)
    assert X.louder_pet_sound_asset_patches(bundle, base) == []         # a base without the sounds: no records
    pins = {}
    for name, (_, louder) in X.LOUDER_PET_SOUNDS.items():
        (base / "Sounds" / name).write_bytes(b"OggS original " + name.encode())
        pins[name] = (hashlib.sha256(b"OggS original " + name.encode()).hexdigest(), louder)
    monkeypatch.setattr(X, "LOUDER_PET_SOUNDS", pins)
    rows = X.louder_pet_sound_asset_patches(bundle, base)
    assert [r["file_path"] for r in rows] == [f"Sounds/{n}" for n in pins]
    for row, (name, (original, louder)) in zip(rows, pins.items()):
        assert row["requires"] == ["louder_pet_sounds"] and row["overwrite_existing"] is True
        assert row["source_path"] == f"payload/LouderPetSounds/{name}"
        assert row["restore_source_path"] == f"payload/OriginalPetSounds/{name}"
        assert row["expected_target_sha256"] == row["restore_source_sha256"] == original
        assert hashlib.sha256((bundle / row["source_path"]).read_bytes()).hexdigest() == row["source_sha256"] == louder
        assert hashlib.sha256((bundle / row["restore_source_path"]).read_bytes()).hexdigest() == original
    (base / "Sounds" / "sfx_dog.ogg").write_bytes(b"another file")
    with pytest.raises(ValueError, match="own pet sound"):
        X.louder_pet_sound_asset_patches(bundle, base)
    (base / "Sounds" / "sfx_dog.ogg").unlink()
    with pytest.raises(ValueError, match="lacks pet sounds"):
        X.louder_pet_sound_asset_patches(bundle, base)


def test_the_originals_pinned_are_the_games():
    if not (ORIGINALS / "sfx_dog.ogg").is_file():
        pytest.skip("VF2_VANILLA_GAME_DIR is not set")
    for name, (original, _) in X.LOUDER_PET_SOUNDS.items():
        assert hashlib.sha256((ORIGINALS / name).read_bytes()).hexdigest() == original, name


def test_they_are_louder_and_do_not_clip():
    sf = pytest.importorskip("soundfile")
    import louder_pet_sounds as loud
    assert set(loud.NAMES) == set(X.LOUDER_PET_SOUNDS)
    for name in loud.NAMES:
        x, rate = sf.read(SOURCES / name, always_2d=True)
        assert rate == 44100 and abs(x).max() < 1.0, name
        # the lizard and the spider are short ticks: their peaks set the limit
        assert loud.loudest(x, rate) > (-17 if name in ("sfx_lizard.ogg", "sfx_spider.ogg") else -9.5), name
