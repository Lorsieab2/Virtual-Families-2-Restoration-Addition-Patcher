from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hd_art_zips  # noqa: E402


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


# The folder beside the .bat launchers that holds manifest.json, payload/ and the scripts
# (export_offline_patch_bundle.PATCHER_FILES_FOLDER). A bundle without it has the old flat layout.
PATCHER_FILES_FOLDER = "Virtual Families 2 Fun Patcher Files"


def manifest_dir(source_dir: Path) -> Path:
    """The folder manifest.json (and so every manifest-relative path) is in."""
    folder = source_dir / PATCHER_FILES_FOLDER
    return folder if (folder / "manifest.json").is_file() else source_dir


def load_manifest(source_dir: Path) -> dict:
    manifest_path = manifest_dir(source_dir) / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Patcher bundle manifest is missing: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Patcher bundle manifest must be a JSON object.")
    return data


def normalized_relative(path: str) -> str:
    value = str(path).replace("\\", "/").strip("/")
    if not value or any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError(f"Invalid manifest-relative path: {path!r}")
    return value


def require_pe32_x86(path: Path) -> None:
    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError(f"Executable payload is not a valid PE file: {path}")
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_offset + 24 > len(data) or data[pe_offset:pe_offset + 4] != b"PE\0\0":
        raise ValueError(f"Executable payload is not a valid PE file: {path}")
    coff_offset = pe_offset + 4
    machine, section_count, _timestamp, _symptr, _nsyms, optional_size, _characteristics = struct.unpack_from(
        "<HHIIIHH", data, coff_offset
    )
    optional_offset = coff_offset + 20
    if optional_size < 2 or optional_offset + optional_size > len(data):
        raise ValueError(f"Executable payload has a truncated PE optional header: {path}")
    optional_magic = struct.unpack_from("<H", data, optional_offset)[0]
    if machine != 0x14C or optional_magic != 0x10B:
        raise ValueError(f"Executable payload is not PE32 x86: {path}")
    if section_count == 0:
        raise ValueError(f"Executable payload has no PE sections: {path}")
    section_table = optional_offset + optional_size
    section_table_size = section_count * 40
    if section_table + section_table_size > len(data):
        raise ValueError(f"Executable payload has a truncated PE section table: {path}")
    for index in range(section_count):
        section_offset = section_table + index * 40
        raw_size, raw_pointer = struct.unpack_from("<II", data, section_offset + 16)
        if raw_pointer > len(data) or raw_size > len(data) - raw_pointer:
            raise ValueError(f"Executable payload has an out-of-bounds PE section: {path}")


def validate_executable_inventory(source_dir: Path, files: list[Path]) -> None:
    manifest = load_manifest(source_dir)
    base = manifest_dir(source_dir)
    exe_paths: dict[str, tuple[str, Path]] = {}
    for path in files:
        if path.suffix.lower() != ".exe":
            continue
        # Manifest-relative, as the payload records name them; a root-level
        # launcher (outside the files folder) stays relative to the root.
        try:
            relative = path.relative_to(base).as_posix()
        except ValueError:
            relative = path.relative_to(source_dir).as_posix()
        key = relative.casefold()
        if key in exe_paths:
            raise ValueError(
                f"Case-insensitive duplicate executable paths: {exe_paths[key][0]!r} and {relative!r}"
            )
        exe_paths[key] = (relative, path)

    asset_records: dict[str, list[dict]] = {}
    for row in manifest.get("asset_patches", []):
        if not isinstance(row, dict) or not str(row.get("source_path", "")).lower().endswith(".exe"):
            continue
        source_path = normalized_relative(row["source_path"])
        asset_records.setdefault(source_path.casefold(), []).append(row)

    target_records = {
        normalized_relative(row["path"]).casefold(): row
        for row in manifest.get("target_files", [])
        if isinstance(row, dict) and row.get("path")
    }
    default_exe_name = str(manifest.get("output", {}).get("default_exe_name", ""))
    launcher = manifest.get("export_summary", {}).get("launcher", {})
    runner_files = {
        normalized_relative(path).casefold()
        for path in manifest.get("export_summary", {}).get("runner_files", [])
    }
    launcher_output = normalized_relative(launcher.get("output", "")) if launcher.get("output") else ""
    launcher_key = launcher_output.casefold()
    if launcher_key and launcher_key in asset_records:
        raise ValueError(f"Launcher executable cannot also be an asset payload: {launcher_output}")
    if launcher_output and Path(launcher_output).parent != Path("."):
        raise ValueError(f"Patcher launcher executable must be at bundle root: {launcher_output}")

    for key, (relative, path) in exe_paths.items():
        require_pe32_x86(path)
        if relative.casefold().startswith("payload/"):
            rows = asset_records.get(key, [])
            if len(rows) != 1:
                raise ValueError(f"Payload executable must have exactly one manifest asset record: {relative}")
            row = rows[0]
            file_path = normalized_relative(row.get("file_path", ""))
            output_file_path = normalized_relative(row.get("output_file_path", ""))
            if not file_path.lower().endswith(".exe") or not output_file_path.lower().endswith(".exe"):
                raise ValueError(f"Executable asset record has non-executable target paths: {relative}")
            if output_file_path != default_exe_name:
                raise ValueError(f"Executable asset output does not match output.default_exe_name: {relative}")
            if "core_executable" not in row.get("requires", []):
                raise ValueError(f"Executable asset is not gated by core_executable: {relative}")
            actual_sha = sha256_file(path).lower()
            actual_size = path.stat().st_size
            if str(row.get("source_sha256", "")).lower() != actual_sha or row.get("source_size") != actual_size:
                raise ValueError(f"Executable asset source hash/size mismatch: {relative}")
            expected_sha = str(row.get("expected_target_sha256", "")).lower()
            expected_size = row.get("expected_target_size")
            if len(expected_sha) != 64 or expected_size is None:
                raise ValueError(f"Executable asset lacks exact target identity: {relative}")
            target = target_records.get(file_path.casefold())
            if not target:
                raise ValueError(f"Executable asset has no matching target_files record: {relative}")
            if str(target.get("sha256", "")).lower() != expected_sha or target.get("size") != expected_size:
                raise ValueError(f"Executable asset target identity disagrees with target_files: {relative}")
            continue

        if (
            launcher.get("status") != "built"
            or key != launcher_output.casefold()
            or key not in runner_files
            or str(launcher.get("sha256", "")).lower() != sha256_file(path).lower()
            or launcher.get("size") != path.stat().st_size
        ):
            raise ValueError(f"Root executable is not an attested patcher launcher: {relative}")

    missing_payloads = sorted(key for key in asset_records if key not in exe_paths)
    if missing_payloads:
        raise ValueError(f"Manifest references missing executable payload: {missing_payloads[0]}")


# The README at the top of the bundle (export_offline_patch_bundle.write_bundle_runner_files).
README_PATTERN = re.compile(r"^README-[^/]*-PATCHER\.txt$")
# The release manifest's list of the HD art zips (offline_vf2_patcher.HD_ART_DOWNLOADS_KEY).
HD_ART_DOWNLOADS = "hd_art_downloads"


def generated_files(source_dir: Path, others: list[Path], records: list[dict]) -> dict[Path, bytes]:
    """What the patcher zip holds in place of manifest.json and the README when HD art zips are moved out (nothing
    when none are): the manifest with hd_art_downloads, the README with the notes saying to download them."""
    changed: dict[Path, bytes] = {}
    if not records:
        return changed
    base = manifest_dir(source_dir)
    manifest = load_manifest(source_dir)
    manifest[HD_ART_DOWNLOADS] = records
    changed[base / "manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    folder = f'"{base.name}", the folder that holds manifest.json'
    for path in others:
        if path.parent == source_dir and README_PATTERN.match(path.name):
            text = path.read_bytes().decode("utf-8").rstrip("\r\n")
            changed[path] = (text + "\n\n" + hd_art_zips.notes(records, folder) + "\n").replace(
                "\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
    return changed


def largest_records(plan: dict, art_sizes: dict[str, int]) -> list[dict]:
    """The records hd_art_zips.write will give for this plan, before the zips are written: every file's size as it
    is, each zip's size the largest under the gate and every SHA-256 the same length, so their JSON is never shorter
    than the real records'."""
    digest = "0" * 64
    return [{"name": z["name"], "scale": z["scale"], "size": hd_art_zips.GATE - 1, "sha256": digest,
             "files": {rel: {"size": art_sizes[rel], "sha256": digest} for rel in z["members"]}}
            for z in plan["zips"]]


def package(source_dir: Path, archive: Path, compresslevel: int = 9) -> int:
    """The bundle as one ZIP, under the size gate (work/hd_art_zips.py; the owner's release rule): HD Graphics' art
    (hd_art/<k>x beside manifest.json) ships inside, unless it would take the ZIP to the gate; then the largest scale
    moves out into a zip of its own beside it (in parts when it is over the gate by itself), the next too if need be,
    manifest.json lists those zips (hd_art_downloads: each one's size and SHA-256, and each file's, for the patcher's
    ready check) and the README says to download them. Any zip at or over the gate is refused (ValueError)."""
    source_dir = source_dir.resolve()
    archive = archive.resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(source_dir)
    archive.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(path for path in source_dir.rglob("*") if path.is_file())
    validate_executable_inventory(source_dir, files)
    base = manifest_dir(source_dir)
    prefix = f"{source_dir.name}/" + (f"{base.relative_to(source_dir).as_posix()}/" if base != source_dir else "")
    art = {path.relative_to(base).as_posix(): path for path in files
           if base in path.parents and hd_art_zips.scale_of(path.relative_to(base).as_posix()) is not None}
    others = [path for path in files if path not in art.values()]
    hd_art_zips.clear(archive.parent, archive.stem)
    archive.unlink(missing_ok=True)          # an earlier build's, never left looking like this one
    member = {path: f"{source_dir.name}/{path.relative_to(source_dir).as_posix()}" for path in others}
    members = {member[path]: path.stat().st_size for path in others}
    art_sizes = {rel: path.stat().st_size for rel, path in art.items()}
    # The zips the plan moves out make manifest.json and the README bigger (a record for every file moved out, the
    # notes), so the plan is made again with them at their generated size until it moves out no other scale.
    moved: list[int] | None = None
    while True:
        plan = hd_art_zips.plan(members, art_sizes, archive.stem, "vf2", prefix)
        scales = sorted({z["scale"] for z in plan["zips"]})
        if scales == moved:
            break
        moved = scales
        for path, data in generated_files(source_dir, others, largest_records(plan, art_sizes)).items():
            members[member[path]] = len(data)
    records = hd_art_zips.write(plan, art, archive.parent) if plan["zips"] else []
    changed = generated_files(source_dir, others, records)
    inside = {art[rel] for rel in plan["inside"]}
    try:
        with zipfile.ZipFile(
            archive,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=compresslevel,
            allowZip64=True,
        ) as output:
            for path in files:
                if path in art.values() and path not in inside:
                    continue                                   # in an HD art zip
                relative = path.relative_to(source_dir).as_posix()
                if path in changed:
                    output.writestr(f"{source_dir.name}/{relative}", changed[path])
                else:                                          # an art pack is compressed already: stored
                    output.write(path, f"{source_dir.name}/{relative}",
                                 zipfile.ZIP_STORED if path.suffix == ".hdart" else None)
        hd_art_zips.check_size(archive)
    except hd_art_zips.HdArtZipError:
        archive.unlink(missing_ok=True)
        raise
    return len(files) - len(art) + len(inside)


def main():
    parser = argparse.ArgumentParser(
        description="Create a compact patcher ZIP with portable forward-slash file entries."
    )
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--compresslevel", type=int, default=9, choices=range(0, 10))
    args = parser.parse_args()
    count = package(args.source_dir, args.archive, args.compresslevel)
    print(f"files={count}")
    print(f"bytes={args.archive.stat().st_size}")
    print(f"sha256={sha256_file(args.archive)}")


if __name__ == "__main__":
    main()
