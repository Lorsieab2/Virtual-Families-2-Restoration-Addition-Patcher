#!/usr/bin/env python3
import argparse
import json
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ELLIPSIS = chr(0x2026)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import offline_vf2_patcher as patcher
import offline_vf2_patcher_gui as gui


class OfflineVF2PatcherGUITests(unittest.TestCase):
    def test_prepare_output_dir_excludes_desktop_identifier_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "vanilla"
            output = root / "VF2-Test-Modded"
            sounds = source / "Sounds"
            sounds.mkdir(parents=True)
            (sounds / "keep.ogg").write_bytes(b"keep")
            (sounds / "chime3bX-DESKTOP-J6OI2AP.ogg").write_bytes(b"exclude")
            desktop_dir = source / "Images-DESKTOP-ABC123"
            desktop_dir.mkdir()
            (desktop_dir / "nested.png").write_bytes(b"exclude")

            patcher.prepare_output_dir(
                source,
                output,
                set(),
                argparse.Namespace(progress_callback=lambda _message: None),
            )

            self.assertEqual((output / "Sounds" / "keep.ogg").read_bytes(), b"keep")
            self.assertFalse((output / "Sounds" / "chime3bX-DESKTOP-J6OI2AP.ogg").exists())
            self.assertFalse((output / "Images-DESKTOP-ABC123").exists())

    def test_b150_creator_and_save_compatibility_messages_are_exact(self):
        self.assertEqual(
            gui.PROJECT_CREATOR_MESSAGE,
            'Created by Lorsieab2. This is a passion project dedicated to improving the '
            '"Virtual Families 2" experience!\n'
            'No copyright infringement intended! Please support the original game creators! :)',
        )
        self.assertEqual(
            gui.SAVE_COMPATIBILITY_NOTE,
            "Vanilla Virtual Families 2 saves are compatible with the modded version!",
        )

    def test_markup_segments_supports_bold_spans(self):
        self.assertEqual(
            gui.markup_segments("Adds **visible graphics** first."),
            [("Adds ", False), ("visible graphics", True), (" first.", False)],
        )

    def test_categorized_settings_groups_by_manifest_category(self):
        settings = {
            "core_executable": patcher.PatchSetting(
                id="core_executable",
                label="Patch game executable",
                description="",
                default=True,
                category="main",
            ),
            "custom_map": patcher.PatchSetting(
                id="custom_map",
                label="Custom map",
                description="",
                default=False,
                category="optional",
            ),
            "experimental_feature": patcher.PatchSetting(
                id="experimental_feature",
                label="Experimental feature",
                description="",
                default=False,
                category="experimental",
            ),
        }

        rows = gui.categorized_settings(settings)

        self.assertEqual(
            [category[0] for category in gui.SETTING_CATEGORIES],
            ["main", "optional", "experimental"],
        )
        self.assertEqual([row[0] for row in rows], ["main", "optional", "experimental"])
        self.assertEqual(rows[0][1:3], ("Main Patches", "#00802b"))
        self.assertEqual(rows[1][1:3], ("Optional Patches", "#000000"))
        self.assertEqual(rows[2][1:3], ("Experimental", "#b30000"))
        self.assertEqual([setting.id for setting in rows[0][3]], ["core_executable"])
        self.assertEqual([setting.id for setting in rows[1][3]], ["custom_map"])
        self.assertEqual([setting.id for setting in rows[2][3]], ["experimental_feature"])

    def test_setting_ids_for_category_handles_defaults(self):
        settings = {
            "core_executable": patcher.PatchSetting(
                id="core_executable",
                label="Patch game executable",
                description="",
                default=True,
            ),
            "custom_map": patcher.PatchSetting(
                id="custom_map",
                label="Custom map",
                description="",
                default=False,
                category="optional",
            ),
        }

        self.assertEqual(gui.setting_ids_for_category(settings, "main"), ["core_executable"])
        self.assertEqual(gui.setting_ids_for_category(settings, "optional"), ["custom_map"])
        self.assertEqual(gui.setting_ids_for_category(settings, "experimental"), [])

    def test_estimate_wrapped_lines_expands_long_descriptions(self):
        measure = len

        self.assertEqual(gui.estimate_wrapped_lines("short text", 20, measure), 1)
        self.assertGreaterEqual(
            gui.estimate_wrapped_lines("this description should wrap onto another visible line", 18, measure),
            3,
        )

    def test_build_apply_namespace_uses_exact_checkbox_selection(self):
        settings = {
            "holiday_furniture": patcher.PatchSetting(
                id="holiday_furniture",
                label="Add Holiday furniture",
                description="",
                default=False,
            ),
            "mobile_furniture": patcher.PatchSetting(
                id="mobile_furniture",
                label="Add mobile furniture",
                description="",
                default=True,
            ),
        }
        args = gui.build_apply_namespace(
            game_dir="C:\\Games\\VF2",
            manifest="patches\\vf2.json",
            output_dir="",
            output_parent_dir="D:\\VF2 Builds",
            backup_dir="",
            log=None,
            dry_run=True,
            settings=settings,
            selected_settings={"holiday_furniture"},
        )

        self.assertEqual(args.game_dir, "C:\\Games\\VF2")
        self.assertEqual(args.manifest, "patches\\vf2.json")
        self.assertIsNone(args.output_dir)
        self.assertEqual(args.output_parent_dir, "D:\\VF2 Builds")
        self.assertIsNone(args.backup_dir)
        self.assertIsNone(args.log)
        self.assertTrue(args.dry_run)
        self.assertTrue(args.disable_all)
        self.assertEqual(args.enable, ["holiday_furniture"])

        manifest = {
            "settings": [
                {"id": "holiday_furniture", "default": False},
                {"id": "mobile_furniture", "default": True},
            ]
        }
        _, enabled = patcher.resolve_enabled_settings(manifest, args)
        self.assertEqual(enabled, {"holiday_furniture"})

    def test_build_apply_namespace_rejects_unknown_selected_setting(self):
        settings = {
            "holiday_outfits": patcher.PatchSetting(
                id="holiday_outfits",
                label="Add Holiday outfits",
                description="",
                default=False,
            )
        }

        with self.assertRaises(patcher.PatchError):
            gui.build_apply_namespace(
                game_dir="C:\\Games\\VF2",
                manifest="patches\\vf2.json",
                settings=settings,
                selected_settings={"mobile_furniture"},
            )

    def test_build_restore_namespace_uses_optional_game_dir(self):
        args = gui.build_restore_namespace(
            backup_dir="C:\\Games\\VF2\\.vf2_patch_backups\\example",
            game_dir="",
            log="",
        )

        self.assertEqual(args.backup_dir, "C:\\Games\\VF2\\.vf2_patch_backups\\example")
        self.assertIsNone(args.game_dir)
        self.assertIsNone(args.log)

    def test_restore_button_never_restores_into_the_vanilla_folder_field(self):
        # B196: Restore Backup passed the vanilla game folder field as the
        # restore destination, so a modded-output backup was written into the
        # vanilla install and vanilla files it recorded as absent were deleted.
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "VF2-BTest-Modded"
            backup = output / ".vf2_patch_backups" / "b1"
            backup.mkdir(parents=True)
            (backup / patcher.BACKUP_MANIFEST).write_text(
                json.dumps({"game_dir": str(output), "files": []}), encoding="utf-8"
            )
            vanilla = Path(tmp) / "Virtual Families 2"
            vanilla.mkdir()

            class Var:
                def __init__(self, value):
                    self.value = value

                def get(self):
                    return self.value

            calls = []
            fake = mock.Mock()
            fake.restore_backup_var = Var(str(backup))
            fake.game_dir_var = Var(str(vanilla))
            fake.restore_log_var = Var("")
            fake._run_worker = lambda label, func, **kw: calls.append(func)
            prompts = []

            def ask(title, message):
                prompts.append(message)
                return True

            with mock.patch.object(gui.messagebox, "askyesno", side_effect=ask), mock.patch.object(
                patcher, "restore_backup", side_effect=lambda args: args
            ):
                gui.VF2PatcherGUI.start_restore(fake)
                self.assertEqual(len(calls), 1)
                args = calls[0]()
            self.assertIsNone(args.game_dir)
            self.assertIn(str(output), prompts[0])
            self.assertNotIn(str(vanilla), prompts[0])

    def test_saved_paths_round_trip_local_settings_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "patcher_local_settings.json"

            gui.save_saved_paths(
                vanilla_game_dir="C:\\Games\\Virtual Families 2",
                modded_output_dir="C:\\Games\\VF2-B119-Modded",
                settings_path=settings_path,
            )

            self.assertEqual(
                gui.load_saved_paths(settings_path),
                {
                    "vanilla_game_dir": "C:\\Games\\Virtual Families 2",
                    "modded_output_dir": "C:\\Games\\VF2-B119-Modded",
                },
            )

            gui.save_saved_paths(
                vanilla_game_dir="",
                modded_output_dir="C:\\Games\\VF2-B120-Modded",
                settings_path=settings_path,
            )

            self.assertEqual(
                gui.load_saved_paths(settings_path),
                {
                    "vanilla_game_dir": "C:\\Games\\Virtual Families 2",
                    "modded_output_dir": "C:\\Games\\VF2-B120-Modded",
                },
            )

    def test_manifest_readiness_blocks_unready_rows_but_keeps_them_declared(self):
        manifest = {
            "setting_readiness": {
                "stop_feature": {"status": "STOP", "reason": "native bytes not authenticated"},
                "pending_feature": {"status": "pending", "runtime_ready": False, "reason": "awaiting readback"},
                "unlinked_feature": {"link_status": "unlinked"},
                "runtime_feature": {"runtime_ready": False},
            },
            "settings": [
                {"id": "stop_feature", "default": True},
                {"id": "pending_feature", "default": False},
                {"id": "unlinked_feature", "default": False},
                {"id": "runtime_feature", "default": False},
                {"id": "ready_feature", "default": True, "runtime_ready": True, "linked": True},
            ],
        }

        settings = patcher.manifest_settings(manifest)

        self.assertEqual(
            set(settings),
            {"stop_feature", "pending_feature", "unlinked_feature", "runtime_feature", "ready_feature"},
        )
        self.assertTrue(settings["stop_feature"].blocked)
        self.assertIn("manifest status=STOP", settings["stop_feature"].readiness_reason)
        self.assertIn("runtime_ready=false", settings["pending_feature"].readiness_reason)
        self.assertIn("manifest status=unlinked", settings["unlinked_feature"].readiness_reason or "")
        self.assertIn("runtime_ready=false", settings["runtime_feature"].readiness_reason)
        self.assertFalse(settings["ready_feature"].blocked)
        self.assertEqual(
            set(setting.id for _key, _label, _color, rows in gui.categorized_settings(settings) for setting in rows),
            set(settings),
        )
        log = patcher.settings_log(settings, set())
        self.assertIn("stop_feature", log["blocked"])
        self.assertFalse(next(row for row in log["available"] if row["id"] == "stop_feature")["selectable"])
        self.assertTrue(next(row for row in log["available"] if row["id"] == "ready_feature")["selectable"])

    def test_enable_all_and_gui_selection_reject_blocked_settings(self):
        manifest = {
            "settings": [
                {"id": "blocked_feature", "default": False, "status": "pending", "runtime_ready": False, "reason": "not linked"},
                {"id": "ready_feature", "default": False},
            ]
        }
        args = patcher.argparse.Namespace(
            enable_all=True,
            disable_all=False,
            enable=None,
            disable=None,
        )

        with self.assertRaisesRegex(patcher.PatchError, r"blocked_feature: .*runtime_ready=false"):
            patcher.resolve_enabled_settings(manifest, args)

        settings = patcher.manifest_settings(manifest)
        with self.assertRaisesRegex(patcher.PatchError, r"Cannot select blocked setting\(s\): blocked_feature: .*"):
            gui.build_apply_namespace(
                game_dir="C:\\Games\\VF2",
                manifest="patches\\vf2.json",
                settings=settings,
                selected_settings={"blocked_feature"},
            )

    def test_enable_all_leaves_experimental_settings_off(self):
        """Experimental settings default off and no "all" option turns them on: the command line's
        --enable-all and the GUI's Enable All leave them off; --enable (or ticking the box) turns one on."""
        manifest = {
            "settings": [
                {"id": "main_feature", "default": True, "category": "main"},
                {"id": "optional_feature", "default": False, "category": "optional"},
                {"id": "experimental_feature", "default": False, "category": "experimental"},
            ]
        }

        def args(**kw):
            base = dict(enable_all=False, disable_all=False, enable=None, disable=None)
            base.update(kw)
            return patcher.argparse.Namespace(**base)

        _settings, enabled = patcher.resolve_enabled_settings(manifest, args(enable_all=True))
        self.assertEqual(enabled, {"main_feature", "optional_feature"})
        _settings, enabled = patcher.resolve_enabled_settings(manifest, args())
        self.assertEqual(enabled, {"main_feature"})
        _settings, enabled = patcher.resolve_enabled_settings(
            manifest, args(enable_all=True, enable=["experimental_feature"]))
        self.assertEqual(enabled, {"main_feature", "optional_feature", "experimental_feature"})

        class FakeVar:
            def __init__(self):
                self.value = None

            def set(self, value):
                self.value = value

        settings = patcher.manifest_settings(manifest)
        self.assertTrue(settings["experimental_feature"].experimental)
        self.assertFalse(settings["optional_feature"].experimental)
        controller = object.__new__(gui.VF2PatcherGUI)
        controller.settings = settings
        controller.setting_vars = {setting_id: FakeVar() for setting_id in settings}
        controller._bulk_setting_change = mock.MagicMock()
        gui.VF2PatcherGUI.select_all_settings(controller)
        self.assertEqual({k: v.value for k, v in controller.setting_vars.items()},
                         {"main_feature": True, "optional_feature": True, "experimental_feature": False})

    def test_explicit_final_playtest_profile_allows_blocked_rows_only_with_profile_flag(self):
        manifest = {
            "final_playtest_profile": {
                "id": "final_playtest_all_enabled",
                "default_on": ["behavior_patches"],
                "explicitly_default_off": ["no_ai_icons"],
            },
            "settings": [
                {"id": "core_executable", "default": True},
                {"id": "holiday_furniture", "default": True},
                {
                    "id": "behavior_patches",
                    "default": False,
                    "status": "pending",
                    "runtime_ready": False,
                    "linked": False,
                    "reason": "readback pending",
                },
                {"id": "same_sex_marriage", "default": False},
                {"id": "custom_lorsieab2_map_images", "default": False},
                {"id": "transparent_menu_bar", "default": False},
                {"id": "no_ai_icons", "default": True},
            ],
        }
        normal_args = patcher.argparse.Namespace(
            enable_all=True,
            disable_all=False,
            enable=None,
            disable=None,
        )
        with self.assertRaisesRegex(patcher.PatchError, r"behavior_patches: .*runtime_ready=false"):
            patcher.resolve_enabled_settings(manifest, normal_args)

        playtest_args = patcher.argparse.Namespace(
            enable_all=False,
            disable_all=False,
            enable=None,
            disable=None,
            final_playtest_all_enabled=True,
        )
        _settings, enabled = patcher.resolve_enabled_settings(manifest, playtest_args)
        self.assertEqual(
            enabled,
            {"core_executable", "holiday_furniture", "behavior_patches"},
        )

    def test_final_playtest_profile_rejects_unknown_default_on_id(self):
        args = patcher.argparse.Namespace(
            enable_all=False,
            disable_all=False,
            enable=None,
            disable=None,
            final_playtest_all_enabled=True,
        )
        manifest = {
            "final_playtest_profile": {
                "id": "final_playtest_all_enabled",
                "default_on": ["missing_feature"],
            },
            "settings": [{"id": "core_executable", "default": True}],
        }
        with self.assertRaisesRegex(
            patcher.PatchError,
            r"final_playtest_profile\.default_on references unknown setting\(s\): missing_feature",
        ):
            patcher.resolve_enabled_settings(manifest, args)

    def test_final_playtest_profile_allows_unknown_explicitly_off_optional_id(self):
        args = patcher.argparse.Namespace(
            enable_all=False,
            disable_all=False,
            enable=None,
            disable=None,
            final_playtest_all_enabled=True,
        )
        manifest = {
            "final_playtest_profile": {
                "id": "final_playtest_all_enabled",
                "explicitly_default_off": ["missing_visual_patch"],
            },
            "settings": [{"id": "core_executable", "default": True}],
        }
        _settings, enabled = patcher.resolve_enabled_settings(manifest, args)
        self.assertEqual(enabled, {"core_executable"})

    def test_final_playtest_flag_requires_explicit_manifest_profile(self):
        manifest = {"settings": [{"id": "same_sex_marriage", "default": False}]}
        args = patcher.argparse.Namespace(
            enable_all=False,
            disable_all=False,
            enable=None,
            disable=None,
            final_playtest_all_enabled=True,
        )
        with self.assertRaisesRegex(patcher.PatchError, r"requires an explicit final_playtest_all_enabled"):
            patcher.resolve_enabled_settings(manifest, args)

    def test_island_events_ready_for_player_qa_is_selectable(self):
        manifest = {
            "settings": [
                {
                    "id": "island_events",
                    "default": False,
                    "readiness": {
                        "status": "ready_for_player_qa",
                        "runtime_ready": True,
                        "linked": True,
                        "reason": "Static and linked validation are complete; live player QA remains.",
                    },
                },
                {"id": "blocked_feature", "default": False, "status": "pending", "runtime_ready": False},
            ]
        }
        settings = patcher.manifest_settings(manifest)
        self.assertFalse(settings["island_events"].blocked)
        self.assertTrue(settings["blocked_feature"].blocked)

        args = gui.build_apply_namespace(
            game_dir="C:\\Games\\VF2",
            manifest="patches\\vf2.json",
            settings=settings,
            selected_settings={"island_events"},
        )
        _, enabled = patcher.resolve_enabled_settings(manifest, args)
        self.assertEqual(enabled, {"island_events"})
        island_row = next(
            row for row in patcher.settings_log(settings, enabled)["available"]
            if row["id"] == "island_events"
        )
        self.assertTrue(island_row["selectable"])
        self.assertEqual(island_row["readiness_status"], "ready_for_player_qa")
        self.assertIsNone(island_row["readiness_reason"])
        self.assertNotEqual(island_row["readiness_status"], "verified")

    def test_gui_select_all_skips_blocked_settings(self):
        settings = {
            "blocked_feature": patcher.PatchSetting(
                id="blocked_feature",
                label="Blocked",
                description="",
                default=True,
                readiness_status="STOP",
                readiness_reason="manifest status=STOP; linked=false",
            ),
            "ready_feature": patcher.PatchSetting(
                id="ready_feature",
                label="Ready",
                description="",
                default=False,
            ),
        }

        class FakeVar:
            def __init__(self):
                self.value = None

            def set(self, value):
                self.value = value

        controller = object.__new__(gui.VF2PatcherGUI)
        controller.settings = settings
        controller.setting_vars = {setting_id: FakeVar() for setting_id in settings}
        gui.VF2PatcherGUI.select_all_settings(controller)

        self.assertFalse(controller.setting_vars["blocked_feature"].value)
        self.assertTrue(controller.setting_vars["ready_feature"].value)

    def test_saved_output_parent_path_round_trips_and_drives_namespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "patcher_local_settings.json"
            gui.save_saved_paths(
                modded_output_parent_dir="D:\\VF2 Builds",
                modded_output_dir="D:\\VF2 Builds\\Virtual Families 2 - Modded",
                settings_path=settings_path,
            )
            self.assertEqual(
                gui.load_saved_paths(settings_path),
                {
                    "modded_output_parent_dir": "D:\\VF2 Builds",
                    "modded_output_dir": "D:\\VF2 Builds\\Virtual Families 2 - Modded",
                },
            )

    def test_update_link_points_to_standalone_patcher_base_repo(self):
        # The owner: "Check for updates" opens the base GitHub repository,
        # not the releases page.
        self.assertEqual(
            gui.PATCHER_RELEASES_URL,
            "https://github.com/Lorsieab2/Virtual-Families-2-Restoration-Addition-Patcher/",
        )

    def test_manifest_build_label_prefers_explicit_build_number(self):
        self.assertEqual(gui.manifest_build_label({"name": "Virtual Families 2 Restoration/Addition Patcher B119"}), "B119")
        self.assertEqual(
            gui.manifest_build_label(
                {"output": {"default_exe_name": "Virtual Families 2 - Modded B120.exe"}}
            ),
            "B120",
        )
        self.assertEqual(gui.manifest_build_label({"name": "VF2 patcher"}), "")


class PleaseWaitFeedbackTests(unittest.TestCase):
    """The window must say it is working before it blocks.

    load_manifest_settings() runs on the Tk main thread, so nothing redraws
    until it returns; and during a run every print() the patcher makes is
    captured and only shown at the end, so the log stays empty through the
    verification pass. Both look like a frozen window.
    """

    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:  # pragma: no cover - tkinter is part of CPython
            self.skipTest("tkinter is not available")
        try:
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display available for Tk")
        self.root.withdraw()
        self.app = gui.VF2PatcherGUI(self.root)
        self.shown = []
        original = self.app._render_settings_placeholder

        def spy(text):
            self.shown.append(text)
            return original(text)

        self.app._render_settings_placeholder = spy

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _manifest(self, tmp):
        path = Path(tmp) / "manifest.json"
        path.write_text('{"target_files": [], "settings": []}', encoding="utf-8")
        return path

    def test_loading_shows_the_wait_popup_and_works_off_the_main_thread(self):
        """The load must run through the wait popup, not on the main thread.

        A status line plus one update_idletasks() still freezes the window --
        Windows relabels it "(Not Responding)" -- which is what the ported VV
        popup exists to prevent. So this asserts the mechanism, not a string:
        the work reaches _run_with_wait, and it does not run on the thread that
        is supposed to be pumping the event loop.
        """
        seen = {}
        original = self.app._run_with_wait

        def spy(message, work, keep_open=False):
            seen["message"] = message
            seen["caller_thread"] = threading.current_thread().ident
            seen["keep_open"] = keep_open

            def wrapped():
                seen["work_thread"] = threading.current_thread().ident
                return work()

            return original(message, wrapped, keep_open=keep_open)

        self.app._run_with_wait = spy
        with tempfile.TemporaryDirectory() as tmp:
            self.app.manifest_var.set(str(self._manifest(tmp)))
            self.assertTrue(self.app.load_manifest_settings())
        self.assertIn("Please wait", seen.get("message", ""))
        self.assertIn("Loading the patches", seen["message"])
        self.assertNotEqual(
            seen["work_thread"], seen["caller_thread"],
            "the work ran on the main thread, so the window would still freeze",
        )
        self.assertNotIn("Please wait", self.app.status_var.get())

    def _capture_after(self):
        """Watch for the run's end.

        _run_worker's worker never calls Tk: it puts its lines and its end in
        the app's queue (_worker_inbox), and the main thread empties it every
        WORKER_POLL_MS from a root.after() timer (_drain_worker_inbox). These
        tests never call mainloop() -- doing so would block the runner -- so
        _drain runs Tk's timers with root.update(). That still exercises the
        real _drain_worker_inbox and _finish_worker.
        """
        finished = []
        original = self.app._finish_worker

        def spy(*args, **kwargs):
            finished.append(args)
            return original(*args, **kwargs)

        self.app._finish_worker = spy
        return finished

    def _drain(self, finished, timeout=5.0):
        """Run the main thread's side until the worker's end was handled."""
        deadline = time.monotonic() + timeout
        while not finished and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(finished, "the worker never handed back its end")

    def test_patching_shows_the_wait_popup_too_not_only_loading(self):
        """The owner asked for the popup while PATCHING, not only loading.

        _run_worker is the long one -- it copies whole game folders and
        writes patched bytes -- and it had no popup at all: only a status
        line and a log that stays empty until the run ends. This asserts a
        real WaitWindow exists while the worker is in flight, so removing
        the call fails the test rather than passing on a string.
        """
        import tkinter as tk

        during = {}
        started = threading.Event()
        release = threading.Event()

        def slow_work():
            started.set()
            release.wait(5)

        posted = self._capture_after()
        self.app._run_worker("Apply", slow_work)
        self.assertTrue(started.wait(5), "the worker never started")
        during["wait"] = getattr(self.app, "_work_wait", None)
        during["is_window"] = isinstance(during["wait"], gui.WaitWindow)
        during["exists"] = bool(
            during["wait"] is not None and during["wait"].winfo_exists()
        )
        release.set()
        self._drain(posted)

        self.assertTrue(
            during["is_window"],
            "no WaitWindow while patching -- the window would look frozen",
        )
        self.assertTrue(during["exists"], "the wait popup was not on screen")
        self.assertIsNone(
            getattr(self.app, "_work_wait", None),
            "the wait popup outlived the run, so it would sit there forever",
        )

    def test_a_popup_that_fails_to_build_does_not_stay_on_screen(self):
        """WaitWindow can raise AFTER putting a window on screen.

        Toplevel.__init__ succeeds and maps the window; _take_grab() can then
        give up on its deadline and raise. The assignment to `wait` never
        completes, so _work_wait stays None and _finish_worker has nothing to
        close -- leaving a popup with its own X disabled sitting there for the
        rest of the session.

        The patch still has to proceed (a popup that cannot be built must not
        stop the work the user asked for), so the orphan has to be destroyed on
        the way out rather than by refusing to run.
        """
        import tkinter as tk

        original = gui.WaitWindow
        built = []

        class ExplodingWaitWindow(original):
            def __init__(self, parent, title, message, modal=True):
                super().__init__(parent, title, message, modal=False)
                built.append(self)
                raise tk.TclError("grab timed out")

        gui.WaitWindow = ExplodingWaitWindow
        try:
            posted = self._capture_after()
            self.app._run_worker("Apply", lambda: None)
            self._drain(posted)
        finally:
            gui.WaitWindow = original

        self.assertTrue(built, "the test never reached WaitWindow construction")
        self.assertIsNone(
            getattr(self.app, "_work_wait", None),
            "a popup that failed to build was recorded as the live one",
        )
        for window in built:
            self.assertFalse(
                window.winfo_exists(),
                "the half-built popup is still on screen; its X is disabled, so "
                "the user cannot dismiss it for the rest of the session",
            )

    def test_an_EARLY_construction_failure_is_also_cleaned_up(self):
        """The failure can happen before _bar exists.

        The tested grab timeout is a LATE failure -- by then WaitWindow has
        built its progress bar, so close() works. A failure during title,
        protocol or child-widget setup leaves self._bar unset, and close()
        begins by touching it: calling close() there raises AttributeError out
        of the handler and abandons the run with the controls still disabled.

        So the cleanup destroys the window rather than closing it, and this
        drives the early case specifically.
        """
        import tkinter as tk

        original = gui.WaitWindow
        built = []

        class EarlyFailure(original):
            def __init__(self, parent, title, message, modal=True):
                # Deliberately NOT calling WaitWindow.__init__ past Toplevel:
                # a real window exists, but _bar was never assigned.
                tk.Toplevel.__init__(self, parent)
                self._modal = False
                built.append(self)
                raise tk.TclError("failed before the progress bar existed")

        gui.WaitWindow = EarlyFailure
        try:
            posted = self._capture_after()
            self.app._run_worker("Apply", lambda: None)
            self._drain(posted)
        finally:
            gui.WaitWindow = original

        self.assertTrue(built, "the test never reached construction")
        self.assertFalse(
            hasattr(built[0], "_bar"),
            "the fixture built a progress bar, so this is not the early case",
        )
        for window in built:
            self.assertFalse(
                window.winfo_exists(),
                "a window that failed BEFORE its progress bar existed is still "
                "on screen; close() would have raised AttributeError here",
            )
        self.assertIn(
            "complete", self.app.status_var.get().lower(),
            "the run did not finish, so the handler abandoned it instead of "
            "letting the patch proceed",
        )

    def test_a_failed_run_still_closes_the_wait_popup(self):
        """A crash must not leave a modal popup over a dead UI.

        The popup takes a grab, so if it survived a failure the user could
        not click anything -- including the error dialog explaining what
        went wrong. _finish_worker closes it before showing that dialog.
        """
        shown = []
        self.app._show_apply_success = lambda summary: None
        gui.messagebox.showerror = lambda *a, **k: shown.append(a)

        def boom():
            raise RuntimeError("patching blew up")

        posted = self._capture_after()
        self.app._run_worker("Apply", boom)
        self._drain(posted)

        self.assertIn("failed", self.app.status_var.get())
        self.assertIsNone(
            getattr(self.app, "_work_wait", None),
            "the popup survived a failure and would block the whole app",
        )
        # grab_current() is None when nothing holds a grab; Tk stringifies
        # that as "None", so compare the object rather than its text.
        self.assertIsNone(
            self.root.grab_current(),
            "a grab outlived the failed run, so every control stays dead",
        )

    def test_the_wait_popup_cannot_be_closed_and_stops_a_second_run(self):
        # The X does nothing because the work cannot be cancelled part way
        # without leaving a half-copied game folder, and the grab is what
        # blocks a second click on Apply while the first is running.
        wait = gui.WaitWindow(self.root, "Please wait", "Please wait" + ELLIPSIS)
        try:
            # A handler IS bound, which is what stops Tk's default destroy;
            # an unbound protocol would close the window on the X.
            self.assertTrue(wait.protocol("WM_DELETE_WINDOW"),
                            "no close handler bound, so the X would destroy it")
            # Resizable, with both scroll bars (the owner, 2026-12-12: every window).
            self.assertTrue(wait.resizable()[0])
            self.assertTrue(wait.resizable()[1])
        finally:
            wait.close()

    def test_the_modal_grab_is_real_not_best_effort(self):
        # A grab that quietly fails leaves the controls live, and a
        # double-click on Apply could start two patch workers against the same
        # output folder. The window waits for visibility and then grabs for
        # real, so a failure here is an error rather than a silent no-op.
        # Since the Virtual Villagers patcher's Windows-style hold replaced the Tk grab, the hold is what
        # blocks a second Apply: every other patcher window is disabled while the wait window is up.
        wait = gui.WaitWindow(self.root, "Please wait", "Please wait" + ELLIPSIS)
        try:
            self.assertTrue(self.root.wm_attributes("-disabled"),
                            "the main window stays usable while the work runs")
        finally:
            wait.close()
        self.assertFalse(self.root.wm_attributes("-disabled"), "the main window stays disabled afterwards")

    def test_centering_keeps_negative_virtual_desktop_coordinates(self):
        # On a monitor left of or above the primary one the parent's root
        # coordinates are legitimately negative. Clamping to zero would throw
        # the popup onto the primary display while it holds a modal grab, so
        # the app would look frozen with the explanation on another screen.
        #
        # ASSERTED BEHAVIOURALLY, not by searching the source for one spelling
        # of the clamp. An earlier version of this test asserted that the
        # literal "max(0, x)" was absent, which only ever caught that exact
        # form: writing the clamp inline as
        # `x = max(0, parent.winfo_rootx() + ...)`, or as `if x < 0: x = 0`,
        # reintroduced the defect and the test still passed. Driving _center
        # with a parent at negative coordinates catches every spelling.
        placed = {}

        class FakeParent:
            def winfo_viewable(self):
                return 1

            def winfo_rootx(self):
                return -1400

            def winfo_rooty(self):
                return -900

            def winfo_width(self):
                return 800

            def winfo_height(self):
                return 600

        wait = gui.WaitWindow(self.root, "Please wait", "Please wait" + ELLIPSIS,
                              modal=False)
        try:
            wait.geometry = lambda spec: placed.setdefault("spec", spec)
            wait._center(FakeParent())
        finally:
            wait.close()

        self.assertIn("spec", placed, "_center never positioned the window")
        offsets = re.search(r"\+?([+-]\d+)\+?([+-]\d+)$", placed["spec"])
        self.assertIsNotNone(offsets)
        self.assertLess(int(offsets.group(1)), 0,
                        "a negative parent x was clamped: %r" % placed["spec"])
        self.assertLess(int(offsets.group(2)), 0,
                        "a negative parent y was clamped: %r" % placed["spec"])

    def test_centering_without_a_parent_still_clamps_to_the_screen(self):
        # The other half of the rule: with no viewable parent a negative value
        # really would be off-screen, so that branch must keep its clamp.
        placed = {}

        class HiddenParent:
            def winfo_viewable(self):
                return 0

        wait = gui.WaitWindow(self.root, "Please wait", "Please wait" + ELLIPSIS,
                              modal=False)
        try:
            wait.geometry = lambda spec: placed.setdefault("spec", spec)
            # A screen smaller than the popup, so the unclamped value is negative.
            wait.winfo_screenwidth = wait.winfo_screenheight = lambda: 1
            wait._center(HiddenParent())
        finally:
            wait.close()

        self.assertIn("spec", placed, "_center never positioned the window")
        offsets = re.search(r"\+?([+-]\d+)\+?([+-]\d+)$", placed["spec"])
        self.assertIsNotNone(offsets)
        self.assertGreaterEqual(int(offsets.group(1)), 0)
        self.assertGreaterEqual(int(offsets.group(2)), 0)

    def test_the_wait_popup_survives_the_settings_render(self):
        # THE BUG THIS PINS: the popup used to close when the worker finished,
        # while the slower half -- building one Checkbutton and one tk.Text
        # description per setting, on the main thread -- ran with nothing on
        # screen. To a player the window flashed a popup and then froze.
        #
        # An earlier fix scheduled the close with after_idle. Measured in a
        # 40-widget reproduction, that closed the popup after the FIRST
        # widget: after_idle fires as soon as the loop has no pending events,
        # which happens the moment rendering starts pumping.
        #
        # A liveness check alone CANNOT tell the two apart -- verified by
        # reverting to after_idle, and this test still passed, because a
        # headless test loop does not idle the way a real session does. So
        # this asserts the mechanism instead: the popup is handed to the
        # caller, the caller closes it after the render, and the close is
        # never deferred to the event loop.
        alive_during_render = {}
        real_markup = self.app._markup_label

        def watched(parent, text):
            widget = real_markup(parent, text)
            wait = getattr(self.app, "_vf2_test_wait", None)
            if wait is not None:
                alive_during_render.setdefault("checked", True)
                alive_during_render["still_open"] = bool(wait.winfo_exists())
            return widget

        original = self.app._run_with_wait

        def spy(message, work, keep_open=False):
            result = original(message, work, keep_open=keep_open)
            if keep_open:
                self.app._vf2_test_wait = result[1]
            return result

        self.app._run_with_wait = spy
        self.app._markup_label = watched
        try:
            with tempfile.TemporaryDirectory() as tmp:
                # The shared fixture declares no settings, so nothing would
                # render and this test would pass without exercising anything.
                path = Path(tmp) / "manifest.json"
                path.write_text(json.dumps({
                    "target_files": [],
                    "settings": [
                        {"id": "one", "label": "One", "default": True,
                         "description": "first setting"},
                        {"id": "two", "label": "Two", "default": False,
                         "description": "second setting"},
                        {"id": "three", "label": "Three", "default": True,
                         "description": "third setting"},
                    ],
                }), encoding="utf-8")
                self.app.manifest_var.set(str(path))
                self.assertTrue(self.app.load_manifest_settings())
        finally:
            self.app._markup_label = real_markup
            self.app._run_with_wait = original

        self.assertTrue(alive_during_render.get("checked"),
                        "no setting description was rendered, so this proves nothing")
        self.assertTrue(alive_during_render.get("still_open"),
                        "the wait popup was already destroyed while settings "
                        "were still being built")

        # The mechanism, because the liveness check above cannot distinguish a
        # deferred close in a headless loop.
        source = Path(gui.__file__).read_text(encoding="utf-8")
        run_with_wait = source[source.index("def _run_with_wait"):
                               source.index("def _show_please_wait")]
        self.assertNotIn(
            "after_idle(wait.close)", run_with_wait,
            "the close is deferred to the event loop, which fires as soon as "
            "rendering starts pumping rather than when rendering is done")
        self.assertIn("keep_open", run_with_wait,
                      "_run_with_wait no longer hands the popup to the caller")

        loader = source[source.index("def load_manifest_settings"):
                        source.index("def _on_settings_canvas_configure")]
        self.assertIn("keep_open=True", loader,
                      "the loader no longer adopts the popup")
        self.assertIn("wait.close()", loader,
                      "the loader adopts the popup but never closes it")

    def test_the_wait_popup_does_not_outlive_a_successful_load(self):
        # The other half: having handed the popup to the caller, the caller
        # must actually close it. A popup left on screen is worse than one
        # that closes early.
        captured = {}
        original = self.app._run_with_wait

        def spy(message, work, keep_open=False):
            result = original(message, work, keep_open=keep_open)
            if keep_open:
                captured["wait"] = result[1]
            return result

        self.app._run_with_wait = spy
        try:
            with tempfile.TemporaryDirectory() as tmp:
                self.app.manifest_var.set(str(self._manifest(tmp)))
                self.assertTrue(self.app.load_manifest_settings())
        finally:
            self.app._run_with_wait = original

        self.assertIn("wait", captured, "the loader never adopted a popup")
        self.assertFalse(captured["wait"].winfo_exists(),
                         "the wait popup was left on screen after loading")

    def test_a_failed_load_does_not_strand_the_wait_popup(self):
        # A worker that raises must close the popup inside _run_with_wait,
        # because the caller raises before it can adopt it.
        captured = {}
        original = self.app._run_with_wait

        def spy(message, work, keep_open=False):
            def boom():
                raise RuntimeError("load exploded")

            try:
                return original(message, boom, keep_open=keep_open)
            finally:
                captured["ran"] = True

        self.app._run_with_wait = spy
        try:
            with tempfile.TemporaryDirectory() as tmp:
                self.app.manifest_var.set(str(self._manifest(tmp)))
                self.assertFalse(self.app.load_manifest_settings())
        finally:
            self.app._run_with_wait = original

        self.assertTrue(captured.get("ran"))
        # No popup may be left mapped.
        leftover = [w for w in self.root.winfo_children()
                    if isinstance(w, gui.WaitWindow) and w.winfo_exists()]
        self.assertEqual(leftover, [], "a failed load left a wait popup on screen")

    def test_a_failure_in_the_work_surfaces_on_the_main_thread(self):
        # Captured on the worker and re-raised here, otherwise it vanishes
        # into the thread and the caller sees a silent success.
        def boom():
            raise RuntimeError("worker exploded")

        with self.assertRaises(RuntimeError):
            self.app._run_with_wait("Please wait" + ELLIPSIS, boom)

    def test_the_busy_cursor_is_always_restored(self):
        # Including on failure: a window left on the watch cursor looks
        # permanently busy, which is the impression this feature removes.
        with tempfile.TemporaryDirectory() as tmp:
            self.app.manifest_var.set(str(self._manifest(tmp)))
            self.app.load_manifest_settings()
            self.assertEqual(self.root.cget("cursor"), "")
            self.app.manifest_var.set(str(Path(tmp) / "missing.json"))
            self.assertFalse(self.app.load_manifest_settings())
            self.assertEqual(self.root.cget("cursor"), "")

    def test_a_failed_load_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.app.manifest_var.set(str(Path(tmp) / "missing.json"))
            self.assertFalse(self.app.load_manifest_settings())
            self.app.manifest_var.set(str(self._manifest(tmp)))
            self.assertTrue(self.app.load_manifest_settings())

    def test_a_run_says_it_is_working_before_the_log_fills(self):
        self.app._run_worker("Dry Run", lambda: None, dry_run=True)
        self.assertIn("please wait", self.app.status_var.get().lower())
        for _ in range(50):
            self.root.update()
            if "Checking your game files" in self.app.log_text.get("1.0", "end"):
                break
        log = self.app.log_text.get("1.0", "end")
        self.assertIn("Please wait", log)
        self.assertIn("Checking your game files", log)

    def test_the_popup_describes_the_operation_it_is_running(self):
        """Each operation must be described as what it actually does.

        _run_worker serves three operations and only one writes a patched
        game. A dry run that announces it is "writing the patched game"
        contradicts the guarantee the rest of the UI makes about dry runs,
        and a restore described as patching is simply wrong.

        The dry-run case is asserted NEGATIVELY as well as positively: the
        wording must not merely mention checking, it must not claim to write,
        because the original text mentioned checking too and was still wrong.
        """
        cases = {
            "Enable/Disable patches": ("writing the patched game", None),
            "Dry run": ("Nothing is written", "writing the patched game"),
            "Restore backup": ("Restoring the selected backup", "writing the patched game"),
        }
        for label, (expected, forbidden) in cases.items():
            with self.subTest(label):
                detail = self.app._work_wait_detail(label)
                self.assertIn(expected, detail)
                if forbidden is not None:
                    self.assertNotIn(
                        forbidden,
                        detail,
                        f"the {label} popup still claims to write a patched game",
                    )

    def test_an_unknown_operation_keeps_the_patching_wording(self):
        """A new caller must not silently get a blank or misleading line."""
        self.assertIn(
            "writing the patched game", self.app._work_wait_detail("Something new")
        )

    def test_a_worker_that_cannot_start_does_not_lock_the_app(self):
        """A thread that refuses to start must not leave a modal popup.

        _open_work_wait takes a modal grab, disables the popup's own X AND
        replaces the root's WM_DELETE_WINDOW with a no-op. Everything that
        undoes that lives in _finish_worker, which only ever runs because the
        worker thread schedules it. So if Thread.start() raises -- the OS
        refusing another thread is the real case -- nothing restores the UI
        and the app sits behind a window that nothing can dismiss, for the
        rest of the session.

        Asserted on the observable end state rather than on the guard: busy
        cleared, popup gone, and the root's close handler restored, which is
        what "the user can still quit" actually means.
        """
        before = self.app.root.protocol("WM_DELETE_WINDOW")
        errors = []
        with mock.patch.object(
            gui.threading, "Thread", side_effect=RuntimeError("can't start new thread")
        ), mock.patch.object(gui.messagebox, "showerror", lambda *a, **k: errors.append(a)):
            self.app._run_worker("Apply", lambda: None)
        self.root.update()
        self.assertIsNone(
            getattr(self.app, "_work_wait", None),
            "the wait popup outlived a worker that never started",
        )
        self.assertEqual(
            self.app.root.protocol("WM_DELETE_WINDOW"),
            before,
            "the root close handler was left disabled, so the app cannot be quit",
        )
        self.assertTrue(errors, "the failure was never reported to the user")
        self.assertIn("could not start", self.app.status_var.get().lower())

    def test_a_failed_load_cannot_leave_a_hidden_selection_applyable(self):
        """A failed load must invalidate the previously loaded manifest.

        Rendering the placeholder destroys the setting controls. If the
        loaded-manifest state survived, restoring the old path would make
        _ensure_manifest_settings_loaded() treat it as current, and Apply
        would read BooleanVars belonging to widgets that no longer exist --
        applying a selection nobody could see or change.
        """
        with tempfile.TemporaryDirectory() as tmp:
            good = self._manifest(tmp)
            self.app.manifest_var.set(str(good))
            self.assertTrue(self.app.load_manifest_settings())
            loaded = self.app.loaded_manifest_path
            self.assertIsNotNone(loaded)

            missing = Path(tmp) / "gone.json"
            self.app.manifest_var.set(str(missing))
            self.assertFalse(self.app.load_manifest_settings())

            # Nothing may survive that a later Apply could read.
            self.assertIsNone(self.app.loaded_manifest_path)
            self.assertEqual(self.app.setting_vars, {})
            self.assertEqual(self.app.settings, {})

            # Restoring the original path must force a real reload.
            self.app.manifest_var.set(str(good))
            self.assertTrue(self.app._ensure_manifest_settings_loaded())
            self.assertEqual(self.app.loaded_manifest_path, loaded)

    def test_a_destroyed_label_does_not_raise(self):
        # Forcing a redraw flushes queued idle resizes for labels a reload has
        # already destroyed.
        import tkinter as tk

        widget = tk.Text(self.root)
        widget.destroy()
        self.app._resize_markup_label(widget)


class SettingDependencyGuiTests(unittest.TestCase):
    """Dependencies close in both directions, from the manifest's records.

    Measured on the shipped B196 manifest with the real GUI class: unticking
    Cheat Upgrades left No AI Icons ticked (every one of its records also
    requires Cheat Upgrades), unticking Patch game executable left thirteen
    settings that need it ticked, and Text fixes / Add unused pets / Add
    visible mobile version purchases / the core-assets row were ordinary
    checkboxes although no record requires them.
    """

    SETTINGS = (
        "core_executable", "cheat_upgrades", "no_ai_icons", "holiday_ornaments_collection",
        "mobile_renovations", "ai_generated_bathroom2_renovations", "text_fixes", "core_assets",
    )

    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:  # pragma: no cover - tkinter is part of CPython
            self.skipTest("tkinter is not available")
        try:
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display available for Tk")
        self.root.withdraw()
        self.app = gui.VF2PatcherGUI(self.root)
        self.tmp = tempfile.TemporaryDirectory()

        def asset(path, *requires):
            return {"file_path": path, "source_path": "payload/x", "source_sha256": "0" * 64, "requires": list(requires)}

        manifest = {
            "manifest_version": 1,
            "settings": [
                {"id": setting_id, "label": setting_id.replace("_", " ").title(), "default": True, "description": "Base."}
                for setting_id in self.SETTINGS
            ],
            "asset_patches": [
                asset("Virtual Families 2.exe", "core_executable"),
                asset("Virtual Families 2.exe", "core_executable", "cheat_upgrades"),
                asset("Virtual Families 2.exe", "core_executable", "holiday_ornaments_collection"),
                asset("Virtual Families 2.exe", "core_executable", "mobile_renovations"),
                asset("Images/cheat_fill_no_ai.png", "core_executable", "cheat_upgrades", "no_ai_icons"),
                asset("Images/collectables_small.png", "holiday_ornaments_collection"),
                asset("Images/AIGeneratedBathroom2/a.png", "core_executable", "ai_generated_bathroom2_renovations", "mobile_renovations"),
            ],
            "export_summary": {"native_core_settings": ["text_fixes"]},
        }
        path = Path(self.tmp.name) / "manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.app.manifest_var.set(str(path))
        self.assertTrue(self.app.load_manifest_settings())
        self.root.update()

    def tearDown(self):
        self.tmp.cleanup()
        self.root.destroy()

    def ticked(self):
        return {setting_id for setting_id, var in self.app.setting_vars.items() if var.get()}

    def set(self, setting_id, value):
        self.app.setting_vars[setting_id].set(value)
        self.root.update()

    def test_unticking_a_prerequisite_unticks_its_dependents(self):
        self.set("cheat_upgrades", False)
        self.assertFalse(self.app.setting_vars["no_ai_icons"].get())
        self.assertTrue(self.app.setting_vars["core_executable"].get())

        self.app.select_default_settings()
        self.set("core_executable", False)
        self.assertEqual(self.ticked(), {"holiday_ornaments_collection", "core_assets"})

        self.app.select_default_settings()
        self.set("mobile_renovations", False)
        self.assertFalse(self.app.setting_vars["ai_generated_bathroom2_renovations"].get())

    def test_ticking_a_dependent_ticks_its_prerequisites(self):
        self.app.clear_all_settings()
        self.root.update()
        self.assertEqual(self.ticked(), {"core_assets"})
        self.set("no_ai_icons", True)
        self.assertEqual(self.ticked(), {"no_ai_icons", "cheat_upgrades", "core_executable", "text_fixes", "core_assets"})
        self.set("ai_generated_bathroom2_renovations", True)
        self.assertTrue(self.app.setting_vars["mobile_renovations"].get())

    def test_bulk_selections_are_consistent(self):
        self.app.select_all_settings()
        self.assertEqual(self.ticked(), set(self.SETTINGS))
        self.app.select_default_settings()
        self.assertEqual(self.ticked(), set(self.SETTINGS))
        self.app.clear_all_settings()
        self.assertEqual(self.ticked(), {"core_assets"})

    def test_informational_settings_cannot_be_unticked_and_say_why(self):
        self.assertEqual(set(self.app.informational_settings), {"text_fixes", "core_assets"})
        descriptions = "\n".join(getattr(w, "_vf2_description_text", "") for w in self.app.description_widgets)
        self.assertIn("text_fixes - always on", descriptions)
        self.assertIn("Built into the patched game executable", descriptions)
        self.assertIn("no_ai_icons - default on - Base. **Requires: Cheat Upgrades, Core Executable.**", descriptions)
        disabled = []
        for frame in self.app.settings_inner.winfo_children():
            for child in frame.winfo_children():
                if child.winfo_class() == "TCheckbutton" and child.instate(["disabled"]):
                    disabled.append(child.cget("text"))
        self.assertEqual(sorted(disabled), ["Core Assets", "Text Fixes"])
        # Following the executable: an informational row is ticked exactly when it is present.
        self.set("text_fixes", False)
        self.assertTrue(self.app.setting_vars["text_fixes"].get())
        self.set("core_executable", False)
        self.assertFalse(self.app.setting_vars["text_fixes"].get())
        self.assertTrue(self.app.setting_vars["core_assets"].get())

    def test_success_popup_does_not_call_an_inactive_setting_enabled(self):
        settings = patcher.manifest_settings(self.app.loaded_manifest_data)
        selected = set(self.SETTINGS) - {"cheat_upgrades"}
        report = patcher.effective_settings_report(self.app.loaded_manifest_data, settings, selected)
        summary = {"settings": patcher.settings_log(settings, selected, report), "patched_files": [], "asset_files": []}
        before = set(self.root.winfo_children())
        self.app._show_apply_success(summary)
        popup = next(w for w in self.root.winfo_children() if w not in before)
        texts = []
        stack = [popup]
        while stack:
            widget = stack.pop(0)  # breadth first keeps creation order
            stack.extend(widget.winfo_children())
            if widget.winfo_class() == "TLabel":
                texts.append(str(widget.cget("text")))
        popup.destroy()
        enabled_text = texts[texts.index("Patches enabled successfully:") + 1]
        disabled_text = texts[texts.index("Patches disabled/restored to vanilla:") + 1]
        self.assertNotIn("No Ai Icons", enabled_text)
        self.assertIn("No Ai Icons (selected but inactive: requires cheat_upgrades)", disabled_text)
        self.assertIn("Text Fixes (built in)", enabled_text)


class UpdatesLinkTests(unittest.TestCase):
    """The Check for updates link must exist and look clickable.

    It was reported as missing when it had been on screen the whole time: a
    blue label with no underline reads as static text, so nobody tried to
    click it.
    """

    # The copy this suite exercises. tests/ runs against src/, work/ against
    # its own, which is the copy the exporter actually ships.
    GUI = ROOT / "src" / "offline_vf2_patcher_gui.py"

    def test_link_is_present_and_styled_as_a_link(self):
        source = self.GUI.read_text(encoding="utf-8")
        for probe in (
            'text=T("gui.check_for_updates", "Check for updates")',
            "_open_updates_url",
            "PATCHER_RELEASES_URL",
            'style.configure("Link.TLabel"',
            'style.configure("LinkHover.TLabel"',
            'update_link.bind("<Enter>"',
            'update_link.bind("<Leave>"',
        ):
            with self.subTest(probe=probe):
                self.assertIn(probe, source)

    def test_link_font_follows_the_configured_default(self):
        # Pinning a point size shrinks the link wherever TkDefaultFont has
        # been enlarged, which is the opposite of making it noticeable.
        source = self.GUI.read_text(encoding="utf-8")
        self.assertIn('tkfont.nametofont("TkDefaultFont")', source)
        self.assertIn("configure(underline=True)", source)
        self.assertNotIn('font=("", 9, "underline")', source)

    def test_both_copies_stay_identical(self):
        # The exporter ships work/; a fix applied only to src/ never reaches
        # anyone's download.
        # Built with joinpath rather than the / operator on a "work" literal:
        # the sync rule that generates the tests/ copy rewrites ROOT / "src"
        # to ROOT / "src", which would make this compare src against itself and
        # never detect the drift it exists to catch.
        shipped = ROOT.joinpath("work", "offline_vf2_patcher_gui.py")
        public = ROOT.joinpath("src", "offline_vf2_patcher_gui.py")
        self.assertEqual(shipped.read_bytes(), public.read_bytes())


class LabelHeightGuardTests(unittest.TestCase):
    def test_wrapped_line_count_is_skipped_until_the_label_has_a_real_width(self):
        """Counting wrapped lines in a text widget with no width yet (hidden window) froze the GUI for minutes."""
        source = Path(gui.__file__).read_text(encoding="utf-8")
        resize = source[source.index("def _resize_markup_label"):
                        source.index("def _resize_all_markup_labels")]
        count_at = resize.index('widget.count("1.0", "end-1c", "displaylines")')
        self.assertIn("laid_out = width >= 80", resize)
        guard_at = resize.index("if laid_out:")
        self.assertLess(guard_at, count_at,
                        "the displaylines count must run only for a laid-out label")
        self.assertNotIn("if width < 80:", resize)


class ExperimentalSectionAndPageHeightTests(unittest.TestCase):
    """The real GUI with every shipped setting (the exporter's SETTINGS table, real descriptions).

    The Experimental section shows its heading and warning, Enable All leaves it off, and the scrolled
    settings page and the main window stay far below Windows' signed 16-bit coordinate limit (32,767 px),
    past which the Virtual Villagers patcher's window painted blank, even at 200% display scaling.
    """

    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:  # pragma: no cover - tkinter is part of CPython
            self.skipTest("tkinter is not available")
        try:
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display available for Tk")
        self.root.withdraw()
        self.app = gui.VF2PatcherGUI(self.root)
        self.tmp = tempfile.TemporaryDirectory()
        sys.path.insert(0, str(ROOT.joinpath("work")))
        import export_offline_patch_bundle as exporter
        self.rows = [
            {key: row[key] for key in ("id", "label", "description", "default", "category")}
            for row in exporter.SETTINGS
        ]
        path = Path(self.tmp.name) / "manifest.json"
        path.write_text(json.dumps({"manifest_version": 1, "settings": self.rows}), encoding="utf-8")
        self.app.manifest_var.set(str(path))
        self.assertTrue(self.app.load_manifest_settings())
        self.root.update()

    def tearDown(self):
        self.tmp.cleanup()
        self.root.destroy()

    def test_the_experimental_section_has_its_heading_and_warning(self):
        experimental = [row["id"] for row in self.rows if row["category"] == "experimental"]
        self.assertEqual(experimental, ["up_to_28_children"])
        labels = [w.cget("text") for w in self.app.settings_inner.winfo_children() if w.winfo_class() == "Label"]
        self.assertEqual(labels, ["Main Patches", "Optional Patches", "Experimental"])
        texts = [getattr(w, "_vf2_description_text", "") for w in self.app.description_widgets]
        warning = "**" + gui.EXPERIMENTAL_WARNING + "**"
        self.assertIn(warning, texts)
        self.assertEqual(gui.EXPERIMENTAL_WARNING,
                         "Experimental: not yet tested in a running game. Back up your saves before using it.")
        # the warning sits directly under the heading, before the setting
        self.assertLess(texts.index(warning),
                        next(i for i, t in enumerate(texts) if t.startswith("up_to_28_children - default off")))

    def test_enable_all_and_defaults_leave_experimental_off(self):
        self.assertFalse(self.app.setting_vars["up_to_28_children"].get())
        # The Family History log is a normal row, on by default (owner, 2026-10-26).
        self.assertTrue(self.app.setting_vars["family_history"].get())
        self.app.select_all_settings()
        self.root.update()
        ticked = {k for k, v in self.app.setting_vars.items() if v.get()}
        self.assertNotIn("up_to_28_children", ticked)
        self.assertIn("family_history", ticked)
        # the eleven Difficulty Sliders stay off too (Owner's Defaults ticks them)
        everything_else = {row["id"] for row in self.rows if row["category"] != "experimental"} - set(
            gui.SELECT_ALL_OFF_SETTING_IDS)
        self.assertEqual(ticked, everything_else)
        self.app.select_default_settings()
        self.assertFalse(self.app.setting_vars["up_to_28_children"].get())
        self.assertTrue(self.app.setting_vars["family_history"].get())
        self.app.setting_vars["up_to_28_children"].set(True)      # ticked deliberately
        self.root.update()
        self.assertTrue(self.app.setting_vars["up_to_28_children"].get())

    def test_every_settings_row_starts_with_the_red_important_line(self):
        """The owner (2026-12-04, both Virtual Families patchers, as the Virtual Villagers Fun Patcher): every patch
        row with a Settings... button starts its description with a red bold IMPORTANT line saying what its
        settings do. Skin Tones' row is left to the skin tone work."""
        import tkinter as tk
        from tkinter import ttk

        self.assertEqual(set(gui.SETTINGS_IMPORTANT_ENDINGS), set(gui.difficulty_sliders.SETTING_IDS) | {
            gui.CONTENT_FILTERS_SETTING_ID, gui.CUSTOM_EVENTS_SETTING_ID,
            gui.SKIN_TONES_SETTING_ID, gui.MORE_EVENTS_SETTING_ID})     # the AI 4K Filter's: on the Upscaling tab
        self.assertEqual(gui.setting_important_line("prices_slider"),
                         "**IMPORTANT: Before patching, please check Settings beside this patch's name to set how "
                         "much everything in the store costs.** ")
        self.assertEqual(gui.setting_important_line(gui.SKIN_TONES_SETTING_ID),
                         "**IMPORTANT: Before patching, please check Settings beside this patch's name to configure "
                         "how skin tones work in-game.** ")
        with_button = set()
        for item in self.app.settings_inner.winfo_children():
            checks = [c.cget("text") for c in item.winfo_children() if c.winfo_class() == "TCheckbutton"]
            texts = [c for c in item.winfo_children() if isinstance(c, tk.Text)]
            if not checks or not texts:
                continue
            setting_id = next(row["id"] for row in self.rows if row["label"] == checks[0])
            description = texts[0].get("1.0", "end-1c")
            has_button = any(isinstance(c, ttk.Button) and c.cget("text") == "Settings..."
                             for c in item.winfo_children())
            if has_button:
                with_button.add(setting_id)
            if has_button:
                line = ("IMPORTANT: Before patching, please check Settings beside this patch's name to "
                        f"{gui.SETTINGS_IMPORTANT_ENDINGS[setting_id]}.")
                warning = gui.SETTINGS_ROW_WARNINGS.get(setting_id)
                after = f"{warning} " if warning else ""
                self.assertTrue(description.startswith(f"{line} {after}{setting_id} - "), description)
                self.assertEqual(texts[0].tag_names("1.0"), ("important",))
                self.assertEqual(str(texts[0].tag_cget("important", "foreground")), "#c00000")
                self.assertEqual(texts[0].tag_names(f"1.0 + {len(line) + 1 + len(after)} chars"), ("normal",))
            else:
                self.assertFalse(description.startswith("IMPORTANT:"), description)
        # (this table has no slider records, so its slider rows have no Settings... button here)
        self.assertEqual(with_button, {gui.CONTENT_FILTERS_SETTING_ID, gui.CUSTOM_EVENTS_SETTING_ID,
                                       gui.SKIN_TONES_SETTING_ID,
                                       gui.MORE_EVENTS_SETTING_ID})

    def test_picked_and_custom_event_rows_start_with_the_red_warning(self):
        """The Virtual Villagers Fun Patcher's red warnings on its Pick Island Event / Custom Island Events row
        (src/vv_fun_patcher_gui.py, the owner's words of 2026-11-15), adapted (the area 1 spec, 2026-12-11): Pick an
        Event's row says what the override can do, Custom Events' row that player-made events may hold sensitive
        subjects. Bold and red, before the row's own words; no other row has one."""
        import tkinter as tk

        self.assertEqual(set(gui.SETTINGS_ROW_WARNINGS), {"pick_an_event", gui.CUSTOM_EVENTS_SETTING_ID})
        self.assertEqual(gui.setting_warning_line("prices_slider"), "")
        found = set()
        for item in self.app.settings_inner.winfo_children():
            checks = [c.cget("text") for c in item.winfo_children() if c.winfo_class() == "TCheckbutton"]
            texts = [c for c in item.winfo_children() if isinstance(c, tk.Text)]
            if not checks or not texts:
                continue
            setting_id = next(row["id"] for row in self.rows if row["label"] == checks[0])
            description = texts[0].get("1.0", "end-1c")
            warning = gui.SETTINGS_ROW_WARNINGS.get(setting_id)
            if not warning:
                for other in gui.SETTINGS_ROW_WARNINGS.values():
                    self.assertNotIn(other, description)
                continue
            found.add(setting_id)
            at = description.index(warning)
            self.assertEqual(texts[0].tag_names(f"1.0 + {at} chars"), ("important",))
            self.assertEqual(texts[0].tag_names(f"1.0 + {at + len(warning) - 1} chars"), ("important",))
            self.assertTrue(description[at + len(warning):].startswith(f" {setting_id} - "), description)
        self.assertEqual(found, set(gui.SETTINGS_ROW_WARNINGS) & {row["id"] for row in self.rows})
        self.assertIn("pick_an_event", found)
        self.assertIn("override", gui.SETTINGS_ROW_WARNINGS["pick_an_event"])

    def _show_offscreen(self, size="1000x1400"):
        # Mapped far off every screen and see-through: the test never takes the player's screen.
        self.root.geometry(f"{size}+-20000+-20000")
        self.root.attributes("-alpha", 0.0)
        self.root.deiconify()
        self.root.update()

    def test_the_settings_page_has_no_height_limit(self):
        # The page used to be one frame holding every row (7,868 px of an 8,000 px guard, 2026-12-04); each row is
        # now its own small window on the canvas, so no window on the page is ever taller than one row.
        self._show_offscreen()
        self.app._resize_all_markup_labels()
        self.root.update()
        stack = self.app.settings_rows
        stack.layout()
        self.assertTrue(all(row.widget.master is self.app.settings_canvas for row in stack.rows))
        tallest = max(row.widget.winfo_reqheight() for row in stack.rows)
        main_page = self.root.winfo_reqheight()
        print(f"settings page {stack.content_height} px in {len(stack.rows)} rows, tallest row {tallest} px, "
              f"main page {main_page} px")
        self.assertLess(tallest * 2, gui.SETTINGS_ROW_MAX_HEIGHT, tallest)
        self.assertLess(main_page * 2, 24000, main_page)
        # The row model: one row per patch, each with its category, in the page's order, ready for a search box.
        # (Sharp Full Screen Picture's tick is the Upscaling tab's AI 4K Filter switch: no row here)
        self.assertEqual([row.setting_id for row in stack.rows if row.kind == "setting"],
                         [s for s in self.app.setting_vars if s != gui.SHARP_PICTURE_SETTING_ID])
        self.assertTrue(all(row.category for row in stack.rows))

    def test_five_hundred_patch_rows_scroll_wrap_and_filter(self):
        # A stress test: 500 extra rows make a page far past 32,767 px, yet every window stays one row tall, Tk maps
        # only the rows in view, the last row can be scrolled to, rows wrap narrower, and a filter hides rows.
        import tkinter as tk
        long_text = "IMPORTANT: a long description that wraps over several lines. " * 6
        for number in range(500):
            item = tk.Frame(self.app.settings_inner)
            tk.Checkbutton(item, text=f"Fake patch {number}").grid(row=0, column=0, sticky="w")
            self.app._markup_label(item, f"**{long_text}** fake_{number} - default off").grid(
                row=1, column=0, sticky="ew")
            item.columnconfigure(0, weight=1)
            self.app._add_settings_row(item, kind="setting", setting_id=f"fake_{number}", category="fake")
        self._show_offscreen()
        self.app._resize_all_markup_labels()
        self.root.update()
        stack = self.app.settings_rows
        stack.layout()
        self.assertGreater(stack.content_height, 40000)
        tallest = max(row.widget.winfo_reqheight() for row in stack.rows)
        self.assertLess(tallest * 2, gui.SETTINGS_ROW_MAX_HEIGHT, tallest)
        mapped = [row for row in stack.rows if row.widget.winfo_ismapped()]
        self.assertTrue(0 < len(mapped) < 60, len(mapped))
        self.app._key_scroll_settings(0, "bottom")
        self.root.update()
        self.assertTrue(stack.rows[-1].widget.winfo_ismapped())
        self.assertFalse(stack.rows[0].widget.winfo_ismapped())
        self.assertGreater(float(self.app.settings_canvas.coords(stack.rows[-1].item)[1]), 32767)
        self.app._key_scroll_settings(0, "top")
        self.root.update()
        self.assertTrue(stack.rows[0].widget.winfo_ismapped())
        before = self.app.settings_canvas.yview()[0]
        stack.rows[-1].widget.event_generate("<MouseWheel>", delta=-120)
        self.root.update()
        self.assertGreater(self.app.settings_canvas.yview()[0], before)
        wide = stack.content_height
        self.root.geometry("560x1400+-20000+-20000")
        self.root.update()
        self.app._resize_all_markup_labels()
        self.root.update()
        stack.layout()
        self.assertGreater(stack.content_height, wide)
        stack.set_filter(lambda row: row.setting_id in {"fake_7", "fake_400"})
        self.root.update()
        self.assertEqual([row.setting_id for row in stack.rows if row.visible], ["fake_7", "fake_400"])
        self.assertLess(stack.content_height, 1000)
        self.assertFalse(stack.rows[0].widget.winfo_ismapped())  # a hidden row is unmapped
        stack.set_filter(None)
        self.assertTrue(all(row.visible for row in stack.rows))



class PresetButtonAndSelectionWindowTests(unittest.TestCase):
    """The VV patcher's four presets and its Patch Selection Settings window, on VF2's real settings table.

    Owner, 2026-11-01: cheats (Cheat Upgrades, Free and Guaranteed Cheats, All 36 Flea Market goods, All
    outfits and hairstyles) default OFF; every content and paid patch stays ON; Owner's Defaults ticks
    everything except Up to 28 Children, both invisible-furniture settings included.
    """

    # One window for the whole class: a full settings list is dozens of widgets, and building it per test
    # used up the CI runner's window resources for the tests that run after this class.
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
        except ImportError:  # pragma: no cover
            raise unittest.SkipTest("tkinter is not available")
        try:
            cls.root = tk.Tk()
        except Exception:
            raise unittest.SkipTest("no display available for Tk")
        cls.root.withdraw()
        sys.path.insert(0, str(ROOT.joinpath("work")))   # the exporter lives in work/ only
        import export_offline_patch_bundle as exporter
        cls.rows = [dict(row) for row in exporter.SETTINGS]
        cls.ids = {row["id"] for row in cls.rows}
        cls.app = gui.VF2PatcherGUI(cls.root)
        cls.tmp = tempfile.TemporaryDirectory()

        def asset(path, *requires):
            return {"file_path": path, "source_path": "payload/x", "source_sha256": "0" * 64, "requires": list(requires)}

        # The real bundle's dependency shapes: No AI Icons needs Cheat Upgrades, the 2nd Bathroom needs
        # Mobile Renovations, the transparent swap needs the visible graphics.
        extra = {
            "no_ai_icons": ("core_executable", "cheat_upgrades"),
            "ai_generated_bathroom2_renovations": ("core_executable", "mobile_renovations"),
            "invisible_furniture_transparent_graphics": ("invisible_furniture_visible_graphics",),
            # Random Events Scale With Money: the Family History DLL loads its DLL (the exporter's own requires)
            "events_scale_with_money": tuple(r for r in exporter.MONEY_EVENTS_REQUIRES if r != "events_scale_with_money"),
        }
        records = [asset("Virtual Families 2.exe", "core_executable")]
        for row in cls.rows:
            if row["id"] != "core_executable":
                records.append(asset(f"Images/{row['id']}.png", *extra.get(row["id"], ()), row["id"]))
        manifest = {"manifest_version": 1, "settings": cls.rows, "asset_patches": records}
        path = Path(cls.tmp.name) / "manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        cls.app.manifest_var.set(str(path))
        assert cls.app.load_manifest_settings()
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        cls.root.destroy()

    def tearDown(self):
        dialog = getattr(self.app, "_patch_selection_dialog", None)
        if dialog is not None and dialog.winfo_exists():
            dialog.destroy()

    def ticked(self):
        return {setting_id for setting_id, var in self.app.setting_vars.items() if var.get()}

    CHEATS = {"cheat_upgrades", "free_guaranteed_cheats", "expanded_flea_market", "all_outfits_hairstyles"}
    # The eleven Difficulty Sliders: off for players and in Select All, ticked by Owner's Defaults.
    SLIDERS = {"prices_slider", "sickness_slider", "food_eaten_slider", "career_progress_slider", "salary_slider", "bank_interest_rate", "food_gain_slider", "age_speed_slider", "skill_success_slider", "event_frequency_slider", "collectible_frequency_slider"}

    def test_the_four_buttons_have_the_vv_names_and_a_guide_each(self):
        self.assertEqual([text for text, _method, _key in gui.PRESET_BUTTONS],
                         ["Select All Patches", "Default Patches", "Owner's Defaults", "Deselect All Patches"])
        import vf2_how_to_use
        for _text, method, key in gui.PRESET_BUTTONS:
            self.assertTrue(callable(getattr(self.app, method)))
            self.assertIn(key, vf2_how_to_use.keys())
        self.assertIn("patch_selection_settings", vf2_how_to_use.keys())

    def test_default_patches_is_the_new_defaults_exactly(self):
        self.app.clear_all_settings()
        self.app.select_default_settings()
        self.root.update()
        expected = self.ids - self.CHEATS - {"up_to_28_children", "invisible_furniture_transparent_graphics",
                                             "no_ai_icons", "use_unicode_font", "fraternal_twins", "skin_tones", "change_sex_and_gender", "sharp_picture", "all_children_collect_together",
                                             "content_filters", "content_notes",
                                             "more_events", "every_event_can_happen", "family_event_packs",
                                             # off by default and in Owner's Defaults, as VV's STORED row (Q55)
                                             "events_scale_with_money",
                                             "learning_skills_never_fails",
                                             # off by default, on in Owner's Defaults, as the Virtual Villagers patcher's Revive
                                             "revive",
                                             # off by default, on in Owner's Defaults and Select All (the owner,
                                             # 2026-12-17: "Off by default")
                                             "number_names_automatically"} - self.SLIDERS
        self.assertEqual(self.ticked(), expected)
        # No AI Icons only reskins Cheat Upgrades rows: it waits for Cheat Upgrades and comes back with it.
        self.app.setting_vars["cheat_upgrades"].set(True)
        self.root.update()
        self.assertEqual(self.ticked(), expected | {"cheat_upgrades", "no_ai_icons"})
        # The same on a fresh load.
        self.assertTrue(self.app.load_manifest_settings())
        self.root.update()
        self.assertEqual(self.ticked(), expected)

    def test_owners_defaults_is_everything_but_up_to_28_children(self):
        self.app.clear_all_settings()
        self.app.select_owners_default_settings()
        self.root.update()
        # of the two exclusive text settings: Render Unicode with In-Game Fonts on, Use Unicode Font off
        # Learning Skills Never Fails is off there too, as in the Virtual Villagers patcher (owner, 2026-12-03)
        # Sharp Full Screen Picture (AI 4K Filter) is on there (owner, 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter."); Big Game
        # Window (Fix Vanilla Game Bugs) too
        # Random Events Scale With Money is off there too, as VV's STORED row (the main PC, 2026-12-15, Q55)
        owners = self.ids - {"up_to_28_children", "use_unicode_font", "content_filters", "learning_skills_never_fails",
                             "events_scale_with_money"}
        self.assertEqual(self.ticked(), owners)
        self.assertIn("sharp_picture", self.ticked())
        self.assertIn("fix_vanilla_game_bugs", self.ticked())
        for setting_id in self.CHEATS | {"no_ai_icons", "invisible_furniture_visible_graphics",
                                         "invisible_furniture_transparent_graphics", "time_controls",
                                         "render_unicode_in_game_fonts"}:
            self.assertIn(setting_id, self.ticked())
        self.assertEqual(gui.owners_default_selection(self.app.settings), owners)
        self.assertIn("number_names_automatically", self.ticked())   # off by default, on here (owner, 2026-12-17)

    def test_random_events_scale_with_money_needs_the_family_history_log(self):
        # the same both-ways closure as every row whose records require another (No AI Icons and Cheat Upgrades)
        self.app.clear_all_settings()
        self.root.update()
        self.app.setting_vars["events_scale_with_money"].set(True)
        self.root.update()
        self.assertTrue(self.app.setting_vars["family_history"].get())
        self.app.setting_vars["family_history"].set(False)
        self.root.update()
        self.assertFalse(self.app.setting_vars["events_scale_with_money"].get())
        self.app.select_default_settings()
        self.root.update()

    def test_select_all_leaves_experimental_off_and_deselect_all_clears(self):
        self.app.select_all_settings()
        self.root.update()
        experimental = {row["id"] for row in self.rows if row.get("category") == "experimental"}
        self.assertEqual(experimental, {"up_to_28_children"})
        # of the two exclusive text settings Select All keeps the default one; as the Virtual Villagers patcher's
        # Select All it leaves Skin Tones, Change Sex and Gender Presentation, Content Notes and Content Filters off, and
        # of the sliders ticks only Sickness Speed and Food Eaten (owner, 2026-12-08: "use the same defaults as vv")
        self.assertEqual(self.ticked(), self.ids - experimental - {"use_unicode_font", "fraternal_twins", "skin_tones", "change_sex_and_gender",
                                                                   "content_notes", "content_filters"}
                         - (self.SLIDERS - {"sickness_slider", "food_eaten_slider"}))
        self.assertIn("learning_skills_never_fails", self.ticked())
        self.assertIn("events_scale_with_money", self.ticked())   # off in both defaults, ticked by Select All (Q55)
        self.assertIn("number_names_automatically", self.ticked())   # off by default, ticked by Select All (2026-12-17)
        self.app.clear_all_settings()
        self.root.update()
        self.assertEqual(self.ticked(), set())
        # Deselected on purpose: ticking Cheat Upgrades does not bring No AI Icons back.
        self.app.setting_vars["cheat_upgrades"].set(True)
        self.root.update()
        self.assertEqual(self.ticked(), {"cheat_upgrades"})

    def test_settings_waiting_on_one_another_all_come_back(self):
        # The 2nd Bathroom waits for Mobile Renovations, which waits for the patched executable.
        needs = self.app.setting_prerequisites
        self.addCleanup(needs.__setitem__, "mobile_renovations", needs.get("mobile_renovations", frozenset()))
        needs["mobile_renovations"] = frozenset({"core_executable"})
        self.app.clear_all_settings()
        self.app.set_named_settings(["ai_generated_bathroom2_renovations"], True)
        self.root.update()
        before = self.ticked()
        self.assertEqual(before, {"core_executable", "mobile_renovations", "ai_generated_bathroom2_renovations"})
        self.app.setting_vars["core_executable"].set(False)
        self.root.update()
        self.assertEqual(self.ticked(), set())
        self.app.setting_vars["core_executable"].set(True)
        self.root.update()
        self.assertEqual(self.ticked(), before)
        self.app.clear_all_settings()

    def test_untick_these_on_a_waiting_setting_keeps_it_off(self):
        self.app.select_default_settings()                # No AI Icons waits for Cheat Upgrades
        self.app.set_named_settings(["no_ai_icons"], False)
        self.app.setting_vars["cheat_upgrades"].set(True)
        self.root.update()
        self.assertFalse(self.app.setting_vars["no_ai_icons"].get())
        self.app.clear_all_settings()

    def test_enable_all_main_patches_never_ticks_cheat_upgrades(self):
        # A Main row that needs an Optional row: Change Sex and Gender Presentation's shape when the owner put it
        # under Main Patches (2026-12-13, #29), before #28 made it need only Fix Vanilla Game Bugs. Enable All Main
        # Patches leaves such a row off, with a Run Log line, rather than turning a cheat on; with Cheat Upgrades
        # ticked it ticks it. Ticking the row itself still ticks Cheat Upgrades.
        exporter_rows = {row["id"]: row for row in self.rows}
        self.assertEqual(exporter_rows["change_sex_and_gender"]["category"], "main")
        self.assertEqual(exporter_rows["cheat_upgrades"]["category"], "optional")
        before = self.app.setting_prerequisites.get("change_sex_and_gender", frozenset())
        # its records' shape before #28: core_executable and cheat_upgrades
        self.app.setting_prerequisites["change_sex_and_gender"] = frozenset({"core_executable", "cheat_upgrades"})
        try:
            main = set(gui.setting_ids_for_category(self.app.settings, "main"))
            self.assertIn("change_sex_and_gender", main)
            self.app.clear_all_settings()
            self.app.log_text.configure(state="normal")
            self.app.log_text.delete("1.0", "end")
            self.app.select_category_settings("main")
            self.root.update()
            self.assertNotIn("cheat_upgrades", self.ticked())
            self.assertNotIn("change_sex_and_gender", self.ticked())
            self.assertEqual(self.ticked(), main - {"change_sex_and_gender"})
            self.assertIn("Enable All Main Patches: left Change Sex and Gender Presentation off; it needs Cheat "
                          "Upgrades (Optional Patches), which this button does not tick.",
                          self.app.log_text.get("1.0", "end"))
            self.app.setting_vars["cheat_upgrades"].set(True)
            self.root.update()
            self.app.select_category_settings("main")
            self.root.update()
            self.assertIn("change_sex_and_gender", self.ticked())
            # Enable all Optional Content is unchanged: it ticks what its rows need, from any section.
            self.app.clear_all_settings()
            self.app.select_category_settings("optional")
            self.root.update()
            self.assertTrue({"no_ai_icons", "cheat_upgrades", "core_executable"} <= self.ticked())
            # The row's own tick ticks what it needs.
            self.app.clear_all_settings()
            self.app.setting_vars["change_sex_and_gender"].set(True)
            self.root.update()
            self.assertTrue({"change_sex_and_gender", "cheat_upgrades"} <= self.ticked())
        finally:
            self.app.setting_prerequisites["change_sex_and_gender"] = before
            self.app.clear_all_settings()

    def test_the_selection_window_searches_ticks_and_unticks(self):
        self.app.clear_all_settings()
        self.app.open_patch_selection_settings()
        self.root.update()
        dialog = self.app._patch_selection_dialog
        self.assertEqual(dialog.title(), "Patch Selection Settings")
        choices = self.app._patch_selection_choices
        self.assertEqual([setting_id for setting_id, *_ in choices], list(self.app.setting_vars))

        def shown():
            return [setting_id for setting_id, _label, _var, box in choices if box.winfo_manager()]

        self.assertEqual(len(shown()), len(choices))
        self.app._patch_selection_search.set("invisible furniture")
        self.root.update()
        self.assertEqual(sorted(shown()), ["invisible_furniture_transparent_graphics",
                                           "invisible_furniture_visible_graphics"])
        self.app._patch_selection_search.set("CHEAT")
        self.root.update()
        self.assertEqual(sorted(shown()), ["cheat_upgrades", "free_guaranteed_cheats"])
        self.app._patch_selection_search.set("no such patch")
        self.root.update()
        self.assertEqual(shown(), [])
        self.app._patch_selection_search.set("")
        self.root.update()
        self.assertEqual(len(shown()), len(choices))

        by_id = {setting_id: var for setting_id, _label, var, _box in choices}
        # Tick These: a dependent brings its prerequisites, as a click does.
        by_id["no_ai_icons"].set(True)
        by_id["invisible_furniture_transparent_graphics"].set(True)
        self.app._patch_selection_apply(True)
        self.root.update()
        self.assertEqual(self.ticked(), {"no_ai_icons", "cheat_upgrades", "core_executable",
                                         "invisible_furniture_transparent_graphics",
                                         "invisible_furniture_visible_graphics"})
        # Untick These: a prerequisite takes what needs it.
        for var in by_id.values():
            var.set(False)
        by_id["cheat_upgrades"].set(True)
        by_id["invisible_furniture_visible_graphics"].set(True)
        self.app._patch_selection_apply(False)
        self.root.update()
        self.assertEqual(self.ticked(), {"core_executable"})
        # Opening it again raises the same window.
        self.app.open_patch_selection_settings()
        self.assertIs(self.app._patch_selection_dialog, dialog)

    def test_the_selection_window_refuses_both_unicode_settings(self):
        """Tick These with Render Unicode with In-Game Fonts and Use Unicode Font both chosen is refused and
        changes nothing; with one of them it ticks that one and unticks the other."""
        self.app.select_default_settings()
        self.root.update()
        before = self.ticked()
        self.assertIn("render_unicode_in_game_fonts", before)
        self.assertNotIn("use_unicode_font", before)
        self.app.quiet_selection = True
        self.app.open_patch_selection_settings()
        self.root.update()
        by_id = {setting_id: var for setting_id, _label, var, _box in self.app._patch_selection_choices}
        by_id["use_unicode_font"].set(True)
        by_id["render_unicode_in_game_fonts"].set(True)
        by_id["cheat_upgrades"].set(True)
        self.app._patch_selection_apply(True)
        self.root.update()
        self.assertIn("cannot both be on", self.app.last_selection_problem)
        self.assertEqual(self.ticked(), before)                    # nothing half done
        by_id["render_unicode_in_game_fonts"].set(False)
        self.app._patch_selection_apply(True)
        self.root.update()
        self.assertEqual(self.app.last_selection_problem, "")
        self.assertIn("use_unicode_font", self.ticked())
        self.assertIn("cheat_upgrades", self.ticked())
        self.assertNotIn("render_unicode_in_game_fonts", self.ticked())
        # unticking both at once is fine
        by_id["render_unicode_in_game_fonts"].set(True)
        self.app._patch_selection_apply(False)
        self.root.update()
        self.assertFalse({"use_unicode_font", "render_unicode_in_game_fonts"} & self.ticked())
        self.app._patch_selection_dialog.destroy()

    # -- the main window's patch search (as the Virtual Villagers patcher's search on each game's tab) --------

    def search_state(self):
        """(names of the patch rows shown, texts of the headings shown) on the main window's patch page."""
        rows = [self.app.settings[row.setting_id].label for row in self.app.settings_rows.rows
                if row.visible and row.setting_id]
        headings = [row.widget.cget("text") for row in self.app.settings_rows.rows
                    if row.visible and row.kind == "heading"]
        return rows, headings

    def search(self, term):
        self.addCleanup(self.app.patch_search_var.set, "")
        self.app.patch_search_var.set(term)
        self.root.update_idletasks()
        return self.search_state()

    def test_the_main_patch_search_filters_by_name_and_hides_empty_headings(self):
        # every patch's row, but Sharp Full Screen Picture's: its switch is on the Upscaling tab
        every = [row["label"] for row in self.rows if row["id"] != gui.SHARP_PICTURE_SETTING_ID]
        rows, headings = self.search("")
        self.assertEqual(sorted(rows), sorted(every))
        self.assertEqual(headings, ["Main Patches", "Optional Patches", "Experimental"])
        label = self.app.patch_search_entry.master.winfo_children()[0]
        self.assertEqual(label.cget("text"), "Search patch names:")
        self.assertIn("patch_search", self.app.help_keys)
        self.assertEqual(self.search("fLeA"), (["All 36 Flea Market goods"], ["Optional Patches"]))   # any case
        # the Experimental heading comes with its warning
        warning = [row for row in self.app.settings_rows.rows if row.kind == "warning"]
        self.assertEqual(self.search("28 children"), (["Up to 28 Children"], ["Experimental"]))
        self.assertTrue(warning and all(row.visible for row in warning))
        self.assertEqual(sorted(self.search("CHEAT")[0]), ["Cheat Upgrades", "Free and Guaranteed Cheats"])
        self.assertFalse(any(row.visible for row in warning))                     # hidden with its heading
        # The Difficulty presets' line, between the Optional rows, shows only with a row after it (the sliders).
        presets = [row for row in self.app.settings_rows.rows if row.kind == "presets"]
        self.assertEqual(len(presets), 1)
        self.assertEqual(self.search("sickness"), (["0.1-10x Sickness Speed"], ["Optional Patches"]))
        self.assertTrue(presets[0].visible)
        self.search("flea")
        self.assertFalse(presets[0].visible)
        # Only names: a word from a description that no patch name holds shows nothing.
        names = " ".join(every).casefold()
        term = next(word for row in self.rows for word in
                    (w.strip(".,()*\"'") for w in (row.get("description") or "").split())
                    if len(word) >= 6 and word.isalpha() and word.casefold() not in names)
        self.assertEqual(self.search(term), ([], []))
        self.assertFalse(any(row.visible for row in self.app.settings_rows.rows))

    def test_clearing_the_main_patch_search_restores_every_row_and_the_scroll_length(self):
        stack = self.app.settings_rows
        every = self.search("")
        stack.layout()
        full = stack.content_height
        self.search("flea")
        narrowed = stack.content_height
        self.assertTrue(0 < narrowed < full / 4, (narrowed, full))
        region = self.app.settings_canvas.cget("scrollregion").split()
        self.assertEqual(int(float(region[3])), narrowed)                          # the scroll length follows the list
        self.assertEqual(self.app.settings_canvas.yview()[0], 0.0)                 # back at the top
        self.assertEqual(self.search(""), every)
        self.assertEqual(stack.content_height, full)
        self.assertTrue(all(row.visible for row in stack.rows))

    def test_a_reload_keeps_the_main_patch_search(self):
        self.search("flea")
        self.assertTrue(self.app.load_manifest_settings())
        self.root.update_idletasks()
        self.assertEqual(self.search_state(), (["All 36 Flea Market goods"], ["Optional Patches"]))

    def test_the_main_patch_search_never_ticks_or_unticks(self):
        self.app.select_default_settings()
        self.app.setting_vars["cheat_upgrades"].set(True)
        self.root.update()
        before = {setting_id: var.get() for setting_id, var in self.app.setting_vars.items()}
        widgets = [row.widget for row in self.app.settings_rows.rows]
        for term in ("cheat", "flea", "zzz no such patch", "", "0.1-10x", ""):
            self.search(term)
            self.assertEqual({setting_id: var.get() for setting_id, var in self.app.setting_vars.items()}, before,
                             term)
        self.assertEqual([row.widget for row in self.app.settings_rows.rows], widgets)   # hidden, never rebuilt

    def test_the_main_patch_search_never_moves_the_focus(self):
        """As the Virtual Villagers patcher: the box never takes the focus itself, it is in the Tab order, and
        filtering moves the focus nowhere, so it stays in the box while typing. (A withdrawn test window has no
        real keyboard focus, so the focus calls themselves are watched.)"""
        import inspect
        import tkinter as tk
        for method in (gui.VF2PatcherGUI._build_patch_search_row, gui.VF2PatcherGUI._patch_search_keep,
                       gui.VF2PatcherGUI._filter_patch_settings, gui.SettingsRowStack.set_filter):
            self.assertNotIn("focus", inspect.getsource(method).split('"""')[-1], method.__name__)
        self.assertNotIn(str(self.app.patch_search_entry.cget("takefocus")), ("0", ""))
        moved = []
        with mock.patch.object(tk.Misc, "focus_set", lambda w, *a: moved.append(str(w))), \
                mock.patch.object(tk.Misc, "focus_force", lambda w, *a: moved.append(str(w))):
            for term in ("f", "fl", "fle", "flea", "zzz", ""):
                self.search(term)
                self.root.update()
        self.assertEqual(moved, [])

    def test_patch_name_search_matches_the_typed_text(self):
        """As the Virtual Villagers patcher's patch_name_matches: the name holds the typed text, any case."""
        self.assertTrue(gui.patch_name_matches("Free and Guaranteed Cheats", "GUARANTEED"))
        self.assertTrue(gui.patch_name_matches("Free and Guaranteed Cheats", "  and guar "))
        self.assertFalse(gui.patch_name_matches("Free and Guaranteed Cheats", "guaranteed free"))
        self.assertFalse(gui.patch_name_matches("Free and Guaranteed Cheats", "free outfits"))
        self.assertTrue(gui.patch_name_matches("Anything", "   "))


if __name__ == "__main__":
    unittest.main()
