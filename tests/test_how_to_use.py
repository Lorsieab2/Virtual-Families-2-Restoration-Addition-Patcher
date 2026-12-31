#!/usr/bin/env python3
"""The "?" guides (src/vf2_how_to_use.json): every control the window shows has one, and each stays short."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import vf2_how_to_use as guides

# Words a player does not know: the guides are written for players.
TECHNICAL = re.compile(r"\b(sha-?256|hash|offset|opcode|dll|hex|bytes?|sidecar|pid|mutex|api)\b", re.I)


# The eleven Difficulty Sliders' own guides (src/vf2_difficulty_sliders.py), after Revive's.
SLIDER_GUIDES = ["prices_slider", "sickness_slider", "food_eaten_slider", "career_progress_slider", "salary_slider",
                 "bank_interest_rate", "food_gain_slider", "age_speed_slider", "skill_success_slider",
                 "event_frequency_slider", "collectible_frequency_slider"]


# The rows the Virtual Families 1 patcher has a "?" guide for, with their Virtual Families 2 counterparts (the owner:
# "both patchers should have the same additional tools"), after Fix Vanilla Game Bugs'.
PARITY_GUIDES = ["behavior_patches", "allow_older_pregnancies", "same_sex_marriage", "older_villager_mortality",
                 "mobile_purchases", "time_controls", "up_to_28_children", "render_unicode_in_game_fonts",
                 "use_unicode_font", "custom_lorsieab2_map_images", "optional_song_mods", "louder_pet_sounds",
                 "glowing_collectibles",
                 "cheat_upgrades", "free_guaranteed_cheats"]


class GuideContentTests(unittest.TestCase):
    def test_every_guide_is_short_and_plain(self):
        self.assertTrue(guides.keys())
        for key in guides.keys():
            with self.subTest(key=key):
                guide = guides.guide(key)
                self.assertTrue(guide.title.strip())
                self.assertTrue(guide.lines)
                self.assertLessEqual(len(guide.lines), guides.MAX_LINES)
                self.assertLessEqual(len(guide.text), guides.MAX_GUIDE_CHARS)
                for line in guide.lines:
                    self.assertLessEqual(len(line), guides.MAX_LINE_CHARS, line)
                    self.assertTrue(line.strip())

    def test_guides_avoid_technical_words(self):
        for key in guides.keys():
            with self.subTest(key=key):
                self.assertIsNone(TECHNICAL.search(guides.guide(key).text))

    def test_guides_use_families_not_villagers(self):
        # One name keeps the word: the Details screen's "Villager Upgrades" window, which the owner named as the
        # other patchers' (owner answer #20). Everywhere else a guide says family member, never villager.
        for key in guides.keys():
            with self.subTest(key=key):
                text = guides.guide(key).text.replace("Villager Upgrades", "")
                self.assertNotRegex(text, r"(?i)villag")

    def test_the_new_tools_are_covered(self):
        for key in ("back_up_saves", "restore_saves", "rename_family", "how_to_use", "check_updates", "restore_backup",
                    "dry_run", "apply"):
            self.assertIn(key, guides.keys())
        self.assertIn("Before Restore", guides.guide("restore_saves").text)
        self.assertIn("Before Rename", guides.guide("rename_family").text)
        self.assertIn("19", guides.guide("rename_family").text)
        self.assertIn("game_speed", guides.keys())
        self.assertIn("Before Speed", guides.guide("game_speed").text)
        self.assertIn("game_mechanics", guides.keys())
        self.assertIn("UNCONFIRMED", guides.guide("game_mechanics").text)
        self.assertIn("changes nothing", guides.guide("game_mechanics").text)
        self.assertIn("the Patcher folder", guides.guide("back_up_saves").text)

    def test_the_family_history_setting_is_covered(self):
        self.assertIn("family_history", guides.keys())
        self.assertEqual(guides.setting_keys(), ["family_history", "family_statistics", "last_names", "number_names_automatically", "fraternal_twins", "change_sex_and_gender", "original_looks", "expanded_flea_market", "r_refreshes_store", "red_ball",
                                                "copy_paste_text_boxes", "revive", "skin_tones", "skin_tone_preference", "sharp_picture", "sharp_picture_fit", "scrollable_item_slots", "furniture_layering", "free_placement", "pick_an_event", "custom_events", "content_filters",
                                                "content_notes", "more_events", "more_events_replace_percent", "every_event_can_happen", "family_event_packs", "events_scale_with_money", *SLIDER_GUIDES, "learning_skills_never_fails", "title_screen_player_name_box",
                                                "translations", "keep_game_log", "fix_vanilla_game_bugs", "custom_names", "custom_likes", "full_names_on_details_screen", "details_upgrades",
                                                *PARITY_GUIDES])
        box = guides.guide("title_screen_player_name_box").text
        for needle in ("title screen", "30% opacity", "8 pixels on every side", "On by default",
                       "either Unicode text setting or neither", "nothing is saved"):
            self.assertIn(needle, box)
        tr = guides.guide("translations").text
        for needle in ("own language", "next game start", "stays in English", "Unicode text setting", "On by default",
                       "English (original)"):
            self.assertIn(needle, tr)
        text = guides.guide("family_history").text
        self.assertNotIn("Experimental", text)        # a normal row, on by default (owner, 2026-10-26)
        for needle in ("on by default", "Family History", "remarriage", "divorce", "Twins and triplets",
                       "Email Event", "Popup Event", "current spouse", "backfilled, no date", "head and body",
                       "Patcher\\Save N\\Logs", "back up your saves"):
            self.assertIn(needle, text)

    def test_the_every_event_guide_says_what_it_lifts_and_what_stays(self):
        text = guides.guide("every_event_can_happen").text
        for words in ("age limits", "needs a TV", "free tray slot", '"Funny"', "Needs More Events",
                      "Owner's Defaults and Select All Patches tick it"):
            self.assertIn(words, text)

    def test_the_more_events_guide_says_how_they_come(self):
        text = guides.guide("more_events").text
        for words in ("70 new Random Events", "only as natural Random Events and from Pick an Event", 
                      "30% chance (50% in Owner's Defaults; set it in Settings...)",
                      "Needs Custom Events", "Off by default"):
            self.assertIn(words, text)

    def test_the_family_event_packs_guide_says_what_it_adds_and_what_it_needs(self):
        # the owner, Q62 of 2026-12-14: "the packs get their own row like VV's: off by default, and Owner's Defaults
        # and Select All tick it"
        text = guides.guide("family_event_packs").text
        for words in ("28 family-friendly Random Events", "Families of Every Kind", "Names, Coming Out and Presentation",
                      "Nobody is ever renamed", "With it off, none of them comes", "Needs More Events",
                      "Five can dress", "Change Sex and Gender Presentation is installed and started",
                      "Off by default; Owner's Defaults and Select All Patches tick it."):
            self.assertIn(words, text)

    def test_the_skin_tones_guides_are_covered(self):
        text = guides.guide("skin_tones").text
        for needle in ("S1 Porcelain to S10 Ebony", "Default/Base Game", "soft sheen", "Preferred skin tone",
                       "Settings...", "1 baby in 20", "Off by default", "Owner's Defaults", "woman and a man"):
            self.assertIn(needle, text)
        text = guides.guide("skin_tone_preference").text
        for needle in ("No preference", "4 in 5", "other ten", "Random inheritance", "woman and a man"):
            self.assertIn(needle, text)
        self.assertEqual(guides.section("skin_tones_window"), "Tools")
        self.assertNotIn("skin_tones_window", guides.setting_keys())

    def test_the_fix_vanilla_game_bugs_setting_is_covered(self):
        text = guides.guide("fix_vanilla_game_bugs").text
        for needle in ("on by default", "Start Over", "Male Outfit and Female Outfit", "last one bought",
                       "Patcher\\Save N\\Outfits.dat", "save itself is not changed",
                       "not yet tested in a running game"):
            self.assertIn(needle, text)
    def test_the_rows_with_a_virtual_families_1_guide_have_one_here_too(self):
        export = ROOT / "work" / "export_offline_patch_bundle.py"
        source = export.read_text(encoding="utf-8")
        for key in PARITY_GUIDES:
            with self.subTest(key=key):
                self.assertIn(f'"id": "{key}"', source)          # a real row of the manifest
                self.assertEqual(guides.section(key), "Patching")
        self.assertIn("Experimental", guides.guide("up_to_28_children").text)
        self.assertIn("Off by default", guides.guide("cheat_upgrades").text)
        self.assertIn("Free and Guaranteed Cheats", guides.guide("cheat_upgrades").text)
        self.assertIn("Off by default", guides.guide("free_guaranteed_cheats").text)
        self.assertIn("Unicode Font...", guides.guide("use_unicode_font").text)
        self.assertIn("Time Warp", guides.guide("time_controls").text)

    def test_the_store_settings_are_covered(self):
        flea = guides.guide("expanded_flea_market").text
        for needle in ("all 36", "off by default", "Owner's Defaults ticks it", "5 goods", "6 hours of real time", "always in stock", "Towelette",
                       "Rockhound Certificate", "keeps its checkmark"):
            self.assertIn(needle, flea)
        r = guides.guide("r_refreshes_store").text
        for needle in ("press R", "Shift+R", "Clothing and Hairstyles", "Hairstyles stay", "already bought",
                       "R always redraws", "you won't see a change in the Flea Market list", "outside the store", "box is open",
                       "On Sale", "on by default"):
            self.assertIn(needle, r)

    def test_the_red_ball_is_covered(self):
        ball = guides.guide("red_ball").text
        for needle in ("Virtual Families 1", "Flea Market", "first row", "$10", "each family has one", "never wears out",
                       "throw it", "pick it up again", "placeholder", "Needs Fix Vanilla Game Bugs", "on by default"):
            self.assertIn(needle, ball)

    def test_the_preset_buttons_and_the_selection_window_are_covered(self):
        for key in ("select_all", "default_patches", "owners_defaults", "deselect_all", "patch_selection_settings"):
            self.assertIn(key, guides.keys())
            self.assertNotIn(key, guides.setting_keys())
        self.assertIn("except Up to 28 Children", guides.guide("owners_defaults").text)
        self.assertIn("both invisible-furniture patches", guides.guide("owners_defaults").text)
        self.assertIn("The cheats are off", guides.guide("default_patches").text)
        self.assertIn("comes back on when you tick Cheat Upgrades", guides.guide("default_patches").text)
        for needle in ("search box", "Tick These", "Untick These"):
            self.assertIn(needle, guides.guide("patch_selection_settings").text)

    def test_unknown_key_fails_loudly(self):
        with self.assertRaises(KeyError):
            guides.guide("no_such_control")

    def test_sections_are_declared(self):
        for key in guides.keys():
            self.assertIn(guides.section(key), ("Patching", "Tools"))


if __name__ == "__main__":
    unittest.main()
