#!/usr/bin/env python3
"""Scroll bars on every list (src/vf2_scrollbars.py, the Virtual Villagers Fun Patcher's src/vv_scrollbars.py; the
owner, 2026-11-11: "i wanted the sideways scrolling and vertical scrolling everywhere in the patcher").

A list gets a vertical and a sideways bar, each on screen only while the list is taller or wider than its box. Every
list in the Tools tab's windows is made that way, except the windows another chat owns (Last Names, Skin Tones).
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_scrollbars as bars  # noqa: E402

# The list makers in the Tools tab that belong to another chat's windows (Last Names, Skin Tones): left as they are.
NOT_OURS = ("_show_last_names_dialog", "_show_skin_tones_dialog")


def shown(widget) -> bool:
    return bool(widget.winfo_manager())


class ScrolledListTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.tk = tk
        try:
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display available for Tk")
        self.root.geometry("+0+0")
        self.addCleanup(self.root.destroy)

    def test_a_list_that_fits_shows_no_bar_and_one_that_does_not_shows_each_one(self):
        holder, listbox = bars.scrolled_listbox(self.root, height=5, width=20, exportselection=False)
        holder.pack()
        found = [w for w in holder.winfo_children() if isinstance(w, bars.AutoScrollbar)]
        self.assertEqual(len(found), 2)
        down = next(bar for bar in found if str(bar.cget("orient")) == "vertical")
        across = next(bar for bar in found if str(bar.cget("orient")) == "horizontal")
        for n in range(3):
            listbox.insert("end", f"Save {n + 1}: short")
        self.root.update()
        self.assertFalse(shown(down) or shown(across))

        for n in range(3, 12):
            listbox.insert("end", f"Save {n + 1}: short")
        self.root.update()
        self.assertTrue(shown(down))                    # taller than its box
        self.assertFalse(shown(across))

        listbox.insert("end", "Save 13: " + "a very long player name " * 6)
        self.root.update()
        self.assertTrue(shown(down) and shown(across))  # and wider

        listbox.delete(0, "end")
        listbox.insert("end", "Save 1: short")
        self.root.update()
        self.assertFalse(shown(down) or shown(across))  # gone again once it fits

    def test_the_sideways_bar_goes_straight_under_a_gridded_list_and_refuses_a_taken_row(self):
        tk = self.tk
        text = tk.Text(self.root, width=10, height=3, wrap="none")
        text.grid(row=0, column=0)
        bar = bars.horizontal_bar(text)
        text.insert("end", "x" * 200)
        self.root.update()
        self.assertTrue(bar.shown)
        self.assertEqual(int(bar.grid_info()["row"]), 1)
        other = tk.Text(self.root, width=10, height=3)
        other.grid(row=0, column=1)
        tk.Label(self.root, text="taken").grid(row=1, column=1)
        with self.assertRaises(ValueError):
            bars.horizontal_bar(other)


class EveryListTests(unittest.TestCase):
    def test_every_tool_list_in_the_tools_tab_has_scroll_bars(self):
        source = (ROOT / "src" / "vf2_tools_gui.py").read_text(encoding="utf-8")
        owner = None
        plain = []
        for line in source.splitlines():
            found = re.match(r"\s+def (\w+)\(", line)
            if found:
                owner = found.group(1)
            if "tk.Listbox(" in line:
                plain.append(owner)
        self.assertEqual(sorted(plain), sorted(NOT_OURS))
        self.assertNotIn("tk.Listbox(", (ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8"))
        for maker in ("show_how_to_use_guide", "_show_restore_window", "_show_rename_dialog", "_show_log_tool_dialog",
                      "_show_copy_dialog", "_show_speed_dialog"):
            body = source.split(f"def {maker}(", 1)[1].split("\n    def ", 1)[0]
            self.assertIn("scrolled_listbox(", body, maker)


if __name__ == "__main__":
    unittest.main()
