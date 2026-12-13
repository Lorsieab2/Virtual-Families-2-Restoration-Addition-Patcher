"""tools/vf2_owners_defaults_dump.py presses the window's own preset buttons with no Tk window at all, and gets the
same choices the real window gets."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import offline_vf2_patcher as patcher  # noqa: E402
import offline_vf2_patcher_gui as gui  # noqa: E402
import vf2_difficulty_sliders as sliders  # noqa: E402
import vf2_more_events  # noqa: E402
import vf2_skin_tones  # noqa: E402

_spec = importlib.util.spec_from_file_location("vf2_owners_defaults_dump",
                                               ROOT / "tools" / "vf2_owners_defaults_dump.py")
dump = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dump)

MANIFEST = {
    "settings": [
        {"id": "core_executable", "default": True},
        {"id": "cheat_upgrades", "default": False},
        {"id": "free_guaranteed_cheats", "default": False},
        {"id": "up_to_28_children", "default": False, "category": "experimental"},
        {"id": "render_unicode_in_game_fonts", "default": True, "excludes": ["use_unicode_font"]},
        {"id": "use_unicode_font", "default": False},
        {"id": "content_filters", "default": False},
        {"id": "more_events", "default": False},
        {"id": sliders.NEVER_FAILS_SETTING_ID, "default": False},
        {"id": "prices_slider", "default": False, "slider": {"key": "prices"}},
    ],
}


class HeadlessPresetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        local = Path(tmp.name) / "local settings.json"
        patcher_path = mock.patch.object(gui, "local_settings_path", lambda base_dir=None: local)
        patcher_path.start()
        self.addCleanup(patcher_path.stop)
        # No Tk at all: a window, a variable or a popup would draw on the player's screen.
        for name in ("Tk", "Toplevel", "BooleanVar", "StringVar", "IntVar"):
            blocker = mock.patch.object(gui.tk, name, side_effect=AssertionError(f"tk.{name} used"))
            blocker.start()
            self.addCleanup(blocker.stop)
        self.log = []
        self.window = dump.headless_window(gui, patcher, Path("manifest.json"), MANIFEST, self.log)

    def ticked(self):
        return {sid for sid, var in self.window.setting_vars.items() if var.get()}

    def test_starts_as_the_window_loads_a_manifest(self):
        self.assertEqual(self.ticked(), {"core_executable", "render_unicode_in_game_fonts"})

    def test_every_slider_the_preset_changes_gets_its_run_log_line(self):
        before = dict(self.window.slider_values)
        self.window.select_owners_default_settings()
        self.window.log_slider_changes()             # what the window writes once the numbers settle
        changed = [key for key, number in self.window.slider_values.items() if before.get(key) != number]
        lines = [line for line in self.log if line.startswith("Difficulty Sliders: ")]
        self.assertTrue(changed)
        self.assertEqual(len(lines), len(changed), lines)
        self.window.log_slider_changes()             # nothing twice
        self.assertEqual(len([line for line in self.log if line.startswith("Difficulty Sliders: ")]), len(changed))

    def test_owners_defaults_is_the_windows_own_selection_and_values(self):
        self.window.select_owners_default_settings()
        expected = gui.owners_default_selection(self.window.settings)
        self.assertEqual(self.ticked(), expected)
        self.assertNotIn("up_to_28_children", self.ticked())
        self.assertNotIn("use_unicode_font", self.ticked())
        self.assertIn("render_unicode_in_game_fonts", self.ticked())
        self.assertIn("cheat_upgrades", self.ticked())
        self.assertEqual(self.window.more_events_replace_percent, vf2_more_events.REPLACE_PERCENT_OWNERS_DEFAULT)
        self.assertEqual((self.window.skin_tone_preference, self.window.skin_tone_random_on,
                          self.window.skin_tone_random_percent),
                         (vf2_skin_tones.NO_PREFERENCE, True, vf2_skin_tones.RANDOM_OWNERS_DEFAULT))
        self.assertEqual(self.window.skin_tone_twins, (100, 100, 100))      # equal chance of all three outcomes
        self.assertEqual(self.window.slider_values["prices"],
                         sliders.SLIDER_BY_KEY["prices"].number(sliders.SLIDER_BY_KEY["prices"].owners_default))

    def test_default_patches_leaves_cheats_and_never_fails_off(self):
        self.window.select_owners_default_settings()
        self.window.select_default_settings()
        self.assertEqual(self.ticked(), {"core_executable", "render_unicode_in_game_fonts"})
        self.assertFalse(self.window.skin_tone_random_on)
        self.assertEqual(self.window.skin_tone_twins, (100, 0, 0))          # Same tone only, as before
        self.assertEqual(self.window.more_events_replace_percent, vf2_more_events.REPLACE_PERCENT_DEFAULT)

    def test_both_presets_set_the_ai_4k_filter_at_strength_50(self):
        # the owner, 2026-12-09: "ok when you do the final release and any updates in place = 50% strength 4k filter."
        for preset in (self.window.select_owners_default_settings, self.window.select_default_settings):
            self.window.set_sharp_picture_style("pixel-sharp")
            self.window.set_sharp_picture_strength(85)
            self.assertEqual(self.window.sharp_picture_strength, 85)
            self.window.set_upscaling_fit("stretch")
            preset()
            # Picture size Off in both (the owner, 2026-12-12: "i want stretch to screen off in owners defaults")
            self.assertEqual((self.window.sharp_picture_style, self.window.sharp_picture_strength,
                              self.window.upscaling_fit), ("ai-4k", 50, "off"))

    def test_a_tick_runs_the_windows_tick_rules(self):
        self.window.setting_vars["use_unicode_font"].set(True)        # excludes the other text setting
        self.assertNotIn("render_unicode_in_game_fonts", self.ticked())


if __name__ == "__main__":
    unittest.main()
