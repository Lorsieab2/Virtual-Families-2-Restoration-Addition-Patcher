#!/usr/bin/env python3
"""Tkinter GUI wrapper for the offline VF2 patcher."""

from __future__ import annotations

import contextlib
import ctypes
import io
import json
import logging
import math
import os
import queue
import re
import subprocess
import threading
import time
import traceback
import tkinter.font as tkfont
import webbrowser
from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import filedialog, messagebox, ttk

import offline_vf2_patcher as patcher
import vf2_difficulty_sliders as difficulty_sliders
import vf2_how_to_use
import vf2_save_backup
import vf2_save_layout
import vf2_skin_tones
import vf2_picture_preview
import vf2_custom_events
import vf2_more_events
import vf2_window_text
import scroll_both
from vf2_scrollbars import fit_window, idle_until_destroyed, scroll_page_wheel, scrolling_page, window_page
from vf2_tools_gui import ToolsTabMixin
from picture_kit import filter_preview
from picture_kit import styles as picture_styles  # the picture kit: the Upscaling tab's styles and ini
from vf2_window_text import T, W, setting_description, setting_label  # the window's words, in the translation
                                                                       # chosen in the Translations window

APP_DISPLAY_NAME = W("gui.app_name", "Virtual Families 2 Restoration/Addition Patcher")
PATCHER_RELEASES_URL = "https://github.com/Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher/"
PATCHER_ICON_PNG = "patcher_icon.png"
PATCHER_ICON_ICO = "patcher_icon.ico"
LOCAL_SETTINGS_FILE = "patcher_local_settings.json"
PROJECT_CREATOR_MESSAGE = W(
    "gui.project_creator_message",
    'Created by Lorsieab2. This is a passion project dedicated to improving the '
    '"Virtual Families 2" experience!\n'
    'No copyright infringement intended! Please support the original game creators! :)'
)
SAVE_COMPATIBILITY_NOTE = W("gui.save_compatibility_note",
                            "Vanilla Virtual Families 2 saves are compatible with the modded version!")
CODEX_DISCLOSURE = W(
    "gui.ai_disclosure",
    "Created with Codex AI. Applies transparent JSON patch manifests to a vanilla VF2 "
    "install or an existing modded output folder."
)
SETTING_CATEGORIES = [
    ("main", W("gui.category_main", "Main Patches"), "#00802b"),
    ("optional", W("gui.category_optional", "Optional Patches"), "#000000"),
    (patcher.EXPERIMENTAL_CATEGORY, W("gui.category_experimental", "Experimental"), "#b30000"),
]
OTHER_CATEGORY = W("gui.category_other", "Other Patches")
# Shown under the Experimental heading. Experimental settings default off and Enable All leaves them off.
# The same words as patcher.EXPERIMENTAL_WARNING (tests/test_window_text.py checks that they stay the same).
EXPERIMENTAL_WARNING = W("gui.experimental_warning",
                         "Experimental: not yet tested in a running game. Back up your saves before using it.")
SETTING_CATEGORY_LOOKUP = {key: (label, color) for key, label, color in SETTING_CATEGORIES}

# The four preset buttons, named as in the Virtual Villagers patcher: (label, method, "?" guide key).
PRESET_BUTTONS = (
    (W("gui.select_all_patches", "Select All Patches"), "select_all_settings", "select_all"),
    (W("gui.default_patches", "Default Patches"), "select_default_settings", "default_patches"),
    (W("gui.owners_defaults", "Owner's Defaults"), "select_owners_default_settings", "owners_defaults"),
    (W("gui.deselect_all_patches", "Deselect All Patches"), "clear_all_settings", "deselect_all"),
)
# Owner's Defaults ticks every patch except these (owner, 2026-11-01: "everything except Up to 28
# Children"; both Cheat settings and both Invisible Furniture settings are ON in it -- the transparent
# swap overrides the visible graphics). Of the two exclusive text settings it ticks "Render Unicode with
# In-Game Fonts" and leaves "Use Unicode Font (overrides in-game fonts)" off (owner, 2026-11-01, later the
# same day: it was the reverse before).
# Content Filters stays off there too: the Virtual Villagers Fun Patcher's filters are off everywhere.
# Learning Skills Never Fails stays off there as well, as in the Virtual Villagers patcher (the owner, 2026-12-03).
# Sharp Full Screen Picture (AI 4K Filter) is ON there (the owner, 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter."), the AI 4K Filter with
# black bars; Default Patches leaves it off (2026-12-08: "Turn the 4k filter off in defaults ... But keep the big
# windows patch").
# Random Events Scale With Money stays off there too: the Virtual Villagers Fun Patcher's STORED row (Island Events Scale
# With Stored Food and Tech Points) is off in its Owner's Defaults (the main PC, 2026-12-15, Q55); Select All ticks it.
OWNERS_DEFAULT_OFF_SETTING_IDS = frozenset({"up_to_28_children", "use_unicode_font", "content_filters",
                                            difficulty_sliders.NEVER_FAILS_SETTING_ID, "events_scale_with_money"})
PATCH_SELECTION_SETTINGS_TITLE = W("gui.patch_selection_settings_title", "Patch Selection Settings")
PATCH_SELECTION_SETTINGS_BUTTON = W("gui.patch_selection_settings_button", "Patch Selection Settings...")
# Words many windows share.
CLOSE = W("gui.close", "Close")
BROWSE = W("gui.browse", "Browse")
PLEASE_WAIT = W("gui.please_wait", "Please wait")
ALL_FILES = W("gui.all_files", "All files")
JSON_LOGS = W("gui.json_logs", "JSON logs")
BUILD_UNKNOWN = W("gui.build_unknown", "Build: unknown")
SETTINGS_PLACEHOLDER = W("gui.settings_placeholder", "Load a manifest to see toggleable patch settings.")
# A patch row's Settings... button (src/vf2_difficulty_sliders.py's window line) and its window's title.
PATCH_SETTINGS_BUTTON = difficulty_sliders.SETTINGS_BUTTON
SETTINGS_WINDOW_TITLE = W("gui.settings_window_title", "{patch} - Settings")
LABEL_COLON = W("gui.label_colon", "{label}:")
LIST_ITEM = W("gui.list_item", "- {item}")
NONE = W("gui.none", "(none)")
PERCENT = W("gui.percent", "{value}%")
# A patching run's name: the status line and the wait window show it in the chosen translation, the Run Log in English.
RUN_DRY = W("gui.run.dry_run", "Dry run")
RUN_APPLY = W("gui.run.enable_disable", "Enable/Disable patches")
RUN_RESTORE = W("gui.run.restore_backup", "Restore backup")
# The Difficulty Sliders page (the Virtual Villagers patcher's, the owner 2026-11-18: every slider on one page, the
# patch's name beside each; src/vv_fun_patcher_gui.py DIFFICULTY_SLIDERS_*, _open_difficulty_sliders). The rows and
# their Settings... windows stay; the page shows the same numbers.
DIFFICULTY_SLIDERS_TITLE = W("gui.difficulty_sliders_title", "Difficulty Sliders")
DIFFICULTY_SLIDERS_BUTTON = W("gui.difficulty_sliders_button", "Difficulty Sliders...")
DIFFICULTY_SLIDERS_INTRO = W(
    "gui.difficulty_sliders_intro",
    "Every Difficulty Slider on one page, each beside its patch's name. Each reads -10 to 10: 10 is 10 times, -10 a "
    "tenth, -2 half, and 1, in the middle, the normal game. The bank's rate is 1% to 11%; 10% is the normal game. A "
    "slider is used only while its patch is ticked on the Patches tab. Apply the patches again after changing a "
    "slider.")
DIFFICULTY_SLIDER_OFF_NOTE = W("gui.difficulty_slider_off_note", "(its patch is not ticked)")
# Every change of a Difficulty Slider's number is written to the Run Log (the main PC, 2026-12-13): from the page, a
# row's Settings... window, Owner's Defaults or Default Patches, once the number has stayed the same this long (a drag
# of the slider is one line), and at once when any of those windows closes or the patcher closes. Easy / Normal /
# Hard write one line naming the level and the sliders it changed.
DIFFICULTY_SLIDER_LOG = "Difficulty Sliders: {name} set to {number} (was {was})."
DIFFICULTY_PRESET_LOG = "Difficulty Sliders: the {preset} level set {changes}."
DIFFICULTY_PRESET_CHANGE = "{name} to {number} (was {was})"
DIFFICULTY_PRESET_UNCHANGED_LOG = "Difficulty Sliders: the {preset} level left every slider as it was."
DIFFICULTY_SLIDER_LOG_DELAY_MS = 800
# The Difficulty Sliders rows (src/vf2_difficulty_sliders.py) are off for players; Owner's Defaults ticks them and
# sets each to its Owner's Defaults number (the owner, 2026-11-29, as in the Virtual Villagers patcher).  Default
# Patches sets every number back to 1.
# Select All Patches ticks what the Virtual Villagers patcher's Select All ticks (the owner, 2026-12-08: "use the same
# defaults as vv"; its SELECT_ALL_OFF_FUN_PATCH_IDS): Skin Tones, Change Sex and Gender Presentation and Content Notes
# are on in Owner's Defaults only there and the content filters off everywhere, so Select All leaves them off; of the
# sliders it ticks only 0.1-10x Sickness Speed and 0.1-10x Food Eaten (VV's 0.1-10x Sickness and Hungrier Villagers
# (0.1-10x Meals)) and changes no number; Learning Skills Never Fails is ticked, as VV's Select All ticks it.
SELECT_ALL_SLIDER_SETTING_IDS = frozenset({"sickness_slider", "food_eaten_slider"})
SELECT_ALL_OFF_SETTING_IDS = (frozenset(difficulty_sliders.SETTING_IDS) - SELECT_ALL_SLIDER_SETTING_IDS) | {
    "fraternal_twins", "skin_tones", "change_sex_and_gender", "content_notes", "content_filters"}
# Enable all Optional Content (one section) leaves the Difficulty Sliders and Learning Skills Never Fails off, as it
# always has: Owner's Defaults or the player's own tick turns them on.
CATEGORY_SELECT_OFF_SETTING_IDS = frozenset(difficulty_sliders.SETTING_IDS) | {
    difficulty_sliders.NEVER_FAILS_SETTING_ID}
# Enable All Main Patches ticks the Main Patches only: a Main row that needs an unticked row of another section (as
# Change Sex and Gender Presentation needed Cheat Upgrades, an Optional row, when the owner put it under Main Patches,
# 2026-12-13, #29; since #28 it needs only Fix Vanilla Game Bugs) is left off, with a Run Log line, so the button
# never turns a cheat on. Ticking the row itself still ticks what it needs.
CATEGORY_SELECT_LEFT_OFF_LOG = ("Enable All Main Patches: left {label} off; it needs {needs} ({section}), which this "
                                "button does not tick. Tick {label} itself to turn both on.")
SKIN_TONE_SETTINGS_INTRO = W("gui.skin_tone_settings_intro",
                             "Preferred skin tone: with one of the eleven tones chosen (Default/Base Game, the game's "
                             "own skin, or one of the ten), about 4 in 5 of the people the game makes at random "
                             "(founders, arrivals, spouses, Adoption and proposal candidates, your family the first "
                             "time) get it, and the rest one of the other ten. With No preference each of the eleven "
                             "is as likely. Babies take their tone from their parents unless Random inheritance is on.")
SKIN_TONE_SETTINGS_NOTE = W("gui.skin_tone_settings_note",
                            "Default Patches sets No preference with Random inheritance off; Owner's Defaults sets No "
                            "preference with Random inheritance on at 50, so half the babies get any tone, "
                            "Default/Base Game included, turns up about equally often. Apply the patches again after "
                            "changing them. The \"?\" shows the ten tones on a woman and a man, made from your own "
                            "game's pictures.")
# Random Inheritance (the owner, 2026-12-04, the Virtual Villagers patcher's words): a tick and its slider.
SKIN_TONE_RANDOM_LABEL = W("gui.skin_random_label", "Random inheritance")
SKIN_TONE_RANDOM_CHANCE_LABEL = W("gui.skin_random_chance_label", "Chance of random skin tone:")
SKIN_TONE_RANDOM_NOTE = W("gui.skin_random_note",
                          "While it is ticked, this share of babies get any of the eleven tones, Default/Base Game "
                          "included, instead of a tone from their parents; twins and triplets follow the sliders "
                          "below.")
# Twins and triplets (the same window; the owner, 2026-12-08: "twins and triplets can get either the same skin tone,
# inherit from parents or random skin tone!!! (PUT A SETTING IN SKIN TONE SETTINGS!!!!!!!!) FOR OWNERS DEFAULTS EQUAL
# CHANCE OF ALL 3 OUTCOMES", "OH AND PUT A SLIDER SO WE CAN ADJUST THE CHANCE OF EACH OUTCOME!!!!! 0-100", "use the same
# defaults as vv"; the Virtual Villagers patcher's words): three sliders, 0-100 in steps of 5; each multiple birth rolls
# one outcome for all its extra babies, slider / sum of the three.
SKIN_TONE_TWINS_LABEL = W("gui.skin_twins_label", "Twins and triplets")
# The Twins and triplets sliders' names and the Preferred skin tone box's choices, as window lines of the same English
# as src/vf2_skin_tones.py's TWINS_NAMES and PREFERENCE_CHOICES (tests/test_window_text.py checks that they stay the
# same): the box shows them in the chosen translation and is read back by its place, never by its words.
SKIN_TONE_TWINS_SLIDER_LABELS = (W("gui.skin_twins.same", "Same tone"),
                                 W("gui.skin_twins.inherit", "Each inherits from the parents"),
                                 W("gui.skin_twins.random", "Each random"))
SKIN_TONE_PREFERENCE_WORDS = (W("gui.skin_preference.none", "No preference"),
                              W("gui.skin_preference.default", "Default/Base Game"),
                              W("gui.skin_preference.s1", "S1 Porcelain"),
                              W("gui.skin_preference.s2", "S2 Fair"),
                              W("gui.skin_preference.s3", "S3 Light golden"),
                              W("gui.skin_preference.s4", "S4 Light olive"),
                              W("gui.skin_preference.s5", "S5 Copper"),
                              W("gui.skin_preference.s6", "S6 Warm brown"),
                              W("gui.skin_preference.s7", "S7 Medium brown"),
                              W("gui.skin_preference.s8", "S8 Deep brown"),
                              W("gui.skin_preference.s9", "S9 Dark"),
                              W("gui.skin_preference.s10", "S10 Ebony"))
SKIN_TONE_TWINS_KEYS = ("skin_tone_twins_same", "skin_tone_twins_inherit", "skin_tone_twins_random")
SKIN_TONE_TWINS_CHANCES = W("gui.skin_twins_chances", "Chance of each: {same}% / {inherit}% / {random}%")
SKIN_TONE_TWINS_ALL_ZERO = W("gui.skin_twins_zero_note",
                             "All three are at 0, so every extra baby gets the first baby's tone (Same tone).")
SKIN_TONE_TWINS_NOTE = W("gui.skin_twins_note",
                         "Each set of twins or triplets gets one of these: the same tone for all of them, each baby's "
                         "own tone from the parents, or every baby a random tone. Default Patches: 100 / 0 / 0; "
                         "Owner's Defaults: 100 / 100 / 100.")


def owners_default_selection(settings: dict[str, patcher.PatchSetting]) -> set[str]:
    """What Owner's Defaults ticks: every selectable setting but OWNERS_DEFAULT_OFF_SETTING_IDS."""
    return {
        setting_id
        for setting_id, setting in settings.items()
        if not setting.blocked and setting_id not in OWNERS_DEFAULT_OFF_SETTING_IDS
    }


def patch_name_matches(label: str, term: str) -> bool:
    """The patch searches (the main window's and Patch Selection Settings'), as the Virtual Villagers Fun Patcher's
    per-game search: the patch's NAME holds the typed text, any case (its owner: "name only" -- never the
    description). An empty box matches every patch."""
    term = (term or "").strip().casefold()
    return not term or term in (label or "").casefold()


def clean_path_text(value: str | None) -> str:
    return (value or "").strip().strip('"')


def optional_path(value: str | None) -> str | None:
    text = clean_path_text(value)
    return text or None


def required_path(value: str | None, label: str) -> str:
    text = clean_path_text(value)
    if not text:
        raise patcher.PatchError(f"{label} is required.")
    return text


def local_settings_path(base_dir: Path | None = None) -> Path:
    root = base_dir or Path(__file__).resolve().parent
    return root / LOCAL_SETTINGS_FILE


def load_saved_paths(settings_path: Path | None = None) -> dict[str, str]:
    path = settings_path or local_settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    saved: dict[str, str] = {}
    for key in ("vanilla_game_dir", "modded_output_parent_dir", "modded_output_dir"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            saved[key] = value.strip()
    return saved


def _read_settings_file(path: Path) -> dict:
    """The whole local settings file, or {} when it is missing or not a JSON object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def load_saved_sliders(settings_path: Path | None = None) -> dict[str, int | float]:
    """Each Difficulty Slider's number the settings file keeps ({"difficulty_sliders": {"prices_multiplier": 2,
    "interest_rate_percent": 1, ...}}), within its range; the normal game's (1x, 10%) when missing."""
    data = _read_settings_file(settings_path or local_settings_path())
    return {slider.key: difficulty_sliders.saved_value(data, slider) for slider in difficulty_sliders.SLIDERS}


def save_saved_sliders(values: dict[str, int | float], settings_path: Path | None = None) -> None:
    """Keep the sliders' numbers in the settings file, under "difficulty_sliders" (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    group = {}
    for slider in difficulty_sliders.SLIDERS:
        value = slider.clamp(values.get(slider.key, slider.default_number))
        group[slider.settings_key] = slider.default_number if value is None else value
    data[difficulty_sliders.SETTINGS_GROUP] = group
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Skin Tones' Preferred skin tone (the row's Settings... window): 0 no preference, 1..10 or 15 (Default/Base Game) a
# tone; kept in the settings file and passed to the patcher, which writes it beside the Skin Tones DLL. Random
# Inheritance (the same window): on or off and its chance 1..100, kept under two more keys; the patcher is given the
# chance, 0 when off.
SKIN_TONE_PREFERENCE_KEY = "skin_tone_preference"
SKIN_TONE_RANDOM_KEY = "skin_tone_random_inheritance"
SKIN_TONE_RANDOM_PERCENT_KEY = "skin_tone_random_percent"
SKIN_TONES_SETTING_ID = "skin_tones"


def load_saved_skin_tone_random(settings_path: Path | None = None) -> tuple[bool, int]:
    """Random Inheritance as the settings file keeps it: (on, chance 1..100); off at the slider's first place when
    missing."""
    data = _read_settings_file(settings_path or local_settings_path())
    on = data.get(SKIN_TONE_RANDOM_KEY, False) is True
    chance = data.get(SKIN_TONE_RANDOM_PERCENT_KEY, vf2_skin_tones.RANDOM_SLIDER_DEFAULT)
    if isinstance(chance, bool) or not isinstance(chance, int) or not 1 <= chance <= 100:
        chance = vf2_skin_tones.RANDOM_SLIDER_DEFAULT
    return on, chance


def save_saved_skin_tone_random(on: bool, chance: int, settings_path: Path | None = None) -> None:
    """Keep Random Inheritance in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[SKIN_TONE_RANDOM_KEY] = bool(on)
    data[SKIN_TONE_RANDOM_PERCENT_KEY] = min(max(int(chance), 1), 100)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def snap_skin_tone_twins(value) -> int:
    """A Twins and triplets slider's place: the nearest step of 5 within 0..100."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0
    step = vf2_skin_tones.TWINS_STEP
    return int(min(max(int(value / step + 0.5) * step, 0), vf2_skin_tones.TWINS_MAX))


def load_saved_skin_tone_twins(settings_path: Path | None = None) -> tuple[int, int, int]:
    """The Twins and triplets sliders as the settings file keeps them: (same, inherit, random), each 0..100 in steps
    of 5; a value missing or not one of those is that slider's default (100, 0, 0)."""
    data = _read_settings_file(settings_path or local_settings_path())
    out = []
    for key, default in zip(SKIN_TONE_TWINS_KEYS, vf2_skin_tones.TWINS_DEFAULT):
        value = data.get(key, default)
        ok = (not isinstance(value, bool) and isinstance(value, int) and 0 <= value <= vf2_skin_tones.TWINS_MAX
              and value % vf2_skin_tones.TWINS_STEP == 0)
        out.append(value if ok else default)
    return tuple(out)


def save_saved_skin_tone_twins(weights, settings_path: Path | None = None) -> None:
    """Keep the Twins and triplets sliders in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    for key, value in zip(SKIN_TONE_TWINS_KEYS, weights):
        data[key] = int(value)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def skin_tone_twins_chances_text(weights) -> str:
    """The line beside the Twins and triplets sliders: each outcome's chance, slider / sum of the three."""
    same, inherit, random_ = vf2_skin_tones.twins_percentages(*weights)
    return T(SKIN_TONE_TWINS_CHANCES, same=same, inherit=inherit, random=random_)


def skin_tone_twins_slider_text(weight: int, share: int) -> str:
    """The words beside one Twins and triplets slider: its value and its chance now, e.g. "100 (33%)"."""
    return T("gui.skin_twins_share", "{weight} ({share}%)", weight=weight, share=share)


def load_saved_skin_tone_preference(settings_path: Path | None = None) -> int:
    """The Preferred skin tone the settings file keeps (0, no preference, when missing or not 0..10)."""
    data = _read_settings_file(settings_path or local_settings_path())
    return vf2_skin_tones.preference_from(data.get(SKIN_TONE_PREFERENCE_KEY, 0))


def save_saved_skin_tone_preference(value: int, settings_path: Path | None = None) -> None:
    """Keep the Preferred skin tone in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[SKIN_TONE_PREFERENCE_KEY] = vf2_skin_tones.preference_from(value)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Sharp Full Screen Picture (AI 4K Filter) (the Virtual Villagers Fun Patcher's, off by default; Owner's Defaults and
# Select All tick it) and every other picture setting live on the Upscaling tab and only there (the owner, 2026-12-11,
# as the Virtual Villagers Fun Patcher's Upscaling tab): Picture size (Off or Stretch to Screen), the AI 4K Filter's
# switch (the row's tick; the row is not on the Patches tab), its style and Strength, a place for HD art, and the live
# preview. Kept in the settings file and passed to the patcher, which writes them beside the DLL ("Sharp Picture.ini").
SHARP_PICTURE_SETTING_ID = "sharp_picture"
# The Upscaling tab (the owner, 2026-12-08: "I'd like options: Pixel-sharp / the 4k filter (rename to AI 4k filter) /
# the graphics replacement"; "how about putting the upscale stuff in a new patcher tab? settings for each game!!"):
# the styles, their words and the ini are the picture kit's (picture_kit/styles.py, the Fish and Plant Tycoon Fix
# Patcher's, byte for byte); the tab's layout is the Virtual Villagers Fun Patcher's. Upscaled Art is not offered: the
# owner, 2026-12-09: "hold on the upscale work until I say so".
SHARP_PICTURE_STYLE_KEY = "sharp_picture_style"
PICTURE_STYLES = tuple(style for style in picture_styles.STYLES if style[0] in patcher.SHARP_PICTURE_STYLES)
UPSCALING_TAB_INTRO = W("gui.upscaling.intro", "How the game's picture fills your window or screen, and how it is "
                        "drawn. Patch again after a change.")
# The AI 4K Filter's Strength (picture kit v5; the owner, 2026-12-09: "ok when you do the final release and any updates
# in place = 50% strength 4k filter."): 0..100 in steps of 5, 50 by default and in both presets.
SHARP_PICTURE_STRENGTH_KEY = "sharp_picture_strength"
PICTURE_STRENGTH_LABEL = picture_styles.STRENGTH_LABEL
# Picture size: two choices, one or the other (the owner, 2026-12-12: "i want two settings mutually exclusive: Stretch
# to Screen, and off"; "i want stretch to screen off in owners defaults"). Off keeps the game's own shape: the game as
# it is with the filter off (nothing installed), black bars at the sides with the filter on (Stretch=0). Stretch to
# Screen fills the screen with the filter on or off (Stretch=1); with the filter off it ships the companion in the
# kit's plain Pixel-Sharp style. Turning the filter on or off never changes it, and Off is never grayed out.
UPSCALING_FIT_LABEL = W("gui.upscaling.fit_label", "Picture size:")
UPSCALING_FIT_OFF = W("gui.upscaling.fit_off", "Off (the game keeps its own shape)")
UPSCALING_FIT_STRETCH = W("gui.upscaling.fit_stretch", "Stretch to Screen")
UPSCALING_FITS = (("off", UPSCALING_FIT_OFF), ("stretch", UPSCALING_FIT_STRETCH))
UPSCALING_FILTER_LABEL = W("gui.upscaling.filter_label", "AI 4K Filter (Sharp Full Screen Picture)")
UPSCALING_FILTER_NOTE = W("gui.upscaling.filter_note", "With the filter on, Off keeps the picture's shape with black "
                          "bars at the sides; Stretch to Screen fills the whole screen.")
UPSCALING_GAME_BOX = W("gui.upscaling.game_box", "Virtual Families 2")
# The picture kit's own words (src/picture_kit, copied byte for byte, so never edited here): the styles' names and
# lines and the Strength label, as window lines. tests/test_window_text.py checks each English is still the kit's. (The
# preview pane's words are the Translations template's `patch/preview.<key>` lines, through the pane's text= hook.)
UPSCALING_STYLE_WORDS = {
    picture_styles.AI_4K: (W("gui.upscaling.style.ai_4k", "AI 4K Filter"),
                           W("gui.upscaling.style.ai_4k_about", "The game's picture redrawn sharp and smooth by the AI "
                             "4K Filter as you play (the default).")),
    picture_styles.PIXEL_SHARP: (W("gui.upscaling.style.pixel_sharp", "Pixel-Sharp"),
                                 W("gui.upscaling.style.pixel_sharp_about", "Each game pixel a crisp square block, "
                                   "only the seams softened: the original art, big.")),
}
UPSCALING_STRENGTH_LABEL = W("gui.upscaling.strength_label", "Strength: lower keeps the original pixel art; higher is "
                             "smoother (more AI look)")
# Stretch to Screen without the filter installs Sharp Full Screen Picture's DLL, which needs Fix Vanilla Game Bugs
# (its mouse fix puts the mouse on the right spot). While what it needs is unticked, Stretch to Screen is grayed out
# with this note and Off is shown; the saved choice is kept, so ticking the patch again brings it back. A patch then
# uses Off and says so in the log; it never fails and never ticks the other patch (the owner, 2026-12-12: an option
# that needs a patch that is off is grayed out with a short note, and the build treats Picture size as Off).
UPSCALING_STRETCH_NEEDS_NOTE = W("gui.upscaling.stretch_needs_note",
                                 "Stretch to Screen needs {needs} (Patches tab).")
UPSCALING_TEXTS = (UPSCALING_TAB_INTRO, UPSCALING_FIT_LABEL, UPSCALING_FIT_OFF, UPSCALING_FIT_STRETCH,
                   UPSCALING_FILTER_LABEL, UPSCALING_FILTER_NOTE, UPSCALING_STRETCH_NEEDS_NOTE)
# The settings key every patcher shares ({game: "off" | "stretch"}); this patcher's one game.
UPSCALING_FITS_KEY = "upscaling_fits"
UPSCALING_GAME = "vf2"
# The key an older patcher kept the fit in ("bars" or "stretch", from the row's Settings... window): read, not written.
OLD_SHARP_PICTURE_FIT_KEY = "sharp_picture_fit"


def upscaling_fit_or_off(value) -> str:
    """A Picture size: "stretch" only when it says so, else "off" (an older "bars" is Off)."""
    return "stretch" if value == "stretch" else "off"


def load_saved_upscaling_fit(settings_path: Path | None = None) -> str:
    """The Picture size the settings file keeps ("upscaling_fits": {"vf2": "off" | "stretch"}). An older file has
    only "sharp_picture_fit": "stretch" is Stretch to Screen, "bars" (black bars) is Off."""
    data = _read_settings_file(settings_path or local_settings_path())
    saved = data.get(UPSCALING_FITS_KEY)
    if isinstance(saved, dict):
        return upscaling_fit_or_off(saved.get(UPSCALING_GAME))
    if isinstance(saved, str):
        return upscaling_fit_or_off(saved)
    return upscaling_fit_or_off(data.get(OLD_SHARP_PICTURE_FIT_KEY))


def save_saved_upscaling_fit(fit: str, settings_path: Path | None = None) -> None:
    """Keep the Picture size in the settings file (the older key is dropped; every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[UPSCALING_FITS_KEY] = {UPSCALING_GAME: upscaling_fit_or_off(fit)}
    data.pop(OLD_SHARP_PICTURE_FIT_KEY, None)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def upscaling_companion_needed(filter_on: bool, fit: str, hd_scale: int = 0) -> bool:
    """Whether the build installs Sharp Full Screen Picture's vf2sharp_b200.dll: the AI 4K Filter on, Stretch to
    Screen, or HD Graphics 2x or 4x."""
    return bool(filter_on) or fit == "stretch" or hd_scale > 0


def upscaling_style(filter_on: bool, chosen: str) -> str:
    """The style written: the chosen one with the filter on, else the kit's plain Pixel-Sharp (the game's own pixels
    made big, for Stretch to Screen without the filter)."""
    return patcher.offered_sharp_picture_style(chosen) if filter_on else picture_styles.PIXEL_SHARP


def upscaling_patcher_fit(fit: str) -> str:
    """The patcher's fit for a Picture size: "stretch" (Stretch=1), else "bars" (Off: the picture's own shape)."""
    return "stretch" if fit == "stretch" else "bars"


# HD Graphics (the Virtual Villagers Fun Patcher's row on its Upscaling tab, as the Virtual Families 1 Fun Patcher has
# it; the owner 2026-12-11: Disabled / 2x / 4x; Disabled by default, 4x in Owner's Defaults): the game drawn on the
# graphics card with its art made 2x or 4x (vf2sharp_b200.dll's HD renderer). Kept in the local settings file
# ("picture_hd": {"vf2": 0 | 2 | 4}, VV's key and shape) and written as HDScale= into "Sharp Picture.ini", with the art
# for that scale, when you patch. On, it ships Sharp Full Screen Picture's DLL even with the AI 4K Filter's switch off
# (as Stretch to Screen does).
PICTURE_HD_SETTING_KEY = "picture_hd"
PICTURE_HD_LABEL = W("gui.upscaling.hd_label", "HD Graphics:")
PICTURE_HD_CHOICES = ((0, W("gui.upscaling.hd_disabled", "Disabled")), (2, W("gui.upscaling.hd_2x", "2x HD Graphics")),
                      (4, W("gui.upscaling.hd_4x", "4x HD Graphics")))
PICTURE_HD_HELP = W("gui.upscaling.hd_help",
                    "Draws the game on your graphics card with its art redrawn at 2x or 4x the detail (the same sizes "
                    "on screen, sharper art). Disabled: the original art, with the AI 4K Filter as set above. With HD "
                    "Graphics on, the filter is used only if HD cannot start. 4x needs about 1 GB of graphics memory. "
                    "**Needs Fix Vanilla Game Bugs** (its full screen mouse fix puts clicks on the right spot of the "
                    "HD picture).")
UPSCALING_HD_NEEDS = W("gui.upscaling.hd_needs",
                       "HD Graphics (the Upscaling tab) needs {needs}: tick it on the Patches tab, or set HD Graphics "
                       "to Disabled. Nothing was written.")
# A scale whose art ships in zips of its own (the release's HD art over the size gate) and is not all in yet
# (offline_vf2_patcher.hd_art_missing): said under the choices, naming every zip of it, and HD stays off when you patch
# (the Run Log says so in offline_vf2_patcher.HD_ART_NOT_DOWNLOADED, the same English).
PICTURE_HD_NOT_DOWNLOADED = W("gui.upscaling.hd_not_downloaded", "{scale}x HD Graphics (art not downloaded: {parts})")
UPSCALING_TEXTS += (PICTURE_HD_LABEL, *(label for _value, label in PICTURE_HD_CHOICES), PICTURE_HD_HELP,
                    PICTURE_HD_NOT_DOWNLOADED)

# How much memory (RAM) the game needs, told in the question before a patch (the owner, 2026-12-30: "put a prompt in the
# patcher saying how much memory is required"; the Virtual Villagers Fun Patcher asks the same way). USE is what test
# copies used that day with Skin Tones and the other patches on (543 MB with HD Graphics off, 1180 MB at 2x, 1388 MB at 4x), rounded up.
# MOST adds the pictures HD Graphics may keep after a long time: its 1 GB budget at 4x; at 2x the whole art set and the
# 0.5 GB beside it (hd_fit_budget), so 2x can end up with more than 4x.
MEMORY_USE_GB = {0: 0.6, 2: 1.2, 4: 1.4}
MEMORY_MOST_GB = {0: 0.6, 2: 3.0, 4: 1.9}
MEMORY_SPARE_GB = 0.5                    # Windows and the graphics driver need some more while the game runs
MEMORY_NEED = W("gui.memory.need", "Memory (RAM) the game uses while you play with HD Graphics off: about {use} GB. "
                "Closing the game frees it all.")
MEMORY_NEED_HD = W("gui.memory.need_hd", "Memory (RAM) the game uses while you play with {hd}: about {use} GB, and up "
                   "to about {most} GB after a long time. Closing the game frees it all.")
MEMORY_PC = W("gui.memory.pc", "This PC has {total} GB, and {free} GB is free now.")
MEMORY_SHORT = W("gui.memory.short", "That may not be enough right now. Close other programs before you play.")
MEMORY_SHORT_HD = W("gui.memory.short_hd", "That may not be enough right now. Close other programs before you play, or "
                    "set HD Graphics to Disabled on the Upscaling tab.")
UPSCALING_TEXTS += (MEMORY_NEED, MEMORY_NEED_HD, MEMORY_PC, MEMORY_SHORT, MEMORY_SHORT_HD)


def pc_memory_gb() -> tuple[float, float] | None:
    """(this PC's memory, the memory free now) in GB; None when Windows does not say."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in ("total", "free", "total_page", "free_page", "total_virtual",
                                                    "free_virtual", "free_extended")]
    status = Status()
    status.length = ctypes.sizeof(status)
    try:
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
    except (AttributeError, OSError):
        return None
    return status.total / 2 ** 30, status.free / 2 ** 30


def memory_text(hd_scale: int, memory: tuple[float, float] | None) -> str:
    """The question's lines about memory, for this HD Graphics scale and this PC's (total, free) GB."""
    use, most = MEMORY_USE_GB[hd_scale], MEMORY_MOST_GB[hd_scale]
    lines = [T(MEMORY_NEED_HD, hd=T(dict(PICTURE_HD_CHOICES)[hd_scale]), use=f"{use:.1f}", most=f"{most:.1f}")
             if hd_scale else T(MEMORY_NEED, use=f"{use:.1f}")]
    if memory is not None:
        total, free = memory
        lines.append(T(MEMORY_PC, total=f"{total:.1f}", free=f"{free:.1f}"))
        if free < most + MEMORY_SPARE_GB:
            lines.append(T(MEMORY_SHORT_HD if hd_scale else MEMORY_SHORT))
    return "\n".join(lines)




def load_picture_hd(settings_path: Path | None = None) -> int:
    """The HD Graphics scale the local settings file keeps for this game; 0 (Disabled) for anything else or none."""
    saved = _read_settings_file(settings_path or local_settings_path()).get(PICTURE_HD_SETTING_KEY)
    return patcher.sharp_picture_hd_or_default(saved.get(UPSCALING_GAME) if isinstance(saved, dict) else None)


def save_picture_hd(scale: int, settings_path: Path | None = None) -> None:
    """Keep the HD Graphics scale in the local settings file (every other key, and other games', kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    saved = data.get(PICTURE_HD_SETTING_KEY)
    saved = dict(saved) if isinstance(saved, dict) else {}
    saved[UPSCALING_GAME] = patcher.sharp_picture_hd_or_default(scale)
    data[PICTURE_HD_SETTING_KEY] = saved
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_saved_sharp_picture_style(settings_path: Path | None = None) -> str:
    """The Upscaling tab's style the settings file keeps (the AI 4K Filter when it keeps none it offers)."""
    data = _read_settings_file(settings_path or local_settings_path())
    return patcher.offered_sharp_picture_style(data.get(SHARP_PICTURE_STYLE_KEY))


def picture_strength(value) -> int:
    """A Strength the Upscaling tab can hold: `value` to the nearest step of 5, kept to 0..100; 50 when it is no
    number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return picture_styles.STRENGTH_DEFAULT
    if number != number:       # NaN
        return picture_styles.STRENGTH_DEFAULT
    step = picture_styles.STRENGTH_STEP
    number = int(round(number / step)) * step
    return max(picture_styles.STRENGTH_MIN, min(picture_styles.STRENGTH_MAX, number))


def load_saved_sharp_picture_strength(settings_path: Path | None = None) -> int:
    """The AI 4K Filter's Strength the settings file keeps (50 when it keeps none or a bad one)."""
    data = _read_settings_file(settings_path or local_settings_path())
    return picture_styles.strength_or_default(data.get(SHARP_PICTURE_STRENGTH_KEY))


def save_saved_sharp_picture_strength(strength, settings_path: Path | None = None) -> None:
    """Keep the AI 4K Filter's Strength in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[SHARP_PICTURE_STRENGTH_KEY] = picture_strength(strength)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_saved_sharp_picture_style(style: str, settings_path: Path | None = None) -> None:
    """Keep the Upscaling tab's style in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[SHARP_PICTURE_STYLE_KEY] = patcher.offered_sharp_picture_style(style)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Check logs automatically (the Tools tab, under Check Saves & Logs / Repair Saves & Logs; the Virtual Villagers Fun
# Patcher's setting of that name, and the Virtual Families 1 patcher's): on by default, kept in the settings file and
# passed to the patcher, which writes it beside the Family History log's DLL (vf2checklogs.ini).
CHECK_LOGS_KEY = "check_logs_automatically"


def load_saved_check_logs(settings_path: Path | None = None) -> bool:
    """Whether the settings file keeps Check logs automatically on (on unless it says False)."""
    return _read_settings_file(settings_path or local_settings_path()).get(CHECK_LOGS_KEY) is not False


def save_saved_check_logs(on: bool, settings_path: Path | None = None) -> None:
    """Keep Check logs automatically in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[CHECK_LOGS_KEY] = bool(on)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Custom Save Folder (vf2_save_folder): the save roots the player picked for any copy (the Save Folder window), so the
# save tools find saves kept there too ("save_roots", as the Virtual Villagers patcher's settings).
SAVE_ROOTS_KEY = "save_roots"


def load_save_roots(settings_path: Path | None = None) -> list[str]:
    """The save roots the player picked for any copy, or []."""
    roots = _read_settings_file(settings_path or local_settings_path()).get(SAVE_ROOTS_KEY)
    return [r for r in roots if isinstance(r, str) and r.strip()] if isinstance(roots, list) else []


def save_save_roots(roots: list[str], settings_path: Path | None = None) -> None:
    """Keep the picked save roots in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[SAVE_ROOTS_KEY] = list(roots)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

# Game Mechanics' Browse... (the Virtual Villagers Fun Patcher's): the game's exe for each save folder, kept in the
# settings file ("game_mechanics_exes": {save folder: exe}), never in a save.
GAME_MECHANICS_EXES_KEY = "game_mechanics_exes"


def load_saved_game_mechanics_exes(settings_path: Path | None = None) -> dict[str, str]:
    """Game Mechanics' Browse... choices, or {}."""
    saved = _read_settings_file(settings_path or local_settings_path()).get(GAME_MECHANICS_EXES_KEY)
    if not isinstance(saved, dict):
        return {}
    return {k: v for k, v in saved.items() if isinstance(k, str) and isinstance(v, str) and v}


def save_saved_game_mechanics_exes(exes: dict[str, str], settings_path: Path | None = None) -> None:
    """Keep Game Mechanics' Browse... choices in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[GAME_MECHANICS_EXES_KEY] = {str(k): str(v) for k, v in exes.items()}
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# More Events' replacement chance (the owner, 2026-12-05: "Slider, 50% in OD"; the same rule as the Virtual Villagers
# patchers'): how often a natural Random Event is one of the added events instead, 0 to 100% in steps of 5, set in
# More Events' Settings... window, kept in the settings file and passed to the patcher, which writes it into "More
# Events.ini". Default Patches puts it back to 30 (Select All Patches leaves it as it is), Owner's Defaults sets 50.
MORE_EVENTS_SETTING_ID = "more_events"
MORE_EVENTS_REPLACE_KEY = "more_events_replace_percent"
MORE_EVENTS_REPLACE_LABEL = W("gui.more_events_replace_label", "Replacement chance")
MORE_EVENTS_SETTINGS_INTRO = W(
    "gui.more_events_settings_intro",
    "How often a natural Random Event is one of the added events instead, of the same kind (an Email Event for an "
    "Email Event, a Popup Event for a Popup Event). 0% never, 100% every time one can happen. Events you pick (Pick an "
    "Event, Roll the Dice, Custom Events) are never replaced. Used the next time you apply the patches.")
MORE_EVENTS_SETTINGS_NOTE = W("gui.more_events_settings_note",
                              "Default {default}%; Owner's Defaults {owners_default}%.")


def more_events_settings_note() -> str:
    """The line under More Events' Replacement chance: the two presets' numbers."""
    return T(MORE_EVENTS_SETTINGS_NOTE, default=vf2_more_events.REPLACE_PERCENT_DEFAULT,
             owners_default=vf2_more_events.REPLACE_PERCENT_OWNERS_DEFAULT)


def load_saved_more_events_replace_percent(settings_path: Path | None = None) -> int:
    """The replacement chance the settings file keeps, kept to 0..100 on a step of 5; 30 when missing or unreadable."""
    data = _read_settings_file(settings_path or local_settings_path())
    return vf2_more_events.replace_percent(data.get(MORE_EVENTS_REPLACE_KEY))


def save_saved_more_events_replace_percent(percent: int, settings_path: Path | None = None) -> None:
    """Keep the replacement chance in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[MORE_EVENTS_REPLACE_KEY] = vf2_more_events.replace_percent(percent)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# Content Filters (the row's Settings... window): the ticked filters, kept in the settings file and passed to the
# patcher, which writes them beside the Custom Events DLL. Custom Events' Settings window shows the player's events.
CONTENT_FILTERS_KEY = "content_filters"
CONTENT_FILTERS_SETTING_ID = "content_filters"
CUSTOM_EVENTS_SETTING_ID = "custom_events"
CONTENT_FILTERS_INTRO = W(
    "gui.content_filters_intro",
    "Tick the kinds of content to keep out. A game event whose own words or effects touch a ticked filter no longer "
    "happens (the ones it keeps out are named beside it). A custom event that touches one is left out, and a random "
    "outcome that alone touches one is dropped. Used only while Content Filters (and Custom Events) are ticked. Click "
    "Enable/Disable Patches again after changing them.")
CUSTOM_EVENTS_INTRO = W(
    "gui.custom_events_intro",
    "Write your own events in plain text files (.txt) in this folder: {folder}\n\nThe example file there (off) "
    "shows how. Every time you click Enable/Disable Patches the patcher checks each file and puts the events it "
    "accepts in the game: the store's Special Upgrades, Custom Events. Below is what it will do with each one.\n\n"
    "You can also write, edit and delete one-page events in the game, in the store's Custom Events window. Those are "
    "kept with your saves (Documents\\LDW\\<the game>\\Patcher\\Events), not in this "
    "folder, and are not listed below.")
# Custom Events' own switch, in its Settings... window: on by default, as the Virtual Villagers patcher's "Install my
# player events when patching"; kept in the settings file. Works while More Events is on.
CUSTOM_EVENTS_NATURAL_KEY = "custom_events_natural"
CUSTOM_EVENTS_NATURAL = W("gui.custom_events.natural", "My custom events also come by themselves")
CUSTOM_EVENTS_NATURAL_NOTE = W("gui.custom_events.natural_note",
    "More Events then draws from its own events and the ones in this folder; an event with a bigger draw weight comes "
    "more often. Events written in the game, and events with \"Natural: no\", come only when you pick them. An "
    "event that sets health to 0 (a death) can then come up without asking first; \"Natural: no\" in its file keeps it "
    "out. Patch again after a change.")
NEEDS_MORE_EVENTS = W("gui.custom_events.needs_more_events", "Needs More Events.")


def load_saved_custom_events_natural(settings_path: Path | None = None) -> bool:
    return _read_settings_file(settings_path or local_settings_path()).get(CUSTOM_EVENTS_NATURAL_KEY) is not False


def save_saved_custom_events_natural(on: bool, settings_path: Path | None = None) -> None:
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[CUSTOM_EVENTS_NATURAL_KEY] = bool(on)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# The Virtual Villagers patcher's Custom Island Event Library (vf2_custom_event_library): in Custom Events' Settings
# window and on the Tools tab, each with its "?".
CUSTOM_EVENT_LIBRARY_BUTTON = W("gui.custom_event_library_button", "Custom Event Library...")
# The owner (2026-12-04, for both Virtual Families patchers, as the Virtual Villagers Fun Patcher): every patch row with
# a Settings... button starts its description with a red bold line saying what its settings do. The window adds it
# (setting_important_line) and draws a bold part that starts with "IMPORTANT:" in red. Skin Tones' line is the owner's
# own words (2026-12-04): "IMPORTANT: Before patching, please check Settings beside this patch's name to configure how
# skin tones work in-game."
SETTINGS_IMPORTANT_PREFIX = "IMPORTANT:"
PATCH_ROW_BUTTON_STYLE = "PatchRow.TButton"
SETTINGS_IMPORTANT_COLOR = "#c00000"
SETTINGS_IMPORTANT_TEXT = W("gui.settings_important_text",
                            "IMPORTANT: Before patching, please check Settings beside this patch's name to {ending}.")
SETTINGS_IMPORTANT_ENDINGS = {
    "prices_slider": W("gui.important_ending.prices_slider", "set how much everything in the store costs"),
    "sickness_slider": W("gui.important_ending.sickness_slider", "set how often family members fall ill"),
    "food_eaten_slider": W("gui.important_ending.food_eaten_slider", "set how much food each meal takes"),
    "career_progress_slider": W("gui.important_ending.career_progress_slider", "set how fast careers progress"),
    "salary_slider": W("gui.important_ending.salary_slider", "set how much every salary pays"),
    "bank_interest_rate": W("gui.important_ending.bank_interest_rate", "set the bank's interest rate"),
    "food_gain_slider": W("gui.important_ending.food_gain_slider", "set how much food each food source gives"),
    "age_speed_slider": W("gui.important_ending.age_speed_slider", "set how fast family members age"),
    "skill_success_slider": W("gui.important_ending.skill_success_slider",
                              "set how often skill and career practice succeeds"),
    "event_frequency_slider": W("gui.important_ending.event_frequency_slider", "choose how often Random Events come"),
    "collectible_frequency_slider": W("gui.important_ending.collectible_frequency_slider",
                                      "choose how often collectibles come"),
    CONTENT_FILTERS_SETTING_ID: W("gui.important_ending.content_filters", "choose which kinds of content to keep out"),
    CUSTOM_EVENTS_SETTING_ID: W("gui.important_ending.custom_events", "see which of your own events go in the game"),
    SKIN_TONES_SETTING_ID: W("gui.important_ending.skin_tones", "configure how skin tones work in-game"),
    MORE_EVENTS_SETTING_ID: W("gui.important_ending.more_events", "choose how often its events replace the game's own"),
}


def setting_important_line(setting_id: str) -> str:
    """The bold IMPORTANT line at the start of a Settings... row's description ("" for any other row)."""
    ending = SETTINGS_IMPORTANT_ENDINGS.get(setting_id)
    return f"**{T(SETTINGS_IMPORTANT_TEXT, ending=T(ending))}** " if ending else ""


# The Virtual Villagers Fun Patcher's red warnings on its Pick Island Event / Custom Island Events row (src/
# vv_fun_patcher_gui.py, ISLAND_EVENT_ADVISORY_PICK and _CUSTOM, the owner's words of 2026-11-15), adapted to Virtual
# Families 2 (the area 1 spec, 2026-12-11: "event" for "island event", "family member" for "villager"). Virtual
# Families has no event safeguards to ignore; what Pick an Event's override can do instead is said. Drawn bold and red
# (SETTINGS_IMPORTANT_COLOR) at the start of the row's description, as the IMPORTANT line is.
SETTINGS_WARNING_PREFIX = "Warning:"
PICK_EVENT_SETTING_ID = "pick_an_event"
SETTINGS_ROW_WARNINGS = {
    PICK_EVENT_SETTING_ID: W(
        "gui.event_pick_warning",
        "Warning: with Pick an Event's override, a picked event happens even when the game would not run it right "
        "now. It happens with the family members your family has: it may not make story sense, and its effects "
        "happen as the event says."),
    CUSTOM_EVENTS_SETTING_ID: W(
        "gui.custom_events_warning",
        "Warning: player-created events may contain sensitive subjects. Their content and outcomes depend on the "
        "creator; review custom events before enabling them."),
}


def setting_warning_line(setting_id: str) -> str:
    """The bold red warning at the start of a picked or custom events row's description ("" for any other row)."""
    warning = SETTINGS_ROW_WARNINGS.get(setting_id)
    return f"**{T(warning)}** " if warning else ""


def load_saved_content_filters(settings_path: Path | None = None) -> set[str]:
    """The Content Filters the settings file keeps (["F03", ...]); unknown ids are dropped."""
    data = _read_settings_file(settings_path or local_settings_path())
    saved = data.get(CONTENT_FILTERS_KEY)
    return {f for f in saved if f in vf2_custom_events.FILTERS} if isinstance(saved, list) else set()


def save_saved_content_filters(ticked: set[str], settings_path: Path | None = None) -> None:
    """Keep the Content Filters in the settings file (every other key is kept)."""
    path = settings_path or local_settings_path()
    data = _read_settings_file(path)
    data[CONTENT_FILTERS_KEY] = [f for f in vf2_custom_events.FILTER_IDS if f in ticked]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_saved_paths(
    *,
    vanilla_game_dir: str | None = None,
    modded_output_parent_dir: str | None = None,
    modded_output_dir: str | None = None,
    settings_path: Path | None = None,
) -> None:
    path = settings_path or local_settings_path()
    # The other keys (the Difficulty Sliders' numbers) stay as they are.
    data = {key: value for key, value in _read_settings_file(path).items()
            if key not in ("vanilla_game_dir", "modded_output_parent_dir", "modded_output_dir")}
    data.update(load_saved_paths(path))
    vanilla = clean_path_text(vanilla_game_dir)
    parent = clean_path_text(modded_output_parent_dir)
    output = clean_path_text(modded_output_dir)
    if vanilla:
        data["vanilla_game_dir"] = vanilla
    if parent:
        data["modded_output_parent_dir"] = parent
    if output:
        data["modded_output_dir"] = output
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def markup_segments(text: str) -> list[tuple[str, bool]]:
    """Return (text, bold) spans for a tiny **bold** markup subset."""
    spans: list[tuple[str, bool]] = []
    pos = 0
    bold = False
    for match in re.finditer(r"\*\*", text):
        if match.start() > pos:
            spans.append((text[pos:match.start()], bold))
        bold = not bold
        pos = match.end()
    if pos < len(text):
        spans.append((text[pos:], bold))
    return spans


def categorized_settings(
    settings: dict[str, patcher.PatchSetting],
) -> list[tuple[str, str, str, list[patcher.PatchSetting]]]:
    grouped: dict[str, list[patcher.PatchSetting]] = {key: [] for key, _label, _color in SETTING_CATEGORIES}
    grouped["other"] = []
    for setting in settings.values():
        category = (setting.category or "main").lower()
        if category not in grouped:
            category = "other"
        grouped[category].append(setting)

    rows: list[tuple[str, str, str, list[patcher.PatchSetting]]] = []
    for key, label, color in SETTING_CATEGORIES:
        if grouped[key]:
            rows.append((key, label, color, grouped[key]))
    if grouped["other"]:
        rows.append(("other", OTHER_CATEGORY, "#000000", grouped["other"]))
    return rows


def setting_ids_for_category(settings: dict[str, patcher.PatchSetting], category: str) -> list[str]:
    normalized = category.lower()
    return [
        setting.id
        for setting in settings.values()
        if (setting.category or "main").lower() == normalized
    ]


def manifest_build_label(manifest: dict[str, object]) -> str:
    for value in (
        manifest.get("version"),
        manifest.get("build"),
        manifest.get("build_label"),
        manifest.get("name"),
    ):
        if isinstance(value, str):
            match = re.search(r"\bB\d+\b", value, re.IGNORECASE)
            if match:
                return match.group(0).upper()
    output = manifest.get("output")
    if isinstance(output, dict):
        for key in ("default_exe_name", "default_folder_name"):
            value = output.get(key)
            if isinstance(value, str):
                match = re.search(r"\bB\d+\b", value, re.IGNORECASE)
                if match:
                    return match.group(0).upper()
    return ""


def estimate_wrapped_lines(text: str, pixel_width: int, measure_text: object) -> int:
    width = max(1, int(pixel_width))
    lines = 0
    for paragraph in text.splitlines() or [""]:
        if not paragraph:
            lines += 1
            continue
        line_width = 0
        tokens = re.findall(r"\S+\s*", paragraph)
        if not tokens:
            lines += 1
            continue
        for token in tokens:
            token_width = max(1, int(measure_text(token)))
            stripped_width = max(1, int(measure_text(token.strip() or token)))
            if line_width and line_width + token_width > width:
                lines += 1
                line_width = stripped_width
            else:
                line_width += token_width
            if line_width > width:
                extra_lines = max(0, math.ceil(line_width / width) - 1)
                lines += extra_lines
                line_width = line_width - (extra_lines * width)
        lines += 1
    return max(1, lines)


def build_apply_namespace(
    *,
    game_dir: str,
    manifest: str,
    backup_dir: str | None = None,
    log: str | None = None,
    output_dir: str | None = None,
    output_parent_dir: str | None = None,
    dry_run: bool = False,
    settings: dict[str, patcher.PatchSetting] | None = None,
    selected_settings: set[str] | None = None,
    slider_values: dict[str, int | float] | None = None,
    skin_tone_preference: int | None = None,
    skin_tone_random_inheritance: int | None = None,
    skin_tone_twins: tuple[int, int, int] | None = None,
    content_filters: set[str] | None = None,
    sharp_picture_fit: str | None = None,
    check_logs_automatically: bool | None = None,
    sharp_picture_style: str | None = None,
    more_events_replace_percent: int | None = None,
    custom_events_natural: bool | None = None,
    sharp_picture_strength: int | None = None,
    sharp_picture_hd: int | None = None,
) -> Namespace:
    settings = settings or {}
    selected_settings = selected_settings or set()
    unknown = sorted(selected_settings - set(settings))
    if unknown:
        raise patcher.PatchError(f"Unknown selected setting(s): {', '.join(unknown)}")
    blocked = [settings[setting_id] for setting_id in sorted(selected_settings) if settings[setting_id].blocked]
    if blocked:
        details = ", ".join(f"{setting.id}: {setting.readiness_reason}" for setting in blocked)
        raise patcher.PatchError(f"Cannot select blocked setting(s): {details}")
    return Namespace(
        game_dir=optional_path(game_dir),
        manifest=required_path(manifest, "Patch manifest"),
        output_dir=optional_path(output_dir),
        output_parent_dir=optional_path(output_parent_dir),
        backup_dir=optional_path(backup_dir),
        log=optional_path(log),
        dry_run=bool(dry_run),
        enable=sorted(selected_settings) or None,
        disable=None,
        enable_all=False,
        disable_all=bool(settings),
        progress_callback=None,
        # Each Difficulty Slider's number by its row (1 when none was chosen); used only while the row is ticked.
        slider_values={
            slider.setting_id: (slider_values or {}).get(slider.key, slider.default_number)
            for slider in difficulty_sliders.SLIDERS
        },
        # Skin Tones' Preferred skin tone (0 none, 1..10); written beside its DLL only while Skin Tones is ticked.
        skin_tone_preference=skin_tone_preference,
        # Skin Tones' Random Inheritance chance (0 off, 1..100); written beside its DLL only while Skin Tones is ticked.
        skin_tone_random_inheritance=skin_tone_random_inheritance,
        # Skin Tones' Twins and triplets sliders (same, inherit, random); written beside its DLL only while Skin Tones
        # is ticked.
        skin_tone_twins=None if skin_tone_twins is None else list(skin_tone_twins),
        # The Content Filters ticked in their Settings window (None keeps the folder's own); used only while Content
        # Filters is ticked. Custom Events' folder is the patcher's own.
        content_filters=None if content_filters is None else [f for f in vf2_custom_events.FILTER_IDS
                                                              if f in content_filters],
        custom_events_dir=None,
        # Sharp Full Screen Picture (AI 4K Filter)'s fit, bars or stretch, and the Upscaling tab's style (None keeps the
        # folder's own); written beside its DLL ("Sharp Picture.ini") only while the row is ticked.
        sharp_picture_fit=sharp_picture_fit,
        sharp_picture_style=None if sharp_picture_style is None else picture_styles.style_or_default(sharp_picture_style),
        # and the AI 4K Filter's Strength, 0..100 in steps of 5 (None keeps the folder's own)
        sharp_picture_strength=None if sharp_picture_strength is None else picture_strength(sharp_picture_strength),
        # HD Graphics: 0 Disabled, 2 or 4 (Sharp Picture.ini HDScale=, with the art); None keeps what the folder holds.
        sharp_picture_hd=None if sharp_picture_hd is None else patcher.sharp_picture_hd_or_default(sharp_picture_hd),
        # Check logs automatically, "on" / "off" (None keeps the folder's own; on when it has none); written beside the
        # Family History log's DLL while that row is ticked.
        check_logs_automatically=(None if check_logs_automatically is None
                                  else "on" if check_logs_automatically else "off"),
        # More Events' replacement chance, 0..100 in steps of 5 (None keeps the folder's own); written into More
        # Events.ini only while the row is ticked.
        more_events_replace_percent=None if more_events_replace_percent is None
        else vf2_more_events.replace_percent(more_events_replace_percent),
        custom_events_natural=None if custom_events_natural is None else "on" if custom_events_natural else "off",
    )


def setting_closure_maps(
    manifest: dict[str, object],
    settings: dict[str, patcher.PatchSetting],
) -> tuple[dict[str, frozenset[str]], dict[str, frozenset[str]]]:
    """(transitive prerequisites, informational settings) for a loaded manifest.

    A manifest the engine would reject yields empty maps, so the checkboxes
    behave as independent toggles exactly as before and apply reports the error.
    """
    try:
        direct = patcher.setting_dependencies(manifest, settings)
        informational = patcher.informational_settings(manifest, settings)
    except patcher.PatchError:
        return {}, {}
    prerequisites: dict[str, frozenset[str]] = {}
    for setting_id in settings:
        seen: set[str] = set()
        stack = list(direct.get(setting_id, ()))
        while stack:
            other = stack.pop()
            if other in seen or other == setting_id:
                continue
            seen.add(other)
            stack.extend(direct.get(other, ()))
        prerequisites[setting_id] = frozenset(seen)
    return prerequisites, informational


def _setting_labels(setting_ids: frozenset[str], settings: dict[str, patcher.PatchSetting]) -> str:
    """The patches' names, as the window shows them."""
    return ", ".join(setting_label(settings[other]) if other in settings else other for other in sorted(setting_ids))


def requires_note(prerequisites: frozenset[str], settings: dict[str, patcher.PatchSetting]) -> str:
    if not prerequisites:
        return ""
    return " **" + T("gui.requires_note", "Requires: {patches}.", patches=_setting_labels(prerequisites, settings)) \
        + "**"


def informational_setting_note(prerequisites: frozenset[str], settings: dict[str, patcher.PatchSetting]) -> str:
    if prerequisites:
        return "**" + T("gui.built_in_note", "Built into the patched game executable, so it cannot be switched off "
                        "separately; it is included whenever {patches} is ticked.",
                        patches=_setting_labels(prerequisites, settings)) + "**"
    return "**" + T("gui.always_on_note", "Always on: no file in this build is controlled by this setting on its "
                    "own.") + "**"


def build_restore_namespace(*, backup_dir: str, game_dir: str | None = None, log: str | None = None) -> Namespace:
    return Namespace(
        backup_dir=required_path(backup_dir, "Backup directory"),
        game_dir=optional_path(game_dir),
        log=optional_path(log),
    )


def restore_destination_text(backup_dir: str) -> str:
    """' (<folder>)' naming where a backup restores to, or '' if the backup cannot be read."""
    try:
        recorded = patcher.read_json(Path(backup_dir) / patcher.BACKUP_MANIFEST).get("game_dir")
    except (patcher.PatchError, OSError, ValueError, AttributeError):
        return ""
    return f" ({recorded})" if recorded else ""


class RouterLines(logging.Handler):
    """The save-folder router's lines (vf2_save_layout.LOG: a writer wrote a file in the older place because a link
    is on the way to the save's own place, vf2_save_layout.log_written) in the Run Log of the window built last. Only
    the main thread changes the Run Log: a line logged on another thread waits here until the next Run Log line."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.window = None
        self.waiting: queue.SimpleQueue[str] = queue.SimpleQueue()

    def emit(self, record: logging.LogRecord) -> None:
        self.waiting.put(self.format(record) + "\n")
        if self.window is not None and threading.current_thread() is threading.main_thread():
            with contextlib.suppress(tk.TclError):              # the window was closed meanwhile
                self.window._append_log("")

    def take(self) -> str:
        """Every line waiting, in order, as one text ('' when none)."""
        lines = []
        with contextlib.suppress(queue.Empty):
            while True:
                lines.append(self.waiting.get_nowait())
        return "".join(lines)


ROUTER_LINES = RouterLines()


def show_router_lines(window) -> None:
    """From now on the router's lines go to ``window``'s Run Log (its _append_log)."""
    ROUTER_LINES.window = window
    if ROUTER_LINES not in vf2_save_layout.LOG.handlers:
        vf2_save_layout.LOG.addHandler(ROUTER_LINES)


# How often the main thread pumps the event loop while a worker runs. Small
# enough that the bar animates smoothly, large enough not to spin the CPU.
WAIT_POLL_SECONDS = 0.03
# How often the main thread looks for what a patching run's worker thread handed it (_drain_worker_inbox).
WORKER_POLL_MS = 50

# How long to keep retrying the modal grab before giving up loudly.
GRAB_TIMEOUT_SECONDS = 2.0


SETTINGS_ROW_MAX_HEIGHT = 4000  # px: the tallest one row may be, far below Windows' 32,767 px window limit


@dataclass
class SettingsRow:
    """One row of the Patch Settings page: a category heading, a warning, the difficulty presets line or a patch
    (``setting_id`` set). ``category`` is the category key, so a search box can filter rows by setting or category."""
    widget: tk.Widget
    item: int
    kind: str
    setting_id: str | None = None
    category: str | None = None
    pady: tuple[int, int] = (0, 0)
    stretch: bool = True
    visible: bool = True


class SettingsRowStack:
    """The Patch Settings page with no height limit: every row is its own small window on the canvas, stacked top to
    bottom by its own height, instead of one frame holding every row. A Tk frame (a Windows window) taller than
    32,767 px paints blank, so one frame for every row put a ceiling on how many patches the page could hold; the
    canvas's own coordinates have no such ceiling, and Tk maps only the rows in view (each row is a few hundred px at
    most), so any number of rows fits. ``set_filter`` hides rows that do not match without rebuilding them."""

    def __init__(self, canvas: tk.Canvas) -> None:
        self.canvas = canvas
        self.rows: list[SettingsRow] = []
        self.width = 1
        self._pending: str | None = None
        self.content_height = 0

    def add(self, widget: tk.Widget, *, kind: str = "row", setting_id: str | None = None,
            category: str | None = None, pady: tuple[int, int] = (0, 0), stretch: bool = True) -> SettingsRow:
        item = self.canvas.create_window(0, 0, window=widget, anchor="nw")
        if stretch:
            self.canvas.itemconfigure(item, width=self.width)
        row = SettingsRow(widget, item, kind, setting_id, category, pady, stretch)
        self.rows.append(row)
        widget.bind("<Configure>", lambda _event: self.schedule_layout(), add="+")
        self.schedule_layout()
        return row

    def clear(self) -> None:
        for row in self.rows:
            self.canvas.delete(row.item)
            with contextlib.suppress(tk.TclError):
                row.widget.destroy()
        self.rows = []
        self.layout()
        self.canvas.yview_moveto(0)

    def set_width(self, width: int) -> None:
        self.width = max(1, int(width))
        for row in self.rows:
            if row.stretch:
                self.canvas.itemconfigure(row.item, width=self.width)
        self.schedule_layout()

    def set_filter(self, keep=None) -> None:
        """Show only the rows ``keep(row)`` accepts (None shows every row)."""
        for row in self.rows:
            row.visible = True if keep is None else bool(keep(row))
        self.layout()
        self.canvas.yview_moveto(0)

    def schedule_layout(self) -> None:
        if self._pending is None:
            with contextlib.suppress(tk.TclError):
                self._pending = idle_until_destroyed(self.canvas, self.layout)

    def layout(self) -> None:
        self._pending = None
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return
        y = 0
        for row in self.rows:
            if not row.visible:
                self.canvas.itemconfigure(row.item, state="hidden")
                continue
            y += row.pady[0]
            self.canvas.itemconfigure(row.item, state="normal")
            self.canvas.coords(row.item, 0, y)
            with contextlib.suppress(tk.TclError):
                y += row.widget.winfo_reqheight()
            y += row.pady[1]
        self.content_height = y
        self.canvas.configure(scrollregion=(0, 0, self.width, max(1, y)))


class WaitWindow(tk.Toplevel):
    """A modal wait popup with a moving progress bar.

    Ported from the Virtual Villagers Fun Patcher (src/vv_fun_patcher_gui.py,
    class WaitWindow and App._run_with_wait) at the owner's request, who
    prefers its behaviour to the status line this replaces.

    Why a window with a bar rather than a label: the patcher copies whole game
    folders and renders patched bytes, and when that runs on the Tk main thread
    the window stops repainting and Windows relabels it "(Not Responding)".
    Nothing is wrong when that happens, but it reads as a crash. This gives the
    wait a face that says otherwise.
    """

    def __init__(self, parent: tk.Misc, title: str, message: str, modal: bool = True) -> None:
        super().__init__(parent)
        self._modal = modal
        self.title(title)
        # The X does nothing on purpose: the work cannot be cancelled part way
        # without leaving a half-copied game folder behind.
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        # Both scroll bars, always shown, and resizable (the owner, 2026-12-12: every window).
        frame = scroll_both.scroll_window(self, padding=28)
        ttk.Label(frame, text=message, justify="center").pack()
        self._bar = ttk.Progressbar(frame, mode="indeterminate", length=300)
        self._bar.pack(pady=(18, 0))
        self._bar.start(12)
        if modal:
            self.transient(parent)
        self._center(parent)
        if modal:
            self._take_grab()
        with contextlib.suppress(tk.TclError):
            self.update()

    def _center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        width, height = self.winfo_width(), self.winfo_height()
        try:
            viewable = bool(parent.winfo_viewable())
        except tk.TclError:
            viewable = False
        if viewable:
            # Deliberately NOT clamped to zero. On a monitor left of or above
            # the primary one these coordinates are legitimately negative, and
            # clamping would throw the popup onto the primary display while it
            # holds a modal grab -- the app would look frozen with the
            # explanation on another screen.
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        else:
            # No parent to sit on, so centre on the primary screen. Here a
            # negative value would mean off-screen, so clamp.
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"+{x}+{y}")

    def _take_grab(self) -> None:
        """Grab input, retrying until the window manager has mapped us.

        The grab is what stops a second click on Apply starting a second patch
        worker against the same output folder, so a silently-failed grab is
        not acceptable -- it leaves the controls live.

        grab_set() raises TclError while the window is not yet viewable, and
        wait_visibility() is the obvious fix but blocks forever when the
        window never becomes viewable, which is exactly what happens when the
        parent is withdrawn. So this retries against a deadline and gives up
        loudly rather than either hanging or continuing ungrabbed.
        """
        deadline = time.monotonic() + GRAB_TIMEOUT_SECONDS
        while True:
            try:
                self.grab_set()
                return
            except tk.TclError:
                if time.monotonic() >= deadline:
                    raise
                with contextlib.suppress(tk.TclError):
                    self.update()
                time.sleep(WAIT_POLL_SECONDS)

    def close(self) -> None:
        with contextlib.suppress(tk.TclError):
            self._bar.stop()
        if self._modal:
            with contextlib.suppress(tk.TclError):
                self.grab_release()
        with contextlib.suppress(tk.TclError):
            self.destroy()


#  The patcher's windows, as the Virtual Villagers Fun Patcher's (src/vv_fun_patcher_gui.py): every window gets
#  Minimize and Maximize, and a dialog holds the patcher the Windows way -- every other window of the patcher is
#  disabled while it is open -- instead of with a Tk grab, which would stop the dialog from being minimized.


def _window_buttons(event) -> None:
    """Every window the patcher opens gets Minimize and Maximize.  Windows draws a window kept above its parent
    (transient) without them, so they are put back on its frame."""
    window = event.widget
    if not isinstance(window, tk.Toplevel) or sys.platform != "win32" or getattr(window, "_vf_buttons", False):
        return
    window._vf_buttons = True                   # once per window: changing the frame maps it again

    def add() -> None:
        try:
            if window.overrideredirect():
                return
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = user32.GetAncestor(window.winfo_id(), 2)            # the window's own frame (GA_ROOT)
            if not hwnd:
                return
            style = user32.GetWindowLongW(hwnd, -16)                  # GWL_STYLE
            wanted = style | 0x00020000 | 0x00010000                  # WS_MINIMIZEBOX | WS_MAXIMIZEBOX
            if wanted != style:
                user32.SetWindowLongW(hwnd, -16, wanted)
                user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
            owner = getattr(window, "_vf_owner", None)
            if getattr(window, "_vf_disabled", None) is not None and owner is not None and owner.winfo_exists():
                _owned_by(window, owner)        # Tk drops the owner when the transient is cleared
        except (tk.TclError, OSError, AttributeError):
            pass                                # a window without its buttons is still a window
    # Tk ignores Minimize on a window kept above another (transient), so to Tk the patcher's windows are
    # ordinary ones; _hold makes a dialog's window its owner's in Windows' own terms, which keeps it above.
    try:
        master = window.transient()
        if master:
            window._vf_owner = window.nametowidget(str(master)).winfo_toplevel()
            window.wm_transient("")
            window.update_idletasks()
            if getattr(window, "_vf_disabled", None) is not None:
                _owned_by(window, window._vf_owner)
            else:
                _follow_owner(window, window._vf_owner)
    except (tk.TclError, KeyError, OSError, AttributeError):
        pass
    # Cancelled if the window closes first: an after() left on a closed window runs a command Tk has already deleted,
    # a Tcl background error ("invalid command name ...add").
    jobs = [window.after_idle(add), window.after(150, add), window.after(600, add)]

    def closed(event) -> None:
        if event.widget is not window:
            return                              # one of its widgets, not the window
        while jobs:
            with contextlib.suppress(tk.TclError):
                window.after_cancel(jobs.pop())
    window.bind("<Destroy>", closed, add="+")


_TK_GRAB_SET, _TK_GRAB_RELEASE = tk.Misc.grab_set, tk.Misc.grab_release


def _app_windows(widget) -> list:
    """The patcher's own windows: the main one and every Toplevel under it."""
    root = widget._root()
    out = [root]
    todo = list(root.winfo_children())
    while todo:
        w = todo.pop()
        if isinstance(w, tk.Toplevel):
            out.append(w)
        todo.extend(w.winfo_children())
    return out


def _follow_owner(window, owner) -> None:
    """A window kept above another but not holding it (How to Use) hides when that window is minimized and comes
    back with it, without being owned in Windows' terms (which would take its own Minimize away)."""
    def hidden(event) -> None:
        if event.widget is not owner:
            return
        try:
            if owner.state() == "iconic" and window.winfo_exists() and window.state() == "normal":
                window.withdraw()
                window._vf_followed = True
        except tk.TclError:
            pass

    def shown(event) -> None:
        if event.widget is not owner:
            return
        try:
            if getattr(window, "_vf_followed", False) and window.winfo_exists():
                window._vf_followed = False
                window.deiconify()
        except tk.TclError:
            pass

    bound = [(owner, "<Unmap>", owner.bind("<Unmap>", hidden, add="+")),
             (owner, "<Map>", owner.bind("<Map>", shown, add="+"))]

    def gone(event) -> None:
        if event.widget is window:
            for widget, sequence, funcid in bound:
                _unbind_one(widget, sequence, funcid)

    window.bind("<Destroy>", gone, add="+")


def _owned_by(top, owner) -> None:
    """Make `owner` the dialog's owner in Windows' own terms: Windows keeps the dialog above it and hides and
    shows it with its owner, while Tk, which ignores Minimize on its transients, still lets it minimize."""
    import ctypes
    user32 = ctypes.windll.user32
    user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    top.update_idletasks()
    hwnd = user32.GetAncestor(top.winfo_id(), 2)
    owner_hwnd = user32.GetAncestor(owner.winfo_id(), 2)
    if hwnd and owner_hwnd:
        user32.SetWindowLongPtrW(hwnd, -8, owner_hwnd)              # GWLP_HWNDPARENT: the owner


def _hold_windows(self) -> None:
    """grab_set for a dialog the way Windows holds windows (Tk refuses to minimize anything while a Tk grab is in
    effect): every other window of the patcher is disabled, as Tk's grab blocked them all, each counting the
    dialogs holding it and enabled again when the last one goes."""
    top = self.winfo_toplevel()
    if top is top._root() or top.master is None:
        return _TK_GRAB_SET(self)
    if getattr(top, "_vf_disabled", None) is not None:
        return None                             # already holding (taken back after a "Please wait")
    owner = top.master.winfo_toplevel()
    disabled = []
    for w in _app_windows(top):
        if w is top:
            continue
        try:
            if not w.winfo_exists():
                continue
            w._vf_held = getattr(w, "_vf_held", 0) + 1
            w.wm_attributes("-disabled", True)
            disabled.append(w)
        except tk.TclError:
            pass
    top._vf_disabled = disabled
    top._vf_bindings = []
    if getattr(top, "_vf_owner", None) is None:
        top._vf_owner = owner                   # _window_buttons keeps it owned as it settles
    try:
        _owned_by(top, owner)
    except (OSError, AttributeError, tk.TclError):
        pass
    top._vf_bindings.append((top, "<Destroy>", top.bind(
        "<Destroy>", lambda e: _let_go(top) if e.widget is top else None, add="+")))
    _minimize_together(top, owner)
    return None                                 # focus is left as it is, as Tk's grab left it


def _unbind_one(widget, sequence: str, funcid: str) -> None:
    """Remove one binding: `unbind(sequence, funcid)` removes them all on older Pythons."""
    try:
        script = widget.tk.call("bind", widget._w, sequence)
        kept = "\n".join(line for line in str(script).split("\n") if funcid not in line)
        widget.tk.call("bind", widget._w, sequence, kept)
        widget.deletecommand(funcid)
    except tk.TclError:
        pass


def _let_go(top) -> None:
    disabled = getattr(top, "_vf_disabled", None)
    if disabled is None:
        return
    top._vf_disabled = None
    for widget, sequence, funcid in getattr(top, "_vf_bindings", []):
        if widget is not top:                   # the dialog's own go with it
            _unbind_one(widget, sequence, funcid)
    top._vf_bindings = []
    for w in disabled:
        try:
            w._vf_held = max(0, getattr(w, "_vf_held", 1) - 1)
            if not w._vf_held and w.winfo_exists():
                w.wm_attributes("-disabled", False)
        except tk.TclError:
            pass
    try:
        owner = top.master.winfo_toplevel()
        if owner.winfo_exists():
            if owner.state() == "iconic":
                owner.deiconify()
            owner.lift()
    except tk.TclError:
        pass


def _release_windows(self) -> None:
    top = self.winfo_toplevel()
    if getattr(top, "_vf_disabled", None) is not None:
        _let_go(top)
    else:
        _TK_GRAB_RELEASE(self)


def _minimize_together(top, owner) -> None:
    """A held dialog minimized minimizes its owner (so no disabled window is left on screen), and the owner
    restored brings the dialog back."""
    def unmapped(event) -> None:
        if event.widget is not top:
            return
        try:
            if top.state() == "iconic" and owner.state() != "iconic":
                owner.iconify()
        except tk.TclError:
            pass

    def mapped(event) -> None:
        if event.widget is not owner:
            return
        try:
            if getattr(top, "_vf_disabled", None) is not None and top.winfo_exists() and top.state() == "iconic":
                top.deiconify()
                top.lift()
        except tk.TclError:
            pass

    top._vf_bindings.append((top, "<Unmap>", top.bind("<Unmap>", unmapped, add="+")))
    top._vf_bindings.append((owner, "<Map>", owner.bind("<Map>", mapped, add="+")))


def install_window_behaviour(root: tk.Misc) -> None:
    """Minimize and Maximize on every window, and dialogs that hold the patcher the Windows way."""
    root.bind_class("Toplevel", "<Map>", _window_buttons, add="+")
    if sys.platform == "win32":
        tk.Misc.grab_set, tk.Misc.grab_release = _hold_windows, _release_windows


def with_pip_command(text: str, python: str | None = None) -> str:
    """The preview's numpy note with a command that works here: this very Python's pip, never whichever "pip" the PATH
    has, if any. As PowerShell (Windows' Terminal) takes it: a path with a space is quoted after "&"."""
    python = python or sys.executable or "python"
    if python.lower().endswith("pythonw.exe"):
        python = python[:-len("w.exe")] + ".exe"
    return text.replace("pip install numpy", (f'& "{python}"' if " " in python else python) + " -m pip install numpy")


class VF2PatcherGUI(ToolsTabMixin):
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root._vf2_run_log = self._append_log      # vf2_reconcile_view.RUN_LOG: a report refused for a link
        install_window_behaviour(root)
        self.root.title(T(APP_DISPLAY_NAME))
        self.root.geometry("920x720")
        self.root.minsize(760, 560)

        self.game_dir_var = tk.StringVar()
        self.manifest_var = tk.StringVar()
        self.backup_dir_var = tk.StringVar()
        self.output_parent_dir_var = tk.StringVar()
        self.output_dir_var = tk.StringVar()
        self.log_path_var = tk.StringVar()
        self.restore_backup_var = tk.StringVar()
        self.restore_log_var = tk.StringVar()
        self.status_var = tk.StringVar(value=T("gui.status_start", "Choose a vanilla VF2 folder, or choose an existing "
                                                "modded output folder, plus a patch manifest."))
        self.version_var = tk.StringVar(value=T("gui.build_not_loaded", "Build: not loaded"))

        self.settings: dict[str, patcher.PatchSetting] = {}
        self.setting_vars: dict[str, tk.BooleanVar] = {}
        # Derived from the loaded manifest's records (see setting_closure_maps).
        self.setting_prerequisites: dict[str, frozenset[str]] = {}
        self.informational_settings: dict[str, frozenset[str]] = {}
        self._syncing_settings = False
        # Settings unticked only because a prerequisite is off; ticking that prerequisite ticks them again.
        self._auto_unticked: set[str] = set()
        self.description_widgets: list[tk.Text] = []
        self.loaded_manifest_path: str | None = None
        self.loaded_manifest_data: dict[str, object] | None = None
        self.last_auto_output_dir = ""
        self.busy_controls: list[tk.Widget] = []
        self.window_icon_image: tk.PhotoImage | None = None
        self.title_icon_image: tk.PhotoImage | None = None
        # The Difficulty Sliders' numbers (by key), kept in the local settings file, and their open windows.
        self.slider_values: dict[str, int | float] = load_saved_sliders()
        self.slider_windows: dict[str, tk.Toplevel] = {}
        # The Difficulty Sliders page (open_difficulty_sliders), and every slider shown in it or in a row's Settings...
        # window: (setting id, track, box, note), grayed with the note while its patch is not ticked.
        self.difficulty_sliders_window: tk.Toplevel | None = None
        self.difficulty_slider_rows: list[tuple[str, tk.Scale, ttk.Entry, ttk.Label]] = []
        # The Run Log's Difficulty Sliders lines (set_slider_values): the numbers it last gave, and the wait before the
        # next line (cancelled when the patcher's window goes).
        self._slider_logged: dict[str, int | float] = dict(self.slider_values)
        self._slider_log_job: str | None = None
        self.root.bind("<Destroy>", self._slider_log_closed, add="+")
        # Skin Tones' Preferred skin tone (0 none, 1..10, 15) and Random Inheritance (on, chance), kept in the local
        # settings file, and its open window.
        self.skin_tone_preference: int = load_saved_skin_tone_preference()
        self.skin_tone_random_on, self.skin_tone_random_percent = load_saved_skin_tone_random()
        # ... and its Twins and triplets sliders (same, inherit, random).
        self.skin_tone_twins: tuple[int, int, int] = load_saved_skin_tone_twins()
        self.content_filters: set[str] = load_saved_content_filters()
        self.content_filter_window: tk.Toplevel | None = None
        self.custom_events_window: tk.Toplevel | None = None
        self.skin_tone_window: tk.Toplevel | None = None
        # The Upscaling tab's Picture size (Off or Stretch to Screen) and the AI 4K Filter's style and Strength, kept in
        # the local settings file.
        self.upscaling_fit: str = load_saved_upscaling_fit()
        self.sharp_picture_style: str = load_saved_sharp_picture_style()
        self.sharp_picture_strength: int = load_saved_sharp_picture_strength()
        # HD Graphics (Disabled / 2x / 4x), kept in the settings file and saved at once.
        self.picture_hd_var = tk.IntVar(master=self.root, value=load_picture_hd())
        self.picture_hd_var.trace_add("write", lambda *_args: self._save_picture_hd())
        # Check logs automatically (the Tools tab's box), kept in the local settings file.
        self.check_logs_var = tk.BooleanVar(master=self.root, value=load_saved_check_logs())
        # More Events' replacement chance (0..100, steps of 5), kept in the local settings file.
        self.more_events_replace_percent: int = load_saved_more_events_replace_percent()
        self.more_events_window: tk.Toplevel | None = None
        # Custom Events' "My custom events also come by themselves", kept in the local settings file.
        self.custom_natural_var = tk.BooleanVar(master=self.root, value=load_saved_custom_events_natural())
        self.custom_natural_var.trace_add("write", lambda *_args: self._save_custom_natural())

        self._init_tools()
        self._load_saved_paths()
        self._load_icons()
        self._build_styles()
        self._build_layout()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _asset_path_candidates(self, name: str) -> list[Path]:
        script_dir = Path(__file__).resolve().parent
        cwd = Path.cwd()
        return [
            script_dir / name,
            script_dir / "assets" / name,
            cwd / name,
            cwd / "work" / "assets" / name,
        ]

    def _load_icons(self) -> None:
        for path in self._asset_path_candidates(PATCHER_ICON_ICO):
            if path.is_file():
                try:
                    self.root.iconbitmap(str(path))
                    break
                except tk.TclError:
                    pass

    def _load_saved_paths(self) -> None:
        import vf2_save_folder
        vf2_save_folder.remember_roots(load_save_roots())   # the save tools look in the picked save roots too
        saved = load_saved_paths()
        if saved.get("vanilla_game_dir"):
            self.game_dir_var.set(saved["vanilla_game_dir"])
        if saved.get("modded_output_dir"):
            self.output_dir_var.set(saved["modded_output_dir"])
        if saved.get("modded_output_parent_dir"):
            self.output_parent_dir_var.set(saved["modded_output_parent_dir"])

        for path in self._asset_path_candidates(PATCHER_ICON_PNG):
            if path.is_file():
                try:
                    self.window_icon_image = tk.PhotoImage(file=str(path))
                    self.root.iconphoto(True, self.window_icon_image)
                    # Beside the title at its own size (the icon's 8-bit 64x64 frame), never scaled.
                    self.title_icon_image = self.window_icon_image
                    break
                except tk.TclError:
                    pass

    def _build_styles(self) -> None:
        style = ttk.Style()
        style.configure("Title.TLabel", font=("", 15, "bold"))
        style.configure("Section.TLabelframe.Label", font=("", 10, "bold"))
        style.configure("Muted.TLabel", foreground="#555555")
        style.configure("Status.TLabel", foreground="#333333")
        # A patch row's "?" and Settings... buttons: no padding above or below the words, so the rows stay short
        # (the settings page's height guard, with the Settings... rows' IMPORTANT lines).
        style.configure(PATCH_ROW_BUTTON_STYLE, padding=(2, 0))
        # Underlined, because a blue label with no underline reads as static
        # text. The link was reported as missing when it had been on screen
        # the whole time; it simply did not look clickable.
        # Underline the default font rather than pinning a size. Hardcoding 9pt
        # would shrink the link on setups where TkDefaultFont has been enlarged
        # for readability, while every label around it stayed large -- the
        # opposite of making it easier to notice.
        link_font = tkfont.nametofont("TkDefaultFont").copy()
        link_font.configure(underline=True)
        self._link_font = link_font
        style.configure("Link.TLabel", foreground="#0645ad", font=link_font)
        style.configure("LinkHover.TLabel", foreground="#c5350b", font=link_font)

    def _build_layout(self) -> None:
        root_frame = ttk.Frame(self.root, padding=12)
        root_frame.grid(row=0, column=0, sticky="nsew")
        root_frame.columnconfigure(0, weight=1)
        root_frame.rowconfigure(1, weight=1)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        header = ttk.Frame(root_frame)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        header.columnconfigure(1, weight=1)
        icon = None
        if self.title_icon_image is not None:
            icon = ttk.Label(header, image=self.title_icon_image)
            icon.grid(row=0, column=0, rowspan=4, sticky="w", padx=(0, 10))
        title = ttk.Label(header, text=T(APP_DISPLAY_NAME), style="Title.TLabel", justify="left")
        title.grid(row=0, column=1, sticky="w")
        version_box = ttk.Frame(header)
        version_box.grid(row=0, column=2, sticky="e", padx=(12, 0))
        ttk.Label(version_box, textvariable=self.version_var, style="Muted.TLabel").pack(side="left")
        self._help_button(version_box, "getting_started").pack(side="left", padx=(6, 0))
        creator = ttk.Label(
            header,
            text=T(PROJECT_CREATOR_MESSAGE),
            style="Muted.TLabel",
            justify="left",
            wraplength=660,
        )
        creator.grid(row=1, column=1, sticky="w", pady=(2, 0))
        update_box = ttk.Frame(header)
        update_box.grid(row=1, column=2, sticky="e", padx=(12, 0), pady=(2, 0))
        update_link = ttk.Label(
            update_box,
            text=T("gui.check_for_updates", "Check for updates"),
            style="Link.TLabel",
            cursor="hand2",
        )
        update_link.pack(side="left")
        self._help_button(update_box, "check_updates").pack(side="left", padx=(3, 0))
        update_link.bind("<Button-1>", lambda _event: self._open_updates_url())
        update_link.bind("<Enter>", lambda _event: update_link.configure(style="LinkHover.TLabel"))
        update_link.bind("<Leave>", lambda _event: update_link.configure(style="Link.TLabel"))
        notes = [ttk.Label(
            header,
            text=T(note),
            style="Muted.TLabel",
            justify="left",
            wraplength=660,
        ) for note in (SAVE_COMPATIBILITY_NOTE, CODEX_DISCLOSURE)]
        for row, note in enumerate(notes, start=2):
            note.grid(row=row, column=1, columnspan=2, sticky="w", pady=(2, 0))

        def wrap_header(_event=None) -> None:
            """The header's lines wrap to the room the window gives them (at most 660 pixels for the notes, as
            before): on a small screen, or at a larger Windows display scaling, the title wraps too instead of
            being cut off at the window's right edge."""
            try:
                room = header.winfo_width() - (icon.winfo_reqwidth() + 10 if icon is not None else 0) - 4
                if room <= 1:
                    return
                # the right-hand column is as wide as its widest box (the version line or Check for updates)
                right = max(version_box.winfo_reqwidth(), update_box.winfo_reqwidth()) + 12
                title.configure(wraplength=max(120, room - right))
                creator.configure(wraplength=max(120, min(660, room - right)))
                for note in notes:
                    note.configure(wraplength=max(120, min(660, room)))
            except tk.TclError:
                pass                                            # the window is closing

        header.bind("<Configure>", wrap_header, add="+")

        # Patch selection keeps its own tab; the save and help tools are on the Tools tab.
        self.notebook = ttk.Notebook(root_frame)
        self.notebook.grid(row=1, column=0, sticky="nsew")
        # The Patches tab is a page that scrolls up and down while the window is too short for it (a short screen,
        # or a larger Windows display scaling), so the rows under the patch list are never cut off the bottom.
        patches_holder = ttk.Frame(self.notebook)
        patches_tab, self._patches_page_canvas, self._set_patches_page_least = scrolling_page(
            patches_holder, padding=(0, 10, 0, 0))
        patches_tab.columnconfigure(0, weight=1)
        patches_tab.rowconfigure(2, weight=1)
        # The Tools tab scrolls too (both ways), so its rows of links are never cut off the right edge; so does the
        # Upscaling tab (its words wrap to its width), for a short screen.
        tools_holder = ttk.Frame(self.notebook)
        tools_tab, self._tools_page_canvas, _set_least = scrolling_page(tools_holder, padding=14)
        picture_holder = ttk.Frame(self.notebook)
        picture_tab, self._picture_page_canvas, _set_picture_least = scrolling_page(picture_holder, padding=14)
        self.notebook.add(patches_holder, text=T("gui.tab_patches", "Patches"))
        self.notebook.add(picture_holder, text=T("gui.tab_upscaling", "Upscaling"))
        self.notebook.add(tools_holder, text=T("gui.tab_tools", "Tools"))
        self.patches_tab = patches_tab
        self.picture_tab = picture_tab
        self.picture_holder = picture_holder
        self.tools_tab = tools_tab

        self._build_file_section(patches_tab).grid(row=0, column=0, sticky="ew")
        settings_section = self._build_settings_section(patches_tab)
        settings_section.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        log_section = self._build_log_section(patches_tab)
        log_section.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        self._build_action_section(patches_tab).grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self._build_tools_tab(tools_tab)
        self._build_picture_tab(picture_tab)
        self._fit_main_window(settings_section, log_section)

    def _fit_main_window(self, settings_section: ttk.LabelFrame, log_section: ttk.LabelFrame) -> None:
        """The window opens big enough for every row of both tabs, never past the screen: at 920x720 the Run Log and
        the Dry Run, Enable/Disable Patches and Restore rows under it were cut off the bottom, and at a larger Windows
        display scaling the Tools tab's links ran off its right side. The patch list and the Run Log both scroll, so
        on a short screen they give up room first (each keeps a few lines); shorter still, the Patches tab's page
        scrolls (scrolling_page) and the rows under them are scrolled to, never cut off."""
        self.root.update_idletasks()
        line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        page = self.patches_tab
        settings_least = settings_section.winfo_reqheight() - self.settings_canvas.winfo_reqheight() + 4 * line
        log_least = log_section.winfo_reqheight() - self.log_text.winfo_reqheight() + 3 * line
        # The Run Log gives up (and, in a taller window, gains) twice the room the patch list does.
        page.rowconfigure(1, weight=1, minsize=settings_least)
        page.rowconfigure(2, weight=2, minsize=log_least)
        self.root.update_idletasks()
        wanted_w, wanted_h = page.winfo_reqwidth(), page.winfo_reqheight()
        self._set_patches_page_least(wanted_h - (settings_section.winfo_reqheight() - settings_least)
                                     - (log_section.winfo_reqheight() - log_least))
        # The page's canvas asks for the page's own size, so the window below opens to fit it.
        tools, picture = self.tools_tab, self.picture_tab
        wanted_w = max(wanted_w, tools.winfo_reqwidth(), picture.winfo_reqwidth())
        self._patches_page_canvas.configure(width=wanted_w, height=wanted_h)
        self._tools_page_canvas.configure(width=tools.winfo_reqwidth(), height=tools.winfo_reqheight())
        self._picture_page_canvas.configure(width=picture.winfo_reqwidth(), height=picture.winfo_reqheight())
        pages = (self._patches_page_canvas, self._picture_page_canvas, self._tools_page_canvas)   # the tabs' order
        self.root.bind("<MouseWheel>", lambda event: scroll_page_wheel(
            pages[self.notebook.index("current")], event), add="+")
        fit_window(self.root, 920, 720)

    def _build_file_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=T("gui.patch_input", "Patch Input"), style="Section.TLabelframe",
                               padding=10)
        frame.columnconfigure(1, weight=1)

        self._path_row(frame, 0, T("gui.path_vanilla", "Vanilla game folder (optional if reconfiguring an existing "
                                   "modded folder)"), self.game_dir_var, self._browse_game_dir, help_key="game_folder")
        self._path_row(frame, 1, T("gui.path_manifest", "Patch manifest"), self.manifest_var, self._browse_manifest,
                       help_key="manifest")
        self._path_row(frame, 2, T("gui.path_output_parent", "Save modified folders under"),
                       self.output_parent_dir_var, self._browse_output_parent_dir, optional=True,
                       help_key="output_folders")
        self._path_row(frame, 3, T("gui.path_output", "Modded output folder"), self.output_dir_var,
                       self._browse_output_dir, optional=True, help_key="output_folders")
        self._path_row(frame, 4, T("gui.path_backup", "Backup folder"), self.backup_dir_var, self._browse_backup_dir,
                       optional=True, help_key="backup_folder")
        self._path_row(frame, 5, T("gui.path_log", "Patch log"), self.log_path_var, self._browse_log_path,
                       optional=True, help_key="patch_log")
        return frame

    def _build_settings_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=T("gui.patch_settings", "Patch Settings"), style="Section.TLabelframe",
                               padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        controls = ttk.Frame(frame)
        controls.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        controls.columnconfigure(4, weight=1)
        self._button(controls, T("gui.load_manifest_settings", "Load Manifest Settings"),
                     self.load_manifest_settings).grid(row=0, column=0, padx=(0, 6))
        # The Virtual Villagers patcher's four buttons, each with its "?", on one row.
        presets = ttk.Frame(controls)
        presets.grid(row=0, column=1, columnspan=4, sticky="w")
        for index, (text, command, key) in enumerate(PRESET_BUTTONS):
            self._button(presets, T(text), getattr(self, command)).pack(side="left", padx=(8 if index else 0, 0))
            self._help_button(presets, key).pack(side="left", padx=(2, 0))
        # On a row of its own, as in the VV patcher: beside the four buttons the row is too wide.
        more = ttk.Frame(controls)
        more.grid(row=1, column=0, columnspan=5, sticky="w", pady=(6, 0))
        self._button(more, T(PATCH_SELECTION_SETTINGS_BUTTON), self.open_patch_selection_settings).pack(side="left")
        self._help_button(more, "patch_selection_settings").pack(side="left", padx=(2, 0))
        # Every Difficulty Slider on one page (the Virtual Villagers patcher's Difficulty Sliders... button).
        self._button(more, T(DIFFICULTY_SLIDERS_BUTTON), self.open_difficulty_sliders).pack(side="left", padx=(8, 0))
        self._help_button(more, "difficulty_sliders").pack(side="left", padx=(2, 0))
        self._button(more, T("gui.enable_main_patches", "Enable All Main Patches"),
                     lambda: self.select_category_settings("main")).pack(side="left", padx=(8, 0))
        self._button(more, T("gui.enable_optional_content", "Enable all Optional Content"),
                     lambda: self.select_category_settings("optional")).pack(side="left", padx=(6, 0))
        self._help_button(more, "patch_selection").pack(side="left", padx=(2, 0))
        self._build_patch_search_row(controls).grid(row=2, column=0, columnspan=5, sticky="w", pady=(6, 0))

        outer = ttk.Frame(frame)
        outer.grid(row=1, column=0, sticky="nsew")
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        self.settings_canvas = tk.Canvas(outer, height=170, borderwidth=0, highlightthickness=0)
        # Both bars always shown, grayed while the rows fit (the owner, 2026-12-12); the rows fill the list's width.
        scroll_both.bars(self.settings_canvas, outer)

        # No single frame holds the rows (a frame taller than 32,767 px paints blank): each row is its own small
        # window on the canvas, so the page holds any number of patches. The rows are the canvas's own children.
        self.settings_inner = self.settings_canvas
        self.settings_rows = SettingsRowStack(self.settings_canvas)
        self.settings_canvas.bind("<Configure>", self._on_settings_canvas_configure)
        self.settings_canvas.configure(takefocus=1, yscrollincrement=20)
        self.settings_canvas.bind("<MouseWheel>", self._scroll_settings_canvas)
        self.settings_canvas.bind("<Button-1>", lambda _event: self.settings_canvas.focus_set(), add="+")
        for key, amount, what in (("<Up>", -1, "units"), ("<Down>", 1, "units"), ("<Prior>", -1, "pages"),
                                  ("<Next>", 1, "pages")):
            self.settings_canvas.bind(key, lambda _event, n=amount, w=what: self._key_scroll_settings(n, w))
        self.settings_canvas.bind("<Home>", lambda _event: self._key_scroll_settings(0, "top"))
        self.settings_canvas.bind("<End>", lambda _event: self._key_scroll_settings(0, "bottom"))
        self._render_settings_placeholder(T(SETTINGS_PLACEHOLDER))
        return frame

    # -- the patch search (main window) ----------------------------------------

    def _build_patch_search_row(self, parent: tk.Widget) -> ttk.Frame:
        """The Virtual Villagers Fun Patcher's per-game search box, above the patch list: typing shows only the
        patches whose NAME holds the text (any case); clearing the box shows every patch again. The box never ticks
        or unticks anything, and never takes the focus itself: click it (or Tab to it) to type."""
        self.patch_search_var = tk.StringVar()
        row = ttk.Frame(parent)
        ttk.Label(row, text=T("gui.search_patch_names", "Search patch names:")).pack(side="left")
        self.patch_search_entry = ttk.Entry(row, textvariable=self.patch_search_var, width=40)
        self.patch_search_entry.pack(side="left", padx=(6, 0))
        self._help_button(row, "patch_search").pack(side="left", padx=(2, 0))
        self.patch_search_var.trace_add("write", self._filter_patch_settings)
        return row

    def _patch_search_keep(self, term: str):
        """The rows the search box keeps: a patch row whose NAME matches, and a heading or note (the Experimental
        warning, the Difficulty presets' line) only while a matching patch row of its category comes after it. None
        (every row) for an empty box."""
        if not (term or "").strip():
            return None
        kept: set[int] = set()
        later: set[str | None] = set()            # categories with a matching patch row further down the page
        for row in reversed(self.settings_rows.rows):
            if row.setting_id is not None:
                setting = self.settings.get(row.setting_id)
                if setting is not None and patch_name_matches(setting_label(setting), term):
                    kept.add(id(row))
                    later.add(row.category)
            elif row.kind == "placeholder" or row.category in later:
                kept.add(id(row))
        return lambda row: id(row) in kept

    def _filter_patch_settings(self, *_args) -> None:
        """The search box changed: the page's rows are hidden or shown, never rebuilt, so the ticks (the patches' own
        variables) are untouched. The list goes back to the top, as the Virtual Villagers patcher's does."""
        self.settings_rows.set_filter(self._patch_search_keep(self.patch_search_var.get()))

    def _build_log_section(self, parent: tk.Widget) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=T("gui.run_log", "Run Log"), style="Section.TLabelframe", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(frame, height=11, wrap="word", state="disabled")
        scroll_both.bars(self.log_text, frame)          # both bars, always shown
        show_router_lines(self)                         # a writer's line about a link (vf2_save_layout.log_written)
        return frame

    def _build_action_section(self, parent: tk.Widget) -> ttk.Frame:
        frame = ttk.Frame(parent)
        frame.columnconfigure(3, weight=1)
        dry_box = ttk.Frame(frame)
        dry_box.grid(row=0, column=0, padx=(0, 8))
        self._button(dry_box, T("gui.dry_run_button", "Dry Run (Validate Only)"),
                     lambda: self.start_apply(dry_run=True)).pack(side="left")
        self._help_button(dry_box, "dry_run").pack(side="left", padx=(3, 0))
        apply_box = ttk.Frame(frame)
        apply_box.grid(row=0, column=1, padx=(0, 8))
        self._apply_button(apply_box, T("gui.enable_disable_button", "Enable/Disable Patches"),
                           lambda: self.start_apply(dry_run=False)).pack(side="left")
        self._help_button(apply_box, "apply").pack(side="left", padx=(3, 0))
        ttk.Label(
            frame,
            text=T("gui.dry_run_note", "Dry Run validates that the patcher's working. It does not actually change or "
                   "write files."),
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        restore_frame = ttk.Frame(frame)
        restore_frame.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(10, 0))
        restore_frame.columnconfigure(1, weight=1)
        ttk.Label(restore_frame, text=T("gui.restore_backup_label", "Restore backup")).grid(row=0, column=0, sticky="w",
                                                                                          padx=(0, 8))
        ttk.Entry(restore_frame, textvariable=self.restore_backup_var).grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self._button(restore_frame, T(BROWSE), self._browse_restore_backup).grid(row=0, column=2, padx=(0, 8))
        ttk.Label(restore_frame, text=T("gui.restore_log_label", "Restore log")).grid(row=1, column=0, sticky="w",
                                                                                    padx=(0, 8), pady=(6, 0))
        ttk.Entry(restore_frame, textvariable=self.restore_log_var).grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=(6, 0))
        self._button(restore_frame, T("gui.save_as", "Save As"), self._browse_restore_log).grid(row=1, column=2,
                                                                                              padx=(0, 8), pady=(6, 0))
        restore_box = ttk.Frame(restore_frame)
        restore_box.grid(row=0, column=3, rowspan=2, sticky="ns")
        self._button(restore_box, T("gui.restore_backup_button", "Restore Backup"), self.start_restore).pack(
            side="left", fill="y")
        self._help_button(restore_box, "restore_backup").pack(side="left", padx=(3, 0))

        ttk.Label(frame, textvariable=self.status_var, style="Status.TLabel").grid(
            row=0, column=3, sticky="ew", padx=(8, 0)
        )
        return frame

    def _path_row(
        self,
        parent: ttk.LabelFrame,
        row: int,
        label: str,
        variable: tk.StringVar,
        command: object,
        *,
        optional: bool = False,
        help_key: str | None = None,
    ) -> None:
        shown = T("gui.path_optional", "{label} (optional)", label=label) if optional else label
        ttk.Label(parent, text=shown).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=(0, 6), pady=3)
        self._button(parent, T(BROWSE), command).grid(row=row, column=2, sticky="ew", pady=3)
        if help_key is not None:
            self._help_button(parent, help_key).grid(row=row, column=3, sticky="w", padx=(4, 0), pady=3)

    def _button(self, parent: tk.Widget, text: str, command: object) -> ttk.Button:
        button = ttk.Button(parent, text=text, command=command)
        self.busy_controls.append(button)
        return button

    def _apply_button(self, parent: tk.Widget, text: str, command: object) -> tk.Button:
        button = tk.Button(parent, text=text, command=command, fg="#00802b", font=("", 10, "bold"), padx=12)
        self.busy_controls.append(button)
        return button

    def _open_updates_url(self) -> None:
        try:
            webbrowser.open(PATCHER_RELEASES_URL)
        except Exception as exc:
            self._set_error(T("gui.update_link_failed", "Could not open update link: {error}", error=exc))

    def _browse_game_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_vanilla_folder", "Select the vanilla VF2 game folder"))
        if path:
            self.game_dir_var.set(path)
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_manifest(self) -> None:
        path = filedialog.askopenfilename(
            title=T("gui.select_manifest", "Select a VF2 patch manifest"),
            filetypes=[(T("gui.json_manifests", "JSON manifests"), "*.json"), (T(ALL_FILES), "*.*")],
        )
        if path:
            self.manifest_var.set(path)
            self.load_manifest_settings()
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_backup_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_backup_folder", "Select a backup output folder"))
        if path:
            self.backup_dir_var.set(path)

    def _browse_output_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_output_folder", "Select the modded output folder"))
        if path:
            self.output_dir_var.set(path)
            self.output_parent_dir_var.set(str(Path(path).resolve().parent))
            self._save_current_paths()

    def _browse_output_parent_dir(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_output_parent", "Select where to save the modified VF2 "
                                                 "folder"))
        if path:
            self.output_parent_dir_var.set(path)
            self.output_dir_var.set("")
            self.last_auto_output_dir = ""
            self._auto_populate_output_dir()
            self._save_current_paths()

    def _browse_log_path(self) -> None:
        path = filedialog.asksaveasfilename(
            title=T("gui.choose_log_path", "Choose patch log path"),
            defaultextension=".json",
            filetypes=[(T(JSON_LOGS), "*.json"), (T(ALL_FILES), "*.*")],
        )
        if path:
            self.log_path_var.set(path)

    def _browse_restore_backup(self) -> None:
        path = filedialog.askdirectory(title=T("gui.select_patch_backup", "Select a VF2 patch backup folder"))
        if path:
            self.restore_backup_var.set(path)

    def _browse_restore_log(self) -> None:
        path = filedialog.asksaveasfilename(
            title=T("gui.choose_restore_log_path", "Choose restore log path"),
            defaultextension=".json",
            filetypes=[(T(JSON_LOGS), "*.json"), (T(ALL_FILES), "*.*")],
        )
        if path:
            self.restore_log_var.set(path)

    def load_manifest_settings(self) -> bool:
        # The reading and parsing happen on a worker while a wait popup keeps
        # the window painting. Tk values are read here, on the main thread, and
        # the worker closes over plain strings -- touching Tk from the thread
        # is not safe.
        manifest_text = self.manifest_var.get()

        def load():
            path = Path(required_path(manifest_text, "Patch manifest")).resolve()
            data = patcher.read_json(path)
            return path, data, patcher.manifest_settings(data)

        wait = None
        try:
            (manifest_path, manifest, settings), wait = self._run_with_wait(
                T("gui.loading_patches", "Please wait…\n\nLoading the patches."), load, keep_open=True
            )
        except Exception as exc:
            # The wait popup is already closed by _run_with_wait's finally;
            # this only clears the older status-line/cursor state so a failed
            # load does not leave the window looking busy.
            self._clear_please_wait()
            # The placeholder destroys the setting controls, so the loaded
            # state has to go with them. Keeping it would let
            # _ensure_manifest_settings_loaded() treat the previous manifest as
            # still current if its path came back, and Apply would then read
            # BooleanVars belonging to widgets that no longer exist -- applying
            # a hidden selection nobody could see.
            self.settings = {}
            self.setting_vars = {}
            self.setting_prerequisites = {}
            self.informational_settings = {}
            self.loaded_manifest_path = None
            self.loaded_manifest_data = None
            self.version_var.set(T(BUILD_UNKNOWN))
            self._render_settings_placeholder(T(SETTINGS_PLACEHOLDER))
            self._refresh_upscaling_fit()
            self._set_error(T("gui.manifest_load_failed", "Could not load manifest settings: {error}", error=exc))
            return False

        self.settings = settings
        self.loaded_manifest_path = str(manifest_path)
        self.loaded_manifest_data = manifest if isinstance(manifest, dict) else None
        build_label = manifest_build_label(manifest) if isinstance(manifest, dict) else ""
        self.version_var.set(T("gui.build", "Build: {build}", build=build_label) if build_label else T(BUILD_UNKNOWN))
        self.setting_vars = {}
        self.description_widgets = []
        self.setting_prerequisites, self.informational_settings = setting_closure_maps(
            manifest if isinstance(manifest, dict) else {}, settings
        )
        self._clear_settings_rows()

        if not settings:
            self._render_settings_placeholder(T("gui.no_settings", "This manifest does not declare toggleable "
                                                "settings."))
        else:
            row = 0
            presets_shown = False
            for _key, label, color, category_settings in categorized_settings(settings):
                self._add_settings_row(self._category_header(self.settings_inner, T(label), color), kind="heading",
                                       category=_key, pady=(8 if row else 0, 4))
                row += 1
                if _key == patcher.EXPERIMENTAL_CATEGORY:
                    self._add_settings_row(self._markup_label(self.settings_inner, f"**{T(EXPERIMENTAL_WARNING)}**"),
                                           kind="warning", category=_key, pady=(0, 4))
                    row += 1
                for setting in category_settings:
                    if setting.slider_key is not None and not presets_shown:
                        # The Difficulty presets, just above the first Difficulty Slider row.
                        presets_shown = True
                        self._add_settings_row(self._difficulty_presets_line(self.settings_inner), kind="presets",
                                               category=_key, pady=(4, 2), stretch=False)
                        row += 1
                    informational = setting.id in self.informational_settings
                    var = tk.BooleanVar(value=informational or (setting.default and not setting.blocked))
                    self.setting_vars[setting.id] = var
                    if setting.id == SHARP_PICTURE_SETTING_ID:
                        # Sharp Full Screen Picture (AI 4K Filter): its tick is the Upscaling tab's AI 4K Filter
                        # switch, with every other picture setting (the owner, 2026-12-11), so no row here.
                        self._bind_upscaling_filter(var)
                        continue
                    item = ttk.Frame(self.settings_inner, padding=(0, 2))
                    item.columnconfigure(0, weight=1)
                    checkbutton = ttk.Checkbutton(item, text=setting_label(setting), variable=var)
                    if setting.blocked or informational:
                        checkbutton.state(["disabled"])
                    checkbutton.grid(row=0, column=0, sticky="w")
                    if setting.id in vf2_how_to_use.setting_keys():
                        # A setting with its own guide gets its "?" on its row.
                        self._help_button(item, setting.id).grid(row=0, column=1, sticky="e")
                    if setting.slider_key is not None:
                        # A Difficulty Slider: its number is in its own Settings... window.
                        ttk.Button(
                            item, text=T(PATCH_SETTINGS_BUTTON),
                            command=lambda setting_id=setting.id: self.open_slider_settings(setting_id),
                        ).grid(row=0, column=2, sticky="e", padx=(4, 0))
                    if setting.id == SKIN_TONES_SETTING_ID:
                        # Skin Tones: its Preferred skin tone is in its own Settings... window.
                        ttk.Button(item, text=T(PATCH_SETTINGS_BUTTON),
                                   command=self.open_skin_tone_settings).grid(row=0, column=2, sticky="e", padx=(4, 0))
                    if setting.id == MORE_EVENTS_SETTING_ID:
                        # More Events: the replacement chance slider, in its own Settings... window.
                        ttk.Button(item, text=T(PATCH_SETTINGS_BUTTON),
                                   command=self.open_more_events_settings).grid(row=0, column=2, sticky="e",
                                                                                padx=(4, 0))
                    if setting.id == CONTENT_FILTERS_SETTING_ID:
                        # Content Filters: the 28 filters are in its own Settings... window.
                        ttk.Button(item, text=T(PATCH_SETTINGS_BUTTON),
                                   command=self.open_content_filter_settings).grid(row=0, column=2, sticky="e",
                                                                                   padx=(4, 0))
                    if setting.id == CUSTOM_EVENTS_SETTING_ID:
                        # Custom Events: the folder and what the patcher will do with each event.
                        ttk.Button(item, text=T(PATCH_SETTINGS_BUTTON),
                                   command=self.open_custom_events_window).grid(row=0, column=2, sticky="e",
                                                                                padx=(4, 0))
                    if setting.blocked:
                        state = T("gui.blocked", "BLOCKED")
                        about = setting.readiness_reason     # the manifest's own reason, as the patcher logs it
                    elif informational:
                        state, about = T("gui.always_on", "always on"), setting_description(setting)
                    else:
                        state = T("gui.default_on", "default on") if setting.default else \
                            T("gui.default_off", "default off")
                        about = setting_description(setting)
                    details = f"{setting.id} - {state} - {about}" if about else f"{setting.id} - {state}"
                    if informational and not setting.blocked:
                        details += " " + informational_setting_note(self.informational_settings[setting.id], settings)
                    elif not setting.blocked:
                        details += requires_note(self.setting_prerequisites.get(setting.id, frozenset()), settings)
                    buttons = [child for child in item.winfo_children() if isinstance(child, ttk.Button)]
                    for button in buttons:
                        button.configure(style=PATCH_ROW_BUTTON_STYLE)
                    details = setting_warning_line(setting.id) + details
                    if any(str(button.cget("text")) == T(PATCH_SETTINGS_BUTTON) for button in buttons):
                        details = setting_important_line(setting.id) + details
                    self._markup_label(item, details).grid(row=1, column=0, sticky="ew", padx=(22, 0))
                    self._add_settings_row(item, kind="setting", setting_id=setting.id, category=_key)
                    row += 1
            for setting_id, var in self.setting_vars.items():
                var.trace_add("write", lambda *_args, setting_id=setting_id: self._on_setting_toggled(setting_id))
                # Stretch to Screen on the Upscaling tab is grayed out while a patch it needs is unticked.
                var.trace_add("write", lambda *_args: self._refresh_upscaling_fit())
                # The Difficulty Sliders page's notes follow the rows' ticks.
                var.trace_add("write", lambda *_args: self._refresh_difficulty_sliders())
            self._normalize_setting_selection()
        self._refresh_upscaling_fit()
        self._refresh_difficulty_sliders()
        self._filter_patch_settings()             # a reload keeps the search box's text and shows only its matches
        # Every setting widget now exists, so the render the popup was
        # covering is genuinely finished. This is the earliest point at which
        # closing it does not leave the window looking frozen: each setting
        # builds a Checkbutton AND a tk.Text description, and a full manifest
        # has dozens.
        if wait is not None:
            wait.close()
            wait = None
        self._clear_please_wait()
        self.status_var.set(T("gui.manifest_loaded", "Loaded {count} setting(s) from {file}.", count=len(settings),
                              file=manifest_path.name))
        self._append_log(f"Loaded manifest settings: {manifest_path}\n")
        self._auto_populate_output_dir()
        return True

    def _add_settings_row(self, widget: tk.Widget, *, kind: str = "row", setting_id: str | None = None,
                          category: str | None = None, pady: tuple[int, int] = (0, 0),
                          stretch: bool = True) -> SettingsRow:
        """Put one row on the Patch Settings page; the mouse wheel over any part of it scrolls the page."""
        pending = [widget]
        while pending:
            child = pending.pop()
            if child.bind("<MouseWheel>") == "":
                child.bind("<MouseWheel>", self._scroll_settings_canvas)
            pending.extend(child.winfo_children())
        return self.settings_rows.add(widget, kind=kind, setting_id=setting_id, category=category, pady=pady,
                                      stretch=stretch)

    def _key_scroll_settings(self, amount: int, what: str) -> str:
        if what == "top":
            self.settings_canvas.yview_moveto(0)
        elif what == "bottom":
            self.settings_canvas.yview_moveto(1)
        else:
            self.settings_canvas.yview_scroll(amount, what)
        return "break"

    def _on_settings_canvas_configure(self, event: tk.Event) -> None:
        self.settings_rows.set_width(event.width)
        if getattr(self, "_markup_resize_job", None) is None:     # once for any number of Configure events
            self._markup_resize_job = idle_until_destroyed(self.settings_canvas, self._resize_markup_labels_now)

    def _resize_markup_labels_now(self) -> None:
        self._markup_resize_job = None
        self._resize_all_markup_labels()

    def _markup_label(self, parent: tk.Widget, text: str) -> tk.Text:
        widget = tk.Text(
            parent,
            height=1,
            wrap="word",
            borderwidth=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            background=self.root.cget("background"),
            foreground="#555555",
        )
        normal_font = tkfont.nametofont("TkDefaultFont").copy()
        bold_font = normal_font.copy()
        bold_font.configure(weight="bold")
        widget.tag_configure("normal", font=normal_font, foreground="#555555")
        widget.tag_configure("bold", font=bold_font, foreground="#555555")
        widget.tag_configure("important", font=bold_font, foreground=SETTINGS_IMPORTANT_COLOR)
        for segment, bold in markup_segments(text):
            red = segment.startswith((SETTINGS_IMPORTANT_PREFIX, SETTINGS_WARNING_PREFIX))
            tag = ("important" if red else "bold") if bold else "normal"
            widget.insert("end", segment, tag)
        widget._vf2_description_text = text  # type: ignore[attr-defined]
        widget._vf2_normal_font = normal_font  # type: ignore[attr-defined]
        widget.configure(state="disabled", cursor="arrow")
        widget.bind("<Configure>", lambda _event, text_widget=widget: self._resize_markup_label(text_widget))
        widget.bind("<MouseWheel>", self._scroll_settings_canvas)
        self.description_widgets.append(widget)
        # Queued on the label itself and cancelled if it goes first (a reload, or the window closed at once).
        idle_until_destroyed(widget, lambda text_widget=widget: self._resize_markup_label(text_widget))
        return widget

    def _category_header(self, parent: tk.Widget, text: str, color: str) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            fg=color,
            font=("", 10, "bold"),
            anchor="w",
            background=self.root.cget("background"),
        )

    def _resize_markup_label(self, widget: tk.Text) -> None:
        # Reloading a manifest destroys these labels while their idle
        # resize callbacks are still queued, and forcing a redraw makes
        # that flush sooner. A dead widget here is expected, not an error.
        try:
            if not widget.winfo_exists():
                return
        except tk.TclError:
            return
        text = getattr(widget, "_vf2_description_text", "")
        normal_font = getattr(widget, "_vf2_normal_font", tkfont.nametofont("TkDefaultFont"))
        width = widget.winfo_width() - 4
        # A row out of view is unmapped, so its width is stale: estimate it from the page width until it shows.
        laid_out = width >= 80 and bool(widget.winfo_viewable())
        if not laid_out:
            # (before the page is first shown it has no width yet: the description's own requested width)
            page = self.settings_canvas.winfo_width()
            width = max(80, page - 60 if page > 100 else widget.winfo_reqwidth())
        display_lines = estimate_wrapped_lines(text, width, normal_font.measure)
        if laid_out:
            # Asking Tk to count wrapped lines in a text that is not laid out yet (a 1-pixel-wide, hidden or
            # not-yet-shown window) is pathologically slow and froze the window's main loop (and the GUI tests)
            # on some display settings, so only a label with a real width is counted; the <Configure> event
            # runs this again as soon as it has one.
            try:
                count = widget.count("1.0", "end-1c", "displaylines")
                display_lines = max(display_lines, int(count[0]) if count else 1)
            except tk.TclError:
                display_lines = max(display_lines, int(widget.index("end-1c").split(".", 1)[0]))
        height = max(1, display_lines)
        if int(widget.cget("height")) != height:
            widget.configure(height=height)
            self.settings_rows.schedule_layout()

    def _resize_all_markup_labels(self) -> None:
        for widget in list(self.description_widgets):
            if widget.winfo_exists():
                self._resize_markup_label(widget)

    def _scroll_settings_canvas(self, event: tk.Event) -> str:
        delta = getattr(event, "delta", 0)
        units = -1 * int(delta / 120) if delta else 0
        if units:
            self.settings_canvas.yview_scroll(units, "units")
        return "break"

    def _run_with_wait(self, message: str, work, keep_open: bool = False):
        """Run `work` off the main thread while a wait popup keeps painting.

        Ported from the VV patcher's App._run_with_wait. A single
        update_idletasks() before a blocking call is what produces a grey
        rectangle -- the window has to keep pumping for the whole run, which
        means the work has to be somewhere else.

        `work` MUST NOT touch Tk. Read Tk variables on the main thread first
        and close over plain values; reading them from another thread is not
        safe.
        """
        wait = WaitWindow(self.root, T(PLEASE_WAIT), message)
        # The popup's own X is disabled, but that does nothing for the ROOT
        # window. While this pumps the event loop, closing the app from the
        # title bar or taskbar would destroy every widget and leave the worker
        # running against a dead UI.
        previous_close = self.root.protocol("WM_DELETE_WINDOW")
        self.root.protocol("WM_DELETE_WINDOW", lambda: None)
        outcome: dict[str, object] = {}

        def run() -> None:
            try:
                outcome["value"] = work()
            except BaseException as exc:  # surfaced on the main thread below
                outcome["error"] = exc

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        try:
            while worker.is_alive():
                with contextlib.suppress(tk.TclError):
                    self.root.update()
                time.sleep(WAIT_POLL_SECONDS)
            worker.join()
        finally:
            # after_idle DOES NOT WORK HERE and was measured doing the wrong
            # thing: it fires the moment the event loop next has no pending
            # events, which happens almost immediately once widget
            # construction starts pumping. In a 40-widget reproduction the
            # popup closed after the FIRST widget and the remaining 39 were
            # built with nothing on screen -- the flash-then-freeze this was
            # meant to cure.
            #
            # The caller knows when its render is finished and this function
            # cannot, so keep_open hands the popup over and the caller closes
            # it in a finally. A failed worker still closes here, because the
            # caller raises before it can adopt it.
            if not keep_open or "error" in outcome:
                wait.close()
            with contextlib.suppress(tk.TclError):
                self.root.protocol("WM_DELETE_WINDOW", previous_close)
        if "error" in outcome:
            # Re-raised here so a failure inside `work` surfaces normally
            # instead of vanishing into the thread.
            raise outcome["error"]
        if keep_open:
            return outcome.get("value"), wait
        return outcome.get("value")

    def _show_please_wait(self, text: str) -> None:
        """Show a wait message and force it on screen before a blocking step."""
        self.status_var.set(text)
        self._render_settings_placeholder(text)
        try:
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
        except tk.TclError:
            pass

    def _clear_please_wait(self) -> None:
        try:
            self.root.configure(cursor="")
        except tk.TclError:
            pass

    def _render_settings_placeholder(self, text: str) -> None:
        self._clear_settings_rows()
        self._add_settings_row(ttk.Label(self.settings_inner, text=text, style="Muted.TLabel", padding=(0, 8)),
                               kind="placeholder", stretch=False)

    def _clear_settings_rows(self) -> None:
        self.settings_rows.clear()
        for child in self.settings_inner.winfo_children():
            child.destroy()

    def select_default_settings(self) -> None:
        with self._bulk_setting_change():
            for setting_id, var in self.setting_vars.items():
                setting = self.settings[setting_id]
                var.set(setting.default and not setting.blocked)
        # The normal game: every Difficulty Slider back to 1x (the bank to the game's 10%).
        self.set_slider_values({slider.key: slider.default_number for slider in difficulty_sliders.SLIDERS})
        # The Upscaling tab: the filter off (the row's default), Picture size Off: nothing installed.
        self.set_upscaling_fit("off")
        self.set_sharp_picture_style(picture_styles.DEFAULT)
        self.set_sharp_picture_strength(picture_styles.STRENGTH_DEFAULT)
        self._set_picture_hd(patcher.SHARP_PICTURE_HD_DEFAULT)   # HD Graphics Disabled (the owner, 2026-12-11)
        # Skin Tones for players (the owner, 2026-12-04): No preference, Random inheritance off.
        self.set_skin_tone_preference(vf2_skin_tones.NO_PREFERENCE)
        self.set_skin_tone_random(False, vf2_skin_tones.RANDOM_SLIDER_DEFAULT)
        # Twins and triplets: 100 / 0 / 0, they share one tone as before (the owner, 2026-12-08: "use the same defaults
        # as vv").
        self.set_skin_tone_twins(vf2_skin_tones.TWINS_DEFAULT)
        self.set_more_events_replace_percent(vf2_more_events.REPLACE_PERCENT_DEFAULT)
        self.custom_natural_var.set(True)

    def select_all_settings(self) -> None:
        # Select All Patches leaves Experimental settings off: the player ticks each one deliberately. It leaves
        # SELECT_ALL_OFF_SETTING_IDS off too, as the Virtual Villagers patcher's Select All, and no slider number
        # changes.
        with self._bulk_setting_change():
            for setting_id, var in self.setting_vars.items():
                setting = self.settings[setting_id]
                var.set(not setting.blocked and not setting.experimental
                        and setting_id not in SELECT_ALL_OFF_SETTING_IDS)
        # the AI 4K Filter ticked above, Picture size Off (the owner, 2026-12-12), as in both defaults
        self.set_upscaling_fit("off")

    def clear_all_settings(self) -> None:
        with self._bulk_setting_change():
            for var in self.setting_vars.values():
                var.set(False)
        self.set_upscaling_fit("off")             # Deselect All: nothing installed

    def select_difficulty_preset(self, name: str) -> None:
        """Easy, Normal or Hard: all eleven Difficulty Sliders set to the preset's numbers (saved at once, as the
        Settings... windows save them); a slider at its normal number is unticked, any other ticked. Normal is the
        normal game, with every slider unticked. Owner's Defaults is separate and is not changed."""
        numbers = difficulty_sliders.preset_numbers(name)
        ticks = difficulty_sliders.preset_ticks(name)
        self.log_slider_changes()           # what was changed before, on its own lines
        before = dict(self.slider_values)
        with self._bulk_setting_change():
            for setting_id in difficulty_sliders.SETTING_IDS:
                var = self.setting_vars.get(setting_id)
                if var is not None and not self.settings[setting_id].blocked:
                    var.set(setting_id in ticks)
        self.set_slider_values({difficulty_sliders.SLIDER_BY_SETTING[setting_id].key: value
                                for setting_id, value in numbers.items()})
        # One Run Log line: the level and every slider it changed.
        changes = []
        for slider in difficulty_sliders.SLIDERS:
            was = before.get(slider.key, slider.default_number)
            now = self.slider_values.get(slider.key, slider.default_number)
            if now != was:
                changes.append(DIFFICULTY_PRESET_CHANGE.format(name=self._slider_name(slider),
                                                               number=slider.text_for(now) + slider.unit,
                                                               was=slider.text_for(was) + slider.unit))
        if changes:
            self._append_log(DIFFICULTY_PRESET_LOG.format(preset=name, changes=", ".join(changes)) + "\n")
        else:
            self._append_log(DIFFICULTY_PRESET_UNCHANGED_LOG.format(preset=name) + "\n")
        self._slider_logged.update(self.slider_values)
        if self._slider_log_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self._slider_log_job)
            self._slider_log_job = None

    def _difficulty_presets_line(self, parent: tk.Widget) -> ttk.Frame:
        """"Difficulty:" with Easy, Normal and Hard buttons and their "?" (the Virtual Villagers games' three levels)."""
        line = ttk.Frame(parent)
        ttk.Label(line, text=T("gui.difficulty", "Difficulty:")).pack(side="left")
        for name in difficulty_sliders.PRESET_NAMES:
            # Not a busy control: Load Manifest Settings rebuilds this line (as the rows' Settings... buttons).
            ttk.Button(line, text=T(difficulty_sliders.PRESET_WORDS[name]),
                       command=lambda name=name: self.select_difficulty_preset(name)).pack(
                side="left", padx=(6, 0))
        self._help_button(line, "difficulty_presets").pack(side="left", padx=(4, 0))
        return line

    def select_owners_default_settings(self) -> None:
        """Owner's Defaults: every patch but OWNERS_DEFAULT_OFF_SETTING_IDS (the cheats and both invisible-furniture
        rows too)."""
        wanted = owners_default_selection(self.settings)
        with self._bulk_setting_change():
            for setting_id, var in self.setting_vars.items():
                var.set(setting_id in wanted)
        # Each Difficulty Slider at its Owner's Defaults number (Prices 2x, Salary 0.5x, Bank Interest Rate 1% ...).
        self.set_slider_values({slider.key: slider.number(slider.owners_default)
                                for slider in difficulty_sliders.SLIDERS})
        # The Upscaling tab: the AI 4K Filter ticked above at Strength 50, Picture size Off (black bars) (the owner,
        # 2026-12-12: "i want stretch to screen off in owners defaults").
        self.set_upscaling_fit("off")
        self.set_sharp_picture_style(picture_styles.DEFAULT)
        self.set_sharp_picture_strength(picture_styles.STRENGTH_DEFAULT)
        self._set_picture_hd(patcher.SHARP_PICTURE_HD_OWNERS_DEFAULT)   # HD Graphics 4x (the owner, 2026-12-11)
        # Skin Tones (the owner, 2026-12-04: "my entire village to roughly be equal across all skin tones including
        # default"): No preference, Random inheritance on at 50.
        self.set_skin_tone_preference(vf2_skin_tones.NO_PREFERENCE)
        self.set_skin_tone_random(True, vf2_skin_tones.RANDOM_OWNERS_DEFAULT)
        # Twins and triplets: 100 / 100 / 100 (the owner, 2026-12-08: "FOR OWNERS DEFAULTS EQUAL CHANCE OF ALL 3
        # OUTCOMES").
        self.set_skin_tone_twins(vf2_skin_tones.TWINS_OWNERS_DEFAULT)
        # More Events' replacement chance at 50 (the owner, 2026-12-05: "Slider, 50% in OD").
        self.set_more_events_replace_percent(vf2_more_events.REPLACE_PERCENT_OWNERS_DEFAULT)
        self.custom_natural_var.set(True)

    def set_named_settings(self, setting_ids, tick: bool) -> list[str]:
        """Tick (or untick) these settings the way the player's own clicks do: a tick ticks what it needs,
        an untick unticks what needs it. Returns the ids whose box this changed directly."""
        changed = []
        for setting_id in setting_ids:
            var = self.setting_vars.get(setting_id)
            if var is None or self.settings[setting_id].blocked or setting_id in self.informational_settings:
                continue
            if var.get() != tick:
                var.set(tick)          # the trace runs _on_setting_toggled, exactly as for a click
                changed.append(setting_id)
            elif not tick:
                self._auto_unticked.discard(setting_id)   # asked for off: it no longer waits for what it needs
        return changed

    def open_patch_selection_settings(self) -> None:
        """The VV patcher's "Patch Selection Settings..." window, for VF2's one game: a search box, one
        checkbox per patch, and Tick These / Untick These for the chosen patches."""
        existing = getattr(self, "_patch_selection_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return
        if not self.setting_vars:
            messagebox.showinfo(T(PATCH_SELECTION_SETTINGS_TITLE), T("gui.load_manifest_first",
                                                                     "Load a manifest first."), parent=self.root)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title(T(PATCH_SELECTION_SETTINGS_TITLE))
        dialog.transient(self.root)
        dialog.geometry("620x560")
        self._patch_selection_dialog = dialog
        # Both scroll bars, always shown, on the window's page (the owner, 2026-12-12).
        frame = window_page(dialog, padding=12)
        scroll_both.always_resizable(dialog)
        ttk.Label(frame, text=T("gui.selection_heading", "Tick or untick several patches at once"),
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text=T("gui.selection_intro", "Choose patches below, then press Tick These or Untick These. A patch that "
                   "needs another one turns it on too, just as when you tick it yourself, and unticking a patch "
                   "unticks the patches that need it."),
            wraplength=580,
            justify="left",
        ).pack(anchor="w", pady=(4, 8))
        search_row = ttk.Frame(frame)
        search_row.pack(fill="x", pady=(0, 6))
        ttk.Label(search_row, text=T("gui.search", "Search:")).pack(side="left")
        search_var = tk.StringVar()
        search_entry = ttk.Entry(search_row, textvariable=search_var)
        search_entry.pack(side="left", fill="x", expand=True, padx=(6, 0))
        list_box = ttk.Frame(frame)
        list_box.pack(fill="both", expand=True)
        # Asks for little room: the list fills what the window has left, so the buttons under it stay in view.
        canvas = tk.Canvas(list_box, borderwidth=0, highlightthickness=0, height=160)
        scroll_both.bars(canvas, list_box)
        inner = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        choices: list[tuple[str, str, tk.BooleanVar, ttk.Checkbutton]] = []
        for setting_id in self.setting_vars:
            setting = self.settings[setting_id]
            var = tk.BooleanVar(value=False)
            shown = setting_label(setting)
            box = ttk.Checkbutton(inner, text=shown, variable=var)
            if setting.blocked or setting_id in self.informational_settings:
                box.state(["disabled"])
            choices.append((setting_id, shown, var, box))

        def show_matches(*_args) -> None:
            term = search_var.get()
            for *_rest, box in choices:
                box.pack_forget()
            for _setting_id, label, _var, box in choices:
                if patch_name_matches(label, term):
                    box.pack(anchor="w", padx=(6, 0))
            canvas.yview_moveto(0)

        search_var.trace_add("write", show_matches)
        show_matches()
        self._patch_selection_choices = choices
        self._patch_selection_search = search_var

        def apply(tick: bool) -> None:
            chosen = [setting_id for setting_id, _label, var, _box in choices if var.get()]
            if not chosen:
                messagebox.showinfo(T(PATCH_SELECTION_SETTINGS_TITLE),
                                    T("gui.tick_one_first", "Tick at least one patch in the list first."),
                                    parent=dialog)
                return
            self.last_selection_problem = ""
            if tick:
                # two patches that cannot be on together are refused, never half done (as VF1's window)
                for setting_id in chosen:
                    clash = [o for o in getattr(self.settings[setting_id], "excludes", ()) if o in chosen]
                    if clash:
                        self.last_selection_problem = T(
                            "gui.cannot_both_be_on", "{first} and {second} cannot both be on. Choose one of them.",
                            first=setting_label(self.settings[setting_id]),
                            second=setting_label(self.settings[clash[0]]))
                        if not getattr(self, "quiet_selection", False):
                            messagebox.showerror(T(PATCH_SELECTION_SETTINGS_TITLE), self.last_selection_problem,
                                                 parent=dialog)
                        return
            self.set_named_settings(chosen, tick)
            done = [setting_id for setting_id in chosen if self.setting_vars[setting_id].get() == tick]
            names = ", ".join(setting_label(self.settings[setting_id]) for setting_id in chosen)
            # one line for one patch and one for any other number (a translation file's choice needs a declared
            # number, vf2_translation_format.DECLARED, which a window line's {count} is not)
            if tick and len(done) == 1:
                self.status_var.set(T("gui.ticked_one_patch", "Ticked 1 patch: {names}.", names=names))
            elif tick:
                self.status_var.set(T("gui.ticked_patches", "Ticked {count} patches: {names}.", count=len(done),
                                      names=names))
            elif len(done) == 1:
                self.status_var.set(T("gui.unticked_one_patch", "Unticked 1 patch: {names}.", names=names))
            else:
                self.status_var.set(T("gui.unticked_patches", "Unticked {count} patches: {names}.", count=len(done),
                                      names=names))

        self._patch_selection_apply = apply
        buttons = ttk.Frame(frame)
        # Packed ahead of the list: on a window too short for everything (a larger Windows display scaling) the
        # list, which scrolls, gives up the room, never these buttons.
        buttons.pack(side="bottom", fill="x", pady=(10, 0), before=list_box)
        ttk.Button(buttons, text=T("gui.tick_these", "Tick These"), command=lambda: apply(True)).pack(side="left")
        ttk.Button(buttons, text=T("gui.untick_these", "Untick These"), command=lambda: apply(False)).pack(
            side="left", padx=(8, 0))
        ttk.Button(buttons, text=T(CLOSE), command=dialog.destroy).pack(side="right")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        search_entry.focus_set()

    # -- Difficulty Sliders ----------------------------------------------------

    def set_slider_values(self, values: dict[str, int | float]) -> None:
        """Set some sliders' numbers (kept within 0.1..10), save them, and move any open window to them."""
        changed = False
        for key, value in values.items():
            slider = difficulty_sliders.SLIDER_BY_KEY.get(key)
            clamped = slider.clamp(value) if slider is not None else None
            if clamped is not None and self.slider_values.get(key) != clamped:
                self.slider_values[key] = clamped
                changed = True
        try:
            if changed:             # nothing is written when every number is already the one asked for
                save_saved_sliders(self.slider_values)
        except OSError as exc:
            self._append_log(f"Could not save the Difficulty Sliders: {exc}\n")
        if changed:
            # Its Run Log line waits until the number has stayed the same a moment (a drag is one line).
            with contextlib.suppress(tk.TclError):
                if self._slider_log_job is not None:
                    self.root.after_cancel(self._slider_log_job)
                self._slider_log_job = self.root.after(DIFFICULTY_SLIDER_LOG_DELAY_MS, self.log_slider_changes)
        for window in list(self.slider_windows.values()):
            with contextlib.suppress(tk.TclError, AttributeError):
                if window.winfo_exists():
                    window._vf2_show()
        page = self.difficulty_sliders_window
        with contextlib.suppress(tk.TclError, AttributeError):
            if page is not None and page.winfo_exists():
                page._vf2_show()

    def _slider_name(self, slider) -> str:
        """A slider's patch name in English, for the Run Log (which stays English)."""
        return self.settings[slider.setting_id].label if slider.setting_id in self.settings else slider.label

    def _slider_shown_name(self, slider) -> str:
        """A slider's patch name as the windows show it (the manifest's row, in the chosen translation)."""
        return setting_label(self.settings[slider.setting_id]) if slider.setting_id in self.settings else \
            T(slider.label)

    def log_slider_changes(self) -> None:
        """Write a Run Log line for each Difficulty Slider whose number differs from the one last logged (a window
        closing and the patcher closing call this at once)."""
        if self._slider_log_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self._slider_log_job)
            self._slider_log_job = None
        with contextlib.suppress(tk.TclError):
            for slider in difficulty_sliders.SLIDERS:
                was = self._slider_logged.get(slider.key, slider.default_number)
                now = self.slider_values.get(slider.key, slider.default_number)
                if now != was:
                    self._slider_logged[slider.key] = now
                    self._append_log(DIFFICULTY_SLIDER_LOG.format(
                        name=self._slider_name(slider), number=slider.text_for(now) + slider.unit,
                        was=slider.text_for(was) + slider.unit) + "\n")

    def _slider_log_closed(self, event) -> None:
        """The patcher's window is going: its wait is cancelled (never left to run on a closed window) and any line
        still waiting is written, if the Run Log is still there."""
        if event.widget is self.root:
            self.log_slider_changes()

    def _slider_window_closes(self, dialog: tk.Toplevel, rows: list) -> None:
        """When `dialog` (the page or a row's Settings... window) closes: a Difficulty Slider line still waiting is
        written at once, and its sliders are no longer grayed by the ticks."""
        def closed(event) -> None:
            if event.widget is not dialog:
                return
            self.log_slider_changes()
            self.difficulty_slider_rows[:] = [row for row in self.difficulty_slider_rows if row not in rows]
            if self.difficulty_sliders_window is dialog:
                self.difficulty_sliders_window = None
        dialog.bind("<Destroy>", closed, add="+")

    def open_slider_settings(self, setting_id: str) -> tk.Toplevel:
        """A Difficulty Slider's Settings window: a track (logarithmic, 0.1 to 10, 1 in the middle, its ends labelled
        -10 and 10 as in the Virtual Villagers patcher), a number box beside it and its "?" guide.  A second click
        brings the window forward.  The number is saved at once and used the next time the patches are applied."""
        existing = self.slider_windows.get(setting_id)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        slider = difficulty_sliders.SLIDER_BY_SETTING[setting_id]
        label = self._slider_shown_name(slider)
        dialog, frame = self._scrolling_dialog(T(SETTINGS_WINDOW_TITLE, patch=label))
        self.slider_windows[setting_id] = dialog
        ttk.Label(frame, text=label, font=("Segoe UI", 10, "bold"), wraplength=520, justify="left").pack(anchor="w")
        meaning = T(slider.meaning)
        meaning = T("gui.slider_meaning", "{meaning}.", meaning=meaning[:1].upper() + meaning[1:])
        ttk.Label(frame, text=meaning, wraplength=520, justify="left").pack(anchor="w", pady=(4, 0))
        intro = T(difficulty_sliders.RATE_SETTINGS_INTRO if slider.percent else difficulty_sliders.SETTINGS_INTRO)
        ttk.Label(frame, text=intro, wraplength=520, justify="left").pack(anchor="w", pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        scale, box, show, commit = self._slider_line(line, slider)
        # Grayed, with the Difficulty Sliders page's note, while the patch is not ticked (the main PC, 2026-12-13).
        note = ttk.Label(line, text="", foreground="#666666", wraplength=300, justify="left")
        note.pack(side="left", padx=(8, 0))
        row = (setting_id, scale, box, note)
        self.difficulty_slider_rows.append(row)
        self._slider_window_closes(dialog, [row])
        dialog._vf2_note = note
        self._refresh_difficulty_sliders()
        od = slider.text_for(slider.number(slider.owners_default)) + slider.unit
        normal = slider.text_for(slider.default_number) + slider.unit
        ttk.Label(frame, text=T("gui.slider_presets_note", "Owner's Defaults sets it to {owners_default}. Default "
                                "Patches sets it to {default}.", owners_default=od, default=normal),
                  wraplength=520, justify="left", foreground="#555555").pack(anchor="w", pady=(8, 0))
        show()

        def close() -> None:
            if box.instate(["!disabled"]):
                commit()                        # a number typed and not yet taken
            self.slider_windows.pop(setting_id, None)
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T(CLOSE), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog._vf2_show = show
        dialog._vf2_scale = scale
        dialog._vf2_box = box
        dialog._vf2_commit = commit
        dialog._vf2_close = close
        self._center_dialog(dialog)
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()                   # held the Windows way while open
        return dialog

    def _slider_line(self, line: tk.Widget, slider) -> tuple[tk.Scale, ttk.Entry, object, object]:
        """One Difficulty Slider kept whole on `line` (its row's Settings... window and the Difficulty Sliders page):
        its track's two ends, the track (moving it sets the number and saves), the number box and the "?". Returns the
        track, the box, show() (the box and the knob go to the number kept) and commit() (the box's number is taken)."""
        # A multiplier runs on the logarithmic track; the bank's rate is a whole percent on a plain one (1% .. 11%).
        if slider.percent:
            to_position, from_position, steps = (lambda v: int(v) - slider.minimum,
                                                 lambda p: slider.minimum + int(round(float(p))),
                                                 slider.maximum - slider.minimum)
        else:
            to_position, from_position, steps = (difficulty_sliders.track_position, difficulty_sliders.track_value,
                                                 difficulty_sliders.TRACK_STEPS)
        position = tk.IntVar(value=to_position(self.slider_values[slider.key]))
        text = tk.StringVar()

        def show() -> None:
            value = self.slider_values[slider.key]
            text.set(slider.label_for(value))
            if from_position(position.get()) != value:
                position.set(to_position(value))

        def moved(_value=None) -> None:
            value = from_position(position.get())
            if value != self.slider_values[slider.key]:
                self.set_slider_values({slider.key: value})
            else:
                text.set(slider.label_for(value))

        def commit(_event=None) -> None:
            value = slider.parse(text.get())
            if value is None:
                show()
                return
            self.set_slider_values({slider.key: value})
            show()

        ttk.Label(line, text=slider.label_for(slider.number(slider.minimum))).pack(side="left")
        scale = tk.Scale(line, variable=position, orient="horizontal", from_=0, to=steps,
                         resolution=1, length=240, showvalue=False, command=moved)
        scale.pack(side="left", padx=(4, 4))
        ttk.Label(line, text=slider.label_for(slider.number(slider.maximum))).pack(side="left")
        box = ttk.Entry(line, textvariable=text, width=6, justify="right")
        box.pack(side="left", padx=(8, 0))
        for sequence in ("<Return>", "<KP_Enter>", "<FocusOut>"):
            box.bind(sequence, commit)
        self._help_button(line, slider.setting_id).pack(side="left", padx=(4, 0))
        return scale, box, show, commit

    def open_difficulty_sliders(self) -> tk.Toplevel:
        """The Difficulty Sliders page (the Virtual Villagers patcher's, src/vv_fun_patcher_gui.py
        _open_difficulty_sliders): the Difficulty presets' line, then every slider, each with its patch's name, its
        track, number box and "?" (_slider_line, as in the row's Settings... window: the same number, saved at once),
        grayed out with a note while its patch is not ticked. A second click brings the page forward. Not held, as the
        Virtual Villagers patcher's: the rows can be ticked while it is open, and the notes follow. Its changes are
        written to the Run Log as every slider change is (set_slider_values)."""
        existing = self.difficulty_sliders_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        dialog, frame = self._scrolling_dialog(T(DIFFICULTY_SLIDERS_TITLE))
        self.difficulty_sliders_window = dialog
        ttk.Label(frame, text=T(DIFFICULTY_SLIDERS_TITLE), font=("Segoe UI", 10, "bold"), wraplength=560,
                  justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(DIFFICULTY_SLIDERS_INTRO), wraplength=560, justify="left").pack(anchor="w",
                                                                                               pady=(4, 6))
        self._difficulty_presets_line(frame).pack(anchor="w", pady=(0, 6))
        rows = []
        shows, commits = [], []
        for slider in difficulty_sliders.SLIDERS:
            line = ttk.Frame(frame)
            line.pack(fill="x", anchor="w", pady=2)
            name = self._slider_shown_name(slider)
            ttk.Label(line, text=T(LABEL_COLON, label=name)).pack(side="left", padx=(0, 4))      # the patch's name
            scale, box, show, commit = self._slider_line(line, slider)
            note = ttk.Label(line, text="", foreground="#666666", wraplength=300, justify="left")
            note.pack(side="left", padx=(8, 0))
            rows.append((slider.setting_id, scale, box, note))
            shows.append(show)
            commits.append(commit)
            show()
        self.difficulty_slider_rows.extend(rows)
        self._slider_window_closes(dialog, rows)        # a line still waiting is written as the page closes

        def changed() -> None:
            # set_slider_values changed a number (here, in a row's window, a level, Owner's Defaults ...).
            for show in shows:
                with contextlib.suppress(tk.TclError):
                    show()

        def close() -> None:
            # Numbers typed and not yet taken, as a row's window takes them: all read first, as taking one shows
            # every line's kept number again.
            typed = {slider.key: slider.parse(box.get())
                     for slider, (_id, _scale, box, _note) in zip(difficulty_sliders.SLIDERS, rows)
                     if box.instate(["!disabled"])}
            self.set_slider_values({key: value for key, value in typed.items() if value is not None})
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T(CLOSE), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog._vf2_show = changed
        dialog._vf2_close = close
        dialog._vf2_rows = rows
        dialog._vf2_commits = commits
        self._refresh_difficulty_sliders()
        return dialog

    def _refresh_difficulty_sliders(self) -> None:
        """Gray out each slider on the Difficulty Sliders page and in the rows' Settings... windows whose patch is not
        ticked, with a note (the Virtual Villagers patcher's _refresh_difficulty_sliders)."""
        rows = self.difficulty_slider_rows
        for row in list(rows):
            setting_id, scale, box, note = row
            try:
                if not scale.winfo_exists():
                    rows.remove(row)
                    continue
                variable = self.setting_vars.get(setting_id)
                on = bool(variable is not None and variable.get())
                scale.configure(state="normal" if on else "disabled")
                box.state(["!disabled"] if on else ["disabled"])
                note.configure(text="" if on else T(DIFFICULTY_SLIDER_OFF_NOTE))
            except tk.TclError:
                rows.remove(row)

    # -- Skin Tones' Settings window ---------------------------------------------

    def set_skin_tone_random(self, on: bool, chance: int | None = None) -> tuple[bool, int]:
        """Turn Random Inheritance on or off and set its chance (1..100; None keeps it), save them, and show them in an
        open window."""
        chance = self.skin_tone_random_percent if chance is None else min(max(int(chance), 1), 100)
        on = bool(on)
        if (on, chance) != (self.skin_tone_random_on, self.skin_tone_random_percent):
            self.skin_tone_random_on, self.skin_tone_random_percent = on, chance
            try:
                save_saved_skin_tone_random(on, chance)
            except OSError as exc:
                self._append_log(f"Could not save Skin Tones' Random inheritance: {exc}\n")
        window = self.skin_tone_window
        with contextlib.suppress(tk.TclError, AttributeError):
            if window is not None and window.winfo_exists():
                window._vf2_show()
        return on, chance

    def set_skin_tone_twins(self, weights) -> tuple[int, int, int]:
        """Set the Twins and triplets sliders (same, inherit, random; each snapped to 0..100 in steps of 5), save them,
        and show them in an open window."""
        weights = tuple(snap_skin_tone_twins(w) for w in weights)
        if weights != self.skin_tone_twins:
            self.skin_tone_twins = weights
            try:
                save_saved_skin_tone_twins(weights)
            except OSError as exc:
                self._append_log(f"Could not save Skin Tones' Twins and triplets sliders: {exc}\n")
        window = self.skin_tone_window
        with contextlib.suppress(tk.TclError, AttributeError):
            if window is not None and window.winfo_exists():
                window._vf2_show()
        return weights

    def set_skin_tone_preference(self, value) -> int:
        """Choose the Preferred skin tone (a label, 0..10 or 15), save it, and show it in an open window."""
        chosen = vf2_skin_tones.preference_from(value)
        if chosen != self.skin_tone_preference:
            self.skin_tone_preference = chosen
            try:
                save_saved_skin_tone_preference(chosen)
            except OSError as exc:
                self._append_log(f"Could not save the Preferred skin tone: {exc}\n")
        window = self.skin_tone_window
        with contextlib.suppress(tk.TclError, AttributeError):
            if window is not None and window.winfo_exists():
                window._vf2_show()
        return chosen

    def open_skin_tone_settings(self) -> tk.Toplevel:
        """Skin Tones' Settings window: the Preferred skin tone (No preference, Default/Base Game or S1..S10) and its "?"
        guide, which shows the ten tones on a woman and a man; and Random inheritance, a tick and its "Chance of random
        skin tone" slider (1..100, usable only while ticked); and Twins and triplets, three sliders (Same tone, Each
        inherits from the parents, Each random; 0..100 in steps of 5) with each outcome's chance shown beside them and a
        note when all three are at 0. Each choice is saved at once and used the next time the patches are applied."""
        existing = self.skin_tone_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        label = setting_label(self.settings[SKIN_TONES_SETTING_ID]) if SKIN_TONES_SETTING_ID in self.settings else \
            T("gui.skin_tones", "Skin Tones")
        dialog, frame = self._scrolling_dialog(T(SETTINGS_WINDOW_TITLE, patch=label))
        self.skin_tone_window = dialog
        ttk.Label(frame, text=label, font=("Segoe UI", 10, "bold"), wraplength=520, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(SKIN_TONE_SETTINGS_INTRO), wraplength=520, justify="left").pack(anchor="w",
                                                                                               pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        ttk.Label(line, text=T("gui.preferred_skin_tone", "Preferred skin tone:")).pack(side="left")
        # the choices in the chosen translation, read back by their place (vf2_skin_tones.PREFERENCE_VALUES)
        shown_choices = [T(words) for words in SKIN_TONE_PREFERENCE_WORDS]

        def shown_preference() -> str:
            values = vf2_skin_tones.PREFERENCE_VALUES
            preferred = self.skin_tone_preference
            return shown_choices[values.index(preferred) if preferred in values else 0]

        choice = tk.StringVar(value=shown_preference())
        box = ttk.Combobox(line, textvariable=choice, values=shown_choices, state="readonly",
                           width=max(18, max(map(len, shown_choices)) + 1))
        box.pack(side="left", padx=(8, 0))
        box.bind("<<ComboboxSelected>>", lambda _event: self.set_skin_tone_preference(
            vf2_skin_tones.PREFERENCE_VALUES[shown_choices.index(choice.get())] if choice.get() in shown_choices
            else choice.get()))
        self._help_button(line, "skin_tone_preference").pack(side="left", padx=(4, 0))
        random_on = tk.BooleanVar(value=self.skin_tone_random_on)
        random_tick = ttk.Checkbutton(frame, text=T(SKIN_TONE_RANDOM_LABEL), variable=random_on,
                                      command=lambda: self.set_skin_tone_random(random_on.get()))
        random_tick.pack(anchor="w", pady=(10, 0))
        chance_line = ttk.Frame(frame)
        chance_line.pack(fill="x", anchor="w", padx=(22, 0), pady=(2, 0))
        ttk.Label(chance_line, text=T(SKIN_TONE_RANDOM_CHANCE_LABEL)).pack(side="left")
        chance = tk.IntVar(value=self.skin_tone_random_percent)
        chance_words = tk.StringVar(value=T(PERCENT, value=self.skin_tone_random_percent))
        slider = tk.Scale(chance_line, variable=chance, orient="horizontal", from_=1, to=100, resolution=1,
                          length=240, showvalue=False,
                          command=lambda value: self.set_skin_tone_random(random_on.get(), int(float(value))))
        slider.pack(side="left", padx=(8, 4))
        ttk.Label(chance_line, textvariable=chance_words, width=5).pack(side="left")
        ttk.Label(frame, text=T(SKIN_TONE_RANDOM_NOTE), wraplength=500, justify="left",
                  foreground="#555555").pack(anchor="w", padx=(22, 0), pady=(2, 0))
        # Twins and triplets: three sliders 0..100 in steps of 5, each outcome's chance shown live, a note at 0/0/0.
        heading = ttk.Frame(frame)
        heading.pack(fill="x", anchor="w", pady=(10, 2))
        ttk.Label(heading, text=T(SKIN_TONE_TWINS_LABEL)).pack(side="left")
        twins_names = [T(text) for text in SKIN_TONE_TWINS_SLIDER_LABELS]
        width = max(len(text) for text in twins_names) + 1
        twins_vars, twins_words, twins_sliders = [], [], []
        for k, text in enumerate(twins_names):
            row = ttk.Frame(frame)
            row.pack(fill="x", anchor="w", padx=(22, 0), pady=1)
            ttk.Label(row, text=text, width=width).pack(side="left")
            value = tk.IntVar(value=self.skin_tone_twins[k])
            words = tk.StringVar(value="")

            def moved(raw, k=k) -> None:
                weights = list(self.skin_tone_twins)
                weights[k] = snap_skin_tone_twins(raw)
                self.set_skin_tone_twins(weights)

            twin_slider = tk.Scale(row, variable=value, orient="horizontal", from_=0, to=vf2_skin_tones.TWINS_MAX,
                                   resolution=vf2_skin_tones.TWINS_STEP, length=220, showvalue=False, command=moved)
            twin_slider.pack(side="left", padx=(8, 4))
            ttk.Label(row, textvariable=words, width=11).pack(side="left")
            twins_vars.append(value)
            twins_words.append(words)
            twins_sliders.append(twin_slider)
        twins_chances = tk.StringVar(value=skin_tone_twins_chances_text(self.skin_tone_twins))
        ttk.Label(frame, textvariable=twins_chances).pack(anchor="w", padx=(22, 0), pady=(2, 0))
        twins_zero = ttk.Label(frame, text=T(SKIN_TONE_TWINS_ALL_ZERO), wraplength=500, justify="left",
                               foreground="#555555")
        twins_note = ttk.Label(frame, text=T(SKIN_TONE_TWINS_NOTE), wraplength=500, justify="left",
                               foreground="#555555")
        twins_note.pack(anchor="w", padx=(22, 0), pady=(2, 0))
        ttk.Label(frame, text=T(SKIN_TONE_SETTINGS_NOTE), wraplength=520, justify="left",
                  foreground="#555555").pack(anchor="w", pady=(8, 0))

        def show() -> None:
            choice.set(shown_preference())
            random_on.set(self.skin_tone_random_on)
            if chance.get() != self.skin_tone_random_percent:
                chance.set(self.skin_tone_random_percent)
            chance_words.set(T(PERCENT, value=self.skin_tone_random_percent))
            slider.configure(state="normal" if self.skin_tone_random_on else "disabled")
            shares = vf2_skin_tones.twins_percentages(*self.skin_tone_twins)
            for value, words, weight, share in zip(twins_vars, twins_words, self.skin_tone_twins, shares):
                if value.get() != weight:
                    value.set(weight)
                words.set(skin_tone_twins_slider_text(weight, share))
            twins_chances.set(skin_tone_twins_chances_text(self.skin_tone_twins))
            if sum(self.skin_tone_twins) == 0:
                twins_zero.pack(anchor="w", padx=(22, 0), pady=(2, 0), before=twins_note)
            else:
                twins_zero.pack_forget()

        def close() -> None:
            self.skin_tone_window = None
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T(CLOSE), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog._vf2_show = show
        dialog._vf2_box = box
        dialog._vf2_random = random_tick
        dialog._vf2_chance = slider
        dialog._vf2_twins = twins_sliders
        dialog._vf2_twins_chances = twins_chances
        dialog._vf2_twins_zero = twins_zero
        show()
        dialog._vf2_close = close
        self._center_dialog(dialog)
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()                   # held the Windows way while open
        return dialog

    # -- More Events' Settings window ---------------------------------------------

    def set_more_events_replace_percent(self, percent) -> int:
        """Choose the replacement chance (kept to 0..100 on a step of 5), save it, and show it in an open window."""
        chosen = vf2_more_events.replace_percent(percent)
        if chosen != self.more_events_replace_percent:
            self.more_events_replace_percent = chosen
            try:
                save_saved_more_events_replace_percent(chosen)
            except OSError as exc:
                self._append_log(f"Could not save More Events' replacement chance: {exc}\n")
        window = self.more_events_window
        with contextlib.suppress(tk.TclError, AttributeError):
            if window is not None and window.winfo_exists():
                window._vf2_show()
        return chosen

    def open_more_events_settings(self) -> tk.Toplevel:
        """More Events' Settings window: the replacement chance slider (label, track, number box and "?"), 0 to 100%
        in steps of 5. The choice is saved at once and used the next time the patches are applied."""
        existing = self.more_events_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        label = setting_label(self.settings[MORE_EVENTS_SETTING_ID]) if MORE_EVENTS_SETTING_ID in self.settings else \
            T("gui.more_events", "More Events")
        dialog, frame = self._scrolling_dialog(T(SETTINGS_WINDOW_TITLE, patch=label))
        self.more_events_window = dialog
        ttk.Label(frame, text=label, font=("Segoe UI", 10, "bold"), wraplength=520, justify="left").pack(anchor="w")
        ttk.Label(frame, text=T(MORE_EVENTS_SETTINGS_INTRO), wraplength=520, justify="left").pack(anchor="w",
                                                                                                 pady=(4, 8))
        line = ttk.Frame(frame)
        line.pack(fill="x", anchor="w")
        ttk.Label(line, text=T(LABEL_COLON, label=T(MORE_EVENTS_REPLACE_LABEL))).pack(side="left", padx=(0, 4))
        ttk.Label(line, text=T(PERCENT, value=0)).pack(side="left")
        position = tk.IntVar(master=line, value=self.more_events_replace_percent)

        def moved(_value) -> None:
            self.set_more_events_replace_percent(position.get())

        scale = tk.Scale(line, variable=position, orient="horizontal", from_=0,
                         to=vf2_more_events.REPLACE_PERCENT_MAX, resolution=vf2_more_events.REPLACE_PERCENT_STEP,
                         length=200, showvalue=False, command=moved)
        scale.pack(side="left")
        ttk.Label(line, text=T(PERCENT, value=vf2_more_events.REPLACE_PERCENT_MAX)).pack(side="left")
        text = tk.StringVar(master=line)
        box = ttk.Entry(line, textvariable=text, width=5, justify="right")
        box.pack(side="left", padx=(6, 0))
        self._help_button(line, "more_events_replace_percent").pack(side="left", padx=(4, 0))
        ttk.Label(frame, text=more_events_settings_note(), wraplength=520, justify="left",
                  foreground="#555555").pack(anchor="w", pady=(8, 0))

        def show() -> None:
            value = self.more_events_replace_percent
            text.set(T(PERCENT, value=value))
            if position.get() != value:
                position.set(value)

        def commit(_event=None) -> None:
            try:
                typed = text.get().strip().rstrip("%").strip().replace(",", ".")
            except tk.TclError:
                return       # the window is closing
            try:
                number = float(typed)
            except ValueError:
                show()       # nothing like a number: the slider's number again
                return
            self.set_more_events_replace_percent(number)
            show()

        show()
        box.bind("<Return>", commit)
        box.bind("<KP_Enter>", commit)
        box.bind("<FocusOut>", commit)

        def close() -> None:
            commit()                        # a number typed and not yet taken
            self.more_events_window = None
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T(CLOSE), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog._vf2_show = show
        dialog._vf2_scale = scale
        dialog._vf2_box = box
        dialog._vf2_commit = commit
        dialog._vf2_close = close
        self._center_dialog(dialog)
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()                   # held the Windows way while open
        return dialog

    # -- the Upscaling tab --------------------------------------------------------
    def _build_picture_tab(self, tab: ttk.Frame) -> None:
        """The Upscaling tab (the Virtual Villagers Fun Patcher's, the owner 2026-12-11: every picture setting here and
        only here): Picture size (Off or Stretch to Screen), the AI 4K Filter's switch (Sharp Full Screen Picture's
        tick) with its style (the AI 4K Filter, with its Strength slider, and Pixel-Sharp; the kit's Upscaled Art is
        held), a place for HD art, and a live preview (the picture kit's filter_preview.py) of the game's Details
        screen with those settings. Sized to its words: each explanation wraps to the tab's width."""
        tab.columnconfigure(0, weight=1)
        wrapped: list[ttk.Label] = []
        # until the tab has its width: about 70 characters of the font in use (it grows with Windows scaling)
        start = tkfont.nametofont("TkDefaultFont", root=self.root).measure("0") * 70

        def words(parent, text: str, **grid) -> ttk.Label:
            label = ttk.Label(parent, text=text, justify="left", wraplength=start)
            label.grid(sticky="w", **grid)
            wrapped.append(label)
            return label

        intro = ttk.Frame(tab)
        intro.grid(row=0, column=0, sticky="ew")
        intro.columnconfigure(0, weight=1)
        words(intro, T(UPSCALING_TAB_INTRO), row=0, column=0)
        self._help_button(intro, "picture_tab").grid(row=0, column=1, sticky="ne", padx=(6, 0))
        box = ttk.LabelFrame(tab, text=T(UPSCALING_GAME_BOX), style="Section.TLabelframe", padding=10)
        box.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        box.columnconfigure(0, weight=1)
        # Picture size: one line, Off or Stretch to Screen (Off is never grayed out; Stretch to Screen is, with a note
        # under the line, while a patch it needs is unticked). The buttons show what a patch uses: the choice, but Off
        # while Stretch to Screen is grayed out (the choice, self.upscaling_fit, is kept).
        fit_box = ttk.Frame(box)
        fit_box.grid(row=0, column=0, sticky="ew")
        fit = ttk.Frame(fit_box)
        fit.pack(anchor="w")
        self.upscaling_fit_line = fit
        ttk.Label(fit, text=T(UPSCALING_FIT_LABEL)).pack(side="left", padx=(0, 6))
        self.upscaling_fit_var = tk.StringVar(master=self.root, value=self.upscaling_fit)
        self.upscaling_fit_buttons: list[ttk.Radiobutton] = []
        for value, text in UPSCALING_FITS:
            button = ttk.Radiobutton(fit, text=T(text), value=value, variable=self.upscaling_fit_var,
                                     command=lambda: self.set_upscaling_fit(self.upscaling_fit_var.get()))
            button.pack(side="left", padx=(0, 10))
            self.upscaling_fit_buttons.append(button)
        self._help_button(fit, "sharp_picture_fit").pack(side="left")
        self.upscaling_stretch_note = ttk.Label(fit_box, text="", justify="left", wraplength=start)
        wrapped.append(self.upscaling_stretch_note)
        # The AI 4K Filter: its switch (Sharp Full Screen Picture's tick, bound when the manifest is loaded), then its
        # style and Strength, grayed out while it is off.
        switch = ttk.Frame(box)
        switch.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.upscaling_filter_check = ttk.Checkbutton(switch, text=T(UPSCALING_FILTER_LABEL), state="disabled")
        self.upscaling_filter_check.pack(side="left")
        self._help_button(switch, SHARP_PICTURE_SETTING_ID).pack(side="left", padx=(6, 0))
        filter_box = ttk.Frame(box, padding=(20, 0, 0, 0))
        filter_box.grid(row=2, column=0, sticky="ew")
        filter_box.columnconfigure(0, weight=1)
        self.upscaling_filter_box = filter_box
        words(filter_box, T(UPSCALING_FILTER_NOTE), row=0, column=0)
        self.picture_style_var = tk.StringVar(master=self.root, value=self.sharp_picture_style)
        self.picture_style_radios: dict[str, ttk.Radiobutton] = {}
        row = 1
        for value, label, about in PICTURE_STYLES:
            if value in UPSCALING_STYLE_WORDS:
                label, about = (T(text) for text in UPSCALING_STYLE_WORDS[value])
            radio = ttk.Radiobutton(filter_box, text=label, value=value, variable=self.picture_style_var,
                                    command=lambda: self.set_sharp_picture_style(self.picture_style_var.get()))
            radio.grid(row=row, column=0, sticky="w", pady=(4, 0))
            self.picture_style_radios[value] = radio
            words(filter_box, about, row=row + 1, column=0, padx=(22, 0))
            row += 2
            if value == picture_styles.AI_4K:
                # the AI 4K Filter's Strength, under its line: 0 to 100 in steps of 5, the number beside it
                words(filter_box, T(UPSCALING_STRENGTH_LABEL), row=row, column=0, padx=(22, 0), pady=(4, 0))
                line = ttk.Frame(filter_box)
                line.grid(row=row + 1, column=0, sticky="w", padx=(22, 0))
                ttk.Label(line, text=str(picture_styles.STRENGTH_MIN)).pack(side="left")
                self.picture_strength_var = tk.IntVar(master=self.root, value=self.sharp_picture_strength)
                self.picture_strength_scale = tk.Scale(
                    line, variable=self.picture_strength_var, orient="horizontal", from_=picture_styles.STRENGTH_MIN,
                    to=picture_styles.STRENGTH_MAX, resolution=picture_styles.STRENGTH_STEP, length=240,
                    showvalue=False, command=lambda _value: self.set_sharp_picture_strength(
                        self.picture_strength_var.get()))
                self.picture_strength_scale.pack(side="left", padx=4)
                ttk.Label(line, text=str(picture_styles.STRENGTH_MAX)).pack(side="left")
                self.picture_strength_number = ttk.Label(line, text=str(self.sharp_picture_strength), width=4,
                                                         anchor="e")
                self.picture_strength_number.pack(side="left", padx=(8, 0))
                row += 2
        # HD Graphics (Disabled / 2x / 4x) between the filter and the preview, as on the Virtual Villagers Fun
        # Patcher's Upscaling tab.
        self.upscaling_hd_frame = ttk.Frame(box)
        self.upscaling_hd_frame.grid(row=3, column=0, sticky="ew")
        self._build_picture_hd(self.upscaling_hd_frame)
        # the live preview (picture kit v6; the owner, 2026-12-09: "make the pic a screenshot of the details screen
        # with a villager on it! for each individual games"): Virtual Families 2's Details screen with one family
        # member, drawn from the vanilla game folder (vf2_picture_preview); the kit's test picture without one.
        # Since kit v7 the pane's worker thread holds only the scene function (a plain module function, no Tk
        # object), and the pane stops by itself when the window closes, so nothing here waits for it.
        # Since kit 7.1 the pane's words are the patcher's to translate: each is a `patch/preview.<key>` line of the
        # Translations template (runtime/tools/gen_vf2_patch_strings.py, preview_word_rows), shown in the translation
        # chosen in the Translations window, else in English. The picture's own words (the Details screen's labels, Done,
        # Female, Yes) are the game's lines: vf2_picture_preview.screen_words draws them in that translation too, by
        # each line's string id, and _log_picture_preview_words logs their language and any word left in English.
        ttk.Separator(box).grid(row=4, column=0, sticky="ew", pady=8)
        self.picture_preview_box = box
        self._build_picture_preview(self._picture_preview_words())
        self.picture_preview_live = False         # drawn from the first time the tab is chosen, not before
        self.notebook.bind("<<NotebookTabChanged>>", self._picture_preview_shown, add="+")
        self.game_dir_var.trace_add("write", lambda *_args: self._picture_preview_changed())
        self._upscaling_filter_ticked()
        self._refresh_upscaling_fit()

        def rewrap(event) -> None:
            # the tab's width less its padding, the box's frame and padding and the explanations' indent
            width = max(200, event.width - 120)
            for label in wrapped:
                with contextlib.suppress(tk.TclError):
                    if int(label.cget("wraplength") or 0) != width:
                        label.configure(wraplength=width)

        tab.bind("<Configure>", rewrap, add="+")

    def _build_picture_hd(self, parent: tk.Widget) -> None:
        """HD Graphics: its label and three choices on one line (saved at once), and its help under them, the
        dependency in **bold** (as the Virtual Villagers Fun Patcher's build_picture_hd_row)."""
        line = ttk.Frame(parent)
        line.pack(anchor="w", fill="x", pady=(8, 0))
        ttk.Label(line, text=T(PICTURE_HD_LABEL)).pack(side="left", padx=(0, 6))
        for value, label in PICTURE_HD_CHOICES:
            ttk.Radiobutton(line, text=T(label), value=value, variable=self.picture_hd_var).pack(
                side="left", padx=(0, 10))
        for scale, _label in PICTURE_HD_CHOICES[1:]:
            missing = patcher.hd_art_missing(scale, hash_files=False)   # sizes only: the window never waits
            if missing:
                ttk.Label(parent, text=T(PICTURE_HD_NOT_DOWNLOADED, scale=scale, parts=", ".join(missing)),
                          justify="left", wraplength=640).pack(anchor="w", fill="x", pady=(2, 0))
        help_text = self._markup_label(parent, T(PICTURE_HD_HELP))
        help_text.unbind("<MouseWheel>")   # the wheel scrolls this tab, not the Patches tab's list
        help_text.pack(anchor="w", fill="x", pady=(2, 0))

    def picture_hd(self) -> int:
        """The HD Graphics scale now: 0 (Disabled), 2 or 4 (Disabled when the variable holds anything else)."""
        try:
            return patcher.sharp_picture_hd_or_default(self.picture_hd_var.get())
        except (tk.TclError, ValueError, TypeError, AttributeError):
            return 0

    def _set_picture_hd(self, scale: int) -> None:
        self.picture_hd_var.set(patcher.sharp_picture_hd_or_default(scale))   # saved by its trace

    def _save_picture_hd(self) -> None:
        with contextlib.suppress(OSError, TypeError, ValueError):
            save_picture_hd(self.picture_hd())

    def upscaling_filter_on(self) -> bool:
        """Whether the AI 4K Filter's switch (Sharp Full Screen Picture's tick) is on."""
        var = getattr(self, "setting_vars", {}).get(SHARP_PICTURE_SETTING_ID)
        try:
            return bool(var.get()) if var is not None else False
        except tk.TclError:
            return False

    def upscaling_preview_settings(self) -> tuple[str, int, bool]:
        """What the preview draws: (style, Strength, stretch) as the patch writes them (the plain Pixel-Sharp picture
        with the filter off; for Off, the picture's own shape)."""
        return (upscaling_style(self.upscaling_filter_on(), self.sharp_picture_style), self.sharp_picture_strength,
                self.upscaling_effective_fit() == "stretch")

    def upscaling_build(self, selected: set[str]) -> tuple[set[str], str, str]:
        """What a patch applies for the Upscaling tab, from the ticked patches: (the patches, the style, the patcher's
        fit).

        | filter | Picture size      | vf2sharp_b200.dll | Style=              | Stretch= |
        | off    | Off               | not installed     | -                   | -        |
        | off    | Stretch to Screen | installed         | pixel-sharp         | 1        |
        | on     | Off               | installed         | the chosen style    | 0        |
        | on     | Stretch to Screen | installed         | the chosen style    | 1        |

        Stretch to Screen without the filter adds Sharp Full Screen Picture to this patch only (its tick stays off); it
        needs what the patch needs (Fix Vanilla Game Bugs). While that is unticked the patch uses Off (nothing
        installed): it never fails and never ticks it (upscaling_fallback_message says so in the log). HD Graphics
        without the filter adds it the same way; it needs Fix Vanilla Game Bugs too, and a clear error says so when
        that is not ticked."""
        selected = set(selected)
        filter_on = SHARP_PICTURE_SETTING_ID in selected
        fit = self.upscaling_effective_fit(selected)
        hd = self.picture_hd()
        if hd and not filter_on and SHARP_PICTURE_SETTING_ID in self.settings:
            missing = self.upscaling_stretch_missing(selected)
            if missing:
                raise patcher.PatchError(T(UPSCALING_HD_NEEDS, needs=", ".join(missing)))
        if upscaling_companion_needed(filter_on, fit, hd) and SHARP_PICTURE_SETTING_ID in self.settings:
            selected.add(SHARP_PICTURE_SETTING_ID)
        return (selected, upscaling_style(filter_on, self.sharp_picture_style), upscaling_patcher_fit(fit))

    def _ticked_settings(self) -> set[str]:
        return {setting_id for setting_id, var in getattr(self, "setting_vars", {}).items() if var.get()}

    def upscaling_stretch_missing(self, selected: set[str] | None = None, shown: bool = False) -> list[str]:
        """The names of the unticked patches Stretch to Screen needs, with the filter's switch and the Patches tab as
        they are now (or as `selected` says): none with the filter on (its switch ticks what it needs) or without a
        loaded manifest, else Sharp Full Screen Picture's unticked prerequisites (Fix Vanilla Game Bugs)."""
        settings = getattr(self, "settings", {})
        if SHARP_PICTURE_SETTING_ID not in settings:
            return []
        selected = self._ticked_settings() if selected is None else set(selected)
        if SHARP_PICTURE_SETTING_ID in selected:
            return []
        needs = getattr(self, "setting_prerequisites", {}).get(SHARP_PICTURE_SETTING_ID, frozenset())
        return [setting_label(settings[other]) if shown else settings[other].label
                for other in sorted(needs) if other in settings and other not in selected]

    def upscaling_effective_fit(self, selected: set[str] | None = None) -> str:
        """The Picture size a patch uses: the chosen one, but Off while Stretch to Screen needs an unticked patch."""
        fit = upscaling_fit_or_off(getattr(self, "upscaling_fit", "off"))
        return "off" if fit == "stretch" and self.upscaling_stretch_missing(selected) else fit

    def upscaling_fallback_message(self, selected: set[str] | None = None) -> str | None:
        """The log's line when Stretch to Screen is chosen but a patch it needs is unticked (the patch uses Off)."""
        if upscaling_fit_or_off(getattr(self, "upscaling_fit", "off")) != "stretch":
            return None
        missing = self.upscaling_stretch_missing(selected)
        return patcher.PICTURE_SIZE_OFF_NOTE.format(needs=", ".join(missing)) if missing else None

    def _refresh_upscaling_fit(self) -> None:
        """Stretch to Screen is grayed out, with its note, while a patch it needs is unticked, and the buttons show
        Off; the choice itself (and the settings file) is kept. Follows the Patches tab and the filter's switch."""
        missing = self.upscaling_stretch_missing()
        shown = self.upscaling_effective_fit()
        variable = getattr(self, "upscaling_fit_var", None)
        with contextlib.suppress(tk.TclError):
            if variable is not None and variable.get() != shown:
                variable.set(shown)
        for value, button in zip((key for key, _text in UPSCALING_FITS), getattr(self, "upscaling_fit_buttons", ())):
            with contextlib.suppress(tk.TclError):
                button.state(["disabled"] if value == "stretch" and missing else ["!disabled"])
        note = getattr(self, "upscaling_stretch_note", None)
        if note is not None:
            with contextlib.suppress(tk.TclError):
                if missing:
                    note.configure(text=T(UPSCALING_STRETCH_NEEDS_NOTE,
                                          needs=", ".join(self.upscaling_stretch_missing(shown=True))))
                    if not note.winfo_manager():
                        note.pack(anchor="w", fill="x", padx=(20, 0), pady=(2, 0), after=self.upscaling_fit_line)
                else:
                    note.configure(text="")
                    note.pack_forget()
        self._picture_preview_changed()

    def _bind_upscaling_filter(self, var: tk.BooleanVar) -> None:
        """A loaded manifest's Sharp Full Screen Picture tick becomes the Upscaling tab's AI 4K Filter switch."""
        check = getattr(self, "upscaling_filter_check", None)
        if check is not None:
            with contextlib.suppress(tk.TclError):
                check.configure(variable=var, state="normal")
        var.trace_add("write", lambda *_args: self._upscaling_filter_ticked())
        self._upscaling_filter_ticked()

    def _upscaling_filter_ticked(self) -> None:
        """The filter's switch moved: its style and Strength are grayed out while it is off (the Picture size choice is
        never changed: the owner, 2026-12-12; Stretch to Screen follows _refresh_upscaling_fit); the preview follows."""
        on = self.upscaling_filter_on()
        for radio in getattr(self, "picture_style_radios", {}).values():
            with contextlib.suppress(tk.TclError):
                radio.state(["!disabled"] if on else ["disabled"])
        self._picture_strength_state()
        self._picture_preview_changed()

    @staticmethod
    def _picture_preview_words() -> dict[str, str]:
        """The preview's words in the translation chosen now."""
        import vf2_translations
        text = vf2_translations.patcher_text("vf2")
        return {key: text(f"preview.{key}", english) for key, english in filter_preview.TEXTS.items()}

    def _build_picture_preview(self, words: dict[str, str]) -> None:
        self.picture_preview_words = words
        self.picture_preview = filter_preview.PreviewPane(
            self.picture_preview_box, vf2_picture_preview.preview_scene, self.upscaling_preview_settings,
            lambda: clean_path_text(self.game_dir_var.get()),
            text=lambda key, english: with_pip_command(words.get(key, english)))
        self.picture_preview.frame.grid(row=5, column=0, sticky="w")

    def _translation_words_changed(self) -> None:
        """The Translations window chose, edited or removed a translation: the preview is made again when its words are
        other ones now (its labels are written once, when it is made)."""
        old = getattr(self, "picture_preview", None)
        if old is None:
            return
        words = self._picture_preview_words()
        if words == self.picture_preview_words:
            return
        old.frame.destroy()
        self._build_picture_preview(words)
        self._picture_preview_changed()

    def _picture_preview_changed(self) -> None:
        """Redraw the Upscaling tab's preview (debounced by the pane) after a setting or the game folder changed, once
        the tab has been shown."""
        pane = getattr(self, "picture_preview", None)
        if pane is not None and getattr(self, "picture_preview_live", False):
            self._log_picture_preview_words()
            with contextlib.suppress(tk.TclError):
                pane.changed()

    def _translation_chosen(self) -> None:
        """The Translations window chose a language (vf2_translations_window.open_window hands it this, beside the log):
        the Upscaling preview's game words follow at once, redrawn now when the tab has been shown (else when it is
        first chosen), and the log says so once. The picture kit keeps the scene it drew for a folder
        (PreviewPane._cache, read by its worker): a new dict makes the next draw run the scene again in the new language
        (a draw still running keeps the old dict, so nothing is pulled from under it). The patcher's own words
        (vf2_window_text) are read again: a window opened from now on is in the new language, the main window the next
        time the patcher opens."""
        vf2_window_text.reload()
        self._log_picture_preview_words()
        pane = getattr(self, "picture_preview", None)
        if pane is None:
            return
        pane._cache = {}
        if getattr(self, "picture_preview_live", False):
            with contextlib.suppress(tk.TclError):
                pane.changed()

    def _log_picture_preview_words(self) -> None:
        """The preview picture's game words: their language and each word left in English (with why), in the log
        whenever that changes (vf2_picture_preview.words_log)."""
        try:
            line = vf2_picture_preview.words_log()
        except Exception as exc:        # the preview is still drawn, in English
            line = f"Upscaling preview: the Details screen's game words could not be looked up ({exc}); English."
        if line != getattr(self, "_picture_preview_words_logged", None):
            self._picture_preview_words_logged = line
            with contextlib.suppress(tk.TclError):
                self._append_log(line + "\n")

    def _picture_preview_shown(self, event=None) -> None:
        """The Upscaling tab is chosen: the preview is drawn now and after every change (no drawing before, so a
        window that never shows the tab never starts the preview's worker)."""
        if event is not None:
            with contextlib.suppress(tk.TclError):
                if self.notebook.select() != str(self.picture_holder):
                    return
        if not getattr(self, "picture_preview_live", False):
            self.picture_preview_live = True
            self._picture_preview_changed()

    def _picture_strength_state(self) -> None:
        """The Strength slider is the AI 4K Filter's: grayed out with Pixel-Sharp (as the Fish and Plant Tycoon Fix
        Patcher's Upscaling tab) and while the filter's switch is off."""
        scale = getattr(self, "picture_strength_scale", None)
        if scale is not None:
            on = self.upscaling_filter_on() and self.sharp_picture_style == picture_styles.AI_4K
            with contextlib.suppress(tk.TclError):
                scale.configure(state="normal" if on else "disabled")

    def set_sharp_picture_style(self, style: str) -> str:
        """Choose the Upscaling tab's style, save it, and show it on the tab."""
        chosen = patcher.offered_sharp_picture_style(style)
        if chosen != self.sharp_picture_style:
            self.sharp_picture_style = chosen
            try:
                save_saved_sharp_picture_style(chosen)
            except OSError as exc:
                self._append_log(f"Could not save the Upscaling tab's style: {exc}\n")
        variable = getattr(self, "picture_style_var", None)
        if variable is not None and variable.get() != chosen:
            variable.set(chosen)
        self._picture_strength_state()
        self._picture_preview_changed()
        return chosen

    def set_sharp_picture_strength(self, strength) -> int:
        """Choose the AI 4K Filter's Strength (to the nearest 5, 0..100), save it, and show it on the tab."""
        chosen = picture_strength(strength)
        if chosen != self.sharp_picture_strength:
            self.sharp_picture_strength = chosen
            try:
                save_saved_sharp_picture_strength(chosen)
            except OSError as exc:
                self._append_log(f"Could not save the AI 4K Filter's Strength: {exc}\n")
        variable = getattr(self, "picture_strength_var", None)
        with contextlib.suppress(tk.TclError):
            if variable is not None and variable.get() != chosen:
                variable.set(chosen)
            number = getattr(self, "picture_strength_number", None)
            if number is not None:
                number.configure(text=str(chosen))
        self._picture_preview_changed()
        return chosen

    def set_upscaling_fit(self, fit: str) -> str:
        """Choose the Picture size (Off or Stretch to Screen), save it, and show it on the tab."""
        chosen = upscaling_fit_or_off(fit)
        if chosen != getattr(self, "upscaling_fit", None):
            self.upscaling_fit = chosen
            try:
                save_saved_upscaling_fit(chosen)
            except OSError as exc:
                self._append_log(f"Could not save the Upscaling tab's Picture size: {exc}\n")
        self._refresh_upscaling_fit()          # the buttons show Off while Stretch to Screen is grayed out
        return chosen

    # -- Content Filters' and Custom Events' Settings windows ----------------------

    def set_content_filter(self, fid: str, ticked: bool) -> set[str]:
        """Tick or untick one Content Filter and save the choice at once."""
        chosen = set(self.content_filters)
        (chosen.add if ticked else chosen.discard)(fid)
        if chosen != self.content_filters:
            self.content_filters = chosen
            try:
                save_saved_content_filters(chosen)
            except OSError as exc:
                self._append_log(f"Could not save the Content Filters: {exc}\n")
        return chosen

    def open_content_filter_settings(self) -> tk.Toplevel:
        """Content Filters' Settings window: the Virtual Villagers Fun Patcher's 28 filters, one tick box each (saved at
        once), with the game's own events each one keeps out."""
        existing = self.content_filter_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        name = setting_label(self.settings[CONTENT_FILTERS_SETTING_ID]) if CONTENT_FILTERS_SETTING_ID in self.settings \
            else T("gui.content_filters", "Content Filters")
        dialog, frame = self._scrolling_dialog(T(SETTINGS_WINDOW_TITLE, patch=name))
        self.content_filter_window = dialog
        ttk.Label(frame, text=name, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=T(CONTENT_FILTERS_INTRO), wraplength=520, justify="left").pack(anchor="w", pady=(4, 8))
        boxes = {}
        for fid, label in vf2_custom_events.FILTERS.items():
            stock = [vf2_custom_events.STOCK_EVENT_TITLES[i]
                     for i, tags in sorted(vf2_custom_events.STOCK_EVENT_FILTERS.items()) if fid in tags]
            var = tk.BooleanVar(master=dialog, value=fid in self.content_filters)
            boxes[fid] = var
            ttk.Checkbutton(frame, text=T("gui.content_filter_keeps_out", "{filter}  (keeps out: {events})",
                                          filter=f"{fid}  {label}", events=", ".join(stock)) if stock
                            else f"{fid}  {label}",
                            variable=var,
                            command=lambda f=fid, v=var: self.set_content_filter(f, v.get())).pack(anchor="w")

        def close() -> None:
            self.content_filter_window = None
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T(CLOSE), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog._vf2_boxes = boxes
        dialog._vf2_close = close
        self._center_dialog(dialog)
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()                   # held the Windows way while open
        return dialog

    def custom_events_report(self) -> list[str]:
        """What the patcher will do with each event of the Custom Events folder, with the rows ticked now."""
        ticked = {setting_id for setting_id, var in self.setting_vars.items() if var.get()}
        events = vf2_custom_events.load_folder(vf2_custom_events.default_folder())
        _data, report = vf2_custom_events.compile_events(
            events, self.content_filters if CONTENT_FILTERS_SETTING_ID in ticked else set(),
            "content_notes" in ticked)
        return report

    def _save_custom_natural(self) -> None:
        try:
            save_saved_custom_events_natural(bool(self.custom_natural_var.get()))
        except OSError as exc:
            self._append_log(f"Could not save Custom Events' choice: {exc}\n")

    def open_custom_events_window(self) -> tk.Toplevel:
        """Custom Events' Settings window: the folder, every event found there and what the patcher will do with it
        (ready, off, kept out by a filter, or not used and why), with Open the Folder and Check Again."""
        existing = self.custom_events_window
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        folder = vf2_custom_events.default_folder()
        name = setting_label(self.settings[CUSTOM_EVENTS_SETTING_ID]) if CUSTOM_EVENTS_SETTING_ID in self.settings \
            else T("gui.custom_events", "Custom Events")
        dialog, frame = self._scrolling_dialog(T(SETTINGS_WINDOW_TITLE, patch=name))
        self.custom_events_window = dialog
        ttk.Label(frame, text=name, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, text=T(CUSTOM_EVENTS_INTRO, folder=folder), wraplength=520, justify="left").pack(
            anchor="w", pady=(4, 8))
        holder, box = scroll_both.scrolled(frame, tk.Text, width=80, height=14, wrap="word")
        holder.pack(fill="both", expand=True)

        def check() -> None:
            report = self.custom_events_report()
            box.configure(state="normal")
            box.delete("1.0", "end")
            box.insert("end", "\n".join(report) if report else
                       T("gui.no_custom_events", "No events yet: the folder has no .txt file with an Event: line."))
            box.configure(state="disabled")

        def open_folder() -> None:
            with contextlib.suppress(OSError):
                folder.mkdir(parents=True, exist_ok=True)
                os.startfile(str(folder))  # type: ignore[attr-defined]

        def close() -> None:
            self.custom_events_window = None
            dialog.destroy()

        check()
        more_on = MORE_EVENTS_SETTING_ID in self.setting_vars and bool(self.setting_vars[MORE_EVENTS_SETTING_ID].get())
        natural = ttk.Checkbutton(frame, text=T(CUSTOM_EVENTS_NATURAL), variable=self.custom_natural_var,
                                  state="normal" if more_on else "disabled")
        natural.pack(anchor="w", pady=(10, 0))
        ttk.Label(frame, text=T(CUSTOM_EVENTS_NATURAL_NOTE if more_on else NEEDS_MORE_EVENTS), wraplength=520,
                  justify="left", foreground="#555555").pack(anchor="w", padx=(20, 0))
        dialog._vf2_natural = natural
        # The Virtual Villagers patcher's Custom Island Event Library button, with its "?", in the patch's Settings
        # window; the list above is checked again when the library closes.
        library = ttk.Frame(frame)
        library.pack(fill="x", pady=(10, 0))
        ttk.Button(library, text=T(CUSTOM_EVENT_LIBRARY_BUTTON),
                   command=lambda: self.custom_event_library(dialog, check)).pack(side="left")
        self._help_button(library, "custom_event_library").pack(side="left", padx=(3, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text=T("gui.open_custom_events_folder", "Open the Custom Events Folder"),
                   command=open_folder).pack(side="left")
        ttk.Button(buttons, text=T("gui.check_again", "Check Again"), command=check).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text=T(CLOSE), command=close).pack(side="right")
        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Escape>", lambda _event: close())
        dialog._vf2_report = box
        dialog._vf2_close = close
        dialog._vf2_check = check
        self._center_dialog(dialog)
        with contextlib.suppress(tk.TclError):
            dialog.grab_set()
        return dialog

    def custom_event_library(self, parent: tk.Misc | None = None, on_close=None) -> tk.Toplevel:
        """The Custom Event Library window (vf2_custom_event_library): the Virtual Villagers patcher's Custom Island
        Event Library, for the events of the Custom Events folder. One window at a time."""
        import vf2_custom_event_library as library
        existing = getattr(self, "_custom_event_library", None)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_set()
            return existing
        window = library.open_library(parent or self.root, vf2_custom_events.default_folder(), on_close)
        self._custom_event_library = window
        return window

    def select_category_settings(self, category: str) -> None:
        ticked = {setting_id for setting_id, var in self.setting_vars.items() if var.get()}
        left_off: list[tuple[str, list[str]]] = []
        with self._bulk_setting_change():
            for setting_id in setting_ids_for_category(self.settings, category):
                if setting_id in CATEGORY_SELECT_OFF_SETTING_IDS:
                    continue        # the Difficulty Sliders: Owner's Defaults or the player's own tick
                var = self.setting_vars.get(setting_id)
                if var is not None and not self.settings[setting_id].blocked:
                    outside = self._other_section_needs(setting_id, category, ticked)
                    if outside:
                        left_off.append((setting_id, outside))
                        continue    # Enable All Main Patches never ticks a row of another section
                    var.set(True)
                    self._tick_prerequisites(setting_id)
        section = {key: label for key, label, _color in SETTING_CATEGORIES}
        for setting_id, outside in left_off:
            needs = [self.settings[other] for other in outside]
            self._append_log(CATEGORY_SELECT_LEFT_OFF_LOG.format(
                label=self.settings[setting_id].label, needs=" and ".join(other.label for other in needs),
                section=" and ".join(dict.fromkeys(section.get((other.category or "main").lower(), OTHER_CATEGORY)
                                                   for other in needs))) + "\n")

    def _other_section_needs(self, setting_id: str, category: str, ticked: set[str]) -> list[str]:
        """For Enable All Main Patches: the unticked rows outside the Main Patches that `setting_id` needs (none for
        the other sections' buttons, which tick what their rows need, as they always have)."""
        if category.lower() != "main":
            return []
        prerequisites = getattr(self, "setting_prerequisites", {}).get(setting_id, frozenset())
        return sorted(other for other in prerequisites
                      if other in self.settings and other not in ticked
                      and (self.settings[other].category or "main").lower() != "main")

    @contextlib.contextmanager
    def _bulk_setting_change(self):
        """Set many checkboxes, then make the result consistent once.

        Cascading per checkbox would make the outcome depend on the order the
        settings happen to be listed in.
        """
        previous = getattr(self, "_syncing_settings", False)
        self._syncing_settings = True
        if not previous:
            # A preset says what it wants outright; what it leaves off is not "waiting".
            self._auto_unticked = set()
        try:
            yield
        finally:
            self._syncing_settings = previous
        if not previous:
            self._normalize_setting_selection()

    def _on_setting_toggled(self, setting_id: str) -> None:
        """Dependencies close in both directions.

        Ticking a setting ticks what it needs; unticking a prerequisite
        unticks everything that needs it (No AI Icons when Cheat Upgrades
        goes), which _normalize_setting_selection does for every change. The
        graph comes from the manifest's records, never from a hardcoded list.
        """
        if getattr(self, "_syncing_settings", False):
            return
        var = self.setting_vars.get(setting_id)
        if var is None:
            return
        auto_unticked = getattr(self, "_auto_unticked", set())
        auto_unticked.discard(setting_id)
        if var.get():
            self._syncing_settings = True
            try:
                self._tick_prerequisites(setting_id)
                # ticking one of two settings that cannot be on together unticks the other
                setting = self.settings.get(setting_id)
                for other in getattr(setting, "excludes", ()):
                    other_var = self.setting_vars.get(other)
                    if other_var is not None and other_var.get():
                        other_var.set(False)
                # A setting only its missing prerequisite switched off comes back with it:
                # Default Patches leaves No AI Icons waiting for Cheat Upgrades, and ticking
                # Cheat Upgrades ticks it again.
                prerequisite_map = getattr(self, "setting_prerequisites", {})
                restored = True
                while restored:          # one that comes back may be what another waits for
                    restored = False
                    for other in sorted(auto_unticked):
                        needs = prerequisite_map.get(other, frozenset())
                        if other in self.setting_vars and all(
                            self.setting_vars[need].get() for need in needs if need in self.setting_vars
                        ):
                            self.setting_vars[other].set(True)
                            auto_unticked.discard(other)
                            restored = True
            finally:
                self._syncing_settings = False
        self._normalize_setting_selection()

    def _tick_prerequisites(self, setting_id: str) -> None:
        prerequisites = getattr(self, "setting_prerequisites", {}).get(setting_id, frozenset())
        var = self.setting_vars[setting_id]
        if any(self.settings[other].blocked for other in prerequisites if other in self.settings):
            # A prerequisite that cannot be selected makes this one unusable too.
            var.set(False)
            return
        for other in sorted(prerequisites):
            other_var = self.setting_vars.get(other)
            if other_var is not None:
                other_var.set(True)

    def _normalize_setting_selection(self) -> None:
        """Untick any setting whose prerequisite is unticked; informational rows follow theirs."""
        prerequisite_map = getattr(self, "setting_prerequisites", {})
        informational = getattr(self, "informational_settings", {})
        previous = getattr(self, "_syncing_settings", False)
        self._syncing_settings = True
        try:
            # settings that cannot be on together (a bulk tick such as Enable All): the default one stays
            settings = getattr(self, "settings", {}) or {}
            if any(getattr(s, "excludes", ()) for s in settings.values()):
                ticked = {setting_id for setting_id, var in self.setting_vars.items() if var.get()}
                keep = patcher.resolve_exclusions(
                    {k: v for k, v in settings.items() if k in self.setting_vars}, ticked)
                for setting_id in ticked - keep:
                    self.setting_vars[setting_id].set(False)
            changed = True
            while changed:
                changed = False
                for setting_id, var in self.setting_vars.items():
                    prerequisites = prerequisite_map.get(setting_id, frozenset())
                    satisfied = all(
                        self.setting_vars[other].get() for other in prerequisites if other in self.setting_vars
                    )
                    if setting_id in informational:
                        if var.get() != satisfied:
                            var.set(satisfied)
                            changed = True
                    elif not satisfied and var.get():
                        var.set(False)
                        changed = True
                        if not hasattr(self, "_auto_unticked"):
                            self._auto_unticked = set()
                        self._auto_unticked.add(setting_id)
        finally:
            self._syncing_settings = previous

    def start_apply(self, *, dry_run: bool) -> None:
        if not self._ensure_manifest_settings_loaded():
            return
        self._auto_populate_output_dir()
        self._save_current_paths()
        selected = {setting_id for setting_id, var in self.setting_vars.items() if var.get()}
        try:
            # the Upscaling tab: Stretch to Screen without the filter ships the companion in plain Pixel-Sharp
            selected, picture_style, picture_fit = self.upscaling_build(selected)
            args = build_apply_namespace(
                game_dir=self.game_dir_var.get(),
                manifest=self.manifest_var.get(),
                output_dir=self.output_dir_var.get(),
                output_parent_dir=self.output_parent_dir_var.get(),
                backup_dir=self.backup_dir_var.get(),
                log=self.log_path_var.get(),
                dry_run=dry_run,
                settings=self.settings,
                selected_settings=selected,
                slider_values=self.slider_values,
                skin_tone_preference=self.skin_tone_preference,
                skin_tone_random_inheritance=self.skin_tone_random_percent if self.skin_tone_random_on else 0,
                skin_tone_twins=self.skin_tone_twins,
                content_filters=self.content_filters,
                sharp_picture_fit=picture_fit,
                sharp_picture_style=picture_style,
                sharp_picture_strength=self.sharp_picture_strength,
                sharp_picture_hd=self.picture_hd(),
                check_logs_automatically=self.check_logs_var.get(),
                more_events_replace_percent=self.more_events_replace_percent,
                custom_events_natural=bool(self.custom_natural_var.get()),
            )
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return
        inbox = self._worker_inbox()                    # the run's lines, shown by the main thread as they come
        args.progress_callback = lambda message: inbox.put(("log", message + "\n"))

        if not dry_run and not messagebox.askyesno(
            T("gui.apply_confirm_title", "Enable/Disable {app}", app=T(APP_DISPLAY_NAME)),
            T("gui.apply_confirm", "This will validate the selected folder, then enable checked patches and disable "
              "unchecked patches. With a vanilla folder it refreshes the separate modded output folder first; with "
              "only a modded output folder it reconfigures that existing modded folder. Continue?")
            + "\n\n" + memory_text(self.picture_hd(), pc_memory_gb()),
        ):
            return

        label = RUN_DRY if dry_run else RUN_APPLY
        fallback = self.upscaling_fallback_message()
        self._run_worker(label, lambda: patcher.apply_manifest(args), args=args, dry_run=dry_run)
        if fallback:
            self._append_log(fallback + "\n")

    def start_restore(self) -> None:
        try:
            # No destination: a backup is restored into the folder it was
            # taken from, which the backup records. The vanilla game folder
            # field must never be passed here -- backups are taken of the
            # modded output folder, and restoring one into the vanilla install
            # overwrites it with modded files and deletes vanilla files.
            args = build_restore_namespace(
                backup_dir=self.restore_backup_var.get(),
                game_dir=None,
                log=self.restore_log_var.get(),
            )
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return
        if not messagebox.askyesno(
            T(APP_DISPLAY_NAME),
            T("gui.restore_confirm", "Restore the selected backup into the folder it was taken from{where}?",
              where=restore_destination_text(args.backup_dir)),
        ):
            return
        self._run_worker(RUN_RESTORE, lambda: patcher.restore_backup(args))

    def _ensure_manifest_settings_loaded(self) -> bool:
        try:
            current = str(Path(required_path(self.manifest_var.get(), "Patch manifest")).resolve())
        except patcher.PatchError as exc:
            self._set_error(str(exc))
            return False
        if current != self.loaded_manifest_path:
            return self.load_manifest_settings()
        return True

    def _auto_populate_output_dir(self) -> None:
        game_dir_text = clean_path_text(self.game_dir_var.get())
        if not game_dir_text:
            return
        manifest = self.loaded_manifest_data
        folder_name = None
        if isinstance(manifest, dict):
            output = manifest.get("output")
            if isinstance(output, dict):
                raw_folder = output.get("default_folder_name")
                if isinstance(raw_folder, str) and raw_folder.strip():
                    folder_name = raw_folder.strip()
        game_dir = Path(game_dir_text)
        parent_text = clean_path_text(self.output_parent_dir_var.get())
        parent_dir = Path(parent_text).resolve() if parent_text else game_dir.parent.resolve()
        default_output = str((parent_dir / folder_name).resolve()) if folder_name else str(game_dir.resolve())
        current = clean_path_text(self.output_dir_var.get())
        if not current or current == self.last_auto_output_dir:
            self.output_dir_var.set(default_output)
            self.last_auto_output_dir = default_output

    def _save_current_paths(self) -> None:
        try:
            save_saved_paths(
                vanilla_game_dir=self.game_dir_var.get(),
                modded_output_parent_dir=self.output_parent_dir_var.get(),
                modded_output_dir=self.output_dir_var.get(),
            )
        except OSError as exc:
            self._append_log(f"Could not save local patcher paths: {exc}\n")

    def _run_worker(self, label: str, func: object, *, args: object | None = None, dry_run: bool = False) -> None:
        self._set_busy(True)
        self.status_var.set(T("gui.run_running", "{label} running - please wait...", label=T(label)))
        # The owner asked for the wait popup "while it's patching", not
        # only while the manifest loads. _run_with_wait cannot be reused here:
        # it pumps the event loop until the work returns, whereas this path
        # hands control back to Tk and finishes later in _finish_worker. So
        # the window is opened here and closed there -- including on the
        # failure path, or a crash would leave a modal popup over a dead UI
        # with no way to dismiss it.
        self._open_work_wait(label)
        self._append_log(f"\n== {label} ==\n")
        # Everything the patcher print()s is captured and only shown when
        # the run finishes, so the log stays empty right through the
        # verification pass. On a full release that is a long silent wait
        # with nothing on screen to say the patcher is still working.
        self._append_log(
            "Please wait…\n\n"
            "Checking your game files and preparing the patches.\n"
            "This can take a minute on a full release.\n"
        )
        inbox = self._worker_inbox()

        def worker() -> None:              # never touches Tk, and holds nothing of the window (see _worker_inbox)
            stdout = io.StringIO()
            stderr = io.StringIO()
            success = True
            message = ""
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    func()
                except patcher.PatchError as exc:
                    success = False
                    message = f"ERROR: {exc}"
                except Exception:
                    success = False
                    message = traceback.format_exc()
            output = stdout.getvalue()
            err_output = stderr.getvalue()
            summary = getattr(args, "last_apply_summary", None) if args is not None else None
            inbox.put(("done", (label, success, message, output, err_output, summary, dry_run)))

        # If the thread cannot start -- the OS refusing another thread is the
        # real case -- nothing will ever call _finish_worker, and the popup
        # has already taken a modal grab with BOTH its own X and the root's
        # close handler disabled. Tk would report the exception and keep
        # looping, leaving the app locked behind a window nobody can dismiss.
        # Undo the busy state here rather than leaving it to a callback that
        # is never scheduled.
        try:
            threading.Thread(target=worker, daemon=True).start()
            self.root.after(WORKER_POLL_MS, self._drain_worker_inbox)
        except RuntimeError as exc:
            self._close_work_wait()
            self._set_busy(False)
            self.status_var.set(T("gui.run_not_started", "{label} could not start", label=T(label)))
            self._append_log(
                f"ERROR: could not start the {label} thread: {exc}\n"
            )
            messagebox.showerror(
                T("gui.could_not_start", "Could not start"),
                T("gui.thread_not_created", "{label} could not be started because a worker thread could not be "
                  "created:\n\n{error}", label=T(label), error=exc),
            )

    def _worker_inbox(self) -> queue.SimpleQueue:
        """What a patching run's worker thread hands the main thread: ("log", text) for each line of the run and
        ("done", the _finish_worker arguments) at its end. A worker thread never calls Tk itself: with no main loop
        to take the call it waits for one (a run that never finishes), and a window it held the last reference to
        would be freed on that thread, which makes Tcl abort the patcher. It only puts in this queue, which the main
        thread empties (_drain_worker_inbox)."""
        inbox = self.__dict__.get("_inbox")
        if inbox is None:
            inbox = self._inbox = queue.SimpleQueue()
        return inbox

    def _drain_worker_inbox(self) -> None:
        """On the main thread, every WORKER_POLL_MS while a run goes on: its lines shown, and its end handled."""
        inbox, finished = self._worker_inbox(), None
        while finished is None:
            try:
                kind, value = inbox.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._append_log(value)
            else:
                finished = value
        if finished is not None:
            self._finish_worker(*finished)
            return
        with contextlib.suppress(tk.TclError):              # the window was closed meanwhile
            self.root.after(WORKER_POLL_MS, self._drain_worker_inbox)

    def _finish_worker(
        self,
        label: str,
        success: bool,
        message: str,
        stdout: str,
        stderr: str,
        summary: dict[str, object] | None = None,
        dry_run: bool = False,
    ) -> None:
        if stdout:
            self._append_log(stdout)
        if stderr:
            self._append_log(stderr)
        if message:
            self._append_log(message + "\n")
        # Closed BEFORE anything that can raise or show a dialog. A
        # messagebox raised while the modal wait popup still holds the grab
        # would sit behind it, unreachable, and the app would look hung --
        # which is the exact impression the popup exists to prevent.
        self._close_work_wait()
        self._set_busy(False)
        if success:
            self.status_var.set(T("gui.run_complete", "{label} complete.", label=T(label)))
            self._save_current_paths()
            if not dry_run and hasattr(self, "_apply_translation_choice"):
                self._apply_translation_choice()
            if summary and not dry_run:
                self._move_files_after_patch(summary)
                self._show_apply_success(summary)
        else:
            self.status_var.set(T("gui.run_failed", "{label} failed.", label=T(label)))
            if message:
                display = message.removeprefix("ERROR: ").strip()
                messagebox.showerror(T(APP_DISPLAY_NAME), display)

    # What the popup says the run is DOING. _run_worker handles three
    # operations and only one of them writes a patched game: telling a dry
    # run that files are being written contradicts the guarantee the rest of
    # the UI makes about it, and calling a restore "patching" simply
    # misdescribes it. Keyed on the label _run_worker was given, which is the
    # same string the status line and the log already use.
    _WORK_WAIT_DETAIL = {
        RUN_DRY: W("gui.wait_detail.dry_run", "Checking your game files. Nothing is written in a dry run."),
        RUN_RESTORE: W("gui.wait_detail.restore", "Restoring the selected backup into the folder it was taken from."),
    }

    def _work_wait_detail(self, label: str) -> str:
        """The operation-specific line, falling back to the patching text."""
        return T(self._WORK_WAIT_DETAIL.get(
            label, W("gui.wait_detail.apply", "Checking your game files and writing the patched game.")))

    def _open_work_wait(self, label: str) -> None:
        """Show the wait popup for a long background run.

        Reuses WaitWindow rather than adding a second mechanism, so the
        popup shown while patching is the same one already shown while the
        manifest loads.

        Never raises. A failure to build the popup must not stop the patch
        the user actually asked for -- the run proceeds with the status
        line, exactly as it did before this existed.
        """
        self._work_wait = None
        self._work_wait_previous_close = None
        try:
            wait = WaitWindow(
                self.root,
                T(PLEASE_WAIT),
                T("gui.run_in_progress", "{label} in progress.\n\n{detail}\nThis can take a minute on a full "
                  "release.", label=T(label), detail=self._work_wait_detail(label)),
            )
        except tk.TclError:
            # WaitWindow can raise AFTER Toplevel.__init__ has already put
            # a window on screen -- _take_grab() giving up on its deadline
            # is the case that actually happens. The assignment below never
            # completes, so _work_wait stays None and _finish_worker has
            # nothing to close: the popup would sit there for the rest of
            # the session with its own X disabled. Destroy whatever was
            # built before giving up.
            # DESTROY, do not close(). WaitWindow.close() begins by
            # touching self._bar, which does not exist yet if the failure
            # happened during title, protocol or widget setup -- so
            # calling it would raise AttributeError out of this handler
            # and abandon the run with the controls still disabled. The
            # tested _take_grab() failure is a LATE one and would have
            # survived close(); an early one would not.
            for child in self.root.winfo_children():
                if isinstance(child, WaitWindow):
                    with contextlib.suppress(tk.TclError, AttributeError):
                        child.destroy()
            return
        self._work_wait = wait
        # The popup disables its own X, but that does nothing for the ROOT
        # window: closing the app from the title bar or taskbar would destroy
        # every widget while the worker thread is still writing game files.
        # _run_with_wait guards the same way for the same reason.
        with contextlib.suppress(tk.TclError):
            self._work_wait_previous_close = self.root.protocol("WM_DELETE_WINDOW")
            self.root.protocol("WM_DELETE_WINDOW", lambda: None)

    def _close_work_wait(self) -> None:
        """Close the wait popup and restore the root close handler.

        Safe to call when no popup is open, so _finish_worker does not have
        to know whether _open_work_wait succeeded.
        """
        wait = getattr(self, "_work_wait", None)
        if wait is not None:
            wait.close()
        self._work_wait = None
        previous = getattr(self, "_work_wait_previous_close", None)
        if previous is not None:
            with contextlib.suppress(tk.TclError):
                self.root.protocol("WM_DELETE_WINDOW", previous)
        self._work_wait_previous_close = None

    def _set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        for control in self.busy_controls:
            control.configure(state=state)

    def _set_error(self, message: str) -> None:
        self.status_var.set(message)
        self._append_log(f"ERROR: {message}\n")

    def _append_log(self, text: str) -> None:
        text = ROUTER_LINES.take() + text           # the router's lines logged meanwhile come first (RouterLines)
        if not text:
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _show_apply_success(self, summary: dict[str, object]) -> None:
        settings = summary.get("settings", {})
        # "enabled" in the engine's report means the setting took effect; a
        # ticked setting whose prerequisite was off is listed with the reason
        # instead of being reported as enabled.
        enabled_labels = []
        if isinstance(settings, dict):
            for row in settings.get("available", []):
                if isinstance(row, dict) and row.get("enabled"):
                    label = self._summary_label(row)
                    if row.get("informational"):
                        label = T("gui.built_in", "{patch} (built in)", patch=label)
                    enabled_labels.append(label)
        disabled_labels = []
        if isinstance(settings, dict):
            for row in settings.get("available", []):
                if isinstance(row, dict) and not row.get("enabled"):
                    label = self._summary_label(row)
                    if row.get("inactive_reason"):
                        label = T("gui.patch_with_reason", "{patch} ({reason})", patch=label,
                                  reason=row["inactive_reason"])
                    disabled_labels.append(label)
        altered_files = []
        for key in ("patched_files", "asset_files"):
            rows = summary.get(key, [])
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict):
                        altered_files.append(str(row.get("output_file_path") or row.get("file_path")))

        def compact(values: list[str], limit: int = 18) -> str:
            if not values:
                return T(NONE)
            shown = values[:limit]
            suffix = "" if len(values) <= limit else "\n" + T("gui.and_more", "...and {count} more.",
                                                              count=len(values) - limit)
            return "\n".join(T(LIST_ITEM, item=value) for value in shown) + suffix

        vanilla_dir = str(summary.get("game_dir", ""))
        output_dir = str(summary.get("output_dir", ""))
        save_dir = str(summary.get("modded_save_dir", ""))
        log_path = str(summary.get("log_path", ""))
        win = tk.Toplevel(self.root)
        win.title(T("gui.apply_complete_title", "{app} complete", app=T(APP_DISPLAY_NAME)))
        win.geometry("780x620")
        win.minsize(620, 430)
        win.transient(self.root)

        # A page that scrolls up and down while the window is too short for it: with ten patches in each list the
        # Modified file log was squeezed out and Close cut off the bottom at 780x620.
        body, page_canvas, set_least = scrolling_page(win, padding=14)
        win.bind("<MouseWheel>", lambda event: scroll_page_wheel(page_canvas, event), add="+")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(7, weight=1)

        ttk.Label(body, text=T("gui.apply_complete", "Enable/Disable complete!"), style="Title.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(body, text=T("gui.patches_enabled", "Patches enabled successfully:"),
                  style="Section.TLabelframe.Label").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Label(body, text=compact(enabled_labels, limit=10), wraplength=720, justify="left").grid(row=2, column=0, sticky="ew")
        ttk.Label(body, text=T("gui.patches_disabled", "Patches disabled/restored to vanilla:"),
                  style="Section.TLabelframe.Label").grid(row=3, column=0, sticky="w", pady=(10, 0))
        ttk.Label(body, text=compact(disabled_labels, limit=10), wraplength=720, justify="left").grid(row=4, column=0, sticky="ew")

        paths = ttk.Frame(body)
        paths.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        paths.columnconfigure(1, weight=1)
        self._path_link_row(paths, 0, T("gui.vanilla_folder_path", "Vanilla Game Folder Path"), vanilla_dir)
        self._path_link_row(paths, 1, T("gui.modded_folder_path", "Modified Game Folder Path"), output_dir)
        self._path_link_row(paths, 2, T("gui.modded_saves_path", "Modified Game Saves Folder Path"), save_dir)
        if summary.get("save_files_note"):
            ttk.Label(paths, text=T("gui.save_files_there", "The patcher's files there: {note}", note=summary["save_files_note"]), wraplength=720,
                      justify="left").grid(row=3, column=0, columnspan=2, sticky="w")

        ttk.Label(body, text=T("gui.modified_file_log", "Modified file log:"), style="Section.TLabelframe.Label").grid(
            row=6, column=0, sticky="w", pady=(12, 0))
        log_frame = ttk.Frame(body)
        log_frame.grid(row=7, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        file_text = tk.Text(log_frame, height=14, wrap="none")
        scroll_both.bars(file_text, log_frame)          # both bars, always shown
        file_lines = [T(LIST_ITEM, item=value) for value in sorted(set(altered_files))] or [T(NONE)]
        if log_path:
            file_lines.insert(0, T("gui.patch_log_line", "Patch log: {path}", path=log_path))
            file_lines.insert(1, "")
        file_text.insert("end", "\n".join(file_lines))
        file_text.configure(state="disabled")

        footer_text = T(
            "gui.apply_complete_footer",
            "To play existing Virtual Families 2 saves, copy the contents of your original "
            "Documents/LDW/Virtual Families 2 save folder into the modded save folder above. "
            "Existing game saves are unaltered in the original game folder.\n\n"
            "Have fun! -Lorsieab2 :)"
        )
        ttk.Label(body, text=footer_text, wraplength=720, justify="left").grid(row=8, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(body, text=T(CLOSE), command=win.destroy).grid(row=9, column=0, sticky="e", pady=(12, 0))
        # The file log keeps a few lines; the window opens big enough for everything, never past the screen.
        win.update_idletasks()
        line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        log_least = log_frame.winfo_reqheight() - file_text.winfo_reqheight() + 4 * line
        body.rowconfigure(7, weight=1, minsize=log_least)
        win.update_idletasks()
        set_least(lambda: body.winfo_reqheight() - log_frame.winfo_reqheight() + log_least)    # paths may wrap
        page_canvas.configure(width=body.winfo_reqwidth(), height=body.winfo_reqheight())
        fit_window(win, 780, 620)

    def _summary_label(self, row: dict) -> str:
        """A patch's name in the Enable/Disable complete window: the loaded manifest's row, in the chosen translation,
        when the run's name for it is that row's; else the run's own name."""
        setting = getattr(self, "settings", {}).get(row.get("id"))
        label = str(row.get("label") or row.get("id"))
        return setting_label(setting) if setting is not None and label == setting.label else label

    def _path_link_row(self, parent: tk.Widget, row: int, label: str, path: str) -> None:
        ttk.Label(parent, text=T(LABEL_COLON, label=label)).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        link = tk.Label(
            parent,
            text=path or T("gui.not_available", "(not available)"),
            fg="#0057c2",
            font=("", 9, "bold"),
            cursor="hand2" if path else "arrow",
            anchor="w",
        )
        link.grid(row=row, column=1, sticky="ew", pady=2)
        # A path longer than the window wraps onto more lines instead of being cut off at the right edge.
        link.bind("<Configure>", lambda event: link.configure(wraplength=max(120, event.width - 8)), add="+")
        if path:
            link.bind("<Button-1>", lambda _event, value=path: self._open_path(value))

    def _open_path(self, path: str) -> None:
        try:
            subprocess.Popen(["explorer", path])
        except Exception as exc:
            messagebox.showerror(T(APP_DISPLAY_NAME), T("gui.open_path_failed",
                                                        "Could not open path:\n{path}\n\n{error}", path=path,
                                                        error=exc))

    def _on_close(self) -> None:
        self._save_current_paths()
        self.log_slider_changes()           # a Difficulty Slider line still waiting
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    root = tk.Tk()
    vf2_window_text.load_chosen()       # the chosen translation of the windows' words, before any window is built
    app = VF2PatcherGUI(root)
    if argv:
        app.manifest_var.set(argv[0])
        root.after(100, app.load_manifest_settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
