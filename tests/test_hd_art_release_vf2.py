"""HD art over the size gate, in Virtual Families 2's release (work/package_patcher_zip.py with work/hd_art_zips.py,
checked by work/verify_offline_bundle_zip.py) and in the patcher (the ready check, the Upscaling tab's "(art not
downloaded: ...)" and the Run Log). Small synthetic art and a lowered gate: never a real 2 GB zip."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "work"))
import hd_art_zips as hz  # noqa: E402
import offline_vf2_patcher as patcher  # noqa: E402
import package_patcher_zip as packager  # noqa: E402
import test_verify_offline_bundle_zip as synth  # noqa: E402  (a synthetic release that passes every contract)
import verify_offline_bundle_zip as verifier  # noqa: E402

ROOT_NAME = synth.SYNTH_ROOT
PARTS = [f"{ROOT_NAME}-HD-Art-vf2-4x-part-{n}-of-2.zip" for n in (1, 2)]
README = "README-B999-PATCHER.txt"


def _art(bundle: Path, scale: int, sizes: dict[str, int], make=None) -> list[str]:
    """The scale's art and listing.json; make(size): a file's bytes (default: one repeated byte)."""
    art = bundle / "hd_art" / f"{scale}x"
    art.mkdir(parents=True)
    pictures = []
    for n, (name, size) in enumerate(sorted(sizes.items())):
        (art / name).write_bytes(make(size) if make else bytes([n + scale]) * size)
        pictures.append({"source": f"Images/{name}", "file": name, "kind": "grid", "logical_w": 8, "logical_h": 8,
                         "texture_w": 8 * scale, "texture_h": 8 * scale,
                         "png_sha256": hashlib.sha256((art / name).read_bytes()).hexdigest()})
    (art / "listing.json").write_text(json.dumps({"format": "vvfp-hd-art-listing", "version": 1, "game": "vf2",
                                                  "scale": scale, "pictures": pictures}), encoding="utf-8")
    return sorted(f"hd_art/{scale}x/{p.name}" for p in art.iterdir())


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    """A synthetic exported bundle (the verifier's release that passes every contract) with HD art, as the exporter
    lists it among the runner files; and the gate that the patcher zip passes with its 2x art but not its 4x, which
    then needs two parts."""
    files, manifest, _exe = synth._synthetic_bundle()
    folder = tmp_path / "out" / ROOT_NAME
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    art = _art(folder, 2, {"Images__a.png.png": 3000})
    manifest["export_summary"]["runner_files"] = sorted(manifest["export_summary"]["runner_files"] + art)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    sizes = {f"{ROOT_NAME}/{p.relative_to(folder).as_posix()}": p.stat().st_size
             for p in folder.rglob("*") if p.is_file()}
    gate = hz.zip_bound(sizes) + 20000
    art += _art(folder, 4, {"Images__a.png.png": gate * 45 // 100, "Images__b.png.png": gate * 40 // 100,
                            "Images__c.png.png": gate * 35 // 100})
    manifest["export_summary"]["runner_files"] = sorted(set(manifest["export_summary"]["runner_files"]) | set(art))
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    # the synthetic executables are the verifier's (no optional header): the packager's PE check is not the point here
    monkeypatch.setattr(packager, "validate_executable_inventory", lambda source_dir, files: None)
    return folder, gate


def _names(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        return z.namelist()


def _read(path: Path, name: str) -> bytes:
    with zipfile.ZipFile(path) as z:
        return z.read(name)


def test_by_default_the_art_ships_inside_the_patcher_zip(bundle):
    folder, _gate = bundle
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    assert f"{ROOT_NAME}/hd_art/4x/Images__a.png.png" in _names(archive)
    assert sorted(p.name for p in folder.parent.glob("*.zip")) == [archive.name]
    assert _read(archive, f"{ROOT_NAME}/manifest.json") == (folder / "manifest.json").read_bytes()
    assert verifier.verify_archive(archive)["hd_art"] == {"2": {"inside": 1, "zips": []},
                                                          "4": {"inside": 3, "zips": []}}


def test_over_the_gate_4x_moves_out_into_parts_named_for_the_release(bundle, monkeypatch):
    folder, gate = bundle
    monkeypatch.setattr(hz, "GATE", gate)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    names = _names(archive)
    assert not [n for n in names if "/hd_art/4x/" in n] and f"{ROOT_NAME}/hd_art/2x/Images__a.png.png" in names
    assert sorted(p.name for p in folder.parent.glob("*.zip")) == sorted([archive.name, *PARTS])
    for part in PARTS:
        assert "hd_art/4x/listing.json" in _names(folder.parent / part)
        assert all(n.startswith("hd_art/4x/") for n in _names(folder.parent / part))
    assert "hd_art/4x/Images__a.png.png" in _names(folder.parent / PARTS[0])     # the largest file first


def test_the_release_manifest_lists_each_part_with_its_size_and_sha256(bundle, monkeypatch):
    folder, gate = bundle
    monkeypatch.setattr(hz, "GATE", gate)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    rows = json.loads(_read(archive, f"{ROOT_NAME}/manifest.json"))["hd_art_downloads"]
    assert [r["name"] for r in rows] == PARTS
    for row in rows:
        data = (folder.parent / row["name"]).read_bytes()
        assert row["scale"] == 4 and row["size"] == len(data) and row["sha256"] == hashlib.sha256(data).hexdigest()
        assert sorted(row["files"]) == sorted(_names(folder.parent / row["name"]))


def test_the_release_notes_say_download_every_part_and_extract_all(bundle, monkeypatch):
    folder, gate = bundle
    monkeypatch.setattr(hz, "GATE", gate)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    readme = _read(archive, f"{ROOT_NAME}/{README}").decode("utf-8")
    assert readme.startswith((folder / README).read_text(encoding="utf-8"))
    assert "download every part for 4x and extract all into the patcher folder" in readme
    assert all(part in readme for part in PARTS)


def test_the_verifier_passes_the_parts_and_refuses_a_short_one(bundle, monkeypatch):
    folder, gate = bundle
    monkeypatch.setattr(hz, "GATE", gate)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    assert verifier.verify_archive(archive)["hd_art"] == {"2": {"inside": 1, "zips": []},
                                                          "4": {"inside": 0, "zips": PARTS}}
    part = folder.parent / PARTS[1]
    with zipfile.ZipFile(part) as z:
        kept = {n: z.read(n) for n in z.namelist() if n.endswith("listing.json")}
    with zipfile.ZipFile(part, "w") as z:
        for n, data in kept.items():
            z.writestr(n, data)
    with pytest.raises(ValueError, match=PARTS[1]):                       # not the part the manifest lists
        verifier.verify_archive(archive)
    part.unlink()
    with pytest.raises(ValueError, match="missing"):
        verifier.verify_archive(archive)


def test_the_verifier_refuses_any_zip_at_the_gate(bundle, monkeypatch):
    folder, _gate = bundle
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    monkeypatch.setattr(verifier, "GATE", archive.stat().st_size)      # the verifier's own gate, not the planner's
    with pytest.raises(ValueError, match="gate"):
        verifier.verify_archive(archive)


def test_the_packager_refuses_a_patcher_zip_over_the_gate(bundle, monkeypatch):
    folder, _gate = bundle
    monkeypatch.setattr(hz, "GATE", 3000)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    with pytest.raises(ValueError, match="even without its HD art"):
        packager.package(folder, archive)
    assert not archive.exists()


def _extract(bundle_folder: Path, archive: Path, parts: list[str]) -> Path:
    target = archive.parent / "x"
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    files = target / ROOT_NAME
    for part in parts:                                                    # "extract all into the patcher folder"
        with zipfile.ZipFile(archive.parent / part) as z:
            z.extractall(files)
    return files


def test_the_ready_check_waits_for_every_part_and_hashes_once(bundle, monkeypatch):
    folder, gate = bundle
    monkeypatch.setattr(hz, "GATE", gate)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    files = _extract(folder, archive, [])
    assert patcher.hd_art_missing(4, files) == PARTS and patcher.hd_art_missing(2, files) == []
    _extract(folder, archive, PARTS[:1])
    assert patcher.hd_art_missing(4, files) == PARTS
    _extract(folder, archive, PARTS)
    hashed = []
    real = patcher._hd_art_sha256
    monkeypatch.setattr(patcher, "_hd_art_sha256", lambda path: hashed.append(path.name) or real(path))
    assert patcher.hd_art_missing(4, files) == [] and len(hashed) == 4
    hashed.clear()
    patcher._HD_ART_HASHES.clear()                                        # a new run: the cache file is read
    assert patcher.hd_art_missing(4, files) == [] and hashed == []
    picture = files / "hd_art" / "4x" / "Images__c.png.png"
    data = picture.read_bytes()
    picture.write_bytes(bytes([data[0] ^ 1]) + data[1:])                   # same size, damaged
    os.utime(picture, ns=(picture.stat().st_atime_ns, picture.stat().st_mtime_ns + 10_000_000))
    assert patcher.hd_art_missing(4, files) == PARTS and hashed == ["Images__c.png.png"]
    monkeypatch.setattr(patcher, "_hd_art_sha256", lambda path: pytest.fail("hashed"))
    picture.unlink()
    assert patcher.hd_art_missing(4, files, hash_files=False) == PARTS    # the tab's quick check: sizes only


def test_a_scale_in_one_zip_names_that_zip_never_every_part(tmp_path, monkeypatch):
    one = f"{ROOT_NAME}-HD-Art-vf2-4x.zip"
    monkeypatch.setattr(patcher, "hd_art_missing",
                        lambda scale, folder=None, hash_files=True: [one] if scale == 4 else [])
    out = tmp_path / "out"
    (out / patcher.SKIN_TONES_FOLDER).mkdir(parents=True)
    (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_DLL).write_bytes(b"MZ")
    lines = []
    args = Namespace(sharp_picture_fit=None, sharp_picture_style=None, sharp_picture_strength=None, sharp_picture_hd=4)
    patcher.write_sharp_picture_fit(args, out, {patcher.SHARP_PICTURE_SETTING}, [], emit=lines.append)
    assert lines == [f"HD Graphics: 4x HD Graphics (art not downloaded: {one}). HD Graphics stays off until it is "
                     "extracted into the patcher folder."]
    import offline_vf2_patcher_gui as gui
    assert gui.PICTURE_HD_NOT_DOWNLOADED.format(scale=4, parts=one) == f"4x HD Graphics (art not downloaded: {one})"


def test_a_planner_bug_does_not_fool_the_verifier(bundle, monkeypatch):
    """The verifier reads the zips and the listing itself: a plan that leaves a file out of every part (and a
    release manifest that agrees with the zips written from it) is still refused."""
    folder, gate = bundle
    monkeypatch.setattr(hz, "GATE", gate)
    real_plan = hz.plan

    def buggy_plan(*args, **kwargs):
        plan = real_plan(*args, **kwargs)
        plan["zips"][-1]["members"].pop()
        return plan
    monkeypatch.setattr(hz, "plan", buggy_plan)
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive)
    with pytest.raises(ValueError, match="Images__c.png.png"):
        verifier.verify_archive(archive)


def test_in_the_repository_nothing_is_a_download():
    assert patcher.hd_art_downloads() == []
    assert patcher.hd_art_missing(4) == [] and patcher.hd_art_missing(2) == []


def test_hd_stays_off_and_the_run_log_names_the_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(patcher, "hd_art_missing",
                        lambda scale, folder=None, hash_files=True: PARTS if scale == 4 else [])
    out = tmp_path / "out"
    (out / patcher.SKIN_TONES_FOLDER).mkdir(parents=True)
    (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_DLL).write_bytes(b"MZ")
    lines, log = [], []
    args = Namespace(sharp_picture_fit=None, sharp_picture_style=None, sharp_picture_strength=None, sharp_picture_hd=4)
    patcher.write_sharp_picture_fit(args, out, {patcher.SHARP_PICTURE_SETTING}, log, emit=lines.append)
    assert b"HDScale" not in (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI).read_bytes()
    assert not (out / patcher.HD_ART_REL).exists()
    assert lines == [f"HD Graphics: 4x HD Graphics (art not downloaded: {', '.join(PARTS)}). HD Graphics stays off "
                     "until every part is extracted into the patcher folder."]
    logged = [e for e in log if e.get("kind") == "hd_art_not_downloaded"]
    assert len(logged) == 1 and logged[0]["scale"] == 4 and logged[0]["zips"] == PARTS
    args.sharp_picture_hd = None                                          # the folder's own 4x, kept: off too
    lines.clear()
    patcher.write_sharp_picture_fit(args, out, {patcher.SHARP_PICTURE_SETTING}, log, kept_hd=4, emit=lines.append)
    assert b"HDScale" not in (out / patcher.SKIN_TONES_FOLDER / patcher.SHARP_PICTURE_INI).read_bytes()
    assert len(lines) == 1


def test_the_message_is_the_upscaling_tabs_text():
    import offline_vf2_patcher_gui as gui
    assert gui.PICTURE_HD_NOT_DOWNLOADED == patcher.HD_ART_NOT_DOWNLOADED
    assert gui.PICTURE_HD_NOT_DOWNLOADED in gui.UPSCALING_TEXTS
    assert gui.PICTURE_HD_NOT_DOWNLOADED.format(scale=4, parts="A.zip, B.zip") == \
        "4x HD Graphics (art not downloaded: A.zip, B.zip)"


def _texts(widget) -> list[str]:
    out = []
    for child in widget.winfo_children():
        try:
            out.append(str(child.cget("text")))
        except Exception:
            pass
        out += _texts(child)
    return out


def test_the_upscaling_tab_shows_art_not_downloaded_under_hd_graphics(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import offline_vf2_patcher_gui as gui
    monkeypatch.setattr(gui, "local_settings_path", lambda base_dir=None: tmp_path / "s.json")
    monkeypatch.setattr(gui.patcher, "hd_art_missing",
                        lambda scale, folder=None, hash_files=True: PARTS if scale == 4 else [])
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("no display available for Tk")
    root.withdraw()
    try:
        app = gui.VF2PatcherGUI(root)
        shown = _texts(app.upscaling_hd_frame)
        assert f"4x HD Graphics (art not downloaded: {', '.join(PARTS)})" in shown
        assert not [t for t in shown if t.startswith("2x HD Graphics (art")]
    finally:
        root.destroy()


def test_the_twins_stay_byte_for_byte():
    for name in ("offline_vf2_patcher.py", "offline_vf2_patcher_gui.py"):
        assert (ROOT / "src" / name).read_bytes() == (ROOT / "work" / name).read_bytes(), name


def test_the_plan_counts_the_manifest_and_readme_the_zips_add(tmp_path, monkeypatch):
    """The release manifest's hd_art_downloads (a size and SHA-256 for every file moved out) and the README's notes
    make the patcher zip bigger than the plan's first look: at a gate that its first look accepts with 2x inside, the
    package still comes in under the gate (2x moves out too), never a zip that the size check then deletes."""
    import random
    files, manifest, _exe = synth._synthetic_bundle()
    folder = tmp_path / "out" / ROOT_NAME
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    noise = random.Random(751)
    art = []
    for scale, count, size in ((2, 1, 100000), (4, 400, 600)):                  # 4x: many files, many records
        sizes = {f"Images__{n:03}.png.png": size for n in range(count)}
        art += _art(folder, scale, sizes, noise.randbytes)                     # data that does not compress
    manifest["export_summary"]["runner_files"] = sorted(manifest["export_summary"]["runner_files"] + art)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setattr(packager, "validate_executable_inventory", lambda source_dir, files: None)
    inside = {f"{ROOT_NAME}/{p.relative_to(folder).as_posix()}": p.stat().st_size for p in folder.rglob("*")
              if p.is_file() and "/hd_art/4x/" not in "/" + p.relative_to(folder).as_posix()}
    gate = hz.zip_bound(inside) + 1                                           # the first look keeps 2x inside
    monkeypatch.setattr(hz, "GATE", gate)
    art_sizes = {p.relative_to(folder).as_posix(): p.stat().st_size
                 for p in (folder / "hd_art").rglob("*") if p.is_file()}
    others = {k: v for k, v in inside.items() if "/hd_art/" not in k}
    assert {z["scale"] for z in hz.plan(others, art_sizes, ROOT_NAME, "vf2", f"{ROOT_NAME}/")["zips"]} == {4}
    archive = folder.parent / f"{ROOT_NAME}.zip"
    packager.package(folder, archive, compresslevel=0)
    assert archive.stat().st_size < gate
    rows = json.loads(_read(archive, f"{ROOT_NAME}/manifest.json"))["hd_art_downloads"]
    assert sorted({r["scale"] for r in rows}) == [2, 4]
    assert verifier.verify_archive(archive)["hd_art"]["2"] == {"inside": 0, "zips": [f"{ROOT_NAME}-HD-Art-vf2-2x.zip"]}
