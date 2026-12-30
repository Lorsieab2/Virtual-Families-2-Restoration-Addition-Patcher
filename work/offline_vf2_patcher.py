#!/usr/bin/env python3
"""Offline JSON byte patcher for user-provided VF2 PC installs.

This tool deliberately avoids runtime injection, process memory editing,
packers, obfuscation, and admin-only install locations. It edits files on disk
only after validating the requested original bytes.
"""

from __future__ import annotations

import argparse
import ctypes
import dataclasses
import datetime as _dt
import hashlib
import importlib
import json
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from picture_kit import styles as picture_styles  # the picture kit (Sharp Picture.ini)


BACKUP_MANIFEST = "vf2_patch_backup_manifest.json"
DEFAULT_BACKUP_ROOT = ".vf2_patch_backups"
# Kept when a modded output folder is refreshed: the Unicode Font tool's choice and font file
# (src/vf2_unicode_font.py), so patching the same folder again keeps the player's font.
KEPT_ON_REFRESH = ("Virtual Families 2 Patcher Files", "Unicode Font")
# Kept there too: the Pick an Event / Custom Events picks the player has already paid for and that still wait to show
# (work/patch_mobile_furniture_pack.py PENDING_EVENTS_FILE_NAME). Deleting it would lose them and their money.
PENDING_EVENTS_ON_REFRESH = "Pending Events.dat"
DEFAULT_EXE_NAME = "Virtual Families 2.exe"
DESKTOP_RUNTIME_SOURCE_FILENAME_RE = re.compile(r"DESKTOP-[A-Za-z0-9]+", flags=re.IGNORECASE)
EXECUTABLE_OVERLAY_SETTINGS = {
    "island_events",
    "cheat_upgrades",
    "holiday_ornaments_collection",
    "behavior_patches",
    "mobile_renovations",
    "mobile_sound_assets",
}
# Mobile sound files are a post-asset route toggle.  They share the runtime
# flag validation path but do not have a linked executable overlay record.
# Only settings in this set must be represented by the exact EXE matrix.
EXECUTABLE_OVERLAY_MATRIX_SETTINGS = EXECUTABLE_OVERLAY_SETTINGS - {
    "mobile_sound_assets",
}
RT_ICON = 3
RT_GROUP_ICON = 14
LARGE_ADDRESS_AWARE = 0x20              # the PE header's Characteristics: IMAGE_FILE_LARGE_ADDRESS_AWARE
INVALID_INSTALL_MESSAGE = (
    "No valid Virtual Families 2 Installation detected! Are you sure you downloaded it from the official website?\n\n"
    "Links:\n"
    "http://www.ldw.com/\n"
    "http://www.virtualfamilies.com/index.php"
)


try:
    import vf2_difficulty_sliders as difficulty_sliders
except ImportError:  # pragma: no cover - the module ships beside this one
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vf2_difficulty_sliders as difficulty_sliders
import vf2_custom_stuff  # noqa: E402 -- Custom Stuff: the player's own names, likes and dislikes
import vf2_save_folder as save_folder_resolver  # noqa: E402 -- Custom Save Folder: the one Python resolver


class PatchError(RuntimeError):
    """Raised for any validation or patching failure. Its text shows every path in the ordinary form: the file calls
    use the \\\\?\\ form (long_path), which the player never reads."""

    def __str__(self) -> str:
        return shown_path(super().__str__())


@dataclass(frozen=True)
class BytePatch:
    index: int
    file_path: str
    offset: int
    expected: bytes
    replacement: bytes
    note: str
    requires: tuple[str, ...]


@dataclass(frozen=True)
class AssetPatch:
    index: int
    file_path: str
    output_file_path: str | None
    source_path: str
    source_sha256: str
    source_size: int | None
    expected_target_sha256: str | None
    expected_target_pe_structures: tuple[dict[str, Any], ...]
    expected_target_size: int | None
    allow_missing_target: bool
    overwrite_existing: bool
    note: str
    requires: tuple[str, ...]
    restore: bool = False
    remove_when_disabled: bool = False
    # Reconfiguration only: hashes this manifest can itself leave at the
    # output path (see manifest_known_output_hashes).  Empty on a fresh apply.
    known_output_sha256: tuple[str, ...] = ()


@dataclass(frozen=True)
class PostAssetPatchVariant:
    index: int
    asset_sha256: str
    offset: int
    expected: bytes
    replacement: bytes
    note: str


@dataclass(frozen=True)
class PostAssetPatch:
    index: int
    file_path: str
    variants: tuple[PostAssetPatchVariant, ...]
    note: str
    requires: tuple[str, ...]
    # A Difficulty Sliders value record: the slider's setting id. Its replacement is the player's number (one
    # little-endian word of tenths), not the record's bytes, which hold the 1x default.
    slider_setting: str | None = None
    # Learning Skills Never Fails is ticked and this is the Skill/Career Practice Success word: it is written as
    # difficulty_sliders.NEVER_FAILS_TENTHS whatever the slider's own number (never-fails wins), and the record is
    # applied even while the slider's row is unticked.
    never_fails: bool = False


# Settings in this category are experimental: they default off, and no "all" option turns them on (the
# command line's --enable-all, the GUI's Enable All); the player ticks or --enable's each one by name.
EXPERIMENTAL_CATEGORY = "experimental"
EXPERIMENTAL_WARNING = "Experimental: not yet tested in a running game. Back up your saves before using it."


@dataclass(frozen=True)
class PatchSetting:
    id: str
    label: str
    description: str
    default: bool
    category: str = "main"
    readiness_status: str | None = None
    readiness_reason: str | None = None
    selection_policy: str | None = None
    # Settings that cannot be on together with this one (the manifest's "excludes"; always both ways).
    excludes: tuple[str, ...] = ()
    # A Difficulty Sliders row: its key ("prices" ...), so the GUI shows its Settings... window.
    slider_key: str | None = None

    @property
    def experimental(self) -> bool:
        return (self.category or "main").lower() == EXPERIMENTAL_CATEGORY

    @property
    def blocked(self) -> bool:
        if self.id == "island_events" and self.selection_policy == "experimental_diagnostic":
            return False
        return self.readiness_reason is not None


@dataclass(frozen=True)
class IconResource:
    resource_type: int
    name: int | str
    language: int
    data: bytes


ProgressCallback = Callable[[str], None]


# The longest path, in characters, the game can open: Windows' MAX_PATH is 260 including the closing NUL,
# and Virtual Families 2 is not long-path aware, so a game file past this is a file the game cannot load.
GAME_MAX_PATH_CHARS = 259
# The patcher's own reads and writes use the extended-length (\\?\) form at every length (long_path; plain_path
# and resolve_path give the ordinary form back). The save tools use the same helper: one module for the patcher and
# every tool (vf2_long_paths).
from vf2_long_paths import long_path, plain_path, resolve_path, shown_path  # noqa: E402,F401
import vf2_long_paths as lp  # noqa: E402


def check_game_path_lengths(output_dir: Path, rel_paths: list[str] | set[str]) -> None:
    """Refuse, before anything is written, a modded game folder the game could not read every file from.

    The game opens its files by full path and is not long-path aware, so a file the patcher writes past
    GAME_MAX_PATH_CHARS would be one the game cannot open. Checking up front means a too-deep output
    folder is refused with a clear message, never discovered part-way through an apply.
    """
    root = plain_path(output_dir)
    too_long = sorted(
        ((len(str(root / rel)), rel) for rel in rel_paths if len(str(root / rel)) > GAME_MAX_PATH_CHARS),
        reverse=True,
    )
    if not too_long:
        return
    length, rel = too_long[0]
    longest_rel = max(len(str(Path(rel))) for rel in rel_paths)
    allowed = GAME_MAX_PATH_CHARS - longest_rel - 1
    raise PatchError(
        f"The modded game folder is too deep for Windows: {len(too_long)} game file(s) would have a path "
        f"longer than {GAME_MAX_PATH_CHARS} characters, which Virtual Families 2 cannot open. The longest "
        f"would be {length} characters: {root / rel}\n\n"
        f"Choose a modded output folder whose own path is at most {allowed} characters long "
        f"(this one is {len(str(root))}), for example one directly under C:\\Games. Nothing was changed."
    )


def utc_now() -> str:
    # datetime.UTC is a 3.11 alias for datetime.timezone.utc. Using the alias
    # made a normal validate/apply run raise AttributeError on 3.9 and 3.10,
    # which are otherwise fine for this tool, so it raised the real minimum to
    # 3.11 for no benefit.
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    with long_path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise PatchError("Manifest root must be a JSON object.")
    return data


def invalid_install_message(manifest: dict[str, Any]) -> str:
    raw = manifest.get("invalid_install_message")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    runtime = manifest.get("runtime_requirements")
    if isinstance(runtime, dict):
        raw = runtime.get("invalid_install_message")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return INVALID_INSTALL_MESSAGE


def install_validation_error(manifest: dict[str, Any], detail: str) -> PatchError:
    return PatchError(f"{invalid_install_message(manifest)}\n\nDetails: {detail}")


def write_json(path: Path, data: dict[str, Any]) -> None:
    path = long_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def emit_progress(args: argparse.Namespace, message: str) -> None:
    message = shown_path(message)                  # paths as the player reads them, never the \\?\ form
    callback = getattr(args, "progress_callback", None)
    if callback is not None:
        callback(message)
    else:
        print(message)


def should_report_progress(current: int, total: int) -> bool:
    return total <= 20 or current in {1, total} or current % 100 == 0


def report_record_progress(
    args: argparse.Namespace,
    *,
    phase: str,
    kind: str,
    current: int,
    total: int,
    file_path: str,
    index: int,
    status: str = "ok",
) -> None:
    if not should_report_progress(current, total) and status == "ok":
        return
    emit_progress(args, f"{phase} {kind} {current}/{total}: #{index} {file_path} [{status}]")


def log_process_event(
    process_log: list[dict[str, Any]],
    *,
    phase: str,
    kind: str,
    status: str,
    index: int | None = None,
    file_path: str | None = None,
    note: str = "",
    error: str | None = None,
    **extra: Any,
) -> None:
    row: dict[str, Any] = {
        "timestamp_utc": utc_now(),
        "phase": phase,
        "kind": kind,
        "status": status,
    }
    if index is not None:
        row["index"] = index
    if file_path is not None:
        row["file_path"] = file_path
    if note:
        row["note"] = note
    if error:
        row["error"] = error
    row.update(extra)
    # The log keeps paths in the ordinary form (the file calls' \\?\ form never reaches it).
    process_log.append({key: shown_path(value) if isinstance(value, str) else value for key, value in row.items()})


# A dry run's view of the slots that hold the player's own pictures (vf2_my_pictures.dry_run_view): the
# originals a real run would see once the pictures are held. Empty except during a dry run's checks.
_DRY_RUN_VIEW: dict[str, bytes] = {}


def _view_key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(plain_path(path))))


def _viewed(path: Path) -> bytes | None:
    return _DRY_RUN_VIEW.get(_view_key(path)) if _DRY_RUN_VIEW else None


def _file_size(path: Path) -> int:
    data = _viewed(path)
    return len(data) if data is not None else path.stat().st_size


def sha256_file(path: Path) -> str:
    data = _viewed(path)
    if data is not None:
        return hashlib.sha256(data).hexdigest()
    h = hashlib.sha256()
    with long_path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_sha256(value: Any, field: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise PatchError(f"{field} is required.")
        return None
    if not isinstance(value, str):
        raise PatchError(f"{field} must be a SHA-256 hex string.")
    text = value.strip().lower()
    if text.startswith("sha256:"):
        text = text[7:]
    if not re.fullmatch(r"[0-9a-f]{64}", text):
        raise PatchError(f"{field} must be a 64-character SHA-256 hex string.")
    return text


def parse_hex_bytes(value: Any, field: str) -> bytes:
    if isinstance(value, list):
        try:
            return bytes(int(x) for x in value)
        except ValueError as exc:
            raise PatchError(f"{field} list must contain byte values 0..255.") from exc
    if not isinstance(value, str):
        raise PatchError(f"{field} must be a hex string or list of bytes.")
    text = value.strip()
    if text.startswith("hex:"):
        text = text[4:]
    text = re.sub(r"[^0-9a-fA-F]", "", text)
    if len(text) % 2:
        raise PatchError(f"{field} has an odd number of hex digits.")
    try:
        return bytes.fromhex(text)
    except ValueError as exc:
        raise PatchError(f"{field} is not valid hexadecimal.") from exc


def parse_int(value: Any, field: str) -> int:
    if isinstance(value, int):
        if value < 0:
            raise PatchError(f"{field} must be non-negative.")
        return value
    if isinstance(value, str):
        try:
            parsed = int(value, 0)
        except ValueError as exc:
            raise PatchError(f"{field} must be an integer or 0x-prefixed string.") from exc
        if parsed < 0:
            raise PatchError(f"{field} must be non-negative.")
        return parsed
    raise PatchError(f"{field} must be an integer or 0x-prefixed string.")


def normalize_setting_id(value: Any, field: str = "setting id") -> str:
    if not isinstance(value, str) or not value.strip():
        raise PatchError(f"{field} must be a non-empty string.")
    setting_id = value.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", setting_id):
        raise PatchError(f"{field} contains unsupported characters: {value!r}")
    return setting_id


def split_cli_ids(values: list[str] | None, field: str) -> list[str]:
    ids: list[str] = []
    for value in values or []:
        for part in value.split(","):
            part = part.strip()
            if part:
                ids.append(normalize_setting_id(part, field))
    return ids


def normalize_rel_path(value: Any, field: str = "file path") -> str:
    if not isinstance(value, str) or not value.strip():
        raise PatchError(f"{field} must be a non-empty relative path.")
    raw = value.replace("/", os.sep).replace("\\", os.sep).strip()
    candidate = Path(raw)
    if candidate.is_absolute() or candidate.drive:
        raise PatchError(f"{field} must be relative: {value!r}")
    parts = candidate.parts
    if any(part in ("", ".", "..") for part in parts):
        raise PatchError(f"{field} must not contain '.', '..', or empty segments: {value!r}")
    return str(Path(*parts))


def canonical_rel_path_key(rel_path: str) -> str:
    """Return a platform-independent key matching Windows path semantics."""
    return str(Path(rel_path)).replace("\\", "/").casefold()


def _resolve_under(base: Path, rel_path: str, what: str) -> Path:
    # Checked in the ordinary form (plain_path), returned in the form the file I/O needs (long_path): a
    # resolved path comes back extended-length, so every read, write, temp file
    # and parent mkdir derived from it works however deep the folder sits.
    root = plain_path(long_path(base).resolve())
    candidate = root / rel_path
    reject_symlink_components(candidate, root, rel_path)
    resolved = plain_path(long_path(candidate).resolve())
    if resolved != root and root not in resolved.parents:
        raise PatchError(f"{what}: {rel_path}")
    return long_path(resolved)


def resolve_under_game_dir(game_dir: Path, rel_path: str) -> Path:
    return _resolve_under(game_dir, rel_path, "Path escapes game directory")


def resolve_under_manifest_dir(manifest_dir: Path, rel_path: str) -> Path:
    return _resolve_under(manifest_dir, rel_path, "Path escapes manifest directory")


def reject_symlink_components(candidate: Path, root: Path, rel_path: str) -> None:
    current = root
    for part in Path(rel_path).parts:
        current = current / part
        if long_path(current).is_symlink():
            raise PatchError(f"Symlink path components are not allowed: {rel_path}")


def resolve_under_backup_dir(backup_dir: Path, rel_path: str) -> Path:
    return _resolve_under(backup_dir, rel_path, "Backup path escapes backup directory")


def pe_timestamp(path: Path) -> int | None:
    try:
        with path.open("rb") as handle:
            dos = handle.read(0x40)
            if len(dos) < 0x40 or dos[:2] != b"MZ":
                return None
            pe_off = struct.unpack_from("<I", dos, 0x3C)[0]
            handle.seek(pe_off)
            pe = handle.read(0x18)
            if len(pe) < 0x18 or pe[:4] != b"PE\0\0":
                return None
            return struct.unpack_from("<I", pe, 8)[0]
    except OSError:
        return None


def pe_checksum_offset(data: bytes | bytearray) -> int:
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise PatchError("Executable checksum target does not have a valid DOS header.")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 0x18 > len(data) or data[pe_off:pe_off + 4] != b"PE\0\0":
        raise PatchError("Executable checksum target does not have a valid PE header.")
    optional_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    optional_offset = pe_off + 24
    if optional_size < 68 or optional_offset + optional_size > len(data):
        raise PatchError("Executable checksum target has a truncated optional header.")
    magic = struct.unpack_from("<H", data, optional_offset)[0]
    if magic not in {0x10B, 0x20B}:
        raise PatchError(f"Executable checksum target has unsupported optional-header magic 0x{magic:x}.")
    return optional_offset + 64


def compute_pe_checksum(data: bytes | bytearray) -> int:
    """Return the Windows PE checksum with the stored checksum field treated as zero."""
    checksum_offset = pe_checksum_offset(data)
    padded = bytes(data) + (b"\0" if len(data) & 1 else b"")
    checksum = 0
    for offset in range(0, len(padded), 2):
        word = 0 if checksum_offset <= offset < checksum_offset + 4 else struct.unpack_from("<H", padded, offset)[0]
        checksum = (checksum & 0xFFFF) + word + (checksum >> 16)
    checksum = (checksum & 0xFFFF) + (checksum >> 16)
    checksum = (checksum & 0xFFFF) + (checksum >> 16)
    return (checksum + len(data)) & 0xFFFFFFFF


def _with_4gb_memory(data: bytes, allow: bool) -> bytes:
    """The executable with the PE header's "large address aware" mark set or cleared, and its checksum recomputed.

    Marked, Windows gives the 32-bit game 4 GB of addresses instead of 2 GB, so 4x HD Graphics and Skin Tones have
    room. It uses no more memory than before by itself. Anything that is not a PE file comes back as it is.
    """
    try:
        checksum_offset = pe_checksum_offset(data)
    except PatchError:
        return data
    characteristics_offset = struct.unpack_from("<I", data, 0x3C)[0] + 22
    out = bytearray(data)
    flags = struct.unpack_from("<H", out, characteristics_offset)[0]
    flags = flags | LARGE_ADDRESS_AWARE if allow else flags & ~LARGE_ADDRESS_AWARE
    struct.pack_into("<H", out, characteristics_offset, flags)
    struct.pack_into("<I", out, checksum_offset, compute_pe_checksum(out))
    return bytes(out)


def allow_4gb_memory(path: Path) -> bool:
    """Let the finished modded executable use 4 GB; True if the file changed. Runs last: nothing hashes it after."""
    data = path.read_bytes()
    marked = _with_4gb_memory(data, True)
    if marked == data:
        return False
    path.chmod(path.stat().st_mode | 0o200)
    atomic_write(path, marked)
    return True


def has_4gb_memory(data: bytes) -> bool:
    try:
        pe_checksum_offset(data)
    except PatchError:
        return False
    return bool(struct.unpack_from("<H", data, struct.unpack_from("<I", data, 0x3C)[0] + 22)[0] & LARGE_ADDRESS_AWARE)


def _with_checksum_of(data: bytes | bytearray, source: bytes) -> bytes:
    """data with source's stored checksum (both PE files): allow_4gb_memory recomputed data's own."""
    out = bytearray(data)
    struct.pack_into("<I", out, pe_checksum_offset(out),
                     struct.unpack_from("<I", source, pe_checksum_offset(source))[0])
    return bytes(out)


def refresh_pe_checksum(path: Path) -> int:
    """Write and verify the nonzero Windows PE checksum required by the final EXE."""
    try:
        data = bytearray(path.read_bytes())
        checksum_offset = pe_checksum_offset(data)
        checksum = compute_pe_checksum(data)
        if checksum == 0:
            raise PatchError(f"Computed a zero PE checksum for {path}.")
        struct.pack_into("<I", data, checksum_offset, checksum)
        path.write_bytes(data)
        written = path.read_bytes()
    except PatchError:
        raise
    except OSError as exc:
        raise PatchError(f"Could not refresh the PE checksum in {path}: {exc}") from exc
    stored = struct.unpack_from("<I", written, checksum_offset)[0]
    expected = compute_pe_checksum(written)
    if stored != checksum or stored != expected:
        raise PatchError(
            f"PE checksum verification failed for {path}: stored 0x{stored:08x}, "
            f"expected 0x{expected:08x}."
        )
    return stored


def pe_structure_fingerprint(path: Path) -> dict[str, Any] | None:
    try:
        data = path.read_bytes()
        if len(data) < 0x40 or data[:2] != b"MZ":
            return None
        pe_off = struct.unpack_from("<I", data, 0x3C)[0]
        if pe_off + 0x18 > len(data) or data[pe_off:pe_off + 4] != b"PE\0\0":
            return None
        coff = pe_off + 4
        machine, section_count, timestamp, _symptr, _nsyms, opt_size, characteristics = struct.unpack_from(
            "<HHIIIHH",
            data,
            coff,
        )
        opt = coff + 20
        section_table = opt + opt_size
        if section_table + section_count * 40 > len(data):
            return None
        magic = struct.unpack_from("<H", data, opt)[0]
        if magic != 0x10B:
            return None

        sections = []
        for index in range(section_count):
            off = section_table + index * 40
            name = data[off:off + 8].split(b"\0", 1)[0].decode("ascii", "replace")
            virtual_size, virtual_address, raw_size, raw_ptr, _reloc_ptr, _line_ptr, _reloc_count, _line_count, flags = struct.unpack_from(
                "<IIIIIIHHI",
                data,
                off + 8,
            )
            if raw_ptr + raw_size > len(data):
                return None
            raw = data[raw_ptr:raw_ptr + raw_size]
            sections.append({
                "name": name,
                "virtual_address": f"0x{virtual_address:x}",
                "virtual_size": f"0x{virtual_size:x}",
                "raw_data_pointer": f"0x{raw_ptr:x}",
                "raw_data_size": f"0x{raw_size:x}",
                "characteristics": f"0x{flags:x}",
                "sha256": hashlib.sha256(raw).hexdigest(),
            })

        return {
            "format": "pe32-section-raw-v1",
            "pe_offset": f"0x{pe_off:x}",
            "machine": f"0x{machine:x}",
            "number_of_sections": section_count,
            "time_date_stamp": f"0x{timestamp:x}",
            "characteristics": f"0x{characteristics:x}",
            "optional_header_size": opt_size,
            "optional_magic": f"0x{magic:x}",
            "address_of_entry_point": f"0x{struct.unpack_from('<I', data, opt + 16)[0]:x}",
            "image_base": f"0x{struct.unpack_from('<I', data, opt + 28)[0]:x}",
            "section_alignment": f"0x{struct.unpack_from('<I', data, opt + 32)[0]:x}",
            "file_alignment": f"0x{struct.unpack_from('<I', data, opt + 36)[0]:x}",
            "size_of_image": f"0x{struct.unpack_from('<I', data, opt + 56)[0]:x}",
            "subsystem": f"0x{struct.unpack_from('<H', data, opt + 68)[0]:x}",
            "sections": sections,
        }
    except (OSError, struct.error):
        return None


def pe_structure_identity(structure: Any) -> dict[str, Any] | None:
    if not isinstance(structure, dict):
        return None
    sections = structure.get("sections")
    if not isinstance(sections, list):
        return None
    identity_sections = []
    for section in sections:
        if not isinstance(section, dict):
            return None
        identity_sections.append({
            "name": section.get("name"),
            "virtual_address": section.get("virtual_address"),
            "virtual_size": section.get("virtual_size"),
            "raw_data_pointer": section.get("raw_data_pointer"),
            "raw_data_size": section.get("raw_data_size"),
            "characteristics": section.get("characteristics"),
            "sha256": section.get("sha256"),
        })
    return {
        "format": structure.get("format"),
        "pe_offset": structure.get("pe_offset"),
        "machine": structure.get("machine"),
        "number_of_sections": structure.get("number_of_sections"),
        "characteristics": structure.get("characteristics"),
        "optional_header_size": structure.get("optional_header_size"),
        "optional_magic": structure.get("optional_magic"),
        "address_of_entry_point": structure.get("address_of_entry_point"),
        "image_base": structure.get("image_base"),
        "section_alignment": structure.get("section_alignment"),
        "file_alignment": structure.get("file_alignment"),
        "size_of_image": structure.get("size_of_image"),
        "subsystem": structure.get("subsystem"),
        "sections": identity_sections,
    }


def pe_structure_matches(path: Path, expected: Any) -> bool:
    expected_identity = pe_structure_identity(expected)
    if expected_identity is None:
        return False
    actual = pe_structure_fingerprint(path)
    return pe_structure_identity(actual) == expected_identity


def normalize_pe_structure_list(raw: Any, field: str) -> tuple[dict[str, Any], ...]:
    if raw is None:
        return ()
    if isinstance(raw, dict):
        return (raw,)
    if isinstance(raw, list):
        rows = []
        for index, row in enumerate(raw):
            if not isinstance(row, dict):
                raise PatchError(f"{field} #{index} must be an object.")
            rows.append(row)
        return tuple(rows)
    raise PatchError(f"{field} must be an object or array of objects.")


def pe_structure_matches_any(path: Path, expected_rows: tuple[dict[str, Any], ...]) -> bool:
    return any(pe_structure_matches(path, expected) for expected in expected_rows)


def relative_to_game_dir(game_dir: Path, path: Path) -> str:
    try:
        return str(plain_path(long_path(path).resolve()).relative_to(plain_path(long_path(game_dir).resolve())))
    except ValueError:
        return str(plain_path(path))


def resolve_expected_exe_target(
    game_dir: Path,
    rel_path: str,
    expected_pe_structures: tuple[dict[str, Any], ...],
) -> tuple[Path, str, bool]:
    """Resolve an EXE target by its manifest path; PE layout is never an identity fallback."""
    target = resolve_under_game_dir(game_dir, rel_path)
    return target, rel_path, False


def windows_file_versions(path: Path) -> dict[str, str]:
    if os.name != "nt":
        return {}

    class VSFixedFileInfo(ctypes.Structure):
        _fields_ = [
            ("dwSignature", ctypes.c_uint32),
            ("dwStrucVersion", ctypes.c_uint32),
            ("dwFileVersionMS", ctypes.c_uint32),
            ("dwFileVersionLS", ctypes.c_uint32),
            ("dwProductVersionMS", ctypes.c_uint32),
            ("dwProductVersionLS", ctypes.c_uint32),
            ("dwFileFlagsMask", ctypes.c_uint32),
            ("dwFileFlags", ctypes.c_uint32),
            ("dwFileOS", ctypes.c_uint32),
            ("dwFileType", ctypes.c_uint32),
            ("dwFileSubtype", ctypes.c_uint32),
            ("dwFileDateMS", ctypes.c_uint32),
            ("dwFileDateLS", ctypes.c_uint32),
        ]

    def dotted(ms: int, ls: int) -> str:
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"

    try:
        version = ctypes.windll.version  # type: ignore[attr-defined]
        size = version.GetFileVersionInfoSizeW(str(path), None)
        if not size:
            return {}
        buffer = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(str(path), 0, size, buffer):
            return {}
        info_ptr = ctypes.c_void_p()
        info_len = ctypes.c_uint()
        if not version.VerQueryValueW(buffer, "\\", ctypes.byref(info_ptr), ctypes.byref(info_len)):
            return {}
        if info_len.value < ctypes.sizeof(VSFixedFileInfo):
            return {}
        info = ctypes.cast(info_ptr, ctypes.POINTER(VSFixedFileInfo)).contents
        if info.dwSignature != 0xFEEF04BD:
            return {}
        return {
            "file_version": dotted(info.dwFileVersionMS, info.dwFileVersionLS),
            "product_version": dotted(info.dwProductVersionMS, info.dwProductVersionLS),
        }
    except Exception:
        return {}


def _win32_resource_failure(action: str) -> PatchError:
    error_code = ctypes.get_last_error()
    if error_code:
        detail = ctypes.FormatError(error_code).strip()
        return PatchError(f"{action} failed (Windows error {error_code}: {detail}).")
    return PatchError(f"{action} failed (Windows did not report an error code).")


def _decode_resource_identifier(pointer: int | None) -> int | str:
    address = int(pointer or 0)
    if address <= 0xFFFF:
        return address
    return ctypes.wstring_at(address)


def _resource_identifier_pointer(
    value: int | str,
    keepalive: list[Any],
) -> ctypes.c_void_p:
    if isinstance(value, int):
        if value < 0 or value > 0xFFFF:
            raise PatchError(f"Invalid integer resource identifier: {value}.")
        return ctypes.c_void_p(value)
    buffer = ctypes.create_unicode_buffer(value)
    keepalive.append(buffer)
    return ctypes.cast(buffer, ctypes.c_void_p)


def _icon_resource_sort_key(resource: IconResource) -> tuple[Any, ...]:
    name_key: tuple[int, Any]
    if isinstance(resource.name, int):
        name_key = (0, resource.name)
    else:
        name_key = (1, resource.name)
    return resource.resource_type, *name_key, resource.language


def _canonical_icon_resources(resources: tuple[IconResource, ...] | list[IconResource]) -> tuple[IconResource, ...]:
    canonical = tuple(sorted(resources, key=_icon_resource_sort_key))
    seen: set[tuple[int, int | str, int]] = set()
    for resource in canonical:
        if resource.resource_type not in {RT_ICON, RT_GROUP_ICON}:
            raise PatchError(f"Unexpected executable icon resource type: {resource.resource_type}.")
        if not isinstance(resource.name, (int, str)) or resource.name == "":
            raise PatchError("Executable icon resource names must be non-empty strings or integer IDs.")
        if resource.language < 0 or resource.language > 0xFFFF:
            raise PatchError(f"Invalid executable icon resource language: {resource.language}.")
        if not resource.data:
            raise PatchError("Executable icon resources must not be empty.")
        identity = (resource.resource_type, resource.name, resource.language)
        if identity in seen:
            raise PatchError(f"Duplicate executable icon resource: {identity!r}.")
        seen.add(identity)
    return canonical


def _validate_group_icon_resources(resources: tuple[IconResource, ...]) -> None:
    """Validate GRPICONDIR records and their referenced RT_ICON images."""
    icon_sizes: dict[int, set[int]] = {}
    for resource in resources:
        if resource.resource_type == RT_ICON and isinstance(resource.name, int):
            icon_sizes.setdefault(resource.name, set()).add(len(resource.data))

    for resource in resources:
        if resource.resource_type != RT_GROUP_ICON:
            continue
        if len(resource.data) < 6:
            raise PatchError(f"Windows icon group {resource.name!r} has a truncated GRPICONDIR header.")
        reserved, image_type, image_count = struct.unpack_from("<HHH", resource.data)
        if reserved != 0 or image_type != 1 or image_count == 0:
            raise PatchError(
                f"Windows icon group {resource.name!r} has an invalid GRPICONDIR header "
                f"(reserved={reserved}, type={image_type}, count={image_count})."
            )
        expected_size = 6 + (image_count * 14)
        if len(resource.data) != expected_size:
            raise PatchError(
                f"Windows icon group {resource.name!r} has size {len(resource.data)}, "
                f"but its {image_count} entries require {expected_size} bytes."
            )
        for entry_index in range(image_count):
            entry_offset = 6 + (entry_index * 14)
            _width, _height, _colors, entry_reserved, _planes, _bits, image_size, image_id = (
                struct.unpack_from("<BBBBHHIH", resource.data, entry_offset)
            )
            if entry_reserved != 0:
                raise PatchError(
                    f"Windows icon group {resource.name!r} entry {entry_index} has a nonzero reserved byte."
                )
            available_sizes = icon_sizes.get(image_id)
            if not available_sizes:
                raise PatchError(
                    f"Windows icon group {resource.name!r} entry {entry_index} references missing "
                    f"RT_ICON ID {image_id}."
                )
            if image_size not in available_sizes:
                raise PatchError(
                    f"Windows icon group {resource.name!r} entry {entry_index} declares {image_size} bytes "
                    f"for RT_ICON ID {image_id}, but the available resource sizes are "
                    f"{sorted(available_sizes)}."
                )


def validate_executable_shell_icon(path: Path, sizes: tuple[int, ...] = (16, 32, 48)) -> tuple[int, ...]:
    """Prove that Windows can extract the executable icon at shell/taskbar sizes."""
    if os.name != "nt":
        raise PatchError("Executable icon validation is supported only on Windows.")
    if not path.is_file():
        raise PatchError(f"Executable icon validation target does not exist: {path}")
    if not sizes or any(not isinstance(size, int) or size <= 0 for size in sizes):
        raise PatchError("Executable icon validation sizes must be positive integers.")

    user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
    user32.PrivateExtractIconsW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_uint),
        ctypes.c_uint,
        ctypes.c_uint,
    ]
    user32.PrivateExtractIconsW.restype = ctypes.c_uint
    user32.DestroyIcon.argtypes = [ctypes.c_void_p]
    user32.DestroyIcon.restype = ctypes.c_int

    validated: list[int] = []
    for size in sizes:
        icon_handle = ctypes.c_void_p()
        icon_id = ctypes.c_uint()
        ctypes.set_last_error(0)
        extracted = user32.PrivateExtractIconsW(
            str(path),
            0,
            size,
            size,
            ctypes.byref(icon_handle),
            ctypes.byref(icon_id),
            1,
            0,
        )
        try:
            if extracted != 1 or not icon_handle.value:
                error_code = ctypes.get_last_error()
                detail = f" Win32 error {error_code}." if error_code else ""
                raise PatchError(
                    f"Windows could not extract a {size}x{size} shell icon from {path}." + detail
                )
            validated.append(size)
        finally:
            if icon_handle.value:
                user32.DestroyIcon(icon_handle)
    return tuple(validated)


def _enumerate_executable_icon_resources(path: Path) -> tuple[IconResource, ...]:
    if os.name != "nt":
        raise PatchError("Executable icon preservation is supported only on Windows.")
    if not path.is_file():
        raise PatchError(f"Executable icon source does not exist: {path}")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    name_callback_type = ctypes.WINFUNCTYPE(  # type: ignore[attr-defined]
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ssize_t,
    )
    language_callback_type = ctypes.WINFUNCTYPE(  # type: ignore[attr-defined]
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ushort,
        ctypes.c_ssize_t,
    )
    kernel32.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32]
    kernel32.LoadLibraryExW.restype = ctypes.c_void_p
    kernel32.FreeLibrary.argtypes = [ctypes.c_void_p]
    kernel32.FreeLibrary.restype = ctypes.c_int
    kernel32.EnumResourceNamesW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        name_callback_type,
        ctypes.c_ssize_t,
    ]
    kernel32.EnumResourceNamesW.restype = ctypes.c_int
    kernel32.EnumResourceLanguagesW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        language_callback_type,
        ctypes.c_ssize_t,
    ]
    kernel32.EnumResourceLanguagesW.restype = ctypes.c_int
    kernel32.FindResourceExW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ushort,
    ]
    kernel32.FindResourceExW.restype = ctypes.c_void_p
    kernel32.LoadResource.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.LoadResource.restype = ctypes.c_void_p
    kernel32.LockResource.argtypes = [ctypes.c_void_p]
    kernel32.LockResource.restype = ctypes.c_void_p
    kernel32.SizeofResource.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.SizeofResource.restype = ctypes.c_uint32

    load_flags = 0x00000002 | 0x00000020  # LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE
    module = kernel32.LoadLibraryExW(str(path), None, load_flags)
    if not module:
        raise _win32_resource_failure(f"Loading executable resources from {path}")

    resources: list[IconResource] = []
    callback_errors: list[PatchError] = []
    try:
        for resource_type in (RT_ICON, RT_GROUP_ICON):
            def on_name(
                callback_module: int,
                type_pointer: int,
                name_pointer: int,
                _parameter: int,
                *,
                current_type: int = resource_type,
            ) -> int:
                def on_language(
                    language_module: int,
                    language_type_pointer: int,
                    language_name_pointer: int,
                    language: int,
                    _language_parameter: int,
                ) -> int:
                    try:
                        resource_info = kernel32.FindResourceExW(
                            language_module,
                            language_type_pointer,
                            language_name_pointer,
                            language,
                        )
                        if not resource_info:
                            raise _win32_resource_failure(f"Finding icon resource in {path}")
                        size = kernel32.SizeofResource(language_module, resource_info)
                        loaded = kernel32.LoadResource(language_module, resource_info)
                        if not loaded:
                            raise _win32_resource_failure(f"Loading icon resource from {path}")
                        data_pointer = kernel32.LockResource(loaded)
                        if size and not data_pointer:
                            raise _win32_resource_failure(f"Locking icon resource from {path}")
                        resources.append(
                            IconResource(
                                resource_type=current_type,
                                name=_decode_resource_identifier(language_name_pointer),
                                language=int(language),
                                data=ctypes.string_at(data_pointer, size),
                            )
                        )
                        return 1
                    except PatchError as exc:
                        callback_errors.append(exc)
                        return 0
                    except Exception as exc:
                        callback_errors.append(PatchError(f"Could not read icon resource from {path}: {exc}"))
                        return 0

                language_callback = language_callback_type(on_language)
                ctypes.set_last_error(0)
                enumerated = kernel32.EnumResourceLanguagesW(
                    callback_module,
                    type_pointer,
                    name_pointer,
                    language_callback,
                    0,
                )
                if not enumerated and not callback_errors:
                    callback_errors.append(_win32_resource_failure(f"Enumerating icon resource languages in {path}"))
                return 0 if callback_errors else 1

            name_callback = name_callback_type(on_name)
            ctypes.set_last_error(0)
            enumerated = kernel32.EnumResourceNamesW(
                module,
                ctypes.c_void_p(resource_type),
                name_callback,
                0,
            )
            if callback_errors:
                raise callback_errors[0]
            if not enumerated:
                error_code = ctypes.get_last_error()
                if error_code in {1812, 1813}:  # No resource section, or requested type not found.
                    continue
                raise _win32_resource_failure(f"Enumerating executable icon resources in {path}")
    finally:
        kernel32.FreeLibrary(module)

    return _canonical_icon_resources(resources)


def read_executable_icon_resources(path: Path) -> tuple[IconResource, ...]:
    resources = _enumerate_executable_icon_resources(path)
    icon_count = sum(resource.resource_type == RT_ICON for resource in resources)
    group_count = sum(resource.resource_type == RT_GROUP_ICON for resource in resources)
    if not icon_count or not group_count:
        raise PatchError(
            f"The stock executable does not contain a complete Windows icon resource set: {path} "
            f"(RT_ICON={icon_count}, RT_GROUP_ICON={group_count})."
        )
    _validate_group_icon_resources(resources)
    validate_executable_shell_icon(path)
    return resources


def _update_executable_icon_resources(path: Path, resources: tuple[IconResource, ...]) -> None:
    existing = _enumerate_executable_icon_resources(path)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.BeginUpdateResourceW.argtypes = [ctypes.c_wchar_p, ctypes.c_int]
    kernel32.BeginUpdateResourceW.restype = ctypes.c_void_p
    kernel32.UpdateResourceW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ushort,
        ctypes.c_void_p,
        ctypes.c_uint32,
    ]
    kernel32.UpdateResourceW.restype = ctypes.c_int
    kernel32.EndUpdateResourceW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    kernel32.EndUpdateResourceW.restype = ctypes.c_int

    update_handle = kernel32.BeginUpdateResourceW(str(path), 0)
    if not update_handle:
        raise _win32_resource_failure(f"Opening {path} for icon resource update")

    keepalive: list[Any] = []
    try:
        delete_order = sorted(existing, key=lambda item: item.resource_type != RT_GROUP_ICON)
        for resource in delete_order:
            type_pointer = _resource_identifier_pointer(resource.resource_type, keepalive)
            name_pointer = _resource_identifier_pointer(resource.name, keepalive)
            if not kernel32.UpdateResourceW(
                update_handle,
                type_pointer,
                name_pointer,
                resource.language,
                None,
                0,
            ):
                raise _win32_resource_failure(f"Removing an existing icon resource from {path}")

        add_order = sorted(resources, key=lambda item: item.resource_type == RT_GROUP_ICON)
        for resource in add_order:
            type_pointer = _resource_identifier_pointer(resource.resource_type, keepalive)
            name_pointer = _resource_identifier_pointer(resource.name, keepalive)
            data_buffer = ctypes.create_string_buffer(resource.data)
            keepalive.append(data_buffer)
            if not kernel32.UpdateResourceW(
                update_handle,
                type_pointer,
                name_pointer,
                resource.language,
                ctypes.cast(data_buffer, ctypes.c_void_p),
                len(resource.data),
            ):
                raise _win32_resource_failure(f"Writing a stock icon resource to {path}")

        committed = kernel32.EndUpdateResourceW(update_handle, 0)
        update_handle = None
        if not committed:
            raise _win32_resource_failure(f"Committing stock icon resources to {path}")
    except Exception:
        if update_handle:
            kernel32.EndUpdateResourceW(update_handle, 1)
        raise


def write_executable_icon_resources_atomic(path: Path, resources: tuple[IconResource, ...]) -> None:
    canonical = _canonical_icon_resources(resources)
    if not any(resource.resource_type == RT_ICON for resource in canonical):
        raise PatchError("Cannot write executable icon resources without at least one RT_ICON record.")
    if not any(resource.resource_type == RT_GROUP_ICON for resource in canonical):
        raise PatchError("Cannot write executable icon resources without at least one RT_GROUP_ICON record.")
    _validate_group_icon_resources(canonical)
    if not path.is_file():
        raise PatchError(f"Generated modded executable does not exist: {path}")

    descriptor, temp_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".vf2icon.exe", dir=path.parent)
    os.close(descriptor)
    temp = Path(temp_name)
    try:
        shutil.copy2(path, temp)
        temp.chmod(temp.stat().st_mode | 0o200)
        _update_executable_icon_resources(temp, canonical)
        refresh_pe_checksum(temp)
        written = _enumerate_executable_icon_resources(temp)
        if written != canonical:
            raise PatchError(f"Stock icon resource verification failed after updating {path}.")
        _validate_group_icon_resources(written)
        validate_executable_shell_icon(temp)
        path.chmod(path.stat().st_mode | 0o200)
        temp.replace(path)
    except PatchError:
        raise
    except OSError as exc:
        raise PatchError(f"Could not preserve stock executable icon resources in {path}: {exc}") from exc
    finally:
        if temp.exists():
            temp.unlink()


def manifest_slider_key(setting_id: str, raw: Any) -> str | None:
    """A setting's "slider" object: the known slider it is (by id and key), or PatchError."""
    if raw is None:
        return None
    slider = difficulty_sliders.SLIDER_BY_SETTING.get(setting_id)
    if not isinstance(raw, dict) or slider is None or raw.get("key") != slider.key:
        raise PatchError(f"Setting {setting_id!r} has a slider this patcher does not know.")
    return slider.key


def slider_tenths_for(args: argparse.Namespace, setting_id: str) -> int:
    """The word chosen for a Difficulty Sliders row: tenths of a multiplier, or the bank's whole percent (10, the
    normal game, when none was given)."""
    slider = difficulty_sliders.SLIDER_BY_SETTING[setting_id]
    values = getattr(args, "slider_values", None) or {}
    value = values.get(setting_id, values.get(slider.key))
    if value is None:
        value = getattr(args, slider.settings_key, None)
    if value is None:
        return difficulty_sliders.ONE_TENTHS
    word = slider.word(value)
    if word is None:
        wanted = ("a whole percent from 1 to 11" if slider.percent
                  else "a number from 0.1 to 10 in steps of 0.1")
        raise PatchError(f"{slider.label}: the value must be {wanted}, not {value!r}. Nothing was written.")
    return word


def never_fails_writes(raw: dict[str, Any], requires: tuple[str, ...], enabled_settings: set[str]) -> bool:
    """Whether Learning Skills Never Fails writes this record: the Skill/Career Practice Success slider's word, with
    Learning Skills Never Fails ticked and every other setting the record needs ticked (the slider's row need not be)."""
    info = raw.get("slider")
    if not isinstance(info, dict) or info.get("setting") != difficulty_sliders.NEVER_FAILS_SLIDER_SETTING:
        return False
    if difficulty_sliders.NEVER_FAILS_SETTING_ID not in enabled_settings:
        return False
    return set(requires) - {difficulty_sliders.NEVER_FAILS_SLIDER_SETTING} <= enabled_settings


def slider_choices_report(args: argparse.Namespace, enabled_settings: set[str]) -> dict[str, str]:
    """Each ticked slider's number, for the patch log ("prices_multiplier": "2"); the Skill/Career Practice Success
    slider says "always" while Learning Skills Never Fails is ticked (it wins)."""
    never_fails = difficulty_sliders.NEVER_FAILS_SETTING_ID in enabled_settings
    return {
        slider.settings_key: ("always (Learning Skills Never Fails)"
                              if never_fails and slider.setting_id == difficulty_sliders.NEVER_FAILS_SLIDER_SETTING
                              else slider.text_for(slider.number(slider_tenths_for(args, slider.setting_id))))
        for slider in difficulty_sliders.SLIDERS
        if slider.setting_id in enabled_settings
        or (never_fails and slider.setting_id == difficulty_sliders.NEVER_FAILS_SLIDER_SETTING)
    }


# Skin Tones' "Preferred skin tone" (the row's Settings... window; the owner, 2026-11-28, the same as the Virtual
# Villagers patcher): 0 no preference, else a tone 1..10 or 15 (Default/Base Game) that 4 in 5 randomly made family
# members get. Written beside the Skin Tones DLL as vf2_skin_tones.CHOICE_FILE ("0".."10", "15"), read by the DLL when
# the game starts (missing or unreadable: no preference). --skin-tone-preference sets it; when it is not given the file
# is left as it is. Its Random Inheritance (the owner, 2026-12-04: the same window's tick and "Chance of random skin
# tone" slider) is written the same way as vf2_skin_tones.RANDOM_FILE ("0" off, "1".."100");
# --skin-tone-random-inheritance sets it.
SKIN_TONES_SETTING = "skin_tones"
SKIN_TONES_DLL = "vf2skin_b200.dll"
SKIN_TONES_FOLDER = "Virtual Families 2 Patcher Files"


def skin_tone_preference_for(args: argparse.Namespace) -> int | None:
    """The Preferred skin tone this run writes (0..10 or 15), or None to leave the file as it is."""
    value = getattr(args, "skin_tone_preference", None)
    if value is None:
        return None
    import vf2_skin_tones
    if isinstance(value, bool) or not isinstance(value, int) or value not in vf2_skin_tones.PREFERENCE_VALUES:
        raise PatchError(f"Skin Tones: the preferred skin tone must be 0 (no preference), a tone from 1 to "
                         f"{vf2_skin_tones.TONE_COUNT} or {vf2_skin_tones.GAME_OWN} (Default/Base Game), not "
                         f"{value!r}. Nothing was written.")
    return value


def skin_tone_random_for(args: argparse.Namespace) -> int | None:
    """Random Inheritance's chance this run writes (0 off, 1..100), or None to leave the file as it is."""
    value = getattr(args, "skin_tone_random_inheritance", None)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise PatchError(f"Skin Tones: the chance of a random skin tone must be 0 (off) to 100, not {value!r}. "
                         "Nothing was written.")
    return value


def skin_tone_preference_path() -> str:
    """The Preferred skin tone file, relative to the game folder (backed up with every apply)."""
    import vf2_skin_tones
    return f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.CHOICE_FILE}"


def read_skin_tone_preference(output_dir: Path | None) -> int | None:
    """The Preferred skin tone the folder has now (0..10), or None when it has none or it cannot be read. Read before
    the output folder is refreshed, which removes it, so an apply without --skin-tone-preference keeps it."""
    if output_dir is None:
        return None
    import vf2_skin_tones
    try:
        text = (output_dir / SKIN_TONES_FOLDER / vf2_skin_tones.CHOICE_FILE).read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return int(text) if text.isdigit() and int(text) in vf2_skin_tones.PREFERENCE_VALUES else None


def skin_tone_random_path() -> str:
    """Random Inheritance's file, relative to the game folder (backed up with every apply)."""
    import vf2_skin_tones
    return f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.RANDOM_FILE}"


def read_skin_tone_random(output_dir: Path | None) -> int | None:
    """Random Inheritance's chance the folder has now (0..100), or None when it has none or it cannot be read."""
    if output_dir is None:
        return None
    import vf2_skin_tones
    try:
        text = (output_dir / SKIN_TONES_FOLDER / vf2_skin_tones.RANDOM_FILE).read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return int(text) if text.isdigit() and 0 <= int(text) <= 100 else None


def _skin_tone_preference_backup_paths(output_dir: Path, enabled_settings: set[str]) -> tuple[str, ...]:
    """The Preferred skin tone and Random Inheritance files, for the run's backup, when the run may change them: Skin
    Tones is ticked (they may be written) or the file is there (it may be rewritten or removed)."""
    return tuple(rel for rel in (skin_tone_preference_path(), skin_tone_random_path(), skin_tone_twins_path())
                 if SKIN_TONES_SETTING in enabled_settings or resolve_under_game_dir(output_dir, rel).is_file())


def write_skin_tone_preference(args: argparse.Namespace, output_dir: Path, enabled_settings: set[str],
                               process_log: list[dict[str, Any]], kept: int | None = None) -> None:
    """With Skin Tones installed, the Preferred skin tone beside its DLL; without it, that file taken out. `kept`: the
    folder's own choice from before the run (read_skin_tone_preference), used when the run names none."""
    import vf2_skin_tones
    folder = output_dir / SKIN_TONES_FOLDER
    target = folder / vf2_skin_tones.CHOICE_FILE
    preferred = skin_tone_preference_for(args)
    if preferred is None:
        preferred = kept
    installed = SKIN_TONES_SETTING in enabled_settings and (folder / SKIN_TONES_DLL).is_file()
    try:
        if not installed:
            if target.is_file():
                target.unlink()
                log_process_event(process_log, phase="apply", kind="skin_tone_preference", status="removed",
                                  output_file_path=f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.CHOICE_FILE}")
            return
        if preferred is None:
            return
        data = vf2_skin_tones.choice_text(preferred).encode("ascii")
        if target.is_file() and target.read_bytes() == data:
            return
        atomic_write(target, data)
    except OSError as exc:
        raise PatchError(f"Could not write the Preferred skin tone ({target}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="skin_tone_preference", status="success",
                      output_file_path=f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.CHOICE_FILE}", preferred=preferred)


def write_skin_tone_random(args: argparse.Namespace, output_dir: Path, enabled_settings: set[str],
                           process_log: list[dict[str, Any]], kept: int | None = None) -> None:
    """With Skin Tones installed, Random Inheritance's chance beside its DLL; without it, that file taken out. `kept`:
    the folder's own chance from before the run (read_skin_tone_random), used when the run names none."""
    import vf2_skin_tones
    folder = output_dir / SKIN_TONES_FOLDER
    target = folder / vf2_skin_tones.RANDOM_FILE
    chance = skin_tone_random_for(args)
    if chance is None:
        chance = kept
    installed = SKIN_TONES_SETTING in enabled_settings and (folder / SKIN_TONES_DLL).is_file()
    try:
        if not installed:
            if target.is_file():
                target.unlink()
                log_process_event(process_log, phase="apply", kind="skin_tone_random_inheritance", status="removed",
                                  output_file_path=f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.RANDOM_FILE}")
            return
        if chance is None:
            return
        data = vf2_skin_tones.random_text(chance).encode("ascii")
        if target.is_file() and target.read_bytes() == data:
            return
        atomic_write(target, data)
    except OSError as exc:
        raise PatchError(f"Could not write Skin Tones' Random Inheritance ({target}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="skin_tone_random_inheritance", status="success",
                      output_file_path=f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.RANDOM_FILE}", chance=chance)


# Skin Tones' Twins and triplets sliders (the same Settings window; the owner, 2026-12-08): the weights of Same tone,
# Each inherits from the parents and Each random, 0..100 in steps of 5. Written beside the DLL as
# vf2_skin_tones.TWINS_FILE ("<same> <inherit> <random>"; missing: 100 0 0); --skin-tone-twins SAME INHERIT RANDOM sets
# it; when it is not given the file is left as it is.
def skin_tone_twins_for(args: argparse.Namespace) -> tuple[int, int, int] | None:
    """The Twins and triplets weights this run writes, or None to leave the file as it is."""
    value = getattr(args, "skin_tone_twins", None)
    if value is None:
        return None
    import vf2_skin_tones
    if not vf2_skin_tones.twins_weights_ok(list(value) if isinstance(value, (list, tuple)) else value):
        raise PatchError(f"Skin Tones: the Twins and triplets sliders must be three numbers from 0 to 100 in steps of "
                         f"{vf2_skin_tones.TWINS_STEP}, not {value!r}. Nothing was written.")
    return tuple(value)


def skin_tone_twins_path() -> str:
    """The Twins and triplets file, relative to the game folder (backed up with every apply)."""
    import vf2_skin_tones
    return f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.TWINS_FILE}"


def read_skin_tone_twins(output_dir: Path | None) -> tuple[int, int, int] | None:
    """The Twins and triplets weights the folder has now, or None when it has none or it cannot be read."""
    if output_dir is None:
        return None
    import vf2_skin_tones
    try:
        text = (output_dir / SKIN_TONES_FOLDER / vf2_skin_tones.TWINS_FILE).read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError):
        return None
    return vf2_skin_tones.twins_from(text)


def write_skin_tone_twins(args: argparse.Namespace, output_dir: Path, enabled_settings: set[str],
                          process_log: list[dict[str, Any]], kept: tuple[int, int, int] | None = None) -> None:
    """With Skin Tones installed, the Twins and triplets weights beside its DLL; without it, that file taken out.
    `kept`: the folder's own weights from before the run (read_skin_tone_twins), used when the run names none."""
    import vf2_skin_tones
    folder = output_dir / SKIN_TONES_FOLDER
    target = folder / vf2_skin_tones.TWINS_FILE
    weights = skin_tone_twins_for(args)
    if weights is None:
        weights = kept
    installed = SKIN_TONES_SETTING in enabled_settings and (folder / SKIN_TONES_DLL).is_file()
    try:
        if not installed:
            if target.is_file():
                target.unlink()
                log_process_event(process_log, phase="apply", kind="skin_tone_twins", status="removed",
                                  output_file_path=f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.TWINS_FILE}")
            return
        if weights is None:
            return
        data = vf2_skin_tones.twins_text(weights).encode("ascii")
        if target.is_file() and target.read_bytes() == data:
            return
        atomic_write(target, data)
    except OSError as exc:
        raise PatchError(f"Could not write Skin Tones' Twins and triplets sliders ({target}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="skin_tone_twins", status="success",
                      output_file_path=f"{SKIN_TONES_FOLDER}/{vf2_skin_tones.TWINS_FILE}", weights=list(weights))


# Sharp Full Screen Picture (AI 4K Filter)'s settings, written beside its DLL as "Sharp Picture.ini" -- the Fish and
# Plant Tycoon Fix Patcher's file and contract, written by its picture kit (picture_kit/styles.py; the owner,
# 2026-12-09: "all chats need to coordinate so they have the same upscaling implementation, code etc!!!"):
#   [Sharp Picture]
#   Style=ai-4k | pixel-sharp | upscaled-art   the patcher's Upscaling tab (the owner, 2026-12-08: "I'd like options:
#                                             Pixel-sharp / the 4k filter (rename to AI 4k filter) / the graphics
#                                             replacement"); ai-4k when missing or unknown
#   Stretch=0 | 1                             black bars (0, the default) or stretched to fill (1) (the owner,
#                                             2026-11-27: "bars AND stretch, both as a choice")
#   Strength=0..100, steps of 5               the AI 4K Filter's Strength (kit v5): 0 Pixel-Sharp, 100 the filter
#                                             alone; 50 when missing or bad (the owner, 2026-12-09: "ok when you do
#                                             the final release and any updates in place = 50% strength 4k filter.")
#   HDScale=2 | 4                             HD Graphics (below); not written when Disabled
# read by the DLL when the game starts. upscaled-art is drawn by its own companion, which Virtual Families 2 does not
# have yet: vf2sharp_b200.dll draws the AI 4K Filter for it. --sharp-picture-fit, --sharp-picture-style and
# --sharp-picture-strength set them;
# when one is not given the folder's own is kept. The earlier vf2sharp.ini ([SharpPicture] Fit=) is read for the
# kept fit once and taken out.
SHARP_PICTURE_SETTING = "sharp_picture"
SHARP_PICTURE_DLL = "vf2sharp_b200.dll"
SHARP_PICTURE_INI = picture_styles.INI_NAME                # "Sharp Picture.ini" (the picture kit's styles.py)
OLD_SHARP_PICTURE_INI = "vf2sharp.ini"
SHARP_PICTURE_FITS = ("bars", "stretch")
# The styles offered: the AI 4K Filter (the default) and Pixel-Sharp. The kit's third, upscaled-art, is held (the owner,
# 2026-12-09: "hold on the upscale work until I say so"): a folder or settings file that has it gets the AI 4K Filter.
SHARP_PICTURE_STYLES = (picture_styles.AI_4K, picture_styles.PIXEL_SHARP)


def offered_sharp_picture_style(style) -> str:
    """`style` when it is offered (SHARP_PICTURE_STYLES), else the AI 4K Filter."""
    return style if style in SHARP_PICTURE_STYLES else picture_styles.AI_4K


def sharp_picture_fit_for(args: argparse.Namespace) -> str | None:
    """The fit this run writes ("bars" or "stretch"), or None to leave the folder's own."""
    value = getattr(args, "sharp_picture_fit", None)
    if value is None:
        return None
    if value not in SHARP_PICTURE_FITS:
        raise PatchError(f"Sharp Full Screen Picture (AI 4K Filter): the fit must be \"bars\" or \"stretch\", not "
                         f"{value!r}. Nothing was written.")
    return value


# Stretch to Screen needs Sharp Full Screen Picture's DLL, and that needs Fix Vanilla Game Bugs. When a patch it needs
# is off, a patch uses Picture size Off and says so in the log: it never fails and never ticks the other patch (the
# owner, 2026-12-12). The Upscaling tab grays Stretch to Screen out with a note; the command line gets this line.
PICTURE_SIZE_OFF_NOTE = ("Picture size: Off for this patch. Stretch to Screen needs {needs}, which is not ticked "
                         "(the Patches tab).")


def picture_size_off_note(args: argparse.Namespace, manifest: dict[str, Any], settings: dict[str, "PatchSetting"],
                          selected: set[str]) -> str | None:
    """The log's line when --sharp-picture-fit asks for stretch while Sharp Full Screen Picture is selected but
    inactive (a patch it needs is off): nothing of it is installed, so the picture keeps its own shape (Off)."""
    if getattr(args, "sharp_picture_fit", None) != "stretch" or SHARP_PICTURE_SETTING not in selected:
        return None
    if SHARP_PICTURE_SETTING not in effective_settings_report(manifest, settings, selected)["inactive"]:
        return None
    needs = setting_dependencies(manifest, settings).get(SHARP_PICTURE_SETTING, frozenset())
    missing = [settings[other].label for other in sorted(needs) if other in settings and other not in selected]
    return PICTURE_SIZE_OFF_NOTE.format(needs=", ".join(missing) or "a patch that is off")


def sharp_picture_style_for(args: argparse.Namespace) -> str | None:
    """The Upscaling tab's style this run writes (SHARP_PICTURE_STYLES), or None to leave the folder's own."""
    value = getattr(args, "sharp_picture_style", None)
    if value is None:
        return None
    if value not in SHARP_PICTURE_STYLES:
        raise PatchError(f"Sharp Full Screen Picture (AI 4K Filter): the style must be one of "
                         f"{', '.join(SHARP_PICTURE_STYLES)}, not {value!r}. Nothing was written.")
    return value


def sharp_picture_strength_for(args: argparse.Namespace) -> int | None:
    """The AI 4K Filter's Strength this run writes (0..100 in steps of 5), or None to leave the folder's own."""
    value = getattr(args, "sharp_picture_strength", None)
    if value is None:
        return None
    if (isinstance(value, bool) or not isinstance(value, int) or not picture_styles.STRENGTH_MIN <= value <=
            picture_styles.STRENGTH_MAX or value % picture_styles.STRENGTH_STEP):
        raise PatchError(f"Sharp Full Screen Picture (AI 4K Filter): the Strength must be a whole number from "
                         f"{picture_styles.STRENGTH_MIN} to {picture_styles.STRENGTH_MAX} in steps of "
                         f"{picture_styles.STRENGTH_STEP}, not {value!r}. Nothing was written.")
    return value


KIT_TAB_NOTE = b"(the Picture tab)"            # the picture kit's own words in its comment line (styles.ini_text)
UPSCALING_TAB_NOTE = b"(the Upscaling tab)"     # this patcher's name for the tab


def sharp_picture_ini_text(fit: str, style: str | None = None,
                           strength: int = picture_styles.STRENGTH_DEFAULT, hd: int = 0) -> bytes:
    """"Sharp Picture.ini"'s bytes: the picture kit's styles.ini_text (an unknown style is the AI 4K Filter; a bad
    Strength is 50), and HDScale= when HD Graphics is on (2 or 4; nothing when Disabled), as the Virtual Villagers Fun
    Patcher and the Virtual Families 1 Fun Patcher write it. The kit's comment line names the tab by its old name; the
    patcher's tab is called Upscaling (the owner, 2026-12-11: "instead of calling the upscaling tab "Picture", call it
    "Upscaling"."), so its comment says so."""
    text = picture_styles.ini_text(style, fit == "stretch", strength).replace(KIT_TAB_NOTE, UPSCALING_TAB_NOTE, 1)
    hd = sharp_picture_hd_or_default(hd)
    return text + f"HDScale={hd}\r\n".encode("ascii") if hd else text


# HD Graphics (the owner, 2026-12-11: the Virtual Villagers Fun Patcher's HD renderer, "the same implementation" in
# Virtual Families; Disabled / 2x / 4x, Disabled by default, Owner's Defaults 4x): vf2sharp_b200.dll's HD renderer
# (runtime/native/b200sharp/hd) draws the game on the graphics card with the art made 2x or 4x (the HD art pipeline).
# Written as "HDScale=2" or "=4" into "Sharp Picture.ini" (nothing when Disabled), and the art for that scale is
# installed beside the DLL ("HD Art\<k>x", src/package_hd_art.py's install: only the pictures whose file in the
# patched folder is the one the art was made from). With HD on, HD draws each frame; the filter draws only when HD is
# off or cannot start. It needs Sharp Full Screen Picture's DLL, so Fix Vanilla Game Bugs. --sharp-picture-hd sets it;
# when it is not given the folder's own is kept.
SHARP_PICTURE_HD_SCALES = (0, 2, 4)
SHARP_PICTURE_HD_DEFAULT, SHARP_PICTURE_HD_OWNERS_DEFAULT = 0, 4
HD_ART_REL = f"{SKIN_TONES_FOLDER}/HD Art"
# The art: in the download, beside this script ("hd_art\<k>x"); in the repository, assets/hd_art/vf2/<k>x.
HD_ART_FOLDERS = (Path(__file__).resolve().parent / "hd_art",
                  Path(__file__).resolve().parents[1] / "assets" / "hd_art" / "vf2")
# The listing's key for a picture this patcher adds or replaces: "vf2fp/" and the file's place in the patched folder
# (the HD art pipeline's name for the patcher's own art). Its art is installed when the patched folder's file there is
# the one the art was made from, as for the game's own pictures.
HD_ART_PATCHER_KEY = "vf2fp/"


def sharp_picture_hd_or_default(value) -> int:
    """An HD scale as a setting holds it: 0, 2 or 4; anything else is 0 (Disabled)."""
    if isinstance(value, (str, bytes)) and value.strip().isdigit():
        value = int(value.strip())
    return value if isinstance(value, int) and not isinstance(value, bool) and value in SHARP_PICTURE_HD_SCALES else 0


def sharp_picture_hd_for(args: argparse.Namespace) -> int | None:
    """The HD Graphics scale this run writes (0, 2 or 4), or None to leave the folder's own."""
    hd = getattr(args, "sharp_picture_hd", None)
    if hd is None:
        return None
    if isinstance(hd, bool) or hd not in SHARP_PICTURE_HD_SCALES:
        raise PatchError(f"HD Graphics: the scale must be 0 (Disabled), 2 or 4, not {hd!r}. Nothing was written.")
    return hd


def hd_art_source(scale: int) -> Path | None:
    """The patcher's art for `scale` (its listing.json's folder), or None when the patcher has none."""
    for folder in HD_ART_FOLDERS:
        if (folder / f"{scale}x" / "listing.json").is_file():
            return folder / f"{scale}x"
    return None


# HD art packs (src/hd_art_pack.py; the owner, 2026-12-28: "please include the hd art in the patcher itself"): the
# download holds each scale as one file, "hd_art\<k>x.hdart", every pixel the same, unpacked straight into the patched
# folder. Nothing else to download or install: no Pillow, which package_hd_art.install needs for the biggest sheets.
def hd_art_pack_file(scale: int) -> Path | None:
    """The download's art pack for `scale`, or None (the repository has the art's own folders instead)."""
    path = HD_ART_FOLDERS[0] / f"{scale}x.hdart"
    return path if path.is_file() else None


def hd_art_problem(scale: int) -> str:
    """Why this PC cannot unpack the download's art for `scale`, or "" (also when there is no pack)."""
    return _hd_art_module("hd_art_pack").problem() if scale and hd_art_pack_file(scale) else ""


# HD art over the size gate (work/hd_art_zips.py; the owner's release rule): when the art would take the release zip
# to the gate, a scale ships in zips of its own beside it ("<release>-HD-Art-vf2-<k>x[-part-<n>-of-<m>].zip"), each
# extracted into this folder, and the release's manifest.json lists them (hd_art_downloads: each zip's name, scale,
# size and SHA-256, and each of its files' size and SHA-256). There is no installer: the ready check finds every file
# listed, its size and SHA-256 (each file hashed once, then trusted while its size and time stay the same), and until
# they are all in, HD stays off and the patcher names every zip of that scale.
HD_ART_DOWNLOADS_KEY = "hd_art_downloads"
HD_ART_READY_CACHE = "hd_art/ready_cache.json"
# The words, as the Upscaling tab shows them (offline_vf2_patcher_gui.PICTURE_HD_NOT_DOWNLOADED, the same English) and
# the Run Log writes them.
HD_ART_NOT_DOWNLOADED = "{scale}x HD Graphics (art not downloaded: {parts})"
_HD_ART_HASHES: dict[str, tuple[int, int, str]] = {}    # path -> (size, mtime_ns, SHA-256), this run's


def _patcher_files_folder() -> Path:
    return Path(__file__).resolve().parent


def hd_art_downloads(folder: Path | None = None) -> list[dict]:
    """The release's HD art zips (manifest.json's hd_art_downloads beside this script), [] when there are none (every
    scale ships inside the release zip, and in the repository)."""
    try:
        data = json.loads(((folder or _patcher_files_folder()) / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get(HD_ART_DOWNLOADS_KEY) if isinstance(data, dict) else None
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get("files"), dict)
            and isinstance(row.get("name"), str)] if isinstance(rows, list) else []


def _hd_art_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def hd_art_missing(scale: int, folder: Path | None = None, hash_files: bool = True) -> list[str]:
    """[] when the art for `scale` is all in: every file the release's HD art zips for that scale hold is in this
    folder, its size and SHA-256 the ones manifest.json lists (or the scale ships inside the release zip). Otherwise
    the names of every zip of that scale. hash_files False (the Upscaling tab): sizes, and the hashes already known,
    only; nothing is read."""
    folder = folder or _patcher_files_folder()
    rows = [row for row in hd_art_downloads(folder) if row.get("scale") == scale]
    if not rows:
        return []
    names = [row["name"] for row in rows]
    wanted: dict[str, dict] = {}
    for row in rows:
        wanted.update(row["files"])
    found = {}
    for rel, want in wanted.items():
        parts = rel.split("/")
        if not isinstance(want, dict) or any(p in ("", ".", "..") for p in parts) or ":" in rel:
            return names
        try:
            st = (folder / rel).stat()
        except OSError:
            return names
        if st.st_size != want.get("size"):
            return names
        found[rel] = (st.st_size, st.st_mtime_ns)
    cache_path = folder / HD_ART_READY_CACHE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
        cache = cache if isinstance(cache, dict) else {}
    except (OSError, ValueError):
        cache = {}
    changed = False
    for rel, (size, mtime) in found.items():
        key = str(folder / rel)
        known = _HD_ART_HASHES.get(key)
        sha = known[2] if known and known[:2] == (size, mtime) else None
        if sha is None:
            row = cache.get(rel)
            if isinstance(row, list) and len(row) == 3 and row[:2] == [size, mtime]:
                sha = row[2]
        if sha is None:
            if not hash_files:
                continue
            try:
                sha = _hd_art_sha256(folder / rel)
            except OSError:
                return names
            cache[rel] = [size, mtime, sha]
            changed = True
        _HD_ART_HASHES[key] = (size, mtime, sha)
        if sha != wanted[rel].get("sha256"):
            return names
    if changed:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, indent=1) + "\n", encoding="utf-8")
        except OSError:
            pass                                      # hashed again next time
    return []


def hd_art_not_downloaded(scale: int, names: list[str]) -> str:
    """The Run Log's line for art not all in: HD_ART_NOT_DOWNLOADED and that HD stays off until the scale's zip is
    extracted, or every part of it (as the README says it)."""
    until = "every part is" if len(names) > 1 else "it is"
    return ("HD Graphics: " + HD_ART_NOT_DOWNLOADED.format(scale=scale, parts=", ".join(names))
            + f". HD Graphics stays off until {until} extracted into the patcher folder.")


def _hd_art_module(name: str):
    """src/package_hd_art.py (the Virtual Villagers Fun Patcher's, byte for byte) or src/hd_art_pack.py (the Virtual
    Families 1 Fun Patcher's too), beside this script."""
    folder = Path(__file__).resolve().parent
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    return importlib.import_module(name)


def _hd_art_patcher_sources(listing: dict, output_dir: Path) -> dict[str, Path]:
    """{listing key: the patched folder's file} for the listing's pictures of this patcher's own ("vf2fp/<path>")."""
    found = {}
    for entry in listing.get("pictures", []):
        key = entry.get("source", "")
        if key.startswith(HD_ART_PATCHER_KEY):
            try:
                found[key] = resolve_under_game_dir(output_dir, key[len(HD_ART_PATCHER_KEY):])
            except PatchError:
                continue                                   # outside the game folder: never installed
    return found


def install_hd_art(output_dir: Path, hd: int) -> dict:
    """The HD art for `hd` (2 or 4) into the patched folder's "HD Art/<k>x" (package_hd_art.install, the files already
    there removed first); every other scale's folder is removed (all of them when `hd` is 0 or this patcher has no
    art for it). Returns what was done: {"scale", "pictures", "left_out", "damaged", "no_art"} (scale 0 when nothing
    is installed; no_art: HD is on but this patcher has no art for it, so the game's own art is drawn)."""
    folder = resolve_under_game_dir(output_dir, HD_ART_REL)
    pack = hd_art_pack_file(hd) if hd else None
    source = pack or (hd_art_source(hd) if hd else None)
    for k in (2, 4):
        if (source is None or k != hd) and (folder / f"{k}x").is_dir():
            shutil.rmtree(long_path(folder / f"{k}x"))
    if source is None:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
        return {"scale": 0, "pictures": 0, "left_out": [], "damaged": [], "no_art": bool(hd)}
    if pack:
        module = _hd_art_module("hd_art_pack")
        listing = module.listing_of(pack)
    else:
        module = _hd_art_module("package_hd_art")
        listing = json.loads((source / "listing.json").read_text(encoding="utf-8"))
    result = module.install(source, output_dir, folder / f"{hd}x",
                            extra_sources=_hd_art_patcher_sources(listing, output_dir))
    return {"scale": result["scale"], "pictures": result["pictures"], "left_out": list(result["left_out"]),
            "damaged": list(result["damaged"]), "no_art": False}


def sharp_picture_fit_path() -> str:
    """"Sharp Picture.ini", relative to the game folder (backed up with every apply that may change it)."""
    return f"{SKIN_TONES_FOLDER}/{SHARP_PICTURE_INI}"


def _sharp_picture_values(output_dir: Path | None) -> dict[str, str]:
    """{key (lower case): value} of the folder's "Sharp Picture.ini", or of the earlier vf2sharp.ini when there is no
    new one; {} when neither can be read."""
    if output_dir is None:
        return {}
    for name in (SHARP_PICTURE_INI, OLD_SHARP_PICTURE_INI):
        try:
            text = (output_dir / SKIN_TONES_FOLDER / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        values = {}
        for line in text.splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith(";"):
                values[key.strip().casefold()] = value.strip().casefold()
        return values
    return {}


def read_sharp_picture_fit(output_dir: Path | None) -> str | None:
    """The fit the folder has now ("bars" or "stretch"), or None when it has none or it cannot be read. Read before the
    output folder is refreshed, which removes it, so an apply without --sharp-picture-fit keeps it."""
    values = _sharp_picture_values(output_dir)
    if "stretch" in values:
        return "stretch" if values["stretch"] == "1" else "bars"
    if "fit" in values:                                   # vf2sharp.ini
        return "stretch" if values["fit"] == "stretch" else "bars"
    return None


def read_sharp_picture_style(output_dir: Path | None) -> str | None:
    """The Upscaling tab's style the folder has now, or None (none, or it cannot be read)."""
    value = _sharp_picture_values(output_dir).get("style")
    if value in picture_styles.KEYS:
        return offered_sharp_picture_style(value)          # upscaled-art (held): the AI 4K Filter
    return None


def read_sharp_picture_hd(output_dir: Path | None) -> int | None:
    """The HD Graphics scale the folder has now (0 when its "Sharp Picture.ini" has none), or None when there is no
    file or it cannot be read."""
    values = _sharp_picture_values(output_dir)
    if not values:
        return None
    return sharp_picture_hd_or_default(values.get("hdscale"))


def read_sharp_picture_strength(output_dir: Path | None) -> int | None:
    """The AI 4K Filter's Strength the folder has now, or None (none, or it cannot be read; a bad one is 50)."""
    values = _sharp_picture_values(output_dir)
    if "strength" not in values:
        return None
    return picture_styles.strength_or_default(values["strength"])


def _sharp_picture_backup_paths(output_dir: Path, enabled_settings: set[str]) -> tuple[str, ...]:
    """"Sharp Picture.ini" (and an earlier vf2sharp.ini that is there), for the run's backup, when the run may change
    it: the setting is ticked (it may be written) or the file is there (it may be rewritten or removed)."""
    found = []
    for rel in (sharp_picture_fit_path(), f"{SKIN_TONES_FOLDER}/{OLD_SHARP_PICTURE_INI}"):
        if resolve_under_game_dir(output_dir, rel).is_file() or (
                rel == sharp_picture_fit_path() and SHARP_PICTURE_SETTING in enabled_settings):
            found.append(rel)
    return tuple(found)


def write_sharp_picture_fit(args: argparse.Namespace, output_dir: Path, enabled_settings: set[str],
                            process_log: list[dict[str, Any]], kept: str | None = None,
                            kept_style: str | None = None, kept_strength: int | None = None,
                            kept_hd: int | None = None, emit: Callable[[str], None] | None = None) -> None:
    """With Sharp Full Screen Picture installed, "Sharp Picture.ini" beside its DLL; without it, that file taken out
    (and an earlier vf2sharp.ini, always). `kept` / `kept_style` / `kept_strength` / `kept_hd`: the folder's own
    choices from before the run (read_sharp_picture_fit, read_sharp_picture_style, read_sharp_picture_strength,
    read_sharp_picture_hd), used when the run names none (black bars, the AI 4K Filter, Strength 50 and HD Graphics
    Disabled when there are none either); HD off while that scale's art is not all downloaded (hd_art_missing: said in
    the log). Then HD Graphics' art for the scale written (none when Disabled or not installed), checked against the
    files the patched folder now has."""
    folder = output_dir / SKIN_TONES_FOLDER
    target = folder / SHARP_PICTURE_INI
    old = folder / OLD_SHARP_PICTURE_INI
    fit = sharp_picture_fit_for(args) or kept or "bars"
    style = sharp_picture_style_for(args) or kept_style or SHARP_PICTURE_STYLES[0]
    strength = sharp_picture_strength_for(args)
    if strength is None:
        strength = picture_styles.STRENGTH_DEFAULT if kept_strength is None else kept_strength
    hd = sharp_picture_hd_for(args)
    if hd is None:
        hd = SHARP_PICTURE_HD_DEFAULT if kept_hd is None else kept_hd
    installed = SHARP_PICTURE_SETTING in enabled_settings and (folder / SHARP_PICTURE_DLL).is_file()
    missing = hd_art_missing(hd) if hd and installed else []
    if missing:
        log_process_event(process_log, phase="apply", kind="hd_art_not_downloaded", status="skipped",
                          output_file_path=HD_ART_REL, scale=hd, zips=missing)
        if emit is not None:
            emit(hd_art_not_downloaded(hd, missing))
        hd = 0
    problem = hd_art_problem(hd) if installed else ""
    if problem:
        log_process_event(process_log, phase="apply", kind="hd_art_not_unpacked", status="skipped",
                          output_file_path=HD_ART_REL, scale=hd, reason=problem)
        if emit is not None:
            emit(f"HD Graphics stays off: {problem}.")
        hd = 0
    _write_sharp_picture_ini(target, old, installed, fit, style, strength, hd, process_log)
    had_art = resolve_under_game_dir(output_dir, HD_ART_REL).exists()
    if emit is not None and hd and installed and hd_art_pack_file(hd):
        emit(f"HD Graphics: unpacking the {hd}x art. This can take a few minutes...")
    try:
        hd_art = install_hd_art(output_dir, hd if installed else 0)
    except (OSError, ValueError, KeyError) as exc:
        raise PatchError(f"Could not install HD Graphics' art ({output_dir / HD_ART_REL}): {exc}") from exc
    if had_art or hd_art["scale"] or hd_art["no_art"]:   # logged when there is art, was art, or HD is on without art
        log_process_event(process_log, phase="apply", kind="hd_art", status="success", output_file_path=HD_ART_REL,
                          **hd_art)
    if emit is not None:
        if hd_art["scale"]:
            emit(f"HD Graphics: {hd_art['pictures']} HD picture(s) installed for {hd_art['scale']}x "
                 f"({len(hd_art['left_out'])} left as the game's own).")
        elif hd_art["no_art"]:
            emit("HD Graphics: this patcher has no HD art for that scale; the game's own art is drawn on the graphics "
                 "card.")
        for problem in hd_art["damaged"]:
            emit(f"HD Graphics: {problem}")


def _write_sharp_picture_ini(target: Path, old: Path, installed: bool, fit: str, style: str, strength: int, hd: int,
                             process_log: list[dict[str, Any]]) -> None:
    """"Sharp Picture.ini" written (or taken out when the DLL is not installed); the earlier vf2sharp.ini taken out."""
    try:
        if old.is_file():
            old.unlink()
            log_process_event(process_log, phase="apply", kind="sharp_picture_fit", status="removed",
                              output_file_path=f"{SKIN_TONES_FOLDER}/{OLD_SHARP_PICTURE_INI}")
        if not installed:
            if target.is_file():
                target.unlink()
                log_process_event(process_log, phase="apply", kind="sharp_picture_fit", status="removed",
                                  output_file_path=sharp_picture_fit_path())
            return
        data = sharp_picture_ini_text(fit, style, strength, hd)
        if target.is_file() and target.read_bytes() == data:
            return
        atomic_write(target, data)
    except OSError as exc:
        raise PatchError(f"Could not write Sharp Full Screen Picture's settings ({target}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="sharp_picture_fit", status="success",
                      output_file_path=sharp_picture_fit_path(), fit=fit, style=style, strength=strength, hd=hd)


# Check logs automatically (the Tools tab, beside Check Saves & Logs / Repair Saves & Logs; the Virtual Villagers Fun
# Patcher's setting of that name, and the Virtual Families 1 patcher's): written into the game when it is patched, as
# vf2checklogs.ini beside the Family History log's DLL, [CheckLogs] Automatic=1 or 0, with the Python that runs this
# patcher and the patcher's own folder. vf2history_b200.dll (StartCloseCheck) reads it when the game starts and, with
# Automatic=1, starts <Patcher>\vf2_close_check.py, which waits for the game to close, then checks the families played.
# On by default. --check-logs-automatically on/off sets it; when it is not given the folder's own choice is kept (on
# when it has none). Without the Family History log installed the file is taken out (nothing would read it).
CHECK_LOGS_INI = "vf2checklogs.ini"
CHECK_LOGS_DLL = "vf2history_b200.dll"
CHECK_LOGS_HISTORY_SETTING = "family_history"
CHECK_LOGS_CHOICES = ("on", "off")
CHECK_LOGS_SCRIPT = "vf2_close_check.py"


def check_logs_path() -> str:
    """vf2checklogs.ini, relative to the game folder (backed up with every apply that may change it)."""
    return f"{SKIN_TONES_FOLDER}/{CHECK_LOGS_INI}"


def read_check_logs(output_dir: Path | None) -> str | None:
    """"on" / "off" as the folder's vf2checklogs.ini says, or None when it has none or it cannot be read. Read before
    the output folder is refreshed, which removes it, so an apply without --check-logs-automatically keeps it."""
    if output_dir is None:
        return None
    try:
        text = check_logs_ini_text((output_dir / SKIN_TONES_FOLDER / CHECK_LOGS_INI).read_bytes())
    except OSError:
        return None
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key.strip().casefold() == "automatic":
            return "off" if value.strip() == "0" else "on"
    return None


def close_check_python() -> str:
    """The Python that runs the close-time check: this patcher's own, as pythonw.exe (no console window) when there."""
    exe = Path(sys.executable)
    windowless = exe.with_name("pythonw.exe")
    return str(windowless if windowless.is_file() else exe)


def check_logs_text(choice: str, python: str | None = None, patcher: str | None = None) -> str:
    """vf2checklogs.ini's text. With it on, the Python and the patcher's folder are named, whatever letters their paths
    hold (check_logs_bytes)."""
    lines = ["[CheckLogs]",
             "; Written by the Virtual Families 2 patcher: Check logs automatically (Automatic=1 on, 0 off), and the "
             "Python and patcher folder that check the families played when the game closes.",
             f"Automatic={'1' if choice == 'on' else '0'}"]
    if choice == "on":
        lines.append(f"Python={python or close_check_python()}")
        lines.append(f"Patcher={patcher or Path(__file__).resolve().parent}")
    return "\r\n".join(lines) + "\r\n"


def check_logs_bytes(text: str) -> bytes:
    """vf2checklogs.ini's bytes: plain ASCII, as always, or, when a path holds any other letter, Windows' Unicode ini
    form (UTF-16 LE with a BOM). Its one reader, vf2history_b200.dll's StartCloseCheck, reads it with
    GetPrivateProfileIntW / GetPrivateProfileStringW, which take that form whole on any Windows (an ANSI file would be
    read in the machine's own code page)."""
    if text.isascii():
        return text.encode("ascii")
    return b"\xff\xfe" + text.encode("utf-16-le")


def check_logs_ini_text(data: bytes) -> str:
    """vf2checklogs.ini's text, in either form (an older file, written before Unicode paths, is ANSI)."""
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", "replace")
    return data.decode("latin-1")


def check_logs_choice(args: argparse.Namespace, kept: str | None) -> str:
    value = getattr(args, "check_logs_automatically", None)
    if value is None:
        return kept or "on"
    if value not in CHECK_LOGS_CHOICES:
        raise PatchError(f"Check logs automatically must be \"on\" or \"off\", not {value!r}. Nothing was written.")
    return value


def _check_logs_backup_paths(output_dir: Path, enabled_settings: set[str]) -> tuple[str, ...]:
    """vf2checklogs.ini, for the run's backup, when the run may change it: the Family History log is ticked (it may be
    written) or the file is there (it may be rewritten or removed)."""
    rel = check_logs_path()
    if CHECK_LOGS_HISTORY_SETTING in enabled_settings or resolve_under_game_dir(output_dir, rel).is_file():
        return (rel,)
    return ()


def write_check_logs(args: argparse.Namespace, output_dir: Path, enabled_settings: set[str],
                     process_log: list[dict[str, Any]], kept: str | None = None) -> None:
    """With the Family History log installed, vf2checklogs.ini beside its DLL; without it, that file taken out."""
    folder = output_dir / SKIN_TONES_FOLDER
    target = folder / CHECK_LOGS_INI
    choice = check_logs_choice(args, kept)
    installed = CHECK_LOGS_HISTORY_SETTING in enabled_settings and (folder / CHECK_LOGS_DLL).is_file()
    try:
        if not installed:
            if target.is_file():
                target.unlink()
                log_process_event(process_log, phase="apply", kind="check_logs_automatically", status="removed",
                                  output_file_path=check_logs_path())
            return
        data = check_logs_bytes(check_logs_text(choice))
        if target.is_file() and target.read_bytes() == data:
            return
        atomic_write(target, data)
    except OSError as exc:
        raise PatchError(f"Could not write Check logs automatically ({target}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="check_logs_automatically", status="success",
                      output_file_path=check_logs_path(), automatic=choice)


# Custom Save Folder (the Tools tab's Save Folder...; the owner, 2026-12-11; the same approach as every patcher's):
# each patched copy's own choice of the folder that stands in for Documents, "Virtual Families 2 Patcher Files\VF2 Save
# Folder.txt" (vf2_save_folder; read by "VF2 Save Folder.dll", the Virtual Villagers patcher's companion, when the game
# starts). Only the Save Folder window writes it. An apply keeps a copy's existing choice byte for byte (read before
# the output folder is refreshed, which removes it) and never writes one of its own: no file means Documents.
def save_folder_choice_path() -> str:
    """The choice file, relative to the game folder (backed up with every apply)."""
    return f"{save_folder_resolver.PATCHER_FILES_FOLDER}/{save_folder_resolver.CHOICE_FILE}"


def read_save_folder_choice(output_dir: Path | None) -> bytes | None:
    """The copy's choice file's bytes, or None when it has none, read before the output folder is refreshed."""
    if output_dir is None:
        return None
    target = resolve_under_game_dir(output_dir, save_folder_choice_path())
    try:
        return target.read_bytes() if target.is_file() else None
    except OSError as exc:
        raise PatchError(f"Could not read the save folder choice ({target}): {exc}") from exc


def keep_save_folder_choice(output_dir: Path, kept: bytes | None, process_log: list[dict[str, Any]]) -> None:
    """Put the copy's choice file back exactly as it was. A copy with none gets none (Documents)."""
    if kept is None:
        log_process_event(process_log, phase="apply", kind="save_folder_choice", status="none",
                          output_file_path=save_folder_choice_path())
        return
    target = resolve_under_game_dir(output_dir, save_folder_choice_path())
    try:
        if not (target.is_file() and target.read_bytes() == kept):
            target.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(target, kept)
    except OSError as exc:
        raise PatchError(f"Could not keep the save folder choice ({target}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="save_folder_choice", status="kept",
                      output_file_path=save_folder_choice_path())


# The save folder's two logs beside the choice are kept the same way (the owner's rule: everything is logged): the
# Save Folder window's switch log (vf2_save_folder.SWITCH_LOG) and the companion's own log (LOG_FILE). Read before the
# output folder is refreshed, put back byte for byte; never written or removed by an apply, and not in its backup (a
# Restore Backup never rolls a log back).
SAVE_FOLDER_KEPT_LOGS = (save_folder_resolver.SWITCH_LOG, save_folder_resolver.LOG_FILE)


def save_folder_kept_paths() -> list[str]:
    """Everything of Custom Save Folder a re-patch keeps, relative to the game folder: the choice and both logs."""
    return [save_folder_choice_path(),
            *(f"{save_folder_resolver.PATCHER_FILES_FOLDER}/{name}" for name in SAVE_FOLDER_KEPT_LOGS)]


def read_save_folder_logs(output_dir: Path | None) -> dict[str, bytes]:
    """The copy's save folder logs' bytes (relative path -> bytes; only those there), read before the refresh."""
    kept: dict[str, bytes] = {}
    if output_dir is None:
        return kept
    for rel in save_folder_kept_paths()[1:]:
        target = resolve_under_game_dir(output_dir, rel)
        try:
            if target.is_file():
                kept[rel] = target.read_bytes()
        except OSError as exc:
            raise PatchError(f"Could not read the save folder log ({target}): {exc}") from exc
    return kept


def keep_save_folder_logs(output_dir: Path, kept: dict[str, bytes], process_log: list[dict[str, Any]]) -> None:
    """Put the copy's save folder logs back exactly as they were (a copy with none gets none)."""
    for rel, data in kept.items():
        target = resolve_under_game_dir(output_dir, rel)
        try:
            if not (target.is_file() and target.read_bytes() == data):
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(target, data)
        except OSError as exc:
            raise PatchError(f"Could not keep the save folder log ({target}): {exc}") from exc
        log_process_event(process_log, phase="apply", kind="save_folder_log", status="kept", output_file_path=rel)


# Custom Events and Content Filters (the Virtual Families 1 patcher's, src/vf2_custom_events.py). With Custom Events
# installed, the patcher compiles the player's Custom Events folder into "Custom Events.dat" beside the Custom Events
# DLL (the Content Filters drop what they keep out when that row is on; Content Notes adds the notes), and writes the
# ticked filters to "Content Filters.ini" while Content Filters is on. --content-filters F03,F21 (or none) sets them;
# when it is not given the folder's own choice is kept. --custom-events-dir names another folder of events.
# More Events (src/vf2_more_events.py; its events are built into the same DLL) is "More Events.ini" beside it, written
# while More Events and Custom Events are both on: [MoreEvents] On=1, Notes=1 with Content Notes,
# EveryEventCanHappen=1 with Every Random Event Can Happen, FamilyEventPacks=1 with Family Event Packs (the packs'
# events, only with that row: the owner, Q62 of 2026-12-14), and ReplacePercent=N, the replacement chance (the owner,
# 2026-12-05: a slider, 0 to 100% in steps of 5, 30 by default and 50 in Owner's Defaults). --more-events-replace-percent
# sets it; when it is not given the folder's own choice is kept (else 30). CustomNatural=1 puts the player's own events in
# the same draw (--custom-events-natural; the window's box is on by default).
CUSTOM_EVENTS_SETTING = "custom_events"
CONTENT_FILTERS_SETTING = "content_filters"
CONTENT_NOTES_SETTING = "content_notes"
MORE_EVENTS_SETTING = "more_events"
EVERY_EVENT_SETTING = "every_event_can_happen"
FAMILY_EVENT_PACKS_SETTING = "family_event_packs"
CUSTOM_EVENTS_DLL = "vf2customevents_b200.dll"
CUSTOM_EVENTS_FILE = "Custom Events.dat"
CONTENT_FILTERS_FILE = "Content Filters.ini"
MORE_EVENTS_FILE = "More Events.ini"


def custom_events_paths() -> tuple[str, ...]:
    """The files the patcher writes for Custom Events (and More Events), relative to the game folder (backed up with
    every apply)."""
    return (f"{SKIN_TONES_FOLDER}/{CUSTOM_EVENTS_FILE}", f"{SKIN_TONES_FOLDER}/{CONTENT_FILTERS_FILE}",
            f"{SKIN_TONES_FOLDER}/{MORE_EVENTS_FILE}")


def more_events_ini(notes: bool, every: bool = False, replace_percent: int | None = None,
                    packs: bool = False, custom_natural: bool = False) -> bytes:
    """"More Events.ini": More Events on, whether its content notes are shown (Content Notes), Every Random Event Can
    Happen (EveryEventCanHappen=1: the DLL skips the added events' age limits and needs, all but a TV), Family Event
    Packs (FamilyEventPacks=1: the packs' events can come; without it the DLL keeps every one out), the
    replacement chance (ReplacePercent, 0..100; the default 30 when None) and, only when they do, that the player's own
    events also come by themselves (CustomNatural=1)."""
    import vf2_more_events
    percent = vf2_more_events.replace_percent(
        vf2_more_events.REPLACE_PERCENT_DEFAULT if replace_percent is None else replace_percent)
    return ("[MoreEvents]\r\nOn=1\r\nNotes=" + ("1" if notes else "0") + "\r\nEveryEventCanHappen="
            + ("1" if every else "0") + "\r\nFamilyEventPacks=" + ("1" if packs else "0")
            + f"\r\n{vf2_more_events.REPLACE_KEY}={percent}\r\n"
            + (f"{vf2_more_events.CUSTOM_NATURAL_KEY}=1\r\n" if custom_natural else "")).encode("ascii")


def _more_events_value(output_dir: Path | None, wanted: str) -> str | None:
    """A key's value in the folder's "More Events.ini", or None. Read before the output folder is refreshed, which
    removes the file."""
    if output_dir is None:
        return None
    path = output_dir / SKIN_TONES_FOLDER / MORE_EVENTS_FILE
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith((";", "[")):
            key, value = line.split("=", 1)
            if key.strip().casefold() == wanted.casefold():
                return value.strip()
    return None


def read_more_events_replace_percent(output_dir: Path | None) -> int | None:
    """The replacement chance the folder has now, or None when it has no file or no readable number, so an apply without
    --more-events-replace-percent keeps it."""
    import vf2_more_events
    value = _more_events_value(output_dir, vf2_more_events.REPLACE_KEY)
    return int(value) if value is not None and value.isdigit() else None


def read_custom_events_natural(output_dir: Path | None) -> bool:
    """Whether the player's own events come by themselves in the folder now (no key: no), so an apply without
    --custom-events-natural keeps it."""
    import vf2_more_events
    return _more_events_value(output_dir, vf2_more_events.CUSTOM_NATURAL_KEY) == "1"


def more_events_replace_percent_for(args: argparse.Namespace, kept: int | None) -> int:
    """The replacement chance this run writes: the one given (the Settings window or --more-events-replace-percent),
    else the folder's own, else 30. A given number off the 0..100 steps of 5 is refused."""
    import vf2_more_events
    given = getattr(args, "more_events_replace_percent", None)
    if given is None:
        return vf2_more_events.replace_percent(vf2_more_events.REPLACE_PERCENT_DEFAULT if kept is None else kept)
    if isinstance(given, bool) or not isinstance(given, int) or not 0 <= given <= vf2_more_events.REPLACE_PERCENT_MAX \
            or given % vf2_more_events.REPLACE_PERCENT_STEP:
        raise PatchError("More Events: the replacement chance must be 0 to 100 in steps of 5. Nothing was written.")
    return given


def read_content_filters(output_dir: Path | None) -> set[str] | None:
    """The Content Filters the folder has now, or None when it has no file. Read before the output folder is refreshed,
    which removes it, so an apply without --content-filters keeps them."""
    if output_dir is None:
        return None
    import vf2_custom_events
    path = output_dir / SKIN_TONES_FOLDER / CONTENT_FILTERS_FILE
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    values = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith((";", "[")):
            key, value = line.split("=", 1)
            values[key.strip().upper()] = value.strip()
    return vf2_custom_events.read_filters_ini(values)


def content_filters_for(args: argparse.Namespace, kept: set[str] | None) -> set[str]:
    """The Content Filters this run ticks: the ones given (the Settings window or --content-filters), else the folder's."""
    import vf2_custom_events
    given = getattr(args, "content_filters", None)
    if given is None:
        return set(kept or ())
    if isinstance(given, str):
        given = [] if given.strip().lower() in ("", "none") else given.split(",")
    ids, bad = vf2_custom_events.parse_filter_ids(",".join(given))
    if bad:
        raise PatchError(f"Content Filters: unknown filter {', '.join(bad)} (F01 to F28). Nothing was written.")
    return set(ids)


def _custom_events_backup_paths(output_dir: Path, enabled_settings: set[str]) -> tuple[str, ...]:
    """The two files, for the run's backup, when the run may write or remove them."""
    return tuple(rel for rel in custom_events_paths()
                 if CUSTOM_EVENTS_SETTING in enabled_settings or resolve_under_game_dir(output_dir, rel).is_file())


def write_custom_events(args: argparse.Namespace, output_dir: Path, enabled_settings: set[str],
                        process_log: list[dict[str, Any]], kept_filters: set[str] | None = None,
                        kept_replace_percent: int | None = None, kept_natural: bool = False) -> list[str]:
    """With Custom Events installed: Custom Events.dat (compiled), while Content Filters is on Content Filters.ini, and
    while More Events is on More Events.ini; without it (or for an .ini, without its setting), the file taken out.
    Returns the compiler's report, one line per event."""
    import vf2_custom_events
    folder = output_dir / SKIN_TONES_FOLDER
    events_file = folder / CUSTOM_EVENTS_FILE
    filters_file = folder / CONTENT_FILTERS_FILE
    installed = CUSTOM_EVENTS_SETTING in enabled_settings and (folder / CUSTOM_EVENTS_DLL).is_file()
    filters_on = installed and CONTENT_FILTERS_SETTING in enabled_settings
    more_on = installed and MORE_EVENTS_SETTING in enabled_settings
    more_file = folder / MORE_EVENTS_FILE
    ticked = content_filters_for(args, kept_filters)
    replace_percent = more_events_replace_percent_for(args, kept_replace_percent)
    given = getattr(args, "custom_events_natural", None)
    natural = kept_natural if given is None else given == "on"
    report: list[str] = []
    try:
        for target, keep in ((events_file, installed), (filters_file, filters_on), (more_file, more_on)):
            if not keep and target.is_file():
                target.unlink()
                log_process_event(process_log, phase="apply", kind="custom_events", status="removed",
                                  output_file_path=f"{SKIN_TONES_FOLDER}/{target.name}")
        if not installed:
            return report
        source = getattr(args, "custom_events_dir", None)
        source = Path(source) if source else vf2_custom_events.default_folder()
        events = vf2_custom_events.load_folder(source)
        data, report = vf2_custom_events.compile_events(events, ticked if filters_on else set(),
                                                        CONTENT_NOTES_SETTING in enabled_settings)
        atomic_write(events_file, data)
        if filters_on:
            lines = ["[ContentFilters]"] + [f"{k}={v}" for k, v in vf2_custom_events.filters_ini_values(
                ticked, CONTENT_NOTES_SETTING in enabled_settings).items()]
            atomic_write(filters_file, ("\r\n".join(lines) + "\r\n").encode("ascii"))
        if more_on:
            atomic_write(more_file, more_events_ini(CONTENT_NOTES_SETTING in enabled_settings,
                                                    EVERY_EVENT_SETTING in enabled_settings, replace_percent,
                                                    FAMILY_EVENT_PACKS_SETTING in enabled_settings, natural))
    except OSError as exc:
        raise PatchError(f"Could not write the Custom Events files ({folder}): {exc}") from exc
    log_process_event(process_log, phase="apply", kind="custom_events", status="success",
                      output_file_path=f"{SKIN_TONES_FOLDER}/{CUSTOM_EVENTS_FILE}", events=report,
                      content_filters=sorted(ticked) if filters_on else [], more_events=more_on,
                      every_event_can_happen=more_on and EVERY_EVENT_SETTING in enabled_settings,
                      family_event_packs=more_on and FAMILY_EVENT_PACKS_SETTING in enabled_settings,
                      more_events_replace_percent=replace_percent if more_on else None,
                      custom_events_natural=more_on and natural)
    for line in report:
        emit_progress(args, f"Custom Events: {line}")
    return report


def manifest_settings(manifest: dict[str, Any]) -> dict[str, PatchSetting]:
    raw_settings = manifest.get("settings", [])
    settings: dict[str, PatchSetting] = {}
    rows: list[dict[str, Any]]
    if isinstance(raw_settings, dict):
        rows = []
        for setting_id, raw in raw_settings.items():
            if raw is None:
                raw = {}
            if not isinstance(raw, dict):
                raise PatchError(f"Setting {setting_id!r} must be an object.")
            rows.append({"id": setting_id, **raw})
    elif isinstance(raw_settings, list):
        rows = raw_settings
    else:
        raise PatchError("Manifest 'settings' must be an object or array when present.")

    for index, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise PatchError(f"Setting #{index} must be an object.")
        setting_id = normalize_setting_id(raw.get("id"), f"setting #{index} id")
        if setting_id in settings:
            raise PatchError(f"Duplicate setting id: {setting_id}")
        readiness_status, readiness_reason, selection_policy = manifest_setting_readiness(manifest, raw)
        settings[setting_id] = PatchSetting(
            id=setting_id,
            label=str(raw.get("label", setting_id)).strip() or setting_id,
            description=str(raw.get("description", "")).strip(),
            default=bool(raw.get("default", False)),
            category=str(raw.get("category", "main")).strip().lower() or "main",
            readiness_status=readiness_status,
            readiness_reason=readiness_reason,
            selection_policy=selection_policy,
            excludes=tuple(
                normalize_setting_id(value, f"setting {setting_id} excludes")
                for value in (raw.get("excludes") or [])
            ),
            slider_key=manifest_slider_key(setting_id, raw.get("slider")),
        )
    # "excludes" works both ways, and only between settings this manifest has.
    pairs: dict[str, set[str]] = {setting_id: set() for setting_id in settings}
    for setting_id, setting in settings.items():
        for other in setting.excludes:
            if other in settings and other != setting_id:
                pairs[setting_id].add(other)
                pairs[other].add(setting_id)
    for setting_id, others in pairs.items():
        settings[setting_id] = dataclasses.replace(settings[setting_id], excludes=tuple(sorted(others)))
    return settings


def resolve_exclusions(
    settings: dict[str, PatchSetting],
    enabled: set[str],
    chosen: set[str] | frozenset[str] = frozenset(),
) -> set[str]:
    """Settings that cannot be on together: of two that exclude each other, the one named in `chosen` (the
    --enable list, the box just ticked) stays; else the one on by default stays. Both chosen is an error."""
    result = set(enabled)
    for setting_id in sorted(result):
        if setting_id not in result:
            continue
        for other in settings[setting_id].excludes:
            if other not in result:
                continue
            if setting_id in chosen and other in chosen:
                raise PatchError(
                    f"{settings[setting_id].label} and {settings[other].label} cannot be on together; "
                    "choose one."
                )
            if other in chosen:
                keep, drop = other, setting_id
            elif setting_id in chosen:
                keep, drop = setting_id, other
            elif settings[other].default and not settings[setting_id].default:
                keep, drop = other, setting_id
            else:
                keep, drop = setting_id, other
            result.discard(drop)
            if drop == setting_id:
                break
    return result


READINESS_BLOCKED_MARKERS = ("stop", "pending", "unlinked")


def manifest_setting_readiness(
    manifest: dict[str, Any],
    raw: dict[str, Any],
) -> tuple[str | None, str | None, str | None]:
    """Return (status, blocking reason) for one manifest setting.

    The manifest may put readiness fields directly on a setting, under a
    ``readiness`` object, or in a top-level ``setting_readiness`` map keyed by
    setting ID.  Unknown/ready statuses remain selectable; only explicit STOP,
    pending, unlinked, runtime_ready=false, or linked=false evidence blocks a
    setting.
    """
    setting_id = normalize_setting_id(raw.get("id"), "setting readiness id")
    metadata: dict[str, Any] = {}
    for container_name in ("setting_readiness", "feature_readiness"):
        container = manifest.get(container_name)
        if isinstance(container, dict):
            shared = container.get(setting_id)
            if isinstance(shared, dict):
                metadata.update(shared)
    nested = raw.get("readiness")
    if isinstance(nested, dict):
        metadata.update(nested)
    elif isinstance(nested, str) and nested.strip():
        metadata["status"] = nested.strip()
    for key in (
        "status",
        "link_status",
        "runtime_ready",
        "linked",
        "selection_policy",
        "reason",
        "readiness_reason",
        "message",
    ):
        if key in raw:
            metadata[key] = raw[key]

    status_values = [
        metadata.get("status"),
        metadata.get("link_status"),
    ]
    status_texts = [
        value.strip()
        for value in status_values
        if isinstance(value, str) and value.strip()
    ]
    blocked = any(
        marker in text.lower()
        for text in status_texts
        for marker in READINESS_BLOCKED_MARKERS
    )
    if metadata.get("runtime_ready") is False:
        blocked = True
    if metadata.get("linked") is False:
        blocked = True

    readiness_status = status_texts[0] if status_texts else None
    if not blocked:
        return readiness_status, None, metadata.get("selection_policy")

    reasons: list[str] = []
    for text in status_texts:
        reasons.append(f"manifest status={text}")
    if metadata.get("runtime_ready") is False:
        reasons.append("runtime_ready=false")
    if metadata.get("linked") is False:
        reasons.append("linked=false")
    explicit_reason = next(
        (
            metadata.get(key).strip()
            for key in ("readiness_reason", "reason", "message")
            if isinstance(metadata.get(key), str) and metadata.get(key).strip()
        ),
        None,
    )
    if explicit_reason:
        reasons.append(explicit_reason)
    return readiness_status, "; ".join(dict.fromkeys(reasons)), metadata.get("selection_policy")


def record_requires(raw: dict[str, Any], field: str) -> tuple[str, ...]:
    values: list[Any] = []
    for key in ("requires", "settings"):
        value = raw.get(key)
        if isinstance(value, list):
            values.extend(value)
        elif isinstance(value, str):
            values.extend(part.strip() for part in value.split(",") if part.strip())
        elif value is not None:
            raise PatchError(f"{field} {key!r} must be a string or array.")
    for key in ("setting", "feature"):
        value = raw.get(key)
        if value is not None:
            values.append(value)
    normalized: list[str] = []
    for index, value in enumerate(values):
        setting_id = normalize_setting_id(value, f"{field} setting #{index}")
        if setting_id not in normalized:
            normalized.append(setting_id)
    return tuple(normalized)


def ensure_known_settings(requires: tuple[str, ...], settings: dict[str, PatchSetting], field: str) -> None:
    unknown = [setting_id for setting_id in requires if setting_id not in settings]
    if unknown:
        raise PatchError(f"{field} references unknown setting(s): {', '.join(unknown)}")


def record_is_active(requires: tuple[str, ...], enabled_settings: set[str]) -> bool:
    return set(requires).issubset(enabled_settings)


def resolve_enabled_settings(manifest: dict[str, Any], args: argparse.Namespace) -> tuple[dict[str, PatchSetting], set[str]]:
    settings = manifest_settings(manifest)
    explicit_final_playtest = bool(getattr(args, "final_playtest_all_enabled", False))
    profile = manifest.get("final_playtest_profile")
    if explicit_final_playtest and (
        not isinstance(profile, dict)
        or profile.get("id") != "final_playtest_all_enabled"
    ):
        raise PatchError(
            "--final-playtest-all-enabled requires an explicit final_playtest_all_enabled manifest profile."
        )
    profile_default_on: tuple[str, ...] = ()
    profile_default_off: tuple[str, ...] = ()
    if explicit_final_playtest:
        profile_ids: dict[str, tuple[str, ...]] = {}
        for field in ("default_on", "explicitly_default_off"):
            raw_ids = profile.get(field, [])
            if not isinstance(raw_ids, list):
                raise PatchError(f"final_playtest_profile.{field} must be an array.")
            ids = tuple(
                normalize_setting_id(
                    value,
                    f"final_playtest_profile.{field} setting #{index}",
                )
                for index, value in enumerate(raw_ids)
            )
            if field == "default_on":
                ensure_known_settings(ids, settings, f"final_playtest_profile.{field}")
            else:
                # A manifest may omit an optional feature that the profile
                # explicitly keeps off.  Absence is already equivalent to
                # disabled, so retain only declared IDs.
                ids = tuple(setting_id for setting_id in ids if setting_id in settings)
            profile_ids[field] = ids
        profile_default_on = profile_ids["default_on"]
        profile_default_off = profile_ids["explicitly_default_off"]
    if args.enable_all and args.disable_all:
        raise PatchError("--enable-all and --disable-all cannot be used together.")

    if explicit_final_playtest:
        enabled = {
            setting_id
            for setting_id, setting in settings.items()
            if setting.default
        }
        enabled.update(profile_default_on)
        enabled.difference_update(profile_default_off)
    elif args.enable_all:
        # Every setting except the experimental ones, which only --enable turns on.
        enabled = {setting_id for setting_id, setting in settings.items() if not setting.experimental}
    elif args.disable_all:
        enabled = set()
    else:
        enabled = {setting_id for setting_id, setting in settings.items() if setting.default}

    enable_ids = split_cli_ids(args.enable, "--enable")
    disable_ids = split_cli_ids(args.disable, "--disable")
    for setting_id in enable_ids + disable_ids:
        if setting_id not in settings:
            raise PatchError(f"Unknown setting: {setting_id}")
    enabled.update(enable_ids)
    enabled.difference_update(disable_ids)
    enabled = resolve_exclusions(settings, enabled, set(enable_ids))
    blocked = [
        settings[setting_id]
        for setting_id in sorted(enabled)
        if settings[setting_id].blocked
    ]
    if blocked and not explicit_final_playtest:
        details = ", ".join(
            f"{setting.id}: {setting.readiness_reason}"
            for setting in blocked
        )
        raise PatchError(f"Blocked setting(s) cannot be enabled: {details}")
    return settings, enabled


def manifest_change_record_requirements(manifest: dict[str, Any]) -> list[tuple[str, ...]]:
    """The ``requires`` of every record that changes a file: byte, asset and post-asset patches."""
    rows: list[tuple[str, ...]] = []
    for field, raw_list in (
        ("patch", manifest.get("patches", [])),
        ("asset patch", manifest.get("asset_patches", manifest.get("assets", []))),
        ("post-asset patch", manifest.get("post_asset_patches", [])),
    ):
        if not isinstance(raw_list, list):
            continue
        for index, raw in enumerate(raw_list):
            if isinstance(raw, dict):
                rows.append(record_requires(raw, f"{field} #{index}"))
    return rows


def patcher_file_settings(manifest: dict[str, Any]) -> dict[str, frozenset[str]]:
    """Settings whose only effect is a file the patcher writes at apply time (Content Filters, Content Notes), each
    with the settings it needs (export_summary "patcher_file_settings"): selectable, never informational, enabled
    exactly when selected with every prerequisite enabled."""
    summary = manifest.get("export_summary")
    raw = summary.get("patcher_file_settings", {}) if isinstance(summary, dict) else {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): frozenset(str(v) for v in needs) for k, needs in raw.items() if isinstance(needs, list)}


def informational_settings(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
) -> dict[str, frozenset[str]]:
    """Settings that gate no record, mapped to the settings they depend on.

    Such a setting cannot be switched off: nothing in the manifest changes
    with it. The exporter marks them ``"informational": true``; older
    manifests (B196 and earlier) do not, so a setting that no byte, asset or
    post-asset record requires is treated the same way. Settings the exporter
    lists in ``export_summary.native_core_settings`` are compiled into every
    patched executable, so they are present exactly when core_executable is.
    A manifest with no records at all describes no build, and yields nothing.
    """
    requirements = manifest_change_record_requirements(manifest)
    if not requirements:
        return {}
    required = {setting_id for row in requirements for setting_id in row}
    raw_settings = manifest.get("settings", [])
    explicit = {
        str(raw.get("id")).strip()
        for raw in raw_settings
        if isinstance(raw, dict) and raw.get("informational") is True
    } if isinstance(raw_settings, list) else set()
    summary = manifest.get("export_summary")
    native = summary.get("native_core_settings", []) if isinstance(summary, dict) else []
    native_ids = {str(value) for value in native} if isinstance(native, list) else set()
    file_settings = patcher_file_settings(manifest)
    result: dict[str, frozenset[str]] = {}
    for setting_id, setting in settings.items():
        if setting.blocked or setting_id in file_settings:
            continue
        if setting_id in required and setting_id not in explicit:
            continue
        prerequisites: set[str] = set()
        if setting_id in native_ids and setting_id != "core_executable" and "core_executable" in settings:
            prerequisites.add("core_executable")
        result[setting_id] = frozenset(prerequisites)
    return result


def setting_dependencies(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
) -> dict[str, frozenset[str]]:
    """Map each setting to the settings it cannot work without.

    Derived from the records, not a hardcoded list: B is a prerequisite of A
    when every record that requires A also requires B (No AI Icons ->
    Cheat Upgrades + Patch game executable). A setting with at least one
    record that works without B (Holiday Ornaments' images without the
    executable) does not depend on B. Informational settings depend on what
    informational_settings() says.
    """
    requirements = manifest_change_record_requirements(manifest)
    informational = informational_settings(manifest, settings)
    file_settings = patcher_file_settings(manifest)
    dependencies: dict[str, frozenset[str]] = {}
    for setting_id in settings:
        if setting_id in informational:
            dependencies[setting_id] = informational[setting_id]
            continue
        if setting_id in file_settings:
            dependencies[setting_id] = frozenset(other for other in file_settings[setting_id] if other in settings)
            continue
        rows = [set(row) for row in requirements if setting_id in row]
        common = set.intersection(*rows) - {setting_id} if rows else set()
        dependencies[setting_id] = frozenset(other for other in common if other in settings)
    return dependencies


def effective_settings_report(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    selected: set[str],
) -> dict[str, Any]:
    """What the selection actually does, as opposed to what was ticked.

    A selected setting is enabled only when at least one of its records is
    active. Unticking Cheat Upgrades leaves every No AI Icons record inactive,
    so No AI Icons is "selected but inactive", not enabled. Informational
    settings are enabled exactly when their prerequisites are.
    """
    requirements = manifest_change_record_requirements(manifest)
    informational = informational_settings(manifest, settings)
    enabled: set[str] = set()
    inactive: dict[str, str] = {}
    for setting_id in settings:
        if setting_id in informational:
            missing = sorted(informational[setting_id] - selected)
            if not missing:
                enabled.add(setting_id)
            elif setting_id in selected:
                inactive[setting_id] = "selected but inactive: requires " + ", ".join(missing)
            continue
        if setting_id not in selected:
            continue
        rows = [set(row) for row in requirements if setting_id in row]
        if any(row <= selected for row in rows):
            enabled.add(setting_id)
            continue
        if rows:
            missing = sorted(set.intersection(*rows) - selected) or sorted(set().union(*rows) - selected)
            inactive[setting_id] = "selected but inactive: requires " + ", ".join(missing)
        elif setting_id not in patcher_file_settings(manifest):
            inactive[setting_id] = "selected but inactive: no patch record uses this setting"
    # A patcher-file setting (Content Filters, Content Notes) works exactly when its prerequisites took effect. One
    # can need another (Every Random Event Can Happen needs More Events), and the manifest lists them in any order
    # (alphabetically once built), so they are resolved together: any whose prerequisites have all taken effect is
    # enabled, and that repeats until none changes. Only what is still waiting then is inactive.
    pending = {
        setting_id: needs
        for setting_id, needs in patcher_file_settings(manifest).items()
        if setting_id in selected and setting_id in settings
    }
    progress = True
    while progress:
        progress = False
        for setting_id, needs in list(pending.items()):
            if needs <= enabled:
                enabled.add(setting_id)
                del pending[setting_id]
                progress = True
    for setting_id, needs in pending.items():
        inactive[setting_id] = "selected but inactive: requires " + ", ".join(sorted(needs - enabled))
    return {
        "enabled": enabled,
        "inactive": inactive,
        "informational": {
            setting_id: (
                "built into the patched executable; present when "
                + ", ".join(sorted(prerequisites))
                + " is enabled"
                if prerequisites
                else "always on; no patch record is gated by this setting"
            )
            for setting_id, prerequisites in informational.items()
        },
    }


def settings_log(
    settings: dict[str, PatchSetting],
    enabled: set[str],
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Settings section of a patch log.

    Without ``report`` this records the selection as given. With one (from
    effective_settings_report) "enabled" lists only settings that actually
    took effect, and selected-but-inactive settings are listed with the
    prerequisite they are missing.
    """
    effective = set(enabled) if report is None else set(report["enabled"])
    inactive: dict[str, str] = {} if report is None else dict(report["inactive"])
    informational: dict[str, str] = {} if report is None else dict(report["informational"])
    log: dict[str, Any] = {
        "enabled": sorted(effective),
        "disabled": sorted(set(settings) - effective - set(inactive)),
        "blocked": {
            setting.id: setting.readiness_reason
            for setting in settings.values()
            if setting.blocked
        },
        "available": [
            {
                "id": setting.id,
                "label": setting.label,
                "description": setting.description,
                "default": setting.default,
                "enabled": setting.id in effective,
                "category": setting.category,
                "readiness_status": setting.readiness_status,
                "readiness_reason": setting.readiness_reason,
                "selection_policy": setting.selection_policy,
                "selectable": not setting.blocked and setting.id not in informational,
                **({"selected": setting.id in enabled} if report is not None else {}),
                **({"inactive_reason": inactive[setting.id]} if setting.id in inactive else {}),
                **({"informational": informational[setting.id]} if setting.id in informational else {}),
            }
            for setting in settings.values()
        ],
    }
    if report is not None:
        log["selected"] = sorted(enabled)
        log["selected_but_inactive"] = dict(sorted(inactive.items()))
        log["informational"] = dict(sorted(informational.items()))
    return log


def manifest_output_folder_name(manifest: dict[str, Any]) -> str | None:
    raw = manifest.get("output", manifest.get("output_folder"))
    if raw is None:
        return None
    if isinstance(raw, str):
        name = raw
    elif isinstance(raw, dict):
        name = str(
            raw.get(
                "default_folder_name",
                raw.get("folder_name", raw.get("name", "")),
            )
        )
    else:
        raise PatchError("Manifest output must be a string or object.")
    name = name.strip()
    if not name:
        return None
    rel = normalize_rel_path(name, "manifest output folder name")
    if len(Path(rel).parts) != 1:
        raise PatchError("Manifest output folder name must be a single folder name.")
    return rel


def manifest_output_exe_name(manifest: dict[str, Any]) -> str | None:
    raw = manifest.get("output", manifest.get("output_folder"))
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("default_exe_name", raw.get("exe_name", ""))).strip()
    if not name:
        return None
    rel = normalize_rel_path(name, "manifest output EXE name")
    path = Path(rel)
    if len(path.parts) != 1 or path.suffix.lower() != ".exe":
        raise PatchError("Manifest output EXE name must be a single .exe filename.")
    if path.name.lower() == DEFAULT_EXE_NAME.lower():
        raise PatchError("Manifest output EXE name must not be the vanilla Virtual Families 2.exe name.")
    return path.name


def manifest_preserve_stock_exe_icon(manifest: dict[str, Any]) -> bool:
    raw = manifest.get("output", manifest.get("output_folder"))
    if not isinstance(raw, dict):
        return False
    value = raw.get("preserve_stock_exe_icon", False)
    if not isinstance(value, bool):
        raise PatchError("Manifest output preserve_stock_exe_icon must be true or false.")
    return value


def manifest_output_save_folder_name(manifest: dict[str, Any], exe_name: str) -> str:
    raw = manifest.get("output", manifest.get("output_folder"))
    if isinstance(raw, dict):
        name = str(raw.get("default_save_folder_name", raw.get("save_folder_name", ""))).strip()
        if name:
            rel = normalize_rel_path(name, "manifest output save folder name")
            if len(Path(rel).parts) != 1:
                raise PatchError("Manifest output save folder name must be a single folder name.")
            return rel
    return save_folder_resolver.exe_stem(exe_name)     # the game's MakePath: cut at the FIRST dot


def resolve_apply_output_dir(
    args: argparse.Namespace,
    game_dir: Path,
    manifest: dict[str, Any],
) -> Path:
    explicit = getattr(args, "output_dir", None)
    if explicit:
        return resolve_path(explicit)
    folder_name = manifest_output_folder_name(manifest)
    if folder_name:
        parent = getattr(args, "output_parent_dir", None)
        if parent:
            return resolve_path(resolve_path(parent) / folder_name)
        return resolve_path(game_dir.parent / folder_name)
    return game_dir


def make_writable(path: Path) -> None:
    """Clear the read-only attribute of a file or folder the patcher is about to replace or delete.

    Windows refuses to delete, rename over or overwrite a read-only file, and
    shutil.copy2 carries the attribute from the vanilla install into the output
    folder. Links (a junction or a symbolic link) are left alone so the chmod cannot reach outside the tree.
    """
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode) or lp.is_link(path):
        return
    if not info.st_mode & stat.S_IWRITE:
        os.chmod(path, stat.S_IMODE(info.st_mode) | stat.S_IWRITE)


def _retry_after_clearing_read_only(func: Callable[..., Any], path: str, exc: Any) -> None:
    error = exc if isinstance(exc, BaseException) else exc[1]
    if not isinstance(error, PermissionError) or lp.is_link(path):
        raise error
    make_writable(Path(path))
    func(path)


def remove_output_entry(path: Path) -> None:
    """Delete one top-level entry of a modded output folder, including read-only files. A link (a junction or a
    symbolic link), there or anywhere inside, goes as the link: never anything in the place it names."""
    path = long_path(path)
    if lp.is_link(path):
        lp.unlink_link(path)
    elif path.is_dir():
        lp.remove_tree(path, onexc=_retry_after_clearing_read_only)
    else:
        make_writable(path)
        path.unlink()


def _real_path(path: Path) -> Path:
    """`path` with every link resolved (realpath on its long form), as an ordinary path."""
    return plain_path(os.path.realpath(long_path(path)))


def _real_folder(path: Path) -> str:
    """`path` with every link resolved, for a case-insensitive comparison."""
    return os.path.normcase(os.fspath(_real_path(path))).rstrip("\\/")


def _inside_or_same(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + os.sep)


def refuse_looping_links(source_folder: Path, output_folder: Path | None = None) -> list[tuple[Path, Path]]:
    """The game folder is copied THROUGH its links (a junction or symbolic link is copied as the folder or file it
    points to, as the Virtual Villagers patcher's copy does: src/vv_fun_patcher.py _refuse_looping_links), but never
    through one that points back at a folder the copy is already inside -- the game folder itself, a folder holding
    it, or (inside a linked folder) the linked folder or one holding it: copying that would never end.  Nor through
    one to the modded output folder (``output_folder``), a folder holding it or one inside it, whose copy would read
    what it writes, nor through one to a place that is not there, whose files would be missing from the copy.  The
    links are found without following any (vf2_long_paths.walk), and each linked folder is checked the same way
    before it is counted on, so this check cannot loop itself.  The game folder's own .vf2_patch_backups is never
    copied, so nothing in it (nor the folder itself, if it is a link) is checked or followed.  Returns each link the
    copy goes through, with the place it points to, for the Run Log."""
    output = None if output_folder is None else _real_folder(Path(output_folder))
    followed: list[tuple[Path, Path]] = []

    def check(folder: Path, inside: list[str], top: bool = False) -> None:
        found: list[Path] = []
        for here, folders, _files in lp.walk(folder, found):
            if top and here == folder:
                folders[:] = [name for name in folders if name != DEFAULT_BACKUP_ROOT]
        if top:                                 # the backups are never copied (prepare_output_dir): never looked at
            found = [link for link in found if link != folder / DEFAULT_BACKUP_ROOT]
        for link in sorted(found, key=lambda path: str(path).casefold()):
            target = _real_path(link)
            real = _real_folder(link)
            if any(_inside_or_same(place, real) for place in inside + [_real_folder(link.parent)]):
                raise PatchError(
                    f"The game folder could not be copied: {link} is a link (a junction or symbolic link) to "
                    f"{target}, a folder the copy would already be inside, so the copy would never end. Nothing "
                    "was copied. Remove that link and patch again (removing a link does not delete what it "
                    "points to)."
                )
            if output is not None and (_inside_or_same(output, real) or _inside_or_same(real, output)):
                raise PatchError(
                    f"The game folder could not be copied: {link} is a link (a junction or symbolic link) to "
                    f"{target}, the modded output folder or a folder holding it or inside it, so the copy would "
                    "read what it writes. Nothing was copied. Remove that link and patch again (removing a link "
                    "does not delete what it points to)."
                )
            if not os.path.exists(long_path(link)):
                raise PatchError(
                    f"The game folder could not be copied: {link} is a link (a junction or symbolic link) to "
                    f"{target}, which is not there, so its files would be missing from the copy. Nothing was "
                    "copied. Put back what it points to, or remove that link, and patch again."
                )
            followed.append((plain_path(link), target))
            check(target, inside + [real])

    check(Path(source_folder), [_real_folder(Path(source_folder))], top=True)
    return followed


def game_folder_entries(source_folder: Path) -> list[Path]:
    """Every folder and file under the game folder (``source_folder``, a long path), THROUGH its links: a linked
    folder's files are listed as the game folder's own, under the link's name, and a link to a file as the file.
    refuse_looping_links must have passed first, so none of them loops.  The game folder's own .vf2_patch_backups is
    never copied, so it is not entered (nor any link in it followed)."""
    found: list[Path] = []
    for here, folders, files in os.walk(source_folder, followlinks=True):
        if Path(here) == Path(source_folder):
            folders[:] = [name for name in folders if name != DEFAULT_BACKUP_ROOT]
            files = [name for name in files if name != DEFAULT_BACKUP_ROOT]
        found.extend(Path(here) / name for name in folders + files)
    return found


def check_output_dir_refresh_allowed(game_dir: Path, output_dir: Path) -> None:
    """Refuse an output folder the refresh must not touch.

    Must run BEFORE anything is written to the output folder: the default
    backup location is <output>/.vf2_patch_backups, and once create_backup has
    made it, any folder "looks like" a modded output folder and the refresh
    would move the user's own files into a backup and delete them.
    """
    source_root = game_dir.resolve()
    output_root = output_dir.resolve()
    if output_root == source_root:
        return
    if output_root in source_root.parents or source_root in output_root.parents:
        raise PatchError("Output directory must be a sibling or separate folder, not inside the vanilla game folder.")
    if output_root.exists() and any(output_root.iterdir()):
        can_refresh = (
            (output_root / DEFAULT_BACKUP_ROOT).is_dir()
            or (output_root.name.startswith("VF2-") and output_root.name.endswith("-Modded"))
        )
        if not can_refresh:
            raise PatchError(
                "Output directory already exists and is not recognized as a VF2 modded output folder: "
                f"{output_root}"
            )


def prepare_output_dir(
    game_dir: Path,
    output_dir: Path,
    skip_rel_paths: set[str],
    args: argparse.Namespace,
) -> None:
    source_root = game_dir.resolve()
    output_root = output_dir.resolve()
    if output_root == source_root:
        return
    check_output_dir_refresh_allowed(game_dir, output_dir)
    # Before the refresh empties anything: a link inside the game folder is copied through, but never one back to
    # it (refuse_looping_links), and each one followed is named in the Run Log.
    followed = refuse_looping_links(game_dir, output_dir)
    for link, target in followed:
        emit_progress(args, f"Copying through a link: {link} is a link (a junction or symbolic link) to {target}; "
                            "what it points to is copied into the modded folder as real files, and nothing is "
                            "written there.")
    if output_root.exists() and any(output_root.iterdir()):
        emit_progress(args, f"Refreshing modded output folder from vanilla install: {output_root}")
        for child in output_root.iterdir():
            if child.name == DEFAULT_BACKUP_ROOT:
                continue
            kept = child / KEPT_ON_REFRESH[1]
            picks = child / PENDING_EVENTS_ON_REFRESH
            # never through a link (a junction or a symbolic link): a linked folder goes as the link
            keep_font = kept.is_dir() and not lp.is_link(kept)
            keep_picks = picks.is_file() and not lp.is_link(picks)
            if child.name == KEPT_ON_REFRESH[0] and child.is_dir() and not lp.is_link(child) \
                    and (keep_font or keep_picks):
                # the font chosen with the Tools tab's Unicode Font (vf2_unicode_font): the player's own choice;
                # Pending Events.dat: events the player has already paid for, still waiting to show
                for inner in child.iterdir():
                    if not ((inner.name == KEPT_ON_REFRESH[1] and keep_font)
                            or (inner.name == PENDING_EVENTS_ON_REFRESH and keep_picks)):
                        remove_output_entry(inner)
                continue
            remove_output_entry(child)
    elif output_root.exists():
        emit_progress(args, f"Refreshing empty modded output folder from vanilla install: {output_root}")
    else:
        emit_progress(args, f"Creating modded output folder: {output_root}")

    output_root.mkdir(parents=True, exist_ok=True)
    normalized_skips = {str(Path(path)) for path in skip_rel_paths}
    walk_root = long_path(source_root)
    for source in game_folder_entries(walk_root):           # through its links, none looping (checked above)
        rel = source.relative_to(walk_root)
        if rel.parts and rel.parts[0] == DEFAULT_BACKUP_ROOT:
            continue
        if any(DESKTOP_RUNTIME_SOURCE_FILENAME_RE.search(part) for part in rel.parts):
            continue
        if str(rel) in normalized_skips:
            continue
        target = long_path(output_root / rel)
        if source.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            # copy2 carries a read-only attribute over from the vanilla file,
            # and the next refresh or reconfigure could then not replace it.
            make_writable(target)


def planned_output_game_files(
    game_dir: Path,
    output_dir: Path,
    grouped: dict[str, list[BytePatch]],
    asset_checks: list[dict[str, Any]],
    post_asset_checks: list[dict[str, Any]],
    reconfigure_output: bool,
    modded_exe_name: str | None = None,
) -> set[str]:
    """Every game file (relative to the output folder) an apply will leave there: the vanilla files a
    separate output folder is refreshed from, the name enforce_modded_exe_name gives its executable, plus every
    byte-patched, asset and post-asset target."""
    planned = {str(Path(rel)) for rel in grouped}
    planned.update(str(Path(str(check.get("output_file_path") or check["file_path"]))) for check in asset_checks)
    planned.update(str(Path(str(check["file_path"]))) for check in post_asset_checks)
    if not reconfigure_output and plain_path(long_path(output_dir).resolve()) != plain_path(long_path(game_dir).resolve()):
        # As prepare_output_dir copies it: through its links, never one back to it.
        refuse_looping_links(game_dir, output_dir)
        if modded_exe_name:
            planned.add(modded_exe_name)
        walk_root = long_path(game_dir)
        for source in game_folder_entries(walk_root):
            rel = source.relative_to(walk_root)
            if rel.parts and rel.parts[0] == DEFAULT_BACKUP_ROOT:
                continue
            if any(DESKTOP_RUNTIME_SOURCE_FILENAME_RE.search(part) for part in rel.parts):
                continue
            if source.is_file():
                planned.add(str(rel))
    return planned


def is_recognized_modded_output_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    if (path / DEFAULT_BACKUP_ROOT).is_dir():
        return True
    if path.name.startswith("VF2-") and path.name.endswith("-Modded"):
        return True
    return any(child.is_file() and child.suffix.lower() == ".exe" and "modded" in child.stem.lower() for child in path.iterdir())


def verify_reconfigure_output_dir(output_dir: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    if not output_dir.is_dir():
        raise PatchError(f"Modded output folder does not exist: {output_dir}")
    if not is_recognized_modded_output_dir(output_dir):
        raise PatchError(
            "Output-only reconfiguration requires an existing VF2 modded output folder. "
            f"This folder was not recognized as modded: {output_dir}"
        )
    exe_name = manifest_output_exe_name(manifest)
    exe_candidates = sorted(output_dir.glob("*.exe"))
    if exe_name and not (output_dir / exe_name).is_file() and not exe_candidates:
        raise PatchError(f"Modded output folder does not contain the expected modded executable: {exe_name}")
    return [
        {
            "path": str(output_dir),
            "status": "success",
            "mode": "existing_modded_output",
            "exe_count": len(exe_candidates),
        }
    ]


def enforce_modded_exe_name(
    game_dir: Path,
    output_dir: Path,
    manifest: dict[str, Any],
    process_log: list[dict[str, Any]],
) -> str | None:
    desired_name = manifest_output_exe_name(manifest)
    if not desired_name:
        return None
    if output_dir.resolve() == game_dir.resolve():
        return desired_name
    vanilla_exe = output_dir / DEFAULT_EXE_NAME
    modded_exe = output_dir / desired_name
    if modded_exe.exists():
        if vanilla_exe.exists() and vanilla_exe.resolve() != modded_exe.resolve():
            make_writable(vanilla_exe)
            vanilla_exe.unlink()
            log_process_event(
                process_log,
                phase="apply",
                kind="output_exe_name",
                status="success",
                file_path=DEFAULT_EXE_NAME,
                output_file_path=desired_name,
                action="removed_ambiguous_vanilla_named_exe",
            )
        return desired_name
    if vanilla_exe.exists():
        vanilla_exe.replace(modded_exe)
        log_process_event(
            process_log,
            phase="apply",
            kind="output_exe_name",
            status="success",
            file_path=DEFAULT_EXE_NAME,
            output_file_path=desired_name,
            action="renamed_modded_exe",
        )
    return desired_name


def count_files(root: Path) -> int:
    root = long_path(root)
    if not root.is_dir():
        return 0
    return sum(1 for path in lp.rglob(root, "*") if path.is_file())        # never into a link


def manifest_runtime_requirements(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    enabled_settings: set[str],
) -> list[dict[str, Any]]:
    raw = manifest.get("runtime_requirements", manifest.get("required_runtime"))
    if raw is None:
        return []
    if not isinstance(raw, dict):
        raise PatchError("Manifest 'runtime_requirements' must be an object when present.")

    requirements: list[dict[str, Any]] = []
    for key in ("files", "required_files"):
        rows = raw.get(key, [])
        if not isinstance(rows, list):
            raise PatchError(f"runtime_requirements.{key} must be an array.")
        for index, row in enumerate(rows):
            if isinstance(row, str):
                requirements.append({"kind": "file", "path": normalize_rel_path(row, f"{key} #{index}")})
                continue
            if not isinstance(row, dict):
                raise PatchError(f"runtime_requirements.{key} #{index} must be a string or object.")
            requires = record_requires(row, f"runtime requirement {key} #{index}")
            ensure_known_settings(requires, settings, f"Runtime requirement {key} #{index}")
            if not record_is_active(requires, enabled_settings):
                continue
            requirements.append({
                "kind": "file",
                "path": normalize_rel_path(row.get("path", row.get("file_path", row.get("file"))), f"{key} #{index} path"),
                "note": str(row.get("note", "")).strip(),
            })

    for key in ("directories", "required_dirs"):
        rows = raw.get(key, [])
        if not isinstance(rows, list):
            raise PatchError(f"runtime_requirements.{key} must be an array.")
        for index, row in enumerate(rows):
            if isinstance(row, str):
                requirements.append({"kind": "directory", "path": normalize_rel_path(row, f"{key} #{index}")})
                continue
            if not isinstance(row, dict):
                raise PatchError(f"runtime_requirements.{key} #{index} must be a string or object.")
            requires = record_requires(row, f"runtime requirement {key} #{index}")
            ensure_known_settings(requires, settings, f"Runtime requirement {key} #{index}")
            if not record_is_active(requires, enabled_settings):
                continue
            min_files = row.get("min_files")
            requirements.append({
                "kind": "directory",
                "path": normalize_rel_path(row.get("path", row.get("dir", row.get("directory"))), f"{key} #{index} path"),
                "min_files": None if min_files is None else parse_int(min_files, f"{key} #{index} min_files"),
                "note": str(row.get("note", "")).strip(),
            })

    return requirements


def verify_runtime_requirements(
    game_dir: Path,
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    enabled_settings: set[str],
) -> list[dict[str, Any]]:
    checks = []
    accepted_exe_structures: list[dict[str, Any]] = []
    for index, raw_target in enumerate(manifest_target_files(manifest)):
        if not isinstance(raw_target, dict):
            continue
        requires = record_requires(raw_target, f"target file #{index}")
        ensure_known_settings(requires, settings, f"Target file #{index}")
        if not record_is_active(requires, enabled_settings):
            continue
        accepted_exe_structures.extend(
            normalize_pe_structure_list(
                raw_target.get(
                    "pe_structures",
                    raw_target.get(
                        "accepted_pe_structures",
                        raw_target.get("pe_structure", raw_target.get("binary_structure", raw_target.get("structure"))),
                    ),
                ),
                f"target file #{index} pe_structures",
            )
        )
    raw_runtime = manifest.get("runtime_requirements", manifest.get("required_runtime"))
    if isinstance(raw_runtime, dict):
        exact_entries = raw_runtime.get("exact_top_level_entries", raw_runtime.get("top_level_entries"))
        if exact_entries is not None:
            if not isinstance(exact_entries, list) or not all(isinstance(row, str) and row.strip() for row in exact_entries):
                raise PatchError("runtime_requirements.exact_top_level_entries must be an array of non-empty strings.")
            expected = {row.strip() for row in exact_entries}
            actual = set()
            accepted_exe_names = []
            ignored_exe_names = []
            for path in game_dir.iterdir():
                if path.name in expected:
                    actual.add(path.name)
                    continue
                if (
                    path.is_file()
                    and path.suffix.lower() == ".exe"
                ):
                    if accepted_exe_structures and pe_structure_matches_any(path, tuple(accepted_exe_structures)):
                        accepted_exe_names.append(path.name)
                    else:
                        ignored_exe_names.append(path.name)
                    continue
                actual.add(path.name)
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            if missing or extra:
                details = []
                if missing:
                    details.append("missing top-level entries: " + ", ".join(missing))
                if extra:
                    details.append("unexpected top-level entries: " + ", ".join(extra))
                raise install_validation_error(manifest, "; ".join(details))
            checks.append(
                {
                    "kind": "exact_top_level_entries",
                    "count": len(expected),
                    "accepted_exe_names": accepted_exe_names,
                    "ignored_exe_names": ignored_exe_names,
                }
            )
    for requirement in manifest_runtime_requirements(manifest, settings, enabled_settings):
        rel_path = str(requirement["path"])
        path = resolve_under_game_dir(game_dir, rel_path)
        if requirement["kind"] == "file":
            if not path.is_file():
                raise install_validation_error(manifest, f"required runtime file is missing: {rel_path}")
            checks.append({"kind": "file", "path": rel_path, "size": path.stat().st_size})
            continue

        if not path.is_dir():
            raise install_validation_error(manifest, f"required runtime directory is missing: {rel_path}")
        file_count = count_files(path)
        min_files = requirement.get("min_files")
        if min_files is not None and file_count < min_files:
            raise install_validation_error(
                manifest,
                f"required runtime directory is incomplete: {rel_path} has {file_count} file(s), expected at least {min_files}.",
            )
        checks.append({"kind": "directory", "path": rel_path, "files": file_count, "min_files": min_files})
    return checks


def manifest_patches(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    enabled_settings: set[str],
) -> list[BytePatch]:
    raw_patches = manifest.get("patches", [])
    if not isinstance(raw_patches, list):
        raise PatchError("Manifest 'patches' must be an array when present.")
    patches: list[BytePatch] = []
    for index, raw in enumerate(raw_patches):
        if not isinstance(raw, dict):
            raise PatchError(f"Patch #{index} must be an object.")
        file_value = raw.get("file_path", raw.get("file", raw.get("path")))
        expected_value = raw.get("expected_original_bytes", raw.get("expected", raw.get("original")))
        replacement_value = raw.get("replacement_bytes", raw.get("replacement", raw.get("new")))
        file_path = normalize_rel_path(file_value, f"patch #{index} file path")
        requires = record_requires(raw, f"patch #{index}")
        ensure_known_settings(requires, settings, f"Patch #{index}")
        if not record_is_active(requires, enabled_settings):
            continue
        expected = parse_hex_bytes(expected_value, f"patch #{index} expected bytes")
        replacement = parse_hex_bytes(replacement_value, f"patch #{index} replacement bytes")
        if not expected:
            raise PatchError(f"Patch #{index} expected bytes must not be empty.")
        if len(expected) != len(replacement):
            raise PatchError(
                f"Patch #{index} changes byte length ({len(expected)} -> {len(replacement)}); "
                "length-changing patches are not supported."
            )
        patches.append(
            BytePatch(
                index=index,
                file_path=file_path,
                offset=parse_int(raw.get("offset"), f"patch #{index} offset"),
                expected=expected,
                replacement=replacement,
                note=str(raw.get("note", "")).strip(),
                requires=requires,
            )
        )
    return patches


def manifest_asset_patches(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    enabled_settings: set[str],
    *,
    restore_inactive: bool = False,
) -> list[AssetPatch]:
    raw_assets = manifest.get("asset_patches", manifest.get("assets", []))
    if not isinstance(raw_assets, list):
        raise PatchError("Manifest 'asset_patches' must be an array when present.")
    assets: list[AssetPatch] = []
    for index, raw in enumerate(raw_assets):
        if not isinstance(raw, dict):
            raise PatchError(f"Asset patch #{index} must be an object.")
        target_value = raw.get("file_path", raw.get("target_path", raw.get("target", raw.get("path"))))
        output_value = raw.get("output_file_path", raw.get("output_path", raw.get("write_path")))
        source_value = raw.get("source_path", raw.get("source_file", raw.get("source")))
        restore_source_value = raw.get("restore_source_path", raw.get("restore_source_file", raw.get("restore_source")))
        file_path = normalize_rel_path(target_value, f"asset patch #{index} target path")
        output_file_path = None
        if output_value is not None:
            output_file_path = normalize_rel_path(output_value, f"asset patch #{index} output path")
        requires = record_requires(raw, f"asset patch #{index}")
        ensure_known_settings(requires, settings, f"Asset patch #{index}")
        active = record_is_active(requires, enabled_settings)
        restore_requires_raw = raw.get("restore_requires")
        restore_requires = ()
        if restore_requires_raw is not None:
            restore_requires = record_requires(
                {"requires": restore_requires_raw},
                f"asset patch #{index} restore_requires",
            )
            ensure_known_settings(
                restore_requires,
                settings,
                f"Asset patch #{index} restore_requires",
            )
        if restore_inactive and active:
            continue
        restore = False
        remove_when_disabled = False
        if not active:
            if not restore_inactive:
                continue
            restore_allowed = not restore_requires or record_is_active(restore_requires, enabled_settings)
            if restore_source_value is not None and restore_allowed:
                source_value = restore_source_value
                restore = True
            elif bool(raw.get("remove_when_disabled", False)):
                remove_when_disabled = True
            else:
                continue
        source_path = normalize_rel_path(source_value, f"asset patch #{index} source path")
        source_sha_field = "restore_source_sha256" if restore else "source_sha256"
        source_size_field = "restore_source_size" if restore else "source_size"
        if restore and raw.get(source_sha_field) is None:
            continue
        source_sha = normalize_sha256(
            raw.get(source_sha_field, raw.get("sha256")),
            f"asset patch #{index} source_sha256",
            required=True,
        )
        expected_target_sha = normalize_sha256(
            raw.get(
                "expected_target_sha256",
                raw.get("expected_existing_sha256", raw.get("expected_original_sha256")),
            ),
            f"asset patch #{index} expected_target_sha256",
        )
        expected_target_pe_structures = normalize_pe_structure_list(
            raw.get(
                "expected_target_pe_structures",
                raw.get(
                    "accepted_target_pe_structures",
                    raw.get(
                        "expected_target_pe_structure",
                        raw.get("expected_target_structure", raw.get("expected_original_pe_structure")),
                    ),
                ),
            ),
            f"asset patch #{index} expected_target_pe_structures",
        )
        if file_path.lower().endswith(".exe") and expected_target_sha is None:
            raise PatchError(
                f"Asset patch #{index} executable target requires expected_target_sha256; "
                "PE structure alone is not an executable identity."
            )
        source_size = None
        if raw.get(source_size_field, raw.get("size")) is not None:
            source_size = parse_int(raw.get(source_size_field, raw.get("size")), f"asset patch #{index} source_size")
        expected_target_size = None
        if raw.get("expected_target_size", raw.get("expected_existing_size")) is not None:
            expected_target_size = parse_int(
                raw.get("expected_target_size", raw.get("expected_existing_size")),
                f"asset patch #{index} expected_target_size",
            )
        assets.append(
            AssetPatch(
                index=index,
                file_path=file_path,
                output_file_path=output_file_path,
                source_path=source_path,
                source_sha256=source_sha or "",
                source_size=source_size,
                expected_target_sha256=expected_target_sha,
                expected_target_pe_structures=expected_target_pe_structures,
                expected_target_size=expected_target_size,
                allow_missing_target=bool(raw.get("allow_missing_target", raw.get("allow_create_if_missing", False))),
                overwrite_existing=bool(
                    True if restore else raw.get("overwrite_existing", raw.get("replace_existing", raw.get("overwrite", False)))
                ),
                note=(
                    "Restore disabled setting: " if restore
                    else "Remove disabled setting: " if remove_when_disabled
                    else ""
                ) + str(raw.get("note", "")).strip(),
                requires=() if (restore or remove_when_disabled) else requires,
                restore=restore,
                remove_when_disabled=remove_when_disabled,
            )
        )
    return select_exact_executable_overlays(assets, enabled_settings)


def select_exact_executable_overlays(
    assets: list[AssetPatch],
    enabled_settings: set[str],
) -> list[AssetPatch]:
    """Keep exactly one executable overlay for each active output target.

    Overlay EXEs all write the same named modded executable. Applying multiple
    feature overlays sequentially can silently drop earlier code when no
    combined overlay exists. Fail closed unless the manifest contains exactly
    one record matching the complete enabled overlay set.
    """
    grouped: dict[str, list[AssetPatch]] = {}
    for asset in assets:
        if not asset.source_path.lower().endswith(".exe"):
            continue
        if "core_executable" not in asset.requires:
            continue
        output_path = canonical_rel_path_key(asset.output_file_path or asset.file_path)
        grouped.setdefault(output_path, []).append(asset)

    selected = set()
    for group in grouped.values():
        present_overlay_settings = {
            setting
            for asset in group
            for setting in EXECUTABLE_OVERLAY_MATRIX_SETTINGS
            if setting in asset.requires
        }
        # A plain executable plus a post-asset/runtime-flag record is not an
        # executable overlay matrix and must retain the existing sequencing.
        if not present_overlay_settings:
            selected.update(id(asset) for asset in group)
            continue
        requested_overlay_settings = {
            setting for setting in EXECUTABLE_OVERLAY_MATRIX_SETTINGS
            if setting in enabled_settings
        }
        missing_overlay_settings = requested_overlay_settings - present_overlay_settings
        if missing_overlay_settings:
            labels = ", ".join(sorted(missing_overlay_settings))
            raise PatchError(
                "Executable overlay matrix is incomplete for the enabled feature set; "
                f"no overlay records are present for {labels} at "
                f"{group[0].output_file_path or group[0].file_path}."
            )
        enabled_overlay_settings = requested_overlay_settings
        wanted = {"core_executable", *enabled_overlay_settings}
        exact = [asset for asset in group if set(asset.requires) == wanted]
        if len(exact) != 1:
            labels = ", ".join(sorted(enabled_overlay_settings)) or "none"
            raise PatchError(
                "No unique executable overlay matches the enabled feature set "
                f"({labels}) for {group[0].output_file_path or group[0].file_path}."
            )
        selected.add(id(exact[0]))

    return [
        asset for asset in assets
        if (
            not asset.source_path.lower().endswith(".exe")
            or "core_executable" not in asset.requires
            or id(asset) in selected
        )
    ]


def validate_asset_target_plan(assets: list[AssetPatch]) -> None:
    """Reject conflicting active/restore/remove records before mutation."""
    grouped: dict[str, list[AssetPatch]] = {}
    for asset in assets:
        output_path = canonical_rel_path_key(asset.output_file_path or asset.file_path)
        grouped.setdefault(output_path, []).append(asset)
    for output_path, group in grouped.items():
        if len(group) < 2:
            continue
        has_restore_or_remove = any(
            asset.restore or asset.remove_when_disabled for asset in group
        )
        all_executable = all(asset.source_path.lower().endswith(".exe") for asset in group)
        if has_restore_or_remove:
            modes = ", ".join(
                "restore" if asset.restore else "remove" if asset.remove_when_disabled else "active"
                for asset in group
            )
            raise PatchError(
                f"Conflicting duplicate asset output target {output_path}: {modes}."
            )
        if not all_executable:
            requirement_signatures = [asset.requires for asset in group]
            source_signatures = [asset.source_path.casefold() for asset in group]
            if (
                len(set(requirement_signatures)) == len(requirement_signatures)
                and len(set(source_signatures)) == len(source_signatures)
            ):
                # Distinct active requirement signatures are an explicit
                # layered visual override; identical signatures are an
                # ambiguous duplicate and fail closed.
                continue
            raise PatchError(
                f"Conflicting duplicate asset output target {output_path}: active, active."
            )


def manifest_known_output_hashes(manifest: dict[str, Any]) -> dict[str, set[str]]:
    """Every content hash the manifest itself can leave at each asset output path.

    That is each record's source and each record's restore source, whether or
    not the record is selected now.  A reconfiguration may replace or remove a
    file holding one of these -- it is something an earlier Enable/Disable run
    wrote -- but still refuses anything else.
    """
    raw_assets = manifest.get("asset_patches", manifest.get("assets", []))
    known: dict[str, set[str]] = {}
    if not isinstance(raw_assets, list):
        return known
    for index, raw in enumerate(raw_assets):
        if not isinstance(raw, dict):
            continue
        target_value = raw.get("output_file_path", raw.get("output_path", raw.get("write_path")))
        if target_value is None:
            target_value = raw.get("file_path", raw.get("target_path", raw.get("target", raw.get("path"))))
        key = canonical_rel_path_key(normalize_rel_path(target_value, f"asset patch #{index} output path"))
        for field in ("source_sha256", "sha256", "restore_source_sha256"):
            value = normalize_sha256(raw.get(field), f"asset patch #{index} {field}")
            if value:
                known.setdefault(key, set()).add(value)
    return known


def plan_reconfigure_assets(
    manifest: dict[str, Any],
    active_assets: list[AssetPatch],
    undo_assets: list[AssetPatch],
) -> tuple[list[AssetPatch], list[AssetPatch]]:
    """Resolve each output path the way a fresh apply with this selection would.

    A fresh apply writes only the selected records, in manifest order, so:

    - a path with any selected writer keeps exactly those writers, and every
      restore/remove record for it is dropped (unticking a layer on top of a
      still-selected feature leaves that feature's file, not the vanilla one);
    - a path with no selected writer gets one restore, when the unselected
      records declare one (they must all agree on its bytes), and otherwise one
      removal.

    Each planned record carries the manifest's known hashes for its path so an
    earlier run's output can be replaced or removed without accepting unknown
    content.
    """
    known = manifest_known_output_hashes(manifest)

    def with_known(asset: AssetPatch) -> AssetPatch:
        key = canonical_rel_path_key(asset.output_file_path or asset.file_path)
        return dataclasses.replace(asset, known_output_sha256=tuple(sorted(known.get(key, ()))))

    active_keys = {
        canonical_rel_path_key(asset.output_file_path or asset.file_path) for asset in active_assets
    }
    undo_groups: dict[str, list[AssetPatch]] = {}
    for asset in undo_assets:
        key = canonical_rel_path_key(asset.output_file_path or asset.file_path)
        if key in active_keys:
            continue
        undo_groups.setdefault(key, []).append(asset)
    undo_planned: list[AssetPatch] = []
    for key, group in undo_groups.items():
        restores = [asset for asset in group if asset.restore]
        if restores:
            restore_hashes = sorted({asset.source_sha256 for asset in restores})
            if len(restore_hashes) > 1:
                raise PatchError(
                    f"Conflicting restore sources for {key}: {', '.join(restore_hashes)}."
                )
            undo_planned.append(with_known(restores[0]))
        else:
            undo_planned.append(with_known(group[0]))
    return [with_known(asset) for asset in active_assets], undo_planned


def _pe_raw_sections(data: bytes | bytearray) -> dict[str, tuple[int, int]] | None:
    """Return {section name: (raw pointer, raw size)}, or None if not a plain PE32."""
    try:
        if len(data) < 0x40 or data[:2] != b"MZ":
            return None
        pe_off = struct.unpack_from("<I", data, 0x3C)[0]
        if pe_off + 0x18 > len(data) or data[pe_off:pe_off + 4] != b"PE\0\0":
            return None
        section_count = struct.unpack_from("<H", data, pe_off + 6)[0]
        opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
        section_table = pe_off + 24 + opt_size
        if section_table + section_count * 40 > len(data):
            return None
        sections: dict[str, tuple[int, int]] = {}
        for index in range(section_count):
            off = section_table + index * 40
            name = bytes(data[off:off + 8]).split(b"\0", 1)[0].decode("ascii", "replace")
            raw_size, raw_ptr = struct.unpack_from("<II", data, off + 16)
            if name in sections or raw_ptr + raw_size > len(data):
                return None
            sections[name] = (raw_ptr, raw_size)
        return sections
    except struct.error:
        return None


def _post_asset_ranges_for_payload(
    raw_post_patches: list[Any],
    output_key: str,
    base_sha: str,
) -> list[tuple[int, bytes, bytes | None]] | None:
    """Collect the post-asset toggle ranges a payload's own variants declare."""
    ranges: list[tuple[int, bytes, bytes | None]] = []
    for post_index, raw in enumerate(raw_post_patches):
        if not isinstance(raw, dict):
            continue
        file_value = raw.get("file_path", raw.get("file", raw.get("path")))
        if not isinstance(file_value, str) or canonical_rel_path_key(normalize_rel_path(
            file_value, f"post-asset patch #{post_index} file path"
        )) != output_key:
            continue
        for variant_index, variant in enumerate(raw.get("variants", [])):
            if not isinstance(variant, dict):
                continue
            variant_sha = normalize_sha256(
                variant.get("asset_sha256", variant.get("expected_asset_sha256", variant.get("source_sha256"))),
                f"post-asset patch #{post_index} variant #{variant_index} asset_sha256",
                required=True,
            )
            if variant_sha != base_sha:
                continue
            expected = parse_hex_bytes(
                variant.get("expected_asset_bytes", variant.get("expected_bytes", variant.get("expected"))),
                f"post-asset patch #{post_index} variant #{variant_index} expected bytes",
            )
            replacement = parse_hex_bytes(
                variant.get("replacement_bytes", variant.get("replacement", variant.get("new"))),
                f"post-asset patch #{post_index} variant #{variant_index} replacement bytes",
            )
            offset = parse_int(
                variant.get("offset"),
                f"post-asset patch #{post_index} variant #{variant_index} offset",
            )
            if not expected or len(expected) != len(replacement) or offset < 0:
                return None
            # A slider word may hold any number the patcher writes (1..100 tenths): None marks it.
            ranges.append((offset, expected, None if raw.get("slider") is not None else replacement))
            break
    return ranges


def _normalize_rebased_post_ranges(
    current: bytes,
    source_sections: dict[str, tuple[int, int]],
    current_sections: dict[str, tuple[int, int]],
    ranges: list[tuple[int, bytes, bytes]],
) -> bytearray | None:
    """Reset each toggle range to its expected bytes, section-relative.

    Mirrors rebase_post_asset_checks_to_output: ranges are authored against the
    payload EXE and keep their offset within the same-named section of the
    icon-rewritten output.  Any range holding neither its expected nor its
    replacement bytes rejects the file.
    """
    normalized = bytearray(current)
    for offset, expected, replacement in ranges:
        rebased = None
        for name, (raw_ptr, raw_size) in source_sections.items():
            if raw_ptr <= offset and offset + len(expected) <= raw_ptr + raw_size:
                if name not in current_sections:
                    return None
                target_ptr, target_size = current_sections[name]
                rebased = target_ptr + (offset - raw_ptr)
                if rebased + len(expected) > target_ptr + target_size:
                    return None
                break
        if rebased is None:
            return None
        current_bytes = bytes(normalized[rebased:rebased + len(expected)])
        if replacement is None:
            if not difficulty_sliders.word_is_valid(current_bytes):
                return None
        elif current_bytes not in (expected, replacement):
            return None
        normalized[rebased:rebased + len(expected)] = expected
    return normalized


def icon_preserved_payload_matches(
    target: Path,
    current_data: bytes,
    base_sources: dict[str, Path],
    raw_post_patches: list[Any],
    output_key: str,
    marked_4gb: bool = False,
) -> bool:
    """True only if the output EXE is a bundled payload after the apply-time icon rewrite.

    For each bundled payload, the output's non-resource sections must equal the
    payload's once the manifest's post-asset toggle ranges are reset; the
    surviving payload is then run through the same stock-icon rewrite apply
    uses (with the icons the output already carries) and the whole file must
    match byte for byte.  Anything else -- a hand-edited EXE, a foreign build,
    or an unreadable icon set -- is rejected.

    marked_4gb: current_data had allow_4gb_memory's mark, cleared by the caller.
    That step also recomputed the checksum, over the toggles, so the stored
    checksum is left out of the comparison and every other byte still counts.
    """
    current_sections = _pe_raw_sections(current_data)
    if current_sections is None:
        return False
    try:
        icons = read_executable_icon_resources(target)
    except (PatchError, OSError, AttributeError):
        return False
    with tempfile.TemporaryDirectory(prefix="vf2-reconfigure-exe-") as temp_dir:
        for base_sha, source in sorted(base_sources.items()):
            ranges = _post_asset_ranges_for_payload(raw_post_patches, output_key, base_sha)
            if ranges is None:
                continue
            source_data = source.read_bytes()
            source_sections = _pe_raw_sections(source_data)
            if source_sections is None:
                continue
            normalized = _normalize_rebased_post_ranges(current_data, source_sections, current_sections, ranges)
            if normalized is None:
                continue
            # Cheap filter before the resource rewrite: every section the
            # payload already has, except its resources, must be unchanged.
            if any(
                name not in current_sections
                or current_sections[name][1] != raw_size
                or bytes(normalized[current_sections[name][0]:current_sections[name][0] + raw_size])
                != source_data[raw_ptr:raw_ptr + raw_size]
                for name, (raw_ptr, raw_size) in source_sections.items()
                if name != ".rsrc"
            ):
                continue
            candidate = Path(temp_dir) / f"{base_sha}.exe"
            shutil.copyfile(source, candidate)
            try:
                write_executable_icon_resources_atomic(candidate, icons)
            except (PatchError, OSError, AttributeError):
                continue
            wanted = candidate.read_bytes()
            if len(wanted) != len(normalized):
                continue
            if wanted == (_with_checksum_of(normalized, wanted) if marked_4gb else bytes(normalized)):
                return True
    return False


def verify_reconfigure_executable_identity(
    manifest: dict[str, Any],
    manifest_dir: Path,
    output_dir: Path,
    active_assets: list[AssetPatch],
) -> None:
    """Fail closed before output-only EXE replacement.

    A reconfiguration may switch between known core/overlay payloads, so all
    bundled executable source hashes are accepted for each output path. Any
    other current hash is treated as locally modified or from another build.
    """
    raw_assets = manifest.get("asset_patches", manifest.get("assets", []))
    if not isinstance(raw_assets, list):
        return
    if not any(
        isinstance(raw, dict)
        and EXECUTABLE_OVERLAY_SETTINGS.intersection(record_requires(raw, "executable overlay"))
        for raw in raw_assets
    ):
        # Older/core-only output manifests may have post-asset transforms that
        # legitimately change the final EXE hash; this guard is for the
        # cheat/mobile overlay switch boundary.
        return
    candidates: dict[str, set[str]] = {}
    base_candidates: dict[str, set[str]] = {}
    base_sources: dict[str, dict[str, Path]] = {}
    for index, raw in enumerate(raw_assets):
        if not isinstance(raw, dict):
            continue
        source_value = raw.get("source_path", raw.get("source_file", raw.get("source")))
        if not isinstance(source_value, str) or not source_value.lower().endswith(".exe"):
            continue
        output_value = raw.get("output_file_path", raw.get("output_path", raw.get("write_path")))
        output_path = normalize_rel_path(
            output_value if output_value is not None else raw.get("file_path", raw.get("target_path", raw.get("target", raw.get("path")))),
            f"asset patch #{index} output path",
        )
        source = resolve_under_manifest_dir(manifest_dir, normalize_rel_path(source_value, f"asset patch #{index} source path"))
        if not source.is_file():
            raise PatchError(f"Asset source file does not exist: {source_value}")
        actual_source_sha = sha256_file(source)
        declared_source_sha = normalize_sha256(
            raw.get("source_sha256", raw.get("sha256")),
            f"asset patch #{index} source_sha256",
            required=True,
        )
        if actual_source_sha != declared_source_sha:
            raise PatchError(
                f"SHA-256 mismatch for executable source {source_value}: "
                f"expected {declared_source_sha}, got {actual_source_sha}"
            )
        output_key = canonical_rel_path_key(output_path)
        candidates.setdefault(output_key, set()).add(actual_source_sha)
        base_candidates.setdefault(output_key, set()).add(actual_source_sha)
        base_sources.setdefault(output_key, {})[actual_source_sha] = source

    raw_post_patches = manifest.get("post_asset_patches", [])
    if isinstance(raw_post_patches, list):
        for index, raw in enumerate(raw_post_patches):
            if not isinstance(raw, dict):
                continue
            file_value = raw.get("file_path", raw.get("file", raw.get("path")))
            if not isinstance(file_value, str):
                continue
            output_key = canonical_rel_path_key(
                normalize_rel_path(file_value, f"post-asset patch #{index} file path")
            )
            for variant_index, variant in enumerate(raw.get("variants", [])):
                if not isinstance(variant, dict) or "result_asset_sha256" not in variant:
                    continue
                result_sha = normalize_sha256(
                    variant.get("result_asset_sha256"),
                    f"post-asset patch #{index} variant #{variant_index} result_asset_sha256",
                    required=True,
                )
                candidates.setdefault(output_key, set()).add(result_sha or "")

    if not candidates:
        return
    active_outputs = {
        canonical_rel_path_key(asset.output_file_path or asset.file_path)
        for asset in active_assets
        if asset.source_path.lower().endswith(".exe")
    }
    for output_key, allowed_hashes in candidates.items():
        output_path = Path(output_key)
        target = resolve_under_game_dir(output_dir, output_path)
        if output_key not in active_outputs:
            raise PatchError(
                f"Output-only reconfiguration has no active executable record for {output_path}; "
                "keep core_executable enabled or provide a restore source."
            )
        if not target.is_file():
            raise PatchError(f"Output-only executable target is missing: {output_path}")
        current_data = target.read_bytes()
        current_sha = hashlib.sha256(current_data).hexdigest()
        # allow_4gb_memory ran last on it: the checks below are of the program without that mark
        marked_4gb = has_4gb_memory(current_data) and current_sha not in allowed_hashes
        if marked_4gb:
            current_data = _with_4gb_memory(current_data, False)
        composed_toggle_match = False
        if current_sha not in allowed_hashes:
            for base_sha in base_candidates.get(output_key, set()):
                normalized = bytearray(current_data)
                recognized_ranges = 0
                valid = True
                for post_index, raw in enumerate(raw_post_patches if isinstance(raw_post_patches, list) else []):
                    if not isinstance(raw, dict):
                        continue
                    file_value = raw.get("file_path", raw.get("file", raw.get("path")))
                    if not isinstance(file_value, str) or canonical_rel_path_key(normalize_rel_path(
                        file_value, f"post-asset patch #{post_index} file path"
                    )) != output_key:
                        continue
                    selected = None
                    for variant_index, variant in enumerate(raw.get("variants", [])):
                        if not isinstance(variant, dict):
                            continue
                        variant_sha = normalize_sha256(
                            variant.get("asset_sha256", variant.get("expected_asset_sha256", variant.get("source_sha256"))),
                            f"post-asset patch #{post_index} variant #{variant_index} asset_sha256",
                            required=True,
                        )
                        if variant_sha == base_sha:
                            selected = (variant_index, variant)
                            break
                    if selected is None:
                        continue
                    variant_index, variant = selected
                    expected = parse_hex_bytes(
                        variant.get("expected_asset_bytes", variant.get("expected_bytes", variant.get("expected"))),
                        f"post-asset patch #{post_index} variant #{variant_index} expected bytes",
                    )
                    replacement = parse_hex_bytes(
                        variant.get("replacement_bytes", variant.get("replacement", variant.get("new"))),
                        f"post-asset patch #{post_index} variant #{variant_index} replacement bytes",
                    )
                    offset = parse_int(
                        variant.get("offset"),
                        f"post-asset patch #{post_index} variant #{variant_index} offset",
                    )
                    end = offset + len(expected)
                    if (
                        not expected
                        or len(expected) != len(replacement)
                        or offset < 0
                        or end > len(normalized)
                    ):
                        valid = False
                        break
                    current_bytes = bytes(current_data[offset:end])
                    if current_bytes not in (expected, replacement):
                        valid = False
                        break
                    normalized[offset:end] = expected
                    recognized_ranges += 1
                if marked_4gb and valid:
                    normalized = bytearray(_with_checksum_of(
                        normalized, base_sources[output_key][base_sha].read_bytes()))
                if (
                    valid
                    and (recognized_ranges > 0 or marked_4gb)
                    and hashlib.sha256(normalized).hexdigest() == base_sha
                ):
                    composed_toggle_match = True
                    break
        if (
            current_sha not in allowed_hashes
            and not composed_toggle_match
            and manifest_preserve_stock_exe_icon(manifest)
        ):
            # A normal apply rewrites the payload's icon resources (adding or
            # rebuilding .rsrc) before the post-asset toggles, so the produced
            # EXE is never a raw payload hash.  Accept it only when it is
            # byte-identical to a bundled payload re-run through that same
            # icon rewrite, modulo the manifest's own post-asset toggle ranges.
            composed_toggle_match = icon_preserved_payload_matches(
                target,
                current_data,
                base_sources.get(output_key, {}),
                raw_post_patches if isinstance(raw_post_patches, list) else [],
                output_key,
                marked_4gb,
            )
        if current_sha not in allowed_hashes and not composed_toggle_match:
            raise PatchError(
                f"Refusing output-only executable replacement for {output_path}: "
                f"unknown current SHA-256 {current_sha}."
            )


def manifest_post_asset_patches(
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    enabled_settings: set[str],
) -> list[PostAssetPatch]:
    raw_patches = manifest.get("post_asset_patches", [])
    if not isinstance(raw_patches, list):
        raise PatchError("Manifest 'post_asset_patches' must be an array when present.")
    patches: list[PostAssetPatch] = []
    for index, raw in enumerate(raw_patches):
        if not isinstance(raw, dict):
            raise PatchError(f"Post-asset patch #{index} must be an object.")
        file_path = normalize_rel_path(
            raw.get("file_path", raw.get("file", raw.get("path"))),
            f"post-asset patch #{index} file path",
        )
        requires = record_requires(raw, f"post-asset patch #{index}")
        ensure_known_settings(requires, settings, f"Post-asset patch #{index}")
        never_fails = never_fails_writes(raw, requires, enabled_settings)
        if not never_fails and not record_is_active(requires, enabled_settings):
            continue
        raw_variants = raw.get("variants")
        if not isinstance(raw_variants, list) or not raw_variants:
            raise PatchError(f"Post-asset patch #{index} variants must be a non-empty array.")
        variants: list[PostAssetPatchVariant] = []
        variant_indexes_by_sha256: dict[str, int] = {}
        for variant_index, raw_variant in enumerate(raw_variants):
            if not isinstance(raw_variant, dict):
                raise PatchError(f"Post-asset patch #{index} variant #{variant_index} must be an object.")
            asset_sha256 = normalize_sha256(
                raw_variant.get(
                    "asset_sha256",
                    raw_variant.get("expected_asset_sha256", raw_variant.get("source_sha256")),
                ),
                f"post-asset patch #{index} variant #{variant_index} asset_sha256",
                required=True,
            )
            normalized_asset_sha256 = asset_sha256 or ""
            previous_variant_index = variant_indexes_by_sha256.get(normalized_asset_sha256)
            if previous_variant_index is not None:
                raise PatchError(
                    f"Post-asset patch #{index} variant #{variant_index} duplicates asset_sha256 "
                    f"from variant #{previous_variant_index}: {normalized_asset_sha256}"
                )
            variant_indexes_by_sha256[normalized_asset_sha256] = variant_index
            expected = parse_hex_bytes(
                raw_variant.get(
                    "expected_asset_bytes",
                    raw_variant.get("expected_bytes", raw_variant.get("expected")),
                ),
                f"post-asset patch #{index} variant #{variant_index} expected bytes",
            )
            replacement = parse_hex_bytes(
                raw_variant.get("replacement_bytes", raw_variant.get("replacement", raw_variant.get("new"))),
                f"post-asset patch #{index} variant #{variant_index} replacement bytes",
            )
            if not expected:
                raise PatchError(f"Post-asset patch #{index} variant #{variant_index} expected bytes must not be empty.")
            if len(expected) != len(replacement):
                raise PatchError(
                    f"Post-asset patch #{index} variant #{variant_index} changes byte length "
                    f"({len(expected)} -> {len(replacement)}); length-changing patches are not supported."
                )
            offset = parse_int(
                raw_variant.get("offset"),
                f"post-asset patch #{index} variant #{variant_index} offset",
            )
            if offset < 0:
                raise PatchError(f"Post-asset patch #{index} variant #{variant_index} offset must not be negative.")
            variants.append(
                PostAssetPatchVariant(
                    index=variant_index,
                    asset_sha256=normalized_asset_sha256,
                    offset=offset,
                    expected=expected,
                    replacement=replacement,
                    note=str(raw_variant.get("note", "")).strip(),
                )
            )
        slider_setting = None
        if raw.get("slider") is not None:
            slider_setting = manifest_post_asset_slider(index, raw, requires, variants)
        patches.append(
            PostAssetPatch(
                index=index,
                file_path=file_path,
                variants=tuple(variants),
                note=str(raw.get("note", "")).strip(),
                requires=requires,
                slider_setting=slider_setting,
                never_fails=never_fails and slider_setting is not None,
            )
        )
    return patches


def manifest_post_asset_slider(
    index: int,
    raw: dict[str, Any],
    requires: tuple[str, ...],
    variants: list[PostAssetPatchVariant],
) -> str:
    """A Difficulty Sliders value record's setting, after checking it is the one this patcher knows: one 4-byte
    word holding the 1x default, required by its own row."""
    info = raw.get("slider")
    setting = info.get("setting") if isinstance(info, dict) else None
    slider = difficulty_sliders.SLIDER_BY_SETTING.get(setting)
    if slider is None or setting not in requires or info.get("index") != slider.index \
            or info.get("encoding") != ("u32le_percent" if slider.percent else "u32le_tenths"):
        raise PatchError(f"Post-asset patch #{index} is a slider record this patcher does not know.")
    default = difficulty_sliders.word_bytes(difficulty_sliders.ONE_TENTHS)
    for variant in variants:
        if variant.expected != default:
            raise PatchError(f"Post-asset patch #{index} ({slider.label}) must expect the 1x default word.")
    return setting


def manifest_target_files(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(manifest.get("target_files"), list):
        return manifest["target_files"]
    if isinstance(manifest.get("targets"), list):
        return manifest["targets"]
    target = manifest.get("target")
    if isinstance(target, dict) and isinstance(target.get("files"), list):
        return target["files"]
    return []


def verify_target_files(
    game_dir: Path,
    manifest: dict[str, Any],
    settings: dict[str, PatchSetting],
    enabled_settings: set[str],
) -> list[dict[str, Any]]:
    target_files = manifest_target_files(manifest)
    if not target_files:
        raise PatchError("Manifest must contain target_files with at least one EXE identity record.")

    checks = []
    saw_exe_sha = False
    for index, raw in enumerate(target_files):
        if not isinstance(raw, dict):
            raise PatchError(f"Target file #{index} must be an object.")
        requires = record_requires(raw, f"target file #{index}")
        ensure_known_settings(requires, settings, f"Target file #{index}")
        if not record_is_active(requires, enabled_settings):
            continue
        rel_path = normalize_rel_path(raw.get("file_path", raw.get("file", raw.get("path"))), f"target file #{index}")
        expected_sha = normalize_sha256(
            raw.get("sha256", raw.get("hash")),
            f"target file #{index} sha256",
            required=Path(rel_path).suffix.lower() == ".exe",
        )
        expected_pe_structures = normalize_pe_structure_list(
            raw.get(
                "pe_structures",
                raw.get("accepted_pe_structures", raw.get("pe_structure", raw.get("binary_structure", raw.get("structure")))),
            ),
            f"target file #{index} pe_structures",
        )

        path, rel_path, discovered_by_structure = resolve_expected_exe_target(
            game_dir,
            rel_path,
            expected_pe_structures,
        )
        if not path.is_file():
            raise install_validation_error(manifest, f"target file does not exist: {rel_path}")
        actual_sha = sha256_file(path)
        actual_size = path.stat().st_size
        actual_timestamp = pe_timestamp(path)
        version_info = windows_file_versions(path)

        matched_by = None
        if expected_sha and actual_sha.lower() != expected_sha:
            raise install_validation_error(
                manifest,
                f"SHA-256 mismatch for {rel_path}: expected {expected_sha}, got {actual_sha}",
            )
        if expected_sha:
            matched_by = "sha256"
        if expected_pe_structures and not pe_structure_matches_any(path, expected_pe_structures):
            raise install_validation_error(
                manifest,
                f"PE section identity mismatch for {rel_path}; supplied section hashes/layout do not match.",
            )

        if path.suffix.lower() == ".exe" and expected_sha:
            saw_exe_sha = True

        expected_size = raw.get("size")
        if (
            expected_size is not None
            and matched_by != "pe_structure"
            and actual_size != parse_int(expected_size, f"target file #{index} size")
        ):
            raise install_validation_error(manifest, f"Size mismatch for {rel_path}: expected {expected_size}, got {actual_size}")

        expected_timestamp = raw.get("pe_timestamp")
        if expected_timestamp is not None:
            parsed = parse_int(expected_timestamp, f"target file #{index} pe_timestamp")
            if actual_timestamp != parsed:
                raise install_validation_error(
                    manifest,
                    f"PE timestamp mismatch for {rel_path}: expected 0x{parsed:08x}, got "
                    f"{'none' if actual_timestamp is None else hex(actual_timestamp)}",
                )

        for key in ("file_version", "product_version", "version"):
            if key not in raw:
                continue
            compare_key = "file_version" if key == "version" else key
            actual_version = version_info.get(compare_key)
            if actual_version is None:
                raise install_validation_error(manifest, f"Could not read {compare_key} for {rel_path}.")
            if actual_version != str(raw[key]):
                raise install_validation_error(
                    manifest,
                    f"{compare_key} mismatch for {rel_path}: expected {raw[key]}, got {actual_version}",
                )

        checks.append(
            {
                "file_path": rel_path,
                "sha256": actual_sha,
                "size": actual_size,
                "pe_timestamp": None if actual_timestamp is None else f"0x{actual_timestamp:08x}",
                "requires": list(requires),
                "matched_by": matched_by,
                "discovered_by_structure": discovered_by_structure,
                **version_info,
            }
        )
    if not saw_exe_sha:
        raise PatchError("Manifest must verify the original VF2 executable with an exact SHA-256 target_files entry.")
    return checks


def group_patches(patches: list[BytePatch]) -> dict[str, list[BytePatch]]:
    grouped: dict[str, list[BytePatch]] = {}
    for patch in patches:
        grouped.setdefault(patch.file_path, []).append(patch)
    for file_patches in grouped.values():
        file_patches.sort(key=lambda p: (p.offset, p.index))
        last_end = -1
        last_index = -1
        for patch in file_patches:
            if patch.offset < last_end:
                raise PatchError(f"Patch #{patch.index} overlaps patch #{last_index}.")
            last_end = patch.offset + len(patch.expected)
            last_index = patch.index
    return grouped


def verify_patch_bytes(
    game_dir: Path,
    grouped: dict[str, list[BytePatch]],
    args: argparse.Namespace,
    process_log: list[dict[str, Any]],
) -> dict[str, bytes]:
    file_data: dict[str, bytes] = {}
    total = sum(len(patches) for patches in grouped.values())
    current = 0
    for rel_path, patches in grouped.items():
        path = resolve_under_game_dir(game_dir, rel_path)
        if not path.is_file():
            for patch in patches:
                log_process_event(
                    process_log,
                    phase="validate",
                    kind="byte_patch",
                    status="error",
                    index=patch.index,
                    file_path=patch.file_path,
                    note=patch.note,
                    error=f"Patch target file does not exist: {rel_path}",
                )
            raise PatchError(f"Patch target file does not exist: {rel_path}")
        data = path.read_bytes()
        for patch in patches:
            current += 1
            end = patch.offset + len(patch.expected)
            if end > len(data):
                message = f"Patch #{patch.index} runs past end of {rel_path}."
                log_process_event(
                    process_log,
                    phase="validate",
                    kind="byte_patch",
                    status="error",
                    index=patch.index,
                    file_path=patch.file_path,
                    note=patch.note,
                    offset=f"0x{patch.offset:x}",
                    error=message,
                )
                report_record_progress(
                    args,
                    phase="Validating",
                    kind="byte patch",
                    current=current,
                    total=total,
                    file_path=patch.file_path,
                    index=patch.index,
                    status="error",
                )
                raise PatchError(message)
            actual = data[patch.offset:end]
            if actual != patch.expected:
                message = (
                    f"Patch #{patch.index} expected bytes do not match {rel_path} at 0x{patch.offset:x}: "
                    f"expected {patch.expected.hex(' ')}, got {actual.hex(' ')}"
                )
                log_process_event(
                    process_log,
                    phase="validate",
                    kind="byte_patch",
                    status="error",
                    index=patch.index,
                    file_path=patch.file_path,
                    note=patch.note,
                    offset=f"0x{patch.offset:x}",
                    expected=patch.expected.hex(),
                    actual=actual.hex(),
                    error=message,
                )
                report_record_progress(
                    args,
                    phase="Validating",
                    kind="byte patch",
                    current=current,
                    total=total,
                    file_path=patch.file_path,
                    index=patch.index,
                    status="error",
                )
                raise PatchError(message)
            log_process_event(
                process_log,
                phase="validate",
                kind="byte_patch",
                status="success",
                index=patch.index,
                file_path=patch.file_path,
                note=patch.note,
                offset=f"0x{patch.offset:x}",
                expected=patch.expected.hex(),
                replacement=patch.replacement.hex(),
            )
            report_record_progress(
                args,
                phase="Validating",
                kind="byte patch",
                current=current,
                total=total,
                file_path=patch.file_path,
                index=patch.index,
            )
        file_data[rel_path] = data
    return file_data


def verify_asset_patches(
    game_dir: Path,
    output_dir: Path,
    manifest_dir: Path,
    assets: list[AssetPatch],
    args: argparse.Namespace,
    process_log: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    total = len(assets)
    for current, asset in enumerate(assets, start=1):
        try:
            source = resolve_under_manifest_dir(manifest_dir, asset.source_path)
            if not source.is_file():
                raise PatchError(f"Asset source file does not exist: {asset.source_path}")
            source_sha = sha256_file(source)
            source_size = source.stat().st_size
            if source_sha != asset.source_sha256:
                raise PatchError(
                    f"SHA-256 mismatch for asset source {asset.source_path}: "
                    f"expected {asset.source_sha256}, got {source_sha}"
                )
            if asset.source_size is not None and source_size != asset.source_size:
                raise PatchError(
                    f"Size mismatch for asset source {asset.source_path}: "
                    f"expected {asset.source_size}, got {source_size}"
                )

            reconfigure_output = bool(getattr(args, "reconfigure_output", False))
            separate_output = output_dir.resolve() != game_dir.resolve()
            output_file_path = asset.output_file_path or asset.file_path
            executable_asset = any(
                Path(path).suffix.lower() == ".exe"
                for path in (asset.file_path, output_file_path)
            )
            authenticate_existing_target = not reconfigure_output and (
                not separate_output or not asset.overwrite_existing or executable_asset
            )
            output_target = resolve_under_game_dir(output_dir, output_file_path)
            output_is_validation_target = output_file_path == asset.file_path
            target, target_file_path, discovered_by_structure = resolve_expected_exe_target(
                game_dir,
                asset.file_path,
                asset.expected_target_pe_structures,
            )
            if reconfigure_output and not output_is_validation_target:
                target = output_target
                target_file_path = output_file_path
                discovered_by_structure = False
            target_exists = target.is_file()
            target_sha = sha256_file(target) if target_exists else None
            target_size = _file_size(target) if target_exists else None
            if output_dir.resolve() == game_dir.resolve() and output_is_validation_target:
                output_exists = target_exists
                output_sha = target_sha
                output_size = target_size
            else:
                output_exists = output_target.is_file()
                output_sha = sha256_file(output_target) if output_exists else None
                output_size = _file_size(output_target) if output_exists else None
            expected_structure_matches = (
                target_exists
                and bool(asset.expected_target_pe_structures)
                and pe_structure_matches_any(target, asset.expected_target_pe_structures)
            )
            action = "create"
            if asset.remove_when_disabled:
                if not reconfigure_output:
                    raise PatchError(
                        f"Asset removal for disabled setting requires output-only reconfiguration: {asset.file_path}"
                    )
                if (
                    target_exists
                    and target_sha != source_sha
                    and target_sha not in asset.known_output_sha256
                ):
                    raise PatchError(
                        f"Refusing removal of {asset.file_path}: target SHA-256 {target_sha} "
                        f"does not match the known enabled asset {source_sha}."
                    )
                action = "remove" if target_exists else "remove_missing"
            elif target_exists:
                action = "replace"
                if (
                    authenticate_existing_target
                    and asset.expected_target_sha256
                    and target_sha != asset.expected_target_sha256
                ):
                    raise PatchError(
                        f"SHA-256 mismatch for existing asset target {asset.file_path}: "
                        f"expected {asset.expected_target_sha256}, got {target_sha}"
                    )
                if (
                    authenticate_existing_target
                    and asset.expected_target_pe_structures
                    and not expected_structure_matches
                    and not asset.expected_target_sha256
                ):
                    raise PatchError(f"PE structure mismatch for existing asset target {asset.file_path}.")
                if (
                    authenticate_existing_target
                    and
                    asset.expected_target_size is not None
                    and not expected_structure_matches
                    and target_size != asset.expected_target_size
                ):
                    raise PatchError(
                        f"Size mismatch for existing asset target {asset.file_path}: "
                        f"expected {asset.expected_target_size}, got {target_size}"
                    )
                if target_sha == source_sha:
                    action = "up_to_date"
                elif (
                    not asset.expected_target_sha256
                    and not asset.overwrite_existing
                    and target_sha not in asset.known_output_sha256
                ):
                    raise PatchError(
                        "Asset target already exists without an expected_target_sha256 or overwrite_existing=true: "
                        f"{asset.file_path}"
                    )
            elif asset.expected_target_sha256 or asset.expected_target_size is not None:
                if not reconfigure_output:
                    if not asset.allow_missing_target:
                        raise PatchError(f"Expected existing asset target is missing: {asset.file_path}")
                    action = "create"
            if not output_is_validation_target:
                action = "create"
                if output_exists:
                    action = "up_to_date" if output_sha == source_sha else "replace"
                    if (
                        action == "replace"
                        and not asset.overwrite_existing
                        and output_sha not in asset.known_output_sha256
                    ):
                        raise PatchError(
                            "Asset output already exists without overwrite_existing=true: "
                            f"{output_file_path}"
                        )
            if (
                reconfigure_output
                and asset.restore
                and action == "replace"
                and not executable_asset
                and output_sha not in (*asset.known_output_sha256, asset.expected_target_sha256)
            ):
                # The player's own file, not one an earlier run left there: switching a setting off never takes it.
                action = "kept"
                emit_progress(args, f"Kept {output_file_path}: it was changed after patching.")
        except PatchError as exc:
            log_process_event(
                process_log,
                phase="validate",
                kind="asset_patch",
                status="error",
                index=asset.index,
                file_path=asset.file_path,
                note=asset.note,
                source_path=asset.source_path,
                error=str(exc),
            )
            report_record_progress(
                args,
                phase="Validating",
                kind="asset patch",
                current=current,
                total=total,
                file_path=asset.file_path,
                index=asset.index,
                status="error",
            )
            raise

        check = {
            "index": asset.index,
            "file_path": asset.file_path,
            "target_file_path": target_file_path,
            "output_file_path": output_file_path,
            "source_path": asset.source_path,
            "source_sha256": source_sha,
            "source_size": source_size,
            "target_existed": target_exists,
            "target_sha256": target_sha,
            "target_size": target_size,
            "target_structure_matched": bool(expected_structure_matches),
            "discovered_by_structure": discovered_by_structure,
            "output_existed": output_exists,
            "output_sha256": output_sha,
            "output_size": output_size,
            "action": action,
            "remove_when_disabled": asset.remove_when_disabled,
            "requires": list(asset.requires),
            "note": asset.note,
        }
        checks.append(check)
        log_process_event(
            process_log,
            phase="validate",
            kind="asset_patch",
            status="success",
            index=asset.index,
            file_path=asset.file_path,
            note=asset.note,
            source_path=asset.source_path,
            output_file_path=output_file_path,
            action=action,
        )
        report_record_progress(
            args,
            phase="Validating",
            kind="asset patch",
            current=current,
            total=total,
            file_path=asset.file_path,
            index=asset.index,
        )
    return checks


def verify_post_asset_patches(
    manifest_dir: Path,
    patches: list[PostAssetPatch],
    asset_checks: list[dict[str, Any]],
    args: argparse.Namespace,
    process_log: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    selected_assets: dict[str, dict[str, Any]] = {}
    for check in asset_checks:
        output_file_path = str(check.get("output_file_path") or check["file_path"])
        # Asset patches are applied in manifest order, so the last active record
        # for an output path is the payload that the post-asset phase will see.
        selected_assets[canonical_rel_path_key(output_file_path)] = check

    checks: list[dict[str, Any]] = []
    total = len(patches)
    for current, patch in enumerate(patches, start=1):
        try:
            selected_asset = selected_assets.get(canonical_rel_path_key(patch.file_path))
            if selected_asset is None:
                raise PatchError(
                    f"Post-asset patch #{patch.index} has no active asset payload for {patch.file_path}."
                )
            selected_sha256 = str(selected_asset["source_sha256"]).lower()
            matching_variants = [
                variant for variant in patch.variants if variant.asset_sha256 == selected_sha256
            ]
            if not matching_variants:
                raise PatchError(
                    f"Post-asset patch #{patch.index} has no variant for selected asset SHA-256 "
                    f"{selected_sha256} ({patch.file_path})."
                )
            if len(matching_variants) != 1:
                raise PatchError(
                    f"Post-asset patch #{patch.index} has {len(matching_variants)} ambiguous variants for "
                    f"selected asset SHA-256 {selected_sha256} ({patch.file_path})."
                )
            variant = matching_variants[0]
            source_path = str(selected_asset["source_path"])
            source = resolve_under_manifest_dir(manifest_dir, source_path)
            if not source.is_file():
                raise PatchError(f"Selected asset source file does not exist: {source_path}")
            try:
                source_data = source.read_bytes()
            except OSError as exc:
                raise PatchError(f"Could not read selected asset source {source_path}: {exc}") from exc
            source_sha256 = hashlib.sha256(source_data).hexdigest()
            if source_sha256 != selected_sha256:
                raise PatchError(
                    f"Selected asset source SHA-256 changed for {source_path}: "
                    f"expected {selected_sha256}, got {source_sha256}"
                )
            end = variant.offset + len(variant.expected)
            if end > len(source_data):
                raise PatchError(
                    f"Post-asset patch #{patch.index} variant #{variant.index} runs past the end of "
                    f"selected asset {source_path}."
                )
            actual = source_data[variant.offset:end]
            if actual != variant.expected:
                raise PatchError(
                    f"Post-asset patch #{patch.index} expected asset bytes do not match {source_path} "
                    f"at 0x{variant.offset:x}: expected {variant.expected.hex(' ')}, got {actual.hex(' ')}"
                )
            for prior in checks:
                if canonical_rel_path_key(str(prior["file_path"])) != canonical_rel_path_key(patch.file_path):
                    continue
                prior_end = int(prior["offset"]) + len(prior["expected"])
                if variant.offset < prior_end and int(prior["offset"]) < end:
                    raise PatchError(
                        f"Post-asset patch #{patch.index} overlaps post-asset patch #{prior['index']} "
                        f"for {patch.file_path}."
                    )
        except PatchError as exc:
            log_process_event(
                process_log,
                phase="validate",
                kind="post_asset_patch",
                status="error",
                index=patch.index,
                file_path=patch.file_path,
                note=patch.note,
                error=str(exc),
            )
            report_record_progress(
                args,
                phase="Validating",
                kind="post-asset patch",
                current=current,
                total=total,
                file_path=patch.file_path,
                index=patch.index,
                status="error",
            )
            raise

        note = variant.note or patch.note
        replacement = variant.replacement
        if patch.slider_setting is not None:
            replacement = difficulty_sliders.word_bytes(
                difficulty_sliders.NEVER_FAILS_TENTHS if patch.never_fails
                else slider_tenths_for(args, patch.slider_setting))
        check = {
            "index": patch.index,
            "variant_index": variant.index,
            "file_path": patch.file_path,
            "asset_patch_index": int(selected_asset["index"]),
            "source_path": source_path,
            "asset_sha256": selected_sha256,
            "offset": variant.offset,
            "expected": variant.expected,
            "replacement": replacement,
            "requires": list(patch.requires),
            "note": note,
            "slider": patch.slider_setting,
        }
        checks.append(check)
        log_process_event(
            process_log,
            phase="validate",
            kind="post_asset_patch",
            status="success",
            index=patch.index,
            file_path=patch.file_path,
            note=note,
            variant_index=variant.index,
            asset_patch_index=int(selected_asset["index"]),
            source_path=source_path,
            asset_sha256=selected_sha256,
            offset=f"0x{variant.offset:x}",
            expected=variant.expected.hex(),
            replacement=replacement.hex(),
        )
        report_record_progress(
            args,
            phase="Validating",
            kind="post-asset patch",
            current=current,
            total=total,
            file_path=patch.file_path,
            index=patch.index,
        )
    return checks


def apply_asset_patches(
    output_dir: Path,
    manifest_dir: Path,
    asset_checks: list[dict[str, Any]],
    args: argparse.Namespace,
    process_log: list[dict[str, Any]],
) -> None:
    total = len(asset_checks)
    for current, check in enumerate(asset_checks, start=1):
        file_path = str(check["file_path"])
        output_file_path = str(check.get("output_file_path") or file_path)
        index = int(check["index"])
        if check["action"] in {"remove", "remove_missing"}:
            target = resolve_under_game_dir(output_dir, output_file_path)
            if check["action"] == "remove_missing":
                log_process_event(
                    process_log,
                    phase="apply",
                    kind="asset_patch",
                    status="skipped",
                    index=index,
                    file_path=file_path,
                    note=str(check.get("note") or ""),
                    output_file_path=output_file_path,
                    action="remove_missing",
                )
                report_record_progress(
                    args,
                    phase="Applying",
                    kind="asset patch",
                    current=current,
                    total=total,
                    file_path=output_file_path,
                    index=index,
                    status="skipped",
                )
                continue
            try:
                if not target.is_file():
                    raise PatchError(f"Removal target disappeared before apply: {output_file_path}")
                actual_sha = sha256_file(target)
                # Validation authenticated the bytes it saw (the record's own
                # source or another hash this manifest writes to the path);
                # refuse only if they changed since.
                validated_sha = str(check.get("target_sha256") or check["source_sha256"])
                if actual_sha != validated_sha:
                    raise PatchError(
                        f"Refusing removal of {output_file_path}: target SHA-256 changed "
                        f"from {validated_sha} to {actual_sha}."
                    )
                make_writable(target)
                target.unlink()
            except OSError as exc:
                raise PatchError(f"Could not remove disabled asset {output_file_path}: {exc}") from exc
            log_process_event(
                process_log,
                phase="apply",
                kind="asset_patch",
                status="success",
                index=index,
                file_path=file_path,
                note=str(check.get("note") or ""),
                output_file_path=output_file_path,
                action="remove",
            )
            report_record_progress(
                args,
                phase="Applying",
                kind="asset patch",
                current=current,
                total=total,
                file_path=output_file_path,
                index=index,
            )
            continue
        if check["action"] == "kept":
            log_process_event(
                process_log,
                phase="apply",
                kind="asset_patch",
                status="skipped",
                index=index,
                file_path=file_path,
                note=str(check.get("note") or ""),
                output_file_path=output_file_path,
                action="kept",
            )
            report_record_progress(
                args,
                phase="Applying",
                kind="asset patch",
                current=current,
                total=total,
                file_path=output_file_path,
                index=index,
                status="skipped",
            )
            continue
        if check["action"] == "up_to_date":
            source = resolve_under_manifest_dir(manifest_dir, str(check["source_path"]))
            target = resolve_under_game_dir(output_dir, output_file_path)
            if target.is_file() and sha256_file(target) == str(check["source_sha256"]):
                log_process_event(
                    process_log,
                    phase="apply",
                    kind="asset_patch",
                    status="skipped",
                    index=index,
                    file_path=file_path,
                    note=str(check.get("note") or ""),
                    source_path=str(check["source_path"]),
                    output_file_path=output_file_path,
                    action="up_to_date",
                )
                report_record_progress(
                    args,
                    phase="Applying",
                    kind="asset patch",
                    current=current,
                    total=total,
                    file_path=output_file_path,
                    index=index,
                    status="skipped",
                )
                continue
            check["action"] = "create" if not target.exists() else "replace"
            log_process_event(
                process_log,
                phase="apply",
                kind="asset_patch",
                status="info",
                index=index,
                file_path=file_path,
                note=str(check.get("note") or ""),
                source_path=str(check["source_path"]),
                output_file_path=output_file_path,
                action="up_to_date_recheck_failed",
            )
        source = resolve_under_manifest_dir(manifest_dir, str(check["source_path"]))
        target = resolve_under_game_dir(output_dir, output_file_path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".vf2patch.tmp")
            if temp.is_symlink():
                raise PatchError(f"Temporary patch path must not be a symlink: {temp}")
            shutil.copy2(source, temp)
            make_writable(temp)
            make_writable(target)
            temp.replace(target)
        except OSError as exc:
            log_process_event(
                process_log,
                phase="apply",
                kind="asset_patch",
                status="error",
                index=index,
                file_path=file_path,
                note=str(check.get("note") or ""),
                source_path=str(check["source_path"]),
                output_file_path=output_file_path,
                action=str(check["action"]),
                error=str(exc),
            )
            report_record_progress(
                args,
                phase="Applying",
                kind="asset patch",
                current=current,
                total=total,
                file_path=output_file_path,
                index=index,
                status="error",
            )
            raise PatchError(f"Could not apply asset patch #{index} to {output_file_path}: {exc}") from exc
        log_process_event(
            process_log,
            phase="apply",
            kind="asset_patch",
            status="success",
            index=index,
            file_path=file_path,
            note=str(check.get("note") or ""),
            source_path=str(check["source_path"]),
            output_file_path=output_file_path,
            action=str(check["action"]),
        )
        report_record_progress(
            args,
            phase="Applying",
            kind="asset patch",
            current=current,
            total=total,
            file_path=output_file_path,
            index=index,
        )


def report_post_asset_apply_error(
    checks: list[dict[str, Any]],
    message: str,
    args: argparse.Namespace,
    process_log: list[dict[str, Any]],
    *,
    completed: int,
    total: int,
) -> None:
    for relative_index, check in enumerate(checks, start=1):
        file_path = str(check["file_path"])
        index = int(check["index"])
        log_process_event(
            process_log,
            phase="apply",
            kind="post_asset_patch",
            status="error",
            index=index,
            file_path=file_path,
            note=str(check.get("note") or ""),
            variant_index=int(check["variant_index"]),
            asset_patch_index=int(check["asset_patch_index"]),
            asset_sha256=str(check["asset_sha256"]),
            offset=f"0x{int(check['offset']):x}",
            error=message,
        )
        report_record_progress(
            args,
            phase="Applying",
            kind="post-asset patch",
            current=min(completed + relative_index, total),
            total=total,
            file_path=file_path,
            index=index,
            status="error",
        )


def rebase_post_asset_checks_to_output(
    output_dir: Path,
    manifest_dir: Path,
    post_asset_checks: list[dict[str, Any]],
) -> None:
    """Rebase executable offsets after a PE resource rewrite.

    Stock-icon preservation can rebuild the PE resource section and shift the
    raw offsets of every later section.  Post-asset records are authored
    against the linked payload EXE, so preserve their section-relative offset
    while selecting the corresponding section in the output EXE.  The source
    payload was already hash/byte validated before this output-only mutation;
    after rebasing, the current output hash is the integrity check used by the
    final write.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    for check in post_asset_checks:
        grouped.setdefault(str(check["file_path"]).lower(), []).append(check)
    for checks in grouped.values():
        first = checks[0]
        source = resolve_under_manifest_dir(manifest_dir, str(first["source_path"]))
        target = resolve_under_game_dir(output_dir, str(first["file_path"]))
        source_structure = pe_structure_fingerprint(source)
        target_structure = pe_structure_fingerprint(target)
        if source_structure is None or target_structure is None:
            current_sha = sha256_file(target)
            for check in checks:
                check["source_asset_sha256"] = check["asset_sha256"]
                check["asset_sha256"] = current_sha
            continue
        source_sections = source_structure.get("sections", [])
        target_sections = target_structure.get("sections", [])
        target_by_name = {str(section.get("name")): section for section in target_sections}
        for check in checks:
            old_offset = int(check["offset"])
            source_section = next(
                (
                    section
                    for section in source_sections
                    if int(str(section.get("raw_data_pointer", "0")), 0)
                    <= old_offset
                    < int(str(section.get("raw_data_pointer", "0")), 0)
                    + int(str(section.get("raw_data_size", "0")), 0)
                ),
                None,
            )
            if source_section is None:
                raise PatchError(
                    f"Post-asset patch #{check['index']} offset 0x{old_offset:x} "
                    f"is outside every source PE section in {source.name}."
                )
            target_section = target_by_name.get(str(source_section.get("name")))
            if target_section is None:
                raise PatchError(
                    f"Post-asset patch #{check['index']} source section "
                    f"{source_section.get('name')} is missing from output {target.name}."
                )
            source_raw = int(str(source_section["raw_data_pointer"]), 0)
            target_raw = int(str(target_section["raw_data_pointer"]), 0)
            check["source_offset"] = old_offset
            check["offset"] = target_raw + (old_offset - source_raw)
        current_sha = sha256_file(target)
        for check in checks:
            check["source_asset_sha256"] = check["asset_sha256"]
            check["asset_sha256"] = current_sha


def apply_post_asset_patches(
    output_dir: Path,
    post_asset_checks: list[dict[str, Any]],
    args: argparse.Namespace,
    process_log: list[dict[str, Any]],
) -> None:
    grouped: dict[str, dict[str, Any]] = {}
    for check in post_asset_checks:
        file_path = str(check["file_path"])
        key = canonical_rel_path_key(file_path)
        group = grouped.setdefault(key, {"display_path": file_path, "checks": []})
        group["checks"].append(check)

    total = len(post_asset_checks)
    current = 0
    for group in grouped.values():
        file_path = str(group["display_path"])
        checks = list(group["checks"])
        try:
            target = resolve_under_game_dir(output_dir, file_path)
        except PatchError as exc:
            report_post_asset_apply_error(checks, str(exc), args, process_log, completed=current, total=total)
            raise
        if not target.is_file():
            message = f"Post-asset patch target does not exist after asset copy: {file_path}"
            report_post_asset_apply_error(checks, message, args, process_log, completed=current, total=total)
            raise PatchError(message)
        selected_hashes = {str(check["asset_sha256"]) for check in checks}
        if len(selected_hashes) != 1:
            message = f"Post-asset patches selected conflicting asset payloads for {file_path}."
            report_post_asset_apply_error(checks, message, args, process_log, completed=current, total=total)
            raise PatchError(message)
        selected_sha256 = next(iter(selected_hashes))
        try:
            data = target.read_bytes()
        except OSError as exc:
            message = f"Could not read post-asset patch target {file_path}: {exc}"
            report_post_asset_apply_error(checks, message, args, process_log, completed=current, total=total)
            raise PatchError(message) from exc
        actual_sha256 = hashlib.sha256(data).hexdigest()
        if actual_sha256 != selected_sha256:
            message = (
                f"Post-asset patch target SHA-256 mismatch after asset copy for {file_path}: "
                f"expected selected asset {selected_sha256}, got {actual_sha256}"
            )
            report_post_asset_apply_error(checks, message, args, process_log, completed=current, total=total)
            raise PatchError(message)

        patched = bytearray(data)
        for check in checks:
            offset = int(check["offset"])
            expected = bytes(check["expected"])
            actual = bytes(patched[offset : offset + len(expected)])
            if actual != expected:
                message = (
                    f"Post-asset patch #{check['index']} expected bytes do not match {file_path} "
                    f"at 0x{offset:x}: expected {expected.hex(' ')}, got {actual.hex(' ')}"
                )
                report_post_asset_apply_error(checks, message, args, process_log, completed=current, total=total)
                raise PatchError(message)
            replacement = bytes(check["replacement"])
            patched[offset : offset + len(expected)] = replacement
        try:
            atomic_write(target, bytes(patched))
        except OSError as exc:
            message = f"Could not write post-asset patch target {file_path}: {exc}"
            report_post_asset_apply_error(checks, message, args, process_log, completed=current, total=total)
            raise PatchError(message) from exc

        for check in checks:
            current += 1
            offset = int(check["offset"])
            replacement = bytes(check["replacement"])
            log_process_event(
                process_log,
                phase="apply",
                kind="post_asset_patch",
                status="success",
                index=int(check["index"]),
                file_path=str(check["file_path"]),
                note=str(check.get("note") or ""),
                variant_index=int(check["variant_index"]),
                asset_patch_index=int(check["asset_patch_index"]),
                asset_sha256=selected_sha256,
                offset=f"0x{offset:x}",
                length=len(replacement),
            )
            report_record_progress(
                args,
                phase="Applying",
                kind="post-asset patch",
                current=current,
                total=total,
                file_path=str(check["file_path"]),
                index=int(check["index"]),
            )


def backup_slug(manifest_path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", manifest_path.stem).strip("._")
    if not stem:
        stem = "vf2_patch"
    return f"{_dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}_{stem}"


def create_backup(
    game_dir: Path,
    output_dir: Path,
    backup_dir: Path,
    grouped: dict[str, list[BytePatch]],
    asset_checks: list[dict[str, Any]],
    post_asset_checks: list[dict[str, Any]],
    manifest_path: Path,
    extra_output_paths: tuple[str, ...] = (),
) -> dict[str, Any]:
    """`extra_output_paths`: more files of the output folder to back up as they are (the held pictures' slots,
    record and copies, vf2_my_pictures.record_paths), so Restore puts back a complete state."""
    long_path(backup_dir).mkdir(parents=True, exist_ok=False)
    backup_targets: dict[str, bool] = {rel_path: True for rel_path in grouped}
    output_backup_paths: set[str] = set()
    if output_dir.resolve() != game_dir.resolve() and output_dir.is_dir():
        walk_root = long_path(output_dir)
        for existing in lp.rglob(walk_root, "*"):           # never into a link (vf2_long_paths.walk)
            if not existing.is_file():
                continue
            rel_path = str(existing.relative_to(walk_root)).replace("\\", "/")
            if rel_path == DEFAULT_BACKUP_ROOT or rel_path.startswith(DEFAULT_BACKUP_ROOT + "/"):
                continue
            backup_targets[rel_path] = True
            output_backup_paths.add(rel_path)
    for check in asset_checks:
        if check["action"] in {"up_to_date", "kept"}:
            continue
        output_file_path = str(check.get("output_file_path") or check["file_path"])
        if output_file_path == str(check["file_path"]) and output_dir.resolve() != game_dir.resolve():
            backup_targets.setdefault(output_file_path, bool(check.get("output_existed", False)))
            output_backup_paths.add(output_file_path)
        elif output_file_path == str(check["file_path"]):
            backup_targets.setdefault(str(check["file_path"]), bool(check["target_existed"]))
        else:
            backup_targets.setdefault(output_file_path, bool(check.get("output_existed", False)))
    post_asset_display_paths: dict[str, str] = {}
    for check in post_asset_checks:
        file_path = str(check["file_path"])
        post_asset_display_paths.setdefault(canonical_rel_path_key(file_path), file_path)
    for file_path in post_asset_display_paths.values():
        target = resolve_under_game_dir(output_dir, file_path)
        backup_targets[file_path] = target.is_file()
        output_backup_paths.add(file_path)
    for rel_path in extra_output_paths:
        if resolve_under_game_dir(output_dir, rel_path).is_file():
            backup_targets[rel_path] = True
            output_backup_paths.add(rel_path)
        else:
            # not there yet: recorded as absent, so a restore takes out what this run creates
            backup_targets.setdefault(rel_path, False)

    files = []
    for rel_path in sorted(backup_targets):
        source_root = output_dir if rel_path in output_backup_paths else game_dir
        source = resolve_under_game_dir(source_root, rel_path)
        existed = backup_targets[rel_path]
        row: dict[str, Any] = {"file_path": rel_path, "existed": existed}
        if existed:
            if not source.is_file():
                raise PatchError(f"Backup target file does not exist: {rel_path}")
            backup_rel = Path("files") / rel_path
            destination = resolve_under_backup_dir(backup_dir, str(backup_rel))
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            # A read-only source would otherwise leave a read-only backup copy
            # that a second row for the same file cannot overwrite.
            make_writable(destination)
            backup_sha = sha256_file(destination)
            source_sha = sha256_file(source)
            if backup_sha != source_sha:
                raise PatchError(
                    f"Backup verification failed for {rel_path}: "
                    f"source {source_sha}, backup {backup_sha}"
                )
            row.update(
                {
                    "backup_path": str(backup_rel).replace("\\", "/"),
                    "sha256": source_sha,
                    "size": source.stat().st_size,
                }
            )
        files.append(row)
    manifest = {
        "backup_created_utc": utc_now(),
        "game_dir": str(output_dir.resolve()),
        "source_game_dir": str(game_dir.resolve()),
        "source_manifest": str(manifest_path.resolve()),
        "files": files,
    }
    write_json(backup_dir / BACKUP_MANIFEST, manifest)
    return manifest


def apply_patches_to_data(data: bytes, patches: list[BytePatch]) -> bytes:
    patched = bytearray(data)
    for patch in patches:
        patched[patch.offset : patch.offset + len(patch.expected)] = patch.replacement
    return bytes(patched)


def atomic_write(path: Path, data: bytes) -> None:
    temp = path.with_name(path.name + ".vf2patch.tmp")
    if temp.is_symlink():
        raise PatchError(f"Temporary patch path must not be a symlink: {temp}")
    temp.write_bytes(data)
    make_writable(path)
    temp.replace(path)


def patch_summary(grouped: dict[str, list[BytePatch]]) -> list[dict[str, Any]]:
    rows = []
    for rel_path, patches in sorted(grouped.items()):
        for patch in patches:
            rows.append(
                {
                    "index": patch.index,
                    "file_path": rel_path,
                    "offset": f"0x{patch.offset:x}",
                    "length": len(patch.expected),
                    "expected_original_bytes": patch.expected.hex(" "),
                    "replacement_bytes": patch.replacement.hex(" "),
                    "requires": list(patch.requires),
                    "note": patch.note,
                }
            )
    return rows


def asset_summary(asset_checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "index": check["index"],
            "file_path": check["file_path"],
            "target_file_path": check.get("target_file_path", check["file_path"]),
            "output_file_path": check.get("output_file_path", check["file_path"]),
            "source_path": check["source_path"],
            "source_sha256": check["source_sha256"],
            "source_size": check["source_size"],
            "target_existed": check["target_existed"],
            "target_sha256": check["target_sha256"],
            "target_size": check["target_size"],
            "target_structure_matched": check.get("target_structure_matched", False),
            "output_existed": check.get("output_existed", check["target_existed"]),
            "output_sha256": check.get("output_sha256", check["target_sha256"]),
            "output_size": check.get("output_size", check["target_size"]),
            "action": check["action"],
            "remove_when_disabled": check.get("remove_when_disabled", False),
            "requires": check["requires"],
            "note": check["note"],
        }
        for check in asset_checks
    ]


def post_asset_patch_summary(post_asset_checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "index": int(check["index"]),
            "variant_index": int(check["variant_index"]),
            "file_path": str(check["file_path"]),
            "asset_patch_index": int(check["asset_patch_index"]),
            "source_path": str(check["source_path"]),
            "asset_sha256": str(check["asset_sha256"]),
            "offset": f"0x{int(check['offset']):x}",
            "expected_asset_bytes": bytes(check["expected"]).hex(" "),
            "replacement_bytes": bytes(check["replacement"]).hex(" "),
            "requires": list(check["requires"]),
            "note": str(check.get("note") or ""),
        }
        for check in post_asset_checks
    ]


def apply_manifest(args: argparse.Namespace) -> int:
    exe_path = resolve_path(args.exe) if getattr(args, "exe", None) else None
    requested_game_dir = resolve_path(args.game_dir) if args.game_dir else None
    requested_output_dir = resolve_path(args.output_dir) if getattr(args, "output_dir", None) else None
    game_dir = requested_game_dir
    reconfigure_output = False
    if exe_path is not None:
        if exe_path.suffix.lower() != ".exe":
            raise PatchError(f"--exe must point to a Virtual Families 2 executable, got {exe_path.name!r}.")
        if game_dir is not None and game_dir != resolve_path(exe_path.parent):
            raise PatchError("--game-dir and --exe disagree; use the EXE's parent folder or omit --game-dir.")
        if (
            game_dir is None
            and exe_path.name.lower() != DEFAULT_EXE_NAME.lower()
            and is_recognized_modded_output_dir(resolve_path(exe_path.parent))
        ):
            game_dir = resolve_path(exe_path.parent)
            reconfigure_output = True
        else:
            game_dir = resolve_path(exe_path.parent)
    if game_dir is None and requested_output_dir is not None:
        game_dir = requested_output_dir
        reconfigure_output = True
    if game_dir is None:
        raise PatchError("Either --game-dir, --exe, or --output-dir is required.")
    if reconfigure_output and requested_game_dir is not None:
        reconfigure_output = False
    setattr(args, "reconfigure_output", reconfigure_output)
    manifest_path = resolve_path(args.manifest)
    if not game_dir.is_dir():
        raise PatchError(f"Game directory does not exist: {game_dir}")
    process_log: list[dict[str, Any]] = []
    backup_dir = None
    backup_manifest = None
    settings: dict[str, PatchSetting] = {}
    enabled_settings: set[str] = set()
    held_pictures: dict[str, bytes] = {}   # the player's own pictures, held while patching (vf2_my_pictures)
    output_dir = None
    try:
        emit_progress(args, f"Loading manifest: {manifest_path}")
        manifest = read_json(manifest_path)
        output_dir = game_dir if reconfigure_output else resolve_apply_output_dir(args, game_dir, manifest)
        settings, enabled_settings = resolve_enabled_settings(manifest, args)
        picture_note = picture_size_off_note(args, manifest, settings, enabled_settings)
        if picture_note:
            emit_progress(args, picture_note)
        patches = manifest_patches(manifest, settings, enabled_settings)
        assets = manifest_asset_patches(manifest, settings, enabled_settings)
        post_asset_patches = manifest_post_asset_patches(manifest, settings, enabled_settings)
        restore_assets = manifest_asset_patches(manifest, settings, enabled_settings, restore_inactive=True) if reconfigure_output else []
        if reconfigure_output:
            assets, restore_assets = plan_reconfigure_assets(manifest, assets, restore_assets)
        all_assets = [
            *(asset for asset in [*assets, *restore_assets] if not asset.remove_when_disabled),
            *(asset for asset in [*assets, *restore_assets] if asset.remove_when_disabled),
        ]
        validate_asset_target_plan(all_assets)
        if reconfigure_output:
            verify_reconfigure_executable_identity(
                manifest,
                manifest_path.parent,
                output_dir,
                assets,
            )
        grouped = group_patches(patches)
        if reconfigure_output and grouped:
            raise PatchError("Output-only reconfiguration cannot apply byte patches without a vanilla game folder.")
        if not grouped and not all_assets and not post_asset_patches and output_dir.resolve() == game_dir.resolve():
            raise PatchError("No active patches remain enabled.")
        if output_dir.resolve() != game_dir.resolve() or reconfigure_output:
            held_pictures = _hold_my_pictures(args, output_dir, process_log)
        emit_progress(args, "Verifying target files...")
        if reconfigure_output:
            emit_progress(args, f"Reconfiguring existing modded output folder: {output_dir}")
            runtime_checks = verify_reconfigure_output_dir(output_dir, manifest)
            target_checks = []
            file_data = {}
        else:
            runtime_checks = verify_runtime_requirements(game_dir, manifest, settings, enabled_settings)
            target_checks = verify_target_files(game_dir, manifest, settings, enabled_settings)
            file_data = verify_patch_bytes(game_dir, grouped, args, process_log)
        asset_checks = verify_asset_patches(game_dir, output_dir, manifest_path.parent, all_assets, args, process_log)
        post_asset_checks = verify_post_asset_patches(
            manifest_path.parent,
            post_asset_patches,
            asset_checks,
            args,
            process_log,
        )
        preserve_stock_exe_icon = manifest_preserve_stock_exe_icon(manifest)
        captured_icon_resources: tuple[IconResource, ...] = ()
        icon_source: Path | None = None
        icon_asset_check: dict[str, Any] | None = None
        if preserve_stock_exe_icon:
            desired_exe_name = manifest_output_exe_name(manifest)
            if not desired_exe_name:
                raise PatchError(
                    "Manifest output preserve_stock_exe_icon requires a default_exe_name."
                )
            icon_asset_check = next(
                (
                    check
                    for check in asset_checks
                    if Path(str(check.get("output_file_path") or check["file_path"])).name.lower()
                    == desired_exe_name.lower()
                    and Path(str(check["file_path"])).suffix.lower() == ".exe"
                ),
                None,
            )
            # Skipping is only safe for a separate output folder, where
            # enforce_modded_exe_name renames the carried-over vanilla EXE.
            # In place it returns early, so no modded EXE would exist.
            if icon_asset_check is None and (
                output_dir.resolve() == game_dir.resolve()
                or any(
                    Path(str(check.get(field) or "")).suffix.lower() == ".exe"
                    for check in asset_checks
                    for field in ("file_path", "output_file_path")
                )
            ):
                raise PatchError(
                    "Manifest requests stock EXE icon preservation, but no active executable replacement "
                    f"writes {desired_exe_name}."
                )
            if icon_asset_check is None:
                # No executable replacement is selected (core_executable off),
                # so the output keeps the vanilla EXE, which already carries
                # the stock icon.  There is nothing to preserve.
                preserve_stock_exe_icon = False
                log_process_event(
                    process_log,
                    phase="validate",
                    kind="exe_icon_resources",
                    status="skipped",
                    output_file_path=desired_exe_name,
                    note="No executable replacement is active; the vanilla EXE keeps its own icon.",
                )
        if preserve_stock_exe_icon and icon_asset_check is not None:
            icon_source = resolve_under_game_dir(game_dir, str(icon_asset_check["target_file_path"]))
            emit_progress(args, f"Validating stock executable icon resources: {icon_source}")
            try:
                captured_icon_resources = read_executable_icon_resources(icon_source)
            except PatchError as exc:
                log_process_event(
                    process_log,
                    phase="validate",
                    kind="exe_icon_resources",
                    status="error",
                    source_path=str(icon_source),
                    output_file_path=desired_exe_name,
                    error=str(exc),
                )
                raise
            log_process_event(
                process_log,
                phase="validate",
                kind="exe_icon_resources",
                status="success",
                source_path=str(icon_source),
                output_file_path=desired_exe_name,
                icon_count=sum(
                    resource.resource_type == RT_ICON for resource in captured_icon_resources
                ),
                group_icon_count=sum(
                    resource.resource_type == RT_GROUP_ICON for resource in captured_icon_resources
                ),
            )

        if not reconfigure_output:
            # Before create_backup: with the default backup location the backup
            # itself would make an unrelated folder pass this check.
            check_output_dir_refresh_allowed(game_dir, output_dir)
        # Before any backup or write, and in a dry run too: every game file this run puts in the output
        # folder must stay short enough for the game to open.
        check_game_path_lengths(
            output_dir,
            planned_output_game_files(game_dir, output_dir, grouped, asset_checks, post_asset_checks, reconfigure_output,
                                      manifest_output_exe_name(manifest)),
        )
        kept_skin_tone_preference = read_skin_tone_preference(output_dir)
        kept_skin_tone_random = read_skin_tone_random(output_dir)
        kept_skin_tone_twins = read_skin_tone_twins(output_dir)
        skin_tone_twins_for(args)   # sliders out of range are refused before anything is written
        kept_sharp_picture_fit = read_sharp_picture_fit(output_dir)
        kept_sharp_picture_style = read_sharp_picture_style(output_dir)
        kept_sharp_picture_strength = read_sharp_picture_strength(output_dir)
        kept_sharp_picture_hd = read_sharp_picture_hd(output_dir)
        sharp_picture_fit_for(args)   # an unknown fit is refused before anything is written
        sharp_picture_style_for(args)   # and an unknown style
        sharp_picture_strength_for(args)   # and a Strength off the steps
        sharp_picture_hd_for(args)   # and an HD scale other than 0, 2 or 4
        kept_check_logs = read_check_logs(output_dir)
        check_logs_choice(args, kept_check_logs)   # an unknown choice is refused before anything is written
        kept_content_filters = read_content_filters(output_dir)
        content_filters_for(args, kept_content_filters)   # an unknown filter is refused before anything is written
        kept_replace_percent = read_more_events_replace_percent(output_dir)
        more_events_replace_percent_for(args, kept_replace_percent)   # refused before anything is written
        kept_natural = read_custom_events_natural(output_dir)
        custom_kinds = vf2_custom_stuff.setting_kinds(enabled_settings)
        kept_names = vf2_custom_stuff.planned_files(output_dir, kinds=custom_kinds) if custom_kinds else {}
        kept_save_folder = read_save_folder_choice(output_dir)
        kept_save_folder_logs = read_save_folder_logs(output_dir)
        if not args.dry_run:
            skip_copy_paths = {
                str(check.get("target_file_path") or check["file_path"])
                for check in asset_checks
                if str(check.get("output_file_path") or check["file_path"]) != str(check["file_path"])
            }
            desired_output_exe = manifest_output_exe_name(manifest)
            if desired_output_exe:
                # A vanilla folder that once had an in-place apply also holds a
                # modded EXE under the output name.  The output's modded EXE is
                # always written by the executable asset or renamed from the
                # vanilla EXE, so never carry that stale build over: with the
                # executable off, enforce_modded_exe_name would keep it and
                # delete the vanilla EXE.
                skip_copy_paths.update(
                    child.name
                    for child in game_dir.iterdir()
                    if child.is_file() and child.name.lower() == desired_output_exe.lower()
                )
            if args.backup_dir:
                # A folder that already exists gets a fresh per-run subfolder,
                # exactly as the default location does. The GUI's Browse dialog
                # can only return an existing folder, and create_backup refuses
                # to reuse one (mkdir exist_ok=False) so that no run overwrites
                # an earlier backup -- so a browsed Backup folder used to fail
                # every time, and a second run into the same new folder failed
                # too. A path that does not exist yet is still used as given.
                chosen_backup = resolve_path(args.backup_dir)
                backup_dir = (
                    chosen_backup / backup_slug(manifest_path)
                    if chosen_backup.is_dir()
                    else chosen_backup
                )
            else:
                backup_dir = output_dir / DEFAULT_BACKUP_ROOT / backup_slug(manifest_path)
            emit_progress(args, f"Creating backup: {backup_dir}")
            backup_manifest = create_backup(
                game_dir,
                output_dir,
                backup_dir,
                grouped,
                asset_checks,
                post_asset_checks,
                manifest_path,
                # the Preferred skin tone file, whether it is there or not, when this run may write or remove it,
                # so Restore Backup puts its state back
                extra_output_paths=(*_my_pictures_backup_paths(output_dir, held_pictures),
                                    *_skin_tone_preference_backup_paths(output_dir, enabled_settings),
                                    *_sharp_picture_backup_paths(output_dir, enabled_settings),
                                    *_check_logs_backup_paths(output_dir, enabled_settings),
                                    *_custom_events_backup_paths(output_dir, enabled_settings),
                                    *kept_names,
                                    save_folder_choice_path()),
            )
            vf2_custom_stuff.adopt_names([output_dir])      # before a rebuild clears the folder
            if not reconfigure_output:
                prepare_output_dir(game_dir, output_dir, skip_copy_paths, args)
            total_byte_patches = sum(len(patches_for_file) for patches_for_file in grouped.values())
            current_byte_patch = 0
            for rel_path, patches_for_file in grouped.items():
                target = resolve_under_game_dir(output_dir, rel_path)
                try:
                    atomic_write(target, apply_patches_to_data(file_data[rel_path], patches_for_file))
                except OSError as exc:
                    for patch in patches_for_file:
                        log_process_event(
                            process_log,
                            phase="apply",
                            kind="byte_patch",
                            status="error",
                            index=patch.index,
                            file_path=patch.file_path,
                            note=patch.note,
                            offset=f"0x{patch.offset:x}",
                            error=str(exc),
                        )
                    raise PatchError(f"Could not write patched file {rel_path}: {exc}") from exc
                for patch in patches_for_file:
                    current_byte_patch += 1
                    log_process_event(
                        process_log,
                        phase="apply",
                        kind="byte_patch",
                        status="success",
                        index=patch.index,
                        file_path=patch.file_path,
                        note=patch.note,
                        offset=f"0x{patch.offset:x}",
                        length=len(patch.replacement),
                    )
                    report_record_progress(
                        args,
                        phase="Applying",
                        kind="byte patch",
                        current=current_byte_patch,
                        total=total_byte_patches,
                        file_path=patch.file_path,
                        index=patch.index,
                    )
            apply_asset_patches(output_dir, manifest_path.parent, asset_checks, args, process_log)
            enforced_exe_name = enforce_modded_exe_name(game_dir, output_dir, manifest, process_log)
            if preserve_stock_exe_icon:
                if not enforced_exe_name:
                    raise PatchError("Could not resolve the generated modded EXE name for icon preservation.")
                icon_target = resolve_under_game_dir(output_dir, enforced_exe_name)
                emit_progress(args, f"Preserving stock executable icon resources: {icon_target}")
                try:
                    write_executable_icon_resources_atomic(icon_target, captured_icon_resources)
                except PatchError as exc:
                    log_process_event(
                        process_log,
                        phase="apply",
                        kind="exe_icon_resources",
                        status="error",
                        source_path=str(icon_source) if icon_source else None,
                        output_file_path=enforced_exe_name,
                        error=str(exc),
                    )
                    raise
                log_process_event(
                    process_log,
                    phase="apply",
                    kind="exe_icon_resources",
                    status="success",
                    source_path=str(icon_source) if icon_source else None,
                    output_file_path=enforced_exe_name,
                    icon_count=sum(
                        resource.resource_type == RT_ICON for resource in captured_icon_resources
                    ),
                    group_icon_count=sum(
                        resource.resource_type == RT_GROUP_ICON for resource in captured_icon_resources
                    ),
                )
            rebase_post_asset_checks_to_output(
                output_dir,
                manifest_path.parent,
                post_asset_checks,
            )
            apply_post_asset_patches(output_dir, post_asset_checks, args, process_log)
            if (enforced_exe_name and "core_executable" in enabled_settings
                    and resolve_under_game_dir(output_dir, enforced_exe_name).is_file()):
                changed = allow_4gb_memory(resolve_under_game_dir(output_dir, enforced_exe_name))
                log_process_event(process_log, phase="apply", kind="4gb_memory", status="success",
                                  output_file_path=enforced_exe_name, changed=changed)
            write_skin_tone_preference(args, output_dir, enabled_settings, process_log, kept_skin_tone_preference)
            write_skin_tone_random(args, output_dir, enabled_settings, process_log, kept_skin_tone_random)
            write_skin_tone_twins(args, output_dir, enabled_settings, process_log, kept_skin_tone_twins)
            write_sharp_picture_fit(args, output_dir, enabled_settings, process_log, kept_sharp_picture_fit,
                                    kept_sharp_picture_style, kept_sharp_picture_strength, kept_sharp_picture_hd,
                                    emit=lambda line: emit_progress(args, line))
            write_check_logs(args, output_dir, enabled_settings, process_log, kept_check_logs)
            write_custom_events(args, output_dir, enabled_settings, process_log, kept_content_filters,
                                kept_replace_percent, kept_natural)
            for rel_path, data in kept_names.items():           # the player's own names (Custom Stuff)
                target = resolve_under_game_dir(output_dir, rel_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(target, data)
                log_process_event(process_log, phase="apply", kind="custom_stuff", status="success",
                                  output_file_path=rel_path)
        else:
            enforced_exe_name = manifest_output_exe_name(manifest)

        patched_files = []
        for rel_path in sorted(grouped):
            output_rel_path = (
                enforced_exe_name
                if enforced_exe_name and Path(rel_path).name.lower() == DEFAULT_EXE_NAME.lower()
                else rel_path
            )
            target = resolve_under_game_dir(game_dir if args.dry_run else output_dir, output_rel_path)
            patched_files.append(
                {
                    "file_path": rel_path,
                    "output_file_path": output_rel_path,
                    "sha256": sha256_file(target) if not args.dry_run else None,
                    "size": target.stat().st_size if not args.dry_run else len(file_data[rel_path]),
                }
            )

        asset_files = []
        for check in asset_checks:
            output_file_path = str(check.get("output_file_path") or check["file_path"])
            output_target = resolve_under_game_dir(output_dir, output_file_path)
            asset_files.append(
                {
                    "file_path": check["file_path"],
                    "output_file_path": output_file_path,
                    "action": check["action"],
                    "sha256": sha256_file(output_target) if not args.dry_run and output_target.is_file() else None,
                    "size": output_target.stat().st_size if not args.dry_run and output_target.is_file() else check["source_size"],
                }
            )

        if not args.dry_run:
            _return_my_pictures(args, output_dir, held_pictures, process_log)
            held_pictures = {}
        modded_exe_name = next(
            (
                Path(str(row["output_file_path"])).name
                for row in asset_files
                if Path(str(row["output_file_path"])).suffix.lower() == ".exe"
            ),
            enforced_exe_name or DEFAULT_EXE_NAME,
        )
        if not args.dry_run:
            keep_save_folder_choice(output_dir, kept_save_folder, process_log)
            keep_save_folder_logs(output_dir, kept_save_folder_logs, process_log)
        # Where this copy's game saves (vf2_save_folder): the root its kept choice names, else the Documents folder
        # Windows reports (it may be redirected, to OneDrive say), + LDW + the exe's name cut at its FIRST dot, as the
        # game's own MakePath builds it.
        save_folder_name = manifest_output_save_folder_name(manifest, modded_exe_name)
        kept_root = (save_folder_resolver.parse_choice(kept_save_folder).root
                     if kept_save_folder is not None else None)
        save_root = kept_root or save_folder_resolver.documents_folder()
        save_dir = (save_root / save_folder_resolver.LDW / save_folder_resolver.exe_stem(modded_exe_name)
                    if save_root is not None else "")
        # Report what took effect, not what was ticked: a setting whose every
        # record needs an unticked prerequisite changed nothing.
        settings_report = effective_settings_report(manifest, settings, enabled_settings)
        log = {
            "action": "apply",
            "dry_run": bool(args.dry_run),
            "status": "success",
            "timestamp_utc": utc_now(),
            "mode": "existing_modded_output" if reconfigure_output else "vanilla_to_modded_output",
            "game_dir": str(game_dir),
            "output_dir": str(output_dir),
            "modded_exe_name": modded_exe_name,
            "modded_save_folder_name": save_folder_name,
            "modded_save_dir": str(save_dir),
            "manifest": str(manifest_path),
            "manifest_name": manifest.get("name"),
            "settings": settings_log(settings, enabled_settings, settings_report),
            "slider_multipliers": slider_choices_report(args, enabled_settings),
            "target_checks": target_checks,
            "runtime_checks": runtime_checks,
            "backup_dir": None if backup_dir is None else str(backup_dir),
            "backup_manifest": backup_manifest,
            "patches": patch_summary(grouped),
            "asset_patches": asset_summary(asset_checks),
            "post_asset_patches": post_asset_patch_summary(post_asset_checks),
            "patched_files": patched_files,
            "asset_files": asset_files,
            "process_log": process_log,
        }
        if args.log:
            log_path = resolve_path(args.log)
        elif backup_dir:
            log_path = backup_dir / "patch_log.json"
        else:
            log_path = manifest_path.with_name("patch_dry_run_log.json")
        write_json(log_path, log)
        setattr(args, "last_apply_log_path", str(log_path))
        setattr(
            args,
            "last_apply_summary",
            {
                "log_path": str(log_path),
                "game_dir": str(game_dir),
                "output_dir": str(output_dir),
                "mode": "existing_modded_output" if reconfigure_output else "vanilla_to_modded_output",
                "modded_exe_name": modded_exe_name,
                "modded_save_folder_name": save_folder_name,
                "modded_save_dir": str(save_dir),
                "enabled_settings": sorted(enabled_settings),
                "settings": settings_log(settings, enabled_settings, settings_report),
                "slider_multipliers": slider_choices_report(args, enabled_settings),
                "patched_files": patched_files,
                "asset_files": asset_files,
                "dry_run": bool(args.dry_run),
            },
        )

        if settings:
            effective = settings_report["enabled"]
            inactive = settings_report["inactive"]
            print("Enabled settings: " + (", ".join(sorted(effective)) if effective else "(none)"))
            disabled_settings = sorted(set(settings) - effective - set(inactive))
            print("Disabled settings: " + (", ".join(disabled_settings) if disabled_settings else "(none)"))
            informational = settings_report["informational"]
            if informational:
                print(
                    "Always-on settings (cannot be switched off separately): "
                    + ", ".join(sorted(informational))
                )
            if inactive:
                print(
                    "Selected but inactive settings: "
                    + "; ".join(f"{setting_id} ({reason})" for setting_id, reason in sorted(inactive.items()))
                )
        print(
            f"Validated {len(patches)} active byte patch record(s) across {len(grouped)} file(s) "
            f"and {len(all_assets)} active/restore asset patch record(s)."
        )
        print(f"Validated {len(assets)} active asset patch record(s).")
        print(f"Validated {len(post_asset_patches)} active post-asset patch record(s).")
        if restore_assets:
            print(f"Validated {len(restore_assets)} restore asset patch record(s).")
        if args.dry_run:
            print(f"Dry run complete. Log: {log_path}")
        else:
            print(f"Patched files successfully. Modded folder: {output_dir}")
            print(f"Backup: {backup_dir}")
            print(f"Patch log: {log_path}")
        return 0
    except (PatchError, OSError) as exc:
        # An OSError (read-only or locked file, full disk, missing permission)
        # is as much a failed apply as a PatchError: it must leave a failure
        # log and reach the CLI and GUI as a clean error, not a traceback.
        if held_pictures and not args.dry_run:
            # The patch did not finish: the player's own pictures go back in, as they were.
            try:
                _return_my_pictures(args, output_dir, held_pictures, process_log)
            except Exception:  # noqa: BLE001 -- they stay in the patcher's My Pictures; the tab installs them again
                pass
        if args.log:
            failure_log_path = resolve_path(args.log)
        elif backup_dir:
            failure_log_path = backup_dir / "patch_error_log.json"
        else:
            failure_log_path = manifest_path.with_name("patch_error_log.json")
        error_text = str(exc) if isinstance(exc, PatchError) else f"File operation failed: {exc}"
        failure_log = {
            "action": "apply",
            "dry_run": bool(args.dry_run),
            "status": "failure",
            "timestamp_utc": utc_now(),
            "game_dir": str(game_dir),
            "manifest": str(manifest_path),
            "backup_dir": None if backup_dir is None else str(backup_dir),
            "settings": settings_log(settings, enabled_settings) if settings else None,
            "error": error_text,
            "process_log": process_log,
        }
        try:
            write_json(failure_log_path, failure_log)
            emit_progress(args, f"Patch failed. Failure log: {failure_log_path}")
        except OSError as log_exc:
            emit_progress(args, f"Patch failed. Could not write failure log {failure_log_path}: {log_exc}")
        if settings:
            disabled_settings = sorted(set(settings) - enabled_settings)
            emit_progress(args, "Enabled settings: " + (", ".join(sorted(enabled_settings)) if enabled_settings else "(none)"))
            emit_progress(args, "Disabled settings: " + (", ".join(disabled_settings) if disabled_settings else "(none)"))
        if isinstance(exc, PatchError):
            raise
        raise PatchError(error_text) from exc
    finally:
        _DRY_RUN_VIEW.clear()


def _hold_my_pictures(args: argparse.Namespace, output_dir: Path,
                      process_log: list[dict[str, Any]]) -> dict[str, bytes]:
    """Before the folder is checked: the game's own pictures go back where the Picture Maker's My pictures tab put
    the player's (vf2_my_pictures), so every file checked is exactly what the patcher wrote. Returns those slots
    (none in a dry run, which changes nothing)."""
    import vf2_my_pictures
    _DRY_RUN_VIEW.clear()
    if args.dry_run:
        # Read only: the checks see the originals under the player's pictures, as a real run would.
        _DRY_RUN_VIEW.update({_view_key(Path(p)): data for p, data in vf2_my_pictures.dry_run_view(output_dir).items()})
    held = vf2_my_pictures.hold_for_patching(output_dir, bool(args.dry_run))
    if held:
        log_process_event(process_log, phase="apply", kind="my_pictures", status="success", action="put_back",
                          file_count=len(held))
        emit_progress(args, f"Put the game's pictures back under your {len(held)} picture(s) for now.")
    return held


def _my_pictures_backup_paths(output_dir: Path, held: dict[str, bytes]) -> tuple[str, ...]:
    """The held pictures' slots, record and Originals copies, for the run's backup."""
    if not held:
        return ()
    import vf2_my_pictures
    return tuple(vf2_my_pictures.record_paths(output_dir, list(held)))


def _return_my_pictures(args: argparse.Namespace, output_dir: Path | None, held: dict[str, bytes],
                        process_log: list[dict[str, Any]]) -> None:
    """After patching: the player's own pictures go back into the same slots."""
    if not held:
        return
    import vf2_my_pictures
    library = getattr(args, "my_pictures_dir", None)
    result = vf2_my_pictures.after_patching(output_dir, held, Path(library) if library else None)
    for rel in result.done:
        log_process_event(process_log, phase="apply", kind="my_pictures", status="success", action="installed",
                          file_path=rel)
    for rel, why in result.skipped:
        log_process_event(process_log, phase="apply", kind="my_pictures", status="skipped", file_path=rel,
                          note=why)
        emit_progress(args, f"Your picture for {rel} was not put back in: {why}")
    emit_progress(args, f"Put your own picture(s) back in: {len(result.done)}.")


def list_manifest_settings(args: argparse.Namespace) -> int:
    manifest_path = resolve_path(args.manifest)
    manifest = read_json(manifest_path)
    settings = manifest_settings(manifest)
    if args.json:
        write_json(
            Path(args.json),
            {
                "manifest": str(manifest_path),
                "settings": settings_log(
                    settings,
                    {setting_id for setting_id, row in settings.items() if row.default and not row.blocked},
                ),
            },
        )
        print(f"Settings JSON written: {resolve_path(args.json)}")
        return 0
    if not settings:
        print("This manifest does not declare toggleable settings.")
        return 0
    for setting in settings.values():
        if setting.blocked:
            state = f"BLOCKED - {setting.readiness_reason}"
        else:
            state = "default on" if setting.default else "default off"
        line = f"{setting.id} [{state}] - {setting.label}"
        if setting.description:
            line += f": {setting.description}"
        print(line)
    return 0


def restore_backup(args: argparse.Namespace) -> int:
    backup_dir = resolve_path(args.backup_dir)
    backup_manifest_path = backup_dir / BACKUP_MANIFEST
    if not backup_manifest_path.is_file():
        raise PatchError(f"Backup manifest not found: {backup_manifest_path}")
    backup_manifest = read_json(backup_manifest_path)
    recorded = backup_manifest.get("game_dir")
    recorded_dir = Path(str(recorded)).resolve() if recorded else None
    if args.game_dir:
        game_dir = resolve_path(args.game_dir)
        # A backup holds the files of the folder it was taken from, and its
        # "existed": false rows mean "delete this path". Restoring it anywhere
        # else writes that folder's files over the destination and deletes
        # destination files it never recorded -- e.g. a modded-output backup
        # restored into the vanilla install. Only an explicit force allows it.
        if (
            recorded_dir is not None
            and os.path.normcase(str(game_dir)) != os.path.normcase(str(recorded_dir))
            and not getattr(args, "force_game_dir", False)
        ):
            raise PatchError(
                "This backup was taken from a different folder and would overwrite or delete files "
                f"in {game_dir}. It belongs to: {recorded_dir}. Omit the destination to restore it there, "
                "or pass --force-game-dir to restore it elsewhere anyway."
            )
    elif recorded_dir is not None:
        game_dir = recorded_dir
    else:
        raise PatchError("Backup manifest does not record the folder it was taken from; pass --game-dir.")
    if not game_dir.is_dir():
        raise PatchError(f"Game directory does not exist: {game_dir}")

    rows = backup_manifest.get("files", [])
    if not isinstance(rows, list):
        raise PatchError("Backup manifest files must be an array.")

    validated_rows = []
    for raw in rows:
        if not isinstance(raw, dict):
            raise PatchError("Backup manifest contains an invalid file row.")
        rel_path = normalize_rel_path(raw.get("file_path"), "backup file path")
        target = resolve_under_game_dir(game_dir, rel_path)
        if raw.get("existed", True):
            backup_rel = normalize_rel_path(raw.get("backup_path"), "backup path")
            source = resolve_under_backup_dir(backup_dir, backup_rel)
            if not source.is_file():
                raise PatchError(f"Backed-up file is missing: {source}")
            data = source.read_bytes()
            actual_sha = hashlib.sha256(data).hexdigest()
            expected_sha = normalize_sha256(
                raw.get("sha256"),
                f"backup file {rel_path} sha256",
                required=True,
            )
            if actual_sha != expected_sha:
                raise PatchError(
                    f"Backup SHA-256 mismatch for {rel_path}: expected {expected_sha}, got {actual_sha}"
                )
            expected_size = raw.get("size")
            if expected_size is not None and len(data) != parse_int(expected_size, f"backup file {rel_path} size"):
                raise PatchError(
                    f"Backup size mismatch for {rel_path}: expected {expected_size}, got {len(data)}"
                )
            validated_rows.append((rel_path, target, True, data))
        else:
            if target.exists():
                if not target.is_file():
                    raise PatchError(f"Restore target is not a regular file: {rel_path}")
            validated_rows.append((rel_path, target, False, None))

    restored = []
    for rel_path, target, existed, data in validated_rows:
        if existed:
            target.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(target, data)
            restored.append({"file_path": rel_path, "sha256": sha256_file(target), "size": target.stat().st_size})
        else:
            removed = False
            if target.exists():
                make_writable(target)
                target.unlink()
                removed = True
            restored.append({"file_path": rel_path, "removed": removed, "existed": False})

    log = {
        "action": "restore",
        "status": "success",
        "timestamp_utc": utc_now(),
        "game_dir": str(game_dir),
        "backup_dir": str(backup_dir),
        "restored_files": restored,
    }
    log_path = resolve_path(args.log) if args.log else backup_dir / "restore_log.json"
    write_json(log_path, log)
    print(f"Restored {len(restored)} file(s).")
    print(f"Restore log: {log_path}")
    return 0


def _replace_percent_argument(text: str) -> int:
    """An argparse type for More Events' replacement chance: a whole percent 0 to 100 in steps of 5 ("50", "50%")."""
    cleaned = str(text).strip().rstrip("%").strip()
    if not cleaned.isdigit() or int(cleaned) > 100 or int(cleaned) % 5:
        raise argparse.ArgumentTypeError(f"must be 0 to 100 in steps of 5, not {text!r}")
    return int(cleaned)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline VF2 JSON patch manifest applier.")
    sub = parser.add_subparsers(dest="command", required=True)

    apply_cmd = sub.add_parser("apply", help="Validate and apply a JSON patch manifest.")
    apply_cmd.add_argument("--game-dir", help="Path to the user-provided vanilla VF2 game directory. Omit only when reconfiguring an existing modded --output-dir.")
    apply_cmd.add_argument("--exe", help=f"Path to {DEFAULT_EXE_NAME}; the game directory is inferred from its parent.")
    apply_cmd.add_argument("--manifest", required=True, help="Path to the JSON patch manifest.")
    apply_cmd.add_argument("--output-dir", help="Optional modded game output folder. Defaults to the manifest output folder when a vanilla game folder is supplied. If --game-dir is omitted, this must be an existing modded folder to reconfigure.")
    apply_cmd.add_argument("--output-parent-dir", help="Optional parent folder for the manifest-named modded output folder. Ignored when --output-dir is supplied.")
    apply_cmd.add_argument("--backup-dir", help="Backup output directory. A folder that already exists receives a new per-run subfolder; a new path is used as given. Defaults to a per-run folder under .vf2_patch_backups in the output folder.")
    apply_cmd.add_argument("--log", help="Patch log JSON path. Defaults inside the backup directory.")
    apply_cmd.add_argument("--dry-run", action="store_true", help="Validate only; do not back up or modify files.")
    apply_cmd.add_argument("--enable", action="append", help="Enable a manifest setting. Repeat or comma-separate IDs.")
    apply_cmd.add_argument("--disable", action="append", help="Disable a manifest setting. Repeat or comma-separate IDs.")
    apply_cmd.add_argument("--enable-all", action="store_true", help="Enable all manifest-declared settings before patching, except Experimental ones (name those with --enable).")
    apply_cmd.add_argument(
        "--final-playtest-all-enabled",
        action="store_true",
        help=(
            "Enable every setting in an explicit final_playtest_all_enabled manifest profile, "
            "including rows that are normally readiness-blocked."
        ),
    )
    apply_cmd.add_argument("--disable-all", action="store_true", help="Disable all manifest-declared settings before patching.")
    for slider in difficulty_sliders.SLIDERS:
        span = ("a whole percent from 1 to 11 (10, the game's own rate, when omitted)" if slider.percent
                else "0.1 to 10 in steps of 0.1 (1, the normal game, when omitted)")
        apply_cmd.add_argument(
            slider.cli_option,
            dest=slider.settings_key,
            type=float,
            help=f"{slider.label}: {slider.meaning}. {span}; used only while {slider.setting_id} is "
                 "enabled.".replace("%", "%%"),
        )
    apply_cmd.add_argument(
        "--skin-tone-preference",
        type=int,
        choices=[*range(0, 11), 15],
        metavar="0-10|15",
        help="Skin Tones' Preferred skin tone: 0 no preference, else a tone 1 (Porcelain) to 10 (Ebony) or 15 "
             "(Default/Base Game) that 4 in 5 randomly made family members get; used only while skin_tones is "
             "enabled. When omitted, the folder's own choice is kept.",
    )
    apply_cmd.add_argument(
        "--skin-tone-random-inheritance",
        type=int,
        choices=range(0, 101),
        metavar="0-100",
        help="Skin Tones' Random Inheritance: 0 off (babies take their tone from their parents), else the chance in "
             "percent that a baby gets any of the eleven tones instead; used only while skin_tones is enabled. When "
             "omitted, the folder's own choice is kept.",
    )
    apply_cmd.add_argument(
        "--skin-tone-twins",
        type=int,
        nargs=3,
        default=None,
        metavar=("SAME", "INHERIT", "RANDOM"),
        help="Skin Tones' Twins and triplets sliders, each 0 to 100 in steps of 5: how likely a multiple birth's extra "
             "babies get the first baby's tone (Same tone), each inherit from the parents, or each get a random tone "
             "(players' default 100 0 0); used only while skin_tones is enabled. When omitted, the folder's own choice "
             "is kept.",
    )
    apply_cmd.add_argument(
        "--sharp-picture-fit",
        choices=SHARP_PICTURE_FITS,
        help="Sharp Full Screen Picture (AI 4K Filter): the picture's shape kept with black bars at the sides (bars, "
             "the default) or stretched to the whole screen (stretch); used only while sharp_picture is enabled. When "
             "omitted, the folder's own choice is kept. (The window's Upscaling tab enables sharp_picture with "
             "--sharp-picture-style pixel-sharp for Stretch to Screen with the AI 4K Filter off.) While a patch "
             "sharp_picture needs (Fix Vanilla Game Bugs) is off, nothing of it is installed, the picture keeps its "
             "shape (Off), and the log says so.",
    )
    apply_cmd.add_argument(
        "--sharp-picture-style",
        choices=SHARP_PICTURE_STYLES,
        help="Sharp Full Screen Picture's style (the Upscaling tab): ai-4k (the AI 4K Filter, the default) or "
             "pixel-sharp (each game pixel a crisp square block, only the seams softened); written as Style= in "
             "\"Sharp Picture.ini\"; used only while sharp_picture is enabled. When omitted, the folder's own choice "
             "is kept.",
    )
    apply_cmd.add_argument(
        "--sharp-picture-strength",
        type=int,
        metavar="0-100",
        help="Sharp Full Screen Picture's AI 4K Filter Strength (the Upscaling tab), 0 to 100 in steps of 5: lower keeps "
             "the original pixel art, higher is smoother (more AI look); 50 is the default. Written as Strength= in "
             "\"Sharp Picture.ini\"; used only while sharp_picture is enabled. When omitted, the folder's own choice "
             "is kept.",
    )
    apply_cmd.add_argument(
        "--sharp-picture-hd",
        type=int,
        choices=SHARP_PICTURE_HD_SCALES,
        default=None,
        help="HD Graphics (the Upscaling tab): 0 Disabled (the default), 2 or 4: the game drawn on the graphics card "
             "with its art made 2x or 4x, written as HDScale= in \"Sharp Picture.ini\" with the art for that scale; "
             "used only while sharp_picture is enabled (it needs Fix Vanilla Game Bugs). When omitted, the folder's "
             "own choice is kept.",
    )
    apply_cmd.add_argument(
        "--check-logs-automatically",
        choices=CHECK_LOGS_CHOICES,
        help="Check logs automatically (on by default; written beside the Family History log's DLL): when the game "
             "closes, check the families played and, only if Repair Saves & Logs can put something right, ask Repair "
             "or Not now. When omitted, the folder's own choice is kept.",
    )
    apply_cmd.add_argument(
        "--content-filters",
        default=None,
        metavar="IDS",
        help="The Content Filters to tick (content_filters), comma-separated F01..F28, or none. When omitted, the "
             "folder's own choice is kept.",
    )
    apply_cmd.add_argument(
        "--more-events-replace-percent",
        type=_replace_percent_argument,
        default=None,
        metavar="PERCENT",
        help="More Events: the chance, 0 to 100 in steps of 5, that a natural Random Event is one of the added events "
             "instead (default 30; Owner's Defaults 50); used only while more_events is enabled. Picked events never "
             "change. When omitted, the folder's own choice is kept.",
    )
    apply_cmd.add_argument(
        "--custom-events-natural",
        choices=("on", "off"),
        default=None,
        help="Custom Events: whether your custom events also come by themselves, in More Events' draw (each as likely "
             "as its Draw weight says); used only while more_events is enabled. When omitted, the folder's own choice "
             "is kept (off at first).",
    )
    apply_cmd.add_argument(
        "--custom-events-dir",
        default=None,
        metavar="FOLDER",
        help="The folder of Custom Events text files (custom_events). Default: the patcher's own Custom Events folder.",
    )
    apply_cmd.set_defaults(func=apply_manifest)

    settings_cmd = sub.add_parser("settings", help="List toggleable settings declared by a manifest.")
    settings_cmd.add_argument("--manifest", required=True, help="Path to the JSON patch manifest.")
    settings_cmd.add_argument("--json", help="Optional path to write settings metadata as JSON.")
    settings_cmd.set_defaults(func=list_manifest_settings)

    restore_cmd = sub.add_parser("restore", help="Restore files from a patcher backup directory.")
    restore_cmd.add_argument("--backup-dir", required=True, help="Backup directory created by apply.")
    restore_cmd.add_argument("--game-dir", help="Restore destination. Defaults to the folder recorded in the backup; a different folder is refused unless --force-game-dir is given.")
    restore_cmd.add_argument(
        "--force-game-dir",
        action="store_true",
        help="Allow --game-dir to differ from the folder the backup was taken from. Files the backup did not record as existing are deleted there.",
    )
    restore_cmd.add_argument("--log", help="Restore log JSON path. Defaults inside the backup directory.")
    restore_cmd.set_defaults(func=restore_backup)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except PatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
