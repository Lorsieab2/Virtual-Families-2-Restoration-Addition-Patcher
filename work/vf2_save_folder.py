"""Custom Save Folder: the one Python answer to "where does this copy of Virtual Families 2 keep its saves".

The owner (2026-12-11, all patchers): "Custom Save Folder Location for each of the games or all of them. The default
location = Documents\\LDW\\(Game Name) but I would like players to have the ability to select their own locations."

The owner's answers (2026-12-11, relayed by the Virtual Villagers chat, the leader):
  * the player picks a folder, and the game makes its usual LDW\\<game name> folders INSIDE it: pick D:\\My Saves and
    the saves go to D:\\My Saves\\LDW\\<game name>. Only the "Documents" part changes;
  * each patched copy keeps its own choice; with nothing picked it is the stock Documents;
  * a missing folder is made again when the game starts, like the stock game; one that cannot be made means the stock
    Documents. The patcher warns when a folder that cannot be made or written is picked;
  * the game's name is the exe's file name cut at its FIRST dot;
  * OneDrive folders are fine, with a one-line note that syncing can briefly lock save files;
  * existing saves are never moved or deleted automatically; the patcher offers (Yes / No) to COPY them, checks every
    copied file, never writes over a file already there, and logs what it copied;
  * one resolver per side: this module, and runtime/native/common/save_folder.h. Every tool that finds saves goes
    through them. Changing the folder rewrites only the copy's small choice file.

This is the Virtual Families 1 patcher's patcher/vf1_save_folder.py with this game's names: the same functions, the
same choice file format (the Virtual Villagers patcher's), the same checks, copy and log.

THE CHOICE FILE: "<copy>\\Virtual Families 2 Patcher Files\\Save Folder.txt", UTF-8, key=value lines, ';' lines are
comments:

    ; Virtual Families 2 Restoration/Addition Patcher: this copy's save folder. Change it in the patcher.
    version=1
    folder=D:\\My Saves\\LDW\\Virtual Families 2 - Modded B212

``folder`` is the fully resolved save folder (the picked folder + \\LDW\\ + the game's name); empty means the default.
vf2savefolder_b200.dll (runtime/native/b200savefolder), which every patched game loads first of all its companion
DLLs, reads it once when the game starts. The patcher writes a default one with every patch and keeps the player's
choice when the copy is patched again.

Every change this module makes (a choice written, saves copied) is logged in "Save Folder Log.txt" in the patcher data
folder of the save folder it concerns (``<save folder>\\Virtual Families 2 Patcher Data``).
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

PATCHER_FOLDER = "Virtual Families 2 Patcher Files"
CHOICE_FILE = "Save Folder.txt"
CHOICE_VERSION = "1"
CHOICE_COMMENT = "; Virtual Families 2 Restoration/Addition Patcher: this copy's save folder. Change it in the patcher."
LDW = "LDW"
PATCHER_DATA = "Virtual Families 2 Patcher Data"
LOG_FILE = "Save Folder Log.txt"
# The patcher's own settings file (offline_vf2_patcher_gui.LOCAL_SETTINGS_FILE, every other key of which is kept):
# which copies have a picked folder, so every tool lists their saves even when another copy is chosen on the Patch tab.
REGISTRY_PATH = Path(__file__).resolve().with_name("patcher_local_settings.json")
REGISTRY_KEY = "save_folder_copies"
# The game's buffer for the folder and the longest name it adds under it ("\\LDW\\<name>\\" and a file).
GAME_PATH_LIMIT = 260
GAME_FILE_ROOM = 40
DEFAULT_LABEL = "Documents (the default)"

ONEDRIVE_NOTE = "Cloud folders such as OneDrive are fine; syncing can briefly lock a save file."


class SaveFolderError(RuntimeError):
    pass


# --------------------------------------------------------------------------- the game's name and Documents


def exe_stem(exe_name: str) -> str:
    """The game's name for its save folder: the exe's file name cut at its FIRST dot (the game's MakePath)."""
    name = Path(str(exe_name)).name
    return name.split(".", 1)[0]


def documents_folder() -> Path | None:
    """The Documents folder as Windows resolves it (it follows OneDrive and other redirection), or None.

    SHGetKnownFolderPath(FOLDERID_Documents); no home-relative guess, which would only make a tool report "no saves
    found" for a player whose saves are elsewhere."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        folder_id = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                         (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE,
                                                 ctypes.POINTER(ctypes.c_wchar_p)]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole32.CoTaskMemFree.restype = None
        result = ctypes.c_wchar_p()
        status = shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(result))
        try:
            if status == 0 and result.value:
                return Path(result.value)
        finally:
            ole32.CoTaskMemFree(ctypes.cast(result, ctypes.c_void_p))
    except (OSError, AttributeError):
        pass
    return None


# --------------------------------------------------------------------------- the choice file


def choice_path(game_dir: Path) -> Path:
    return Path(game_dir) / PATCHER_FOLDER / CHOICE_FILE


def choice_text(folder: Path | None) -> str:
    return f"{CHOICE_COMMENT}\nversion={CHOICE_VERSION}\nfolder={'' if folder is None else str(folder)}\n"


def parse_choice(data: bytes) -> Path | None:
    """The ``folder`` a choice file names, or None (the default) for an empty one, another version, or anything not
    understood: exactly what vf2savefolder_b200.dll does with it."""
    text = data.decode("utf-8", errors="strict") if data else ""
    if text.startswith("\ufeff"):
        text = text[1:]
    version = None
    folder = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(";") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if key.casefold() == "version":
            version = value
        elif key.casefold() == "folder":
            folder = value or None
    if version != CHOICE_VERSION or not folder:
        return None
    path = Path(folder)
    if not path.is_absolute() or len(path.parts) < 3 or path.parent.name.casefold() != LDW.casefold():
        return None
    return path


def read_choice(game_dir: Path) -> Path | None:
    """The save folder this copy's choice file names (``<picked>\\LDW\\<name>``), or None for the default."""
    try:
        return parse_choice(choice_path(game_dir).read_bytes())
    except (OSError, UnicodeDecodeError):
        return None


def picked_folder(game_dir: Path) -> Path | None:
    """The folder the player picked for this copy (the one that holds LDW), or None for the default (Documents)."""
    folder = read_choice(game_dir)
    return None if folder is None else folder.parent.parent


def resolved_folder(picked: Path | None, exe_name: str) -> Path | None:
    """What a choice file holds for ``picked``: ``<picked>\\LDW\\<the game's name>``, or None for the default."""
    return None if picked is None else Path(picked) / LDW / exe_stem(exe_name)


# --------------------------------------------------------------------------- where a copy saves


def save_root(game_dir: Path | None, documents: Path | None = None) -> Path | None:
    """The folder that holds this copy's LDW folder: its picked folder, else Documents (None if unknown)."""
    picked = picked_folder(game_dir) if game_dir is not None else None
    if picked is not None:
        return picked
    return documents if documents is not None else documents_folder()


def save_folder_for(exe: Path, documents: Path | None = None) -> Path | None:
    """Where the game at ``exe`` saves: ``<its picked folder, or Documents>\\LDW\\<its name cut at the first dot>``."""
    exe = Path(exe)
    name = exe_stem(exe.name)
    if not name:
        return None
    root = save_root(exe.parent, documents)
    return None if root is None else root / LDW / name


def default_save_folder(exe_name: str, documents: Path | None = None) -> Path | None:
    documents = documents if documents is not None else documents_folder()
    name = exe_stem(exe_name)
    return None if documents is None or not name else documents / LDW / name


# --------------------------------------------------------------------------- every copy's picked folder


def _load_registry(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or REGISTRY_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def known_copies(path: Path | None = None) -> list[Path]:
    """Every patched copy a folder was ever picked for in this patcher (their game folders)."""
    copies = _load_registry(path).get(REGISTRY_KEY)
    return [Path(c) for c in copies if isinstance(c, str) and c] if isinstance(copies, list) else []


def remember_copy(game_dir: Path, path: Path | None = None) -> None:
    path = path or REGISTRY_PATH
    data = _load_registry(path)
    copies = [c for c in data.get(REGISTRY_KEY, []) if isinstance(c, str)]
    key = str(Path(game_dir))
    if key.casefold() not in {c.casefold() for c in copies}:
        copies.append(key)
    data[REGISTRY_KEY] = copies
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_roots(documents: Path | None, game_dirs: tuple[Path, ...] | list[Path] = (),
               registry: Path | None = None) -> list[Path]:
    """Every folder that holds an LDW folder of this game's copies: Documents first, then each copy's picked folder
    (``game_dirs`` and every copy a folder was picked for), without repeats."""
    roots: list[Path] = []
    seen: set[str] = set()

    def add(root: Path | None) -> None:
        if root is None:
            return
        key = os.path.normcase(os.path.normpath(str(root)))
        if key not in seen:
            seen.add(key)
            roots.append(Path(root))

    add(documents)
    for game_dir in [*game_dirs, *known_copies(registry)]:
        if game_dir:
            add(picked_folder(Path(game_dir)))
    return roots


def folder_label(folder: Path, folders: list[Path]) -> str:
    """A save folder's name in a list; with the folder it is in when another listed folder has the same name."""
    same = [f for f in folders if f.name.casefold() == folder.name.casefold()]
    return folder.name if len(same) <= 1 else f"{folder.name} ({folder.parent.parent})"


# --------------------------------------------------------------------------- checking a picked folder


@dataclass
class FolderCheck:
    problems: list[str] = field(default_factory=list)     # the folder cannot be used: nothing is saved
    notes: list[str] = field(default_factory=list)        # it can, with something to know


def _ansi_exact(text: str) -> bool:
    if sys.platform != "win32":
        return text.isascii()
    kernel32 = ctypes.windll.kernel32
    used = ctypes.c_int(0)
    size = kernel32.WideCharToMultiByte(0, 0x400, ctypes.c_wchar_p(text), -1, None, 0, None, ctypes.byref(used))
    return size > 0 and not used.value


def _short_name(path: Path) -> str | None:
    if sys.platform != "win32":
        return None
    buffer = ctypes.create_unicode_buffer(GAME_PATH_LIMIT)
    n = ctypes.windll.kernel32.GetShortPathNameW(ctypes.c_wchar_p(str(path)), buffer, GAME_PATH_LIMIT)
    return buffer.value if 0 < n < GAME_PATH_LIMIT else None


def _is_onedrive(path: Path) -> bool:
    text = os.path.normcase(str(path))
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        base = os.environ.get(name)
        if base and text.startswith(os.path.normcase(os.path.normpath(base))):
            return True
    return "onedrive" in text


def check_folder(picked: Path, exe_name: str, game_dirs: tuple[Path, ...] | list[Path] = (),
                 make: bool = True) -> FolderCheck:
    """Whether the game can keep its saves in ``picked`` (``<picked>\\LDW\\<name>``). The folder is made when
    missing (``make``) and a probe file is written, read back and deleted in it; nothing else is written."""
    check = FolderCheck()
    picked = Path(picked)
    if not picked.is_absolute():
        check.problems.append("Choose a whole folder path, such as D:\\My Saves.")
        return check
    for game_dir in game_dirs:
        try:
            if game_dir and picked.resolve().is_relative_to(Path(game_dir).resolve()):
                check.problems.append("The folder is inside the game's own folder, which patching replaces. "
                                      "Choose a folder outside it.")
                return check
        except (OSError, ValueError):
            pass
    if picked.parent.name.casefold() == LDW.casefold() or picked.name.casefold() == LDW.casefold():
        check.problems.append("Choose the folder that should hold the LDW folder, not a folder inside LDW: the game "
                              "makes LDW\\<game name> in it by itself.")
        return check
    try:
        if not picked.is_dir():
            if not make:
                check.problems.append(f"{picked} does not exist.")
                return check
            picked.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        check.problems.append(f"{picked} can't be created ({exc.strerror or exc}).")
        return check
    probe = picked / f".vf2 save folder check {uuid.uuid4().hex}.tmp"
    try:
        probe.write_bytes(b"VF2")
        if probe.read_bytes() != b"VF2":
            raise OSError("what was written could not be read back")
    except OSError as exc:
        check.problems.append(f"{picked} can't be written to ({getattr(exc, 'strerror', None) or exc}).")
        return check
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    game_name = str(picked)
    if not _ansi_exact(game_name):
        short = _short_name(picked)
        if short is None or not _ansi_exact(short):
            check.problems.append("The game can't use this folder: its name has letters your Windows language "
                                  "setting can't hand to the game, and Windows has no short name for it. "
                                  "Choose a folder whose name uses only your language's letters.")
            return check
        game_name = short
    room = GAME_PATH_LIMIT - (len(game_name) + len(LDW) + 2 + len(exe_stem(exe_name)) + GAME_FILE_ROOM)
    if room < 0:
        check.problems.append(f"The folder's path is too long for the game. Choose one at least {-room} "
                              "character(s) shorter.")
        return check
    if picked.anchor and picked == Path(picked.anchor):
        check.notes.append("This is the top of a drive: the LDW folder is made right at the top of it.")
    if _is_onedrive(picked):
        check.notes.append(ONEDRIVE_NOTE)
    return check


# --------------------------------------------------------------------------- the log


def log_line(save_folder: Path, text: str, now: datetime | None = None) -> None:
    """One line in "Save Folder Log.txt" in ``save_folder``'s patcher data folder (made when missing)."""
    when = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    folder = Path(save_folder) / PATCHER_DATA
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / LOG_FILE, "a", encoding="utf-8", newline="\r\n") as log:
        log.write(f"[{when}] {text}\n")


# --------------------------------------------------------------------------- writing a copy's choice


def write_choice(game_dir: Path, exe_name: str, picked: Path | None, registry: Path | None = None,
                 now: datetime | None = None, documents: Path | None = None) -> Path:
    """This copy's choice file, rewritten (nothing else of the copy is touched): ``picked`` (None = Documents).
    Logged in the new save folder; the copy is remembered so every tool lists its saves. Returns the file."""
    game_dir = Path(game_dir)
    old = picked_folder(game_dir)
    target = choice_path(game_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
    temp.write_text(choice_text(resolved_folder(picked, exe_name)), encoding="utf-8", newline="\r\n")
    os.replace(temp, target)
    if picked is not None:
        remember_copy(game_dir, registry)
    new_folder = save_folder_for(game_dir / exe_name, documents)
    if new_folder is not None:
        with _quiet():
            log_line(new_folder, f"Save folder of {game_dir / exe_name} set to "
                                 f"{DEFAULT_LABEL if picked is None else picked} "
                                 f"(was {DEFAULT_LABEL if old is None else old}). "
                                 f"The game saves in {new_folder}.", now)
    return target


class _quiet:
    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        return kind is not None and issubclass(kind, OSError)


# --------------------------------------------------------------------------- copying saves to a new folder


@dataclass
class CopyReport:
    source: Path
    target: Path
    copied: list[Path] = field(default_factory=list)       # relative paths, copied and checked
    skipped: list[Path] = field(default_factory=list)      # already in the target: left as they were
    failed: list[tuple[Path, str]] = field(default_factory=list)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def has_saves(folder: Path) -> bool:
    try:
        return any(p.is_file() for p in Path(folder).rglob("*"))
    except OSError:
        return False


def copy_saves(source: Path, target: Path, now: datetime | None = None) -> CopyReport:
    """Copy every file of ``source`` (a save folder) into ``target``, keeping the folders under it. The originals are
    never changed; a file already in ``target`` is never written over (it is listed as skipped); each copy is checked
    against its original (size and SHA-256) and removed again if it does not match. Logged in ``target``."""
    source, target = Path(source), Path(target)
    report = CopyReport(source, target)
    if os.path.normcase(os.path.normpath(str(source))) == os.path.normcase(os.path.normpath(str(target))):
        return report
    files = sorted((p for p in source.rglob("*") if p.is_file() and not p.is_symlink()),
                   key=lambda p: str(p).casefold())
    own_log = Path(PATCHER_DATA) / LOG_FILE      # each save folder keeps its own log of these changes
    for path in files:
        relative = path.relative_to(source)
        if relative == own_log:
            continue
        to = target / relative
        if to.exists():
            report.skipped.append(relative)
            continue
        made = False
        try:
            to.parent.mkdir(parents=True, exist_ok=True)
            size, digest = path.stat().st_size, _sha256(path)
            with open(path, "rb") as src, open(to, "xb") as dst:
                made = True
                shutil.copyfileobj(src, dst, 1 << 20)
            shutil.copystat(path, to)
            if to.stat().st_size != size or _sha256(to) != digest:
                raise OSError("the copy did not match the original")
            report.copied.append(relative)
        except FileExistsError:
            report.skipped.append(relative)
        except OSError as exc:
            if made:                          # only a file this copy made itself is taken out again
                with _quiet():
                    to.unlink()
            report.failed.append((relative, getattr(exc, "strerror", None) or str(exc)))
    with _quiet():
        log_line(target, f"Copied {len(report.copied)} file(s) from {source} to {target} (each checked: size and "
                         f"SHA-256; the originals are unchanged); {len(report.skipped)} already here, left as they "
                         f"were; {len(report.failed)} could not be copied.", now)
        for relative in report.copied:
            log_line(target, f"  copied: {relative}", now)
        for relative in report.skipped:
            log_line(target, f"  already here, not copied: {relative}", now)
        for relative, why in report.failed:
            log_line(target, f"  not copied: {relative} ({why})", now)
    return report
