"""The copy of the game folder into the modded output folder (offline_vf2_patcher.prepare_output_dir, and the list
of files it will copy, planned_output_game_files) goes THROUGH a link inside the game folder, as the Virtual
Villagers patcher's copy does (src/vv_fun_patcher.py _refuse_looping_links and _copy_game_folder_direct; VV #1037):
a junction or symbolic link to a folder is copied as that folder's files, and a symbolic link to a file as the
file. Skipping a link would leave the modded copy silently missing the game's own files.

Only a link that would make the copy never end (to the game folder, a folder holding it, or inside a linked folder
to that folder or one holding it), a link to the modded output folder (the copy would read what it writes) and a
link to a place that is not there are refused, before anything is written: the output folder is not even emptied.
Each link followed gets its own Run Log line. Nothing is ever written into the game folder, or through a link into
the place it points to: the game folder, links and all, is byte for byte as it was.

The junctions are real (mklink /J, which needs no administrator rights), made only inside the test's own temporary
folder; a test skips when one cannot be made. Each is removed by itself (never recursively through it) before the
temporary folder is.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import offline_vf2_patcher as vp  # noqa: E402
import vf2_long_paths as lp  # noqa: E402


def write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def tree(root: Path) -> dict[str, object]:
    """Everything under ``root``, links followed (never into a loop: each place is listed once): each file's bytes,
    each folder (None) and each link with the place it points to, so a change anywhere is seen."""
    out: dict[str, object] = {}
    seen: set[str] = set()

    def visit(folder: Path, shown: str) -> None:
        real = os.path.normcase(os.path.realpath(folder))
        if real in seen:
            return
        seen.add(real)
        for entry in sorted(os.scandir(folder), key=lambda e: e.name):
            name = f"{shown}{entry.name}"
            if lp.is_link(entry):
                out[name + " ->"] = os.path.normcase(os.path.realpath(entry.path))
            if entry.is_dir():
                out[name + "/"] = None
                visit(Path(entry.path), name + "/")
            elif entry.is_file():
                out[name] = Path(entry.path).read_bytes()
    visit(root, "")
    return out


@unittest.skipUnless(os.name == "nt", "directory junctions are Windows'")
class GameFolderCopyTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # its long name: a runner's TEMP may be a short (8.3) one (C:\Users\RUNNER~1), and the Run Log names where a
        # link points with every name in full
        self.tmp = Path(os.path.realpath(temp.name))
        self.links: list[Path] = []
        self.addCleanup(self._remove_links)          # runs before the temporary folder is cleaned
        self.lines: list[str] = []
        self.args = argparse.Namespace(json=False, quiet=True, progress_callback=self.lines.append)

    def _remove_links(self) -> None:
        for link in reversed(self.links):
            if os.path.lexists(link):
                lp.unlink_link(link)                  # the link itself, never what it points to

    def junction(self, link: Path, target: Path) -> Path:
        link.parent.mkdir(parents=True, exist_ok=True)
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
        if made.returncode != 0 or not lp.is_link(link):
            self.skipTest(f"a junction could not be made here ({(made.stderr or made.stdout).strip()})")
        self.links.append(link)
        return link

    def game(self) -> Path:
        game = self.tmp / "Games" / "Virtual Families 2"
        write(game / "Virtual Families 2.exe", b"MZ game")
        write(game / "Images" / "picture.png", b"picture")
        return game

    def outside(self) -> Path:
        """A folder outside the game folder that a link points to."""
        place = self.tmp / "Outside"
        write(place / "secret.txt", b"not in the game folder")
        write(place / "deeper" / "more.txt", b"more")
        return place

    def finishes(self, work, seconds: float = 60.0):
        """Run ``work`` and fail (rather than hang the suite) if it loops."""
        done: dict = {}

        def run() -> None:
            try:
                done["result"] = work()
            except BaseException as exc:           # noqa: BLE001 -- re-raised below
                done["error"] = exc

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(seconds)
        self.assertFalse(thread.is_alive(), "the copy did not finish: it looped through a link")
        if "error" in done:
            raise done["error"]
        return done.get("result")

    def copy(self, game: Path, output: Path | None = None) -> Path:
        output = output or self.tmp / "VF2-B206-Modded"
        self.finishes(lambda: vp.prepare_output_dir(game, output, set(), self.args))
        return output

    def refused(self, game: Path, output: Path | None = None) -> str:
        output = output or self.tmp / "VF2-B206-Modded"
        existed = output.exists()
        with self.assertRaises(vp.PatchError) as caught:
            self.finishes(lambda: vp.prepare_output_dir(game, output, set(), self.args))
        if not existed:
            self.assertFalse(output.exists(), "nothing is written when the copy is refused")
        with self.assertRaises(vp.PatchError):
            self.finishes(lambda: vp.planned_output_game_files(game, output, {}, [], [], False))
        return str(caught.exception)

    # ------------------------------------------------------------------ copied through

    def test_a_junctioned_folder_is_copied_through_as_real_files(self) -> None:
        game = self.game()
        elsewhere = self.outside()
        link = self.junction(game / "Images" / "linked", elsewhere)
        before = tree(game)
        output = self.copy(game)
        self.assertEqual((output / "Images" / "linked" / "secret.txt").read_bytes(), b"not in the game folder")
        self.assertEqual((output / "Images" / "linked" / "deeper" / "more.txt").read_bytes(), b"more")
        self.assertFalse(lp.is_link(output / "Images" / "linked"))       # a real folder in the copy
        self.assertEqual((output / "Images" / "picture.png").read_bytes(), b"picture")
        self.assertEqual(tree(game), before, "nothing is written into the game folder or through its link")
        planned = vp.planned_output_game_files(game, self.tmp / "Other-Modded", {}, [], [], False)
        self.assertTrue({str(Path("Images/linked/secret.txt")), str(Path("Images/linked/deeper/more.txt"))} <= planned)
        followed = [line for line in self.lines if "is a link" in line]
        self.assertEqual(len(followed), 1, self.lines)
        self.assertIn(str(link), followed[0])
        self.assertIn(str(elsewhere), followed[0])
        self.assertIn("as real files, and nothing is written there", followed[0])

    def test_each_link_followed_gets_its_own_run_log_line(self) -> None:
        game = self.game()
        elsewhere = self.outside()
        first = self.junction(game / "Images" / "linked", elsewhere)
        second = self.junction(game / "Sounds", elsewhere / "deeper")
        write(self.tmp / "Inner" / "inner.txt", b"inner")
        nested = self.junction(elsewhere / "inner", self.tmp / "Inner")      # a link inside a linked folder
        output = self.copy(game)
        self.assertEqual((output / "Images" / "linked" / "inner" / "inner.txt").read_bytes(), b"inner")
        self.assertEqual((output / "Sounds" / "more.txt").read_bytes(), b"more")
        followed = [line for line in self.lines if "is a link" in line]
        self.assertEqual(len(followed), 3, self.lines)
        for link in (first, second, nested):
            self.assertTrue(any(str(link) in line for line in followed), (link, followed))

    def test_a_link_to_a_file_is_copied_as_the_file(self) -> None:
        game = self.game()
        target = write(self.tmp / "Outside" / "music.ogg", b"music")
        try:
            os.symlink(target, game / "music.ogg")
        except OSError as exc:
            self.skipTest(f"no symbolic link can be made here without the privilege: {exc}")
        self.links.append(game / "music.ogg")
        before = tree(game)
        output = self.copy(game)
        self.assertEqual((output / "music.ogg").read_bytes(), b"music")
        self.assertFalse(lp.is_link(output / "music.ogg"))
        self.assertEqual(tree(game), before)
        self.assertTrue(any(str(game / "music.ogg") in line for line in self.lines), self.lines)

    # ------------------------------------------------------------------ refused, before anything is written

    def test_a_junction_to_the_game_folder_is_refused(self) -> None:
        game = self.game()
        loop = self.junction(game / "Images" / "loop", game)
        before = tree(game)
        message = self.refused(game)
        self.assertIn("would never end", message)
        self.assertIn("Nothing was copied", message)
        self.assertIn(str(loop), message)
        self.assertEqual(tree(game), before)

    def test_a_junction_to_a_folder_holding_the_game_folder_is_refused(self) -> None:
        game = self.game()
        self.junction(game / "up", game.parent)
        self.assertIn("would never end", self.refused(game))

    def test_a_loop_inside_a_linked_folder_is_refused(self) -> None:
        game = self.game()
        elsewhere = self.outside()
        self.junction(game / "linked", elsewhere)
        self.junction(elsewhere / "back", elsewhere)
        self.assertIn("would never end", self.refused(game))

    def test_a_refused_copy_leaves_the_existing_output_folder_as_it_was(self) -> None:
        game = self.game()
        output = self.tmp / "VF2-B206-Modded"
        write(output / vp.DEFAULT_BACKUP_ROOT / "kept.txt", b"backup")
        write(output / "Images" / "old.png", b"the last build's")
        self.junction(game / "Images" / "loop", game)
        before = tree(output)
        self.refused(game, output)
        self.assertEqual(tree(output), before, "the refresh never started")
        self.assertFalse([line for line in self.lines if "Refreshing" in line], self.lines)

    def test_a_link_to_the_output_folder_is_refused(self) -> None:
        game = self.game()
        output = self.tmp / "VF2-B206-Modded"
        write(output / vp.DEFAULT_BACKUP_ROOT / "kept.txt", b"backup")
        self.junction(game / "Modded", output)
        message = self.refused(game, output)
        self.assertIn("modded output folder", message)
        self.assertIn("Nothing was copied", message)

    def test_a_link_to_a_place_that_is_not_there_is_refused(self) -> None:
        game = self.game()
        gone = self.tmp / "Gone"
        gone.mkdir()
        link = self.junction(game / "Images" / "gone", gone)
        gone.rmdir()
        message = self.refused(game)
        self.assertIn(str(link), message)
        self.assertIn("is not there", message)
        self.assertIn("Nothing was copied", message)


    # ------------------------------------------------------------------ the backups are never looked at

    def test_a_broken_link_in_the_backup_folder_neither_refuses_nor_is_copied(self) -> None:
        """The game folder's own .vf2_patch_backups is never copied, so a link there (here one to a place that is not
        there) is neither checked nor followed: the copy goes ahead without it."""
        game = self.game()
        gone = self.tmp / "Gone"
        gone.mkdir()
        self.junction(game / vp.DEFAULT_BACKUP_ROOT / "run" / "gone", gone)
        gone.rmdir()
        output = self.copy(game)
        self.assertEqual((output / "Images" / "picture.png").read_bytes(), b"picture")
        self.assertFalse((output / vp.DEFAULT_BACKUP_ROOT / "run").exists())
        self.assertEqual([line for line in self.lines if "is a link" in line], [])
        planned = vp.planned_output_game_files(game, self.tmp / "Other-Modded", {}, [], [], False)
        self.assertFalse([rel for rel in planned if Path(rel).parts[0] == vp.DEFAULT_BACKUP_ROOT], planned)

    def test_a_looping_link_in_the_backup_folder_neither_refuses_nor_is_followed(self) -> None:
        game = self.game()
        self.junction(game / vp.DEFAULT_BACKUP_ROOT / "loop", game)
        output = self.copy(game)
        self.assertEqual((output / "Virtual Families 2.exe").read_bytes(), b"MZ game")
        self.assertFalse((output / vp.DEFAULT_BACKUP_ROOT / "loop").exists())

    def test_a_backup_folder_that_is_itself_a_link_is_neither_checked_nor_followed(self) -> None:
        game = self.game()
        gone = self.tmp / "Gone"
        gone.mkdir()
        self.junction(game / vp.DEFAULT_BACKUP_ROOT, gone)
        gone.rmdir()
        output = self.copy(game)
        self.assertEqual((output / "Images" / "picture.png").read_bytes(), b"picture")
        self.assertEqual([line for line in self.lines if "is a link" in line], [])


if __name__ == "__main__":
    unittest.main()
