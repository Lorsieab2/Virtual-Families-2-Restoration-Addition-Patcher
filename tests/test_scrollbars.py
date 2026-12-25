#!/usr/bin/env python3
"""Scroll bars on every list (src/vf2_scrollbars.py, the Virtual Villagers Fun Patcher's src/vv_scrollbars.py; the
owner, 2026-11-11: "i wanted the sideways scrolling and vertical scrolling everywhere in the patcher"; 2026-12-12: both
bars on every window, always shown, grayed when nothing overflows).

A list gets a vertical and a sideways bar (scroll_both.AlwaysScrollbar), both always on screen: grayed while the list
fits its box that way, live once it is taller or wider. Every list in the Tools tab's windows is made that way.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_scrollbars as bars  # noqa: E402

import scroll_both  # noqa: E402


def shown(widget) -> bool:
    return bool(widget.winfo_manager()) and widget.winfo_ismapped()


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

    def test_both_bars_are_always_shown_grayed_while_the_list_fits_and_live_once_it_does_not(self):
        holder, listbox = bars.scrolled_listbox(self.root, height=5, width=20, exportselection=False)
        holder.pack()
        found = [w for w in holder.winfo_children() if isinstance(w, bars.AutoScrollbar)]
        self.assertEqual(len(found), 2)
        self.assertTrue(all(isinstance(bar, scroll_both.AlwaysScrollbar) for bar in found))
        down = next(bar for bar in found if str(bar.cget("orient")) == "vertical")
        across = next(bar for bar in found if str(bar.cget("orient")) == "horizontal")
        for n in range(3):
            listbox.insert("end", f"Save {n + 1}: short")
        self.root.update()
        self.assertTrue(shown(down) and shown(across))  # always on screen
        self.assertFalse(down.live or across.live)      # grayed: nothing to scroll

        for n in range(3, 12):
            listbox.insert("end", f"Save {n + 1}: short")
        self.root.update()
        self.assertTrue(down.live)                      # taller than its box
        self.assertFalse(across.live)

        listbox.insert("end", "Save 13: " + "a very long player name " * 6)
        self.root.update()
        self.assertTrue(down.live and across.live)      # and wider

        listbox.delete(0, "end")
        listbox.insert("end", "Save 1: short")
        self.root.update()
        self.assertTrue(shown(down) and shown(across))  # never taken away
        self.assertFalse(down.live or across.live)      # grayed again once it fits

    def test_a_scrolling_page_shows_both_bars_always(self):
        for words, wide in (("a small page", False), ("a much wider line than the page has room for " * 3, True)):
            holder = self.tk.Frame(self.root, width=200, height=120)
            holder.pack_propagate(False)
            holder.pack()
            page, _canvas, _set_least = bars.scrolling_page(holder)
            self.tk.Label(page, text=words).pack()
            self.root.update()
            found = [w for w in holder.winfo_children() if isinstance(w, scroll_both.AlwaysScrollbar)]
            self.assertEqual(sorted(str(bar.cget("orient")) for bar in found), ["horizontal", "vertical"])
            self.assertTrue(all(shown(bar) for bar in found))       # always on screen
            across = next(bar for bar in found if str(bar.cget("orient")) == "horizontal")
            down = next(bar for bar in found if str(bar.cget("orient")) == "vertical")
            self.assertEqual(across.live, wide, words)                # grayed until the page is wider
            self.assertFalse(down.live)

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

    def test_the_sideways_bar_is_shown_before_anything_is_wider(self):
        text = self.tk.Text(self.root, width=10, height=3, wrap="none")
        text.pack()
        bar = bars.horizontal_bar(text)
        self.root.update()
        self.assertTrue(bar.shown and shown(bar) and not bar.live)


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
        self.assertEqual(plain, [])                     # Last Names and Skin Tones too (2026-12-12)
        self.assertNotIn("tk.Listbox(", (ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8"))
        for maker in ("show_how_to_use_guide", "_show_restore_window", "_show_rename_dialog", "_show_log_tool_dialog",
                      "_show_copy_dialog", "_show_speed_dialog", "_show_roster_dialog"):
            body = source.split(f"def {maker}(", 1)[1].split("\n    def ", 1)[0]
            self.assertIn("scrolled_listbox(", body, maker)


if __name__ == "__main__":
    unittest.main()
