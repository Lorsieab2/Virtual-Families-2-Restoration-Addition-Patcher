#!/usr/bin/env python3
"""Both generated launchers find Python through src/find_python.bat (tests/test_find_python.py runs it) and stop when it
finds none, instead of each keeping a copy of the search."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "work" / "export_offline_patch_bundle.py").read_text(encoding="utf-8")


class TestLauncherPythonFallback(unittest.TestCase):
    def test_both_launchers_use_the_shared_finder_and_stop_without_a_python(self):
        for mode, script in (("apply", "offline_vf2_patcher.py"), ("gui", "offline_vf2_patcher_gui.py")):
            with self.subTest(mode=mode):
                self.assertRegex(SOURCE, re.escape(
                    f'call "%FILES_DIR%find_python.bat" {mode}\nif not defined VF_PY exit /b 1\n'
                    f'%VF_PY% "%FILES_DIR%{script}"'))

    def test_no_launcher_searches_by_itself(self):
        self.assertNotIn("where py", SOURCE)
        self.assertNotIn("VF2_PY", SOURCE)


if __name__ == "__main__":
    unittest.main()
