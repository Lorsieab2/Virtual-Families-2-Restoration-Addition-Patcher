#!/usr/bin/env python3
"""Old review comments fixed in the generator, one class per item (VF2-142, 149, 216 and 284)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import patch_mobile_furniture_pack as patcher

SOURCE = Path(patcher.__file__).read_text(encoding="utf-8")


class HairstyleIconsAreAllThereOrTheBuildStops(unittest.TestCase):
    """VF2-142: a missing head sheet shipped blank hairstyle rows."""

    def test_a_missing_sheet_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = {}
            with mock.patch.object(patcher, "OUT", Path(tmp)), \
                    mock.patch.object(patcher, "_find_head_icon_sheet", return_value=(None, ["no sheet"])):
                with self.assertRaisesRegex(RuntimeError, "Only 0 of .* hairstyle store icons"):
                    patcher.sync_head_store_icon_art(manifest)
            self.assertEqual(manifest["head_store_icons"]["status"], "partial_or_failed")

    def test_all_the_icons_pass(self):
        from PIL import Image
        cell_w, cell_h = patcher.HEAD_STORE_ICON_CELL_SIZE
        rows = max(entry["head_value"] for entry in patcher.head_store_entries()) + 1
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.png"
            Image.new("RGBA", ((patcher.HEAD_STORE_ICON_FRAME + 1) * cell_w, rows * cell_h)).save(sheet)
            manifest = {}
            with mock.patch.object(patcher, "OUT", Path(tmp)), \
                    mock.patch.object(patcher, "_find_head_icon_sheet", return_value=(sheet, [])):
                patcher.sync_head_store_icon_art(manifest)
        self.assertEqual(manifest["head_store_icons"]["generated_count"], patcher.HEAD_STORE_ENTRY_COUNT)


class NotesSayWhatTheCodeDoes(unittest.TestCase):
    """VF2-149, VF2-216, VF2-284: comments and manifest notes."""

    def test_the_drink_sound_plays_once(self):
        self.assertIn("It plays ONCE, after the whole rest", SOURCE)

    def test_the_treadmill_notes_do_not_claim_a_bike_label(self):
        for pace in ("Walk", "Run"):
            row = next(line for line in SOURCE.splitlines()
                       if "retarget(" in line and f'"_VF2RandomTreadmill{pace}Label"' in line)
            self.assertIn("stock caption", row)
            self.assertNotIn("bike", row)

    def test_the_binding_status_carries_the_real_count(self):
        self.assertIn('f"validated exact {len(expected_manual_ids)}-row manual and "', SOURCE)
        self.assertNotIn("35-row", SOURCE)


if __name__ == "__main__":
    unittest.main()
