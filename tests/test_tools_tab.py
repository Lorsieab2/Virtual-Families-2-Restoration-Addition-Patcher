#!/usr/bin/env python3
"""The Tools tab, the "?" buttons and the Back Up / Restore Saves dialogs in the patcher window.

All saves here are temp copies: vf2_save_backup.documents_folder is pointed at a temp Documents folder.
"""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import offline_vf2_patcher_gui as gui
import vf2_how_to_use as guides
import vf2_save_backup as sb
from save_snapshots import without_reconciliation_reports

FOLDER = "Virtual Families 2 - Modded B202"


# The eleven Difficulty Sliders' own guides (src/vf2_difficulty_sliders.py), after Revive's.
SLIDER_GUIDES = ["prices_slider", "sickness_slider", "food_eaten_slider", "career_progress_slider", "salary_slider",
                 "bank_interest_rate", "food_gain_slider", "age_speed_slider", "skill_success_slider",
                 "event_frequency_slider", "collectible_frequency_slider"]


class NoGame:
    def find_game(self, save_folder_name):
        return []

    def suspend(self, pid, exe_name):
        raise AssertionError("no game is running")

    def resume(self, handle):
        pass


class ToolsTabTests(unittest.TestCase):
    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:  # pragma: no cover
            self.skipTest("tkinter is not available")
        try:
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display available for Tk")
        self.root.withdraw()
        self.app = gui.VF2PatcherGUI(self.root)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.docs = Path(self._tmp.name) / "Documents"
        self.folder = self.docs / "LDW" / FOLDER
        self.folder.mkdir(parents=True)
        (self.folder / "Virtual Families 21.ldw").write_bytes(b"family one")
        (self.folder / "Virtual Families 25.ldw").write_bytes(b"family five")
        patches = [
            mock.patch.object(sb, "documents_folder", return_value=self.docs),
            mock.patch.object(sb, "WindowsProcesses", NoGame),
            mock.patch.object(gui.messagebox, "showinfo"),
            mock.patch.object(gui.messagebox, "showerror"),
        ]
        self.info, self.error = patches[2].start(), patches[3].start()
        patches[0].start()
        patches[1].start()
        self.addCleanup(mock.patch.stopall)
        # Run the "worker" inline: the wait window is covered by the existing suite.
        self.app._run_with_wait = lambda message, work, keep_open=False: work()

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_patches_and_tools_are_separate_tabs(self):
        names = [self.app.notebook.tab(tab, "text") for tab in self.app.notebook.tabs()]
        self.assertEqual(names, ["Patches", "Upscaling", "Tools"])     # the Upscaling tab (the picture kit's styles)
        self.assertIs(self.app.settings_canvas.winfo_toplevel(), self.root)
        self.assertTrue(str(self.app.settings_canvas).startswith(str(self.app.patches_tab)))

    def test_existing_header_and_restore_controls_are_kept(self):
        source = (ROOT / "src" / "offline_vf2_patcher_gui.py").read_text(encoding="utf-8")
        # the words are window lines (src/vf2_window_text.py), so they stand in the lookup's calls
        for probe in ('text=T("gui.check_for_updates", "Check for updates")', "_open_updates_url",
                      'T("gui.restore_backup_button", "Restore Backup"), self.start_restore',
                      'T("gui.restore_log_label", "Restore log")'):
            self.assertIn(probe, source)

    def test_tools_tab_has_both_tools_and_the_guide(self):
        labels = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    labels.append(str(child.cget("text")))
                except Exception:
                    pass
                walk(child)

        walk(self.app.tools_tab)
        self.assertIn("Back Up Saves...", labels)
        self.assertIn("Restore Saves...", labels)
        self.assertIn("How to Use...", labels)

    def test_the_tools_tab_is_laid_out_as_the_virtual_villagers_patchers(self):
        """One box for the game: the save folders found, then the save tools in a row and the family and game tools
        in the next, each link with its "?"; then the guide (as the Virtual Families 1 patcher's tab)."""
        found = []

        def walk(widget):
            for child in widget.winfo_children():
                found.append(child)
                walk(child)

        walk(self.app.tools_tab)
        links = [str(w.cget("text")) for w in found
                 if w.winfo_class() == "TLabel" and str(w.cget("style")) == "Link.TLabel"]
        self.assertEqual(links, ["Back Up Saves...", "Restore Saves...", "Copy Player Slot...", "Rename Family...",
                                 "Game Speed...", "Add Earlier Deaths to Revive...",
                                 "Family Tree Maker...", "Last Names...", "Game Mechanics...",
                                 "Picture Studio...",
                                 "Game Text...", "Unicode Font...", "Translations...", "Skin Tones...",
                                 "Custom Event Library...", "Backups...", "Check Saves & Logs...", "Repair Saves & Logs...", "Save Folder...",
                                 "Write Family Roster...", "Custom Stuff...",
                                 "Move Files to Save Folders...", "How to Use..."])
        boxes = [str(w.cget("text")) for w in found if w.winfo_class() == "TLabelframe"]
        self.assertEqual(boxes, ["Virtual Families 2", "How to Use"])
        self.app._refresh_saves_found()
        self.assertEqual(self.app.saves_found_var.get(), "Save folders found: " + FOLDER)

    def test_move_files_to_save_folders_moves_the_ticked_folders(self):
        """The patcher's files get their short names, backed up first; the finished window says how many."""
        log = self.folder / "Virtual Families 2 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"
        log.parent.mkdir(parents=True)
        log.write_bytes(b"Family: Ann (Save 1)\r\n")
        dialog = self.app.move_files()
        self.assertEqual([folder for folder, _var in dialog._vf2_choices], [self.folder])
        dialog._vf2_choices[0][1].set(False)
        dialog._vf2_start()
        self.assertIn("Tick at least one", self.info.call_args[0][1])
        self.assertTrue(log.is_file())
        dialog._vf2_choices[0][1].set(True)
        dialog._vf2_start()
        self.assertEqual((self.folder / "Patcher" / "Save 1" / "Logs" / "History 1.txt").read_bytes(),
                         b"Family: Ann (Save 1)\r\n")
        self.assertFalse(log.exists())
        backup, = sb.list_backups(self.folder)
        self.assertTrue(backup.before_short_names and backup.label.endswith("(before moving files)"))
        self.assertEqual(self.app.status_var.get(), "Move Files to Save Folders: 1 save folder(s) done.")

    def test_move_files_with_the_game_running_moves_nothing(self):
        with mock.patch.object(NoGame, "find_game", lambda self, name: [(1, name + ".exe")]):
            (_folder, text, good), = self.app._run_move_files([self.folder])
        self.assertFalse(good)
        self.assertIn("is running", text)
        self.assertFalse((self.folder / "Patcher").exists())

    def test_patching_moves_the_files_and_the_finished_window_says_so(self):
        log = self.folder / "Virtual Families 2 Patcher" / "Save 1" / "Logs" / "Family History" / "Family History 1.txt"
        log.parent.mkdir(parents=True)
        log.write_bytes(b"Family: Ann (Save 1)\r\n")
        summary = {"modded_save_dir": str(self.folder)}
        self.app._move_files_after_patch(summary)
        self.assertIn("1 file(s) moved to short names", summary["save_files_note"])
        self.app._move_files_after_patch(summary)
        self.assertEqual(summary["save_files_note"], "Every file has its short name already.")

    def test_every_guide_has_a_question_mark_button_that_opens_it(self):
        # A setting's guide has its "?" on the setting's row (see the next test); every other guide's "?" is
        # there from the start, but the Difficulty presets' (it is on the line above the first Difficulty Slider row,
        # so it comes with the manifest's rows: tests/test_difficulty_presets.py).
        # The Upscaling tab's Picture size and AI 4K Filter switch have their "?" from the start too (the switch is
        # Sharp Full Screen Picture's tick, which has no row on the Patches tab).
        controls = set(guides.keys()) - set(guides.setting_keys()) - {"difficulty_presets"} | {
            "sharp_picture", "sharp_picture_fit"}
        self.assertEqual(self.app.help_keys - {"getting_started"}, controls - {"getting_started"})
        self.assertEqual(self.app.help_keys, controls)
        for key in guides.keys():
            with self.subTest(key=key):
                window = self.app._show_how_to_use(key)
                self.assertIn(guides.control_title(key), window.title())
                self.assertIs(self.app._show_how_to_use(key), window)     # one window per guide
                window.destroy()

    def test_a_setting_with_a_guide_has_its_question_mark_on_its_row(self):
        import json
        self.assertEqual(guides.setting_keys(), ["family_history", "family_statistics", "last_names", "number_names_automatically", "fraternal_twins", "change_sex_and_gender", "original_looks", "expanded_flea_market", "r_refreshes_store", "red_ball",
                                                "copy_paste_text_boxes", "revive", "skin_tones", "skin_tone_preference", "sharp_picture", "sharp_picture_fit", "scrollable_item_slots", "furniture_layering", "free_placement", "pick_an_event",
                                                "custom_events", "content_filters", "content_notes", "more_events", "more_events_replace_percent", "every_event_can_happen", "family_event_packs", "events_scale_with_money",
                                                *SLIDER_GUIDES, "learning_skills_never_fails",
                                                "title_screen_player_name_box",
                                                "translations", "keep_game_log", "fix_vanilla_game_bugs", "custom_names", "custom_likes",
                                                "full_names_on_details_screen", "details_upgrades",
                                                # the guides VF1 had and VF2 lacked (feature parity, 2026-12-03)
                                                "behavior_patches", "allow_older_pregnancies", "same_sex_marriage",
                                                "older_villager_mortality", "mobile_purchases", "time_controls",
                                                "up_to_28_children", "render_unicode_in_game_fonts", "use_unicode_font",
                                                "custom_lorsieab2_map_images", "optional_song_mods", "louder_pet_sounds",
                                                "glowing_collectibles", "cheat_upgrades", "free_guaranteed_cheats"])
        rows = [{"id": "family_history", "label": "Family History log", "description": "The log.",
                 "default": False, "category": "experimental"},
                {"id": "no_guide_row", "label": "A row with no guide", "description": "None.", "default": True,
                 "category": "optional"}]
        path = Path(self._tmp.name) / "manifest.json"
        path.write_text(json.dumps({"manifest_version": 1, "settings": rows}), encoding="utf-8")
        self.app.manifest_var.set(str(path))
        self.app._run_with_wait = lambda message, work, keep_open=False: (work(), None) if keep_open else work()
        self.assertTrue(self.app.load_manifest_settings())
        self.assertIn("family_history", self.app.help_keys)
        buttons = []

        def walk(widget):
            for child in widget.winfo_children():
                if child.winfo_class() == "TButton" and str(child.cget("text")) == "?":
                    buttons.append(child)
                walk(child)
        walk(self.app.settings_inner)
        self.assertEqual(len(buttons), 1, "only the setting with a guide gets a ?")
        row = buttons[0].master
        self.assertIn("Family History log", [str(c.cget("text")) for c in row.winfo_children()
                                             if c.winfo_class() == "TCheckbutton"])
        buttons[0].invoke()
        window = self.app._help_windows.get("family_history")
        self.assertIsNotNone(window)
        self.assertIn("Family History log", window.title())
        window.destroy()

    def test_a_control_without_a_guide_fails_while_the_window_is_built(self):
        with self.assertRaises(KeyError):
            self.app._help_button(self.root, "no_such_control")

    def test_full_guide_lists_every_topic(self):
        window = self.app.show_how_to_use_guide()
        listed = window._vf2_topics.get(0, "end")
        for key in guides.keys():
            self.assertIn("  " + guides.control_title(key), listed)
        self.assertIn("Back Up Saves", window._vf2_page.get("1.0", "end") + " ".join(listed))
        window.destroy()

    def test_back_up_saves_chooser_ticks_only_patcher_folders_and_backs_up(self):
        (self.docs / "LDW" / "Virtual Families 2").mkdir()
        (self.docs / "LDW" / "Virtual Families 2" / "Virtual Families 21.ldw").write_bytes(b"vanilla")
        chooser = self.app.back_up_saves()
        try:
            ticked = {folder.name: var.get() for folder, var in chooser._vf2_choices}
            self.assertEqual(ticked, {FOLDER: True, "Virtual Families 2": False})
            with mock.patch.object(self.app, "_show_backup_results") as results:
                chooser._vf2_start()
            outcomes = results.call_args.args[0]
        finally:
            if chooser.winfo_exists():
                chooser.destroy()
        self.assertEqual(len(outcomes), 1)
        folder, result, error = outcomes[0]
        self.assertIsNone(error)
        self.assertEqual(folder.name, FOLDER)
        self.assertEqual(len(sb.list_backups(self.folder)), 1)
        self.assertEqual(sb.list_backups(self.docs / "LDW" / "Virtual Families 2"), [])     # not ticked, not touched
        self.assertIn("1 of 1", self.app.status_var.get())

    def test_back_up_with_no_save_folders_says_so(self):
        with mock.patch.object(sb, "documents_folder", return_value=self.docs / "empty"):
            self.assertIsNone(self.app.back_up_saves())
        self.info.assert_called_once()
        self.assertIn("No Virtual Families 2 save folders", self.info.call_args.args[1])

    def test_restore_with_no_backups_says_so(self):
        self.assertIsNone(self.app.restore_saves())
        self.assertIn("There are no backups of Virtual Families 2 yet", self.info.call_args.args[1])

    def _backed_up(self):
        info = sb.copy_save_folder(self.folder, datetime(2026, 10, 24, 12, 0, 0))
        (self.folder / "Virtual Families 21.ldw").write_bytes(b"family one CHANGED")
        return sb.list_backups(self.folder)[0]

    def test_restore_asks_first_and_declining_changes_nothing(self):
        info = self._backed_up()
        with mock.patch.object(gui.messagebox, "askyesno", return_value=False) as ask:
            restored = self.app._run_restore(self.root, self.folder, info, None)
        self.assertFalse(restored)
        ask.assert_called_once()
        self.assertIn("Replace: Virtual Families 21.ldw", ask.call_args.args[1])
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), b"family one CHANGED")
        self.assertEqual(len(sb.list_backups(self.folder)), 1)

    def test_restore_after_yes_backs_up_then_restores(self):
        info = self._backed_up()
        with mock.patch.object(gui.messagebox, "askyesno", return_value=True):
            restored = self.app._run_restore(self.root, self.folder, info, None)
        self.assertTrue(restored)
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), b"family one")
        labels = [i.label for i in sb.list_backups(self.folder)]
        self.assertEqual(sum("(before restore)" in label for label in labels), 1)
        self.assertIn("before the restore", self.info.call_args.args[1])

    def test_restore_is_refused_while_the_game_runs(self):
        info = self._backed_up()
        with mock.patch.object(sb, "running_game_count", return_value=1), \
                mock.patch.object(gui.messagebox, "askyesno") as ask:
            restored = self.app._run_restore(self.root, self.folder, info, None)
        self.assertFalse(restored)
        ask.assert_not_called()
        self.error.assert_called_once()
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), b"family one CHANGED")

    def test_restore_window_lists_backups_and_one_slot_choice(self):
        self._backed_up()
        window = self.app.restore_saves()
        try:
            self.assertEqual(len(window._vf2_entries), 1)
            self.assertEqual(window._vf2_listbox.size(), 1)
        finally:
            window.destroy()

    def test_a_name_kept_as_a_short_form_is_noted_in_both_windows(self):
        """The Virtual Villagers patcher's note: a name past the save's 19 bytes is allowed, and what the game shows."""
        import vf2_names
        self._real_saves()
        self.assertEqual(vf2_names.short_form("Alexandria Montgomery", vf2_names.FAMILY_ROOM, {}), "Alexandria Montg...")
        for show in (self.app._show_rename_dialog, self.app._show_copy_dialog):
            dialog = show([self.folder])
            try:
                for name, noted in (("Alexandria Montgome", False), ("Alexandria Montgomer", True),
                                    ("\u6f22" * 7, True), ("x" * 1201, False), ("", False), ("Alexandria Montgomery", True)):
                    dialog._vf2_name_var.set(name)
                    note = dialog._vf2_note_var.get()
                    self.assertEqual(note.startswith("Allowed. This name is longer"), noted, name)
                    self.assertFalse(note and dialog._vf2_problem_var.get())
                if show == self.app._show_copy_dialog:
                    dialog._vf2_mode_var.set("move")
                    self.assertEqual(dialog._vf2_note_var.get(), "", "a moved family keeps its name")
            finally:
                dialog.destroy()

    def test_the_tool_windows_lists_have_scroll_bars(self):
        """The owner, 2026-11-11: scroll bars everywhere (the Virtual Villagers patcher's scrolled_listbox)."""
        import tkinter as tk
        import vf2_scrollbars as bars
        self._real_saves()
        self._backed_up()
        folders = [self.folder]
        windows = [self.app._show_restore_window(folders), self.app._show_speed_dialog(folders),
                   self.app._show_rename_dialog(folders), self.app._show_log_tool_dialog(folders, repair=False),
                   self.app._show_copy_dialog(folders), self.app.show_how_to_use_guide()]

        def walk(widget):
            yield widget
            for child in widget.winfo_children():
                yield from walk(child)

        try:
            for window in windows:
                lists = [w for w in walk(window) if isinstance(w, tk.Listbox)]
                self.assertTrue(lists, window.title())
                for listbox in lists:
                    orients = sorted(str(w.cget("orient")) for w in listbox.master.winfo_children()
                                     if isinstance(w, bars.AutoScrollbar))
                    self.assertEqual(orients, ["horizontal", "vertical"], window.title())
        finally:
            for window in windows:
                window.destroy()

    def test_backups_on_the_tools_tab_opens_the_window_at_the_first_folder_and_newest_backup(self):
        """The Virtual Villagers patcher's Backups... button: vv_backup_details_window.show_backup_details(app, None)."""
        self._real_saves()
        sb.copy_save_folder(self.folder, datetime(2026, 10, 24, 12, 0, 0))
        sb.copy_save_folder(self.folder, datetime(2026, 10, 25, 12, 0, 0))
        before = self._snapshot()
        self.assertIn("backups", self.app.help_keys)
        window = self.app.backups()
        try:
            window.withdraw()
            self.assertEqual(window.title(), "Backups")
            self.assertEqual(window.backups_folder.get(), str(self.folder))
            self.assertEqual(window.backups_list.size(), 2)
            self.assertEqual(window.backups_list.curselection(), (0,))
            self.assertIn("Backup: 25 October 2026, 12:00:00 PM", window.backups_text.get("1.0", "end"))
        finally:
            window.backups_close()
        self.assertEqual(self._snapshot(), before)                     # it only reads

    def test_backups_with_no_save_folder_says_so(self):
        with mock.patch.object(sb, "documents_folder", return_value=self.docs / "empty"):
            window = self.app.backups()
        try:
            window.withdraw()
            self.assertEqual(window.backups_list.size(), 0)
            self.assertIn("No save folder of this game was found", window.backups_text.get("1.0", "end"))
        finally:
            window.backups_close()

    def test_the_busy_state_logic_of_the_patch_buttons_is_unchanged(self):
        # The patch buttons are still registered as busy controls (disabled during a run).
        self.assertTrue(self.app.busy_controls)

    # -- Rename Family ------------------------------------------------------

    def _real_saves(self):
        """Slot 1 becomes a copy of a real family save; slot 0 a copy of a real settings file."""
        import gzip
        fixtures = ROOT / "tests" / "fixtures" / "vf2_saves"
        (self.folder / "Virtual Families 20.ldw").write_bytes(gzip.decompress((fixtures / "settings_slot0.ldw.gz").read_bytes()))
        (self.folder / "Virtual Families 21.ldw").write_bytes(
            gzip.decompress((fixtures / "one_generation_slot3.ldw.gz").read_bytes()))

    def _snapshot(self):
        """Every file but the read-only reconciliation's reports (save_snapshots)."""
        return without_reconciliation_reports(
            {p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob("*") if p.is_file()})

    def test_rename_family_is_on_the_tools_tab_with_a_guide(self):
        labels = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    labels.append(str(child.cget("text")))
                except Exception:
                    pass
                walk(child)

        walk(self.app.tools_tab)
        self.assertIn("Rename Family...", labels)
        self.assertIn("rename_family", self.app.help_keys)

    def test_rename_dialog_offers_only_loadable_slots_and_checks_the_name(self):
        self._real_saves()
        dialog = self.app.rename_family()
        try:
            # Laid out as the Virtual Villagers patcher's Rename Tribe: a save folder, a list of families, a new name.
            self.assertEqual(dialog._vf2_folder_box.get(), FOLDER)
            self.assertEqual(dialog._vf2_slot_list.get(0), "Save 1: Lorsieab2")
            self.assertEqual(dialog._vf2_slot_list.curselection(), (0,))   # slot 5 holds b"family five": not chosen
            self.assertEqual(dialog._vf2_name_var.get(), "")
            self.assertEqual(dialog._vf2_counter_var.get(), "0 / 1200 bytes (0 characters)")
            self.assertEqual(str(dialog._vf2_rename_button.cget("state")), "disabled")
            dialog._vf2_name_var.set("Lorsieab2")
            self.assertIn("already", dialog._vf2_problem_var.get())
            dialog._vf2_name_var.set("A" * 1201)                      # the one name limit (docs/UNICODE_TEXT.md)
            self.assertIn("1,200", dialog._vf2_problem_var.get())
            dialog._vf2_name_var.set("NEW PLAYER")
            self.assertIn("empty slot", dialog._vf2_problem_var.get())
            dialog._vf2_choose(4)
            self.assertIn("not a Virtual Families 2 save", dialog._vf2_problem_var.get())
            self.assertEqual(str(dialog._vf2_rename_button.cget("state")), "disabled")
            before = self._snapshot()
            dialog._vf2_start()                                        # refused: nothing is written
            self.assertEqual(self._snapshot(), before)
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_a_confirmed_rename_backs_up_and_renames(self):
        import vf2_save_reader as reader
        self._real_saves()
        dialog = self.app.rename_family()
        dialog._vf2_name_var.set("The Smiths")
        with mock.patch.object(gui.messagebox, "askyesno", return_value=True) as ask:
            dialog._vf2_start()
        self.assertIn('"Lorsieab2" (Save 1)', ask.call_args.args[1])
        save = reader.read_family_save(self.folder / "Virtual Families 21.ldw")
        self.assertEqual(save.nickname, "The Smiths")
        self.assertEqual(reader.read_settings(self.folder / "Virtual Families 20.ldw").player_names[0], "The Smiths")
        backups = sb.list_backups(self.folder)
        self.assertTrue(backups and backups[0].before_rename)
        self.assertEqual(self.app.status_var.get(), "Rename Family: Lorsieab2 is now The Smiths.")
        self.info.assert_called()
        self.assertIn('"Lorsieab2" is now "The Smiths" (Save 1, ' + FOLDER + ")", self.info.call_args.args[1])
        self.assertTrue(dialog.winfo_exists())                         # it stays open, as Rename Tribe does
        self.assertEqual(dialog._vf2_slot_list.get(0), "Save 1: The Smiths")
        dialog.destroy()

    def test_a_running_game_stops_the_rename(self):
        self._real_saves()
        before = self._snapshot()

        class Running(NoGame):
            def find_game(self, save_folder_name):
                return [(7, save_folder_name + ".exe")]

        dialog = self.app.rename_family()
        dialog._vf2_name_var.set("The Smiths")
        with mock.patch.object(sb, "WindowsProcesses", Running), \
                mock.patch.object(gui.messagebox, "askyesno", return_value=True):
            dialog._vf2_start()
        self.assertEqual(self._snapshot(), before)
        self.error.assert_called_once()
        self.assertIn("Close the game first", self.error.call_args[0][1])
        self.assertEqual(self.app.status_var.get(), "Rename Family: nothing was renamed.")

    # -- Last Names ---------------------------------------------------------

    def test_last_names_is_on_the_tools_tab_with_a_guide(self):
        self.assertIn("last_names_tool", self.app.help_keys)

    def test_the_last_names_dialog_lists_the_family_and_suggests_by_the_rules(self):
        import vf2_last_names as L
        self._real_saves()
        dialog = self.app.last_names()
        try:
            self.assertEqual(dialog._vf2_folder_box.get(), FOLDER)
            self.assertEqual(dialog._vf2_rule_var.get(), "father")              # no record: From the father
            rows = dialog._vf2_state["rows"]
            self.assertEqual([m.name for m, _o, _l in rows][:2], ["Elsa", "Paulolo"])
            self.assertTrue(all(last.get() == L.NO_LAST_NAME for _m, _o, last in rows))
            dialog._vf2_suggest()
            lasts = {m.name: last.get() for m, _o, last in rows}
            self.assertEqual(lasts["Lola"], lasts["Paulolo"])                   # the father's
            dialog._vf2_rule_var.set("mother")
            dialog._vf2_suggest()
            lasts = {m.name: last.get() for m, _o, last in rows}
            self.assertEqual(lasts["Lola"], lasts["Elsa"])                      # the mother's
            rows[2][2].set("Stroustrupp")                                       # "Merlino Stroustrupp": 19 bytes
            self.assertIn("longer than the 18 bytes", dialog._vf2_problem_var.get())
            self.assertEqual(str(dialog._vf2_apply_button.cget("state")), "disabled")
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_the_last_names_dialog_says_plainly_a_record_waits_to_be_set_aside(self):
        """vf2lastnames_b200.dll could not set the earlier family's record aside: the window says it waits, lists the
        waiting file's lines (never the earlier family's rules as this family's), and Apply writes the waiting file."""
        import vf2_last_names as L
        self._real_saves()
        live = L.record_path(self.folder, 1)
        live.parent.mkdir(parents=True, exist_ok=True)
        earlier = b"VF2 LAST NAMES v1\nrule\tmother\nused\tBaker\n"
        live.write_bytes(earlier)
        L.waiting_path(self.folder, 1).write_bytes(b"VF2 LAST NAMES v1\nrule\trandom\nused\tCole\n")
        live.with_name(f"{live.stem} (earlier family) 2.dat").write_bytes(b"VF2 LAST NAMES v1\nused\tDunn\n")
        dialog = self.app.last_names()
        try:
            self.assertEqual(dialog._vf2_rule_var.get(), "random")              # the waiting file's, not "mother"
            text = dialog._vf2_waiting_var.get()
            self.assertIn("is waiting to be set aside", text)
            self.assertIn(live.name, text)
            self.assertIn(L.waiting_path(self.folder, 1).name, text)
            self.assertIn(f"{live.stem} (earlier family) 2.dat", text)
            self.assertTrue(dialog._vf2_waiting_frame.winfo_manager())
            self.assertEqual(list(dialog._vf2_waiting_list.get(0, "end")), ["rule   random", "used   Cole"])
            dialog._vf2_rule_var.set("father")
            with mock.patch.object(gui.messagebox, "askyesno", return_value=True):
                dialog._vf2_start()
            self.assertEqual(live.read_bytes(), earlier)
            self.assertEqual(L.read_record(self.folder, 1).rule, "father")
            self.assertEqual(L.waiting_path(self.folder, 1).read_bytes().decode("utf-8").count("rule\t"), 1)
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_the_last_names_dialog_shows_no_waiting_without_a_waiting_file(self):
        self._real_saves()
        dialog = self.app.last_names()
        try:
            self.assertEqual(dialog._vf2_waiting_var.get(), "")
            self.assertFalse(dialog._vf2_waiting_frame.winfo_manager())
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    def test_a_confirmed_last_names_apply_backs_up_renames_and_keeps_the_rules(self):
        import vf2_last_names as L
        import vf2_save_reader as reader
        self._real_saves()
        dialog = self.app.last_names()
        rows = dialog._vf2_state["rows"]
        rows[0][1].set(L.OWN_RULES["list"])                                     # Elsa's own rule
        rows[0][2].set("Lee")
        rows[1][2].set("Bo")
        with mock.patch.object(gui.messagebox, "askyesno", return_value=True) as ask:
            dialog._vf2_start()
        self.assertIn("Elsa -> Elsa Lee", ask.call_args.args[1])
        save = reader.read_family_save(self.folder / "Virtual Families 21.ldw")
        self.assertEqual([v.name for v in save.household()][:3], ["Elsa Lee", "Paulolo Bo", "Merlino"])
        record = L.read_record(self.folder, 1)
        self.assertEqual(record.own, {("Elsa Lee", 26, 35, "Female"): "list"})
        self.assertTrue(sb.list_backups(self.folder))
        self.assertEqual(self.app.status_var.get(), "Last Names: 2 family member(s) renamed.")
        dialog.destroy()

    def test_a_running_game_stops_last_names(self):
        self._real_saves()
        before = self._snapshot()

        class Running(NoGame):
            def find_game(self, save_folder_name):
                return [(7, save_folder_name + ".exe")]

        dialog = self.app.last_names()
        dialog._vf2_state["rows"][0][2].set("Lee")
        with mock.patch.object(sb, "WindowsProcesses", Running), \
                mock.patch.object(gui.messagebox, "askyesno", return_value=True):
            dialog._vf2_start()
        self.assertEqual(self._snapshot(), before)
        self.error.assert_called_once()
        self.assertEqual(self.app.status_var.get(), "Last Names: nothing was changed.")
        dialog.destroy()

    # -- Copy Player Slot ---------------------------------------------------

    def test_copy_player_slot_is_on_the_tools_tab_with_a_guide(self):
        self.assertIn("copy_player_slot", self.app.help_keys)

    def _pick_target(self, dialog, label: str) -> None:
        values = list(dialog._vf2_target_box.cget("values"))
        dialog._vf2_target_box.current(values.index(label))
        dialog._vf2_target_box.event_generate("<<ComboboxSelected>>")
        dialog.update()

    def test_the_copy_dialog_offers_families_and_every_other_slot(self):
        self._real_saves()
        dialog = self.app.copy_player_slot()
        try:
            self.assertEqual(dialog._vf2_slot_list.get(0), "Save 1: Lorsieab2")
            self.assertEqual(dialog._vf2_slot_list.curselection(), (0,))
            # The real settings mark slots 1-3 in use, but only slot 1 has a save: 2, 3 and 4 are empty (the game
            # sees "Virtual Families 2<N>.ldw" as its players); slot 5 holds a file, offered only to be replaced.
            self.assertEqual(list(dialog._vf2_target_box.cget("values")),
                             ["Save 1: Lorsieab2 (replace)", "Save 2 (empty)", "Save 3 (empty)", "Save 4 (empty)",
                              "Save 5: (a save the game cannot load) (replace)"])
            self.assertEqual(dialog._vf2_target_var.get(), "Save 2 (empty)")
            self._pick_target(dialog, "Save 1: Lorsieab2 (replace)")
            dialog._vf2_name_var.set("The Copies")
            self.assertIn("other than the family's own", dialog._vf2_problem_var.get())
            self._pick_target(dialog, "Save 4 (empty)")
            dialog._vf2_name_var.set("")
            self.assertEqual(str(dialog._vf2_copy_button.cget("state")), "disabled")
            dialog._vf2_name_var.set("NEW PLAYER")
            self.assertIn("empty slot", dialog._vf2_problem_var.get())
            dialog._vf2_name_var.set("The Copies")
            self.assertEqual(dialog._vf2_problem_var.get(), "")
            self.assertEqual(str(dialog._vf2_copy_button.cget("state")), "normal")
        finally:
            dialog.destroy()

    def test_the_copy_asks_first_and_no_changes_nothing(self):
        import vf2_copy_slot as cs
        self._real_saves()
        before = self._snapshot()
        dialog = self.app.copy_player_slot()
        self._pick_target(dialog, "Save 4 (empty)")
        dialog._vf2_name_var.set("The Copies")
        asked = []

        def answer_no(parent, text):
            asked.append(text)
            return False

        with mock.patch.object(self.app, "_confirm_copy", answer_no):
            dialog._vf2_start()
        self.assertEqual(asked, [cs.confirmation_text(self.folder, 1, b"Lorsieab2", 4, "The Copies")])
        self.assertEqual(self._snapshot(), before)
        self.assertFalse((self.folder / "Backups").exists())
        dialog.destroy()

    def test_replacing_a_family_warns_and_no_changes_nothing_yes_replaces(self):
        import gzip
        import vf2_save_reader as reader
        self._real_saves()
        fixtures = ROOT / "tests" / "fixtures" / "vf2_saves"
        (self.folder / "Virtual Families 22.ldw").write_bytes(
            gzip.decompress((fixtures / "pending_birth_slot1.ldw.gz").read_bytes()))
        old = reader.read_family_save(self.folder / "Virtual Families 22.ldw").nickname
        before = self._snapshot()
        dialog = self.app.copy_player_slot()
        self._pick_target(dialog, f"Save 2: {old} (replace)")
        dialog._vf2_name_var.set("The Copies")
        asked = []
        with mock.patch.object(self.app, "_confirm_copy", lambda parent, text: asked.append(text) or False):
            dialog._vf2_start()
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0].startswith(f"Save 2 holds the {old} family. It will be replaced by a copy of "
                                            "Lorsieab2 (Save 1), named The Copies. The whole save folder ("))
        self.assertTrue(asked[0].endswith(". Replace it?"))
        self.assertEqual(self._snapshot(), before)                   # No: nothing changed, not even a backup
        self.assertFalse((self.folder / "Backups").exists())
        with mock.patch.object(self.app, "_confirm_copy", return_value=True):
            dialog._vf2_start()
        self.assertEqual(reader.read_family_save(self.folder / "Virtual Families 22.ldw").nickname, "The Copies")
        kept = [p for p in (self.folder / "Backups").iterdir() if "Replaced Save" in p.name]
        self.assertEqual(len(kept), 1)
        self.assertTrue(kept[0].name.endswith(" Replaced Save 2"))
        self.assertEqual((kept[0] / "Virtual Families 22.ldw").read_bytes(), before[Path("Virtual Families 22.ldw")])
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), before[Path("Virtual Families 21.ldw")])
        dialog.destroy()

    def test_the_prompt_names_everything_and_its_default_is_no(self):
        import vf2_copy_slot as cs
        text = cs.confirmation_text(self.folder, 1, b"Lorsieab2", 4, "The Copies")
        for part in ("Lorsieab2 (Save 1)", "Save 4", "named The Copies", str(self.folder), "backed up first"):
            self.assertIn(part, text)
        import tkinter as tk
        parent = self.app.root
        for key in ("<Return>", "<Escape>"):
            with self.subTest(key=key):
                holder = tk.Toplevel(parent)

                missed = []

                def press(key=key, holder=holder):
                    window = holder._vf2_confirm
                    window.focus_force()
                    window.update()
                    window.event_generate(key)

                def give_up(holder=holder, missed=missed):        # never hang the suite
                    window = getattr(holder, "_vf2_confirm", None)
                    if window is not None and window.winfo_exists():
                        missed.append(True)
                        window.destroy()

                holder.after(50, press)
                holder.after(3000, give_up)
                self.assertFalse(self.app._confirm_copy(holder, text))
                self.assertEqual(missed, [], f"{key} did not close the prompt")
                holder.destroy()
        holder = tk.Toplevel(parent)

        def press_yes():
            # Anywhere in the prompt: its controls are on a page that scrolls both ways (the owner, 2026-12-12).
            found, todo = [], list(holder._vf2_confirm.winfo_children())
            while todo:
                widget = todo.pop()
                todo.extend(widget.winfo_children())
                if widget.winfo_class() == "TButton" and str(widget.cget("text")) == "Yes":
                    found.append(widget)
            [button.invoke() for button in found]

        holder.after(50, press_yes)
        holder.after(3000, lambda: holder._vf2_confirm.winfo_exists() and holder._vf2_confirm.destroy())
        self.assertTrue(self.app._confirm_copy(holder, text))
        holder.destroy()

    def test_a_confirmed_copy_backs_up_and_copies(self):
        import vf2_save_reader as reader
        self._real_saves()
        dialog = self.app.copy_player_slot()
        self._pick_target(dialog, "Save 4 (empty)")
        dialog._vf2_name_var.set("The Copies")
        with mock.patch.object(self.app, "_confirm_copy", return_value=True):
            dialog._vf2_start()
        self.assertEqual(reader.read_family_save(self.folder / "Virtual Families 24.ldw").nickname, "The Copies")
        self.assertEqual(reader.read_settings(self.folder / "Virtual Families 20.ldw").player_names[3], "The Copies")
        backups = sb.list_backups(self.folder)
        self.assertTrue(backups and backups[0].before_copy)
        self.assertIn("copied to Save 4 as The Copies", self.app.status_var.get())
        self.assertTrue(dialog.winfo_exists())
        dialog.destroy()

    def test_a_running_game_stops_the_copy(self):
        self._real_saves()
        before = self._snapshot()

        class Running(NoGame):
            def find_game(self, save_folder_name):
                return [(7, save_folder_name + ".exe")]

        dialog = self.app.copy_player_slot()
        dialog._vf2_name_var.set("The Copies")
        with mock.patch.object(sb, "WindowsProcesses", Running), \
                mock.patch.object(self.app, "_confirm_copy", return_value=True):
            dialog._vf2_start()
        self.assertEqual(self._snapshot(), before)
        self.error.assert_called_once()
        self.assertIn("Close the game first", self.error.call_args[0][1])
        self.assertEqual(self.app.status_var.get(), "Copy Player Slot: nothing was copied.")
        dialog.destroy()

    # -- Copy Player Slot: Move and Delete -----------------------------------

    def test_move_asks_with_the_full_list_and_no_changes_nothing_yes_moves(self):
        import vf2_save_reader as reader
        self._real_saves()
        before = self._snapshot()
        dialog = self.app.copy_player_slot()
        dialog._vf2_mode_var.set("move")
        dialog.update()
        self.assertEqual(str(dialog._vf2_copy_button.cget("text")), "Move...")
        self._pick_target(dialog, "Save 4 (empty)")
        self.assertEqual(dialog._vf2_problem_var.get(), "")
        self.assertEqual(str(dialog._vf2_copy_button.cget("state")), "normal")
        shown = []
        with mock.patch.object(self.app, "_confirm_preview",
                               lambda parent, title, text, lines, question: shown.append((title, lines)) or False):
            dialog._vf2_start()
        self.assertEqual(shown[0][0], "Move Player Slot")
        self.assertIn("Virtual Families 21.ldw  ->  Virtual Families 24.ldw", shown[0][1])
        self.assertEqual(self._snapshot(), before)
        self.assertFalse((self.folder / "Backups").exists())
        self.assertEqual(self.app.status_var.get(), "Move Player Slot: nothing was moved.")
        with mock.patch.object(self.app, "_confirm_preview", return_value=True):
            dialog._vf2_start()
        self.assertFalse((self.folder / "Virtual Families 21.ldw").exists())
        self.assertEqual((self.folder / "Virtual Families 24.ldw").read_bytes(), before[Path("Virtual Families 21.ldw")])
        self.assertEqual(reader.read_settings(self.folder / "Virtual Families 20.ldw").player_names[0], "NEW PLAYER")
        self.assertTrue(sb.list_backups(self.folder)[0].before_move)
        self.assertIn("moved from Save 1 to Save 4", self.app.status_var.get())
        dialog.destroy()

    def _report(self, slot: int = 1) -> Path:
        report = (self.folder / "Virtual Families 2 Patcher" / f"Save {slot}" / "Logs" / "Reconciliation"
                  / f"Virtual Families 2 Reconciliation - Save {slot}.txt")
        report.parent.mkdir(parents=True)
        report.write_bytes(b"Save 1: Testfamily\r\n")
        return report

    def test_a_copy_leaves_the_report_out_and_says_so_only_in_the_run_log(self):
        self._real_saves()
        self._report()
        dialog = self.app.copy_player_slot()
        self._pick_target(dialog, "Save 4 (empty)")
        dialog._vf2_name_var.set("The Copies")
        with mock.patch.object(self.app, "_confirm_copy", return_value=True):
            dialog._vf2_start()
        self.assertFalse((self.folder / "Virtual Families 2 Patcher" / "Save 4" / "Logs" / "Reconciliation").exists())
        shown = self.info.call_args[0][1]
        self.assertIn("copied to Save 4", shown)
        self.assertNotIn("Reconciliation", shown)                   # Run Log only, as the Virtual Families 1 patcher
        self.assertIn("Copy Player Slot: Save 1's Logs\\Reconciliation (1 file(s)) was left out of the copy; Save 4's is "
                      "written again the next time a family window shows it.", self.app.log_text.get("1.0", "end"))
        dialog.destroy()

    def test_a_copy_says_a_time_skip_under_way_was_not_copied(self):
        """Copy leaves a time skip under way out (a second time skip of one purchase) and says so in its message and
        in the Run Log."""
        from test_copy_slot import TIME_SKIP, time_skip_file
        self._real_saves()
        skip = self.folder / TIME_SKIP / "Virtual Families 21.ldw.dat"
        skip.parent.mkdir(parents=True)
        skip.write_bytes(time_skip_file())
        dialog = self.app.copy_player_slot()
        self._pick_target(dialog, "Save 4 (empty)")
        dialog._vf2_name_var.set("The Copies")
        with mock.patch.object(self.app, "_confirm_copy", return_value=True):
            dialog._vf2_start()
        self.assertFalse((self.folder / TIME_SKIP / "Virtual Families 24.ldw.dat").exists())
        shown = self.info.call_args[0][1]
        self.assertIn("Not copied: Virtual Families 21.ldw.dat (the time skip under way, years lived 6 of 20: it goes "
                      "on in Save 1 and Save 4 starts with none, so it is never lived or paid for twice).", shown)
        self.assertIn("Copy Player Slot: Virtual Families 2 Patcher Data\\Time Skip\\Virtual Families 21.ldw.dat was "
                      "not copied (the time skip under way, years lived 6 of 20: it goes on in Save 1 and Save 4 "
                      "starts with none, so it is never lived or paid for twice).", self.app.log_text.get("1.0", "end"))
        dialog.destroy()

    def test_a_move_recycles_the_old_reconciliation_report_and_says_so_in_the_run_log(self):
        import vf2_move_slot as ms
        from test_delete_slot import FakeBin
        self._real_saves()
        report = self._report()
        bin_ = FakeBin(self.folder)
        dialog = self.app.copy_player_slot()
        dialog._vf2_mode_var.set("move")
        dialog.update()
        self._pick_target(dialog, "Save 4 (empty)")
        with mock.patch.object(ms, "_shell", bin_), \
                mock.patch.object(ms, "too_long_for_the_recycle_bin", lambda path: False), \
                mock.patch.object(self.app, "_confirm_preview", return_value=True):
            dialog._vf2_start()
        self.assertEqual(bin_.files, [report])
        self.assertFalse(report.exists())
        self.assertIn("Move Player Slot: Save 1's old reconciliation report (1 file(s) in Logs\\Reconciliation) was "
                      "sent to the Recycle Bin, not moved; Save 4's is written again the next time a family window "
                      "shows it.", self.app.log_text.get("1.0", "end"))
        dialog.destroy()

    def test_delete_lists_every_slot_with_files_and_asks_twice(self):
        import vf2_delete_slot as ds
        self._real_saves()
        before = self._snapshot()
        dialog = self.app.copy_player_slot()
        dialog._vf2_mode_var.set("delete")
        dialog.update()
        self.assertEqual(str(dialog._vf2_copy_button.cget("text")), "Delete...")
        listed = [dialog._vf2_slot_list.get(k) for k in range(dialog._vf2_slot_list.size())]
        self.assertEqual(listed, [label for _slot, label in ds.deletable_slots(self.folder)])
        self.assertEqual(listed[0], "Save 1: Lorsieab2")
        asked, shown = [], []
        with mock.patch.object(self.app, "_confirm_preview",
                               lambda parent, title, text, lines, question: shown.append(question) or True), \
                mock.patch.object(self.app, "_confirm_copy",
                                  lambda parent, text, title="": asked.append((title, text)) or False), \
                mock.patch.object(ds, "_shell", side_effect=AssertionError("never the real Recycle Bin")), \
                mock.patch.object(ds, "warm_recycle_bin"):
            dialog._vf2_start()
        self.assertEqual(shown, ["Delete it?"])
        self.assertEqual(asked[0][0], "Delete Player Slot")
        self.assertTrue(asked[0][1].startswith("Delete Lorsieab2 from Save 1?"))
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(self.app.status_var.get(), "Delete Player Slot: nothing was deleted.")
        dialog.destroy()

    # -- Game Speed ---------------------------------------------------------

    def _speed_saves(self):
        """Slot 1: a copy of a real paused family save; slot 2: a real one at normal speed."""
        import gzip
        fixtures = ROOT / "tests" / "fixtures" / "vf2_saves"
        (self.folder / "Virtual Families 21.ldw").write_bytes(
            gzip.decompress((fixtures / "one_generation_slot3.ldw.gz").read_bytes()))
        (self.folder / "Virtual Families 22.ldw").write_bytes(
            gzip.decompress((fixtures / "pending_birth_slot1.ldw.gz").read_bytes()))

    def test_game_speed_is_on_the_tools_tab_with_a_guide(self):
        labels = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    labels.append(str(child.cget("text")))
                except Exception:
                    pass
                walk(child)

        walk(self.app.tools_tab)
        self.assertIn("Game Speed...", labels)
        self.assertIn("game_speed", self.app.help_keys)

    # -- Game Mechanics -----------------------------------------------------

    def test_game_mechanics_is_on_the_tools_tab_with_a_guide_and_opens_once(self):
        labels = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    labels.append(str(child.cget("text")))
                except Exception:
                    pass
                walk(child)

        walk(self.app.tools_tab)
        self.assertIn("Game Mechanics...", labels)
        self.assertIn("game_mechanics", self.app.help_keys)
        before = self._snapshot()
        window = self.app.game_mechanics()
        try:
            self.assertEqual(window.title(), "Game Mechanics")
            self.assertIs(self.app.game_mechanics(), window)        # a second click brings the same window
            self.assertIn("VERIFIED-C", window.mechanics_page.get("1.0", "end"))
        finally:
            window.destroy()
        self.assertEqual(self._snapshot(), before)                   # the saves are untouched
        self.assertIsNot(self.app.game_mechanics(), window)          # closed: a new one opens

    def test_game_speed_dialog_shows_each_speed_and_sets_one(self):
        import vf2_game_speed as gsp
        self._speed_saves()
        dialog = self.app.game_speed()
        try:
            self.assertEqual(dialog._vf2_slot_list.curselection(), (0,))
            self.assertTrue(dialog._vf2_slot_list.get(0).startswith("Save 1: "))
            self.assertEqual(dialog._vf2_target_var.get(), "Normal")       # slot 1 is paused
            dialog._vf2_target_var.set("Paused")
            self.assertIn("already", dialog._vf2_problem_var.get())
            self.assertEqual(str(dialog._vf2_set_button.cget("state")), "disabled")
            before = self._snapshot()
            dialog._vf2_start()                                          # refused: nothing is written
            self.assertEqual(self._snapshot(), before)
            dialog._vf2_choose(1)
            self.assertEqual(dialog._vf2_target_var.get(), "Paused")
            with mock.patch.object(gui.messagebox, "askyesno", return_value=True) as ask:
                dialog._vf2_start()
            self.assertIn("from Normal to Paused", ask.call_args[0][1])
            self.assertTrue(dialog.winfo_exists())                       # it stays open, as Rename Family does
        finally:
            if dialog.winfo_exists():
                dialog.destroy()
        states = {s.slot: s.state.label for s in gsp.read_slots(self.folder) if s.state}
        self.assertEqual(states, {1: "Paused", 2: "Paused"})
        self.assertTrue(sb.list_backups(self.folder)[0].before_speed_change)
        self.assertEqual(self.app.status_var.get(), "Game Speed: Save 2 is now Paused.")
        self.info.assert_called()

    def test_a_running_game_stops_the_speed_change(self):
        self._speed_saves()
        before = self._snapshot()

        class Running(NoGame):
            def find_game(self, save_folder_name):
                return [(7, save_folder_name + ".exe")]

        dialog = self.app.game_speed()
        with mock.patch.object(sb, "WindowsProcesses", Running), \
                mock.patch.object(gui.messagebox, "askyesno", return_value=True):
            dialog._vf2_start()
        self.assertEqual(self._snapshot(), before)
        self.error.assert_called_once()
        self.assertIn("Close the game first", self.error.call_args[0][1])
        self.assertEqual(self.app.status_var.get(), "Game Speed: nothing was changed.")

    def test_setting_normal_warns_that_the_game_catches_up_the_time_until_next_played(self):
        self._speed_saves()
        dialog = self.app.game_speed()
        try:
            with mock.patch.object(gui.messagebox, "askyesno", return_value=False) as ask:
                dialog._vf2_start()                                  # slot 1 is paused: Normal is offered
                self.assertIn("catch up the time from now", ask.call_args[0][1])
                dialog._vf2_choose(1)
                dialog._vf2_start()                                  # slot 2 to Paused: no warning
                self.assertNotIn("catch up", ask.call_args[0][1])
        finally:
            dialog.destroy()

    def test_game_speed_sets_the_speed_in_a_backup_and_pauses_old_backups(self):
        import tkinter as tk
        import vf2_game_speed as gsp
        sys.path.insert(0, str(ROOT / "tests"))
        from test_backup_game_speed import live, old_backup
        self._speed_saves()
        backup = old_backup(self.folder)
        live_before = live(self.folder)
        dialog = self.app.game_speed()
        try:
            self.assertEqual(str(dialog._vf2_backup_speed_button.cget("state")), "normal")
            self.assertTrue(dialog._vf2_pause_backups_var.get())
            self.assertTrue(dialog._vf2_pause_backups_box.cget("text").startswith(
                "Set the game speed to Paused in 1 backed-up save(s)"))
            self.assertEqual(dialog._vf2_pick_label.cget("text"), "Set other saves to Paused: none chosen")
            with mock.patch.object(gui.messagebox, "askyesno", return_value=True) as ask:
                dialog._vf2_backup_speed_button.invoke()
                window = next(w for w in self.root.winfo_children()
                              if isinstance(w, tk.Toplevel) and hasattr(w, "_vf2_apply"))
                self.assertTrue(window._vf2_backup_labels[0].startswith("1. 2026-01-02 03:04:05 (Save 1, Save 2)"))
                self.assertTrue(list(window._vf2_save_box.cget("values"))[0].endswith("- Paused"))
                window._vf2_speed_var.set("Normal")
                window._vf2_apply()
                self.assertIn("Save 1 in backup 2026-01-02 03:04:05 to Normal", ask.call_args[0][1])
                self.assertIn("catch up", ask.call_args[0][1])
                shown = self.info.call_args[0][1]
                self.assertIn("Virtual Families 21.ldw: Normal (was Paused)", shown)
                self.assertIn("Your own saves were not changed.", shown)
                window._vf2_close()
                self.assertTrue(dialog._vf2_pause_backups_box.cget("text").startswith(
                    "Set the game speed to Paused in 2 backed-up save(s)"))
                with mock.patch.object(gui.filedialog, "askopenfilenames",
                                       return_value=[str(self.folder / "Virtual Families 22.ldw")]):
                    dialog._vf2_pick_saves()
                self.assertEqual(dialog._vf2_pick_label.cget("text"), "Set other saves to Paused: 1 chosen")
                dialog._vf2_pause_now()
                self.assertIn("Set the game speed to Paused in 3 save(s)?", ask.call_args[0][1])
            text = self.info.call_args[0][1]
            self.assertTrue(text.startswith("Game speed set to Paused in 2 save(s)"))
            self.assertIn("Virtual Families 22.ldw (not a family's save", text)
            self.assertEqual(without_reconciliation_reports(live(self.folder)), live_before)
            self.assertEqual(gsp.unpaused_backup_saves(self.folder), [])
            self.assertFalse(dialog._vf2_pause_backups_var.get())
            self.assertEqual(dialog._vf2_pick_label.cget("text"), "Set other saves to Paused: none chosen")
            self.assertEqual(backup.name, "Backup 2026-01-02 03-04-05")
        finally:
            dialog.destroy()

    def test_the_backup_speed_controls_are_off_without_backups(self):
        self._speed_saves()
        dialog = self.app.game_speed()
        try:
            self.assertEqual(str(dialog._vf2_backup_speed_button.cget("state")), "disabled")
            self.assertFalse(dialog._vf2_pause_backups_var.get())
            self.assertEqual(str(dialog._vf2_pause_button.cget("state")), "disabled")
            self.assertIsNone(self.app._backup_speed_dialog(dialog, self.folder))
        finally:
            dialog.destroy()

    # -- Add Earlier Deaths to Revive ---------------------------------------

    def test_revive_records_records_the_dead_and_reads_the_saves_only(self):
        sys.path.insert(0, str(ROOT / "tests"))
        import test_revive as tr
        import vf2_revive
        (self.folder / "Virtual Families 21.ldw").write_bytes(tr.family())
        (self.folder / "Virtual Families 25.ldw").unlink()
        save = (self.folder / "Virtual Families 21.ldw").read_bytes()
        self.assertIn("revive_records", self.app.help_keys)
        dialog = self.app.revive_records()
        try:
            self.assertEqual(dialog.title(), "Add Earlier Deaths to Revive")
            self.assertEqual({f.name: v.get() for f, v in dialog._vf2_choices}, {FOLDER: True})
            with mock.patch.object(self.app, "_hold"):
                dialog._vf2_start()
        finally:
            if dialog.winfo_exists():
                dialog.destroy()
        self.assertEqual((self.folder / "Virtual Families 21.ldw").read_bytes(), save)
        records = vf2_revive.read_file(vf2_revive.sidecar_path(self.folder, 1).read_bytes())
        self.assertEqual(sorted(s.name_text for s in records.entries), ["Bob", tr.FAY_SHORT])
        self.assertEqual(self.app.status_var.get(), "Add Earlier Deaths to Revive: 1 save folder(s) read.")


if __name__ == "__main__":
    unittest.main()
