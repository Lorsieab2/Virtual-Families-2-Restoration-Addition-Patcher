"""Extended-length paths (the \\\\?\\ form) for every file operation of the patcher and its save tools.

Ported from the Virtual Villagers Fun Patcher (src/vv_long_paths.py). Windows refuses a path of 260 characters or
more (MAX_PATH) unless long paths are turned on for the whole machine (LongPathsEnabled), which most players' machines
do not. The patcher's own folders can pass it (the unzipped patcher deep under OneDrive\\Desktop, a backup's
"files\\..." copy), and so can a save folder: a save root picked deep (Save Folder), a slot's logs and trees, and
every file of a Back Up Saves backup, one "Backups\\Backup <date> (...)" folder deeper than the file it copies.

Every read, write, listing, copy, move and delete goes through long_path: Windows' extended-length form
("\\\\?\\C:\\...", "\\\\?\\UNC\\server\\share\\..." for a network path), which every file API takes at any length
whatever the setting. A path shorter than LONG_PATH_THRESHOLD comes back as it is, so a normal install behaves
exactly as before; `force` is for the root of a tree walk or delete, whose descendants can be long when the root is
not. Only the file-system call gets the prefix: a path shown to the player, written into a log or kept in a result
stays in its ordinary form (plain_path, shown_path), and iterdir / glob / rglob / resolve_path hand back ordinary
paths. Off Windows every path is returned as it is.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

# The extended-length form is used from this length on, well below MAX_PATH, so the names derived from a path
# (".vf2patch.tmp" beside a target, a backup's "files\..." copy, a parent folder for mkdir, whose own limit is 248)
# never reach the limit either.
LONG_PATH_THRESHOLD = 200
LONG_PREFIX = "\\\\?\\"
LONG_UNC_PREFIX = "\\\\?\\UNC\\"


def long_path(path: "str | os.PathLike[str]", *, force: bool = False) -> Path:
    """``path`` in Windows' extended-length form when it is long enough to need it (or always, with ``force``):
    made absolute first, \\\\?\\UNC\\ for a network path. Unchanged when already prefixed, when short, and off
    Windows. For the file-system call only, never a path shown or logged."""
    if os.name != "nt":
        return Path(path)
    text = os.fspath(path)
    if text.startswith(LONG_PREFIX):
        return Path(text)
    absolute = os.path.abspath(text)
    if not force and len(absolute) < LONG_PATH_THRESHOLD:
        return Path(path)
    if absolute.startswith("\\\\"):
        return Path(LONG_UNC_PREFIX + absolute[2:])
    return Path(LONG_PREFIX + absolute)


def plain_path(path: "str | os.PathLike[str]") -> Path:
    """``path`` without the extended-length prefix long_path adds, for messages and comparisons."""
    text = os.fspath(path)
    if text.startswith(LONG_UNC_PREFIX):
        return Path("\\\\" + text[len(LONG_UNC_PREFIX):])
    if text.startswith(LONG_PREFIX):
        return Path(text[len(LONG_PREFIX):])
    return Path(text)


def shown_path(value: object) -> str:
    """``value`` (a path, an error, or any text holding paths) as text without the \\\\?\\ prefix long_path adds.

    Also the prefix as repr() writes it, with its backslashes doubled, as an OSError's message quotes its path."""
    text = os.fspath(value) if isinstance(value, (str, os.PathLike)) else str(value)
    for prefix, plain in ((LONG_UNC_PREFIX.replace("\\", "\\\\"), "\\\\\\\\"), (LONG_PREFIX.replace("\\", "\\\\"), ""),
                          (LONG_UNC_PREFIX, "\\\\"), (LONG_PREFIX, "")):
        text = text.replace(prefix, plain)
    return text


def resolve_path(path: "str | os.PathLike[str]") -> Path:
    """Path(path).resolve() that also works past MAX_PATH, returned in the ordinary form."""
    return plain_path(long_path(Path(path)).resolve())


def iterdir(folder: "str | os.PathLike[str]") -> Iterator[Path]:
    """Path(folder).iterdir() at any length: each entry as an ordinary path under ``folder`` as given. The folder is
    listed at once, so a folder that cannot be listed raises its OSError here."""
    base = Path(folder)
    return iter([base / entry.name for entry in long_path(folder).iterdir()])


def glob(folder: "str | os.PathLike[str]", pattern: str) -> Iterator[Path]:
    """Path(folder).glob(pattern) at any length, each match as an ordinary path under ``folder`` as given."""
    base = Path(folder)
    root = long_path(folder, force=True)
    return iter([base / found.relative_to(root) for found in root.glob(pattern)])


def rglob(folder: "str | os.PathLike[str]", pattern: str) -> Iterator[Path]:
    """Path(folder).rglob(pattern) at any length, each match as an ordinary path under ``folder`` as given."""
    base = Path(folder)
    root = long_path(folder, force=True)
    return iter([base / found.relative_to(root) for found in root.rglob(pattern)])
