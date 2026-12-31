#!/usr/bin/env python3
"""Export an offline VF2 patch bundle from a generated build folder.

The bundle format is consumed by ``offline_vf2_patcher.py``. It contains a
manifest plus payload files, but not build outputs, caches, or extracted bulk
assets committed to git.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vf2_difficulty_sliders as difficulty_sliders  # noqa: E402


SOURCE_DIR = Path(__file__).resolve().parent
# HD Graphics' pre-made art in the repository (assets/hd_art/vf2/<k>x), shipped beside the patcher as hd_art/<k>x.
HD_ART_SOURCE = SOURCE_DIR.parent / "assets" / "hd_art" / "vf2"
# --hd-art-packs: the folder of the packs made from it (src/hd_art_pack.py build) and of their decoders
# (runtime/native/build_hdart.bat). A release ships those instead, as hd_art/<k>x.hdart. None: the art's own folders.
HD_ART_PACKS: Path | None = None
# The files the GUI imports beside offline_vf2_patcher_gui.py (the Tools tab, Back Up / Restore Saves and the
# How to Use guides). Each ships in the bundle root next to the GUI; the GUI does not start without them.
GUI_TOOL_FILES = (
    # Finds Python for the two launchers, and offers to install it and numpy (the Virtual Families 1 patcher's too).
    "find_python.bat",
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
    "vf2_reconcile.py",      # the read-only reconciliation of a family's records, logs and files (its report)
    "vf2_reconcile_view.py",  # its one line in every family window (worker thread), and the report written
    "vf2_answered_questions.py",  # the reconciliation's answered questions (vf2_reconcile and the Tools tab import it)
    "vf2_close_check.py",    # Check logs automatically: the check when the game closes (vf2history_b200.dll starts it)
    "vf2_save_folder.py",    # Save Folder: where each copy saves (the Virtual Villagers patcher's approach)
    "vf2_save_folder_window.py",    # Save Folder: its window (Tools tab)
    "vf2_long_paths.py",     # the \\?\ form of every file call of the patcher and its tools (a save folder past MAX_PATH)
    "vf2_save_layout.py",    # one folder per save: where each save's data file is read and written (its router)
    "vf2_short_names.py",    # the move of a save folder's files to their short names (Move Files to Save Folders)
    "vf2_tree_last_names.py",  # Repair Saves & Logs: give last names to everyone in the family tree
    "vf2_retro_renames.py",  # Repair Saves & Logs: Renamed records the previous save and backups prove
    "vf2_cut_names.py",      # Repair Saves & Logs: restore names the Details screen cut short
    "vf2_missing_joins.py",  # Repair Saves & Logs: Birth, Arrived and Marriage records with none written
    "vf2_custom_stuff.py",         # Custom Stuff: the player's own names, likes and dislikes, the checks and the copies
    "vf2_custom_stuff_window.py",  # Custom Stuff: its window (Tools tab)
    "vf2_number_names.py",   # Repair Saves & Logs and the Family Tree Maker: number duplicate names in the save
    "vf2_backup_details.py",         # Details... (Restore Saves, Back Up Saves): what a backup holds, read-only
    "vf2_backup_details_window.py",  # its Backups window
    "vf2_revive.py",         # Revive Records: the snapshots of the family members who died
    "vf2_last_names.py",     # Last Names: the rules, the pool and the window's renames (the Last Names DLL's record)
    "vf2_looks_files.py",    # Original Looks / Gender Presentation files: renames follow (Last Names, Repair)
    "vf2_difficulty_sliders.py",   # the eleven Difficulty Sliders: the patcher and the GUI read its table
    "vf2_skin_tones.py",     # Skin Tones: the window's file reader/writer (the Skin Tones DLL's tones file)
    "vf2_skin_art.py",       # Skin Tones: the recolour (the DLL's, in Python) and the ten-tone "?" preview
    "vf2_skin_masks.json",   # Skin Tones: what each shipped mask was made from (the preview's check; numbers only)
    "vf2_custom_events.py",  # Custom Events: the format, its checks, the Content Filters and the compiler
    "vf2_more_events.py",    # More Events: its forty events (built into the Custom Events DLL) and Game Mechanics
    "vf2_custom_event_library.py",   # Custom Event Library: the window that writes the Custom Events folder's events
    "Custom Events/Example Custom Event (example, off).txt",   # Custom Events: the players' folder, its one example (off)
    "vf2_game_mechanics.py",
    "vf2_game_mechanics_window.py",
    "vf2_game_mechanics_family.py",
    "vf2_save_reader.py",
    "vf2_game_text.py",          # the one text rule every save and log reader / writer uses
    "vf2_names.py",              # names longer than their save field: the Names files (docs/UNICODE_TEXT.md)
    "vf2_unicode_tables.py",     # its Unicode tables (the Unicode text DLL has the same ones)
    "vf2_line_break.py",         # its line breaking next to scripts written without spaces (UAX #14, the DLL has the table)
    "vf2_glyph_render.py",       # Game Font Text: characters the game fonts lack, drawn in their style (GDI)
    "vf2_glyph_maker.py",        # Game Font Text: the patcher-made letters
    "vf2_glyph_color.py",        # Game Font Text: colour emoji (Direct2D), as the Unicode text DLL draws them
    "vf2_emoji.py",              # Game Font Text: which characters are colour emoji
    "vf2_shaping.py",            # its shaped and right-to-left runs (the Unicode text DLL has the same rule)
    "vf2_screen_edge.py",        # Translations: the screen's width check and Wrap to fit (the DLL's rule)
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
    # The Family Tree Maker (the Tools tab's link): the family, the log and tree file readers, the picture, the
    # editor, and the owner's backgrounds and logos beside them (FAMILY_TREE_ASSETS).
    "vf2_genealogy.py",
    "vf2_family_history.py",
    "vf2_tree_memory.py",
    "vf2_sex_changes.py",         # the Sex Changes file: one person across a sex change
    "vf2_family_tree.py",
    "vf2_family_tree_window.py",
    "vf2_member_info.py",
    "vf2_family_roster.py",       # Write Family Roster (the Tools tab and the Family Tree Maker's Tools menu)
    "vf2_relationships.py",
    "vf2_line_colours.py",
    "vf2_tree_editor_tools.py",
    "vf2_scrollbars.py",          # the scroll bars on every list in the Tools tab's windows
    "scroll_both.py",             # both scroll bars on every window (the Virtual Villagers patcher's, byte for byte)
    "vf2_gdiplus.py",
    # The Picture Maker (the Tools tab's link): the window, the people drawn as the game draws them, the link
    # points from the game's own CAnimManager tables, and the pictures (no game art: it is read from the game).
    "vf2_picture_maker.py",
    "vf2_my_pictures.py",        # My pictures: your own picture in place of one of the game's (a modded copy)
    "vf2_my_pictures_tab.py",    # My pictures: the Picture Maker's tab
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
    "vf2_upscaled_art.py",     # Picture Studio's Upscaled Art 4x: where the bundled 4x art is
    "vf2_picture_preview.py",
    # HD Graphics' art installer (the Virtual Villagers Fun Patcher's src/package_hd_art.py, byte for byte;
    # tests/test_b200_hd_renderer.py): installs the HD art for the chosen scale beside vf2sharp_b200.dll.
    "package_hd_art.py",
    # The same for a release, whose art comes as packs (hd_art/<k>x.hdart): needs nothing but Python.
    "hd_art_pack.py",
    # The picture kit (the Fish and Plant Tycoon Fix Patcher's, byte for byte; tests/test_picture_kit.py):
    # waifu2x, Upscaled Art, Picture Studio's Upscaled Art 4x, the Upscaling tab's styles and "Sharp Picture.ini".
    "picture_kit/__init__.py",
    "picture_kit/__main__.py",
    "picture_kit/studio.py",
    "picture_kit/styles.py",
    "picture_kit/upscaled_art.py",
    "picture_kit/waifu2x.py",
    "picture_kit/filter_preview.py",
    "picture_kit/hd_art.py",
    "picture_kit/SHA256SUMS",
) + tuple(f"family_tree_backgrounds/{name}" for name in (
    "blue-board-on-wood.png",
    "blue-island.png",
    "canvas-in-wood-frame.png",
    "city-in-the-mist.png",
    "green-tree.png",
    "island-in-the-sea.png",
    "mausoleum.png",
    "mountains-and-sea.png",
    "palms-at-sunset.png",
    "parchment-in-bamboo.png",
    "sand-in-black-frame.png",
    "starry-night.png",
    "sunset-over-the-sea.png",
    "tree-in-vines.png",
    "tree-on-the-rocks.png",
    "virtual-families-2-logo.png",
    "virtual-families-logo.png",
    "wood-and-magnifier.png",
    "deck-and-hose.png",
    "autumn-paving.png",
    "grass-and-acorns.png",
    "blue-rose.png",
    "garden-gate.png",
    "stone-patio.png",
    "seeds-and-trowel.png",
    "island-map.png",
    "aquarium-rock-arch.png",
    "aquarium-driftwood.png",
    "aquarium-coral.png",
    "fish-tycoon-logo.png",
    "plant-tycoon-logo.png",
))
ROOT = SOURCE_DIR.parent
DEFAULT_BASE_PAYLOAD = SOURCE_DIR / "vanilla_runtime_payload"
OFFICIAL_PE_STRUCTURES_FILE = SOURCE_DIR / "official_vf2_pe_structures.json"
DEFAULT_EXE_NAME = "Virtual Families 2.exe"
PATCHED_EXE_NAMES = (
    "Virtual Families 2 - Additive Mobile Furniture Pack.exe",
    "Virtual Families 2.exe",
)
BYTE_PATCH_CHUNK_SIZE = 256
ASSET_MODES = ("additive", "all", "full")
FINAL_PLAYTEST_DEFAULT_ON_SETTINGS = frozenset({
    "island_events",
    "holiday_ornaments_collection",
    "behavior_patches",
    "mobile_renovations",
    "mobile_sound_assets",
    "mobile_furniture_behaviors",
    "ai_generated_bathroom2_renovations",
    "time_controls",
    "family_history",
    "family_statistics",
    "last_names",
    "r_refreshes_store",
    "render_unicode_in_game_fonts",
    "copy_paste_text_boxes",
    "title_screen_player_name_box",
    "translations",
    "pick_an_event",
    "custom_events",
    "keep_game_log",
    "original_looks",
})
# number_names_automatically left this set on 17 December 2026, when its table default became OFF (the owner:
# "Off by default"; Owner's Defaults and Select All still tick it).
# revive left this set on 8 December 2026, when its table default became OFF (the Virtual Villagers patcher's
# Revive is off by default; the owner: "use the same defaults as vv").
# cheat_upgrades and expanded_flea_market left this set on 1 November 2026: every release bundle is
# exported with this profile, so listing them shipped both ON although the SETTINGS table had them OFF
# (the owner's rule: cheats off by default). The profile may only turn on what the table turns on;
# EveryPatchDefaultsOn pins that, and the release gate compares the shipped defaults with the table.
# up_to_28_children is Experimental: the final playtest profile leaves it off too, like Enable All.
# Empty by design. The owner's standing instruction is that a playtest ships
# with every patch on -- "make sure your playtests ship and compile with every
# single patch on. you have wasted too much of my life giving me playtests that
# have the stuff I need tested OFF and not even present in the playtest build."
#
# no_ai_icons used to be forced off here, from the B158 packaging profile that
# predates that instruction. It is an optional VISUAL REPLACEMENT rather than a
# feature -- it swaps the late Special Upgrade icon PNGs for non-AI artwork and
# restores the generated icons when switched off -- so forcing it off did not
# protect any functionality; it just meant the all-enabled playtest was not
# all-enabled.
#
# The sequencing exception in SETTINGS is deliberately NOT duplicated here.
# This set exists to override the table for the playtest profile, and the
# invisible-furniture swap must stay off in BOTH, so it belongs in the table's
# own exception list and not in this override.
FINAL_PLAYTEST_EXPLICITLY_DEFAULT_OFF_SETTINGS = frozenset()
FINAL_PLAYTEST_NATIVE_REQUIRES = [
    "core_executable",
    "behavior_patches",
    "cheat_upgrades",
    "holiday_ornaments_collection",
    "island_events",
    "mobile_renovations",
]
# Editing sources and backups that a build leaves in Images/ but the game never
# reads. .xcf is a GIMP project file; SDL_image cannot decode one, and nothing
# in the engine's asset tables names one. B176 shipped 30 of them: 49,028,504
# uncompressed bytes, 43,823,872 compressed -- 24.7% of that entire download.
#
# .jbf is a Paint Shop Pro browser thumbnail cache (B196 installed a 568,926-byte
# Images/pspbrwse.jbf into every game folder). .pngORIGINAL is the generator's
# build-side transparent backup of each Invisible* furniture image: the
# generator reads it from the BUILD to make the "Invisible Furniture -
# Transparent" set (sync_invisible_furniture_reference_sets), and that set is
# what the patcher installs; B196 also copied all 33 into Images/Furniture of
# the game, where nothing loads them. None of the three names appears in any
# of B196's 32 executables. Compared case-insensitively.
NON_RUNTIME_SOURCE_SUFFIXES = {".bak", ".xcf", ".jbf", ".pngoriginal"}

# Individual files a build leaves behind that are not game data. PkgInfo is a
# macOS application-bundle marker ("APPL????", 8 bytes); the Windows game has
# none, and B196 installed it as Assets/PkgInfo.
NON_RUNTIME_SOURCE_NAMES = {"pkginfo"}

# Working folders a build leaves inside Images/ that the game never reads. The
# engine loads Images/Upgrades/<name>.png; these two subfolders are the swap
# source and the restore backup for the Invisible Workspace Upgrades option.
# The exporter already installs the real swap flat from
# patcher_assets/optional_patches/invisible_workspace_upgrades and ships the
# same files under OptionalVisualMods, so copying the folders themselves put 61
# unreadable files into every install. B176 shipped 93 Images/Upgrades targets
# where only 32 are runtime.
NON_RUNTIME_SOURCE_DIRS = {
    ("Images", "Upgrades", "invisible images"),
    ("Images", "Upgrades", "original images"),
}


def is_non_runtime_source_path(rel) -> bool:
    """True when a build-relative path is an editing source, not runtime art."""
    if rel.suffix.lower() in NON_RUNTIME_SOURCE_SUFFIXES:
        return True
    if rel.name.lower() in NON_RUNTIME_SOURCE_NAMES:
        return True
    parts = tuple(rel.parts)
    return any(parts[: len(prefix)] == prefix for prefix in NON_RUNTIME_SOURCE_DIRS)



EXCLUDED_FULL_PAYLOAD_FILES = {
    "patch-manifest.json",
    "VF2_INTERNAL_WORKINGS_SUMMARY.txt",
}
FULL_PAYLOAD_IMAGE_EXTENSIONS = {".bmp", ".jpg", ".jpeg", ".png"}
FULL_PAYLOAD_ALWAYS_INCLUDE_DIRS = {
    "OptionalVisualMods",
    "Original Virtual Families 2 Assets",
    "OptionalSongMods",
}
LOCKED_GENERATION_FRAME_COUNT = 29
LOCKED_GENERATION_CELL_WIDTH = 30
LOCKED_GENERATION_CELL_HEIGHT = 46
DEFAULT_GENERATION_LOCK_SOURCE_DIR = SOURCE_DIR / "assets" / "generation_locks"
OPTIONAL_PATCH_ASSET_DIR = ROOT / "patcher_assets" / "optional_patches"
VF3_LIVING_ROOM_BATCH_02_FILES = {
    "SofaPlaid",
    "CouchPlaid",
    "CouchFlowers",
    "CouchStriped",
    "SofaStriped",
    "FloweredLoveseat",
}
SOURCE_ONLY_PAYLOAD_DIRS = FULL_PAYLOAD_ALWAYS_INCLUDE_DIRS
DESKTOP_RUNTIME_SOURCE_FILENAME_RE = re.compile(
    r"DESKTOP-[A-Za-z0-9]+",
    re.IGNORECASE,
)
OPTIONAL_SONG_SOURCE_DIR = Path("OptionalSongMods")
OPTIONAL_SONG_TARGET_DIR = Path("Sounds")
DEFAULT_OPTIONAL_SONG_MODS_SOURCE = OPTIONAL_PATCH_ASSET_DIR / "optional_song_mods" / "OptionalSongMods"
MOBILE_SOUND_ASSET_SOURCE_DIR = OPTIONAL_PATCH_ASSET_DIR / "mobile_sound_assets"
LOUDER_PET_SOUNDS_SOURCE_DIR = OPTIONAL_PATCH_ASSET_DIR / "louder_pet_sounds"
# file: (the game's own SHA-256, the louder one's); work/louder_pet_sounds.py made the louder ones
LOUDER_PET_SOUNDS = {
    "sfx_catmeow.ogg": ("a04f3b8aa0bc7baeedc5d6234b59046848ca73a872bac018198c0d1901fd9f6a",
                        "d73fdd572fb79918b0880db7ed9cb55450033ee6e6eb9f7fdb6203c584d53258"),
    "sfx_catmeow_2.ogg": ("222087c17e3cb7705b5d76aa6042af4dbff25e5d7b32d8a21461b82f19d4aa8c",
                          "d97394bc5ce1ece383d1b5fb1e0eacb04ac245d5b82942654347faf769778a0c"),
    "sfx_catmeow_3.ogg": ("e93c5dfc544dc4e5dcb461cd881a618da0a4c9d510ec4f00565e547096f5373f",
                          "07877d25594c34ed454335c541a1f7ba77d527711c8ae6963821745dd6a98b5e"),
    "sfx_catmeow_4.ogg": ("72743c270e3b1afeaa563475f827becb10c71b9c490a56f81b1ea51dda5d69f8",
                          "d2255fb4ac5f1908c4da311b714f30da9020edb653e7c6012bc4db495d03b5a3"),
    "sfx_catmeow_5.ogg": ("30ca6d4a5e7f2d08d540248002d9b705746be26c8091bd859bfcba31be4e75b4",
                          "e81b33c6d3d887edc6e8d6bc14c8cb220587bcdc262a4c41d5ad5f1ae87c186c"),
    "sfx_dog.ogg": ("1fe3688cb4ee5214678fda3e2cae84f25584e2dea3126c038326ff29ada42d36",
                    "dfcb5b8c7157644a974fc0353073d4793a92e84bc796b4b03352e60d3225ee89"),
    "sfx_dog_2.ogg": ("c0ebd51ee72180f83049205e9469256c887b8388221fb613cbc90c346c224a7c",
                      "9168d5ae56e571ecbd5e16009dcc34f070bb887e8a3d10cb3e63cda830bff7f2"),
    "sfx_dog_3.ogg": ("133e4a67eeafd65fdbe78ef9a8ef118ee89e7b9e5e286279627e3c1711ae4747",
                      "fa8d55dc23e1d9bc8212dbad3a82db88cf8fb9cc764256e5232d35f4f8b393e5"),
    "sfx_dog_4.ogg": ("80d693775c5346d0e56c8ca4014a4a9f15bac7ed3a1aaae861c87cddcd040dad",
                      "40834064284051805e4029371d1e2591473bb90d8de89d865a3445fa97ad6fc6"),
    "sfx_dog_5.ogg": ("1e2acea15ebfc207a88246ee2b5ee67b5609a64df5be9a24e6590fd6fa2411e3",
                      "337f4c67ccf107575dc4a890c4619da051c717ffb2430b084f526e20bf69dded"),
    "sfx_dog_6.ogg": ("5c9303ee371f25deffa4b7745b0283be3a9d9bc0b89bc14c0bd1eb5672b6d4fe",
                      "b28c96ff2c0bd214bc1111dd77bb38b1a934aa29d95561dfca05a43bb25aebf8"),
    "sfx_dog_7.ogg": ("e98506f96097e571741a63d5e45c2e42076b72747090c75ead3ce20bf3319c72",
                      "fab473e4f046e39a47e98bf0771b31ed8d1617f63579c20a71993b5988f7cd15"),
    "sfx_dog_8.ogg": ("a77d351a8b1a90ff2e574386912d8b24f18872d56e5f05f0ec2f0789ef0ef7c9",
                      "1e1c37e15af25e62c926a32895c8c0cc79011a53e51acee906e763030b96fde9"),
    "sfx_dog_9.ogg": ("58ec06b2027ce3d96fb5ba1de231e5d7bb21bc3460f4d5c99d0c3212691eee40",
                      "1adae8647fcae87d771a1263e061768d405555c5472458aa7889d474c727f1dc"),
    "sfx_hamster.ogg": ("24c51552c1a8963e57f7e75c66761d42bda12d737db320623d5399ebd8b9280c",
                        "e3901155e41fdb18f6e5d7df706f430321ddd26121dee4add6ac7e8bcf49d76e"),
    "sfx_lizard.ogg": ("1fa454ef5f58110da4d6decf80d12156ecb172f1fba260617ccac6b50f5634f1",
                       "4f7b7bf84234467adaa662e82d5a2d496a8fdee0b61fde11593bd905e7c242b0"),
    "sfx_spider.ogg": ("7cc81d14c8603b8f4b76a4d0608cc13c9c0dbcee590167465c507e4acf69d6df",
                       "a08dad66556e7264673d34243a694aa79843463d04a2b224e261114da9514894"),
}
MOBILE_SOUND_PARITY_CONTRACT = ROOT / "data" / "vf2" / "mobile-sound-parity-contract.json"
NO_AI_ICON_SOURCE_DIR = OPTIONAL_PATCH_ASSET_DIR / "no_ai_icons"
AI_BATHROOM2_SOURCE_DIR = OPTIONAL_PATCH_ASSET_DIR / "ai_generated_bathroom2_renovations"
AI_BATHROOM2_OPTIONAL_FOLDER = "2nd Bathroom Mobile-Style Renovations (AI-Generated Art Warning)"
# These are optional visual replacements for the late Cheat Upgrades rows.
# They intentionally target the existing generated icon filenames so the
# default icon payload remains the restore source when the setting is off.
NO_AI_ICON_TARGETS = (
    "cheat_fill_house_messes.png",
    "cheat_clean_house.png",
    "cheat_fill_yard_weeds.png",
    "cheat_clean_garden.png",
    "cheat_max_sock_pile.png",
    "cheat_no_sock_pile.png",
    "cheat_marriage_email.png",
    "cheat_next_babies_male.png",
    "cheat_next_babies_female.png",
    "cheat_force_pregnancy.png",
    # The current Fix all house malfunctions row (item 0x12D) uses the
    # existing reset-achievements icon as its restore target.  The supplied
    # replacement is the distinct Resort Improvement art below.
    "cheat_reset_achievements.png",
    "cheat_trophy_gold2x.png",
    "cheat_next_pregnancy_singleton.png",
    "cheat_next_pregnancy_twins.png",
    "cheat_next_pregnancy_triplets.png",
)
NO_AI_ICON_REPLACEMENT_FILES = {
    # This normalized 90x90 file was generated by work/build_no_ai_icons.py
    # from the tracked source_art/Icon_Resort_Improvement.png input.
    "cheat_reset_achievements.png": "cheat_fix_malfunctions.png",
    "cheat_trophy_gold2x.png": "cheat_trophy_gold2x.png",
}
NO_AI_ICON_REPLACEMENT_PROVENANCE = {
    "cheat_reset_achievements.png": "patcher_assets/optional_patches/no_ai_icons/source_art/Icon_Resort_Improvement.png",
    "cheat_trophy_gold2x.png": "patcher_assets/optional_patches/no_ai_icons/source_art/trophy_gold2x.png",
}
try:
    _mobile_sound_contract = json.loads(MOBILE_SOUND_PARITY_CONTRACT.read_text(encoding="utf-8"))
    _mobile_sound_rows = _mobile_sound_contract["sound_records"]
except (OSError, KeyError, json.JSONDecodeError) as exc:
    raise RuntimeError(f"Unable to load mobile sound parity contract: {MOBILE_SOUND_PARITY_CONTRACT}") from exc
if not isinstance(_mobile_sound_rows, list) or len(_mobile_sound_rows) != 67:
    raise RuntimeError("Mobile sound parity contract must contain exactly 67 records")
MOBILE_SOUND_ASSET_FILES = tuple(row["mobile_obb"]["asset_name"] for row in _mobile_sound_rows)
MOBILE_SOUND_ASSET_PINS = {
    row["mobile_obb"]["asset_name"]: row["mobile_obb"]["sha256"]
    for row in _mobile_sound_rows
}
MOBILE_SOUND_PC_FILENAMES = {
    row["mobile_obb"]["asset_name"]: row["pc_sound_obj"]["filename"]
    for row in _mobile_sound_rows
}
if len({name.lower() for name in MOBILE_SOUND_ASSET_FILES}) != 67:
    raise RuntimeError("Mobile sound parity contract contains duplicate asset names")
MOBILE_SOUND_ROUTE_PINS = {
    "beaker.wav": ("beaker.ogg", "0xee3b"),
    "Child3.wav": ("Child3.ogg", "0xf3cd"),
    "Child7.wav": ("Child7.ogg", "0xf431"),
    "Child8.wav": ("Child8.ogg", "0xf44a"),
}
MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR = (
    OPTIONAL_PATCH_ASSET_DIR / "mobile_furniture_behaviors" / "pc_fmaps"
)
MOBILE_CHAISE_FMAP_FILES = (
    "Chaise_blue.png.fmap",
    "Chaise_brown.png.fmap",
    "Chaise_green.png.fmap",
    "Chaise_red.png.fmap",
)
MOBILE_PATIO_UMBRELLA_FMAP_FILE = "Patio_umbrella.png.fmap"
MOBILE_BIRTHDAY_FMAP_FILES = (
    "Birthday_banner.png.fmap",
    "Balloons_birthday.png.fmap",
    "Birthday_cake.png.fmap",
    "Birthday_presents.png.fmap",
)
MOBILE_HOLIDAY_FMAP_FILES = (
    "CandleOnHolder.png.fmap",
    "ChristmasTree1.png.fmap",
    "ChristmasTree2.png.fmap",
    "Dreidel.png.fmap",
    "GlassOfEggnog.png.fmap",
    "Gnome1.png.fmap",
    "Gnome2.png.fmap",
    "Gnome3.png.fmap",
    "Gnome4.png.fmap",
    "Gnome5.png.fmap",
    "Menorah.png.fmap",
    "PenguinDecoration.png.fmap",
    "PlateOfCookies.png.fmap",
    "PolarBearDecoration.png.fmap",
    "RedBow.png.fmap",
    "ReindeerDecoration.png.fmap",
    "SantaGardenDecoration.png.fmap",
    "SantaWallDecoration.png.fmap",
    "Snowman.png.fmap",
    "StockingLarge.png.fmap",
    "StockingSmall.png.fmap",
    "StringOfLeaves.png.fmap",
    "StringOfLights.png.fmap",
)
MOBILE_FURNITURE_BEHAVIOR_FMAP_FILES = (
    *MOBILE_CHAISE_FMAP_FILES,
    MOBILE_PATIO_UMBRELLA_FMAP_FILE,
    "Patio_table.png.fmap",
    "Picnic_table.png.fmap",
    *MOBILE_BIRTHDAY_FMAP_FILES,
    *MOBILE_HOLIDAY_FMAP_FILES,
)
SOURCE_BACKED_OPTIONAL_SETTINGS = {
    *difficulty_sliders.SETTING_IDS,
    difficulty_sliders.NEVER_FAILS_SETTING_ID,
    "unused_pets",
    "text_fixes",
    "fix_vanilla_game_bugs",
    "mobile_purchases",
    "store_scroll_bar",
    "allow_older_pregnancies",
    "same_sex_marriage",
    "older_villager_mortality",
    "invisible_upgrades_graphics",
    "optional_song_mods",
    "louder_pet_sounds",
    "mobile_furniture_behaviors",
    "white_birds",
    "transparent_menu_bar",
    "transparent_store_bar",
    "transparent_decor_tab",
    "custom_lorsieab2_map_images",
    "optional_visual_mod_graphics",
    "island_events",
    "holiday_ornaments_collection",
    "behavior_patches",
    "mobile_renovations",
    "mobile_sound_assets",
    "cheat_upgrades",
    "no_ai_icons",
    "ai_generated_bathroom2_renovations",
    "time_controls",
    "up_to_28_children",
    "family_history",
    "family_statistics",
    "last_names",
    "number_names_automatically",
    "r_refreshes_store",
    "expanded_flea_market",
    "free_guaranteed_cheats",
    "all_outfits_hairstyles",
    "render_unicode_in_game_fonts",
    "use_unicode_font",
    "copy_paste_text_boxes",
    "title_screen_player_name_box",
    "translations",
    "revive",
    "pick_an_event",
    "all_children_collect_together",
    "custom_events",
    "content_filters",
    "content_notes",
    "more_events",
    "every_event_can_happen",
    "family_event_packs",
    "events_scale_with_money",
    "keep_game_log",
    "change_sex_and_gender",
    "original_looks",
}
EXECUTABLE_OVERLAY_OPTIONAL_SETTINGS = {
    "island_events",
    "cheat_upgrades",
    "holiday_ornaments_collection",
    "behavior_patches",
    "mobile_renovations",
}
OUTPUT_ONLY_REMOVABLE_ASSET_SETTINGS = (
    EXECUTABLE_OVERLAY_OPTIONAL_SETTINGS
    | {"ai_generated_bathroom2_renovations"}
)

def difficulty_slider_settings() -> list[dict[str, Any]]:
    """The eleven slider rows: Optional, off for players, ticked by Owner's Defaults; Select All ticks only Sickness
    Speed and Food Eaten, as the Virtual Villagers patcher's Select All ticks its 0.1-10x Sickness and Hungrier
    Villagers (0.1-10x Meals)."""
    select_all_vv_rows = {"sickness_slider": "0.1-10x Sickness", "food_eaten_slider": "Hungrier Villagers (0.1-10x Meals)"}
    rows = []
    for slider in difficulty_sliders.SLIDERS:
        meaning = slider.meaning[0].upper() + slider.meaning[1:]
        od = slider.text_for(slider.number(slider.owners_default)) + slider.unit
        vv_row = select_all_vv_rows.get(slider.setting_id)
        select_all = (f" Select All ticks it too and leaves its number as it is, as the Virtual Villagers patcher's "
                      f"Select All ticks its {vv_row}." if vv_row else "")
        if slider.percent:
            pick = ("Pick the rate in Settings... beside this row: 1% to 11% a day, 10% is the game's own. A family "
                    "that has bought the Brokerage Account keeps the rate it bought, and the saved rate is never "
                    "changed. ")
        else:
            pick = ("Pick the number in Settings... beside this row: 0.1x to 10x in steps of 0.1, 1x is the normal "
                    "game. It multiplies after the game's own items and cheats, never instead of them. ")
        rows.append({
            "id": slider.setting_id,
            "label": slider.label,
            "description": (
                f"{meaning}. {pick}**Needs Patch game executable (always on).** Off by default; Owner's Defaults "
                f"ticks it at {od}.{select_all} Unticked, the game is the normal game again."
            ),
            "default": False,
            "category": "optional",
            "slider": {
                "key": slider.key,
                "settings_key": slider.settings_key,
                "unit": slider.unit,
                "minimum": slider.number(slider.minimum),
                "maximum": slider.number(slider.maximum),
                "default": slider.default_number,
                "owners_default": slider.number(slider.owners_default),
            },
        })
    return rows


SETTINGS = [
    {
        "id": "core_executable",
        "label": "Patch game executable",
        "description": "Verifies a vanilla Virtual Families 2.exe and creates a clearly labeled modded EXE in a separate modded build folder.",
        "default": True,
        "category": "main",
    },
    {
        "id": "holiday_furniture",
        "label": "Add mobile Holiday furniture",
        "description": "Adds mobile Holiday furniture records and generated assets. On its own the set is decorative; with Add mobile furniture behaviors (on by default) 23 of the 28 pieces also get their placement maps and villager actions.",
        "default": True,
        "category": "main",
    },
    {
        "id": "holiday_outfits",
        "label": "Add Holiday outfits",
        "description": "Adds folder-backed Holiday outfit body values and runtime frames. Enable this for Holiday Outfit rows to appear in the expanded Outfit store.",
        "default": True,
        "category": "main",
    },
    {
        "id": "outfit_store_expansion",
        "label": "Add expanded Outfit store",
        "description": "Adds generated Outfit store rows for body values 0-49, icons, independent tray item support, and body field sync. Holiday Outfit rows require Add Holiday outfits too.",
        "default": True,
        "category": "main",
    },
    {
        "id": "mobile_furniture",
        "label": "Add additional mobile-exclusive furniture",
        "description": "Adds non-Holiday mobile furniture and supporting assets. Invisible furniture graphics are controlled by the separate Invisible Furniture settings.",
        "default": True,
        "category": "main",
    },
    {
        "id": "unused_pets",
        "label": "Add unused pets",
        "description": "Adds the unused Turtle and Hamster pets to the game.",
        "default": True,
        "category": "main",
    },
    {
        "id": "custom_couches_ldw_posters",
        "label": "Add Custom Couches and LDW Posters",
        "description": "Adds Colorful Couches and LDW Posters/Paintings mods to the game. Credit to Lorsieab2 on LDWForums.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "vf3_furniture",
        "label": "Virtual Families 3 Furniture",
        "description": "Implements furniture from Virtual Families 3, including Plaid Loveseat through Flowered Loveseat.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "invisible_furniture_visible_graphics",
        "label": "Add Invisible Furniture - Visible Graphics",
        "description": "Adds invisible furniture for decoration and gameplay purposes. Graphics use the visible base-game furniture versions. **Enable this first so you can place them in-game!**",
        "default": True,
        "category": "optional",
    },
    {
        "id": "invisible_furniture_transparent_graphics",
        "label": "Swap Invisible Furniture Graphics with Transparent Graphics",
        "description": "Once you have placed the invisible furniture how you like, enable this to make the invisible furniture fully invisible.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "vf3_tv_assets_recognition",
        "label": "Add VF3 TV assets and recognition",
        "description": "Adds VF3 TV furniture, private animation strips, and TV fmap recognition assets. Requires Patch game executable so the private TV animations are recognized.",
        "default": True,
        "category": "main",
    },
    {
        "id": "behavior_patches",
        "label": "Behavior Patches",
        "description": "Enables the behavior-only executable overlay. B150 adds spontaneous Needs to sit down, Mending a button, Ironing clothes, Checking weight, and nursing-mother Teaching first words/infant care; enables the registered web, nap, sit-down, sink/grooming, snow, shower, meal, career, play, and other label routes while preserving their documented native age, object, weather, nursing, and gender gates; keeps Petting non-spontaneous; directly preserves the exact current action string across normal praise; and lets exact opposite-sex adult spouse pairs with six children use native Having Private Romantic Time with 0% pregnancy and no argument. Working out, the Home Gym System and the Yoga Equipment are chosen in normal weather and Sunny (the stock game allowed working out in normal weather only). All Behavior Patch native changes and variations are absent when this setting is disabled.",
        "default": True,
        "category": "main",
    },
    {
        "id": "text_fixes",
        "label": "Text fixes",
        "description": "Misc text fixes, including {name} sees their adorable pet and Not feeling clean.",
        "default": True,
        "category": "main",
    },
    {
        "id": "fix_vanilla_game_bugs",
        "label": "Fix Vanilla Game Bugs",
        "description": "Fixes bugs in the original game. Start Over on the title screen asks before restarting instead of just continuing the current game. Choosing Pause Game: Yes in Settings while already paused no longer leaves the game stuck paused after one Space press. The invisible Change Player click spot above the title buttons is removed. The title screen now always shows the current player's name, keeps the Manage Games button, and labels the first button Play or Continue correctly. The game no longer closes by itself about 20 seconds after it starts: at every start it asks LDW's server to log in, and the server now answers with about 3 KB of text, more than the game's 2 KB reply space; that answer is now read safely and ignored, as if the server had not answered. A long error text in a server answer can no longer crash the game either, and neither can a raindrop drawn as a single point when rain starts (rare). The pets' animation file is closed once at startup instead of twice. Every Male Outfit and Female Outfit in the tool tray keeps the picture it was bought with: in the original game every outfit of a sex in the tray shows, and puts on, the last one bought. The pictures are kept beside each save in Virtual Families 2 Patcher Data\\Outfits; the save file itself is not changed, and outfits bought before this fix show what they showed before. A new family is saved right after the Adopt button, and so is a Next Generation: the original game's last save was from before the adoption until its next autosave, every 10 minutes, so a game closed any other way than Quit (the window's X, a crash) came back with nobody in the family. A maximized or full screen game window that comes back from the taskbar or an alt-tab no longer shows a frozen picture while the game plays on behind it (the game's own SDL2.dll, version 2.0.3, never told its drawing that such a window was back; un-maximizing the window was the only way out). The mouse now works in full screen and in a window bigger than the game's own 1024x768 picture (maximized or dragged larger): the original game read the pointer in the window's pixels instead of its picture's, so its pointer ran ahead of the hand, the right and bottom of the picture could not be reached and clicks landed on the wrong things; a window of the game's own size is unchanged. These two are not yet tested in a running game. Clicking the envelope at the top right when an e-mail is waiting now says \"Drag him to the computer to read message!\", or her, for the family member you had selected (or the only one at home; \"him/her\" when more are at home and nobody is selected) instead of showing \"{him/her}\" as the original game did; a translation's own word is filled the same way. This one is not yet tested in a running game either. Dropping a family member on a collectible in the yard takes only that item: in the original game, when the item was already gone by the time they bent down for it (it had just disappeared, or someone else took it), they took another one of the same kind from anywhere up to 1,000 pixels away instead, so a second item vanished; now only an item within the drop's own reach (30 pixels) can be taken, and a normal pickup is unchanged. Installs small companion DLLs (vf2outfits_b200.dll, vf2winrestore_b200.dll, vf2fsmouse_b200.dll and vf2mailhint_b200.dll) in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes them. **Needs no other patch.**",
        "default": True,
        "category": "main",
    },
    {
        "id": "full_names_on_details_screen",
        "label": "Full Names on the Details Screen",
        "description": "In the original game just opening a family member's Details screen could cut their name for good: a name wider than the little name box lost its end, and a name longer than 18 letters was cut to 18. Now the box is as wide as the name plate, a name that still does not fit is shown whole, starting at the box's left edge and running past it (never cut short with \"...\", also while you type), and a name you did not change is never written back. A name you type is kept as before, up to 18 letters. With a Unicode setting on, that setting already keeps the whole name, and this patch makes the box wider and has it draw the whole name too. On the Family Tree screen each person's last name is drawn on a second line below the first name, both whole. **Needs Fix Vanilla Game Bugs** (it starts this patch's DLL). Not yet tested in a running game. Installs a small companion DLL, vf2details_b200.dll, in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it.",
        # On by default, like Virtual Families 1's FullNamesOnDetailsScreen (owner, 2026-12-04: the two match).
        "default": True,
        "category": "main",
    },
    {
        "id": "holiday_ornaments_collection",
        "label": "Add Holiday Ornaments collection",
        "description": "Adds the fully linked mobile Holiday Ornament collection: 12 yard collectibles, six Collections Chest pages/72 total items, Ornamentologist and six-family collection goals, save/load support, Lucky Rock rarity odds, and The Collector offer/sell handling. B151 removes the non-mobile launch-crash hooks and uses tracked canonical artwork. Manual gameplay verification is still recommended.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "mobile_purchases",
        "label": "Add visible mobile version purchases",
        "description": "Adds visible Brokerage Account, Food Club, Health Plan, and Lucky Rock store support under Special Upgrades.",
        "default": True,
        "category": "main",
    },
    {
        "id": "allow_older_pregnancies",
        "label": "Allow Older Pregnancies",
        "description": "Optional patch: preserves normal fertility behavior below age 50, then allows a small pregnancy chance when either parent is 50 or older. The older parent caps the chance from 10.0% at age 50 down to a permanent 0.1% floor at age 69+. Failed attempts involving an age-50+ parent do not start the stock try-for-baby cooldown. The stock Next Generation flow also becomes available when the oldest living person reaches age 60, provided there is a surviving child.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "same_sex_marriage",
        "label": "Allow Same-Sex Marriage",
        "description": "Optional patch: installs same-sex marriage support. When the in-game Marriage Candidates Special Upgrade is Same sex (always) or Either (50% for each candidate), only the spawned marriage candidate's gender field is flipped; the native proposal scene remains intact. Same-sex spouses retain the native private-romantic-time sequence, never become pregnant, and do not take refusal or argument outcomes.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "older_villager_mortality",
        "label": "Older Villager Mortality Curve",
        "description": "Optional patch: replaces only the annual old-age death roll with a full-game calibrated chance that increases with effective age and accelerates after effective age 110. The stock threshold and 0-4 active-food-group age bonus remain. Old-age death never becomes certain and there is no hard maximum age; reaching 110 should take multiple 60-adult games and reaching 122 is exceptionally rare. All stock mortality remains active when disabled.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "mobile_furniture_behaviors",
        "label": "Add mobile furniture behaviors",
        "description": "Optional patch: enables ported actions for genuine mobile furniture where implemented. B156 makes good-weather loungers choose among relaxing, reading, studying, sitting, napping, and sleeping with exhaustion-sensitive rest odds, plus spontaneous supported variants. Exact guarded manual routes cover the Patio Umbrella and tables, Picnic Table, Birthday furniture, Christmas Trees, Dreidel, Menorah, Stockings, Holiday Candles, Santa's Cookie Plate, ten Holiday figurines, Red Bow, Santa Wall Decoration, and both garlands. Invisible/custom/VF3 furniture is excluded. NOTE for the Picnic and Patio Tables: the meal and drinks props did not appear in B181 or earlier -- villagers prepared, ate and drank while the table stayed empty. Four causes were found and fixed; the owner has confirmed both props drawing in play (2026-09-24).",
        "default": True,
        "category": "optional",
    },
    {
        "id": "mobile_renovations",
        "label": "Add mobile room renovations",
        "description": "Optional patch: overlays 15 verified mobile renovation images (5 Bathroom 1 styles, 3 kitchen, 5 office, and 2 workshop) at their exact 1:1 room-map positions, with their store icons and shower-curtain variants. Bathroom 2 styles are AI-generated and ship under their own setting instead. The stock map remains unchanged when this setting is disabled.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "ai_generated_bathroom2_renovations",
        "label": "2nd Bathroom Mobile-Style Renovations (AI-Generated Art Warning)",
        "description": ""
        "Warning: These Bathroom 2 renovation images are AI-generated based on the Bathroom 1's mobile renovations art, "
        "but manually edited by me. (Sorry, I'm too lazy to hand-make the art myself. I'm busy with other stuff, but feel "
        "free to make some yourself and open an Issue on the Github if you want to change it- Lorsieab2) "
        "Requires Add mobile room renovations: the Bathroom 2 renovations exist only in that executable, so this "
        "art is not installed while it is unticked.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "time_controls",
        "label": "Time Controls",
        "description": "Adds a Time Controls button to the Settings screen, left of Done. It opens a window to pause and resume the game, choose Slow, Normal or Fast (the game's own speeds) or the extra 5x and 10x, and fast-forward everyone at home by three years with Time Warp (birthdays, leaving home and old age all still happen normally). Time Warp costs the same as the store's own Time Warp ($2,000, read from the game's store when you click it); a family that cannot afford it is told so and nothing changes. With Free and Guaranteed Cheats ticked it is free. Choose Time Skip Amount skips 1 to 72 years you type, one Time Warp of at most 3 years at a time while the game runs (it cannot start while paused and waits while a game message or screen is up); it costs the store's Time Warp price once (free with Free and Guaranteed Cheats), loading a save stops it, and every step is logged. The chosen speed is never saved: a saved village always comes back at normal speed, so a village saved at 10x does not age years while the game is closed. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game is the unmodified B201 again.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "up_to_28_children",
        "label": "Up to 28 Children",
        "description": "Lets one generation have up to 28 children instead of 6. Only the first 6 children appear in the Family Tree, exactly as before; every child, including the 7th to the 28th, can be chosen to inherit the house in Next Generation. Twins and triplets never take a family past 28: with 27 children a twin or triplet pregnancy has one baby, with 26 a triplet pregnancy has two, and at 28 no more babies come (the normal twin and triplet chances are unchanged while there is room). Children 7 to 28 are remembered in a small file beside each save (the Virtual Families 2 Patcher Data\\Children folder in the save folder); the save file itself is not changed. Virtual Families 2 natively keeps up to 6 children per generation in its Family Tree, and a household holds at most 30 villagers (2 parents and 28 children). This patch keeps children 7 to 28 in a separate file beside the save, so they never overwrite Family Tree entries; storing more than 6 children in the Family Tree itself would overwrite its entries and glitch the game. Experimental: not yet tested in a running game. Back up your saves before using it. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game is unmodified again.",
        "default": False,   # Experimental: default off, never ticked by Enable All
        "category": "experimental",
    },
    {
        "id": "family_history",
        "label": "Family History log",
        "description": "Keeps a Family History log for each family, one dated record per event, in the same format as the Virtual Families 1 patcher's Family History, with each family member written as the Virtual Villagers patcher writes a villager (name, age, sex, head and body): marriages and remarriages (same-sex ones too) with the current spouse, spouses lost to divorce or death, every conception and birth (twins and triplets marked), every death with its cause, children who join or leave home, each new generation and its heir, renames, a new family, Start Over and Evict Family, and every Random Event as an Email Event or a Popup Event with the title the player sees and the choice made (and a Pick an Event record after an event picked in the store). An existing family's past is filled in once from its Family Tree, marked \"backfilled, no date\". The log is a text file in the save folder, under Virtual Families 2 Patcher\\Save N\\Logs\\Family History; no other file is written. Starting a new family or Start Over in that save slot starts its log again. The save file itself is not changed. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game is unmodified again.",
        # On by default and a normal Optional row (owner, 2026-10-26: "enable family logs by default",
        # "don't put it under experimental"); Enable All ticks it like any other.
        "default": True,
        "category": "optional",
    },
    {
        "id": "family_statistics",
        "label": "Family Statistics",
        "description": "Writes a Family Statistics file for each family, at every save of the game: a plain text file beside the save (Virtual Families 2 Patcher\\Save N\\Statistics\\Family Statistics.txt). It shows the family members at home now, the oldest of them and the current generation, and counts from the family's own Family History log: generations begun, babies conceived, babies born (single births, twins and triplets), marriages (remarriages and same-sex marriages), divorces, who joined the family and how, who left home and why, deaths by cause, the oldest age at death, renames and Random Events (Email Events and Popup Events). Each row counts exactly what it says; events from before the Family History log began are not in the log, so they are not counted. The statistics belong to the family, not to the save slot: a new family in the same slot gets new statistics, and the old file is kept beside it, never deleted; anyone the families share means it is the same family. A file open in another program is never replaced. The save file itself is not changed. Not yet tested in a running game. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game, loaded by the Family History log's DLL; unticking the setting removes it.",
        # The Virtual Villagers patcher's Village Statistics for a family game (owner-ticked, 2026-11-29). DLL only:
        # vf2history_b200.dll loads vf2stats_b200.dll, so no executable byte changes. Its records require
        # family_history too, so the patcher ticks the Family History log with it (setting_dependencies).
        "default": True,
        "category": "optional",
    },
    {
        "id": "last_names",
        "label": "Last Names",
        "description": "Gives family members last names, as the Virtual Villagers patcher's Villagers Have Last Names does. Virtual Families 2 has no last names of its own; with this patch a baby gets the family name the moment it is conceived: by default its father's last name (From the father), or by the rule chosen in Tools > Last Names... (From the mother, 50:50, or a random one of the names the family has ever used). Each family member can have a rule of their own for their children, which always beats the family's; when both parents have one and they disagree, a coin toss for each child picks whose. An adopted child (The Little Visitor, Adoption Services) takes the family's last name: the one a baby of the current couple would get by the same rules, or the founder's last name when that gives none. A married-in spouse and the founder who starts a family arrive with a random last name from a list of 151 (the owner's list and the Virtual Villagers games' last names). A name the player typed with a last name keeps it. A last name is added only when the whole name fits the 18 bytes a name keeps; a long name kept as a short form gets none. Family members who already have names keep them: Tools > Last Names... gives them last names (with the game closed, in the save and every Family History record, after a backup). The last name is part of the name the game stores, so it stays in the save even if this patch is later removed. **Needs no other patch.** Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and new family members get the game's own one-word names again.",
        # On by default, an Optional row, as the Virtual Villagers patcher's Villagers Have Last Names
        # (data/vv*_last_names_feature.json "enabled": true).
        "default": True,
        "category": "optional",
    },
    {
        "id": "number_names_automatically",
        "label": "Number Duplicate Names Automatically",
        "description": "A baby named like a living family member is numbered as it is named, as the Virtual Villagers patcher's villagers are: when someone at home already has the baby's whole name (\"Chip Kenobi\", or a numbered \"Chip Kenobi II\"), the baby takes the next number after the highest one of them holds, an unnumbered one counting as I (\"Chip Kenobi\" is born \"Chip Kenobi II\"; with a Chip Kenobi I and a Chip Kenobi III at home, \"Chip Kenobi IV\"). A number is never given twice: every number given, and every number Repair Saves & Logs' Number duplicate names gives, is kept in a small file beside each save (Virtual Families 2 Patcher\\Save N\\Data\\Number Names), so a baby named like a namesake who died or left takes the number after theirs too. The number is given the moment the baby is conceived, right after its last name, so the Family Tree, Up to 28 Children's record and the Family History log see the numbered name, and it is part of the name the game saves. The family member who already had the name keeps it until Repair Saves & Logs' Number duplicate names makes them \"I\" (in the save and every log, after a backup). A baby whose name already ends in a numeral is left as it is, and so is a numbered name longer than the 18 bytes a name keeps. Each save can turn it off: Repair Saves & Logs' Number family members who share a name automatically. Off by default; Owner's Defaults and Select All tick it. Not yet tested in a running game. **Needs Last Names: its DLL names each baby and asks this one for the number.** Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game, loaded by the Last Names DLL; unticking the setting removes it.",
        # The Virtual Villagers patcher's "Number villagers who share a name automatically" (the VF1 patcher's
        # NumberNamesAutomatically). Off by default, ticked by Owner's Defaults and Select All (the owner, 2026-12-17:
        # "Off by default", for both Virtual Families patchers). DLL only: vf2lastnames_b200.dll loads
        # vf2numbers_b200.dll, so no executable byte changes. Its records require last_names too (setting_dependencies).
        "default": False,
        "category": "optional",
    },
    {
        "id": "custom_names",
        "label": "Custom Stuff: Your Own Names",
        "description": "Your own first names and last names join the game's. Write them in the Custom Stuff window (Tools tab, \"Custom Stuff...\"): each of your first names is as likely as each name on the game's own list whenever the game names someone from it, and none of the game's names is taken away. The names the game puts together from syllables (about half of them) are left as they are. Your last names join the list Last Names draws from. Nothing is written into the game's program or your saves' layout. With no names of your own, the game is exactly as before. Needs Fix Vanilla Game Bugs.",
        # On by default, as in the Virtual Villagers and Virtual Families 1 patchers: with no names of the player's own
        # it changes nothing. vf2custom_b200.dll, started by vf2outfits_b200.dll; no executable byte of its own.
        "default": True,
        "category": "main",
    },
    {
        "id": "custom_likes",
        "label": "Custom Stuff: Your Own Likes and Dislikes",
        "description": "Your own likes and dislikes join the game's. Write them in the Custom Stuff window (Tools tab, \"Custom Stuff...\"): whenever the game picks a like or a dislike for someone new (a baby, a spouse, an adopted child, a new family's first person), each of yours is as likely as each one on the game's own list, and none of the game's is taken away. Each can have an effect, what one of the game's own likes and dislikes does (\"racing\" with the effect of \"running\"), or none, and then it is only shown. They show wherever the game shows likes and dislikes. How many a person gets is unchanged, and everyone already in the family keeps theirs. The save itself only ever holds the game's own likes and dislikes; who has which of yours is kept in a small file beside it that follows the save, so if you turn this off, each of yours shows as one of the game's own. With no likes or dislikes of your own, the game is exactly as before. Needs Fix Vanilla Game Bugs.",
        # On by default, as Virtual Families 1's row: with no likes or dislikes of the player's own it changes nothing.
        # vf2likes_b200.dll, started by vf2outfits_b200.dll; no executable byte of its own.
        "default": True,
        "category": "main",
    },
    {
        "id": "fraternal_twins",
        "label": "Fraternal Twins/Triplets",
        "description": "Twins and triplets can be fraternal. In the original game every twin and triplet is an identical copy of the first baby. With this patch, half of the twin and triplet births are identical and half are not. Twins: 50% identical, 50% fraternal. Triplets: 50% all identical, 25% two identical and one fraternal, 25% all fraternal. A fraternal baby is a baby of its own from the same two parents: its own sex (boy or girl, 50% each), head, body, likes and dislikes. With Skin Tones on, a fraternal baby also gets its own skin tone from the parents, unless its Twins and triplets sliders pick random tones. How often twins and triplets come is not changed, and babies already on the way or born stay as they are. Cheat Upgrades' Next Babies Male and Female still hold for every baby. With the Family History log on, each Birth record of such a birth says who is identical to whom. The save stays the original game's. Needs Fix Vanilla Game Bugs.",
        # The owner, 2026-12-30: "default on in owner's defaults only", so Select All leaves it off, as Change Sex and
        # Gender Presentation. vf2twins_b200.dll, started by vf2outfits_b200.dll; no executable byte of its own.
        "default": False,
        "category": "main",
    },
    {
        "id": "change_sex_and_gender",
        "label": "Change Sex and Gender Presentation",
        "description": "Adds Change sex... and Gender presentation: use the other sex's look to Change Appearance (the Details screen's Upgrade Me!, with Details Screen Upgrades) and, with Cheat Upgrades, to a Looks area on the Story / Cheat Upgrades page for the family member picked there, as the Virtual Villagers patcher's Change Appearance has them. Change sex changes the sex the game keeps for them, after a Yes / No question (No the default) that says what changes and what does not; it is done at once, and pressing it again changes it back. The game then draws them with the other sex's hairstyles and outfits (the same head and body numbers). The name, the head and body numbers, the skills, the career, the marriage and every parent record stay as they are, and children keep them as the parent recorded at their birth; the current generation's Family Tree entries of that person follow the new sex. A pregnant family member stays pregnant and the baby is born as before. Babies follow the game's own rule, which reads the sex it keeps: the game gives a couple a baby only when one of them is female and the other male; the patcher adds no rule and removes none. Gender presentation draws them with the other sex's look while the sex the game keeps stays as it is (only the drawing changes: the house, the Details screen and the Random Event pictures). Each change is written to a Sex Changes file and, with the Family History log on, as an Appearance changed record; Up to 28 Children, Skin Tones and Original Looks follow the person. The files are beside the save, in the save slot's own Virtual Families 2 Patcher\\Save N\\Data folder (Copy, Move and Delete Player Slot and Back Up Saves carry them). The sex Change sex sets is the game's own and is kept in the save. **Needs Fix Vanilla Game Bugs (its DLL starts this patch's DLL); Change Appearance needs Details Screen Upgrades too.** Off by default and in Select All; Owner's Defaults ticks it, as in the Virtual Villagers patcher. Not yet tested in a running game. Installs a small companion DLL and a one-line switch in the Virtual Families 2 Patcher Files folder next to the game, started by the Fix Vanilla Game Bugs DLL (and loaded by the Story / Cheat Upgrades DLL when Cheat Upgrades is on); unticking the setting removes them.",
        # The Virtual Villagers patcher's Change Sex and Gender Presentation row (on in Owner's Defaults only, there and
        # here: Select All leaves it off; the owner, 2026-12-08: "use the same defaults as vv"). DLL only: vf2outfits_b200.dll
        # (Fix Vanilla Game Bugs) starts vf2gender_b200.dll, and vf2story_b200.dll loads it too, so no executable byte
        # changes (runtime/native/b200gender). Under Main Patches, as Virtual Families 1's row (the owner, 2026-12-13,
        # #29), and without Cheat Upgrades (#28).
        "default": False,
        "category": "main",
    },
    {
        "id": "original_looks",
        "label": "Original Looks",
        "description": "Keeps each family member's original look -- sex, head and body, the first time the patcher sees them -- for Reset to original in Change Appearance (the Details screen's Upgrade Me!, with Details Screen Upgrades) and, with Cheat Upgrades, on the Story / Cheat Upgrades page. Reset to original (a Yes / No question, No the default) puts them back to that head and body, turns their gender presentation off and, when the original sex differs from the sex now, changes the sex back too (as Change sex does); with Skin Tones' reset-to-birth-tone it puts the skin tone back to the birth tone too. A look the game itself gives them (an outfit) counts as their own and is kept in the original; only the patcher's own changes are undone. With the Family History log on, a reset is written as an Appearance changed record. The originals are kept in a small file beside the save, in the save slot's own Virtual Families 2 Patcher\\Save N\\Data\\Original Looks folder (Copy, Move and Delete Player Slot and Back Up Saves carry it); the save file itself is not changed. **Needs Fix Vanilla Game Bugs (its DLL starts this patch's DLL).** On by default. Not yet tested in a running game. Installs a small companion DLL and a one-line switch in the Virtual Families 2 Patcher Files folder next to the game, started by the Fix Vanilla Game Bugs DLL (and loaded by the Story / Cheat Upgrades DLL when Cheat Upgrades is on); unticking the setting removes them.",
        # The Virtual Villagers patcher's Original Looks ("VVFP Original Look.dll", on by default). DLL only:
        # vf2outfits_b200.dll starts vf2origlook_b200.dll, and vf2story_b200.dll loads it too (runtime/native/b200origlook);
        # Change Appearance's Reset to original needs no Cheat Upgrades (the owner, 2026-12-13, #28).
        "default": True,
        "category": "optional",
    },
    {
        "id": "skin_tones",
        "label": "Skin Tones",
        "description": "Gives every family member one of eleven skin tones, drawn in the game: Default/Base Game (the game's own skin) first, then S1 Porcelain, S2 Fair, S3 Light golden, S4 Light olive, S5 Copper, S6 Warm brown, S7 Medium brown, S8 Deep brown, S9 Dark and S10 Ebony. The tones look exactly like the Virtual Villagers Fun Patcher's: only the skin's colour changes, the art's own shading stays, and the lit side of the skin has a soft sheen. All bare skin is drawn in it (face, neck, arms, hands, legs, feet, bald heads) in the house, in every action and when sitting, in the Holiday outfits, in the Details, Adoption and marriage portraits, in event pop-ups, on the Family Tree and in the menu's family; a baby a mother holds is drawn in the baby's own tone. Hair, eyes, lips and clothes stay as they are. Founders, arrivals (spouses, adopted children, visitors), candidates and everybody already in a family the first time the family is played with this patch get a random tone of the eleven. Its Settings... window has the Preferred skin tone: No preference gives those random tones; with one of the eleven chosen, 4 in 5 of them get that tone and the rest one of the other ten. A baby's tone comes from its parents, whatever the preference: their average place on the scale (or one shade lighter or darker at random) 95% of the time and any tone 5% of the time, chosen once when it is conceived; twins and triplets share it. The same window's Random inheritance (a tick and its Chance of random skin tone slider, 1 to 100) gives that share of babies any of the eleven tones instead. Now and then (about 1 baby in 20) a baby's skin tone is quite different from both parents', just as in real life, where a family may carry genes from an ancestor long ago. This is only for fun and variety; no real-life offense or controversy is intended. Change anyone's tone with Tools > Skin Tones... while the game is closed, or put back the tone they were born with (Reset to birth tone); a skin tone change is always free, and each change is noted in the Family History log when that log is on, as is a newborn's tone. The tones are kept in a small file beside each save (the Virtual Families 2 Patcher Data\\Skin Tones folder in the save folder); the save file itself is not changed. Off by default (everyone keeps the game's own skin) and in Select All; Owner's Defaults ticks it, as in the Virtual Villagers patcher. Default Patches sets No preference with Random inheritance off; Owner's Defaults sets No preference with Random inheritance on at 50, so half the babies get any of the eleven tones and half take theirs from their parents. Not yet tested in a running game. Installs a small companion DLL and its skin mask pictures (shapes only, no game art) in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes them and everyone is drawn in the game's own skin again.",
        # Off by default for players and in Select All, on in Owner's Defaults (owner, 2026-11-28 and 2026-12-08, the same as the
        # Virtual Villagers patcher). Offered again from the release after B210 (owner, 2026-11-30: a "(PREVIEW)"
        # release). Setting vf2_skin_tones.HELD_FOR_NEXT_RELEASE to True would leave the row out (skin_tones_held()).
        "default": False,
        "category": "optional",
    },
    {
        "id": "sharp_picture",
        "label": "Sharp Full Screen Picture (AI 4K Filter)",
        "description": "Redraws the game's picture sharp at your screen's own size -- up to 4K (3840x2160) -- with the AI 4K Filter, an AI filter made for these games (the Virtual Villagers Fun Patcher's own) that redraws every frame as you play: edges and text come out smooth and crisp instead of blocky or blurred. The Upscaling tab can pick Pixel-Sharp instead, and sets the AI 4K Filter's Strength (lower keeps the original pixel art; higher is smoother; 50 by default and in Owner's Defaults). The game's window keeps its own 1024x768 (the same size as the Virtual Villagers games' windows), and full screen uses the whole screen. The picture keeps its shape with black bars at the sides (a click on a bar does nothing), or fills the whole screen if you choose stretch in this patch's Settings... window. When the picture is shown at more than twice its size the filter runs twice (4x); when the computer's graphics cannot keep up, it switches to the lighter 2x by itself. With Windows display scaling above 100%, Windows itself enlarges the finished picture a little (the game is not made aware of the scaling), so it is sharpest at 100%. **Needs Fix Vanilla Game Bugs** (it starts this patch's DLL, and its mouse fix puts the mouse on the right spot of the sharp picture). **If the graphics card cannot run it, the game draws its picture as before.** **Not yet seen in a running game** (checked with the game's own drawing code and its own SDL2.dll). Game files, art and saves are untouched. Off by default; Owner's Defaults and Select All tick it. Installs a small companion DLL, vf2sharp_b200.dll, in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it.",
        # Off by default and in Owner's Defaults, on in Select All (the owner, 2026-12-08: "Turn the 4k filter off in
        # defaults and in owners defaults for all games please. But keep the big windows patch").
        "default": False,
        "category": "optional",
    },
    {
        "id": "mobile_sound_assets",
        "label": "Use mobile sound assets",
        "description": "Stages all 67 hash-pinned mobile behavior sounds and replaces the four PC WAV filename routes that must point to OGG assets. Default-on for player QA; audible parity remains pending runtime QA.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "island_events",
        "label": "Add mobile-exclusive Random Events",
        "description": "Optional patch: adds all 25 authenticated mobile-exclusive Random Event records (Email and Popup Events), with bundled event text and choice/result dialogs. Twenty-three events use recovered native firing/award/impact routes; two retain mobile CanFire=false. Static and linked validation are complete; live player QA remains. Also restores the PC game's unused Virtual Scouts event as a random event (OK: everyone celebrates and gets +5 happiness; What rats?: -100 food), and gives Power Failure's Take a chance a 1 in 4 chance that the food was not ok, with each villager having a 15% chance of an upset stomach.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "custom_lorsieab2_map_images",
        "label": "Lorsieab2's Custom Map Images",
        "description": "Visual only. Replaces Images/MapX*Y*.jpg with OptionalVisualMods/Custom Lorsieab2 Map Images.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "transparent_menu_bar",
        "label": "Transparent Menu Bar",
        "description": "Makes the bottom menu bars transparent. Credit to swedane on LDWForums.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "transparent_store_bar",
        "label": "Transparent Store Bar",
        "description": "Makes the bottom store bar transparent. Credit to Corylea on LDWForums.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "white_birds",
        "label": "White Birds",
        "description": "Alters the yard parrots to be white birds instead.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "store_scroll_bar",
        "label": "Store Scroll Bar",
        "description": "Adds a scroll bar to the store screen.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "scrollable_item_slots",
        "label": "Scrollable Item Slots (like the Decorate tab)",
        "description": "The item slots on the left of the screen become a scrollable list that holds as many items as the Decorate tab's storage: 512 items you buy, below the game's own two tools at the top. Seven slots still show at a time. Drag up or down from an empty slot to scroll, as the Decorate tab's storage scrolls when dragged, or turn the mouse wheel over the slots. The store no longer says the tray is full while the list has room; a new item goes in the first free place and the list scrolls to show it. The items that are scrolled out of sight are kept in a small file beside each save (the Virtual Families 2 Patcher Data\\Item Slots folder in the save folder); the save file itself is not changed, so the save still loads in the unpatched game, which just shows the seven items in view. Copy, Move and Delete Player Slot and Back Up Saves carry that file. **Needs Fix Vanilla Game Bugs** (it starts this patch's DLL). **Not yet seen in a running game.** On by default. Installs a small companion DLL, vf2slots_b200.dll, in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it; the items scrolled out of sight then wait in that file and come back when it is ticked again, as long as the seven slots in view were not changed meanwhile.",
        # The owner, 2026-12-04: "Add a scrollable items list (the item slots on the left) that acts like the vf2
        # decorate tab!!! For both vf1 and 2", "should have the same amount of slots as the decorate tab. Items are
        # remembered in a dll" and "use dlls and outside files unless necessary!!!". On by default, like the other
        # store and tray rows (Store Scroll Bar, R Refreshes the Store); Owner's Defaults ticks it.
        "default": True,
        "category": "optional",
    },
    {
        "id": "furniture_layering",
        "label": "Furniture Layering",
        "description": "Choose which furniture and decor shows in front of or behind the pieces it overlaps. The game always draws the piece lower on the screen in front; with this patch, while a piece is in your hand or selected in the Decorate tab, Page Up puts it in front of the next piece it overlaps, Page Down behind the next one, Home in front of everything it overlaps, End behind everything it overlaps, and Insert gives it back the game's own order. The game's own message line, in the game's own font, names the keys when you pick up or select a piece and says what each key did (in the chosen translation when it has the line; the key names stay as they are). A piece keeps its layer when you move it. The layers are kept in a small file beside each save (the Virtual Families 2 Patcher Data\\Furniture Layers folder in the save folder); the save file itself is not changed, so the save still loads in the unpatched game, which shows every piece in its own order. A missing or damaged file means the game's own order. Copy, Move and Delete Player Slot and Back Up Saves carry that file. **Needs Fix Vanilla Game Bugs** (it starts this patch's DLL). **Not yet seen in a running game.** On by default. Installs a small companion DLL, vf2layers_b200.dll, in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it.",
        # The owner, 2026-12-07: "and allow layering of furniture in vf2!!! (i want to be able to show things
        # above/below other furniture!!!)" and "both these patches default on in owners defaults and defaults".
        "default": True,
        "category": "optional",
    },
    {
        "id": "free_placement",
        "label": "Free Placement",
        "description": "Place any furniture or decor anywhere in the room, even overlapping other pieces or off the game's grid of free spots. Where the game would refuse a spot, this patch still allows it as long as the family can use it: the piece stays inside the room and above the floor line the game itself keeps, it never covers the spot where someone stands to use another piece (or a door, sink or other fixed spot), and it never cuts off part of the floor the family can walk on (a piece that would seal a doorway or wall someone in is still refused). Pets still follow the game's own rules. A piece placed this way is saved by the game itself, where it stands; the unpatched game loads such a save normally and shows the piece where it was put, though it will not let a piece be put down again in such a spot. **Needs Fix Vanilla Game Bugs** (it starts this patch's DLL). **Not yet seen in a running game.** On by default. Installs a small companion DLL, vf2freeplace_b200.dll, in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game's own placement rules are back.",
        # The owner, 2026-12-07: "and free placement of everything!!! (both these patches default on in owners
        # defaults and defaults)". Kept safe: never off the map, never blocking a use spot, never splitting the floor.
        "default": True,
        "category": "optional",
    },
    {
        "id": "expanded_flea_market",
        "label": "All 36 Flea Market goods",
        "description": "The store's Flea Market lists all 36 of its goods at all times (as every earlier patched build did). Unticked, the Flea Market is the original game's: 5 of the 36 goods, picked at random and picked again 6 hours of real time later, one of each to a pick. While it is ticked all 36 goods are always in stock, even one bought while it was unticked and the 3 the game stocks only one of (the Towelette, the Anti-spam Software and the Rockhound Certificate): buying one of those again adds another to the tray, or leaves the certificate owned, and an owned one keeps its checkmark. The saved stock counts are not changed. Off by default (owner 2026-11-01).",
        "default": False,
        "category": "optional",
    },
    {
        "id": "red_ball",
        "label": "Add the Red Ball",
        "description": "Adds Virtual Families 1's red Ball to the store, at the top of the Flea Market. Virtual Families 2 still has all of it (the item, its picture, its shadow, and its throwing and bouncing), but no store page lists it, so the original game never sells it; Virtual Families 1 never sells it either (its Flea Market's first place is the Ball until the store's first opening fills the six places with other goods). It costs the game's own $10 (the Prices slider and the price cheats apply). There is one per family: once bought, the row shows the store's checkmark and the Ball stays yours (a new family can buy one again). Drag it out of the tray and let go to throw it: it flies off the way the mouse moved and bounces off the walls and the ground; click it to pick it up again. It is never used up. Family members do not play with it, in Virtual Families 1 either. The game's own store text for it is a placeholder (\"Long Descrption\" three times), so the row shows a new line instead: \"A bouncy red ball. Drag it out of the tray and let go to throw it; click it to pick it up again. It never wears out.\" **Needs Fix Vanilla Game Bugs** (its DLL starts this patch's DLL). Works with All 36 Flea Market goods ticked or unticked: the Ball is an extra first row either way. A Ball bought stays in the save and keeps working without this patch, because it is the game's own item. Not yet tested in a running game. Installs a small companion DLL, vf2ball_b200.dll, and its one-line switch in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes them and the Flea Market is the game's own again.",
        # The owner, 2026-12-04: "Can you readd the red ball item from vf1 into vf2?". DLL only (owner, 2026-12-04:
        # "use dlls and outside files unless necessary!!!"): vf2outfits_b200.dll starts vf2ball_b200.dll, so no
        # executable byte changes; its records require fix_vanilla_game_bugs too (setting_dependencies).
        "default": True,
        "category": "optional",
    },
    {
        "id": "details_upgrades",
        "label": "Details Screen Upgrades",
        "description": "The Details screen's Upgrade Me! button opens the Villager Upgrades window for the family member shown, the Virtual Villagers patcher's Villager Upgrades window with the same rows and base prices in dollars: Grant Youth (-35 years, min age 5; grown-ups min 18) for $50,000 (35 years younger, never under 5, and a grown-up never under 18), Grant Running for $40,000 (running is added to their Likes, and a Running dislike is removed), Set Age to 18 for $50,000, and Change Appearance for $5,000 (a window with live pictures of the head and body from the game's own pictures, shown in the person's skin tone when Skin Tones is on; the head look can be set to Auto (old from 45), Young or Old for each person; the sex, gender presentation and skin tone can be changed there for free when Change Sex and Gender Presentation and Skin Tones are on; Reset to original needs Original Looks). For the whole family: Grant Running to All Family Members and All Family Members are Exactly 18 ($1,000,000 each, paid once and only if someone changes), Change Appearance for All ($450,000: a head and an outfit for the men and for the women, or every head by hair color or at random, random outfits, the head look and the skin tone, for every living family member at once, paid once and only when someone's head, outfit or head look changed; a skin tone alone is free), and the Money Doubler and Food Doubler ($500,000 each: every salary payment, or the food of each grocery bag and of the School Fund-raiser, is doubled; owned, the row says Remove, which asks first and gives no refund; kept in a small file beside each save). The prices follow the Prices slider and the price cheats, as the store's do, and are free with Free and Guaranteed Cheats. Each row asks first and is paid only when OK changes something. The last row, Upgrade Me! (the store), opens the game's own Upgrade Me! page exactly as before. Every change goes to the Family History log. **Needs Fix Vanilla Game Bugs** (its DLL starts this patch's DLL). Not yet tested in a running game. Installs two small companion DLLs, vf2upgrades_b200.dll and vf2headlook_b200.dll, and a one-line switch in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes them and the button is the game's own again.",
        # The owner, 2026-12-07: "put the upgrades button that vv has in its details screen (vf2 should use its
        # Upgrade Me! button) to implement the following: change appearance / set age to 18 / the upgrade that makes
        # people up to 35 years younger / grant running", and (2026-12-08) "use the same defaults as vv": on by
        # default, and Owner's Defaults ticks it. DLL only (vf2outfits_b200.dll starts vf2upgrades_b200.dll).
        "default": True,
        "category": "optional",
    },
    {
        "id": "all_outfits_hairstyles",
        "label": "All outfits and hairstyles always for sale",
        "description": (
            "Off by default. Ticked, the store's Clothing and Hairstyles page lists every outfit and hairstyle at all "
            "times, as every earlier patched build did: the 6 original rows, the added outfits for every body (holiday "
            "outfits included) and the 100 hairstyles. Unticked, the page is the original game's six rotating outfits "
            "(Discount, Department and Designer, picked again every 4 hours of game time), plus 6 rotating rows drawn "
            "from the added hairstyles and holiday outfits; those 6 change whenever the six outfits do (every 4 game "
            "hours, a new family, or R with R Refreshes the Store). The added outfits for the other bodies come round "
            "in the original six. Items already bought keep working, and nothing in a save is changed."
        ),
        "default": False,
        "category": "optional",
    },
    {
        "id": "r_refreshes_store",
        "label": "R Refreshes the Store",
        "description": "Cheat: in the store, press R (or Shift+R) to pick the store's random items again, the game's own way, with the game's own odds. On the Clothing and Hairstyles page R picks the six Discount, Department and Designer outfits again, and with All outfits and hairstyles always for sale unticked the 6 rotating hairstyle and holiday-outfit rows change with them (ticked, every hairstyle is listed, so those stay); outfits you already bought keep their own looks. On the Flea Market page R always picks 5 new goods: R always redraws; with All 36 Flea Market goods on you won't see a change in the Flea Market list. R does nothing on any other page or outside the store, never touches On Sale, and does nothing while a box (the buy box, the bank, a message) is open. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game is unmodified again.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "revive",
        "label": "Revive",
        "description": (
            "Adds Revive a Family Member to the store's Special Upgrades ($25,000; free with Free and Guaranteed Cheats). The game keeps a record of each family member at the moment they die, beside the save (never in it). Buying the row shows each family member of this generation who died, one at a time: Revive brings that one back as the same person (name, looks, likes, fertility and whether they want kids; moods and needs start fresh), Next shows the next. Someone who died younger than 20 returns at the age they died; someone who died at 20 or older, or at an unknown age, returns at 20 with their career, level and salary. Only the dead: never a divorced spouse, a child away from home or an evicted family. A spouse whose partner has remarried lives in the house as a family member and is shown under the current spouse on the game's Family Tree screen. Choosing no one, or no room in the house, gives the money back. A Family History log gets a Revived record (as in Virtual Families 1). Off by default; Owner's Defaults and Select All tick it, as the Virtual Villagers patcher's Revive Buried/Disappeared Villagers. Add Earlier Deaths to Revive on the Tools tab records the people who died before this patch. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the row is gone."
        ),
        # Off by default, on in Owner's Defaults and Select All, as the Virtual Villagers patcher's Revive
        # Buried/Disappeared Villagers (the owner, 2026-12-08: "use the same defaults as vv").
        "default": False,
        "category": "optional",
    },
    {
        "id": "pick_an_event",
        "label": "Pick an Event",
        "description": "Adds Pick an Event to the store's Special Upgrades ($2,000, the price of Roll the Dice; free with Free and Guaranteed Cheats; the price cheats and the Prices slider apply). Buying it opens a resizable Windows dialog listing every Random Event the game has by the game's own title (Popup Event: ... or Email Event: ..., as the Family History log names them; scroll, or type a letter to jump to a title): Pick This Event (or a double click) picks the selected one, Cancel picks nothing. An event the game would not run right now is marked \" - not possible right now\" and the right side says what it needs; Pick This Event stays off for it. The Override box (Override: allow events that are normally not possible) lets you pick most of those anyway: ticking it first shows a warning with OK and Cancel (Cancel is the default and leaves it off), it is off each time the dialog opens, and such a row is then marked \" (only with the override)\". The event happens with the family members your family has, so it may not make story sense, and its effects happen; events that are truly impossible (no family member the event's own code needs, or no room left in the game's records) stay closed. Before anything is charged it asks \"Do you want to buy Pick an Event (the event) for $2,000?\" (OK or Cancel), then says the event is on its way. Nothing shows while the store is open: a picked Popup Event appears in the game's own event popup once you close the store, and a picked Email Event arrives as the game's own e-mail, which plays when you drop a family member on the computer (a pick waits through saving and loading, kept in the patcher's own Pending Events.dat file, never in the save). When an event can't happen when it is due, or no event is picked (Cancel, Esc, the X, or Cancel on the price question), nothing happens and the money is given back (a free pick says nothing was charged). **Requires: Render Unicode with In-Game Fonts (every event is drawn in the game's own popup and fonts, and it draws any letter they lack); ticking this ticks it, and Use Unicode Font cannot be on with this.** A Family History log gets a Purchase made record (the event, the price, and Override: on when it was used), then the event's own record; a pick that was given back or canceled gets its own record saying why. **Needs Patch game executable (always on).** On by default. Nothing is installed: the row is in the patched game and unticking the setting removes it from the store.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "custom_events",
        "label": "Custom Events",
        "description": "Adds Custom Events to the store's Special Upgrades: events you write yourself in plain text files in the patcher's Custom Events folder (the example file there, which is off, shows how; this row's Settings... window opens the folder and says what the patcher will do with each event), or in the game itself: the Custom Events window has Write a New Event..., Edit... and Delete, every window there has OK and Cancel, and events written in the game have one page and are kept with your saves (Documents\\LDW\\<the game>\\Virtual Families 2 Patcher Data\\Custom Events). An event has a title, its text, up to 7 answers, random outcomes, and pages that branch, and comes as a popup or as an e-mail read on the computer. It can change money, food, happiness, health, energy, fed (each of these five can also be set to a number, 0 too), a sickness or a cure, a career promotion, house mess, weeds and cleaning, and a like, a dislike, the age or the hairstyle of the event's person, and bring a collectible or a tray item. An event can also change a family member's gender presentation (Presentation: other or own; the recorded sex stays) or their sex (Sex change: yes) while Change Sex and Gender Presentation is on: without it the change is not made and the outcome says so, and Content Filter F27 drops such an outcome. The patcher checks every file when you click Enable/Disable Patches and says what it could not use and why. You choose one from a list window; it costs $2,000, Pick an Event's price (free with Free and Guaranteed Cheats; the price cheats and the Prices slider apply), and choosing none gives the money back. A popup shows in the game's own event popup once you close the store, and an e-mail waits on the computer with its answers; the text scrolls, so long text is never cut. The keys 1 to 7 pick an answer, and Enter or Esc is OK. Under each outcome's own words the game shows what it changes, one line for each effect with its amount (\"Ann loses 5 happiness.\"), or \"(no effect)\" when nothing changes. **Requires: Render Unicode with In-Game Fonts (every event is drawn in the game's own popup and fonts, and it draws any letter they lack); ticking this ticks it, and Use Unicode Font cannot be on with this.** With More Events on, the events of the folder also come by themselves while \"My custom events also come by themselves\" is ticked in this row's Settings... window; the game's own Random Events keep their odds among themselves, and events written in the game come only when you pick them. An event that lowers or sets health, sets the food to 0, or changes a family member's age or sex asks \"Do this at your own risk?\" first; lowering health stops at 1, and setting it to 0 (Health: set 0) lets them die. **Needs Patch game executable (always on).** On by default. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the row is gone. Not yet tested in a running game.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "content_filters",
        "label": "Content Filters",
        "description": "Keeps chosen kinds of content out of the Random Events: the Virtual Villagers Fun Patcher's 28 content filters (for example Fires, Serious disasters, Abandonment and orphanhood), ticked in this patch's Settings... window. A game event whose own words or effects touch a ticked filter no longer happens: up to 13 of the 96 do (among them The Earthquake, Allergy Season, The Power Failure, both Little Visitors, The Funeral Book and The Bug Whisperer; the Settings window names them), and Roll the Dice and Pick an Event leave them out too. A custom event that touches a ticked filter is left out, and a random outcome that alone touches one is dropped while the others keep their shares. **Needs Custom Events (its DLL takes the events out).** Off by default, in Select All and in Owner's Defaults, as in the Virtual Villagers patcher. Not yet tested in a running game.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "content_notes",
        "label": "Content Notes",
        "description": "A custom event that may show a sensitive subject starts with a short note, for example \"Content note: Bereavement\" (the Virtual Villagers Fun Patcher's labels). It never gives away which outcome comes. The game's own events keep their own text. **Needs Custom Events.** Off by default and in Select All; on in Owner's Defaults only, as in the Virtual Villagers patcher.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "more_events",
        "label": "More Events",
        "description": "Adds 70 new Random Events made for Virtual Families 2 (29 Email Events and 41 Popup Events: a garden club newsletter, a lost cat found, movie night, fireflies, a snow day and more). Three of them, The Family Trip, Milestone and Good News From School / Work, are put together from the owner's lines each time; a family trip costs $100 to $500 by the place (not changed by the Prices slider) and is offered only when the family can pay for it. They come only two ways: as natural Random Events, and from Pick an Event. Each time a natural Random Event is due, the replacement chance is rolled (30% by default, 50% in Owner's Defaults; 0 to 100% in steps of 5 with the slider in its Settings... window; events you pick are never replaced): on a pass one of these events of the same kind comes instead (an Email Event when you open the e-mail, a Popup Event for a popup), picked evenly among those that can happen at the time (some need a child, a teen or an adult at home, a TV, night or a kind of weather); when none can, the game's own event comes as always. The game's own events keep their own odds among themselves, and the 0.1-10x Event Frequency slider changes how often any event comes, these included. Pick an Event lists them after the game's own, at its price. They show in the game's own event popups and e-mails, in the game's own fonts (the text scrolls, so nothing is cut); every outcome lists what it changes, one line for each effect with its amount (\"The family gains 30 food.\"), or \"(no effect)\". They follow the Content Filters and Content Notes, count toward the game's event achievements, and the Family History log writes each one as a Random Event. Family Event Packs, a row of its own, adds family-friendly events about families of every kind, chosen names and coming out. **Needs Custom Events (its DLL plays them). Requires: Render Unicode with In-Game Fonts (the game's own fonts for every letter); ticking this ticks it, and Use Unicode Font cannot be on with this.** Off by default; Select All and Owner's Defaults tick it. Not yet tested in a running game.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "every_event_can_happen",
        "label": "Every Random Event Can Happen",
        "description": "The Virtual Villagers Fun Patcher's Every Island Event Can Happen, for Virtual Families 2's Random Events (the Virtual Families 1 patcher's Every Random Event Can Happen). More Events' added events can happen at any time: their age limits (an event for a child, a teen or an adult) and their needs (night, two people at home, a kind of weather) are skipped. Only what is technically impossible still stops one: an event that shows the TV needs a TV, and a package needs a free slot in the tray. The spam e-mail \"Funny\", which Virtual Families 1 never sends, already comes in Virtual Families 2 (the game shows it as a popup), so nothing changes for it. The game's own events, how often events come and how one is chosen stay as in the normal game. **Needs More Events (and Custom Events).** Off by default; Owner's Defaults and Select All Patches tick it. Not yet tested in a running game.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "family_event_packs",
        "label": "Family Event Packs",
        "description": "The Virtual Villagers Fun Patcher's Isola Grand Event Collection, for Virtual Families 2's More Events: 28 family-friendly Random Events (2 Email Events and 26 Popup Events) adapted from the owner's anthology in the Virtual Villagers patcher, in two packs. Families of Every Kind: a child asks why people fall in love, the neighbors throw one big wedding party for several couples (same-sex couples among them), the library celebrates families of every kind, a chalk day, a party without labels, a single adult happy without romance, a single adult's feelings for a close friend, an old friend who becomes family by choice, and three for a same-sex couple at home: still sweethearts after many years, renewing their vows, and Family Day at their child's school. Names, Coming Out and Presentation: a new name that fits, one from the family tree, one at work, a private truth told to one trusted person, coming out after many years, a friend who needed time, a parent who wants to understand, clothes that feel right, a new beginning at seventeen, a different look after many years, telling the family who they have always been, a couple trying new looks together, a new name for someone who married into the family, and a bold new hair color. Nobody is ever renamed by them: eight show a new name drawn from the game's own first names, one no family member has, the same on every line. Five can dress their family member in the other sex's style (the gender presentation; the sex the game records never changes), only while Change Sex and Gender Presentation is installed and started; otherwise another outcome of that choice comes, and Content Filter F27 drops those outcomes. One gives their family member a new hairstyle, any other one of the game's own (as Change Appearance gives it; the game has no separate hair color). They come as More Events' own do: as natural Random Events (the replacement chance) and from Pick an Event, after the game's own; they follow the Content Filters and Content Notes, and Every Random Event Can Happen covers them, but never brings a couple's or a single adult's event to someone it is not true of. With this row off, none of them can come, and Pick an Event does not list them. **Needs More Events (and Custom Events); ticking this ticks it.** Off by default; Owner's Defaults and Select All Patches tick it. Not yet tested in a running game.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "events_scale_with_money",
        "label": "Random Events Scale With Money",
        "description": "Random Events' money gains and losses grow with what the family has: each amount becomes the game's own amount plus a tenth of the family's money at that moment, rounded down, and never less than the game's own amount. For example, with $5,000 a gain of $50 becomes $550, and a loss of $50 becomes a loss of $550. The money of 30 of the game's events is scaled: every Random Event whose words show its amount (the bills, fees, gifts, rebates and prizes of the Email Events, The Neighborhood Childrens Association, The Neighborhood Aesthetic Society, The Birdwatcher Society, The Photo Contest, The Community Association, The Talent Scout's advance, The Mysterious Collector's offer, the Scratch-Off Lottery Ticket's prize, The Rare Bird's bill and the delivery fee of The Delivery Truck) and The Broken Window. Their popups show the scaled amount (they print the amount the game set). A price an event's words name before you choose (the $20 lottery ticket, the $10 contest entries and the contests' named prizes, the cleaning and landscaping services, the career training, the trainer, and the sellers and the fundraiser at the door) stays the game's own, as its words say, and so does the pay a career brings after Professional Network, Professional Association Award or Professional Career Training (the 0.1-10x Salary Payouts slider's). More Events' money gains and losses grow the same way, and their lines show the scaled amount; The Family Trip's price stays what its button says, and so does an amount a More Event's words fix: a price a button names (The Ice Cream Truck's $15, Fix-It Afternoon's $20 call, The Lost Tooth's dollar) or a small amount the words name (Lost Tooth's coin under the pillow, Lost Cat Found's small thank-you, the Yard Sale's loose change, the library's forgiven late fee, The Big Game's ice cream after a loss). Custom Events keep their own amounts. Money never goes below $0, as in the game. Nothing is saved, so the patch can be ticked or unticked at any time. **Needs the Family History log (its DLL loads this patch's DLL).** Off by default and in Owner's Defaults, as the Virtual Villagers Fun Patcher's; Select All Patches ticks it. Not yet tested in a running game. Installs a small companion DLL and a one-line switch in the Virtual Families 2 Patcher Files folder next to the game, loaded by the Family History log's DLL; unticking the setting removes them.",
        # The owner's decision Q55 ("Scale by money only", 2026-12-15): the Virtual Families 1 patcher's
        # EventsScaleWithMoney, the Virtual Villagers Fun Patcher's Island Events Scale With Stored Food and Tech Points
        # with the family's money. Off in Default Patches AND Owner's Defaults (VV's STORED row is off there; the main
        # PC, 2026-12-15); Select All ticks it like any other non-experimental row. DLL only: vf2history_b200.dll loads
        # vf2moneyevents_b200.dll (runtime/native/b200moneyevents), so no executable byte changes; its records require
        # family_history too (setting_dependencies). Pins proven on B200 and B209: runtime/b200_money_events_sites.py.
        "default": False,
        "category": "optional",
    },
    {
        "id": "all_children_collect_together",
        "label": "All Children Collect Together",
        "description": "Dropping a child on a collectible in the yard (not on a mess) gives that child and every other child one of it, at that moment, added to the Collection just as a normal pickup adds one: the first copy counts toward the Collection and its goals, and a copy the Collection already has is sold for the game's own price, as a normal duplicate is. Every child you could pick up right then gets one: children at home, not in your hand and not busy (age 14 and over is an adult). The others then run over to the spot and bend down to pick it up; that part is only for show, so a child who gets interrupted on the way still keeps the copy. The item stays where it was until the child you dropped picks it up, just as in the original game, and you can drop more children on it meanwhile. A child dropped when no other child is there gets one the same way, at once. Nobody gets two of one item: dropping a child on the same item again, or that child picking it up, adds no more copies. Fossils still need the Rockhound Certificate: without it nobody gets one. Babies and children only, never adults. A Family History log gets a Collected Together record for each drop (who got one, and what duplicates were sold for). **Needs Patch game executable (always on).** **Family History log** writes its record. Off by default; Owner's Defaults ticks it. Nothing is installed: unticked, the game's own pickup is unchanged.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "render_unicode_in_game_fonts",
        "label": "Render Unicode with In-Game Fonts",
        "description": "The game shows and accepts every letter and character: accents (é ñ ş ı İ ğ), other alphabets (Greek, Cyrillic, Japanese, Chinese, Korean ...), symbols and emoji, in names and everywhere text appears. Type them with your keyboard's own keys, dead keys, Alt codes or an input method. Characters the game's own fonts lack are drawn in the same fonts' style: patcher-made letters (accents made from the game's own letters) and, for anything else, Windows' own fonts at the game font's size. A name still fits its field: a letter that would not fit is not added. Saves keep plain bytes: names with only Latin letters (é, ü ...) are stored exactly as before, so the original game shows them too; other names show as odd letters in the original game, never a crash. Cannot be on together with Use Unicode Font (overrides in-game fonts). More Events, Custom Events and Pick an Event need it: unticking it unticks them. Installs a small companion DLL and the patcher-made letters in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes them and the game is unmodified again.",
        "default": True,
        "category": "optional",
        "excludes": ["use_unicode_font"],
    },
    {
        "id": "use_unicode_font",
        "label": "Use Unicode Font (overrides in-game fonts)",
        "description": "Every text in the game is drawn with a Windows font instead of the game's own four fonts, at each font's height and weight, sized so a line is as wide as before and screens keep their layout (Segoe UI unless you pick another with Unicode Font... on the Tools tab: any installed font or a font file), with Windows' other fonts for any character it lacks. Typing, names and saves work as with Render Unicode with In-Game Fonts. Cannot be on together with Render Unicode with In-Game Fonts, so not with More Events, Custom Events or Pick an Event either (events always use the game's own fonts). Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game is unmodified again.",
        "default": False,
        "category": "optional",
        "excludes": ["render_unicode_in_game_fonts"],
    },
    {
        "id": "copy_paste_text_boxes",
        "label": "Copy and Paste in Text Boxes",
        "description": "While you type in one of the game's text boxes (a name, the Family Tree note): Ctrl+V or Shift+Insert pastes, Ctrl+C or Ctrl+Insert copies the box's whole text, Ctrl+X cuts it. Line breaks and tabs in pasted text become spaces, other control characters are left out, and a paste stops at the box's own limit, never inside a character. With either Unicode text setting on, any character can be pasted; with both off, only the letters the original game's fonts can draw (ASCII and Latin-1 from ¢ to ÿ). The keys do nothing anywhere else and never reach the game as letters. Works with or without the Unicode text settings. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game is unmodified again.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "title_screen_player_name_box",
        "label": "Title Screen Player Name Box",
        "description": "On the title screen (Play, Start Over, Manage Games, Quit) the current player's name is shown on a see-through white box (30% opacity), so it is easy to read on the picture behind it. The box is the name's own size plus 8 pixels on every side (the margin the game's own tip boxes keep around their text), and it grows and shrinks with the name: long names, accented letters and any other characters with Render Unicode with In-Game Fonts or Use Unicode Font, or neither. It is drawn behind the name with the game's own drawing, only while a name is shown; nothing else on the screen changes and nothing is saved. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the title screen is the original game's again.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "translations",
        "label": "Translations",
        "description": "Play in another language. The Tools tab's Translations window lists the languages (each by its own name) and applies the choice at the next game start, with no new patching; this setting installs the small companion DLL that shows it. Every line of the game's own text (menus, buttons, emails, random events, tips) is replaced by the chosen translation's line when it has one and when it fits the space the game keeps for it; any other line stays in English, and the game never stops because of a translation. Text the patches add is translated too. Characters beyond Windows-1252 (Turkish, Polish, Russian, Japanese, Chinese...) need Render Unicode with In-Game Fonts or Use Unicode Font. English (original) leaves the game exactly as it is; unticking the setting removes the DLL. Installs a companion DLL in the Virtual Families 2 Patcher Files folder next to the game.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "keep_game_log",
        "label": "Keep the Game's Own Log (ldwLog.txt)",
        "description": "The game's own engine log, ldwLog.txt (in the game's save folder in Documents\\LDW, beside the saves), is kept instead of erased: the original game empties it every time it starts, writes it through a buffer (so a crash loses the last lines) and makes it only when something goes wrong. With this patch every start is marked with a line of its own (---- Game started ----) and every line is added at once, so the log can be read while the game runs and survives a crash. A line that repeats the one before it is written once a minute with how many times it repeated, at most 1,000 lines are written a minute (then one line says how many were left out), and at 4 MiB the file is kept as ldwLog 1.txt (then 2, 3...) and a new ldwLog.txt is started; nothing is ever deleted. The lines are the game's own (a missing picture, sound or font, a damaged string table, a family member whose walk was blocked, a clock out of bounds); nothing in a save changes. **Needs Patch game executable (always on).** On by default. Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it and the game keeps its log the original way again.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "invisible_upgrades_graphics",
        "label": "Invisible Workspace Upgrades",
        "description": "Optional visual mod. Replaces Images/Upgrades workspace graphics with bundled invisible upgrade graphics. Uncheck it and click Enable/Disable Patches to restore bundled vanilla upgrade graphics.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "transparent_decor_tab",
        "label": "Transparent Decor Tab",
        "description": "Makes the purple Decor tab transparent. Credit to swedane on LDWForums.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "optional_visual_mod_graphics",
        "label": "Add loose optional visual mod graphics",
        "description": "Adds loose OptionalVisualMods image files. Furniture graphics go in Images/Furniture; future Workshop, Kitchen, and Office upgrade graphics go in Images/Upgrades; animation strips and other images go in Images.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "optional_song_mods",
        "label": "Add optional song mods",
        "description": "Adds both Virtual Families 1 and 2 songs to the game. When unchecked, click Enable/Disable Patches again to rebuild the modded folder with the original vanilla songs.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "louder_pet_sounds",
        "label": "Louder Pet Sounds",
        "description": "Makes the sounds of the pets louder when you click them: the dog, the cat, the hamster, the lizard and the spider. The game's own files are quiet; these are the same 17 sounds, made as loud as the game's other sounds. They still follow the game's sound volume. The turtle has no sound in this game. Uncheck it and click Enable/Disable Patches to get the original sounds back. Saves are not changed.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "misc_graphics_fixes",
        "label": "Misc Graphics Fixes",
        "description": "Fixes various graphics bugs, including the Super Fridge ice maker position.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "glowing_collectibles",
        "label": "Glowing Collectibles",
        "description": "Adds a white glow around grabbable objects for easier visibility.",
        "default": True,
        "category": "optional",
    },
    {
        "id": "cheat_upgrades",
        "label": "Cheat Upgrades",
        "description": "Enables the cheat-only executable overlay. Adds function-grouped money, food, achievement/puzzle/collection, price, and malfunction rows, including Trigger all house malfunctions and Fix all house malfunctions. Trigger makes the Router offline and Fix returns it online; Fix clears all 11 malfunction props without resetting ants. The Dryer lint fire remains a legitimate native random malfunction and requires a Dryer. Price modes affect every purchase routed through the store price calculator; Reset Price Multiplier restores original calculated prices. Rebuying Maid/Gardener fires that worker; rebuying an owned house renovation `0xE1-0xEA` returns it and rebuilds the native content map so the renovation can be purchased again. Anti-Spam Software and Rockhound Certificate are independently repurchaseable in every patched executable, including saves where the effect flag is already cleared; buying an active row removes its state at zero price. Other B150 cheat behavior remains absent when this setting is disabled. Off by default (owner 2026-11-01: cheats are off unless chosen). Three rows (Force Successful Pregnancy, Anti-Spam Software Ownership and Rockhound Certificate Ownership) are listed only while Free and Guaranteed Cheats is ticked as well. Also adds the free Story / Cheat Upgrades row (the Virtual Families 1 patcher's page): set one family member's exact age (0 to 100,000,000 years), health, happiness and energy (0-100; 0 asks first) and Fed (0-99), and buttons that buy Revive a Family Member, Pick an Event and Custom Events at their own prices (greyed out while their settings are off). A grown-up made a child, a child made older than 18 or an age past the game's oldest asks \"do this at your own risk\" first (Cancel is the default). Installs a small companion DLL in the Virtual Families 2 Patcher Files folder next to the game; unticking the setting removes it. Not yet tested in a running game.",
        "default": False,
        "category": "optional",
    },
    {
        "id": "free_guaranteed_cheats",
        "label": "Free and Guaranteed Cheats",
        "description": (
            "Cheat, off by default. Unlocks exactly these: on the store's Special Upgrades page (with Cheat Upgrades "
            "ticked), the Force Successful Pregnancy row (the next try for a baby always passes its pregnancy roll), "
            "the Anti-Spam Software Ownership row (installs the Anti-spam Software for $0, without a computer) and the Rockhound "
            "Certificate Ownership row (grants the $1,500 Rockhound Certificate for $0); and a free Time Warp in Time "
            "Controls (unticked, the Time Controls Time Warp costs the store's own Time Warp price); and Revive a "
            "Family Member, Pick an Event and Custom Events (with those settings ticked) cost $0. Unticked, those "
            "three rows are not listed and every other Cheat Upgrades row is unchanged. Nothing in a save is changed: "
            "a Force Successful Pregnancy already bought stays armed."
        ),
        "default": False,
        "category": "optional",
    },
    {
        "id": difficulty_sliders.NEVER_FAILS_SETTING_ID,
        "label": difficulty_sliders.NEVER_FAILS_LABEL,
        "description": (
            "Every piece of career work succeeds: the practice roll that decides whether a family member's work "
            "succeeds always passes, at every career level, so the promotion bar and the pay for the work come "
            "every time. How much a success brings stays the game's own (the "
            "Career Progress Speed and Salary sliders still apply). It wins over the 0.1-10x Skill/Career Practice "
            "Success slider: while this is ticked that slider's number is not used. Nothing in a save is changed. "
            "**Needs Patch game executable (always on).** Off by default and in Owner's Defaults; Select All "
            "Patches ticks it, as in the Virtual Villagers patcher. "
            "Unticked, work succeeds as often as the game (and the slider) says. Not yet tested in a running game."
        ),
        "default": False,
        "category": "optional",
    },
    {
        "id": "no_ai_icons",
        "label": "No AI Icons",
        "description": (
            "Requires Cheat Upgrades. Replaces only the late Special Upgrade icon PNGs with replacement images "
            "sourced from other LDW games, online art sources, or custom-made artwork. Disabling restores the "
            "current Cheat Upgrades icons. On by default, but it only takes effect while Cheat Upgrades is ticked "
            "(those icons belong to Cheat Upgrades rows); ticking Cheat Upgrades ticks it again."
        ),
        "default": True,
        "category": "optional",
    },
]
# The eleven Difficulty Sliders (src/vf2_difficulty_sliders.py), last among the Optional rows.
SETTINGS.extend(difficulty_slider_settings())

SETTING_READINESS = {
    "behavior_patches": {
        "status": "ready_for_player_qa",
        "runtime_ready": True,
        "linked": True,
        "reason": "Fresh B158 Behavior Patches executable overlay and native marker/readback are verified; live behavior frequency, eligibility, save/reload, and crash testing remain a player gate.",
    },
    "mobile_furniture_behaviors": {
        "status": "ready_for_player_qa",
        "runtime_ready": True,
        "linked": True,
        "reason": "Fresh B158 executable section/code-marker readback is verified; supported furniture behavior and gate testing remains a player gate.",
    },
    "island_events": {
        "status": "ready_for_player_qa",
        "runtime_ready": True,
        "linked": True,
        "reason": "Native event registration, exact outcome routing, and x86 linkage are validated; live player behavior and crash proof remain a player gate.",
    },
    "mobile_renovations": {
        "status": "ready_for_player_qa",
        "runtime_ready": True,
        "linked": True,
        "reason": "The enabled renderer, House Renovations rows, descriptors, store-icon DrawItem route, and runtime payload are linked in the selected mobile-renovation executable. Live purchase/save/load QA remains a player gate.",
    },
    "mobile_sound_assets": {
        "status": "ready_for_player_qa",
        "runtime_ready": True,
        "linked": True,
        "reason": "Fresh B158 linked sound route/pointer readback is verified; FMOD decoding and audible parity remain a player gate.",
    },
    "ai_generated_bathroom2_renovations": {
        "status": "ready_for_player_qa",
        "runtime_ready": True,
        "linked": True,
        "reason": "The enabled Bathroom 2 renderer, synthetic House Renovations rows, per-color overlays, curtain selector, descriptors, and runtime payload are linked in the selected executable. Live purchase/save/load QA remains a player gate.",
    },
}

OPTIONAL_VISUAL_SWAP_SPECS = [
    {
        "setting": "transparent_menu_bar",
        "sources": [
            ("OptionalVisualMods/Menu-Bar/VF-2-Menu Bar/main_BG.png", "Images/main_BG.png"),
            ("OptionalVisualMods/Menu-Bar/VF-2-Menu Bar/main_BG_ws.png", "Images/main_BG_ws.png"),
        ],
        "note": "Optional transparent bottom menu bar visual swap. Credit to swedane on LDWForums.",
    },
    {
        "setting": "transparent_store_bar",
        "sources": [
            ("OptionalVisualMods/Transparent-Store-Bar/VF2_TransparentStoreBar/main_no-comm.png", "Images/main_no-comm.png"),
        ],
        "note": "Optional transparent bottom store bar visual swap. Credit to Corylea on LDWForums.",
    },
    {
        "setting": "transparent_decor_tab",
        "sources": [
            ("OptionalVisualMods/Purple-Decor-Tab/VF2_Purple_Decor_Tab/decorModeTab.png", "Images/decorModeTab.png"),
        ],
        "note": "Optional transparent purple Decor tab visual swap. Credit to swedane on LDWForums.",
    },
]

OPTIONAL_MAP_SOURCE_DIR = Path("OptionalVisualMods") / "Custom Lorsieab2 Map Images"
INVISIBLE_BASE_SOURCE_DIR = Path("OptionalVisualMods") / "Invisible Furniture - Base Graphics"
INVISIBLE_TRANSPARENT_SOURCE_DIR = Path("OptionalVisualMods") / "Invisible Furniture - Transparent"
INVISIBLE_UPGRADES_SOURCE_DIR = Path("OptionalVisualMods") / "Invisible Workspace Upgrades" / "invisible images"
ORIGINAL_UPGRADES_SOURCE_DIR = Path("OptionalVisualMods") / "Invisible Workspace Upgrades" / "original images"
PATCHER_DISPLAY_NAME = "Virtual Families 2 Restoration/Addition Patcher"
PATCHER_RELEASE_REPO_DISPLAY_NAME = "Virtual Families 2 Restoration/Addition Patcher"
PATCHER_RELEASE_REPO_NAME = "Virtual-Families-2-Restoration-Addition-Patcher"
PATCHER_RELEASES_URL = f"https://github.com/Lorsieab2/{PATCHER_RELEASE_REPO_NAME}/releases"
# The owner: "Check for updates" opens the base repository, not the releases
# page -- the same URL the GUI's link opens (src/offline_vf2_patcher_gui.py).
PATCHER_UPDATES_URL = f"https://github.com/Lorsieab2/{PATCHER_RELEASE_REPO_NAME}/"
MODDED_EXE_OUTPUT_TEMPLATE = "Virtual Families 2 - Modded {build_label}.exe"
MODDED_OUTPUT_FOLDER_TEMPLATE = "VF2-{build_label}-Modded"
STALE_PATCHER_LAUNCHER_NAME = "Virtual Families 2 Restoration-Addition Patcher.exe"
STALE_PATCHER_SHORTCUT_NAME = "Launch GUI.lnk"
STALE_PATCHER_SHORTCUT_STATUS_NAME = "launch_gui_shortcut.json"
TRANSPARENCY_LOG_NAME = "Transparency Log.txt"
# The one folder, beside the .bat launchers at the unzipped folder's top, that holds everything the player
# does not open or read: the scripts, manifest.json, payload/, icons and pictures. Named as the Virtual
# Villagers patcher names its "Virtual Villagers Fun Patcher Files".
PATCHER_FILES_FOLDER = "Virtual Families 2 Fun Patcher Files"
PATCHER_ICON_PNG = "patcher_icon.png"
PATCHER_ICON_ICO = "patcher_icon.ico"
CREATOR_DISCLOSURE = "This offline patcher was created with Codex AI in collaboration with Lorsieab2."
PROJECT_CREATOR_MESSAGE = (
    'Created by Lorsieab2. This is a passion project dedicated to improving the '
    '"Virtual Families 2" experience!\n'
    'No copyright infringement intended! Please support the original game creators! :)'
)
SAVE_COMPATIBILITY_NOTE = "Vanilla Virtual Families 2 saves are compatible with the modded version!"
B150_CHANGELOG_LINES = (
    "- B150 native patch gating: Adds a complete 16-overlay executable matrix for every combination of Island Events, Cheat Upgrades, Holiday Ornaments, and Behavior Patches. Each native feature is present only when its matching manifest setting is enabled; the behavior-disabled core keeps the stock behavior objects.",
    "- B150 Holiday Ornaments hotfix: Replaces unsafe byte insertions inside CCollectionScene::HandleMouse, CCollectableItem::Find, and CCollectableItem::WasItemSpawned with fixed-size near-jump detours to end-of-section code caves. This preserves all native relative branches, repairs The Collector Keep branch, prevents the incomplete Drop path from looping, makes Ornamentologist completion idempotent, retains the stdcall page-count helper, and displays six pages/72 collectibles.",
    "- B150 spontaneous behaviors: Behavior Patches enables Needs to sit down/RestingBody, Mending a button, Ironing clothes, and Checking weight. Checking weight and sit-down are all-ages; mending and ironing start at displayed age 14. Petting retains its manual/native label variants but is deliberately not added to the autonomous candidate table.",
    "- B150 nursing behavior: Behavior Patches makes the native Teaching first words route spontaneous only for nursing mothers carrying a baby and adds Teaching baby how to walk, Talking with baby, Feeding baby, Singing lullabies to baby, Playing with baby, Admiring baby, Playing peek-a-boo with baby, Kissing baby, and Taking pictures of baby.",
    "- B158 Behavior Patches private time: An exact current-generation opposite-sex adult spouse pair with six children can use the native Having Private Romantic Time sequence. The native refusal/argument route is bypassed for that pair, and the TryToMakeBaby entry returns before ChanceOfPregnancy/Impregnate so pregnancy remains 0%; the rule is absent when Behavior Patches is disabled.",
    "- B150 web variations: Browsing web adds Watching memes, Making memes, and Posting memes online to the general pool. Buying stuff online is available only from displayed age 13 upward; the existing teen/adult social-web pool still follows its native age route.",
    "- B150 nap variations: Taking a nap can show Dreaming of Isola, Dreaming of family, Dreaming of pets, Dreaming of friends, Dreaming of the future, Dreaming of the beach, Dreaming of snow, Dreaming of holidays, Dreaming of vacations, Dreaming of roller coasters, Dreaming of climbing mountains, Dreaming of camping, Dreaming of family trips, Dreaming of the countryside, Dreaming of LDW games, Dreaming of the city, Dreaming of the forest, Dreaming of unicorns, Dreaming of fish, Dreaming of jungles, Dreaming of tropical islands, Dreaming of skyscrapers, Dreaming of floating in space, Dreaming of treasure, Dreaming of getting rich, Dreaming of adventures, Dreaming of swimming, Dreaming of flying, Dreaming of falling, or Dreaming of discovering something.",
    "- B150 sit-down variations: The all-age pool includes Thinking, Taking a moment to reflect, Taking a break, Enjoying life, Enjoying the scenery, Resting, Resting eyes, Resting feet, Relaxing for a bit, Thinking of weekend plans, Thinking of family, Thinking of friends, Thinking of pets, Thinking of vacations, Thinking of what to watch next, Thinking of relatives, Texting, Playing games on phone, Scrolling on phone, Checking social media on phone, Scrapbooking, Texting friends, Texting family, and Texting relatives. Displayed age 19+ also receives Thinking of children, Thinking of grandchildren, Thinking of spouse, and Texting spouse; Thinking of work requires age 19+ with a career; Thinking of school is for anyone who is not an age-19+ career holder; Texting boyfriend is female-only and Texting girlfriend male-only at displayed ages 14-18.",
    "- B150 sink, snow, and native-gate audit: Behavior Patches enables the direct bathroom-sink subroutines by cloning the stock sink candidate gates, retains the existing face-mask/nails/lotion/sunscreen and female grooming pools, and adds Putting on jewelry only for females age 14+. North-shower, snow-play, and other registered variation routes preserve their native object/age/gender gates; snow play is enabled only while Weather.currentType is Snowing.",
    "- B150 praise stability hotfix: Normal praise now captures the exact 0x28-byte action label before InvokeReward calls ForgetPlans, restores it before the restarted behavior wrapper runs, and restores it again after StartNewBehavior. This fixes the remaining variation-string reroll without changing the deliberate over-praise RunAway path.",
    "- B150 collection and puzzle cheats: Reset Ants restarts world-state puzzle 0x13, clears ant props 0x4D-0x54, and reseeds the native starting ant pieces. Reset all collections uses the native collection reset, raw-clears completed/progress state for all page achievements (including cross-overlay Holiday state) and Master Collector, then recomputes Goal Collector from preserved selling goals. Complete all collections fills exactly 12 items per active page and completes the matching page/aggregate achievements.",
    "- B150 price cheats: 2x Prices, 5x Prices, and 100x Prices are mutually exclusive persistent toggles. They multiply the final store price for furniture, Flea Market goods, house renovations, career upgrades, Special Upgrades, and every other purchase routed through CalcPrice; multiplication saturates at signed INT_MAX instead of wrapping. Reset Price Multiplier (0x12C) removes any active 0x128-0x12A mode and restores original calculated store prices; its description is 'Resets store prices to original values.'",
    "- B150 malfunction cheats: Trigger all house malfunctions (0x12B) sets the normal failures and Router Offline prop 0x17; Fix all house malfunctions (0x12D) clears all 11 malfunction props and returns the Router online without touching ant props. The Dryer lint fire prop 0x21 is also a legitimate stock random malfunction: it requires Dryer object 0x48, uses the native repair behavior, and advances Handyman. North leaks remain renovation-gated; Water Pressure Surge adds them only with Island Events.",
    "- B150 reversible upgrades: Under Cheat Upgrades, rebuying Maid or Gardener at the active zero-price row clears the worker timer/active villager and fires that worker. Anti-Spam Software and Rockhound Certificate are independently repurchaseable in every patched executable, including saves where the effect flag is already cleared; buying an active row removes its state at zero price. Rebuying an owned native house renovation `0xE1-0xEA` returns that upgrade, reloads the base content map, reapplies the remaining native renovation records, and saves. Explicit cheat-overlay guards keep the other removal hooks inert when Cheat Upgrades is disabled.",
    "- B150 mobile purchase text: The Brokerage Account description now states that repeated upgrades can increase the Interest Rate up to 11%. This wording follows the visible mobile Special Upgrades/mobile_purchases feature family.",
    "- B150 patcher notices: The GUI, generated README, manifest, and Transparency Log identify Lorsieab2's passion project, ask players to support the original creators, and state that vanilla Virtual Families 2 saves are compatible with the modded version.",
    "- B150 compact package: The exporter prunes every payload file unreachable from manifest source/restore records, rejects accidental .bak generated assets, revalidates retained source hashes and sizes, and records portable base-payload metadata. This removed 1,860 unreachable files (100,244,363 bytes) without removing a selectable feature.",
    "- B150 hotfix verification status: All 16 native feature combinations generated, compiled, linked, passed manifest-gate checks, produced unique EXE hashes, and had clean build logs. All eight Holiday-enabled linked PEs passed direct detour/branch-target validation. Automated validation passed 71 binary-patcher tests plus 56 exporter/runner/GUI tests (127 total). The final export contains 1,075 asset records and 1,112 manifest-reachable payload files after pruning 1,860 unreachable files. Manual in-game verification remains required for the full Collections Chest cycle, praise retention, every autonomous/label eligibility branch, all store categories, reversible workers/upgrades, and simultaneous malfunction/repair gameplay.",
)
B151_CHANGELOG_LINES = (
    "- B151 Holiday Ornaments completion: Uses the exact mobile 1.7.16 collectible IDs 0x9E-0xA9, rarity groups, and three Holiday spawn regions. The desktop total is 19 spawn registrations. Stock Add, Find, WasItemSpawned, and Lucky Rock logic remain byte-identical instead of using the two non-mobile family-match caves associated with the B150 launch crash.",
    "- B151 Collections Chest: Adds the sixth 12-item page in mobile order, corrects every ornament slot against the resized 1024x768 mobile page, keeps the 0x30-byte scene object/hover field intact, routes page counts through a fixed-size DrawScene code cave, extends tooltip rarity buckets, and displays 72 total collectibles only in Holiday-enabled overlays.",
    "- B151 persistence and goals: Explicitly validates Count, ResetCollection, SaveState, and LoadState across the existing 0xAF-entry collection-state block. Master Collector now requires six families, Goal Collector requires 13 goals, Ornamentologist requires 12 unique ornaments, and the achievement notification queue covers all 0x60 rows.",
    "- B151 Collector event: Three relocation-only CanFire calls add Holiday common/uncommon/rare counts to the offer. Stock final eligibility and the Keep branch remain unchanged. Sell routes through a helper that resets unfinished Ornamentologist progress before the stock collection reset tail.",
    "- B151 self-contained art: The 12 ornament icons and 1024x768 collection page are tracked, hash-verified workspace assets. Holiday-disabled outputs remove inherited unused collection PNGs; Holiday-enabled outputs no longer depend on ignored tp225.dat/tp225.pvr files.",
    "- B151 verification: The complete 16-overlay matrix and independent positive/negative linked-PE validator cover spawning, observers, exact item matching, rarity/Lucky Rock thresholds, pickup/completion, chest navigation/tooltips, persistence, achievements, Collector routes, and canonical art. Manual in-game launch, chest, pickup, save/reload, Collector, and collection-cheat testing remains required.",
)
B162_CHANGELOG_LINES = (
    "- B162 renovation repair: Preserves the ten native Home Renovation rows 0xE1-0xEA and appends the mobile renovation rows instead of replacing the native category. The generated mobile category contains 30 total rows when enabled.",
    "- B162 bathroom safety: Bathroom 1 and Bathroom 2 renovation purchases persist their selected state without calling live CDecal refresh methods from the store-click path. Curtain colors are therefore applied through the normal game-load/restart refresh route, and the Bathroom 2 click-crash route is removed.",
    "- B162 Special Upgrades: Keeps the six stock rows, adds four mobile Special Upgrade rows in mobile-enabled overlays, and adds the 36 cheat-upgrade rows when Cheat Upgrades is enabled. The final all-enabled overlay exposes 46 total Special Upgrade rows.",
    "- B162 verification: Rebuilt all 19 native/mobile overlay combinations with unique executable SHA-256 hashes, manifest checks for native-row preservation, restart-only curtain behavior, renovation counts, and Special Upgrade counts. Static and package checks do not replace the required player launch, purchase, restart, save/reload, and Bathroom 2 crash-reproduction checks.",
)
B180_CHANGELOG_LINES = (
    "- B180 added furniture drop routing: The drop dispatcher routes on item id, and only the Invisible Spa Lounger had a route, so the other added pieces placed correctly and then had nothing asking them to act. Routes were added for the Invisible Picnic Table, Invisible Patio Table, Invisible Lounger and the new visible Spa Lounger. The Invisible Lounger is folded into the chaise test so it inherits every chaise behavior rather than a copy of one.",
    "- B180 stock-donor furniture: The Invisible Kiddie Pool, Invisible Full-Size Pool, Invisible Hammock, Invisible Yoga Equipment, Exercise Bike, Home Gym System and Ping-Pong Table borrow stock desktop furniture and are not routed through this dispatcher. The Exercise Bike, Home Gym System, Yoga Equipment and Ping-Pong Table now have villager actions of their OWN rather than relabelled donor actions: each carries its own behaviour id bound to its own handler, reusing the donor's animations and duration but not its identity. The Home Gym System had no action at all before -- it could be bought, placed and never used -- and now has one with ten workout variations. Owning an item never gates a behaviour; it adds an action and removes none, and the stock Treadmill and Pool Table keep their own behaviour and labels unchanged. Note this is what a villager CHOOSES to do on their own. Whether a villager DROPPED on one of these reacts is a separate question and is NOT claimed: that path is the game's own hotspot dispatch, which cannot tell one added item from another.",
    "- B180 action labels: The Ping-Pong Table reads \"Playing ping-pong\" instead of playing pool, and the Exercise Bike reads \"Using the exercise bike\" and \"Doing high-intensity cycling\" instead of the treadmill labels. Animations are unchanged. Each wrapper reads the placed furniture record the villager linked to, so a stock Pool Table or Treadmill keeps its stock labels. The \"Rallying back and forth\" label was removed.",
    "- B180 store checkmarks: Rows whose active state is reversible are checkmarked from live game state at the draw site only: the four Special Upgrades, Unlock Everything In The Store, the three price multipliers and Reset Price Multiplier, both marriage toggles, the pregnancy cheat rows, Anti-Spam and Rockhound ownership, the ten native house renovations, and both added renovation catalogues. The click path still reads the real answer, so reversible rows stay clickable.",
    "- B180 hairstyle icons and Spa Lounger: Hairstyle store icons are cut at frame 5 of 12 on a 56x56 visual frame rather than on the engine 28x56 indexing cell, which had been removing half of every head. A visible Spa Lounger was added alongside the invisible one and shares its route; its receiving half is autonomously selectable and resolves an actual free spa lounger before committing, while the giving half stays a manual drop because it needs a second villager already receiving.",
    "- B180 picnic and patio props: Not shipped. CEnvironment::SetProp accepts prop ids 0x00-0x54 only, and the picnic and patio drink props are 0x55 and 0x56, so passing either would write out of bounds rather than fail cleanly.",
)
INVALID_INSTALL_MESSAGE = (
    "No valid Virtual Families 2 Installation detected! Are you sure you downloaded it from the official website?\n\n"
    "Links:\n"
    "http://www.ldw.com/\n"
    "http://www.virtualfamilies.com/index.php"
)

HOLIDAY_FURNITURE_FILES = {
    "CandleOnHolder",
    "CandyCane",
    "ChristmasCookie",
    "ChristmasTree1",
    "ChristmasTree2",
    "Dreidel",
    "GlassOfEggnog",
    "Gnome1",
    "Gnome2",
    "Gnome3",
    "Gnome4",
    "Gnome5",
    "LargeAngel",
    "LargeStar",
    "Menorah",
    "Ornament1",
    "Ornament2",
    "Ornament3",
    "Ornament4",
    "PenguinDecoration",
    "PlateOfCookies",
    "Poinsettia",
    "PolarBearDecoration",
    "RedBow",
    "ReindeerDecoration",
    "SantaGardenDecoration",
    "SantaWallDecoration",
    "Snowman",
    "StockingLarge",
    "StockingSmall",
    "StringOfLeaves",
    "StringOfLights",
    "ThanksgivingCranberry",
    "ThanksgivingDressing",
    "ThanksgivingGravy",
    "ThanksgivingGreenBeans",
    "ThanksgivingHam",
    "ThanksgivingMashedPotatoes",
    "ThanksgivingPie",
    "ThanksgivingSouffle",
    "ThanksgivingTurkey",
    "WelcomeMat",
    "Wreath1",
    "Wreath2",
}

CUSTOM_COUCH_LDW_POSTER_FILES = {
    "LDWModernPainting4",
    "LDWModernPainting5",
    "LDWPoster1Std",
    "LDWPoster2Std",
    "LDWPoster3Std",
    "LDWPoster4Std",
    "CouchNeonPurpleStd",
    "CouchBrownColorfulStd",
    "CouchGoldColorfulStd",
    "CouchAquaStd",
    "CouchPinkColorfulStd",
    "CouchVioletStd",
    "CouchLimeGreenStd",
}

VF3_TV_FILES = {
    "VF3LargeFlatScreenTV",
    "VF3SmallFlatScreenTV",
    "FathersFavoriteTV",
    "VF3LargeFlatScreenTVAnim",
    "VF3LargeFlatScreenTVAnimEast",
    "VF3SmallFlatScreenTVAnim",
    "VF3SmallFlatScreenTVAnimEast",
    "FathersFavoriteTVAnim",
    "FathersFavoriteTVAnimEast",
}

MOBILE_PURCHASE_ICON_FILES = {
    "BrokerUpgrade_icon",
    "FoodClub_icon",
    "HealthPlan_icon",
    "LuckyRock_icon",
}

OFFICIAL_INSTALL_TOP_LEVEL_ENTRIES = [
    "Assets",
    "fmod.dll",
    "icon.bmp",
    "Images",
    "ldw.ini",
    "libjpeg-9.dll",
    "libpng16-16.dll",
    "Readme.txt",
    "SDL2.dll",
    "SDL2_image.dll",
    "Sounds",
    "uninst.exe",
    "Virtual Families 2.url",
    "zlib1.dll",
]

RUNTIME_REQUIRED_FILES = [
    "fmod.dll",
    "icon.bmp",
    "ldw.ini",
    "libjpeg-9.dll",
    "libpng16-16.dll",
    "Readme.txt",
    "SDL2.dll",
    "SDL2_image.dll",
    "uninst.exe",
    "Virtual Families 2.url",
    "zlib1.dll",
]

RUNTIME_REQUIRED_DIRS = [
    {"path": "Images", "min_files": 600},
    {"path": "Sounds", "min_files": 300},
    {"path": "Assets", "min_files": 200},
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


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


def require_vf2_pe32_x86(path: Path, *, label: str) -> dict[str, Any]:
    """Reject non-PE and non-x86 executable payloads before bundle export."""
    structure = pe_structure_fingerprint(path)
    if structure is None:
        raise ValueError(f"{label} is not a valid PE32 executable: {path}")
    if structure.get("machine") != "0x14c":
        raise ValueError(
            f"{label} is not a 32-bit x86 executable: {path} "
            f"(machine={structure.get('machine')})"
        )
    if not structure.get("sections"):
        raise ValueError(f"{label} has no PE sections: {path}")
    return structure


def runtime_flag_variant_for_exe(
    path: Path,
    *,
    section_name: str,
    expected_byte: int,
    replacement_byte: int,
    note: str,
) -> dict[str, Any]:
    """Build one exact-SHA post-asset variant from a one-byte PE section."""
    structure = pe_structure_fingerprint(path)
    if structure is None:
        raise ValueError(f"Runtime-flag executable is not a valid PE32 image: {path}")
    matches = [
        section
        for section in structure["sections"]
        if section.get("name") == section_name
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one {section_name} section in {path}, found {len(matches)}."
        )
    section = matches[0]
    virtual_size = int(str(section["virtual_size"]), 0)
    raw_size = int(str(section["raw_data_size"]), 0)
    raw_offset = int(str(section["raw_data_pointer"]), 0)
    characteristics = int(str(section["characteristics"]), 0)
    if virtual_size != 1 or raw_size < 1:
        raise ValueError(
            f"{section_name} in {path} must contain exactly one initialized runtime byte."
        )
    if not (characteristics & 0x80000000):
        raise ValueError(f"{section_name} in {path} is not writable.")
    data = path.read_bytes()
    if raw_offset >= len(data) or data[raw_offset] != expected_byte:
        actual = data[raw_offset] if raw_offset < len(data) else None
        actual_text = f"{actual:02x}" if actual is not None else "end-of-file"
        raise ValueError(
            f"{section_name} default byte mismatch in {path}: "
            f"expected {expected_byte:02x}, got {actual_text}"
        )
    return {
        "asset_sha256": sha256_file(path),
        "offset": f"0x{raw_offset:x}",
        "expected_asset_bytes": f"{expected_byte:02X}",
        "replacement_bytes": f"{replacement_byte:02X}",
        "note": note,
    }


def _is_persisted_byte_flag(runtime_flag: dict[str, Any]) -> bool:
    """Does this contract positively describe the persisted-byte storage?

    The toggle moved out of a free-standing .vf2same PE section and into the
    native save payload, so its contract legitimately has no source_section.
    Recognising that by the ABSENCE of a key meant a malformed contract -- a
    misspelled source_section, say -- looked identical to the new format and
    the setting was quietly dropped from the bundle. Require the new shape to
    say what it is instead.
    """
    if not isinstance(runtime_flag.get("storage"), str):
        return False
    # type() and not isinstance(): JSON true equals 1 in Python. The two byte
    # values are exact, so a typo ("0O") is refused instead of skipped over.
    if type(runtime_flag.get("size")) is not int or runtime_flag["size"] != 1:
        return False
    return runtime_flag.get("default") == "00" and runtime_flag.get("enabled") == "01"


# The one-byte runtime-flag PE section each setting's post-asset toggle flips.
# The single source of truth: the emitters below look their section up here,
# and work/verify_offline_bundle_zip.py imports this table to bind each
# shipped record to its section, so a record carrying another setting's
# section (swapped notes and variants) cannot pass the release gate.
RUNTIME_FLAG_SECTION_BY_SETTING = {
    "allow_older_pregnancies": ".vf2preg",
    "older_villager_mortality": ".vf2mort",
    "fix_vanilla_game_bugs": ".vf2bugs",
    "time_controls": ".vf2time",
    "up_to_28_children": ".vf2kids",
    "family_history": ".vf2hist",
    "last_names": ".vf2lnam",
    "skin_tones": ".vf2skin",
    "r_refreshes_store": ".vf2rfsh",
    "revive": ".vf2rviv",
    "pick_an_event": ".vf2pkev",
    "all_children_collect_together": ".vf2coll",
    "custom_events": ".vf2cuev",
    "render_unicode_in_game_fonts": ".vf2utxt",
    "use_unicode_font": ".vf2ufnt",
    "copy_paste_text_boxes": ".vf2clip",
    "title_screen_player_name_box": ".vf2tbox",
    "keep_game_log": ".vf2glog",
    "translations": ".vf2trns",
    "expanded_flea_market": ".vf2flea",
    "free_guaranteed_cheats": ".vf2free",
    "all_outfits_hairstyles": ".vf2clth",
    "same_sex_marriage": ".vf2same",
    "holiday_furniture": ".vf2goal",
    "mobile_furniture_behaviors": ".vf2beh",
    "store_scroll_bar": ".vf2scrl",
}


def setting_runtime_flag_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    runtime_flag: dict[str, Any],
    section_name: str,
    setting_id: str,
    feature_label: str,
) -> list[dict[str, Any]]:
    """Emit one exact-SHA setting gate covering every linked matrix payload."""
    if RUNTIME_FLAG_SECTION_BY_SETTING.get(setting_id) != section_name:
        raise ValueError(
            f"{setting_id} runtime flag section {section_name} disagrees with "
            "RUNTIME_FLAG_SECTION_BY_SETTING."
        )
    if runtime_flag.get("source_section") != section_name:
        raise ValueError(
            f"Build manifest has an invalid {feature_label} runtime flag contract."
        )
    variants_by_sha: dict[str, dict[str, Any]] = {}
    for source in executable_sources:
        variant = runtime_flag_variant_for_exe(
            source,
            section_name=section_name,
            expected_byte=0,
            replacement_byte=1,
            note=f"Enable {feature_label} in {source.name}.",
        )
        sha = str(variant["asset_sha256"]).lower()
        prior = variants_by_sha.get(sha)
        if prior is not None and prior["offset"] != variant["offset"]:
            raise ValueError(
                f"Duplicate executable SHA {sha} has conflicting "
                f"{section_name} offsets."
            )
        variants_by_sha[sha] = variant
    if not variants_by_sha:
        raise ValueError(f"{feature_label} has no exported executable payloads.")
    return [
        {
            "file_path": output_exe_name,
            "requires": ["core_executable", setting_id],
            "note": (
                f"Exact-SHA runtime toggle for {feature_label} "
                f"({section_name})."
            ),
            "variants": list(variants_by_sha.values()),
        }
    ]


def older_pregnancy_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("AllowOlderPregnancies")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError(
            "Build manifest has an invalid AllowOlderPregnancies contract."
        )
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["allow_older_pregnancies"],
        setting_id="allow_older_pregnancies",
        feature_label="Allow Older Pregnancies",
    )


def older_mortality_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("OlderVillagerMortality")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError(
            "Build manifest has an invalid OlderVillagerMortality contract."
        )
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["older_villager_mortality"],
        setting_id="older_villager_mortality",
        feature_label="Older Villager Mortality Curve",
    )


def fix_vanilla_game_bugs_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("FixVanillaGameBugs")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError(
            "Build manifest has an invalid FixVanillaGameBugs contract."
        )
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["fix_vanilla_game_bugs"],
        setting_id="fix_vanilla_game_bugs",
        feature_label="Fix Vanilla Game Bugs",
    )


def time_controls_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("TimeControls")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid TimeControls contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["time_controls"],
        setting_id="time_controls",
        feature_label="Time Controls",
    )


TIME_CONTROLS_PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
TIME_CONTROLS_DLL_NAME = "vf2time_b200.dll"
TIME_CONTROLS_INI_NAME = "vf2time.ini"
TIME_CONTROLS_INI_TEXT = "[Patches]\r\nTimeControls=1\r\n"


def time_controls_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The companion DLL and its one-line ini, placed beside the game only while Time Controls is on.

    The executable carries a dormant loader (.vf2time byte, 0 in every build); the post-asset toggle
    sets it to 1 and these two files are what that loader loads. With the setting off the files are
    removed and the byte stays 0: the game never looks for the DLL.
    """
    contract = build_manifest_data.get("TimeControls")
    if not isinstance(contract, dict):
        return []
    if contract.get("companion_dll") != TIME_CONTROLS_DLL_NAME or contract.get("companion_ini") != TIME_CONTROLS_INI_NAME:
        raise ValueError("Build manifest's TimeControls contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Time Controls loader; pass --time-controls-dll with the built "
            f"{TIME_CONTROLS_DLL_NAME} (runtime\\native\\build_b200time.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != TIME_CONTROLS_DLL_NAME:
        raise ValueError(f"--time-controls-dll must be an existing {TIME_CONTROLS_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Time Controls DLL")
    data = dll_path.read_bytes()
    if b"B200Time_Startup" not in data or b"B200Time_TestPlan" in data:
        raise ValueError("The Time Controls DLL must be the shipped build (exports B200Time_Startup, no test entry points).")
    payload_dir = bundle_dir / "payload" / "TimeControls"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / TIME_CONTROLS_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / TIME_CONTROLS_INI_NAME
    staged_ini.write_bytes(TIME_CONTROLS_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Time Controls companion DLL, loaded by the executable's dormant .vf2time loader."),
        (staged_ini, "Time Controls switch (TimeControls=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "time_controls"],
            "note": note + " Disabling Time Controls removes only this exact file.",
        })
    return records


def up_to_28_children_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("UpTo28Children")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid UpTo28Children contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["up_to_28_children"],
        setting_id="up_to_28_children",
        feature_label="Up to 28 Children",
    )


UP_TO_28_CHILDREN_DLL_NAME = "vf2kids_b200.dll"
UP_TO_28_CHILDREN_INI_NAME = "vf2kids.ini"
UP_TO_28_CHILDREN_INI_TEXT = "[Patches]\r\nUpTo28Children=1\r\n"


def up_to_28_children_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The companion DLL and its one-line ini, placed beside the game only while Up to 28 Children is on.

    The executable carries a dormant loader (.vf2kids byte, 0 in every build); the post-asset toggle
    sets it to 1 and these two files are what that loader loads (after the Time Controls DLL). With
    the setting off the files are removed and the byte stays 0: the game never looks for the DLL.
    """
    contract = build_manifest_data.get("UpTo28Children")
    if not isinstance(contract, dict):
        return []
    if (contract.get("companion_dll") != UP_TO_28_CHILDREN_DLL_NAME
            or contract.get("companion_ini") != UP_TO_28_CHILDREN_INI_NAME):
        raise ValueError("Build manifest's UpTo28Children contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Up to 28 Children loader; pass --up-to-28-children-dll with the built "
            f"{UP_TO_28_CHILDREN_DLL_NAME} (runtime\\native\\build_b200kids.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != UP_TO_28_CHILDREN_DLL_NAME:
        raise ValueError(f"--up-to-28-children-dll must be an existing {UP_TO_28_CHILDREN_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Up to 28 Children DLL")
    data = dll_path.read_bytes()
    if b"B200Kids_Startup" not in data or b"B200Kids_TestPlan" in data:
        raise ValueError(
            "The Up to 28 Children DLL must be the shipped build (exports B200Kids_Startup, no test entry points)."
        )
    payload_dir = bundle_dir / "payload" / "UpTo28Children"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / UP_TO_28_CHILDREN_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / UP_TO_28_CHILDREN_INI_NAME
    staged_ini.write_bytes(UP_TO_28_CHILDREN_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Up to 28 Children companion DLL, loaded by the executable's dormant .vf2kids loader."),
        (staged_ini, "Up to 28 Children switch (UpTo28Children=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "up_to_28_children"],
            "note": note + " Disabling Up to 28 Children removes only this exact file.",
        })
    return records


def family_history_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("FamilyHistory")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid FamilyHistory contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["family_history"],
        setting_id="family_history",
        feature_label="Family History log",
    )


FAMILY_HISTORY_DLL_NAME = "vf2history_b200.dll"
FAMILY_HISTORY_INI_NAME = "vf2history.ini"
FAMILY_HISTORY_INI_TEXT = "[Patches]\r\nFamilyHistory=1\r\n"


def family_history_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The companion DLL and its one-line ini, placed beside the game only while Family History log is on.

    The executable carries a dormant loader (.vf2hist byte, 0 in every build); the post-asset toggle sets it
    to 1 and these two files are what that loader loads (after the Time Controls and Up to 28 Children DLLs).
    With the setting off the files are removed and the byte stays 0: the game never looks for the DLL. A
    build without the loader (B203 and earlier) has no FamilyHistory contract and gets no records.
    """
    contract = build_manifest_data.get("FamilyHistory")
    if not isinstance(contract, dict):
        return []
    if (contract.get("companion_dll") != FAMILY_HISTORY_DLL_NAME
            or contract.get("companion_ini") != FAMILY_HISTORY_INI_NAME):
        raise ValueError("Build manifest's FamilyHistory contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Family History loader; pass --family-history-dll with the built "
            f"{FAMILY_HISTORY_DLL_NAME} (runtime\\native\\build_b200history.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != FAMILY_HISTORY_DLL_NAME:
        raise ValueError(f"--family-history-dll must be an existing {FAMILY_HISTORY_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Family History DLL")
    data = dll_path.read_bytes()
    if b"B200History_Startup" not in data or b"B200History_TestPlan" in data:
        raise ValueError(
            "The Family History DLL must be the shipped build (exports B200History_Startup, no test entry points)."
        )
    payload_dir = bundle_dir / "payload" / "FamilyHistory"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / FAMILY_HISTORY_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / FAMILY_HISTORY_INI_NAME
    staged_ini.write_bytes(FAMILY_HISTORY_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Family History companion DLL, loaded by the executable's dormant .vf2hist loader."),
        (staged_ini, "Family History switch (FamilyHistory=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "family_history"],
            "note": note + " Disabling Family History log removes only this exact file.",
        })
    return records


def last_names_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("LastNames")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid LastNames contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["last_names"],
        setting_id="last_names",
        feature_label="Last Names",
    )


LAST_NAMES_DLL_NAME = "vf2lastnames_b200.dll"
LAST_NAMES_INI_NAME = "vf2lastnames.ini"
LAST_NAMES_INI_TEXT = "[Patches]\r\nLastNames=1\r\n"


def last_names_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Last Names companion DLL and its one-line ini, beside the game only while Last Names is on (the .vf2lnam
    byte is the loader's, loaded right after the Family History DLL; with the setting off both files are removed and
    the byte stays 0). A build without the loader (B210 and earlier) has no LastNames contract and gets no records."""
    contract = build_manifest_data.get("LastNames")
    if not isinstance(contract, dict):
        return []
    if contract.get("companion_dll") != LAST_NAMES_DLL_NAME or contract.get("companion_ini") != LAST_NAMES_INI_NAME:
        raise ValueError("Build manifest's LastNames contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Last Names loader; pass --last-names-dll with the built "
            f"{LAST_NAMES_DLL_NAME} (runtime\\native\\build_b200lastnames.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != LAST_NAMES_DLL_NAME:
        raise ValueError(f"--last-names-dll must be an existing {LAST_NAMES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Last Names DLL")
    data = dll_path.read_bytes()
    if b"B200LastNames_Startup" not in data or b"B200LastNames_TestPlan" in data:
        raise ValueError(
            "The Last Names DLL must be the shipped build (exports B200LastNames_Startup, no test entry points)."
        )
    payload_dir = bundle_dir / "payload" / "LastNames"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / LAST_NAMES_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / LAST_NAMES_INI_NAME
    staged_ini.write_bytes(LAST_NAMES_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Last Names companion DLL, loaded by the executable's dormant .vf2lnam loader."),
        (staged_ini, "Last Names switch (LastNames=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "last_names"],
            "note": note + " Disabling Last Names removes only this exact file.",
        })
    return records


NUMBER_NAMES_DLL_NAME = "vf2numbers_b200.dll"
NUMBER_NAMES_INI_NAME = "vf2numbers.ini"
NUMBER_NAMES_INI_TEXT = "[Patches]\r\nNumberNamesAutomatically=1\r\n"


def number_names_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Number Duplicate Names Automatically DLL and its one-line ini, beside the game only while that setting AND
    Last Names are on. No executable byte: the Last Names DLL (itself loaded by the executable's .vf2lnam loader)
    loads vf2numbers_b200.dll when vf2numbers.ini says NumberNamesAutomatically=1 and asks it for each baby's number
    (docs/NUMBER_NAMES.md). A build without the Last Names loader (no LastNames contract) gets no records."""
    if not isinstance(build_manifest_data.get("LastNames"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Last Names loader; pass --number-names-dll with the built "
            f"{NUMBER_NAMES_DLL_NAME} (runtime\\native\\build_b200numbers.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != NUMBER_NAMES_DLL_NAME:
        raise ValueError(f"--number-names-dll must be an existing {NUMBER_NAMES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Number Names DLL")
    data = dll_path.read_bytes()
    if b"B200Numbers_Next" not in data:
        raise ValueError("The Number Names DLL must be the shipped build (exports B200Numbers_Next).")
    payload_dir = bundle_dir / "payload" / "NumberNames"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / NUMBER_NAMES_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / NUMBER_NAMES_INI_NAME
    staged_ini.write_bytes(NUMBER_NAMES_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Number Duplicate Names Automatically companion DLL, loaded by the Last Names DLL."),
        (staged_ini, "Number Duplicate Names Automatically switch (NumberNamesAutomatically=1) read by the Last "
                     "Names DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "last_names", "number_names_automatically"],
            "note": note + " Disabling Number Duplicate Names Automatically removes only this exact file.",
        })
    return records


FAMILY_STATISTICS_DLL_NAME = "vf2stats_b200.dll"
FAMILY_STATISTICS_INI_NAME = "vf2stats.ini"
FAMILY_STATISTICS_INI_TEXT = "[Patches]\r\nFamilyStatistics=1\r\n"


def family_statistics_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Family Statistics DLL and its one-line ini, beside the game only while Family Statistics AND the Family
    History log are on. No executable byte: the Family History DLL (itself loaded by the executable's .vf2hist
    loader) loads vf2stats_b200.dll when vf2stats.ini says FamilyStatistics=1 and chains theGameState's Save slot
    for it. A build without the Family History loader (no FamilyHistory contract) gets no records."""
    if not isinstance(build_manifest_data.get("FamilyHistory"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Family History loader; pass --family-statistics-dll with the built "
            f"{FAMILY_STATISTICS_DLL_NAME} (runtime\\native\\build_b200stats.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != FAMILY_STATISTICS_DLL_NAME:
        raise ValueError(f"--family-statistics-dll must be an existing {FAMILY_STATISTICS_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Family Statistics DLL")
    data = dll_path.read_bytes()
    if b"B200Stats_AfterSave" not in data:
        raise ValueError("The Family Statistics DLL must be the shipped build (exports B200Stats_AfterSave).")
    payload_dir = bundle_dir / "payload" / "FamilyStatistics"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / FAMILY_STATISTICS_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / FAMILY_STATISTICS_INI_NAME
    staged_ini.write_bytes(FAMILY_STATISTICS_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Family Statistics companion DLL, loaded by the Family History DLL."),
        (staged_ini, "Family Statistics switch (FamilyStatistics=1) read by the Family History DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "family_history", "family_statistics"],
            "note": note + " Disabling Family Statistics removes only this exact file.",
        })
    return records


MONEY_EVENTS_DLL_NAME = "vf2moneyevents_b200.dll"
MONEY_EVENTS_INI_NAME = "vf2moneyevents.ini"
MONEY_EVENTS_INI_TEXT = "[Patches]\r\nEventsScaleWithMoney=1\r\n"
# Each record needs the Family History log too (its DLL loads this one), so the patcher ticks the log with the row and
# unticks the row with the log (setting_dependencies), as Family Statistics.
MONEY_EVENTS_REQUIRES = ["core_executable", "family_history", "events_scale_with_money"]
# runtime/b200_money_events_sites.py PROVEN: its pins are proved on the B200 and B209 core executables, so a bundle may
# ship the DLL (tests/test_b200_money_events.py keeps both equal; a DLL is refused while they are not proven).
MONEY_EVENTS_PINS_PROVEN = True


def money_events_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Random Events Scale With Money: its DLL and one-line ini, beside the game only while the setting AND the Family
    History log are on. No executable byte: the Family History DLL (itself loaded by the executable's .vf2hist loader)
    loads vf2moneyevents_b200.dll when vf2moneyevents.ini says EventsScaleWithMoney=1, after its own pins are proved.
    A build without the Family History loader (no FamilyHistory contract), or no --money-events-dll, gets no records
    (the row is then not offered); a DLL whose pins are not proven (MONEY_EVENTS_PINS_PROVEN) is refused."""
    if not isinstance(build_manifest_data.get("FamilyHistory"), dict) or dll_path is None:
        return []
    if not MONEY_EVENTS_PINS_PROVEN:
        raise ValueError("Random Events Scale With Money's pins are NOT PROVEN on a B200 core executable "
                         "(runtime/b200_money_events_sites.py); prove them before shipping --money-events-dll.")
    if not dll_path.is_file() or dll_path.name != MONEY_EVENTS_DLL_NAME:
        raise ValueError(f"--money-events-dll must be an existing {MONEY_EVENTS_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Random Events Scale With Money DLL")
    data = dll_path.read_bytes()
    if b"B200MoneyEvents_Startup" not in data or b"B200MoneyEvents_Scale" not in data:
        raise ValueError("The Random Events Scale With Money DLL must be the shipped build (exports "
                         "B200MoneyEvents_Startup and B200MoneyEvents_Scale).")
    payload_dir = bundle_dir / "payload" / "MoneyEvents"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / MONEY_EVENTS_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / MONEY_EVENTS_INI_NAME
    staged_ini.write_bytes(MONEY_EVENTS_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Random Events Scale With Money companion DLL, loaded by the Family History DLL."),
        (staged_ini, "Random Events Scale With Money switch (EventsScaleWithMoney=1) read by the Family History DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": list(MONEY_EVENTS_REQUIRES),
            "note": note + " Disabling Random Events Scale With Money removes only this exact file.",
        })
    return records


SKIN_TONES_DLL_NAME = "vf2skin_b200.dll"
SKIN_TONES_INI_NAME = "vf2skin.ini"
SKIN_TONES_INI_TEXT = "[Patches]\r\nSkinTones=1\r\n"
SKIN_TONES_MASK_FOLDER = "Skin Masks"
SKIN_TONES_MASKS = ROOT / "patcher_assets" / "skin_masks"


def skin_tones_held() -> bool:
    """True while Skin Tones is held for the next release (the owner's decision, 2026-11-28: B210 ships without it
    while the owner hand-edits the skin masks). The one switch is vf2_skin_tones.HELD_FOR_NEXT_RELEASE, which the
    Tools tab reads too. While held, a bundle has no skin_tones setting row and no Skin Tones records (no DLL, ini or
    mask pictures, no .vf2skin toggle), so the executables' dormant .vf2skin byte stays 00 as built."""
    import vf2_skin_tones
    return bool(vf2_skin_tones.HELD_FOR_NEXT_RELEASE)


def held_setting_ids() -> set[str]:
    """The settings left out of every bundle because the owner holds them for the next release."""
    return {"skin_tones"} if skin_tones_held() else set()


def skin_tones_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Skin Tones companion DLL, its one-line ini and its mask pictures, placed beside the game only while Skin
    Tones is on.

    The executable carries a dormant loader (.vf2skin byte, 0 in every build); the post-asset toggle sets it to 1 and
    these files are what that loader loads (right after the Family History DLL; it does not need it). The masks
    (patcher_assets/skin_masks, made by runtime/tools/gen_b200_skin_masks.py: shapes only, no game pixel) each get
    their own record under "Skin Masks". With the setting off the files are removed and the byte stays 0. A build
    without the loader (B209 and earlier) has no SkinTones contract and gets no records.
    """
    contract = build_manifest_data.get("SkinTones")
    if not isinstance(contract, dict):
        return []
    if contract.get("companion_dll") != SKIN_TONES_DLL_NAME or contract.get("companion_ini") != SKIN_TONES_INI_NAME:
        raise ValueError("Build manifest's SkinTones contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Skin Tones loader; pass --skin-tones-dll with the built "
            f"{SKIN_TONES_DLL_NAME} (runtime\\native\\build_b200skin.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != SKIN_TONES_DLL_NAME:
        raise ValueError(f"--skin-tones-dll must be an existing {SKIN_TONES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Skin Tones DLL")
    data = dll_path.read_bytes()
    if b"B200Skin_Startup" not in data or b"B200Skin_TestScanAddress" in data:
        raise ValueError("The Skin Tones DLL must be the shipped build (exports B200Skin_Startup, no test entry points).")
    masks_json = json.loads((SKIN_TONES_MASKS / "masks.json").read_text(encoding="utf-8"))
    masks = [m["sheet"] for m in masks_json["masks"]] + [m["mask"] for m in masks_json["holiday_masks"]]
    payload_dir = bundle_dir / "payload" / "SkinTones"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = [(payload_dir / SKIN_TONES_DLL_NAME, data, SKIN_TONES_DLL_NAME,
               "Skin Tones companion DLL, loaded by the executable's dormant .vf2skin loader."),
              (payload_dir / SKIN_TONES_INI_NAME, SKIN_TONES_INI_TEXT.encode("ascii"), SKIN_TONES_INI_NAME,
               "Skin Tones switch (SkinTones=1) read by the companion DLL.")]
    for name in masks:
        raw = (SKIN_TONES_MASKS / name).read_bytes()
        if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[24:29] not in (bytes([1, 0, 0, 0, 0]), bytes([8, 0, 0, 0, 0])):
            raise ValueError(f"Skin mask {name} is not a 1-bit or 8-bit grey picture (masks hold shapes only).")
        staged.append((payload_dir / SKIN_TONES_MASK_FOLDER / name, raw, f"{SKIN_TONES_MASK_FOLDER}/{name}",
                       "Skin Tones mask picture (shape only, no game art)."))
    records: list[dict[str, Any]] = []
    for path, raw, target, note in staged:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{target}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "skin_tones"],
            "note": note + " Disabling Skin Tones removes only this exact file.",
        })
    return records


def skin_tones_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("SkinTones")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid SkinTones contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["skin_tones"],
        setting_id="skin_tones",
        feature_label="Skin Tones",
    )


def store_refresh_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("StoreRefresh")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid StoreRefresh contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["r_refreshes_store"],
        setting_id="r_refreshes_store",
        feature_label="R Refreshes the Store",
    )


def revive_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("Revive")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid Revive contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["revive"],
        setting_id="revive",
        feature_label="Revive",
    )


def pick_event_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Pick an Event: the dormant .vf2pkev byte lists its Special Upgrades row (no companion file)."""
    contract = build_manifest_data.get("PickEvent")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid PickEvent contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["pick_an_event"],
        setting_id="pick_an_event",
        feature_label="Pick an Event",
    )


def collect_together_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """All Children Collect Together: the dormant .vf2coll byte gates the pickup hook (no companion file)."""
    contract = build_manifest_data.get("AllChildrenCollectTogether")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid AllChildrenCollectTogether contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["all_children_collect_together"],
        setting_id="all_children_collect_together",
        feature_label="All Children Collect Together",
    )


def custom_events_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Custom Events: the dormant .vf2cuev byte loads its DLL and lists its Special Upgrades row."""
    contract = build_manifest_data.get("CustomEvents")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid CustomEvents contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["custom_events"],
        setting_id="custom_events",
        feature_label="Custom Events",
    )


REVIVE_DLL_NAME = "vf2revive_b200.dll"
REVIVE_INI_NAME = "vf2revive.ini"
REVIVE_INI_TEXT = "[Patches]\r\nRevive=1\r\n"


def revive_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Revive companion DLL and its one-line ini, beside the game only while Revive is on (the .vf2rviv byte
    is the loader's; with the setting off both files are removed and the byte stays 0)."""
    contract = build_manifest_data.get("Revive")
    if not isinstance(contract, dict):
        return []
    if contract.get("companion_dll") != REVIVE_DLL_NAME or contract.get("companion_ini") != REVIVE_INI_NAME:
        raise ValueError("Build manifest's Revive contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Revive loader; pass --revive-dll with the built "
            f"{REVIVE_DLL_NAME} (runtime\\native\\build_b200revive.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != REVIVE_DLL_NAME:
        raise ValueError(f"--revive-dll must be an existing {REVIVE_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Revive DLL")
    data = dll_path.read_bytes()
    if b"B200Revive_Startup" not in data:
        raise ValueError("The Revive DLL must be the shipped build (exports B200Revive_Startup).")
    payload_dir = bundle_dir / "payload" / "Revive"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / REVIVE_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / REVIVE_INI_NAME
    staged_ini.write_bytes(REVIVE_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Revive companion DLL, loaded by the executable's dormant .vf2rviv loader."),
        (staged_ini, "Revive switch (Revive=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "revive"],
            "note": note + " Disabling Revive removes only this exact file.",
        })
    return records


STORE_REFRESH_DLL_NAME = "vf2refresh_b200.dll"
STORE_REFRESH_INI_NAME = "vf2refresh.ini"
STORE_REFRESH_INI_TEXT = "[Patches]\r\nRefreshKey=1\r\n"


def store_refresh_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The companion DLL and its one-line ini, placed beside the game only while R Refreshes the Store is on.

    The executable carries a dormant loader (.vf2rfsh byte, 0 in every build); the post-asset toggle sets it
    to 1 and these two files are what that loader loads (after the other companion DLLs). With the setting
    off the files are removed and the byte stays 0: the game never looks for the DLL. A build without the
    loader (B204 and earlier) has no StoreRefresh contract and gets no records.
    """
    contract = build_manifest_data.get("StoreRefresh")
    if not isinstance(contract, dict):
        return []
    if (contract.get("companion_dll") != STORE_REFRESH_DLL_NAME
            or contract.get("companion_ini") != STORE_REFRESH_INI_NAME):
        raise ValueError("Build manifest's StoreRefresh contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the R Refreshes the Store loader; pass --store-refresh-dll with the built "
            f"{STORE_REFRESH_DLL_NAME} (runtime\\native\\build_b200refresh.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != STORE_REFRESH_DLL_NAME:
        raise ValueError(f"--store-refresh-dll must be an existing {STORE_REFRESH_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="R Refreshes the Store DLL")
    data = dll_path.read_bytes()
    if b"B200Refresh_Startup" not in data or b"B200Refresh_TestPlan" in data:
        raise ValueError(
            "The R Refreshes the Store DLL must be the shipped build (exports B200Refresh_Startup, no test "
            "entry points)."
        )
    payload_dir = bundle_dir / "payload" / "StoreRefresh"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / STORE_REFRESH_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / STORE_REFRESH_INI_NAME
    staged_ini.write_bytes(STORE_REFRESH_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "R Refreshes the Store companion DLL, loaded by the executable's dormant .vf2rfsh loader."),
        (staged_ini, "R Refreshes the Store switch (RefreshKey=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "r_refreshes_store"],
            "note": note + " Disabling R Refreshes the Store removes only this exact file.",
        })
    return records


CUSTOM_EVENTS_DLL_NAME = "vf2customevents_b200.dll"
STORY_DLL_NAME = "vf2story_b200.dll"


def story_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Story / Cheat Upgrades companion DLL, placed beside the game only while Cheat Upgrades is on (an executable
    with Cheat Upgrades built loads it; it has no byte of its own). A build without the loader has no
    StoryCheatUpgrades contract and gets no records."""
    contract = build_manifest_data.get("StoryCheatUpgrades")
    if not isinstance(contract, dict):
        return []
    if contract.get("companion_dll") != STORY_DLL_NAME:
        raise ValueError("Build manifest's StoryCheatUpgrades contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Story / Cheat Upgrades loader; pass --story-dll with the built "
            f"{STORY_DLL_NAME} (runtime\\native\\build_b200story.bat) or its row would never be listed."
        )
    if not dll_path.is_file() or dll_path.name != STORY_DLL_NAME:
        raise ValueError(f"--story-dll must be an existing {STORY_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Story / Cheat Upgrades DLL")
    data = dll_path.read_bytes()
    if b"B200Story_Show" not in data or b"B200Story_Startup" not in data:
        raise ValueError("The Story / Cheat Upgrades DLL must export B200Story_Startup and B200Story_Show.")
    payload_dir = bundle_dir / "payload" / "StoryCheatUpgrades"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / STORY_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "cheat_upgrades"],
        "note": "Story / Cheat Upgrades companion DLL, loaded by an executable with Cheat Upgrades built. Disabling "
                "Cheat Upgrades removes only this exact file.",
    }]


GENDER_DLL_NAME = "vf2gender_b200.dll"
GENDER_INI_NAME = "vf2gender.ini"
GENDER_INI_TEXT = "[Patches]\r\nChangeSexAndGender=1\r\n"
ORIGINAL_LOOKS_DLL_NAME = "vf2origlook_b200.dll"
ORIGINAL_LOOKS_INI_NAME = "vf2origlook.ini"
ORIGINAL_LOOKS_INI_TEXT = "[Patches]\r\nOriginalLooks=1\r\n"


def looks_asset_patches(
    bundle_dir: Path,
    gender_dll: Path | None,
    original_looks_dll: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Change Sex and Gender Presentation (vf2gender_b200.dll) and Original Looks (vf2origlook_b200.dll), each DLL and
    its one-line ini beside the game only while its setting AND Fix Vanilla Game Bugs are on (the owner, 2026-12-13,
    #28: no Cheat Upgrades needed). No executable byte: vf2outfits_b200.dll, which the executable's loader starts while
    the .vf2bugs byte is 1, starts each DLL when the file is there, so Change Appearance (Details Screen Upgrades) has
    them; the Story / Cheat Upgrades DLL, when Cheat Upgrades is on, loads each while its ini says so. A build without
    the Outfit Pictures loader (no OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    records: list[dict[str, Any]] = []
    for setting_id, label, dll_path, dll_name, ini_name, ini_text, startup, flag, bat in (
        ("change_sex_and_gender", "Change Sex and Gender Presentation", gender_dll, GENDER_DLL_NAME, GENDER_INI_NAME,
         GENDER_INI_TEXT, b"B200Gender_Startup", "--gender-dll", "build_b200gender.bat"),
        ("original_looks", "Original Looks", original_looks_dll, ORIGINAL_LOOKS_DLL_NAME, ORIGINAL_LOOKS_INI_NAME,
         ORIGINAL_LOOKS_INI_TEXT, b"B200OrigLook_Startup", "--original-looks-dll", "build_b200origlook.bat"),
    ):
        if dll_path is None:
            raise ValueError(
                f"This build has the Outfit Pictures loader; pass {flag} with the built {dll_name} "
                f"(runtime\\native\\{bat}) or the {label} setting would do nothing."
            )
        if not dll_path.is_file() or dll_path.name != dll_name:
            raise ValueError(f"{flag} must be an existing {dll_name}: {dll_path}")
        require_vf2_pe32_x86(dll_path, label=f"{label} DLL")
        data = dll_path.read_bytes()
        if startup not in data:
            raise ValueError(f"The {label} DLL must be the shipped build (exports {startup.decode()}).")
        payload_dir = bundle_dir / "payload" / label.replace(" ", "")
        payload_dir.mkdir(parents=True, exist_ok=True)
        staged_dll = payload_dir / dll_name
        staged_dll.write_bytes(data)
        staged_ini = payload_dir / ini_name
        staged_ini.write_bytes(ini_text.encode("ascii"))
        for staged, note in (
            (staged_dll, f"{label} companion DLL, started by vf2outfits_b200.dll (and loaded by the Story / Cheat "
                         "Upgrades DLL)."),
            (staged_ini, f"{label} switch read by the Story / Cheat Upgrades DLL."),
        ):
            records.append({
                "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
                "source_path": relative_posix(staged.relative_to(bundle_dir)),
                "source_sha256": sha256_file(staged),
                "source_size": staged.stat().st_size,
                "overwrite_existing": True,
                "allow_missing_target": True,
                "remove_when_disabled": True,
                "requires": ["core_executable", "fix_vanilla_game_bugs", setting_id],
                "note": note + f" Disabling {label} or Fix Vanilla Game Bugs removes only this exact file.",
            })
    return records
# The owner (2026-12-05, as Virtual Families 1 #163): every event is drawn in the game's own fonts, so More Events,
# Custom Events and Pick an Event need Render Unicode with In-Game Fonts for any letter those fonts lack. Every record
# of the three requires it too (require_event_fonts), so the patcher's dependencies (setting_dependencies) make it their
# prerequisite: ticking one ticks it, unticking it unticks them, and Use Unicode Font (which excludes it) cannot be on
# with them.
EVENT_FONTS_SETTING_ID = "render_unicode_in_game_fonts"
EVENT_FONTS_DEPENDENT_SETTING_IDS = ("more_events", "custom_events", "pick_an_event")


def require_event_fonts(records: list[dict[str, Any]]) -> None:
    """Add Render Unicode with In-Game Fonts to every record of the event settings, in a build that has its records
    (a build without them has no such setting to need)."""
    if not any(EVENT_FONTS_SETTING_ID in (r.get("requires") or ()) for r in records if isinstance(r, dict)):
        return
    for record in records:
        requires = record.get("requires") if isinstance(record, dict) else None
        if (isinstance(requires, list) and EVENT_FONTS_SETTING_ID not in requires
                and any(s in requires for s in EVENT_FONTS_DEPENDENT_SETTING_IDS)):
            requires.append(EVENT_FONTS_SETTING_ID)


# Settings whose only effect is a file the patcher itself writes at apply time (no record gates them), each with the
# setting it needs: Content Filters' "Content Filters.ini", Content Notes' notes in "Custom Events.dat" and More
# Events' "More Events.ini" exist only beside the Custom Events DLL. They are available exactly when that setting is, selectable (never informational), and
# the patcher enables one exactly when it is selected and its prerequisite is enabled (export_summary
# "patcher_file_settings").
PATCHER_FILE_SETTINGS = {
    "content_filters": ("custom_events",),
    "content_notes": ("custom_events",),
    "more_events": ("custom_events", EVENT_FONTS_SETTING_ID),
    "every_event_can_happen": ("custom_events", "more_events"),
    "family_event_packs": ("custom_events", "more_events"),
    # Learning Skills Never Fails writes the Skill/Career Practice Success slider's word into the patched executable
    # (src/vf2_difficulty_sliders.py) whether or not that slider's row is ticked: it needs the executable, not the row.
    difficulty_sliders.NEVER_FAILS_SETTING_ID: ("core_executable",),
}
# A patcher-file setting that is only available in a build that has these settings' records too (it needs them to
# be built, not ticked): Learning Skills Never Fails writes the Skill/Career Practice Success slider's record.
PATCHER_FILE_SETTING_BUILT_WITH = {
    difficulty_sliders.NEVER_FAILS_SETTING_ID: (difficulty_sliders.NEVER_FAILS_SLIDER_SETTING,),
}


def custom_events_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Custom Events companion DLL, placed beside the game only while Custom Events is on (its .vf2cuev byte loads
    it). Its two data files, Custom Events.dat and Content Filters.ini, are the player's: the patcher writes them at
    apply time (src/offline_vf2_patcher.py write_custom_events). A build without the loader has no CustomEvents
    contract and gets no records."""
    contract = build_manifest_data.get("CustomEvents")
    if not isinstance(contract, dict):
        return []
    if contract.get("companion_dll") != CUSTOM_EVENTS_DLL_NAME:
        raise ValueError("Build manifest's CustomEvents contract names another companion file.")
    if dll_path is None:
        raise ValueError(
            "This build has the Custom Events loader; pass --custom-events-dll with the built "
            f"{CUSTOM_EVENTS_DLL_NAME} (runtime\\native\\build_b200customevents.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != CUSTOM_EVENTS_DLL_NAME:
        raise ValueError(f"--custom-events-dll must be an existing {CUSTOM_EVENTS_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Custom Events DLL")
    data = dll_path.read_bytes()
    if b"B200CustomEvents_Play" not in data or b"B200CustomEvents_TestLoad" in data:
        raise ValueError(
            "The Custom Events DLL must be the shipped build (exports B200CustomEvents_Play, no test entry points)."
        )
    payload_dir = bundle_dir / "payload" / "CustomEvents"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / CUSTOM_EVENTS_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "custom_events"],
        "note": "Custom Events companion DLL, loaded by the executable's dormant .vf2cuev loader. Disabling Custom "
                "Events removes only this exact file.",
    }]


def unicode_text_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The dormant Unicode text bytes (.vf2utxt, .vf2ufnt) and Copy and Paste in Text Boxes' (.vf2clip), each set
    by its own setting."""
    records: list[dict[str, Any]] = []
    for key, setting_id, label in (
        ("UnicodeText", "render_unicode_in_game_fonts", "Render Unicode with In-Game Fonts"),
        ("UnicodeFont", "use_unicode_font", "Use Unicode Font (overrides in-game fonts)"),
        ("ClipBoard", "copy_paste_text_boxes", "Copy and Paste in Text Boxes"),
        ("TitleBox", "title_screen_player_name_box", "Title Screen Player Name Box"),
        ("GameLog", "keep_game_log", "Keep the Game's Own Log (ldwLog.txt)"),
        ("Translations", "translations", "Translations"),
    ):
        contract = build_manifest_data.get(key)
        if not isinstance(contract, dict):
            continue
        runtime_flag = contract.get("runtime_flag")
        if not isinstance(runtime_flag, dict):
            raise ValueError(f"Build manifest has an invalid {key} contract.")
        records += setting_runtime_flag_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            runtime_flag=runtime_flag,
            section_name=RUNTIME_FLAG_SECTION_BY_SETTING[setting_id],
            setting_id=setting_id,
            feature_label=label,
        )
    return records


UNICODE_TEXT_DLL_NAME = "vf2unicode_b200.dll"
UNICODE_FONT_DLL_NAME = "vf2unicodefont_b200.dll"
UNICODE_TEXT_INI_NAME = "vf2unicode.ini"
UNICODE_FONT_INI_NAME = "vf2unicodefont.ini"
UNICODE_TEXT_INI_TEXT = "[Patches]\r\nMode=1\r\n"
UNICODE_FONT_INI_TEXT = "[Patches]\r\nMode=2\r\n[Font]\r\nFace=Segoe UI\r\n"
UNICODE_GLYPH_FOLDER = "Unicode Text"
UNICODE_FONT_DATA_FOLDER = "Unicode Font Text"     # Use Unicode Font's own data folder (each setting removes its own)
WORD_LISTS_SOURCE = ROOT / "runtime" / "word-lists"
# The ICU 77-1 word lists the Unicode text DLL reads where Windows has no icu.dll (runtime/native/b200unicode/
# b200words.h), with their licence. Chinese and Japanese (cjdict.txt) are not needed: ICU's line breaking does not use it.
GAME_WORD_LISTS = ("thaidict.txt", "laodict.txt", "khmerdict.txt", "burmesedict.txt", "ICU-LICENSE.txt")


def word_list_records(bundle_dir: Path, folder: str, setting_id: str) -> list[dict[str, Any]]:
    """`<folder>\\Word Lists\\` beside the DLL, behind one setting. The lists are staged once and shared by both
    settings' records (the same source files, two targets)."""
    out = []
    staged = bundle_dir / "payload" / "WordLists"
    staged.mkdir(parents=True, exist_ok=True)
    for name in GAME_WORD_LISTS:
        path = staged / name
        if not path.is_file():
            shutil.copy2(WORD_LISTS_SOURCE / name, path)
        out.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{folder}/Word Lists/{name}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", setting_id],
            "note": "ICU 77-1's word list (Unicode licence, ICU-LICENSE.txt), read by the Unicode text DLL only to "
                    "wrap Thai, Lao, Khmer or Burmese lines on a Windows without icu.dll. Disabling the setting "
                    "removes only this exact file.",
        })
    return out


BUNDLED_FONTS_SOURCE = ROOT / "runtime" / "fonts"
# The bundled fonts the Unicode text DLL loads for the game only (the end of its fallback chain, runtime/native/
# b200unicode/b200unicode.cpp kBundledFonts) and their licences; runtime/fonts/README.md lists each source and SHA-256.
GAME_FONT_FILES = ("NotoSansCuneiform-Regular.otf", "NotoSerifTangut-Regular.otf", "unifont-18.0.01.otf",
                   "unifont_upper-18.0.01.otf", "LastResortHE-Regular.ttf", "NotoSansCuneiform-OFL.txt",
                   "NotoSerifTangut-OFL.txt", "Unifont-OFL-1.1.txt", "Unifont-COPYING.txt", "LastResort-OFL.txt",
                   "UNICODE-LICENSE.txt")


def bundled_font_records(bundle_dir: Path, folder: str, setting_id: str) -> list[dict[str, Any]]:
    """`<folder>\\Fonts\\` beside the DLL, behind one setting. The fonts are staged once (payload/Fonts, which the
    patcher's own Game Text preview reads too) and shared by both settings' records."""
    out = []
    staged = bundle_dir / "payload" / "Fonts"
    staged.mkdir(parents=True, exist_ok=True)
    for name in GAME_FONT_FILES:
        path = staged / name
        if not path.is_file():
            shutil.copy2(BUNDLED_FONTS_SOURCE / name, path)
        out.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{folder}/Fonts/{name}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", setting_id],
            "note": "A bundled open font (or its licence) the Unicode text DLL loads for this game only, as the "
                    "last fallback for characters no Windows font has. Disabling the setting removes only this "
                    "exact file.",
        })
    return out


def unicode_text_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
    images_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """The Unicode text companion DLL, under one name per setting, with each setting's ini; and, for Render Unicode
    with In-Game Fonts, the patcher-made letters ("Unicode Text\\<font>.png" + ".txt" for the four game fonts),
    made here from the original game's own font pictures (src/vf2_glyph_maker.py: Windows/GDI needed).

    The two settings are exclusive and each removes only its own files, so the same DLL ships twice: the
    executable's .vf2utxt loader loads vf2unicode_b200.dll, its .vf2ufnt loader vf2unicodefont_b200.dll. A build
    without the loaders (B205 and earlier) has no UnicodeText contract and gets no records.
    """
    text_contract = build_manifest_data.get("UnicodeText")
    font_contract = build_manifest_data.get("UnicodeFont")
    if not isinstance(text_contract, dict) and not isinstance(font_contract, dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Unicode text loaders; pass --unicode-text-dll with the built "
            f"{UNICODE_TEXT_DLL_NAME} (runtime\\native\\build_b200unicode.bat) or the settings would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != UNICODE_TEXT_DLL_NAME:
        raise ValueError(f"--unicode-text-dll must be an existing {UNICODE_TEXT_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Unicode text DLL")
    data = dll_path.read_bytes()
    if b"B200Unicode_Startup" not in data or b"B200Unicode_TestPlan" in data:
        raise ValueError("The Unicode text DLL must be the shipped build (exports B200Unicode_Startup, no test entry points).")
    records: list[dict[str, Any]] = []

    def stage(sub: str, name: str, payload: bytes, target: str, setting_id: str, note: str) -> None:
        folder = bundle_dir / "payload" / sub
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{target}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", setting_id],
            "note": note,
        })

    if isinstance(text_contract, dict):
        if (text_contract.get("companion_dll") != UNICODE_TEXT_DLL_NAME
                or text_contract.get("companion_ini") != UNICODE_TEXT_INI_NAME):
            raise ValueError("Build manifest's UnicodeText contract names another companion file.")
        setting = "render_unicode_in_game_fonts"
        stage("UnicodeText", UNICODE_TEXT_DLL_NAME, data, UNICODE_TEXT_DLL_NAME, setting,
              "Render Unicode with In-Game Fonts companion DLL, loaded by the executable's dormant .vf2utxt loader. "
              "Disabling the setting removes only this exact file.")
        stage("UnicodeText", UNICODE_TEXT_INI_NAME, UNICODE_TEXT_INI_TEXT.encode("ascii"), UNICODE_TEXT_INI_NAME,
              setting, "Render Unicode with In-Game Fonts switch (Mode=1) read by the companion DLL. Disabling the "
              "setting removes only this exact file.")
        images = Path(images_dir) if images_dir else ROOT / "work" / "vanilla_runtime_payload" / "Images"
        if not (images / "Segoe24.png").is_file():
            raise ValueError(f"The patcher-made letters are made from the original game's font pictures: {images} "
                             "has no Segoe24.png.")
        sys.path.insert(0, str(ROOT / "src"))
        try:
            import vf2_glyph_maker
        finally:
            sys.path.pop(0)
        made = bundle_dir / "payload" / "UnicodeText" / UNICODE_GLYPH_FOLDER
        for path in vf2_glyph_maker.write_sheets(images, made):
            records.append({
                "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{UNICODE_GLYPH_FOLDER}/{path.name}",
                "source_path": relative_posix(path.relative_to(bundle_dir)),
                "source_sha256": sha256_file(path),
                "source_size": path.stat().st_size,
                "overwrite_existing": True,
                "allow_missing_target": True,
                "remove_when_disabled": True,
                "requires": ["core_executable", setting],
                "note": "Patcher-made letters for the game font (new picture, the game's own font pictures are "
                        "never changed). Disabling Render Unicode with In-Game Fonts removes only this exact file.",
            })
        records.extend(word_list_records(bundle_dir, UNICODE_GLYPH_FOLDER, setting))
        records.extend(bundled_font_records(bundle_dir, UNICODE_GLYPH_FOLDER, setting))
    if isinstance(font_contract, dict):
        records.extend(word_list_records(bundle_dir, UNICODE_FONT_DATA_FOLDER, "use_unicode_font"))
        records.extend(bundled_font_records(bundle_dir, UNICODE_FONT_DATA_FOLDER, "use_unicode_font"))
        if (font_contract.get("companion_dll") != UNICODE_FONT_DLL_NAME
                or font_contract.get("companion_ini") != UNICODE_FONT_INI_NAME):
            raise ValueError("Build manifest's UnicodeFont contract names another companion file.")
        setting = "use_unicode_font"
        stage("UnicodeFont", UNICODE_FONT_DLL_NAME, data, UNICODE_FONT_DLL_NAME, setting,
              "Use Unicode Font companion DLL (the same DLL), loaded by the executable's dormant .vf2ufnt loader. "
              "Disabling the setting removes only this exact file.")
        stage("UnicodeFont", UNICODE_FONT_INI_NAME, UNICODE_FONT_INI_TEXT.encode("ascii"), UNICODE_FONT_INI_NAME,
              setting, "Use Unicode Font switch (Mode=2, Face=Segoe UI) read by the companion DLL. Disabling the "
              "setting removes only this exact file.")
    return records


CLIP_DLL_NAME = "vf2clip_b200.dll"
CLIP_INI_NAME = "vf2clip.ini"
CLIP_INI_TEXT = "[Patches]\r\nMode=3\r\n"


def clip_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Copy and Paste in Text Boxes: vf2clip_b200.dll (runtime\\native\\build_b200unicode.bat clip) and its ini
    (Mode=3), loaded by the executable's dormant .vf2clip loader. A build without the loader has no ClipBoard
    contract and gets no records."""
    contract = build_manifest_data.get("ClipBoard")
    if not isinstance(contract, dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Copy and Paste in Text Boxes loader; pass --clip-dll with the built "
            f"{CLIP_DLL_NAME} (runtime\\native\\build_b200unicode.bat clip) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != CLIP_DLL_NAME:
        raise ValueError(f"--clip-dll must be an existing {CLIP_DLL_NAME}: {dll_path}")
    if contract.get("companion_dll") != CLIP_DLL_NAME or contract.get("companion_ini") != CLIP_INI_NAME:
        raise ValueError("Build manifest's ClipBoard contract names another companion file.")
    require_vf2_pe32_x86(dll_path, label="Copy and Paste DLL")
    data = dll_path.read_bytes()
    if b"B200Unicode_Startup" not in data or b"B200Clip_Status" not in data or b"B200Unicode_TestPlan" in data:
        raise ValueError("The Copy and Paste DLL must be the shipped clip build (exports B200Clip_Status, no test "
                         "entry points).")
    records: list[dict[str, Any]] = []
    for name, payload, note in (
        (CLIP_DLL_NAME, data, "Copy and Paste in Text Boxes companion DLL, loaded by the executable's dormant .vf2clip "
                              "loader. Disabling the setting removes only this exact file."),
        (CLIP_INI_NAME, CLIP_INI_TEXT.encode("ascii"), "Copy and Paste in Text Boxes switch (Mode=3) read by the "
                                                        "companion DLL. Disabling the setting removes only this exact file."),
    ):
        path = bundle_dir / "payload" / "ClipBoard" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{name}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "copy_paste_text_boxes"],
            "note": note,
        })
    return records


TITLE_BOX_DLL_NAME = "vf2titlebox_b200.dll"
TITLE_BOX_INI_NAME = "vf2titlebox.ini"
TITLE_BOX_INI_TEXT = "[Patches]\r\nNameBox=1\r\nOpacity=30\r\n"


GAME_LOG_DLL_NAME = "vf2gamelog_b200.dll"
GAME_LOG_INI_NAME = "vf2gamelog.ini"
GAME_LOG_INI_TEXT = "[Patches]\r\nKeepGameLog=1\r\n"


def game_log_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Keep the Game's Own Log (ldwLog.txt): vf2gamelog_b200.dll (runtime\\native\\build_b200gamelog.bat) and its ini
    (KeepGameLog=1), loaded by the executable's dormant .vf2glog loader. A build without the loader has no GameLog
    contract and gets no records."""
    contract = build_manifest_data.get("GameLog")
    if not isinstance(contract, dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Keep the Game's Own Log loader; pass --game-log-dll with the built "
            f"{GAME_LOG_DLL_NAME} (runtime\\native\\build_b200gamelog.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != GAME_LOG_DLL_NAME:
        raise ValueError(f"--game-log-dll must be an existing {GAME_LOG_DLL_NAME}: {dll_path}")
    if contract.get("companion_dll") != GAME_LOG_DLL_NAME or contract.get("companion_ini") != GAME_LOG_INI_NAME:
        raise ValueError("Build manifest's GameLog contract names another companion file.")
    require_vf2_pe32_x86(dll_path, label="Keep the Game's Own Log DLL")
    data = dll_path.read_bytes()
    if b"B200GameLog_Startup" not in data:
        raise ValueError("The Keep the Game's Own Log DLL must be the shipped build (exports B200GameLog_Startup).")
    records: list[dict[str, Any]] = []
    for name, payload, note in (
        (GAME_LOG_DLL_NAME, data, "Keep the Game's Own Log companion DLL, loaded by the executable's dormant "
                                  ".vf2glog loader. Disabling the setting removes only this exact file."),
        (GAME_LOG_INI_NAME, GAME_LOG_INI_TEXT.encode("ascii"), "Keep the Game's Own Log switch (KeepGameLog=1) "
                                                               "read by the companion DLL. Disabling the setting "
                                                               "removes only this exact file."),
    ):
        path = bundle_dir / "payload" / "GameLog" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{name}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "keep_game_log"],
            "note": note,
        })
    return records


SAVE_FOLDER_DLL_NAME = "VF2 Save Folder.dll"


def save_folder_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Custom Save Folder: "VF2 Save Folder.dll", the Virtual Villagers patcher's companion (runtime/native/
    vvfp_save_folder byte for byte, built by runtime\\native\\build_save_folder.bat). It ships with every patch, as
    the Virtual Families 1 patcher's (no setting needs it); the executable's loader starts it first, and only when the
    copy's choice file ("VF2 Save Folder.txt", written by the Save Folder window) is beside it, so a choice never needs
    a new patch. A build without the loader has no SaveFolder contract and gets no record."""
    contract = build_manifest_data.get("SaveFolder")
    if not isinstance(contract, dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Custom Save Folder loader; pass --save-folder-companion with the built "
            f"{SAVE_FOLDER_DLL_NAME} (runtime\\native\\build_save_folder.bat) or a picked save folder would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != SAVE_FOLDER_DLL_NAME:
        raise ValueError(f"--save-folder-companion must be an existing {SAVE_FOLDER_DLL_NAME}: {dll_path}")
    if contract.get("companion_dll") != SAVE_FOLDER_DLL_NAME:
        raise ValueError("Build manifest's SaveFolder contract names another companion file.")
    require_vf2_pe32_x86(dll_path, label="Custom Save Folder companion")
    data = dll_path.read_bytes()
    if b"VvfpStartup" not in data:
        raise ValueError("The Custom Save Folder companion must be the Virtual Villagers patcher's build (it exports "
                         "VvfpStartup).")
    path = bundle_dir / "payload" / "SaveFolder" / SAVE_FOLDER_DLL_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{SAVE_FOLDER_DLL_NAME}",
        "source_path": relative_posix(path.relative_to(bundle_dir)),
        "source_sha256": sha256_file(path),
        "source_size": path.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        # No setting needs it: an empty list, which the patcher reads as "every patch" the same as no key, and which
        # the release gate (verify_offline_bundle_zip._requires) requires every record to carry. With no key at all
        # the B213 gate refused the bundle ("manifest patch record 7612.requires must be a duplicate-free list").
        "requires": [],
        "note": ("Custom Save Folder companion (the Virtual Villagers patcher's, byte for byte), shipped with every "
                 "patch. The executable starts it only when the copy's VF2 Save Folder.txt is beside it; with none, "
                 "nothing is loaded."),
    }]


def title_box_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Title Screen Player Name Box: vf2titlebox_b200.dll (runtime\\native\\build_b200titlebox.bat) and its ini
    (NameBox=1, Opacity=30), loaded by the executable's dormant .vf2tbox loader. A build without the loader has no TitleBox
    contract and gets no records."""
    contract = build_manifest_data.get("TitleBox")
    if not isinstance(contract, dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Title Screen Player Name Box loader; pass --title-box-dll with the built "
            f"{TITLE_BOX_DLL_NAME} (runtime\\native\\build_b200titlebox.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != TITLE_BOX_DLL_NAME:
        raise ValueError(f"--title-box-dll must be an existing {TITLE_BOX_DLL_NAME}: {dll_path}")
    if contract.get("companion_dll") != TITLE_BOX_DLL_NAME or contract.get("companion_ini") != TITLE_BOX_INI_NAME:
        raise ValueError("Build manifest's TitleBox contract names another companion file.")
    require_vf2_pe32_x86(dll_path, label="Title Screen Player Name Box DLL")
    data = dll_path.read_bytes()
    if b"B200TitleBox_Startup" not in data or b"B200TitleBox_TestPlan" in data:
        raise ValueError("The Title Screen Player Name Box DLL must be the shipped build (exports "
                         "B200TitleBox_Startup, no test entry points).")
    records: list[dict[str, Any]] = []
    for name, payload, note in (
        (TITLE_BOX_DLL_NAME, data, "Title Screen Player Name Box companion DLL, loaded by the executable's dormant "
                                   ".vf2tbox loader. Disabling the setting removes only this exact file."),
        (TITLE_BOX_INI_NAME, TITLE_BOX_INI_TEXT.encode("ascii"), "Title Screen Player Name Box switch (NameBox=1, Opacity=30) "
                                                                 "read by the companion DLL. Disabling the setting "
                                                                 "removes only this exact file."),
    ):
        path = bundle_dir / "payload" / "TitleBox" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{name}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "title_screen_player_name_box"],
            "note": note,
        })
    return records


TRANSLATIONS_DLL_NAME = "vf2tr_b200.dll"
TRANSLATIONS_INI_NAME = "vf2tr.ini"
TRANSLATIONS_INI_TEXT = "[Patches]\r\nTranslations=1\r\n"


def translations_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Translations: vf2tr_b200.dll (runtime\\native\\build_b200tr.bat) and its ini (Translations=1), loaded by the
    executable's dormant .vf2trns loader. A build without the loader has no Translations contract and gets no
    records. The player's choice (Translation.ini and the translation's copy) is written by the Translations window,
    never shipped."""
    contract = build_manifest_data.get("Translations")
    if not isinstance(contract, dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Translations loader; pass --translations-dll with the built "
            f"{TRANSLATIONS_DLL_NAME} (runtime\\native\\build_b200tr.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != TRANSLATIONS_DLL_NAME:
        raise ValueError(f"--translations-dll must be an existing {TRANSLATIONS_DLL_NAME}: {dll_path}")
    if contract.get("companion_dll") != TRANSLATIONS_DLL_NAME or contract.get("companion_ini") != TRANSLATIONS_INI_NAME:
        raise ValueError("Build manifest's Translations contract names another companion file.")
    require_vf2_pe32_x86(dll_path, label="Translations DLL")
    data = dll_path.read_bytes()
    if b"B200Tr_Startup" not in data or b"B200Tr_TestInstall" in data:
        raise ValueError("The Translations DLL must be the shipped build (exports B200Tr_Startup, no test entry "
                         "points).")
    records: list[dict[str, Any]] = []
    for name, payload, note in (
        (TRANSLATIONS_DLL_NAME, data, "Translations companion DLL, loaded by the executable's dormant .vf2trns "
                                      "loader. Disabling the setting removes only this exact file."),
        (TRANSLATIONS_INI_NAME, TRANSLATIONS_INI_TEXT.encode("ascii"), "Translations switch (Translations=1) read by "
                                                                       "the companion DLL. Disabling the setting "
                                                                       "removes only this exact file."),
    ):
        path = bundle_dir / "payload" / "Translations" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{name}",
            "source_path": relative_posix(path.relative_to(bundle_dir)),
            "source_sha256": sha256_file(path),
            "source_size": path.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "translations"],
            "note": note,
        })
    return records


def expanded_flea_market_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("ExpandedFleaMarket")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid ExpandedFleaMarket contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["expanded_flea_market"],
        setting_id="expanded_flea_market",
        feature_label="All 36 Flea Market goods",
    )


def free_guaranteed_cheats_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("FreeGuaranteedCheats")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid FreeGuaranteedCheats contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["free_guaranteed_cheats"],
        setting_id="free_guaranteed_cheats",
        feature_label="Free and Guaranteed Cheats",
    )


def all_outfits_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("AllOutfitsForSale")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid AllOutfitsForSale contract.")
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["all_outfits_hairstyles"],
        setting_id="all_outfits_hairstyles",
        feature_label="All outfits and hairstyles always for sale",
    )


OUTFIT_PICTURES_DLL_NAME = "vf2outfits_b200.dll"
OUTFIT_PICTURES_INI_NAME = "vf2outfits.ini"
OUTFIT_PICTURES_INI_TEXT = "[Patches]\r\nOutfitPictures=1\r\n"


def outfit_pictures_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The Outfit Pictures companion DLL and its one-line ini, placed beside the game only while Fix Vanilla
    Game Bugs is on (it is one of that setting's fixes).

    The executable's loader loads the DLL while the Fix Vanilla Game Bugs byte (.vf2bugs) is 1, after the
    other companion DLLs; that byte has its own post-asset toggle (fix_vanilla_game_bugs_post_asset_patches),
    so these two files are the only records. With the setting off the files are removed and the byte is 0:
    the game never looks for the DLL. A build without the loader (the B204 executables first published, and
    earlier) has no OutfitPictures contract and gets no records.
    """
    contract = build_manifest_data.get("OutfitPictures")
    if not isinstance(contract, dict):
        return []
    if (contract.get("companion_dll") != OUTFIT_PICTURES_DLL_NAME
            or contract.get("companion_ini") != OUTFIT_PICTURES_INI_NAME):
        raise ValueError("Build manifest's OutfitPictures contract names another companion file.")
    flag = contract.get("runtime_flag")
    if not isinstance(flag, dict) or flag.get("source_section") != RUNTIME_FLAG_SECTION_BY_SETTING["fix_vanilla_game_bugs"]:
        raise ValueError("Build manifest's OutfitPictures contract does not ride the Fix Vanilla Game Bugs byte.")
    if contract.get("offline_patcher_setting") != "fix_vanilla_game_bugs":
        raise ValueError("Build manifest's OutfitPictures contract names another setting.")
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --outfit-pictures-dll with the built "
            f"{OUTFIT_PICTURES_DLL_NAME} (runtime\\native\\build_b200outfits.bat) or the fix would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != OUTFIT_PICTURES_DLL_NAME:
        raise ValueError(f"--outfit-pictures-dll must be an existing {OUTFIT_PICTURES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label="Outfit Pictures DLL")
    data = dll_path.read_bytes()
    if b"B200Outfits_Startup" not in data or b"B200Outfits_TestPlan" in data:
        raise ValueError(
            "The Outfit Pictures DLL must be the shipped build (exports B200Outfits_Startup, no test entry points)."
        )
    payload_dir = bundle_dir / "payload" / "OutfitPictures"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / OUTFIT_PICTURES_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / OUTFIT_PICTURES_INI_NAME
    staged_ini.write_bytes(OUTFIT_PICTURES_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Outfit Pictures companion DLL (Fix Vanilla Game Bugs), loaded by the executable's loader "
                     "while the .vf2bugs byte is 1."),
        (staged_ini, "Outfit Pictures switch (OutfitPictures=1) read by the companion DLL."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "fix_vanilla_game_bugs"],
            "note": note + " Disabling Fix Vanilla Game Bugs removes only this exact file.",
        })
    return records


WINDOW_RESTORE_DLL_NAME = "vf2winrestore_b200.dll"
FULLSCREEN_MOUSE_DLL_NAME = "vf2fsmouse_b200.dll"


def sdl_fixes_asset_patches(
    bundle_dir: Path,
    window_restore_dll: Path | None,
    fullscreen_mouse_dll: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fix Vanilla Game Bugs' two SDL fixes, each a DLL of its own, beside the game only while the setting is on:
    vf2winrestore_b200.dll (no frozen picture after a maximized or full screen window comes back) and
    vf2fsmouse_b200.dll (the mouse in full screen and in a window bigger than the picture). No executable byte of
    their own: vf2outfits_b200.dll, which the executable's loader starts while the .vf2bugs byte is 1, loads and
    starts them. So a build without the Outfit Pictures loader (no OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    records: list[dict[str, Any]] = []
    for path, name, flag, bat, export, test_export, note in (
        (window_restore_dll, WINDOW_RESTORE_DLL_NAME, "--window-restore-dll", "build_b200winrestore.bat",
         b"B200WindowRestore_Startup", b"B200WindowRestore_Resyncs",
         "Fix Vanilla Game Bugs: a maximized or full screen window no longer comes back with a frozen picture; "
         "started by vf2outfits_b200.dll."),
        (fullscreen_mouse_dll, FULLSCREEN_MOUSE_DLL_NAME, "--fullscreen-mouse-dll", "build_b200fsmouse.bat",
         b"B200FullscreenMouse_Startup", b"B200FullscreenMouse_TestConvert",
         "Fix Vanilla Game Bugs: the mouse acts where the pointer is in full screen and in a window bigger than "
         "the game's picture; started by vf2outfits_b200.dll."),
    ):
        if path is None:
            raise ValueError(
                f"This build has the Outfit Pictures loader; pass {flag} with the built {name} "
                f"(runtime\\native\\{bat}) or the fix would do nothing."
            )
        if not path.is_file() or path.name != name:
            raise ValueError(f"{flag} must be an existing {name}: {path}")
        require_vf2_pe32_x86(path, label=name)
        data = path.read_bytes()
        if export not in data or test_export in data:
            raise ValueError(f"{name} must be the shipped build (exports {export.decode()}, no test entry points).")
        payload_dir = bundle_dir / "payload" / "SdlFixes"
        payload_dir.mkdir(parents=True, exist_ok=True)
        staged = payload_dir / name
        staged.write_bytes(data)
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "fix_vanilla_game_bugs"],
            "note": note + " Disabling Fix Vanilla Game Bugs removes only this exact file.",
        })
    return records


SHARP_PICTURE_DLL_NAME = "vf2sharp_b200.dll"


def sharp_picture_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Sharp Full Screen Picture (AI 4K Filter): vf2sharp_b200.dll beside the game only while its own setting and Fix
    Vanilla Game Bugs are on. No executable byte of its own: vf2outfits_b200.dll, which the executable's loader starts
    while the .vf2bugs byte is 1, starts it when the file is there. Its style, Strength and bars-or-stretch choice ("Sharp Picture.ini")
    is written by the patcher from the Upscaling tab and the row's Settings... window, not shipped. A build without the Outfit Pictures loader
    (no OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --sharp-picture-dll with the built "
            f"{SHARP_PICTURE_DLL_NAME} (runtime\\native\\build_b200sharp.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != SHARP_PICTURE_DLL_NAME:
        raise ValueError(f"--sharp-picture-dll must be an existing {SHARP_PICTURE_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=SHARP_PICTURE_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200SharpPicture_Startup" not in data or b"B200SharpPicture_TestPicture" in data:
        raise ValueError(f"{SHARP_PICTURE_DLL_NAME} must be the shipped build (exports B200SharpPicture_Startup, no "
                         "test entry points).")
    payload_dir = bundle_dir / "payload" / "SharpPicture"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / SHARP_PICTURE_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", "sharp_picture"],
        "note": "Sharp Full Screen Picture (AI 4K Filter): the game's picture drawn sharp at the window's own size; "
                "started by vf2outfits_b200.dll. Disabling Sharp Full Screen Picture or Fix Vanilla Game Bugs "
                "removes only this exact file.",
    }]


RED_BALL_DLL_NAME = "vf2ball_b200.dll"
RED_BALL_INI_NAME = "vf2ball.ini"
RED_BALL_INI_TEXT = "[Patches]\r\nRedBall=1\r\n"


def red_ball_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Add the Red Ball: vf2ball_b200.dll and its one-line switch beside the game only while its own setting and Fix
    Vanilla Game Bugs are on. No executable byte of its own: vf2outfits_b200.dll, which the executable's loader starts
    while the .vf2bugs byte is 1, starts it when the file is there (runtime/b200_ball_sites.py). A build without the
    Outfit Pictures loader (no OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --red-ball-dll with the built "
            f"{RED_BALL_DLL_NAME} (runtime\\native\\build_b200ball.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != RED_BALL_DLL_NAME:
        raise ValueError(f"--red-ball-dll must be an existing {RED_BALL_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=RED_BALL_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200Ball_Startup" not in data or b"B200Ball_TestSetGame" in data:
        raise ValueError(f"{RED_BALL_DLL_NAME} must be the shipped build (exports B200Ball_Startup, no test entry "
                         "points).")
    payload_dir = bundle_dir / "payload" / "RedBall"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / RED_BALL_DLL_NAME
    staged_dll.write_bytes(data)
    staged_ini = payload_dir / RED_BALL_INI_NAME
    staged_ini.write_bytes(RED_BALL_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Add the Red Ball: lists the game's own Ball as the Flea Market's first row; started by "
                     "vf2outfits_b200.dll."),
        (staged_ini, "Add the Red Ball switch (RedBall=1) read by vf2ball_b200.dll."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "fix_vanilla_game_bugs", "red_ball"],
            "note": note + " Disabling Add the Red Ball or Fix Vanilla Game Bugs removes only this exact file.",
        })
    return records


DETAILS_UPGRADES_DLL_NAME = "vf2upgrades_b200.dll"
DETAILS_UPGRADES_INI_NAME = "vf2upgrades.ini"
DETAILS_UPGRADES_INI_TEXT = "[Patches]\r\nDetailsUpgrades=1\r\n"
# Head Look (Change Appearance's Auto / Young / Old head): built beside vf2upgrades_b200.dll by the same
# build_b200upgrades.bat, started by it, shipped with it (runtime/b200_headlook_sites.py).
HEAD_LOOK_DLL_NAME = "vf2headlook_b200.dll"


def details_upgrades_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Details Screen Upgrades: vf2upgrades_b200.dll and its one-line switch beside the game only while its own setting
    and Fix Vanilla Game Bugs are on. No executable byte of its own: vf2outfits_b200.dll, which the executable's loader
    starts while the .vf2bugs byte is 1, starts it when the file is there (runtime/b200_upgrades_sites.py). A build
    without the Outfit Pictures loader (no OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --details-upgrades-dll with the built "
            f"{DETAILS_UPGRADES_DLL_NAME} (runtime\\native\\build_b200upgrades.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != DETAILS_UPGRADES_DLL_NAME:
        raise ValueError(f"--details-upgrades-dll must be an existing {DETAILS_UPGRADES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=DETAILS_UPGRADES_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200Upgrades_Startup" not in data or b"B200Upgrades_TestSetup" in data:
        raise ValueError(f"{DETAILS_UPGRADES_DLL_NAME} must be the shipped build (exports B200Upgrades_Startup, no "
                         "test entry points).")
    head_look = dll_path.parent / HEAD_LOOK_DLL_NAME
    if not head_look.is_file():
        raise ValueError(f"{HEAD_LOOK_DLL_NAME} must be beside {dll_path} (runtime\\native\\build_b200upgrades.bat "
                         "builds both).")
    require_vf2_pe32_x86(head_look, label=HEAD_LOOK_DLL_NAME)
    head_data = head_look.read_bytes()
    if b"B200HeadLook_Startup" not in head_data:
        raise ValueError(f"{HEAD_LOOK_DLL_NAME} does not export B200HeadLook_Startup.")
    payload_dir = bundle_dir / "payload" / "DetailsUpgrades"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged_dll = payload_dir / DETAILS_UPGRADES_DLL_NAME
    staged_dll.write_bytes(data)
    staged_head = payload_dir / HEAD_LOOK_DLL_NAME
    staged_head.write_bytes(head_data)
    staged_ini = payload_dir / DETAILS_UPGRADES_INI_NAME
    staged_ini.write_bytes(DETAILS_UPGRADES_INI_TEXT.encode("ascii"))
    records: list[dict[str, Any]] = []
    for staged, note in (
        (staged_dll, "Details Screen Upgrades: the Upgrade Me! button opens the Upgrades window; started by "
                     "vf2outfits_b200.dll."),
        (staged_head, "Head Look: Change Appearance's Auto / Young / Old head, kept per person beside the save; "
                      "started by vf2upgrades_b200.dll."),
        (staged_ini, "Details Screen Upgrades switch (DetailsUpgrades=1) read by vf2upgrades_b200.dll."),
    ):
        records.append({
            "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
            "source_path": relative_posix(staged.relative_to(bundle_dir)),
            "source_sha256": sha256_file(staged),
            "source_size": staged.stat().st_size,
            "overwrite_existing": True,
            "allow_missing_target": True,
            "remove_when_disabled": True,
            "requires": ["core_executable", "fix_vanilla_game_bugs", "details_upgrades"],
            "note": note + " Disabling Details Screen Upgrades or Fix Vanilla Game Bugs removes only this exact file.",
        })
    return records


DETAILS_NAMES_DLL_NAME = "vf2details_b200.dll"


def details_names_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Full Names on the Details Screen: vf2details_b200.dll beside the game only while its own setting and Fix
    Vanilla Game Bugs are on. No executable byte of its own: vf2outfits_b200.dll, which the executable's loader starts while the
    .vf2bugs byte is 1, loads and starts it. A build without the Outfit Pictures loader (no OutfitPictures contract)
    gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --details-names-dll with the built "
            f"{DETAILS_NAMES_DLL_NAME} (runtime\\native\\build_b200details.bat) or the fix would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != DETAILS_NAMES_DLL_NAME:
        raise ValueError(f"--details-names-dll must be an existing {DETAILS_NAMES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=DETAILS_NAMES_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200Details_Startup" not in data or b"B200Details_TestPlan" in data:
        raise ValueError(f"{DETAILS_NAMES_DLL_NAME} must be the shipped build (exports B200Details_Startup, no test "
                         "entry points).")
    payload_dir = bundle_dir / "payload" / "DetailsNames"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / DETAILS_NAMES_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", "full_names_on_details_screen"],
        "note": "Full Names on the Details Screen: the Details screen's name box no longer cuts a name just by "
                "showing it; started by vf2outfits_b200.dll. Disabling Full Names on the Details Screen or Fix "
                "Vanilla Game Bugs removes only this exact file.",
    }]


CUSTOM_NAMES_DLL_NAME = "vf2custom_b200.dll"


def custom_names_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Custom Stuff: Your Own Names: vf2custom_b200.dll beside the game only while its own setting and Fix Vanilla
    Game Bugs are on. No executable byte of its own: vf2outfits_b200.dll loads and starts it. The player's lists are
    copied beside it by the window (src/vf2_custom_stuff.py). A build without the Outfit Pictures loader (no
    OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --custom-names-dll with the built "
            f"{CUSTOM_NAMES_DLL_NAME} (runtime\\native\\build_b200custom.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != CUSTOM_NAMES_DLL_NAME:
        raise ValueError(f"--custom-names-dll must be an existing {CUSTOM_NAMES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=CUSTOM_NAMES_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200Custom_Startup" not in data or b"CustomNames_LastName" not in data:
        raise ValueError(f"{CUSTOM_NAMES_DLL_NAME} must be the shipped build (exports B200Custom_Startup and "
                         "CustomNames_LastName).")
    payload_dir = bundle_dir / "payload" / "CustomNames"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / CUSTOM_NAMES_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", "custom_names"],
        "note": "Custom Stuff: the player's own names join the game's lists; started by vf2outfits_b200.dll. "
                "Disabling Custom Stuff: Your Own Names or Fix Vanilla Game Bugs removes only this exact file.",
    }]


CUSTOM_LIKES_DLL_NAME = "vf2likes_b200.dll"


def custom_likes_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Custom Stuff: Your Own Likes and Dislikes: vf2likes_b200.dll beside the game only while its own setting and Fix Vanilla
    Game Bugs are on. No executable byte of its own: vf2outfits_b200.dll loads and starts it. The player's list is
    copied beside it by the window (src/vf2_custom_stuff.py). A build without the Outfit Pictures loader (no
    OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --custom-likes-dll with the built "
            f"{CUSTOM_LIKES_DLL_NAME} (runtime\\native\\build_b200likes.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != CUSTOM_LIKES_DLL_NAME:
        raise ValueError(f"--custom-likes-dll must be an existing {CUSTOM_LIKES_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=CUSTOM_LIKES_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200Likes_Startup" not in data or b"CustomLikes_Text" not in data:
        raise ValueError(f"{CUSTOM_LIKES_DLL_NAME} must be the shipped build (exports B200Likes_Startup and "
                         "CustomLikes_Text).")
    payload_dir = bundle_dir / "payload" / "CustomLikes"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / CUSTOM_LIKES_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", "custom_likes"],
        "note": "Custom Stuff: the player's own likes and dislikes join the game's; started by vf2outfits_b200.dll. "
                "Disabling Custom Stuff: Your Own Likes and Dislikes or Fix Vanilla Game Bugs removes only this exact file.",
    }]


FRATERNAL_TWINS_DLL_NAME = "vf2twins_b200.dll"


def fraternal_twins_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fraternal Twins/Triplets: vf2twins_b200.dll beside the game only while its own setting and Fix Vanilla Game Bugs
    are on. No executable byte of its own: vf2outfits_b200.dll loads and starts it. A build without the Outfit Pictures
    loader (no OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --fraternal-twins-dll with the built "
            f"{FRATERNAL_TWINS_DLL_NAME} (runtime\\native\\build_b200twins.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != FRATERNAL_TWINS_DLL_NAME:
        raise ValueError(f"--fraternal-twins-dll must be an existing {FRATERNAL_TWINS_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=FRATERNAL_TWINS_DLL_NAME)
    if b"B200Twins_Startup" not in dll_path.read_bytes():
        raise ValueError(f"{FRATERNAL_TWINS_DLL_NAME} must be the shipped build (exports B200Twins_Startup).")
    payload_dir = bundle_dir / "payload" / "FraternalTwins"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / FRATERNAL_TWINS_DLL_NAME
    staged.write_bytes(dll_path.read_bytes())
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", "fraternal_twins"],
        "note": "Fraternal Twins/Triplets: twins and triplets can be fraternal; started by vf2outfits_b200.dll. "
                "Disabling Fraternal Twins/Triplets or Fix Vanilla Game Bugs removes only this exact file.",
    }]


MAIL_HINT_DLL_NAME = "vf2mailhint_b200.dll"


def mail_hint_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Fix Vanilla Game Bugs' e-mail hint: vf2mailhint_b200.dll beside the game only while the setting is on, so that
    "Drag {him/her} to the computer to read message!" names the person. No executable byte of its own:
    vf2outfits_b200.dll, which the executable's loader starts while the .vf2bugs byte is 1, loads and starts it
    (runtime/b200_mailhint_sites.py). A build without the Outfit Pictures loader (no OutfitPictures contract) gets no
    records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --mail-hint-dll with the built "
            f"{MAIL_HINT_DLL_NAME} (runtime\\native\\build_b200mailhint.bat) or the fix would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != MAIL_HINT_DLL_NAME:
        raise ValueError(f"--mail-hint-dll must be an existing {MAIL_HINT_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=MAIL_HINT_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200MailHint_Startup" not in data or b"B200MailHint_TestPlan" in data:
        raise ValueError(f"{MAIL_HINT_DLL_NAME} must be the shipped build (exports B200MailHint_Startup, no test "
                         "entry points).")
    payload_dir = bundle_dir / "payload" / "MailHint"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / MAIL_HINT_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs"],
        "note": "Fix Vanilla Game Bugs: the e-mail hint says \"Drag him (or her) to the computer to read message!\" "
                "instead of \"{him/her}\"; started by vf2outfits_b200.dll. Disabling Fix Vanilla Game Bugs removes "
                "only this exact file.",
    }]


SCROLLABLE_SLOTS_DLL_NAME = "vf2slots_b200.dll"


def scrollable_slots_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Scrollable Item Slots (like the Decorate tab): vf2slots_b200.dll beside the game only while its own setting and
    Fix Vanilla Game Bugs are on. The owner, 2026-12-04: "should have the same amount of slots as the decorate tab.
    Items are remembered in a dll" and "use dlls and outside files unless necessary!!!": no executable byte of its own;
    vf2outfits_b200.dll, which the executable's loader starts while the .vf2bugs byte is 1, starts it when the file is
    there, and the items out of sight live in a file beside the save. A build without the Outfit Pictures loader (no
    OutfitPictures contract) gets no records."""
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            "This build has the Outfit Pictures loader; pass --scrollable-slots-dll with the built "
            f"{SCROLLABLE_SLOTS_DLL_NAME} (runtime\\native\\build_b200slots.bat) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != SCROLLABLE_SLOTS_DLL_NAME:
        raise ValueError(f"--scrollable-slots-dll must be an existing {SCROLLABLE_SLOTS_DLL_NAME}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=SCROLLABLE_SLOTS_DLL_NAME)
    data = dll_path.read_bytes()
    if b"B200Slots_Startup" not in data or b"B200Slots_TestPlan" in data:
        raise ValueError(f"{SCROLLABLE_SLOTS_DLL_NAME} must be the shipped build (exports B200Slots_Startup, no test "
                         "entry points).")
    payload_dir = bundle_dir / "payload" / "ScrollableSlots"
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / SCROLLABLE_SLOTS_DLL_NAME
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", "scrollable_item_slots"],
        "note": "Scrollable Item Slots (like the Decorate tab): the tool tray's item slots become a 512-place list "
                "that scrolls; started by vf2outfits_b200.dll. Disabling Scrollable Item Slots or Fix Vanilla Game "
                "Bugs removes only this exact file.",
    }]


FURNITURE_LAYERING_DLL_NAME = "vf2layers_b200.dll"
FREE_PLACEMENT_DLL_NAME = "vf2freeplace_b200.dll"


def _companion_dll_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
    *,
    name: str,
    flag: str,
    bat: str,
    startup: bytes,
    test_export: bytes,
    payload: str,
    setting: str,
    note: str,
) -> list[dict[str, Any]]:
    if not isinstance(build_manifest_data.get("OutfitPictures"), dict):
        return []
    if dll_path is None:
        raise ValueError(
            f"This build has the Outfit Pictures loader; pass {flag} with the built "
            f"{name} (runtime\\native\\{bat}) or the setting would do nothing."
        )
    if not dll_path.is_file() or dll_path.name != name:
        raise ValueError(f"{flag} must be an existing {name}: {dll_path}")
    require_vf2_pe32_x86(dll_path, label=name)
    data = dll_path.read_bytes()
    if startup not in data or test_export in data:
        raise ValueError(f"{name} must be the shipped build (exports {startup.decode()}, no test entry points).")
    payload_dir = bundle_dir / "payload" / payload
    payload_dir.mkdir(parents=True, exist_ok=True)
    staged = payload_dir / name
    staged.write_bytes(data)
    return [{
        "file_path": f"{TIME_CONTROLS_PATCHER_FOLDER}/{staged.name}",
        "source_path": relative_posix(staged.relative_to(bundle_dir)),
        "source_sha256": sha256_file(staged),
        "source_size": staged.stat().st_size,
        "overwrite_existing": True,
        "allow_missing_target": True,
        "remove_when_disabled": True,
        "requires": ["core_executable", "fix_vanilla_game_bugs", setting],
        "note": note,
    }]


def furniture_layering_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Furniture Layering: vf2layers_b200.dll beside the game only while its own setting and Fix Vanilla Game Bugs are
    on. The owner, 2026-12-07: "and allow layering of furniture in vf2!!! (i want to be able to show things
    above/below other furniture!!!)". No executable byte of its own: vf2outfits_b200.dll starts it when the file is
    there, and the layers live in a file beside the save. A build without the Outfit Pictures loader gets no records."""
    return _companion_dll_asset_patches(
        bundle_dir, dll_path, build_manifest_data,
        name=FURNITURE_LAYERING_DLL_NAME, flag="--furniture-layering-dll", bat="build_b200layers.bat",
        startup=b"B200Layers_Startup", test_export=b"B200Layers_TestPlan", payload="FurnitureLayering",
        setting="furniture_layering",
        note="Furniture Layering: a piece of furniture in front of or behind the pieces it overlaps (Page Up, Page "
             "Down, Home, End, Insert); started by vf2outfits_b200.dll. Disabling Furniture Layering or Fix Vanilla "
             "Game Bugs removes only this exact file.",
    )


def free_placement_asset_patches(
    bundle_dir: Path,
    dll_path: Path | None,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """Free Placement: vf2freeplace_b200.dll beside the game only while its own setting and Fix Vanilla Game Bugs are
    on. The owner, 2026-12-07: "and free placement of everything!!!". No executable byte of its own:
    vf2outfits_b200.dll starts it when the file is there. A build without the Outfit Pictures loader gets no records."""
    return _companion_dll_asset_patches(
        bundle_dir, dll_path, build_manifest_data,
        name=FREE_PLACEMENT_DLL_NAME, flag="--free-placement-dll", bat="build_b200freeplace.bat",
        startup=b"B200FreePlace_Startup", test_export=b"B200FreePlace_TestPlan", payload="FreePlacement",
        setting="free_placement",
        note="Free Placement: furniture and decor go anywhere the family can still use them; started by "
             "vf2outfits_b200.dll. Disabling Free Placement or Fix Vanilla Game Bugs removes only this exact file.",
    )


def same_sex_marriage_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("SameSexMarriage")
    if not isinstance(contract, dict):
        return []
    if contract.get("runtime_hooks_installed") is False:
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError(
            "Build manifest has an invalid SameSexMarriage contract."
        )
    if "source_section" not in runtime_flag and _is_persisted_byte_flag(runtime_flag):
        # The toggle used to live in a free-standing, easy-to-locate 1-byte
        # custom PE section (.vf2same) purely so this exact-SHA post-asset
        # patch could find and flip it. Native SaveCurrentGame()/Load()
        # never touched that section, so the toggle silently reset to 0 on
        # every process relaunch/save reload -- see
        # patch_mobile_furniture_pack.py's write_outfit_store_helpers()/
        # VF2CheatToggleActiveByte(). It now persists at
        # InventoryManager + itemId + 0x2A3 (part of the real save payload,
        # like every other purchasable upgrade), which has no dedicated
        # section for this SHA+offset technique to target. The in-game
        # purchase toggle is unaffected and now actually persists; this
        # bundle just no longer offers an external, no-purchase-required
        # SHA-patch toggle for this one setting.
        return []
    if "source_section" not in runtime_flag:
        # Absent source_section AND not recognisable as the persisted-byte
        # form. Treating that as "the new format" would silently drop the
        # setting from the bundle, which is how a typo in source_section, or a
        # half-written contract, would ship a release missing a setting with no
        # error anywhere. Fail closed, as this did before the storage change.
        raise ValueError(
            "Build manifest has an invalid SameSexMarriage runtime flag "
            "contract: no source_section, and not the persisted-byte form "
            "(storage/size/default/enabled)."
        )
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["same_sex_marriage"],
        setting_id="same_sex_marriage",
        feature_label="Same-Sex Marriage",
    )


def holiday_furniture_goal_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("CustomAchievements")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError(
            "Build manifest has an invalid CustomAchievements runtime flag contract."
        )
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["holiday_furniture"],
        setting_id="holiday_furniture",
        feature_label="Holiday Furniture goals",
    )


def mobile_furniture_behavior_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    contract = build_manifest_data.get("MobileFurnitureBehaviors")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError(
            "Build manifest has an invalid MobileFurnitureBehaviors runtime flag contract."
        )
    return setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["mobile_furniture_behaviors"],
        setting_id="mobile_furniture_behaviors",
        feature_label="Mobile Furniture Behaviors",
    )


def mobile_sound_assets_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
    allowed_source_sha256s: set[str],
    allow_prelinked_ogg: bool = False,
) -> list[dict[str, Any]]:
    """Emit four exact-SHA, all-or-nothing Sound.obj route replacements."""
    contract = build_manifest_data.get("MobileSoundAssets")
    if not isinstance(contract, dict):
        return []
    routes = contract.get("routes")
    if not isinstance(routes, list) or len(routes) != 4:
        raise ValueError("Build manifest has an incomplete MobileSoundAssets route contract.")
    normalized_routes = []
    for route_index, route in enumerate(routes):
        if not isinstance(route, dict):
            raise ValueError(f"MobileSoundAssets route #{route_index} is invalid.")
        try:
            expected = bytes.fromhex(str(route["expected_bytes"]))
            replacement = bytes.fromhex(str(route["replacement_bytes"]))
        except (KeyError, ValueError) as exc:
            raise ValueError(f"MobileSoundAssets route #{route_index} has invalid bytes.") from exc
        if not expected or len(expected) != len(replacement):
            raise ValueError(f"MobileSoundAssets route #{route_index} has invalid replacement length.")
        pc_filename = str(route.get("pc_filename", ""))
        mobile_filename = str(route.get("mobile_filename", ""))
        pin = MOBILE_SOUND_ROUTE_PINS.get(pc_filename)
        if pin is None or pin[0] != mobile_filename or str(route.get("object_offset", "")).lower() != pin[1]:
            raise ValueError(f"MobileSoundAssets route #{route_index} disagrees with the pinned contract.")
        if expected != pc_filename.encode("ascii") or replacement != mobile_filename.encode("ascii"):
            raise ValueError(f"MobileSoundAssets route #{route_index} literal bytes drifted.")
        normalized_routes.append((route_index, route, expected, replacement))

    source_variants: dict[Path, dict[str, Any]] = {}
    normalized_allowed = {str(value).lower() for value in allowed_source_sha256s}
    if not normalized_allowed:
        raise ValueError("MobileSoundAssets has no authenticated executable payload hashes.")
    for source in executable_sources:
        data = source.read_bytes()
        source_sha = sha256_file(source).lower()
        if source_sha not in normalized_allowed:
            raise ValueError(
                f"MobileSoundAssets executable payload is not authenticated: {source.name} ({source_sha})"
            )
        patched = bytearray(data)
        route_mode = "wav_to_ogg"
        if allow_prelinked_ogg:
            wav_hits = [data.find(expected) for _idx, _route, expected, _replacement in normalized_routes]
            ogg_hits = [
                data.find(str(route.get("mobile_filename", "")).encode("ascii"))
                for _idx, route, _expected, _replacement in normalized_routes
            ]
            if all(hit < 0 for hit in wav_hits) and all(hit >= 0 for hit in ogg_hits):
                route_mode = "prelinked_ogg"
        offsets = []
        for route_index, route, expected, replacement in normalized_routes:
            if route_mode == "prelinked_ogg":
                expected = replacement = str(route.get("mobile_filename", "")).encode("ascii")
            offset = data.find(expected)
            duplicate = data.find(expected, offset + 1) if offset >= 0 else -1
            if offset < 0 or duplicate >= 0:
                raise ValueError(
                    f"Expected exactly one {route.get('pc_filename', 'sound')} route in {source.name}"
                )
            offsets.append(offset)
            patched[offset : offset + len(expected)] = replacement
        source_variants[source] = {
            "source_sha256": source_sha,
            "offsets": offsets,
            "result_sha256": hashlib.sha256(bytes(patched)).hexdigest(),
            "route_mode": route_mode,
        }
    if not source_variants:
        raise ValueError("MobileSoundAssets has no executable payloads.")

    records: list[dict[str, Any]] = []
    for normalized_index, (route_index, route, expected, replacement) in enumerate(normalized_routes):
        variants_by_sha: dict[str, dict[str, Any]] = {}
        for source, source_record in source_variants.items():
            sha = source_record["source_sha256"]
            route_mode = source_record["route_mode"]
            expected_bytes = expected
            replacement_bytes = replacement
            if route_mode == "prelinked_ogg":
                expected_bytes = replacement_bytes = str(route.get("mobile_filename", "")).encode("ascii")
            variant = {
                "asset_sha256": sha,
                "offset": f"0x{source_record['offsets'][normalized_index]:x}",
                "expected_asset_bytes": expected_bytes.hex().upper(),
                "replacement_bytes": replacement_bytes.hex().upper(),
                "result_asset_sha256": source_record["result_sha256"],
                "note": (
                    f"Authenticated prelinked mobile sound route {route.get('pc_filename', '')} -> "
                    f"{route.get('mobile_filename', '')}; no byte replacement is applied."
                    if route_mode == "prelinked_ogg"
                    else f"Enable mobile sound route {route.get('pc_filename', '')} -> {route.get('mobile_filename', '')} in {source.name}."
                ),
            }
            prior = variants_by_sha.get(sha)
            if prior is not None and prior["offset"] != variant["offset"]:
                raise ValueError(
                    f"Duplicate executable SHA {sha} has conflicting mobile sound offsets."
                )
            variants_by_sha[sha] = variant
        records.append(
            {
                "file_path": output_exe_name,
                "requires": ["core_executable", "mobile_sound_assets"],
                "note": (
                    "Atomic exact-SHA mobile sound route toggle; all four routes are validated "
                    "before one executable write."
                ),
                "variants": list(variants_by_sha.values()),
            }
        )
    return records


def store_scroll_bar_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
    allowed_source_sha256s: set[str],
) -> list[dict[str, Any]]:
    """Emit one exact-SHA post-asset variant for the Store Scroll marker."""
    contract = build_manifest_data.get("StoreScrollBar")
    if not isinstance(contract, dict):
        return []
    runtime_flag = contract.get("runtime_flag")
    if not isinstance(runtime_flag, dict):
        raise ValueError("Build manifest has an invalid StoreScrollBar runtime flag contract.")
    if (
        runtime_flag.get("symbol") != "_gVF2StoreScrollbar"
        or runtime_flag.get("source_section") != ".vf2scrl"
        or int(runtime_flag.get("size", 0)) != 1
        or str(runtime_flag.get("default", "")).upper() not in {"00", "0"}
    ):
        raise ValueError("Build manifest has an invalid StoreScrollBar runtime flag contract.")
    normalized_allowed = {str(value).lower() for value in allowed_source_sha256s}
    if not normalized_allowed:
        raise ValueError("StoreScrollBar has no authenticated executable payload hashes.")
    records = setting_runtime_flag_post_asset_patches(
        executable_sources,
        output_exe_name=output_exe_name,
        runtime_flag=runtime_flag,
        section_name=RUNTIME_FLAG_SECTION_BY_SETTING["store_scroll_bar"],
        setting_id="store_scroll_bar",
        feature_label="Store Scroll Bar",
    )
    source_by_sha = {
        sha256_file(source).lower(): source
        for source in executable_sources
    }
    if set(source_by_sha) - normalized_allowed:
        unknown = sorted(set(source_by_sha) - normalized_allowed)
        raise ValueError(
            "StoreScrollBar executable payload is not authenticated: "
            + ", ".join(unknown)
        )
    for record in records:
        for variant in record["variants"]:
            source = source_by_sha[str(variant["asset_sha256"]).lower()]
            data = bytearray(source.read_bytes())
            offset = int(str(variant["offset"]), 0)
            replacement = bytes.fromhex(str(variant["replacement_bytes"]))
            data[offset : offset + len(replacement)] = replacement
            variant["result_asset_sha256"] = hashlib.sha256(bytes(data)).hexdigest()
    return records


def difficulty_slider_variant_for_exe(path: Path, slider: Any, note: str) -> dict[str, Any]:
    """One exact-SHA slider word: the slider's 4 bytes in the executable's .vf2sldr section, default 10 (1x)."""
    section_name = difficulty_sliders.SECTION
    structure = pe_structure_fingerprint(path)
    if structure is None:
        raise ValueError(f"Difficulty Sliders executable is not a valid PE32 image: {path}")
    matches = [section for section in structure["sections"] if section.get("name") == section_name]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one {section_name} section in {path}, found {len(matches)}.")
    section = matches[0]
    size = difficulty_sliders.SLIDER_COUNT * difficulty_sliders.SLOT_BYTES
    virtual_size = int(str(section["virtual_size"]), 0)
    raw_size = int(str(section["raw_data_size"]), 0)
    raw_offset = int(str(section["raw_data_pointer"]), 0)
    if virtual_size != size or raw_size < size:
        raise ValueError(f"{section_name} in {path} must hold exactly {size} initialized bytes.")
    if not (int(str(section["characteristics"]), 0) & 0x80000000):
        raise ValueError(f"{section_name} in {path} is not writable.")
    offset = raw_offset + slider.index * difficulty_sliders.SLOT_BYTES
    default = difficulty_sliders.word_bytes(difficulty_sliders.ONE_TENTHS)
    data = path.read_bytes()
    if data[offset : offset + len(default)] != default:
        raise ValueError(f"{section_name} word {slider.index} in {path} is not the 1x default.")
    return {
        "asset_sha256": sha256_file(path),
        "offset": f"0x{offset:x}",
        "expected_asset_bytes": default.hex().upper(),
        # The patcher writes the chosen number here (the record's "slider"); this is the 1x default.
        "replacement_bytes": default.hex().upper(),
        "note": note,
    }


def difficulty_slider_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """The eleven Difficulty Sliders: one value record per slider (its word in .vf2sldr), written by the patcher with
    the number chosen in the row's Settings... window."""
    contract = build_manifest_data.get("DifficultySliders")
    if not isinstance(contract, dict):
        return []
    words = contract.get("runtime_words")
    if not isinstance(words, dict) or words.get("source_section") != difficulty_sliders.SECTION \
            or words.get("count") != difficulty_sliders.SLIDER_COUNT \
            or words.get("word_bytes") != difficulty_sliders.SLOT_BYTES:
        raise ValueError("Build manifest has an invalid DifficultySliders contract.")
    built = {row.get("offline_patcher_setting"): row.get("index") for row in contract.get("sliders", [])
             if isinstance(row, dict)}
    records = []
    for slider in difficulty_sliders.SLIDERS:
        if built.get(slider.setting_id) != slider.index:
            raise ValueError(f"DifficultySliders contract does not place {slider.setting_id} at word {slider.index}.")
        variants_by_sha: dict[str, dict[str, Any]] = {}
        for source in executable_sources:
            variant = difficulty_slider_variant_for_exe(source, slider, f"{slider.label} in {source.name}.")
            variants_by_sha[str(variant["asset_sha256"]).lower()] = variant
        if not variants_by_sha:
            raise ValueError(f"{slider.label} has no exported executable payloads.")
        records.append({
            "file_path": output_exe_name,
            "requires": ["core_executable", slider.setting_id],
            "note": (f"Difficulty slider {slider.label}: word {slider.index} of {difficulty_sliders.SECTION} "
                     + ("(whole percent, 10 = the game's 10%)." if slider.percent else "(tenths, 10 = 1x).")),
            "slider": {
                "setting": slider.setting_id,
                "index": slider.index,
                "encoding": "u32le_percent" if slider.percent else "u32le_tenths",
                "minimum": slider.minimum,
                "maximum": slider.maximum,
                "default": difficulty_sliders.ONE_TENTHS,
            },
            "variants": list(variants_by_sha.values()),
        })
    return records


def b152_runtime_flag_post_asset_patches(
    executable_sources: list[Path],
    *,
    output_exe_name: str,
    build_manifest_data: dict[str, Any],
    allowed_source_sha256s: set[str] | None = None,
    allow_prelinked_mobile_sound_assets: bool = False,
) -> list[dict[str, Any]]:
    return [
        *mobile_furniture_behavior_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *mobile_sound_assets_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
            allowed_source_sha256s=allowed_source_sha256s or set(),
            allow_prelinked_ogg=allow_prelinked_mobile_sound_assets,
        ),
        *store_scroll_bar_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
            allowed_source_sha256s=allowed_source_sha256s or set(),
        ),
        *holiday_furniture_goal_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *older_pregnancy_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *older_mortality_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *same_sex_marriage_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *fix_vanilla_game_bugs_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *time_controls_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *up_to_28_children_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *store_refresh_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *revive_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *pick_event_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *collect_together_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *custom_events_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *expanded_flea_market_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *free_guaranteed_cheats_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *all_outfits_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *unicode_text_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *family_history_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *last_names_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        *difficulty_slider_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        ),
        # Held for the next release (owner, 2026-11-28): no .vf2skin toggle, the byte stays 00 as built.
        *([] if skin_tones_held() else skin_tones_post_asset_patches(
            executable_sources,
            output_exe_name=output_exe_name,
            build_manifest_data=build_manifest_data,
        )),
    ]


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
        identity_sections.append(
            {
                "name": section.get("name"),
                "virtual_address": section.get("virtual_address"),
                "virtual_size": section.get("virtual_size"),
                "raw_data_pointer": section.get("raw_data_pointer"),
                "raw_data_size": section.get("raw_data_size"),
                "characteristics": section.get("characteristics"),
            }
        )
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


def load_official_vf2_pe_structures() -> list[dict[str, Any]]:
    if not OFFICIAL_PE_STRUCTURES_FILE.is_file():
        return []
    data = json.loads(OFFICIAL_PE_STRUCTURES_FILE.read_text(encoding="utf-8"))
    raw_structures = data.get("structures") if isinstance(data, dict) else None
    if not isinstance(raw_structures, list):
        raise ValueError(f"{OFFICIAL_PE_STRUCTURES_FILE} must contain a structures array.")
    structures = []
    for index, structure in enumerate(raw_structures):
        if pe_structure_identity(structure) is None:
            raise ValueError(f"{OFFICIAL_PE_STRUCTURES_FILE} structure #{index} is not a valid PE identity record.")
        structures.append(structure)
    return structures


def accepted_vf2_pe_structures(vanilla_exe: Path, accepted_exes: list[Path] | None = None) -> list[dict[str, Any]]:
    structures: list[dict[str, Any]] = []
    for exe in [vanilla_exe, *(accepted_exes or [])]:
        pe_structure = pe_structure_fingerprint(exe)
        if pe_structure is not None:
            structures.append(pe_structure)
    structures.extend(load_official_vf2_pe_structures())

    unique: list[dict[str, Any]] = []
    seen = set()
    for structure in structures:
        identity = pe_structure_identity(structure)
        if identity is None:
            continue
        key = json.dumps(identity, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        unique.append(structure)
    return unique


def relative_posix(path: Path) -> str:
    return path.as_posix()


def hex_bytes(data: bytes) -> str:
    return data.hex(" ").upper()


def count_files(path: Path) -> int:
    if not path.is_dir():
        return 0
    return sum(1 for child in path.rglob("*") if child.is_file())


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def candidate_manifest_rel_paths(value: str) -> list[Path]:
    text = value.replace("\\", "/").strip()
    if not text:
        return []
    try:
        path = Path(text)
    except ValueError:
        return []

    candidates: list[str] = []
    if path.is_absolute():
        parts = path.parts
        lowered = [part.lower() for part in parts]
        for root_name in ("images", "assets"):
            if root_name not in lowered:
                continue
            index = lowered.index(root_name)
            candidates.append("/".join(parts[index:]))
    else:
        if text.startswith(("Images/", "Assets/")):
            candidates.append(text)
        elif "/Images/" in text or "/Assets/" in text:
            for marker in ("/Images/", "/Assets/"):
                if marker in text:
                    root_name = marker.strip("/")
                    candidates.append(root_name + "/" + text.split(marker, 1)[1])
                    break
        elif text.startswith((
            "Furniture/",
            "VillagerBodies/",
            "VillagerDetailBodies/",
            "OutfitIcons/",
            "HolidayOutfits/",
            "CollectionOrnaments/",
        )):
            candidates.append("Images/" + text)
        elif "/" not in text and text.lower().endswith((".png", ".jpg", ".bmp")):
            candidates.append("Images/" + text)
        elif "/" not in text and text.lower().endswith(".fmap"):
            candidates.append("Assets/" + text)

    result = []
    for candidate in candidates:
        rel = Path(candidate)
        if rel.parts and rel.parts[0] in {"Images", "Assets"}:
            result.append(rel)
    return result


def collect_manifest_asset_paths(data: Any) -> set[Path]:
    paths: set[Path] = set()
    if isinstance(data, dict):
        for value in data.values():
            paths.update(collect_manifest_asset_paths(value))
    elif isinstance(data, list):
        for value in data:
            paths.update(collect_manifest_asset_paths(value))
    elif isinstance(data, str):
        paths.update(candidate_manifest_rel_paths(data))
    return paths


def require_distinct_final_playtest_source(final_source: Path, patched_exe: Path) -> None:
    """Refuse to reuse the plain core executable as the Final All-Enabled
    Native overlay source.

    The plain core_executable record (requires only ["core_executable"]) and
    the Final All-Enabled Native overlay (requires all five optional flags)
    must never be backed by byte-identical payloads: that silently makes the
    "nothing enabled" baseline ship with every optional feature's code
    compiled in, and duplicates one manifest asset record's source across two
    records, which package_patcher_zip.validate_executable_inventory()
    correctly rejects. This happened for the B162 release, where
    --final-playtest-native-exe was not distinct from --patched-exe (the
    former "final_source = final_playtest_native_exe or patched_exe"
    fallback silently took over). Fail closed instead of silently reusing
    patched_exe or accepting a mistaken explicit duplicate.
    """
    if sha256_file(final_source) == sha256_file(patched_exe):
        raise ValueError(
            "--final-playtest-all-enabled requires a --final-playtest-native-exe "
            "(or an auto-detected --patched-exe) that is byte-distinct from the "
            f"plain core executable. {final_source} and {patched_exe} are "
            "byte-identical (same SHA-256), which would make the "
            "core_executable-only baseline and the Final All-Enabled Native "
            "overlay the same file."
        )


def find_patched_exe(build_dir: Path, explicit: str | None) -> Path:
    if explicit:
        path = build_dir / explicit
        if not path.is_file():
            raise FileNotFoundError(f"Patched EXE not found: {path}")
        return path
    for name in PATCHED_EXE_NAMES:
        path = build_dir / name
        if path.is_file():
            return path
    raise FileNotFoundError(f"No patched EXE found in {build_dir}")


def target_file_record(
    vanilla_exe: Path,
    target_exe_name: str,
    accepted_exes: list[Path] | None = None,
    *,
    use_pe_structures: bool = True,
) -> dict[str, Any]:
    pe_structures = accepted_vf2_pe_structures(vanilla_exe, accepted_exes) if use_pe_structures else []
    record = {
        "path": target_exe_name,
        "note": "Verified vanilla VF2 PC executable by exact SHA-256 and file size; PE layout is supplemental metadata.",
        "sha256": sha256_file(vanilla_exe),
        "size": vanilla_exe.stat().st_size,
    }
    if pe_structures:
        record["pe_structures"] = pe_structures
    return record


def load_target_identity_from_manifest(manifest_path: Path, target_exe_name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load reusable EXE validation metadata from a previously exported manifest."""
    manifest = load_json(manifest_path)
    for row in manifest.get("target_files", []):
        if row.get("path") != target_exe_name:
            continue
        if row.get("sha256") and row.get("size") is not None:
            structures = row.get("pe_structures")
            target_record = {
                "path": target_exe_name,
                "note": "Verified vanilla VF2 PC executable by exact SHA-256 and file size reused from a bundled patcher manifest.",
                "sha256": row["sha256"],
                "size": row["size"],
            }
            identity_fields = {
                "expected_target_sha256": row["sha256"],
                "expected_target_size": row["size"],
            }
            if structures:
                target_record["pe_structures"] = structures
                identity_fields["expected_target_pe_structures"] = structures
            return (
                target_record,
                identity_fields,
            )
        if row.get("pe_structures"):
            raise ValueError(
                f"Reusable target identity for {target_exe_name!r} has PE structure metadata but no exact SHA-256."
            )
    for row in manifest.get("asset_patches", []):
        if row.get("file_path") != target_exe_name:
            continue
        if row.get("expected_target_sha256") and row.get("expected_target_size") is not None:
            structures = row.get("expected_target_pe_structures")
            target_record = {
                "path": target_exe_name,
                "note": "Verified vanilla VF2 PC executable by exact SHA-256 and file size reused from a bundled patcher manifest.",
                "sha256": row["expected_target_sha256"],
                "size": row["expected_target_size"],
            }
            identity_fields = {
                "expected_target_sha256": row["expected_target_sha256"],
                "expected_target_size": row["expected_target_size"],
            }
            if structures:
                target_record["pe_structures"] = structures
                identity_fields["expected_target_pe_structures"] = structures
            return (
                target_record,
                identity_fields,
            )
        if row.get("expected_target_pe_structures"):
            raise ValueError(
                f"Reusable target identity for {target_exe_name!r} has PE structure metadata but no exact SHA-256."
            )
    raise ValueError(f"No reusable target identity for {target_exe_name!r} found in {manifest_path}")


def build_byte_patches(vanilla_exe: Path, patched_exe: Path, target_exe_name: str) -> list[dict[str, Any]]:
    original = vanilla_exe.read_bytes()
    replacement = patched_exe.read_bytes()
    if len(original) != len(replacement):
        raise ValueError(
            f"Cannot export simple byte patches when EXE sizes differ: "
            f"{len(original)} != {len(replacement)}"
        )

    patches: list[dict[str, Any]] = []
    start: int | None = None
    old_chunk = bytearray()
    new_chunk = bytearray()

    def flush() -> None:
        nonlocal start, old_chunk, new_chunk
        if start is None:
            return
        patches.append(
            {
                "file_path": target_exe_name,
                "offset": f"0x{start:X}",
                "expected_original_bytes": hex_bytes(bytes(old_chunk)),
                "replacement_bytes": hex_bytes(bytes(new_chunk)),
                "requires": ["core_native_patch"],
                "note": f"Generated EXE byte diff chunk at 0x{start:X}.",
            }
        )
        start = None
        old_chunk = bytearray()
        new_chunk = bytearray()

    for offset, (old, new) in enumerate(zip(original, replacement, strict=True)):
        if old == new:
            flush()
            continue
        if start is None:
            start = offset
        old_chunk.append(old)
        new_chunk.append(new)
        if len(old_chunk) >= BYTE_PATCH_CHUNK_SIZE:
            flush()
    flush()
    return patches


def native_patch_status(status: str, **extra: Any) -> dict[str, Any]:
    data = {"status": status}
    data.update(extra)
    return data


def setting_for_native_source(path_parts: list[str]) -> str:
    path_text = "/".join(path_parts)
    if "pet_store" in path_text or "/pets/" in path_text or "gPet" in path_text:
        return "unused_pets"
    if "settings_menu/evict" in path_text:
        # Settings Evict is compiled into the core executable; it has no
        # independent exporter toggle or overlay.
        return "core_native_patch"
    if "HolidayOrnament" in path_text or "holiday_ornament" in path_text:
        return "holiday_ornaments_collection"
    if "IslandEvents" in path_text:
        return "island_events"
    if "vf3_tv" in path_text or "VF3" in path_text:
        return "vf3_tv_assets_recognition"
    return "core_native_patch"


def collect_native_patch_sources(data: Any, path_parts: list[str] | None = None) -> list[dict[str, Any]]:
    if path_parts is None:
        path_parts = []
    records: list[dict[str, Any]] = []
    if isinstance(data, dict):
        has_explicit_bytes = all(
            key in data
            for key in ("offset", "expected_original_bytes", "replacement_bytes")
        )
        if has_explicit_bytes:
            records.append(
                {
                    "source_path": "/".join(path_parts),
                    "offset": str(data["offset"]),
                    "expected_original_bytes": str(data["expected_original_bytes"]),
                    "replacement_bytes": str(data["replacement_bytes"]),
                    "requires": [setting_for_native_source(path_parts)],
                    "note": str(data.get("note", "")).strip(),
                    "scope": "object_relative",
                    "apply_status": "not_file_offset",
                    "next_step": "Translate object/function-relative offset to final EXE file offset before moving into patches[].",
                }
            )
        for key, value in data.items():
            records.extend(collect_native_patch_sources(value, [*path_parts, str(key)]))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            records.extend(collect_native_patch_sources(value, [*path_parts, str(index)]))
    return records


def setting_for_asset(rel_path: Path) -> str:
    text = relative_posix(rel_path)
    stem = rel_path.stem
    if stem.endswith(".png"):
        stem = stem[:-4]
    parts = rel_path.parts
    if text.startswith(
        "OptionalVisualMods/2nd Bathroom Mobile-Style Renovations (AI-Generated Art Warning)/"
    ):
        return "ai_generated_bathroom2_renovations"
    if text.startswith("OptionalVisualMods/Mobile Renovations/"):
        return "mobile_renovations"
    if text.startswith("OptionalVisualMods/Custom Lorsieab2 Map Images/"):
        return "custom_lorsieab2_map_images"
    if text.startswith("OptionalVisualMods/Menu-Bar/"):
        return "transparent_menu_bar"
    if text.startswith("OptionalVisualMods/Transparent-Store-Bar/"):
        return "transparent_store_bar"
    if text in {"OptionalVisualMods/bird.png", "OptionalVisualMods/bird_shadow.png"}:
        return "white_birds"
    if text.startswith("OptionalVisualMods/Purple-Decor-Tab/"):
        return "transparent_decor_tab"
    if text.startswith("OptionalVisualMods/Invisible Furniture - Base Graphics/"):
        return "invisible_furniture_visible_graphics"
    if text.startswith("OptionalVisualMods/Invisible Furniture - Transparent/"):
        return "invisible_furniture_transparent_graphics"
    if text.startswith("OptionalVisualMods/Invisible Furniture Backups/"):
        return "invisible_furniture_transparent_graphics"
    if text.startswith("OptionalVisualMods/No AI Icons/"):
        return "no_ai_icons"
    if text.startswith("OptionalVisualMods/"):
        return "optional_visual_mod_graphics"
    if text.startswith("OptionalSongMods/"):
        return "optional_song_mods"
    if parts and parts[0] == "Sounds" and rel_path.name in MOBILE_SOUND_ASSET_FILES:
        return "mobile_sound_assets"
    if (
        text.startswith("Images/VillagerBodies/")
        or text.startswith("Images/VillagerDetailBodies/")
        or text.startswith("Images/HolidayOutfits/")
    ):
        return "holiday_outfits"
    if stem in VF3_TV_FILES or text.startswith("Images/VF3TVAnimations/"):
        return "vf3_tv_assets_recognition"
    if text.startswith("Images/GenerationLocks/") or text == "Images/locked.png":
        return "core_executable"
    # The 100 hairstyle store rows and their icon descriptors are generated
    # into EVERY executable unconditionally (patch_mobile_furniture_pack.py:
    # "the hairstyle icons are always generated"; all 32 B196 executables
    # carry 100 "HairstyleIcons/" paths). No setting turns the rows off, so
    # their icons belong to the executable. They used to fall through to the
    # mobile_furniture fallback, so unticking that setting left the icons out
    # while the rows stayed in the store.
    if text.startswith("Images/HairstyleIcons/"):
        return "core_executable"
    if (
        text.startswith("Images/CollectionOrnaments/")
        or "CollectionOrnament" in stem
        or stem == "collection-ornaments_background"
        or stem == "collectables_small"
    ):
        return "holiday_ornaments_collection"
    if text.startswith("Images/MobileRenovations/"):
        return "mobile_renovations"
    if text.startswith("Images/AIGeneratedBathroom2/"):
        return "ai_generated_bathroom2_renovations"
    if text == "Images/curtain_closed_southb.png":
        return "mobile_renovations"
    if text in {
        "Images/familytree_scrollknob_btm.png",
        "Images/familytree_scrollknob_mid.png",
        "Images/familytree_scrollknob_top.png",
        "Images/getMoreCoinsScrollShadow.png",
        "Images/ScrollingStoreItemBox.png",
    }:
        return "store_scroll_bar"
    if len(parts) >= 3 and parts[0] == "Images" and parts[1] == "Furniture" and stem in HOLIDAY_FURNITURE_FILES:
        return "holiday_furniture"
    if len(parts) >= 2 and parts[0] == "Assets" and stem in HOLIDAY_FURNITURE_FILES:
        return "holiday_furniture"
    if len(parts) >= 3 and parts[0] == "Images" and parts[1] == "Furniture" and stem in CUSTOM_COUCH_LDW_POSTER_FILES:
        return "custom_couches_ldw_posters"
    if len(parts) >= 2 and parts[0] == "Assets" and stem in CUSTOM_COUCH_LDW_POSTER_FILES:
        return "custom_couches_ldw_posters"
    if len(parts) >= 3 and parts[0] == "Images" and parts[1] == "Furniture" and stem in VF3_LIVING_ROOM_BATCH_02_FILES:
        return "vf3_furniture"
    if len(parts) >= 2 and parts[0] == "Assets" and stem in VF3_LIVING_ROOM_BATCH_02_FILES:
        return "vf3_furniture"
    if is_invisible_runtime_asset(rel_path):
        return "invisible_furniture_visible_graphics"
    if stem.startswith("cheat_"):
        return "cheat_upgrades"
    if stem in MOBILE_PURCHASE_ICON_FILES:
        return "mobile_purchases"
    if text.startswith("Images/OutfitIcons/") or text.startswith("Images/OutfitStoreIcons/") or stem.startswith(("female_", "male_")):
        return "outfit_store_expansion"
    if parts and parts[0] in {"Images", "Assets"}:
        return "mobile_furniture"
    return "core_assets"


def asset_requires_for_setting(setting: str) -> list[str]:
    if setting in {
        "vf3_tv_assets_recognition",
        "vf3_furniture",
        "behavior_patches",
        "mobile_renovations",
        "mobile_sound_assets",
        "cheat_upgrades",
        "no_ai_icons",
        "ai_generated_bathroom2_renovations",
    }:
        if setting == "no_ai_icons":
            return ["core_executable", "cheat_upgrades", "no_ai_icons"]
        if setting == "ai_generated_bathroom2_renovations":
            # The Bathroom 2 renderer, rows and descriptors exist only in the
            # mobile_renovations executables: build-matrix-toggles.json pairs
            # the two in every variant, and B196's 16 non-renovation
            # executables contain no "AIGeneratedBathroom2/" path at all. Art
            # installed without Mobile Renovations is unreachable.
            return ["core_executable", "mobile_renovations", setting]
        return ["core_executable", setting]
    return [setting]


def regate_hairstyle_icons_without_executable(
    asset_patches: list[dict[str, Any]],
    has_executable: bool,
) -> None:
    """Keep hairstyle icons valid in a bundle that ships no executable.

    The icons require core_executable because the hairstyle rows are compiled
    into every executable. An asset/byte bundle exported without
    --include-exe-replacement has no core_executable setting at all
    (default_settings drops it), and the patcher rejects any record naming an
    unknown setting -- so the whole bundle would refuse to load. There the
    icons fall back to core_assets, the always-present support-files setting.
    """
    if has_executable:
        return
    for row in asset_patches:
        if (
            str(row.get("file_path", "")).startswith("Images/HairstyleIcons/")
            and row.get("requires") == ["core_executable"]
        ):
            row["requires"] = ["core_assets"]


def is_invisible_furniture_image(rel_path: Path) -> bool:
    parts = rel_path.parts
    return len(parts) >= 3 and parts[0] == "Images" and parts[1] == "Furniture" and rel_path.stem.startswith("Invisible")


def is_invisible_runtime_asset(rel_path: Path) -> bool:
    parts = rel_path.parts
    if is_invisible_furniture_image(rel_path):
        return True
    stem = rel_path.stem
    if stem.endswith(".png"):
        stem = stem[:-4]
    return len(parts) >= 2 and parts[0] == "Assets" and stem.startswith("Invisible")


def is_desktop_runtime_source_file(rel_path: Path) -> bool:
    """Keep development-source filtering scoped to runtime asset filenames."""
    return bool(DESKTOP_RUNTIME_SOURCE_FILENAME_RE.search(rel_path.name))


def is_full_payload_candidate(rel_path: Path) -> bool:
    if not rel_path.parts:
        return False
    top = rel_path.parts[0]
    if "__MACOSX" in rel_path.parts or rel_path.name == ".DS_Store" or rel_path.name.startswith("._"):
        return False
    if top == "OptionalVisualMods":
        return rel_path.suffix.lower() in FULL_PAYLOAD_IMAGE_EXTENSIONS
    if top == "OptionalSongMods":
        return rel_path.suffix.lower() == ".ogg"
    if top == "Original Virtual Families 2 Assets":
        return True
    if top == "Images" and rel_path.suffix.lower() in FULL_PAYLOAD_IMAGE_EXTENSIONS:
        return True
    if top == "Assets" and rel_path.suffix.lower() == ".fmap":
        return True
    return False


CLEAN_BASE_GAME_ASSETS = (
    Path(__file__).resolve().parents[1] / "data" / "vf2" / "clean-base-game-assets.json"
)


@functools.lru_cache(maxsize=1)
def clean_base_game_index() -> dict[str, dict[str, Any]]:
    """Hashes of a CLEAN install's Images and Assets, or {} when unavailable.

    work/vanilla_runtime_payload is NOT usable for this. It has accumulated
    603 patcher-added fmaps from previous builds, so an 845-file "vanilla"
    Assets directory is compared against the build's 888 and concludes only
    81 files are new. B169 shipped exactly that: 81 of the 646 Assets
    additions, leaving the installed game without most of its fixture and
    collision data.
    """
    if not CLEAN_BASE_GAME_ASSETS.is_file():
        return {}
    doc = json.loads(CLEAN_BASE_GAME_ASSETS.read_text(encoding="utf-8-sig"))
    return doc.get("files", {})


def matches_base_payload(rel: Path, build_dir: Path, base_payload: Path) -> bool:
    """True when the build's copy of `rel` is identical to the clean base game.

    Checked against the recorded clean-install index, never against the
    working payload, so a polluted payload cannot cause a real addition to
    be treated as something the player already has.
    """
    index = clean_base_game_index()
    if not index:
        return False
    entry = index.get(relative_posix(rel))
    if entry is None:
        return False
    build_file = build_dir / rel
    if entry["size"] != build_file.stat().st_size:
        return False
    return entry["sha256"] == hashlib.sha256(build_file.read_bytes()).hexdigest()


def iter_candidate_assets(
    build_dir: Path,
    manifest_data: dict[str, Any],
    asset_mode: str,
    asset_filter: Callable[[Path], bool] | None = None,
    base_payload: Path | None = None,
) -> list[Path]:
    if asset_mode == "full":
        paths: list[Path] = []
        patched_exe_candidates = {name.lower() for name in PATCHED_EXE_NAMES}
        for path in build_dir.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(build_dir)
            rel_text = relative_posix(rel)
            if is_desktop_runtime_source_file(rel):
                continue
            if is_non_runtime_source_path(rel):
                continue
            if rel_text in EXCLUDED_FULL_PAYLOAD_FILES:
                continue
            if len(rel.parts) == 1 and rel.name.lower() in patched_exe_candidates:
                continue
            if not is_full_payload_candidate(rel):
                continue
            if asset_filter is not None and not asset_filter(rel):
                continue
            paths.append(path)
        return sorted(paths)

    roots = [build_dir / "Images", build_dir / "Assets"]
    allowed_paths: set[Path] | None = None
    if asset_mode == "additive":
        # Additive means every asset this build adds to or changes in the
        # base game -- not the subset the manifest happens to name.
        #
        # It used to mean the latter, and the difference is not subtle: a
        # complete build adds 6650 images to the 655 a clean install has,
        # while the manifest-referenced subset is about 1263. Installing
        # that left the patched EXE indexing thousands of images the folder
        # did not contain, which is what shipped in B169 -- the family tree
        # rendered with no background, sprites drew in the wrong places and
        # cursor art trailed across the screen. Nothing was deleted; the
        # additions simply never travelled.
        #
        # Falls back to the manifest subset only when no base payload is
        # available to diff against, so the selection is never silently
        # empty.
        # The clean index alone is enough to classify base-game files, so a
        # missing or unavailable --base-payload must not send selection back
        # to the manifest-referenced subset: that subset is the regression
        # this whole change exists to fix.
        if clean_base_game_index() or (base_payload is not None and base_payload.is_dir()):
            allowed_paths = None
        else:
            allowed_paths = {
                rel
                for rel in collect_manifest_asset_paths(manifest_data)
                if (build_dir / rel).is_file()
            }

    paths: list[Path] = []
    for root in roots:
        if root.is_dir():
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                rel = path.relative_to(build_dir)
                if is_desktop_runtime_source_file(rel):
                    continue
                if is_non_runtime_source_path(rel):
                    continue
                if allowed_paths is not None and rel not in allowed_paths:
                    continue
                if (
                    asset_mode == "additive"
                    and allowed_paths is None
                    and base_payload is not None
                    and matches_base_payload(rel, build_dir, base_payload)
                ):
                    # Unchanged base-game file: the player already has it.
                    continue
                if asset_filter is not None and not asset_filter(rel):
                    continue
                paths.append(path)
    return sorted(paths)


def export_asset_payloads(
    build_dir: Path,
    base_payload: Path,
    bundle_dir: Path,
    manifest_data: dict[str, Any],
    asset_mode: str,
    build_label: str,
    asset_filter: Callable[[Path], bool] | None = None,
) -> list[dict[str, Any]]:
    payload_root = bundle_dir / "payload"
    asset_patches: list[dict[str, Any]] = []
    candidate_assets = iter_candidate_assets(
        build_dir, manifest_data, asset_mode, asset_filter, base_payload
    )
    for dirname in SOURCE_ONLY_PAYLOAD_DIRS:
        source_root = build_dir / dirname
        if not source_root.is_dir():
            continue
        for source in source_root.rglob("*"):
            if not source.is_file():
                continue
            rel = source.relative_to(build_dir)
            if is_desktop_runtime_source_file(rel):
                continue
            if not is_full_payload_candidate(rel):
                continue
            target = payload_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

    for source in candidate_assets:
        rel = source.relative_to(build_dir)
        base = base_payload / rel
        source_sha = sha256_file(source)
        source_size = source.stat().st_size
        # Compared against the recorded CLEAN install, not the working
        # payload. The payload has accumulated 603 patcher-added fmaps from
        # previous builds, and this check used to consult it directly -- so
        # 528 genuine Assets additions were selected for export and then
        # dropped here as "already in the base game". That is what shipped
        # B169 with 121 of its 646 Assets additions.
        if matches_base_payload(rel, build_dir, base_payload):
            continue

        payload_target = payload_root / rel
        payload_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, payload_target)
        if rel.parts and rel.parts[0] in SOURCE_ONLY_PAYLOAD_DIRS:
            continue

        setting = setting_for_asset(rel)
        record = {
            "file_path": relative_posix(rel),
            "source_path": relative_posix(Path("payload") / rel),
            "source_sha256": source_sha,
            "source_size": source_size,
            "allow_missing_target": asset_mode == "additive",
            "requires": asset_requires_for_setting(setting),
            "remove_when_disabled": (
                setting in OUTPUT_ONLY_REMOVABLE_ASSET_SETTINGS
                and rel.suffix.lower() != ".exe"
            ),
            "note": f"Generated asset payload for {relative_posix(rel)}.",
        }
        invisible_base_build_source = build_dir / INVISIBLE_BASE_SOURCE_DIR / rel.name
        if is_invisible_furniture_image(rel) and invisible_base_build_source.is_file():
            base_source_rel = Path("payload") / INVISIBLE_BASE_SOURCE_DIR / rel.name
            base_payload_target = bundle_dir / base_source_rel
            base_payload_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(invisible_base_build_source, base_payload_target)
            record["source_path"] = relative_posix(base_source_rel)
            record["source_sha256"] = sha256_file(base_payload_target)
            record["source_size"] = base_payload_target.stat().st_size
            record["requires"] = ["invisible_furniture_visible_graphics"]
            record["note"] = (
                "Invisible Furniture visible-graphics placement payload. Enable this first so the furniture can be placed."
            )
        if asset_mode == "full":
            record["overwrite_existing"] = True
            record["note"] = f"Full {build_label} beta folder payload for {relative_posix(rel)}."
            if is_invisible_furniture_image(rel) and record["requires"] == ["invisible_furniture_visible_graphics"]:
                record["note"] = (
                    f"Full {build_label} beta folder Invisible Furniture visible-graphics payload. "
                    "Enable this first so the furniture can be placed."
                )
        else:
            clean_entry = clean_base_game_index().get(relative_posix(rel))
            if clean_entry is not None:
                # The player's copy is the clean base game's, so state that
                # expectation rather than the payload's possibly-patched one.
                record["expected_target_sha256"] = clean_entry["sha256"]
                record["expected_target_size"] = clean_entry["size"]
                record["overwrite_existing"] = True
            elif base.is_file():
                record["expected_target_sha256"] = sha256_file(base)
                record["expected_target_size"] = base.stat().st_size
                record["overwrite_existing"] = True
        asset_patches.append(record)
    return asset_patches


def export_setting_overlay_asset_payloads(
    overlay_build_dir: Path,
    base_payload: Path,
    bundle_dir: Path,
    setting_id: str,
    asset_mode: str,
    build_label: str,
) -> list[dict[str, Any]]:
    manifest_path = overlay_build_dir / "patch-manifest.json"
    if not manifest_path.is_file():
        return []
    overlay_manifest = load_json(manifest_path)
    records = export_asset_payloads(
        overlay_build_dir,
        base_payload,
        bundle_dir,
        overlay_manifest,
        asset_mode,
        build_label,
        asset_filter=lambda rel: setting_for_asset(rel) == setting_id,
    )
    for record in records:
        record["requires"] = asset_requires_for_setting(setting_id)
        record["note"] = f"{setting_id} overlay asset payload for {record['file_path']}."
    return records


def append_unique_asset_records(asset_patches: list[dict[str, Any]], records: list[dict[str, Any]]) -> None:
    existing = {
        (row.get("file_path"), tuple(row.get("requires", [])))
        for row in asset_patches
    }
    for record in records:
        key = (record.get("file_path"), tuple(record.get("requires", [])))
        if key in existing:
            continue
        asset_patches.append(record)
        existing.add(key)


def generation_lock_source_paths(source_dir: Path) -> dict[int, Path]:
    return {
        generation: source_dir / f"lock_{generation:02d}.png"
        for generation in range(2, LOCKED_GENERATION_FRAME_COUNT + 2)
    }


def find_generation_lock_source_dir(build_dir: Path, override_dir: Path | None = None) -> Path:
    candidates = [
        override_dir,
        build_dir / "Images" / "GenerationLocks",
        DEFAULT_GENERATION_LOCK_SOURCE_DIR,
    ]
    for candidate in candidates:
        if candidate is None:
            continue
        paths = generation_lock_source_paths(candidate)
        if all(path.is_file() for path in paths.values()):
            return candidate
    checked = [str(candidate) for candidate in candidates if candidate is not None]
    raise RuntimeError(
        "Could not find complete generation lock art lock_02.png through lock_30.png. "
        f"Checked: {checked}"
    )


def generation_lock_asset_patches(
    build_dir: Path,
    bundle_dir: Path,
    source_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Force the standalone generation-lock art required by the store hook."""
    source_strip = build_dir / "Images" / "locked.png"
    if not source_strip.is_file():
        return []

    payload_root = bundle_dir / "payload"
    records: list[dict[str, Any]] = []

    locked_target = payload_root / "Images" / "locked.png"
    locked_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_strip, locked_target)
    records.append({
        "file_path": "Images/locked.png",
        "source_path": "payload/Images/locked.png",
        "source_sha256": sha256_file(locked_target),
        "source_size": locked_target.stat().st_size,
        "requires": ["core_executable"],
        "overwrite_existing": True,
        "note": "Generation-lock strip used by the core store lock draw hook.",
    })

    output_dir = payload_root / "Images" / "GenerationLocks"
    output_dir.mkdir(parents=True, exist_ok=True)
    resolved_source_dir = find_generation_lock_source_dir(build_dir, source_dir)
    for generation, source in generation_lock_source_paths(resolved_source_dir).items():
        target = output_dir / f"lock_{generation:02d}.png"
        shutil.copy2(source, target)
        records.append({
            "file_path": f"Images/GenerationLocks/lock_{generation:02d}.png",
            "source_path": f"payload/Images/GenerationLocks/lock_{generation:02d}.png",
            "source_sha256": sha256_file(target),
            "source_size": target.stat().st_size,
            "requires": ["core_executable"],
            "overwrite_existing": True,
            "note": (
                "Standalone generation-lock icon required by the core store lock draw hook. "
                f"Uses the bundled explicit lock_{generation:02d}.png frame."
            ),
        })

    return records


def optional_song_asset_patches(
    bundle_dir: Path,
    base_payload: Path,
    source_dir: Path | None = None,
) -> list[dict[str, Any]]:
    payload_root = bundle_dir / "payload"
    payload_song_dir = payload_root / OPTIONAL_SONG_SOURCE_DIR
    if source_dir is not None:
        if not source_dir.is_dir():
            raise ValueError(f"Optional song mods directory does not exist: {source_dir}")
        payload_song_dir.mkdir(parents=True, exist_ok=True)
        for source in sorted(source_dir.glob("*.ogg")):
            if source.is_file():
                shutil.copy2(source, payload_song_dir / source.name)

    records: list[dict[str, Any]] = []
    if not payload_song_dir.is_dir():
        return records

    for source in sorted(payload_song_dir.glob("*.ogg")):
        target_rel = OPTIONAL_SONG_TARGET_DIR / source.name
        source_rel = source.relative_to(bundle_dir)
        record: dict[str, Any] = {
            "file_path": relative_posix(target_rel),
            "source_path": relative_posix(source_rel),
            "source_sha256": sha256_file(source),
            "source_size": source.stat().st_size,
            "overwrite_existing": True,
            "requires": ["optional_song_mods"],
            "note": (
                "Optional song mod swap. Enable this setting to copy the song into Sounds; "
                "uncheck it and click Enable/Disable Patches to rebuild the modded folder with vanilla songs."
            ),
        }
        base_target = base_payload / target_rel
        if base_target.is_file():
            record["expected_target_sha256"] = sha256_file(base_target)
            record["expected_target_size"] = base_target.stat().st_size
        restore_source = payload_root / "Original Virtual Families 2 Assets" / "originalsounds" / source.name
        if restore_source.is_file():
            record["restore_source_path"] = relative_posix(restore_source.relative_to(bundle_dir))
            record["restore_source_sha256"] = sha256_file(restore_source)
            record["restore_source_size"] = restore_source.stat().st_size
        records.append(record)
    return records


def louder_pet_sound_asset_patches(
    bundle_dir: Path,
    base_payload: Path,
    source_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Louder Pet Sounds: the game's 17 pet sounds made louder, swapped in while louder_pet_sounds is on; the original
    goes along to be put back. A base payload without these sounds (the tests' small ones) gets no records."""
    present = [name for name in LOUDER_PET_SOUNDS if (base_payload / "Sounds" / name).is_file()]
    if not present:
        return []
    if len(present) != len(LOUDER_PET_SOUNDS):
        raise ValueError(f"The base payload lacks pet sounds: {sorted(set(LOUDER_PET_SOUNDS) - set(present))}")
    source_dir = source_dir or LOUDER_PET_SOUNDS_SOURCE_DIR
    records: list[dict[str, Any]] = []
    for name, (original_sha, louder_sha) in LOUDER_PET_SOUNDS.items():
        original, louder = base_payload / "Sounds" / name, source_dir / name
        if sha256_file(original) != original_sha:
            raise ValueError(f"Not Virtual Families 2's own pet sound: {original}")
        if not louder.is_file() or sha256_file(louder) != louder_sha:
            raise ValueError(f"Louder pet sound identity mismatch: {louder}")
        staged = {}
        for folder, source in (("LouderPetSounds", louder), ("OriginalPetSounds", original)):
            staged[folder] = bundle_dir / "payload" / folder / name
            staged[folder].parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, staged[folder])
        records.append({
            "file_path": f"Sounds/{name}",
            "source_path": relative_posix(staged["LouderPetSounds"].relative_to(bundle_dir)),
            "source_sha256": louder_sha,
            "source_size": louder.stat().st_size,
            "expected_target_sha256": original_sha,
            "expected_target_size": original.stat().st_size,
            "restore_source_path": relative_posix(staged["OriginalPetSounds"].relative_to(bundle_dir)),
            "restore_source_sha256": original_sha,
            "restore_source_size": original.stat().st_size,
            "overwrite_existing": True,
            "requires": ["louder_pet_sounds"],
            "note": "Louder Pet Sounds: the game's own pet sound, louder. Disabling the setting puts the original back.",
        })
    return records


def mobile_sound_asset_patches(
    bundle_dir: Path,
    base_payload: Path,
    source_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Stage the four hash-pinned mobile OGGs behind one default-off setting."""
    resolved_source_dir = source_dir or MOBILE_SOUND_ASSET_SOURCE_DIR
    if not resolved_source_dir.is_dir():
        raise ValueError(f"Mobile sound assets directory does not exist: {resolved_source_dir}")
    validated = []
    for filename in MOBILE_SOUND_ASSET_FILES:
        source = resolved_source_dir / filename
        if not source.is_file():
            raise ValueError(f"Missing mobile sound asset: {source}")
        data = source.read_bytes()
        expected_sha = MOBILE_SOUND_ASSET_PINS[filename]
        actual_sha = hashlib.sha256(data).hexdigest()
        if actual_sha != expected_sha or not data.startswith(b"OggS"):
            raise ValueError(f"Mobile sound asset identity mismatch: {source}")
        validated.append((filename, source, data, actual_sha))

    payload_root = bundle_dir / "payload"
    payload_sound_dir = payload_root / "MobileSoundAssets"
    records: list[dict[str, Any]] = []
    payload_sound_dir.mkdir(parents=True, exist_ok=True)
    prior = {payload_sound_dir / filename: (payload_sound_dir / filename).read_bytes() if (payload_sound_dir / filename).is_file() else None for filename in MOBILE_SOUND_ASSET_FILES}
    try:
        with tempfile.TemporaryDirectory(prefix="vf2-mobile-sounds-", dir=bundle_dir) as tmp:
            stage = Path(tmp)
            staged = []
            for filename, source, data, actual_sha in validated:
                staged_path = stage / filename
                staged_path.write_bytes(data)
                if hashlib.sha256(staged_path.read_bytes()).hexdigest() != actual_sha:
                    raise ValueError(f"Staged mobile sound verification failed: {filename}")
                staged.append((filename, source, actual_sha, staged_path))
            for filename, source, actual_sha, staged_path in staged:
                payload = payload_sound_dir / filename
                staged_path.replace(payload)
                target_rel = Path("Sounds") / filename
                base_target = base_payload / target_rel
                record: dict[str, Any] = {
                    "file_path": relative_posix(target_rel),
                    "source_path": relative_posix(payload.relative_to(bundle_dir)),
                    "source_sha256": actual_sha,
                    "source_size": payload.stat().st_size,
                    "overwrite_existing": True,
                    "allow_missing_target": True,
                    "remove_when_disabled": MOBILE_SOUND_PC_FILENAMES[filename].lower() != filename.lower(),
                    "requires": ["core_executable", "mobile_sound_assets"],
                    "note": (
                        "Optional mobile OGG sound route. Enable mobile_sound_assets to stage this asset; "
                        "disabling the setting removes only the exact pinned OGG target."
                    ),
                }
                if base_target.is_file():
                    record["expected_target_sha256"] = sha256_file(base_target)
                    record["expected_target_size"] = base_target.stat().st_size
                    restore = payload_root / "OriginalMobileSoundAssets" / filename
                    restore.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(base_target, restore)
                    record["restore_source_path"] = relative_posix(restore.relative_to(bundle_dir))
                    record["restore_source_sha256"] = sha256_file(restore)
                    record["restore_source_size"] = restore.stat().st_size
                records.append(record)
    except Exception:
        for path, old_data in prior.items():
            if old_data is None:
                if path.exists():
                    path.unlink()
            else:
                path.write_bytes(old_data)
        raise
    return records


def mobile_furniture_behavior_asset_patches(
    bundle_dir: Path,
    base_payload: Path,
    installed_records: list[dict[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The 34 behaviour maps, each restoring the map it replaced when disabled.

    The map a player has with this setting OFF is the one another setting
    already installs at the same path -- Mobile Furniture's sanitised map --
    so that is the restore source whenever such a record exists. The base
    payload is only the fallback. Restoring from the base payload
    unconditionally put the RAW mobile map back on an Enable/Disable run
    (work/vanilla_runtime_payload carries the raw file; a real vanilla install
    has none), with hotspot ids the desktop drop dispatcher cannot hold: the
    same fault as issue #378, reached by unticking this setting. A fresh apply
    with the setting off installed the sanitised map, so the two disagreed.
    """
    installed_sources: dict[str, Path] = {}
    for record in installed_records:
        if "mobile_furniture_behaviors" in record.get("requires", ()):
            continue
        source_path = record.get("source_path")
        file_path = record.get("file_path")
        if source_path and file_path:
            installed_sources[str(file_path).replace("\\", "/").lower()] = (
                bundle_dir / Path(str(source_path))
            )
    if not MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR.is_dir():
        return []
    base_maps = [
        base_payload / "Assets" / filename
        for filename in MOBILE_FURNITURE_BEHAVIOR_FMAP_FILES
    ]
    present_base_maps = [path for path in base_maps if path.is_file()]
    if not present_base_maps:
        return []
    if len(present_base_maps) != len(base_maps):
        missing = ", ".join(path.name for path in base_maps if not path.is_file())
        raise ValueError(
            f"Base payload has an incomplete implemented mobile-furniture map set; missing: {missing}"
        )
    payload_root = bundle_dir / "payload"
    enabled_dir = payload_root / "MobileFurnitureBehaviorFmaps"
    restore_dir = payload_root / "OriginalMobileFurnitureBehaviorFmaps"
    enabled_dir.mkdir(parents=True, exist_ok=True)
    restore_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for filename in MOBILE_FURNITURE_BEHAVIOR_FMAP_FILES:
        source = MOBILE_FURNITURE_BEHAVIOR_PC_FMAP_DIR / filename
        if not source.is_file():
            raise ValueError(f"Missing mobile furniture behavior map: {source}")
        target_rel = Path("Assets") / filename
        original = installed_sources.get(relative_posix(target_rel).lower())
        if original is None or not original.is_file():
            original = base_payload / target_rel
        if not original.is_file():
            raise ValueError(
                f"Base payload is missing sanitized mobile furniture map: {original}"
            )
        payload_source = enabled_dir / filename
        payload_restore = restore_dir / filename
        shutil.copy2(source, payload_source)
        shutil.copy2(original, payload_restore)
        records.append({
            "file_path": relative_posix(target_rel),
            "source_path": relative_posix(payload_source.relative_to(bundle_dir)),
            "source_sha256": sha256_file(payload_source),
            "source_size": payload_source.stat().st_size,
            "expected_target_sha256": sha256_file(original),
            "expected_target_size": original.stat().st_size,
            "restore_source_path": relative_posix(payload_restore.relative_to(bundle_dir)),
            "restore_source_sha256": sha256_file(payload_restore),
            "restore_source_size": payload_restore.stat().st_size,
            "overwrite_existing": True,
            # A clean vanilla install has no mobile-furniture fmap. The base
            # mobile-furniture record creates the sanitized map earlier in the
            # same apply operation before this optional overlay replaces it.
            "allow_missing_target": True,
            "requires": ["core_executable", "mobile_furniture_behaviors"],
            "note": (
                "Optional implemented mobile-furniture EObject-only map. "
                "Disabling the setting restores the exact rendered-only map."
            ),
        })
    return records


def copy_optional_png_folder(source_dir: Path | None, target_dir: Path) -> None:
    if source_dir is None:
        return
    if not source_dir.is_dir():
        raise ValueError(f"Optional graphics directory does not exist: {source_dir}")
    target_dir.mkdir(parents=True, exist_ok=True)
    for source in sorted(source_dir.glob("*.png")):
        if source.is_file():
            shutil.copy2(source, target_dir / source.name)


def invisible_upgrades_asset_patches(
    bundle_dir: Path,
    invisible_source_dir: Path | None = None,
    original_source_dir: Path | None = None,
) -> list[dict[str, Any]]:
    payload_root = bundle_dir / "payload"
    payload_invisible_dir = payload_root / INVISIBLE_UPGRADES_SOURCE_DIR
    payload_original_dir = payload_root / ORIGINAL_UPGRADES_SOURCE_DIR
    if invisible_source_dir is None:
        bundled_invisible = OPTIONAL_PATCH_ASSET_DIR / "invisible_workspace_upgrades" / "invisible images"
        if bundled_invisible.is_dir():
            invisible_source_dir = bundled_invisible
    if original_source_dir is None:
        bundled_original = OPTIONAL_PATCH_ASSET_DIR / "invisible_workspace_upgrades" / "original images"
        if bundled_original.is_dir():
            original_source_dir = bundled_original
    copy_optional_png_folder(invisible_source_dir, payload_invisible_dir)
    copy_optional_png_folder(original_source_dir, payload_original_dir)

    if not payload_invisible_dir.is_dir():
        return []

    records: list[dict[str, Any]] = []
    for source in sorted(payload_invisible_dir.glob("*.png")):
        target_rel = Path("Images") / "Upgrades" / source.name
        record: dict[str, Any] = {
            "file_path": relative_posix(target_rel),
            "source_path": relative_posix(source.relative_to(bundle_dir)),
            "source_sha256": sha256_file(source),
            "source_size": source.stat().st_size,
            "overwrite_existing": True,
            "requires": ["invisible_upgrades_graphics"],
            "note": (
                "Optional Invisible Upgrades visual swap. Enable this setting to replace the matching "
                "Images/Upgrades graphic with the bundled invisible version; uncheck it and click "
                "Enable/Disable Patches to rebuild the modded folder with vanilla upgrade graphics."
            ),
        }
        original = payload_original_dir / source.name
        if original.is_file():
            record["restore_source_path"] = relative_posix(original.relative_to(bundle_dir))
            record["restore_source_sha256"] = sha256_file(original)
            record["restore_source_size"] = original.stat().st_size
        records.append(record)
    return records


def loose_optional_visual_target(source: Path) -> Path:
    name = source.name
    stem_lower = source.stem.lower()
    path_text = relative_posix(source).lower()
    if relative_posix(source).startswith(
        "2nd Bathroom Mobile-Style Renovations (AI-Generated Art Warning)/"
    ):
        return Path("Images") / "AIGeneratedBathroom2" / name
    if any(key in path_text for key in ("workshop", "kitchen", "office", "upgrade")):
        return Path("Images") / "Upgrades" / name
    if stem_lower.endswith("std") or "furniture" in path_text:
        return Path("Images") / "Furniture" / name
    return Path("Images") / name


def optional_visual_asset_patches(bundle_dir: Path) -> list[dict[str, Any]]:
    payload_root = bundle_dir / "payload"
    records: list[dict[str, Any]] = []

    for source in sorted((payload_root / OPTIONAL_MAP_SOURCE_DIR).glob("MapX*Y*.jpg")):
        if not source.is_file():
            continue
        target_rel = Path("Images") / source.name
        source_rel = source.relative_to(bundle_dir)
        records.append(
            {
                "file_path": relative_posix(target_rel),
                "source_path": relative_posix(source_rel),
                "source_sha256": sha256_file(source),
                "source_size": source.stat().st_size,
                "overwrite_existing": True,
                "requires": ["custom_lorsieab2_map_images"],
                "note": "Optional visual-only custom map image swap by Lorsieab2.",
            }
        )

    for spec in OPTIONAL_VISUAL_SWAP_SPECS:
        for source_text, target_text in spec["sources"]:
            source = payload_root / Path(source_text)
            if not source.is_file():
                continue
            records.append(
                {
                    "file_path": target_text,
                    "source_path": relative_posix(source.relative_to(bundle_dir)),
                    "source_sha256": sha256_file(source),
                    "source_size": source.stat().st_size,
                    "overwrite_existing": True,
                    "requires": [str(spec["setting"])],
                    "note": str(spec["note"]),
                }
            )
    optional_root = payload_root / "OptionalVisualMods"
    for source in sorted(optional_root.glob("*")):
        if not source.is_file() or source.suffix.lower() not in FULL_PAYLOAD_IMAGE_EXTENSIONS:
            continue
        target_rel = loose_optional_visual_target(source.relative_to(optional_root))
        setting = setting_for_asset(source.relative_to(payload_root))
        records.append(
            {
                "file_path": relative_posix(target_rel),
                "source_path": relative_posix(source.relative_to(bundle_dir)),
                "source_sha256": sha256_file(source),
                "source_size": source.stat().st_size,
                "overwrite_existing": True,
                "requires": asset_requires_for_setting(setting),
                "remove_when_disabled": (
                    setting in OUTPUT_ONLY_REMOVABLE_ASSET_SETTINGS
                    and target_rel.suffix.lower() != ".exe"
                ),
                "note": (
                    "Named optional visual swap."
                    if setting != "optional_visual_mod_graphics"
                    else (
                        "Loose OptionalVisualMods image swap. Furniture graphics target Images/Furniture; "
                        "future room-upgrade graphics target Images/Upgrades; other images target Images."
                    )
                ),
            }
        )
    for source in sorted((payload_root / INVISIBLE_TRANSPARENT_SOURCE_DIR).glob("Invisible*.png")):
        if not source.is_file():
            continue
        target_rel = Path("Images") / "Furniture" / source.name
        records.append(
            {
                "file_path": relative_posix(target_rel),
                "source_path": relative_posix(source.relative_to(bundle_dir)),
                "source_sha256": sha256_file(source),
                "source_size": source.stat().st_size,
                "overwrite_existing": True,
                "requires": [
                    "invisible_furniture_visible_graphics",
                    "invisible_furniture_transparent_graphics",
                ],
                "note": "Optional swap from visible Invisible Furniture graphics to fully transparent graphics.",
            }
        )
    return records


def copy_optional_patch_asset(
    source_rel: Path,
    payload_rel: Path,
    bundle_dir: Path,
) -> Path | None:
    source = OPTIONAL_PATCH_ASSET_DIR / source_rel
    if not source.is_file():
        return None
    target = bundle_dir / "payload" / payload_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return target


def optional_patch_asset_patches(bundle_dir: Path) -> list[dict[str, Any]]:
    payload_root = bundle_dir / "payload"
    records: list[dict[str, Any]] = []
    specs = [
        {
            "setting": "misc_graphics_fixes",
            "asset_source": Path("misc_graphics_fixes") / "superFridge_NW.png",
            "payload_rel": Path("OptionalVisualMods") / "Misc Graphics Fixes" / "superFridge_NW.png",
            "target_rel": Path("Images") / "Upgrades" / "superFridge_NW.png",
            "restore_rel": Path("Original Virtual Families 2 Assets") / "originalimages" / "Upgrades" / "superFridge_NW.png",
            "note": "Optional misc graphics fix: Super Fridge ice maker position.",
        },
        {
            "setting": "glowing_collectibles",
            "asset_source": Path("glowing_collectibles") / "collectables_small.png",
            "payload_rel": Path("OptionalVisualMods") / "Glowing Collectibles" / "collectables_small.png",
            "target_rel": Path("Images") / "collectables_small.png",
            "restore_rel": Path("Original Virtual Families 2 Assets") / "originalimages" / "collectables_small.png",
            "note": "Optional glowing collectibles visibility sheet.",
        },
    ]
    for spec in specs:
        source = copy_optional_patch_asset(spec["asset_source"], spec["payload_rel"], bundle_dir)
        if source is None:
            continue
        record: dict[str, Any] = {
            "file_path": relative_posix(spec["target_rel"]),
            "source_path": relative_posix(source.relative_to(bundle_dir)),
            "source_sha256": sha256_file(source),
            "source_size": source.stat().st_size,
            "overwrite_existing": True,
            "requires": [str(spec["setting"])],
            "note": str(spec["note"]),
        }
        restore = payload_root / spec["restore_rel"]
        if restore.is_file():
            record.update(
                {
                    "restore_source_path": relative_posix(restore.relative_to(bundle_dir)),
                    "restore_source_sha256": sha256_file(restore),
                    "restore_source_size": restore.stat().st_size,
                }
            )
        records.append(record)
    return records


def no_ai_icon_asset_patches(
    bundle_dir: Path,
    build_dir: Path,
    base_payload: Path,
) -> list[dict[str, Any]]:
    """Add the gated No AI Icons replacements with self-contained restores.

    The generated Cheat Upgrades icon records remain the normal active layer.
    Each replacement record uses a distinct requirement signature so the
    offline patcher can layer it over that normal icon when enabled.  A
    ``restore_requires`` gate keeps the restore path valid only while Cheat
    Upgrades is still enabled; if Cheat Upgrades is disabled at the same time,
    its normal remove records win and the replacement record is ignored.
    """

    payload_root = bundle_dir / "payload"
    sources = [
        NO_AI_ICON_SOURCE_DIR / NO_AI_ICON_REPLACEMENT_FILES.get(filename, filename)
        for filename in NO_AI_ICON_TARGETS
    ]
    missing = [path for path in sources if not path.is_file()]
    if missing:
        raise ValueError(
            "No AI Icons source set is incomplete; missing: "
            + ", ".join(str(path.relative_to(NO_AI_ICON_SOURCE_DIR)) for path in missing)
        )
    for source in sources:
        data = source.read_bytes()
        if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError(f"No AI Icons source is not a PNG: {source}")
        width, height = struct.unpack(">II", data[16:24])
        if (width, height) != (90, 90):
            raise ValueError(
                f"No AI Icons source must be 90x90: {source.name} is {width}x{height}"
            )

    records: list[dict[str, Any]] = []
    custom_root = payload_root / "OptionalVisualMods" / "No AI Icons"
    custom_root.mkdir(parents=True, exist_ok=True)
    for filename in NO_AI_ICON_TARGETS:
        source = NO_AI_ICON_SOURCE_DIR / NO_AI_ICON_REPLACEMENT_FILES.get(filename, filename)
        custom_target = custom_root / filename
        custom_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, custom_target)

        restore_target = payload_root / "Images" / filename
        if not restore_target.is_file():
            candidates = (
                build_dir / "Images" / filename,
                base_payload / "Images" / filename,
            )
            restore_source = next((candidate for candidate in candidates if candidate.is_file()), None)
            if restore_source is None:
                raise ValueError(
                    "No AI Icons requires the current Cheat Upgrades icon as a restore source: "
                    f"Images/{filename}"
                )
            restore_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(restore_source, restore_target)

        records.append(
            {
                "file_path": f"Images/{filename}",
                "source_path": relative_posix(custom_target.relative_to(bundle_dir)),
                "source_sha256": sha256_file(custom_target),
                "source_size": custom_target.stat().st_size,
                "restore_source_path": relative_posix(restore_target.relative_to(bundle_dir)),
                "restore_source_sha256": sha256_file(restore_target),
                "restore_source_size": restore_target.stat().st_size,
                "allow_missing_target": True,
                "overwrite_existing": True,
                "requires": ["core_executable", "cheat_upgrades", "no_ai_icons"],
                "restore_requires": ["core_executable", "cheat_upgrades"],
                "note": (
                    "No AI Icons replacement for a late Special Upgrade; disabling this setting "
                    "restores the current Cheat Upgrades icon."
                ),
            }
        )
    return records


CLEAN_INSTALL_RESTORE_DIR = Path("payload") / "Original Virtual Families 2 Assets" / "Clean Install"


def assign_reconfigure_undo_sources(
    bundle_dir: Path,
    base_payload: Path,
    asset_patches: list[dict[str, Any]],
    *,
    strict: bool = True,
) -> dict[str, Any]:
    """Give every Images/Assets record a way back to what a fresh apply leaves.

    An Enable/Disable run on an existing modded folder has no vanilla folder to
    copy from, so unticking a setting can only undo files whose records say
    how. A fresh apply with the setting off leaves the clean-install bytes at a
    path the base game has, and nothing at a path it does not. So:

    - a record writing over a clean-install file restores that file, shipped
      in the bundle from the base payload after checking it against the clean
      index (a record whose bytes ARE the clean file needs nothing);
    - a record writing a file the clean install does not have is removed.

    Records gated by restore_requires are a deliberate layer (No AI Icons over
    Cheat Upgrades) and are left alone, as are restores on paths the clean
    install does not have (the Mobile Furniture Behaviors maps choose their
    own). On a clean-install path, a declared removal (Holiday Ornaments'
    collectables_small.png, which would delete a base-game image) or a restore
    to bytes that are not the clean file (Invisible Upgrades' Blender_NW and
    juicer_NE) becomes a restore of the clean file. Paths outside Images/ and
    Assets/ are not in the clean index and are not touched.

    A release bundle (strict) refuses to export when the base payload cannot
    supply a clean original; a development export lists those paths in the
    summary instead, and a reconfigure then leaves them as they are, or uses
    the record's own restore where it has one (an art pack's own originals).
    """
    index = {key.casefold(): (key, entry) for key, entry in clean_base_game_index().items()}
    if not index:
        # Without the clean index no record can be classified, so every
        # Images/Assets record would ship with no way back. A release must not.
        if strict:
            raise ValueError(
                f"Cannot assign reconfigure undo sources: the clean-install index {CLEAN_BASE_GAME_ASSETS} "
                "is missing or empty."
            )
        return {"restores_added": 0, "restores_corrected": 0, "removals_added": 0, "restore_unavailable": []}
    restores_added = restores_corrected = removals_added = 0
    restore_unavailable: list[str] = []
    for record in asset_patches:
        target = str(record.get("output_file_path") or record.get("file_path") or "").replace("\\", "/")
        if target.lower().endswith(".exe") or not target.casefold().startswith(("images/", "assets/")):
            continue
        if record.get("restore_requires"):
            continue
        clean = index.get(target.casefold())
        existing_restore = str(record.get("restore_source_sha256") or "").lower()
        if record.get("restore_source_path") and (
            clean is None or existing_restore == str(clean[1]["sha256"]).lower()
        ):
            continue
        if clean is None:
            if not record.get("remove_when_disabled"):
                record["remove_when_disabled"] = True
                removals_added += 1
            continue
        clean_rel, clean_entry = clean
        record["remove_when_disabled"] = False
        clean_sha = str(clean_entry["sha256"]).lower()
        # An unconditional restore on a clean-install path that is NOT the
        # clean file (Invisible Upgrades' Blender_NW/juicer_NE "originals")
        # leaves bytes a fresh apply never would, so it is replaced.
        correcting = bool(record.get("restore_source_path"))
        if not correcting and str(record.get("source_sha256", "")).lower() == clean_sha:
            continue
        original = base_payload / clean_rel
        if not original.is_file() or sha256_file(original) != clean_sha:
            if strict:
                raise ValueError(
                    f"Cannot ship the clean-install original of {clean_rel} as a restore source: "
                    f"{original} is missing or does not match the clean index."
                )
            restore_unavailable.append(clean_rel)
            continue
        restore_rel = CLEAN_INSTALL_RESTORE_DIR / clean_rel
        restore_target = bundle_dir / restore_rel
        if not restore_target.is_file():
            restore_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, restore_target)
        record["restore_source_path"] = relative_posix(restore_rel)
        record["restore_source_sha256"] = clean_sha
        record["restore_source_size"] = int(clean_entry["size"])
        if correcting:
            restores_corrected += 1
        else:
            restores_added += 1
    return {
        "restores_added": restores_added,
        "restores_corrected": restores_corrected,
        "removals_added": removals_added,
        "restore_unavailable": sorted(restore_unavailable),
    }


def validate_bundle_asset_sources(bundle_dir: Path, asset_patches: list[dict[str, Any]]) -> None:
    bundle_root = bundle_dir.resolve()
    for index, record in enumerate(asset_patches):
        for key in ("source_path", "restore_source_path"):
            rel_text = record.get(key)
            if not rel_text:
                continue
            rel_path = Path(str(rel_text))
            if rel_path.is_absolute():
                raise ValueError(f"asset patch #{index} {key} must be bundle-relative, got {rel_text!r}")
            resolved = (bundle_root / rel_path).resolve()
            if resolved != bundle_root and bundle_root not in resolved.parents:
                raise ValueError(f"asset patch #{index} {key} escapes the patcher bundle: {rel_text!r}")
            if not resolved.is_file():
                raise FileNotFoundError(f"asset patch #{index} {key} does not exist in the patcher bundle: {rel_text!r}")
            sha_key = "restore_source_sha256" if key == "restore_source_path" else "source_sha256"
            size_key = "restore_source_size" if key == "restore_source_path" else "source_size"
            expected_sha = record.get(sha_key)
            if expected_sha and sha256_file(resolved).lower() != str(expected_sha).lower():
                raise ValueError(f"asset patch #{index} {key} SHA-256 does not match {sha_key}")
            expected_size = record.get(size_key)
            if expected_size is not None and resolved.stat().st_size != int(expected_size):
                raise ValueError(f"asset patch #{index} {key} size does not match {size_key}")


def deduplicate_payload_files(
    bundle_dir: Path,
    asset_patches: list[dict[str, Any]],
) -> dict[str, int]:
    """Collapse byte-identical payload aliases without changing target records."""

    bundle_root = bundle_dir.resolve()
    payload_root = (bundle_root / "payload").resolve()
    if not payload_root.is_dir():
        return {
            "removed_file_count": 0,
            "removed_bytes": 0,
            "retained_file_count": 0,
            "retained_bytes": 0,
        }

    by_digest: dict[tuple[int, str], list[Path]] = {}
    for path in sorted(payload_root.rglob("*")):
        if not path.is_file():
            continue
        by_digest.setdefault((path.stat().st_size, sha256_file(path)), []).append(path)

    canonical_for: dict[Path, Path] = {}
    removed_file_count = 0
    removed_bytes = 0
    for paths in by_digest.values():
        if len(paths) < 2:
            continue
        # Prefer a normal runtime path over a source-only or restore folder;
        # the patcher reads the manifest path, so the canonical location is
        # an implementation detail and does not change the target file.
        canonical = min(
            paths,
            key=lambda path: (
                0 if path.parts[-2:-1] and path.parts[-2] in {"Images", "Assets"} else 1,
                1 if path.name.endswith(".ORIGINAL") else 0,
                len(path.parts),
                path.as_posix().lower(),
            ),
        )
        for path in paths:
            canonical_for[path.resolve()] = canonical.resolve()
        for duplicate in paths:
            if duplicate.resolve() == canonical.resolve():
                continue
            removed_file_count += 1
            removed_bytes += duplicate.stat().st_size

    if not canonical_for:
        files = [path for path in payload_root.rglob("*") if path.is_file()]
        return {
            "removed_file_count": 0,
            "removed_bytes": 0,
            "retained_file_count": len(files),
            "retained_bytes": sum(path.stat().st_size for path in files),
        }

    for record in asset_patches:
        for key in ("source_path", "restore_source_path"):
            rel_text = record.get(key)
            if not rel_text:
                continue
            resolved = (bundle_root / Path(str(rel_text))).resolve()
            canonical = canonical_for.get(resolved)
            if canonical is None:
                continue
            record[key] = relative_posix(canonical.relative_to(bundle_root))

    for duplicate, canonical in canonical_for.items():
        if duplicate == canonical:
            continue
        if duplicate.is_file():
            duplicate.unlink()

    for directory in sorted(
        (path for path in payload_root.rglob("*") if path.is_dir()),
        key=lambda path: len(path.parts),
        reverse=True,
    ):
        try:
            directory.rmdir()
        except OSError:
            pass

    retained = [path for path in payload_root.rglob("*") if path.is_file()]
    return {
        "removed_file_count": removed_file_count,
        "removed_bytes": removed_bytes,
        "retained_file_count": len(retained),
        "retained_bytes": sum(path.stat().st_size for path in retained),
    }


def prune_unreferenced_payload_files(
    bundle_dir: Path,
    asset_patches: list[dict[str, Any]],
) -> dict[str, int]:
    """Remove payload files that no manifest asset record can ever read."""

    bundle_root = bundle_dir.resolve()
    payload_root = (bundle_root / "payload").resolve()
    if not payload_root.is_dir():
        return {
            "removed_file_count": 0,
            "removed_bytes": 0,
            "retained_file_count": 0,
            "retained_bytes": 0,
        }

    referenced: set[Path] = set()
    for record in asset_patches:
        for key in ("source_path", "restore_source_path"):
            rel_text = record.get(key)
            if not rel_text:
                continue
            resolved = (bundle_root / Path(str(rel_text))).resolve()
            if resolved == payload_root or payload_root in resolved.parents:
                referenced.add(resolved)

    removed_file_count = 0
    removed_bytes = 0
    for path in sorted(payload_root.rglob("*")):
        if not path.is_file() or path.resolve() in referenced:
            continue
        removed_file_count += 1
        removed_bytes += path.stat().st_size
        path.unlink()

    directories = sorted(
        (path for path in payload_root.rglob("*") if path.is_dir()),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    for path in directories:
        try:
            path.rmdir()
        except OSError:
            pass

    retained_files = [path for path in payload_root.rglob("*") if path.is_file()]
    return {
        "removed_file_count": removed_file_count,
        "removed_bytes": removed_bytes,
        "retained_file_count": len(retained_files),
        "retained_bytes": sum(path.stat().st_size for path in retained_files),
    }


def modded_exe_output_name(build_label: str) -> str:
    label = re.sub(r"[^A-Za-z0-9_.-]+", "_", build_label).strip("._") or "Modded"
    if label.upper() == "B156":
        return "Virtual Families 2 - Modded.exe"
    return MODDED_EXE_OUTPUT_TEMPLATE.format(build_label=label)


def modded_output_folder_name(build_label: str) -> str:
    label = re.sub(r"[^A-Za-z0-9_.-]+", "_", build_label).strip("._") or "Modded"
    if label.upper() == "B156":
        return "Virtual Families 2 - Modded"
    return MODDED_OUTPUT_FOLDER_TEMPLATE.format(build_label=label)


def modded_save_folder_name(build_label: str) -> str:
    # the game's own rule (ldwGameState::MakePath): its file name cut at the FIRST dot
    return Path(modded_exe_output_name(build_label)).name.split(".", 1)[0]


def export_exe_replacement_payload(
    *,
    bundle_dir: Path,
    patched_exe: Path,
    vanilla_exe: Path | None,
    accepted_exes: list[Path] | None,
    target_exe_name: str,
    build_label: str,
    target_identity_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    require_vf2_pe32_x86(patched_exe, label="Patched executable payload")
    output_exe_name = modded_exe_output_name(build_label)
    payload_rel = Path("payload") / output_exe_name
    payload_target = bundle_dir / payload_rel
    payload_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(patched_exe, payload_target)
    record = {
        "file_path": target_exe_name,
        "output_file_path": output_exe_name,
        "source_path": relative_posix(payload_rel),
        "source_sha256": sha256_file(payload_target),
        "source_size": payload_target.stat().st_size,
        "overwrite_existing": True,
        "requires": ["core_executable"],
        "note": f"Create clearly named modded {build_label} executable after verifying the vanilla Virtual Families 2.exe.",
    }
    if target_identity_fields:
        record.update(target_identity_fields)
        if "expected_target_sha256" not in record:
            raise ValueError(
                "Target identity manifest must provide an exact executable SHA-256; "
                "PE structure metadata is supplemental only."
            )
    elif vanilla_exe is not None:
        pe_structures = accepted_vf2_pe_structures(vanilla_exe, accepted_exes)
        if pe_structures:
            record["expected_target_pe_structures"] = pe_structures
        record["expected_target_sha256"] = sha256_file(vanilla_exe)
        record["expected_target_size"] = vanilla_exe.stat().st_size
    else:
        raise ValueError("EXE replacement export requires --vanilla-exe or --target-identity-manifest.")
    return record


# Short names for the executable overlays' payload files. Spelled out ("... - Island Events + Cheat
# Upgrades + Holiday Ornaments + Mobile Room Renovations.exe") the longest was 104 characters, and inside
# the PATCHER_FILES_FOLDER that put the zip's longest entry at 179 characters: Windows' own Extract All
# (which adds the zip's name as one more folder) then fails past MAX_PATH in a folder as ordinary as
# OneDrive\Desktop\<a games folder>. The full feature list stays in each record's note and requires.
OVERLAY_PAYLOAD_ABBREVIATIONS = {
    "Island Events": "IE",
    "Cheat Upgrades": "CU",
    "Holiday Ornaments": "HO",
    "Behavior Patches": "BP",
    "Mobile Room Renovations": "MR",
    "Final All-Enabled Native": "All Enabled",
}


def overlay_payload_name(output_exe_name: str, label: str) -> str:
    """payload/ file name of the overlay LABEL: "<modded exe stem> - IE+CU+HO.exe"."""
    short = "+".join(OVERLAY_PAYLOAD_ABBREVIATIONS.get(part, part) for part in label.split(" + "))
    return f"{Path(output_exe_name).stem} - {short}.exe"


def export_optional_exe_overlay_payload(
    *,
    bundle_dir: Path,
    source_exe: Path,
    target_exe_name: str,
    output_exe_name: str,
    setting_id: str | None = None,
    requires: list[str] | None = None,
    payload_name: str,
    note: str,
    target_identity_fields: dict[str, Any],
) -> dict[str, Any]:
    require_vf2_pe32_x86(source_exe, label="Optional executable overlay")
    payload_rel = Path("payload") / payload_name
    payload_target = bundle_dir / payload_rel
    payload_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_exe, payload_target)
    record = {
        "file_path": target_exe_name,
        "output_file_path": output_exe_name,
        "source_path": relative_posix(payload_rel),
        "source_sha256": sha256_file(payload_target),
        "source_size": payload_target.stat().st_size,
        "overwrite_existing": True,
        "requires": requires if requires is not None else ["core_executable", setting_id],
        "note": note,
    }
    record.update(target_identity_fields)
    return record


def native_core_settings_available(
    build_manifest_data: dict[str, Any],
    include_exe_replacement: bool,
) -> set[str]:
    """Return native-only settings proven by the linked build manifest.

    These settings do not create independent asset records.  Requiring the
    exact native manifest evidence keeps them visible for a real linked build
    without making a synthetic/core-only export appear to support features it
    does not contain.
    """
    if not include_exe_replacement:
        return set()

    available: set[str] = set()

    inventory = build_manifest_data.get("InventoryManager")
    pet_rows = inventory.get("pet_store_additions", []) if isinstance(inventory, dict) else []
    if isinstance(pet_rows, list):
        pet_names = {
            str(row.get("name", "")).strip().casefold()
            for row in pet_rows
            if isinstance(row, dict)
        }
        pet_ids = {
            str(row.get("item_id", "")).strip().casefold()
            for row in pet_rows
            if isinstance(row, dict)
        }
        if {"turtle", "hamster"} <= pet_names or {"0x245", "0x247"} <= pet_ids:
            available.add("unused_pets")

    visible_upgrades = build_manifest_data.get("VisibleSpecialUpgrades")
    upgrade_rows = (
        visible_upgrades.get("added_items", [])
        if isinstance(visible_upgrades, dict)
        else []
    )
    if isinstance(upgrade_rows, list):
        upgrade_ids = {
            str(row.get("item_id", "")).strip().casefold()
            for row in upgrade_rows
            if isinstance(row, dict)
        }
        if {"0x117", "0x118", "0x119", "0x11a"} <= upgrade_ids:
            available.add("mobile_purchases")

    string_manager = build_manifest_data.get("theStringManager")
    string_rows = (
        string_manager.get("updated_existing_strings", [])
        if isinstance(string_manager, dict)
        else []
    )
    required_text_fixes = {
        ("{name} sees pet", "{name} sees their adorable pet."),
        ("Cooking like mommy", "Cooking like a grownup"),
        ("Driving like daddy", "Driving like a grownup"),
        ("Not feeling fresh", "Not feeling clean"),
    }
    if isinstance(string_rows, list):
        text_fixes = {
            (str(row.get("old", "")), str(row.get("new", "")))
            for row in string_rows
            if isinstance(row, dict)
        }
        if required_text_fixes <= text_fixes:
            available.add("text_fixes")

    return available


def default_settings(
    include_byte_patches: bool,
    include_exe_replacement: bool,
    available_settings: set[str] | None = None,
) -> list[dict[str, Any]]:
    held = held_setting_ids()    # Skin Tones, held for the next release (owner, 2026-11-28): no row in any bundle
    settings = [dict(row) for row in SETTINGS
                if (include_exe_replacement or row["id"] != "core_executable") and row["id"] not in held]
    for row in settings:
        readiness = SETTING_READINESS.get(row["id"])
        if readiness:
            row["readiness"] = dict(readiness)
    if available_settings is not None:
        settings = [
            row
            for row in settings
            if row["id"] not in SOURCE_BACKED_OPTIONAL_SETTINGS or row["id"] in available_settings
        ]
    if include_byte_patches:
        settings.insert(
            0,
            {
                "id": "core_native_patch",
                "label": "Apply core native code/table patches",
                "description": "Applies byte records generated by diffing the vanilla EXE against the patched build EXE.",
                "default": True,
                "category": "main",
            },
        )
    settings.append(
        {
            "id": "core_assets",
            "label": "Copy required support files and uncategorized generated assets",
            "description": "Copies generated Images/Assets payloads that are not tied to a narrower feature toggle. Source-only payload folders are read-only/copy-only and are not copied wholesale into the game.",
            "default": True,
            "category": "main",
        }
    )
    return settings


INFORMATIONAL_NATIVE_NOTE = (
    " Built into the patched game executable: it cannot be switched off separately and is "
    "present whenever Patch game executable is enabled."
)
INFORMATIONAL_EMPTY_NOTE = " No file in this build is controlled by this setting on its own, so it is always on."


def mark_informational_settings(
    settings: list[dict[str, Any]],
    records: list[dict[str, Any]],
    native_core_settings: set[str],
) -> list[dict[str, Any]]:
    """Mark settings that gate no record as ``informational``.

    B196 listed Text fixes, Add unused pets, Add visible mobile version
    purchases and the core-assets row as ordinary checkboxes. No record
    requires any of them -- the first three are compiled into all 32
    executables and core_assets had no files -- so unticking one changed
    nothing while the GUI reported it "disabled/restored to vanilla". They
    stay listed (the release verifier and the docs expect them), but as
    always-on rows whose description says why.
    """
    if not records:
        # A bundle without records (a settings-only or dry export) describes
        # no build; the patcher treats it the same way.
        return settings
    required = {
        setting
        for record in records
        for setting in (record.get("requires") or [])
    }
    marked: list[dict[str, Any]] = []
    for row in settings:
        row = dict(row)
        if row["id"] not in required and row["id"] not in PATCHER_FILE_SETTINGS:
            row["informational"] = True
            note = INFORMATIONAL_NATIVE_NOTE if row["id"] in native_core_settings else INFORMATIONAL_EMPTY_NOTE
            if note.strip() not in str(row.get("description", "")):
                row["description"] = (str(row.get("description", "")) + note).strip()
        marked.append(row)
    return marked


def apply_final_playtest_defaults(
    settings: list[dict[str, Any]],
    available_settings: set[str],
) -> list[dict[str, Any]]:
    """Enable only the certified working feature set for a final playtest.

    This operates on a manifest-local copy.  The global ``SETTINGS`` table
    remains unchanged, and No AI Icons plus unrelated visual options stay off.
    """
    declared = {row["id"] for row in settings}
    # Every feature that this profile turns on must exist.  An explicitly-off
    # optional setting may be absent when its assets were not exported; that is
    # already equivalent to keeping it disabled and must not block the bundle.
    unknown = FINAL_PLAYTEST_DEFAULT_ON_SETTINGS - declared
    if unknown:
        raise ValueError(
            "Final playtest profile references unknown setting IDs: "
            + ", ".join(sorted(unknown))
        )
    missing = FINAL_PLAYTEST_DEFAULT_ON_SETTINGS - available_settings
    if missing:
        raise ValueError(
            "Final playtest profile is missing required feature records: "
            + ", ".join(sorted(missing))
        )
    for row in settings:
        if row["id"] in FINAL_PLAYTEST_DEFAULT_ON_SETTINGS:
            row["default"] = True
        if row["id"] in FINAL_PLAYTEST_EXPLICITLY_DEFAULT_OFF_SETTINGS:
            row["default"] = False
    return settings


# The startup crash that "Add mobile furniture behaviors" triggers was fixed in
# source after B181 was published.  The warning below therefore describes B181
# and every earlier release, and must NOT be attached to a bundle built from
# repaired source -- otherwise a later build tells players a working, default-on
# feature is broken.  Keyed off the bundle's own build label so one settings
# table can serve both.
MOBILE_FURNITURE_CRASH_LAST_AFFECTED_BUILD = 181.0
MOBILE_FURNITURE_CRASH_WARNING = (
    'KNOWN ISSUE affecting every release published so far, B181 included -- fixed in source but not yet in a published release: with this setting enabled the game does not start, it closes a few seconds after launch before reaching play. Until a fixed release is published, turn this setting OFF; that is a complete workaround and leaves every other feature working. It is not new in any one release: it happens on B179, B180 and B181 alike. The cause was found and repaired, and a rebuilt game with the setting enabled starts and runs, checked against an unfixed build that still closes -- that fix reaches players in the next release.'
)


def build_label_is_crash_affected(build_label: str) -> bool:
    """True when a bundle labelled ``build_label`` predates the crash fix.

    An unrecognised or unnumbered label (``"Current"``, a local build) is
    treated as NOT affected: those are built from current source, which carries
    the fix.
    """

    match = re.search(r"\bB(\d+(?:\.\d+)?)\b", build_label or "", flags=re.IGNORECASE)
    if not match:
        return False
    return float(match.group(1)) <= MOBILE_FURNITURE_CRASH_LAST_AFFECTED_BUILD


def refuse_to_drop_overlay_settings(
    available_settings: set[str],
    overlay_settings: set[str],
    allow_missing: bool,
    is_release: bool,
) -> None:
    """Refuse to package a bundle that silently lost its overlay features.

    This is the B183 defect. Every executable-overlay setting is in
    SOURCE_BACKED_OPTIONAL_SETTINGS, so default_settings() removes any that is
    not in available_settings -- and available_settings is derived from the
    asset rows that survived the overlay filter above. An export invoked
    without the per-feature overlay arguments therefore produces a smaller
    patcher and reports success: B183 shipped 23 settings where B181 shipped
    35, dropping behavior_patches, cheat_upgrades, island_events,
    mobile_renovations and holiday_ornaments_collection among them, and
    nothing anywhere noticed until a person opened the archive.

    apply_final_playtest_defaults() already refuses on exactly this condition,
    but only for --final-playtest-all-enabled. Ordinary patcher bundles -- the
    ones players actually download -- had no such check.

    Deliberately building without an overlay stays possible, but it is now an
    explicit argument rather than a silent default.
    """
    missing = sorted(EXECUTABLE_OVERLAY_OPTIONAL_SETTINGS - available_settings)
    if not missing:
        return

    # SCOPED TO RELEASES, because intent is not inferable from the artifact.
    #
    # A bundle carrying three of five overlays is correct as a test fixture
    # and catastrophic as a release, and nothing in the output distinguishes
    # them. Two narrower scopings were tried and both were wrong:
    #
    #   "produced some overlays but not all" -- B183 produced NONE of the five
    #     optional overlays; its manifest requires only core_executable. That
    #     test would have let the exact defect through. Measured from the
    #     shipped archive, not assumed.
    #   "ships a replacement executable" -- still broke eleven legitimate
    #     partial exports in this repository's own suite, which build an exe
    #     with a deliberate subset of overlays.
    #
    # So the release path says so, and everything else keeps working.
    # docs/offline-patcher.md's partial workflows are unaffected.
    #
    # RESIDUAL, STATED RATHER THAN HIDDEN: a caller that invokes this module
    # DIRECTLY passes no flags, so is_release is False and this returns
    # without checking anything. That is the exact path B183 was produced by.
    #
    # Three attempts to close it in this function all failed, and the reason
    # is the same each time -- no property of the ARTIFACT distinguishes a
    # release from a deliberate partial export:
    #
    #   "produced some overlays but not all"  B183 produced NONE of the five,
    #                                         so the defect passes the test
    #   "ships a replacement executable"      eleven legitimate partial
    #                                         exports in this repo's own suite
    #                                         ship an exe with a subset
    #   "ships an exe and claims no subset"   those same eleven fixtures pass
    #                                         no flag either, and drop all
    #                                         five -- the B183 shape exactly
    #
    # Where the residual IS defended is the release gate, not here, and what
    # defends it is a MEASUREMENT OF THE ARTIFACT rather than any claim about
    # how the artifact was produced.
    #
    # work/gate_release_zip.py counts the settings a bundle offers and
    # quarantines it below EXPECTED_SETTING_COUNT (35). B183 offered 23, so it
    # fails that floor on the numbers alone -- no matter which script built
    # it, and no matter what flags were or were not passed.
    #
    # THE FLOOR IS WHERE A B183-SHAPED BUNDLE STOPS, AND THAT IS THE WHOLE
    # DEFENCE FOR THIS CASE. gate_release_zip.main() returns at the
    # short_of_expected() quarantine, so lost_settings() -- the check that
    # NAMES the twelve features B183 dropped -- never runs for an archive
    # this thin. Verified by execution, not by reading: a 23-setting archive
    # quarantines with "offers 23 settings; a complete release carries 35"
    # and lost_settings is never invoked. It guards a different case, an
    # archive that clears the floor but still drops something its
    # predecessor carried.
    #
    # So the operator sees a COUNT here, not a feature list. Saying otherwise
    # would send whoever hits this looking for names the run did not produce.
    #
    # NOT the identities file, which is a separate check and proves nothing
    # about provenance: work/export_release_variant_identities.py:129 writes
    # data/vf2/release-identities-<release>.json too, and the gate's own
    # error message at gate_release_zip.py:413 tells the reader to run that
    # standalone writer. Its presence therefore says a required artifact
    # exists, not that the wrapper produced the bundle.
    #
    # Closing it HERE would mean a release-intent signal the exporter can
    # verify rather than be told, and nothing in the artifact carries one.
    if not is_release:
        return

    if allow_missing:
        print(
            "WARNING: packaging without executable overlays for: "
            + ", ".join(missing)
            + " (--allow-missing-overlay-settings was given)"
        )
        return
    raise ValueError(
        "this bundle would silently drop "
        + str(len(missing))
        + " executable-overlay setting(s), so players would never see them: "
        + ", ".join(missing)
        + ".\n\nThey are dropped because the export produced no overlay .exe "
        "requiring them, which is what happens when the per-feature overlay "
        "arguments are omitted -- the B183 defect, which shipped 23 settings "
        "where B181 shipped 35.\n\nRe-run with the overlay executables for "
        "those settings. If a bundle genuinely without them is intended, pass "
        "--allow-missing-overlay-settings to say so explicitly."
    )


def apply_crash_warning_for_build(
    settings: list[dict[str, Any]], build_label: str
) -> list[dict[str, Any]]:
    """Prefix the mobile-furniture warning when the bundle predates the fix."""

    if not build_label_is_crash_affected(build_label):
        return settings
    for row in settings:
        if row.get("id") == "mobile_furniture_behaviors":
            row["description"] = MOBILE_FURNITURE_CRASH_WARNING + " " + row["description"]
    return settings


def infer_build_label(bundle_dir: Path, manifest_name: str | None = None) -> str:
    for text in (manifest_name or "", bundle_dir.name):
        match = re.search(r"\bB\d+(?:\.\d+)?\b", text, flags=re.IGNORECASE)
        if match:
            return match.group(0).upper()
    return "Current"


def copy_patcher_icon_assets(bundle_dir: Path) -> list[str]:
    copied = []
    source_dir = SOURCE_DIR / "assets"
    for name in (PATCHER_ICON_PNG, PATCHER_ICON_ICO):
        source = source_dir / name
        if source.is_file():
            shutil.copy2(source, bundle_dir / name)
            copied.append(name)
    return copied


TRANSLATIONS_SOURCE_DIR = SOURCE_DIR.parent / "translations"      # the repository's public translations/ folder
SHIPPED_TRANSLATIONS_DIR = ("translations", "vf2")                 # inside the Patcher Files folder
TRANSLATION_RECORD = "manifest.json"                             # in it: the files scanned clean
TRANSLATION_RECORD_GAME = "vf2"
TRANSLATION_RECORD_CLEAN = "clean"


class TranslationRecordError(ValueError):
    """The release is refused: translations/manifest.json is missing or unreadable, or a translation that would ship
    is not listed clean in it with exactly its bytes' SHA-256 (every such file is named)."""


TRANSLATION_REFUSAL = (
    "only translations that translations/manifest.json lists as clean, with a matching SHA-256, can ship; commit "
    "the manifest from translation-record.yml's translation-manifest download (or VT_API_KEY=<key> python -I "
    "scripts/translation_record.py; a file it leaves out must be removed) and export again"
)


def manifest_files(data) -> dict:
    """translations/manifest.json's {"<name>.tsv": entry} (read as JSON), as the Virtual Villagers Fun Patcher's
    manifest_files. Stricter: a manifest of any other shape refuses the export (TranslationRecordError) instead of
    listing nothing."""
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, dict):
        raise TranslationRecordError(
            f"translations/{TRANSLATION_RECORD} is not a manifest (no \"files\" object), so no translation can ship: "
            + TRANSLATION_REFUSAL
        )
    return files


def listed_clean(entry) -> bool:
    """A manifest entry scanned with the verdict "clean", and its SHA-256 recorded (the Virtual Villagers Fun
    Patcher's listed_clean). The export ships a translation only when this holds and sha256_matches its bytes."""
    return isinstance(entry, dict) and entry.get("verdict") == TRANSLATION_RECORD_CLEAN and bool(entry.get("sha256"))


def sha256_matches(data: bytes, listed: str) -> bool:
    """`data` is the file that was scanned: its SHA-256 is exactly the one the manifest lists. Stricter than the
    Virtual Villagers Fun Patcher's: the record writes lower case, so any other spelling is a mismatch."""
    return hashlib.sha256(data).hexdigest() == listed


def translation_record(folder: Path | None = None) -> dict:
    """translations/manifest.json's "files", written by scripts/translation_record.py
    (.github/workflows/translation-record.yml, on main after a merge) for every translations/*.tsv that
    passed the VirusTotal scan and the validator; a file VirusTotal flagged, or never scanned, is left out of it. The
    export is refused when it is missing or unreadable (TranslationRecordError), even with no translation to ship."""
    path = (TRANSLATIONS_SOURCE_DIR if folder is None else Path(folder)) / TRANSLATION_RECORD
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise TranslationRecordError(
            f"translations/{TRANSLATION_RECORD} could not be read ({error}), so no translation can ship: "
            + TRANSLATION_REFUSAL
        ) from None
    return manifest_files(data)


def translation_problem(name: str, data: bytes, entry) -> str:
    """Why a translation that is not a "(TEST)" one cannot ship, in the Virtual Villagers Fun Patcher's words (and the
    record's other fields: this game, not a test entry, a scan date), or "" when it can."""
    if entry is None:
        return f"translations/{name} (not listed)"
    if not listed_clean(entry):
        verdict = entry.get("verdict") if isinstance(entry, dict) else None
        return (f"translations/{name} (listed as {verdict!r}, not clean)" if verdict != TRANSLATION_RECORD_CLEAN
                else f"translations/{name} (listed clean with no SHA-256)")
    if entry.get("game") != TRANSLATION_RECORD_GAME:
        return f"translations/{name} (listed for the game {entry.get('game')!r}, not {TRANSLATION_RECORD_GAME!r})"
    if entry.get("test") is not False:
        return f"translations/{name} (listed as a TEST file)"
    if not isinstance(entry.get("scanned"), str) or not entry["scanned"].strip():
        return f"translations/{name} (listed clean with no scan date)"
    if not sha256_matches(data, entry["sha256"]):
        return f"translations/{name} (its SHA-256 is not the one listed)"
    return ""


def shipped_translation_files(folder: Path | None = None) -> list[Path]:
    """The accepted translations that go into a release: every .tsv directly in the repository's translations/ folder
    but a test file (its language or its credit starts with "(TEST)", or its name says so: never shipped, never an
    error). Each must read as a usable translation of this game and be listed clean in translations/manifest.json with
    exactly its SHA-256 (translation_problem); otherwise the whole export is refused (TranslationRecordError), naming
    every such file, as the Virtual Villagers Fun Patcher's release does. A missing or unreadable manifest refuses it
    too."""
    import vf2_translation_format as tfmt
    folder = TRANSLATIONS_SOURCE_DIR if folder is None else Path(folder)
    listed = translation_record(folder)
    shipped: list[Path] = []
    problems: list[str] = []
    for path in sorted((p for p in folder.glob("*.tsv") if p.is_file()), key=lambda p: p.name):
        if "(test)" in path.name.casefold() or path.name.casefold().startswith("test-"):
            continue
        data = path.read_bytes()
        parsed = tfmt.parse_bytes(data, tfmt.GAME)
        if not parsed.fatal and tfmt.is_test_file(parsed):
            continue
        if parsed.fatal or not tfmt.validate(parsed, None).usable:
            problems.append(f"translations/{path.name} (the translation format refuses it)")
            continue
        problem = translation_problem(path.name, data, listed.get(path.name))
        if problem:
            problems.append(problem)
        else:
            shipped.append(path)
    if problems:
        raise TranslationRecordError(TRANSLATION_REFUSAL + ": " + "; ".join(problems))
    return shipped


def write_bundle_runner_files(bundle_dir: Path, build_label: str, translations_dir: Path | None = None) -> list[str]:
    """Write the runners into BUNDLE_DIR, the unzipped folder's top level.

    Only what the player opens or reads sits at the top (the .bat launchers, the README and How to Use; the
    Transparency Log is written beside them by write_transparency_log). Everything else -- the scripts,
    manifest.json, payload/, the icons, the Family Tree backgrounds -- lives in PATCHER_FILES_FOLDER, and
    the .bat files run it from there by a path relative to their own folder (%~dp0). Returns the written
    paths relative to BUNDLE_DIR.
    """
    # The translations first: a missing or unreadable record, or any translation not listed clean in it, refuses the
    # export before anything is written.
    translations = shipped_translation_files(translations_dir)
    files_dir = bundle_dir / PATCHER_FILES_FOLDER
    files_dir.mkdir(parents=True, exist_ok=True)
    icon_files = copy_patcher_icon_assets(files_dir)
    shutil.copy2(SOURCE_DIR / "offline_vf2_patcher.py", files_dir / "offline_vf2_patcher.py")
    shutil.copy2(SOURCE_DIR / "offline_vf2_patcher_gui.py", files_dir / "offline_vf2_patcher_gui.py")
    for tool_name in GUI_TOOL_FILES:
        (files_dir / tool_name).parent.mkdir(parents=True, exist_ok=True)   # family_tree_backgrounds/...
        shutil.copy2(SOURCE_DIR / tool_name, files_dir / tool_name)
    translation_files: list[str] = []
    for source in translations:
        target = files_dir.joinpath(*SHIPPED_TRANSLATIONS_DIR, source.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        translation_files.append("/".join((*SHIPPED_TRANSLATIONS_DIR, source.name)))
    for name in GAME_WORD_LISTS:       # the patcher's own line wrapping without icu.dll (src/vf2_line_break.py)
        (files_dir / "word-lists").mkdir(exist_ok=True)
        shutil.copy2(WORD_LISTS_SOURCE / name, files_dir / "word-lists" / name)
        translation_files.append(f"word-lists/{name}")
    # HD Graphics' pre-made art (the owner, 2026-12-11: "PACKAGE and cache 4x art"): assets/hd_art/vf2/<k>x, as
    # "hd_art/<k>x" beside the patcher (offline_vf2_patcher.HD_ART_FOLDERS); none while the repository has none.
    # An export into an earlier one's folder (--force) starts its art again: packs and loose files never both.
    if (files_dir / "hd_art").is_dir():
        shutil.rmtree(files_dir / "hd_art")
    if HD_ART_PACKS is not None:
        import hd_art_pack
        for rel, source in hd_art_pack.release_files(HD_ART_SOURCE, HD_ART_PACKS).items():
            (files_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, files_dir / rel)
            translation_files.append(rel)
    for scale_dir in sorted(p for p in HD_ART_SOURCE.glob("*x")
                            if HD_ART_PACKS is None and (p / "listing.json").is_file()):
        for source in sorted(p for p in scale_dir.rglob("*") if p.is_file()):
            rel = source.relative_to(HD_ART_SOURCE.parent).as_posix()   # vf2/<k>x/... -> hd_art/<k>x/...
            rel = "hd_art/" + rel.split("/", 1)[1]
            target = files_dir.joinpath(*rel.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            translation_files.append(rel)
    shutil.copy2(SOURCE_DIR / "vf2_crash_capture.py", files_dir / "vf2_crash_capture.py")
    (files_dir / "crash-capture-manifest.template.json").write_text(
        json.dumps(
            {
                "schema": "vf2-crash-capture/v1",
                "executable": {"path": "", "size": 0, "sha256": ""},
                "capture": {
                    "dump": {"path": "crash.dmp", "size": 0, "sha256": ""},
                    "logs": [{"path": "ldwLog.txt", "size": 0, "sha256": ""}],
                },
            },
            indent=2,
        )
        + "\n",
        encoding="ascii",
    )
    apply_name = f"Apply_{build_label}_Patcher.bat"
    readme_name = f"README-{build_label}-PATCHER.txt"
    (bundle_dir / apply_name).write_text(
        f'''@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "FILES_DIR=%~dp0{PATCHER_FILES_FOLDER}\\"
if not exist "%FILES_DIR%manifest.json" (
  echo The "{PATCHER_FILES_FOLDER}" folder is missing from beside this file.
  echo Unzip the whole download again and keep that folder next to {apply_name}.
  pause
  exit /b 1
)
echo.
echo {PATCHER_DISPLAY_NAME} - {build_label}
echo This creates a separate modded game folder next to the vanilla folder.
echo Enter or drag the original "Virtual Families 2.exe" here.
set /p VF2_EXE=EXE path: 
set "VF2_EXE=%VF2_EXE:"=%"
if not exist "%VF2_EXE%" (
  echo File not found: "%VF2_EXE%"
  pause
  exit /b 1
)
rem Finds Python, and offers to install it when there is none (VF_PY: the command that runs it).
call "%FILES_DIR%find_python.bat" apply
if not defined VF_PY exit /b 1
%VF_PY% "%FILES_DIR%offline_vf2_patcher.py" apply --exe "%VF2_EXE%" --manifest "%FILES_DIR%manifest.json"
echo.
pause
''',
        encoding="ascii",
        newline="\r\n",
    )
    (bundle_dir / "Launch_GUI.bat").write_text(
        r'''@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "FILES_DIR=%~dp0''' + PATCHER_FILES_FOLDER + r'''\"
if not exist "%FILES_DIR%manifest.json" (
  echo The "''' + PATCHER_FILES_FOLDER + r'''" folder is missing from beside this file.
  echo Unzip the whole download again and keep that folder next to Launch_GUI.bat.
  pause
  exit /b 1
)
rem Finds Python, and offers to install it when there is none (VF_PY: the command that runs it).
call "%FILES_DIR%find_python.bat" gui
if not defined VF_PY exit /b 1
%VF_PY% "%FILES_DIR%offline_vf2_patcher_gui.py" "%FILES_DIR%manifest.json"
''',
        encoding="ascii",
        newline="\r\n",
    )
    (bundle_dir / "Uninstall_Python.bat").write_text(
        r'''@echo off
setlocal
rem Optional: uninstalls the Python and the add-on numpy that this patcher installed, asking about each. A Python or
rem numpy that you had before is left alone.
if not exist "%~dp0''' + PATCHER_FILES_FOLDER + r'''\find_python.bat" (
  echo The "''' + PATCHER_FILES_FOLDER + r'''" folder is missing from beside this file.
  echo Unzip the whole download again and keep that folder next to Uninstall_Python.bat.
  pause
  exit /b 1
)
echo Close the patcher before you go on.
call "%~dp0''' + PATCHER_FILES_FOLDER + r'''\find_python.bat" remove
''',
        encoding="ascii",
        newline="\r\n",
    )
    (bundle_dir / readme_name).write_text(
        f"""{PATCHER_DISPLAY_NAME} - {build_label}

{CREATOR_DISCLOSURE}

{PROJECT_CREATOR_MESSAGE}

{SAVE_COMPATIBILITY_NOTE}

Use {apply_name} and enter or drag the original Virtual Families 2.exe, or run
Launch_GUI.bat for the GUI. This package does not ship a prebuilt Windows
shortcut because .lnk targets are path-specific and can break after ZIP
extraction.

The patcher's own files (its scripts, manifest.json, the payload/ folder,
icons and Family Tree pictures) are in the "{PATCHER_FILES_FOLDER}"
folder beside this README. Keep that folder next to the .bat files; you never
need to open it.

Keep the unzipped folder fairly near the top of a drive (for example
C:\\Games or your Downloads folder): Windows cannot open files whose full path
is longer than 260 characters. The patcher refuses up front, with a message,
to make a modded game folder the game could not read.

The patcher validates that the selected folder is an official Virtual Families
2 install before it creates backups or writes any modded output. It then
refreshes or creates a clearly labeled modded game folder next to the vanilla
folder, writes a backup under the modded folder in .vf2_patch_backups, and
recreates the {build_label} beta support folder structure using only enabled
patch records.

Click Enable/Disable Patches after changing checkboxes. Unchecked patches are
restored by rebuilding the modded folder from the vanilla install and applying
only the checked patches. Payload files are read-only/copy-only during apply.
Each such rebuild first saves a complete copy of the old modded folder (about
230 MB), by default in a new timestamped folder under .vf2_patch_backups; if
you set the Backup folder field (or --backup-dir) to a folder that already
exists -- one picked with Browse always does -- each run writes a new
timestamped folder inside it; a path that does not exist yet is created and
used as given. The patcher never deletes these; delete older ones yourself,
from wherever they were written, to reclaim disk space, keeping the newest if
you may want to restore from it.

Dry Run / Validate Only validates that the patcher's working. It checks whether
the selected VF2 folder looks right, whether the EXE is the expected official
one, whether all patch data matches, and whether the needed payload files are
intact. It does not actually change or write files. If you do not choose a
custom log path, dry-run and pre-write failure logs are written next to
manifest.json, in the "{PATCHER_FILES_FOLDER}" folder, so the vanilla
game folder stays untouched.

B151 changelog
--------------
{chr(10).join(B151_CHANGELOG_LINES)}

B162 changelog
--------------
{chr(10).join(B162_CHANGELOG_LINES)}

B180 changelog
--------------
{chr(10).join(B180_CHANGELOG_LINES)}
""",
        encoding="ascii",
        newline="\r\n",
    )
    (bundle_dir / "How to Use.txt").write_text(
        f"""{PATCHER_DISPLAY_NAME} - How to Use
{'=' * (len(PATCHER_DISPLAY_NAME) + len(' - How to Use'))}

ELI5 version:
This patcher makes a separate modded copy of your official Virtual Families 2
folder. It checks that your original game folder looks correct before it
changes anything.

Check for updates:
{PATCHER_UPDATES_URL}

1. Download and install the official Virtual Families 2 PC version.

2. Unzip this patcher package. Somewhere near the top of a drive is best (for
   example C:\\Games or your Downloads folder): Windows cannot open files whose
   full path is longer than 260 characters.

3. Run:
   Launch_GUI.bat

   The BAT file is the supported launcher. It resolves files relative to the
   folder where you extracted this ZIP. The patcher's own files are in the
   "{PATCHER_FILES_FOLDER}" folder beside it; keep that folder
   next to the BAT files. You never need to open it.

   Python 3.9 or newer is needed. If this PC has none, the BAT file says so
   and offers to install it (it asks first). It also offers the optional
   add-on numpy, for a bigger picture preview on the Upscaling tab; the
   patcher works without it. To take out later what it installed, run
   Uninstall_Python.bat: it asks about Python and numpy separately, and
   leaves alone any that you had before.

4. The patcher should auto-load manifest.json (from that folder).

5. Select your vanilla Virtual Families 2 install folder. It should be the
   folder that contains Virtual Families 2.exe, Images, Sounds, Assets, and the
   required DLL files.

6. Review the optional patch checkboxes.

7. Optional but recommended: click Dry Run (Validate Only).
   Dry Run validates that the patcher's working. It does not actually
   change/write files.

8. Click Enable/Disable Patches. If you uncheck a patch later, click this
   button again to rebuild the modded folder from vanilla with that patch
   disabled.

9. The patcher creates or refreshes a separate modded folder next to your
   vanilla game folder. Your original game folder and original saves are left
   alone.

10. Run the clearly named modded EXE inside the new modded folder.

Tools tab:
The patcher window has two tabs. Patches is where you choose and apply patches.
Tools holds Back Up Saves and Restore Saves for your Virtual Families 2 families
(they live in Documents/LDW/<game folder name>), and a How to Use guide for
every button. Small ? buttons beside controls open the page for that control.
Back Up Saves copies the save folder, including the patcher's own files in
"Virtual Families 2 Patcher Data", into its Backups folder (the game is paused
for the copy if it is running). Game speed is set to Paused in the backup's
family saves (your own saves are unchanged), so a restored backup opens paused
and never catches up on the time since it was made. Restore Saves shows
exactly what will change, asks first, and backs up your current saves before
it restores anything.
Picture Studio draws your family members exactly as the game draws them and
saves them as PNG pictures with a clear background: everyone in a save (in the
house in any body frame and head turn, on the Details screen, on an event
screen or in the Family Tree, and the outfits in the tool tray), or family
members you make yourself from any head, outfit and age. The pictures come
from the game folder you pick; your saves and game folders are only read.

Crash capture QA only (optional):
The patcher never changes Windows Error Reporting settings or launches the
game. If a test build crashes, copy crash-capture-manifest.template.json (in
the "{PATCHER_FILES_FOLDER}" folder) to a new file and fill in the absolute path, byte size, and SHA-256 of the exact
modded EXE. Run vf2_crash_capture.py verify-exe first, then use its
emit-wer-plan command to generate separate reviewable setup and restore scripts.
They are inert until you choose to run them manually: run setup, reproduce and
capture the crash, and then run restore. After a crash,
record the dump/log sizes and hashes in the separate capture manifest, run
validate-bundle, and only then emit the IDA JSON. Never substitute manifest.json
for this exact-build crash manifest.

Existing saves:
{SAVE_COMPATIBILITY_NOTE}
The modded game uses its own save folder under Documents/LDW using the modded
EXE name. To play existing saves in the modded game, copy the contents of your
original Documents/LDW/Virtual Families 2 save folder into the modded save
folder shown after patching.

If no valid install is detected:
Make sure you selected the official Virtual Families 2 install folder, not a
partial folder or the patcher folder itself.

Have fun! -Lorsieab2 :)
""",
        encoding="ascii",
        newline="\r\n",
    )
    files = [
        *(
            f"{PATCHER_FILES_FOLDER}/{name}"
            for name in (
                "offline_vf2_patcher.py",
                "offline_vf2_patcher_gui.py",
                *GUI_TOOL_FILES,
                *translation_files,
                "vf2_crash_capture.py",
                "crash-capture-manifest.template.json",
                *icon_files,
            )
        ),
        apply_name,
        "Launch_GUI.bat",
        "Uninstall_Python.bat",
        readme_name,
        "How to Use.txt",
    ]
    return files


def clear_generated_runner_files(bundle_dir: Path) -> None:
    """Remove every generated runner from BUNDLE_DIR's top level and its PATCHER_FILES_FOLDER.

    The top level is cleared of the scripts too, so re-exporting over a bundle made with the old flat
    layout (B204 and earlier) leaves no stray copy beside the .bat files.
    """
    for directory in (bundle_dir, bundle_dir / PATCHER_FILES_FOLDER):
        _clear_generated_runner_files_in(directory)
        backgrounds = directory / "family_tree_backgrounds"
        if backgrounds.is_dir() and not any(backgrounds.iterdir()):
            backgrounds.rmdir()


def _clear_generated_runner_files_in(bundle_dir: Path) -> None:
    for pattern in (
        "Apply_*_Patcher.bat",
        "README-*-PATCHER.txt",
        "How to Use.txt",
        "Launch_GUI.bat",
        "Uninstall_Python.bat",
        STALE_PATCHER_SHORTCUT_NAME,
        STALE_PATCHER_SHORTCUT_STATUS_NAME,
        STALE_PATCHER_LAUNCHER_NAME,
        PATCHER_ICON_PNG,
        PATCHER_ICON_ICO,
        "vf2_patcher_launcher.cs",
        "patcher_launcher_build.json",
        "patch_dry_run_log.json",
        "patch_error_log.json",
        TRANSPARENCY_LOG_NAME,
        "offline_vf2_patcher.py",
        "offline_vf2_patcher_gui.py",
        *GUI_TOOL_FILES,
        "vf2_crash_capture.py",
        "crash-capture-manifest.template.json",
    ):
        for path in bundle_dir.glob(pattern):
            if path.is_file():
                path.unlink()
    shipped = bundle_dir.joinpath(*SHIPPED_TRANSLATIONS_DIR)       # translations/vf2/*.tsv, then the empty folders
    for path in shipped.glob("*.tsv") if shipped.is_dir() else ():
        path.unlink()
    for folder in (shipped, shipped.parent):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def write_transparency_log(bundle_dir: Path, manifest: dict[str, Any], files_dir: Path | None = None) -> str:
    """Write the Transparency Log at BUNDLE_DIR's top; FILES_DIR is where manifest.json and payload/ are."""
    summary = manifest.get("export_summary", {})
    source_build = manifest.get("source_build", {})
    settings = manifest.get("settings", [])
    payload_root = (files_dir or bundle_dir) / "payload"
    payload_files = sorted(path for path in payload_root.rglob("*") if path.is_file()) if payload_root.is_dir() else []
    payload_top_counts: dict[str, int] = {}
    for path in payload_files:
        rel = path.relative_to(payload_root)
        key = rel.parts[0] if len(rel.parts) > 1 else "(root files)"
        payload_top_counts[key] = payload_top_counts.get(key, 0) + 1
    lines = [
        f"{PATCHER_DISPLAY_NAME} Transparency Log",
        "=" * (len(PATCHER_DISPLAY_NAME) + len(" Transparency Log")),
        "",
        f"Manifest name: {manifest.get('name')}",
        f"Generated bundle folder: {bundle_dir.name}",
        f"Source build folder: {source_build.get('build_dir')}",
        f"Source build manifest: {source_build.get('build_manifest')}",
        f"Patched EXE source: {source_build.get('patched_exe')}",
        f"Official patcher release repo: {PATCHER_RELEASE_REPO_DISPLAY_NAME}",
        f"Release URL: {PATCHER_RELEASES_URL}",
        "",
        "Creation disclosure",
        "-------------------",
        PROJECT_CREATOR_MESSAGE,
        CREATOR_DISCLOSURE,
        "",
        "What this patcher does",
        "----------------------",
        "- Verifies the selected vanilla Virtual Families 2 folder by official install shape and accepts any executable in that folder matching a known VF2 PE layout.",
        "- Applies active patch records from manifest.json only when their required settings are enabled.",
        "- Writes per-record validation/apply progress to the GUI/console and to the JSON patch log.",
        "- Creates a separate clearly labeled modded output folder by default.",
        "- Rebuilds or refreshes recognized modded output folders from the vanilla install before applying checked records, so unchecked patches are removed on the next Enable/Disable Patches run.",
        "- Creates backups before writing changed files in the modded output folder.",
        "- Writes machine-readable success/failure logs.",
        f"- Only when a release's HD art comes in zips of its own: hd_art\\ready_cache.json in \"{PATCHER_FILES_FOLDER}\", each extracted file's size, modified time and SHA-256, so each file is hashed only once. Written by the ready check when you patch with HD Graphics 2x or 4x chosen; read only by the patcher. Deleting it is safe: it is made again.",
        "- Dry Run / Validate Only validates that the patcher's working: it checks the install, EXE, patch records, and payload hashes, then stops before creating backups, creating the modded output folder, or changing/writing files. Default dry-run and pre-write failure logs are written next to manifest.json, not into the vanilla game folder.",
        f"- Launch_GUI.bat starts the GUI with the manifest.json in the \"{PATCHER_FILES_FOLDER}\" folder beside it, found relative to the .bat file's own folder. Prebuilt .lnk shortcuts are not shipped because they are path-specific and can break after ZIP extraction.",
        f"- find_python.bat in \"{PATCHER_FILES_FOLDER}\" finds Python for the two .bat files at the top. Only after you answer Y, it runs winget install for Python 3.13 (from Windows' own package source) or pip install for numpy (from pypi.org, into the Python it found). An N for numpy writes \"numpy not wanted.txt\" beside it, so that you are not asked again; deleting that file is safe. What it installs, it writes down in %LOCALAPPDATA%\\Virtual Families Patchers (python.txt, numpy.txt). Uninstall_Python.bat uninstalls only that, with winget and pip, asking about each, and then deletes those files.",
        f"- The unzipped folder's top level holds only what the player opens or reads: the .bat launchers, the README, How to Use and this Transparency Log. The patcher's scripts, manifest.json, payload/, icons and pictures are in \"{PATCHER_FILES_FOLDER}\".",
        "- The patcher refuses, before writing anything, a modded output folder in which any game file's full path would exceed 259 characters, because the game cannot open such a file; its own reads and writes use Windows extended-length paths at every length.",
        "- The Tools tab's save tools (Back Up Saves, Restore Saves, Copy, Move and Delete Player Slot, Rename Family, Check and Repair Saves & Logs, Save Folder and the others) read, write, list, copy, move and delete every file in Windows' extended-length form, whatever its length, so a save folder or backup deeper than 260 characters still works without turning on long paths in Windows. The paths shown and logged stay the ordinary ones. Delete Player Slot hands its files to the Windows Recycle Bin by their ordinary paths; a file whose path is 260 characters or more cannot go there, so it is left where it is, never deleted for good, and listed in the message and the Run Log.",
        "- Payload files are read-only/copy-only during apply. The patcher reads payload sources and copies selected files into the separate modded output folder; it never writes back into payload/ during patching.",
        "- Provides a restore command for backups created by this patcher.",
        "",
        "What this patcher does not do",
        "-----------------------------",
        "- Does not inject code into a running game.",
        "- Does not edit process memory.",
        "- Does not use obfuscation, packers, or admin-only install locations.",
        "- Does not alter the original save folder unless the user manually copies saves.",
        "",
        "Sharp Full Screen Picture and HD Graphics (the Upscaling tab)",
        "-------------------------------------------------------------",
        f"- {TIME_CONTROLS_PATCHER_FOLDER}\\Sharp Picture.ini: only while Sharp Full Screen Picture (AI 4K Filter) is installed (its setting and Fix Vanilla Game Bugs on, {SHARP_PICTURE_DLL_NAME} beside it), the Upscaling tab's choice: section [Sharp Picture], Style=ai-4k or pixel-sharp, Stretch=1 (stretch) or 0 (black bars), Strength=0 to 100 (the AI 4K Filter's Strength, 50 by default) and, while HD Graphics is 2x or 4x, HDScale=2 or HDScale=4 (no HDScale line when HD Graphics is Disabled). Unticking the patch removes it.",
        f"- {TIME_CONTROLS_PATCHER_FOLDER}\\HD Art\\2x or \\4x (HD Graphics): only while that file holds HDScale=2 or 4 and the patcher has art for that scale, made again by every run from the patcher's own \"{PATCHER_FILES_FOLDER}\\hd_art\\<k>x\" (only read). It holds listing.json (the art's list, copied), index.txt (one line a picture, for the HD renderer in {SHARP_PICTURE_DLL_NAME}) and the art of each picture whose file in the patched folder is the one the art was made from (its SHA-256), the patcher's own pictures included: its PNG, copied once its SHA-256 is checked; for a big picture, its .dds (a BC3 copy made when the patcher was built, not at install) when the patcher has one; a picture shipped in parts, stitched and saved whole as one PNG; and a sheet too big to load whole, cut at install into tile files, <name>.tile<row>_<column>.png. A release holds the art as packs, \"hd_art\\<k>x.hdart\": the same pictures as lossless WebP, every pixel the same (a picture's SHA-256 is checked as it is unpacked), the sheets too big to load whole already cut, each written as a PNG with hdart_x64.dll or hdart_x86.dll, which only the patcher's own Python loads and the game never gets. A picture the patched folder does not have, or has changed, keeps the game's own art. Whatever the folder held before is removed first.",
        f"- HD Graphics Disabled, Sharp Full Screen Picture or Fix Vanilla Game Bugs unticked, or no art for that scale: the run removes {TIME_CONTROLS_PATCHER_FOLDER}\\HD Art\\2x and \\4x, then the HD Art folder when it is empty; changing the scale removes the other scale's folder. HD Art is not in the run's backup: every run makes it again.",
        "",
        "Payload folder",
        "--------------",
        f"- payload/ (inside \"{PATCHER_FILES_FOLDER}\") is the patch bundle's local stash of files that may be copied into the separate modded output folder.",
        "- The patcher does not apply payload/ blindly. Each copied file must be referenced by an active asset_patches record in manifest.json.",
        "- Before copying a payload file, the patcher verifies the file against that record's source_sha256 and source_size metadata.",
        "- This bundle keeps payload lean: changed Images files, .fmap files, OptionalVisualMods/, Original Virtual Families 2 Assets/, and OptionalSongMods/.",
        "- OptionalVisualMods/, Original Virtual Families 2 Assets/, and OptionalSongMods/ are source-only payload folders. They are not copied wholesale into the game.",
        "- Optional song mod records copy payload/OptionalSongMods/*.ogg to Sounds/*.ogg only when enabled; unchecking then clicking Enable/Disable Patches rebuilds the modded output with vanilla Sounds/*.ogg.",
        "- Optional visual records copy source graphics to runtime folders: furniture graphics to Images/Furniture, future Workshop/Kitchen/Office upgrade graphics to Images/Upgrades, and animation strips or other images to Images.",
        "- Feature-specific payloads for optional visual mods and Invisible Furniture are tied to their own settings, so unchecked settings leave those files unused and omitted from refreshed modded output folders.",
        "- Custom Couches and LDW Posters/Paintings payload files are tied to their own setting. Current native store-row support still comes from the full modded EXE payload until those native table edits are split into per-feature patch records.",
        f"- Payload file count in this bundle: {len(payload_files)}",
        f"- Duplicate payload files removed during export: {summary.get('payload_deduplication', {}).get('removed_file_count', 0)} ({summary.get('payload_deduplication', {}).get('removed_bytes', 0)} bytes)",
        f"- Unreachable payload files pruned during export: {summary.get('payload_pruning', {}).get('removed_file_count', 0)} ({summary.get('payload_pruning', {}).get('removed_bytes', 0)} bytes)",
        "- Every retained payload file is reachable through a manifest source_path or restore_source_path; every retained source is revalidated after pruning.",
        "",
        "Official install validation",
        "---------------------------",
        "- Before patching, the patcher validates the selected vanilla folder has the official LDW website install shape.",
        "- The selected folder path and executable name do not need to match any hardcoded local path; executable identity is matched by accepted VF2 PE layout.",
        "- Required top-level entries: " + ", ".join(OFFICIAL_INSTALL_TOP_LEVEL_ENTRIES),
        f"- Invalid-install popup text: {INVALID_INSTALL_MESSAGE.replace(chr(10), ' / ')}",
        "",
        "Payload files by top-level folder",
        "---------------------------------",
    ]
    if payload_top_counts:
        for key in sorted(payload_top_counts):
            lines.append(f"- {key}: {payload_top_counts[key]}")
    else:
        lines.append("- (payload folder not present when this log was written)")
    lines.extend([
        "",
        "Output and saves",
        "----------------",
        f"- Default modded output folder: {summary.get('modded_output_folder_name')}",
        f"- Modded EXE name: {summary.get('modded_exe_output_name')}",
        f"- {SAVE_COMPATIBILITY_NOTE}",
        "- Modded saves are expected under Documents/LDW/(name of modded Virtual Families 2 exe).",
        "- Existing Virtual Families 2 saves can be used by copying the contents of the original Documents/LDW/Virtual Families 2 save folder into the modded save folder.",
        "- Existing saves remain unaltered in the original save folder.",
        "",
        "Settings and defaults",
        "---------------------",
        "- Main Patches (green): core patches, mobile-exclusive furniture, Holiday furniture, and Holiday outfits.",
        "- Optional Patches (black): Holiday Ornaments, Island Events, Allow Older Pregnancies, Older Villager Mortality Curve, mobile furniture behaviors, No AI Icons, optional visual swaps, Invisible Furniture graphics modes, custom maps, LDW Posters/Paintings, and Colorful Couches.",
        "- Settings Evict is compiled into the core executable patch and is not an independent optional setting.",
        "",
        "B153 native feature gating",
        "--------------------------",
        "- The B153 package carries 16 executable overlays: core plus all 15 non-empty combinations of Island Events, Cheat Upgrades, Holiday Ornaments, and Behavior Patches.",
        "- The patcher selects exactly one matching overlay from the enabled-setting combination; disabling a native feature selects an executable built without that feature's patch functions.",
        "- Behavior variations, autonomous candidates, direct sink subroutines, and exact normal-praise label capture/restore require behavior_patches.",
        "- Cheat rows, price multipliers/reset, Trigger/Fix malfunction actions, Router offline/online changes, and reversible Maid/Gardener handling require cheat_upgrades. Anti-Spam Software and Rockhound Certificate retain an independent repurchase/removal route in every patched executable.",
        "- Dryer lint fire remains a stock random malfunction gated on Dryer object 0x48; native repair clears prop 0x21 and advances Handyman.",
        "- The six-page/72-item collection and Holiday-aware count require holiday_ornaments_collection. Brokerage 11% wording follows mobile_purchases.",
        "- Holiday Furniture goals 0x6D-0x7F use an exact-SHA .vf2goal post-asset byte enabled only with core_executable plus holiday_furniture.",
        "- Allow Older Pregnancies is an exact-SHA post-asset toggle of the dormant .vf2preg byte; age-50+ failed attempts skip the stock cooldown deadline write. The same byte permits the native Next Generation flow when the oldest active living non-departed villager reaches age 60 while still requiring a surviving child. Native StartNextGeneration and its 30-record MakeRoomInTree rollover remain unchanged. The setting does not add another executable overlay dimension.",
        "- Same-sex marriage support is linked behind the default-zero .vf2same byte. When enabled, only the post-spawn marriage candidate gender field is flipped; the proposal scene keeps native Accept, Reject, close, proposal-state, parent-storage, and selector behavior. Same-sex spouse drops use the native private-romantic-time sequence, TryToMakeBaby returns before pregnancy, and refusal/argument routes are not used for the established same-sex spouse pair.",
        "- Older Villager Mortality Curve is an exact-SHA post-asset toggle of the dormant .vf2mort byte; flag-off resumes the stock old-age block and it does not add another executable overlay dimension.",
        "- Fix Vanilla Game Bugs is an exact-SHA post-asset toggle of the dormant .vf2bugs byte (on by default): title Start Over confirms before restarting, Settings Pause Yes is idempotent, the invisible title Change Player hotspot is emptied, and the title refreshes its player name, Manage Games button and Play/Continue label on every visit, and (in executables with the Outfit Pictures loader) the byte also loads vf2outfits_b200.dll, which keeps each tool-tray outfit's own picture and starts vf2winrestore_b200.dll (no frozen picture after a maximized or full screen window comes back) and vf2fsmouse_b200.dll (the mouse in full screen and in windows bigger than the picture) and vf2mailhint_b200.dll (the e-mail hint names the person instead of showing \"{him/her}\"), and, with Full Names on the Details Screen also on, vf2details_b200.dll (the Details screen's name box no longer cuts a name just by showing it), with Add the Red Ball also on, vf2ball_b200.dll (the Flea Market lists the Ball), and, with Scrollable Item Slots also on, vf2slots_b200.dll (the seven item slots scroll through a list of 512 items kept in a file beside the save), with Furniture Layering also on, vf2layers_b200.dll (Page Up, Page Down, Home, End and Insert put the piece in the hand or selected in front of or behind the pieces it overlaps, kept in a file beside the save), and, with Free Placement also on, vf2freeplace_b200.dll (furniture goes down anywhere the family can still use it). Flag-off runs the stock instructions at every site and it does not add another executable overlay dimension.",
        "- F5 enables and toggles the native debugger overlay; Up/Down change pages, F6 selects Waypoint Editor, F7 selects Light Source Editor, and F4 exits an editor. B153 recognizes VF2's internal key codes as well as Win32/SDL fallbacks.",
    ]
    )
    for row in settings:
        if not isinstance(row, dict):
            continue
        default = "on" if row.get("default") else "off"
        lines.append(f"- {row.get('id')} [{default}]: {row.get('label')}")
        description = str(row.get("description", "")).strip()
        if description:
            lines.append(f"  {description}")
    if summary.get("byte_patch_count"):
        limitation = (
            "This bundle avoids a prebuilt modified game EXE payload by representing native/game-code changes as byte patch records. "
            "Complete per-feature native on/off behavior still requires splitting future native changes into narrower setting-gated byte/table records."
        )
    elif summary.get("exe_replacement"):
        limitation = (
            "This bundle uses verified modified EXE payloads for native/game-code changes. "
            "B153 isolates Island Events, Cheat Upgrades, Holiday Ornaments, and Behavior Patches with a complete 16-state executable overlay matrix; Holiday Furniture goals, Allow Older Pregnancies, and Older Villager Mortality use independent post-asset runtime bytes so they do not expand that matrix. Every B153 executable also contains the guarded F5 debugger route with validated internal key codes."
        )
    else:
        limitation = (
            "This bundle omits both a modded EXE payload and native byte patch records. "
            "Native/game-code changes require byte/table patch records before they can be applied by this no-EXE patcher shape."
        )
    lines.extend(
        [
            "",
            "Patch record counts",
            "-------------------",
            f"- Byte patch records: {summary.get('byte_patch_count')}",
            f"- Native patch source metadata records: {summary.get('native_patch_source_count')}",
            f"- Asset patch records: {summary.get('asset_patch_count')}",
            f"- Post-asset patch records: {summary.get('post_asset_patch_count')}",
            f"- Payload files: {summary.get('payload_file_count')}",
            "",
            "Asset counts by setting",
            "-----------------------",
        ]
    )
    counts = summary.get("asset_counts_by_setting", {})
    if isinstance(counts, dict) and counts:
        for key, value in counts.items():
            lines.append(f"- {key}: {value}")
    else:
        lines.append("- (none)")
    lines.extend(
        [
            "",
            "Implementation map",
            "------------------",
            "- offline_vf2_patcher.py: validates manifests, target files, byte patch records, asset payload records, backups, restore, progress, and logs.",
            "- offline_vf2_patcher_gui.py: Tkinter GUI wrapper that renders manifest settings, streams patch progress, and shows a completion popup.",
            "- export_offline_patch_bundle.py: source-side exporter that builds manifest.json, payload/, runner scripts, and this transparency log.",
            "- Launch_GUI.bat: readable batch launcher for the GUI. No compiled patcher launcher EXE is shipped in this bundle.",
            f"- {PATCHER_FILES_FOLDER}/: the patcher's scripts, manifest.json, payload/, icons and Family Tree pictures; the .bat files run them from here.",
            "",
            "GUI launcher",
            "------------",
            "- Launch_GUI.bat is the supported GUI launcher.",
            "- Prebuilt Launch GUI.lnk is intentionally omitted because Windows shortcuts are path-specific inside ZIP distributions.",
        ]
    )
    lines.extend(
        [
            "",
            "Changelog",
            "---------",
            "- B103: Adds separate Invisible Heart-Shaped Bed using Heart-Shaped Bed behavior/graphics lineage.",
            "- B103 patcher refresh: Adds per-record progress output and process_log success/error entries.",
            "- B103 patcher refresh: Adds separate modded output folder support and clearly named modded EXE output.",
            "- B103 patcher refresh: Adds default-off optional visual patches for custom map images, transparent menu/store bars, transparent Decor tab, visible invisible furniture, and transparent invisible furniture swaps.",
            "- B103 patcher refresh: Adds a GUI completion popup with enabled patches, altered files, output folder, save folder, and save-copy guidance.",
            "- B104 patcher refresh: Removes the compiled patcher launcher EXE; ships readable BAT launchers and an optional iconed GUI shortcut instead.",
            "- B105 patcher refresh: Removes the prebuilt Launch GUI.lnk shortcut because zipped shortcuts can point at a stale path after extraction.",
            "- B105 patcher refresh: Prefer native byte/table patch records over a full modded EXE payload so the ZIP does not contain a ready-made modified game executable.",
            "- B104 patcher refresh: Adds default-on unused Turtle/Hamster pet setting metadata.",
            "- B104 patcher refresh: Adds default-off OptionalSongMods support targeting Sounds/*.ogg.",
            "- B104 patcher refresh: Refreshes the modded output folder from vanilla on Enable/Disable Patches so unchecked patches are removed.",
            "- B110 patcher refresh: Adds default-on Behavior Patches and Text fixes settings.",
            "- B110 patcher refresh: Adds default-off Invisible Upgrades Graphics, bundling invisible upgrade PNGs into OptionalVisualMods/Invisible Upgrades and targeting Images/Upgrades.",
            "- B110 patcher refresh: Exposes Store Scroll Bar as a default-off optional setting; current native support still comes from the core modded executable payload.",
            "- B111 patcher refresh: Target-file and EXE replacement validation find any accepted VF2 PE-layout executable in the selected install folder, so the patcher does not require a hardcoded install path or exact EXE filename.",
            "- B111 patcher refresh: VF3 Furniture is split into its own default-off optional setting using the runtime stems SofaPlaid, CouchPlaid, CouchFlowers, CouchStriped, SofaStriped, and FloweredLoveseat.",
            "- B111 patcher refresh: Holiday Outfit Details-screen body files under Images/VillagerDetailBodies are bundled with the Holiday Outfits patch.",
            "- B111 patcher refresh: Generation-lock standalone icons are bundled under Images/GenerationLocks.",
            "- B112 patcher refresh: Generation-lock icons now come from explicit bundled lock_02.png through lock_30.png files; missing numbered frames fail export instead of being synthesized from a short strip.",
            "- B112 game build: Added mobile/Holiday/VF3 furniture records with original generation_lock 0 are deterministically shuffled into 3-item groups across generations 10-30; base-game furniture records are not part of that path.",
            "- B112 game build: VF3 TV animation strips use bundled nonblank runtime strips when external creator Sprite frames are absent, and validation rejects fully transparent strips.",
            "- B112 game build: Holiday Body animation graphics are not resized; runtime frame generation transparent-crops the source pixels and stores draw offsets for alignment.",
            "- B113 game build: Child Holiday Body rendering scales those stored draw offsets by the active child/adult draw scale in both the Details screen and main game, while still preserving supplied source pixels without resizing.",
            "- B114 patcher refresh: Invisible Furniture Base/Transparent Graphics are rebuilt only from files already inside the generated build. Invisible Full-Size Pool, Invisible Kiddie Pool, and Invisible Hammock Base Graphics use base-game donor art while Transparent Graphics use .pngORIGINAL backups generated from those donor image dimensions.",
            "- B114 game build: Main-world Holiday Body drawing treats the native draw parameters as scale followed by alpha, so child Holiday Outfit crop offsets use body scale on both axes. The Details-screen renderer was left unchanged.",
            "- B115 patcher refresh: Asset records marked up-to-date during validation are rechecked during apply. This prevents an output-folder refresh from deleting an already-up-to-date modded EXE and then skipping the EXE rewrite.",
            "- B116 game build: Behavior Patches enable child-only Playing quietly at the Kids Table through native behavior 0x130. Invisible Kids Table and Chairs keeps the base KidsTableAndChairsStd donor item/fmap route with no outside asset-folder dependency.",
            "- B117 game build: Spontaneous Playhouse stays child-only and is refreshed through native CNight::AIIsDayTime(), so the AI candidate is disabled at night.",
            "- B118 game build: Re-enabled the Settings Evict button by NOPing the two stock constructor skip branches in the existing theOptionsDialog Evict setup. The native confirmation dialog and CFamilyTree::EvictFamily handler are unchanged.",
            "- B119 game build: Settings Evict also inserts the missing ldwScene::AddControl call for the constructed Evict button, which B118 did not do.",
            "- B121 game build: Settings Evict warning text is explicitly line-broken so the stock dialog renderer keeps it inside the modal bounds.",
            "- B121 patcher refresh: Adds default-off Misc Graphics Fixes and Glowing Collectibles optional asset swaps, each with bundled vanilla restore sources.",
            "- B131 game build: Behavior Patches add grouped visible-label variants for native TV, web, video game, radio, reading, petting, mending, ironing, telescope, workout, career, shower/bath, coffee/tea, cocktail, pool, sandbox, toy train, playground, and snow-play routes. The wrappers preserve the original behavior plans and only change the displayed action text.",
            "- B131 patcher refresh: Cheat Upgrades adds Unlock all furniture under Special Upgrades. It toggles live furniture generation locks to 0 and restores the generated original-lock snapshot if bought again.",
            "- B131 patcher refresh: Adds an Experimental/Not Working Expand game map setting placeholder so the planned map expansion is documented but not presented as implemented.",
            "- B132 game build: Water Pressure Surge now sets north bathroom leak props 0x48, 0x49, and 0x4A when the second-bathroom renovation 0xE6 exists, and CVillager::NewBehavior routes those active props to the native north leak reactions.",
            "- B133 patcher refresh: Moves Settings Evict and Island Events into Optional Patches now that their button/event records are implemented; Experimental/Not Working remains for Holiday Ornaments, mobile furniture behaviors, Expand game map, and future unstable work.",
            "- B134 build/export refresh: FurnitureManager's generated itemInfo table is exported for helper objects so Cheat Upgrades can link the Unlock all furniture generation-lock toggle, and the Island Events helper template now emits valid C++ registrations for the optional overlay.",
            "- B135 patcher refresh: Source-only payload folders are copied whenever present, even when no normal asset diffs exist, so OptionalSongMods and Original Virtual Families 2 Assets/originalsounds restore files stay self-contained in the patcher ZIP.",
            "- B136 patcher refresh: Exact install-shape validation now tolerates top-level game EXE files separately from required folder/runtime entries, and generated manifests embed both known official VF2 PC PE layouts so older official install EXEs remain accepted without outside files.",
            "- B138 game build: Flea Market store rows now use the full native eligible sale pool from item IDs 0x1AD-0x2A8 by detouring GetCategoryItemCount/GetCategoryItem for category 3. The stock three-slot random cache is left untouched, and the helper keeps native locked-item, pet, and AvailableForSale filters.",
            "- B139 game build: Cheat Upgrades adds Reset Achievements under Special Upgrades. The row calls the stock CAchievement::Reset() routine and then saves the current game through the existing visible-special-upgrade apply path.",
            "- B142 game build: Holiday Ornaments opt-in removes stale outside-file dependencies, uses workspace-local/mobile-atlas art, and wires Mr. B/The Collector's sell branch to reset the Ornamentologist goal row 0x5F after stock ResetCollection() clears the collection table.",
            "- B142 patcher refresh: Holiday Ornaments can ship as a standalone experimental EXE overlay and as combined overlays with Island Events and Cheat Upgrades, so enabling multiple optional native patches no longer drops one overlay.",
            "- B143 game build: Flea Market Expansion now follows the expanded Clothing-section pattern. Category 0x0F returns the fixed 0x24-entry native gGoodiesList pool and reads gGoodiesList[index] directly instead of filtering through the rotating five-item cache.",
            "- B144 game build: Holiday Ornaments are now included in Mr. B/The Collector's CanFire offer and availability counts by adding base collectible 0x9E to the same CollectionCount passes used for the five stock collectible families.",
            "- B145 game build: Holiday Ornaments now extend CCollectionScene::HandleMouse's stock 60-item tooltip rarity lookup with three ornament buckets, preventing the appended page from reading uninitialized stack locals during click/tooltip handling.",
            "- B145 patcher refresh: The exporter can reuse target EXE validation metadata from a previous manifest through --target-identity-manifest, avoiding any dependency on a local vanilla EXE path when rebuilding a portable patcher package.",
            "- B146 game build: Holiday Ornaments now validate the workspace-local collectables_small.png yard sprite sheet against the stock ECarrying - 0x4F frame formula, ensuring ornament values 0x9E-0xA9 map to frames 79-90 in a portable 40x40 six-column sheet.",
            "- B146 patcher refresh: Rebuilt all core, Island Events, Cheat Upgrades, Holiday Ornaments, and combined EXE overlays from the B146 source state so the experimental Holiday Ornaments toggle carries the matching executable and asset payload.",
            "- B152 patcher refresh: Adds exact-SHA .vf2goal Holiday Furniture goal and .vf2preg Allow Older Pregnancies post-asset variants per selected executable payload, preserving the 16-state overlay matrix.",
            "- B147 game build: Holiday Ornaments now validate every bundled collectables_small.png variant that can become the runtime sheet, including the optional Glowing Collectibles replacement, and require nonblank ornament frames 79-90.",
            "- B148 game build: Holiday Ornaments now validate the native collection-state contract before packaging, proving the 0x9E-0xA9 family is covered by Count, SaveState, ResetCollection, page routing, pickup dispatch, observer registration, and Mr. B/The Collector's sell-all reset.",
            "- B149 game build: Holiday Ornaments now validate the collection page-count route, proving DrawScene uses _VF2CollectionPageCount(page) for page 5 while Activate keeps the five stock cached counters and this+0x2C hover field intact.",
            *B150_CHANGELOG_LINES,
            *B151_CHANGELOG_LINES,
            *B162_CHANGELOG_LINES,
            *B180_CHANGELOG_LINES,
            "- B153 game build: Restores the F5-gated native debugger and editor selectors in every executable layout. VF2 internal keys are F4=0x3FD, F5=0x3FE, F6=0x3FF, F7=0x400, Up=0x3EE, and Down=0x3EF.",
            "- B153 game build: Corrects debugger input-hook false fallthrough from JE +4 to JE +6, preventing the prior house-load access violation while keeping unhandled input on the stock route.",
            "- B153 validation: Rebuilds and validates all 16 feature combinations, including unique hashes, debugger hook/key maps, eight Holiday-positive/eight Holiday-negative layouts, reversible exact-SHA runtime toggles, the age-50+ pregnancy cooldown bypass, and the sigma-3/70%-cap mortality helper.",
            "- B154 game build: Allow Older Pregnancies now skips the failed-attempt cooldown when either parent is age 50+, while patch-off and both-under-50 couples retain the stock deadline write.",
            "- B154 game build: Older Villager Mortality preserves one effective bonus year per active food group (0-4), uses the sigma-3 age-75 birthday curve, and caps annual old-age hazard at 99.99% without a hard maximum age.",
            "- B154 game build: Adds Cheat Upgrade 0x12E, Complete all Achievements, through native SetComplete semantics; it and Complete all collections use the trophy icon.",
            "- B154 fixes: Restores the complete A Loan Returned description and corrects Light Source Editor + and - direction without changing other input.",
            "- B154 validation: All 177 tests pass; all 16 unique executable layouts pass debugger, Holiday-positive/negative, runtime-flag ABI, exact-SHA toggle, idempotence, and exact-disable restoration validation.",
            "- B155 game build: Changes only Older Villager Mortality: replaces the sigma-3 age-75 cliff with sex-averaged SSA 2022 annual death probabilities for effective ages 55-105, then a 50% yearly supercentenarian plateau. Active food groups still subtract 0-4 effective years; sickness and every other physiology path remain unchanged.",
            "- B155 validation: All 177 automated tests pass. All 16 unique executable layouts pass corrected B155 Holiday-positive/negative and dormant-runtime validation, including the exact embedded SSA hazard table, 50% tail, and reversible exact-SHA flag toggles.",
            "- B155.5 game build: Changes only Older Villager Mortality: retains the stock 55-plus-food-group threshold, uses a monotonic full-game calibrated millionth-resolution birthday roll, accelerates after effective age 110, never reaches certain old-age death, and imposes no hard maximum age.",
            "- B155.5 calibration: Uses 60 adults per full game. Constant 0-4 food-group cases place modal deaths at ages 72-76; reaching 110 takes about 4.279-2.289 games per success and reaching 122 takes about 2796.10-112.00 games per success.",
            "- B156 patcher refresh: Removes the active Experimental/Not Working section, drops the inactive Expand game map setting, and moves Allow Older Pregnancies, Older Villager Mortality Curve, and mobile furniture behaviors into Optional Patches.",
            "- B158 patcher refresh: Adds default-off No AI Icons, a Cheat Upgrades-dependent visual layer for the late Special Upgrade PNGs with hash-checked current-icon restores.",
            "- B160 merge: Carries the B159 catalog and 17-overlay package forward, and gives the explicit final-playtest overlay precedence so the Bathroom 1/Bathroom 2 curtain instance fix is used for the all-enabled profile.",
            "- B156 game build: Allow Older Pregnancies also exposes the native Next Generation flow at displayed age 60 for the oldest active living non-departed villager. Native eligibility remains first, a surviving child is required, native MakeRoomInTree rollover remains intact, and .vf2preg off returns the stock result.",
            "- B119 patcher refresh: The GUI stores the last vanilla install folder and modded output folder in patcher_local_settings.json beside the patcher.",
            "- B119 text fixes: Retargets existing string-table rows so Cooking like mommy becomes Cooking like a grownup and Driving like daddy becomes Driving like a grownup.",
            "- B119 patcher refresh: Supports a bundled Island Events EXE overlay that only applies when the optional Island Events setting is enabled.",
            "",
            "Known transparency limitation",
            "-----------------------------",
            limitation,
            "",
            "Have fun! -Lorsieab2 :)",
        ]
    )
    path = bundle_dir / TRANSPARENCY_LOG_NAME
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\r\n")
    return TRANSPARENCY_LOG_NAME


def build_manifest(args: argparse.Namespace) -> dict[str, Any]:
    build_dir = Path(args.build_dir).resolve()
    # out_dir is the unzipped folder's top level; bundle_dir is where manifest.json and payload/ go, which
    # with the runner scripts is the PATCHER_FILES_FOLDER inside it (see manifest_dir_for).
    out_dir = Path(args.out_dir).resolve()
    bundle_dir = manifest_dir_for(args)
    base_payload = Path(args.base_payload).resolve()
    build_label = infer_build_label(out_dir, args.name)
    manifest_in = Path(args.build_manifest).resolve() if args.build_manifest else build_dir / "patch-manifest.json"
    build_manifest_data = load_json(manifest_in) if manifest_in.is_file() else {}
    patched_exe = find_patched_exe(build_dir, args.patched_exe)
    island_events_exe = Path(args.island_events_exe).resolve() if args.island_events_exe else None
    cheat_upgrades_exe = Path(args.cheat_upgrades_exe).resolve() if args.cheat_upgrades_exe else None
    holiday_ornaments_exe = Path(args.holiday_ornaments_exe).resolve() if args.holiday_ornaments_exe else None
    behavior_patches_exe = Path(args.behavior_patches_exe).resolve() if args.behavior_patches_exe else None
    mobile_renovations_exe = Path(args.mobile_renovations_exe).resolve() if args.mobile_renovations_exe else None
    final_playtest_native_exe = (
        Path(args.final_playtest_native_exe).resolve()
        if args.final_playtest_native_exe
        else None
    )
    if getattr(args, "final_playtest_all_enabled", False):
        require_distinct_final_playtest_source(
            final_playtest_native_exe or patched_exe, patched_exe
        )
    ai_generated_bathroom2_dir = (
        Path(args.ai_generated_bathroom2_dir).resolve()
        if args.ai_generated_bathroom2_dir
        else None
    )
    cheat_upgrades_mobile_renovations_exe = (
        Path(args.cheat_upgrades_mobile_renovations_exe).resolve()
        if args.cheat_upgrades_mobile_renovations_exe
        else None
    )
    if cheat_upgrades_mobile_renovations_exe is not None and (
        cheat_upgrades_exe is None or mobile_renovations_exe is None
    ):
        raise ValueError(
            "--cheat-upgrades-mobile-renovations-exe requires both "
            "--cheat-upgrades-exe and --mobile-renovations-exe."
        )
    if (
        cheat_upgrades_exe is not None
        and mobile_renovations_exe is not None
        and cheat_upgrades_mobile_renovations_exe is None
        and not getattr(args, "native_overlays_include_mobile_renovations", False)
    ):
        raise ValueError(
            "Exporting both cheat_upgrades and mobile_renovations requires "
            "--cheat-upgrades-mobile-renovations-exe."
        )
    island_events_mobile_renovations_exe = (
        Path(args.island_events_mobile_renovations_exe).resolve()
        if args.island_events_mobile_renovations_exe
        else None
    )
    holiday_ornaments_mobile_renovations_exe = (
        Path(args.holiday_ornaments_mobile_renovations_exe).resolve()
        if args.holiday_ornaments_mobile_renovations_exe
        else None
    )
    behavior_patches_mobile_renovations_exe = (
        Path(args.behavior_patches_mobile_renovations_exe).resolve()
        if args.behavior_patches_mobile_renovations_exe
        else None
    )
    island_events_cheat_upgrades_mobile_renovations_exe = (
        Path(args.island_events_cheat_upgrades_mobile_renovations_exe).resolve()
        if args.island_events_cheat_upgrades_mobile_renovations_exe
        else None
    )
    island_events_holiday_ornaments_mobile_renovations_exe = (
        Path(args.island_events_holiday_ornaments_mobile_renovations_exe).resolve()
        if args.island_events_holiday_ornaments_mobile_renovations_exe
        else None
    )
    island_events_behavior_patches_mobile_renovations_exe = (
        Path(args.island_events_behavior_patches_mobile_renovations_exe).resolve()
        if args.island_events_behavior_patches_mobile_renovations_exe
        else None
    )
    cheat_upgrades_holiday_ornaments_mobile_renovations_exe = (
        Path(args.cheat_upgrades_holiday_ornaments_mobile_renovations_exe).resolve()
        if args.cheat_upgrades_holiday_ornaments_mobile_renovations_exe
        else None
    )
    cheat_upgrades_behavior_patches_mobile_renovations_exe = (
        Path(args.cheat_upgrades_behavior_patches_mobile_renovations_exe).resolve()
        if args.cheat_upgrades_behavior_patches_mobile_renovations_exe
        else None
    )
    holiday_ornaments_behavior_patches_mobile_renovations_exe = (
        Path(args.holiday_ornaments_behavior_patches_mobile_renovations_exe).resolve()
        if args.holiday_ornaments_behavior_patches_mobile_renovations_exe
        else None
    )
    island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe = (
        Path(args.island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe).resolve()
        if args.island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe
        else None
    )
    island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe = (
        Path(args.island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe).resolve()
        if args.island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe
        else None
    )
    island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe = (
        Path(args.island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe).resolve()
        if args.island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe
        else None
    )
    cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe = (
        Path(args.cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe).resolve()
        if args.cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe
        else None
    )
    island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe = (
        Path(args.island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe).resolve()
        if args.island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe
        else None
    )
    island_events_cheat_upgrades_exe = (
        Path(args.island_events_cheat_upgrades_exe).resolve()
        if args.island_events_cheat_upgrades_exe
        else None
    )
    island_events_holiday_ornaments_exe = (
        Path(args.island_events_holiday_ornaments_exe).resolve()
        if args.island_events_holiday_ornaments_exe
        else None
    )
    cheat_upgrades_holiday_ornaments_exe = (
        Path(args.cheat_upgrades_holiday_ornaments_exe).resolve()
        if args.cheat_upgrades_holiday_ornaments_exe
        else None
    )
    island_events_cheat_upgrades_holiday_ornaments_exe = (
        Path(args.island_events_cheat_upgrades_holiday_ornaments_exe).resolve()
        if args.island_events_cheat_upgrades_holiday_ornaments_exe
        else None
    )
    island_events_behavior_patches_exe = (
        Path(args.island_events_behavior_patches_exe).resolve()
        if args.island_events_behavior_patches_exe
        else None
    )
    cheat_upgrades_behavior_patches_exe = (
        Path(args.cheat_upgrades_behavior_patches_exe).resolve()
        if args.cheat_upgrades_behavior_patches_exe
        else None
    )
    holiday_ornaments_behavior_patches_exe = (
        Path(args.holiday_ornaments_behavior_patches_exe).resolve()
        if args.holiday_ornaments_behavior_patches_exe
        else None
    )
    island_events_cheat_upgrades_behavior_patches_exe = (
        Path(args.island_events_cheat_upgrades_behavior_patches_exe).resolve()
        if args.island_events_cheat_upgrades_behavior_patches_exe
        else None
    )
    island_events_holiday_ornaments_behavior_patches_exe = (
        Path(args.island_events_holiday_ornaments_behavior_patches_exe).resolve()
        if args.island_events_holiday_ornaments_behavior_patches_exe
        else None
    )
    cheat_upgrades_holiday_ornaments_behavior_patches_exe = (
        Path(args.cheat_upgrades_holiday_ornaments_behavior_patches_exe).resolve()
        if args.cheat_upgrades_holiday_ornaments_behavior_patches_exe
        else None
    )
    island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe = (
        Path(args.island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe).resolve()
        if args.island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe
        else None
    )
    vanilla_exe = Path(args.vanilla_exe).resolve() if args.vanilla_exe else None
    accepted_vanilla_exes = [Path(path).resolve() for path in args.accepted_vanilla_exe]
    for accepted_exe in accepted_vanilla_exes:
        if not accepted_exe.is_file():
            raise FileNotFoundError(f"Accepted vanilla EXE not found: {accepted_exe}")
    target_exe_name = args.target_exe_name or DEFAULT_EXE_NAME
    target_identity_record = None
    target_identity_fields = None
    if args.target_identity_manifest:
        target_identity_record, target_identity_fields = load_target_identity_from_manifest(
            Path(args.target_identity_manifest).resolve(),
            target_exe_name,
        )
    if args.include_exe_replacement and vanilla_exe is None and target_identity_record is None:
        raise ValueError("--include-exe-replacement requires --vanilla-exe or --target-identity-manifest.")

    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        raise FileExistsError(f"Output bundle directory is not empty: {out_dir}")
    translations_dir = Path(args.translations_dir).resolve() if getattr(args, "translations_dir", None) else None
    if args.include_patcher_scripts:
        shipped_translation_files(translations_dir)   # refused now, before the bundle folder, if any is not listed clean
    bundle_dir.mkdir(parents=True, exist_ok=True)
    if args.force:
        # Both places: a bundle made with the old flat layout has payload/ and manifest.json at the top.
        for directory in {out_dir, bundle_dir}:
            payload_dir = directory / "payload"
            if payload_dir.exists():
                shutil.rmtree(payload_dir)
            manifest_path = directory / "manifest.json"
            if manifest_path.exists():
                manifest_path.unlink()
        clear_generated_runner_files(out_dir)

    byte_patches: list[dict[str, Any]] = []
    native_status: dict[str, Any]
    target_files: list[dict[str, Any]] = []
    if vanilla_exe:
        target_files.append(
            target_file_record(
                vanilla_exe,
                target_exe_name,
                accepted_vanilla_exes,
                use_pe_structures=args.include_exe_replacement,
            )
        )
        if args.include_byte_patches:
            try:
                byte_patches = build_byte_patches(vanilla_exe, patched_exe, target_exe_name)
                native_status = native_patch_status(
                    "byte_diff_exported",
                    byte_patch_count=len(byte_patches),
                    vanilla_size=vanilla_exe.stat().st_size,
                    patched_size=patched_exe.stat().st_size,
                )
            except ValueError as exc:
                if args.strict_byte_patches:
                    raise
                native_status = native_patch_status(
                    "byte_diff_skipped",
                    reason=str(exc),
                    next_step="Extract native patch records from object/linker patch data instead of full EXE diff.",
                    vanilla_size=vanilla_exe.stat().st_size,
                    patched_size=patched_exe.stat().st_size,
                )
        else:
            native_status = native_patch_status(
                "not_requested",
                reason="Vanilla EXE metadata was exported, but --include-byte-patches was not set.",
                vanilla_size=vanilla_exe.stat().st_size,
                patched_size=patched_exe.stat().st_size,
            )
    elif target_identity_record:
        target_files.append(target_identity_record)
        native_status = native_patch_status(
            "target_identity_reused",
            reason=(
                "No --vanilla-exe was supplied; target EXE validation metadata "
                "was reused from --target-identity-manifest."
            ),
            patched_size=patched_exe.stat().st_size,
        )
    else:
        native_status = native_patch_status(
            "missing_vanilla_exe",
            reason="No --vanilla-exe was supplied, so target EXE metadata and byte patches were not exported.",
        )

    asset_patches = export_asset_payloads(
        build_dir,
        base_payload,
        bundle_dir,
        build_manifest_data,
        args.asset_mode,
        build_label,
    )
    if holiday_ornaments_exe is not None:
        holiday_asset_records = export_setting_overlay_asset_payloads(
            holiday_ornaments_exe.parent,
            base_payload,
            bundle_dir,
            "holiday_ornaments_collection",
            args.asset_mode,
            build_label,
        )
        append_unique_asset_records(asset_patches, holiday_asset_records)
    if mobile_renovations_exe is not None:
        renovation_asset_records = export_setting_overlay_asset_payloads(
            mobile_renovations_exe.parent,
            base_payload,
            bundle_dir,
            "mobile_renovations",
            args.asset_mode,
            build_label,
        )
        append_unique_asset_records(asset_patches, renovation_asset_records)
    if ai_generated_bathroom2_dir is not None:
        bathroom2_asset_records = export_setting_overlay_asset_payloads(
            ai_generated_bathroom2_dir,
            base_payload,
            bundle_dir,
            "ai_generated_bathroom2_renovations",
            args.asset_mode,
            build_label,
        )
        append_unique_asset_records(asset_patches, bathroom2_asset_records)
    generation_locks_source = Path(args.generation_locks_dir).resolve() if args.generation_locks_dir else None
    forced_lock_records = generation_lock_asset_patches(build_dir, bundle_dir, generation_locks_source)
    if forced_lock_records:
        forced_paths = {row["file_path"] for row in forced_lock_records}
        asset_patches = [row for row in asset_patches if row.get("file_path") not in forced_paths]
        asset_patches.extend(forced_lock_records)
    optional_song_source = Path(args.optional_song_mods_dir).resolve() if args.optional_song_mods_dir else (
        DEFAULT_OPTIONAL_SONG_MODS_SOURCE if DEFAULT_OPTIONAL_SONG_MODS_SOURCE.is_dir() else None
    )
    asset_patches.extend(optional_song_asset_patches(bundle_dir, base_payload, optional_song_source))
    asset_patches.extend(louder_pet_sound_asset_patches(bundle_dir, base_payload))
    mobile_sound_source = Path(args.mobile_sound_assets_dir).resolve() if args.mobile_sound_assets_dir else (
        MOBILE_SOUND_ASSET_SOURCE_DIR if MOBILE_SOUND_ASSET_SOURCE_DIR.is_dir() else None
    )
    if (
        args.include_exe_replacement
        and mobile_sound_source is not None
        and isinstance(build_manifest_data.get("MobileSoundAssets"), dict)
    ):
        asset_patches.extend(mobile_sound_asset_patches(bundle_dir, base_payload, mobile_sound_source))
    asset_patches.extend(
        mobile_furniture_behavior_asset_patches(bundle_dir, base_payload, asset_patches)
    )
    invisible_upgrades_source = Path(args.invisible_upgrades_dir).resolve() if args.invisible_upgrades_dir else None
    original_upgrades_source = Path(args.original_upgrades_dir).resolve() if args.original_upgrades_dir else None
    asset_patches.extend(optional_visual_asset_patches(bundle_dir))
    asset_patches.extend(optional_patch_asset_patches(bundle_dir))
    if args.include_exe_replacement:
        asset_patches.extend(time_controls_asset_patches(
            bundle_dir,
            Path(args.time_controls_dll).resolve() if getattr(args, "time_controls_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(up_to_28_children_asset_patches(
            bundle_dir,
            Path(args.up_to_28_children_dll).resolve() if getattr(args, "up_to_28_children_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(family_history_asset_patches(
            bundle_dir,
            Path(args.family_history_dll).resolve() if getattr(args, "family_history_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(family_statistics_asset_patches(
            bundle_dir,
            Path(args.family_statistics_dll).resolve() if getattr(args, "family_statistics_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(money_events_asset_patches(
            bundle_dir,
            Path(args.money_events_dll).resolve() if getattr(args, "money_events_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(last_names_asset_patches(
            bundle_dir,
            Path(args.last_names_dll).resolve() if getattr(args, "last_names_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(number_names_asset_patches(
            bundle_dir,
            Path(args.number_names_dll).resolve() if getattr(args, "number_names_dll", None) else None,
            build_manifest_data,
        ))
        if not skin_tones_held():    # held for the next release (owner, 2026-11-28): no DLL, ini or masks
            asset_patches.extend(skin_tones_asset_patches(
                bundle_dir,
                Path(args.skin_tones_dll).resolve() if getattr(args, "skin_tones_dll", None) else None,
                build_manifest_data,
            ))
        asset_patches.extend(outfit_pictures_asset_patches(
            bundle_dir,
            Path(args.outfit_pictures_dll).resolve() if getattr(args, "outfit_pictures_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(sdl_fixes_asset_patches(
            bundle_dir,
            Path(args.window_restore_dll).resolve() if getattr(args, "window_restore_dll", None) else None,
            Path(args.fullscreen_mouse_dll).resolve() if getattr(args, "fullscreen_mouse_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(sharp_picture_asset_patches(
            bundle_dir,
            Path(args.sharp_picture_dll).resolve() if getattr(args, "sharp_picture_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(scrollable_slots_asset_patches(
            bundle_dir,
            Path(args.scrollable_slots_dll).resolve() if getattr(args, "scrollable_slots_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(furniture_layering_asset_patches(
            bundle_dir,
            Path(args.furniture_layering_dll).resolve() if getattr(args, "furniture_layering_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(free_placement_asset_patches(
            bundle_dir,
            Path(args.free_placement_dll).resolve() if getattr(args, "free_placement_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(details_names_asset_patches(
            bundle_dir,
            Path(args.details_names_dll).resolve() if getattr(args, "details_names_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(custom_names_asset_patches(
            bundle_dir,
            Path(args.custom_names_dll).resolve() if getattr(args, "custom_names_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(custom_likes_asset_patches(
            bundle_dir,
            Path(args.custom_likes_dll).resolve() if getattr(args, "custom_likes_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(fraternal_twins_asset_patches(
            bundle_dir,
            Path(args.fraternal_twins_dll).resolve() if getattr(args, "fraternal_twins_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(mail_hint_asset_patches(
            bundle_dir,
            Path(args.mail_hint_dll).resolve() if getattr(args, "mail_hint_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(red_ball_asset_patches(
            bundle_dir,
            Path(args.red_ball_dll).resolve() if getattr(args, "red_ball_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(details_upgrades_asset_patches(
            bundle_dir,
            Path(args.details_upgrades_dll).resolve() if getattr(args, "details_upgrades_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(store_refresh_asset_patches(
            bundle_dir,
            Path(args.store_refresh_dll).resolve() if getattr(args, "store_refresh_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(story_asset_patches(
            bundle_dir,
            Path(args.story_dll).resolve() if getattr(args, "story_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(looks_asset_patches(
            bundle_dir,
            Path(args.gender_dll).resolve() if getattr(args, "gender_dll", None) else None,
            Path(args.original_looks_dll).resolve() if getattr(args, "original_looks_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(custom_events_asset_patches(
            bundle_dir,
            Path(args.custom_events_dll).resolve() if getattr(args, "custom_events_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(revive_asset_patches(
            bundle_dir,
            Path(args.revive_dll).resolve() if getattr(args, "revive_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(unicode_text_asset_patches(
            bundle_dir,
            Path(args.unicode_text_dll).resolve() if getattr(args, "unicode_text_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(clip_asset_patches(
            bundle_dir,
            Path(args.clip_dll).resolve() if getattr(args, "clip_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(game_log_asset_patches(
            bundle_dir,
            Path(args.game_log_dll).resolve() if getattr(args, "game_log_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(save_folder_asset_patches(
            bundle_dir,
            Path(args.save_folder_companion).resolve() if getattr(args, "save_folder_companion", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(title_box_asset_patches(
            bundle_dir,
            Path(args.title_box_dll).resolve() if getattr(args, "title_box_dll", None) else None,
            build_manifest_data,
        ))
        asset_patches.extend(translations_asset_patches(
            bundle_dir,
            Path(args.translations_dll).resolve() if getattr(args, "translations_dll", None) else None,
            build_manifest_data,
        ))
    # Invisible Workspace Upgrades is emitted AFTER the misc/optional visual
    # records on purpose. Records that share a target with distinct requires
    # are a layered override and the patcher applies them in manifest order,
    # so the LAST active record is what the player sees. Misc Graphics Fixes
    # also writes Images/Upgrades/superFridge_NW.png (the ice-maker fix);
    # emitted after the invisible set, as it was through B196, it won whenever
    # both default-on settings were ticked and left the Super Fridge visible
    # under Invisible Workspace Upgrades.
    asset_patches.extend(invisible_upgrades_asset_patches(bundle_dir, invisible_upgrades_source, original_upgrades_source))
    if args.include_exe_replacement and cheat_upgrades_exe is not None:
        icon_defaults_available = all(
            (
                (bundle_dir / "payload" / "Images" / filename).is_file()
                or (cheat_upgrades_exe.parent / "Images" / filename).is_file()
                or (base_payload / "Images" / filename).is_file()
            )
            for filename in NO_AI_ICON_TARGETS
        )
        if icon_defaults_available:
            asset_patches.extend(
                no_ai_icon_asset_patches(
                    bundle_dir,
                    cheat_upgrades_exe.parent,
                    base_payload,
                )
            )
    exe_replacement_record = None
    output_exe_name = modded_exe_output_name(build_label)
    executable_runtime_flag_sources: list[Path] = []
    if args.include_exe_replacement and (vanilla_exe is not None or target_identity_fields is not None):
        exe_replacement_record = export_exe_replacement_payload(
            bundle_dir=bundle_dir,
            patched_exe=patched_exe,
            vanilla_exe=vanilla_exe,
            accepted_exes=accepted_vanilla_exes,
            target_exe_name=target_exe_name,
            build_label=build_label,
            target_identity_fields=target_identity_fields,
        )
        asset_patches.insert(0, exe_replacement_record)
        executable_runtime_flag_sources.append(patched_exe)
        overlay_specs = [
            (
                island_events_exe,
                "Island Events",
                ["core_executable", "island_events"],
                "Optional Island Events executable overlay. Applied only when core_executable and island_events are enabled.",
            ),
            (
                cheat_upgrades_exe,
                "Cheat Upgrades",
                ["core_executable", "cheat_upgrades"],
                "Optional Cheat Upgrades executable overlay. Applied only when core_executable and cheat_upgrades are enabled.",
            ),
            (
                holiday_ornaments_exe,
                "Holiday Ornaments",
                ["core_executable", "holiday_ornaments_collection"],
                "Optional fully linked Holiday Ornaments executable overlay. Applied only when core_executable and holiday_ornaments_collection are enabled.",
            ),
            (
                behavior_patches_exe,
                "Behavior Patches",
                ["core_executable", "behavior_patches"],
                "Optional Behavior Patches executable overlay. Applied only when core_executable and behavior_patches are enabled.",
            ),
            (
                mobile_renovations_exe,
                "Mobile Room Renovations",
                ["core_executable", "mobile_renovations"],
                "Optional mobile room-renovation executable overlay. Applied only when core_executable and mobile_renovations are enabled.",
            ),
            (
                cheat_upgrades_mobile_renovations_exe,
                "Cheat Upgrades + Mobile Room Renovations",
                ["core_executable", "cheat_upgrades", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, and mobile_renovations are enabled.",
            ),
            (
                island_events_mobile_renovations_exe,
                "Island Events + Mobile Room Renovations",
                ["core_executable", "island_events", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, and mobile_renovations are enabled.",
            ),
            (
                holiday_ornaments_mobile_renovations_exe,
                "Holiday Ornaments + Mobile Room Renovations",
                ["core_executable", "holiday_ornaments_collection", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, holiday_ornaments_collection, and mobile_renovations are enabled.",
            ),
            (
                behavior_patches_mobile_renovations_exe,
                "Behavior Patches + Mobile Room Renovations",
                ["core_executable", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                island_events_cheat_upgrades_mobile_renovations_exe,
                "Island Events + Cheat Upgrades + Mobile Room Renovations",
                ["core_executable", "island_events", "cheat_upgrades", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, cheat_upgrades, and mobile_renovations are enabled.",
            ),
            (
                island_events_holiday_ornaments_mobile_renovations_exe,
                "Island Events + Holiday Ornaments + Mobile Room Renovations",
                ["core_executable", "island_events", "holiday_ornaments_collection", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, holiday_ornaments_collection, and mobile_renovations are enabled.",
            ),
            (
                island_events_behavior_patches_mobile_renovations_exe,
                "Island Events + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "island_events", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                cheat_upgrades_holiday_ornaments_mobile_renovations_exe,
                "Cheat Upgrades + Holiday Ornaments + Mobile Room Renovations",
                ["core_executable", "cheat_upgrades", "holiday_ornaments_collection", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, holiday_ornaments_collection, and mobile_renovations are enabled.",
            ),
            (
                cheat_upgrades_behavior_patches_mobile_renovations_exe,
                "Cheat Upgrades + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "cheat_upgrades", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                holiday_ornaments_behavior_patches_mobile_renovations_exe,
                "Holiday Ornaments + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "holiday_ornaments_collection", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, holiday_ornaments_collection, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe,
                "Island Events + Cheat Upgrades + Holiday Ornaments + Mobile Room Renovations",
                ["core_executable", "island_events", "cheat_upgrades", "holiday_ornaments_collection", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, cheat_upgrades, holiday_ornaments_collection, and mobile_renovations are enabled.",
            ),
            (
                island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe,
                "Island Events + Cheat Upgrades + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "island_events", "cheat_upgrades", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, cheat_upgrades, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe,
                "Island Events + Holiday Ornaments + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "island_events", "holiday_ornaments_collection", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, holiday_ornaments_collection, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe,
                "Cheat Upgrades + Holiday Ornaments + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "cheat_upgrades", "holiday_ornaments_collection", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, holiday_ornaments_collection, behavior_patches, and mobile_renovations are enabled.",
            ),
            (
                island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe,
                "Island Events + Cheat Upgrades + Holiday Ornaments + Behavior Patches + Mobile Room Renovations",
                ["core_executable", "island_events", "cheat_upgrades", "holiday_ornaments_collection", "behavior_patches", "mobile_renovations"],
                "Combined optional executable overlay for the final all-enabled set, expressed through the general overlay mechanism rather than --final-playtest-all-enabled. Applied only when every optional setting is enabled.",
            ),
            (
                island_events_cheat_upgrades_exe,
                "Island Events + Cheat Upgrades",
                ["core_executable", "island_events", "cheat_upgrades"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, and cheat_upgrades are enabled.",
            ),
            (
                island_events_holiday_ornaments_exe,
                "Island Events + Holiday Ornaments",
                ["core_executable", "island_events", "holiday_ornaments_collection"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, and holiday_ornaments_collection are enabled.",
            ),
            (
                cheat_upgrades_holiday_ornaments_exe,
                "Cheat Upgrades + Holiday Ornaments",
                ["core_executable", "cheat_upgrades", "holiday_ornaments_collection"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, and holiday_ornaments_collection are enabled.",
            ),
            (
                island_events_behavior_patches_exe,
                "Island Events + Behavior Patches",
                ["core_executable", "island_events", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, and behavior_patches are enabled.",
            ),
            (
                cheat_upgrades_behavior_patches_exe,
                "Cheat Upgrades + Behavior Patches",
                ["core_executable", "cheat_upgrades", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, and behavior_patches are enabled.",
            ),
            (
                holiday_ornaments_behavior_patches_exe,
                "Holiday Ornaments + Behavior Patches",
                ["core_executable", "holiday_ornaments_collection", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, holiday_ornaments_collection, and behavior_patches are enabled.",
            ),
            (
                island_events_cheat_upgrades_holiday_ornaments_exe,
                "Island Events + Cheat Upgrades + Holiday Ornaments",
                ["core_executable", "island_events", "cheat_upgrades", "holiday_ornaments_collection"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, cheat_upgrades, and holiday_ornaments_collection are enabled.",
            ),
            (
                island_events_cheat_upgrades_behavior_patches_exe,
                "Island Events + Cheat Upgrades + Behavior Patches",
                ["core_executable", "island_events", "cheat_upgrades", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, cheat_upgrades, and behavior_patches are enabled.",
            ),
            (
                island_events_holiday_ornaments_behavior_patches_exe,
                "Island Events + Holiday Ornaments + Behavior Patches",
                ["core_executable", "island_events", "holiday_ornaments_collection", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, holiday_ornaments_collection, and behavior_patches are enabled.",
            ),
            (
                cheat_upgrades_holiday_ornaments_behavior_patches_exe,
                "Cheat Upgrades + Holiday Ornaments + Behavior Patches",
                ["core_executable", "cheat_upgrades", "holiday_ornaments_collection", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, cheat_upgrades, holiday_ornaments_collection, and behavior_patches are enabled.",
            ),
            (
                island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe,
                "Island Events + Cheat Upgrades + Holiday Ornaments + Behavior Patches",
                ["core_executable", "island_events", "cheat_upgrades", "holiday_ornaments_collection", "behavior_patches"],
                "Combined optional executable overlay. Applied only when core_executable, island_events, cheat_upgrades, holiday_ornaments_collection, and behavior_patches are enabled.",
            ),
        ]
        if getattr(args, "native_overlays_include_mobile_renovations", False):
            overlay_specs = [
                (
                    source_exe,
                    label,
                    requires if "mobile_renovations" in requires else [*requires, "mobile_renovations"],
                    note + " This overlay was built with Mobile Room Renovations enabled.",
                )
                for source_exe, label, requires, note in overlay_specs
            ]
        # The patcher applies active records in manifest order. Keep overlays
        # ordered from least to most specific so the exact combination wins.
        overlay_specs.sort(key=lambda spec: len(spec[2]))
        if getattr(args, "final_playtest_all_enabled", False):
            # The final profile is intentionally one composed native image:
            # reuse the authenticated patched/sound-base EXE and expose it
            # under the exact all-five dependency signature.  General
            # profiles never receive this synthetic overlay.  The byte-identity
            # guard against silently reusing patched_exe runs earlier, before
            # any bundle output is written (see the top of build_manifest()).
            final_source = final_playtest_native_exe or patched_exe
            final_spec = (
                final_source,
                "Final All-Enabled Native",
                FINAL_PLAYTEST_NATIVE_REQUIRES,
                "Final-playtest composed native overlay; all certified working native features are active together.",
            )
            final_index = next(
                (
                    index
                    for index, (source_exe, _label, requires, _note) in enumerate(overlay_specs)
                    if source_exe is not None
                    and set(requires) == set(FINAL_PLAYTEST_NATIVE_REQUIRES)
                ),
                None,
            )
            if final_index is None:
                overlay_specs.append(final_spec)
            elif final_playtest_native_exe is not None:
                overlay_specs[final_index] = final_spec
        overlay_records = []
        overlay_target_identity = {
            key: value
            for key, value in exe_replacement_record.items()
            if key in {
                "expected_target_sha256",
                "expected_target_size",
                "expected_target_pe_structures",
            }
        }
        for source_exe, label, requires, note in overlay_specs:
            if source_exe is None:
                continue
            executable_runtime_flag_sources.append(source_exe)
            overlay_records.append(export_optional_exe_overlay_payload(
                bundle_dir=bundle_dir,
                source_exe=source_exe,
                target_exe_name=target_exe_name,
                output_exe_name=output_exe_name,
                requires=requires,
                payload_name=overlay_payload_name(output_exe_name, label),
                note=note,
                target_identity_fields=overlay_target_identity,
            ))
        asset_patches[1:1] = overlay_records
    overlay_settings = {
        setting
        for row in asset_patches
        if str(row.get("source_path", "")).lower().endswith(".exe")
        for setting in row.get("requires", [])
        if setting in EXECUTABLE_OVERLAY_OPTIONAL_SETTINGS
    }
    # The renderer/code for these features lives in their executable overlays.
    # Do not expose a checkbox or leave loose assets behind when an exporter
    # invocation omitted the matching overlay; that would make a diagnostic
    # core build look selectable while remaining behaviorally inert.
    if EXECUTABLE_OVERLAY_OPTIONAL_SETTINGS - overlay_settings:
        asset_patches = [
            row
            for row in asset_patches
            if not (
                set(row.get("requires", []))
                & (EXECUTABLE_OVERLAY_OPTIONAL_SETTINGS - overlay_settings)
            )
        ]
    reconfigure_undo_sources = assign_reconfigure_undo_sources(
        bundle_dir,
        base_payload,
        asset_patches,
        strict=bool(getattr(args, "release_bundle", False)),
    )
    payload_deduplication = deduplicate_payload_files(bundle_dir, asset_patches)
    validate_bundle_asset_sources(bundle_dir, asset_patches)
    payload_pruning = prune_unreferenced_payload_files(bundle_dir, asset_patches)
    validate_bundle_asset_sources(bundle_dir, asset_patches)
    native_patch_sources = collect_native_patch_sources(build_manifest_data)
    post_asset_patches = b152_runtime_flag_post_asset_patches(
        executable_runtime_flag_sources,
        output_exe_name=output_exe_name,
        build_manifest_data=build_manifest_data,
        allowed_source_sha256s={
            str(row["source_sha256"]).lower()
            for row in asset_patches
            if str(row.get("source_path", "")).lower().endswith(".exe")
            and isinstance(row.get("source_sha256"), str)
        },
        allow_prelinked_mobile_sound_assets=bool(
            getattr(args, "final_playtest_all_enabled", False)
        ),
    ) if exe_replacement_record is not None else []

    regate_hairstyle_icons_without_executable(asset_patches, exe_replacement_record is not None)

    asset_counts_by_setting: dict[str, int] = {}
    for row in asset_patches:
        for setting in row.get("requires", []):
            asset_counts_by_setting[setting] = asset_counts_by_setting.get(setting, 0) + 1
    available_settings = set(asset_counts_by_setting)
    for row in post_asset_patches:
        available_settings.update(row.get("requires", []))
    native_core_settings = native_core_settings_available(
        build_manifest_data,
        include_exe_replacement=exe_replacement_record is not None,
    )
    available_settings.update(native_core_settings)
    available_settings.update(setting_id for setting_id, needs in PATCHER_FILE_SETTINGS.items()
                              if set(needs) | set(PATCHER_FILE_SETTING_BUILT_WITH.get(setting_id, ())) <= available_settings)

    refuse_to_drop_overlay_settings(
        available_settings,
        overlay_settings,
        bool(getattr(args, "allow_missing_overlay_settings", False)),
        bool(getattr(args, "release_bundle", False)),
    )

    require_event_fonts([*byte_patches, *asset_patches, *post_asset_patches])
    settings = default_settings(
        bool(byte_patches),
        bool(exe_replacement_record),
        available_settings,
    )
    settings = apply_crash_warning_for_build(settings, build_label)
    settings = mark_informational_settings(
        settings,
        [*byte_patches, *asset_patches, *post_asset_patches],
        native_core_settings,
    )
    final_profile = None
    if getattr(args, "final_playtest_all_enabled", False):
        settings = apply_final_playtest_defaults(settings, available_settings)
        final_profile = {
            "id": "final_playtest_all_enabled",
            "default_on": sorted(FINAL_PLAYTEST_DEFAULT_ON_SETTINGS),
            "explicitly_default_off": sorted(
                FINAL_PLAYTEST_EXPLICITLY_DEFAULT_OFF_SETTINGS
            ),
            "unrelated_visual_options_unchanged": True,
            "native_overlay_requires": FINAL_PLAYTEST_NATIVE_REQUIRES,
            "native_overlay_label": "Final All-Enabled Native",
        }

    manifest = {
        "manifest_version": 1,
        "name": args.name or f"VF2 offline patch bundle from {build_dir.name}",
        "build": build_label,
        "build_label": build_label,
        "description": "Generated offline patch bundle for user-provided vanilla VF2 PC installs.",
        "created_with": "Codex AI",
        "creator_disclosure": CREATOR_DISCLOSURE,
        "project_creator_message": PROJECT_CREATOR_MESSAGE,
        "save_compatibility_note": SAVE_COMPATIBILITY_NOTE,
        "output": {
            "default_folder_name": modded_output_folder_name(build_label),
            "default_exe_name": modded_exe_output_name(build_label),
            "default_save_folder_name": modded_save_folder_name(build_label),
            "preserve_stock_exe_icon": exe_replacement_record is not None,
            "description": "The patcher writes a separate clearly labeled modded game folder next to the user's vanilla folder by default.",
        },
        "source_build": {
            "build_dir": build_dir.name,
            "build_manifest": manifest_in.name if manifest_in.is_file() else None,
            "patched_exe": patched_exe.name,
            "island_events_exe": island_events_exe.name if island_events_exe else None,
            "cheat_upgrades_exe": cheat_upgrades_exe.name if cheat_upgrades_exe else None,
            "holiday_ornaments_exe": holiday_ornaments_exe.name if holiday_ornaments_exe else None,
            "behavior_patches_exe": behavior_patches_exe.name if behavior_patches_exe else None,
            "mobile_renovations_exe": mobile_renovations_exe.name if mobile_renovations_exe else None,
            "final_playtest_native_exe": final_playtest_native_exe.name if final_playtest_native_exe else None,
            "cheat_upgrades_mobile_renovations_exe": cheat_upgrades_mobile_renovations_exe.name if cheat_upgrades_mobile_renovations_exe else None,
            "island_events_cheat_upgrades_exe": island_events_cheat_upgrades_exe.name if island_events_cheat_upgrades_exe else None,
            "island_events_holiday_ornaments_exe": island_events_holiday_ornaments_exe.name if island_events_holiday_ornaments_exe else None,
            "cheat_upgrades_holiday_ornaments_exe": cheat_upgrades_holiday_ornaments_exe.name if cheat_upgrades_holiday_ornaments_exe else None,
            "island_events_cheat_upgrades_holiday_ornaments_exe": island_events_cheat_upgrades_holiday_ornaments_exe.name if island_events_cheat_upgrades_holiday_ornaments_exe else None,
            "island_events_behavior_patches_exe": island_events_behavior_patches_exe.name if island_events_behavior_patches_exe else None,
            "cheat_upgrades_behavior_patches_exe": cheat_upgrades_behavior_patches_exe.name if cheat_upgrades_behavior_patches_exe else None,
            "holiday_ornaments_behavior_patches_exe": holiday_ornaments_behavior_patches_exe.name if holiday_ornaments_behavior_patches_exe else None,
            "island_events_cheat_upgrades_behavior_patches_exe": island_events_cheat_upgrades_behavior_patches_exe.name if island_events_cheat_upgrades_behavior_patches_exe else None,
            "island_events_holiday_ornaments_behavior_patches_exe": island_events_holiday_ornaments_behavior_patches_exe.name if island_events_holiday_ornaments_behavior_patches_exe else None,
            "cheat_upgrades_holiday_ornaments_behavior_patches_exe": cheat_upgrades_holiday_ornaments_behavior_patches_exe.name if cheat_upgrades_holiday_ornaments_behavior_patches_exe else None,
            "island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe": island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe.name if island_events_cheat_upgrades_holiday_ornaments_behavior_patches_exe else None,
            "island_events_mobile_renovations_exe": island_events_mobile_renovations_exe.name if island_events_mobile_renovations_exe else None,
            "holiday_ornaments_mobile_renovations_exe": holiday_ornaments_mobile_renovations_exe.name if holiday_ornaments_mobile_renovations_exe else None,
            "behavior_patches_mobile_renovations_exe": behavior_patches_mobile_renovations_exe.name if behavior_patches_mobile_renovations_exe else None,
            "island_events_cheat_upgrades_mobile_renovations_exe": island_events_cheat_upgrades_mobile_renovations_exe.name if island_events_cheat_upgrades_mobile_renovations_exe else None,
            "island_events_holiday_ornaments_mobile_renovations_exe": island_events_holiday_ornaments_mobile_renovations_exe.name if island_events_holiday_ornaments_mobile_renovations_exe else None,
            "island_events_behavior_patches_mobile_renovations_exe": island_events_behavior_patches_mobile_renovations_exe.name if island_events_behavior_patches_mobile_renovations_exe else None,
            "cheat_upgrades_holiday_ornaments_mobile_renovations_exe": cheat_upgrades_holiday_ornaments_mobile_renovations_exe.name if cheat_upgrades_holiday_ornaments_mobile_renovations_exe else None,
            "cheat_upgrades_behavior_patches_mobile_renovations_exe": cheat_upgrades_behavior_patches_mobile_renovations_exe.name if cheat_upgrades_behavior_patches_mobile_renovations_exe else None,
            "holiday_ornaments_behavior_patches_mobile_renovations_exe": holiday_ornaments_behavior_patches_mobile_renovations_exe.name if holiday_ornaments_behavior_patches_mobile_renovations_exe else None,
            "island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe": island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe.name if island_events_cheat_upgrades_holiday_ornaments_mobile_renovations_exe else None,
            "island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe": island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe.name if island_events_cheat_upgrades_behavior_patches_mobile_renovations_exe else None,
            "island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe": island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe.name if island_events_holiday_ornaments_behavior_patches_mobile_renovations_exe else None,
            "cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe": cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe.name if cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe else None,
            "island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe": island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe.name if island_events_cheat_upgrades_holiday_ornaments_behavior_patches_mobile_renovations_exe else None,
            "build_manifest_keys": sorted(build_manifest_data) if build_manifest_data else [],
        },
        "settings": settings,
        "target_files": target_files,
        "runtime_requirements": {
            "invalid_install_message": INVALID_INSTALL_MESSAGE,
            "exact_top_level_entries": OFFICIAL_INSTALL_TOP_LEVEL_ENTRIES,
            "required_files": RUNTIME_REQUIRED_FILES,
            "required_dirs": RUNTIME_REQUIRED_DIRS,
        },
        "patches": byte_patches,
        "native_patch_sources": native_patch_sources,
        "asset_patches": asset_patches,
        "post_asset_patches": post_asset_patches,
        "export_summary": {
            "byte_patch_count": len(byte_patches),
            "native_patch_status": native_status,
            "native_patch_source_count": len(native_patch_sources),
            "asset_patch_count": len(asset_patches),
            "post_asset_patch_count": len(post_asset_patches),
            "asset_counts_by_setting": dict(sorted(asset_counts_by_setting.items())),
            "native_core_settings": sorted(native_core_settings),
            "patcher_file_settings": {setting_id: list(needs) for setting_id, needs in PATCHER_FILE_SETTINGS.items()
                                      if setting_id in available_settings},
            "payload_file_count": count_files(bundle_dir / "payload"),
            "payload_pruning": payload_pruning,
            "payload_deduplication": payload_deduplication,
            "reconfigure_undo_sources": reconfigure_undo_sources,
            "base_payload": base_payload.name,
            "asset_mode": args.asset_mode,
            "exe_replacement": exe_replacement_record is not None,
            "target_exe_name": target_exe_name,
            "modded_output_folder_name": modded_output_folder_name(build_label),
            "modded_exe_output_name": modded_exe_output_name(build_label),
            "modded_save_folder_name": modded_save_folder_name(build_label),
            "requires_vanilla_exe_for_apply": not bool(target_files),
        },
    }
    if final_profile is not None:
        manifest["final_playtest_profile"] = final_profile
    if args.include_patcher_scripts:
        manifest["export_summary"]["patcher_files_folder"] = PATCHER_FILES_FOLDER
        manifest["export_summary"]["runner_files"] = write_bundle_runner_files(out_dir, build_label, translations_dir)
    manifest["export_summary"]["transparency_log"] = write_transparency_log(out_dir, manifest, bundle_dir)
    return manifest


def manifest_dir_for(args: argparse.Namespace) -> Path:
    """Where manifest.json and payload/ are written: inside PATCHER_FILES_FOLDER when the bundle carries
    the patcher scripts (a release), so the unzipped top level keeps only what the player opens or reads;
    the out dir itself for a bare manifest-and-payload export."""
    out_dir = Path(args.out_dir).resolve()
    return out_dir / PATCHER_FILES_FOLDER if args.include_patcher_scripts else out_dir


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", required=True, help="Generated VF2 build folder to export.")
    parser.add_argument("--out-dir", required=True, help="Bundle output directory.")
    parser.add_argument(
        "--release-bundle",
        action="store_true",
        help=(
            "This export is a player-facing release. Refuses to package if "
            "any executable-overlay setting would be silently dropped -- the "
            "B183 defect, which shipped 23 settings where B181 shipped 35. "
            "work/export_release_bundle.py passes this."
        ),
    )
    parser.add_argument(
        "--allow-missing-overlay-settings",
        action="store_true",
        help=(
            "Package even though executable-overlay settings would be "
            "dropped. Only for a deliberately partial bundle: dropping "
            "them silently is the B183 defect, which shipped 23 settings "
            "where B181 shipped 35."
        ),
    )
    parser.add_argument("--build-manifest", help="Generated build patch-manifest.json. Defaults to BUILD_DIR/patch-manifest.json.")
    parser.add_argument("--base-payload", default=str(DEFAULT_BASE_PAYLOAD), help="Clean base asset payload used for diff filtering.")
    parser.add_argument("--vanilla-exe", help="Original vanilla VF2 EXE used for target hash and optional byte diff export.")
    parser.add_argument("--accepted-vanilla-exe", action="append", default=[], help="Additional official VF2 EXE whose PE layout should be accepted during install validation. Repeatable.")
    parser.add_argument("--target-identity-manifest", help="Previously exported manifest.json to reuse target EXE validation metadata without reading a vanilla EXE.")
    parser.add_argument("--patched-exe", help="Patched EXE filename inside build dir. Auto-detected by default.")
    parser.add_argument("--island-events-exe", help="Optional EXE overlay to apply when island_events is enabled.")
    parser.add_argument("--cheat-upgrades-exe", help="Optional EXE overlay to apply when cheat_upgrades is enabled.")
    parser.add_argument("--holiday-ornaments-exe", help="Optional fully linked EXE overlay to apply when holiday_ornaments_collection is enabled.")
    parser.add_argument("--behavior-patches-exe", help="Optional EXE overlay to apply when behavior_patches is enabled.")
    parser.add_argument("--mobile-renovations-exe", help="Optional EXE overlay to apply when mobile_renovations is enabled.")
    parser.add_argument("--final-playtest-native-exe", help="Explicit fully linked EXE used only by --final-playtest-all-enabled.")
    parser.add_argument("--native-overlays-include-mobile-renovations", action="store_true", help="Mark supplied native feature overlays as requiring mobile_renovations.")
    parser.add_argument("--ai-generated-bathroom2-dir", help="Optional generated build directory containing the Bathroom 2 asset overlay.")
    parser.add_argument("--cheat-upgrades-mobile-renovations-exe", help="Combined optional EXE overlay to apply when cheat_upgrades and mobile_renovations are both enabled.")
    parser.add_argument("--island-events-cheat-upgrades-exe", help="Combined optional EXE overlay to apply when island_events and cheat_upgrades are both enabled.")
    parser.add_argument("--island-events-holiday-ornaments-exe", help="Combined optional EXE overlay to apply when island_events and holiday_ornaments_collection are both enabled.")
    parser.add_argument("--cheat-upgrades-holiday-ornaments-exe", help="Combined optional EXE overlay to apply when cheat_upgrades and holiday_ornaments_collection are both enabled.")
    parser.add_argument("--island-events-cheat-upgrades-holiday-ornaments-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, and holiday_ornaments_collection are all enabled.")
    parser.add_argument("--island-events-behavior-patches-exe", help="Combined optional EXE overlay to apply when island_events and behavior_patches are both enabled.")
    parser.add_argument("--cheat-upgrades-behavior-patches-exe", help="Combined optional EXE overlay to apply when cheat_upgrades and behavior_patches are both enabled.")
    parser.add_argument("--holiday-ornaments-behavior-patches-exe", help="Combined optional EXE overlay to apply when holiday_ornaments_collection and behavior_patches are both enabled.")
    parser.add_argument("--island-events-cheat-upgrades-behavior-patches-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, and behavior_patches are all enabled.")
    parser.add_argument("--island-events-holiday-ornaments-behavior-patches-exe", help="Combined optional EXE overlay to apply when island_events, holiday_ornaments_collection, and behavior_patches are all enabled.")
    parser.add_argument("--cheat-upgrades-holiday-ornaments-behavior-patches-exe", help="Combined optional EXE overlay to apply when cheat_upgrades, holiday_ornaments_collection, and behavior_patches are all enabled.")
    parser.add_argument("--island-events-cheat-upgrades-holiday-ornaments-behavior-patches-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, holiday_ornaments_collection, and behavior_patches are all enabled.")
    # The 13 remaining Mobile Renovations combinations. Before these existed,
    # there was no way to pass a built overlay for any of these combinations
    # into the exporter even if one had been linked - the manifest's overlay
    # matrix could only ever cover mobile_renovations alone,
    # cheat_upgrades+mobile_renovations, and the all-five final profile. See
    # select_exact_executable_overlays() in offline_vf2_patcher.py, which
    # fails closed (refuses to apply) for any settings combination that
    # falls in the remaining gap rather than silently choosing a
    # less-specific overlay.
    parser.add_argument("--island-events-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events and mobile_renovations are both enabled.")
    parser.add_argument("--holiday-ornaments-mobile-renovations-exe", help="Combined optional EXE overlay to apply when holiday_ornaments_collection and mobile_renovations are both enabled.")
    parser.add_argument("--behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when behavior_patches and mobile_renovations are both enabled.")
    parser.add_argument("--island-events-cheat-upgrades-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, and mobile_renovations are all enabled.")
    parser.add_argument("--island-events-holiday-ornaments-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, holiday_ornaments_collection, and mobile_renovations are all enabled.")
    parser.add_argument("--island-events-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, behavior_patches, and mobile_renovations are all enabled.")
    parser.add_argument("--cheat-upgrades-holiday-ornaments-mobile-renovations-exe", help="Combined optional EXE overlay to apply when cheat_upgrades, holiday_ornaments_collection, and mobile_renovations are all enabled.")
    parser.add_argument("--cheat-upgrades-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when cheat_upgrades, behavior_patches, and mobile_renovations are all enabled.")
    parser.add_argument("--holiday-ornaments-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when holiday_ornaments_collection, behavior_patches, and mobile_renovations are all enabled.")
    parser.add_argument("--island-events-cheat-upgrades-holiday-ornaments-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, holiday_ornaments_collection, and mobile_renovations are all enabled.")
    parser.add_argument("--island-events-cheat-upgrades-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, behavior_patches, and mobile_renovations are all enabled.")
    parser.add_argument("--island-events-holiday-ornaments-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, holiday_ornaments_collection, behavior_patches, and mobile_renovations are all enabled.")
    parser.add_argument("--cheat-upgrades-holiday-ornaments-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when cheat_upgrades, holiday_ornaments_collection, behavior_patches, and mobile_renovations are all enabled.")
    parser.add_argument("--island-events-cheat-upgrades-holiday-ornaments-behavior-patches-mobile-renovations-exe", help="Combined optional EXE overlay to apply when island_events, cheat_upgrades, holiday_ornaments_collection, behavior_patches, and mobile_renovations (the final all-enabled set) are all enabled. Prefer --final-playtest-native-exe with --final-playtest-all-enabled for that profile; this flag exists for completeness/testing.")
    parser.add_argument("--target-exe-name", default=DEFAULT_EXE_NAME, help="Relative EXE path expected in the user's game folder.")
    parser.add_argument("--name", help="Manifest display name.")
    parser.add_argument("--asset-mode", choices=ASSET_MODES, default="additive", help="Asset export mode. 'additive' exports manifest-referenced assets; 'all' exports every Images/Assets diff.")
    parser.add_argument("--optional-song-mods-dir", help="Folder containing optional song .ogg files to place in payload/OptionalSongMods and target to Sounds/.")
    parser.add_argument("--mobile-sound-assets-dir", help="Folder containing all 67 pinned mobile behavior sound .ogg files to place behind the mobile_sound_assets setting.")
    parser.add_argument("--invisible-upgrades-dir", help="Folder containing invisible upgrade .png files to place in payload/OptionalVisualMods/Invisible Upgrades and target to Images/Upgrades.")
    parser.add_argument("--original-upgrades-dir", help="Folder containing original upgrade .png files to bundle as restore/reference sources for Invisible Upgrades.")
    parser.add_argument("--clip-dll", help="The built vf2clip_b200.dll (runtime\\native\\build_b200unicode.bat clip) to ship behind the copy_paste_text_boxes setting. Required when the build has its loader.")
    parser.add_argument("--translations-dll", help="The built vf2tr_b200.dll (runtime\\native\\build_b200tr.bat) to ship behind the translations setting. Required when the build has its loader.")
    parser.add_argument("--game-log-dll", help="The built vf2gamelog_b200.dll (runtime\\native\\build_b200gamelog.bat) to ship behind the keep_game_log setting. Required when the build has its loader.")
    parser.add_argument("--save-folder-companion", help="The built 'VF2 Save Folder.dll' (runtime\\native\\build_save_folder.bat; the Virtual Villagers patcher's companion) to ship with every patch (Custom Save Folder). Required when the build has its loader.")
    parser.add_argument("--title-box-dll", help="The built vf2titlebox_b200.dll (runtime\\native\\build_b200titlebox.bat) to ship behind the title_screen_player_name_box setting. Required when the build has its loader.")
    parser.add_argument("--unicode-text-dll", help="The built vf2unicode_b200.dll (runtime\\native\\build_b200unicode.bat) to ship behind the render_unicode_in_game_fonts and use_unicode_font settings. Required when the build has the Unicode text loaders.")
    parser.add_argument("--revive-dll", help="The built vf2revive_b200.dll (runtime\\native\\build_b200revive.bat) to ship behind the revive setting. Required when the build has the Revive loader.")
    parser.add_argument("--custom-names-dll", help="The built vf2custom_b200.dll (runtime\\native\\build_b200custom.bat) to ship behind the custom_names setting.")
    parser.add_argument("--custom-likes-dll", help="The built vf2likes_b200.dll (runtime\\native\\build_b200likes.bat) to ship behind the custom_likes setting.")
    parser.add_argument("--fraternal-twins-dll", help="The built vf2twins_b200.dll (runtime\\native\\build_b200twins.bat) to ship behind the fraternal_twins setting.")
    parser.add_argument("--number-names-dll", help="The built vf2numbers_b200.dll (runtime\\native\\build_b200numbers.bat) to ship behind the number_names_automatically setting (vf2lastnames_b200.dll loads it, so it adds no executable byte). Required when the build has the Last Names loader.")
    parser.add_argument("--last-names-dll", help="The built vf2lastnames_b200.dll (runtime\\native\\build_b200lastnames.bat) to ship behind the last_names setting. Required when the build has the Last Names loader.")
    parser.add_argument("--story-dll", help="The built vf2story_b200.dll (runtime\\native\\build_b200story.bat) to ship behind the cheat_upgrades setting (Story / Cheat Upgrades). Required when the build has the Story / Cheat Upgrades loader.")
    parser.add_argument("--gender-dll", help="The built vf2gender_b200.dll (runtime\\native\\build_b200gender.bat) to ship behind the change_sex_and_gender and fix_vanilla_game_bugs settings (vf2outfits_b200.dll starts it; the Story / Cheat Upgrades DLL loads it too). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--original-looks-dll", help="The built vf2origlook_b200.dll (runtime\\native\\build_b200origlook.bat) to ship behind the original_looks and fix_vanilla_game_bugs settings (vf2outfits_b200.dll starts it; the Story / Cheat Upgrades DLL loads it too). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--custom-events-dll", help="The built vf2customevents_b200.dll (runtime\\native\\build_b200customevents.bat) to ship behind the custom_events setting. Required when the build has the Custom Events loader.")
    parser.add_argument("--store-refresh-dll", help="The built vf2refresh_b200.dll (runtime\\native\\build_b200refresh.bat) to ship behind the r_refreshes_store setting. Required when the build has the R Refreshes the Store loader.")
    parser.add_argument("--skin-tones-dll", help="The built vf2skin_b200.dll (runtime\\native\\build_b200skin.bat) to ship behind the skin_tones setting (the .vf2skin loader). Required when the build has the Skin Tones loader.")
    parser.add_argument("--window-restore-dll", help="The built vf2winrestore_b200.dll (runtime\\native\\build_b200winrestore.bat) to ship behind the fix_vanilla_game_bugs setting (vf2outfits_b200.dll starts it). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--fullscreen-mouse-dll", help="The built vf2fsmouse_b200.dll (runtime\\native\\build_b200fsmouse.bat) to ship behind the fix_vanilla_game_bugs setting (vf2outfits_b200.dll starts it). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--details-upgrades-dll", help="The built vf2upgrades_b200.dll (runtime\\native\\build_b200upgrades.bat) to ship behind the details_upgrades setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--red-ball-dll",help="The built vf2ball_b200.dll (runtime\\native\\build_b200ball.bat) to ship behind the red_ball setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--sharp-picture-dll", help="The built vf2sharp_b200.dll (runtime\\native\\build_b200sharp.bat) to ship behind the sharp_picture setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--details-names-dll", help="The built vf2details_b200.dll (runtime\\native\\build_b200details.bat) to ship behind the full_names_on_details_screen setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--mail-hint-dll", help="The built vf2mailhint_b200.dll (runtime\\native\\build_b200mailhint.bat) to ship behind the fix_vanilla_game_bugs setting (vf2outfits_b200.dll starts it). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--furniture-layering-dll", help="The built vf2layers_b200.dll (runtime\\native\\build_b200layers.bat) to ship behind the furniture_layering setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--free-placement-dll", help="The built vf2freeplace_b200.dll (runtime\\native\\build_b200freeplace.bat) to ship behind the free_placement setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--scrollable-slots-dll", help="The built vf2slots_b200.dll (runtime\\native\\build_b200slots.bat) to ship behind the scrollable_item_slots setting (vf2outfits_b200.dll starts it, so it also needs fix_vanilla_game_bugs). Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--outfit-pictures-dll", help="The built vf2outfits_b200.dll (runtime\\native\\build_b200outfits.bat) to ship behind the fix_vanilla_game_bugs setting. Required when the build has the Outfit Pictures loader.")
    parser.add_argument("--hd-art-packs", help="Folder of HD Graphics' art packs (<k>x.hdart, src\\hd_art_pack.py build) and their decoders (hdart_x64.dll and hdart_x86.dll, runtime\\native\\build_hdart.bat), shipped instead of the art's loose files.")
    parser.add_argument("--money-events-dll", help="The built vf2moneyevents_b200.dll (runtime\\native\\build_b200moneyevents.bat) to ship behind the events_scale_with_money setting (the Family History DLL loads it, so it also needs family_history). Its pins are proven on the B200 and B209 core executables.")
    parser.add_argument("--family-statistics-dll", help="The built vf2stats_b200.dll (runtime\\native\\build_b200stats.bat) to ship behind the family_statistics setting. Required when the build has the Family History loader.")
    parser.add_argument("--family-history-dll", help="The built vf2history_b200.dll (runtime\\native\\build_b200history.bat) to ship behind the family_history setting. Required when the build has the Family History loader.")
    parser.add_argument("--up-to-28-children-dll", help="The built vf2kids_b200.dll (runtime\\native\\build_b200kids.bat) to ship behind the up_to_28_children setting. Required when the build has the Up to 28 Children loader.")
    parser.add_argument("--time-controls-dll", help="The built vf2time_b200.dll (runtime\\native\\build_b200time.bat) to ship behind the time_controls setting. Required when the build has the Time Controls loader.")
    parser.add_argument("--generation-locks-dir", help="Folder containing lock_02.png through lock_30.png; defaults to bundled workspace assets.")
    parser.add_argument("--include-byte-patches", action="store_true", help="Diff vanilla EXE against patched EXE into byte patch records.")
    parser.add_argument("--include-exe-replacement", action="store_true", help="Copy the patched EXE into payload and replace a verified vanilla target EXE during apply.")
    parser.add_argument("--include-patcher-scripts", action="store_true", help="Copy the CLI/GUI patcher scripts plus convenience batch files into the bundle.")
    parser.add_argument("--translations-dir", help="The translations folder the bundle's translations come from, with its record (manifest.json); defaults to the repository's translations/. Every translation but a (TEST) one must be listed clean in the record with its exact SHA-256, or the export is refused, naming each such file; it is refused too when the record is missing or unreadable.")
    parser.add_argument("--strict-byte-patches", action="store_true", help="Fail if --include-byte-patches cannot produce byte records.")
    parser.add_argument("--force", action="store_true", help="Allow writing into a non-empty output directory.")
    parser.add_argument(
        "--final-playtest-all-enabled",
        action="store_true",
        help=(
            "Mark the certified working feature settings default-on in this exported bundle only "
            "(Island Events, Holiday Ornaments, Behavior Patches, Mobile Renovations, Mobile Sounds, "
            "Mobile Furniture Behaviors, and Cheat Upgrades). No AI Icons and unrelated visual options remain off."
        ),
    )
    return parser.parse_args()


def main() -> int:
    global HD_ART_PACKS
    args = parse_args()
    HD_ART_PACKS = Path(args.hd_art_packs).resolve() if args.hd_art_packs else None
    manifest = build_manifest(args)
    manifest_path = manifest_dir_for(args) / "manifest.json"
    write_json(manifest_path, manifest)
    print(
        json.dumps(
            {
                "manifest": str(manifest_path),
                "byte_patches": len(manifest["patches"]),
                "asset_patches": len(manifest["asset_patches"]),
                "post_asset_patches": len(manifest["post_asset_patches"]),
                "payload_files": manifest["export_summary"]["payload_file_count"],
                "requires_vanilla_exe_for_apply": manifest["export_summary"]["requires_vanilla_exe_for_apply"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
