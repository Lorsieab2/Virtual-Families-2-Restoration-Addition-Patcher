"""Fail-closed static verifier for the canonical VF2 offline patcher ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

import hd_art_pack


TARGET_SHA256 = "1582d9e84e1c32f51475be17335c5137c592cebf809748d401ccef99a32b73c3"
TARGET_SIZE = 1_511_424
NATIVE_CORE_SETTINGS = {
    # These settings are implemented in the linked core executable and
    # intentionally have no independent asset/post-asset record.
    "unused_pets",
    "text_fixes",
    "mobile_purchases",
}
ABSENT_ZERO_RECORD_SETTINGS = set()
# Settings the shipped patcher carries out in its own code, with no asset or post record of their own (B211: #563,
# #575, #576). They are not waved through: each one is accepted only when the shipped runner file holds every line
# named here (the setting's id constant and the file or word it writes), and when the setting it works through has a
# record in the same manifest. Before this list existed the gate rejected them as having no reachable record.
#   setting id: (runner file under the patcher files folder, the lines it must hold, the setting it needs a record of)
RUNNER_WRITTEN_SETTINGS = {
    # "Content Filters.ini" beside the Custom Events DLL
    "content_filters": ("offline_vf2_patcher.py",
                        ('CONTENT_FILTERS_SETTING = "content_filters"', 'CONTENT_FILTERS_FILE = "Content Filters.ini"'),
                        "custom_events"),
    # the notes compiled into "Custom Events.dat" and Notes=1 in "More Events.ini"
    "content_notes": ("offline_vf2_patcher.py", ('CONTENT_NOTES_SETTING = "content_notes"',), "custom_events"),
    # "More Events.ini" ([MoreEvents] On=1); the forty events are built into the Custom Events DLL
    "more_events": ("offline_vf2_patcher.py",
                    ('MORE_EVENTS_SETTING = "more_events"', 'MORE_EVENTS_FILE = "More Events.ini"'),
                    "custom_events"),
    # EveryEventCanHappen=1 in "More Events.ini"
    "every_event_can_happen": ("offline_vf2_patcher.py",
                               ('EVERY_EVENT_SETTING = "every_event_can_happen"', "EveryEventCanHappen="),
                               "custom_events"),
    # FamilyEventPacks=1 in "More Events.ini": the packs' events are built into the Custom Events DLL
    "family_event_packs": ("offline_vf2_patcher.py",
                           ('FAMILY_EVENT_PACKS_SETTING = "family_event_packs"', "FamilyEventPacks="),
                           "custom_events"),
    # writes the Skill/Career Practice Success slider's .vf2sldr word as 10x (that slider's own post record)
    "learning_skills_never_fails": ("vf2_difficulty_sliders.py",
                                    ('NEVER_FAILS_SETTING_ID = "learning_skills_never_fails"',
                                     'NEVER_FAILS_SLIDER_SETTING = "skill_success_slider"'),
                                    "skill_success_slider"),
}
# The code in offline_vf2_patcher.py that acts on each of those settings: the writer, the call that reaches it and the
# line that reads the setting. A runner that kept only the names above would offer settings that do nothing.
_CUSTOM_EVENTS_CODE = ("def write_custom_events(", "\n            write_custom_events(args, output_dir, enabled_settings")
_MORE_EVENTS_CODE = _CUSTOM_EVENTS_CODE + ("atomic_write(more_file, more_events_ini(",)
RUNNER_WRITTEN_CODE = {
    "content_filters": _CUSTOM_EVENTS_CODE + ("installed and CONTENT_FILTERS_SETTING in enabled_settings",
                                              "atomic_write(filters_file, "),
    "content_notes": _CUSTOM_EVENTS_CODE + ("CONTENT_NOTES_SETTING in enabled_settings",),
    "more_events": _MORE_EVENTS_CODE + ("installed and MORE_EVENTS_SETTING in enabled_settings",),
    "every_event_can_happen": _MORE_EVENTS_CODE + ("EVERY_EVENT_SETTING in enabled_settings",),
    "family_event_packs": _MORE_EVENTS_CODE + ("FAMILY_EVENT_PACKS_SETTING in enabled_settings",),
    "learning_skills_never_fails": ("def never_fails_writes(", "= never_fails_writes(",
                                    "difficulty_sliders.NEVER_FAILS_TENTHS if patch.never_fails"),
}
CORE_ONLY_SETTINGS = {
    "settings_evict_button",
}
# The durable contract is WHICH toggle combinations a release must ship,
# not what this release's executables happen to be called or hash to.
# Pinning filenames and hashes made this verifier fail every release after
# B161 -- including the shipped B172, B173 and B174 ZIPs -- and a check
# that fails every real artifact just teaches people to ignore it.
#
# Derived from data/vf2/build-matrix-toggles.json rather than duplicated here.
# The list was hand-maintained, so adding the Mobile Renovations combinations
# the matrix had never built would have made this verifier reject every one of
# them as unexpected and fail the release gate for the very release that fixed
# the gap. The matrix is the single source of truth for which combinations a
# release must ship; each variant's integrity is still verified against the
# archive's own bytes by _verify_file_record.
_MATRIX_TOGGLE_RENAMES = {"holiday_ornaments": "holiday_ornaments_collection"}
_MATRIX_NON_EXECUTABLE_TOGGLES = {"ai_generated_bathroom2"}


def _matrix_variant_requirements() -> frozenset[frozenset[str]]:
    config = json.loads(
        (Path(__file__).resolve().parents[1] / "data" / "vf2" / "build-matrix-toggles.json").read_text(
            encoding="utf-8-sig"
        )
    )
    combos = set()
    for variant in config["variants"]:
        requires = {"core_executable"}
        for key, enabled in variant.items():
            if key == "name" or not isinstance(enabled, bool) or not enabled:
                continue
            if key in _MATRIX_NON_EXECUTABLE_TOGGLES:
                continue
            requires.add(_MATRIX_TOGGLE_RENAMES.get(key, key))
        combos.add(frozenset(requires))
    return frozenset(combos)


EXECUTABLE_VARIANT_REQUIREMENTS = _matrix_variant_requirements()
SOUND_ROUTE_NAMES = {"beaker", "Child3", "Child7", "Child8"}
REQUIRED_RUNNERS = {
    "find_python.bat",
    "offline_vf2_patcher.py",
    "offline_vf2_patcher_gui.py",
    "vf2_tools_gui.py",
    "vf2_save_backup.py",
    "vf2_how_to_use.py",
    "vf2_how_to_use.json",
    "vf2_rename_family.py",
    "vf2_copy_slot.py",
    "vf2_move_slot.py",      # Move Player Slot (the Copy Player Slot window's Move choice)
    "vf2_delete_slot.py",    # Delete Player Slot (its Delete choice)
    "vf2_game_speed.py",
    "vf2_log_tools.py",      # Check Saves & Logs / Repair Saves & Logs
    "vf2_close_check.py",    # Check logs automatically: the check when the game closes (vf2history_b200.dll starts it)
    "vf2_answered_questions.py",  # the reconciliation's answered questions (vf2_reconcile and the Tools tab import it)
    "vf2_save_folder.py",    # Save Folder: where each copy saves (the Virtual Villagers patcher's approach)
    "vf2_save_folder_window.py",    # Save Folder: its window (Tools tab)
    "vf2_long_paths.py",     # the \\?\ form of every file call of the patcher and its tools (a save folder past MAX_PATH)
    "vf2_save_layout.py",    # one folder per save: where each save's data file is read and written (its router)
    "vf2_short_names.py",    # the move of a save folder's files to their short names (Move Files to Save Folders)
    "vf2_tree_last_names.py",  # Repair Saves & Logs: give last names to everyone in the family tree
    "vf2_retro_renames.py",  # Repair Saves & Logs: Renamed records the previous save and backups prove
    "vf2_cut_names.py",      # Repair Saves & Logs: restore names the Details screen cut short
    "vf2_missing_joins.py",  # Repair Saves & Logs: Birth, Arrived and Marriage records with none written
    "vf2_custom_stuff.py",         # Custom Stuff: the player's own names, the checks and the copies
    "vf2_custom_stuff_window.py",  # Custom Stuff: its window (Tools tab)
    "vf2_number_names.py",   # Repair Saves & Logs and the Family Tree Maker: number duplicate names in the save
    "vf2_revive.py",        # Revive Records: the snapshots of the family members who died
    "vf2_difficulty_sliders.py",   # the eleven Difficulty Sliders (the patcher and the GUI)
    "vf2_game_mechanics.py",
    "vf2_game_mechanics_window.py",
    "vf2_game_mechanics_family.py",
    "vf2_save_reader.py",
    "vf2_game_text.py",
    "vf2_names.py",
    "vf2_unicode_tables.py",     # its Unicode tables (the Unicode text DLL has the same ones)
    "vf2_line_break.py",         # its line breaking next to scripts written without spaces (UAX #14, the DLL has the table)
    "vf2_glyph_render.py",       # Game Font Text: characters the game fonts lack, drawn in their style (GDI)
    "vf2_glyph_maker.py",        # Game Font Text: the patcher-made letters
    "vf2_game_fonts.json",       # Game Font Text: the four game fonts' metrics (numbers only, no game art)
    "vf2_text_tool.py",          # Game Font Text: the window
    "vf2_unicode_font.py",       # Unicode Font: the window that picks Use Unicode Font's font
    "vf2_translation_format.py",  # Translations: the file format (the validator the GitHub checks run too)
    "vf2_translation_strings.py",  # Translations: the lines of the game and the patches, with their room
    "vf2_translation_limits.json",  # Translations: the room of every line (numbers only, no game text)
    "vf2_patch_strings.json",  # Translations: the lines the patcher adds (its own words)
    "vf2_translations.py",  # Translations: the files, the choice, sharing
    "vf2_translations_github.py",  # Translations: Download from GitHub
    "vf2_translations_window.py",  # Translations: the window and the editor
    "vf2_window_text.py",   # the patcher's own windows' words, in the translation chosen in the Translations window
    "vf2_window_strings.json",  # their lines (runtime/tools/vf2_window_strings.py): the template's patch/window.*
    "vf2_genealogy.py",
    "vf2_family_history.py",
    "vf2_tree_memory.py",
    "vf2_sex_changes.py",
    "vf2_family_tree.py",
    "vf2_family_tree_window.py",
    "vf2_member_info.py",
    "vf2_family_roster.py",       # Write Family Roster (the Tools tab and the Family Tree Maker's Tools menu)
    "vf2_relationships.py",
    "vf2_line_colours.py",
    "vf2_tree_editor_tools.py",
    "vf2_scrollbars.py",
    "scroll_both.py",
    "vf2_gdiplus.py",
    "vf2_picture_maker.py",
    "vf2_my_pictures.py",
    "vf2_my_pictures_tab.py",
    "vf2_people_pictures.py",
    "vf2_people_links.json",
    "vf2_carried_items.json",
    "vf2_game_pictures.py",
    "vf2_game_pictures.json",
    "vf2_art_sheets.py",
    "vf2_art_meters.py",
    "vf2_art_ui.py",
    "vf2_art_house.py",
    "vf2_art_misc.py",
    "vf2_art_screens.py",
    "vf2_art_fonts.py",
    "vf2_jpeg.py",
    "vf2_small_formats.py",
    "vf2_picture_image.py",
    "vf2_upscaled_art.py",
    "vf2_picture_preview.py",
    "package_hd_art.py",
    "hd_art_pack.py",
    "picture_kit/__init__.py",
    "picture_kit/__main__.py",
    "picture_kit/studio.py",
    "picture_kit/styles.py",
    "picture_kit/upscaled_art.py",
    "picture_kit/waifu2x.py",
    "picture_kit/filter_preview.py",
    "picture_kit/SHA256SUMS",
    "family_tree_backgrounds/blue-board-on-wood.png",
    "family_tree_backgrounds/blue-island.png",
    "family_tree_backgrounds/canvas-in-wood-frame.png",
    "family_tree_backgrounds/city-in-the-mist.png",
    "family_tree_backgrounds/green-tree.png",
    "family_tree_backgrounds/island-in-the-sea.png",
    "family_tree_backgrounds/mausoleum.png",
    "family_tree_backgrounds/mountains-and-sea.png",
    "family_tree_backgrounds/palms-at-sunset.png",
    "family_tree_backgrounds/parchment-in-bamboo.png",
    "family_tree_backgrounds/sand-in-black-frame.png",
    "family_tree_backgrounds/starry-night.png",
    "family_tree_backgrounds/sunset-over-the-sea.png",
    "family_tree_backgrounds/tree-in-vines.png",
    "family_tree_backgrounds/tree-on-the-rocks.png",
    "family_tree_backgrounds/virtual-families-2-logo.png",
    "family_tree_backgrounds/virtual-families-logo.png",
    "family_tree_backgrounds/wood-and-magnifier.png",
    "family_tree_backgrounds/deck-and-hose.png",
    "family_tree_backgrounds/autumn-paving.png",
    "family_tree_backgrounds/grass-and-acorns.png",
    "family_tree_backgrounds/blue-rose.png",
    "family_tree_backgrounds/garden-gate.png",
    "family_tree_backgrounds/stone-patio.png",
    "family_tree_backgrounds/seeds-and-trowel.png",
    "family_tree_backgrounds/island-map.png",
    "family_tree_backgrounds/aquarium-rock-arch.png",
    "family_tree_backgrounds/aquarium-driftwood.png",
    "family_tree_backgrounds/aquarium-coral.png",
    "family_tree_backgrounds/fish-tycoon-logo.png",
    "family_tree_backgrounds/plant-tycoon-logo.png",
    "vf2_crash_capture.py",
    "crash-capture-manifest.template.json",
    "Launch_GUI.bat",
    "Uninstall_Python.bat",
}
# The apply runner is named for its release, so it is matched by shape rather
# than pinned: pinning "Apply_B161_Patcher.bat" made every later release fail
# this check for shipping its own correctly-named runner.
# Same build-label grammar the exporter uses in infer_build_label(): point
# releases are real -- B155.5 shipped -- so "B\d+" alone would reject a
# valid Apply_B174.5_Patcher.bat.
APPLY_RUNNER_PATTERN = re.compile(r"^Apply_B\d+(?:\.\d+)?_Patcher\.bat$")
# The one folder that holds everything the player does not open or read (scripts, manifest.json, payload/,
# icons, pictures). work/export_offline_patch_bundle.py's PATCHER_FILES_FOLDER; the same name, spelled
# out here so the verifier does not trust the exporter it checks.
PATCHER_FILES_FOLDER = "Virtual Families 2 Fun Patcher Files"
# What may sit loose at the top of an archive that has PATCHER_FILES_FOLDER: only what the player opens or
# reads -- the .bat launchers, How to Use, the README and the Transparency Log.
TOP_LEVEL_PLAYER_FILE = re.compile(
    r"^(?:[^/]+\.bat|How to Use\.txt|README-B\d+(?:\.\d+)?-PATCHER\.txt|Transparency Log\.txt)$"
)


def _required_runners(files_prefix: str) -> set[str]:
    """REQUIRED_RUNNERS as ZIP-root paths: the .bat files a player opens at the top, the rest under FILES_PREFIX."""
    return {name if name.endswith(".bat") and name != "find_python.bat" else files_prefix + name for name in REQUIRED_RUNNERS}


def _bundle_layout(names: set[str], root: str, require_files_folder: bool) -> tuple[str, str]:
    """Where the manifest-relative files are, and the player-facing top level is tidy.

    Returns (base, files_prefix): base is the ZIP folder manifest.json and payload/ sit in, files_prefix
    the same folder relative to the root ("" for the flat layout every release up to B204 first shipped
    with, which a retained older archive still has). An archive with PATCHER_FILES_FOLDER may keep
    nothing else loose at its top; REQUIRE_FILES_FOLDER (the release gate) refuses the flat layout.
    """
    folder = f"{root}/{PATCHER_FILES_FOLDER}"
    if f"{folder}/manifest.json" in names:
        loose = set()
        for name in names:
            rest = name[len(root) + 1:]
            if not rest or rest == PATCHER_FILES_FOLDER + "/":
                continue
            first, _, below = rest.partition("/")
            if below or rest.endswith("/"):
                if first != PATCHER_FILES_FOLDER:
                    loose.add(first + "/")
            elif not TOP_LEVEL_PLAYER_FILE.match(first):
                loose.add(first)
        if loose:
            _fail(
                f"only the .bat launchers, How to Use, the README and the Transparency Log may sit at the "
                f"top; move these into {PATCHER_FILES_FOLDER!r}: {sorted(loose)}"
            )
        return folder, PATCHER_FILES_FOLDER + "/"
    if require_files_folder:
        _fail(
            f"the patcher's own files must be in {PATCHER_FILES_FOLDER!r} with manifest.json, "
            "not loose at the top of the archive"
        )
    return root, ""


def _load_variant_identities(path: Path) -> dict[frozenset[str], tuple[str, int]]:
    """Read compiled variant identities produced from the matrix build.

    Independent of the archive being verified: manifest.json is written by the
    bundle exporter alongside the payload it describes, so checking one against
    the other only proves the bundle agrees with itself. An exporter that
    selected the wrong-but-valid executable for a feature combination would
    record that executable's hash too, and the bundle would verify clean.
    """
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        _fail(f"variant identities file is unreadable: {exc}")
    variants = raw.get("variants")
    if not isinstance(variants, list) or not variants:
        _fail("variant identities file lists no variants")
    identities: dict[frozenset[str], tuple[str, int]] = {}
    for entry in variants:
        if not isinstance(entry, dict):
            _fail("variant identities entry is not an object")
        requires = entry.get("requires")
        digest = str(entry.get("sha256", "")).lower()
        size = entry.get("size")
        if not isinstance(requires, list) or not all(isinstance(x, str) for x in requires):
            _fail("variant identities entry has an invalid requires list")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not isinstance(size, int) or size <= 0:
            _fail(f"variant identities entry for {sorted(requires)} has an invalid identity")
        key = frozenset(requires)
        if key in identities:
            _fail(f"variant identities file lists {sorted(requires)} twice")
        identities[key] = (digest, size)
    unknown = sorted(sorted(x) for x in set(identities) - EXECUTABLE_VARIANT_REQUIREMENTS)
    if unknown:
        _fail(
            "variant identities list combinations the matrix never builds; "
            f"unexpected={unknown}"
        )
    return identities



def _release_sort_key(label: str) -> tuple[int, int]:
    """Order release labels: B174 < B174.1 < B176 < B177."""
    match = re.fullmatch(r"B(\d+)(?:\.(\d+))?", label)
    if not match:
        raise ValueError(f"not a release label: {label}")
    return int(match.group(1)), int(match.group(2) or 0)


def _historical_contract_before(label: str) -> frozenset[frozenset[str]] | None:
    """The contract used by releases that predate per-release identity files.

    B161 through B173 shipped before release-identities-<release>.json
    existed.  Without this, verifying one of those retained archives has no
    contract to check against and falls through to the current matrix, which
    rejects its perfectly valid 19 executable records.

    The combinations are tracked data, not inferred at runtime: guessing them
    from today's matrix -- "the ones that do not need mobile_renovations" --
    would happen to be right today and drift silently the next time the matrix
    grows.
    """
    path = Path(__file__).resolve().parents[1] / "data" / "vf2" / "historical-release-contracts.json"
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        boundary = _release_sort_key(str(raw["applies_to_releases_before"]))
        if _release_sort_key(label) >= boundary:
            return None
        combos = {frozenset(entry) for entry in raw["combinations"]}
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    return frozenset(combos) or None


def _tracked_contract_for(root: str) -> frozenset[frozenset[str]] | None:
    """The contract a retained archive shipped with, from its own release.

    An archive names its release in its root directory ("VF2-B176-Release").
    Releases from B174 onward track their own identities; earlier ones predate
    that file and fall back to the recorded historical contract.  Either way a
    retained archive verifies against what it actually shipped, instead of
    having the current matrix applied to a release that predates it.  This
    fixes the contract only; the summary still reports
    variant_identities_authenticated false, because the caller did not ask for
    the bytes to be authenticated against an independent source.
    """
    match = re.match(r"^VF2-(B\d+(?:\.\d+)?)-Release$", root)
    if not match:
        return None
    label = match.group(1)
    path = Path(__file__).resolve().parents[1] / "data" / "vf2" / f"release-identities-{label}.json"
    if not path.is_file():
        return _historical_contract_before(label)
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        combos = {frozenset(entry["requires"]) for entry in raw["variants"]}
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return None
    return frozenset(combos) or None

def _fail(message: str) -> None:
    raise ValueError(message)


def _reject_executable_variant_hash_collisions(records: list[dict]) -> None:
    """Refuse a release where two different toggle combinations ship one binary.

    Two combinations sharing one payload hash means two manifest records point
    at the same executable despite representing different feature sets -- e.g.
    the B162 release, where the plain core_executable baseline and the Final
    All-Enabled Native overlay were exported from the same source EXE. Every
    variant is expected to compile distinct code, so a collision means the
    release's executable matrix is wrong, even though a per-variant lookup
    would still resolve each one individually.
    """
    by_hash: dict[str, list[str]] = {}
    for record in records:
        digest = str(record.get("source_sha256", "")).lower()
        label = f"{sorted(_requires(record, 'executable record'))} -> {record.get('source_path')}"
        by_hash.setdefault(digest, []).append(label)
    colliding = [group for group in by_hash.values() if len(group) > 1]
    if colliding:
        _fail(
            "two or more executable variants with different requires share "
            "one payload hash: " + "; ".join(" == ".join(group) for group in colliding)
        )


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_relative(value: str, label: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{label} must be a non-empty relative path")
    if "\\" in value or value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        _fail(f"{label} is not a safe ZIP-relative path: {value!r}")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        _fail(f"{label} is not a normalized ZIP-relative path: {value!r}")
    PurePosixPath(value)
    return value


def _member_name(root: str, relative: str, label: str) -> str:
    return f"{root}/{_safe_relative(relative, label)}"


def _dict_list(value: object, label: str) -> list[dict]:
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        _fail(f"{label} must be a list of objects")
    return value


def _requires(record: dict, label: str) -> list[str]:
    value = record.get("requires")
    if (
        not isinstance(value, list)
        or any(not isinstance(item, str) or not item for item in value)
        or len(value) != len(set(value))
    ):
        _fail(f"{label}.requires must be a duplicate-free list of setting IDs")
    return value


def _read_member(zipped: zipfile.ZipFile, names: set[str], root: str, relative: str, label: str) -> bytes:
    name = _member_name(root, relative, label)
    if name not in names:
        _fail(f"{label} is missing from ZIP: {relative}")
    return zipped.read(name)


def _verify_file_record(zipped: zipfile.ZipFile, names: set[str], root: str, record: dict, label: str) -> None:
    source = record.get("source_path")
    data = _read_member(zipped, names, root, source, f"{label}.source_path")
    expected_size = record.get("source_size")
    expected_sha = str(record.get("source_sha256", "")).lower()
    if not isinstance(expected_size, int) or expected_size <= 0 or len(data) != expected_size:
        _fail(f"{label} source size does not match its manifest")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha) or _sha256(data) != expected_sha:
        _fail(f"{label} source SHA-256 does not match its manifest")


_RESTORE_FIELDS = ("restore_source_path", "restore_source_sha256", "restore_source_size")


def _verify_every_asset_source(zipped: zipfile.ZipFile, names: set[str], root: str, assets: list[dict]) -> set[str]:
    """Check EVERY asset record's source (and restore source) against the ZIP.

    The player's patcher refuses to install when any selected record's source
    is missing or does not hash to its manifest identity
    (offline_vf2_patcher.verify_asset_patches). This verifier used to check
    only the executables, the renovation PNGs, No AI Icons and the sounds, so
    deleting or corrupting a holiday fmap, a behaviour fmap, an ornament PNG,
    a cheat icon or a Bathroom 2 PNG still printed RELEASE GATE PASSED for an
    archive the player could not install. Every record is now checked, and
    the set of payload members the manifest references is returned so the
    caller can reject payload files no record owns.
    """
    digests: dict[str, tuple[str, int]] = {}

    def check(relative: object, expected_sha: object, expected_size: object, label: str) -> None:
        name = _member_name(root, relative, label)  # type: ignore[arg-type]
        if name not in names:
            _fail(f"{label} is missing from ZIP: {relative}")
        if name not in digests:
            data = zipped.read(name)
            digests[name] = (_sha256(data), len(data))
        actual_sha, actual_size = digests[name]
        if not isinstance(expected_size, int) or expected_size <= 0 or actual_size != expected_size:
            _fail(f"{label} size does not match its manifest: {relative}")
        wanted = str(expected_sha or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", wanted) or actual_sha != wanted:
            _fail(f"{label} SHA-256 does not match its manifest: {relative}")

    for index, record in enumerate(assets):
        label = f"asset record {index} ({record.get('file_path')})"
        check(record.get("source_path"), record.get("source_sha256"), record.get("source_size"), f"{label} source")
        present = [field for field in _RESTORE_FIELDS if record.get(field) is not None]
        if present and len(present) != len(_RESTORE_FIELDS):
            _fail(f"{label} has an incomplete restore identity: {sorted(present)}")
        if present:
            check(
                record["restore_source_path"],
                record["restore_source_sha256"],
                record["restore_source_size"],
                f"{label} restore source",
            )
    return set(digests)


def _reject_unreferenced_payload(names: set[str], root: str, referenced: set[str]) -> None:
    """Every payload member must be the source of some asset record.

    Dropping records from the manifest while their files stay in the payload
    -- 27 of 28 holiday fmaps, say -- leaves every remaining record valid, so a
    per-record check alone cannot see it. The exporter writes exactly the
    files its records reference (B196: 7456 payload files, 7456 referenced),
    so an unowned payload file means records went missing or a stray file was
    added, and either way the archive is not what the exporter produced.
    """
    prefix = f"{root}/payload/"
    orphans = sorted(
        name[len(root) + 1:]
        for name in names
        if name.startswith(prefix) and not name.endswith("/") and name not in referenced
    )
    if orphans:
        _fail(
            f"{len(orphans)} payload file(s) are referenced by no asset record "
            f"(records dropped or stray files added): {orphans[:5]}"
        )


def _pe_sections(data: bytes, label: str) -> dict[str, list[tuple[int, int, int]]]:
    """Section name -> [(raw_data_pointer, raw_data_size, virtual_size)]."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        _fail(f"{label} is not a PE file")
    pe = int.from_bytes(data[0x3C:0x40], "little")
    if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        _fail(f"{label} is not a PE file")
    count = int.from_bytes(data[pe + 6:pe + 8], "little")
    optional_size = int.from_bytes(data[pe + 20:pe + 22], "little")
    table = pe + 24 + optional_size
    if table + 40 * count > len(data):
        _fail(f"{label} has a truncated PE section table")
    sections: dict[str, list[tuple[int, int, int]]] = {}
    for index in range(count):
        entry = data[table + 40 * index: table + 40 * (index + 1)]
        name = entry[:8].rstrip(b"\0").decode("latin-1")
        virtual_size = int.from_bytes(entry[8:12], "little")
        raw_size = int.from_bytes(entry[16:20], "little")
        raw_pointer = int.from_bytes(entry[20:24], "little")
        sections.setdefault(name, []).append((raw_pointer, raw_size, virtual_size))
    return sections


_SECTION_IN_NOTE = re.compile(r"\((\.vf2[A-Za-z0-9_]+)\)")
SOUND_ROUTE_REQUIRES = frozenset({"core_executable", "mobile_sound_assets"})


def _runtime_flag_sections() -> dict[str, str]:
    """setting id -> .vf2* section, from the exporter that emits the records.

    Imported rather than restated here, so the gate cannot drift from what
    the exporter writes.
    """
    import sys

    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import export_offline_patch_bundle

    return dict(export_offline_patch_bundle.RUNTIME_FLAG_SECTION_BY_SETTING)


def _event_fonts_rule() -> tuple[str, frozenset[str]]:
    """(Render Unicode with In-Game Fonts, the event settings that need it), from the exporter.

    Since #611 the exporter adds that setting to every record of More Events, Custom Events and Pick an Event
    (require_event_fonts), their runtime-flag toggles included, so such a toggle requires two settings.
    """
    import sys

    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import export_offline_patch_bundle

    return (export_offline_patch_bundle.EVENT_FONTS_SETTING_ID,
            frozenset(export_offline_patch_bundle.EVENT_FONTS_DEPENDENT_SETTING_IDS))


def _toggled_setting(requires: frozenset[str]) -> list[str]:
    """The settings a runtime-flag record toggles: its requires without core_executable, and without the event fonts
    setting when the record's own setting is one of the event settings that need it. Any other second setting is
    still refused, and so is the fonts setting on a record of any other setting."""
    settings = sorted(requires - {"core_executable"})
    fonts, dependents = _event_fonts_rule()
    if len(settings) == 2 and fonts in settings:
        other = [setting for setting in settings if setting != fonts]
        if other[0] in dependents:
            return other
    return settings


def _path_key(value: str) -> str:
    return value.replace("\\", "/").strip("/").casefold()


def _executable_output_path(exe_records: list[dict]) -> str:
    """The one file every executable variant is written to."""
    outputs = {
        _path_key(str(record.get("output_file_path") or record.get("file_path") or ""))
        for record in exe_records
    }
    if len(outputs) != 1 or "" in outputs:
        _fail(f"executable variants do not share one output path: {sorted(outputs)}")
    record = exe_records[0]
    return str(record.get("output_file_path") or record.get("file_path"))


def _verify_difficulty_slider_record(label, record, requires, shas, variants, exe_bytes, claimed, index) -> None:
    """A Difficulty Sliders value record: one known slider, its word at .vf2sldr + 4 x index in every executable,
    holding the 1x default (the patcher writes the player's number there)."""
    import sys

    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import vf2_difficulty_sliders as sliders

    info = record.get("slider")
    setting = info.get("setting") if isinstance(info, dict) else None
    slider = sliders.SLIDER_BY_SETTING.get(setting)
    if slider is None or requires != frozenset({"core_executable", setting}) or info.get("index") != slider.index:
        _fail(f"{label} is not a known Difficulty Sliders record")
    if info.get("encoding") != ("u32le_percent" if slider.percent else "u32le_tenths") \
            or info.get("minimum") != slider.minimum or info.get("maximum") != slider.maximum:
        _fail(f"{label} has the wrong slider encoding")
    default = sliders.word_bytes(sliders.ONE_TENTHS)
    for sha, variant in zip(shas, variants):
        data = exe_bytes[sha]
        try:
            offset = int(str(variant.get("offset", "")), 0)
            expected = bytes.fromhex(str(variant.get("expected_asset_bytes", "")))
            replacement = bytes.fromhex(str(variant.get("replacement_bytes", "")))
        except ValueError:
            _fail(f"{label} has a malformed variant for {sha}")
        if expected != default or replacement != default:
            _fail(f"{label} variant for {sha} must hold the 1x default word")
        matches = _pe_sections(data, f"executable {sha}").get(sliders.SECTION, [])
        if len(matches) != 1:
            _fail(f"{label}: executable {sha} has {len(matches)} {sliders.SECTION} sections, expected 1")
        if offset != matches[0][0] + slider.index * sliders.SLOT_BYTES or data[offset:offset + 4] != default:
            _fail(f"{label} offset {variant.get('offset')} is not word {slider.index} of {sliders.SECTION} in {sha}")
        end = offset + len(expected)
        for other_start, other_end, other_index in claimed[sha]:
            if offset < other_end and other_start < end:
                _fail(f"{label} overlaps post-asset record {other_index} at {offset:#x} in executable {sha}")
        claimed[sha].append((offset, end, index))


def _verify_post_patch_targets(
    posts: list[dict],
    exe_bytes: dict[str, bytes],
    exe_output_path: str,
    setting_ids: set[str],
) -> None:
    """Every post-asset variant must land where the exporter says it does.

    Every advertised runtime-flag setting whose .vf2* section the shipped
    executables carry must also HAVE its toggle record. The section's byte
    defaults to 00, so an archive that dropped the Holiday Furniture goals or
    Mobile Furniture Behaviors record still passed "advertised setting has no
    reachable record" (their asset records remain) while ticking the setting
    installed the files and left the feature off.

    The runtime-flag toggles are written by the exporter at the raw pointer
    of a one-byte .vf2* section in each executable
    (export_offline_patch_bundle.runtime_flag_variant_for_exe). Only the four
    sound routes used to be checked here, so a .vf2mort variant moved 0x40
    bytes into its own zero padding passed: the patcher would write the
    enable byte somewhere the game never reads and the feature would stay
    off. Every record must now cover exactly the shipped executables, every
    variant's expected bytes must be the bytes at its offset in the
    executable with that hash, and every runtime-flag record must name its
    section and point at that section's raw pointer.

    Each record must also target the file the executable records write: post
    patches run on the OUTPUT after the asset pass, and the patcher refuses a
    record with no file_path and fails on one whose target does not exist.
    A runtime flag must flip its one-byte 00 default to exactly 01; a
    00 -> 00 "enable" is a no-op that leaves the feature off.
    """
    exe_hashes = set(exe_bytes)
    section_by_setting = _runtime_flag_sections()
    # Byte ranges already claimed in each executable, across ALL records. The
    # patcher (verify_post_asset_patches) refuses two post-asset patches whose
    # ranges overlap in one payload, so a duplicated record, or a second
    # record for the same section, would pass here and fail at install.
    claimed: dict[str, list[tuple[int, int, int]]] = {sha: [] for sha in exe_hashes}
    toggled_settings: set[str] = set()
    for index, record in enumerate(posts):
        requires = frozenset(_requires(record, f"post-asset record {index}"))
        label = f"post-asset record {index} {sorted(requires)}"
        target = record.get("file_path")
        if not isinstance(target, str) or _path_key(target) != _path_key(exe_output_path):
            _fail(
                f"{label} targets {target!r}, not the executable output "
                f"{exe_output_path!r}"
            )
        variants = _dict_list(record.get("variants"), f"{label} variants")
        shas = [str(variant.get("asset_sha256", "")).lower() for variant in variants]
        if len(shas) != len(set(shas)) or set(shas) != exe_hashes:
            _fail(f"{label} variants do not cover exactly the shipped executables")
        section = None
        slider = record.get("slider")
        if slider is not None:
            _verify_difficulty_slider_record(label, record, requires, shas, variants, exe_bytes, claimed, index)
            continue
        if requires != SOUND_ROUTE_REQUIRES:
            # The section is bound to the SETTING by the exporter's own table,
            # not taken from the note: swapping the notes and variants of
            # .vf2mort and .vf2preg left every record self-consistent and
            # passed, while each setting would have flipped the other's flag.
            settings = _toggled_setting(requires)
            if len(settings) != 1 or settings[0] not in section_by_setting:
                _fail(f"{label} is not a known runtime-flag setting")
            section = section_by_setting[settings[0]]
            toggled_settings.add(settings[0])
            section_names = set(_SECTION_IN_NOTE.findall(str(record.get("note", ""))))
            if section_names != {section}:
                _fail(
                    f"{label} does not name exactly one .vf2 runtime-flag section "
                    f"matching its setting ({section}); note names {sorted(section_names)}"
                )
        for sha, variant in zip(shas, variants):
            data = exe_bytes[sha]
            try:
                offset = int(str(variant.get("offset", "")), 0)
                expected = bytes.fromhex(str(variant.get("expected_asset_bytes", "")))
                replacement = bytes.fromhex(str(variant.get("replacement_bytes", "")))
            except ValueError:
                _fail(f"{label} has a malformed variant for {sha}")
            if not expected or len(replacement) != len(expected):
                _fail(f"{label} variant for {sha} has mismatched byte lengths")
            if offset < 0 or data[offset:offset + len(expected)] != expected:
                _fail(f"{label} expected bytes are not at {variant.get('offset')} in executable {sha}")
            end = offset + len(expected)
            for other_start, other_end, other_index in claimed[sha]:
                if offset < other_end and other_start < end:
                    _fail(
                        f"{label} overlaps post-asset record {other_index} at "
                        f"{offset:#x} in executable {sha}"
                    )
            claimed[sha].append((offset, end, index))
            if section is not None:
                if expected != b"\x00" or replacement != b"\x01":
                    _fail(
                        f"{label} variant for {sha} must replace the one-byte 00 "
                        f"default with 01, not {expected.hex()} -> {replacement.hex()}"
                    )
                matches = _pe_sections(data, f"executable {sha}").get(section, [])
                if len(matches) != 1:
                    _fail(f"{label}: executable {sha} has {len(matches)} {section} sections, expected 1")
                if offset != matches[0][0]:
                    _fail(
                        f"{label} offset {variant.get('offset')} is not the {section} raw "
                        f"pointer {matches[0][0]:#x} in executable {sha}"
                    )
    untoggled = sorted(
        setting
        for setting, section in section_by_setting.items()
        if setting in setting_ids
        and setting not in toggled_settings
        and any(section in _pe_sections(data, f"executable {sha}") for sha, data in exe_bytes.items())
    )
    if untoggled:
        _fail(
            f"advertised runtime-flag setting(s) {untoggled} have no post-asset toggle record, "
            "but the executables carry their section; ticking them would leave the feature off"
        )


def _verify_runner_members(names: set[str], root: str, export_summary: dict, files_prefix: str = "",
                           elsewhere: frozenset[str] = frozenset()) -> set[str]:
    """Every runner and the transparency log must actually be in the archive.

    runner_files is the exporter's own list; checking the list without the
    members let an archive missing offline_vf2_patcher_gui.py -- the file
    Launch_GUI.bat runs -- pass the gate. Its paths are relative to the ZIP
    root, so with PATCHER_FILES_FOLDER the scripts are listed inside it.
    `elsewhere`: HD art the release ships in zips of its own (_verify_hd_art),
    checked there instead.
    """
    runner_value = export_summary.get("runner_files")
    if not isinstance(runner_value, list) or any(not isinstance(item, str) for item in runner_value):
        _fail("manifest export_summary.runner_files must be a list of paths")
    runner_files = set(runner_value)
    required = _required_runners(files_prefix)
    if not required <= runner_files:
        _fail(f"required patcher/crash-capture runners are missing: {sorted(required - runner_files)}")
    if files_prefix and export_summary.get("patcher_files_folder") != files_prefix.rstrip("/"):
        _fail(f"manifest export_summary.patcher_files_folder must name {files_prefix.rstrip('/')!r}")
    transparency = export_summary.get("transparency_log")
    if not isinstance(transparency, str) or not transparency:
        _fail("manifest export_summary.transparency_log must name the transparency log")
    absent = sorted(
        relative
        for relative in runner_files | {transparency}
        if _member_name(root, relative, "runner file") not in names and relative not in elsewhere
    )
    if absent:
        _fail(f"runner/transparency files listed by the manifest are missing from ZIP: {absent}")
    return runner_files


# HD Graphics' art over the size gate (work/hd_art_zips.py, the packager's plan): checked here from the zips themselves,
# never by asking the planner, so a mistake in the plan cannot pass its own check.
GATE = 2_147_000_000            # bytes: no zip of the release may be this big (the release rule's size gate)
_HD_ART_FOLDER = re.compile(r"^hd_art/(\d+)x/")


def _hd_art_scale(rel: str) -> int | None:
    match = _HD_ART_FOLDER.match(rel)
    return int(match.group(1)) if match else None


def _zip_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def hd_art_listing_files(listing: dict) -> tuple[set[str], set[str]]:
    """(the files a listing.json names that the release must ship -- each picture's PNG, each part of a split
    picture --, the files it may ship besides -- the BC3 .dds of each picture that has one), relative to its folder.
    Read here from the listing itself with package_hd_art's listing format (the low-level reader), never from the
    plan."""
    import package_hd_art
    pngs: set[str] = set()
    for entry in listing.get("pictures", []):
        if "parts" in entry:
            pngs.update(str(part["file"]) for part in entry["parts"])
        else:
            pngs.add(str(entry["file"]))
    dds = {package_hd_art.bc3_name(e) for e in listing.get("pictures", []) if package_hd_art.uses_bc3(e)}
    return pngs, dds


def verify_hd_art_zips(patcher_zip: Path, prefix: str, records: list[dict], folder: Path) -> dict:
    """The smoke check of a release's HD art, from the zips themselves: every zip under GATE, the patcher zip
    included; each HD art zip the release manifest lists (`records`, its hd_art_downloads) is in `folder` with that
    size and SHA-256, and holds exactly the files the record lists, each with its size and SHA-256; every zip of a
    scale carries the same listing.json; each zip's files are in its scale's listing; and for every scale the HD art
    zips' files and the patcher zip's (under `prefix`) together are the listing's files exactly, none twice.
    Returns {scale: {"inside": the patcher zip's files of it, "zips": [its zips]}}; raises ValueError."""
    def under_gate(path: Path) -> None:
        size = Path(path).stat().st_size
        if size >= GATE:
            raise ValueError(f"{Path(path).name}: {size:,} bytes, at or over the gate of {GATE:,} bytes")

    under_gate(patcher_zip)
    places: dict[int, dict[str, list[str]]] = {}
    listings: dict[int, bytes] = {}
    summary: dict[int, dict] = {}
    with zipfile.ZipFile(patcher_zip) as z:
        for name in z.namelist():
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            rel = name[len(prefix):]
            scale = _hd_art_scale(rel)
            if scale is None:
                continue
            summary.setdefault(scale, {"inside": 0, "zips": []})
            if rel == f"hd_art/{scale}x/listing.json":
                listings[scale] = z.read(name)
                continue
            places.setdefault(scale, {}).setdefault(rel, []).append(Path(patcher_zip).name)
            summary[scale]["inside"] += 1
    for record in records:
        name, scale = record["name"], record["scale"]
        path = Path(folder) / name
        if not path.is_file():
            raise ValueError(f"{name}: missing beside {Path(patcher_zip).name}")
        under_gate(path)
        if path.stat().st_size != record["size"] or _zip_file_sha256(path) != record["sha256"]:
            raise ValueError(f"{name}: not the zip the release manifest lists (size or SHA-256)")
        summary.setdefault(scale, {"inside": 0, "zips": []})["zips"].append(name)
        listing_rel = f"hd_art/{scale}x/listing.json"
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if sorted(names) != sorted(record["files"]):
                raise ValueError(f"{name}: its files are not the ones the release manifest lists")
            if listing_rel not in names:
                raise ValueError(f"{name}: has no listing.json")
            for member in names:
                data = z.read(member)
                if {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()} != record["files"][member]:
                    raise ValueError(f"{name}: {member} is not the file the release manifest lists")
                if _hd_art_scale(member) != scale:
                    raise ValueError(f"{name}: {member} is not {scale}x art")
                if member == listing_rel:
                    if listings.setdefault(scale, data) != data:
                        raise ValueError(f"{name}: its listing.json is not the one the other {scale}x zips carry")
                    continue
                places.setdefault(scale, {}).setdefault(member, []).append(name)
    for scale in sorted(summary):
        if scale not in listings:
            raise ValueError(f"hd_art/{scale}x has no listing.json")
        try:
            pngs, dds = hd_art_listing_files(json.loads(listings[scale].decode("utf-8")))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"hd_art/{scale}x/listing.json cannot be read: {exc}") from exc
        base = f"hd_art/{scale}x/"
        listed = {base + f for f in pngs}
        allowed = listed | {base + f for f in dds}
        found = places.get(scale, {})
        stray = sorted(rel for rel in found if rel not in allowed)
        if stray:
            raise ValueError(f"{scale}x: not in its listing.json: {', '.join(stray[:5])} "
                             f"(in {', '.join(sorted({w for r in stray for w in found[r]}))})")
        twice = sorted(rel for rel, where in found.items() if len(where) > 1)
        if twice:
            raise ValueError(f"{scale}x: in more than one zip: " + ", ".join(
                f"{rel} ({', '.join(found[rel])})" for rel in twice[:5]))
        missing = sorted(listed - set(found))
        if missing:
            raise ValueError(f"{scale}x: its listing.json names files no zip holds: {', '.join(missing[:5])}")
    return {scale: summary[scale] for scale in sorted(summary)}


def _verify_hd_art(zip_path: Path, root: str, base: str, manifest: dict) -> tuple[dict, frozenset[str]]:
    """verify_hd_art_zips for this archive and the HD art zips its manifest lists (hd_art_downloads) beside it.
    Returns ({scale: {"inside", "zips"}}, the HD art zips' files as ZIP-root runner paths)."""
    records = manifest.get("hd_art_downloads", [])
    if not isinstance(records, list) or any(not isinstance(r, dict) or not isinstance(r.get("files"), dict)
                                            or not isinstance(r.get("name"), str) for r in records):
        _fail("manifest hd_art_downloads must be a list of zip records")
    try:
        summary = verify_hd_art_zips(zip_path, base + "/", records, zip_path.parent)
        packs = hd_art_pack.check_release(zip_path, base + "/")
        if set(packs) & set(summary):
            raise ValueError(f"a scale ships twice: {sorted(set(packs) & set(summary))}")
        summary |= packs
    except (KeyError, TypeError, zipfile.BadZipFile) as exc:
        _fail(f"HD art: {exc!r}")
    except ValueError as exc:
        _fail(f"HD art: {exc}")
    folder = base[len(root) + 1:] + "/" if base != root else ""
    elsewhere = frozenset(folder + rel for record in records for rel in record["files"])
    return {str(scale): row for scale, row in summary.items()}, elsewhere


def _verify_zip_inventory(zipped: zipfile.ZipFile, zip_path: Path) -> tuple[str, set[str]]:
    try:
        bad = zipped.testzip()
    except (OSError, zipfile.BadZipFile) as exc:
        _fail(f"ZIP CRC/integrity check failed: {exc}")
    if bad is not None:
        _fail(f"ZIP CRC check failed for {bad}")
    infos = zipped.infolist()
    if not infos:
        _fail("ZIP is empty")
    names = [info.filename for info in infos]
    folded = [name.casefold() for name in names]
    if len(folded) != len(set(folded)):
        _fail("ZIP contains case-insensitive duplicate member names")
    for info in infos:
        name = info.filename
        if not name or "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
            _fail(f"ZIP member is unsafe: {name!r}")
        parts = name.split("/")
        if any(part in ("", ".", "..") for part in parts):
            _fail(f"ZIP member is not normalized: {name!r}")
        if stat.S_ISLNK((info.external_attr >> 16) & 0xFFFF):
            _fail(f"ZIP symlink member is forbidden: {name}")
    roots = {name.split("/", 1)[0] for name in names}
    if len(roots) != 1:
        _fail(f"ZIP must contain exactly one top-level root, found {sorted(roots)!r}")
    root = next(iter(roots))
    if root != zip_path.stem:
        _fail(f"ZIP root {root!r} does not match archive stem {zip_path.stem!r}")
    if any(not name.startswith(root + "/") for name in names):
        _fail("ZIP contains a member outside its sole top-level root")
    return root, set(names)


def verify_archive(
    zip_path: Path | str,
    identities_path: Path | str | None = None,
    require_complete: bool = False,
    require_files_folder: bool = False,
) -> dict:
    """Verify one explicit archive and return a compact evidence summary.

    The executable contract is the archive's own, not whatever the matrix
    builds today.  A release is a finished artifact: B174, B174.1 and B176
    each correctly shipped the 19 combinations that existed when they were
    built, so checking them against the current 32-combination matrix would
    report every retained archive as broken and, worse, teach people that a
    failing verifier is normal.  When an identities file is supplied it pins
    that release's combinations and is used as the contract; those
    combinations must still all be ones the matrix knows how to build, so a
    hand-edited identities file cannot invent a combination or quietly drop
    one and pass.

    Completeness -- that a *new* release covers every combination the matrix
    can build -- is what require_complete asks for.  It is set by
    --require-identities, because that flag is advertised as the release gate
    by this tool's help and by export_release_bundle.py; without it, a
    truncated bundle whose identities file omitted the same combination would
    authenticate cleanly through the advertised path and only be caught by
    gate_release_zip.py.  Verifying a retained older release is the case that
    must not demand completeness, and that path does not pass the flag.
    """
    path = Path(zip_path)
    archive_path = path
    if not path.is_file():
        _fail(f"ZIP does not exist: {path}")
    identities = (
        _load_variant_identities(Path(identities_path))
        if identities_path is not None
        else None
    )
    with zipfile.ZipFile(path) as zipped:
        root, names = _verify_zip_inventory(zipped, path)
        if identities is not None:
            requirements = frozenset(identities)
        else:
            requirements = _tracked_contract_for(root) or EXECUTABLE_VARIANT_REQUIREMENTS
        if require_complete and requirements != EXECUTABLE_VARIANT_REQUIREMENTS:
            missing = sorted(sorted(x) for x in EXECUTABLE_VARIANT_REQUIREMENTS - requirements)
            extra = sorted(sorted(x) for x in requirements - EXECUTABLE_VARIANT_REQUIREMENTS)
            _fail(
                "release does not cover every combination the matrix builds; "
                f"missing={missing} unexpected={extra}"
            )
        base, files_prefix = _bundle_layout(names, root, require_files_folder)
        manifest_bytes = _read_member(zipped, names, base, "manifest.json", "manifest")
        try:
            manifest = json.loads(manifest_bytes)
        except json.JSONDecodeError as exc:
            _fail(f"manifest.json is invalid JSON: {exc}")
        if not isinstance(manifest, dict):
            _fail("manifest.json must be an object")

        targets = _dict_list(manifest.get("target_files"), "manifest target_files")
        target = [record for record in targets if str(record.get("path", "")).casefold() == "virtual families 2.exe"]
        if len(target) != 1 or target[0].get("size") != TARGET_SIZE or str(target[0].get("sha256", "")).lower() != TARGET_SHA256:
            _fail("manifest target fingerprint is not the pinned vanilla Virtual Families 2.exe")

        settings = _dict_list(manifest.get("settings"), "manifest settings")
        setting_id_values = [item.get("id") for item in settings]
        if any(not isinstance(setting_id, str) or not setting_id for setting_id in setting_id_values):
            _fail("manifest settings contain a missing or invalid ID")
        setting_ids = set(setting_id_values)
        if len(setting_ids) != len(settings):
            _fail("manifest settings contain duplicate IDs")
        if CORE_ONLY_SETTINGS & setting_ids:
            _fail(f"core-only settings are incorrectly advertised as toggles: {sorted(CORE_ONLY_SETTINGS & setting_ids)}")
        if ABSENT_ZERO_RECORD_SETTINGS & setting_ids:
            _fail(f"zero-record settings are incorrectly advertised: {sorted(ABSENT_ZERO_RECORD_SETTINGS & setting_ids)}")

        assets = _dict_list(manifest.get("asset_patches"), "manifest asset_patches")
        posts = _dict_list(manifest.get("post_asset_patches"), "manifest post_asset_patches")
        all_records = assets + posts
        record_settings = {
            req
            for index, record in enumerate(all_records)
            for req in _requires(record, f"manifest patch record {index}")
        }
        if not ABSENT_ZERO_RECORD_SETTINGS.isdisjoint(record_settings):
            _fail("zero-record setting appears in an asset or post record")
        if NATIVE_CORE_SETTINGS & record_settings:
            _fail("native core setting appears in an asset or post record")
        if CORE_ONLY_SETTINGS & record_settings:
            _fail(f"core-only setting appears in an asset or post record: {sorted(CORE_ONLY_SETTINGS & record_settings)}")
        if set(RUNNER_WRITTEN_SETTINGS) & record_settings:
            _fail(f"runner-written setting appears in an asset or post record: "
                  f"{sorted(set(RUNNER_WRITTEN_SETTINGS) & record_settings)}")
        runner_written = set(RUNNER_WRITTEN_SETTINGS) & setting_ids
        for setting_id in sorted(runner_written):
            runner, lines, through = RUNNER_WRITTEN_SETTINGS[setting_id]
            text = _read_member(zipped, names, root, files_prefix + runner,
                                f"runner for {setting_id}").decode("utf-8", "replace")
            missing_lines = [line for line in lines if line not in text]
            if missing_lines:
                _fail(f"runner-written setting {setting_id}: {runner} does not hold {missing_lines}")
            code = _read_member(zipped, names, root, files_prefix + "offline_vf2_patcher.py",
                                f"runner for {setting_id}").decode("utf-8", "replace").replace("\r\n", "\n")
            missing_code = [line for line in RUNNER_WRITTEN_CODE[setting_id] if line not in code]
            if missing_code:
                _fail(f"runner-written setting {setting_id}: offline_vf2_patcher.py does not act on it: no {missing_code}")
            if through not in record_settings:
                _fail(f"runner-written setting {setting_id} works through {through}, which has no asset/post record")
        zero_record_settings = {"core_assets"} | NATIVE_CORE_SETTINGS | runner_written
        if setting_ids - zero_record_settings - record_settings:
            _fail(f"advertised setting has no reachable asset/post record: {sorted(setting_ids - zero_record_settings - record_settings)}")
        if record_settings - setting_ids:
            _fail(f"asset/post record requires an unknown setting: {sorted(record_settings - setting_ids)}")
        native_summary = manifest.get("export_summary", {}).get("native_core_settings", [])
        if not isinstance(native_summary, list) or set(native_summary) != NATIVE_CORE_SETTINGS & setting_ids:
            _fail("manifest native core setting evidence does not match advertised native settings")

        exe_records = [record for record in assets if str(record.get("source_path", "")).lower().endswith(".exe")]
        if len(exe_records) != len(requirements):
            _fail(
                f"expected {len(requirements)} executable "
                f"variants, found {len(exe_records)}"
            )
        _reject_executable_variant_hash_collisions(exe_records)
        exe_hashes: set[str] = set()
        for requires in requirements:
            matching = [
                record
                for record in exe_records
                if frozenset(_requires(record, "executable record")) == requires
            ]
            if len(matching) != 1:
                _fail(f"missing or ambiguous executable variant for {sorted(requires)}")
            record = matching[0]
            source = record.get("source_path")
            if not isinstance(source, str) or not source.lower().endswith(".exe"):
                _fail(f"executable variant {sorted(requires)} has no source path")
            # Identity is checked against the bytes actually in the ZIP rather
            # than a hash frozen at some past release.
            _verify_file_record(zipped, names, base, record, f"executable {source}")
            if identities is not None:
                expected_sha, expected_size = identities[requires]
                if (
                    str(record.get("source_sha256", "")).lower() != expected_sha
                    or record.get("source_size") != expected_size
                ):
                    _fail(
                        f"executable for {sorted(requires)} is not the binary the "
                        f"build compiled for that combination ({source})"
                    )
            if (
                str(record.get("expected_target_sha256", "")).lower() != TARGET_SHA256
                or record.get("expected_target_size") != TARGET_SIZE
            ):
                _fail(f"executable target identity mismatch for {source}")
            exe_hashes.add(str(record.get("source_sha256", "")).lower())

        renovation_records = [
            record
            for record in assets
            if "mobile_renovations" in _requires(record, "asset record")
            and str(record.get("file_path", "")).startswith("Images/MobileRenovations/")
            and str(record.get("source_path", "")).lower().endswith(".png")
        ]
        if len(renovation_records) != 35:
            _fail(f"expected 35 mobile renovation PNG records, found {len(renovation_records)}")
        for record in renovation_records:
            if not str(record.get("file_path", "")).startswith("Images/MobileRenovations/") or record.get("remove_when_disabled") is not True:
                _fail("mobile renovation record has the wrong destination or removal policy")
            _verify_file_record(zipped, names, base, record, "mobile renovation")

        no_ai_records = [
            record
            for record in assets
            if "no_ai_icons" in _requires(record, "asset record")
        ]
        if "no_ai_icons" in setting_ids:
            if len(no_ai_records) != 15:
                _fail(f"expected 15 No AI Icons records, found {len(no_ai_records)}")
            for record in no_ai_records:
                requires = frozenset(_requires(record, "No AI Icons record"))
                if requires != frozenset({"core_executable", "cheat_upgrades", "no_ai_icons"}):
                    _fail("No AI Icons record has the wrong dependency set")
                # Its own name: `path` is the archive, which the HD art check below reads (B213's gate once got the
                # last record's file_path there and crashed on its first release with hd_art_downloads).
                icon_path = str(record.get("file_path", ""))
                if not icon_path.startswith("Images/cheat_") or not icon_path.endswith(".png"):
                    _fail("No AI Icons record has the wrong destination")
                if not record.get("restore_source_path") or record.get("restore_requires") != [
                    "core_executable", "cheat_upgrades"
                ]:
                    _fail("No AI Icons record is missing its Cheat Upgrades restore gate")
                _verify_file_record(zipped, names, base, record, "No AI Icons replacement")
                _verify_file_record(
                    zipped,
                    names,
                    base,
                    {
                        "source_path": record["restore_source_path"],
                        "source_sha256": record["restore_source_sha256"],
                        "source_size": record["restore_source_size"],
                    },
                    "No AI Icons restore",
                )
        elif no_ai_records:
            _fail("No AI Icons records exist without the No AI Icons setting")

        sound_records = [record for record in assets if "mobile_sound_assets" in _requires(record, "asset record")]
        if len(sound_records) != 67:
            _fail(f"expected 67 mobile sound records, found {len(sound_records)}")
        restore_count = remove_count = 0
        for record in sound_records:
            _verify_file_record(zipped, names, base, record, "mobile sound")
            data = _read_member(zipped, names, base, record["source_path"], "mobile sound source")
            if not data.startswith(b"OggS"):
                _fail(f"mobile sound payload is not an OGG file: {record['source_path']}")
            has_restore = bool(record.get("restore_source_path"))
            removes = record.get("remove_when_disabled") is True
            if has_restore == removes:
                _fail("each mobile sound record must be exactly restoreable or removable")
            if has_restore:
                restore_count += 1
                restore = _read_member(zipped, names, base, record["restore_source_path"], "mobile sound restore")
                if len(restore) != record.get("restore_source_size") or _sha256(restore) != str(record.get("restore_source_sha256", "")).lower():
                    _fail("mobile sound restore identity does not match its manifest")
            else:
                remove_count += 1
        if (restore_count, remove_count) != (63, 4):
            _fail(f"expected 63 sound restores and 4 removals, found {restore_count} and {remove_count}")
        remove_paths = {record.get("file_path") for record in sound_records if record.get("remove_when_disabled") is True}
        if remove_paths != {f"Sounds/{name}.ogg" for name in SOUND_ROUTE_NAMES}:
            _fail(f"sound removal set is not the four routed sounds: {sorted(remove_paths)!r}")

        route_records = [record for record in posts if frozenset(_requires(record, "post-asset record")) == frozenset({"core_executable", "mobile_sound_assets"})]
        if len(route_records) != 4:
            _fail(f"expected four mobile sound route post records, found {len(route_records)}")
        seen_routes: set[str] = set()
        for record in route_records:
            variants = _dict_list(record.get("variants"), "mobile sound route variants")
            if not variants:
                _fail("mobile sound route variants must not be empty")
            note = str(variants[0].get("note", ""))
            route = next((name for name in SOUND_ROUTE_NAMES if f"{name}.wav" in note and f"{name}.ogg" in note), None)
            if route is None or route in seen_routes:
                _fail("mobile sound post routes are missing or duplicated")
            seen_routes.add(route)
            expected = (route + ".wav").encode("ascii")
            if len(variants) != len(exe_hashes) or {str(v.get("asset_sha256", "")).lower() for v in variants} != exe_hashes:
                _fail(f"mobile sound route {route} does not cover all executable variants")
            replacement = (route + ".ogg").encode("ascii")
            for variant in variants:
                expected_bytes = bytes.fromhex(str(variant.get("expected_asset_bytes", "")))
                replacement_bytes = bytes.fromhex(str(variant.get("replacement_bytes", "")))
                if expected_bytes not in {expected, replacement} or replacement_bytes != replacement:
                    _fail(f"mobile sound route {route} has incorrect byte replacement")
        if seen_routes != SOUND_ROUTE_NAMES:
            _fail("mobile sound post-route set is incomplete")

        referenced = _verify_every_asset_source(zipped, names, base, assets)
        _reject_unreferenced_payload(names, base, referenced)
        exe_bytes = {
            str(record.get("source_sha256", "")).lower(): zipped.read(
                _member_name(base, record["source_path"], "executable")
            )
            for record in exe_records
        }
        _verify_post_patch_targets(posts, exe_bytes, _executable_output_path(exe_records), setting_ids)

        export_summary = manifest.get("export_summary")
        if not isinstance(export_summary, dict):
            _fail("manifest export_summary must be an object")
        hd_art, hd_art_elsewhere = _verify_hd_art(archive_path, root, base, manifest)
        runner_files = _verify_runner_members(names, root, export_summary, files_prefix, hd_art_elsewhere)
        apply_runners = sorted(name for name in runner_files if APPLY_RUNNER_PATTERN.match(name))
        if len(apply_runners) != 1:
            _fail(
                "expected exactly one Apply_B<release>_Patcher.bat runner, found: "
                + (", ".join(apply_runners) if apply_runners else "none")
            )
        return {
            "zip": str(archive_path),
            "root": root,
            "patcher_files_folder": files_prefix.rstrip("/") or None,
            "members": len(names),
            "target_sha256": TARGET_SHA256,
            "executable_variants": len(requirements),
            "variant_identities_authenticated": identities is not None,
            "executable_variants": len(exe_records),
            "renovation_assets": len(renovation_records),
            "sound_assets": len(sound_records),
            "sound_restores": restore_count,
            "sound_removals": remove_count,
            "sound_routes": len(route_records),
            "hd_art": hd_art,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip_path", type=Path, help="explicit offline patcher ZIP to verify")
    parser.add_argument(
        "--identities",
        type=Path,
        help=(
            "compiled variant identities from the matrix build "
            "(work/export_release_variant_identities.py). Without this the "
            "executables are only checked for internal consistency, because "
            "the manifest is written by the same tool as the payload."
        ),
    )
    parser.add_argument(
        "--require-identities",
        action="store_true",
        help=(
            "fail unless --identities is supplied, and require the release to "
            "cover every combination the matrix builds; use this when gating a "
            "release"
        ),
    )
    parser.add_argument(
        "--require-files-folder",
        action="store_true",
        help=(
            f"fail unless the patcher's own files are in {PATCHER_FILES_FOLDER!r} and only the .bat "
            "launchers, How to Use, the README and the Transparency Log sit at the top; the release "
            "gate passes this"
        ),
    )
    args = parser.parse_args()
    if args.require_identities and args.identities is None:
        parser.error("--require-identities was given without --identities")
    try:
        result = verify_archive(
        args.zip_path,
        args.identities,
        require_complete=args.require_identities,
        require_files_folder=args.require_files_folder,
    )
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
