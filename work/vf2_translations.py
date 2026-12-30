"""The patcher's side of translations: where they live, which one the game uses, installing, exporting and sharing.
The window is vf2_translations_window.py; the format is vf2_translation_format.py; the lines are
vf2_translation_strings.py; the game side is vf2tr_b200.dll (runtime/native/b200tr). Ported from the Virtual Families 1
Fun Patcher (patcher/vf1_translations.py), which was ported from the Fish and Plant Tycoon Fix Patcher.

* Every translation lives in the patcher's "translations" folder, one flat folder of
  "Virtual Families 2 - <language>.txt" files; the ones that came with the patcher (accepted on GitHub, from the
  repository's public translations/ folder, "<language code>.tsv") and the ones downloaded with Download from
  GitHub... (vf2_translations_github.py) are in its "vf2" subfolder. Only the English template is ever generated.
* The choice is remembered in "translation_choice.json" beside the patcher and written into every modded copy of the
  game the patcher knows: "<copy>\\Virtual Families 2 Patcher Files\\Translation.ini" (language=, file=<full path>)
  and a copy of the file, Translation.txt, beside it (used when the patcher folder has moved). vf2tr_b200.dll reads
  them at the next game start: no re-patching.
* Nothing here ever stores or sends an email address: the credit name is typed by the player, and any email-like text
  is refused (vf2_translation_format.EMAIL_RE).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import os
import shutil
import threading
import urllib.parse

import vf2_long_paths
import vf2_translation_format as tfmt

HERE = Path(__file__).resolve().parent
TRANSLATIONS_DIR = HERE / "translations"
CHOICE_PATH = HERE / "translation_choice.json"
GAME_IDS = ("vf2",)
DLL_FOLDERS = {"vf2": "Virtual Families 2 Patcher Files"}
DLL_NAME = "vf2tr_b200.dll"
INI_NAME = "Translation.ini"
COPY_NAME = "Translation.txt"
REPOSITORY = "https://github.com/Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher"
# GitHub's page for adding files to the public translations/ folder (it opens a pull request for the player).
UPLOAD_URL = REPOSITORY + "/upload/main/translations"
SIGNUP_URL = "https://github.com/signup"
MAX_FILE = 8 * 1024 * 1024
CREDIT_MAX = 60

# The owner's wording, exactly (the Share on GitHub... confirmation).
SHARE_CONFIRMATION = (
    "This button allows you to share your game translation to the patcher's Public Github. IF ACCEPTED, "
    "everyone who uses this patcher will be able to see your translation in the game and your username will "
    "be included in the credits. Please DO NOT put ANY PRIVATE DETAILS YOU DO NOT WANT TO MAKE PUBLIC!\n\n"
    "Email addresses are never saved and are rejected from translation files.\n\n"
    "This feature is meant to be a community collaboration tool for game modding only.\n\n"
    "You will need a Github account to proceed. Continue?"
)
SHARE_INVITE = ("If you want to share your translation, consider going to the Patcher's GitHub page and "
                "adding it!")
SHARE_HOW = "How: press Share on GitHub..., drag the file in, press Propose changes."
CREDIT_HINT = ("The name shown in the credits, typed by you. It is public. "
               + tfmt.EMAIL_MESSAGE)

# Languages offered by "Make a translation" (their own names, BCP 47 codes); "Other..." adds any.
LANGUAGES = (
    ("Français", "fr"), ("Deutsch", "de"), ("Español", "es"), ("Italiano", "it"), ("Português (Brasil)", "pt-BR"),
    ("Português (Portugal)", "pt-PT"), ("Nederlands", "nl"), ("Polski", "pl"), ("Türkçe", "tr"), ("Русский", "ru"),
    ("Українська", "uk"), ("日本語", "ja"), ("简体中文", "zh-Hans"), ("繁體中文", "zh-Hant"), ("한국어", "ko"),
    ("Svenska", "sv"), ("Norsk bokmål", "nb"), ("Dansk", "da"), ("Suomi", "fi"), ("Čeština", "cs"),
    ("Slovenčina", "sk"), ("Magyar", "hu"), ("Română", "ro"), ("Ελληνικά", "el"), ("עברית", "he"),
    ("العربية", "ar"), ("हिन्दी", "hi"), ("Bahasa Indonesia", "id"), ("Tiếng Việt", "vi"), ("ไทย", "th"),
    ("Català", "ca"), ("Hrvatski", "hr"), ("Srpski", "sr"), ("Български", "bg"), ("Lietuvių", "lt"),
    ("Latviešu", "lv"), ("Eesti", "et"), ("Slovenščina", "sl"), ("Filipino", "fil"), ("Esperanto", "eo"),
)


def installed_name(game: str, language: str) -> str:
    """"<Game title> - <language>.txt", with characters Windows cannot have in a name replaced."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", language).strip(" .") or "Translation"
    return f"{tfmt.GAME_TITLES[game]} - {safe}.txt"


class TranslationProblem(Exception):
    """Something the player must hear about (shown as is)."""


# --------------------------------------------------------------------------- installed files


@dataclass
class Installed:
    path: Path
    game: str
    language: str
    code: str
    translator: str
    shipped: bool                     # came with the patcher (translations/<game>/)

    @property
    def label(self) -> str:
        """Its name in the language list: the language, and who made it."""
        name = self.language or self.path.stem.split(" - ", 1)[-1]
        if self.translator:
            name += f" (by {self.translator})"
        return name


def read_info(path: Path, game: str) -> Installed | None:
    """An installed translation for this game, or None (another game, unreadable)."""
    try:
        if path.stat().st_size > MAX_FILE:
            return None
        parsed = tfmt.parse_bytes(path.read_bytes(), game)
    except OSError:
        return None
    if parsed.fatal:
        return None
    translator = parsed.translator if not tfmt.contains_email(parsed.translator) else ""
    shipped = path.parent.name.lower() == game
    return Installed(path, game, parsed.language.strip(), parsed.code.strip(), translator.strip(), shipped)


def installed(game: str, folder: Path | None = None) -> list[Installed]:
    """Every translation for this game: the ones that came with the patcher, then the player's."""
    folder = folder or TRANSLATIONS_DIR
    found: list[Installed] = []
    for path in sorted(list((folder / game).glob("*.txt")) + list((folder / game).glob("*.tsv"))
                       + list(folder.glob("*.txt"))):
        info = read_info(path, game)
        if info is not None:
            found.append(info)
    found.sort(key=lambda i: (not i.shipped, i.label.casefold()))
    return found


def install_file(source: Path, game: str, entries: list[tfmt.Entry] | None = None,
                 folder: Path | None = None) -> tuple[Path, tfmt.Report]:
    """Validate a translation file and copy it into the translations folder under its proper name.
    Raises TranslationProblem (with the report) when it cannot be used at all or has an email."""
    folder = folder or TRANSLATIONS_DIR
    try:
        if source.stat().st_size > MAX_FILE:
            raise TranslationProblem(f"The file is too big ({source.stat().st_size} bytes) to be a translation.")
        data = source.read_bytes()
    except OSError as exc:
        raise TranslationProblem(f"Could not read the file: {exc.strerror or exc}") from None
    parsed = tfmt.parse_bytes(data, game)
    report = tfmt.validate(parsed, entries)
    if parsed.fatal:
        raise TranslationProblem("This file cannot be used: " + parsed.fatal)
    if not report.usable:
        raise TranslationProblem("This file has an email address. " + tfmt.EMAIL_MESSAGE + "\n\n" + report.summary())
    language = parsed.language.strip() or source.stem.split(" - ", 1)[-1]
    target = folder / installed_name(game, language)
    folder.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.resolve() == source.resolve():
        return target, report
    if target.exists():
        try:
            same_bytes = target.read_bytes() == data
        except OSError:
            same_bytes = False
        if same_bytes:
            return target, report
        old = read_info(target, game)
        new_translator = parsed.translator.strip() if not tfmt.contains_email(parsed.translator) else ""
        if old is not None and is_update(old, language, parsed.code.strip(), new_translator):
            # The same person's newer version: the old one goes to the Recycle Bin, never deleted for good.
            try:
                recycle([target])
            except OSError as exc:
                raise TranslationProblem(f"{target.name} could not be moved to the Recycle Bin ({exc}), so it "
                                         "was not replaced. Nothing was changed.") from None
        else:
            # Another person's translation of the same language (or one that cannot be read): keep both.
            wanted = installed_name(game, f"{language} (by {new_translator})" if new_translator else language)
            target = folder / free_name(wanted, taken_names(folder))
    elif target.name.casefold() in taken_names(folder):
        # Not in the player's folder, but a translation that came with the patcher or from GitHub has that
        # name: the player's file gets a name of its own.
        target = folder / free_name(target.name, taken_names(folder))
    shutil.copyfile(source, target)
    return target, report


def same_person(a: str, b: str) -> bool:
    """Two @translator rows name the same person (spaces and case aside). Empty never matches: an
    uncredited file is nobody's update."""
    a, b = " ".join((a or "").split()).casefold(), " ".join((b or "").split()).casefold()
    return bool(a) and a == b


def is_update(old: Installed, language: str, code: str, translator: str) -> bool:
    """A new file replaces an installed one only when it is the same translation: the same language, the
    same @code and the same @translator. Anything else is kept beside it."""
    return (old.language.strip().casefold() == (language or "").strip().casefold()
            and old.code.strip().casefold() == (code or "").strip().casefold()
            and same_person(old.translator, translator))


def taken_names(folder: Path | None = None) -> set[str]:
    """Every file name in use (without case, as Windows compares them): the player's translations AND the
    ones that came with the patcher or were downloaded (translations\\vf2), so a player's file never shares
    a name with one of those."""
    folder = folder or TRANSLATIONS_DIR
    names: set[str] = set()
    for place in (folder, *(folder / g for g in GAME_IDS)):
        try:
            names.update(p.name.casefold() for p in place.iterdir())
        except OSError:
            continue
    return names


def free_name(wanted: str, taken) -> str:
    """`wanted`, or "<stem> (2)<ext>", "(3)"... when that name is in `taken` (compared without case)."""
    used = {str(n).casefold() for n in taken}
    if wanted.casefold() not in used:
        return wanted
    stem, dot, ext = wanted.rpartition(".")
    stem, ext = (stem, dot + ext) if dot else (wanted, "")
    number = 2
    while f"{stem} ({number}){ext}".casefold() in used:
        number += 1
    return f"{stem} ({number}){ext}"


def own_copy_path(item: Installed, folder: Path | None = None) -> Path:
    """Where Edit... keeps the player's own copy of a translation that came with the patcher or from GitHub:
    "Virtual Families - <its name> (own copy).txt" in the player's folder (listed there, as .txt), never the
    shipped file's bare name. The same shipped file always gets the same copy (Edit... again reopens it)."""
    folder = folder or TRANSLATIONS_DIR
    path = folder / f"{tfmt.GAME_TITLES[item.game]} - {item.path.stem} (own copy).txt"
    if path.exists() and read_info(path, item.game) is None:      # something else has that name: never touch it
        path = folder / free_name(path.name, taken_names(folder))
    return path


def export_file(source: Path, destination: Path) -> Path:
    shutil.copyfile(source, destination)
    return destination


# --------------------------------------------------------------------------- deleting (to the Recycle Bin)

FO_DELETE = 0x0003
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040                # to the Recycle Bin, never a hard delete
FOF_NOERRORUI = 0x0400
FOF_WANTNUKEWARNING = 0x4000          # Windows asks before a file that cannot go to the Recycle Bin is removed
RECYCLE_FLAGS = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING


def _shfileopstruct():
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        # shellapi.h packs it to 1 byte on 32-bit Windows and 8 on 64-bit.
        _pack_ = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                    ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    return SHFILEOPSTRUCTW


class RecycleBinUnavailable(OSError):
    """The drive has no Recycle Bin: nothing was sent (Windows would otherwise delete the files for good)."""


# Drives already seen to have a Recycle Bin in this run (fixed drives only: a removable or network drive can be
# swapped under the same letter, so it is asked again every time). SHQueryRecycleBinW adds up the whole Recycle Bin,
# so it takes a noticeable time (the Virtual Villagers patcher's Delete Player Slot asked it once PER FILE: minutes
# for a large slot; its PR #876). Here: once per drive per call, and a fixed drive once per run.
_recycle_bin_roots: set[str] = set()
_recycle_bin_lock = threading.Lock()         # one question at a time: a check already asking is waited for
DRIVE_FIXED = 3


def _drive_is_fixed(root: str) -> bool:
    import ctypes
    try:
        return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == DRIVE_FIXED
    except (AttributeError, OSError):
        return False


def _drive_root(path) -> str:
    return (os.path.splitdrive(str(path))[0] + "\\").casefold()


def _query_function():
    """SHQueryRecycleBinW, typed, and the structure it fills."""
    import ctypes
    from ctypes import wintypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]

    query = ctypes.WinDLL("shell32").SHQueryRecycleBinW
    query.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(SHQUERYRBINFO)]
    query.restype = ctypes.c_long

    def ask(root: str) -> int:
        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
        return query(root, ctypes.byref(info))
    return ask


def check_recycle_bins(paths, query=None) -> None:
    """Raises RecycleBinUnavailable when the drive of any of ``paths`` has no Recycle Bin (SHQueryRecycleBinW
    fails): each drive asked once, a fixed drive once per run. ``query`` (root -> HRESULT) is for tests."""
    with _recycle_bin_lock:
        for root in dict.fromkeys(_drive_root(path) for path in paths):
            if root in _recycle_bin_roots:
                continue
            if query is None:
                query = _query_function()
            result = query(root)
            if result != 0:
                raise RecycleBinUnavailable(
                    f"The drive {root.upper()} has no Recycle Bin (Windows error 0x{result & 0xFFFFFFFF:08X}), so "
                    "nothing was sent: it would have been deleted for good.")
            if _drive_is_fixed(root):
                _recycle_bin_roots.add(root)


def prepare_recycle_bin(path, query=None) -> threading.Thread | None:
    """Ask, off the main thread, whether the drive of ``path`` has a Recycle Bin, so the question is already answered
    when the files are sent (Delete Player Slot asks it while the player reads the list). Only reads; a drive with
    no Recycle Bin is still refused when the files are sent."""
    if os.name != "nt" or _drive_root(path) in _recycle_bin_roots:
        return None

    def ask() -> None:
        try:
            check_recycle_bins([path], query)
        except OSError:
            pass                                 # asked again, and refused, when the files are sent

    thread = threading.Thread(target=ask, name="Recycle Bin check", daemon=True)
    thread.start()
    return thread


def recycle(paths: list[Path], operation=None, query=None) -> None:
    """Send files (or whole folders) to the Windows Recycle Bin, every path in ONE SHFileOperationW call (FO_DELETE
    with FOF_ALLOWUNDO): the player can restore them from there. Raises OSError, before anything is touched, when a
    path is missing or its drive has no Recycle Bin (check_recycle_bins: Windows would otherwise delete for good),
    and when Windows reports a failure or the operation was cancelled. `operation` is SHFileOperationW and `query`
    the drive question (tests pass stand-ins; with a stand-in `operation` and no `query`, no drive is asked)."""
    import ctypes

    paths = [Path(p).resolve() for p in paths]
    if not paths:
        return
    # Windows' shell takes no path of 260 characters or more (no \\?\ form): refused here, before anything is
    # touched, so such a file is never deleted for good or left half-moved; it stays where it is.
    too_long = [p.name for p in paths if vf2_long_paths.too_long(p)]
    if too_long:
        raise OSError("The Recycle Bin cannot take a path of 260 characters or more, so nothing was moved: "
                      + ", ".join(too_long))
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        raise OSError("Not found: " + ", ".join(missing))
    if operation is None or query is not None:
        check_recycle_bins(paths, query)
    if operation is None:
        shell32 = ctypes.WinDLL("shell32")
        operation = shell32.SHFileOperationW
        operation.argtypes = [ctypes.c_void_p]
        operation.restype = ctypes.c_int
    names = ctypes.create_unicode_buffer("\0".join(str(p) for p in paths) + "\0\0")   # double-null terminated
    op = _shfileopstruct()()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.addressof(names)
    op.pTo = None
    op.fFlags = RECYCLE_FLAGS
    result = operation(ctypes.byref(op))
    if result != 0:
        raise OSError(f"Windows could not move the files to the Recycle Bin (error {result:#x}).")
    if op.fAnyOperationsAborted:
        raise OSError("Moving the files to the Recycle Bin was cancelled.")
    left = [p.name for p in paths if p.exists()]
    if left:
        raise OSError("Windows did not move these to the Recycle Bin: " + ", ".join(left))


# --------------------------------------------------------------------------- the choice


def load_choices(path: Path | None = None) -> dict[str, str]:
    """game -> the chosen file (a path relative to the translations folder), "" for English."""
    try:
        data = json.loads((path or CHOICE_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {g: str(data.get(g, "")) for g in GAME_IDS if isinstance(data, dict)}


def save_choices(choices: dict[str, str], path: Path | None = None) -> None:
    (path or CHOICE_PATH).write_text(json.dumps({g: choices.get(g, "") for g in GAME_IDS}, indent=2) + "\n",
                                     encoding="utf-8")


def chosen_path(game: str, choices: dict[str, str] | None = None, folder: Path | None = None) -> Path | None:
    name = (choices if choices is not None else load_choices()).get(game, "")
    if not name:
        return None
    path = (folder or TRANSLATIONS_DIR) / name
    return path if path.is_file() else None


def patcher_text(game: str, choices: dict[str, str] | None = None, folder: Path | None = None):
    """The patcher window's own words in the translation chosen in the Translations window: a function
    text(name, english) -> the translation of the `patch/<name>` line with that English, else the English (no choice,
    an unreadable or unusable file, an untranslated line or one whose English has changed since). The file is read once, here."""
    words: dict[str, str] = {}
    path = chosen_path(game, choices, folder)
    if path is not None:
        try:
            if path.stat().st_size <= MAX_FILE:
                parsed = tfmt.parse_bytes(path.read_bytes(), game)
                words = {} if parsed.fatal else parsed.translations()
        except (OSError, ValueError):
            words = {}

    def text(name: str, english: str) -> str:
        try:
            return words.get(tfmt.make_key("patch", name, english)) or english
        except ValueError:          # a name no key can have
            return english
    return text


# --------------------------------------------------------------------------- the game's words in the patcher's windows
#
# A patcher window that draws the game's own words as the game shows them (the Upscaling tab's preview of the Details
# screen, src/vf2_picture_preview.py) shows them in the translation chosen in the Translations window: game_line(id,
# english), a `strings/<id>` line found by the game line's id, NEVER by its English. The same English is several game
# lines, and a translation may word them differently ("Store" is "Magasin" on one screen and "Boutique" on another).
# The rules are vf2tr_b200.dll's for a game line (runtime/native/b200tr/b200tr.c), so the window shows what the game
# will: a line whose English column no longer matches its key, one with a mistake (vf2_translation_format's errors),
# one the game never translates (the decimal point) and one longer than its space (vf2_translation_strings.room) stay
# English. Only for what a window shows: logs and files stay in English. The file is read again only when it changes.

_GAME_FILES: dict = {}
_GAME_FILES_LOCK = threading.Lock()


@dataclass(frozen=True)
class GameLine:
    """A game line as a patcher window shows it: `shown` (the translation, or the English) and, when it is the
    English, `why`."""
    string_id: int
    english: str
    shown: str
    why: str = ""

    @property
    def translated(self) -> bool:
        return not self.why


def _only_lines(text: str, ids: frozenset = frozenset(), prefix: str = "") -> str:
    """The file's text with only its header, its information rows and the rows of the lines `ids` (base keys), or
    whose key starts with `prefix` (the patcher's own windows' "patch/window.", vf2_window_text): the same file to
    vf2_translation_format for those lines (every check it makes on a row is of that row, or of rows with the same
    key), read in milliseconds instead of seconds."""
    if text.startswith("\ufeff"):
        text = text[1:]
    keep, header = [], False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line.strip() or line.startswith("#"):
            continue
        if not header:
            keep.append(line)
            header = True
            continue
        key = line.split("\t", 1)[0].strip().strip('"').strip()
        if key.startswith(("@", "\uFF20")) or tfmt.base_key(key) in ids or (prefix and key.startswith(prefix)):
            keep.append(line)
    return "\n".join(keep) + "\n"


def _game_file(path: Path, game: str, ids=()):
    """(the translation file with the rows of the game lines `ids` (string ids), "") or (None, why it cannot be
    used); cached until the file changes."""
    ids = frozenset(f"strings/{int(i)}" for i in ids)
    try:
        stat = path.stat()
    except OSError as exc:
        return None, f"{path.name} cannot be read ({exc.strerror or exc})"
    stamp = (str(path), stat.st_mtime_ns, stat.st_size)
    with _GAME_FILES_LOCK:
        cached = _GAME_FILES.get((game, ids))
        if cached is not None and cached[0] == stamp:
            return cached[1], cached[2]
    parsed, why = None, ""
    if stat.st_size > MAX_FILE:
        why = f"{path.name} is larger than {MAX_FILE // (1024 * 1024)} MB"
    else:
        try:
            parsed = tfmt.parse_text(_only_lines(tfmt.decode_bytes(path.read_bytes()), ids), game)
        except OSError as exc:
            why = f"{path.name} cannot be read ({exc.strerror or exc})"
        except tfmt.TranslationError as exc:
            why = f"{path.name} cannot be used: {exc}"
        else:
            if parsed.fatal:
                parsed, why = None, f"{path.name} cannot be used: {parsed.fatal}"
    with _GAME_FILES_LOCK:
        if len(_GAME_FILES) > 16:
            _GAME_FILES.clear()
        _GAME_FILES[(game, ids)] = (stamp, parsed, why)
    return parsed, why


def game_language(game: str, choices: dict[str, str] | None = None, folder: Path | None = None) -> tuple[str, str]:
    """(the chosen translation's language, how its file is remembered), or ("", "") for English (none chosen, or a
    file that cannot be used)."""
    path = chosen_path(game, choices, folder)
    if path is None:
        return "", ""
    parsed, _why = _game_file(path, game)
    if parsed is None:
        return "", ""
    return parsed.language.strip() or parsed.code.strip() or path.name, relative_name(path, folder)


def game_lines(lines, game: str = "vf2", choices: dict[str, str] | None = None,
               folder: Path | None = None) -> list[GameLine]:
    """Each (string id, English) of `lines` as a patcher window shows it, in the translation chosen for `game`
    (one file read for them all)."""
    import vf2_translation_strings as strings
    lines = [(int(i), str(e)) for i, e in lines]
    path = chosen_path(game, choices, folder)
    if path is None:
        name = (choices if choices is not None else load_choices()).get(game, "")
        why = f"the chosen translation {name} is not in the translations folder" if name else "English is chosen"
        return [GameLine(i, e, e, why) for i, e in lines]
    parsed, why = _game_file(path, game, [i for i, _e in lines])
    if parsed is None:
        return [GameLine(i, e, e, why) for i, e in lines]
    by_id: dict[str, list] = {}
    for row in parsed.rows:
        parts = tfmt.split_key(row.key)
        if parts is not None and parts[0] == "strings":
            by_id.setdefault(parts[1], []).append(row)
    errors = {(p.line, p.key): p.message for p in parsed.problems if p.severity == "error" and p.key}
    never = strings.limits().get("never", {})
    out = []
    for string_id, english in lines:
        key = tfmt.make_key("strings", str(string_id), english)
        rows = by_id.get(str(string_id), [])
        row = next((r for r in rows if r.key == key), None)
        room = strings.room(string_id, english)
        if str(string_id) in never:
            why = "the game never translates this line"
        elif row is None:
            why = ("the file's English for this line is different (made for another version of the game)" if rows
                   else "the file does not have this line")
        elif not row.translation:
            why = "not translated in the file"
        elif (row.line, key) in errors:
            why = f"its translation has a mistake ({errors[(row.line, key)]})"
        elif len(row.translation.encode("utf-8")) > room:
            why = f"too long for its space ({len(row.translation.encode('utf-8'))} bytes, at most {room})"
        else:
            out.append(GameLine(string_id, english, row.translation))
            continue
        out.append(GameLine(string_id, english, english, why))
    return out


def game_line(string_id: int, english: str, game: str = "vf2", choices: dict[str, str] | None = None,
              folder: Path | None = None) -> GameLine:
    """The game line `string_id` (whose English is `english`) as a patcher window shows it (game_lines)."""
    return game_lines([(string_id, english)], game, choices, folder)[0]


def game_text(string_id: int, english: str, game: str = "vf2", choices: dict[str, str] | None = None,
              folder: Path | None = None) -> str:
    """The game line `string_id` in the translation chosen in the Translations window, else `english`."""
    return game_line(string_id, english, game, choices, folder).shown


def relative_name(path: Path, folder: Path | None = None) -> str:
    """How a choice is remembered: its source and name together, never the bare name. "vf1/fr.tsv" (came
    with the patcher or from GitHub) and "Virtual Families - Français.txt" (the player's own) can never be
    confused; a file outside the folder is remembered by its full path."""
    folder = folder or TRANSLATIONS_DIR
    try:
        return path.resolve().relative_to(folder.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _refresh_save_folder_notice(game_copy: Path) -> None:
    """The copy's Save Folder choice (when it has one) carries the companion's start notice in the copy's language."""
    import vf2_save_folder
    vf2_save_folder.refresh_notice(game_copy)


def write_choice(game_copy: Path, game: str, translation: Path | None, language: str = "") -> bool:
    """Tell one copy of the game which translation to use (None: English). Returns False when the
    copy has no vf2tr_b200.dll (patched without the Translations setting) or cannot be written."""
    dll_folder = Path(game_copy) / DLL_FOLDERS[game]
    if not (dll_folder / DLL_NAME).is_file():
        return False
    try:
        ini = dll_folder / INI_NAME
        copy = dll_folder / COPY_NAME
        if translation is None:
            for path in (ini, copy):
                if path.exists():
                    path.unlink()
            _refresh_save_folder_notice(game_copy)
            return True
        text = ("; Written by the Virtual Families 2 patcher's Translations window. vf2tr_b200.dll reads\r\n"
                "; it when the game starts. Change it there (Tools tab, Translations...).\r\n"
                f"language={language}\r\nfile={Path(translation).resolve()}\r\n")
        ini.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        shutil.copyfile(translation, copy)
        _refresh_save_folder_notice(game_copy)
        return True
    except OSError:
        return False


def write_choice_into(game_copy: Path, game: str) -> bool:
    """At patch time: the new copy uses the language chosen for this game (if any)."""
    path = chosen_path(game)
    info = read_info(path, game) if path is not None else None
    return write_choice(game_copy, game, path if info else None, info.language if info else "")


def game_copies(game: str, folders) -> list[Path]:
    """The modded copies of the game the patcher knows of (the given folders and the folders beside
    them) that have vf2tr_b200.dll."""
    title = tfmt.GAME_TITLES[game]
    seen: list[Path] = []
    candidates: list[Path] = []
    for folder in folders:
        if not folder or not str(folder).strip():
            continue
        folder = Path(str(folder).strip().strip('"'))
        candidates.append(folder)
        for parent in (folder, folder.parent):
            for name in (f"{title} - Modded",):
                candidates.append(parent / name)
    for folder in candidates:
        try:
            if (folder / DLL_FOLDERS[game] / DLL_NAME).is_file() and folder.resolve() not in seen:
                seen.append(folder.resolve())
        except OSError:
            continue
    return seen


def apply_choice(game: str, translation: Path | None, folders, choices_path: Path | None = None,
                 translations_folder: Path | None = None) -> list[Path]:
    """Choose a translation for a game (None: English (original)): remember it and write it into
    every known copy. Returns the copies written."""
    choices = load_choices(choices_path)
    choices[game] = relative_name(translation, translations_folder) if translation is not None else ""
    save_choices(choices, choices_path)
    language = ""
    if translation is not None:
        info = read_info(translation, game)
        language = info.language if info else ""
    return [copy for copy in game_copies(game, folders) if write_choice(copy, game, translation, language)]


# --------------------------------------------------------------------------- sharing


def check_credit_name(name: str) -> str:
    """The credit name to use, or raise TranslationProblem. Required, typed by the player."""
    name = tfmt.normalise_credit(name or "")
    if not name:
        raise TranslationProblem("Please type the name you want in the credits (it is required).")
    if tfmt.contains_email(name) or "@" in name or "＠" in name:
        raise TranslationProblem("The credit name looks like an email address. " + tfmt.EMAIL_MESSAGE)
    if len(name) > CREDIT_MAX:
        raise TranslationProblem(f"Please keep the credit name to {CREDIT_MAX} letters.")
    return name


def upload_url() -> str:
    """GitHub's page for adding a file to the public translations/ folder (Add file > Upload files; a pull request is
    opened for the player). Nothing personal goes in the address."""
    return UPLOAD_URL


def shared_name(code: str, credit: str, existing=()) -> str:
    """The name a shared translation gets in the public folder, never over anyone's file
    (vf2_translation_format.shared_file_name). With no list of what is there, the credit is part of the name."""
    names = set(existing) or {tfmt.file_name(code)}
    return tfmt.shared_file_name(code, credit, names)


def set_credit(path: Path, name: str) -> None:
    """Write the credit name into a translation's @translator row (the file stays as it is otherwise)."""
    name = check_credit_name(name)
    parsed = tfmt.parse_bytes(path.read_bytes())
    if parsed.fatal:
        raise TranslationProblem("This file cannot be used: " + parsed.fatal)
    parsed.set_info("@translator", "", name)
    path.write_bytes(tfmt.to_bytes(parsed))
