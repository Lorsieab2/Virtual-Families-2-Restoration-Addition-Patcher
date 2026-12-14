#!/usr/bin/env python3
"""Writes src/vf2_window_strings.json (and work/'s twin): every line of the patcher's own windows (vf2_window_text).

Read from the source, never run: each W("name", "English"), T("name", "English") and E("name", "English") call in the
patcher's modules (and wt.T(...) where the module calls vf2_window_text "wt"), and, once a window shows them through
vf2_window_text.setting_label / setting_description, each patch's name and description in
work/export_offline_patch_bundle.SETTINGS (the Difficulty Sliders' rows too). A line's English must be written out there
(a string, or strings joined with +); an f-string cannot be translated: write {name} and give T the value. Ported from
the Virtual Families 1 Fun Patcher (tools/vf1_window_strings.py).

    python runtime/tools/vf2_window_strings.py            # write the file
    python runtime/tools/vf2_window_strings.py --check    # exit 1 if the file is not what the source gives
    python runtime/tools/vf2_window_strings.py --bypass   # list the words handed to a window without T (and LATER's)
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
import vf2_window_text as wt  # noqa: E402

OUT = SRC / "vf2_window_strings.json"
TWIN = ROOT / "work" / "vf2_window_strings.json"          # src/ and work/ hold the same file
BUNDLE = "work/export_offline_patch_bundle.py"
CALLS = {"W", "T", "E", "tr"}     # tr(...): a function's `tr=T` parameter, given E for a log (vf2_window_text.E)
MODULE_NAMES = ("wt", "vf2_window_text", "window_text")    # wt.T(...): the module imported under one of these names
SETTING_CALLS = {"setting_label", "setting_description"}
# A module none of whose words is one of these has no window line and no W, T or E (read without parsing it).
NAMED = re.compile(r"\b(W|T|E|tr|setting_label|setting_description|wt|vf2_window_text|window_text)\b")
COMMENT = ("Written by runtime/tools/vf2_window_strings.py from the patcher's window modules and patch list; do not "
           "edit.")


class WindowTextError(ValueError):
    pass


def _english(node: ast.AST, where: str) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _english(node.left, where) + _english(node.right, where)
    if isinstance(node, ast.JoinedStr):
        raise WindowTextError(f"{where}: an f-string cannot be translated: write {{name}} in the English and give "
                              "T the value (T(..., name=value))")
    raise WindowTextError(f"{where}: the English must be written out (a string, or strings joined with +)")


def _call_name(node: ast.Call) -> str:
    f = node.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


# --------------------------------------------------------------------------- what W, T, E and tr are in a module
def stand_ins(tree: ast.AST, file_name: str, nodes: list | None = None) -> set[str]:
    """The names of CALLS that are NOT vf2_window_text's in this module: a stand-in (vf2_reconcile's English
    `T = E = en`, and every module importing it), whose calls are no window lines yet; `tr` with them, as it is given
    T or E. Refuses a module where a name is both vf2_window_text's and another thing, or a module (Game Font Text's
    `import vf2_game_text as T`) called as if it were T: that module calls the lookup wt.T."""
    nodes = list(ast.walk(tree)) if nodes is None else nodes
    window: dict[str, int] = {}
    other: dict[str, tuple[str, int]] = {}
    modules: dict[str, tuple[str, int]] = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound in CALLS:
                    modules[bound] = (alias.name, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                bound = alias.asname or alias.name
                if bound not in CALLS:
                    continue
                if node.module == "vf2_window_text" and alias.name == bound:
                    window[bound] = node.lineno
                else:
                    other[bound] = (f"{node.module}.{alias.name}", node.lineno)
    for node in getattr(tree, "body", ()):
        targets: list[ast.AST] = []
        if isinstance(node, ast.Assign):
            targets = [t for target in node.targets for t in ast.walk(target)]
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in CALLS:
            other[node.name] = (f"its own {node.name}", node.lineno)
        for target in targets:
            if isinstance(target, ast.Name) and target.id in CALLS:
                other[target.id] = (f"its own {target.id}", node.lineno)
    for name, line in window.items():
        clash = other.get(name) or modules.get(name)
        if clash:
            raise WindowTextError(f"src/{file_name}:{line}: {name} is both vf2_window_text.{name} and {clash[0]} "
                                  f"(line {clash[1]}): call the lookup wt.{name} (import vf2_window_text as wt)")
    for node in nodes if modules else ():
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in modules:
            what = modules[node.func.id][0]
            raise WindowTextError(f"src/{file_name}:{node.lineno}: {node.func.id} is the module {what} here: call "
                                  f"the window lookup wt.{node.func.id} (import vf2_window_text as wt)")
    out = set(other)
    if out & {"T", "E"}:
        out.add("tr")
    return out


def _is_text_call(node: ast.Call, foreign: set[str] = frozenset()) -> bool:
    """W(...), T(...), E(...), tr(...), or wt.T(...) / vf2_window_text.T(...); not a stand-in's (stand_ins)."""
    f = node.func
    if isinstance(f, ast.Name):
        return f.id in CALLS and f.id not in foreign
    return (isinstance(f, ast.Attribute) and f.attr in CALLS and isinstance(f.value, ast.Name)
            and f.value.id in MODULE_NAMES)


def calls_in(source: str, file_name: str) -> list[tuple[str, str, str]]:
    """[(name, English, where)] of each W/T/E call with a name and an English (T(a_W_constant) is the W's line)."""
    return _scan(source, file_name)[0]


def shows_settings(source: str) -> bool:
    """Whether the module shows the patches' names and descriptions through the lookup (setting_label /
    setting_description): then they are lines of the template."""
    return _scan(source, "")[1]


def _scan(source: str, file_name: str) -> tuple[list[tuple[str, str, str]], bool]:
    """(calls_in, shows_settings), from one reading of the module."""
    if not NAMED.search(source):
        return [], False
    tree = ast.parse(source)
    nodes = list(ast.walk(tree))
    foreign = stand_ins(tree, file_name, nodes)
    out = []
    settings = False
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        settings = settings or _call_name(node) in SETTING_CALLS
        if not _is_text_call(node, foreign):
            continue
        where = f"src/{file_name}:{node.lineno}"
        if _call_name(node) == "W" and len(node.args) != 2:
            raise WindowTextError(f"{where}: W takes a name and its English")
        if len(node.args) < 2:
            continue
        name = node.args[0]
        if not (isinstance(name, ast.Constant) and isinstance(name.value, str)):
            raise WindowTextError(f"{where}: a line's name must be written out")
        out.append((name.value, _english(node.args[1], where), where))
    return out, settings


def bundle_settings(root: Path = ROOT) -> list[dict]:
    """work/export_offline_patch_bundle.SETTINGS, the Difficulty Sliders' rows included (difficulty_slider_settings):
    the patch list the manifest is written from, read as tests/test_gui_window_layout._manifest reads it."""
    import vf2_difficulty_sliders  # noqa: F401  (src's, before the bundle can import work's copy)
    kept = list(sys.path)
    sys.path.insert(1, str(root / "work"))
    try:
        import export_offline_patch_bundle as bundle
    finally:
        sys.path[:] = kept          # it puts work/ first: every window module must still come from src/
    return list(bundle.SETTINGS)


def manifest_lines(settings: list[dict]) -> list[tuple[str, str, str]]:
    out = []
    for setting in settings:
        sid = setting["id"]
        out.append((f"setting.{sid}.label", setting["label"], BUNDLE))
        if setting.get("description"):
            out.append((f"setting.{sid}.description", setting["description"], BUNDLE))
    return out


def collect(root: Path = ROOT) -> list[dict]:
    lines: list[tuple[str, str, str]] = []
    settings = False
    for path in sorted((root / "src").glob("*.py")):     # the window modules and the words they show from others
        if path.name != "vf2_window_text.py":
            found, shows = _scan(path.read_text(encoding="utf-8-sig"), path.name)
            lines += found
            settings = settings or shows
    if settings:
        lines += manifest_lines(bundle_settings(root))
    return rows_of(lines)


def rows_of(lines: list[tuple[str, str, str]]) -> list[dict]:
    """The file's rows of [(name, English, where)], a long line a row per part (vf2_window_text.part_names), in name
    order; refuses a name no key can have, a sentence longer than vf2_window_text.MAX_ENGLISH and one name with two
    Englishes."""
    rows: dict[str, dict] = {}
    for name, english, where in lines:
        for part, part_english, _space in wt.part_names(name, english):
            try:
                wt.key_of(part, part_english)
            except ValueError as exc:
                raise WindowTextError(f"{where}: {part!r} cannot be a line's name") from exc
            if len(part_english.encode("utf-8")) > wt.MAX_ENGLISH:
                raise WindowTextError(f"{where}: a sentence of {name!r} is longer than {wt.MAX_ENGLISH} bytes")
            file_name = where.split(":", 1)[0]
            row = rows.get(part)
            if row is None:
                rows[part] = {"name": part, "english": part_english, "room": wt.room_of(part_english),
                              "where": [file_name]}
            elif row["english"] != part_english:
                raise WindowTextError(f"{where}: {part!r} is used with two different Englishes:\n  "
                                      f"{row['english']!r}\n  {part_english!r}")
            elif file_name not in row["where"]:
                row["where"].append(file_name)
    return [rows[k] for k in sorted(rows)]


# --------------------------------------------------------------------------- words that bypass T
# Where a window's words are handed to Tk: these keywords of any call (a widget, configure, a menu's add_command, a
# notebook's add, a message box's detail), a message box's title and message, a window's title, and a StringVar's
# first words.
SINK_KEYWORDS = {"text", "title", "message", "label", "detail"}
MESSAGE_BOXES = {"showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askyesnocancel", "askquestion",
                 "askretrycancel", "askstring", "askinteger", "askfloat"}
# The patcher's own helpers that take a window's words as an argument (name -> (positional places, keywords), the
# places counted without self): offline_vf2_patcher_gui's and vf2_tools_gui's. tests/test_window_text.py checks each
# is defined in a window module with a text parameter at each place.
HELPER_SINKS: dict[str, tuple[tuple[int, ...], tuple[str, ...]]] = {
    "_link": ((1,), ("text",)),
    "_button": ((1,), ("text",)),
    "_apply_button": ((1,), ("text",)),
    "_scrolling_dialog": ((0,), ("title",)),
    "_confirm_copy": ((1, 2), ("text", "title")),
    "_confirm_preview": ((1, 2, 3, 4), ("title", "message", "lines", "question")),
    "_repair_list_dialog": ((1, 2), ("title", "lines")),
    "WaitWindow": ((1, 2), ("title", "message")),
    "_run_with_wait": ((0,), ("message",)),
    "_show_please_wait": ((0,), ("text",)),
    "_category_header": ((1,), ("text",)),
    "_markup_label": ((1,), ("text",)),
    "_render_settings_placeholder": ((0,), ("text",)),
}
# A StringVar whose words a label shows (status lines and notes): `<name>.set(...)` where the name says so.
TEXT_VARS = re.compile(r"(^|_)(status|message|note|notes|text|title|summary|heading|caption|hint|label|words)"
                       r"(_var)?$")
# Calls whose result is already a window's translated words.
TRANSLATED = {"T", "tr", "setting_label", "setting_description"}
LETTER = re.compile(r"[A-Za-z]{2,}")
# A window module's constants in words that no window shows (file -> names): the log's own words (the logs stay in
# English, as the game's Family History does), file and folder names, web addresses, fonts and colors.
NOT_WINDOW_WORDS: dict[str, tuple[str, ...]] = {
    # a style name, and the English markers a patch description's red parts start with (matched in the English)
    "offline_vf2_patcher_gui.py": ("PATCH_ROW_BUTTON_STYLE", "SETTINGS_IMPORTANT_PREFIX", "SETTINGS_WARNING_PREFIX"),
    # the game's name, file and folder names, and a new page's text and a new button's words (written into the
    # event's file, as the player's own text)
    "vf2_custom_event_library.py": ("GAME_NAME", "EXAMPLE_NAME", "NEW_TEXT", "NEW_BUTTON", "BACKUP_FOLDER",
                                    "LOG_FOLDER", "LOG_NAME"),
    # widget class names and font families
    "vf2_family_tree_window.py": ("TIP_CLASSES", "TEXT_FORMATS"),
    # the game folder's files Picture Studio copies for its Everything tab
    "vf2_picture_maker.py": ("EVERYTHING_ROOT_FILES",),
    # a clipboard marker and a font name
    "vf2_tree_editor_tools.py": ("CLIP_MARK", "TOOL_FONT_FAMILY"),
    # the font file's section, folders and file, the sample letters drawn in the chosen font, and the file dialog's
    # patterns
    "vf2_unicode_font.py": ("SECTION", "PATCHER_FOLDER", "FONT_FOLDER", "CHOICE_INI", "SAMPLE", "FONT_FILES"),
    # folder and file names
    "vf2_family_tree.py": ("TREES", "TREE_FORMAT", "SKIN_TONES_FILES", "TONED_FOLDER_NAME"),
    # file names, the languages (each in its own language), and the confirmation the sharing test pins by name
    "vf2_translations.py": ("INI_NAME", "COPY_NAME", "SHARE_CONFIRMATION", "LANGUAGES"),
    # the GitHub repository and client name
    "vf2_translations_github.py": ("OWNER_REPO", "USER_AGENT"),
    "vf2_my_pictures.py": ("PATCHER_FOLDER", "IMAGES", "LIBRARY_NAME", "EARLIER", "REMOVED", "RECORD_DIR"),
    "vf2_people_pictures.py": ("OUTFITS_FOLDER",),
    # the game's own words, quoted as the game shows them
    "vf2_game_mechanics_family.py": ("WANTS_KIDS", "FATHER_STAND_IN"),
    # codes, the statistics file's header and the English kept for the logs and records
    "vf2_log_tools.py": ("VERDICTS", "STATISTICS_HEADER", "NAME_LABELS", "BACKFILLED", "DEATH_NOTE", "LOST_KIND",
                         "LOST_WHAT", "LOST_NOTE"),
    # file and folder names, a backup's reasons (part of its folder name) and the Family History record word
    "vf2_save_backup.py": ("GAME_TITLE", "BACKUPS_FOLDER", "BACKUP_PREFIX", "DATA_FOLDER", "BEFORE_RESTORE",
                           "BEFORE_RENAME", "BEFORE_SPEED_CHANGE", "BEFORE_COPY", "BEFORE_MOVE", "BEFORE_SKIN_TONES",
                           "BEFORE_LAST_NAMES", "BEFORE_REPAIR", "IN_PROGRESS", "SIDECAR_FOLDERS", "PATCHER_FOLDER",
                           "LONG_PATHS", "LONG_PATHS_INDEX", "RESTORED"),
    # the game's own text for an empty slot (string 0xA34), matched in a save
    "vf2_rename_family.py": ("EMPTY_SLOT_TEXT",),
    # file names, the Last Names record's header, and the owner's and the Virtual Villagers patcher's name pools
    "vf2_last_names.py": ("OWNER_NAMES", "VV_NAMES", "RECORD_HEADER", "FOLDER"),
    # folder and file names, the English written into the log and a regular expression
    "vf2_copy_slot.py": ("PATCHER_FOLDER", "SIDECAR_FOLDERS", "EXPORTS_FOLDER", "REGENERATED", "TREE_FORMAT",
                         "REPLACED", "REPLACED_MOVE", "_SAVE_WORD"),
    "vf2_revive.py": ("FOLDER", "DATA_FOLDER", "BEFORE_BACKFILL"),
    # the Family History record's words (the logs stay English)
    "vf2_retro_renames.py": ("RENAMED_LABEL", "RENAMED", "BACKFILLED", "SAME"),
    "vf2_tree_last_names.py": ("WINDOW_HOW", "RANDOM_HOW", "GIVEN_KIND"),
    # the game's name, folder names, the game's own words and the roman numerals
    "vf2_genealogy.py": ("GAME_TITLE", "PATCHER_FOLDER", "CHILDREN_FOLDER", "NATURAL_BIRTH_FATHER", "ROMAN"),
    # the name of one of the game's fonts
    "vf2_cut_names.py": ("DETAILS_FONT",),
    # the report's file and folder names, the game's name and the record kinds it reads (the report stays English, as
    # the logs do), and the Virtual Villagers patcher's answer that keeps a question asked
    "vf2_reconcile.py": ("GAME_TITLE", "REPORT_FOLDER", "REPORT_NAME", "DEPARTURES", "LIFE", "DONT_KNOW"),
    # Family History record words and folder names
    "vf2_game_speed.py": ("SPEED_CHANGED",),
    "vf2_skin_tones.py": ("FOLDER", "TWINS_LOG_LABEL", "WINDOW_HOW", "BY_GENERATION_HOW"),
    # the sliders' C and C++ source, written into the native code
    "vf2_difficulty_sliders.py": ("VF2_SLIDER_MATH_C", "VF2_SLIDER_HOOKS_CPP"),
    # the folder and file names, the ini section, the compiled file's first line, the note written into the game's
    # own event text, and the events' own keywords
    "vf2_custom_events.py": ("FOLDER_NAME", "COMPILED_NAME", "FILTERS_SECTION", "FORMAT_LINE", "NOTE_PREFIX",
                             "KEYWORDS"),
    # the Save Folder companion's file and folder names (the game's and the patcher's, never translated)
    "vf2_save_folder.py": ("PATCHER_FILES_FOLDER", "COMPANION", "CHOICE_FILE", "LDW", "LOG_FILE", "SWITCH_LOG",
                           "BACKUPS"),
}
# Shown words not yet in the lookup (file -> constants, and functions or classes by name), from --bypass when the
# lookup came (later_needed). Each pull request that converts a group of windows takes its names off: the words
# through T, or, for a constant no window shows after all (the Family Tree's drawn words and Game Mechanics' game data
# are decided by their own groups), the name moved to NOT_WINDOW_WORDS with its reason. No name is ever added here, and
# tests/test_window_text.py fails on a name with no words left behind it; the last pull request leaves it empty.
LATER: dict[str, tuple[str, ...]] = {
    "offline_vf2_patcher_gui.py": ("CATEGORY_SELECT_LEFT_OFF_LOG", "CODEX_DISCLOSURE", "CONTENT_FILTERS_INTRO",
                                   "CUSTOM_EVENTS_INTRO", "CUSTOM_EVENT_LIBRARY_BUTTON", "DIFFICULTY_PRESET_CHANGE",
                                   "DIFFICULTY_PRESET_LOG", "DIFFICULTY_PRESET_UNCHANGED_LOG",
                                   "DIFFICULTY_SLIDERS_BUTTON", "DIFFICULTY_SLIDERS_INTRO", "DIFFICULTY_SLIDERS_TITLE",
                                   "DIFFICULTY_SLIDER_LOG", "DIFFICULTY_SLIDER_OFF_NOTE", "MORE_EVENTS_REPLACE_LABEL",
                                   "MORE_EVENTS_SETTINGS_INTRO", "MORE_EVENTS_SETTINGS_NOTE",
                                   "PATCH_SELECTION_SETTINGS_TITLE", "PRESET_BUTTONS", "PROJECT_CREATOR_MESSAGE",
                                   "SAVE_COMPATIBILITY_NOTE", "SETTINGS_IMPORTANT_TEXT", "SETTING_CATEGORIES",
                                   "SKIN_TONE_RANDOM_CHANCE_LABEL", "SKIN_TONE_RANDOM_LABEL", "SKIN_TONE_RANDOM_NOTE",
                                   "SKIN_TONE_SETTINGS_INTRO", "SKIN_TONE_SETTINGS_NOTE", "SKIN_TONE_TWINS_ALL_ZERO",
                                   "SKIN_TONE_TWINS_CHANCES", "SKIN_TONE_TWINS_LABEL", "SKIN_TONE_TWINS_NOTE",
                                   "UPSCALING_FILTER_LABEL", "UPSCALING_FILTER_NOTE", "UPSCALING_FIT_LABEL",
                                   "UPSCALING_FIT_OFF", "UPSCALING_FIT_STRETCH", "UPSCALING_STRETCH_NEEDS_NOTE",
                                   "UPSCALING_TAB_INTRO", "__init__", "_browse_backup_dir", "_browse_game_dir",
                                   "_browse_log_path", "_browse_manifest", "_browse_output_dir",
                                   "_browse_output_parent_dir", "_browse_restore_backup", "_browse_restore_log",
                                   "_build_action_section", "_build_file_section", "_build_layout",
                                   "_build_log_section", "_build_patch_search_row", "_build_picture_tab",
                                   "_build_settings_section", "_difficulty_presets_line", "_finish_worker",
                                   "_open_path", "_open_work_wait", "_path_link_row", "_path_row", "_run_with_wait",
                                   "_run_worker", "_show_apply_success", "load_manifest_settings",
                                   "open_content_filter_settings", "open_custom_events_window",
                                   "open_difficulty_sliders", "open_more_events_settings",
                                   "open_patch_selection_settings", "open_skin_tone_settings", "open_slider_settings",
                                   "start_apply", "start_restore"),
    "vf2_tools_gui.py": ("ALL_GENERATIONS", "BACKUP_SPEED_INTRO", "CHECK_LOGS_LABEL", "CHECK_LOGS_OFF_STATUS",
                         "CHECK_LOGS_ON_STATUS", "REVIVE_EARLIER_TITLE", "TOOLS_TITLE", "UNPAUSE_WARNING",
                         "_backup_speed_dialog", "_build_tools_tab", "_check_logs", "_confirm_copy",
                         "_confirm_preview", "_log_tool", "_open_folder", "_repair_list_dialog", "_repair_logs",
                         "_run_backups", "_run_restore", "_run_revive_records", "_show_backup_chooser",
                         "_show_backup_results", "_show_copy_dialog", "_show_how_to_use", "_show_last_names_dialog",
                         "_show_log_report", "_show_log_tool_dialog", "_show_rename_dialog", "_show_repair_checklist",
                         "_show_restore_window", "_show_skin_tones_dialog", "_show_speed_dialog", "_skin_tone_preview",
                         "_tool_save_folders", "back_up_saves", "copy_player_slot", "game_speed", "last_names",
                         "rename_family", "restore_saves", "revive_records", "show_how_to_use_guide", "skin_tones"),
    "vf2_backup_details_window.py": ("INTRO", "TITLE", "show_backup_details"),
    "vf2_close_check.py": ("HOW_TO_STOP", "SETTING", "TITLE", "build_prompt"),
    "vf2_custom_event_library.py": ("ENDS", "EVERYONE", "HELP_TEXT", "INTRO", "NOT_SAVED", "NO_EVENTS", "OK_WORDS",
                                    "PERSON", "SCROLLING", "TITLE", "_build_bottom", "_build_top", "_build_tree",
                                    "_count_chars", "_effect_form", "_label_count", "_saved", "_show_text",
                                    "_tab_check", "_tab_effects", "_tab_event", "_tab_next", "_tab_text",
                                    "_weight_changed", "delete", "duplicate", "export_event", "import_event",
                                    "load_event", "log", "refresh_now", "show_button_rows", "show_effects", "show_fit",
                                    "show_help", "show_next", "show_problems", "show_status", "show_tree"),
    "vf2_family_tree_window.py": ("CONTROLS", "CUSTOM_MARK", "EVERYONE", "IDENTITY_DONT_KNOW", "__init__", "_add_here",
                                  "_add_page_break", "_add_preset_mark", "_add_status_labels", "_align", "_ask_looks",
                                  "_background_tab", "_bold_italic_extra_lines", "_build", "_build_find",
                                  "_canvas_controls", "_choose_picture", "_clear_selected", "_close", "_colour_lines",
                                  "_context", "_delete_people", "_delete_tree", "_edit_in_place", "_equalize",
                                  "_export", "_export_options", "_find_go", "_find_next", "_format_text", "_group_all",
                                  "_help", "_hide", "_marks_tab", "_number_names", "_open_editor", "_open_tree",
                                  "_own_lines", "_pick", "_preview_picture", "_refresh_mark_checks", "_refresh_pages",
                                  "_refresh_selected", "_remove_mark", "_remove_page_break", "_renumber",
                                  "_reorganize_labels", "_reorganize_lines", "_reorganize_portraits", "_reset_button",
                                  "_reset_everything", "_reset_line_colours", "_reset_lines", "_reset_portraits",
                                  "_reset_shapes", "_save_as", "_save_tree", "_scope_picker", "_selected_tab",
                                  "_show_scope_note", "_sure", "_toggle_hide_gone", "_toggle_panel", "_tree_tab",
                                  "_typed", "_update_from_game", "_wait_outputs", "_write_outputs", "ask_renames",
                                  "pick_village"),
    "vf2_game_mechanics_window.py": ("AUTOSAVE_EVERY", "AUTO_REFRESH", "NO_FAMILY", "_ask_exe", "open_game_mechanics"),
    "vf2_member_info.py": ("HINT", "TAB_NAME", "go_to"),
    "vf2_my_pictures_tab.py": ("OTHER_TABS", "SOURCES", "TAB_TITLE", "WHOLE", "__init__", "_build", "choose_file"),
    "vf2_picture_maker.py": ("ALL_CATEGORIES", "EVERYTHING_TAB", "GROUPS", "NONE_FOUND", "NOT_A_GAME_FOLDER",
                             "NOT_CHECKED", "NOT_COPIED", "NOT_DRAWN_SO", "SHOW_CHOICES", "TITLE", "UNAVAILABLE",
                             "_build", "_build_all_tab", "_build_custom_tab", "_build_save_tab", "_fill_custom",
                             "_fill_save_list", "_save_arts_in", "_save_many", "_saving_progress", "browse_saves",
                             "find_game", "save_png", "saved_items", "show_help"),
    "vf2_save_folder_window.py": ("COPY_NOW", "TITLE", "ask_about_clashes", "change", "copy_now", "open_save_folder"),
    "vf2_text_tool.py": ("ALIGNMENTS", "BACKGROUNDS", "COLORS", "CUSTOM", "DEFAULT_BACKGROUND", "NAME_LIMITS", "NOTE",
                         "NO_FONTS", "SAMPLE", "STOCK_GAME", "TAB_TITLE", "_build", "_build_accents", "_build_search",
                         "_color_picked", "run_search", "save"),
    "vf2_translations_window.py": ("HELP", "OTHER_LANGUAGE", "TITLE", "__init__", "add_dialog", "check", "choose",
                                   "delete", "download", "edit", "entries", "export", "refresh", "render_preview",
                                   "share", "show", "show_guide", "show_row", "validate"),
    "vf2_tree_editor_tools.py": ("OWN_FONT", "SAME_FONT", "_add_picture", "_copy", "_fonts_tab", "_paste", "_redo",
                                 "_refresh_obj_panel", "_stickers_tab", "_tools_drag", "_undo", "choose_font"),
    "vf2_unicode_font.py": ("TITLE", "_build", "choose_file", "choose_folder", "folder_changed", "save"),
    "vf2_family_tree.py": ("DESCRIPTOR_OPTIONS", "FOOTER", "LOGOS", "PRESETS"),
    "vf2_translations.py": ("CREDIT_HINT", "SHARE_HOW", "SHARE_INVITE"),
    "vf2_translations_github.py": ("INSTALLED", "NOT_INSTALLED", "NOT_SCANNED_FILE", "RECORD_UNREADABLE", "UPDATE"),
    "vf2_my_pictures.py": ("FITS",),
    "vf2_people_pictures.py": ("CARRYING_NAMES", "COLLECTABLE_FAMILIES", "FRAME_NAMES", "LOOKS",
                               "NOT_CHECKED_WHILE_IT_RUNS", "WALK_NAMES"),
    "vf2_backup_details.py": ("MONTHS",),
    "vf2_game_mechanics.py": ("ACTIONS", "BATHROOM2_REMODEL_ITEMS", "CAREERS", "CAREERS_GROUP", "CAREER_UPGRADES",
                              "CAREER_UPGRADE_ITEMS", "CHEAT_ITEMS", "CLICK_SPOTS", "CLOTHING", "COLLECTIBLES",
                              "DATING", "DUE_LABEL", "DUE_NOW", "EVENTS", "FAMILY", "FLEA", "FLEA_ITEMS", "FOOD",
                              "FURNITURE", "FURNITURE_ITEMS", "GROCERY_ITEMS", "HEALTH", "HIDDEN", "INDEX", "INTRO",
                              "LABEL_NOTE", "LEAVING", "LEVELS", "MEDICINE_ITEMS", "MESSES", "MOBILE_RENOVATION_ITEMS",
                              "MONEY", "NEEDS", "OLD_AGE", "OPTION_ALL_OUTFITS", "OPTION_BATHROOM2", "OPTION_CHEATS",
                              "OPTION_COLLECT_TOGETHER", "OPTION_FLEA", "OPTION_FREE_CHEATS", "OPTION_MORTALITY",
                              "OPTION_PREGNANCIES", "OPTION_RED_BALL", "OPTION_REFRESH", "OPTION_RENOVATIONS", "PETS",
                              "PET_ITEMS", "PREGNANCY", "RANDOM_TIPS", "RENOVATION", "RENOVATION_ITEMS", "SERVICES",
                              "SERVICE_ITEMS", "SLIDERS", "SPECIAL_ITEMS", "STORE", "TIME", "TITLE", "UNCONFIRMED",
                              "UNPATCHED", "UPGRADES", "VERIFIED_C", "VERIFIED_E", "WEATHER", "WITH_PATCHER",
                              "_EVENT_LINES", "_SLIDER_EVIDENCE"),
    "vf2_game_mechanics_family.py": ("EVIDENCE", "FOOD_GROUPS", "SPEEDS", "SYMPTOM_NAMES"),
    "vf2_log_tools.py": ("LOST_LABEL", "MISSING_DEATHS_LABEL", "RANGES", "RENAMED_LABEL", "REPAIR_HOW", "REVIVE_LABEL"),
    "vf2_last_names.py": ("CUSTOM", "NO_LAST_NAME", "PERSON_LABELS", "TOP_LOOKS"),
    "vf2_copy_slot.py": ("REGENERATED_WHY",),
    "vf2_delete_slot.py": ("NO_SAVE", "TITLE", "UNREADABLE"),
    "vf2_move_slot.py": ("TITLE",),
    "vf2_tree_last_names.py": ("LABEL",),
    "vf2_genealogy.py": ("ADOPTED_EVENTS", "CAREER_LEVELS", "CAREER_NAMES"),
    "vf2_cut_names.py": ("LABEL",),
    "vf2_number_names.py": ("LABEL", "SEXES"),
    "vf2_reconcile_view.py": ("WAITING",),
    "vf2_game_speed.py": ("NORMAL_NAME", "PAUSED"),
    "vf2_skin_tones.py": ("GAME_OWN_NAME", "LOOKS_UNKNOWN", "NOT_IN_TREE", "NOT_SET_LABEL", "NO_PREFERENCE_LABEL",
                          "NO_STORED_NAME", "NO_TONE_YET", "RESET_LABEL", "SAME_LOOKS", "TONE_NAMES",
                          "TOO_MANY_PLACES", "TWINS_NAMES", "TWO_ENTRIES"),
    "vf2_difficulty_sliders.py": ("NEVER_FAILS_LABEL", "PRESETS_INTRO", "PRESET_NAMES", "RATE_SETTINGS_INTRO",
                                  "SETTINGS_BUTTON", "SETTINGS_INTRO"),
    "vf2_save_folder.py": ("CLOUD_NOTE",),
}


def _target(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _english_bits(node: ast.AST, foreign: set[str] = frozenset()):
    """Each piece of written-out English in a value handed to a window, that did not pass through T."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if LETTER.search(node.value):
            yield node
    elif isinstance(node, ast.JoinedStr):
        for value in node.values:
            if isinstance(value, ast.Constant):
                yield from _english_bits(value, foreign)
            elif isinstance(value, ast.FormattedValue):
                yield from _english_bits(value.value, foreign)
    elif isinstance(node, ast.BinOp):
        yield from _english_bits(node.left, foreign)
        yield from _english_bits(node.right, foreign)
    elif isinstance(node, ast.IfExp):
        yield from _english_bits(node.body, foreign)
        yield from _english_bits(node.orelse, foreign)
    elif isinstance(node, ast.BoolOp):
        for value in node.values:
            yield from _english_bits(value, foreign)
    elif isinstance(node, ast.Call):
        name = _call_name(node)
        if isinstance(node.func, ast.Name) and name in foreign:
            # a stand-in's T (vf2_reconcile's English): its English is shown as it is
            for arg in node.args[1:]:
                yield from _english_bits(arg, foreign)
            for keyword in node.keywords:
                yield from _english_bits(keyword.value, foreign)
            return
        if name in TRANSLATED:
            return
        if name in ("join", "format") and isinstance(node.func, ast.Attribute):
            yield from _english_bits(node.func.value, foreign)
            for arg in node.args:
                yield from _english_bits(arg, foreign)
    elif isinstance(node, (ast.List, ast.Tuple)):
        for value in node.elts:
            yield from _english_bits(value, foreign)


def found_in(source: str, file_name: str) -> list[tuple[int, str, str]]:
    """Every place in a module that hands a window English that does not pass through T, with no allow-list but
    NOT_WINDOW_WORDS: [(line, what, the constant it is, or "")]."""
    found: list[tuple[int, str, str]] = []
    tree = ast.parse(source)
    nodes = list(ast.walk(tree))
    foreign = stand_ins(tree, file_name, nodes)

    def report(sink: str, node: ast.AST) -> None:
        for bit in _english_bits(node, foreign):
            found.append((bit.lineno, f"{sink}: {ast.unparse(bit)[:70]}", ""))

    skip = NOT_WINDOW_WORDS.get(file_name, ())
    # a module's own constant in words (a sentence, or a name of a window or a button): declared with W
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [t.id for t in targets if isinstance(t, ast.Name)]
            if names and all(n.isupper() for n in names) and node.value is not None \
                    and not any(n in skip for n in names):
                for bit in _english_bits(node.value, foreign):
                    if " " in bit.value.strip() or bit.value[:1].isupper():
                        found.append((bit.lineno, f"{names[0]} =: {ast.unparse(bit)[:70]}", names[0]))
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        if _is_text_call(node, foreign):
            continue
        for keyword in node.keywords:
            if keyword.arg in SINK_KEYWORDS:
                report(f"{keyword.arg}=", keyword.value)
        if name in MESSAGE_BOXES:
            for arg in node.args[:2]:
                report(name, arg)
            for keyword in node.keywords:
                if keyword.arg == "prompt":
                    report(f"{name} prompt=", keyword.value)
        elif name == "title" and isinstance(node.func, ast.Attribute) and len(node.args) == 1:
            report("title()", node.args[0])
        elif name == "set" and isinstance(node.func, ast.Attribute) and TEXT_VARS.search(_target(node.func.value)) \
                and len(node.args) == 1:
            report(f"{_target(node.func.value)}.set", node.args[0])
        elif name == "StringVar":
            for keyword in node.keywords:
                if keyword.arg == "value":
                    report("StringVar(value=)", keyword.value)
        if name in HELPER_SINKS:
            places, keywords = HELPER_SINKS[name]
            for place in places:
                if place < len(node.args):
                    report(f"{name}()", node.args[place])
            for keyword in node.keywords:
                if keyword.arg in keywords and keyword.arg not in SINK_KEYWORDS:
                    report(f"{name}({keyword.arg}=)", keyword.value)
    return sorted(set(found))


def _ranges(tree: ast.AST, names) -> list[tuple[int, int]]:
    return [(f.lineno, f.end_lineno) for f in ast.walk(tree)
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and f.name in names]


def bypasses_in(source: str, file_name: str, later: tuple[str, ...] | None = None) -> list[str]:
    """Each place in a window module that hands a window English that does not pass through T, but those LATER
    leaves for later (its constants, and its functions and classes by name)."""
    later = LATER.get(file_name, ()) if later is None else later
    ranges = _ranges(ast.parse(source), later)
    return [f"src/{file_name}:{line}: {what}" for line, what, constant in found_in(source, file_name)
            if constant not in later and not any(a <= line <= b for a, b in ranges)]


def bypasses(root: Path = ROOT) -> list[str]:
    out = []
    for name in wt.WINDOW_MODULES:
        out += bypasses_in((root / "src" / name).read_text(encoding="utf-8-sig"), name)
    return out


def later_needed(source: str, file_name: str) -> dict[str, int]:
    """For each place found_in finds: the name LATER needs to leave it for later (its constant, else the outermost
    function or class it is in, else ""), and how many places it leaves."""
    tree = ast.parse(source)
    blocks = [(f.lineno, f.end_lineno, f.name) for f in getattr(tree, "body", ())
              if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    # a class's methods by name (LATER names a method, not its whole class, where it can)
    for cls in [f for f in getattr(tree, "body", ()) if isinstance(f, ast.ClassDef)]:
        blocks += [(f.lineno, f.end_lineno, f.name) for f in cls.body
                   if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
    out: dict[str, int] = {}
    for line, _what, constant in found_in(source, file_name):
        name = constant
        if not name:
            inside = [(b - a, n) for a, b, n in blocks if a <= line <= b]
            name = min(inside)[1] if inside else ""
        out[name] = out.get(name, 0) + 1
    return out


def render(rows: list[dict]) -> str:
    return json.dumps({"comment": COMMENT, "strings": rows}, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the file is out of date")
    parser.add_argument("--bypass", action="store_true",
                        help="list the words handed to a window without T (exit 1 if there are any outside LATER)")
    args = parser.parse_args(argv)
    if args.bypass:
        found = bypasses()
        print("\n".join(found) or "none")
        left = sum(len(names) for names in LATER.values())
        if left:
            print(f"({left} names in {len(LATER)} modules are left for later: LATER)")
        return 1 if found else 0
    text = render(collect())
    if args.check:
        stale = [p for p in (OUT, TWIN) if (p.read_text(encoding="utf-8") if p.is_file() else "") != text]
        for path in stale:
            print(f"{path.relative_to(ROOT).as_posix()} is out of date: run python runtime/tools/vf2_window_strings.py",
                  file=sys.stderr)
        return 1 if stale else 0
    for path in (OUT, TWIN):
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(json.loads(text)['strings'])} lines written to {OUT.relative_to(ROOT).as_posix()} and "
          f"{TWIN.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
